#!/usr/bin/env python3
"""Comprueba el análisis de un proyecto antes de entregarlo.

Uso (<p> es la carpeta del proyecto o su carpeta analisis/):
  comprobar.py <p> [--fuentes fuentes/] [--corregir-citas]
  comprobar.py <p> --impacto impacto/FU-04.md --fuentes fuentes/        informe listo, antes de aplicar
  comprobar.py <p> --anterior versiones/v1.1 [--impacto impacto/FU-04.md]   después de aplicar
  comprobar.py <p> --impacto impacto/FU-04.md        informe «Estado: sin cambios»: no hay versión nueva ni copia
  comprobar.py <p> --df-cliente      el DF del cliente: lo citado por su nombre existe (pantallas, reglas comunes,
                                     ACT-nn, NOT-nn), sin IDs internos a la vista y con «Ver …» en cada página y
                                     sección de la matriz. Sin funcional.md, es lo que se comprueba

Errores (✗, salida 1) y avisos (·):
  - estructura: los apartados de cada fichero con su número;
  - IDs: definidos una vez y en su sitio, citados solo si existen, ninguna pieza vigente remite a una anulada;
  - completo: historias con perfil, pantalla, prioridad y criterios; pantallas con sus partes y captura;
    pasos con quién y pantalla; pendientes con a quién preguntar;
  - DF limpio: sin fuentes, marcas de estado ni términos de Appian a la vista, comentarios cerrados; lo mismo en
    «Qué cambia» de las versiones 1.0 y siguientes de decisiones.md, que sale en el Word, y además (aviso) sin D-nn,
    «punto N», el informe ni muletillas;
  - prototipo (aviso): cada pregunta nueva (Q-nn de «Preguntas abiertas» en prototipo/*trazabilidad*.md) con su PC;
  - redacción (avisos): muletillas de references/redaccion.md, frases largas o repetidas, palabras vagas sin cifra;
  - funcional ↔ técnico, si hay tecnico.md: cada dato del DF con su campo y viceversa, cada pantalla, aviso,
    relación con otro sistema, perfil y criterio (HU-nn.m e INT-nn.m) en su apartado técnico, decisiones con su
    porqué y su verificación, y la misma versión en los tres ficheros;
  - con --fuentes: citas con el minuto de una intervención real y sin nombres de participantes;
  - con --anterior: ningún ID desaparece, la versión sube si cambia el funcional o el técnico (si no cambian y sube,
    aviso, salvo a la 1.0) y tiene su fila; lista lo nuevo y lo cambiado, y avisa del texto que queda viejo (lo que
    una pieza cambiada ya no dice y sigue en otra línea, sin tocar en esta versión) y del criterio nuevo o con otro
    texto que no está en una línea con dado, cuando y entonces (los de antes que no se tocan, no);
  - con --impacto: los IDs del informe existen o son nuevos; «Requiere» es «—» o «Sí (motivo)», y «Sí» en lo que
    cambia o anula algo 🔒; después de aplicar, cada dependencia tiene resultado, cada cambio está declarado y lo 🔒
    solo cambia con aprobación; con «Estado: sin cambios», ningún punto por aplicar (y aviso si la versión ha subido);
  - con una aplicación existente (<p>/as-is/datos/inventario.json): hallazgos, NV y REF solo en la trazabilidad del DF
    y citados solo si existen; la Situación de cada objeto de técnico §13 (siempre que tenga filas) contra el
    inventario y los objetos de fuera de la aplicación (lo «Nuevo» y lo que «Sustituye» no existe todavía); prioridad
    «—» en las historias de lo que ya hace la aplicación; con propuesta de refactorización, las REF citadas en su
    Diagnóstico y las DEC en sus Pendientes, una DT por cada REF de su Solución y la tabla de migración en técnico §3.
    Avisa de lo que se modifica o se usa con un hallazgo Alta (¿refactorización antes?) o con algo sin verificar
    (¿PC o PT?) que no cita ninguna PT ni PC, y de las citas «[FU-nn H-…]» y «[FU-nn NV-…]» a un as-is/ anterior (su
    huella en fuentes/indice.json no es la de ahora). Sin as-is/, nada de esto. El «Origen» de las historias ya no se
    escribe (lo deriva indice.py cambios): si está, vale;
  - con unidades de cambio (analisis/cambios.md, references/cambios.md): lo que exige el técnico es lo de las unidades
    en curso, y la Situación de §13 se compara con la línea base (as-is/ más lo que han construido las unidades); avisa
    (y el aviso se apaga solo) de un punto aplicado sin reflejo en el técnico, de un punto que falta en la DT «Cambio
    sobre lo construido» y de un defecto urgente sin su prueba en §14. Sin cambios.md, nada de esto;
  - técnico §13 con tabla (aviso): cada objeto que se construye o cambia dice «Para» qué requisito es (HU, PAN o ACT) o
    «Base»; de ahí salen las issues de construcción. Si la tabla aún no tiene la columna, un solo aviso.
"""
import argparse
import bisect
import collections
import json
import pathlib
import re
import sys
sys.dont_write_bytecode = True  # sin __pycache__ en el plugin: no se escribe fuera del proyecto

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import leer_fuentes as lf
import modelo as mo
import redaccion as rd
import unidades as un

SECCIONES = {"F": [str(n) for n in range(1, 12)], "T": [str(n) for n in range(0, 16)], "D": ["versiones", "decisiones"]}
PRIORIDADES = ("imprescindible", "deseable")
TIPOS_D = mo.TIPOS_D
TERMINOS_APPIAN = [r"record types?", r"record lists?", r"process models?", r"\bsail\b", r"expression rules?",
                   r"reglas? de expresi[oó]n", r"smart services?", r"data stores?", r"\bcdts?\b", r"\ba![a-z]\w*",
                   r"appian designer", r"record actions?", r"interface objects?", r"\bdesigner\b",
                   r"vistas? de registro", r"acci[oó]n(es)? de registro", r"listas? de registros", r"tipos? de registro",
                   r"modelos? de proceso", r"\bsites?\b", r"\bportal(es)? de appian", r"grupos? de appian"]
VAGAS = ["rápido", "rápidamente", "pronto", "en breve", "periódicamente", "frecuentemente", "a tiempo", "muchos",
         "muchas", "varios", "varias", "gran volumen", "gran cantidad"]

errores = 0


def informe(nombre, lista, grave=True):
    global errores
    mas = f" … y {len(lista) - 40} más" if len(lista) > 40 else ""
    print(("✓ " if not lista else ("✗ " if grave else "· ")) + nombre +
          ("" if not lista else f": {len(lista)} → {', '.join(map(str, lista[:40]))}{mas}"))
    if grave and lista:
        errores += 1


def comprobar_anexo(m):
    """El anexo «Quién puede hacer qué» del funcional, si lo hay, es el que sale ahora de las pantallas: si se cambió el
    nombre de una parte o quién la usa y no se regeneró, el DF lo enseñaría viejo. Aviso; se apaga con
    indice.py derivadas --escribir."""
    import indice as ix   # aquí: comprobar.py no necesita indice.py para lo demás
    L = m.docs["F"].lineas
    ini = next((i for i, l in enumerate(L) if l.startswith("## Anexo")), None)
    if ini is None:
        return
    fin = next((i for i in range(ini + 1, len(L)) if L[i].startswith("## ")), len(L))
    actual = [l.rstrip() for l in L[ini:fin]]
    while actual and not actual[-1]:
        actual.pop()
    informe("el anexo «Quién puede hacer qué» al día (si no: indice.py derivadas <p> --escribir)",
            [] if actual == ix.anexo(m) else ["no es el que sale ahora de las pantallas"], grave=False)


def anulada(m, pid):
    p = m.piezas.get(pid)
    if not p:
        return False
    return p.anulada or (bool(p.padre) and m.piezas.get(p.padre) is not None and m.piezas[p.padre].anulada)


def visible(l):
    """Texto de una línea sin comentarios, enlaces de imagen ni código."""
    l = mo.sin_comentarios(l)
    l = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", l)
    return re.sub(r"`[^`]*`", "", l)


def nombres(texto, conocidos=()):
    """Nombres de una celda: la celda entera si es un nombre conocido; si no, la lista separada por comas."""
    t = mo.sin_comentarios(texto).strip()
    if mo.normaliza(t) in conocidos:
        return [t]
    return [x.strip() for x in re.split(r",|;", t) if x.strip()]


def clave_pid(pid):
    return (mo.tipo_de(pid), [int(x) for x in re.findall(r"\d+", pid)])


# ------------------------------------------------------------------ estructura e IDs
def comprobar_estructura(m):
    for d, esperadas in SECCIONES.items():
        if d not in m.docs:
            if d == "F":
                informe("existe funcional.md", ["falta"])
            continue
        hay = {s[0] for s in m.docs[d].secciones}
        faltan = [s for s in esperadas if s not in hay and not any(h.startswith(s) for h in hay if not h.isdigit())]
        informe(f"{mo.DOCS[d]}: apartados con su título («## N. Título»)", faltan)


def comprobar_ids(m):
    cnt = collections.Counter(p.tipo for p in m.piezas.values() if not p.anulada)
    print("  " + " · ".join(f"{t}: {cnt[t]}" for t in mo.TIPOS if cnt[t]))
    informe("IDs definidos una sola vez", [f"{i} ({mo.DOCS[d]} l.{n})" for i, d, n in m.duplicados])
    informe("cada ficha o fila con ID está en su apartado (si no, es una cita y no debe abrir ficha o fila)",
            [f"{i} ({mo.DOCS[d]} l.{n + 1})" for i, d, n in m.fuera_de_casa])
    sueltas = [f"{p.id} ({p.donde()}): restaura la cabecera o une la fila a su tabla"
               for p in m.piezas.values() if p.forma == "fila" and mo.RX_FILA.match(p.cabecera)]
    if sueltas:
        informe("filas con ID dentro de una tabla con cabecera", sueltas)
    rotas = collections.defaultdict(list)
    for d, D in m.docs.items():
        for k, l in enumerate(D.lineas):
            if k in D.ajenas:   # las filas del DF del cliente en decisiones.md citan lo suyo
                continue
            for r in mo.ids_en(mo.sin_comentarios(l)):
                if r not in m.piezas:
                    rotas[r].append(f"{d}{k + 1}")
    informe("IDs citados que existen", sorted(f"{r} ({', '.join(v[:3])})" for r, v in rotas.items()))
    malas = []
    for p in m.piezas.values():
        if anulada(m, p.id) or p.tipo == "D":
            continue
        for k, l in enumerate(m.bloque(p.id)):
            for r in mo.ids_en(mo.sin_comentarios(l)):
                if r != p.id and anulada(m, r) and f"~~{r}~~" not in l and not re.search(r"anulad|respondid", mo.normaliza(l)):
                    malas.append(f"{p.id}→{r}")
    informe("ninguna pieza vigente remite a una anulada", sorted(set(malas)))


# ------------------------------------------------------------------ completo
def perfiles(m):
    for _, cab, filas in m.tablas("F", "2"):
        if cab and mo.normaliza(cab[0]) == "perfil":
            return [f[0] for f in filas if f and f[0]]
    return []


def alcance(ctx):
    """Lo que tiene que estar en el técnico: con analisis/cambios.md, las piezas de las unidades en curso con sus
    criterios (el técnico «completo» exige lo suyo, no la aplicación entera, tampoco con la primera unidad); sin
    cambios.md, None: todo."""
    if not ctx.hay:
        return None
    ids = {x for u in ctx.unidades if u.estado in un.EN_CURSO for x in ctx.raices_de(u.id)}
    # lo que construye según técnico §13 («Para»): la construcción inicial no tiene informes que la cuenten
    en_curso = {u.id for u in ctx.unidades if u.estado in un.EN_CURSO}
    ids |= {ctx.m.raiz_de(x) for f in ctx.filas if f["unidad"] in en_curso for x in mo.ids_en(f["para"])}
    return ids | {h for x in ids if x in ctx.m.piezas for h in ctx.m.piezas[x].hijos}


def nuevas_en_curso(ctx):
    """Las piezas que crea una unidad en curso (no estaban en la copia de su versión base)."""
    return {x for u in ctx.unidades if u.estado in un.EN_CURSO for x in ctx.raices_de(u.id) if ctx.nueva(x, u.id)}


def comprobar_completo(m, ctx):
    pf = {mo.normaliza(x) for x in perfiles(m)}
    informe("funcional §2: tabla de perfiles («| Perfil | …»)", [] if pf else ["falta"])
    sin_campos, perfil_mal, pan_mal, prio_mal, sin_ca, sin_como, otro_perfil = [], [], [], [], [], [], []
    usados = set()
    # Aplicación existente (E1): las historias de lo que ya hace no llevan prioridad («—»); las nuevas de una unidad, sí
    existente = ctx.inventario is not None
    nuevas = nuevas_en_curso(ctx) if existente and ctx.hay else set()
    for p in m.vigentes("HU"):
        c = m.campos(p.id)
        if not all(c.get(k) for k in ("perfil", "pantalla", "prioridad")):
            sin_campos.append(p.id)
            continue
        for x in nombres(c["perfil"], pf):
            usados.add(mo.normaliza(x))
            if pf and mo.normaliza(x) not in pf and mo.normaliza(x) != "aplicacion":   # lo que hace la propia aplicación
                perfil_mal.append(f"{p.id} «{x}»")
        if c["pantalla"].strip() not in ("—", "-") and not mo.ids_en(c["pantalla"]):
            pan_mal.append(p.id)
        sin_prioridad = existente and c["prioridad"].strip() in ("—", "-") and p.id not in nuevas
        if mo.normaliza(c["prioridad"]) not in PRIORIDADES and not sin_prioridad:
            prio_mal.append(f"{p.id} «{c['prioridad']}»")
        if not [h for h in p.hijos if not anulada(m, h)]:
            sin_ca.append(p.id)
        for paso in mo.ids_en(c.get("paso", "")):
            quien = m.campos(paso).get("quien", "") if paso in m.piezas else ""
            if quien and not any(mo.normaliza(x) in mo.normaliza(quien) for x in nombres(c["perfil"], pf)):
                otro_perfil.append(f"{p.id} ({paso}: {mo.sin_comentarios(quien).strip()})")
        de_un_df = p.estado == "🔒" and re.search(r"FU-\d+\s+[A-Z][A-Za-z]*-\w", " ".join(
            mo.RX_COMENTARIO.findall(m.docs["F"].lineas[p.ini])))   # «<!-- 🔒 FU-01 RF-07 -->»: el DF del cliente
        if not de_un_df and not re.search(r"^Como .+ quiero .+ para ", m.texto(p.id), re.M):
            sin_como.append(p.id)   # de un DF ya hecho no se inventa el «para qué»
    informe("historias con la tabla Perfil · Pantalla · Paso · Prioridad", sin_campos)
    informe("perfiles de las historias que están en §2", perfil_mal)
    informe("pantalla de cada historia: PAN-nn o —", pan_mal)
    informe("prioridad «Imprescindible» o «Deseable» (con as-is/, «—» en lo que ya hace la aplicación)" if existente
            else "prioridad «Imprescindible» o «Deseable»", prio_mal)
    informe("historias con criterios («Se acepta si:»)", sin_ca)
    informe("historias con «Como… quiero… para…»", sin_como, grave=False)
    informe("el perfil de cada historia es quien hace su paso", otro_perfil, grave=False)
    informe("perfiles de §2 que tienen alguna historia", sorted(x for x in perfiles(m) if mo.normaliza(x) not in usados),
            grave=False)

    sin_partes, sin_captura, sin_hu = [], [], []
    hu_de_pan = collections.defaultdict(set)
    for h in m.vigentes("HU"):
        for x in mo.ids_en(m.campos(h.id).get("pantalla", "")):
            hu_de_pan[x].add(h.id)
    for p in m.vigentes("PAN"):
        txt = m.texto(p.id)
        if not re.search(r"^\|\s*Parte\s*\|", txt, re.M):
            sin_partes.append(p.id)
        if not re.search(r"!\[[^\]]*\]\([^)]+\)", txt):
            sin_captura.append(p.id)
        if not hu_de_pan.get(p.id):
            sin_hu.append(p.id)
    informe("pantallas con la tabla Parte · Qué permite · Quién", sin_partes)
    informe("pantallas con su captura del prototipo", sin_captura, grave=False)
    informe("pantallas que son la pantalla de alguna historia", sin_hu, grave=False)

    sin_quien, sin_hu_act = [], []
    pasos_con_hu = {x for h in m.vigentes("HU") for x in mo.ids_en(m.campos(h.id).get("paso", ""))}
    for p in m.vigentes("ACT"):
        c = m.campos(p.id)
        if not c.get("quien") or not c.get("pantalla"):
            sin_quien.append(p.id)
        elif mo.ids_en(c["pantalla"]) and p.id not in pasos_con_hu:
            sin_hu_act.append(p.id)
    informe("pasos con Quién y Pantalla", sin_quien)
    informe("pasos con pantalla que son el paso de alguna historia", sin_hu_act, grave=False)

    pc_mal = []
    for p in m.vigentes("PC"):
        cab = [mo.normaliza(x) for x in mo.celdas(p.cabecera)]
        cel = mo.celdas(m.docs["F"].lineas[p.ini])
        if "a quien" in cab and not mo.sin_comentarios(cel[cab.index("a quien")] if cab.index("a quien") < len(cel) else "").strip(" —-"):
            pc_mal.append(p.id)
    informe("pendientes de confirmar con «A quién»", pc_mal)
    # una pregunta por fila (funcional-plantilla.md §11): dos «¿» en «Pregunta» suelen ser dos preguntas juntas, que el
    # cliente no contesta por separado; es un indicio que se revisa, no una prueba (un texto propuesto entre «¿…?» también
    # cuenta), y la fila de supuestos no se mira (campaña del 5-nov: PC-04 y PC-10 del mismo proyecto, en E2 y en E10)
    varias = []
    for p in m.vigentes("PC"):
        cab = [mo.normaliza(x) for x in mo.celdas(p.cabecera)]
        cel = mo.celdas(m.docs["F"].lineas[p.ini])
        pregunta = mo.sin_comentarios(cel[cab.index("pregunta")]) if "pregunta" in cab and cab.index("pregunta") < len(cel) else ""
        if pregunta.count("¿") > 1 and not mo.normaliza(pregunta).startswith("damos por buenos"):
            varias.append(p.id)
    informe("pendientes de confirmar con una sola pregunta por fila (dos «¿»: revisa si son dos)", varias, grave=False)
    d_mal = []
    for p in m.por_tipo("D"):
        cab = [mo.normaliza(x) for x in mo.celdas(p.cabecera)]
        cel = mo.celdas(m.docs["D"].lineas[p.ini])
        if "tipo" in cab and cab.index("tipo") < len(cel) and cel[cab.index("tipo")].strip() not in TIPOS_D:
            d_mal.append(f"{p.id} «{cel[cab.index('tipo')]}»")
    informe("decisiones con tipo CAMBIA, ANULA, VALIDA, RESPONDE o ALCANCE±", d_mal)


# ------------------------------------------------------------------ DF limpio y redacción
def lineas_prosa(m, d):
    """(número, texto visible) de las líneas de un fichero que se leen: sin títulos, código ni anexo."""
    D = m.docs[d]
    en_codigo = False
    for i, l in enumerate(D.lineas):
        if l.startswith("```"):
            en_codigo = not en_codigo
            continue
        if en_codigo or l.startswith("#") or D.seccion_de_linea[i] == "anexo" or re.match(r"^\|[\s:|-]+\|?\s*$", l):
            continue
        yield i, visible(l)


def comprobar_limpieza(m):
    if "F" not in m.docs:
        return
    fuentes, marcas, appian, abiertos = [], [], [], []
    texto = "\n".join(m.docs["F"].lineas)
    if texto.count("<!--") != texto.count("-->"):
        abiertos.append(f"{texto.count('<!--')} aperturas y {texto.count('-->')} cierres")
    for i, l in lineas_prosa(m, "F"):
        if mo.RX_FUENTE.search(l):
            fuentes.append(f"l.{i + 1}")
        if any(e in l for e in mo.ESTADOS):
            marcas.append(f"l.{i + 1}")
        for t in TERMINOS_APPIAN:
            mt = re.search(t, mo.normaliza(l))
            if mt:
                appian.append(f"l.{i + 1} «{mt.group(0)}»")
    informe("DF: comentarios <!-- --> cerrados", abiertos)
    informe("DF: fuentes (FU-) solo dentro de comentarios", fuentes)
    informe("DF: marcas de estado solo dentro de comentarios", marcas)
    informe("DF: sin términos de Appian (van en el técnico)", appian)


def comprobar_control(m):
    """La columna «Qué cambia» de las versiones 1.0 y siguientes de decisiones.md sale en el Word (control del documento,
    df_docx.js): sin fuentes, marcas de estado ni términos de Appian, como el DF (error); sin la jerga del análisis
    (D-nn, «punto N», el informe de impacto) ni muletillas (aviso). «informe» suelto solo cuenta si el DF no usa la
    palabra (si la usa, es del cliente)."""
    if "D" not in m.docs:
        return
    del_cliente = "informe" in mo.normaliza(" ".join(l for _, l in lineas_prosa(m, "F")))
    lista = rd.muletillas()
    errs, jerga = [], []
    for _, cab, filas in m.tablas("D", "versiones"):
        ncab = [mo.normaliza(c) for c in cab]
        if "que cambia" not in ncab:
            continue
        k = ncab.index("que cambia")
        for f in filas:
            mv = re.match(r"v?(\d+)\.(\d+)", f[0] if f else "")
            if not mv or int(mv.group(1)) < 1 or k >= len(f):
                continue
            t = mo.sin_comentarios(f[k])
            nt = mo.normaliza(t)
            malo = [x for x in mo.RX_FUENTE.findall(t)] + [e for e in mo.ESTADOS if e in t]
            malo += [mt.group(0) for x in TERMINOS_APPIAN for mt in [re.search(x, nt)] if mt]
            dudoso = re.findall(r"\bD-\d+\b", t) + [x.group(0) for x in re.finditer(r"\bpuntos? \d+", nt)]
            dudoso += [x.group(0) for x in re.finditer(r"\binformes? de impacto\b" if del_cliente else r"\binformes?\b", nt)]
            dudoso += [x for x in lista if re.search(rf"(?<!\w){re.escape(x)}(?!\w)", nt)]
            ver = f"{mv.group(1)}.{mv.group(2)}"
            if malo:
                errs.append(f"{ver} " + ", ".join(f"«{x}»" for x in dict.fromkeys(malo)))
            if dudoso:
                jerga.append(f"{ver} " + ", ".join(f"«{x}»" for x in dict.fromkeys(dudoso)))
    informe("DF (control del documento): «Qué cambia» de decisiones.md sin fuentes, marcas de estado ni términos de Appian",
            errs)
    informe("DF (control del documento): «Qué cambia» sin D-nn, «punto N», el informe ni muletillas (lo lee el cliente)",
            jerga, grave=False)


def comprobar_preguntas_prototipo(m):
    """Las preguntas nuevas del prototipo (Q-nn de «Preguntas abiertas» en prototipo/*trazabilidad*.md) pasan a una PC de
    §11 que las cita («<!-- ❓ prototipo Q-03 -->»). Aviso, que se apaga cuando la PC existe. Sin trazabilidad, nada."""
    trazas = sorted((m.raiz / "prototipo").glob("*trazabilidad*.md"))
    if not trazas:
        return
    rx = re.compile(r"(?<![\w-])Q-\d+(?!\d)")
    qs = set()
    for f in trazas:
        sec = re.search(r"^## Preguntas abiertas[^\n]*\n(.*?)(?=^## |\Z)", f.read_text(encoding="utf-8"), re.M | re.S)
        qs |= set(rx.findall(sec.group(1))) if sec else set()
    citadas = {x for p in m.por_tipo("PC") for x in rx.findall(m.texto(p.id))}
    informe("preguntas nuevas del prototipo (Q-nn) con su PC en funcional §11 («<!-- ❓ prototipo Q-03 -->»)",
            sorted(qs - citadas, key=lambda x: int(x[2:])), grave=False)


def comprobar_redaccion(m):
    lista = rd.muletillas()
    for d in ("F", "T"):
        if d not in m.docs:
            continue
        mul, largas, vagas = [], [], []
        vistas = collections.defaultdict(list)
        for i, l in lineas_prosa(m, d):
            nl = mo.normaliza(l)
            for x in lista:
                if re.search(rf"(?<!\w){re.escape(x)}(?!\w)", nl):
                    mul.append(f"l.{i + 1} «{x}»")
            celdas = mo.celdas(l) if l.startswith("|") else [l]
            for c in celdas:
                for f in rd.frases(c):
                    pal = re.findall(r"\w+", f)
                    if len(pal) > rd.MAX_PALABRAS:
                        largas.append(f"l.{i + 1} ({len(pal)} palabras)")
                    if d == "F":
                        nf = mo.normaliza(f)
                        propias = re.findall(r"\w+", mo.RX_ID.sub(" ", nf).replace("pan-", " "))
                        if len([w for w in propias if not w.isdigit()]) >= 10:  # una lista de IDs no es una frase
                            vistas[" ".join(re.findall(r"\w+", nf))].append(i + 1)
                        if not re.search(r"\d", f) and not l.startswith("|"):
                            for v in VAGAS:
                                if re.search(rf"(?<!\w){re.escape(mo.normaliza(v))}(?!\w)", nf):
                                    vagas.append(f"l.{i + 1} «{v}»")
        n = mo.DOCS[d]
        informe(f"{n}: sin muletillas (references/redaccion.md)", mul, grave=False)
        informe(f"{n}: frases de {rd.MAX_PALABRAS} palabras o menos", largas, grave=False)
        if d == "F":
            informe(f"{n}: palabras vagas con su cifra", vagas, grave=False)
            rep = [f"l.{', '.join(map(str, v[:3]))} «{k[:50]}…»" for k, v in vistas.items() if len(v) > 1]
            informe(f"{n}: ninguna frase escrita dos veces", rep, grave=False)


# ------------------------------------------------------------------ funcional ↔ técnico
def datos_df(m):
    """{(entidad, dato normalizado): «entidad · dato»} de las tablas «| Dato | …» de funcional §6."""
    return {k: f"{e} · {d}" for k, (e, d, _) in un.filas_6(m).items()}


def datos_de_las_unidades(m, ctx, al):
    """Los datos de funcional §6 que tocan las unidades en curso: los nuevos o distintos frente a la copia de la versión
    anterior a la primera de ellas (versiones/). (datos, grave): sin copia, todos y solo como aviso; sin unidades, todos."""
    df = datos_df(m)
    if al is None:
        return df, True
    vs = [v for u in ctx.unidades if u.estado in un.EN_CURSO for v in [ctx.version_base(u.id)] if v]
    if not vs:
        return {}, True
    cambiados = ctx.datos_cambiados(min(vs))
    if cambiados is None:
        return df, False
    return {k: v for k, v in df.items() if k in cambiados}, True


def estado_tecnico(m):
    """Compatibilidad: el estado del técnico se interpreta una sola vez en el modelo."""
    return mo.estado_tecnico(m)


def comprobar_tecnico(m, ctx):
    """Funcional ↔ técnico. Con analisis/cambios.md, lo que tiene que estar en el técnico es lo de las unidades en curso
    (alcance): sus piezas y los datos de §6 que han cambiado; lo demás ya está construido (o en as-is/)."""
    empezado, completo = estado_tecnico(m)
    if not empezado:
        print("· técnico: sin empezar (sin decisiones ni modelo de datos); se comprueba cuando lo esté")
        return
    T = m.docs["T"]
    al = alcance(ctx)
    dentro = (lambda x: True) if al is None else (lambda x: x in al)
    print(f"  técnico {'completo: lo que falta es error' if completo else 'en curso: lo que falta es aviso'}"
          + ("" if al is None else "; solo lo de las unidades en curso (analisis/cambios.md)"))
    # datos ↔ campos
    df = datos_df(m)
    nombres_df = {k[1] for k in df}
    df_unidades, grave_datos = datos_de_las_unidades(m, ctx, al)
    usados, sin_uso, sin_dato = set(), [], []
    for ini, cab, filas in m.tablas("T", "3"):
        ncab = [mo.normaliza(c) for c in cab]
        if "campo" not in ncab or "uso" not in ncab:
            continue
        iu = ncab.index("uso")
        for f in filas:
            uso = f[iu] if iu < len(f) else ""
            nu = mo.normaliza(uso)
            if nu.startswith("funcional"):
                for x in nombres(uso.split(":", 1)[1] if ":" in uso else "", nombres_df):
                    usados.add(mo.normaliza(x))
                    if mo.normaliza(x) not in nombres_df:
                        sin_dato.append(f"{f[0]} → «{x}»")
            elif not nu.startswith("tecnico"):
                sin_uso.append(f[0])
    informe("técnico §3: cada campo con «Uso: Funcional: <dato del DF>» o «Técnico: para qué»", sin_uso)
    informe("técnico §3: los campos funcionales remiten a un dato de funcional §6", sin_dato)
    informe("funcional §6: cada dato tiene su campo en técnico §3" + ("" if al is None else " (los que cambian las unidades)"),
            sorted(v for k, v in df_unidades.items() if k[1] not in usados), grave=completo and grave_datos)

    def falta_en(seccion, ids):
        rango = T.seccion(seccion)
        texto = "\n".join(T.lineas[rango[0]:rango[1]]) if rango else ""
        citados = mo.ids_en(texto)
        return sorted((x for x in ids if x not in citados and dentro(x)), key=clave_pid)
    informe("técnico §7: cada pantalla", falta_en("7", [p.id for p in m.vigentes("PAN")]), grave=completo)
    en_app = [p.id for p in m.vigentes("ACT")
              if "fuera de la aplicacion" not in mo.normaliza(m.campos(p.id).get("pantalla", ""))]
    informe("técnico §8: cada paso que ocurre en la aplicación", falta_en("8", en_app), grave=completo)
    informe("técnico §9: cada aviso", falta_en("9", [p.id for p in m.vigentes("AV")]), grave=completo)
    informe("técnico §10: cada relación con otro sistema", falta_en("10", [p.id for p in m.vigentes("INT")]),
            grave=completo)
    citadas_t = mo.ids_en(mo.sin_comentarios("\n".join(T.lineas)))
    informe("técnico: cada regla común aplicada en algún apartado",
            sorted((p.id for p in m.vigentes("RB") if p.id not in citadas_t and dentro(p.id)), key=clave_pid),
            grave=completo)
    informe("técnico §14: cada criterio de aceptación" + ("" if al is None else " (de las historias que tocan las unidades)"),
            falta_en("14", [p.id for p in m.por_tipo("CA") if not anulada(m, p.id)]), grave=completo)
    informe("técnico §14: cada escenario", falta_en("14", [p.id for p in m.vigentes("ESC")]), grave=False)
    sin_metodo = []
    for ini, cab, filas in m.tablas("T", "14"):
        cols = [mo.normaliza(c) for c in cab]
        if not cols or not cols[0].startswith("criterio"):
            continue
        k = cols.index("con que") if "con que" in cols else None
        for f in filas:
            if f and any(dentro(m.raiz_de(cid)) for cid in mo.ids_en(f[0])) and (k is None or len(f) <= k or un.vacio(f[k])):
                sin_metodo.append(f[0])
    informe("técnico §14: cada criterio con «Con qué» se prueba", sin_metodo, grave=False)
    r4 = T.seccion("4")
    t4 = mo.normaliza("\n".join(T.lineas[r4[0]:r4[1]])) if r4 else ""
    suyos = None if al is None else {mo.normaliza(x) for h in m.vigentes("HU") if h.id in al
                                     for x in nombres(m.campos(h.id).get("perfil", ""))}
    informe("técnico §4: cada perfil con su grupo", [x for x in perfiles(m) if mo.normaliza(x) not in t4
                                                     and (suyos is None or mo.normaliza(x) in suyos)], grave=completo)
    vacios = []
    for clave, titulo, ini, fin in T.secciones:
        if clave.isdigit() and int(clave) <= 14 and not any(l.strip() for l in T.lineas[ini + 1:fin]):
            vacios.append(f"§{clave}")
    informe("técnico: apartados con contenido («No aplica: …» si no aplica)", vacios, grave=completo)
    # decisiones técnicas
    sin_porque, sin_verif, sin_verificado = [], [], []
    for p in m.vigentes("DT"):
        c = m.campos(p.id)
        # un motivo del proyecto basta dicho; si afirma algo de Appian o del Dev MCP, la cita (BP o URL, aquí o en
        # «Verificado») la pide la plantilla y la mira la revisión: qué es una afirmación sobre la plataforma no lo
        # decide una lista de palabras
        if not c.get("por que", "").strip(" —-"):
            sin_porque.append(p.id)
        dep = c.get("depende de", "").strip(" —-")
        if dep and not c.get("verificar", "").strip(" —-"):
            sin_verif.append(p.id)
        if not c.get("verificado", "").strip():
            sin_verificado.append(p.id)
    informe("decisiones técnicas con «Por qué»", sin_porque)
    informe("decisiones que dependen de versión, tier u otra cosa, con «Verificar»", sin_verif, grave=False)
    informe("decisiones técnicas con «Verificado» (fuente o «pendiente»)", sin_verificado)
    entorno = [f for _, cab, filas in m.tablas("T", "0") for f in filas]
    version_appian = [f for f in entorno if f and "version de appian" in mo.normaliza(f[0])]
    informe("técnico §0: versión de Appian", [] if version_appian and version_appian[0][1].strip(" —-") else ["falta"],
            grave=False)


TIPOS_QUE_CAMBIAN = ("nuevo", "completa", "cambia", "anula", "responde", "alcance+", "alcance−", "alcance-")


def comprobar_unidades(m, ctx):
    """Avisos de las unidades en curso (references/cambios.md), que se apagan solos cuando lo que piden está hecho o hay
    una decisión registrada. Los bloqueos de las unidades van en proyecto.py cambio, no aquí."""
    if not ctx.hay:
        return
    curso = [u for u in ctx.unidades if u.estado in un.EN_CURSO]
    informe("unidades en curso: técnico §13 con tabla de construcción (convierte la lista antes de generar issues)",
            [u.id for u in curso if not u.urgente and not ctx.filas], grave=False)
    informe("técnico §13: la tabla no está partida (una línea en blanco o texto corta sus filas)",
            [f"l.{n}" for n in ctx.partida_13])
    supuestos_cerrados = []
    for _, cab, filas in m.tablas("T", "13"):
        if [mo.normaliza(x) for x in cab] == ["pregunta", "se construye con", "donde cambia"]:
            for f in filas:
                for pid in mo.ids_en(f[0]) if f else []:
                    if pid.startswith("PC-") and (pid not in m.piezas or m.piezas[pid].anulada):
                        supuestos_cerrados.append(pid)
    informe("supuestos para construir: revisar la fila de una pregunta ya respondida", supuestos_cerrados, grave=False)
    sin_reflejo, sin_punto = [], []
    for u in curso:
        filas = ctx.filas_de(u.id)
        for n, t, p in ctx.puntos_de(u.id):
            if p is None or not mo.normaliza(mo.estado_informe(t)).startswith("aplicado"):
                continue
            dec = p.get("decision", "")
            if (mo.normaliza(p.get("tipo", "")).strip(" *`") not in TIPOS_QUE_CAMBIAN or not re.search(r"✔|⚠", dec)
                    or re.search(r"sin cambio tecnico\s*:", mo.normaliza(" ".join(p.values())))):
                continue
            fuentes = set(re.findall(r"FU-\d+", n))
            if not filas and not any(f in m.texto(d.id) for d in m.vigentes("DT") for f in fuentes):
                sin_reflejo.append(f"{u.id}: {n} punto {p.get('#', '?')}")
        dt = ctx.dt_construido(u.id)
        campos = m.campos(dt.id) if dt else {}
        for punto, objs in ctx.puntos_construido(u.id).items():
            if un.vacio(campos.get(mo.normaliza(punto))):
                sin_punto.append(f"{u.id}: «{punto}» ({', '.join(dict.fromkeys(objs))})")
    informe("unidades: cada punto aplicado se refleja en el técnico (filas de §13 de su unidad o una DT que cita su "
            "fuente) o dice «Sin cambio técnico: <motivo>»", sin_reflejo, grave=False)
    informe("unidades: la DT «Cambio sobre lo construido: <unidad>» con los puntos que piden los objetos construidos que "
            "cambia", sin_punto, grave=False)
    r14 = m.docs["T"].seccion("14") if "T" in m.docs else None
    t14 = "\n".join(m.docs["T"].lineas[r14[0]:r14[1]]) if r14 else ""
    informe("urgentes: cada defecto con la prueba que lo reproduce en técnico §14 (su URG-nn en la fila)",
            [u.id for u in ctx.unidades if u.urgente and u.estado != un.DESCARTADA and u.id not in t14
             and mo.normaliza((ctx.ficha_urg(u.id) or {}).get("tipo", "")).startswith("defecto")], grave=False)


def comprobar_para(m, ctx):
    """Técnico §13, columna «Para»: el requisito (HU, PAN o ACT) de cada objeto que se construye o cambia, o «Base» para
    lo común; de ella sale una issue por requisito (indice.py issues). Aviso. En un técnico cuya tabla aún no tiene la
    columna, uno solo: toda la unidad iría en una issue. No mira lo que ya está construido ni lo que «Existe»."""
    hechas = {u.id for u in ctx.unidades if u.estado in un.CONSTRUIDAS + (un.DESCARTADA,)}
    filas = [f for f in ctx.filas if f["situacion"] in un.CAMBIAN and f["unidad"] not in hechas]
    if not filas:
        return
    nombre = ("técnico §13: cada objeto dice «Para» qué requisito es (HU, PAN o ACT) o «Base»: de ahí sale una issue por "
              "requisito")
    objetos = {}      # una unidad de un solo objeto da una sola issue: no hay nada que repartir
    for f in filas:
        objetos.setdefault(f["unidad"], set()).update(un.objeto(o) for o in f["objetos"])
    filas = [f for f in filas if len(objetos[f["unidad"]]) > 1]
    if not filas:
        return
    if not ctx.con_para:
        informe(nombre, ["la tabla no tiene la columna «Para»: todo lo de un cambio saldría en una sola issue"],
                grave=False)
        return
    sin = []
    for f in filas:
        cita = {x for x in mo.ids_en(f["para"]) if x in m.piezas}
        if not cita and not re.search(r"(?<!\w)base(?!\w)", mo.normaliza(f["para"])):
            sin += f["objetos"]
    informe(nombre, sin, grave=False)


def comprobar_versiones(m):
    vf, vt = m.version("F"), m.version("T")
    # las del DF del cliente («DF cliente 1.2») llevan su propia versión
    filas = [f for _, cab, fs in m.tablas("D", "versiones") for f in fs if f and not f[0].strip().startswith("DF cliente")]
    ultima = None
    if filas:
        mm = re.match(r"v?(\d+)\.(\d+)", filas[-1][0])
        ultima = (int(mm.group(1)), int(mm.group(2))) if mm else None
    malas = []
    if not vf:
        malas.append("funcional sin «Versión: x.y»")
    if vt and vt != vf and (m.vigentes("DT") or any("campo" in [mo.normaliza(c) for c in cab] for _, cab, _ in m.tablas("T", "3"))):
        malas.append(f"técnico {vt[0]}.{vt[1]} ≠ funcional")
    if "D" in m.docs and ultima != vf:
        malas.append(f"última fila de Versiones {ultima} ≠ funcional {vf}")
    informe("misma versión en funcional, técnico y la última fila de Versiones", malas)


# ------------------------------------------------------------------ aplicación existente (as-is/)
# IDs de ingeniería inversa y de refactorización: se citan dentro de su fuente («[FU-01 H-SEG-01]», D1), así que
# modelo.ids_en no los cuenta; se buscan aquí en el texto tal cual, también en los comentarios.
RX_HALLAZGO = re.compile(r"\bH-[A-Z]{2,4}-\d{2,3}\b")
RX_NV = re.compile(r"\bNV-[A-Z]{2,4}-\d{2,3}\b")
RX_REF = re.compile(r"\bREF-\d{2,3}\b")
RX_DEC = re.compile(r"\bDEC-\d{2,3}\b")
RX_CITA_AS_IS = re.compile(r"\b(FU-\d+)\s+(?:H|NV)-[A-Z]{2,4}-\d{2,3}\b")   # «[FU-01 H-SEG-01]», «[FU-01 NV-PRO-01]»
SITUACIONES = ("nuevo", "modifica", "existe", "sustituye")
objetos_celda = un.objetos_celda


# ------------------------------------------------------------------ DF del cliente
RX_PANTALLA = re.compile(r'pantalla\s+["“«]([^"”»\n]+)["”»]', re.I)
RX_REGLA = re.compile(r'regla común\s+["“«]([^"”»\n]+)["”»]', re.I)
RX_INTERNOS = re.compile(r"\b(?:FU|PC|PT|HU|PAN|Q|D)-\d+\b")


def comprobar_df_cliente(ruta):
    """El DF del cliente (references/df-cliente-plantilla.md), lo que se puede comprobar sin entenderlo: lo que cita por
    su nombre existe (pantallas, reglas comunes, actividades, correos), no enseña IDs internos (las fuentes y los
    pendientes van en sus ficheros aparte) y cada página y sección de la matriz lleva su «Ver …»."""
    import df_cliente_docx as dfc   # aquí: solo para el DF del cliente
    crudo = ruta.read_text(encoding="utf-8")
    texto = re.sub(r"<!--.*?-->", lambda x: "\n" * x.group(0).count("\n"), crudo, flags=re.S)
    L = texto.splitlines()
    rotulos = [(i, l[6:].strip()) for i, l in enumerate(L) if l.startswith("##### ")]
    pantallas = {mo.normaliza(t) for _, t in rotulos}
    reglas = {mo.normaliza(m.group(1)) for _, t in rotulos if (m := re.match(r"Regla común \d+\s*·\s*(.+)", t))}
    acts = set(re.findall(r"^#### (ACT-\d+)", texto, re.M))
    nots = set(re.findall(r"^\|\s*(NOT-\d+)\s*\|", texto, re.M))
    citas = lambda rx: [(i, m.group(1)) for i, l in enumerate(L) for m in rx.finditer(l)]
    informe('DF del cliente: pantallas citadas que existen («pantalla "X"» → «##### X»)',
            [f'"{x}" (l.{i + 1})' for i, x in citas(RX_PANTALLA) if mo.normaliza(x) not in pantallas])
    informe('DF del cliente: reglas comunes citadas por su nombre y que existen («regla común "X"»)',
            [f'"{x}" (l.{i + 1})' for i, x in citas(RX_REGLA) if mo.normaliza(x) not in reglas]
            + [f"«{m.group(0)}» (l.{i + 1}): por su nombre, no por su número" for i, l in enumerate(L)
               if not l.startswith("#") for m in re.finditer(r"regla común \d+\b", l, re.I)])
    informe("DF del cliente: actividades citadas que existen (ACT-nn → «#### ACT-nn …»)",
            sorted({f"{x} (l.{i + 1})" for i, l in enumerate(L) for x in re.findall(r"\bACT-\d+\b", l)
                    if x not in acts}), grave=False)
    citados = {x for i, l in enumerate(L) if not re.match(r"^\|\s*NOT-\d+\s*\|", l) for x in re.findall(r"\bNOT-\d+\b", l)}
    informe("DF del cliente: correos citados que existen (NOT-nn → su fila en 2.4.2)",
            sorted(citados - nots, key=clave_pid), grave=False)
    informe("DF del cliente: correos de 2.4.2 que no cita ninguna actividad ni regla", sorted(nots - citados, key=clave_pid),
            grave=False)
    informe("DF del cliente: sin IDs internos a la vista (FU, PC, D…: van en df-cliente-fuentes.md y -pendientes.md)",
            [f"{x} (l.{i + 1})" for i, l in enumerate(L) for x in RX_INTERNOS.findall(l)])
    ini = next((i for i, l in enumerate(L) if re.match(r"^#+\s*Matriz de permisos", l)), None)
    filas = []
    if ini is not None:
        for l in L[ini + 1:]:
            if l.startswith("#"):
                break
            if l.startswith("|") and not re.match(r"^\|[\s:|-]+\|?\s*$", l):
                filas.append([c.strip() for c in l.strip().strip("|").split("|")])
    informe("DF del cliente: cada página y sección de la matriz con su «Ver …» (un modal, no)",
            [f"«{g}»" for g in dfc.faltan_ver(filas[1:], dfc.modales(texto))] if filas else [], grave=False)


def lee_json(ruta):
    return json.loads(ruta.read_text(encoding="utf-8")) if ruta.exists() else None


def ids_de_la_propuesta(texto):
    """(REF, DEC) de refactorizacion/propuesta.md: las fichas «**REF-nn — …**» de su Diagnóstico y la primera columna
    de la tabla de sus Pendientes."""
    texto = mo.sin_comentarios(texto)
    apartado = lambda t: next((x.group(1) for x in [re.search(rf"^## {t}\s*$(.*?)(?=^## |\Z)", texto, re.M | re.S)]
                               if x), "")
    refs = set(re.findall(r"^\s*(?:#{3,4}\s+)?\**\s*(REF-\d{2,3})\s*[—–-]", apartado(r"2\. Diagn[oó]stico"), re.M))
    decs = set(re.findall(r"^\|\s*(DEC-\d{2,3})\s*\|", apartado(r"6\. Pendientes"), re.M))
    return refs, decs


def citas(m, rx):
    """{ID: [«funcional l.12», …]}: dónde se cita cada ID que casa con rx, también dentro de los comentarios."""
    out = collections.defaultdict(list)
    for d, D in m.docs.items():
        for i, l in enumerate(D.lineas):
            if i in D.ajenas:
                continue
            for x in rx.findall(l):
                out[x].append(f"{mo.NOMBRE_DOC[d]} l.{i + 1}")
    return out


def comprobar_as_is(m, ctx):
    """Con <p>/as-is/datos/inventario.json (o, sin él, con analisis/cambios.md: solo la Situación de §13 frente a lo que
    han construido las unidades). Lo que depende de sin-verificar.json o de fueraDeLaAplicacion (un as-is/ anterior a
    ellos) no se comprueba. El «Origen» de cada historia ya no se escribe: lo deriva indice.py cambios (si está, vale)."""
    datos = m.raiz / "as-is" / "datos"
    inv = lee_json(datos / "inventario.json")
    if inv is None:
        if ctx.hay and ctx.filas:   # una aplicación nueva con unidades: §13 frente a lo que han construido
            comprobar_situacion(m, ctx, set(), None)
        return
    inventario = {o["nombre"] for o in inv.get("objetos", [])} | {inv.get("aplicacion", {}).get("nombre", "")}
    dep = lee_json(datos / "dependencias.json") or {}
    fuera = {o["nombre"] for o in dep["fueraDeLaAplicacion"]} if "fueraDeLaAplicacion" in dep else None
    hallazgos = {h["id"]: h for h in (lee_json(datos / "hallazgos.json") or {}).get("hallazgos", [])}
    sv = lee_json(datos / "sin-verificar.json")
    nvs = {n["id"]: n for n in sv.get("sinVerificar", [])} if sv is not None else None
    faltan = [x for x, v in (("los objetos de fuera de la aplicación", fuera), ("sin-verificar.json", nvs)) if v is None]
    if faltan:
        print(f"· as-is/datos/ sin {' ni '.join(faltan)}, de una ingeniería inversa anterior: lo que depende de ello "
              "no se comprueba")

    a_la_vista = [f"l.{i + 1} {x}" for i, l in lineas_prosa(m, "F")
                  for rx in (RX_HALLAZGO, RX_NV, RX_REF) for x in rx.findall(l)]
    informe("DF: hallazgos, NV y REF solo en la trazabilidad (dentro del comentario)", a_la_vista)
    informe("as-is: los hallazgos citados están en hallazgos.json",
            sorted(f"{x} ({', '.join(v[:3])})" for x, v in citas(m, RX_HALLAZGO).items() if x not in hallazgos))
    if nvs is not None:
        informe("as-is: los NV citados están en sin-verificar.json",
                sorted(f"{x} ({', '.join(v[:3])})" for x, v in citas(m, RX_NV).items() if x not in nvs))
    propuesta = m.raiz / "refactorizacion" / "propuesta.md"
    if propuesta.exists():
        refs, decs = ids_de_la_propuesta(propuesta.read_text(encoding="utf-8"))
        informe("propuesta: las REF citadas están en su Diagnóstico",
                sorted(f"{x} ({', '.join(v[:3])})" for x, v in citas(m, RX_REF).items() if x not in refs))
        informe("propuesta: las DEC citadas están en sus Pendientes",
                sorted(f"{x} ({', '.join(v[:3])})" for x, v in citas(m, RX_DEC).items() if x not in decs))

    empezado, completo = estado_tecnico(m)
    tabla = next(((cab, filas) for _, cab, filas in m.tablas("T", "13")
                  if "situacion" in [mo.normaliza(c) for c in cab]), None)
    if not empezado and not (tabla and tabla[1]):   # §13 con filas se comprueba siempre
        return
    if empezado:
        informe("técnico §13: tabla Paso · Objeto · Tipo · Situación · Sustituye a", [] if tabla else ["falta"],
                grave=completo)
    usados = comprobar_situacion(m, ctx, inventario, fuera)
    # Parte mal hecha: construir encima de un objeto con un hallazgo grave o con algo sin verificar, salvo que una PT o
    # una PC ya lo cite («[FU-nn H-…]», «[FU-nn NV-…]»): entonces ya está recogido
    en_pendientes = {x for p in m.por_tipo("PT") + m.por_tipo("PC") for rx in (RX_HALLAZGO, RX_NV)
                     for x in rx.findall(m.texto(p.id))}
    graves, sin_verificar = [], []
    for o in dict.fromkeys(usados):     # en el orden de §13, una vez cada objeto
        for h in sorted(hallazgos.values(), key=lambda h: h["id"]):
            if (mo.normaliza(h.get("severidad", "")) == "alta" and o in h.get("objetos", [])
                    and h["id"] not in en_pendientes):
                graves.append(f"{o} tiene {h['id']} (Alta): ¿pasa antes por refactorización?")
        for n in sorted((nvs or {}).values(), key=lambda n: n["id"]):
            if (mo.normaliza(n.get("estado", "")) in ("abierto", "parcial") and o in n.get("objetos", [])
                    and n["id"] not in en_pendientes):
                negocio = mo.normaliza(n.get("queHaceFalta", "")).startswith("negocio")
                sin_verificar.append(f"{o} tiene {n['id']} sin verificar: ¿{'PC' if negocio else 'PT'}?")
    informe("técnico §13: lo que se modifica o se usa con un hallazgo Alta que no cita ninguna PT ni PC", graves,
            grave=False)
    informe("técnico §13: lo que se modifica o se usa con algo sin verificar que no cita ninguna PT ni PC",
            sin_verificar, grave=False)

    if propuesta.exists() and empezado:
        sol = re.search(r"^## 3\. Soluci[oó]n\s*$(.*?)(?=^## |\Z)", propuesta.read_text(encoding="utf-8"), re.M | re.S)
        refs = sorted(set(RX_REF.findall(mo.sin_comentarios(sol.group(1))))) if sol else []
        en_dt = {x for p in m.vigentes("DT") for x in RX_REF.findall(m.texto(p.id))}
        informe("propuesta: cada REF de su Solución con una DT que la cite («[FU-nn REF-nn]» en «Necesidad»; si el "
                "cliente la rechaza, con «Decisión: No se hace: …»)", [r for r in refs if r not in en_dt], grave=completo)
        migracion = any(cab and mo.normaliza(cab[0]).startswith("origen en la app") for _, cab, _ in m.tablas("T", "3"))
        informe("técnico §3: tabla «Carga inicial y migración» (hay propuesta de refactorización)",
                [] if migracion else ["falta"], grave=completo)


def comprobar_situacion(m, ctx, inventario, fuera):
    """La Situación de cada objeto de técnico §13 frente a lo que ya existe: el inventario de as-is/ y, con
    analisis/cambios.md, también lo que han construido las unidades (la línea base); entonces solo se miran las filas de
    las unidades sin construir (las demás ya son la línea base). Devuelve los objetos que se modifican o se usan."""
    tabla = next(((cab, filas) for _, cab, filas in m.tablas("T", "13")
                  if "situacion" in [mo.normaliza(c) for c in cab]), None)
    malas, de_fuera, sin_inventario, usados = [], [], [], []
    hechas = {u.id for u in ctx.unidades if u.estado in un.CONSTRUIDAS + (un.DESCARTADA,)}
    base = set(inventario) | (ctx.linea_base() if ctx.hay else set())
    donde = "lo construido (as-is/ y las unidades Construidas)" if ctx.hay else "as-is/ (inventario y objetos de fuera)"
    sin_id = ctx.sin_id
    if tabla:
        cab = [mo.normaliza(c) for c in tabla[0]]
        celda = lambda f, k: f[cab.index(k)] if k in cab and cab.index(k) < len(f) else ""
        sin_construir = [f for f in tabla[1]
                         if not (ctx.hay and (un.RX_UNIDAD.findall(celda(f, "cambio")) or [sin_id])[0] in hechas)]
        # lo que crea una unidad sin construir: una fila de una parte suya («X — acción «…»») no lo da por inexistente
        se_crean = {o for f in sin_construir for o in objetos_celda(celda(f, "objeto")) if not un.parte(o)
                    and mo.normaliza(mo.sin_comentarios(celda(f, "situacion"))).strip() in ("nuevo", "sustituye")}
        for f in sin_construir:
            sit = mo.sin_comentarios(celda(f, "situacion")).strip()
            s = mo.normaliza(sit)
            objetos = objetos_celda(celda(f, "objeto"))
            nombre = ", ".join(objetos) or f"paso {celda(f, 'paso')}"
            if s not in SITUACIONES:
                malas.append(f"{nombre}: Situación «{sit}» (Nuevo, Modifica, Existe o Sustituye)")
                continue
            # una parte de un objeto es de ese objeto: nueva o no, lo modifica, y es él el que tiene que existir
            partes = [un.objeto(o) for o in objetos if un.parte(o)]
            objetos = [o for o in objetos if not un.parte(o)]
            if s in ("modifica", "existe"):
                usados += objetos
            usados += partes
            for o in partes:
                if o in base or o in se_crean:
                    continue
                if fuera is None:
                    sin_inventario.append(o)
                elif o not in fuera:
                    malas.append(f"{o}: se cambia una parte suya y no está en el inventario ni fuera de la aplicación")
                else:
                    de_fuera.append(f"{o} es de otra aplicación: ¿quién la cambia?")
            for o in objetos:   # «Nuevo» y «Sustituye» crean el objeto: no puede existir ya
                if s in ("nuevo", "sustituye") and o in base:
                    malas.append(f"{o}: «{sit}» y ya está en " + ("el inventario" if o in inventario else "lo construido"))
                elif s in ("nuevo", "sustituye") and fuera and o in fuera:
                    malas.append(f"{o}: «{sit}» y es de otra aplicación")
                elif s in ("modifica", "existe") and o not in base:
                    if fuera is None:   # con unidades y sin as-is/, «Existe» de otra aplicación no se podría apagar
                        sin_inventario += [o] if s == "modifica" or inventario or not ctx.hay else []
                    elif o not in fuera:
                        malas.append(f"{o}: «{sit}» y no está en el inventario ni fuera de la aplicación")
                    elif s == "modifica":
                        de_fuera.append(f"{o} es de otra aplicación: ¿quién la cambia?")
            if s == "sustituye":
                sust = objetos_celda(celda(f, "sustituye a"))
                if not sust or any(o not in base for o in sust):
                    malas.append(f"{nombre}: «Sustituye» sin un objeto del inventario en «Sustituye a» "
                                 f"({', '.join(sust) or '—'})")
    informe(f"técnico §13: la Situación de cada objeto cuadra con {donde}", malas)
    informe("técnico §13: objetos de otra aplicación que se modifican", de_fuera, grave=False)
    if fuera is None:
        informe("técnico §13: objetos que no están en el inventario (as-is/ no dice cuáles son de otra aplicación)"
                if inventario else "técnico §13: «Modifica» de objetos que ninguna unidad ha construido",
                sin_inventario, grave=False)
    return usados


def comprobar_citas_as_is(m, carpeta_fuentes):
    """Las citas «[FU-nn H-…]» y «[FU-nn NV-…]» son del as-is/ que catalogó FU-nn (leer_fuentes.py --una-fuente). Si se
    repite la ingeniería inversa, conserva los IDs reconocidos y retira los que ya no están; si cambia la huella, aviso. Sin
    as-is/, sin el índice de las fuentes o sin esas citas, nada."""
    asis = m.raiz / "as-is"
    indice = pathlib.Path(carpeta_fuentes or m.raiz / "fuentes") / "indice.json"
    if not asis.is_dir() or not indice.exists():
        return
    fuentes = {f["id"]: f for f in json.loads(indice.read_text(encoding="utf-8")).get("fuentes", [])}
    citadas = sorted({x for D in m.docs.values() for l in D.lineas for x in RX_CITA_AS_IS.findall(l)
                      if fuentes.get(x, {}).get("fichero") == "as-is/"})
    if not citadas:
        return
    huella = lf.huella(asis.resolve())
    ahora = next((f["id"] for f in fuentes.values() if f.get("hash") == huella), None)
    donde = f"ahora es {ahora}" if ahora else \
        "el de ahora no está catalogado: leer_fuentes.py --una-fuente <p>/as-is -o <p>/fuentes"
    informe("as-is: las citas a hallazgos y NV son del as-is/ de ahora",
            [f"las citas a {x} son de un as-is anterior ({donde}): revisa sus H- y NV- antes de dar nada por bueno"
             for x in citadas if fuentes[x].get("hash") != huella], grave=False)


# ------------------------------------------------------------------ fuentes
def textos_fuentes(carpeta):
    """(número FU, ruta) de los textos del catálogo vigente. Sin índice, admite los FU-*.md de proyectos antiguos.
    Un derivado conservado en disco con «salida» vacía o fuera del catálogo no es texto de una fuente activa."""
    carpeta = pathlib.Path(carpeta)
    indice = carpeta / "indice.json"
    if indice.is_file():
        try:
            catalogo = lee_json(indice)
        except json.JSONDecodeError as e:
            sys.exit(f"No puedo leer el catálogo de fuentes {indice}: JSON inválido ({e}).")
        if not isinstance(catalogo, dict) or not isinstance(catalogo.get("fuentes"), list):
            sys.exit(f"No puedo leer el catálogo de fuentes {indice}: falta la lista «fuentes».")
        return [(f["id"].split("-", 1)[1], carpeta / f["salida"])
                for f in catalogo["fuentes"]
                if f.get("salida") and (carpeta / f["salida"]).is_file()]
    return [(m.group(1), f) for f in sorted(carpeta.glob("FU-*.md"))
            if (m := re.match(r"FU-(\d+)", f.name)) and f.is_file()]


def comprobar_fuentes(m, carpeta, corregir):
    src, gente, sin_gente = {}, set(), []
    for num, f in textos_fuentes(carpeta):
        txt = f.read_text(encoding="utf-8")
        src[num] = sorted(set(re.findall(r"^\[(\d{2}:\d{2}:\d{2})\]", txt, re.M)))
        mm = re.search(r"^- Participantes: (.*)$", txt, re.M)
        if mm and "sin identificar" not in mm.group(1):
            gente |= {n.strip() for n in mm.group(1).split(";") if n.strip()}
        elif src[num]:
            sin_gente.append(f.name[:5])
    rx = re.compile(r"FU-(\d+) (\d\d:\d\d:\d\d)")
    malas = []
    for d, D in m.docs.items():
        texto = "\n".join(D.lineas)
        malas += [f"FU-{x} {y}" for x, y in rx.findall(texto) if src.get(x) and y not in src[x]]
        if corregir and malas:
            def arregla(mt):
                x, y = mt.group(1), mt.group(2)
                ts = src.get(x)
                if not ts or y in ts:
                    return mt.group(0)
                return f"FU-{x} {ts[max(bisect.bisect_right(ts, y) - 1, 0)]}"
            mo.escribe(m.ruta(d), rx.sub(arregla, texto))
    if corregir and malas:
        print(f"· {len(set(malas))} citas llevadas a la intervención anterior: {sorted(set(malas))[:10]}")
    else:
        informe("citas con el minuto de una intervención real", sorted(set(malas)))
    # nombres de personas: el completo es error; el nombre de pila suelto, aviso (puede ser otra cosa)
    todo = "\n".join("\n".join(D.lineas) for D in m.docs.values())
    completos = sorted(n for n in gente if re.search(rf"(?<!\w){re.escape(n)}(?!\w)", todo))
    pila = sorted({n.split()[0] for n in gente if len(n.split()) > 1 and n not in completos
                   and len(n.split()[0]) > 2 and re.search(rf"(?<!\w){re.escape(n.split()[0])}(?!\w)", todo)})
    informe("sin nombres de participantes", completos)
    informe("sin nombres de pila de participantes (revisa si es una persona)", pila, grave=False)
    if sin_gente:
        print(f"· {', '.join(sorted(sin_gente))}: transcripción sin participantes identificados; revisa a mano que no salgan nombres")
    # cada tramo de 10 minutos con conversación tiene alguna cita en el análisis o en la nota de la fuente
    notas = m.raiz / "notas"
    citas = collections.defaultdict(set)
    seg = lambda h: sum(int(x) * f for x, f in zip(h.split(":"), (3600, 60, 1))) // 600
    textos = [todo] + [f.read_text(encoding="utf-8") for f in notas.glob("FU-*.md")] if notas.is_dir() else [todo]
    for tx in textos:
        for x, y in rx.findall(tx):
            citas[x].add(seg(y))
    huecos = []
    catalogo = lee_json(pathlib.Path(carpeta) / "indice.json") or {}
    fuentes = {f.get("id"): f for f in catalogo.get("fuentes", [])}
    duplicadas = {f["id"].split("-", 1)[1] for f in fuentes.values()
                  if f.get("duplicada_de") in fuentes and f.get("duplicada_de") != f.get("id")
                  and str(f.get("motivo_duplicada", "")).strip()}
    for num, marcas in src.items():
        if num in duplicadas:
            continue
        habla = collections.Counter(seg(h) for h in marcas)
        huecos += [f"FU-{num} {s * 10:02d}–{s * 10 + 10:02d} min" for s, n in sorted(habla.items())
                   if n >= 5 and s not in citas[num]]
    informe("cada tramo de 10 minutos de cada reunión tiene alguna cita (en el análisis o en su nota)", huecos,
            grave=False)


# ------------------------------------------------------------------ versión anterior e impacto
def normaliza_pieza(t):
    t = re.sub(r"(?m)^.*!\[[^\]]*\]\([^)]+\.png\).*$", "", t)  # las capturas no son un cambio funcional
    return re.sub(r"\s+", " ", t).strip()


def primera_entrega(antes, ahora):
    """La subida de una 0.x a la 1.0: la primera entrega, que sube la versión aunque el análisis no cambie."""
    return bool(antes) and ahora == (1, 0) and antes < (1, 0)


def contenido(P):
    """El funcional y el técnico sin la línea de la versión ni las capturas: si no cambian, no hay versión nueva."""
    return {d: normaliza_pieza("\n".join(l for l in P.docs[d].lineas if not re.search(r"Versi[oó]n:\s*v?\d+\.\d+", l)))
            for d in ("F", "T") if d in P.docs}


def comprobar_anterior(m, ruta_ant):
    ant = mo.Proyecto(ruta_ant)
    if not ant.docs:
        informe("la versión anterior existe", [str(ruta_ant)])
        return [], [], [], ant
    va, vn = ant.version("F"), m.version("F")
    print(f"  versión anterior {va[0]}.{va[1]} → nueva {vn[0]}.{vn[1]}" if va and vn else "  versión: ¿?")
    informe("ningún ID ha desaparecido (lo que ya no vale se tacha)",
            sorted((i for i in ant.piezas if i not in m.piezas), key=clave_pid))
    nuevas = sorted((i for i in m.piezas if i not in ant.piezas), key=clave_pid)
    comunes = [i for i in m.piezas if i in ant.piezas]
    modif = sorted((i for i in comunes if normaliza_pieza(m.texto(i)) != normaliza_pieza(ant.texto(i))), key=clave_pid)
    anul = sorted((i for i in comunes if m.piezas[i].anulada and not ant.piezas[i].anulada), key=clave_pid)
    estado = [f"{i} {ant.piezas[i].estado or '—'}→{m.piezas[i].estado or '—'}" for i in comunes
              if m.piezas[i].estado != ant.piezas[i].estado and i not in anul]
    # Modificar, no rehacer: la versión sube solo si cambia el funcional o el técnico (piezas, citas, estados o texto
    # sin ID). Sin cambios y subida es aviso (subir de más no pierde trabajo), salvo la subida a la 1.0 (primera entrega)
    v = lambda x: f"{x[0]}.{x[1]}" if x else "¿?"
    if nuevas or modif or anul or estado or contenido(m) != contenido(ant):
        informe("la versión sube", [] if (va and vn and vn > va) else [f"{v(va)} → {v(vn)}"])
    else:
        informe("sin cambios en el análisis, la versión no sube (salvo a la 1.0, la primera entrega)",
                [] if va == vn or primera_entrega(va, vn) else [f"{v(va)} → {v(vn)}"], grave=False)
    informe("nuevas", nuevas, grave=False)
    informe("modificadas", modif, grave=False)
    informe("anuladas o respondidas en esta versión", anul, grave=False)
    informe("cambios de estado", estado, grave=False)
    return nuevas, modif, anul, ant


SECUENCIA = 6   # palabras seguidas que, si una pieza cambiada ya no las dice, no deberían seguir en otra


def _palabras(linea):
    """Las palabras visibles de una línea, sin código ni URL: (normalizada, tal cual). De un enlace queda su texto; su
    destino y las URL sueltas se repiten en muchas piezas y no son texto que se quede viejo."""
    texto = re.sub(r"https?://\S+", " ", re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", visible(linea)))
    return [(mo.normaliza(w), w) for w in re.findall(r"\w+", texto)]


def _tramos(linea):
    """Las palabras de una línea en tramos que no se cruzan: la línea entera o, en un criterio con dado, cuando y
    entonces, cada paso por separado. Lo que dice cada paso puede quedarse viejo; el arranque que comparten los
    criterios («Dada una solicitud en revisión, cuando el técnico…»), no."""
    cr = mo.RX_CRITERIO.match(linea)
    pasos = mo.pasos_gherkin(linea[cr.end():]) if cr else None
    return [_palabras(t) for _, t in pasos] if pasos else [_palabras(linea)]


def _secuencias(lineas):
    out = set()
    for l in lineas:
        for pal in _tramos(l):
            ws = [w for w, _ in pal]
            out |= {tuple(ws[k:k + SECUENCIA]) for k in range(len(ws) - SECUENCIA + 1)}
    return out


def _frase_vieja(pal, quitadas):
    """La frase de un tramo que aún dice lo quitado (las secuencias quitadas seguidas desde la primera), o None."""
    ws = [w for w, _ in pal]
    k = next((k for k in range(len(ws) - SECUENCIA + 1) if tuple(ws[k:k + SECUENCIA]) in quitadas), None)
    if k is None:
        return None
    fin = k + 1
    while fin < len(ws) - SECUENCIA + 1 and tuple(ws[fin:fin + SECUENCIA]) in quitadas:
        fin += 1
    return " ".join(o for _, o in pal[k:fin - 1 + SECUENCIA])


def texto_viejo(m, ant, modif):
    """Para cada pieza modificada, las secuencias de seis palabras que tenía antes y ya no tiene (de un criterio con dado,
    cuando y entonces, las de cada paso: _tramos), y cada otra línea del funcional o del técnico que aún las dice:
    «HU-07: "…" sigue en PAN-04, l.212». Una vez por línea, y solo de las líneas que ya estaban tal cual en la versión
    anterior: lo reescrito en esta versión ya se ha revisado."""
    duenio = {}     # (doc, línea) -> la pieza más pequeña que la contiene
    for p in m.piezas.values():
        for i in range(p.ini, p.fin):
            otro = duenio.get((p.doc, i))
            if otro is None or p.fin - p.ini < m.piezas[otro].fin - m.piezas[otro].ini:
                duenio[(p.doc, i)] = p.id
    de_antes = {(d, l) for d, D in ant.docs.items() for l in D.lineas}
    avisos, vistos = [], set()
    for pid in modif:
        p = m.piezas.get(pid)
        if not p or p.doc not in ("F", "T") or pid not in ant.piezas or (p.padre and p.padre in modif):
            continue
        quitadas = _secuencias(ant.bloque(pid)) - _secuencias(m.bloque(pid))
        if not quitadas:
            continue
        raiz = m.piezas[m.raiz_de(pid)]
        propias = {(raiz.doc, i) for i in range(raiz.ini, raiz.fin)}
        for d in ("F", "T"):
            if d not in m.docs:
                continue
            for i, l in enumerate(m.docs[d].lineas):
                otro = duenio.get((d, i))
                if (d, i) in propias or (d, i) in vistos or (d, l) not in de_antes or (otro and anulada(m, otro)):
                    continue
                frase = next((f for f in (_frase_vieja(pal, quitadas) for pal in _tramos(l)) if f), None)
                if frase is None:
                    continue
                vistos.add((d, i))
                donde = otro or f"{mo.NOMBRE_DOC[d]} §{m.docs[d].seccion_de_linea[i]}"
                avisos.append(f'{pid}: "{frase}" sigue en {donde}, l.{i + 1}')
    return avisos


def criterios_sin_gherkin(m, ant, nuevas, modif):
    """Los criterios nuevos, o con otro texto que en la versión anterior, que no están escritos en una línea con dado,
    cuando y entonces (funcional-plantilla.md §4): su escenario no sale sin interpretarlos. Los de antes que no se tocan
    no avisan, se reescriben cuando se cambian; cambiar solo la cita de su comentario no es tocarlos."""
    dice = lambda P, i: normaliza_pieza(mo.sin_comentarios(P.texto(i)))
    return [f"{i} (l.{m.piezas[i].ini + 1})" for i in sorted(set(nuevas) | set(modif), key=clave_pid)
            if m.piezas[i].tipo == "CA" and not anulada(m, i) and (i not in ant.piezas or dice(m, i) != dice(ant, i))
            and not mo.pasos_gherkin(m.criterio(i))]


RX_SIN_EFECTO = re.compile(r"Efecto:\s*sin cambio de alcance, esfuerzo ni riesgo", re.I)   # cambios.md §1


def exencion(m, ruta_imp, t):
    """La función que dice si un punto del informe es un retoque «sin efecto» (cambios.md §1), con la misma
    elegibilidad que la regeneración de las issues (unidades.Contexto.sin_efecto): lo declara la cabecera de este
    informe, que es el de impacto/ del proyecto (no un homónimo de otra carpeta), y todas las unidades de ese punto (su
    columna «Cambio» o, sin ella, las del informe) están Aprobadas y lo aceptan sin topes. Sin unidades, ningún punto."""
    ninguno = lambda p: False
    if not RX_SIN_EFECTO.search("\n".join(t.splitlines()[:5])):
        return ninguno
    canon = pathlib.Path(m.raiz) / "impacto" / f"{pathlib.Path(ruta_imp).stem}.md"
    try:
        if not canon.is_file() or canon.resolve() != pathlib.Path(ruta_imp).resolve():
            return ninguno
    except OSError:
        return ninguno
    import unidades as un
    ctx = un.Contexto(m)
    if not ctx.hay:
        return ninguno
    nombre = canon.stem
    del_informe = [u.id for u in ctx.unidades if nombre in ctx.informes_de(u.id)]

    def exento(p):
        us = un.RX_UNIDAD.findall(p.get("cambio", "")) if "cambio" in p else del_informe
        return bool(us) and all(u in ctx.por_id and ctx.por_id[u].estado == un.APROBADA
                                and ctx.sin_efecto(nombre, u) == (True, []) for u in us)
    return exento


def comprobar_requiere(base, puntos, exento=lambda p: False):
    """«Requiere» de cada punto: «—» o «Sí (motivo)»; y «Sí» si el punto CAMBIA o ANULA una pieza 🔒 de «Encaja en»
    (🔒 en base: el análisis antes de aplicar el informe), salvo en un punto exento, «sin efecto» (exencion()): ese
    retoque se aplica y la pieza vuelve a la próxima validación del cliente (comprobar_impacto lo comprueba)."""
    formato, sin_si = [], []
    for f in puntos:
        col = next((k for k in f if k.startswith("requiere")), None)
        if col is None:
            continue
        req = mo.sin_comentarios(f[col]).strip()
        si = re.match(r"si(?!\w)", mo.normaliza(req).strip(" *")) is not None
        if not si and req not in ("—", "-"):
            formato.append(f"punto {f.get('#', '?')} «{req}»")
        if not si and not exento(f) and mo.normaliza(f.get("tipo", "")).strip(" *").startswith(("cambia", "anula")):
            validadas = sorted(x for x in mo.ids_en(f.get("encaja en", "")) if x in base.piezas
                               and "🔒" in (base.piezas[x].estado, base.piezas[base.raiz_de(x)].estado))
            if validadas:
                sin_si.append(f"punto {f.get('#', '?')} ({', '.join(validadas)})")
    informe("«Requiere» de cada punto: «—» o «Sí (motivo)»", formato)
    informe("«Requiere: Sí» en cada punto que cambia o anula algo 🔒 de «Encaja en»", sin_si)


def comprobar_informe_previo(m, ruta_imp, carpeta_fuentes):
    t, puntos, revision = mo.lee_informe(ruta_imp)
    comprobar_requiere(m, puntos, exencion(m, ruta_imp, t))
    en_revision = {m.raiz_de(x) for f in revision for x in mo.ids_en(f.get("pieza", ""))}
    faltan = set()
    for f in puntos:
        if "✗" not in f.get("decision", ""):
            faltan |= {m.raiz_de(x) for x in mo.ids_en(f.get("revisar tambien", "")) if x in m.piezas}
    informe("cada pieza de «Revisar también» tiene su fila en «Revisión de dependencias»", sorted(faltan - en_revision))
    candidatos = {x for x in mo.ids_en(t) if x not in m.piezas}
    aceptados, cambio = set(), True
    while cambio:
        cambio = False
        for x in candidatos - aceptados:
            if mo.tipo_de(x) == "CA":
                base = x.rsplit(".", 1)[0]
                ok = base in m.piezas or base in aceptados
            else:
                pre, num = x.rsplit("-", 1)
                previo = f"{pre}-{int(num) - 1:0{len(num)}d}"
                ok = previo in m.piezas or previo in aceptados or (int(num) == 1 and not m.por_tipo(mo.tipo_de(x)))
            if ok:
                aceptados.add(x)
                cambio = True
    informe("los IDs del informe existen o son nuevos que siguen la numeración", sorted(candidatos - aceptados))
    if carpeta_fuentes:
        mfu = re.search(r"FU-(\d+)", pathlib.Path(ruta_imp).name)
        textos = [t]
        if mfu:
            nota = pathlib.Path(ruta_imp).parent.parent / "notas" / f"FU-{mfu.group(1)}.md"
            if nota.exists():
                textos.append(nota.read_text(encoding="utf-8"))
        src = {num:
               set(re.findall(r"^\[(\d{2}:\d{2}:\d{2})\]", f.read_text(encoding="utf-8"), re.M))
               for num, f in textos_fuentes(carpeta_fuentes)}
        rx = re.compile(r"FU-(\d+) (\d\d:\d\d:\d\d)")
        malas = sorted({f"FU-{x} {y}" for tx in textos for x, y in rx.findall(tx) if src.get(x) and y not in src[x]})
        informe("citas del informe y de la nota con el minuto de una intervención real", malas)
        if mfu and src.get(mfu.group(1)):
            seg = lambda h: sum(int(x) * f for x, f in zip(h.split(":"), (3600, 60, 1))) // 600
            habla = collections.Counter(seg(h) for h in src[mfu.group(1)])
            citado = {seg(y) for tx in textos for x, y in rx.findall(tx) if x == mfu.group(1)}
            huecos = [f"{s * 10:02d}–{s * 10 + 10:02d} min ({n} intervenciones)" for s, n in sorted(habla.items())
                      if n >= 5 and s not in citado]
            informe("cada tramo de 10 minutos de la reunión tiene alguna cita (también lo que no cambia nada)", huecos)


def comprobar_sin_cambios(m, ruta_imp):
    """«Estado: sin cambios»: no cambia ni el funcional ni el técnico, así que no hay versión nueva. Error si un punto se
    queda por aplicar: «Pendiente» (proyecto.py estado ya no lo listaría) o un tipo que cambia el análisis (todos menos
    SIN IMPACTO y PROYECTO) que no se descarta (✗). Aviso si la versión del funcional ya no es la del análisis base."""
    t, puntos, _ = mo.lee_informe(ruta_imp)
    quedan = [f"punto {f.get('#', '?')}" for f in puntos
              if mo.normaliza(f.get("decision", "")).strip(" *").startswith("pendiente")
              or (mo.normaliza(f.get("tipo", "")).strip(" *`") not in ("sin impacto", "proyecto")
                  and "✗" not in f.get("decision", ""))]
    informe("«Estado: sin cambios»: ningún punto queda por aplicar ni pendiente de aprobación", quedan)
    base = re.search(r"An[aá]lisis base:\s*versi[oó]n\s*v?(\d+)\.(\d+)", t)
    vn = m.version("F")
    if base and vn:
        vb = (int(base.group(1)), int(base.group(2)))
        informe("«Estado: sin cambios»: la versión sigue siendo la del análisis base",
                [] if vb == vn or primera_entrega(vb, vn) else [f"análisis base {vb[0]}.{vb[1]} → funcional {vn[0]}.{vn[1]}"],
                grave=False)


def comprobar_impacto(m, ant, ruta_imp, cambios):
    t, puntos, revision = mo.lee_informe(ruta_imp)
    exento = exencion(m, ruta_imp, t)
    comprobar_requiere(ant, puntos, exento)
    revisar, resueltos, sin_cambios = set(), set(), set()
    for f in puntos:
        if "✗" not in f.get("decision", ""):
            revisar |= mo.ids_en(f.get("revisar tambien", ""))
    for f in revision:
        res = mo.normaliza(mo.sin_comentarios(f.get("resultado", ""))).strip(" *")
        ids = {m.raiz_de(x) for x in mo.ids_en(f.get("pieza", ""))}
        if res and not res.startswith("pendiente"):     # sin resolver: vacío o «Pendiente…»
            resueltos |= ids
        if "sin cambios" in res:
            sin_cambios |= ids
    revisar = {m.raiz_de(x) for x in revisar}
    informe("cada dependencia del informe tiene resultado", sorted(revisar - resueltos))
    declarado = set()
    for f in puntos:
        if "✗" not in f.get("decision", ""):
            declarado |= mo.ids_en(f.get("cambio propuesto", ""))
    for f in revision:
        if "sin cambios" not in mo.normaliza(f.get("resultado", "")):
            declarado |= mo.ids_en(f.get("pieza", "")) | mo.ids_en(f.get("resultado", ""))
    ma = re.search(r"^## Aplicado\s*$(.*?)(?=^## |\Z)", t, re.M | re.S)
    if ma:
        declarado |= mo.ids_en(ma.group(1))
    declarado |= {m.raiz_de(x) for x in declarado}
    nuevas, modif, anul = cambios
    no_decl = [i for i in set(nuevas) | set(modif) | set(anul) if i not in declarado and m.raiz_de(i) not in declarado]
    informe("cada cambio está declarado en el informe («Cambio propuesto», revisión con cambios o «Aplicado»)",
            sorted(no_decl, key=clave_pid))
    informe("nada marcado «sin cambios» ha cambiado",
            sorted(i for i in set(modif) | set(anul) if m.raiz_de(i) in sin_cambios and m.raiz_de(i) not in declarado))
    aprobado = set()
    for f in puntos:
        if "✔" in f.get("decision", ""):
            for col in ("encaja en", "cambio propuesto"):
                aprobado |= {m.raiz_de(x) for x in mo.ids_en(f.get(col, ""))}
    sin_coment = lambda t: normaliza_pieza(mo.sin_comentarios(t))
    tocadas = [i for i in m.piezas if i in ant.piezas and ant.piezas[i].estado == "🔒" and
               (m.piezas[i].estado != "🔒" or sin_coment(m.texto(i)) != sin_coment(ant.texto(i)))]
    informe("lo 🔒 que cambia pasó por un punto aprobado (✔)", sorted(i for i in tocadas if m.raiz_de(i) not in aprobado))
    exentos = [f for f in puntos if "✗" not in f.get("decision", "") and exento(f)]
    if exentos:
        # un retoque «sin efecto» sobre algo 🔒 no espera al cliente: la pieza deja de estar validada y vuelve a su
        # próxima validación (F2). Si el cambio lo pidió o aprobó el propio cliente («Requiere: Sí», ✔), sigue 🔒
        piezas = lambda fs: {m.raiz_de(x) for f in fs for col in ("encaja en", "cambio propuesto")
                             for x in mo.ids_en(f.get(col, ""))}
        del_cliente = piezas(f for f in exentos if "✔" in f.get("decision", "") and re.match(
            r"si(?!\w)", mo.normaliza(mo.sin_comentarios(next((f[k] for k in f if k.startswith("requiere")), ""))).strip(" *")))
        suyas = piezas(exentos) - del_cliente
        informe("con «sin efecto», lo 🔒 que cambia sin aprobación del cliente vuelve a su próxima validación (✅, no 🔒)",
                sorted(i for i in tocadas if m.piezas[i].estado == "🔒" and m.raiz_de(i) in suyas))


def main():
    for s in (sys.stdout, sys.stderr):
        s.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("proyecto")
    ap.add_argument("--fuentes")
    ap.add_argument("--corregir-citas", action="store_true")
    ap.add_argument("--anterior")
    ap.add_argument("--impacto")
    ap.add_argument("--df-cliente", action="store_true", help="comprueba el DF del cliente (analisis/df-cliente.md)")
    a = ap.parse_args()
    raiz = pathlib.Path(a.proyecto)
    raiz = raiz.parent if raiz.name == "analisis" else raiz
    dfc = raiz / "analisis" / "df-cliente.md"
    if a.df_cliente or (dfc.is_file() and not (raiz / "analisis" / "funcional.md").is_file()):
        if not dfc.is_file():
            sys.exit(f"No está {dfc}")
        comprobar_df_cliente(dfc)
        print("\nSin errores." if not errores else f"\n{errores} comprobaciones con errores.")
        sys.exit(1 if errores else 0)
    m = mo.Proyecto(a.proyecto)
    if not m.docs:
        sys.exit(f"No encuentro el análisis en {m.analisis}")
    comprobar_estructura(m)
    comprobar_ids(m)
    ctx = un.Contexto(m)     # unidades de cambio (analisis/cambios.md); sin él, todo como antes
    if "F" in m.docs:
        comprobar_completo(m, ctx)
        comprobar_limpieza(m)
        comprobar_control(m)
        comprobar_preguntas_prototipo(m)
        comprobar_redaccion(m)
        comprobar_anexo(m)
        comprobar_tecnico(m, ctx)
        comprobar_versiones(m)
        comprobar_as_is(m, ctx)
        comprobar_unidades(m, ctx)
        comprobar_para(m, ctx)
        comprobar_citas_as_is(m, a.fuentes)
    if a.fuentes:
        comprobar_fuentes(m, a.fuentes, a.corregir_citas)
    if not a.anterior:
        informe("criterios con dado, cuando y entonces (primera versión o sin comparación anterior)",
                [f"{p.id} (l.{p.ini + 1})" for p in m.por_tipo("CA")
                 if not anulada(m, p.id) and not mo.pasos_gherkin(m.criterio(p.id))], grave=False)
    if a.anterior:
        nuevas, modif, anul, ant = comprobar_anterior(m, a.anterior)
        informe("texto que queda viejo (lo que una pieza cambiada ya no dice y sigue en otra: corrígelo o dilo)",
                texto_viejo(m, ant, modif), grave=False)
        informe("criterios nuevos o cambiados con dado, cuando y entonces (se reescriben en una línea: «Dado…, cuando…, "
                "entonces…»; si no cabe en una frase, son dos criterios)", criterios_sin_gherkin(m, ant, nuevas, modif),
                grave=False)
        if a.impacto:
            comprobar_impacto(m, ant, a.impacto, (nuevas, modif, anul))
    elif a.impacto:
        if mo.normaliza(mo.estado_informe(pathlib.Path(a.impacto).read_text(encoding="utf-8"))).startswith("sin cambios"):
            print("  (informe sin cambios: sin versión nueva ni copia, no hace falta --anterior)")
            comprobar_sin_cambios(m, a.impacto)
        else:
            print("  (informe antes de aplicar: sin --anterior solo se revisan IDs y citas)")
        comprobar_informe_previo(m, a.impacto, a.fuentes)
    print("\nSin errores." if not errores else f"\n{errores} comprobaciones con errores.")
    sys.exit(1 if errores else 0)


if __name__ == "__main__":
    main()
