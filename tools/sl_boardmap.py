"""Mapa tarjeta del repositorio -> tarjeta del tablero y plan de sincronizacion (tarjeta c03, FR-07 y FR-08).

Solo biblioteca estandar, `sl_product` y `sl_board`. Sin E/S, sin red, sin procesos, sin entorno: recibe y devuelve datos
en memoria. El mapa vive en un archivo versionado (`docs/product/board-map.json`; lo leera y escribira la tarjeta c05):
este modulo solo define su formato, lo valida y lo serializa.

Formato: {"schema": 1, "cards": {"c01": "<id de Trello>", ...}}. Un id de Trello son EXACTAMENTE 24 caracteres
hexadecimales en minuscula; cualquier otra forma (una credencial, un token, una URL) se rechaza, asi que ninguna cadena
con aspecto de secreto puede entrar al mapa. Ninguna otra clave esta permitida.

Politica del plan (`plan_sync`): falla cerrado. Un problema BLOQUEANTE (tarjeta del mapa ausente del tablero, dos claves
con el mismo id, tarjeta del tablero con forma fuera de la lista blanca) vacia las acciones: no se escribe nada. Una clave
del mapa que ya no esta en el repositorio (huerfana) es solo un aviso: se informa y nunca se borra. Una tarjeta del mapa
que falta en el tablero NUNCA se recrea en silencio (evita duplicados; la perdida del mapa tras un tiempo de espera es
asunto de la tarjeta c04, no de este modulo). Las cargas de las acciones llevan solo campos de la lista blanca FIELDS.
"""

import json

import sl_board
import sl_product

SCHEMA = 1
MAP_MAX_CHARS = 65536
MAX_ENTRIES = 1000
TRELLO_ID_LEN = 24
_HEX = "0123456789abcdef"
MAP_KEYS = ("cards", "schema")
BOARD_FIELDS = tuple(name for name in sl_board.FIELDS if name != "key")
ERROR_REASONS = ("not_text", "too_big", "not_ascii", "crlf", "bad_json", "duplicate_key", "not_object", "bad_schema",
                 "bad_card_key", "bad_trello_id", "too_many", "bad_input")
PROBLEM_REASONS = ("missing_board_card", "duplicate_id", "bad_board_card", "map_full")
WARNING_REASONS = ("orphan",)

_MESSAGES = {
    "not_text": "el mapa no es texto",
    "too_big": "el mapa es demasiado grande",
    "not_ascii": "el mapa tiene caracteres que no son ASCII",
    "crlf": "el mapa tiene retornos de carro",
    "bad_json": "el mapa no es JSON valido",
    "duplicate_key": "el mapa repite una clave",
    "not_object": "el mapa no es un objeto",
    "bad_schema": "el mapa no tiene la forma esperada",
    "bad_card_key": "el mapa tiene una clave de tarjeta no valida",
    "bad_trello_id": "el mapa tiene un identificador de tablero no valido",
    "too_many": "el mapa tiene demasiadas tarjetas",
    "bad_input": "los datos de la sincronizacion no tienen la forma esperada",
}

_PROBLEM_LINES = {
    "missing_board_card": "Bloqueado: la tarjeta %s esta en el mapa pero no en el tablero (no se recrea)",
    "duplicate_id": "Bloqueado: la tarjeta %s comparte identificador de tablero con otra del mapa",
    "bad_board_card": "Bloqueado: la tarjeta del tablero de %s no tiene la forma esperada",
    "map_full": "Bloqueado: el mapa superaria el maximo de tarjetas (desde la tarjeta %s no caben)",
}
_WARNING_LINES = {
    "orphan": "Aviso: la tarjeta %s esta en el mapa pero ya no en el repositorio (no se borra)",
}


class MapError(ValueError):
    """Error del mapa o del plan; `reason` sale de ERROR_REASONS y el mensaje es fijo, sin datos."""

    def __init__(self, reason):
        self.reason = reason
        ValueError.__init__(self, _MESSAGES[reason])


def _no_constant(_name):
    raise MapError("bad_json")


def _no_duplicates(pairs):
    out = {}
    for name, value in pairs:
        if name in out:
            raise MapError("duplicate_key")
        out[name] = value
    return out


def valid_trello_id(value):
    """Exactamente 24 hexadecimales en minuscula (tipo str exacto). Nada mas entra al mapa."""
    if type(value) is not str or len(value) != TRELLO_ID_LEN:
        return False
    for char in value:
        if char not in _HEX:
            return False
    return True


def _number(key):
    return int(key[1:])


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
        if not valid_trello_id(value):
            raise MapError("bad_trello_id")
    return data


def empty_map():
    return {"schema": SCHEMA, "cards": {}}


def parse_map(text):
    """Texto de board-map.json -> dict validado. Tope de 64 KiB, ASCII (rechaza tambien el BOM), sin CR, sin claves
    repetidas, sin NaN ni Infinity, sin claves desconocidas."""
    if type(text) is not str:
        raise MapError("not_text")
    if len(text) > MAP_MAX_CHARS:
        raise MapError("too_big")
    if not text.isascii():
        raise MapError("not_ascii")
    if "\r" in text:
        raise MapError("crlf")
    # los errores se lanzan fuera de todo `except`: __context__ queda vacio (sin texto del analizador JSON)
    failure = None
    data = None
    try:
        data = json.loads(text, object_pairs_hook=_no_duplicates, parse_constant=_no_constant)
    except MapError as exc:
        failure = exc.reason
    except (ValueError, RecursionError):
        failure = "bad_json"
    if failure is not None:
        raise MapError(failure)
    return validate_map(data)


def serialize_map(data):
    """Dict valido -> texto canonico: ASCII, LF, claves ordenadas (tarjetas por numero), una entrada por linea y un
    salto final. Valida antes: nunca escribe algo que parse_map rechazaria."""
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


# --- plan de sincronizacion ---

def _row_ok(row):
    if type(row) is not dict or set(row) != set(sl_board.FIELDS):
        return False
    return (sl_product.valid_key(row["key"]) and _board_values_ok(row))


def _opt_int(value, factor=1):
    return value is None or (type(value) is int and 0 <= value <= factor * sl_product.MEASURE_MAX)


def _release_ok(value):
    """Misma forma que sl_board._release: version SemVer (str exacto), estado de la lista cerrada y notas str solo con
    estado ok (None en los demas)."""
    if value is None:
        return True
    if type(value) is not dict or set(value) != set(sl_board.RELEASE_FIELDS):
        return False
    version = value["version"]
    notes = value["notes"]
    state = value["notes_state"]
    if type(version) is not str or sl_product.VERSION_RE.fullmatch(version) is None:
        return False
    if type(state) is not str or state not in sl_board.NOTES_STATES:
        return False
    if state == "ok":
        return type(notes) is str
    return notes is None


def _board_values_ok(card):
    """Los cinco campos de la lista blanca (sin la clave) con tipos exactos; `card` puede traer ademas la clave."""
    title = card["title"]
    status = card["status"]
    # tokens: suma de los cuatro campos de la medida (sl_board._tokens), cada uno hasta MEASURE_MAX
    return (type(title) is str and type(status) is str and status in sl_product.STATUS_OF_STATE.values()
            and _opt_int(card["points"]) and _opt_int(card["tokens"], 4) and _release_ok(card["release"]))


def _board_card_ok(card):
    """Tarjeta ya en el tablero: un dict con EXACTAMENTE los campos de la lista blanca (sin clave)."""
    return type(card) is dict and set(card) == set(BOARD_FIELDS) and _board_values_ok(card)


def _copy_value(value):
    return dict(value) if type(value) is dict else value


def plan_sync(rows, mapping, board):
    """rows: salida de sl_board.preview_rows. mapping: dict validado (parse_map). board: {id de Trello: dict con los
    campos title, status, points, tokens y release} (lo que el tablero ya tiene; lo lee otra tarjeta). Devuelve
    {"actions", "problems", "warnings", "unchanged", "blocked"}:
    - actions, por numero de clave: {"op": "create", "key", "fields": fila completa} si la clave no esta en el mapa y
      {"op": "update", "key", "id", "fields": solo los campos que difieren} si la tarjeta del tablero existe y cambio;
      nada si no cambio. Con un problema bloqueante, actions va VACIA.
    - problems: [(motivo de PROBLEM_REASONS, clave)], bloqueantes.
    - warnings: [(motivo de WARNING_REASONS, clave)], informativos (nunca se borra nada).
    - unchanged: no hay acciones ni problemas. blocked: hay algun problema.
    Lanza MapError("bad_input") si los datos no tienen la forma esperada. Pura: no modifica sus argumentos."""
    if type(rows) is not list or type(board) is not dict:
        raise MapError("bad_input")
    try:
        validate_map(mapping)
    except MapError:
        failure = True
    else:
        failure = False
    if failure:
        raise MapError("bad_input")
    cards = mapping["cards"]
    by_key = {}
    for row in rows:
        if not _row_ok(row) or row["key"] in by_key:
            raise MapError("bad_input")
        by_key[row["key"]] = row
    for tid in board:
        if not valid_trello_id(tid):
            raise MapError("bad_input")
    ordered = sorted(by_key, key=_number)
    owners = {}
    for key in sorted(cards, key=_number):
        owners.setdefault(cards[key], []).append(key)
    problems = []
    warnings = []
    actions = []
    for key in sorted(cards, key=_number):
        if key not in by_key:
            warnings.append(("orphan", key))
        if len(owners[cards[key]]) > 1:
            problems.append(("duplicate_id", key))
    flagged = set(key for _reason, key in problems)
    for key in ordered:
        row = by_key[key]
        if key not in cards:
            actions.append({"op": "create", "key": key,
                            "fields": dict((name, _copy_value(row[name])) for name in sl_board.FIELDS)})
            continue
        if key in flagged:
            continue
        tid = cards[key]
        if tid not in board:
            problems.append(("missing_board_card", key))
            continue
        card = board[tid]
        if not _board_card_ok(card):
            problems.append(("bad_board_card", key))
            continue
        changed = dict((name, _copy_value(row[name])) for name in BOARD_FIELDS if row[name] != card[name])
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
    cNN) y nombres de campos de la lista blanca; nunca titulos, ids ni otros datos. Falla cerrado ante un resultado
    mal formado (MapError bad_input)."""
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
    head = ["Tarjetas a crear: %d" % len(creates), "Tarjetas a actualizar: %d" % len(updates)]
    body = []
    for action in result["actions"]:
        if action["op"] == "create":
            body.append("Crear: %s" % action["key"])
        else:
            names = [name for name in BOARD_FIELDS if name in action["fields"]]
            body.append("Actualizar: %s (%s)" % (action["key"], ", ".join(names)))
    return head + body + lines
