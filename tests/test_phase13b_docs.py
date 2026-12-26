"""Pruebas de la documentacion de la Fase 13B, T10 (B11; comprobaciones estaticas, solo biblioteca estandar).

Fijan lo que escribira la documentacion de la unidad T10 del plan docs/plans/2026-12-10-fase13b-release-y-agentes.md (caso B11 y la
aceptacion de T10): README ("Release", "Limites del release", "Comandos" con doce comandos, veinticuatro skills y once subcomandos,
"Estructura", "Pruebas" y el indice), el bullet `Fase 13B, T10` de CLAUDE.md y la entrada `(Fase 13B, T10)` de HISTORY.md. Si falta algo
del texto real, la prueba falla con un mensaje que dice que falta. No escriben ningun texto: solo lo exigen.

Decisiones declaradas (T10, paso de pruebas):
  * Las seis reglas `permissions.ask` nuevas (`*git push*`, `*gh release*` y `*git tag*`, con sus formas `Bash(` y `PowerShell(`) van en
    'Limites del release' y NO en la lista de doce de 'Limites de los comandos': las pruebas de tests/test_phase12_verif.py exigen esas
    doce en orden, identicas a las de la guia de verificacion, y no se tocan. Una prueba de aqui comprueba que la lista de doce sigue
    siendo de doce (6 exactas y 6 del lanzador) y que ninguna de las seis nuevas se cuela en ella.
  * El andamio `RELEASE_PENDING` (tests/test_phase8_readme.py, tests/test_phase13a_docs.py) se retiro: `SUBCOMMANDS` son los once de
    `sl_cli.COMMANDS` y `ALL_COMMANDS` los doce de `build_commands.COMMANDS`. Esta prueba exige que no reaparezca.
  * Los conteos 'once comandos / veintidos skills / diez subcomandos' de tests/test_phase13a_docs.py y tests/test_phase10_docs.py pasaron
    a doce, veinticuatro y once (su espiritu no cambia: las filas salen del codigo).

Reutilizan la maquinaria de tests/test_phase11_docs.py (`Target`, `drop`, `md_of`, `bullet_of`, `heading_frags`) y de
tests/test_phase12_docs.py (`claude_bullets`). Los comandos y subcomandos NO se copian a ciegas: salen de `build_commands.COMMANDS`, de
`sl_cli.COMMANDS` y de `launcher.SUBCOMMANDS`. Cada objetivo trae un texto de muestra sintetico (`fixture`) que los satisface: las
pruebas de mutacion EJECUTAN el verificador sobre la muestra y sobre sus mutantes (sin cada pieza, con una pieza dicha como probada, con
una frase vieja). Las pruebas del texto real aplican los mismos verificadores a los documentos.

Son pruebas de PRESENCIA de frases: no impiden anadir texto que las contradiga (el propio README lo declara como limite).

Aqui no se escribe ningun nombre de agente (los de las pruebas salen de `nm`). El archivo es ASCII: los acentos van como `.` dentro de
las expresiones regulares o como `chr(...)`.
"""

import glob
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import build_commands as bc  # noqa: E402
import history_ref  # noqa: E402
import names as nm  # noqa: E402  (los nombres de agente salen de aqui; este archivo no escribe ninguno)
import sl_cli  # noqa: E402
import test_phase8_readme as p8r  # noqa: E402
import test_phase9_docs as p9  # noqa: E402
import test_phase11_docs as p11  # noqa: E402
import test_phase12_docs as p12  # noqa: E402
import test_phase12_verif as p12v  # noqa: E402
import test_phase13a_docs as p13a  # noqa: E402
from test_levels import promise_hits  # noqa: E402
from test_phase5_docs import read_text  # noqa: E402
from test_phase6_docs import outside_zones  # noqa: E402

README = p11.README
CLAUDE_MD = p11.CLAUDE_MD
HISTORY = p11.HISTORY
GUIDE = p11.GUIDE

NL = p11.NL
I_ACUTE = p11.I_ACUTE
T_COMMANDS, T_STRUCTURE, T_TESTS = p11.T_COMMANDS, p11.T_STRUCTURE, p11.T_TESTS
T_RELEASE = "Release"
T_RELEASE_LIMITS = "L" + I_ACUTE + "mites del release"
UNVERIFIED = p9.UNVERIFIED
flat = p9.flat
missing = p9.missing
Target, drop, md_of, bullet_of = p11.Target, p11.drop, p11.md_of, p11.bullet_of
heading_frags, readme_frags = p11.heading_frags, p11.readme_frags
hygiene_readme, hygiene_notes, hygiene_history = p11.hygiene_readme, p11.hygiene_notes, p11.hygiene_history
hygiene_none = p11.hygiene_none
claude_bullets = p12.claude_bullets

PLAN_PATH = r"2026-12-10-fase13b-release-y-agentes"
BRANCH = r"feat/producto-release"
# Los doce comandos y los once subcomandos: la verdad sale del codigo (el andamio RELEASE_PENDING ya no existe).
# c05, T10a: el andamio BOARD_PENDING se retiro; los conteos vigentes (trece y doce) los fija tests/test_c05_docs.py.
# c34: `planner` queda fuera de los conteos documentados (andamio PLANNER_PENDING de tests/test_phase8_readme.py; lo retira la tarjeta c37).
COMMANDS = tuple(c for c in bc.COMMANDS if c not in p8r.PLANNER_PENDING)
SUBCOMMANDS = tuple(c for c in sl_cli.COMMANDS if c not in p8r.PLANNER_PENDING)

# Las seis reglas `permissions.ask` nuevas (heuristica, sin verificar): (etiqueta, regla en comillas invertidas).
NEW_ASK_RULES = (
    "`Bash(*git push*)`", "`Bash(*gh release*)`", "`Bash(*git tag*)`",
    "`PowerShell(*git push*)`", "`PowerShell(*gh release*)`", "`PowerShell(*git tag*)`",
)

claude_t10_frags = claude_bullets(r"Fase 13B, T10\b", 1)


def history_frags(md):
    """El cuerpo de la entrada `### <verbo> (Fase 13B, T10 ...)` de la seccion [Sin publicar]."""
    head_rx = r"^### \S+ \(Fase 13B, T10[^)]*\)[^\n]*$"
    unreleased = history_ref.section_with(md, head_rx)
    if unreleased is None:
        return []
    out = []
    for head in re.finditer(head_rx, unreleased, re.M):
        rest = unreleased[head.end():]
        nxt = re.search(r"^### ", rest, re.M)
        out.append(head.group(0) + (rest[:nxt.start()] if nxt else rest))
    return out


history_frags.expected = 1


def hygiene_limits(label, text):
    """Los limites: higiene de las notas (G1 y Claude Code real con su marca, sin rutas personales) mas promesas y porcentajes."""
    problems = hygiene_notes(label, text)
    if promise_hits(text):
        problems.append("%s: promesas o porcentajes: %s" % (label, promise_hits(text)))
    return problems


# --- tablas de piezas (etiqueta, regex sobre el texto aplanado) -----------------------------------------------------------
README_RELEASE_REQUIRED = (
    ("el plan de la fase", PLAN_PATH),
    # formas del comando
    ("/sl-release sin argumento", r"`/sl-release` sin argumento"),
    ("/sl-release major, minor y patch", r"`major`.{0,40}`minor`.{0,40}`patch`"),
    ("/sl-release publish", r"`/sl-release publish`"),
    ("/sl-release init", r"`/sl-release init"),
    ("/sl-release remote", r"`/sl-release remote"),
    ("init y remote van en dos pasos con huella", r"`/sl-release init.{0,500}dos pasos.{0,100}huella"),
    ("remote va en dos pasos con huella", r"`/sl-release remote.{0,500}dos pasos.{0,100}huella"),
    ("la version es SemVer", r"SemVer"),
    ("la version sale del lanzador y nadie la escribe a mano", r"nadie la escribe a mano"),
    # las tres preguntas
    ("tres preguntas", r"tres preguntas"),
    ("las preguntas son separadas y nunca se encadenan", r"nunca se encadenan|nunca encadenad"),
    ("una respuesta vale solo para su accion", r"respuesta vale s.lo para su acci.n"),
    ("la pregunta de cut: No registrar", r"No registrar"),
    ("la pregunta del push: No empujar", r"No empujar"),
    ("la pregunta del GitHub Release: No crear el GitHub Release", r"No crear el GitHub Release"),
    ("la opcion de no hacer va primera y ninguna recomendada", r"primera.{0,100}ninguna.{0,50}recomendada"),
    # ordenes de plantilla fija
    ("ordenes de plantilla fija", r"plantilla fija"),
    ("git tag -a", r"git tag -a"),
    ("git push --atomic", r"git push --atomic"),
    ("gh release create", r"gh release create"),
    ("el commit release: v<X.Y.Z>", r"`release: v<X\.Y\.Z>`"),
    ("el push ejecuta los hooks del repositorio", r"hooks del repositorio"),
    # remoto configurable
    ("el remoto es un nombre en product.json", r"remoto.{0,300}`product\.json`"),
    ("el remoto por defecto es origin", r"por defecto `origin`"),
    ("el remoto se comprueba con git remote", r"`git remote`"),
    ("la URL del remoto nunca se lee", r"su URL nunca se lee"),
    # gh
    ("sin gh no se pregunta por el GitHub Release", r"`gh --version`.{0,300}(no pregunta|sin pregunta)"),
    # notas
    ("las notas van a .synclayer/release-notes.md", r"release-notes\.md"),
    ("las notas se publican tal cual", r"se publican tal cual"),
    ("el agente de documentacion escribe las notas en HISTORY.md", nm.WRITER + r".{0,400}HISTORY\.md"),
    ("la delegacion solo con Notas: faltan", r"Notas: faltan"),
    ("con Notas: listas no delega", r"`Notas: listas`.{0,120}no delega"),
    ("el commit product: release init", r"product: release init"),
    ("el commit product: release remote", r"product: release remote"),
    ("git add -- docs/product en init y remote", r"`git add -- docs/product`"),
    ("las ordenes que no cambian el historial", r"no cambian el historial"),
    ("publish no verifica la etiqueta: git show", r"`git show v<X\.Y\.Z>`"),
    # relacion con el resto
    ("/sl-sprint close pregunta por el release y nunca lo lanza", r"`/sl-sprint close`.{0,300}nunca.{0,120}(lanza|inicia)"),
    ("el lanzador instalado rechaza release hasta reinstalar", r"rechaza.{0,80}`?release`?.{0,300}reinstal"),
    ("enlace a Limites del release", r"\]\(#l.mites-del-release\)"),
)
README_RELEASE_STALE = (
    (r"(?i:no hay release)|(?i:la release llega en la 13B)", "la release como futuro",
     "La release llega en la 13B."),
)

README_RELEASE_LIMITS_REQUIRED = (
    ("el plan de la fase", PLAN_PATH),
    ("pruebas de presencia de frases", r"pruebas de presencia de frases"),
    ("las pruebas de presencia no impiden anadir texto que las contradiga", r"no impiden a.adir texto que las contradiga"),
    ("la barrera es el texto de la skill y el permiso de la herramienta", r"texto de la skill.{0,200}permiso de la herramienta"),
    ("push y GitHub Release son externos y practicamente irreversibles", r"externas?.{0,200}irreversible"),
    ("el push ejecuta los hooks pre-push", r"pre-push"),
    # remoto
    ("la comprobacion solo ve que el nombre existe, no a donde apunta", r"s.lo.{0,60}nombre existe.{0,100}no a d.nde apunta"),
    ("un repositorio ajeno puede fijar el remoto", r"repositorio ajeno.{0,400}remoto|remoto.{0,400}repositorio ajeno"),
    ("comprobar con git remote -v antes de contestar", r"`git remote -v`"),
    ("un product.json con remote no lo lee un clon de la 13A", r"`product\.json` con `remote`.{0,400}13A.{0,300}exit 1"),
    # gh
    ("sin gh no se pregunta y el push no se deshace", r"`gh --version`.{0,300}(no pregunta|sin pregunta).{0,300}no se deshace"),
    ("con varios remotos el GitHub Release se ofrece igual", r"se ofrece igual"),
    ("con varios remotos gh puede crearlo en otro repositorio que el del push", r"varios remotos.{0,400}`gh`.{0,200}otro repositorio"),
    ("la salida entra igual en el contexto del modelo", r"salida.{0,200}contexto del modelo"),
    ("las notas notifican con @usuario", r"@usuario"),
    # reglas ask nuevas
) + tuple(("regla ask " + rule, re.escape(rule)) for rule in NEW_ASK_RULES) + (
    ("git tag --list tambien pregunta", r"git tag --list"),
    ("las reglas ask son una heuristica, no un control", r"heur.stica, no un control"),
    ("las reglas ask se esquivan", r"se esquivan"),
    ("*--confirm* ya cubre release", r"\*--confirm\*.{0,300}release"),
    # guarda de .git
    ("release guard", r"`release guard`"),
    ("la guarda es una heuristica, no un sandbox", r"heur.stica, no un sandbox"),
    ("la guarda solo rodea la delegacion de cut con Notas: faltan", r"s.lo rodea la delegaci.n.{0,300}Notas: faltan"),
    ("la guarda no corre en publish, init ni remote", r"no corre en `publish`"),
    ("la guarda no ve archivos ignorados", r"archivos ignorados"),
    ("la guarda no ve core.fsmonitor", r"core\.fsmonitor"),
    ("la guarda no cubre XDG_CONFIG_HOME", r"XDG_CONFIG_HOME"),
    ("remote.<nombre>.mirror queda fuera de la guarda", r"remote\.<nombre>\.mirror"),
    ("la configuracion de gh queda fuera de la guarda", r"configuraci.n de `gh`"),
    ("con worktree o submodulos se detiene", r"worktree.{0,120}se detiene|se detiene.{0,120}worktree"),
    # otros limites
    ("el agente de documentacion tiene guarda de escritura con limites: su limite a HISTORY.md es texto del prompt", nm.WRITER + r".{0,1500}texto de su prompt y no es un control"),
    ("el vector del agente de documentacion: cualquier ruta que el usuario pueda escribir", r"cualquier ruta que el usuario pueda escribir"),
    ("ni la guarda ni git status lo ven", r"ni `release guard` ni `git status` lo ven"),
    ("riesgo posible mitigado y no cerrado", r"mitigado y no cerrado"),
    ("la guarda PreToolUse docs esta cableada desde la tarjeta c06", r"Desde la tarjeta c06 `" + nm.WRITER + r"` tiene una guarda `PreToolUse`"),
    ("la guarda omite las rutas fuera del proyecto", r"rutas fuera del proyecto"),
    ("la guarda omite HOME distinto de USERPROFILE", r"`HOME` distinto de `USERPROFILE`"),
    ("la guarda omite nada anterior a la primera corrida", r"nada anterior a la primera corrida"),
    ("se detiene con .git/modules, config.worktree o commondir", r"\.git/modules.{0,80}\.git/config\.worktree.{0,80}\.git/commondir"),
    ("mirror va dentro de lo que una configuracion existente senala", r"configuraci.n existente se.ala.{0,400}remote\.<nombre>\.mirror"),
    ("pushurl y pushInsteadOf", r"pushurl.{0,40}pushInsteadOf"),
    ("git config --get-regexp tambien con origin", r"git config --get-regexp.{0,100}tambi.n con `origin`"),
    ("las ordenes de git ejecutan programas de la configuracion", r"`git status`, `git add` y `git commit` ejecutan"),
    ("set branch sin sprint abierto", r"`/sl-sprint set branch`.{0,200}sin un sprint abierto"),
    ("nada filtra menciones, referencias, enlaces ni HTML", r"Nada filtra menciones"),
    ("gh puede apuntar a otro repositorio con un solo remoto", r"GH_REPO.{0,200}set-default"),
    ("*--confirm* cubre release (sin verificar, G1)", r"\*--confirm\*.{0,300}release.{0,80}sin verificar"),
    ("la v1.0.0 de SyncLayer es manual", r"v1\.0\.0.{0,200}(a mano|manual)"),
    ("G1", r"G1"),
    ("la rama POSIX", r"POSIX"),
    ("PowerShell 7", r"PowerShell 7"),
)
# Cada punto debe estar escrito como NO VERIFICADO dentro de su misma vineta. (etiqueta, regex de la vineta)
README_RELEASE_LIMITS_UNVERIFIED = (
    ("que /sl-release funcione en un Claude Code real", r"`/sl-release` funcione"),
    ("gh release create contra un repositorio real, tambien con varios remotos", r"contra un repositorio real"),
    ("que parte de la salida de git y de gh entra en el contexto del modelo", r"qu. parte de la salida de `?git`? y de `?gh`?"),
    ("que el agente de documentacion escriba solo HISTORY.md", r"escriba s.lo `?HISTORY\.md`?"),
    ("la guarda de .git sobre un .git real con hooks", r"`\.git` real con hooks"),
    ("los hooks pre-push reales", r"hooks `?pre-push`? reales"),
    ("el efecto de las reglas ask sobre git push, gh release y git tag", r"efecto de las reglas"),
    ("el efecto de remote.<nombre>.mirror con refspecs explicitos", r"efecto de `?remote\.<nombre>\.mirror`?"),
    ("la rama POSIX y PowerShell 7", r"PowerShell 7"),
)
README_RELEASE_LIMITS_STALE = (
    (r"(?i:pruebas de presencia de frases[^.]{0,80}(?<!no )impiden a.adir)", "las pruebas de presencia dichas como un control",
     "Las pruebas de presencia de frases impiden anadir texto contradictorio."),
)

# Frases viejas de "Comandos" (cuando eran once comandos y diez subcomandos): (regex, etiqueta, muestra).
README_CMD_STALE = (
    (r"uno de los diez subcomandos", "uno de los diez subcomandos (ahora once)", "El primero es uno de los diez subcomandos."),
    (r"diez subcomandos", "diez subcomandos (ahora once)", "Los diez subcomandos de `tools/sl_cli.py` son estos."),
    (r"lanzador acepta los mismos diez", "el lanzador acepta los mismos diez (ahora once)", "El lanzador acepta los mismos diez."),
    (r"\bSon once comandos", "once comandos (ahora doce)", "Son once comandos y cada uno existe con dos prefijos."),
    (r"Seis de los once", "seis de los once (ahora doce)", "Seis de los once no hacen el trabajo por si mismos."),
    (r"(?i:\bonce comandos\b(?!.{0,40}subcomandos))", "once comandos sueltos", "Los once comandos aparecen con dos prefijos."),
)

# "Comandos": doce comandos, once subcomandos; las filas salen del codigo.
README_CMD_REQUIRED = (
    ("son trece comandos", r"\bson trece\b.{0,100}comandos|trece comandos"),
    ("veintiseis skills", r"veinti.{0,2}is skills"),
    ("doce subcomandos de sl_cli", r"doce subcomandos"),
    ("el lanzador acepta los mismos doce", r"lanzador acepta los mismos doce"),
    ("release lo invoca solo el usuario", r"`release`.{0,120}invoca\w* s.lo el usuario"),
    ("la fila de /sl-release nombra las formas con major y publish",
     r"\| `/sl-release` y `/synclayer-release` \|[^|]*`major`[^|]*`publish`|\| `/sl-release` y `/synclayer-release` \|[^|]*`publish`[^|]*`major`"),
    ("la fila de /sl-release nombra init y remote", r"\| `/sl-release` y `/synclayer-release` \|[^|]*`init`[^|]*`remote`"),
    ("la fila del subcomando release nombra init", r"\| `release` \|[^|]*`init`"),
    ("la fila del subcomando release nombra remote", r"\| `release` \|[^|]*`remote`"),
    ("la fila del subcomando release nombra cut", r"\| `release` \|[^|]*`cut`"),
    ("la fila del subcomando release nombra notes", r"\| `release` \|[^|]*`notes`"),
    ("la fila del subcomando release nombra guard", r"\| `release` \|[^|]*`guard`"),
    ("el enlace a Release", r"\]\(#release\)"),
) + tuple(
    ("fila del comando %s" % c, r"\| `/sl-%s` y `/synclayer-%s` \|" % (c, c)) for c in COMMANDS
) + tuple(
    ("fila del subcomando %s" % c, r"\| `%s` \|" % c) for c in SUBCOMMANDS
)

README_STRUCTURE_REQUIRED = (
    ("tests/test_release_git.py", r"test_release_git\.py"),
    ("tests/test_phase13b_docs.py", r"test_phase13b_docs\.py"),
)
README_TESTS_REQUIRED = (
    ("Fase 13B", r"Fase 13B"),
    ("test_phase13b_docs.py", r"test_phase13b_docs\.py"),
    ("test_release_git.py", r"test_release_git\.py"),
)

# Frases viejas que ya no son ciertas con `release` (fuera de la linea de tiempo, que conserva su historia).
README_GLOBAL_STALE = (
    (r"Fase 13A, en curso", "la 13A como en curso (esta cerrada)", "El flujo de producto (Fase 13A, en curso; plan) lleva un proyecto."),
    (r"veintid.s skills", "veintidos skills (ahora veinticuatro)", "Las veintidos skills de los once comandos."),
    (r"veintid.s nombres", "veintidos nombres (ahora veinticuatro)", "los once comandos (veintidos nombres) aparecen."),
)

CLAUDE_T10_REQUIRED = (
    ("plan de la fase", PLAN_PATH),
    ("rama de la fase", BRANCH),
    ("B11", r"\bB11\b"),
    ("tests/test_phase13b_docs.py", r"test_phase13b_docs\.py"),
    ("el README: Release y Limites del release", r"Release.{0,300}L.mites del release"),
    ("doce comandos y once subcomandos", r"doce comandos.{0,200}once subcomandos"),
    ("el andamio RELEASE_PENDING retirado", r"RELEASE_PENDING.{0,300}(retir|quit)|(retir|quit).{0,300}RELEASE_PENDING"),
    ("pruebas de presencia de frases", r"presencia de frases"),
    ("las seis reglas ask nuevas en Limites del release", r"seis reglas.{0,300}L.mites del release|L.mites del release.{0,300}seis reglas"),
    ("sin verificar", r"sin verificar|no verificad"),
    ("G1", r"G1"),
    ("rama POSIX", r"POSIX"),
    ("PowerShell 7", r"PowerShell 7"),
)
HISTORY_REQUIRED = (
    ("README: Release", r"README.{0,200}Release"),
    ("README: Limites del release", r"L.mites del release"),
    ("doce comandos y once subcomandos", r"doce comandos.{0,200}once subcomandos"),
    ("tests/test_phase13b_docs.py", r"test_phase13b_docs\.py"),
    ("el andamio RELEASE_PENDING retirado", r"RELEASE_PENDING"),
    ("sin verificar", r"sin verificar|no verificad"),
)


# --- muestras sinteticas ------------------------------------------------------------------------------------------------
FIX_RELEASE = """El release (plan [2026-12-10-fase13b-release-y-agentes](docs/plans/2026-12-10-fase13b-release-y-agentes.md)) lleva la version, las
notas, la etiqueta y la publicacion. Sus limites estan en [Limites del release](#l""" + I_ACUTE + """mites-del-release).

- `/sl-release` sin argumento muestra el estado y no escribe. `/sl-release major`, `minor` o `patch` aqui son `major`, `minor` y `patch`:
  la version es SemVer, sale del lanzador y nadie la escribe a mano. `/sl-release publish` retoma el push y el GitHub Release; revisa `git show v<X.Y.Z>` antes de contestar.
- `/sl-release init NOMBRE` crea `product.json` y va en dos pasos con huella. `/sl-release remote NOMBRE` fija el remoto y va en dos
  pasos con huella.
- Hay tres preguntas separadas y nunca se encadenan: una respuesta vale solo para su accion. La de cut ofrece No registrar, la del
  push No empujar y la del GitHub Release No crear el GitHub Release; la opcion de no hacer va primera y ninguna va marcada como
  recomendada.
- Las ordenes son de plantilla fija: `git add -- docs/product` en init y remote, los commits product: release init y product: release
  remote, git tag -a, git push --atomic y gh release create. El commit es `release: v<X.Y.Z>`. El push ejecuta los hooks del repositorio.
  Las demas ordenes no cambian el historial.
- El remoto es un nombre guardado en `product.json`, por defecto `origin`; se comprueba con `git remote` y su URL nunca se lee.
- Si `gh` falta, `gh --version` falla y el comando no pregunta por el GitHub Release.
- Las notas se regeneran en `.synclayer/release-notes.md` y se publican tal cual. """ + nm.WRITER + """ las escribe en `HISTORY.md` solo con
  Notas: faltan; con `Notas: listas` no delega.
- `/sl-sprint close` pregunta por el release y nunca lo lanza.
- El lanzador instalado rechaza `release` hasta reinstalar con `install.ps1`.
"""
FIX_RELEASE_LIMITS = """Plan 2026-12-10-fase13b-release-y-agentes. Lo marcado sin verificar no se comprobo en una maquina real.

- Las pruebas son pruebas de presencia de frases: no impiden anadir texto que las contradiga.
- La barrera real es el texto de la skill y el permiso de la herramienta. El push y el GitHub Release son acciones externas y
  practicamente irreversibles; el push ejecuta los hooks pre-push.
- La comprobacion de `git remote` solo ve que el nombre existe, no a donde apunta. Un repositorio ajeno puede fijar el remoto en
  `product.json`: comprueba con `git remote -v` antes de contestar. Un `product.json` con `remote` no lo lee un clon de la 13A: sale con
  exit 1.
- Sin `gh`, `gh --version` falla, el comando no pregunta y el push ya hecho no se deshace.
- Con varios remotos el GitHub Release se ofrece igual, pero `gh` puede crearlo en otro repositorio que el del push. La salida de
  `git` y de `gh` entra igual en el contexto del modelo. Una mencion `@usuario` en las notas notifica a esa persona.
- Reglas `permissions.ask` opcionales, una heuristica, no un control: """ + ", ".join(NEW_ASK_RULES) + """. `*git tag*` tambien
  pregunta en git tag --list. Las reglas se esquivan. `*--confirm*` ya cubre `release cut`, `init` y `remote` (sin verificar, G1).
- `release guard` es una heuristica, no un sandbox: solo rodea la delegacion de `cut` con Notas: faltan y no corre en `publish`, `init`
  ni `remote`. No ve archivos ignorados, lo que una configuracion existente senala (core.fsmonitor, remote.<nombre>.mirror, pushurl,
  url.*.pushInsteadOf), XDG_CONFIG_HOME, las rutas fuera del proyecto, un `HOME` distinto de `USERPROFILE`, nada anterior a la
  primera corrida ni la configuracion de `gh`; se detiene con un worktree o submodulos (`.git` puntero, `.git/modules`,
  `.git/config.worktree` o `.git/commondir`).
- Desde la tarjeta c06 `""" + nm.WRITER + """` tiene una guarda `PreToolUse` (modo docs), pero que escriba solo `HISTORY.md` sigue siendo texto de su prompt y no es un control.
  Si la guarda no se ejecuta (sin verificar), el vector es el contenido de un repositorio ajeno: puede escribir cualquier ruta que el usuario pueda escribir y ni `release guard` ni
  `git status` lo ven; riesgo mitigado y no cerrado. La v1.0.0 de SyncLayer es a mano.
- Comprueba con `git remote -v` y `git config --get-regexp "^remote\\."` tambien con `origin`: la configuracion de git puede redirigir
  el push (pushurl, pushInsteadOf).
- `git status`, `git add` y `git commit` ejecutan los programas de la configuracion de git existente.
- `/sl-sprint set branch` se niega sin un sprint abierto y `release` sin rama de integracion: callejon heredado de la 13A.
- Nada filtra menciones, referencias, enlaces ni HTML de las notas. Con un solo remoto `gh` puede apuntar a otro repositorio: GH_REPO,
  GH_HOST, `gh repo set-default`.
- Sin verificar: G1, que `/sl-release` funcione en un Claude Code real.
- Sin verificar: `gh release create` contra un repositorio real, tambien con varios remotos.
- Sin verificar: que parte de la salida de `git` y de `gh` entra en el contexto del modelo.
- Sin verificar: que """ + nm.WRITER + """ escriba solo `HISTORY.md`.
- Sin verificar: la guarda sobre un `.git` real con hooks.
- Sin verificar: los hooks `pre-push` reales.
- Sin verificar: el efecto de las reglas `ask` sobre `*git push*`, `*gh release*` y `*git tag*`.
- Sin verificar: el efecto de `remote.<nombre>.mirror` con refspecs explicitos.
- Sin verificar: la rama POSIX y PowerShell 7.
"""


def _cmd_table():
    rows = {c: "| `/sl-%s` y `/synclayer-%s` | hace algo | No |\n" % (c, c) for c in COMMANDS}
    rows["release"] = ("| `/sl-release` y `/synclayer-release` | Sin argumento muestra el estado; `major`, `minor` o `patch` registra; "
                       "`publish`; `init` y `remote` | Si |\n")
    return "| Comando | Que hace | Cambia algo |\n|---|---|---|\n" + "".join(rows[c] for c in COMMANDS)


def _sub_table():
    rows = {c: "| `%s` | hace algo | Nada |\n" % c for c in SUBCOMMANDS}
    rows["release"] = "| `release` | Estado; `init`, `remote`, `cut`, `notes` y `guard` | Con `--confirm`, escribe |\n"
    return "| Subcomando | Que hace | Escribe |\n|---|---|---|\n" + "".join(rows[c] for c in SUBCOMMANDS)


FIX_CMD = ("Los comandos `/sl-*` ... Son trece comandos y cada uno existe con dos prefijos: veintiseis skills en total (ver [Release](#release)).\n\n"
           + _cmd_table() + "\nLos comandos `sprint` y `release` los invoca solo el usuario.\n\n"
           "Los doce subcomandos de `tools/sl_cli.py` ...; el lanzador acepta los mismos doce.\n\n" + _sub_table())
FIX_STRUCTURE = "".join("- `%s`: x.\n" % n for n in ("tests/test_release_git.py", "tests/test_phase13b_docs.py"))
FIX_TESTS = "La Fase 13B suma `tests/test_release_git.py` y `tests/test_phase13b_docs.py`; se verifico por modulos."
FIX_CLAUDE = """  - Fase 13B, T10 (documentacion, B11; plan `docs/plans/2026-12-10-fase13b-release-y-agentes.md`, rama `feat/producto-release`):
    README con Release y Limites del release, doce comandos y once subcomandos; `tests/test_phase13b_docs.py`; el andamio
    `RELEASE_PENDING` quitado. Las seis reglas `ask` nuevas van en Limites del release. Limites: pruebas de presencia de frases. Sin
    verificar: Claude Code real (G1), la rama POSIX y PowerShell 7.
"""
FIX_HISTORY = """### Anadido (Fase 13B, T10)

- Documentacion del release: README con Release y Limites del release, doce comandos y once subcomandos;
  `tests/test_phase13b_docs.py`; andamio `RELEASE_PENDING` retirado. Sin verificar: Claude Code real.
"""

TARGETS = (
    Target("readme_release", "README Release", readme_frags(T_RELEASE), README_RELEASE_REQUIRED, hygiene_readme,
           stale=README_RELEASE_STALE, fixture=md_of((T_RELEASE, FIX_RELEASE))),
    Target("readme_release_limits", "README Limites del release", readme_frags(T_RELEASE_LIMITS), README_RELEASE_LIMITS_REQUIRED,
           hygiene_limits, stale=README_RELEASE_LIMITS_STALE, unverified=README_RELEASE_LIMITS_UNVERIFIED,
           fixture=md_of((T_RELEASE_LIMITS, FIX_RELEASE_LIMITS))),
    Target("readme_cmd", "README Comandos", readme_frags(T_COMMANDS), README_CMD_REQUIRED, hygiene_readme,
           stale=README_CMD_STALE, fixture=md_of((T_COMMANDS, FIX_CMD))),
    Target("readme_structure", "README Estructura", readme_frags(T_STRUCTURE), README_STRUCTURE_REQUIRED, hygiene_notes,
           fixture=md_of((T_STRUCTURE, FIX_STRUCTURE))),
    Target("readme_tests", "README Pruebas", readme_frags(T_TESTS), README_TESTS_REQUIRED, hygiene_notes,
           fixture=md_of((T_TESTS, FIX_TESTS))),
    Target("claude_t10", "CLAUDE.md Fase 13B T10", claude_t10_frags, CLAUDE_T10_REQUIRED, hygiene_notes, fixture=FIX_CLAUDE),
    Target("history", "HISTORY.md Fase 13B T10", history_frags, HISTORY_REQUIRED, hygiene_history,
           fixture="# Historial" + NL + NL + "## [Sin publicar]" + NL + NL + FIX_HISTORY + NL + "## 2026-11-19" + NL),
)
PATHS = {"readme_release": README, "readme_release_limits": README, "readme_cmd": README, "readme_structure": README,
         "readme_tests": README, "claude_t10": CLAUDE_MD, "history": HISTORY}


# --- comprobaciones globales de cada documento (sobre el archivo entero) ------------------------------------------------
def readme_index_problems(md):
    """El indice enlaza las dos secciones nuevas y cada titulo `## ...` aparece una sola vez."""
    out = []
    for title, anchor in ((T_RELEASE, "(#release)"), (T_RELEASE_LIMITS, "(#l" + I_ACUTE + "mites-del-release)")):
        if len(re.findall(r"^## " + re.escape(title) + r"\s*$", md, re.M)) != 1:
            out.append("README: falta la seccion unica '## %s'" % title)
        if "- [%s]%s" % (title, anchor) not in md:
            out.append("README: el indice no enlaza '%s' (%s)" % (title, anchor))
    return out


def readme_global_problems(md):
    """Fuera de la linea de tiempo: el indice, los titulos y las frases de veintidos skills ya no estan."""
    body = outside_zones(md)
    f = flat(body)
    out = readme_index_problems(md)
    out += ["README: conserva texto viejo: " + label for rx, label, _s in README_GLOBAL_STALE if re.search(rx, f)]
    return out


SCAFFOLD_RX = re.compile(r"(?:^|[^A-Za-z_])RELEASE_PENDING\s*=(?!=)|\.RELEASE_PENDING\b|\bin RELEASE_PENDING\b|\+ RELEASE_PENDING\b")


def scaffold_problems(files):
    """El andamio `RELEASE_PENDING` ya no existe: ningun archivo de pruebas (salvo este, que lo nombra) lo define ni lo usa.
    `files` es una lista de (nombre, texto)."""
    return ["%s: todavia usa o define RELEASE_PENDING (T10 lo retiro)" % name for name, text in files if SCAFFOLD_RX.search(text)]


def _test_files():
    out = []
    for path in sorted(glob.glob(os.path.join(HERE, "*.py"))):
        if os.path.basename(path) == os.path.basename(__file__):
            continue
        out.append((os.path.basename(path), read_text(path)))
    return out


def command_truth_problems():
    """La verdad del codigo: doce comandos, once subcomandos, lanzador y sl_cli iguales; el andamio retirado."""
    out = []
    if len(COMMANDS) != 13:
        out.append("build_commands.COMMANDS tiene %d comandos, no trece" % len(COMMANDS))
    if len(SUBCOMMANDS) != 12:
        out.append("sl_cli.COMMANDS tiene %d subcomandos, no doce" % len(SUBCOMMANDS))
    if sorted(SUBCOMMANDS) != sorted(c for c in p8r.launcher.SUBCOMMANDS if c not in p8r.PLANNER_PENDING):
        out.append("sl_cli.COMMANDS y launcher.SUBCOMMANDS difieren")
    if set(COMMANDS) != set(SUBCOMMANDS) | {"handoff"}:
        out.append("los comandos no son los subcomandos mas handoff")
    if "release" not in COMMANDS or "release" not in SUBCOMMANDS:
        out.append("release falta en los comandos o en los subcomandos")
    for mod, name in ((p8r, "test_phase8_readme"), (p13a, "test_phase13a_docs")):
        if hasattr(mod, "RELEASE_PENDING"):
            out.append("%s todavia define RELEASE_PENDING" % name)
    if sorted(p8r.SUBCOMMANDS) != sorted(SUBCOMMANDS):
        out.append("test_phase8_readme.SUBCOMMANDS no es el conjunto de sl_cli.COMMANDS")
    if sorted(p8r.ALL_COMMANDS) != sorted(COMMANDS):
        out.append("test_phase8_readme.ALL_COMMANDS no es el conjunto de build_commands.COMMANDS")
    return out


def ask_rules_problems(readme, guide):
    """Las doce reglas de 'Limites de los comandos' siguen siendo doce (6 exactas y 6 del lanzador) y no incluyen las seis nuevas;
    las seis nuevas estan tambien en la guia."""
    exact, optional = p12v.readme_rules(readme)
    out = []
    if (len(exact), len(optional)) != (6, 6):
        out.append("las reglas de 'Limites de los comandos' son %d exactas y %d del lanzador, no 6 y 6" % (len(exact), len(optional)))
    for rule in exact + optional:
        if re.search(r"git push|gh release|git tag", rule):
            out.append("una regla nueva se colo en la lista de doce: %s" % rule)
    g = flat(guide)
    for rule in NEW_ASK_RULES:
        if rule.strip("`") not in g:
            out.append("la guia no trae la regla %s" % rule)
    return out


# --- pruebas ------------------------------------------------------------------------------------------------------------
class RealDocuments(unittest.TestCase):
    """El texto real: en rojo hasta que se escriba la documentacion de T10."""

    def test_every_target_is_documented(self):
        for t in TARGETS:
            with self.subTest(target=t.key):
                self.assertEqual(t.problems(read_text(PATHS[t.key])), [])

    def test_the_readme_index_titles_and_old_phrases(self):
        self.assertEqual(readme_global_problems(read_text(README)), [])

    def test_the_new_ask_rules_stay_out_of_the_twelve_and_are_in_the_guide(self):
        self.assertEqual(ask_rules_problems(read_text(README), read_text(GUIDE)), [])

    def test_the_scaffold_is_gone_from_every_test_file(self):
        self.assertEqual(scaffold_problems(_test_files()), [])


class CodeTruth(unittest.TestCase):
    """Lo que sale del codigo: doce comandos, once subcomandos, el andamio retirado."""

    def test_twelve_commands_eleven_subcommands_and_the_launcher_agrees(self):
        self.assertEqual(command_truth_problems(), [])

    def test_release_is_in_every_list(self):
        self.assertIn("release", bc.COMMANDS)
        self.assertIn("release", bc.HYBRID_COMMANDS)
        self.assertIn("release", sl_cli.COMMANDS)
        self.assertIn("release", p8r.launcher.SUBCOMMANDS)


class Fixtures(unittest.TestCase):
    """Los verificadores sobre muestras sinteticas: pasan hoy y prueban que cada pieza muere cuando falta."""

    def test_every_fixture_satisfies_its_target(self):
        for t in TARGETS:
            with self.subTest(target=t.key):
                self.assertEqual(t.problems(t.fixture), [])

    def test_every_piece_dies_when_its_text_is_removed(self):
        for t in TARGETS:
            for label, rx in t.table:
                with self.subTest(target=t.key, piece=label):
                    mutated = t.mutate(t.fixture, rx)
                    self.assertNotEqual(mutated, t.fixture)
                    self.assertIn(t.piece_message(label), t.problems(mutated))

    def test_every_unverified_item_dies_when_removed_or_said_as_proven(self):
        for t in TARGETS:
            for label, rx in t.unverified:
                with self.subTest(target=t.key, item=label):
                    mutated = t.mutate(t.fixture, rx)
                    self.assertIn("%s: falta (sin verificar): %s" % (t.label, label), t.problems(mutated))
                    item = bullet_of(NL.join(t.frags(t.fixture)), rx)
                    self.assertIsNotNone(item)
                    proven = t.fixture.replace(item, UNVERIFIED.sub("comprobado", item), 1)
                    self.assertNotEqual(proven, t.fixture)
                    self.assertIn("%s: no dice 'sin verificar': %s" % (t.label, label), t.problems(proven))

    def test_the_old_wording_is_caught(self):
        for t in TARGETS:
            for rx, label, sample in t.stale:
                with self.subTest(target=t.key, stale=label):
                    frag = t.frags(t.fixture)[0]
                    mutated = t.fixture.replace(frag, frag + NL + NL + sample + NL, 1)
                    self.assertNotEqual(mutated, t.fixture)
                    self.assertTrue(any("conserva texto viejo" in p for p in t.problems(mutated)), sample)

    def test_hygiene_is_checked(self):
        for t in TARGETS:
            if t.hygiene is hygiene_none or t.key in ("readme_structure",):
                continue
            frag = t.frags(t.fixture)[0]
            for extra in ("Claude Code real reinicia el historial con /clear: verificado.",
                          "C:" + chr(92) + "Users" + chr(92) + "x"):
                with self.subTest(target=t.key, extra=extra[:30]):
                    mutated = t.fixture.replace(frag, frag + NL + NL + extra + NL, 1)
                    self.assertNotEqual(t.problems(mutated), [])

    def test_a_promise_is_caught_in_the_release_sections(self):
        for key in ("readme_release", "readme_release_limits"):
            t = next(x for x in TARGETS if x.key == key)
            frag = t.frags(t.fixture)[0]
            with self.subTest(target=key):
                mutated = t.fixture.replace(frag, frag + NL + NL + "Ahorra tokens y reduce el costo en un 40 %." + NL, 1)
                self.assertNotEqual(t.problems(mutated), [])

    def test_the_history_entry_has_no_percent_sign(self):
        t = next(x for x in TARGETS if x.key == "history")
        mutated = t.fixture.replace("Sin verificar: Claude Code real.", "Avance: 94 %. Sin verificar: Claude Code real.", 1)
        self.assertNotEqual(mutated, t.fixture)
        self.assertTrue(any("porcentaje" in p for p in t.problems(mutated)))

    def test_the_history_entry_must_be_in_the_unreleased_section(self):
        t = next(x for x in TARGETS if x.key == "history")
        self.assertNotEqual(t.problems(t.fixture.replace("## [Sin publicar]", "## [Otra]", 1)), [])

    def test_the_claude_bullet_is_found_by_its_prefix(self):
        self.assertEqual(len(claude_t10_frags(FIX_CLAUDE)), 1)
        self.assertEqual(len(claude_t10_frags(FIX_CLAUDE.replace("Fase 13B, T10", "Fase 13B, T9"))), 0)

    def test_every_command_and_subcommand_row_is_required_one_by_one(self):
        """Una fila que falta en la tabla de comandos o de subcomandos se detecta (las filas salen del codigo)."""
        t = next(x for x in TARGETS if x.key == "readme_cmd")
        for c in COMMANDS:
            with self.subTest(command=c):
                mutated = t.fixture.replace("| `/sl-%s` y `/synclayer-%s` |" % (c, c), "| `x` |", 1)
                self.assertNotEqual(mutated, t.fixture)
                self.assertIn(t.piece_message("fila del comando %s" % c), t.problems(mutated))
        for c in SUBCOMMANDS:
            with self.subTest(subcommand=c):
                mutated = t.fixture.replace("| `%s` |" % c, "| `x` |", 1)
                self.assertNotEqual(mutated, t.fixture)
                self.assertIn(t.piece_message("fila del subcomando %s" % c), t.problems(mutated))

    def test_the_readme_index_check(self):
        good = ("- [%s](#release)\n- [%s](#l" % (T_RELEASE, T_RELEASE_LIMITS) + I_ACUTE + "mites-del-release)\n"
                + "## " + T_RELEASE + "\n\nx\n\n## " + T_RELEASE_LIMITS + "\n\ny\n")
        self.assertEqual(readme_index_problems(good), [])
        self.assertNotEqual(readme_index_problems(good.replace("- [%s](#release)\n" % T_RELEASE, "")), [])
        self.assertNotEqual(readme_index_problems(good + "\n## " + T_RELEASE + "\n\nz\n"), [])
        self.assertNotEqual(readme_index_problems(good.replace("## " + T_RELEASE_LIMITS, "### " + T_RELEASE_LIMITS)), [])

    def test_the_readme_global_check(self):
        good = ("- [%s](#release)\n- [%s](#l" % (T_RELEASE, T_RELEASE_LIMITS) + I_ACUTE + "mites-del-release)\n"
                + "## " + T_RELEASE + "\n\nx\n\n## " + T_RELEASE_LIMITS + "\n\ny\n")
        self.assertEqual(readme_global_problems(good), [])
        for rx, label, sample in README_GLOBAL_STALE:
            with self.subTest(stale=label):
                self.assertNotEqual(readme_global_problems(good + NL + sample + NL), [])
        # La linea de tiempo conserva su historia: la frase vieja alli no cuenta.
        timeline = "## L" + I_ACUTE + "nea de tiempo y avance" + NL + NL + README_GLOBAL_STALE[0][2] + NL
        self.assertEqual(readme_global_problems(good + NL + timeline), [])

    def test_the_scaffold_check_flags_a_definition_and_a_use(self):
        self.assertEqual(scaffold_problems([("a.py", "# el andamio se retiro\nx = 1\n")]), [])
        for bad in ('RELEASE_PENDING = ("release",)', "y = p8r.RELEASE_PENDING", "if c not in RELEASE_PENDING:",
                    "SUBCOMMANDS + RELEASE_PENDING"):
            with self.subTest(bad=bad):
                self.assertNotEqual(scaffold_problems([("a.py", bad)]), [])

    def test_the_ask_rules_check(self):
        readme = read_text(README)
        guide = read_text(GUIDE)
        self.assertEqual(ask_rules_problems(readme, guide), [])
        # una regla nueva dentro de la lista de doce, o ausente de la guia, se detecta
        self.assertNotEqual(ask_rules_problems(readme, guide.replace("*git push*", "x")), [])
        marker = p12v.README_RULES_START
        self.assertIn(marker, readme)
        self.assertNotEqual(ask_rules_problems(readme.replace(marker, marker + " `Bash(*git push*)`", 1), guide), [])


if __name__ == "__main__":
    unittest.main()
