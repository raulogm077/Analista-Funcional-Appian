"""Navegador sin conexión para colocar los pasos (motor de carriles de Mermaid) y pintar el .drawio a PNG
(visor de draw.io). Todo va dentro de la skill: el diagrama no sale del equipo.

DIAGRAMAS_SIN_NAVEGADOR=1 simula que no hay navegador (para probar lo que se hace sin él)."""
import os, pathlib, shutil, sys, tempfile

HERE = pathlib.Path(__file__).resolve().parent
ASSETS = HERE.parent / "assets"
MERMAID_JS = ASSETS / "mermaid.min.js"
VIEWER_JS = ASSETS / "drawio" / "viewer-static.min.js"
STENCILS = ASSETS / "drawio" / "stencils"
SIMULAR = "DIAGRAMAS_SIN_NAVEGADOR"
_sin_navegador = None    # el motivo, si en esta orden ya se vio que no hay navegador: no se vuelve a probar
_temporales = {}         # navegador abierto -> su carpeta de temporales


class SinNavegador(Exception):
    pass


def _launch(p):
    """Chromium de Playwright; si no está descargado, Chrome o Edge del sistema. El navegador escribe sus temporales en
    una carpeta propia, que `cerrar` borra entera: a veces deja restos al cerrarse y no deben quedar en el equipo."""
    global _sin_navegador
    errores = []
    temporal = tempfile.mkdtemp(prefix="diagramas-navegador-")
    entorno = {**os.environ, "TMPDIR": temporal, "TEMP": temporal, "TMP": temporal}
    for opts in ({}, {"channel": "chrome"}, {"channel": "msedge"}):
        try:
            b = p.chromium.launch(env=entorno, **opts)
            _temporales[id(b)] = temporal
            return b
        except Exception as e:  # noqa: BLE001 - se prueba el siguiente navegador
            errores.append(f"{opts.get('channel', 'chromium de Playwright')}: {str(e).splitlines()[0]}")
    shutil.rmtree(temporal, ignore_errors=True)
    _sin_navegador = ("No hay navegador disponible. Instala uno de estos:\n  - playwright install chromium\n"
                      "  - o Google Chrome / Microsoft Edge (se usan sin descargar nada más)\nDetalle:\n  " + "\n  ".join(errores))
    raise SinNavegador(_sin_navegador)


def cerrar(b):
    """Cierra el navegador y borra su carpeta de temporales."""
    try:
        b.close()
    finally:
        temporal = _temporales.pop(id(b), None)
        if temporal:
            shutil.rmtree(temporal, ignore_errors=True)


def _playwright():
    if os.environ.get(SIMULAR) == "1":
        raise SinNavegador(f"Sin navegador: {SIMULAR}=1 simula que no hay ninguno (quítalo para usar el que haya).")
    if _sin_navegador:
        raise SinNavegador(_sin_navegador)
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        raise SinNavegador("Falta Playwright para Python: pip install playwright\n"
                           "(con Chrome o Edge instalados no hace falta 'playwright install').")
    return sync_playwright


def _pagina(p, ancho=2400, alto=1400, escala=2, navegador=None):
    """Una página en blanco que no sale del equipo. Sin `navegador`, abre uno."""
    b = navegador or _launch(p)
    pg = b.new_page(device_scale_factor=escala, viewport={"width": ancho, "height": alto})

    def ruta(r):
        u = r.request.url
        if u.startswith(("about:", "data:")):
            return r.continue_()
        if "/stencils/" in u:  # formas BPMN de draw.io, servidas desde la skill
            f = STENCILS / u.split("/stencils/")[-1].split("?")[0]
            if f.is_file():
                return r.fulfill(body=f.read_bytes(), content_type="application/xml")
        r.abort()  # nada más sale del equipo
    pg.route("**/*", ruta)
    pg.set_content("<!doctype html><html><head><meta charset='utf-8'><style>body{margin:0;background:#fff}</style>"
                   "<script>window.DRAW_MATH_URL='';</script></head><body><div id='out'></div></body></html>")
    return b, pg


# ---------------------------------------------------------------- colocación con Mermaid
_ICONOS = r"""
const circ = (r, w) => `<circle cx="18" cy="18" r="${r}" fill="#fff" stroke="#000" stroke-width="${w}"/>`;
const dia = `<path d="M18 2 34 18 18 34 2 18Z" fill="#fff" stroke="#000"/>`;
mermaid.registerIconPacks([{name: 'bpmn', icons: {prefix: 'bpmn', width: 36, height: 36, icons: {
  ev: {body: circ(15, 1.5)}, gw: {body: dia}}}}]);
"""
_JS_COLOCAR = """async (code) => {
  ICONOS
  mermaid.initialize({startOnLoad: false, theme: 'base', securityLevel: 'strict',
    flowchart: {useMaxWidth: false, nodeSpacing: 24, rankSpacing: 30, wrappingWidth: 110, padding: 8}});
  try { await mermaid.parse(code); } catch (e) { return {error: String(e && e.message || e)}; }
  const {svg} = await mermaid.render('m', code);
  const out = document.getElementById('out'); out.innerHTML = svg;
  const nodos = {}, carriles = {}, flujos = [];
  out.querySelectorAll('g.node, g.icon-shape').forEach(g => {
    const m = /flowchart-(n\\d+)-\\d+$/.exec(g.id); if (!m) return;
    const c = new DOMPoint(0, 0).matrixTransform(g.getScreenCTM());
    nodos[m[1]] = [c.x, c.y];
  });
  out.querySelectorAll('g.cluster').forEach(g => {
    const m = /(c\\d+)$/.exec(g.id); if (!m) return;
    const rs = [...g.querySelectorAll('rect')].map(r => r.getBoundingClientRect());
    const x = Math.min(...rs.map(r => r.left)), y = Math.min(...rs.map(r => r.top));
    const r = Math.max(...rs.map(r => r.right)), b = Math.max(...rs.map(r => r.bottom));
    carriles[m[1]] = [x, y, r - x, b - y];
  });
  out.querySelectorAll('path.flowchart-link').forEach(p => {
    const m = /L_(n\\d+)_(n\\d+)_(\\d+)$/.exec(p.id); if (!m) return;
    const ctm = p.getScreenCTM(), pts = [];
    const re = /Q\\s*([-\\d.e]+)[ ,]([-\\d.e]+)/g; let q;
    while ((q = re.exec(p.getAttribute('d')))) { const s = new DOMPoint(+q[1], +q[2]).matrixTransform(ctm); pts.push([s.x, s.y]); }
    flujos.push([m[1], m[2], +m[3], pts]);
  });
  out.innerHTML = '';
  return {nodos, carriles, flujos};
}""".replace("ICONOS", _ICONOS)


def _esc(s):
    return (s or " ").replace('"', "#quot;").replace("\n", " ")


def codigo_mermaid(proc, eventos, puertas):
    """Mermaid (carriles) equivalente al proceso, solo para calcular la colocación."""
    alias = {p["id"]: f"n{i}" for i, p in enumerate(proc["pasos"])}
    lineas = ["swimlane-beta LR"]
    for i, c in enumerate(proc["carriles"]):
        lineas.append(f'  subgraph c{i}["{_esc(c)}"]')
        for p in proc["pasos"]:
            if p["carril"] != c:
                continue
            n = alias[p["id"]]
            if p["tipo"] in eventos:
                lineas.append(f'    {n}@{{ icon: "bpmn:ev", label: "{_esc(p.get("nombre"))}", pos: "b", h: 36 }}')
            elif p["tipo"] in puertas:
                lineas.append(f'    {n}@{{ icon: "bpmn:gw", label: "{_esc(p.get("nombre"))}", pos: "t", h: 36 }}')
            else:
                lineas.append(f'    {n}("{_esc(p.get("nombre"))}")')
        lineas.append("  end")
    for f in proc["flujos"]:
        if f["de"] not in alias or f["a"] not in alias:   # flujo de mensaje con un participante externo
            continue
        flecha = "-.->" if f.get("discontinuo") else "-->"
        eti = f'|"{_esc(f["etiqueta"])}"|' if f.get("etiqueta") else ""
        lineas.append(f"  {alias[f['de']]} {flecha}{eti} {alias[f['a']]}")
    return "\n".join(lineas), alias


def _geometria(proc, res, alias, cabecera, code):
    """La geometría para escribir_drawio a partir de lo que mide el navegador."""
    if "error" in res:
        raise RuntimeError("El motor de colocación no aceptó el proceso:\n" + res["error"] + "\n\n" + code)
    rects = [res["carriles"][f"c{i}"] for i in range(len(proc["carriles"]))]
    x0 = min(r[0] for r in rects); y0 = min(r[1] for r in rects)
    derecha = max(r[0] + r[2] for r in rects)
    geo = {"carriles": {}, "pasos": {}, "flujos": [], "ancho": derecha - x0 + cabecera}
    # carriles apilados sin huecos, en el orden del proceso
    for c, r in zip(proc["carriles"], rects):
        geo["carriles"][c] = (r[1] - y0, r[3])
    for p in proc["pasos"]:
        cx, cy = res["nodos"][alias[p["id"]]]
        geo["pasos"][p["id"]] = (cx - x0 + cabecera, cy - y0)
    # los puntos de paso se quedan dentro de los carriles (el motor a veces rodea el diagrama por fuera)
    alto = max(y + h for y, h in geo["carriles"].values())
    dentro = lambda x, y: (min(max(x - x0 + cabecera, cabecera + 6), geo["ancho"] - 6), min(max(y - y0, 6), alto - 6))
    puntos = {}
    for de, a, _, pts in sorted(res["flujos"], key=lambda f: f[2]):
        puntos.setdefault((de, a), []).append([dentro(x, y) for x, y in pts])
    for f in proc["flujos"]:
        lista = puntos.get((alias.get(f["de"]), alias.get(f["a"])), [])
        geo["flujos"].append(lista.pop(0) if lista else [])
    return geo


def colocar_varios(procs, eventos, puertas, cabecera):
    """Geometría de cada proceso (carriles, centros de los pasos y puntos de cada flujo), en una sola sesión del
    navegador."""
    sp = _playwright()
    with sp() as p:
        b, pg = _pagina(p, ancho=3000, alto=2000, escala=1)
        try:
            pg.add_script_tag(content=MERMAID_JS.read_text(encoding="utf-8"))
            geos = []
            for proc in procs:
                code, alias = codigo_mermaid(proc, eventos, puertas)
                geos.append(_geometria(proc, pg.evaluate(_JS_COLOCAR, code), alias, cabecera, code))
            return geos
        finally:
            cerrar(b)


def colocar(proc, eventos, puertas, cabecera):
    return colocar_varios([proc], eventos, puertas, cabecera)[0]


# ---------------------------------------------------------------- PNG con el visor de draw.io
_JS_PINTAR = """(xml) => new Promise(ok => {
  const out = document.getElementById('out');
  const div = document.createElement('div'); out.appendChild(div);
  const graph = new Graph(div);
  graph.setEnabled(false); graph.foldingEnabled = false;
  const node = mxUtils.parseXml(xml).documentElement;
  new mxCodec(node.ownerDocument).decode(node, graph.getModel());
  const b = graph.getGraphBounds();
  graph.view.setTranslate(-b.x + 12, -b.y + 12);
  div.style.width = Math.ceil(b.width + 24) + 'px'; div.style.height = Math.ceil(b.height + 24) + 'px';
  setTimeout(() => ok({ancho: b.width, alto: b.height}), 400);
})"""


# Chrome no captura bien una imagen de más de unos 16.384 px de lado: la corta y repite el principio. Por encima de
# este límite, el PNG se pinta con menos escala, entero.
LADO_MAXIMO = 16000


def escala_que_cabe(escala, ancho, alto):
    """La escala del PNG para que ningún lado pase de LADO_MAXIMO píxeles (dos decimales, hacia abajo)."""
    lado = max(ancho, alto) + 24
    return escala if lado * escala <= LADO_MAXIMO else int(LADO_MAXIMO / lado * 100) / 100


def pintar_pngs(trabajos):
    """[(xml del modelo, destino, escala)]: el PNG de cada uno, en una sola sesión del navegador. Un diagrama muy grande
    sale con menos escala (escala_que_cabe), para que salga entero."""
    sp = _playwright()
    visor = VIEWER_JS.read_text(encoding="utf-8")
    with sp() as p:
        b = _launch(p)
        try:
            res, paginas = [], {}      # una página por escala, con el visor ya cargado

            def pintar(xml_modelo, escala):
                if escala not in paginas:
                    paginas[escala] = _pagina(p, escala=escala, navegador=b)[1]
                    paginas[escala].add_script_tag(content=visor)
                pg = paginas[escala]
                pg.evaluate("() => { document.getElementById('out').innerHTML = ''; }")
                return pg, pg.evaluate(_JS_PINTAR, xml_modelo)

            for xml_modelo, destino, escala in trabajos:
                pg, medida = pintar(xml_modelo, escala)
                cabe = escala_que_cabe(escala, medida["ancho"], medida["alto"])
                if cabe != escala:
                    pg, medida = pintar(xml_modelo, cabe)
                res.append(medida)
                pg.locator("#out > div").screenshot(path=str(destino))
            return res
        finally:
            cerrar(b)


def pintar_png(xml_modelo, destino, escala=2):
    return pintar_pngs([(xml_modelo, destino, escala)])[0]


_JS_SVG = """() => {
  const div = document.querySelector('#out > div'), svg = div.querySelector('svg').cloneNode(true);
  const w = div.style.width, h = div.style.height;
  svg.setAttribute('width', w); svg.setAttribute('height', h);
  svg.setAttribute('viewBox', '0 0 ' + parseFloat(w) + ' ' + parseFloat(h));
  svg.removeAttribute('style');
  const fondo = document.createElementNS('http://www.w3.org/2000/svg', 'rect');
  fondo.setAttribute('width', '100%'); fondo.setAttribute('height', '100%'); fondo.setAttribute('fill', '#ffffff');
  svg.insertBefore(fondo, svg.firstChild);
  return new XMLSerializer().serializeToString(svg);
}"""


def pintar_svg(xml_modelo, destino):
    """El diagrama en SVG, para abrirlo aparte (en el navegador) y ampliarlo sin perder nitidez."""
    sp = _playwright()
    with sp() as p:
        b, pg = _pagina(p, escala=1)
        try:
            pg.add_script_tag(content=VIEWER_JS.read_text(encoding="utf-8"))
            res = pg.evaluate(_JS_PINTAR, xml_modelo)
            cabecera = '<?xml version="1.0" encoding="UTF-8"?>' + chr(10)
            with open(destino, "w", encoding="utf-8", newline="\n") as f:
                f.write(cabecera + pg.evaluate(_JS_SVG))
            return res
        finally:
            cerrar(b)


# ---------------------------------------------------------------- recorte de cada actividad
_JS_CELDAS = """(xml) => new Promise(ok => {
  const out = document.getElementById('out'); out.innerHTML = '';
  const div = document.createElement('div'); out.appendChild(div);
  const graph = new Graph(div);
  graph.setEnabled(false); graph.foldingEnabled = false;
  const node = mxUtils.parseXml(xml).documentElement;
  new mxCodec(node.ownerDocument).decode(node, graph.getModel());
  const b = graph.getGraphBounds();
  graph.view.setTranslate(-b.x + 12, -b.y + 12);
  div.style.width = Math.ceil(b.width + 24) + 'px'; div.style.height = Math.ceil(b.height + 24) + 'px';
  setTimeout(() => {
    const r = div.getBoundingClientRect(), cs = [];
    for (const id in graph.model.cells) {
      const c = graph.model.cells[id];
      if (!graph.model.isVertex(c)) continue;
      const s = graph.view.getState(c); if (!s) continue;
      cs.push({id, label: String(graph.convertValueToString(c) || ''), style: c.style || '',
               x: r.left + window.scrollX + s.x, y: r.top + window.scrollY + s.y, w: s.width, h: s.height});
    }
    window.__solo = (ids) => graph.view.states.visit((k, st) => {
      const ver = !ids || ids.includes(st.cell.id);
      for (const x of [st.shape, st.text]) if (x && x.node) x.node.style.visibility = ver ? '' : 'hidden';
    });
    ok(cs);
  }, 400);
})"""


def pegadas(f, formas, tolerancia=4):
    """Las formas que se montan sobre `f` sin contenerla (las etiquetas y chips de una actividad: su rol, su paso, un
    icono); los carriles y los contenedores, que la contienen entera, no."""
    out = []
    for o in formas:
        if o["id"] == f["id"]:
            continue
        cruza = (o["x"] < f["x"] + f["w"] + tolerancia and o["x"] + o["w"] > f["x"] - tolerancia
                 and o["y"] < f["y"] + f["h"] + tolerancia and o["y"] + o["h"] > f["y"] - tolerancia)
        contiene = (o["x"] <= f["x"] and o["y"] <= f["y"] and o["x"] + o["w"] >= f["x"] + f["w"]
                    and o["y"] + o["h"] >= f["y"] + f["h"])
        if cruza and not contiene and o["w"] * o["h"] < 2 * f["w"] * f["h"]:
            out.append(o)
    return out


def recortar_celdas(xml_modelo, elegir, margen=8, escala=2):
    """Pinta la página con el visor de draw.io y guarda un PNG por cada forma que diga `elegir`: recibe las formas
    pintadas ([{id, label, style, x, y, w, h}]) y devuelve [(forma, destino)]. Cada recorte lleva la forma y las que se
    montan sobre ella (`pegadas`), sin las flechas ni el resto. Devuelve esa misma lista."""
    sp = _playwright()
    with sp() as p:
        b, pg = _pagina(p, escala=escala)
        try:
            pg.add_script_tag(content=VIEWER_JS.read_text(encoding="utf-8"))
            formas = pg.evaluate(_JS_CELDAS, xml_modelo)
            hechos = elegir(formas)
            for f, destino in hechos:   # con sus chips, sin las flechas ni las demás formas
                grupo = [f] + pegadas(f, formas)
                x0, y0 = min(o["x"] for o in grupo), min(o["y"] for o in grupo)
                x1, y1 = max(o["x"] + o["w"] for o in grupo), max(o["y"] + o["h"] for o in grupo)
                pg.evaluate("(ids) => window.__solo(ids)", [o["id"] for o in grupo])
                pg.screenshot(path=str(destino), full_page=True,
                              clip={"x": max(0, x0 - margen), "y": max(0, y0 - margen),
                                    "width": x1 - x0 + 2 * margen, "height": y1 - y0 + 2 * margen})
            return hechos
        finally:
            cerrar(b)
