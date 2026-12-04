#!/usr/bin/env python3
"""Comprueba que las skills del plugin encajan entre sí y que cada una lleva solo lo que usa al trabajar.

    python3 pruebas/comprobar_plugin.py                                 # comprobaciones estáticas (segundos)
    python3 pruebas/comprobar_plugin.py --completo                      # además, las pruebas de cada skill
    python3 pruebas/comprobar_plugin.py --completo --plugin <carpeta>   # lo mismo, sobre otra copia del plugin
    python3 pruebas/comprobar_plugin.py --completo --trabajos 1         # secuencial, para comparar tiempos

Qué mira:
- cada SKILL.md: nombre igual a su carpeta, descripción de 1000 bytes UTF-8 como mucho (MAX_DESCRIPCION) y que diga
  qué no hace;
- que ninguna skill lleve pruebas (tests/, selftest.py), ejemplos (ejemplos/, examples/) ni una carpeta con forma de
  proyecto (proyecto.md, fuentes/, analisis/, as-is/, refactorizacion/ o prototipo/): van en pruebas/<skill>/;
- que ninguna skill lleve la marca de un cliente: un brand-*.json que no sea brand-appian.json (la estándar de Appian)
  o un logo (MARCA_NEUTRA, LOGO e IMAGENES dicen qué es cada cosa); van en <p>/prototipo/ de su proyecto;
- que nada de lo que va al paquete lleve datos personales (PERSONALES; solo el autor y el dueño de .claude-plugin/,
  AUTORIA) ni nombre a un cliente de pruebas/clientes.txt, tampoco el README, docs/ ni pruebas/, ni en su contenido ni
  en el nombre del fichero; sus códigos de tres letras, solo en los datos (.json, galerias/, templates/);
- que ninguna skill use como marca el círculo azul (MARCA_ANTIGUA): la de inferido es 🔶, la misma en todas;
- que las skills que leen lo de ingeniería inversa (LEEN_AS_IS) no citen su extracción en bruto (as-is/extraccion,
  mcp_raw): leen as-is/datos/ y los documentos de as-is/;
- un dueño por salida: que cada SKILL.md tenga «Qué escribe» («What it writes» en inglés) y declare ahí solo rutas de
  <p> que pruebas/propietarios.json le da (como dueño, en «tambien» o, solo la carpeta, en «crea_vacia»), que cada regla
  de ese fichero la declare su dueño y, con un aviso, que el resto de SKILL.md y references/ no digan que escribe una
  ruta de otra skill sin nombrarla (ESCRIBE);
- una pieza por capacidad: que ningún script ni página (SCRIPTS) fuera de appian-diagramas-bpmn pinte Mermaid
  (mermaid.initialize) o exporte BPMN (BPMNDiagram), y que las listas de muletillas («- «…» →») estén solo en
  redaccion.md (REDACCION);
- que las skills que se citan existan en el plugin (o estén en EXTERNAS); el README cita además el nombre anterior de
  una skill (ANTERIORES, por prefijo: appian-prototipos-<cliente>), para retirar sus copias sueltas;
- que existan los ficheros que cita cada SKILL.md y las rutas de una skill a otra;
- que los servidores MCP que se citan estén en .mcp.json;
- que la regla «Dudas de Appian» esté, igual, en las skills de REGLA_DOCS, y el MCP que nombra (appian-docs), en
  .mcp.json;
- que no haya frases largas repetidas entre SKILL.md;
- que la versión de plugin.json sea la última del README.
Con --completo pasa además las pruebas de pruebas/ (cada selftest.py, cada evaluaciones/*/prueba_puntuar.py y, con
pytest, las de ingeniería inversa) al plugin que se comprueba, que reciben en PLUGIN_A_PROBAR, la de su requisitos.py,
mira que no dejen __pycache__ en skills/ y prueba el propio comprobador con una copia temporal.
Las pruebas de skills/evaluaciones van en hasta dos subprocesos a la vez, con tiempo por grupo y total de reloj.
--trabajos 1 permite medir la misma batería en serie; requisitos y comprobador siguen después, de forma secuencial.
Con --plugin <carpeta> todo se hace sobre esa copia del plugin (p. ej. la del paquete, que no lleva pruebas/), con
las pruebas de este repositorio.
Sale con 1 si hay errores.
"""
from __future__ import annotations

import argparse
import ast
from concurrent.futures import ThreadPoolExecutor, as_completed
import importlib.metadata
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unicodedata
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]  # el repositorio: las pruebas de cada skill están en pruebas/<skill>/
PRUEBAS = REPO / "pruebas"
RAIZ = REPO                                 # el plugin que se comprueba: este repositorio u otra copia (--plugin)
SKILLS = RAIZ / "skills"

# La descripción de una skill: la documentación de Claude Code dice 1024 caracteres como mucho; se cuentan bytes UTF-8,
# con margen, para no depender de cómo los cuente quien la carga.
MAX_DESCRIPCION = 1000
# Skills que se citan y no están en el plugin, con el motivo.
EXTERNAS = {
    "appian-sail-generator": "skill aparte para escribir código SAIL suelto",
}
# Nombres que empiezan por appian- y no son skills (MCP, carpetas y paquetes de Appian).
NO_SKILLS = {"appian-docs", "appian-dev", "appian-analisis-funcional", "appian-dev-mcp-server",
             "appian-dev-mcp-server-bundle", "appian-mcp-server"}
# Nombre anterior de una skill del plugin, por prefijo → el de hoy: appian-prototipos-<cliente> es hoy appian-prototipos
# (el nombre llevaba el de un cliente, que el plugin no dice). Solo lo cita el README, para retirar las copias sueltas
# que todavía lo llevan; en las skills es un error.
ANTERIORES = {"appian-prototipos-": "appian-prototipos"}
ANTIGUO = "appian-prototipos-cliente-x"  # un nombre anterior de prototipos, para las pruebas
# Skills que tienen que llevar la regla de dudas de Appian (appian-best-practices la lleva en *Tools*).
REGLA_DOCS = ["appian-functional-analyst", "appian-prototipos", "appian-refactorizacion", "appian-reverse-engineering"]
# Skills que leen lo de ingeniería inversa: as-is/datos/ y los documentos de as-is/, nunca la extracción en bruto.
LEEN_AS_IS = ("appian-functional-analyst", "appian-refactorizacion")
EXTRACCION = re.compile(r"as-is/extraccion|mcp_raw")
TITULO_REGLA = "## Dudas de Appian"
CARPETAS = ("references", "scripts", "templates", "assets", "schemas", "examples", "galerias", "runtime")
# Lo que no va en una skill: sus pruebas y ejemplos van en pruebas/<skill>/, y un proyecto, en su carpeta <p>.
PRUEBAS_EN_SKILL = ("tests", "ejemplos", "examples")
FORMA_PROYECTO = ("fuentes", "analisis", "as-is", "refactorizacion", "prototipo")  # carpetas que escribe el plugin en <p>
PLANTILLAS = ("plantillas", "templates")  # la plantilla de proyecto.md de una carpeta de plantillas no es un proyecto
CACHES = ("__pycache__", ".pytest_cache")  # restos de ejecutar, que no van en el paquete
# La marca de un cliente va en <p>/prototipo/ de su proyecto, nunca en una skill. La única marca del plugin es la estándar
# de Appian; cualquier otro brand-<id>.json, en cualquier carpeta de una skill, es la marca de un cliente.
MARCA_NEUTRA = "brand-appian.json"
MARCA = re.compile(r"^brand-.+\.json$", re.I)
# Un logo es una imagen (IMAGENES) cuyo nombre EMPIEZA por logo, logotipo, isotipo, imagotipo, símbolo o symbol, seguido de
# «-», «_», «.» o la extensión: logo-x-on-dark.svg, symbol-x.svg, logotipo.png, logo.dark.svg. Se mira el principio del
# nombre, no si lo contiene, porque «catalogo-patrones.json» y «P07-dialogo.json» contienen «logo»; los iconos del kit
# (icons.json) y sus fuentes (fonts/*.woff2) no son imágenes con esos nombres.
LOGO = re.compile(r"^(logo(tipo)?|isotipo|imagotipo|s[ií]mbolo|symbol)([-_.]|$)", re.I)
IMAGENES = (".svg", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico")
# Las herramientas para desarrollar el plugin (CLAUDE.md) dejan su trabajo en la raíz: floorplan/ y los ficheros de EGM.
TRABAJO_EGM = ("design_draft.md", "concepts_brief.md", "discussion_summary.md", "comprehension_report.md", "consolidated_review_report.md",
               "critic_report.md", "goldfish_review_report.md", "implementation_readiness_report.md", "intermediate_zoom_out_report.md", "zoom_out_report.md")
NO_VAN_EN_EL_PAQUETE = (".git", ".github", ".claude", "docs", "pruebas", "CLAUDE.md", "CLAUDE.local.md", "floorplan",
                        *TRABAJO_EGM)
# La marca de inferido es 🔶 en todas las skills (la del analista); el círculo azul era la de ingeniería inversa. Se
# mira en los textos que escriben marcas: documentos, plantillas, scripts y datos.
MARCA_ANTIGUA = "\U0001F535"
TEXTOS = (".md", ".py", ".json", ".sh", ".txt", ".html")
# Nada personal en lo que va al paquete: ni el usuario ni las rutas del equipo de nadie. Palabras enteras, sin distinguir
# mayúsculas ni acentos (se compara el texto en NFKD sin marcas y en minúsculas): «Raúl», «RAUL» y «raul» sí; el HYDRAULIC
# de viewer-static.min.js, no. Un usuario con números detrás también cuenta (raulogm077), y el guion bajo separa como un
# espacio (raul_garcia, rgmoya_minsait). Una carpeta personal de Windows, macOS o Linux (C:/Users/x, /Users/x, /home/x)
# también, salvo las neutras: <usuario>, %USERNAME% y Public. Una URL con /users/ no es una ruta del equipo.
PERSONALES = re.compile(r"(?<![a-z0-9])(?:rgmoya|raulogm)\d*(?![a-z0-9])|(?<![a-z0-9])raul(?![a-z0-9])"
                        r"|(?:c:|(?<![\w.:/\\-]))(?:/|\\+)(?:users|home)(?:/|\\+)"
                        r"(?!<usuario>|&lt;usuario&gt;|%username%|public(?![\w.-]))[\w.-]+"
                        r"|(?<!\w)proyectos\s+ia(?!\w)")
PISTAS = ("rgmoya", "raul", "users", "home", "proyectos")  # una línea sin ninguna no hace falta mirarla (rapidez)
# Las únicas excepciones, el autor del plugin y el dueño del marketplace: fichero → objeto cuyo «name» no se mira.
AUTORIA = {".claude-plugin/plugin.json": "author", ".claude-plugin/marketplace.json": "owner"}
# El plugin no lleva clientes: ni su nombre ni lo que lo delata en los datos de ejemplo, que dice
# pruebas/clientes.txt. Los nombres se miran en todo el paquete, también el README, en docs/ y pruebas/ del repositorio
# y en los nombres de los ficheros; los códigos de tres letras, que en un documento pueden ser otra cosa (unas siglas),
# solo en los datos: los .json y lo que hay en galerias/ y templates/.
CLIENTES = PRUEBAS / "clientes.txt"
DATOS, CARPETAS_DE_DATOS = (".json",), ("galerias", "templates")
DEL_REPOSITORIO = ("docs", "pruebas", ".github", "CLAUDE.md")  # no van en el paquete, pero tampoco nombran clientes
BASE64 = re.compile(r"base64,[A-Za-z0-9+/=]{20,}")  # un dato en base64 (las fuentes de las galerías) no es texto
# Un dueño por salida: cada ruta de <p> es de una skill (PROPIETARIOS; gana el patrón más específico) y cada SKILL.md
# declara en «Qué escribe» («What it writes» en inglés) las que escribe, relativas a <p>, una por línea y entre comillas
# invertidas al empezar la línea. Una regla deja escribir a otras skills («tambien») o solo crear la carpeta vacía
# («crea_vacia»: el analista crea prototipo/ al iniciar el proyecto y la llena prototipos).
PROPIETARIOS = PRUEBAS / "propietarios.json"
TITULOS_ESCRIBE = ("## Qué escribe", "## What it writes")
# Lo mismo en el resto de SKILL.md y en references/, como aviso (es una heurística, T16): una frase con un verbo de
# escribir (ESCRIBE) seguido de rutas de <p> entre comillas invertidas que son de otra skill nombra a la dueña, por su
# id o por su nombre corto (ALIAS). No cuentan una ruta con una negación antes en la frase (NIEGA) ni la que el verbo usa
# como fuente (DESDE: «crea la propuesta a partir de `as-is/`»). FRASE corta las frases.
ESCRIBE = re.compile(r"(?i)(?<![\w-])(?:(?:sobre)?e?scrib\w*|(?:crea|genera|guarda|deja|actualiza)(?:r|n|d[oa]s?)?"
                     r"|añaden?|añadir|añadid[oa]s?|writes?|written|creates?|updates?|saves?)(?![\w-])")
NIEGA = re.compile(r"(?i)(?<![\w-])(?:no|nunca|ni|sin|nada|never|not|nothing|without)(?![\w-])")
DESDE = re.compile(r"(?i)(?<![\w-])(?:a partir de|desde|seg[uú]n|leyendo|lee|from|reads?|based on|using)(?![\w-])")
ALIAS = {"appian-functional-analyst": ("analista", "functional analyst"), "appian-prototipos": ("prototipos", "prototypes"),
         "appian-reverse-engineering": ("ingenieria inversa", "reverse engineering"),
         "appian-diagramas-bpmn": ("diagramas", "diagrams"), "appian-refactorizacion": ("refactorizacion", "refactoring"),
         "appian-best-practices": ("buenas practicas", "best practices")}
FRASE = re.compile(r"(?<=[.;])\s+|\n\s*\n|\n(?=\s*[-*|#])|\|")
# Una pieza por capacidad: solo la skill de diagramas pinta Mermaid y exporta BPMN, y las muletillas solo están en
# REDACCION, las reglas de prosa comunes.
DIAGRAMAS = "appian-diagramas-bpmn"
PIEZAS_DE_DIAGRAMAS = ("mermaid.initialize", "BPMNDiagram")
# Se mira en los scripts y las páginas; un .md puede citar las piezas como algo que comprobar. Sin excepciones: el panel
# de ingeniería inversa, que pinta Mermaid en el navegador, lo escribe un agente en el proyecto, no va en el paquete.
SCRIPTS = (".py", ".js", ".mjs", ".cjs", ".html", ".htm")
REDACCION = "skills/appian-functional-analyst/references/redaccion.md"
LISTA_MULETILLAS = re.compile(r"^\s*- «[^»\n]+» →")
# Una orden uv run elige el Python que encuentra, también un 3.9, y mcp pide 3.10: lleva --python (T25). Lo que va
# dentro de un proyecto (--directory, --project o el bundle del Dev MCP tras un uv sync en el mismo apartado) usa el
# Python del proyecto. Las opciones de uv son las que van antes del programa; UV_CON_VALOR, las que llevan valor.
UV_ORDEN = re.compile(r"(?<![\w-])uv (?:run|sync)\b")
UV_CON_VALOR = {"--python", "-p", "--with", "--directory", "--project", "--with-requirements", "--with-editable",
                "--env-file", "--extra", "--group", "--only-group", "--no-group", "--package", "--index", "--index-url",
                "--default-index"}
UV_PYTHON_FIJO = {"--python", "-p", "--directory", "--project"}

errores, avisos = [], []


def corre(orden, **kw):
    return subprocess.run(orden, capture_output=True, text=True, encoding="utf-8", errors="replace", **kw)


def comprobar_contenido(nombres):
    """Una skill solo lleva lo que usa al trabajar: ni pruebas, ni ejemplos, ni un proyecto (tampoco de ejemplo).
    Se mira lo que hay en disco, sin los restos de ejecutar (una carpeta con solo __pycache__ no cuenta)."""
    for n in nombres:
        base = SKILLS / n
        ficheros = {p.relative_to(base) for p in base.rglob("*")
                    if p.is_file() and not set(CACHES) & set(p.relative_to(base).parts)}
        carpetas = {d for f in ficheros for d in f.parents}  # con Path("."), la propia skill
        for d in sorted(carpetas):
            ruta = (Path("skills") / n / d).as_posix()
            if d.name in PRUEBAS_EN_SKILL:
                errores.append(f"{ruta}/: las pruebas y los ejemplos de una skill van en pruebas/{n}/, fuera del paquete")
            forma = (["proyecto.md"] if d / "proyecto.md" in ficheros and d.name not in PLANTILLAS else [])
            forma += [f"{m}/" for m in FORMA_PROYECTO if d / m in carpetas]
            if forma:
                errores.append(f"{ruta}: tiene forma de proyecto ({', '.join(forma)}); ninguna skill lleva un proyecto, "
                               "tampoco de ejemplo")
        for f in sorted(ficheros):
            ruta = (Path("skills") / n / f).as_posix()
            if f.name == "selftest.py":
                errores.append(f"{ruta}: las pruebas de una skill van en pruebas/{n}/")
            if MARCA.match(f.name) and f.name.lower() != MARCA_NEUTRA:
                errores.append(f"{ruta}: la marca de un cliente va en prototipo/ de su proyecto, junto al app.json; la única "
                               f"marca del plugin es assets/{MARCA_NEUTRA}")
            elif f.suffix.lower() in IMAGENES and LOGO.match(f.stem):
                errores.append(f"{ruta}: un logo es de la marca de un cliente y va en prototipo/ de su proyecto, junto a su "
                               "brand-<id>.json; la marca estándar de Appian no lleva logo")
            if f.suffix.lower() in TEXTOS:
                lineas = (base / f).read_text(encoding="utf-8", errors="replace").splitlines()
                azules = [str(i) for i, linea in enumerate(lineas, 1) if MARCA_ANTIGUA in linea]
                if azules:
                    errores.append(f"{ruta}:{','.join(azules[:5])}: usa {MARCA_ANTIGUA} como marca; la de inferido es 🔶, "
                                   "la misma en todas las skills")
                crudas = [str(i) for i, linea in enumerate(lineas, 1) if n in LEEN_AS_IS and EXTRACCION.search(linea)]
                if crudas:
                    errores.append(f"{ruta}:{','.join(crudas[:5])}: cita la extracción en bruto de ingeniería inversa; "
                                   "esta skill lee as-is/datos/ y los documentos de as-is/")
    for py in sorted(f for d in ("scripts/*.py", "templates/*.py", "galerias/**/*.py") for f in SKILLS.glob(f"*/{d}")):
        if py.relative_to(SKILLS).parts[0] in nombres and (falta := sin_bytecode(py)):
            errores.append(f"{py.relative_to(RAIZ).as_posix()}:{falta}: importa un módulo de su carpeta o de scripts/ "
                           "sin «sys.dont_write_bytecode = True» antes: dejaría __pycache__ dentro del plugin, fuera del "
                           "proyecto")
    for py in [f for f in ficheros_del_paquete() if f.suffix == ".py"]:
        if consola_sin_utf8(py):
            errores.append(f"{py.relative_to(RAIZ).as_posix()}: escribe en la consola sin pasarla a UTF-8: en un Windows "
                           "sin UTF-8 se rompe con «→» o «✓» (sys.stdout.reconfigure(encoding=\"utf-8\", errors=\"replace\"))")
        if lineas := texto_sin_codificacion(py):
            errores.append(f"{py.relative_to(RAIZ).as_posix()}:{','.join(map(str, lineas[:5]))}: lee la salida de otro "
                           "programa como texto sin encoding: en un Windows sin UTF-8 una ruta con tilde sale mal "
                           '(encoding="utf-8", errors="replace")')
        if lineas := texto_sin_fin_de_linea(py):
            errores.append(f"{py.relative_to(RAIZ).as_posix()}:{','.join(map(str, lineas[:5]))}: escribe un fichero de "
                           "texto sin fijar el final de línea: en Windows sale con \\r\\n y en un proyecto compartido "
                           "cambia entero según el sistema que lo reescribe (el escribe() del módulo común de su skill, "
                           'o open(ruta, "w", encoding="utf-8", newline="\\n"); write_text() no lo fija en Python 3.9)')


def sin_bytecode(py: Path) -> int | None:
    """La línea del primer import de un módulo de la misma carpeta o de scripts/ de la skill (el sail_helpers de los
    generadores de templates/ y galerias/) si no va antes «sys.dont_write_bytecode = True»."""
    scripts = SKILLS / py.relative_to(SKILLS).parts[0] / "scripts"
    locales = {p.stem for p in [*py.parent.glob("*.py"), *scripts.glob("*.py")]} - {py.stem}
    arbol = ast.parse(py.read_text(encoding="utf-8"))
    lineas = [n.lineno for n in ast.walk(arbol)
              if (isinstance(n, ast.Import) and any(a.name.split(".")[0] in locales for a in n.names))
              or (isinstance(n, ast.ImportFrom) and n.level == 0 and (n.module or "").split(".")[0] in locales)]
    marca = [n.lineno for n in arbol.body if isinstance(n, ast.Assign) and ast.unparse(n).replace(" ", "")
             == "sys.dont_write_bytecode=True"]
    if lineas and not (marca and marca[0] < min(lineas)):
        return min(lineas)
    return None


def texto_sin_codificacion(py: Path) -> list[int]:
    """Las líneas donde se lee la salida de otro programa como texto (text=True o universal_newlines=True) sin decir la
    codificación: se leería en la de la consola, cp1252 en un Windows sin PYTHONUTF8, y una ruta con tilde saldría mal."""
    lineas = []
    for n in ast.walk(ast.parse(py.read_text(encoding="utf-8"))):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in (
                "run", "check_output", "Popen", "call", "check_call"):
            claves = {k.arg: k.value for k in n.keywords if k.arg}
            como_texto = any(isinstance(claves.get(k), ast.Constant) and claves[k].value is True
                             for k in ("text", "universal_newlines"))
            if como_texto and "encoding" not in claves:
                lineas.append(n.lineno)
    return lineas


def texto_sin_fin_de_linea(py: Path) -> list[int]:
    """Las líneas donde se escribe un fichero de texto sin fijar el final de línea: write_text() (su newline= no existe
    en Python 3.9), open() o Path.open() para escribir en modo texto sin newline=, y el write() de ElementTree a una
    ruta (lleva encoding= y no es "unicode"). En Windows cada «\\n» saldría «\\r\\n», y en un proyecto que comparten
    varios sistemas el fichero cambiaría entero cada vez que lo reescribe otro."""
    lineas = []
    texto = lambda nodo: nodo.value if isinstance(nodo, ast.Constant) and isinstance(nodo.value, str) else None
    for n in ast.walk(ast.parse(py.read_text(encoding="utf-8"))):
        if not isinstance(n, ast.Call):
            continue
        metodo = isinstance(n.func, ast.Attribute)
        nombre = n.func.attr if metodo else getattr(n.func, "id", None)
        claves = {k.arg: k.value for k in n.keywords if k.arg}
        if nombre == "write_text":
            lineas.append(n.lineno)
        elif nombre == "open":
            # el modo es el segundo argumento de open(ruta, modo) y el primero de Path(ruta).open(modo); si no es un
            # literal de modo ("w", "a", "x", "r+"…), no se sabe y no cuenta (urlopen, webbrowser.open, zip.open(nombre))
            modo = texto(claves.get("mode") or next(iter(n.args[0 if metodo else 1:]), None)) or ""
            if set(modo) <= set("rwaxt+") and set(modo) & set("wax+") and "newline" not in claves:
                lineas.append(n.lineno)
        elif nombre == "write" and metodo and "encoding" in claves and texto(claves["encoding"]) != "unicode":
            lineas.append(n.lineno)
    return sorted(lineas)


def consola_sin_utf8(py: Path) -> bool:
    """Si un script que se ejecuta (tiene «__main__») escribe en la consola sin pasarla antes a UTF-8: en un Windows sin
    PYTHONUTF8 la consola va en cp1252 y un «→» o un «✓» lo rompen. Vale reconfigure() o utf8_stdio() de prototipos."""
    texto = py.read_text(encoding="utf-8")
    if "__main__" not in texto or "reconfigure(" in texto or "utf8_stdio" in texto:
        return False
    return any(isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "print"
               for n in ast.walk(ast.parse(texto)))


def sin_acentos(texto):
    return "".join(c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c))


def ficheros_del_paquete():
    """Lo que mete en el .plugin la orden zip del README: todo menos NO_VAN_EN_EL_PAQUETE, CACHES y *.plugin."""
    for p in sorted(RAIZ.iterdir()):
        if p.name in NO_VAN_EN_EL_PAQUETE or p.name in CACHES or p.name.endswith(".plugin"):
            continue
        for f in sorted([p] if p.is_file() else p.rglob("*")):
            partes = f.relative_to(RAIZ).parts
            if f.is_file() and not set(CACHES) & set(partes) and not f.name.endswith(".plugin"):
                yield f


def terminos_de_clientes():
    """(término, pista, patrón, es un nombre) de pruebas/clientes.txt, sin acentos y sin otra letra pegada (un «_», un
    dígito o un signo no separan menos: OP_X y X2026 también lo nombran); los nombres, sin distinguir mayúsculas, y los
    códigos de tres letras en mayúsculas, solo en mayúsculas («mad» y «bcn» en minúsculas son palabras corrientes)."""
    terminos = []
    for linea in CLIENTES.read_text(encoding="utf-8").splitlines():
        t = linea.split("#", 1)[0].strip()
        if t:
            codigo = re.fullmatch(r"[A-Z]{3}", t) is not None
            palabras = (sin_acentos(t) if codigo else sin_acentos(t).casefold()).split()
            terminos.append((t, max(palabras, key=len), re.compile(r"(?<![^\W\d_])" + r"\s+".join(map(re.escape, palabras))
                                                                   + r"(?![^\W\d_])"), not codigo))
    return terminos


def ficheros_del_repositorio():
    """Lo de DEL_REPOSITORIO que tiene la copia que se comprueba (el repositorio sí; el paquete, no), salvo CLIENTES."""
    for d in DEL_REPOSITORIO:
        for f in [RAIZ / d] if (RAIZ / d).is_file() else sorted((RAIZ / d).rglob("*")):
            if f.is_file() and not set(CACHES) & set(f.relative_to(RAIZ).parts) and f.resolve() != CLIENTES.resolve():
                yield f


def comprobar_personales_y_clientes():
    """Ningún fichero del paquete lleva datos personales (PERSONALES), salvo los de AUTORIA, y ninguno, tampoco los de
    docs/ y pruebas/ del repositorio, nombra a un cliente; tampoco en el nombre del fichero. Los códigos de tres letras,
    solo en los datos. Los binarios (imágenes, fuentes: llevan bytes nulos) no se leen; los .min.js y los
    HTML, sí."""
    if not CLIENTES.is_file():
        errores.append(f"falta {CLIENTES.relative_to(REPO).as_posix()}: los clientes que el plugin no puede nombrar")
    clientes = terminos_de_clientes() if CLIENTES.is_file() else []
    donde = lambda lineas: ",".join("nombre" if n == 0 else str(n) for n in lineas[:5]) + ("…" if len(lineas) > 5 else "")
    paquete = list(ficheros_del_paquete())
    del_paquete = set(paquete)
    for f in paquete + list(ficheros_del_repositorio()):
        datos = f.read_bytes()
        if b"\0" in datos:
            continue
        ruta = f.relative_to(RAIZ).as_posix()
        en_datos = f.suffix.lower() in DATOS or bool(set(CARPETAS_DE_DATOS) & set(f.relative_to(RAIZ).parts))
        texto = BASE64.sub("base64,", datos.decode("utf-8", errors="replace"))
        if ruta in AUTORIA:  # el «name» de ese objeto se deja en blanco, sin mover las líneas
            texto = re.sub(r'("%s"\s*:\s*\{[^{}]*?"name"\s*:\s*)"(?:[^"\\]|\\.)*"' % AUTORIA[ruta], r'\1""', texto, count=1)
        personales, de_clientes = {}, {}
        # la línea 0 es el nombre del fichero: también cuenta
        for i, linea in enumerate([ruta] + texto.splitlines()):
            plana = linea if linea.isascii() else sin_acentos(linea)
            minus = plana.casefold()
            if f in del_paquete and any(p in minus for p in PISTAS):  # docs/ sí dice quién decidió qué
                for m in PERSONALES.finditer(minus):
                    personales.setdefault(m.group(0), []).append(i)
            for t, pista, patron, es_nombre in clientes:
                donde_mira = minus if es_nombre else plana
                if (es_nombre or en_datos) and pista in donde_mira and patron.search(donde_mira):
                    de_clientes.setdefault(t, []).append(i)
        for dato, lineas in personales.items():
            errores.append(f"{ruta}:{donde(lineas)}: «{dato}» es un dato personal; el paquete no lleva datos de nadie (solo "
                           "author.name de plugin.json y owner.name de marketplace.json): usa uno neutro, como "
                           "C:/Users/<usuario> o una ruta de ejemplo")
        for t, lineas in de_clientes.items():
            errores.append(f"{ruta}:{donde(lineas)}: nombra «{t}», de un cliente ({CLIENTES.relative_to(REPO).as_posix()}); "
                           "el plugin no lleva clientes: usa datos ficticios neutros")


def expande(patron):
    """Las variantes de un patrón con llaves: «x/*.{png,svg}» → «x/*.png», «x/*.svg»."""
    m = re.search(r"\{([^{}]*)\}", patron)
    if not m:
        return [patron]
    return [v for alt in m.group(1).split(",") for v in expande(patron[:m.start()] + alt.strip() + patron[m.end():])]


def regla_de(ruta, reglas):
    """La regla más específica (la de más caracteres fijos) que abarca una ruta de <p>, o None: «*» no pasa de una
    carpeta a otra y «x/» es la carpeta con todo lo que lleva."""
    candidatas = []
    for r in reglas:
        for p in expande(r["patron"]):
            rx = "".join("[^/]*" if c == "*" else re.escape(c) for c in p) + (".*" if p.endswith("/") else "")
            if re.fullmatch(rx, ruta):
                candidatas.append((len(p.replace("*", "")), r))
    return max(candidatas, key=lambda x: x[0])[1] if candidatas else None


def puede_escribir(n, ruta, r):
    """Si la skill n puede escribir una ruta de <p> cuya regla es r: es la dueña, está en su «tambien» o, en su
    «crea_vacia», la ruta es la carpeta misma (la crea vacía y la llena la dueña)."""
    return r["dueno"] == n or n in r.get("tambien", []) or (n in r.get("crea_vacia", []) and ruta == r["patron"])


def frases(texto):
    """(línea, frase) de un documento Markdown: corta en punto o punto y coma, párrafo, viñeta, título y celda."""
    inicio = 0
    for m in [*FRASE.finditer(texto), None]:
        fin = m.start() if m else len(texto)
        yield texto.count("\n", 0, inicio) + 1, texto[inicio:fin]
        if m:
            inicio = m.end()


def comprobar_propietarios(textos):
    """Un dueño por salida: lo que declara una skill en «Qué escribe» es suyo o de una regla que la tiene en «tambien» (o
    en «crea_vacia», solo la carpeta), y cada regla de PROPIETARIOS la declara su dueño. Una ruta declarada con <x> o *
    se mira con un nombre cualquiera. En el resto de SKILL.md y en references/, una frase que dice que escribe (ESCRIBE)
    una ruta de otra skill nombra a la dueña; si no, aviso."""
    fichero = PROPIETARIOS.relative_to(REPO).as_posix()
    if not PROPIETARIOS.is_file():
        errores.append(f"falta {fichero}: de qué skill es cada ruta de <p>")
        return
    reglas = json.loads(PROPIETARIOS.read_text(encoding="utf-8"))
    nuevos, avisos_, declaradas = [], [], set()
    for r in reglas:
        for s in [r["dueno"], *r.get("tambien", []), *r.get("crea_vacia", [])]:
            if s not in textos:
                nuevos.append(f"{fichero}: la regla `{r['patron']}` nombra {s}, que no está en el plugin")
    for n, t in textos.items():
        bloque = next((b for b in (seccion(t, x) for x in TITULOS_ESCRIBE) if b is not None), None)
        if bloque is None:
            nuevos.append(f"{n}/SKILL.md: falta el apartado «Qué escribe» («What it writes» en inglés): las rutas que escribe, "
                          "relativas a <p>, una por línea con lo que es, o que no escribe nada")
            continue
        for ruta in re.findall(r"^\s*[-*] `([^`]+)`", bloque, re.M):
            for variante in expande(ruta):
                r = regla_de(re.sub(r"<[^>]*>|\*", "x", variante), reglas)
                if r is None:
                    nuevos.append(f"{n}/SKILL.md: «Qué escribe» declara `{ruta}`, que no es de ninguna skill en {fichero}: "
                                  "corrige la ruta (relativa a <p>) o añade su regla")
                elif r["dueno"] == n:
                    declaradas.add((n, r["patron"]))
                elif not puede_escribir(n, variante, r):
                    nuevos.append(f"{n}/SKILL.md: «Qué escribe» declara `{ruta}`, que es de {r['dueno']} ({fichero}, "
                                  f"`{r['patron']}`): una skill escribe solo lo suyo y lo que una regla le deja en «tambien» "
                                  "(o la carpeta que crea vacía, «crea_vacia»)")
        # el resto de SKILL.md (sin «Qué escribe», con sus líneas en blanco para no mover las demás) y references/
        cuerpo = re.sub(r"^## (?:Qué escribe|What it writes)\n.*?(?=^## |\Z)", lambda m: "\n" * m.group(0).count("\n"), t,
                        flags=re.S | re.M)
        docs = [(f"skills/{n}/SKILL.md", cuerpo)] + [(d.relative_to(RAIZ).as_posix(), d.read_text(encoding="utf-8"))
                                                     for d in sorted((SKILLS / n / "references").glob("*.md"))]
        for doc, texto in docs:
            for linea, frase in frases(texto):
                verbos = list(ESCRIBE.finditer(frase))
                nombra = sin_acentos(re.sub(r"`[^`\n]*`", " ", frase)).casefold()  # sin el código: `analisis/diagramas/`
                for m in re.finditer(r"`([^`\n]+)`", frase):
                    v = next((v for v in reversed(verbos) if v.end() <= m.start()), None)
                    ruta = re.sub(r"^<p>/", "", m.group(1).strip())
                    if v is None or NIEGA.search(frase[:m.start()]) or DESDE.search(frase[v.end():m.start()]):
                        continue
                    for variante in expande(ruta) if "/" in ruta or "." in ruta else []:
                        r = regla_de(re.sub(r"<[^>]*>|\*", "x", variante), reglas)
                        if (r and not puede_escribir(n, variante, r) and r["dueno"] not in frase
                                and not any(a in nombra for a in ALIAS.get(r["dueno"], ()))):
                            avisos_.append(f"{doc}:{linea}: «{v.group(0)} … `{m.group(1)}`»: esa ruta es de {r['dueno']} "
                                           f"({fichero}); una skill escribe solo lo suyo: si la escribe otra, nómbrala en "
                                           "la frase (si la frase no dice que la escribe, no hace falta)")
                            break
    for r in reglas:
        if r["dueno"] in textos and (r["dueno"], r["patron"]) not in declaradas:
            nuevos.append(f"{fichero}: la regla `{r['patron']}` es de {r['dueno']}, pero su «Qué escribe» no la declara")
    errores.extend(dict.fromkeys(nuevos))  # una vez cada uno: las variantes de una ruta con llaves dan el mismo
    avisos.extend(dict.fromkeys(avisos_))


def comprobar_piezas():
    """Una pieza por capacidad: fuera de DIAGRAMAS ningún script ni página (SCRIPTS) pinta Mermaid ni exporta BPMN, y
    ningún documento del paquete salvo REDACCION lleva una lista de muletillas (se remite a REDACCION)."""
    for f in ficheros_del_paquete():
        ruta = f.relative_to(RAIZ).as_posix()
        skill = f.relative_to(SKILLS).parts[0] if SKILLS in f.parents else None
        if f.suffix.lower() in SCRIPTS and skill != DIAGRAMAS:
            texto = f.read_text(encoding="utf-8", errors="replace")
            for pieza in PIEZAS_DE_DIAGRAMAS:
                if pieza in texto:
                    errores.append(f"{ruta}: escribe «{pieza}»: solo {DIAGRAMAS} pinta Mermaid y exporta BPMN; usa su "
                                   "mermaid.py o su diagrama.py")
        elif f.suffix == ".md" and ruta != REDACCION:
            lineas = [str(i) for i, linea in enumerate(f.read_text(encoding="utf-8", errors="replace").splitlines(), 1)
                      if LISTA_MULETILLAS.match(linea)]
            if lineas:
                errores.append(f"{ruta}:{','.join(lineas[:5])}: lleva una lista de muletillas («- «…» →»); las reglas de "
                               f"prosa están solo en {REDACCION}: remite a ese fichero")


def ordenes_uv(texto, markdown):
    """(línea, orden) de las órdenes de uv de un texto y (línea, None) en cada título, que empieza otro apartado. En
    Markdown, solo el código: cada línea de un bloque (las partidas con \\ son una) y cada código en línea; en otro
    fichero, cada línea desde «uv run» o «uv sync»."""
    en_bloque, partida = False, None
    for i, linea in enumerate(texto.splitlines(), 1):
        s = linea.strip()
        if not markdown:
            for m in UV_ORDEN.finditer(linea):
                yield i, linea[m.start():]
        elif s.startswith("```"):
            en_bloque, partida = not en_bloque, None
        elif en_bloque:
            inicio, previa = partida or (i, "")
            orden = f"{previa} {s.rstrip(chr(92))}".strip()
            partida = (inicio, orden) if s.endswith("\\") else None
            if partida is None:
                yield inicio, re.sub(r"^\$\s*", "", orden)
        elif re.match(r"#+\s", s):
            yield i, None
        else:
            for m in re.finditer(r"`([^`\n]+)`", linea):
                yield i, m.group(1).strip()


def fija_el_python(orden):
    """Si una orden «uv run» fija el Python (UV_PYTHON_FIJO antes del programa); None si no es una orden (no lleva
    programa: «Nunca uses `uv run` sin…»)."""
    fichas = re.findall(r"\"[^\"]*\"|'[^']*'|\S+", orden[len("uv run"):])
    opciones, k = set(), 0
    while k < len(fichas):
        ficha = fichas[k]
        if not ficha.startswith("-"):
            return bool(opciones & UV_PYTHON_FIJO)
        nombre = ficha.split("=", 1)[0]
        opciones.add(nombre)
        k += 2 if nombre in UV_CON_VALOR and "=" not in ficha else 1
    return None


def comprobar_uv_run():
    """Ninguna orden uv run del paquete deja a uv elegir el Python: lleva --python, salvo dentro de un proyecto
    (--directory o --project, o tras un uv sync en el mismo apartado), que usa el suyo. Solo cuentan las órdenes
    (ordenes_uv) y las opciones de uv, antes del programa."""
    for f in ficheros_del_paquete():
        if f.suffix not in TEXTOS:
            continue
        lineas, tras_sync = [], False
        for i, orden in ordenes_uv(f.read_text(encoding="utf-8", errors="replace"), f.suffix == ".md"):
            if orden is None:
                tras_sync = False
            elif orden.startswith("uv run") and fija_el_python(orden) is False and not tras_sync:
                lineas.append(str(i))
            tras_sync = tras_sync or bool(orden and re.search(r"(?<![\w-])uv sync\b", orden))
        if lineas:
            errores.append(f"{f.relative_to(RAIZ).as_posix()}:{','.join(lineas[:5])}: una orden uv run sin --python: uv "
                           'puede elegir un Python 3.9 y mcp pide 3.10 o superior (uv run --no-project --python ">=3.10" …); '
                           "dentro de un proyecto, --directory antes del programa o uv sync antes en el mismo apartado")


def anota_prueba(nombre, r, ruta, pytest=False, segundos=None):
    """0 bien y 1 error. Un selftest.py sale con otro código (2) si falta un requisito: aviso. Con pytest, todo lo que
    no es 0 es un fallo (2: no se pudieron recoger las pruebas)."""
    tiempo = f" · {segundos:.2f} s" if segundos is not None else ""
    print(f"Prueba de {nombre}: {'bien' if r.returncode == 0 else f'falla (código {r.returncode})'}{tiempo}", flush=True)
    if r.returncode == 1 or (r.returncode and pytest):
        errores.append(f"{ruta} falla:\n" + (r.stdout + r.stderr)[-1500:])
    elif r.returncode:
        avisos.append(f"{ruta} no se pudo completar (falta un requisito)")


def version_de(paquete):
    """La versión instalada de un paquete en el Python del comprobador, o None."""
    try:
        return importlib.metadata.version(paquete)
    except importlib.metadata.PackageNotFoundError:
        return None


def orden_de_pytest(pytest, mcp, uv, carpeta):
    """La orden de las pruebas de ingeniería inversa: este Python si tiene pytest y mcp>=1.2,<2 (con mcp 2 el simulador
    no arranca: importa mcp.server.fastmcp); si no, uv, que los trae; None si tampoco hay uv. pytest y mcp son sus
    versiones (None si no están) y uv, su ruta."""
    if pytest and mcp and (1, 2) <= tuple(map(int, re.findall(r"\d+", mcp)[:2])) < (2,):
        return [sys.executable, "-m", "pytest", "-q", str(carpeta)]
    if uv:
        # sin UV_PYTHON, uv elige el Python que encuentra, también un 3.9, y mcp pide 3.10 (UV_RUN)
        python = [] if os.environ.get("UV_PYTHON") else ["--python", ">=3.10"]
        return ["uv", "run", "--no-project", *python, "--with", "pytest", "--with", "mcp>=1.2,<2",
                "python", "-m", "pytest", "-q", str(carpeta)]
    return None


def ejecuta_grupos(grupos, entorno, trabajos=2):
    """Subprocesos independientes con concurrencia limitada; errores y avisos se anotan en el hilo principal.
    Devuelve medidas en el orden de entrada. No comparte cwd ni altera el entorno del proceso padre.
    """
    if trabajos < 1:
        raise ValueError("trabajos debe ser al menos 1")

    def ejecuta(grupo):
        inicio = time.perf_counter()
        try:
            resultado = corre(grupo["orden"], env=entorno, cwd=grupo.get("cwd"))
        except OSError as e:
            resultado = subprocess.CompletedProcess(grupo["orden"], 1, "", str(e))
        return resultado, time.perf_counter() - inicio

    inicio = time.perf_counter()
    medidas = [None] * len(grupos)
    with ThreadPoolExecutor(max_workers=trabajos) as pool:
        pendientes = {pool.submit(ejecuta, g): (k, g) for k, g in enumerate(grupos)}
        for futuro in as_completed(pendientes):
            k, grupo = pendientes[futuro]
            resultado, segundos = futuro.result()
            anota_prueba(grupo["nombre"], resultado, grupo["ruta"], grupo.get("pytest", False), segundos)
            medidas[k] = {"nombre": grupo["nombre"], "segundos": segundos, "codigo": resultado.returncode}
    print(f"Grupos: {len(grupos)} · hasta {trabajos} en paralelo · "
          f"{time.perf_counter() - inicio:.2f} s de reloj", flush=True)
    return medidas


def pruebas_de_las_skills(trabajos=2):
    """Las pruebas de pruebas/<skill>/ contra el plugin que se comprueba, que reciben en PLUGIN_A_PROBAR."""
    # PYTHONUTF8=1 salvo que se pida otra cosa: la matriz de GitHub prueba un Windows con PYTHONUTF8=0, como el de un
    # compañero, para que las pruebas vean la consola y los ficheros en cp1252. Sin bytecode: las pruebas importan
    # módulos del plugin y dejarían __pycache__ dentro (restos_de_bytecode)
    entorno = dict(os.environ, PLUGIN_A_PROBAR=str(RAIZ), PYTHONUTF8=os.environ.get("PYTHONUTF8", "1"),
                   PYTHONDONTWRITEBYTECODE="1")
    grupos = []
    for p in sorted(PRUEBAS.glob("*/selftest.py")):
        grupos.append({"nombre": p.parent.name, "orden": [sys.executable, str(p)],
                       "ruta": p.relative_to(REPO).as_posix()})
    for p in sorted(PRUEBAS.glob("evaluaciones/*/prueba_puntuar.py")):  # las de los puntuadores de las evaluaciones
        grupos.append({"nombre": p.parent.relative_to(PRUEBAS).as_posix(), "orden": [sys.executable, str(p)],
                       "ruta": p.relative_to(REPO).as_posix()})
    inversa = PRUEBAS / "appian-reverse-engineering"
    orden = orden_de_pytest(version_de("pytest"), version_de("mcp"), shutil.which("uv"), inversa)
    if orden is None:
        print("Prueba de appian-reverse-engineering: no se pudo completar")
        avisos.append(f"{inversa.relative_to(REPO).as_posix()} no se pudo completar: faltan pytest o mcp y no hay uv "
                      "para traerlos (pip install pytest \"mcp>=1.2,<2\")")
    else:
        # Inversa suele ser el grupo más largo: empieza junto al primero, no al terminar los demás.
        grupos.insert(0, {"nombre": "appian-reverse-engineering", "orden": orden,
                          "ruta": inversa.relative_to(REPO).as_posix(), "cwd": str(inversa), "pytest": True})
    return ejecuta_grupos(grupos, entorno, trabajos)


def restos_de_bytecode():
    """Tras las pruebas, ningún __pycache__ en skills/: algo importó un módulo del plugin sin evitar el bytecode."""
    for d in sorted(SKILLS.rglob("__pycache__")):
        errores.append(f"{d.relative_to(RAIZ).as_posix()}: queda tras las pruebas; algo escribió bytecode dentro del "
                       "plugin (sys.dont_write_bytecode = True antes del import, o PYTHONDONTWRITEBYTECODE=1 al lanzarlo)")


def sin_version_ni_rutas(salida):
    """La salida --json de requisitos.py sin lo que cambia de un equipo a otro: la versión de Python y las rutas."""
    datos = json.loads(salida)
    datos["python"] = "<versión>"
    for r in datos.get("requisitos", []):
        if r.get("ruta"):
            r["ruta"] = "<ruta>"
    return datos


def git_bash():
    """El bash de Git para Windows, con el que Claude Code lanza los hooks en Windows, o None (el de System32 es WSL)."""
    candidatos = [shutil.which("bash")] + [str(Path(os.environ[v], "Git", "bin", "bash.exe"))
                                           for v in ("ProgramFiles", "ProgramW6432") if os.environ.get(v)]
    return next((c for c in candidatos if c and "system32" not in c.lower() and Path(c).is_file()), None)


def shells_del_hook() -> list:
    """(nombre, orden del shell) con los que se prueba el hook: sh en macOS y Linux; en Windows, Git Bash (el shell de
    los hooks; None si no está, que es un fallo de la prueba) y PowerShell."""
    if os.name != "nt":
        return [("sh", [shutil.which("sh") or "/bin/sh", "-c"])]
    bash = git_bash()
    return [("Git Bash", [bash, "-c"] if bash else None),
            ("PowerShell", [shutil.which("powershell") or "powershell", "-NoProfile", "-NonInteractive", "-Command"])]


def solo_python(carpeta: Path, shell: str) -> Path:
    """Una carpeta para el PATH con un `python` que lanza este Python y sin python3: python.bat para PowerShell y, para
    sh y Git Bash, un script con #! (los dos lo ejecutan sin bit de ejecución en Windows). Cada shell, su carpeta:
    PowerShell intentaría abrir el script sin extensión."""
    carpeta.mkdir(parents=True)
    f, texto = (("python.bat", f'@"{sys.executable}" %*\n') if shell == "PowerShell"
                else ("python", f'#!/bin/sh\nexec "{Path(sys.executable).as_posix()}" "$@"\n'))
    (carpeta / f).write_bytes(texto.encode("utf-8"))  # con \n también en Windows: sh no acepta \r\n
    (carpeta / f).chmod(0o755)
    return carpeta


def prueba_de_requisitos():
    """requisitos.py del plugin que se comprueba, en una carpeta de trabajo y una carpeta personal temporales (con
    espacios) y con la consola en cp1252, como en Windows: con todo lo opcional ausente, su --json es el de
    pruebas/requisitos-esperado.json salvo versión y rutas; si falta algo opcional sale con 0 y si falta Python, con 1;
    avisa de la copia suelta de una skill del plugin en ~/.claude/skills/, también con el nombre que tenía antes; y
    --breve y el hook de inicio de sesión salen siempre con 0 y avisan una sola vez de lo que falta, y el hook no deja
    nada en la salida de error."""
    fallos = []
    script, tabla = RAIZ / "requisitos.py", RAIZ / "requisitos.json"
    if not (script.is_file() and tabla.is_file()):
        fallos.append("faltan requisitos.py o requisitos.json en la raíz del plugin")
    else:
        opcional = ",".join(r["id"] for r in json.loads(tabla.read_text(encoding="utf-8")) if not r["imprescindible"])
        with tempfile.TemporaryDirectory(prefix="requisitos-") as tmp:
            trabajo = Path(tmp) / "Carpeta con espacios" / "Gestión app"
            trabajo.mkdir(parents=True)

            def requisitos(*args, sin="", casa="vacía", orden=None, path=None):
                carpeta = Path(tmp) / "casas" / casa
                carpeta.mkdir(parents=True, exist_ok=True)
                entorno = dict(os.environ, APPIAN_RE_HOME=str(carpeta), REQUISITOS_SIN=sin, PYTHONIOENCODING="cp1252",
                               CLAUDE_PLUGIN_ROOT=str(RAIZ))
                entorno.pop("PYTHONUTF8", None)
                if path is not None:
                    entorno["PATH"] = path
                r = corre(orden or [sys.executable, str(script), *args], env=entorno, cwd=str(trabajo))
                return r.returncode, r.stdout, r.stdout + r.stderr

            def espera(cond, que, salida):
                if not cond:
                    fallos.append(f"{que}:\n{salida[-1500:]}")

            c, out, todo = requisitos("--json", sin=opcional)
            esperado = (PRUEBAS / "requisitos-esperado.json").read_text(encoding="utf-8")
            try:
                igual = c == 0 and sin_version_ni_rutas(out) == sin_version_ni_rutas(esperado)
            except ValueError:
                igual = False
            espera(igual, "con REQUISITOS_SIN de todo lo opcional, --json no es pruebas/requisitos-esperado.json (si el "
                   "cambio es a propósito, regenéralo desde una carpeta vacía: APPIAN_RE_HOME=<otra carpeta vacía> "
                   f"REQUISITOS_SIN={opcional} python3 requisitos.py --json > pruebas/requisitos-esperado.json)", todo)
            c, out, todo = requisitos("--json", sin="playwright,docx")
            try:
                ausentes = {r["id"] for r in json.loads(out)["requisitos"] if r["presente"] is False}
            except ValueError:
                ausentes = set()
            espera(c == 0 and {"playwright", "docx"} <= ausentes,
                   "con REQUISITOS_SIN=playwright,docx no sale con 0 o no los da por ausentes", todo)
            c, out, todo = requisitos(sin="python")
            espera(c == 1 and "Python" in out, "con REQUISITOS_SIN=python no sale con 1 diciendo que falta Python", todo)
            # sin uv o sin el Dev MCP, ingeniería inversa no puede trabajar («bloquea»): con --skill de esa skill sale con
            # 1; sin --skill, con 0 y lo dice; con --skill de otra, con 0
            bloqueo = "Sin uv, appian-reverse-engineering no puede trabajar"
            for args, codigo in ((("--skill", "appian-reverse-engineering"), 1), ((), 0), (("--skill", "appian-prototipos"), 0)):
                c, out, todo = requisitos(*args, sin="uv")
                espera(c == codigo and (bloqueo in out) == (codigo == 1 or not args),
                       f"con REQUISITOS_SIN=uv y {' '.join(args) or 'sin --skill'}, no sale con {codigo} o "
                       f"{'no dice' if codigo == 1 or not args else 'dice'} «{bloqueo}»", todo)
            # el Appian MCP Server: está (el http <entorno>/mcp del Dev MCP), no se puede comprobar (un http del mismo
            # dominio que el Dev MCP o, sin él, de Appian: puede ser, con --mcp-server-name) o falta (los demás http,
            # como GitHub o Notion, no lo son)
            docs = {"appian-docs": {"type": "http", "url": "https://appian-docs-public.mcp.kapa.ai"}}
            devmcp = {"command": "uv", "args": ["run", "--directory", "bundle", "lcp_mcp_server"],
                      "env": {"LCP_URL": "https://entorno.example.com/suite"}}
            ajenos = {"github": {"type": "http", "url": "https://api.githubcopilot.com/mcp/"},
                      "notion": {"type": "http", "url": "https://mcp.notion.com/mcp"}}
            for servidores, estado in (({**docs, "appian-dev": devmcp, "appian": {"type": "http",
                                         "url": "https://entorno.example.com/mcp"}}, True),
                                       ({**docs, **ajenos, "appian-dev": devmcp, "otro": {"type": "http",
                                         "url": "https://otro-entorno.example.com/mcp"}}, None),
                                       ({**docs, **ajenos, "appian-dev": devmcp}, False),
                                       ({**docs, **ajenos, "sitio": {"type": "http",
                                         "url": "https://sitio.appiancloud.com/mcp"}}, None),
                                       ({**docs, **ajenos}, False),
                                       (docs, False)):
                (trabajo / ".mcp.json").write_text(json.dumps({"mcpServers": servidores}), encoding="utf-8")
                c, out, todo = requisitos("--json")
                try:
                    fila = next(r for r in json.loads(out)["requisitos"] if r["id"] == "appian-mcp-server")
                except (ValueError, StopIteration):
                    fila = {}
                espera(c == 0 and fila.get("presente", "?") is estado
                       and (estado is not None or "--mcp-server-name" in (fila.get("nota") or "")),
                       f"con {', '.join(servidores)} en .mcp.json, el Appian MCP Server no sale como "
                       f"{ {True: 'presente', None: 'no comprobable (con --mcp-server-name)', False: 'ausente'}[estado]}",
                       todo)
            (trabajo / ".mcp.json").unlink()
            for suelta, hoy in (("appian-reverse-engineering", "appian-reverse-engineering"),
                                (ANTIGUO, "appian-prototipos")):
                copia = Path(tmp) / "casas" / suelta / ".claude" / "skills" / suelta / "SKILL.md"
                copia.parent.mkdir(parents=True)
                copia.write_text(f"---\nname: {suelta}\n---\n", encoding="utf-8")
                c, out, todo = requisitos("--json", casa=suelta)
                try:
                    avisos = " ".join(json.loads(out)["avisos"])
                except ValueError:
                    avisos = ""
                espera(suelta in avisos and hoy in avisos, f"una copia suelta de {suelta} en ~/.claude/skills/ no da aviso",
                       todo)
            # --breve, para el hook de inicio de sesión: sale siempre con 0 (si no, Claude no recibe el texto), dice
            # solo lo que falta y deja la marca de que ya avisó a esta versión
            version = json.loads((RAIZ / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["version"]
            marca = Path(tmp) / "casas" / "aviso" / ".cache" / "appian-analisis-funcional" / f"avisado-{version}"
            # sin el Dev MCP ni el Appian MCP Server: dependen de la carpeta y los comprueba ingeniería inversa al empezar
            c, out, todo = requisitos("--breve", sin="docx,devmcp,appian-mcp-server", casa="aviso")
            espera(c == 0 and "Paquete docx de Node" in out and "Falta Python" not in out
                   and "Skill de PDF" not in out and "Falta Appian Dev MCP" not in out
                   and "Falta Appian MCP Server" not in out and marca.is_file(),
                   "--breve con REQUISITOS_SIN=docx,devmcp,appian-mcp-server no sale con 0 diciendo solo que falta docx "
                   "(sin el Dev MCP ni el Appian MCP Server) y dejando la marca", todo)
            c, out, todo = requisitos("--breve", sin="docx", casa="aviso")
            espera(c == 0 and not out.strip(), "--breve avisa otra vez de lo mismo", todo)
            # con la marca, sale antes de importar el extractor (lleva asyncio)
            c, out, todo = requisitos(sin="docx", casa="aviso",
                                      orden=[sys.executable, "-X", "importtime", str(script), "--breve"])
            espera(c == 0 and not out.strip() and "devmcp_extract" not in todo,
                   "--breve con la marca ya puesta importa devmcp_extract antes de mirarla", todo)
            # el hook lo lanza con los dos: el que no es el preferido calla, y sin marca, si el preferido funciona
            otro = "python3" if os.name == "nt" else "python"
            c, out, todo = requisitos("--breve", "--como", otro, sin="docx", casa="no-preferido")
            espera(c == 0 and not out.strip() and not (Path(tmp) / "casas" / "no-preferido" / ".cache").exists(),
                   f"--breve --como {otro}, con el preferido del sistema funcionando, no calla o deja la marca", todo)
            c, out, todo = requisitos("--breve", sin="python", casa="sin-python")
            espera(c == 0 and "Falta Python" in out, "--breve con REQUISITOS_SIN=python no sale con 0 diciendo que falta", todo)
            # el hook de hooks/hooks.json tal cual, con la carpeta del plugin en su sitio: python3 y python en la misma
            # orden (sh en macOS y Linux; Git Bash, el shell de los hooks, y PowerShell en Windows) y el aviso una sola vez
            try:
                grupos = json.loads((RAIZ / "hooks" / "hooks.json").read_text(encoding="utf-8"))["hooks"]["SessionStart"]
                ordenes = [h["command"] for g in grupos if "startup" in g.get("matcher", "").split("|") for h in g["hooks"]]
            except (OSError, ValueError, KeyError, TypeError):
                ordenes = []
            espera(len(ordenes) == 1, "hooks/hooks.json no tiene un hook SessionStart para «startup»", "")
            for nombre, shell in shells_del_hook():
                if shell is None:
                    fallos.append(f"en Windows, la prueba del hook necesita {nombre}, el shell con el que Claude Code lanza "
                                  "los hooks (el bash de System32 es WSL y no vale)")
                    continue
                # la orden de Python que no está no deja nada en la salida de error (el «Python was not found» del python3
                # de Windows); PowerShell, que solo lanza los hooks si no hay Git Bash, da el suyo si la orden ni existe
                callado = lambda out, todo: todo == out or nombre == "PowerShell"
                for orden in ordenes:
                    orden = orden.replace("${CLAUDE_PLUGIN_ROOT}", RAIZ.as_posix())
                    for vez in (1, 2):
                        c, out, todo = requisitos(sin="docx", casa=f"hook-{nombre}", orden=[*shell, orden])
                        espera(c == 0 and out.count("Paquete docx de Node") == (1 if vez == 1 else 0) and callado(out, todo),
                               f"el hook de inicio de sesión ({nombre}), la {'primera' if vez == 1 else 'segunda'} vez, "
                               f"no sale con 0, no avisa de docx {'una vez' if vez == 1 else 'ninguna vez'} o deja algo en "
                               "la salida de error", todo)
                    # con solo `python` en el PATH (sin python3, como en muchos Windows), el hook avisa una vez y
                    # «Detalle» dice python, el que funciona
                    carpeta = solo_python(Path(tmp) / "solo python" / nombre, nombre)
                    for vez in (1, 2):
                        c, out, todo = requisitos(sin="docx", casa=f"solo-python-{nombre}", orden=[*shell, orden],
                                                  path=str(carpeta))
                        bien = (out.count("Detalle: python ") == 1 and "Detalle: python3" not in out if vez == 1
                                else "Detalle" not in out)
                        espera(c == 0 and bien and callado(out, todo), f"el hook con solo python en el PATH ({nombre}), la "
                               f"{'primera' if vez == 1 else 'segunda'} vez, no sale con 0, no dice "
                               f"{'una vez «Detalle: python»' if vez == 1 else 'nada'} o deja algo en la salida de error",
                               todo)
    print(f"Prueba de requisitos: {'bien' if not fallos else 'falla'}")
    errores.extend(f"Prueba de requisitos: {f}" for f in fallos)


def copia_del_plugin(destino):
    """Copia del plugin con lo que va en el paquete: sin pruebas/, docs/, CLAUDE.md ni restos."""
    destino.mkdir(parents=True)
    for p in sorted(RAIZ.iterdir()):
        if p.name in NO_VAN_EN_EL_PAQUETE or p.name in CACHES or p.name.endswith(".plugin"):
            continue
        if p.is_dir():
            shutil.copytree(p, destino / p.name, ignore=shutil.ignore_patterns(*CACHES, "*.plugin"))
        else:
            shutil.copy2(p, destino / p.name)
    return destino


def probar_comprobador(nombres):
    """Prueba del propio comprobador, con una copia temporal del plugin sin pruebas/ (como la del paquete)."""
    fallos = []
    # un nombre y un código de tres letras de pruebas/clientes.txt: el repositorio tampoco los escribe
    terminos = terminos_de_clientes()
    cliente = next((t for t, _p, _r, es_nombre in terminos if es_nombre), "")
    codigo = next((t for t, _p, _r, es_nombre in terminos if not es_nombre), "")
    if not (cliente and codigo):
        fallos.append(f"{CLIENTES.relative_to(REPO).as_posix()} no tiene un nombre y un código de tres letras con los "
                      "que probar la comprobación de clientes")
    # pytest de ingeniería inversa, con versiones simuladas: el Python del sistema solo si tiene pytest y mcp>=1.2,<2
    # (con mcp 2 el simulador no arranca); si no, uv; sin uv, ninguna orden
    for pytest, mcp, uv, quien in (("8.3.0", "1.26.0", "/bin/uv", "sistema"), ("8.3.0", "1.26.0", None, "sistema"),
                                   ("8.3.0", "2.2.0", "/bin/uv", "uv"), ("8.3.0", "2.0.0rc1", "/bin/uv", "uv"),
                                   ("8.3.0", "1.1.3", "/bin/uv", "uv"), (None, "1.26.0", "/bin/uv", "uv"),
                                   ("8.3.0", None, "/bin/uv", "uv"), ("8.3.0", "2.2.0", None, None)):
        orden = orden_de_pytest(pytest, mcp, uv, Path("inversa"))
        elegido = orden and ("sistema" if orden[0] == sys.executable else orden[0])
        if elegido != quien or (quien == "uv" and "mcp>=1.2,<2" not in orden):
            fallos.append(f"con pytest {pytest}, mcp {mcp} y uv {uv}, las pruebas de ingeniería inversa van con "
                          f"{elegido or 'nada'} y no con {quien or 'nada'}: {orden}")
    with tempfile.TemporaryDirectory(prefix="comprobar-plugin-") as tmp:
        copia = copia_del_plugin(Path(tmp) / "Carpeta con espacios" / "plugin")
        skill = copia / "skills" / nombres[0]

        def comprueba(*extra):
            r = corre([sys.executable, str(Path(__file__).resolve()), "--plugin", str(copia), *extra],
                      env=dict(os.environ, PYTHONUTF8="1"))
            return r.returncode, r.stdout + r.stderr

        def espera(cond, que, salida):
            if not cond:
                fallos.append(f"{que}:\n{salida[-1500:]}")

        c, out = comprueba()
        espera(c == 0, "la copia sin pruebas/ no pasa las comprobaciones", out)
        caso = skill / "ejemplos" / "x" / "proyecto.md"
        caso.parent.mkdir(parents=True)
        caso.write_text("# Proyecto de ejemplo\n", encoding="utf-8")
        c, out = comprueba()
        espera(c == 1 and "ejemplos/" in out and "forma de proyecto" in out,
               "una skill con ejemplos/x/proyecto.md no da error", out)
        shutil.rmtree(skill / "ejemplos")
        prueba = skill / "tests" / "test_x.py"
        prueba.parent.mkdir()
        prueba.write_text("def test_x():\n    pass\n", encoding="utf-8")
        c, out = comprueba()
        espera(c == 1 and "tests/" in out, "una skill con tests/ no da error", out)
        shutil.rmtree(skill / "tests")
        # la marca de un cliente (su brand-*.json o su logo) va en <p>/prototipo/ del proyecto, no en una skill
        for nombre in ("brand-cliente.json", "logo-cliente-on-dark.svg", "symbol-cliente.svg"):
            marca = skill / "assets" / nombre
            marca.parent.mkdir(exist_ok=True)
            marca.write_text("{}\n" if nombre.endswith(".json") else "<svg xmlns='http://www.w3.org/2000/svg'/>\n", encoding="utf-8")
            c, out = comprueba()
            espera(c == 1 and nombre in out and "prototipo/" in out, f"una skill con assets/{nombre} no da error", out)
            marca.unlink()
        # la marca de inferido es 🔶 en todas las skills; la de antes, el círculo azul, es un error
        nota = skill / "references" / "marca-antigua.md"
        nota.parent.mkdir(exist_ok=True)
        nota.write_text(f"# Marcas\n\n{MARCA_ANTIGUA} inferido\n", encoding="utf-8")
        c, out = comprueba()
        espera(c == 1 and "marca-antigua.md:3" in out and "🔶" in out,
               "una skill que usa como marca el círculo azul no da error", out)
        nota.unlink()
        # refactorización y el analista leen as-is/datos/ y los documentos de as-is/, nunca la extracción en bruto
        cruda = copia / "skills" / "appian-functional-analyst" / "references" / "zz-extraccion.md"
        for cita in ("as-is/extraccion/inventory.json", "mcp_raw/"):
            cruda.write_text(f"# Datos\n\nLee `{cita}`.\n", encoding="utf-8")
            c, out = comprueba()
            espera(c == 1 and "zz-extraccion.md:3" in out and "as-is/datos/" in out,
                   f"el analista que cita {cita} no da error", out)
        cruda.unlink()
        # el nombre anterior de una skill (appian-prototipos-<cliente>, por prefijo) solo lo cita el README, para retirar
        # las copias sueltas; un SKILL.md, no
        doc = skill / "SKILL.md"
        original = doc.read_text(encoding="utf-8")
        doc.write_text(original + f"\nAntes se llamaba `{ANTIGUO}`.\n", encoding="utf-8")
        c, out = comprueba()
        espera(c == 1 and ANTIGUO in out and "hoy appian-prototipos" in out,
               "un SKILL.md que cita el nombre anterior de una skill no da error", out)
        # la descripción, 1000 bytes UTF-8 como mucho (la documentación dice 1024 caracteres: con tildes, menos bytes)
        larga = "Prueba de tamaño. No hace nada más. "
        while len((larga + "é").encode("utf-8")) <= 1001:
            larga += "é"
        larga += "a" * (1001 - len(larga.encode("utf-8")))
        doc.write_text(re.sub(r"^description: .*$", lambda _m: f'description: "{larga}"', original, count=1, flags=re.M),
                       encoding="utf-8")
        c, out = comprueba()
        espera(c == 1 and f"{nombres[0]}: la descripción tiene 1001 bytes" in out,
               f"una descripción de 1001 bytes ({len(larga)} caracteres, con tildes) no da error", out)
        # cada SKILL.md manda comprobar el equipo con su nombre antes de la primera tarea
        doc.write_text(original.replace(f"--skill {nombres[0]}", "--skill otra"), encoding="utf-8")
        c, out = comprueba()
        espera(c == 1 and f"requisitos.py --skill {nombres[0]}" in out,
               "un SKILL.md sin la línea de requisitos.py con su nombre no da error", out)
        doc.write_text(original, encoding="utf-8")
        # la regla «Dudas de Appian» nombra el MCP appian-docs, así que tiene que estar en el .mcp.json del plugin
        mcp = copia / ".mcp.json"
        config = mcp.read_text(encoding="utf-8")
        conf = json.loads(config)
        conf["mcpServers"]["otro-nombre"] = conf["mcpServers"].pop("appian-docs", {})
        mcp.write_text(json.dumps(conf, indent=2), encoding="utf-8")
        c, out = comprueba()
        espera(c == 1 and "appian-docs, que no está en .mcp.json" in out,
               "un .mcp.json sin el servidor appian-docs no da error", out)
        mcp.write_text(config, encoding="utf-8")
        # la orden zip del README deja fuera lo de desarrollo: sin «pruebas/*», el .plugin llevaría las pruebas
        readme = copia / "README.md"
        texto = readme.read_text(encoding="utf-8")
        readme.write_text(texto.replace(' "pruebas/*"', ""), encoding="utf-8")
        c, out = comprueba()
        espera(c == 1 and "la orden zip no deja fuera pruebas/*" in out,
               "una orden zip del README que mete pruebas/ en el paquete no da error", out)
        # la tabla de requisitos del README es la salida de requisitos.py --tabla-readme, sin retoques a mano
        readme.write_text(texto.replace("<!-- requisitos:fin -->", "| a mano | | | | |\n<!-- requisitos:fin -->"),
                          encoding="utf-8")
        c, out = comprueba()
        espera(c == 1 and "la tabla de requisitos no es la salida" in out,
               "una tabla de requisitos del README retocada a mano no da error", out)
        # el README tampoco nombra clientes; sí cita el nombre anterior de prototipos, para retirar las copias sueltas
        readme.write_text(texto + f"\nHecho para {cliente}.\n", encoding="utf-8")
        c, out = comprueba()
        espera(c == 1 and "README.md:" in out and "clientes.txt" in out, "un README que nombra a un cliente no da error", out)
        readme.write_text(texto + f"\nRetira `{ANTIGUO}` si la tienes suelta.\n", encoding="utf-8")
        c, out = comprueba()
        espera(c == 0, "un README que cita el nombre anterior de prototipos da error", out)
        readme.write_text(texto, encoding="utf-8")
        # un script que lee la salida de otro programa como texto sin decir la codificación la lee en la de la consola
        # (cp1252 en Windows): una ruta con tilde sale mal
        scripts = skill / "scripts"
        scripts.mkdir(exist_ok=True)
        lee = scripts / "zz_lee.py"
        lee.write_text("import subprocess\nr = subprocess.run(['npm', 'root', '-g'], capture_output=True, text=True)\n",
                       encoding="utf-8")
        c, out = comprueba()
        espera(c == 1 and "zz_lee.py:2" in out and "encoding" in out,
               "un subprocess.run(text=True) sin encoding no da error", out)
        lee.write_text("import subprocess\nr = subprocess.run(['npm', 'root', '-g'], capture_output=True, text=True,\n"
                       "                   encoding='utf-8', errors='replace')\n", encoding="utf-8")
        c, out = comprueba()
        espera(c == 0, "un subprocess.run(text=True) con encoding da error", out)
        lee.unlink()
        # un script que escribe en la consola sin pasarla a UTF-8 se rompe en un Windows sin UTF-8 con «→» o «✓»
        (scripts / "zz_dice.py").write_text('if __name__ == "__main__":\n    print("hecho \u2192 ✓")\n', encoding="utf-8")
        c, out = comprueba()
        espera(c == 1 and "zz_dice.py" in out and "UTF-8" in out, "un script que imprime sin reconfigure no da error", out)
        (scripts / "zz_dice.py").write_text('import sys\nif __name__ == "__main__":\n    for s in (sys.stdout, sys.stderr):\n'
                                            '        s.reconfigure(encoding="utf-8")\n    print("hecho \u2192 ✓")\n',
                                            encoding="utf-8")
        c, out = comprueba()
        espera(c == 0, "un script que imprime con reconfigure da error", out)
        (scripts / "zz_dice.py").unlink()
        # un script que escribe texto sin fijar el final de línea lo deja con \r\n en Windows: write_text(), open() y
        # Path.open() sin newline= y el write() de ElementTree a una ruta; con newline="\n", en binario o al leer, no
        guarda = scripts / "zz_guarda.py"
        guarda.write_text('from pathlib import Path\nPath("x.md").write_text("a\\n", encoding="utf-8")\n'
                          'with open("x.md", "w", encoding="utf-8") as f:\n    f.write("a\\n")\n'
                          'with Path("x.md").open("a", encoding="utf-8") as f:\n    f.write("a\\n")\n'
                          'def guarda(arbol):\n    arbol.write("x.drawio", encoding="utf-8")\n', encoding="utf-8")
        c, out = comprueba()
        espera(c == 1 and "zz_guarda.py:2,3,5,8:" in out and "final de línea" in out and 'newline="\\n"' in out,
               "un script que escribe texto sin fijar el final de línea (write_text, open sin newline, Path.open y "
               "ElementTree.write a una ruta) no da error en sus cuatro líneas", out)
        guarda.write_text('with open("x.md", "w", encoding="utf-8", newline="\\n") as f:\n    f.write("a\\n")\n'
                          'with open("x.png", "wb") as f:\n    f.write(b"")\n'
                          'def lee_y_guarda(arbol, f, web):\n    arbol.write(f, encoding="unicode")\n'
                          '    return open("x.md", encoding="utf-8").read() + web.open("https://example.org", "w").read()\n',
                          encoding="utf-8")
        c, out = comprueba()
        espera(c == 0, 'un script que escribe con newline="\\n", en binario, o que solo lee o abre una URL, da error', out)
        guarda.unlink()
        # un script que importa otro de su carpeta deja __pycache__ en el plugin si no lo evita
        (scripts / "zz_modulo.py").write_text("X = 1\n", encoding="utf-8")
        (scripts / "zz_usa.py").write_text("import sys\nimport zz_modulo\n", encoding="utf-8")
        c, out = comprueba()
        espera(c == 1 and "zz_usa.py:2" in out and "dont_write_bytecode" in out,
               "un script que importa un módulo de su carpeta sin dont_write_bytecode no da error", out)
        (scripts / "zz_modulo.py").unlink()
        (scripts / "zz_usa.py").unlink()
        # también un generador de galerias/ o templates/ que importa un módulo de scripts/ de su skill (sail_helpers)
        kit = copia / "skills" / "appian-prototipos"
        for generador in (kit / "galerias" / "zz" / "generar_app.py", kit / "templates" / "zz_generar.py"):
            generador.parent.mkdir(exist_ok=True)
            generador.write_text("import sys\nsys.path.insert(0, 'scripts')\nfrom sail_helpers import *\n", encoding="utf-8")
            c, out = comprueba()
            espera(c == 1 and f"{generador.parent.name}/{generador.name}:3" in out and "dont_write_bytecode" in out,
                   f"un {generador.parent.name}/{generador.name} que importa sail_helpers sin dont_write_bytecode no da "
                   "error", out)
            generador.write_text("import sys\nsys.dont_write_bytecode = True\nsys.path.insert(0, 'scripts')\n"
                                 "from sail_helpers import *\n", encoding="utf-8")
            c, out = comprueba()
            espera(c == 0, f"un {generador.parent.name}/{generador.name} con dont_write_bytecode da error", out)
            generador.unlink()
        shutil.rmtree(kit / "galerias" / "zz")
        # una orden uv run sin --python deja a uv elegir el Python: puede ser un 3.9, y mcp pide 3.10; salvo dentro de un
        # proyecto (--directory, --project o tras uv sync en el mismo bloque de código), que usa el suyo (T25)
        # (solo las órdenes: los bloques de código y el código en línea que empieza por uv run y lleva un programa; las
        # líneas partidas con \ son una; un uv sync antes en el mismo apartado vale; las opciones, solo antes del programa)
        orden = skill / "references" / "zz-uv.md"
        for texto, error in (('`uv run --no-project --with "mcp>=1.2,<2" python "<skill>/scripts/x.py" doctor`', True),
                             ("`uv run python x.py`", True),
                             ("`uv run python x.py --directory salida`", True),
                             ("```bash\nuv run playwright install chromium\nuv sync\n```", True),
                             ("## Instalar\n\n`uv sync`\n\n## Usar\n\n`uv run playwright install chromium`", True),
                             ('`uv run --no-project --python ">=3.10" --with "mcp>=1.2,<2" python x.py doctor`', False),
                             ("`uv run --directory bundle python -m servidor`", False),
                             ("```bash\ncd bundle\nuv sync\nuv run playwright install chromium\n```", False),
                             ("1. `uv sync` en la carpeta del bundle.\n2. `uv run playwright install chromium`.", False),
                             ("```bash\nuv sync\n```\n\nY después:\n\n```bash\nuv run playwright install chromium\n```",
                              False),
                             ('```bash\nuv run --no-project \\\n  --python ">=3.10" python x.py\n```', False),
                             ("Nunca uses `uv run` sin `--python` fuera de un proyecto.", False)):
            orden.write_text(f"# Orden\n\n{texto}\n", encoding="utf-8")
            c, out = comprueba()
            espera((c == 1 and "zz-uv.md:" in out and "--python" in out) if error else c == 0,
                   f"una orden «{texto}» {'no ' if error else ''}da error", out)
        orden.unlink()
        # nada personal en el paquete, con límite de palabra y sin distinguir acentos ni mayúsculas: el HYDRAULIC de
        # viewer-static.min.js (en la copia) no es «Raúl»; C:/Users/<usuario> es la ruta neutra
        personal = skill / "references" / "zz-personal.md"
        for dato in ("C:/Users/rgmoya/Documents", "C:\\Users\\otro\\Documents", "lo revisó RAÚL", "según raul",
                     "/home/claude/proyecto", "D:/Proyectos IA/app", "github.com/raulogm077/x",
                     "/Users/jgarcia/Library/x", "`/home/jgarcia/x`", "usuario raul_garcia", "rgmoya_minsait"):
            personal.write_text(f"# Notas\n\n{dato}\n", encoding="utf-8")
            c, out = comprueba()
            espera(c == 1 and "zz-personal.md:3" in out and "dato personal" in out, f"una skill que dice «{dato}» no da error", out)
        personal.write_text("# Notas\n\nC:/Users/<usuario>/Documents · ELECTRO_HYDRAULIC · C:/Users/%USERNAME%/x · "
                            "C:/Users/Public/x · https://api.example.org/users/12 · /home/<usuario>/x\n", encoding="utf-8")
        c, out = comprueba()
        espera(c == 0 and "viewer-static.min.js" not in out,
               "C:/Users/<usuario>, %USERNAME%, Public, una URL con /users/ o HYDRAULIC dan error", out)
        personal.unlink()
        # el nombre de un fichero también cuenta
        for nombre in ("rgmoya-notas.md", f"{cliente.lower()}-notas.md"):
            f = skill / "references" / nombre
            f.write_text("# Notas\n\nTexto neutro.\n", encoding="utf-8")
            c, out = comprueba()
            espera(c == 1 and nombre in out, f"un fichero que se llama {nombre} no da error", out)
            f.unlink()
        # la única excepción es author.name de plugin.json (y owner.name de marketplace.json)
        manifiesto = copia / ".claude-plugin" / "plugin.json"
        antes = manifiesto.read_text(encoding="utf-8")
        manifiesto.write_text(antes.replace('"description": "', '"description": "De Raúl: ', 1), encoding="utf-8")
        c, out = comprueba()
        espera(c == 1 and "plugin.json:" in out and "dato personal" in out,
               "un plugin.json que nombra a Raúl fuera de author.name no da error", out)
        manifiesto.write_text(antes, encoding="utf-8")
        # el plugin no lleva clientes (pruebas/clientes.txt): su nombre, en ningún fichero; los códigos de tres letras que
        # lo delatan, solo en los datos (*.json, galerias/, templates/) y en mayúsculas: «según el <código>» en un
        # documento o el código en minúsculas son palabras corrientes (T13)
        galeria = copia / "skills" / "appian-prototipos" / "galerias" / "zz-galeria.json"
        for dato in (f'"ubicacion": "Sede {cliente}"', f'"sede": "{codigo}"', f'"cliente": "{cliente.title()}"'):
            galeria.write_text("{\n " + dato + "\n}\n", encoding="utf-8")
            c, out = comprueba()
            espera(c == 1 and "zz-galeria.json:2" in out and "clientes.txt" in out, f"una galería que dice {dato} no da error", out)
        plantilla = copia / "skills" / "appian-prototipos" / "templates" / "zz-notas.md"
        plantilla.write_text(f"# Notas\n\nSede {codigo}.\n", encoding="utf-8")
        c, out = comprueba()
        espera(c == 1 and "zz-notas.md:3" in out and "clientes.txt" in out, f"una plantilla que dice {codigo} no da error", out)
        plantilla.unlink()
        galeria.write_text('{\n "ruta": "datos/' + codigo.lower() + '/2026"\n}\n', encoding="utf-8")
        siglas = skill / "references" / "zz-siglas.md"
        siglas.write_text(f"# Siglas\n\nSegún el {codigo}, el alcance se cierra antes del plan.\n", encoding="utf-8")
        c, out = comprueba()
        espera(c == 0, f"«{codigo.lower()}» en minúsculas en una galería o «según el {codigo}» en un documento dan error "
               "como cliente", out)
        galeria.unlink()
        siglas.unlink()
        # fuera de skills/ también: lo que va en la raíz del paquete (requisitos.json, hooks/) no nombra clientes
        gancho = copia / "hooks" / "zz-cliente.json"
        gancho.parent.mkdir(exist_ok=True)
        gancho.write_text('{\n "description": "Para ' + cliente + '"\n}\n', encoding="utf-8")
        c, out = comprueba()
        espera(c == 1 and "zz-cliente.json:2" in out and "clientes.txt" in out, "un fichero de hooks/ que nombra a un cliente no da error", out)
        gancho.unlink()
        # ni docs/, pruebas/, .github/ ni CLAUDE.md del repositorio, aunque no vayan en el paquete; y el límite es
        # solo una letra: OP_<cliente>, <cliente>2026 o brand_<cliente>.json también lo nombran
        casos = {copia / "docs" / "zz-plan.md": (f"# Plan\n\nPara {cliente}.\n", "3"),
                 copia / ".github" / "workflows" / "zz.yml": (f"# Pruebas\n\nname: {cliente}\n", "3"),
                 copia / "CLAUDE.md": (f"# Repositorio\n\nDe {cliente}.\n", "3"),
                 skill / "references" / "zz-op.md": (f"# Código\n\nOP_{cliente.upper()}\n", "3"),
                 copia / "hooks" / "zz-anio.json": ('{\n "id": "' + cliente.lower() + '2026"\n}\n', "2"),
                 skill / "references" / f"brand_{cliente.lower()}.md": ("# Marca\n\nTexto neutro.\n", "nombre")}
        for f, (texto, _linea) in casos.items():
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(texto, encoding="utf-8")
        c, out = comprueba()
        for f, (_texto, linea) in casos.items():
            espera(c == 1 and f"{f.relative_to(copia).as_posix()}:{linea}:" in out and "clientes.txt" in out,
                   f"{f.relative_to(copia).as_posix()}, que nombra a un cliente, no da error", out)
            f.unlink()
        shutil.rmtree(copia / "docs")
        shutil.rmtree(copia / ".github")
        # un dato en base64 (las fuentes de una galería) no es texto: un código entre + y / no lo nombra
        fuente = copia / "skills" / "appian-prototipos" / "galerias" / "zz-fuente.html"
        fuente.write_text(f'<style>src:url(data:font/woff2;base64,{"A" * 40}+{codigo}/{cliente.lower()}0{"B" * 40})'
                          "</style>\n", encoding="utf-8")
        c, out = comprueba()
        espera(c == 0, "un código o un nombre dentro de un dato en base64 dan error como cliente", out)
        fuente.unlink()
        # un dueño por salida (pruebas/propietarios.json): «Qué escribe» declara solo lo de esa skill o lo que su regla le
        # deja en «tambien», y cada dueño declara sus reglas
        def cambia(nombre, cambio):
            doc = copia / "skills" / nombre / "SKILL.md"
            antes = doc.read_text(encoding="utf-8")
            despues = cambio(antes)
            espera(despues != antes, f"la prueba no pudo cambiar {nombre}/SKILL.md (¿falta su «Qué escribe»?)", "")
            doc.write_text(despues, encoding="utf-8")
            c, out = comprueba()
            doc.write_text(antes, encoding="utf-8")
            return c, out

        declara = lambda linea: lambda t: t.replace("## Qué escribe\n", f"## Qué escribe\n\n{linea}\n", 1)
        c, out = cambia("appian-refactorizacion", declara("- `as-is/`: prueba"))
        espera(c == 1 and "appian-refactorizacion/SKILL.md" in out and "`as-is/`" in out
               and "appian-reverse-engineering" in out, "una skill que declara as-is/ sin ser ingeniería inversa no da error", out)
        c, out = cambia("appian-diagramas-bpmn", declara("- `analisis/diagramas/zz.json`: prueba"))
        espera(c == 0, "diagramas, que está en «tambien» de analisis/diagramas/*.json, da error al declararlo", out)
        c, out = cambia("appian-prototipos", declara("- `analisis/diagramas/zz.json`: prueba"))
        espera(c == 1 and "appian-prototipos/SKILL.md" in out and "analisis/diagramas/zz.json" in out,
               "prototipos, que no está en «tambien» de analisis/diagramas/*.json, no da error al declararlo", out)
        c, out = cambia("appian-refactorizacion", lambda t: re.sub(r"^- `refactorizacion/propuesta\.md`.*\n", "", t, flags=re.M))
        espera(c == 1 and "`refactorizacion/`" in out and "no la declara" in out,
               "una regla de propietarios.json que su dueño no declara no da error", out)
        c, out = cambia(nombres[0], lambda t: re.sub(r"^## (Qué escribe|What it writes)\n.*?(?=^## |\Z)", "", t,
                                                       flags=re.S | re.M))
        espera(c == 1 and f"{nombres[0]}/SKILL.md" in out and "Qué escribe" in out,
               "un SKILL.md sin el apartado «Qué escribe» no da error", out)
        # prototipo/ es de prototipos: el analista solo la crea vacía («crea_vacia»), así que no puede declarar lo de dentro
        c, out = cambia("appian-functional-analyst", declara("- `prototipo/app.json`: prueba"))
        espera(c == 1 and "appian-functional-analyst/SKILL.md" in out and "prototipo/app.json" in out,
               "el analista, que solo crea vacía prototipo/, no da error al declarar prototipo/app.json", out)
        # el cuerpo de SKILL.md y references/ tampoco dicen que la skill escribe una ruta de otra sin nombrarla (T16): es
        # una heurística, así que avisa sin dar error
        cuerpo = lambda frase: lambda t: t.replace("## Qué escribe\n", f"{frase}\n\n## Qué escribe\n", 1)
        c, out = cambia("appian-refactorizacion", cuerpo("Al terminar, escribe `as-is/datos/zz.json`."))
        espera(c == 0 and re.search(r"Aviso · skills/appian-refactorizacion/SKILL\.md:\d+: .*as-is/datos/zz\.json.*"
                                    r"appian-reverse-engineering", out),
               "un SKILL.md que dice en su cuerpo que escribe una ruta de otra skill no avisa (o da error)", out)
        referencia = copia / "skills" / "appian-refactorizacion" / "references" / "zz-escribe.md"
        frases_ = [("La propuesta deja `<p>/as-is/datos/zz.json` al día.", True),
                   ("Actualiza `refactorizacion/propuesta.md` y `as-is/datos/zz.json`.", True),
                   ("Updates `as-is/datos/zz.json` after each run.", True),
                   ("Sobrescribe `analisis/funcional.md` con la propuesta.", True),
                   ("En general, `as-is/datos/zz.json` tiene lo que hace falta.", False),
                   ("Crea la propuesta a partir de `as-is/datos/zz.json`.", False),
                   ("No escribas nada en `as-is/`.", False),
                   ("Never writes to `as-is/` or `analisis/`.", False),
                   ("Ingeniería inversa crea `as-is/datos/zz.json` y el analista guarda `analisis/funcional.md`.", False),
                   ("`devmcp_extract.py` de appian-reverse-engineering escribe `as-is/datos/zz.json`.", False),
                   ("Lee `as-is/datos/zz.json` y escribe `refactorizacion/propuesta.md`.", False)]
        referencia.write_text("# Pasos\n\n" + "\n\n".join(f for f, _ in frases_) + "\n", encoding="utf-8")
        c, out = comprueba()
        for k, (frase, avisa) in enumerate(frases_):
            dice = re.search(rf"Aviso · \S*zz-escribe\.md:{3 + 2 * k}:", out) is not None
            espera(c == 0 and dice == avisa, f"una referencia que dice «{frase}» {'no ' if avisa else ''}avisa (o da "
                   "error)", out)
        referencia.unlink()
        # una pieza por capacidad: solo diagramas pinta Mermaid y exporta BPMN, en cualquier script (también .js, .mjs,
        # .cjs, .html y .htm, e ingeniería inversa, cuyo panel lo genera un agente en el proyecto); un documento .md puede
        # citarlos; y las muletillas solo están en redaccion.md
        inversa = copia / "skills" / "appian-reverse-engineering" / "scripts"
        piezas = {scripts / "zz_bpmn.py": '<bpmndi:BPMNDiagram id="d"/>', inversa / "zz_pinta.py": "mermaid.initialize({})",
                  scripts / "zz-pinta.js": "mermaid.initialize({})", scripts / "zz-bpmn.mjs": "bpmndi:BPMNDiagram",
                  scripts / "zz-bpmn.cjs": "BPMNDiagram", scripts / "zz-pinta.html": "<script>mermaid.initialize({})</script>",
                  scripts / "zz-pinta.htm": "<script>mermaid.initialize({})</script>"}
        for pieza, dato in piezas.items():
            pieza.write_text(f"PLANTILLA = '{dato}'\n", encoding="utf-8")
        c, out = comprueba()
        for pieza, dato in piezas.items():
            espera(c == 1 and re.search(rf"Error · {re.escape(pieza.relative_to(copia).as_posix())}: escribe .*"
                                        r"appian-diagramas-bpmn", out),
                   f"{pieza.relative_to(copia).as_posix()}, fuera de diagramas con {dato}, no da error", out)
            pieza.unlink()
        cita = skill / "references" / "zz-cita.md"
        cita.write_text("# Comprobar\n\nEl `.bpmn` lleva `bpmndi:BPMNDiagram` y `mermaid.initialize`.\n", encoding="utf-8")
        c, out = comprueba()
        espera(c == 0, "un documento .md que cita las piezas da error", out)
        cita.unlink()
        lista = skill / "references" / "zz-muletillas.md"
        lista.write_text("# Prosa\n\n- «cabe destacar» → quítalo\n", encoding="utf-8")
        c, out = comprueba()
        espera(c == 1 and "zz-muletillas.md:3" in out and "redaccion.md" in out,
               "una lista de muletillas fuera de redaccion.md no da error", out)
        lista.unlink()
        # --completo --plugin pasa las pruebas del repositorio a la copia: con sus scripts rotos, ninguna pasa
        # (si falta un requisito, como pytest sin uv, esa prueba no se completa, pero tampoco pasa)
        for py in (copia / "skills").rglob("*.py"):
            py.write_text('raise RuntimeError("roto a propósito por la prueba del comprobador")\n', encoding="utf-8")
        # y un __pycache__ en una skill tras las pruebas es un error: algo escribió bytecode dentro del plugin
        resto = skill / "scripts" / "__pycache__" / "zz.cpython-313.pyc"
        resto.parent.mkdir(parents=True)
        resto.write_bytes(b"")
        c, out = comprueba("--completo")
        espera(f"skills/{nombres[0]}/scripts/__pycache__" in out and "bytecode" in out,
               "un __pycache__ en una skill tras las pruebas no da error", out)
        # las evaluaciones de enrutado y de malas prácticas no ejecutan scripts del plugin (leen las descripciones de
        # SKILL.md y los datos de pruebas/): con los scripts rotos siguen pasando
        suites = (sorted(p.parent.name for p in PRUEBAS.glob("*/selftest.py")) + ["appian-reverse-engineering"]
                  + [f"evaluaciones/{e}" for e in ("demo", "evolutivo", "incoherencias", "evolutivo-urgencia",
                                                   "coste-retoque")])
        espera(c == 1 and all(f"Prueba de {s}:" in out and f"Prueba de {s}: bien" not in out for s in suites),
               "--completo --plugin no pasa las pruebas del repositorio a la copia", out)
    print(f"Prueba del comprobador: {'bien' if not fallos else 'falla'}")
    errores.extend(f"Prueba del comprobador: {f}" for f in fallos)


def frontmatter(texto):
    m = re.match(r"^---\n(.*?)\n---\n", texto, re.S)
    if not m:
        return {}
    campos, actual = {}, None
    for linea in m.group(1).splitlines():
        if re.match(r"^[a-z-]+:", linea):
            actual, _, valor = linea.partition(":")
            campos[actual] = valor.strip()
        elif actual:
            campos[actual] += " " + linea.strip()
    for k, v in campos.items():
        v = v.lstrip(">|").strip()
        if len(v) > 1 and v[0] == v[-1] and v[0] in "\"'":
            v = v[1:-1]
        campos[k] = v
    return campos


def seccion(texto, titulo):
    i = texto.find(titulo + "\n")
    if i < 0:
        return None
    resto = texto[i + len(titulo) + 1:]
    fin = re.search(r"^## ", resto, re.M)
    return resto[: fin.start()] if fin else resto


def sin_urls(texto):
    return re.sub(r"https?://\S+", " ", texto)


def main(completo, plugin=None, trabajos=2):
    global RAIZ, SKILLS
    if plugin:
        RAIZ = Path(plugin).resolve()
        SKILLS = RAIZ / "skills"
        if not SKILLS.is_dir():
            print(f"Error · {RAIZ} no es una copia del plugin: no tiene skills/")
            return 1
    nombres = sorted(p.parent.name for p in SKILLS.glob("*/SKILL.md"))
    textos = {n: (SKILLS / n / "SKILL.md").read_text(encoding="utf-8") for n in nombres}
    servidores = set(json.loads((RAIZ / ".mcp.json").read_text(encoding="utf-8")).get("mcpServers", {}))

    for n, t in textos.items():
        fm = frontmatter(t)
        d = fm.get("description", "")
        if fm.get("name") != n:
            errores.append(f"{n}: el name del SKILL.md es «{fm.get('name')}»")
        if not d:
            errores.append(f"{n}: sin descripción")
        elif len(d.encode("utf-8")) > MAX_DESCRIPCION:
            errores.append(f"{n}: la descripción tiene {len(d.encode('utf-8'))} bytes (máximo {MAX_DESCRIPCION} en UTF-8: "
                           "la documentación dice 1024 caracteres y se deja margen)")
        if "<" in d or ">" in d:
            errores.append(f"{n}: la descripción lleva < o >")
        if d and not re.search(r"(^|[.:;] )(No|Not) ", d):
            errores.append(f"{n}: la descripción no dice qué no hace")

    # Lo que lleva cada skill
    comprobar_contenido(nombres)

    # Nada personal ni de un cliente en el paquete
    comprobar_personales_y_clientes()

    # Un dueño por salida y una pieza por capacidad
    comprobar_propietarios(textos)
    comprobar_piezas()

    # Las órdenes uv run fijan el Python, salvo dentro de un proyecto
    comprobar_uv_run()

    # Skills citadas
    documentos = [RAIZ / "README.md"] + [SKILLS / n / "SKILL.md" for n in nombres]
    for n in nombres:
        if n != "appian-best-practices":  # sus referencias citan documentación, no skills
            documentos += sorted((SKILLS / n / "references").glob("*.md"))
    for doc in documentos:
        texto = sin_urls(doc.read_text(encoding="utf-8"))
        for m in re.finditer(r"(?<![\w./-])(appian-[a-z0-9]+(?:-[a-z0-9]+)*)", texto):
            nombre = m.group(1)
            if nombre in nombres or nombre in EXTERNAS or nombre in NO_SKILLS:
                continue
            hoy = next((h for prefijo, h in ANTERIORES.items() if nombre.startswith(prefijo)), None)
            if not (hoy and doc == RAIZ / "README.md"):
                errores.append(f"{doc.relative_to(RAIZ)}: cita «{nombre}», que no está en el plugin"
                               + (f" (hoy {hoy})" if hoy else ""))

    # Ficheros que cita cada SKILL.md
    for n, t in textos.items():
        codigo = re.findall(r"`([^`\n]+)`", t) + re.findall(r"^```\w*\n(.*?)^```", t, re.S | re.M)
        for palabra in " ".join(codigo).split():
            ruta = re.sub(r"^(<skill>|\$KIT|<KIT>|KIT)/", "", palabra.strip("\"'()[],;:").rstrip("."))
            if not ruta.startswith(CARPETAS) or re.search(r"[*<>{}$|]", ruta):
                continue
            if not (SKILLS / n / ruta).exists():
                errores.append(f"{n}/SKILL.md cita `{ruta}`, que no existe")

    # Cada skill comprueba el equipo antes de su primera tarea (en el chat no hay hook de inicio de sesión)
    for n, t in textos.items():
        if not re.search(rf'requisitos\.py"? --skill {re.escape(n)}(?![\w-])', t):
            errores.append(f"{n}/SKILL.md: falta en «Requisitos» la línea `python3 <skill>/../../requisitos.py --skill {n}`")

    # Rutas de una skill a otra
    for py in SKILLS.glob("*/**/*.py"):
        for m in re.finditer(r'"(appian-[a-z0-9-]+)"((?:\s*/\s*"[^"]+")+)', py.read_text(encoding="utf-8")):
            if m.group(1) in nombres:
                partes = re.findall(r'"([^"]+)"', m.group(2))
                if not SKILLS.joinpath(m.group(1), *partes).exists():
                    errores.append(f"{py.relative_to(RAIZ)}: no existe {m.group(1)}/{'/'.join(partes)}")
    for doc in documentos:
        for m in re.finditer(r"(?<![\w-])(appian-[a-z0-9-]+)/([\w.-]+(?:/[\w.-]+)*)", doc.read_text(encoding="utf-8")):
            if m.group(1) in nombres and not (SKILLS / m.group(1) / m.group(2)).exists():
                errores.append(f"{doc.relative_to(RAIZ)}: no existe {m.group(1)}/{m.group(2)}")

    # MCP
    for doc in documentos:
        for s in set(re.findall(r"mcp__([a-zA-Z0-9-]+)__", doc.read_text(encoding="utf-8"))):
            if s not in servidores:
                errores.append(f"{doc.relative_to(RAIZ)}: cita el MCP «{s}», que no está en .mcp.json")

    # Regla de dudas de Appian: nombra el MCP appian-docs, que tiene que estar en .mcp.json
    if "appian-docs" not in servidores:
        errores.append(f"«{TITULO_REGLA[3:]}» nombra el MCP appian-docs, que no está en .mcp.json")
    reglas = {}
    for n in REGLA_DOCS:
        bloque = seccion(textos.get(n, ""), TITULO_REGLA)
        if bloque is None:
            errores.append(f"{n}: falta el apartado «{TITULO_REGLA[3:]}»")
            continue
        regla = bloque.split("\n\n**")[0].strip()  # lo propio de la skill va después, en párrafos con negrita
        if "appian-docs" not in regla:
            errores.append(f"{n}: «{TITULO_REGLA[3:]}» no nombra el MCP appian-docs")
        reglas[n] = regla
    if len(set(reglas.values())) > 1:
        errores.append("La regla «Dudas de Appian» no es igual en " + ", ".join(reglas))

    # Frases largas repetidas entre SKILL.md
    vistas = {}
    for n, t in textos.items():
        regla = seccion(t, TITULO_REGLA) or ""
        cuerpo = t.replace(regla, "")
        for frase in re.split(r"(?<=[.:;])\s+|\n", re.sub(r"`[^`]*`", "X", cuerpo)):
            palabras = re.findall(r"\w+", frase.lower())
            if len(palabras) >= 14:
                vistas.setdefault(" ".join(palabras), set()).add(n)
    for frase, en in vistas.items():
        if len(en) > 1:
            avisos.append(f"Frase repetida en {', '.join(sorted(en))}: «{frase[:80]}…»")

    # Versión
    version = json.loads((RAIZ / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["version"]
    filas = re.findall(r"^\| (\d+\.\d+\.\d+[\w.-]*) \|", (RAIZ / "README.md").read_text(encoding="utf-8"), re.M)
    if not filas or filas[0] != version:
        errores.append(f"plugin.json dice {version} y la última versión del README es {filas[0] if filas else 'ninguna'}")

    # La orden zip del README, con la que se hace el .plugin, deja fuera lo que no va en el paquete
    fuera = [n if Path(n).suffix else f"{n}/*" for n in NO_VAN_EN_EL_PAQUETE] + [f"*{c}*" for c in CACHES] + ["*.plugin"]
    ordenes = re.findall(r"`(zip [^`]+)`", (RAIZ / "README.md").read_text(encoding="utf-8"))
    if not ordenes:
        errores.append("README.md: falta la orden zip que hace el .plugin")
    for orden in ordenes:
        falta = [f for f in fuera if f'"{f}"' not in orden]
        if falta:
            errores.append(f"README.md: la orden zip no deja fuera {', '.join(falta)}")

    # La tabla de requisitos del README sale de requisitos.json, para que no diverjan
    tabla = re.search(r"^<!-- requisitos:inicio -->\n(.*?)^<!-- requisitos:fin -->",
                      (RAIZ / "README.md").read_text(encoding="utf-8"), re.S | re.M)
    generada = corre([sys.executable, str(RAIZ / "requisitos.py"), "--tabla-readme"], env=dict(os.environ, PYTHONUTF8="1"))
    if not tabla:
        errores.append("README.md: falta la tabla de requisitos entre <!-- requisitos:inicio --> y <!-- requisitos:fin -->")
    elif generada.returncode or tabla.group(1).strip() != generada.stdout.strip():
        errores.append("README.md: la tabla de requisitos no es la salida de `python3 requisitos.py --tabla-readme`; "
                       "pon esa salida entre <!-- requisitos:inicio --> y <!-- requisitos:fin -->")

    if completo:
        pruebas_de_las_skills(trabajos)
        inicio = time.perf_counter()
        prueba_de_requisitos()
        print(f"Tiempo de requisitos: {time.perf_counter() - inicio:.2f} s", flush=True)
        restos_de_bytecode()
        if not plugin:  # el comprobador se prueba una vez, desde el repositorio
            inicio = time.perf_counter()
            anota_prueba("ejecución de grupos", corre([sys.executable, str(PRUEBAS / "test_bateria.py")],
                        env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1")), "pruebas/test_bateria.py", pytest=True)
            probar_comprobador(nombres)
            print(f"Tiempo del comprobador: {time.perf_counter() - inicio:.2f} s", flush=True)

    for a in avisos:
        print("Aviso ·", a)
    for e in errores:
        print("Error ·", e)
    print(f"{len(nombres)} skills · {len(errores)} errores · {len(avisos)} avisos")
    return 1 if errores else 0


if __name__ == "__main__":
    for s_ in (sys.stdout, sys.stderr):  # consolas de Windows sin UTF-8
        s_.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--completo", action="store_true", help="además, las pruebas de cada skill")
    ap.add_argument("--plugin", help="otra copia del plugin, p. ej. la del paquete (por defecto, este repositorio)")
    ap.add_argument("--trabajos", type=int, choices=range(1, 9), default=2,
                    help="grupos simultáneos con --completo (1 a 8; por defecto 2; 1 conserva ejecución secuencial)")
    args = ap.parse_args()
    sys.exit(main(args.completo, args.plugin, args.trabajos))
