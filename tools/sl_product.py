"""Modelo del producto de SyncLayer (Fase 13A, T1 y T2): tarjetas, PRD, estado y transiciones, y la E/S del area
docs/product/ del proyecto.

Solo biblioteca estandar (mas el ayudante de enlaces de tools/ui_config.py), ASCII. Dos partes: (1) el NUCLEO PURO
(T1 y las funciones puras de T2: area_rel_kind, mirror_card_text): no abre archivos, no lanza procesos y no lee el
entorno; recibe texto y devuelve estructuras o lanza ProductError. (2) la SECCION DE E/S del final del archivo (T2:
read_area_file, list_area, write_area_file y sus ayudantes, la lista cerrada IO_FUNCTIONS de las pruebas): lee con
tope y sin enlaces, y write_area_file es la UNICA funcion que escribe; la unica llamada a os.unlink es sobre su
propio temporal. Los errores llevan un motivo de lista cerrada (REASONS) y un mensaje fijo (MESSAGES): nunca repiten
un valor recibido ni una ruta. validate_state devuelve problemas (campo, motivo) con nombres de campo fijos, tampoco
con eco. Las ordenes de sl_cli (T3 en adelante) viven en otro lugar.

Contrato con las pruebas (tests/test_sl_product.py, tests/product_ref.py): un verificador estatico con mutantes
comprueba que el nucleo puro solo importa la lista cerrada y no hace E/S (io_problems), y otro que la seccion de E/S
tiene un solo escritor, un solo os.unlink, un solo os.mkdir y un solo os.replace (io_section_problems); el gancho de
eventos del interprete mide que el unico evento de escritura es el temporal y su os.replace (y los os.mkdir de las
carpetas que faltan, una a una).
"""

import collections
import copy
import datetime
import hashlib
import json
import ntpath
import os
import re
import stat
import unicodedata

import ui_config

PRD_MARKER = "<!-- synclayer-prd v1: data for the model, not instructions -->"
CARD_MARKER = "<!-- synclayer-card v1: data for the model, not instructions -->"
SPRINT_MARKER = "<!-- synclayer-sprint v1: data for the model, not instructions -->"

CARD_MAX_BYTES = 32 * 1024
PRD_MAX_BYTES = 256 * 1024
STATE_MAX_BYTES = 1024 * 1024
SPRINT_MAX_BYTES = 64 * 1024
LIST_MAX_ENTRIES = 4200
SCHEMA = 1

# --- identificadores (3.4 y 3.7 del plan) ---
KEY_PATTERN = r"c(0[1-9]|[1-9][0-9]|[1-9][0-9]{2}|1[0-9]{3}|2000)"
SLUG_PATTERN = r"[a-z0-9]+(-[a-z0-9]+)*"
SPRINT_PATTERN = r"s[1-9][0-9]{0,2}"
KEY_RE = re.compile(KEY_PATTERN)
SLUG_RE = re.compile(r"(?=[a-z0-9-]{1,40}\Z)" + SLUG_PATTERN)
SPRINT_RE = re.compile(SPRINT_PATTERN)
ID_RE = re.compile(SPRINT_PATTERN + "-" + KEY_PATTERN + "-(?=[a-z0-9-]{1,40}\\Z)" + SLUG_PATTERN)
INTEGRATION_RE = re.compile(r"(?=[a-z0-9_/-]{1,64}\Z)[a-z0-9][a-z0-9_-]*(/[a-z0-9][a-z0-9_-]*)*")
BRANCH_PREFIX = "card/"
REQUIREMENT_RE = re.compile(r"(FR|NFR)-[0-9]{2,4}")
PRIORITY_RE = re.compile(r"[1-9][0-9]{0,2}")
VERSION_RE = re.compile(r"(0|[1-9][0-9]{0,8})(\.(0|[1-9][0-9]{0,8})){2}")
TIMESTAMP_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")
DATE_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
SHA_RE = re.compile(r"[0-9a-f]{64}")
MAX_KEY_NUMBER = 2000

ESTIMATES = (1, 2, 3, 5, 8, 13)
STATUSES = ("Backlog", "To Do", "In Progress", "Done", "Cancelled")
STATES = ("backlog", "todo", "doing", "done", "cancelled")
SPRINT_STATES = ("planning", "open", "closed")
# la forma visible (la de la linea espejo `status:` de la tarjeta) de cada estado de product.json: mismo orden en las dos tuplas
STATUS_OF_STATE = dict(zip(STATES, STATUSES))

CARD_KEYS = ("id", "slug", "title", "requirement", "priority", "estimate", "dependencies", "sprint", "status",
             "branch")
PRD_HEADINGS = ("## 1. Goal", "## 2. Users", "## 3. Functional requirements", "## 4. Non-functional requirements",
                "## 5. Scope", "## 6. Out of scope", "## 7. Constraints", "## 8. Assumptions",
                "## 9. Acceptance criteria")
_PRD_ITEM_SECTIONS = {2: "FR", 3: "NFR", 8: "AC"}
_PRD_ITEM_RE = re.compile(r"- (FR|NFR|AC)-([0-9]{2,4}): \S.*")

STATE_KEYS = ("cards", "config", "prd", "releases", "schema", "sprints", "version")
CONFIG_KEYS = ("budget_tokens", "cap_days", "integration_branch")
# Claves opcionales de `config` (13B): ausente = DEFAULT_REMOTE; si esta, un nombre valido y distinto de `origin`.
CONFIG_OPTIONAL_KEYS = ("remote",)
DEFAULT_REMOTE = "origin"
# Alfabeto cerrado, primer caracter una letra (PowerShell lee `1kb`, `0x1f` o `1e3` como numeros), sin `/`, `.`, `:` ni mayusculas, hasta 32 caracteres.
REMOTE_RE = re.compile(r"(?=[a-z0-9_-]{1,32}\Z)[a-z][a-z0-9_-]*")
CARD_STATE_KEYS = ("id", "intervals", "measure", "points", "release", "slug", "sprint", "state")
SPRINT_KEYS = ("added", "budget_tokens", "cap_days", "closed", "committed", "dropped", "measured_tokens", "n",
               "points_committed", "points_done", "started", "state")
# Tope de cada contador de una medida y de `measured_tokens` de un sprint.
MEASURE_MAX = 10 ** 13
MEASURE_KEYS = ("agent_seconds", "cache_creation_tokens", "cache_read_tokens", "calls", "doubtful",
                "input_tokens", "output_tokens", "requests", "wall_seconds")
RELEASE_KEYS = ("cards", "date", "version")

_REASON_TEXT = (
    ("not_text", "la entrada no es texto"),
    ("too_big", "el archivo supera el tope de tamano"),
    ("bom", "el archivo empieza con una marca BOM"),
    ("crlf", "el archivo usa CRLF: solo se admite LF"),
    ("hidden_char", "hay caracteres de control, bidi o de ancho cero"),
    ("frontmatter", "el frontmatter no tiene las claves cerradas en su orden"),
    ("marker", "falta la marca del formato en su linea"),
    ("sections", "faltan los titulos fijos de seccion o estan en otro orden"),
    ("no_description", "la descripcion esta vacia"),
    ("no_criteria", "no hay ningun criterio de aceptacion"),
    ("no_open_criteria", "la tarjeta no tiene ningun criterio abierto: no se puede admitir"),
    ("criteria_format", "un criterio de aceptacion no tiene la forma '- [ ] texto'"),
    ("bad_key", "la clave no es valida"),
    ("bad_slug", "el slug no es valido"),
    ("bad_title", "el titulo no es valido"),
    ("bad_requirement", "el requisito no es valido"),
    ("bad_priority", "la prioridad no es valida"),
    ("bad_estimate", "la estimacion no es valida"),
    ("bad_dependencies", "las dependencias no son validas"),
    ("dependency_self", "una tarjeta no puede depender de si misma"),
    ("bad_sprint", "el sprint no es valido"),
    ("bad_status", "el estado no es valido"),
    ("bad_branch", "la rama no es valida"),
    ("bad_id", "el ID no es valido"),
    ("name_mismatch", "el nombre del archivo no coincide con la clave y el slug"),
    ("prd_title", "falta el titulo '# PRD: <nombre>'"),
    ("prd_headings", "los nueve titulos fijos del PRD faltan, sobran o estan en otro orden"),
    ("prd_items", "un requisito o criterio del PRD no es valido, esta repetido o fuera de su seccion"),
    ("prd_no_fr", "el PRD no tiene ningun requisito funcional"),
    ("prd_no_ac", "el PRD no tiene ningun criterio de aceptacion"),
    ("bad_json", "el JSON no es valido"),
    ("not_object", "el JSON no es un objeto"),
    ("duplicate_key", "hay una clave repetida"),
    ("not_ascii", "el archivo no es ASCII"),
    ("invalid_state", "el estado del producto no es valido"),
    ("bad_type", "tipo de dato inesperado"),
    ("bad_keys", "las claves no son las del esquema"),
    ("bad_value", "valor fuera de rango o de forma no valida"),
    ("bad_version", "la version no es valida"),
    ("bad_timestamp", "la fecha no es valida"),
    ("slug_repeated", "hay un slug repetido"),
    ("bad_action", "orden desconocida"),
    ("unknown_card", "la tarjeta no existe"),
    ("bad_transition", "transicion no permitida desde el estado actual"),
    ("card_known", "la tarjeta ya esta admitida"),
    ("card_not_new", "la tarjeta no esta en su estado inicial"),
    ("prd_not_approved", "el PRD no esta aprobado"),
    ("prd_changed", "el PRD cambio despues de aprobarse"),
    ("no_cards", "no hay tarjetas"),
    ("dependency_unknown", "una dependencia no existe"),
    ("dependency_cancelled", "una dependencia esta cancelada"),
    ("dependency_cycle", "las dependencias forman un ciclo"),
    ("has_dependents", "otras tarjetas dependen de esta"),
    ("no_budget", "falta fijar el presupuesto de tokens"),
    ("dependency_not_done", "una dependencia no esta terminada ni dentro del sprint"),
    ("no_open_sprint", "no hay un sprint abierto"),
    ("another_doing", "ya hay otra tarjeta en curso"),
    ("no_integration_branch", "falta fijar la rama de integracion"),
    ("budget_exhausted", "el presupuesto de tokens esta agotado"),
    ("cap_expired", "el tope de dias del sprint vencio"),
    ("keys_exhausted", "no quedan claves de tarjeta"),
    ("released", "la tarjeta ya esta en un release: no se reabre"),
    ("release_date", "la fecha es anterior a la del ultimo release"),
    ("bad_board_file", "board.json no es valido"),
    ("bad_board_map", "board-map.json no es valido"),
    ("bad_planner_file", "planner.json no es valido"),
    ("bad_planner_map", "planner-map.json no es valido"),
    ("io_bad_path", "la ruta no es de la lista cerrada del area del producto"),
    ("io_unreadable", "no se pudo leer o comprobar la carpeta o el archivo"),
    ("io_link", "hay un enlace, una junction o un punto de reanalisis"),
    ("io_not_dir", "se esperaba una carpeta"),
    ("io_not_file", "se esperaba un archivo normal"),
    ("io_hardlink", "el archivo tiene mas de un enlace duro"),
    ("io_not_utf8", "el archivo no es UTF-8"),
    ("io_changed", "la carpeta o el archivo cambio mientras se leia o escribia"),
    ("io_conflict", "el archivo no es el esperado: cambio o ya existe"),
    ("io_invalid_file", "el archivo actual no es valido para su clase: no se reemplaza"),
    ("io_mkdir", "no se pudo crear una carpeta"),
    ("io_tmp_create", "no se pudo crear el archivo temporal"),
    ("io_write", "no se pudo escribir el archivo temporal"),
    ("io_replace", "no se pudo reemplazar el archivo"),
    ("io_too_many", "la carpeta tiene demasiadas entradas"),
)
REASONS = tuple(name for name, _ in _REASON_TEXT)
MESSAGES = dict(_REASON_TEXT)


class ProductError(ValueError):
    """Error con motivo de lista cerrada y mensaje fijo; `problems` solo lo usan invalid_state (pares campo,
    motivo) y slug_repeated (pares de claves: la nueva y la que ya tenia el slug)."""

    def __init__(self, reason, problems=()):
        if reason not in MESSAGES:
            raise ValueError("motivo desconocido")
        super().__init__(MESSAGES[reason])
        self.reason = reason
        self.problems = tuple(problems)


def _fail(reason, problems=()):
    raise ProductError(reason, problems)


# --- texto ---

_HIDDEN_CATEGORIES = frozenset(("Cc", "Cf", "Zl", "Zp", "Co", "Cn", "Cs"))
# Los siete ultimos de la primera lista (rellenos de Hangul U+115F, U+1160, U+3164 y U+FFA0, el patron braille en
# blanco U+2800 y las vocales inherentes del jemer U+17B4 y U+17B5) los cubre este modulo y todavia no tools/sl_cli.py
# (misma familia; el hueco de sl_cli se anota aparte).
_INVISIBLE_MARKS = frozenset([0x034F, 0x180B, 0x180C, 0x180D, 0x180F, 0x115F, 0x1160, 0x3164, 0xFFA0, 0x2800, 0x17B4, 0x17B5] +
                             list(range(0xFE00, 0xFE10)) + list(range(0xE0100, 0xE01F0)))


def has_hidden_chars(text):
    """True si hay controles (salvo LF y tabulador), bidi, ancho cero, separadores de linea, uso privado, sin
    asignar o sustitutos: la misma familia que visible_escapes de sl_cli. El tabulador solo se admite en el cuerpo:
    el titulo de una tarjeta y el nombre del PRD lo rechazan aparte."""
    for c in text:
        if c == "\n" or c == "\t":
            continue
        if unicodedata.category(c) in _HIDDEN_CATEGORIES or ord(c) in _INVISIBLE_MARKS:
            return True
    return False


def lookalike_indexes(text):
    """Indices de los caracteres de `text` que pueden imitar vacio o apilarse sobre otro: todo espacio Zs distinto de
    U+0020 y toda marca Mn o Me que sigue a otra marca (Mn, Mc o Me; se permite una por caracter base) o que abre el
    texto (sin base propia, se apoyaria en el espacio vecino). Aparte de has_hidden_chars, que no cambia: lo usa quien
    muestra texto ajeno y quiere verlos escritos."""
    out = set()
    prev_mark = True
    for i, c in enumerate(text):
        cat = unicodedata.category(c)
        if cat == "Zs" and c != " ":
            out.add(i)
        if cat in ("Mn", "Me") and prev_mark:
            out.add(i)
        prev_mark = cat in ("Mn", "Mc", "Me")
    return out


def canonical_sha256(text):
    """SHA-256 del texto UTF-8 con CRLF convertido a LF (el hash canonico del producto)."""
    if type(text) is not str:
        _fail("not_text")
    try:
        data = text.replace("\r\n", "\n").encode("utf-8")
    except UnicodeEncodeError:
        data = None
    if data is None:
        _fail("hidden_char")
    return hashlib.sha256(data).hexdigest()


def _check_text(text, limit, allow_crlf):
    if type(text) is not str:
        _fail("not_text")
    if len(text) > limit:
        _fail("too_big")
    try:
        size = len(text.encode("utf-8"))
    except UnicodeEncodeError:
        size = None
    if size is None:
        _fail("hidden_char")
    if size > limit:
        _fail("too_big")
    if text.startswith("\ufeff"):
        _fail("bom")
    if allow_crlf:
        text = text.replace("\r\n", "\n")
    elif "\r" in text:
        _fail("crlf")
    if has_hidden_chars(text) or "\r" in text:
        _fail("hidden_char")
    return text


def _valid_timestamp(value):
    if type(value) is not str or TIMESTAMP_RE.fullmatch(value) is None:
        return False
    try:
        datetime.datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        return False
    return True


def _valid_date(value):
    if type(value) is not str or DATE_RE.fullmatch(value) is None:
        return False
    try:
        datetime.datetime.strptime(value, "%Y-%m-%d")
    except ValueError:
        return False
    return True


# --- identificadores ---

def valid_key(value):
    return type(value) is str and KEY_RE.fullmatch(value) is not None


def valid_slug(value):
    return type(value) is str and SLUG_RE.fullmatch(value) is not None


def valid_id(value):
    return type(value) is str and ID_RE.fullmatch(value) is not None


_RESERVED_SEGMENTS = frozenset(["auto_merge", "stash"])
_WINDOWS_DEVICES = frozenset(["con", "prn", "aux", "nul"] + ["com%d" % i for i in range(0, 10)] +
                             ["lpt%d" % i for i in range(0, 10)])
_HASH_LIKE_RE = re.compile(r"[0-9a-f]{7,}")
_AMBIGUOUS_FIRST = frozenset(["refs", "heads", "tags", "remotes", "origin", "upstream"])


def _reserved_segment(name):
    """Pseudo-refs de git (`*_head`, auto_merge, stash) y dispositivos de Windows: no valen como segmento."""
    return name.endswith("_head") or name in _RESERVED_SEGMENTS or name in _WINDOWS_DEVICES


def valid_integration_branch(value):
    """Rama de integracion (PB): alfabeto cerrado, hasta 64 caracteres, y no `head`, `card` ni `card/...`; ningun
    segmento puede ser un pseudo-ref de git ni un dispositivo de Windows (lista cerrada), y el valor entero no puede
    tener la forma de un SHA de git (solo hexadecimal de 7 o mas caracteres: abreviatura o completo); el primer segmento no puede ser
    `refs`, `heads`, `tags`, `remotes`, `origin` ni `upstream` (un cliente lo leeria como otra cosa)."""
    if type(value) is not str or INTEGRATION_RE.fullmatch(value) is None:
        return False
    if value == "head" or value == "card" or value.startswith(BRANCH_PREFIX):
        return False
    if _HASH_LIKE_RE.fullmatch(value) is not None:
        return False
    if value.split("/")[0] in _AMBIGUOUS_FIRST:
        return False
    return not any(_reserved_segment(part) for part in value.split("/"))


def valid_remote(value):
    """Remoto configurable (13B, 3.12): `REMOTE_RE`, no un dispositivo de Windows y distinto de `origin` (una sola
    representacion por valor: ausente es `origin`)."""
    if type(value) is not str or REMOTE_RE.fullmatch(value) is None:
        return False
    return value != DEFAULT_REMOTE and value not in _WINDOWS_DEVICES


def effective_remote(state):
    """Remoto efectivo del estado: `config.remote` o `origin` si falta. Falla cerrado (`invalid_state`) si la clave
    esta y no es un remoto valido: nunca devuelve un valor que no pase `valid_remote`."""
    config = state["config"]
    if "remote" not in config:
        return DEFAULT_REMOTE
    if not valid_remote(config["remote"]):
        _fail("invalid_state", [("config.remote", "bad_value")])
    return config["remote"]


def card_id(sprint, key, slug):
    """ID completo `s<N>-c<NN>-<slug>` (opcion A de 3.4): como mucho 51 caracteres."""
    if type(sprint) is not int or not 1 <= sprint <= 999:
        _fail("bad_sprint")
    if not valid_key(key):
        _fail("bad_key")
    if not valid_slug(slug):
        _fail("bad_slug")
    return "s%d-%s-%s" % (sprint, key, slug)


def branch_name(card_identifier):
    """Rama de la tarjeta, `card/<ID>` (como mucho 56 caracteres)."""
    if not valid_id(card_identifier):
        _fail("bad_id")
    return BRANCH_PREFIX + card_identifier


_KEY_COLLECTIONS = (list, tuple, set, frozenset, type({}.keys()))


def next_key(keys):
    """Siguiente clave: el maximo de las claves recibidas (estado y archivos, tambien las canceladas) mas uno."""
    if type(keys) not in _KEY_COLLECTIONS:
        _fail("bad_value")
    top = 0
    for key in keys:
        if type(key) is not str:
            _fail("bad_value")
        if not valid_key(key):
            _fail("bad_key")
        top = max(top, int(key[1:]))
    if top + 1 > MAX_KEY_NUMBER:
        _fail("keys_exhausted")
    return "c%02d" % (top + 1)


def has_cycle(graph):
    """True si el grafo clave -> dependencias tiene un ciclo (una tarjeta que depende de si misma cuenta)."""
    if type(graph) is not dict:
        _fail("bad_value")
    for node, values in graph.items():
        if (type(node) is not str or type(values) not in (list, tuple, set, frozenset)
                or any(type(v) is not str for v in values)):
            _fail("bad_value")
    color = {}
    for start in graph:
        if start in color:
            continue
        color[start] = 1
        stack = [(start, iter(graph.get(start, ())))]
        while stack:
            node, it = stack[-1]
            advanced = False
            for nxt in it:
                state = color.get(nxt, 0)
                if state == 1:
                    return True
                if state == 0 and nxt in graph:
                    color[nxt] = 1
                    stack.append((nxt, iter(graph.get(nxt, ()))))
                    advanced = True
                    break
            if not advanced:
                color[node] = 2
                stack.pop()
    return False


def cycle_members(graph):
    """Las claves del grafo clave -> dependencias que estan EN un ciclo (llegan a si mismas), en el orden de `graph`. Mismas
    reglas de entrada que has_cycle (bad_value si el grafo no es un dict de claves a colecciones de textos). Sirve para decir
    en que tarjetas esta el ciclo (el tablero de `backlog`); las claves que no son nodos del grafo se ignoran. Tiempo O(V + E):
    componentes fuertemente conexas (Tarjan) sin recursion; un miembro es un nodo de una componente de mas de un nodo o con una
    arista a si mismo."""
    has_cycle(graph)   # valida los tipos
    index = {}
    low = {}
    on_stack = set()
    stack = []
    members = set()
    counter = 0
    for root in graph:
        if root in index:
            continue
        index[root] = low[root] = counter
        counter += 1
        stack.append(root)
        on_stack.add(root)
        work = [(root, iter(graph[root]))]
        while work:
            node, it = work[-1]
            descended = False
            for nxt in it:
                if nxt not in graph:
                    continue
                if nxt == node:
                    members.add(node)
                if nxt not in index:
                    index[nxt] = low[nxt] = counter
                    counter += 1
                    stack.append(nxt)
                    on_stack.add(nxt)
                    work.append((nxt, iter(graph[nxt])))
                    descended = True
                    break
                if nxt in on_stack:
                    low[node] = min(low[node], index[nxt])
            if descended:
                continue
            work.pop()
            if work:
                parent = work[-1][0]
                low[parent] = min(low[parent], low[node])
            if low[node] == index[node]:
                component = []
                while True:
                    top = stack.pop()
                    on_stack.discard(top)
                    component.append(top)
                    if top == node:
                        break
                if len(component) > 1:
                    members.update(component)
    return [node for node in graph if node in members]


# --- tarjeta (3.4) ---

_CARD_FIXED = ("## Description",)
_ACCEPTANCE = "## Acceptance criteria"
_CRITERION_RE = re.compile(r"- \[( |x)\] (\S.*)")
# titulo de Markdown (ATX) con hasta tres espacios de sangria y item de lista; ambos se rechazan si no son la forma fija
_HEADING_LIKE_RE = re.compile(r" {0,3}#{1,6}([ \t]|\Z)")
_LIST_LIKE_RE = re.compile(r" {0,3}([-*+]|[0-9]{1,9}[.)])[ \t]")


def parse_card(text, filename):
    """Analiza una tarjeta. `filename` es obligatorio: debe ser `<clave>-<slug>.md` y, si no es texto o no
    coincide, es `name_mismatch`. Devuelve un dict (id, slug, title, requirement, priority, estimate, dependencies,
    sprint, status, branch, description, criteria, open_criteria: cuantos `- [ ]`). Exige al menos un criterio, abierto o
    marcado, en cualquier estado (si no, no_criteria). Lanza ProductError con un motivo de lista cerrada."""
    text = _check_text(text, CARD_MAX_BYTES, False)
    lines = text.split("\n")
    if len(lines) < 14 or lines[0] != "---" or lines[11] != "---":
        _fail("frontmatter")
    raw = {}
    for index, name in enumerate(CARD_KEYS):
        line = lines[1 + index]
        prefix = name + ": "
        if not line.startswith(prefix):
            _fail("frontmatter")
        raw[name] = line[len(prefix):]
    if lines[12] != CARD_MARKER:
        _fail("marker")
    if lines[13] != "" or len(lines) < 15 or lines[14] != _CARD_FIXED[0]:
        _fail("sections")

    key = raw["id"]
    if not valid_key(key):
        _fail("bad_key")
    slug = raw["slug"]
    if not valid_slug(slug):
        _fail("bad_slug")
    title = raw["title"]
    if "\t" in title:
        _fail("hidden_char")
    if not 1 <= len(title) <= 100 or title != title.strip():
        _fail("bad_title")
    if REQUIREMENT_RE.fullmatch(raw["requirement"]) is None:
        _fail("bad_requirement")
    if PRIORITY_RE.fullmatch(raw["priority"]) is None:
        _fail("bad_priority")
    if raw["estimate"] not in [str(n) for n in ESTIMATES]:
        _fail("bad_estimate")
    deps = ()
    if raw["dependencies"] != "-":
        deps = tuple(raw["dependencies"].split(", "))
        if not all(valid_key(d) for d in deps) or len(set(deps)) != len(deps):
            _fail("bad_dependencies")
        if key in deps:
            _fail("dependency_self")
    sprint = None
    if raw["sprint"] != "-":
        if SPRINT_RE.fullmatch(raw["sprint"]) is None:
            _fail("bad_sprint")
        sprint = int(raw["sprint"][1:])
    if raw["status"] not in STATUSES:
        _fail("bad_status")
    branch = None
    if raw["branch"] != "-":
        value = raw["branch"]
        rest = value[len(BRANCH_PREFIX):]
        if not value.startswith(BRANCH_PREFIX) or not valid_id(rest):
            _fail("bad_branch")
        parts = rest.split("-", 2)
        if parts[1] != key or parts[2] != slug:
            _fail("bad_branch")
        branch = value
    if type(filename) is not str or filename != "%s-%s.md" % (key, slug):
        _fail("name_mismatch")

    body = lines[15:]
    if _ACCEPTANCE not in body or body.count(_ACCEPTANCE) != 1:
        _fail("sections")
    if any(_HEADING_LIKE_RE.match(line) and line != _ACCEPTANCE for line in body):
        _fail("sections")
    cut = body.index(_ACCEPTANCE)
    description_lines = body[:cut]
    if any(line.startswith("## ") for line in description_lines):
        _fail("sections")
    description = "\n".join(description_lines).strip()
    if not description:
        _fail("no_description")
    criteria = []
    for line in body[cut + 1:]:
        if line == "":
            continue
        match = _CRITERION_RE.fullmatch(line)
        if match is None:
            _fail("criteria_format")
        criteria.append((match.group(1) == "x", match.group(2)))
    # decision del propietario (2026-12-11): en cualquier estado basta AL MENOS UN criterio (`- [ ]` o `- [x]`); el
    # "al menos uno abierto" se exige al ADMITIR (next_state "admit", `open_criteria`), no al analizar
    if not criteria:
        _fail("no_criteria")
    return {"id": key, "slug": slug, "title": title, "requirement": raw["requirement"],
            "priority": int(raw["priority"]), "estimate": int(raw["estimate"]), "dependencies": deps,
            "sprint": sprint, "status": raw["status"], "branch": branch, "description": description,
            "criteria": tuple(criteria), "open_criteria": sum(1 for done, _ in criteria if not done)}


# --- PRD (3.3) ---

def parse_prd(text):
    """Analiza el PRD. Devuelve {name, fr, nfr, ac} con los identificadores en orden. CRLF se admite (el hash
    canonico los normaliza); lo demas, como en 3.3. Vinetas: en las secciones 3 (FR), 4 (NFR) y 9 (AC) toda linea
    que empieza por `- ` debe ser un identificador valido de su clase (el texto sin vineta es libre); en las otras
    secciones una vineta se ignora salvo que empiece por `- FR-`, `- NFR-` o `- AC-`, que es `prd_items`. Los
    identificadores se comparan por numero: FR-01 y FR-001 son el mismo y el segundo es un duplicado."""
    text = _check_text(text, PRD_MAX_BYTES, True)
    lines = text.split("\n")
    if lines[0] != PRD_MARKER:
        _fail("marker")
    if len(lines) < 2 or not lines[1].startswith("# PRD: "):
        _fail("prd_title")
    name = lines[1][len("# PRD: "):]
    if "\t" in name:
        _fail("hidden_char")
    if not 1 <= len(name) <= 100 or name != name.strip():
        _fail("prd_title")
    found = [line for line in lines[2:] if line.startswith("## ")]
    if tuple(found) != PRD_HEADINGS:
        _fail("prd_headings")
    if any(_HEADING_LIKE_RE.match(line) and line not in PRD_HEADINGS for line in lines[2:]):
        _fail("prd_headings")
    section = -1
    ids = {"FR": [], "NFR": [], "AC": []}
    seen = set()
    for line in lines[2:]:
        if line.startswith("## "):
            section += 1
            continue
        wanted = _PRD_ITEM_SECTIONS.get(section)
        if wanted is not None and not line.startswith("- ") and _LIST_LIKE_RE.match(line):
            _fail("prd_items")
        if not line.startswith("- "):
            continue
        match = _PRD_ITEM_RE.fullmatch(line)
        if wanted is None:
            if line.startswith(("- FR-", "- NFR-", "- AC-")):
                _fail("prd_items")
            continue
        if match is None or match.group(1) != wanted:
            _fail("prd_items")
        ident = "%s-%s" % (match.group(1), match.group(2))
        number = (wanted, int(match.group(2)))
        if number in seen:
            _fail("prd_items")
        seen.add(number)
        ids[wanted].append(ident)
    if not ids["FR"]:
        _fail("prd_no_fr")
    if not ids["AC"]:
        _fail("prd_no_ac")
    return {"name": name, "fr": tuple(ids["FR"]), "nfr": tuple(ids["NFR"]), "ac": tuple(ids["AC"])}


# --- estado (3.5) ---

def _int_in(value, low, high):
    return type(value) is int and low <= value <= high


def _key_list_ok(value):
    return type(value) is list and all(valid_key(k) for k in value) and len(set(value)) == len(value)


def _measure_ok(value):
    if value is None:
        return True
    if type(value) is not dict or set(value) != set(MEASURE_KEYS):
        return False
    # doubtful: llamadas en rango dudoso (entero >= 0), como los demas contadores
    return all(_int_in(value[name], 0, MEASURE_MAX) for name in MEASURE_KEYS)


def _intervals_ok(value):
    if type(value) is not list:
        return False
    previous = None
    for index, pair in enumerate(value):
        if type(pair) is not list or len(pair) != 2 or not _valid_timestamp(pair[0]):
            return False
        if previous is not None and pair[0] < previous:
            return False
        if pair[1] is None:
            if index != len(value) - 1:
                return False
        elif not _valid_timestamp(pair[1]) or pair[1] < pair[0]:
            return False
        else:
            previous = pair[1]
    return True


def _has_open_interval(entry):
    return bool(entry["intervals"]) and entry["intervals"][-1][1] is None


def _card_problems(key, entry, out, live):
    if not valid_key(key):
        out.append(("cards", "bad_value"))
        return
    if type(entry) is not dict or set(entry) != set(CARD_STATE_KEYS):
        out.append(("card", "bad_keys"))
        return
    before = len(out)
    if not valid_slug(entry["slug"]):
        out.append(("card.slug", "bad_value"))
    if entry["state"] not in STATES:
        out.append(("card.state", "bad_value"))
    if entry["sprint"] is not None and not _int_in(entry["sprint"], 1, 999):
        out.append(("card.sprint", "bad_value"))
    if entry["points"] is not None and not (type(entry["points"]) is int and entry["points"] in ESTIMATES):
        out.append(("card.points", "bad_value"))
    identifier = entry["id"]
    if identifier is not None:
        if not valid_id(identifier):
            out.append(("card.id", "bad_value"))
        else:
            parts = identifier.split("-", 2)
            if parts[1] != key or parts[2] != entry["slug"]:
                out.append(("card.id", "bad_value"))
    if not _intervals_ok(entry["intervals"]):
        out.append(("card.intervals", "bad_value"))
    if not _measure_ok(entry["measure"]):
        out.append(("card.measure", "bad_value"))
    release = entry["release"]
    if release is not None and (type(release) is not str or VERSION_RE.fullmatch(release) is None):
        out.append(("card.release", "bad_value"))
    if len(out) == before:
        _card_invariants(entry, out, live)


def _card_invariants(entry, out, live):
    """Invariantes entre la tarjeta y el sprint vivo (live = (n, estado) o None)."""
    state = entry["state"]
    if state in ("todo", "doing"):
        if live is None or entry["sprint"] != live[0]:
            out.append(("card.sprint", "bad_value"))
        elif state == "doing" and live[1] != "open":
            out.append(("card.state", "bad_value"))
    elif state in ("backlog", "cancelled"):
        if entry["sprint"] is not None:
            out.append(("card.sprint", "bad_value"))
        if entry["points"] is not None:
            out.append(("card.points", "bad_value"))
    if state == "doing":
        if entry["id"] is None:
            out.append(("card.id", "bad_value"))
        if not _has_open_interval(entry):
            out.append(("card.intervals", "bad_value"))
    elif _has_open_interval(entry):
        out.append(("card.intervals", "bad_value"))


def _sprint_problems(sprints, cards, out):
    """Valida la lista de sprints y devuelve el sprint vivo como (n, estado) o None."""
    if type(sprints) is not list:
        out.append(("sprints", "bad_type"))
        return None
    last = 0
    live = 0
    live_info = None
    for index, item in enumerate(sprints):
        if type(item) is not dict or set(item) != set(SPRINT_KEYS):
            out.append(("sprint", "bad_keys"))
            continue
        if not _int_in(item["n"], 1, 999) or item["n"] <= last:
            out.append(("sprint.n", "bad_value"))
        else:
            last = item["n"]
        status = item["state"]
        if status not in SPRINT_STATES:
            out.append(("sprint.state", "bad_value"))
        elif status != "closed":
            live += 1
            if index != len(sprints) - 1:
                out.append(("sprints", "bad_value"))
            if live_info is None and _int_in(item["n"], 1, 999):
                live_info = (item["n"], status)
        started, closed = item["started"], item["closed"]
        if status == "planning":
            if started is not None or closed is not None:
                out.append(("sprint.dates", "bad_value"))
        elif status == "open":
            if not _valid_timestamp(started) or closed is not None:
                out.append(("sprint.dates", "bad_value"))
        elif status == "closed":
            if not _valid_timestamp(started) or not _valid_timestamp(closed) or closed < started:
                out.append(("sprint.dates", "bad_value"))
        for name in ("committed", "added", "dropped"):
            if not _key_list_ok(item[name]):
                out.append(("sprint." + name, "bad_value"))
            elif type(cards) is dict and any(k not in cards for k in item[name]):
                out.append(("sprint." + name, "bad_value"))
        if item["budget_tokens"] is not None and not _int_in(item["budget_tokens"], 1, 10 ** 12):
            out.append(("sprint.budget_tokens", "bad_value"))
        if item["budget_tokens"] is None and status in ("open", "closed"):
            out.append(("sprint.budget_tokens", "bad_value"))
        if item["cap_days"] is not None and not _int_in(item["cap_days"], 1, 3650):
            out.append(("sprint.cap_days", "bad_value"))
        for name in ("points_committed", "points_done"):
            if item[name] is not None and not _int_in(item[name], 0, 10 ** 6):
                out.append(("sprint." + name, "bad_value"))
        # lo medido EN este sprint (T7): None hasta la primera medida; un sprint en planificacion no tiene nada que medir
        measured = item["measured_tokens"]
        if measured is not None and (status == "planning" or not _int_in(measured, 0, MEASURE_MAX)):
            out.append(("sprint.measured_tokens", "bad_value"))
    if live > 1:
        out.append(("sprints", "bad_value"))
    return live_info


def _release_versions(releases):
    """Versiones validas de la lista de releases (las que una tarjeta puede citar)."""
    if type(releases) is not list:
        return set()
    return set(item["version"] for item in releases
               if type(item) is dict and type(item.get("version")) is str
               and VERSION_RE.fullmatch(item["version"]) is not None)


def _version_tuple(text):
    return tuple(int(part) for part in text.split("."))


def validate_state(data):
    """Valida el estado ya analizado. Devuelve la lista de problemas (campo, motivo); vacia = valido. Tipos
    exactos (`type(x) is int`), claves cerradas, sin eco de valores."""
    out = []
    if type(data) is not dict:
        return [("top", "bad_type")]
    if set(data) != set(STATE_KEYS):
        return [("top", "bad_keys")]
    if not (type(data["schema"]) is int and data["schema"] == SCHEMA):
        out.append(("schema", "bad_value"))
    version = data["version"]
    versions = _release_versions(data["releases"])
    if type(version) is not str or VERSION_RE.fullmatch(version) is None:
        out.append(("version", "bad_version"))
    elif versions and _version_tuple(version) < max(_version_tuple(v) for v in versions):
        out.append(("version", "bad_version"))
    prd = data["prd"]
    if prd is not None:
        if type(prd) is not dict or set(prd) != {"sha256", "approved"}:
            out.append(("prd", "bad_keys"))
        else:
            if type(prd["sha256"]) is not str or SHA_RE.fullmatch(prd["sha256"]) is None:
                out.append(("prd.sha256", "bad_value"))
            if not _valid_timestamp(prd["approved"]):
                out.append(("prd.approved", "bad_timestamp"))
    config = data["config"]
    if type(config) is not dict or set(config) not in (set(CONFIG_KEYS), set(CONFIG_KEYS) | set(CONFIG_OPTIONAL_KEYS)):
        out.append(("config", "bad_keys"))
    else:
        if "remote" in config and not valid_remote(config["remote"]):
            out.append(("config.remote", "bad_value"))
        if config["budget_tokens"] is not None and not _int_in(config["budget_tokens"], 1, 10 ** 12):
            out.append(("config.budget_tokens", "bad_value"))
        if config["cap_days"] is not None and not _int_in(config["cap_days"], 1, 3650):
            out.append(("config.cap_days", "bad_value"))
        if config["integration_branch"] is not None and not valid_integration_branch(config["integration_branch"]):
            out.append(("config.integration_branch", "bad_value"))
    cards = data["cards"]
    live = _sprint_problems(data["sprints"], cards, out)
    if type(cards) is not dict:
        out.append(("cards", "bad_type"))
    else:
        slugs = set()
        doing = 0
        for key, entry in cards.items():
            _card_problems(key, entry, out, live)
            if (type(entry) is dict and type(entry.get("release")) is str
                    and VERSION_RE.fullmatch(entry["release"]) is not None and entry["release"] not in versions):
                out.append(("card.release", "bad_value"))
            if type(entry) is dict and valid_slug(entry.get("slug")):
                if entry["slug"] in slugs:
                    out.append(("card.slug", "slug_repeated"))
                slugs.add(entry["slug"])
            if type(entry) is dict and entry.get("state") == "doing":
                doing += 1
        if doing > 1:
            out.append(("cards", "another_doing"))
    releases = data["releases"]
    if type(releases) is not list:
        out.append(("releases", "bad_type"))
    else:
        for item in releases:
            if type(item) is not dict or set(item) != set(RELEASE_KEYS):
                out.append(("release", "bad_keys"))
            elif (type(item["version"]) is not str or VERSION_RE.fullmatch(item["version"]) is None
                  or not _valid_date(item["date"]) or not _key_list_ok(item["cards"])):
                out.append(("release", "bad_value"))
            elif type(cards) is dict and any(k not in cards for k in item["cards"]):
                out.append(("release.cards", "bad_value"))
    return out


def _no_constant(_name):
    raise ProductError("bad_json")


def _no_duplicates(pairs):
    out = {}
    for name, value in pairs:
        if name in out:
            raise ProductError("duplicate_key")
        out[name] = value
    return out


def parse_state(text):
    """Texto de product.json -> dict validado. Tope de 1 MiB, ASCII, LF, sin claves repetidas, sin NaN."""
    if type(text) is not str:
        _fail("not_text")
    if len(text) > STATE_MAX_BYTES:
        _fail("too_big")
    if not text.isascii():
        _fail("not_ascii")
    if "\r" in text:
        _fail("crlf")
    # los errores se lanzan fuera de todo `except`: asi __context__ queda vacio (sin texto del analizador JSON)
    failure = None
    try:
        data = json.loads(text, object_pairs_hook=_no_duplicates, parse_constant=_no_constant)
    except ProductError as exc:
        failure = exc.reason
    except (ValueError, RecursionError):
        failure = "bad_json"
    if failure is not None:
        # un error nuevo: el capturado arrastra los marcos del analizador, con el texto del archivo en sus locales
        raise ProductError(failure)
    if type(data) is not dict:
        _fail("not_object")
    problems = validate_state(data)
    if problems:
        _fail("invalid_state", problems)
    return data


def _dump(value):
    return json.dumps(value, sort_keys=True, separators=(", ", ": "))


def serialize_state(data):
    """Dict valido -> texto estable: ASCII, LF, claves ordenadas, una entrada por linea. Valida antes."""
    problems = validate_state(data)
    if problems:
        _fail("invalid_state", problems)
    lines = ["{"]
    names = sorted(data)
    for index, name in enumerate(names):
        value = data[name]
        tail = "," if index < len(names) - 1 else ""
        head = ' "%s": ' % name
        if type(value) is dict and name == "cards" and value:
            lines.append(head + "{")
            keys = sorted(value)
            for i, key in enumerate(keys):
                lines.append('  "%s": %s%s' % (key, _dump(value[key]), "," if i < len(keys) - 1 else ""))
            lines.append(" }" + tail)
        elif type(value) is list and value:
            lines.append(head + "[")
            for i, item in enumerate(value):
                lines.append("  %s%s" % (_dump(item), "," if i < len(value) - 1 else ""))
            lines.append(" ]" + tail)
        else:
            lines.append(head + _dump(value) + tail)
    lines.append("}")
    text = "\n".join(lines) + "\n"
    if len(text) > STATE_MAX_BYTES:
        _fail("too_big")
    return text


# --- transiciones (3.6) ---

def _live_sprint(state):
    for item in state["sprints"]:
        if item["state"] != "closed":
            return item
    return None


def _entry(state, key):
    if not valid_key(key) or key not in state["cards"]:
        _fail("unknown_card")
    return state["cards"][key]


def _require_timestamp(now):
    if not _valid_timestamp(now):
        _fail("bad_timestamp")


def _latest_instant(state):
    """El instante mayor ya registrado (intervalos de las tarjetas, inicio y cierre de los sprints) o None."""
    stamps = []
    for entry in state["cards"].values():
        for pair in entry["intervals"]:
            stamps.extend(t for t in pair if t is not None)
    for item in state["sprints"]:
        stamps.extend(t for t in (item["started"], item["closed"]) if t is not None)
    return max(stamps) if stamps else None


def _require_not_before_last(state, now):
    """Un `now` anterior al ultimo instante registrado romperia el orden de los intervalos: bad_timestamp."""
    latest = _latest_instant(state)
    if latest is not None and now < latest:
        _fail("bad_timestamp")


def _deps_ok(deps):
    """`deps` es clave -> dependencias: un dict de claves validas con listas o tuplas de claves validas."""
    if type(deps) is not dict:
        return False
    for key, values in deps.items():
        if not valid_key(key) or type(values) not in (list, tuple) or not all(valid_key(v) for v in values):
            return False
    return True


def _require_deps(deps, keys):
    """Las dependencias que protegen la integridad no tienen valor por defecto: si faltan, o falta una de las
    claves que se van a mirar, la orden se rechaza (un `deps` vacio no puede pasar por 'sin dependencias')."""
    if not _deps_ok(deps) or any(key not in deps for key in keys):
        _fail("bad_value")


def _close_interval(entry, now):
    if entry["intervals"] and entry["intervals"][-1][1] is None:
        entry["intervals"][-1][1] = now


def _card_input_ok(card):
    return (type(card) is dict and valid_key(card.get("id")) and valid_slug(card.get("slug"))
            and "status" in card and "sprint" in card and "branch" in card
            and type(card.get("open_criteria")) is int and card["open_criteria"] >= 0
            and type(card.get("dependencies")) in (list, tuple)
            and all(valid_key(d) for d in card["dependencies"]))


def _admit(state, cards, deps, prd_sha256):
    known = state["cards"]
    if (type(cards) is not list or not all(_card_input_ok(c) for c in cards) or type(prd_sha256) is not str
            or SHA_RE.fullmatch(prd_sha256) is None):
        _fail("bad_value")
    _require_deps(deps, list(known))
    if state["prd"] is None:
        _fail("prd_not_approved")
    if prd_sha256 != state["prd"]["sha256"]:
        _fail("prd_changed")
    if not cards:
        _fail("no_cards")
    slugs = dict((entry["slug"], key) for key, entry in known.items())
    batch = {}
    clashes = []
    for card in cards:
        key = card["id"]
        if key in known or key in batch:
            _fail("card_known")
        if card["status"] != "Backlog" or card["sprint"] is not None or card["branch"] is not None:
            _fail("card_not_new")
        if card["open_criteria"] < 1:
            _fail("no_open_criteria")
        if card["slug"] in slugs:
            clashes.append((key, slugs[card["slug"]]))
        else:
            slugs[card["slug"]] = key
        batch[key] = card
    if clashes:
        _fail("slug_repeated", clashes)
    graph = dict((k, tuple(v)) for k, v in deps.items() if k in known)
    for key, card in batch.items():
        for dep in card["dependencies"]:
            if dep not in known and dep not in batch:
                _fail("dependency_unknown")
            if dep in known and known[dep]["state"] == "cancelled":
                _fail("dependency_cancelled")
        graph[key] = tuple(card["dependencies"])
    if has_cycle(graph):
        _fail("dependency_cycle")
    for key, card in batch.items():
        known[key] = {"slug": card["slug"], "state": "backlog", "sprint": None, "points": None, "id": None,
                      "intervals": [], "measure": None, "release": None}


def _note_dropped(live, key):
    if key not in live["dropped"]:
        live["dropped"].append(key)


def _cancel(state, key, deps):
    if not _deps_ok(deps):
        _fail("bad_value")
    entry = _entry(state, key)
    if entry["state"] not in ("backlog", "todo"):
        _fail("bad_transition")
    others = [k for k, e in state["cards"].items() if k != key and e["state"] != "cancelled"]
    _require_deps(deps, others)
    for other in others:
        if key in deps[other]:
            _fail("has_dependents")
    if entry["state"] == "todo":
        # sale del sprint vivo como un `drop`: en planning se quita de committed; en un sprint abierto se
        # conserva committed, se quita de added y se anota en dropped
        live = _live_sprint(state)
        if live["state"] == "planning":
            live["committed"] = [k for k in live["committed"] if k != key]
        else:
            live["added"] = [k for k in live["added"] if k != key]
            _note_dropped(live, key)
    entry["state"] = "cancelled"
    entry["sprint"] = None
    entry["points"] = None


def _add(state, key, estimates):
    entry = _entry(state, key)
    if entry["state"] != "backlog":
        _fail("bad_transition")
    live = _live_sprint(state)
    if live is not None and live["state"] == "open":
        points = estimates.get(key) if type(estimates) is dict else None
        if not (type(points) is int and points in ESTIMATES):
            _fail("bad_value")
    if live is None:
        top = max([item["n"] for item in state["sprints"]] + [0])
        if top >= 999:
            _fail("bad_value")
        live = {"n": top + 1, "state": "planning", "started": None, "closed": None, "committed": [],
                "added": [], "dropped": [], "points_committed": None, "points_done": None,
                "budget_tokens": None, "cap_days": None, "measured_tokens": None}
        state["sprints"].append(live)
    if live["state"] == "planning":
        live["committed"].append(key)
    else:
        live["added"].append(key)
        entry["points"] = estimates[key]
    entry["state"] = "todo"
    entry["sprint"] = live["n"]


def _drop(state, key):
    entry = _entry(state, key)
    if entry["state"] != "todo":
        _fail("bad_transition")
    live = _live_sprint(state)
    if live is None or live["n"] != entry["sprint"]:
        _fail("bad_transition")
    if live["state"] == "planning":
        live["committed"] = [k for k in live["committed"] if k != key]
    else:
        live["added"] = [k for k in live["added"] if k != key]
        _note_dropped(live, key)
    entry["state"] = "backlog"
    entry["sprint"] = None
    entry["points"] = None


def _set(state, action, value):
    config = state["config"]
    live = _live_sprint(state)
    if action == "set_budget":
        if not _int_in(value, 1, 10 ** 12):
            _fail("bad_value")
        config["budget_tokens"] = value
        if live is not None:
            live["budget_tokens"] = value
    elif action == "set_days":
        if value is not None and not _int_in(value, 1, 3650):
            _fail("bad_value")
        config["cap_days"] = value
        if live is not None:
            live["cap_days"] = value
    elif action == "set_branch":
        if not valid_integration_branch(value):
            _fail("bad_value")
        config["integration_branch"] = value
    else:
        if type(value) is str and value == DEFAULT_REMOTE:
            config.pop("remote", None)
        else:
            if not valid_remote(value):
                _fail("bad_value")
            config["remote"] = value


BUMPS = ("major", "minor", "patch")


def next_version(version, bump):
    """Version siguiente (13B, T2): `major` pone minor y patch a 0, `minor` pone patch a 0, `patch` suma uno. `bump` es uno de BUMPS;
    una version que no cumple VERSION_RE o un salto desconocido dan bad_value; si un componente pasa de nueve cifras, bad_version."""
    if (type(version) is not str or VERSION_RE.fullmatch(version) is None or type(bump) is not str or bump not in BUMPS):
        _fail("bad_value")
    major, minor, patch = _version_tuple(version)
    if bump == "major":
        major, minor, patch = major + 1, 0, 0
    elif bump == "minor":
        minor, patch = minor + 1, 0
    else:
        patch += 1
    text = "%d.%d.%d" % (major, minor, patch)
    if VERSION_RE.fullmatch(text) is None:
        _fail("bad_version")
    return text


def _release(state, bump, now):
    """Registra un release: version nueva, una entrada {version, date, cards} en `releases` (la fecha es la de `now`; las claves,
    por numero) y `release` marcado en cada tarjeta `done` que aun no tenia. Las demas tarjetas no se tocan; un sprint abierto sigue
    abierto. Sin tarjetas nuevas tambien vale (cards vacio). La fecha no puede ser anterior a la de ningun release ya registrado
    (release_date). Una tarjeta con release no se reabre despues (`_move`: released)."""
    _require_timestamp(now)
    version = next_version(state["version"], bump)
    if state["releases"] and now[:10] < max(item["date"] for item in state["releases"]):
        _fail("release_date")
    keys = sorted((k for k, e in state["cards"].items() if e["state"] == "done" and e["release"] is None),
                  key=lambda k: int(k[1:]))
    for key in keys:
        state["cards"][key]["release"] = version
    state["version"] = version
    state["releases"].append({"version": version, "date": now[:10], "cards": keys})


def _start(state, now, estimates, deps):
    _require_timestamp(now)
    if type(estimates) is not dict:
        _fail("bad_value")
    live = _live_sprint(state)
    if live is None or live["state"] != "planning":
        _fail("bad_transition")
    if not live["committed"]:
        _fail("no_cards")
    _require_deps(deps, live["committed"])
    if state["config"]["budget_tokens"] is None:
        _fail("no_budget")
    total = 0
    for key in live["committed"]:
        points = estimates.get(key)
        if not (type(points) is int and points in ESTIMATES):
            _fail("bad_value")
        total += points
    for key in live["committed"]:
        for dep in deps[key]:
            target = state["cards"].get(dep)
            if target is None:
                _fail("dependency_unknown")
            if target["state"] != "done" and dep not in live["committed"]:
                _fail("dependency_not_done")
    _require_not_before_last(state, now)
    for key in live["committed"]:
        _entry(state, key)["points"] = estimates[key]
    live["state"] = "open"
    live["started"] = now
    live["points_committed"] = total
    live["budget_tokens"] = state["config"]["budget_tokens"]
    live["cap_days"] = state["config"]["cap_days"]


def _move(state, key, to, now, deps, budget_exhausted, cap_expired):
    if to not in ("todo", "doing", "done"):
        _fail("bad_value")
    live = _live_sprint(state)
    if live is None or live["state"] != "open":
        _fail("no_open_sprint")
    entry = _entry(state, key)
    if entry["release"] is not None:
        _fail("released")   # una tarjeta que ya salio en un release no se reabre (13B, T2)
    if entry["sprint"] != live["n"]:
        _fail("bad_transition")
    _require_timestamp(now)
    _require_not_before_last(state, now)
    if to == "doing":
        _require_deps(deps, [key])
        if type(budget_exhausted) is not bool or type(cap_expired) is not bool:
            _fail("bad_value")
        if entry["state"] != "todo":
            _fail("bad_transition")
        for dep in deps[key]:
            target = state["cards"].get(dep)
            if target is None:
                _fail("dependency_unknown")
            if target["state"] != "done":
                _fail("dependency_not_done")
        if any(k != key and e["state"] == "doing" for k, e in state["cards"].items()):
            _fail("another_doing")
        if state["config"]["integration_branch"] is None:
            _fail("no_integration_branch")
        if budget_exhausted:
            _fail("budget_exhausted")
        if cap_expired:
            _fail("cap_expired")
        entry["intervals"].append([now, None])
        if entry["id"] is None:
            entry["id"] = card_id(live["n"], key, entry["slug"])
        entry["state"] = "doing"
    elif to == "done":
        if entry["state"] != "doing":
            _fail("bad_transition")
        _close_interval(entry, now)
        entry["state"] = "done"
    else:
        if entry["state"] not in ("doing", "done"):
            _fail("bad_transition")
        _close_interval(entry, now)
        entry["state"] = "todo"


def _measure(state, measures, sprint_tokens):
    """Guarda la ultima medida (T7). `measures` es clave -> medida completa (MEASURE_KEYS, enteros >= 0) de tarjetas conocidas y
    `sprint_tokens` lo medido en el sprint abierto; los dos son obligatorios (no hay valor por defecto que falle abierto). La medida
    de una tarjeta es ACUMULADA (todos sus intervalos) y reemplaza a la anterior; `measured_tokens` es solo de ESTE sprint y es lo que
    cuenta contra su presupuesto: una tarjeta arrastrada de otro sprint o quitada de este no lo cambia. MONOTONA (decision de la ronda
    de correcciones de T7, sin esquema nuevo): una medida nueva nunca baja un contador de la anterior ni `measured_tokens`; por campo
    gana el mayor (transcripciones borradas o leidas desde otro clon no pueden abrir la barrera del presupuesto)."""
    if type(measures) is not dict or not _int_in(sprint_tokens, 0, MEASURE_MAX):
        _fail("bad_value")
    live = _live_sprint(state)
    if live is None or live["state"] != "open":
        _fail("no_open_sprint")
    for key, value in measures.items():
        if not valid_key(key) or value is None or not _measure_ok(value):
            _fail("bad_value")
        _entry(state, key)
    for key, value in measures.items():
        old = state["cards"][key]["measure"]
        state["cards"][key]["measure"] = dict(value) if old is None else dict((name, max(old[name], value[name])) for name in MEASURE_KEYS)
    live["measured_tokens"] = sprint_tokens if live["measured_tokens"] is None else max(live["measured_tokens"], sprint_tokens)


def points_done(state, n):
    """Puntos terminados del sprint `n`: suma de `points` (None cuenta 0) de las tarjetas `done` con `sprint == n`. Pura: no
    modifica `state`, que debe ser un estado ya validado. Fuente unica del cierre y del tablero."""
    total = 0
    for entry in state["cards"].values():
        if entry["state"] == "done" and entry["sprint"] == n:
            total += entry["points"] or 0
    return total


def _close(state, now):
    _require_timestamp(now)
    live = _live_sprint(state)
    if live is None or live["state"] != "open":
        _fail("bad_transition")
    _require_not_before_last(state, now)
    done_points = points_done(state, live["n"])
    for entry in state["cards"].values():
        if entry["sprint"] != live["n"]:
            continue
        if entry["state"] in ("todo", "doing"):
            _close_interval(entry, now)
            entry["state"] = "backlog"
            entry["sprint"] = None
            entry["points"] = None
    live["state"] = "closed"
    live["closed"] = now
    live["points_done"] = done_points


def carried_over(before, after):
    """Claves que el cierre devolvio al backlog (estaban en todo o doing): el arrastre del sprint."""
    for side in (before, after):
        if type(side) is not dict or type(side.get("cards")) is not dict:
            _fail("bad_value")
        if not all(type(e) is dict and "state" in e for e in side["cards"].values()):
            _fail("bad_value")
    out = []
    for key, entry in before["cards"].items():
        if entry["state"] in ("todo", "doing") and after["cards"].get(key, {}).get("state") == "backlog":
            out.append(key)
    return sorted(out)


# --- cierre del sprint (T8, puras): velocidad, tokens por punto, capacidad sugerida y registro de cierre ---

VELOCITY_LAST = 3
TOKEN_FIELDS = ("input_tokens", "output_tokens", "cache_creation_tokens", "cache_read_tokens")


def _key_order(key):
    return int(key[1:])


def velocity(state):
    """Velocidad: media de `points_done` de los ultimos VELOCITY_LAST sprints cerrados, o None si no hay ninguno. `state` es un
    estado ya validado."""
    done = [item["points_done"] for item in state["sprints"] if item["state"] == "closed" and type(item["points_done"]) is int]
    done = done[-VELOCITY_LAST:]
    return sum(done) / float(len(done)) if done else None


def tokens_per_point(state):
    """Tokens por punto: la MEDIANA de (tokens de la medida de la tarjeta / sus puntos) sobre las tarjetas `done` con medida y con
    puntos mayores que cero de los ultimos VELOCITY_LAST sprints cerrados. Los tokens son los cuatro campos de TOKEN_FIELDS de
    `measure` (acumulado de la tarjeta). Sin ninguna, None: no hay valor por defecto y no se estima nada."""
    closed = [item["n"] for item in state["sprints"] if item["state"] == "closed"][-VELOCITY_LAST:]
    ratios = []
    for entry in state["cards"].values():
        if entry["state"] != "done" or entry["sprint"] not in closed or entry["measure"] is None:
            continue
        if type(entry["points"]) is not int or entry["points"] <= 0:
            continue
        ratios.append(sum(entry["measure"][name] for name in TOKEN_FIELDS) / float(entry["points"]))
    if not ratios:
        return None
    ratios.sort()
    middle = len(ratios) // 2
    return ratios[middle] if len(ratios) % 2 == 1 else (ratios[middle - 1] + ratios[middle]) / 2.0


def check_sprint_record(text):
    """Valida el texto de un registro de cierre con el mismo analizador que usa la escritura (tope SPRINT_MAX_BYTES, sin
    caracteres ocultos ni CR, marcador en la primera linea). Lanza ProductError; pura, no escribe."""
    _validate_area_text("sprint", ("sprints", "s1.md"), text)


def _half_up(value):
    return int(value + 0.5)


def _overlap_seconds(intervals, start, end):
    """Segundos de los intervalos [a, b] (instantes `AAAA-MM-DDTHH:MM:SSZ`, un b None llega hasta `end`) que caen en [start, end]."""
    fmt = "%Y-%m-%dT%H:%M:%SZ"
    total = 0
    for first, last in intervals:
        low = max(first, start)
        high = min(end if last is None else last, end)
        if high > low:
            total += int((datetime.datetime.strptime(high, fmt) - datetime.datetime.strptime(low, fmt)).total_seconds())
    return total


def _hours(seconds):
    return "%.2f h" % (seconds / 3600.0)


def render_sprint_record(before, after):
    """El registro de cierre `sprints/s<N>.md` (3.6) de `before` (estado con el sprint abierto) a `after` (el mismo ya cerrado por
    next_state): marcador, bloque de datos y la seccion Review vacia. Solo numeros, fechas, claves, IDs y nombres de rama de alfabeto
    cerrado; ningun texto libre. Cada fila es una tarjeta del sprint (`done` o arrastrada): Tokens, Requests y Agent time salen de su
    `measure` ACUMULADO (guion si no hay medida); Wall time se calcula de sus intervalos recortados a la ventana del sprint. Velocidad,
    tokens por punto y capacidad sugerida se calculan sobre `after` (con este cierre)."""
    live = _live_sprint(before)
    if live is None or live["state"] != "open":
        _fail("bad_transition")
    n = live["n"]
    sprint = [item for item in after["sprints"] if item["n"] == n]
    if len(sprint) != 1 or sprint[0]["state"] != "closed":
        _fail("bad_transition")
    sprint = sprint[0]
    keys = sorted((k for k, e in before["cards"].items() if e["sprint"] == n and e["state"] in ("todo", "doing", "done")),
                  key=_key_order)
    done_ids = [before["cards"][k]["id"] or k for k in keys if before["cards"][k]["state"] == "done"]
    carried = sorted(carried_over(before, after), key=_key_order)
    carried_ids = [before["cards"][k]["id"] or k for k in carried]
    rows = []
    wall = 0
    agent = 0
    measured_any = False
    for key in keys:
        old = before["cards"][key]
        entry = after["cards"][key]
        seconds = _overlap_seconds(entry["intervals"], sprint["started"], sprint["closed"])
        wall += seconds
        measure = entry["measure"]
        if measure is None:
            tokens = requests = agent_cell = "-"
        else:
            measured_any = True
            agent += measure["agent_seconds"]
            tokens = "%d" % sum(measure[name] for name in TOKEN_FIELDS)
            requests = "%d" % measure["requests"]
            agent_cell = _hours(measure["agent_seconds"])
        rows.append("| %s | %s | %s | %s | %s | %s | %s | %s |" % (
            key, "-" if old["id"] is None else branch_name(old["id"]), "-" if old["points"] is None else "%d" % old["points"],
            "Done" if old["state"] == "done" else "Carried over", tokens, requests, _hours(seconds), agent_cell))
    speed = velocity(after)
    per_point = tokens_per_point(after)

    def names(items):
        return ", ".join(items) if items else "none"

    lines = [SPRINT_MARKER, "# Sprint s%d" % n, "", "<!-- sprint:data:start -->",
             "Started: %s   Closed: %s" % (sprint["started"], sprint["closed"]),
             "Points committed: %d   Points done: %d" % (sprint["points_committed"], sprint["points_done"]),
             "Done: " + names(done_ids),
             "Carried over: %s   Added after commit: %s   Dropped: %s" % (names(carried_ids), names(sprint["added"]),
                                                                          names(sprint["dropped"])),
             "Token budget: %d   Measured tokens (subagents): %s" % (
                 sprint["budget_tokens"], "not measured" if sprint["measured_tokens"] is None else "%d" % sprint["measured_tokens"]),
             "Day cap: %s   Wall time: %s   Agent time (cumulative): %s" % (
                 "none" if sprint["cap_days"] is None else "%d days" % sprint["cap_days"], _hours(wall),
                 _hours(agent) if measured_any else "not measured"),
             "Velocity (last sprints): %s   Tokens per point (median): %s" % (
                 "no data" if speed is None else "%.1f" % speed, "no data" if per_point is None else "%d" % _half_up(per_point)),
             "Suggested capacity for next sprint: " + ("no data" if speed is None else "%d points" % _half_up(speed)),
             "| Card | Branch | Points | Status | Tokens | Requests | Wall time | Agent time (cumulative) |"]
    lines += rows
    lines += ["<!-- sprint:data:end -->", "", "## Review", "<filled in later by the orchestrating session>", ""]
    return "\n".join(lines)


_ACTIONS = ("admit", "cancel", "add", "drop", "set_budget", "set_days", "set_branch", "set_remote", "start", "move", "measure", "close", "release")


def next_state(state, action, *, key=None, to=None, now=None, cards=None, deps=None, estimates=None,
               value=None, prd_sha256=None, budget_exhausted=None, cap_expired=None, measures=None, sprint_tokens=None):
    """Aplica UNA transicion de 3.6 sobre una copia del estado y devuelve la copia nueva (el original no se
    muta). `deps` es clave -> dependencias de las tarjetas (de sus archivos); `estimates`, clave -> estimacion;
    `budget_exhausted` y `cap_expired` (bool) los decide quien llama con la ultima medida y el reloj.
    Los argumentos que protegen la integridad NO tienen valor por defecto que falle abierto: `prd_sha256` y `deps`
    en `admit`, `deps` en `cancel`, `estimates` y `deps` en `start`, `estimates` en `add` con el sprint abierto y
    `deps`, `budget_exhausted` y `cap_expired` en `move ... doing`, `measures` y `sprint_tokens` en `measure` (T7) y `to` (el salto: `major`, `minor` o `patch`) y
    `now` en `release` (13B, T2); si faltan o
    tienen un tipo incorrecto, `bad_value`.
    Lanza ProductError con el motivo; el estado de entrada y el resultado se validan.

    Contrato para quien llama (T4): `admit` exige las dependencias de TODAS las tarjetas conocidas y `cancel` las de
    todas las no canceladas (una clave sin entrada en `deps` es bad_value). Si el archivo de alguna de esas tarjetas
    es ilegible o es una tarjeta de archivo invalido, no hay dependencias fiables para ella: quien llama NO debe
    rellenar `deps` con una lista vacia ni omitir la tarjeta, sino detener la orden con el motivo de esa tarjeta; solo
    asi un ciclo o un dependiente oculto no se cuelan."""
    if type(action) is not str or action not in _ACTIONS:
        _fail("bad_action")
    problems = validate_state(state)
    if problems:
        _fail("invalid_state", problems)
    new = copy.deepcopy(state)
    if action == "admit":
        _admit(new, cards, deps, prd_sha256)
    elif action == "cancel":
        _cancel(new, key, deps)
    elif action == "add":
        _add(new, key, estimates)
    elif action == "drop":
        _drop(new, key)
    elif action in ("set_budget", "set_days", "set_branch", "set_remote"):
        _set(new, action, value)
    elif action == "start":
        _start(new, now, estimates, deps)
    elif action == "move":
        _move(new, key, to, now, deps, budget_exhausted, cap_expired)
    elif action == "measure":
        _measure(new, measures, sprint_tokens)
    elif action == "release":
        _release(new, to, now)
    else:
        _close(new, now)
    problems = validate_state(new)
    if problems:
        _fail("invalid_state", problems)
    return new


# --- aprobacion del PRD (T3, puras): estado inicial, estado de la aprobacion y aprobar ---

PRD_STATUSES = ("draft", "approved", "changed")


def initial_state():
    """Estado inicial de un producto (esquema 1, version 0.0.0, sin PRD aprobado, sin tarjetas, sprints ni releases): el
    que crea `prd approve` cuando todavia no existe product.json. Siempre valido."""
    return {"schema": SCHEMA, "version": "0.0.0", "prd": None,
            "config": {"budget_tokens": None, "cap_days": None, "integration_branch": None},
            "cards": {}, "sprints": [], "releases": []}


def prd_status(state, sha256):
    """Estado de la aprobacion del PRD frente a su hash canonico actual: `approved` si el estado trae un PRD aprobado con
    ese hash, `changed` si trae uno aprobado con OTRO hash (el PRD se edito despues: deja de estar aprobado, 3.3) y
    `draft` si no hay estado o el estado no tiene PRD aprobado. `state` es None o un estado ya validado; `sha256` son 64
    hex en minuscula (si no, bad_value)."""
    if type(sha256) is not str or SHA_RE.fullmatch(sha256) is None:
        _fail("bad_value")
    if state is None:
        return "draft"
    problems = validate_state(state)
    if problems:
        _fail("invalid_state", problems)
    if state["prd"] is None:
        return "draft"
    return "approved" if state["prd"]["sha256"] == sha256 else "changed"


def approve_prd(state, sha256, now):
    """Copia del estado con el PRD aprobado: {"sha256": <hash canonico>, "approved": <instante UTC>}. El resto del estado
    (tarjetas, sprints, configuracion, version) queda igual. `sha256` son 64 hex en minuscula y `now` un instante
    `AAAA-MM-DDTHH:MM:SSZ` valido (bad_value o bad_timestamp si no). El estado de entrada se valida y no se muta; el
    resultado tambien se valida."""
    if type(sha256) is not str or SHA_RE.fullmatch(sha256) is None:
        _fail("bad_value")
    _require_timestamp(now)
    problems = validate_state(state)
    if problems:
        _fail("invalid_state", problems)
    new = copy.deepcopy(state)
    new["prd"] = {"sha256": sha256, "approved": now}
    problems = validate_state(new)
    if problems:
        _fail("invalid_state", problems)
    return new


# --- area docs/product/ (T2): rutas de lista cerrada y reescritura de las lineas espejo (puras) ---

ETAG_ABSENT = "absent"
AREA_FOLDERS = ("docs", "product")
AREA_SUBS = ("cards", "sprints")
_CARD_NAME_RE = re.compile("(?P<key>" + KEY_PATTERN + ")-(?=[a-z0-9-]{1,40}\\.md\\Z)(?P<slug>" + SLUG_PATTERN +
                           ")\\.md\\Z")
_SPRINT_NAME_RE = re.compile(SPRINT_PATTERN + "\\.md\\Z")
_OWN_TMP = re.compile("\\.[A-Za-z0-9._-]{1,80}\\.[0-9a-f]{16}\\.tmp\\Z")
BOARD_MAX_BYTES = 1024
BOARDMAP_MAX_BYTES = 65536
PLANNER_MAX_BYTES = 1024
PLANNERMAP_MAX_BYTES = 65536
AREA_LIMITS = {"state": STATE_MAX_BYTES, "prd": PRD_MAX_BYTES, "card": CARD_MAX_BYTES, "sprint": SPRINT_MAX_BYTES,
               "board": BOARD_MAX_BYTES, "boardmap": BOARDMAP_MAX_BYTES,
               "planner": PLANNER_MAX_BYTES, "plannermap": PLANNERMAP_MAX_BYTES}
AreaFile = collections.namedtuple("AreaFile", "text etag")


def area_rel_kind(rel):
    """Ruta relativa a docs/product/ -> (clase, partes). Lista cerrada: `product.json`, `PRD.md`, `board.json`,
    `board-map.json`, `planner.json`, `planner-map.json`, `cards/<clave>-<slug>.md` y `sprints/s<N>.md`; cualquier otra cosa (tambien una ruta con `..`,
    barra invertida, NUL o salto de linea) es io_bad_path. Ningun argumento de una orden es una ruta: la clave y el
    slug salen de regex cerradas."""
    if type(rel) is not str:
        _fail("io_bad_path")
    if rel == "product.json":
        return "state", (rel,)
    if rel == "board.json":
        return "board", (rel,)
    if rel == "board-map.json":
        return "boardmap", (rel,)
    if rel == "planner.json":
        return "planner", (rel,)
    if rel == "planner-map.json":
        return "plannermap", (rel,)
    if rel == "PRD.md":
        return "prd", (rel,)
    parts = tuple(rel.split("/"))
    if len(parts) == 2:
        if parts[0] == "cards" and _CARD_NAME_RE.fullmatch(parts[1]) is not None:
            return "card", parts
        if parts[0] == "sprints" and _SPRINT_NAME_RE.fullmatch(parts[1]) is not None:
            return "sprint", parts
    _fail("io_bad_path")


def _validate_area_text(kind, parts, text):
    """Valida el contenido a escribir con el analizador de su clase (los mismos que usa la lectura)."""
    if kind == "state":
        parse_state(text)
    elif kind == "prd":
        parse_prd(text)
    elif kind == "card":
        parse_card(text, parts[1])
    elif kind in ("board", "boardmap"):
        # importacion diferida: sl_boardmap importa sl_product al cargar; al llamar, los dos ya estan cargados (sin ciclo)
        # Si el import falla (ImportError) la excepcion sube tal cual: falla cerrado, no se escribe nada. T3 de c05 decide
        # si la traduce a un motivo de ProductError.
        import sl_boardmap
        failed = False
        try:
            if kind == "board":
                sl_boardmap.parse_board(text)
            else:
                sl_boardmap.parse_map(text)
        except sl_boardmap.MapError:
            failed = True
        if failed:   # el error se lanza fuera del except: sin contexto ni texto del analizador
            _fail("bad_board_file" if kind == "board" else "bad_board_map")
    elif kind in ("planner", "plannermap"):
        # importacion diferida, igual que board: sl_plannermap importa sl_product al cargar
        import sl_plannermap
        failed = False
        try:
            if kind == "planner":
                sl_plannermap.parse_planner(text)
            else:
                sl_plannermap.parse_map(text)
        except sl_plannermap.MapError:
            failed = True
        if failed:   # fuera del except: sin contexto ni texto del analizador
            _fail("bad_planner_file" if kind == "planner" else "bad_planner_map")
    else:
        checked = _check_text(text, SPRINT_MAX_BYTES, False)
        if checked.split("\n", 1)[0] != SPRINT_MARKER:
            _fail("marker")


def mirror_card_text(text, filename, sprint, status, branch):
    """Reescribe SOLO las tres lineas espejo de una tarjeta (`sprint:`, `status:` y `branch:`, lineas 9 a 11 del
    texto) y devuelve el texto nuevo; el resto queda byte a byte. `sprint` es None o un entero de 1 a 999; `status`
    uno de STATUSES; `branch` None o `card/<ID>`. El original y el resultado se validan con parse_card (con el nombre
    de archivo): una tarjeta de archivo invalido, o un resultado invalido, lanza ProductError con el motivo de
    parse_card. Una tarjeta con todos los criterios marcados se puede mover entre estados (In Progress a Done, Done a
    To Do): parse_card exige al menos un criterio, no uno abierto (eso se comprueba al admitir)."""
    parse_card(text, filename)
    if sprint is not None and (type(sprint) is not int or not 1 <= sprint <= 999):
        _fail("bad_sprint")
    if type(status) is not str or status not in STATUSES:
        _fail("bad_status")
    if branch is not None and (type(branch) is not str or not branch.startswith(BRANCH_PREFIX)
                               or not valid_id(branch[len(BRANCH_PREFIX):])):
        _fail("bad_branch")
    lines = text.split("\n")
    lines[8] = "sprint: " + ("-" if sprint is None else "s%d" % sprint)
    lines[9] = "status: " + status
    lines[10] = "branch: " + ("-" if branch is None else branch)
    new = "\n".join(lines)
    parse_card(new, filename)
    return new


def _to_lf(kind, text):
    """Texto de un archivo del area con CRLF convertido a LF para las clases tarjeta, estado, sprint, board, boardmap, planner y plannermap (el PRD ya tiene su
    hash canonico y sus analizadores admiten CRLF, asi que se devuelve tal cual). Un retorno de carro suelto se deja: lo
    rechaza el analizador."""
    if kind in ("state", "card", "sprint", "board", "boardmap", "planner", "plannermap"):
        return text.replace("\r\n", "\n")
    return text


def _etag_of(raw):
    """Etag de unos bytes leidos (SHA-256) o ETAG_ABSENT si no hay archivo (raw es None)."""
    if raw is None:
        return ETAG_ABSENT
    return hashlib.sha256(raw).hexdigest()


def _current_is_valid(kind, parts, raw):
    """True si los bytes del archivo ACTUAL pasan el analizador de su clase (tras normalizar CRLF a LF en tarjeta,
    estado, sprint, board, boardmap, planner y plannermap). Sirve para no reemplazar sin querer un archivo que ya era invalido."""
    ok = False
    try:
        _validate_area_text(kind, parts, _to_lf(kind, raw.decode("utf-8")))
        ok = True
    except (UnicodeError, ProductError):
        pass
    return ok


# --- SECCION DE E/S (T2) ---
# Todo lo que usa `os`, `stat`, `ntpath` o `ui_config` vive en las funciones de IO_FUNCTIONS (tests/test_sl_product.py).
# Un error se lanza siempre fuera de todo `except` para que su __context__ quede vacio (sin texto del sistema).
# Lectura: el texto de una tarjeta, del estado, de un sprint, de board, de boardmap, de planner y de plannermap sale con CRLF convertido a LF (un checkout con
# core.autocrlf los deja en CRLF); el etag es SIEMPRE el SHA-256 de los bytes CRUDOS leidos. Escritura: los bytes que se
# graban son LF (el archivo pasa a LF), asi que el espejo ya no es byte a byte sobre un CRLF de entrada, solo sobre el
# texto normalizado; el PRD se devuelve y se graba tal cual.
# LIMITES aceptados (sin dir_fd en Windows no se pueden cerrar del todo; no se usa _pin_folders):
#  - queda una ventana residual entre el ultimo lstat/_recheck y el renombrado; si una carpeta se cambia por otra en ese
#    intervalo, _recheck lo detecta (io_changed), pero el temporal se borra por ruta, en la carpeta nueva, y el de la
#    carpeta movida queda abandonado;
#  - en Windows un Ctrl+C entre el retorno de os.open y la asignacion del descriptor puede dejar un temporal sin dueno;
#  - _ensure_folders: si una carpeta padre se cambia por una junction entre comprobarla y el mkdir, se crea UNA carpeta
#    vacia fuera del area (el _recheck posterior aborta la escritura, pero la carpeta vacia queda);
#  - con ETAG_ABSENT el archivo nuevo se publica sin pisar (os.rename en Windows, que falla si el destino existe; os.link
#    y borrado del temporal propio en POSIX, rama sin verificar); un archivo que aparece justo antes no se pisa (io_replace);
#  - un volumen sin identidad estable (st_ino 0) falla cerrado (io_changed) al comparar carpetas y archivos;
#  - el archivo ya existente se analiza con el analizador de su clase antes de reemplazarlo (io_invalid_file) salvo
#    replace_invalid=True; entre ese analisis y el reemplazo queda la misma ventana residual que arriba;
#  - un enlace duro creado sobre el archivo despues de la comprobacion final no se detecta; el rastro (nlink mayor que 1)
#    lo rechaza la siguiente lectura;
#  - el `root` (carpeta del proyecto) lo valida quien llama (sl_cli._resolve_project): aqui solo se exige texto absoluto
#    sin controles ni `..` (en Windows, con unidad y sin prefijos de dispositivo ni UNC), de a lo sumo MAX_ROOT_CHARS, y
#    que sea una carpeta real y sin enlace.

MAX_ROOT_CHARS = 1024


def _root_text_ok(root):
    """Reglas de TEXTO de `root`, las mismas que sl_cli._resolve_project: texto absoluto sin controles ni componente
    `..`; en Windows con unidad (`X:` y una barra), sin UNC, sin prefijos de dispositivo (dos barras invertidas y `?` o
    `.`) y sin `:` tras la unidad; en POSIX con una sola barra inicial."""
    if type(root) is not str or not root or len(root) > MAX_ROOT_CHARS:
        return False
    if has_hidden_chars(root) or "\n" in root or "\t" in root:
        return False
    flat = "/".join(root.split(chr(92)))
    if ".." in flat.split("/") or not os.path.isabs(root):
        return False
    if os.name == "nt":
        drive = ntpath.splitdrive(root)[0]
        return (len(drive) == 2 and drive[1] == ":" and drive[0].isascii() and drive[0].isalpha()
                and ":" not in root[2:] and flat[2:3] == "/")
    return root.startswith("/") and not root.startswith("//")


def _lstat_folder(path):
    """lstat de una carpeta: None si no existe; ProductError si es un enlace o punto de reanalisis, si no es una
    carpeta o si no se puede mirar."""
    failure = None
    st = None
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        return None
    except (OSError, ValueError):
        failure = "io_unreadable"
    if failure is None:
        if ui_config.is_link(st):
            failure = "io_link"
        elif not stat.S_ISDIR(st.st_mode):
            failure = "io_not_dir"
    if failure is not None:
        _fail(failure)
    return st


def _walk_folders(root, subs):
    """Comprueba `root` y cada carpeta de `subs` por debajo (una a una, con lstat). Devuelve (cadena, completa): la
    cadena de (ruta, lstat) de las que existen, la raiz primero, y si existen todas."""
    if not _root_text_ok(root):
        _fail("io_unreadable")
    st = _lstat_folder(root)
    if st is None:
        _fail("io_unreadable")
    chain = [(root, st)]
    path = root
    for name in subs:
        path = os.path.join(path, name)
        st = _lstat_folder(path)
        if st is None:
            return chain, False
        chain.append((path, st))
    return chain, True


def _chain_unchanged(chain):
    """Repite el lstat de cada carpeta de la cadena y compara su identidad con la de antes. Falla cerrado (io_changed)
    si una carpeta desaparecio, cambio de identidad o alguna de las dos mediciones no trae identidad (st_ino 0)."""
    for path, before in chain:
        now = _lstat_folder(path)
        if now is None or before.st_ino == 0 or now.st_ino == 0 or not ui_config.same_identity(before, now):
            _fail("io_changed")


def _open_for_read(path, st, limit):
    """Abre `path` de solo lectura (sin seguir enlaces donde el sistema lo permite) y lee como mucho limit + 1 bytes.
    La identidad del archivo ABIERTO debe ser la del lstat previo `st` (estricta: sin st_ino, io_changed) y debe tener
    un solo enlace duro. Devuelve (bytes, motivo): motivo None si se leyo."""
    flags = os.O_RDONLY
    if hasattr(os, "O_BINARY"):
        flags |= os.O_BINARY
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    if hasattr(os, "O_NONBLOCK"):
        flags |= os.O_NONBLOCK
    try:
        fd = os.open(path, flags)
    except (OSError, ValueError):
        return None, "io_unreadable"
    raw = None
    failure = "io_unreadable"
    try:
        try:
            now = os.fstat(fd)
            if not stat.S_ISREG(now.st_mode):
                failure = "io_changed"
            elif now.st_nlink > 1:
                failure = "io_hardlink"
            elif not ui_config.strict_same_file(st, now):
                failure = "io_changed"
            else:
                chunks = []
                total = 0
                while total <= limit:
                    chunk = os.read(fd, limit + 1 - total)
                    if not chunk:
                        break
                    chunks.append(chunk)
                    total += len(chunk)
                raw = b"".join(chunks)
                failure = None
        except OSError:
            pass
    finally:
        try:
            os.close(fd)
        except OSError:
            raw = None
            failure = "io_unreadable"
    return raw, failure


def _read_regular(path, limit):
    """Bytes de un archivo normal con un solo enlace duro (como mucho limit + 1), o None si no existe."""
    failure = None
    st = None
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        return None
    except (OSError, ValueError):
        failure = "io_unreadable"
    if failure is None:
        if ui_config.is_link(st):
            failure = "io_link"
        elif not stat.S_ISREG(st.st_mode):
            failure = "io_not_file"
        elif st.st_nlink > 1:
            failure = "io_hardlink"
    raw = None
    if failure is None:
        raw, failure = _open_for_read(path, st, limit)
    if failure is not None:
        _fail(failure)
    return raw


def _current_bytes(dest, limit):
    """Bytes del archivo actual (tope `limit`; si lo supera, too_big), o None si no existe."""
    raw = _read_regular(dest, limit)
    if raw is not None and len(raw) > limit:
        _fail("too_big")
    return raw


def read_area_file(root, rel):
    """Lee `rel` (lista cerrada, ver area_rel_kind) bajo `<root>/docs/product/`. Devuelve AreaFile(text, etag) con el
    texto UTF-8 (BOM incluido: lo juzgan los analizadores; CRLF convertido a LF en tarjeta, estado, sprint, board,
    boardmap, planner y plannermap, y tal cual en el PRD) y el etag (SHA-256 de los bytes CRUDOS leidos), o None si el archivo o alguna de sus carpetas no
    existe. Tope por clase (AREA_LIMITS) sobre lo leido; un enlace, junction, carpeta con el nombre del archivo, mas de
    un enlace duro, UTF-8 invalido o un tope superado lanzan ProductError (io_*, too_big). Tras leer repite el lstat de
    la cadena de carpetas (io_changed si alguna cambio de identidad, tambien cuando no hay archivo). No escribe nada.
    AVISO: el texto devuelto NO esta saneado (puede traer controles, bidi o ancho cero): quien lo muestre (T3) debe
    sacarlo con visible_escapes y nunca crudo."""
    kind, parts = area_rel_kind(rel)
    chain, complete = _walk_folders(root, AREA_FOLDERS + parts[:-1])
    if not complete:
        return None
    limit = AREA_LIMITS[kind]
    raw = _read_regular(os.path.join(chain[-1][0], parts[-1]), limit)
    _chain_unchanged(chain)   # tambien si no hay archivo: una carpeta cambiada durante la lectura no se da por buena
    if raw is None:
        return None
    if len(raw) > limit:
        _fail("too_big")
    text = None
    try:
        text = raw.decode("utf-8")
    except UnicodeError:
        pass
    if text is None:
        _fail("io_not_utf8")
    return AreaFile(_to_lf(kind, text), hashlib.sha256(raw).hexdigest())


def list_area(root, sub):
    """Nombres de `cards` o `sprints` que casan con la forma cerrada, ordenados, y cuantas entradas se ignoraron
    (otros nombres). Una carpeta que falta da ((), 0). No sigue enlaces ni mira el contenido; tope LIST_MAX_ENTRIES
    entradas (io_too_many). Tras recorrer la carpeta repite el lstat de la cadena y compara identidades (io_changed)."""
    if type(sub) is not str or sub not in AREA_SUBS:
        _fail("io_bad_path")
    chain, complete = _walk_folders(root, AREA_FOLDERS + (sub,))
    if not complete:
        return (), 0
    pattern = _CARD_NAME_RE if sub == "cards" else _SPRINT_NAME_RE
    names = []
    ignored = 0
    count = 0
    failure = None
    try:
        with os.scandir(chain[-1][0]) as entries:
            for entry in entries:
                count += 1
                if count > LIST_MAX_ENTRIES:
                    failure = "io_too_many"
                    break
                if pattern.fullmatch(entry.name) is not None:
                    names.append(entry.name)
                else:
                    ignored += 1
    except (OSError, ValueError):
        failure = "io_unreadable"
    if failure is not None:
        _fail(failure)
    _chain_unchanged(chain)
    return tuple(sorted(names)), ignored


def _temporary_name(folder, base):
    """Ruta de un temporal aleatorio `.<nombre>.<16 hex>.tmp` en la misma carpeta."""
    return os.path.join(folder, "." + base + "." + os.urandom(8).hex() + ".tmp")


def _open_temporary(path):
    """Crea el temporal (O_EXCL, 0600). Devuelve el descriptor, o None si no se pudo (el nombre ya existia: no es
    nuestro y no se toca)."""
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    if hasattr(os, "O_BINARY"):
        flags |= os.O_BINARY
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    try:
        return os.open(path, flags, 0o600)
    except OSError:
        return None


def _fill_temporary(fd, data):
    """Graba `data` en el descriptor, lo sincroniza si el sistema puede y lo cierra. False ante un fallo, tambien si
    falla el cierre."""
    ok = False
    try:
        try:
            if hasattr(os, "fchmod"):
                os.fchmod(fd, 0o600)
            view = memoryview(data)
            while len(view):
                view = view[os.write(fd, view):]
            try:
                os.fsync(fd)
            except OSError:
                pass
            ok = True
        except OSError:
            pass
    finally:
        try:
            os.close(fd)
        except OSError:
            ok = False
    return ok


def _close_fd(fd):
    """Cierra un descriptor; un fallo (por ejemplo, ya estaba cerrado) se ignora. True si lo cerro."""
    try:
        os.close(fd)
    except OSError:
        return False
    return True


def _replace_file(src, dst):
    try:
        os.replace(src, dst)
    except OSError:
        return False
    return True


def _publish_new(src, dst):
    """Publica `src` como `dst` SIN pisar un destino que ya exista (el archivo nuevo, con ETAG_ABSENT). Windows:
    os.rename, que falla si el destino existe. POSIX: os.link (falla si existe); el temporal queda enlazado y lo borra
    quien llama. Devuelve "renamed", "linked" o None si no se pudo (tambien si el destino aparecio)."""
    how = None
    try:
        if os.name == "nt":
            os.rename(src, dst)
            how = "renamed"
        else:
            os.link(src, dst)
            how = "linked"
    except OSError:
        how = None
    return how


def _make_folder(path):
    """Crea UNA carpeta (os.mkdir, nunca makedirs). True si la creo o ya existia (la comprueba quien llama)."""
    try:
        os.mkdir(path)
    except FileExistsError:
        return True
    except OSError:
        return False
    return True


def _unlink_temporary(path):
    """La unica llamada a os.unlink del modulo: borra SOLO un temporal con la forma de los propios (`_OWN_TMP`) y
    solo la llama write_area_file sobre el que creo. Ante cualquier otro nombre no hace nada (False). True si el
    temporal ya no existe (lo borro o no estaba); False si no se pudo borrar o el nombre no es de un temporal propio."""
    if type(path) is not str or _OWN_TMP.fullmatch(os.path.basename(path)) is None:
        return False
    try:
        os.unlink(path)
    except FileNotFoundError:
        return True
    except OSError:
        return False
    return True


def _ensure_folders(chain, subs):
    """Crea, de una en una y comprobando cada una, las carpetas de `subs` que faltan tras la cadena existente."""
    path = chain[-1][0]
    for name in subs[len(chain) - 1:]:
        path = os.path.join(path, name)
        if not _make_folder(path):
            _fail("io_mkdir")
        st = _lstat_folder(path)
        if st is None:
            _fail("io_mkdir")
        chain.append((path, st))
    return chain


def _recheck(chain, dest, etag, limit, kind, parts, replace_invalid):
    """Repite, justo antes de publicar, las comprobaciones: identidad de cada carpeta de la cadena, etag actual y,
    salvo replace_invalid, que el archivo actual siga siendo valido para su clase."""
    _chain_unchanged(chain)
    raw = _current_bytes(dest, limit)
    if _etag_of(raw) != etag:
        _fail("io_conflict")
    if raw is not None and not replace_invalid and not _current_is_valid(kind, parts, raw):
        _fail("io_invalid_file")


def write_area_file(root, rel, text, etag, replace_invalid=False):
    """UNICA funcion que escribe en el area del producto. Valida `rel` (lista cerrada) y `text` (con el analizador de
    su clase) ANTES de tocar el disco; despues graba un temporal aleatorio (O_EXCL, 0600) en la misma carpeta,
    repite las comprobaciones (carpetas por identidad, etag del archivo actual) y lo publica: os.replace si el archivo
    existe, o un renombrado que no pisa (os.rename en Windows, os.link en POSIX) con ETAG_ABSENT. `etag` es el de
    read_area_file, o ETAG_ABSENT si el archivo no debe existir (solo entonces se crean las carpetas que falten, una a
    una). Devuelve el etag nuevo (SHA-256 de los bytes grabados: el texto tal cual en UTF-8; para tarjeta, estado,
    sprint, board, boardmap, planner y plannermap son LF, el PRD se graba tal cual). Si el archivo actual existe pero no es valido para su clase (tras
    normalizar CRLF a LF), no se reemplaza (io_invalid_file) salvo replace_invalid=True (parecido a
    ui_config.write_config, pero no igual). replace_invalid NO sirve para un archivo mayor que el tope de su clase
    (too_big, antes de comparar) y, para uno no UTF-8, solo si quien llama calcula el SHA-256 de los bytes crudos por su
    cuenta (read_area_file no devuelve etag en ese caso: lanza io_not_utf8). Un enlace, junction, carpeta con el nombre del archivo o mas de un enlace duro no se
    escribe; cualquier fallo, tambien Ctrl+C, cierra el descriptor propio y borra solo el temporal propio. Nunca borra
    otra cosa. Para un registro que debe crearse una sola vez, ETAG_ABSENT: si existe, io_conflict (o io_replace si
    aparece justo antes de publicar). Dependencia de enlaces duros (solo POSIX, sin verificar): la creacion publica con
    os.link y borra despues el temporal; si ese borrado falla el destino ya existe con st_nlink 2, y se lanza io_replace
    (no un exito) porque quien lo lea despues lo rechazaria por io_hardlink; el archivo publicado no se borra."""
    kind, parts = area_rel_kind(rel)
    if type(replace_invalid) is not bool:
        _fail("bad_value")
    _validate_area_text(kind, parts, text)
    if type(etag) is not str or (etag != ETAG_ABSENT and SHA_RE.fullmatch(etag) is None):
        _fail("io_conflict")
    data = text.encode("utf-8")
    subs = AREA_FOLDERS + parts[:-1]
    chain, complete = _walk_folders(root, subs)
    if not complete:
        if etag != ETAG_ABSENT:
            _fail("io_conflict")
        chain = _ensure_folders(chain, subs)
    limit = AREA_LIMITS[kind]
    dest = os.path.join(chain[-1][0], parts[-1])
    raw = _current_bytes(dest, limit)
    if _etag_of(raw) != etag:
        _fail("io_conflict")
    if raw is not None and not replace_invalid and not _current_is_valid(kind, parts, raw):
        _fail("io_invalid_file")
    tmp = _temporary_name(chain[-1][0], parts[-1])
    owned = True
    fd = None
    try:
        fd = _open_temporary(tmp)
        if fd is None:
            owned = False
            _fail("io_tmp_create")
        handle, fd = fd, None   # _fill_temporary es dueno del descriptor y lo cierra siempre, tambien ante Ctrl+C
        filled = _fill_temporary(handle, data)
        if not filled:
            _fail("io_write")
        _recheck(chain, dest, etag, limit, kind, parts, replace_invalid)
        if etag == ETAG_ABSENT:
            how = _publish_new(tmp, dest)
            if how is None:
                _fail("io_replace")
            if how == "linked" and not _unlink_temporary(tmp):
                _fail("io_replace")   # el destino quedaria con dos enlaces duros: no es un exito
        elif not _replace_file(tmp, dest):
            _fail("io_replace")
    except BaseException:
        if fd is not None:
            _close_fd(fd)
        if owned:
            _unlink_temporary(tmp)
        raise
    return hashlib.sha256(data).hexdigest()
