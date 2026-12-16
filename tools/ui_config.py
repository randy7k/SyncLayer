"""Configuracion de la UI local de SyncLayer (Fase 7, T1 y T2): validacion, serializacion, lectura y grabado de
<Target>/synclayer-config.json (claves level, aliases y plans_dir).

validate_config y serialize_config son puras y solo leen install-manifest.json (de alli salen los roles y las
rutas; los roles no se duplican). Desde T2 el modulo tambien lee y graba <Target>/synclayer-config.json
(read_config, write_config) y juzga el destino (check_target): es la unica E/S, y el unico archivo que abre para
grabar es el temporal de su propia carpeta. Solo biblioteca estandar y no importa nada de tests/. La autoridad es
install.ps1: este validador da el error antes de guardar y las constantes de abajo son copias atadas por
tests/test_ui_config.py (caso 1), que falla si alguna diverge del script.

Un problema de validacion es una pareja (campo, motivo): el campo es config, level, plans_dir, aliases o
aliases.<rol> (el rol sale de la lista del manifiesto) y el motivo es un codigo de una lista cerrada. Nunca se
devuelve el valor recibido. Ningun error ni resultado lleva contenido del archivo, rutas ni el texto de una
excepcion: los errores son de lista cerrada (ConfigError.reason, TargetError.reason) con mensaje fijo, y se lanzan
fuera de todo bloque except para que su __context__ quede vacio.
"""

import collections
import hashlib
import json
import os
import re
import stat

CONSTANT_NAMES = ("ALIAS_PATTERN", "RESERVED_ALIASES", "YAML_WORDS", "DEVICE_NAMES", "PLANS_DIR_DEFAULT",
                  "PLANS_DIR_PATTERN", "PLANS_DIR_MAX_LENGTH", "CONFIG_MAX_BYTES")

# Copia de la expresion de Get-AliasTableProblem (V2) de install.ps1; el \z de .NET es \Z en Python (se convierte
# al compilar).
ALIAS_PATTERN = r'^[a-z][a-z0-9_-]{0,63}\z'
# Copia de $ReservedAliases de install.ps1 (agentes integrados de Claude Code).
RESERVED_ALIASES = ('explore', 'plan', 'general-purpose', 'claude', 'statusline-setup', 'claude-code-guide',
                    'web-fetch', 'fork', 'output-style-setup')
# Copia de $YamlWords de install.ps1 (escalares que YAML no lee como cadena en name:).
YAML_WORDS = ('true', 'false', 'null', 'yes', 'no', 'on', 'off', 'y', 'n')
# Copia del grupo de nombres de dispositivo de Windows dentro de $AllowedPattern de install.ps1 (con[0-9] ya
# expandidos a com0..com9 y lpt0..lpt9).
DEVICE_NAMES = ('con', 'prn', 'aux', 'nul') + tuple('com%d' % i for i in range(10)) + \
    tuple('lpt%d' % i for i in range(10))
# Copias de $PlansDirDefault, $PlansDirPattern y $PlansDirMaxLength de install.ps1.
PLANS_DIR_DEFAULT = 'docs/plans'
PLANS_DIR_PATTERN = r'^[a-z0-9][a-z0-9_-]{0,31}(/[a-z0-9][a-z0-9_-]{0,31}){0,3}\z'
PLANS_DIR_MAX_LENGTH = 64
# Copia de $ConfigMaxBytes de install.ps1 (tope de lectura del archivo; lo usa read_config).
CONFIG_MAX_BYTES = 65536

_BACKSLASH_Z = chr(92) + "z"
_PY_END = chr(92) + "Z"
_ALIAS_RE = re.compile(ALIAS_PATTERN.replace(_BACKSLASH_Z, _PY_END))
_PLANS_RE = re.compile(PLANS_DIR_PATTERN.replace(_BACKSLASH_Z, _PY_END))

# Copia de la cadena que Test-TextHasTypeKey de install.ps1 busca (IndexOf ordinal) en todo el texto del archivo: un
# alias o una carpeta que la contenga haria que el instalador rechazara el archivo entero. La ata el caso 1.
TYPE_MARKER = "__type"

KEYS = ("level", "aliases", "plans_dir")  # lista cerrada y orden canonico
DEFAULT_LEVEL = 5

ALIAS_REASONS = ("not_object", "unknown_role", "not_text", "bad_shape", "yaml_word", "windows_reserved",
                 "builtin_agent", "is_role_name", "contains_role_name", "duplicate_alias", "manifest_collision",
                 "type_marker")
ALL_REASONS = tuple(sorted(set(ALIAS_REASONS) | {"invalid", "unknown_key"}))

_MSG_SERIALIZE = "configuracion no serializable"


def _manifest_path():
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "install-manifest.json")


def read_manifest(path=None):
    """(roles, rutas) de install-manifest.json: las rutas en su orden y los roles son los nombres de
    agents/<rol>.md. Falla (ValueError) si el manifiesto no tiene la forma esperada."""
    with open(_manifest_path() if path is None else path, "rb") as f:
        data = json.loads(f.read().decode("utf-8"))
    files = data.get("files") if isinstance(data, dict) else None
    if not isinstance(files, list):
        raise ValueError("manifiesto sin lista files")
    paths = []
    for entry in files:
        if not isinstance(entry, dict) or not isinstance(entry.get("path"), str):
            raise ValueError("manifiesto con una entrada sin path")
        paths.append(entry["path"])
    roles = []
    for p in paths:
        m = re.match(r"^agents/([a-z0-9_-]+)\.md\Z", p)
        if m:
            roles.append(m.group(1))
    return roles, paths


def effective_level(data):
    """Nivel efectivo: el de la configuracion o 5 si falta. Solo tras validate_config sin problemas: no valida."""
    return data.get("level", DEFAULT_LEVEL)


def plans_dir_effective(data):
    """Hay carpeta efectiva si plans_dir esta y es distinta de la carpeta por defecto. Solo tras validate_config
    sin problemas: no valida."""
    value = data.get("plans_dir")
    return value is not None and value != PLANS_DIR_DEFAULT


def _alias_shape_problem(value):
    """Motivo del primer problema propio de un alias (V1 a V4 y la lista de integrados) o None."""
    if type(value) is not str:
        return "not_text"
    if not _ALIAS_RE.match(value):
        return "bad_shape"
    if TYPE_MARKER in value:
        return "type_marker"
    if value in YAML_WORDS:
        return "yaml_word"
    if value in DEVICE_NAMES:
        return "windows_reserved"
    if value in RESERVED_ALIASES:
        return "builtin_agent"
    return None


def _alias_problems(aliases, roles, manifest_paths):
    if not isinstance(aliases, dict):
        return [("aliases", "not_object")]
    problems = []
    if any(key not in roles for key in aliases):
        problems.append(("aliases", "unknown_role"))
    clean = {}
    for role in roles:
        if role not in aliases:
            continue
        reason = _alias_shape_problem(aliases[role])
        if reason is not None:
            problems.append(("aliases." + role, reason))
        elif aliases[role] != role:
            clean[role] = aliases[role]  # la tabla efectiva: alias distinto del rol
    for role, alias in clean.items():
        if alias in roles:
            problems.append(("aliases." + role, "is_role_name"))
        elif any(token in roles for token in alias.split("-")):
            problems.append(("aliases." + role, "contains_role_name"))
    seen = {}
    for role, alias in clean.items():
        if alias in seen:
            problems.append(("aliases." + role, "duplicate_alias"))
        else:
            seen[alias] = role
    taken = set(manifest_paths)
    for role, alias in clean.items():
        if "agents/" + alias + ".md" in taken and alias not in roles:
            problems.append(("aliases." + role, "manifest_collision"))
    return problems


def _plans_dir_problems(value, roles):
    if type(value) is not str:
        return [("plans_dir", "not_text")]
    if len(value) > PLANS_DIR_MAX_LENGTH or not _PLANS_RE.match(value):
        return [("plans_dir", "bad_shape")]
    if TYPE_MARKER in value:
        return [("plans_dir", "type_marker")]
    segments = value.split("/")
    if any(s in DEVICE_NAMES for s in segments):
        return [("plans_dir", "windows_reserved")]
    if any(piece in roles for s in segments for piece in s.split("-")):
        return [("plans_dir", "contains_role_name")]
    return []


def validate_config(data, roles, manifest_paths):
    """Lista de problemas (campo, motivo) de la configuracion `data` (ya decodificada); vacia = valida.
    `roles` y `manifest_paths` salen de read_manifest. Pura y sin eco: ningun campo ni motivo contiene un valor
    recibido. No modifica `data`."""
    if not isinstance(data, dict):
        return [("config", "not_object")]
    problems = []
    if any(key not in KEYS for key in data):
        problems.append(("config", "unknown_key"))
    if "level" in data:
        level = data["level"]
        if type(level) is not int or not 1 <= level <= 5:
            problems.append(("level", "invalid"))
    if "aliases" in data:
        problems += _alias_problems(data["aliases"], list(roles), list(manifest_paths))
    if "plans_dir" in data:
        problems += _plans_dir_problems(data["plans_dir"], list(roles))
    return problems


def _load_manifest():
    """(roles, rutas) de read_manifest; cualquier fallo es ConfigError('manifest') sin eco ni contexto."""
    try:
        return read_manifest()
    except Exception:
        pass
    raise ConfigError("manifest")


def _serialize(data, manifest=None):
    """Bytes canonicos o None. `manifest` es (roles, rutas) ya cargado (write_config lo carga antes para distinguir
    un fallo del manifiesto de un dato invalido); sin el, se lee aqui. Exige type(data) is dict y copia una sola vez a un dict plano: lo que se valida es
    exactamente lo que se serializa, aunque el original cambie despues (o sea un objeto que miente al leerlo)."""
    try:
        if type(data) is not dict:
            return None
        snap = dict(data)
        if "aliases" in snap:
            if type(snap["aliases"]) is not dict:
                return None
            snap["aliases"] = dict(snap["aliases"])
        roles, manifest_paths = read_manifest() if manifest is None else manifest
        if validate_config(snap, roles, manifest_paths):
            return None
        out = {}
        for key in KEYS:
            if key not in snap:
                continue
            value = snap[key]
            if key == "aliases":
                value = {k: value[k] for k in sorted(value)}
            out[key] = value
        text = json.dumps(out, indent=2, ensure_ascii=True, allow_nan=False) if out else "{}"
        return (text + "\n").encode("ascii")
    except Exception:
        return None


def serialize_config(data):
    """Bytes canonicos de la configuracion: ASCII, LF, salto final, claves en el orden level, aliases, plans_dir
    y aliases ordenados por rol. Antes de serializar exige validate_config(...) == [] con los roles y las rutas de
    read_manifest (no hay forma de pasarlos). `data` debe ser exactamente un dict. ValueError con mensaje fijo, sin
    eco ni contexto, ante cualquier problema."""
    out = _serialize(data)
    if out is None:
        raise ValueError(_MSG_SERIALIZE)
    return out


# ---------------------------------------------------------------------------------------------------------------
# T2: lectura, escritura y politica del destino
# ---------------------------------------------------------------------------------------------------------------

CONFIG_NAME = "synclayer-config.json"
ETAG_ABSENT = "ausente"
ETAG_UNREADABLE = "ilegible"

READ_REASONS = ("unreadable", "link", "not_file", "too_large", "not_utf8", "empty", "type_marker", "bad_json",
                "not_object", "duplicate_key", "invalid_config")
ERROR_MESSAGES = {
    "serialize": "la configuracion no es valida o no se puede serializar",
    "target": "la carpeta de destino no existe o no es una carpeta",
    "link": "un enlace o junction impide la operacion",
    "not_file": "el destino no es un archivo normal",
    "unreadable": "no se pudo leer el archivo de configuracion",
    "hardlink": "el archivo de configuracion tiene mas de un enlace duro",
    "conflict": "el archivo de configuracion cambio desde que se leyo",
    "invalid_file": "el archivo de configuracion actual no es valido: confirma que se reemplace",
    "tmp_create": "no se pudo crear el archivo temporal",
    "write": "no se pudo grabar el archivo temporal",
    "replace": "no se pudo reemplazar el archivo de configuracion",
    "changed": "la carpeta de destino cambio durante la operacion",
    "manifest": "no se pudo leer el manifiesto del repositorio",
    "bad_argument": "argumento no valido",
}
ERROR_REASONS = tuple(ERROR_MESSAGES)
TARGET_MESSAGES = {
    "not_text": "la ruta del destino no es un texto valido",
    "missing": "la carpeta de destino no existe",
    "not_dir": "el destino no es una carpeta",
    "link": "el destino es un enlace o junction",
    "root": "el destino es la raiz de una unidad",
    "user_dir": "el destino es la carpeta de usuario y no se permitio editarla",
    "bad_argument": "argumento no valido",
}
TARGET_REASONS = tuple(TARGET_MESSAGES)

_REPARSE_POINT = 0x400   # FILE_ATTRIBUTE_REPARSE_POINT: enlaces simbolicos y junctions de Windows
_STRUCTURAL = ("unreadable", "link", "not_file")


class ConfigError(Exception):
    """Error de lectura o escritura de la configuracion. `reason` es de ERROR_REASONS; el mensaje es fijo."""

    def __init__(self, reason):
        if reason not in ERROR_MESSAGES:
            reason = "bad_argument"
        super().__init__(ERROR_MESSAGES[reason])
        self.reason = reason


class ConfigConflict(ConfigError):
    """El archivo cambio desde que se leyo (el etag ya no coincide). No se grabo nada."""

    def __init__(self):
        super().__init__("conflict")


class TargetError(Exception):
    """El destino no vale. `reason` es de TARGET_REASONS; el mensaje es fijo y no lleva la ruta."""

    def __init__(self, reason):
        if reason not in TARGET_MESSAGES:
            reason = "bad_argument"
        super().__init__(TARGET_MESSAGES[reason])
        self.reason = reason


ConfigRead = collections.namedtuple("ConfigRead", "status data reason etag problems")


class _DuplicateKey(ValueError):
    pass


def _pairs(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise _DuplicateKey()
        out[key] = value
    return out


def _reject_constant(_name):
    raise ValueError("constante no permitida")


_UNICODE_ESCAPE = re.compile(chr(92) * 2 + "u([0-9a-fA-F]{4})")


def _has_type_marker(text):
    """Misma regla que Test-TextHasTypeKey de install.ps1: busqueda ordinal tras resolver las secuencias de
    escape de la forma barra-u y cuatro hex."""
    return TYPE_MARKER in _UNICODE_ESCAPE.sub(lambda m: chr(int(m.group(1), 16)), text)


def _is_link(st):
    return stat.S_ISLNK(st.st_mode) or bool(getattr(st, "st_file_attributes", 0) & _REPARSE_POINT)


def _same_identity(a, b):
    """Falso solo si ambos traen identidad (st_ino) y difieren; algunos sistemas devuelven 0."""
    if a.st_ino == 0 or b.st_ino == 0:
        return True
    return (a.st_ino, a.st_dev) == (b.st_ino, b.st_dev)


def _strict_same_file(expect, now):
    """Para el modo `expect` de _read_file: exige identidad REAL (st_ino distinto de 0 en ambos, y mismo (st_ino, st_dev)) y que el
    archivo abierto tenga un solo enlace duro. Sin identidad (algunas unidades de red), falla cerrado."""
    if expect.st_ino == 0 or now.st_ino == 0:
        return False
    return (expect.st_ino, expect.st_dev) == (now.st_ino, now.st_dev) and now.st_nlink == 1


def _read_file(path, expect=None, max_bytes=None):
    """(estado, bytes, huella): estado None si se leyo; si no 'ausente', 'link', 'not_file' o 'unreadable'. La
    huella es (st_size, st_mtime_ns) del fstat tras leer. Una sola apertura de solo lectura (sin seguir enlaces
    donde el sistema lo permite) y como maximo CONFIG_MAX_BYTES + 1 bytes: el tope vale sobre lo leido, no sobre
    una medida previa. Con `expect` (un os.stat_result tomado antes por quien llama), la identidad del archivo
    ABIERTO debe ser la de `expect`: si el archivo se sustituyo entre aquel lstat y la apertura, da 'unreadable'. En ese modo la
    identidad debe existir (st_ino distinto de 0; si no, 'unreadable') y el fstat del archivo abierto debe tener st_nlink == 1.
    `max_bytes` (opcional, entero positivo; Fase 13B, T2: HISTORY.md, hasta 8 MiB) sustituye al tope CONFIG_MAX_BYTES."""
    if max_bytes is not None and (type(max_bytes) is not int or max_bytes < 1):
        raise ValueError("max_bytes no valido")
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        return "ausente", None, None
    except OSError:
        return "unreadable", None, None
    if _is_link(st):
        return "link", None, None
    if not stat.S_ISREG(st.st_mode):
        return "not_file", None, None
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    try:
        fd = os.open(path, flags)
    except OSError:
        return "unreadable", None, None
    outcome = ("unreadable", None, None)
    try:
        try:
            now = os.fstat(fd)
            if (stat.S_ISREG(now.st_mode) and _same_identity(st, now)
                    and (expect is None or _strict_same_file(expect, now))):
                chunks = []
                total = 0
                limit = (CONFIG_MAX_BYTES if max_bytes is None else max_bytes) + 1
                while total < limit:
                    chunk = os.read(fd, limit - total)
                    if not chunk:
                        break
                    chunks.append(chunk)
                    total += len(chunk)
                after = os.fstat(fd)
                outcome = (None, b"".join(chunks), (after.st_size, after.st_mtime_ns))
        except OSError:
            pass
    finally:
        try:
            os.close(fd)
        except OSError:
            outcome = ("unreadable", None, None)   # un close fallido tampoco escapa como OSError crudo
    return outcome


# Alias publico del lector endurecido (lo usa tools/sl_cli.py): mismo comportamiento, tope CONFIG_MAX_BYTES + 1 (o max_bytes + 1 si quien llama lo pasa).
read_bounded_file = _read_file

# Alias publicos de dos ayudantes de solo lectura (los usa tools/sl_product.py): enlace o punto de reanalisis, e
# identidad de carpeta (falso solo si ambos traen st_ino y difieren).
# AVISO: same_identity es LAXA con st_ino 0 (devuelve verdadero si alguno de los dos no trae identidad): sirve para
# carpetas si quien llama trata st_ino 0 aparte; para un ARCHIVO usa strict_same_file, que falla cerrado sin identidad.
is_link = _is_link
same_identity = _same_identity
# Identidad estricta de un archivo abierto (sin st_ino falla cerrado; ademas exige un solo enlace duro).
strict_same_file = _strict_same_file


def _invalid(reason, etag, problems=()):
    return ConfigRead("invalido", None, reason, etag, tuple(problems))


def read_config(target):
    """Lee y valida <target>/synclayer-config.json. Nunca lanza por el contenido: devuelve ConfigRead con status
    'ausente' (data {}), 'valido' (data) o 'invalido' (reason de READ_REASONS; problems solo con invalid_config).
    etag: SHA-256 de los bytes leidos (valido o invalido con contenido), 'ausente' sin archivo; con too_large, el
    SHA-256 del prefijo leido mas "|tamano|mtime_ns"; en los estados estructurales (target no valido, no absoluto,
    que no existe o no es carpeta, enlace, not_file, unreadable) el valor fijo 'ilegible'. Limite aceptado: la
    edicion de un archivo de mas de 64 KiB que conserve tamano y mtime_ns da el mismo etag. `target` debe ser una
    ruta absoluta (os.path.isabs): "C:" o una ruta relativa dan invalido/unreadable, para no resolver contra el cwd.
    Lanza ConfigError('manifest') si no se puede leer el
    manifiesto. Mas estricta que el instalador: UTF-8 estricto (con o sin BOM), JSON estricto de Python, raiz objeto,
    claves repetidas rechazadas, NaN e Infinity rechazados y `__type` buscado en el texto crudo con los escapes ya
    resueltos. Un enlace, junction o carpeta con ese nombre es invalido."""
    if type(target) is not str or not target or "\0" in target or not os.path.isabs(target):
        return _invalid("unreadable", ETAG_UNREADABLE)
    try:
        folder = os.lstat(target)
    except OSError:
        return _invalid("unreadable", ETAG_UNREADABLE)
    if _is_link(folder):
        return _invalid("link", ETAG_UNREADABLE)
    if not stat.S_ISDIR(folder.st_mode):
        return _invalid("unreadable", ETAG_UNREADABLE)
    state, raw, trace = _read_file(os.path.join(target, CONFIG_NAME))
    if state == "ausente":
        return ConfigRead("ausente", {}, None, ETAG_ABSENT, ())
    if state is not None:
        return _invalid(state, ETAG_UNREADABLE)
    if len(raw) > CONFIG_MAX_BYTES:
        # solo se leyo el comienzo: el etag suma tamano y mtime para que un cambio al final no pase inadvertido
        big = hashlib.sha256(raw)
        big.update(("|%d|%d" % trace).encode("ascii"))
        return _invalid("too_large", big.hexdigest())
    etag = hashlib.sha256(raw).hexdigest()
    try:
        text = raw.decode("utf-8")
    except UnicodeError:
        return _invalid("not_utf8", etag)
    if text.startswith(chr(0xFEFF)):
        text = text[1:]
    if not text.strip():
        return _invalid("empty", etag)
    if _has_type_marker(text):
        return _invalid("type_marker", etag)
    reason = None
    data = None
    try:
        data = json.loads(text, object_pairs_hook=_pairs, parse_constant=_reject_constant)
    except _DuplicateKey:
        reason = "duplicate_key"
    except (ValueError, RecursionError):
        reason = "bad_json"
    if reason is not None:
        return _invalid(reason, etag)
    if type(data) is not dict:
        return _invalid("not_object", etag)
    roles, manifest_paths = _load_manifest()
    problems = validate_config(data, roles, manifest_paths)
    if problems:
        return _invalid("invalid_config", etag, problems)
    return ConfigRead("valido", data, None, etag, ())


def _folder_state(target):
    """lstat de la carpeta de destino o ConfigError('target' o 'link'). Exige ruta absoluta."""
    st = None
    if type(target) is str and target and "\0" not in target and os.path.isabs(target):
        try:
            st = os.lstat(target)
        except OSError:
            st = None
    if st is None:
        raise ConfigError("target")
    if _is_link(st):
        raise ConfigError("link")
    if not stat.S_ISDIR(st.st_mode):
        raise ConfigError("target")
    return st


def _check_destination(dest):
    """El destino no existe o es un archivo normal con un solo enlace duro; si no, ConfigError."""
    try:
        st = os.lstat(dest)
    except FileNotFoundError:
        return
    except OSError:
        st = None
    if st is None:
        raise ConfigError("unreadable")
    if _is_link(st):
        raise ConfigError("link")
    if not stat.S_ISREG(st.st_mode):
        raise ConfigError("not_file")
    if st.st_nlink > 1:
        raise ConfigError("hardlink")


def _recheck(target, folder_before, dest, etag):
    """Repite, justo antes de os.replace, las comprobaciones de carpeta y destino y el etag."""
    now = _folder_state(target)
    if not _same_identity(folder_before, now):
        raise ConfigError("changed")
    _check_destination(dest)
    if read_config(target).etag != etag:
        raise ConfigConflict()


def _unlink_temporary(path):
    try:
        os.unlink(path)
    except OSError:
        pass


def _open_temporary(path):
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        return os.open(path, flags, 0o600)
    except OSError:
        return None


def _fill_temporary(fd, data):
    """Graba `data` en el descriptor, lo sincroniza si el sistema puede y lo cierra. False ante un fallo, tambien
    si falla el cierre."""
    ok = False
    try:
        try:
            if hasattr(os, "fchmod"):
                os.fchmod(fd, 0o600)
            view = memoryview(data)
            while len(view):
                view = view[os.write(fd, view):]
            try:
                os.fsync(fd)
            except OSError:
                pass
            ok = True
        except OSError:
            pass
    finally:
        try:
            os.close(fd)
        except OSError:
            ok = False
    return ok


def _replace(src, dst):
    try:
        os.replace(src, dst)
    except OSError:
        return False
    return True


def write_config(target, data, etag, replace_invalid=False):
    """Graba <target>/synclayer-config.json con serialize_config(data) y devuelve el etag nuevo (SHA-256 de los
    bytes grabados). Lanza ConfigConflict si `etag` ya no coincide con el archivo (no graba) y ConfigError (motivo
    de ERROR_REASONS) ante cualquier otro problema: datos no validos, carpeta o destino que es enlace, junction,
    carpeta o tiene mas de un enlace duro, archivo actual invalido sin replace_invalid=True. El unico archivo que se
    abre para grabar es un temporal aleatorio (O_EXCL, 0600) de la misma carpeta; las comprobaciones se repiten antes
    de os.replace y cualquier fallo, tambien Ctrl+C, borra solo ese temporal. Nunca borra la configuracion.
    `target` debe ser una ruta absoluta (os.path.isabs); si no, ConfigError('target').

    Limites aceptados (sin dir_fd en Windows no se pueden cerrar del todo): (1) si la carpeta se cambia por otra
    entre crear el temporal y os.replace, _recheck lo detecta y da 'changed', pero el temporal se borra por ruta, es
    decir en la carpeta nueva, y el de la carpeta movida queda abandonado; (2) queda una ventana residual entre
    _recheck y os.replace; (3) en Windows un Ctrl+C entre el retorno de os.open y la asignacion de fd en
    _open_temporary puede dejar un temporal sin dueno y sin borrar (el nombre aleatorio evita que choque)."""
    if type(replace_invalid) is not bool:
        raise ConfigError("bad_argument")
    manifest = _load_manifest()
    body = _serialize(data, manifest)
    if body is None:
        raise ConfigError("serialize")
    folder_before = _folder_state(target)
    dest = os.path.join(target, CONFIG_NAME)
    _check_destination(dest)
    current = read_config(target)
    if current.status == "invalido" and current.reason in _STRUCTURAL:
        raise ConfigError(current.reason)
    if type(etag) is not str or etag != current.etag:
        raise ConfigConflict()
    if current.status == "invalido" and not replace_invalid:
        raise ConfigError("invalid_file")
    tmp = os.path.join(target, "." + CONFIG_NAME + "." + os.urandom(8).hex() + ".tmp")
    owned = True   # el try cubre el temporal una vez devuelto el descriptor; el instante entre os.open y la
    #               asignacion de fd en _open_temporary no esta cubierto (limite aceptado, ver el docstring)
    try:
        fd = _open_temporary(tmp)
        if fd is None:
            owned = False   # el nombre ya existia y no es nuestro: no se toca
            raise ConfigError("tmp_create")
        if not _fill_temporary(fd, body):
            raise ConfigError("write")
        _recheck(target, folder_before, dest, current.etag)
        if not _replace(tmp, dest):
            raise ConfigError("replace")
    except BaseException:
        if owned:
            _unlink_temporary(tmp)
        raise
    return hashlib.sha256(body).hexdigest()


_DATA_NAME_RE = re.compile("[A-Za-z0-9_-][A-Za-z0-9._-]{0,63}\\Z")


def write_data_file(folder, name, data, check):
    """Graba `data` (bytes) como <folder>/<name> con el patron de write_config (Fase 13B, T3: el archivo de notas de `release notes`).
    `folder` es una carpeta absoluta que no sea enlace ni junction; `name` es un nombre simple (sin separadores). El destino no
    existe o es un archivo normal con un solo enlace duro. El unico archivo que se abre para grabar es un temporal aleatorio
    `.<name>.<16 hex>.tmp` de la misma carpeta (O_EXCL, 0600). Justo antes de os.replace se repiten la identidad de la carpeta, las
    comprobaciones del destino y `check()` (un callable sin argumentos que debe devolver exactamente True; si no, ConfigError('changed')).
    Cualquier fallo, tambien Ctrl+C (BaseException), borra solo ese temporal. No lee ni compara contenido: eso lo hace `check`.
    Lanza ConfigError (mensaje fijo, sin ruta ni contenido). Limites: como write_config (ventana entre la ultima comprobacion y
    os.replace; un Ctrl+C entre os.open y la asignacion del descriptor puede dejar un temporal sin dueno) y NO repite la cadena de
    carpetas por encima de `folder` (la validan quien llama y `check`)."""
    if (type(name) is not str or _DATA_NAME_RE.match(name) is None or type(data) is not bytes or not callable(check)):
        raise ConfigError("bad_argument")
    folder_before = _folder_state(folder)
    dest = os.path.join(folder, name)
    _check_destination(dest)
    tmp = os.path.join(folder, "." + name + "." + os.urandom(8).hex() + ".tmp")
    owned = True
    try:
        fd = _open_temporary(tmp)
        if fd is None:
            owned = False   # el nombre ya existia y no es nuestro: no se toca
            raise ConfigError("tmp_create")
        if not _fill_temporary(fd, data):
            raise ConfigError("write")
        if not _same_identity(folder_before, _folder_state(folder)):
            raise ConfigError("changed")
        _check_destination(dest)
        if check() is not True:
            raise ConfigError("changed")
        if not _replace(tmp, dest):
            raise ConfigError("replace")
    except BaseException:
        if owned:
            _unlink_temporary(tmp)
        raise


def _same_place(a, b):
    try:
        if os.path.samefile(a, b):
            return True
    except (OSError, ValueError):
        pass
    try:
        return os.path.normcase(os.path.realpath(a)) == os.path.normcase(os.path.realpath(b))
    except (OSError, ValueError):
        return False


def check_target(path, allow_user_dir=False):
    """Ruta absoluta del destino o TargetError (motivo fijo, sin la ruta). Debe existir, ser una carpeta, no ser un
    enlace ni una junction ni la raiz de una unidad, y no resolver a ~/.claude salvo allow_user_dir=True."""
    if type(allow_user_dir) is not bool:
        raise TargetError("bad_argument")
    if type(path) is not str or not path or "\0" in path:
        raise TargetError("not_text")
    reason = None
    absolute = None
    st = None
    try:
        absolute = os.path.abspath(path)
        st = os.lstat(absolute)
    except (OSError, ValueError):
        reason = "missing"
    if reason is None:
        if os.path.dirname(absolute) == absolute:
            reason = "root"
        elif _is_link(st):
            reason = "link"
        elif not stat.S_ISDIR(st.st_mode):
            reason = "not_dir"
        elif not allow_user_dir and _same_place(absolute, os.path.join(os.path.expanduser("~"), ".claude")):
            reason = "user_dir"
    if reason is not None:
        raise TargetError(reason)
    return absolute
