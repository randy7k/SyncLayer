"""Configuracion de la UI local de SyncLayer (Fase 7, T1): validacion y serializacion de
<Target>/synclayer-config.json (claves level, aliases y plans_dir).

Modulo puro: no hace E/S salvo leer install-manifest.json (de alli salen los roles y las rutas; los roles no se
duplican). Solo biblioteca estandar y no importa nada de tests/. La autoridad es install.ps1: este validador da el
error antes de guardar y las constantes de abajo son copias atadas por tests/test_ui_config.py (caso 1), que falla si
alguna diverge del script.

Un problema es una pareja (campo, motivo): el campo es config, level, plans_dir, aliases o aliases.<rol> (el rol sale
de la lista del manifiesto) y el motivo es un codigo de una lista cerrada. Nunca se devuelve el valor recibido.
"""

import json
import os
import re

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
# Copia de $ConfigMaxBytes de install.ps1 (tope de lectura del archivo; lo usa T2).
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
    agents/<rol>.md. Unica E/S del modulo. Falla (ValueError) si el manifiesto no tiene la forma esperada."""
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


def serialize_config(data, roles=None, manifest_paths=None):
    """Bytes canonicos de la configuracion: ASCII, LF, salto final, claves en el orden level, aliases, plans_dir
    y aliases ordenados por rol. Antes de serializar exige validate_config(...) == [] (los roles y las rutas salen
    de read_manifest si no se pasan). ValueError con mensaje fijo, sin eco, ante cualquier problema."""
    try:
        if roles is None or manifest_paths is None:
            roles, manifest_paths = read_manifest()
        if validate_config(data, roles, manifest_paths):
            raise ValueError(_MSG_SERIALIZE)
        out = {}
        for key in KEYS:
            if key not in data:
                continue
            value = data[key]
            if key == "aliases":
                value = {k: value[k] for k in sorted(value)}
            out[key] = value
        text = json.dumps(out, indent=2, ensure_ascii=True, allow_nan=False) if out else "{}"
        return (text + "\n").encode("ascii")
    except (TypeError, ValueError, OSError, UnicodeError):
        raise ValueError(_MSG_SERIALIZE) from None
