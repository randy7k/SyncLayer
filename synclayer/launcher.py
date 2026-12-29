"""Lanzador de los comandos /sl-* de SyncLayer (Fase 8, T9).

Se ejecuta con `python -I -B ~/.claude/synclayer/launcher.py <subcomando> [argumentos]`. Solo biblioteca estandar y
ningun import del clon: localiza el clon con el puntero `<destino>/synclayer-source.json` (lo escribe install.ps1) y
delega en `<clon>/tools/sl_cli.py` con una lista de argumentos, sin shell.

Reglas:
- El destino es la carpeta padre de la carpeta de este archivo (de `__file__`): nunca sale de HOME, de
  USERPROFILE, del directorio actual ni de un argumento.
- Subcomandos: los seis de siempre y `clear` (Fase 10, T1: borra el archivo de traspaso de /sl-clear en dos pasos con huella;
  `--confirm` con 12 hex ya lo admite args_valid tras cualquier subcomando y sl_cli rechaza con exit 2 lo que `clear` no define).
  Fase 13A, T3: `prd` (estado del PRD del producto y `prd approve [--confirm HUELLA]`, en dos pasos con huella); su gramatica cabe en el
  alfabeto de valores y en MAX_ARGS sin cambios (`approve` es un valor de [a-z0-9_/-]).
  Fase 13A, T4: `backlog` (tablero y comprobacion de las tarjetas del producto; `backlog admit` y `backlog cancel CLAVE`, cada una en dos
  pasos con huella); la clave (`c07`) y los modos caben en el mismo alfabeto, y la forma mas larga (`backlog cancel c2000 --confirm HUELLA`)
  cabe en MAX_ARGS.
  Fase 13A, T5: `sprint` (planificacion: `sprint add CLAVE`, `sprint drop CLAVE`, `sprint set budget N`, `sprint set days N|-`, `sprint set branch NOMBRE` y
  `sprint start [--confirm HUELLA]`, esta en dos pasos con huella); todo cabe en el mismo alfabeto y en MAX_ARGS (la mas larga, `sprint set
  budget N --show-paths`, tiene 5 elementos).
  Fase 13A, T6: `sprint move CLAVE (todo|doing|done)` y `sprint next` (mismo alfabeto; `sprint move c07 doing --show-paths` tiene 5 elementos).
  Fase 13A, T7 y T8: `sprint measure` (un paso) y `sprint close [--confirm HUELLA]` (dos pasos con huella); mismo alfabeto y mismo MAX_ARGS.
  Fase 13B, T2: `release` (estado), `release init NOMBRE`, `release cut (major|minor|patch)` y `release remote NOMBRE`, los tres ultimos en dos pasos
  con huella; mismo alfabeto. `release remote NOMBRE --confirm HUELLA --show-paths` tiene 6 elementos y MAX_ARGS lo rechaza (limite conocido).
  Sprint s1, c05, T5: `board` (integracion con el tablero: `board`, `board init LISTA [--confirm HUELLA]`, `board read --confirm HUELLA` y
  `board write CLAVE --confirm HUELLA`); LISTA son 24 hex en minuscula y caben en el alfabeto; `board write cNN --confirm HUELLA --show-paths` y
  `board init LISTA --confirm HUELLA --show-paths` tienen 6 elementos y MAX_ARGS los rechaza (limite conocido, como `release remote`). SOLO para `board`, child_env pasa al hijo las dos variables de BOARD_ENV_NAMES (credenciales de Trello, si existen, sin
  NUL y no vacias); a ningun otro subcomando, y nunca se imprimen ni se validan aqui (las valida sl_trello en el clon; este archivo no importa nada).
  Sprint s5, c34: `planner` (`planner login` y `planner login poll`, el inicio de sesion de Microsoft Graph en dos pasos); caben en el alfabeto y
  en MAX_ARGS. SOLO para `planner`, child_env pasa al hijo las variables de PLANNER_ENV_NAMES (inquilino, identificador de cliente, no
  secretos, y, desde la tarjeta c38, SYNCLAYER_PLANNER_TOKEN_SOURCE, que elige la fuente del token: esa viaja tambien vacia, y con un NUL viaja un marcador fijo para que falle cerrado; las otras siguen las reglas de `board`); a
  ningun otro subcomando. Sprint s7, c43 (A1): con la fuente `azcli` exacta, `planner` recibe ademas el PATH del usuario bajo SYNCLAYER_PLANNER_USER_PATH
  (solo para localizar `az`; texto sin NUL, no vacio, hasta 32767 caracteres); ningun otro subcomando ni fuente.
  Sprint s6, c37 (T9): `planner init PLAN BUCKET [--confirm HUELLA]`, `planner read --confirm HUELLA` y `planner write CLAVE --confirm HUELLA`.
  Los identificadores de Planner son de 28 caracteres con MAYUSCULAS, fuera del alfabeto: SOLO en las dos posiciones de `planner init` se
  aceptan, con la regex cerrada _PLANNER_ID_RE (con `-` inicial permitido, pero nunca `--`; build_argv pone las opciones antes de `init` y el terminador `--` antes de los ids para que argparse no los lea como opcion); en ninguna otra parte se amplia el
  alfabeto. `planner init PLAN BUCKET --confirm HUELLA` tiene 6 elementos: tiene su propio tope (INIT_MAX_ARGS) y es la unica forma que lo supera;
  `planner write cNN --confirm HUELLA --show-paths` tiene 6 elementos y MAX_ARGS lo rechaza (limite conocido, como `board write`).
  Con ellos `prd`, `backlog` y `sprint` quedan completos: el lanzador no decide nada de su gramatica, solo valida el alfabeto y delega.
- Los argumentos del usuario tienen una lista cerrada y un alfabeto cerrado. `--target` y `--cwd` los fija este
  lanzador: si vienen en los argumentos, exit 2 sin lanzar nada.
- Todo mensaje es fijo y no lleva rutas ni valores recibidos. Exit 1: entorno o datos (puntero, clon); 2: uso
  incorrecto; 130: Ctrl+C; el resto es el codigo de sl_cli.
- El origen del puntero se valida con la misma definicion que install.ps1 (Get-SourceProblem para el texto y, desde la
  Fase 11, T2, Get-SourceDiskProblem para el disco): unidad local con letra y barra invertida, de tipo fijo, sin
  controles C0, DEL ni C1, sin la categoria Unicode Format, sin componentes que terminen en punto o espacio, sin
  UNC ni prefijo de dispositivo, ningun componente que sea enlace o punto de reanalisis y rechazo de los caracteres invisibles (categorias Cf, Zl, Zp, Cc, Cn, Co y Cs y
  los selectores de variante), de U+034F y de los caracteres <>"|?* y de un ':' despues de la unidad (flujos alternos
  de NTFS). Este lanzador lo aplica ademas dos veces, antes y despues de resolver la ruta con realpath (el instalador
  lo hace con el nombre largo de cada componente, que es lo que realpath devuelve). ZWNJ y ZWJ (Format) se rechazan
  aunque falseen nombres persas o indicos (decision de producto: una ruta con ellos no es un origen valido). Un limite
  que se acepta (D38): Cn sale de las tablas de .NET del instalador, mas viejas que las de Python, asi que el
  instalador puede rechazar caracteres que el lanzador acepta. El instalador rechaza lo que rechaza el lanzador salvo
  casos no verificados: unidades de subst, carpetas de OneDrive con marcadores en la nube y rutas largas. Rama POSIX
  sin verificar.
- Dos grupos de rechazo, con mensaje distinto: los de "source" (ruta sin unidad local con letra, controles, categoria
  Format, componente que termina en punto o espacio, unidad de red, componente que no existe) dan el mensaje generico
  de puntero invalido ("reinstala" lo arregla); los de "source_strict" (clon bajo un enlace o punto de reanalisis,
  ':' o <>"|?* en la ruta, categorias Zl, Zp, Cs, Co y Cn, selectores de variante y U+034F, unidad que no es de tipo
  fijo, los veinte Cf de _STRICT_CF) dan MSG_SOURCE_STRICT y mandan a mover el clon. Desde la Fase 11 (T1 y T2) el
  instalador rechaza todo lo anterior antes de escribir el puntero (D37), asi que un puntero que el lanzador rechaza
  solo puede venir de un instalador anterior a la Fase 11 o de un clon que paso a estar bajo un enlace o en otra unidad
  despues de instalar: por eso se conservan los dos grupos de mensaje (D39). Para una junction basta con correr
  install.ps1 desde la ruta real (la del destino de la junction): el puntero queda sin enlaces y no hace falta mover
  nada. Con un instalador anterior, el puntero puede traer uno de esos casos: el mensaje estricto lo dice.
  Los Cf se reparten asi: ZWNJ y ZWJ (U+200C, U+200D), U+E0001 y U+1D173 dan "source"; los veinte de _STRICT_CF
  (U+0890, U+0891, U+08E2, U+110CD y U+13430 a U+1343F: las tablas Unicode de .NET en Windows PowerShell 5.1 son mas
  viejas que las de Python) dan "source_strict": el instalador de la Fase 11 los rechaza tambien por punto de codigo.
- Solo se acepta una unidad de tipo DRIVE_FIXED (3 de GetDriveTypeW). Se rechazan 0 (desconocida), 2 (extraible), 5
  (CD), 6 (disco RAM) y una consulta que falla (falla cerrado) con el mensaje estricto, y 1 (letra inexistente, sin
  raiz) y 4 (red) con el generico: el instalador (Get-SourceDiskProblem) rechaza ya todo lo que no sea fijo. T12 lo lleva al README.
- El interprete es sys.executable (o sys._base_executable dentro de un venv, solo si es absoluto, existe y, en Windows,
  es .exe, igual que _job_python de tools/ui_server.py); debe ser una ruta absoluta y, en Windows, un .exe.
- El hijo tiene plazo propio (RUN_TIMEOUT, 580 s: mas que APPLY_TIMEOUT de sl_cli y menos que los 600 s de la
  herramienta Bash); subprocess.run mata al hijo directo al vencer. Un codigo de salida fuera de 0 a 255 se informa como 1.
- Este lanzador NO crea un Job Object propio: no lo necesita mientras ui_jobs.run_job sea el unico camino de sl_cli a
  un proceso hijo (el verificador estatico de las pruebas de sl_cli lo exige); el hijo directo de este lanzador es
  sl_cli y subprocess.run lo mata al vencer el plazo.
"""

import json
import os
import re
import stat
import subprocess
import sys
import unicodedata

# Solo como programa: importar el modulo (las pruebas) no toca el limite del proceso.
if __name__ == "__main__":
    sys.tracebacklimit = 0

SUBCOMMANDS = ("status", "level", "alias", "plans", "dryrun", "apply", "clear", "prd", "backlog", "sprint", "release", "board", "planner")
OPTION_FLAGS = ("--global", "--inherit", "--show-paths")
CONFIRM_FLAG = "--confirm"
MAX_ARGS = 5
INIT_MAX_ARGS = 6   # solo `planner init PLAN BUCKET --confirm HUELLA` (T9, c37); con --show-paths serian 7 y se rechaza
RUN_TIMEOUT = 580
POINTER_NAME = "synclayer-source.json"
POINTER_MAX_BYTES = 65536
_VALUE_RE = re.compile(r"[a-z0-9_/-]{1,64}\Z")
_TOKEN_RE = re.compile(r"[0-9a-f]{12}\Z")
# Solo en las dos posiciones de `planner init` (ver args_valid). Admite `-` inicial (los ids reales de Graph pueden empezar por `-`), pero un
# id que empiece por `--` nunca llega aqui: args_valid lo trata como opcion y lo rechaza (limite declarado: un id con `--` inicial se
# rechaza; no se ha visto ninguno, pero no esta descartado). Para que un id `-...` no lo lea argparse como opcion, build_argv pone las
# opciones antes de `init` y el terminador `--` justo antes de PLAN y BUCKET.
_PLANNER_ID_RE = re.compile(r"[A-Za-z0-9_-]{28}\Z")

MSG_USAGE = "uso incorrecto: argumentos no validos para este comando"
MSG_POINTER = "no se pudo leer el puntero al clon de SyncLayer; reinstala desde el clon"
MSG_SOURCE = "el puntero al clon de SyncLayer no es valido; reinstala desde el clon"
MSG_SOURCE_STRICT = ("el clon esta bajo un enlace o punto de reanalisis, en una unidad no fija, o su ruta tiene caracteres "
                     "no admitidos; mueve el clon a una ruta normal y reinstala")
MSG_PYTHON = "no se pudo determinar el interprete de Python para lanzar el comando"
MSG_TIMEOUT = "el comando de SyncLayer excedio el plazo y se detuvo; el usuario puede ver el estado con /sl-dryrun"
MSG_INTERRUPTED = "la instalacion pudo quedar a medias; el usuario puede ver el estado con /sl-dryrun"
MSG_CLONE = "no se encuentra el clon de SyncLayer; reinstala desde el clon"
MSG_CWD = "no se pudo determinar el directorio de trabajo"
MSG_SPAWN = "no se pudo lanzar el comando de SyncLayer"
MESSAGES = {"usage": MSG_USAGE, "pointer": MSG_POINTER, "source": MSG_SOURCE, "source_strict": MSG_SOURCE_STRICT,
            "clone": MSG_CLONE, "cwd": MSG_CWD, "spawn": MSG_SPAWN, "python": MSG_PYTHON, "timeout": MSG_TIMEOUT,
            "interrupted": MSG_INTERRUPTED}
EXIT_CODES = {"usage": 2}

# Mismos nombres que JOB_ENV_NAMES de tools/ui_server.py (copiados: este archivo no importa nada del clon).
ENV_NAMES = ("SystemRoot", "SystemDrive", "windir", "TEMP", "TMP", "TMPDIR", "HOME", "USERPROFILE", "HOMEDRIVE",
             "HOMEPATH", "APPDATA", "LOCALAPPDATA", "ProgramData", "ProgramFiles", "ProgramFiles(x86)",
             "ProgramW6432", "COMPUTERNAME", "USERNAME", "USERDOMAIN", "PROCESSOR_ARCHITECTURE",
             "NUMBER_OF_PROCESSORS", "OS", "PATHEXT", "LANG", "LC_ALL")
ENV_EXTRA_NAMES = ("CLAUDE_CODE_SUBAGENT_MODEL_FORCE", "CLAUDE_CODE_EFFORT_LEVEL")
# Copia de sl_trello.ENV_KEY y ENV_TOKEN (atada por prueba): solo las recibe el hijo del subcomando `board`.
BOARD_ENV_NAMES = ("SYNCLAYER_TRELLO_KEY", "SYNCLAYER_TRELLO_TOKEN")
# Copia de sl_msauth.ENV_TENANT, ENV_CLIENT_ID y ENV_TOKEN_SOURCE (tres nombres, atados por prueba): solo las recibe el hijo del
# subcomando `planner` (LOCALAPPDATA ya esta en ENV_NAMES para todos los subcomandos).
PLANNER_ENV_NAMES = ("SYNCLAYER_PLANNER_TENANT", "SYNCLAYER_PLANNER_CLIENT_ID", "SYNCLAYER_PLANNER_TOKEN_SOURCE")
# c38: la fuente del token falla CERRADA. Solo para esta variable, si existe como texto se pasa aunque este VACIA (el hijo la rechaza como
# valor no reconocido, en vez de caer al codigo de dispositivo); con NUL se pasa este marcador fijo, que ninguna fuente reconoce.
PLANNER_SOURCE_NAME = PLANNER_ENV_NAMES[2]
INVALID_SOURCE_MARK = "invalid-source"
SOURCE_AZCLI_VALUE = "azcli"
# c43 (A1): copia de sl_msauth.ENV_USER_PATH y USER_PATH_MAX (atadas por prueba). Con el subcomando `planner` y SOLO si la fuente es `azcli` EXACTO, el
# lanzador entrega al hijo el PATH real del usuario bajo este nombre (texto sin NUL, no vacio, hasta USER_PATH_MAX); el PATH del hijo sigue
# reducido a carpetas del sistema. La variable no se reenvia desde el entorno: solo la arma el lanzador. Ningun otro subcomando la recibe.
PLANNER_USER_PATH_NAME = "SYNCLAYER_PLANNER_USER_PATH"
USER_PATH_MAX = 32767

_REPARSE_POINT = 0x400
_STRICT_CATEGORIES = frozenset(("Cs", "Co", "Cn", "Zl", "Zp"))
# Cf que Get-SourceProblem en Windows PowerShell 5.1 no rechaza (ver el docstring): el lanzador los rechaza con
# MSG_SOURCE_STRICT, no con el mensaje de "reinstala".
_STRICT_CF = frozenset([0x0890, 0x0891, 0x08E2, 0x110CD] + list(range(0x13430, 0x13440)))
_INVISIBLE = frozenset([0x034F, 0x180B, 0x180C, 0x180D, 0x180F] + list(range(0xFE00, 0xFE10)) +
                       list(range(0xE0100, 0xE01F0)))
_BAD_NAME_CHARS = frozenset('<>"|?*')
_BACKSLASH = chr(92)
if os.name == "nt":
    _ROOT_RE = re.compile(r"[A-Za-z]:\\")
else:
    _ROOT_RE = re.compile(r"/(?!/)")


class LauncherError(Exception):
    """Fallo con motivo de MESSAGES; el mensaje no lleva datos."""

    def __init__(self, reason):
        Exception.__init__(self, reason)
        self.reason = reason


def _say(text, stream=None):
    stream = sys.stderr if stream is None else stream
    data = (text + "\n").encode("utf-8")
    buffer = getattr(stream, "buffer", None)
    if buffer is not None:
        buffer.write(data)
        buffer.flush()
    else:
        stream.write(text + "\n")
        stream.flush()


# --- argumentos del usuario: lista cerrada y alfabeto cerrado ---

def args_valid(args):
    """True solo si los argumentos del usuario caben en la lista cerrada: de 1 a MAX_ARGS elementos; el primero un
    subcomando; el resto, valores de [a-z0-9_/-]{1,64} (un valor no empieza por '-' salvo el '-' solo, que quita una
    clave), opciones de OPTION_FLAGS y la pareja --confirm con 12 hex en minuscula. Sin repetidos. Nada fuera de ahi
    (--target, --cwd, -h, abreviaturas) pasa. Unica excepcion: en `planner init ID ID [opciones]` los dos ids (posiciones 2 y 3) son de 28
    caracteres [A-Za-z0-9_-] con `-` inicial permitido (un `--` inicial se rechaza) y no admite otros valores."""
    # `planner init PLAN BUCKET --confirm HUELLA` tiene 6 elementos: es la unica forma con un tope propio (INIT_MAX_ARGS)
    limit = INIT_MAX_ARGS if type(args) is list and args[:2] == ["planner", "init"] else MAX_ARGS
    if type(args) is not list or not 1 <= len(args) <= limit:
        return False
    if any(type(a) is not str for a in args):
        return False
    if args[0] not in SUBCOMMANDS:
        return False
    seen = set()
    init = args[0] == "planner" and len(args) > 1 and args[1] == "init"
    start = 1
    if init:
        # Con `init` en el indice 1: los dos ids van en las posiciones 2 y 3 y solo despues opciones (--show-paths, --confirm H; tambien
        # pasan --global e --inherit, de OPTION_FLAGS, y sl_cli los rechaza con exit 2 sin leer nada). Sin ids (`planner init`, o solo
        # opciones) tambien pasa y sl_cli lo rechaza con exit 2; un solo id, un id fuera de su regla o un valor de mas no pasan.
        if len(args) > 2 and not args[2].startswith("--"):
            if (len(args) < 4 or args[3].startswith("--") or _PLANNER_ID_RE.match(args[2]) is None
                    or _PLANNER_ID_RE.match(args[3]) is None):
                return False
            start = 4
        else:
            start = 2
    i = start
    while i < len(args):
        a = args[i]
        if a == CONFIRM_FLAG:
            if CONFIRM_FLAG in seen or i + 1 >= len(args) or not _TOKEN_RE.match(args[i + 1]):
                return False
            seen.add(CONFIRM_FLAG)
            i += 2
            continue
        if a.startswith("--"):
            if a not in OPTION_FLAGS or a in seen:
                return False
            seen.add(a)
        elif init:
            return False
        elif a == "-" or (not a.startswith("-") and _VALUE_RE.match(a)):
            pass
        else:
            return False
        i += 1
    return True


# --- origen valido (misma definicion que Get-SourceProblem, mas lo que paso a T9) ---

def _is_link(info):
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info, "st_file_attributes", 0) & _REPARSE_POINT)


def _text_reason(path):
    """None si el texto es valido; "source" si el instalador TAMBIEN lo rechaza; "source_strict" si solo el lanzador."""
    if type(path) is not str or path == "" or _ROOT_RE.match(path) is None:
        return "source"
    strict = False
    for ch in path:
        code = ord(ch)
        category = unicodedata.category(ch)
        if code < 32 or 127 <= code <= 159 or (category == "Cf" and code not in _STRICT_CF):
            return "source"
        if code in _INVISIBLE or code in _STRICT_CF or category in _STRICT_CATEGORIES or ch in _BAD_NAME_CHARS:
            strict = True
    for part in re.split(r"[\\/]", path):
        if part != "" and (part.endswith(".") or part.endswith(" ")):
            return "source"
    if os.name == "nt" and ":" in path[2:]:
        strict = True
    return "source_strict" if strict else None


def source_text_problem(path):
    """True si el TEXTO de la ruta no es un origen valido. Solo mira el texto (no toca el disco)."""
    return _text_reason(path) is not None


def _drive_problem(path):
    """False, "source" (letra inexistente, 1, o unidad de red, 4: el instalador tambien las rechaza) o "source_strict"
    (cualquier otra que no sea DRIVE_FIXED, 3, incluida la desconocida, 0). Una consulta que falla se rechaza (falla
    cerrado)."""
    if os.name != "nt":
        return False
    try:
        import ctypes
        kind = ctypes.windll.kernel32.GetDriveTypeW(path[:3])
    except Exception:
        return "source_strict"
    if kind == 3:
        return False
    return "source" if kind in (1, 4) else "source_strict"


def _walk_problem(path):
    """False, "source" (un componente no existe) o "source_strict" (un componente, desde la raiz, es un enlace o punto
    de reanalisis)."""
    drive, rest = os.path.splitdrive(path)
    current = drive + os.sep
    prefixes = [current]
    for part in re.split(r"[\\/]+", rest):
        if part:
            current = os.path.join(current, part)
            prefixes.append(current)
    for prefix in prefixes:
        try:
            info = os.lstat(prefix)
        except (OSError, ValueError):
            return "source"
        if _is_link(info):
            return "source_strict"
    return False


def _refuse(reason):
    if reason:
        raise LauncherError(reason)


def resolve_source(path):
    """La ruta del clon ya resuelta con realpath, o lanza LauncherError('source' o 'source_strict'). Orden: texto,
    unidad (antes de tocar el disco: una unidad de red mapeada haria lstat por SMB), componentes sin reanalisis,
    realpath estricto, y el mismo texto, unidad y componentes sobre lo resuelto."""
    _refuse(_text_reason(path))
    _refuse(_drive_problem(path))
    _refuse(_walk_problem(path))
    try:
        real = os.path.realpath(path, strict=True)
    except (OSError, ValueError):
        raise LauncherError("source") from None
    _refuse(_text_reason(real))
    _refuse(_drive_problem(real))
    _refuse(_walk_problem(real))
    return real


# --- puntero ---

def _no_duplicates(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError("clave repetida")
        out[key] = value
    return out


def _no_constant(_name):
    raise ValueError("constante no permitida")


def read_source(claude_dir):
    """El campo `source` del puntero de `claude_dir`, sin validarlo. Lectura unica con tope, sin enlaces, UTF-8 estricto,
    JSON estricto y forma exacta {"schema": 1, "source": texto}. Lanza LauncherError('pointer')."""
    path = os.path.join(claude_dir, POINTER_NAME)
    fd = None
    try:
        before = os.lstat(path)
        if _is_link(before) or not stat.S_ISREG(before.st_mode):
            raise LauncherError("pointer")
        flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
        fd = os.open(path, flags)
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or not os.path.samestat(before, info):
            raise LauncherError("pointer")
        chunks = []
        total = 0
        while total <= POINTER_MAX_BYTES:
            chunk = os.read(fd, POINTER_MAX_BYTES + 1 - total)
            if not chunk:
                break
            chunks.append(chunk)
            total += len(chunk)
        data = b"".join(chunks)
    except LauncherError:
        raise
    except (OSError, ValueError):
        raise LauncherError("pointer") from None
    finally:
        if fd is not None:
            try:
                os.close(fd)
            except OSError:
                pass
    if len(data) > POINTER_MAX_BYTES:
        raise LauncherError("pointer")
    try:
        obj = json.loads(data.decode("utf-8"), object_pairs_hook=_no_duplicates, parse_constant=_no_constant)
    except (ValueError, RecursionError):
        raise LauncherError("pointer") from None
    if type(obj) is not dict or set(obj) != {"schema", "source"}:
        raise LauncherError("pointer")
    if type(obj["schema"]) is not int or obj["schema"] != 1 or type(obj["source"]) is not str:
        raise LauncherError("pointer")
    return obj["source"]


def _regular_file(path):
    try:
        info = os.lstat(path)
    except (OSError, ValueError):
        return False
    return stat.S_ISREG(info.st_mode) and not _is_link(info)


def find_clone(claude_dir):
    """(clon resuelto, ruta de sl_cli.py). Lanza LauncherError: pointer, source o clone."""
    clone = resolve_source(read_source(claude_dir))
    tools = os.path.join(clone, "tools")
    try:
        info = os.lstat(tools)
    except (OSError, ValueError):
        raise LauncherError("clone") from None
    if _is_link(info) or not stat.S_ISDIR(info.st_mode):
        raise LauncherError("clone")
    sl_cli = os.path.join(tools, "sl_cli.py")
    if not _regular_file(sl_cli) or not _regular_file(os.path.join(clone, "install.ps1")):
        raise LauncherError("clone")
    return clone, sl_cli


# --- proceso hijo ---

def child_env(environ=None, os_name=None, subcommand=None):
    """Entorno minimo: solo los nombres de ENV_NAMES (texto tal cual, sin NUL) y un PATH de carpetas del sistema, mas
    las dos variables de ENV_EXTRA_NAMES si existen y, SOLO con subcommand == "board", las de BOARD_ENV_NAMES y SOLO con "planner", las de
    PLANNER_ENV_NAMES (texto no vacio y sin NUL; salvo la fuente del token de c38, que pasa vacia y con NUL como marcador fijo invalido; el valor nunca se imprime ni se valida aqui); con "planner" y la fuente `azcli` exacta, ademas el PATH del usuario bajo PLANNER_USER_PATH_NAME (c43). Nunca PYTHONPATH, PYTHONHOME, PSModulePath ni BROWSER."""
    environ = os.environ if environ is None else environ
    os_name = os.name if os_name is None else os_name
    env = {}
    names = ENV_NAMES + ENV_EXTRA_NAMES + (BOARD_ENV_NAMES if subcommand == "board" else ()) \
        + (PLANNER_ENV_NAMES if subcommand == "planner" else ())
    for name in names:
        value = environ.get(name)
        if name == PLANNER_SOURCE_NAME:
            if type(value) is str:
                env[name] = INVALID_SOURCE_MARK if chr(0) in value else value
            continue
        if type(value) is str and value != "" and chr(0) not in value:
            env[name] = value
    if subcommand == "planner" and environ.get(PLANNER_SOURCE_NAME) == SOURCE_AZCLI_VALUE:
        user_path = environ.get("PATH")
        if type(user_path) is str and user_path != "" and chr(0) not in user_path and len(user_path) <= USER_PATH_MAX:
            env[PLANNER_USER_PATH_NAME] = user_path
    if os_name == "nt":
        root = env.get("SystemRoot")
        if root is not None:
            env["PATH"] = root + _BACKSLASH + "System32;" + root
    else:
        env["PATH"] = "/usr/bin:/bin"
    return env


def build_argv(python, sl_cli, claude_dir, cwd, args):
    """La lista que se lanza: --target y --cwd los pone el lanzador, antes de los argumentos del usuario."""
    return [python, "-I", "-B", sl_cli, "--target", claude_dir, "--cwd", cwd] + _child_args(args)


def _child_args(args):
    """Los argumentos del usuario tal cual, salvo `planner init ID ID [opciones]`: TODAS las opciones van antes de `init` y despues el
    terminador `--` y los ids (`planner [opciones] init -- ID ID`), asi los ids nunca se leen como opcion aunque empiecen por `-` y los
    posicionales opcionales de sl_cli no consumen nada antes de tiempo (Python 3.11). Por posicion: ids = args[2:4], opciones = args[4:];
    args_valid ya valido la forma."""
    args = list(args)
    if args[:2] != ["planner", "init"] or len(args) < 4 or args[2].startswith("--"):
        return args
    return args[:1] + args[4:] + [args[1], "--"] + args[2:4]


def python_executable():
    """El interprete del hijo: sys.executable, o sys._base_executable dentro de un venv si es absoluto, existe y (en
    Windows) es .exe. Debe ser una ruta absoluta y, en Windows, un .exe; si no, LauncherError('python')."""
    exe = sys.executable
    if sys.prefix != sys.base_prefix:
        base = getattr(sys, "_base_executable", None)
        if (type(base) is str and base != "" and os.path.isabs(base) and os.path.isfile(base)
                and (os.name != "nt" or base.lower().endswith(".exe"))):
            exe = base
    if type(exe) is not str or exe == "" or not os.path.isabs(exe) or (os.name == "nt" and not exe.lower().endswith(".exe")):
        raise LauncherError("python")
    return exe


def claude_dir_of(here):
    """~/.claude a partir de .../synclayer/launcher.py: la carpeta padre de la carpeta del archivo."""
    return os.path.dirname(os.path.dirname(os.path.abspath(here)))


def run(args, here):
    if not args_valid(args):
        raise LauncherError("usage")
    claude_dir = claude_dir_of(here)
    clone, sl_cli = find_clone(claude_dir)
    try:
        cwd = os.getcwd()
    except OSError:
        raise LauncherError("cwd") from None
    python = python_executable()
    argv = build_argv(python, sl_cli, claude_dir, cwd, args)
    subcommand = args[0]
    try:
        done = subprocess.run(argv, cwd=clone, env=child_env(subcommand=subcommand), stdin=subprocess.DEVNULL,
                              timeout=RUN_TIMEOUT)
    except subprocess.TimeoutExpired:
        raise LauncherError("timeout") from None
    except (OSError, ValueError):
        raise LauncherError("spawn") from None
    code = done.returncode
    return code if type(code) is int and 0 <= code <= 255 else 1


def main(argv=None, here=None):
    """Devuelve el codigo de salida. `here` solo lo cambian las pruebas; sale de __file__, nunca de un argumento."""
    args = []
    try:
        args = list(sys.argv[1:] if argv is None else argv)
        return run(args, __file__ if here is None else here)
    except LauncherError as exc:
        _say(MESSAGES.get(exc.reason, MSG_USAGE))
        return EXIT_CODES.get(exc.reason, 1)
    except KeyboardInterrupt:
        if args[:1] == ["apply"] and CONFIRM_FLAG in args:
            _say(MSG_INTERRUPTED)
        return 130
    except Exception as exc:
        _say("error inesperado: %s" % type(exc).__name__)
        return 1


if __name__ == "__main__":
    sys.exit(main())
