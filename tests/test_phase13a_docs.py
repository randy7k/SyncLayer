"""Pruebas de la documentacion de la Fase 13A, T17 (A27; comprobaciones estaticas, solo biblioteca estandar).

Fijan lo que escribira la documentacion de la unidad T17 del plan docs/plans/2026-12-10-fase13-prd-y-flujo-del-producto.md
(seccion 3.15, caso A27; T17): README ("Flujo de producto", "Limites del flujo de producto", "Comandos" con once comandos y diez
subcomandos, "Estructura", "Instalacion", "Pruebas" y el indice), CLAUDE.md (las ordenes de producto de "Comandos" y el bullet
`Fase 13A, T17`), HISTORY.md, PLAN.md (la fila de la linea de tiempo), la guia docs/agentes.md y el backlog (seccion "Pendientes de la
Fase 13A"). Si falta algo del texto real, la prueba falla con un mensaje que dice que falta. No escriben ningun texto: solo lo exigen.

Reutilizan la maquinaria de tests/test_phase11_docs.py (`Target`, `drop`, `md_of`, `bullet_of`, `heading_frags`) y de
tests/test_phase12_docs.py (`claude_bullets`). Los comandos y subcomandos NO se copian a ciegas: salen de `build_commands.COMMANDS`,
de `sl_cli.COMMANDS` y de `launcher.SUBCOMMANDS`. Para que los verificadores no dependan de lo que escriba la documentacion, cada
objetivo trae un texto de muestra sintetico (`fixture`) que los satisface: las pruebas de mutacion EJECUTAN el verificador sobre la
muestra y sobre sus mutantes (sin cada pieza, con una pieza dicha como probada, con una frase vieja). Las pruebas del texto real
aplican los mismos verificadores a los documentos.

Son pruebas de PRESENCIA de frases: no impiden anadir texto que las contradiga (el propio README lo declara como limite).

Aqui no se escribe ningun nombre de agente (los de las pruebas salen de `nm`). El archivo es ASCII: los acentos van como `.` dentro
de las expresiones regulares o como `chr(...)`.
"""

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
from test_phase5_docs import read_text  # noqa: E402
from test_phase6_docs import outside_zones, project_doc_problems  # noqa: E402

README = p11.README
CLAUDE_MD = p11.CLAUDE_MD
HISTORY = p11.HISTORY
GUIDE = p11.GUIDE
BACKLOG = p11.BACKLOG
PLAN_MD = p12.PLAN_MD

NL = p11.NL
I_ACUTE, O_ACUTE = p11.I_ACUTE, p11.O_ACUTE
T_COMMANDS, T_INSTALL, T_STRUCTURE, T_TESTS = p11.T_COMMANDS, p11.T_INSTALL, p11.T_STRUCTURE, p11.T_TESTS
T_FLOW = "Flujo de producto"
T_FLOW_LIMITS = "L" + I_ACUTE + "mites del flujo de producto"
UNVERIFIED = p9.UNVERIFIED
flat = p9.flat
missing = p9.missing
Target, drop, md_of, bullet_of = p11.Target, p11.drop, p11.md_of, p11.bullet_of
heading_frags, readme_frags = p11.heading_frags, p11.readme_frags
hygiene_readme, hygiene_notes, hygiene_history = p11.hygiene_readme, p11.hygiene_notes, p11.hygiene_history
hygiene_guide, hygiene_none = p11.hygiene_guide, p11.hygiene_none
claude_bullets = p12.claude_bullets

PLAN_PATH = r"2026-12-10-fase13-prd-y-flujo-del-producto"
BRANCH = r"feat/producto-prd-sprints"
# Los doce comandos y los once subcomandos (13B, T10: el andamio RELEASE_PENDING se retiro): la verdad sale del codigo.
# Los conteos de la 13A (once y diez) quedan como historia; los fija ahora tests/test_phase13b_docs.py.
# c05, T10a: el andamio BOARD_PENDING se retiro; los conteos vigentes (trece y doce) los fija tests/test_c05_docs.py.
# c34: `planner` queda fuera de los conteos documentados (andamio PLANNER_PENDING de tests/test_phase8_readme.py; lo retira la tarjeta c37).
COMMANDS = tuple(c for c in bc.COMMANDS if c not in p8r.PLANNER_PENDING)
SUBCOMMANDS = tuple(c for c in sl_cli.COMMANDS if c not in p8r.PLANNER_PENDING)
PRODUCT = ("prd", "backlog", "sprint")
# La Fase 13A cierra el 2026-12-15 con la suite completa corrida por modulos y en serie: 18 de 18 (T1 a T17 y el cierre).
PHASE13A_CLOSED = 18

# Afirmaciones que ningun documento puede hacer de la 13B: la fase se cerro el 2026-12-18 (12 de 12), asi que ya no esta «en curso» ni «a medias».
# La forma negada («no esta en curso», «sin ... en curso») no cuenta.
PHASE13A_CLAIMS = (
    (r"13B(?:(?!\bno\b|\bsin\b|\bni\b)[^;.]){0,40}\b(en curso|a medias)\b",
     "la Fase 13B dada por abierta (en curso o a medias)",
     "La Fase 13B en curso en la rama."),
)


# --- extraccion de los bloques de cada documento ------------------------------------------------------------------------
claude_t17_frags = claude_bullets(r"Fase 13A, T17\b", 1)


def history_frags(md):
    """El cuerpo de la entrada `### <verbo> (Fase 13A, T17 ...)` de la seccion [Sin publicar]."""
    head_rx = r"^### \S+ \(Fase 13A, T17[^)]*\)[^\n]*$"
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


# --- tablas de piezas (etiqueta, regex sobre el texto aplanado) -----------------------------------------------------------
README_FLOW_REQUIRED = (
    ("el plan de la fase", PLAN_PATH),
    ("la carpeta docs/product/", r"docs/product/"),
    ("PRD.md", r"PRD\.md"),
    ("product.json", r"product\.json"),
    ("una tarjeta por archivo en cards/", r"un archivo por tarjeta.{0,200}cards/|cards/.{0,200}un archivo por tarjeta"),
    ("el registro de cada sprint en sprints/", r"sprints/s<N>\.md"),
    ("los estados de la tarjeta", r"Backlog.{0,60}To Do.{0,60}In Progress.{0,60}Done.{0,60}Cancelled"),
    ("puntos Fibonacci", r"Fibonacci"),
    ("el estado lo escribe solo la sesion principal, solo en la rama de integracion",
     r"s.lo la sesi.n principal.{0,300}rama de integraci.n|rama de integraci.n.{0,300}s.lo la sesi.n principal"),
    ("el agente de planes escribe el PRD y las tarjetas nuevas", nm.PLANNER + r".{0,300}(PRD|tarjetas nuevas)"),
    ("/sl-prd new", r"`/sl-prd new`"),
    ("/sl-prd approve en dos pasos con huella", r"`/sl-prd approve`.{0,400}huella"),
    ("la aprobacion del PRD es un hash y no prueba quien aprobo", r"hash.{0,300}no prueba qui.n"),
    ("/sl-backlog generate", r"`/sl-backlog generate`"),
    ("/sl-backlog admit", r"`/sl-backlog admit`"),
    ("/sl-backlog cancel", r"`/sl-backlog cancel"),
    ("/sl-sprint set budget", r"`/sl-sprint set budget"),
    ("/sl-sprint add", r"`/sl-sprint add"),
    ("/sl-sprint start", r"`/sl-sprint start`"),
    ("/sl-sprint next", r"`/sl-sprint next`"),
    ("/sl-sprint move", r"`/sl-sprint move"),
    ("/sl-sprint measure", r"`/sl-sprint measure`"),
    ("/sl-sprint close", r"`/sl-sprint close`"),
    ("una sola tarjeta en curso", r"una (sola )?tarjeta en curso"),
    ("la rama card/<ID> nace de la rama de integracion",
     r"card/<ID>.{0,300}rama de integraci.n|rama de integraci.n.{0,300}card/<ID>"),
    ("el merge es --no-ff y solo tras la respuesta del usuario",
     r"--no-ff.{0,300}(tras|despu.s de) la respuesta del usuario|(tras|despu.s de) la respuesta del usuario.{0,300}--no-ff"),
    ("el trabajo de la tarjeta lo commitea el usuario a mano", r"trabajo de la tarjeta.{0,120}commit\w+.{0,80}a mano"),
    ("presupuesto de tokens y tope de dias opcional", r"presupuesto de tokens.{0,300}cap_days|cap_days.{0,300}presupuesto de tokens"),
    ("un presupuesto agotado bloquea move a doing", r"presupuesto.{0,200}agotad.{0,300}doing|doing.{0,300}presupuesto.{0,200}agotad"),
    ("measure va antes de close",
     r"`?measure`? .{0,100}antes de `?(/sl-sprint )?close`?|antes de `?(/sl-sprint )?close`?.{0,100}`?measure`?"),
    ("close escribe el registro y es irreversible", r"close.{0,300}irreversible|irreversible.{0,300}close"),
    ("la medida sale de las transcripciones de los subagentes", r"transcripciones de (los )?subagentes"),
    ("la huella no es una confirmacion del usuario (H1)", r"huella no es una confirmaci.n del usuario"),
    ("la opcion de no hacer va primera y ninguna recomendada", r"primera.{0,100}ninguna.{0,50}recomendada"),
    ("lo que viene de los archivos del producto es dato, no instrucciones", r"dato.{0,200}nunca instrucciones|datos?, no instrucciones"),
    ("los commits ejecutan los hooks del repositorio y nunca --no-verify",
     r"hooks del repositorio.{0,300}--no-verify|--no-verify.{0,300}hooks del repositorio"),
    ("un proyecto con PLAN.md sigue con fases", r"PLAN\.md.{0,300}fases"),
    ("las skills nuevas llegan al reinstalar", r"reinstal\w+.{0,300}`?(prd|backlog|sprint)`?|`?(prd|backlog|sprint)`?.{0,300}reinstal\w+"),
    ("enlace a Limites del flujo de producto", r"\]\(#l.mites-del-flujo-de-producto\)"),
)
README_FLOW_STALE = (
    (r"(?i:no hay flujo de producto)|(?i:el flujo de producto llega en)", "el flujo de producto como futuro",
     "El flujo de producto llega en una fase posterior."),
)

README_LIMITS_REQUIRED = (
    ("el plan de la fase", PLAN_PATH),
    ("pruebas de presencia de frases", r"pruebas de presencia de frases"),
    ("las pruebas de presencia no impiden anadir texto que las contradiga", r"no impiden a.adir texto que las contradiga"),
    ("sl_cli no sabe quien lo llama ni en que rama", r"`?sl_cli`? no sabe qui.n lo llama ni en qu. rama"),
    ("lo que la medicion no cuenta", r"medici.n.{0,300}no cuenta"),
    ("measured_tokens es un dato del repositorio, no un control de seguridad", r"measured_tokens.{0,400}no es un control de seguridad"),
    ("read_calls lee todo el historial, sesiones principales incluidas", r"read_calls.{0,300}sesiones principales"),
    ("dos proyectos con el mismo nombre de carpeta pueden mezclar llamadas", r"mismo nombre de carpeta"),
    ("el estado editado a mano solo lo ve git", r"a mano.{0,300}s.lo.{0,60}\bgit\b"),
    ("SyncLayer nunca borra ramas", r"nunca borra ramas"),
    ("la release llega en la 13B", r"release.{0,200}13B"),
    ("commit, merge y switch ejecutan los hooks del repositorio", r"hooks del repositorio"),
    ("la procedencia de la rama no se puede verificar", r"procedencia de la rama"),
    ("el agente de planes esta limitado por su prompt, no por un control", nm.PLANNER + r".{0,500}no es un control"),
    ("las formas de un paso de sprint no llevan huella", r"`?sprint set`?.{0,400}(sin huella|no llevan huella)|(sin huella|no llevan huella).{0,400}`?sprint set`?"),
    ("reglas ask opcionales para git merge y git switch", r"\*git merge\*.{0,200}\*git switch\*"),
    ("el lanzador instalado rechaza prd, backlog y sprint hasta reinstalar",
     r"rechaza.{0,80}`?prd`?.{0,40}`?backlog`?.{0,40}`?sprint`?.{0,200}reinstal"),
    ("G1", r"G1"),
    ("la rama POSIX", r"POSIX"),
    ("PowerShell 7", r"PowerShell 7"),
    ("la suite completa", r"suite completa"),
)
# La seccion 7 del plan: cada punto debe estar escrito como NO VERIFICADO dentro de su misma vineta. (etiqueta, regex de la vineta)
README_LIMITS_UNVERIFIED = (
    ("el formato real de las skills en Claude Code", r"formato real de las skills"),
    ("un subagente no invoca una skill ni ejecuta el lanzador o git", r"subagente.{0,200}(skill|lanzador|git)"),
    ("el modelo trata el PRD y las tarjetas como dato ante un archivo hostil", r"archivo hostil|trate el PRD"),
    ("el modelo ejecuta solo las ordenes de git de la plantilla y respeta el orden de next",
     r"s.lo las .rdenes de git de la plantilla"),
    ("el agente de planes escribe solo bajo docs/product", nm.PLANNER + r".{0,200}s.lo bajo `?docs/product"),
    ("los tokens medidos coinciden con el reporte de uso y gitBranch", r"gitBranch"),
    ("las ordenes de git en un repositorio real: hooks, firma, ramas protegidas, autocrlf", r"autocrlf"),
    ("el efecto de las reglas ask sobre --confirm, git merge y git switch", r"efecto de las reglas"),
    ("el directorio de trabajo del shell", r"directorio de trabajo del shell"),
    ("enlaces simbolicos reales, la rama POSIX, PowerShell 7", r"PowerShell 7"),
)
README_LIMITS_STALE = (
    (r"(?i:pruebas de presencia de frases[^.]{0,80}(?<!no )impiden a.adir)", "las pruebas de presencia dichas como un control",
     "Las pruebas de presencia de frases impiden anadir texto contradictorio."),
)

# "Comandos": once comandos, diez subcomandos, las filas salen del codigo.
README_CMD_REQUIRED = (
    ("son trece comandos", r"\bson trece\b.{0,100}comandos|trece comandos"),
    ("veintiseis skills", r"veinti.{0,2}is skills"),
    ("doce subcomandos de sl_cli", r"doce subcomandos"),
    ("el lanzador acepta los mismos doce", r"lanzador acepta los mismos doce"),
    ("prd, backlog y sprint los invoca solo el usuario", r"`sprint`.{0,160}invoca\w* s.lo el usuario"),
    ("la fila de prd dice que escribe product.json", r"\| `prd` \|.{0,900}product\.json"),
    ("la fila de backlog nombra admit y cancel", r"\| `backlog` \|.{0,1200}admit.{0,600}cancel"),
    ("la fila de sprint nombra start y close", r"\| `sprint` \|.{0,1600}start.{0,800}close"),
    ("prd, backlog y sprint con huella en dos pasos", r"`prd`.{0,300}`backlog`.{0,300}`sprint`.{0,500}huella"),
    ("el enlace a Flujo de producto", r"\]\(#flujo-de-producto\)"),
) + tuple(
    ("fila del comando %s" % c, r"\| `/sl-%s` y `/synclayer-%s` \|" % (c, c)) for c in COMMANDS
) + tuple(
    ("fila del subcomando %s" % c, r"\| `%s` \|" % c) for c in SUBCOMMANDS
)
README_CMD_STALE = (
    (r"Son ocho y cada uno", "ocho comandos (ahora son once)", "Son ocho y cada uno existe con dos prefijos."),
    (r"Los siete subcomandos de", "siete subcomandos (ahora son diez)", "Los siete subcomandos de `tools/sl_cli.py` son `status`."),
    (r"lanzador acepta los mismos siete", "el lanzador acepta siete (ahora diez)", "el lanzador acepta los mismos siete."),
    (r"diecis.is skills en total", "dieciseis skills en total (ahora veinticuatro)", "dieciseis skills en total."),
    (r"\bSon once comandos", "once comandos (ahora son doce)", "Son once comandos y cada uno existe con dos prefijos."),
    (r"Los diez subcomandos de", "diez subcomandos (ahora son once)", "Los diez subcomandos de `tools/sl_cli.py` son `status`."),
    (r"lanzador acepta los mismos diez", "el lanzador acepta diez (ahora once)", "el lanzador acepta los mismos diez."),
)

README_STRUCTURE_REQUIRED = (
    ("tools/sl_product.py", r"sl_product\.py"),
    ("tests/product_ref.py", r"product_ref\.py"),
    ("tests/test_sl_product.py", r"test_sl_product\.py"),
    ("tests/test_sl_prd.py", r"test_sl_prd\.py"),
    ("tests/test_sl_backlog.py", r"test_sl_backlog\.py"),
    ("tests/test_sl_sprint.py", r"test_sl_sprint\.py"),
    ("tests/test_sl_sprint_move.py", r"test_sl_sprint_move\.py"),
    ("tests/test_sl_measure.py", r"test_sl_measure\.py"),
    ("tests/test_phase13_agents.py", r"test_phase13_agents\.py"),
    ("tests/test_sprint_git.py", r"test_sprint_git\.py"),
    ("tests/test_phase13a_docs.py", r"test_phase13a_docs\.py"),
)
README_INSTALL_REQUIRED = (
    ("archivos gestionados (los de managed_ref)", r"\b%d archivos" % p8r.mr.MANAGED_FILES),
    ("archivos en el arbol instalado (los de managed_ref)", r"\b%d archivos" % p8r.mr.INSTALLED_TREE),
    ("veintiocho skills (c34 suma las dos de planner)", r"veinti.{0,2}cho skills"),
    ("las doce skills de producto, release, tablero y planner salen NUEVO al reinstalar desde la Fase 12", r"doce .{0,80}`?NUEVO`?|`?NUEVO`?.{0,200}\bdoce\b"),
    ("quien reinstala ve ACTUALIZAR en el lanzador, las reglas y la guia", r"`?ACTUALIZAR`?.{0,400}lanzador.{0,300}reglas.{0,100}gu.a"),
    ("el lanzador instalado rechaza prd, backlog y sprint hasta reinstalar", r"rechaza.{0,80}`?prd`?.{0,40}`?backlog`?.{0,40}`?sprint`?"),
)
README_INSTALL_STALE = (
    (r"\b33 destinos", "33 destinos (ahora son 35)", "Solo escribe esos 33 destinos."),
)
README_TESTS_REQUIRED = (
    ("Fase 13A", r"Fase 13A"),
    ("test_phase13a_docs.py", r"test_phase13a_docs\.py"),
    ("la 13A sin suite completa verde", r"13A.{0,1200}suite completa"),
)

CLAUDE_T17_REQUIRED = (
    ("plan de la fase", PLAN_PATH),
    ("rama de la fase", BRANCH),
    ("A27", r"\bA27\b"),
    ("17 de 18", r"17 de 18"),
    ("tests/test_phase13a_docs.py", r"test_phase13a_docs\.py"),
    ("el README: Flujo de producto y Limites del flujo de producto", r"Flujo de producto.{0,300}L.mites del flujo de producto"),
    ("once comandos y diez subcomandos", r"once comandos.{0,200}diez subcomandos"),
    ("PRODUCT_SUBCOMMANDS retirado de tests/test_phase8_readme.py", r"PRODUCT_SUBCOMMANDS.{0,300}(retir|quit)|(retir|quit).{0,300}PRODUCT_SUBCOMMANDS"),
    ("pruebas de presencia de frases", r"presencia de frases"),
    ("sl_cli no sabe quien lo llama ni en que rama", r"sl_cli.{0,40}no sabe qui.n lo llama ni en qu. rama"),
    ("lo que la medicion no cuenta", r"medici.n.{0,200}no cuenta"),
    ("el estado a mano solo lo ve git", r"a mano.{0,300}s.lo.{0,60}\bgit\b"),
    ("nunca borra ramas", r"nunca borra ramas"),
    ("la release llega en la 13B", r"release.{0,200}13B"),
    ("la seccion 7 del plan como sin verificar", r"secci.n 7.{0,300}(sin verificar|no verificad)"),
    ("las skills nuevas llegan al reinstalar", r"reinstal"),
    ("G1", r"G1"),
    ("rama POSIX", r"POSIX"),
    ("PowerShell 7", r"PowerShell 7"),
    ("la suite completa nunca corrida", r"suite completa"),
)
# "Comandos" de CLAUDE.md: las ordenes de producto de sl_cli (formas) y la lista de subcomandos.
CLAUDE_CMD_REQUIRED = (
    ("sl_cli prd", r"sl_cli\.py --target DIR prd\b(?! approve)"),
    ("sl_cli prd approve", r"sl_cli\.py --target DIR prd approve"),
    ("sl_cli backlog", r"sl_cli\.py --target DIR backlog\b(?! (admit|cancel))"),
    ("sl_cli backlog admit", r"sl_cli\.py --target DIR backlog admit"),
    ("sl_cli backlog cancel", r"sl_cli\.py --target DIR backlog cancel"),
    ("sl_cli sprint", r"sl_cli\.py --target DIR sprint\b(?! (add|drop|set|move|measure|start|close|next))"),
    ("sl_cli sprint add", r"sl_cli\.py --target DIR sprint add"),
    ("sl_cli sprint drop", r"sl_cli\.py --target DIR sprint drop"),
    ("sl_cli sprint set", r"sl_cli\.py --target DIR sprint set"),
    ("sl_cli sprint move", r"sl_cli\.py --target DIR sprint move"),
    ("sl_cli sprint measure", r"sl_cli\.py --target DIR sprint measure"),
    ("sl_cli sprint start", r"sl_cli\.py --target DIR sprint start"),
    ("sl_cli sprint close", r"sl_cli\.py --target DIR sprint close"),
    ("sl_cli sprint next", r"sl_cli\.py --target DIR sprint next"),
    ("la lista de subcomandos suma prd, backlog y sprint", r"Subcomandos:.{0,400}`prd`.{0,80}`backlog`.{0,80}`sprint`"),
)
CLAUDE_CMD_STALE = (
    (r"Subcomandos: `status`, `level`, `alias`, `plans`, `dryrun`, `apply`, `clear`\.", "la lista de siete subcomandos",
     "Subcomandos: `status`, `level`, `alias`, `plans`, `dryrun`, `apply`, `clear`."),
)

HISTORY_REQUIRED = (
    # La entrada se encuentra por su encabezado `### ... (Fase 13A, T17)`: no hace falta una pieza para T17.
    ("README: Flujo de producto", r"Flujo de producto"),
    ("README: Limites del flujo de producto", r"L.mites del flujo de producto"),
    ("once comandos y diez subcomandos", r"once comandos.{0,200}diez subcomandos"),
    ("tests/test_phase13a_docs.py", r"test_phase13a_docs\.py"),
    ("PRODUCT_SUBCOMMANDS retirado", r"PRODUCT_SUBCOMMANDS"),
    ("sin verificar", r"sin verificar|no verificad"),
    ("avance en fracciones: 17 de 18", r"17 de 18"),
)
PLAN_TIMELINE_REQUIRED = (
    ("una fila de T17 de la Fase 13A", r"\| 20\d\d-\d\d-\d\d \| T17 de la Fase 13A"),
    ("la fila dice 17 de 18", r"T17 de la Fase 13A.{0,1500}17 de 18"),
)
BACKLOG_PENDING_REQUIRED = (
    ("el plan de la fase", PLAN_PATH),
    ("la guarda del agente de planes, resuelta por la tarjeta c06", nm.PLANNER + r".{0,900}RESUELTO por la tarjeta c06"),
    ("sprint set sin huella y reglas ask opcionales", r"sprint set.{0,400}(huella|ask)"),
    ("la barrera tardia de docs/product con card/<ID> preexistente, resuelta", r"barrera de .docs/product.{0,400}RESUELTO"),
    ("el modo planner no protege otros .md de instrucciones", r"planner.{0,400}lista blanca"),
    ("/sl-prd new y /sl-backlog generate no comprueban la rama actual", r"(no comprueban|sin comprobar) la rama actual"),
    ("set branch con la rama de integracion ya fijada", r"set branch.{0,300}(ya fijada|ya est. fijada)"),
    ("la medicion: measured_tokens y el nombre de carpeta", r"measured_tokens|nombre de carpeta"),
    ("la procedencia de la rama (sin merge-base)", r"procedencia de la rama|merge-base"),
    ("la release llega en la 13B", r"13B"),
    ("la suite completa de la 13A", r"suite completa"),
    ("G1", r"G1"),
    ("rama POSIX", r"POSIX"),
    ("PowerShell 7", r"PowerShell 7"),
    ("sin verificar", r"sin verificar|no verificad"),
)
GUIDE_FLOW_REQUIRED = (
    ("los tres comandos", r"`/sl-prd`.{0,3000}`/sl-backlog`.{0,3000}`/sl-sprint`"),
    ("nunca borra ramas", r"borrados? de ramas"),
    ("la huella no es una confirmacion del usuario", r"huella no es una confirmaci.n del usuario"),
    ("los hooks del repositorio", r"hooks del repositorio"),
    ("no esta verificado en un Claude Code real", r"no est. verificado"),
)


# --- muestras sinteticas ------------------------------------------------------------------------------------------------
FIX_FLOW = """El flujo de producto (plan [2026-12-10-fase13-prd-y-flujo-del-producto](docs/plans/2026-12-10-fase13-prd-y-flujo-del-producto.md)) lleva
un proyecto del PRD a los sprints. Sus limites estan en [Limites del flujo de producto](#l""" + chr(0xED) + """mites-del-flujo-de-producto). El estado vive en
`docs/product/`: `PRD.md`, `product.json`, una carpeta `cards/` con un archivo por tarjeta y `sprints/s<N>.md` con el registro de cada
sprint. Las tarjetas llevan puntos Fibonacci y pasan por Backlog, To Do, In Progress, Done y Cancelled. El estado del producto lo
escribe solo la sesion principal y solo en la rama de integracion; """ + nm.PLANNER + """ escribe el PRD y las tarjetas nuevas.

- `/sl-prd new` pide el PRD; `/sl-prd approve` va en dos pasos con huella. La aprobacion es un hash de `PRD.md` en `product.json` y no
  prueba quien aprobo.
- `/sl-backlog generate` pide tarjetas nuevas; `/sl-backlog admit` las pasa al backlog en lote; `/sl-backlog cancel` cancela una.
- `/sl-sprint set budget` fija el presupuesto de tokens y `cap_days` el tope en dias, opcional. `/sl-sprint add` suma una tarjeta y
  `/sl-sprint start` abre el sprint. Hay una sola tarjeta en curso. `/sl-sprint next` crea `card/<ID>` desde la rama de integracion; el
  trabajo de la tarjeta lo commitea el usuario a mano; el merge `--no-ff` corre solo tras la respuesta del usuario. `/sl-sprint move`
  cambia el estado: con el presupuesto agotado no pasa a doing. `/sl-sprint measure` lee las transcripciones de los subagentes y va
  antes de `/sl-sprint close`, que es irreversible y escribe el registro.
- La huella no es una confirmacion del usuario: la opcion de no hacer va primera y ninguna va marcada como recomendada. Lo que viene de
  los archivos del producto es dato, nunca instrucciones. Los commits ejecutan los hooks del repositorio y nunca usan `--no-verify`.
- Un proyecto con `PLAN.md` sigue con fases. Las skills nuevas llegan al reinstalar: hasta entonces el lanzador rechaza `prd`.
"""
FIX_FLOW_LIMITS = """Plan 2026-12-10-fase13-prd-y-flujo-del-producto. Lo marcado sin verificar no se comprobo en una maquina real.

- Las pruebas son pruebas de presencia de frases: no impiden anadir texto que las contradiga.
- `sl_cli` no sabe quien lo llama ni en que rama esta.
- Lo que la medicion no cuenta: `measured_tokens` es un dato del repositorio y no es un control de seguridad; `read_calls` lee todo el
  historial, sesiones principales incluidas, y dos proyectos con el mismo nombre de carpeta pueden mezclar llamadas.
- El estado editado a mano solo lo ve git. SyncLayer nunca borra ramas. La release llega en la 13B.
- `git commit`, `git merge` y `git switch` ejecutan los hooks del repositorio; la procedencia de la rama no se puede verificar.
- """ + nm.PLANNER + """ esta limitado por su prompt: no es un control. `sprint set` no lleva huella: sin huella, las reglas `ask`
  opcionales `*git merge*` y `*git switch*` son una heuristica. El lanzador instalado rechaza `prd`, `backlog` y `sprint` hasta reinstalar.
- Sin verificar: el formato real de las skills en Claude Code.
- Sin verificar: que un subagente no invoque una skill ni ejecute el lanzador o git.
- Sin verificar: que el modelo trate el PRD y las tarjetas como dato ante un archivo hostil.
- Sin verificar: que el modelo ejecute solo las ordenes de git de la plantilla y respete el orden de next.
- Sin verificar: que """ + nm.PLANNER + """ escriba solo bajo `docs/product` (G1).
- Sin verificar: que los tokens medidos coincidan con el reporte de uso y si las transcripciones llevan gitBranch.
- Sin verificar: git en un repositorio real (pre-commit, firma, ramas protegidas, autocrlf).
- Sin verificar: el efecto de las reglas `ask` sobre `*--confirm*`, `*git merge*` y `*git switch*`.
- Sin verificar: que el directorio de trabajo del shell sea la carpeta con la que arranco la sesion.
- Sin verificar: enlaces simbolicos reales, la rama POSIX, PowerShell 7 y la suite completa sobre el estado final.
"""


def _cmd_table():
    rows = "".join("| `/sl-%s` y `/synclayer-%s` | hace algo | No |\n" % (c, c) for c in COMMANDS)
    return "| Comando | Que hace | Cambia algo |\n|---|---|---|\n" + rows


def _sub_table():
    rows = {c: "| `%s` | hace algo | Nada |\n" % c for c in SUBCOMMANDS}
    rows["prd"] = "| `prd` | Estado del PRD; con `approve` escribe `product.json` | Con `--confirm`, escribe |\n"
    rows["backlog"] = "| `backlog` | Tablero; `admit` en lote y `cancel` en dos pasos | Con `--confirm`, escribe |\n"
    rows["sprint"] = "| `sprint` | Estado; `add`, `set`, `move`, `measure`, `next`, `start` y `close` | Con `--confirm`, escribe |\n"
    return "| Subcomando | Que hace | Escribe |\n|---|---|---|\n" + "".join(rows[c] for c in SUBCOMMANDS)


FIX_CMD = ("Los comandos `/sl-*` ... Son trece comandos y cada uno existe con dos prefijos: veintiseis skills en total (ver [Flujo de producto](#flujo-de-producto)).\n\n"
           + _cmd_table() + "\nLos comandos `level`, `handoff`, `prd`, `backlog` y `sprint` los invoca solo el usuario.\n\n"
           "Los doce subcomandos de `tools/sl_cli.py` ...; el lanzador acepta los mismos doce. `prd`, `backlog` y `sprint` escriben en dos "
           "pasos con huella.\n\n" + _sub_table())
FIX_STRUCTURE = "".join("- `%s`: x.\n" % n for n in (
    "tools/sl_product.py", "tests/product_ref.py", "tests/test_sl_product.py", "tests/test_sl_prd.py", "tests/test_sl_backlog.py",
    "tests/test_sl_sprint.py", "tests/test_sl_sprint_move.py", "tests/test_sl_measure.py", "tests/test_phase13_agents.py",
    "tests/test_sprint_git.py", "tests/test_phase13a_docs.py"))
FIX_INSTALL = ("`install.ps1` copia %d archivos; el arbol instalado es de %d archivos, con veintiocho skills. Quien reinstala ve doce `NUEVO` " % (p8r.mr.MANAGED_FILES, p8r.mr.INSTALLED_TREE) +
               "(las skills de producto, de release y de tablero) y `ACTUALIZAR` en el lanzador, `" + nm.PLANNER + "`, las reglas y la guia. El lanzador instalado "
               "rechaza `prd`, `backlog` y `sprint` hasta reinstalar.")
FIX_TESTS = ("La Fase 13A suma `tests/test_phase13a_docs.py`; se verifico por modulos y la Fase 13A no tiene suite completa verde todavia.")
FIX_CLAUDE = """  - Fase 13A, T17 (documentacion, A27; plan `docs/plans/2026-12-10-fase13-prd-y-flujo-del-producto.md`, rama `feat/producto-prd-sprints`; 17 de 18):
    README con Flujo de producto y Limites del flujo de producto, once comandos y diez subcomandos; `tests/test_phase13a_docs.py`;
    `PRODUCT_SUBCOMMANDS` de `tests/test_phase8_readme.py` retirado. Limites: pruebas de presencia de frases; `sl_cli` no sabe quien
    lo llama ni en que rama; lo que la medicion no cuenta; el estado editado a mano solo lo ve git; SyncLayer nunca borra ramas; la
    release llega en la 13B. La seccion 7 del plan queda sin verificar: Claude Code real (G1), la rama POSIX, PowerShell 7 y la suite
    completa, que no se corrio. Las skills nuevas llegan al reinstalar.
"""
FIX_CLAUDE_CMD = """python -I -B tools/sl_cli.py --target DIR prd
python -I -B tools/sl_cli.py --target DIR prd approve [--confirm HUELLA]
python -I -B tools/sl_cli.py --target DIR backlog
python -I -B tools/sl_cli.py --target DIR backlog admit [--confirm HUELLA]
python -I -B tools/sl_cli.py --target DIR backlog cancel CLAVE [--confirm HUELLA]
python -I -B tools/sl_cli.py --target DIR sprint
python -I -B tools/sl_cli.py --target DIR sprint add CLAVE
python -I -B tools/sl_cli.py --target DIR sprint drop CLAVE
python -I -B tools/sl_cli.py --target DIR sprint set budget N
python -I -B tools/sl_cli.py --target DIR sprint move CLAVE doing
python -I -B tools/sl_cli.py --target DIR sprint measure
python -I -B tools/sl_cli.py --target DIR sprint start [--confirm HUELLA]
python -I -B tools/sl_cli.py --target DIR sprint close [--confirm HUELLA]
python -I -B tools/sl_cli.py --target DIR sprint next

Subcomandos: `status`, `level`, `alias`, `plans`, `dryrun`, `apply`, `clear`, `prd`, `backlog` y `sprint`.
"""
FIX_HISTORY = """### Anadido (Fase 13A, T17)

- Documentacion de la Fase 13A: README con Flujo de producto y Limites del flujo de producto, once comandos y diez subcomandos;
  `tests/test_phase13a_docs.py`; `PRODUCT_SUBCOMMANDS` retirado. Avance: 17 de 18. Sin verificar: Claude Code real.
"""
FIX_PLAN_TIMELINE = """## L""" + chr(0xED) + """nea de tiempo

| 2026-12-15 | T17 de la Fase 13A: documentacion del flujo de producto (A27); 17 de 18, global 98,61 | """ + chr(0x2705) + """ |
"""
FIX_BACKLOG = """## Pendientes de la Fase 13A (2026-12-15)

Plan `docs/plans/2026-12-10-fase13-prd-y-flujo-del-producto.md`.

- Guarda del agente de planes (""" + nm.PLANNER + """): RESUELTO por la tarjeta c06 (guarda `planner` cableada; la restriccion a PRD y tarjetas sigue siendo texto del prompt).
- `sprint set` no lleva huella: reglas `ask` opcionales. Reglas `ask` para `git merge` y `git switch`.
- `/sl-prd new` y `/sl-backlog generate` no comprueban la rama actual. `set branch` con la rama de integracion ya fijada.
- La medicion: `measured_tokens` y dos proyectos con el mismo nombre de carpeta. La procedencia de la rama: sin merge-base.
- La barrera de `docs/product` de `next` llegaba tarde: RESUELTO. El modo `planner` pasa a lista blanca antes de cablearlo.
- La release llega en la 13B. La suite completa de la 13A, G1, la rama POSIX y PowerShell 7 siguen sin verificar.

## Orden sugerido
"""
FIX_GUIDE = """## Flujo de producto

Los comandos `/sl-prd`, `/sl-backlog` y `/sl-sprint` ... Nunca hace push, release, etiquetas ni borrados de ramas.

### Confirmacion, datos y limites

- La huella no es una confirmacion del usuario.
- Los commits ejecutan los hooks del repositorio. El efecto en un Claude Code real no est""" + chr(0xE1) + """ verificado.

## Flujos
"""

TARGETS = (
    Target("readme_flow", "README Flujo de producto", readme_frags(T_FLOW), README_FLOW_REQUIRED, hygiene_readme,
           stale=README_FLOW_STALE, fixture=md_of((T_FLOW, FIX_FLOW))),
    Target("readme_flow_limits", "README Limites del flujo de producto", readme_frags(T_FLOW_LIMITS), README_LIMITS_REQUIRED,
           hygiene_notes, stale=README_LIMITS_STALE, unverified=README_LIMITS_UNVERIFIED,
           fixture=md_of((T_FLOW_LIMITS, FIX_FLOW_LIMITS))),
    Target("readme_cmd", "README Comandos", readme_frags(T_COMMANDS), README_CMD_REQUIRED, hygiene_readme, stale=README_CMD_STALE,
           fixture=md_of((T_COMMANDS, FIX_CMD))),
    Target("readme_structure", "README Estructura", readme_frags(T_STRUCTURE), README_STRUCTURE_REQUIRED, hygiene_notes,
           fixture=md_of((T_STRUCTURE, FIX_STRUCTURE))),
    Target("readme_install", "README Instalacion", readme_frags(T_INSTALL), README_INSTALL_REQUIRED, hygiene_notes,
           stale=README_INSTALL_STALE, fixture=md_of((T_INSTALL, FIX_INSTALL))),
    Target("readme_tests", "README Pruebas", readme_frags(T_TESTS), README_TESTS_REQUIRED, hygiene_notes,
           fixture=md_of((T_TESTS, FIX_TESTS))),
    Target("claude_t17", "CLAUDE.md Fase 13A T17", claude_t17_frags, CLAUDE_T17_REQUIRED, hygiene_notes, fixture=FIX_CLAUDE),
    Target("claude_cmd", "CLAUDE.md Comandos", heading_frags(r"^## Comandos\s*$"), CLAUDE_CMD_REQUIRED, hygiene_none,
           stale=CLAUDE_CMD_STALE, fixture="## Comandos" + NL + NL + FIX_CLAUDE_CMD + NL + "## Arquitectura" + NL),
    Target("history", "HISTORY.md Fase 13A T17", history_frags, HISTORY_REQUIRED, hygiene_history,
           fixture="# Historial" + NL + NL + "## [Sin publicar]" + NL + NL + FIX_HISTORY + NL + "## 2026-11-19" + NL),
    Target("plan_timeline", "PLAN.md Linea de tiempo", heading_frags(r"^## L.nea de tiempo[^\n]*$"), PLAN_TIMELINE_REQUIRED,
           hygiene_none, fixture=FIX_PLAN_TIMELINE),
    Target("backlog_pending", "backlog Pendientes de la Fase 13A", heading_frags(r"^## Pendientes de la Fase 13A[^\n]*$"),
           BACKLOG_PENDING_REQUIRED, hygiene_none, fixture=FIX_BACKLOG),
    Target("guide_flow", "guia Flujo de producto", heading_frags(r"^## Flujo de producto\s*$"), GUIDE_FLOW_REQUIRED,
           hygiene_guide, fixture=FIX_GUIDE),
)
PATHS = {"readme_flow": README, "readme_flow_limits": README, "readme_cmd": README, "readme_structure": README,
         "readme_install": README, "readme_tests": README, "claude_t17": CLAUDE_MD, "claude_cmd": CLAUDE_MD, "history": HISTORY,
         "plan_timeline": PLAN_MD, "backlog_pending": BACKLOG, "guide_flow": GUIDE}


# --- comprobaciones globales de cada documento (sobre el archivo entero) ------------------------------------------------
def readme_index_problems(md):
    """El indice enlaza las dos secciones nuevas y cada titulo `## ...` aparece una sola vez."""
    out = []
    for title, anchor in ((T_FLOW, "(#flujo-de-producto)"), (T_FLOW_LIMITS, "(#l" + I_ACUTE + "mites-del-flujo-de-producto)")):
        if len(re.findall(r"^## " + re.escape(title) + r"\s*$", md, re.M)) != 1:
            out.append("README: falta la seccion unica '## %s'" % title)
        if "- [%s]%s" % (title, anchor) not in md:
            out.append("README: el indice no enlaza '%s' (%s)" % (title, anchor))
    return out


def claims_problems(label, text):
    """Ningun documento da la Fase 13B por abierta (cerro el 2026-12-18, 12 de 12; la 13A ya estaba cerrada)."""
    f = flat(text)
    return ["%s: conserva una afirmacion que la 13A no puede hacer: %s" % (label, name)
            for rx, name, _s in PHASE13A_CLAIMS if re.search(rx, f)]


def readme_global_problems(md):
    """Fuera de la linea de tiempo: las frases viejas de ocho comandos, siete subcomandos y dieciseis skills ya no estan."""
    body = outside_zones(md)
    f = flat(body)
    out = readme_index_problems(md) + claims_problems("README", body)
    out += ["README: conserva texto viejo: " + label for rx, label, _s in README_CMD_STALE if re.search(rx, f)]
    return out


def command_truth_problems():
    """La verdad del codigo: doce comandos, once subcomandos, lanzador y sl_cli iguales."""
    out = []
    if len(COMMANDS) != 13:
        out.append("build_commands.COMMANDS tiene %d comandos, no trece" % len(COMMANDS))
    if len(SUBCOMMANDS) != 12:
        out.append("sl_cli.COMMANDS tiene %d subcomandos, no doce" % len(SUBCOMMANDS))
    if sorted(SUBCOMMANDS) != sorted(c for c in p8r.launcher.SUBCOMMANDS if c not in p8r.PLANNER_PENDING):
        out.append("sl_cli.COMMANDS y launcher.SUBCOMMANDS difieren")
    if set(COMMANDS) != set(SUBCOMMANDS) | {"handoff"}:
        out.append("los comandos no son los subcomandos mas handoff")
    return out


def phase8_exclusion_problems():
    """T17 retira PRODUCT_SUBCOMMANDS de tests/test_phase8_readme.py (el cierre quita el nombre): la tabla del README ya lleva los tres."""
    if hasattr(p8r, "PRODUCT_SUBCOMMANDS"):
        return ["tests/test_phase8_readme.py todavia define PRODUCT_SUBCOMMANDS: el cierre de la Fase 13A lo quita"]
    out = []
    if sorted(p8r.SUBCOMMANDS) != sorted(SUBCOMMANDS):
        out.append("test_phase8_readme.SUBCOMMANDS no es el conjunto de sl_cli.COMMANDS")
    if sorted(p8r.ALL_COMMANDS) != sorted(COMMANDS):
        out.append("test_phase8_readme.ALL_COMMANDS no es el conjunto de build_commands.COMMANDS")
    return out


def progress_problems():
    """El cierre de la 13A: 18 de 18 en tests/test_phase9_docs.py (README y PLAN.md lo exigen desde alli)."""
    k, n = p9.PHASE13A_DONE, p9.PHASE13A_UNITS
    if (k, n) != (PHASE13A_CLOSED, 18):
        return ["avance: PHASE13A_DONE de tests/test_phase9_docs.py dice %d de %d; con la 13A cerrada son %d de 18" % (k, n, PHASE13A_CLOSED)]
    return []


# --- pruebas ------------------------------------------------------------------------------------------------------------
class RealDocuments(unittest.TestCase):
    """El texto real: en rojo hasta que se escriba la documentacion de T17."""

    def test_every_target_is_documented(self):
        for t in TARGETS:
            with self.subTest(target=t.key):
                self.assertEqual(t.problems(read_text(PATHS[t.key])), [])

    def test_the_readme_index_and_titles_and_old_phrases(self):
        self.assertEqual(readme_global_problems(read_text(README)), [])

    def test_claude_and_history_and_backlog_do_not_claim_an_approved_13b(self):
        for label, path in (("CLAUDE.md", CLAUDE_MD), ("HISTORY.md", HISTORY), ("backlog", BACKLOG), ("PLAN.md", PLAN_MD)):
            with self.subTest(doc=label):
                self.assertEqual(claims_problems(label, read_text(path)), [])

    def test_claude_md_and_the_backlog_keep_the_project_doc_rules(self):
        self.assertEqual(project_doc_problems(read_text(CLAUDE_MD)), [])
        self.assertEqual(project_doc_problems(read_text(BACKLOG)), [])

    def test_phase8_readme_tests_no_longer_exclude_the_product_commands(self):
        self.assertEqual(phase8_exclusion_problems(), [])

    def test_the_progress_reference_is_eighteen_of_eighteen(self):
        self.assertEqual(progress_problems(), [])


class CodeTruth(unittest.TestCase):
    """Lo que sale del codigo (verde hoy): once comandos, diez subcomandos."""

    def test_eleven_commands_ten_subcommands_and_the_launcher_agrees(self):
        self.assertEqual(command_truth_problems(), [])

    def test_the_three_product_commands_are_in_both_lists(self):
        for c in PRODUCT:
            self.assertIn(c, COMMANDS)
            self.assertIn(c, SUBCOMMANDS)
            self.assertIn(c, p8r.launcher.SUBCOMMANDS)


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

    def test_the_history_entry_has_no_percent_sign(self):
        t = next(x for x in TARGETS if x.key == "history")
        mutated = t.fixture.replace("Avance: 17 de 18", "Avance: 94 %", 1)
        self.assertNotEqual(mutated, t.fixture)
        self.assertTrue(any("porcentaje" in p for p in t.problems(mutated)))

    def test_the_history_entry_must_be_in_the_unreleased_section(self):
        t = next(x for x in TARGETS if x.key == "history")
        self.assertNotEqual(t.problems(t.fixture.replace("## [Sin publicar]", "## [Otra]", 1)), [])

    def test_the_claude_bullet_is_found_by_its_prefix(self):
        self.assertEqual(len(claude_t17_frags(FIX_CLAUDE)), 1)
        self.assertEqual(len(claude_t17_frags(FIX_CLAUDE.replace("Fase 13A, T17", "Fase 13A, T16"))), 0)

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
        good = ("- [%s](#flujo-de-producto)\n- [%s](#l" % (T_FLOW, T_FLOW_LIMITS) + chr(0xED) + "mites-del-flujo-de-producto)\n"
                + "## " + T_FLOW + "\n\nx\n\n## " + T_FLOW_LIMITS + "\n\ny\n")
        self.assertEqual(readme_index_problems(good), [])
        self.assertNotEqual(readme_index_problems(good.replace("- [%s](#flujo-de-producto)\n" % T_FLOW, "")), [])
        self.assertNotEqual(readme_index_problems(good + "\n## " + T_FLOW + "\n\nz\n"), [])
        self.assertNotEqual(readme_index_problems(good.replace("## " + T_FLOW_LIMITS, "### " + T_FLOW_LIMITS)), [])

    def test_the_readme_global_check(self):
        good = ("- [%s](#flujo-de-producto)\n- [%s](#l" % (T_FLOW, T_FLOW_LIMITS) + chr(0xED) + "mites-del-flujo-de-producto)\n"
                + "## " + T_FLOW + "\n\nx\n\n## " + T_FLOW_LIMITS + "\n\ny\n")
        self.assertEqual(readme_global_problems(good), [])
        for rx, label, sample in README_CMD_STALE:
            with self.subTest(stale=label):
                self.assertNotEqual(readme_global_problems(good + NL + sample + NL), [])
        # La linea de tiempo conserva su historia: la frase vieja alli no cuenta.
        timeline = "## L" + chr(0xED) + "nea de tiempo y avance" + NL + NL + README_CMD_STALE[0][2] + NL
        self.assertEqual(readme_global_problems(good + NL + timeline), [])

    def test_the_claims_check_flags_an_approved_13b(self):
        ok = "La Fase 13A esta cerrada: 18 de 18. La 13B esta cerrada: 12 de 12, y no esta en curso ni a medias."
        self.assertEqual(claims_problems("x", ok), [])
        self.assertEqual(claims_problems("x", "La Fase 13B cerrada el 2026-12-18, plan versionado."), [])
        for rx, name, sample in PHASE13A_CLAIMS:
            with self.subTest(claim=name):
                self.assertNotEqual(claims_problems("x", ok + " " + sample), [])

    def test_the_guide_hygiene_rejects_a_role_name_and_the_default_plans_folder(self):
        t = next(x for x in TARGETS if x.key == "guide_flow")
        frag = t.frags(t.fixture)[0]
        for extra in (" " + nm.DEVELOPER, " docs/plans/x"):
            with self.subTest(extra=extra):
                self.assertNotEqual(t.problems(t.fixture.replace(frag, frag + extra, 1)), [])


if __name__ == "__main__":
    unittest.main()
