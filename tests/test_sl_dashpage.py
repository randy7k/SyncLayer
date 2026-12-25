"""Pruebas de tools/sl_dashpage.py (tarjeta c19, T1, T2 y T3): escapado, constantes y `render` de la pagina del Dashboard."""

import ast
import copy
import hashlib
import html
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import unicodedata
import unittest
from html.parser import HTMLParser

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import product_ref as pr  # noqa: E402
import sl_cli  # noqa: E402
import sl_dash as sd  # noqa: E402
import sl_dashpage as dp  # noqa: E402
import sl_product as sp  # noqa: E402
from test_levels import promise_hits  # noqa: E402
from test_ui_static import forbidden_hits  # noqa: E402
import test_sl_dash_data as td  # noqa: E402

MODULE_PATH = os.path.join(ROOT, "tools", "sl_dashpage.py")


def visible(c):
    return "&lt;U+%04X&gt;" % ord(c)


def printable_ascii(text):
    return all(32 <= ord(c) <= 126 for c in text)


HIDDEN_CORPUS = (
    [chr(n) for n in range(0, 32)] + [chr(0x7F)] + [chr(n) for n in range(0x80, 0xA0)] +
    [chr(n) for n in range(0x202A, 0x202F)] + [chr(n) for n in range(0x2066, 0x206A)] +
    [chr(n) for n in range(0x200B, 0x2010)] +
    [chr(0x061C), chr(0xFEFF), chr(0x2028), chr(0x2029), chr(0x00AD), chr(0xD800), chr(0xDFFF), chr(0xE000),
     chr(0x034F), chr(0xFE0F), chr(0xE0100), chr(0x180B), chr(0x2060), chr(0x206F), chr(0xFFF9), chr(0xE0001)]
)
FORBIDDEN_TEXT_CHARS = "<>&\"'`="
SPECIALS = {"&":"&#x26;", "<": "&#x3C;", ">": "&#x3E;", '"': "&#x22;", "'": "&#x27;", "`": "&#x60;", "=": "&#x3D;"}


class Escape(unittest.TestCase):
    def test_each_special_character_becomes_a_numeric_reference(self):
        for char, ref in SPECIALS.items():
            self.assertEqual(dp.escape(char), ref)
            self.assertEqual(dp.escape("a" + char + "b"), "a" + ref + "b")

    def test_hidden_characters_become_the_visible_form(self):
        for c in HIDDEN_CORPUS:
            self.assertEqual(dp.escape(c), visible(c), hex(ord(c)))

    def test_newline_tab_and_return_are_also_visible(self):
        for c in "\n\t\r":
            self.assertEqual(dp.escape(c), visible(c))

    def test_non_ascii_becomes_a_hex_reference(self):
        self.assertEqual(dp.escape("\u00e9"), "&#xE9;")
        self.assertEqual(dp.escape("\u4e2d"), "&#x4E2D;")
        self.assertEqual(dp.escape("\U0001F600"), "&#x1F600;")

    def test_plain_ascii_passes_unchanged(self):
        text = "Login form: 12 cards, v1.2.3 (ok) [x] -/+ ,;:!?*#%$@^~|{}\\ _"
        self.assertEqual(dp.escape(text), text)

    def test_the_output_is_always_printable_ascii(self):
        text = "".join(HIDDEN_CORPUS) + "".join(SPECIALS) + "\u00e9\u4e2d\U0001F600 abc"
        self.assertTrue(printable_ascii(dp.escape(text)))
        for n in list(range(0, 0x3000)) + [0xFFFF, 0x10000, 0x10FFFF]:
            self.assertTrue(printable_ascii(dp.escape(chr(n))), hex(n))

    def test_no_forbidden_character_survives_in_the_basic_plane(self):
        for n in range(0, 0x10000):
            out = dp.escape(chr(n))
            for bad in ('<', '>', '"', "'", "`", "=", "\n", "\t", "\r"):
                self.assertNotIn(bad, out, hex(n))
            # el unico & permitido abre una referencia completa de las formas fijas
            self.assertRegex(out, r"\A(?:[ -~]|&#x[0-9A-F]+;|&lt;U\+[0-9A-F]{4,6}&gt;)\Z", hex(n))
            if "&" not in out:
                self.assertEqual(out, chr(n))

    def test_round_trip_through_an_html_parser(self):
        text = "a<b>&c\"d'e`f=g\u00e9\u4e2d\u202e\x00\n"
        expect = ""
        look = sp.lookalike_indexes(text)
        for i, c in enumerate(text):
            if c in "\n\t\r" or i in look or sp.has_hidden_chars(c):
                expect += "<U+%04X>" % ord(c)
            else:
                expect += c
        self.assertEqual(html.unescape(dp.escape(text)), expect)

    def test_an_already_escaped_text_is_not_unescaped(self):
        self.assertEqual(dp.escape("&lt;"), "&#x26;lt;")
        self.assertEqual(html.unescape(dp.escape("&lt;")), "&lt;")
        self.assertEqual(dp.escape("&#x3c;"), "&#x26;#x3c;")

    def test_each_character_is_handled_once(self):
        # una referencia producida no se vuelve a escapar
        self.assertEqual(dp.escape("<&"), "&#x3C;&#x26;")
        self.assertEqual(dp.escape("\x00&"), "&lt;U+0000&gt;&#x26;")

    def test_empty_text(self):
        self.assertEqual(dp.escape(""), "")

    def test_a_non_text_value_is_refused_with_a_fixed_message(self):
        for bad in (None, 1, b"x", ["a"], 1.5, True):
            with self.assertRaises(TypeError) as ctx:
                dp.escape(bad)
            self.assertNotIn(repr(bad), str(ctx.exception))

    def test_a_str_subclass_is_accepted_as_text_only_if_exact(self):
        class S(str):
            pass
        with self.assertRaises(TypeError):
            dp.escape(S("x"))


class Lookalikes(unittest.TestCase):
    SPACES = [0x00A0, 0x1680] + list(range(0x2000, 0x200B)) + [0x202F, 0x205F, 0x3000]

    def test_every_space_but_the_plain_one_is_written_out(self):
        for n in self.SPACES:
            self.assertEqual(unicodedata.category(chr(n)), "Zs", hex(n))
            self.assertEqual(dp.escape("a" + chr(n) + "b"), "a" + visible(chr(n)) + "b", hex(n))
        self.assertEqual(dp.escape("a b"), "a b")

    def test_only_the_first_mark_after_a_base_character_stays(self):
        mark = "\u030d"
        self.assertEqual(dp.escape("a" + mark), "a&#x30D;")
        out = dp.escape("a" + mark * 199)
        self.assertEqual(out, "a&#x30D;" + visible(mark) * 198)
        self.assertEqual(dp.escape("a" + mark + "b" + mark), "a&#x30D;b&#x30D;")
        # un marco envolvente (Me) tambien cuenta como marca
        self.assertEqual(dp.escape("a\u0488\u0488"), "a&#x488;" + visible("\u0488"))
        self.assertEqual(dp.escape("a\u0488" + mark), "a&#x488;" + visible(mark))

    def test_a_mark_at_index_zero_is_written_out(self):
        self.assertEqual(dp.escape("\u0301Login"), visible("\u0301") + "Login")
        self.assertEqual(dp.escape("\u0301"), visible("\u0301"))
        import types
        from unittest import mock
        path = os.path.join(ROOT, "tools", "sl_product.py")
        with open(path, encoding="ascii") as handle:
            text = handle.read()
        old = "    out = set()\n    prev_mark = True"
        self.assertEqual(text.count(old), 1)
        mod = types.ModuleType("sl_product_zero")
        mod.__file__ = path
        exec(compile(text.replace(old, old.replace("True", "False")), path, "exec"), mod.__dict__)
        with mock.patch.object(sp, "lookalike_indexes", mod.lookalike_indexes):
            self.assertEqual(dp.escape("\u0301Login"), "&#x301;Login")
        self.assertNotEqual(dp.escape("\u0301Login"), "&#x301;Login")

    def test_a_mark_after_each_hidden_char_is_not_stacked(self):
        out = dp.escape("a" + ("\u0301\u200d") * 50)
        self.assertEqual(out.count("&#x301;"), 50)
        self.assertEqual(out.count(visible("\u200d")), 50)
        self.assertEqual(out.count(visible("\u0301")), 0)

    def test_the_output_has_no_stack_of_marks(self):
        out = dp.escape("a" + "\u030d\u0300\u20dd" * 50 + " \u00a0\u3000")
        self.assertLessEqual(out.count("&#x"), 1)

    def test_the_cut_marker_is_outside_the_isolation_element(self):
        data = copy.deepcopy(dict(CORPUS)["open"])
        data["doing"][0]["title"] = "a" + "\u030d" * (dp.CAP_TEXT + 5)
        title = data["doing"][0]["title"]
        got = parse(dp.render(data))
        self.assertIn(vis(title), got.bdi)
        self.assertIn(dp.TEXTS["cut"], got.outside)


class LookalikeMutants(unittest.TestCase):
    def mutant(self, old, new):
        base = read_module()
        self.assertEqual(base.count(old), 1, old)
        return load_mutant(base.replace(old, new), "look")

    def test_escape_without_the_lookalike_rule_leaves_spaces_and_stacked_marks(self):
        mut = self.mutant("or i in lookalikes ", "")
        self.assertEqual(mut.escape("a\u00a0"), "a&#xA0;")
        self.assertNotEqual(mut.escape("a" + "\u030d" * 3), dp.escape("a" + "\u030d" * 3))

    def test_the_cut_marker_inside_the_isolation_element_is_caught(self):
        mut = self.mutant('''    out = "<bdi>" + _t(text) + "</bdi>"
    if len(text) > CAP_TEXT:
        out += " <strong>" + TEXTS["cut"] + "</strong>"''', '''    out = "<bdi>" + _t(text) + (" " + TEXTS["cut"] if len(text) > CAP_TEXT else "") + "</bdi>"''')
        data = copy.deepcopy(dict(CORPUS)["open"])
        data["doing"][0]["title"] = "a" * (dp.CAP_TEXT + 1)
        got = parse(mut.render(data))
        self.assertNotIn(dp.TEXTS["cut"], got.outside)
        self.assertIn(dp.TEXTS["cut"], parse(dp.render(data)).outside)


class EscapeTable(unittest.TestCase):
    def sample(self):
        out = list(HIDDEN_CORPUS)
        out += [chr(n) for n in range(0xFE00, 0xFE10)] + [chr(n) for n in range(0xE0100, 0xE0110)]
        out += [chr(n) for n in (0x115F, 0x1160, 0x3164, 0xFFA0, 0x2800, 0x17B4, 0x17B5, 0x034F, 0x180C, 0x180D, 0x180F)]
        out += [chr(n) for n in range(0xE0000, 0xE0080)] + [chr(n) for n in range(0xFFF9, 0xFFFC)]
        out += [chr(n) for n in range(0x206A, 0x2070)] + [chr(n) for n in range(0x2060, 0x2065)]
        return out

    def test_everything_visible_escapes_marks_is_marked(self):
        for c in self.sample() + [chr(n) for n in range(0, 0x3000)]:
            if c in "\n\t":
                continue
            if sl_cli.visible_escapes(c) != c:
                self.assertEqual(dp.escape(c), visible(c), hex(ord(c)))

    def test_everything_has_hidden_chars_marks_is_marked(self):
        for c in self.sample() + [chr(n) for n in range(0, 0x3000)]:
            if sp.has_hidden_chars(c):
                self.assertEqual(dp.escape(c), visible(c), hex(ord(c)))

    def test_the_whole_basic_plane_agrees_with_the_tables(self):
        for n in range(0, 0x10000):
            c = chr(n)
            hidden = (c in "\n\t\r" or sp.has_hidden_chars(c) or (unicodedata.category(c) == "Zs" and c != " ")
                      or unicodedata.category(c) in ("Mn", "Me"))  # una marca sola no tiene base
            self.assertEqual(dp.escape(c).startswith("&lt;U+"), hidden, hex(n))


class Constants(unittest.TestCase):
    def test_file_name_and_prefix(self):
        self.assertEqual(dp.PAGE_FILE, "dashboard.html")
        self.assertTrue(dp.PAGE_MARKER.startswith("<!-- synclayer-dashboard v1"))
        self.assertEqual(dp.PAGE_PREFIX, b"<!DOCTYPE html>\n" + dp.PAGE_MARKER.encode("ascii") + b"\n")
        self.assertTrue(dp.PAGE_PREFIX.isascii())
        self.assertEqual(dp.PAGE_PREFIX.split(b"\n")[1], dp.PAGE_MARKER.encode("ascii"))

    def test_csp(self):
        self.assertEqual(dp.PAGE_CSP, "default-src 'none'; base-uri 'none'; form-action 'none'")

    def test_section_ids_and_caps(self):
        self.assertEqual(dp.SECTION_IDS, ("avisos", "sprint", "en-curso", "hecho", "por-hacer", "planificado"))
        self.assertEqual((dp.CAP_PROBLEMS, dp.CAP_CARDS, dp.CAP_SPRINTS, dp.CAP_RELEASES, dp.CAP_RELEASE_KEYS, dp.CAP_TEXT),
                         (200, 100, 10, 10, 50, 200))

    def test_the_file_name_fits_the_data_file_rule(self):
        import ui_config
        self.assertTrue(ui_config._DATA_NAME_RE.match(dp.PAGE_FILE))

    def test_allowed_tags(self):
        self.assertEqual(set(dp.ALLOWED_TAGS), {"html", "head", "meta", "title", "body", "main", "section", "h1", "h2", "h3",
                                                "p", "ul", "li", "table", "caption", "thead", "tbody", "tr", "th", "td",
                                                "strong", "bdi"})
        for tag in ("script", "style", "link", "a", "form", "img"):
            self.assertNotIn(tag, dp.ALLOWED_TAGS)

    def test_the_enumeration_tables_cover_the_data_layer_exactly(self):
        # Esta es la unica comprobacion de la invariante: el modulo no lleva `assert` al importar (que un fallo de
        # import tumbe sl_cli en c20 no es aceptable) y por eso la fija la prueba.
        pairs = (("state_status", sd.STATE_STATUSES), ("prd", sd.PRD_STATUSES), ("approval", sd.APPROVAL_STATUSES),
                 ("cards_status", sd.CARDS_STATUSES), ("board", sd.BOARD_STATUSES), ("label", sd.NEXT_LABELS),
                 ("state", sd.COLUMNS))
        self.assertEqual(set(dp.ENUM_TEXTS), set(name for name, _ in pairs))
        for name, values in pairs:
            table = dp.ENUM_TEXTS[name]
            self.assertEqual(tuple(table), tuple(values), name)
            for text in table.values():
                self.assertIsInstance(text, str)
                self.assertTrue(printable_ascii(text), text)
                for bad in FORBIDDEN_TEXT_CHARS:
                    self.assertNotIn(bad, text, name)

    def test_fixed_texts_are_ascii_without_markup(self):
        for key, text in dp.TEXTS.items():
            self.assertIsInstance(text, str, key)
            self.assertTrue(printable_ascii(text), key)
            for bad in FORBIDDEN_TEXT_CHARS:
                self.assertNotIn(bad, text, key)

    def test_the_header_and_label_tables_are_ascii_without_markup(self):
        texts = [t for cols in dp.HEADERS.values() for t in cols] + [label for _, label in dp.COUNT_LABELS]
        for text in texts:
            self.assertTrue(printable_ascii(text), text)
            for bad in FORBIDDEN_TEXT_CHARS:
                self.assertNotIn(bad, text)
        self.assertLessEqual(set(k for k, _ in dp.COUNT_LABELS), set(sd.COUNT_KEYS))


def _attr_name(node):
    return node.value.id if isinstance(node.value, ast.Name) else None


ALLOWED_IMPORTS = {"sl_dash", "sl_product"}
ALLOWED_ATTRS = {
    "sl_dash": {"TOP_KEYS", "SPRINT_KEYS", "PLANNED_KEYS", "CARD_KEYS", "COUNT_KEYS", "NEXT_KEYS", "STATE_STATUSES",
                 "PRD_STATUSES", "APPROVAL_STATUSES", "CARDS_STATUSES", "BOARD_STATUSES", "NEXT_LABELS", "MESSAGES",
                 "MSG_NO_SPRINT", "MSG_TOKENS_STALE"},
    "sl_product": {"has_hidden_chars", "lookalike_indexes"},
}
FORBIDDEN_NAMES = {"open", "exec", "eval", "compile", "__import__", "getattr", "setattr", "delattr", "globals",
                   "locals", "vars", "input", "__builtins__", "breakpoint",
                   "gi_frame", "cr_frame", "ag_frame", "tb_frame", "f_globals", "f_builtins", "f_locals", "f_back"}
FORBIDDEN_TEXT = ("sl_trello", "environ", "getenv", "subprocess", "socket")


def dashpage_problems(text):
    """Defensa en profundidad: la garantia de ausencia de efectos es la prueba de eventos del interprete (T2)."""
    tree = ast.parse(text)
    problems = []
    ok_values = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            if node.attr in ALLOWED_ATTRS.get(node.value.id, ()):
                ok_values.add(id(node.value))
    for word in FORBIDDEN_TEXT:
        if word in text:
            problems.append("texto prohibido: " + word)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name not in ALLOWED_IMPORTS:
                    problems.append("import no permitido: " + alias.name)
                if alias.asname is not None:
                    problems.append("import con alias: " + alias.name)
        elif isinstance(node, ast.ImportFrom):
            problems.append("from-import no permitido")
        elif isinstance(node, ast.Name):
            if node.id in FORBIDDEN_NAMES:
                problems.append("nombre prohibido: " + node.id)
            if node.id in ALLOWED_ATTRS and id(node) not in ok_values:
                problems.append("%s fuera de un atributo permitido" % node.id)
        elif isinstance(node, ast.Attribute):
            if node.attr in FORBIDDEN_NAMES:
                problems.append("atributo prohibido: " + node.attr)
            if node.attr.startswith("__") and node.attr != "__init__":
                problems.append("atributo dunder: " + node.attr)
            owner = _attr_name(node)
            if owner in ALLOWED_ATTRS and node.attr not in ALLOWED_ATTRS[owner]:
                problems.append("atributo de %s no permitido: %s" % (owner, node.attr))
    return problems


class Static(unittest.TestCase):
    def read(self):
        with open(MODULE_PATH, encoding="utf-8") as handle:
            return handle.read()

    def test_the_module_is_clean(self):
        self.assertEqual(dashpage_problems(self.read()), [])

    def test_the_verifier_catches_mutants(self):
        base = self.read()
        self.assertEqual(dashpage_problems(base), [])
        mutants = {
            "import subprocess\n": "import no permitido",
            "import os\n": "import no permitido: os",
            "import socket\n": "import no permitido: socket",
            "import html\n": "import no permitido: html",
            "import unicodedata\n": "import no permitido: unicodedata",
            "import datetime\n": "import no permitido: datetime",
            "import sl_cli\n": "import no permitido: sl_cli",
            "import ui_config\n": "import no permitido: ui_config",
            "import sl_trello\n": "import no permitido: sl_trello",
            "from os import path\n": "from-import",
            "import sl_dash as d\n": "import con alias: sl_dash",
            "import sl_product as sp\nx = sp.read_area_file\n": "import con alias: sl_product",
            "x = sl_product.read_area_file\n": "atributo de sl_product no permitido",
            "x = sl_product.os\n": "atributo de sl_product no permitido",
            "x = sl_dash.build\n": "atributo de sl_dash no permitido: build",
            "_p = sl_product\nx = _p.read_area_file\n": "sl_product fuera de un atributo",
            "_d = sl_dash\nx = _d.build\n": "sl_dash fuera de un atributo",
            "x = sl_dash.__dict__\n": "atributo dunder",
            "x = open('f')\n": "nombre prohibido: open",
            "eval('1')\n": "nombre prohibido: eval",
            "exec('1')\n": "nombre prohibido: exec",
            "x = compile('1', 'f', 'eval')\n": "nombre prohibido: compile",
            "x = __import__('os')\n": "nombre prohibido",
            "x = getattr(sl_dash, 'build')\n": "nombre prohibido: getattr",
            "x = globals()\n": "nombre prohibido: globals",
            "x = y.open('f')\n": "atributo prohibido: open",
            "x = (a for a in ()).gi_frame.f_builtins\n": "atributo prohibido: gi_frame",
            "# sl_trello\n": "texto prohibido: sl_trello",
            "x = 'environ'\n": "texto prohibido: environ",
            "x = 'getenv'\n": "texto prohibido: getenv",
            "x = 'subprocess'\n": "texto prohibido: subprocess",
            "x = 'socket'\n": "texto prohibido: socket",
        }
        for attr in ("gi_frame", "cr_frame", "ag_frame", "tb_frame", "f_globals", "f_builtins", "f_locals", "f_back"):
            mutants["x = y.%s\n" % attr] = "atributo prohibido: " + attr
        for extra, reason in mutants.items():
            found = dashpage_problems(base + "\n" + extra)
            self.assertTrue(any(reason in p for p in found), (extra, found))

    def test_the_module_is_ascii_without_cr_or_nul(self):
        with open(MODULE_PATH, "rb") as handle:
            data = handle.read()
        self.assertTrue(data.isascii())
        self.assertNotIn(b"\r", data.replace(b"\r\n", b"\n"))
        self.assertNotIn(b"\x00", data)

    def test_only_the_closed_attribute_lists_are_used(self):
        tree = ast.parse(self.read())
        for owner, allowed in ALLOWED_ATTRS.items():
            used = set(n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name)
                       and n.value.id == owner)
            self.assertLessEqual(used, allowed, owner)

    def test_the_module_has_no_markup_for_controls_or_links(self):
        text = self.read()
        for word in ("<form", "<input", "<button", "<a ", "href"):
            self.assertNotIn(word, text)

    def test_the_data_layer_does_not_name_the_page_module(self):
        # c20 (T1): sl_cli ya importa sl_dashpage (el escritor del Dashboard); la capa de datos y el estado siguen sin nombrarlo
        for rel in ("sl_dash.py", "sl_product.py"):
            with open(os.path.join(ROOT, "tools", rel), encoding="utf-8") as handle:
                self.assertNotIn("sl_dashpage", handle.read(), rel)


# ---------------------------------------------------------------------------------------------------------------------
# T2: render
# ---------------------------------------------------------------------------------------------------------------------

NOW = "2026-12-24T12:00:00Z"
START = "2026-12-20T10:00:00Z"
ENTRY_BASE = {"slug": "login-form", "state": "backlog", "sprint": None, "points": None, "id": None, "intervals": [],
              "measure": None, "release": None}


def entry(**over):
    base = dict(ENTRY_BASE)
    base.update(over)
    return base


def make_cards(keys):
    return dict((k, {"title": "Title " + k, "estimate": 3, "priority": 2}) for k in keys)


def closed_sprint(n=1):
    return pr.sprint_dict(n=n, state="closed", started="2026-12-10T10:00:00Z", closed="2026-12-18T10:00:00Z",
                          committed=["c01"], points_committed=5, points_done=3, budget_tokens=100, measured_tokens=50)


def open_sprint():
    return pr.sprint_dict(n=2, state="open", started=START, committed=["c02", "c03", "c04"], points_committed=8,
                          budget_tokens=1000, cap_days=5, measured_tokens=40)


def planning_sprint():
    return pr.sprint_dict(n=2, state="planning", committed=["c04"])


def small_state(sprints, branch="main"):
    st = pr.state_dict()
    st["cards"] = {
        "c01": entry(state="done", sprint=1, points=3, release="1.0.0"),
        "c02": entry(state="done", sprint=2, points=5),
        "c03": entry(state="doing", sprint=2),
        "c04": entry(state="todo", sprint=2),
        "c05": entry(state="backlog"),
        "c06": entry(state="cancelled"),
    }
    st["sprints"] = sprints
    st["releases"] = [{"version": "1.0.0", "date": "2026-12-18", "cards": ["c01"]}]
    st["config"]["integration_branch"] = branch
    return st


SMALL_ORDER = [("c07", "nueva"), ("c05", "backlog"), ("c04", "todo"), ("c03", "doing"), ("c02", "done"), ("c01", "done"),
               ("c06", "cancelled")]
SMALL_KEYS = ("c01", "c02", "c03", "c04", "c05", "c06", "c07")


def figures(**over):
    base = {"tokens_spent": 40, "measured": True, "cap_expired": False, "next": ("c04", "Tarjeta"), "new": ["c07"],
            "records": [1]}
    base.update(over)
    return base


def build(state_status="ok", state=None, prd_status="ok", cards=None, order=(), problems=(), blocked=(),
          cancel_blocked=(), fig=None, board="configured", card_files=7, prd_approval="approved", cards_status="ok"):
    return sd.build(state_status, state, prd_status, cards if cards is not None else make_cards(SMALL_KEYS), list(order),
                    list(problems), list(blocked), list(cancel_blocked), fig, board, NOW, card_files, prd_approval,
                    cards_status)


def big_data():
    st = pr.state_dict()
    keys = ["c%03d" % n for n in range(100, 250)]
    st["cards"] = dict((k, entry(state="backlog")) for k in keys)
    st["sprints"] = [closed_sprint(n) for n in range(1, 13)]
    st["releases"] = [{"version": "1.%d.0" % n, "date": "2026-12-18", "cards": ["c%02d" % i for i in range(1, 61)]}
                      for n in range(12)]
    st["config"]["integration_branch"] = "main"
    return build("ok", st, "ok", make_cards(keys), [(k, "backlog") for k in keys], ["problema %d" % n for n in range(250)],
                 [], [], figures(next=None, new=[], records=list(range(1, 13))))


def make_corpus():
    out = []
    open_state = small_state([closed_sprint(), open_sprint()])
    out.append(("open", build("ok", open_state, "ok", None, SMALL_ORDER, ["tarjeta c04: algo"], ["c04"], [], figures())))
    out.append(("open_doing", build("ok", open_state, "ok", None, SMALL_ORDER, [], [], [],
                                    figures(next=("c03", "En curso")))))
    out.append(("open_doing_blocked", build("ok", open_state, "ok", None, SMALL_ORDER, ["p"], ["c03"], ["c03"],
                                            figures(next=("c03", "En curso")))))
    out.append(("open_no_branch", build("ok", small_state([closed_sprint(), open_sprint()], None), "ok", None,
                                        SMALL_ORDER, [], [], [], figures())))
    out.append(("open_next_none", build("ok", open_state, "ok", None, SMALL_ORDER, [], [], [], figures(next=None))))
    out.append(("open_unmeasured", build("ok", open_state, "ok", None, SMALL_ORDER, [], [], [],
                                         figures(measured=False, tokens_spent=0, cap_expired=None))))
    out.append(("open_draft", build("ok", open_state, "ok", None, SMALL_ORDER, [], [], [], figures(),
                                    prd_approval="draft", cards_status="unreadable")))
    out.append(("planning", build("ok", small_state([closed_sprint(), planning_sprint()]), "ok", None, SMALL_ORDER, [], [],
                                  [], figures(next=None))))
    out.append(("no_sprint", build("ok", small_state([closed_sprint()]), "ok", None, SMALL_ORDER, [], [], [],
                                   figures(next=None))))
    empty = pr.state_dict()
    empty["config"]["integration_branch"] = "main"
    out.append(("empty", build("ok", empty, "ok", {}, [], [], [], [], figures(next=None, new=[], records=[]),
                               prd_approval=None)))
    out.append(("absent", build("absent", None, "absent", None, [], [], [], [], None, "not_configured", 0, None, "absent")))
    out.append(("invalid", build("invalid", None, "invalid", None, [], [], [], [], None, "not_configured", 3, None, "ok")))
    out.append(("internal", build("internal", None, "absent", None, [], [], [], [], None, "not_configured", 0, None,
                                  "absent")))
    out.append(("big", big_data()))
    return out


CORPUS = make_corpus()

HOSTILE = [
    "<script>alert(1)</script>", "\"><img src=x onerror=alert(1)>", "</title>", "</bdi>", "<!--", "-->", "&lt;", "&#x3c;",
    "javascript:", "'onmouseover=alert(1) x='", "a\x00b", "a\x1bb", "a\u202eb", "a\u2066b", "a\u200bb", "a\ufeffb",
    "a\u2028b", "caf\u00e9 \u4e2d \U0001F600", "<script>" * 40,
]
HOSTILE_ALL = "".join(HOSTILE[:17])
TEXT_FIELDS = ("title", "message", "version", "date", "started", "closed", "tokens_note", "sprint_message", "key")


def seed(data, payloads):
    """Copia de `data` con CADA hoja de texto libre reemplazada por una carga distinta; devuelve (copia, cargas)."""
    used = []

    def pay():
        text = payloads[len(used) % len(payloads)] + "ZQM"
        used.append(text)
        return text

    def walk(node, name=None):
        if type(node) is dict:
            return dict((k, walk(v, k)) for k, v in node.items())
        if type(node) is list:
            if node and all(type(i) is str for i in node):
                return [pay() for _ in node]
            return [walk(i) for i in node]
        if type(node) is str and name in TEXT_FIELDS:
            return pay()
        return node

    return walk(data), used


def vis(text):
    """Texto del <bdi> tal como lo decodifica un navegador: recortado a CAP_TEXT y con los ocultos visibles (el aviso
    de recorte va fuera del <bdi>)."""
    text = text[:dp.CAP_TEXT]
    look = sp.lookalike_indexes(text)
    return "".join("<U+%04X>" % ord(c) if (c in "\n\t\r" or i in look or sp.has_hidden_chars(c)) else c
                   for i, c in enumerate(text))


class Parsed(HTMLParser):
    VOID = ("meta",)

    def __init__(self):
        HTMLParser.__init__(self, convert_charrefs=True)
        self.events = []
        self.bdi = []
        self.outside = []
        self.comments = []
        self.decls = []
        self.stack = []
        self.buf = []

    def flush(self):
        if self.buf:
            text = "".join(self.buf)
            self.buf = []
            if text.strip():
                (self.bdi if self.stack and self.stack[-1] == "bdi" else self.outside).append(text)

    def handle_starttag(self, tag, attrs):
        self.flush()
        self.events.append(("start", tag, tuple(attrs)))
        if tag not in self.VOID:
            self.stack.append(tag)

    def handle_endtag(self, tag):
        self.flush()
        self.events.append(("end", tag))
        if self.stack and self.stack[-1] == tag:
            self.stack.pop()

    def handle_data(self, data):
        self.buf.append(data)

    def handle_comment(self, data):
        self.flush()
        self.comments.append(data)

    def handle_decl(self, decl):
        self.decls.append(decl)

    @property
    def tags(self):
        return set(e[1] for e in self.events if e[0] == "start")

    @property
    def text(self):
        return " ".join(self.bdi + self.outside)


def parse(page):
    parser = Parsed()
    parser.feed(page.decode("ascii"))
    parser.close()
    parser.flush()
    return parser


def page_bytes_ok(page):
    return all(b == 10 or 32 <= b <= 126 for b in page)


def raw_text_leftovers(page):
    text = page.decode("ascii")
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    return re.sub(r"<[^>]*>", "", text)


def hostile_failures(mod):
    """Etiquetas de las aserciones de `Hostile` que fallan para el modulo `mod` (vacio = ninguna)."""
    out = set()
    for _, data in CORPUS:
        for payloads in (HOSTILE, [HOSTILE_ALL]):
            seeded, used = seed(data, payloads)
            benign, _ = seed(data, ["x" * len(p) for p in payloads])
            page = mod.render(seeded)
            got = parse(page)
            if got.events != parse(mod.render(benign)).events:
                out.add("events")
            if not page_bytes_ok(page):
                out.add("bytes")
            for payload in used:
                if vis(payload) not in got.bdi:
                    out.add("text")
            if any("ZQM" in t for t in got.outside):
                out.add("bdi")
            if any(c in raw_text_leftovers(page) for c in "<>\"'`="):
                out.add("raw")
    return out


class Hostile(unittest.TestCase):
    def test_the_whole_corpus_resists_every_payload(self):
        self.assertEqual(hostile_failures(dp), set())

    def test_one_card_with_a_hostile_title_gives_the_same_structure_as_a_harmless_one(self):
        base = dict(CORPUS)["open"]
        for payload in HOSTILE + [HOSTILE_ALL]:
            hostile = copy.deepcopy(base)
            for group in (hostile["doing"], hostile["upcoming"]["todo"]):
                for c in group:
                    c["title"] = payload
            harmless = copy.deepcopy(base)
            for group in (harmless["doing"], harmless["upcoming"]["todo"]):
                for c in group:
                    c["title"] = "h" * len(payload)
            got = parse(dp.render(hostile))
            self.assertEqual(got.events, parse(dp.render(harmless)).events, repr(payload))
            self.assertIn(vis(payload), got.bdi)
            self.assertNotIn(vis(payload), got.outside)

    def test_the_decoded_text_is_the_title_with_hidden_characters_made_visible(self):
        data = copy.deepcopy(dict(CORPUS)["open"])
        data["doing"][0]["title"] = HOSTILE_ALL
        got = parse(dp.render(data))
        self.assertIn(vis(HOSTILE_ALL), got.bdi)
        self.assertIn("<U+202E>", vis(HOSTILE_ALL))

    def test_a_seeded_page_is_a_real_page_and_not_the_failure_page(self):
        fail = parse(dp.render({}))
        for name, data in CORPUS:
            seeded, _ = seed(data, HOSTILE)
            self.assertNotEqual(parse(dp.render(seeded)).events, fail.events, name)

    def test_only_the_marker_comment_exists_and_no_data_reaches_it(self):
        for name, data in CORPUS:
            seeded, _ = seed(data, HOSTILE)
            got = parse(dp.render(seeded))
            self.assertEqual(got.comments, [dp.PAGE_MARKER[4:-3]], name)
            self.assertEqual(got.decls, ["DOCTYPE html"], name)

    def test_the_title_and_attribute_values_are_constants(self):
        for name, data in CORPUS:
            seeded, _ = seed(data, HOSTILE)
            raw = dp.render(seeded).decode("ascii")
            self.assertEqual(raw.count("<title>"), 1)
            self.assertIn("<title>" + dp.TEXTS["title"] + "</title>", raw)
            self.assertNotIn("ZQM", raw.split("<body>")[0])


def load_mutant(text, tag):
    name = "sl_dashpage_mut_" + tag
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader=None))
    exec(compile(text, name + ".py", "exec"), module.__dict__)
    return module


def read_module():
    with open(MODULE_PATH, encoding="utf-8") as handle:
        return handle.read()


CARD_TITLE = '_bdi(card["title"])'
HOSTILE_MUTANTS = [
    ("escape sin &", [('    "&": "&#x26;",\n', "")], "text"),
    ("escape sin <", [('    "<": "&#x3C;",\n', "")], "events"),
    ("escape sin comillas", [('    \'"\': "&#x22;",\n', ""), ('    "\'": "&#x27;",\n', "")], "raw"),
    ("escape sin igual", [('    "=": "&#x3D;",\n', "")], "raw"),
    ("escape sin la rama de ocultos",
     [('if c == "\\n" or c == "\\t" or c == "\\r" or i in lookalikes or sl_product.has_hidden_chars(c):', "if False:")], "text"),
    ("recorte sin escape", [("escape(text[:CAP_TEXT])", "text[:CAP_TEXT]")], "events"),
    ("titulo sin escape", [(CARD_TITLE, '("<bdi>" + card["title"] + "</bdi>")')], "events"),
    ("problema sin escape", [("_li(_bdi(p))", '_li("<bdi>" + p + "</bdi>")')], "events"),
    ("titulo fuera de bdi", [(CARD_TITLE, '_t(card["title"])')], "bdi"),
    ("dato en un atributo", [('"<tr><td>" + _bdi(card["key"])', "'<tr title=\"' + _t(card[\"title\"]) + '\"><td>' + _bdi(card[\"key\"])")],
     "events"),
]


class HostileMutants(unittest.TestCase):
    def test_every_mutant_fails_hostile_by_its_own_assertion(self):
        base = read_module()
        self.assertEqual(dashpage_problems(base), [])
        for label, replacements, tag in HOSTILE_MUTANTS:
            text = base
            for old, new in replacements:
                self.assertEqual(text.count(old), 1, label + ": " + old)
                text = text.replace(old, new)
            self.assertNotEqual(text, base, label)
            found = hostile_failures(load_mutant(text, "h"))
            self.assertIn(tag, found, "%s: %s" % (label, sorted(found)))

    def test_the_unmutated_module_loaded_the_same_way_passes(self):
        self.assertEqual(hostile_failures(load_mutant(read_module(), "clean")), set())


ALLOWED_ATTR_VALUES = {
    ("html", "lang"): ("es",),
    ("meta", "charset"): ("utf-8",),
    ("meta", "http-equiv"): ("Content-Security-Policy",),
    ("meta", "name"): ("referrer",),
    ("meta", "content"): (dp.PAGE_CSP, "no-referrer"),
    ("section", "id"): dp.SECTION_IDS,
    ("th", "scope"): ("col",),
}
BANNED_TAGS = ("script", "style", "link", "base", "iframe", "object", "embed", "img", "svg", "math")
BANNED_ATTRS = ("href", "src", "srcset", "action", "formaction", "background", "poster", "data")
RAW_PATTERNS = (r"://", r"url\(", r"@import", r"javascript:", r"data:", r"[\"'=]\s*//")
# Entradas de FORBIDDEN de tests/test_ui_static.py que no aplican a una pagina HTML sin scripts, ni estilos ni enlaces:
# (vacia: ninguna entrada se exime; si una aparece, se enumera aqui con su motivo)
FORBIDDEN_NOT_APPLICABLE = {}
BOUND_BYTES = 3600 * 1000


def page_problems(page, seeded=False):
    got = parse(page)
    out = []
    for tag in got.tags:
        if tag not in dp.ALLOWED_TAGS:
            out.append("tag")
        if tag in BANNED_TAGS:
            out.append("banned_tag")
    for event in got.events:
        if event[0] != "start":
            continue
        for name, value in event[2]:
            if name == "style":
                out.append("style_attr")
            if name.startswith("on"):
                out.append("on_attr")
            if name in BANNED_ATTRS:
                out.append("url_attr")
            if value not in ALLOWED_ATTR_VALUES.get((event[1], name), ()):
                out.append("attr")
    head = [e for e in got.events if e[0] == "start"][:6]
    csp = ("start", "meta", (("http-equiv", "Content-Security-Policy"), ("content", dp.PAGE_CSP)))
    if csp not in got.events or got.events.index(csp) > 6 or [e[1] for e in head][:4] != ["html", "head", "meta", "meta"]:
        out.append("csp")
    if sum(1 for e in got.events if e[0] == "start" and e[1] == "meta" and ("http-equiv", "Content-Security-Policy") in e[2]) != 1:
        out.append("csp")
    for e in got.events:
        if e[0] == "start" and e[1] == "meta" and any(n == "http-equiv" and v != "Content-Security-Policy" for n, v in e[2]):
            out.append("refresh")
    if not seeded:
        raw = page.decode("ascii")
        if any(re.search(p, raw, flags=re.I) for p in RAW_PATTERNS):
            out.append("raw_text")
        hits = [h for h in forbidden_hits(raw) if h not in FORBIDDEN_NOT_APPLICABLE]
        if hits:
            out.append("forbidden")
    return sorted(set(out))


def all_pages():
    for name, data in CORPUS:
        yield name, dp.render(data), False
        seeded, _ = seed(data, HOSTILE)
        yield name + " (sembrada)", dp.render(seeded), True


def plant(page, text):
    return page.replace(b"</main>", text + b"\n</main>", 1)


class StaticPage(unittest.TestCase):
    def test_every_page_of_the_corpus_passes_every_rule(self):
        for name, page, seeded in all_pages():
            self.assertEqual(page_problems(page, seeded), [], name)

    def test_the_head_order_is_fixed(self):
        got = parse(dp.render(CORPUS[0][1]))
        starts = [e for e in got.events if e[0] == "start"]
        self.assertEqual([e[1] for e in starts][:6], ["html", "head", "meta", "meta", "meta", "title"])
        self.assertEqual(starts[2][2], (("charset", "utf-8"),))
        self.assertEqual(starts[3][2], (("http-equiv", "Content-Security-Policy"), ("content", dp.PAGE_CSP)))
        self.assertEqual(starts[0][2], (("lang", "es"),))

    def test_the_planted_elements_are_detected_each_by_its_rule(self):
        page = dp.render(CORPUS[0][1])
        self.assertEqual(page_problems(page), [])
        plants = [
            (b"<script>alert(1)</script>", "banned_tag"),
            (b"<script>alert(1)</script>", "tag"),
            (b'<p style="color:red">x</p>', "style_attr"),
            (b'<p onclick="f()">x</p>', "on_attr"),
            (b'<p href="https://x.example/a">x</p>', "url_attr"),
            (b'<p href="https://x.example/a">x</p>', "raw_text"),
            (b'<link rel="stylesheet" href="x.css">', "banned_tag"),
            (b'<p class="x">x</p>', "attr"),
            (b'<meta http-equiv="refresh" content="5">', "refresh"),
            (b"<p>javascript:x</p>", "raw_text"),
            (b"<p>data:text</p>", "raw_text"),
            (b"<p>url(x)</p>", "raw_text"),
        ]
        for text, rule in plants:
            self.assertIn(rule, page_problems(plant(page, text)), (text, rule))

    def test_a_second_or_missing_csp_is_detected(self):
        page = dp.render(CORPUS[0][1])
        csp = ('<meta http-equiv="Content-Security-Policy" content="%s">\n' % dp.PAGE_CSP).encode("ascii")
        self.assertIn(csp, page)
        self.assertIn("csp", page_problems(page.replace(csp, b"")))
        self.assertIn("csp", page_problems(page.replace(b"<title>", csp + b"<title>", 1)))

    def test_the_marker_is_on_line_two_and_the_page_ends_in_one_lf(self):
        for name, page, _ in all_pages():
            self.assertTrue(page.startswith(dp.PAGE_PREFIX), name)
            self.assertTrue(page.endswith(b"\n") and not page.endswith(b"\n\n"), name)
            self.assertEqual(page.split(b"\n")[0], b"<!DOCTYPE html>")
            self.assertEqual(page.split(b"\n")[1], dp.PAGE_MARKER.encode("ascii"))
            self.assertNotIn(b"\r", page)
            self.assertTrue(page_bytes_ok(page), name)

    def test_there_is_no_link_or_source_anywhere(self):
        for name, page, _ in all_pages():
            text = page.decode("ascii")
            for word in ("href", "src=", "<a ", "<link", "<script", "<style"):
                self.assertNotIn(word, text, name)

    def test_the_sections_come_in_the_fixed_order_with_their_ids(self):
        for name, page, _ in all_pages():
            ids = [dict(e[2]).get("id") for e in parse(page).events if e[0] == "start" and e[1] == "section"]
            self.assertEqual(ids, list(dp.SECTION_IDS), name)

    def test_no_entry_of_the_forbidden_table_is_exempt(self):
        self.assertEqual(FORBIDDEN_NOT_APPLICABLE, {})

    def test_the_page_stays_bounded(self):
        page = dict(CORPUS)["big"]
        out = dp.render(page)
        self.assertLess(len(out), 1024 * 1024)
        got = parse(out)
        # 150 tarjetas de backlog y 250 problemas: 50 de mas en cada una; 12 sprints y 12 releases: 2 antiguos en cada uno
        self.assertEqual(got.outside.count("y 50 mas"), 2)
        self.assertEqual(got.outside.count("y 2 mas antiguos"), 2)
        rows = sum(1 for e in got.events if e == ("start", "tr", ()))
        self.assertLess(rows, 100 + 10 + 10 + 20)
        self.assertEqual(sum(1 for t in got.bdi if t.startswith("problema ")), dp.CAP_PROBLEMS)
        self.assertIn("y 10 mas", got.text)

    def worst_case(self, char):
        """Todas las listas sobre su tope; titulos y problemas de 300 caracteres de `char`; claves, versiones y fechas validas."""
        data = copy.deepcopy(dict(CORPUS)["open"])
        title = char * 300
        card = copy.deepcopy(data["doing"][0])
        card["title"] = title

        def cards():
            return [copy.deepcopy(card) for _ in range(dp.CAP_CARDS + 50)]
        data["doing"] = cards()
        for name in ("todo", "doing", "done"):
            data["sprint"]["columns"][name] = cards()
        for name in ("backlog", "todo", "new"):
            data["upcoming"][name] = cards()
        data["upcoming"]["next"]["title"] = title
        data["done"]["cards"] = cards()
        sprint_row = copy.deepcopy(data["done"]["sprints"][0])
        data["done"]["sprints"] = [copy.deepcopy(sprint_row) for _ in range(dp.CAP_SPRINTS + 5)]
        data["done"]["releases"] = [{"version": "1.2.3", "date": "2026-12-18", "cards": ["c%03d" % i for i in range(dp.CAP_RELEASE_KEYS + 10)]}
                                    for _ in range(dp.CAP_RELEASES + 5)]
        data["problems"] = [title] * (dp.CAP_PROBLEMS + 50)
        data["planned"] = copy.deepcopy(dict(CORPUS)["planning"]["planned"])
        data["planned"]["cards"] = cards()
        return data

    def test_the_worst_case_page_has_a_real_bound(self):
        fail = dp.render({})
        for char in ("\U000E0100", "\U0001F600", "a"):
            out = dp.render(self.worst_case(char))
            self.assertNotEqual(out, fail, repr(char))
            self.assertTrue(out.startswith(dp.PAGE_PREFIX))
            self.assertTrue(page_bytes_ok(out))
            # medido: 3,45 MB con ocultos (U+E0100), 2,12 MB con emoji, 0,36 MB con ASCII; cota con poca holgura
            self.assertLess(len(out), BOUND_BYTES, (repr(char), len(out)))

    def test_huge_integers_do_not_break_the_page(self):
        data = copy.deepcopy(dict(CORPUS)["open"])
        data["doing"][0]["points"] = 10 ** 5000
        data["doing"][0]["estimate"] = -10 ** 5000
        data["sprint"]["tokens_spent"] = 10 ** (dp.CAP_NUMBER.bit_length() + 5000)
        out = dp.render(data)
        self.assertNotEqual(out, dp.render({}))
        self.assertGreaterEqual(parse(out).outside.count(dp.TEXTS["l_tokens"] + dp.TEXTS["too_big"]), 1)
        self.assertNotIn(b"0000000000", out)
        edge = copy.deepcopy(dict(CORPUS)["open"])
        edge["doing"][0]["points"] = dp.CAP_NUMBER
        self.assertIn(("<td>%d</td>" % dp.CAP_NUMBER), dp.render(edge).decode("ascii"))


CONTROL_TAGS = ("form", "input", "button", "select", "textarea", "option", "label", "a", "area", "details", "summary",
                "dialog", "menu", "fieldset", "output")
CONTROL_ATTRS = ("contenteditable", "tabindex", "draggable", "accesskey", "role", "method", "type")


def control_problems(page):
    got = parse(page)
    out = []
    if got.tags & set(CONTROL_TAGS):
        out.append("tag")
    for e in got.events:
        if e[0] == "start" and any(n in CONTROL_ATTRS for n, _ in e[2]):
            out.append("attr")
    return sorted(set(out))


class NoControls(unittest.TestCase):
    def test_no_page_has_a_control_or_an_interaction_attribute(self):
        for name, page, _ in all_pages():
            self.assertEqual(control_problems(page), [], name)

    def test_every_planted_control_is_detected(self):
        page = dp.render(CORPUS[0][1])
        for tag in CONTROL_TAGS:
            self.assertEqual(control_problems(plant(page, ("<%s>x</%s>" % (tag, tag)).encode("ascii"))), ["tag"], tag)
        for attr in CONTROL_ATTRS:
            self.assertEqual(control_problems(plant(page, ('<p %s="x">x</p>' % attr).encode("ascii"))), ["attr"], attr)

    def test_the_allowed_tags_hold_no_control(self):
        self.assertFalse(set(dp.ALLOWED_TAGS) & set(CONTROL_TAGS))


class Deterministic(unittest.TestCase):
    def test_two_calls_give_the_same_bytes(self):
        for name, data in CORPUS:
            self.assertEqual(dp.render(data), dp.render(data), name)

    @staticmethod
    def reorder(node):
        if type(node) is dict:
            return dict((k, Deterministic.reorder(v)) for k, v in reversed(list(node.items())))
        if type(node) is list:
            return [Deterministic.reorder(i) for i in node]
        return node

    def test_the_insertion_order_of_the_keys_does_not_matter(self):
        for name, data in CORPUS:
            self.assertEqual(dp.render(self.reorder(data)), dp.render(data), name)

    def test_the_argument_is_not_modified(self):
        for name, data in CORPUS:
            before = copy.deepcopy(data)
            dp.render(data)
            self.assertEqual(data, before, name)

    def test_the_same_digest_with_another_hash_seed(self):
        script = ("import hashlib, json, sys\nsys.path.insert(0, sys.argv[1])\nimport sl_dashpage\n"
                  "print(json.dumps([hashlib.sha256(sl_dashpage.render(d)).hexdigest() for _, d in json.loads(sys.stdin.read())]))\n")
        payload = json.dumps(CORPUS)
        mine = [hashlib.sha256(dp.render(d)).hexdigest() for _, d in CORPUS]
        for seed_value in ("1", "4242"):
            env = dict(os.environ, PYTHONHASHSEED=seed_value)
            proc = subprocess.run([sys.executable, "-B", "-c", script, os.path.join(ROOT, "tools")], input=payload,
                                  capture_output=True, text=True, env=env, timeout=120)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(json.loads(proc.stdout), mine, seed_value)

    def test_no_clock_or_chance_is_used_the_time_shown_is_the_data(self):
        data = copy.deepcopy(dict(CORPUS)["open"])
        data["generated"] = "2031-05-06T07:08:09Z"
        self.assertIn("Generado: 2031-05-06 07:08:09 UTC", parse(dp.render(data)).text)


class Fallback(unittest.TestCase):
    def test_a_wrong_shape_gives_the_fixed_failure_page_without_echo(self):
        fail = dp.render({})
        self.assertTrue(fail.startswith(dp.PAGE_PREFIX))
        self.assertIn(dp.escape(sd.MESSAGES["internal"]), fail.decode("ascii"))
        base = dict(CORPUS)["open"]
        wrong = []
        for key in sd.TOP_KEYS:
            broken = copy.deepcopy(base)
            broken[key] = {"x": "ECHOZQ"} if key != "valid" else "ECHOZQ"
            wrong.append(broken)
        extra = copy.deepcopy(base)
        extra["ECHOZQ"] = 1
        wrong.append(extra)
        missing = copy.deepcopy(base)
        del missing["counts"]
        wrong += [missing, None, 5, [], "ECHOZQ", {"valid": True}]
        for item in wrong:
            page = dp.render(item)
            self.assertEqual(page, fail)
            self.assertNotIn(b"ECHOZQ", page)

    def test_a_subclass_float_bool_or_unknown_enumeration_is_unexpected(self):
        base = dict(CORPUS)["open"]
        fail = dp.render({})

        class D(dict):
            pass

        class I(int):
            pass
        cases = [D(base)]
        for path, value in ((("sprint", "tokens_spent"), 1.5), (("sprint", "tokens_spent"), True), (("sprint", "tokens_spent"), I(3)),
                            (("state_status",), "weird"), (("prd",), "weird"), (("prd_approval",), "weird"),
                            (("board",), "weird"), (("counts", "cards_status"), "weird"), (("generated",), "2026-12-24"),
                            (("generated",), "2026-12-24T12:00:00+00:00"), (("generated",), "2026-12-24T12:00:0\u0661Z"),
                            (("upcoming", "next", "label"), "weird"), (("doing", 0, "state"), "weird"),
                            (("doing", 0, "points"), 1.5), (("doing", 0, "blocked"), 1), (("problems",), ("a",)),
                            (("valid",), False)):
            broken = copy.deepcopy(base)
            node = broken
            for step in path[:-1]:
                node = node[step]
            node[path[-1]] = value
            cases.append(broken)
        for case in cases:
            self.assertEqual(dp.render(case), fail, case if isinstance(case, D) else None)

    def test_an_invalid_state_with_data_in_the_empty_fields_is_unexpected(self):
        fail = dp.render({})
        good = dict(CORPUS)["invalid"]
        self.assertNotEqual(dp.render(good), fail)
        open_data = dict(CORPUS)["open"]
        for field, value in (("sprint", open_data["sprint"]), ("planned", dict(CORPUS)["planning"]["planned"]),
                             ("doing", open_data["doing"]), ("problems", ["p"])):
            broken = copy.deepcopy(good)
            broken[field] = copy.deepcopy(value)
            self.assertEqual(dp.render(broken), fail, field)
        for path, value in ((("done", "cards"), open_data["doing"]), (("done", "sprints"), open_data["done"]["sprints"]),
                            (("done", "releases"), open_data["done"]["releases"]),
                            (("upcoming", "next"), open_data["upcoming"]["next"]),
                            (("upcoming", "todo"), open_data["upcoming"]["todo"]),
                            (("upcoming", "backlog"), open_data["upcoming"]["todo"]),
                            (("upcoming", "new"), open_data["upcoming"]["todo"])):
            broken = copy.deepcopy(good)
            broken[path[0]][path[1]] = copy.deepcopy(value)
            self.assertEqual(dp.render(broken), fail, path)

    def test_the_failure_page_is_a_complete_page(self):
        fail = dp.render({})
        self.assertEqual(page_problems(fail), [])
        got = parse(fail)
        ids = [dict(e[2]).get("id") for e in got.events if e[0] == "start" and e[1] == "section"]
        self.assertEqual(ids, list(dp.SECTION_IDS))
        self.assertIn(dp.TEXTS["not_available"], got.outside)

    def test_render_never_raises(self):
        class Boom:
            def __getitem__(self, key):
                raise RuntimeError("x")
        for item in (None, 1, Boom(), object(), {"valid": Boom()}, float("nan"), b"x"):
            self.assertTrue(dp.render(item).startswith(dp.PAGE_PREFIX))


class Meaning(unittest.TestCase):
    def page(self, name):
        return parse(dp.render(dict(CORPUS)[name]))

    def test_a_blocked_next_is_never_called_the_next_one(self):
        for name in ("open_doing_blocked", "open_no_branch"):
            got = self.page(name)
            self.assertNotIn(dp.ENUM_TEXTS["label"]["Tarjeta"], got.text, name)
            self.assertIn(dp.TEXTS["next_blocked"], " ".join(got.outside), name)
            raw = dp.render(dict(CORPUS)[name]).decode("ascii")
            section = raw.split('<section id="por-hacer">')[1].split("</section>")[0]
            self.assertNotIn("siguiente", section.lower(), name)
            self.assertIn("<h3>" + dp.TEXTS["h_next_blocked"] + "</h3>", section, name)
        self.assertIn(dp.TEXTS["next_branch"], self.page("open_no_branch").outside)
        self.assertNotIn(dp.TEXTS["next_branch"], self.page("open_doing_blocked").outside)

    def test_a_free_next_card_uses_its_label(self):
        self.assertIn(dp.ENUM_TEXTS["label"]["Tarjeta"], " ".join(self.page("open").outside))
        self.assertIn(dp.ENUM_TEXTS["label"]["En curso"], " ".join(self.page("open_doing").outside))
        self.assertNotIn(dp.TEXTS["next_blocked"], " ".join(self.page("open").outside))

    def test_no_next_card_depends_on_the_branch_and_the_folder(self):
        self.assertIn(dp.TEXTS["next_none_ready"], self.page("open_next_none").outside)
        self.assertIn(dp.TEXTS["next_unknown"], self.page("no_sprint").outside)
        data = copy.deepcopy(dict(CORPUS)["open_next_none"])
        data["counts"]["cards_status"] = "unreadable"
        self.assertIn(dp.TEXTS["next_unknown"], parse(dp.render(data)).outside)

    def test_no_next_card_is_only_none_ready_with_the_branch_set(self):
        data = copy.deepcopy(dict(CORPUS)["open_next_none"])
        self.assertTrue(data["sprint"]["integration_branch_set"])
        self.assertIn(dp.TEXTS["next_none_ready"], parse(dp.render(data)).outside)
        data["sprint"]["integration_branch_set"] = False
        got = parse(dp.render(data))
        self.assertIn(dp.TEXTS["next_unknown"], got.outside)
        self.assertNotIn(dp.TEXTS["next_none_ready"], got.outside)
        base = read_module()
        old = 'sprint["integration_branch_set"] is True and '
        self.assertEqual(base.count(old), 1)
        mutant = load_mutant(base.replace(old, ""), "branch")
        self.assertIn(dp.TEXTS["next_none_ready"], parse(mutant.render(data)).outside)

    def test_a_valid_state_with_an_unreadable_prd_carries_the_prd_warning(self):
        state = small_state([closed_sprint(), open_sprint()])
        data = build("ok", state, "absent", None, SMALL_ORDER, [], [], [], figures(), prd_approval=None)
        self.assertTrue(data["valid"])
        self.assertIn(dp.TEXTS["w_prd"], parse(dp.render(data)).outside)
        self.assertNotIn(dp.TEXTS["w_prd"], self.page("open").outside)

    def test_the_blocked_next_title_is_neutral_about_what_sprint_next_does(self):
        self.assertNotIn("elige", dp.TEXTS["h_next_blocked"])
        self.assertNotIn("detenida", dp.TEXTS["next_blocked"])

    def test_the_closed_sprint_row_matches_every_figure_of_the_data(self):
        data = dict(CORPUS)["open"]
        item = data["done"]["sprints"][0]
        self.assertNotEqual(item["points_committed"], item["points_done"])
        row = section_html(dp.render(data), "hecho").split("<tr><td>s%d</td>" % item["n"])[1].split("</tr>")[0]
        cells = re.findall(r"<td>(.*?)</td>", row)
        self.assertEqual(cells, ["<bdi>" + item["started"] + "</bdi>", "<bdi>" + item["closed"] + "</bdi>",
                                 "%d" % item["points_committed"], "%d" % item["points_done"], "%d" % item["budget_tokens"],
                                 "%d" % item["measured_tokens"], dp.TEXTS["record_yes"]])
        self.assertEqual((item["points_committed"], item["points_done"]), (5, 3))

    def test_unmeasured_is_never_zero_and_the_note_is_always_there(self):
        got = self.page("open_unmeasured")
        self.assertIn(dp.TEXTS["l_tokens"] + dp.TEXTS["no_measure"], " ".join(got.outside))
        self.assertNotIn(dp.TEXTS["l_tokens"] + "0", " ".join(got.outside))
        self.assertIn(sd.MSG_TOKENS_STALE, self.page("open").bdi)
        self.assertIn(sd.MSG_TOKENS_STALE, got.bdi)

    def test_a_valid_state_is_not_presented_as_all_correct(self):
        text = " ".join(self.page("open_draft").outside)
        self.assertIn(dp.ENUM_TEXTS["state_status"]["ok"], text)
        self.assertIn(dp.TEXTS["w_approval"], text)
        self.assertIn(dp.TEXTS["w_cards"], text)
        self.assertIn(dp.TEXTS["w_problems"], " ".join(self.page("open").outside))
        self.assertIn(dp.TEXTS["w_approval_none"], " ".join(self.page("empty").outside))
        self.assertIn(dp.TEXTS["w_branch"], " ".join(self.page("open_no_branch").outside))

    def test_an_invalid_state_keeps_the_four_titles_with_the_fixed_text(self):
        for name in ("absent", "invalid", "internal"):
            got = self.page(name)
            self.assertEqual(got.outside.count(dp.TEXTS["not_available"]), 5, name)
            self.assertIn(dp.ENUM_TEXTS["state_status"][name], " ".join(got.outside))
            self.assertNotIn("<table>", dp.render(dict(CORPUS)[name]).decode("ascii"))
        self.assertIn(sd.MESSAGES["invalid"], self.page("invalid").bdi)
        internal = " ".join(self.page("internal").outside)
        for word in ("Tablero de Trello", "PRD:", "Tarjetas admitidas"):
            self.assertNotIn(word, internal)
        # los recuentos de relleno de sl_dash no son medidas: solo se muestra el de archivos de tarjeta (y con un
        # fallo interno, ninguno)
        for name in ("absent", "invalid", "internal"):
            text = " ".join(self.page(name).outside)
            for key, label in dp.COUNT_LABELS:
                if key == "card_files" and name != "internal":
                    self.assertIn(label + ": ", text, name)
                else:
                    self.assertNotIn(label + ": ", text, (name, label))
        self.assertIn("Archivos de tarjeta: 3", " ".join(self.page("invalid").outside))

    def test_none_values_have_their_fixed_text(self):
        data = copy.deepcopy(dict(CORPUS)["open"])
        sprint = data["sprint"]
        sprint["days_used"] = None
        sprint["cap_days"] = None
        sprint["cap_expired"] = None
        sprint["budget_tokens"] = None
        data["doing"][0]["points"] = None
        data["done"]["sprints"][0]["measured_tokens"] = None
        data["done"]["sprints"][0]["started"] = None
        data["done"]["sprints"][0]["closed"] = None
        data["upcoming"]["next"]["title"] = None
        text = " ".join(parse(dp.render(data)).outside)
        for key in ("no_calc", "no_cap", "no_budget", "no_points", "no_measure", "none_data", "no_file"):
            self.assertIn(dp.TEXTS[key], text, key)

    def test_the_record_is_only_an_existing_entry(self):
        text = " ".join(parse(dp.render(dict(CORPUS)["open"])).outside)
        self.assertIn(dp.TEXTS["record_yes"], text)
        self.assertNotIn("valido", dp.TEXTS["record_yes"])

    def test_new_cards_are_marked_and_the_planned_sprint_has_its_text(self):
        self.assertIn(dp.ENUM_TEXTS["state"]["nueva"], " ".join(self.page("open").outside))
        self.assertIn(dp.TEXTS["no_sprint_planned"], self.page("open").outside)
        planned = self.page("planning")
        self.assertNotIn(dp.TEXTS["no_sprint_planned"], planned.outside)
        self.assertIn(dp.TEXTS["l_planned_n"] + "2", planned.outside)
        self.assertIn(sd.MSG_NO_SPRINT, self.page("no_sprint").bdi)


def section_html(page, name):
    """HTML crudo de la seccion `name` (entre su apertura y su cierre)."""
    return page.decode("ascii").split('<section id="' + name + '">')[1].split("</section>")[0]


def section_text(page, name):
    """Nodos de texto de la seccion `name`, ya decodificados, unidos por un espacio."""
    parser = Parsed()
    parser.feed(re.sub(r"<h2>.*?</h2>", "", section_html(page, name), count=1))
    parser.close()
    parser.flush()
    return " ".join(parser.bdi + parser.outside)


class Groups(unittest.TestCase):
    def test_the_six_sections_exist_once_each_and_in_order_on_every_page(self):
        for name, data in CORPUS:
            page = dp.render(data)
            got = parse(page)
            ids = [dict(e[2]).get("id") for e in got.events if e[0] == "start" and e[1] == "section"]
            self.assertEqual(ids, list(dp.SECTION_IDS), name)
            raw = page.decode("ascii")
            for sid in dp.SECTION_IDS:
                self.assertEqual(raw.count('<section id="' + sid + '">'), 1, (name, sid))
            self.assertEqual(sum(1 for e in got.events if e[:2] == ("start", "h2")), 6, name)
            self.assertEqual(raw.count("</section>"), 6, name)

    def test_the_four_groups_have_their_titles(self):
        got = parse(dp.render(dict(CORPUS)["open"]))
        for key in ("h_doing", "h_done", "h_todo", "h_planned", "h_sprint", "h_avisos"):
            self.assertIn(dp.TEXTS[key], got.outside, key)

    def test_the_open_sprint_shows_every_figure_of_the_data_and_the_three_columns(self):
        data = dict(CORPUS)["open"]
        page = dp.render(data)
        text = section_text(page, "sprint")
        sprint = data["sprint"]
        for label, value in (("l_sprint_n", sprint["n"]), ("l_tokens", sprint["tokens_spent"]),
                             ("l_budget", sprint["budget_tokens"]), ("l_committed", sprint["points_committed"]),
                             ("l_done_points", sprint["points_done"]), ("l_days", sprint["days_used"]),
                             ("l_cap", sprint["cap_days"]), ("l_cards_total", sprint["cards_total"])):
            self.assertIn(dp.TEXTS[label] + "%d" % value, text, label)
        self.assertIn(dp.TEXTS["l_cap_expired"] + dp.TEXTS["no"], text)
        self.assertIn(dp.TEXTS["l_branch"] + dp.TEXTS["branch_set"], text)
        self.assertIn(sd.MSG_TOKENS_STALE, text)
        for column in ("todo", "doing", "done"):
            self.assertIn(dp.TEXTS["h_col_" + column], text)
            for card in sprint["columns"][column]:
                self.assertIn(card["key"], text)
                self.assertIn(card["title"], text)

    def test_every_open_sprint_page_carries_the_stale_note(self):
        for name, data in CORPUS:
            if data["sprint"] is not None:
                self.assertIn(sd.MSG_TOKENS_STALE, section_text(dp.render(data), "sprint"), name)

    def test_without_an_open_sprint_the_message_shows_and_the_other_groups_keep_their_cards(self):
        data = dict(CORPUS)["no_sprint"]
        self.assertIsNone(data["sprint"])
        self.assertTrue(data["doing"] and data["done"]["cards"])
        page = dp.render(data)
        self.assertEqual(section_text(page, "sprint"), sd.MSG_NO_SPRINT)
        self.assertIn(data["doing"][0]["title"], section_text(page, "en-curso"))
        self.assertIn(data["done"]["cards"][0]["title"], section_text(page, "hecho"))

    def test_each_group_lists_the_cards_of_the_data(self):
        data = dict(CORPUS)["open"]
        page = dp.render(data)
        for sid, cards in (("en-curso", data["doing"]), ("hecho", data["done"]["cards"]),
                           ("por-hacer", data["upcoming"]["todo"] + data["upcoming"]["backlog"] + data["upcoming"]["new"])):
            text = section_text(page, sid)
            self.assertTrue(cards, sid)
            for card in cards:
                self.assertIn(card["title"], text, sid)
        planned = dict(CORPUS)["planning"]
        text = section_text(dp.render(planned), "planificado")
        for card in planned["planned"]["cards"]:
            self.assertIn(card["title"], text)

    def test_the_board_line_says_configured_or_not(self):
        for name, board in (("open", "configured"), ("absent", "not_configured")):
            self.assertEqual(dict(CORPUS)[name]["board"], board)
        open_text = section_text(dp.render(dict(CORPUS)["open"]), "avisos")
        self.assertIn(dp.TEXTS["l_board"] + dp.ENUM_TEXTS["board"]["configured"], open_text)
        data = copy.deepcopy(dict(CORPUS)["open"])
        data["board"] = "not_configured"
        self.assertIn(dp.TEXTS["l_board"] + dp.ENUM_TEXTS["board"]["not_configured"],
                      section_text(dp.render(data), "avisos"))


class Invalid(unittest.TestCase):
    def test_the_fixed_message_shows_exact_and_the_state_is_labelled(self):
        for name in ("absent", "invalid", "internal"):
            data = dict(CORPUS)[name]
            page = dp.render(data)
            self.assertIn(sd.MESSAGES[name], parse(page).bdi, name)
            self.assertIn(dp.TEXTS["l_state"] + dp.ENUM_TEXTS["state_status"][name], section_text(page, "avisos"), name)
            self.assertNotIn(dp.ENUM_TEXTS["state_status"]["ok"], section_text(page, "avisos"), name)

    def test_the_five_data_sections_carry_only_the_fixed_text(self):
        for name in ("absent", "invalid", "internal"):
            page = dp.render(dict(CORPUS)[name])
            for sid in dp.SECTION_IDS[1:]:
                self.assertEqual(section_text(page, sid), dp.TEXTS["not_available"], (name, sid))
                raw = section_html(page, sid)
                for tag in ("<table", "<ul", "<li", "<tr"):
                    self.assertNotIn(tag, raw, (name, sid))

    def test_internal_shows_neither_counts_nor_prd_nor_board(self):
        text = section_text(dp.render(dict(CORPUS)["internal"]), "avisos")
        for label in [dp.TEXTS[k] for k in ("l_board", "l_prd", "l_approval", "l_cards")] + [l + ":" for _, l in dp.COUNT_LABELS]:
            self.assertNotIn(label, text)

    def test_a_valid_state_that_turns_invalid_keeps_no_figure_on_the_page(self):
        valid = dict(CORPUS)["open"]
        self.assertIn(valid["doing"][0]["title"], dp.render(valid).decode("ascii"))
        broken = copy.deepcopy(valid)
        broken["valid"] = False
        broken["state_status"] = "invalid"
        page = dp.render(broken).decode("ascii")
        for card in valid["doing"] + valid["done"]["cards"]:
            self.assertNotIn(card["title"], page)
        self.assertNotIn("Tokens gastados", page)


class Caps(unittest.TestCase):
    def setUp(self):
        self.data = dict(CORPUS)["big"]
        self.page = dp.render(self.data)
        self.raw = self.page.decode("ascii")

    def test_problems_are_cut_at_the_cap_with_the_remainder(self):
        avisos = section_html(self.page, "avisos")
        self.assertEqual(avisos.count("<li><bdi>problema "), dp.CAP_PROBLEMS)
        self.assertIn(dp.TEXTS["more"] % (len(self.data["problems"]) - dp.CAP_PROBLEMS), avisos)
        self.assertIn("problema %d" % (dp.CAP_PROBLEMS - 1), avisos)
        self.assertNotIn("problema %d<" % dp.CAP_PROBLEMS, avisos)

    def test_a_card_list_is_cut_at_the_cap_with_the_remainder(self):
        todo = section_html(self.page, "por-hacer")
        total = len(self.data["upcoming"]["backlog"])
        self.assertGreater(total, dp.CAP_CARDS)
        self.assertEqual(todo.count("<tr><td><bdi>c"), dp.CAP_CARDS)
        self.assertIn(dp.TEXTS["more"] % (total - dp.CAP_CARDS), todo)
        self.assertIn("<td><bdi>" + self.data["upcoming"]["backlog"][dp.CAP_CARDS - 1]["key"] + "<", todo)
        self.assertNotIn("<td><bdi>" + self.data["upcoming"]["backlog"][dp.CAP_CARDS]["key"] + "<", todo)

    def test_the_last_sprints_and_releases_show_with_the_older_remainder(self):
        done = section_html(self.page, "hecho")
        sprints = self.data["done"]["sprints"]
        self.assertEqual(done.count("<tr><td>s"), dp.CAP_SPRINTS)
        for item in sprints[-dp.CAP_SPRINTS:]:
            self.assertIn("<tr><td>s%d</td>" % item["n"], done)
        for item in sprints[:-dp.CAP_SPRINTS]:
            self.assertNotIn("<tr><td>s%d</td>" % item["n"], done)
        releases = self.data["done"]["releases"]
        self.assertEqual(done.count("<tr><td><bdi>1."), dp.CAP_RELEASES)
        for item in releases[-dp.CAP_RELEASES:]:
            self.assertIn("<bdi>" + item["version"] + "</bdi>", done)
        for item in releases[:-dp.CAP_RELEASES]:
            self.assertNotIn("<bdi>" + item["version"] + "</bdi>", done)
        self.assertEqual(done.count(dp.TEXTS["more_old"] % 2), 2)

    def test_the_keys_of_a_release_are_cut(self):
        done = section_html(self.page, "hecho")
        keys = self.data["done"]["releases"][-1]["cards"]
        self.assertGreater(len(keys), dp.CAP_RELEASE_KEYS)
        self.assertIn(dp.TEXTS["more"] % (len(keys) - dp.CAP_RELEASE_KEYS), done)
        row = done.split("<bdi>" + self.data["done"]["releases"][-1]["version"] + "</bdi>")[1].split("</tr>")[0]
        self.assertEqual(row.count("<bdi>c"), dp.CAP_RELEASE_KEYS)

    def test_a_long_title_is_cut_before_escaping_and_never_in_the_middle_of_a_reference(self):
        for tail in ("<", "&", "\U0001F600", "\u202e", "x"):
            data = copy.deepcopy(dict(CORPUS)["open"])
            title = "a" * (dp.CAP_TEXT - 1) + tail + "ZZZ"
            data["doing"][0]["title"] = title
            got = parse(dp.render(data))
            self.assertIn(vis(title), got.bdi, repr(tail))
            self.assertNotIn(dp.TEXTS["cut"], vis(title))
            self.assertIn(dp.TEXTS["cut"], got.outside, repr(tail))
            self.assertIn("</bdi> <strong>" + dp.TEXTS["cut"] + "</strong>", dp.render(data).decode("ascii"))
            self.assertNotIn("ZZZ", " ".join(got.bdi + got.outside))

    def test_a_title_at_the_cap_is_not_cut(self):
        data = copy.deepcopy(dict(CORPUS)["open"])
        data["doing"][0]["title"] = "b" * dp.CAP_TEXT
        got = parse(dp.render(data))
        self.assertIn("b" * dp.CAP_TEXT, got.bdi)
        self.assertNotIn(dp.TEXTS["cut"], got.outside)

    def test_the_biggest_page_stays_bounded(self):
        self.assertLess(len(self.page), 1000000)
        self.assertTrue(page_bytes_ok(self.page))


class BadShape(unittest.TestCase):
    MARK = "ECHOZQ"

    def setUp(self):
        self.fail_page = dp.render({})
        self.base = dict(CORPUS)["open"]

    def check(self, item):
        page = dp.render(item)
        self.assertEqual(page, self.fail_page)
        self.assertNotIn(self.MARK.encode("ascii"), page)

    def test_wrong_containers_and_keys(self):
        for item in (None, [], (), "ECHOZQ", 5, 1.5, True, {}, {"ECHOZQ": 1}):
            self.check(item)
        extra = copy.deepcopy(self.base)
        extra[self.MARK] = 1
        self.check(extra)
        for key in sd.TOP_KEYS:
            missing = copy.deepcopy(self.base)
            del missing[key]
            self.check(missing)

    def test_an_unknown_enumeration_with_a_hostile_payload_is_not_echoed(self):
        payload = "<script>ECHOZQ</script>"
        for path in (("state_status",), ("prd",), ("prd_approval",), ("board",), ("counts", "cards_status"),
                     ("upcoming", "next", "label"), ("doing", 0, "state"), ("sprint", "columns", "todo", 0, "state")):
            broken = copy.deepcopy(self.base)
            node = broken
            for step in path[:-1]:
                node = node[step]
            node[path[-1]] = payload
            self.check(broken)

    def test_bool_float_and_text_in_a_numeric_field(self):
        for path in (("sprint", "tokens_spent"), ("sprint", "budget_tokens"), ("sprint", "n"), ("counts", "done"),
                     ("doing", 0, "estimate"), ("done", "sprints", 0, "n")):
            for value in (True, 1.5, "ECHOZQ", [1], None if path[-1] in ("tokens_spent", "n", "estimate", "done") else 0.5):
                broken = copy.deepcopy(self.base)
                node = broken
                for step in path[:-1]:
                    node = node[step]
                node[path[-1]] = value
                self.check(broken)

    def test_a_badly_formed_generated_instant(self):
        for value in ("", "ECHOZQ", "2026-12-24", "2026-12-24T12:00:00", "2026-12-24 12:00:00Z", "2026-12-24T12:00:00+00:00",
                      "2026-12-24T12:00:0\u0661Z", None, 5, "2026-12-24T12:00:00Z\n"):
            broken = copy.deepcopy(self.base)
            broken["generated"] = value
            self.check(broken)

    def test_deep_nesting_does_not_raise(self):
        deep = []
        for _ in range(5000):
            deep = [deep]
        for path in (("doing", 0, "title"), ("message",), ("problems",), ("sprint", "tokens_note")):
            broken = copy.deepcopy(self.base)
            node = broken
            for step in path[:-1]:
                node = node[step]
            node[path[-1]] = deep
            self.check(broken)
        nested = {"valid": True}
        for _ in range(5000):
            nested = {"valid": nested}
        self.check(nested)

    def test_the_valid_corpus_never_gives_the_failure_page(self):
        for name, data in CORPUS:
            self.assertNotEqual(dp.render(data), self.fail_page, name)

    def test_the_failure_page_is_the_same_whatever_the_input(self):
        self.assertEqual(len(set(dp.render(i) for i in (None, [], {}, "x", {"valid": 1}))), 1)


class Catalog(unittest.TestCase):
    def all_texts(self):
        out = list(dp.TEXTS.values())
        for table in dp.ENUM_TEXTS.values():
            out += list(table.values())
        out += [t for cols in dp.HEADERS.values() for t in cols] + [label for _, label in dp.COUNT_LABELS]
        out += [dp.PAGE_MARKER]
        return out

    def test_every_fixed_text_is_ascii_markup_free_and_promise_free(self):
        for text in self.all_texts():
            self.assertTrue(printable_ascii(text), text)
            if text is not dp.PAGE_MARKER:
                for bad in FORBIDDEN_TEXT_CHARS:
                    self.assertNotIn(bad, text)
            self.assertEqual(promise_hits(text), [], text)

    def test_no_fixed_text_orders_a_command(self):
        for text in self.all_texts():
            for word in ("git", "commit", "push", "merge", "switch", "launcher", "sl_cli", "/sl-", "--confirm", "ejecuta"):
                self.assertNotIn(word, text.lower(), text)

    def test_the_enumeration_tables_match_the_data_layer(self):
        for name, values in (("state_status", sd.STATE_STATUSES), ("prd", sd.PRD_STATUSES),
                             ("approval", sd.APPROVAL_STATUSES), ("cards_status", sd.CARDS_STATUSES),
                             ("board", sd.BOARD_STATUSES), ("label", sd.NEXT_LABELS), ("state", sd.COLUMNS)):
            self.assertEqual(tuple(dp.ENUM_TEXTS[name]), tuple(values), name)

    def test_every_text_key_is_used_by_the_module(self):
        text = read_module()
        for key in dp.TEXTS:
            if key.startswith("h_col_"):
                continue
            self.assertIn('"' + key + '"', text.split("\nHEADERS = ")[1], key)
        self.assertIn('"h_col_" + name', text)


class EndToEnd(td.Base):
    def page(self, dash=None):
        return dp.render(self.dash() if dash is None else dash)

    def test_a_real_card_title_with_markup_comes_out_escaped(self):
        self.build_open()
        title = "Third <b>card</b> & \"x\""
        self.edit_card("c03", "c", "Third card", title)
        dash = self.dash()
        self.assertIn(title, [c["title"] for c in dash["done"]["cards"] + dash["doing"] + dash["upcoming"]["todo"]
                              + dash["sprint"]["columns"]["done"]])
        page = self.page(dash)
        got = parse(page)
        self.assertIn(title, got.bdi)
        self.assertNotIn("b", got.tags - set(dp.ALLOWED_TAGS))
        self.assertEqual(page_problems(page), [])
        self.assertNotIn(b"<b>", page)

    def test_the_figures_of_the_page_are_the_figures_of_the_data(self):
        self.build_open()
        dash = self.dash()
        self.assertTrue(dash["valid"])
        page = self.page(dash)
        text = section_text(page, "sprint")
        sprint = dash["sprint"]
        for label, value in (("l_sprint_n", sprint["n"]), ("l_tokens", sprint["tokens_spent"]),
                             ("l_budget", sprint["budget_tokens"]), ("l_committed", sprint["points_committed"]),
                             ("l_done_points", sprint["points_done"]), ("l_days", sprint["days_used"]),
                             ("l_cards_total", sprint["cards_total"])):
            self.assertIn(dp.TEXTS[label] + "%d" % value, text, label)
        self.assertGreater(sprint["tokens_spent"], 0)
        self.assertEqual(sprint["tokens_spent"], 150)
        avisos = section_text(page, "avisos")
        for key, label in dp.COUNT_LABELS:
            self.assertIn(label + ": %d" % dash["counts"][key], avisos, key)
        for p in dash["problems"]:
            self.assertIn(p, avisos)
        for group, sid in ((dash["doing"], "en-curso"), (dash["done"]["cards"], "hecho")):
            for card in group:
                self.assertIn(card["key"], section_text(page, sid))
        self.assertIn("Generado: 2099-01-04 12:30:00 UTC", " ".join(parse(page).outside))
        for item in dash["done"]["sprints"]:
            self.assertIn("<tr><td>s%d</td>" % item["n"], section_html(page, "hecho"))
        for item in dash["done"]["releases"]:
            self.assertIn("<bdi>" + item["version"] + "</bdi>", section_html(page, "hecho"))

    def test_a_valid_state_that_breaks_shows_the_message_and_none_of_its_figures(self):
        self.build_open()
        valid_page = self.page()
        self.assertIn("2000000", valid_page.decode("ascii"))
        self.assertIn("Third card", valid_page.decode("ascii"))
        with open(self.state_path, "wb") as handle:
            handle.write(b'{"schema": 1, "version": "ZQBROKEN", ')
        page = self.page()
        raw = page.decode("ascii")
        self.assertIn(sd.MESSAGES["invalid"], parse(page).bdi)
        for marker in ("2000000", "Third card", "ZQBROKEN", "150"):
            self.assertNotIn(marker, raw)
        for sid in dp.SECTION_IDS[1:]:
            self.assertEqual(section_text(page, sid), dp.TEXTS["not_available"], sid)
        self.assertEqual(page_problems(page), [])

    def test_without_product_json_the_page_says_absent(self):
        self.put_prd()
        self.put_card("c01", "a")
        page = self.page()
        self.assertIn(sd.MESSAGES["absent"], parse(page).bdi)
        self.assertIn(dp.TEXTS["l_state"] + dp.ENUM_TEXTS["state_status"]["absent"], section_text(page, "avisos"))

    def test_the_real_data_page_is_deterministic_and_valid(self):
        self.build_open()
        dash = self.dash()
        self.assertEqual(dp.render(dash), dp.render(copy.deepcopy(dash)))
        self.assertEqual(page_problems(dp.render(dash)), [])
        self.assertNotEqual(dp.render(dash), dp.render({}))


PURE_SCRIPT = r"""
import hashlib, json, sys
tools = sys.argv[1]
sys.path.insert(0, tools)
if len(sys.argv) > 2:
    sys.path.insert(0, sys.argv[2])
corpus = json.loads(sys.stdin.read())
import sl_dash
import sl_product
import sl_dashpage
EVENTS = []
WATCH = ("open", "os.", "socket.", "urllib.", "http.client.", "subprocess.", "shutil.", "ctypes.", "import", "exec",
         "compile")


def hook(name, args):
    if name.startswith(WATCH):
        EVENTS.append([name, str(args[0])[:200] if args else ""])


sys.addaudithook(hook)
digests = []
for _, data in corpus:
    digests.append(sl_dashpage.render(data))
digests.append(sl_dashpage.render({}))
sys.stdout.write(json.dumps({"events": EVENTS, "n": len(digests)}))
"""

DEVNULL = os.devnull
RENDER_WRAP = "\n_orig = render\n\n\ndef render(data):\n%s    return _orig(data)\n"
PURITY_MUTANTS = [
    ("open", RENDER_WRAP % ("    open(%r).close()\n" % DEVNULL), "open"),
    ("socket", RENDER_WRAP % "    __import__('socket').socket().close()\n", "socket."),
    ("proceso", RENDER_WRAP % ("    __import__('subprocess').Popen([%r, '-c', '0']).wait()\n" % sys.executable),
     "subprocess."),
    ("import os", "\nimport os\n" + RENDER_WRAP % "    os.listdir('.')\n", "os."),
]


class Purity(unittest.TestCase):
    def run_script(self, extra=None):
        args = [sys.executable, "-I", "-B", "-c", PURE_SCRIPT, os.path.join(ROOT, "tools")]
        if extra:
            args.append(extra)
        proc = subprocess.run(args, input=json.dumps(CORPUS), capture_output=True, text=True, timeout=120)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return json.loads(proc.stdout)

    def test_render_raises_no_io_network_process_or_import_event(self):
        out = self.run_script()
        self.assertEqual(out["events"], [])
        self.assertEqual(out["n"], len(CORPUS) + 1)

    def test_every_mutant_is_seen_by_the_hook_and_by_the_static_verifier(self):
        base = read_module()
        for label, extra, event in PURITY_MUTANTS:
            text = base + extra
            self.assertTrue(dashpage_problems(text), label)
            with tempfile.TemporaryDirectory() as tmp:
                with open(os.path.join(tmp, "sl_dashpage.py"), "w", encoding="utf-8", newline="\n") as handle:
                    handle.write(text)
                out = self.run_script(tmp)
            self.assertTrue(any(e[0].startswith(event) for e in out["events"]), (label, out["events"]))


if __name__ == "__main__":
    unittest.main()
