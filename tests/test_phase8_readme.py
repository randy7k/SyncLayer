"""Pruebas de la documentacion de la Fase 8, T12 (comprobaciones estaticas, solo biblioteca estandar).

Casos del plan docs/plans/2026-12-01-fase8-comandos-sl.md, seccion 3.11: 44 (completo: "esfuerzo" y `effort` solo dentro
de las frases de la lista cerrada, tambien en el texto nuevo del README, de CLAUDE.md y de HISTORY.md), 46 (README:
secciones "Comandos" y "Limites de los comandos", tablas de sl_cli iguales a las del codigo, nada [H] o [V] como probado,
sin la redaccion de la Fase 8 sobre el nivel por proyecto; la Fase 9 lo describe) y 47 (README "Estructura", "Instalacion", "Niveles", "Limites del
instalador" y "Pruebas"; CLAUDE.md; HISTORY.md; la guia docs/agentes.md; el backlog).

La verdad de las tablas no se copia a ciegas: los subcomandos salen de `sl_cli.COMMANDS`, de `launcher.SUBCOMMANDS` y de
`build_commands.COMMANDS`; los codigos de salida, de los `return` de las funciones de `tools/sl_cli.py` y de
`synclayer/launcher.py` (analisis con `ast`), y se fijan ademas en una constante: si el codigo cambia, falla la prueba
que ata las dos cosas y hay que revisar el README y esta constante.

Las comprobaciones son funciones que reciben el texto, para alimentarlas con textos sinteticos y mutados: el control de
mutacion EJECUTA el verificador sobre el mutante. No se repiten los verificadores de otras fases (nombres anteriores,
promesas, NoHiddenChars): solo se reutilizan. Aqui no se escribe ningun nombre de agente (salen de names y de
rename_ref). El archivo es ASCII: los acentos se arman con chr() o se cubren con `.` en las expresiones regulares.
"""

import ast
import importlib.util
import itertools
import os
import re
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
sys.path.insert(0, HERE)
sys.path.insert(0, TOOLS)

import build_commands as bc  # noqa: E402
import history_ref  # noqa: E402
import managed_ref as mr  # noqa: E402
import rename_ref as rr  # noqa: E402
import sl_cli  # noqa: E402
import test_phase8_docs as p8  # noqa: E402
from test_phase5_docs import read_text, section  # noqa: E402
from test_phase6_docs import NOT_PROVEN, PROVEN, UNVERIFIED, claim_problems, sentences  # noqa: E402

README = os.path.join(ROOT, "README.md")
CLAUDE_MD = os.path.join(ROOT, "CLAUDE.md")
HISTORY = os.path.join(ROOT, "HISTORY.md")
BACKLOG = os.path.join(ROOT, "docs", "plans", "2026-11-19-backlog-configuracion-y-reportes.md")
SL_CLI_PATH = os.path.join(TOOLS, "sl_cli.py")
LAUNCHER_PATH = os.path.join(ROOT, "synclayer", "launcher.py")

NL = chr(10)
CR = chr(13)
I_ACUTE = chr(0xED)
O_ACUTE = chr(0xF3)
COMMANDS_TITLE = "Comandos"
LIMITS_TITLE = "L" + I_ACUTE + "mites de los comandos"
LIMITS_ANCHOR = "l" + I_ACUTE + "mites-de-los-comandos"
INSTALLER_LIMITS_TITLE = "L" + I_ACUTE + "mites del instalador"
INSTALL_TITLE = "Instalaci" + O_ACUTE + "n"
# Rutas personales: el repositorio es publico.
PERSONAL = re.compile(r"[A-Za-z]:\\Users\\|/Users/[a-z]|/home/[a-z]", re.I)

# --- la verdad del codigo ---------------------------------------------------------------------------------------------
LAUNCHER_BROAD = ("run",)   # el 0 del lanzador sale de `0 <= code <= 255`: de `run` se leen todos los enteros
SL_CLI_CODES = frozenset((0, 1, 2, 3, 130))
LAUNCHER_CODES = frozenset((0, 1, 2, 130))
LAUNCHER_CLAMP = 255   # tope del codigo del hijo en `run` (no es un codigo propio)


def load_launcher():
    spec = importlib.util.spec_from_file_location("sl_launcher_docs", LAUNCHER_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


launcher = load_launcher()


def _int_codes(node):
    """Enteros (no bool) que una expresion de `return` o de `sys.exit` entrega tal cual: la constante o las ramas de un
    `a if c else b` anidado. Un entero dentro de un corte (`[:12]`), una llamada o una comparacion no es un codigo."""
    if isinstance(node, ast.Constant) and type(node.value) is int:
        return {node.value}
    if isinstance(node, ast.IfExp):
        return _int_codes(node.body) | _int_codes(node.orelse)
    return set()


def _all_ints(node):
    return {c.value for c in ast.walk(node) if isinstance(c, ast.Constant) and type(c.value) is int}


def _is_exit_call(node):
    """`sys.exit(<n>)` o `SystemExit(<n>)`."""
    f = node.func
    return (isinstance(f, ast.Attribute) and f.attr == "exit" and isinstance(f.value, ast.Name) and f.value.id == "sys") or (
        isinstance(f, ast.Name) and f.id == "SystemExit")


def returned_ints(path, funcs=None, broad=()):
    """Los codigos de salida literales del script `path` (analisis con ast), de TODAS sus funciones (`funcs=None`) o de
    las dadas: cada `return <entero>` (tambien en las ramas de un `a if c else b`) y cada `sys.exit(<entero>)` o
    `SystemExit(<entero>)`, incluidos los de nivel de modulo. Las funciones de `broad` suman TODO entero de su `return`
    (para `run` del lanzador, donde el 0 sale de la comparacion `0 <= code`). Criterio: un entero que no es el valor
    devuelto tal cual (`[:12]` de la huella, `int(...)`) no cuenta. Un codigo que viaja en una variable (`status`,
    `exc.code`) o es el del hijo no se ve aqui: se lee donde se fija como literal."""
    tree = ast.parse(read_text(path))
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and (funcs is None or node.name in funcs):
            for ret in ast.walk(node):
                if isinstance(ret, ast.Return) and ret.value is not None:
                    found |= _all_ints(ret.value) if node.name in broad else _int_codes(ret.value)
        elif isinstance(node, ast.Call) and _is_exit_call(node) and len(node.args) == 1 and funcs is None:
            found |= _int_codes(node.args[0])
    return found


def exit_codes_dict(path):
    """Los valores enteros del literal `EXIT_CODES = {...}` del script (vacio si no existe)."""
    out = set()
    for node in ast.walk(ast.parse(read_text(path))):
        named = isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "EXIT_CODES" for t in node.targets)
        if named and isinstance(node.value, ast.Dict):
            for v in node.value.values:
                out |= _int_codes(v)
    return out


def sl_cli_codes_in_code(path=SL_CLI_PATH):
    return frozenset(returned_ints(path))


def launcher_codes_in_code(path=LAUNCHER_PATH):
    return frozenset((returned_ints(path, broad=LAUNCHER_BROAD) - {LAUNCHER_CLAMP}) | exit_codes_dict(path))


# Fase 13A (cierre): la lista de exclusion de los comandos de producto ya no existe (T17 la dejo vacia; el cierre la quito).
# Fase 13B, T10: el andamio RELEASE_PENDING se retiro (el README documenta `release`); los conteos son los del codigo.
# c05, T10a: el andamio de `board` se retiro (el README documenta `board`); los conteos son los del codigo.
# ANDAMIO TEMPORAL (c34): `planner` es un subcomando y un comando nuevos (solo el inicio de sesion de Microsoft Graph) que el README y la guia aun
# no documentan; los conteos documentados siguen en doce subcomandos y trece comandos. La tarjeta c37 documenta Planner y RETIRA este andamio
# (y los usos de `PLANNER_PENDING` de test_phase13a_docs, test_phase13b_docs y test_c05_docs). No lo uses en ningun otro sitio: lo vigila
# tests/test_c34_planner.py (`ScaffoldIsConfined`).
PLANNER_PENDING = ("planner",)
SUBCOMMANDS = tuple(c for c in sl_cli.COMMANDS if c not in PLANNER_PENDING)  # los doce (con `clear`, los tres de producto, `release` y `board`)
ALL_COMMANDS = tuple(c for c in bc.COMMANDS if c not in PLANNER_PENDING)  # los trece (suma handoff)
PREFIXES = tuple("/%s-" % p for p in bc.PREFIXES)  # /sl- y /synclayer-
TERM_LEVEL, TERM_EFFORT, TERM_SESSION = p8.TERM_LEVEL, p8.TERM_EFFORT, p8.TERM_SESSION
CLI_PARAMS_IN_CLAUDE = ("--target", "--cwd", "--show-paths", "--global", "--confirm")


def flat(text):
    return " ".join(text.split())


def drop(text, rx):
    """El texto sin ninguna coincidencia de `rx` (se repite hasta que no quede ninguna)."""
    for _ in range(8):
        new = re.sub(rx, "ZZ", text, flags=re.I)
        if new == text:
            break
        text = new
    return text


def allof(*parts, gap=250):
    """Regex que exige TODAS las partes en cualquier orden, a menos de `gap` caracteres una de otra (alternancia de las
    permutaciones; para 2 a 4 partes). El texto va aplanado: no distingue lineas ni vinetas."""
    return "|".join("(?:" + (".{0,%d}" % gap).join("(?:%s)" % q for q in perm) + ")" for perm in itertools.permutations(parts))


def missing(table, text, prefix=""):
    f = flat(text)
    return [prefix + "falta: " + label for label, rx, _ in table if not re.search(rx, f, re.I)]


# --- higiene comun del texto nuevo ------------------------------------------------------------------------------------
HV_TOPIC = re.compile(r"disable-model-invocation|permissions\.ask|bypassPermissions|dangerously-skip-permissions|"
                      r"disableSkillShellExecution|/reload-skills|\bV[0-3]\b|\[H\]|\[V\]|claude code|"
                      r"no volver a preguntar|don't ask again|AskUserQuestion", re.I)
UNVERIFIED_EXTRA = re.compile(r"por verificar|pendiente de verificar|queda sin verificar", re.I)
# Fase 9 cerrada para el README: ninguna frase vuelve a decir que el nivel por proyecto "no esta disponible", que es de
# una fase futura, que `level` exige --global ni que --cwd este reservado o no se use (la redaccion de la Fase 8).
PHASE9_STALE = re.compile(r"Fase 9, no disponible|no disponible.{0,40}Fase 9|llega en la Fase 9|(exige|requiere|obliga)\w*.{0,30}--global|"
                          r"todavia no esta disponible|--cwd.{0,200}(no se usa|reservad\w+)|(no se usa|reservad\w+).{0,200}--cwd", re.I)


def hv_problems(text):
    """Frases sobre lo marcado [H] o [V] (formato de las skills, disable-model-invocation, reglas permissions.ask,
    V0 a V3, Claude Code) dichas como probadas o verificadas, sin la marca de no verificado ni la negacion."""
    return ["[H]/[V] dicho como probado: " + s[:70] for s in sentences(text)
            if HV_TOPIC.search(s) and PROVEN.search(s) and not UNVERIFIED.search(s) and not UNVERIFIED_EXTRA.search(s)
            and not NOT_PROVEN.search(s)]


# Modismo del espanol que contiene la palabra vigilada ("de mejor esfuerzo" = en la medida de lo posible): no es el ajuste
# `effort:` ni el ajuste de la sesion. Lista cerrada.
EXTRA_VOCAB = ("de mejor esfuerzo",)


def phase9_problems(text):
    """Ninguna frase conserva la redaccion de la Fase 8 sobre el nivel por proyecto (PHASE9_STALE)."""
    return ["redaccion vieja del nivel por proyecto: " + s[:70] for s in sentences(text) if PHASE9_STALE.search(s)]


def hygiene_problems(label, text, phase9=True):
    problems = [label + ": " + p for p in claim_problems(text)]
    problems += [label + ": " + p for p in p8.vocab_problems(text, EXTRA_VOCAB)]
    problems += [label + ": " + p for p in hv_problems(text)]
    if phase9:
        problems += [label + ": " + p for p in phase9_problems(text)]
    if PERSONAL.search(text):
        problems.append(label + ": ruta o nombre personal")
    return problems


# --- tablas de Markdown -----------------------------------------------------------------------------------------------
def md_tables(text):
    """[(titulo, encabezado, filas)]: `titulo` es la ultima linea que no es de tabla antes de ella."""
    out = []
    lines = text.split(NL)
    i = 0
    caption = ""
    while i < len(lines):
        if lines[i].lstrip().startswith("|"):
            block = []
            while i < len(lines) and lines[i].lstrip().startswith("|"):
                block.append(lines[i])
                i += 1
            rows = [[c.strip() for c in b.strip().strip("|").split("|")] for b in block]
            rows = [r for r in rows if not all(re.fullmatch(r":?-{3,}:?", c) for c in r)]
            if rows:
                out.append((caption, rows[0], rows[1:]))
            continue
        if lines[i].strip():
            caption = lines[i].strip()
        i += 1
    return out


def bare(cell):
    return cell.replace("`", "").strip()


def first_ints(cell):
    return re.findall(r"\d+", cell)


def table_problems(sec):
    """Las cuatro tablas de la seccion "Comandos": los ocho comandos con los dos prefijos, los siete subcomandos de
    sl_cli y los codigos de salida de sl_cli y del lanzador (iguales a los del codigo)."""
    problems = []
    tables = md_tables(sec)
    cmd_rows = [r for _, h, rows in tables if bare(h[0]).lower() == "comando" for r in rows]
    if not cmd_rows:
        problems.append("tabla: falta la tabla de comandos (primera columna 'Comando')")
    for c in ALL_COMMANDS:
        for prefix in PREFIXES:
            if not any(p8.command_in(" ".join(r), prefix + c) for r in cmd_rows):
                problems.append("tabla de comandos: falta " + prefix + c)
    sub_rows = [r for _, h, rows in tables if bare(h[0]).lower() == "subcomando" for r in rows]
    if not sub_rows:
        problems.append("tabla: falta la tabla de subcomandos (primera columna 'Subcomando')")
    else:
        names = [bare(r[0]) for r in sub_rows]
        if sorted(names) != sorted(SUBCOMMANDS):
            problems.append("tabla de subcomandos: %s no es %s" % (sorted(names), sorted(SUBCOMMANDS)))
    kinds = {}
    for caption, header, rows in tables:
        if not re.match(r"c.digos?\b", bare(header[0]).lower()):
            continue
        low = caption.lower()
        kind = "lanzador" if "lanzador" in low else "sl_cli" if "sl_cli" in low else None
        if kind is None:
            problems.append("tabla de codigos sin 'lanzador' ni 'sl_cli' en la linea que la precede")
            continue
        if kind in kinds:
            problems.append("tabla de codigos de %s repetida" % kind)
            continue
        ints = [first_ints(r[0]) for r in rows]
        if any(len(x) != 1 for x in ints):
            problems.append("tabla de codigos de %s: cada fila lleva un solo codigo en la primera columna" % kind)
            continue
        kinds[kind] = (frozenset(int(x[0]) for x in ints), rows)
    for kind, expected in (("sl_cli", SL_CLI_CODES), ("lanzador", LAUNCHER_CODES)):
        if kind not in kinds:
            problems.append("tabla: falta la tabla de codigos de salida de " + kind)
        elif kinds[kind][0] != expected:
            problems.append("tabla de codigos de %s: %s no es %s" % (kind, sorted(kinds[kind][0]), sorted(expected)))
    if "sl_cli" in kinds:
        row3 = [r for r in kinds["sl_cli"][1] if first_ints(r[0]) == ["3"]]
        if row3 and "instalador" not in " ".join(row3[0]).lower():
            problems.append("tabla de codigos de sl_cli: la fila 3 no nombra al instalador")
    return problems


# --- README: "Comandos" y "Limites de los comandos" ------------------------------------------------------------------
# (etiqueta, regex sin distinguir mayusculas sobre el texto con espacios normalizados, frase sintetica que la cumple).
# El punto `.` cubre la vocal con tilde: este archivo es ASCII.
COMMANDS_REQUIRED = (
    ("hace falta el clon", r"(hace falta|necesit\w+|exig\w+|requier\w+).{0,80}\bclon\b",
     "Hace falta el clon del repositorio."),
    ("lanzador launcher.py", r"launcher\.py", "El lanzador instalado, launcher.py, lee el puntero synclayer-source.json."),
    ("tools/sl_cli.py", r"sl_cli\.py", "El lanzador delega en tools/sl_cli.py del clon."),
    ("level N sin --global fija el proyecto", r"level N.{0,3} sin .{0,3}--global.{0,3} fija el nivel del proyecto actual",
     "El comando level N sin --global fija el nivel del proyecto actual."),
    ("level: escribir la global exige --global", r"para escribir la global hace falta .{0,3}--global",
     "Para escribir la global hace falta --global."),
    ("level - sin --global se rechaza", r"level -.{0,3} sin .{0,3}--global.{0,3} se rechaza.{0,120}--inherit",
     "El comando level - sin --global se rechaza: volver a heredar es level --inherit."),
    ("level --inherit en dos pasos y borra", r"level --inherit.{0,6}, en dos pasos y con confirmaci.n del usuario",
     "La unica forma que borra es level --inherit, en dos pasos y con confirmacion del usuario."),
    ("linea Alcance:", r"empieza con la l.nea .{0,3}Alcance: global.{0,6} o .{0,3}Alcance: proyecto.{0,300}status.{0,6} no la lleva",
     "La salida empieza con la linea Alcance: global o Alcance: proyecto <ruta>; status no la lleva."),
    ("dryrun y apply: alcance por defecto", r"--global.{0,3} es opcional.{0,300}proyecto actual si .{0,60}synclayer-config\.json",
     "El indicador --global es opcional: sin el, dryrun y apply usan el proyecto actual si tiene synclayer-config.json."),
    ("dryrun y apply: -Project", r"-Project <ra.z validada>",
     "Con alcance de proyecto, el instalador corre con -Project <raiz validada>."),
    ("un repositorio clonado puede traer el nivel", r"repositorio clonado que traiga",
     "Un repositorio clonado que traiga la configuracion del proyecto cambia el alcance por defecto."),
    ("huella con dominio propio", r"huella.{0,80}dominio propio",
     "La huella de un plan de proyecto es de un dominio propio."),
    ("el proyecto actual sale de --cwd", r"sale s.lo de .{0,3}--cwd",
     "El proyecto actual sale solo de --cwd, que pone el lanzador."),
    ("la ruta del proyecto sale sin --show-paths", r"nica que sale sin .{0,3}--show-paths",
     "Esa ruta del proyecto es la unica que sale sin --show-paths."),
    ("apply en dos pasos", r"dos pasos", "El comando apply va en dos pasos."),
    ("huella", r"\bhuella\b", "El primer paso muestra la huella del plan."),
    ("--confirm", r"--confirm", "El segundo paso es apply --confirm con la huella."),
    ("AskUserQuestion", r"AskUserQuestion", "La skill pregunta con AskUserQuestion antes del segundo paso."),
    ("respuesta afirmativa", r"afirmativ\w+|respond\w+ que s.", "Hace falta tu respuesta afirmativa al plan mostrado."),
    ("nunca usa -Force", r"nunca.{0,60}-Force|sin .?-Force", "El comando apply nunca usa -Force."),
    ("exit 3 y install.ps1 a mano", r"install\.ps1.{0,160}(a mano|manual)|(a mano|manual).{0,160}install\.ps1",
     "Un MODIFICADO se resuelve corriendo install.ps1 a mano desde el clon."),
    ("solo el usuario invoca los que cambian algo",
     r"s.lo (el )?usuario.{0,80}(invoca|escribe|lanza)|(invoca|escribe|lanza).{0,60}s.lo (el )?usuario",
     "Los comandos que cambian algo los invoca solo el usuario."),
    ("sesiones abiertas", r"sesion\w*.{0,80}(abiert|reinici)|(reinici|reabr)\w+.{0,80}sesion",
     "Tras instalar, reinicia las sesiones abiertas (o usa /reload-skills): sin verificar que no vean las skills nuevas."),
    ("alfabeto de los argumentos", r"alfabeto", "Los argumentos son datos de un alfabeto cerrado."),
    ("python en el PATH", r"\bpython\b.{0,100}PATH|PATH.{0,100}\bpython\b", "Hace falta python en el PATH."),
    ("Instalador: codigo N", r"Instalador: codigo", "La salida trae la linea Instalador: codigo N."),
    ("--show-paths", r"--show-paths", "Sin --show-paths no se imprime ninguna ruta."),
    ("handoff: archivo", r"\.synclayer/handoff\.md", "El comando handoff escribe .synclayer/handoff.md."),
    ("handoff: save y resume", r"`?save`?.{0,100}`?resume`?|`?resume`?.{0,100}`?save`?",
     "Los usos de handoff son save y resume."),
    ("handoff: sin lanzador", r"handoff.{0,200}(sin|no (usa|necesita|pasa por)).{0,60}(lanzador|sl_cli)",
     "El comando handoff no usa el lanzador ni sl_cli."),
    ("termino: nivel de SyncLayer", re.escape(TERM_LEVEL), "El " + TERM_LEVEL + " es un entero de 1 a 5."),
    ("termino: effort: del agente", re.escape(TERM_EFFORT), "El " + TERM_EFFORT + " lo escribe el instalador."),
    ("termino: el de la sesion", re.escape(TERM_SESSION), "El " + TERM_SESSION + " es de Claude Code."),
)

# Piezas del "Limites de los comandos" (todo lo marcado [H] y [V] y los limites con destino T12 de las notas de T3 a T11).
LIMITS_REQUIRED = (
    ("puntero", r"synclayer-source\.json", "El puntero synclayer-source.json lleva la ruta local del clon."),
    ("puntero: ruta local o nombre de usuario", r"ruta local|nombre de usuario",
     "El puntero lleva la ruta local del clon y el nombre de usuario."),
    ("puntero: no versionarlo", r"punter\w+.{0,300}no lo versiones|no lo versiones.{0,200}dotfiles",
     "El puntero guarda la ruta local: no lo versiones, por ejemplo en un repositorio de dotfiles."),
    ("clon movido o borrado", r"clon.{0,80}(mov\w+|borr\w+)|(mov\w+|borr\w+).{0,40}clon",
     "Si mueves o borras el clon, el comando avisa."),
    ("reinstalar desde el clon", r"no se encuentra el clon.{0,80}reinstal\w+|reinstal\w+ desde el clon",
     "Si no se encuentra el clon, el aviso pide reinstalar desde el clon."),
    ("origen estricto: mover el clon", r"MSG_SOURCE_STRICT|mover el clon|mueve el clon|moverlo",
     "Con un enlace o una unidad no fija, el mensaje manda mover el clon."),
    ("origen estricto: unidad no fija", r"unidad(es)? (de red|no fijas?)|no es (una )?fija", "Una unidad de red o no fija se rechaza."),
    ("OneDrive", r"OneDrive", "Una carpeta de OneDrive con marcadores en la nube puede contar como reanalisis, sin verificar."),
    ("forma canonica", r"forma can.nica", "El archivo queda en su forma canonica al grabar."),
    ("forma canonica: orden de claves o sangria", r"orden de claves|sangr.a", "Se pierde el orden de claves y la sangria."),
    ("sin -Force", r"sin .?-Force.? ni .?-BackupDir|-Force.{0,30}ni.{0,10}-BackupDir",
     "Sin -Force ni -BackupDir: ningun comando tiene camino."),
    ("sin -BackupDir", r"-BackupDir", "El comando apply no tiene -BackupDir."),
    ("solo Windows PowerShell 5.1", r"(s.lo|.nic\w+).{0,80}Windows PowerShell 5\.1", "Solo se usa Windows PowerShell 5.1."),
    ("PowerShell 7 sin verificar", r"pwsh|PowerShell 7", "PowerShell 7 queda sin verificar."),
    ("la huella no es una confirmacion", r"huella.{0,160}no es (una |la )?(confirmaci.n|garant.a|criptogr.fic\w+)",
     "La huella no es una confirmacion del usuario ni una garantia."),
    ("status corre dos ensayos", r"status.{0,3} corre dos ensayos", "El comando status corre dos ensayos del instalador."),
    ("--cwd y el proyecto actual", r"--cwd.{0,3} es la .nica fuente del proyecto actual",
     "La opcion --cwd es la unica fuente del proyecto actual."),
    ("nivel por proyecto: el repositorio decide el alcance", r"nivel por proyecto: el repositorio decide el alcance.{0,500}Alcance:",
     "Nivel por proyecto: el repositorio decide el alcance por defecto; la barrera es la linea Alcance: de la pregunta."),
    ("nivel por proyecto: level --inherit borra", r"nivel por proyecto: .{0,3}level --inherit.{0,3} borra.{0,500}lista cerrada",
     "Nivel por proyecto: level --inherit borra solo rutas de una lista cerrada."),
    ("nivel por proyecto: el borrado tiene una ventana de carrera", r"ventana \(TOCTOU\).{0,500}130 sin mensaje",
     "El borrado tiene una ventana (TOCTOU) y con Ctrl+C sale con 130 sin mensaje."),
    ("nivel por proyecto: rutas por identidad", r"samefile.{0,300}GetFileInformationByHandle",
     "Las rutas se comparan por identidad: samefile y GetFileInformationByHandle."),
    ("nivel por proyecto: proyectos que se rechazan", r"proyectos que se rechazan por precauci.n.{0,900}~<d.gito>",
     "Nivel por proyecto: proyectos que se rechazan por precaucion, como un componente ~<digito>."),
    ("nivel por proyecto: agentes ajenos, heuristica", r"agentes de .{0,3}<proyecto>/\.claude/agents/.{0,3} que no son de SyncLayer.{0,200}heur.stica",
     "Lista los agentes de <proyecto>/.claude/agents/ que no son de SyncLayer con una heuristica."),
    ("nivel por proyecto: hook en un alias rechaza el modo", r"webhook-dev",
     "Un alias global como webhook-dev da exit 1 de todo el modo proyecto."),
    ("nivel por proyecto: raiz no resoluble", r"ra.z no resoluble con configuraci.n.{0,300}cae(n)? a la global",
     "Una raiz no resoluble con configuracion: dryrun y apply caen a la global."),
    ("nivel por proyecto: integrar sin copiar a ciegas", r"skill vieja instalada y un .{0,3}sl_cli.{0,3} nuevo conviven",
     "Una skill vieja instalada y un sl_cli nuevo conviven hasta reinstalar."),
    ("ACL del clon", r"\bACL\b", "Una carpeta en la raiz de C hereda una ACL que deja escribir a otros usuarios, sin verificar."),
    ("clon dedicado", r"clon dedicado.{0,200}s.lo.{0,60}(pueda|puedas|puede) escribir",
     "Usa un clon dedicado bajo tu carpeta de usuario, que solo tu cuenta pueda escribir."),
    ("base de confianza", r"El clon es la base de confianza", "El clon es la base de confianza."),
    ("arbol de trabajo", r"ejecutan lo que haya en el .rbol de trabajo",
     "Los comandos ejecutan lo que haya en el arbol de trabajo del clon."),
    ("no cambies de rama en el clon", r"cambiar de rama.{0,40}(git pull|checkout)|no hagas checkout",
     "Cambiar de rama o hacer git pull cambia lo que ejecutan los comandos: no hagas checkout de ramas ajenas en el clon."),
    ("lanzador mas viejo que sl_cli", r"lanzador.{0,60}(m.s viej\w+|desactualiz\w+|desfas\w+).{0,30}sl_cli",
     "El lanzador instalado puede quedar mas viejo que sl_cli."),
    ("enlace en skills o synclayer", r"(skills|synclayer)\W.{0,200}(enlace|junction).{0,160}exit 1",
     "Si skills o synclayer es un enlace o una junction, el instalador sale con exit 1."),
    ("el enlace bloquea todo", r"no instala nada", "En ese caso no instala nada, agentes incluidos."),
    ("skill propia", r"skill\w* propia con el mismo nombre", "Una skill propia con el mismo nombre queda reservada."),
    ("skill propia: MODIFICADO", r"propia.{0,200}MODIFICADO|MODIFICADO.{0,200}propia",
     "Una skill propia con el mismo nombre se clasifica MODIFICADO."),
    ("skill propia: la copia inversa no aplica",
     r"skill\w* propia.{0,300}copia inversa.{0,80}(no (se )?aplica|no vale)|copia inversa.{0,80}(no (se )?aplica|no vale).{0,60}skill\w* propia",
     "Para una skill propia la copia inversa no aplica."),
    ("handoff: no protege un archivo versionado", r"no protege.{0,200}version\w+|version\w+.{0,200}no protege",
     "El comando handoff no protege un handoff.md versionado."),
    ("handoff: enlaces", r"handoff.{0,400}enlace|enlace.{0,400}handoff", "El comando handoff tampoco protege contra un enlace."),
    ("handoff: .gitignore", r"\.gitignore.{0,80}\.synclayer.{0,80}.nico freno", "El .gitignore de .synclayer es el unico freno."),
    ("handoff: resume en un clon ajeno", r"resume.{0,200}ajen\w+|ajen\w+.{0,200}resume",
     "No ejecutes resume sobre un archivo ajeno ni en un clon ajeno."),
    ("handoff: entrada no confiable", r"entrada no confiable|datos? no confiable|inyecci.n entre sesiones",
     "El archivo es una entrada no confiable para la otra sesion."),
    ("handoff: sin regla ask", r"handoff.{0,300}(sin|no (tiene|lleva|hay)).{0,80}(regla|permissions\.ask)",
     "El comando handoff no tiene regla ask: no hay orden de shell."),
    ("disable-model-invocation", r"disable-model-invocation", "Los comandos que escriben llevan disable-model-invocation, sin verificar."),
    ("disableSkillShellExecution", r"disableSkillShellExecution", "El ajuste disableSkillShellExecution es un freno, sin verificar."),
    ("V0 del propietario", r"V0.{0,30}V1.{0,30}V2.{0,30}V3.{0,40}propietario", "V0, V1, V2 y V3 del propietario siguen sin verificar."),
    ("V1 del propietario", r"V1.{0,40}propietario.{0,40}handoff", "V1 del propietario, con un handoff.md deliberadamente hostil, sin verificar."),
    ("propietario", r"propietario", "Son pasos del propietario."),
    ("modelo de amenazas", r"amenaza", "El modelo de amenazas lo define el repositorio."),
    ("permissions.ask", r"permissions\.ask.{0,40}heur.stica", "Las reglas permissions.ask: una heuristica, sin verificar."),
    ("regla Bash(*--confirm*)", re.escape("Bash(*--confirm*)"), "Regla: `Bash(*--confirm*)`."),
    ("regla PowerShell(*--confirm*)", re.escape("PowerShell(*--confirm*)"), "Regla: `PowerShell(*--confirm*)`."),
    ("regla Bash(*install.ps1*)", re.escape("Bash(*install.ps1*)"), "Regla: `Bash(*install.ps1*)`."),
    ("regla PowerShell(*install.ps1*)", re.escape("PowerShell(*install.ps1*)"), "Regla: `PowerShell(*install.ps1*)`."),
    ("regla Bash(*sl_cli.py*)", re.escape("Bash(*sl_cli.py*)"), "Regla: `Bash(*sl_cli.py*)`."),
    ("regla PowerShell(*sl_cli.py*)", re.escape("PowerShell(*sl_cli.py*)"), "Regla: `PowerShell(*sl_cli.py*)`."),
    ("precedencia deny, ask, allow", r"deny.{0,60}ask.{0,60}allow", "La precedencia deny, ask, allow esta sin verificar."),
    ("no volver a preguntar", r"no volver a preguntar|don't ask again|no preguntar (de nuevo|otra vez)",
     "No aceptes la opcion de no volver a preguntar: crea una regla allow, sin verificar."),
    ("bypassPermissions", r"bypassPermissions", "Con bypassPermissions una regla ask puede no preguntar, sin verificar."),
    ("--dangerously-skip-permissions", r"--dangerously-skip-permissions",
     "Con --dangerously-skip-permissions una regla ask puede no preguntar, sin verificar."),
    ("aprobar solo si la huella coincide", r"huella.{0,200}coincid\w+|coincid\w+.{0,200}huella",
     "Aprueba el aviso solo si la huella coincide con la linea Huella del plan."),
    ("subagentes y segundo plano", r"subagente.{0,160}(segundo plano|-p\b)|segundo plano.{0,100}subagente",
     "En subagentes y en segundo plano no hay donde mostrar el aviso, sin verificar."),
    ("SyncLayer no escribe settings.json", r"no (escribe|toca|modifica).{0,60}settings\.json|settings\.json.{0,80}no (lo )?(escribe|toca|modifica)",
     "SyncLayer no escribe settings.json."),
    ("$HOME y USERPROFILE", r"\$HOME.{0,40}(no es igual a|puede apuntar a otra carpeta que|es distint\w+ de).{0,30}USERPROFILE",
     "En algunos equipos $HOME no es igual a USERPROFILE."),
    ("sin candado entre procesos", r"(sin|no (hay|existe|tiene)) (un |ning.n )?candado", "Sin candado entre procesos."),
    ("dos instaladores", r"dos instaladores|dos (apply|procesos)", "Dos apply a la vez pueden correr dos instaladores."),
    ("ZWNJ y ZWJ", r"ZWNJ.{0,80}ZWJ|ZWJ.{0,80}ZWNJ", "Se rechazan ZWNJ y ZWJ, aunque sirvan en nombres persas."),
    ("exit 4 a medias", r"exit 4.{0,100}skills sin lanzador|skills sin lanzador.{0,100}exit 4",
     "Un fallo a medias (exit 4) puede dejar skills sin lanzador o sin puntero."),
    ("alias y carpeta llegan al modelo como texto", r"modelo.{0,200}(alfabeto|inerte)|(alfabeto|inerte).{0,200}modelo",
     "Un alias llega al modelo como texto de alfabeto inerte."),
    ("Ctrl+C", r"Ctrl\+C", "Ctrl+C real queda sin verificar."),
    ("pruebas de presencia de frases", r"Pruebas de presencia de frases\.(\*\*)? Las pruebas de las skills",
     "Pruebas de presencia de frases. Las pruebas de las skills son de presencia de frases."),
    ("plazo 180000", r"\b180000\b", "Status y dryrun fijan timeout 180000."),
    ("plazo 600000", r"\b600000\b", "Apply fija timeout 600000."),
    # --- piezas de la revision de T12 (el texto las trae despues) ---
    ("reglas ask opcionales para las formas que escriben", allof(r"opcional\w*", r"launcher\.py", r"regla\w*"),
     "Reglas opcionales para las formas que escriben por el lanzador, launcher.py."),
) + tuple(
    ("regla %s(*launcher.py* %s *)" % (shell, verb), r"%s\(\*launcher\.py\*\s*%s\s*\*\)" % (shell, verb),
     "Regla opcional: `%s(*launcher.py* %s *)`." % (shell, verb))
    for shell in ("Bash", "PowerShell") for verb in ("level", "alias", "plans")
) + (
    ("orden entre $ARGUMENTS y los bloques !", allof(r"\bsustituci.n\b", r"\$ARGUMENTS", r"bloques? \W{0,3}!", r"\borden\b"),
     "Sin verificar [V]: el orden entre la sustitucion de $ARGUMENTS y los bloques `!`."),
    ("sin codigo de salida propio para lanzado y cortado", allof(r"c.digo de salida propio", r"lanzad\w+", r"cortad\w+"),
     "No hay codigo de salida propio para el caso lanzado y cortado."),
    ("Ctrl+C pierde la salida parcial", allof(r"Ctrl\+C", r"pierd\w+", r"salida parcial"),
     "Con Ctrl+C se pierde la salida parcial."),
    ("avisos con rutas salen sin filtrar", allof(r"avis\w+", r"\brutas?\b", r"sin filtrar"),
     "Los avisos con rutas salen sin filtrar."),
    ("rutas fuera del destino, el clon y HOME", allof(r"fuera d\w+ (el |del )?destino", r"\bclon\b", r"\bHOME\b", r"sin filtrar"),
     "Las rutas fuera del destino, del clon y de HOME salen sin filtrar."),
    ("status no reenvia los avisos de entorno", allof(r"\bstatus\b", r"no reenv\w+", r"avisos? de entorno"),
     "El comando status no reenvia los avisos de entorno."),
    ("las skills son generadas", r"skills?.{0,80}generad\w+|generad\w+.{0,80}skills?",
     "Las skills son generadas."),
    ("skill generada: el cambio va en commands_src", allof(r"tools/commands_src/", r"build_commands\.py --check"),
     "El cambio va en tools/commands_src/ y se comprueba con build_commands.py --check."),
    ("skill editada a mano: la copia inversa no vale", allof(r"copia inversa", r"commands_src", r"(no vale|no aplica|no se aplica)"),
     "La copia inversa de una skill editada a mano no vale: el cambio va en commands_src."),
)

# Piezas que, ademas de estar, deben decirse con la marca de no verificado en la MISMA frase (etiqueta, regex).
MARKED_PIECES = (
    ("orden entre $ARGUMENTS y los bloques !", allof(r"\bsustituci.n\b", r"\$ARGUMENTS", r"bloques? \W{0,3}!", r"\borden\b")),
)
SESSION_CLAIM = re.compile(r"sesion\w*\W+(\w+\W+){0,2}abiert\w+|reinici\w+ las sesion\w*|reabr\w+ las sesion\w*", re.I)
MARK = re.compile(UNVERIFIED.pattern + r"|\[H\]|\[V\]|sin verificar|por verificar", re.I)

# "Limites del instalador": lo que T3, T9 y T11 dejaron con destino T12 y es del instalador.
INSTALLER_REQUIRED = (
    ("puntero", r"synclayer-source\.json", "El puntero synclayer-source.json no es un archivo gestionado."),
    ("puntero: nombre de usuario o ruta local", r"nombre de usuario|ruta local", "Lleva el nombre de usuario en la ruta local."),
    ("puntero: no versionarlo", r"punter\w+.{0,300}no lo versiones|no lo versiones.{0,200}dotfiles",
     "El puntero guarda la ruta local: no lo versiones en un repositorio de dotfiles."),
    ("puntero que el lanzador rechaza", r"punter\w+.{0,200}lanzador.{0,100}(rechaz\w+|m.s estricto)|lanzador.{0,200}(rechaz\w+|m.s estricto).{0,100}punter\w+",
     "El instalador puede escribir un puntero que el lanzador, mas estricto, rechaza."),
    ("base de confianza", r"base de confianza", "El clon entra en la base de confianza: cambiar de rama cambia los comandos."),
    ("ACL del clon", r"ACL de la carpeta del clon", "El instalador no comprueba la ACL de la carpeta del clon, sin verificar."),
    ("enlace en skills o synclayer", r"(skills|synclayer)\W.{0,200}(enlace|junction).{0,160}exit 1",
     "Si skills o synclayer es un enlace o junction, sale con exit 1."),
    ("el enlace bloquea todo", r"no instala nada", "No instala nada, agentes incluidos."),
    ("skill propia", r"skill\w* propia con el mismo nombre", "Una skill propia con el mismo nombre."),
    ("skill propia: MODIFICADO", r"propia.{0,200}MODIFICADO|MODIFICADO.{0,200}propia", "La skill propia sale MODIFICADO."),
    ("skill propia: la copia inversa no aplica",
     r"skill\w* propia.{0,300}copia inversa.{0,80}(no (se )?aplica|no vale)|copia inversa.{0,80}(no (se )?aplica|no vale).{0,60}skill\w* propia",
     "Para una skill propia la copia inversa no aplica."),
    ("desinstalar es borrar a mano", r"desinstal\w+.{0,200}(a mano|manual)|nunca borra.{0,200}(a mano|manual)",
     "Para desinstalar hay que borrar a mano los archivos: el instalador nunca borra."),
    ("exit 4 a medias", r"exit 4.{0,100}skills sin lanzador|skills sin lanzador.{0,100}exit 4",
     "Un fallo a medias (exit 4) puede dejar skills sin lanzador."),
    ("las skills llaman a $HOME aunque -Target sea otro", r"\$HOME\W.{0,60}aunque\W{0,3}-Target",
     "Las skills llaman a $HOME/.claude/synclayer/launcher.py aunque -Target sea otro."),
    ("ZWNJ y ZWJ", r"ZWNJ.{0,80}ZWJ|ZWJ.{0,80}ZWNJ", "Se rechazan ZWNJ y ZWJ."),
    ("la carrera abarca dos carpetas", allof(r"carrera", r"(dos|2) carpetas", r"comprobar|comprobaci.n"),
     "La carrera entre comprobar y crear abarca dos carpetas: skills y synclayer."),
)

STRUCTURE_NAMES = ("skills/", "synclayer/", "launcher.py", "sl_cli.py", "build_commands.py", "commands_src/",
                   "test_sl_cli.py", "test_sl_launcher.py", "test_commands.py", "test_phase8_docs.py",
                   "test_phase8_readme.py")
LEVELS_REQUIRED = (
    ("el catalogo sigue al nivel", r"cat.logo.{0,200}(sigue|siguen|refleja).{0,80}nivel|nivel.{0,200}cat.logo",
     "El catalogo de los dos textos sigue al nivel de SyncLayer."),
    ("a mano, con la UI o con /sl-level", r"a mano, con la UI( local)? o con .?/sl-level",
     "Edita synclayer-config.json a mano, con la UI local o con `/sl-level`."),
)
INSTALL_REQUIRED = (
    ("27 archivos gestionados", r"\b%d archivos" % mr.MANAGED_FILES, "Se instalan %d archivos." % mr.MANAGED_FILES),
    ("arbol de 29", r"\b%d archivos" % mr.INSTALLED_TREE, "El arbol instalado es de %d archivos." % mr.INSTALLED_TREE),
    ("puntero", r"synclayer-source\.json", "Escribe el puntero synclayer-source.json."),
    ("remite a los comandos", r"/sl-status|.Comandos.|\(#comandos\)", "Despues usa /sl-status."),
)
TESTS_SECTION_STALE = ("2540 pruebas",)


def marked_problems(pieces, text, prefix=""):
    """Toda frase que dice una pieza de `pieces` lleva la marca de no verificado (o [V] o [H]) en esa misma frase."""
    out = []
    for label, rx in pieces:
        for sent in sentences(text):
            if re.search(rx, sent, re.I) and not MARK.search(sent):
                out.append(prefix + "sin la marca de no verificado en la misma frase: " + label)
                break
    return out


def session_claim_problems(text, prefix=""):
    """'Reinicia las sesiones abiertas: no ven las skills nuevas' es una afirmacion sobre Claude Code que no se probo:
    la frase lleva la marca de no verificado ([H] o 'sin verificar'). Puede nombrar /reload-skills."""
    return [prefix + "la afirmacion sobre las sesiones abiertas va sin la marca de no verificado: " + x[:70]
            for x in sentences(text) if SESSION_CLAIM.search(x) and not MARK.search(x)]


def commands_problems(md):
    """Caso 46: la seccion "Comandos" del README."""
    problems = []
    n = len(re.findall(r"^## Comandos\s*$", md, re.M))
    sec = section(md, COMMANDS_TITLE) if n == 1 else None
    if n != 1:
        return ["falta la seccion unica '## %s' (hay %d)" % (COMMANDS_TITLE, n)]
    problems += missing(COMMANDS_REQUIRED, sec, "Comandos: ")
    problems += session_claim_problems(sec, "Comandos: ")
    problems += ["Comandos: " + p for p in table_problems(sec)]
    problems += hygiene_problems("Comandos", sec)
    if "(#comandos)" not in md:
        problems.append("el indice no enlaza '%s'" % COMMANDS_TITLE)
    return problems


def limits_problems(md):
    """Caso 46: la seccion "Limites de los comandos" del README."""
    n = len(re.findall(r"^## " + re.escape(LIMITS_TITLE) + r"\s*$", md, re.M))
    if n != 1:
        return ["falta la seccion unica '## %s' (hay %d)" % (LIMITS_TITLE, n)]
    sec = section(md, LIMITS_TITLE)
    problems = missing(LIMITS_REQUIRED, sec, "Limites de los comandos: ")
    if not UNVERIFIED.search(sec):
        problems.append("Limites de los comandos: falta la marca 'no verificado'")
    problems += marked_problems(MARKED_PIECES, sec, "Limites de los comandos: ")
    problems += session_claim_problems(sec, "Limites de los comandos: ")
    problems += hygiene_problems("Limites de los comandos", sec)
    if "(#%s)" % LIMITS_ANCHOR not in md:
        problems.append("el indice no enlaza '%s'" % LIMITS_TITLE)
    return problems


def installer_limits_problems(md):
    """Caso 47: "Limites del instalador" suma lo que T3, T9 y T11 dejaron para T12."""
    sec = section(md, INSTALLER_LIMITS_TITLE)
    if sec is None:
        return ["falta la seccion '%s'" % INSTALLER_LIMITS_TITLE]
    return missing(INSTALLER_REQUIRED, sec, "Limites del instalador: ")


def structure_problems(md):
    tree = section(md, "Estructura") or ""
    return ["Estructura: falta " + n for n in STRUCTURE_NAMES if not re.search(r"(?<![\w.-])" + re.escape(n), tree)]


def install_problems(md):
    return missing(INSTALL_REQUIRED, section(md, INSTALL_TITLE) or "", "Instalacion: ")


def levels_problems(md):
    return missing(LEVELS_REQUIRED, section(md, "Niveles") or "", "Niveles: ")


def tests_section_problems(md):
    sec = section(md, "Pruebas") or ""
    problems = []
    if "Fase 8" not in sec:
        problems.append("Pruebas: no nombra la Fase 8")
    for stale in TESTS_SECTION_STALE:
        if stale in sec:
            problems.append("Pruebas: conserva el recuento viejo '%s'" % stale)
    if not re.search(r"\d[\d.,]* pruebas|se mide en el cierre|\bC1\b", sec):
        problems.append("Pruebas: ni un recuento medido de la Fase 8 ni la nota de que se mide en el cierre")
    return problems


def readme_problems(md):
    return (commands_problems(md) + limits_problems(md) + installer_limits_problems(md) + structure_problems(md)
            + install_problems(md) + levels_problems(md) + tests_section_problems(md))


# --- CLAUDE.md --------------------------------------------------------------------------------------------------------
CLAUDE_T12_REQUIRED = (
    ("T12 marcada hecha", r"\bhecha\b"),
    ("tests/managed_ref.py", r"tests/managed_ref\.py"),
    ("marcadores del catalogo", r"catalogo:inicio|marcadores del cat.logo"),
    ("# Origen:", r"# Origen:"),
    ("sincronia de las skills", r"build_commands\.py --check|sincron.a de las skills"),
    ("lista cerrada de vocabulario", r"lista cerrada de (vocabulario|frases)|VOCAB_PHRASES"),
    ("PARAMETRIZED", r"PARAMETRIZED"),
    ("MSG_PROJECT_PHASE9", r"MSG_PROJECT_PHASE9"),
    ("gramatica reservada", r"gram.tica reservada"),
    ("-I y sys.path", r"-I.{0,200}sys\.path|sys\.path.{0,200}-I\b"),
    ("el lanzador decide el destino", r"lanzador decide el destino|decide el destino"),
    ("build_apply_argv fuera de ui_jobs", r"build_apply_argv.{0,200}ui_jobs|ui_jobs.{0,200}build_apply_argv"),
    ("orden catalogo, alias, planes, nivel", r"cat.logo,? (luego |despu.s )?alias,? (luego |despu.s )?planes,? (y |luego |despu.s )?nivel"),
    ("--cwd es la fuente del proyecto actual", r"--cwd.{0,200}(fuente del proyecto actual)"),
    ("permissions.ask", r"permissions\.ask"),
    ("heuristica, no un control", r"heur.stic"),
    ("sin verificar", r"sin verificar|no verificad|no est. verificad"),
    ("handoff", r"\.synclayer/handoff\.md"),
    ("test_phase8_readme", r"test_phase8_readme"),
    ("test_phase8_docs", r"test_phase8_docs"),
)
CLAUDE_STALE = ("hechas T1 a T11", "T1 a T11 hechas", "12 de 14", "A" + chr(0xFA) + "n no se instala (lo hace T11)",
                "doce archivos gestionados", "12 archivos gestionados")


def claude_t12_block(md):
    """Desde la sub-vineta `  - Fase 8, T12` hasta la siguiente sub-vineta, vineta de primer nivel o seccion; None si falta."""
    m = re.search(r"^  - Fase 8, T12.*?(?=^  - |^- |^## |\Z)", md, re.S | re.M)
    return m.group(0) if m else None


def claude_problems(md):
    problems = []
    arch = section(md, "Arquitectura")
    if arch is None:
        problems.append("CLAUDE.md: falta la seccion Arquitectura")
    else:
        if not re.search(r"cinco piezas", arch, re.I):
            problems.append("CLAUDE.md Arquitectura: no dice 'cinco piezas'")
        for piece in (r"launcher\.py", r"skills/", r"build_commands\.py", r"sl_cli\.py"):
            if not re.search(piece, arch):
                problems.append("CLAUDE.md Arquitectura: falta " + piece)
    if re.search(r"cuatro piezas", md, re.I):
        problems.append("CLAUDE.md: conserva 'cuatro piezas'")
    cmds = section(md, "Comandos") or ""
    line = re.search(r"^Subcomandos:.*$", cmds, re.M)
    if line is None:
        problems.append("CLAUDE.md Comandos: falta la linea 'Subcomandos: ... Exit ...'")
    else:
        tail = line.group(0).split("Exit", 1)[-1] if "Exit" in line.group(0) else ""
        got = frozenset(int(x) for x in re.findall(r"\d+", tail))
        if got != SL_CLI_CODES:
            problems.append("CLAUDE.md Comandos: los codigos de salida de sl_cli %s no son %s" % (sorted(got), sorted(SL_CLI_CODES)))
        for c in SUBCOMMANDS:
            if "`%s`" % c not in line.group(0):
                problems.append("CLAUDE.md Comandos: la linea de subcomandos no nombra " + c)
    if "2540 pruebas" in cmds:
        problems.append("CLAUDE.md Comandos: conserva el recuento viejo '2540 pruebas'")
    for stale in CLAUDE_STALE:
        if stale in md:
            problems.append("CLAUDE.md: conserva '%s'" % stale)
    if not re.search(r"hechas T1 a T12", md):
        problems.append("CLAUDE.md: falta 'hechas T1 a T12'")
    if "13 de 14" not in md:
        problems.append("CLAUDE.md: falta '13 de 14'")
    block = claude_t12_block(md)
    if block is None:
        problems.append("CLAUDE.md: falta el bloque de T12")
    else:
        f = flat(block)
        problems += ["CLAUDE.md T12: falta: " + label for label, rx in CLAUDE_T12_REQUIRED if not re.search(rx, f, re.I)]
        problems += hygiene_problems("CLAUDE.md T12", block, phase9=False)
    return problems


# --- HISTORY.md -------------------------------------------------------------------------------------------------------
HISTORY_REQUIRED = (
    ("seccion Comandos", r"Comandos"),
    ("seccion Limites de los comandos", r"L.mites de los comandos"),
    ("la guia", r"docs/agentes\.md|gu.a"),
    ("manifiesto regenerado", r"manifiesto"),
    ("13 de 14", r"13 de 14"),
)


def unreleased(md):
    """El cuerpo de la seccion valida de HISTORY.md (Sin publicar o versionada) con la entrada de T12; None si falta."""
    return history_ref.section_with(md, r"^### [^\n]*Fase 8, T12[^\n]*\n")


def history_entry(md):
    body = unreleased(md)
    if body is None:
        return None
    m = re.search(r"^### [^\n]*Fase 8, T12[^\n]*\n(.*?)(?=^### |\Z)", body, re.S | re.M)
    return m.group(0) if m else None


def history_problems(md):
    entry = history_entry(md)
    if entry is None:
        return ["falta la entrada 'Fase 8, T12' en [Sin publicar] o en una seccion versionada"]
    problems = ["HISTORY: falta: " + l for l, rx in HISTORY_REQUIRED if not re.search(rx, flat(entry), re.I)]
    problems += hygiene_problems("HISTORY", entry)
    return problems


# --- docs/agentes.md (archivo gestionado y transformado) ---------------------------------------------------------------
GUIDE_T12_REQUIRED = (
    ("handoff", r"handoff", "El comando /sl-handoff guarda y retoma una sesion."),
    ("handoff: save y resume", r"`?save`?.{0,100}`?resume`?|`?resume`?.{0,100}`?save`?", "Los usos son save y resume."),
    ("handoff: el archivo", r"\.synclayer/handoff\.md", "Escribe .synclayer/handoff.md."),
    ("handoff: sin lanzador", r"handoff.{0,300}(sin|no (usa|necesita|pasa por)).{0,60}(lanzador|clon)",
     "El comando handoff no usa el lanzador ni el clon."),
    ("prefijo /synclayer-<comando>", r"(?<![\w.])/synclayer-(<\w+>|status|level|alias|plans|dryrun|apply|handoff)", "Cada comando tambien existe como /synclayer-<comando>."),
    ("handoff: se ignora en git", r"se ignora en git", "El archivo handoff.md se ignora en git."),
    ("handoff: salvo que ya este versionado", r"salvo que ya est. versionad\w+",
     "Lo frena el .gitignore, salvo que ya este versionado."),
)


def guide_t12_problems(md):
    sec = section(md, p8.GUIDE_TITLE)
    if sec is None:
        return ["guia: falta el apartado '%s'" % p8.GUIDE_TITLE]
    problems = missing(GUIDE_T12_REQUIRED, sec, "guia Comandos: ")
    if not p8.command_in(sec, "/sl-handoff"):
        problems.append("guia Comandos: falta: /sl-handoff")
    if re.search(r"\bseis comandos\b", md, re.I):
        problems.append("guia: sigue diciendo 'Seis comandos'")
    problems += ["guia Comandos: 'no se versiona' sin la salvedad: " + x[:70] for x in sentences(sec)
                 if re.search(r"no se versiona", x, re.I) and not re.search(r"salvo que ya est. versionad", x, re.I)]
    problems += hygiene_problems("guia Comandos", sec)
    return problems


# --- backlog ----------------------------------------------------------------------------------------------------------
BACKLOG_HEADING = r"^## [^\n]*(cierre|T12)[^\n]*Fase 8[^\n]*$|^## [^\n]*Fase 8[^\n]*(cierre|T12)[^\n]*$"
BACKLOG_REQUIRED = (
    ("variante A", r"variante A"),
    ("skills en el reporte de uso", r"skills?.{0,80}reporte de uso|reporte de uso.{0,80}skills?"),
    ("archivos anteriores", r"archivos? (con nombre )?anterior\w*|nombres? anterior\w*"),
    ("plans_dir por proyecto", r"plans_dir.{0,80}proyecto|proyecto.{0,80}plans_dir"),
    ("resultado de T1", r"\bT1\b"),
    ("plan de la Fase 9", r"2026-12-01-fase9-nivel-por-proyecto"),
)


def backlog_problems(md):
    m = re.search(BACKLOG_HEADING, md, re.M)
    if m is None:
        return ["backlog: falta la seccion de la Fase 8 (cierre o T12)"]
    rest = md[m.end():]
    nxt = re.search(r"^## ", rest, re.M)
    sec = rest[:nxt.start()] if nxt else rest
    return missing(tuple((l, rx, "") for l, rx in BACKLOG_REQUIRED), sec, "backlog: ")


# --- textos sinteticos para el control de mutacion --------------------------------------------------------------------
def good_tables():
    cmd = "| Comando | Prefijos | Que hace |\n|---|---|---|\n" + "".join(
        "| `%s` | `%s` y `%s` | x |\n" % (c, PREFIXES[0] + c, PREFIXES[1] + c) for c in ALL_COMMANDS)
    sub = "| Subcomando | Argumentos |\n|---|---|\n" + "".join("| `%s` | x |\n" % c for c in SUBCOMMANDS)
    sl = ("Codigos de salida de `sl_cli`:\n\n| C" + O_ACUTE + "digo | Significado |\n|---|---|\n"
          + "".join("| %d | x |\n" % c for c in sorted(SL_CLI_CODES) if c != 3) + "| 3 | El instalador salio distinto de 0 |\n")
    lz = ("Codigos de salida del lanzador:\n\n| C" + O_ACUTE + "digo | Significado |\n|---|---|\n"
          + "".join("| %d | x |\n" % c for c in sorted(LAUNCHER_CODES)))
    return "\n".join((cmd, sub, sl, lz))


def good_commands_section():
    return good_tables() + "\n" + "\n".join(s for _, _, s in COMMANDS_REQUIRED) + "\n"


def good_readme():
    tree = "\n".join(STRUCTURE_NAMES)
    return ("# R\n\n## Indice\n\n- [Comandos](#comandos)\n- [" + LIMITS_TITLE + "](#" + LIMITS_ANCHOR + ")\n\n"
            "## Estructura\n\n" + tree + "\n\n"
            "## " + INSTALL_TITLE + "\n\n" + "\n".join(s for _, _, s in INSTALL_REQUIRED) + "\n\n"
            "## Niveles\n\n" + "\n".join(s for _, _, s in LEVELS_REQUIRED) + "\n\n"
            "## " + INSTALLER_LIMITS_TITLE + "\n\n" + "\n".join(s for _, _, s in INSTALLER_REQUIRED) + "\n\n"
            "## Comandos\n\n" + good_commands_section() + "\n"
            "## " + LIMITS_TITLE + "\n\n" + "\n".join(s for _, _, s in LIMITS_REQUIRED) + "\n\n"
            "## Pruebas\n\nFase 7, historico. Fase 8: el recuento se mide en el cierre.\n\n## Mantenimiento\n\nx\n")


def good_claude():
    return NL.join((
        "## Comandos", "",
        "Subcomandos: " + ", ".join("`%s`" % c for c in SUBCOMMANDS) + ". Exit " + ", ".join(str(c) for c in sorted(SL_CLI_CODES)) + ".",
        "", "## Arquitectura", "", "Cinco piezas: synclayer/launcher.py, skills/, tools/build_commands.py y tools/sl_cli.py.", "",
        "## Comportamientos no obvios", "",
        "- UI local (Fase 7). Fase 8 hechas T1 a T12 (13 de 14).",
        "  - Fase 8, T12 (documentacion, HECHA): " + " ".join(s for s in (
            "tests/managed_ref.py, marcadores del catalogo (catalogo:inicio), # Origen:, build_commands.py --check,",
            "lista cerrada de vocabulario, PARAMETRIZED, MSG_PROJECT_PHASE9, gramatica reservada, -I y sys.path,",
            "el lanzador decide el destino, build_apply_argv vive fuera de ui_jobs, catalogo, alias, planes y nivel,",
            "--cwd es la fuente del proyecto actual, reglas permissions.ask (heuristica, sin verificar), .synclayer/handoff.md,",
            "test_phase8_readme y test_phase8_docs.")),
        "  - Otra sub-vineta.", "- Otro", "", "## Cierre de un cambio", "", "x", ""))


def good_history():
    return ("## [Sin publicar]\n\n### A" + chr(0xF1) + "adido (Fase 8, T12)\n\nDocumentaci" + O_ACUTE
            + "n: secciones Comandos y L" + I_ACUTE + "mites de los comandos, la gu" + I_ACUTE + "a docs/agentes.md y el manifiesto; "
            "13 de 14 unidades.\n\n### Otro\n\nx\n\n## 2026-11-19\n")


def good_guide():
    return ("# G\n\n## " + p8.GUIDE_TITLE + "\n\n" + "\n".join(s for _, _, s in GUIDE_T12_REQUIRED) + "\n"
            + "".join("- `%s`\n" % (PREFIXES[0] + c) for c in ALL_COMMANDS) + "\n## Otra\n\ntexto\n")


def good_backlog():
    return ("# B\n\n## Pendientes del cierre de la Fase 8 (2026-12-03)\n\n"
            "Resultado de T1. La variante A. Las skills en el reporte de uso. Archivos con nombre anterior. "
            "El plans_dir por proyecto. Plan: docs/plans/2026-12-01-fase9-nivel-por-proyecto.md\n\n## Otra\n\nx\n")


def replace_section(md, title, new_body):
    body = section(md, title)
    assert body is not None, title
    return md.replace(body, NL + new_body.strip(NL) + NL + NL, 1)


# --- pruebas ----------------------------------------------------------------------------------------------------------
class CodeTruth(unittest.TestCase):
    """La verdad de las tablas: lo que expone el codigo (sin copiar a ciegas)."""

    def test_the_subcommands_are_the_same_in_the_cli_and_the_launcher_and_are_eleven(self):
        self.assertEqual(sorted(sl_cli.COMMANDS), sorted(launcher.SUBCOMMANDS))
        self.assertEqual(set(sl_cli.COMMANDS) - set(PLANNER_PENDING), set(SUBCOMMANDS))
        self.assertEqual(len(SUBCOMMANDS), 12)
        self.assertIn("board", SUBCOMMANDS)
        self.assertIn("release", SUBCOMMANDS)
        self.assertIn("clear", SUBCOMMANDS)
        # los comandos con skill son los subcomandos mas `handoff` (Fase 10: `clear` ya tiene skill)
        self.assertEqual(set(ALL_COMMANDS), set(SUBCOMMANDS) | {"handoff"})
        self.assertEqual(bc.PREFIXES, ("sl", "synclayer"))

    def test_the_exit_codes_in_the_code_are_the_documented_constants(self):
        # Si el codigo cambia, falla aqui: revisa las dos tablas del README, CLAUDE.md y estas constantes.
        self.assertEqual(sl_cli_codes_in_code(), SL_CLI_CODES)
        self.assertEqual(launcher_codes_in_code(), LAUNCHER_CODES)

    def test_the_analysis_covers_every_function_not_a_closed_list(self):
        # los codigos de las funciones auxiliares (_commit, _apply_confirm, _show_result, ...) cuentan: la lista ya no es cerrada
        every = returned_ints(SL_CLI_PATH)
        self.assertEqual(every, set(SL_CLI_CODES))
        only_main = returned_ints(SL_CLI_PATH, ("main",))
        self.assertLess(only_main, every)
        self.assertEqual(returned_ints(SL_CLI_PATH, ("_commit",)), {0, 1, 2})
        # lo que no es un codigo no entra: el corte [:12] de la huella y las llamadas con enteros
        tmp = self.tmp_file(NL.join(("def _fp():", "    return 'x'[:12]", "", "def _g():", "    return int('7')", "",
                                     "def _h(b):", "    return 9 if b else 8", "")))
        self.assertEqual(returned_ints(tmp), {8, 9})
        self.assertEqual(returned_ints(tmp, ("_fp", "_g")), set())

    def tmp_file(self, text, name="mutant.py"):
        folder = tempfile.mkdtemp(prefix="sl-codetruth-")
        self.addCleanup(shutil.rmtree, folder, True)
        path = os.path.join(folder, name)
        with open(path, "wb") as f:
            f.write(text.encode("ascii"))
        return path

    def mutant(self, src_path, func, old, new):
        """Copia temporal de `src_path` con `old` cambiado por `new` en la primera aparicion dentro de `func` (por lineas
        de ast: nunca toca el original)."""
        text = read_text(src_path)
        lines = text.split(NL)
        node = next(n for n in ast.walk(ast.parse(text)) if isinstance(n, ast.FunctionDef) and n.name == func)
        for i in range(node.lineno - 1, node.end_lineno):
            if old in lines[i]:
                lines[i] = lines[i].replace(old, new, 1)
                break
        else:
            self.fail("el mutante no encontro %r en %s" % (old, func))
        return self.tmp_file(NL.join(lines), os.path.basename(src_path))

    def test_sl_cli_mutants_are_detected_in_every_function(self):
        base = sl_cli_codes_in_code(SL_CLI_PATH)
        self.assertEqual(base, SL_CLI_CODES)
        for label, func, old, new in (
                ("_apply_confirm devuelve 4", "_apply_confirm", "return 1", "return 4"),
                ("_apply_plan devuelve 4", "_apply_plan", "return 1", "return 4"),
                ("_commit devuelve 6", "_commit", "return 2", "return 6"),
                ("_show_result con 7", "_show_result", "else 0", "else 7"),
                ("_refuse_invalid devuelve 5", "_refuse_invalid", "return 1", "return 5"),
                ("_set_alias devuelve 8", "_set_alias", "return 0", "return 8"),
                ("cmd_status devuelve 5", "cmd_status", "return 0", "return 5"),
                ("cmd_dryrun devuelve 9", "cmd_dryrun", "return 1", "return 9"),
                ("_report 3 pasa a 4", "_report", "else 3", "else 4"),
                ("main 130 pasa a 131", "main", "return 130", "return 131"),
                ("main con otro exit del SystemExit", "main", "else 2", "else 6")):
            with self.subTest(mutation=label):
                path = self.mutant(SL_CLI_PATH, func, old, new)
                self.assertNotEqual(sl_cli_codes_in_code(path), base)
                self.assertNotEqual(sl_cli_codes_in_code(path), SL_CLI_CODES)

    def test_sl_cli_module_level_exit_is_detected(self):
        # los sys.exit y SystemExit de nivel de modulo (la guarda de importacion) tambien cuentan
        text = read_text(SL_CLI_PATH)
        self.assertIn("sys.exit(130)", text)
        path = self.tmp_file(text.replace("sys.exit(130)", "sys.exit(77)", 1), "sl_cli.py")
        self.assertNotEqual(sl_cli_codes_in_code(path), SL_CLI_CODES)
        path = self.tmp_file(text.replace("raise SystemExit(2)", "raise SystemExit(66)", 1), "sl_cli.py")
        self.assertIn(66, sl_cli_codes_in_code(path))

    def test_launcher_mutants_are_detected(self):
        base = launcher_codes_in_code(LAUNCHER_PATH)
        self.assertEqual(base, LAUNCHER_CODES)
        for label, func, old, new in (
                ("main con un codigo nuevo", "main", "return 130", "return 131"),
                ("main devuelve 7 en un error inesperado", "main", "return 1", "return 7"),
                ("run con otro codigo de respaldo", "run", "else 1", "else 9"),
                ("run sin el 0", "run", "0 <= code", "1 <= code"),
                ("run con otro tope", "run", "<= 255", "<= 254")):
            with self.subTest(mutation=label):
                path = self.mutant(LAUNCHER_PATH, func, old, new)
                self.assertNotEqual(launcher_codes_in_code(path), base)
        text = read_text(LAUNCHER_PATH)
        self.assertIn('EXIT_CODES = {"usage": 2}', text)
        path = self.tmp_file(text.replace('{"usage": 2}', '{"usage": 5}', 1), "launcher.py")
        self.assertNotEqual(launcher_codes_in_code(path), base)
        path = self.tmp_file(text.replace('{"usage": 2}', '{"usage": 2, "cwd": 6}', 1), "launcher.py")
        self.assertNotEqual(launcher_codes_in_code(path), base)

    def test_the_mutant_helper_does_not_touch_the_original(self):
        before = read_text(SL_CLI_PATH), read_text(LAUNCHER_PATH)
        self.mutant(SL_CLI_PATH, "_commit", "return 2", "return 6")
        self.assertEqual((read_text(SL_CLI_PATH), read_text(LAUNCHER_PATH)), before)


class Case46Commands(unittest.TestCase):
    def setUp(self):
        self.md = read_text(README)

    def test_case46_commands_section(self):
        self.assertEqual(commands_problems(self.md), [])

    def test_case46_limits_section(self):
        self.assertEqual(limits_problems(self.md), [])

    def test_case46_good_synthetic_readme_passes_every_check(self):
        self.assertEqual(readme_problems(good_readme()), [])

    def test_case46_each_commands_piece_is_required(self):
        good = good_readme()
        body = section(good, COMMANDS_TITLE)
        for label, rx, _ in COMMANDS_REQUIRED:
            with self.subTest(piece=label):
                mutated = replace_section(good, COMMANDS_TITLE, drop(body, rx))
                self.assertNotEqual(mutated, good)
                self.assertIn("Comandos: falta: " + label, commands_problems(mutated))

    def test_case46_each_limits_piece_is_required(self):
        good = good_readme()
        body = section(good, LIMITS_TITLE)
        for label, rx, _ in LIMITS_REQUIRED:
            with self.subTest(piece=label):
                mutated = replace_section(good, LIMITS_TITLE, drop(flat(body), rx))
                self.assertNotEqual(mutated, good)
                self.assertIn("Limites de los comandos: falta: " + label, limits_problems(mutated))

    def test_case46_missing_titles_and_anchors_are_reported(self):
        good = good_readme()
        for title in (COMMANDS_TITLE, LIMITS_TITLE):
            with self.subTest(title=title):
                mutated = re.sub(r"^## " + re.escape(title) + r"$", "## Otro " + title, good, flags=re.M)
                self.assertTrue(any("falta la seccion" in p for p in readme_problems(mutated)))
                dup = good + "\n## " + title + "\n\nx\n"
                self.assertTrue(any("falta la seccion" in p for p in readme_problems(dup)))
        self.assertIn("el indice no enlaza '%s'" % COMMANDS_TITLE, commands_problems(good.replace("(#comandos)", "(#x)")))
        self.assertIn("el indice no enlaza '%s'" % LIMITS_TITLE,
                      limits_problems(good.replace("(#%s)" % LIMITS_ANCHOR, "(#x)")))

    def test_case46_limits_need_the_unverified_mark(self):
        good = good_readme()
        body = section(good, LIMITS_TITLE)
        no_mark = replace_section(good, LIMITS_TITLE, UNVERIFIED.sub("probado", body))
        self.assertIn("Limites de los comandos: falta la marca 'no verificado'", limits_problems(no_mark))

    def test_case46_tables_are_the_ones_in_the_code(self):
        good = good_readme()
        sec = section(good, COMMANDS_TITLE)
        self.assertEqual(table_problems(sec), [])
        mutants = {
            "falta un comando en la tabla": sec.replace("`/sl-" + ALL_COMMANDS[0] + "`", "`x`"),
            "falta el prefijo largo": sec.replace(PREFIXES[1] + ALL_COMMANDS[-1], "otra cosa"),
            "falta handoff": sec.replace("handoff", "otro"),
            "sobra un subcomando": sec.replace("| `status` | x |", "| `status` | x |\n| `extra` | x |"),
            "falta un subcomando": sec.replace("| `apply` | x |\n", ""),
            "codigo 130 fuera": sec.replace("| 130 | x |\n", "", 1),
            "codigo 3 fuera": sec.replace("| 3 | El instalador salio distinto de 0 |\n", ""),
            "codigo sobrante": sec.replace("| 3 | El instalador", "| 4 | El instalador"),
            "tabla del lanzador sin su linea": sec.replace("Codigos de salida del lanzador:", "Otra cosa:"),
            "fila 3 sin el instalador": sec.replace("El instalador salio distinto de 0", "x"),
            "tabla de codigos repetida": sec + "\nCodigos de salida de `sl_cli`:\n\n| C" + O_ACUTE + "digo | x |\n|---|---|\n| 0 | x |\n",
            "una fila con dos codigos": sec.replace("| 2 | x |", "| 2 y 4 | x |", 1),
        }
        for label, mutated in mutants.items():
            with self.subTest(mutation=label):
                self.assertNotEqual(mutated, sec)
                self.assertNotEqual(table_problems(mutated), [])

    def test_case46_launcher_codes_table_is_not_the_sl_cli_one(self):
        sec = section(good_readme(), COMMANDS_TITLE)
        swapped = sec.replace("| 2 | x |\n| 130 | x |\n", "| 130 | x |\n", 1)
        self.assertNotEqual(swapped, sec)
        self.assertNotEqual(table_problems(swapped), [])

    def test_case46_h_and_v_are_never_said_as_proven(self):
        good = "La regla permissions.ask esta sin verificar. Claude Code carga las skills: no esta verificado."
        self.assertEqual(hv_problems(good), [])
        for label, bad in (("regla probada", "La regla permissions.ask esta probada."),
                           ("skills verificadas", "Claude Code carga las skills y esta verificado."),
                           ("V1 funciona", "Con V1 todo funciona."),
                           ("invocacion", "disable-model-invocation funciona en Claude Code."),
                           ("no volver a preguntar", "La opcion de no volver a preguntar funciona como se espera.")):
            with self.subTest(mutation=label):
                self.assertNotEqual(hv_problems(bad), [])
        self.assertEqual(hv_problems("No lo documentes como probado: disable-model-invocation."), [])
        # y la verificacion se ejecuta sobre las secciones nuevas del README
        good_md = good_readme()
        sec = section(good_md, LIMITS_TITLE)
        bad_md = replace_section(good_md, LIMITS_TITLE, sec + "\nLa regla permissions.ask esta probada.\n")
        self.assertTrue(any("dicho como probado" in p for p in limits_problems(bad_md)))

    def test_case46_project_level_has_no_phase8_wording(self):
        # Fase 9: el nivel por proyecto ya existe; la redaccion de la Fase 8 (no disponible, level exige --global, --cwd
        # reservado) no puede volver.
        self.assertEqual(phase9_problems("El nivel por proyecto se elige con level N sin --global. Para escribir la global hace falta --global."), [])
        self.assertEqual(phase9_problems("--cwd es la unica fuente del proyecto actual."), [])
        for label, bad in (("no disponible", "El nivel por proyecto: Fase 9, no disponible."),
                           ("solo Fase 9", "El nivel por proyecto llega en la Fase 9."),
                           ("level exige", "El comando level exige --global para escribir."),
                           ("todavia no", "Volver a heredar todavia no esta disponible."),
                           ("--cwd reservado", "La opcion --cwd se acepta y no se usa: esta reservada."),
                           ("--cwd reservado al reves", "Esta reservada la opcion --cwd.")):
            with self.subTest(mutation=label):
                self.assertNotEqual(phase9_problems(bad), [])
        good = good_readme()
        for title, check in ((COMMANDS_TITLE, commands_problems), (LIMITS_TITLE, limits_problems)):
            sec = section(good, title)
            bad_md = replace_section(good, title, sec + "\nEl nivel por proyecto: Fase 9, no disponible.\n")
            with self.subTest(section=title):
                self.assertTrue(any("redaccion vieja del nivel por proyecto" in p for p in check(bad_md)))
        # cada pieza nueva de la Fase 9 existe en las tablas (si se quita su bloque del README real, muere: Revision12)
        labels = {label for label, _, _ in COMMANDS_REQUIRED} | {label for label, _, _ in LIMITS_REQUIRED}
        for label in ("level N sin --global fija el proyecto", "level --inherit en dos pasos y borra", "linea Alcance:",
                      "dryrun y apply: alcance por defecto", "huella con dominio propio",
                      "nivel por proyecto: level --inherit borra", "nivel por proyecto: el repositorio decide el alcance"):
            self.assertIn(label, labels)

    def test_case46_new_sections_have_no_promises_percentages_or_personal_paths(self):
        good = good_readme()
        for title, check in ((COMMANDS_TITLE, commands_problems), (LIMITS_TITLE, limits_problems)):
            sec = section(good, title)
            for label, extra, expected in (("promesa", "Ahorra tokens.", "promesas"), ("porcentaje", "Mejora un 20 %.", "promesas"),
                                           ("ruta personal", "C:\\Users\\x\\y", "personal"),
                                           ("claude code real sin marca", "En Claude Code real todo sirve.", "Claude Code real")):
                with self.subTest(section=title, mutation=label):
                    self.assertTrue(any(expected in p for p in check(replace_section(good, title, sec + "\n" + extra + "\n"))))


class Case44Vocabulary(unittest.TestCase):
    """Caso 44 completo: "esfuerzo" y `effort` solo dentro de la lista cerrada, tambien en el texto nuevo del README,
    de CLAUDE.md y de HISTORY.md. Una sola fuente de frases: `VOCAB_PHRASES` de test_phase8_docs."""

    def test_the_phrases_come_from_one_source(self):
        with open(os.path.abspath(__file__), "rb") as f:
            src = f.read().decode("ascii")
        self.assertNotIn("effort" + "Level", src)
        self.assertNotIn("VOCAB_PHRASES" + " = ", src)
        self.assertEqual(p8.VOCAB_PHRASES[:2], (p8.TERM_EFFORT, p8.TERM_SESSION))

    def test_new_readme_sections_vocabulary(self):
        md = read_text(README)
        for title in (COMMANDS_TITLE, LIMITS_TITLE):
            with self.subTest(section=title):
                self.assertEqual(p8.vocab_problems(section(md, title) or "", EXTRA_VOCAB), [])

    def test_new_claude_block_vocabulary(self):
        block = claude_t12_block(read_text(CLAUDE_MD))
        self.assertIsNotNone(block)
        self.assertEqual(p8.vocab_problems(block), [])

    def test_new_history_entry_vocabulary(self):
        entry = history_entry(read_text(HISTORY))
        self.assertIsNotNone(entry)
        self.assertEqual(p8.vocab_problems(entry), [])

    def test_the_guide_commands_section_vocabulary(self):
        self.assertEqual(p8.vocab_problems(section(read_text(p8.GUIDE), p8.GUIDE_TITLE) or ""), [])

    def test_the_verifier_runs_on_every_mutated_text(self):
        bad_words = ("El nivel de esfuerzo de cada agente.", "Un esfuerzo alto.", "EFFORT alto.", "El `effort:` suelto.")
        good, claude, hist, guide = good_readme(), good_claude(), good_history(), good_guide()
        for word in bad_words:
            with self.subTest(word=word):
                for title, check in ((COMMANDS_TITLE, commands_problems), (LIMITS_TITLE, limits_problems)):
                    mutated = replace_section(good, title, section(good, title) + "\n" + word + "\n")
                    self.assertTrue(any("vocabulario" in p for p in check(mutated)))
                self.assertTrue(any("vocabulario" in p for p in claude_problems(claude.replace("test_phase8_docs.", "test_phase8_docs. " + word))))
                self.assertTrue(any("vocabulario" in p for p in history_problems(hist.replace("13 de 14", word + " 13 de 14"))))
                self.assertTrue(any("vocabulario" in p for p in guide_t12_problems(guide.replace("## Otra", word + "\n\n## Otra"))))

    def test_the_closed_phrases_are_accepted(self):
        good = good_readme()
        for title, check in ((COMMANDS_TITLE, commands_problems), (LIMITS_TITLE, limits_problems)):
            mutated = replace_section(good, title, section(good, title) + "\nEl " + " y el ".join(p8.VOCAB_PHRASES) + ".\n")
            self.assertEqual([p for p in check(mutated) if "vocabulario" in p], [])


class Case47Readme(unittest.TestCase):
    def setUp(self):
        self.md = read_text(README)

    def test_structure_lists_the_new_files(self):
        self.assertEqual(structure_problems(self.md), [])

    def test_install_says_27_files_the_29_tree_and_points_to_the_commands(self):
        self.assertEqual(install_problems(self.md), [])

    def test_levels_follow_the_catalog_and_the_config_is_edited_with_the_commands(self):
        self.assertEqual(levels_problems(self.md), [])

    def test_installer_limits_cover_the_t3_t9_t11_leftovers(self):
        self.assertEqual(installer_limits_problems(self.md), [])

    def test_tests_section_names_phase8_and_has_no_stale_count(self):
        self.assertEqual(tests_section_problems(self.md), [])

    def test_the_old_manual_phrases_do_not_come_back(self):
        for stale in ("lo escribes t" + chr(0xFA) + " a mano", "opcional, a mano"):
            self.assertNotIn(stale, self.md)

    def test_each_area_check_flags_its_mutation(self):
        good = good_readme()
        self.assertEqual(readme_problems(good), [])
        for name in STRUCTURE_NAMES:
            with self.subTest(structure=name):
                tree = section(good, "Estructura")
                mutated = replace_section(good, "Estructura", re.sub(r"(?<![\w.-])" + re.escape(name), "ZZ", tree))
                self.assertIn("Estructura: falta " + name, structure_problems(mutated))
        # un nombre mas largo que contiene al buscado no lo satisface (sl_cli.py dentro de test_sl_cli.py)
        only_test = replace_section(good, "Estructura", "test_sl_cli.py\n")
        self.assertIn("Estructura: falta sl_cli.py", structure_problems(only_test))
        for title, table, check, prefix in ((INSTALL_TITLE, INSTALL_REQUIRED, install_problems, "Instalacion: falta: "),
                                            ("Niveles", LEVELS_REQUIRED, levels_problems, "Niveles: falta: "),
                                            (INSTALLER_LIMITS_TITLE, INSTALLER_REQUIRED, installer_limits_problems,
                                             "Limites del instalador: falta: ")):
            for label, rx, _ in table:
                with self.subTest(section=title, piece=label):
                    mutated = replace_section(good, title, drop(flat(section(good, title)), rx))
                    self.assertIn(prefix + label, check(mutated))
        tests_sec = section(good, "Pruebas")
        for label, mutated_body, expected in (
                ("sin Fase 8", tests_sec.replace("Fase 8", "Fase 7"), "no nombra la Fase 8"),
                ("recuento viejo", tests_sec + "\n2540 pruebas, 393 saltadas\n", "conserva el recuento viejo"),
                ("sin recuento ni nota", "Fase 8, sin numeros.\n", "ni un recuento medido")):
            with self.subTest(tests=label):
                mutated = replace_section(good, "Pruebas", mutated_body)
                self.assertTrue(any(expected in p for p in tests_section_problems(mutated)), label)
        self.assertEqual(tests_section_problems(replace_section(good, "Pruebas", "Fase 8: 2600 pruebas, OK.\n")), [])

    def test_levels_ui_phrase_accepts_the_two_forms(self):
        for form in ("a mano, con la UI o con `/sl-level`", "a mano, con la UI local o con `/sl-level`"):
            self.assertEqual(levels_problems("## Niveles\n\nEl cat" + chr(0xE1) + "logo sigue al nivel. " + form + ".\n"), [])
        self.assertNotEqual(levels_problems("## Niveles\n\nEl cat" + chr(0xE1) + "logo sigue al nivel. A mano o con la UI.\n"), [])


class Case47ClaudeHistoryGuideBacklog(unittest.TestCase):
    def test_claude_md(self):
        self.assertEqual(claude_problems(read_text(CLAUDE_MD)), [])

    def test_history_has_the_t12_entry(self):
        self.assertEqual(history_problems(read_text(HISTORY)), [])

    def test_guide_names_seven_commands_the_second_prefix_and_handoff(self):
        self.assertEqual(guide_t12_problems(read_text(p8.GUIDE)), [])

    def test_backlog_has_the_phase8_closing_candidates(self):
        self.assertEqual(backlog_problems(read_text(BACKLOG)), [])

    def test_claude_verifier_flags_each_piece(self):
        good = good_claude()
        self.assertEqual(claude_problems(good), [])
        for label, rx in CLAUDE_T12_REQUIRED:
            with self.subTest(piece=label):
                mutated = good.replace(good, drop(good, rx), 1)
                self.assertNotEqual(mutated, good)
                self.assertIn("CLAUDE.md T12: falta: " + label, claude_problems(mutated))
        for stale in CLAUDE_STALE:
            with self.subTest(stale=stale):
                self.assertIn("CLAUDE.md: conserva '%s'" % stale, claude_problems(good + NL + stale + NL))
        for label, mutated, expected in (
                ("cuatro piezas", good.replace("Cinco piezas", "Cuatro piezas"), "cuatro piezas"),
                ("sin cinco piezas", good.replace("Cinco piezas", "Varias piezas"), "cinco piezas"),
                ("sin hechas T1 a T12", good.replace("hechas T1 a T12", "hechas T1 a T10"), "hechas T1 a T12"),
                ("sin 13 de 14", good.replace("13 de 14", "11 de 14"), "13 de 14"),
                ("sin el bloque de T12", good.replace("  - Fase 8, T12", "  - X"), "falta el bloque de T12"),
                ("sin el exit 3", good.replace("0, 1, 2, 3, 130", "0, 1, 2, 130"), "codigos de salida de sl_cli"),
                ("subcomando de menos", good.replace("`apply`", "`x`"), "no nombra apply"),
                ("recuento viejo", good.replace("## Arquitectura", "2540 pruebas\n\n## Arquitectura"), "recuento viejo")):
            with self.subTest(mutation=label):
                self.assertNotEqual(mutated, good)
                self.assertTrue(any(expected in p for p in claude_problems(mutated)), label)
        # el bloque termina en la siguiente sub-vineta: lo que sigue no cuenta
        self.assertNotIn("Otra sub-vineta", claude_t12_block(good))

    def test_history_verifier_flags_each_piece(self):
        good = good_history()
        self.assertEqual(history_problems(good), [])
        for label, rx in HISTORY_REQUIRED:
            with self.subTest(piece=label):
                mutated = good.replace(good, drop(good, rx), 1)
                self.assertNotEqual(mutated, good)
                self.assertIn("HISTORY: falta: " + label, history_problems(mutated))
        self.assertTrue(history_problems(good.replace("Fase 8, T12", "Fase 8, T11")))
        self.assertTrue(history_problems(good.replace("[Sin publicar]", "[Otra]")))
        moved = "## [Sin publicar]\n\nx\n\n## 2026-11-19\n\n### A (Fase 8, T12)\n\nComandos\n"
        self.assertTrue(history_problems(moved))
        self.assertTrue(any("promesas" in p for p in history_problems(good.replace("13 de 14", "13 de 14. Ahorra tokens."))))
        self.assertTrue(any("personal" in p for p in history_problems(good.replace("13 de 14", "13 de 14 C:\\Users\\x\\y"))))

    def test_guide_verifier_flags_each_piece(self):
        good = good_guide()
        self.assertEqual(guide_t12_problems(good), [])
        for label, rx, _ in GUIDE_T12_REQUIRED:
            with self.subTest(piece=label):
                mutated = good.replace(good, drop(good, rx), 1)
                self.assertIn("guia Comandos: falta: " + label, guide_t12_problems(mutated))
        self.assertTrue(guide_t12_problems(good.replace("/sl-handoff", "/sl-x")))
        self.assertTrue(guide_t12_problems(good + "\nSeis comandos `/sl-*` leen.\n"))
        self.assertTrue(guide_t12_problems(good.replace("## " + p8.GUIDE_TITLE, "## Otro")))

    def test_backlog_verifier_flags_each_piece(self):
        good = good_backlog()
        self.assertEqual(backlog_problems(good), [])
        for label, rx in BACKLOG_REQUIRED:
            with self.subTest(piece=label):
                mutated = good.replace(good, drop(good, rx), 1)
                self.assertIn("backlog: falta: " + label, backlog_problems(mutated))
        self.assertTrue(backlog_problems(good.replace("Fase 8", "Fase 7")))
        # lo escrito en otra seccion no cuenta
        moved = good.replace("## Otra", "## Otra\n\nvariante A\n").replace("La variante A.", "")
        self.assertIn("backlog: falta: variante A", backlog_problems(moved))


class Revision12(unittest.TestCase):
    """Revision de T12: las piezas no pasan con texto ajeno (mutantes sobre el README REAL en memoria), las piezas nuevas
    se anclan a frases propias y las afirmaciones sobre Claude Code llevan la marca de no verificado."""

    # Piezas que dos o mas bloques del README real dicen a la vez, a proposito (mismo tema): quitar uno deja la pieza.
    SHARED_OK = {
        COMMANDS_TITLE: frozenset(("tools/sl_cli.py", "apply en dos pasos", "huella", "--confirm", "Instalador: codigo N",
                                   "handoff: archivo", "handoff: save y resume", "termino: nivel de SyncLayer",
                                   # Fase 9: el alcance de proyecto repite estas piezas en otros parrafos, a proposito
                                   "--show-paths", "nunca usa -Force",
                                   # Fase 11: `clear show` y `/sl-clear` repiten estas piezas, a proposito
                                   "alfabeto de los argumentos", "handoff: sin lanzador",
                                   # Fase 12, T5: la preparacion de `/sl-clear` repite esta pieza, a proposito
                                   "lanzador launcher.py")),
        LIMITS_TITLE: frozenset(("disable-model-invocation", "propietario", "modelo de amenazas",
                                 # Fase 9: los bullets de nivel por proyecto repiten estos temas, a proposito
                                 "Ctrl+C", "origen estricto: unidad no fija", "subagentes y segundo plano", "OneDrive",
                                 # Fase 11: V7, `clear show` y la entrada no confiable repiten estos temas, a proposito
                                 "reinstalar desde el clon", "PowerShell 7 sin verificar", "handoff: entrada no confiable",
                                 "aprobar solo si la huella coincide",
                                 # Fase 12, T5: el bullet de la skill de `/sl-clear` repite estos temas, a proposito
                                 "handoff: enlaces", "ACL del clon")),
        INSTALLER_LIMITS_TITLE: frozenset(),
    }
    TABLES = ((COMMANDS_TITLE, COMMANDS_REQUIRED), (LIMITS_TITLE, LIMITS_REQUIRED), (INSTALLER_LIMITS_TITLE, INSTALLER_REQUIRED))

    def setUp(self):
        self.md = read_text(README)

    @staticmethod
    def blocks(sec):
        """Vinetas de primer nivel, filas de tabla y parrafos del texto real (una vineta anidada sigue en su vineta)."""
        return [b for b in re.split(r"\n(?=- |\d+\. |\|)|\n\n", sec) if b.strip()]

    def test_each_real_piece_dies_when_its_real_block_is_removed(self):
        for title, table in self.TABLES:
            blocks = self.blocks(section(self.md, title))
            shared = set()
            for label, rx, _ in table:
                hits = [i for i, b in enumerate(blocks) if re.search(rx, flat(b), re.I)]
                if not hits:
                    continue    # pieza que el texto aun no trae: la cubre la prueba de la seccion
                if len(hits) > 1:
                    shared.add(label)
                for i in hits:
                    with self.subTest(section=title, piece=label, removed=i):
                        rest = "\n\n".join(b for j, b in enumerate(blocks) if j != i)
                        survives = label not in [m.split("falta: ", 1)[1] for m in missing(table, rest)]
                        self.assertEqual(survives, len(hits) > 1, "la pieza pasa con texto ajeno" if survives else "")
            with self.subTest(section=title, what="lista de piezas compartidas"):
                self.assertEqual(shared, set(self.SHARED_OK[title]))

    def test_the_anchored_pieces_die_with_their_own_bullet_and_ignore_the_phase_9_ones(self):
        """Hallazgo S5 de la ronda 2: cuatro piezas se anclan a la frase de su propia vineta; los bullets del nivel por
        proyecto que repiten el tema ya no las sostienen. Control de mutacion: se EJECUTA el verificador sin la vineta."""
        anchored = {"status corre dos ensayos": r"- \*\*`status` corre dos ensayos\.\*\*",
                    "base de confianza": r"- \*\*El clon es la base de confianza\.\*\*",
                    "arbol de trabajo": r"- \*\*El clon es la base de confianza\.\*\*",
                    "pruebas de presencia de frases": r"- \*\*Pruebas de presencia de frases\.\*\*"}
        for label, head in anchored.items():
            with self.subTest(piece=label):
                self.assertNotIn(label, self.SHARED_OK[LIMITS_TITLE])
                mutated = self.drop_bullet(LIMITS_TITLE, head)
                self.assertIn("Limites de los comandos: falta: " + label, limits_problems(mutated))

    def drop_bullet(self, title, head_rx):
        sec = section(self.md, title)
        parts = re.split(r"\n(?=- )", sec)
        keep = [x for x in parts if not re.match(head_rx, x)]
        self.assertEqual(len(keep), len(parts) - 1, head_rx)
        mutated = replace_section(self.md, title, NL.join(keep))
        self.assertNotEqual(mutated, self.md)
        return mutated

    def test_removing_the_real_home_bullet_fails_the_limits_check(self):
        mutated = self.drop_bullet(LIMITS_TITLE, r"- \*\*`\$HOME` y `USERPROFILE`\.\*\*")
        self.assertIn("Limites de los comandos: falta: $HOME y USERPROFILE", limits_problems(mutated))

    def test_removing_the_real_half_done_bullet_fails_both_checks(self):
        mutated = self.drop_bullet(LIMITS_TITLE, r"- \*\*Un fallo a medias\.\*\*")
        self.assertIn("Limites de los comandos: falta: exit 4 a medias", limits_problems(mutated))
        sec = section(self.md, INSTALLER_LIMITS_TITLE)
        parts = re.split(r"\n(?=- )", sec)
        keep = [x for x in parts if not re.match(r"- Un fallo a medias \(exit 4\)", x)]
        self.assertEqual(len(keep), len(parts) - 1)
        mutated = replace_section(self.md, INSTALLER_LIMITS_TITLE, NL.join(keep))
        self.assertIn("Limites del instalador: falta: exit 4 a medias", installer_limits_problems(mutated))

    def test_the_two_weak_pieces_do_not_pass_with_the_foreign_text_they_used_to(self):
        # el texto ajeno que antes bastaba: la vineta de las reglas ask nombra $HOME y USERPROFILE; la de plazos, "a medias"
        foreign_home = "Las reglas ask no dependen de ~, $HOME, $env:USERPROFILE ni de la ruta absoluta."
        foreign_half = "Plazos: con apply --confirm la instalacion pudo quedar a medias; el puntero y las skills siguen."
        by_label = {label: rx for label, rx, _ in LIMITS_REQUIRED}
        self.assertIsNone(re.search(by_label["$HOME y USERPROFILE"], foreign_home, re.I))
        self.assertIsNone(re.search(by_label["exit 4 a medias"], foreign_half, re.I))
        self.assertIsNotNone(re.search(by_label["$HOME y USERPROFILE"], "Pero $HOME no es igual a USERPROFILE.", re.I))
        self.assertIsNotNone(re.search(by_label["exit 4 a medias"], "Un fallo a medias (exit 4) puede dejar skills sin lanzador.", re.I))

    def test_allof_accepts_any_order_and_needs_every_part(self):
        rx = allof(r"alfa", r"beta", r"gamma", gap=20)
        for text in ("alfa beta gamma", "gamma alfa beta", "beta, gamma y alfa"):
            self.assertIsNotNone(re.search(rx, text), text)
        for text in ("alfa beta", "beta gamma", "alfa " + "x" * 40 + " beta gamma"):
            self.assertIsNone(re.search(rx, text), text)

    def test_new_pieces_are_red_until_the_text_exists_and_green_with_it(self):
        new = ("reglas ask opcionales para las formas que escriben", "regla Bash(*launcher.py* level *)",
               "regla PowerShell(*launcher.py* plans *)", "orden entre $ARGUMENTS y los bloques !",
               "sin codigo de salida propio para lanzado y cortado", "Ctrl+C pierde la salida parcial",
               "avisos con rutas salen sin filtrar", "rutas fuera del destino, el clon y HOME",
               "status no reenvia los avisos de entorno", "las skills son generadas",
               "skill generada: el cambio va en commands_src", "skill editada a mano: la copia inversa no vale")
        labels = {label for label, _, _ in LIMITS_REQUIRED}
        for label in new:
            self.assertIn(label, labels)
        self.assertIn("la carrera abarca dos carpetas", {label for label, _, _ in INSTALLER_REQUIRED})
        # con un texto que las dice, pasan (las frases sinteticas son las de la tabla)
        self.assertEqual(limits_problems(good_readme()), [])
        self.assertEqual(installer_limits_problems(good_readme()), [])

    def test_the_order_of_arguments_and_bang_blocks_needs_the_unverified_mark(self):
        good = good_readme()
        sec = section(good, LIMITS_TITLE)
        self.assertEqual(marked_problems(MARKED_PIECES, sec), [])
        sentence = [x for x in sentences(sec) if "$ARGUMENTS" in x][0]
        unmarked = replace_section(good, LIMITS_TITLE, sec.replace(sentence, "Se sabe el orden entre la sustitucion de $ARGUMENTS y los bloques `!`."))
        self.assertTrue(any("sin la marca de no verificado" in p for p in limits_problems(unmarked)))
        for form in ("[V]", "[H]", "no verificado", "sin verificar"):
            marked = replace_section(good, LIMITS_TITLE, sec.replace("Sin verificar [V]", form))
            self.assertEqual([p for p in limits_problems(marked) if "sin la marca" in p], [], form)

    def test_the_open_sessions_claim_needs_the_mark_and_accepts_reload_skills(self):
        good = good_readme()
        sec = section(good, COMMANDS_TITLE)
        self.assertEqual(session_claim_problems(sec), [])
        self.assertIn("/reload-skills", sec)
        bad = replace_section(good, COMMANDS_TITLE, sec + "\nTras instalar, reinicia las sesiones abiertas: no ven las skills nuevas.\n")
        self.assertTrue(any("sesiones abiertas" in p for p in commands_problems(bad)))
        for variant in ("Reinicia las sesiones abiertas (sin verificar).", "Las sesiones abiertas no las ven [H].",
                        "Usa /reload-skills o reinicia las sesiones abiertas: no verificado."):
            self.assertEqual(session_claim_problems(variant), [], variant)
        for variant in ("Reinicia las sesiones abiertas.", "Las skills nuevas no se ven en las sesiones abiertas.",
                        "Reabre las sesiones: ven las skills."):
            self.assertNotEqual(session_claim_problems(variant), [], variant)
        # el README real hoy lo dice como hecho: la prueba queda roja hasta que el texto traiga la marca
        real = session_claim_problems(section(self.md, COMMANDS_TITLE))
        self.assertTrue(all("sesiones abiertas" in p for p in real))

    def test_the_guide_does_not_say_handoff_is_not_versioned_without_the_caveat(self):
        good = good_guide()
        self.assertEqual(guide_t12_problems(good), [])
        bad = good.replace("## Otra", "El archivo es local y no se versiona.\n\n## Otra")
        self.assertTrue(any("no se versiona" in p for p in guide_t12_problems(bad)))
        fine = good.replace("## Otra", "El archivo es local y no se versiona, salvo que ya este versionado.\n\n## Otra")
        self.assertEqual([p for p in guide_t12_problems(fine) if "no se versiona" in p], [])
        for label in ("handoff: se ignora en git", "handoff: salvo que ya este versionado"):
            self.assertNotIn(label, [l for l in (x.split("falta: ", 1)[-1] for x in guide_t12_problems(good))])


class Hygiene(unittest.TestCase):
    def test_this_file_is_ascii_and_has_no_hidden_characters(self):
        with open(os.path.abspath(__file__), "rb") as f:
            raw = f.read()
        self.assertTrue(all(b < 128 for b in raw))   # ASCII sobre bytes; con autocrlf puede traer CRLF
        text = raw.decode("ascii").replace(CR + NL, NL)
        self.assertFalse([c for c in text if ord(c) < 32 and c not in NL + chr(9)])

    def test_no_agent_name_literal_is_written_here(self):
        with open(os.path.abspath(__file__), "rb") as f:
            low = f.read().decode("ascii").lower()
        names_in_file = [n for n in list(rr.RENAME) + list(rr.RENAME.values()) if re.search(r"(?<![a-z0-9_])" + re.escape(n) + r"(?![a-z0-9_])", low)]
        self.assertEqual(names_in_file, [])


if __name__ == "__main__":
    unittest.main()
