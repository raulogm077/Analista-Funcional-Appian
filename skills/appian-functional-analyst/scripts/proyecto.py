#!/usr/bin/env python3
"""Crea el repositorio de un proyecto y dice en qué punto está.

  proyecto.py iniciar  <carpeta> --nombre "Solicitudes de autorización" [--cliente …] [--direccion …] [--tipo "evolutivo de X"]
                                     las carpetas y las plantillas, el repositorio git (rama main) con su .gitignore y
                                     su .gitattributes, AGENTS.md, CLAUDE.md («@AGENTS.md») y los flujos en
                                     .agents/workflows/
  proyecto.py iniciar  <carpeta>     en un proyecto que ya existe: pone al día AGENTS.md y los flujos con esta versión
                                     del plugin y añade lo que falte de lo anterior
  proyecto.py iniciar  <carpeta> --df-cliente [--proceso "…"]   además, el DF del cliente (analisis/df-cliente.md) y
                                     sus dos ficheros aparte: df-cliente-fuentes.md y df-cliente-pendientes.md
  proyecto.py iniciar  <carpeta> --df-cliente --sin-funcional
                                     solo el DF del cliente: sin funcional.md ni tecnico.md. Al volver a lanzar
                                     iniciar, un proyecto así sigue sin ellos; --con-funcional los añade
  proyecto.py iniciar  <carpeta> --confiar
                                     además, la deja como de confianza para Claude Code (~/.claude.json), para que las
                                     sesiones en segundo plano (claude --bg) arranquen sin pedirlo; se da una vez, con
                                     el visto bueno de la persona, y solo si no trae .claude/settings*.json ni .mcp.json
  proyecto.py estado   <carpeta>     versión, cliente y marca, DF enviado, fuentes sin procesar, pendientes, pantallas;
                                     y avisa de lo que no está confirmado o subido, de lo que hay en el remoto sin traer,
                                     de si AGENTS.md o los flujos son de otra versión del plugin y de la unidad
                                     Construida cuyo QA falla o tiene escenarios sin repetir
  proyecto.py copia    <carpeta>     guarda analisis/*.md en versiones/v<versión>/ antes de cambiarlo
  proyecto.py copia    <carpeta> --df-cliente   guarda el DF del cliente y sus dos ficheros en
                                     versiones/df-cliente-v<versión>/
  proyecto.py version  <carpeta> --fuente FU-nn [FU-nn …] --que "…" [--informe impacto/URG-nn.md]
                       [--decision CAMBIA PAN-01 "lo nuevo" "lo de antes [FU-01 00:12:30]" …]
                                     antes de aplicar un informe que cambia el análisis: la copia, la versión +0.1 en
                                     funcional y técnico, su fila en decisiones.md, cada fuente en «Fuentes procesadas»
                                     y, con --decision (una por punto CAMBIA, ANULA, RESPONDE, VALIDA o ALCANCE, con
                                     la fuente que cita «lo nuevo» si es una sola; si no, la primera), su fila D.
                                     Con --df-cliente, lo mismo para el DF del cliente, que tiene su propia versión:
                                     sube solo la de df-cliente.md y sus filas dicen «DF cliente <versión>»; las de
                                     decisiones.md van en «Versiones del DF del cliente» y «Decisiones del DF del
                                     cliente», y VALIDA no marca nada del funcional
  proyecto.py entregar <carpeta> [--cambio EV-02] [--word <fichero>]   el Word sale hacia el cliente: «DF entregado»
                                     (el de un cambio, en su fila de Versiones de decisiones.md) y el fichero en
                                     «Entregados»: el de la versión o, con --word, el exacto que se envía (una revisión)
  proyecto.py entregar <carpeta> --df-cliente [--word <fichero>]   lo mismo con el DF del cliente: «DF cliente
                                     entregado»; sin su Word en entregables/, no anota nada
  proyecto.py cambio   <carpeta> <EV-nn|URG-nn> <estado> [opciones]   una unidad de cambio (analisis/cambios.md):
      abrir --titulo "…"                    Abierta
      aprobada --fuente FU-nn [--comparte "EV-03 en <objeto>: secuenciar (EV-02 primero)"]
                                            el jefe de proyecto la aprueba; otra vez si ha crecido (una fuente nueva
                                            para la unidad, salvo una «sin efecto», cambios.md §1); sin --fuente, de Construida vuelve a Aprobada. Deja
                                            escritas sus issues de construcción (construccion/<ID>/, indice.py issues)
                                            y avisa de la DT que una persona revisa antes de construir, si cambia
                                            datos, permisos, procesos en curso o lo que usan otros, o usa IA
      construida [--reaplicada URG-nn …] [--manual]   con todas sus issues hechas: construidas y verificadas, con sus
                                            pruebas (construccion/<ID>/verificacion/ISS-nn.json)
      produccion --ref "<referencia del pase>"        tras el pase (una URG, desde Abierta)
      descartada [--informe impacto/FU-nn.md]         desde Abierta, sin nada aplicado o con el informe que lo deshace
    Con --desatendida solo aprueba o pasa a producción con --fuente (el visto bueno del jefe de proyecto), y no marca
    construida con --manual. Las condiciones, en references/cambios.md.

Sin --df-cliente, copia, version y entregar trabajan con el funcional y el técnico, como siempre: el DF del cliente
tiene su propia versión y se pide de forma explícita.
`iniciar` no toca nada que ya exista, salvo AGENTS.md y los flujos, que genera enteros. `entregar` solo cuando el Word se
envía, nunca en una sesión desatendida.
"""
import argparse
import datetime
import json
import os
import pathlib
import re
import shutil
import sys
import unicodedata
sys.dont_write_bytecode = True  # sin __pycache__ en el plugin: no se escribe fuera del proyecto

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import issues as iss
import modelo as mo
import unidades as un

SKILL = pathlib.Path(__file__).resolve().parents[1]
PLANTILLAS = SKILL / "assets" / "plantillas"
FLUJOS = SKILL / "assets" / "flujos"                             # los flujos del método, la única fuente
MANIFIESTO = SKILL.parents[1] / ".claude-plugin" / "plugin.json"  # una copia suelta de la skill no lo tiene
CARPETAS = ["fuentes", "notas", "impacto", "analisis/diagramas", "prototipo", "entregables", "versiones"]
# Lo que `iniciar` genera entero en el proyecto y pone al día con cada versión del plugin. Cada fichero lleva en su
# primera línea la versión que lo escribió (RX_GENERADO): `estado` avisa si es otra. Las notas del plan para quien
# mantiene el plugin («<!-- (T11) … -->», RX_TAREA) no van al proyecto.
GUIA, COPIA_FLUJOS = "AGENTS.md", ".agents/workflows"
RX_GENERADO = re.compile(r"<!-- appian-analisis-funcional (\S+) · ")
RX_TAREA = re.compile(r"[ \t]*<!-- \(T\d.*?-->")
RX_IMPORTA = re.compile(r"(?m)^\s*@(?:\./)?AGENTS\.md\b")           # el CLAUDE.md del proyecto importa AGENTS.md
# El .gitattributes del proyecto. Con core.autocrlf (el de Git para Windows) un clon cambiaría los finales de línea, y la
# huella de una fuente (leer_fuentes.py, comprobar.py) dejaría de ser la misma en cada equipo
SIN_CONVERTIR = ("# Git no cambia los finales de línea de ningún fichero: la huella de cada fuente es la misma en "
                 "cualquier equipo\n* -text\n")
ESPERA_REMOTO = 5   # segundos que `estado` espera al remoto; sin respuesta, compara con lo último que se trajo
# «DF entregado: 1.1 · 2026-10-10» (entregar) o, en proyectos anteriores, «DF entregado: 1.0 (2026-09-12)»
RX_ENTREGADO = re.compile(r"DF entregado:\s*v?(\d+\.\d+)(?:\s*(?:·\s*|\()(\d{4}-\d{2}-\d{2}))?")
# El DF del cliente (references/df-cliente-plantilla.md): el documento y sus dos ficheros aparte, con su propia versión
DF_CLIENTE = ("df-cliente.md", "df-cliente-fuentes.md", "df-cliente-pendientes.md")
RX_ENTREGADO_C = re.compile(r"DF cliente entregado:\s*v?(\d+\.\d+)(?:\s*·\s*(\d{4}-\d{2}-\d{2}))?")
MESES = ("Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio", "Julio", "Agosto", "Septiembre", "Octubre",
         "Noviembre", "Diciembre")


def version_df(raiz):
    """La versión del DF del cliente («Versión: x.y» en las 20 primeras líneas de df-cliente.md), o None."""
    f = pathlib.Path(raiz) / "analisis" / "df-cliente.md"
    if not f.is_file():
        return None
    for linea in f.read_text(encoding="utf-8").split("\n")[:20]:
        x = re.search(r"Versi[oó]n:\s*v?(\d+)\.(\d+)", linea)
        if x:
            return int(x.group(1)), int(x.group(2))
    return None


def pendientes_df(raiz):
    """Las preguntas abiertas de df-cliente-pendientes.md: los IDs de sus filas (las respondidas ya no están)."""
    f = pathlib.Path(raiz) / "analisis" / "df-cliente-pendientes.md"
    if not f.is_file():
        return []
    return re.findall(r"^\|\s*(PC-\d+)\s*\|", f.read_text(encoding="utf-8"), re.M)


LOCALIZADOR = ".appian-plugin.json"


def escribe_localizador(raiz):
    """La ruta de este plugin en el localizador del proyecto, que git ignora: cada equipo tiene la suya."""
    ign = raiz / ".gitignore"
    texto_ign = ign.read_text(encoding="utf-8") if ign.is_file() else ""
    if LOCALIZADOR not in texto_ign.splitlines():
        escribe(ign, texto_ign.rstrip("\n") + "\n" + LOCALIZADOR + "\n")
    escribe(raiz / LOCALIZADOR, json.dumps({"ruta": str(SKILL.parents[1].resolve())}, ensure_ascii=False) + "\n")


def iniciar(a):
    raiz = pathlib.Path(a.carpeta)
    pm = raiz / "proyecto.md"
    titulo = re.match(r"# (.+)", pm.read_text(encoding="utf-8")) if pm.is_file() else None
    nombre = a.nombre or (titulo.group(1).strip() if titulo else None)
    if not nombre:
        sys.exit(f"{raiz} no es todavía un proyecto: dale nombre con --nombre \"…\"")
    for c in CARPETAS:
        (raiz / c).mkdir(parents=True, exist_ok=True)
    datos = {"proyecto": nombre, "cliente": a.cliente or "—", "direccion": a.direccion or "—",
             "tipo": a.tipo or "nuevo", "fecha": datetime.date.today().isoformat()}
    destinos = {"proyecto.md": pm, "funcional.md": raiz / "analisis" / "funcional.md",
                "tecnico.md": raiz / "analisis" / "tecnico.md", "decisiones.md": raiz / "analisis" / "decisiones.md"}
    if a.sin_funcional and not a.df_cliente:
        sys.exit("--sin-funcional va con --df-cliente: sin funcional, el proyecto necesita el DF del cliente")
    if a.sin_funcional and a.con_funcional:
        sys.exit("--sin-funcional y --con-funcional no van juntos")
    # solo el DF del cliente: nadie tiene que rellenar los otros dos. Un proyecto que ya es así (DF del cliente sin
    # funcional) lo sigue siendo al volver a lanzar iniciar, salvo que se pida el funcional
    solo_df = (raiz / "analisis" / "df-cliente.md").is_file() and not destinos["funcional.md"].exists()
    if (a.df_cliente and a.sin_funcional) or (solo_df and not a.con_funcional):
        del destinos["funcional.md"], destinos["tecnico.md"]
        if solo_df and not a.sin_funcional:
            print("= solo el DF del cliente: no se crean funcional.md ni tecnico.md (para añadirlos, --con-funcional)")
    for plantilla, destino in destinos.items():
        if destino.exists():
            print(f"= {destino} (ya existe, no se toca)")
            continue
        texto = (PLANTILLAS / plantilla).read_text(encoding="utf-8")
        for k, v in datos.items():
            texto = texto.replace("{" + k + "}", v)
        mo.escribe(destino, texto)
        print(f"+ {destino}")
    if a.df_cliente:   # el DF del cliente y sus dos ficheros, con lo que se sabe; el resto, pendiente de confirmar
        hoy = datetime.date.today()
        datos_c = {"proceso": a.proceso or nombre, "proyecto": nombre, "codigo": "pendiente de confirmar",
                   "ciudad": "pendiente de confirmar", "mes y año": f"{MESES[hoy.month - 1]} {hoy.year}"}
        for plantilla in DF_CLIENTE:
            destino = raiz / "analisis" / plantilla
            if destino.exists():
                print(f"= {destino} (ya existe, no se toca)")
                continue
            texto = (PLANTILLAS / plantilla).read_text(encoding="utf-8")
            for k, v in datos_c.items():
                texto = texto.replace("{" + k + "}", v)
            mo.escribe(destino, texto)
            print(f"+ {destino}")
    print(f"Carpetas: {', '.join(CARPETAS)}")
    # lo que solo se escribe si falta: qué no se sube, que git no cambie los finales de línea y el CLAUDE.md que hace
    # que Claude Code lea AGENTS.md
    for destino, texto in ((raiz / ".gitignore", (PLANTILLAS / "gitignore").read_text(encoding="utf-8")),
                           (raiz / ".gitattributes", SIN_CONVERTIR), (raiz / "CLAUDE.md", f"@{GUIA}\n")):
        if not destino.exists():
            escribe(destino, texto)
            print(f"+ {destino}")
        elif destino.name == "CLAUDE.md" and not RX_IMPORTA.search(destino.read_text(encoding="utf-8", errors="replace")):
            print(f"= {destino} (ya existe, no se toca): no importa {GUIA}; añádele una línea «@{GUIA}»")
        else:
            print(f"= {destino} (ya existe, no se toca)")
    poner_al_dia(raiz)
    repositorio(raiz)
    if a.confiar:
        confiar(raiz)


def confiar(raiz):
    """La carpeta del proyecto, de confianza para Claude Code. Es un repositorio git propio y no hereda la de la carpeta
    de arriba, así que una sesión en segundo plano no arrancaba («Workspace not trusted»). La vía que documenta Claude
    Code fuera de su diálogo es `projects["<raíz>"].hasTrustDialogAccepted` en ~/.claude.json. Solo si la carpeta no
    trae nada que la confianza active sin revisarlo (sus ajustes de Claude Code, sus servidores MCP): eso lo enseña el
    diálogo."""
    activa = [r for r in (".claude/settings.json", ".claude/settings.local.json", ".mcp.json") if (raiz / r).is_file()]
    if activa:
        print(f"· No se marca de confianza: trae {', '.join(activa)}, que se revisan en el diálogo de Claude Code. "
              "Abre la carpeta una vez con Claude Code y acéptalo")
        return
    cfg = pathlib.Path(os.environ.get("CLAUDE_CONFIG_DIR") or pathlib.Path.home()) / ".claude.json"
    clave = raiz.resolve().as_posix()
    provisional = cfg.with_name(f"{cfg.name}.proyecto-py-{os.getpid()}")   # propio: dos iniciar a la vez no lo comparten
    hecho = False
    try:
        # Claude Code también escribe este fichero, entero: si cambia entre leerlo y sustituirlo, se vuelve a leer, para no
        # borrar lo que guardó otra sesión. Queda el instante entre la última lectura y la sustitución
        for _ in range(5):
            antes = lee_config(cfg)
            datos = json.loads(antes) if antes else {}
            datos.setdefault("projects", {}).setdefault(clave, {})["hasTrustDialogAccepted"] = True
            with open(provisional, "w", encoding="utf-8", newline="\n") as f:   # como lo guarda Claude Code
                f.write(json.dumps(datos, ensure_ascii=False, indent=2))
            if lee_config(cfg) == antes:
                os.replace(provisional, cfg)      # entero o nada
                hecho = json.loads(lee_config(cfg))["projects"][clave].get("hasTrustDialogAccepted") is True
                break
    except (OSError, ValueError, KeyError, AttributeError) as e:
        print(f"· No se pudo marcar de confianza en {cfg} ({e}): abre la carpeta una vez con Claude Code y acéptalo")
        return
    finally:
        if provisional.exists():
            provisional.unlink()
    print(f"+ De confianza para Claude Code: {clave}" if hecho else
          f"· {cfg} cambiaba mientras se escribía: repite con --confiar")
    if hecho:
        print("  Si una sesión de Claude Code abierta la pisa al guardar su configuración, repite con --confiar")


def lee_config(cfg):
    """El texto de la configuración de Claude Code, o "" si no existe."""
    return cfg.read_text(encoding="utf-8") if cfg.is_file() else ""


def escribe(ruta, texto):
    """Escribe un fichero generado, con finales de línea \\n en cualquier sistema para que sea el mismo en todos; False si
    ya decía eso y no lo toca."""
    if ruta.is_file() and ruta.read_text(encoding="utf-8", errors="replace") == texto:
        return False
    ruta.parent.mkdir(parents=True, exist_ok=True)
    mo.escribe(ruta, texto)
    return True


def version_plugin():
    """La versión del plugin, o None en una copia suelta de la skill."""
    try:
        return json.loads(MANIFIESTO.read_text(encoding="utf-8"))["version"]
    except (OSError, ValueError, KeyError):
        return None


def orden_version(v):
    """«0.7.0-beta.4» → (0, 7, 0, "beta", 4), para saber cuál es posterior (la final, después de sus alfas y betas);
    None si no tiene esa forma."""
    m = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)(?:-([a-z]+)\.?(\d*))?", v or "")
    return m and (int(m.group(1)), int(m.group(2)), int(m.group(3)), m.group(4) or "~", int(m.group(5) or 0))


def version_generada(ruta):
    """La versión del plugin que generó un fichero, de su primera línea; None si no existe o no lo generó el plugin."""
    try:
        with open(ruta, encoding="utf-8", errors="replace") as f:
            m = RX_GENERADO.match(f.readline())
    except OSError:
        return None
    return m.group(1) if m else None


def generados(version):
    """{ruta en el proyecto: texto} de lo que se genera entero: AGENTS.md, de su plantilla y con una línea por flujo de
    los que hay en el plugin (su título y su «Cuándo»), y la copia de cada flujo, con una línea tras «Empieza» que dice
    de dónde salen sus órdenes (issues.ORDENES, como en AGENTS.md)."""
    marca = (f"<!-- appian-analisis-funcional {version or 'sin-version'} · Generado por proyecto.py iniciar: no se edita. "
             "Lo propio del proyecto va en proyecto.md -->\n")
    copias, filas = {}, []
    for f in sorted(FLUJOS.glob("F*.md"), key=lambda f: mo.numero(f.stem.split("-")[0])):
        texto = RX_TAREA.sub("", f.read_text(encoding="utf-8"))
        cuando = re.search(r"^\*\*Cuándo\.\*\* (.+)$", texto, re.M)
        filas.append(f"- [{texto.splitlines()[0].lstrip('# ')}]({COPIA_FLUJOS}/{f.name}): "
                     f"{cuando.group(1).strip() if cuando else '—'}")
        texto = re.sub(r"(?m)^(\*\*Empieza\.\*\* .*)$", lambda x: f"{x.group(1)}\n**Órdenes.** {iss.ORDENES}", texto, count=1)
        copias[f"{COPIA_FLUJOS}/{f.name}"] = marca + texto
    guia = RX_TAREA.sub("", (PLANTILLAS / "agentes.md").read_text(encoding="utf-8"))
    return {GUIA: marca + guia.replace("{ordenes}", iss.ORDENES).replace("{flujos}", "\n".join(filas)), **copias}


def poner_al_dia(raiz):
    """AGENTS.md y los flujos, con la versión de este plugin. No pisa un fichero con ese nombre que no generó el plugin,
    ni lo que generó una versión posterior (otra persona del equipo tiene el plugin más nuevo, o esta copia de la skill
    no sabe su versión): los dos irían deshaciendo lo del otro."""
    version = version_plugin()
    nuevos = generados(version)
    en_proyecto = {r: version_generada(raiz / r) for r in nuevos}
    actual = orden_version(version)
    posterior = [v for v in set(en_proyecto.values())
                 if orden_version(v) and (actual is None or orden_version(v) > actual)]
    escribe_localizador(raiz)
    if posterior:
        print(f"= {raiz / GUIA} y los flujos son de la versión {max(posterior, key=orden_version)} del plugin, posterior "
              f"a la de este equipo ({version or 'sin versión'}): no se tocan; actualiza el plugin")
        return
    ajenos = [r for r in nuevos if (raiz / r).exists() and not en_proyecto[r]]
    cambiados = [r for r, texto in nuevos.items() if r not in ajenos and escribe(raiz / r, texto)]
    retirados = [f for f in sorted((raiz / COPIA_FLUJOS).glob("*.md"))   # un flujo que el plugin ya no tiene
                 if f"{COPIA_FLUJOS}/{f.name}" not in nuevos and version_generada(f)]
    for f in retirados:
        f.unlink()
    que = f"{raiz / GUIA} y {raiz / COPIA_FLUJOS} ({len(nuevos) - 1} flujos)"
    if not (cambiados or retirados):
        print(f"= {que}: ya están al día con la versión {version or 'sin versión'} del plugin")
    else:
        print(f"{'~' if any(en_proyecto.values()) else '+'} {que}, con la versión {version or 'sin versión'} del plugin")
    for r in ajenos:
        print(f"= {raiz / r} no lo generó el plugin y no se toca: para que se genere, quítalo o cámbiale el nombre")


git = mo.git   # las órdenes de git, sin terminal y sin preguntar nunca (modelo.py)


def repositorio(raiz):
    """Deja el proyecto como repositorio git, en la rama main, si no lo es ya. No crea uno dentro de otro, no confirma
    nada y no toca un repositorio que ya existe."""
    if not shutil.which("git"):
        print("· Sin git en este equipo no se crea el repositorio: instálalo y repite «proyecto.py iniciar»")
        return
    dentro = git(raiz, "rev-parse", "--show-toplevel")
    if dentro is not None:
        print("= repositorio git (ya lo es)" if (raiz / ".git").exists() else
              f"= repositorio git: la carpeta ya está dentro de uno ({dentro.strip()}) y no se crea otro dentro")
        return
    if git(raiz, "init", "--quiet") is None or git(raiz, "symbolic-ref", "HEAD", "refs/heads/main") is None:
        print("· No se pudo crear el repositorio (git init): créalo a mano en la carpeta del proyecto")
        return
    print("+ repositorio git, en la rama main. Falta decirle dónde se sube: git remote add origin <URL>; después, "
          "revisa lo que excluye .gitignore, añade lo que quieras versionar, git commit y git push -u origin main")


def avisos_repositorio(raiz):
    """Lo que no está confirmado o subido y lo que hay en el remoto sin traer. Son avisos: sin git, sin repositorio o
    sin remoto no falla. Al remoto se le pregunta como mucho ESPERA_REMOTO segundos; sin red o sin acceso, se compara
    con lo último que se trajo y se dice."""
    if not shutil.which("git"):
        return ["sin git en este equipo no se sabe qué está subido"]
    con_remoto = bool((git(raiz, "remote") or "").strip())
    consultado = con_remoto and git(raiz, "fetch", "--quiet", "--all", espera=ESPERA_REMOTO, salida=False) is not None
    situacion = git(raiz, "--no-optional-locks", "status", "--porcelain=v2", "--branch", "--", ".")
    if situacion is None:
        return []
    lineas = situacion.splitlines()
    cab = dict(l[2:].split(" ", 1) for l in lineas if l.startswith("# ") and " " in l[2:])
    rama, cambios = cab.get("branch.head", "main"), sum(1 for l in lineas if l and not l.startswith("#"))
    plural = lambda n, palabra: f"{n} {palabra}{'' if n == 1 else 's'}"
    avisos = [f"{plural(cambios, 'cambio')} sin confirmar (git add y git commit)"] if cambios else []
    if not con_remoto:
        avisos.append(f"sin remoto, nada está subido (git remote add origin <URL> y git push -u origin {rama})")
    elif not rama.startswith("("):   # con «(detached)» no hay rama activa ni con qué comparar
        # la rama del remoto que sigue esta o, si se subió sin -u, la del mismo nombre que se conozca de un remoto
        sigue = cab.get("branch.upstream")
        conocidas = [] if sigue else (git(raiz, "for-each-ref", "--format=%(refname:short)", f"refs/remotes/*/{rama}")
                                      or "").split()
        suya = sigue or (conocidas[0] if conocidas else None)
        cuenta = (git(raiz, "rev-list", "--left-right", "--count", f"HEAD...{suya}") or "").split() if suya else []
        if len(cuenta) != 2:
            avisos.append(f"la rama {rama} no está en el remoto, nada está subido (git push -u origin {rama})")
        else:
            a_donde = "" if sigue else " " + suya.replace("/", " ", 1)   # sin -u, git pide decir el remoto y la rama
            if int(cuenta[0]):
                avisos.append(f"{plural(int(cuenta[0]), 'commit')} sin subir a {suya} "
                              f"(git push{' -u' + a_donde if a_donde else ''})")
            if int(cuenta[1]):
                avisos.append(f"va {plural(int(cuenta[1]), 'commit')} por detrás de {suya} (git pull{a_donde})")
    if con_remoto and not consultado:
        avisos.append("no se pudo consultar el remoto (sin red o sin acceso): se compara con lo último que se trajo")
    return avisos


def avisos_proyecto(raiz):
    """Los avisos de `estado` sobre el repositorio del proyecto y lo que genera `iniciar`: lo que falta, lo que no está
    subido, AGENTS.md o los flujos de otra versión, un CLAUDE.md que no importa AGENTS.md y filas de historial fuera de tabla."""
    version = version_plugin()
    flujos = [f"{COPIA_FLUJOS}/{f.name}" for f in FLUJOS.glob("F*.md")]
    es_repo = not shutil.which("git") or git(raiz, "rev-parse", "--is-inside-work-tree") is not None
    generado = {r: version_generada(raiz / r) for r in [GUIA, *flujos] if (raiz / r).is_file()}
    ajenos, otras = sorted(r for r, v in generado.items() if not v), sorted({v for v in generado.values() if v} - {version})
    # generado por una versión posterior del plugin: la lista de flujos es la suya, y `iniciar` no lo toca
    actual = orden_version(version)
    posterior = bool(actual) and any(orden_version(v) and orden_version(v) > actual for v in otras)
    faltan = ["ser un repositorio git"] if not es_repo else [
        r for r in (".gitignore", ".gitattributes") if not (raiz / r).is_file()]
    faltan += [r for r in (GUIA, "CLAUDE.md") if not (raiz / r).is_file() and not (posterior and r == GUIA)]
    faltan += [f"algún flujo de {COPIA_FLUJOS}/"] if not posterior and any(r not in generado for r in flujos) else []
    avisos = [f"Al proyecto le falta {', '.join(faltan)}: lanza «proyecto.py iniciar <p>», que lo añade sin tocar lo demás"
              ] if faltan else []
    localizador = raiz / LOCALIZADOR
    try:
        dato = json.loads(localizador.read_text(encoding="utf-8"))
        ruta = dato.get("ruta") if isinstance(dato, dict) else None
        if not isinstance(ruta, str) or not ruta.strip():
            raise ValueError("falta una ruta válida")
        plugin = pathlib.Path(ruta).expanduser()
        if not plugin.is_absolute():
            plugin = raiz / plugin
        valido = (plugin / "skills" / "appian-functional-analyst" / "scripts" / "proyecto.py").is_file()
    except (OSError, ValueError, RuntimeError):
        valido = False
    if not valido and localizador.is_file():
        # la ruta de otra copia del plugin que ya no existe (al actualizarlo, o la temporal de otra sesión): este script
        # es un plugin que sí existe, y el localizador es local y no se sube. Si no hay localizador, lo crea iniciar
        escribe_localizador(raiz)
        avisos.append(f"Localizador: {LOCALIZADOR} no apuntaba a un plugin disponible; ahora apunta a "
                      f"{SKILL.parents[1].resolve()}, el que acaba de ejecutarse")
    elif not valido:
        avisos.append("Localizador: .appian-plugin.json falta, no es válido o no apunta a un plugin disponible: "
                      'desde la carpeta del proyecto, lanza «python "<ruta>/skills/appian-functional-analyst/scripts/'
                      'proyecto.py" iniciar .» con la ruta del plugin instalado para regenerarlo')
    avisos += [f"Repositorio: {x}" for x in (avisos_repositorio(raiz) if es_repo else [])]
    if ajenos:
        avisos.append(f"{', '.join(ajenos)} no lo generó el plugin y «proyecto.py iniciar» no lo toca: para que lo genere, "
                      "quítalo o cámbiale el nombre")
    if otras and version:
        avisos.append(f"{GUIA} y los flujos son de otra versión del plugin ({', '.join(otras)}; la de este equipo, {version}): "
                      + ("actualiza el plugin" if posterior else "lanza «proyecto.py iniciar <p>», que los pone al día"))
    claude = raiz / "CLAUDE.md"
    if claude.is_file() and not RX_IMPORTA.search(claude.read_text(encoding="utf-8", errors="replace")):
        avisos.append(f"CLAUDE.md no importa {GUIA}: añádele una línea «@{GUIA}»")
    for nombre, titulo in (("proyecto.md", "Fuentes procesadas"), ("analisis/decisiones.md", "Versiones")):
        ruta = raiz / nombre
        if not ruta.is_file():
            continue
        lineas = ruta.read_text(encoding="utf-8").split("\n")
        bloque = _bloque_tabla(lineas, titulo)
        if bloque is None:
            continue
        fuera = []
        for i in range(bloque[1], len(lineas)):
            if lineas[i].startswith("## "):
                break
            if lineas[i].startswith("|"):
                fuera.append(str(i + 1))
        if fuera:
            avisos.append(f"Historial: {nombre}, sección «{titulo}», líneas {', '.join(fuera)} fuera de la tabla: "
                          "no se cuentan. Si son historial, únelas a la tabla; si no, conserva el texto fuera de ella")
    return avisos


def _bloque_tabla(lineas, titulo):
    """Inicio y fin exclusivo del mismo bloque pipe para leerlo y añadir filas."""
    ini = next((i + 1 for i, l in enumerate(lineas) if l.strip() == f"## {titulo}"), None)
    if ini is None:
        return None
    while ini < len(lineas) and not lineas[ini].startswith(("|", "## ")):
        ini += 1
    fin = ini
    while fin < len(lineas) and lineas[fin].startswith("|"):
        fin += 1
    return (ini, fin) if fin > ini else None


def tabla(texto, titulo):
    lineas = texto.split("\n")
    bloque = _bloque_tabla(lineas, titulo)
    if bloque is None:
        return []
    filas = [mo.celdas(l) for l in lineas[bloque[0]:bloque[1]]]
    return [f for f in filas[2:] if any(f)]


def estado(a):
    raiz = pathlib.Path(a.carpeta)
    pm = raiz / "proyecto.md"
    texto = pm.read_text(encoding="utf-8") if pm.exists() else ""
    m = mo.Proyecto(raiz)
    print(f"# {texto.splitlines()[0][2:] if texto else raiz.name}")
    v = m.version("F")
    vs = f"{v[0]}.{v[1]}" if v else "—"
    print(f"Análisis: versión {vs}")
    cliente = re.search(r"Cliente:\s*([^·\n]+)", texto)
    marcas = sorted(f"prototipo/{b.name}" for b in (raiz / "prototipo").glob("brand-*.json"))
    print(f"Cliente: {cliente.group(1).strip() if cliente else '—'} · Marca: {', '.join(marcas) or 'sin marca'}")
    entregado = RX_ENTREGADO.search(texto)
    if entregado:   # el Word lo genera df_docx.js (cambios.md §5): aquí solo se informa
        fecha = f" ({entregado.group(2)})" if entregado.group(2) else ""
        print(f"DF en Word: último enviado {entregado.group(1)}{fecha}, versión actual {vs}")
    vdf = version_df(raiz)
    if vdf:
        ent_c, pend_c = RX_ENTREGADO_C.search(texto), pendientes_df(raiz)
        enviado = ""
        if ent_c:
            enviado = f", último enviado {ent_c.group(1)}" + (f" ({ent_c.group(2)})" if ent_c.group(2) else "")
        print(f"DF del cliente: versión {vdf[0]}.{vdf[1]}{enviado}; pendiente de confirmar: {len(pend_c)}"
              + (f" ({', '.join(pend_c)})" if pend_c else ""))
    for x in avisos_proyecto(raiz):
        print(f"· {x}")

    # informes de impacto: los pendientes; las PAN de un cambio aprobado (✔) en una versión posterior al prototipo que se
    # enseñó (el último prototipo/app-vX.Y.json; sin ninguno, todas), que el prototipo rehace; y las fuentes que cuentan
    # como procesadas aunque no estén en la tabla: la de un informe «sin cambios» y la que cita una Decisión («✔ FU-09»)
    ensenadas = [tuple(map(int, x.groups())) for b in (raiz / "prototipo").glob("app-v*.json")
                 for x in [re.match(r"app-v(\d+)\.(\d+)\.json$", b.name)] if x]
    ultima = max(ensenadas) if ensenadas else None
    aprobadas, procesadas, pendientes = set(), {f[0] for f in tabla(texto, "Fuentes procesadas")}, []
    unidades_leidas = un.leer(raiz) or []
    procesadas |= {f for u in unidades_leidas for f in re.findall(r"FU-\d+", u.aprobada)}
    cerradas = {u.id for u in unidades_leidas if u.estado in (un.PRODUCCION, un.DESCARTADA)}
    for nombre, t, puntos, _ in mo.informes(raiz):
        if nombre in cerradas:   # la ficha de una URG ya pasada a producción (o descartada) no queda pendiente
            continue
        # «Estado: pendiente» o «Estado: aplicado en 1.2; pendientes de aprobación: puntos 4 y 7» (actualizacion.md)
        e = mo.estado_informe(t)
        if re.search(r"pendientes? de aprobaci[oó]n:\s*puntos?\s+\d", e, re.I):
            pendientes.append(f"· {nombre}.md: {e}")
        elif re.match(r"pendiente", e, re.I):
            pendientes.append(f"· {nombre}.md: informe pendiente de aprobar o de aplicar")
        if re.match(r"sin cambios", e, re.I):
            procesadas |= set(re.findall(r"FU-\d+", nombre))
        procesadas |= {x for f in puntos for x in re.findall(r"FU-\d+", f.get("decision", ""))}
        aplicado = re.match(r"aplicado en v?(\d+)\.(\d+)", e, re.I)
        if aplicado and (ultima is None or tuple(map(int, aplicado.groups())) > ultima):
            aprobadas |= {x for f in puntos if "✔" in f.get("decision", "")
                          and f.get("tipo", "").upper() not in ("VALIDA", "CONFIRMA")   # no cambian la pantalla
                          for col in ("encaja en", "cambio propuesto") for x in mo.ids_en(f.get(col, ""))
                          if x.startswith("PAN-")}
    catalogadas = sorted({re.match(r"(FU-\d+)", f.name).group(1) for f in (raiz / "fuentes").glob("FU-*.md")})
    sin = [x for x in catalogadas if x not in procesadas]
    print(f"Fuentes: {len(catalogadas)} catalogadas, {len(procesadas)} procesadas" +
          (f"; sin procesar: {', '.join(sin)}" if sin else ""))
    for x in pendientes:
        print(x)
    unidades(un.Contexto(m))

    if not m.docs:
        print("Sin análisis todavía.")
        return
    pc = sorted(p.id for p in m.vigentes("PC"))
    pt = sorted(p.id for p in m.vigentes("PT"))
    print(f"Pendiente de confirmar: {len(pc)}" + (f" ({', '.join(pc)})" if pc else ""))
    print(f"Pendientes técnicos: {len(pt)}" + (f" ({', '.join(pt)})" if pt else ""))
    pan = sorted(p.id for p in m.vigentes("PAN"))
    sin_cap = [p for p in pan if not re.search(r"!\[[^\]]*\]\([^)]+\)", m.texto(p))]
    print(f"Pantallas: {len(pan)}" + (f"; sin captura: {', '.join(sin_cap)}" if sin_cap else ""))
    conf = [p for p in pan if m.piezas[p].estado == "🔒"]
    if conf:
        print(f"Pantallas validadas por el cliente (🔒; no se cambian sin el visto bueno del analista): {', '.join(conf)}")
        cambian = [p for p in conf if p in aprobadas]
        if cambian:
            desde = f"después de app-v{ultima[0]}.{ultima[1]}.json" if ultima else "(sin app-vX.Y.json)"
            print(f"  con un cambio aprobado {desde}, el prototipo las rehace: {', '.join(cambian)}")
        quedan = [p for p in conf if p not in aprobadas]
        print(f"  para el prototipo: --confirmadas {','.join(quedan)}" if quedan else
              "  para el prototipo: ninguna va en --confirmadas")
    if "T" in m.docs:
        tv = m.version("T")
        empezado, _ = mo.estado_tecnico(m)
        print("Técnico: " + (f"versión {tv[0]}.{tv[1]}" if tv else "sin versión") + ("" if empezado else ", sin empezar"))
    # El apartado entero, hasta el siguiente o el final: un párrafo partido o una lista no se cortan (paso 3)
    sig = re.search(r"^## Siguiente paso[ \t]*\n(.*?)(?=^## |\Z)", texto, re.M | re.S)
    lineas = sig.group(1).strip().split("\n") if sig and sig.group(1).strip() else []
    if lineas:
        print(f"Siguiente paso: {lineas[0].strip()}"
              + "".join(f"\n  {l.rstrip()}" if l.strip() else "\n" for l in lineas[1:]))


def unidades(ctx):
    """Las unidades en curso de analisis/cambios.md con sus fuentes, versiones y objetos, que no se guardan: se derivan."""
    if not ctx.hay:
        return
    curso = [u for u in ctx.unidades if u.estado in un.EN_CURSO]
    print(f"Unidades en curso (analisis/cambios.md; references/cambios.md): {len(curso) or 'ninguna'}")
    for u in curso:
        fu = sorted({x for n in ctx.informes_de(u.id) for x in re.findall(r"(?:FU|URG)-\d+", n)}, key=mo.numero)
        vs = ", ".join(f"{v[0]}.{v[1]}" for v in ctx.versiones_de(u.id))
        obj = ctx.cambian(u.id) if not u.urgente else ctx.objetos_urg(u.id)
        if u.id == ctx.sin_id and not fu:   # la construcción inicial no tiene informes: es todo el análisis
            fu = ["todas las del análisis inicial"]
            vs = vs or (f"{u.aprobada_en[0]}.{u.aprobada_en[1]}, al aprobarla" if u.aprobada_en else "")
        print(f"  {u.id} · {u.titulo} · {u.estado} · fuentes: {', '.join(fu) or '—'} · versión: {vs or '—'}"
              f" · objetos: {', '.join(obj) or '—'}")
        validados = ctx.validados_ia(u.id)
        if validados:   # la línea del JP: lo que no la hizo crecer por ser «sin efecto»; se vacía al volver a aprobarla
            print(f"    validados por la IA desde su aprobación, sin efecto en alcance, esfuerzo ni riesgo: "
                  f"{', '.join(validados)}")
            for n in validados:   # lo que citan de datos, seguridad o integraciones no la para, pero el JP lo ve
                avisos = ctx.avisos_sin_efecto(n, u.id)
                if avisos:
                    print(f"      {n} cita {', '.join(avisos)}: revísalo si cambia quién ve qué, los datos o un contrato")
        for g, objs in ctx.reaplicar(u.id):
            print(f"    reaplicar {g} en {', '.join(objs)} antes de marcarla Construida (--reaplicada {g})")
        for x in avisos_qa(ctx, u.id) if u.estado == un.CONSTRUIDA else []:
            print(f"    {x}")
    for n in ctx.sin_unidad():
        print(f"· impacto/{n}.md no dice «Cambio:» y hay varias unidades Abiertas: ¿de cuál es?")


def avisos_qa(ctx, uid):
    """Lo que `estado` avisa del último QA de una unidad Construida (qa/<U>/resultado.json), sin bloquear (B3): los
    escenarios que fallan y nadie ha marcado como no necesarios, cuyas issues vuelven a pendiente, y lo que le falta
    (issues.avisos_qa: sin repetir, sin guion…). [] si no tiene QA o no se pueden calcular sus issues."""
    if not (ctx.m.raiz / "qa" / uid / "resultado.json").is_file():
        return []
    try:
        plan = iss.calcula(ctx.m, ctx, uid)
    except iss.NoSePuede:
        return []
    fallan = [f"{c} ({i.id})" for i in plan.issues for c in iss.falla_en_qa(ctx.m.raiz, uid, i, plan.marcas)]
    return ([f"su QA falla en {', '.join(fallan)} (qa/{uid}/resultado.json): esas issues vuelven a pendiente y se "
             f"corrigen como cualquier otra («indice.py issues <p> {uid} --siguiente»)"] if fallan else []) \
        + iss.avisos_qa(ctx.m.raiz, plan)


def _copia(raiz, m, df=False):
    """La copia de la versión vigente antes de cambiarla: el funcional, el técnico y decisiones.md en versiones/vX.Y/
    o, con df, el DF del cliente y sus dos ficheros en versiones/df-cliente-vX.Y/."""
    if df:
        v = version_df(m.raiz)
        if not v:
            sys.exit("analisis/df-cliente.md no existe o no tiene «Versión: x.y» (se crea con iniciar --df-cliente)")
        destino, nombres = m.raiz / "versiones" / f"df-cliente-v{v[0]}.{v[1]}", DF_CLIENTE
    else:
        v = m.version("F")
        if not v:
            sys.exit("funcional.md no tiene «Versión: x.y»")
        destino, nombres = raiz / "versiones" / f"v{v[0]}.{v[1]}", mo.DOCS.values()
    destino.mkdir(parents=True, exist_ok=True)
    for nombre in nombres:
        f = m.analisis / nombre
        if f.exists():
            shutil.copy2(f, destino / nombre)
    return v, destino


def copia(a):
    raiz = pathlib.Path(a.carpeta)
    v, destino = _copia(raiz, mo.Proyecto(raiz), a.df_cliente)
    if a.df_cliente:
        print(f"Copia del DF del cliente {v[0]}.{v[1]} en {destino}.")
        return
    print(f"Copia de la versión {v[0]}.{v[1]} en {destino}. Al terminar: comprobar.py {raiz} --anterior {destino}")


RX_VERSION = re.compile(r"(Versi[oó]n:\s*v?)(\d+)\.(\d+)")


def anade_fila(texto, titulo, fila):
    """Añade una fila al final de la tabla de la sección «## <titulo>» (tras su cabecera si está vacía)."""
    lineas = texto.split("\n")
    bloque = _bloque_tabla(lineas, titulo)
    if bloque is None:
        return None
    fin = bloque[1]
    return "\n".join(lineas[:fin] + [fila] + lineas[fin:])


def que_es_fuente(e):
    """«Qué es» de una fuente catalogada: su tipo y, si lo hay, el asunto («…») o de quién es («de Jefe de proyecto»)."""
    tipo, detalle = str(e.get("tipo") or "Fuente"), str(e.get("detalle") or "")
    asunto = re.search(r"«[^»]+»", detalle) if detalle.lower().startswith("correo") else None
    if asunto:
        return f"{tipo} {asunto.group(0)}"
    if detalle.startswith("de "):
        return f"{tipo} {detalle.split(',')[0]}"
    return tipo


def citada(ruta):
    """La ruta tal cual o entre comillas si lleva espacios, para copiar la orden."""
    return f'"{ruta}"' if " " in str(ruta) else str(ruta)


def comprueba_secuencia_version(m, a):
    """Antes de copiar o editar: lo que otro encargo aún construye espera en un informe previo."""
    ctx = un.Contexto(m)
    if not ctx.hay:
        return
    nombres = {pathlib.Path(a.informe).stem} if a.informe else {f.upper() for f in a.fuente}
    ambitos = {}
    for nombre, texto, puntos, _ in ctx.informes:
        if pathlib.Path(nombre).stem not in nombres:
            continue
        for _, unidades in ctx._de_informe(nombre, texto, puntos):
            for uid in unidades:
                ambito = ctx.ambito_secuencia(uid, informe=nombre, solo_decididas=True)
                previo = ambitos.setdefault(uid, {"piezas": set(), "objetos": set()})
                for k in previo:
                    previo[k] |= ambito[k]
    afectadas = {m.raiz_de(p) for decision in a.decision or [] for p in mo.ids_en(decision[1])}
    afectadas -= {p for ambito in ambitos.values() for p in ambito["piezas"]}
    if afectadas:
        abiertas = [u.id for u in ctx.unidades if u.estado == un.ABIERTA]
        uid = next(iter(ambitos)) if len(ambitos) == 1 else abiertas[0] if len(abiertas) == 1 else None
        ambitos.setdefault(uid, {"piezas": set(), "objetos": set()})["piezas"] |= afectadas
    for uid, ambito in ambitos.items():
        u = ctx.por_id.get(uid)
        if u and u.urgente and u.estado == un.ABIERTA and ctx.ficha_urg(uid):
            # La urgencia tiene su propio recorrido: ficha, aprobación del punto y reaplicación en el evolutivo.
            # Solo exime el alcance decidido del informe, nunca un ID URG inventado ni otra pieza de --decision.
            aprobado = {k: set() for k in ambito}
            for nombre in nombres:
                dentro = ctx.ambito_secuencia(uid, informe=nombre, solo_decididas=True, solo_aprobadas=True)
                for k in aprobado:
                    aprobado[k] |= dentro[k]
            ambito = {k: v - aprobado[k] for k, v in ambito.items()}
        bloqueos = [s for s in ctx.solapes_secuencia(uid, ambito) if s["estado"] == un.APROBADA]
        if bloqueos:
            detalle = "; ".join(s["unidad"] + ": " + ", ".join(sorted(s["piezas"] | s["objetos"])) for s in bloqueos)
            sys.exit(f"No se abre versión: la pieza compartida sigue sin construir ({detalle}). "
                     "Deja el segundo cambio Abierto y su propuesta en el informe, sin editar esa pieza. "
                     "Usa el camino completo con informe previo; las piezas independientes pueden continuar")


def es_df_cliente(celda):
    """Una versión del DF del cliente («DF cliente 1.2»): sus filas no son del funcional."""
    return celda.strip().startswith("DF cliente")


# Las versiones y las decisiones del DF del cliente van en decisiones.md, en sus propias secciones: las del funcional
# («Versiones», «Decisiones del cliente») las leen comprobar.py y version --inicial, que no tienen que ver las suyas.
VERSIONES_C, DECISIONES_C = "Versiones del DF del cliente", "Decisiones del DF del cliente"
CABECERA_C = {VERSIONES_C: "| Versión | Fecha | Qué cambia | Fuentes | Aprobación |",
              DECISIONES_C: "| ID | Fecha | Fuente | Tipo | Decisión | Antes | Afecta a | Vigente |"}


def anade_fila_o_seccion(texto, titulo, fila):
    """anade_fila y, si la sección o su tabla no están, las crea (al final del fichero o bajo su título)."""
    nuevo = anade_fila(texto, titulo, fila)
    if nuevo is not None:
        return nuevo
    cab = CABECERA_C[titulo]
    bloque = [cab, "|" + "---|" * (cab.count("|") - 1), fila]
    lineas = texto.rstrip("\n").split("\n")
    k = next((i for i, l in enumerate(lineas) if l.strip() == f"## {titulo}"), None)
    if k is None:
        lineas += ["", f"## {titulo}", ""] + bloque
    else:
        lineas[k + 1:k + 1] = [""] + bloque
    return "\n".join(lineas) + "\n"


def prepara_inicial(m, texto_p, texto_d, cat, fuentes):
    """Primera 1.0: conserva el historial de borradores y la primera versión registrada de cada fuente."""
    vf, vt = m.version("F"), m.version("T")
    # lo del DF del cliente (sus versiones, sus fuentes y su Word) no cuenta: lleva su propia versión
    filas = [f for f in tabla(texto_d, "Versiones") if not es_df_cliente(f[0])]
    versiones = [f[0].strip() for f in filas]
    procesadas = [f for f in tabla(texto_p, "Fuentes procesadas") if not es_df_cliente(f[-1])]
    snapshots = {f.name for f in (m.raiz / "versiones").glob("v*") if not f.name.startswith("df-cliente-")}
    entregados = [w.strip() for x in re.findall(r"^Entregados:[ \t]*(.*)$", texto_p, re.M) for w in x.split(",")
                  if w.strip() and not w.strip().startswith("DF-cliente-")]
    if RX_ENTREGADO.search(texto_p) or any(not un.vacio(x) for x in entregados):
        sys.exit("--inicial no prepara otra primera entrega: el proyecto ya registra un DF entregado")
    if not vf or (vf[0] != 0 and vf != (1, 0)) or (vf[0] == 0 and vf[1] < 1):
        sys.exit("--inicial prepara la primera 1.0 desde un borrador 0.x o una 1.0 aún sin registrar")
    borradores = [int(v.split(".")[1]) for v in versiones if re.fullmatch(r"0\.[1-9]\d*", v)]
    ultimo_borrador = max(borradores, default=1) if vf == (1, 0) else vf[1]
    legado = vf == (0, 1) or (vf == (1, 0) and ultimo_borrador == 1)
    admitidas = ({"0.1", "1.0"} if legado else
                 {v for v in versiones if re.fullmatch(r"0\.[1-9]\d*", v) and int(v.split(".")[1]) <= ultimo_borrador})
    if vf == (1, 0):
        admitidas.add("1.0")
    if not filas or any(len(f) < 5 for f in filas):
        sys.exit("--inicial: revisa la tabla Versiones de decisiones.md: falta o tiene filas incompletas")
    if len(set(versiones)) != len(versiones):
        sys.exit("--inicial: decisiones.md tiene versiones repetidas; conserva una fila por versión")
    if not set(versiones) <= admitidas:
        sys.exit("--inicial: el historial de decisiones.md contiene versiones ajenas a los borradores iniciales")
    if not legado and vf != (1, 0) and f"0.{vf[1]}" not in versiones:
        sys.exit("--inicial: falta en decisiones.md la fila de la versión actual del funcional")
    if (vt not in ((None, (0, 1), (1, 0)) if legado else (None, vf))
            and not (vt == (0, 1) and not mo.estado_tecnico(m)[0])):
        sys.exit("--inicial: la versión del técnico no coincide con el funcional; revisa su cabecera antes de promover")
    if snapshots - ({f"v0.{n}" for n in range(1, ultimo_borrador)} if not legado else set()):
        sys.exit("--inicial: hay copias en versiones/ que no corresponden a los borradores iniciales")
    primeras = {}
    for fila in filas:
        for fu in re.findall(r"FU-\d+", fila[3]):
            anterior = primeras.get(fu)
            if anterior is None or tuple(map(int, fila[0].split("."))) < tuple(map(int, anterior.split("."))):
                primeras[fu] = fila[0]
    ids = [f[0] for f in procesadas]
    if len(set(ids)) != len(ids) or any(len(f) < 5 or not re.fullmatch(r"FU-\d+", f[0])
                                       or f[-1] not in versiones for f in procesadas):
        sys.exit("--inicial no reinterpreta fuentes procesadas con una primera versión ambigua o no inicial")
    for f in procesadas:
        primeras[f[0]] = f[-1]  # la fila existente conserva su primera versión, informe y descripción
    if ((vf == (1, 0) and procesadas) or any(f[-1] == "1.0" for f in procesadas)) and not any(
            fu not in primeras for fu in fuentes):
        sys.exit("--inicial: la primera 1.0 ya tiene esas fuentes registradas; no se registra otra vez sin fuentes nuevas")
    historicas = sorted(primeras, key=lambda fu: tuple(map(int, primeras[fu].split("."))))
    fuentes = list(dict.fromkeys(historicas + fuentes))
    fuera = [f for f in fuentes if f not in cat]
    if fuera:
        sys.exit(f"{', '.join(fuera)} del historial no está en fuentes/: revisa el catálogo antes de preparar la 1.0")
    reutiliza = "1.0" if "1.0" in versiones else "0.1" if vf == (0, 1) and not primeras else None
    return fuentes, primeras, reutiliza


def fuente_de_decision(nuevo, fuentes, primera):
    """La fuente de una fila D: la de --fuente que cita «lo nuevo», si cita una sola; si cita varias o ninguna,
    `primera`, porque la más reciente no es por fuerza la que decide (ingesta-fuentes.md §4 ordena por rango y después
    por fecha). Devuelve (fuente, si la dio la cita). Así, con la reunión y el correo que la corrige en un informe, la
    rectificación que solo cita el correo queda con el correo."""
    citadas = [f for f in dict.fromkeys(re.findall(r"FU-\d+", nuevo)) if f in fuentes]
    return (citadas[0], True) if len(citadas) == 1 else (primera, False)


def marca_validadas(m, decisiones, fuente_de):
    """Las marcas de un VALIDA: cada pieza de «Afecta a» (los rangos, expandidos) pasa de ✅ o 🔶 a 🔒 en cada comentario
    de sus líneas, y suma la cita de la fuente de su fila D (`fuente_de(lo nuevo)`); una línea que cubren varias
    validaciones (un criterio y su historia, o la misma pieza dos veces) suma las de todas. Lo que ya es 🔒, ⚠️ o ❓ no
    se toca. Devuelve (marcas, piezas, sin pieza)."""
    de_pieza = {}
    for d in decisiones:
        if d[0].upper() == "VALIDA":
            fu = fuente_de(d[2])
            for x in mo.ids_en(d[1]):
                de_pieza.setdefault(x, [])
                if fu not in de_pieza[x]:
                    de_pieza[x].append(fu)
    pedidas = set(de_pieza)
    piezas = [m.piezas[x] for x in sorted(pedidas) if x in m.piezas and m.piezas[x].doc != "D"
              and not m.piezas[x].anulada]
    lineas = {}
    for p in piezas:
        for i in range(p.ini, p.fin):
            suyas = lineas.setdefault(p.doc, {}).setdefault(i, [])
            suyas.extend(f for f in de_pieza[p.id] if f not in suyas)
    marcas, tocadas = 0, set()
    for doc, numeros in lineas.items():
        ruta = m.ruta(doc)
        L = ruta.read_text(encoding="utf-8").split(chr(10))
        if len(L) != len(m.docs[doc].lineas):
            continue
        for i in sorted(numeros):
            def cambia(mc, suyas=numeros[i]):
                nonlocal marcas
                c = mc.group(1)
                e = mo.estado_en(c)
                if e not in ("✅", "🔶"):
                    return mc.group(0)
                c = c.replace(e, "🔒", 1).rstrip()
                for fuente in suyas:
                    if fuente not in re.findall(r"FU-\d+", c):
                        c += f"; {fuente}"
                marcas += 1
                tocadas.add((doc, i))
                return f"<!--{c if c.startswith(' ') else ' ' + c} -->"
            L[i] = mo.RX_COMENTARIO.sub(cambia, L[i])
        mo.escribe(ruta, chr(10).join(L))
    hechas = {p.id for p in piezas if any((p.doc, i) in tocadas for i in range(p.ini, p.fin))}
    return marcas, len(hechas), sorted(pedidas - {p.id for p in piezas})


def estado_validado(raiz):
    """Tras un VALIDA: si ninguna pieza vigente del funcional queda sin 🔒 (ni un PC abierto, que es ⚠️ o ❓), «Estado:
    validado» en la cabecera del funcional y en proyecto.md; si no, las que quedan. No toca «DF entregado». Devuelve
    (las que quedan, dónde lo escribió)."""
    m = mo.Proyecto(raiz)
    quedan = sorted(p.id for p in m.piezas.values() if p.doc == "F" and not p.anulada and p.estado in mo.ESTADOS[1:])
    if quedan:
        return quedan, []
    escritos = []
    for ruta, nombre in ((m.ruta("F"), "el funcional"), (raiz / "proyecto.md", "proyecto.md")):
        if not ruta.is_file():
            continue
        lineas = ruta.read_text(encoding="utf-8").split("\n")
        i = next((i for i, l in enumerate(lineas[:12]) if re.search(r"(?:^|·)\s*Estado:", l)), None)
        if i is not None:
            lineas[i] = re.sub(r"(Estado:\s*)[^·\n]*?(?=\s*(?:·|$))", lambda x: x.group(1) + "validado", lineas[i],
                               count=1)
            mo.escribe(ruta, "\n".join(lineas))
            escritos.append(nombre)
    return [], escritos


def version(a):
    """Abre la versión siguiente para aplicar el informe de una o varias fuentes: copia la actual (como copia), sube
    0.1 la del funcional y la del técnico y escribe la fila de la versión en decisiones.md, las D de --decision y cada
    fuente en «Fuentes procesadas» de proyecto.md. No toca ninguna pieza: las edita quien aplica el informe. Lo que no
    puede escribir (falta la tabla) lo dice, para hacerlo a mano."""
    m = mo.Proyecto(pathlib.Path(a.carpeta))
    raiz = m.raiz
    inicial = getattr(a, "inicial", False)
    fuentes = list(dict.fromkeys(f.strip().upper() for f in a.fuente))
    fuente_decision = fuentes[0]  # la procedencia explícita de --decision no depende del orden del historial
    try:
        cat = {f["id"]: f for f in json.loads((raiz / "fuentes" / "indice.json").read_text(encoding="utf-8"))
               .get("fuentes", [])}
    except (OSError, ValueError):
        cat = {}
    fuera = [f for f in fuentes if f not in cat]
    if fuera:
        sys.exit(f"{', '.join(fuera)} no está en fuentes/: catalógala antes con leer_fuentes.py")
    proy, dec = raiz / "proyecto.md", m.ruta("D")
    texto_p = proy.read_text(encoding="utf-8") if proy.exists() else ""
    texto_d = dec.read_text(encoding="utf-8") if dec.exists() else ""
    df = a.df_cliente   # el DF del cliente lleva su propia versión: sus filas dicen «DF cliente x.y»
    if df and inicial:
        sys.exit("--inicial prepara la 1.0 del funcional: no se combina con --df-cliente")
    del_doc = lambda vers: vers.strip().startswith("DF cliente") == bool(df)
    ya = {f[0]: f[-1] for f in tabla(texto_p, "Fuentes procesadas") if f and del_doc(f[-1])}
    primeras, fila_inicial = {}, None
    if inicial:
        fuentes, primeras, fila_inicial = prepara_inicial(m, texto_p, texto_d, cat, fuentes)
    for f in tabla(texto_d, "Versiones") + tabla(texto_d, VERSIONES_C):
        if not del_doc(f[0]):
            continue
        for x in re.findall(r"FU-\d+", f[3] if len(f) > 3 else ""):
            if not inicial:
                ya.setdefault(x, f[0])
    repetidas = [f"{f} (versión {ya[f]})" for f in fuentes if f in ya and not inicial]
    if repetidas:
        sys.exit(f"{', '.join(repetidas)} ya tiene versión: si sigues aplicándola, edita esa versión sin abrir otra (una "
                 "fila D que falte, a mano con el formato de references/actualizacion.md §6)")
    decisiones = a.decision or []
    malas = [d[0] for d in decisiones if d[0].upper() not in mo.TIPOS_D]
    if malas:
        sys.exit(f"--decision {', '.join(malas)}: el tipo es uno de {', '.join(mo.TIPOS_D)}")
    if not df:   # la secuencia de encargos es del funcional, no del DF del cliente
        comprueba_secuencia_version(m, a)
    if inicial:
        v, destino, nueva = (1, 0), None, "1.0"
    else:
        v, destino = _copia(raiz, m, df)
        nueva = f"{v[0]}.{v[1] + 1}"
    nueva_fila = f"DF cliente {nueva}" if df else nueva
    subidos, escrito, a_mano, avisos = [], [], [], []
    for doc, nombre in ((None, "DF del cliente"),) if df else (("F", "funcional"), ("T", "técnico")):
        if doc and (doc not in m.docs or not m.version(doc)):
            continue   # técnico sin empezar
        ruta = m.analisis / "df-cliente.md" if doc is None else m.ruta(doc)
        lineas = ruta.read_text(encoding="utf-8").split("\n")
        i = next(i for i, l in enumerate(lineas[:20]) if RX_VERSION.search(l))
        lineas[i] = RX_VERSION.sub(lambda x: f"{x.group(1)}{nueva}", lineas[i], count=1)
        mo.escribe(ruta, "\n".join(lineas))
        subidos.append(nombre)
    hoy = datetime.date.today().isoformat()
    que = " ".join(a.que.split()).replace("|", "/")
    nuevo_d = None
    if inicial and fila_inicial:
        # Reutiliza la plantilla 0.1 sin fuentes o la 1.0 importada; conserva las filas de borradores ya registrados.
        L = texto_d.split("\n")
        dentro = False
        for i, linea in enumerate(L):
            if linea.startswith("## "):
                dentro = linea.strip() == "## Versiones"
            c = mo.celdas(linea) if dentro and linea.startswith("|") else []
            if len(c) >= 5 and c[0].strip() == fila_inicial:
                c[0] = "1.0"
                c[1] = c[1] if not un.vacio(c[1]) else hoy
                c[2] = c[2] if not un.vacio(c[2]) and c[2].strip() != "Inicio del análisis" else que   # el de la plantilla
                c[3] = ", ".join(dict.fromkeys(re.findall(r"FU-\d+", c[3]) + fuentes))
                L[i] = "| " + " | ".join(c) + " |"
                nuevo_d = "\n".join(L)
                break
    fila_v = f"| {nueva_fila} | {hoy} | {que} | {', '.join(fuentes)} | — |"
    if nuevo_d is None:
        nuevo_d = anade_fila_o_seccion(texto_d, VERSIONES_C, fila_v) if df else anade_fila(texto_d, "Versiones", fila_v)
    if nuevo_d is None:
        a_mano.append(f"la fila de la versión {nueva_fila} en «## Versiones» de decisiones.md")
    else:
        escrito.append("su fila en decisiones.md")
        texto_d = nuevo_d
    ids_d = []
    n = max([int(x) for t in ("Decisiones del cliente", DECISIONES_C) for f in tabla(texto_d, t)
             for x in re.findall(r"^D-(\d+)", f[0])] or [0])
    ancho_d = mo.ancho_ids(m.piezas, "D")

    def fuente_de(nuevo_txt):
        return fuente_de_decision(nuevo_txt, fuentes, fuente_decision)[0]

    varias = len(fuentes) > 1
    for tipo, afecta, nuevo_txt, antes in decisiones:
        fu, por_cita = fuente_de_decision(nuevo_txt, fuentes, fuente_decision)
        fecha_fu = str(cat[fu].get("fecha", ""))[:10] or hoy
        celdas = [" ".join(x.split()).replace("|", "/") for x in (tipo.upper(), nuevo_txt, antes, afecta)]
        fila = (f"| D-{n + 1:0{ancho_d}d} | {fecha_fu} | {fu} | {celdas[0]} | {celdas[1]} | {celdas[2]} | {celdas[3]} "
                "| Sí |")
        nuevo_d = (anade_fila_o_seccion(texto_d, DECISIONES_C, fila) if df
                   else anade_fila(texto_d, "Decisiones del cliente", fila))
        if nuevo_d is None:
            a_mano.append(f"la D de {celdas[0]} {celdas[3]} en «## Decisiones del cliente» de decisiones.md")
            continue
        n += 1
        texto_d = nuevo_d
        # con varias fuentes, la salida dice de cuál es cada fila: la que cita «lo nuevo» o, si no la da una sola cita,
        # la primera, para que lo corrija quien sabe cuál decide
        ids_d.append(f"D-{n:0{ancho_d}d}" + (f" ({fu}, {fecha_fu}" + ("" if por_cita else ": la primera de --fuente")
                                             + ")" if varias else ""))
    if ids_d:
        escrito.append(f"{', '.join(ids_d)} en decisiones.md")
    if texto_d != (dec.read_text(encoding="utf-8") if dec.exists() else ""):
        mo.escribe(dec, texto_d)
    if df and any(d[0].upper() == "VALIDA" for d in decisiones):   # el DF del cliente no tiene piezas 🔒
        avisos.append("VALIDA en el DF del cliente: queda su fila en decisiones.md; el funcional y su estado no cambian")
    elif any(d[0].upper() == "VALIDA" for d in decisiones):
        marcas, n_piezas, sin_pieza = marca_validadas(m, decisiones, fuente_de)
        escrito.append(f"{marcas} marcas a 🔒 en {n_piezas} piezas")
        if sin_pieza:
            a_mano.append(f"las marcas 🔒 de {', '.join(sin_pieza)} (VALIDA: no es una pieza del análisis)")
    informe = (a.informe or ("—" if inicial else f"impacto/{fuentes[0]}.md")).replace("\\", "/")
    for fu in fuentes:
        if inicial and fu in ya:
            continue
        e = cat[fu]
        primera = primeras.get(fu, nueva_fila)
        informe_fu = informe
        if inicial and fu in primeras and not a.informe:
            candidatos = [f"{carpeta}/{fu}.md" for carpeta in ("impacto", "notas")
                          if (raiz / carpeta / f"{fu}.md").is_file()]
            if len(candidatos) == 1:
                informe_fu = candidatos[0]
            elif len(candidatos) > 1:
                print(f"Aviso: {fu} tiene informes exactos en impacto/ y notas/: conserva «—»; revisa cuál corresponde")
        fila = f"| {fu} | {str(e.get('fecha', ''))[:10]} | {que_es_fuente(e).replace('|', '/')} | {informe_fu} | {primera} |"
        nuevo_p = anade_fila(texto_p, "Fuentes procesadas", fila)
        if nuevo_p is None:
            a_mano.append(f"{fu} en «## Fuentes procesadas» de proyecto.md")
        else:
            texto_p = nuevo_p
    if texto_p and texto_p != (proy.read_text(encoding="utf-8") if proy.exists() else ""):
        mo.escribe(proy, texto_p)
        escrito.append(f"{', '.join(fuentes)} en «Fuentes procesadas» de proyecto.md")
    if not df and any(d[0].upper() == "VALIDA" for d in decisiones):   # después de escribir proyecto.md, que lo pisaría
        quedan, escritos = estado_validado(raiz)
        if quedan:
            avisos.append(f"El DF no pasa a «validado»: quedan sin 🔒 {', '.join(quedan)}")
        if escritos:
            escrito.append(f"«Estado: validado» en {' y en '.join(escritos)}")
        if not quedan and len(escritos) < 2:
            a_mano.append("«Estado: validado» donde falta la línea «Estado:» (el funcional o proyecto.md)")
    print(f"Versión {nueva}: {' y '.join(subidos)} en {nueva}" + (f"; {'; '.join(escrito)}" if escrito else "")
          + (f". Copia de la {v[0]}.{v[1]} en {destino}." if destino else ". Primera 1.0, sin incremento ni copia."))
    for x in a_mano:
        print(f"· No hay dónde escribirla, añádela a mano: {x}")
    for x in avisos:
        print(f"· {x}")
    if inicial:
        print(f"Verifica la primera versión: comprobar.py {citada(raiz)} --fuentes {citada(raiz / 'fuentes')}")
        return
    filas_d = "" if ids_d else " y, si hay CAMBIA, ANULA, RESPONDE, VALIDA o ALCANCE, sus filas D"
    if df:
        print(f"Ahora: edita solo los bloques del informe en df-cliente.md, sus filas en df-cliente-fuentes.md y las "
              f"preguntas que se responden o surgen en df-cliente-pendientes.md{filas_d}; escribe {informe} con "
              f"«Estado: aplicado en {nueva_fila}» (references/df-cliente-construir.md §2).")
        return
    print(f"Ahora: edita solo las piezas del informe (indice.py ficha --lineas){filas_d}; escribe {informe} con "
          f"«Estado: aplicado en {nueva}» y verifica:")
    print(f"  comprobar.py {citada(raiz)} --fuentes {citada(raiz / 'fuentes')} "
          + (f"--anterior {citada(destino)} " if destino else "")
          + f"--impacto {citada(raiz / informe)}")


def nombre_df(m, vs):
    """El nombre del Word que escribe df_docx.js por defecto: DF-<título sin tildes ni signos>-v<versión>.docx."""
    tit = re.search(r"^# (.+)$", "\n".join(m.docs["F"].lineas), re.M) if "F" in m.docs else None
    tit = re.sub(r"\s+—\s+Diseño funcional\s*$", "", tit.group(1)) if tit else "Diseño funcional"
    slug = re.sub(r"[^A-Za-z0-9_]+", "-", re.sub(r"[\u0300-\u036f]", "", unicodedata.normalize("NFD", tit))).strip("-")
    return f"DF-{slug}-v{vs}.docx"


def entregados(texto, word):
    """proyecto.md con el fichero en «Entregados: a.docx, b.docx» (tras «DF entregado» o tras la línea del cliente)."""
    lineas = texto.split("\n")
    k = next((i for i, l in enumerate(lineas) if l.startswith("Entregados:")), None)
    if k is None:
        k = next((i for i, l in enumerate(lineas) if "DF entregado:" in l),
                 next((i for i, l in enumerate(lineas) if l.startswith("Cliente:")), 0)) + 1
        lineas.insert(k, "Entregados:")
    ya = [x.strip() for x in lineas[k].split(":", 1)[1].split(",") if x.strip()]
    lineas[k] = "Entregados: " + ", ".join(ya + ([word] if word not in ya else []))
    return "\n".join(lineas)


def word_que_sale(raiz, defecto, pedido, como):
    """El Word que sale hacia el cliente: el de la versión (`defecto`) o, con --word, ese fichero exacto, que tiene que
    ser de este proyecto, unidad y versión (el nombre del de la versión o una revisión suya, …-v1.1-r2.docx, de
    df_docx.js -o) y estar en entregables/. Si no vale o no está, sale con error sin anotar nada."""
    nombre = pathlib.Path(pedido).name if pedido else defecto
    sitio = pathlib.Path(raiz) / "entregables" / nombre
    if pedido and nombre != pedido and (os.path.normcase(str(pathlib.Path(pedido).resolve()))
                                        != os.path.normcase(str(sitio.resolve()))):
        sys.exit(f"{pedido} no es un fichero de entregables/ de este proyecto: --word lleva su nombre o su ruta; "
                 "no se anota nada")
    familia = defecto[:-len(".docx")]
    if nombre != defecto and not re.fullmatch(re.escape(familia) + r"-r\d+\.docx", nombre):
        sys.exit(f"{nombre} no es el Word de esta versión ni una revisión suya ({defecto} o {familia}-r<n>.docx): "
                 "no se anota nada")
    if not sitio.is_file():
        sys.exit(f"No encuentro entregables/{nombre}: genéralo con «{como}» antes de enviarlo; no se anota nada")
    return nombre


def entregar(a):
    """El Word sale hacia el cliente: «DF entregado: <versión> · <fecha>» en proyecto.md (el de un cambio, en la fila de
    su versión en decisiones.md) y el fichero en «Entregados:», que df_docx.js no vuelve a escribir: el de la versión o,
    con --word, el fichero exacto que se envía (una revisión suya). Sin ese Word no anota nada."""
    raiz = pathlib.Path(a.carpeta)
    pm = raiz / "proyecto.md"
    if not pm.exists():
        sys.exit(f"No existe {pm}")
    if a.df_cliente:
        return entregar_df_cliente(raiz, pm, a.word)
    m = mo.Proyecto(raiz)
    v = m.version("F")
    if not v:
        sys.exit("funcional.md no tiene «Versión: x.y»")
    vs, fecha = f"{v[0]}.{v[1]}", datetime.date.today().isoformat()
    texto = pm.read_text(encoding="utf-8")
    if a.cambio:
        return entregar_cambio(a.cambio.upper(), raiz, m, vs, fecha, texto, a.word)
    word = word_que_sale(raiz, nombre_df(m, vs), a.word, f"df_docx.js {raiz}")
    valor = f"DF entregado: {vs} · {fecha}"
    if re.search(r"DF entregado:", texto):
        texto = re.sub(r"DF entregado:[^\n]*?(?=\s+·\s+Estado:|$)", valor, texto, count=1, flags=re.M)
    else:   # tras la línea del cliente o, si no está, tras el título
        lineas = texto.split("\n")
        k = next((i for i, l in enumerate(lineas) if l.startswith("Cliente:")), 0)
        lineas.insert(k + 1, valor)
        texto = "\n".join(lineas)
    texto = entregados(texto, word)
    mo.escribe(pm, texto)
    print(f"{valor} y {word} en {pm}")


def entregar_df_cliente(raiz, pm, pedido=None):
    """El DF del cliente sale hacia el cliente: «DF cliente entregado: <versión> · <fecha>» en proyecto.md, en su propia
    línea, y el Word en «Entregados:», que df_cliente_docx.py no vuelve a escribir: el de la versión o, con --word, el
    fichero exacto que se envía (el de la versión con otro final, -1, -r2…, en entregables/). Sin ese Word no anota nada."""
    v = version_df(raiz)
    if not v:
        sys.exit("analisis/df-cliente.md no existe o no tiene «Versión: x.y»")
    vs = f"{v[0]}.{v[1]}"
    defecto = mo.nombre_df_cliente((raiz / "analisis" / "df-cliente.md").read_text(encoding="utf-8"), vs)
    word = pedido and pathlib.Path(pedido).name or defecto
    sitio = raiz / "entregables" / word
    if pedido and word != pedido and (os.path.normcase(str(pathlib.Path(pedido).resolve()))
                                      != os.path.normcase(str(sitio.resolve()))):
        sys.exit(f"{pedido} no es un fichero de entregables/ de este proyecto: --word lleva su nombre o su ruta; "
                 "no se anota nada")
    familia = defecto[:-len(".docx")]
    if word != defecto and not re.fullmatch(re.escape(familia) + r"-(r?\d+)\.docx", word):
        sys.exit(f"{word} no es el Word de esta versión ni una revisión suya ({defecto} o {familia}-<n>.docx): "
                 "no se anota nada")
    if not sitio.is_file():
        sys.exit(f"No encuentro entregables/{word}: genéralo con «df_cliente_docx.py {raiz}» antes de enviarlo; "
                 "no se anota nada")
    valor = f"DF cliente entregado: {vs} · {datetime.date.today().isoformat()}"
    texto = pm.read_text(encoding="utf-8")
    if "DF cliente entregado:" in texto:
        texto = re.sub(r"DF cliente entregado:[^\n]*", valor, texto, count=1)
    else:   # tras la línea del DF entregado o la del cliente; si no están, tras el título
        lineas = texto.split("\n")
        k = next((i for i, l in enumerate(lineas) if "DF entregado:" in l),
                 next((i for i, l in enumerate(lineas) if l.startswith("Cliente:")), 0))
        lineas.insert(k + 1, valor)
        texto = "\n".join(lineas)
    pend = pendientes_df(raiz)
    if pend:
        print(f"· Quedan preguntas en df-cliente-pendientes.md: {', '.join(pend)}")
    texto = entregados(texto, word)
    mo.escribe(pm, texto)
    print(f"{valor} y {word} en {pm}")


def entregar_cambio(uid, raiz, m, vs, fecha, texto, pedido=None):
    """El DF de un cambio (df_docx.js --cambio): «DF del cambio <U> entregado <fecha>» en la columna «Aprobación» de la
    fila de la versión en decisiones.md (no sale en el Word) y el fichero en «Entregados» de proyecto.md: el de la
    versión o, con --word, el fichero exacto que se envía (una revisión suya)."""
    if uid not in {u.id for u in un.leer(raiz) or []}:
        sys.exit(f"{uid} no está en analisis/cambios.md")
    word = word_que_sale(raiz, nombre_df(m, vs).replace(f"-v{vs}.docx", f"-{uid}-v{vs}.docx"), pedido,
                         f"df_docx.js {raiz} --cambio {uid}")
    dm = m.analisis / "decisiones.md"
    lineas = dm.read_text(encoding="utf-8").split("\n") if dm.is_file() else []
    k = next((i for i, l in enumerate(lineas) if re.match(rf"^\|\s*v?{re.escape(vs)}\s*\|", l)), None)
    if k is None:
        sys.exit(f"decisiones.md no tiene la fila de la versión {vs} en «Versiones»")
    c = mo.celdas(lineas[k])
    nota = f"DF del cambio {uid} entregado {fecha}"
    if nota not in c[-1]:
        c[-1] = nota if c[-1].strip(" —-") == "" else f"{c[-1]} · {nota}"
        lineas[k] = "| " + " | ".join(c) + " |"
        mo.escribe(dm, "\n".join(lineas))
    mo.escribe(raiz / "proyecto.md", entregados(texto, word))
    print(f"{nota}: en la versión {vs} de decisiones.md y {word} en «Entregados» de proyecto.md")


def cambio(a):
    """Mueve una unidad de cambio en analisis/cambios.md. Solo bloquea lo que haría perder trabajo o construir algo
    equivocado (references/cambios.md): aprobar con puntos pendientes o con objetos de otra unidad aprobada sin decisión,
    construir lo que ha crecido desde la aprobación, marcar Construida con issues sin hacer o sin reaplicar una
    corrección urgente, pasar a producción sin construir. Cada error dice la salida. Al aprobarla quedan escritas sus
    issues de construcción, para que existan antes de que nadie vaya a construir."""
    raiz, uid, destino = pathlib.Path(a.carpeta), a.id.upper(), a.estado
    hoy = datetime.date.today().isoformat()
    orden = f"proyecto.py cambio <p> {uid}"

    def no(motivo, salida):
        sys.exit(f"✗ {uid} {destino}: {motivo}. Salida: {salida}")
    if not re.fullmatch(r"(EV|URG)-\d+", uid):
        no("el ID de una unidad es EV-nn (evolutivo) o URG-nn (urgente)", "usa uno de esos, p. ej. EV-02")
    if destino == "construida" and a.manual and a.desatendida:   # --manual no mira las issues ni sus pruebas (B3)
        no("en una sesión desatendida no se marca construida sin verificar (--manual): lo decide una persona",
           f"verifica cada issue (indice.py issues <p> {uid} --siguiente da su orden) y márcala sin --manual, o déjalo "
           "para una persona")
    if destino in ("aprobada", "produccion") and a.desatendida:
        fu = (a.fuente or "").strip().upper()
        if not fu:
            no("en una sesión desatendida no se aprueba ni se pasa a producción sin el visto bueno del jefe de proyecto",
               f"si lo ha dado (también en lo que se pide a la sesión), catalógalo como Aprobación y repite con --fuente FU-nn; "
               "si no, déjalo para él: proyecto.py estado lo lista")
        if (raiz / "fuentes").is_dir() and not list((raiz / "fuentes").glob(f"{fu}*.md")):
            no(f"{fu} no está en fuentes/", f"catalógala antes con leer_fuentes.py y repite con --fuente {fu}")
    m = mo.Proyecto(raiz)
    ctx = un.Contexto(m)
    u = ctx.por_id.get(uid)
    estado_previo = u.estado if u else None
    if destino == "abrir":
        if u:
            no(f"ya existe ({u.estado})", "usa el siguiente ID libre (proyecto.py estado)")
        if not (a.titulo or "").strip():
            no("falta el título", f"{orden} abrir --titulo \"…\"")
        u = un.Unidad(uid, a.titulo.strip(), "Urgente" if uid.startswith("URG") else "Evolutivo", desde=m.version("F"))
        ctx.unidades.append(u)
    elif not u:
        no("no está en analisis/cambios.md", f"ábrela antes: {orden} abrir --titulo \"…\"")
    elif destino == "aprobada":
        if u.urgente:
            no("una URG no se aprueba como unidad: va de Abierta a En producción (references/urgentes.md)",
               f"{orden} produccion --ref \"…\" tras el pase")
        if u.estado == un.CONSTRUIDA and not a.fuente:     # vuelve a Aprobada: una URG obliga a reaplicar
            u.estado, u.construida = un.APROBADA, "—"
        elif u.estado not in (un.ABIERTA, un.APROBADA, un.CONSTRUIDA):
            no(f"está {u.estado}", "un cambio sobre lo que ya está en producción es una unidad nueva: "
               "proyecto.py cambio <p> EV-nn abrir --titulo \"…\"")
        else:
            u.construida = "—" if u.estado == un.CONSTRUIDA else u.construida
            aprobar(a, ctx, u, hoy, no, raiz, orden)
    elif destino == "construida":
        if u.urgente:
            no("una URG no pasa por Construida: va de Abierta a En producción", f"{orden} produccion --ref \"…\"")
        if u.estado != un.APROBADA:
            no(f"está {u.estado}: se marca Construida una unidad Aprobada",
               f"apruébala antes ({orden} aprobada --fuente FU-nn)" if u.estado == un.ABIERTA else
               "ninguna: ya pasó por Construida")
        construir(a, ctx, u, hoy, no, raiz, orden)
    elif destino == "produccion":
        if not (a.ref or "").strip():
            no("falta la referencia del pase", f"{orden} produccion --ref \"<referencia>\"")
        if u.urgente:
            if u.estado != un.ABIERTA:
                no(f"está {u.estado}: una URG pasa a producción desde Abierta", "ninguna: ya está cerrada")
            urgente_a_produccion(ctx, uid, no)
        elif u.estado != un.CONSTRUIDA:
            no(f"está {u.estado}: pasa a producción una unidad Construida",
               f"constrúyela y verifícala antes ({orden} construida)" if u.estado in (un.ABIERTA, un.APROBADA) else
               "ninguna: ya está cerrada")
        fecha = (a.fecha or hoy).strip()   # la del pase, no la del registro: la deriva compara con ella
        if not re.fullmatch(r"\d{4}-\d\d-\d\d", fecha):
            no(f"la fecha del pase «{fecha}» no es AAAA-MM-DD", f"{orden} produccion --ref \"…\" --fecha 2026-10-08")
        u.estado, u.produccion = un.PRODUCCION, f"{fecha} · {a.ref.strip()}"
    elif destino == "descartada":
        if u.estado != un.ABIERTA:
            no(f"está {u.estado}: se descarta una unidad Abierta",
               "lo aprobado o construido que ya no se quiere lo deshace una unidad nueva" if u.estado != un.DESCARTADA
               else "ninguna: ya está descartada")
        hecho = sorted(ctx.piezas_de(uid), key=mo.numero) + ctx.cambian(uid)
        if hecho and not a.informe:
            no(f"tiene cambios aplicados ({', '.join(hecho[:8])})",
               f"aplica un informe que los deshaga y descártala con él: {orden} descartada --informe impacto/FU-nn.md")
        if hecho:
            f = pathlib.Path(a.informe)
            f = f if f.is_file() else raiz / a.informe
            if not f.is_file():
                no(f"no existe {a.informe}", "da la ruta del informe que deshace los cambios (impacto/FU-nn.md)")
            if not mo.normaliza(mo.estado_informe(f.read_text(encoding="utf-8"))).startswith("aplicado"):
                no(f"{f.name} no está aplicado", "aplícalo (actualizacion.md) y vuelve a descartarla")
            if ctx.filas_de(uid):
                no(f"técnico §13 sigue teniendo filas de {uid}", "el informe que deshace los cambios también las quita")
        u.estado = un.DESCARTADA
    un.escribir(raiz, ctx.unidades, PLANTILLAS / "cambios.md")
    print(f"{uid}: {u.estado} · analisis/cambios.md\n{u.fila()}")
    linea = pon_unidades(raiz, ctx.unidades)
    if linea and destino in ("construida", "produccion"):
        sig = re.search(r"^## Siguiente paso\s*\n(.*?)(?=^## |\Z)", (raiz / "proyecto.md").read_text(encoding="utf-8"),
                        re.M | re.S)
        print(f"proyecto.md: «{linea}». El «Siguiente paso» es tuyo: "
              + (f"aún habla de {uid}, ponlo al día" if sig and re.search(rf"\b{uid}\b", sig.group(1)) else
                 "ponlo al día"))
    if destino == "abrir":
        print("Sus fuentes llevan «Cambio: " + uid + "» en la cabecera del informe" +
              (f"; su ficha es impacto/{uid}.md (assets/plantillas/urgencia.md, references/urgentes.md)" if u.urgente
               else " (references/cambios.md)"))
    if destino == "produccion":
        print("Actualiza el entorno de corrección con este pase: las correcciones urgentes se hacen sobre lo que hay en "
              "producción (references/urgentes.md)")
    if destino == "aprobada":
        issues_de(raiz, uid, estreno=estado_previo == un.ABIERTA)
        for r in un.Contexto(mo.Proyecto(raiz)).revisar_antes(uid):     # T14: un aviso, no una puerta
            print(f"· {un.texto_revision(uid, r)}")
    if destino == "construida" and not a.manual:
        m = mo.Proyecto(raiz)
        plan = iss.calcula(m, un.Contexto(m), uid)
        for iid, (_, por_que) in iss.estados(plan, raiz).items():   # lo que falla en lo que la usan, y lo demás
            if por_que.startswith("hecha · "):
                print(f"· {iid}: {por_que[len('hecha · '):]}")
        marcas = plan.marcas
        if marcas:
            print(f"Pruebas marcadas como no necesarias para avanzar (construccion/{uid}/indice.md), que una persona "
                  "revisa antes de desplegar el paquete:\n" + "\n".join(f"  {x['issue']} · {x['objeto']} «{x['caso']}»: {x['motivo']} "
                                                       f"({x['quien']})" for x in marcas))


def pon_unidades(raiz, unidades):
    """«Unidades: EV-01 construida · EV-02 aprobada» en la cabecera de proyecto.md, sacado de analisis/cambios.md: quien
    abre el proyecto ve en qué punto está cada cambio (tras construir seguía diciendo «construir»). «Estado» (el del DF)
    y «Siguiente paso» son del analista y no se tocan. Devuelve la línea, o None si no hay proyecto.md."""
    pm = raiz / "proyecto.md"
    if not pm.is_file():
        return None
    vivas = [u for u in unidades if u.estado != un.DESCARTADA]
    linea = "Unidades: " + " · ".join(f"{u.id} {u.estado.lower()}" for u in vivas) if vivas else None
    texto = pm.read_text(encoding="utf-8")
    lineas = texto.split("\n")
    donde = {}
    for i, l in enumerate(lineas):
        for clave in ("Unidades:", "Entregados:", "DF entregado:", "Cliente:"):
            if l.startswith(clave):
                donde.setdefault(clave, i)
    if "Unidades:" in donde:
        lineas[donde["Unidades:"]:donde["Unidades:"] + 1] = [linea] if linea else []
    elif linea:
        tras = next((donde[c] for c in ("Entregados:", "DF entregado:", "Cliente:") if c in donde), 0)
        lineas.insert(tras + 1, linea)
    if "\n".join(lineas) != texto:
        mo.escribe(pm, "\n".join(lineas))
    return linea


def issues_de(raiz, uid, estreno=False):
    """Deja escritas las issues de una unidad recién aprobada (construccion/<U>/) y dice cuáles son. Si no se pueden
    generar (técnico §13 sin objetos de la unidad), lo dice y no frena la aprobación."""
    m = mo.Proyecto(raiz)
    try:
        plan, escritos, _ = iss.genera(m, un.Contexto(m), uid, estreno=estreno)
    except iss.NoSePuede as e:
        print(f"· Sin issues de construcción: {e}")
        return
    n = len(plan.issues)
    print(f"Issues de construcción: construccion/{uid}/, {n} {'issue' if n == 1 else 'issues'}"
          + ("" if escritos else " (sin cambios)") + f". La primera, con su reserva: indice.py issues <p> {uid} --siguiente")
    print("\n".join(iss.situacion(plan, m.raiz)))
    for x in plan.avisos:
        print(f"· {x}")


def urgente_a_produccion(ctx, uid, no):
    """Una URG pasa a producción con su ficha y su «Dónde se corrige»: sin él, o con uno que no dice «Desarrollo» ni
    «Entorno de corrección» cuando hay unidades en curso que chocan, se perdería la tarea de reaplicarla."""
    campos = ctx.ficha_urg(uid)
    if campos is None:
        no(f"falta su ficha impacto/{uid}.md", "escríbela con assets/plantillas/urgencia.md (references/urgentes.md)")
    if un.vacio(campos.get("donde se corrige")):
        no(f"impacto/{uid}.md no dice «Dónde se corrige»: sin eso no se sabe qué unidades tienen que reaplicarla",
           "escribe «Desarrollo» o «Entorno de corrección» (indice.py colision lo dice)")
    choques = ctx.colision(uid)["choques"]
    if not un.donde_se_corrige(campos) and choques:
        no(f"«Dónde se corrige» de impacto/{uid}.md no dice «Desarrollo» ni «Entorno de corrección» y choca con "
           f"unidades en curso ({'; '.join(choques)}): no se sabría quién tiene que reaplicarla",
           "escribe una de las dos en la ficha")


def aprobar(a, ctx, u, hoy, no, raiz, orden):
    """Aprueba una unidad Abierta, o vuelve a aprobar una Aprobada o Construida que ha crecido. Guarda la versión y los
    informes con que se aprueba: lo que llegue después pide otra aprobación antes de construirse."""
    fu = (a.fuente or "").strip().upper()
    if not re.fullmatch(r"FU-\d+", fu):
        no("falta la fuente de la aprobación del jefe de proyecto (chat o correo, R1)",
           f"catalógala con leer_fuentes.py y {orden} aprobada --fuente FU-nn")
    if (raiz / "fuentes").is_dir() and not list((raiz / "fuentes").glob(f"{fu}*.md")):
        no(f"{fu} no está en fuentes/", f"catalógala antes con leer_fuentes.py y repite {orden} aprobada --fuente {fu}")
    esperan = [s for s in ctx.solapes_secuencia(u.id) if s["estado"] == un.APROBADA]
    if esperan:
        detalle = "; ".join(s["unidad"] + ": " + ", ".join(sorted(s["piezas"] | s["objetos"])) for s in esperan)
        no(f"la pieza compartida sigue sin construir ({detalle})",
           "mantén esta unidad Abierta y la propuesta en su informe hasta construir la primera; "
           "--comparte no evita que ambas lean el mismo texto. No hay aprobación parcial")
    for solape in ctx.solapes_secuencia(u.id):
        if solape["estado"] != un.ABIERTA:
            continue
        aplicado = ctx.ambito_secuencia(solape["unidad"], propuestas=False)
        comunes = (solape["piezas"] & aplicado["piezas"]) | (solape["objetos"] & aplicado["objetos"])
        if comunes:
            no(f"el texto compartido ya tiene cambios de {solape['unidad']} aún Abierta ({', '.join(sorted(comunes))})",
               "restaura el texto desde git/versiones o reasigna ese cambio a la primera unidad antes de aprobar; "
               "la propuesta de la segunda espera sin aplicarse")
    pend = [f"{n} punto {p.get('#', '?')}" for n, t, p in ctx.puntos_de(u.id)
            if p and mo.normaliza(p.get("decision", "")).strip(" *").startswith("pendiente")]
    if pend:
        no(f"puntos pendientes de aprobación en sus informes: {', '.join(pend)}",
           "decídelos (✔, ✗ o ❓ en «Decisión») y vuelve a aprobarla")
    comparte = (a.comparte or "").strip()
    if comparte and f"; {comparte}; " not in f"; {u.comparte}; ":     # al volver a aprobar con la misma decisión, no se repite
        u.comparte = comparte if un.vacio(u.comparte) else f"{u.comparte}; {comparte}"
    # un objeto del que las dos solo cambian partes que no guardan datos ni dan permisos (el nombre de una acción de
    # registro) no pide decidir el orden: se avisa, para quien prepare el paquete. Si una de las dos cambia algo más
    # (un campo en el mismo record type), sí
    mias, leves, choques = set(ctx.cambian(u.id)), ctx.retoques(u.id), []
    for v in ctx.unidades:
        if v.id == u.id or v.urgente or v.estado not in (un.APROBADA, un.CONSTRUIDA):
            continue
        comunes = [o for o in ctx.cambian(v.id) if o in mias]
        sin_riesgo = [o for o in comunes if o in leves & ctx.retoques(v.id)]
        comunes = [o for o in comunes if o not in sin_riesgo]
        decidido = v.id in un.RX_UNIDAD.findall(u.comparte) or u.id in un.RX_UNIDAD.findall(v.comparte)
        if comunes and not decidido:
            choques.append((v.id, comunes))
        if sin_riesgo and not decidido:
            print(f"· {u.id} y {v.id} cambian {', '.join(sin_riesgo)}, las dos solo el nombre de una acción, una vista o "
                  "un filtro: no hace falta decidir el orden. El paquete de la que pase antes lleva el objeto entero, con "
                  "lo que la otra haya cambiado en él")
    if choques:
        v0, o0 = choques[0]
        no("comparte objetos con otra unidad aprobada y no hay decisión: "
           + "; ".join(f"{v} ({', '.join(o)})" for v, o in choques),
           f"decidid el orden o unidlas y escribidlo: --comparte \"{v0} en {o0[0]}: secuenciar ({v0} primero)\"")
    u.estado, u.aprobada = un.APROBADA, f"{hoy} · {fu}"
    u.aprobada_en, u.aprobada_con = ctx.m.version("F"), tuple(ctx.informes_de(u.id))


def construir(a, ctx, u, hoy, no, raiz, orden):
    crecida = ctx.crecida(u.id)
    if crecida:
        no(f"{u.id} ha crecido desde que se aprobó ({'; '.join(crecida)})",
           f"vuelve a aprobarla ({orden} aprobada --fuente FU-nn) o lleva lo nuevo a otra unidad")
    reaplicadas = {x.upper() for x in a.reaplicada or []}
    for g in reaplicadas:
        if g not in ctx.por_id or not ctx.por_id[g].urgente:
            no(f"--reaplicada {g}: no es una URG de analisis/cambios.md", "pon solo las URG que piden sus issues")
    falta = [(g, objs) for g, objs in ctx.reaplicar(u.id) if g not in reaplicadas]
    if falta:
        no("faltan correcciones urgentes por reaplicar en desarrollo: "
           + "; ".join(f"{g} en {', '.join(o)}" for g, o in falta),
           "reaplícalas y, cuando su prueba pase, confírmalo: " + " ".join(f"--reaplicada {g}" for g, _ in falta))
    if a.manual:
        marca = "manual"
        try:
            pendientes = [(i, razon) for i, (hecha, razon) in iss.estados(iss.calcula(ctx.m, ctx, u.id), raiz).items()
                          if not hecha]
            permisos = [(iid, razon) for iid, razon in pendientes if razon.startswith("diferencias confirmadas de permisos:")]
            if permisos:
                no("permisos pendientes: " + "; ".join(f"{iid}: {razon}" for iid, razon in permisos),
                   "corrige y vuelve a verificar, o acepta expresamente cada PER con indice.py issues "
                   "--aceptar-permiso PER-huella --motivo «…»; --manual no acepta permisos")
            for iid, razon in pendientes:
                print(f"· {iid}: pendiente de verificación ({razon}); la unidad se marca manual, no verificada")
        except iss.EncargoProtegido as e:
            no(str(e), "recupera el encargo compartido antes de marcar la unidad construida")
        except iss.NoSePuede as e:
            print(f"· No se han comprobado issues: {e}")
    else:      # construida es todas sus issues hechas: lo dice la verificación de cada una (issues.py)
        try:
            plan = iss.calcula(ctx.m, ctx, u.id)
        except iss.EncargoProtegido as e:
            no(str(e), "recupera el encargo compartido antes de marcar la unidad construida")
        except iss.NoSePuede as e:
            no(str(e), "si se construyó sin issues, márcala con --manual")
        faltan = [(i, por_que) for i in plan.issues for hecha, por_que in [iss.estado(raiz, u.id, i, plan.marcas)]
                  if not hecha]
        if faltan:
            con = lambda texto: any(texto in por_que for _, por_que in faltan)
            no("issues sin hacer: " + "; ".join(f"{i.id} ({por_que})" for i, por_que in faltan)
               + f" (construccion/{u.id}/)",
               "corrígelo en el entorno y vuelve a verificar; si el técnico está mal, corrígelo con un informe"
               if con("no es lo del técnico") else
               "corrígelo en el entorno y vuelve a verificar; si una persona decide que esa prueba no es necesaria para "
               f"avanzar, la marca ella: «indice.py issues <p> {u.id} ISS-nn --sin-prueba \"<objeto> «<caso>»\" --motivo "
               "\"…\"»" if con("fallan sus pruebas") or con("faltan casos exigidos") else
               "corrígelo en desarrollo y repite sus guiones, como dice cada una; si una persona decide que ese escenario "
               f"no es necesario para avanzar, lo marca ella: «indice.py issues <p> {u.id} ISS-nn --sin-prueba HU-nn.m "
               "--motivo \"…\"»" if con("falla en QA") else
               "repite «verificar» o usa --manual" if con("no se pud") or con("no dice cómo fueron sus pruebas") else
               f"construye y verifica cada una: «indice.py issues <p> {u.id} --siguiente» la da con su orden de terminar "
               "(sin Dev MCP, --manual)" if con("sin verificar") else
               f"vuelve a pasar la orden de terminar de cada una: «indice.py issues <p> {u.id} ISS-nn» la imprime")
        manuales = [i.id for i in plan.issues if any(x["issue"] == i.id and x["version"] == i.version for x in plan.manuales)]
        marca = ("con cierres manuales: " + ", ".join(manuales) + "; revisar antes del paquete" if manuales else "verificada")
        marca += (f" · {len(plan.marcas)} {'prueba marcada' if len(plan.marcas) == 1 else 'pruebas marcadas'}"
                                if plan.marcas else "")
        aceptadas = [iid for iid, (_, razon) in iss.estados(plan, raiz).items() if "diferencia de permisos aceptada" in razon]
        if aceptadas:
            marca += " · con diferencias de permisos aceptadas: " + ", ".join(aceptadas) + "; revisar antes del paquete"
    try:      # el QA de la unidad no bloquea: solo un escenario que falla (sus issues no estarían hechas); si falta, se avisa
        for x in iss.avisos_qa(raiz, plan if not a.manual else iss.calcula(ctx.m, ctx, u.id)):
            print(f"· {x}")
    except iss.NoSePuede:
        pass
    u.estado, u.construida = un.CONSTRUIDA, f"{hoy} · {marca}"
    for g in sorted(reaplicadas):
        ctx.por_id[g].construida = f"{hoy} · reaplicada en {u.id}"


def main():
    for st in (sys.stdout, sys.stderr):   # antes de leer los argumentos: la ayuda y sus errores también llevan tildes
        st.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("iniciar"); s.add_argument("carpeta")
    s.add_argument("--nombre", help="el nombre del proyecto; hace falta solo la primera vez")
    s.add_argument("--cliente"); s.add_argument("--direccion"); s.add_argument("--tipo")
    s.add_argument("--df-cliente", action="store_true", help="crea también el DF del cliente y sus dos ficheros")
    s.add_argument("--sin-funcional", action="store_true",
                   help="con --df-cliente, solo el DF del cliente: no crea funcional.md ni tecnico.md")
    s.add_argument("--con-funcional", action="store_true",
                   help="en un proyecto con solo el DF del cliente, añade funcional.md y tecnico.md")
    s.add_argument("--proceso", help="el nombre del proceso, título del DF del cliente; sin él, el del proyecto")
    s.add_argument("--confiar", action="store_true",
                   help="la deja como de confianza para Claude Code, con el visto bueno de la persona, para que las "
                        "sesiones en segundo plano arranquen sin pedirlo")
    s.set_defaults(f=iniciar)
    s = sub.add_parser("estado"); s.add_argument("carpeta"); s.set_defaults(f=estado)
    s = sub.add_parser("copia"); s.add_argument("carpeta"); s.set_defaults(f=copia)
    s.add_argument("--df-cliente", action="store_true", help="la copia del DF del cliente, no la del funcional")
    s = sub.add_parser("version"); s.add_argument("carpeta"); s.set_defaults(f=version)
    s.add_argument("--df-cliente", action="store_true", help="sube la versión del DF del cliente, no la del funcional")
    s.add_argument("--fuente", nargs="+", action="extend", required=True, metavar="FU-nn", help="las fuentes del informe")
    s.add_argument("--inicial", action="store_true", help="prepara la primera 1.0 desde 0.x o 1.0 y registra sus fuentes")
    s.add_argument("--que", required=True, help="qué cambia, en una frase y en palabras del cliente (sale en el Word): "
                                                 "la fila de la versión en decisiones.md")
    s.add_argument("--informe", help="el informe, si no es impacto/<primera fuente>.md (una urgencia: impacto/URG-nn.md)")
    s.add_argument("--decision", nargs=4, action="append", metavar=("TIPO", "AFECTA_A", "LO_NUEVO", "LO_DE_ANTES"),
                   help="la fila D de un punto CAMBIA, ANULA, RESPONDE, VALIDA o ALCANCE±, con la fuente de --fuente que "
                        "cita «lo nuevo», si cita una sola, y su fecha (si cita varias o ninguna, la primera); «lo de "
                        "antes» con su cita")
    s = sub.add_parser("entregar"); s.add_argument("carpeta"); s.set_defaults(f=entregar)
    s.add_argument("--cambio", help="el DF de un cambio (df_docx.js --cambio): se anota en decisiones.md")
    s.add_argument("--df-cliente", action="store_true", help="el DF del cliente (df_cliente_docx.py)")
    s.add_argument("--word", help="el fichero exacto que se envía, si no es el de la versión: una revisión suya "
                                  "(…-v1.1-r2.docx, de df_docx.js -o), en entregables/")
    s = sub.add_parser("cambio"); s.add_argument("carpeta"); s.add_argument("id"); s.set_defaults(f=cambio)
    s.add_argument("estado", choices=["abrir", "aprobada", "construida", "produccion", "descartada"])
    s.add_argument("--titulo"); s.add_argument("--fuente"); s.add_argument("--comparte"); s.add_argument("--ref")
    s.add_argument("--reaplicada", nargs="+", metavar="URG-nn"); s.add_argument("--manual", action="store_true")
    s.add_argument("--informe"); s.add_argument("--desatendida", action="store_true")
    s.add_argument("--fecha", help="produccion: la fecha del pase (AAAA-MM-DD); sin ella, hoy")
    a = ap.parse_args()
    a.f(a)


if __name__ == "__main__":
    main()
