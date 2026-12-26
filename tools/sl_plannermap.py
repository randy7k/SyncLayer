"""Codec de tareas de Planner, mapa tarjeta-tarea y plan de sincronizacion (tarjeta c32, FR-16; plan de Planner, T1).

Solo biblioteca estandar, `sl_boardmap` y `sl_product`. Sin E/S, sin red, sin procesos, sin entorno: recibe y devuelve datos
en memoria. Los archivos versionados (`docs/product/planner.json` y `docs/product/planner-map.json`) los leeran y escribiran
otras tarjetas: este modulo solo define su formato, lo valida y lo serializa.

Formatos (esquema 1, ASCII, LF, sin BOM, sin claves repetidas ni desconocidas):
  planner.json:     {"schema": 1, "plan": "<id>", "bucket": "<id>"}
  planner-map.json: {"schema": 1, "cards": {"c01": "<id de la tarea>", ...}}
Un id de Planner son EXACTAMENTE 28 caracteres de [A-Za-z0-9_-] (supuesto 4 del plan: el alfabeto exacto no esta documentado y
la prueba real lo confirma o lo corrige; hasta entonces es la lista cerrada). Cualquier otra forma (una credencial, un token,
una URL, texto de Planner) se rechaza, asi que ninguna cadena con aspecto de secreto entra a un archivo.

Codec de la tarea: titulo `[cNN] <titulo de la fila>` recortado a TITLE_MAX unidades UTF-16 con el marcador visible `...`;
descripcion = el bloque de `sl_boardmap.render_card` (primera linea `synclayer-card: cNN`, luego estado, puntos, tokens,
release y notas); `percentComplete` por estado. Solo salen campos de la vista previa (FR-01 y FR-02): nunca cuerpo,
criterios, ID, rama, requisito ni dependencias; `orderHint`, `priority`, fechas y asignados no existen aqui.

DECISION sobre `plan_sync` (plan 3.1, decision de T1): este modulo trae su PROPIA copia de la logica de plan (en lugar de
anadir un parametro `id_ok` a `sl_boardmap.plan_sync`), porque la forma de la carga es otra (titulo, descripcion,
percentComplete) y porque asi `sl_boardmap` y todo Trello quedan byte a byte intactos. Reutiliza de `sl_boardmap` solo
funciones publicas (`render_card`, `parse_card`, `u16len`, `BOARD_FIELDS`).

Politica del plan: falla cerrado. Un problema BLOQUEANTE (tarea del mapa ausente, dos claves con el mismo id, tarea con forma
fuera de la lista blanca, mapa lleno) vacia las acciones. Una clave del mapa que ya no esta en el repositorio es solo un aviso
(nunca se borra). Una tarea del mapa que falta en Planner NUNCA se recrea en silencio. Idempotencia: sin diferencias no hay
acciones y `describe` dice exactamente `sin cambios`.
"""

import json

import sl_boardmap
import sl_product

SCHEMA = 1
MAP_MAX_CHARS = 65536
PLANNER_MAX_CHARS = 1024
MAX_ENTRIES = 1000
PLANNER_ID_LEN = 28
TITLE_MAX = 255
DESCRIPTION_MAX = sl_boardmap.DESC_MAX
TITLE_CUT_MARK = "..."
PLANNER_ID_CHARS = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-"
MAP_KEYS = ("cards", "schema")
PLANNER_KEYS = ("bucket", "plan", "schema")
TASK_FIELDS = ("title", "description", "percentComplete")
PERCENT_OF_STATUS = {"Backlog": 0, "To Do": 0, "In Progress": 50, "Done": 100, "Cancelled": 100}
ERROR_REASONS = ("not_text", "too_big", "not_ascii", "crlf", "bad_json", "duplicate_key", "not_object", "bad_schema",
                 "bad_card_key", "bad_planner_id", "too_many", "bad_input", "desc_too_big", "bad_task_text",
                 "planner_not_text", "planner_too_big", "planner_not_ascii", "planner_crlf", "planner_bad_json",
                 "planner_duplicate_key", "planner_not_object", "planner_bad_schema", "planner_bad_plan",
                 "planner_bad_bucket")
PROBLEM_REASONS = ("missing_task", "duplicate_id", "bad_task", "map_full")
WARNING_REASONS = ("orphan",)
MATCH_REASONS = ("key_mismatch", "ambiguous_match", "id_taken", "bad_task_text")
MATCH_WARNINGS = ("duplicate_marker",)

_MESSAGES = {
    "not_text": "el mapa de Planner no es texto",
    "too_big": "el mapa de Planner es demasiado grande",
    "not_ascii": "el mapa de Planner tiene caracteres que no son ASCII",
    "crlf": "el mapa de Planner tiene retornos de carro",
    "bad_json": "el mapa de Planner no es JSON valido",
    "duplicate_key": "el mapa de Planner repite una clave",
    "not_object": "el mapa de Planner no es un objeto",
    "bad_schema": "el mapa de Planner no tiene la forma esperada",
    "bad_card_key": "el mapa de Planner tiene una clave de tarjeta no valida",
    "bad_planner_id": "el mapa de Planner tiene un identificador de tarea no valido",
    "too_many": "el mapa de Planner tiene demasiadas tarjetas",
    "bad_input": "los datos de la sincronizacion con Planner no tienen la forma esperada",
    "desc_too_big": "la descripcion de la tarea supera el maximo",
    "bad_task_text": "el texto de la tarea de Planner no tiene la forma esperada",
    "planner_not_text": "planner.json no es texto",
    "planner_too_big": "planner.json es demasiado grande",
    "planner_not_ascii": "planner.json tiene caracteres que no son ASCII",
    "planner_crlf": "planner.json tiene retornos de carro",
    "planner_bad_json": "planner.json no es JSON valido",
    "planner_duplicate_key": "planner.json repite una clave",
    "planner_not_object": "planner.json no es un objeto",
    "planner_bad_schema": "planner.json no tiene la forma esperada",
    "planner_bad_plan": "planner.json tiene un identificador de plan no valido",
    "planner_bad_bucket": "planner.json tiene un identificador de bucket no valido",
}
_MAP_NAMES = {"not_text": "not_text", "too_big": "too_big", "not_ascii": "not_ascii", "crlf": "crlf",
              "bad_json": "bad_json", "duplicate_key": "duplicate_key"}
_PLANNER_NAMES = dict((name, "planner_" + name) for name in _MAP_NAMES)

_PROBLEM_LINES = {
    "missing_task": "Bloqueado: la tarjeta %s esta en el mapa pero su tarea no esta en Planner (no se recrea)",
    "duplicate_id": "Bloqueado: la tarjeta %s comparte identificador de tarea con otra del mapa",
    "bad_task": "Bloqueado: la tarea de Planner de %s no tiene la forma esperada",
    "map_full": "Bloqueado: el mapa superaria el maximo de tarjetas (desde la tarjeta %s no caben)",
}
_WARNING_LINES = {
    "orphan": "Aviso: la tarjeta %s esta en el mapa pero ya no en el repositorio (no se borra)",
}


class MapError(ValueError):
    """Error del mapa, del codec o del plan; `reason` sale de ERROR_REASONS y el mensaje es fijo, sin datos."""

    def __init__(self, reason):
        self.reason = reason
        ValueError.__init__(self, _MESSAGES[reason])


class _BadJson(Exception):
    pass


class _DuplicateKey(Exception):
    pass


def _no_constant(_name):
    raise _BadJson()


def _no_duplicates(pairs):
    out = {}
    for name, value in pairs:
        if name in out:
            raise _DuplicateKey()
        out[name] = value
    return out


def _parse_json(text, limit, names):
    """Texto -> objeto JSON o MapError con el motivo de `names`. Los errores se lanzan fuera de todo `except`: __context__
    queda vacio (sin texto del analizador JSON)."""
    if type(text) is not str:
        raise MapError(names["not_text"])
    if len(text) > limit:
        raise MapError(names["too_big"])
    if not text.isascii():
        raise MapError(names["not_ascii"])
    if "\r" in text:
        raise MapError(names["crlf"])
    failure = None
    data = None
    try:
        data = json.loads(text, object_pairs_hook=_no_duplicates, parse_constant=_no_constant)
    except _DuplicateKey:
        failure = "duplicate_key"
    except (_BadJson, ValueError, RecursionError):
        failure = "bad_json"
    if failure is not None:
        raise MapError(names[failure])
    return data


def valid_planner_id(value):
    """Exactamente 28 caracteres de [A-Za-z0-9_-] (tipo str exacto). Nada mas entra a un archivo."""
    if type(value) is not str or len(value) != PLANNER_ID_LEN:
        return False
    for char in value:
        if char not in PLANNER_ID_CHARS:
            return False
    return True


def _number(key):
    return int(key[1:])


# --- planner-map.json: clave de tarjeta -> id de tarea ---

def validate_map(data):
    """Dict -> lanza MapError si no es {"schema": 1, "cards": {clave valida: id valido}} exacto. Devuelve data."""
    if type(data) is not dict:
        raise MapError("not_object")
    for name in data:
        if type(name) is not str or name not in MAP_KEYS:
            raise MapError("bad_schema")
    if len(data) != len(MAP_KEYS):
        raise MapError("bad_schema")
    schema = data["schema"]
    if type(schema) is not int or schema != SCHEMA:
        raise MapError("bad_schema")
    cards = data["cards"]
    if type(cards) is not dict:
        raise MapError("bad_schema")
    if len(cards) > MAX_ENTRIES:
        raise MapError("too_many")
    for key, value in cards.items():
        if not sl_product.valid_key(key):
            raise MapError("bad_card_key")
        if not valid_planner_id(value):
            raise MapError("bad_planner_id")
    return data


def empty_map():
    return {"schema": SCHEMA, "cards": {}}


def parse_map(text):
    """Texto de planner-map.json -> dict validado. Tope de 64 KiB, ASCII (rechaza tambien el BOM), sin CR, sin claves
    repetidas, sin NaN ni Infinity, sin claves desconocidas."""
    return validate_map(_parse_json(text, MAP_MAX_CHARS, _MAP_NAMES))


def serialize_map(data):
    """Dict valido -> texto canonico: ASCII, LF, tarjetas por numero de clave, una entrada por linea y un salto final.
    Valida antes: nunca escribe algo que parse_map rechazaria."""
    validate_map(data)
    cards = data["cards"]
    keys = sorted(cards, key=_number)
    lines = ["{"]
    if keys:
        lines.append(' "cards": {')
        for index, key in enumerate(keys):
            lines.append('  "%s": "%s"%s' % (key, cards[key], "," if index < len(keys) - 1 else ""))
        lines.append(" },")
    else:
        lines.append(' "cards": {},')
    lines.append(' "schema": %d' % SCHEMA)
    lines.append("}")
    return "\n".join(lines) + "\n"


# --- planner.json: el plan y el bucket de destino ---

def validate_planner(data):
    """Dict -> lanza MapError si no es {"schema": 1, "plan": id, "bucket": id} exacto. Devuelve data."""
    if type(data) is not dict:
        raise MapError("planner_not_object")
    for name in data:
        if type(name) is not str or name not in PLANNER_KEYS:
            raise MapError("planner_bad_schema")
    if len(data) != len(PLANNER_KEYS):
        raise MapError("planner_bad_schema")
    schema = data["schema"]
    if type(schema) is not int or schema != SCHEMA:
        raise MapError("planner_bad_schema")
    if not valid_planner_id(data["plan"]):
        raise MapError("planner_bad_plan")
    if not valid_planner_id(data["bucket"]):
        raise MapError("planner_bad_bucket")
    return data


def parse_planner(text):
    """Texto de planner.json -> dict validado. Tope de 1 KiB, ASCII (rechaza tambien el BOM), sin CR, sin claves repetidas,
    sin NaN ni Infinity, sin claves desconocidas."""
    return validate_planner(_parse_json(text, PLANNER_MAX_CHARS, _PLANNER_NAMES))


def serialize_planner(data):
    """Dict valido -> texto canonico: ASCII, LF, claves ordenadas, una por linea y un salto final. Valida antes."""
    validate_planner(data)
    return '{\n "bucket": "%s",\n "plan": "%s",\n "schema": %d\n}\n' % (data["bucket"], data["plan"], SCHEMA)


# --- codec de la tarea ---

def _fit_title(full):
    """Recorta a TITLE_MAX unidades UTF-16 con el marcador visible; None si hay un sustituto suelto."""
    size = sl_boardmap.u16len(full)
    if size is None:
        return None
    if size <= TITLE_MAX:
        return full
    room = TITLE_MAX - len(TITLE_CUT_MARK)
    used = 0
    count = 0
    for char in full:
        width = 2 if ord(char) > 0xFFFF else 1
        if used + width > room:
            break
        used += width
        count += 1
    return full[:count] + TITLE_CUT_MARK


def render_task(row):
    """Fila de sl_board.preview_rows -> {"title", "description", "percentComplete"}. Valida la fila (bad_input) y el tope
    DESCRIPTION_MAX (desc_too_big). El titulo es `[cNN] <titulo>` y se recorta a TITLE_MAX; la descripcion es el bloque de
    render_card. Nunca escribe ruta, ID, rama, cuerpo, criterios ni requisito: solo los campos de la fila."""
    failure = None
    card = None
    try:
        card = sl_boardmap.render_card(row)
    except sl_boardmap.MapError as exc:
        failure = exc.reason
    if failure is not None:
        raise MapError("desc_too_big" if failure == "desc_too_big" else "bad_input")
    title = _fit_title("[" + row["key"] + "] " + row["title"])
    if title is None:
        raise MapError("bad_input")
    return {"title": title, "description": card["desc"], "percentComplete": PERCENT_OF_STATUS[row["status"]]}


def parse_title(title):
    """Inversa estricta del prefijo: `[cNN] resto` -> (clave, resto); cualquier otra forma (sin corchete, clave no valida,
    sin espacio tras el corchete): None (tarea ajena). Un titulo que no es str: MapError("bad_input")."""
    if type(title) is not str:
        raise MapError("bad_input")
    if not title.startswith("["):
        return None
    end = title.find("] ")
    if end < 0:
        return None
    key = title[1:end]
    if not sl_product.valid_key(key):
        return None
    return key, title[end + 2:]


def parse_description(description):
    """Inversa estricta de la descripcion. Sin el marcador al principio: None (tarea ajena). Con marcador y cualquier
    desviacion: MapError("bad_task_text"). Devuelve (clave, campos) con status, points, tokens y release."""
    if type(description) is not str:
        raise MapError("bad_input")
    parsed = None
    failure = False
    try:
        parsed = sl_boardmap.parse_card("", description)
    except sl_boardmap.MapError:
        failure = True
    if failure:
        raise MapError("bad_task_text")
    if parsed is None:
        return None
    key, fields = parsed
    return key, dict((name, fields[name]) for name in sl_boardmap.BOARD_FIELDS if name != "title")


# --- vista de las tareas y emparejado por prefijo y por mapa ---

def _task_ok(task):
    return (type(task) is dict and set(task) == set(("id", "title", "percentComplete", "description"))
            and valid_planner_id(task["id"]) and type(task["title"]) is str
            and type(task["percentComplete"]) is int and 0 <= task["percentComplete"] <= 100
            and (task["description"] is None or type(task["description"]) is str))


def _tasks_ok(tasks):
    if type(tasks) is not list:
        return False
    seen = set()
    for task in tasks:
        if not _task_ok(task) or task["id"] in seen:
            return False
        seen.add(task["id"])
    return True


def _marker_state(description):
    """('none', None) sin descripcion o ajena; ('ok', clave) valida; ('bad', None) con marcador e invalida."""
    if description is None:
        return "none", None
    parsed = None
    failure = False
    try:
        parsed = parse_description(description)
    except MapError:
        failure = True
    if failure:
        return "bad", None
    if parsed is None:
        return "none", None
    return "ok", parsed[0]


def planner_view(mapping, tasks, keys=None):
    """mapping: dict validado (parse_map). tasks: lista de {"id", "title", "percentComplete", "description"} con tipos
    exactos (description es str o None si aun no se leyo; la da el cliente tras validar la respuesta). keys: None o
    conjunto/lista de claves cNN con fila: con keys, una candidata (id fuera del mapa) cuya clave no esta en keys se
    ignora por completo; otra forma de keys: MapError("bad_input").
    Devuelve {"board": {id: {title, percentComplete, description}}, "matches": {clave: id}, "problems": [(motivo de
    MATCH_REASONS, clave)], "warnings": [(motivo de MATCH_WARNINGS, clave)]}, ordenados por numero de clave y motivo.
    Pura: no modifica sus argumentos; MapError("bad_input") ante una forma inesperada.
    Reglas (el prefijo `[cNN] ` del titulo y la primera linea de la descripcion son los marcadores):
    - Id en el mapa con la clave J: el prefijo del titulo y el marcador de la descripcion, si los hay, deben ser J; otra
      clave K con entrada en el mapa: key_mismatch (K); sin entrada: id_taken (K); descripcion con marcador invalido:
      bad_task_text (J). Una tarea mapeada SIN prefijo sigue siendo suya (alguien lo borro): entra a board y la
      actualizacion lo restaura.
    - Id fuera del mapa con prefijo de una clave K que SI esta en el mapa: AVISO duplicate_marker (K), no bloquea y no
      entra a board ni a matches. Con prefijo de una K sin entrada: candidata; una candidata valida da matches[K] = id;
      dos o mas, ambiguous_match (K); descripcion invalida, bad_task_text (K); descripcion con marcador de otra clave,
      key_mismatch (K). Una candidata con descripcion NO vacia y sin marcador es ajena: se ignora (no se empareja ni se
      actualiza; description None = sin leer cuenta como candidata para que el cliente lea sus detalles). Sin prefijo
      legible: ajena, se ignora."""
    if type(mapping) is not dict:
        raise MapError("bad_input")
    failure = False
    try:
        validate_map(mapping)
    except MapError:
        failure = True
    if failure or not _tasks_ok(tasks):
        raise MapError("bad_input")
    wanted = None
    if keys is not None:
        if type(keys) not in (set, frozenset, list):
            raise MapError("bad_input")
        for item in keys:
            if not sl_product.valid_key(item):
                raise MapError("bad_input")
        wanted = frozenset(keys)
    mapped = mapping["cards"]
    owner = dict((tid, key) for key, tid in mapped.items())
    shared = set(tid for tid in owner if list(mapped.values()).count(tid) > 1)
    board = {}
    problems = set()
    warnings = set()
    candidates = {}
    for task in tasks:
        tid = task["id"]
        parsed = parse_title(task["title"])
        title_key = None if parsed is None else parsed[0]
        state, desc_key = _marker_state(task["description"])
        fields = {"title": task["title"], "percentComplete": task["percentComplete"],
                  "description": task["description"]}
        if tid in shared:
            # id repetido en el mapa: plan_sync da duplicate_id; aqui no hay dueno unico y no se inventa key_mismatch
            board[tid] = fields
            continue
        if tid in owner:
            mine = owner[tid]
            if state == "bad":
                problems.add(("bad_task_text", mine))
                continue
            clean = True
            for other in (title_key, desc_key):
                if other is not None and other != mine:
                    problems.add(("key_mismatch" if other in mapped else "id_taken", other))
                    clean = False
            if clean:
                board[tid] = fields
            continue
        if title_key is None:
            continue
        if title_key in mapped:
            warnings.add(("duplicate_marker", title_key))
            continue
        if wanted is not None and title_key not in wanted:
            continue
        if state == "none" and task["description"]:
            # descripcion NO vacia sin marcador: tarea ajena con un titulo parecido; no se empareja (ni se pisa su
            # descripcion). Si ninguna otra la reclama, la clave se creara aparte y habra dos tareas con ese prefijo.
            continue
        if state == "bad":
            problems.add(("bad_task_text", title_key))
        elif desc_key is not None and desc_key != title_key:
            problems.add(("key_mismatch", title_key))
        else:
            candidates.setdefault(title_key, []).append((tid, fields))
    matches = {}
    for key, found in candidates.items():
        if len(found) == 1:
            matches[key] = found[0][0]
            board[found[0][0]] = found[0][1]
        else:
            problems.add(("ambiguous_match", key))
    return {"board": board, "matches": matches,
            "problems": sorted(problems, key=lambda item: (_number(item[1]), item[0])),
            "warnings": sorted(warnings, key=lambda item: (_number(item[1]), item[0]))}


# --- plan de sincronizacion ---

def _board_task_ok(task):
    return (type(task) is dict and set(task) == set(TASK_FIELDS) and type(task["title"]) is str
            and type(task["percentComplete"]) is int and 0 <= task["percentComplete"] <= 100
            and (task["description"] is None or type(task["description"]) is str))


def plan_sync(rows, mapping, board):
    """rows: salida de sl_board.preview_rows. mapping: dict validado (parse_map). board: {id de tarea: dict con title,
    description y percentComplete} (lo que Planner ya tiene; description None = aun sin leer, se actualiza). Devuelve
    {"actions", "problems", "warnings", "unchanged", "blocked"}:
    - actions, por numero de clave: {"op": "create", "key", "fields": render_task(fila)} si la clave no esta en el mapa y
      {"op": "update", "key", "id", "fields": solo los campos de TASK_FIELDS que difieren} si la tarea existe y cambio;
      nada si no cambio. Con un problema bloqueante, actions va VACIA.
    - problems: [(motivo de PROBLEM_REASONS, clave)], bloqueantes. warnings: [(motivo de WARNING_REASONS, clave)].
    - unchanged: no hay acciones ni problemas. blocked: hay algun problema.
    Lanza MapError ("bad_input", "desc_too_big") si los datos no tienen la forma esperada. Pura."""
    if type(rows) is not list or type(board) is not dict:
        raise MapError("bad_input")
    failure = False
    try:
        validate_map(mapping)
    except MapError:
        failure = True
    if failure:
        raise MapError("bad_input")
    cards = mapping["cards"]
    desired = {}
    for row in rows:
        want = render_task(row)
        if row["key"] in desired:
            raise MapError("bad_input")
        desired[row["key"]] = want
    for tid in board:
        if not valid_planner_id(tid):
            raise MapError("bad_input")
    ordered = sorted(desired, key=_number)
    owners = {}
    for key in sorted(cards, key=_number):
        owners.setdefault(cards[key], []).append(key)
    problems = []
    warnings = []
    actions = []
    for key in sorted(cards, key=_number):
        if key not in desired:
            warnings.append(("orphan", key))
        if len(owners[cards[key]]) > 1:
            problems.append(("duplicate_id", key))
    flagged = set(key for _reason, key in problems)
    for key in ordered:
        want = desired[key]
        if key not in cards:
            actions.append({"op": "create", "key": key, "fields": dict(want)})
            continue
        if key in flagged:
            continue
        tid = cards[key]
        if tid not in board:
            problems.append(("missing_task", key))
            continue
        task = board[tid]
        if not _board_task_ok(task):
            problems.append(("bad_task", key))
            continue
        changed = dict((name, want[name]) for name in TASK_FIELDS if want[name] != task[name])
        if changed:
            actions.append({"op": "update", "key": key, "id": tid, "fields": changed})
    creates = [action["key"] for action in actions if action["op"] == "create"]
    room = MAX_ENTRIES - len(cards)
    if len(creates) > room:
        problems.append(("map_full", creates[max(room, 0)]))
    problems.sort(key=lambda item: (_number(item[1]), item[0]))
    blocked = len(problems) > 0
    if blocked:
        actions = []
    return {"actions": actions, "problems": problems, "warnings": warnings,
            "unchanged": not actions and not blocked, "blocked": blocked}


def _pairs_ok(items, reasons):
    for item in items:
        if type(item) is not tuple or len(item) != 2:
            return False
        reason, key = item
        if type(reason) is not str or reason not in reasons or not sl_product.valid_key(key):
            return False
    return True


def _actions_ok(actions):
    for action in actions:
        if type(action) is not dict or type(action.get("fields")) is not dict:
            return False
        op = action.get("op")
        if type(op) is not str or op not in ("create", "update") or not sl_product.valid_key(action.get("key")):
            return False
    return True


def describe(result):
    """Resultado de plan_sync -> lineas fijas en espanol para la vista previa. Solo repite claves de tarjeta (forma
    cNN) y nombres de campos de TASK_FIELDS; nunca titulos, ids ni otros datos. Con cero acciones y cero problemas la
    primera linea es exactamente `sin cambios`. Falla cerrado ante un resultado mal formado (MapError bad_input)."""
    if (type(result) is not dict or type(result.get("actions")) is not list or type(result.get("problems")) is not list
            or type(result.get("warnings")) is not list):
        raise MapError("bad_input")
    if (not _pairs_ok(result["problems"], PROBLEM_REASONS) or not _pairs_ok(result["warnings"], WARNING_REASONS)
            or not _actions_ok(result["actions"])):
        raise MapError("bad_input")
    lines = []
    for reason, key in result["problems"]:
        lines.append(_PROBLEM_LINES[reason] % key)
    for reason, key in result["warnings"]:
        lines.append(_WARNING_LINES[reason] % key)
    if result["problems"]:
        lines.append("No se escribe nada hasta resolver los bloqueos")
        return lines
    if not result["actions"]:
        return ["sin cambios"] + lines
    creates = [a for a in result["actions"] if a["op"] == "create"]
    updates = [a for a in result["actions"] if a["op"] == "update"]
    head = ["Tareas a crear: %d" % len(creates), "Tareas a actualizar: %d" % len(updates)]
    body = []
    for action in result["actions"]:
        if action["op"] == "create":
            body.append("Crear: %s" % action["key"])
        else:
            names = [name for name in TASK_FIELDS if name in action["fields"]]
            body.append("Actualizar: %s (%s)" % (action["key"], ", ".join(names)))
    return head + body + lines
