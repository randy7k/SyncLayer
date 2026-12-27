"""Genera las skills de los comandos /sl-* y /synclayer-* de SyncLayer (Fase 8, T10).

Uso (la raiz es la carpeta que contiene tools/, salvo que se pase --root):

    python -B tools/build_commands.py            escribe skills/<prefijo>-<comando>/SKILL.md
    python -B tools/build_commands.py --check    no escribe; sale con 0 si estan al dia, 1 si no

Origen unico: tools/commands_src/<comando>.md (una plantilla por comando) y tools/commands_src/_common.md (el
fragmento comun). Cada plantilla se genera dos veces, para los prefijos sl y synclayer: los gemelos difieren solo en
el nombre. Marcadores: {{NAME}} (nombre completo, p. ej. sl-status) y {{COMMON}} (el fragmento comun); no hay mas, y
cualquier {{ sobrante en la salida es un error. Salida ASCII, LF y un salto final. Los comandos de STANDALONE_COMMANDS
(handoff) no usan {{COMMON}} ni la linea de invocacion del lanzador. Los de HYBRID_COMMANDS (clear, Fase 10; prd, Fase 13A T11; backlog, T12; sprint, T13; release, Fase 13B T5) tampoco usan
{{COMMON}}, pero SI nombran el lanzador (sus lineas de invocacion; planner, c34: dos); no pueden nombrar sl_cli ni install.ps1. SOLO la plantilla `board` (c05, T6) admite la lista cerrada BOARD_ALLOWED (git add y commit de board.json y board-map.json) y SOLO la plantilla `planner` (c37, T10) la lista PLANNER_ALLOWED (lo mismo para planner.json y planner-map.json); SOLO la plantilla `release` admite ademas las lineas de RELEASE_ALLOWED (RELEASE_LINES mas tres de git de solo lectura o de escritura local), que incluyen `git push` y `gh` en lista cerrada; cualquier otro `gh` es un error en todas las clases. Desde la Fase 13A (T10) la
clase hibrida admite ademas bloques cercados (las demas clases, ninguno) con ordenes de git, SOLO las de GIT_LINES (lista cerrada, plan 3.7: texto exacto, con los
marcadores <ID>, <clave>, <N> y <rama-de-integracion> sin sustituir); cualquier otra linea cercada que nombre git es un error.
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
# Comandos con lanzador (T10), comandos sin el (T10b: handoff) y comandos hibridos (Fase 10: clear; despues prd, backlog, sprint, release y board). La plantilla de un comando
# sin lanzador no lleva el fragmento comun (que habla de lo que imprime el comando) ni la linea de invocacion, ni nombra el
# lanzador. La de un comando hibrido tampoco lleva el fragmento comun, pero nombra el lanzador (sus lineas de invocacion: tres en clear, cinco en prd, seis en backlog, trece en sprint; en release, la lista de RELEASE_ALLOWED; en board, ocho del lanzador (board, read, write, init, init --confirm, unmap, unmap --confirm de la lectura y unmap --confirm de la baja) y la lista BOARD_ALLOWED).
LAUNCHER_COMMANDS = ("status", "level", "alias", "plans", "dryrun", "apply")
STANDALONE_COMMANDS = ("handoff",)
# c34: `planner` (solo el inicio de sesion de Microsoft Graph, dos lineas del lanzador y ninguna de git; sin lista cerrada propia).
HYBRID_COMMANDS = ("clear", "prd", "backlog", "sprint", "release", "board", "planner")
# Ordenes de git de la lista cerrada de la Fase 13A (plan 3.7), tal como aparecen en un bloque cercado de la plantilla. Sin push,
# fetch, pull, rebase, reset, stash, clean, checkout, restore, tag, branch -d/-D/-m, --force, -f, --no-verify, -c, -C ni config.
# El mensaje del commit es de lista cerrada: una linea por mensaje, nunca texto libre. `merge` nombra la rama completa
# (refs/heads/...) para que una etiqueta con el mismo nombre no gane; `switch --no-guess` evita crear una rama local a partir
# de una remota ajena; `switch -c card/<ID>` crea desde HEAD sin punto de partida, asi que no necesita --no-guess.
GIT_COMMIT_MESSAGES = (
    "product: prd approve",
    "product: backlog admit",
    "product: backlog cancel <clave>",
    "product: sprint s<N> plan",
    "product: sprint s<N> start",
    "product: <ID> doing",
    "product: <ID> todo",
    "product: <ID> done",
    "product: sprint s<N> measure",
    "product: sprint s<N> close",
)
GIT_LINES = (
    "git branch --show-current",
    "git status --porcelain=v1 --untracked-files=all",
    "git branch --list card/<ID>",
    "git add -- docs/product",
    "git switch -c card/<ID>",
    "git switch --no-guess card/<ID>",
    "git switch --no-guess <rama-de-integracion>",
    "git merge --no-ff --no-edit refs/heads/card/<ID>",
    "git merge --abort",
    "git log --oneline --no-decorate refs/heads/<rama-de-integracion>..refs/heads/card/<ID>",
    "git diff --name-only refs/heads/<rama-de-integracion>...refs/heads/card/<ID> -- docs/product",
    "git diff --name-only refs/heads/<rama-de-integracion>...refs/heads/card/<ID>",
) + tuple('git commit -m "%s" -- docs/product' % m for m in GIT_COMMIT_MESSAGES)
# Fase 13B (T5, plan 3.4): lista cerrada PROPIA de la skill `release`, la unica que admite push, etiquetas y `gh`. GIT_LINES (22 lineas,
# comun a clear, prd, backlog y sprint) NO cambia: ninguna skill de la 13A puede empujar ni etiquetar. Marcadores: <X.Y.Z> (de la linea
# `Version:` de sl_cli), <rama-de-integracion> (de `Rama de integracion:`) y <remoto> (de `Remoto:`, que ademas debe salir como linea exacta
# de `git remote`); <remoto> solo aparece en la linea del push. Prohibido (lo fija el texto de la skill y su prueba): push con --force, -f,
# --force-with-lease, --tags, --all, --mirror, --delete, -d, --no-verify o un refspec con +; `git remote` con argumentos, git config,
# ls-remote, credential; gh auth, config, api, repo, secret; gh release create con --repo.
RELEASE_LINES = (
    "git tag --list v<X.Y.Z>",
    "git remote",
    "git add -- docs/product HISTORY.md",
    'git commit -m "release: v<X.Y.Z>" -- docs/product HISTORY.md',
    'git commit -m "product: release init" -- docs/product',
    'git commit -m "product: release remote" -- docs/product',
    'git tag -a v<X.Y.Z> -m "v<X.Y.Z>"',
    "git push --atomic --no-follow-tags --recurse-submodules=no <remoto> refs/heads/<rama-de-integracion> refs/tags/v<X.Y.Z>",
    "gh --version",
    'gh release create v<X.Y.Z> --verify-tag --title "v<X.Y.Z>" --notes-file .synclayer/release-notes.md',
)
# Las 13 ordenes que admite la skill `release`: las 10 propias mas tres de GIT_LINES (rama actual, arbol limpio y `git add -- docs/product`);
# sin `switch` ni `merge`.
RELEASE_ALLOWED = RELEASE_LINES + ("git branch --show-current", "git status --porcelain=v1 --untracked-files=all", "git add -- docs/product")
# c05 (T6, plan 3.8): lista cerrada PROPIA de la skill `board`, la unica que admite `git add` y commit de docs/product/board.json y
# docs/product/board-map.json. GIT_LINES (22) y RELEASE_LINES no cambian. <clave> sale de una linea `Escritura:` de sl_cli y se revalida
# (c mas 2 a 4 cifras). Son 7 lineas: la de `board unmap <clave>` (hallazgos de la prueba real, T8) reutiliza el `git add` del mapa y suma su
# propio commit. Sin push, tag, switch, merge ni `git add` amplio.
BOARD_ALLOWED = (
    "git branch --show-current",
    "git status --porcelain=v1 --untracked-files=all",
    "git add -- docs/product/board.json",
    'git commit -m "product: board init" -- docs/product/board.json',
    "git add -- docs/product/board-map.json",
    'git commit -m "product: board map <clave>" -- docs/product/board-map.json',
    'git commit -m "product: board unmap <clave>" -- docs/product/board-map.json',
)
# c37 (T10, plan 3.8): lista cerrada PROPIA de la skill `planner`, la unica que admite `git add` y commit de docs/product/planner.json y
# docs/product/planner-map.json. GIT_LINES (22), BOARD_ALLOWED y RELEASE_LINES no cambian. <clave> sale de una linea `Escritura:` de
# sl_cli y se revalida (c mas 2 a 4 cifras). Son 6 lineas. Sin push, tag, switch, merge, `gh` ni `git add` amplio.
PLANNER_ALLOWED = (
    "git branch --show-current",
    "git status --porcelain=v1 --untracked-files=all",
    "git add -- docs/product/planner.json",
    'git commit -m "product: planner init" -- docs/product/planner.json',
    "git add -- docs/product/planner-map.json",
    'git commit -m "product: planner map <clave>" -- docs/product/planner-map.json',
)
_GIT_WORD = re.compile(r"(?<![\w-])git(?![\w-])", re.IGNORECASE)
_GH_WORD = re.compile(r"(?<![\w-])gh(?![\w-])", re.IGNORECASE)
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


_FENCE = re.compile(r"^( {0,3})(`{3,}|~{3,})(.*)$")


def git_problems(template, closed=True, allowed=None):
    """Lineas que nombran git o gh y no estan permitidas. Con `closed` (clase hibrida) solo valen, dentro de un bloque cercado, las de
    `allowed` (por defecto GIT_LINES; la skill `release` pasa RELEASE_ALLOWED; texto exacto); sin `closed` (clases con lanzador y standalone) ninguna. Cercas al estilo CommonMark: hasta 3 espacios
    de sangria, 3 o mas comillas invertidas o tildes, cierre con el mismo caracter y longitud >=; una cerca sin cerrar llega al final.
    Un bloque de codigo con sangria de 4 o mas espacios (o tabulador) que nombre git siempre es un error. Lista vacia = cumple.
    Limites: es texto, no un parser de Markdown (g\\it, git partido en dos lineas o con comillas no se reconocen; `git-x` no cuenta
    como git); varias lineas de GIT_LINES en un mismo bloque se aceptan (el contrato de bloques de A20 a A22 las ata); la prosa que
    nombra git fuera de una cerca con sangria menor de 4 no se verifica; tampoco <pre>/<code> ni el texto en linea con git. Una linea
    fuera de una cerca con tres comillas invertidas o ~~~ que no case con la forma admitida (tras una marca de lista o `>`, o con una
    comilla invertida en la linea de apertura) es un error en TODAS las clases."""
    allowed = GIT_LINES if allowed is None else allowed
    out = []
    fence = None   # (caracter, longitud, sangria) mientras hay un bloque abierto
    for line in template.split("\n"):
        m = _FENCE.match(line)
        if fence is None:
            if m and not (m.group(2)[0] == "`" and "`" in m.group(3)):
                fence = (m.group(2)[0], len(m.group(2)), len(m.group(1)))
            elif "```" in line or "~~~" in line:
                # una cerca que CommonMark puede reconocer pero este verificador no (tras una marca de lista o `>`, o con una
                # comilla invertida en el info string): se cierra por defecto, no se adivina la paridad de las cercas
                out.append("cerca no reconocida: " + line[:60])
            elif (_GIT_WORD.search(line) or _GH_WORD.search(line)) and (line.startswith("    ") or line.startswith("\t")):
                out.append(line[:80])
        elif m and m.group(2)[0] == fence[0] and len(m.group(2)) >= fence[1] and not m.group(3).strip():
            fence = None
        elif _GIT_WORD.search(line) or _GH_WORD.search(line):
            body = line
            for _ in range(fence[2]):
                if body.startswith(" "):
                    body = body[1:]
            if not closed or body not in allowed:
                out.append(line[:80])
    return out


def _allowed_for(command):
    """Lista cerrada de ordenes de git de la plantilla de `command` (None = GIT_LINES)."""
    if command == "release":
        return RELEASE_ALLOWED
    if command == "board":
        return BOARD_ALLOWED
    if command == "planner":
        return PLANNER_ALLOWED
    return None


def render(template, name, command, common):
    """Texto de la skill `name` a partir de la plantilla de `command` y del fragmento comun."""
    if command not in COMMANDS:
        raise BuildError("comando desconocido: " + command[:40])
    if git_problems(common, closed=False):
        raise BuildError(COMMON_NAME + " lleva una orden de git o una cerca no reconocida")
    if git_problems(template, closed=command in HYBRID_COMMANDS, allowed=_allowed_for(command)):
        raise BuildError("la plantilla de " + command + " lleva una orden de git no admitida (solo la clase hibrida admite la lista cerrada)")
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
    """{ruta relativa con /: texto} de las veintiocho skills."""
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
