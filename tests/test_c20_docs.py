"""Pruebas de la documentacion de la tarjeta c20 (forma `sprint dashboard`; comprobaciones estaticas, solo biblioteca estandar).

Fijan lo que escribe la documentacion de la tarjeta c20 del sprint s2 (plan docs/plans/2026-12-24-c20-dashboard-refresco.md):
README ("Dashboard del proyecto" con su entrada del indice, las filas de `/sl-sprint` y `sprint` en "Comandos", "Estructura" y
"Pruebas"), CLAUDE.md (la forma en "Comandos", el parrafo Dashboard y el bullet `Sprint s2, tarjeta c20`), HISTORY.md (la entrada de
[Sin publicar]) y la seccion 11 del plan. Si falta algo del texto real, la prueba falla con un mensaje que dice que falta. No
escriben ningun texto: solo lo exigen.

Decisiones declaradas:
  * D10 = forma de `/sl-sprint`: `dashboard` NO es un subcomando ni una skill ni un archivo gestionado nuevo. Esta prueba lo ata al
    codigo: `dashboard` esta en `sl_cli.SPRINT_MODES` y NO en `sl_cli.COMMANDS`, `launcher.SUBCOMMANDS` ni `build_commands.COMMANDS`, y
    los conteos 39 gestionados, arbol de 41 y 26 skills (tests/managed_ref.py) no cambian.
  * F3 = pisar sin copia es una DESVIACION de la tarjeta (pedia un destino propio con marcador): cada documento la declara.
  * El `Alcance:` se compara DESPUES de escribir (la skill): se fija en el bullet de CLAUDE.md y en la seccion 11 del plan.
  * Higiene: sin promesas ni porcentajes (`promise_hits` de tests/test_levels.py), sin rutas personales, sin dar por probado el
    navegador real ni Claude Code real (G1) y sin credenciales con forma de tal.

Reutilizan la maquinaria de tests/test_phase11_docs.py (`Target`, `drop`, `md_of`, `bullet_of`, `readme_frags`) y de
tests/test_phase12_docs.py (`claude_bullets`). Cada objetivo trae un texto de muestra sintetico (`fixture`) que lo satisface: las
pruebas de mutacion EJECUTAN el verificador sobre la muestra y sobre sus mutantes (sin cada pieza, con una pieza dicha como probada,
con una frase vieja). Las pruebas del texto real aplican los mismos verificadores a los documentos.

Son pruebas de PRESENCIA de frases: no impiden anadir texto que las contradiga (el propio README lo declara como limite).

Aqui no se escribe ningun nombre de agente. El archivo es ASCII: los acentos van como `.` dentro de las expresiones regulares o como
`chr(...)`. Todo lo que se lee de los documentos es dato.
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
import managed_ref as mr  # noqa: E402
import names as nm  # noqa: E402,F401  (los nombres de agente salen de aqui; este archivo no escribe ninguno)
import sl_cli  # noqa: E402
import test_phase8_readme as p8r  # noqa: E402
import test_phase9_docs as p9  # noqa: E402
import test_phase11_docs as p11  # noqa: E402
import test_phase12_docs as p12  # noqa: E402
from test_levels import promise_hits  # noqa: E402
from test_phase5_docs import read_text  # noqa: E402

README = p11.README
CLAUDE_MD = p11.CLAUDE_MD
HISTORY = p11.HISTORY
PLAN = os.path.join(ROOT, "docs", "plans", "2026-12-24-c20-dashboard-refresco.md")

NL = p11.NL
UNVERIFIED = p9.UNVERIFIED
T_COMMANDS, T_STRUCTURE, T_TESTS = p11.T_COMMANDS, p11.T_STRUCTURE, p11.T_TESTS
T_DASH = "Dashboard del proyecto"
Target, md_of, bullet_of, readme_frags = p11.Target, p11.md_of, p11.bullet_of, p11.readme_frags
hygiene_readme, hygiene_notes, hygiene_history = p11.hygiene_readme, p11.hygiene_notes, p11.hygiene_history
claude_bullets = p12.claude_bullets
flat = p9.flat

PLAN_NAME = r"2026-12-24-c20-dashboard-refresco"
BRANCH = r"card/s2-c20-dashboard-refresco-una-accion"

_claude_c20_all = claude_bullets(r"Sprint s2, tarjeta c20\b", 1)


def claude_c20_frags(md):
    """El bullet `Sprint s2, tarjeta c20` de CLAUDE.md. Las lineas CONDICIONES y LIMITES de c19 van ahora ANTES de este bullet,
    asi que no hace falta cortar nada."""
    return list(_claude_c20_all(md))


claude_c20_frags.expected = 1


# --- higiene propia de c20 ---------------------------------------------------------------------------------------------------
# Ninguna frase da por probado el navegador real (o la pagina dibujada por uno).
BROWSER_PROVEN = re.compile(r"navegador real[^.]{0,80}(?:verificad|probad|comprobad)|(?:verificad|probad|comprobad)[^.]{0,80}navegador real", re.I)
SECRET_RX = re.compile(r"\b[A-Za-z0-9]{32,}\b")


def browser_problems(label, text):
    out = []
    for sentence in re.split(r"(?<=[.!?])\s+|\n\n", text):
        if BROWSER_PROVEN.search(sentence) and not UNVERIFIED.search(sentence) \
                and not re.search(r"\b(?:no|ninguna|nada)\b[^.]{0,80}(?:probad|comprobad|prob.|verific)", sentence, re.I):
            out.append("%s: da por probado el navegador real sin la marca: %r" % (label, flat(sentence)[:80]))
    return out


def secret_problems(label, text):
    return ["%s: contiene una cadena alfanumerica larga (podria ser una credencial)" % label] if SECRET_RX.search(text) else []


def hygiene_dash(label, text):
    """Secciones del README de c20: higiene del README, sin promesas ni porcentajes, sin navegador real dado por probado."""
    problems = list(hygiene_readme(label, text))
    if promise_hits(text):
        problems.append("%s: promesas o porcentajes: %s" % (label, promise_hits(text)))
    return problems + browser_problems(label, text) + secret_problems(label, text)


def hygiene_dash_notes(label, text):
    """CLAUDE.md, el plan y partes del README que cuentan pruebas: higiene de notas mas el navegador real."""
    return list(hygiene_notes(label, text)) + browser_problems(label, text) + secret_problems(label, text)


def hygiene_dash_history(label, text):
    return list(hygiene_history(label, text)) + browser_problems(label, text) + secret_problems(label, text)


# --- extraccion de los bloques ------------------------------------------------------------------------------------------------
CLAUDE_CMD_LINE_RX = re.compile(r"^python -I -B tools/sl_cli\.py --target DIR sprint dashboard$", re.M)


def claude_cmd_frags(md):
    """CLAUDE.md, seccion Comandos: el parrafo `Dashboard (sprint s2, tarjeta c20; ...)`. La linea `sl_cli ... sprint dashboard` se
    comprueba aparte (`CLAUDE_CMD_LINE_RX`)."""
    para = re.search(r"^Dashboard \(sprint s2, tarjeta c20;.*?(?=\n\n|\Z)", md, re.S | re.M)
    return [para.group(0)] if para else []


claude_cmd_frags.expected = 1


def history_frags(md):
    """El cuerpo de la entrada `### Anadido (Sprint s2, tarjeta c20, ...)` de la seccion [Sin publicar]."""
    head_rx = r"^### A" + chr(0xF1) + r"adido \(Sprint s2, tarjeta c20[^)]*\)[^\n]*$"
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


def plan_frags(md):
    """La seccion 11 del plan (estado y notas de cierre), hasta el final."""
    m = re.search(r"^## 11\. Estado y notas de cierre[^\n]*\n.*\Z", md, re.S | re.M)
    return [m.group(0)] if m else []


plan_frags.expected = 1


# --- tablas de piezas (etiqueta, regex sobre el texto aplanado) --------------------------------------------------------------
README_DASH_REQUIRED = (
    # D10: forma de /sl-sprint, sin subcomando ni skill nuevos
    ("la forma /sl-sprint dashboard y sl_cli sprint dashboard",
     r"`/sl-sprint dashboard` \(`sl_cli sprint dashboard`, forma de un subcomando existente: sin subcomando ni skill nuevos\)"),
    ("pagina HTML sin scripts, estilos ni enlaces ni recursos externos", r"HTML sin scripts, estilos ni enlaces y sin recursos externos"),
    ("los textos de las tarjetas salen escapados", r"salen escapados"),
    # un paso, sin huella, sin git, sin pregunta
    ("de un paso: sin huella, sin pregunta y sin git", r"Es de un paso: sin huella, sin pregunta y sin git"),
    ("se abre a mano en el navegador", r"abre a mano `\.synclayer/dashboard\.html` en el navegador"),
    # no se actualiza sola
    ("la pagina no se actualiza sola y que comandos no la regeneran",
     r"\*\*La p.gina no se actualiza sola\*\*: `move`, `next`, `start` y `close` no la regeneran"),
    ("hay que volver a escribir el comando", r"vuelve a escribir el comando"),
    ("refleja el arbol de trabajo de la rama actual", r"Refleja el .rbol de trabajo de la rama actual, no la rama de integraci.n"),
    # que escribe
    ("escribe una sola ruta, dentro de la carpeta que git ignora", r"Escribe una sola ruta, `\.synclayer/dashboard\.html`, dentro de la carpeta que git ignora"),
    ("nunca escribe docs/product, product.json ni tarjetas, sin red ni procesos",
     r"Nunca escribe `docs/product`, `product\.json` ni tarjetas, y no abre red ni lanza procesos"),
    # F5
    ("solo escribe con el .gitignore exacto", r"S.lo escribe si `\.synclayer/\.gitignore` es exactamente el byte `\*` y un salto de l.nea"),
    ("F5: sin .gitignore exacto sale 1, mensaje fijo y no escribe ni crea nada",
     r"si falta o es distinto, sale con c.digo 1, imprime un mensaje fijo y no escribe ni crea nada \(ni la carpeta `\.synclayer` ni su `\.gitignore`\)"),
    ("crear el .gitignore a mano, /sl-clear tambien", r"Cr.alo a mano con `\*` y un salto de l.nea \(`/sl-clear` tambi.n lo crea"),
    ("la sesion en la raiz del proyecto", r"si no es la ra.z del proyecto \(por ejemplo, una subcarpeta\) sale con c.digo 1 sin escribir; si el shell est. en la ra.z de OTRO proyecto"),
    # salida
    ("consola: solo lineas fijas", r"s.lo l.neas fijas: `Alcance:`, `Gitignore de \.synclayer:`, `Escrito: \.synclayer/dashboard\.html`"),
    ("Escrito siempre relativa y --show-paths no cambia nada", r"siempre relativa; `--show-paths` no cambia nada"),
    ("Estado del producto, Generado en UTC y Nota", r"`Estado del producto:`, `Generado:` \(hora UTC\) y `Nota:`"),
    ("nunca un titulo, una clave ni otro dato del producto", r"Nunca un t.tulo, una clave de tarjeta ni otro dato del producto"),
    ("product.json ausente o invalido: exit 0 y la pagina se escribe", r"Con `product\.json` ausente o inv.lido sale con c.digo 0: la p.gina se escribe igual"),
    # limites
    ("L1: una dashboard.html ajena se reemplaza sin copia, decision del propietario",
     r"Una `dashboard\.html` ajena se reemplaza\.\*\*.{0,200}se reemplaza sin copia y sin mirar su contenido \(decisi.n del propietario\)"),
    ("no se toca un enlace, una carpeta ni un archivo con mas de un enlace duro",
     r"No se toca un enlace, una carpeta ni un archivo con m.s de un enlace duro"),
    ("L4: exacto no prueba que la pagina no este versionada", r"`exacto` no prueba que la p.gina no est. versionada"),
    ("L4: git add -f, POSIBLE y no comprobado contra un clon real", r"`git add -f`.{0,200}POSIBLE, no comprobado contra un clon real"),
    ("L2: ventana residual entre la ultima comprobacion y el reemplazo",
     r"Ventana residual\.\*\* Entre la .ltima comprobaci.n y el reemplazo un cambio puede colarse"),
    ("L2: un Ctrl+C puede dejar un temporal huerfano", r"Ctrl\+C.{0,80}temporal hu.rfano"),
    ("datos del repositorio, posiblemente de un tercero, sin verificar", r"Datos sin verificar\.\*\* La p.gina muestra datos del repositorio, posiblemente de un tercero"),
    ("sin huella ni regla ask, impacto acotado", r"Sin huella ni regla `ask`.{0,200}acotado a un archivo ignorado y regenerable"),
    ("reinstalar para que lleguen las skills", r"s.lo llegan a `~/\.claude/skills/` al reinstalar con `install\.ps1`"),
    ("pruebas de comportamiento y de presencia, no un control", r"Son de comportamiento.{0,160}no son un control"),
    ("sin verificar: el navegador real", r"Sin verificar: c.mo dibuja la p.gina un navegador real"),
    ("sin verificar: el modelo real siguiendo la skill (G1)", r"el modelo real siguiendo la skill \(G1\)"),
    ("sin verificar: la rama POSIX, PowerShell 7 y la suite completa", r"la rama POSIX, PowerShell 7 .{0,40}y la suite completa"),
)
README_DASH_STALE = (
    (r"(?i:s.lo se reemplaza si empieza por el marcador)", "reemplazo solo con marcador (F3 = pisar)", "Solo se reemplaza si empieza por el marcador."),
    (r"se actualiza sola tras cada", "refresco automatico", "La pagina se actualiza sola tras cada `move`."),
    (r"nuevo subcomando `?dashboard`?", "dashboard como subcomando nuevo (D10)", "El nuevo subcomando `dashboard` genera la pagina."),
)
README_DASH_UNVERIFIED = (
    ("los datos del repositorio sin verificar", r"Datos sin verificar"),
    ("el navegador real, el modelo real y la rama POSIX", r"Sin verificar: c.mo dibuja la p.gina un navegador real"),
)

README_CMD_REQUIRED = (
    ("fila de /sl-sprint nombra dashboard, un solo paso y sin commit",
     r"\| `/sl-sprint` y `/synclayer-sprint` \|[^|]*`dashboard` genera o refresca la p.gina `\.synclayer/dashboard\.html` en un solo paso, sin commit"),
    ("fila de /sl-sprint remite a Dashboard del proyecto", r"\| `/sl-sprint` y `/synclayer-sprint` \|[^|]*\(ver .Dashboard del proyecto.\)"),
    ("fila de /sl-sprint: con dashboard solo escribe .synclayer/dashboard.html",
     r"\| `/sl-sprint` y `/synclayer-sprint` \|[^|]*\|[^|]*con `dashboard`, s.lo `\.synclayer/dashboard\.html` \|"),
    ("fila del subcomando sprint nombra dashboard, un paso y sin huella",
     r"\| `sprint` \|[^|]*`dashboard` escribe la p.gina del Dashboard \(un paso, sin huella\)"),
    ("fila del subcomando sprint: con dashboard solo escribe .synclayer/dashboard.html",
     r"\| `sprint` \|[^|]*\|[^|]*con `dashboard`, s.lo `\.synclayer/dashboard\.html` \|"),
)
README_CMD_STALE = (
    (r"\| `dashboard` \|", "dashboard como fila propia de subcomando (D10)", "| `dashboard` | Genera la pagina | Nada |"),
)
README_STRUCTURE_REQUIRED = (
    ("test_sl_dashcmd.py: sl_cli sprint dashboard", r"test_sl_dashcmd\.py.{0,60}`sl_cli sprint dashboard`"),
    ("test_sl_dashcmd.py: .synclayer/dashboard.html y .gitignore exacto", r"test_sl_dashcmd\.py.{0,200}`\.synclayer/dashboard\.html`, `\.gitignore` exacto"),
    ("test_dash_git.py: git real en un repositorio temporal", r"test_dash_git\.py.{0,200}git real en un repositorio temporal aislado"),
    ("test_dash_git.py: se salta sin git", r"test_dash_git\.py.{0,260}se salta sin git"),
)
README_TESTS_REQUIRED = (
    ("la tarjeta c20 y la forma sprint dashboard", r"La tarjeta c20 \(forma `sprint dashboard`\) suma `tests/test_sl_dashcmd\.py`"),
    ("test_dash_git.py con git real aislado, se salta sin git",
     r"`tests/test_dash_git\.py` \(git real en un repositorio temporal aislado; se salta sin git\)"),
    ("se verifican por modulos, sin suite completa, navegador real sin probar",
     r"se verifican por m.dulos, no con una suite completa, y el navegador real no se prob."),
)

CLAUDE_CMD_REQUIRED = (
    ("D10: forma de UN paso, sin huella, sin git, sin pregunta y sin subcomando nuevo",
     r"forma de UN paso, sin huella, sin git, sin pregunta y sin subcomando nuevo"),
    ("escribe solo .synclayer/dashboard.html con write_data_file",
     r"escribe S.LO `<ra.z>/\.synclayer/dashboard\.html`.{0,160}con `ui_config\.write_data_file`"),
    ("F5: solo con el .gitignore exacto, si no exit 1 y no crea nada",
     r"s.lo si el `\.gitignore` de `\.synclayer` es exacto \(`\*` y LF; si no, exit 1 y no crea nada\)"),
    ("--cwd debe ser la raiz del proyecto", r"`--cwd` debe ser la ra.z del proyecto"),
    ("no se actualiza sola, se regenera con /sl-sprint dashboard", r"La p.gina no se actualiza sola: se regenera con `/sl-sprint dashboard`"),
    ("remite al bullet c20 y al README", r"bullet .Sprint s2, tarjeta c20. de .Comportamientos no obvios. y en `README\.md` \(.Dashboard del proyecto.\)"),
)
CLAUDE_CMD_STALE = (
    (r"(?i:forma de DOS pasos)", "dos pasos (es de uno)", "Forma de DOS pasos con huella."),
)
CLAUDE_C20_REQUIRED = (
    ("plan de la tarjeta", PLAN_NAME),
    ("rama de la tarjeta", BRANCH),
    ("trabajo de sprint, no de un plan por fases", r"trabajo de sprint, NO de un plan por fases"),
    ("sin subcomando, skill ni archivo gestionado nuevos: conteos 12, 13, 39, 41 y 26",
     r"NO a.ade subcomando, skill ni archivo gestionado: siguen doce subcomandos, trece comandos, 39 gestionados, .rbol de 41 y veinti.{0,2}is skills"),
    ("cambian solo las dos skills de sprint y el manifiesto", r"cambian s.lo `skills/\(sl\|synclayer\)-sprint/SKILL\.md`.{0,80}y el manifiesto"),
    ("D10 del propietario = forma de /sl-sprint", r"D10 del propietario = forma de `/sl-sprint`, `sl_cli sprint dashboard`"),
    ("el lanzador no cambia", r"`synclayer/launcher\.py` no cambia"),
    ("un solo paso, sin huella, sin git y sin AskUserQuestion", r"Un solo paso, sin huella, sin git y sin `AskUserQuestion`"),
    ("escribe solo .synclayer/dashboard.html y nunca docs/product",
     r"escribe S.LO `<ra.z>/\.synclayer/dashboard\.html` y nunca `docs/product`"),
    ("las piezas de sl_cli", r"`_dash_target_ok\(dest\)`, `_dash_write\(root, page\)` y `_sprint_dashboard\(root\)`"),
    ("DASH_STATE_TEXTS", r"`DASH_STATE_TEXTS`"),
    ("los codigos literales siguen en 0, 1 y 2", r"c.digos literales de `sl_cli` siguen siendo 0, 1 y 2"),
    ("el despacho va antes de _backlog_load y sin producto sale 0", r"despacho va en `cmd_sprint` ANTES de `_backlog_load`.{0,200}sale 0"),
    ("la raiz solo sale de _resolve_project y --cwd igual a la raiz", r"`_cwd_is_root`.{0,200}la ra.z s.lo sale de `_resolve_project`"),
    ("F5: no escribe y NO crea .synclayer ni su .gitignore", r"F5: no escribe y NO crea `\.synclayer` ni su `\.gitignore`"),
    ("los datos salen solo de _dash_collect y nunca _dash_load", r"datos salen S.LO de `_dash_collect\(root\)` \(nunca `_dash_load`\)"),
    ("UNA llamada a write_data_file con check", r"UNA llamada `ui_config\.write_data_file\(folder, DASH_PAGE_FILE, page, check\)`"),
    ("F3 = PISAR, decision del propietario contra la recomendacion del plan",
     r"F3 = PISAR \(decisi.n del propietario, confirmada dos veces y contra la recomendaci.n del plan\)"),
    ("F3: la tarjeta pedia destino propio con marcador, desviacion declarada",
     r"la tarjeta ped.a .destino propio con marcador.: desviaci.n declarada"),
    ("F3: no lee el contenido del destino, una ajena se reemplaza sin copia",
     r"NO lee su contenido, as. que una `dashboard\.html` ajena \(sin `PAGE_PREFIX`\) se reemplaza sin copia"),
    ("F6 y F7: cualquier rama, sin refresco automatico",
     r"F6: sirve en cualquier rama.{0,80}F7: no hay refresco autom.tico \(`move`, `next`, `start` y `close` no la regeneran\)"),
    ("consola: solo lineas fijas, en orden", r"s.lo l.neas fijas, en este orden: `Alcance: proyecto <ruta>`, `Gitignore de \.synclayer: exacto`"),
    ("consola: Escrito relativa y --show-paths no cambia nada", r"siempre relativa; `--show-paths` no cambia nada"),
    ("consola: nunca un dato del producto", r"Nunca un t.tulo, clave de tarjeta, problema, mensaje ni versi.n del producto"),
    ("la skill: sin bloques de git, GIT_LINES en 22", r"sin bloques de git \(`GIT_LINES` sigue en 22"),
    ("la skill rechaza RELEASE_LINES y BOARD_ALLOWED", r"siguen rechazando `RELEASE_LINES` y `BOARD_ALLOWED`"),
    ("la skill: timeout 60000 y en primer plano", r"`timeout: 60000` y en primer plano"),
    ("SP_BLOCKS pasa de 32 a 33", r"`SP_BLOCKS` de `tests/test_commands\.py` pasa de 32 a 33 bloques"),
    ("edita la plantilla y regenera", r"Edita la plantilla y regenera \(`python -B tools/build_commands\.py`, luego `python -B tools/build_manifest\.py`\)"),
    ("pruebas test_sl_dashcmd y test_dash_git", r"`tests\.test_sl_dashcmd` \(59.{0,1500}`tests\.test_dash_git` \(8; git REAL"),
    ("no se corrio la suite completa ni tests.test_sl_cli entero", r"No se corri. la suite completa ni `tests\.test_sl_cli` entero"),
    ("L1: pisar un archivo ajeno sin copia", r"\(L1\) F3 = pisar: un archivo ajeno llamado `dashboard\.html` en `\.synclayer` se reemplaza sin copia"),
    ("L2: ventana residual entre check y os.replace", r"\(L2\) ventana residual entre la .ltima comprobaci.n \(`check`\) y `os\.replace`"),
    ("L2: temporal huerfano y _same_identity con st_ino 0", r"temporal hu.rfano; `_same_identity` acepta `st_ino` 0"),
    ("L4: exacto no significa no versionada", r"\(L4\) `exacto` dice que el `\.gitignore` es el esperado, NUNCA que la p.gina no est. versionada"),
    ("L4: git add -f, POSIBLE y no comprobado contra un clon real", r"`git add -f`.{0,200}\(POSIBLE, no comprobado contra un clon real\)"),
    ("el Alcance de la skill se compara despues de escribir", r"comparaci.n de `Alcance:` de la skill ocurre DESPU.S de escribir en esta forma"),
    ("los datos son del repositorio y salen sin verificar", r"los datos son del repositorio y salen sin verificar"),
    ("el navegador real sin verificar: V1 y V2 de c19, G1", r"no se verific. c.mo la dibuja uno real \(V1 y V2 de c19, G1\)"),
    ("H1: el modelo podria ejecutarla sin que el usuario la pida", r"H1: el modelo podr.a ejecutarla por el lanzador sin que el usuario la pida"),
    ("impacto acotado a un archivo ignorado y regenerable", r"impacto acotado a un archivo ignorado y regenerable"),
    ("pruebas de comportamiento y de presencia, no un control",
     r"pruebas de comportamiento \(hook de eventos y git real\) y de PRESENCIA de frases para la skill, no un control"),
    ("reinstalar con install.ps1", r"reinstalar con `install\.ps1`"),
    ("revision del agente de seguridad sin Critical, High ni Medium y la ultima pasada sin re-revisar",
     r"`" + nm.SECURITY + r"` sin Critical, High ni Medium \(4 Low.{0,200}NO fue re-revisada"),
    ("sin verificar: el modelo real (G1), la rama POSIX, PowerShell 7 y la suite completa",
     r"Sin verificar: el modelo real siguiendo la skill \(G1\), la rama POSIX, PowerShell 7, la suite completa"),
)
CLAUDE_C20_STALE = (
    (r"F3 = (?:a\b|\(a\)|crear copia|respaldar)", "F3 distinto de pisar", "F3 = (a) respaldar la ajena antes de pisarla."),
    (r"(?i:sin commitear al escribir esta entrada[^.]{0,40}forma de dos pasos)", "dos pasos", "Sin commitear al escribir esta entrada: forma de dos pasos."),
)
CLAUDE_C20_UNVERIFIED = (
    ("el navegador real sin verificar", r"la p.gina se abre a mano en un navegador"),
    ("el modelo real, la rama POSIX y la suite completa", r"Sin verificar: el modelo real siguiendo la skill"),
)
HISTORY_REQUIRED = (
    ("la forma sprint dashboard de /sl-sprint", r"forma `sprint dashboard` de `/sl-sprint`"),
    ("FR-13 y NFR-09", r"FR-13 y NFR-09"),
    ("el plan de la tarjeta", PLAN_NAME),
    ("la rama de la tarjeta", BRANCH),
    ("D10: sin subcomando, skill ni archivo gestionado nuevos", r"D10\): forma de un subcomando existente, sin subcomando, skill ni archivo gestionado nuevos"),
    ("un paso, sin huella, sin git y sin pregunta", r"\(un paso, sin huella, sin git y sin pregunta\)"),
    ("escribe solo .synclayer/dashboard.html, nunca docs/product",
     r"escribe S.LO `\.synclayer/dashboard\.html` con `ui_config\.write_data_file`; nunca toca `docs/product`"),
    ("F5: sin .gitignore exacto sale 1 y no crea nada", r"si falta o es distinto, sale 1 con un mensaje fijo y no crea nada"),
    ("--cwd debe ser la raiz del proyecto", r"`--cwd` debe ser la ra.z del proyecto"),
    ("producto ausente o invalido: exit 0 y la pagina lo muestra", r"Con `product\.json` ausente o inv.lido sale 0 y la p.gina muestra el estado inv.lido"),
    ("consola: solo lineas fijas",
     r"s.lo l.neas fijas \(`Alcance:`, `Gitignore de \.synclayer:`, `Escrito:`, `Estado del producto:`, `Generado:` y `Nota:`\), nunca un dato del producto"),
    ("la pagina no se actualiza sola", r"La p.gina no se actualiza sola \(`move`, `next`, `start` y `close` no la regeneran\)"),
    ("F3: pisar la ajena sin copia, contra la recomendacion del plan",
     r"Decisi.n F3 del propietario, contra la recomendaci.n del plan: una `dashboard\.html` ajena existente \(sin el marcador\) se REEMPLAZA sin copia"),
    ("F3: la tarjeta pedia destino propio con marcador, desviacion declarada", r"destino propio con marcador.{0,20}desviaci.n declarada"),
    ("conteos: 39 gestionados, arbol de 41 y veintiseis skills", r"39 gestionados, .rbol de 41, veinti.{0,2}is skills"),
    ("pruebas nuevas", r"`tests/test_sl_dashcmd\.py` \(59\) y `tests/test_dash_git\.py` \(8, git real; se salta sin git\)"),
    ("L1: el archivo ajeno se pisa sin copia", r"el archivo ajeno se pisa sin copia"),
    ("L2: ventana residual entre la ultima comprobacion y el reemplazo", r"ventana residual entre la .ltima comprobaci.n y el reemplazo"),
    ("L4: exacto no prueba que la pagina no este versionada, git add -f POSIBLE",
     r"`exacto` no prueba que la p.gina no est. versionada.{0,160}`git add -f`, POSIBLE, no comprobado"),
    ("los datos son del repositorio y salen sin verificar", r"los datos son del repositorio y salen sin verificar"),
    ("sin verificar: el navegador real, el modelo real (G1), POSIX, PowerShell 7 y la suite completa",
     r"el navegador real, el modelo real siguiendo la skill \(G1\), la rama POSIX, PowerShell 7 y la suite completa"),
    ("reinstalar con install.ps1", r"reinstalar con `install\.ps1`"),
    ("la ultima pasada de correcciones no fue re-revisada", r"la .ltima pasada de correcciones no fue re-revisada"),
    ("verificado por modulos, sin suite completa", r"Verificado por m.dulos, sin suite completa"),
)
HISTORY_STALE = (
    (r"(?i:F3[^.]{0,60}destino propio con marcador \(recomendaci.n\))", "F3 con destino propio como lo hecho", "F3: destino propio con marcador (recomendacion)."),
)
PLAN_REQUIRED = (
    ("no cambia el avance de PLAN.md ni del README", r"No cambia el avance de `PLAN\.md` ni del README"),
    ("D10: sin subcomando, skill ni archivo gestionado nuevos; conteos 39, 41 y 26",
     r"forma `sprint dashboard` \(D10, sin subcomando, skill ni archivo gestionado nuevos; conteos 39, 41 y 26 sin cambio"),
    ("cambian solo las dos skills de sprint y el manifiesto", r"cambian s.lo las dos skills de sprint y el manifiesto"),
    ("un paso, sin huella, sin git; escribe solo .synclayer/dashboard.html", r"Un paso, sin huella, sin git; escribe s.lo `\.synclayer/dashboard\.html`"),
    ("F3 = (b) pisar contra la recomendacion, desviacion declarada",
     r"F3 = \(b\) pisar \(decisi.n del propietario, contra la recomendaci.n; la tarjeta dec.a .destino propio con marcador.: desviaci.n declarada\)"),
    ("F5: con el .gitignore ausente o distinto no se escribe ni se crea nada",
     r"Con el `\.gitignore` ausente o distinto no se escribe ni se crea nada \(F5\)"),
    ("no se corrio la suite completa ni tests.test_sl_cli entero", r"No se corri. la suite completa ni `tests\.test_sl_cli` entero"),
    ("L1: pisar un archivo ajeno no deja copia", r"L1: pisar un archivo ajeno \(F3\) no deja copia"),
    ("L2: ventana residual entre check y os.replace", r"L2: ventana residual entre `check` y `os\.replace`"),
    ("L4: exacto no significa no versionado", r"L4: `exacto` no significa .no versionado."),
    ("L4: git add -f, POSIBLE y no comprobado contra un clon real", r"`git add -f`.{0,200}\(POSIBLE, no comprobado contra un clon real\)"),
    ("el Alcance de la skill se compara despues de escribir", r"La comparaci.n de `Alcance:` de la skill ocurre despu.s de escribir"),
    ("datos del repositorio sin verificar y pagina sin verificar en un navegador real (V1 y V2 de c19, G1)",
     r"Datos del repositorio sin verificar; p.gina sin verificar en un navegador real \(V1 y V2 de c19, G1\)"),
    ("la rama POSIX, PowerShell 7 y la suite completa sin verificar", r"la rama POSIX, PowerShell 7 y\s+la suite completa sin verificar"),
    ("la ultima pasada de correcciones no fue re-revisada", r"La .ltima pasada de correcciones NO fue re-revisada"),
    ("las skills nuevas llegan al reinstalar con install.ps1", r"al reinstalar con `install\.ps1`"),
)
PLAN_STALE = (
    (r"F3 = \(a\)", "F3 = (a) dicho como lo hecho", "F3 = (a) destino propio con marcador."),
)
PLAN_UNVERIFIED = (
    ("datos, navegador real, POSIX, PowerShell 7 y suite completa", r"Datos del repositorio sin verificar"),
)

# --- muestras sinteticas ------------------------------------------------------------------------------------------------------
FIX_README_DASH = """Una pagina estatica de solo lectura con el estado del producto. La genera `/sl-sprint dashboard` (`sl_cli sprint dashboard`, forma de
un subcomando existente: sin subcomando ni skill nuevos). Es una pagina HTML sin scripts, estilos ni enlaces y sin recursos externos; los
titulos y demas textos de las tarjetas salen escapados.

**Generarla y refrescarla.** Escribe `/sl-sprint dashboard` desde la raiz del proyecto y abre a mano `.synclayer/dashboard.html` en el
navegador. Es de un paso: sin huella, sin pregunta y sin git. **La pagina no se actualiza sola**: `move`, `next`, `start` y `close` no la
regeneran; tras cambiar el estado de una tarjeta, vuelve a escribir el comando. Refleja el arbol de trabajo de la rama actual, no la rama de
integracion.

**Que escribe y que no.** Escribe una sola ruta, `.synclayer/dashboard.html`, dentro de la carpeta que git ignora. Nunca escribe
`docs/product`, `product.json` ni tarjetas, y no abre red ni lanza procesos. Solo escribe si `.synclayer/.gitignore` es exactamente el byte
`*` y un salto de linea; si falta o es distinto, sale con codigo 1, imprime un mensaje fijo y no escribe ni crea nada (ni la carpeta
`.synclayer` ni su `.gitignore`). Crealo a mano con `*` y un salto de linea (`/sl-clear` tambien lo crea, pero ademas escribe un traspaso).
El proyecto sale de la carpeta actual del shell: si no es la raiz del proyecto (por ejemplo, una subcarpeta) sale con codigo 1 sin escribir; si el shell esta en la raiz de OTRO proyecto con `.synclayer/.gitignore` exacto, la pagina se escribe alli.

**Salida.** La consola imprime solo lineas fijas: `Alcance:`, `Gitignore de .synclayer:`, `Escrito: .synclayer/dashboard.html` (siempre
relativa; `--show-paths` no cambia nada), `Estado del producto:`, `Generado:` (hora UTC) y `Nota:`. Nunca un titulo, una clave de tarjeta
ni otro dato del producto. Con `product.json` ausente o invalido sale con codigo 0: la pagina se escribe igual.

**Limites y no verificado.**

- **Una `dashboard.html` ajena se reemplaza.** Si ya existe un archivo con ese nombre que no lo escribio SyncLayer, se reemplaza sin copia
  y sin mirar su contenido (decision del propietario). No se toca un enlace, una carpeta ni un archivo con mas de un enlace duro.
- **`exacto` no prueba que la pagina no este versionada.** Con `git add -f` se pisaria un archivo versionado. POSIBLE, no comprobado contra
  un clon real.
- **Ventana residual.** Entre la ultima comprobacion y el reemplazo un cambio puede colarse; un Ctrl+C puede dejar un temporal huerfano.
- **Datos sin verificar.** La pagina muestra datos del repositorio, posiblemente de un tercero.
- **Sin huella ni regla `ask`.** El impacto esta acotado a un archivo ignorado y regenerable.
- **Instalacion.** Las skills de sprint regeneradas solo llegan a `~/.claude/skills/` al reinstalar con `install.ps1`.
- **Pruebas.** Son de comportamiento y, para la skill, de presencia de frases: no son un control.
- Sin verificar: como dibuja la pagina un navegador real, el modelo real siguiendo la skill (G1), la rama POSIX, PowerShell 7 y la suite
  completa.
"""
FIX_README_CMD = """| Comando | Que hace | Cambia algo |
|---|---|---|
| `/sl-sprint` y `/synclayer-sprint` | Sprint; `dashboard` genera o refresca la pagina `.synclayer/dashboard.html` en un solo paso, sin commit (ver "Dashboard del proyecto") | `docs/product/`; con `dashboard`, solo `.synclayer/dashboard.html` |

| Subcomando | Que hace | Escribe |
|---|---|---|
| `sprint` | Sprint; `dashboard` escribe la pagina del Dashboard (un paso, sin huella) | `product.json`; con `dashboard`, solo `.synclayer/dashboard.html` |
"""
FIX_README_STRUCTURE = """    test_sl_dashcmd.py   Flujo de producto: `sl_cli sprint dashboard` (c20; escritor de `.synclayer/dashboard.html`, `.gitignore` exacto)
    test_dash_git.py     Flujo de producto: contra git real en un repositorio temporal aislado (se salta sin git)
"""
FIX_README_TESTS = ("La tarjeta c20 (forma `sprint dashboard`) suma `tests/test_sl_dashcmd.py` y `tests/test_dash_git.py` (git real en un repositorio "
                    "temporal aislado; se salta sin git): se verifican por modulos, no con una suite completa, y el navegador real no se probo.\n")
FIX_CLAUDE_CMD_LINE = "python -I -B tools/sl_cli.py --target DIR sprint dashboard"
FIX_CLAUDE_CMD_PARA = ("Dashboard (sprint s2, tarjeta c20; `sprint dashboard`): forma de UN paso, sin huella, sin git, sin pregunta y sin subcomando nuevo; lee "
                       "`docs/product` y escribe SOLO `<raiz>/.synclayer/dashboard.html` con `ui_config.write_data_file`, y solo si el `.gitignore` de "
                       "`.synclayer` es exacto (`*` y LF; si no, exit 1 y no crea nada). `--cwd` debe ser la raiz del proyecto. La pagina no se actualiza "
                       "sola: se regenera con `/sl-sprint dashboard`. Detalle en el bullet \u00abSprint s2, tarjeta c20\u00bb de \u00abComportamientos no obvios\u00bb "
                       "y en `README.md` (\u00abDashboard del proyecto\u00bb).")
FIX_CLAUDE_CMD = FIX_CLAUDE_CMD_PARA + NL
FIX_CLAUDE = """  - Sprint s2, tarjeta c20 (plan `docs/plans/2026-12-24-c20-dashboard-refresco.md`, rama `card/s2-c20-dashboard-refresco-una-accion`; trabajo de
    sprint, NO de un plan por fases; NO anade subcomando, skill ni archivo gestionado: siguen doce subcomandos, trece comandos, 39 gestionados,
    arbol de 41 y veintiseis skills; cambian solo `skills/(sl|synclayer)-sprint/SKILL.md` (regeneradas) y el manifiesto): D10 del propietario =
    forma de `/sl-sprint`, `sl_cli sprint dashboard`; `synclayer/launcher.py` no cambia. Un solo paso, sin huella, sin git y sin `AskUserQuestion`;
    escribe SOLO `<raiz>/.synclayer/dashboard.html` y nunca `docs/product`.
    Piezas: `_dash_target_ok(dest)`, `_dash_write(root, page)` y `_sprint_dashboard(root)`; la tabla `DASH_STATE_TEXTS`. Los codigos literales de
    `sl_cli` siguen siendo 0, 1 y 2.
    Contrato: (1) el despacho va en `cmd_sprint` ANTES de `_backlog_load`: con `product.json` ausente sale 0; (2) `--cwd` debe ser la raiz
    (`_cwd_is_root`); la raiz solo sale de `_resolve_project`; (3) imprime el estado y, si no es `exacto`, exit 1 ANTES de leer el producto (F5: no
    escribe y NO crea `.synclayer` ni su `.gitignore`); (4) los datos salen SOLO de `_dash_collect(root)` (nunca `_dash_load`); (5) UNA llamada
    `ui_config.write_data_file(folder, DASH_PAGE_FILE, page, check)`; (6) F3 = PISAR (decision del propietario, confirmada dos veces y contra la
    recomendacion del plan): NO lee su contenido, asi que una `dashboard.html` ajena (sin `PAGE_PREFIX`) se reemplaza sin copia; la tarjeta pedia
    "destino propio con marcador": desviacion declarada; (7) F6: sirve en cualquier rama; F7: no hay refresco automatico (`move`, `next`, `start`
    y `close` no la regeneran).
    Consola (F1, F2): solo lineas fijas, en este orden: `Alcance: proyecto <ruta>`, `Gitignore de .synclayer: exacto`, `Escrito:
    .synclayer/dashboard.html` (siempre relativa; `--show-paths` no cambia nada). Nunca un titulo, clave de tarjeta, problema, mensaje ni version
    del producto.
    Skill: sin bloques de git (`GIT_LINES` sigue en 22; las skills de sprint siguen rechazando `RELEASE_LINES` y `BOARD_ALLOWED`); `timeout: 60000` y
    en primer plano. `SP_BLOCKS` de `tests/test_commands.py` pasa de 32 a 33 bloques. Edita la plantilla y regenera (`python -B tools/build_commands.py`,
    luego `python -B tools/build_manifest.py`).
    Pruebas, cada modulo por separado: `tests.test_sl_dashcmd` (59: x), `tests.test_dash_git` (8; git REAL en un repositorio temporal). No se corrio la
    suite completa ni `tests.test_sl_cli` entero.
    LIMITES (no los documentes como resueltos): (L1) F3 = pisar: un archivo ajeno llamado `dashboard.html` en `.synclayer` se reemplaza sin copia;
    (L2) ventana residual entre la ultima comprobacion (`check`) y `os.replace`: un Ctrl+C puede dejar un temporal huerfano; `_same_identity` acepta
    `st_ino` 0; (L4) `exacto` dice que el `.gitignore` es el esperado, NUNCA que la pagina no este versionada: con `git add -f` se pisaria un
    archivo versionado (POSIBLE, no comprobado contra un clon real); la comparacion de `Alcance:` de la skill ocurre DESPUES de escribir en esta
    forma; los datos son del repositorio y salen sin verificar; la pagina se abre a mano en un navegador y no se verifico como la dibuja uno real
    (V1 y V2 de c19, G1); H1: el modelo podria ejecutarla por el lanzador sin que el usuario la pida (impacto acotado a un archivo ignorado y
    regenerable); son pruebas de comportamiento (hook de eventos y git real) y de PRESENCIA de frases para la skill, no un control; las skills nuevas
    solo llegan al reinstalar con `install.ps1`. Revision: `@REV@` por tarea y `@SEC@` sin Critical, High ni Medium (4 Low: x); la ultima pasada
    de correcciones NO fue re-revisada. Sin verificar: el modelo real siguiendo la skill (G1), la rama POSIX, PowerShell 7, la suite completa.
"""
FIX_CLAUDE = FIX_CLAUDE.replace("@REV@", nm.REVIEWER).replace("@SEC@", nm.SECURITY)
FIX_HISTORY = """### A""" + chr(0xF1) + """adido (Sprint s2, tarjeta c20, refresco del Dashboard)

- 2026-12-24: c20, forma `sprint dashboard` de `/sl-sprint` (FR-13 y NFR-09; plan `docs/plans/2026-12-24-c20-dashboard-refresco.md`, rama
  `card/s2-c20-dashboard-refresco-una-accion`). Decision del propietario (D10): forma de un subcomando existente, sin subcomando, skill ni
  archivo gestionado nuevos. `sl_cli sprint dashboard` (un paso, sin huella, sin git y sin pregunta) escribe SOLO `.synclayer/dashboard.html`
  con `ui_config.write_data_file`; nunca toca `docs/product`. Si falta o es distinto, sale 1 con un mensaje fijo y no crea nada. `--cwd` debe
  ser la raiz del proyecto. Con `product.json` ausente o invalido sale 0 y la pagina muestra el estado invalido. La consola imprime solo lineas
  fijas (`Alcance:`, `Gitignore de .synclayer:`, `Escrito:`, `Estado del producto:`, `Generado:` y `Nota:`), nunca un dato del producto. La
  pagina no se actualiza sola (`move`, `next`, `start` y `close` no la regeneran). Decision F3 del propietario, contra la recomendacion del plan:
  una `dashboard.html` ajena existente (sin el marcador) se REEMPLAZA sin copia; la tarjeta pedia "destino propio con marcador", desviacion
  declarada. Siguen (39 gestionados, arbol de 41, veintiseis skills). Pruebas nuevas: `tests/test_sl_dashcmd.py` (59) y
  `tests/test_dash_git.py` (8, git real; se salta sin git). Limites sin verificar: el archivo ajeno se pisa sin copia; ventana residual entre la
  ultima comprobacion y el reemplazo; `exacto` no prueba que la pagina no este versionada (con `git add -f`, POSIBLE, no comprobado); los datos
  son del repositorio y salen sin verificar; el navegador real, el modelo real siguiendo la skill (G1), la rama POSIX, PowerShell 7 y la suite
  completa. Las skills nuevas solo llegan tras reinstalar con `install.ps1`. Revision: la ultima pasada de correcciones no fue re-revisada.
  Verificado por modulos, sin suite completa.
"""
FIX_PLAN = """## 11. Estado y notas de cierre (2026-12-24)

Estado: T1 a T4 hechas. No cambia el avance de `PLAN.md` ni del README (trabajo de sprint).

Resultado: forma `sprint dashboard` (D10, sin subcomando, skill ni archivo gestionado nuevos; conteos 39, 41 y 26 sin cambio; cambian solo las
dos skills de sprint y el manifiesto). Un paso, sin huella, sin git; escribe solo `.synclayer/dashboard.html`. F3 = (b) pisar (decision del
propietario, contra la recomendacion; la tarjeta decia "destino propio con marcador": desviacion declarada). Con el `.gitignore` ausente o
distinto no se escribe ni se crea nada (F5).

No se corrio la suite completa ni `tests.test_sl_cli` entero.

Revision: La ultima pasada de correcciones NO fue re-revisada.

Limites declarados:
- L1: pisar un archivo ajeno (F3) no deja copia.
- L2: ventana residual entre `check` y `os.replace`.
- L4: `exacto` no significa "no versionado": con `git add -f` se pisaria un archivo versionado (POSIBLE, no comprobado contra un clon real).
- La comparacion de `Alcance:` de la skill ocurre despues de escribir.
- Datos del repositorio sin verificar; pagina sin verificar en un navegador real (V1 y V2 de c19, G1); la rama POSIX, PowerShell 7 y
  la suite completa sin verificar; las skills nuevas llegan a `~/.claude/skills/` al reinstalar con `install.ps1`.
"""

TARGETS = (
    Target("readme_dash", "README Dashboard del proyecto", readme_frags(T_DASH), README_DASH_REQUIRED, hygiene_dash,
           stale=README_DASH_STALE, unverified=README_DASH_UNVERIFIED, fixture=md_of((T_DASH, FIX_README_DASH))),
    Target("readme_cmd", "README Comandos", readme_frags(T_COMMANDS), README_CMD_REQUIRED, hygiene_dash,
           stale=README_CMD_STALE, fixture=md_of((T_COMMANDS, FIX_README_CMD))),
    Target("readme_structure", "README Estructura", readme_frags(T_STRUCTURE), README_STRUCTURE_REQUIRED, hygiene_dash_notes,
           fixture=md_of((T_STRUCTURE, FIX_README_STRUCTURE))),
    Target("readme_tests", "README Pruebas", readme_frags(T_TESTS), README_TESTS_REQUIRED, hygiene_dash_notes,
           fixture=md_of((T_TESTS, FIX_README_TESTS))),
    Target("claude_cmd", "CLAUDE.md Comandos", claude_cmd_frags, CLAUDE_CMD_REQUIRED, hygiene_dash_notes,
           stale=CLAUDE_CMD_STALE, fixture=FIX_CLAUDE_CMD),
    Target("claude_c20", "CLAUDE.md c20", claude_c20_frags, CLAUDE_C20_REQUIRED, hygiene_dash_notes,
           stale=CLAUDE_C20_STALE, unverified=CLAUDE_C20_UNVERIFIED, fixture=FIX_CLAUDE),
    Target("history", "HISTORY.md c20", history_frags, HISTORY_REQUIRED, hygiene_dash_history, stale=HISTORY_STALE,
           fixture="# Historial" + NL + NL + "## [Sin publicar]" + NL + NL + FIX_HISTORY + NL + "## 2026-11-19" + NL),
    Target("plan", "plan c20 seccion 11", plan_frags, PLAN_REQUIRED, hygiene_dash_notes, stale=PLAN_STALE, unverified=PLAN_UNVERIFIED,
           fixture="# Plan" + NL + NL + FIX_PLAN),
)
PATHS = {"readme_dash": README, "readme_cmd": README, "readme_structure": README, "readme_tests": README,
         "claude_cmd": CLAUDE_MD, "claude_c20": CLAUDE_MD, "history": HISTORY, "plan": PLAN}


# --- comprobaciones globales ---------------------------------------------------------------------------------------------------
def readme_index_problems(md):
    """El indice enlaza la seccion nueva y su titulo `## ...` aparece una sola vez."""
    out = []
    if len(re.findall(r"^## " + re.escape(T_DASH) + r"\s*$", md, re.M)) != 1:
        out.append("README: falta la seccion unica '## %s'" % T_DASH)
    if len(re.findall(r"^- \[" + re.escape(T_DASH) + r"\]\(#dashboard-del-proyecto\)\s*$", md, re.M)) != 1:
        out.append("README: el indice no enlaza una sola vez '%s' (#dashboard-del-proyecto)" % T_DASH)
    return out


def code_truth_problems():
    """D10 atado al codigo: `dashboard` es un modo de `sprint`, no un subcomando ni una skill ni un archivo gestionado."""
    out = []
    if "dashboard" not in sl_cli.SPRINT_MODES:
        out.append("dashboard no esta en sl_cli.SPRINT_MODES")
    if "dashboard" in sl_cli.COMMANDS:
        out.append("dashboard es un subcomando de sl_cli (D10 dice que no)")
    if "dashboard" in p8r.launcher.SUBCOMMANDS:
        out.append("dashboard esta en launcher.SUBCOMMANDS (D10 dice que no)")
    if "dashboard" in bc.COMMANDS:
        out.append("dashboard es un comando de build_commands (D10 dice que no)")
    if (len(bc.COMMANDS), len(sl_cli.COMMANDS)) != (14, 13):
        out.append("los conteos de comandos y subcomandos cambiaron: %d y %d (deben ser 14 y 13: con `planner` de c34)" % (len(bc.COMMANDS), len(sl_cli.COMMANDS)))
    if (mr.MANAGED_FILES, mr.INSTALLED_TREE, len(mr.SKILL_PATHS)) != (41, 43, 28):
        out.append("los conteos gestionados cambiaron: %r (deben ser 41, 43 y 28: con `planner` de c34)" % ((mr.MANAGED_FILES, mr.INSTALLED_TREE, len(mr.SKILL_PATHS)),))
    return out


# --- pruebas ------------------------------------------------------------------------------------------------------------------
class RealDocuments(unittest.TestCase):
    """El texto real de la documentacion de c20."""

    def test_every_target_is_documented(self):
        for t in TARGETS:
            with self.subTest(target=t.key):
                self.assertEqual(t.problems(read_text(PATHS[t.key])), [])

    def test_the_sl_cli_line_is_in_claude_commands(self):
        self.assertTrue(CLAUDE_CMD_LINE_RX.search(read_text(CLAUDE_MD)))

    def test_the_readme_index_and_title(self):
        self.assertEqual(readme_index_problems(read_text(README)), [])

    def test_no_credential_shaped_text_in_the_documents(self):
        for path in (README, CLAUDE_MD, HISTORY, PLAN):
            with self.subTest(path=os.path.basename(path)):
                self.assertEqual(secret_problems(os.path.basename(path), read_text(path)), [])

    def test_the_plan_exists(self):
        self.assertTrue(os.path.isfile(PLAN))


class CodeTruth(unittest.TestCase):
    """D10 y los conteos salen del codigo: si cambian, esta prueba falla."""

    def test_dashboard_is_a_sprint_mode_and_not_a_command(self):
        self.assertEqual(code_truth_problems(), [])


def inject(t, extra):
    """La muestra del objetivo con `extra` dentro de su bloque. El bloque de `claude_cmd` es UN parrafo que termina en una linea en
    blanco, asi que el texto va antes de su ultima frase y no despues."""
    frag = t.frags(t.fixture)[0]
    if t.key == "claude_cmd":
        return t.fixture.replace("Detalle en", extra + " Detalle en", 1)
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

    def test_every_unverified_item_dies_when_removed_or_said_as_proven(self):
        for t in TARGETS:
            for label, rx in t.unverified:
                with self.subTest(target=t.key, item=label):
                    mutated = t.mutate(t.fixture, rx)
                    self.assertIn("%s: falta (sin verificar): %s" % (t.label, label), t.problems(mutated))
                    item = bullet_of(NL.join(t.frags(t.fixture)), rx)
                    if item is None:
                        # el bloque no son vinetas (CLAUDE.md, plan): se prueba sobre la frase que casa
                        m = re.search(r"[^.]*" + rx + r"[^.]*\.?", flat(NL.join(t.frags(t.fixture))), re.I)
                        self.assertIsNotNone(m)
                        item = m.group(0)
                    self.assertTrue(UNVERIFIED.search(item), item)

    def test_the_old_wording_is_caught(self):
        for t in TARGETS:
            for rx, label, sample in t.stale:
                with self.subTest(target=t.key, stale=label):
                    mutated = inject(t, sample)
                    self.assertNotEqual(mutated, t.fixture)
                    self.assertTrue(any("conserva texto viejo" in p for p in t.problems(mutated)), sample)

    def test_hygiene_is_checked(self):
        for t in TARGETS:
            for extra in ("El navegador real dibuja la pagina bien: verificado.", "C:" + chr(92) + "Users" + chr(92) + "x"):
                with self.subTest(target=t.key, extra=extra[:30]):
                    mutated = inject(t, extra)
                    self.assertNotEqual(t.problems(mutated), [])

    def test_a_promise_is_caught(self):
        for key in ("readme_dash", "readme_cmd"):
            t = next(x for x in TARGETS if x.key == key)
            frag = t.frags(t.fixture)[0]
            with self.subTest(target=key):
                mutated = t.fixture.replace(frag, frag + NL + NL + "Ahorra tokens y reduce el costo en un 40 %." + NL, 1)
                self.assertNotEqual(t.problems(mutated), [])

    def test_a_credential_is_caught_everywhere(self):
        for t in TARGETS:
            with self.subTest(target=t.key):
                mutated = inject(t, "La key es " + "a1B2" * 9 + ".")
                self.assertTrue(any("contiene" in p for p in t.problems(mutated)))
        self.assertEqual(secret_problems("x", "El id de la lista son 24 hexadecimales."), [])

    def test_the_browser_claim_needs_the_unverified_mark(self):
        self.assertEqual(browser_problems("x", "Sin verificar: como dibuja la pagina un navegador real."), [])
        self.assertEqual(browser_problems("x", "El navegador real no se probo."), [])
        for sample in ("La pagina esta verificada en un navegador real.", "Probado en un navegador real: se ve bien.",
                       "El navegador real la dibuja bien, comprobado."):
            with self.subTest(sample=sample):
                self.assertNotEqual(browser_problems("x", sample), [], sample)

    def test_the_history_entry_has_no_percent_sign(self):
        t = next(x for x in TARGETS if x.key == "history")
        mutated = t.fixture.replace("Verificado por modulos, sin suite completa.", "Avance: 94 %. Verificado por modulos, sin suite completa.", 1)
        self.assertNotEqual(mutated, t.fixture)
        self.assertTrue(any("porcentaje" in p for p in t.problems(mutated)))

    def test_the_history_entry_must_be_in_the_unreleased_section(self):
        t = next(x for x in TARGETS if x.key == "history")
        self.assertNotEqual(t.problems(t.fixture.replace("## [Sin publicar]", "## [Otra]", 1)), [])

    def test_the_history_head_names_the_sprint_and_the_card(self):
        t = next(x for x in TARGETS if x.key == "history")
        for old, new in (("Sprint s2", "Sprint s1"), ("tarjeta c20", "tarjeta c19")):
            with self.subTest(old=old):
                mutated = t.fixture.replace(old, new, 1)
                self.assertNotEqual(mutated, t.fixture)
                self.assertEqual(history_frags(mutated), [])
                self.assertEqual(t.problems(mutated), ["%s: falta la seccion o el bloque" % t.label])

    def test_the_claude_bullet_is_found_by_its_prefix(self):
        self.assertEqual(len(claude_c20_frags(FIX_CLAUDE)), 1)
        self.assertEqual(len(claude_c20_frags(FIX_CLAUDE.replace("tarjeta c20", "tarjeta c19"))), 0)

    def test_the_claude_command_paragraph_is_found_by_its_prefix(self):
        self.assertEqual(len(claude_cmd_frags(FIX_CLAUDE_CMD)), 1)
        self.assertEqual(claude_cmd_frags(FIX_CLAUDE_CMD_PARA.replace("tarjeta c20", "tarjeta c19")), [])

    def test_the_claude_command_line_check(self):
        self.assertTrue(CLAUDE_CMD_LINE_RX.search("x\n" + FIX_CLAUDE_CMD_LINE + "\ny"))
        self.assertFalse(CLAUDE_CMD_LINE_RX.search(FIX_CLAUDE_CMD_LINE.replace("dashboard", "dashbord")))
        self.assertFalse(CLAUDE_CMD_LINE_RX.search("x\n" + FIX_CLAUDE_CMD_LINE + " --confirm HUELLA\ny"))

    def test_the_plan_section_is_found_by_its_title(self):
        self.assertEqual(len(plan_frags("# Plan\n\n" + FIX_PLAN)), 1)
        self.assertEqual(plan_frags("# Plan\n\n" + FIX_PLAN.replace("## 11.", "## 12.")), [])

    def test_the_readme_index_check(self):
        good = "- [%s](#dashboard-del-proyecto)\n## %s\n\nx\n" % (T_DASH, T_DASH)
        self.assertEqual(readme_index_problems(good), [])
        self.assertNotEqual(readme_index_problems(good.replace("- [%s](#dashboard-del-proyecto)\n" % T_DASH, "")), [])
        self.assertNotEqual(readme_index_problems(good + "\n## " + T_DASH + "\n\nz\n"), [])
        self.assertNotEqual(readme_index_problems(good.replace("## " + T_DASH, "### " + T_DASH)), [])

    def test_the_code_truth_check_catches_a_new_subcommand(self):
        from unittest import mock
        self.assertEqual(code_truth_problems(), [])
        with mock.patch.object(sl_cli, "COMMANDS", tuple(sl_cli.COMMANDS) + ("dashboard",)):
            self.assertNotEqual(code_truth_problems(), [])
        with mock.patch.object(sl_cli, "SPRINT_MODES", tuple(m for m in sl_cli.SPRINT_MODES if m != "dashboard")):
            self.assertNotEqual(code_truth_problems(), [])
        with mock.patch.object(mr, "MANAGED_FILES", mr.MANAGED_FILES + 1):
            self.assertNotEqual(code_truth_problems(), [])


if __name__ == "__main__":
    unittest.main()
