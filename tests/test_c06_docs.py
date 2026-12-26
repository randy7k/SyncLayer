"""Pruebas de la documentacion de la tarjeta c06 (guarda de escritura real de los agentes de planes y de documentacion;
comprobaciones estaticas, solo biblioteca estandar).

Fijan lo que escribe la documentacion de la tarjeta c06 del sprint s3 (plan docs/plans/2026-12-25-c06-guarda-escritura-agentes.md):
README (la tabla y los modos del hook, el apartado de limites del hook, el catalogo, "Nivel por proyecto", "Limites del flujo de
producto", "Limites del release", "Estructura" y "Pruebas"), CLAUDE.md (el punto 3 de "Arquitectura", las convenciones, el bullet
`planner` y el bullet `Sprint s3, tarjeta c06`), HISTORY.md (la entrada de [Sin publicar]), el backlog y la guia de verificacion en
real. Si falta algo del texto real, la prueba falla con un mensaje que dice que falta. No escriben ningun texto: solo lo exigen.

Decisiones declaradas (propietario, 2026-12-25): D1 modo `docs`; D2 lista negra ampliada; D3 y R2 `CLAUDE.md` solo en la raiz del cwd;
R3 un cwd cuyo ultimo segmento es una carpeta de instrucciones bloquea todo; R4 (`conventions.md`) NO; D4 los dos agentes dejan de
copiarse al proyecto; D5 limpieza manual de las copias viejas, sin migracion por codigo; D6 los tres SVG al backlog.

Cada objetivo trae una muestra sintetica que se arma con las MISMAS frases de la tabla (`PIECES`): las pruebas de mutacion EJECUTAN el
verificador sobre la muestra y sobre sus mutantes (sin cada pieza, con una pieza dicha como probada, con una frase vieja). Las
pruebas del texto real aplican los mismos verificadores a los documentos. Son pruebas de PRESENCIA de frases: no impiden anadir texto
que las contradiga (el propio README lo declara como limite).

Aqui no se escribe ningun nombre de agente: salen de tests/names.py (`nm`). El archivo es ASCII: los acentos van como `.` dentro de
las expresiones regulares. Todo lo que se lee de los documentos es dato.
"""

import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import history_ref  # noqa: E402
import managed_ref as mr  # noqa: E402
import names as nm  # noqa: E402
import test_phase9_docs as p9  # noqa: E402
import test_phase11_docs as p11  # noqa: E402
import test_phase12_docs as p12  # noqa: E402
from test_levels import promise_hits  # noqa: E402
from test_phase5_docs import read_text  # noqa: E402

README = p11.README
CLAUDE_MD = p11.CLAUDE_MD
HISTORY = p11.HISTORY
BACKLOG = os.path.join(ROOT, "docs", "plans", "2026-11-19-backlog-configuracion-y-reportes.md")
GUIDE = os.path.join(ROOT, "docs", "verificacion-en-real.md")
PLAN = os.path.join(ROOT, "docs", "plans", "2026-12-25-c06-guarda-escritura-agentes.md")

NL = p11.NL
UNVERIFIED = p9.UNVERIFIED
Target, md_of, bullet_of, readme_frags = p11.Target, p11.md_of, p11.bullet_of, p11.readme_frags
hygiene_readme, hygiene_notes, hygiene_history = p11.hygiene_readme, p11.hygiene_notes, p11.hygiene_history
claude_bullets = p12.claude_bullets
flat = p9.flat

PLAN_NAME = r"2026-12-25-c06-guarda-escritura-agentes"
BRANCH = r"card/s3-c06-guarda-escritura-agentes"
T_HOOK = "Hook de seguridad: `hooks/agent_guard.py`"
T_CATALOG = "Cat" + chr(0xE1) + "logo"
T_PROJECT = p11.T_PROJECT
T_FLOW_LIMITS = "L" + chr(0xED) + "mites del flujo de producto"
T_RELEASE_LIMITS = "L" + chr(0xED) + "mites del release"

A, W = nm.PLANNER, nm.WRITER
QA, REV, SEC, DBG = nm.QA, nm.REVIEWER, nm.SECURITY, nm.DEBUGGER
DEV, RES, ANA = nm.DEVELOPER, nm.RESEARCHER, nm.ANALYST
PIPE = chr(92) + "|"   # la barra invertida y la barra vertical del matcher dentro de una tabla de Markdown
MATCHER = "Write" + PIPE + "Edit" + PIPE + "NotebookEdit" + PIPE + "MultiEdit"
MATCHER_RX = re.escape(MATCHER)
CMD = 'python "$HOME/.claude/hooks/agent_guard.py"'
CMD_RX = r'python "\$HOME/\.claude/hooks/agent_guard\.py"'


# --- higiene propia ---------------------------------------------------------------------------------------------------------
# Ninguna frase presenta la guarda como un sandbox ni como una garantia.
SANDBOX_CLAIM = re.compile(r"(?:es|como|funciona como) un sandbox|(?:garantiza|impide por completo|cierra)[^.]{0,60}(?:escritura|escribir)", re.I)
NEGATED = re.compile(r"\bno\b[^.]{0,40}sandbox|sandbox[^.]{0,40}\bno\b|no es un sandbox|no un sandbox|no cierra|sin cerrar|no lo cierra", re.I)


def sandbox_problems(label, text):
    out = []
    for sentence in re.split(r"(?<=[.!?])\s+|\n\n", text):
        if SANDBOX_CLAIM.search(sentence) and not NEGATED.search(sentence):
            out.append("%s: presenta la guarda como un sandbox o una garantia: %r" % (label, flat(sentence)[:80]))
    return out


def hygiene_old(label, text):
    """Secciones que ya traian texto de antes (README, CLAUDE.md, guia): la higiene de notas y que la guarda no sea un sandbox."""
    out = list(hygiene_notes(label, text)) + sandbox_problems(label, text)
    if promise_hits(text):
        out.append("%s: promesas: %s" % (label, promise_hits(text)))
    return out


def hygiene_new(label, text):
    """Bloques de texto NUEVO de c06: ademas, sin promesas ni porcentajes."""
    problems = hygiene_old(label, text)
    if "%" in text:
        problems.append("%s: promesas o porcentajes: %s" % (label, promise_hits(text)))
    return problems


NEW_TARGETS = ("hook_modes", "hook_limits", "claude_c06", "history", "backlog")


# --- extraccion de los bloques ---------------------------------------------------------------------------------------------
def regex_frags(pattern, expected=1, flags=re.S | re.M):
    def frags(md):
        m = re.search(pattern, md, flags)
        return [m.group(0)] if m else []
    frags.expected = expected
    return frags


hook_table_frags = regex_frags(r"^## Hook de seguridad: `hooks/agent_guard\.py`.*?(?=^Contrato:)")
hook_modes_frags = regex_frags(r"^### Modos `planner` y `docs`.*?(?=^### Modo `bounded-waits`)")
hook_limits_frags = regex_frags(r"^- \*\*Los modos `planner` y `docs`.*?(?=\n- |\n#|\Z)")
claude_arch_frags = regex_frags(r"^3\. `hooks/agent_guard\.py`.*?(?=^4\. )")
claude_conv_frags = regex_frags(r"^- Campos de frontmatter usados:.*?(?=\n- )")
claude_planner_frags = regex_frags(r"^- `planner` \(`_check_planner`;.*?(?=\n- )")
claude_c06_frags = claude_bullets(r"Sprint s3, tarjeta c06\b", 1)
backlog_frags = regex_frags(r"^## Pendientes del sprint s3 / c06[^\n]*\n.*?(?=^## |\Z)")
guide_frags = regex_frags(r"^3\. Elige .*?(?=^4\. )")


def history_frags(md):
    """El cuerpo de la entrada `### <verbo> (Sprint s3, tarjeta c06, ...)` de la seccion [Sin publicar]."""
    head_rx = r"^### \S+ \(Sprint s3, tarjeta c06[^)]*\)[^\n]*$"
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


# --- tablas de piezas (etiqueta, regex sobre el texto aplanado, frase de la muestra) ---------------------------------------
def P(label, rx, sample):
    return (label, rx, sample)


HOOK_TABLE = (
    P("la guarda enlazada desde el frontmatter de seis agentes", r"\(`hooks:`\) de seis agentes",
      "Guarda `PreToolUse` enlazada desde el frontmatter (`hooks:`) de seis agentes:"),
    P("fila del agente de planes: matcher de escritura y modo planner",
      r"\| `%s` \| `%s` \| `%s planner` \|" % (A, MATCHER_RX, CMD_RX),
      "| `%s` | `%s` | `%s planner` |" % (A, MATCHER, CMD)),
    P("fila del agente de documentacion: matcher de escritura y modo docs",
      r"\| `%s` \| `%s` \| `%s docs` \|" % (W, MATCHER_RX, CMD_RX),
      "| `%s` | `%s` | `%s docs` |" % (W, MATCHER, CMD)),
)
HOOK_TABLE_STALE = (
    (r"de cuatro agentes", "cuatro agentes con guarda", "Guarda enlazada desde el frontmatter (`hooks:`) de cuatro agentes:"),
)

HOOK_MODES = (
    P("planner y docs: el cuarto y el quinto modo, cableados desde la tarjeta c06",
      r"`planner` \(el cuarto modo\) y `docs` \(el quinto\).{0,300}`planner` est. cableado en el agente de planes \(`%s`\) y `docs` en el "
      r"agente de documentaci.n \(`%s`\), ambos desde la tarjeta c06" % (A, W),
      "`planner` (el cuarto modo) y `docs` (el quinto) son las guardas de escritura. `planner` esta cableado en el agente de planes "
      "(`%s`) y `docs` en el agente de documentacion (`%s`), ambos desde la tarjeta c06." % (A, W)),
    P("antes de c06 planner no estaba cableado y la restriccion era texto del prompt",
      r"Antes de c06 `planner` exist.a y estaba probado, pero no estaba cableado en ning.n agente y la restricci.n de los dos agentes era "
      r"s.lo texto de su prompt",
      "Antes de c06 `planner` existia y estaba probado, pero no estaba cableado en ningun agente y la restriccion de los dos agentes era "
      "solo texto de su prompt."),
    P("solo miran Write, Edit, NotebookEdit y MultiEdit; Bash no", r"S.lo miran `Write`, `Edit`, `NotebookEdit` y `MultiEdit`.{0,160}`Bash` no se mira",
      "Solo miran `Write`, `Edit`, `NotebookEdit` y `MultiEdit` (otras herramientas pasan; `Bash` no se mira)."),
    P("lista negra mas lista blanca minima, heuristica, no un sandbox",
      r"lista negra m.s una lista blanca m.nima, y es una heur.stica, no un sandbox",
      "Es una lista negra mas una lista blanca minima, y es una heuristica, no un sandbox:"),
    P("solo bajo el cwd y solo .md", r"S.lo escribe bajo el `cwd` del payload, y el .ltimo segmento de la ruta debe ser un archivo `\.md`",
      "- Solo escribe bajo el `cwd` del payload, y el ultimo segmento de la ruta debe ser un archivo `.md`."),
    P("carpetas de configuracion y de editor, y commands_src en cualquier nivel",
      r"`commands_src` y `\.synclayer`.{0,200}en cualquier nivel",
      "- Bloquea los segmentos `.github`, `.venv`, `commands_src` y `.synclayer` (traspasos) en cualquier nivel."),
    P("carpetas de instrucciones de otras herramientas de IA",
      r"carpetas de instrucciones de otras herramientas de IA \(`\.windsurf`.{0,300}`\.zed`\)",
      "y las carpetas de instrucciones de otras herramientas de IA (`.windsurf`, `.clinerules`, `.roo`, `.agents`, `.zed`)."),
    P("agents, rules, skills y commands solo como primer segmento",
      r"`agents`, `rules`, `skills` y `commands` s.lo como PRIMER segmento bajo el `cwd`",
      "- `agents`, `rules`, `skills` y `commands` solo como PRIMER segmento bajo el `cwd` (un `docs/agents/x.md` pasa)."),
    P("archivos bloqueados de instrucciones", r"`claude\.local\.md`, `skill\.md`, `agents\.md`",
      "- Bloquea los archivos `.envrc`, `claude.local.md`, `skill.md`, `agents.md` y `qwen.md`."),
    P("planner bloquea claude.md y docs solo permite el de la raiz",
      r"`planner` bloquea adem.s `claude\.md`; `docs` permite s.lo el `CLAUDE\.md` de la RA.Z del `cwd` y un `docs/CLAUDE\.md` sigue bloqueado",
      "`planner` bloquea ademas `claude.md`; `docs` permite solo el `CLAUDE.md` de la RAIZ del `cwd` y un `docs/CLAUDE.md` sigue bloqueado."),
    P("un cwd cuyo ultimo segmento es una carpeta de instrucciones bloquea todo",
      r"Un `cwd` cuyo .ltimo segmento sea `agents`, `rules`, `skills` o `commands` bloquea todo",
      "Un `cwd` cuyo ultimo segmento sea `agents`, `rules`, `skills` o `commands` bloquea todo."),
)
HOOK_MODES_STALE = (
    (r"no est. cablead[oa] en ning.n agente", "planner sin cablear", "`planner` no esta cableado en ningun agente."),
    (r"(?i:no tiene `hooks:`)", "el agente de planes sin hooks", "El agente de planes no tiene `hooks:`."),
    (r"(?i:hasta que se cablee)", "hasta que se cablee", "Hasta que se cablee, es texto."),
)

# El titulo del apartado (`- **Los modos `planner` y `docs` son una heuristica de texto, no un sandbox.**`) es el ancla de `hook_limits_frags`:
# si falta, la prueba dice que falta el bloque.
HOOK_LIMITS_HEAD = "- **Los modos `planner` y `docs` son una heuristica de texto, no un sandbox.**"
HOOK_LIMITS = (
    P("no resuelven enlaces ni junctions ni un .git puntero", r"No resuelven enlaces ni junctions ni un `\.git` que sea archivo-puntero",
      "No resuelven enlaces ni junctions ni un `.git` que sea archivo-puntero."),
    P("el cwd real del payload de un subagente sin verificar (G1)", r"`cwd` real del payload de un subagente est. sin verificar \(G1\)",
      "El `cwd` real del payload de un subagente esta sin verificar (G1):"),
    P("un cwd subcarpeta o carpeta padre debilita las carpetas raiz",
      r"una subcarpeta o una carpeta padre del repositorio.{0,200}s.lo se bloquean como primer segmento.{0,100}se debilita",
      "si fuese una subcarpeta o una carpeta padre del repositorio, las carpetas `agents`, `rules`, `skills` y `commands` solo se "
      "bloquean como primer segmento bajo ese `cwd` y la proteccion de las carpetas raiz se debilita."),
    P("un repositorio en una carpeta con nombre de instrucciones deja sin escribir a los dos agentes",
      r"carpeta llamada `agents`, `rules`, `skills` o `commands`.{0,160}sin poder escribir a ninguno de los dos agentes",
      "Un repositorio clonado en una carpeta llamada `agents`, `rules`, `skills` o `commands` deja sin poder escribir a ninguno de los dos agentes."),
    P("el CLAUDE.md de la raiz, imports @ y markdown ejecutable como vector indirecto",
      r"`CLAUDE\.md` de la ra.z est. permitido en `docs`.{0,200}imports `@` y el markdown ejecutable \(por ejemplo `doctests`\)",
      "El `CLAUDE.md` de la raiz esta permitido en `docs`, y es un archivo de instrucciones: sus imports `@` y el markdown ejecutable "
      "(por ejemplo `doctests`) son un vector indirecto que la guarda no ve."),
    P("la lista de herramientas de IA no es exhaustiva",
      r"no es exhaustiva \(faltan, POSIBLES.{0,80}`\.openhands`.{0,160}`WARP\.md`\)",
      "La lista de herramientas de IA no es exhaustiva (faltan, POSIBLES y sin verificar: `.openhands`, `.kilocode`, `.aiassistant`, "
      "`.tabnine`, `.factory`, `WARP.md`)."),
    P("sin python en el PATH la guarda falla abierta", r"Si `python` no est. en el `PATH` del shell que lanza el hook, la guarda falla abierta",
      "Si `python` no esta en el `PATH` del shell que lanza el hook, la guarda falla abierta."),
    P("un hook instalado anterior no conoce docs hasta reinstalar",
      r"hook instalado anterior no conoce `docs` y bloquea toda escritura del agente de documentaci.n hasta reinstalar con `install\.ps1`",
      "Un hook instalado anterior no conoce `docs` y bloquea toda escritura del agente de documentacion hasta reinstalar con `install.ps1`;"),
    P("sl_cli status lista los tres agentes con guarda antes de reinstalar, porque lee el clon",
      r"`sl_cli status` ya lista a los tres agentes con guarda.{0,120}antes de reinstalar, porque lee el clon",
      "`sl_cli status` ya lista a los tres agentes con guarda (\"Agente con guarda (...)\") antes de reinstalar, porque lee el clon."),
    P("que escriban solo PRD, tarjetas o HISTORY.md sigue siendo texto del prompt, no un control",
      r"s.lo el PRD y las tarjetas nuevas, o el de documentaci.n s.lo `HISTORY\.md` en modo release, sigue siendo texto de su prompt y no "
      r"un control",
      "Que el agente de planes escriba solo el PRD y las tarjetas nuevas, o el de documentacion solo `HISTORY.md` en modo release, "
      "sigue siendo texto de su prompt y no un control."),
    P("el efecto en Claude Code real, sin verificar (G1)", r"El efecto de las dos guardas en Claude Code real est. sin verificar \(G1\)",
      "El efecto de las dos guardas en Claude Code real esta sin verificar (G1)."),
)
HOOK_LIMITS_UNVERIFIED = (
    ("el cwd real del payload", r"`cwd` real del payload de un subagente"),
    ("el efecto en Claude Code real", r"efecto de las dos guardas en Claude Code real"),
)

CATALOG = (
    P("fila del agente de planes: guarda planner, solo .md del proyecto",
      r"\| `%s` \| Planificador y arquitecto \(.{0,700}guarda `planner` s.lo deja escribir archivos `\.md` bajo el proyecto" % A,
      "| `%s` | Planificador y arquitecto (con encargo expreso tambien escribe el PRD; su guarda `planner` solo deja escribir archivos `.md` "
      "bajo el proyecto) | x | y | z |" % A),
    P("fila del agente de documentacion: guarda docs, solo .md del proyecto",
      r"\| `%s` \| Documentaci.n \(guarda `docs`: s.lo `\.md` del proyecto; heur.stica, no un sandbox\)" % W,
      "| `%s` | Documentacion (guarda `docs`: solo `.md` del proyecto; heuristica, no un sandbox) | x | y | z |" % W),
)

PROJECT = (
    P("copia tres agentes", r"Copia tres agentes: `%s`, `%s` y `%s`\." % (DEV, RES, ANA),
      "- Copia tres agentes: `%s`, `%s` y `%s`. El criterio no es una lista de nombres." % (DEV, RES, ANA)),
    P("no copia los tres agentes con guarda", r"No copia `%s`, `%s` ni `%s`: su guarda \(`hooks:`\)" % (QA, A, W),
      "- No copia `%s`, `%s` ni `%s`: su guarda (`hooks:`) en una copia de proyecto no se ejecuto." % (QA, A, W)),
    P("regresion a proposito: siguen el nivel global; tres copias y un arbol de cinco",
      r"Regresi.n a prop.sito \(tarjeta c06\).{0,400}siguen el nivel global.{0,300}tres copias y un .rbol de cinco",
      "- Regresion a proposito (tarjeta c06): `%s` y `%s` tienen guarda y siguen el nivel global (antes se copiaban cinco y el arbol "
      "tenia siete archivos; hoy son tres copias y un arbol de cinco)." % (A, W)),
    P("las copias antiguas quedan huerfanas, sin guarda, y reemplazan al agente global",
      r"copias antiguas de `%s` o `%s`.{0,200}hu.rfanas.{0,100}sin guarda.{0,100}reemplazan al agente global" % (A, W),
      "- Un proyecto con copias antiguas de `%s` o `%s` ya instaladas las deja huerfanas, sin guarda, y reemplazan al agente global." % (A, W)),
    P("limpieza manual sin migracion por codigo",
      r"sin migraci.n por c.digo.{0,300}borra a mano las copias del proyecto.{0,300}`\.claude/synclayer-manifest\.json`.{0,300}"
      r"`/sl-level N`.{0,100}`/sl-apply`.{0,400}`/sl-level --inherit`.{0,300}repetir `/sl-level N`",
      "Limpieza (sin migracion por codigo): borra a mano las copias del proyecto y `.claude/synclayer-manifest.json`; despues, "
      "`/sl-level N` y `/sl-apply`. El camino con `/sl-level --inherit` borra tambien el nivel y hay que repetir `/sl-level N`."),
    P("sin limpieza, cambiar de nivel da MODIFICADO en las tres copias", r"Sin esa limpieza, cambiar de nivel da `MODIFICADO` \(exit 3\) en las tres copias",
      "Sin esa limpieza, cambiar de nivel da `MODIFICADO` (exit 3) en las tres copias."),
)
PROJECT_STALE = (
    (r"Copia cinco agentes", "copia cinco agentes", "- Copia cinco agentes: x."),
    (r"cinco con el origen real", "cinco con el origen real", "Escribe las copias (cinco con el origen real)."),
    (r"de las cinco copias", "las cinco copias", "A\u00f1ade las cinco copias a tu `.gitignore`."),
    (r"cinco roles", "cinco roles", "Cada `path` es de uno de esos cinco roles."),
    (r"cinco agentes", "cinco agentes", "- Copia cinco agentes: `x`."),
    (r"menos de cinco", "menos de cinco", "Un estado con menos de cinco tambien vale."),
)

FLOW_LIMITS = (
    P("el agente de planes tiene guarda de escritura, con limites", r"El agente de planes tiene guarda de escritura, con l.mites",
      "- **El agente de planes tiene guarda de escritura, con limites.**"),
    P("que escriba solo PRD y tarjetas nuevas es texto del prompt, no un control",
      r"`%s` escribe el PRD y las tarjetas nuevas por una instrucci.n de su prompt, que no es un control" % A,
      "`%s` escribe el PRD y las tarjetas nuevas por una instruccion de su prompt, que no es un control." % A),
    P("su guarda planner esta cableada desde la tarjeta c06",
      r"Desde la tarjeta c06 su guarda `planner` de `hooks/agent_guard\.py` est. cableada en `agents/%s\.md`" % A,
      "Desde la tarjeta c06 su guarda `planner` de `hooks/agent_guard.py` esta cableada en `agents/%s.md`: solo deja escribir `.md`." % A),
    P("un .md permitido es cualquier .md del proyecto, una tarjeta existente o un PRD aprobado",
      r"un `\.md` permitido es cualquier `\.md` del proyecto \(una tarjeta ya existente, un PRD aprobado\)",
      "Un `.md` permitido es cualquier `.md` del proyecto (una tarjeta ya existente, un PRD aprobado)."),
    P("git status sigue siendo la segunda defensa y no ve .git ni lo ignorado",
      r"comparaci.n de `git status`.{0,200}no ve `\.git/`, los archivos ignorados ni lo que queda fuera del proyecto",
      "La comparacion de `git status` de `/sl-prd new` y `/sl-backlog generate` no ve `.git/`, los archivos ignorados ni lo que queda fuera "
      "del proyecto."),
    P("la guarda esta sin verificar en Claude Code real (G1)", r"est. sin verificar en Claude Code real \(G1\)",
      "Su efecto esta sin verificar en Claude Code real (G1)."),
)
FLOW_LIMITS_STALE = (
    (r"no est. cablead[oa] en ning.n agente", "guarda sin cablear", "Su guarda `planner` existe, pero no esta cableada en ningun agente."),
    (r"El agente de planes est. limitado por su prompt\.", "limitado por su prompt", "- **El agente de planes esta limitado por su prompt.**"),
)

RELEASE_LIMITS = (
    P("el agente de documentacion tiene guarda de escritura (modo docs), con limites",
      r"El agente de documentaci.n tiene guarda de escritura \(modo `docs`\), con l.mites",
      "- **El agente de documentacion tiene guarda de escritura (modo `docs`), con limites.**"),
    P("desde la tarjeta c06 el agente tiene una guarda PreToolUse docs",
      r"Desde la tarjeta c06 `%s` tiene una guarda `PreToolUse` \(`hooks/agent_guard\.py docs`\)" % W,
      "Desde la tarjeta c06 `%s` tiene una guarda `PreToolUse` (`hooks/agent_guard.py docs`) que solo deja escribir `.md`." % W),
    P("que en modo release escriba solo HISTORY.md es texto del prompt y no es un control",
      r"escriba s.lo `HISTORY\.md` sigue siendo texto de su prompt y no es un control",
      "Que en el modo release escriba solo `HISTORY.md` sigue siendo texto de su prompt y no es un control."),
    P("la guarda deja escribir cualquier .md del proyecto", r"la guarda deja escribir cualquier `\.md` del proyecto \(README, `CLAUDE\.md` de la ra.z, un PRD aprobado\)",
      "el hook no ve el encargo y la guarda deja escribir cualquier `.md` del proyecto (README, `CLAUDE.md` de la raiz, un PRD aprobado)."),
    P("si la guarda no se ejecuta, cualquier ruta que el usuario pueda escribir",
      r"Si la guarda no se ejecuta.{0,200}cualquier ruta que el usuario pueda escribir.{0,300}ni `release guard` ni `git status` lo ven",
      "Si la guarda no se ejecuta (sin verificar), el agente podria escribir cualquier ruta que el usuario pueda escribir, y ni `release guard` ni "
      "`git status` lo ven."),
    P("riesgo mitigado y no cerrado", r"mitigado y no cerrado", "El riesgo queda mitigado y no cerrado."),
)
RELEASE_LIMITS_STALE = (
    (r"no tiene guarda de escritura", "sin guarda de escritura", "El agente no tiene guarda de escritura y eso no es un control."),
    (r"guarda `PreToolUse` para ese agente.{0,80}pendiente", "guarda pendiente", "El control real, una guarda `PreToolUse` para ese agente, est\u00e1 pendiente."),
)

STRUCTURE = (
    P("test_c06_docs.py en Estructura", r"test_c06_docs\.py.{0,200}tarjeta c06",
      "    test_c06_docs.py     Documentacion de la tarjeta c06 (guarda de escritura de los agentes; presencia de frases con mutantes ejecutados)"),
)
TESTS = (
    P("la tarjeta c06 suma tests/test_c06_docs.py", r"La tarjeta c06 \(guarda de escritura de los agentes de planes y de documentaci.n\) suma `tests/test_c06_docs\.py`",
      "La tarjeta c06 (guarda de escritura de los agentes de planes y de documentacion) suma `tests/test_c06_docs.py`: se verifica por modulos, "
      "no con una suite completa, y su efecto en Claude Code real esta sin verificar."),
)

CLAUDE_ARCH = (
    P("seis agentes con guarda y sus modos",
      r"de seis agentes: `%s` \(modo `tests-only`\), `%s`, `%s` y `%s` \(modo `readonly --allow-temp`\), `%s` \(modo `planner`\) y `%s` "
      r"\(modo `docs`\)" % (QA, REV, SEC, DBG, A, W),
      "3. `hooks/agent_guard.py`: guarda `PreToolUse`, enlazada desde el frontmatter (`hooks:`) de seis agentes: `%s` (modo `tests-only`), `%s`, "
      "`%s` y `%s` (modo `readonly --allow-temp`), `%s` (modo `planner`) y `%s` (modo `docs`)." % (QA, REV, SEC, DBG, A, W)),
    P("planner y docs, cuarto y quinto modo, cableados desde la tarjeta c06",
      r"`planner` \(cuarto\) y `docs` \(quinto\).{0,300}est.n cableados en `%s` y `%s` desde la tarjeta c06" % (A, W),
      "Los modos `planner` (cuarto) y `docs` (quinto) leen Write, Edit, NotebookEdit y MultiEdit y estan cableados en `%s` y `%s` desde la tarjeta c06." % (A, W)),
)
CLAUDE_ARCH_STALE = (
    (r"tampoco est. cablead", "planner sin cablear", "que tampoco esta cableado en ningun agente"),
    (r"`agents/%s\.md` no tiene `hooks:`" % A, "el agente de planes sin hooks", "`agents/%s.md` no tiene `hooks:`." % A),
    (r"de `%s` \(modo `tests-only`\) y de" % QA, "cuatro agentes con guarda", "de `%s` (modo `tests-only`) y de `x`" % QA),
)

CLAUDE_CONV = (
    P("hooks en los seis agentes con guarda", r"`hooks` \(s.lo los seis agentes con guarda\)",
      "- Campos de frontmatter usados: `name`, `hooks` (solo los seis agentes con guarda) y `omitClaudeMd`."),
)
CLAUDE_CONV_STALE = (
    (r"s.lo los cuatro agentes con guarda", "cuatro agentes con guarda", "`hooks` (solo los cuatro agentes con guarda)"),
)

CLAUDE_PLANNER = (
    P("ESTADO: cableado en el agente de planes desde la tarjeta c06",
      r"ESTADO: cableado en `agents/%s\.md` desde la tarjeta c06 \(`hooks:` con el matcher `Write\|Edit\|NotebookEdit\|MultiEdit`\)" % A,
      "ESTADO: cableado en `agents/%s.md` desde la tarjeta c06 (`hooks:` con el matcher `Write|Edit|NotebookEdit|MultiEdit`)." % A),
    P("lista negra ampliada con .github, .cursor y .idea",
      r"lista negra ampliada.{0,300}`\.github`, `\.cursor`, `\.idea`",
      "Lista negra ampliada en la tarjeta c06: `.github`, `.cursor`, `.idea` y `commands_src`."),
    P("un cwd con ultimo segmento de instrucciones bloquea todo",
      r"`cwd` con un segmento `\.` o `\.\.`, o cuyo .ltimo segmento sea `agents`, `rules`, `skills` o `commands`, bloquea todo",
      "Un `cwd` con un segmento `.` o `..`, o cuyo ultimo segmento sea `agents`, `rules`, `skills` o `commands`, bloquea todo."),
    P("remite al bullet de c06", r"bullet .Sprint s3, tarjeta c06. de .Comportamientos no obvios.",
      "Ver el bullet \u00abSprint s3, tarjeta c06\u00bb de \u00abComportamientos no obvios\u00bb."),
    P("efecto en Claude Code real sin verificar (G1)", r"Efecto en Claude Code real NO verificado \(G1\)", "Efecto en Claude Code real NO verificado (G1)."),
)
CLAUDE_PLANNER_STALE = (
    (r"NO est. cablead", "planner sin cablear", "ESTADO: el modo existe pero NO esta cableado en ningun agente."),
    (r"hasta cablearlo y reinstalar", "hasta cablearlo", "hasta cablearlo y reinstalar, la restriccion sigue siendo solo texto"),
    (r"Cablearlo es una tarea aparte", "cablearlo como tarea futura", "Cablearlo es una tarea aparte, con efecto domino."),
)
CLAUDE_PLANNER_UNVERIFIED = (
    ("el efecto en Claude Code real", r"Efecto en Claude Code real NO verificado \(G1\)"),
)

CLAUDE_C06 = (
    P("plan de la tarjeta", PLAN_NAME, "plan `docs/plans/%s.md`" % PLAN_NAME),
    P("rama de la tarjeta", BRANCH, "rama `%s`" % BRANCH),
    P("guarda de escritura real para los agentes de documentacion y de planes, FR-10",
      r"guarda de escritura real para los agentes de documentaci.n y de planes, FR-10",
      "Sprint s3, tarjeta c06 (guarda de escritura real para los agentes de documentacion y de planes, FR-10, 2026-12-25;"),
    P("trabajo de sprint, no de un plan por fases, sin cambio del avance ni de la linea de tiempo",
      r"trabajo de sprint, NO de un plan por fases: no cambia el avance de `PLAN\.md` ni la l.nea de tiempo del README",
      "trabajo de sprint, NO de un plan por fases: no cambia el avance de `PLAN.md` ni la linea de tiempo del README;"),
    P("decisiones del propietario D1 a D6, R2, R3 y R4",
      r"D1 modo `docs`.{0,600}D2 lista negra ampliada.{0,600}R2.{0,200}R3.{0,300}R4.{0,200}NO.{0,400}D4.{0,300}D5.{0,300}D6",
      "Decisiones del propietario (2026-12-25): D1 modo `docs`; D2 lista negra ampliada (no lista blanca); D3 y R2, `CLAUDE.md` solo en la "
      "raiz del cwd; R3, un cwd con ultimo segmento de instrucciones bloquea todo; R4 (`conventions.md`) NO; D4, los dos agentes dejan de "
      "copiarse al proyecto; D5, limpieza manual sin migracion por codigo; D6, los tres SVG al backlog, no regenerados."),
    P("el hook: cinco modos y las listas",
      r"`MODES` suma `docs`.{0,200}cinco modos.{0,400}`PLANNER_DENY_ROOT_DIRS`.{0,300}`DOCS_DENY_FILES`.{0,100}`DOCS_ROOT_ONLY_FILES`",
      "Hook: `MODES` suma `docs` (cinco modos); listas `PLANNER_DENY_DIRS`, `PLANNER_DENY_ROOT_DIRS`, `PLANNER_DENY_FILES`, `DOCS_DENY_FILES` "
      "y `DOCS_ROOT_ONLY_FILES`."),
    P("el cableado de los dos agentes con el matcher de escritura",
      r"`agents/%s\.md` \(modo `planner`\) y `agents/%s\.md` \(modo `docs`\).{0,200}`Write\|Edit\|NotebookEdit\|MultiEdit`.{0,200}ninguno tiene Bash"
      % (A, W),
      "Cableado: `agents/%s.md` (modo `planner`) y `agents/%s.md` (modo `docs`), con el matcher `Write|Edit|NotebookEdit|MultiEdit`; ninguno "
      "tiene Bash." % (A, W)),
    P("efecto domino: D21 y Test-FrontmatterHasHooks sacan a los dos agentes de las copias de proyecto",
      r"D21 y `Test-FrontmatterHasHooks`.{0,200}sacan a `%s` y `%s` de las copias de proyecto" % (A, W),
      "Efecto domino: D21 y `Test-FrontmatterHasHooks` sacan a `%s` y `%s` de las copias de proyecto." % (A, W)),
    P("PROJECT_COPIES de 5 a 3 y PROJECT_TREE de 7 a 5", r"`PROJECT_COPIES` de 5 a 3.{0,40}`PROJECT_TREE` de 7 a 5",
      "`PROJECT_COPIES` de 5 a 3 y `PROJECT_TREE` de 7 a 5 en `tests/managed_ref.py`."),
    P("names.GUARDED, el modulo de datos de agentes y status_label", r"`names\.GUARDED`.{0,300}`agents" + "_data\\.py`.{0,200}`None`, `\"bash\"` o `\"write\"`.{0,200}`status_label`",
      "`names.GUARDED`; `agents" + "_data.py` (sexto campo `None`, `\"bash\"` o `\"write\"`); `status_label` de `build_round2.py`."),
    P("tests/rename_ref.py congelado actualizado", r"`tests/rename_ref\.py`.{0,100}congelad",
      "`tests/rename_ref.py` (frontmatter congelado) actualizado."),
    P("los tres SVG no se regeneran, al backlog",
      r"`agent-catalog-dark`, `agent-catalog-light` y `slide-3-roster`.{0,200}backlog",
      "Los SVG `agent-catalog-dark`, `agent-catalog-light` y `slide-3-roster` siguen con el rotulo anterior: van al backlog."),
    P("copias de proyecto viejas: huerfanas, sin guarda, limpieza manual",
      r"copias de proyecto de `%s` y `%s` ya instaladas.{0,200}hu.rfanas.{0,200}anulan la guarda.{0,400}borrar a mano las copias del proyecto.{0,200}"
      r"`\.claude/synclayer-manifest\.json`.{0,200}`/sl-level N`.{0,200}`/sl-apply`.{0,300}`/sl-level --inherit`.{0,200}repetir `/sl-level N`" % (A, W),
      "Las copias de proyecto de `%s` y `%s` ya instaladas quedan huerfanas y anulan la guarda: limpieza manual: borrar a mano las copias del "
      "proyecto y `.claude/synclayer-manifest.json`, y despues `/sl-level N` y `/sl-apply`; `/sl-level --inherit` borra tambien el nivel y hay que "
      "repetir `/sl-level N`." % (A, W)),
    P("las menciones de cinco copias de las fases 9, 11 y 12 son historicas",
      r"menciones de .cinco copias. o .cinco roles de copia. de las fases 9, 11 y 12 son hist.ricas \(vigente desde la tarjeta c06: hoy son tres\)",
      "Las menciones de \u00abcinco copias\u00bb o \u00abcinco roles de copia\u00bb de las fases 9, 11 y 12 son historicas (vigente desde la tarjeta c06: hoy son tres)."),
    P("limite: heuristica, no un sandbox, texto puro sin enlaces ni junctions",
      r"L.MITES.{0,100}heur.stica, no un sandbox.{0,200}texto puro, no ve enlaces ni junctions",
      "LIMITES: heuristica, no un sandbox; texto puro, no ve enlaces ni junctions."),
    P("limite: el cwd real del payload de un subagente sin verificar (G1)",
      r"cwd real del payload de un subagente NO est. verificado \(G1\)",
      "el cwd real del payload de un subagente NO esta verificado (G1);"),
    P("limite: un cwd subcarpeta o padre debilita las carpetas raiz",
      r"cwd que sea subcarpeta o carpeta padre del repositorio debilita las carpetas ra.z.{0,200}primer segmento",
      "un cwd que sea subcarpeta o carpeta padre del repositorio debilita las carpetas raiz (agents, rules, skills y commands solo como primer segmento);"),
    P("limite: un repositorio en una carpeta con nombre de instrucciones deja sin poder escribir a ambos",
      r"carpeta llamada agents, rules, skills o commands deja a ambos agentes sin poder escribir",
      "un repositorio clonado en una carpeta llamada agents, rules, skills o commands deja a ambos agentes sin poder escribir;"),
    P("limite: CLAUDE.md de la raiz permitido en docs, imports @ y doctests",
      r"`CLAUDE\.md` de la ra.z permitido en `docs`.{0,200}imports `@`.{0,100}doctests",
      "`CLAUDE.md` de la raiz permitido en `docs` (imports `@` de CLAUDE.md y markdown ejecutable, doctests, como vector indirecto);"),
    P("limite: lista no exhaustiva con .openhands y WARP.md", r"lista no exhaustiva.{0,200}`\.openhands`.{0,200}`WARP\.md`",
      "lista no exhaustiva (faltan, POSIBLES: `.openhands`, `.kilocode`, `.aiassistant`, `.tabnine`, `.factory`, `WARP.md`);"),
    P("limite: falla abierta sin python en el PATH", r"falla abierta si `python` no est. en el PATH",
      "falla abierta si `python` no esta en el PATH;"),
    P("limite: el hook instalado viejo desconoce docs hasta reinstalar",
      r"hook instalado viejo desconoce `docs`.{0,100}bloquea todo a `%s`.{0,60}hasta reinstalar con `install\.ps1`" % W,
      "el hook instalado viejo desconoce `docs` y bloquea todo a `%s` hasta reinstalar con `install.ps1`;" % W),
    P("limite: sl_cli status dice Agente con guarda antes de reinstalar porque lee el clon",
      r"`sl_cli status` dir. .Agente con guarda \(\.\.\.\). antes de reinstalar porque lee el clon",
      "`sl_cli status` dira \u00abAgente con guarda (...)\u00bb antes de reinstalar porque lee el clon;"),
    P("limite: que escriba solo PRD y tarjetas nuevas o solo HISTORY.md sigue siendo texto del prompt",
      r"que escriba s.lo PRD y tarjetas nuevas o s.lo `HISTORY\.md` sigue siendo texto del prompt",
      "que escriba solo PRD y tarjetas nuevas o solo `HISTORY.md` sigue siendo texto del prompt;"),
    P("limite: comentario de install.ps1 y docstrings con cinco aceptados",
      r"comentario de `install\.ps1`.{0,200}docstring de `tests/test_install\.py`.{0,200}`five`.{0,100}aceptados",
      "el comentario de `install.ps1` (aunque solo se copien cinco agentes), el docstring de `tests/test_install.py` y los nombres de prueba con `five` quedan aceptados;"),
    P("revision: sin Critical ni High abiertos", r"sin Critical ni High abiertos",
      "Revision: por tarea, sin Critical ni High abiertos."),
    P("sin verificar: Claude Code real (G1), rama POSIX, PowerShell 7 y suite completa",
      r"Sin verificar: Claude Code real \(G1\), la rama POSIX, PowerShell 7 y la suite completa",
      "Sin verificar: Claude Code real (G1), la rama POSIX, PowerShell 7 y la suite completa."),
)
CLAUDE_C06_STALE = (
    (r"(?i:sin cablear en ning.n agente y la tarjeta)", "planner sin cablear", "Quedo sin cablear en ningun agente y la tarjeta sigue."),
)
CLAUDE_C06_UNVERIFIED = (
    ("el cwd real del payload", r"cwd real del payload de un subagente"),
    ("Claude Code real, rama POSIX, PowerShell 7 y suite completa", r"Sin verificar: Claude Code real \(G1\)"),
)

HISTORY_PIECES = (
    P("la tarjeta c06, FR-10, el plan y la rama", r"2026-12-25: c06.{0,200}FR-10.{0,300}" + PLAN_NAME + r".{0,200}" + BRANCH,
      "- 2026-12-25: c06, guarda de escritura real para los agentes de planes y de documentacion (FR-10; plan `docs/plans/%s.md`, rama `%s`)."
      % (PLAN_NAME, BRANCH)),
    P("el modo docs y la lista negra ampliada del modo planner", r"modo `docs`.{0,300}lista negra ampliada.{0,200}`planner`",
      "Nuevo modo `docs` del hook y lista negra ampliada del modo `planner`."),
    P("cableados en los dos agentes con su matcher", r"`agents/%s\.md` \(`planner`\) y `agents/%s\.md` \(`docs`\)" % (A, W),
      "Cableados en `agents/%s.md` (`planner`) y `agents/%s.md` (`docs`)." % (A, W)),
    P("los dos agentes dejan de copiarse al proyecto: tres copias y un arbol de cinco",
      r"dejan de copiarse al proyecto.{0,200}tres copias y un .rbol de cinco",
      "Los dos agentes dejan de copiarse al proyecto: tres copias y un arbol de cinco."),
    P("copias viejas: limpieza manual, sin migracion por codigo",
      r"copias de proyecto viejas.{0,200}limpieza manual.{0,100}sin migraci.n por c.digo",
      "Las copias de proyecto viejas quedan huerfanas: limpieza manual, sin migracion por codigo."),
    P("los tres SVG siguen con el rotulo anterior", r"`agent-catalog-dark`, `agent-catalog-light` y `slide-3-roster`.{0,200}backlog",
      "Los SVG `agent-catalog-dark`, `agent-catalog-light` y `slide-3-roster` van al backlog."),
    P("heuristica, no un sandbox", r"heur.stica, no un sandbox", "Es una heuristica, no un sandbox."),
    P("sin verificar: Claude Code real (G1), POSIX, PowerShell 7 y suite completa",
      r"Sin verificar: Claude Code real \(G1\), la rama POSIX, PowerShell 7 y la suite completa",
      "Sin verificar: Claude Code real (G1), la rama POSIX, PowerShell 7 y la suite completa."),
    P("verificado por modulos", r"Verificado por m.dulos, sin suite completa", "Verificado por modulos, sin suite completa."),
)

BACKLOG_PIECES = (
    P("los tres SVG con las fuentes IBM Plex", r"`agent-catalog-dark`.{0,100}`agent-catalog-light`.{0,100}`slide-3-roster`.{0,300}IBM Plex",
      "- SVG de marca: `agent-catalog-dark`, `agent-catalog-light` y `slide-3-roster` muestran el rotulo anterior; regenerar con `build_round2.py` y las fuentes IBM Plex."),
    P("migracion por codigo de copias de proyecto viejas", r"migraci.n por c.digo.{0,200}copias de proyecto",
      "- Migracion por codigo de las copias de proyecto viejas (D5): tarjeta nueva."),
    P("R5: comprobacion de enlaces por lstat o realpath", r"R5.{0,200}`lstat`.{0,40}`realpath`",
      "- R5: comprobacion de enlaces con `lstat` o `realpath`."),
    P("R4: conventions.md", r"R4.{0,100}`conventions\.md`", "- R4: `conventions.md` no se bloquea."),
    P("lista de herramientas de IA posibles", r"`\.openhands`.{0,200}`WARP\.md`", "- Herramientas de IA posibles: `.openhands`, `.kilocode`, `.aiassistant`, `.tabnine`, `.factory`, `WARP.md`."),
    P("comentario de install.ps1 y docstrings con five", r"`install\.ps1`.{0,200}docstring.{0,200}`five`",
      "- El comentario de `install.ps1`, un docstring de `tests/test_install.py` y los nombres de prueba con `five` dicen cinco."),
    P("el bloque G1-GUARDA-2 de la guia", r"`G1-GUARDA-2`", "- Bloque `G1-GUARDA-2` de la guia de verificacion en real: decision pendiente, sin verificar."),
)

GUIDE_PIECES = (
    P("los dos roles sin guarda son otros y los de guarda son seis",
      r"dos roles sin guarda \(por ejemplo `%s` y `%s`; los de guarda son `%s`, `%s`, `%s`, `%s`, `%s` y `%s`\)" % (DEV, RES, QA, REV, SEC, DBG, A, W),
      "3. Elige dos roles sin guarda (por ejemplo `%s` y `%s`; los de guarda son `%s`, `%s`, `%s`, `%s`, `%s` y `%s`) y copia sus archivos." %
      (DEV, RES, QA, REV, SEC, DBG, A, W)),
)
GUIDE_STALE = (
    (r"por ejemplo `%s` y `%s`; los de guarda son `%s`, `%s`, `%s` y `%s`\)" % (A, DEV, QA, REV, SEC, DBG), "el agente de planes como rol sin guarda",
     "3. Elige dos roles sin guarda (por ejemplo `%s` y `%s`; los de guarda son `%s`, `%s`, `%s` y `%s`) y copia." % (A, DEV, QA, REV, SEC, DBG)),
)


def table_of(pieces):
    return tuple((label, rx) for label, rx, _ in pieces)


def sample_of(pieces, joiner=NL + NL):
    return joiner.join(sample for _, _, sample in pieces)


FIX_HOOK_TABLE = "## Hook de seguridad: `hooks/agent_guard.py`" + NL + NL + sample_of(HOOK_TABLE, NL) + NL + NL + "Contrato: x." + NL
FIX_HOOK_MODES = ("### Modos `planner` y `docs`" + NL + NL + sample_of(HOOK_MODES) + NL + NL + "### Modo `bounded-waits` y aviso" + NL)
FIX_HOOK_LIMITS = "- otro" + NL + HOOK_LIMITS_HEAD + " " + sample_of(HOOK_LIMITS, " ") + NL + NL + "### x" + NL
FIX_CLAUDE_ARCH = sample_of(CLAUDE_ARCH, " ") + NL + "4. `x`." + NL
FIX_CLAUDE_CONV = sample_of(CLAUDE_CONV) + NL + "- Un agente por archivo." + NL
FIX_CLAUDE_PLANNER = ("- `planner` (`_check_planner`; modo del hook). " + sample_of(CLAUDE_PLANNER, " ") + NL + "- Es una heuristica." + NL)
FIX_CLAUDE_C06 = ("  - Sprint s3, tarjeta c06 (" + sample_of(CLAUDE_C06, NL + "    ") + ")" + NL + "  - Alta de la Fase 13B." + NL)
FIX_HISTORY = ("### A" + chr(0xF1) + "adido (Sprint s3, tarjeta c06, guarda de escritura de los agentes)" + NL + NL + sample_of(HISTORY_PIECES, NL) + NL)
FIX_BACKLOG = "## Pendientes del sprint s3 / c06 (2026-12-25)" + NL + NL + sample_of(BACKLOG_PIECES, NL) + NL + NL + "## Orden sugerido" + NL
FIX_GUIDE = sample_of(GUIDE_PIECES) + NL + "4. Abre la sesion." + NL

TARGETS = (
    Target("hook_table", "README tabla del hook", hook_table_frags, table_of(HOOK_TABLE), hygiene_old, stale=HOOK_TABLE_STALE, fixture=FIX_HOOK_TABLE),
    Target("hook_modes", "README modos planner y docs", hook_modes_frags, table_of(HOOK_MODES), hygiene_old, stale=HOOK_MODES_STALE,
           fixture=FIX_HOOK_MODES),
    Target("hook_limits", "README limites de planner y docs", hook_limits_frags, table_of(HOOK_LIMITS), hygiene_old,
           unverified=HOOK_LIMITS_UNVERIFIED, fixture=FIX_HOOK_LIMITS),
    Target("catalog", "README Catalogo", readme_frags(T_CATALOG), table_of(CATALOG), hygiene_old,
           fixture=md_of((T_CATALOG, sample_of(CATALOG, NL)))),
    Target("project", "README Nivel por proyecto", readme_frags(T_PROJECT), table_of(PROJECT), hygiene_old, stale=PROJECT_STALE,
           fixture=md_of((T_PROJECT, sample_of(PROJECT, NL)))),
    Target("flow_limits", "README Limites del flujo de producto", readme_frags(T_FLOW_LIMITS), table_of(FLOW_LIMITS), hygiene_old,
           stale=FLOW_LIMITS_STALE, unverified=(("la guarda del agente de planes", r"est. sin verificar en Claude Code real \(G1\)"),),
           fixture=md_of((T_FLOW_LIMITS, "- " + sample_of(FLOW_LIMITS, " ")))),
    Target("release_limits", "README Limites del release", readme_frags(T_RELEASE_LIMITS), table_of(RELEASE_LIMITS), hygiene_old,
           stale=RELEASE_LIMITS_STALE, fixture=md_of((T_RELEASE_LIMITS, "- " + sample_of(RELEASE_LIMITS, " ")))),
    Target("structure", "README Estructura", readme_frags(p11.T_STRUCTURE), table_of(STRUCTURE), hygiene_old,
           fixture=md_of((p11.T_STRUCTURE, sample_of(STRUCTURE)))),
    Target("tests", "README Pruebas", readme_frags(p11.T_TESTS), table_of(TESTS), hygiene_old,
           fixture=md_of((p11.T_TESTS, sample_of(TESTS)))),
    Target("claude_arch", "CLAUDE.md Arquitectura", claude_arch_frags, table_of(CLAUDE_ARCH), hygiene_old, stale=CLAUDE_ARCH_STALE,
           fixture=FIX_CLAUDE_ARCH),
    Target("claude_conv", "CLAUDE.md Convenciones", claude_conv_frags, table_of(CLAUDE_CONV), hygiene_old, stale=CLAUDE_CONV_STALE,
           fixture=FIX_CLAUDE_CONV),
    Target("claude_planner", "CLAUDE.md bullet planner", claude_planner_frags, table_of(CLAUDE_PLANNER), hygiene_old,
           stale=CLAUDE_PLANNER_STALE, unverified=CLAUDE_PLANNER_UNVERIFIED, fixture=FIX_CLAUDE_PLANNER),
    Target("claude_c06", "CLAUDE.md c06", claude_c06_frags, table_of(CLAUDE_C06), hygiene_old, stale=CLAUDE_C06_STALE,
           unverified=CLAUDE_C06_UNVERIFIED, fixture=FIX_CLAUDE_C06),
    Target("history", "HISTORY.md c06", history_frags, table_of(HISTORY_PIECES), hygiene_new,
           fixture="# Historial" + NL + NL + "## [Sin publicar]" + NL + NL + FIX_HISTORY + NL + "## 2026-11-19" + NL),
    Target("backlog", "backlog s3 / c06", backlog_frags, table_of(BACKLOG_PIECES), hygiene_old, fixture=FIX_BACKLOG),
    Target("guide", "guia de verificacion", guide_frags, table_of(GUIDE_PIECES), hygiene_old, stale=GUIDE_STALE, fixture=FIX_GUIDE),
)
PATHS = {"hook_table": README, "hook_modes": README, "hook_limits": README, "catalog": README, "project": README, "flow_limits": README,
         "release_limits": README, "structure": README, "tests": README, "claude_arch": CLAUDE_MD, "claude_conv": CLAUDE_MD,
         "claude_planner": CLAUDE_MD, "claude_c06": CLAUDE_MD, "history": HISTORY, "backlog": BACKLOG, "guide": GUIDE}


# --- comprobaciones globales -----------------------------------------------------------------------------------------------
STALE_ANYWHERE = re.compile(
    r"sin cablear|NO est. cablead|no est. cablead|tampoco est. cablead|hasta cablearlo|"
    r"sin guarda de escritura|sin guarda `hooks:`|no tiene guarda de escritura|cuatro agentes con guarda|s.lo los cuatro agentes|"
    r"CINCO copias|PROJECT_COPIES = 5|PROJECT_COPIES. 5 a 4|"
    r"hoy los limita|agente de notas, PENDIENTE|agente de planes sin guarda\)", re.I)

REMISSION_WINDOW = 400  # la remision `tarjeta c06` debe estar en los N caracteres que siguen a la frase vieja


def claude_history_problems(md):
    """CLAUDE.md: todo bullet que conserve una frase vieja (planner sin cablear, cuatro agentes con guarda, cinco copias) como historia debe
    llevar la remision `tarjeta c06` (vigente desde la tarjeta c06: ...)."""
    out = []
    for item in re.split(r"\n(?=  - |- |\d\. )", md):
        f = flat(item)
        for m in STALE_ANYWHERE.finditer(f):
            if "tarjeta c06" not in f[m.end():m.end() + REMISSION_WINDOW]:
                out.append("CLAUDE.md: frase vieja sin la remision a la tarjeta c06 en los %d caracteres siguientes: %r"
                           % (REMISSION_WINDOW, f[max(0, m.start() - 40):m.end() + 40]))
    return out


def readme_stale_problems(md):
    """README: ninguna frase vieja vigente (el README no lleva historia)."""
    out = []
    for m in STALE_ANYWHERE.finditer(flat(md)):
        out.append("README: frase vieja: %r" % flat(md)[max(0, m.start() - 40):m.end() + 40])
    return out


def code_truth_problems():
    """Los conteos y el cableado salen del codigo: si cambian, la documentacion debe cambiar."""
    out = []
    if (mr.PROJECT_COPIES, mr.PROJECT_TREE) != (3, 5):
        out.append("PROJECT_COPIES y PROJECT_TREE son %r (deben ser 3 y 5)" % ((mr.PROJECT_COPIES, mr.PROJECT_TREE),))
    if nm.GUARDED.get(A) != "planner" or nm.GUARDED.get(W) != "docs":
        out.append("names.GUARDED no cablea %s a planner y %s a docs" % (A, W))
    if len(nm.GUARDED) != 6:
        out.append("names.GUARDED no tiene seis agentes")
    for name, mode in ((A, "planner"), (W, "docs")):
        text = read_text(os.path.join(ROOT, "agents", name + ".md"))
        if 'agent_guard.py" ' + mode + "'" not in text:
            out.append("agents/%s.md no trae el hook en modo %s" % (name, mode))
    return out


# --- pruebas ----------------------------------------------------------------------------------------------------------------
class RealDocuments(unittest.TestCase):
    """El texto real de la documentacion de c06."""

    def test_every_target_is_documented(self):
        for t in TARGETS:
            with self.subTest(target=t.key):
                self.assertEqual(t.problems(read_text(PATHS[t.key])), [])

    def test_claude_md_keeps_no_current_old_claim(self):
        self.assertEqual(claude_history_problems(read_text(CLAUDE_MD)), [])

    def test_the_readme_has_no_old_claim(self):
        self.assertEqual(readme_stale_problems(read_text(README)), [])

    def test_the_plan_exists(self):
        self.assertTrue(os.path.isfile(PLAN))

    def test_no_personal_paths_in_the_documents(self):
        for path in (README, CLAUDE_MD, HISTORY, BACKLOG, GUIDE):
            with self.subTest(path=os.path.basename(path)):
                self.assertIsNone(p9.PERSONAL.search(read_text(path)))


class CodeTruth(unittest.TestCase):
    def test_the_counts_and_the_wiring_come_from_the_code(self):
        self.assertEqual(code_truth_problems(), [])

    def test_the_check_catches_a_change(self):
        from unittest import mock
        with mock.patch.object(mr, "PROJECT_COPIES", 5):
            self.assertNotEqual(code_truth_problems(), [])
        with mock.patch.object(nm, "GUARDED", {k: v for k, v in nm.GUARDED.items() if k != W}):
            self.assertNotEqual(code_truth_problems(), [])


def inject(t, extra):
    """La muestra del objetivo con `extra` dentro de su bloque."""
    frag = t.frags(t.fixture)[0]
    return t.fixture.replace(frag, frag + NL + NL + extra + NL, 1)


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

    def test_every_unverified_item_dies_when_removed(self):
        for t in TARGETS:
            for label, rx in t.unverified:
                with self.subTest(target=t.key, item=label):
                    mutated = t.mutate(t.fixture, rx)
                    self.assertIn("%s: falta (sin verificar): %s" % (t.label, label), t.problems(mutated))

    def test_a_sentence_about_the_real_claude_code_needs_the_unverified_mark(self):
        for t in TARGETS:
            with self.subTest(target=t.key):
                mutated = inject(t, "El efecto en Claude Code real esta comprobado y verificado en una sesion.")
                self.assertNotEqual(t.problems(mutated), [])

    def test_the_old_wording_is_caught(self):
        for t in TARGETS:
            for rx, label, sample in t.stale:
                with self.subTest(target=t.key, stale=label):
                    mutated = inject(t, sample)
                    self.assertNotEqual(mutated, t.fixture)
                    self.assertTrue(any("conserva texto viejo" in p for p in t.problems(mutated)), sample)

    def test_a_guard_sold_as_a_sandbox_is_caught(self):
        for t in TARGETS:
            with self.subTest(target=t.key):
                mutated = inject(t, "La guarda es un sandbox: ningun agente puede escribir fuera de lo previsto.")
                self.assertTrue(any("sandbox" in p for p in t.problems(mutated)), t.key)
        self.assertEqual(sandbox_problems("x", "Es una heuristica, no un sandbox."), [])
        self.assertEqual(sandbox_problems("x", "No cierra el riesgo: queda mitigado."), [])

    def test_hygiene_is_checked(self):
        for t in TARGETS:
            with self.subTest(target=t.key):
                mutated = inject(t, "C:" + chr(92) + "Users" + chr(92) + "x")
                self.assertNotEqual(t.problems(mutated), [])

    def test_a_promise_is_caught(self):
        for t in TARGETS:
            with self.subTest(target=t.key):
                mutated = inject(t, "Ahorra tokens y baja el costo " + "un 40 " + "%.")
                self.assertNotEqual(t.problems(mutated), [])

    def test_the_history_head_names_the_sprint_and_the_card(self):
        t = next(x for x in TARGETS if x.key == "history")
        for old, new in (("Sprint s3", "Sprint s2"), ("tarjeta c06", "tarjeta c05")):
            with self.subTest(old=old):
                mutated = t.fixture.replace(old, new, 1)
                self.assertNotEqual(mutated, t.fixture)
                self.assertEqual(history_frags(mutated), [])
                self.assertEqual(t.problems(mutated), ["%s: falta la seccion o el bloque" % t.label])

    def test_the_history_entry_must_be_in_the_unreleased_section(self):
        t = next(x for x in TARGETS if x.key == "history")
        self.assertNotEqual(t.problems(t.fixture.replace("## [Sin publicar]", "## [Otra]", 1)), [])

    def test_the_history_entry_has_no_percent_sign(self):
        t = next(x for x in TARGETS if x.key == "history")
        mutated = t.fixture.replace("Verificado por modulos, sin suite completa.", "Avance: 94 %. Verificado por modulos, sin suite completa.", 1)
        self.assertNotEqual(mutated, t.fixture)
        self.assertTrue(any("porcentaje" in p for p in t.problems(mutated)))

    def test_the_claude_bullet_is_found_by_its_prefix(self):
        self.assertEqual(len(claude_c06_frags(FIX_CLAUDE_C06)), 1)
        self.assertEqual(len(claude_c06_frags(FIX_CLAUDE_C06.replace("tarjeta c06", "tarjeta c05"))), 0)

    def test_the_blocks_are_found_by_their_anchors(self):
        for frags, fixture in ((hook_table_frags, FIX_HOOK_TABLE), (hook_modes_frags, FIX_HOOK_MODES), (hook_limits_frags, FIX_HOOK_LIMITS),
                               (claude_arch_frags, FIX_CLAUDE_ARCH), (claude_conv_frags, FIX_CLAUDE_CONV),
                               (claude_planner_frags, FIX_CLAUDE_PLANNER), (backlog_frags, FIX_BACKLOG), (guide_frags, FIX_GUIDE)):
            with self.subTest(frags=frags):
                self.assertEqual(len(frags(fixture)), 1)
                self.assertEqual(frags("nada"), [])

    def test_a_bullet_with_an_old_claim_needs_the_card_reference(self):
        old = "  - Fase 13A, T12: el agente de planes sin guarda `hooks:` podria escribir." + NL
        self.assertNotEqual(claude_history_problems(old), [])
        self.assertEqual(claude_history_problems(old.rstrip() + " (vigente desde la tarjeta c06: guarda cableada)." + NL), [])
        far = old.rstrip() + " " + "x " * (REMISSION_WINDOW // 2 + 50) + "(vigente desde la tarjeta c06: guarda cableada)." + NL
        self.assertNotEqual(claude_history_problems(far), [])
        before = "  - Sprint s3, tarjeta c06: guarda. " + "x " * 50 + "El agente de planes sin guarda `hooks:` podria escribir." + NL
        self.assertNotEqual(claude_history_problems(before), [])
        self.assertNotEqual(claude_history_problems("- El modo `planner` NO esta cableado en ningun agente." + NL), [])
        for stale in ("Quedan: guarda real para los agentes (hoy los limita solo su prompt).",
                      "El control real seria una guarda en el agente de notas, PENDIENTE.",
                      "La misma exposicion (agente de planes sin guarda) sigue ABIERTA."):
            with self.subTest(stale=stale):
                self.assertNotEqual(claude_history_problems("  - " + stale + NL), [])
                self.assertEqual(claude_history_problems("  - " + stale + " (vigente desde la tarjeta c06: cableada)." + NL), [])
                self.assertNotEqual(readme_stale_problems(stale), [])
        self.assertNotEqual(readme_stale_problems("El agente no tiene guarda de escritura."), [])
        self.assertEqual(readme_stale_problems("El agente tiene guarda de escritura."), [])


if __name__ == "__main__":
    unittest.main()
