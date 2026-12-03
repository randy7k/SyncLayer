"""CLI de los comandos /sl-* de SyncLayer (Fase 8, T6 a T8: lectura, gramatica, escritura de la configuracion, ensayo
y aplicar).
Solo biblioteca estandar, ASCII.

    python -I -B tools/sl_cli.py --target DIR [--cwd DIR] [--show-paths] status
    python -I -B tools/sl_cli.py --target DIR [--cwd DIR] level                 muestra
    python -I -B tools/sl_cli.py --target DIR [--cwd DIR] level (N | -) --global
    python -I -B tools/sl_cli.py --target DIR alias [ROL [ALIAS | -]]
    python -I -B tools/sl_cli.py --target DIR plans [CARPETA | -]
    python -I -B tools/sl_cli.py --target DIR [--cwd DIR] dryrun [--global]
    python -I -B tools/sl_cli.py --target DIR [--cwd DIR] apply [--global] [--confirm TOKEN]

La UNICA escritura de este modulo es ui_config.write_config(target, data, etag) (T7), sin el parametro de
reemplazo (queda falso): no hay forma de reemplazar un archivo que no se entiende (lo arregla el usuario, a mano o con la UI). No abre
ningun archivo para escribir por su cuenta. El UNICO camino a un proceso hijo es ui_jobs.run_job (T8), en dos funciones
fijas: _run_ensayo (install.ps1 con -DryRun, ui_jobs.build_dryrun_argv) y _run_install (la instalacion real,
build_apply_argv de este modulo: sin -DryRun y sin ningun otro parametro posible), con el entorno minimo de la UI local
(ui_server.job_env), PowerShell por su ruta fija (ui_server.resolve_powershell) y cwd=REPO_ROOT. `status` y las formas
sin argumento de level, alias y plans muestran el estado; `status` corre el ensayo para la linea `Pendiente de aplicar`.
`dryrun` muestra el ensayo. `apply` va en dos llamadas: sin --confirm muestra el ensayo y, solo si salio 0, la huella
del plan (12 hex); `apply --confirm HUELLA` NO corre el ensayo: recalcula la huella y, si difiere, sale con 1 sin
lanzar nada; si coincide, la recalcula otra vez justo antes de lanzar y entonces lanza UN solo proceso, la instalacion.
La huella es UNA sola (SHA-256 de entradas canonicas, 12 hex) sobre el alcance, el destino como ruta (normcase: dos
destinos distintos dan huellas distintas aunque esten vacios), el etag de la configuracion, el hash del estado
instalado, el de install-manifest.json y el de install.ps1. No es criptografica: ata lo que se aplica a lo que se vio.
NO ata el destino instalado ni el contenido de los archivos instalados (un agente editado o borrado a mano no cambia la
huella: la proteccion es del instalador, exit 3 MODIFICADO, arbol intacto). Si install.ps1 o install-manifest.json es un
enlace, no es archivo, falta o no se lee, apply y apply --confirm salen con 1 (MSG_FILES_UNREADABLE) sin lanzar nada. Un archivo de mas de 64 KiB (ui_config.CONFIG_MAX_BYTES; install.ps1 pesa unos 140 KB) se lee solo hasta
el tope: su contenido entra por el hash del prefijo y el resto por el sello (tamano, mtime_ns) que devuelve el lector;
un cambio mas alla del tope que conserve tamano y fecha no se ve. Tocar la fecha de install.ps1 (un checkout) cambia la
huella: se repite apply. Limites: queda una ventana entre la ultima comprobacion y el momento en que install.ps1 lee
los archivos (no hay candado entre procesos: escribir un archivo en el destino romperia que el ensayo no cambia el
arbol), y /sl-apply nunca confirma por su cuenta: quien puede encadenar apply y apply --confirm (el propio modelo)
aplica el plan sin pausa; la barrera de la huella ata el plan, no la voluntad del usuario. APPLY_TIMEOUT (540 s) deja
margen bajo el limite de 600 s de la herramienta Bash: la skill de T10 debe fijar timeout 600000 en esa llamada. Si la
instalacion se corta (plazo, tope, JobError "job") se reenvia la salida parcial y sale MSG_HALF_DONE, solo si el
proceso llego a lanzarse (un JobArgError o un JobError anterior al lanzamiento, como "spawn", no lo imprime). Con
Ctrl+C sale MSG_HALF_DONE y 130, sin salida parcial: ui_jobs.run_job mata el arbol y relanza sin devolver nada
(pendiente: un codigo de salida propio para "lanzado y cortado" no encaja en la tabla de codigos de abajo y no se
invento). La salida de
los hijos se reenvia sin las rutas del destino ni del clon (<destino>, <clon>), tal cual y en su forma escapada por
Format-Safe de install.ps1 (barra-u-hex por unidad UTF-16), salvo con --show-paths, normalizando CRLF y escapando todo
caracter de control o invisible. Tambien se ocultan HOME y USERPROFILE del entorno del hijo como <home> (el aviso de
install.ps1 imprime el HOME de PowerShell, tambien con separadores mezclados): cada ruta es una regex de sus segmentos
unidos por una o mas barras de cualquier tipo, en su forma tal cual y en la de Format-Safe; destino y clon tienen
prioridad sobre <home>. Un valor de HOME de menos de dos segmentos no se oculta. Al hijo se le pasa el entorno minimo de la UI (ui_server.job_env) mas CLAUDE_CODE_SUBAGENT_MODEL_FORCE y
CLAUDE_CODE_EFFORT_LEVEL si existen (para los avisos del instalador; nunca se imprime su valor).
`level N --global`, `level - --global`, `alias ROL ALIAS`, `alias ROL -`, `plans CARPETA` y
`plans -` cambian UNA clave de synclayer-config.json y dejan el archivo en su forma canonica (la de serialize_config);
`-` quita la clave (quitar lo que no esta no escribe y sale con 0; quitar la ultima clave deja {}).

Gramatica reservada para la Fase 9: `level N` o `level -` sin --global y `level --inherit` se rechazan (exit 1,
MSG_PROJECT_PHASE9) antes de leer nada; nunca caen a la global. `--cwd` se acepta y se valida solo como texto: su valor
no se usa en ningun sitio (ni se abre, ni se lista, ni se escribe, ni va a una lista de argumentos).

Fijar el valor que el archivo valido ya tiene no escribe (`Sin cambios: ...`, exit 0); no canonicaliza un archivo ya
valido. `Sin cambios` tampoco mira el tipo de archivo (limite aceptado): con enlace duro, quitar lo que no esta o fijar
el mismo valor sale 0 sin escribir; el exit 1 uniforme de un destino que no se puede escribir (enlace, enlace duro,
carpeta, archivo invalido) aplica solo cuando hay algo que escribir.

Codigos: 0 correcto; 1 entorno o datos (tambien el plan cambio, sin PowerShell, plazo o tope del instalador); 2 uso
incorrecto o valor invalido; 3 el instalador salio con un codigo distinto de 0 (el real va en `Instalador: codigo N`);
130 Ctrl+C. Un mensaje solo repite valores ya validados de alfabeto cerrado ([a-z0-9_/-], maximo 64 caracteres: nivel, alias,
carpeta de planes), nunca un valor sin validar ni una ruta; sin --show-paths no se imprime ninguna ruta propia.

Con `-I` Python no pone la carpeta del script en sys.path: se AGREGA al final la de este archivo (de __file__, nunca
el cwd) antes de importar ui_config. Al final y no al principio: la biblioteca estandar gana a cualquier modulo de tools/.
`--show-paths` vale antes o despues del subcomando (el lanzador pone los argumentos del usuario al final).
"""

import argparse
import hashlib
import json
import os
import re
import stat
import sys
import unicodedata

# Como programa, ningun traceback no capturado (fuera de main) imprime marcos ni rutas del clon. Solo con __main__:
# importar el modulo (las pruebas) no toca el limite del proceso.
if __name__ == "__main__":
    sys.tracebacklimit = 0


def _say(text, stream=None):
    """Una linea en bytes UTF-8 por .buffer (la consola de Windows, cp1252, rompe con print)."""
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
        stream.write(data.decode("ascii", "backslashreplace"))
    stream.flush()


MSG_LOAD = "no se pudo cargar el modulo de configuracion"

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.append(_HERE)

# La carga de ui_config y las expresiones que salen de sus constantes: un fallo sale con mensaje fijo (sin traceback ni
# la ruta del clon).
try:
    import ui_config  # noqa: E402
    import ui_jobs  # noqa: E402
    import ui_server  # noqa: E402

    _ALIAS_RE = re.compile(ui_config.ALIAS_PATTERN.replace(chr(92) + "z", chr(92) + "Z"))
    _PLANS_RE = re.compile(ui_config.PLANS_DIR_PATTERN.replace(chr(92) + "z", chr(92) + "Z"))
except KeyboardInterrupt:
    sys.exit(130)
except (Exception, SystemExit):
    _say(MSG_LOAD, sys.stderr)
    sys.exit(1)

# Texto unico del rechazo del nivel por proyecto (la Fase 9 lo retira). Las otras dos formas salen de aqui.
MSG_PROJECT_PHASE9 = "nivel por proyecto: Fase 9, no disponible"
MSG_PROJECT_HINT = ". Para la global, el usuario escribe /sl-level N --global"
MSG_WRITE_INVALID = "configuracion no valida: %s; no se escribio nada. El usuario arregla el archivo a mano o con la UI local"
MSG_REPEAT = "; el usuario vuelve a escribir el comando"
MSG_VALUE_PROBLEM = "valor invalido: %s: %s"
MSG_PENDING_APPLY = "Pendiente de aplicar: el usuario puede revisarlo con /sl-dryrun y aplicarlo con /sl-apply"
SCOPE_LINE = "Alcance: global"
MSG_NO_POWERSHELL = "no hay Windows PowerShell en su ruta fija: no se puede ejecutar el instalador"
MSG_TIMED_OUT = "el instalador no termino en el plazo y se detuvo"
MSG_TRUNCATED = "la salida del instalador paso el tope y se detuvo"
MSG_NO_CODE = "el instalador no devolvio un codigo de salida"
MSG_JOB = "no se pudo lanzar el instalador"
MSG_PLAN_TOKEN = ("Huella del plan: %s. Aplicarlo es decision del usuario: hace falta su respuesta afirmativa a la "
                  "pregunta de confirmacion de /sl-apply.")
MSG_PLAN_CHANGED = ("el plan cambio desde que se mostro: no se aplico nada. Para ver el plan nuevo, el usuario vuelve a "
                    "escribir /sl-apply")
MSG_NO_FORCE = ("/sl-apply nunca fuerza la instalacion; solo el usuario, fuera del chat, puede resolverlo corriendo "
                "install.ps1 a mano desde el clon")
MSG_HALF_DONE = "la instalacion pudo quedar a medias; el usuario puede ver el estado con /sl-dryrun"
MSG_FILES_UNREADABLE = ("no se pudo leer install.ps1 o install-manifest.json del repositorio (enlace, no es archivo o "
                        "ilegible): no se aplica nada")
MSG_HIDE_FAILED = "<salida omitida: no se pudieron ocultar las rutas>"
MSG_USAGE = "uso incorrecto: argumentos no validos para este comando"
MSG_UNKNOWN_ARGS = "argumentos no reconocidos"
MSG_TEXT = "texto invalido: no puede estar vacio, empezar por - ni llevar caracteres de control"
MSG_LEVEL = "nivel invalido: use un numero de 1 a 5 o -"
MSG_TOKEN = "huella invalida: use 12 caracteres hexadecimales en minuscula"
MSG_ROLE = "rol invalido"
MSG_ALIAS = "alias invalido: use un alias valido o -"
MSG_PLANS = "carpeta invalida: use una carpeta valida o -"
MSG_TARGET = "destino invalido: use una ruta absoluta con unidad (no UNC)"
MSG_UNKNOWN_ROLE = "rol desconocido: el primer argumento es un rol de agente"
MSG_IS_ALIAS = "ese nombre es un alias vigente; alias recibe el rol, no el alias. Tabla actual:"
MSG_MANIFEST = "no se pudo leer el manifiesto del repositorio"
MSG_INVALID_CONFIG = "configuracion no valida: %s"
MSG_PENDING_UNKNOWN = "no se pudo determinar"
SAFE_ERRORS = (MSG_TEXT, MSG_LEVEL, MSG_TOKEN, MSG_ROLE, MSG_ALIAS, MSG_PLANS, MSG_TARGET)

REPO_ROOT = os.path.dirname(_HERE)
INSTALL_SCRIPT = os.path.join(REPO_ROOT, "install.ps1")
MANIFEST_FILE = os.path.join(REPO_ROOT, "install-manifest.json")
APPLY_TIMEOUT = 540
ENV_EXTRA_NAMES = ("CLAUDE_CODE_SUBAGENT_MODEL_FORCE", "CLAUDE_CODE_EFFORT_LEVEL")
STATE_NAME = "synclayer-manifest.json"
STATE_MAX_BYTES = 65536
CONFIG_ABSENT = "no hay synclayer-config.json"
STATUS_LAST = MSG_PROJECT_PHASE9[0].upper() + MSG_PROJECT_PHASE9[1:]

_SUMMARY_RE = re.compile(r"Resumen: NUEVO=([0-9]+) IGUAL=([0-9]+) ACTUALIZAR=([0-9]+) MODIFICADO=([0-9]+) "
                         r"HUERFANO=([0-9]+)\Z")
_FLAG_RE = re.compile(r"-(?:Force|BackupDir)")
_LEVEL_RE = re.compile(r"[1-5]\Z")
_TOKEN_RE = re.compile(r"[0-9a-f]{12}\Z")
_ROLE_RE = re.compile(r"[a-z0-9_-]{1,64}\Z")
_DRIVE_RE = re.compile(r"[A-Za-z]:[\\/]")
_DEST_RE = re.compile(r"agents/[a-z0-9_-]{1,64}\.md\Z")
_ROLE_PATH_RE = re.compile(r"agents/([a-z0-9_-]{1,64})\.md\Z")


def _has_control(text):
    return any(ord(c) < 32 or 127 <= ord(c) <= 159 for c in text)


# Categorias Unicode que no se imprimen tal cual: controles (Cc), de formato (Cf: bidi, ancho cero, BOM, etiquetas),
# separadores de linea y de parrafo (Zl, Zp), de uso privado (Co), sin asignar (Cn) y sustitutos (Cs).
_ESCAPED_CATEGORIES = frozenset(("Cc", "Cf", "Zl", "Zp", "Co", "Cn", "Cs"))
# Marcas (Mn) invisibles que no son Cf: selectores de variante, junta de grafemas y selectores mongoles.
_INVISIBLE_MARKS = frozenset([0x034F, 0x180B, 0x180C, 0x180D, 0x180F] + list(range(0xFE00, 0xFE10)) +
                             list(range(0xE0100, 0xE01F0)))


def visible_escapes(text):
    """Escapa con <U+XXXX> todo caracter de las categorias Unicode Cc, Cf, Zl, Zp, Co, Cn y Cs (controles C0/C1 y DEL,
    bidi, ancho cero, BOM, U+00AD, U+2060 a U+2064, U+206A a U+206F, U+FFF9 a U+FFFB, etiquetas U+E0000 a U+E007F,
    separadores U+2028 y U+2029) y los selectores de variante y U+034F, U+180B a U+180D y U+180F. Solo salto de
    linea y tabulador pasan tal cual: el retorno (\\r) tambien se escapa, para que T8 la reuse con la salida de
    install.ps1. El repositorio es publico: una ruta o la salida de un proceso puede traer texto elegido por otro."""
    out = []
    for c in text:
        o = ord(c)
        if c in "\n\t":
            out.append(c)
        elif unicodedata.category(c) in _ESCAPED_CATEGORIES or o in _INVISIBLE_MARKS:
            out.append("<U+%04X>" % o)
        else:
            out.append(c)
    return "".join(out)


def _text_arg(value):
    if isinstance(value, str) and value and not value.startswith("-") and not _has_control(value):
        return value
    raise argparse.ArgumentTypeError(MSG_TEXT)


def _target_arg(value):
    """--target: ruta absoluta con unidad (X: y barra o contrabarra); sin UNC, sin los prefijos de dispositivo y sin
    rutas relativas. En Windows ningun ':' despues de la unidad (flujos alternos NTFS como C:\\::$INDEX_ALLOCATION
    saltarian el control de raiz de check_target). En POSIX, absoluta y sin doble barra inicial. Solo mira el texto:
    no toca el disco."""
    if isinstance(value, str) and value and not value.startswith("-") and not _has_control(value):
        if os.name == "nt":
            if _DRIVE_RE.match(value) and ":" not in value[2:]:
                return value
        elif value.startswith("/") and not value.startswith("//"):
            return value
    raise argparse.ArgumentTypeError(MSG_TARGET)


def _cwd_arg(value):
    """--cwd: solo texto (sin NUL ni controles). El valor no se usa."""
    if isinstance(value, str) and value and not _has_control(value):
        return value
    raise argparse.ArgumentTypeError(MSG_TEXT)


def _level_arg(value):
    if isinstance(value, str) and (value == "-" or _LEVEL_RE.match(value)):
        return value
    raise argparse.ArgumentTypeError(MSG_LEVEL)


def _token_arg(value):
    if isinstance(value, str) and _TOKEN_RE.match(value):
        return value
    raise argparse.ArgumentTypeError(MSG_TOKEN)


def _role_arg(value):
    if isinstance(value, str) and _ROLE_RE.match(value):
        return value
    raise argparse.ArgumentTypeError(MSG_ROLE)


def _alias_arg(value):
    if isinstance(value, str) and (value == "-" or _ALIAS_RE.match(value)):
        return value
    raise argparse.ArgumentTypeError(MSG_ALIAS)


def _plans_arg(value):
    if isinstance(value, str) and (value == "-" or (len(value) <= ui_config.PLANS_DIR_MAX_LENGTH
                                                    and _PLANS_RE.match(value))):
        return value
    raise argparse.ArgumentTypeError(MSG_PLANS)


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        # argparse repite en sus mensajes los valores recibidos: solo salen mensajes fijos nuestros.
        text = MSG_USAGE
        if message.startswith("unrecognized arguments"):
            text = MSG_UNKNOWN_ARGS
        else:
            for fixed in SAFE_ERRORS:
                if message.endswith(": " + fixed):
                    text = fixed
                    break
        self.print_usage(sys.stderr)
        _say("%s: error: %s" % (self.prog, text), sys.stderr)
        raise SystemExit(2)


def build_parser():
    parser = _Parser(prog="sl_cli.py", allow_abbrev=False,
                     description="Comandos /sl-* de SyncLayer: leer y mostrar la configuracion.")
    parser.add_argument("--target", required=True, type=_target_arg, help="carpeta de destino (la de ~/.claude)")
    parser.add_argument("--cwd", dest="cwd_ignored", default=None, type=_cwd_arg,
                        help="directorio de trabajo del lanzador (reservado: no se usa)")
    parser.add_argument("--show-paths", action="store_true", help="permite rutas en la salida")
    # Tambien tras el subcomando; SUPPRESS evita que el subparser pise el valor del raiz con False.
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--show-paths", action="store_true", default=argparse.SUPPRESS,
                        help="permite rutas en la salida")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("status", allow_abbrev=False, parents=[common], help="muestra el estado de SyncLayer")
    p = sub.add_parser("level", allow_abbrev=False, parents=[common], help="muestra o fija el nivel")
    p.add_argument("value", nargs="?", default=None, type=_level_arg)
    p.add_argument("--global", dest="is_global", action="store_true")
    # --inherit y --confirm se aceptan (y main los rechaza aqui) pero no salen en el uso: el modelo lee stderr.
    p.add_argument("--inherit", action="store_true", help=argparse.SUPPRESS)
    p.add_argument("--confirm", default=None, type=_token_arg, help=argparse.SUPPRESS)
    p = sub.add_parser("alias", allow_abbrev=False, parents=[common], help="muestra o fija el alias de un rol")
    p.add_argument("role", nargs="?", default=None, type=_role_arg)
    p.add_argument("alias", nargs="?", default=None, type=_alias_arg)
    p = sub.add_parser("plans", allow_abbrev=False, parents=[common], help="muestra o fija la carpeta de planes")
    p.add_argument("folder", nargs="?", default=None, type=_plans_arg)
    p = sub.add_parser("dryrun", allow_abbrev=False, parents=[common], help="ensayo del instalador")
    p.add_argument("--global", dest="is_global", action="store_true")
    p = sub.add_parser("apply", allow_abbrev=False, parents=[common], help="aplica el plan")
    p.add_argument("--global", dest="is_global", action="store_true")
    p.add_argument("--confirm", default=None, type=_token_arg, help=argparse.SUPPRESS)
    return parser


# --- lectura del estado instalado (tolerante, informativa; no reimplementa Read-State) ---

def _dup_free(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError("clave repetida")
        out[key] = value
    return out


def _no_constant(_name):
    raise ValueError("constante no permitida")


def read_state(target):
    """(niveles, destinos) del estado instalado o None ante cualquier rareza. niveles es el conjunto de niveles de las
    entradas (None dentro si alguna no lo trae); destinos es {rol: ruta de destino} de las entradas agents/<rol>.md.
    Solo lectura, con tope; nunca lanza por el contenido. Es INFORMATIVA: no reimplementa Read-State de install.ps1
    (su tope es 64 KiB frente a 1 MiB del instalador y tolera combinaciones de claves y de esquema que el instalador
    trataria como estado ausente). Un dest o una ruta de rol con nombre de dispositivo de Windows (ui_config.DEVICE_NAMES)
    descarta el estado, coherente con la validacion de alias."""
    # El lector endurecido de ui_config (sin seguir enlaces, identidad, tope sobre lo leido): no uno propio mas debil.
    status, raw, _stamp = ui_config.read_bounded_file(os.path.join(target, STATE_NAME))
    if status is not None or len(raw) > STATE_MAX_BYTES:
        return None
    try:
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=_dup_free, parse_constant=_no_constant)
    except (ValueError, RecursionError):
        return None
    if type(data) is not dict or data.get("schema") not in (1, 2, 3) or type(data.get("schema")) is not int:
        return None
    files = data.get("files")
    if type(files) is not list or not files:
        return None
    levels = set()
    dests = {}
    for entry in files:
        if type(entry) is not dict or type(entry.get("path")) is not str:
            return None
        # Esquema 1: sin nivel por entrada; install.ps1 (Read-State) lo migra al nivel 5.
        level = 5 if data["schema"] == 1 else entry.get("level")
        if level is not None and (type(level) is not int or not 1 <= level <= 5):
            return None
        levels.add(level)
        dest = entry.get("dest", entry["path"]) if data["schema"] == 3 else entry["path"]
        if type(dest) is not str:
            return None
        m = _ROLE_PATH_RE.match(entry["path"])
        if m:
            if not _DEST_RE.match(dest):
                return None
            if m.group(1) in ui_config.DEVICE_NAMES or dest[len("agents/"):-len(".md")] in ui_config.DEVICE_NAMES:
                return None
            dests[m.group(1)] = dest
    return levels, dests


def _installed_level(state):
    if state is None:
        return "desconocido (sin estado valido)"
    levels = state[0]
    if None in levels:
        return "desconocido (sin estado valido)"
    if len(levels) == 1:
        return str(next(iter(levels)))
    return "mezclado"


def _installed_aliases(state):
    if state is None:
        return "desconocido"
    pairs = []
    for role in sorted(state[1]):
        dest = state[1][role]
        if dest != "agents/%s.md" % role:
            pairs.append("%s -> %s" % (role, dest[len("agents/"):-len(".md")]))
    return ", ".join(pairs) if pairs else "ninguno"


def _is_file(path):
    try:
        st = os.lstat(path)
    except OSError:
        return False
    return stat.S_ISREG(st.st_mode)


# --- lineas de salida ---

def _level_line(read):
    if read.status == "invalido":
        return "Nivel de SyncLayer configurado: " + MSG_INVALID_CONFIG % read.reason
    if "level" in read.data:
        return "Nivel de SyncLayer configurado: %d (synclayer-config.json)" % read.data["level"]
    if read.status == "ausente":
        return "Nivel de SyncLayer configurado: %d (por defecto; %s)" % (ui_config.DEFAULT_LEVEL, CONFIG_ABSENT)
    return "Nivel de SyncLayer configurado: %d (por defecto; level no esta en synclayer-config.json)" % \
        ui_config.DEFAULT_LEVEL


def _aliases_text(read, roles):
    aliases = read.data.get("aliases") or {}
    pairs = ["%s -> %s" % (role, aliases[role]) for role in roles if role in aliases]
    return ", ".join(pairs) if pairs else "ninguno"


def _aliases_line(read, roles):
    if read.status == "invalido":
        return "Alias configurados: " + MSG_INVALID_CONFIG % read.reason
    return "Alias configurados: " + _aliases_text(read, roles)


def _plans_line(read):
    if read.status == "invalido":
        return "Carpeta de planes configurada: " + MSG_INVALID_CONFIG % read.reason
    return "Carpeta de planes configurada: %s" % read.data.get("plans_dir", "por defecto")


def _load(target):
    """(roles, ConfigRead) o None tras imprimir el motivo fijo (exit 1)."""
    try:
        roles, _paths = ui_config.read_manifest()
    except (OSError, ValueError):
        _say(MSG_MANIFEST, sys.stderr)
        return None
    try:
        read = ui_config.read_config(target)
    except ui_config.ConfigError as exc:
        _say(str(exc), sys.stderr)
        return None
    return roles, read


def cmd_status(args, target):
    loaded = _load(target)
    if loaded is None:
        return 1
    roles, read = loaded
    state = read_state(target)
    if args.show_paths:
        _say("Destino: %s" % visible_escapes(target))
    _say(_level_line(read))
    _say("Nivel de SyncLayer instalado: %s" % _installed_level(state))
    _say(_aliases_line(read, roles))
    _say("Alias instalados: %s" % _installed_aliases(state))
    _say(_plans_line(read))
    installed = []
    for role in roles:
        dest = state[1].get(role) if state is not None else None
        dest = dest or "agents/%s.md" % role
        if _is_file(os.path.join(target, *dest.split("/"))):
            installed.append((role, dest))
    _say("Agentes instalados: %d de %d" % (len(installed), len(roles)))
    for role, dest in installed:
        _say("  %s: %s" % (role, dest))
    _say("Pendiente de aplicar: %s" % _pending(target))
    _say("Glosario: nivel de SyncLayer (1 a 5, synclayer-config.json) / effort: del frontmatter de cada")
    _say("  agente (lo escribe el instalador segun el nivel) / effortLevel de la sesion (/effort, settings.json)")
    _say(STATUS_LAST)
    return 0


def _show_result(read, line):
    _say(line)
    return 1 if read.status == "invalido" else 0


def _commit(target, read, data, line, same=None):
    """La unica escritura: valida `data` (lista cerrada de motivos, sin el valor) y llama a write_config con el etag
    leido y sin el parametro de reemplazo (queda falso): un archivo invalido ya se rechazo antes. Exit 2 si `data` no
    valida, 1 ante un conflicto o cualquier ConfigError (mensajes fijos de ui_config), 0 si se grabo. Si `same` no es
    None y el archivo leido es valido y su dato ya es igual a `data`, no se escribe: `Sin cambios: <same>`, exit 0, sin
    Alcance ni Pendiente (no canonicaliza un archivo ya valido: sus bytes quedan como estaban)."""
    try:
        roles, paths = ui_config.read_manifest()
    except (OSError, ValueError):
        _say(MSG_MANIFEST, sys.stderr)
        return 1
    problems = ui_config.validate_config(data, roles, paths)
    if problems:
        for field, reason in problems:
            _say(MSG_VALUE_PROBLEM % (field, reason), sys.stderr)
        return 2
    if same is not None and read.status == "valido" and data == read.data:
        _say("Sin cambios: " + visible_escapes(same))
        return 0
    try:
        ui_config.write_config(target, data, read.etag)
    except ui_config.ConfigConflict as exc:
        _say(str(exc) + MSG_REPEAT, sys.stderr)
        return 1
    except ui_config.ConfigError as exc:
        _say(str(exc), sys.stderr)
        return 1
    _say(SCOPE_LINE)
    _say(visible_escapes(line))
    _say(MSG_PENDING_APPLY)
    return 0


def _refuse_invalid(read):
    _say(MSG_WRITE_INVALID % read.reason, sys.stderr)
    return 1


def _copy(read):
    data = dict(read.data)
    if "aliases" in data:
        data["aliases"] = dict(data["aliases"])
    return data


def cmd_level(args, target):
    # Defensa en profundidad: main() ya rechaza `level N` y `level -` sin --global (Fase 9, primera defensa); si alguien
    # llama a cmd_level directo, se rechaza igual antes de leer o escribir nada.
    if args.value is not None:
        if not args.is_global:
            _say(MSG_PROJECT_PHASE9 + MSG_PROJECT_HINT, sys.stderr)
            return 1
    loaded = _load(target)
    if loaded is None:
        return 1
    read = loaded[1]
    if args.value is None:
        return _show_result(read, _level_line(read))
    if read.status == "invalido":
        return _refuse_invalid(read)
    data = _copy(read)
    if args.value == "-":
        if "level" not in data:
            _say("Sin cambios: level no estaba configurado")
            return 0
        del data["level"]
        return _commit(target, read, data, "Cambiado: level quitado (vuelve al valor por defecto)")
    data["level"] = int(args.value)
    return _commit(target, read, data, "Cambiado: level = %d" % data["level"], "level ya era %d" % data["level"])


def cmd_alias(args, target):
    loaded = _load(target)
    if loaded is None:
        return 1
    roles, read = loaded
    if args.role is None:
        return _show_result(read, _aliases_line(read, roles))
    # El rol se comprueba contra el manifiesto aunque la configuracion sea invalida; solo el alias vigente la necesita.
    if args.role not in roles:
        if read.status != "invalido" and args.role in (read.data.get("aliases") or {}).values():
            _say(MSG_IS_ALIAS, sys.stderr)
            _say(_aliases_line(read, roles))
        else:
            _say(MSG_UNKNOWN_ROLE, sys.stderr)
        return 2
    if args.alias is not None:
        return _set_alias(args.role, args.alias, target, read)
    if read.status == "invalido":
        return _show_result(read, _aliases_line(read, roles))
    aliases = read.data.get("aliases") or {}
    return _show_result(read, "%s -> %s" % (args.role, aliases.get(args.role, "ninguno")))


def _set_alias(role, alias, target, read):
    if read.status == "invalido":
        return _refuse_invalid(read)
    data = _copy(read)
    aliases = data.get("aliases") or {}
    if alias == "-":
        if role not in aliases:
            _say("Sin cambios: el alias de %s no estaba configurado" % role)
            return 0
        del aliases[role]
        if aliases:
            data["aliases"] = aliases
        else:
            del data["aliases"]
        return _commit(target, read, data, "Cambiado: alias %s quitado" % role)
    aliases[role] = alias
    data["aliases"] = aliases
    return _commit(target, read, data, "Cambiado: alias %s -> %s" % (role, alias),
                   "el alias de %s ya era %s" % (role, alias))


def cmd_plans(args, target):
    loaded = _load(target)
    if loaded is None:
        return 1
    read = loaded[1]
    if args.folder is None:
        return _show_result(read, _plans_line(read))
    if read.status == "invalido":
        return _refuse_invalid(read)
    data = _copy(read)
    if args.folder == "-":
        if "plans_dir" not in data:
            _say("Sin cambios: plans_dir no estaba configurado")
            return 0
        del data["plans_dir"]
        return _commit(target, read, data, "Cambiado: plans_dir quitado (vuelve al valor por defecto)")
    data["plans_dir"] = args.folder
    return _commit(target, read, data, "Cambiado: plans_dir = %s" % args.folder, "plans_dir ya era %s" % args.folder)


def build_apply_argv(powershell, script, target):
    """Lista de la instalacion REAL de install.ps1: la del ensayo sin su -DryRun final y sin ningun otro parametro. No
    hay forma de agregar uno: la lista sale de ui_jobs.build_dryrun_argv (mismas validaciones de ruta) menos su ultimo
    elemento fijo. Esta funcion vive aqui y no en tools/ui_jobs.py: la UI local sigue sin camino a la instalacion."""
    argv = ui_jobs.build_dryrun_argv(powershell, script, target)
    if argv[-1] != "-DryRun":
        raise ui_jobs.JobArgError("path")
    return argv[:-1]


def _child_env():
    """Entorno de los hijos: el minimo de la UI local (ui_server.job_env, que no se toca) mas, solo si existen y no estan
    vacios, los dos nombres que leen los avisos de install.ps1 (valor tal cual, sin NUL; el instalador nunca lo imprime)."""
    env = ui_server.job_env()
    for name in ENV_EXTRA_NAMES:
        value = os.environ.get(name)
        if type(value) is str and value != "" and chr(0) not in value:
            env[name] = value
    return env


def _run_ensayo(powershell, target):
    argv = ui_jobs.build_dryrun_argv(powershell, INSTALL_SCRIPT, target)
    return ui_jobs.run_job(argv, ui_jobs.DRYRUN_TIMEOUT, ui_jobs.MAX_STREAM_BYTES, env=_child_env(),
                           cwd=REPO_ROOT)


def _run_install(powershell, target):
    argv = build_apply_argv(powershell, INSTALL_SCRIPT, target)
    return ui_jobs.run_job(argv, APPLY_TIMEOUT, ui_jobs.MAX_STREAM_BYTES, env=_child_env(),
                           cwd=REPO_ROOT)


def _try_run(run, target):
    """((codigo, salida, errores), None, None) o (None, mensaje fijo, parcial). `parcial` es (salida, errores) si el hijo
    llego a devolver un resultado utilizable (plazo, tope o codigo ausente), si no None. Antes del codigo se miran el
    plazo y el tope; un resultado de forma inesperada es un fallo, nunca un codigo inventado."""
    powershell, _reason = ui_server.resolve_powershell()
    if powershell is None:
        return None, MSG_NO_POWERSHELL, None
    try:
        result = run(powershell, target)
    except (ui_jobs.JobError, ui_jobs.JobArgError):
        return None, MSG_JOB, None
    try:
        code, out, err, timed_out, truncated = result
    except (TypeError, ValueError):
        return None, MSG_JOB, None
    if type(out) is not str or type(err) is not str or type(timed_out) is not bool or type(truncated) is not bool:
        return None, MSG_JOB, None
    if timed_out:
        return None, MSG_TIMED_OUT, (out, err)
    if truncated:
        return None, MSG_TRUNCATED, (out, err)
    if type(code) is not int:
        return None, MSG_NO_CODE, (out, err)
    return (code, out, err), None, None


def _launch(run, target):
    """Como _try_run, pero imprime el mensaje fijo por stderr; None = fallo (el llamador sale con 1)."""
    ran, message, _partial = _try_run(run, target)
    if ran is None:
        _say(message, sys.stderr)
    return ran


def _pending(target):
    """si | no | no se pudo determinar, del ensayo: `Resumen:` con NUEVO + ACTUALIZAR + MODIFICADO > 0 o un codigo
    distinto de 0 es `si`. Sin PowerShell, sin ensayo valido o sin linea `Resumen:` no se inventa nada. Limite: una
    reescritura solo del estado no se ve."""
    ran, _message, _partial = _try_run(_run_ensayo, target)
    if ran is None:
        return MSG_PENDING_UNKNOWN
    code, out, _err = ran
    for line in out.splitlines():
        m = _SUMMARY_RE.match(line)
        if m:
            new, _same, update, modified, _orphan = (int(g) for g in m.groups())
            return "si" if code != 0 or new + update + modified > 0 else "no"
    return MSG_PENDING_UNKNOWN


def _format_safe(text):
    """Lo que imprime Format-Safe de install.ps1: cada unidad UTF-16 fuera de 0x20..0x7E como barra-u y 4 hex en
    minuscula (la barra invertida misma no se escapa)."""
    raw = text.encode("utf-16-le", "surrogatepass")
    out = []
    for i in range(0, len(raw), 2):
        unit = raw[i] | (raw[i + 1] << 8)
        out.append(chr(unit) if 0x20 <= unit <= 0x7E else chr(92) + "u%04x" % unit)
    return "".join(out)


_SEP = r"(?:\\\\|\\|/)+"
_SPLIT_RE = re.compile(r"[\\/]+")
HOME_NAMES = ("HOME", "USERPROFILE")


def _home_paths():
    """HOME y USERPROFILE del entorno del hijo (ui_server.job_env copia los dos del proceso): el aviso de install.ps1
    imprime el HOME de PowerShell y el de la variable, que pueden ser otra carpeta que el destino. Solo valores con al
    menos dos segmentos (una raiz suelta ocultaria media salida)."""
    env = ui_server.job_env()
    out = []
    for name in HOME_NAMES:
        value = env.get(name)
        if type(value) is str and len([t for t in _SPLIT_RE.split(value) if t]) >= 2 and value not in out:
            out.append(value)
    return out


def _path_forms(target):
    """[(regex, etiqueta)] del destino, del clon y de HOME/USERPROFILE (<home>), de la mas larga a la mas corta; cada
    ruta en su forma tal cual y en la de Format-Safe. Cada regex parte la ruta en sus segmentos y los une con un
    separador de una o mas barras de cualquier tipo (_SEP): cubre barras normales, invertidas, duplicadas (JSON) y
    mezcladas sin enumerar variantes; la forma escapada de un caracter no ASCII lleva barra, y esa barra tambien casa
    con una o mas. La comparacion sin distinguir mayusculas la hace la expresion regular, nunca un diccionario
    indexado por lower(). Prioridad: destino y clon primero (mas largos que HOME cuando estan dentro)."""
    forms = {}
    paths = [(REPO_ROOT, "<clon>"), (target, "<destino>")] + [(h, "<home>") for h in _home_paths()]
    for path, label in paths:
        for variant in (path, _format_safe(path)):
            if not variant:
                continue
            regex = _SEP.join(re.escape(token) for token in _SPLIT_RE.split(variant))
            if regex not in forms or len(forms[regex][0]) < len(variant):
                forms[regex] = (variant, label)
    ordered = sorted(forms.items(), key=lambda item: len(item[1][0]), reverse=True)
    return [(regex, label) for regex, (_variant, label) in ordered]


def _hide_paths(text, target):
    """Reemplaza las rutas propias por <destino>, <clon> y <home>. Un grupo con nombre por forma (se resuelve por
    m.lastgroup); sin distinguir mayusculas solo en Windows (re.IGNORECASE, sin KeyError posible). Nunca lanza: si algo
    falla, no deja pasar la salida sin ocultar (MSG_HIDE_FAILED)."""
    try:
        forms = _path_forms(target)
        flags = re.IGNORECASE if os.name == "nt" else 0
        pattern = re.compile("|".join("(?P<f%d>%s)" % (i, regex) for i, (regex, _l) in enumerate(forms)), flags)
        labels = [label for _regex, label in forms]
        return pattern.sub(lambda m: labels[int(m.lastgroup[1:])], text)
    except Exception:
        return MSG_HIDE_FAILED


def _forward(text, stream, target, show_paths):
    """Reenvia la salida de un hijo: sin las rutas propias (salvo --show-paths), con CRLF normalizado a LF y con todo
    caracter de control o invisible escapado como <U+XXXX> (el retorno suelto tambien)."""
    if not show_paths:
        text = _hide_paths(text, target)
    text = visible_escapes(text.replace(chr(13) + chr(10), chr(10)))
    if text:
        _say(text[:-1] if text.endswith(chr(10)) else text, stream)


def _report(ran, target, show_paths):
    """Reenvia stdout y stderr del hijo, la linea `Instalador: codigo N` y, con el codigo 3 o con un codigo distinto de 0
    cuya salida nombra una opcion de forzar, la frase fija dirigida al usuario. Devuelve el codigo de salida de sl_cli:
    0 si el instalador salio con 0, 3 si no."""
    code, out, err = ran
    _forward(out, sys.stdout, target, show_paths)
    _forward(err, sys.stderr, target, show_paths)
    _say("Instalador: codigo %d" % code)
    if code == 3 or (code != 0 and _FLAG_RE.search(out + chr(10) + err)):
        _say(MSG_NO_FORCE, sys.stderr)
    return 0 if code == 0 else 3


def _digest(*parts):
    data = json.dumps(list(parts), ensure_ascii=True, separators=(",", ":")).encode("ascii")
    return hashlib.sha256(data).hexdigest()


class _PlanUnreadable(Exception):
    """install.ps1 o install-manifest.json del repositorio no se pueden leer como archivo (nunca sale de este modulo)."""


def _file_digest(path, required=False):
    """SHA-256 del contenido leido (a lo mas CONFIG_MAX_BYTES + 1 bytes) o el estado del lector (ausente, link,
    not_file, unreadable). Con required (install.ps1 y el manifiesto del repositorio) cualquier estado distinto de un
    archivo leido lanza _PlanUnreadable: no se hashea una cadena constante. Si el archivo pasa del tope, el hash solo
    cubre el prefijo: se le suma el sello (tamano, mtime_ns) que devuelve el lector para que un cambio del resto del
    archivo se vea."""
    status, raw, stamp = ui_config.read_bounded_file(path)
    if status is not None:
        if required:
            raise _PlanUnreadable()
        return status
    digest = hashlib.sha256(raw).hexdigest()
    if len(raw) > ui_config.CONFIG_MAX_BYTES:
        digest += "|%d|%d" % stamp
    return digest


def _fingerprint(target):
    """La huella del plan (12 hex): alcance, el destino como ruta (normcase: dos destinos distintos dan huellas
    distintas aunque esten vacios), etag de la configuracion, hash del estado instalado, del manifiesto del repositorio y
    de install.ps1. Se relee todo en cada llamada. NO ata el destino instalado mas alla del estado ni el contenido de los
    archivos instalados (un agente editado o borrado a mano no cambia la huella: lo detiene el instalador con exit 3
    MODIFICADO). install.ps1 y el manifiesto del repositorio deben ser archivos legibles (_PlanUnreadable si no)."""
    try:
        etag = ui_config.read_config(target).etag
    except ui_config.ConfigError:
        etag = "error"
    return _digest("plan", SCOPE_LINE, os.path.normcase(target), etag, _file_digest(os.path.join(target, STATE_NAME)),
                   _file_digest(MANIFEST_FILE, True), _file_digest(INSTALL_SCRIPT, True))[:12]


class _PlanChanged(Exception):
    """La huella cambio entre la comprobacion y el lanzamiento (nunca sale de este modulo)."""


def cmd_dryrun(args, target):
    _say(SCOPE_LINE)
    ran = _launch(_run_ensayo, target)
    if ran is None:
        return 1
    return _report(ran, target, args.show_paths)


def _apply_plan(target, show_paths):
    """apply sin --confirm: el ensayo y, solo si salio 0 y la huella no cambio durante el, la huella."""
    before = _fingerprint(target)
    ran = _launch(_run_ensayo, target)
    if ran is None:
        return 1
    if ran[0] != 0:
        return _report(ran, target, show_paths)
    if _fingerprint(target) != before:
        _say(MSG_PLAN_CHANGED, sys.stderr)
        return 1
    status = _report(ran, target, show_paths)
    _say(MSG_PLAN_TOKEN % before)
    return status


def _apply_confirm(expected, target, show_paths):
    """apply --confirm: sin ensayo. La huella se recalcula y, si coincide, otra vez justo antes de lanzar el unico
    proceso (la instalacion). Un fallo del hijo reenvia la salida parcial y dice que pudo quedar a medias."""
    if _fingerprint(target) != expected:
        _say(MSG_PLAN_CHANGED, sys.stderr)
        return 1
    attempted = []
    launched = []

    def guarded(powershell, tgt):
        if _fingerprint(tgt) != expected:
            raise _PlanChanged()
        attempted.append(True)
        try:
            result = _run_install(powershell, tgt)
        except ui_jobs.JobError as exc:
            # Solo "job" ocurre con el proceso ya lanzado (run_job lo mata); el resto es anterior al lanzamiento.
            if exc.reason == "job":
                launched.append(True)
            raise
        launched.append(True)
        return result
    try:
        ran, message, partial = _try_run(guarded, target)
    except _PlanChanged:
        _say(MSG_PLAN_CHANGED, sys.stderr)
        return 1
    except KeyboardInterrupt:
        # run_job mata el arbol y relanza: no hay salida parcial que reenviar. Con Ctrl+C no se sabe si el proceso llego a
        # lanzarse; basta que se haya intentado.
        if attempted:
            _say(MSG_HALF_DONE, sys.stderr)
        raise
    if ran is None:
        if partial is not None:
            _forward(partial[0], sys.stdout, target, show_paths)
            _forward(partial[1], sys.stderr, target, show_paths)
        _say(message, sys.stderr)
        if launched:
            _say(MSG_HALF_DONE, sys.stderr)
        return 1
    return _report(ran, target, show_paths)


def cmd_apply(args, target):
    _say(SCOPE_LINE)
    loaded = _load(target)
    if loaded is None:
        return 1
    try:
        if args.confirm is None:
            return _apply_plan(target, args.show_paths)
        return _apply_confirm(args.confirm, target, args.show_paths)
    except _PlanUnreadable:
        _say(MSG_FILES_UNREADABLE, sys.stderr)
        return 1


COMMANDS = {"status": cmd_status, "level": cmd_level, "alias": cmd_alias, "plans": cmd_plans,
            "dryrun": cmd_dryrun, "apply": cmd_apply}


def main(argv=None):
    try:
        parser = build_parser()
        args = parser.parse_args(argv)
        if args.command == "level":
            # Gramatica reservada: se rechaza antes de leer o escribir nada y nunca cae a la global.
            if args.inherit:
                if args.value is not None or args.is_global:
                    parser.error(MSG_USAGE)
                _say(MSG_PROJECT_PHASE9, sys.stderr)
                return 1
            if args.confirm is not None:
                parser.error(MSG_USAGE)
            if args.value is not None and not args.is_global:
                _say(MSG_PROJECT_PHASE9 + MSG_PROJECT_HINT, sys.stderr)
                return 1
        try:
            target = ui_config.check_target(args.target, allow_user_dir=True)
        except ui_config.TargetError as exc:
            _say(str(exc), sys.stderr)
            return 1
        return COMMANDS[args.command](args, target)
    except SystemExit as exc:
        return exc.code if isinstance(exc.code, int) else 2
    except KeyboardInterrupt:
        return 130
    except Exception as exc:
        _say("error inesperado: %s" % type(exc).__name__, sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
