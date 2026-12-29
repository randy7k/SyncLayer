"""Guarda de la configuracion de Claude Code del PROYECTO frente a variables de entorno que cambien la fuente de Azure CLI (c43, A1; M1 de c38).

Solo biblioteca estandar (`json`, `os`, `stat`) y `ui_config` (lector acotado), ASCII. Sin red, sin procesos, sin escritura, sin leer el entorno.

Que hace: con la fuente `azcli`, `check_project(project_root)` mira `<proyecto>/.claude/settings.json` y `<proyecto>/.claude/settings.local.json`; si el
bloque `env` de alguno define una variable `SYNCLAYER_PLANNER_*`, `PATH`, `AZURE_CONFIG_DIR`, `USERPROFILE`, `HOME`, `HOMEDRIVE` o `HOMEPATH` (sin
distinguir mayusculas: el entorno de Windows no las distingue), falla CERRADO con el motivo fijo `project_env`, sin repetir ningun nombre ni valor.
Un archivo ausente vale; ilegible, enlace, carpeta, con mas de un enlace duro, mayor que SETTINGS_MAX, no UTF-8, JSON no estricto (claves repetidas,
NaN, Infinity, profundidad excesiva), raiz que no es un objeto o `env` que no es un objeto: `project_env`. `env_problem(texto)` es la parte pura.

Es un control PROPIO (para que un repositorio ajeno no fije la fuente, el PATH o el perfil con su configuracion versionada): NO es la mitigacion
de la comprobacion del inquilino.

LIMITES (no los documentes como resueltos):
  - NO ve la configuracion de USUARIO (`~/.claude/settings.json`), la gestionada ni las politicas, ni las variables del entorno de la sesion.
  - Solo mira la raiz del proyecto: no sube a carpetas padre ni a `.claude/settings.json` de otros niveles.
  - Si Claude Code aplica o no el bloque `env` de esos archivos a las ordenes que ejecuta esta SIN VERIFICAR (la guarda parte de la posibilidad).
  - Una ventana entre esta lectura y el lanzamiento de `az`; el archivo puede cambiar despues (heuristica, no un sandbox).
  - Otras variables que cambian el comportamiento de az o de Python (otras AZURE_*, HTTPS_PROXY, PYTHON*) no se vigilan aqui.
"""
import json
import os
import stat

import ui_config

REASONS = ("project_env",)
SETTINGS_DIR = ".claude"
SETTINGS_FILES = ("settings.json", "settings.local.json")
SETTINGS_MAX = 256 * 1024
JSON_MAX_DEPTH = 32
FORBIDDEN_PREFIX = "SYNCLAYER_PLANNER_"
FORBIDDEN_NAMES = ("PATH", "AZURE_CONFIG_DIR", "USERPROFILE", "HOME", "HOMEDRIVE", "HOMEPATH")
PROBLEM = "project_env"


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


def _forbidden(name):
    if type(name) is not str:
        return True
    upper = name.upper()
    return upper.startswith(FORBIDDEN_PREFIX) or upper in FORBIDDEN_NAMES


def env_problem(text):
    """None si el texto de un settings.json NO define variables vigiladas; si no, PROBLEM. Pura. Cualquier forma inesperada es PROBLEM."""
    if type(text) is not str:
        return PROBLEM
    try:
        if not _depth_ok(text):
            return PROBLEM
        data = json.loads(text, object_pairs_hook=_pairs, parse_constant=_constant)
    except (ValueError, RecursionError):
        return PROBLEM
    if type(data) is not dict:
        return PROBLEM
    if "env" not in data:
        return None
    env = data["env"]
    if type(env) is not dict:
        return PROBLEM
    for name in env:
        if _forbidden(name):
            return PROBLEM
    return None


def _file_problem(path):
    try:
        st = os.lstat(path)
    except (FileNotFoundError, NotADirectoryError):
        return None
    except (OSError, ValueError):
        return PROBLEM
    if ui_config.is_link(st) or not stat.S_ISREG(st.st_mode) or st.st_nlink != 1 or not st.st_ino:
        return PROBLEM
    state, raw, _trace = ui_config.read_bounded_file(path, expect=st, max_bytes=SETTINGS_MAX)
    if state is not None or type(raw) is not bytes or len(raw) > SETTINGS_MAX:
        return PROBLEM
    try:
        text = raw.decode("utf-8-sig")
    except ValueError:
        return PROBLEM
    raw = None
    return env_problem(text)


def check_project(project_root):
    """None si la configuracion del proyecto no fija variables vigiladas; PROBLEM si las fija o no se puede comprobar. No lanza por el contenido."""
    if type(project_root) is not str or not project_root or "\x00" in project_root or not os.path.isabs(project_root):
        return PROBLEM
    folder = os.path.join(project_root, SETTINGS_DIR)
    try:
        info = os.lstat(folder)
    except (FileNotFoundError, NotADirectoryError):
        return None
    except (OSError, ValueError):
        return PROBLEM
    if ui_config.is_link(info) or not stat.S_ISDIR(info.st_mode):
        return PROBLEM
    for name in SETTINGS_FILES:
        if _file_problem(os.path.join(folder, name)) is not None:
            return PROBLEM
    return None
