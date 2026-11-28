"""Desplegables, fechas y refreshAfter KEYPRESS como los componentes de Appian (siguiente-version §4.3 y §4.4)."""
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
from entorno import sync_playwright, launch_browser, utf8_stdio

OPCIONES = [f"Opción {i:02d} con un nombre bastante largo" for i in range(1, 13)]


def app():
    multi = {"type": "a!multipleDropdownField", "label": "Varios", "choiceLabels": OPCIONES, "choiceValues": OPCIONES,
             "value": "local!varios", "saveInto": "local!varios"}
    return {"app": {"name": "Desplegables de prueba", "language": "es", "appianVersion": "26.9", "today": "2026-11-28"},
            "site": {"displayName": "Prueba", "home": "inicio", "pages": [{"title": "Inicio", "screen": "inicio"}]},
            "requirements": [{"id": "R1", "text": "Elegir valores como en Appian"}],
            "state": {"local!varios": [], "local!uno": None, "local!estado": [], "local!desde": None, "local!hasta": None,
                      "local!fecha": None, "local!texto": None, "local!enModal": []},
            "screens": [
                {"id": "inicio", "title": "Inicio", "type": "page", "pattern": "P11", "req": ["R1"],
                 "interface": {"type": "a!headerContentLayout", "contents": [
                     {"type": "a!headingField", "text": "Inicio", "headingTag": "H1"},
                     multi,
                     {"type": "a!dropdownField", "label": "Uno", "choiceLabels": ["Alfa", "Beta", "Gamma"],
                      "choiceValues": ["A", "B", "G"], "value": "local!uno", "saveInto": "local!uno"},
                     {"type": "a!multipleDropdownField", "label": "Estado", "$estilo": "filtroUsuario",
                      "choiceLabels": ["Abierto", "Cerrado"], "value": "local!estado", "saveInto": "local!estado"},
                     {"type": "a!dateField", "label": "Fecha registro", "$estilo": "filtroUsuario", "$hasta": "local!hasta",
                      "value": "local!desde", "saveInto": "local!desde"},
                     {"type": "a!dateField", "label": "Fecha", "value": "local!fecha", "saveInto": "local!fecha"},
                     {"type": "a!textField", "label": "Texto", "value": "local!texto", "saveInto": "local!texto",
                      "refreshAfter": "KEYPRESS"},
                     {"type": "a!buttonLayout", "primaryButtons": [
                         {"type": "a!buttonWidget", "label": "Guardar", "style": "SOLID", "disabled": "{isnull(local!texto)}"}],
                      "secondaryButtons": [
                         {"type": "a!buttonWidget", "label": "Abrir modal", "style": "OUTLINE", "$action": {"dialog": "modal"}}]}]}},
                {"id": "modal", "title": "Modal", "type": "dialog", "pattern": "P07", "req": ["R1"],
                 "interface": {"type": "a!formLayout", "titleBar": "Modal", "contents": [
                     {"type": "a!paragraphField", "label": f"Relleno {i}", "value": ""} for i in range(1, 4)] + [
                     dict(multi, label="En modal", value="local!enModal", saveInto="local!enModal")],
                     "buttons": {"type": "a!buttonLayout", "secondaryButtons": [
                         {"type": "a!buttonWidget", "label": "Cerrar", "$action": {"close": True}}]}}}],
            "data": {}}


def main():
    utf8_stdio()
    casos, errores = [], []
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as p:
        carpeta = pathlib.Path(tmp)
        spec, html = carpeta / "app.json", carpeta / "prototipo.html"
        spec.write_text(json.dumps(app(), ensure_ascii=False), encoding="utf-8")
        r = subprocess.run([sys.executable, str(KIT / "scripts/build.py"), str(spec), "-o", str(html)],
                           capture_output=True, encoding="utf-8")
        assert r.returncode == 0, r.stdout + r.stderr
        navegador = launch_browser(p)
        pg = navegador.new_page(viewport={"width": 1100, "height": 800})
        pg.on("pageerror", lambda e: errores.append(str(e)))
        pg.goto(html.as_uri())
        pg.get_by_role("heading", name="Inicio", exact=True).wait_for()
        estado = lambda k: pg.evaluate(f"PROTO.state['{k}']")
        caja = lambda nombre: pg.get_by_role("combobox", name=nombre, exact=True)

        # múltiple: la lista no se cierra al marcar, el campo no crece y «•••» lleva todos los valores
        alto = caja("Varios").bounding_box()["height"]
        caja("Varios").click()
        assert pg.get_by_role("searchbox").count() == 1, "con más de 8 opciones la lista lleva buscador"
        for o in OPCIONES[:5]:
            pg.get_by_role("option", name=o, exact=True).click()
        assert pg.get_by_role("listbox").count() == 1, "la múltiple se cerró al marcar"
        assert estado("local!varios") == OPCIONES[:5]
        assert abs(caja("Varios").bounding_box()["height"] - alto) < 1, "el campo creció con los valores"
        assert pg.locator(".msel-todos").get_attribute("title") == ", ".join(OPCIONES[:5])
        pg.get_by_role("searchbox").fill("12")
        visibles = [o for o in OPCIONES if pg.get_by_role("option", name=o, exact=True).is_visible()]
        assert visibles == [OPCIONES[11]], visibles
        pg.mouse.click(1050, 20)
        assert pg.get_by_role("listbox").count() == 0, "no se cerró al pulsar fuera"
        casos.append("múltiple: marca sin cerrar, altura constante, «•••» con todos, buscador y cierre fuera")

        # única: elegir cierra; la «x» quita el valor
        caja("Uno").click()
        assert pg.get_by_role("searchbox").count() == 0, "con 3 opciones no lleva buscador"
        pg.get_by_role("option", name="Beta", exact=True).click()
        assert estado("local!uno") == "B" and pg.get_by_role("listbox").count() == 0
        pg.get_by_label("Quitar Uno").click()
        assert estado("local!uno") is None
        casos.append("única: elegir cierra la lista y la «x» la vacía")

        # filtro de usuario: etiqueta dentro y «Cualquiera»
        assert caja("Estado").locator(".msel-etq").text_content().strip() == "Estado"
        assert "Cualquiera" in caja("Estado").text_content()
        casos.append("filtro de usuario: etiqueta dentro y «Cualquiera»")

        # rango de fechas: el primer día es el inicio y el segundo el fin
        caja("Fecha registro").click()
        pg.get_by_role("button", name="2026-11-03", exact=True).click()
        pg.get_by_role("button", name="2026-11-20", exact=True).click()
        assert (estado("local!desde"), estado("local!hasta")) == ("2026-11-03", "2026-11-20")
        assert "03/11/2026 – 20/11/2026" in caja("Fecha registro").inner_text()
        casos.append("rango de fechas: inicio y fin en el calendario")

        # fecha simple: se escribe o se elige
        fecha = pg.get_by_label("Fecha", exact=True)
        fecha.fill("5/1/2027"); fecha.press("Tab")
        assert estado("local!fecha") == "2027-01-05"
        pg.get_by_role("button", name="Abrir calendario").click()
        pg.get_by_role("button", name="2027-01-14", exact=True).click()
        assert estado("local!fecha") == "2027-01-14"
        casos.append("fecha: escrita y elegida en el calendario")

        # refreshAfter KEYPRESS: el botón se activa sin salir del campo
        boton = pg.get_by_role("button", name="Guardar", exact=True)
        assert boton.is_disabled()
        pg.get_by_label("Texto", exact=True).press_sequentially("hola")
        pg.wait_for_function("PROTO.state['local!texto'] === 'hola'")
        assert boton.is_enabled()
        assert pg.evaluate("document.activeElement && document.activeElement.getAttribute('aria-label')") == "Texto"
        casos.append("refreshAfter KEYPRESS: guarda al escribir y conserva el foco")

        # dentro de un modal, la lista flota y se ven todas las opciones
        pg.get_by_role("button", name="Abrir modal", exact=True).click()
        caja("En modal").click()
        lista = pg.get_by_role("listbox")
        assert lista.evaluate("e => getComputedStyle(e).position") == "fixed"
        caja_modal = pg.locator(".dlg, [role=dialog]").first.bounding_box()
        ultima = pg.get_by_role("option", name=OPCIONES[-1], exact=True)
        ultima.scroll_into_view_if_needed()
        b = ultima.bounding_box()
        assert b and b["y"] + b["height"] <= 800, "la última opción queda fuera de la ventana"
        assert caja_modal is not None
        casos.append("en un modal: la lista flota sobre la página y se llega a todas las opciones")

        assert not errores, errores
        navegador.close()
    for c in casos:
        print("✓", c)


if __name__ == "__main__":
    main()
