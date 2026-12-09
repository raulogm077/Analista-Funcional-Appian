#!/usr/bin/env python3
"""Servidor MCP (stdio) del motor de diagramas draw.io: las órdenes de diagrama.py como herramientas.

Lo arranca el plugin desde .mcp.json («diagramas»), y cualquier skill o proyecto dibuja con mcp__diagramas__* sin
conocer las rutas de esta skill. No dibuja nada por su cuenta: cada herramienta llama a diagrama.py con el mismo
Python que arrancó el servidor y devuelve su salida y su código (0 bien, 1 error o cambios pendientes, 2 sin PNG).

Sin dependencias: JSON-RPC 2.0 por stdin/stdout, un mensaje por línea, como pide el transporte stdio de MCP.

  python3 servidor_mcp.py        # lo arranca el cliente MCP; a mano solo para probarlo

Las rutas relativas se resuelven desde la carpeta en la que arranca el servidor (la del proyecto en Claude Code);
la salida dice siempre la ruta absoluta. Un proceso o unos cambios pasados como objeto van a un fichero temporal
fuera del proyecto, que se borra al terminar.
"""
import json, os, pathlib, re, subprocess, sys, tempfile
sys.dont_write_bytecode = True

AQUI = pathlib.Path(__file__).resolve().parent
DIAGRAMA = AQUI / "diagrama.py"
PROTOCOLOS = ("2025-06-18", "2025-03-26", "2024-11-05")
VERSION = "1.0"

_PROCESO = {"type": "object", "description": "El proceso en el formato de la skill appian-diagramas-bpmn: proceso, "
            "carriles, pasos y flujos (externos, notas, supuestos y tramos, opcionales), o un libro con «paginas»: un "
            "proceso por pestaña, para un .drawio con una pestaña por fase."}
_RUTA_PROCESO = {"type": "string", "description": "Ruta de un .json con el proceso. En lugar de «proceso»."}
_DRAWIO = {"type": "string", "description": "Ruta del .drawio."}
_COLOCACION = {"type": "string", "enum": ["auto", "drawio", "mermaid", "capas", "elegir"],
               "description": "Cómo se colocan los pasos. Por defecto, auto: el orden y las columnas los decide el motor "
               "de draw.io y los carriles, la herramienta (sin navegador, por capas). «elegir» prueba Mermaid y por "
               "capas y se queda con la que deja menos cruces."}

HERRAMIENTAS = [
    {"name": "validar",
     "description": "Comprueba un proceso sin dibujarlo: tipos, carriles, flujos y si está incompleto (falta un "
                    "inicio o un fin, pasos sin entrada o salida, decisiones con salidas sin etiqueta…).",
     "inputSchema": {"type": "object", "properties": {"proceso": _PROCESO, "ruta_proceso": _RUTA_PROCESO}}},
    {"name": "crear",
     "description": "Dibuja un proceso nuevo: escribe X.drawio (editable en draw.io), X.png (uno por tramo) y X.json "
                    "en «destino». No sobrescribe un .drawio que ya exista: para cambiarlo, «actualizar».",
     "inputSchema": {"type": "object", "properties": {
         "proceso": _PROCESO, "ruta_proceso": _RUTA_PROCESO,
         "destino": {"type": "string", "description": "Carpeta (p. ej. analisis/diagramas) o ruta .drawio. "
                     "Obligatorio si el proceso va como objeto."},
         "nombre": {"type": "string", "description": "Nombre de los ficheros (sin extensión) si «destino» es una "
                    "carpeta y el proceso va como objeto. Por defecto, el del proceso."},
         "forzar": {"type": "boolean", "description": "Rehace un .drawio que ya existe y descarta lo hecho a mano. "
                    "Pregunta al usuario antes de usarlo."},
         "colocacion": _COLOCACION}}},
    {"name": "actualizar",
     "description": "Aplica cambios a un .drawio respetando lo colocado a mano: una lista «cambios» (poner, quitar, "
                    "flujo, quitar_flujo, carril, renombrar_carril, proceso, externo, nota…) o el proceso completo. "
                    "Se niega si hay cambios hechos a mano sin aceptar (antes, «comparar»).",
     "inputSchema": {"type": "object", "required": ["drawio"], "properties": {
         "drawio": _DRAWIO,
         "cambios": {"type": "object", "description": "{\"cambios\": [...]} o el proceso completo."},
         "ruta_cambios": {"type": "string", "description": "Ruta de un .json con los cambios. En lugar de «cambios»."},
         "forzar": {"type": "boolean", "description": "Descarta lo hecho a mano. Pregunta antes de usarlo."},
         "recolocar": {"type": "boolean", "description": "Coloca todo de nuevo aunque se haya colocado a mano. "
                       "Pregunta antes de usarlo."},
         "colocacion": _COLOCACION}}},
    {"name": "leer",
     "description": "Devuelve el proceso de un .drawio en JSON (un paso y un flujo por línea). Úsalo en lugar de "
                    "leer el XML, que es largo y caro.",
     "inputSchema": {"type": "object", "required": ["drawio"], "properties": {
         "drawio": _DRAWIO, "posiciones": {"type": "boolean", "description": "Incluye la posición de cada forma."}}}},
    {"name": "comparar",
     "description": "Dice qué se cambió a mano en draw.io respecto a X.json. Con «aceptar», lo incorpora a X.json "
                    "y regenera el PNG. Con «con», qué cambia respecto a una referencia (el diagrama aprobado).",
     "inputSchema": {"type": "object", "required": ["drawio"], "properties": {
         "drawio": _DRAWIO, "aceptar": {"type": "boolean"},
         "json": {"type": "boolean", "description": "Respuesta en JSON en lugar de texto."},
         "con": {"type": "string", "description": "Ruta de la referencia: .json, .drawio, .vsdx o .bpmn."}}}},
    {"name": "importar",
     "description": "Pasa un diagrama aprobado (Visio .vsdx o .bpmn) al JSON de la skill, para repasarlo y dibujarlo "
                    "con «crear». No sobrescribe un .json que ya exista.",
     "inputSchema": {"type": "object", "required": ["fichero"], "properties": {
         "fichero": {"type": "string", "description": "Ruta del .vsdx o del .bpmn."},
         "salida": {"type": "string", "description": "Ruta del .json o carpeta. Por defecto, junto al fichero."},
         "forzar": {"type": "boolean", "description": "Reescribe el .json si ya existe. Pregunta antes de usarlo."}}}},
    {"name": "png",
     "description": "Vuelve a generar X.png (o X-1.png, X-2.png… si va en tramos). Necesita Playwright y un navegador.",
     "inputSchema": {"type": "object", "required": ["drawio"], "properties": {"drawio": _DRAWIO}}},
    {"name": "bpmn",
     "description": "Exporta el proceso a BPMN 2.0 con posiciones, uno con el proceso entero aunque vaya en tramos.",
     "inputSchema": {"type": "object", "required": ["drawio"], "properties": {
         "drawio": _DRAWIO, "salida": {"type": "string", "description": "Ruta del .bpmn. Por defecto, X.bpmn."}}}},
]


class ErrorDeUso(Exception):
    pass


def _ruta(texto):
    return str(pathlib.Path(os.path.expanduser(texto)).resolve())


def _temporal(objeto, nombre, carpeta):
    nombre = re.sub(r"[^\w\- ()]+", "", nombre or "", flags=re.UNICODE).strip() or "proceso"
    ruta = pathlib.Path(carpeta) / f"{nombre}.json"
    with open(ruta, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(objeto, ensure_ascii=False))
    return str(ruta)


def _entrada(args, objeto, ruta, nombre, carpeta, que):
    if args.get(objeto) is not None and args.get(ruta):
        raise ErrorDeUso(f"pasa «{objeto}» o «{ruta}», no los dos")
    if args.get(objeto) is not None:
        if not isinstance(args[objeto], dict):
            raise ErrorDeUso(f"«{objeto}» tiene que ser un objeto JSON")
        return _temporal(args[objeto], nombre, carpeta)
    if args.get(ruta):
        return _ruta(args[ruta])
    raise ErrorDeUso(f"falta {que}: «{objeto}» o «{ruta}»")


def _colocacion(args):
    valor = args.get("colocacion")
    if valor and valor not in _COLOCACION["enum"]:
        raise ErrorDeUso(f"«colocacion» es una de: {', '.join(_COLOCACION['enum'])}")
    return ["--colocacion", valor] if valor else []


def orden(nombre, args, carpeta):
    """Los argumentos de diagrama.py para una herramienta. Los ficheros temporales van a «carpeta»."""
    if nombre == "validar":
        return ["validar", _entrada(args, "proceso", "ruta_proceso", None, carpeta, "el proceso")]
    if nombre == "crear":
        if args.get("proceso") is not None and not args.get("destino"):
            raise ErrorDeUso("con el proceso como objeto, «destino» es obligatorio (una carpeta o una ruta .drawio)")
        base = args.get("nombre") or (args.get("proceso") or {}).get("proceso")
        r = ["crear", _entrada(args, "proceso", "ruta_proceso", base, carpeta, "el proceso")]
        if args.get("destino"):
            r += ["-o", _ruta(args["destino"])]
        return r + (["--forzar"] if args.get("forzar") else []) + _colocacion(args)
    if nombre == "importar":
        if not args.get("fichero"):
            raise ErrorDeUso("falta «fichero»")
        r = ["importar", _ruta(args["fichero"])] + (["-o", _ruta(args["salida"])] if args.get("salida") else [])
        return r + (["--forzar"] if args.get("forzar") else [])
    if not args.get("drawio"):
        raise ErrorDeUso("falta «drawio»")
    drawio = _ruta(args["drawio"])
    if nombre == "actualizar":
        r = ["actualizar", drawio, _entrada(args, "cambios", "ruta_cambios", "cambios", carpeta, "los cambios")]
        return r + [f"--{k}" for k in ("forzar", "recolocar") if args.get(k)] + _colocacion(args)
    if nombre == "leer":
        return ["leer", drawio] + (["--posiciones"] if args.get("posiciones") else [])
    if nombre == "comparar":
        return ["comparar", drawio] + [f"--{k}" for k in ("aceptar", "json") if args.get(k)] + \
            (["--con", _ruta(args["con"])] if args.get("con") else [])
    if nombre == "png":
        return ["png", drawio]
    if nombre == "bpmn":
        return ["bpmn", drawio] + (["-o", _ruta(args["salida"])] if args.get("salida") else [])
    raise ErrorDeUso(f"no hay ninguna herramienta «{nombre}»")


def ejecutar(nombre, args):
    """Llama a diagrama.py y devuelve el resultado de tools/call."""
    with tempfile.TemporaryDirectory(prefix="diagramas-mcp-") as carpeta:
        try:
            argumentos = orden(nombre, args or {}, carpeta)
        except ErrorDeUso as e:
            return {"content": [{"type": "text", "text": f"ERROR: {e}"}], "isError": True}
        env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1")
        r = subprocess.run([sys.executable, str(DIAGRAMA), *argumentos], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", env=env, stdin=subprocess.DEVNULL)
    texto = (r.stdout + ("\n" if r.stdout and r.stderr else "") + r.stderr).strip() or "(sin salida)"
    if r.returncode == 2:
        texto += "\n(código 2: falta Playwright o un navegador; lo demás está hecho, sin PNG)"
    return {"content": [{"type": "text", "text": texto}], "isError": r.returncode == 1}


def responder(mensaje):
    """La respuesta a un mensaje JSON-RPC, o None si es una notificación."""
    metodo, ident = mensaje.get("method"), mensaje.get("id")
    if ident is None:
        return None
    params = mensaje.get("params") or {}
    if metodo == "initialize":
        pedido = params.get("protocolVersion")
        resultado = {"protocolVersion": pedido if pedido in PROTOCOLOS else PROTOCOLOS[0],
                     "capabilities": {"tools": {}},
                     "serverInfo": {"name": "diagramas", "version": VERSION},
                     "instructions": "Motor de diagramas BPMN en draw.io de la skill appian-diagramas-bpmn. El formato "
                                     "del proceso y de los cambios está en su SKILL.md. Pregunta antes de usar "
                                     "«forzar» o «recolocar»."}
    elif metodo == "ping":
        resultado = {}
    elif metodo == "tools/list":
        resultado = {"tools": HERRAMIENTAS}
    elif metodo == "tools/call":
        resultado = ejecutar(params.get("name"), params.get("arguments"))
    else:
        return {"jsonrpc": "2.0", "id": ident, "error": {"code": -32601, "message": f"método desconocido: {metodo}"}}
    return {"jsonrpc": "2.0", "id": ident, "result": resultado}


def main():
    entrada = open(sys.stdin.fileno(), encoding="utf-8", errors="replace", closefd=False)
    salida = open(sys.stdout.fileno(), "w", encoding="utf-8", newline="\n", closefd=False)
    for linea in entrada:
        if not linea.strip():
            continue
        try:
            mensaje = json.loads(linea)
        except json.JSONDecodeError:
            respuesta = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "JSON no válido"}}
        else:
            try:
                respuesta = responder(mensaje) if isinstance(mensaje, dict) else \
                    {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "petición no válida"}}
            except Exception as e:  # noqa: BLE001 — un fallo no tumba el servidor
                respuesta = {"jsonrpc": "2.0", "id": mensaje.get("id"),
                             "error": {"code": -32603, "message": f"{type(e).__name__}: {e}"}}
        if respuesta is not None:
            salida.write(json.dumps(respuesta, ensure_ascii=False) + "\n")
            salida.flush()


if __name__ == "__main__":
    main()
