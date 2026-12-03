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

Los manejadores de configuracion (T6: /api/state, /api/config, /api/config/validate y /api/config/save) y los de
trabajos (T7: /api/dryrun y /api/report, ver "T7: API de ensayo y de reporte" mas abajo) son reales. Solo biblioteca
estandar. El codigo es ASCII.

Limites de T5/T6: el servidor usa daemon_threads=True, asi que si se cierra durante un guardado puede quedar un
`.synclayer-config.json.<hex>.tmp` en --target. El manifiesto de instalacion se lee al arrancar y se recarga en cada
guardado (dentro del candado); entre esa lectura y la de write_config queda una ventana, y si el manifiesto cambia
ahi el guardado puede dar 400 config_serialize sin `problems`.

Arranque (Fase 7, T5; plan 3.2): python -B tools/ui_server.py [--target DIR] [--allow-user-dir] [--claude-dir DIR]
[--project-dir DIR] [--port N] [--open] [--show-paths]. No existe opcion para elegir la direccion: siempre 127.0.0.1.
--port es 0 (lo elige el sistema) o de 1024 a 65535. Sin --target se crea una carpeta temporal nueva (prefijo
synclayer-ui-) que se borra al cerrar SOLO si lo unico que contiene es lo que creo esta sesion (synclayer-config.json
y sus temporales propios; nunca de forma recursiva). Con --target, check_target se evalua ANTES de abrir el puerto.
Se imprime una vez la URL http://127.0.0.1:<puerto>/#t=<token> y el tipo de destino; la consola no imprime rutas sin
--show-paths. Con --open la URL (con el token) se pasa al navegador y puede quedar visible en su linea de comandos o
en su historial para los administradores de la maquina; sin --open nunca se abre nada. Solo en Windows abre con
webbrowser.WindowsDefault().open(url), instanciado directamente: no consulta la variable BROWSER ni el registro de
navegadores ni webbrowser.get(), y no prueba otros navegadores; fuera de Windows --open no abre nada,
imprime un aviso fijo y el servidor sigue. Codigos de salida: 0 al cerrar, 1 entorno (carpeta, carpeta de usuario sin
permiso, puerto ocupado, error no previsto: solo el nombre de la clase), 2 uso incorrecto, 130 con Ctrl+C (un segundo Ctrl+C durante el cierre no salta la limpieza). Un proceso matado (kill, cierre de la
consola) no ejecuta la limpieza y deja la carpeta temporal synclayer-ui-*. main() y el arranque no ejecutan ningun
trabajo (solo lo hacen los manejadores de T7). Windows PowerShell se busca por su ruta fija del sistema, nunca por PATH.
"""

import argparse
import hmac
import http.server
import json
import ntpath
import os
import re
import secrets
import socket
import socketserver
import stat
import sys
import tempfile
import threading
import time
import webbrowser
import io

import ui_config
from ui_jobs import (DRYRUN_TIMEOUT, MAX_STREAM_BYTES, REPORT_TIMEOUT, JobArgError, JobResult, build_dryrun_argv,
                     build_report_argv, run_job)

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
               "internal_error", "not_implemented",
               # T6 (API de configuracion): invalid_config lleva ademas "problems" [[campo, motivo], ...]; el resto
               # son los motivos de ui_config.ConfigError (CONFIG_ERROR_CODES), siempre sin texto ni rutas.
               "invalid_config", "conflict", "invalid_file", "config_serialize", "config_target", "config_link",
               "config_not_file", "config_unreadable", "config_hardlink", "config_tmp_create", "config_write",
               "config_replace", "config_changed", "config_manifest", "config_bad_argument",
               # T7 (API de ensayo y reporte): todos de codigo fijo, sin texto, rutas ni valores recibidos.
               "panel_disabled", "invalid_claude_dir", "invalid_project_dir", "invalid_path", "bad_kind", "bad_lang",
               "bad_date", "bad_all", "bad_window", "job_timeout", "job_hung", "job_hung_busy", "output_truncated",
               "job_failed")
# T6: motivo de ui_config.ConfigError (ERROR_REASONS) -> (estado HTTP, codigo). Por clave: nunca se imprime str(exc).
CONFIG_ERROR_CODES = {
    "serialize": (400, "config_serialize"),
    "target": (409, "config_target"),
    "link": (409, "config_link"),
    "not_file": (409, "config_not_file"),
    "unreadable": (500, "config_unreadable"),
    "hardlink": (409, "config_hardlink"),
    "conflict": (409, "conflict"),
    "invalid_file": (409, "invalid_file"),
    "tmp_create": (500, "config_tmp_create"),
    "write": (500, "config_write"),
    "replace": (500, "config_replace"),
    "changed": (409, "config_changed"),
    "manifest": (500, "config_manifest"),
    "bad_argument": (400, "config_bad_argument"),
}
# T6: tipo de destino tal como lo ve la pagina (lista cerrada; TARGET_KINDS son los textos de consola, en el mismo orden).
API_TARGET_KINDS = ("temporary", "given", "user_dir")
API_PANEL_KEYS = ("dryrun", "report_global", "report_project")

# T7: trabajos (plan 3.7). JOB_MARGIN es lo que espera el servidor por encima del plazo de run_job: run_job mata el
# arbol de procesos y despues espera hasta 3 veces 5 s (proc.wait y dos hilos lectores), asi que 20 s cubren su peor caso
# normal. Si el hilo de un trabajo no vuelve (504 job_hung, p. ej. stream.close bloqueado por un nieto fuera del Job de
# run_job) el candado queda tomado hasta que ESE HILO termine o se reinicie el servidor: no se recupera por tiempo,
# porque criterio del plan es que nunca haya dos procesos hijos a la vez. Mientras tanto, 409 job_hung_busy.
JOB_MARGIN = 20.0
# Tope por flujo (en caracteres) del texto que viaja en la respuesta; el proceso puede producir hasta 16 MiB por flujo.
RESPONSE_TEXT_CAP = 512 * 1024
# Variables de entorno que SI llegan a los procesos hijos (valor tal cual). Nunca PYTHONPATH, PYTHONHOME, PSModulePath,
# BROWSER ni nada que no este en esta lista cerrada. PATH no se hereda: se arma aparte (solo carpetas del sistema).
JOB_ENV_NAMES = ("SystemRoot", "SystemDrive", "windir", "TEMP", "TMP", "TMPDIR", "HOME", "USERPROFILE", "HOMEDRIVE",
                 "HOMEPATH", "APPDATA", "LOCALAPPDATA", "ProgramData", "ProgramFiles", "ProgramFiles(x86)",
                 "ProgramW6432", "COMPUTERNAME", "USERNAME", "USERDOMAIN", "PROCESSOR_ARCHITECTURE",
                 "NUMBER_OF_PROCESSORS", "OS", "PATHEXT", "LANG", "LC_ALL")
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INSTALL_SCRIPT = os.path.join(REPO_ROOT, "install.ps1")
REPORT_SCRIPT = os.path.join(REPO_ROOT, "tools", "usage_report.py")
# Motivo de ui_jobs.JobArgError -> (estado HTTP, codigo). Por clave: nunca se imprime str(exc).
JOB_ARG_ERRORS = {
    "kind": (400, "bad_kind"), "lang": (400, "bad_lang"), "date": (400, "bad_date"), "all": (400, "bad_all"),
    "window": (400, "bad_window"), "path": (409, "invalid_path"), "project_dir": (409, "invalid_path"),
}
DIR_PROBLEMS = ("bad_path", "unc", "missing", "link", "not_dir")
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

    def __init__(self, target=None, claude_dir=None, project_dir=None, port=0, powershell=None, panels=None,
                 target_kind="given"):
        if type(port) is not int or port < 0 or port > 65535:
            raise ValueError("puerto invalido")
        if target_kind not in API_TARGET_KINDS:
            raise ValueError("configuracion invalida")
        self.target_kind = target_kind  # T6: lo muestra GET /api/state (temporary, given o user_dir)
        self.target = target
        self.claude_dir = claude_dir
        self.project_dir = project_dir
        self.port = port
        self.powershell = powershell  # ruta fija de PowerShell o None (T7 la usa; T5 solo la resuelve)
        self.panels = panels  # {"dryrun"|"report_global"|"report_project": {"enabled": bool, "reason": str|None}}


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


def _job_acquire(server):
    """Toma el candado de trabajos sin esperar. Si esta tomado por un trabajo ABANDONADO (su hilo no volvio a tiempo,
    ver run_exclusive) y ese hilo YA TERMINO, lo recupera; con el hilo vivo nunca (no hay recuperacion por tiempo).
    Verdadero si quedo tomado. Todo bajo job_meta: con varias recuperaciones a la vez solo una toma el candado."""
    with server.job_meta:
        if server.job_lock.acquire(False):
            return True
        thread = server.job_abandoned
        if thread is None or thread.is_alive():
            return False
        server.job_abandoned = None
        server.job_lock.release()
        return server.job_lock.acquire(False)


def _job_busy_code(server):
    """Codigo del 409 cuando el candado esta tomado: job_hung_busy si lo tiene un hilo abandonado, busy si no."""
    with server.job_meta:
        return "busy" if server.job_abandoned is None else "job_hung_busy"


def run_exclusive(server, func, wait=None):
    """S10: un solo trabajo a la vez. Con otro en curso, 409 sin ejecutar func. Con `wait` (segundos; lo usan todas las
    rutas reales), func corre en un hilo aparte y la peticion espera con join(wait): no depende de que func vuelva. Si
    vence, responde 504 job_hung, abandona el hilo y DEJA EL CANDADO TOMADO: nunca dos procesos hijos a la vez. Si
    run_job no vuelve (stream.close bloqueado por un nieto fuera del Job) el candado queda tomado hasta que ese hilo
    termine o se reinicie el servidor; no hay recuperacion por tiempo y las peticiones siguientes dan 409 job_hung_busy.
    En cualquier otro caso (resultado, excepcion, BaseException del hilo) el candado se libera siempre.
    La rama sin `wait` (func en el hilo de la peticion, sin abandono) es SOLO PARA PRUEBAS: ninguna ruta real la usa."""
    if wait is None:
        if not server.job_lock.acquire(False):
            return 409, {"ok": False, "error": "busy"}
        try:
            return func()
        finally:
            server.job_lock.release()
    if not _job_acquire(server):
        return 409, {"ok": False, "error": _job_busy_code(server)}
    abandoned = False
    try:
        box = {}

        def work():
            try:
                box["result"] = func()
            except BaseException:  # el hilo no imprime el traceback (S9): el motivo es un codigo fijo
                box["failed"] = True

        thread = threading.Thread(target=work, daemon=True)
        thread.start()
        thread.join(wait)
        if thread.is_alive():
            with server.job_meta:
                server.job_abandoned = thread
            abandoned = True
            return 504, {"ok": False, "error": "job_hung"}
        if "result" in box:
            return box["result"]
        return 500, {"ok": False, "error": "job_failed"}
    finally:
        if not abandoned:
            server.job_lock.release()


def save_exclusive(server, func):
    """S10: los guardados se serializan (comprobar el etag y reemplazar el archivo no son atomicos entre si)."""
    with server.save_lock:
        return func()


# --- T6: API de configuracion (plan 3.5 y 3.6) ---
# Contrato de los manejadores: handlers[ruta](server, cuerpo_dict_o_None) -> (estado, dict). El destino es SIEMPRE
# server.config.target (el que dejo check_target al arrancar): ningun cuerpo trae una ruta (las claves de ruta ya son
# claves desconocidas, 400, en S6). Ninguna respuesta repite un valor recibido: los problemas son [campo, motivo] de
# lista cerrada y los errores, codigos fijos. Los manejadores no lanzan ni formatean excepciones: el motivo de un
# ConfigError se traduce por clave (CONFIG_ERROR_CODES).

def _load_manifest():
    """(roles, rutas) de ui_config.read_manifest o None ante cualquier fallo (sin texto, sin contexto)."""
    try:
        roles, paths = ui_config.read_manifest()
        return tuple(roles), tuple(paths)
    except Exception:
        return None


def _manifest(server):
    """Los dos datos de read_manifest, leidos una vez (al arrancar); si fallo entonces se reintenta aqui."""
    if server.manifest is None:
        server.manifest = _load_manifest()
    return server.manifest


def _error(status, code, problems=None):
    obj = {"ok": False, "error": code}
    if problems is not None:
        obj["problems"] = [[field, reason] for field, reason in problems]
    return status, obj


def _config_error(reason):
    status, code = CONFIG_ERROR_CODES.get(reason, CONFIG_ERROR_CODES["bad_argument"])
    return _error(status, code)


def _has_surrogate(text):
    return any(0xD800 <= ord(ch) <= 0xDFFF for ch in text)


def _config_data(body):
    """Los campos de configuracion del cuerpo (S6 ya cerro las claves). Un dict plano nuevo."""
    return dict((key, body[key]) for key in ui_config.KEYS if key in body)


def _api_state(server, body):
    manifest = _manifest(server)
    if manifest is None:
        return _config_error("manifest")
    config = server.config
    panels = config.panels if isinstance(config.panels, dict) else {}
    out = {}
    for key in API_PANEL_KEYS:
        state = panels.get(key)
        if isinstance(state, dict):
            reason = state.get("reason")
            out[key] = {"enabled": state.get("enabled") is True, "reason": reason if type(reason) is str else None}
        else:
            out[key] = {"enabled": False, "reason": None}
    # La ruta del destino sale siempre (plan 3.5 y 3.8); --show-paths solo gobierna la consola.
    target = {"kind": config.target_kind, "path": config.target}
    return 200, {"ok": True, "target": target, "roles": list(manifest[0]),
                 "defaults": {"level": ui_config.DEFAULT_LEVEL, "plans_dir": ui_config.PLANS_DIR_DEFAULT},
                 "panels": out}


def _api_config(server, body):
    if _manifest(server) is None:
        return _config_error("manifest")
    try:
        read = ui_config.read_config(server.config.target)
    except ui_config.ConfigError as exc:
        return _config_error(exc.reason)
    data = read.data if read.status != "invalido" else None
    return 200, {"ok": True, "status": read.status, "data": data, "reason": read.reason,
                 "problems": [[field, reason] for field, reason in read.problems], "etag": read.etag}


def _api_validate(server, body):
    # Relee el manifiesto como _save, para que validate y save validen contra el mismo y no diverjan.
    manifest = _load_manifest()
    if manifest is None:
        return _config_error("manifest")
    server.manifest = manifest
    problems = ui_config.validate_config(_config_data(body), manifest[0], manifest[1])
    if problems:
        return _error(400, "invalid_config", problems)
    return 200, {"ok": True, "problems": []}


def _save(server, body):
    etag = body.get("etag")
    replace = body.get("replace_invalid", False)
    if type(etag) is not str or _has_surrogate(etag) or type(replace) is not bool:
        return _error(400, "bad_request")
    # Se recarga el manifiesto (dentro del candado, ver _api_save) para validar contra el mismo que releera
    # write_config; el cache de arranque puede haber quedado viejo si el manifiesto cambio con el servidor en marcha.
    manifest = _load_manifest()
    if manifest is None:
        return _config_error("manifest")
    server.manifest = manifest
    data = _config_data(body)
    problems = ui_config.validate_config(data, manifest[0], manifest[1])
    if problems:
        return _error(400, "invalid_config", problems)
    try:
        new_etag = ui_config.write_config(server.config.target, data, etag, replace)
    except ui_config.ConfigError as exc:  # tambien ConfigConflict (reason "conflict")
        return _config_error(exc.reason)
    return 200, {"ok": True, "etag": new_etag}


def _api_save(server, body):
    # Limites conocidos (T5/T6): (1) el servidor usa daemon_threads=True: si el proceso se cierra en mitad de un
    # guardado, el hilo se corta y puede quedar `.synclayer-config.json.<hex>.tmp` en --target (con una carpeta
    # temporal propia, la limpieza lo borra; con --target dado, lo borra el usuario). (2) _save recarga el manifiesto
    # al guardar, pero entre esa lectura y la de write_config queda una ventana: si el manifiesto cambia justo ahi,
    # el guardado puede dar 400 config_serialize sin `problems`.
    return save_exclusive(server, lambda: _save(server, body))


# --- T7: API de ensayo y de reporte (plan 3.5 y 3.7) ---
# Estados HTTP: 400 parametro invalido (codigo bad_*), 409 panel deshabilitado / ruta fija invalida / otro trabajo en
# curso, 502 salida pasada del tope de 16 MiB por flujo, 504 plazo vencido (job_timeout: run_job mato el proceso; job_hung:
# el hilo no volvio, ver run_exclusive), 500 fallo del lanzamiento (job_failed). Se mira timed_out y truncated ANTES de
# interpretar code: un proceso matado deja code 1 (o None). Con 200 el codigo de salida va TAL CUAL en `code`: un exit 1,
# 2 o 3 del reporte o del instalador es una respuesta correcta de la API. La salida de los procesos (stdout, stderr) viaja
# como TEXTO dentro del JSON, sin interpretarla ni filtrarla (puede traer rutas, como la del destino; la pagina la
# inserta con textContent), recortada a RESPONSE_TEXT_CAP caracteres por flujo (`cut` lo dice). Las rutas (destino,
# --claude-dir, --project-dir, PowerShell, scripts) salen SIEMPRE de server.config y de server.scripts: ningun cuerpo trae
# una ruta. Ningun mensaje repite un valor recibido ni una ruta.

_ABSENT = object()


def _job_env(environ=None, os_name=None):
    """Entorno minimo y explicito de los procesos hijos: solo los nombres de JOB_ENV_NAMES (valor de texto tal cual, sin
    NUL) mas un PATH propio con carpetas del sistema. No hereda PYTHONPATH, PYTHONHOME, PSModulePath, BROWSER ni nada mas."""
    environ = os.environ if environ is None else environ
    os_name = os.name if os_name is None else os_name
    env = {}
    for name in JOB_ENV_NAMES:
        value = environ.get(name)
        if type(value) is str and value != "" and "\0" not in value:
            env[name] = value
    if os_name == "nt":
        root = env.get("SystemRoot")
        if root is not None:
            env["PATH"] = ntpath.join(root, "System32") + ";" + root
    else:
        env["PATH"] = "/usr/bin:/bin"
    return env


# Alias publico (Fase 8, T8): tools/sl_cli.py lanza el ensayo y la instalacion con este mismo entorno minimo, sin
# copiar la lista de nombres.
job_env = _job_env


def _dir_problem(path):
    """Motivo fijo (de DIR_PROBLEMS) por el que una carpeta de --claude-dir o --project-dir no sirve, o None. Orden: primero
    la forma (texto, sin controles, sin - inicial, absoluta, no UNC), sin tocar el disco; despues existe, no es enlace ni
    junction y es carpeta. Una ruta UNC nunca se consulta: provocaria autenticacion SMB saliente."""
    backslash = chr(92)
    if type(path) is not str or path == "" or path.startswith("-") or any(ord(c) < 32 or ord(c) == 127 for c in path):
        return "bad_path"
    if path[:2].replace("/", backslash) == backslash + backslash:
        return "unc"
    if not os.path.isabs(path) or (os.name == "nt" and os.path.splitdrive(path)[0] == ""):
        return "bad_path"
    try:
        info = os.lstat(path)
    except (OSError, ValueError):
        return "missing"
    if ui_config._is_link(info):
        return "link"
    if not stat.S_ISDIR(info.st_mode):
        return "not_dir"
    return None


def _arg_error(reason):
    status, code = JOB_ARG_ERRORS.get(reason, (400, "bad_request"))
    return _error(status, code)


def _panel_problem(config, key, *paths):
    """409 panel_disabled si el panel `key` no esta habilitado o falta una de las rutas que necesita; el motivo sale solo
    si es uno de los textos fijos de arranque (nunca un texto libre). None si se puede seguir."""
    panels = config.panels if isinstance(config.panels, dict) else {}
    state = panels.get(key)
    if isinstance(state, dict) and state.get("enabled") is True and all(p is not None for p in paths):
        return None
    reason = state.get("reason") if isinstance(state, dict) else None
    fixed = (MSG_NO_POWERSHELL, MSG_NO_CLAUDE_DIR, MSG_NO_PROJECT_DIR)
    out = {"ok": False, "error": "panel_disabled", "reason": reason if type(reason) is str and reason in fixed else None}
    return 409, out


def _job_response(server, result):
    """Respuesta de un trabajo ya terminado. Antes que code se miran los tipos, timed_out y truncated."""
    if type(result) is not JobResult:
        return _error(500, "job_failed")
    code, out, err, timed_out, truncated = result
    if (type(out) is not str or type(err) is not str or type(timed_out) is not bool
            or type(truncated) is not bool):
        return _error(500, "job_failed")
    if timed_out:
        return _error(504, "job_timeout")
    if truncated:
        return _error(502, "output_truncated")
    if type(code) is not int:
        return _error(500, "job_failed")
    cap = server.text_cap
    cut = len(out) > cap or len(err) > cap
    return 200, {"ok": True, "code": code, "stdout": out[:cap], "stderr": err[:cap], "cut": cut}


def _job_python():
    """Python de los hijos. En un venv (sys.prefix != sys.base_prefix) sys.executable es un redirector que lanza el
    interprete base como otro proceso hijo: se usa sys._base_executable, solo si es una ruta absoluta de un archivo que
    existe (en Windows, .exe). Si no, sys.executable."""
    exe = sys.executable
    if sys.prefix != sys.base_prefix:
        try:
            base = sys._base_executable
        except AttributeError:
            base = None
        if (type(base) is str and base != "" and os.path.isabs(base) and os.path.isfile(base)
                and (os.name != "nt" or base.lower().endswith(".exe"))):
            return base
    return exe


def _start_job(server, key, argv):
    """Lanza argv con el ejecutor del servidor (server.runner o run_job) bajo el candado de trabajos."""
    timeout, wait = server.job_limits[key]
    runner = server.runner if server.runner is not None else run_job
    env = _job_env()
    # cwd = la carpeta del repo: .NET y PowerShell buscan DLL en el cwd, y una carpeta temporal compartida no sirve.
    cwd = REPO_ROOT

    def job():
        try:
            result = runner(argv, timeout, MAX_STREAM_BYTES, env=env, cwd=cwd)
        except Exception:  # JobError y cualquier otro fallo: codigo fijo, sin texto de la excepcion
            return _error(500, "job_failed")
        return _job_response(server, result)

    return run_exclusive(server, job, wait)


def _api_dryrun(server, body):
    if body != {}:
        return _error(400, "bad_request")
    config = server.config
    problem = _panel_problem(config, "dryrun", config.powershell)
    if problem is not None:
        return problem
    # El destino pasa por la misma comprobacion que --claude-dir: nunca UNC (SMB saliente), ni enlace, ni inexistente.
    if _dir_problem(config.target) is not None:
        return _error(409, "invalid_path")
    try:
        argv = build_dryrun_argv(config.powershell, server.scripts["install"], config.target)
    except JobArgError as exc:
        return _arg_error(exc.reason)
    return _start_job(server, "dryrun", argv)


def _report_params_problem(params):
    """Valida los cinco parametros con el MISMO constructor que arma la lista real (rutas de relleno): una sola regla."""
    kind, lang, since, until, all_time = params
    place = os.path.abspath(os.sep)
    try:
        build_report_argv(place, place, kind, place, place if kind == "project" else None, lang, since, until, all_time)
    except JobArgError as exc:
        return _arg_error(exc.reason)
    return None


def _api_report(server, body):
    since = body.get("since", _ABSENT)
    until = body.get("until", _ABSENT)
    # Ausente = sin fecha; un null explicito NO es una fecha (se pasa algo que el constructor rechaza).
    since = None if since is _ABSENT else (() if since is None else since)
    until = None if until is _ABSENT else (() if until is None else until)
    params = (body.get("kind"), body.get("lang"), since, until, body.get("all", False))
    problem = _report_params_problem(params)
    if problem is not None:
        return problem
    kind, lang, since, until, all_time = params
    config = server.config
    if kind == "project":
        project_dir = config.project_dir
        problem = _panel_problem(config, "report_project", config.claude_dir, project_dir)
    else:
        project_dir = None
        problem = _panel_problem(config, "report_global", config.claude_dir)
    if problem is not None:
        return problem
    if _dir_problem(config.claude_dir) is not None:
        return _error(409, "invalid_claude_dir")
    if project_dir is not None and _dir_problem(project_dir) is not None:
        return _error(409, "invalid_project_dir")
    try:
        argv = build_report_argv(_job_python(), server.scripts["report"], kind, config.claude_dir, project_dir, lang,
                                 since, until, all_time)
    except JobArgError as exc:
        return _arg_error(exc.reason)
    return _start_job(server, "report", argv)


def _default_handlers():
    return {
        "/api/state": _api_state,
        "/api/config": _api_config,
        "/api/config/validate": _api_validate,
        "/api/config/save": _api_save,
        "/api/dryrun": _api_dryrun,
        "/api/report": _api_report,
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


def make_server(config, runner=None, max_connections=MAX_CONNECTIONS, request_deadline=REQUEST_DEADLINE,
                static=None):
    """Devuelve el servidor ya ligado a (127.0.0.1, config.port) pero sin arrancar (serve_forever lo llama quien
    lo usa). server.token es el token de este proceso; server.handlers (ruta -> funcion(server, cuerpo) que devuelve
    (estado, dict)) lo reemplazan T6 y T7; server.runner es el ejecutor de procesos inyectable. `static` son los
    estaticos ya leidos (main los lee aparte para no confundir un fallo de lectura con un puerto ocupado); sin el, se
    leen aqui, antes de abrir el puerto."""
    if static is None:
        static = _load_static()
    server = UIServer((BIND_HOST, config.port), UIHandler)
    server.config = config
    server.runner = runner
    server.token = secrets.token_urlsafe(32)
    server.static = static
    server.slots = threading.BoundedSemaphore(max_connections)
    server.request_deadline = request_deadline
    server.manifest = _load_manifest()  # (roles, rutas) o None (se reintenta en cada peticion)
    server.handlers = _default_handlers()
    server.job_lock = threading.Lock()
    server.save_lock = threading.Lock()
    # T7: estado de los trabajos. job_abandoned es None o el hilo del trabajo que no volvio a tiempo (su candado se
    # recupera solo cuando ese hilo termina); job_meta protege ese valor y la recuperacion del candado. Las pruebas
    # ajustan estos atributos en la instancia.
    server.job_meta = threading.Lock()
    server.job_abandoned = None
    server.job_limits = {"dryrun": (DRYRUN_TIMEOUT, DRYRUN_TIMEOUT + JOB_MARGIN),
                         "report": (REPORT_TIMEOUT, REPORT_TIMEOUT + JOB_MARGIN)}  # (plazo de run_job, espera total)
    server.text_cap = RESPONSE_TEXT_CAP
    server.scripts = {"install": INSTALL_SCRIPT, "report": REPORT_SCRIPT}
    return server


# --- T5: arranque por linea de comandos (plan 3.2) ---

MSG_PORT = "puerto invalido: use 0 o un numero de 1024 a 65535"
MSG_DIR = "ruta invalida: debe ser texto no vacio que no empiece por -"
MSG_UNKNOWN_ARGS = "argumentos no reconocidos"
MSG_NO_POWERSHELL = "no se encontro Windows PowerShell en su ruta fija del sistema"
MSG_NO_CLAUDE_DIR = "falta --claude-dir"
MSG_NO_PROJECT_DIR = "falta --project-dir"
MSG_PORT_BUSY = "no se pudo abrir el puerto: esta ocupado o no hay permiso"
MSG_BROWSER = "no se pudo abrir el navegador; abra la URL a mano"
MSG_OPEN_POSIX = "--open solo abre el navegador en Windows; copie la URL de arriba"
MSG_USAGE = "uso incorrecto; vea las opciones con -h"
MSG_STATIC = "no se pudieron leer los archivos de la interfaz (tools/ui_static)"
# Motivo de ui_config.TargetError -> texto fijo de consola (sin ruta). Es por clave: no se imprime str(exc).
TARGET_ERROR_TEXT = {
    "not_text": "la ruta del destino no es un texto valido",
    "missing": "la carpeta de destino no existe",
    "not_dir": "el destino no es una carpeta",
    "link": "el destino es un enlace o junction",
    "root": "el destino es la raiz de una unidad",
    "user_dir": "el destino es la carpeta de usuario de Claude Code; para editarla use --allow-user-dir",
    "bad_argument": "argumento no valido",
}
TARGET_KINDS = ("temporal", "indicado", "carpeta de usuario")
# SystemRoot: letra de unidad ASCII, dos puntos, barra; sin UNC, sin \\?\, sin controles ni LF ni comodines, sin
# otro ":" (flujos alternos), sin "/", sin "%", sin barras repetidas y sin componente "..".
_SYSTEM_ROOT = re.compile(r'[A-Za-z]:\\(?:(?!\.\.(?:\\|\Z))[^\\\x00-\x1f\x7f*?<>|":/%]+(?:\\|\Z))*\Z')
_OWN_TMP = re.compile(r"\.synclayer-config\.json\.[0-9a-f]{16}\.tmp\Z")
_PORT_TEXT = re.compile(r"[0-9]{1,5}\Z")


def _port_arg(value):
    """0 o 1024 a 65535, solo digitos ASCII. Mensaje fijo: el valor recibido no se imprime."""
    if isinstance(value, str) and _PORT_TEXT.match(value):
        n = int(value)
        if n == 0 or 1024 <= n <= 65535:
            return n
    raise argparse.ArgumentTypeError(MSG_PORT)


def _text_arg(value):
    if isinstance(value, str) and value and "\0" not in value and not value.startswith("-"):
        return value
    raise argparse.ArgumentTypeError(MSG_DIR)


def _dir_arg(value):
    """Ruta de --claude-dir y --project-dir: se hace absoluta aqui."""
    return os.path.abspath(_text_arg(value))


# Mensajes de argparse que envuelven un texto fijo nuestro (ArgumentTypeError): se aceptan solo con esta forma exacta.
_USAGE_MESSAGES = dict(("argument %s: %s" % (opt, msg), msg) for opt, msg in (
    ("--port", MSG_PORT), ("--target", MSG_DIR), ("--claude-dir", MSG_DIR), ("--project-dir", MSG_DIR)))


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        # argparse repite en el mensaje los valores recibidos (argumentos desconocidos, `--open=X`...): solo salen
        # mensajes de lista cerrada, nunca el de argparse.
        if message.startswith("unrecognized arguments"):
            message = MSG_UNKNOWN_ARGS
        else:
            message = _USAGE_MESSAGES.get(message, MSG_USAGE)
        self.print_usage(sys.stderr)
        _say("%s: error: %s" % (self.prog, message), sys.stderr)
        raise SystemExit(2)


def build_parser():
    parser = _Parser(prog="ui_server.py", allow_abbrev=False,
                     description="UI local de SyncLayer: escucha solo en 127.0.0.1.")
    parser.add_argument("--target", default=None, type=_text_arg,
                        help="carpeta cuya configuracion se edita (por defecto una carpeta temporal nueva)")
    parser.add_argument("--allow-user-dir", action="store_true",
                        help="permite que --target sea la carpeta de usuario de Claude Code")
    parser.add_argument("--claude-dir", default=None, type=_dir_arg, help="carpeta que lee el reporte (solo lectura)")
    parser.add_argument("--project-dir", default=None, type=_dir_arg, help="proyecto del reporte de proyecto")
    parser.add_argument("--port", default=0, type=_port_arg, help="0 (por defecto, lo elige el sistema) o 1024-65535")
    parser.add_argument("--open", action="store_true",
                        help="abre la URL con el navegador (queda en su linea de comandos)")
    parser.add_argument("--show-paths", action="store_true", help="permite rutas en los mensajes de consola")
    return parser


def resolve_powershell(os_name=None, environ=None, isfile=None):
    """(ruta, None) o (None, motivo fijo). Windows: ruta fija SystemRoot\\System32\\WindowsPowerShell\\v1.0\\
    powershell.exe, sin buscar en PATH ni en el cwd; SystemRoot debe ser de la forma X:\\... (ver _SYSTEM_ROOT). Fuera
    de Windows no se busca nada. Los tres argumentos existen para las pruebas."""
    os_name = os.name if os_name is None else os_name
    environ = os.environ if environ is None else environ
    isfile = os.path.isfile if isfile is None else isfile
    if os_name == "nt":
        root = environ.get("SystemRoot")
        if not isinstance(root, str) or not _SYSTEM_ROOT.match(root):
            return None, MSG_NO_POWERSHELL
        path = ntpath.join(root, "System32", "WindowsPowerShell", "v1.0", "powershell.exe")
        return (path, None) if isfile(path) else (None, MSG_NO_POWERSHELL)
    return None, MSG_NO_POWERSHELL  # fuera de Windows no se busca pwsh: el instalador es de Windows PowerShell 5.1


def _panels(claude_dir, project_dir, powershell, ps_reason):
    def state(ok, reason):
        return {"enabled": ok, "reason": None if ok else reason}

    return {
        "dryrun": state(powershell is not None, ps_reason),
        "report_global": state(claude_dir is not None, MSG_NO_CLAUDE_DIR),
        "report_project": state(claude_dir is not None and project_dir is not None,
                                MSG_NO_CLAUDE_DIR if claude_dir is None else MSG_NO_PROJECT_DIR),
    }


def _is_user_dir(path):
    return ui_config._same_place(path, os.path.join(os.path.expanduser("~"), ".claude"))


def _cleanup_temp(path):
    """Borra la carpeta temporal SOLO si todo lo que contiene es de esta sesion: archivos normales llamados
    synclayer-config.json o con la forma de su temporal. Cualquier otra cosa (o un fallo) la deja intacta; nunca es
    recursivo. Devuelve True si la borro."""
    try:
        fulls = []
        for name in os.listdir(path):
            if name != ui_config.CONFIG_NAME and not _OWN_TMP.match(name):
                return False
            full = os.path.join(path, name)
            if not stat.S_ISREG(os.lstat(full).st_mode):
                return False
            fulls.append(full)
        for full in fulls:
            os.unlink(full)
        os.rmdir(path)
    except OSError:
        return False
    return True


def _say(text, stream=None):
    """Escribe una linea. Con un flujo de texto que tiene .buffer (consola real) escribe bytes UTF-8, como
    tools/usage_report.py: una ruta no representable en la pagina de codigos (cp1252) nunca da UnicodeEncodeError."""
    stream = sys.stdout if stream is None else stream
    data = (text + "\n").encode("utf-8", "backslashreplace")
    buffer = getattr(stream, "buffer", None)
    if buffer is not None:
        stream.flush()
        buffer.write(data)
        buffer.flush()
        return
    try:
        stream.write(text + "\n")
    except UnicodeEncodeError:
        stream.write(data.decode("ascii", "backslashreplace"))  # data ya lleva el salto de linea
    stream.flush()


def _start_url(url):
    # Solo Windows (se llama unicamente con os.name == "nt"). Instancia webbrowser.WindowsDefault directamente: no
    # pasa por el registro ni por webbrowser.get(), asi que BROWSER=windows-default no puede sustituirlo.
    try:
        return bool(webbrowser.WindowsDefault().open(url))
    except Exception:
        return False


def _open_url(url, opener):
    """--open. Fuera de Windows no abre nada (el navegador recibiria la URL con el token en su linea de comandos y
    el opener generico prueba otros navegadores). En Windows usa `opener` (inyectable) o el navegador predeterminado."""
    if os.name != "nt":
        _say(MSG_OPEN_POSIX, sys.stderr)
        return
    try:
        opened = (opener or _start_url)(url)
    except Exception:
        opened = False
    if opened is False:
        _say(MSG_BROWSER, sys.stderr)


def _default_serve(server):
    server.serve_forever(poll_interval=0.2)


def main(argv=None, serve=None, opener=None):
    """Punto de entrada. `serve` (por defecto serve_forever) y `opener` (por defecto el navegador predeterminado, solo Windows) se inyectan en
    las pruebas. Devuelve el codigo de salida; no llama a sys.exit."""
    try:
        args = build_parser().parse_args(argv)
    except SystemExit as exc:
        return exc.code if isinstance(exc.code, int) else (0 if exc.code is None else 2)
    serve = _default_serve if serve is None else serve
    temp = None
    server = None
    try:
        try:
            if args.target is None:
                temp = tempfile.mkdtemp(prefix="synclayer-ui-")
                target, kind = temp, TARGET_KINDS[0]
            else:
                try:
                    target = ui_config.check_target(args.target, args.allow_user_dir)
                except ui_config.TargetError as exc:
                    _say("error: " + TARGET_ERROR_TEXT.get(exc.reason, TARGET_ERROR_TEXT["bad_argument"]), sys.stderr)
                    return 1
                kind = TARGET_KINDS[2] if _is_user_dir(target) else TARGET_KINDS[1]
            powershell, ps_reason = resolve_powershell()
            config = ServerConfig(target=target, claude_dir=args.claude_dir, project_dir=args.project_dir,
                                  port=args.port, powershell=powershell,
                                  target_kind=API_TARGET_KINDS[TARGET_KINDS.index(kind)],
                                  panels=_panels(args.claude_dir, args.project_dir, powershell, ps_reason))
            try:
                static = _load_static()
            except OSError:
                _say("error: " + MSG_STATIC, sys.stderr)
                return 1
            try:
                server = make_server(config, static=static)
            except OSError:
                _say("error: " + MSG_PORT_BUSY, sys.stderr)
                return 1
            url = "http://%s:%d/#t=%s" % (BIND_HOST, server.server_address[1], server.token)
            _say("SyncLayer UI (solo en %s)" % BIND_HOST)
            _say("Destino: " + kind)
            if args.show_paths:
                _say("Ruta del destino: " + target)
                if args.claude_dir is not None:
                    _say("Ruta de claude-dir: " + args.claude_dir)
                if args.project_dir is not None:
                    _say("Ruta de project-dir: " + args.project_dir)
            for label, key in (("-DryRun", "dryrun"), ("Reporte global", "report_global"),
                               ("Reporte de proyecto", "report_project")):
                st = config.panels[key]
                _say("Panel %s: %s" % (label, "disponible" if st["enabled"] else "deshabilitado (%s)" % st["reason"]))
            _say("URL: " + url)
            _say("Ctrl+C para cerrar.")
            if args.open:
                _open_url(url, opener)
            serve(server)
            return 0
        except KeyboardInterrupt:
            _say("interrumpido", sys.stderr)
            return 130
        except Exception as exc:
            _say("error: %s" % type(exc).__name__, sys.stderr)
            return 1
    finally:
        # Un segundo Ctrl+C dentro de server_close no se salta la limpieza de la carpeta temporal.
        interrupted = False
        try:
            if server is not None:
                try:
                    server.server_close()
                except BaseException as exc:
                    interrupted = isinstance(exc, KeyboardInterrupt)
        finally:
            if temp is not None and not _cleanup_temp(temp):
                _say("aviso: la carpeta temporal tiene contenido ajeno y no se borro"
                     + ((": " + temp) if args.show_paths else ""), sys.stderr)
        if interrupted:
            return 130


if __name__ == "__main__":
    sys.exit(main())
