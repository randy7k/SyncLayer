"""Cliente y motor de escritura a Trello (tarjeta c04): constantes, credenciales y errores, el cliente HTTP
(`HttpsTransport`, `Client`) y el motor (`preview_step`, `sync_step`, `describe_write`).

Solo biblioteca estandar y `sl_boardmap`. El modulo NO importa `os`: las credenciales las recibe de quien lo llame, como un
Mapping (`read_credentials(environ)`). Nunca imprime ni registra nada.

Cliente (T4): una sola puerta de red, `HttpsTransport.send`, con plantillas de ruta cerradas (`/1/cards`,
`/1/cards/{id}` y `/1/lists/{id}/cards`, mas tres GET de configuracion guiada: tableros del miembro, listas de un tablero
e informacion de una lista, con su query fija), TLS con verificacion de certificado y nombre (minimo TLS 1.2), plazo por operacion y
plazo total por peticion, tope de bytes y lectura en trozos. Solo se acepta el estado 200; una redireccion no se sigue.
`Client.request` marca el ritmo, reintenta SOLO ante 429 (3 reintentos, esperas 2, 4 y 8 s) y cuenta las peticiones. Ningun POST
se repite salvo tras un 429 (el servidor lo rechazo): ante un resultado desconocido el motor de T5 decide `create_unknown`.

Credenciales (FR-06): el valor vive en un objeto `Credentials` que no se puede imprimir, formatear, serializar ni copiar, y
solo lo lee `_auth_header`, la unica funcion que arma la cabecera `Authorization`. Nunca van en la URL, la query ni el
cuerpo. Los errores (`TrelloError`) llevan un mensaje FIJO sin datos y se lanzan fuera de todo `except`, asi que no
arrastran texto del socket, de TLS ni del JSON.

Motivos por capa (configuracion guiada, coherentes con `probe_card`): las FUNCIONES validan su argumento antes de pedir nada
(`list_info`: `bad_list_id` para un list_id invalido; `board_lists`: `bad_input` para un board_id invalido); la capa de
PLANTILLAS (`_classify`) rechaza con `bad_response` toda ruta de configuracion invalida (como las tarjetas; solo la plantilla
de la lista de tarjetas usa `bad_list_id`); la RESPUESTA mal formada es `bad_response`. `list_boards` y `board_lists` descartan
las filas con nombre o `closed` invalidos (campo `skipped`); ver `_rows`.
"""

import hashlib
import http.client
import json
import re
import ssl
import time
import unicodedata

import sl_boardmap

API_HOST = "api.trello.com"
CONNECT_READ_TIMEOUT = 15
REQUEST_DEADLINE = 30
INVOCATION_DEADLINE = 300
RESPONSE_MAX = 1024 * 1024
LIST_RESPONSE_MAX = 8 * 1024 * 1024
JSON_MAX_DEPTH = 32
MIN_INTERVAL = 0.25
RETRY_429 = (2, 4, 8)
MAX_REQUESTS = 1100
LIST_SUSPECT = 50
DESC_MAX = sl_boardmap.DESC_MAX

ENV_KEY = "SYNCLAYER_TRELLO_KEY"
ENV_TOKEN = "SYNCLAYER_TRELLO_TOKEN"

_SECRET_RE = re.compile(r"[A-Za-z0-9]{8,512}")
_HIDDEN = "Credentials(<oculto>)"

REASONS = ("no_credentials", "bad_credentials", "bad_list_id", "timeout", "connection", "tls", "redirect", "status",
           "rate_limited", "too_big", "bad_json", "bad_response", "budget", "create_unknown", "persist_failed",
           "confirm_failed", "blocked", "list_suspect", "desc_too_big", "bad_input")

_MESSAGES = {
    "no_credentials": "faltan las credenciales de Trello en el entorno",
    "bad_credentials": "las credenciales de Trello no tienen la forma esperada",
    "bad_list_id": "el identificador de la lista de Trello no es valido",
    "timeout": "Trello no respondio a tiempo",
    "connection": "no se pudo conectar con Trello",
    "tls": "la conexion segura con Trello fallo",
    "redirect": "Trello respondio con una redireccion, que no se sigue",
    "status": "Trello respondio con un estado no aceptado",
    "rate_limited": "Trello limito el ritmo de peticiones y se agotaron los reintentos",
    "too_big": "la respuesta de Trello es demasiado grande",
    "bad_json": "la respuesta de Trello no es JSON valido",
    "bad_response": "la respuesta de Trello no tiene la forma esperada",
    "budget": "se agoto el maximo de peticiones de esta invocacion",
    "create_unknown": "no se sabe si Trello creo la tarjeta; se empareja en la invocacion siguiente",
    "persist_failed": "no se pudo guardar el mapa",
    "confirm_failed": "la funcion de confirmacion de la escritura fallo; no se escribe nada",
    "blocked": "el plan esta bloqueado por un problema; no se escribe nada",
    "list_suspect": "la lista de Trello tiene 50 tarjetas o mas y podria estar incompleta; no se crea nada",
    "desc_too_big": "la descripcion de una tarjeta supera el maximo de Trello",
    "bad_input": "los datos de entrada del motor no tienen la forma esperada",
}


class TrelloError(Exception):
    """Error del cliente o del motor; `reason` sale de REASONS y el mensaje es fijo, sin datos."""

    rejected = False
    http_status = None  # estado HTTP de un 'status' (int); lo fija Client.request
    key = None  # clave del mapa (cNN) de la tarjeta cuya lectura por id fallo; lo fija _gather

    def __init__(self, reason):
        self.reason = reason
        Exception.__init__(self, _MESSAGES[reason])

    def __reduce__(self):
        # El error no se serializa: http_status, key y rejected no viajan (a proposito).
        return (TrelloError, (self.reason,))


class Credentials:
    """Clave y token de Trello. No se imprime, formatea, serializa ni copia; solo `_auth_header` lee el valor."""

    __slots__ = ("_key", "_token")

    def __init__(self, key, token):
        if not _secret_form(key) or not _secret_form(token):
            key = token = None  # el marco del traceback no debe conservar un valor valido junto a uno invalido
            raise TrelloError("bad_credentials")
        self._key = key
        self._token = token

    def __repr__(self):
        return _HIDDEN

    def __str__(self):
        return _HIDDEN

    def __format__(self, spec):
        return _HIDDEN

    def __reduce__(self):
        raise TypeError("Credentials no se puede serializar")

    def __reduce_ex__(self, protocol):
        raise TypeError("Credentials no se puede serializar")

    def __getstate__(self):
        raise TypeError("Credentials no se puede serializar")

    def __copy__(self):
        raise TypeError("Credentials no se puede copiar")

    def __deepcopy__(self, memo):
        raise TypeError("Credentials no se puede copiar")


def _auth_header(credentials):
    """Unica funcion que lee el valor de las credenciales: devuelve la cabecera Authorization como {nombre: valor}.
    Vuelve a comprobar la forma de ambos valores (cubre un constructor directo o una mutacion posterior)."""
    if type(credentials) is not Credentials:
        raise TrelloError("bad_credentials")
    try:
        key = credentials._key
        token = credentials._token
    except AttributeError:
        key = token = None
    if not _secret_form(key) or not _secret_form(token):
        key = token = None
        raise TrelloError("bad_credentials")
    return {"Authorization": 'OAuth oauth_consumer_key="%s", oauth_token="%s"' % (key, token)}


def _secret_form(value):
    return type(value) is str and _SECRET_RE.fullmatch(value) is not None


def read_credentials(environ):
    """Lee SYNCLAYER_TRELLO_KEY y SYNCLAYER_TRELLO_TOKEN de un Mapping. Ausentes o vacias: no_credentials; forma
    distinta de [A-Za-z0-9]{8,512}: bad_credentials (sin decir cual ni repetir el valor)."""
    if not hasattr(environ, "get"):
        raise TrelloError("no_credentials")
    key = environ.get(ENV_KEY)
    token = environ.get(ENV_TOKEN)
    if key is None or key == "" or token is None or token == "":
        key = token = environ = None
        raise TrelloError("no_credentials")
    if not _secret_form(key) or not _secret_form(token):
        key = token = environ = None
        raise TrelloError("bad_credentials")
    return Credentials(key, token)


# ---------------------------------------------------------------------------------------------------------------------
# Cliente HTTP (T4)

_CHUNK = 64 * 1024
_METHODS = ("GET", "POST", "PUT")
_FIELDS_QUERY = "?fields=name,desc,closed,idList"
# Plantillas de configuracion guiada (solo GET, cadenas fijas, sin otra query).
_BOARDS_PATH = "/1/members/me/boards?fields=name,closed&filter=open"
_BOARD_LISTS_QUERY = "/lists?fields=name,closed&filter=open"
_LIST_INFO_QUERY = "?fields=name,closed,idBoard"
BOARDS_MAX = 50
LISTS_MAX = 50
NAME_MAX = 512


def _tls_context():
    """Contexto TLS por defecto (verifica certificado y nombre) con minimo TLS 1.2 y sin registro de claves."""
    context = ssl.create_default_context()
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.keylog_filename = None  # SSLKEYLOGFILE filtraria las claves de sesion
    return context


def _default_connection(timeout):
    return http.client.HTTPSConnection(API_HOST, 443, timeout=timeout, context=_tls_context())


def _classify(method, path):
    """Valida metodo y ruta contra las plantillas cerradas (tres de tarjetas y tres de configuracion, estas solo GET).
    Devuelve 'list', 'card', 'boards', 'blists' o 'linfo'; lanza bad_list_id (solo la plantilla de la lista de tarjetas) o
    bad_response (el resto, tambien las tres de configuracion)."""
    if type(method) is not str or type(path) is not str or method not in _METHODS:
        raise TrelloError("bad_response")
    if path == "/1/cards":
        if method != "POST":
            raise TrelloError("bad_response")
        return "card"
    if path == _BOARDS_PATH:
        if method != "GET":
            raise TrelloError("bad_response")
        return "boards"
    if path.startswith("/1/boards/") and path.endswith(_BOARD_LISTS_QUERY):
        ident = path[len("/1/boards/"):-len(_BOARD_LISTS_QUERY)]
        if method != "GET" or "/" in ident or "?" in ident or not sl_boardmap.valid_trello_id(ident):
            raise TrelloError("bad_response")
        return "blists"
    if path.startswith("/1/lists/") and path.endswith(_LIST_INFO_QUERY):
        ident = path[len("/1/lists/"):-len(_LIST_INFO_QUERY)]
        if method != "GET" or "/" in ident or "?" in ident or not sl_boardmap.valid_trello_id(ident):
            raise TrelloError("bad_response")
        return "linfo"
    if path.startswith("/1/lists/") and path.endswith("/cards"):
        ident = path[len("/1/lists/"):-len("/cards")]
        if method != "GET":
            raise TrelloError("bad_response")
        if "/" in ident or "?" in ident or not sl_boardmap.valid_trello_id(ident):
            raise TrelloError("bad_list_id")
        return "list"
    if path.startswith("/1/cards/"):
        rest = path[len("/1/cards/"):]
        query = rest.endswith(_FIELDS_QUERY)
        ident = rest[:-len(_FIELDS_QUERY)] if query else rest
        if "/" in ident or "?" in ident or not sl_boardmap.valid_trello_id(ident):
            raise TrelloError("bad_response")
        if method == "POST" or (method == "GET") != query:
            raise TrelloError("bad_response")
        return "card"
    raise TrelloError("bad_response")


def _positive_int(value):
    return type(value) is int and value > 0


class HttpsTransport:
    """Transporte real: send(method, path, body, headers, timeout, max_bytes, deadline) -> (status, bytes).

    `deadline` es un instante del reloj `clock` (monotonico, inyectable; debe ser el mismo del Client). La fabrica recibe el
    plazo por operacion y devuelve una conexion con la interfaz de http.client. Todo error de red sale como TrelloError con
    mensaje fijo y sin contexto.

    Plazo total: antes de cada lectura del cuerpo se ajusta el timeout del socket a min(timeout, restante) y se lee con
    `read1` (una sola lectura del socket; `read(n)` repite recv hasta reunir n bytes y un goteo no frenaba el plazo).
    LIMITE RESIDUAL: el plazo por operacion se aplica por recv, asi que la conexion TCP, el handshake TLS y las
    cabeceras de la respuesta (gota a gota) no se pueden acotar en total desde la biblioteca estandar. Con
    Transfer-Encoding: chunked, `read1` lee los tamanos de trozo y los trailers con `readline` de http.client, que no pasa
    por este reloj: el plazo total del cuerpo tampoco queda acotado del todo en ese caso (cada recv sigue limitado por el
    timeout del socket). El RUN_TIMEOUT del lanzador es la red de seguridad; no hay vigilante.
    Los marcos de un traceback no conservan `headers` (lleva la credencial): se vacia en un `finally`."""

    def __init__(self, connection_factory=None, clock=time.monotonic):
        self._factory = _default_connection if connection_factory is None else connection_factory
        self._clock = clock

    def _arm(self, conn, timeout, deadline):
        """Ajusta el timeout del socket (si ya existe) al tiempo restante. False si el plazo total ya vencio."""
        left = deadline - self._clock()
        if left <= 0:
            return False
        sock = conn.sock
        if sock is not None:
            sock.settimeout(min(timeout, left))
        return True

    def send(self, method, path, body, headers, timeout, max_bytes, deadline):
        try:
            _classify(method, path)
            if not _positive_int(timeout) or timeout > CONNECT_READ_TIMEOUT:
                raise TrelloError("bad_response")
            if not _positive_int(max_bytes) or max_bytes > LIST_RESPONSE_MAX:
                raise TrelloError("bad_response")
            if body is not None and type(body) is not bytes:
                raise TrelloError("bad_response")
            if not isinstance(headers, dict):
                raise TrelloError("bad_response")
            if self._clock() >= deadline:
                raise TrelloError("timeout")
            reason = None
            status = 0
            data = b""
            conn = None
            try:
                conn = self._factory(min(timeout, deadline - self._clock()))
                conn.request(method, path, body=body, headers=headers)
                if not self._arm(conn, timeout, deadline):
                    reason = "timeout"
                else:
                    response = conn.getresponse()
                    status = response.status
                    length = response.getheader("Content-Length")
                    if length is not None and length.isascii() and length.isdigit() and int(length) > max_bytes:
                        reason = "too_big"
                    chunks = []
                    total = 0
                    while reason is None:
                        if not self._arm(conn, timeout, deadline):
                            reason = "timeout"
                            break
                        chunk = response.read1(_CHUNK)
                        if not chunk:
                            break
                        total += len(chunk)
                        if total > max_bytes:
                            reason = "too_big"
                        elif self._clock() >= deadline:
                            reason = "timeout"
                        else:
                            chunks.append(chunk)
                    data = b"".join(chunks)
            except ssl.SSLError:
                reason = "tls"
            except TimeoutError:
                reason = "timeout"
            except (OSError, http.client.HTTPException):
                reason = "connection"
            except ValueError:
                reason = "bad_response"
            finally:
                if conn is not None:
                    try:
                        conn.close()
                    except Exception:
                        pass
            if reason is not None:
                raise TrelloError(reason)
            return status, data
        finally:
            headers = None


def _pairs(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError("clave repetida")
        out[key] = value
    return out


def _constant(name):
    raise ValueError("constante no valida")


def _depth_ok(text):
    """Escaner lineal de estados (dentro o fuera de cadena, escape); corchetes y llaves dentro de cadenas no cuentan."""
    depth = 0
    in_string = False
    escaped = False
    for char in text:
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
        elif char == '"':
            in_string = True
        elif char == "[" or char == "{":
            depth += 1
            if depth > JSON_MAX_DEPTH:
                return False
        elif char == "]" or char == "}":
            depth -= 1
    return True


def _parse_json(data):
    """JSON estricto: UTF-8 estricto, sin claves repetidas, sin NaN ni Infinity, profundidad acotada. (ok, valor)."""
    value = None
    ok = False
    if type(data) is bytes:
        try:
            text = data.decode("utf-8")
            if _depth_ok(text):
                value = json.loads(text, object_pairs_hook=_pairs, parse_constant=_constant)
                ok = True
        except (ValueError, RecursionError):
            ok = False
    return ok, value


class Client:
    """Cliente de la API de Trello: ritmo, reintento solo ante 429, contador de peticiones y respuestas validadas.
    Un Client vive UNA invocacion: INVOCATION_DEADLINE (300 s, bajo el RUN_TIMEOUT de 580 s del lanzador) desde su creacion,
    con el reloj inyectado, no se envia nada mas (timeout) y ninguna peticion se deja pasar de ese instante.
    Es el limite del peor caso: con cientos de tarjetas mapeadas fuera de la lista y latencia real, el GET por id de cada
    una puede agotarlo (timeout, falla cerrado), por encima de la cifra de unos 250 s del plan (3.10).
    Ni `headers` ni la credencial quedan en variables locales de los marcos de un traceback."""

    def __init__(self, credentials, transport=None, clock=time.monotonic, sleep=time.sleep):
        if type(credentials) is not Credentials:
            raise TrelloError("bad_credentials")
        self._credentials = credentials
        self._clock = clock
        self._sleep = sleep
        self._transport = HttpsTransport(clock=clock) if transport is None else transport
        self._count = 0
        self._last = None
        self._born = clock()

    def _pace(self):
        if self._last is not None:
            wait = self._last + MIN_INTERVAL - self._clock()
            if wait > 0:
                self._sleep(wait)

    def request(self, method, path, body_obj=None):
        """Una peticion; devuelve el JSON de la respuesta 200. Nunca imprime. Solo un 429 se reintenta (tambien un POST)."""
        kind = _classify(method, path)
        payload = None
        if body_obj is not None:
            try:
                payload = json.dumps(body_obj, separators=(",", ":"), allow_nan=False).encode("ascii")
            except (TypeError, ValueError, RecursionError):
                payload = None
            if payload is None:
                raise TrelloError("bad_response")
        limit = LIST_RESPONSE_MAX if kind == "list" else RESPONSE_MAX
        retries = 0
        headers = None
        try:
            while True:
                if self._count >= MAX_REQUESTS:
                    raise TrelloError("budget")
                if self._clock() - self._born >= INVOCATION_DEADLINE:
                    raise TrelloError("timeout")
                self._pace()
                self._count += 1
                self._last = self._clock()
                headers = {"Content-Type": "application/json", "Accept": "application/json", "User-Agent": "SyncLayer"}
                headers.update(_auth_header(self._credentials))
                deadline = min(self._last + REQUEST_DEADLINE, self._born + INVOCATION_DEADLINE)
                status, data = self._transport.send(method, path, payload, headers, CONNECT_READ_TIMEOUT, limit, deadline)
                if type(status) is not int:
                    raise TrelloError("bad_response")
                if status == 429:
                    if retries >= len(RETRY_429):
                        raise TrelloError("rate_limited")
                    self._sleep(RETRY_429[retries])
                    retries += 1
                    continue
                break
        finally:
            headers = None
        if 300 <= status < 400:
            raise TrelloError("redirect")
        if status != 200:
            error = TrelloError("status")
            # Un 4xx de un POST (salvo 408 y 409) es un rechazo conocido: el servidor no proceso la peticion.
            error.rejected = method == "POST" and 400 <= status < 500 and status not in (408, 409)
            error.http_status = status
            raise error
        ok, value = _parse_json(data)
        if not ok:
            raise TrelloError("bad_json")
        return value


# ---------------------------------------------------------------------------------------------------------------------
# Motor (T5): lectura del tablero, plan, confirmacion, UNA escritura y persistencia delegada

_HIDDEN_CATEGORIES = ("Cc", "Cf", "Cs", "Co", "Cn", "Zl", "Zp")
_WRITE_DOMAIN = "trello-write"
_LIST_PATH = "/1/lists/%s/cards"
_CARD_PATH = "/1/cards/%s"
_CARD_FIELDS_PATH = "/1/cards/%s" + _FIELDS_QUERY
_PRE_SEND_FAILURES = ("rate_limited", "budget", "bad_credentials", "bad_list_id")


class WriteInfo(tuple):
    """Datos inmutables de UNA escritura, para preguntar al usuario y atar la respuesta a ella. Es una tupla de 9 valores:
    op ('create' o 'update'), key, id (None al crear), list_id, fields (nombres de campos de la fila que se envian),
    desc_chars (largo en unidades UTF-16 del desc que se envia, 0 si no se envia), fingerprint (12 hex) y values (pares
    (campo, valor de la fila); release es None o (version, estado de notas, lineas o None, caracteres o None)).
    Solo hay datos de la fila de la vista previa; nunca texto del tablero. Se obtiene de preview_step.
    El noveno valor, `matches`, es la tupla ORDENADA de pares (clave, id) de las tarjetas ya existentes en Trello que se
    emparejaron por marcador en esta lectura (de CUALQUIER clave): entra en la huella y en describe_write, y solo se
    persisten tras la confirmacion de esta escritura."""

    __slots__ = ()
    op = property(lambda self: self[0])
    key = property(lambda self: self[1])
    id = property(lambda self: self[2])
    list_id = property(lambda self: self[3])
    fields = property(lambda self: self[4])
    desc_chars = property(lambda self: self[5])
    fingerprint = property(lambda self: self[6])
    values = property(lambda self: self[7])
    matches = property(lambda self: self[8])


def _number(key):
    return int(key[1:])


def _shown(text):
    """Texto de la fila para mostrar: los caracteres de control, de formato y similares salen como <U+XXXX>."""
    return "".join("<U+%04X>" % ord(char) if unicodedata.category(char) in _HIDDEN_CATEGORIES else char for char in text)


def _status_of(err):
    """Estado HTTP del error solo si es un int exacto en 100..599; si no, None."""
    value = err.http_status
    return value if type(value) is int and 100 <= value <= 599 else None


def _fail(reason, key=None, op=None, ident=None, failed_key=None, http_status=None):
    return {"code": 1, "reason": reason, "key": key, "op": op, "id": ident, "failed_key": failed_key,
            "http_status": http_status}


def _ok(status, key=None, op=None, ident=None):
    return {"code": 0, "status": status, "key": key, "op": op, "id": ident, "failed_key": None, "http_status": None}


def _release_value(release):
    if release is None:
        return None
    notes = release["notes"]
    if notes is None:
        return (release["version"], release["notes_state"], None, None)
    return (release["version"], release["notes_state"], len(notes.split("\n")), len(notes))


def _field_value(row, name):
    return _release_value(row[name]) if name == "release" else row[name]


def _write_info(list_id, action, row, card, current_desc, matches):
    """(WriteInfo, cuerpo exacto de la peticion). La huella ata lista, operacion, clave, id, carga y el desc actual."""
    names = tuple(name for name in sl_boardmap.BOARD_FIELDS if name in action["fields"])
    ident = action.get("id")
    if action["op"] == "create":
        body = {"idList": list_id, "name": card["name"], "desc": card["desc"]}
    else:
        body = {}
        if "title" in names:
            body["name"] = card["name"]
        if any(name != "title" for name in names):
            body["desc"] = card["desc"]
    payload = {"domain": _WRITE_DOMAIN, "list_id": list_id, "op": action["op"], "key": action["key"], "id": ident,
               "body": body, "current_desc": current_desc, "matches": [list(pair) for pair in matches]}
    text = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False)
    fingerprint = hashlib.sha256(text.encode("ascii")).hexdigest()[:12]
    desc_chars = sl_boardmap.u16len(body["desc"]) if "desc" in body else 0
    if desc_chars is None:
        raise sl_boardmap.MapError("bad_input")
    values = tuple((name, _field_value(row, name)) for name in names)
    info = WriteInfo((action["op"], action["key"], ident, list_id, names, desc_chars, fingerprint, values, matches))
    return info, body


def describe_write(info):
    """WriteInfo -> lineas fijas en espanol para la pregunta de la escritura (operacion, clave, lista, campos con su valor
    de la vista previa, huella y aviso de escritura externa). Solo datos de la fila: nunca texto del tablero; el titulo y
    el estado salen con los caracteres ocultos como <U+XXXX>. Las notas: solo su numero de lineas y de caracteres."""
    if type(info) is not WriteInfo or len(info) != 9:
        raise TrelloError("bad_input")
    lines = ["Operacion: " + ("crear una tarjeta en Trello" if info.op == "create" else "actualizar una tarjeta de Trello"),
             "Clave: " + _shown(info.key)]
    if info.id is not None:
        lines.append("Tarjeta de Trello: " + _shown(info.id))
    lines.append("Lista destino: " + _shown(info.list_id))
    for name, value in info.values:
        if name == "title":
            lines.append("Titulo: " + _shown(value))
        elif name == "status":
            lines.append("Estado: " + _shown(value))
        elif name == "points":
            lines.append("Puntos: " + ("sin puntos" if value is None else str(value)))
        elif name == "tokens":
            lines.append("Tokens: " + ("sin medir" if value is None else str(value)))
        elif value is None:
            lines.append("Version de la release: sin release")
        else:
            lines.append("Version de la release: " + _shown(value[0]))
            lines.append("Estado de las notas: " + _shown(value[1]))
            if value[2] is not None:
                lines.append("Notas: %d lineas, %d caracteres (el texto no se muestra aqui)" % (value[2], value[3]))
    if info.matches:
        lines.append("Se emparejaran con tarjetas existentes: "
                     + ", ".join("%s -> %s" % (_shown(key), _shown(ident)) for key, ident in info.matches))
    lines.append("Huella de la escritura: " + _shown(info.fingerprint))
    lines.append("Es una escritura externa a un servicio de terceros (Trello).")
    lines.append("Si contestas No, no se escribe nada.")
    return lines


def _list_cards(raw, list_id):
    """Respuesta de la lista -> [{id, name, desc, closed}] (solo esos cuatro campos). Otra forma: bad_response. Si una
    tarjeta trae idList y no es la lista pedida, la respuesta es inconsistente: bad_response."""
    if type(raw) is not list:
        raise TrelloError("bad_response")
    cards = []
    seen = set()
    for item in raw:
        card = _one_card(item, None)
        if "idList" in item and item["idList"] != list_id:
            raise TrelloError("bad_response")
        if card["id"] in seen:
            raise TrelloError("bad_response")
        seen.add(card["id"])
        cards.append(card)
    return cards


def _one_card(item, wanted):
    if type(item) is not dict:
        raise TrelloError("bad_response")
    ident = item.get("id", wanted)
    if (not sl_boardmap.valid_trello_id(ident) or (wanted is not None and ident != wanted)
            or type(item.get("name")) is not str or type(item.get("desc")) is not str
            or type(item.get("closed")) is not bool):
        raise TrelloError("bad_response")
    return {"id": ident, "name": item["name"], "desc": item["desc"], "closed": item["closed"]}


def _gather(client, list_id, rows, mapping):
    """Lee la lista y, por cada clave mapeada con fila cuyo id no vino en ella, la tarjeta por id (con idList). Solo GET.
    Devuelve ademas el conjunto de ids de tarjetas leidas por id que viven en OTRA lista (`moved`); un idList ausente o
    que no es un id valido es bad_response."""
    if not sl_boardmap.valid_trello_id(list_id):
        raise TrelloError("bad_list_id")
    sl_boardmap.validate_map(mapping)
    if type(rows) is not list:
        raise TrelloError("bad_input")
    rendered = {}
    for row in rows:
        card = sl_boardmap.render_card(row)
        if row["key"] in rendered:
            raise TrelloError("bad_input")
        rendered[row["key"]] = (row, card)
    cards = _list_cards(client.request("GET", _LIST_PATH % list_id), list_id)
    listed = len(cards)
    present = set(card["id"] for card in cards)
    moved = set()
    for key in sorted(mapping["cards"], key=_number):
        ident = mapping["cards"][key]
        if key in rendered and ident not in present:
            failure = None
            try:
                item = client.request("GET", _CARD_FIELDS_PATH % ident)
            except TrelloError as err:
                failure = (err.reason, err.http_status)
            if failure is not None:
                # Se relanza FUERA del except: sin __context__ con texto del socket, de TLS o del JSON.
                keyed = TrelloError(failure[0])
                keyed.http_status = failure[1]
                keyed.key = key
                raise keyed
            cards.append(_one_card(item, ident))
            where = item.get("idList")
            if not sl_boardmap.valid_trello_id(where):
                raise TrelloError("bad_response")
            if where != list_id:
                moved.add(ident)
            present.add(ident)
    return rendered, cards, listed, moved


def _view(list_id, rendered, cards, listed, mapping, moved):
    """Vista del tablero, emparejado y plan. Devuelve un dict con reason (None si todo bien hasta antes de persistir)."""
    out = {"reason": None, "plan": None, "matches": {}, "view_problems": [], "warnings": [], "merged": mapping,
           "rendered": rendered, "descs": dict((card["id"], card["desc"]) for card in cards)}
    view = sl_boardmap.board_view(mapping, cards, keys=sorted(rendered, key=_number))
    out["matches"] = view["matches"]
    out["warnings"] = list(view["warnings"])
    # E4 = a: una tarjeta mapeada y archivada no bloquea: se salta su clave (sin PUT ni POST mientras siga en el mapa)
    archived = set(key for reason, key in view["warnings"] if reason == "archived")
    problems = list(view["problems"])
    for key in mapping["cards"]:
        if key in rendered and mapping["cards"][key] in moved:
            problems.append(("moved", key))
    problems.sort(key=lambda item: (_number(item[1]), item[0]))
    out["view_problems"] = problems
    if problems:
        out["reason"] = "blocked"
        return out
    merged = {"schema": mapping["schema"], "cards": dict(mapping["cards"])}
    merged["cards"].update(view["matches"])
    out["merged"] = merged
    if listed >= LIST_SUSPECT and any(key not in merged["cards"] for key in rendered):
        out["reason"] = "list_suspect"
        return out
    rows = [rendered[key][0] for key in sorted(rendered, key=_number) if key not in archived]
    out["plan"] = sl_boardmap.plan_sync(rows, merged, view["board"])
    return out


def _evaluate(client, list_id, rows, mapping):
    reason = None
    failed_key = None
    http_status = None
    out = None
    try:
        rendered, cards, listed, moved = _gather(client, list_id, rows, mapping)
        out = _view(list_id, rendered, cards, listed, mapping, moved)
        out["listed"] = listed
    except TrelloError as err:
        reason = err.reason
        failed_key = err.key if type(err.key) is str and sl_boardmap.sl_product.valid_key(err.key) else None
        http_status = _status_of(err)
    except sl_boardmap.MapError as err:
        reason = "desc_too_big" if err.reason == "desc_too_big" else "bad_input"
    if reason is not None:
        out = {"reason": reason, "plan": None, "matches": {}, "view_problems": [], "warnings": [], "merged": mapping,
               "rendered": {}, "descs": {}, "listed": None, "failed_key": failed_key,
               "http_status": http_status}
    return out


def _infos(list_id, data):
    """[(WriteInfo, cuerpo)] de las acciones del plan, en orden de clave."""
    out = []
    matches = tuple((key, data["matches"][key]) for key in sorted(data["matches"], key=_number))
    for action in data["plan"]["actions"]:
        row, card = data["rendered"][action["key"]]
        current = data["descs"][action["id"]] if action["op"] == "update" else None
        out.append(_write_info(list_id, action, row, card, current, matches))
    return out


def preview_step(client, list_id, rows, mapping):
    """Solo GET. Devuelve {"code", "reason", "failed_key", "http_status", "plan", "matches", "view_problems", "warnings", "writes", "blocked", "listed"}:
    listed = cuantas tarjetas devolvio la lista (entero; None si no se leyo; c05 lo imprime, E10); warnings
    (siempre presente) = [(motivo, clave)] sin texto del tablero; ("archived", clave): tarjeta mapeada archivada, se
    salta solo esa clave (E4 = a); ("duplicate_marker", clave): tarjeta abierta con el marcador de una clave ya mapeada
    (otro id), solo aviso: no bloquea, no entra a matches ni a la huella; code 1 con reason si no
    se pudo leer o evaluar (lista sospechosa, descripcion demasiado grande, entrada o respuesta invalida); code 0 en lo
    demas, con blocked verdadero si hay problemas (view_problems o plan["problems"]) y writes vacia. writes: un WriteInfo por
    accion del plan, en orden de clave; cada WriteInfo lleva en `matches` los emparejados por marcador (tambien en
    out["matches"]). failed_key (cNN o None) = clave cuya lectura por id fallo; http_status (int 100..599 o None) = estado
    HTTP de un fallo 'status'; ambos siempre presentes. view_problems puede incluir ("moved", clave): una tarjeta mapeada que vive en otra lista. Ninguna
    escritura ni llamada a persist."""
    data = _evaluate(client, list_id, rows, mapping)
    reason = data["reason"]
    out = {"code": 0, "reason": None, "plan": data["plan"], "matches": dict(data["matches"]),
           "view_problems": list(data["view_problems"]), "warnings": list(data["warnings"]), "writes": [],
           "blocked": False, "listed": data["listed"], "failed_key": data.get("failed_key"),
           "http_status": data.get("http_status")}
    if reason == "blocked":
        out["blocked"] = True
    elif reason is not None:
        out["code"] = 1
        out["reason"] = reason
        out["blocked"] = True
    elif data["plan"]["blocked"]:
        out["blocked"] = True
    else:
        out["writes"] = [info for info, _body in _infos(list_id, data)]
    return out


# ---------------------------------------------------------------------------------------------------------------------
# Configuracion guiada: tableros y listas (solo GET, plantillas cerradas)

def _fields_ok(name, closed):
    """True si `name` es un str sin sustitutos sueltos de hasta NAME_MAX unidades UTF-16 y `closed` un bool exacto."""
    if type(closed) is not bool or type(name) is not str:
        return False
    size = sl_boardmap.u16len(name)
    return size is not None and size <= NAME_MAX


def _named(item, wanted=None):
    """(id, name, closed) validados de un dict de Trello; otra forma: bad_response. Ningun otro campo sale."""
    if type(item) is not dict:
        raise TrelloError("bad_response")
    ident = item.get("id")
    name = item.get("name")
    closed = item.get("closed")
    if (not sl_boardmap.valid_trello_id(ident) or (wanted is not None and ident != wanted)
            or not _fields_ok(name, closed)):
        raise TrelloError("bad_response")
    return ident, name, closed


def _rows(raw, cap):
    """Respuesta de una coleccion -> {"items": [{id, name, closed}] hasta `cap`, "more": validas que sobran, "skipped":
    filas descartadas}.

    DECISION: una fila mala no tumba la lista. Se DESCARTAN (y se cuentan en `skipped`) las filas que no son un objeto o cuyo
    nombre es invalido (no str, sustituto suelto o mas de NAME_MAX unidades UTF-16) o cuyo `closed` no es bool exacto. El id
    de todo objeto SI es obligatorio: un id invalido, ausente o repetido (tambien frente a una fila descartada) es
    bad_response de TODA la respuesta, igual que una respuesta que no es lista. Despues de descartar se limita a `cap` y
    `more` cuenta las validas sobrantes."""
    if type(raw) is not list:
        raise TrelloError("bad_response")
    seen = set()
    items = []
    skipped = 0
    for item in raw:
        if type(item) is not dict:
            skipped += 1
            continue
        ident = item.get("id")
        if not sl_boardmap.valid_trello_id(ident) or ident in seen:
            raise TrelloError("bad_response")
        seen.add(ident)
        name = item.get("name")
        closed = item.get("closed")
        if not _fields_ok(name, closed):
            skipped += 1
            continue
        items.append({"id": ident, "name": name, "closed": closed})
    return {"items": items[:cap], "more": max(0, len(items) - cap), "skipped": skipped}


def list_boards(client):
    """Solo GET. Tableros abiertos del miembro: {"items": [{id, name, closed}], "more": N, "skipped": S}: hasta BOARDS_MAX
    filas, `more` = cuantas validas sobraron (sl_cli dice "y N mas") y `skipped` = filas descartadas por nombre o `closed`
    invalidos (ver `_rows`). Ids de 24 hex sin repetir (si no, bad_response). El texto es del tablero de un tercero."""
    return _rows(client.request("GET", _BOARDS_PATH), BOARDS_MAX)


def board_lists(client, board_id):
    """Solo GET. Listas abiertas de un tablero, con la misma forma y reglas que list_boards (tope LISTS_MAX y `more`).
    Un board_id invalido es bad_input antes de pedir nada."""
    if not sl_boardmap.valid_trello_id(board_id):
        raise TrelloError("bad_input")
    return _rows(client.request("GET", "/1/boards/%s%s" % (board_id, _BOARD_LISTS_QUERY)), LISTS_MAX)


def list_info(client, list_id):
    """Solo GET. Una lista por id: {"id", "name", "closed", "idBoard"} validados (el id debe ser el pedido, `idBoard` de 24 hex).
    Un list_id invalido es bad_list_id antes de pedir nada."""
    if not sl_boardmap.valid_trello_id(list_id):
        raise TrelloError("bad_list_id")
    raw = client.request("GET", "/1/lists/%s%s" % (list_id, _LIST_INFO_QUERY))
    ident, name, closed = _named(raw, list_id)
    board = raw.get("idBoard")
    if not sl_boardmap.valid_trello_id(board):
        raise TrelloError("bad_response")
    return {"id": ident, "name": name, "closed": closed, "idBoard": board}


UNMAP_ABSENT_STATUS = 404
PROBE_STATES = ("absent", "present", "archived", "moved", "failed")


def _probe(state, reason=None, http_status=None):
    return {"code": 1 if state == "failed" else 0, "state": state, "reason": reason, "http_status": http_status}


def _probe_read(client, path):
    """(valor, None) o (None, (reason, http_status)). El error se captura aqui y se devuelve como dato: probe_card lo
    traduce a un resultado `failed`; nada se relanza."""
    failure = None
    value = None
    try:
        value = client.request("GET", path)
    except TrelloError as err:
        failure = (err.reason, _status_of(err))
    return value, failure


def probe_card(client, list_id, ident):
    """Solo GET (la lista y la tarjeta por id; plantillas ya cerradas); nunca persiste. Devuelve {"code", "state",
    "reason", "http_status"} sin texto del tablero. state: 'absent' SOLO si el GET de la lista da 200, el id no esta en ella
    y el GET por id da el estado EXACTO UNMAP_ABSENT_STATUS (404); 'present' (el id esta en la lista, o 200 con closed
    falso), 'archived' (200 con closed verdadero), 'moved' (200 con otro idList); 'failed' (code 1, con reason y el estado
    HTTP si lo hubo) en cualquier otro caso, incluido un 404 en el GET de la LISTA. Con el id dentro de la lista
    devuelve 'present' sin mirar `closed` (falla seguro: nunca autoriza una baja). Con 200, closed verdadero y otro
    idList gana 'archived'. list_id o ident invalidos lanzan TrelloError antes de pedir nada."""
    if not sl_boardmap.valid_trello_id(list_id):
        raise TrelloError("bad_list_id")
    if not sl_boardmap.valid_trello_id(ident):
        raise TrelloError("bad_input")
    raw, failure = _probe_read(client, _LIST_PATH % list_id)
    if failure is not None:
        return _probe("failed", failure[0], failure[1])
    bad = False
    cards = []
    try:
        cards = _list_cards(raw, list_id)
    except TrelloError:
        bad = True
    if bad:
        return _probe("failed", "bad_response")
    if ident in set(card["id"] for card in cards):
        return _probe("present")
    item, failure = _probe_read(client, _CARD_FIELDS_PATH % ident)
    if failure is not None:
        if failure[0] == "status" and failure[1] == UNMAP_ABSENT_STATUS:
            return _probe("absent")
        return _probe("failed", failure[0], failure[1])
    where = item.get("idList") if type(item) is dict else None
    try:
        card = _one_card(item, ident)
    except TrelloError:
        card = None
    if card is None or not sl_boardmap.valid_trello_id(where):
        return _probe("failed", "bad_response")
    if card["closed"]:
        return _probe("archived")
    if where != list_id:
        return _probe("moved")
    return _probe("present")


def _persist(persist, key, ident):
    """True solo si persist(key, id) devuelve exactamente True; si lanza, no."""
    answer = None
    try:
        answer = persist(key, ident)
    except Exception:
        answer = None
    return answer is True


def _create(client, list_id, key, body, persist):
    reason = None
    response = None
    rejected = False
    http_status = None
    try:
        response = client.request("POST", "/1/cards", body)
    except TrelloError as err:
        reason = err.reason
        rejected = err.rejected is True
        http_status = _status_of(err)
    if reason is not None:
        known = reason in _PRE_SEND_FAILURES or (reason == "status" and rejected)
        return _fail(reason if known else "create_unknown", key, "create", None, key, http_status)
    ident = response.get("id") if type(response) is dict else None
    if not sl_boardmap.valid_trello_id(ident):
        return _fail("create_unknown", key, "create", None, key)
    if not _persist(persist, key, ident):
        return _fail("persist_failed", key, "create", ident, key)
    return _ok("created", key, "create", ident)


def _update(client, key, ident, body):
    reason = None
    response = None
    http_status = None
    try:
        response = client.request("PUT", _CARD_PATH % ident, body)
    except TrelloError as err:
        reason = err.reason
        http_status = _status_of(err)
    if reason is not None:
        return _fail(reason, key, "update", ident, key, http_status)
    if type(response) is not dict or response.get("id") != ident:
        return _fail("bad_response", key, "update", ident, key)
    return _ok("updated", key, "update", ident)


def sync_step(client, list_id, rows, mapping, key, confirm, persist):
    """Una invocacion = como mucho UNA escritura, solo tras confirm(WriteInfo) devolviendo True exacto.
    1 lee (lista y GET por id, con idList) y arma la vista; 2 plan_sync; 3 toma la accion de `key`; 4 confirm(info), donde
    info.matches lleva TODOS los emparejados por marcador y entra en la huella; 5 con True exacto, y ANTES de la peticion de
    escritura, persist(clave, id) por cada emparejado (True exacto o persist_failed con op "match", sin mas peticiones);
    6 POST o PUT y, tras crear, persist(key, id) antes de devolver.
    Los emparejados NUNCA se persisten si el plan esta bloqueado (incluida una tarjeta mapeada que vive en otra lista:
    'moved'), si la respuesta es No o si `key` no tiene accion: en ese ultimo caso el resultado es status "nothing" con
    "pending_matches" (las claves emparejadas sin persistir; c05 decide). Una clave emparejada sin cambios se re-empareja en
    memoria en cada invocacion y no se persiste hasta que una escritura confirmada la acompane: un tercero con escritura en
    la lista puede plantar una tarjeta con marcador y eso nunca llega al mapa versionado sin que el usuario lo vea y lo
    confirme (huella). Un POST con resultado desconocido da create_unknown y no se repite.
    Devuelve {"code", "status" o "reason", "key", "op", "id", "failed_key", "http_status", "matched", "pending_matches",
    "warnings"}; failed_key (cNN o None) = clave de la lectura por id que fallo o, en un fallo de create o update, la
    clave de la escritura (distinguelo por `op`: None = lectura); http_status = int 100..599 o None; matched,
    pending_matches y warnings son SIEMPRE listas (posiblemente vacias): las claves emparejadas y persistidas en esta
    invocacion, las emparejadas que quedaron sin persistir y los avisos [(motivo, clave)] ("archived": esa clave se
    salta, status "nothing" si es `key`; "duplicate_marker": solo aviso, no cambia la accion ni persiste nada);
    nunca credenciales ni texto del tablero; no imprime."""
    matched = []
    pending = []
    warnings = []
    result = _sync(client, list_id, rows, mapping, key, confirm, persist, matched, pending, warnings)
    result["matched"] = matched
    result["pending_matches"] = pending
    result["warnings"] = warnings
    return result


def _sync(client, list_id, rows, mapping, key, confirm, persist, matched, pending, warnings):
    if type(key) is not str:
        return _fail("bad_input")
    data = _evaluate(client, list_id, rows, mapping)
    warnings.extend(data["warnings"])
    if data["reason"] is not None:
        return _fail(data["reason"], failed_key=data.get("failed_key"), http_status=data.get("http_status"))
    if data["plan"]["blocked"]:
        return _fail("blocked")
    found = [pair for pair in _infos(list_id, data) if pair[0].key == key]
    if not found:
        pending.extend(sorted(data["matches"], key=_number))
        return _ok("nothing", key)
    info, body = found[0]
    answer = None
    failed = False
    try:
        answer = confirm(info)
    except Exception:
        failed = True
    if failed:
        return _fail("confirm_failed", key, info.op)
    if answer is not True:
        return _ok("declined", key, info.op, info.id)
    for match, ident in info.matches:
        if not _persist(persist, match, ident):
            return _fail("persist_failed", match, "match", ident)
        matched.append(match)
    if info.op == "create":
        return _create(client, list_id, key, body, persist)
    return _update(client, key, info.id, body)
