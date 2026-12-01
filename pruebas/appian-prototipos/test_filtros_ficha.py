"""Filtros en su tarjeta, cabecera del registro, secciones desplegables y diálogo con icono (guía §7.1, §8.1 y §9;
siguiente-version §4.2, §4.4 y §4.5), en el navegador, con los helpers del kit."""
import json
import os
import pathlib
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
PLUGIN = pathlib.Path(os.environ.get("PLUGIN_A_PROBAR") or pathlib.Path(__file__).resolve().parents[2])
KIT = PLUGIN / "skills/appian-prototipos"
sys.path.insert(0, str(KIT / "scripts"))
from entorno import sync_playwright, launch_browser, utf8_stdio  # noqa: E402
from sail_helpers import *  # noqa: E402,F401,F403

FILAS = [{"id": i, "codigo": f"R-{i:02d}", "estado": e} for i, e in enumerate(["Abierta", "Abierta", "En curso", "Cerrada", "Cerrada"], 1)]
PARES = [("local!fEstE", "local!fEst", ["Abierta", "En curso"])]


def app():
    multi = {"type": "a!multipleDropdownField", "label": "Estado", "placeholder": "Todos", "choiceLabels": ["Abierta", "En curso", "Cerrada"],
             "choiceValues": ["Abierta", "En curso", "Cerrada"], "value": "local!fEstE", "saveInto": "local!fEstE"}
    listado = {"id": "listado", "title": "Listado", "type": "page", "pattern": "P01", "req": ["R1"],
               "local": {"local!q": None, **filter_locals(PARES), **collapsible_locals("local!secA", ["local!secB"])},
               "interface": {"type": "a!headerContentLayout", "contents": [
                   page_header("Listado", None, [primary("Nuevo", {"dialog": "nuevo"}, "plus")]),
                   filter_card([multi], PARES),
                   content_card([search_bar("local!q"), grid("data!filas", "and(or(a!isNullOrEmpty(local!fEst), contains(local!fEst, fv!row.estado)), "
                                                              "or(a!isNullOrEmpty(local!q), search(local!q, fv!row.codigo) > 0))",
                                                              [gcol("Código", "{fv!row.codigo}"), gcol("Estado", "{fv!row.estado}")], "Sin filas")]),
                   *record_header(tag("\"Abierta\""), task="Tarea: Revisar", buttons=[secondary("Cancelar", {"set": {"local!q": None}}, "ban")],
                                  blocks=[("Registro", [("Código", "R-01")]), ("Expediente", [("Número", "EXP-1")])], steps=["Alta", "Fin"], active=1),
                   collapsible_section("local!secA", "Sección A", "info-circle", [block_card([data_pairs([("Dato", "Valor A")])])],
                                       actions=[tool_button("Acción de A", {"set": {"local!q": None}}, "pencil")]),
                   collapsible_section("local!secB", "Sección B", "file-text-o", [block_card([data_pairs([("Dato", "Valor B")])])])]}}
    nuevo = dialog("nuevo", "Nuevo registro", [form_block("Datos", "info-circle", [txt("Título", "local!t")], first=True)],
                   bl(primary("Crear", {"close": True})), ["R1"], None, icon="plus", local={"local!t": None})
    return {"app": {"name": "Filtros y ficha", "language": "es", "appianVersion": "26.9", "today": "2026-11-28"},
            "site": {"displayName": "Prueba", "home": "listado", "pages": [{"title": "Listado", "screen": "listado"}]},
            "requirements": [{"id": "R1", "title": "Filtrar y ver la ficha"}], "maps": {"estadoColor": {"*": "#E8E8E8"}},
            "data": {"filas": {"recordType": "R Registro", "rows": FILAS}}, "screens": [listado, nuevo]}


def main():
    utf8_stdio()
    casos, errores = [], []
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as p:
        carpeta = pathlib.Path(tmp)
        spec, html = carpeta / "app.json", carpeta / "prototipo.html"
        spec.write_text(json.dumps(clean(app()), ensure_ascii=False), encoding="utf-8")
        r = subprocess.run([sys.executable, str(KIT / "scripts/build.py"), str(spec), "-o", str(html)], capture_output=True, encoding="utf-8")
        assert r.returncode == 0, r.stdout + r.stderr
        r = subprocess.run([sys.executable, str(KIT / "scripts/validate.py"), str(spec)], capture_output=True, encoding="utf-8")
        assert "sin acción" not in r.stdout and "misma tarjeta" not in r.stdout and "sin icono" not in r.stdout, r.stdout
        casos.append("los helpers no dan avisos: filtros fuera del grid, botones con acción y diálogo con icono")
        navegador = launch_browser(p)
        pg = navegador.new_page(viewport={"width": 1200, "height": 1600})
        pg.on("pageerror", lambda e: errores.append(str(e)))
        pg.goto(html.as_uri())
        pg.wait_for_function("window.PROTO && PROTO.ready")
        filas = lambda: pg.locator("table tbody tr").count()
        estado = lambda k: pg.evaluate(f"PROTO.state['{k}']")

        assert filas() == 3, f"por defecto, solo las abiertas y en curso: {filas()}"
        assert not pg.get_by_role("button", name="Aplicar filtros").is_visible(), "la tarjeta de filtros empieza plegada"
        pg.get_by_text("Filtros", exact=True).first.click()
        assert pg.get_by_role("button", name="Aplicar filtros").is_visible()
        pg.evaluate("PROTO.state['local!fEstE'] = ['Cerrada']")
        pg.evaluate("PROTO.show('listado', {state: {'local!verFiltros': true, 'local!fEstE': ['Cerrada']}})")
        assert filas() == 3, "editar un filtro no filtra hasta aplicarlo"
        pg.get_by_role("button", name="Aplicar filtros").click()
        assert filas() == 2 and estado("local!fEst") == ["Cerrada"], f"«Aplicar filtros»: {filas()}"
        pg.get_by_role("button", name="Limpiar").click()
        assert filas() == 3 and estado("local!fEstE") == ["Abierta", "En curso"], "«Limpiar» vuelve al valor por defecto"
        casos.append("filtros: plegados al entrar, se aplican con «Aplicar filtros» y «Limpiar» vuelve al valor por defecto")

        pg.get_by_placeholder("Buscar").press_sequentially("R-03")
        pg.wait_for_function("PROTO.state['local!q'] === 'R-03'")
        assert filas() == 1, "la búsqueda filtra al escribir"
        casos.append("búsqueda: encima del grid, filtra al escribir")

        assert pg.get_by_text("Valor A").is_visible() and not pg.get_by_text("Valor B").is_visible(), "abierta al entrar, solo la A"
        assert pg.get_by_role("button", name="Acción de A").is_visible()
        pg.get_by_text("Sección A", exact=True).click()
        assert not pg.get_by_text("Valor A").is_visible() and not pg.get_by_role("button", name="Acción de A").is_visible()
        pg.get_by_text("Sección B", exact=True).click()
        assert pg.get_by_text("Valor B").is_visible()
        casos.append("secciones desplegables: la que dice el análisis abierta al entrar; sus acciones, solo con ella abierta")

        assert pg.get_by_text("Tarea: Revisar").is_visible() and pg.get_by_role("button", name="Cancelar").is_visible()
        assert pg.get_by_text("EXP-1").is_visible()
        casos.append("cabecera: estado, tarea y botones en la banda; datos generales en bloques")

        pg.get_by_role("button", name="Nuevo").click()
        assert pg.locator(".dlg .hdr-stamp").count() == 1, "el diálogo lleva el sello con el icono"
        casos.append("diálogo: el icono de su acción en el título")
        assert not errores, errores
        navegador.close()
    for c in casos:
        print("✓", c)


if __name__ == "__main__":
    main()
