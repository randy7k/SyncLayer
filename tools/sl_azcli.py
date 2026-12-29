"""Resolucion segura del ejecutable `az` (Azure CLI) a una ruta absoluta (FR-15, h).

Solo biblioteca estandar (`os`, `re`, `stat`), ASCII. SOLO resuelve una ruta: no ejecuta
`az`, no lanza procesos, no abre red, no lee el entorno (ni `os.environ` ni `shutil.which`).
Todo llega como parametro.

Contrato de entrada para el llamador (c43):
    resolve_az(path_value, cwd, project_root, clone_root) -> str (ruta absoluta)
  - path_value: texto con el PATH que el LLAMADOR decide usar (separado con `os.pathsep`).
    El lanzador entrega al hijo un PATH reducido a carpetas del sistema, donde `az` no
    suele estar: c43 debe hacer llegar la ubicacion por un camino definido (por ejemplo,
    un nombre de variable propio pasado SOLO con el subcomando `planner`, o el PATH del
    usuario como dato de ese subcomando) y entregarlo aqui; esta funcion lo valida.
  - cwd, project_root, clone_root: rutas absolutas (la carpeta actual del usuario, la raiz
    resuelta del proyecto y la raiz del clon de SyncLayer). `cwd` debe ser el `--cwd` del
    usuario, nunca `os.getcwd()` del proceso del clon.
  Devuelve la ruta (realpath estricto) del primer candidato valido, en orden de PATH y de
  extension. Lanza AzError (reason de REASONS, mensaje fijo sin rutas ni datos) si no hay ninguno.

Reglas: se descartan entradas vacias, relativas (`C:bin`, `\\x`), con comillas, NUL o `:`
tras la unidad (flujos NTFS), UNC, y toda entrada (o candidato) que este dentro de cwd,
project_root o clone_root, o sea igual a ellas, por texto, tras resolver enlaces y junctions
(`realpath` con strict) y por IDENTIDAD (`lstat`: volumen e indice) de cada ancestro de la ruta
real; si la identidad no se puede obtener (`st_ino` 0 o error) se descarta el candidato (la
zona: `zone`). La ruta resuelta de zonas, entradas y candidato debe ser absoluta con unidad
(no `\\\\`, `\\\\?\\`, `\\\\.\\`, ni relativa); una zona resuelta que sea UNC, relativa o inexistente
da `zone`. La ruta real del candidato rechaza ademas los caracteres de cmd.exe `& | < > ^ % ! " , ; =`
y los de control (espacios y parentesis valen). En Windows solo `az.cmd` y `az.exe` (no
`.bat`: Azure CLI instala `az.cmd`); en POSIX `az` con permiso de ejecucion. El candidato
debe ser un archivo regular, con UN enlace duro (`st_nlink` 1), sin reanalisis y que no llegue
por enlace.

LIMITES (para c40 y c43; no los documentes como resueltos):
  - Con `cwd` en la raiz de la unidad, o en una carpeta que contenga la instalacion de Azure
    CLI, siempre da `not_found` (esa carpeta es una zona excluida).
  - Hay una ventana TOCTOU entre resolver y lanzar: c43 debe resolver justo antes de lanzar,
    UNA vez por invocacion, y lanzar exactamente la ruta devuelta.
  - No se comprueba quien puede escribir en la carpeta elegida.
  - Las instalaciones de Azure CLI hechas por un gestor que use enlaces duros, `az.bat` y un
    `az` que sea enlace simbolico POSIX (Homebrew) fallan cerrado.
  - En un volumen sin identidad estable (`st_ino` 0) todo falla cerrado.
  - Las zonas se comparan por identidad contra cada ancestro de la entrada, resuelto de una vez
    (`realpath`). Una cadena de enlaces con un salto intermedio dentro de una zona que el
    `realpath` final ya no muestra no se recorre enlace a enlace (residual, no probado).
  - cwd o proyecto en una unidad de red mapeada: da siempre `zone` (POSIBLE, no probado real).
  - Un `az` bajo una ruta con `& ^ % ! , ; =` (o `| < > "`) da `not_found`: c43 debe dar al
    usuario un mensaje util. c40 y c43 deben entrecomillar SIEMPRE la ruta devuelta si la pasan
    a cmd.exe (`,` `;` `=` son separadores de cmd.exe).
c43 (A1): `in_zone(path, cwd, project_root, clone_root)` -> bool, publica y pura (no lanza procesos, no lee el entorno): True si `path` (p. ej. un
perfil o AZURE_CONFIG_DIR) esta DENTRO de cwd, proyecto o clon (texto, tras resolver y por identidad, con el ancestro existente mas cercano si
la ruta no existe) o si no se puede descartar (ruta relativa, `\\\\?\\`, identidad no obtenible: falla cerrado); una UNC normal no puede estar en una zona
local y da False. Lanza AzError (bad_input si un parametro no es una ruta absoluta; zone si no se pudieron determinar las zonas).
La forma de LANZAR `az` (en Windows es un `.cmd`) no se decide aqui: c43 no debe pasar por
una linea de shell con datos variables ni resolver otros programas desde la carpeta actual.
"""
import os
import re
import stat

REASONS = ("bad_input", "zone", "not_found")

MESSAGES = {
    "bad_input": "los datos para localizar az no son validos",
    "zone": "no se pudieron determinar las carpetas excluidas",
    "not_found": "no se encontro un az valido fuera de la carpeta actual y del repositorio",
}

WINDOWS_NAMES = ("az.cmd", "az.exe")
POSIX_NAMES = ("az",)
_REPARSE = 0x400
_DRIVE_RE = re.compile(r"^[A-Za-z]:[\\/]")
_CMD_RE = re.compile(r'[&|<>^%!",;=]')


class AzError(Exception):
    def __init__(self, reason):
        self.reason = reason if reason in REASONS else "bad_input"
        Exception.__init__(self, MESSAGES[self.reason])


def _real(path):
    return os.path.realpath(path, strict=True)


def _norm(path):
    return os.path.normcase(os.path.normpath(path))


def _inside(path, zone):
    n = _norm(path)
    z = _norm(zone)
    if n == z:
        return True
    return n.startswith(z.rstrip(os.sep) + os.sep)


def _absolute(entry):
    if os.name == "nt":
        return bool(_DRIVE_RE.match(entry))
    return entry.startswith("/")


def _in_any(path, zones):
    for z in zones:
        if _inside(path, z):
            return True
    return False


def _names():
    return WINDOWS_NAMES if os.name == "nt" else POSIX_NAMES


def _text_ok(value):
    return type(value) is str and bool(value) and "\x00" not in value


def _abs_param(value):
    return _text_ok(value) and _absolute(value)


def _unc(path):
    return path.startswith("\\\\") or path.startswith("//")


def _entry_ok(entry):
    if not _text_ok(entry) or not _absolute(entry):
        return False
    if '"' in entry:
        return False
    if _unc(entry):
        return False
    if os.name == "nt" and ":" in entry[2:]:
        return False
    return True


def _real_ok(path, strict_chars=False):
    if not _text_ok(path) or not _absolute(path):
        return False
    if _unc(path):
        return False
    for c in path:
        if ord(c) < 32 or ord(c) == 127:
            return False
    if os.name == "nt" and ":" in path[2:]:
        return False
    if strict_chars and _CMD_RE.search(path):
        return False
    return True


def _ident(path):
    try:
        info = os.lstat(path)
    except (OSError, ValueError):
        return None
    if not getattr(info, "st_ino", 0):
        return None
    return (info.st_dev, info.st_ino)


def _ancestors(path):
    out = []
    cur = path
    while True:
        out.append(cur)
        parent = os.path.dirname(cur)
        if not parent or parent == cur:
            break
        cur = parent
    return out


def _excluded(path, zone_ids):
    for anc in _ancestors(path):
        ident = _ident(anc)
        if ident is None or ident in zone_ids:
            return True
    return False


def _excluded_resolved(path, zone_ids):
    """Cada ancestro de la ruta SIN resolver, ya resuelto, no debe ser una zona ni quedar sin
    identidad (alias `subst`, nombre corto 8.3 o junction hacia una zona)."""
    for anc in _ancestors(path):
        try:
            real = _real(anc)
        except (OSError, ValueError):
            return True
        if _excluded(real, zone_ids):
            return True
    return False


def _zones(cwd, project_root, clone_root):
    texts = []
    ids = set()
    failed = False
    for raw in (cwd, project_root, clone_root):
        ident = None
        real = None
        try:
            real = _real(raw)
            if _real_ok(real) and os.path.isdir(real):
                ident = _ident(real)
        except (OSError, ValueError):
            ident = None
        if ident is None:
            failed = True
            continue
        texts.append(_norm(os.path.abspath(raw)))
        texts.append(_norm(real))
        ids.add(ident)
    if failed:
        raise AzError("zone")
    return texts, ids


def _candidate(real_dir, name, zones, ids):
    path = os.path.join(real_dir, name)
    try:
        info = os.lstat(path)
    except (OSError, ValueError):
        return None
    if not stat.S_ISREG(info.st_mode):
        return None
    if getattr(info, "st_file_attributes", 0) & _REPARSE:
        return None
    if getattr(info, "st_nlink", 1) != 1:
        return None
    try:
        real = _real(path)
    except (OSError, ValueError):
        return None
    if not _real_ok(real, True):
        return None
    if _norm(os.path.dirname(real)) != _norm(real_dir):
        return None
    if _norm(os.path.basename(real)) != _norm(name):
        return None
    if _in_any(real, zones) or _excluded(real, ids):
        return None
    if os.name != "nt" and not os.access(real, os.X_OK):
        return None
    return real


def in_zone(path, cwd, project_root, clone_root):
    if not (_abs_param(cwd) and _abs_param(project_root) and _abs_param(clone_root)):
        raise AzError("bad_input")
    zones, ids = _zones(cwd, project_root, clone_root)
    if not _text_ok(path):
        return True
    flat = path.replace("/", "\\") if os.name == "nt" else path
    if flat.startswith("\\\\?\\") or flat.startswith("\\\\.\\"):
        return True
    if _unc(path):
        return False
    if not _absolute(path):
        return True
    full = os.path.abspath(path)
    if _in_any(full, zones):
        return True
    cur = full
    while not os.path.lexists(cur):
        parent = os.path.dirname(cur)
        if not parent or parent == cur:
            return True
        cur = parent
    try:
        real = _real(cur)
    except (OSError, ValueError):
        return True
    if not _real_ok(real):
        return True
    return _in_any(real, zones) or _excluded(real, ids)


def resolve_az(path_value, cwd, project_root, clone_root):
    if not _text_ok(path_value) or not (
        _abs_param(cwd) and _abs_param(project_root) and _abs_param(clone_root)
    ):
        raise AzError("bad_input")
    zones, ids = _zones(cwd, project_root, clone_root)
    found = None
    for entry in path_value.split(os.pathsep):
        if found is not None:
            break
        if not _entry_ok(entry):
            continue
        if _in_any(os.path.abspath(entry), zones):
            continue
        if _excluded_resolved(os.path.abspath(entry), ids):
            continue
        try:
            real_dir = _real(entry)
        except (OSError, ValueError):
            continue
        if not _real_ok(real_dir, True):
            continue
        if _in_any(real_dir, zones) or not os.path.isdir(real_dir):
            continue
        if _excluded(real_dir, ids):
            continue
        for name in _names():
            real = _candidate(real_dir, name, zones, ids)
            if real is not None:
                found = real
                break
    if found is None:
        raise AzError("not_found")
    return found
