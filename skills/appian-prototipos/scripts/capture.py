#!/usr/bin/env python3
"""
Genera capturas PNG de cada pantalla/estado del prototipo para el documento funcional.

Uso:
  python3 capture.py prototipo.html app.json -o capturas/ [--width 1440] [--height 900] [--viewport] [--solo PAN-02,PAN-04]

- Usa spec.captures si existe; si no, una captura por pantalla en su estado inicial.
- Oculta la barra del prototipo (modo captura).
- Por defecto captura la página completa (formularios largos incluidos). --viewport limita a 1440x900;
  en una captura concreta, "full": false hace lo mismo.
- Escribe capturas/indice.md: cada figura con su pie, su ficha PAN (el 'ref' de la pantalla) y la línea que la enlaza
  en esa ficha de analisis/funcional.md (ruta relativa desde analisis/, con el prototipo en <proyecto>/prototipo/). Con
  -o en <proyecto>/prototipo/capturas/ pone además esa línea bajo el título de la ficha, si no estaba (enlazar).
- --solo: solo las capturas de esas pantallas o vistas (el código de su 'ref', como PAN-02, su id o el nombre de la
  captura, como b1-listado-de-informes), separadas por
  comas; el indice.md que ya hay se fusiona: se sustituyen solo las filas con el mismo «Fichero» y se añaden las nuevas.
  Si alguna no es de ninguna captura, sale con 1 sin capturar nada.
- Informa de errores de JavaScript de la página (si hay alguno, sale con código 1).
Requiere Playwright para Python (pip install playwright) y un navegador: el Chromium de Playwright
(playwright install chromium) o Chrome / Edge ya instalados.
"""
import json, os, re, sys, argparse
sys.dont_write_bytecode = True  # sin __pycache__ en el plugin: no se escribe fuera del proyecto
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from entorno import escribe, utf8_stdio, sync_playwright, launch_browser  # noqa: E402


def ref_de(texto):
    """El código de una ficha («PAN-04») al principio de un ref («PAN-04 · Revisar documentación»), o None."""
    m = re.match(r"\s*([A-Z]+-\d+)", texto or "")
    return m.group(1) if m else None


def elegir(caps, byid, solo):
    """(las capturas de `solo`, los de `solo` que no son de ninguna): una captura se elige por el id de su pantalla, el de
    su vista o el código del ref de la ficha que enseña: el de su vista si tiene uno propio (es otra PAN) y, si no, el de
    su pantalla. Así PAN-02 no elige una vista de su pantalla que es PAN-03. También por su nombre (el fichero que
    enlaza el DF del cliente, que no tiene PAN)."""
    elegidas, usados = [], set()
    for c in caps:
        s = byid.get(c["screen"], {})
        v = next((x for x in s.get("views") or [] if x.get("id") == c.get("view")), None)
        claves = {c["screen"], c.get("view"), c.get("name"), ref_de((v or {}).get("ref") or s.get("ref"))} & set(solo)
        if claves:
            elegidas.append(c)
            usados |= claves
    return elegidas, [x for x in solo if x not in usados]


def fusionar(viejo, nuevo):
    """El índice `nuevo` (con las capturas de ahora) dentro del `viejo`: la cabecera es la nueva; las filas del viejo se
    quedan en su sitio salvo las del mismo «Fichero», que se sustituyen, y las que no estaban van al final."""
    def fichero(linea):
        es_fila = linea.startswith("| ") and not linea.startswith(("| Fichero ", "|---"))
        return linea.split("|")[1].strip() if es_fila else None
    nuevas = {fichero(l): l for l in nuevo.splitlines() if fichero(l)}
    filas = [nuevas.pop(fichero(l), l) for l in viejo.splitlines() if fichero(l)]
    return "\n".join([l for l in nuevo.splitlines() if not fichero(l)] + filas + list(nuevas.values())) + "\n"


def enlazar(funcional, enlaces):
    """Pone en analisis/funcional.md la línea de cada captura bajo el título de su ficha (**PAN-04 — …**), tras las imágenes
    que ya tenga. `enlaces`: [(código de la ficha, ruta desde analisis/, línea «![…](ruta)»)]. La que ya está, por su ruta,
    no se toca. Devuelve (códigos enlazados ahora, códigos sin ficha); solo escribe si enlaza alguna."""
    lineas = funcional.read_text(encoding="utf-8").split("\n")
    imagen = re.compile(r"!\[[^\]]*\]\(([^)]+)\)\s*$")
    puestas, sin_ficha = [], []
    for codigo, ruta, linea in enlaces:
        ini = next((i for i, l in enumerate(lineas) if re.match(rf"\*\*{re.escape(codigo)}\s+—", l)), None)
        if ini is None:
            sin_ficha.append(codigo)
            continue
        fin = next((i for i in range(ini + 1, len(lineas)) if re.match(r"\*\*(~~)?[A-Z]+-\d+|#{1,6} ", lineas[i])), len(lineas))
        ya = [i for i in range(ini + 1, fin) if imagen.match(lineas[i])]
        if ruta in (imagen.match(lineas[i]).group(1) for i in ya):
            continue
        pos = (ya[-1] if ya else ini) + 1
        lineas[pos:pos] = ["", linea] + ([""] if pos < len(lineas) and lineas[pos].strip() else [])
        puestas.append(codigo)
    if puestas:
        escribe(funcional, "\n".join(lineas))
    return list(dict.fromkeys(puestas)), list(dict.fromkeys(sin_ficha))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("html")
    ap.add_argument("spec")
    ap.add_argument("-o", "--out", default="capturas")
    ap.add_argument("--width", type=int, default=1440)
    ap.add_argument("--height", type=int, default=900)
    ap.add_argument("--viewport", action="store_true", help="capturar solo el área visible (por defecto: página completa)")
    ap.add_argument("--solo", help="solo las capturas de estas pantallas o vistas: el código de su ref (PAN-02) o su id, separados "
                                   "por comas, o el nombre de la captura; el indice.md que ya hay se fusiona (se sustituyen las filas del mismo fichero)")
    a = ap.parse_args()
    utf8_stdio()

    spec = json.loads(Path(a.spec).read_text(encoding="utf-8"))
    byid = {s["id"]: s for s in spec["screens"]}
    caps = spec.get("captures") or [{"name": f"{i + 1:02d}-{s['id']}", "screen": s["id"]} for i, s in enumerate(spec["screens"])]
    solo = [x.strip() for x in (a.solo or "").split(",") if x.strip()]
    if solo:
        caps, faltan = elegir(caps, byid, solo)
        if faltan:
            print(f"--solo: {', '.join(faltan)} no es de ninguna captura (el código del ref de una pantalla o vista, como "
                  "PAN-02, o su id); no se captura nada.", file=sys.stderr)
            sys.exit(1)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    errors, enlaces = [], []
    analisis = out.resolve().parent.parent / "analisis"  # <proyecto>/prototipo/capturas → <proyecto>/analisis
    index = [f"# Capturas · {spec.get('app', {}).get('name', '')}", "",
             "«Ficha»: bajo qué ficha PAN de analisis/funcional.md va cada imagen. «Para la ficha»: la línea que capture.py pone debajo de su título.", "",
             "| Fichero | Pie de figura | Ficha | Para la ficha | Patrón | Requisitos |", "|---|---|---|---|---|---|"]
    with sync_playwright() as p:
        b = launch_browser(p)
        pg = b.new_page(viewport={"width": a.width, "height": a.height}, device_scale_factor=1)
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.on("console", lambda m: errors.append(m.text) if (m.type == "error" and "fonts.g" not in m.text + str((m.location or {}).get("url", ""))) or (m.type == "warning" and ("no válida" in m.text or "no encontrad" in m.text)) else None)
        pg.goto(Path(a.html).resolve().as_uri())
        pg.wait_for_function("window.PROTO && window.PROTO.ready")
        try:
            pg.wait_for_load_state("networkidle", timeout=5000)
        except Exception:
            pass
        pg.evaluate("PROTO.setCapture(true)")
        for i, c in enumerate(caps, start=1):
            opts = {k: v for k, v in c.items() if k not in ("name", "screen", "caption")}
            ok = pg.evaluate("([id, o]) => PROTO.show(id, o)", [c["screen"], opts])
            if not ok:
                errors.append(f"captura {c['name']}: pantalla '{c['screen']}' no encontrada")
                continue
            pg.wait_for_timeout(200)
            f = out / f"{c['name']}.png"
            full = c.get("full", not a.viewport)
            if full and pg.locator(".dlg-bg").count():
                # diálogo: la capa es fija al viewport, así que se agranda la ventana hasta que el diálogo quepa entero
                extra = pg.evaluate("() => { const c = [...document.querySelectorAll('.dlg-c')].pop(); return c ? c.scrollHeight - c.clientHeight : 0; }")
                if extra > 0:
                    pg.set_viewport_size({"width": a.width, "height": a.height + extra + 8})
                    pg.wait_for_timeout(150)
                pg.screenshot(path=str(f), full_page=False)
                pg.set_viewport_size({"width": a.width, "height": a.height})
            else:
                pg.screenshot(path=str(f), full_page=full)
            s = byid[c["screen"]]
            v = next((x for x in s.get("views") or [] if x.get("id") == c.get("view")), None)
            bits = []
            if "step" in c:
                bits.append(f"paso {c['step'] + 1}")
            if c.get("view"):
                bits.append(f"vista «{v.get('label', c['view']) if v else c['view']}»")
            if c.get("showValidation"):
                bits.append("validación mostrada")
            if c.get("state"):
                bits.append("datos de ejemplo cargados")
            estado = c.get("caption") or (", ".join(bits) if bits else "inicial")
            titulo = pg.title().rsplit(" · ", 1)[0] or s.get("title", s["id"])
            pie = titulo + ("" if estado == "inicial" else f" ({estado})")  # el número de figura lo pone el documento
            ref = (v or {}).get("ref") or s.get("ref", "—")  # una vista puede ser otra ficha del análisis
            m = re.match(r"\s*([A-Z]+-\d+)\s*·?\s*(.*)", ref)
            ruta = os.path.relpath(f.resolve(), analisis).replace(os.sep, "/")
            alt = f"{m.group(1)} {m.group(2)}".strip() + ("" if estado == "inicial" else f" ({estado})") if m else ""
            enlace = f"`![{alt}]({ruta})`" if m else "—"
            if m:
                enlaces.append((m.group(1), ruta, enlace.strip("`")))
            index.append(f"| {f.name} | {pie} | {ref} | {enlace} | {s.get('pattern', '')} | {', '.join((v or {}).get('req') or s.get('req', []))} |")
            print(f"  ✓ {f}")
        b.close()
    texto = "\n".join(index) + "\n"
    if solo and (out / "indice.md").is_file():   # solo las de ahora: el resto del índice se queda como estaba
        texto = fusionar((out / "indice.md").read_text(encoding="utf-8"), texto)
    escribe(out / "indice.md", texto)
    print(f"OK → {out / 'indice.md'}")
    funcional = analisis / "funcional.md"
    if enlaces and out.resolve().name == "capturas" and funcional.is_file():   # las capturas del proyecto, en sus fichas
        puestas, sin_ficha = enlazar(funcional, enlaces)
        resto = "ya lo estaban" if {c for c, _, _ in enlaces} - set(sin_ficha) else "ninguna"
        print(f"Capturas enlazadas en {funcional}: {', '.join(puestas) or resto}"
              + (f"; sin ficha: {', '.join(sin_ficha)} (su línea, en indice.md)" if sin_ficha else ""))
    if errors:
        print("\nErrores en la página:")
        for e in errors:
            print("  ✗", e)
        sys.exit(1)


if __name__ == "__main__":
    main()
