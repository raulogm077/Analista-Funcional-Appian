"""Lee el análisis de un proyecto como piezas con ID, estado, fuentes y referencias.

Lo usan indice.py, comprobar.py, proyecto.py, issues.py y unir_modulos.py. Sin dependencias.

El análisis son tres ficheros de `analisis/`:
  funcional.md  (doc F)  lo que valida el cliente
  tecnico.md    (doc T)  lo que se construye
  decisiones.md (doc D)  versiones y decisiones del cliente

Una pieza es algo con ID estable. Solo se define en su sitio (CASA); en cualquier otro sitio, su ID es
una mención:
  ficha:    **HU-07 — Título** <!-- ✅ FU-03 00:14:32 -->  (hasta la siguiente ficha o título)
  fila:     | PC-03 | … |
  criterio: - `HU-07.1` texto   (dentro de su historia, o `INT-02.1` dentro de la ficha de un intercambio)
Un INT es una fila o, si el intercambio tiene reglas, una ficha con criterios.
El comentario <!-- … --> lleva el estado (🔒 ✅ 🔶 ⚠️ ❓) y las fuentes; el Word no lo muestra.

Un criterio se escribe en una línea con dado, cuando y entonces (pasos_gherkin los separa), y de los de una ficha salen
sus escenarios y su .feature en Gherkin, sin IA (Proyecto.escenarios y Proyecto.feature). Si sigue en las líneas
sangradas de debajo, son parte de él, como en el Word.
"""
import os
import pathlib
import re
import subprocess
import unicodedata
from dataclasses import dataclass, field

DOCS = {"F": "funcional.md", "T": "tecnico.md", "D": "decisiones.md"}
TIPOS_D = ("CAMBIA", "ANULA", "VALIDA", "RESPONDE", "ALCANCE+", "ALCANCE−", "ALCANCE-")   # tipos de las filas D
NOMBRE_DOC = {"F": "funcional", "T": "técnico", "D": "decisiones"}

# Dónde se define cada tipo: (doc, sección, formas)
CASA = {
    "ACT": ("F", "3", "ficha"), "ESC": ("F", "3", "ficha"),
    "HU": ("F", "4", "ficha"), "RB": ("F", "4", "fila"),
    "PAN": ("F", "5", "ficha"), "AV": ("F", "7", "fila"), "DOC": ("F", "8", "fila"),
    "INT": ("F", "9", ("fila", "ficha")), "PC": ("F", "11", "fila"),
    "D": ("D", "decisiones", "fila"),
    "DT": ("T", "2", "ficha"), "PT": ("T", "15", "fila"),
}
CON_CRITERIOS = {"HU": "4", "INT": "9"}    # fichas con criterios «Se acepta si:» (HU-07.1, INT-02.1) y su sección
TIPOS = list(CASA) + ["CA"]
_PRE = "|".join(sorted(CASA, key=len, reverse=True))
ID_SIMPLE = rf"(?:{_PRE})-\d+"
ID_CA = rf"(?:{'|'.join(CON_CRITERIOS)})-\d+\.\d+"
RX_ID = re.compile(rf"(?<![\w-])(?:{ID_CA}|{ID_SIMPLE})(?![\w-]|\.\d)")
# «HU-01 a HU-03», «HU-01 a 03», «HU-01 al HU-03», «HU-01 hasta HU-03», «HU-01–HU-03»; un punto final no lo rompe
RX_RANGO = re.compile(rf"(?<![\w-])((?:{_PRE})-)(\d+)`?(?:\s+a\s+`?(?:\1)?|\s+(?:al|hasta)\s+`?\1|\s*[–—]\s*`?\1)(\d+)(?![\w-]|\.\d)")
RX_RANGO_CA = re.compile(rf"((?:{'|'.join(CON_CRITERIOS)})-\d+)\.(\d+)`?(?:\s+a\s+`?(?:\1\.)?|\s+(?:al|hasta)\s+`?\1\.|\s*[–—]\s*`?\1\.)(\d+)(?![\w]|\.\d)")
RX_FICHA = re.compile(rf"^\*\*(~~)?({ID_SIMPLE})(~~)?\s+—\s+(.+?)\*\*(.*)$")
RX_FILA = re.compile(rf"^\|\s*(~~)?({ID_SIMPLE})(~~)?\s*\|")
RX_CRITERIO = re.compile(rf"^\s*[-*]\s+(~~)?`({ID_CA})`(~~)?")
# Un criterio sigue en las líneas sangradas de debajo que no son otra viñeta, como las une el Word (df_docx.js)
RX_SIGUE = re.compile(r"\s+(?!(?:[-*]|\d+\.) )\S")
RX_COMENTARIO = re.compile(r"<!--(.*?)-->", re.S)
RX_FUENTE = re.compile(r"FU-\d+")
RX_CITA = re.compile(r"FU-\d+(?:\s+\d{1,2}:\d{2}:\d{2})?")
# Una cita entre corchetes: la fuente y, dentro, lo que se cita de ella. «[FU-07 PAN-03]» es la PAN-03 del prototipo
# (fuente FU-07), no la del análisis (D1): sus IDs no son referencias.
RX_CITA_CORCHETES = re.compile(r"\[FU-\d+\b[^\]\n]*\]")
RX_SECCION = re.compile(r"^## (?:(\d+)\.|(\w+))")
ESTADOS = ["🔒", "✅", "🔶", "⚠️", "❓"]
NOMBRE_ESTADO = {"🔒": "Validado", "✅": "Decidido", "🔶": "Inferido", "⚠️": "Pendiente", "❓": "No definido"}
ANULADOS = ("Anulada", "Respondida", "Sustituida")


@dataclass
class Pieza:
    id: str
    tipo: str
    forma: str            # ficha | fila | criterio
    titulo: str
    doc: str              # F | T | D
    seccion: str
    ini: int              # línea (0-based) donde empieza
    fin: int              # línea siguiente a la última
    estado: str = ""      # emoji de ESTADOS, uno de ANULADOS, "Vigente" o ""
    padre: str = ""
    refs: set = field(default_factory=set)
    fuentes: set = field(default_factory=set)
    hijos: list = field(default_factory=list)
    cabecera: str = ""    # cabecera de la tabla (piezas de tipo fila)

    @property
    def anulada(self):
        return self.estado in ANULADOS

    def donde(self):
        return f"{NOMBRE_DOC[self.doc]} §{self.seccion} l.{self.ini + 1}"


def tipo_de(pid):
    return "CA" if re.fullmatch(ID_CA, pid) else pid.split("-")[0]


def quita_citas(texto):
    """El texto sin las citas a una fuente entre corchetes («[FU-07 PAN-03]», «[FU-04 00:03:10]»): los IDs de dentro son
    de otra skill o de la fuente, no del análisis."""
    return RX_CITA_CORCHETES.sub(" ", texto)


def ids_en(texto):
    """IDs citados en un texto, con los rangos expandidos («HU-01 a HU-03», «HU-02.1 a HU-02.4»). No cuenta los que van
    dentro de una cita a una fuente (quita_citas)."""
    texto = quita_citas(texto)
    out = set(RX_ID.findall(texto))
    for m in RX_RANGO.finditer(texto):
        pre, a, b = m.group(1), int(m.group(2)), int(m.group(3))
        if 0 < b - a <= 200:
            out |= {f"{pre}{n:0{len(m.group(2))}d}" for n in range(a, b + 1)}
    for m in RX_RANGO_CA.finditer(texto):
        base, a, b = m.group(1), int(m.group(2)), int(m.group(3))
        if 0 < b - a <= 50:
            out |= {f"{base}.{n}" for n in range(a, b + 1)}
    return out


def normaliza(s):
    s = unicodedata.normalize("NFD", s.lower())
    return "".join(c for c in s if unicodedata.category(c) != "Mn")


def celdas(linea):
    return [c.strip() for c in linea.strip().strip("|").split("|")]


def sin_comentarios(texto):
    return RX_COMENTARIO.sub("", texto)


def une(lineas):
    """Las líneas de una viñeta (un criterio que sigue en las de debajo) en una sola, como las une el Word."""
    return " ".join(l.strip() for l in lineas)


def estado_en(texto):
    pos = [(texto.find(e), e) for e in ESTADOS if e in texto]
    return min(pos)[1] if pos else ""


# Un criterio es una línea con dado, cuando y entonces (references/funcional-plantilla.md §4):
# «Dada una solicitud devuelta, cuando la unidad solicitante la reenvía, entonces vuelve a «En revisión».»
RX_DADO = re.compile(r"(dad[oa]s?)\s+", re.I)
RX_ENTRE_COMILLAS = re.compile(r"«[^»]*»|“[^”]*”|\"[^\"]*\"")


def _corte(texto, palabra, desde):
    """(inicio, fin) de «, cuando » o «, entonces » a partir de una posición: el primero que va tras una coma y, si
    ninguno la lleva, el primero. La «y» o la «e» que lo une al paso anterior («y entonces», «, y cuando») se va con
    el corte, no se queda colgando del paso. None si la palabra no está."""
    for antes in (r"\s*[,;]\s*", r"\s+"):
        m = re.compile(rf"{antes}(?:[ye]\s+)?{palabra}\b\s*", re.I).search(texto, desde)
        if m:
            return m.span()
    return None


def pasos_gherkin(texto):
    """Los tres pasos de un criterio escrito en una línea con dado, cuando y entonces, como van en un .feature:
    [("Dada", "una solicitud devuelta"), ("Cuando", "la unidad la reenvía"), ("Entonces", "vuelve a «En revisión»")].
    None si le falta alguno. Empieza por «Dado», «Dada», «Dados» o «Dadas»; un «cuando» o un «entonces» dentro de un
    texto entre comillas no cuenta, y una «y» dentro de un paso se queda en su paso."""
    texto = sin_comentarios(texto).strip()
    dado = RX_DADO.match(texto)
    if not dado:
        return None
    tapado = RX_ENTRE_COMILLAS.sub(lambda m: "·" * len(m.group(0)), texto)
    cuando = _corte(tapado, "cuando", dado.end())
    entonces = _corte(tapado, "entonces", cuando[1]) if cuando else None
    if not entonces:
        return None
    partes = [x.strip(" .,;:") for x in (texto[dado.end():cuando[0]], texto[cuando[1]:entonces[0]], texto[entonces[1]:])]
    return list(zip((dado.group(1).capitalize(), "Cuando", "Entonces"), partes)) if all(partes) else None


def ancho_ids(ids, tipo, minimo=2):
    """Conserva el ancho ya usado por ese tipo; no renumera identificadores existentes."""
    return max([len(x.group(1)) for pid in ids
                for x in [re.fullmatch(re.escape(tipo) + r"-(\d+)", pid)] if x] or [minimo])


def numero(pid):
    return int(re.search(r"(\d+)$", pid.split(".")[0]).group(1))


class Documento:
    def __init__(self, doc, texto):
        self.doc = doc
        self.lineas = texto.split("\n")
        self.secciones = []        # (clave, título, ini, fin)
        self.seccion_de_linea = []
        self._secciones()
        # las secciones del DF del cliente en decisiones.md («Versiones del DF del cliente», «Decisiones del DF del
        # cliente»): sus filas son de otro documento y lo que citan no son piezas del análisis
        self.ajenas = {j for _, t, ini, fin in self.secciones if doc == "D" and "df del cliente" in normaliza(t)
                       for j in range(ini, fin)}

    def _secciones(self):
        actual, en_codigo = "", False
        for i, l in enumerate(self.lineas):
            if l.startswith("```"):
                en_codigo = not en_codigo
            m = None if en_codigo else RX_SECCION.match(l)
            if m:
                actual = m.group(1) or normaliza(m.group(2))
                if self.secciones:
                    self.secciones[-1][3] = i
                self.secciones.append([actual, l[3:].strip(), i, len(self.lineas)])
            self.seccion_de_linea.append(actual)

    def seccion(self, clave):
        for k, titulo, ini, fin in self.secciones:
            if k == str(clave):
                return ini, fin
        return None

    def version(self):
        for l in self.lineas[:20]:
            m = re.search(r"Versi[oó]n:\s*v?(\d+)\.(\d+)", l)
            if m:
                return int(m.group(1)), int(m.group(2))
        return None


class Proyecto:
    """El análisis de un proyecto. `ruta`: la carpeta del proyecto, su carpeta analisis/ o uno de sus ficheros."""

    def __init__(self, ruta):
        ruta = pathlib.Path(ruta)
        if ruta.is_file():
            ruta = ruta.parent
        self.analisis = ruta / "analisis" if (ruta / "analisis").is_dir() else ruta
        self.raiz = self.analisis.parent if self.analisis.name == "analisis" else self.analisis
        self.docs = {}
        for d, nombre in DOCS.items():
            f = self.analisis / nombre
            if f.exists():
                self.docs[d] = Documento(d, f.read_text(encoding="utf-8"))
        self.piezas = {}
        self.duplicados = []       # (id, doc, línea)
        self.fuera_de_casa = []    # (id, doc, línea): ficha o fila con ID que se define en otro sitio
        self.menciones = {}        # id -> [(doc, línea)] fuera de su propia pieza
        for d, documento in self.docs.items():
            self._leer(documento)
        self._inversas()

    def ruta(self, doc):
        return self.analisis / DOCS[doc]

    # ---------- lectura ----------
    def _es_casa(self, pid, doc, sec, forma):
        t = tipo_de(pid)
        if t == "CA":
            return doc == "F" and sec == CON_CRITERIOS.get(pid.split("-")[0])
        casa = CASA.get(t)
        formas = casa[2] if casa and isinstance(casa[2], tuple) else (casa[2],) if casa else ()
        return bool(casa) and casa[0] == doc and casa[1] == sec and forma in formas

    def _leer(self, D):
        L = D.lineas
        ficha, cabecera, en_tabla, en_codigo = None, "", False, False
        for i, l in enumerate(L):
            if l.startswith("```"):
                en_codigo = not en_codigo
                continue
            if en_codigo:
                continue
            sec = D.seccion_de_linea[i]
            if i in D.ajenas:
                continue
            mf = RX_FICHA.match(l)
            if ficha and (l.startswith("#") or mf):
                self._cierra(D, ficha, i)
                ficha = None
            if mf:
                pid = mf.group(2)
                if self._es_casa(pid, D.doc, sec, "ficha"):
                    resto = mf.group(5)
                    comentario = " ".join(RX_COMENTARIO.findall(resto))
                    anulada = bool(mf.group(1) or mf.group(3)) or re.search(r"Anulad[ao] por", resto)
                    p = Pieza(pid, tipo_de(pid), "ficha", mf.group(4).strip(" ~"), D.doc, sec, i, i + 1,
                              estado="Anulada" if anulada else estado_en(comentario))
                    p.fuentes = set(RX_CITA.findall(comentario))
                    ficha = self._alta(p)
                    continue
                self.fuera_de_casa.append((pid, D.doc, i))
            if l.startswith("|"):
                if not en_tabla:
                    cabecera, en_tabla = l, True
            else:
                en_tabla = False
            mr = RX_FILA.match(l)
            if mr and self._es_casa(mr.group(2), D.doc, self._sec_fila(D, sec), "fila"):
                if ficha:   # una fila en su sitio (INT-03 bajo la ficha INT-02) cierra la ficha antes de su tabla
                    ini = i
                    while ini - 1 > ficha.ini and L[ini - 1].startswith("|"):
                        ini -= 1
                    self._cierra(D, ficha, ini)
                    ficha = None
                pid = mr.group(2)
                cel = celdas(l)
                p = Pieza(pid, tipo_de(pid), "fila", self._titulo_fila(cel, cabecera), D.doc, sec, i, i + 1,
                          cabecera=cabecera)
                p.estado = self._estado_fila(l, cabecera, bool(mr.group(1) or mr.group(3)))
                p.refs = ids_en(sin_comentarios(l)) - {pid}
                p.fuentes = set(RX_CITA.findall(l))
                self._alta(p)
                continue
            mc = RX_CRITERIO.match(l)
            # un criterio es de su ficha: INT-02.1 suelto en una historia no se cuelga de ella
            if mc and ficha and ficha.tipo in CON_CRITERIOS and mc.group(2).rsplit(".", 1)[0] == ficha.id:
                cid = mc.group(2)
                fin = i + 1
                while fin < len(L) and RX_SIGUE.match(L[fin]):
                    fin += 1
                entero = une(L[i:fin])
                anulado = bool(mc.group(1) or mc.group(3)) or bool(re.search(r"Anulad[ao] por", entero))
                texto = sin_comentarios(entero[RX_CRITERIO.match(entero).end():])
                p = Pieza(cid, "CA", "criterio", re.sub(r"[*~\s]+", " ", texto).strip()[:110], D.doc, sec, i, fin,
                          padre=ficha.id, estado="Anulada" if anulado else "")
                p.refs = ids_en(texto) - {cid, ficha.id}
                p.fuentes = set(RX_CITA.findall(entero))
                self._alta(p)
                ficha.hijos.append(cid)
                continue
            if not ficha:
                for x in ids_en(sin_comentarios(l)):
                    self.menciones.setdefault(x, []).append((D.doc, i))
        if ficha:
            self._cierra(D, ficha, len(L))

    @staticmethod
    def _sec_fila(D, sec):
        return "decisiones" if D.doc == "D" and sec.startswith("decisiones") else sec

    @staticmethod
    def _titulo_fila(cel, cabecera):
        cab = [normaliza(c) for c in celdas(cabecera)]
        for nombre in ("pregunta", "regla", "decision", "duda", "cuando", "que es", "sistema"):
            if nombre in cab and cab.index(nombre) < len(cel):
                return re.sub(r"\s+", " ", sin_comentarios(cel[cab.index(nombre)])).strip("~ ")[:110]
        return sin_comentarios(cel[1]).strip()[:110] if len(cel) > 1 else ""

    @staticmethod
    def _estado_fila(l, cabecera, tachada):
        if "Respondida por" in l:
            return "Respondida"
        if tachada or re.search(r"Anulad[ao] por", l):
            return "Anulada"
        cab = [normaliza(c) for c in celdas(cabecera)]
        cel = celdas(l)
        if "vigente" in cab and cab.index("vigente") < len(cel):
            v = normaliza(cel[cab.index("vigente")])
            return "Vigente" if v.startswith(("si", "en parte")) else "Sustituida"
        return estado_en(" ".join(RX_COMENTARIO.findall(l)))

    def _alta(self, p):
        if p.id in self.piezas:
            self.duplicados.append((p.id, p.doc, p.ini + 1))
            return self.piezas[p.id] if p.forma != "ficha" else p
        self.piezas[p.id] = p
        return p

    def _cierra(self, D, f, fin):
        f.fin = fin
        bloque = sin_comentarios("\n".join(D.lineas[f.ini:fin]))
        f.refs = ids_en(bloque) - {f.id} - set(f.hijos)

    def _inversas(self):
        self.citada_por = {}
        for p in self.piezas.values():
            for r in p.refs:
                self.citada_por.setdefault(r, set()).add(p.id)

    # ---------- consultas ----------
    def lineas(self, doc):
        return self.docs[doc].lineas

    def bloque(self, pid):
        p = self.piezas[pid]
        return self.docs[p.doc].lineas[p.ini:p.fin]

    def texto(self, pid):
        return "\n".join(self.bloque(pid))

    def campos(self, pid):
        """Campos de una ficha: tabla horizontal de una fila tras el título (| Perfil | Pantalla |…) o
        tabla vertical (| **Campo** | valor |). Devuelve {nombre normalizado: valor}."""
        out = {}
        bloque = self.bloque(pid)
        filas = [l for l in bloque[1:] if l.startswith("|")]
        for l in filas:
            m = re.match(r"^\|\s*\*\*(.+?)\*\*\s*\|(.*)\|\s*$", l)
            if m:
                out[normaliza(m.group(1))] = m.group(2).strip()
        if not out and len(filas) >= 3:
            cab, val = celdas(filas[0]), celdas(filas[2])
            out = {normaliza(c): v for c, v in zip(cab, val)}
        return out

    def criterio(self, cid):
        """El texto de un criterio tal cual está escrito, sin su ID ni su comentario; entero, también si sigue en las
        líneas de debajo: lo mismo que lee el cliente en el Word."""
        entero = une(self.bloque(cid))
        return sin_comentarios(entero[RX_CRITERIO.match(entero).end():]).strip()

    def escenarios(self, pid, solo=None, caso=(), notas=None):
        """Los criterios vigentes de una historia, o de la ficha de un intercambio, como escenarios de Gherkin en español,
        cada uno con su ID: (líneas, sin_gherkin). Un criterio que no está escrito con dado, cuando y entonces pasa tal
        cual, como un único paso «*» (Gherkin lo admite), y su ID va en sin_gherkin para que quien llama avise. Con
        `solo`, nada más que esos criterios (los de una issue: los nuevos o cambiados de su unidad). Los de `caso` los
        prueba un caso de prueba de regla, no la pantalla: llevan la etiqueta `@caso-de-prueba`. `notas`, {criterio: [texto]},
        va como comentario de Gherkin debajo de su «Escenario» (cómo lo prueba técnico §14, para el QA)."""
        p = self.piezas[pid]
        L, sin = [], []
        for cid in ([] if p.anulada else dict.fromkeys(p.hijos)):
            if self.piezas[cid].anulada or (solo is not None and cid not in solo):
                continue
            texto = self.criterio(cid)
            pasos = pasos_gherkin(texto)
            if not pasos:
                sin.append(cid)
                pasos = [("*", texto)]
            L += [""] + (["  @caso-de-prueba"] if cid in caso else []) + [f"  Escenario: {cid}"]                 + [f"    # {x}" for x in (notas or {}).get(cid, ())] + [f"    {palabra} {paso}" for palabra, paso in pasos]
        return L, sin

    def feature(self, pid):
        """El .feature de una historia, o de la ficha de un intercambio, sin IA: la cabecera de Gherkin en español y sus
        escenarios. Devuelve (texto, sin_gherkin), como escenarios(); sin criterios vigentes, ("", [])."""
        L, sin = self.escenarios(pid)
        if not L:
            return "", []
        return "\n".join(["# language: es", f"Característica: {pid} {self.piezas[pid].titulo}"] + L) + "\n", sin

    def raiz_de(self, pid):
        p = self.piezas.get(pid)
        return p.padre if p and p.padre else pid

    def por_tipo(self, tipo):
        return [p for p in self.piezas.values() if p.tipo == tipo]

    def vigentes(self, tipo):
        return [p for p in self.por_tipo(tipo) if not p.anulada]

    def version(self, doc="F"):
        return self.docs[doc].version() if doc in self.docs else None

    def tablas(self, doc, seccion=None):
        """Tablas de un documento (o de una sección): lista de (línea de cabecera, [cabecera], [[celdas]…])."""
        if doc not in self.docs:
            return []
        D = self.docs[doc]
        ini, fin = (0, len(D.lineas)) if seccion is None else (D.seccion(seccion) or (0, 0))
        out, actual = [], None
        for i in range(ini, fin):
            l = D.lineas[i]
            if l.startswith("|"):
                if actual is None:
                    actual = (i, celdas(l), [])
                    out.append(actual)
                elif not re.match(r"^\|[\s:|-]+\|?\s*$", l):
                    actual[2].append(celdas(l))
            else:
                actual = None
        return out


def cargar(ruta):
    return Proyecto(ruta)


def estado_tecnico(m):
    """(empezado, completo): declarar completo activa su comprobación, también sin DT ni modelo de datos."""
    if "T" not in m.docs:
        return False, False
    est = re.search(r"Estado:\s*([^·\n]+)", "\n".join(m.docs["T"].lineas[:12]))
    completo = bool(est) and normaliza(est.group(1)).strip().startswith("completo")
    empezado = completo or bool(m.vigentes("DT")) or any(
        "campo" in [normaliza(c) for c in cab] for _, cab, _ in m.tablas("T", "3"))
    return empezado, completo


def escribe(ruta, texto):
    """UTF-8: conserva CRLF en destinos existentes; los nuevos usan LF en todos los sistemas."""
    ruta = pathlib.Path(ruta)
    previo = ruta.read_bytes() if ruta.is_file() else b""
    final = "\r\n" if b"\r\n" in previo and b"\n" not in previo.replace(b"\r\n", b"") else "\n"
    with open(ruta, "w", encoding="utf-8", newline="") as f:
        f.write(texto.replace("\r\n", "\n").replace("\n", final))


def git(raiz, *args, espera=20, salida=True):
    """La salida de una orden de git lanzada en el proyecto; None si no hay git, falla o tarda más de `espera` segundos.
    Nunca pregunta: va sin terminal y, sin credenciales a mano, falla en vez de pedir una contraseña. Con `salida=False`
    no se lee lo que imprime, para que una orden que habla con el remoto no deje el script esperando a un proceso que
    git haya lanzado."""
    entorno = dict(os.environ, GIT_TERMINAL_PROMPT="0", GCM_INTERACTIVE="never")
    sin_terminal = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {"start_new_session": True}
    try:
        r = subprocess.run(["git", *args], cwd=str(raiz), env=entorno, timeout=espera, stdin=subprocess.DEVNULL,
                           stdout=subprocess.PIPE if salida else subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           encoding="utf-8", errors="replace", **sin_terminal)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return (r.stdout or "") if r.returncode == 0 else None


def informes(raiz):
    """Los informes de impacto de un proyecto, todos los de <p>/impacto/*.md (FU-nn, varias fuentes juntas y los que
    vengan): [(nombre, texto, puntos, revisión)], por nombre. El único lector de informes que usan los scripts."""
    return [(f.stem, *lee_informe(f)) for f in sorted((pathlib.Path(raiz) / "impacto").glob("*.md"))]


def lee_informe(ruta):
    """Un informe de impacto (impacto/FU-04.md): (texto, puntos, revisión). Cada punto (tabla con «Revisar también») y
    cada fila de «Revisión de dependencias» es un {columna normalizada: celda}."""
    t = pathlib.Path(ruta).read_text(encoding="utf-8")
    puntos, revision, cab = [], [], None
    for l in t.split("\n"):
        if not l.startswith("|"):
            cab = None
            continue
        c = celdas(l)
        if cab is None:
            cab = [normaliza(x) for x in c]
            continue
        if re.match(r"^[-:\s]+$", c[0]):
            continue
        fila = {k: (c[i] if i < len(c) else "") for i, k in enumerate(cab)}
        if "revisar tambien" in cab:
            puntos.append(fila)
        elif cab[0] == "pieza" and "resultado" in cab:
            revision.append(fila)
    return t, puntos, revision


def estado_informe(texto):
    """El «Estado:» de la cabecera de un informe: «pendiente», «aplicado en 1.2; pendientes de aprobación: …»,
    «sin cambios»…; "" si no lo dice."""
    est = re.search(r"Estado:\s*([^·\n]+)", "\n".join(texto.splitlines()[:5]))
    return est.group(1).strip() if est else ""

def nombre_df_cliente(texto, version=None):
    """El nombre del Word del DF del cliente: DF-cliente-<proceso sin tildes ni signos>-v<x.y>.docx, del título y la
    versión de df-cliente.md. Uno solo para df_cliente_docx.py, que lo escribe, y proyecto.py entregar --df-cliente, que
    lo busca: si no coinciden, el Word enviado no queda como entregado y la siguiente generación lo sobrescribe."""
    lineas = re.sub(r"<!--.*?-->", "", texto, flags=re.S).splitlines()
    proceso = next((x.group(1).strip() for l in lineas[:12] if (x := re.match(r"^#\s+(.+?)(?:\s+[—–-]\s+.*)?$", l))), "")
    if version is None:
        version = next((f"{x.group(1)}.{x.group(2)}" for l in lineas[:20]
                        if (x := re.search(r"Versi[oó]n:\s*v?(\d+)\.(\d+)", l))), "0.1")
    sin_tildes = "".join(c for c in unicodedata.normalize("NFD", proceso) if unicodedata.category(c) != "Mn")
    slug = re.sub(r"[^A-Za-z0-9_]+", "-", sin_tildes).strip("-")
    return f"DF-cliente-{slug or 'proceso'}-v{version}.docx"
