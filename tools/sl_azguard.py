"""Guarda de la configuracion de Claude Code del PROYECTO frente a variables de entorno que cambien la fuente de Azure CLI (c43, A1; M1 de c38).

Solo biblioteca estandar (`json`, `os`, `stat`) y `ui_config` (lector acotado), ASCII. Sin red, sin procesos, sin escritura, sin leer variables
de entorno (la carpeta personal sale de `os.path.expanduser`).

Que hace: con la fuente `azcli`, `check_project(project_root, cwd=None)` mira `.claude/settings.json` y `.claude/settings.local.json` de la raiz del
proyecto, si se da `cwd`, de CADA carpeta desde el `cwd` hasta la raiz (ambas incluidas; un `cwd` fuera de la raiz es `project_env`) y de TODAS
las carpetas por encima de la raiz hasta la raiz de la unidad (proyecto sin .git, submodulos, sesion abierta en un ancestro), EXCEPTO la carpeta
personal del usuario (`os.path.expanduser("~")`, comparada por identidad), cuyo `.claude` es configuracion de USUARIO y no del proyecto: ahi
solo se vigilan `USERPROFILE`, `HOME`, `HOMEDRIVE` y `HOMEPATH` (las demas variables son configuracion legitima de usuario; las de perfil
no, porque un settings hostil las usaria para declararse "personal"); si el
bloque `env` de alguno define una variable `SYNCLAYER_PLANNER_*`, `PATH`, `AZURE_CONFIG_DIR`, `USERPROFILE`, `HOME`, `HOMEDRIVE`, `HOMEPATH`, `APPDATA`,
`LOCALAPPDATA`, `TEMP`, `TMP`, `ProgramData`, `windir`, `SystemRoot`, `ComSpec` o `PATHEXT` (sin distinguir mayusculas: el entorno de Windows no las
distingue), o un nombre con `=`, controles o espacios al borde, falla CERRADO con el motivo fijo `project_env`, sin repetir ningun nombre ni valor.
Un archivo ausente vale; ilegible, enlace, carpeta, con mas de un enlace duro, mayor que SETTINGS_MAX, no UTF-8, JSON no estricto (claves repetidas,
NaN, Infinity, profundidad excesiva), raiz que no es un objeto o `env` que no es un objeto: `project_env`. `env_problem(texto)` es la parte pura.

Es un control PROPIO (para que un repositorio ajeno no fije la fuente, el PATH o el perfil con su configuracion versionada): NO es la mitigacion
de la comprobacion del inquilino.

LIMITES (no los documentes como resueltos):
  - NO ve la configuracion de USUARIO (`~/.claude/settings.json`), la gestionada ni las politicas, ni los hooks, ni las variables del entorno de la sesion.
  - El recorrido de ancestros es por texto (sin resolver enlaces de las carpetas intermedias). Un ancestro legitimo con `.claude/settings.json` que
    fije alguna variable vigilada (p. ej. una carpeta de trabajo compartida con su propia configuracion) hace que la fuente azcli falle cerrado
    con `project_env`: se acepta a cambio de no omitir esas carpetas (declarado). Un `.claude` ancestro que niegue la lectura tambien falla cerrado.
  - La carpeta personal se reconoce por identidad (`st_ino` distinto de 0); si no se puede comparar (volumen sin identidad), se comprueba COMPLETA.
    La carpeta personal sale de `expanduser`, que lee USERPROFILE o HOMEDRIVE+HOMEPATH: si el proceso ya heredo un perfil falso (fijado antes de
    esta lectura) esta guarda no lo ve; solo cubre que el settings de ESA carpeta (la apuntada por el perfil) no fije variables de perfil.
  - Si un recorrido de ancestros agota el tope de 256 pasos (ruta absurda) se falla cerrado.
  - Un archivo que cambie DESPUES de esta lectura no se ve, ni las variables que Claude Code ya cargo antes.
  - Si Claude Code aplica o no el bloque `env` de esos archivos a las ordenes que ejecuta esta SIN VERIFICAR (la guarda parte de la posibilidad).
  - Una ventana entre esta lectura y el lanzamiento de `az`; el archivo puede cambiar despues (heuristica, no un sandbox).
  - Otras variables que cambian el comportamiento de az o de Python (otras AZURE_*, HTTPS_PROXY, PYTHON*) no se vigilan aqui.
  - Un perfil (USERPROFILE, HOME, AZURE_CONFIG_DIR) en una ruta UNC normal NO se rechaza (hay perfiles corporativos legitimos en red): es limite.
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
PROFILE_NAMES = ("USERPROFILE", "HOME", "HOMEDRIVE", "HOMEPATH")
FORBIDDEN_NAMES = ("PATH", "AZURE_CONFIG_DIR", "USERPROFILE", "HOME", "HOMEDRIVE", "HOMEPATH", "APPDATA", "LOCALAPPDATA", "TEMP", "TMP",
                   "PROGRAMDATA", "WINDIR", "SYSTEMROOT", "COMSPEC", "PATHEXT")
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


def _forbidden(name, profile_only=False):
    if type(name) is not str:
        return True
    if name != name.strip() or "=" in name or any(ord(char) < 32 or ord(char) == 127 for char in name):
        return True
    upper = name.upper()
    if profile_only:
        return upper in PROFILE_NAMES
    return upper.startswith(FORBIDDEN_PREFIX) or upper in FORBIDDEN_NAMES


def env_problem(text, profile_only=False):
    """None si el texto de un settings.json NO define variables vigiladas (con `profile_only`, solo las de perfil: `PROFILE_NAMES`); si no,
    PROBLEM. Pura. Cualquier forma inesperada es PROBLEM."""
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
        if _forbidden(name, profile_only):
            return PROBLEM
    return None


def _file_problem(path, profile_only=False):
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
    return env_problem(text, profile_only)


def _folder_problem(folder_root, profile_only=False):
    """None si `<carpeta>/.claude` no existe o sus dos archivos de ajustes no fijan variables vigiladas; PROBLEM si las fijan o no se pueden comprobar."""
    folder = os.path.join(folder_root, SETTINGS_DIR)
    try:
        info = os.lstat(folder)
    except (FileNotFoundError, NotADirectoryError):
        return None
    except (OSError, ValueError):
        return PROBLEM
    if ui_config.is_link(info) or not stat.S_ISDIR(info.st_mode):
        return PROBLEM
    for name in SETTINGS_FILES:
        if _file_problem(os.path.join(folder, name), profile_only) is not None:
            return PROBLEM
    return None


def _same_folder(a, b):
    """Misma carpeta por identidad (dispositivo e indice, ambos con `st_ino` distinto de 0: sin identidad estable no se afirma nada); un fallo es False."""
    try:
        sa = os.stat(a)
        sb = os.stat(b)
    except (OSError, ValueError):
        return False
    return bool(sa.st_ino) and sa.st_ino == sb.st_ino and sa.st_dev == sb.st_dev


def _ancestors(project_root):
    """Las carpetas por encima de `project_root` hasta la raiz de la unidad, por texto (la raiz de la unidad incluida); None si el recorrido agota
    el tope de pasos (no se puede afirmar nada: el llamador falla cerrado)."""
    out = []
    cur = os.path.abspath(project_root)
    for _step in range(256):
        parent = os.path.dirname(cur)
        if not parent or parent == cur:
            return out
        out.append(parent)
        cur = parent
    return None


def _personal(folder, home):
    return home is not None and (os.path.normcase(os.path.abspath(folder)) == os.path.normcase(os.path.abspath(home)) or _same_folder(folder, home))


def _home():
    """La carpeta personal del usuario o None si no se resuelve (`~` sin expandir)."""
    try:
        home = os.path.expanduser("~")
    except (OSError, ValueError, KeyError):
        return None
    return home if type(home) is str and home != "~" and os.path.isabs(home) else None


def _chain(project_root, cwd):
    """Las carpetas desde `cwd` hasta `project_root` (ambas incluidas), por texto; None si `cwd` no esta dentro de la raiz."""
    root = os.path.normcase(os.path.abspath(project_root))
    cur = os.path.abspath(cwd)
    out = []
    for _step in range(256):
        out.append(cur)
        if os.path.normcase(cur) == root or _same_folder(cur, project_root):
            return out
        parent = os.path.dirname(cur)
        if not parent or parent == cur:
            return None
        cur = parent
    return None


def check_project(project_root, cwd=None):
    """None si la configuracion del proyecto (la raiz, con `cwd` cada carpeta desde el `cwd` hasta la raiz, y todo ancestro de la raiz; en la
    carpeta personal solo se vigilan las variables de perfil) no fija variables vigiladas; PROBLEM si las fija, si el `cwd` no esta dentro de la raiz o no se puede comprobar. No lanza
    por el contenido."""
    if type(project_root) is not str or not project_root or "\x00" in project_root or not os.path.isabs(project_root):
        return PROBLEM
    folders = [project_root]
    if cwd is not None:
        if type(cwd) is not str or not cwd or "\x00" in cwd or not os.path.isabs(cwd):
            return PROBLEM
        chain = _chain(project_root, cwd)
        if chain is None:
            return PROBLEM
        folders = chain + [project_root]
    for folder in folders:
        if _folder_problem(folder) is not None:
            return PROBLEM
    home = _home()
    ancestors = _ancestors(project_root)
    if ancestors is None:
        return PROBLEM
    for folder in ancestors:
        if _folder_problem(folder, _personal(folder, home)) is not None:
            return PROBLEM
    return None
