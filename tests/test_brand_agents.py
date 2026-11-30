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
                self.assertEqual(re.search(r"^hooks:", fm, re.M) is not None, guarded,
                                 f"{name}: guarded vs 'hooks:'{hint}")
                has_write = any(t in tools.split(", ") for t in ("Edit", "Write"))
                self.assertEqual(bool(writes), has_write,
                                 f"{name}: writes vs Edit/Write en tools{hint}")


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
