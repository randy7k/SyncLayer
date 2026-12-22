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
DESC_MAX = 16384
CARD_MARKER = "synclayer-card: "
_DIGITS = "0123456789"
_HEX = "0123456789abcdef"
MAP_KEYS = ("cards", "schema")
BOARD_FIELDS = tuple(name for name in sl_board.FIELDS if name != "key")
ERROR_REASONS = ("not_text", "too_big", "not_ascii", "crlf", "bad_json", "duplicate_key", "not_object", "bad_schema",
                 "bad_card_key", "bad_trello_id", "too_many", "bad_input", "desc_too_big", "bad_card_text")
PROBLEM_REASONS = ("missing_board_card", "duplicate_id", "bad_board_card", "map_full")
WARNING_REASONS = ("orphan",)
MATCH_REASONS = ("key_mismatch", "ambiguous_match", "id_taken", "bad_card_text")
MATCH_WARNINGS = ("archived", "duplicate_marker")
# docs/product/board.json (T1 de c05): {"schema": 1, "list": "<id de la lista de Trello>"}
BOARD_SCHEMA = 1
BOARD_MAX_CHARS = 1024
BOARD_KEYS = ("list", "schema")
BOARD_REASONS = ("board_not_text", "board_too_big", "board_not_ascii", "board_crlf", "board_bad_json",
                 "board_duplicate_key", "board_not_object", "board_bad_schema", "board_bad_list")
ERROR_REASONS = ERROR_REASONS + BOARD_REASONS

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
    "desc_too_big": "la descripcion de la tarjeta supera el maximo",
    "bad_card_text": "el texto de la tarjeta del tablero no tiene la forma esperada",
    "board_not_text": "board.json no es texto",
    "board_too_big": "board.json es demasiado grande",
    "board_not_ascii": "board.json tiene caracteres que no son ASCII",
    "board_crlf": "board.json tiene retornos de carro",
    "board_bad_json": "board.json no es JSON valido",
    "board_duplicate_key": "board.json repite una clave",
    "board_not_object": "board.json no es un objeto",
    "board_bad_schema": "board.json no tiene la forma esperada",
    "board_bad_list": "board.json tiene un identificador de lista no valido",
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


def _no_board_constant(_name):
    raise MapError("board_bad_json")


def _no_board_duplicates(pairs):
    out = {}
    for name, value in pairs:
        if name in out:
            raise MapError("board_duplicate_key")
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


# --- board.json: la lista de Trello donde se refleja el repositorio (T1 de c05) ---

def validate_board(data):
    """Dict -> lanza MapError si no es {"schema": 1, "list": id valido} exacto. Devuelve data. El id de la lista son
    24 hexadecimales en minuscula: ninguna credencial, token o URL cabe."""
    if type(data) is not dict:
        raise MapError("board_not_object")
    for name in data:
        if type(name) is not str or name not in BOARD_KEYS:
            raise MapError("board_bad_schema")
    if len(data) != len(BOARD_KEYS):
        raise MapError("board_bad_schema")
    schema = data["schema"]
    if type(schema) is not int or schema != BOARD_SCHEMA:
        raise MapError("board_bad_schema")
    if not valid_trello_id(data["list"]):
        raise MapError("board_bad_list")
    return data


def parse_board(text):
    """Texto de board.json -> dict validado. Tope de 1 KiB, ASCII (rechaza tambien el BOM), sin CR, sin claves repetidas,
    sin NaN ni Infinity, sin claves desconocidas."""
    if type(text) is not str:
        raise MapError("board_not_text")
    if len(text) > BOARD_MAX_CHARS:
        raise MapError("board_too_big")
    if not text.isascii():
        raise MapError("board_not_ascii")
    if "\r" in text:
        raise MapError("board_crlf")
    failure = None
    data = None
    try:
        data = json.loads(text, object_pairs_hook=_no_board_duplicates, parse_constant=_no_board_constant)
    except MapError as exc:
        failure = exc.reason
    except (ValueError, RecursionError):
        failure = "board_bad_json"
    if failure is not None:
        raise MapError(failure)
    return validate_board(data)


def serialize_board(data):
    """Dict valido -> texto canonico: ASCII, LF, claves ordenadas, una por linea y un salto final. Valida antes."""
    validate_board(data)
    return '{\n "list": "%s",\n "schema": %d\n}\n' % (data["list"], BOARD_SCHEMA)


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


# --- codec de la tarjeta del tablero (name y desc; ver el plan de c04, 3.2) ---

def u16len(text):
    """Largo en unidades UTF-16 (como cuenta Trello) o None si hay un sustituto suelto. Unica medida del modulo y de
    `sl_trello` (DESC_MAX y desc_chars)."""
    try:
        text.encode("utf-8")
        return len(text) + sum(1 for char in text if ord(char) > 0xFFFF)
    except UnicodeEncodeError:
        return None


_u16len = u16len  # alias de compatibilidad


def render_card(row):
    """Fila de sl_board.preview_rows -> {"name": titulo, "desc": bloque fijo}. Valida la fila (bad_input) y el tope
    DESC_MAX (desc_too_big). Nunca escribe ruta, ID, rama, cuerpo, criterios ni requisito: solo los campos de la fila."""
    if not _row_ok(row):
        raise MapError("bad_input")
    release = row["release"]
    notes = release["notes"] if release is not None and release["notes_state"] == "ok" else None
    if notes is not None and "\r" in notes:
        raise MapError("bad_input")
    lines = [CARD_MARKER + row["key"], "estado: " + row["status"],
             "puntos: " + ("sin puntos" if row["points"] is None else str(row["points"])),
             "tokens: " + ("sin medir" if row["tokens"] is None else str(row["tokens"])),
             "release: " + ("sin release" if release is None else release["version"])]
    if release is not None:
        lines.append("notas: " + release["notes_state"])
        if notes is not None:
            lines.append("---")
            lines.append(notes)
    desc = "\n".join(lines)
    size = u16len(desc)
    if size is None or u16len(row["title"]) is None:
        raise MapError("bad_input")
    if size > DESC_MAX:
        raise MapError("desc_too_big")
    return {"name": row["title"], "desc": desc}


def _value(line, label):
    """Texto tras 'label: ' o None. El valor no puede ser vacio."""
    prefix = label + ": "
    if type(line) is not str or not line.startswith(prefix) or len(line) == len(prefix):
        return None
    return line[len(prefix):]


def _number_value(text, placeholder, factor):
    """'sin ...' -> (True, None); entero decimal canonico (sin signo ni ceros a la izquierda) -> (True, n)."""
    if text == placeholder:
        return True, None
    if text is None or text == "" or (len(text) > 1 and text[0] == "0"):
        return False, None
    for char in text:
        if char not in _DIGITS:
            return False, None
    if len(text) > len(str(factor * sl_product.MEASURE_MAX)):
        return False, None
    number = int(text)
    if number > factor * sl_product.MEASURE_MAX:
        return False, None
    return True, number


def _parse_lines(lines):
    """Devuelve (clave, campos) o None si algo no encaja (el llamador lanza bad_card_text)."""
    if len(lines) < 5:
        return None
    key = _value(lines[0], "synclayer-card")
    status = _value(lines[1], "estado")
    points_ok, points = _number_value(_value(lines[2], "puntos"), "sin puntos", 1)
    tokens_ok, tokens = _number_value(_value(lines[3], "tokens"), "sin medir", 4)
    version = _value(lines[4], "release")
    if (key is None or not sl_product.valid_key(key) or status is None or status not in sl_product.STATUS_OF_STATE.values()
            or not points_ok or not tokens_ok or version is None):
        return None
    release = None
    if version == "sin release":
        if len(lines) != 5:
            return None
    else:
        if sl_product.VERSION_RE.fullmatch(version) is None or len(lines) < 6:
            return None
        state = _value(lines[5], "notas")
        if state is None or state not in sl_board.NOTES_STATES:
            return None
        notes = None
        if state == "ok":
            if len(lines) < 8 or lines[6] != "---":
                return None
            notes = "\n".join(lines[7:])
        elif len(lines) != 6:
            return None
        release = {"version": version, "notes": notes, "notes_state": state}
    return key, {"title": None, "status": status, "points": points, "tokens": tokens, "release": release}


def parse_card(name, desc):
    """Inversa estricta de render_card. Sin el marcador al principio de desc: None (tarjeta ajena). Con marcador y cualquier
    desviacion: MapError("bad_card_text"). Devuelve (clave, campos) con exactamente BOARD_FIELDS; el titulo sale de name."""
    if type(name) is not str or type(desc) is not str:
        raise MapError("bad_input")
    if not desc.startswith(CARD_MARKER):
        return None
    parsed = None
    size = u16len(desc)
    if size is not None and size <= DESC_MAX and "\r" not in desc:
        parsed = _parse_lines(desc.split("\n"))
    if parsed is None:
        raise MapError("bad_card_text")
    key, fields = parsed
    fields["title"] = name
    return key, dict((field, fields[field]) for field in BOARD_FIELDS)


# --- vista del tablero y emparejado por marcador (ver el plan de c04, 3.3) ---

def _marker_key(desc):
    """Clave de la primera linea de un desc con marcador, aunque el resto sea invalido; None si no es legible."""
    key = _value(desc.split("\n", 1)[0], "synclayer-card")
    return key if key is not None and sl_product.valid_key(key) else None


def _cards_ok(cards):
    """Lista de {"id","name","desc","closed"} con tipos exactos e ids validos y no repetidos (de TODAS, tambien ajenas)."""
    if type(cards) is not list:
        return False
    seen = set()
    for card in cards:
        if type(card) is not dict or set(card) != set(("id", "name", "desc", "closed")):
            return False
        if (not valid_trello_id(card["id"]) or type(card["name"]) is not str or type(card["desc"]) is not str
                or type(card["closed"]) is not bool or card["id"] in seen):
            return False
        seen.add(card["id"])
    return True


def _parse_for_view(card):
    """(estado, clave, campos): 'foreign' sin marcador, 'bad' con marcador invalido (clave legible o None), 'ok'."""
    parsed = None
    failure = False
    try:
        parsed = parse_card(card["name"], card["desc"])
    except MapError:
        failure = True
    if failure:
        return "bad", _marker_key(card["desc"]), None
    if parsed is None:
        return "foreign", None, None
    return "ok", parsed[0], parsed[1]


def board_view(mapping, cards, keys=None):
    """mapping: dict validado (parse_map). cards: lista de {"id", "name", "desc", "closed"} con tipos exactos (los da
    sl_trello tras validar la respuesta). keys: None o conjunto/lista de claves cNN que tienen fila (sl_board.preview_rows);
    con keys, una candidata (sin entrada en el mapa) cuya clave no esta en keys se ignora por completo (ni match, ni
    ambiguous_match, ni bad_card_text, ni id_taken); otra forma de keys: MapError("bad_input"). Una candidata valida
    unica entra tambien a board (para que plan_sync no de missing_board_card con el id emparejado).
    Una clave mapeada cuya tarjeta existe sin marcador no aparece aqui: solo sale como missing_board_card en plan_sync
    (su texto dice 'falta' aunque la tarjeta exista sin marcador).
    Devuelve {"board": {id: dict con BOARD_FIELDS}, "matches": {clave: id},
    "problems": [(motivo de MATCH_REASONS, clave)], "warnings": [(motivo de MATCH_WARNINGS, clave)]}, ambas listas por
    numero de clave y luego motivo (warnings siempre presente). Pura: no modifica
    sus argumentos; MapError("bad_input") ante forma inesperada (tambien un id invalido o repetido en una tarjeta ajena).
    Reglas (el marcador es la primera linea de desc, ver parse_card):
    - Sin marcador: se ignora (solo se exige que su forma e id sean validos).
    - Id en el mapa con la clave J: el marcador debe ser J. Con otra clave K que tiene entrada en el mapa:
      key_mismatch (clave K); con una K sin entrada: id_taken (clave K). Texto invalido: bad_card_text (clave J).
      Si todo cuadra y closed es verdadero: AVISO archived (clave J; E4 = a de c05: no bloquea, no entra a board; el
      llamador quita la fila de esa clave antes de plan_sync, que la ve como huerfana y no la crea ni la actualiza);
      si no, entra a board (sin clave).
    - LIMITE: la proteccion dura mientras la entrada siga en el mapa. Si el usuario la quita a mano, la tarjeta
      cerrada ya no es candidata (ver abajo) y la clave se RECREA con un POST.
    - Id fuera del mapa, tarjeta ABIERTA con marcador (legible, texto valido o no) de una clave K que SI tiene entrada
      en el mapa con otro id: AVISO duplicate_marker (clave K): no bloquea, no entra a board, ni a matches, ni a
      problems, y no depende de keys (una clave huerfana tambien avisa). Una archivada no avisa.
    - Id fuera del mapa, tarjeta ABIERTA con marcador de una clave K sin entrada en el mapa: candidata de K. Una
      candidata valida da matches[K] = id; dos o mas, ambiguous_match (clave K) y ningun match; una con texto invalido
      pero clave legible, bad_card_text (clave K) y no cuenta como candidata. Un marcador cuya clave no se lee se
      ignora (tarjeta ajena o vieja).
    - Una tarjeta CERRADA con id fuera del mapa se ignora siempre: no es candidata ni match (no se reutiliza una
      archivada; si el POST perdido acabo archivado, c04 creara otra y la vieja queda ajena)."""
    if type(mapping) is not dict:
        raise MapError("bad_input")
    failure = False
    try:
        validate_map(mapping)
    except MapError:
        failure = True
    if failure or not _cards_ok(cards):
        raise MapError("bad_input")
    wanted = None
    if keys is not None:
        if type(keys) not in (set, frozenset, list):
            raise MapError("bad_input")
        for item in keys:
            if type(item) is not str or not sl_product.valid_key(item):
                raise MapError("bad_input")
        wanted = frozenset(keys)
    mapped = mapping["cards"]
    owner = dict((tid, key) for key, tid in mapped.items())
    board = {}
    problems = set()
    warnings = set()
    candidates = {}
    for card in cards:
        tid = card["id"]
        state, key, fields = _parse_for_view(card)
        if tid in owner:
            mine = owner[tid]
            if state == "foreign":
                continue
            if state == "bad":
                problems.add(("bad_card_text", mine))
            elif key != mine:
                problems.add(("key_mismatch" if key in mapped else "id_taken", key))
            elif card["closed"]:
                warnings.add(("archived", mine))
            else:
                board[tid] = fields
            continue
        if key is not None and key in mapped and state != "foreign" and not card["closed"]:
            warnings.add(("duplicate_marker", key))
            continue
        if state == "foreign" or card["closed"] or key is None or key in mapped:
            continue
        if wanted is not None and key not in wanted:
            continue
        if state == "bad":
            problems.add(("bad_card_text", key))
        else:
            candidates.setdefault(key, []).append((tid, fields))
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
