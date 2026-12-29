"""Token de acceso de Azure CLI (`az account get-access-token`) solo en memoria (c40, FR-15 c y g).

Solo biblioteca estandar mas `sl_msauth` (credencial opaca), `sl_azcli` (zonas, `in_zone`), `sl_azguard` (configuracion del proyecto) y `ui_jobs`
(ayudantes de procesos), ASCII.
NO resuelve `az` (eso es `sl_azcli.resolve_az`, c39), NO abre red propia, NO escribe archivos, NO usa la
cache DPAPI; lo usa `planner read`/`planner write` de `sl_cli` con la fuente `azcli` (c43, A2), una vez por lectura o escritura (con `write`, az corre antes de comparar la huella). `sl_azcli.py` sigue puro: aqui estan los procesos.

Contrato de entrada para el llamador (c41 y c43):
    get_checked_token(az_path, expected_tenant, environ=None, runner=None, clock=None, timeout=AZ_TIMEOUT,
                      max_bytes=MAX_OUTPUT) -> AzToken(credentials, expires_at, tenant)
  - c41: es la UNICA funcion publica y NO hay otra que devuelva credenciales: `expected_tenant` es OBLIGATORIO y la
    comparacion ocurre sobre el MISMO token, antes de crear la credencial (ver Inquilino mas abajo). c43 le pasa
    `sl_msauth.read_tenant()` (GUID o `None` si la variable falta o es invalida: da `tenant_config`, sin lanzar az;
    no exige el client id, que con azcli no hace falta, a diferencia de `read_config`).
  - az_path: la ruta absoluta que devolvio `sl_azcli.resolve_az` JUSTO antes (UNA vez por invocacion). Se
    revalida (forma, nombre `az.cmd` o `az.exe` en Windows, `az` en POSIX, sin caracteres de cmd.exe) y se
    lanza EXACTAMENTE esa ruta. No tiene que existir para validarse: si no se puede lanzar, `spawn`.
  - environ: Mapping inyectable (solo pruebas); sin el, `_read_env` es la UNICA lectura de os.environ.
  - runner: inyectable (solo pruebas): runner(launch, timeout, max_bytes) -> Result. Produccion: `_run`.
  - Devuelve AzToken: `credentials` es `sl_msauth.MsCredentials` (opaca: el cliente de Planner la recibe tal
    cual); `expires_at` es la caducidad en segundos desde la epoca (float); `tenant` es el campo `tenant` que
    informo az, ya comprobado igual al configurado (en minusculas). `AZ_ARGS` no lleva `--tenant`: az entrega el
    token de la suscripcion activa.
  - Lanza AzTokenError(reason) de REASONS con mensaje fijo, sin eco de la salida de az, de la ruta ni del token.

Inquilino (c41, FR-15 i): antes de crear la credencial se exige (1) `expected_tenant` GUID completo (cualquier
caso, se normaliza a minusculas; si es None o de otra forma: `tenant_config`, sin lanzar nada), (2) el campo `tenant`
de az es un GUID y es igual al esperado y (3) el JWT DEBE traer `tid` (clave exacta, minusculas): el payload (base64url,
JSON estricto, acotado) se lee SIN verificar firma y `tid` debe ser un GUID igual al esperado; un payload que no se
puede decodificar, sin `tid` (o con `TID`/`Tid`), con claves repetidas o con `tid` de otro tipo o distinto:
`tenant_check`. Todo fallo es AzTokenError de mensaje fijo, sin eco de ningun inquilino ni claim, y NO se entrega
credencial. LIMITE: NO es autenticidad: `tenant`, `tid` y `accessToken` salen del mismo JSON de az y SyncLayer no
verifica la firma (Microsoft trata los tokens de acceso como opacos); quien controle la salida de az controla los tres.
Es un control de COHERENCIA contra una sesion de otro inquilino. `aud` y `exp` del JWT NO se comprueban (la forma real
de `aud` para Graph no esta verificada). LIMITE: si un token real de az no trajera `tid`, la fuente fallaria cerrada
(sin verificar con az real; a comprobar en c43 y en la prueba real).
Alcance para c43 y la documentacion: (a) no presentar esta comprobacion como mitigacion de M1 de c38 (un settings.json
ajeno puede fijar SYNCLAYER_PLANNER_TENANT al inquilino de la sesion activa); (b) otra cuenta o invitado del MISMO
inquilino pasa: comprueba inquilino, no identidad (equivalente a M2 de c33); (c) UNA comprobacion por invocacion; az se lanza solo dentro de `read`
(tras comparar su huella) o de `write` (ahi sl_cli lanza az y hace GET ANTES de comparar la huella de la escritura: esa huella NO es una
confirmacion del usuario; la barrera es la pregunta de la skill); (d) la documentacion no debe decir que SyncLayer "verifica" el
inquilino del token: solo comprueba la coherencia de lo que informa az.

CRITERIOS DE ACEPTACION de c43 (ya conectados a `planner` en `sl_cli`; no los documentes como verificados con az real): (1) nunca pasar
`runner`, `environ` ni `clock` en produccion (verificador AST en `sl_cli`); (2) llamar a az SOLO dentro de `planner read` (huella ya
comparada) o `planner write` (sin comparar antes: la barrera es la pregunta de la skill); (3) TRES motivos distintos, sin fundirlos: `no_session` (mensaje propio: sesion
ausente), `exit_code` y `spawn` (mensaje general que no afirma la causa: "az no se pudo ejecutar o termino con un
error; puede faltar la instalacion o la sesion") y los de sl_azcli `not_found` y `zone` (mensaje util: az no
instalado, dentro del proyecto o ruta con caracteres no admitidos); ninguno ejecuta ni sugiere ejecutar una orden;
c43 no debe fundir `no_session` con un `az.cmd` ausente. Ante `no_session` la skill se detiene, nunca ejecuta ni
ofrece `az login`, nunca pide pegar tokens ni codigos en el chat, no cambia de fuente ni pasa a `/sl-planner login`
por su cuenta y no reintenta; el mensaje o la skill debe decir que la sesion se inicia en una consola propia fuera de
Claude Code y que la fuente la eligio una variable de entorno (M1 de c38: un perfil o AZURE_CONFIG_DIR fijado por un
repositorio ajeno). En `sl_cli`, un mapa cerrado de motivos que cubra todo `sl_aztoken.REASONS` y
`sl_azcli.REASONS` con un default fijo; capturar tambien KeyboardInterrupt (ademas de AttributeError, NameError e
ImportError) con mensaje fijo, sin volcar marcos; reglas `permissions.ask` opcionales sobre `*az login*` y
`*get-access-token*` (heuristica, sin verificar); (4) resolver la carpeta del sistema con GetSystemDirectoryW en
vez de SystemRoot y rechazar un perfil (USERPROFILE, HOME, HOMEDRIVE y HOMEPATH) dentro de cwd, proyecto o clon (junto
con M1 de c38); (5) capturar AttributeError, NameError e ImportError ademas de AzTokenError, con un mensaje fijo;
(6) sumar el tiempo de az (AZ_TIMEOUT 60 s + EXIT_GRACE 2 s + los joins) a los 300 s del cliente de Planner dentro del
presupuesto de 580 s del lanzador.

c43, A1 (endurecimiento previo a la conexion; no documentes nada de esto como cumplido de punta a punta, lo conecta A2):
  - Carpeta del sistema: ya NO se confia en la variable SystemRoot. `_system_root` la resuelve con GetSystemDirectoryW (ctypes confinado en UNA
    funcion, `_system_dir`; vigilado por el verificador AST de `tests/test_sl_aztoken.py`): debe terminar en `System32` bajo una unidad y tener la forma de `_SYSTEM_ROOT`;
    si falla o no tiene esa forma, `bad_env` (falla cerrado). Un SystemRoot del entorno se ignora. Fuera de Windows no se usa.
  - `get_checked_token(..., zones=None)`: `zones` = (cwd, project_root, clone_root), rutas absolutas del llamador (`sl_cli._planner_azcli_token` las
    pasa siempre; el cwd es el `--cwd` del usuario). Con `zones`, ANTES de lanzar nada: (1) un perfil (USERPROFILE, HOME, HOMEDRIVE+HOMEPATH) o
    AZURE_CONFIG_DIR dentro de cwd, proyecto o clon (por identidad, `sl_azcli.in_zone`) o que no se pueda descartar da `profile`; (2)
    `sl_azguard.check_project(proyecto, cwd)`: la configuracion de Claude Code del proyecto (cada carpeta del cwd a la raiz y TODAS las carpetas por
    encima de la raiz hasta la raiz de la unidad, salvo la carpeta personal del usuario) no puede fijar ninguna variable de
    `sl_azguard.FORBIDDEN_NAMES` ni `SYNCLAYER_PLANNER_*` (`project_env`). Sin `zones` no se hace ninguna de las dos comprobaciones (un
    verificador de `sl_cli` exige que se pasen).
  - AZURE_CONFIG_DIR y otras AZURE_* NO se pasan al hijo (solo se LEE AZURE_CONFIG_DIR para la comprobacion de `profile`): un usuario que las use
    vera `no_session`; SyncLayer no las interpreta.
  - `PLAIN` (motivo -> mensaje fijo en espanol llano, sin rutas ni valores, que no ordena ejecutar nada) cubre TODO `REASONS` y `sl_azcli.REASONS`;
    `PLAIN_DEFAULT` es el texto fijo para un motivo que no se conoce (el llamador usa `PLAIN.get(motivo, PLAIN_DEFAULT)`; no hay funcion publica: la unica es `get_checked_token`). Ninguno nombra ni sugiere `az login`.
  - LIMITES: la configuracion de usuario o gestionada de Claude Code y las variables del entorno de la sesion no las ve `sl_azguard`; que Claude
    Code aplique el bloque `env` de un settings.json del repositorio esta SIN VERIFICAR; el PATH del usuario (que decide donde se busca `az`) llega
    por el lanzador y lo valida `sl_azcli.resolve_az`.

Lo que lanza: SOLO `az account get-access-token --resource https://graph.microsoft.com --output json`
(constante AZ_ARGS, atada por prueba; sin datos variables). Sin shell (shell=False), stdin cerrado, plazo,
tope de salida por flujo, Job Object en Windows (mata el arbol). En Windows `az.cmd` se lanza por
`cmd.exe` de ruta fija (carpeta del sistema de GetSystemDirectoryW, ver c43 A1) con `/d /s /c` y la ruta SIEMPRE entre comillas (no hay otra
forma de ejecutar un .cmd); `az.exe` se lanza directo. Entorno minimo armado por el codigo (ComSpec, PATH y
PATHEXT fijos, `NoDefaultCurrentDirectoryInExePath=1`, `AZURE_CORE_COLLECT_TELEMETRY=0` como constante del codigo
(az no lanza el proceso de telemetria que podria retener la tuberia), sin PYTHONPATH ni PYTHONHOME); carpeta de
trabajo del hijo = la carpeta del sistema (GetSystemDirectoryW) o `/`, nunca el cwd del usuario, el proyecto ni el clon.
En Windows el Job Object se crea ANTES de lanzar (si no se puede, `job` y no se lanza nada) y se cierra antes que
los flujos. Si el proceso sale y un descendiente retiene la tuberia, tras `EXIT_GRACE` se mata el arbol y la
salida leida se valida igual (el codigo de salida 0 y la forma completa deciden).

La salida (stdout y stderr) es DATO: stdout se valida (UTF-8 estricto, JSON sin claves repetidas ni
NaN/Infinity, profundidad acotada, forma esperada); stderr se lee acotado SOLO para clasificar un codigo de salida
distinto de 0 (c42, ver abajo) y no se guarda en ningun mensaje; ninguna de las dos se reenvia ni se cita.

Sin sesion (c42, FR-15 j): con codigo de salida != 0 (sin plazo ni tope superado), si el stderr, UTF-8 estricto,
acotado a `max_bytes`, trae algun marcador de `SESSION_MARKERS` (comparacion sin distinguir mayusculas, subcadena) y
NINGUNO de `OTHER_MARKERS` (red, proxy, TLS, DNS), el motivo es `no_session` con mensaje fijo propio; en cualquier
otro caso (salida vacia, no UTF-8, sin marcador, marcadores contradictorios) es `exit_code`. El mensaje NO nombra
ninguna orden de az (el mensaje llega al contexto del modelo: nombrarla invitaria a ejecutarla) y dice que la sesion
la inicia el usuario por su cuenta. SyncLayer nunca ejecuta `az login` (la unica orden lanzada es `AZ_ARGS`), lanza
az UNA vez, no reintenta y no cae a `sl_msauth.start_login` (este modulo no lo usa). Una salida hostil de az solo
puede escoger entre dos mensajes fijos (`no_session` o `exit_code`); no hay otro efecto. El proceso corre con stdin
cerrado y sin ventana y no se lanza `login`; que az no abra prompts ni navegador con stdin cerrado esta SIN
VERIFICAR con az real. POSIBLEMENTE existe `core.disable_confirm_prompt` (AZURE_CORE_DISABLE_CONFIRM_PROMPT), que
solo cubriria confirmaciones y no se agrega; tampoco otra variable de no-prompt, por falta de un nombre fundamentado
(ver LIMITES).

LIMITES (no los documentes como resueltos):
  - Sintaxis de az: `--resource` y `--output json` son opciones documentadas de `az account get-access-token`;
    NO se ejecuto Azure CLI real aqui: la forma real de la salida (`accessToken`, `expires_on` entero desde
    az 2.54, `expiresOn` en hora LOCAL en versiones viejas, `tenant`, `tokenType`) es un supuesto sin verificar.
    `expires_on` manda si viene; la forma antigua `expiresOn` (hora local sin zona) se interpreta con la zona
    horaria del proceso, que puede diferir de la de az (error de horas en la caducidad; el margen de 300 s no lo cubre).
  - El token (y los bytes de la salida) quedan en objetos inmutables de Python hasta que el recolector los
    libere; se anulan las referencias en `finally`, no se puede borrar la memoria.
  - TOCTOU entre resolver y lanzar (heredado de c39); DNS/red de az y su plazo interno son de az.
  - No se pasa AZURE_CONFIG_DIR ni otras variables AZURE_*: un usuario que las use no obtiene token.
  - Fuera de Windows el entorno minimo (PATH=/usr/bin:/bin) puede no bastar para el `az` real (sin verificar).
  - La rama POSIX y un `az.cmd` real no se ejercitaron aqui (las pruebas usan un `az` falso en una carpeta temporal).
  - `_run` usa la API publica de `ui_jobs` (`WinJob`, `Reader`, `kill_tree`, `POLL`, `JOIN_GRACE`, alias fijados por
    una prueba de `tests/test_ui_jobs.py`); un AttributeError, NameError o ImportError NO se disfraza de `spawn`.
  - Carrera residual: entre `Popen` y la asignacion al Job (sin CREATE_SUSPENDED en la biblioteca estandar) un
    descendiente podria nacer fuera del Job; el plazo no es un tope duro absoluto (`stream.close` podria bloquear).
  - El entorno minimo NO lleva HTTPS_PROXY, NO_PROXY ni REQUESTS_CA_BUNDLE: con proxy corporativo az puede fallar
    al renovar la sesion (c43 y c44). USERPROFILE, HOME, HOMEDRIVE y HOMEPATH pasan al hijo (perfil de az y
    extensiones): sin `zones` no se comprueba que esten fuera de cwd, proyecto y clon (con `zones`, ver c43 A1).
  - c42: los marcadores de `SESSION_MARKERS` salen de mensajes conocidos de az y de Microsoft Entra (`Please run
    'az login' to setup account`, `Interactive authentication is needed`, AADSTS70043, AADSTS700082, AADSTS50173);
    su forma exacta segun la version de az y el idioma NO esta verificada (no se ejecuto Azure CLI real): por eso
    el valor por omision seguro es `exit_code`. Un az localizado o de otra version puede dar `exit_code` aunque
    falte la sesion. No se fija ninguna variable AZURE_CORE_NO_PROMPT u otra: no hay nombre fundamentado; el
    stdin cerrado es la unica barrera contra un prompt (sin verificar con az real).
  - c42: hay otras redacciones posibles de az ("Run the command below to authenticate interactively", "does not
    exist in MSAL token cache. Run az login") que hoy dan `exit_code`; habria que contrastarlas con az real o su
    codigo fuente antes de agregarlas como marcadores. Los codigos AADSTS exigen que no siga un digito.
  - El token queda en marcos solo hasta que `_run` vacia las partes leidas; `Result` oculta su contenido en el repr.
"""
import base64
import ctypes
import datetime
import json
import math
import ntpath
import os
import re
import subprocess
import threading
import time
from collections import namedtuple

import sl_azcli
import sl_azguard
import sl_msauth
import ui_jobs

RESOURCE = "https://graph.microsoft.com"
AZ_ARGS = ("account", "get-access-token", "--resource", RESOURCE, "--output", "json")
AZ_TIMEOUT = 60
MAX_OUTPUT = 64 * 1024
MIN_VALIDITY = 300
JSON_MAX_DEPTH = 16
TOKEN_MAX = 8192
EXPIRES_ON_MAX = 2 ** 33
EXIT_GRACE = 2.0
TELEMETRY_OFF = ("AZURE_CORE_COLLECT_TELEMETRY", "0")

REASONS = ("bad_input", "bad_path", "bad_env", "spawn", "job", "timeout", "too_big", "exit_code", "shape", "expired",
           "tenant_config", "tenant_check", "no_session", "profile", "project_env")
MESSAGES = {
    "bad_input": "los datos para pedir el token a az no son validos",
    "bad_path": "la ruta de az no es valida",
    "bad_env": "no se pudo armar el entorno minimo para az",
    "spawn": "no se pudo lanzar az",
    "job": "no se pudo contener el proceso de az",
    "timeout": "az no respondio dentro del plazo",
    "too_big": "la salida de az es demasiado grande",
    "exit_code": "az termino con un error",
    "shape": "la salida de az no tiene la forma esperada",
    "expired": "el token de az esta caducado o a punto de caducar",
    "tenant_config": "el inquilino configurado no esta definido o no es valido",
    "tenant_check": "el inquilino de la sesion de az no coincide con el configurado o no se pudo comprobar",
    "no_session": "falta la sesion de Azure CLI o caduco: la inicia el usuario por su cuenta, SyncLayer no la inicia",
    "profile": "el perfil o la carpeta de configuracion de az esta dentro del proyecto o no se pudo comprobar",
    "project_env": "la configuracion del proyecto fija variables de entorno vigiladas o no se pudo leer",
}
_GENERAL = "az no se pudo ejecutar o termino con un error; puede faltar la instalacion o la sesion"
PLAIN = {
    "bad_input": "los datos para pedir el token a Azure CLI no son validos",
    "bad_path": "la ruta de Azure CLI no tiene una forma admitida",
    "bad_env": "no se pudo preparar el entorno minimo para Azure CLI",
    "spawn": _GENERAL,
    "exit_code": _GENERAL,
    "job": "no se pudo contener el proceso de Azure CLI",
    "timeout": "Azure CLI no respondio dentro del plazo",
    "too_big": "la salida de Azure CLI es demasiado grande",
    "shape": "la salida de Azure CLI no tiene la forma esperada",
    "expired": "el token de Azure CLI esta caducado o a punto de caducar: la sesion la renueva el usuario por su cuenta",
    "tenant_config": "el inquilino configurado no esta definido o no es valido",
    "tenant_check": "el inquilino de la sesion de Azure CLI no coincide con el configurado o no se pudo comprobar",
    "no_session": "falta la sesion de Azure CLI o caduco: el usuario la inicia en una consola propia, fuera de Claude Code, y SyncLayer "
                  "no la inicia; esta fuente la eligio una variable de entorno",
    "profile": "el perfil de Azure CLI o su carpeta de configuracion esta dentro del proyecto o del clon, o no se pudo comprobar: "
               "no se usa esta fuente",
    "project_env": "la configuracion de Claude Code del proyecto o de una carpeta superior define variables de entorno que podrian cambiar la fuente o la ruta "
                   "de Azure CLI, o no se pudo leer: no se usa esta fuente",
    "zone": "no se pudieron determinar las carpetas excluidas para buscar Azure CLI",
    "not_found": "no se encontro Azure CLI instalado fuera de la carpeta actual y del proyecto, o su ruta tiene caracteres no admitidos "
                 "(& ^ % ! , ; = y similares)",
}
PLAIN_DEFAULT = "no se pudo obtener el token de Azure CLI"
SESSION_TEXTS = ("please run 'az login'", "interactive authentication is needed")
SESSION_CODES = ("aadsts70043", "aadsts700082", "aadsts50173")
SESSION_MARKERS = SESSION_TEXTS + SESSION_CODES
OTHER_MARKERS = ("connectionerror", "max retries exceeded", "proxyerror", "sslerror", "name or service not known",
                 "getaddrinfo failed", "timed out", "certificate", "connection aborted", "connection refused",
                 "temporary failure in name resolution")

ENV_NT = ("SystemDrive", "windir", "TEMP", "TMP", "USERPROFILE", "HOMEDRIVE", "HOMEPATH", "APPDATA", "LOCALAPPDATA",
          "ProgramData", "ProgramFiles", "ProgramFiles(x86)", "ProgramW6432", "COMPUTERNAME", "USERNAME",
          "USERDOMAIN", "PROCESSOR_ARCHITECTURE", "NUMBER_OF_PROCESSORS", "OS", "HOME", "LANG")
ENV_POSIX = ("HOME", "TMPDIR", "LANG", "LC_ALL", "USER")
ENV_CHECK = ("AZURE_CONFIG_DIR",)   # solo se LEE (comprobacion de `profile`); nunca se copia al hijo
_SYSDIR_BUF = 260
_FIXED_PATHEXT = ".COM;.EXE;.BAT;.CMD"

_SYSTEM_ROOT = re.compile(r'[A-Za-z]:\\(?:(?!\.\.(?:\\|\Z))[^\\\x00-\x1f\x7f*?<>|":/%]+(?:\\|\Z))*\Z')
_DRIVE_RE = re.compile(r"[A-Za-z]:\\")
_CMD_CHARS = re.compile(r'[&|<>^%!",;=]')
_SEG = r"[A-Za-z0-9_-]{1,%d}" % TOKEN_MAX
_JWT_RE = re.compile(_SEG + r"\." + _SEG + r"\." + _SEG + r"\Z")
_GUID_RE = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\Z")
_LOCAL_TIME_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2}:[0-9]{2}(\.[0-9]{1,6})?\Z", re.ASCII)

Launch = namedtuple("Launch", ("executable", "command", "env", "cwd"))


class AzToken(namedtuple("AzToken", ("credentials", "expires_at", "tenant"))):
    """Resultado de `get_checked_token`. El repr NO muestra la credencial ni el inquilino."""
    __slots__ = ()

    def __repr__(self):
        return "AzToken(<oculto>)"


class Result(namedtuple("Result", ("code", "stdout", "stderr", "timed_out", "truncated"))):
    """Resultado de un proceso. El repr NO muestra stdout ni stderr (podrian llevar el token)."""
    __slots__ = ()

    def __repr__(self):
        return "Result(<oculto>)"


class AzTokenError(Exception):
    """Fallo al pedir el token: `reason` sale de REASONS y el mensaje es fijo, sin datos."""

    def __init__(self, reason):
        if reason not in MESSAGES:
            reason = "bad_input"
        self.reason = reason
        Exception.__init__(self, MESSAGES[reason])

    def __reduce__(self):
        return (AzTokenError, (self.reason,))


def _read_env():
    """UNICA lectura de os.environ del modulo: {nombre: valor} de los nombres que el entorno minimo puede copiar."""
    names = set(ENV_NT) | set(ENV_POSIX) | set(ENV_CHECK)
    return dict((name, os.environ.get(name)) for name in sorted(names))


def _text(value):
    return type(value) is str and value != "" and all(32 <= ord(c) != 127 for c in value)


def _az_problem(path, nt):
    """True si la ruta de az no sirve (forma; no se consulta el disco)."""
    if not _text(path):
        return True
    if nt:
        if _DRIVE_RE.match(path) is None or ":" in path[2:] or "/" in path or _CMD_CHARS.search(path):
            return True
        if ntpath.basename(path).lower() not in ("az.cmd", "az.exe") or ".." in path.split("\\"):
            return True
        return False
    if not path.startswith("/") or '"' in path or ".." in path.split("/"):
        return True
    return path.rsplit("/", 1)[-1] != "az"


def _system_dir():
    """Carpeta del sistema segun GetSystemDirectoryW (UNICO uso de ctypes del modulo), o None si falla o no es Windows."""
    if os.name != "nt":
        return None
    out = None
    try:
        buf = ctypes.create_unicode_buffer(_SYSDIR_BUF)
        size = ctypes.windll.kernel32.GetSystemDirectoryW(buf, _SYSDIR_BUF)
        if 0 < size < _SYSDIR_BUF:
            out = buf.value
    except (OSError, ValueError):
        out = None
    return out


def _system_root():
    """La carpeta de Windows (padre de System32) de GetSystemDirectoryW, o None si no tiene la forma esperada. Nunca usa SystemRoot."""
    raw = _system_dir()
    if type(raw) is not str or _SYSTEM_ROOT.match(raw) is None:
        return None
    raw = raw.rstrip("\\")
    if ntpath.basename(raw).lower() != "system32":
        return None
    root = ntpath.dirname(raw)
    if len(root) <= 3 or _SYSTEM_ROOT.match(root) is None:
        return None
    return root


def _plan(az_path, environ, os_name, root=None):
    """(Launch, None) o (None, motivo). No lee el entorno ni el disco; en Windows la carpeta del sistema sale de `root` (ya resuelta) o,
    si es None, de `_system_root()` (GetSystemDirectoryW): nunca de la variable SystemRoot."""
    nt = os_name == "nt"
    if _az_problem(az_path, nt):
        return None, "bad_path"
    if not hasattr(environ, "get"):
        return None, "bad_env"
    env = {}
    for name in (ENV_NT if nt else ENV_POSIX):
        value = environ.get(name)
        if _text(value):
            env[name] = value
    args = " ".join(AZ_ARGS)
    env[TELEMETRY_OFF[0]] = TELEMETRY_OFF[1]
    if not nt:
        env["PATH"] = "/usr/bin:/bin"
        return Launch(None, [az_path] + list(AZ_ARGS), env, "/"), None
    if root is None:
        root = _system_root()
    if type(root) is not str or _SYSTEM_ROOT.match(root) is None:
        return None, "bad_env"
    root = root.rstrip("\\")
    if len(root) <= 2:
        return None, "bad_env"
    system32 = ntpath.join(root, "System32")
    cmd = ntpath.join(system32, "cmd.exe")
    env["SystemRoot"] = root
    env["ComSpec"] = cmd
    env["PATH"] = system32 + ";" + root
    env["PATHEXT"] = _FIXED_PATHEXT
    env["NoDefaultCurrentDirectoryInExePath"] = "1"
    if ntpath.basename(az_path).lower() == "az.cmd":
        return Launch(cmd, '"' + cmd + '" /d /s /c ""' + az_path + '" ' + args + '"', env, root), None
    return Launch(az_path, '"' + az_path + '" ' + args, env, root), None


def _run(launch, timeout, max_bytes):
    """Lanza `launch` sin shell, stdin cerrado, con plazo y tope por flujo. Devuelve Result (bytes sin decodificar)."""
    flags = 0
    job = None
    if os.name == "nt":
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        job = ui_jobs.WinJob()
        if job.handle is None:
            job.close()
            raise AzTokenError("job")
    failed = False
    try:
        proc = subprocess.Popen(launch.command, executable=launch.executable, shell=False,
                                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                env=launch.env, cwd=launch.cwd, bufsize=0, creationflags=flags,
                                start_new_session=(os.name != "nt"))
    except (OSError, ValueError, subprocess.SubprocessError):
        failed = True
    if failed:
        if job is not None:
            job.close()
        raise AzTokenError("spawn")
    readers = []
    overflow = threading.Event()
    timed_out = False
    finished = False
    stdout = b""
    stderr = b""
    contained = True
    try:
        if job is not None:
            contained = job.assign(proc)
        if contained:
            readers = [ui_jobs.Reader(proc.stdout, max_bytes, overflow),
                       ui_jobs.Reader(proc.stderr, max_bytes, overflow)]
            for reader in readers:
                reader.start()
            deadline = time.monotonic() + timeout
            exit_deadline = None
            while True:
                if overflow.is_set():
                    break
                now = time.monotonic()
                if proc.poll() is not None:
                    if exit_deadline is None:
                        exit_deadline = now + EXIT_GRACE
                    if now >= exit_deadline or not any(r.is_alive() for r in readers):
                        break
                elif now >= deadline:
                    timed_out = True
                    break
                time.sleep(ui_jobs.POLL)
        finished = True
    except BaseException:
        ui_jobs.kill_tree(proc, job)
        raise
    finally:
        stuck = False
        try:
            ui_jobs.kill_tree(proc, job)
            if job is not None:
                job.close()
            try:
                proc.wait(timeout=ui_jobs.JOIN_GRACE)
            except subprocess.TimeoutExpired:
                pass
            for reader in readers:
                if reader.ident is not None:
                    reader.join(ui_jobs.JOIN_GRACE)
            stuck = any(r.is_alive() for r in readers)
            if finished and contained and not stuck:
                stdout = b"".join(readers[0].parts)
                stderr = b"".join(readers[1].parts)
        finally:
            try:
                for reader in readers:
                    reader.parts = []
            finally:
                # no se cierra el flujo de un lector vivo (es daemon): cerrarlo podria bloquear
                alive = [r.is_alive() for r in readers] or [False, False]
                for stream, busy in zip((proc.stdout, proc.stderr), alive):
                    if busy:
                        continue
                    try:
                        stream.close()
                    except (OSError, ValueError):
                        pass
    if not contained:
        raise AzTokenError("job")
    if stuck:
        raise AzTokenError("timeout" if timed_out else "job")
    return Result(proc.returncode, stdout, stderr, timed_out, overflow.is_set())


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


def _parse(data):
    """JSON estricto de los bytes de stdout: (ok, objeto)."""
    value = None
    ok = False
    try:
        text = data.decode("utf-8")
        if _depth_ok(text):
            value = json.loads(text, object_pairs_hook=_pairs, parse_constant=_constant)
            ok = True
    except (ValueError, RecursionError):
        ok = False
    return ok, value


def _expiry(obj):
    """Caducidad en segundos desde la epoca, o None si la forma no es la esperada."""
    raw = obj.get("expires_on")
    if "expires_on" in obj:
        if type(raw) is int and 0 < raw < EXPIRES_ON_MAX:
            return float(raw)
        return None
    local = obj.get("expiresOn")
    if type(local) is str and _LOCAL_TIME_RE.match(local) is not None:
        fmt = "%Y-%m-%d %H:%M:%S.%f" if "." in local else "%Y-%m-%d %H:%M:%S"
        try:
            return datetime.datetime.strptime(local, fmt).timestamp()
        except (ValueError, OverflowError, OSError):
            return None
    return None


def _shape(obj):
    """(token, expires_at, tenant) de la salida ya parseada, o None. No hace falta que traiga mas campos."""
    if type(obj) is not dict:
        return None
    token = obj.get("accessToken")
    if type(token) is not str or len(token) > TOKEN_MAX or _JWT_RE.match(token) is None:
        return None
    kind = obj.get("tokenType")
    if "tokenType" in obj and kind != "Bearer":
        return None
    expires = _expiry(obj)
    if expires is None:
        return None
    tenant = obj.get("tenant")
    if type(tenant) is not str or _GUID_RE.match(tenant) is None:
        tenant = None
    else:
        tenant = tenant.lower()
    return token, expires, tenant


def _exit_reason(stderr, max_bytes):
    """`no_session` solo con un marcador cerrado y ninguno contradictorio en un stderr acotado y UTF-8; si no, `exit_code`."""
    if type(stderr) is not bytes or not stderr or len(stderr) > max_bytes:
        return "exit_code"
    try:
        text = stderr.decode("utf-8").lower()
    except ValueError:
        return "exit_code"
    found = any(m in text for m in SESSION_TEXTS) or any(
        re.search(m + r"(?![0-9])", text) is not None for m in SESSION_CODES)
    other = any(m in text for m in OTHER_MARKERS)
    text = None
    if found and not other:
        return "no_session"
    return "exit_code"


def _result_problem(res, max_bytes):
    if type(res) is not Result or type(res.code) is not int and res.code is not None:
        return "shape"
    if type(res.timed_out) is not bool or type(res.truncated) is not bool:
        return "shape"
    if res.timed_out:
        return "timeout"
    if res.truncated:
        return "too_big"
    if res.code is None:
        return "exit_code"
    if type(res.code) is int and res.code != 0:
        return _exit_reason(res.stderr, max_bytes)
    if type(res.stdout) is not bytes:
        return "shape"
    if len(res.stdout) > max_bytes:
        return "too_big"
    return None


def _guid(value):
    """El GUID en minusculas, o None si no es un `str` exacto con forma de GUID."""
    if type(value) is str and _GUID_RE.match(value) is not None:
        return value.lower()
    return None


def _claims_tid_ok(token, expected):
    """Coherencia (NO autenticidad): el payload del JWT DEBE traer `tid` y ser el GUID esperado. Sin `tid` o ilegible: False."""
    parts = token.split(".")
    if len(parts) != 3:
        return False
    seg = parts[1]
    ok = False
    try:
        raw = base64.urlsafe_b64decode(seg + "=" * (-len(seg) % 4))
        text = raw.decode("utf-8")
        shallow = _depth_ok(text)
        if shallow:
            claims = json.loads(text, object_pairs_hook=_pairs, parse_constant=_constant)
            if type(claims) is dict:
                ok = "tid" in claims and _guid(claims["tid"]) == expected
            claims = None
    except (ValueError, RecursionError):
        ok = False
    return ok


def get_checked_token(az_path, expected_tenant, environ=None, runner=None, clock=None, timeout=AZ_TIMEOUT,
                      max_bytes=MAX_OUTPUT, zones=None):
    """Pide el token a az, comprueba el inquilino sobre ESE token y lo entrega como AzToken. Todo fallo es AzTokenError."""
    reason = None
    launch = None
    expected = _guid(expected_tenant)
    if expected is None:
        raise AzTokenError("tenant_config")
    res = None
    shaped = None
    creds = None
    result = None
    try:
        if (type(timeout) not in (int, float) or isinstance(timeout, bool) or not 0 < timeout <= ui_jobs.MAX_TIMEOUT
                or type(max_bytes) is not int or isinstance(max_bytes, bool) or not 0 < max_bytes <= ui_jobs.MAX_STREAM_BYTES
                or (runner is not None and not callable(runner)) or (clock is not None and not callable(clock))):
            reason = "bad_input"
        if reason is None:
            source = _read_env() if environ is None else environ
            if zones is not None:
                reason = _zone_reason(source, zones)
            if reason is None:
                launch, reason = _plan(az_path, source, os.name)
            source = None
        if reason is None:
            res = _launch(runner or _run, launch, timeout, max_bytes)
            reason = _result_problem(res, max_bytes)
        if reason is None:
            ok, obj = _parse(res.stdout)
            res = None
            shaped = _shape(obj) if ok else None
            obj = None
            if shaped is None:
                reason = "shape"
        if reason is None:
            now = _now(clock)
            if now is None:
                reason = "bad_input"
            elif shaped[1] - now < MIN_VALIDITY:
                reason = "expired"
        if reason is None and (shaped[2] != expected or not _claims_tid_ok(shaped[0], expected)):
            reason = "tenant_check"
        if reason is None:
            try:
                creds = sl_msauth.MsCredentials(shaped[0])
            except sl_msauth.MsAuthError:
                creds = None
                reason = "shape"
        if reason is None:
            result = AzToken(creds, shaped[1], shaped[2])
    finally:
        res = None
        shaped = None
        creds = None
    if reason is not None:
        raise AzTokenError(reason)
    return result


def _now(clock):
    """Hora actual en segundos, o None si el reloj falla o no da un numero finito. Un fallo del reloj no escapa."""
    try:
        value = (clock or time.time)()
    except Exception:
        return None
    if type(value) not in (int, float) or isinstance(value, bool) or not math.isfinite(value):
        return None
    return value


def _launch(runner, launch, timeout, max_bytes):
    """Llama al ejecutor. Un fallo del ejecutor (que no sea AzTokenError ni un error de programa) es `spawn`; no se repite su texto."""
    failed = False
    out = None
    try:
        out = runner(launch, timeout, max_bytes)
    except (AzTokenError, AttributeError, NameError, ImportError):
        raise
    except Exception:
        failed = True
    if failed:
        raise AzTokenError("spawn")
    return out


def _zone_reason(source, zones):
    """Motivo o None: perfil o AZURE_CONFIG_DIR dentro de cwd, proyecto o clon (`profile`) y configuracion del proyecto (`project_env`)."""
    if type(zones) not in (tuple, list) or len(zones) != 3 or not hasattr(source, "get"):
        return "bad_input"
    for zone in zones:
        if type(zone) is not str or not zone or "\x00" in zone:
            return "bad_input"
    values = [source.get("USERPROFILE"), source.get("HOME"), source.get(ENV_CHECK[0])]
    drive = source.get("HOMEDRIVE")
    tail = source.get("HOMEPATH")
    if type(drive) is str and type(tail) is str and (drive or tail):
        values.append(drive + tail)
    reason = None
    try:
        for value in values:
            if type(value) is str and value != "" and sl_azcli.in_zone(value, zones[0], zones[1], zones[2]):
                reason = "profile"
                break
    except sl_azcli.AzError:
        reason = "profile"
    if reason is None and sl_azguard.check_project(zones[1], zones[0]) is not None:
        reason = "project_env"
    return reason
