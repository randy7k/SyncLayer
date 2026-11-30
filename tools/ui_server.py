"""Servidor HTTP de la UI local de SyncLayer (Fase 7, T4): controles de seguridad, tabla de rutas y estaticos.

Este modulo es la capa de red. Escucha SOLO en 127.0.0.1 (la direccion esta fija en el codigo: no hay forma de
cambiarla) y aplica los controles S1 a S10 del plan docs/plans/2026-11-30-fase7-ui-local.md (seccion 3.4). Los de
cada peticion (S2 a S6) se evaluan en ese orden y si uno falla no se ejecuta ningun manejador; ademas se rechaza
HTTP/0.9, hay un tope de conexiones simultaneas y un plazo total para leer cada peticion (cabeceras y cuerpo):

  S1 escucha en 127.0.0.1, sin reutilizar el puerto (y SO_EXCLUSIVEADDRUSE en Windows);
  S2 cabecera Host exacta (127.0.0.1:<puerto>; localhost no: resuelve primero a ::1), una sola;
  S3 tabla cerrada de rutas exactas, sin cadena de consulta, solo GET y POST, ninguna ruta de disco sale de la URL
     (los tres estaticos se leen al arrancar de una lista cerrada);
  S4 Origin en /api/ (obligatorio en POST) y Sec-Fetch-Site same-origin si viene;
  S5 token X-SyncLayer-Token (uno por proceso), comparado con hmac.compare_digest;
  S6 cuerpo: application/json exacto, Content-Length entero de 0 a 65536, sin Transfer-Encoding, JSON estricto,
     objeto, claves cerradas por ruta, sin claves repetidas;
  S7 cabeceras de seguridad en TODA respuesta, tambien de error, sin Access-Control-* ni version de Python;
  S8 errores JSON con codigo de lista cerrada; un error no previsto da 500 con solo el nombre de la clase;
  S9 el registro no imprime cabeceras, cuerpos, rutas ni el token;
  S10 un solo trabajo a la vez (409 si hay otro) y los guardados se serializan.

Los manejadores de API de esta task son de relleno (501): T6 y T7 los reemplazan. Solo biblioteca estandar. El codigo
es ASCII.
"""

import hmac
import http.server
import json
import os
import re
import secrets
import socket
import socketserver
import sys
import threading
import time
import io

BIND_HOST = "127.0.0.1"
MAX_BODY = 65536
TOKEN_HEADER = "X-SyncLayer-Token"
SERVER_NAME = "SyncLayer-UI"
JSON_TYPE = "application/json; charset=utf-8"
MAX_CONNECTIONS = 16  # conexiones simultaneas; las sobrantes reciben 503 sin hilo nuevo
REQUEST_DEADLINE = 10.0  # segundos para leer una peticion completa (linea, cabeceras y cuerpo)
WRITE_TIMEOUT = 15.0

STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ui_static")
STATIC_FILES = ("index.html", "app.js", "app.css")
# Ruta exacta -> (archivo de la lista cerrada, tipo de contenido).
STATIC_ROUTES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/app.css": ("app.css", "text/css; charset=utf-8"),
}
# Ruta exacta -> (metodo, claves de cuerpo permitidas). Ninguna clave es una ruta de disco.
API_ROUTES = {
    "/api/state": ("GET", frozenset()),
    "/api/config": ("GET", frozenset()),
    "/api/config/validate": ("POST", frozenset(("level", "aliases", "plans_dir"))),
    "/api/config/save": ("POST", frozenset(("level", "aliases", "plans_dir", "etag", "replace_invalid"))),
    "/api/dryrun": ("POST", frozenset()),
    "/api/report": ("POST", frozenset(("kind", "lang", "since", "until", "all"))),
}

# S7: cabeceras de toda respuesta (plan 3.4).
SECURITY_HEADERS = (
    ("Content-Security-Policy", "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
                                "base-uri 'none'; form-action 'none'; frame-ancestors 'none'"),
    ("X-Content-Type-Options", "nosniff"),
    ("X-Frame-Options", "DENY"),
    ("Referrer-Policy", "no-referrer"),
    ("Cache-Control", "no-store"),
    ("Cross-Origin-Resource-Policy", "same-origin"),
    ("Cross-Origin-Opener-Policy", "same-origin"),
)

# S8: codigos de error de lista cerrada.
ERROR_CODES = ("bad_request", "unauthorized", "forbidden_host", "forbidden_origin", "forbidden", "not_found",
               "method_not_allowed", "busy", "length_required", "payload_too_large", "unsupported_media_type",
               "internal_error", "not_implemented")
_STATUS_CODES = {
    400: "bad_request", 401: "unauthorized", 403: "forbidden", 404: "not_found", 405: "method_not_allowed",
    409: "busy", 411: "length_required", 413: "payload_too_large", 415: "unsupported_media_type",
    500: "internal_error", 501: "not_implemented", 503: "busy",
}
_REASONS = {400: "Bad Request", 401: "Unauthorized", 403: "Forbidden", 404: "Not Found", 405: "Method Not Allowed",
            409: "Conflict", 411: "Length Required", 413: "Payload Too Large", 415: "Unsupported Media Type",
            500: "Internal Server Error", 501: "Not Implemented", 503: "Service Unavailable"}
_KNOWN_METHODS = ("GET", "POST", "HEAD", "PUT", "DELETE", "PATCH", "OPTIONS")
_DIGITS = re.compile(r"[0-9]+\Z")


class ServerConfig(object):
    """Datos fijos del arranque. Las rutas las fija quien lanza el servidor; el navegador nunca las envia."""

    def __init__(self, target=None, claude_dir=None, project_dir=None, port=0):
        if type(port) is not int or port < 0 or port > 65535:
            raise ValueError("puerto invalido")
        self.target = target
        self.claude_dir = claude_dir
        self.project_dir = project_dir
        self.port = port


class _Reject(Exception):
    """Una comprobacion fallo: se responde con este estado y este codigo y no se ejecuta nada mas."""

    def __init__(self, status, code):
        Exception.__init__(self, code)
        self.status = status
        self.code = code


def _bad_constant(name):
    raise ValueError("constante no permitida")


def _no_duplicates(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError("clave repetida")
        out[key] = value
    return out


def _load_static():
    """Lee al arrancar los tres estaticos de la lista cerrada. Despues no se abre ningun archivo por peticion."""
    data = {}
    for name in STATIC_FILES:
        with open(os.path.join(STATIC_DIR, name), "rb") as f:
            data[name] = f.read()
    return data


def _json_bytes(obj):
    # allow_nan falso: NaN e Infinity no son JSON y no deben salir (un manejador que los devuelva da 500).
    return json.dumps(obj, allow_nan=False).encode("ascii")


def _error_bytes(code, extra=None):
    obj = {"ok": False, "error": code}
    if extra is not None:
        obj["exception"] = extra
    return _json_bytes(obj)


class _DeadlineRaw(io.RawIOBase):
    """Lectura cruda del socket con plazo TOTAL: cada recv espera como mucho lo que queda del plazo, asi que una
    cabecera o un cuerpo a goteo no reinicia el reloj."""

    def __init__(self, sock, handler):
        io.RawIOBase.__init__(self)
        self._sock = sock
        self._handler = handler

    def readable(self):
        return True

    def readinto(self, b):
        remaining = self._handler._deadline - time.monotonic()
        if remaining <= 0:
            raise socket.timeout("plazo agotado")
        self._sock.settimeout(remaining)
        return self._sock.recv_into(b)


def run_exclusive(server, func):
    """S10: un solo trabajo a la vez. Con otro en curso, 409 sin ejecutar func."""
    if not server.job_lock.acquire(False):
        return 409, {"ok": False, "error": "busy"}
    try:
        return func()
    finally:
        server.job_lock.release()


def save_exclusive(server, func):
    """S10: los guardados se serializan (comprobar el etag y reemplazar el archivo no son atomicos entre si)."""
    with server.save_lock:
        return func()


def _not_implemented(server, body):
    return 501, {"ok": False, "error": "not_implemented"}


def _default_handlers():
    return {
        "/api/state": _not_implemented,
        "/api/config": _not_implemented,
        "/api/config/validate": _not_implemented,
        "/api/config/save": lambda server, body: save_exclusive(server, lambda: _not_implemented(server, body)),
        "/api/dryrun": lambda server, body: run_exclusive(server, lambda: _not_implemented(server, body)),
        "/api/report": lambda server, body: run_exclusive(server, lambda: _not_implemented(server, body)),
    }


class UIServer(http.server.ThreadingHTTPServer):
    allow_reuse_address = False  # S1: en Windows SO_REUSEADDR deja que otro proceso tome el puerto
    daemon_threads = True

    def server_bind(self):
        if os.name == "nt":
            self.socket.setsockopt(socket.SOL_SOCKET, getattr(socket, "SO_EXCLUSIVEADDRUSE"), 1)
        socketserver.TCPServer.server_bind(self)
        host, port = self.server_address[:2]
        self.server_name = host
        self.server_port = port

    def handle_error(self, request, client_address):
        # S8 y S9: la implementacion base imprime un traceback con rutas y valores; aqui no sale nada.
        return None

    def process_request(self, request, client_address):
        # Tope de conexiones: sin cupo se responde 503 desde el hilo de aceptacion (sin hilo nuevo) y se cierra.
        if not self.slots.acquire(False):
            self._refuse(request)
            return
        try:
            http.server.ThreadingHTTPServer.process_request(self, request, client_address)
        except BaseException:
            self.slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            http.server.ThreadingHTTPServer.process_request_thread(self, request, client_address)
        finally:
            self.slots.release()

    def _refuse(self, request):
        body = _error_bytes("busy")
        lines = ["HTTP/1.1 503 %s" % _REASONS[503]]
        lines.extend("%s: %s" % h for h in SECURITY_HEADERS)
        lines.extend(("Content-Type: " + JSON_TYPE, "Content-Length: %d" % len(body), "Connection: close"))
        try:
            request.settimeout(1)
            request.sendall(("\r\n".join(lines) + "\r\n\r\n").encode("ascii") + body)
        except OSError:
            pass
        self.shutdown_request(request)


class UIHandler(http.server.BaseHTTPRequestHandler):
    server_version = SERVER_NAME
    sys_version = ""
    timeout = WRITE_TIMEOUT  # solo para escribir: la lectura usa el plazo total de _DeadlineRaw
    _deadline = 0.0

    def version_string(self):
        return SERVER_NAME

    def setup(self):
        http.server.BaseHTTPRequestHandler.setup(self)
        self.rfile = io.BufferedReader(_DeadlineRaw(self.connection, self))

    def handle_one_request(self):
        # Plazo total por peticion: marca monotonica al empezar a esperarla (tambien con conexion persistente).
        self._deadline = time.monotonic() + self.server.request_deadline
        http.server.BaseHTTPRequestHandler.handle_one_request(self)

    def parse_request(self):
        # HTTP/0.9 no tiene linea de estado ni cabeceras: se rechaza con 400 antes de leer cabeceras y de S2.
        words = str(self.raw_requestline, "iso-8859-1").rstrip("\r\n").split()
        if len(words) == 2:
            self.requestline = " ".join(words)
            self.request_version = "HTTP/0.9"
            self.send_error(400)
            return False
        if not http.server.BaseHTTPRequestHandler.parse_request(self):
            return False
        if self.request_version == "HTTP/0.9":
            self.send_error(400)
            return False
        return True

    # --- salida ---

    def _write(self, status, body, ctype):
        self.connection.settimeout(WRITE_TIMEOUT)
        self.send_response(status)
        for name, value in SECURITY_HEADERS:
            self.send_header(name, value)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if getattr(self, "command", None) != "HEAD":
            self.wfile.write(body)

    def _write_error(self, status, code, extra=None):
        self._write(status, _error_bytes(code, extra), JSON_TYPE)

    def send_error(self, code, message=None, explain=None):
        # Errores de la capa base (linea de peticion mal formada, etc.): mismas cabeceras y cuerpo JSON fijo.
        self.close_connection = True
        if getattr(self, "request_version", "HTTP/0.9") == "HTTP/0.9":
            self.request_version = "HTTP/1.0"  # en 0.9 la base no envia cabeceras
        self._write_error(code if code in _STATUS_CODES else 400, _STATUS_CODES.get(code, "bad_request"))

    # --- registro (S9) ---

    def log_request(self, code="-", size="-"):
        method = self.command if getattr(self, "command", None) in _KNOWN_METHODS else "-"
        sys.stderr.write("%s %s\n" % (method, code))

    def log_message(self, format, *args):
        return None

    # --- despacho ---

    def do_GET(self):
        self._dispatch()

    do_POST = do_HEAD = do_PUT = do_DELETE = do_PATCH = do_OPTIONS = do_GET

    def _dispatch(self):
        self._body_read = False
        try:
            try:
                status, body, ctype = self._route()
            except _Reject as r:
                status, body, ctype = r.status, _error_bytes(r.code), JSON_TYPE
            except Exception as e:
                status = 500
                body = _error_bytes("internal_error", type(e).__name__)
                ctype = JSON_TYPE
            self._write(status, body, ctype)
            self._drain()
        except OSError:
            self.close_connection = True

    def _drain(self):
        """Mejor esfuerzo: tras un rechazo que no leyo el cuerpo de un POST con Content-Length valido (de 1 a
        MAX_BODY), lo lee y lo descarta para que cerrar con datos sin leer no pierda la respuesta. No promete nada
        mas: con cabeceras raras no lee, y la lectura queda acotada por el plazo total de la peticion."""
        if self.command != "POST" or self._body_read:
            return
        te = self.headers.get_all("Transfer-Encoding")
        cl = self.headers.get_all("Content-Length")
        if te is not None or cl is None or len(cl) != 1 or not _DIGITS.match(cl[0]) or len(cl[0]) > 12:
            return
        n = int(cl[0])
        if 0 < n <= MAX_BODY:
            self.rfile.read(n)

    def _route(self):
        server = self.server
        # S2: Host exacto.
        hosts = self.headers.get_all("Host")
        port = server.server_address[1]
        if hosts is None or len(hosts) != 1 or hosts[0] != "%s:%d" % (BIND_HOST, port):
            raise _Reject(403, "forbidden_host")
        # S3: metodo, consulta y tabla cerrada.
        method = self.command
        if method not in ("GET", "POST"):
            raise _Reject(405, "method_not_allowed")
        # La base normaliza "//x" a "/x" en self.path: se usa el destino tal como llego en la linea de peticion.
        parts = self.requestline.split()
        path = parts[1] if len(parts) >= 2 else self.path
        if "?" in path:
            raise _Reject(404, "not_found")
        if path in STATIC_ROUTES:
            if method != "GET":
                raise _Reject(405, "method_not_allowed")
            name, ctype = STATIC_ROUTES[path]
            return 200, server.static[name], ctype
        if path not in API_ROUTES:
            raise _Reject(404, "not_found")
        want_method, keys = API_ROUTES[path]
        if method != want_method:
            raise _Reject(405, "method_not_allowed")
        # S4: Origin y Sec-Fetch-Site.
        origins = self.headers.get_all("Origin")
        if origins is not None:
            if len(origins) != 1 or origins[0] != "http://%s:%d" % (BIND_HOST, port):
                raise _Reject(403, "forbidden_origin")
        elif method == "POST":
            raise _Reject(403, "forbidden_origin")
        fetch = self.headers.get_all("Sec-Fetch-Site")
        if fetch is not None and (len(fetch) != 1 or fetch[0] != "same-origin"):
            raise _Reject(403, "forbidden_origin")
        # S5: token en cabecera, nunca por URL, cuerpo ni cookie.
        tokens = self.headers.get_all(TOKEN_HEADER)
        if tokens is None or len(tokens) != 1 or not hmac.compare_digest(
                tokens[0].encode("latin-1", "replace"), server.token.encode("ascii")):
            raise _Reject(401, "unauthorized")
        # S6: cuerpo.
        body = None
        if method == "POST":
            body = self._read_body(keys)
        status, obj = self._call(server.handlers[path], body)
        return status, _json_bytes(obj), JSON_TYPE

    def _call(self, handler, body):
        result = handler(self.server, body)
        if type(result) is not tuple or len(result) != 2 or type(result[0]) is not int or type(result[1]) is not dict:
            raise TypeError("resultado de manejador invalido")
        return result

    def _read_body(self, keys):
        if self.headers.get_all("Transfer-Encoding") is not None:
            raise _Reject(400, "bad_request")
        ctypes = self.headers.get_all("Content-Type")
        if ctypes is None or len(ctypes) != 1 or ctypes[0] != "application/json":
            raise _Reject(415, "unsupported_media_type")
        lengths = self.headers.get_all("Content-Length")
        if lengths is None:
            raise _Reject(411, "length_required")
        if len(lengths) != 1 or not _DIGITS.match(lengths[0]):
            raise _Reject(400, "bad_request")
        if len(lengths[0]) > 12 or int(lengths[0]) > MAX_BODY:
            raise _Reject(413, "payload_too_large")
        n = int(lengths[0])
        try:
            raw = self.rfile.read(n) if n else b""
        except OSError:
            raise _Reject(400, "bad_request")
        self._body_read = True
        if len(raw) != n:
            raise _Reject(400, "bad_request")
        try:
            obj = json.loads(raw.decode("utf-8"), object_pairs_hook=_no_duplicates, parse_constant=_bad_constant)
        except (ValueError, RecursionError):
            raise _Reject(400, "bad_request")
        if type(obj) is not dict or not set(obj) <= keys:
            raise _Reject(400, "bad_request")
        return obj


def make_server(config, runner=None, max_connections=MAX_CONNECTIONS, request_deadline=REQUEST_DEADLINE):
    """Devuelve el servidor ya ligado a (127.0.0.1, config.port) pero sin arrancar (serve_forever lo llama quien
    lo usa). server.token es el token de este proceso; server.handlers (ruta -> funcion(server, cuerpo) que devuelve
    (estado, dict)) lo reemplazan T6 y T7; server.runner es el ejecutor de procesos inyectable."""
    static = _load_static()
    server = UIServer((BIND_HOST, config.port), UIHandler)
    server.config = config
    server.runner = runner
    server.token = secrets.token_urlsafe(32)
    server.static = static
    server.slots = threading.BoundedSemaphore(max_connections)
    server.request_deadline = request_deadline
    server.handlers = _default_handlers()
    server.job_lock = threading.Lock()
    server.save_lock = threading.Lock()
    return server
