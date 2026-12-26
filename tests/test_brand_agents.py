import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "assets", "brand", "src"))

import names  # noqa: E402  (fuente unica de los nombres de rol)

from agents_data import AGENTS  # noqa: E402


def frontmatter(path):
    with open(path, encoding="utf-8") as f:
        text = f.read().replace("\r\n", "\n")
    m = re.match(r"---\n(.*?)\n---\n", text, re.S)
    assert m, f"{path}: sin frontmatter"
    return m.group(1)


def field(fm, key):
    m = re.search(rf"^{key}:[ \t]*(.+)$", fm, re.M)
    return m.group(1).strip() if m else None


def guard_is_write(matcher):
    """True si el matcher del hook cubre Write y no Bash: el hook de escritura (`planner` o `docs`) frente al de Bash (`tests-only`)."""
    if matcher is None:
        return False
    tools = matcher.split("|")
    return "Write" in tools and "Bash" not in tools


class BrandAgentsSync(unittest.TestCase):
    def test_nine_agents_match_files(self):
        files = sorted(f[:-3] for f in os.listdir(os.path.join(ROOT, "agents")) if f.endswith(".md"))
        self.assertEqual(sorted(a[0] for a in AGENTS), files,
                         "AGENTS (assets/brand/src/agents_data.py) y agents/*.md no listan los mismos agentes")

    def test_fields_match_frontmatter(self):
        for name, _role, model, tools, writes, guarded in AGENTS:
            with self.subTest(agent=name):
                fm = frontmatter(os.path.join(ROOT, "agents", f"{name}.md"))
                hint = f"; actualiza agents_data.py o agents/{name}.md y regenera los SVG"
                self.assertEqual(field(fm, "name"), name, f"{name}: name{hint}")
                self.assertEqual(field(fm, "model"), model, f"{name}: model{hint}")
                self.assertEqual(field(fm, "tools"), tools, f"{name}: tools{hint}")
                self.assertEqual(re.search(r"^hooks:", fm, re.M) is not None, bool(guarded),
                                 f"{name}: guarded vs 'hooks:'{hint}")
                self.assertIn(guarded, (None, "bash", "write"), f"{name}: guard value{hint}")
                matcher = re.search(r'^\s*- matcher: "([^"]*)"', fm, re.M)
                self.assertEqual(guarded == "bash", bool(matcher) and "Bash" in matcher.group(1).split("|"),
                                 f"{name}: guard 'bash' iff the matcher has Bash{hint}")
                self.assertEqual(guarded == "write", guard_is_write(matcher.group(1) if matcher else None),
                                 f"{name}: guard 'write' iff the matcher has Write and not Bash{hint}")
                has_write = any(t in tools.split(", ") for t in ("Edit", "Write"))
                self.assertEqual(bool(writes), has_write,
                                 f"{name}: writes vs Edit/Write en tools{hint}")


class GuardKindHelper(unittest.TestCase):
    """Control de mutacion sobre datos sinteticos: la regla `write` si y solo si el matcher tiene Write y no Bash."""

    def test_write_iff_the_matcher_has_write_and_not_bash(self):
        self.assertTrue(guard_is_write("Write|Edit|NotebookEdit|MultiEdit"))
        self.assertFalse(guard_is_write("Write|Edit|NotebookEdit|Bash"))   # el de pruebas: Bash manda (`bash`)
        self.assertFalse(guard_is_write("Bash"))
        self.assertFalse(guard_is_write("Edit|NotebookEdit"))
        self.assertFalse(guard_is_write(None))



class StatusLabel(unittest.TestCase):
    """Parte T4 de la tarjeta c06: `status_label` no debe rotular un agente `write` sin escritura como `guarded Bash`."""

    @classmethod
    def setUpClass(cls):
        try:
            import build_round2
        except ImportError as exc:   # los generadores necesitan fontTools y uharfbuzz (herramienta de build)
            raise unittest.SkipTest("build_round2 no importa: %s" % type(exc).__name__)
        cls.label = staticmethod(build_round2.status_label)

    def test_write_guard_without_writes_is_not_labelled_guarded_bash(self):
        text = self.label("", "write")
        self.assertNotIn("Bash", text)
        self.assertIn("no Edit/Write", text)

    def test_the_other_labels_do_not_change(self):
        self.assertEqual(self.label("tests", "bash"), "writes tests \u00b7 guarded Bash")
        self.assertEqual(self.label("", "bash"), "no Edit/Write \u00b7 guarded Bash")
        self.assertEqual(self.label("", None), "no Edit/Write")
        self.assertEqual(self.label("plans", None), "writes: plans")
        self.assertEqual(self.label("plans", "write"), "writes: plans \u00b7 guarded")


BRAND_DIR = os.path.join(ROOT, "assets", "brand")
# SVG que nombran agentes con ids. La hoja de marca dibuja el especimen como trazos: ni esta lista ni la prueba de
# nombres anteriores sobre los SVG la vigilan; la vigila el escaneo de assets/brand/src/*.py (caso 24 de la Fase 6)
NAMING_SVGS = ["agent-catalog-dark.svg", "agent-catalog-light.svg", "architecture-star-dark.svg",
               "architecture-star-light.svg", "slide-3-roster.svg"]


def word_in(word, text):
    # limite de palabra: un nombre anterior puede ser subcadena de otra palabra (el del redactor lo es de "describe")
    return re.search(r"(?<![A-Za-z0-9_])" + re.escape(word) + r"(?![A-Za-z0-9_])", text) is not None


class BrandSvgNames(unittest.TestCase):
    """Caso 24: los SVG de marca muestran los nombres vigentes y ninguno anterior."""

    def read(self, name):
        with open(os.path.join(BRAND_DIR, name), encoding="utf-8") as f:
            return f.read()

    def test_agents_data_names_are_the_current_roles(self):
        self.assertEqual(sorted(a[0] for a in AGENTS), names.ROLES)

    def test_word_boundary_helper(self):
        old = next(k for k, v in names.LEGACY.items() if v == names.WRITER)
        self.assertFalse(word_in(old, "de" + old))
        self.assertTrue(word_in(old, 'id="card-%s"' % old))

    def test_no_svg_contains_a_previous_name(self):
        for name in sorted(f for f in os.listdir(BRAND_DIR) if f.endswith(".svg")):
            text = self.read(name)
            for old in names.LEGACY:
                with self.subTest(svg=name, old=old):
                    self.assertFalse(word_in(old, text), f"{name} nombra al agente anterior {old}")

    def test_naming_svgs_show_the_nine_current_names(self):
        # Solo verifica ids y <desc>: el texto visible son trazos. La regla de que ningun SVG se edita a mano y V3
        # (revision visual) cubren el resto.
        for name in NAMING_SVGS:
            text = self.read(name)
            for role in names.ROLES:
                with self.subTest(svg=name, role=role):
                    self.assertTrue(word_in(role, text), f"{name} no muestra {role}")

    def src_texts(self):
        src = os.path.join(BRAND_DIR, "src")
        out = {}
        for name in sorted(f for f in os.listdir(src) if f.endswith(".py")):
            with open(os.path.join(src, name), encoding="utf-8") as f:
                out[name] = f.read()
        return out

    def test_no_brand_src_contains_a_previous_name(self):
        # Texto plano: no importa fontTools. Cubre SPECIMEN de build_round3.py, que sale como trazos en la hoja.
        texts = self.src_texts()
        self.assertIn("build_round3.py", texts)
        self.assertIn("SPECIMEN", texts["build_round3.py"])
        for name, text in texts.items():
            for old in names.LEGACY:
                with self.subTest(src=name, old=old):
                    self.assertFalse(word_in(old, text), f"{name} nombra al agente anterior {old}")

    def test_brand_src_scan_catches_a_previous_name_in_specimen(self):
        # Control de mutacion en memoria: un nombre anterior en SPECIMEN debe detectarse.
        text = self.src_texts()["build_round3.py"]
        old = sorted(names.LEGACY)[0]
        mutated = re.sub(r'("mono500", 16, ")[^"]*(")', lambda m: m.group(1) + old + m.group(2), text, count=1)
        self.assertNotEqual(mutated, text)
        self.assertTrue(word_in(old, mutated))
        self.assertFalse(word_in(old, text))


if __name__ == "__main__":
    unittest.main()
