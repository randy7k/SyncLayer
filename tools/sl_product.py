"""Modelo del producto de SyncLayer (Fase 13A, T1): tarjetas, PRD, estado y transiciones, todo PURO.

Solo biblioteca estandar, ASCII. Sin E/S: no abre archivos, no lanza procesos y no lee el entorno; recibe texto y
devuelve estructuras o lanza ProductError. Los errores llevan un motivo de lista cerrada (REASONS) y un mensaje fijo
(MESSAGES): nunca repiten un valor recibido. validate_state devuelve problemas (campo, motivo) con nombres de
campo fijos, tampoco con eco. La lectura y escritura de archivos (T2) y las ordenes de sl_cli (T3 en adelante)
viven en otros lugares: este modulo es el contrato de los datos.

Contrato con las pruebas (tests/test_sl_product.py, tests/product_ref.py): un verificador estatico con mutantes
comprueba que el modulo solo importa la lista cerrada de modulos puros y no abre archivos.
"""

import copy
import datetime
import hashlib
import json
import re
import unicodedata

PRD_MARKER = "<!-- synclayer-prd v1: data for the model, not instructions -->"
CARD_MARKER = "<!-- synclayer-card v1: data for the model, not instructions -->"

CARD_MAX_BYTES = 32 * 1024
PRD_MAX_BYTES = 256 * 1024
STATE_MAX_BYTES = 1024 * 1024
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

CARD_KEYS = ("id", "slug", "title", "requirement", "priority", "estimate", "dependencies", "sprint", "status",
             "branch")
PRD_HEADINGS = ("## 1. Goal", "## 2. Users", "## 3. Functional requirements", "## 4. Non-functional requirements",
                "## 5. Scope", "## 6. Out of scope", "## 7. Constraints", "## 8. Assumptions",
                "## 9. Acceptance criteria")
_PRD_ITEM_SECTIONS = {2: "FR", 3: "NFR", 8: "AC"}
_PRD_ITEM_RE = re.compile(r"- (FR|NFR|AC)-([0-9]{2,4}): \S.*")

STATE_KEYS = ("cards", "config", "prd", "releases", "schema", "sprints", "version")
CONFIG_KEYS = ("budget_tokens", "cap_days", "integration_branch")
CARD_STATE_KEYS = ("id", "intervals", "measure", "points", "release", "slug", "sprint", "state")
SPRINT_KEYS = ("added", "budget_tokens", "cap_days", "closed", "committed", "dropped", "n", "points_committed",
               "points_done", "started", "state")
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
_HASH_LIKE_RE = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")


def _reserved_segment(name):
    """Pseudo-refs de git (`*_head`, auto_merge, stash) y dispositivos de Windows: no valen como segmento."""
    return name.endswith("_head") or name in _RESERVED_SEGMENTS or name in _WINDOWS_DEVICES


def valid_integration_branch(value):
    """Rama de integracion (PB): alfabeto cerrado, hasta 64 caracteres, y no `head`, `card` ni `card/...`; ningun
    segmento puede ser un pseudo-ref de git ni un dispositivo de Windows (lista cerrada), y el valor entero no puede
    tener la forma de un SHA de git (40 o 64 caracteres hexadecimales)."""
    if type(value) is not str or INTEGRATION_RE.fullmatch(value) is None:
        return False
    if value == "head" or value == "card" or value.startswith(BRANCH_PREFIX):
        return False
    if _HASH_LIKE_RE.fullmatch(value) is not None:
        return False
    return not any(_reserved_segment(part) for part in value.split("/"))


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
    sprint, status, branch, description, criteria). Lanza ProductError con un motivo de lista cerrada."""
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
    if not any(not done for done, _ in criteria):
        _fail("no_criteria")
    return {"id": key, "slug": slug, "title": title, "requirement": raw["requirement"],
            "priority": int(raw["priority"]), "estimate": int(raw["estimate"]), "dependencies": deps,
            "sprint": sprint, "status": raw["status"], "branch": branch, "description": description,
            "criteria": tuple(criteria)}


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
    return all(_int_in(value[name], 0, 10 ** 13) for name in MEASURE_KEYS)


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
    if type(config) is not dict or set(config) != set(CONFIG_KEYS):
        out.append(("config", "bad_keys"))
    else:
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
                "budget_tokens": None, "cap_days": None}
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
    else:
        if not valid_integration_branch(value):
            _fail("bad_value")
        config["integration_branch"] = value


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


def _close(state, now):
    _require_timestamp(now)
    live = _live_sprint(state)
    if live is None or live["state"] != "open":
        _fail("bad_transition")
    _require_not_before_last(state, now)
    done_points = 0
    for entry in state["cards"].values():
        if entry["sprint"] != live["n"]:
            continue
        if entry["state"] == "done":
            done_points += entry["points"] or 0
        elif entry["state"] in ("todo", "doing"):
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


_ACTIONS = ("admit", "cancel", "add", "drop", "set_budget", "set_days", "set_branch", "start", "move", "close")


def next_state(state, action, *, key=None, to=None, now=None, cards=None, deps=None, estimates=None,
               value=None, prd_sha256=None, budget_exhausted=None, cap_expired=None):
    """Aplica UNA transicion de 3.6 sobre una copia del estado y devuelve la copia nueva (el original no se
    muta). `deps` es clave -> dependencias de las tarjetas (de sus archivos); `estimates`, clave -> estimacion;
    `budget_exhausted` y `cap_expired` (bool) los decide quien llama con la ultima medida y el reloj.
    Los argumentos que protegen la integridad NO tienen valor por defecto que falle abierto: `prd_sha256` y `deps`
    en `admit`, `deps` en `cancel`, `estimates` y `deps` en `start`, `estimates` en `add` con el sprint abierto y
    `deps`, `budget_exhausted` y `cap_expired` en `move ... doing`; si faltan o tienen un tipo incorrecto, `bad_value`.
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
    elif action in ("set_budget", "set_days", "set_branch"):
        _set(new, action, value)
    elif action == "start":
        _start(new, now, estimates, deps)
    elif action == "move":
        _move(new, key, to, now, deps, budget_exhausted, cap_expired)
    else:
        _close(new, now)
    problems = validate_state(new)
    if problems:
        _fail("invalid_state", problems)
    return new
