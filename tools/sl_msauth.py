"""Autenticacion con Microsoft Graph por codigo de dispositivo y cache cifrada del refresh token (tarjeta c33, FR-15).

Solo biblioteca estandar y `ui_config` (escritura atomica de un archivo de datos). Sin MSAL, sin urllib, sin proxy. Una sola puerta
de red, `HttpsTransport.send`, hacia el host fijo `LOGIN_HOST` (puerto 443, TLS por defecto con minimo 1.2, sin registro de claves,
sin redirecciones) y solo POST de formulario a dos plantillas cerradas: `/{tenant}/oauth2/v2.0/devicecode` y `/token`.

Dos pasos separables: `start_login` pide el codigo y devuelve SOLO el codigo de usuario y la URL de verificacion (esta, si esta en
la lista cerrada `VERIFICATION_URLS`); el `device_code` nunca sale: se guarda CIFRADO con DPAPI en `pending.bin`. `poll_login` lo
lee, sondea el token con un tope propio `LOGIN_DEADLINE` (menor que `RUN_TIMEOUT` de synclayer/launcher.py; una prueba lo ata) y,
con exito, guarda SOLO el refresh token cifrado en `token.bin`; el token de acceso vive en memoria (`MsCredentials`, opaca).
`refresh` canjea el refresh token y, si el servicio devuelve uno nuevo, reemplaza la cache ANTES de devolver.

Cache: `%LOCALAPPDATA%\\SyncLayer\\planner\\token.bin` y `pending.bin`, cifrados con DPAPI (ambito del usuario, entropia fija propia)
por `ctypes`, que solo aparece en `_dpapi_protect` y `_dpapi_unprotect`. La proteccion es inyectable (`protector`) para las pruebas.
Fuera de Windows no hay DPAPI: todo camino falla cerrado con `unavailable` y no escribe nada.

Entorno: `_read_env` es la UNICA funcion que mira `os.environ`; lee `SYNCLAYER_PLANNER_TENANT`, `SYNCLAYER_PLANNER_CLIENT_ID`,
`SYNCLAYER_PLANNER_TOKEN_SOURCE` (c38) y `LOCALAPPDATA`. Un valor con otra forma es `bad_config` o `bad_cache_path` sin eco. Nada de este modulo imprime ni registra.

Errores: `MsAuthError(reason)` con `reason` de REASONS y mensaje FIJO sin datos, lanzado fuera de todo `except` (sin `__context__`
con texto del socket, de TLS o del JSON). Ni el refresh token, ni el token de acceso, ni el `device_code` van a un mensaje, repr,
argumento, archivo del proyecto ni salida.
"""

import http.client
import json
import os
import re
import ssl
import stat
import time
from collections import namedtuple

import ui_config

LOGIN_HOST = "login.microsoftonline.com"
SCOPE = "https://graph.microsoft.com/Tasks.ReadWrite offline_access"
VERIFICATION_URLS = ("https://microsoft.com/devicelogin", "https://login.microsoft.com/device")
CONNECT_READ_TIMEOUT = 15
REQUEST_DEADLINE = 30
LOGIN_DEADLINE = 300
TOKEN_RESPONSE_MAX = 64 * 1024
JSON_MAX_DEPTH = 32
INTERVAL_MIN = 5
INTERVAL_MAX = 30
SLOW_DOWN_STEP = 5
CACHE_READ_MAX = 16 * 1024
CODE_MAX_SECONDS = 900

ENV_TENANT = "SYNCLAYER_PLANNER_TENANT"
ENV_CLIENT_ID = "SYNCLAYER_PLANNER_CLIENT_ID"
ENV_LOCALAPPDATA = "LOCALAPPDATA"
# Fuente del token (tarjeta c38, FR-15 f): SOLO esta variable de entorno la elige; ningun archivo del repositorio. Ausente = codigo de
# dispositivo; `azcli` = Azure CLI (conectada en `planner read` y `planner write` desde c43); cualquier otro valor (tambien vacio) no se reconoce y falla cerrado.
ENV_TOKEN_SOURCE = "SYNCLAYER_PLANNER_TOKEN_SOURCE"
SOURCE_DEVICE = "device"
SOURCE_AZCLI = "azcli"
# Tarjeta c43 (A1): el PATH del USUARIO llega al hijo de `planner` SOLO con la fuente `azcli`, bajo este nombre propio (lo pone el lanzador,
# nunca el usuario: el lanzador no reenvia esta variable desde el entorno, la arma el). Se usa SOLO para localizar `az`; no es el PATH del proceso.
ENV_USER_PATH = "SYNCLAYER_PLANNER_USER_PATH"
USER_PATH_MAX = 32767
CACHE_DIRS = ("SyncLayer", "planner")
TOKEN_FILE = "token.bin"
PENDING_FILE = "pending.bin"
DPAPI_ENTROPY = b"SyncLayer.Planner.v1"

_GUID = r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
# El inquilino es SIEMPRE un GUID concreto (nunca `organizations`, `common` ni un dominio): atar el endpoint a un solo inquilino
# reduce el riesgo de que un tercero apruebe el codigo de dispositivo desde otro inquilino.
_TENANT_RE = re.compile(_GUID + r"\Z")
_GUID_RE = re.compile(_GUID + r"\Z")
_USER_CODE_RE = re.compile(r"[A-Za-z0-9]{4,32}\Z")
_TOKEN_RE = re.compile(r"[A-Za-z0-9._~+/=-]{1,8192}\Z")
_DEVICE_RE = re.compile(r"[A-Za-z0-9._~+/=-]{8,8192}\Z")
_FIELD_RE = re.compile(r"[a-z_]{1,32}\Z")
_HIDDEN = "<oculto>"

REASONS = ("bad_config", "unavailable", "bad_cache_path", "cache_link", "cache_unreadable", "cache_write", "login_required",
           "no_pending", "timeout", "connection", "tls", "redirect", "status", "too_big", "bad_json", "bad_response",
           "bad_verification_uri", "declined", "expired", "bad_code", "oauth_error", "login_timeout", "no_refresh_token",
           "pending_mismatch")

_MESSAGES = {
    "bad_config": "la configuracion de Planner (inquilino o identificador de cliente) no tiene la forma esperada",
    "unavailable": "no disponible en esta plataforma",
    "bad_cache_path": "la carpeta de la cache de Planner no es valida",
    "cache_link": "un enlace o junction impide usar la cache de Planner",
    "cache_unreadable": "no se pudo leer la cache de Planner",
    "cache_write": "no se pudo guardar la cache de Planner",
    "login_required": "hace falta iniciar sesion de nuevo: ejecuta el login en tu consola",
    "no_pending": "no hay un inicio de sesion pendiente: pide un codigo nuevo",
    "timeout": "Microsoft no respondio a tiempo",
    "connection": "no se pudo conectar con Microsoft",
    "tls": "la conexion segura con Microsoft fallo",
    "redirect": "Microsoft respondio con una redireccion, que no se sigue",
    "status": "Microsoft respondio con un estado no aceptado",
    "too_big": "la respuesta de Microsoft es demasiado grande",
    "bad_json": "la respuesta de Microsoft no es JSON valido",
    "bad_response": "la respuesta de Microsoft no tiene la forma esperada",
    "bad_verification_uri": "la direccion de verificacion de Microsoft no esta en la lista permitida",
    "declined": "el inicio de sesion fue rechazado",
    "expired": "el codigo de dispositivo caduco: pide uno nuevo",
    "bad_code": "el codigo de dispositivo no es valido: pide uno nuevo",
    "oauth_error": "Microsoft rechazo la peticion de autenticacion",
    "login_timeout": "se agoto el tiempo de espera del inicio de sesion",
    "no_refresh_token": "Microsoft no entrego un token de renovacion",
    "pending_mismatch": "el inicio de sesion pendiente es de otra configuracion: pide un codigo nuevo",
}


class MsAuthError(Exception):
    """Error de autenticacion; `reason` sale de REASONS y el mensaje es fijo, sin datos."""

    def __init__(self, reason):
        if reason not in _MESSAGES:
            reason = "oauth_error"
        self.reason = reason
        Exception.__init__(self, _MESSAGES[reason])

    def __reduce__(self):
        return (MsAuthError, (self.reason,))


# ---------------------------------------------------------------------------------------------------------------------
# Configuracion y credenciales opacas

class MsConfig:
    """Inquilino y identificador de cliente (ni uno ni otro es secreto, pero van fuera del repositorio)."""

    __slots__ = ("tenant", "client_id")

    def __init__(self, tenant, client_id):
        if type(tenant) is not str or _TENANT_RE.match(tenant) is None or type(client_id) is not str \
                or _GUID_RE.match(client_id) is None:
            tenant = client_id = None
            raise MsAuthError("bad_config")
        self.tenant = tenant
        self.client_id = client_id


def _read_env(names):
    """UNICA lectura de os.environ del modulo: {nombre: valor o None} de los nombres pedidos."""
    return dict((name, os.environ.get(name)) for name in names)


def read_config(source=None):
    """MsConfig desde las variables de entorno (o de un Mapping inyectado). Ausente o con otra forma: bad_config, sin eco."""
    env = _read_env((ENV_TENANT, ENV_CLIENT_ID)) if source is None else source
    tenant = env.get(ENV_TENANT) if hasattr(env, "get") else None
    client_id = env.get(ENV_CLIENT_ID) if hasattr(env, "get") else None
    env = None
    return MsConfig(tenant, client_id)


def read_tenant(source=None):
    """El inquilino configurado (GUID en minusculas) o None si ENV_TENANT falta o no es un GUID. Lee SOLO ENV_TENANT (no pide el
    client id: con azcli no hace falta). No lanza, no imprime y nunca repite el valor."""
    env = _read_env((ENV_TENANT,)) if source is None else source
    value = env.get(ENV_TENANT) if hasattr(env, "get") else None
    env = None
    if type(value) is str and _TENANT_RE.match(value) is not None:
        return value.lower()
    return None


def read_token_source(source=None):
    """La fuente del token: SOURCE_DEVICE (variable ausente), SOURCE_AZCLI (valor exacto `azcli`) o None (cualquier otro valor: no se reconoce,
    nunca se repite ni cae a otra fuente). Lee solo ENV_TOKEN_SOURCE (de os.environ o de un Mapping inyectado). No lanza, no imprime."""
    env = _read_env((ENV_TOKEN_SOURCE,)) if source is None else source
    value = env.get(ENV_TOKEN_SOURCE) if hasattr(env, "get") else None
    env = None
    if value is None:
        return SOURCE_DEVICE
    if type(value) is str and value == SOURCE_AZCLI:
        return SOURCE_AZCLI
    return None


def read_user_path(source=None):
    """El PATH del usuario que entrego el lanzador (texto sin NUL, no vacio, de hasta USER_PATH_MAX caracteres) o None si falta o no sirve.
    Lee SOLO ENV_USER_PATH (de os.environ o de un Mapping inyectado). No lanza, no imprime y no cae a otro PATH."""
    env = _read_env((ENV_USER_PATH,)) if source is None else source
    value = env.get(ENV_USER_PATH) if hasattr(env, "get") else None
    env = None
    if type(value) is str and value != "" and "\x00" not in value and len(value) <= USER_PATH_MAX:
        return value
    return None


def default_root(source=None):
    """Valor de LOCALAPPDATA (o del Mapping inyectado); la forma la valida la cache. None si no esta."""
    env = _read_env((ENV_LOCALAPPDATA,)) if source is None else source
    return env.get(ENV_LOCALAPPDATA) if hasattr(env, "get") else None


class MsCredentials:
    """Token de acceso en memoria. No se imprime, formatea, serializa ni copia; solo `bearer_header` lee el valor."""

    __slots__ = ("_token",)

    def __init__(self, token):
        if type(token) is not str or _TOKEN_RE.match(token) is None:
            token = None
            raise MsAuthError("bad_response")
        self._token = token

    def __repr__(self):
        return "MsCredentials(" + _HIDDEN + ")"

    def __str__(self):
        return "MsCredentials(" + _HIDDEN + ")"

    def __format__(self, spec):
        return "MsCredentials(" + _HIDDEN + ")"

    def __reduce__(self):
        raise TypeError("MsCredentials no se puede serializar")

    def __reduce_ex__(self, protocol):
        raise TypeError("MsCredentials no se puede serializar")

    def __getstate__(self):
        raise TypeError("MsCredentials no se puede serializar")

    def __copy__(self):
        raise TypeError("MsCredentials no se puede copiar")

    def __deepcopy__(self, memo):
        raise TypeError("MsCredentials no se puede copiar")


def bearer_header(credentials):
    """Unica funcion que lee el token de acceso: devuelve {Authorization: Bearer ...}."""
    if type(credentials) is not MsCredentials:
        raise MsAuthError("bad_response")
    try:
        token = credentials._token
    except AttributeError:
        token = None
    if type(token) is not str or _TOKEN_RE.match(token) is None:
        token = None
        raise MsAuthError("bad_response")
    return {"Authorization": "Bearer " + token}


# ---------------------------------------------------------------------------------------------------------------------
# Transporte (una sola puerta de red)

_CHUNK = 64 * 1024
_KINDS = ("devicecode", "token")


def _tls_context():
    context = ssl.create_default_context()
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.keylog_filename = None  # SSLKEYLOGFILE filtraria las claves de sesion
    return context


def _default_connection(timeout):
    return http.client.HTTPSConnection(LOGIN_HOST, 443, timeout=timeout, context=_tls_context())


def _classify(method, path):
    """Valida metodo y ruta contra las dos plantillas cerradas y devuelve 'devicecode' o 'token'; otra cosa: bad_response."""
    if method != "POST" or type(path) is not str:
        raise MsAuthError("bad_response")
    parts = path.split("/")
    if len(parts) != 5 or parts[0] != "" or parts[2] != "oauth2" or parts[3] != "v2.0" or parts[4] not in _KINDS \
            or _TENANT_RE.match(parts[1]) is None:
        raise MsAuthError("bad_response")
    return parts[4]


def _positive_int(value):
    return type(value) is int and value > 0


class HttpsTransport:
    """send(method, path, body, headers, timeout, max_bytes, deadline) -> (estado, bytes). `deadline` es un instante del reloj
    `clock` (monotonico, inyectable). Todo error de red sale como MsAuthError con mensaje fijo y sin contexto. `body` y `headers`
    (el cuerpo lleva el device_code o el refresh token) se vacian en un `finally`. Limite residual como el de Trello: la conexion,
    el handshake y las cabeceras gota a gota solo los limita el plazo por operacion; la red de seguridad es el RUN_TIMEOUT."""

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
                raise MsAuthError("bad_response")
            if not _positive_int(max_bytes) or max_bytes > TOKEN_RESPONSE_MAX:
                raise MsAuthError("bad_response")
            if type(body) is not bytes or not isinstance(headers, dict):
                raise MsAuthError("bad_response")
            if self._clock() >= deadline:
                raise MsAuthError("timeout")
            reason = None
            status = 0
            data = b""
            chunks = None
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
                raise MsAuthError(reason)
            return status, data
        finally:
            body = None
            headers = None
            data = None
            chunks = None
            chunk = None
            response = None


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


_UNRESERVED = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._~")


def _quote(text):
    return "".join(c if c in _UNRESERVED else "%%%02X" % ord(c) for c in text)


def _form(fields):
    """[(nombre, valor)] -> cuerpo application/x-www-form-urlencoded (ASCII). Solo texto ASCII; si no, bad_response."""
    parts = []
    try:
        for name, value in fields:
            if type(name) is not str or _FIELD_RE.match(name) is None or type(value) is not str or not value.isascii():
                raise MsAuthError("bad_response")
            parts.append(_quote(name) + "=" + _quote(value))
        return "&".join(parts).encode("ascii")
    finally:
        fields = None
        parts = None
        value = None


def _post(transport, clock, config, kind, fields, until=None):
    """Una peticion POST a una plantilla cerrada. Devuelve (estado, objeto JSON): 200 o 400 con un objeto; una redireccion es
    redirect y cualquier otro estado es status. Los secretos (`fields`, cuerpo, respuesta) se ponen a None en un `finally`: un
    traceback con locales no los muestra."""
    payload = None
    headers = None
    data = None
    value = None
    try:
        if type(config) is not MsConfig:
            raise MsAuthError("bad_config")
        path = "/%s/oauth2/v2.0/%s" % (config.tenant, kind)
        _classify("POST", path)
        payload = _form(fields)
        start = clock()
        deadline = start + REQUEST_DEADLINE
        if until is not None and until < deadline:
            deadline = until
        headers = {"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json",
                   "User-Agent": "SyncLayer"}
        try:
            status, data = transport.send("POST", path, payload, headers, CONNECT_READ_TIMEOUT, TOKEN_RESPONSE_MAX, deadline)
        finally:
            payload = None
            headers = None
        if type(status) is not int:
            raise MsAuthError("bad_response")
        if 300 <= status < 400:
            raise MsAuthError("redirect")
        if status != 200 and status != 400:
            raise MsAuthError("status")
        ok, value = _parse_json(data)
        if not ok:
            raise MsAuthError("bad_json")
        if type(value) is not dict:
            raise MsAuthError("bad_response")
        return status, value
    finally:
        fields = None
        payload = None
        headers = None
        data = None
        value = None


# ---------------------------------------------------------------------------------------------------------------------
# Proteccion DPAPI (los dos unicos usos de ctypes)

def _dpapi_protect(data):
    """Cifra `data` (bytes) con DPAPI, ambito del usuario actual, con la entropia fija. bytes o None si falla. Solo Windows."""
    import ctypes
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    crypt32.CryptProtectData.restype = wintypes.BOOL
    crypt32.CryptProtectData.argtypes = [ctypes.POINTER(Blob), ctypes.c_wchar_p, ctypes.POINTER(Blob), ctypes.c_void_p,
                                         ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(Blob)]
    kernel32.LocalFree.restype = ctypes.c_void_p
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    buf = ctypes.create_string_buffer(data, len(data))
    ent = ctypes.create_string_buffer(DPAPI_ENTROPY, len(DPAPI_ENTROPY))
    blob_in = Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    blob_ent = Blob(len(DPAPI_ENTROPY), ctypes.cast(ent, ctypes.POINTER(ctypes.c_char)))
    blob_out = Blob()
    ok = crypt32.CryptProtectData(ctypes.byref(blob_in), None, ctypes.byref(blob_ent), None, None, 1,
                                  ctypes.byref(blob_out))
    result = None
    try:
        if ok:
            result = ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        # A cero la entrada y la salida de DPAPI (la salida de Unprotect es el texto claro) antes de devolverla al sistema.
        if blob_out.pbData:
            out_ptr = ctypes.cast(blob_out.pbData, ctypes.c_void_p)
            ctypes.memset(out_ptr, 0, blob_out.cbData)
            kernel32.LocalFree(out_ptr)
        ctypes.memset(buf, 0, len(data))
    return result


def _dpapi_unprotect(data):
    """Descifra con DPAPI (misma entropia). bytes o None si no descifra (otro usuario, corrupto). Solo Windows."""
    import ctypes
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    crypt32.CryptUnprotectData.restype = wintypes.BOOL
    crypt32.CryptUnprotectData.argtypes = [ctypes.POINTER(Blob), ctypes.POINTER(ctypes.c_wchar_p), ctypes.POINTER(Blob),
                                           ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(Blob)]
    kernel32.LocalFree.restype = ctypes.c_void_p
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    buf = ctypes.create_string_buffer(data, len(data))
    ent = ctypes.create_string_buffer(DPAPI_ENTROPY, len(DPAPI_ENTROPY))
    blob_in = Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    blob_ent = Blob(len(DPAPI_ENTROPY), ctypes.cast(ent, ctypes.POINTER(ctypes.c_char)))
    blob_out = Blob()
    ok = crypt32.CryptUnprotectData(ctypes.byref(blob_in), None, ctypes.byref(blob_ent), None, None, 1,
                                    ctypes.byref(blob_out))
    result = None
    try:
        if ok:
            result = ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        # A cero la entrada y la salida de DPAPI (la salida de Unprotect es el texto claro) antes de devolverla al sistema.
        if blob_out.pbData:
            out_ptr = ctypes.cast(blob_out.pbData, ctypes.c_void_p)
            ctypes.memset(out_ptr, 0, blob_out.cbData)
            kernel32.LocalFree(out_ptr)
        ctypes.memset(buf, 0, len(data))
    return result


def _real_protector():
    """(protect, unprotect) reales, o None fuera de Windows (sin DPAPI)."""
    if os.name != "nt":
        return None
    return (_dpapi_protect, _dpapi_unprotect)


# ---------------------------------------------------------------------------------------------------------------------
# Cache del refresh token y del inicio de sesion pendiente

_DRIVE_RE = re.compile(r"[A-Za-z]:\Z")


def _split(path):
    drive, rest = os.path.splitdrive(path)
    return drive, [part for part in re.split(r"[\\/]+", rest) if part]


def _dir_kind(path):
    """'dir', 'link', 'missing' o 'bad' (existe y no es una carpeta, o no se pudo mirar)."""
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        return "missing"
    except OSError:
        return "bad"
    if ui_config.is_link(st):
        return "link"
    return "dir" if stat.S_ISDIR(st.st_mode) else "bad"


def _make_folder(path):
    """Unica creacion de carpetas del modulo: una, sin padres."""
    try:
        os.mkdir(path)
    except FileExistsError:
        pass
    except OSError:
        return False
    return True


def _remove_owned(path, expect):
    """Unico borrado del modulo: solo si la identidad sigue siendo la comprobada (`expect`, un lstat tomado antes)."""
    try:
        now = os.lstat(path)
    except OSError:
        return False
    if now.st_ino == 0 or (now.st_ino, now.st_dev, now.st_mtime_ns) != (expect.st_ino, expect.st_dev, expect.st_mtime_ns) \
            or now.st_nlink != 1 \
            or ui_config.is_link(now) or not stat.S_ISREG(now.st_mode):
        return False
    try:
        os.unlink(path)
    except OSError:
        return False
    return True


class TokenCache:
    """Cache cifrada. `root` (inyectable; por defecto LOCALAPPDATA) es la carpeta bajo la que va SyncLayer\\planner; `protector` es
    (protect, unprotect) o None (DPAPI real, solo Windows). Sin proteccion disponible, TODO metodo lanza `unavailable` antes de
    tocar el disco. Nunca se acepta una ruta de un argumento del usuario ni del cwd."""

    def __init__(self, root=None, protector=None):
        self._root = root
        self._protector = protector

    def _prot(self):
        prot = self._protector if self._protector is not None else _real_protector()
        if prot is None:
            raise MsAuthError("unavailable")
        return prot

    def _root_ok(self):
        root = self._root if self._root is not None else default_root()
        if type(root) is not str or not root or "\0" in root or not os.path.isabs(root) or root.startswith(("\\\\", "//")):
            raise MsAuthError("bad_cache_path")
        drive, parts = _split(root)
        # En Windows la unidad debe ser `X:` exacta: UNC, `\\?\`, `\\.\` y separadores mezclados (`\/srv/rec`) no lo son.
        if os.name == "nt":
            drive_bad = _DRIVE_RE.match(drive) is None
        else:
            drive_bad = bool(drive)
        if drive_bad or not parts or any(part in (".", "..") for part in parts):
            raise MsAuthError("bad_cache_path")
        return root

    def _chain_state(self, root, create):
        """Estado de la cadena desde la unidad hasta planner: 'ok', 'absent' (falta algo y no se crea), 'link' o 'bad'."""
        drive, parts = _split(root)
        current = drive + os.sep
        for part in parts:
            current = os.path.join(current, part)
            kind = _dir_kind(current)
            if kind != "dir":
                return kind if kind != "missing" else "bad"
        for part in CACHE_DIRS:
            current = os.path.join(current, part)
            kind = _dir_kind(current)
            if kind == "missing" and create and _make_folder(current):
                kind = _dir_kind(current)
            if kind == "missing":
                return "absent"
            if kind != "dir":
                return kind
        return "ok"

    def _folder(self, create):
        """Ruta de la carpeta de la cache, o None si no existe (y create es falso). Rechaza enlaces en toda la cadena."""
        root = self._root_ok()
        state = self._chain_state(root, create)
        if state == "link":
            raise MsAuthError("cache_link")
        if state == "bad":
            raise MsAuthError("bad_cache_path")
        if state == "absent":
            return None
        return os.path.join(root, *CACHE_DIRS)

    def _chain_clean(self):
        """Para el `check` de la escritura: la cadena sigue siendo real. Nunca lanza."""
        failure = None
        clean = False
        try:
            clean = self._chain_state(self._root_ok(), False) == "ok"
        except MsAuthError:
            failure = True
        return clean and failure is None

    def _put(self, name, plain):
        blob = None
        try:
            protect = self._prot()[0]
            blob = protect(plain)
            plain = None
            if type(blob) is not bytes or not blob or len(blob) > CACHE_READ_MAX:
                raise MsAuthError("cache_write")
            folder = self._folder(True)
            if folder is None:
                raise MsAuthError("cache_write")
            failure = None
            try:
                ui_config.write_data_file(folder, name, blob, self._chain_clean)
            except ui_config.ConfigError as err:
                failure = "cache_link" if err.reason == "link" else "cache_write"
            if failure is not None:
                raise MsAuthError(failure)
        finally:
            plain = None
            blob = None

    def _get(self, name):
        """Texto claro del archivo, None si no existe, o False si no descifra."""
        return self._get_seen(name)[0]

    def _get_seen(self, name):
        """(texto claro o None o False, lstat del archivo leido o None)."""
        unprotect = self._prot()[1]
        folder = self._folder(False)
        if folder is None:
            return None, None
        path = os.path.join(folder, name)
        try:
            st = os.lstat(path)
        except FileNotFoundError:
            return None, None
        except OSError:
            st = None
        if st is None:
            raise MsAuthError("cache_unreadable")
        if ui_config.is_link(st):
            raise MsAuthError("cache_link")
        if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1:
            raise MsAuthError("cache_unreadable")
        state, raw, _trace = ui_config.read_bounded_file(path, expect=st, max_bytes=CACHE_READ_MAX)
        if state is not None or raw is None or len(raw) > CACHE_READ_MAX:
            raise MsAuthError("cache_unreadable")
        plain = unprotect(raw)
        if type(plain) is not bytes:
            return False, st
        return plain, st

    def write_refresh(self, refresh_token):
        try:
            if type(refresh_token) is not str or _TOKEN_RE.match(refresh_token) is None:
                raise MsAuthError("bad_response")
            self._put(TOKEN_FILE,
                      json.dumps({"v": 1, "refresh_token": refresh_token}, separators=(",", ":")).encode("ascii"))
        finally:
            refresh_token = None

    def read_refresh(self):
        """El refresh token, o login_required si falta, no descifra o no tiene la forma esperada."""
        plain = None
        value = None
        token = None
        try:
            plain = self._get(TOKEN_FILE)
            if plain:
                ok, value = _parse_json(plain)
                if ok and type(value) is dict and value.get("v") == 1 and set(value) == {"v", "refresh_token"} \
                        and type(value["refresh_token"]) is str and _TOKEN_RE.match(value["refresh_token"]) is not None:
                    token = value["refresh_token"]
            if token is None:
                raise MsAuthError("login_required")
            return token
        finally:
            plain = None
            value = None
            token = None

    def write_pending(self, device_code, expires_at, interval, tenant, client_id):
        """Guarda el inicio pendiente atado al inquilino y al cliente con que se pidio el codigo."""
        body = None
        try:
            if type(device_code) is not str or _DEVICE_RE.match(device_code) is None or type(expires_at) is not int \
                    or type(interval) is not int or type(tenant) is not str or _TENANT_RE.match(tenant) is None \
                    or type(client_id) is not str or _GUID_RE.match(client_id) is None:
                raise MsAuthError("bad_response")
            body = {"v": 1, "device_code": device_code, "expires_at": expires_at, "interval": interval,
                    "tenant": tenant.lower(), "client_id": client_id.lower()}
            self._put(PENDING_FILE, json.dumps(body, separators=(",", ":")).encode("ascii"))
        finally:
            device_code = None
            body = None

    def read_pending(self):
        """{device_code, expires_at, interval, tenant, client_id} del inicio pendiente; no_pending si no hay; login_required si
        no descifra o no tiene la forma esperada."""
        return self.read_pending_seen()[0]

    def read_pending_seen(self):
        """Como `read_pending`, pero devuelve (pendiente, lstat del archivo leido): `poll_login` borra solo ese archivo."""
        plain = None
        value = None
        pending = None
        try:
            plain, seen = self._get_seen(PENDING_FILE)
            if plain is None:
                raise MsAuthError("no_pending")
            if plain:
                ok, value = _parse_json(plain)
                if ok and type(value) is dict and value.get("v") == 1 \
                        and set(value) == {"v", "device_code", "expires_at", "interval", "tenant", "client_id"} \
                        and type(value["device_code"]) is str and _DEVICE_RE.match(value["device_code"]) is not None \
                        and type(value["expires_at"]) is int and type(value["interval"]) is int \
                        and type(value["tenant"]) is str and _TENANT_RE.match(value["tenant"]) is not None \
                        and type(value["client_id"]) is str and _GUID_RE.match(value["client_id"]) is not None:
                    pending = {"device_code": value["device_code"], "expires_at": value["expires_at"],
                               "interval": value["interval"], "tenant": value["tenant"].lower(),
                               "client_id": value["client_id"].lower()}
            if pending is None:
                raise MsAuthError("login_required")
            return pending, seen
        finally:
            plain = None
            value = None
            pending = None

    def _remove(self, name, expect=None):
        folder = self._folder(False)
        if folder is None:
            return False
        path = os.path.join(folder, name)
        try:
            st = os.lstat(path)
        except OSError:
            return False
        if ui_config.is_link(st) or not stat.S_ISREG(st.st_mode) or st.st_nlink != 1 or st.st_ino == 0:
            return False
        return _remove_owned(path, st if expect is None else expect)

    def clear_pending(self, expect=None):
        """Borra pending.bin si es un archivo propio. Con `expect` (el lstat tomado al leerlo) solo si sigue siendo ese mismo
        archivo. True si lo borro."""
        self._prot()
        return self._remove(PENDING_FILE, expect)

    def logout(self):
        """Borra SOLO token.bin y pending.bin (identidad comprobada). No revoca el token en el servicio. Tupla de lo borrado."""
        self._prot()
        return tuple(name for name in (TOKEN_FILE, PENDING_FILE) if self._remove(name))


# ---------------------------------------------------------------------------------------------------------------------
# Flujo: paso 1, paso 2 y renovacion

def _quiet_clear(cache, expect=None):
    """Borra el pendiente sin que un fallo del borrado tape el desenlace real del flujo."""
    try:
        cache.clear_pending(expect)
    except MsAuthError:
        pass


# Finales de `poll_login` que CONSERVAN pending.bin (el codigo sigue vigente): plazo propio y fallos transitorios de red o 5xx/429.
_KEEP_PENDING = frozenset(("login_timeout", "timeout", "connection", "tls", "status"))

LoginStart = namedtuple("LoginStart", "user_code verification_uri")


def _int_field(value, low, high):
    return type(value) is int and low <= value <= high


def _oauth_reason(obj):
    """Codigo de error OAuth del cuerpo de un 400 -> motivo. 'pending' y 'slow' son internos del sondeo."""
    code = obj.get("error")
    if type(code) is not str:
        return None
    return {"authorization_pending": "pending", "slow_down": "slow", "authorization_declined": "declined",
            "expired_token": "expired", "bad_verification_code": "bad_code"}.get(code, "oauth_error")


def start_login(config, cache, transport=None, clock=time.monotonic, wall=time.time):
    """PASO 1: pide el codigo de dispositivo. Devuelve LoginStart(user_code, verification_uri) y nada mas; el device_code se guarda
    cifrado (pending.bin, atado al inquilino y al cliente) y nunca sale. Sin DPAPI: unavailable antes de pedir nada. Antes de la
    red valida la carpeta de la cache (raiz, cadena sin enlaces) y borra el pendiente anterior. Una URL fuera de la lista:
    bad_verification_uri (no se devuelve ni se guarda nada)."""
    cache._prot()
    if type(config) is not MsConfig:
        raise MsAuthError("bad_config")
    if cache._folder(True) is None:
        raise MsAuthError("cache_write")
    _quiet_clear(cache)
    net = HttpsTransport(clock=clock) if transport is None else transport
    obj = None
    device_code = None
    try:
        status, obj = _post(net, clock, config, "devicecode", [("client_id", config.client_id), ("scope", SCOPE)])
        if status != 200:
            raise MsAuthError("oauth_error")
        user_code = obj.get("user_code")
        device_code = obj.get("device_code")
        uri = obj.get("verification_uri")
        expires_in = obj.get("expires_in")
        interval = obj.get("interval", INTERVAL_MIN)
        if type(user_code) is not str or _USER_CODE_RE.match(user_code) is None:
            raise MsAuthError("bad_response")
        if type(device_code) is not str or _DEVICE_RE.match(device_code) is None:
            raise MsAuthError("bad_response")
        if not _int_field(expires_in, 1, 86400) or not _int_field(interval, 0, 3600):
            raise MsAuthError("bad_response")
        if type(uri) is not str or uri not in VERIFICATION_URLS:
            raise MsAuthError("bad_verification_uri")
        wait = min(max(interval, INTERVAL_MIN), INTERVAL_MAX)
        cache.write_pending(device_code, int(wall()) + min(expires_in, CODE_MAX_SECONDS), wait, config.tenant,
                            config.client_id)
        return LoginStart(user_code, uri)
    finally:
        obj = None
        device_code = None


def _poll_token(config, net, cache, pending, clock, sleep, wall):
    """Cuerpo del sondeo de `poll_login`: devuelve MsCredentials o lanza MsAuthError. Los secretos se ponen a None en `finally`."""
    fields = None
    obj = None
    access = None
    refresh_token = None
    try:
        if pending["tenant"] != config.tenant.lower() or pending["client_id"] != config.client_id.lower():
            raise MsAuthError("pending_mismatch")
        remaining = pending["expires_at"] - int(wall())
        if remaining <= 0:
            raise MsAuthError("expired")
        begin = clock()
        deadline = begin + min(LOGIN_DEADLINE, remaining)
        interval = min(max(pending["interval"], INTERVAL_MIN), INTERVAL_MAX)
        while True:
            left = deadline - clock()
            if left <= 0:
                raise MsAuthError("login_timeout")
            sleep(min(interval, left))
            if clock() >= deadline:
                raise MsAuthError("login_timeout")
            fields = [("client_id", config.client_id), ("grant_type", "urn:ietf:params:oauth:grant-type:device_code"),
                      ("device_code", pending["device_code"])]
            post_failure = None
            try:
                status, obj = _post(net, clock, config, "token", fields, until=deadline)
            except MsAuthError as err:
                post_failure = err.reason
            if post_failure is not None:
                # Un timeout que cruza el plazo propio del sondeo es login_timeout (conserva el pendiente), no un fallo de red.
                if post_failure == "timeout" and clock() >= deadline:
                    post_failure = "login_timeout"
                raise MsAuthError(post_failure)
            fields = None
            if status == 200:
                access = obj.get("access_token")
                refresh_token = obj.get("refresh_token")
                if type(access) is not str or _TOKEN_RE.match(access) is None:
                    raise MsAuthError("bad_response")
                if refresh_token is None:
                    raise MsAuthError("no_refresh_token")
                if type(refresh_token) is not str or _TOKEN_RE.match(refresh_token) is None:
                    raise MsAuthError("bad_response")
                cache.write_refresh(refresh_token)
                return MsCredentials(access)
            reason = _oauth_reason(obj)
            obj = None
            if reason is None:
                raise MsAuthError("bad_response")
            if reason == "slow":
                interval += SLOW_DOWN_STEP
            elif reason != "pending":
                raise MsAuthError(reason)
    finally:
        fields = None
        obj = None
        access = None
        refresh_token = None
        pending = None


def poll_login(config, cache, transport=None, clock=time.monotonic, sleep=time.sleep, wall=time.time):
    """PASO 2: sondea el token con el device_code guardado. Exige que el inquilino y el cliente guardados coincidan con la
    configuracion actual (si no, pending_mismatch). Respeta `interval` (5 a 30 s), `slow_down` suma 5 s y `LOGIN_DEADLINE` (reloj
    y sleep inyectables) corta el sondeo con login_timeout. Con exito guarda SOLO el refresh token cifrado y devuelve
    MsCredentials. El pendiente se borra ante CUALQUIER final (exito, 200 defectuoso, error de OAuth, expirado, otra
    configuracion, fallo de la cache) salvo los transitorios (`_KEEP_PENDING`: login_timeout, timeout, connection, tls, status) y
    una interrupcion (Ctrl+C), que lo conservan para repetir el sondeo mientras el codigo siga vigente. El borrado ata la
    identidad del archivo leido: si otra consola ya escribio un pendiente nuevo, no se toca."""
    cache._prot()
    if type(config) is not MsConfig:
        raise MsAuthError("bad_config")
    net = HttpsTransport(clock=clock) if transport is None else transport
    pending, seen = cache.read_pending_seen()
    failure = None
    credentials = None
    finished = False
    try:
        try:
            credentials = _poll_token(config, net, cache, pending, clock, sleep, wall)
        except MsAuthError as err:
            failure = err.reason
        finished = True
    finally:
        pending = None
        if finished and failure not in _KEEP_PENDING:
            _quiet_clear(cache, seen)
    if failure is not None:
        raise MsAuthError(failure)
    return credentials


def refresh(config, cache, transport=None, clock=time.monotonic):
    """Canjea el refresh token guardado por un token de acceso en memoria. Si el servicio devuelve un refresh token nuevo,
    reemplaza la cache (atomico) ANTES de devolver. invalid_grant y parecidos: login_required."""
    cache._prot()
    if type(config) is not MsConfig:
        raise MsAuthError("bad_config")
    net = HttpsTransport(clock=clock) if transport is None else transport
    fields = None
    obj = None
    old = None
    access = None
    new = None
    try:
        old = cache.read_refresh()
        fields = [("client_id", config.client_id), ("grant_type", "refresh_token"), ("refresh_token", old), ("scope", SCOPE)]
        old = None
        status, obj = _post(net, clock, config, "token", fields)
        fields = None
        if status != 200:
            code = obj.get("error")
            if code in ("invalid_grant", "interaction_required", "consent_required"):
                raise MsAuthError("login_required")
            raise MsAuthError("oauth_error")
        access = obj.get("access_token")
        new = obj.get("refresh_token")
        if type(access) is not str or _TOKEN_RE.match(access) is None:
            raise MsAuthError("bad_response")
        if new is not None:
            if type(new) is not str or _TOKEN_RE.match(new) is None:
                raise MsAuthError("bad_response")
            cache.write_refresh(new)
            new = None
        return MsCredentials(access)
    finally:
        fields = None
        obj = None
        old = None
        access = None
        new = None


def logout(cache):
    """Borra la cache local (token.bin y pending.bin). No revoca el token en el servicio."""
    return cache.logout()
