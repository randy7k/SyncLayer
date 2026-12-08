"""Genera las skills de los comandos /sl-* y /synclayer-* de SyncLayer (Fase 8, T10).

Uso (la raiz es la carpeta que contiene tools/, salvo que se pase --root):

    python -B tools/build_commands.py            escribe skills/<prefijo>-<comando>/SKILL.md
    python -B tools/build_commands.py --check    no escribe; sale con 0 si estan al dia, 1 si no

Origen unico: tools/commands_src/<comando>.md (una plantilla por comando) y tools/commands_src/_common.md (el
fragmento comun). Cada plantilla se genera dos veces, para los prefijos sl y synclayer: los gemelos difieren solo en
el nombre. Marcadores: {{NAME}} (nombre completo, p. ej. sl-status) y {{COMMON}} (el fragmento comun); no hay mas, y
cualquier {{ sobrante en la salida es un error. Salida ASCII, LF y un salto final. Los comandos de STANDALONE_COMMANDS
(handoff) no usan {{COMMON}} ni la linea de invocacion del lanzador. Los de HYBRID_COMMANDS (clear, Fase 10) tampoco usan
{{COMMON}}, pero SI nombran el lanzador (solo sus tres lineas de invocacion: vista previa, lectura y borrado); no pueden nombrar sl_cli ni
install.ps1.
`--check` compara con CRLF normalizado a LF (con core.autocrlf un checkout deja los archivos en CRLF; mismo criterio
que el hash canonico de tools/build_manifest.py). Las fuentes no admiten bytes de control salvo LF (ni CR suelta).
Antes de escribir se rechazan, con lstat, enlaces y puntos de reanalisis en skills/, en la carpeta de cada comando y en
el archivo, y un archivo con mas de un enlace duro (escribir a traves de el pisaria el archivo de fuera). Cada archivo se
escribe en un temporal aleatorio de la misma carpeta (O_EXCL), se repite el lstat y se pasa con os.replace (mismo patron
que ui_config.write_config); cualquier fallo borra solo ese temporal.

Tras cambiar una plantilla: este script y despues python -B tools/build_manifest.py (cuando los archivos esten
gestionados, desde T11). Solo biblioteca estandar.
"""

import os
import re
import secrets
import stat
import sys

PREFIXES = ("sl", "synclayer")
# Comandos con lanzador (T10), comandos sin el (T10b: handoff) y comandos hibridos (Fase 10: clear). La plantilla de un comando
# sin lanzador no lleva el fragmento comun (que habla de lo que imprime el comando) ni la linea de invocacion, ni nombra el
# lanzador. La de un comando hibrido tampoco lleva el fragmento comun, pero nombra el lanzador (sus tres lineas de invocacion).
LAUNCHER_COMMANDS = ("status", "level", "alias", "plans", "dryrun", "apply")
STANDALONE_COMMANDS = ("handoff",)
HYBRID_COMMANDS = ("clear",)
COMMANDS = LAUNCHER_COMMANDS + STANDALONE_COMMANDS + HYBRID_COMMANDS
SRC_DIR = ("tools", "commands_src")
COMMON_NAME = "_common.md"
OUT_DIR = "skills"
OUT_NAME = "SKILL.md"


class BuildError(ValueError):
    """Entrada que no se puede convertir en skill."""


def _read_source(path):
    try:
        with open(path, "rb") as f:
            data = f.read()
    except OSError as exc:
        raise BuildError("no se puede leer " + os.path.basename(path)) from exc
    data = data.replace(b"\r\n", b"\n")
    if re.search(rb"[\x00-\x09\x0b-\x1f\x7f]", data):
        raise BuildError(os.path.basename(path) + " lleva bytes de control")
    try:
        text = data.decode("ascii")
    except UnicodeDecodeError as exc:
        raise BuildError(os.path.basename(path) + " no es ASCII") from exc
    return text


def render(template, name, command, common):
    """Texto de la skill `name` a partir de la plantilla de `command` y del fragmento comun."""
    if command not in COMMANDS:
        raise BuildError("comando desconocido: " + command[:40])
    if command in STANDALONE_COMMANDS:
        if "{{COMMON}}" in template or "{{NAME}}" not in template:
            raise BuildError("la plantilla de " + command + " debe llevar {{NAME}} y no {{COMMON}}")
        if "launcher.py" in template or "sl_cli" in template:
            raise BuildError("la plantilla de " + command + " no puede nombrar el lanzador ni sl_cli")
    elif command in HYBRID_COMMANDS:
        if "{{COMMON}}" in template or "{{NAME}}" not in template:
            raise BuildError("la plantilla de " + command + " debe llevar {{NAME}} y no {{COMMON}}")
        if "sl_cli" in template or "install.ps1" in template:
            raise BuildError("la plantilla de " + command + " no puede nombrar sl_cli ni install.ps1")
    elif "{{COMMON}}" not in template or "{{NAME}}" not in template:
        raise BuildError("la plantilla de " + command + " debe llevar {{NAME}} y {{COMMON}}")
    if "{{" in common:
        raise BuildError(COMMON_NAME + " no puede llevar marcadores")
    lines = template.split("\n")
    if lines[0] != "---" or "---" not in lines[1:]:
        raise BuildError("la plantilla de " + command + " no abre un frontmatter")
    close = lines.index("---", 1)
    note = ("<!-- Archivo generado por tools/build_commands.py a partir de tools/commands_src/" + command
            + ".md; no lo edites a mano. -->")
    lines.insert(close + 1, note)
    text = "\n".join(lines).replace("{{COMMON}}", common.strip("\n")).replace("{{NAME}}", name)
    if "{{" in text or "}}" in text:
        raise BuildError("marcador desconocido en " + command)
    text = text.rstrip("\n") + "\n"
    try:
        text.encode("ascii")
    except UnicodeEncodeError as exc:
        raise BuildError("la salida de " + command + " no es ASCII") from exc
    return text


def expected(root):
    """{ruta relativa con /: texto} de las dieciseis skills."""
    src = os.path.join(root, *SRC_DIR)
    common = _read_source(os.path.join(src, COMMON_NAME))
    out = {}
    for command in COMMANDS:
        template = _read_source(os.path.join(src, command + ".md"))
        for prefix in PREFIXES:
            name = prefix + "-" + command
            out[OUT_DIR + "/" + name + "/" + OUT_NAME] = render(template, name, command, common)
    return out


def _unexpected(root, wanted):
    """Archivos bajo skills/ que el generador no produce."""
    base = os.path.join(root, OUT_DIR)
    found = []
    for folder, _dirs, files in os.walk(base):
        for f in files:
            rel = os.path.relpath(os.path.join(folder, f), root).replace(os.sep, "/")
            if rel not in wanted:
                found.append(rel)
    return sorted(found)


_REPARSE = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)


def _link_problem(path, is_file=False):
    """Un mensaje si `path` existe y es un enlace o un punto de reanalisis (junction incluida) o, con `is_file`, un
    archivo con mas de un enlace duro; None si no existe o es normal."""
    try:
        info = os.lstat(path)
    except FileNotFoundError:
        return None
    except OSError:
        return "no se puede comprobar " + os.path.basename(path)
    if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & _REPARSE:
        return os.path.basename(path) + " es un enlace o un punto de reanalisis"
    if is_file and getattr(info, "st_nlink", 1) > 1:
        return os.path.basename(path) + " tiene mas de un enlace duro"
    return None


def _write_file(path, data):
    """Escribe `data` en un temporal O_EXCL de la carpeta de `path`, repite las comprobaciones de enlace y lo pasa a
    `path` con os.replace. Nunca abre `path` para escribir: un enlace duro no arrastra al archivo de fuera."""
    tmp = os.path.join(os.path.dirname(path), "." + OUT_NAME + "." + secrets.token_hex(8) + ".tmp")
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
    fd = None
    try:
        fd = os.open(tmp, flags, 0o666)
        with os.fdopen(fd, "wb") as f:
            fd = None
            f.write(data)
        for check, is_file in ((os.path.dirname(path), False), (path, True)):
            problem = _link_problem(check, is_file)
            if problem:
                raise BuildError("no se escribe: " + problem)
        os.replace(tmp, path)
    except BuildError:
        _drop(tmp, fd)
        raise
    except BaseException as exc:
        _drop(tmp, fd)
        if isinstance(exc, OSError):
            raise BuildError("no se puede escribir " + os.path.basename(os.path.dirname(path))) from exc
        raise


def _drop(tmp, fd):
    """Cierra el descriptor que quedara abierto y borra solo el temporal propio."""
    if fd is not None:
        try:
            os.close(fd)
        except OSError:
            pass
    try:
        os.remove(tmp)
    except OSError:
        pass


def write_all(root, wanted):
    """Escribe las skills. Antes de abrir nada comprueba skills/, cada carpeta de comando y cada archivo con lstat."""
    paths = [os.path.join(root, *rel.split("/")) for rel in sorted(wanted)]
    to_check = [os.path.join(root, OUT_DIR)]
    for path in paths:
        to_check += [os.path.dirname(path), path]
    for path in to_check:
        problem = _link_problem(path, path in paths)
        if problem:
            raise BuildError("no se escribe: " + problem)
    for rel, path in zip(sorted(wanted), paths):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        _write_file(path, wanted[rel].encode("ascii"))
    return len(wanted)


def _default_root():
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main(argv):
    check = False
    root = _default_root()
    args = list(argv)
    while args:
        arg = args.pop(0)
        if arg == "--check":
            check = True
        elif arg == "--root" and args:
            root = args.pop(0)
        else:
            print("uso: build_commands.py [--check] [--root CARPETA]", file=sys.stderr)
            return 1
    try:
        wanted = expected(root)
    except BuildError as exc:
        print("error: " + str(exc), file=sys.stderr)
        return 1
    if check:
        stale = []
        for rel, text in sorted(wanted.items()):
            try:
                with open(os.path.join(root, *rel.split("/")), "rb") as f:
                    current = f.read()
            except OSError:
                current = None
            if current is not None:
                current = current.replace(b"\r\n", b"\n")
            if current != text.encode("ascii"):
                stale.append(rel)
        stale += _unexpected(root, wanted)
        if not stale:
            return 0
        print("skills fuera de fecha o ajenas: " + ", ".join(stale)
              + ". Regeneralas con: python -B tools/build_commands.py", file=sys.stderr)
        return 1
    try:
        count = write_all(root, wanted)
    except BuildError as exc:
        print("error: " + str(exc), file=sys.stderr)
        return 1
    print("escritas %d skills en %s/" % (count, OUT_DIR))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
