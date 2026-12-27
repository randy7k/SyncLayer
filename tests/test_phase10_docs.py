"""Pruebas de la documentacion de la Fase 10, T3 (comprobaciones estaticas, solo biblioteca estandar).

Fijan lo que escribira la documentacion de T3 sobre `/sl-clear` y `/synclayer-clear` (plan
docs/plans/2026-12-07-fase10-sl-clear.md, 3.9, Q18 y la seccion 7): README ("Comandos" con ocho comandos, siete subcomandos
y las tablas de codigos; "Limites de los comandos"; "Estructura"; "Instalacion"; "Pruebas"; "Mantenimiento"), la guia
docs/agentes.md, CLAUDE.md, HISTORY.md y el backlog. Mientras la documentacion no exista, fallan con un mensaje que dice
que falta. No escriben ningun texto: solo lo exigen.

Cada comprobacion es una funcion que recibe el texto, para alimentarla con textos mutados: el control de mutacion EJECUTA el
verificador sobre el mutante. Aqui no se escribe ningun nombre de agente (los de la guia se vigilan con `new_text_problems`
de test_phase8_docs). El archivo es ASCII: los acentos van como `.` dentro de las expresiones regulares o como `chr(...)`.
"""

import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import history_ref  # noqa: E402
import managed_ref as mr  # noqa: E402
import names as nm  # noqa: E402,F401  (los nombres de agente salen de aqui; este archivo no escribe ninguno)
import test_phase8_docs as p8  # noqa: E402
import test_phase8_readme as p8r  # noqa: E402
import test_phase9_docs as p9  # noqa: E402
from test_phase5_docs import read_text, section  # noqa: E402
from test_phase6_docs import claim_problems, outside_zones, proven_problems  # noqa: E402

README = os.path.join(ROOT, "README.md")
CLAUDE_MD = os.path.join(ROOT, "CLAUDE.md")
HISTORY = os.path.join(ROOT, "HISTORY.md")
GUIDE = os.path.join(ROOT, "docs", "agentes.md")
BACKLOG = os.path.join(ROOT, "docs", "plans", "2026-11-19-backlog-configuracion-y-reportes.md")

NL = chr(10)
COMMANDS_TITLE = "Comandos"
LIMITS_TITLE = "L" + chr(0xED) + "mites de los comandos"
STRUCTURE_TITLE = "Estructura"
INSTALL_TITLE = "Instalaci" + chr(0xF3) + "n"
TESTS_TITLE = "Pruebas"
MAINTENANCE_TITLE = "Mantenimiento"
TIMELINE = "L" + chr(0xED) + "nea de tiempo y avance"
UNVERIFIED = p9.UNVERIFIED
PERCENT = re.compile(r"\d\s*%")

flat = p9.flat


def drop(text, rx):
    """El texto sin ninguna coincidencia de `rx` (se repite hasta que no quede ninguna; sin distinguir mayusculas)."""
    for _ in range(12):
        new = re.sub(rx, "ZZ", text, flags=re.I | re.S)
        if new == text:
            break
        text = new
    return text


missing = p9.missing


def bullet_of(sec, rx):
    """La vineta (linea que empieza por `- `, con sus continuaciones) cuyo texto casa `rx`; None si ninguna."""
    for item in re.split(r"\n(?=- )", sec):
        if re.search(rx, flat(item), re.I):
            return item
    return None


# --- README: "Comandos" -------------------------------------------------------------------------------------------------
COMMANDS_REQUIRED = (
    # Fase 13A, T17: el README suma los tres comandos de producto (once comandos, diez subcomandos); lo fija tests/test_phase13a_docs.py.
    # Fase 13B, T10: el README suma `release` (doce comandos, once subcomandos); lo fija tests/test_phase13b_docs.py.
    # c05, T10a: suma `board` (trece comandos, doce subcomandos); lo fija tests/test_c05_docs.py.
    # c37: suma `planner` (catorce comandos, trece subcomandos); lo fija tests/test_c37_docs.py.
    ("son catorce comandos", r"\bSon catorce\b"),
    ("dieciseis skills", r"diecis.is skills"),
    ("clear es hibrida", r"h.brida.{0,300}clear|clear.{0,300}h.brida"),
    ("la fila de /sl-clear", r"`/sl-clear` y `/synclayer-clear`"),
    ("trece subcomandos de sl_cli", r"Los trece subcomandos de `tools/sl_cli\.py`"),
    ("handoff sin subcomando", r"`?handoff`? no tiene subcomando"),
    ("clear: dos pasos con huella", r"clear.{0,600}Huella del borrado"),
    ("clear: no ejecuta /clear", r"no ejecuta `?/clear`?"),
    ("clear: resume valida antes de leer", r"resume.{0,400}(valida|comprueba).{0,200}antes de leer|antes de leer.{0,400}resume"),
    ("clear: la vista previa precede a la lectura", r"vista previa.{0,300}(lee|leer|abre|abrir).{0,200}sl-handoff\.md"),
    ("clear: Conservar va primero", r"Conservar.{0,200}primer|primer.{0,200}Conservar"),
    ("clear: el segundo pase", r"segundo pase"),
    ("clear: intentos descartados", r"DESCARTADO"),
    ("clear: el borrado espera la respuesta", r"borrado.{0,300}(respuesta|AskUserQuestion)|(respuesta|AskUserQuestion).{0,300}borrado"),
)


def commands_problems(md):
    sec = section(md, COMMANDS_TITLE)
    if sec is None:
        return ["README: falta la seccion '%s'" % COMMANDS_TITLE]
    problems = missing(COMMANDS_REQUIRED, sec, "README Comandos: ")
    problems += ["README Comandos: " + p for p in p8r.table_problems(sec)]
    problems += p9.common_problems("README Comandos", sec)
    f = flat(sec)
    for stale in (r"\bSon siete\b", r"catorce skills", r"Las catorce skills"):
        if re.search(stale, f):
            problems.append("README Comandos: conserva la redaccion de la Fase 9: %r" % stale)
    return problems


# --- README: "Limites de los comandos" ----------------------------------------------------------------------------------
LIMITS_REQUIRED = (
    ("pruebas de presencia de frases (clear)", r"presencia de frases.{0,600}clear|clear.{0,600}presencia de frases"),
    ("el segundo pase es una instruccion", r"segundo pase.{0,300}instrucci.n"),
    ("el borrado no protege un archivo versionado",
     r"git add -f.{0,300}(no frena|no protege)|(no frena|no protege).{0,300}git add -f"),
    ("el marcador no acredita quien lo escribio", r"marcador.{0,300}(no qui.n lo escribi.|autenticidad)"),
    ("--cwd frente a la carpeta de arranque", r"--cwd.{0,400}carpeta.{0,40}(arranc|inici)|carpeta.{0,40}(arranc|inici).{0,400}--cwd"),
    ("$HOME frente a USERPROFILE en /sl-clear", r"\$HOME.{0,200}USERPROFILE.{0,600}clear|clear.{0,600}\$HOME.{0,200}USERPROFILE"),
    ("TOCTOU L1 del borrado", r"clear.{0,1800}ventana residual.{0,200}(sin verificar|TOCTOU)|L1.{0,200}TOCTOU.{0,300}clear"),
    ("*--confirm* cubre clear", r"`\*--confirm\*` cubre tambi.n `clear --confirm`"),
    ("las dos skills nuevas quedan reservadas", r"diecis.is nombres `sl-\*` y `synclayer-\*`"),
    ("el borrado de un archivo versionado queda pendiente en git", r"versionado.{0,300}git commit -a|git commit -a.{0,300}borrado"),
    # Fase 11 (C1): la ventana entre la vista previa y la lectura con la herramienta de archivo desaparece: `resume` lee solo con
    # `clear show` (T5, T6). Lo que queda de la ventana del borrado lo fija tests/test_phase11_docs.py.
    ("V6 del propietario", r"V6.{0,200}propietario|propietario.{0,200}V6"),
)

# Seccion 7 del plan: cada punto debe estar escrito como NO VERIFICADO, dentro de la misma vineta. (etiqueta, regex)
SECTION7 = (
    ("Agent map tras /clear", r"Agent map"),
    ("procesos y tareas en segundo plano tras /clear", r"segundo plano.{0,300}/clear|/clear.{0,300}segundo plano"),
    ("invocar una skill justo despues de /clear y reglas cargadas", r"(justo )?(despu.s|tras) de `?/clear`?.{0,300}reglas|reglas.{0,300}(despu.s|tras) de `?/clear`?"),
    ("AskUserQuestion en -p, SDK y subagentes", r"AskUserQuestion.{0,300}(SDK|subagente)"),
    ("directorio de trabajo del shell = carpeta de arranque", r"directorio de trabajo.{0,200}(arranc|inici)"),
    ("aviso de permiso del lanzador en esta skill", r"aviso de permiso"),
    ("el segundo pase detecta un descartado disfrazado", r"disfrazad"),
    ("save dentro del tope de escritura (20 KB)", r"20 KB"),   # Fase 11 (D41): el tope de escritura baja de 64 KB a 20 KB
)


def limits_problems(md):
    sec = section(md, LIMITS_TITLE)
    if sec is None:
        return ["README: falta la seccion '%s'" % LIMITS_TITLE]
    problems = missing(LIMITS_REQUIRED, sec, "README Limites: ")
    for label, rx in SECTION7:
        item = bullet_of(sec, rx)
        if item is None:
            problems.append("README Limites: falta (seccion 7 del plan): " + label)
        elif not UNVERIFIED.search(item):
            problems.append("README Limites: no dice 'sin verificar' (seccion 7 del plan): " + label)
    problems += p9.common_problems("README Limites", sec)
    return problems


# --- README: Estructura, Instalacion, Pruebas, Mantenimiento ------------------------------------------------------------
STRUCTURE_REQUIRED = (
    ("test_phase10_docs.py", r"test_phase10_docs\.py"),
    ("test_sl_clear.py", r"test_sl_clear\.py"),
    ("dieciseis skills", r"diecis.is skills"),
    ("plantilla clear.md", r"commands_src.{0,200}clear|clear\.md"),
)
INSTALL_REQUIRED = (
    ("%d archivos" % mr.MANAGED_FILES, r"\b%d archivos" % mr.MANAGED_FILES),
    ("arbol de %d" % mr.INSTALLED_TREE, r"\b%d archivos" % mr.INSTALLED_TREE),
    ("dieciseis skills", r"diecis.is skills"),
    ("quien reinstala ve 2 NUEVO", r"2 `?NUEVO`?"),
    ("las skills de clear no se transforman", r"clear.{0,300}(no se transform|sin transformar)|(no se transform|sin transformar).{0,300}clear"),
)
TESTS_REQUIRED = (
    ("Fase 10", r"Fase 10"),
    ("test_sl_clear.py", r"test_sl_clear\.py"),
    ("test_phase10_docs.py", r"test_phase10_docs\.py"),
)
MAINTENANCE_REQUIRED = (
    ("%d archivos gestionados" % mr.MANAGED_FILES, r"\b%d archivos gestionados" % mr.MANAGED_FILES),
    ("dieciseis skills", r"diecis.is skills"),
)
# Conteos viejos que no pueden quedar fuera de la linea de tiempo (la historia del avance los conserva a proposito).
STALE_COUNTS = (
    (r"(?<![\d.,])27 archivos", "27 archivos"),
    (r"\bcatorce (skills|nombres|archivos)", "catorce skills, nombres o archivos"),
    (r"\bLas catorce\b", "Las catorce"),
    (r"\bdoce de las catorce\b", "doce de las catorce"),
    (r"(?<![\d.,])29 archivos del \w+", "29 archivos del arbol"),
)


def layout_problems(md):
    problems = []
    for title, table in ((STRUCTURE_TITLE, STRUCTURE_REQUIRED), (INSTALL_TITLE, INSTALL_REQUIRED),
                         (TESTS_TITLE, TESTS_REQUIRED), (MAINTENANCE_TITLE, MAINTENANCE_REQUIRED)):
        sec = section(md, title)
        if sec is None:
            problems.append("README: falta la seccion '%s'" % title)
            continue
        problems += missing(table, sec, "README %s: " % title)
    body = md
    tl = section(md, TIMELINE)
    if tl:
        body = body.replace(tl, "")
    body = outside_zones(body)
    for rx, label in STALE_COUNTS:
        if re.search(rx, flat(body)):
            problems.append("README: conserva un conteo viejo: " + label)
    return problems


# --- guia docs/agentes.md (archivo gestionado y transformado) ------------------------------------------------------------
GUIDE_REQUIRED = (
    ("catorce comandos (la guia sumo `planner` en c37)", r"\bCatorce comandos\b|\bcatorce comandos\b"),
    ("/sl-clear", r"`/sl-clear`"),
    ("/sl-clear resume", r"`/sl-clear resume`"),
    ("el prefijo /synclayer-clear", r"/synclayer-clear"),
    ("veintiocho skills", r"veinti.{0,2}cho skills"),
    ("el archivo de traspaso", r"\.synclayer/sl-handoff\.md"),
    ("clear: sin verificar en su vineta", r"- `/sl-clear.{0,2500}(sin verificar|no verificad|no est. verificad)"),
)


def guide_problems(md):
    sec = section(md, p8.GUIDE_TITLE)
    if sec is None:
        return ["guia: falta el apartado '%s'" % p8.GUIDE_TITLE]
    problems = missing(GUIDE_REQUIRED, md, "guia: ")
    if not p8.command_in(sec, "/sl-clear"):
        problems.append("guia: falta el comando /sl-clear en 'Comandos'")
    if re.search(r"\bsiete comandos\b", md, re.I):
        problems.append("guia: sigue diciendo 'siete comandos'")
    if re.search(r"\bcatorce skills\b", md, re.I):
        problems.append("guia: sigue diciendo 'catorce skills'")
    bullet = re.search(r"- `/sl-clear.*?(?=\n- |\n## |\Z)", md, re.S)
    text = bullet.group(0) if bullet else ""
    problems += ["guia: " + p for p in p8.new_text_problems(text)]      # sin roles, sin la carpeta de planes por defecto, sin promesas
    problems += ["guia: " + p for p in claim_problems(text) + proven_problems(text)]
    return problems


# --- CLAUDE.md -----------------------------------------------------------------------------------------------------------
CLAUDE_BLOCK = r"  - Fase 10, T1 a T3 \(.*?(?=\n  - |\n- |\n## |\Z)"
CLAUDE_REQUIRED = (
    ("sl-handoff.md", r"\.synclayer/sl-handoff\.md"),
    ("CLEAR_MARKER", r"CLEAR_MARKER"),
    ("_DELETE_RULES y la unica llamada a os.unlink", r"_DELETE_RULES.{0,600}os\.unlink|os\.unlink.{0,600}_DELETE_RULES"),
    ("HYBRID_COMMANDS", r"HYBRID_COMMANDS"),
    ("dominio clear de la huella", r"dominio.{0,40}clear|clear.{0,40}dominio"),
    ("resume valida antes de leer", r"antes de leer"),
    ("conteos 29 y 31", r"\b%d gestionados.{0,200}\b%d" % (mr.MANAGED_FILES, mr.INSTALLED_TREE)),
    ("dieciseis skills", r"diecis.is skills|16 skills"),
    ("las pruebas: test_sl_clear.py y test_phase10_docs.py", r"test_sl_clear\.py.{0,600}test_phase10_docs\.py|test_phase10_docs\.py.{0,600}test_sl_clear\.py"),
    ("Q17 de punta a punta", r"Q17"),
    ("*--confirm* cubre clear", r"\*--confirm\*.{0,200}clear|clear.{0,200}\*--confirm\*"),
    ("sin verificar (G1)", r"sin verificar|NO verificado|no verificado"),
)
CLAUDE_GENERAL = (
    ("ocho comandos en el bullet de T12", r"ocho, con los dos prefijos"),  # sigue en CLAUDE.md: es el bullet historico de la Fase 8, T12
    ("la Fase 10 en el cierre de un cambio", r"Fase 10.{0,400}feat/sl-clear|feat/sl-clear.{0,400}Fase 10"),
)


def claude_problems(md):
    problems = missing(CLAUDE_GENERAL, md, "CLAUDE.md: ")
    m = re.search(CLAUDE_BLOCK, md, re.S)
    if not m:
        return problems + ["CLAUDE.md: falta el bullet '  - Fase 10, T1 a T3 (...'"]
    block = m.group(0)
    problems += missing(CLAUDE_REQUIRED, block, "CLAUDE.md Fase 10: ")
    problems += ["CLAUDE.md Fase 10: " + p for p in proven_problems(block)]
    problems += ["CLAUDE.md Fase 10: " + p for p in claim_problems(block) if "promesas" not in p]
    if p9.PERSONAL.search(block):
        problems.append("CLAUDE.md Fase 10: ruta o nombre personal")
    return problems


# --- HISTORY.md ----------------------------------------------------------------------------------------------------------
HISTORY_HEAD = r"^### A.adido \(Fase 10, T[^)]*3\)[^\n]*$"
HISTORY_REQUIRED = (
    ("/sl-clear", r"/sl-clear"),
    ("Fase 10", r"Fase 10"),
    ("sl-handoff.md", r"sl-handoff\.md"),
    ("%d archivos gestionados" % mr.MANAGED_FILES, r"\b%d archivos gestionados|\b%d gestionados" % (mr.MANAGED_FILES, mr.MANAGED_FILES)),
    ("sin verificar", r"sin verificar|no verificad"),
)


def history_problems(md):
    unreleased = history_ref.section_with(md, HISTORY_HEAD, re.M)
    if unreleased is None:
        return ["HISTORY.md: falta la entrada '### Anadido (Fase 10, T... 3)' en [Sin publicar] o en una seccion versionada"]
    head = re.search(HISTORY_HEAD, unreleased, re.M)
    rest = unreleased[head.end():]
    nxt = re.search(r"^### ", rest, re.M)
    entry = rest[:nxt.start()] if nxt else rest
    problems = missing(HISTORY_REQUIRED, entry, "HISTORY.md Fase 10: ")
    if "%" in entry:
        problems.append("HISTORY.md Fase 10: lleva el signo de porcentaje (la aritmetica va en fracciones)")
    problems += ["HISTORY.md Fase 10: " + p for p in proven_problems(entry)]
    problems += ["HISTORY.md Fase 10: " + p for p in claim_problems(entry) if "promesas" not in p]
    if p9.PERSONAL.search(entry):
        problems.append("HISTORY.md Fase 10: ruta o nombre personal")
    return problems


# --- backlog -------------------------------------------------------------------------------------------------------------
BACKLOG_HEADING = r"^## Pendientes de la Fase 10[^\n]*$"
BACKLOG_REQUIRED = (
    ("T3 o el cierre de la fase", r"\bT[123]\b|cierre"),
    ("el plan de la fase", r"2026-12-07-fase10-sl-clear"),
    ("el pendiente de alinear install.ps1 con el lanzador, o su descarte",
     r"install\.ps1.{0,300}(lanzador|puntero)|(lanzador|puntero).{0,300}install\.ps1"),
    ("Write a traves de un enlace al preparar", r"enlace.{0,300}(Write|preparar)|(Write|preparar).{0,300}enlace"),
    ("sin verificar (seccion 7)", r"sin verificar|V6"),
)


def backlog_problems(md):
    m = re.search(BACKLOG_HEADING, md, re.M)
    if m is None:
        return ["backlog: falta la seccion '## Pendientes de la Fase 10'"]
    rest = md[m.end():]
    nxt = re.search(r"^## ", rest, re.M)
    sec = rest[:nxt.start()] if nxt else rest
    return missing(BACKLOG_REQUIRED, sec, "backlog: ")


# --- pruebas ------------------------------------------------------------------------------------------------------------
def mutate(md, sec_title, rx):
    """`md` con el cuerpo de la seccion sin las coincidencias de `rx`."""
    sec = section(md, sec_title)
    return md.replace(sec, drop(sec, rx), 1)


class ReadmeCommands(unittest.TestCase):
    def setUp(self):
        self.md = read_text(README)

    def test_the_real_section_is_complete(self):
        self.assertEqual(commands_problems(self.md), [])

    def test_every_piece_dies_when_its_text_is_removed(self):
        real = commands_problems(self.md)
        for label, rx in COMMANDS_REQUIRED:
            if "README Comandos: falta: " + label in real:
                continue   # ya falla en la prueba del texto real: la documentacion esta pendiente
            with self.subTest(piece=label):
                mutated = mutate(self.md, COMMANDS_TITLE, rx)
                self.assertNotEqual(mutated, self.md)
                self.assertIn("README Comandos: falta: " + label, commands_problems(mutated))

    def test_the_tables_cover_fourteen_commands_and_thirteen_subcommands(self):
        self.assertEqual(len(p8r.ALL_COMMANDS), 14)
        self.assertEqual(len(p8r.SUBCOMMANDS), 13)
        self.assertIn("clear", p8r.ALL_COMMANDS)
        sec = section(self.md, COMMANDS_TITLE)
        mutated = self.md.replace(sec, sec.replace("`/synclayer-clear`", "`/x`"), 1)
        self.assertNotEqual(mutated, self.md)
        self.assertNotEqual(commands_problems(mutated), [])

    def test_the_phase_9_wording_cannot_return(self):
        sec = section(self.md, COMMANDS_TITLE)
        for old in ("Son siete y cada uno", "catorce skills en total"):
            mutated = self.md.replace(sec, sec + NL + old + NL, 1)
            self.assertTrue(any("conserva" in p for p in commands_problems(mutated)), old)

    def test_claims_about_claude_code_real_need_the_unverified_mark(self):
        sec = section(self.md, COMMANDS_TITLE)
        for extra in ("Claude Code real borra el historial de agentes con /clear.", "G1 quedo cerrado sin problemas."):
            mutated = self.md.replace(sec, sec + NL + extra + NL, 1)
            self.assertNotEqual(commands_problems(mutated), [], extra)
        mutated = self.md.replace(sec, sec + "\nAhorra tokens en cada sesion.\n", 1)
        self.assertNotEqual(commands_problems(mutated), [])


class ReadmeLimits(unittest.TestCase):
    def setUp(self):
        self.md = read_text(README)

    def test_the_real_section_is_complete(self):
        self.assertEqual(limits_problems(self.md), [])

    def test_every_piece_dies_when_its_text_is_removed(self):
        real = limits_problems(self.md)
        for label, rx in LIMITS_REQUIRED:
            if "README Limites: falta: " + label in real:
                continue
            with self.subTest(piece=label):
                mutated = mutate(self.md, LIMITS_TITLE, rx)
                self.assertNotEqual(mutated, self.md)
                self.assertIn("README Limites: falta: " + label, limits_problems(mutated))

    def test_every_section_7_item_dies_when_removed_or_said_as_proven(self):
        sec = section(self.md, LIMITS_TITLE)
        real = limits_problems(self.md)
        for label, rx in SECTION7:
            if any(label in p for p in real):
                continue
            with self.subTest(item=label):
                mutated = mutate(self.md, LIMITS_TITLE, rx)
                self.assertNotEqual(mutated, self.md)
                self.assertIn("README Limites: falta (seccion 7 del plan): " + label, limits_problems(mutated))
                item = bullet_of(sec, rx)
                if item is not None:
                    unmarked = UNVERIFIED.sub("comprobado", item)
                    mutated = self.md.replace(item, unmarked, 1)
                    self.assertIn("README Limites: no dice 'sin verificar' (seccion 7 del plan): " + label,
                                  limits_problems(mutated))

    def test_hygiene_is_checked(self):
        sec = section(self.md, LIMITS_TITLE)
        for extra in ("Claude Code real reinicia el Agent map con /clear: verificado.", "Mejora un 20 %.", "C:" + chr(92) + "Users" + chr(92) + "x"):
            mutated = self.md.replace(sec, sec + NL + extra + NL, 1)
            self.assertNotEqual(limits_problems(mutated), [], extra)


class ReadmeLayout(unittest.TestCase):
    def setUp(self):
        self.md = read_text(README)

    def test_structure_install_tests_and_maintenance_are_up_to_date(self):
        self.assertEqual(layout_problems(self.md), [])

    def test_every_piece_dies_when_removed(self):
        real = layout_problems(self.md)
        for title, table in ((STRUCTURE_TITLE, STRUCTURE_REQUIRED), (INSTALL_TITLE, INSTALL_REQUIRED),
                             (TESTS_TITLE, TESTS_REQUIRED), (MAINTENANCE_TITLE, MAINTENANCE_REQUIRED)):
            for label, rx in table:
                if "README %s: falta: %s" % (title, label) in real:
                    continue
                with self.subTest(section=title, piece=label):
                    mutated = mutate(self.md, title, rx)
                    self.assertNotEqual(mutated, self.md)
                    self.assertIn("README %s: falta: %s" % (title, label), layout_problems(mutated))

    def test_old_counts_are_caught(self):
        sec = section(self.md, COMMANDS_TITLE)
        for old in ("27 archivos", "catorce skills", "Las catorce skills", "doce de las catorce",
                    "29 archivos del " + chr(0xE1) + "rbol", "29 archivos del arbol"):
            mutated = self.md.replace(sec, sec + NL + old + NL, 1)
            self.assertTrue(any("conteo viejo" in p for p in layout_problems(mutated)), old)

    def test_the_counts_are_the_reference_ones(self):
        self.assertEqual((mr.MANAGED_FILES, mr.INSTALLED_TREE), (41, 43))
        self.assertEqual(len(mr.SKILL_PATHS), 28)


class Guide(unittest.TestCase):
    def setUp(self):
        self.md = read_text(GUIDE)

    def test_the_real_guide_describes_clear(self):
        self.assertEqual(guide_problems(self.md), [])

    def test_every_piece_dies_when_removed(self):
        real = guide_problems(self.md)
        for label, rx in GUIDE_REQUIRED:
            if "guia: falta: " + label in real:
                continue
            with self.subTest(piece=label):
                mutated = drop(self.md, rx)
                self.assertNotEqual(mutated, self.md)
                self.assertIn("guia: falta: " + label, guide_problems(mutated))

    def test_the_old_counts_and_the_forbidden_text_are_caught(self):
        self.assertTrue(any("siete comandos" in p for p in guide_problems(self.md + "\nSiete comandos `/sl-*`.\n")))
        self.assertTrue(any("catorce skills" in p for p in guide_problems(self.md + "\nLas catorce skills.\n")))
        bullet = "- `/sl-clear"
        if bullet in self.md:
            role = nm.DEVELOPER
            for label, extra in (("rol", " " + role), ("carpeta de planes", " docs/plans/x")):
                with self.subTest(mutation=label):
                    self.assertNotEqual(guide_problems(self.md.replace(bullet, bullet + extra, 1)), [])


class ClaudeAndHistory(unittest.TestCase):
    def setUp(self):
        self.claude = read_text(CLAUDE_MD)
        self.history = read_text(HISTORY)

    def test_claude_md_has_the_phase_10_bullet(self):
        self.assertEqual(claude_problems(self.claude), [])

    def test_claude_md_pieces_die_when_removed(self):
        m = re.search(CLAUDE_BLOCK, self.claude, re.S)
        if m is None:
            self.skipTest("documentacion pendiente: la prueba del texto real ya falla")
        block = m.group(0)
        for label, rx in CLAUDE_REQUIRED:
            with self.subTest(piece=label):
                mutated = self.claude.replace(block, "  " + drop(flat(block), rx).replace("ZZ", "x"), 1)
                self.assertNotEqual(mutated, self.claude)
                self.assertIn("CLAUDE.md Fase 10: falta: " + label, claude_problems(mutated))
        for label, rx in CLAUDE_GENERAL:
            with self.subTest(piece=label):
                self.assertIn("CLAUDE.md: falta: " + label, claude_problems(drop(flat(self.claude), rx)))

    def test_history_has_the_phase_10_entry(self):
        self.assertEqual(history_problems(self.history), [])

    def test_history_pieces_die_when_removed(self):
        head = re.search(r"^### A.adido \(Fase 10, T[^)]*3\)[^\n]*$", self.history, re.M)
        if head is None:
            self.skipTest("documentacion pendiente: la prueba del texto real ya falla")
        for label, rx in HISTORY_REQUIRED:
            with self.subTest(piece=label):
                rest = self.history[head.end():]
                nxt = re.search(r"^### ", rest, re.M)
                entry = rest[:nxt.start()] if nxt else rest
                mutated = self.history.replace(entry, drop(entry, rx), 1)
                self.assertNotEqual(mutated, self.history)
                self.assertIn("HISTORY.md Fase 10: falta: " + label, history_problems(mutated))
        self.assertNotEqual(history_problems(history_ref.break_headings(self.history)), [])

    def test_history_has_no_percent_sign(self):
        head = re.search(r"^### A.adido \(Fase 10, T[^)]*3\)[^\n]*$", self.history, re.M)
        if head is None:
            self.skipTest("documentacion pendiente: la prueba del texto real ya falla")
        mutated = self.history.replace(head.group(0), head.group(0) + NL + NL + "Avanza un 50 %.", 1)
        self.assertTrue(any("porcentaje" in p for p in history_problems(mutated)))


class Backlog(unittest.TestCase):
    def setUp(self):
        self.md = read_text(BACKLOG)

    def test_the_backlog_has_the_phase_10_pending_section(self):
        self.assertEqual(backlog_problems(self.md), [])

    def test_every_piece_dies_when_removed(self):
        m = re.search(BACKLOG_HEADING, self.md, re.M)
        if m is None:
            self.skipTest("documentacion pendiente: la prueba del texto real ya falla")
        rest = self.md[m.end():]
        nxt = re.search(r"^## ", rest, re.M)
        sec = rest[:nxt.start()] if nxt else rest
        for label, rx in BACKLOG_REQUIRED:
            with self.subTest(piece=label):
                mutated = self.md.replace(sec, drop(sec, rx), 1)
                self.assertNotEqual(mutated, self.md)
                self.assertIn("backlog: falta: " + label, backlog_problems(mutated))


class NamesAndHygiene(unittest.TestCase):
    """Nombres vigentes y sin tilde; ningun nombre anterior fuera de las zonas marcadas; sin rutas personales."""

    def test_the_new_text_has_no_previous_names_or_accented_current_names(self):
        import test_phase6_docs as p6
        for path in (README, CLAUDE_MD):
            md = read_text(path)
            with self.subTest(file=os.path.basename(path)):
                self.assertEqual(p6.old_word_hits(outside_zones(md)), [])
        guide = read_text(GUIDE)
        self.assertEqual(p6.old_word_hits(guide), [])

    def test_no_personal_paths_in_the_documents(self):
        for path in (README, CLAUDE_MD, HISTORY, GUIDE, BACKLOG):
            with self.subTest(file=os.path.basename(path)):
                self.assertIsNone(p9.PERSONAL.search(outside_zones(read_text(path))))


class GeneratedFilesAreUpToDate(unittest.TestCase):
    def run_check(self, script):
        run = subprocess.run([sys.executable, "-B", os.path.join(ROOT, "tools", script), "--check"], cwd=ROOT,
                             capture_output=True, text=True, timeout=300)
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)

    def test_the_skills_are_up_to_date(self):
        self.run_check("build_commands.py")

    def test_the_manifest_is_up_to_date(self):
        self.run_check("build_manifest.py")


if __name__ == "__main__":
    unittest.main()
