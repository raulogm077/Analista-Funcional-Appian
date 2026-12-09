#!/usr/bin/env python3
"""Prueba de la skill de diagramas de principio a fin, en una carpeta temporal.

Crea el ejemplo, lo cambia, simula una edición a mano en draw.io (también guardada comprimida),
la compara y la acepta, vuelve a cambiarlo respetando lo movido a mano, exporta BPMN 2.0 y
comprueba los errores de validación. Con el segundo ejemplo comprueba que nada se pisa, el lado de las
etiquetas, los tipos de inicio y tarea, el flujo por defecto, los participantes externos, las notas y el
ancho del PNG. Comprueba también lo que se hace sin navegador, un proceso que no cabe en una página (tramos), que la
colocación por capas no dibuje conexiones falsas ni deje las etiquetas pegadas a la flecha, que la etiqueta de cada
salida de una puerta vaya sobre un tramo suyo (también en 1.170 procesos al azar), que la línea de una nota no cruce la
etiqueta de su paso, que ninguna etiqueta de flujo pise nada (con navegador, colocado con draw.io, y sin él), el temporizador que
interrumpe, los avisos sin capa, el error suelto en BPMN, el aspecto de las tarjetas y la cuadrícula (y que los .drawio de
antes se sigan leyendo) y las salidas de una puerta en abanico, sin cruzarse.
Sale con 0 si todo va bien (tarda unos tres minutos).

  python3 pruebas/appian-diagramas-bpmn/selftest.py
  DIAGRAMAS_SIN_NAVEGADOR=1 python3 pruebas/appian-diagramas-bpmn/selftest.py   # solo lo que no necesita navegador

Prueba la skill de $PLUGIN_A_PROBAR/skills/appian-diagramas-bpmn (por defecto, la de este repositorio) con los
procesos de ejemplo de datos/."""
import base64, json, os, pathlib, re, shutil, subprocess, sys, tempfile, urllib.parse, zlib
import xml.etree.ElementTree as ET
from struct import unpack

sys.dont_write_bytecode = True  # importa los módulos de la skill: sin __pycache__ en el plugin
AQUI = pathlib.Path(__file__).resolve().parent
PLUGIN = pathlib.Path(os.environ.get("PLUGIN_A_PROBAR") or AQUI.parents[1]).resolve()
SCRIPTS = PLUGIN / "skills" / "appian-diagramas-bpmn" / "scripts"
CLI = [sys.executable, str(SCRIPTS / "diagrama.py")]
EJEMPLO = AQUI / "datos" / "solicitud.json"
PEDIDO = AQUI / "datos" / "pedido.json"
SIN_NAVEGADOR = os.environ.get("DIAGRAMAS_SIN_NAVEGADOR") == "1"   # el propio selftest, sin navegador
ANCHO_PAGINA = 1600     # lo que se lee en una página vertical
ANCHO_PNG = 3300        # el PNG, a doble resolución como mucho
fallos = []


def entorno(sin_navegador=False, temporales=None):
    """El entorno de una orden: sin navegador (DIAGRAMAS_SIN_NAVEGADOR=1) y con la carpeta temporal que se diga."""
    env = dict(os.environ)
    if sin_navegador:
        env["DIAGRAMAS_SIN_NAVEGADOR"] = "1"
    if temporales:
        env.update(TMPDIR=str(temporales), TEMP=str(temporales), TMP=str(temporales))
    return env


def run(*args, esperado=0, env=None):
    r = subprocess.run(CLI + [str(a) for a in args], capture_output=True, text=True, encoding="utf-8", env=env)
    if r.returncode == 2 and esperado != 2:
        print(r.stdout + r.stderr); sys.exit(2)
    if r.returncode != esperado:
        fallos.append(f"{' '.join(map(str, args[:1]))}: salida {r.returncode} (esperaba {esperado})\n{r.stdout}{r.stderr}")
    return r.stdout + r.stderr


def check(cond, texto):
    print(("OK   " if cond else "FALLO ") + texto)
    if not cond:
        fallos.append(texto)


def celdas(ruta):
    root = ET.parse(ruta).getroot().find("diagram/mxGraphModel/root")
    return root, {c.get("id"): c for c in root}


# ---------------------------------------------------------------- datos de Appian y notas
NS_BPMN = {"bpmn": "http://www.omg.org/spec/BPMN/20100524/MODEL", "bpmndi": "http://www.omg.org/spec/BPMN/20100524/DI",
           "di": "http://www.omg.org/spec/DD/20100524/DI"}
XSI_TYPE = "{http://www.w3.org/2001/XMLSchema-instance}type"


def datos_de_appian(tmp):
    """Los datos de Appian (nodo, temporizador, proceso llamado y condición) y el evento de error de borde pasan por
    crear, leer, bpmn, actualizar (colocación automática y a mano) y comparar --aceptar sin perderse."""
    import drawio_modelo as dm
    ns = NS_BPMN
    origen = AQUI / "datos" / "semantico.json"   # un proceso con datos de Appian, como los que dibuja ingeniería inversa
    base = json.loads(origen.read_text(encoding="utf-8"))
    d = tmp / "Carpeta con espacios" / "Gestión app" / "semántico.drawio"
    run("crear", origen, "-o", d)
    proc = dm.leer(str(d))[0]
    paso = {p["id"]: p for p in proc["pasos"]}
    cond = {(f["de"], f["a"]): f.get("condicion") for f in proc["flujos"]}
    check(paso["EV-01"].get("nodo") == "1" and paso["ACT-02"].get("nodo") == "4" and cond[("GW-01", "ACT-02")] == "pv!ok"
          and paso["EV-02"]["tipo"] == "error" and dm.comparar(base, proc) == [],
          "datos de Appian: leer() devuelve nodo, condicion y el evento de error")
    leido = json.loads(run("leer", d).split("\naviso")[0])
    check(dm.comparar(base, leido) == [] and any(f.get("condicion") == "pv!ok" for f in leido["flujos"]),
          "datos de Appian: la orden leer los devuelve")
    obj = next((e for e in ET.parse(d).getroot().iter("object") if e.get("id") == "EV-01"), None)
    check(obj is not None and obj.get("nodo") == "1" and obj.find("mxCell") is not None and obj.find("mxCell").get("id") is None,
          "datos de Appian: en el .drawio son atributos de un <object> que envuelve la celda («Editar datos»)")
    # BPMN 2.0
    bpmn = d.with_suffix(".bpmn")
    run("bpmn", d)
    primero = bpmn.read_bytes()
    run("bpmn", d)
    check(bpmn.read_bytes() == primero, "bpmn: dos exportaciones iguales")
    b = ET.fromstring(primero)
    pr = b.find("bpmn:process", ns)
    inicio = pr.find("bpmn:startEvent[@id='EV-01']", ns)
    check([c.tag.split("}")[1] for c in inicio] == ["documentation", "outgoing"] and inicio[0].text == "nodo 1",
          "bpmn: «nodo 1» en la documentación del inicio, y los hijos en el orden del esquema")
    si = pr.find("bpmn:sequenceFlow[@name='Sí']/bpmn:conditionExpression", ns)
    check(si is not None and si.text == "pv!ok" and si.get(XSI_TYPE) == "bpmn:tFormalExpression",
          "bpmn: condición «pv!ok» con su xsi:type en el flujo «Sí»")
    check(pr.find("bpmn:exclusiveGateway[@id='GW-01']", ns).get("default") == pr.find("bpmn:sequenceFlow[@name='No']", ns).get("id"),
          "bpmn: flujo por defecto en la puerta")
    guardar = pr.find("bpmn:serviceTask[@name='Guardar']", ns).get("id")
    err = [e for e in pr.findall("bpmn:boundaryEvent", ns) if e.find("bpmn:errorEventDefinition", ns) is not None]
    check(len(err) == 1 and err[0].get("attachedToRef") == guardar and err[0].get("cancelActivity") == "true",
          "bpmn: evento de error en el borde de «Guardar», que interrumpe")
    nodos = [e.get("id") for e in pr if e.tag.split("}")[1] not in ("laneSet", "sequenceFlow", "textAnnotation", "association")]
    carriles = [e.get("id") for e in pr.iter(f"{{{ns['bpmn']}}}lane")]
    formas = [e.get("bpmnElement") for e in b.iter(f"{{{ns['bpmndi']}}}BPMNShape")]
    puntos = {e.get("bpmnElement"): len(e.findall("di:waypoint", ns)) for e in b.iter(f"{{{ns['bpmndi']}}}BPMNEdge")}
    check(len(nodos) == 7 and all(formas.count(i) == 1 for i in nodos + carriles)
          and all(puntos.get(f.get("id"), 0) >= 2 for f in pr.findall("bpmn:sequenceFlow", ns)),
          "bpmn: un BPMNShape por nodo y carril y un BPMNEdge con dos o más puntos por flujo")
    # actualizar con la colocación automática: claves nuevas, cambiadas y quitadas
    expresion = 'pv!ok and\n  pv!importe < 1000 & "sí"'
    (tmp / "d1.json").write_text(json.dumps({"cambios": [
        {"poner": {"id": "EV-01", "tipo": "inicio_temporizador", "nombre": "Cada día a las 08:00",
                   "temporizador": "R/2026-10-05T08:00:00+02:00/P1D"}},
        {"poner": {"id": "EV-05", "tipo": "temporizador", "carril": "Revisores", "nombre": "Diez días", "temporizador": "P10D"}},
        {"poner": {"id": "EV-06", "tipo": "fin", "carril": "Revisores", "nombre": "Plazo vencido"}},
        {"flujo": {"de": "ACT-01", "a": "EV-05", "discontinuo": True}}, {"flujo": {"de": "EV-05", "a": "EV-06"}},
        {"poner": {"id": "ACT-03", "tipo": "llamada", "carril": "Aplicación", "nombre": "Notificar", "nodo": "7",
                   "proceso_llamado": "Notificación de resolución"}},
        {"quitar_flujo": {"de": "ACT-02", "a": "EV-03"}}, {"flujo": {"de": "ACT-02", "a": "ACT-03"}},
        {"flujo": {"de": "ACT-03", "a": "EV-03"}},
        {"flujo": {"de": "GW-01", "a": "ACT-02", "condicion": expresion}},
        {"poner": {"id": "ACT-01", "nodo": ""}}]}, ensure_ascii=False), encoding="utf-8")
    run("actualizar", d, tmp / "d1.json")
    paso = {p["id"]: p for p in dm.leer(str(d))[0]["pasos"]}
    cond = {(f["de"], f["a"]): f.get("condicion") for f in dm.leer(str(d))[0]["flujos"]}
    check(paso["EV-01"].get("temporizador") == "R/2026-10-05T08:00:00+02:00/P1D" and paso["EV-05"].get("temporizador") == "P10D"
          and paso["ACT-03"].get("proceso_llamado") == "Notificación de resolución" and "nodo" not in paso["ACT-01"]
          and cond[("GW-01", "ACT-02")] == expresion and run("comparar", d).startswith("Sin cambios"),
          "actualizar (automática): pone, cambia y quita datos de Appian, también con < & \" y saltos de línea")
    check(not conexiones_falsas(d) and not retornos_solapados(d) and not eventos_borde_en_ruta(d),
          "actualizar (automática): separa ida/vuelta y despeja el evento de borde de la ruta Guardar → Notificar")
    run("bpmn", d)
    pr = ET.parse(bpmn).getroot().find("bpmn:process", ns)
    ciclo = pr.find("bpmn:startEvent[@id='EV-01']/bpmn:timerEventDefinition/bpmn:timeCycle", ns)
    plazo = pr.find("bpmn:boundaryEvent[@id='EV-05']", ns)
    duracion = plazo.find("bpmn:timerEventDefinition/bpmn:timeDuration", ns) if plazo is not None else None
    llamada = pr.find("bpmn:callActivity[@id='ACT-03']", ns)
    si = pr.find("bpmn:sequenceFlow[@name='Sí']/bpmn:conditionExpression", ns)
    check(ciclo is not None and ciclo.text == "R/2026-10-05T08:00:00+02:00/P1D" and ciclo.get(XSI_TYPE) == "bpmn:tFormalExpression"
          and duracion is not None and duracion.text == "P10D" and plazo.get("cancelActivity") == "false"
          and llamada is not None and llamada.get("calledElement") == "Notificación_de_resolución"
          and si is not None and si.text == expresion and pr.find("bpmn:userTask[@id='ACT-01']/bpmn:documentation", ns) is None,
          "bpmn: temporizador (timeCycle o timeDuration), proceso llamado, condición con < & \" y el plazo sin interrumpir")
    # en draw.io se cambia un dato («Editar datos») y se mueve una forma; comparar lo lista y --aceptar no pierde nada
    t = ET.parse(d)
    obj = next(e for e in t.getroot().iter("object") if e.get("id") == "ACT-02")
    obj.set("nodo", "40")
    g = obj.find("mxCell/mxGeometry"); g.set("y", str(float(g.get("y")) + 10))
    t.write(d, encoding="utf-8")
    check("ACT-02: nodo «4» → «40»" in run("comparar", d, esperado=3), "comparar: lista un dato de Appian cambiado en draw.io")
    run("comparar", d, "--aceptar")
    g = json.loads(d.with_suffix(".json").read_text(encoding="utf-8"))
    paso = {p["id"]: p for p in g["pasos"]}
    check(g["colocacion"]["modo"] == "manual" and paso["ACT-02"].get("nodo") == "40" and paso["EV-01"].get("nodo") == "1"
          and paso["EV-05"].get("temporizador") == "P10D" and paso["ACT-03"].get("proceso_llamado") == "Notificación de resolución"
          and any(f.get("condicion") == expresion for f in g["flujos"]),
          "comparar --aceptar: no pierde nodo, temporizador, proceso_llamado ni condicion")
    proc_manual, geo_manual, _ = dm.leer(str(d))
    rutas_manuales = {(f["de"], f["a"]): tuple(pts) for f, pts in zip(proc_manual["flujos"], geo_manual["flujos"])}
    centro_manual = geo_manual["pasos"]["ACT-02"]
    # actualizar con la colocación hecha a mano: celdas que pasan a llevar datos, datos que se quitan y pasos nuevos
    (tmp / "d2.json").write_text(json.dumps({"cambios": [
        {"poner": {"id": "ACT-01", "nodo": "2"}},
        {"poner": {"id": "ACT-03", "proceso_llamado": "Aviso de resolución"}},
        {"flujo": {"de": "ACT-02", "a": "ACT-03", "condicion": "pv!avisar"}},
        {"flujo": {"de": "GW-01", "a": "ACT-02", "condicion": ""}},
        {"poner": {"id": "ACT-04", "tipo": "script", "carril": "Aplicación", "nombre": "Calcular plazo", "nodo": "8"}},
        {"quitar_flujo": {"de": "ACT-03", "a": "EV-03"}}, {"flujo": {"de": "ACT-03", "a": "ACT-04"}},
        {"flujo": {"de": "ACT-04", "a": "EV-03", "condicion": "pv!plazo <> null"}}]}, ensure_ascii=False), encoding="utf-8")
    out = run("actualizar", d, tmp / "d2.json")
    proc = dm.leer(str(d))[0]
    paso = {p["id"]: p for p in proc["pasos"]}
    cond = {(f["de"], f["a"]): f.get("condicion") for f in proc["flujos"]}
    check("se ha respetado la colocación" in out and run("comparar", d).startswith("Sin cambios")
          and paso["ACT-01"].get("nodo") == "2" and paso["ACT-04"].get("nodo") == "8" and paso["ACT-02"].get("nodo") == "40"
          and paso["ACT-03"].get("proceso_llamado") == "Aviso de resolución" and cond[("ACT-02", "ACT-03")] == "pv!avisar"
          and cond[("GW-01", "ACT-02")] is None and cond[("ACT-04", "EV-03")] == "pv!plazo <> null",
          "actualizar (a mano): pone, cambia y quita datos de Appian en celdas que los tenían o no")
    proc_final, geo_final, _ = dm.leer(str(d))
    rutas_finales = {(f["de"], f["a"]): tuple(pts) for f, pts in zip(proc_final["flujos"], geo_final["flujos"])}
    check(all(rutas_finales.get(k) == rutas_manuales.get(k) for k in (("ACT-01", "GW-01"), ("GW-01", "ACT-01"),
                                                                       ("ACT-02", "ACT-03")))
          and geo_final["pasos"]["ACT-02"] == centro_manual,
          "actualizar (a mano): conserva rutas y posición editadas sin volver a recolocar")
    # validar: un evento de error tiene que ir en el borde de su tarea
    suelto = json.loads(origen.read_text(encoding="utf-8"))
    for f in suelto["flujos"]:
        f.pop("discontinuo", None)
    (tmp / "suelto.json").write_text(json.dumps(suelto, ensure_ascii=False), encoding="utf-8")
    check("EV-02: un evento de error va en el borde" in run("validar", tmp / "suelto.json"),
          "validar: avisa de un evento de error que no está en el borde de una tarea")


PLAZOS = {"proceso": "Plazos", "carriles": ["Técnico", "Aplicación"],
          "pasos": [{"id": "EV-01", "tipo": "inicio", "carril": "Técnico", "nombre": "Solicitud recibida"},
                    {"id": "ACT-01", "tipo": "tarea", "carril": "Técnico", "nombre": "Revisar"},
                    {"id": "EV-02", "tipo": "temporizador", "carril": "Técnico", "nombre": "Cinco días", "temporizador": "P5D",
                     "interrumpe": True},
                    {"id": "ACT-02", "tipo": "sistema", "carril": "Aplicación", "nombre": "Reclamar"},
                    {"id": "EV-03", "tipo": "temporizador", "carril": "Aplicación", "nombre": "Diez días"},
                    {"id": "EV-04", "tipo": "fin", "carril": "Técnico", "nombre": "Revisada"},
                    {"id": "EV-05", "tipo": "fin", "carril": "Aplicación", "nombre": "Reclamada"},
                    {"id": "EV-06", "tipo": "fin", "carril": "Aplicación", "nombre": "Vencida"}],
          "flujos": [{"de": "EV-01", "a": "ACT-01"}, {"de": "ACT-01", "a": "EV-04"},
                     {"de": "ACT-01", "a": "EV-02", "discontinuo": True}, {"de": "EV-02", "a": "ACT-02"},
                     {"de": "ACT-02", "a": "EV-05"}, {"de": "ACT-02", "a": "EV-03", "discontinuo": True},
                     {"de": "EV-03", "a": "EV-06"}]}


def interrumpe(tmp):
    """T8: «"interrumpe": true» en un temporizador unido a su tarea va y vuelve: crear lo dibuja con el borde de un evento
    que interrumpe (continuo) y el que no, con el de uno que no (discontinuo); leer lo devuelve; el BPMN lleva
    cancelActivity; actualizar lo pone y lo quita (colocación automática y a mano) y cambia el borde; comparar ve que
    se quita en draw.io; validar avisa si va en otro tipo."""
    import drawio_modelo as dm
    sin = entorno(sin_navegador=True)
    origen = tmp / "plazos.json"
    origen.write_text(json.dumps(PLAZOS, ensure_ascii=False), encoding="utf-8")
    d = tmp / "plazos" / "plazos.drawio"
    run("crear", origen, "-o", d, esperado=2, env=sin)

    def estado():
        leido = json.loads(run("leer", d).split("\naviso")[0])
        paso = {p["id"]: p for p in leido["pasos"]}
        _, c = celdas(d)
        borde = {i: dm._estilo((c[i] if c[i].tag == "mxCell" else c[i].find("mxCell")).get("style")).get("outline")
                 for i in ("EV-02", "EV-03")}
        return paso, borde, leido
    paso, borde, leido = estado()
    check(paso["EV-02"].get("interrumpe") is True and "interrumpe" not in paso["EV-03"] and dm.comparar(PLAZOS, leido) == []
          and borde == {"EV-02": "boundInt", "EV-03": "boundNonint"},
          f"interrumpe: crear y leer lo conservan (true, no «True») y el borde es el de interrumpir o no ({borde})")
    run("bpmn", d)
    pr = ET.parse(d.with_suffix(".bpmn")).getroot().find("bpmn:process", NS_BPMN)
    cancela = {e.get("id"): e.get("cancelActivity") for e in pr.findall("bpmn:boundaryEvent", NS_BPMN)}
    check(cancela == {"EV-02": "true", "EV-03": "false"}, f"interrumpe: cancelActivity en el BPMN ({cancela})")
    cambio = tmp / "plazos" / "cambio.json"
    for modo in ("automática", "a mano"):
        if modo == "a mano":     # se mueve un paso en draw.io y se acepta: la colocación pasa a ser a mano
            t = ET.parse(d)
            g = next(e for e in t.getroot().iter("mxCell") if e.get("id") == "ACT-02").find("mxGeometry")
            g.set("y", str(float(g.get("y")) + 10))
            t.write(d, encoding="utf-8")
            run("comparar", d, "--aceptar", esperado=2, env=sin)
        uno, otro = ("EV-03", "EV-02") if modo == "automática" else ("EV-02", "EV-03")
        cambio.write_text(json.dumps({"cambios": [{"poner": {"id": uno, "interrumpe": True}},
                                                  {"poner": {"id": otro, "interrumpe": False}}]}), encoding="utf-8")
        out = run("actualizar", d, cambio, esperado=2, env=sin)
        paso, borde, _ = estado()
        bien = (paso[uno].get("interrumpe") is True and "interrumpe" not in paso[otro]
                and borde == {uno: "boundInt", otro: "boundNonint"} and run("comparar", d, env=sin).startswith("Sin cambios")
                and f"{uno}: pasa a interrumpir su tarea" in out and f"{otro}: deja de interrumpir su tarea" in out)
        check(bien, f"interrumpe: actualizar (colocación {modo}) lo pone y lo quita, lo dice y cambia el borde ({borde})"
              + ("" if bien else "\n" + out))
    t = ET.parse(d)                       # en draw.io, «Editar datos»: se borra el dato
    next(e for e in t.getroot().iter("object") if e.get("id") == "EV-02").attrib.pop("interrumpe")
    t.write(d, encoding="utf-8")
    check("EV-02: deja de interrumpir su tarea" in run("comparar", d, esperado=3, env=sin),
          "interrumpe: comparar ve que se ha quitado en draw.io")
    run("comparar", d, "--aceptar", esperado=2, env=sin)
    paso, borde, _ = estado()
    check("interrumpe" not in paso["EV-02"] and borde["EV-02"] == "boundNonint",
          f"interrumpe: comparar --aceptar cambia el borde del que se ha quitado en draw.io ({borde})")
    cambio.write_text(json.dumps({"cambios": [{"flujo": {"de": "ACT-01", "a": "EV-02", "discontinuo": False}}]}), encoding="utf-8")
    out = run("actualizar", d, cambio, esperado=2, env=sin)
    paso, borde, _ = estado()
    check(borde["EV-02"] == "catching" and "se ha respetado la colocación" in out,
          f"interrumpe: un temporizador que deja de ir en el borde de su tarea (colocación a mano) vuelve a su borde ({borde})")
    malo = json.loads(json.dumps(PLAZOS))
    malo["pasos"][1]["interrumpe"] = True
    (tmp / "plazos-malo.json").write_text(json.dumps(malo, ensure_ascii=False), encoding="utf-8")
    check("ACT-01: interrumpe solo se usa en un temporizador" in run("validar", tmp / "plazos-malo.json"),
          "interrumpe: validar avisa si va en un paso que no es un temporizador")


def avisos(tmp):
    """T7: un aviso del proceso se dibuja como un `mensaje`, nunca como una nota (SKILL.md lo dice), y uno a un sistema externo es un flujo de
    mensaje desde la tarea, que no añade capa: un proceso de 9 tareas con dos avisos al registro mide lo mismo que sin
    ellos."""
    sin = entorno(sin_navegador=True)
    nombres = ["Registrar solicitud", "Revisar solicitud", "Pedir informe", "Emitir informe", "Valorar informe",
               "Resolver", "Generar autorización", "Registrar salida", "Cerrar expediente"]
    carril = ["Solicitante", "Técnico", "Técnico", "Aplicación", "Técnico", "Técnico", "Aplicación", "Aplicación", "Técnico"]

    def proceso(regla):
        pasos = [{"id": "EV-01", "tipo": "inicio", "carril": "Solicitante", "nombre": "Necesidad"}]
        pasos += [{"id": f"ACT-{i:02d}", "tipo": "tarea", "carril": c, "nombre": n} for i, (n, c) in enumerate(zip(nombres, carril), 1)]
        cadena = ["EV-01"] + [f"ACT-{i:02d}" for i in range(1, 10)]
        flujos, externos = [], []
        if regla == "con avisos":     # los dos avisos al registro, flujos de mensaje desde la tarea
            externos = ["Registro de entrada"]
            flujos = [{"de": "ACT-04", "a": externos[0], "etiqueta": "Aviso de informe"},
                      {"de": "ACT-08", "a": externos[0], "etiqueta": "Aviso de salida"}]
        pasos.append({"id": "EV-02", "tipo": "fin", "carril": "Técnico", "nombre": "Expediente cerrado"})
        cadena.append("EV-02")
        flujos += [{"de": a, "a": b} for a, b in zip(cadena, cadena[1:])]
        return {"proceso": "Avisos", "carriles": ["Solicitante", "Técnico", "Aplicación"], "pasos": pasos, "flujos": flujos,
                **({"externos": externos} if externos else {})}
    ancho = {}
    for regla in ("sin avisos", "con avisos"):
        origen = tmp / f"avisos {regla}.json"
        origen.write_text(json.dumps(proceso(regla), ensure_ascii=False), encoding="utf-8")
        run("crear", origen, "-o", tmp / "avisos", esperado=2, env=sin)
        ancho[regla] = paginas(tmp / "avisos" / f"avisos {regla}.drawio")[0][1]
    check(ancho["con avisos"] == ancho["sin avisos"],
          "avisos: los avisos a un sistema externo, flujos de mensaje desde la tarea, no añaden capa "
          f"({', '.join(f'{k}: {v:.0f} px' for k, v in ancho.items())})")
    skill = (SCRIPTS.parent / "references" / "buen-proceso.md").read_text(encoding="utf-8")
    sys.path.insert(0, str(SCRIPTS))
    import colocacion as co
    dos = {"pasos": [{"id": "ACT-01", "tipo": "tarea", "carril": "A", "nombre": "Revisar"}],
           "notas": [{"paso": "ACT-01", "texto": "Primera"}, {"paso": "ACT-01", "texto": "Segunda"}]}
    lados = co.lados_nota(dos, {"ACT-01": {"abajo": {0}}}, {})
    check(lados[0][0] != lados[1][0] or lados[0][1] != lados[1][1],
          f"dos notas de un mismo paso no van en el mismo sitio, una encima de otra ({lados})")
    regla = next((l for l in skill.splitlines() if l.startswith("- **Avisos:**")), "")
    check("se dibuja como un `mensaje`" in regla and "nunca como una nota" in regla and "en su carril" in regla
          and "correo general" in skill,
          "avisos: buen-proceso.md dice que cada aviso va como un mensaje en el carril de quien lo envía, nunca como nota, "
          "salvo el correo general de tareas asignadas")


def cambios_temporales(tmp):
    """T17: SKILL.md dice que el fichero de cambios de actualizar es temporal, va fuera de <p> y no se guarda, en la orden
    y donde explica cómo se cambia un proceso."""
    skill = (SCRIPTS.parent / "SKILL.md").read_text(encoding="utf-8")
    orden = next((l for l in skill.splitlines() if "diagrama.py actualizar X.drawio cambios.json" in l), "")
    cambiar = skill.split("## Cambiar un proceso")[-1].split("```")[0]
    check("temporal, fuera de <p>" in orden and "temporal" in cambiar and "fuera de `<p>`" in cambiar and "no se guarda" in cambiar,
          "actualizar: SKILL.md dice que el fichero de cambios es temporal, va fuera de <p> y no se guarda")


def error_suelto(tmp):
    """Un evento de error que no va en el borde de una tarea y no tiene salidas se exporta como un fin de error (endEvent
    con errorEventDefinition): BPMN 2.0 no admite un evento intermedio que capture un error."""
    suelto = json.loads((AQUI / "datos" / "semantico.json").read_text(encoding="utf-8"))
    suelto["pasos"] = [p for p in suelto["pasos"] if p["id"] != "EV-04"]
    suelto["flujos"] = [{k: v for k, v in f.items() if k != "discontinuo"} for f in suelto["flujos"] if f["a"] != "EV-04"]
    (tmp / "error suelto.json").write_text(json.dumps(suelto, ensure_ascii=False), encoding="utf-8")
    d = tmp / "error suelto" / "error.drawio"
    out = run("crear", tmp / "error suelto.json", "-o", d, esperado=2, env=entorno(sin_navegador=True))
    check("EV-02" not in out, "validar: un error suelto y sin salidas es un fin: no avisa de él" + ("" if "EV-02" not in out
                                                                                                   else "\n" + out))
    run("bpmn", d)
    pr = ET.parse(d.with_suffix(".bpmn")).getroot().find("bpmn:process", NS_BPMN)
    fin = pr.find("bpmn:endEvent[@id='EV-02']", NS_BPMN)
    check(fin is not None and fin.find("bpmn:errorEventDefinition", NS_BPMN) is not None
          and pr.find("bpmn:intermediateCatchEvent[@id='EV-02']", NS_BPMN) is None and not bpmn_valido(d.with_suffix(".bpmn")),
          "bpmn: un error suelto y sin salidas es un fin de error (endEvent con errorEventDefinition)")
    # el dibujo dice lo mismo que el BPMN: el error suelto, con el borde de un fin (y se lee como error); un mensaje en el
    # borde de su tarea, que no la interrumpe, con borde discontinuo
    import drawio_modelo as dm
    suelto["pasos"].append({"id": "EV-05", "tipo": "mensaje", "carril": "Revisores", "nombre": "Recordatorio"})
    suelto["pasos"].append({"id": "EV-06", "tipo": "fin", "carril": "Revisores", "nombre": "Recordado"})
    suelto["flujos"] += [{"de": "ACT-01", "a": "EV-05", "discontinuo": True}, {"de": "EV-05", "a": "EV-06"}]
    (tmp / "error suelto.json").write_text(json.dumps(suelto, ensure_ascii=False), encoding="utf-8")
    d = tmp / "error suelto 2" / "error.drawio"
    run("crear", tmp / "error suelto.json", "-o", d, esperado=2, env=entorno(sin_navegador=True))
    _, c = celdas(d)
    borde = {i: dm._estilo((c[i] if c[i].tag == "mxCell" else c[i].find("mxCell")).get("style")).get("outline")
             for i in ("EV-02", "EV-05")}
    run("bpmn", d)
    pr = ET.parse(d.with_suffix(".bpmn")).getroot().find("bpmn:process", NS_BPMN)
    mensaje = pr.find("bpmn:boundaryEvent[@id='EV-05']", NS_BPMN)
    check(borde == {"EV-02": "end", "EV-05": "boundNonint"} and dm.comparar(suelto, dm.leer(str(d))[0]) == []
          and mensaje is not None and mensaje.get("cancelActivity") == "false",
          f"error suelto con el borde de un fin y mensaje en el borde, discontinuo como en el BPMN ({borde})")


_JS_MEDIR_NOTAS = """async (xml) => {
  const div = document.getElementById('out');
  const graph = new Graph(div); graph.setEnabled(false);
  const node = mxUtils.parseXml(xml).documentElement;
  new mxCodec(node.ownerDocument).decode(node, graph.getModel());
  await new Promise(r => setTimeout(r, 400));
  const o = div.getBoundingClientRect(), res = [];
  for (const c of Object.values(graph.getModel().cells)) {
    if (!/(^|;)nota=1(;|$)/.test(c.style || '')) continue;
    const s = graph.view.getState(c);
    const caja = [o.left + s.x, o.top + s.y, s.width, s.height];
    let letras = [Infinity, Infinity, -Infinity, -Infinity];
    const w = document.createTreeWalker(s.text.node, NodeFilter.SHOW_TEXT);
    while (w.nextNode()) {
      const r = document.createRange(); r.selectNodeContents(w.currentNode);
      for (const q of r.getClientRects())
        letras = [Math.min(letras[0], q.left), Math.min(letras[1], q.top), Math.max(letras[2], q.right), Math.max(letras[3], q.bottom)];
    }
    // por dónde pasa el trazo: el centro de cada lado de la caja
    const lados = {arriba: 0, abajo: 0, izquierda: 0, derecha: 0};
    const centro = {arriba: [caja[0] + caja[2] / 2, caja[1]], abajo: [caja[0] + caja[2] / 2, caja[1] + caja[3]],
                    izquierda: [caja[0], caja[1] + caja[3] / 2], derecha: [caja[0] + caja[2], caja[1] + caja[3] / 2]};
    for (const el of s.shape.node.querySelectorAll('path, rect')) {
      const st = el.getAttribute('stroke');
      if (!st || st === 'none' || st === 'transparent' || el.getAttribute('visibility') === 'hidden') continue;
      const m = el.getScreenCTM(), largo = el.getTotalLength();
      for (let k = 0; k <= largo; k += 1) {
        const p = el.getPointAtLength(k).matrixTransform(m);
        for (const l in centro) if (Math.abs(p.x - centro[l][0]) < 3 && Math.abs(p.y - centro[l][1]) < 3) lados[l]++;
      }
    }
    res.push({texto: String(c.value), caja, letras, lados});
  }
  return res;
}"""


def medir_notas(drawio):
    """Caja de cada nota, lo que ocupa su texto y por qué lados pasa su trazo, pintado con el visor de draw.io."""
    import drawio_modelo as dm, navegador
    sp = navegador._playwright()
    with sp() as p:
        b, pg = navegador._pagina(p)
        pg.add_script_tag(content=navegador.VIEWER_JS.read_text(encoding="utf-8"))
        res = pg.evaluate(_JS_MEDIR_NOTAS, dm.Fichero(str(drawio)).xml_modelo())
        navegador.cerrar(b)
    return res


def nota_larga(tmp):
    """Una nota de texto largo, con una palabra muy larga (el nombre de una regla), cabe entera en su caja, también en
    el último paso y al añadirla con actualizar; y se dibuja como anotación BPMN, un corchete abierto a la derecha,
    no como una caja a la que le falta un lado."""
    proc = {"proceso": "Nota larga", "carriles": ["Revisor", "Aplicación"],
            "pasos": [{"id": "EV-01", "tipo": "inicio", "carril": "Revisor", "nombre": "Solicitud recibida"},
                      {"id": "ACT-01", "tipo": "tarea", "carril": "Revisor", "nombre": "Revisar solicitud"},
                      {"id": "ACT-02", "tipo": "sistema", "carril": "Aplicación", "nombre": "Guardar"},
                      {"id": "EV-02", "tipo": "fin", "carril": "Aplicación", "nombre": "Fin"}],
            "flujos": [{"de": "EV-01", "a": "ACT-01"}, {"de": "ACT-01", "a": "ACT-02"}, {"de": "ACT-02", "a": "EV-02"}],
            "notas": [{"paso": "ACT-01", "texto": "Pendiente de confirmar con el cliente si la revisión la hace siempre el "
                                                  "mismo técnico o cualquiera del grupo, y qué pasa si vence el plazo"},
                      {"paso": "EV-02", "texto": "Lo decide MNT_ER_ObtenerTecnicoResponsableDelExpediente con el grupo de "
                                                 "la zona; si no devuelve a nadie, el proceso se queda parado"}]}
    (tmp / "nota.json").write_text(json.dumps(proc, ensure_ascii=False), encoding="utf-8")
    d = tmp / "nota" / "nota.drawio"
    run("crear", tmp / "nota.json", "-o", d)
    check(solapes(d) == [], "notas: una nota larga no pisa a otra forma " + "; ".join(solapes(d)))
    # a mano: se mueve una forma y se añade otra nota larga, en el primer paso, con actualizar
    t = ET.parse(d)
    g = next(e for e in t.getroot().iter("mxCell") if e.get("id") == "ACT-02").find("mxGeometry")
    g.set("y", str(float(g.get("y")) + 10))
    t.write(d, encoding="utf-8")
    run("comparar", d, "--aceptar")
    (tmp / "n1.json").write_text(json.dumps({"cambios": [{"nota": {"paso": "EV-01", "texto":
        "Llega desde pv!solicitud.estadoDelExpedienteAdministrativo"}}]}, ensure_ascii=False), encoding="utf-8")
    run("actualizar", d, tmp / "n1.json")
    import drawio_modelo as dm
    _, geo, _ = dm.leer(str(d))
    izquierda = min(x for _, _, x, _, _ in geo["carriles"].values()) + dm.CABECERA
    derecha = max(x + w for _, _, x, w, _ in geo["carriles"].values())
    check(all(izquierda <= cx - w / 2 and cx + w / 2 <= derecha for cx, _, w, _ in geo["anotaciones"]),
          "notas: una nota ancha añadida a mano queda dentro de los carriles, sin pisar su cabecera")
    medidas = medir_notas(d)
    fuera = [m["texto"][:30] for m in medidas
             if m["letras"][0] < m["caja"][0] - 1 or m["letras"][1] < m["caja"][1] - 1
             or m["letras"][2] > m["caja"][0] + m["caja"][2] + 1 or m["letras"][3] > m["caja"][1] + m["caja"][3] + 1]
    check(len(medidas) == 3 and not fuera, "notas: el texto largo cabe en su caja " + "; ".join(fuera))
    papeles = [m for m in medidas if all(m["lados"][k] for k in ("izquierda", "arriba", "abajo", "derecha"))]
    check(len(papeles) == 3, "notas: se dibujan como un papel, con sus cuatro lados")


def caja_etiqueta(geo, paso, nombre):
    """La caja de la etiqueta de un evento o una puerta (la misma que mira solapes), o None si no tiene."""
    import colocacion as co
    cx, cy, w, h = geo["pasos"][paso]
    lado = geo["etiquetas"].get(paso)
    if not lado or not nombre:
        return None
    lh = co.alto_texto(nombre) - 6
    return (cx - co.ANCHO_ETIQUETA / 2 + 4, cy - h / 2 - lh if lado == "arriba" else cy + h / 2, co.ANCHO_ETIQUETA - 8, lh)


def lineas_de_notas(drawio):
    """[(paso, caja de la nota, (punto en la nota, punto en el paso))] de cada nota unida a su paso: la línea de puntos
    según los exitX/exitY y entryX/entryY de su estilo, sobre las cajas de la nota y del paso."""
    import drawio_modelo as dm
    f = dm.Fichero(str(drawio))
    proc, geo, _ = f.leer()
    caja = dict(zip(geo["ids_nota"], geo["anotaciones"]))
    out = []
    for el, cell in f.celdas():
        if cell.get("edge") != "1" or "asociacion=1" not in (cell.get("style") or ""):
            continue
        st = dm._estilo(cell.get("style"))
        nota, paso = cell.get("source"), cell.get("target")
        (nx, ny, nw, nh), (px, py, pw, ph) = caja[nota], geo["pasos"][paso]
        x0, y0, x1, y1 = nx - nw / 2, ny - nh / 2, px - pw / 2, py - ph / 2
        out.append((paso, (x0, y0, nw, nh), ((x0 + nw * float(st["exitX"]), y0 + nh * float(st["exitY"])),
                                              (x1 + pw * float(st["entryX"]), y1 + ph * float(st["entryY"])))))
    return proc, geo, out


def nota_y_etiqueta(tmp, env=None):
    """La línea de la nota de una puerta no cruza su etiqueta: con la etiqueta encima y «No» saliendo por abajo, la nota
    va debajo, corrida hacia donde no va «No»; si no queda ningún lado, va al lado de la etiqueta."""
    import colocacion as co, drawio_modelo as dm
    d = tmp / "puerta con nota" / "puerta.drawio"
    run("crear", AQUI / "datos" / "puerta-nota.json", "-o", d, esperado=2 if env else 0, env=env)
    proc, geo, lineas = lineas_de_notas(d)
    nombre = {p["id"]: p["nombre"] for p in proc["pasos"]}
    mal = [f"la línea de la nota de {paso} cruza su etiqueta" for paso, _, (p, q) in lineas
           if (e := caja_etiqueta(geo, paso, nombre[paso])) and _cruza(p, q, e)]
    for fl, pts in zip(proc["flujos"], geo["flujos"]):     # y ningún flujo de la puerta cruza la nota
        camino = _camino(geo["pasos"][fl["de"]][:2], geo["pasos"][fl["de"]][2:], pts, geo["pasos"][fl["a"]][:2],
                         geo["pasos"][fl["a"]][2:])
        mal += [f"{fl['de']} → {fl['a']} cruza la nota de {paso}" for paso, n, _ in lineas
                if any(_cruza(p, q, n) for p, q in zip(camino, camino[1:]))]
    check(len(lineas) == 1 and not mal and not solapes(d),
          "notas: la línea de la nota de una puerta no cruza su etiqueta ni la cruza un flujo " + "; ".join(mal + solapes(d)))
    # sin ningún lado libre (flujos por arriba y por abajo, hacia los dos lados): la nota va al lado de la etiqueta
    p = {"pasos": [{"id": "GW-01", "tipo": "exclusiva", "nombre": "¿Completa?"}], "notas": [{"paso": "GW-01", "texto": "x"}]}
    lados = {"GW-01": "arriba"}
    sitio = co.lados_nota(p, {"GW-01": {"arriba": {1, -1}, "abajo": {1, -1}}}, lados)
    g = co.colocar_notas(p, {"pasos": {"GW-01": (500, 300)}, "etiquetas": lados}, sitio, {"exclusiva": (50, 50)})
    x, y, w, h = g["anotaciones"][0]
    st = {k: float(v) for k, v in dm._estilo(dm.entrada_asociacion("arriba", (x, w), (475, 50))).items() if k != "_base"}
    linea = ((x + w * st["exitX"], y + h * st["exitY"]), (475 + 50 * st["entryX"], 275 + 50 * st["entryY"]))
    e = caja_etiqueta({"pasos": {"GW-01": (500, 300, 50, 50)}, "etiquetas": lados}, "GW-01", "¿Completa?")
    check(not _cruza(*linea, e) and (x + w < e[0] or x > e[0] + e[2]),
          f"notas: sin ningún lado libre, la nota va al lado de la etiqueta y su línea no la cruza ({sitio})")


def nota_a_mano(tmp):
    """Una nota que se añade con actualizar a una puerta con la etiqueta encima, en un diagrama colocado a mano, no pisa
    la etiqueta ni otra forma, y su línea no la cruza."""
    sin = entorno(sin_navegador=True)
    mal = []
    for nombre, paso in (("pedido", "GW-02"), ("tres-puertas", "GW-03")):
        d = tmp / nombre / f"{nombre}.drawio"
        run("crear", AQUI / "datos" / f"{nombre}.json", "-o", d, esperado=2, env=sin)
        t = ET.parse(d)                     # se mueve un paso a mano y se acepta: la colocación pasa a ser a mano
        g = next(e for e in t.getroot().iter("mxCell") if e.get("id") == "EV-01").find("mxGeometry")
        g.set("y", str(float(g.get("y")) + 10))
        t.write(d, encoding="utf-8")
        run("comparar", d, "--aceptar", esperado=2, env=sin)
        cambio = tmp / nombre / "nota.json"
        cambio.write_text(json.dumps({"cambios": [{"nota": {"paso": paso, "texto": "Confirmar con el cliente si esta "
                                                                                   "pregunta sigue haciendo falta"}}]},
                                     ensure_ascii=False), encoding="utf-8")
        out = run("actualizar", d, cambio, esperado=2, env=sin)
        proc, geo, lineas = lineas_de_notas(d)
        nombres = {p["id"]: p["nombre"] for p in proc["pasos"]}
        mal += [f"{nombre}: {s}" for s in solapes(d)]
        mal += [f"{nombre}: la línea de la nota de {p} cruza su etiqueta" for p, _, (a, b) in lineas
                if (e := caja_etiqueta(geo, p, nombres[p])) and _cruza(a, b, e)]
        if "se ha respetado la colocación" not in out:
            mal.append(f"{nombre}: actualizar no respetó la colocación a mano\n{out}")
    check(not mal, "notas: una nota añadida a mano a una puerta con la etiqueta encima no la pisa ni la cruza "
          + "; ".join(mal))


def nota_entre_filas(tmp):
    """Una nota manual evita cajas existentes cuando el otro lado está libre; no recoloca lo anterior."""
    import copy, diagrama, drawio_modelo as dm
    medio = dm.TAM["tarea"][1] / 2        # las posiciones salen del alto de una tarea: ACT-02 está en y=325
    encima, debajo = 325 - medio - 18 - 63, 325 + medio + 18   # la nota (63 de alto) a 18 de la tarea
    for nombre, superior, inferior, nota_previa, esperado in (
            ("paso arriba", 180, None, False, debajo),
            ("arriba libre", 100, None, False, encima),
            ("ambos ocupados", 180, 410, False, encima),
            ("contacto borde", encima - medio, None, False, encima),
            ("nota arriba", 100, None, True, debajo)):
        proc = {"proceso": "Notas entre filas", "carriles": ["Gestor"],
                "pasos": [{"id": "ACT-01", "tipo": "tarea", "carril": "Gestor", "nombre": "Configurar"},
                          {"id": "ACT-02", "tipo": "tarea", "carril": "Gestor", "nombre": "Activar"}],
                "flujos": []}
        geo = {"carriles": {"Gestor": (0, 500)}, "ancho": 800,
               "pasos": {"ACT-01": (240, superior), "ACT-02": (240, 325)}, "flujos": []}
        if inferior is not None:
            proc["pasos"].append({"id": "ACT-03", "tipo": "tarea", "carril": "Gestor", "nombre": "Guardar"})
            geo["pasos"]["ACT-03"] = (240, inferior)
        if nota_previa:
            proc["notas"] = [{"paso": "ACT-01", "texto": "Nota anterior"}]
            geo["anotaciones"] = [(180, encima, 160, 63)]
        ruta = tmp / (nombre + ".drawio")
        dm.escribir_drawio(proc, geo, str(ruta))
        editor = diagrama.Editor(ruta)
        proc0, geo0 = copy.deepcopy(editor.proc), copy.deepcopy(editor.geo)
        nota = {"paso": "ACT-02", "texto": "Reactivar exige vigencia actual; consulta según RB-02"}
        editor.anadir_nota(nota)
        editor.f.guardar()
        final = diagrama.Editor(ruta)
        indice = final.proc["notas"].index(nota)
        cid = final.geo["ids_nota"][indice]
        _, oy = final._abs_padre(cid)
        ny = oy + float(final._geom(cid).get("y"))
        check(ny == esperado, f"nota entre filas: {nombre}, y={ny}, esperado {esperado}")
        check(all(proc0.get(k) == final.proc.get(k) for k in ("proceso", "carriles", "pasos", "flujos", "externos"))
              and all(geo0.get(k) == final.geo.get(k) for k in ("pasos", "carriles", "flujos", "etiquetas"))
              and final.proc["notas"].count(nota) == 1
              and all(n in final.proc["notas"] for n in proc0.get("notas", [])),
              f"nota entre filas: {nombre}, conserva semántica y geometría manual previas")


def provisional(tmp):
    """Si falla la relectura de comprobación de actualizar, no queda X.drawio.tmp y el .drawio sigue como estaba."""
    import argparse, diagrama, drawio_modelo as dm
    sin = entorno(sin_navegador=True)
    d = tmp / "provisional" / "semántico.drawio"
    run("crear", AQUI / "datos" / "semantico.json", "-o", d, esperado=2, env=sin)
    cambios = tmp / "provisional" / "cambio.json"
    cambios.write_text(json.dumps({"cambios": [{"poner": {"id": "ACT-02", "nombre": "Guardar todo"}}]}), encoding="utf-8")
    antes, leer, simulado = d.read_bytes(), dm.leer, os.environ.get("DIAGRAMAS_SIN_NAVEGADOR")

    def falla(ruta):
        raise dm.ErrorProceso(f"relectura simulada de {ruta}")
    dm.leer, os.environ["DIAGRAMAS_SIN_NAVEGADOR"] = falla, "1"
    try:
        diagrama.actualizar(argparse.Namespace(drawio=str(d), cambios=str(cambios), forzar=False, recolocar=False))
    except dm.ErrorProceso:
        pass
    finally:
        dm.leer = leer
        if simulado is None:
            del os.environ["DIAGRAMAS_SIN_NAVEGADOR"]
    sobra = [p.name for p in d.parent.iterdir() if p.name.endswith(".tmp")]
    check(not sobra and d.read_bytes() == antes, "actualizar: si falla la relectura, no deja el .drawio.tmp ni toca el "
          ".drawio " + ", ".join(sobra))


def solapes(drawio):
    """Pares de cosas que se pisan en el dibujo: formas, etiquetas de eventos y puertas, y notas."""
    import drawio_modelo as dm, colocacion as co
    proc, geo, _ = dm.leer(str(drawio))
    cajas = []
    for p in proc["pasos"]:
        cx, cy, w, h = geo["pasos"][p["id"]]
        cajas.append((p["id"], (cx - w / 2, cy - h / 2, w, h)))
        lado = geo["etiquetas"].get(p["id"])
        if lado and p["nombre"]:
            lh = co.alto_texto(p["nombre"]) - 6
            cajas.append((p["id"], (cx - co.ANCHO_ETIQUETA / 2 + 4, cy - h / 2 - lh if lado == "arriba" else cy + h / 2, co.ANCHO_ETIQUETA - 8, lh)))
    for n, (cx, cy, w, h) in zip(proc.get("notas") or [], geo["anotaciones"]):
        cajas.append(("nota " + n["paso"], (cx - w / 2, cy - h / 2, w, h)))
    out = []
    for i, (a, (ax, ay, aw, ah)) in enumerate(cajas):
        for b, (bx, by, bw, bh) in cajas[i + 1:]:
            if a != b and ax < bx + bw and bx < ax + aw and ay < by + bh and by < ay + ah:
                out.append(f"{a} / {b}")
    return out


def etiquetas_de_flujo(drawio):
    """Las cajas (texto, (x, y, w, h)) de las etiquetas de los flujos, donde las pinta draw.io: en su posición relativa
    del trazado (de -1, el origen, a 1, el destino), más su desplazamiento. Los mensajes van en vertical del paso a su
    participante, por el sitio que dicen exitX y entryX."""
    import drawio_modelo as dm
    proc, geo, _ = dm.leer(str(drawio))
    tam = {p["id"]: dm.TAM[p["tipo"]] for p in proc["pasos"]}
    raiz = ET.parse(drawio).getroot().find("diagram/mxGraphModel/root")
    externos, ancho = {}, 0
    for c in raiz.iter("mxCell"):
        g = c.find("mxGeometry")
        if "externo=1" in (c.get("style") or ""):
            externos[c.get("id")] = float(g.get("y", 0))
        if "swimlane" in (c.get("style") or ""):
            ancho = max(ancho, float(g.get("width", 0)))
    out = []
    for el in raiz:
        c, texto = (el, el.get("value")) if el.tag == "mxCell" else (el.find("mxCell"), el.get("label"))
        texto = dm._texto(texto)   # la etiqueta va en una píldora (HTML)
        if c is None or c.get("edge") != "1" or not texto:
            continue
        de, a, g = c.get("source"), c.get("target"), c.find("mxGeometry")
        estilo = dict(kv.split("=", 1) for kv in (c.get("style") or "").split(";") if "=" in kv)
        if de in externos or a in externos:
            paso = a if de in externos else de
            (cx, cy), (w, h) = geo["pasos"][paso][:2], tam[paso]
            junto = cx - w / 2 + float(estilo["exitX" if a in externos else "entryX"]) * w, cy + h / 2
            lejos = float(estilo["entryX" if a in externos else "exitX"]) * ancho, externos[a if a in externos else de]
            camino = [junto, lejos] if a in externos else [lejos, junto]
        elif de in geo["pasos"] and a in geo["pasos"]:
            pts = [(float(q.get("x")), float(q.get("y"))) for q in g.findall("Array/mxPoint")]
            camino = _camino(geo["pasos"][de][:2], tam[de], pts, geo["pasos"][a][:2], tam[a])
        else:
            continue
        x, y = _punto_a(camino, (float(g.get("x", 0)) + 1) / 2)
        desvio = g.find("mxPoint[@as='offset']")
        if desvio is not None:
            x, y = x + float(desvio.get("x", 0)), y + float(desvio.get("y", 0))
        w = len(texto) * ANCHO_LETRA_FLUJO + 4
        out.append((texto, (x - w / 2, y - 7, w, 14)))
    return out


def etiquetas_de_flujo_pisadas(drawio):
    """Las etiquetas de flujo que pisan a otra, a una forma, a la etiqueta de un evento o una puerta o a una nota."""
    import drawio_modelo as dm
    proc, geo, _ = dm.leer(str(drawio))
    geo = dict(geo, anotaciones=[(cx - w / 2, cy - h / 2, w, h) for cx, cy, w, h in geo.get("anotaciones") or []])
    cajas = dm._cajas(proc, geo)   # leer da las notas por su centro; _cajas, por su esquina
    etq = etiquetas_de_flujo(drawio)
    pisa = lambda a, b: a[0] < b[0] + b[2] and b[0] < a[0] + a[2] and a[1] < b[1] + b[3] and b[1] < a[1] + a[3]
    out = [f"«{t}» / «{u}»" for i, (t, a) in enumerate(etq) for u, b in etq[i + 1:] if pisa(a, b)]
    return out + [f"«{t}» / la forma o etiqueta en {tuple(round(v) for v in b)}" for t, a in etq for b in cajas if pisa(a, b)]


def etiquetas_que_no_se_pisan(tmp, env=None):
    """Ninguna etiqueta de flujo pisa nada, en todos los procesos de ejemplo: tampoco cinco salidas de una puerta con
    sus etiquetas ni dos mensajes entre el mismo paso y el mismo participante (etiquetas_flujo.json)."""
    sin = env is not None
    mal = []
    motores = set()
    for origen in sorted((AQUI / "datos").glob("*.json")):
        d = tmp / origen.stem / f"{origen.stem}.drawio"
        out = run("crear", origen, "-o", d, esperado=2 if sin else 0, env=env)
        motores |= set(re.findall(r"\(colocado ([^)]*)\)", out))
        mal += [f"{origen.stem}: {m}" for m in etiquetas_de_flujo_pisadas(d)]
    if not sin:
        check(motores == {"con el motor de draw.io"}, f"crear: por defecto coloca con el motor de draw.io ({motores})")
    check(not mal, ("sin navegador" if sin else "con draw.io") + ": ninguna etiqueta de flujo pisa a otra, a una forma, "
          "a la etiqueta de un evento o una puerta ni a una nota " + "; ".join(mal))


# ---------------------------------------------------------------- conexiones falsas
ANCHO_LETRA_FLUJO = 6    # la etiqueta de un flujo (11 px): unos 5 px por letra; 6, por exceso, y 4 de margen
HOLGURA = 6              # un flujo que pasa a menos de esto de un paso parece que sale o entra de él


def _camino(a, ta, pts, b, tb):
    """El trazado de un flujo como lo dibuja draw.io con sus puntos: del borde del origen (por el lado hacia el primer
    punto), por los puntos, al borde del destino. `a` y `b`, centros; `ta` y `tb`, (ancho, alto)."""
    def borde(c, tam, hacia):
        (cx, cy), (w, h) = c, tam
        if abs(hacia[1] - cy) <= 1:
            return (cx + (w / 2 if hacia[0] > cx else -w / 2), cy)
        if abs(hacia[0] - cx) <= 1:
            return (cx, cy + (h / 2 if hacia[1] > cy else -h / 2))
        return c
    camino = [tuple(a)] + [tuple(p) for p in pts] + [tuple(b)]
    camino[0], camino[-1] = borde(a, ta, camino[1]), borde(b, tb, camino[-2])
    return camino


def _punto_a(camino, t):
    """El punto a la fracción t (0 a 1) del largo del camino."""
    largos = [abs(q[0] - p[0]) + abs(q[1] - p[1]) for p, q in zip(camino, camino[1:])]
    falta = t * sum(largos)
    for (p, q), largo in zip(zip(camino, camino[1:]), largos):
        if falta <= largo and largo:
            return (p[0] + (q[0] - p[0]) * falta / largo, p[1] + (q[1] - p[1]) * falta / largo)
        falta -= largo
    return camino[-1]


def _cruza(p, q, caja):
    """Si el segmento p-q entra en el interior de la caja (x, y, w, h)."""
    x0, y0, x1, y1 = caja[0], caja[1], caja[0] + caja[2], caja[1] + caja[3]
    t0, t1 = 0.0, 1.0
    dx, dy = q[0] - p[0], q[1] - p[1]
    for d, desde, lo, hi in ((dx, p[0], x0, x1), (dy, p[1], y0, y1)):
        if abs(d) < 1e-9:
            if not lo < desde < hi:
                return False
            continue
        a, b = (lo - desde) / d, (hi - desde) / d
        t0, t1 = max(t0, min(a, b)), min(t1, max(a, b))
    return t1 - t0 > 1e-6


def conexiones_falsas(drawio):
    """Lo que hace parecer que un flujo sale o entra de donde no, página a página y sobre la geometría del .drawio: un
    tramo de un flujo que pasa por encima de un paso que no es el suyo o de su etiqueta (o a menos de HOLGURA del paso),
    o por encima de la etiqueta de otro flujo; y dos flujos que no comparten origen ni destino con tramos en la misma
    recta que se solapan (los que salen de un mismo paso o llegan a uno pueden compartir el tramo de salida o de
    llegada). Los flujos de mensaje van en vertical hasta su participante y no se miran."""
    import drawio_modelo as dm, colocacion as co
    f = dm.Fichero(str(drawio))
    out = []
    for k, (hoja, modelo) in enumerate(f.hojas, 1):
        proc, geo, _ = f._leer_hoja(hoja, modelo.find("root"))
        pagina = f"tramo {k}: " if len(f.hojas) > 1 else ""
        nombre = {p["id"]: p["nombre"] for p in proc["pasos"]}
        cajas = {}
        for p in proc["pasos"]:
            cx, cy, w, h = geo["pasos"][p["id"]]
            cajas[p["id"]] = [(cx - w / 2 - HOLGURA, cy - h / 2 - HOLGURA, w + 2 * HOLGURA, h + 2 * HOLGURA)]
            lado = geo["etiquetas"].get(p["id"])
            if lado and p["nombre"]:
                lh = co.alto_texto(p["nombre"]) - 6
                cajas[p["id"]].append((cx - co.ANCHO_ETIQUETA / 2 + 4, cy - h / 2 - lh if lado == "arriba" else cy + h / 2,
                                       co.ANCHO_ETIQUETA - 8, lh))
        caminos, etiquetas = [], []
        for fl, pts in zip(proc["flujos"], geo["flujos"]):
            if fl["de"] not in geo["pasos"] or fl["a"] not in geo["pasos"]:
                continue
            (ax, ay, aw, ah), (bx, by, bw, bh) = geo["pasos"][fl["de"]], geo["pasos"][fl["a"]]
            camino = _camino((ax, ay), (aw, ah), pts, (bx, by), (bw, bh))
            caminos.append((fl, camino))
            if fl.get("etiqueta"):
                g = f.por_id(fl["id"])[1].find("mxGeometry")
                cx, cy = _punto_a(camino, (float(g.get("x", 0)) + 1) / 2)
                ancho = len(fl["etiqueta"]) * ANCHO_LETRA_FLUJO + 4
                etiquetas.append((fl, (cx - ancho / 2, cy - 7, ancho, 14)))
        texto = lambda fl: f"{fl['de']} → {fl['a']}"   # noqa: E731
        for fl, camino in caminos:
            segmentos = list(zip(camino, camino[1:]))
            for pid, lista in cajas.items():
                if pid not in (fl["de"], fl["a"]) and any(_cruza(p, q, c) for p, q in segmentos for c in lista):
                    out.append(f"{pagina}{texto(fl)} pasa por {pid} («{nombre[pid]}»)")
            for otro, caja in etiquetas:
                if otro is not fl and any(_cruza(p, q, caja) for p, q in segmentos):
                    out.append(f"{pagina}{texto(fl)} pasa por la etiqueta «{otro['etiqueta']}» de {texto(otro)}")
        for i, (f1, c1) in enumerate(caminos):
            for f2, c2 in caminos[i + 1:]:
                if f1["de"] == f2["de"] or f1["a"] == f2["a"]:
                    continue
                for p1, q1 in zip(c1, c1[1:]):
                    for p2, q2 in zip(c2, c2[1:]):
                        for eje in (0, 1):   # 0: tramos verticales (misma x); 1: horizontales (misma y)
                            if not (abs(p1[eje] - q1[eje]) <= 1 and abs(p2[eje] - q2[eje]) <= 1 and abs(p1[eje] - p2[eje]) <= 1):
                                continue
                            o = 1 - eje
                            solape = min(max(p1[o], q1[o]), max(p2[o], q2[o])) - max(min(p1[o], q1[o]), min(p2[o], q2[o]))
                            if solape > 1:
                                out.append(f"{pagina}{texto(f1)} y {texto(f2)} van juntos {solape:.0f} px")
    return sorted(set(out))


FLECHA = 8              # la punta de la flecha de un flujo (6 px) y algo de aire: la etiqueta no llega hasta aquí
MARCA_DEFECTO = 14      # la marca del flujo por defecto (10 px desde el origen) y algo de aire


def holgura(tmp):
    """Colocación por capas: la etiqueta de un flujo no llega a la flecha ni a la marca del flujo por defecto, y un paso
    con una sola entrada va en la fila de su paso anterior cuando este solo sale hacia él (sin verticales largas)."""
    import drawio_modelo as dm, colocacion as co
    sin = entorno(sin_navegador=True)
    mal = []
    for nombre in ("semantico", "tres-puertas", "pedido", "solicitud", "puerta-nota"):
        d = tmp / "holgura" / f"{nombre}.drawio"
        run("crear", AQUI / "datos" / f"{nombre}.json", "-o", d, esperado=2, env=sin)
        f = dm.Fichero(str(d))
        proc, geo, _ = f.leer()
        for fl, pts in zip(proc["flujos"], geo["flujos"]):
            if not fl.get("etiqueta") or fl["de"] not in geo["pasos"] or fl["a"] not in geo["pasos"]:
                continue
            (ax, ay, aw, ah), (bx, by, bw, bh) = geo["pasos"][fl["de"]], geo["pasos"][fl["a"]]
            camino = _camino((ax, ay), (aw, ah), pts, (bx, by), (bw, bh))
            total = sum(abs(q[0] - p[0]) + abs(q[1] - p[1]) for p, q in zip(camino, camino[1:]))
            centro = (float(f.por_id(fl["id"])[1].find("mxGeometry").get("x", 0)) + 1) / 2 * total
            mitad = (len(fl["etiqueta"]) * ANCHO_LETRA_FLUJO + 4) / 2
            if total - centro - mitad < FLECHA:
                mal.append(f"{nombre}: «{fl['etiqueta']}» ({fl['de']} → {fl['a']}) a {total - centro - mitad:.0f} px de la flecha")
            if fl.get("defecto") and centro - mitad < MARCA_DEFECTO:
                mal.append(f"{nombre}: «{fl['etiqueta']}» ({fl['de']} → {fl['a']}) pisa la marca del flujo por defecto")
        capa, atras = co.capas(proc)
        carril = {p["id"]: p["carril"] for p in proc["pasos"]}
        salen = [fl for fl in proc["flujos"] if fl["de"] in carril and fl["a"] in carril]
        for i, fl in enumerate(salen):
            if (proc["flujos"].index(fl) not in atras and carril[fl["de"]] == carril[fl["a"]]
                    and capa[fl["a"]] == capa[fl["de"]] + 1 and sum(g["de"] == fl["de"] for g in salen) == 1
                    and sum(g["a"] == fl["a"] for g in salen) == 1 and abs(geo["pasos"][fl["de"]][1] - geo["pasos"][fl["a"]][1]) > 1):
                mal.append(f"{nombre}: {fl['de']} → {fl['a']} no va en línea recta (su único paso anterior está en otra fila)")
    check(not mal, "por capas: las etiquetas no llegan a la flecha ni a la marca del flujo por defecto y un paso con una "
          "sola entrada va en la fila del anterior " + "; ".join(mal))


def conexiones(tmp):
    """La colocación por capas no dibuja conexiones falsas (conexiones_falsas): con tres puertas seguidas que se apilan
    en una columna, la salida de una que tapa otro paso va por el hueco entre columnas, no pegada a la puerta."""
    sin = entorno(sin_navegador=True)
    d = tmp / "Carpeta con espacios" / "tres puertas" / "tres.drawio"
    run("crear", AQUI / "datos" / "tres-puertas.json", "-o", d, esperado=2, env=sin)
    mal = conexiones_falsas(d)
    check(not mal and not solapes(d), "por capas: tres puertas seguidas, sin conexiones falsas ni nada que se pise ("
          + f"{len(mal)}) " + "; ".join(mal[:6] + solapes(d)))


# ---------------------------------------------------------------- etiquetas de las salidas de una puerta
def _caminos(proc, geo):
    """[(flujo, camino)] de los flujos entre dos pasos de una página, como los dibuja draw.io (_camino)."""
    return [(fl, _camino(geo["pasos"][fl["de"]][:2], geo["pasos"][fl["de"]][2:], pts, geo["pasos"][fl["a"]][:2],
                         geo["pasos"][fl["a"]][2:]))
            for fl, pts in zip(proc["flujos"], geo["flujos"]) if fl["de"] in geo["pasos"] and fl["a"] in geo["pasos"]]


def retornos_solapados(drawio):
    """Detecta por separado dos flujos inversos que comparten corredor, aunque el otro detector cambie."""
    import drawio_modelo as dm
    def solape(a, b):
        total = 0
        for p, q in zip(a, a[1:]):
            for r, s in zip(b, b[1:]):
                horizontal_a = abs(p[1] - q[1]) <= 1
                horizontal_b = abs(r[1] - s[1]) <= 1
                vertical_a = abs(p[0] - q[0]) <= 1
                vertical_b = abs(r[0] - s[0]) <= 1
                if horizontal_a and horizontal_b and abs(p[1] - r[1]) <= 1:
                    total += max(0, min(max(p[0], q[0]), max(r[0], s[0])) - max(min(p[0], q[0]), min(r[0], s[0])))
                elif vertical_a and vertical_b and abs(p[0] - r[0]) <= 1:
                    total += max(0, min(max(p[1], q[1]), max(r[1], s[1])) - max(min(p[1], q[1]), min(r[1], s[1])))
        return total
    f = dm.Fichero(str(drawio))
    mal = []
    for hoja, modelo in f.hojas:
        proc, geo, _ = f._leer_hoja(hoja, modelo.find("root"))
        caminos = _caminos(proc, geo)
        for i, (a, ca) in enumerate(caminos):
            for b, cb in caminos[i + 1:]:
                if a["de"] == b["a"] and a["a"] == b["de"] and solape(ca, cb) > 1:
                    mal.append(f"{a['de']} → {a['a']} / {b['de']} → {b['a']}")
    return sorted(set(mal))


def eventos_borde_en_ruta(drawio):
    """El corredor de una salida no pasa por el evento de borde unido a su tarea."""
    import drawio_modelo as dm
    def cruza_caja(p, q, box):
        x, y, w, h = box
        if abs(p[0] - q[0]) <= 1:
            return x < p[0] < x + w and min(p[1], q[1]) < y + h and max(p[1], q[1]) > y
        if abs(p[1] - q[1]) <= 1:
            return y < p[1] < y + h and min(p[0], q[0]) < x + w and max(p[0], q[0]) > x
        return True
    f = dm.Fichero(str(drawio))
    mal = []
    for hoja, modelo in f.hojas:
        proc, geo, _ = f._leer_hoja(hoja, modelo.find("root"))
        tipo = {p["id"]: p["tipo"] for p in proc["pasos"]}
        adjuntos = {(fl["de"], fl["a"]) for fl in proc["flujos"] if fl.get("discontinuo")
                    and fl["de"] in tipo and fl["a"] in tipo and tipo[fl["a"]] in {"temporizador", "mensaje", "intermedio", "error"}}
        for origen, evento in adjuntos:
            ex, ey, ew, eh = (*geo["pasos"][evento][:2], *dm.TAM[tipo[evento]])
            caja = (ex - ew / 2 - 12, ey - eh / 2 - 12, ew + 24, eh + 24)
            for fl, camino in _caminos(proc, geo):
                if fl["de"] == origen and fl["a"] != evento and not fl.get("discontinuo") and \
                        any(cruza_caja(p, q, caja) for p, q in zip(camino, camino[1:])):
                    mal.append(f"{fl['de']} → {fl['a']} junto a {evento}")
    return sorted(set(mal))


def etiquetas_en_tramo_ajeno(drawio):
    """Las etiquetas de las salidas de una puerta que no van sobre un tramo propio de su flujo: con su centro donde pasa
    otro flujo (el tramo que comparten dos salidas al salir de la puerta, o el que comparten dos flujos al llegar a un
    paso), donde no se sabe de cuál es. Sobre la geometría del .drawio, como conexiones_falsas."""
    import drawio_modelo as dm
    f = dm.Fichero(str(drawio))
    proc, geo, _ = f.leer()
    tipo = {p["id"]: p["tipo"] for p in proc["pasos"]}
    caminos = _caminos(proc, geo)
    out = []
    for fl, camino in caminos:
        if not fl.get("etiqueta") or tipo[fl["de"]] not in dm.PUERTAS:
            continue
        x, y = _punto_a(camino, (float(f.por_id(fl["id"])[1].find("mxGeometry").get("x", 0)) + 1) / 2)
        for otro, suyo in caminos:
            if otro is not fl and any(min(p[0], q[0]) - 1 <= x <= max(p[0], q[0]) + 1 and
                                      min(p[1], q[1]) - 1 <= y <= max(p[1], q[1]) + 1 for p, q in zip(suyo, suyo[1:])):
                out.append(f"«{fl['etiqueta']}» de {fl['de']} → {fl['a']} va donde pasa {otro['de']} → {otro['a']}")
    return out


def proceso_aleatorio(rnd, k):
    """Un proceso al azar para la prueba de estrés: de 1 a 4 carriles; tareas y puertas (casi todas exclusivas, de dos
    o tres salidas con etiqueta) que muchas veces siguen en otro carril; alguna salida que vuelve a una tarea anterior
    o se une a otra, y un fin para lo que queda sin salida."""
    carriles = [f"Carril {i + 1}" for i in range(rnd.choice([1, 2, 2, 3, 3, 3, 4]))]
    pasos, flujos, cuenta = [], [], {"ACT": 0, "GW": 0, "EV": 0}

    def nuevo(pre, tipo, carril, nombre):
        cuenta[pre] += 1
        pasos.append({"id": f"{pre}-{cuenta[pre]:02d}", "tipo": tipo, "carril": carril, "nombre": nombre})
        return pasos[-1]["id"]

    def carril_de(base):
        return base if rnd.random() < 0.45 else rnd.choice(carriles)
    abiertos, tareas, meta = [nuevo("EV", "inicio", rnd.choice(carriles), "Inicio")], [], rnd.randint(4, 16)
    while abiertos and cuenta["ACT"] + cuenta["GW"] < meta:
        de = abiertos.pop(rnd.randrange(len(abiertos)))
        carril = next(p["carril"] for p in pasos if p["id"] == de)
        r = rnd.random()
        if r < 0.32:
            tipo = "exclusiva" if rnd.random() < 0.8 else rnd.choice(["inclusiva", "paralela"])
            g = nuevo("GW", tipo, carril_de(carril), "¿Decisión?")
            flujos.append({"de": de, "a": g})
            etiquetas = rnd.choice([("Sí", "No"), ("Aprobada", "Rechazada"), ("Completa", "Incompleta", "Dudosa"),
                                    ("Sí", "No", "Otro")])
            defecto = rnd.random() < 0.4
            for j, etiqueta in enumerate(etiquetas):
                if tareas and rnd.random() < 0.15:
                    a = rnd.choice(tareas)
                else:
                    a = nuevo("ACT", rnd.choice(["tarea", "sistema"]),
                              carril_de(carril) if rnd.random() < 0.4 else rnd.choice(carriles),
                              f"Tarea {cuenta['ACT'] + 1}")
                    tareas.append(a)
                    abiertos.append(a)
                fl = {"de": g, "a": a}
                if tipo != "paralela":
                    fl["etiqueta"] = etiqueta
                    if defecto and j == len(etiquetas) - 1:
                        fl["defecto"] = True
                if not any(x["de"] == g and x["a"] == a for x in flujos):
                    flujos.append(fl)
        elif r < 0.42 and len(tareas) > 2:
            a = rnd.choice(tareas)
            if a != de and not any(x["de"] == de and x["a"] == a for x in flujos):
                flujos.append({"de": de, "a": a})
            else:
                abiertos.append(de)
        else:
            t = nuevo("ACT", rnd.choice(["tarea", "sistema", "script"]), carril_de(carril),
                      f"Tarea {cuenta['ACT'] + 1}")
            tareas.append(t)
            flujos.append({"de": de, "a": t})
            abiertos.append(t)
    salen, fin = {fl["de"] for fl in flujos}, None
    for p in list(pasos):
        if p["id"] not in salen and p["tipo"] != "fin":
            if fin is None or rnd.random() < 0.3:
                fin = nuevo("EV", "fin", p["carril"], "Fin")
            flujos.append({"de": p["id"], "a": fin})
    usados = {p["carril"] for p in pasos}
    return {"proceso": f"Estrés {k}", "carriles": [c for c in carriles if c in usados], "pasos": pasos,
            "flujos": flujos}


def etiquetas_de_puertas(tmp):
    """Por capas, la etiqueta de cada salida de una puerta va sobre un tramo suyo, junto a la puerta. Con las dos
    salidas hacia otro carril y un paso de su columna que les tapa la vertical, salían las dos por la derecha y la
    etiqueta «Sí» caía en el tramo que comparten: ahora la que va más lejos sale por el vértice de abajo, con su tramo.
    Y en dos muestras de semilla fija ninguna etiqueta de una salida de una puerta cae donde pasa otro flujo."""
    import random
    import drawio_modelo as dm, colocacion as co
    d = tmp / "puerta" / "puerta-otro-carril.drawio"
    run("crear", AQUI / "datos" / "puerta-otro-carril.json", "-o", d, esperado=2, env=entorno(sin_navegador=True))
    f = dm.Fichero(str(d))
    proc, geo, _ = f.leer()
    caminos = _caminos(proc, geo)
    junto = []
    for fl, camino in caminos:
        if fl["de"] != "GW-02":
            continue
        x, y = _punto_a(camino, (float(f.por_id(fl["id"])[1].find("mxGeometry").get("x", 0)) + 1) / 2)
        p, q = next((p, q) for p, q in zip(camino, camino[1:]) if abs(p[1] - q[1]) <= 1)   # su primer tramo horizontal
        mitad = (len(fl["etiqueta"]) * ANCHO_LETRA_FLUJO + 4) / 2
        caja = (x - mitad, y - 7, 2 * mitad, 14)
        if abs(y - p[1]) > 1 or not min(p[0], q[0]) <= x <= max(p[0], q[0]) \
                or any(_cruza(r, t, caja) for otro, suyo in caminos if otro is not fl for r, t in zip(suyo, suyo[1:])):
            junto.append(f"«{fl['etiqueta']}»")
    mal, pisa = etiquetas_en_tramo_ajeno(d), conexiones_falsas(d) + solapes(d)
    check(not mal and not junto and not pisa, "puerta con las dos salidas hacia otro carril: la etiqueta de cada una "
          "va en su primer tramo horizontal, sin que la toque otro flujo, y nada se pisa "
          + "; ".join(mal + junto + pisa))
    (tmp / "muestra").mkdir()
    rnd, mal = random.Random(7), []
    for k in range(170):
        proc = proceso_aleatorio(rnd, k)
        geo = co.ajustar(proc, co.por_capas(proc, dm.FORMAS_EVENTO, dm.PUERTAS, dm.CABECERA), dm.TAM, dm.FORMAS_EVENTO,
                         dm.PUERTAS, dm.CABECERA)
        dm.escribir_paginas([(proc, geo)], str(tmp / "muestra" / f"p{k}.drawio"))
        mal += [f"proceso {k}: {m}" for m in etiquetas_en_tramo_ajeno(tmp / "muestra" / f"p{k}.drawio")]
    check(not mal, "170 procesos al azar: ninguna etiqueta de una salida de una puerta cae donde pasa otro flujo "
          f"({len(mal)}) " + "; ".join(mal[:4]))
    rnd, mal = random.Random(11), []
    for k in range(1000):
        proc = proceso_aleatorio(rnd, k)
        geo = co.ajustar(proc, co.por_capas(proc, dm.FORMAS_EVENTO, dm.PUERTAS, dm.CABECERA), dm.TAM, dm.FORMAS_EVENTO,
                         dm.PUERTAS, dm.CABECERA)
        destino = tmp / "muestra" / f"semilla11-{k}.drawio"
        dm.escribir_paginas([(proc, geo)], str(destino))
        mal += [f"proceso {k}: {m}" for m in etiquetas_en_tramo_ajeno(destino)]
    check(not mal, "1000 procesos, semilla 11: ninguna etiqueta en tramo ajeno "
          f"({len(mal)}) " + "; ".join(mal[:4]))
    camino = [(100, 0), (100, 200)]
    sitio = dm._sitio_en_vertical(camino, [200], [[(50, 100), (150, 100)]], 40, [])
    check(sitio is not None and abs(sitio[1] - 100) > 13,
          "un obstáculo en el centro deja disponibles los extremos de un tramo vertical")
    check(dm._sitio_en_vertical(camino, [200], [[(110, 0), (110, 200)]], 40, []) is None,
          "una vertical vecina que ocupa todo el ancho de la etiqueta no se acepta como hueco libre")


def reservas_del_dibujo(drawio):
    """Incidencias que el detector histórico no cubría: volver por una caja propia,
    texto sobre cajas/notas/otro texto y aire de flecha. Lee el XML guardado."""
    import drawio_modelo as dm
    f = dm.Fichero(str(drawio))
    proc, geo, _ = f.leer()
    caminos = _caminos(proc, geo)
    cajas = {pid: (x - w / 2, y - h / 2, w, h) for pid, (x, y, w, h) in geo["pasos"].items()}
    notas = [(x - w / 2, y - h / 2, w, h) for x, y, w, h in geo.get("anotaciones") or []]
    etiquetas, problemas = {}, set()
    for fl, camino in caminos:
        for pid in (fl["de"], fl["a"]):
            if any(_cruza(p, q, cajas[pid]) for p, q in zip(camino, camino[1:])):
                problemas.add(("propio", fl["id"], pid))
        if not fl.get("etiqueta"):
            continue
        sitio = float(f.por_id(fl["id"])[1].find("mxGeometry").get("x", 0))
        x, y = _punto_a(camino, (sitio + 1) / 2)
        w = len(fl["etiqueta"]) * ANCHO_LETRA_FLUJO + 4
        etiquetas[fl["id"]] = (x - w / 2, y - 7, w, 14)
        largo = sum(abs(q[0] - p[0]) + abs(q[1] - p[1]) for p, q in zip(camino, camino[1:]))
        centro = (sitio + 1) / 2 * largo
        if largo - centro - w / 2 < FLECHA or fl.get("defecto") and centro - w / 2 < MARCA_DEFECTO:
            problemas.add(("extremo", fl["id"]))

    def pisan(a, b):
        return a[0] < b[0] + b[2] and a[0] + a[2] > b[0] and a[1] < b[1] + b[3] and a[1] + a[3] > b[1]

    for fid, caja in etiquetas.items():
        for pid, otra in cajas.items():
            if pisan(caja, otra):
                problemas.add(("texto-paso", fid, pid))
        for k, otra in enumerate(notas):
            if pisan(caja, otra):
                problemas.add(("texto-nota", fid, k))
        for otro, otra in etiquetas.items():
            if fid < otro and pisan(caja, otra):
                problemas.add(("texto-texto", fid, otro))
    return problemas


def corredores_ortogonales(tmp):
    """Regresiones de la campaña: comparar el dibujo final, incluidos redondeos;
    nunca aprobar una mejora total que estropee otra ruta del mismo proceso."""
    import copy, random
    from collections import Counter
    from unittest.mock import patch
    import colocacion as co, drawio_modelo as dm, enrutado
    tmp.mkdir(parents=True, exist_ok=True)
    rnd, fallan = random.Random(11), []
    elegidos = {43, 46, 90, 115, 159, 221, 360, 677}
    for k in range(max(elegidos) + 1):
        proc = proceso_aleatorio(rnd, k)
        if k not in elegidos:
            continue
        # el dibujo sin mejorar: tampoco con la última pasada, que cambia de lado dos flujos de una forma
        with patch.object(enrutado, "mejorar", lambda p, g, t, c: g), \
                patch.object(enrutado, "cambiar_de_lado", lambda p, g, t, c: g):
            base = co.ajustar(proc, co.por_capas(proc, dm.FORMAS_EVENTO, dm.PUERTAS, dm.CABECERA),
                              dm.TAM, dm.FORMAS_EVENTO, dm.PUERTAS, dm.CABECERA)
        nuevo = copy.deepcopy(base)
        enrutado.mejorar(proc, nuevo, dm.TAM, dm.CABECERA)
        antes, despues = tmp / f"{k}-antes.drawio", tmp / f"{k}.drawio"
        dm.escribir_drawio(proc, base, antes)
        dm.escribir_drawio(proc, nuevo, despues)
        # La longitud forma parte del mensaje, pero su identidad es el par de
        # flujos. No se permite añadir otro par ni más avisos del mismo par.
        identidad = lambda aviso: re.sub(r" van juntos \d+ px", " van juntos", aviso)
        a = Counter(map(identidad, conexiones_falsas(antes)))
        d = Counter(map(identidad, conexiones_falsas(despues)))
        if (d - a or etiquetas_en_tramo_ajeno(despues) or solapes(despues)
                or reservas_del_dibujo(despues) - reservas_del_dibujo(antes)
                or co.cruces(proc, nuevo) > co.cruces(proc, base)
                or dm.comparar(proc, dm.leer(despues)[0])
                or nuevo["pasos"] != base["pasos"] or nuevo["carriles"] != base["carriles"]
                or nuevo["ancho"] != base["ancho"]):
            fallan.append(str(k))
        if k in (43, 46, 677) and d:
            fallan.append(f"{k}: conserva conexiones falsas")
        if k == 43:
            # Una nota sobre el tramo horizontal más largo de la solución sin
            # ella: el enrutador debe buscar otra o devolver la antigua sin
            # cruzar la nota. El mensaje al participante externo permanece
            # fuera de la búsqueda.
            sin_nota, posiciones_sin, _ = dm.leer(despues)
            formas = dm._cajas(proc, base)
            libres = []
            for fl, camino in _caminos(sin_nota, posiciones_sin):
                for p, q in zip(camino, camino[1:]):
                    if abs(p[1] - q[1]) <= 1 and abs(q[0] - p[0]) >= 120:
                        caja = ((p[0] + q[0]) / 2 - 60, p[1] - 20, 120, 40)
                        if not any(caja[0] < c[0] + c[2] and caja[0] + caja[2] > c[0] and caja[1] < c[1] + c[3]
                                   and caja[1] + caja[3] > c[1] for c in formas):
                            libres.append((abs(q[0] - p[0]), caja))
            con_nota, g_nota = copy.deepcopy(proc), copy.deepcopy(base)
            con_nota["notas"] = [{"paso": "GW-01", "texto": "Nota en el corredor"}]
            g_nota["anotaciones"] = [max(libres)[1] if libres else (500, 76, 120, 40)]
            con_nota["externos"] = ["Sistema externo"]
            con_nota["flujos"].append({"de": "ACT-04", "a": "Sistema externo", "etiqueta": "Aviso"})
            g_nota["flujos"].append([])
            co.colocar_externos(con_nota, g_nota)
            guardada = copy.deepcopy(g_nota)
            obstaculo = g_nota["anotaciones"][0]
            tapa_candidato = any(_cruza(p, q, obstaculo) for fl, camino in _caminos(sin_nota, posiciones_sin)
                                 for p, q in zip(camino, camino[1:]))
            enrutado.mejorar(con_nota, g_nota, dm.TAM, dm.CABECERA)
            nota_d = tmp / "nota-y-externo.drawio"
            dm.escribir_drawio(con_nota, g_nota, nota_d)
            leido, posiciones, _ = dm.leer(nota_d)
            toca_nota = any(_cruza(p, q, obstaculo) for fl, camino in _caminos(leido, posiciones)
                            for p, q in zip(camino, camino[1:]))
            check(tapa_candidato and not toca_nota and g_nota["anotaciones"] == guardada["anotaciones"]
                  and g_nota["externos"] == guardada["externos"]
                  and g_nota["flujos"][-1] == guardada["flujos"][-1]
                  and not solapes(nota_d),
                  "una nota bloquea un corredor candidato sin ser atravesada ni movida; el participante y su mensaje se conservan")
    check(not fallan, "corredores ortogonales: resuelve 43, 46 y 677 sin añadir conexiones, cajas pisadas, "
          "texto pisado, cercanía a flechas, cruces ni dimensiones en los ocho casos de regresión: " + "; ".join(fallan))
    # El presupuesto agotado exige la geometría completa anterior, incluidas
    # rutas y ausencia de posiciones explícitas de etiquetas.
    with patch.object(enrutado, "MAX_INTENTOS", 0):
        intacta = copy.deepcopy(base)
        enrutado.mejorar(proc, intacta, dm.TAM, dm.CABECERA)
    check(intacta == base, "sin candidato validado, la geometría anterior se conserva exactamente")
    manual = copy.deepcopy(base)
    manual.pop("etiqueta_en_horizontal", None)
    copia = copy.deepcopy(manual)
    enrutado.mejorar(proc, manual, dm.TAM, dm.CABECERA)
    check(manual == copia, "el enrutador no modifica una geometría importada o manual")


# ---------------------------------------------------------------- sin navegador y procesos grandes
def bpmn_valido(ruta):
    """Lo que necesitan Camunda Modeler y bpmn.io para abrir y dibujar un BPMN 2.0: ids únicos, referencias que
    existen, cada nodo en un carril, incoming y outgoing iguales a los flujos, un BPMNShape por nodo y carril y un
    BPMNEdge con dos o más puntos por flujo. Devuelve los problemas (vacío si es válido)."""
    ns = NS_BPMN
    b = ET.parse(ruta).getroot()
    mal = []
    todos = [e.get("id") for e in b.iter() if e.get("id")]
    mal += [f"id repetido: {i}" for i in sorted({i for i in todos if todos.count(i) > 1})]
    pr = b.find("bpmn:process", ns)
    nodos = {e.get("id"): e for e in pr if e.tag.split("}")[1] not in ("laneSet", "sequenceFlow", "textAnnotation",
                                                                         "association", "documentation")}
    flujos = pr.findall("bpmn:sequenceFlow", ns)
    for e in b.iter():
        for k in ("sourceRef", "targetRef", "attachedToRef", "default", "processRef", "bpmnElement"):
            if e.get(k) and e.get(k) not in todos:
                mal.append(f"{e.get('id')}: {k}={e.get(k)} no existe")
    for f in flujos:
        if f.get("sourceRef") not in nodos or f.get("targetRef") not in nodos:
            mal.append(f"{f.get('id')}: no une dos nodos del proceso")
    for nid, n in nodos.items():
        for lado, ref in (("incoming", "targetRef"), ("outgoing", "sourceRef")):
            if {x.text for x in n.findall(f"bpmn:{lado}", ns)} != {f.get("id") for f in flujos if f.get(ref) == nid}:
                mal.append(f"{nid}: {lado} no coincide con los flujos")
    refs = [r.text for r in pr.iter(f"{{{ns['bpmn']}}}flowNodeRef")]
    carriles = [e.get("id") for e in pr.iter(f"{{{ns['bpmn']}}}lane")]
    if carriles:
        mal += [f"{nid}: está en {refs.count(nid)} carriles" for nid in nodos if refs.count(nid) != 1]
    formas = [e.get("bpmnElement") for e in b.iter(f"{{{ns['bpmndi']}}}BPMNShape")]
    mal += [f"{i}: {formas.count(i)} BPMNShape" for i in list(nodos) + carriles if formas.count(i) != 1]
    puntos = {e.get("bpmnElement"): len(e.findall("di:waypoint", ns)) for e in b.iter(f"{{{ns['bpmndi']}}}BPMNEdge")}
    mal += [f"{f.get('id')}: sin trazado" for f in flujos if puntos.get(f.get("id"), 0) < 2]
    return mal + bpmn_contra_esquema(ruta)


# El esquema oficial de BPMN 2.0 (OMG, formal/2011-01-03), copiado de resources/bpmn/xsd de bpmn-io/bpmn-moddle
XSD_BPMN = AQUI / "datos" / "xsd" / "BPMN20.xsd"
_esquema = []


def bpmn_contra_esquema(ruta):
    """Los errores del BPMN frente al esquema oficial (lo que comprueban Signavio o Camunda al importarlo). Necesita
    lxml: sin él no se comprueba y lo dice una vez."""
    try:
        from lxml import etree
    except ImportError:
        if not _esquema:
            print("AVISO sin lxml: el BPMN no se valida contra el esquema oficial (pip install lxml)")
            _esquema.append(None)
        return []
    if not _esquema:
        _esquema.append(etree.XMLSchema(etree.parse(str(XSD_BPMN))))
    esquema = _esquema[0]
    if esquema is None:
        return []
    if esquema.validate(etree.parse(str(ruta))):
        return []
    return [f"esquema BPMN, línea {e.line}: {e.message}" for e in list(esquema.error_log)[:5]]


def paginas(drawio):
    """Las páginas del .drawio: [(nombre, ancho, {id de celda: estilo})]. El ancho, hasta donde llega lo que cuelga
    de la capa de la página (carriles y participantes externos)."""
    out = []
    for dg in ET.parse(drawio).getroot().findall("diagram"):
        celdas = {el.get("id"): (el if el.tag == "mxCell" else el.find("mxCell")) for el in dg.find("mxGraphModel/root")}
        raiz = {i for i, c in celdas.items() if not c.get("parent")}
        capa = {i for i, c in celdas.items() if c.get("parent") in raiz}
        ancho = max([float(c.find("mxGeometry").get("x", 0)) + float(c.find("mxGeometry").get("width", 0))
                     for c in celdas.values() if c.get("vertex") == "1" and c.get("parent") in capa] or [0])
        out.append((dg.get("name"), ancho, {i: c.get("style") or "" for i, c in celdas.items()}))
    return out


def nombres_de_tramos(drawio, proceso):
    """El nombre que tiene que tener cada página de un proceso en tramos, con los pasos que lleva ahora:
    «<proceso> (tramo N de M: <el de más a la izquierda> – <el de más a la derecha>)»."""
    import drawio_modelo as dm
    f = dm.Fichero(str(drawio))
    out = []
    for k, (hoja, modelo) in enumerate(f.hojas, 1):
        proc, geo, _ = f._leer_hoja(hoja, modelo.find("root"))
        pasos = sorted((p for p in proc["pasos"] if not p["id"].startswith("ENL-")), key=lambda p: geo["pasos"][p["id"]][0])
        out.append(f"{proceso} (tramo {k} de {len(f.hojas)}: {pasos[0]['nombre'] or pasos[0]['id']} – "
                   f"{pasos[-1]['nombre'] or pasos[-1]['id']})")
    return out


def ancho_png(ruta):
    return unpack(">I", pathlib.Path(ruta).read_bytes()[16:20])[0]


def resolucion_png(tmp):
    """La imagen completa conserva 2x también cuando el proceso supera el ancho de una página."""
    from unittest.mock import patch
    import diagrama
    proc = proceso_grande()
    proc.pop("tramos")
    tmp.mkdir(parents=True)
    origen = tmp / "completo.json"
    origen.write_text(json.dumps(proc, ensure_ascii=False), encoding="utf-8")
    d = tmp / "salida" / "completo.drawio"
    run("crear", origen, "-o", d, esperado=2, env=entorno(sin_navegador=True))
    with patch.object(diagrama.navegador, "pintar_pngs") as pintar:
        destinos = diagrama._png(d)
    trabajos = pintar.call_args.args[0]
    check(destinos == [d.with_suffix(".png")] and len(trabajos) == 1 and trabajos[0][2] == 2.0,
          "PNG completo: una imagen a 2x aunque el diagrama sea ancho")


def sin_navegador(tmp):
    """Sin navegador (DIAGRAMAS_SIN_NAVEGADOR=1 simula que no hay): crear escribe el .drawio y el .json con la
    colocación de reserva, sin pasos que se pisen, dice «sin PNG» y sale con 2; bpmn da un BPMN válido; actualizar
    aplica el cambio y también sale con 2 solo por la imagen; png y mermaid.py dicen qué falta."""
    import drawio_modelo as dm
    tmp.mkdir(parents=True)
    sin = entorno(sin_navegador=True)
    origen = AQUI / "datos" / "semantico.json"
    base = json.loads(origen.read_text(encoding="utf-8"))
    d = tmp / "Carpeta con espacios" / "sin navegador" / "semántico.drawio"
    out = run("crear", origen, "-o", d, esperado=2, env=sin)
    check(d.exists() and d.with_suffix(".json").exists() and not d.with_suffix(".png").exists() and "sin PNG" in out,
          "sin navegador: crear escribe el .drawio y el .json, dice «sin PNG» y sale con 2")
    proc, geo, _ = dm.leer(str(d))
    izquierda = {p["id"]: geo["pasos"][p["id"]][0] for p in proc["pasos"]}
    check(dm.comparar(base, proc) == [] and solapes(d) == [] and izquierda["EV-01"] < izquierda["ACT-01"]
          < izquierda["GW-01"] < izquierda["ACT-02"] < izquierda["EV-03"],
          "sin navegador: el proceso entero, de izquierda a derecha y sin nada que se pise " + "; ".join(solapes(d)))
    check(not conexiones_falsas(d), "sin navegador: sin conexiones falsas " + "; ".join(conexiones_falsas(d)))
    dentro = [p["id"] for p in proc["pasos"] if not (geo["carriles"][p["carril"]][0] <= geo["pasos"][p["id"]][1]
                                                     <= sum(geo["carriles"][p["carril"]][:2]))]
    check(not dentro, "sin navegador: cada paso dentro de su carril " + ", ".join(dentro))
    run("bpmn", d, env=sin)
    mal = bpmn_valido(d.with_suffix(".bpmn"))
    check(not mal, "sin navegador: bpmn da un BPMN 2.0 válido " + "; ".join(mal[:5]))
    out = run("png", d, esperado=2, env=sin)
    check("sin PNG" in out and not d.with_suffix(".png").exists(), "sin navegador: png sale con 2 y dice «sin PNG»")
    (tmp / "sn1.json").write_text(json.dumps({"cambios": [
        {"poner": {"id": "ACT-03", "tipo": "script", "carril": "Aplicación", "nombre": "Calcular plazo", "nodo": "8"}},
        {"quitar_flujo": {"de": "ACT-02", "a": "EV-03"}}, {"flujo": {"de": "ACT-02", "a": "ACT-03"}},
        {"flujo": {"de": "ACT-03", "a": "EV-03"}}]}, ensure_ascii=False), encoding="utf-8")
    out = run("actualizar", d, tmp / "sn1.json", esperado=2, env=sin)
    check("sin PNG" in out and run("comparar", d, env=sin).startswith("Sin cambios") and solapes(d) == [],
          "sin navegador: actualizar aplica el cambio, sin nada que se pise, y sale con 2 solo por la imagen")
    # el ejemplo con participante externo, notas y etiquetas a los dos lados
    p = tmp / "sin navegador" / "pedido.drawio"
    run("crear", PEDIDO, "-o", p, esperado=2, env=sin)
    check(dm.comparar(json.loads(PEDIDO.read_text(encoding="utf-8")), dm.leer(str(p))[0]) == [] and solapes(p) == [],
          "sin navegador: pedido, con externo y notas, sin nada que se pise " + "; ".join(solapes(p)))
    check(not conexiones_falsas(p), "sin navegador: pedido, sin conexiones falsas " + "; ".join(conexiones_falsas(p)))
    # lo que escriben los scripts lleva \n en cualquier sistema, también en Windows: reescribirlo en otro equipo no cambia
    # todas sus líneas (el .drawio lo guardó actualizar; el .json y el .bpmn tienen varias líneas)
    escritos = {f.name: f.read_bytes() for f in (d, d.with_suffix(".json"), d.with_suffix(".bpmn"), p, p.with_suffix(".json"))}
    con_cr = [n for n, datos in escritos.items() if b"\r" in datos]
    check(not con_cr and all(b"\n" in escritos[f.name] for f in (d, d.with_suffix(".json"), d.with_suffix(".bpmn"))),
          "finales de línea: el .drawio, el .json y el .bpmn se escriben con \\n en cualquier sistema " + ", ".join(con_cr))
    (tmp / "no-hace-falta.mmd").write_text("flowchart TD\n  A --> B\n", encoding="utf-8")
    r = subprocess.run([sys.executable, str(SCRIPTS / "mermaid.py"), "--check", str(tmp / "no-hace-falta.mmd")],
                       capture_output=True, text=True, encoding="utf-8", env=sin)
    check(r.returncode == 2 and "DIAGRAMAS_SIN_NAVEGADOR" in r.stdout + r.stderr,
          "sin navegador: mermaid.py sale con 2 y dice por qué")
    for orden in (["no-existe/*.mmd"], ["--md", "no-existe/*.md"]):   # 2 es «falta un requisito», no esto
        r = subprocess.run([sys.executable, str(SCRIPTS / "mermaid.py"), *orden], capture_output=True, text=True,
                           encoding="utf-8", env=sin, cwd=str(tmp))
        check(r.returncode == 1 and f"No encuentro: {orden[-1]}" in r.stdout + r.stderr,
              f"mermaid.py {' '.join(orden)}: un comodín sin coincidencias sale con 1 y dice qué patrón no encuentra "
              f"(sale con {r.returncode}: {(r.stdout + r.stderr).strip()[-120:]})")
    r = subprocess.run([sys.executable, str(SCRIPTS / "mermaid.py")], capture_output=True, text=True, encoding="utf-8", env=sin)
    bien = r.returncode == 1 and ".mmd" in r.stderr and not r.stdout
    check(bien, "mermaid.py sin argumentos sale con 1 (2 es «falta un requisito») y dice qué falta en stderr"
          + ("" if bien else f" (sale con {r.returncode}: {(r.stdout + r.stderr).strip()[-120:]})"))


def png_viejo(tmp):
    """Un diagrama creado con navegador que se cambia sin él: actualizar y comparar --aceptar quitan sus PNG, que ya
    no son del dibujo (también uno de cuando iba en tramos), y lo dicen; el de otro diagrama no se toca."""
    sin = entorno(sin_navegador=True)
    carpeta = tmp / "Carpeta con espacios" / "png viejo"
    d = carpeta / "semántico.drawio"
    run("crear", AQUI / "datos" / "semantico.json", "-o", d)
    (carpeta / "semántico-3.png").write_bytes(b"de cuando iba en tramos")
    (carpeta / "semántico-9.drawio").write_text("<mxfile/>", encoding="utf-8")
    (carpeta / "semántico-9.png").write_bytes(b"de otro diagrama")
    (tmp / "pv1.json").write_text(json.dumps({"cambios": [{"poner": {"id": "ACT-02", "nombre": "Guardar la decisión"}}]},
                                             ensure_ascii=False), encoding="utf-8")
    out = run("actualizar", d, tmp / "pv1.json", esperado=2, env=sin)
    quedan = sorted(p.name for p in carpeta.glob("*.png"))
    check(quedan == ["semántico-9.png"] and "semántico.png" in out and "semántico-3.png" in out
          and "versión anterior" in out and "semántico-9.png" not in out,
          "sin navegador: actualizar quita los PNG del diagrama, que ya no son del dibujo, y lo dice "
          + ", ".join(quedan) + ("" if "versión anterior" in out else "\n" + out))
    run("png", d)
    t = ET.parse(d)
    el = next(e for e in t.getroot().iter() if e.get("id") == "ACT-02")
    g = (el if el.tag == "mxCell" else el.find("mxCell")).find("mxGeometry")
    g.set("y", str(float(g.get("y")) + 10))
    t.write(d, encoding="utf-8")
    out = run("comparar", d, "--aceptar", esperado=2, env=sin)
    quedan = sorted(p.name for p in carpeta.glob("*.png"))
    check(quedan == ["semántico-9.png"] and "semántico.png" in out and "versión anterior" in out,
          "sin navegador: comparar --aceptar quita el PNG del diagrama y lo dice " + ", ".join(quedan)
          + ("" if "versión anterior" in out else "\n" + out))


def proceso_grande():
    """Un proceso de una aplicación que ya existe y no cabe en una página (53 pasos): carriles, decisiones con
    condición que cruzan de un tramo a otro, una vuelta atrás, un plazo en el borde de una tarea, un participante
    externo, una nota y datos de Appian. «tramos»: se dibuja en tramos de una página, sin inventar subprocesos."""
    T, S, A = "Técnicos", "Supervisores", "Aplicación"
    pasos, flujos, cuenta = [], [], {"EV": 0, "ACT": 0, "GW": 0}

    def paso(tipo, carril, nombre, **kw):
        pre = {"inicio": "EV", "fin": "EV", "mensaje": "EV", "temporizador": "EV", "exclusiva": "GW"}.get(tipo, "ACT")
        cuenta[pre] += 1
        pasos.append({"id": f"{pre}-{cuenta[pre]:02d}", "tipo": tipo, "carril": carril, "nombre": nombre,
                      "nodo": str(len(pasos) + 1), **kw})
        return pasos[-1]["id"]

    def une(*ids):
        flujos.extend({"de": a, "a": b} for a, b in zip(ids, ids[1:]))

    inicio, registrar = paso("inicio", T, "Orden recibida"), paso("tarea", T, "Registrar orden")
    guardar, urgente = paso("sistema", A, "Guardar orden"), paso("exclusiva", A, "¿Urgente?")
    atender, asignar = paso("tarea", S, "Atender urgencia"), paso("tarea", S, "Asignar técnico")
    ejecutar = paso("tarea", T, "Ejecutar trabajo")
    plazo, vencido = paso("temporizador", T, "Diez días", temporizador="P10D"), paso("fin", T, "Plazo vencido")
    une(inicio, registrar, guardar, urgente)
    flujos += [{"de": urgente, "a": atender, "etiqueta": "Sí", "condicion": 'pv!prioridad = "Urgente"'},
               {"de": urgente, "a": asignar, "etiqueta": "No", "defecto": True},
               {"de": ejecutar, "a": plazo, "discontinuo": True}]
    une(atender, ejecutar)
    une(asignar, ejecutar)
    une(plazo, vencido)
    previo = ejecutar
    for i in range(1, 9):   # hitos repetidos, como en una aplicación mal hecha
        preparar, guarda = paso("script", A, f"Preparar hito {i}"), paso("sistema", A, f"Guardar hito {i}")
        avisar, aviso = paso("exclusiva", A, f"¿Avisar del hito {i}?"), paso("mensaje", A, f"Aviso del hito {i}")
        cierre = paso("script", A, f"Cerrar hito {i}")
        une(previo, preparar, guarda, avisar)
        flujos += [{"de": avisar, "a": aviso, "etiqueta": "Sí", "condicion": "pv!avisar"},
                   {"de": avisar, "a": cierre, "etiqueta": "No", "defecto": True}]
        une(aviso, cierre)
        previo = cierre
    validar, validado = paso("tarea", S, "Validar cierre"), paso("exclusiva", S, "¿Cierre validado?")
    cerrar, fin = paso("sistema", A, "Cerrar orden"), paso("fin", A, "Orden cerrada")
    une(previo, validar, validado)
    flujos += [{"de": validado, "a": cerrar, "etiqueta": "Validado", "condicion": 'pv!decision = "VALIDAR"'},
               {"de": validado, "a": ejecutar, "etiqueta": "Rechazado", "defecto": True},      # vuelve atrás
               {"de": guardar, "a": "ERP", "etiqueta": "Alta de la orden"}]
    une(cerrar, fin)
    return {"proceso": "Gestión de orden", "carriles": [T, S, A], "pasos": pasos, "flujos": flujos, "externos": ["ERP"],
            "notas": [{"paso": cerrar, "texto": "Sin validar el cierre, la orden queda abierta"}], "tramos": True}


def tramos(tmp, con_png=True):
    """Un proceso que no cabe en una página, con «tramos»: una página del .drawio por tramo, cada una de 1.600 px de
    ancho como mucho, con un PNG por tramo; los cortes, con un evento de enlace en cada lado; leer devuelve el
    proceso entero; un solo .bpmn válido con todos los pasos y sin los enlaces; comparar ve lo cambiado a mano en
    cualquier tramo; actualizar coloca de nuevo los tramos y, si se colocaron a mano, se niega sin --recolocar. Nada
    fuera de la carpeta de salida."""
    import drawio_modelo as dm
    con_imagen = 0 if con_png else 2
    temporales = tmp / "temporales del sistema"
    temporales.mkdir(parents=True)
    env = entorno(sin_navegador=not con_png, temporales=temporales)
    proc = proceso_grande()
    codigo = {p["nombre"]: p["id"] for p in proc["pasos"]}
    origen = tmp / "grande.json"
    origen.write_text(json.dumps(proc, ensure_ascii=False), encoding="utf-8")
    d = tmp / "Carpeta con espacios" / "grande" / "gestión.drawio"
    salida = run("crear", origen, "-o", d, esperado=con_imagen, env=env)
    pags = paginas(d)
    nombres_ok = all(re.fullmatch(rf"Gestión de orden \(tramo {k} de {len(pags)}: .+ – .+\)", n) for k, (n, _, _) in enumerate(pags, 1))
    check(len(pags) > 2 and nombres_ok and all(a <= ANCHO_PAGINA for _, a, _ in pags),
          f"tramos: una página por tramo, de {ANCHO_PAGINA} px de ancho como mucho ({len(pags)} tramos: "
          + ", ".join(f"{a:.0f}" for _, a, _ in pags) + " px)")
    if con_png:
        pngs = sorted(d.parent.glob("gestión-*.png"), key=lambda p: int(p.stem.rsplit("-", 1)[1]))
        check(len(pngs) == len(pags) and not d.with_suffix(".png").exists()
              and all(ancho_png(p) <= ANCHO_PNG for p in pngs),
              f"tramos: un PNG por tramo (gestión-1.png…), de {ANCHO_PNG} px como mucho ("
              + ", ".join(str(ancho_png(p)) for p in pngs) + ")")
    leido = dm.leer(str(d))[0]
    check(dm.comparar(proc, leido) == [] and leido.get("tramos") is True and solapes(d) == [],
          "tramos: leer devuelve el proceso entero, con la etiqueta, la condición y el flujo por defecto de los que "
          "cruzan de un tramo a otro " + "; ".join(t for _, t in dm.comparar(proc, leido)) + "; ".join(solapes(d)))
    mal = conexiones_falsas(d)
    check(not mal, f"tramos: sin conexiones falsas ({len(mal)}) " + "; ".join(mal[:6]))
    # cada flujo que cruza de un tramo a otro: un enlace que sale en el suyo, con el número del otro, y uno que entra
    pagina_de = {cid: k for k, (_, _, estilos) in enumerate(pags, 1) for cid in estilos}
    t = ET.parse(d).getroot()
    aristas = {(c.get("source"), c.get("target")) for c in t.iter("mxCell") if c.get("edge") == "1"}
    texto = {(c.get("id") or ""): dm._texto(c.get("value") or c.get("label") or "") for c in t.iter()
             if c.tag in ("mxCell", "object")}
    for o in t.iter("object"):
        texto[o.get("id")] = dm._texto(o.get("label") or "")
    mal = []
    cruzan = [f for f in proc["flujos"] if f["a"] not in proc["externos"] and pagina_de[f["de"]] != pagina_de[f["a"]]]
    for f in cruzan:
        sale = next((a for s, a in aristas if s == f["de"] and a and re.fullmatch(r"ENL-\d+-S", a)
                     and (a[:-1] + "E", f["a"]) in aristas), None)
        if sale is None or pagina_de.get(sale) != pagina_de[f["de"]] or pagina_de.get(sale[:-1] + "E") != pagina_de[f["a"]] \
                or f"tramo {pagina_de[f['a']]}" not in texto.get(sale, "") \
                or f"{f['de']} — " not in texto.get(sale[:-1] + "E", ""):
            mal.append(f"{f['de']} → {f['a']}")
    enlaces = [cid for cid in pagina_de if re.fullmatch(r"ENL-\d+-[SE]", cid)]
    vuelta = next(f for f in proc["flujos"] if f.get("etiqueta") == "Rechazado")
    check(cruzan and not mal and len(enlaces) == 2 * len(cruzan)
          and pagina_de[codigo["Diez días"]] == pagina_de[codigo["Ejecutar trabajo"]]
          and pagina_de[vuelta["de"]] > pagina_de[vuelta["a"]]
          and all("enlace=1" in pags[pagina_de[e] - 1][2][e] and "symbol=link" in pags[pagina_de[e] - 1][2][e] for e in enlaces),
          f"tramos: {len(cruzan)} flujos cruzan de un tramo a otro, cada uno con un enlace que sale (con el número del "
          "otro tramo) y uno que entra; también la vuelta atrás; el plazo, en el tramo de su tarea " + ", ".join(mal))
    # qué pasos lleva cada tramo: una línea por tramo en lo que dice crear, y lo mismo en el nombre de su página
    lineas = re.findall(r"^\s*tramo (\d+): (.+) – (.+) \((\d+) pasos?\)$", salida, re.M)
    suyos = {k: {p["id"] for p in proc["pasos"] if pagina_de[p["id"]] == k} for k in range(1, len(pags) + 1)}
    mal = [f"tramo {n}" for n, primero, ultimo, cuantos in lineas
           if int(cuantos) != len(suyos[int(n)]) or codigo.get(primero) not in suyos[int(n)]
           or codigo.get(ultimo) not in suyos[int(n)]
           or pags[int(n) - 1][0] != f"Gestión de orden (tramo {n} de {len(pags)}: {primero} – {ultimo})"]
    check([int(n) for n, *_ in lineas] == list(range(1, len(pags) + 1)) and not mal
          and sum(int(c) for *_, c in lineas) == len(proc["pasos"])
          and dm.NOMBRE_TRAMO.match("Gestión de orden (tramo 2 de 8)").group(1) == "Gestión de orden",
          "tramos: crear dice qué pasos lleva cada tramo («tramo N: <primero> – <último> (K pasos)»), entre todos "
          "cubren el proceso y la página se llama igual " + ", ".join(mal) + ("" if lineas else "\n" + salida))
    run("bpmn", d, env=env)
    b = ET.parse(d.with_suffix(".bpmn")).getroot()
    nodos = [e for e in b.find("bpmn:process", NS_BPMN) if e.tag.split("}")[1] not in
             ("laneSet", "sequenceFlow", "textAnnotation", "association")]
    mal = bpmn_valido(d.with_suffix(".bpmn"))
    si = [e for e in b.iter(f"{{{NS_BPMN['bpmn']}}}sequenceFlow") if e.get("name") == "Sí"]
    check(not mal and len(nodos) == len(proc["pasos"]) and "linkEventDefinition" not in d.with_suffix(".bpmn").read_text(encoding="utf-8")
          and len(b.findall(f"{{{NS_BPMN['bpmndi']}}}BPMNDiagram")) == 1
          and len(si) == 9 and all(e.find("bpmn:conditionExpression", NS_BPMN) is not None for e in si),
          f"tramos: un solo .bpmn válido con los {len(proc['pasos'])} pasos ({len(nodos)}), sin los enlaces y con las "
          "condiciones " + "; ".join(mal[:5]))
    # actualizar con la colocación automática: los tramos se colocan de nuevo
    cerrar, fin = codigo["Cerrar orden"], codigo["Orden cerrada"]
    (tmp / "t1.json").write_text(json.dumps({"cambios": [
        {"poner": {"id": "ACT-99", "tipo": "script", "carril": "Aplicación", "nombre": "Calcular coste", "nodo": "99"}},
        {"quitar_flujo": {"de": cerrar, "a": fin}}, {"flujo": {"de": cerrar, "a": "ACT-99"}},
        {"flujo": {"de": "ACT-99", "a": fin}}]}, ensure_ascii=False), encoding="utf-8")
    salida = run("actualizar", d, tmp / "t1.json", esperado=con_imagen, env=env)
    pags = paginas(d)
    lineas = re.findall(r"^\s*tramo (\d+): (.+) – (.+) \((\d+) pasos?\)$", salida, re.M)
    check(run("comparar", d, env=env).startswith("Sin cambios") and len(pags) > 2 and all(a <= ANCHO_PAGINA for _, a, _ in pags)
          and len(lineas) == len(pags) and sum(int(c) for *_, c in lineas) == len(proc["pasos"]) + 1,
          "tramos: actualizar coloca de nuevo los tramos, dice qué pasos lleva cada uno y el dibujo queda igual que el "
          "análisis")
    mal = conexiones_falsas(d)
    check(not mal, f"tramos: actualizar, sin conexiones falsas ({len(mal)}) " + "; ".join(mal[:6]))
    # en draw.io se renombra el primer paso de un tramo que no es el primero y se mueve: comparar lo ve
    f2 = dm.Fichero(str(d))
    _, geo2, _ = f2._leer_hoja(f2.hojas[1][0], f2.hojas[1][1].find("root"))
    primero = min((pid for pid in geo2["pasos"] if not pid.startswith("ENL-")), key=lambda pid: geo2["pasos"][pid][0])
    t = ET.parse(d)
    pagina2 = t.getroot().findall("diagram")[1]
    celda = next(c for c in pagina2.iter() if c.tag in ("mxCell", "object") and c.get("id") == primero)
    viejo = celda.get("label") if celda.tag == "object" else celda.get("value")
    celda.set("label" if celda.tag == "object" else "value", "Revisar de nuevo")
    g = (celda.find("mxCell") if celda.tag == "object" else celda).find("mxGeometry")
    g.set("y", str(float(g.get("y")) + 10))
    t.write(d, encoding="utf-8")
    out = run("comparar", d, esperado=3, env=env)
    check(f"{celda.get('id')} renombrado: «{viejo}» → «Revisar de nuevo»" in out, "tramos: comparar ve un cambio a mano en el tramo 2")
    run("comparar", d, "--aceptar", esperado=con_imagen, env=env)
    js = json.loads(d.with_suffix(".json").read_text(encoding="utf-8"))
    check(js.get("tramos") is True and js["colocacion"]["modo"] == "manual", "tramos: comparar --aceptar conserva «tramos»")
    nombres = [n for n, _, _ in paginas(d)]
    check(len(nombres) > 1 and nombres[1].startswith("Gestión de orden (tramo 2 de ") and ": Revisar de nuevo – " in nombres[1]
          and nombres == nombres_de_tramos(d, "Gestión de orden"),
          "tramos: comparar --aceptar cambia el nombre de la página del tramo de un paso renombrado a mano " + nombres[1])
    (tmp / "t2.json").write_text(json.dumps({"cambios": [{"poner": {"id": "ACT-99", "nombre": "Calcular el coste"}}]},
                                            ensure_ascii=False), encoding="utf-8")
    out = run("actualizar", d, tmp / "t2.json", esperado=3, env=env)
    check("tramos" in out and "--recolocar" in out and "Calcular el coste" not in d.read_text(encoding="utf-8"),
          "tramos: actualizar se niega a encajar cambios en tramos colocados a mano y dice cómo seguir")
    run("actualizar", d, tmp / "t2.json", "--recolocar", esperado=con_imagen, env=env)
    check("Calcular el coste" in d.read_text(encoding="utf-8") and run("comparar", d, env=env).startswith("Sin cambios")
          and len(paginas(d)) > 2, "tramos: actualizar --recolocar coloca de nuevo los tramos")
    sobra = [p.name for p in temporales.iterdir()]
    check(not sobra, "tramos: nada fuera de la carpeta de salida, ni temporales " + ", ".join(sobra))
    # un proceso con «tramos» que cabe en una página: una sola página, con su nombre, y X.png
    pequeno = dict(json.loads((AQUI / "datos" / "semantico.json").read_text(encoding="utf-8")), tramos=True)
    (tmp / "pequeño.json").write_text(json.dumps(pequeno, ensure_ascii=False), encoding="utf-8")
    run("crear", tmp / "pequeño.json", "-o", tmp / "pequeño", esperado=con_imagen, env=env)
    pags = paginas(tmp / "pequeño" / "pequeño.drawio")
    check(len(pags) == 1 and pags[0][0] == "Proceso de prueba" and (not con_png or (tmp / "pequeño" / "pequeño.png").exists()),
          "tramos: un proceso que cabe en una página no se parte")
    # crece hasta no caber: actualizar lo pasa a tramos y quita el PNG de una sola página (el de otro diagrama, no)
    (tmp / "pequeño" / "pequeño-99.drawio").write_text("<mxfile/>", encoding="utf-8")
    (tmp / "pequeño" / "pequeño-99.png").write_bytes(b"de otro diagrama")
    run("actualizar", tmp / "pequeño" / "pequeño.drawio", origen, esperado=con_imagen, env=env)
    hechos = sorted(p.name for p in (tmp / "pequeño").glob("*.png"))
    check(len(paginas(tmp / "pequeño" / "pequeño.drawio")) > 2 and run("comparar", tmp / "pequeño" / "pequeño.drawio",
                                                                       env=env).startswith("Sin cambios")
          and (not con_png or ("pequeño.png" not in hechos and "pequeño-1.png" in hechos))
          and (tmp / "pequeño" / "pequeño-99.png").read_bytes() == b"de otro diagrama",
          "tramos: un proceso que deja de caber pasa a tramos y se quita su PNG de una página (no el de otro diagrama) "
          + ", ".join(hechos))


def finales_conservados(tmp):
    import drawio_modelo as dm
    from texto import escribir
    env = entorno(sin_navegador=True)
    d = tmp / "prueba.drawio"
    run("crear", EJEMPLO, "-o", d, esperado=2, env=env)
    run("bpmn", d, env=env)
    for salto in (b"\r\n", b"\n"):
        rutas = [d, d.with_suffix(".json"), d.with_suffix(".bpmn")]
        for p in rutas:
            p.write_bytes((p.read_bytes().replace(b"\r\n", b"\n").rstrip(b"\n") + b"\n").replace(b"\n", salto))
        run("actualizar", d, EJEMPLO, esperado=2, env=env)
        run("bpmn", d, env=env)
        # SVG y escritura JSON directa usan el mismo contrato, sin necesitar navegador.
        svg = tmp / "prueba.svg"
        svg.write_bytes(b"<svg>" + salto + b"</svg>" + salto)
        escribir(svg, "<svg>\n<g/>\n</svg>\n")
        js = tmp / "directo.json"
        js.write_bytes(b"{}" + salto)
        dm.guardar_json({"a": 1}, js)
        rutas += [svg, js]
        malos = [p.name for p in rutas if (b"\r\n" in p.read_bytes()) != (salto == b"\r\n") or b"\r\r\n" in p.read_bytes()]
        check(not malos, f"finales de línea: actualizar y exportar conservan {salto!r}, también con provisional: {malos}")


# ---------------------------------------------------------------- aspecto: tarjetas, adornos y el aspecto de antes
def tema(tmp):
    """Las tareas son tarjetas con su pictograma (un adorno hijo de la tarea) y el código en una línea aparte; la página
    lleva cabecera, los carriles alternan y la vuelta atrás tiene su color. leer() ignora los adornos y devuelve los nombres de siempre; cambiar el tipo cambia el pictograma; y un
    .drawio del aspecto de antes (con el marcador BPMN) se sigue leyendo igual y pasa al nuevo al recolocarlo."""
    import drawio_modelo as dm
    sin = entorno(sin_navegador=True)
    d = tmp / "abanico" / "abanico.drawio"
    run("crear", AQUI / "datos" / "abanico.json", "-o", d, esperado=2, env=sin)
    proc_json = json.loads((AQUI / "datos" / "abanico.json").read_text(encoding="utf-8"))
    _, cel = celdas(d)
    tareas = [p for p in proc_json["pasos"] if p["tipo"] in dm.TAREAS]
    iconos = [cel.get(p["id"] + "-icono") for p in tareas]
    check(all(i is not None and i.get("parent") == p["id"] and "adorno=1" in i.get("style", "")
              and "image=data:image/svg+xml," in i.get("style", "") for i, p in zip(iconos, tareas)),
          "aspecto: cada tarea lleva su pictograma, hijo de la tarea (se mueve con ella)")
    check(all(f"tipo={p['tipo']};" in cel[p["id"]].get("style", "") for p in tareas), "aspecto: el tipo va en tipo= del estilo")
    check(any(c.endswith("cabecera") and "adorno=1" in (cel[c].get("style") or "") for c in cel), "aspecto: cabecera con título")
    root, _ = celdas(d)
    carriles = [c for c in root if "swimlane" in (c.get("style") or "")]
    check([c.get("style") for c in carriles] == [dm.estilo_carril(i, c.get("value")) for i, c in enumerate(carriles, 1)]
          and dm._estilo(dm.estilo_carril(2, "Revisión")).get("fillColor") == "#f8f9fb"
          and dm._estilo(dm.estilo_carril(1, "Revisión")).get("fillColor") == "#ffffff",
          "aspecto: los carriles alternan blanco y gris claro")
    check(dm.CARRIL_SISTEMA.match("Aplicación") and "#f3faf9" in dm.estilo_carril(1, "Aplicación"),
          "aspecto: el carril de la aplicación, en verde azulado")
    centro = {"A": (100, 0), "B": (300, 0)}
    check(dm.es_retorno({"de": "B", "a": "A"}, centro) and not dm.es_retorno({"de": "A", "a": "B"}, centro)
          and dm.ESTILO_RETORNO in dm.estilo_flujo({"de": "B", "a": "A"}, (), True),
          "aspecto: un flujo que vuelve a un paso anterior va en el color de vuelta atrás")
    check("background-color" in dm.etiqueta_paso("tarea", "Revisar [nuevo paso 8]")
          and "background-color" not in dm.etiqueta_paso("tarea", "Revisar [paso 8]"),
          "aspecto: el código de un paso nuevo, resaltado")
    valor = cel["ACT-01"].get("value", "")
    check('class="codigo"' in valor and "[EJ-01.001]" in valor and "monospace" in valor,
          "aspecto: el código va arriba a la derecha, en monoespaciada")
    largo = dm.etiqueta_paso("tarea", "Revisar [EJ-01.001, EJ-01.002]")
    check('class="codigo"' not in largo and "<br>" in largo and dm._texto(largo) == "Revisar [EJ-01.001, EJ-01.002]",
          "aspecto: un código que no cabe arriba va en su línea, debajo del nombre")
    check(dm._texto(dm.etiqueta_flujo("Sí", dm.SECUENCIA)) == "Sí" and "border-radius" in dm.etiqueta_flujo("Sí", dm.SECUENCIA)
          and dm.etiqueta_flujo("Consulta", None) == "Consulta",
          "aspecto: la etiqueta de un flujo de secuencia va en una píldora y la de un mensaje, sin ella")
    proc, _, _ = dm.leer(str(d))
    check(not dm.comparar(proc_json, proc), "aspecto: leer() ignora los adornos y devuelve los nombres con su código")
    cambios = tmp / "cambio-tipo.json"
    cambios.write_text(json.dumps({"cambios": [{"poner": {"id": "ACT-01", "tipo": "manual"}}]}), encoding="utf-8")
    run("actualizar", d, cambios, esperado=2, env=sin)
    _, cel = celdas(d)
    manual = re.search(r"<svg[^>]*>(.*)</svg>", (SCRIPTS.parent / "assets" / "iconos" / "manual.svg").read_text(encoding="utf-8"),
                       re.S).group(1)
    hijos = [c for c in cel.values() if c.get("parent") == "ACT-01" and dm.es_adorno(c)]
    dibujo = (base64.b64decode(re.search(r"image=data:image/svg\+xml,([^;]+);", hijos[0].get("style", "")).group(1)).decode()
              if len(hijos) == 1 else "")
    check("tipo=manual;" in cel["ACT-01"].get("style", "") and len(hijos) == 1 and manual in dibujo,
          "aspecto: cambiar el tipo de una tarea cambia su pictograma (y no deja el anterior)")
    run("comparar", d, env=sin)
    # el aspecto de antes
    viejo = tmp / "viejo"
    viejo.mkdir()
    for ext in (".drawio", ".json"):
        shutil.copy(AQUI / "datos" / ("tema-anterior" + ext), viejo / ("tema-anterior" + ext))
    v = viejo / "tema-anterior.drawio"
    base = json.loads((viejo / "tema-anterior.json").read_text(encoding="utf-8"))
    proc, _, _ = dm.leer(str(v))
    check(not dm.comparar(base, proc), "aspecto de antes: un .drawio con el marcador BPMN se lee igual")
    run("comparar", v, env=sin)
    cambios.write_text(json.dumps({"cambios": [{"poner": {"id": "ACT-01", "nombre": "Registrar la solicitud"}}]}), encoding="utf-8")
    run("actualizar", v, cambios, esperado=2, env=sin)
    _, cel = celdas(v)
    tareas = [p["id"] for p in base["pasos"] if p["tipo"] in dm.TAREAS]
    check(all("tipo=" in cel[t].get("style", "") and (t + "-icono") in cel and dm.ASPECTO in cel[t + "-icono"].get("style", "")
              for t in tareas), "aspecto de antes: al recolocarlo pasa al aspecto nuevo")


def cruces(drawio):
    """Pares de flujos de una página cuyos tramos se cruzan (en perpendicular, por dentro de los dos tramos)."""
    import drawio_modelo as dm
    proc, geo, _ = dm.leer(str(drawio))
    caminos = _caminos(proc, geo)
    out = []
    for i, (f1, c1) in enumerate(caminos):
        for f2, c2 in caminos[i + 1:]:
            for p, q in zip(c1, c1[1:]):
                for r, s in zip(c2, c2[1:]):
                    h, v = ((p, q), (r, s)) if abs(p[1] - q[1]) <= 1 else ((r, s), (p, q))
                    if abs(h[0][1] - h[1][1]) > 1 or abs(v[0][0] - v[1][0]) > 1:
                        continue
                    if (min(h[0][0], h[1][0]) + 1 < v[0][0] < max(h[0][0], h[1][0]) - 1
                            and min(v[0][1], v[1][1]) + 1 < h[0][1] < max(v[0][1], v[1][1]) - 1):
                        out.append(f"{f1['de']} → {f1['a']} cruza {f2['de']} → {f2['a']}")
    return sorted(set(out))


def abanico(tmp, env=None):
    """Las salidas de una puerta hacia pasos de su fila que tienen otro paso en medio van en abanico: ninguna se cruza con
    otra ni pasa por una forma o por el texto de otro objeto, y cada una va por un pasillo más lejos cuanto más lejos está
    su destino."""
    import drawio_modelo as dm
    d = tmp / "abanico.drawio"
    run("crear", AQUI / "datos" / "abanico.json", "-o", d, *(() if env else ("--colocacion", "mermaid")),
        esperado=2 if env else 0, env=env)
    modo = "sin navegador" if env else "Mermaid"
    mal = conexiones_falsas(d) + solapes(d) + cruces(d)
    check(not mal, f"abanico ({modo}): las salidas de la puerta no se cruzan ni pisan nada " + "; ".join(mal[:6]))
    if not env:
        proc, geo, _ = dm.leer(str(d))
        pasillos = [pts[0][1] for fl, pts in zip(proc["flujos"], geo["flujos"]) if fl["de"] == "GW-01" and len(pts) == 2]
        check(len(pasillos) == 4 and pasillos == sorted(pasillos) and len(set(pasillos)) == 4,
              f"abanico (Mermaid): un pasillo por salida, cada vez más lejos ({pasillos})")


def g3(tmp):
    """Lo de la 0.7.0-beta.2 (G3) que no necesita navegador: la nota y la etiqueta de su puerta, el .drawio.tmp, el error
    suelto, la holgura de las etiquetas y las filas por capas, el temporizador que interrumpe, los avisos y el fichero de
    cambios temporal."""
    for nombre, prueba in (("nota", lambda t: nota_y_etiqueta(t, entorno(sin_navegador=True))), ("nota a mano", nota_a_mano),
                           ("nota entre filas", nota_entre_filas), ("provisional", provisional),
                           ("error suelto", error_suelto), ("holgura", holgura), ("interrumpe", interrumpe),
                           ("avisos", avisos), ("cambios", cambios_temporales), ("finales", finales_conservados)):
        (tmp / nombre).mkdir(parents=True)
        prueba(tmp / nombre)


def estructura():
    """Avisos de estilo de validar: una tarea con varias salidas sin puerta (en BPMN se siguen todas), una puerta que une
    y divide, una exclusiva sin pregunta, caminos que se cierran con una puerta de otro tipo y dos tareas con el mismo
    nombre. Un proceso bien hecho, con una vuelta atrás y una paralela cerrada con otra, no da ninguno."""
    import drawio_modelo as dm
    def paso(i, t, n=""):
        return {"id": i, "tipo": t, "carril": "A", "nombre": n}
    bueno = {"proceso": "x", "carriles": ["A"],
             "pasos": [paso("EV-01", "inicio", "Solicitud recibida"), paso("ACT-01", "tarea", "Registrar la solicitud"),
                       paso("GW-01", "exclusiva"), paso("ACT-02", "tarea", "Revisar la solicitud"),
                       paso("GW-02", "exclusiva", "¿Completa?"), paso("GW-03", "paralela"),
                       paso("ACT-03", "sistema", "Avisar al registro"), paso("ACT-04", "tarea", "Archivar la copia"),
                       paso("GW-04", "paralela"), paso("EV-02", "fin", "Solicitud resuelta")],
             "flujos": [{"de": "EV-01", "a": "ACT-01"}, {"de": "ACT-01", "a": "GW-01"}, {"de": "GW-01", "a": "ACT-02"},
                        {"de": "ACT-02", "a": "GW-02"}, {"de": "GW-02", "a": "GW-01", "etiqueta": "No"},
                        {"de": "GW-02", "a": "GW-03", "etiqueta": "Sí"}, {"de": "GW-03", "a": "ACT-03"},
                        {"de": "GW-03", "a": "ACT-04"}, {"de": "ACT-03", "a": "GW-04"}, {"de": "ACT-04", "a": "GW-04"},
                        {"de": "GW-04", "a": "EV-02"}]}
    err, av = dm.validar(bueno)
    check(not err and not av, f"validar: un proceso bien estructurado no da avisos de estilo ({av})")
    malo = json.loads(json.dumps(bueno))
    pasos = {p["id"]: p for p in malo["pasos"]}
    pasos["GW-02"]["nombre"] = "Completa"                          # sin pregunta
    pasos["GW-04"]["tipo"] = "exclusiva"                           # paralela cerrada con exclusiva
    pasos["ACT-04"]["nombre"] = "Revisar la solicitud [EJ-01.002]"  # nombre repetido: el código del cliente no cuenta
    malo["flujos"] = [f for f in malo["flujos"] if f["de"] != "ACT-01"] + [
        {"de": "ACT-01", "a": "GW-01"}, {"de": "ACT-01", "a": "EV-02", "etiqueta": "Duplicada"}]   # tarea con dos salidas
    malo["flujos"] = [f for f in malo["flujos"] if f["de"] != "EV-01"] + [{"de": "EV-01", "a": "GW-01"}]
    malo["flujos"].append({"de": "GW-01", "a": "EV-02", "etiqueta": "Urgente"})                  # GW-01 une y divide
    _, av = dm.validar(malo)
    texto = "\n".join(av)
    check("ACT-01 (Registrar la solicitud) tiene 2 salidas sin puerta" in texto and "GW-01: une y divide" in texto
          and "GW-02 (Completa): una puerta que divide lleva una pregunta" in texto
          and "los caminos que abre GW-03 (paralela) se juntan en GW-04" in texto
          and "ACT-02, ACT-04 se llaman igual" in texto,
          "validar: avisa de tarea con varias salidas, puerta que une y divide, exclusiva sin pregunta, paralela "
          f"cerrada con otra puerta y nombres repetidos ({av})")
    bloqueo = json.loads(json.dumps(bueno))
    {p["id"]: p for p in bloqueo["pasos"]}["GW-03"]["tipo"] = "exclusiva"
    {p["id"]: p for p in bloqueo["pasos"]}["GW-03"]["nombre"] = "¿Urgente?"
    for f in bloqueo["flujos"]:
        if f["de"] == "GW-03":
            f["etiqueta"] = "Sí" if f["a"] == "ACT-03" else "No"
    _, av = dm.validar(bloqueo)
    check(any("GW-03 (exclusiva) se juntan en GW-04, una puerta paralela" in a for a in av),
          f"validar: avisa de una exclusiva cerrada con una paralela, que bloquea el proceso ({av})")
    notas = json.loads(json.dumps(bueno))
    notas["notas"] = [{"paso": "ACT-01", "texto": "Corta: la hace cualquiera del grupo"},
                      {"paso": "ACT-02", "texto": "Larga " + "con mucho detalle de la fuente " * 6}]
    _, av = dm.validar(notas)
    check(len(av) == 1 and av[0].startswith("ACT-02: la nota tiene"),
          f"validar: avisa de una nota de más de {dm.NOTA_LARGA} caracteres y no de una corta ({av})")
    sin_nombre = json.loads(json.dumps(bueno))                     # la puerta que solo une no lleva el campo nombre
    del {p["id"]: p for p in sin_nombre["pasos"]}["GW-04"]["nombre"]
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="diagramas-estructura-"))
    try:
        (tmp / "union.json").write_text(json.dumps(sin_nombre, ensure_ascii=False), encoding="utf-8")
        run("crear", tmp / "union.json", "-o", tmp / "d", esperado=2, env=entorno(sin_navegador=True))
        check((tmp / "d" / "union.json").is_file(), "crear: una puerta sin el campo nombre no rompe el JSON del proceso")
        salida = run("actualizar", tmp / "d" / "union.drawio", tmp / "union.json", esperado=2,   # el proceso entero
                     env=entorno(sin_navegador=True))
        check("Traceback" not in salida, "actualizar: el proceso entero con una puerta sin el campo nombre no rompe al comparar")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def leyenda():
    """La leyenda de la cabecera dice solo lo que sale en el diagrama: un proceso con una tarea de usuario no explica
    la de sistema, y uno con un aviso, un plazo, un supuesto y una nota los explica."""
    import drawio_modelo as dm
    simple = {"proceso": "x", "carriles": ["A"], "flujos": [],
              "pasos": [{"id": "EV-01", "tipo": "inicio"}, {"id": "ACT-01", "tipo": "tarea"}, {"id": "EV-02", "tipo": "fin"}]}
    textos = [t for _, t in dm.claves_leyenda(simple)]
    check(textos == ["secuencia", "tarea de usuario", "inicio", "fin"], f"leyenda: solo lo que sale ({textos})")
    completo = json.loads(json.dumps(simple))
    completo["pasos"] += [{"id": "ACT-02", "tipo": "sistema", "supuesto": "nadie lo dice"},
                          {"id": "GW-01", "tipo": "exclusiva"}, {"id": "EV-03", "tipo": "mensaje"},
                          {"id": "EV-04", "tipo": "temporizador"}, {"id": "EV-05", "tipo": "error"}]
    completo["externos"] = ["ERP"]
    completo["flujos"] = [{"de": "ACT-02", "a": "ERP"}]
    completo["notas"] = [{"paso": "ACT-01", "texto": "x"}]
    textos = [t for _, t in dm.claves_leyenda(completo, retornos=True)]
    check(textos == ["secuencia", "vuelta atrás", "mensaje con un externo", "tarea de usuario", "tarea de sistema",
                     "decisión", "inicio", "fin", "aviso o correo", "plazo o espera", "error", "supuesto por confirmar",
                     "nota"], f"leyenda: explica aviso, plazo, error, supuesto y nota cuando salen ({textos})")


def carriles_ajustados():
    """Un carril con hueco vacío debajo (el que reserva el motor y no usa nada) se queda con el alto que usa: lo de
    debajo sube lo mismo, cada paso sigue en su carril y no cambian los cruces."""
    import drawio_modelo as dm, colocacion as co
    proc = json.loads(EJEMPLO.read_text(encoding="utf-8"))
    geo = co.ajustar(proc, co.por_capas(proc, dm.FORMAS_EVENTO, dm.PUERTAS, dm.CABECERA), dm.TAM, dm.FORMAS_EVENTO,
                     dm.PUERTAS, dm.CABECERA)
    antes = {c: v for c, v in geo["carriles"].items()}
    cruces = co.cruces(proc, geo)
    primero, (y0, h0) = min(geo["carriles"].items(), key=lambda kv: kv[1][0])
    corte = y0 + h0
    mover = lambda y: y + 200 if y >= corte else y                   # noqa: E731
    geo["carriles"] = {c: (y, h + 200) if c == primero else (mover(y), h) for c, (y, h) in geo["carriles"].items()}
    geo["pasos"] = {p: (v[0], mover(v[1]), *v[2:]) for p, v in geo["pasos"].items()}
    geo["flujos"] = [[(x, mover(y)) for x, y in pts] for pts in geo["flujos"]]
    geo["anotaciones"] = [(x, mover(y), w, h) for x, y, w, h in geo.get("anotaciones") or []]
    quitado = co.compactar_carriles(proc, geo, dm.TAM, dm.FORMAS_EVENTO, dm.PUERTAS)
    carril = {p["id"]: p["carril"] for p in proc["pasos"]}
    dentro = all(geo["carriles"][carril[p]][0] < v[1] < sum(geo["carriles"][carril[p]]) for p, v in geo["pasos"].items())
    check(quitado >= 200 - co.SOBRA_CARRIL and all(abs(geo["carriles"][c][1] - antes[c][1]) <= 1 for c in antes if c != primero)
          and geo["carriles"][primero][1] <= antes[primero][1] + co.SOBRA_CARRIL and dentro and co.cruces(proc, geo) == cruces,
          f"carriles: se quita el hueco vacío de un carril y lo de debajo sube ({quitado:.0f} px)")


def retrocesos():
    """Un flujo no va a un lado y, tras un quiebro corto, vuelve hacia el contrario (a la izquierda y luego a la
    derecha): el tramo anterior se alarga, más allá si así no va pegado a otro flujo, y nunca por encima de una caja.
    En 120 procesos al azar colocados por capas quedan como mucho 3 (eran 6), las que no se pueden enderezar. Una tarea
    que pasa el trabajo a otra del carril de al lado va en su columna."""
    import random
    import colocacion as co, drawio_modelo as dm, enrutado as en
    zigzag = [(0, 0), (100, 0), (100, 300), (20, 300), (20, 306), (260, 306), (260, 260), (300, 260)]
    check(en.sin_retrocesos(zigzag, []) == [(0, 0), (100, 0), (100, 306), (260, 306), (260, 260), (300, 260)],
          "retrocesos: a la izquierda y luego a la derecha pasa a ser un solo tramo hacia la derecha")
    pegado = en.sin_retrocesos(zigzag, [], [((40, 303), (140, 303))])
    check(pegado[2][1] - 303 >= en.HUECO, f"retrocesos: el tramo nuevo no va pegado a otro flujo ({pegado})")
    check(en.sin_retrocesos(zigzag, [(150, 280, 40, 120)]) == zigzag,
          "retrocesos: si el tramo nuevo pasaría por una caja, el camino se queda como estaba")
    vuelta = [(0, 0), (100, 0), (100, 300), (20, 300), (20, 400), (260, 400)]
    check(en.sin_retrocesos(vuelta, []) == vuelta, "retrocesos: una vuelta larga, que rodea algo, no se toca")

    def cortos(proc, geo):
        out = []
        for f, ps in zip(proc["flujos"], geo["flujos"]):
            if f.get("etiqueta"):
                continue
            for a, b, c, d in zip(ps, ps[1:], ps[2:], ps[3:]):
                for e in (0, 1):
                    g = 1 - e
                    if (a[g] == b[g] and c[g] == d[g] and b[e] == c[e] and abs(c[g] - b[g]) < en.RETROCESO
                            and (b[e] - a[e]) * (d[e] - c[e]) < 0):
                        out.append(f"{f['de']} → {f['a']}")
        return out
    relevo = {"proceso": "x", "carriles": ["A", "B"],
              "pasos": [{"id": "EV-01", "tipo": "inicio", "carril": "A", "nombre": "Inicio"},
                        {"id": "ACT-01", "tipo": "tarea", "carril": "A", "nombre": "Adjuntar el informe"},
                        {"id": "ACT-02", "tipo": "tarea", "carril": "B", "nombre": "Validar el informe"},
                        {"id": "GW-01", "tipo": "exclusiva", "carril": "B", "nombre": "¿Válido?"},
                        {"id": "EV-02", "tipo": "fin", "carril": "B", "nombre": "Informe validado"}],
              "flujos": [{"de": "EV-01", "a": "ACT-01"}, {"de": "ACT-01", "a": "ACT-02"}, {"de": "ACT-02", "a": "GW-01"},
                         {"de": "GW-01", "a": "EV-02", "etiqueta": "Sí"}, {"de": "GW-01", "a": "ACT-01", "etiqueta": "No"}]}
    capa, _ = co.capas(relevo)
    geo = co.ajustar(relevo, co.por_capas(relevo, dm.FORMAS_EVENTO, dm.PUERTAS, dm.CABECERA), dm.TAM, dm.FORMAS_EVENTO,
                     dm.PUERTAS, dm.CABECERA)
    check(capa["ACT-01"] == capa["ACT-02"] and abs(geo["pasos"]["ACT-01"][0] - geo["pasos"]["ACT-02"][0]) < 1
          and all(abs(x - geo["pasos"]["ACT-01"][0]) < 1 for x, _ in geo["flujos"][1]),
          "relevo: una tarea que pasa el trabajo a otra del carril de al lado va en su columna y el flujo baja recto "
          f"({capa}, {geo['flujos'][1]})")
    from unittest.mock import patch
    cambiar, cruces = en.cambiar_de_lado, []

    def medido(p, g, t, c):
        antes = co.cruces(p, g)
        cambiar(p, g, t, c)
        cruces.append((antes, co.cruces(p, g)))
        return g
    rnd, mal = random.Random(5), []
    with patch.object(en, "cambiar_de_lado", medido):
        for k in range(120):
            proc = proceso_aleatorio(rnd, k)
            geo = co.ajustar(proc, co.por_capas(proc, dm.FORMAS_EVENTO, dm.PUERTAS, dm.CABECERA), dm.TAM,
                             dm.FORMAS_EVENTO, dm.PUERTAS, dm.CABECERA)
            mal += [f"proceso {k}: {m}" for m in cortos(proc, geo)]
    # sin esta pasada quedaban 6; las 3 que quedan, el tramo recto pasaría por una forma o pegado a otro flujo
    check(len(mal) <= 3, f"120 procesos al azar: como mucho 3 vueltas atrás cortas ({len(mal)}) " + "; ".join(mal[:4]))
    peor = [k for k, (a, d) in enumerate(cruces) if d > a]
    menos = sum(a - d for a, d in cruces)
    check(not peor and menos > 0, "120 procesos al azar: cambiar de lado dos flujos de una forma que se cruzan quita "
          f"cruces ({menos}) y nunca añade ({peor[:4]})")


def letra_de_tareas():
    """El nombre largo de una tarea cabe en la tarjeta con la letra algo más pequeña; uno corto conserva los 11 px."""
    import drawio_modelo as dm
    corto = {"id": "ACT-01", "tipo": "tarea", "carril": "A", "nombre": "Revisar solicitud"}
    largo = dict(corto, nombre="Revisar la solicitud y preparar el informe con fecha límite (nuevo paso 5)")
    check("fontSize=11;" in dm.estilo_paso(corto) and "fontSize=10;" in dm.estilo_paso(largo),
          "tareas: un nombre largo va con letra de 10 px para caber en la tarjeta; uno corto, con la de 11")


def mover_paso():
    """Con Mermaid, un paso que tapa la columna por la que baja otro flujo se mueve dentro de su carril si así ese flujo
    no cruza ninguno; por capas no se mueve nada. Caso ficticio: un aviso justo debajo de la tarea a la que llega, con
    la tarea siguiente debajo del aviso y sin sitio a la derecha para rodearlo."""
    import copy
    import drawio_modelo as dm, enrutado
    proc = {"proceso": "x", "carriles": ["Uno", "Dos", "Tres"], "pasos": [
        {"id": "ACT-01", "tipo": "tarea", "carril": "Uno", "nombre": "Revisar"},
        {"id": "ACT-02", "tipo": "tarea", "carril": "Dos", "nombre": "Adjuntar"},
        {"id": "EV-01", "tipo": "mensaje", "carril": "Dos", "nombre": "Aviso"},
        {"id": "ACT-03", "tipo": "tarea", "carril": "Tres", "nombre": "Preparar"}],
        "flujos": [{"de": "ACT-02", "a": "EV-01"}, {"de": "EV-01", "a": "ACT-01"}, {"de": "ACT-01", "a": "ACT-03"}]}
    geo = {"carriles": {"Uno": (0, 200), "Dos": (200, 200), "Tres": (400, 200)}, "ancho": 570,
           "pasos": {"ACT-01": (500, 100), "ACT-02": (dm.CABECERA + 100, 300), "EV-01": (500, 300), "ACT-03": (500, 500)},
           "flujos": [[], [], []], "etiquetas": {"EV-01": "abajo"}, "anotaciones": [], "trazado_generado": True}
    tipo = {p["id"]: p["tipo"] for p in proc["pasos"]}

    def cruces_de(g):
        c, cajas, alto = enrutado._obstaculos(proc, g, dm.TAM)
        caminos = {i: dm._camino(c[f["de"]], dm.TAM[tipo[f["de"]]], g["flujos"][i], c[f["a"]], dm.TAM[tipo[f["a"]]])
                   for i, f in enumerate(proc["flujos"])}
        return sum(enrutado._cruces_de_caminos(caminos).values())
    c, cajas, alto = enrutado._obstaculos(proc, geo, dm.TAM)
    antes = dict(geo, flujos=enrutado.trazar_todo(proc, dict(geo, pasos=c), dm.TAM, dm.CABECERA, alto, cajas, [0, 1, 2],
                                                   hueco=enrutado.HUECO)[0])
    movido = copy.deepcopy(geo)
    enrutado.mover_pasos(proc, movido, dm.TAM, dm.CABECERA)
    check(cruces_de(antes) == 1 and cruces_de(movido) == 0 and movido["pasos"]["EV-01"][0] < 500
          and movido["pasos"]["EV-01"][1] == 300 and movido["pasos"]["ACT-01"] == geo["pasos"]["ACT-01"],
          f"mover un paso: el aviso deja libre la columna y ya no se cruza nada ({movido['pasos']['EV-01']})")
    capas = copy.deepcopy(geo)
    capas.pop("trazado_generado")
    enrutado.mover_pasos(proc, capas, dm.TAM, dm.CABECERA)
    check(capas["pasos"] == geo["pasos"] and capas["flujos"] == geo["flujos"], "mover un paso: por capas no se mueve nada")


def nota_y_mensaje_apartados():
    """Una nota que pisa la línea de un flujo (o va pegada a ella) se corre hasta que quede libre, sin dejar de estar
    sobre su paso, y un mensaje no baja por encima de la etiqueta de un flujo. Casos ficticios."""
    import drawio_modelo as dm
    proc = {"proceso": "x", "carriles": ["A"], "pasos": [
        {"id": "ACT-01", "tipo": "tarea", "carril": "A", "nombre": "Revisar"},
        {"id": "ACT-02", "tipo": "tarea", "carril": "A", "nombre": "Preparar"},
        {"id": "ACT-03", "tipo": "tarea", "carril": "A", "nombre": "Enviar"}],
        "flujos": [{"de": "ACT-02", "a": "ACT-03"}], "notas": [{"paso": "ACT-01", "texto": "Supuesto"}]}
    geo = {"carriles": {"A": (0, 600)}, "ancho": 900, "pasos": {"ACT-01": (300, 250), "ACT-02": (460, 450),
           "ACT-03": (700, 60)}, "flujos": [[(460, 60)]], "anotaciones": [(300, 120, 160, 50)]}
    dm._apartar_notas(proc, geo)
    x, _, w, _ = geo["anotaciones"][0]
    check((x + w <= 460 - dm.AIRE_NOTA or x >= 460 + dm.AIRE_NOTA) and x < 300 + 60 and x + w > 300 - 60,
          f"nota: se aparta de la línea que bajaba por su borde y sigue sobre su paso ({x}, {x + w})")
    # entre dos líneas más juntas que su ancho y con la llegada a su paso justo debajo: más estrecha y un poco más arriba
    proc = {"proceso": "x", "carriles": ["A"], "pasos": [
        {"id": f"ACT-0{i}", "tipo": "tarea", "carril": "A", "nombre": n} for i, n in enumerate(
            ("Clasificar", "Revisar", "Generar", "Archivar"), 1)],
        "flujos": [{"de": "ACT-02", "a": "ACT-01"}, {"de": "ACT-03", "a": "ACT-04"}],
        "notas": [{"paso": "ACT-01", "texto": "Un correo por cada destinatario con todas sus líneas marcadas"}]}
    geo = {"carriles": {"A": (0, 700)}, "ancho": 900, "pasos": {"ACT-01": (300, 330), "ACT-02": (500, 60),
           "ACT-03": (220, 640), "ACT-04": (220, 60)}, "flujos": [[(380, 60), (380, 270), (300, 270)], []],
           "anotaciones": [(220, 203, 160, 63)]}
    dm._apartar_notas(proc, geo)
    x, y, w, h = geo["anotaciones"][0]
    check(x >= 220 + dm.AIRE_NOTA and x + w <= 380 - dm.AIRE_NOTA and y + h <= 270 - dm.AIRE_NOTA and y >= 30,
          f"nota: entre dos líneas más juntas que ella se estrecha y se separa de la que llega a su paso ({x}, {y}, {w}, {h})")
    proc = {"proceso": "x", "carriles": ["A"], "externos": ["E"], "pasos": [
        {"id": "ACT-01", "tipo": "tarea", "carril": "A", "nombre": "Publicar"},
        {"id": "ACT-02", "tipo": "tarea", "carril": "A", "nombre": "Revisar"},
        {"id": "EV-01", "tipo": "fin", "carril": "A", "nombre": ""}],
        "flujos": [{"de": "ACT-02", "a": "EV-01", "etiqueta": "No, rechaza"}, {"de": "ACT-01", "a": "E"}]}
    geo = {"carriles": {"A": (0, 400)}, "ancho": 900, "externos": {"E": (460, 60)},
           "pasos": {"ACT-01": (300, 100), "ACT-02": (100, 300), "EV-01": (520, 300)}, "flujos": [[], []]}
    w = dm.colocacion.ancho_etiqueta_flujo("No, rechaza")
    etiqueta = (300 - w / 2, 300 - dm.ALTO_ETIQUETA_FLUJO / 2, w, dm.ALTO_ETIQUETA_FLUJO)
    centro = {k: v[:2] for k, v in geo["pasos"].items()}

    def vertical(etiquetas):
        sitio, pts = dm._vertical_mensaje(proc["flujos"][1], centro, dm.TAM["tarea"], geo, {"E": "externo-1"}, 0.5,
                                          proc, [], etiquetas)
        return pts[-1][0] if pts else 300 + (sitio - 0.5) * dm.TAM["tarea"][0]
    sin, con = vertical([]), vertical([etiqueta])
    check(etiqueta[0] < sin < etiqueta[0] + w and not etiqueta[0] - 12 < con < etiqueta[0] + w + 12,
          f"mensaje: baja por fuera de la etiqueta de otro flujo ({sin} → {con})")


def borde_y_recto():
    """La línea discontinua a un plazo sale por arriba o por abajo de su tarea y no comparte el lado derecho con la
    salida de la tarea, y un flujo entre dos pasos a la misma altura sin nada en medio va recto. Casos ficticios."""
    import drawio_modelo as dm, enrutado
    proc = {"proceso": "x", "carriles": ["A"], "pasos": [
        {"id": "ACT-01", "tipo": "tarea", "carril": "A", "nombre": "Revisar"},
        {"id": "EV-01", "tipo": "temporizador", "carril": "A", "nombre": "10 días"},
        {"id": "ACT-02", "tipo": "sistema", "carril": "A", "nombre": "Cerrar"}],
        "flujos": [{"de": "ACT-01", "a": "EV-01", "discontinuo": True}, {"de": "ACT-01", "a": "ACT-02"}]}
    geo = {"carriles": {"A": (0, 400)}, "ancho": 800, "anotaciones": [], "etiquetas": {"EV-01": "abajo"},
           "pasos": {"ACT-01": (dm.CABECERA + 100, 200), "EV-01": (dm.CABECERA + 300, 200), "ACT-02": (dm.CABECERA + 300, 340)},
           "flujos": [[], []]}
    c, cajas, alto = enrutado._obstaculos(proc, geo, dm.TAM)
    rutas = enrutado.trazar_todo(proc, dict(geo, pasos=c), dm.TAM, dm.CABECERA, alto, cajas, [0, 1], hueco=enrutado.HUECO)[0]
    tipo = {p["id"]: p["tipo"] for p in proc["pasos"]}
    ini = [dm._camino(c[f["de"]], dm.TAM[tipo[f["de"]]], rutas[i], c[f["a"]], dm.TAM[tipo[f["a"]]])[0]
           for i, f in enumerate(proc["flujos"])]
    check(ini[0] != ini[1] and abs(ini[0][0] - c["ACT-01"][0]) <= 1,
          f"borde: la línea al plazo sale por arriba o por abajo de la tarea, no por el lado de su salida ({ini})")
    proc = {"proceso": "x", "carriles": ["A"], "pasos": [
        {"id": "EV-01", "tipo": "mensaje", "carril": "A", "nombre": "Aviso"},
        {"id": "EV-02", "tipo": "fin", "carril": "A", "nombre": "Fin"}], "flujos": [{"de": "EV-01", "a": "EV-02"}]}
    geo = {"carriles": {"A": (0, 300)}, "ancho": 700, "anotaciones": [], "etiquetas": {"EV-01": "abajo", "EV-02": "abajo"},
           "pasos": {"EV-01": (300, 150), "EV-02": (500, 150)}, "flujos": [[(340, 150), (340, 110), (500, 110)]]}
    enrutado.enderezar(proc, geo, dm.TAM)
    recto = geo["flujos"][0]
    geo["pasos"]["ACT-09"] = (400, 150)
    proc["pasos"].append({"id": "ACT-09", "tipo": "tarea", "carril": "A", "nombre": "En medio"})
    geo["flujos"][0] = [(340, 150), (340, 60), (500, 60)]
    enrutado.enderezar(proc, geo, dm.TAM)
    check(all(y == 150 for _, y in recto) and geo["flujos"][0] == [(340, 150), (340, 60), (500, 60)],
          f"recto: sin nada en medio el rodeo se quita ({recto}); con una forma en medio, se queda")


def columna_lado_y_mensaje():
    """Un flujo a la caja de debajo baja recto aunque una vuelta atrás cruce su columna; una salida que cruza otro
    flujo se traza de nuevo por un lado que no lo cruce; y un mensaje no entra por el punto por el que sale un flujo.
    Casos ficticios."""
    import drawio_modelo as dm, enrutado
    cab = dm.CABECERA
    # columna: ACT-01 encima de ACT-02, en otro carril; la vuelta de ACT-03 a EV-01 cruza la columna por en medio
    proc = {"proceso": "x", "carriles": ["A", "B"], "pasos": [
        {"id": "EV-01", "tipo": "inicio", "carril": "A", "nombre": "Inicio"},
        {"id": "ACT-01", "tipo": "tarea", "carril": "A", "nombre": "Registrar"},
        {"id": "ACT-02", "tipo": "script", "carril": "B", "nombre": "Validar"},
        {"id": "ACT-03", "tipo": "tarea", "carril": "B", "nombre": "Revisar"}],
        "flujos": [{"de": "EV-01", "a": "ACT-01"}, {"de": "ACT-01", "a": "ACT-02"}, {"de": "ACT-02", "a": "ACT-03"},
                   {"de": "ACT-03", "a": "EV-01"}]}
    geo = {"carriles": {"A": (0, 300), "B": (300, 300)}, "ancho": 900, "anotaciones": [], "etiquetas": {"EV-01": "abajo"},
           "etiqueta_en_horizontal": True,
           "pasos": {"EV-01": (cab + 80, 150), "ACT-01": (cab + 300, 150), "ACT-02": (cab + 300, 450), "ACT-03": (cab + 520, 450)},
           "flujos": [[], [(cab + 300, 88), (cab + 200, 88), (cab + 200, 450)], [],
                      [(cab + 520, 300), (cab + 80, 300)]]}
    enrutado.columnas_rectas(proc, geo, dm.TAM, cab)
    c, _, _ = enrutado._obstaculos(proc, geo, dm.TAM)
    tipo = {p["id"]: p["tipo"] for p in proc["pasos"]}
    caminos = {i: dm._camino(c[f["de"]], dm.TAM[tipo[f["de"]]], geo["flujos"][i], c[f["a"]], dm.TAM[tipo[f["a"]]])
               for i, f in enumerate(proc["flujos"])}
    recto = enrutado._limpiar(caminos[1])
    check(len(recto) == 2 and recto[0][0] == recto[1][0] and not enrutado._cruces_de_caminos(caminos),
          f"columna: baja recto a la caja de debajo y la vuelta atrás rodea sin cruzarlo ({recto}, {geo['flujos'][3]})")
    # lado libre: el «Sí» de la puerta vuelve a ACT-00 por abajo y cruza la salida de ACT-01 hacia EV-09
    proc = {"proceso": "x", "carriles": ["A"], "pasos": [
        {"id": "ACT-00", "tipo": "tarea", "carril": "A", "nombre": "Preparar"},
        {"id": "ACT-01", "tipo": "tarea", "carril": "A", "nombre": "Revisar"},
        {"id": "GW-01", "tipo": "exclusiva", "carril": "A", "nombre": "¿Correcto?"},
        {"id": "ACT-02", "tipo": "tarea", "carril": "A", "nombre": "Cerrar"},
        {"id": "EV-09", "tipo": "fin", "carril": "A", "nombre": "Anulado"}],
        "flujos": [{"de": "ACT-00", "a": "ACT-01"}, {"de": "ACT-01", "a": "GW-01"},
                   {"de": "GW-01", "a": "ACT-02", "etiqueta": "No"}, {"de": "GW-01", "a": "ACT-00", "etiqueta": "Sí"},
                   {"de": "ACT-01", "a": "EV-09"}]}
    geo = {"carriles": {"A": (0, 560)}, "ancho": 1000, "anotaciones": [], "etiqueta_en_horizontal": True,
           "etiquetas": {"GW-01": "arriba", "EV-09": "abajo"},
           "pasos": {"ACT-00": (cab + 120, 150), "ACT-01": (cab + 320, 300), "GW-01": (cab + 520, 300),
                     "ACT-02": (cab + 720, 300), "EV-09": (cab + 320, 470)},
           "flujos": [[(cab + 320, 150)], [], [], [(cab + 520, 400), (cab + 40, 400), (cab + 40, 150)], []]}
    tipo = {p["id"]: p["tipo"] for p in proc["pasos"]}

    def cruces():
        c, _, _ = enrutado._obstaculos(proc, geo, dm.TAM)
        return sum(enrutado._cruces_de_caminos({i: dm._camino(c[f["de"]], dm.TAM[tipo[f["de"]]], geo["flujos"][i],
                                                              c[f["a"]], dm.TAM[tipo[f["a"]]])
                                                for i, f in enumerate(proc["flujos"])}).values())
    antes = cruces()
    enrutado.salir_por_lado_libre(proc, geo, dm.TAM, cab)
    check(antes == 1 and cruces() == 0, f"lado libre: la vuelta atrás de la puerta deja de cruzar ({antes} → {cruces()})")
    # mensaje: entra en ACT-01 por abajo, pero ACT-02 está justo debajo y el flujo a ella sale por el centro
    proc = {"proceso": "x", "carriles": ["A", "B"], "externos": ["E"], "pasos": [
        {"id": "ACT-01", "tipo": "tarea", "carril": "A", "nombre": "Registrar"},
        {"id": "ACT-02", "tipo": "script", "carril": "B", "nombre": "Validar"}],
        "flujos": [{"de": "ACT-01", "a": "ACT-02"}, {"de": "E", "a": "ACT-01"}]}
    geo = {"carriles": {"A": (0, 300), "B": (300, 300)}, "ancho": 900, "externos": {"E": (640, 60)},
           "pasos": {"ACT-01": (300, 150), "ACT-02": (300, 450)}, "flujos": [[], []]}
    centro = {k: v[:2] for k, v in geo["pasos"].items()}
    camino = [(300, 198), (300, 402)]
    sitio, pts = dm._vertical_mensaje(proc["flujos"][1], centro, dm.TAM["tarea"], geo, {"E": "externo-1"}, 0.5,
                                      proc, [camino], [])
    x0 = 300 + (sitio - 0.5) * dm.TAM["tarea"][0]
    check(pts and abs(x0 - 300) >= 12 and (x0 - 300) * (pts[-1][0] - 300) > 0,
          f"mensaje: entra lejos de la salida del flujo y del lado por el que baja ({sitio}, {pts})")


def ordenes_nuevas(tmp, env=None):
    """Supuestos, pestañas por fase, importar un Visio o un BPMN, comparar con una referencia, la colocación que se
    fuerza y los flujos pegados que se separan."""
    import drawio_modelo as dm, enrutado as en
    sys.path.insert(0, str(AQUI))
    import visio_ficticio
    tmp.mkdir(parents=True, exist_ok=True)
    png = 2 if env else 0
    # supuestos
    proc = {"proceso": "Prueba", "carriles": ["A", "B"], "pasos": [
        {"id": "EV-01", "tipo": "inicio", "carril": "A", "nombre": "Recibida"},
        {"id": "ACT-01", "tipo": "tarea", "carril": "A", "nombre": "Revisar solicitud", "supuesto": "El carril no lo dice ninguna fuente"},
        {"id": "GW-01", "tipo": "exclusiva", "carril": "B", "nombre": "¿Completa?"},
        {"id": "EV-02", "tipo": "fin", "carril": "B", "nombre": "Aprobada"}, {"id": "EV-03", "tipo": "fin", "carril": "B", "nombre": "Devuelta"}],
        "flujos": [{"de": "EV-01", "a": "ACT-01"}, {"de": "ACT-01", "a": "GW-01"}, {"de": "GW-01", "a": "EV-02", "etiqueta": "Sí"},
                   {"de": "GW-01", "a": "EV-03", "etiqueta": "No"}]}
    (tmp / "sup.json").write_text(json.dumps(proc, ensure_ascii=False), encoding="utf-8")
    out = run("crear", tmp / "sup.json", "-o", tmp / "sup.drawio", "--colocacion", "capas", esperado=png, env=env)
    xml = (tmp / "sup.drawio").read_text(encoding="utf-8")
    leido = json.loads(run("leer", tmp / "sup.drawio").split("\naviso")[0])
    check("supuestos (1)" in out and "ACT-01 «Revisar solicitud»: El carril no lo dice" in out and dm.SUPUESTO_TAREA in xml
          and leido["pasos"][1].get("supuesto") == "El carril no lo dice ninguna fuente",
          "supuesto: crear lo lista, la tarea lleva el borde discontinuo y leer lo devuelve")
    run("bpmn", tmp / "sup.drawio")
    check("Supuesto: El carril no lo dice" in (tmp / "sup.bpmn").read_text(encoding="utf-8"), "supuesto: en el BPMN, en documentation")
    sidecar = json.loads((tmp / "sup.json").read_text(encoding="utf-8"))
    (tmp / "c.json").write_text(json.dumps({"cambios": [{"poner": {"id": "ACT-01", "supuesto": ""}}]}), encoding="utf-8")
    out = run("actualizar", tmp / "sup.drawio", tmp / "c.json", esperado=png, env=env)
    check(dm.SUPUESTO_TAREA not in (tmp / "sup.drawio").read_text(encoding="utf-8") and "supuestos (" not in out,
          "supuesto: quitarlo con poner le quita el borde")
    check(sidecar["colocacion"].get("motor") == "capas"
          and json.loads((tmp / "sup.json").read_text(encoding="utf-8"))["colocacion"].get("motor") == "capas",
          "--colocacion capas: queda en el .json y actualizar la repite")
    # pestañas
    def fase(nombre, sub=None):
        pasos = [{"id": "EV-01", "tipo": "inicio", "carril": "A", "nombre": "Viene de antes"},
                 {"id": "ACT-01", "tipo": "tarea", "carril": "A", "nombre": f"Revisar {nombre}"},
                 {"id": "EV-02", "tipo": "fin", "carril": "B", "nombre": "Sigue"}]
        flujos = [{"de": "EV-01", "a": "ACT-01"}, {"de": "ACT-01", "a": "EV-02"}]
        if sub:
            pasos.insert(2, {"id": "ACT-02", "tipo": "subproceso", "carril": "B", "nombre": sub})
            flujos = [flujos[0], {"de": "ACT-01", "a": "ACT-02"}, {"de": "ACT-02", "a": "EV-02"}]
        return {"proceso": nombre, "carriles": ["A", "B"], "pasos": pasos, "flujos": flujos}
    libro = {"proceso": "Contratación", "paginas": [fase("Alta", "Evaluación"), fase("Evaluación")]}
    (tmp / "libro.json").write_text(json.dumps(libro, ensure_ascii=False), encoding="utf-8")
    run("validar", tmp / "libro.json")
    out = run("crear", tmp / "libro.json", esperado=png, env=env)
    top = ET.parse(tmp / "libro.drawio").getroot()
    check([(d.get("id"), d.get("name")) for d in top.findall("diagram")] == [("pagina-1", "Alta"), ("pagina-2", "Evaluación")]
          and 'link="data:page/id,pagina-2"' in (tmp / "libro.drawio").read_text(encoding="utf-8")
          and (env is not None or all((tmp / f"libro-{k}.png").is_file() for k in (1, 2))),
          "pestañas: un .drawio con una pestaña por fase, el subproceso enlaza con la suya y un PNG por pestaña")
    leido = json.loads(run("leer", tmp / "libro.drawio"))
    check([p["proceso"] for p in leido["paginas"]] == ["Alta", "Evaluación"] and leido["proceso"] == "Contratación",
          "pestañas: leer devuelve todas")
    (tmp / "cl.json").write_text(json.dumps({"pagina": "Evaluación", "cambios": [{"poner": {"id": "ACT-01", "nombre": "Evaluar ofertas"}}]},
                                            ensure_ascii=False), encoding="utf-8")
    out = run("actualizar", tmp / "libro.drawio", tmp / "cl.json", esperado=png, env=env)
    leido = json.loads(run("leer", tmp / "libro.drawio"))
    check(leido["paginas"][1]["pasos"][1]["nombre"] == "Evaluar ofertas" and leido["paginas"][0]["pasos"][1]["nombre"] == "Revisar Alta"
          and "pestaña 1" not in out and 'link="data:page/id,pagina-2"' in (tmp / "libro.drawio").read_text(encoding="utf-8"),
          "pestañas: actualizar cambia solo la pestaña que se dice")
    out = run("comparar", tmp / "libro.drawio")
    run("bpmn", tmp / "libro.drawio")
    check("Sin cambios" in out and (tmp / "libro-1.bpmn").is_file() and (tmp / "libro-2.bpmn").is_file(),
          "pestañas: comparar sin cambios y un .bpmn por pestaña")
    # importar y comparar con una referencia
    visio_ficticio.construir(tmp / "alta.vsdx")
    out = run("importar", tmp / "alta.vsdx", "-o", tmp / "imp" / "alta.json")
    imp = json.loads((tmp / "imp" / "alta.json").read_text(encoding="utf-8"))
    check(imp["carriles"] == ["Solicitante", "Técnico"] and imp.get("externos") == ["Registro mercantil"]
          and [(p["id"], p["tipo"], p["carril"]) for p in imp["pasos"]][:4] ==
          [("EV-01", "inicio", "Solicitante"), ("ACT-01", "tarea", "Solicitante"), ("ACT-02", "tarea", "Técnico"), ("GW-01", "exclusiva", "Técnico")]
          and {"de": "GW-01", "a": "EV-02", "etiqueta": "Sí"} in imp["flujos"] and imp.get("notas"),
          "importar un .vsdx: pasos con su tipo y carril, flujos con su etiqueta, el participante externo y la nota")
    run("crear", tmp / "imp" / "alta.json", esperado=png, env=env)
    run("bpmn", tmp / "imp" / "alta.drawio")
    run("importar", tmp / "imp" / "alta.bpmn", "-o", tmp / "imp" / "vuelta.json")
    vuelta = json.loads((tmp / "imp" / "vuelta.json").read_text(encoding="utf-8"))
    check(not dm.comparar(vuelta, json.loads((tmp / "imp" / "alta.json").read_text(encoding="utf-8"))),
          "importar el .bpmn que exporta la skill devuelve el mismo proceso, con sus códigos")
    out = run("comparar", tmp / "imp" / "alta.drawio", "--con", tmp / "alta.vsdx")
    check("Igual que alta.vsdx" in out, "comparar --con: igual que el Visio del que sale")
    ref = json.loads(json.dumps(vuelta))
    ref["pasos"][2]["carril"] = "Solicitante"
    ref["pasos"].append({"id": "ACT-09", "tipo": "sistema", "carril": "Técnico", "nombre": "Avisar al registro"})
    (tmp / "ref.json").write_text(json.dumps(ref, ensure_ascii=False), encoding="utf-8")
    out = run("comparar", tmp / "imp" / "alta.drawio", "--con", tmp / "ref.json")
    check("«Revisar solicitud»: lo hace «Solicitante» en la referencia y «Técnico» en el diagrama" in out
          and "falta «Avisar al registro»" in out, "comparar --con: el perfil equivocado y el paso que falta")
    # flujos pegados: la salida «No» ya no va a menos de HUECO de la «Sí»
    d = tmp / "pegados.drawio"
    run("crear", AQUI / "datos" / "puerta-otro-carril.json", "-o", d, esperado=2, env=entorno(sin_navegador=True))
    proc, geo, _ = dm.Fichero(str(d)).leer()
    caminos = [c for _, c in _caminos(proc, geo)]
    pegados = sum(1 for i, c in enumerate(caminos) for e in caminos[i + 1:] if en._pegados(c, e))
    check(not pegados, f"flujos pegados: por capas, dos salidas de una puerta no bajan a menos de {en.HUECO} px ({pegados})")


def crear_sin_json(tmp):
    """Si `crear` no puede guardar el .json, no deja un .drawio a medias: sin su .json no se podría actualizar."""
    (tmp / "solicitud.json").mkdir(parents=True)
    out = run("crear", AQUI / "datos" / "solicitud.json", "-o", tmp / "solicitud.drawio", esperado=1)
    check(not (tmp / "solicitud.drawio").exists() and "no se pudo guardar" in out,
          "crear: si no puede guardar el .json, no deja el .drawio a medias")


def servidor_mcp(tmp):
    """servidor_mcp.py: el motor como servidor MCP por stdio. Se presenta, lista las ocho órdenes, dibuja un proceso
    pasado como objeto con una ruta relativa a su carpeta, lo cambia (con la colocación por capas) y lo lee, lo compara
    con su propio JSON, lo exporta a BPMN y lo vuelve a importar, marca los errores como error (también una colocación que no existe), no se cae con una línea que
    no es JSON y no deja temporales."""
    tmp.mkdir(parents=True)
    temporales = tmp / "temporales"
    temporales.mkdir()
    proc = json.loads(EJEMPLO.read_text(encoding="utf-8"))
    drawio = "diagramas/solicitud.drawio"
    llama = lambda i, n, a: {"jsonrpc": "2.0", "id": i, "method": "tools/call", "params": {"name": n, "arguments": a}}
    mensajes = [{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18",
                 "capabilities": {}, "clientInfo": {"name": "selftest", "version": "1"}}},
                {"jsonrpc": "2.0", "method": "notifications/initialized"},
                {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
                llama(3, "crear", {"proceso": proc, "destino": drawio}),
                llama(4, "actualizar", {"drawio": drawio, "cambios": {"cambios": [
                    {"poner": {"id": "ACT-01", "nombre": "Registrar la solicitud"}}]}, "colocacion": "capas"}),
                llama(5, "leer", {"drawio": drawio}),
                llama(6, "crear", {"proceso": proc}),
                llama(7, "leer", {"drawio": "no-existe.drawio"}),
                llama(8, "comparar", {"drawio": drawio, "con": "diagramas/solicitud.json"}),
                llama(9, "crear", {"proceso": proc, "destino": "otro.drawio", "colocacion": "a ojo"}),
                llama(10, "bpmn", {"drawio": drawio, "salida": "diagramas/solicitud.bpmn"}),
                llama(11, "importar", {"fichero": "diagramas/solicitud.bpmn", "salida": "importado/solicitud.json"})]
    entrada = "\n".join(json.dumps(m, ensure_ascii=False) for m in mensajes) + "\nesto no es JSON\n"
    r = subprocess.run([sys.executable, str(SCRIPTS / "servidor_mcp.py")], input=entrada, capture_output=True,
                       text=True, encoding="utf-8", cwd=tmp, env=entorno(sin_navegador=True, temporales=temporales),
                       timeout=600)
    try:
        resp = {m.get("id"): m for m in map(json.loads, r.stdout.splitlines())}
    except json.JSONDecodeError:
        check(False, "servidor MCP: cada línea de la salida es JSON\n" + r.stdout + r.stderr)
        return
    def comprueba(cond, txt, salida=""):  # la salida del servidor, solo si falla
        check(cond, txt + ("" if cond or not salida else "\n" + salida))

    texto = lambda i: "".join(c["text"] for c in resp.get(i, {}).get("result", {}).get("content", []))
    error = lambda i: resp.get(i, {}).get("result", {}).get("isError")
    comprueba(resp.get(1, {}).get("result", {}).get("serverInfo", {}).get("name") == "diagramas" and len(resp) == 12,
          "servidor MCP: se presenta y responde a cada petición, no a la notificación", r.stdout + r.stderr)
    nombres = [h["name"] for h in resp.get(2, {}).get("result", {}).get("tools", [])]
    comprueba(nombres == ["validar", "crear", "actualizar", "leer", "comparar", "importar", "png", "bpmn"],
          f"servidor MCP: lista las ocho órdenes ({nombres})")
    comprueba(not error(3) and (tmp / drawio).is_file() and (tmp / "diagramas" / "solicitud.json").is_file()
          and str((tmp / drawio).resolve()) in texto(3),
          "servidor MCP: crear con el proceso como objeto y ruta relativa, y dice la ruta absoluta", texto(3))
    comprueba(not error(4) and not error(5) and "Registrar la solicitud" in texto(5),
          "servidor MCP: actualizar y leer", texto(4) + texto(5))
    comprueba(error(6) and "destino" in texto(6) and error(7) is True and error(9) and "colocacion" in texto(9)
          and not (tmp / "otro.drawio").exists(),
          "servidor MCP: los errores se marcan como error", texto(6) + texto(7) + texto(9))
    comprueba(8 in resp and "result" in resp[8], "servidor MCP: comparar con una referencia (con)", texto(8))
    importado = tmp / "importado" / "solicitud.json"
    comprueba(not error(10) and not error(11) and importado.is_file()
              and len(json.loads(importado.read_text(encoding="utf-8"))["pasos"]) == len(proc["pasos"]),
              "servidor MCP: bpmn e importar de vuelta, con los mismos pasos", texto(10) + texto(11))
    check(resp.get(None, {}).get("error", {}).get("code") == -32700,
          "servidor MCP: una línea que no es JSON no lo tumba")
    sobra = [p.name for p in temporales.iterdir()]
    check(not sobra, "servidor MCP: no deja temporales" + (": " + ", ".join(sobra) if sobra else ""))


def main_sin_navegador():
    """Con DIAGRAMAS_SIN_NAVEGADOR=1, lo que se puede hacer sin navegador: dibujar el .drawio (también en tramos),
    leerlo, compararlo, exportar el BPMN y validar."""
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="diagramas-sin-navegador-"))
    try:
        sin_navegador(tmp / "sin")
        servidor_mcp(tmp / "servidor mcp")
        resolucion_png(tmp / "resolucion")
        conexiones(tmp / "conexiones")
        etiquetas_de_puertas(tmp / "etiquetas")
        etiquetas_que_no_se_pisan(tmp / "etiquetas de flujo", entorno(sin_navegador=True))
        corredores_ortogonales(tmp / "corredores")
        tramos(tmp / "tramos", con_png=False)
        g3(tmp)
        (tmp / "tema").mkdir()
        tema(tmp / "tema")
        (tmp / "abanico").mkdir()
        abanico(tmp / "abanico", entorno(sin_navegador=True))
        mover_paso()
        nota_y_mensaje_apartados()
        borde_y_recto()
        columna_lado_y_mensaje()
        letra_de_tareas()
        estructura()
        leyenda()
        carriles_ajustados()
        retrocesos()
        crear_sin_json(tmp / "sin json")
        ordenes_nuevas(tmp / "ordenes", entorno(sin_navegador=True))
        malo = {"proceso": "x", "carriles": ["A"], "pasos": [{"id": "ACT-01", "tipo": "tareas", "carril": "B", "nombre": "x"}],
                "flujos": [{"de": "ACT-01", "a": "ACT-02"}]}
        (tmp / "malo.json").write_text(json.dumps(malo), encoding="utf-8")
        out = run("validar", tmp / "malo.json", esperado=1)
        check("desconocido" in out and "no está en «carriles»" in out and "no existe el paso ACT-02" in out,
              "validar: tipo, carril y flujo incorrectos")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    if fallos:
        print("\n" + "\n\n".join(fallos))
        sys.exit(1)
    print("\nTodo correcto (sin navegador: sin PNG ni pintor Mermaid).")


def main():
    for s in (sys.stdout, sys.stderr):
        s.reconfigure(encoding="utf-8", errors="replace")
    sys.path.insert(0, str(SCRIPTS))
    if SIN_NAVEGADOR:
        return main_sin_navegador()
    probar_mermaid()
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="diagramas-"))
    try:
        # sin navegador y procesos que no caben en una página
        sin_navegador(tmp / "sin")
        servidor_mcp(tmp / "servidor mcp")
        resolucion_png(tmp / "resolucion")
        conexiones(tmp / "conexiones")
        etiquetas_de_puertas(tmp / "etiquetas")
        etiquetas_que_no_se_pisan(tmp / "etiquetas de flujo")
        etiquetas_que_no_se_pisan(tmp / "etiquetas de flujo sin", entorno(sin_navegador=True))
        corredores_ortogonales(tmp / "corredores")
        png_viejo(tmp / "png viejo")
        tramos(tmp / "tramos")
        tramos(tmp / "tramos sin navegador", con_png=False)
        g3(tmp / "g3")
        for nombre, prueba in (("tema", tema), ("abanico", abanico),
                               ("abanico sin", lambda t: abanico(t, entorno(sin_navegador=True)))):
            (tmp / nombre).mkdir()
            prueba(tmp / nombre)
        mover_paso()
        nota_y_mensaje_apartados()
        borde_y_recto()
        columna_lado_y_mensaje()
        letra_de_tareas()
        estructura()
        leyenda()
        carriles_ajustados()
        retrocesos()
        crear_sin_json(tmp / "sin json")
        ordenes_nuevas(tmp / "ordenes")
        nota_y_etiqueta(tmp / "nota con el motor")
        d = tmp / "solicitud.drawio"
        # 1. crear
        run("validar", EJEMPLO)
        run("crear", EJEMPLO, "-o", tmp)
        check(d.exists() and (tmp / "solicitud.png").stat().st_size > 20000 and (tmp / "solicitud.json").exists(),
              "crear: .drawio, .png y .json")
        sidecar = json.loads((tmp / "solicitud.json").read_text(encoding="utf-8"))
        check(sidecar.get("colocacion", {}).get("modo") == "automatica", "crear: colocación automática con huella")
        leido = json.loads(run("leer", d).split("\naviso")[0])
        base = json.loads(EJEMPLO.read_text(encoding="utf-8"))
        sys.path.insert(0, str(SCRIPTS)); import drawio_modelo as dm
        check(dm.comparar(base, leido) == [], "leer: el .drawio devuelve el mismo proceso")
        run("crear", EJEMPLO, "-o", tmp, esperado=1)
        # salida cortada por una tubería (`crear … | head -1`): el .drawio y el PNG se escriben igual
        corta = tmp / "tuberia"
        corta.mkdir()
        p = subprocess.Popen(CLI + ["crear", str(EJEMPLO), "-o", str(corta)], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        p.stdout.close()
        err = p.stderr.read().decode("utf-8", "replace")
        p.wait()
        check(p.returncode == 0 and (corta / "solicitud.png").is_file() and "BrokenPipe" not in err,
              "crear: con la salida cerrada por quien la lee, escribe el .drawio y el PNG y sale con 0"
              + (f" (sale con {p.returncode}: {err.strip()[-160:]})" if p.returncode else ""))
        # 2. actualizar con colocación automática
        (tmp / "c1.json").write_text(json.dumps({"cambios": [
            {"poner": {"id": "ACT-09", "tipo": "tarea", "carril": "Técnico de la unidad gestora", "nombre": "Pedir aclaraciones"}},
            {"quitar_flujo": {"de": "ACT-04", "a": "GW-03"}}, {"flujo": {"de": "ACT-04", "a": "ACT-09"}},
            {"flujo": {"de": "ACT-09", "a": "GW-03"}}, {"poner": {"id": "ACT-06", "carril": "Técnico de la unidad gestora"}},
            {"quitar": "EV-04"}, {"flujo": {"de": "ACT-07", "a": "EV-05"}},
            {"flujo": {"de": "GW-04", "a": "EV-03", "etiqueta": "No favorable"}},
            {"carril": "Registro"},
            {"poner": {"id": "ACT-10", "tipo": "manual", "carril": "Registro", "nombre": "Archivar en papel"}},
            {"flujo": {"de": "ACT-10", "a": "EV-03"}}, {"quitar_flujo": {"de": "GW-04", "a": "EV-03"}},
            {"flujo": {"de": "GW-04", "a": "ACT-10", "etiqueta": "No favorable"}}]}), encoding="utf-8")
        out = run("actualizar", d, tmp / "c1.json")
        check("carril nuevo: «Registro»" in out and "paso quitado: EV-04" in out, "actualizar: informa de los cambios")
        check(run("comparar", d).startswith("Sin cambios"), "actualizar: el dibujo queda igual que el análisis")
        # 3. edición a mano en draw.io, guardada comprimida
        root, c = celdas(d)
        g = c["ACT-03"].find("mxGeometry"); x_movido = float(g.get("x")) + 60; g.set("x", str(x_movido))
        c["ACT-02"].set("value", "Revisar <b>la</b> documentación<br>aportada")
        carril = next(e for e in root if e.get("value") == "Técnico de la unidad gestora").get("id")
        n = ET.SubElement(root, "mxCell", {"id": "zZ1-2", "value": "Comprobar tasas", "vertex": "1", "parent": carril,
                                           "style": "shape=mxgraph.bpmn.task;taskMarker=abstract;html=1;"})
        ET.SubElement(n, "mxGeometry", {"x": "900", "y": "40", "width": "120", "height": "80", "as": "geometry"})
        r = ET.SubElement(root, "mxCell", {"id": "zZ1-3", "value": "¿Hay tasas?", "vertex": "1", "parent": carril,
                                           "style": "rhombus;whiteSpace=wrap;html=1;"})
        ET.SubElement(r, "mxGeometry", {"x": "1100", "y": "20", "width": "80", "height": "80", "as": "geometry"})
        for i, (s_, t_) in enumerate([("ACT-01", "zZ1-2"), ("zZ1-2", "ACT-02"), ("zZ1-2", "zZ1-3"), ("zZ1-3", "ACT-02")]):
            e = ET.SubElement(root, "mxCell", {"id": f"zZ1-{5 + i}" if i < 2 else f"zZ1-{20 + i}", "value": "", "edge": "1", "parent": "1", "source": s_,
                                               "target": t_, "style": "edgeStyle=orthogonalEdgeStyle;"})
            ET.SubElement(e, "mxGeometry", {"relative": "1", "as": "geometry"})
        et = ET.SubElement(root, "mxCell", {"id": "zZ1-9", "value": "si hay tasas", "vertex": "1", "parent": "zZ1-5", "style": "edgeLabel;"})
        ET.SubElement(et, "mxGeometry", {"relative": "1", "as": "geometry"})
        nota = ET.SubElement(root, "mxCell", {"id": "zZ1-8", "value": "Duda del cliente", "vertex": "1", "parent": "1", "style": "text;html=1;"})
        ET.SubElement(nota, "mxGeometry", {"x": "60", "y": "5", "width": "120", "height": "20", "as": "geometry"})
        full = ET.parse(d); full.getroot().find("diagram").remove(full.getroot().find("diagram/mxGraphModel"))
        modelo = ET.Element("mxGraphModel"); modelo.append(root)
        raw = urllib.parse.quote(ET.tostring(modelo, encoding="unicode"), safe="")
        co = zlib.compressobj(9, zlib.DEFLATED, -15)
        full.getroot().find("diagram").text = base64.b64encode(co.compress(raw.encode()) + co.flush()).decode()
        full.write(d, encoding="utf-8")
        run("actualizar", d, tmp / "c1.json", esperado=3)
        check(True, "actualizar: se niega mientras haya cambios a mano sin aceptar")
        out = run("comparar", d, esperado=3)
        check("código asignado: ACT-11" in out and "código asignado: GW-05" in out and "«Revisar la documentación aportada»" in out
              and "flujo nuevo: ACT-01 → ACT-11 «si hay tasas»" in out and "nota en el dibujo (sale en el PNG): «Duda del cliente»" in out,
              "comparar: códigos para lo añadido, etiquetas HTML limpias, notas listadas, fichero comprimido")
        _, c = celdas(d)
        check("mxgraph.bpmn.gateway2" in c["GW-05"].get("style", ""), "comparar: un rombo de draw.io pasa a puerta BPMN")
        run("comparar", d, "--aceptar")
        sidecar = json.loads((tmp / "solicitud.json").read_text(encoding="utf-8"))
        check(sidecar["colocacion"]["modo"] == "manual", "comparar --aceptar: la colocación pasa a manual")
        # 4. actualizar respetando lo movido a mano
        (tmp / "c2.json").write_text(json.dumps({"cambios": [
            {"poner": {"id": "ACT-12", "tipo": "sistema", "carril": "Aplicación", "nombre": "Calcular tasa"}},
            {"quitar_flujo": {"de": "ACT-11", "a": "ACT-02"}}, {"flujo": {"de": "ACT-11", "a": "ACT-12"}},
            {"flujo": {"de": "ACT-12", "a": "ACT-02"}}, {"poner": {"id": "ACT-08", "tipo": "tarea"}}]}), encoding="utf-8")
        out = run("actualizar", d, tmp / "c2.json")
        _, c = celdas(d)
        check("se ha respetado la colocación" in out, "actualizar: modo manual")
        x_ahora = float(c["ACT-03"].find("mxGeometry").get("x"))
        check(x_ahora in (x_movido, x_movido + dm.COLUMNA), "actualizar (manual): lo movido a mano sigue donde se dejó")
        check(run("comparar", d).startswith("Sin cambios"), "actualizar (manual): el dibujo queda igual que el análisis")
        check("Duda del cliente" in (d.read_text(encoding="utf-8")), "actualizar (manual): conserva las notas del analista")
        # 5. BPMN 2.0
        run("bpmn", d)
        b = ET.parse(tmp / "solicitud.bpmn").getroot()
        ns = {"bpmn": "http://www.omg.org/spec/BPMN/20100524/MODEL", "bpmndi": "http://www.omg.org/spec/BPMN/20100524/DI"}
        nodos = [e.get("id") for e in b.find("bpmn:process", ns) if e.tag.split("}")[1] not in ("laneSet", "sequenceFlow")]
        formas = {e.get("bpmnElement") for e in b.iter(f"{{{ns['bpmndi']}}}BPMNShape")}
        aristas = {e.get("bpmnElement"): len(list(e)) for e in b.iter(f"{{{ns['bpmndi']}}}BPMNEdge")}
        flujos = [e.get("id") for e in b.iter(f"{{{ns['bpmn']}}}sequenceFlow")]
        check(all(n in formas for n in nodos) and all(aristas.get(f, 0) >= 2 for f in flujos) and len(nodos) >= 18,
              "bpmn: cada paso con su forma y cada flujo con su trazado")
        # 6. posiciones dadas (ingeniería inversa)
        pos = json.loads(EJEMPLO.read_text(encoding="utf-8"))
        for i, p in enumerate(pos["pasos"]):
            p["posicion"] = [100 + 150 * i, 50]
        (tmp / "pos.json").write_text(json.dumps(pos), encoding="utf-8")
        run("crear", tmp / "pos.json", "-o", tmp / "pos.drawio")
        check(dm.comparar(base, dm.leer(str(tmp / "pos.drawio"))[0]) == [], "crear con posiciones dadas")
        importado = {"proceso": "Posiciones importadas", "carriles": ["Aplicación"],
                     "pasos": [{"id": "ACT-10", "tipo": "tarea", "carril": "Aplicación", "nombre": "Preparar", "posicion": [100, 50]},
                               {"id": "ACT-11", "tipo": "tarea", "carril": "Aplicación", "nombre": "Revisar", "posicion": [350, 50]}],
                     "flujos": [{"de": "ACT-10", "a": "ACT-11"}, {"de": "ACT-11", "a": "ACT-10", "etiqueta": "Corregir"}]}
        (tmp / "importado.json").write_text(json.dumps(importado), encoding="utf-8")
        run("crear", tmp / "importado.json", "-o", tmp / "importado.drawio")
        proc_importado, geo_importado, _ = dm.leer(str(tmp / "importado.drawio"))
        check(all(not pts for pts in geo_importado["flujos"])
              and geo_importado["pasos"]["ACT-11"][0] - geo_importado["pasos"]["ACT-10"][0] == 250,
              "crear con posiciones importadas: conserva los centros y no añade corredores al retorno")
        automatico = {"proceso": "Ciclo automático", "carriles": ["Aplicación"],
                      "pasos": [{"id": "ACT-20", "tipo": "tarea", "carril": "Aplicación", "nombre": "Revisar"},
                                {"id": "ACT-21", "tipo": "tarea", "carril": "Aplicación", "nombre": "Corregir"}],
                      "flujos": [{"de": "ACT-20", "a": "ACT-21"},
                                 {"de": "ACT-21", "a": "ACT-20", "etiqueta": "Corregir"}]}
        (tmp / "automatico.json").write_text(json.dumps(automatico), encoding="utf-8")
        run("crear", tmp / "automatico.json", "-o", tmp / "automatico.drawio")
        check(not retornos_solapados(tmp / "automatico.drawio")
              and not conexiones_falsas(tmp / "automatico.drawio"),
              "crear automático: separa un retorno y mantiene conexiones ortogonales")
        import colocacion as co
        check(co._cruces_tramos([(0, 5), (10, 5)], [(5, 0), (5, 10)]) == 1
              and co._cruces_tramos([(5, 0), (5, 10)], [(0, 5), (10, 5)]) == 1,
              "colocación: cuenta cruces ortogonales en ambas orientaciones")
        convergente = [(20, 0), (20, 20), (32, 20)]
        misma_entrada = [(0, 0), (0, 20), (32, 20)]
        corredor_ajeno = [(100, 0), (100, 20), (70, 20), (70, 40), (30, 40), (30, 20), (60, 20), (72, 20)]
        ruta_con_corredor = [(0, 0), (0, 20), (30, 20), (30, 40), (60, 40), (60, 20), (72, 20)]
        check(co._solape_tramos(convergente, misma_entrada) == 12
              and co._solape_ambiguo(convergente, misma_entrada, destino_comun=True) == 0
              and co._solape_ambiguo(ruta_con_corredor, corredor_ajeno, destino_comun=True) > 0,
              "colocación: tolera solo el tramo terminal compartido, no un corredor ajeno interior")
        # 7b. varias páginas: actualizar solo toca la primera
        pag = tmp / "sub" / "dos.drawio"
        run("crear", EJEMPLO, "-o", pag)
        t = ET.parse(pag); extra = ET.SubElement(t.getroot(), "diagram", {"id": "p2", "name": "Página-2"})
        ET.SubElement(ET.SubElement(ET.SubElement(extra, "mxGraphModel"), "root"), "mxCell", {"id": "0"})
        t.write(pag, encoding="utf-8")
        (tmp / "c3.json").write_text(json.dumps({"cambios": [{"renombrar_carril": ["Aplicación", "Plataforma"]},
                                                              {"poner": {"id": "ACT-01", "nombre": "Registrar la solicitud"}}]}), encoding="utf-8")
        out = run("actualizar", pag, tmp / "c3.json")
        check("Página-2" in pag.read_text(encoding="utf-8"), "actualizar: conserva las demás páginas del fichero")
        check("carril renombrado: «Aplicación» → «Plataforma»" in out and "cambia de carril" not in out,
              "actualizar: un carril renombrado se informa en una línea")
        (tmp / "c4.json").write_text(json.dumps({"cambios": [{"poner": {"id": "ACT-99", "nombre": "Solo nombre"}}]}), encoding="utf-8")
        check("le falta: tipo, carril" in run("actualizar", pag, tmp / "c4.json", esperado=1), "actualizar: paso nuevo incompleto")
        (tmp / "c5.json").write_text(json.dumps({"cambios": [{"poner": {"id": "ACT-98", "tipo": "tarea", "carril": "Aplicaciones", "nombre": "x"}}]}), encoding="utf-8")
        check("no existe" in run("actualizar", pag, tmp / "c5.json", esperado=1), "actualizar: carril inexistente es un error")
        run("bpmn", pag)
        bb = (pag.with_suffix(".bpmn")).read_text(encoding="utf-8")
        check('boundaryEvent id="EV-02"' in bb and 'attachedToRef="ACT-04"' in bb, "bpmn: el plazo se exporta como evento de borde")
        check(run("validar", EJEMPLO).startswith("OK"), "validar: dice OK cuando está bien")
        # 8. nada se pisa, tipos BPMN, flujo por defecto, participantes externos y notas
        ped = tmp / "pedido" / "pedido.drawio"
        run("crear", PEDIDO, "-o", ped)
        base_p = json.loads(PEDIDO.read_text(encoding="utf-8"))
        check(dm.comparar(base_p, dm.leer(str(ped))[0]) == [],
              "pedido: el .drawio devuelve el mismo proceso (tipos nuevos, por defecto, externos y notas)")
        limpio = tmp / "limpio" / "solicitud.drawio"
        run("crear", EJEMPLO, "-o", limpio)
        check(solapes(limpio) == [] and solapes(ped) == [], "colocación: ninguna forma, etiqueta o nota se pisa "
              + "; ".join(solapes(limpio) + solapes(ped)))
        run("bpmn", ped)
        bb = ped.with_suffix(".bpmn").read_text(encoding="utf-8")
        check(all(t in bb for t in ("<bpmn:timerEventDefinition/></bpmn:startEvent>", "<bpmn:scriptTask", "<bpmn:callActivity",
                                    ' default="Flujo_', '<bpmn:participant id="Externo_1" name="ERP de compras"/>',
                                    "<bpmn:messageFlow", "<bpmn:textAnnotation", "<bpmn:association", "<bpmndi:BPMNLabel>")),
              "bpmn: inicio con temporizador, script, llamada, flujo por defecto, participante externo, mensaje y nota")
        # cambios con la colocación hecha a mano
        t = ET.parse(ped); r2 = t.getroot().find("diagram/mxGraphModel/root")
        g2 = next(e for e in r2 if e.get("id") == "ACT-01").find("mxGeometry"); g2.set("y", str(float(g2.get("y")) + 10))
        t.write(ped, encoding="utf-8")
        run("comparar", ped, "--aceptar")
        (tmp / "c6.json").write_text(json.dumps({"cambios": [
            {"externo": "Banco"}, {"flujo": {"de": "ACT-01", "a": "Banco", "etiqueta": "Consultar saldo"}},
            {"nota": {"paso": "ACT-02", "texto": "Revisa importes y proveedor"}},
            {"quitar_nota": {"paso": "ACT-04", "texto": "Si el ERP no responde, no se reintenta"}},
            {"flujo": {"de": "GW-02", "a": "EV-04", "defecto": False}}]}), encoding="utf-8")
        out = run("actualizar", ped, tmp / "c6.json")
        check("participante externo nuevo: «Banco»" in out and "nota nueva en ACT-02" in out and "nota quitada de ACT-04" in out
              and "deja de ser el flujo por defecto" in out and "se ha respetado la colocación" in out,
              "actualizar (manual): externo, nota, flujo de mensaje y flujo por defecto")
        check(run("comparar", ped).startswith("Sin cambios"), "actualizar (manual): el dibujo queda igual que el análisis")
        (tmp / "c7.json").write_text(json.dumps({"cambios": [{"quitar_externo": "Banco"}, {"quitar": "ACT-02"},
            {"flujo": {"de": "GW-01", "a": "ACT-03", "etiqueta": "Sí"}}]}), encoding="utf-8")
        out = run("actualizar", ped, tmp / "c7.json")
        check("participante externo quitado: «Banco»" in out and "nota quitada de ACT-02" in out
              and run("comparar", ped).startswith("Sin cambios"), "actualizar (manual): quitar un externo y un paso con nota")
        # datos de Appian en el diagrama y en el BPMN; notas de texto largo
        datos_de_appian(tmp)
        nota_larga(tmp)
        # 9. la etiqueta de un evento va al lado por el que no llega ningún flujo
        rev = {"proceso": "Revisión", "carriles": ["Revisor", "Aplicación"],
               "pasos": [{"id": "EV-01", "tipo": "inicio", "carril": "Revisor", "nombre": "Solicitud registrada"},
                         {"id": "ACT-01", "tipo": "tarea", "carril": "Revisor", "nombre": "Revisar solicitud"},
                         {"id": "ACT-02", "tipo": "sistema", "carril": "Aplicación", "nombre": "Guardar decisión"},
                         {"id": "GW-01", "tipo": "exclusiva", "carril": "Aplicación", "nombre": "¿Aprobada?"},
                         {"id": "EV-02", "tipo": "mensaje", "carril": "Aplicación", "nombre": "Avisar aprobación al solicitante"},
                         {"id": "EV-03", "tipo": "mensaje", "carril": "Aplicación", "nombre": "Avisar rechazo al solicitante"},
                         {"id": "EV-04", "tipo": "fin", "carril": "Aplicación", "nombre": "Revisión resuelta"}],
               "flujos": [{"de": "EV-01", "a": "ACT-01"}, {"de": "ACT-01", "a": "ACT-02"}, {"de": "ACT-02", "a": "GW-01"},
                          {"de": "GW-01", "a": "EV-02", "etiqueta": "Sí"}, {"de": "GW-01", "a": "EV-03", "etiqueta": "No"},
                          {"de": "EV-02", "a": "EV-04"}, {"de": "EV-03", "a": "EV-04"}]}
        (tmp / "rev.json").write_text(json.dumps(rev), encoding="utf-8")
        run("crear", tmp / "rev.json", "-o", tmp / "rev", "--colocacion", "mermaid")   # el caso es de Mermaid
        proc_r, geo_r, _ = dm.leer(str(tmp / "rev" / "rev.drawio"))
        por_debajo = [f["a"] for i, f in enumerate(proc_r["flujos"]) if f["a"].startswith("EV")
                      and geo_r["flujos"][i] and geo_r["flujos"][i][-1][1] > geo_r["pasos"][f["a"]][1] + 25]
        check(por_debajo and all(geo_r["etiquetas"].get(e) == "arriba" for e in por_debajo) and not solapes(tmp / "rev" / "rev.drawio"),
              f"etiquetas: los eventos a los que llega un flujo por debajo llevan la etiqueta encima ({', '.join(por_debajo) or 'ninguno'})")
        # 10. un proceso muy largo: aviso de ancho y detalle a 2x al regenerar el PNG completo
        largo = {"proceso": "Largo", "carriles": ["Aplicación"],
                 "pasos": [{"id": "EV-01", "tipo": "inicio", "carril": "Aplicación", "nombre": "Inicio"}] +
                          [{"id": f"ACT-{i:02d}", "tipo": "sistema", "carril": "Aplicación", "nombre": f"Paso {i}"} for i in range(1, 25)] +
                          [{"id": "EV-02", "tipo": "fin", "carril": "Aplicación", "nombre": "Fin"}],
                 "flujos": [{"de": "EV-01", "a": "ACT-01"}] + [{"de": f"ACT-{i:02d}", "a": f"ACT-{i + 1:02d}"} for i in range(1, 24)] +
                           [{"de": "ACT-24", "a": "EV-02"}]}
        (tmp / "largo.json").write_text(json.dumps(largo), encoding="utf-8")
        out = run("crear", tmp / "largo.json", "-o", tmp / "largo")
        from struct import unpack
        ancho_png = unpack(">I", (tmp / "largo" / "largo.png").read_bytes()[16:20])[0]
        ancho_dibujo = dm.Fichero(str(tmp / "largo" / "largo.drawio")).hojas_png()[0][1]
        dimensiones = unpack(">II", (tmp / "largo" / "largo.png").read_bytes()[16:24])
        run("png", tmp / "largo" / "largo.drawio")
        check("aviso: el diagrama mide" in out and ancho_png >= 2 * ancho_dibujo
              and dimensiones == unpack(">II", (tmp / "largo" / "largo.png").read_bytes()[16:24]),
              f"ancho: aviso y PNG completo a 2x ({ancho_png} px), también al regenerar")
        # 7. errores de validación
        malo = {"proceso": "x", "carriles": ["A"], "pasos": [{"id": "ACT-01", "tipo": "tareas", "carril": "B", "nombre": "x"}],
                "flujos": [{"de": "ACT-01", "a": "ACT-02"}]}
        (tmp / "malo.json").write_text(json.dumps(malo), encoding="utf-8")
        out = run("validar", tmp / "malo.json", esperado=1)
        check("desconocido" in out and "no está en «carriles»" in out and "no existe el paso ACT-02" in out,
              "validar: tipo, carril y flujo incorrectos")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    if fallos:
        print("\n" + "\n\n".join(fallos))
        sys.exit(1)
    print("\nTodo correcto.")


# ---------------------------------------------------------------- pintor Mermaid
def probar_mermaid():
    """mermaid.py: valida los .mmd y los bloques mermaid de un Markdown, avisa de los diagramas demasiado anchos y
    no escribe nada fuera de su carpeta de salida (ni temporales)."""
    script = SCRIPTS / "mermaid.py"
    check(script.is_file(), "mermaid: el pintor Mermaid está en la skill de diagramas")
    if not script.is_file():
        return
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="mermaid-"))
    try:
        carpeta = tmp / "Carpeta con espacios" / "Gestión app"
        temporales = tmp / "temporales"  # la carpeta temporal del sistema para el pintor: tiene que acabar vacía
        carpeta.mkdir(parents=True)
        temporales.mkdir()
        entorno = dict(os.environ, TMPDIR=str(temporales), TEMP=str(temporales), TMP=str(temporales))

        def pinta(*args):
            r = subprocess.run([sys.executable, str(script), *map(str, args)], capture_output=True, text=True,
                               encoding="utf-8", env=entorno)
            if r.returncode == 2:
                print(r.stdout + r.stderr); sys.exit(2)
            return r.returncode, r.stdout + r.stderr

        def comprueba(cond, texto, out):  # la salida del pintor, solo si falla
            check(cond, texto + ("" if cond else "\n" + out))

        valido = carpeta / "estados.mmd"
        valido.write_text("stateDiagram-v2\n    [*] --> Borrador\n    Borrador --> EnRevision: Unidad envía\n"
                          "    EnRevision --> [*]\n    EnRevision: En revisión\n", encoding="utf-8")
        roto = carpeta / "roto.mmd"
        roto.write_text("flowchart LR\n    A[Inicio] --> B[[[Sin cerrar\n", encoding="utf-8")
        ancho = carpeta / "ancho.mmd"
        ancho.write_text("flowchart LR\n    " + " --> ".join(f"P{i}[Paso {i}]" for i in range(1, 25)) + "\n", encoding="utf-8")
        lineas = ["# Documento", "", "```mermaid", "stateDiagram-v2", "    [*] --> Borrador", "    Borrador --> [*]",
                  "```", "", "Texto entre los dos diagramas.", "", "Otro párrafo.", "```mermaid", "flowchart LR",
                  "    A[Inicio] --> B[[[Sin cerrar", "```", ""]
        assert lineas[11] == "```mermaid"
        doc = carpeta / "documento.md"
        doc.write_text("\n".join(lineas), encoding="utf-8")
        antes = sorted(p.name for p in carpeta.iterdir())

        c, out = pinta("--check", valido)
        comprueba(c == 0 and "OK" in out and "px de ancho" not in out, "mermaid --check: un .mmd válido sale con 0", out)
        c, out = pinta("--check", roto)
        comprueba(c == 1 and "roto.mmd" in out, "mermaid --check: uno con un error de sintaxis sale con 1", out)
        c, out = pinta("--md", doc)
        comprueba(c == 1 and "línea 12" in out and "línea 3" not in out,
                  "mermaid --md: dice en qué línea empieza el bloque roto, y solo ese", out)
        c, out = pinta("--check", ancho)
        comprueba(c == 0 and "px de ancho" in out, "mermaid: avisa de un diagrama de más de 1.600 px de ancho", out)
        check(sorted(p.name for p in carpeta.iterdir()) == antes, "mermaid --check y --md: no escriben nada")
        imagenes = carpeta / "imágenes"
        c, out = pinta(valido, "--svg", "-o", imagenes)
        png = imagenes / "estados.png"
        comprueba(c == 0 and png.is_file() and png.stat().st_size > 2000
                  and sorted(p.name for p in imagenes.iterdir()) == ["estados.png", "estados.svg"],
                  "mermaid: PNG y SVG en la carpeta de salida, y nada más", out)
        sobra = [p.name for p in temporales.iterdir()]
        check(sorted(p.name for p in carpeta.iterdir()) == sorted(antes + ["imágenes"]) and not sobra,
              "mermaid: nada fuera de la carpeta de salida, ni temporales" + (": " + ", ".join(sobra) if sobra else ""))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
