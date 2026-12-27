"""Cliente y motor de escritura a Microsoft Planner por Graph (tarjeta c35, FR-09 y FR-16; plan de Planner, T4 y T6).

Solo biblioteca estandar, `sl_plannermap` (codec y plan) y `sl_msauth` (solo `MsCredentials`, `bearer_header` y
`MsAuthError`). El modulo NO importa `os`, no lee configuracion ni entorno, no lee ni escribe archivos y nunca imprime ni
registra nada: el token de acceso lo canjea quien lo llame con `sl_msauth.refresh` y llega como `MsCredentials` opaca.

Cliente: una sola puerta de red, `HttpsTransport.send`, hacia el host fijo `API_HOST` (puerto 443), TLS con verificacion de
certificado y nombre (minimo TLS 1.2), sin redirecciones (un 3xx es `redirect`), sin proxy y sin `urllib`. Plantillas de ruta
cerradas (`_classify`): crear tarea, leer o modificar una tarea, leer o modificar sus detalles y leer las tareas de un
bucket (con su `$skiptoken`). Los ids se validan con `valid_planner_id`. Plazo por operacion y por peticion, plazo de la
invocacion, tope de bytes por respuesta, tope de peticiones y reintento SOLO ante 429. Un 401, un 409 o un 412 FALLAN CERRADO:
no se reintenta, el cliente deja de enviar cualquier otra peticion y el error lleva un mensaje FIJO sin datos.

Motor (un paso por escritura): `preview_step` solo lee; `sync_step` hace como mucho UNA escritura (una tarea nueva con su
descripcion, o la actualizacion de una tarea) y solo si `confirm(info)` devuelve exactamente True. La huella de cada
escritura ata el plan, el bucket, la operacion, la clave, el id, la carga exacta, los ETag leidos y los emparejados. El
mapa lo guarda quien llame, con el `persist(clave, id)` que inyecta: solo identificadores.
"""

import hashlib
import http.client
import json
import re
import ssl
import time
import unicodedata

import sl_msauth
import sl_plannermap

API_HOST = "graph.microsoft.com"
CONNECT_READ_TIMEOUT = 15
REQUEST_DEADLINE = 30
INVOCATION_DEADLINE = 300
RESPONSE_MAX = 1024 * 1024
LIST_RESPONSE_MAX = 8 * 1024 * 1024
JSON_MAX_DEPTH = 32
MIN_INTERVAL = 0.25
RETRY_429 = (2, 4, 8)
RETRY_AFTER_MIN = 1
RETRY_AFTER_MAX = 30
MAX_REQUESTS = 1100
PAGES_MAX = 20
TASKS_SUSPECT = 200
UNMAP_ABSENT_STATUS = 404  # unico estado por id que probe_task trata como tarea borrada (supuesto sin verificar)
TITLE_READ_MAX = 1024
NAME_MAX = 512  # unidades UTF-16 del nombre de un plan o de un bucket (plan_title y bucket_title)
DESCRIPTION_MAX = sl_plannermap.DESCRIPTION_MAX
DESCRIPTION_READ_MAX = 4 * DESCRIPTION_MAX

REASONS = ("bad_credentials", "bad_input", "timeout", "connection", "tls", "redirect", "status", "unauthorized",
           "precondition", "conflict", "forbidden", "plan_full", "not_found", "rate_limited", "too_big", "bad_json",
           "bad_response", "budget", "create_unknown", "persist_failed", "confirm_failed", "blocked", "bucket_suspect",
           "desc_too_big")
HALTING = ("unauthorized", "precondition", "conflict")
WARNING_REASONS = ("duplicate_marker", "orphan", "desc_too_big")

_MESSAGES = {
    "bad_credentials": "las credenciales de Planner no son validas",
    "bad_input": "los datos de entrada del motor de Planner no tienen la forma esperada",
    "timeout": "Microsoft no respondio a tiempo",
    "connection": "no se pudo conectar con Microsoft",
    "tls": "la conexion segura con Microsoft fallo",
    "redirect": "Microsoft respondio con una redireccion, que no se sigue",
    "status": "Microsoft respondio con un estado no aceptado",
    "unauthorized": "Microsoft rechazo las credenciales de Planner (401); no se escribe nada mas: inicia sesion de nuevo",
    "precondition": "la tarea cambio en Planner (412); no se escribe nada mas: vuelve a leer",
    "conflict": "Planner informo de un conflicto (409); no se escribe nada mas: vuelve a leer",
    "forbidden": "Planner nego el permiso para esta operacion (403)",
    "plan_full": "el plan de Planner alcanzo el limite de tareas del servicio; no se crea nada",
    "not_found": "Planner no encontro el recurso pedido (404)",
    "rate_limited": "Microsoft limito el ritmo de peticiones y se agotaron los reintentos",
    "too_big": "la respuesta de Microsoft es demasiado grande",
    "bad_json": "la respuesta de Microsoft no es JSON valido",
    "bad_response": "la respuesta de Microsoft no tiene la forma esperada",
    "budget": "se agoto el maximo de peticiones de esta invocacion",
    "create_unknown": "no se sabe si Planner creo la tarea; se empareja en la invocacion siguiente",
    "persist_failed": "no se pudo guardar el mapa",
    "confirm_failed": "la funcion de confirmacion de la escritura fallo; no se escribe nada",
    "blocked": "el plan esta bloqueado por un problema; no se escribe nada",
    "bucket_suspect": "el bucket de Planner tiene demasiadas tareas y podria estar incompleto; no se escribe nada",
    "desc_too_big": "la descripcion de una tarea supera el maximo",
}

_ETAG_RE = re.compile(r'W/"[A-Za-z0-9+/=_.-]{1,256}"\Z')
_LIST_RE = re.compile(r"/v1\.0/planner/buckets/([^/?]+)/tasks(?:\?(?:\$|%24)skiptoken=([A-Za-z0-9_.~%=+-]{1,1024}))?\Z")
_TASKS_PATH = "/v1.0/planner/tasks"
_TASK_PATH = "/v1.0/planner/tasks/%s"
_PLAN_PATH = "/v1.0/planner/plans/%s"
_BUCKET_ONE_PATH = "/v1.0/planner/buckets/%s"
_DETAILS_PATH = "/v1.0/planner/tasks/%s/details"
_BUCKET_PATH = "/v1.0/planner/buckets/%s/tasks"
_METHODS = ("GET", "POST", "PATCH")
_OK_STATUS = {"GET": (200,), "POST": (201,), "PATCH": (200, 204)}
_PLAN_FULL_CODES = ("MaximumActiveTasksInProject", "MaximumTasksInProject")
_CHUNK = 64 * 1024
_HIDDEN_CATEGORIES = ("Cc", "Cf", "Cs", "Co", "Cn", "Zl", "Zp")
_WRITE_DOMAIN = "planner-write"
_PRE_SEND_FAILURES = ("rate_limited", "budget", "bad_credentials", "unauthorized", "precondition", "conflict", "forbidden",
                      "plan_full", "not_found", "bad_input")


class PlannerError(Exception):
    """Error del cliente o del motor; `reason` sale de REASONS y el mensaje es fijo, sin datos."""

    http_status = None  # estado HTTP de un 'status' o de un rechazo (int); lo fija Client.request
    key = None  # clave del mapa (cNN) de la tarea cuya lectura por id fallo; lo fija _gather

    def __init__(self, reason):
        self.reason = reason
        Exception.__init__(self, _MESSAGES[reason])

    def __reduce__(self):
        return (PlannerError, (self.reason,))


def _auth_header(credentials):
    """Unica funcion de este modulo que pide la cabecera de autorizacion (la arma `sl_msauth`)."""
    if type(credentials) is not sl_msauth.MsCredentials:
        raise PlannerError("bad_credentials")
    failure = False
    header = None
    try:
        header = sl_msauth.bearer_header(credentials)
    except sl_msauth.MsAuthError:
        failure = True
    if failure or type(header) is not dict:
        header = None
        raise PlannerError("bad_credentials")
    return header


def _etag_ok(value):
    return type(value) is str and _ETAG_RE.match(value) is not None


# ---------------------------------------------------------------------------------------------------------------------
# Cliente HTTP

def _tls_context():
    """Contexto TLS por defecto (verifica certificado y nombre) con minimo TLS 1.2 y sin registro de claves."""
    context = ssl.create_default_context()
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.keylog_filename = None  # SSLKEYLOGFILE filtraria las claves de sesion
    return context


def _default_connection(timeout):
    return http.client.HTTPSConnection(API_HOST, 443, timeout=timeout, context=_tls_context())


def _classify(method, path):
    """Valida metodo y ruta contra las plantillas cerradas. Devuelve 'create', 'task', 'details' o 'list'; lanza
    bad_response ante cualquier otra cosa (ruta, metodo, id invalido o query ajena)."""
    if type(method) is not str or type(path) is not str or method not in _METHODS:
        raise PlannerError("bad_response")
    if path == _TASKS_PATH:
        if method != "POST":
            raise PlannerError("bad_response")
        return "create"
    prefix = _TASKS_PATH + "/"
    if path.startswith(prefix):
        rest = path[len(prefix):]
        kind = "task"
        if rest.endswith("/details"):
            rest = rest[:-len("/details")]
            kind = "details"
        if method == "POST" or "/" in rest or "?" in rest or not sl_plannermap.valid_planner_id(rest):
            raise PlannerError("bad_response")
        return kind
    found = _LIST_RE.match(path)
    if found is not None:
        if method != "GET" or not sl_plannermap.valid_planner_id(found.group(1)):
            raise PlannerError("bad_response")
        return "list"
    for template, kind in ((_PLAN_PATH, "plan"), (_BUCKET_ONE_PATH, "bucket")):
        head = template[:-2]
        if path.startswith(head):
            rest = path[len(head):]
            if method != "GET" or "/" in rest or "?" in rest or not sl_plannermap.valid_planner_id(rest):
                raise PlannerError("bad_response")
            return kind
    raise PlannerError("bad_response")


def _positive_int(value):
    return type(value) is int and value > 0


class HttpsTransport:
    """Transporte real: send(method, path, body, headers, timeout, max_bytes, deadline) -> (status, bytes, retry_after).

    `retry_after` es el texto de la cabecera Retry-After o None. `deadline` es un instante del reloj `clock` (monotonico,
    inyectable; el mismo del Client). La fabrica recibe el plazo por operacion y devuelve una conexion con la interfaz de
    http.client. Todo error de red sale como PlannerError con mensaje fijo y sin contexto.

    Plazo total: antes de cada lectura del cuerpo se ajusta el timeout del socket a min(timeout, restante) y se lee con
    `read1`. LIMITE RESIDUAL: el plazo por operacion se aplica por recv, asi que la conexion TCP, el handshake TLS y las
    cabeceras gota a gota no se acotan en total desde la biblioteca estandar; con Transfer-Encoding: chunked tampoco queda
    acotado del todo el plazo del cuerpo. El RUN_TIMEOUT del lanzador es la red de seguridad.
    Los marcos de un traceback no conservan `headers` (lleva el token): se vacia en un `finally`."""

    def __init__(self, connection_factory=None, clock=time.monotonic):
        self._factory = _default_connection if connection_factory is None else connection_factory
        self._clock = clock

    def _arm(self, conn, timeout, deadline):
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
                raise PlannerError("bad_response")
            if not _positive_int(max_bytes) or max_bytes > LIST_RESPONSE_MAX:
                raise PlannerError("bad_response")
            if body is not None and type(body) is not bytes:
                raise PlannerError("bad_response")
            if not isinstance(headers, dict):
                raise PlannerError("bad_response")
            if self._clock() >= deadline:
                raise PlannerError("timeout")
            reason = None
            status = 0
            data = b""
            retry_after = None
            conn = None
            try:
                conn = self._factory(min(timeout, deadline - self._clock()))
                conn.request(method, path, body=body, headers=headers)
                if not self._arm(conn, timeout, deadline):
                    reason = "timeout"
                else:
                    response = conn.getresponse()
                    status = response.status
                    retry_after = response.getheader("Retry-After")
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
                raise PlannerError(reason)
            if type(retry_after) is not str:
                retry_after = None
            return status, data, retry_after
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


def _retry_wait(value, attempt):
    """Espera ante un 429: Retry-After como entero ASCII de 1 a 30; otro valor o ausente: la espera fija del intento."""
    if type(value) is str and value.isascii() and value.isdigit() and len(value) <= 3:
        seconds = int(value)
        if RETRY_AFTER_MIN <= seconds <= RETRY_AFTER_MAX:
            return seconds
    return RETRY_429[attempt]


class Client:
    """Cliente de Graph para Planner: ritmo, reintento solo ante 429, contador de peticiones y respuestas validadas.
    Un Client vive UNA invocacion: INVOCATION_DEADLINE (300 s, bajo el RUN_TIMEOUT de 580 s del lanzador) desde su creacion,
    con el reloj inyectado, no se envia nada mas (timeout). Tras un 401, un 409 o un 412 el cliente QUEDA DETENIDO: toda
    peticion posterior lanza el mismo motivo sin enviar nada. Ni `headers` ni el token quedan en variables locales de los
    marcos de un traceback."""

    def __init__(self, credentials, transport=None, clock=time.monotonic, sleep=time.sleep):
        if type(credentials) is not sl_msauth.MsCredentials:
            raise PlannerError("bad_credentials")
        self._credentials = credentials
        self._clock = clock
        self._sleep = sleep
        self._transport = HttpsTransport(clock=clock) if transport is None else transport
        self._count = 0
        self._last = None
        self._born = clock()
        self._halt = None

    def _pace(self):
        if self._last is not None:
            wait = self._last + MIN_INTERVAL - self._clock()
            if wait > 0:
                self._sleep(wait)

    def request(self, method, path, body_obj=None, etag=None):
        """Una peticion; devuelve el JSON de la respuesta (None en un 204). Nunca imprime. Solo un 429 se reintenta.
        PATCH exige `etag` (forma W/"...") y lo envia como If-Match; ningun otro metodo lo admite."""
        kind = _classify(method, path)
        if method == "PATCH":
            if not _etag_ok(etag):
                raise PlannerError("bad_input")
        elif etag is not None:
            raise PlannerError("bad_input")
        if (method == "GET") != (body_obj is None):
            raise PlannerError("bad_input")
        if self._halt is not None:
            raise PlannerError(self._halt)
        payload = None
        if body_obj is not None:
            try:
                payload = json.dumps(body_obj, separators=(",", ":"), allow_nan=False).encode("ascii")
            except (TypeError, ValueError, RecursionError):
                payload = None
            if payload is None:
                raise PlannerError("bad_input")
        limit = LIST_RESPONSE_MAX if kind == "list" else RESPONSE_MAX
        retries = 0
        headers = None
        try:
            while True:
                if self._count >= MAX_REQUESTS:
                    raise PlannerError("budget")
                if self._clock() - self._born >= INVOCATION_DEADLINE:
                    raise PlannerError("timeout")
                self._pace()
                self._count += 1
                self._last = self._clock()
                headers = {"Accept": "application/json", "User-Agent": "SyncLayer"}
                if payload is not None:
                    headers["Content-Type"] = "application/json"
                    headers["Prefer"] = "return=representation"
                if etag is not None:
                    headers["If-Match"] = etag
                headers.update(_auth_header(self._credentials))
                deadline = min(self._last + REQUEST_DEADLINE, self._born + INVOCATION_DEADLINE)
                status, data, retry_after = self._transport.send(method, path, payload, headers, CONNECT_READ_TIMEOUT,
                                                                 limit, deadline)
                if type(status) is not int:
                    raise PlannerError("bad_response")
                if status == 429:
                    if retries >= len(RETRY_429):
                        raise PlannerError("rate_limited")
                    self._sleep(_retry_wait(retry_after, retries))
                    retries += 1
                    continue
                break
        finally:
            headers = None
        return self._outcome(method, status, data)

    def _outcome(self, method, status, data):
        if status in _OK_STATUS[method]:
            if status == 204:
                if data != b"":
                    raise PlannerError("bad_response")
                return None
            ok, value = _parse_json(data)
            if not ok:
                raise PlannerError("bad_json")
            return value
        if 300 <= status < 400:
            raise PlannerError("redirect")
        if status == 401:
            reason = "unauthorized"
        elif status == 412:
            reason = "precondition"
        elif status == 409:
            reason = "conflict"
        elif status == 404:
            reason = "not_found"
        elif status == 403:
            reason = "forbidden"
            ok, value = _parse_json(data)
            error = value.get("error") if ok and type(value) is dict else None
            if type(error) is dict and error.get("code") in _PLAN_FULL_CODES:
                reason = "plan_full"
        else:
            reason = "status"
        if reason in HALTING:
            self._halt = reason
        error = PlannerError(reason)
        error.http_status = status
        raise error


# ---------------------------------------------------------------------------------------------------------------------
# Motor: lectura del bucket, plan, confirmacion, UNA escritura y persistencia delegada

class WriteInfo(tuple):
    """Datos inmutables de UNA escritura, para preguntar al usuario y atar la respuesta a ella. Tupla de 11 valores:
    op ('create' o 'update'), key, id (None al crear), bucket_id, fields (nombres de campos de TASK_FIELDS que se envian),
    desc_chars (largo en unidades UTF-16 de la descripcion que se envia, 0 si no se envia), fingerprint (12 hex), values
    (pares (campo, valor): title, percentComplete y description como (lineas, caracteres)), matches (tupla ordenada de
    pares (clave, id) de las tareas ya existentes emparejadas por prefijo en esta lectura) y etags (tupla de pares (clase,
    ETag) leidos en esta lectura: 'task' y 'details') y plan_id. Solo datos de la fila de la vista previa; nunca texto de Planner."""

    __slots__ = ()
    op = property(lambda self: self[0])
    key = property(lambda self: self[1])
    id = property(lambda self: self[2])
    bucket_id = property(lambda self: self[3])
    fields = property(lambda self: self[4])
    desc_chars = property(lambda self: self[5])
    fingerprint = property(lambda self: self[6])
    values = property(lambda self: self[7])
    matches = property(lambda self: self[8])
    etags = property(lambda self: self[9])
    plan_id = property(lambda self: self[10])


def _number(key):
    return int(key[1:])


def _shown(text):
    """Texto de la fila para mostrar: los caracteres de control, de formato y similares salen como <U+XXXX>."""
    odd = set(sl_plannermap.sl_product.lookalike_indexes(text))
    return "".join("<U+%04X>" % ord(char) if (index in odd or unicodedata.category(char) in _HIDDEN_CATEGORIES) else char
                   for index, char in enumerate(text))


shown_text = _shown  # nombre publico para quien muestre texto de una fila (tools/planner_live_check.py)


def _u16(text):
    """Unidades UTF-16 de un texto; None si tiene un sustituto suelto."""
    if type(text) is not str:
        return None
    size = 0
    for char in text:
        code = ord(char)
        if 0xD800 <= code <= 0xDFFF:
            return None
        size += 2 if code > 0xFFFF else 1
    return size


def _status_of(err):
    value = err.http_status
    return value if type(value) is int and 100 <= value <= 599 else None


def _fail(reason, key=None, op=None, ident=None, failed_key=None, http_status=None, partial=False):
    return {"code": 1, "reason": reason, "key": key, "op": op, "id": ident, "failed_key": failed_key,
            "http_status": http_status, "partial": partial}


def _ok(status, key=None, op=None, ident=None):
    return {"code": 0, "status": status, "key": key, "op": op, "id": ident, "failed_key": None, "http_status": None,
            "partial": False}


def _one_task(item, plan_id, bucket_id, wanted=None, same_place=True):
    """Tarea de Graph -> {id, title, percentComplete, bucketId, planId, etag}; otra forma: bad_response. En una lista
    (same_place) el plan y el bucket deben ser los pedidos."""
    if type(item) is not dict:
        raise PlannerError("bad_response")
    ident = item.get("id")
    title = item.get("title")
    percent = item.get("percentComplete")
    where = item.get("bucketId")
    plan = item.get("planId")
    etag = item.get("@odata.etag")
    size = _u16(title)
    if (not sl_plannermap.valid_planner_id(ident) or (wanted is not None and ident != wanted) or size is None
            or size > TITLE_READ_MAX or type(percent) is not int or not 0 <= percent <= 100
            or not sl_plannermap.valid_planner_id(where) or not sl_plannermap.valid_planner_id(plan)
            or not _etag_ok(etag) or (same_place and (where != bucket_id or plan != plan_id))):
        raise PlannerError("bad_response")
    return {"id": ident, "title": title, "percentComplete": percent, "bucketId": where, "planId": plan, "etag": etag}


def _next_path(link, bucket_id):
    """nextLink -> ruta de la plantilla de la lista del MISMO bucket con solo $skiptoken; otra cosa: bad_response."""
    prefix = "https://" + API_HOST
    if type(link) is not str or not link.startswith(prefix):
        raise PlannerError("bad_response")
    path = link[len(prefix):]
    found = _LIST_RE.match(path)
    if found is None or found.group(1) != bucket_id or found.group(2) is None:
        raise PlannerError("bad_response")
    return path


def _read_bucket(client, plan_id, bucket_id):
    """Todas las paginas del bucket -> lista de tareas validadas, sin repetir ids. Mas de PAGES_MAX paginas: bucket_suspect."""
    tasks = []
    seen = set()
    path = _BUCKET_PATH % bucket_id
    visited = set()
    for _page in range(PAGES_MAX):
        raw = client.request("GET", path)
        if type(raw) is not dict or type(raw.get("value")) is not list:
            raise PlannerError("bad_response")
        for item in raw["value"]:
            task = _one_task(item, plan_id, bucket_id)
            if task["id"] in seen:
                raise PlannerError("bad_response")
            seen.add(task["id"])
            tasks.append(task)
        link = raw.get("@odata.nextLink")
        if link is None:
            return tasks
        path = _next_path(link, bucket_id)
        if path in visited:
            raise PlannerError("bad_response")
        visited.add(path)
    raise PlannerError("bucket_suspect")


def _read_details(client, ident):
    """GET de los detalles -> (ETag, descripcion normalizada o None). CRLF de Graph pasa a LF antes de comparar."""
    raw = client.request("GET", _DETAILS_PATH % ident)
    if type(raw) is not dict or not _etag_ok(raw.get("@odata.etag")):
        raise PlannerError("bad_response")
    if "id" in raw and raw["id"] != ident:
        raise PlannerError("bad_response")
    text = raw.get("description")
    if text is None:
        text = ""  # ya leida y vacia: None queda para "sin leer" (una candidata sin descripcion se puede emparejar)
    else:
        size = _u16(text)
        if size is None or size > DESCRIPTION_READ_MAX:
            raise PlannerError("bad_response")
        text = text.replace("\r\n", "\n")
    return raw["@odata.etag"], text


def _keyed(reason, status, key):
    error = PlannerError(reason)
    error.http_status = status
    error.key = key
    return error


def _render_rows(rows):
    """{clave: (fila, tarea deseada)} y {clave} de las filas cuya descripcion supera el maximo (problema por clave, no del
    plan entero). Otra forma de fila: bad_input."""
    if type(rows) is not list:
        raise PlannerError("bad_input")
    rendered = {}
    skipped = set()
    for row in rows:
        failure = None
        want = None
        try:
            want = sl_plannermap.render_task(row)
        except sl_plannermap.MapError as err:
            failure = err.reason
        key = row.get("key") if type(row) is dict else None
        if failure is not None and (failure != "desc_too_big" or not _key_ok(key)):
            raise PlannerError("bad_input")
        if key in rendered or key in skipped:
            raise PlannerError("bad_input")
        if failure is not None:
            skipped.add(key)
        else:
            rendered[key] = (row, want)
    return rendered, skipped


def _key_ok(key):
    return type(key) is str and sl_plannermap.sl_product.valid_key(key)


def _gather(client, plan_id, bucket_id, rows, mapping):
    """Lee el bucket y, por cada clave mapeada con fila cuyo id no vino en el, la tarea por id; despues los detalles de las
    tareas mapeadas y de las candidatas a emparejar. Solo GET. Devuelve un dict con las tareas, ETag y banderas."""
    if not sl_plannermap.valid_planner_id(plan_id) or not sl_plannermap.valid_planner_id(bucket_id):
        raise PlannerError("bad_input")
    sl_plannermap.validate_map(mapping)
    rendered, skipped = _render_rows(rows)
    tasks = _read_bucket(client, plan_id, bucket_id)
    listed = len(tasks)
    present = set(task["id"] for task in tasks)
    moved = set()
    for key in sorted(mapping["cards"], key=_number):
        ident = mapping["cards"][key]
        if key in rendered and ident not in present:
            failure = None
            item = None
            try:
                item = client.request("GET", _TASK_PATH % ident)
            except PlannerError as err:
                failure = (err.reason, err.http_status)
            if failure is not None and failure[0] == "not_found":
                continue
            if failure is not None:
                # Se relanza FUERA del except: sin __context__ con texto del socket, de TLS o del JSON.
                raise _keyed(failure[0], failure[1], key)
            task = _one_task(item, plan_id, bucket_id, wanted=ident, same_place=False)
            tasks.append(task)
            present.add(ident)
            if task["bucketId"] != bucket_id or task["planId"] != plan_id:
                moved.add(ident)
    return {"rendered": rendered, "skipped": skipped, "tasks": tasks, "listed": listed, "moved": moved}


def _with_details(client, mapping, gathered):
    """Completa la descripcion (y su ETag) de las tareas mapeadas con fila y de las candidatas de un solo emparejado."""
    rendered = gathered["rendered"]
    tasks = gathered["tasks"]
    bare = [{"id": t["id"], "title": t["title"], "percentComplete": t["percentComplete"], "description": None}
            for t in tasks]
    first = sl_plannermap.planner_view(mapping, bare, keys=sorted(rendered, key=_number))
    wanted = set(first["matches"].values())
    listed_ids = set(t["id"] for t in tasks)
    for key, ident in mapping["cards"].items():
        if key in rendered and ident in listed_ids and ident not in gathered["moved"]:
            wanted.add(ident)
    details = {}
    texts = {}
    for ident in sorted(wanted):
        details[ident], texts[ident] = _read_details(client, ident)
    return details, texts


def _view(plan_id, bucket_id, mapping, gathered, details, texts):
    rendered = gathered["rendered"]
    skipped = gathered["skipped"]
    out = {"reason": None, "plan": None, "matches": {}, "view_problems": [], "warnings": [], "rendered": rendered,
           "skipped": skipped, "task_etags": dict((t["id"], t["etag"]) for t in gathered["tasks"]),
           "details_etags": details, "descs": texts}
    tasks = [{"id": t["id"], "title": t["title"], "percentComplete": t["percentComplete"],
              "description": texts.get(t["id"])} for t in gathered["tasks"]]
    view = sl_plannermap.planner_view(mapping, tasks, keys=sorted(rendered, key=_number))
    out["matches"] = dict(view["matches"])
    problems = list(view["problems"])
    for key, ident in mapping["cards"].items():
        if key in rendered and ident in gathered["moved"]:
            problems.append(("moved", key))
    problems.sort(key=lambda item: (_number(item[1]), item[0]))
    out["view_problems"] = problems
    too_big = [("desc_too_big", key) for key in skipped]
    out["warnings"] = sorted(list(view["warnings"]) + too_big, key=lambda item: (_number(item[1]), item[0]))
    if problems:
        out["reason"] = "blocked"
        return out
    merged = {"schema": mapping["schema"], "cards": dict(mapping["cards"])}
    merged["cards"].update(view["matches"])
    if gathered["listed"] >= TASKS_SUSPECT and any(key not in merged["cards"] for key in rendered):
        out["reason"] = "bucket_suspect"
        return out
    rows = [rendered[key][0] for key in sorted(rendered, key=_number)]
    plan = sl_plannermap.plan_sync(rows, merged, view["board"])
    out["plan"] = plan
    # una fila saltada por su descripcion sigue en el repositorio: no es una huerfana
    kept = [w for w in plan["warnings"] if not (w[0] == "orphan" and w[1] in skipped)]
    out["warnings"] = sorted(out["warnings"] + kept,
                             key=lambda item: (_number(item[1]), item[0]))
    return out


def _evaluate(client, plan_id, bucket_id, rows, mapping):
    reason = None
    failed_key = None
    http_status = None
    out = None
    try:
        gathered = _gather(client, plan_id, bucket_id, rows, mapping)
        details, texts = _with_details(client, mapping, gathered)
        out = _view(plan_id, bucket_id, mapping, gathered, details, texts)
        out["listed"] = gathered["listed"]
    except PlannerError as err:
        reason = err.reason
        failed_key = err.key if _key_ok(err.key) else None
        http_status = _status_of(err)
    except sl_plannermap.MapError as err:
        reason = "desc_too_big" if err.reason == "desc_too_big" else "bad_input"
    if reason is not None:
        out = {"reason": reason, "plan": None, "matches": {}, "view_problems": [], "warnings": [], "rendered": {},
               "skipped": set(), "task_etags": {}, "details_etags": {}, "descs": {}, "listed": None,
               "failed_key": failed_key, "http_status": http_status}
    return out


def _bodies(plan_id, bucket_id, action, want):
    """(cuerpo de la tarea o None, cuerpo de los detalles o None) de una accion del plan."""
    if action["op"] == "create":
        return ({"planId": plan_id, "bucketId": bucket_id, "title": want["title"],
                 "percentComplete": want["percentComplete"]}, {"description": want["description"]})
    fields = action["fields"]
    task = dict((name, want[name]) for name in ("title", "percentComplete") if name in fields)
    details = {"description": want["description"]} if "description" in fields else None
    return (task or None), details


def _write_info(plan_id, bucket_id, action, want, data, matches):
    task_body, details_body = _bodies(plan_id, bucket_id, action, want)
    ident = action.get("id")
    etags = []
    if action["op"] == "update":
        if task_body is not None:
            etags.append(("task", data["task_etags"].get(ident)))
        if details_body is not None:
            etags.append(("details", data["details_etags"].get(ident)))
        if any(not _etag_ok(etag) for _kind, etag in etags):
            raise PlannerError("bad_input")
    etags = tuple(etags)
    payload = {"domain": _WRITE_DOMAIN, "plan": plan_id, "bucket": bucket_id, "op": action["op"], "key": action["key"],
               "id": ident, "task": task_body, "details": details_body, "etags": [list(pair) for pair in etags],
               "matches": [list(pair) for pair in matches]}
    text = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False)
    fingerprint = hashlib.sha256(text.encode("ascii")).hexdigest()[:12]
    names = tuple(name for name in sl_plannermap.TASK_FIELDS if name in action["fields"])
    chars = _u16(want["description"]) if details_body is not None else 0
    values = []
    for name in names:
        if name == "description":
            values.append((name, (len(want["description"].split("\n")), chars)))
        else:
            values.append((name, want[name]))
    info = WriteInfo((action["op"], action["key"], ident, bucket_id, names, chars, fingerprint, tuple(values), matches,
                      etags, plan_id))
    return info, task_body, details_body


def _infos(plan_id, bucket_id, data):
    """[(WriteInfo, cuerpo de tarea, cuerpo de detalles)] de las acciones del plan, en orden de clave."""
    out = []
    matches = tuple((key, data["matches"][key]) for key in sorted(data["matches"], key=_number))
    for action in data["plan"]["actions"]:
        want = data["rendered"][action["key"]][1]
        out.append(_write_info(plan_id, bucket_id, action, want, data, matches))
    return out


def _safe_infos(plan_id, bucket_id, data):
    """_infos sin lanzar: (lista, None) o (None, "bad_input") ante un dato de Planner con forma inesperada."""
    failed = False
    out = None
    try:
        out = _infos(plan_id, bucket_id, data)
    except (PlannerError, sl_plannermap.MapError, KeyError, TypeError, ValueError):
        failed = True
    if failed:
        return None, "bad_input"
    return out, None


def describe_write(info):
    """WriteInfo -> lineas fijas en espanol para la pregunta de la escritura (operacion, clave, bucket, campos con su valor
    de la vista previa, huella y aviso de escritura externa). Solo datos de la fila: nunca texto de Planner; el titulo sale
    con los caracteres ocultos como <U+XXXX> y de la descripcion solo su numero de lineas y de caracteres."""
    if type(info) is not WriteInfo or len(info) != 11:
        raise PlannerError("bad_input")
    lines = ["Operacion: " + ("crear una tarea en Planner" if info.op == "create" else "actualizar una tarea de Planner"),
             "Clave: " + _shown(info.key)]
    if info.id is not None:
        lines.append("Tarea de Planner: " + _shown(info.id))
    lines.append("Plan destino (id): " + _shown(info.plan_id))
    lines.append("Bucket destino: " + _shown(info.bucket_id))
    if info.op == "update":
        lines.append("La tarea ya existe en Planner (emparejada): su descripcion se reemplaza entera por la de la fila.")
    for name, value in info.values:
        if name == "title":
            lines.append("Titulo: " + _shown(value))
        elif name == "percentComplete":
            lines.append("Porcentaje completado: %d" % value)
        else:
            lines.append("Descripcion: %d lineas, %d caracteres (el texto no se muestra aqui)" % value)
    if info.matches:
        lines.append("Se emparejaran con tareas existentes: "
                     + ", ".join("%s -> %s" % (_shown(key), _shown(ident)) for key, ident in info.matches))
    lines.append("Huella de la escritura: " + _shown(info.fingerprint))
    lines.append("Es una escritura externa a un servicio de terceros (Planner).")
    lines.append("Si contestas No, no se escribe nada.")
    return lines


def preview_step(client, plan_id, bucket_id, rows, mapping):
    """Solo GET. Devuelve {"code", "reason", "failed_key", "http_status", "plan", "matches", "view_problems", "warnings",
    "writes", "blocked", "listed"}: code 1 con reason si no se pudo leer o evaluar; code 0 en lo demas, con blocked
    verdadero si hay problemas (view_problems o plan["problems"]) y writes vacia. warnings = [(motivo de WARNING_REASONS,
    clave)]; ("desc_too_big", clave): la descripcion de esa fila supera el maximo, solo se salta esa clave. writes: un
    WriteInfo por accion del plan, en orden de clave. Ninguna escritura ni llamada a persist."""
    data = _evaluate(client, plan_id, bucket_id, rows, mapping)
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
        built, bad = _safe_infos(plan_id, bucket_id, data)
        if bad is not None:
            out["code"] = 1
            out["reason"] = bad
            out["blocked"] = True
        else:
            out["writes"] = [info for info, _task, _details in built]
    return out


PROBE_STATES = ("absent", "present", "moved", "failed")


def _probe(state, reason=None, http_status=None):
    if state not in PROBE_STATES:
        raise ValueError("estado de sondeo no valido")
    return {"code": 1 if state == "failed" else 0, "state": state, "reason": reason, "http_status": http_status}


def probe_task(client, plan_id, bucket_id, task_id):
    """Solo GET (el bucket con su paginacion y la tarea por id; plantillas ya cerradas de `_classify`); nunca escribe ni
    persiste. Devuelve {"code", "state", "reason", "http_status"} sin texto de Graph. state: 'absent' SOLO si el GET del
    bucket da 200, no lista el id y el GET por id da el estado EXACTO 404 (UNMAP_ABSENT_STATUS); 'present' (el id esta en el
    bucket, o 200 por id con el mismo bucket y plan), 'moved' (200 por id con otro bucketId o planId); 'failed' (code 1,
    con reason y el estado HTTP si lo hubo) en cualquier otro caso: 401, 403, 409, 412, 5xx, 429 agotado, timeout, TLS,
    404 en el GET del BUCKET, respuesta invalida, mas de PAGES_MAX paginas o TASKS_SUSPECT tareas sin el id (bucket_suspect).
    Solo `absent` autoriza quitar la entrada del mapa. SUPUESTO sin verificar contra Microsoft real: que un 404 de Graph
    en una tarea por id signifique tarea borrada (podria ser tambien una tarea movida a un plan que el token no ve).
    Un 401, 409 o 412 deja el cliente detenido (lo hace Client). Planner no archiva tareas: no hay estado `archived`.
    plan_id, bucket_id o task_id invalidos lanzan PlannerError('bad_input') antes de pedir nada."""
    if (not sl_plannermap.valid_planner_id(plan_id) or not sl_plannermap.valid_planner_id(bucket_id)
            or not sl_plannermap.valid_planner_id(task_id)):
        raise PlannerError("bad_input")
    failure = None
    tasks = []
    try:
        tasks = _read_bucket(client, plan_id, bucket_id)
    except PlannerError as err:
        failure = (err.reason, _status_of(err))
    if failure is not None:
        return _probe("failed", failure[0], failure[1])
    if task_id in set(task["id"] for task in tasks):
        return _probe("present")
    if len(tasks) >= TASKS_SUSPECT:
        return _probe("failed", "bucket_suspect")
    item = None
    try:
        item = client.request("GET", _TASK_PATH % task_id)
    except PlannerError as err:
        failure = (err.reason, _status_of(err))
    if failure is not None:
        if failure[0] == "not_found" and failure[1] == UNMAP_ABSENT_STATUS:
            return _probe("absent")
        return _probe("failed", failure[0], failure[1])
    task = None
    try:
        task = _one_task(item, plan_id, bucket_id, wanted=task_id, same_place=False)
    except PlannerError:
        task = None
    if task is None:
        return _probe("failed", "bad_response")
    if task["bucketId"] != bucket_id or task["planId"] != plan_id:
        return _probe("moved")
    return _probe("present")


def _name_of(client, path, ident, field):
    """GET de un plan o de un bucket: 200, mismo id que el pedido y un nombre `str` valido de hasta NAME_MAX unidades."""
    item = client.request("GET", path % ident)
    size = _u16(item.get(field)) if type(item) is dict else None
    if type(item) is not dict or item.get("id") != ident or size is None or size > NAME_MAX:
        raise PlannerError("bad_response")
    return item[field]


def plan_title(client, plan_id):
    """Titulo del plan (texto de terceros: quien lo muestre lo escapa). Lanza PlannerError ante cualquier fallo."""
    if not sl_plannermap.valid_planner_id(plan_id):
        raise PlannerError("bad_input")
    return _name_of(client, _PLAN_PATH, plan_id, "title")


def bucket_title(client, bucket_id):
    """Nombre del bucket (texto de terceros: quien lo muestre lo escapa). Lanza PlannerError ante cualquier fallo."""
    if not sl_plannermap.valid_planner_id(bucket_id):
        raise PlannerError("bad_input")
    return _name_of(client, _BUCKET_ONE_PATH, bucket_id, "name")


def _persist(persist, key, ident):
    """True solo si persist(key, id) devuelve exactamente True; si lanza, no."""
    answer = None
    try:
        answer = persist(key, ident)
    except Exception:
        answer = None
    return answer is True


def _attempt(client, method, path, body, etag=None):
    """(valor, None) o (None, (reason, http_status)): el error se captura aqui y se devuelve como dato."""
    failure = None
    value = None
    try:
        value = client.request(method, path, body, etag=etag)
    except PlannerError as err:
        failure = (err.reason, _status_of(err))
    return value, failure


def _create(client, plan_id, bucket_id, key, task_body, details_body, persist):
    value, failure = _attempt(client, "POST", _TASKS_PATH, task_body)
    if failure is not None:
        reason, status = failure
        # un 409 de un POST de creacion es ambiguo (Graph puede haber creado la tarea): se trata como create_unknown
        known = (reason in _PRE_SEND_FAILURES and reason != "conflict") or (reason == "status" and status is not None and 400 <= status < 500
                                                  and status != 408)
        return _fail(reason if known else "create_unknown", key, "create", None, key, status)
    ident = value.get("id") if type(value) is dict else None
    if not sl_plannermap.valid_planner_id(ident):
        return _fail("create_unknown", key, "create", None, key)
    if not _persist(persist, key, ident):
        return _fail("persist_failed", key, "create", ident, key)
    # Desde aqui la tarea existe y esta en el mapa: cualquier fallo es parcial (creada sin descripcion).
    raw, failure = _attempt(client, "GET", _DETAILS_PATH % ident, None)
    if failure is None:
        if type(raw) is not dict or not _etag_ok(raw.get("@odata.etag")):
            return _fail("bad_response", key, "create", ident, key, None, True)
        _done, failure = _attempt(client, "PATCH", _DETAILS_PATH % ident, details_body, etag=raw["@odata.etag"])
    if failure is not None:
        return _fail(failure[0], key, "create", ident, key, failure[1], True)
    return _ok("created", key, "create", ident)


def _update(client, key, ident, task_body, details_body, etags):
    sent = False
    if task_body is not None:
        _done, failure = _attempt(client, "PATCH", _TASK_PATH % ident, task_body, etag=dict(etags)["task"])
        if failure is not None:
            return _fail(failure[0], key, "update", ident, key, failure[1])
        sent = True
    if details_body is not None:
        _done, failure = _attempt(client, "PATCH", _DETAILS_PATH % ident, details_body, etag=dict(etags)["details"])
        if failure is not None:
            return _fail(failure[0], key, "update", ident, key, failure[1], sent)
    return _ok("updated", key, "update", ident)


def sync_step(client, plan_id, bucket_id, rows, mapping, key, confirm, persist):
    """Una invocacion = como mucho UNA escritura, solo tras confirm(WriteInfo) devolviendo True exacto.
    1 lee (bucket, tareas por id y detalles) y arma la vista; 2 plan_sync; 3 toma la accion de `key`; 4 confirm(info),
    donde info.matches lleva TODOS los emparejados por prefijo y entra en la huella (con los ETag leidos); 5 con True
    exacto, y ANTES de la peticion de escritura, persist(clave, id) por cada emparejado (True exacto o persist_failed con
    op "match", sin mas peticiones); 6 crear (POST, persist(key, id) y detalles) o actualizar (PATCH con If-Match).
    Los emparejados NUNCA se persisten si el plan esta bloqueado, si la respuesta es No o si `key` no tiene accion (status
    "nothing" con "pending_matches"). Un POST con resultado desconocido da create_unknown y no se repite. Un 401, 409 o
    412 detiene el cliente: ninguna peticion mas. Devuelve {"code", "status" o "reason", "key", "op", "id", "failed_key",
    "http_status", "partial", "matched", "pending_matches", "warnings"}; partial verdadero = algo se escribio antes del
    fallo (tarea creada sin descripcion, o tarea actualizada sin detalles). partial falso NO garantiza que no se escribio
    nada: un fallo tras el envio de un PATCH (plazo, conexion cortada) puede haberlo aplicado; releer antes de reintentar.
    Nunca imprime ni lleva texto de Planner."""
    matched = []
    pending = []
    warnings = []
    result = _sync(client, plan_id, bucket_id, rows, mapping, key, confirm, persist, matched, pending, warnings)
    result["matched"] = matched
    result["pending_matches"] = pending
    result["warnings"] = warnings
    return result


def _sync(client, plan_id, bucket_id, rows, mapping, key, confirm, persist, matched, pending, warnings):
    if type(key) is not str:
        return _fail("bad_input")
    data = _evaluate(client, plan_id, bucket_id, rows, mapping)
    warnings.extend(data["warnings"])
    if data["reason"] is not None:
        return _fail(data["reason"], failed_key=data.get("failed_key"), http_status=data.get("http_status"))
    if data["plan"]["blocked"]:
        return _fail("blocked")
    if key in data["skipped"]:
        return _fail("desc_too_big", key, None, None, key)
    built, bad = _safe_infos(plan_id, bucket_id, data)
    if bad is not None:
        return _fail(bad)
    found = [item for item in built if item[0].key == key]
    if not found:
        pending.extend(sorted(data["matches"], key=_number))
        return _ok("nothing", key)
    info, task_body, details_body = found[0]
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
        return _create(client, plan_id, bucket_id, key, task_body, details_body, persist)
    return _update(client, key, info.id, task_body, details_body, info.etags)
