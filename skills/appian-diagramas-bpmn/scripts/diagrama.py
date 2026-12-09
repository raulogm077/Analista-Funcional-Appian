#!/usr/bin/env python3
"""Diagramas de proceso BPMN en draw.io: crear, actualizar, leer, comparar, PNG y BPMN 2.0.

Uso:
  diagrama.py crear proceso.json [-o carpeta|ruta.drawio]   .drawio + .png (uno por tramo) + .json (el proceso que conoce el análisis)
  diagrama.py actualizar X.drawio cambios.json [--forzar]   aplica cambios (proceso completo o lista "cambios")
  diagrama.py leer X.drawio [--posiciones]                  el proceso del .drawio en JSON
  diagrama.py comparar X.drawio [--aceptar] [--json]        qué se cambió a mano respecto a X.json
  diagrama.py png X.drawio                                  vuelve a generar X.png
  diagrama.py bpmn X.drawio [-o X.bpmn]                     exporta BPMN 2.0 con posiciones
  diagrama.py validar proceso.json                          solo valida el JSON
  diagrama.py importar X.vsdx|X.bpmn [-o X.json]            el proceso de un Visio o un BPMN, en JSON
  diagrama.py comparar X.drawio --con referencia            qué cambia respecto al aprobado (.json, .drawio, .vsdx, .bpmn)

Un JSON con «paginas» (un proceso por pestaña) da un solo .drawio con una pestaña por fase y un PNG por pestaña
(X-1.png, X-2.png…); las demás órdenes trabajan entonces sobre todas las pestañas (ver pestanas.py).

Junto a cada X.drawio viven X.png (para el documento; X-1.png, X-2.png… si está en tramos) y X.json (el proceso según
el análisis; lo escribe esta herramienta, no se edita a mano). Códigos de salida: 0 bien, 1 error, 3 cambios hechos a mano sin aceptar,
2 falta un requisito: sin navegador se escribe todo menos el PNG («sin PNG»).
"""
import argparse, json, os, pathlib, re, sys
sys.dont_write_bytecode = True  # sin __pycache__ en el plugin: no se escribe fuera del proyecto
import xml.etree.ElementTree as ET

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import colocacion  # noqa: E402
import drawio_modelo as dm  # noqa: E402
import navegador  # noqa: E402


def _salida_utf8():
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except Exception:  # noqa: BLE001
            pass


def _json_compacto(proc):
    """Un paso y un flujo por línea: se lee de un vistazo y gasta pocos tokens."""
    linea = lambda o: json.dumps(o, ensure_ascii=False)
    partes = [f'  "proceso": {linea(proc.get("proceso", ""))}', f'  "carriles": {linea(proc["carriles"])}']
    partes.append('  "pasos": [\n' + ",\n".join("    " + linea(p) for p in proc["pasos"]) + "\n  ]")
    partes.append('  "flujos": [\n' + ",\n".join("    " + linea(f) for f in proc["flujos"]) + "\n  ]")
    if proc.get("externos"):
        partes.append(f'  "externos": {linea(proc["externos"])}')
    if proc.get("notas"):
        partes.append('  "notas": [\n' + ",\n".join("    " + linea(n) for n in proc["notas"]) + "\n  ]")
    if proc.get("tramos"):
        partes.append('  "tramos": true')
    if proc.get("colocacion"):
        partes.append(f'  "colocacion": {linea(proc["colocacion"])}')
    return "{\n" + ",\n".join(partes) + "\n}\n"


def _limpio(proc, geo=None):
    """Proceso listo para guardar o mostrar: sin ids internos de flujos, con los datos de Appian que tengan valor y, si
    se pide, con posiciones."""
    pasos = []
    for p in proc["pasos"]:
        q = {**{k: p.get(k, "") for k in ("id", "tipo", "carril", "nombre")}, **dm.datos_json(p, dm.DATOS_PASO)}
        if geo is not None and p["id"] in geo["pasos"]:
            q["posicion"] = [round(v) for v in geo["pasos"][p["id"]][:2]]
        pasos.append(q)
    flujos = []
    for f in proc["flujos"]:
        g = {"de": f["de"], "a": f["a"]}
        if f.get("etiqueta"):
            g["etiqueta"] = f["etiqueta"]
        if f.get("discontinuo"):
            g["discontinuo"] = True
        if f.get("defecto"):
            g["defecto"] = True
        g.update(dm.datos(f, dm.DATOS_FLUJO))
        flujos.append(g)
    out = {"proceso": proc.get("proceso", ""), "carriles": list(proc["carriles"]), "pasos": pasos, "flujos": flujos}
    if proc.get("externos"):
        out["externos"] = list(proc["externos"])
    if proc.get("notas"):
        out["notas"] = [{"paso": n["paso"], "texto": n.get("texto", "")} for n in proc["notas"]]
    if proc.get("tramos"):
        out["tramos"] = True
    return out


def _escribir_json(proc, ruta, drawio=None, automatica=False, motor=None):
    """Guarda el proceso que conoce el análisis. Si la colocación la acaba de hacer esta herramienta,
    guarda también su huella: mientras nadie mueva nada en draw.io, se podrá recolocar entero sin perder trabajo. Si se
    pidió una colocación (--colocacion mermaid o capas), la guarda para que la siguiente la repita."""
    datos = _limpio(proc)
    if drawio is not None:
        datos["colocacion"] = {"modo": "automatica", "huella": dm.Fichero(str(drawio)).huella()} if automatica else {"modo": "manual"}
        if motor and motor != "auto":
            datos["colocacion"]["motor"] = motor
    dm.escribir_texto(ruta, _json_compacto(datos))


def _rutas(drawio):
    d = pathlib.Path(drawio)
    return d, d.with_suffix(".png"), d.with_suffix(".json")


def _informe_validacion(proc):
    err, av = dm.validar(proc)
    for e in err:
        print(f"ERROR: {e}", file=sys.stderr)
    for a in av:
        print(f"aviso: {a}")
    return not err


def _pngs(drawio, hojas):
    """Los PNG de un .drawio: X.png, o X-1.png, X-2.png… si está en tramos."""
    d = pathlib.Path(drawio)
    return [d.with_suffix(".png")] if hojas == 1 else [d.with_name(f"{d.stem}-{k}.png") for k in range(1, hojas + 1)]


def _pngs_suyos(drawio):
    """Los PNG de este diagrama que hay en su carpeta: X.png y X-N.png, salvo los de otro diagrama (X-2.png es de otro
    si existe X-2.drawio)."""
    d = pathlib.Path(drawio)

    def ajeno(p):
        return p.with_suffix(".drawio") != d and p.with_suffix(".drawio").exists()
    return sorted(p for p in d.parent.iterdir() if not ajeno(p)
                  and (p.name == f"{d.stem}.png" or re.fullmatch(re.escape(d.stem) + r"-\d+\.png", p.name)))


def _png(drawio):
    """Pinta el PNG de cada página del proceso y quita los que sobren de una versión con otros tramos. Sin navegador,
    lanza navegador.SinNavegador sin tocar nada."""
    f = dm.Fichero(str(drawio))
    hojas = f.hojas_png()
    destinos = _pngs(drawio, len(hojas))
    pisaria = [p.name for p in destinos if p.with_suffix(".drawio") != pathlib.Path(drawio) and p.with_suffix(".drawio").exists()]
    if pisaria:
        raise dm.ErrorProceso(f"la imagen de un tramo pisaría la de otro diagrama ({', '.join(pisaria)}): cambia el "
                              "nombre de uno de los dos")
    trabajos = []
    for (xml, ancho), destino in zip(hojas, destinos):
        aviso = colocacion.aviso_ancho(ancho)
        if aviso:
            print(f"aviso: {aviso}" + (f" ({destino.name})" if len(hojas) > 1 else ""))
        trabajos.append((xml, destino, 2.0))   # conserva el detalle al ampliar el proceso completo
    navegador.pintar_pngs(trabajos)
    # los de cuando tenía otros tramos (o ninguno) ya no son de este diagrama
    viejos = [p for p in _pngs_suyos(drawio) if p not in destinos]
    for p in viejos:
        p.unlink()
        print(f"quitado {p.name}: es de una versión con otros tramos")
    return destinos


def _imagen(drawio, cambiado=True):
    """Los PNG, o el aviso «sin PNG» si no hay navegador: True si se han pintado. Si el .drawio acaba de cambiar y no
    se puede pintar, se quitan los PNG que tenía: son de la versión anterior y quien los abriera vería otro dibujo."""
    try:
        for p in _png(drawio):
            print(f"   {p}")
        return True
    except navegador.SinNavegador as e:
        viejos = _pngs_suyos(drawio) if cambiado else []
        for p in viejos:
            p.unlink()
        quitados = (f"; quitado{'s' * (len(viejos) > 1)} {', '.join(p.name for p in viejos)}: "
                    f"{'eran' if len(viejos) > 1 else 'era'} de la versión anterior") if viejos else ""
        print(f"aviso: sin PNG: no hay navegador para pintar la imagen{quitados}. Lo demás está hecho; cuando lo haya, "
              f"«diagrama.py png {pathlib.Path(drawio).name}» la genera.")
        print(str(e), file=sys.stderr)
        return False


def _tramos(drawio):
    """Una línea por tramo con los pasos que lleva («tramo N: <primero> – <último> (K pasos)»), para encontrar un paso
    sin abrir todas las páginas; ninguna si el diagrama cabe en una."""
    proc, geo, _ = dm.leer(str(drawio))
    tramos = geo.get("tramos") or []
    if len(tramos) < 2:
        return []
    paso = {p["id"]: p for p in proc["pasos"]}
    x = {pid: c[0] for pid, c in geo["pasos"].items()}
    lineas = []
    for k, t in enumerate(tramos, 1):
        primero, ultimo, n = dm.rango([paso[pid] for pid in t["pasos"]], x)
        lineas.append(f"   tramo {k}: {primero} – {ultimo} ({n} paso{'s' * (n != 1)})")
    return lineas


# ---------------------------------------------------------------- crear
def _geometria_por_posiciones(proc):
    """Cuando cada paso trae «posicion» (por ejemplo, leída de Appian): x de la posición, carriles apilados."""
    xs = [p["posicion"][0] for p in proc["pasos"]]
    x0 = min(xs)
    geo = {"carriles": {}, "pasos": {}, "flujos": []}
    y = 0
    for c in proc["carriles"]:
        filas = {}
        for p in (p for p in proc["pasos"] if p["carril"] == c):
            cx = dm.CABECERA + 70 + (p["posicion"][0] - x0)
            fila = 0
            while any(abs(cx - ox) < 150 for ox in filas.get(fila, [])):
                fila += 1
            filas.setdefault(fila, []).append(cx)
            geo["pasos"][p["id"]] = (cx, fila)
        h = max(dm.ALTO_CARRIL, 60 + 110 * (len(filas) or 1))
        for p in (p for p in proc["pasos"] if p["carril"] == c):
            cx, fila = geo["pasos"][p["id"]]
            geo["pasos"][p["id"]] = (cx, y + 70 + 110 * fila)
        geo["carriles"][c] = (y, h)
        y += h
    geo["ancho"] = max(cx for cx, _ in geo["pasos"].values()) + 120
    geo["flujos"] = [[] for _ in proc["flujos"]]
    return geo


COLOCACIONES = ("auto", "drawio", "mermaid", "capas", "elegir")
_NOMBRE_COLOCACION = {"mermaid": "con Mermaid", "capas": "por capas", "drawio": "con el motor de draw.io"}


def _geometria_drawio(proc, centros):
    """La geometría de la colocación mixta: la columna de cada paso, del motor de draw.io; su carril, el del proceso.
    Dentro de un carril, dos pasos que se pisarían a lo ancho (con su ancho real y un margen) van en filas distintas,
    en el orden vertical que les dio draw.io."""
    margen = 15                   # menos de la mitad del hueco entre columnas de draw.io (80)
    fila_alto = 160               # entre dos filas cabe un desvío por debajo del nombre de un evento (dos líneas)
    desvio = 95                   # el desvío, por debajo del centro de su fila: deja sitio a su etiqueta
    x0 = min(c[0] - dm.TAM[p["tipo"]][0] / 2 for p in proc["pasos"] for c in [centros[p["id"]]])
    geo = {"carriles": {}, "pasos": {}, "flujos": []}
    y = 0
    for c in proc["carriles"]:
        filas = {}                                       # fila -> [(izquierda, derecha)]
        pasos = sorted((p for p in proc["pasos"] if p["carril"] == c),
                       key=lambda p: (centros[p["id"]][1], centros[p["id"]][0]))
        for p in pasos:
            w = dm.TAM[p["tipo"]][0]
            cx = dm.CABECERA + 40 + (centros[p["id"]][0] - x0)
            izq, der = cx - w / 2 - margen, cx + w / 2 + margen
            fila = 0
            while any(izq < d and i < der for i, d in filas.get(fila, [])):
                fila += 1
            filas.setdefault(fila, []).append((izq, der))
            geo["pasos"][p["id"]] = (cx, fila)
        h = max(dm.ALTO_CARRIL, 30 + fila_alto * (len(filas) or 1))
        for p in pasos:
            cx, fila = geo["pasos"][p["id"]]
            geo["pasos"][p["id"]] = (cx, y + 70 + fila_alto * fila)
        geo["carriles"][c] = (y, h)
        y += h
    geo["ancho"] = max(cx + dm.TAM[p["tipo"]][0] / 2 for p in proc["pasos"] for cx in [geo["pasos"][p["id"]][0]]) + 60
    # trazado inicial: recto entre dos pasos de la misma fila si no hay nada en medio; si lo hay, por debajo de la fila. Así, al colocar los nombres, cada evento y cada puerta saben por qué lado pasan flujos.
    pos = geo["pasos"]
    flujos = []
    for f in proc["flujos"]:
        if f["de"] in pos and f["a"] in pos and f["de"] != f["a"] and abs(pos[f["de"]][1] - pos[f["a"]][1]) < 1:
            (xa, ya), xb = pos[f["de"]], pos[f["a"]][0]
            en_medio = any(abs(y2 - ya) < 1 and min(xa, xb) < x2 < max(xa, xb)
                           for pid, (x2, y2) in pos.items() if pid not in (f["de"], f["a"]))
            bajo = ya + desvio                       # por debajo del nombre de dos líneas de un evento de la fila
            flujos.append([(xa, bajo), (xb, bajo)] if en_medio else [])
        else:
            flujos.append([])
    geo["flujos"] = flujos
    return geo


def defectos_colocacion(proc, geo):
    """Lo que hace difícil de leer una colocación, para elegir entre dos: (cruces de flujos + 2 por cada flujo que va
    hacia la izquierda sin ser una vuelta atrás, ancho). Menos es mejor."""
    _, atras = colocacion.capas(proc)
    pos = geo["pasos"]
    izquierda = sum(1 for i, f in enumerate(proc["flujos"])
                    if i not in atras and f["de"] in pos and f["a"] in pos and pos[f["a"]][0] < pos[f["de"]][0] - 20)
    return colocacion.cruces(proc, geo) + 2 * izquierda, geo["ancho"]


def _motor(procs, por_capas=False, modo="auto"):
    """Geometría ajustada de cada proceso. Con «auto» (lo normal), la colocación mixta: el orden y la columna de cada
    paso, del motor jerárquico de draw.io, y su carril, de la herramienta; sin navegador, por capas. Con «drawio»,
    «mermaid» o «capas» se fuerza una. Con «elegir», las de Mermaid y por capas, y se queda la que menos se cruza y
    menos va hacia atrás (si empatan, la de Mermaid). Cada geometría lleva en «modo» la que se usó."""
    eventos = dm.FORMAS_EVENTO
    if por_capas:
        modo = "capas"
    if modo in ("auto", "drawio"):
        try:
            centros = navegador.colocar_drawio_varios(procs, dm.TAM)
        except navegador.SinNavegador:
            if modo == "drawio":
                raise
            modo = "capas"
        else:
            salida = []
            for p, c in zip(procs, centros):
                geo = colocacion.ajustar(p, _geometria_drawio(p, c), dm.TAM, eventos, dm.PUERTAS, dm.CABECERA)
                geo["modo"] = "drawio"
                salida.append(geo)
            return salida
    mermaid = None
    if modo != "capas":
        try:
            mermaid = navegador.colocar_varios(procs, eventos, dm.PUERTAS, dm.CABECERA)
        except navegador.SinNavegador:
            if modo == "mermaid":
                raise
    salida = []
    for i, p in enumerate(procs):
        opciones = []
        if mermaid is not None:
            opciones.append(("mermaid", colocacion.ajustar(p, mermaid[i], dm.TAM, eventos, dm.PUERTAS,
                                                             dm.CABECERA)))
        if mermaid is None or modo == "elegir":
            opciones.append(("capas", colocacion.ajustar(p, colocacion.por_capas(p, eventos, dm.PUERTAS,
                                                                                              dm.CABECERA),
                                                           dm.TAM, eventos, dm.PUERTAS, dm.CABECERA)))
        nombre, geo = min(opciones, key=lambda o: defectos_colocacion(p, o[1]))
        geo["modo"] = nombre
        salida.append(geo)
    return salida


def _colocar(proc, posiciones=True, modo="auto"):
    """Las páginas del dibujo, [(proceso, geometría)]: una o, si el proceso lleva «tramos» y no cabe en una página, una
    por tramo. La geometría, la del motor (o la de las posiciones dadas) ajustada para que nada se pise."""
    cabe = lambda geo: geo["ancho"] <= colocacion.ANCHO_LEGIBLE      # noqa: E731
    if posiciones and all(p.get("posicion") for p in proc["pasos"]):
        geo = colocacion.ajustar(proc, _geometria_por_posiciones(proc), dm.TAM, dm.EVENTOS, dm.PUERTAS, dm.CABECERA)
        if not proc.get("tramos") or cabe(geo):
            return [(proc, geo)]
    if not proc.get("tramos") or \
            colocacion.ancho_estimado(proc, dm.EVENTOS, dm.PUERTAS, dm.CABECERA) <= colocacion.ANCHO_LEGIBLE:
        geo = _motor([proc], modo=modo)[0]
        if not proc.get("tramos") or cabe(geo):
            return [(proc, geo)]
    # en tramos, siempre por capas: el motor de Mermaid coloca los cortes de forma irregular y no se sabe lo que medirá
    grupos = colocacion.tramos(proc, dm.EVENTOS, dm.PUERTAS, dm.TAREAS, dm.CABECERA)
    while True:   # un tramo que aun así no cabe se parte en dos (si tiene más de una capa) y se colocan de nuevo
        procs = dm.partir(proc, grupos)
        geos = _motor(procs, por_capas=True)
        nuevos = []
        for g, geo in zip(grupos, geos):
            nuevos += [g] if cabe(geo) else colocacion.partir_en_dos(proc, g, dm.TAREAS)
        if len(nuevos) == len(grupos):
            return list(zip(procs, geos))
        grupos = nuevos


def crear(a):
    proc = dm.cargar_json(a.proceso)
    if not _informe_validacion(proc):
        return 1
    destino = pathlib.Path(a.o) if a.o else pathlib.Path(a.proceso).with_suffix(".drawio")
    if destino.suffix != ".drawio":
        destino.mkdir(parents=True, exist_ok=True)
        destino = destino / (pathlib.Path(a.proceso).stem + ".drawio")
    destino.parent.mkdir(parents=True, exist_ok=True)
    if destino.exists() and not a.forzar:
        print(f"ERROR: {destino} ya existe. Para cambiarlo usa «actualizar» (respeta lo editado a mano) "
              "o repite con --forzar para rehacerlo entero.", file=sys.stderr)
        return 1
    paginas = _colocar(proc, modo=getattr(a, "colocacion", "auto"))
    drawio, png, js = _rutas(destino)
    antes = drawio.read_bytes() if drawio.exists() else None
    dm.escribir_paginas(paginas, drawio)
    try:
        _escribir_json(proc, js, drawio, automatica=True, motor=getattr(a, "colocacion", "auto"))
    except OSError as e:     # sin su .json, el .drawio no se podría actualizar: se deja como estaba
        drawio.write_bytes(antes) if antes is not None else drawio.unlink()
        print(f"ERROR: no se pudo guardar {js} ({e.strerror}); {drawio} se deja como estaba.", file=sys.stderr)
        return 1
    modo = paginas[0][1].get("modo")
    print(f"OK {drawio}" + (f" ({len(paginas)} tramos)" if len(paginas) > 1 else "")
          + (f" (colocado {_NOMBRE_COLOCACION.get(modo, 'por capas')})" if modo else "") + f"\n   {js}")
    for linea in _tramos(drawio):
        print(linea)
    _listar_supuestos(proc)
    return 0 if _imagen(drawio) else 2


def _listar_supuestos(proc):
    lineas = dm.supuestos(proc)
    if lineas:
        print(f"supuestos ({len(lineas)}), para confirmar con el usuario:")
        for linea in lineas:
            print(f"  - {linea}")


# ---------------------------------------------------------------- edición del .drawio
class Editor:
    """Cambios puntuales sobre un .drawio existente, sin tocar lo demás."""

    def __init__(self, ruta):
        self.f = dm.Fichero(str(ruta))
        self.recargar()

    def recargar(self):
        self.proc, self.geo, self.avisos = self.f.leer()

    # -- acceso a celdas
    def _cell(self, cid):
        el, cell = self.f.por_id(cid)
        if cell is None:
            raise dm.ErrorProceso(f"no encuentro la celda {cid}")
        return el, cell

    def _geom(self, cid):
        return self._cell(cid)[1].find("mxGeometry")

    def _abs_padre(self, cid):
        """Origen absoluto del padre de la celda."""
        info = {el.get("id"): cell for el, cell in self.f.celdas()}
        x = y = 0.0
        p = info[cid].get("parent")
        while p in info and p not in ("0", "1"):
            g = info[p].find("mxGeometry")
            if g is not None:
                x += float(g.get("x", 0)); y += float(g.get("y", 0))
            p = info[p].get("parent")
        return x, y

    def centro(self, cid):
        g = self._geom(cid)
        ox, oy = self._abs_padre(cid)
        return ox + float(g.get("x", 0)) + float(g.get("width", 0)) / 2, oy + float(g.get("y", 0)) + float(g.get("height", 0)) / 2

    def poner_centro(self, cid, cx, cy):
        g = self._geom(cid)
        ox, oy = self._abs_padre(cid)
        g.set("x", f"{cx - ox - float(g.get('width', 0)) / 2:.0f}")
        g.set("y", f"{cy - oy - float(g.get('height', 0)) / 2:.0f}")

    def carril_id(self, nombre):
        return self.geo["carriles"][nombre][4]

    def carril_caja(self, nombre):
        y, h, x, w, _ = self.geo["carriles"][nombre]
        return x, y, w, h

    def ref(self, nombre):
        """Id de la celda de un paso o de un participante externo."""
        e = self.geo.get("externos", {}).get(nombre)
        return e[4] if e else nombre

    def _externos_ids(self):
        return {g[4] for g in self.geo.get("externos", {}).values()}

    # -- operaciones de geometría global
    def desplazar_derecha(self, desde_x, dx):
        """Hace sitio: todo lo que está a la derecha de desde_x se mueve dx; los carriles se ensanchan."""
        carriles = {g[4] for g in self.geo["carriles"].values()} | self._externos_ids()
        for el, cell in self.f.celdas():
            cid = el.get("id")
            g = cell.find("mxGeometry")
            if g is None:
                continue
            if cid in carriles or (cell.get("vertex") == "1" and "swimlane" in (cell.get("style") or "")):
                g.set("width", f"{float(g.get('width', 0)) + dx:.0f}")
                continue
            if cell.get("vertex") == "1":
                par = cell.get("parent")
                if par not in ("1",) and par not in carriles:
                    continue  # etiquetas de flujo y contenido de otras formas se mueven con su padre
                cx, _ = self.centro(cid)
                if cx > desde_x:
                    g.set("x", f"{float(g.get('x', 0)) + dx:.0f}")
            elif cell.get("edge") == "1":
                arr = g.find("Array")
                if arr is not None:
                    for pt in arr.findall("mxPoint"):
                        if float(pt.get("x", 0)) > desde_x:
                            pt.set("x", f"{float(pt.get('x', 0)) + dx:.0f}")

    def desplazar_abajo(self, desde_y, dy, excepto=()):
        """Carriles y puntos por debajo de desde_y bajan dy (o suben, si dy < 0)."""
        carriles = {g[4] for g in self.geo["carriles"].values()}
        for el, cell in self.f.celdas():
            cid = el.get("id")
            g = cell.find("mxGeometry")
            if g is None or cid in excepto:
                continue
            if cid in carriles or (cell.get("parent") == "1" and cell.get("vertex") == "1"):
                y = float(g.get("y", 0))
                if y >= desde_y:
                    g.set("y", f"{y + dy:.0f}")
            elif cell.get("edge") == "1":
                arr = g.find("Array")
                if arr is not None:
                    for pt in arr.findall("mxPoint"):
                        if float(pt.get("y", 0)) >= desde_y:
                            pt.set("y", f"{float(pt.get('y', 0)) + dy:.0f}")

    # -- carriles
    def anadir_carril(self, nombre):
        ultimos = sorted(self.geo["carriles"].values(), key=lambda g: g[0])
        if ultimos:
            y, h, x, w, cid = ultimos[-1]
            _, ultimo = self._cell(cid)
            padre = ultimo.get("parent")
            gy = float(ultimo.find("mxGeometry").get("y", 0)) + h
            gx = float(ultimo.find("mxGeometry").get("x", 0))
            estilo = dm.estilo_carril(len(ultimos) + 1, nombre)
        else:
            padre, gx, gy, w, estilo = "1", 0.0, 0.0, 800.0, dm.estilo_carril(1, nombre)
        if self.geo.get("externos"):   # los participantes externos, debajo de los carriles, bajan para hacer sitio
            self.desplazar_abajo(gy, dm.ALTO_CARRIL)
        nuevo_id = self._id_libre("carril-")
        cell = ET.SubElement(self.f.root, "mxCell", {"id": nuevo_id, "value": nombre, "style": estilo, "vertex": "1", "parent": padre})
        ET.SubElement(cell, "mxGeometry", {"x": f"{gx:.0f}", "y": f"{gy:.0f}", "width": f"{w:.0f}",
                                           "height": str(dm.ALTO_CARRIL), "as": "geometry"})
        self.recargar()

    def quitar_carril(self, nombre):
        y, h, x, w, cid = self.geo["carriles"][nombre]
        hijos = [el.get("id") for el, cell in self.f.celdas() if cell.get("parent") == cid]
        if hijos:
            return False
        el, _ = self._cell(cid)
        self.f.root.remove(el)
        self.desplazar_abajo(y + h - 1, -h)
        self.recargar()
        return True

    def renombrar_carril(self, viejo, nuevo):
        el, cell = self._cell(self.carril_id(viejo))
        self.f.poner_etiqueta(el, cell, nuevo)
        self.recargar()

    # -- pasos
    def _id_libre(self, prefijo):
        usados = {el.get("id") for el, _ in self.f.celdas()}
        n = 1
        while f"{prefijo}{n}" in usados or f"{prefijo}{n:02d}" in usados:
            n += 1
        return f"{prefijo}{n}"

    def quitar_paso(self, pid):
        notas = set(self.geo.get("ids_nota", []))
        quitar = {pid} | {el.get("id") for el, cell in self.f.celdas()
                          if cell.get("source") == pid or cell.get("target") == pid or cell.get("parent") == pid}
        quitar |= {cell.get("source") for el, cell in self.f.celdas()   # sus notas
                   if cell.get("target") == pid and cell.get("source") in notas}
        quitar |= {cell.get("target") for el, cell in self.f.celdas() if cell.get("source") == pid and cell.get("target") in notas}
        for el, cell in list(self.f.celdas()):
            if el.get("id") in quitar:
                self.f.root.remove(el)

    def poner_adorno(self, pid, tipo):
        """Deja el pictograma de la tarjeta de `pid` según su tipo: lo quita si ya no es una tarea, o si la tarea no
        tiene el aspecto de tarjeta (un .drawio de antes, con el marcador BPMN), y lo pone o cambia si lo es."""
        for el, cell in list(self.f.celdas()):
            if cell.get("parent") == pid and dm.es_adorno(cell):
                self.f.root.remove(el)
        _, cell = self._cell(pid)
        adorno = dm.adorno_tarea(pid, tipo)
        if adorno and dm._estilo(cell.get("style")).get("tipo") == tipo:
            at, g = adorno
            c = ET.SubElement(self.f.root, "mxCell", at)
            ET.SubElement(c, "mxGeometry", g)

    def cambiar_paso(self, pid, nuevo, antes):
        el, cell = self._cell(pid)
        if nuevo.get("nombre", "") != antes["nombre"] or nuevo["tipo"] != antes["tipo"]:
            self.f.poner_etiqueta(el, cell, dm.etiqueta_paso(nuevo["tipo"], nuevo.get("nombre", "")))
            letra = dm._estilo(cell.get("style")).get("fontSize")
            if nuevo["tipo"] == antes["tipo"] in dm.TAREAS and letra in ("11", "10", "9"):   # la de la herramienta
                cell.set("style", cell.get("style").replace(f"fontSize={letra};",
                                                            f"fontSize={dm.letra_tarea(nuevo.get('nombre'))};", 1))
        if nuevo["tipo"] != antes["tipo"]:
            cx, cy = self.centro(pid)
            cell.set("style", dm.ESTILO[nuevo["tipo"]])
            w, h = dm.TAM[nuevo["tipo"]]
            g = cell.find("mxGeometry"); g.set("width", str(w)); g.set("height", str(h))
            self.poner_centro(pid, cx, cy)
            self.poner_adorno(pid, nuevo["tipo"])
        if nuevo["carril"] != antes["carril"]:
            cx, _ = self.centro(pid)
            x, y, w, h = self.carril_caja(nuevo["carril"])
            cell.set("parent", self.carril_id(nuevo["carril"]))
            self.poner_centro(pid, cx, self._fila_libre(nuevo["carril"], cx, pid))
            self._limpiar_puntos(pid)
        if dm.datos(nuevo, dm.DATOS_PASO) != dm.datos(antes, dm.DATOS_PASO):
            self.f.poner_datos(el, cell, nuevo, dm.DATOS_PASO)
        if bool(nuevo.get("supuesto")) != bool(antes.get("supuesto")):
            cell.set("style", dm.con_supuesto(cell.get("style") or "", nuevo))

    def contornos(self):
        """El borde de cada evento que puede ir en el de una tarea según donde va ahora (dm.contornos), tras cambiar
        tipos, datos o flujos. Devuelve si ha cambiado alguno."""
        cambiado = False
        for pid, nuevo in dm.contornos(self.proc).items():
            _, cell = self._cell(pid)
            if nuevo and dm._estilo(cell.get("style")).get("outline") != nuevo:
                cell.set("style", dm.con_contorno(cell.get("style") or "", nuevo))
                cambiado = True
        return cambiado

    def _limpiar_puntos(self, pid):
        for el, cell in self.f.celdas():
            if cell.get("edge") == "1" and pid in (cell.get("source"), cell.get("target")):
                g = cell.find("mxGeometry")
                arr = g.find("Array") if g is not None else None
                if arr is not None:
                    g.remove(arr)

    def _fila_libre(self, carril, cx, excepto=None):
        """y para un paso en ese carril y esa x sin pisar otro paso; si no cabe, el carril crece."""
        x, y, w, h = self.carril_caja(carril)
        ocupadas = []
        for p in self.proc["pasos"]:
            if p["carril"] == carril and p["id"] != excepto and p["id"] in self.geo["pasos"]:
                px, py = self.centro(p["id"])
                if abs(px - cx) < 140:
                    ocupadas.append(py)
        filas = []
        for q in self.proc["pasos"]:
            if q["carril"] == carril and q["id"] != excepto and q["id"] in self.geo["pasos"]:
                filas.append(round(self.centro(q["id"])[1]))
        preferidas = sorted(set(filas), key=lambda v: -filas.count(v))
        for cand in preferidas + [y + h / 2] + [y + 55 + 100 * k for k in range(int(h // 100) + 1)]:
            if y + 30 <= cand <= y + h - 30 and all(abs(cand - o) >= 95 for o in ocupadas):
                return cand
        # no cabe: el carril crece 100 y los de debajo bajan
        _, cell = self._cell(self.carril_id(carril))
        g = cell.find("mxGeometry")
        g.set("height", f"{h + 100:.0f}")
        self.desplazar_abajo(y + h, 100, excepto={self.carril_id(carril)})
        self.recargar()
        return y + h + 50

    def anadir_paso(self, p, ancla, lado):
        """Coloca un paso nuevo junto al ancla (paso ya dibujado): a su derecha (lado=1) o en su lugar,
        empujando el ancla y lo que sigue (lado=0). Sin ancla, al final del carril."""
        if ancla:
            ax, ay = self.centro(ancla)
            if lado == 1:
                self.desplazar_derecha(ax + 1, dm.COLUMNA); cx = ax + dm.COLUMNA
            else:
                self.desplazar_derecha(ax - 1, dm.COLUMNA); cx = ax
            self.recargar()
            anc = next(q for q in self.proc["pasos"] if q["id"] == ancla)
            cy = ay if anc["carril"] == p["carril"] else None
        else:
            xs = [self.centro(q["id"])[0] for q in self.proc["pasos"]]
            cx = (max(xs) + dm.COLUMNA) if xs else dm.CABECERA + 80
            cy = None
            x, y, w, h = self.carril_caja(p["carril"])
            if cx + 80 > x + w:
                self._ensanchar(cx + 80 - (x + w))
                self.recargar()
        if cy is None or not self._libre(p["carril"], cx, cy):
            cy = self._fila_libre(p["carril"], cx)
        w, h = dm.TAM[p["tipo"]]
        lx, ly = self._origen(self.carril_id(p["carril"]))
        _, cell = self.f.nueva_celda(p["id"], dm.etiqueta_paso(p["tipo"], p.get("nombre", "")),
                                     {"style": dm.ESTILO[p["tipo"]], "vertex": "1", "parent": self.carril_id(p["carril"])},
                                     dm.DATOS_PASO, p)
        ET.SubElement(cell, "mxGeometry", {"x": f"{cx - lx - w / 2:.0f}", "y": f"{cy - ly - h / 2:.0f}",
                                           "width": str(w), "height": str(h), "as": "geometry"})
        self.poner_adorno(p["id"], p["tipo"])
        self.recargar()

    def _ensanchar(self, dx):
        for g in self.geo["carriles"].values():
            _, cell = self._cell(g[4])
            geo = cell.find("mxGeometry"); geo.set("width", f"{float(geo.get('width', 0)) + dx:.0f}")

    def _origen(self, cid):
        g = self._geom(cid)
        ox, oy = self._abs_padre(cid)
        return ox + float(g.get("x", 0)), oy + float(g.get("y", 0))

    def _libre(self, carril, cx, cy):
        for q in self.proc["pasos"]:
            if q["carril"] == carril:
                qx, qy = self.centro(q["id"])
                if abs(qx - cx) < 140 and abs(qy - cy) < 95:
                    return False
        return True

    # -- participantes externos y notas
    def anadir_externo(self, nombre):
        cajas = [(y, h, x, w) for y, h, x, w, _ in list(self.geo["carriles"].values()) + list(self.geo.get("externos", {}).values())]
        y = max((a + b for a, b, _, _ in cajas), default=0) + colocacion.EXTERNO_HUECO
        x = min((c for _, _, c, _ in cajas), default=0)
        w = max((c + d for _, _, c, d in cajas), default=800) - x
        cell = ET.SubElement(self.f.root, "mxCell", {"id": self._id_libre("externo-"), "value": nombre, "style": dm.ESTILO_EXTERNO,
                                                     "vertex": "1", "parent": "1"})
        ET.SubElement(cell, "mxGeometry", {"x": f"{x:.0f}", "y": f"{y:.0f}", "width": f"{w:.0f}",
                                           "height": str(colocacion.EXTERNO_ALTO), "as": "geometry"})
        self.recargar()

    def quitar_externo(self, nombre):
        cid = self.ref(nombre)
        for el, cell in list(self.f.celdas()):
            if el.get("id") == cid or cell.get("source") == cid or cell.get("target") == cid:
                self.f.root.remove(el)
        self.recargar()

    def anadir_nota(self, n):
        """Una nota nueva junto a su paso, unida a él, en el lado que elige la colocación (colocacion.lados_nota: el que no
        usan su etiqueta ni sus flujos); si no cabe en el carril, en el otro. En horizontal, dentro del carril: sin pisar
        su cabecera y, si no cabe a la derecha, los carriles se ensanchan."""
        paso = next(q for q in self.proc["pasos"] if q["id"] == n["paso"])
        cx, cy = self.centro(n["paso"])
        pw, h = dm.TAM[paso["tipo"]]
        alto, ancho = colocacion.alto_nota(n.get("texto")), colocacion.ancho_nota(n.get("texto"))
        lx, ly = self._origen(self.carril_id(paso["carril"]))
        x, y, w, hc = self.carril_caja(paso["carril"])
        etiquetas = self.geo.get("etiquetas", {})
        usados = colocacion.lados_usados(self.proc, self.geo)
        lado, desplazamiento = colocacion.lados_nota({"notas": [n]}, usados, etiquetas)[0]
        nx = max(colocacion.x_nota(cx, desplazamiento, ancho), x + dm.CABECERA + 6)
        if nx + ancho > x + w - 6:
            self._ensanchar(nx + ancho - (x + w - 6))
            self.recargar()

        def arriba_de(lado_):
            """y de la nota en ese lado: pegada a su paso si va al lado de la etiqueta; si no, pasada la etiqueta."""
            etiqueta = colocacion.alto_texto(paso.get("nombre")) + 2 if etiquetas.get(n["paso"]) == lado_ else 0
            hueco = 0 if desplazamiento.startswith("fuera") else colocacion.NOTA_HUECO + etiqueta
            return cy - h / 2 - hueco - alto if lado_ == "arriba" else cy + h / 2 + hueco
        cajas = dm._cajas(self.proc, self.geo)

        def cabe(lado_):
            ny = arriba_de(lado_)
            return (y + 4 <= ny and ny + alto <= y + hc - 4
                    and not any(nx < bx + bw and bx < nx + ancho and ny < by + bh and by < ny + alto
                                for bx, by, bw, bh in cajas))
        otro = "abajo" if lado == "arriba" else "arriba"
        if not cabe(lado) and cabe(otro) and etiquetas.get(n["paso"]) != otro:
            lado = otro
        arriba = lado == "arriba"
        ny = arriba_de(lado)
        # si aun así roza un paso vecino, se aparta un poco de su paso; si para eso tiene que irse lejos (los dos
        # lados están ocupados), se queda junto a su paso, que es lo que se entiende al leerlo
        sitio = ny
        for _ in range(4):
            pisa = [(by, bh) for bx, by, bw, bh in cajas
                    if nx < bx + bw and bx < nx + ancho and sitio < by + bh and by < sitio + alto]
            if not pisa:
                break
            sitio = (min(by for by, _ in pisa) - colocacion.NOTA_HUECO - alto if arriba
                     else max(by + bh for by, bh in pisa) + colocacion.NOTA_HUECO)
        if not pisa and abs(sitio - ny) <= 2 * colocacion.NOTA_HUECO and y + 4 <= sitio and sitio + alto <= y + hc - 4:
            ny = sitio
        nid = self._id_libre("NOTA-")
        cell = ET.SubElement(self.f.root, "mxCell", {"id": nid, "value": n.get("texto", ""), "style": dm.ESTILO_NOTA,
                                                     "vertex": "1", "parent": self.carril_id(paso["carril"])})
        ET.SubElement(cell, "mxGeometry", {"x": f"{nx - lx:.0f}", "y": f"{ny - ly:.0f}",
                                           "width": f"{ancho:.0f}", "height": f"{alto:.0f}", "as": "geometry"})
        asociacion = dm.entrada_asociacion("arriba" if arriba else "abajo", (nx, ancho), (cx - pw / 2, pw))
        e = ET.SubElement(self.f.root, "mxCell", {"id": self._id_libre("A"), "value": "", "edge": "1", "parent": "1",
                                                  "style": dm.ESTILO_ASOCIACION + asociacion,
                                                  "source": nid, "target": n["paso"]})
        ET.SubElement(e, "mxGeometry", {"relative": "1", "as": "geometry"})
        self.recargar()

    def quitar_nota(self, n):
        for nid, actual in zip(self.geo.get("ids_nota", []), self.proc.get("notas", [])):
            if actual == n:
                for el, cell in list(self.f.celdas()):
                    if el.get("id") == nid or nid in (cell.get("source"), cell.get("target")):
                        self.f.root.remove(el)
                self.recargar()
                return

    def reajustar_mensajes(self):
        """Los flujos de mensaje, en vertical entre su paso y su participante (tras mover o ensanchar)."""
        ext = {g[4]: g for g in self.geo.get("externos", {}).values()}
        for el, cell in self.f.celdas():
            s, t = cell.get("source"), cell.get("target")
            if cell.get("edge") != "1" or (s not in ext and t not in ext):
                continue
            paso, pool = (s, ext[t]) if t in ext else (t, ext[s])
            if paso in ext:
                continue
            cx, _ = self.centro(paso)
            rel = (cx - pool[2]) / pool[3] if pool[3] else 0.5
            base = ";".join(x for x in (cell.get("style") or "").split(";")
                            if x and not x.startswith(("exitX", "exitY", "exitDx", "exitDy", "entryX", "entryY", "entryDx", "entryDy")))
            puntos = (f"exitX=0.5;exitY=1;exitDx=0;exitDy=0;entryX={rel:.4f};entryY=0;entryDx=0;entryDy=0;" if t in ext else
                      f"exitX={rel:.4f};exitY=0;exitDx=0;exitDy=0;entryX=0.5;entryY=1;entryDx=0;entryDy=0;")
            cell.set("style", base + ";" + puntos)

    # -- flujos
    def quitar_flujo(self, de, a):
        de, a = self.ref(de), self.ref(a)
        for el, cell in list(self.f.celdas()):
            if cell.get("edge") == "1" and cell.get("source") == de and cell.get("target") == a:
                hijos = [e for e, c in self.f.celdas() if c.get("parent") == el.get("id")]
                for h in hijos:
                    self.f.root.remove(h)
                self.f.root.remove(el)
                return

    def poner_flujo(self, f):
        de, a = self.ref(f["de"]), self.ref(f["a"])
        mensaje = de in self._externos_ids() or a in self._externos_ids()
        for el, cell in self.f.celdas():
            if cell.get("edge") == "1" and cell.get("source") == de and cell.get("target") == a:
                for e, c in list(self.f.celdas()):  # etiquetas sueltas del flujo: se sustituyen por la etiqueta
                    if c.get("parent") == el.get("id") and c.get("vertex") == "1":
                        self.f.root.remove(e)
                color = None if mensaje else dm._estilo(cell.get("style")).get("strokeColor")
                self.f.poner_etiqueta(el, cell, dm.etiqueta_flujo(f.get("etiqueta", ""), color))
                self.f.poner_datos(el, cell, f, dm.DATOS_FLUJO)
                if mensaje:
                    return
                estilo = dm._estilo(cell.get("style"))
                if bool(f.get("discontinuo")) != (estilo.get("dashed") == "1"):
                    base = ";".join(t for t in (cell.get("style") or "").split(";") if t and not t.startswith("dashed="))
                    cell.set("style", base + (";dashed=1;" if f.get("discontinuo") else ";"))
                if bool(f.get("defecto")) != (estilo.get("startArrow") == "dash"):
                    base = ";".join(t for t in (cell.get("style") or "").split(";")
                                    if t and not t.startswith(("startArrow=", "startFill=", "startSize=")))
                    cell.set("style", base + ";" + (dm.DEFECTO if f.get("defecto") else ""))
                return
        n = 1
        usados = {el.get("id") for el, _ in self.f.celdas()}
        while f"F{n:02d}" in usados:
            n += 1
        estilo = dm.ESTILO_MENSAJE if mensaje else dm.estilo_flujo(f)
        etiqueta = dm.etiqueta_flujo(f.get("etiqueta", ""), None if mensaje else dm._estilo(estilo).get("strokeColor"))
        _, cell = self.f.nueva_celda(f"F{n:02d}", etiqueta, {"style": estilo, "edge": "1", "parent": "1",
                                                                          "source": de, "target": a}, dm.DATOS_FLUJO, f)
        ET.SubElement(cell, "mxGeometry", {"relative": "1", "as": "geometry"})

    # -- ids
    def renombrar_id(self, viejo, nuevo):
        for el, cell in self.f.celdas():
            if el.get("id") == viejo:
                el.set("id", nuevo)
            for k in ("source", "target", "parent"):
                if cell.get(k) == viejo:
                    cell.set(k, nuevo)


def _orden_insercion(nuevos, flujos, dibujados):
    """Primero los que cuelgan de algo ya dibujado; así cada paso nuevo tiene ancla."""
    pendientes, orden, hechos = list(nuevos), [], set(dibujados)
    while pendientes:
        elegido = next((p for p in pendientes if any(f["a"] == p["id"] and f["de"] in hechos for f in flujos)), None) \
            or next((p for p in pendientes if any(f["de"] == p["id"] and f["a"] in hechos for f in flujos)), None) \
            or pendientes[0]
        pendientes.remove(elegido); orden.append(elegido); hechos.add(elegido["id"])
    return orden


def aplicar(editor, nuevo):
    """Lleva el .drawio del editor al proceso `nuevo` cambiando solo lo necesario. Devuelve avisos."""
    avisos = []
    actual = editor.proc
    pa = {p["id"]: p for p in actual["pasos"]}
    pn = {p["id"]: p for p in nuevo["pasos"]}
    # 1. carriles: renombres (mismo conjunto de pasos) y altas
    quitados = [c for c in actual["carriles"] if c not in nuevo["carriles"]]
    anadidos = [c for c in nuevo["carriles"] if c not in actual["carriles"]]
    for c in list(quitados):
        suyos = {p["id"] for p in actual["pasos"] if p["carril"] == c}
        gemelo = next((n for n in anadidos if suyos and {p["id"] for p in nuevo["pasos"] if p["carril"] == n} == suyos), None)
        if gemelo:
            editor.renombrar_carril(c, gemelo)
            quitados.remove(c); anadidos.remove(gemelo)
            for p in actual["pasos"]:
                if p["carril"] == c:
                    p["carril"] = gemelo
    for c in anadidos:
        editor.anadir_carril(c)
    # participantes externos: los quitados se van con sus flujos de mensaje; los nuevos, debajo de todo
    ext_n = list(nuevo.get("externos") or [])
    for e in actual.get("externos") or []:
        if e not in ext_n:
            editor.quitar_externo(e)
    for e in ext_n:
        if e not in (actual.get("externos") or []):
            editor.anadir_externo(e)
    # 2. flujos que desaparecen y pasos que desaparecen
    clave = lambda f: (f["de"], f["a"])
    fn = {clave(f): f for f in nuevo["flujos"]}
    for f in actual["flujos"]:
        if clave(f) not in fn and (f["de"] in pn or f["de"] in ext_n) and (f["a"] in pn or f["a"] in ext_n):
            editor.quitar_flujo(f["de"], f["a"])
    for pid in pa:
        if pid not in pn:
            editor.quitar_paso(pid)
    editor.recargar()
    # 3. pasos que cambian
    for pid, p in pn.items():
        if pid in pa and (p["tipo"], p.get("nombre", ""), p["carril"], dm.datos(p, dm.DATOS_PASO)) != \
                (pa[pid]["tipo"], pa[pid]["nombre"], pa[pid]["carril"], dm.datos(pa[pid], dm.DATOS_PASO)):
            editor.cambiar_paso(pid, p, pa[pid])
            editor.recargar()
    # 4. pasos nuevos, junto a su predecesor
    dibujados = {p["id"] for p in editor.proc["pasos"]}
    for p in _orden_insercion([p for pid, p in pn.items() if pid not in pa], nuevo["flujos"], dibujados):
        pred = next((f["de"] for f in nuevo["flujos"] if f["a"] == p["id"] and f["de"] in dibujados), None)
        suc = next((f["a"] for f in nuevo["flujos"] if f["de"] == p["id"] and f["a"] in dibujados), None)
        editor.anadir_paso(p, pred or suc, 1 if pred else 0)
        dibujados.add(p["id"])
    # 5. flujos nuevos o cambiados
    fa = {clave(f): f for f in actual["flujos"]}
    for k, f in fn.items():
        g = fa.get(k)
        if g is None or any((g.get(c) or "") != (f.get(c) or "") for c in ("etiqueta", "discontinuo", "defecto")) \
                or dm.datos(g, dm.DATOS_FLUJO) != dm.datos(f, dm.DATOS_FLUJO):
            editor.poner_flujo(f)
    editor.recargar()
    # notas: las quitadas y las nuevas (encima de su paso)
    notas_n = [{"paso": n["paso"], "texto": n.get("texto", "")} for n in nuevo.get("notas") or []]
    for n in list(editor.proc.get("notas") or []):
        if n not in notas_n:
            editor.quitar_nota(n)
    for n in notas_n:
        if n not in (editor.proc.get("notas") or []):
            editor.anadir_nota(n)
    editor.reajustar_mensajes()
    editor.recargar()
    editor.contornos()
    # 6. carriles vacíos
    for c in quitados:
        if c in editor.geo["carriles"] and not editor.quitar_carril(c):
            avisos.append(f"el carril «{c}» ya no tiene pasos, pero conserva otras formas: quítalo a mano si sobra")
    # 7. nombre del proceso: la etiqueta del pool si lo hay; si no, el nombre de la página
    if nuevo.get("proceso"):
        if editor.geo.get("pool"):
            el, cell = editor._cell(editor.geo["pool"])
            editor.f.poner_etiqueta(el, cell, nuevo["proceso"])
        elif editor.f.diagram is not None:
            editor.f.diagram.set("name", nuevo["proceso"])
    dm.renombrar_tramos(editor.f, nuevo)   # en tramos, cada página con los pasos que lleva ahora
    return avisos


def recolocar(editor, nuevo, drawio):
    """Vuelve a colocar todo el diagrama (nadie lo ha movido a mano), conservando el estilo de lo que ya existía (si ya
    tenía el aspecto actual; uno de antes pasa al actual). Las páginas del proceso (una, o una por tramo) se sustituyen
    por las nuevas; las demás no se tocan."""
    # lo que alguien retocó (colores…) se conserva; un .drawio de un aspecto de antes (sin la marca aspecto=lamina) pasa al nuevo
    if dm.aspecto_actual(editor.f):
        antes = {el.get("id"): cell.get("style") for el, cell in editor.f.celdas()}
    else:
        antes = {}
    tipos_antes = {p["id"]: p["tipo"] for p in editor.proc["pasos"]}
    carril_estilo = {n: antes.get(g[4]) for n, g in editor.geo["carriles"].items()}
    paginas = _colocar(nuevo, posiciones=False, modo=getattr(editor, "modo", "auto"))
    lados = {pid: lado for _, geo in paginas for pid, lado in geo.get("etiquetas", {}).items()}
    editor.f.poner_paginas(dm.diagramas(paginas))
    tipo_nuevo = {p["id"]: p["tipo"] for p in nuevo["pasos"]}
    for el, cell in editor.f.celdas():
        cid = el.get("id")
        if cid in tipos_antes and tipo_nuevo.get(cid) == tipos_antes[cid] and antes.get(cid):
            # el lado de la etiqueta y el borde de un evento que puede ir en el de una tarea son los nuevos
            contorno = dm._estilo(cell.get("style")).get("outline") if tipo_nuevo[cid] in dm.BORDE else None
            estilo = dm.con_contorno(dm.con_lado(antes[cid], lados.get(cid)), contorno)
            estilo = dm.con_supuesto(estilo, next(p for p in nuevo["pasos"] if p["id"] == cid))
            letra = dm._estilo(estilo).get("fontSize")
            if tipo_nuevo[cid] in dm.TAREAS and letra in ("11", "10", "9"):   # la letra que puso la herramienta, no a mano
                paso = next(p for p in nuevo["pasos"] if p["id"] == cid)
                estilo = estilo.replace(f"fontSize={letra};", f"fontSize={dm.letra_tarea(paso.get('nombre'))};", 1)
            cell.set("style", estilo)
        if cell.get("vertex") == "1" and "swimlane" in (cell.get("style") or "") and carril_estilo.get(cell.get("value")):
            cell.set("style", carril_estilo[cell.get("value")])
    editor.recargar()
    return []


def actualizar(a):
    drawio, png, js = _rutas(a.drawio)
    ed = Editor(drawio)
    if js.exists():
        base = dm.cargar_json(js)
        if dm.comparar(base, ed.proc):
            if not a.forzar:
                print(f"ERROR: {drawio.name} tiene cambios hechos a mano que el análisis aún no recoge.\n"
                      f"Revísalos con: diagrama.py comparar {drawio}\n"
                      "y, cuando el análisis los recoja, acéptalos con --aceptar. (--forzar los pisa.)", file=sys.stderr)
                return CAMBIOS_A_MANO
    else:
        base = _limpio(ed.proc)
    cambios = dm.cargar_json(a.cambios)
    nuevo = cambios if "pasos" in cambios else dm.aplicar_cambios(base, cambios.get("cambios", []))
    if not _informe_validacion(nuevo):
        return 1
    colocacion_antes = base.get("colocacion") or {}
    pedida = getattr(a, "colocacion", "auto")
    automatica = a.recolocar or (colocacion_antes.get("modo") == "automatica"
                                 and colocacion_antes.get("huella") == ed.f.huella())
    if not automatica and ed.f.en_tramos:
        print(f"ERROR: {drawio.name} está en {len(ed.f.hojas)} tramos y alguien los ha colocado a mano en draw.io: no "
              "encajo cambios en tramos colocados a mano sin descolocarlos. Haz el cambio en draw.io y después "
              "«comparar --aceptar», o repite con --recolocar para colocar de nuevo todos los tramos (se pierde lo "
              "colocado a mano).", file=sys.stderr)
        return CAMBIOS_A_MANO
    if automatica:
        ed.modo = pedida if pedida != "auto" else colocacion_antes.get("motor", "auto")
        avisos = recolocar(ed, nuevo, drawio)
    else:
        avisos = aplicar(ed, nuevo)
        avisos.append("se ha respetado la colocación hecha a mano en draw.io; lo nuevo va junto a su paso anterior "
                      "(para recolocar todo el diagrama: --recolocar)")
    # se escribe al lado, se comprueba y solo entonces sustituye al original; si algo falla, el provisional no se queda
    provisional = drawio.with_name(drawio.name + ".tmp")
    try:
        ed.f.guardar(str(provisional))
        comprobado, _, _ = dm.leer(str(provisional))
        dif = dm.comparar(nuevo, comprobado)
        if dif:  # no debería pasar: el dibujo no refleja el proceso pedido; el original queda intacto
            print("ERROR: no he cambiado nada; el resultado no coincidía con el proceso pedido:\n  "
                  + "\n  ".join(t for _, t in dif), file=sys.stderr)
            return 1
        os.replace(provisional, drawio)
    finally:
        provisional.unlink(missing_ok=True)
    for av in avisos:
        print(f"aviso: {av}")
    _escribir_json(nuevo, js, drawio, automatica=automatica,
                   motor=pedida if pedida != "auto" else colocacion_antes.get("motor"))
    cambios_hechos = dm.comparar(base, nuevo)
    print(f"OK {drawio} ({len(cambios_hechos)} cambios)")
    for _, t in cambios_hechos:
        print(f"  - {t}")
    for linea in _tramos(drawio):
        print(linea)
    _listar_supuestos(nuevo)
    return 0 if _imagen(drawio) else 2


# ---------------------------------------------------------------- leer, comparar, png
def leer(a):
    proc, geo, avisos = dm.leer(a.drawio)
    sys.stdout.write(_json_compacto(_limpio(proc, geo if a.posiciones else None)))
    for av in avisos:
        print(f"aviso: {av}", file=sys.stderr)
    return 0


def comparar_con(a):
    """Compara el diagrama con una referencia (el diagrama aprobado), sin tocar nada: una línea por diferencia."""
    import importar
    proc, _, avisos = dm.leer(a.drawio)
    ref, avisos_ref = importar.referencia(a.con, proc.get("proceso"))
    dif = importar.cotejar(proc, ref)
    if a.json:
        print(json.dumps({"diferencias": [{"clase": c, "texto": t} for c, t in dif], "avisos": avisos + avisos_ref},
                         ensure_ascii=False, indent=1))
        return 0
    for av in avisos + avisos_ref:
        print(f"aviso: {av}")
    if not dif:
        print(f"Igual que {pathlib.Path(a.con).name}: los mismos pasos, carriles y flujos.")
    titulos = {"error": "Errores (perfil equivocado, paso o flujo que falta)", "forma": "Diferencias de forma",
               "añadido": "Añadido en el diagrama (de fuentes posteriores o de más)"}
    for clase, titulo in titulos.items():
        lineas = [t for c, t in dif if c == clase]
        if lineas:
            print(f"{titulo}: {len(lineas)}")
            for t in lineas:
                print(f"  - {t}")
    return 0


def importar(a):
    import importar as imp
    proc, avisos = imp.importar(a.fichero)
    destino = pathlib.Path(a.o) if a.o else pathlib.Path(a.fichero).with_suffix(".json")
    if destino.suffix != ".json":
        destino = destino / (pathlib.Path(a.fichero).stem + ".json")
    if destino.exists() and not a.forzar:
        print(f"ERROR: {destino} ya existe; repite con --forzar para reescribirlo.", file=sys.stderr)
        return 1
    destino.parent.mkdir(parents=True, exist_ok=True)
    if "paginas" in proc:
        import pestanas
        pestanas._escribir_libro(proc, destino)
        procs = proc["paginas"]
    else:
        dm.escribir_texto(destino, _json_compacto(proc))
        procs = [proc]
    for av in avisos:
        print(f"aviso: {av}")
    for p in procs:
        err, av = dm.validar(p)
        for e in err + av:
            print(f"aviso: {p['proceso']}: {e}")
    print(f"OK {destino} ({sum(len(p['pasos']) for p in procs)} pasos"
          + (f" en {len(procs)} pestañas" if len(procs) > 1 else "") + "). Repásalo y dibújalo con «crear».")
    return 0


def comparar(a):
    if getattr(a, "con", None):
        return comparar_con(a)
    drawio, png, js = _rutas(a.drawio)
    ed = Editor(drawio)
    base = dm.cargar_json(js) if js.exists() else None
    # los pasos añadidos a mano reciben un código como los demás (ACT-, GW-, EV-)
    renombres = []
    maximo = {}
    for p in (base["pasos"] if base else []) + ed.proc["pasos"]:
        if dm.ID_NUESTRO.match(p["id"]):
            pre, n = p["id"].split("-")
            maximo[pre] = max(maximo.get(pre, 0), int(n))
    for p in ed.proc["pasos"]:
        if not dm.ID_NUESTRO.match(p["id"]):
            pre = dm.PREFIJO[p["tipo"]]
            maximo[pre] = maximo.get(pre, 0) + 1
            nuevo_id = f"{pre}-{maximo[pre]:02d}"
            renombres.append((p["id"], nuevo_id))
    if renombres:
        tipos = {p["id"]: p["tipo"] for p in ed.proc["pasos"]}
        for viejo, nuevo_id in renombres:
            ed.renombrar_id(viejo, nuevo_id)
            el, cell = ed._cell(nuevo_id)
            estilo = cell.get("style") or ""
            if "mxgraph.bpmn" not in estilo and "tipo=" not in estilo:
                # rectángulo, rombo o círculo de draw.io: se le da la forma (y, si es una tarea, la tarjeta) de la skill
                cx, cy = ed.centro(nuevo_id)
                cell.set("style", dm.ESTILO[tipos[viejo]])
                w, h = dm.TAM[tipos[viejo]]
                g = cell.find("mxGeometry"); g.set("width", str(w)); g.set("height", str(h))
                ed.poner_centro(nuevo_id, cx, cy)
                ed.f.poner_etiqueta(el, cell, dm.etiqueta_paso(tipos[viejo], ed.f.etiqueta(el, cell)))
                ed.poner_adorno(nuevo_id, tipos[viejo])
        ed.f.guardar()
        ed.recargar()
    avisos = list(ed.avisos)
    if base is None:
        print(f"No hay {js.name}: no sé qué conocía el análisis. Contenido actual:")
        sys.stdout.write(_json_compacto(_limpio(ed.proc)))
        dif = []
    else:
        dif = dm.comparar(base, ed.proc)
    if a.json:
        print(json.dumps({"diferencias": [t for _, t in dif], "codigos_asignados": dict(renombres), "avisos": avisos,
                          "notas": ed.geo.get("notas", [])},
                         ensure_ascii=False, indent=1))
    else:
        for viejo, nuevo_id in renombres:
            print(f"código asignado: {nuevo_id} (en draw.io era {viejo})")
        if base is not None:
            print("Sin cambios respecto al análisis." if not dif else f"{len(dif)} cambios hechos en draw.io:")
            for _, t in dif:
                print(f"  - {t}")
        for av in avisos:
            print(f"aviso: {av}")
        for n in ed.geo.get("notas", []):
            print(f"nota en el dibujo (sale en el PNG): «{n}»")
    if a.aceptar:
        antes = (base or {}).get("colocacion") or {}
        sigue_auto = antes.get("modo") == "automatica" and antes.get("huella") == ed.f.huella()
        aceptado = dict(ed.proc, tramos=True) if (base or {}).get("tramos") else ed.proc
        # un paso renombrado a mano cambia el nombre de la página de su tramo, y un dato o un flujo, el borde de un evento
        if dm.renombrar_tramos(ed.f, aceptado) | ed.contornos():
            ed.f.guardar()
        _escribir_json(aceptado, js, drawio, automatica=sigue_auto, motor=antes.get("motor"))
        print(f"Aceptado: {js.name} actualizado.")
        return 0 if _imagen(drawio) else 2
    return CAMBIOS_A_MANO if dif else 0


def png(a):
    print(f"OK {a.drawio}")
    return 0 if _imagen(a.drawio, cambiado=False) else 2


def validar(a):
    if _informe_validacion(dm.cargar_json(a.proceso)):
        print("OK: el proceso se puede dibujar")
        return 0
    return 1


def bpmn(a):
    import bpmn_export
    destino = pathlib.Path(a.o) if a.o else pathlib.Path(a.drawio).with_suffix(".bpmn")
    proc, geo, avisos = dm.leer(a.drawio)
    for av in avisos:
        print(f"aviso: {av}")
    bpmn_export.exportar(proc, geo, destino)
    print(f"OK {destino}")
    return 0


CAMBIOS_A_MANO = 3   # código de salida: hay cambios hechos a mano en draw.io que el análisis no recoge


class _SalidaSegura:
    """La salida estándar, que no se cae si quien la lee la cierra antes (`| head`): sin ella, un BrokenPipeError
    a mitad de `crear` dejaba el .drawio escrito y el PNG sin hacer."""

    def __init__(self, flujo):
        self._flujo, self._cerrada = flujo, False

    def write(self, texto):
        if not self._cerrada:
            try:
                return self._flujo.write(texto)
            except (BrokenPipeError, OSError):
                self._cerrada = True
        return len(texto)

    def flush(self):
        if not self._cerrada:
            try:
                self._flujo.flush()
            except (BrokenPipeError, OSError):
                self._cerrada = True

    def __getattr__(self, nombre):
        return getattr(self._flujo, nombre)


def main():
    _salida_utf8()
    sys.stdout = _SalidaSegura(sys.stdout)
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="orden", required=True)
    s = sub.add_parser("crear"); s.add_argument("proceso"); s.add_argument("-o"); s.add_argument("--forzar", action="store_true")
    s.add_argument("--colocacion", choices=COLOCACIONES, default="auto"); s.set_defaults(fn=crear)
    s = sub.add_parser("actualizar"); s.add_argument("drawio"); s.add_argument("cambios"); s.add_argument("--forzar", action="store_true")
    s.add_argument("--recolocar", action="store_true"); s.add_argument("--colocacion", choices=COLOCACIONES, default="auto")
    s.set_defaults(fn=actualizar)
    s = sub.add_parser("leer"); s.add_argument("drawio"); s.add_argument("--posiciones", action="store_true"); s.set_defaults(fn=leer)
    s = sub.add_parser("comparar"); s.add_argument("drawio"); s.add_argument("--aceptar", action="store_true"); s.add_argument("--json", action="store_true")
    s.add_argument("--con", help="una referencia (.json, .drawio, .vsdx o .bpmn): qué cambia respecto a ella"); s.set_defaults(fn=comparar)
    s = sub.add_parser("importar"); s.add_argument("fichero"); s.add_argument("-o"); s.add_argument("--forzar", action="store_true")
    s.set_defaults(fn=importar)
    s = sub.add_parser("png"); s.add_argument("drawio"); s.set_defaults(fn=png)
    s = sub.add_parser("bpmn"); s.add_argument("drawio"); s.add_argument("-o"); s.set_defaults(fn=bpmn)
    s = sub.add_parser("validar"); s.add_argument("proceso"); s.set_defaults(fn=validar)
    a = ap.parse_args()
    import pestanas
    libro = pestanas.es_libro_json(a.proceso) if a.orden in ("crear", "validar") else \
        pestanas.es_libro_drawio(a.drawio) if hasattr(a, "drawio") else False
    if libro:          # un .drawio con una pestaña por fase: la misma orden en cada pestaña
        uno = a.fn
        a.fn = pestanas.leer if a.orden == "leer" else (lambda a: getattr(pestanas, a.orden)(a, uno))
    try:
        sys.exit(a.fn(a))
    except navegador.SinNavegador as e:
        print(str(e), file=sys.stderr); sys.exit(2)
    except (dm.ErrorProceso, RuntimeError, FileNotFoundError, json.JSONDecodeError, ET.ParseError) as e:
        print(f"ERROR: {e}", file=sys.stderr); sys.exit(1)


if __name__ == "__main__":
    main()
