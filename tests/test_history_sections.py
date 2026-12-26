"""Pruebas de las secciones de HISTORY.md para las pruebas de documentacion (sprint s3, tarjeta c08, FR-10).

Dos partes:
  1. `history_ref` (el ayudante unico): que cuenta como seccion valida (`## [Sin publicar]` y `## [X.Y.Z] - AAAA-MM-DD`), CRLF, BOM,
     encabezados invalidos y entrada ausente.
  2. Las 14 verificaciones de documentacion que antes leian solo `[Sin publicar]`, sobre el HISTORY.md REAL con la entrada
     movida a una seccion versionada (pasan) y con mutantes EJECUTADOS: se quita la entrada esperada, o se deja fuera de toda seccion
     valida (`## [Otra]`), y la verificacion tiene que fallar. No cambia el HISTORY.md real: la transformacion es de texto en memoria.

Son pruebas de comportamiento sobre texto; no impiden anadir texto que contradiga una entrada. Aqui no se escribe ningun nombre de
agente. Todo lo que se lee del repositorio es dato.
"""

import contextlib
import inspect
import os
import re
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import history_ref as hr  # noqa: E402
import test_c05_docs as c05  # noqa: E402
import test_c06_docs as c06  # noqa: E402
import test_c20_docs as c20  # noqa: E402
import test_phase5_docs as p5  # noqa: E402
import test_phase7_docs as p7  # noqa: E402
import test_phase8_readme as p8  # noqa: E402
import test_phase9_docs as p9  # noqa: E402
import test_phase10_docs as p10  # noqa: E402
import test_phase11_docs as p11  # noqa: E402
import test_phase12_docs as p12  # noqa: E402
import test_phase13a_docs as p13a  # noqa: E402
import test_phase13b_docs as p13b  # noqa: E402

HISTORY = os.path.join(ROOT, "HISTORY.md")
VERSION_HEAD = "## [1.2.3] - 2026-12-26"


def real_history():
    with open(HISTORY, "rb") as f:
        return f.read().decode("utf-8").replace("\r\n", "\n")


def into_versioned(md):
    """El HISTORY.md con todo lo de `[Sin publicar]` dentro de una seccion versionada (Sin publicar queda vacia)."""
    out = md.replace("## [Sin publicar]\n", "## [Sin publicar]\n\n" + VERSION_HEAD + "\n", 1)
    assert out != md
    return out


def out_of_every_section(md, replacement="## [Otra]"):
    """El mismo texto con TODOS los encabezados validos reemplazados (ninguna seccion valida): la entrada queda fuera de toda seccion."""
    out = hr.break_headings(md, replacement)
    assert out != hr.normalize(md)
    return out


def valid_empty_unreleased_and_entry_under_other(md):
    """Mutante fuerte: `## [Sin publicar]` valida y vacia, y todo lo demas (la entrada) bajo `## [Otra]`."""
    out = out_of_every_section(md)
    out = out.replace("## [Otra]", "## [Sin publicar]\n\n## [Otra]", 1)
    assert hr.unreleased_body(out).strip() == ""
    return out


INVALID_HEADINGS = ("## [Otra]", "## [1.2] - 2026-12-26", "## [01.2.3] - 2026-12-26", "## 2026-12-26 - lo de antes",
                    "## [Sin publicar] ")


class Helper(unittest.TestCase):
    DOC = ("# Historial\n\n## [Sin publicar]\n\n### Anadido (x)\n\nuno\n\n"
           "## [1.2.3] - 2026-12-26\n\n### Anadido (y)\n\ndos\n\n"
           "## [1.2.2] - 2026-12-01\n\ntres\n\n## 2026-11-19 - Version inicial\n\ncuatro\n")

    def test_sections_are_the_valid_ones_in_order(self):
        got = hr.sections(self.DOC)
        self.assertEqual([t for t, _ in got], ["Sin publicar", "1.2.3", "1.2.2"])
        self.assertIn("uno", got[0][1])
        self.assertNotIn("dos", got[0][1])
        self.assertIn("dos", got[1][1])
        self.assertNotIn("tres", got[1][1])
        self.assertNotIn("cuatro", got[2][1])        # un `## 2026-...` cierra la seccion y no cuenta como seccion

    def test_unreleased_and_versioned(self):
        self.assertIn("uno", hr.unreleased_body(self.DOC))
        self.assertEqual([v for v, _ in hr.versioned(self.DOC)], ["1.2.3", "1.2.2"])
        self.assertIsNone(hr.unreleased_body("# H\n\n## [1.2.3] - 2026-12-26\n\nx\n"))

    def test_entry_in_each_kind_of_section(self):
        self.assertIn("uno", hr.section_with(self.DOC, r"^uno$"))
        self.assertIn("dos", hr.section_with(self.DOC, r"^dos$"))
        self.assertIn("tres", hr.section_with(self.DOC, r"^tres$"))

    def test_entry_absent_or_outside_every_valid_section_is_none(self):
        self.assertIsNone(hr.section_with(self.DOC, r"^nada$"))
        self.assertIsNone(hr.section_with(self.DOC, r"^cuatro$"))      # solo bajo `## 2026-11-19`

    def test_unreleased_is_searched_first(self):
        doc = "## [1.0.0] - 2026-01-01\n\nigual\n\n## [Sin publicar]\n\nigual y mas\n"
        self.assertIn("mas", hr.section_with(doc, r"^igual"))

    def test_crlf_and_bom(self):
        crlf = self.DOC.replace("\n", "\r\n")
        self.assertIn("dos", hr.section_with(crlf, r"^dos$"))
        self.assertIn("uno", hr.section_with("\ufeff" + self.DOC, r"^uno$"))     # el BOM no tapa el primer encabezado
        bom_first = "\ufeff## [Sin publicar]\n\nuno\n"
        self.assertIn("uno", hr.unreleased_body(bom_first))

    def test_invalid_headings_are_not_sections(self):
        for bad in ("## [Otra]", "## [1.0] - 2026-12-26", "## [1.2.3]", "## [1.2.3] - x", "## [1.2.3] - 2026-1-1",
                    "## [1.2.3] -  2026-12-26", "## [v1.2.3] - 2026-12-26", "## [Sin Publicar]", "### [Sin publicar]",
                    " ## [Sin publicar]", "## [Sin publicar] x", "## [1.2.3] - 2026-12-26 x", "## [\u0661.2.3] - 2026-12-26",
                    "## [01.2.3] - 2026-12-26", "## [1.02.3] - 2026-12-26", "## [1.2.3] - 2026-12-\u0662\u0663",
                    "## [Sin publicar] ", "## [1.2.3] - 2026-12-26 ", "## [1234567890.0.0] - 2026-12-26"):
            with self.subTest(heading=bad):
                self.assertEqual(hr.sections(bad + "\n\nx\n"), [])
                self.assertIsNone(hr.section_with(bad + "\n\nx\n", r"^x$"))

    def test_a_heading_does_not_cross_a_newline(self):
        self.assertEqual(hr.sections("## [Sin publicar]\n- AAAA\n"), [("Sin publicar", "- AAAA\n")])
        self.assertEqual(hr.sections("## [1.2.3] -\n2026-12-26\n\nx\n"), [])

    def test_trailing_blanks_in_a_heading_are_not_tolerated(self):
        # el encabezado es exacto, como RELEASE_UNRELEASED y _RELEASE_DATED_RE de sl_cli
        self.assertEqual(hr.sections("## [Sin publicar]  \t\n\nx\n"), [])

    def test_version_numbers_follow_the_product_rule(self):
        self.assertEqual([t for t, _ in hr.sections("## [0.0.0] - 2026-12-26\n\nx\n")], ["0.0.0"])
        self.assertEqual([t for t, _ in hr.sections("## [10.20.300] - 2026-12-26\n\nx\n")], ["10.20.300"])
        self.assertEqual([t for t, _ in hr.sections("## [123456789.0.0] - 2026-12-26\n\nx\n")], ["123456789.0.0"])

    def test_break_headings_breaks_every_valid_heading(self):
        out = hr.break_headings(self.DOC)
        self.assertEqual(hr.sections(out), [])
        self.assertEqual(out.count("## [Otra]"), 3)
        self.assertIsNone(hr.section_with(out, r"^uno$"))
        self.assertEqual(hr.break_headings("\ufeff" + self.DOC.replace("\n", "\r\n"), "## [X]").count("## [X]"), 3)

    def test_empty_and_last_line_heading(self):
        self.assertEqual(hr.sections(""), [])
        self.assertEqual(hr.sections("## [Sin publicar]"), [("Sin publicar", "")])

    def test_h3_does_not_end_a_section(self):
        got = hr.unreleased_body("## [Sin publicar]\n\n### A\n\nx\n\n### B\n\ny\n")
        self.assertIn("y", got)

    def test_entry_in_a_versioned_section_is_not_in_unreleased(self):
        self.assertNotIn("dos", hr.unreleased_body(self.DOC))


# --- las 14 verificaciones: (nombre, verificador que devuelve problemas, quita la entrada del texto) --------------------------
def frags_case(fn):
    """Verificador de una `history_frags` (lista de bloques): problemas si el recuento no es el esperado.

    El mutante quita cada bloque encontrado del texto (el bloque es una subcadena contigua del archivo).
    """
    expected = getattr(fn, "expected", 1)

    def problems(md):
        n = len(fn(md))
        return [] if n == expected else ["%s: %d bloques, esperados %d" % (fn.__name__, n, expected)]

    def remove(md):
        out = md
        for frag in fn(md):
            self_check = out.replace(frag, "", 1)
            assert self_check != out
            out = self_check
        return out

    return problems, remove


def head_remove(head_rx):
    """Quita del texto (sin distinguir lineas) las coincidencias del encabezado de la entrada."""
    return lambda md: re.sub(head_rx, "### Anadido (quitado)", md, flags=re.M)


CASES = []   # (nombre, problemas(md), quita_la_entrada(md), texto que debe aparecer en los problemas cuando falta la entrada)


def case(name, problems, remove, expect):
    CASES.append((name, problems, remove, expect))


for _name, _fn in (("c05 history_frags", c05.history_frags), ("c05 history_findings_frags", c05.history_findings_frags),
                   ("c05 history_trello_frags", c05.history_trello_frags), ("c06 history_frags", c06.history_frags),
                   ("c20 history_frags", c20.history_frags), ("p11 history_frags", p11.history_frags),
                   ("p12 history_frags", p12.history_frags), ("p13a history_frags", p13a.history_frags),
                   ("p13b history_frags", p13b.history_frags)):
    _p, _r = frags_case(_fn)
    case(_name, _p, _r, "bloques")

case("p5 other_docs_problems", lambda md: p5.other_docs_problems(p5.read_text(p5.CLAUDE_MD), md),
     lambda md: md.replace("Fase 5, T8", "Fase 5, Tx"), "Fase 5, T8")
case("p7 history_problems", p7.history_problems,
     lambda md: md.replace(p7.history_entry(md), "") if p7.history_entry(md) else md, "falta la entrada")
case("p8 history_problems", p8.history_problems,
     lambda md: md.replace(p8.history_entry(md), "") if p8.history_entry(md) else md, "falta la entrada")
case("p9 history_problems", p9.history_problems, lambda md: p9.drop(md, p9.HISTORY_REQUIRED[0][1]),
     "falta: " + p9.HISTORY_REQUIRED[0][0])
case("p10 history_problems", p10.history_problems, head_remove(p10.HISTORY_HEAD), "falta la entrada")


def bases(real):
    """Las dos bases de cada prueba: la entrada en `[Sin publicar]` (el archivo real) y en una seccion versionada."""
    return (("sin publicar", real), ("versionada", into_versioned(real)))


class FourteenChecks(unittest.TestCase):
    def setUp(self):
        self.real = real_history()

    def test_there_are_fourteen_checks(self):
        self.assertEqual(len(CASES), 14)

    def test_real_history_passes_in_unreleased(self):
        for name, problems, _remove, _expect in CASES:
            with self.subTest(check=name):
                self.assertEqual(problems(self.real), [])

    def test_real_history_has_a_versioned_section_in_the_fixture(self):
        moved = into_versioned(self.real)
        self.assertEqual([t for t, _ in hr.sections(moved)][:2], ["Sin publicar", "1.2.3"])
        self.assertEqual(hr.unreleased_body(moved).strip(), "")

    def test_entry_inside_a_versioned_section_passes(self):
        moved = into_versioned(self.real)
        for name, problems, _remove, _expect in CASES:
            with self.subTest(check=name):
                self.assertEqual(problems(moved), [])

    def test_entry_inside_a_versioned_section_passes_with_crlf_and_bom(self):
        moved = "\ufeff" + into_versioned(self.real).replace("\n", "\r\n")
        for name, problems, _remove, _expect in CASES:
            with self.subTest(check=name):
                self.assertEqual(problems(moved), [])

    def test_mutant_without_the_entry_fails_with_its_reason(self):
        for base_name, base in bases(self.real):
            for name, problems, remove, expect in CASES:
                with self.subTest(check=name, where=base_name):
                    mutated = remove(base)
                    self.assertNotEqual(mutated, base, "el mutante no cambio el texto")
                    got = problems(mutated)
                    self.assertNotEqual(got, [])
                    self.assertTrue(any(expect in line for line in got), (expect, got))

    def test_mutant_outside_every_valid_section_fails_with_its_reason(self):
        # se rompen TODOS los encabezados validos (aunque haya una seccion versionada real): ninguna seccion valida
        for base_name, base in bases(self.real):
            for heading in INVALID_HEADINGS:
                bad = out_of_every_section(base, heading)
                self.assertEqual(hr.sections(bad), [])
                for name, problems, _remove, expect in CASES:
                    with self.subTest(check=name, where=base_name, heading=heading):
                        got = problems(bad)
                        self.assertNotEqual(got, [])
                        self.assertTrue(any(expect in line for line in got), (expect, got))

    def test_strong_mutant_valid_empty_unreleased_and_entry_under_other_fails(self):
        for base_name, base in bases(self.real):
            bad = valid_empty_unreleased_and_entry_under_other(base)
            for name, problems, _remove, expect in CASES:
                with self.subTest(check=name, where=base_name):
                    got = problems(bad)
                    self.assertNotEqual(got, [])
                    self.assertTrue(any(expect in line for line in got), (expect, got))

    def test_entry_under_a_dated_heading_without_brackets_fails(self):
        for base_name, base in bases(self.real):
            bad = valid_empty_unreleased_and_entry_under_other(base).replace("## [Otra]", "## 2026-12-26 - lo de antes", 1)
            for name, problems, _remove, _expect in CASES:
                with self.subTest(check=name, where=base_name):
                    self.assertNotEqual(problems(bad), [])


# --- los modulos enteros sobre un HISTORY.md con una seccion versionada --------------------------------------------------------
MODULES = (c05, c06, c20, p5, p7, p8, p9, p10, p11, p12, p13a, p13b)


@contextlib.contextmanager
def patched_history(module, path):
    """Apunta a `path` toda referencia de nivel de modulo al HISTORY.md real: la constante `HISTORY` y los valores de los
    diccionarios (algunos modulos arman al importar una tabla `{nombre: ruta}`)."""
    with contextlib.ExitStack() as stack:
        for name, value in list(vars(module).items()):
            if value == HISTORY and isinstance(value, str):
                stack.enter_context(mock.patch.object(module, name, path))
            elif isinstance(value, dict) and any(v == HISTORY for v in value.values() if isinstance(v, str)):
                stack.enter_context(mock.patch.dict(value, {k: path for k, v in value.items() if v == HISTORY}))
        yield


def history_tests(module):
    """Los casos de prueba del modulo que leen HISTORY.md (la constante, `self.history`, la tabla PATHS o una clase `Real...`)."""
    suite = unittest.TestSuite()
    for group in unittest.TestLoader().loadTestsFromModule(module):
        for test in group:
            method = getattr(test, test._testMethodName)
            if re.search(r"HISTORY\b|self\.history\b|history_|PATHS\b|^Real", inspect.getsource(method) + type(test).__name__, re.M):
                suite.addTest(test)
    return suite


class WholeModulesOnVersionedHistory(unittest.TestCase):
    """Cada prueba de los 12 modulos que toca HISTORY.md pasa con el archivo real transformado (todo `[Sin publicar]` movido a
    `## [1.2.3] - 2026-12-26`): la constante HISTORY de cada modulo se apunta a un archivo temporal con ese texto."""

    def test_history_tests_of_every_module_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "HISTORY.md")
            with open(path, "wb") as f:
                f.write(into_versioned(real_history()).encode("utf-8"))
            for module in MODULES:
                with self.subTest(module=module.__name__):
                    suite = history_tests(module)
                    self.assertGreater(suite.countTestCases(), 0)
                    with patched_history(module, path):
                        result = unittest.TestResult()
                        suite.run(result)
                    self.assertEqual(result.failures + result.errors, [],
                                     [str(t) for t, _ in result.failures + result.errors])

    def test_control_a_history_without_the_entries_fails_every_module(self):
        # control positivo: si la constante no se apuntara de verdad al archivo temporal, esta prueba no veria fallos
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "HISTORY.md")
            with open(path, "wb") as f:
                f.write(b"# Historial\n\n## [Sin publicar]\n\n## 2026-11-19\n")
            for module in MODULES:
                with self.subTest(module=module.__name__):
                    with patched_history(module, path):
                        result = unittest.TestResult()
                        history_tests(module).run(result)
                    self.assertNotEqual(result.failures + result.errors, [])


if __name__ == "__main__":
    unittest.main()
