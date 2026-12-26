"""Pruebas de la documentacion de la Fase 7, T10 (comprobaciones estaticas, solo biblioteca estandar).

Casos del plan docs/plans/2026-11-30-fase7-ui-local.md, seccion 3.10:
42 (README: secciones 'UI local' y 'Limites de la UI local', 'Estructura' y 'Pruebas' al dia, la frase 'a mano'
corregida), C-43 (CLAUDE.md e HISTORY.md: comandos, arquitectura, contrato con las pruebas, no obvios; entrada en
[Sin publicar]; sin nombres anteriores fuera de zona ni promesas) y 44 (el manifiesto sigue al dia, doce archivos).
Las comprobaciones son funciones que reciben el texto, para poder alimentarlas con textos mutados. Aqui no se
escribe ningun nombre de agente: los anteriores salen de rename_ref. El archivo es ASCII: los acentos se arman con
chr().
"""

import json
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
import names as nm  # noqa: E402
import rename_ref as rr  # noqa: E402
from test_phase5_docs import read_text, section  # noqa: E402
from test_phase6_docs import (  # noqa: E402
    claim_problems, outside_zones, project_doc_problems, doc_problems)
import ui_server  # noqa: E402

README = os.path.join(ROOT, "README.md")
CLAUDE_MD = os.path.join(ROOT, "CLAUDE.md")
HISTORY = os.path.join(ROOT, "HISTORY.md")

NL = chr(10)
CR = chr(13)
I_ACUTE = chr(0xED)
O_ACUTE = chr(0xF3)
UI_TITLE = "UI local"
LIMITS_TITLE = "L" + I_ACUTE + "mites de la UI local"
LIMITS_ANCHOR = "l" + I_ACUTE + "mites-de-la-ui-local"
UNVERIFIED = re.compile(r"no (est[a" + chr(0xE1) + r"]n? )?verificad[oa]s?|sin verificar|no se comprob[o" + O_ACUTE + "]",
                        re.I)
# Rutas personales: el repositorio es publico.
PERSONAL = re.compile(r"[A-Za-z]:\\Users\\|/Users/[a-z]|/home/[a-z]", re.I)

CLI_PARAMS = ("--target", "--allow-user-dir", "--claude-dir", "--project-dir", "--port", "--open", "--show-paths")
API_PATHS = tuple(sorted(ui_server.API_ROUTES))
UI_FILES = ("tools/ui_config.py", "tools/ui_jobs.py", "tools/ui_server.py", "tools/ui_static/")
UI_TESTS = ("test_ui_config.py", "test_ui_jobs.py", "test_ui_jobs_dynamic.py", "test_ui_server.py",
            "test_ui_api.py", "test_ui_static.py", "test_phase7_docs.py")

# (etiqueta, regex sin distinguir mayusculas) sobre el texto de la seccion con los espacios normalizados.
UI_REQUIRED = (
    ("comando de arranque", r"python -B tools/ui_server\.py"),
    ("solo 127.0.0.1", r"127\.0\.0\.1"),
    ("no existe --host", r"no existe `--host`"),
    ("token", r"token"),
    ("token en #t=", r"#t="),
    ("cabecera del token", r"X-SyncLayer-Token"),
    ("solo -DryRun", r"`-DryRun`"),
    ("nunca -Force", r"`-Force`"),
    ("carpeta temporal por defecto", r"carpeta temporal"),
    ("synclayer-config.json", r"synclayer-config\.json"),
    ("escribe solo la configuracion", r"(s" + O_ACUTE + r"lo|solo|unico|" + chr(0xFA) + r"nico)[^.]{0,80}synclayer-config\.json"),
    ("modelo de amenazas", r"amenaza"),
    ("codigo de salida 130", r"\b130\b"),
    ("codigos de salida", r"exit|c" + O_ACUTE + r"digo[s]? de salida"),
    ("ensayo", r"ensayo"),
    ("reporte de uso", r"reporte"),
    ("sin motor de JavaScript en el servidor: solo stdlib", r"biblioteca est" + chr(0xE1) + r"ndar"),
)
LIMITS_REQUIRED = (
    ("sin pruebas de JavaScript", r"javascript"),
    ("http.server no endurecido", r"http\.server"),
    ("PowerShell 5.1 frente al validador", r"powershell 5\.1"),
    ("salida con caracteres no ASCII", r"no ascii"),
    ("token en el historial del navegador", r"historial del navegador"),
    ("el token muere con el proceso", r"muere con el proceso"),
    ("navegador real sin verificar", r"navegador real"),
    ("cortafuegos", r"cortafuegos"),
    ("Firefox y 300 s", r"firefox[^.]{0,120}300"),
    ("lector de pantalla", r"lector(es)? de pantalla"),
    ("recargar pierde el token", r"(recargar|f5)[^.]{0,80}token"),
    ("V1 del propietario", r"\bV1\b"),
    ("rama POSIX", r"posix"),
)
STRUCTURE_REQUIRED = UI_FILES + UI_TESTS
# Piezas de todo CLAUDE.md. Con el texto de HEAD ya estaban el comando, las rutas y los parametros (la vineta de la
# UI local de T1 a T9 los traia): no discriminan T10, pero el plan los pide.
CLAUDE_REQUIRED = (
    ("comando de arranque", r"python -B tools/ui_server\.py"),
)
# El conteo de la fase vive en la seccion de cierre; ahi se exige el estado final y en todo CLAUDE.md no puede
# quedar el conteo anterior.
CLOSE_TITLE = "Cierre de un cambio"
# Sin piezas obligatorias: el avance por fase vive solo en PLAN.md y en el README, no en esta seccion.
CLOSE_REQUIRED = ()
STALE_COUNTS = ("10 de 11", "T1 a T9 hechas")
# Piezas que deben estar en el bloque de T10 (la sub-vineta 'T10, documentacion' y las que le siguen hasta la
# siguiente vineta de primer nivel): sin T10 ese bloque no existe.
CLAUDE_T10_REQUIRED = (
    ("T10 marcada hecha", r"\(hecha"),
    ("T10 contrato con las pruebas", r"T10, contrato con las pruebas"),
    ("seis rutas de API_ROUTES", r"seis rutas de `API_ROUTES`"),
    ("siete parametros", r"siete par" + chr(0xE1) + r"metros"),
    ("contrato: constantes atadas", r"constantes[^.]{0,200}atadas|atadas[^.]{0,200}constantes"),
    ("contrato: PARAMETRIZED", r"PARAMETRIZED"),
    ("el destino se fija al arrancar", r"destino[^.]{0,80}(se fija|fijo)[^.]{0,60}arranc|arranc[^.]{0,80}destino[^.]{0,40}fij"),
    ("-DryRun fijo", r"-DryRun[^.]{0,80}fijo|fijo[^.]{0,80}-DryRun"),
    ("--stdout fijo", r"--stdout[^.]{0,80}fijo|fijo[^.]{0,80}--stdout"),
    ("orden S1 a S10", r"S1 a S10"),
    ("prohibicion de SVG en las pruebas", r"no se escribe el literal de un SVG.{0,200}ninguna prueba"),
    ("test_phase7_docs en CLAUDE.md", r"test_phase7_docs"),
)
HISTORY_REQUIRED = (
    ("Fase 7", r"Fase 7"),
    ("UI local", r"UI local"),
    ("T10", r"T10"),
)


def flat(text):
    return " ".join(text.split())


def missing(table, text):
    return ["falta: " + label for label, rx in table if not re.search(rx, flat(text), re.I)]


def readme_problems(md):
    """Problemas del README para el caso 42 (todo lo que T10 debe dejar escrito)."""
    problems = []
    ui, lim = section(md, UI_TITLE), section(md, LIMITS_TITLE)
    if ui is None:
        problems.append("falta la seccion '%s'" % UI_TITLE)
    else:
        problems += ["UI local: " + p for p in missing(UI_REQUIRED, ui)]
        problems += ["UI local: " + p for p in missing(tuple((p, re.escape(p)) for p in CLI_PARAMS), ui)]
        problems += ["UI local: " + p for p in claim_problems(ui)]
        if PERSONAL.search(ui):
            problems.append("UI local: ruta o nombre personal")
    if lim is None:
        problems.append("falta la seccion '%s'" % LIMITS_TITLE)
    else:
        problems += ["limites: " + p for p in missing(LIMITS_REQUIRED, lim)]
        if not UNVERIFIED.search(lim):
            problems.append("limites: falta la marca 'no verificado'")
        problems += ["limites: " + p for p in claim_problems(lim)]
        if PERSONAL.search(lim):
            problems.append("limites: ruta o nombre personal")
    if "(#ui-local)" not in md:
        problems.append("el indice no enlaza '%s'" % UI_TITLE)
    if "(#%s)" % LIMITS_ANCHOR not in md:
        problems.append("el indice no enlaza '%s'" % LIMITS_TITLE)
    # Estructura: el arbol lista los archivos nuevos.
    tree = section(md, "Estructura") or ""
    problems += ["Estructura: falta " + n for n in STRUCTURE_REQUIRED if n not in tree]
    # Pruebas: el recuento se actualiza y nombra la fase.
    tests = section(md, "Pruebas") or ""
    if "Fase 7" not in tests:
        problems.append("Pruebas: no nombra la Fase 7")
    if "1945 pruebas" in tests:
        problems.append("Pruebas: conserva el recuento de la Fase 6")
    # La frase de la configuracion: ya no se escribe solo a mano (la UI local la graba).
    for stale in ("lo escribes t" + chr(0xFA) + " a mano", "opcional, a mano"):
        if stale in md:
            problems.append("a mano: sigue la frase '%s'" % stale)
    if "ui local" not in (section(md, "Niveles") or "").lower():
        problems.append("a mano: 'Niveles' no menciona la UI local")
    if PERSONAL.search(md):
        problems.append("README: ruta o nombre personal")
    return problems


def t10_block(md):
    """Desde la sub-vineta 'T10, documentacion' hasta la siguiente vineta de primer nivel (`- ` en la columna 0);
    None si falta."""
    m = re.search(r"^  - T10, documentaci" + chr(0xF3) + r"n.*?(?=^- |\Z)", md, re.S | re.M)
    return m.group(0) if m else None


def claude_problems(md):
    """Problemas de CLAUDE.md para el caso 43."""
    problems = ["CLAUDE.md: " + p for p in missing(CLAUDE_REQUIRED, md)]
    close = section(md, CLOSE_TITLE)
    if close is None:
        problems.append("CLAUDE.md: falta la seccion '%s'" % CLOSE_TITLE)
    else:
        problems += ["CLAUDE.md cierre: " + p for p in missing(CLOSE_REQUIRED, close)]
    for stale in STALE_COUNTS:
        if stale in md:
            problems.append("CLAUDE.md: conserva '%s'" % stale)
    block = t10_block(md)
    if block is None:
        problems.append("CLAUDE.md: falta el bloque de T10")
    else:
        problems += ["CLAUDE.md T10: " + p for p in missing(CLAUDE_T10_REQUIRED, block)]
    # Rutas y parametros con limite: /api/config no debe darse por buena por /api/config/save.
    for route in API_PATHS:
        if not re.search(re.escape(route) + r"(?![\w/-])", md):
            problems.append("CLAUDE.md: falta la ruta " + route)
    for param in CLI_PARAMS:
        if not re.search(re.escape(param) + r"(?![\w-])", md):
            problems.append("CLAUDE.md: falta el parametro " + param)
    problems += ["CLAUDE.md: " + p for p in project_doc_problems(md)]
    if PERSONAL.search(md):
        problems.append("CLAUDE.md: ruta o nombre personal")
    return problems


HISTORY_ENTRY_RX = r"^### [^\n]*Fase 7, T10[^\n]*\n"


def unreleased(md):
    """El cuerpo de la seccion valida de HISTORY.md (Sin publicar o versionada) con la entrada de T10; None si falta."""
    return history_ref.section_with(md, HISTORY_ENTRY_RX)


def history_entry(md):
    """El texto de la entrada 'Fase 7, T10' de [Sin publicar] o de una seccion versionada (del encabezado `###` al siguiente); None si falta."""
    body = unreleased(md)
    if body is None:
        return None
    m = re.search(r"^### [^\n]*Fase 7, T10[^\n]*\n(.*?)(?=^### |\Z)", body, re.S | re.M)
    return m.group(0) if m else None


def history_problems(md):
    """Problemas de HISTORY.md para el caso C-43: la entrada de T10 en [Sin publicar] o en una seccion versionada."""
    entry = history_entry(md)
    if entry is None:
        return ["falta la entrada 'Fase 7, T10' en [Sin publicar] o en una seccion versionada"]
    problems = ["HISTORY: " + p for p in missing(HISTORY_REQUIRED, entry)]
    problems += ["HISTORY: " + p for p in claim_problems(entry)]
    if PERSONAL.search(entry):
        problems.append("HISTORY: ruta o nombre personal")
    return problems


class Case42Readme(unittest.TestCase):
    def setUp(self):
        self.md = read_text(README)

    def test_case42_readme_is_complete(self):
        self.assertEqual(readme_problems(self.md), [])

    def test_case42_readme_keeps_the_phase6_rules(self):
        self.assertEqual(doc_problems(self.md, outside_zones(self.md)), [])

    def test_case42_missing_sections_are_reported(self):
        for title in (UI_TITLE, LIMITS_TITLE):
            with self.subTest(title=title):
                mutated = re.sub(r"^## " + re.escape(title), "## Otro " + title, self.md, flags=re.M)
                self.assertTrue(any("falta la seccion" in p for p in readme_problems(mutated)))

    def test_case42_verifier_flags_each_required_phrase(self):
        # Control de mutacion: el verificador EJECUTADO sobre un texto sintetico completo pasa; quitando una pieza
        # a la vez, aparece exactamente el problema de esa pieza (comparacion exacta, no por subcadena).
        good = synthetic_readme()
        self.assertEqual(readme_problems(good), [])
        for title, prefix, table in ((UI_TITLE, "UI local: falta: ", UI_REQUIRED),
                                     (LIMITS_TITLE, "limites: falta: ", LIMITS_REQUIRED)):
            for label, rx in table:
                with self.subTest(piece=label):
                    body = section(good, title)
                    mutated = good.replace(body, re.sub(rx, "ZZ", body, count=0, flags=re.I))
                    self.assertNotEqual(mutated, good)
                    self.assertIn(prefix + label, readme_problems(mutated))
        for param in CLI_PARAMS:
            with self.subTest(param=param):
                body = section(good, UI_TITLE)
                mutated = good.replace(body, re.sub(re.escape(param) + r"(?![\w-])", "ZZ", body))
                self.assertNotEqual(mutated, good)
                self.assertIn("UI local: falta: " + param, readme_problems(mutated))

    def test_case42_verifier_flags_structure_tests_index_and_stale_phrases(self):
        good = synthetic_readme()
        cases = {
            "Estructura: falta tools/ui_server.py": re.sub(
                r"(?s)(## Estructura.*?)tools/ui_server\.py(.*?## Niveles)", r"\1x\2", good, 1),
            "no nombra la Fase 7": good.replace("Fase 7, ", "Fase 6, "),
            "conserva el recuento": good.replace("## Pruebas\n", "## Pruebas\n\n1945 pruebas\n"),
            "sigue la frase": good.replace("## Niveles\n", "## Niveles\n\nlo escribes t" + chr(0xFA) + " a mano\n"),
            "el indice no enlaza": good.replace("(#ui-local)", "(#x)"),
            "'Niveles' no menciona": good.replace("la UI local", "otra cosa"),
            "ruta o nombre personal": good.replace("## Pruebas\n", "## Pruebas\n\nC:\\Users\\x\n"),
        }
        for expected, mutated in cases.items():
            with self.subTest(expected=expected):
                self.assertNotEqual(mutated, good)
                self.assertTrue(any(expected in p for p in readme_problems(mutated)), expected)

    def test_case42_verifier_flags_claims_promises_and_missing_mark(self):
        good = synthetic_readme()
        lim = section(good, LIMITS_TITLE)
        ui = section(good, UI_TITLE)
        self.assertTrue(any("promesas" in p for p in readme_problems(good.replace(ui, ui + "\nAhorra tokens.\n"))))
        self.assertTrue(any("Claude Code real" in p for p in readme_problems(
            good.replace(lim, lim + "\n\nEn Claude Code real todo funciona.\n"))))
        no_mark = good.replace(lim, UNVERIFIED.sub("probado", lim))
        self.assertTrue(any("falta la marca" in p for p in readme_problems(no_mark)))


def synthetic_readme():
    """Un README sintetico que cumple el contrato: sirve de base de los mutantes (no es el real)."""
    ui = "\n".join((
        "Arranque: `python -B tools/ui_server.py`. No existe `--host`: solo 127.0.0.1.",
        " ".join(CLI_PARAMS) + ".",
        "El token va en `#t=` y en la cabecera X-SyncLayer-Token. Solo `-DryRun`, nunca `-Force`.",
        "Sin --target, usa una carpeta temporal. La UI graba solo synclayer-config.json.",
        "Modelo de amenazas. Salida 0, 1, 2 y 130 (exit). Ensayo y reporte de uso.",
        "Solo biblioteca est" + chr(0xE1) + "ndar.",
    ))
    lim = "\n".join((
        "Sin pruebas de JavaScript. http.server no es endurecido. PowerShell 5.1 difiere del validador.",
        "Salida con caracteres no ASCII. El token queda en el historial del navegador y muere con el proceso.",
        "Navegador real y cortafuegos: no verificado. Firefox corta a los 300 s. Lector de pantalla y V1.",
        "Recargar la pagina pierde el token. La rama POSIX no corre.",
    ))
    tree = "\n".join(UI_FILES + UI_TESTS)
    return ("# R\n\n## " + chr(0xCD) + "ndice" + "\n\n- [UI local](#ui-local)\n- ["
            + LIMITS_TITLE + "](#" + LIMITS_ANCHOR + ")\n\n## Estructura\n\n" + tree + "\n\n## Niveles\n\n"
            "Lo escribes a mano o con la UI local.\n\n## " + UI_TITLE + "\n\n" + ui + "\n\n## " + LIMITS_TITLE
            + "\n\n" + lim + "\n\n## Pruebas\n\nFase 7, conteo medido.\n\n## Mantenimiento\n\nx\n")


class Case43ClaudeAndHistory(unittest.TestCase):
    def test_case43_claude_md_is_complete(self):
        self.assertEqual(claude_problems(read_text(CLAUDE_MD)), [])

    def test_case43_history_has_the_t10_entry(self):
        self.assertEqual(history_problems(read_text(HISTORY)), [])

    def test_case43_claude_verifier_flags_each_piece(self):
        good = synthetic_claude()
        self.assertEqual(claude_problems(good), [])
        for label, rx in CLAUDE_REQUIRED:
            with self.subTest(piece=label):
                mutated = re.sub(rx, "ZZ", good, flags=re.I)
                self.assertNotEqual(mutated, good)
                self.assertIn("CLAUDE.md: falta: " + label, claude_problems(mutated))
        for label, rx in CLOSE_REQUIRED:
            with self.subTest(piece=label):
                mutated = re.sub(rx, "ZZ", good)
                self.assertNotEqual(mutated, good)
                self.assertIn("CLAUDE.md cierre: falta: " + label, claude_problems(mutated))
        for stale in STALE_COUNTS:
            with self.subTest(stale=stale):
                self.assertIn("CLAUDE.md: conserva '%s'" % stale, claude_problems(good + NL + stale + NL))
        # el conteo fuera de la seccion de cierre no vale
        moved = good.replace("T1 a T10 hechas mas el cierre: 11 de 11", "x").replace("## " + CLOSE_TITLE, "## Otra")
        self.assertIn("CLAUDE.md: falta la seccion '%s'" % CLOSE_TITLE, claude_problems(moved))
        for label, rx in CLAUDE_T10_REQUIRED:
            with self.subTest(piece=label):
                mutated = re.sub(rx, "ZZ", good, flags=re.I)
                self.assertNotEqual(mutated, good)
                self.assertIn("CLAUDE.md T10: falta: " + label, claude_problems(mutated))
        # sin el bloque de T10 no hay nada que anclar
        self.assertIn("CLAUDE.md: falta el bloque de T10",
                      claude_problems(good.replace("  - T10, documentaci" + O_ACUTE + "n", "  - X")))
        # el bloque termina en la siguiente vineta de primer nivel
        self.assertNotIn("- Otro", t10_block(good))
        # rutas y parametros: se quita solo uno; /api/config no se confunde con /api/config/save
        for kind, tokens, boundary in (("la ruta", API_PATHS, r"(?![\w/-])"), ("el parametro", CLI_PARAMS, r"(?![\w-])")):
            for token in tokens:
                with self.subTest(token=token):
                    mutated = re.sub(re.escape(token) + boundary, "ZZ", good)
                    self.assertNotEqual(mutated, good)
                    found = [p for p in claude_problems(mutated) if p.startswith("CLAUDE.md: falta %s " % kind)]
                    self.assertEqual(found, ["CLAUDE.md: falta %s %s" % (kind, token)])

    def test_case43_claude_verifier_flags_stale_count_old_names_and_promises(self):
        good = synthetic_claude()
        self.assertTrue(any("T1 a T9 hechas" in p for p in claude_problems(good + "\nT1 a T9 hechas\n")))
        self.assertTrue(any("promesas" in p for p in claude_problems(good + "\nAhorra tokens.\n")))
        self.assertTrue(any("personal" in p for p in claude_problems(good + "\nC:\\Users\\x\\y\n")))
        old = sorted(rr.RENAME)[0]
        self.assertTrue(any("nombre anterior" in p for p in claude_problems(good + "\nUsa a %s.\n" % old)))

    def test_case43_history_verifier_flags_each_piece(self):
        entry = ("## [Sin publicar]\n\n### A" + chr(0xF1) + "adido (Fase 7, T10)\n\nDocumentaci" + O_ACUTE
                 + "n de la UI local, T10.\n\n### Otro\n\nx\n\n## 2026-11-19\n")
        self.assertEqual(history_problems(entry), [])
        self.assertTrue(history_problems(entry.replace("Fase 7, T10", "Fase 7, T9")))
        self.assertTrue(history_problems(entry.replace("[Sin publicar]", "[Otra]")))
        self.assertTrue(any("UI local" in p for p in history_problems(entry.replace("UI local", "x"))))
        self.assertTrue(any("promesas" in p for p in history_problems(entry.replace("T10.", "T10. Ahorra tokens."))))
        self.assertTrue(any("personal" in p for p in history_problems(entry.replace("T10.", "T10. C:\\Users\\x\\y"))))
        # la entrada debe estar dentro de una seccion valida ([Sin publicar] o `## [X.Y.Z] - AAAA-MM-DD`), no bajo un encabezado que no lo es
        moved = "## [Sin publicar]\n\nx\n\n## 2026-11-19\n\n### A (Fase 7, T10)\n\nUI local T10\n"
        self.assertTrue(history_problems(moved))


def synthetic_claude():
    """Un CLAUDE.md sintetico que cumple el contrato (no es el real): base de los mutantes."""
    svg = "." + "sv" + "g"
    return NL.join((
        "- UI local (Fase 7): python -B tools/ui_server.py " + " ".join(
            "`%s`" % t for t in CLI_PARAMS + API_PATHS) + ".",
        "  - T10, documentaci" + O_ACUTE + "n (hecha; solo Markdown).",
        "  - T10, contrato con las pruebas: las seis rutas de `API_ROUTES` y los siete par" + chr(0xE1) + "metros.",
        "  - Las ocho constantes son copias atadas. PARAMETRIZED. El destino se fija al arrancar.",
        "    -DryRun fijo. --stdout fijo. Orden S1 a S10. No se escribe el literal de un SVG (" + svg
        + ") en ninguna prueba. test_phase7_docs.",
        "- Otro",
        "",
        "## " + CLOSE_TITLE,
        "",
        "La Fase 7 (T1 a T10 hechas mas el cierre: 11 de 11 unidades).",
        "",
    ))


class Case44Manifest(unittest.TestCase):
    def test_case44_manifest_is_in_sync(self):
        proc = subprocess.run([sys.executable, "-B", os.path.join(ROOT, "tools", "build_manifest.py"), "--check"],
                              cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120)
        self.assertEqual(proc.returncode, 0, proc.stderr.decode("utf-8", "replace"))

    def test_case44_twelve_managed_files(self):
        with open(os.path.join(ROOT, "install-manifest.json"), "rb") as f:
            data = json.loads(f.read().decode("utf-8"))
        files = data.get("files", data)
        self.assertEqual(len(files), mr.MANAGED_FILES)
        self.assertEqual(len([p for p in (e if isinstance(e, str) else e.get("path") for e in files)
                              if p.startswith("agents/")]), len(nm.ROLES))


class Hygiene(unittest.TestCase):
    def test_this_file_is_ascii_and_has_no_hidden_characters(self):
        with open(os.path.abspath(__file__), "rb") as f:
            raw = f.read()
        self.assertTrue(all(b < 128 for b in raw))   # ASCII sobre bytes; con autocrlf puede traer CRLF
        text = raw.decode("ascii").replace(CR + NL, NL)
        self.assertFalse([c for c in text if ord(c) < 32 and c not in NL + chr(9)])


if __name__ == "__main__":
    unittest.main()
