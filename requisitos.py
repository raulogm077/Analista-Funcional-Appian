#!/usr/bin/env python3
"""Dice qué falta en este equipo para usar el plugin: para qué sirve cada cosa, qué se pierde sin ella y cómo se
instala en Windows, macOS o Linux. No instala nada ni abre ningún programa: solo busca ejecutables y rutas.

    python3 requisitos.py                  # todo el plugin (en Windows, python)
    python3 requisitos.py --skill NOMBRE   # solo lo que usa esa skill
    python3 requisitos.py --json           # lo mismo, legible por máquina
    python3 requisitos.py --breve          # para el hook de inicio de sesión (hooks/hooks.json)
    python3 requisitos.py --tabla-readme   # la tabla de requisitos del README

La lista de requisitos está en requisitos.json, junto a este fichero.
Sale con 1 si falta algo imprescindible para lo pedido (Python 3.9 o superior) o, con --skill, algo sin lo que esa
skill no puede trabajar («bloquea» en requisitos.json: uv y el Dev MCP para ingeniería inversa; sin --skill, lo dice y
sale con 0), y con 2 si la skill no existe.
--breve sale siempre con 0, imprime solo lo que falta (sin el Dev MCP ni el Appian MCP Server, que dependen de la
carpeta) y, después, deja la marca ~/.cache/appian-analisis-funcional/avisado-<versión>: con ella no vuelve a decir
nada a esa versión. El hook lo lanza con python3 y con python, cada uno con --como: avisa el preferido del sistema
(python en Windows) y, si no funciona, el otro.
REQUISITOS_SIN=id,id da esos requisitos por ausentes, para las pruebas.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlparse

sys.dont_write_bytecode = True  # sin __pycache__ en el plugin: no se escribe fuera del proyecto

RAIZ = Path(__file__).resolve().parent
SKILLS = RAIZ / "skills"

SIMULAR = "REQUISITOS_SIN"
# Nombre anterior de una skill del plugin, por prefijo → el de hoy (appian-prototipos-<cliente> es hoy appian-prototipos):
# una copia suelta con ese nombre también es la skill dos veces.
ANTERIORES = {"appian-prototipos-": "appian-prototipos"}
NO_SE_DETECTA = {"skill-pdf"}  # se informa, sin comprobar
# Dependen de la carpeta en la que se trabaja, no del equipo: el aviso de inicio de sesión (--breve) no los dice;
# ingeniería inversa los comprueba al empezar, desde la carpeta del usuario.
DE_LA_CARPETA = {"devmcp", "appian-mcp-server"}


_extractor = None


def extractor():
    """devmcp_extract de ingeniería inversa, con el que la configuración MCP se busca como la busca el extractor; None
    con un Python demasiado antiguo para él. Se importa al usarlo (lleva asyncio): --breve mira antes la marca."""
    global _extractor
    if _extractor is None:
        sys.path.append(str(SKILLS / "appian-reverse-engineering" / "scripts"))
        try:
            import devmcp_extract
            _extractor = devmcp_extract
        except Exception:  # noqa: BLE001 - un Python demasiado antiguo para el extractor: se dice que falta Python
            _extractor = False
    return _extractor or None


def carpeta_personal() -> Path:
    """La misma que devmcp_extract.home_dir(), sin importarlo."""
    return Path(os.environ.get("APPIAN_RE_HOME") or Path.home())


def sistema() -> str:
    if sys.platform.startswith("win"):
        return "windows"
    return "macos" if sys.platform == "darwin" else "linux"


def cargar() -> list:
    return json.loads((RAIZ / "requisitos.json").read_text(encoding="utf-8"))


def skills_del_plugin() -> list:
    return sorted(p.parent.name for p in SKILLS.glob("*/SKILL.md"))


# ---------------------------------------------------------------- detección: (presente, ruta)

def _python():
    return sys.version_info >= (3, 9), sys.executable


def _modulo(nombre):
    def detectar():
        spec = importlib.util.find_spec(nombre)
        if spec is None:
            return False, None
        origen = Path(spec.origin) if spec.origin else None
        return True, str(origen.parent if origen and origen.name == "__init__.py" else origen)
    return detectar


def _ejecutable(*nombres, rutas=()):
    def detectar():
        for n in nombres:
            ruta = shutil.which(n)
            if ruta:
                return True, ruta
        for r in rutas:
            if r and Path(r).is_file():
                return True, str(r)
        return False, None
    return detectar


def _programas_windows(*partes):
    """La misma ruta dentro de las carpetas de programas de Windows (las que mira Playwright para Chrome y Edge)."""
    raices = [os.environ.get(v) for v in ("LOCALAPPDATA", "PROGRAMFILES", "PROGRAMFILES(X86)")]
    return [Path(r, *partes) for r in raices if r]


def _navegador():
    """El Chromium de Playwright (descargado con «playwright install chromium») o Chrome o Edge donde los busca
    Playwright. No se abre ninguno."""
    so = sistema()
    base = os.environ.get("PLAYWRIGHT_BROWSERS_PATH")
    if base == "0":
        spec = importlib.util.find_spec("playwright")
        cache = [Path(p, "driver", "package", ".local-browsers") for p in (spec.submodule_search_locations or [])] \
            if spec else []
    elif base:
        cache = [Path(base)]
    elif so == "windows":
        cache = [Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local", "ms-playwright")]
    elif so == "macos":
        cache = [Path.home() / "Library" / "Caches" / "ms-playwright"]
    else:
        cache = [Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache", "ms-playwright")]
    for c in cache:
        if c.is_dir():
            for d in sorted(c.iterdir()):
                if d.is_dir() and d.name.startswith(("chromium-", "chromium_headless_shell-")):
                    return True, str(d)
    if so == "windows":
        sistema_ = (_programas_windows("Google", "Chrome", "Application", "chrome.exe")
                    + _programas_windows("Microsoft", "Edge", "Application", "msedge.exe"))
    elif so == "macos":
        sistema_ = [Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
                    Path("/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge")]
    else:
        sistema_ = [Path("/opt/google/chrome/chrome"), Path("/opt/microsoft/msedge/msedge")]
    for p in sistema_:
        if p.is_file():
            return True, str(p)
    return False, None


def _docx():
    """El paquete docx donde lo busca df_docx.js: la carpeta de trabajo (y las de encima, como Node) y la global de npm."""
    sitios = [d / "node_modules" for d in (Path.cwd(), *Path.cwd().parents)]
    npm = shutil.which("npm")
    if npm:
        try:
            r = subprocess.run([npm, "root", "-g"], capture_output=True, text=True, encoding="utf-8",
                               errors="replace", timeout=20)
            if r.returncode == 0 and r.stdout.strip():
                sitios.append(Path(r.stdout.strip()))
        except (OSError, subprocess.SubprocessError):
            pass
    for s in sitios:
        if (s / "docx" / "package.json").is_file():
            return True, str(s / "docx")
    return False, None


def _libreoffice():
    if sistema() == "windows":
        rutas = _programas_windows("LibreOffice", "program", "soffice.exe")
    else:
        rutas = [Path("/Applications/LibreOffice.app/Contents/MacOS/soffice")]
    return _ejecutable("soffice", "libreoffice", rutas=rutas)()


def _pdf():
    ok, ruta = _ejecutable("pdftotext")()
    if ok:
        return ok, ruta
    return _modulo("pypdf")()


_entradas = None


def _servidores():
    """Los servidores MCP configurados para esta carpeta, como los encuentra el extractor."""
    global _entradas
    if _entradas is None:
        dx = extractor()
        _entradas = dx.server_entries(Path.cwd(), []) if dx else []
    return _entradas


def _hosts_devmcp():
    dx = extractor()
    hosts = set()
    for _f, _n, e in _servidores():
        if dx.is_devmcp(e):
            url = dx.expand_vars(dict(e.get("env") or {}), dict(os.environ)).get("LCP_URL", "")
            if urlparse(url).hostname:
                hosts.add(urlparse(url).hostname.lower())
    return hosts


def _devmcp():
    dx = extractor()
    for f, n, e in _servidores():
        if dx.is_devmcp(e):
            return True, f"{n} ({f})"
    return False, None


def _dominio(host: str) -> str:
    return ".".join(host.split(".")[-2:])


def _appian_mcp_server():
    """Está si hay un http <entorno del Dev MCP>/mcp. Si no, puede serlo un servidor http con otra URL del mismo dominio
    que el Dev MCP o, sin el host del Dev MCP, uno de Appian (su host dice «appian»): no se puede comprobar, e
    ingeniería inversa lo usa si se le pasa con --mcp-server-name. Los demás http (GitHub, Notion…) no lo son. Sin
    ninguno, falta."""
    dx = extractor()
    hosts = _hosts_devmcp()
    dominios = {_dominio(h) for h in hosts}
    otros = []
    for f, n, e in _servidores():
        if not dx.is_http(e) or dx.is_docs_mcp(e):
            continue
        if any(dx.is_appian_mcp_server(e, h) for h in hosts):
            return True, f"{n} ({f})"
        host = (urlparse(str(e.get("url", ""))).hostname or "").lower()
        if (_dominio(host) in dominios) if dominios else ("appian" in host):
            otros.append(f"{n} ({f})")
    if otros:
        return None, None, (f"Si es uno de estos servidores http, pásalo a ingeniería inversa con `--mcp-server-name`: "
                            f"{', '.join(otros)}")
    return False, None


DETECTORES = {
    "python": _python,
    "playwright": _modulo("playwright"),
    "navegador": _navegador,
    "node": _ejecutable("node"),
    "docx": _docx,
    "python-docx": _modulo("docx"),
    "libreoffice": _libreoffice,
    "pdf": _pdf,
    "git": _ejecutable("git"),
    "uv": _ejecutable("uv"),
    "devmcp": _devmcp,
    "appian-mcp-server": _appian_mcp_server,
    "sail": _ejecutable("sail"),
    "pytest": _modulo("pytest"),
    "mcp": _modulo("mcp"),
}


def copias_sueltas() -> list:
    """Una skill del plugin copiada suelta en ~/.claude/skills/ (también con su nombre anterior) existe dos veces."""
    carpeta = carpeta_personal() / ".claude" / "skills"
    skills = skills_del_plugin()
    anteriores = {d.name: hoy for d in (carpeta.iterdir() if carpeta.is_dir() else []) for p, hoy in ANTERIORES.items()
                  if d.name.startswith(p) and d.name not in skills}
    avisos = []
    for n in skills + sorted(anteriores):
        copia = carpeta / n
        if (copia / "SKILL.md").is_file():
            nombre = f"{n} (hoy {anteriores[n]})" if n in anteriores else n
            avisos.append(f"Hay una copia suelta de {nombre} en {copia}: con el plugin, la skill está dos veces y no se "
                          "sabe cuál se activa. Bórrala para usar la del plugin.")
    return avisos


def comprobar(skill=None) -> dict:
    """Cada requisito de lo pedido, con «presente» (None si no se puede comprobar), la ruta donde está y, si el detector
    la da, una «nota» con lo que hay que saber."""
    sin = {s.strip() for s in os.environ.get(SIMULAR, "").split(",") if s.strip()}
    requisitos = []
    for r in cargar():
        if skill and skill not in r["skills"]:
            continue
        nota = []
        if r["id"] in sin:
            presente, ruta = False, None
        elif r["id"] in NO_SE_DETECTA:
            presente, ruta = None, None
        else:
            try:
                presente, ruta, *nota = DETECTORES[r["id"]]()
            except Exception:  # noqa: BLE001 - lo que no se puede mirar se da por ausente
                presente, ruta = False, None
        requisitos.append({**r, "presente": presente, "ruta": ruta, **({"nota": nota[0]} if nota else {})})
    return {"python": ".".join(str(v) for v in sys.version_info[:3]), "requisitos": requisitos,
            "avisos": copias_sueltas() + orden_python()}


def orden_python() -> list:
    """En Windows, «python» y «python3» pueden ser los dos el atajo de la Microsoft Store («Python was not found»)
    aunque Python esté instalado: entonces las órdenes de las skills se lanzan con «py -3»."""
    if sistema() != "windows" or funciona("python") or funciona("python3") or not shutil.which("py"):
        return []
    return ["En este equipo «python» y «python3» no arrancan Python (son el atajo de la Microsoft Store): lanza las "
            "órdenes de las skills con «py -3» en su lugar."]


def falta_imprescindible(datos) -> bool:
    return any(r["imprescindible"] and r["presente"] is False for r in datos["requisitos"])


def bloqueos(datos, skill=None) -> list:
    """(requisito, skill) de lo que falta y deja a una skill sin poder trabajar («bloquea» en requisitos.json)."""
    return [(r, s) for r in datos["requisitos"] if r["presente"] is False for s in r.get("bloquea", [])
            if skill in (None, s)]


def version_plugin() -> str:
    try:
        return json.loads((RAIZ / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["version"]
    except (OSError, ValueError, KeyError):
        return "?"


# ---------------------------------------------------------------- salida

def quien(r) -> str:
    if not r["skills"]:
        return ""
    return " (todas las skills)" if set(r["skills"]) >= set(skills_del_plugin()) else f" ({', '.join(r['skills'])})"


def detalle(r, so) -> list:
    """Lo que hay que saber de un requisito que falta o no se puede comprobar."""
    return [f"  - {r['nombre']}{quien(r)}", *([f"    {r['nota']}"] if r.get("nota") else []), f"    Para: {r['para']}",
            f"    Si falta: {r['sin_el']}", f"    Cómo se instala: {r['instalar'][so]}"]


def texto(datos, skill) -> str:
    so = sistema()
    de = f", skill {skill}" if skill else ""
    lineas = [f"Requisitos de appian-analisis-funcional {version_plugin()} en este equipo "
              f"({so}, Python {datos['python']}{de})"]
    de_las_skills = [r for r in datos["requisitos"] if not r["solo_pruebas"]]
    esta = [r for r in de_las_skills if r["presente"] is True]
    if esta:
        lineas += ["", "Está"] + [f"  - {r['nombre']}" + (f": {r['ruta']}" if r["ruta"] else "") for r in esta]
    for titulo, presente in (("Falta", False), ("No se puede comprobar desde aquí", None)):
        filas = [r for r in de_las_skills if r["presente"] is presente]
        if filas:
            lineas += ["", titulo] + [linea for r in filas for linea in detalle(r, so)]
    pruebas = [r for r in datos["requisitos"] if r["solo_pruebas"]]
    if pruebas:
        lineas += ["", "Solo para las pruebas del repositorio (pruebas/comprobar_plugin.py --completo)"]
        for r in pruebas:
            lineas += [f"  - {r['nombre']}: está"] if r["presente"] else detalle(r, so)
    if datos["avisos"]:
        lineas += ["", "Avisos"] + [f"  - {a}" for a in datos["avisos"]]
    lineas.append("")
    bloqueados = bloqueos(datos)
    if falta_imprescindible(datos):
        lineas.append("Falta Python 3.9 o superior" + (f" (este es {datos['python']})" if sys.version_info < (3, 9) else "")
                      + ": no funciona nada.")
    elif bloqueados:
        lineas += [f"Sin {r['nombre']}, {s} no puede trabajar." for r, s in bloqueados]
        if any(r["presente"] is False and not r.get("bloquea") for r in de_las_skills):
            lineas.append("Sin lo demás que falta, se sigue con lo que hay y se dice qué se pierde.")
    elif any(r["presente"] is False for r in de_las_skills):
        lineas.append("Lo imprescindible está. Sin lo que falta, se sigue con lo que hay y se dice qué se pierde.")
    else:
        lineas.append("Está todo lo que se puede comprobar.")
    return "\n".join(lineas)


def tabla_readme() -> str:
    """La tabla de requisitos del README, que sale de requisitos.json para que no diverjan. En negrita, lo imprescindible;
    los comandos iguales en varios sistemas, una sola vez."""
    sistemas = (("windows", "Windows"), ("macos", "macOS"), ("linux", "Linux"))
    filas = ["| Requisito | Lo usa | Para qué | Si falta | Cómo se instala |", "|---|---|---|---|---|"]
    for r in cargar():
        if r["solo_pruebas"]:
            usa = "Las pruebas del repositorio"
        elif set(r["skills"]) >= set(skills_del_plugin()):
            usa = "Todas las skills"
        else:
            usa = ", ".join(f"`{s}`" for s in r["skills"])
        grupos = {}
        for clave, nombre in sistemas:
            grupos.setdefault(r["instalar"][clave], []).append(nombre)
        como = next(iter(grupos)) if len(grupos) == 1 else "<br>".join(
            f"{' y '.join(nombres)}: {orden}" for orden, nombres in grupos.items())
        nombre = f"**{r['nombre']}**" if r["imprescindible"] else r["nombre"]
        filas.append("| " + " | ".join(c.replace("|", "\\|") for c in (nombre, usa, r["para"], r["sin_el"], como)) + " |")
    return "\n".join(filas)


def marca() -> Path:
    """Que ya se avisó a esta versión del plugin en este equipo: lo único que el plugin escribe fuera de un proyecto."""
    return carpeta_personal() / ".cache" / "appian-analisis-funcional" / f"avisado-{version_plugin()}"


def preferido() -> str:
    """La orden de Python que se dice por defecto: python en Windows (python3 suele ser el atajo de la Microsoft Store) y
    python3 en macOS y Linux."""
    return "python" if sistema() == "windows" else "python3"


def funciona(orden) -> bool:
    """Si la orden arranca en este equipo un Python 3.9 o superior."""
    ruta = shutil.which(orden)
    if not ruta:
        return False
    try:
        return subprocess.run([ruta, "-c", "import sys; sys.exit(sys.version_info < (3, 9))"], capture_output=True,
                              timeout=15).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def breve(skill, como=None) -> int:
    """Para el hook de inicio de sesión: la primera vez de cada versión, solo lo que falta y las copias sueltas; después,
    nada. Sale siempre con 0, porque Claude solo recibe lo que imprime un hook que sale con 0.
    El hook lanza este script con python3 y con python (--como dice con cuál): avisa el preferido del sistema y el otro
    solo si el preferido no funciona; «Detalle» dice el que funciona."""
    try:
        hecho = marca()
        if hecho.exists():  # antes de lanzar ningún proceso: casi siempre ya se avisó
            return 0
        if como and como != preferido() and funciona(preferido()):
            return 0  # avisa el preferido, que el hook también lanza
        datos = comprobar(skill)
        faltan = [r for r in datos["requisitos"] if r["presente"] is False and not r["solo_pruebas"]
                  and r["id"] not in DE_LA_CARPETA]
        if faltan or datos["avisos"]:
            so = sistema()
            print(f"Plugin appian-analisis-funcional {version_plugin()}: comprobación de este equipo, que solo se hace "
                  "una vez por versión. Díselo al usuario en tu primera respuesta, con cómo instalar lo que falta.")
            for r in faltan:
                print(f"- Falta {r['nombre']}{quien(r)}: {r['para']}. Si falta: {r['sin_el']}. "
                      f"Cómo se instala: {r['instalar'][so]}")
            for a in datos["avisos"]:
                print(f"- {a}")
            print(f"Detalle: {como or preferido()} \"{RAIZ / 'requisitos.py'}\"")
            sys.stdout.flush()
        hecho.parent.mkdir(parents=True, exist_ok=True)
        with open(hecho, "w", encoding="utf-8", newline="\n") as f:
            f.write("Avisado de lo que falta en este equipo.\n")
    except Exception:  # noqa: BLE001 - el aviso no puede impedir que empiece la sesión
        import traceback
        traceback.print_exc()
    return 0


def main(argv=None) -> int:
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--skill", help="solo lo que usa esta skill")
    ap.add_argument("--json", action="store_true", help="salida legible por máquina")
    ap.add_argument("--breve", action="store_true",
                    help="para el hook de inicio de sesión: solo lo que falta, una vez por versión; sale siempre con 0")
    ap.add_argument("--tabla-readme", action="store_true", help="la tabla de requisitos del README, en Markdown")
    ap.add_argument("--como", choices=("python", "python3"),
                    help="con --breve: la orden con la que lo lanza el hook (avisa solo una, la que funciona)")
    args = ap.parse_args(argv)
    if args.tabla_readme:
        print(tabla_readme())
        return 0
    if args.breve:
        return breve(args.skill if args.skill in skills_del_plugin() else None, args.como)
    if args.skill and args.skill not in skills_del_plugin():
        print(f"No hay ninguna skill «{args.skill}» en el plugin. Son: {', '.join(skills_del_plugin())}",
              file=sys.stderr)
        return 2
    datos = comprobar(args.skill)
    print(json.dumps(datos, ensure_ascii=False, indent=2) if args.json else texto(datos, args.skill))
    return 1 if falta_imprescindible(datos) or (args.skill and bloqueos(datos, args.skill)) else 0


if __name__ == "__main__":
    sys.exit(main())
