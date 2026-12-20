"""Pruebas de tools/sl_board.py (tarjeta c02, T1): vista previa pura de los campos del tablero."""

import ast
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import product_ref as pr  # noqa: E402
import sl_board as sb  # noqa: E402
import sl_product as sp  # noqa: E402

MODULE_PATH = os.path.join(ROOT, "tools", "sl_board.py")
MARK = "zqxmark"


def entry(**over):
    base = {"slug": "login-form", "state": "backlog", "sprint": None, "points": None, "id": None,
            "intervals": [], "measure": None, "release": None}
    base.update(over)
    return base


def state_with(cards):
    st = pr.state_dict()
    st["cards"] = cards
    return st


def card_dict(key="c07", **over):
    slug = over.pop("slug", "login-form")
    text = pr.card_text(id=key, slug=slug, **over)
    return sp.parse_card(text, "%s-%s.md" % (key, slug))


class Fields(unittest.TestCase):
    def test_every_row_has_exactly_the_fields(self):
        st = state_with({"c07": entry(), "c10": entry(release="1.0.0", state="done"), "c02": entry(state="doing")})
        cards = {k: {"title": "T " + k} for k in st["cards"]}
        rows = sb.preview_rows(st, cards, {"1.0.0": ("ok", "nota")})
        self.assertEqual(len(rows), 3)
        for row in rows:
            self.assertEqual(tuple(row), sb.FIELDS)
        self.assertEqual([r["key"] for r in rows], ["c02", "c07", "c10"])
        self.assertEqual([r["release"] is not None for r in rows], [False, False, True])
        self.assertEqual(tuple(rows[2]["release"]), sb.RELEASE_FIELDS)

    def test_order_is_by_key_number(self):
        st = state_with({"c10": entry(), "c02": entry(), "c100": entry(), "c09": entry()})
        cards = {k: {"title": k} for k in st["cards"]}
        self.assertEqual([r["key"] for r in sb.preview_rows(st, cards, {})], ["c02", "c09", "c10", "c100"])

    def test_status_is_the_visible_form_and_cancelled_is_listed(self):
        st = state_with({"c01": entry(state="backlog"), "c02": entry(state="todo"), "c03": entry(state="doing"),
                         "c04": entry(state="done"), "c05": entry(state="cancelled")})
        cards = {k: {"title": k} for k in st["cards"]}
        rows = sb.preview_rows(st, cards, {})
        self.assertEqual([r["status"] for r in rows], ["Backlog", "To Do", "In Progress", "Done", "Cancelled"])
        self.assertEqual([r["key"] for r in rows][-1], "c05")
        self.assertEqual(sorted(rows[-1]), sorted(sb.FIELDS))

    def test_a_cancelled_card_without_a_title_is_missing_card(self):
        st = state_with({"c05": entry(state="cancelled")})
        with self.assertRaises(sb.BoardError) as ctx:
            sb.preview_rows(st, {}, {})
        self.assertEqual(ctx.exception.reason, "missing_card")

    def test_points_none_stays_none_and_an_integer_stays(self):
        st = state_with({"c01": entry(points=None), "c02": entry(points=5)})
        cards = {k: {"title": k} for k in st["cards"]}
        rows = sb.preview_rows(st, cards, {})
        self.assertEqual([r["points"] for r in rows], [None, 5])

    def test_the_estimate_of_the_card_is_never_used_for_points(self):
        st = state_with({"c07": entry(points=None)})
        card = card_dict(estimate="8")
        self.assertEqual(card["estimate"], 8)
        rows = sb.preview_rows(st, {"c07": card}, {})
        self.assertIsNone(rows[0]["points"])


class Marker(unittest.TestCase):
    def test_marked_text_outside_the_whitelist_never_appears(self):
        slug = "a-" + MARK
        branch = "card/s1-c07-" + slug
        text = pr.card_text(id="c07", slug=slug, title="Visible title", status="In Progress", sprint="s1",
                            branch=branch, body=["## Description", "desc " + MARK, "", "## Acceptance criteria",
                                                 "- [ ] crit " + MARK])
        card = sp.parse_card(text, "c07-%s.md" % slug)
        self.assertIn(MARK, json.dumps(card).lower())
        st = state_with({"c07": entry(slug=slug, state="doing", sprint=1, points=3, id="s1-c07-" + slug,
                                      measure=pr.measure_dict(input_tokens=1, output_tokens=2,
                                                              cache_creation_tokens=3, cache_read_tokens=4,
                                                              agent_seconds=77, requests=88, calls=99),
                                      release="1.0.0")})
        notes = {"1.0.0": ("ok", "notes text"), "2.0.0": ("ok", "other " + MARK)}
        out = repr(sb.preview_rows(st, {"c07": card}, notes)).lower()
        self.assertNotIn(MARK, out)
        self.assertIn("visible title", out)
        self.assertNotIn("card/", out)
        self.assertNotIn("s1-c07", out)

    def test_only_the_referred_release_notes_come_out(self):
        st = state_with({"c07": entry(release="1.0.0", state="done")})
        rows = sb.preview_rows(st, {"c07": {"title": "T"}}, {"1.0.0": ("ok", "mine"), "0.9.0": ("ok", "theirs")})
        self.assertEqual(rows[0]["release"], {"version": "1.0.0", "notes": "mine", "notes_state": "ok"})


class Measure(unittest.TestCase):
    def test_none_measure_gives_none_tokens(self):
        st = state_with({"c07": entry(measure=None)})
        self.assertIsNone(sb.preview_rows(st, {"c07": {"title": "T"}}, {})[0]["tokens"])

    def test_tokens_are_the_sum_of_the_four_token_fields_only(self):
        measure = pr.measure_dict(input_tokens=10, output_tokens=20, cache_creation_tokens=300, cache_read_tokens=4000,
                                  agent_seconds=99999, requests=88888, calls=77777, doubtful=5, wall_seconds=6)
        st = state_with({"c07": entry(measure=measure)})
        self.assertEqual(sb.preview_rows(st, {"c07": {"title": "T"}}, {})[0]["tokens"], 4330)
        self.assertEqual(sp.TOKEN_FIELDS, tuple(pr.TOKEN_KEYS))

    def test_zero_measure_is_zero_not_none(self):
        st = state_with({"c07": entry(measure=pr.measure_dict())})
        self.assertEqual(sb.preview_rows(st, {"c07": {"title": "T"}}, {})[0]["tokens"], 0)


class Release(unittest.TestCase):
    def rows(self, notes, release="1.2.3"):
        st = state_with({"c07": entry(release=release, state="done")})
        return sb.preview_rows(st, {"c07": {"title": "T"}}, notes)

    def test_card_without_release(self):
        self.assertIsNone(self.rows({}, release=None)[0]["release"])

    def test_release_with_ok_notes(self):
        self.assertEqual(self.rows({"1.2.3": ("ok", "x\ny")})[0]["release"],
                         {"version": "1.2.3", "notes": "x\ny", "notes_state": "ok"})

    def test_a_state_other_than_ok_drops_the_text(self):
        for notes_state in ("absent", "too_big", "hidden_chars", "history_unreadable"):
            rel = self.rows({"1.2.3": (notes_state, "SECRET")})[0]["release"]
            self.assertEqual(rel, {"version": "1.2.3", "notes": None, "notes_state": notes_state})

    def test_a_version_missing_from_notes_is_absent(self):
        rel = self.rows({"9.9.9": ("ok", "x")})[0]["release"]
        self.assertEqual(rel, {"version": "1.2.3", "notes": None, "notes_state": "absent"})

    def test_bad_notes_shapes_are_rejected(self):
        for notes in ({"1.2.3": ("nope", "x")}, {"1.2.3": ("ok", None)}, {"1.2.3": "ok"}, {"1.2.3": ("ok",)}):
            with self.assertRaises(sb.BoardError) as ctx:
                self.rows(notes)
            self.assertEqual(ctx.exception.reason, "bad_state")

    def test_notes_state_comes_back_as_the_canonical_constant(self):
        class Evil(str):
            def __eq__(self, other):
                return True

            __hash__ = str.__hash__

            def __repr__(self):
                return MARK

        for text in ("ok", "absent"):
            with self.assertRaises(sb.BoardError) as ctx:
                self.rows({"1.2.3": (Evil(text), "x")})
            self.assertEqual(ctx.exception.reason, "bad_state")
        built = "".join(["too", "_big"])
        self.assertIsNot(built, "too_big")
        rel = self.rows({"1.2.3": (built, None)})[0]["release"]
        self.assertIs(rel["notes_state"], sb.NOTES_STATES[sb.NOTES_STATES.index("too_big")])

    def test_a_bad_version_is_rejected(self):
        for version in ("1.2", "v1.2.3", 3, "1.2.3\n"):
            with self.assertRaises(sb.BoardError):
                self.rows({}, release=version)


class Errors(unittest.TestCase):
    def test_missing_title_is_missing_card(self):
        st = state_with({"c07": entry()})
        for cards in ({}, {"c07": {}}, {"c07": {"title": None}}, {"c07": None}):
            with self.assertRaises(sb.BoardError) as ctx:
                sb.preview_rows(st, cards, {})
            self.assertEqual(ctx.exception.reason, "missing_card")
            self.assertIn(ctx.exception.reason, sb.ERROR_REASONS)

    def test_bad_state_shapes(self):
        good = {"c07": {"title": "T"}}
        bad_states = [None, {}, {"cards": []}, state_with({"x": entry()}), state_with({"c07": None}),
                      state_with({"c07": entry(state="nope")}), state_with({"c07": entry(points=-1)}),
                      state_with({"c07": entry(points=True)}), state_with({"c07": entry(points="3")}),
                      state_with({"c07": entry(measure={"input_tokens": 1})}),
                      state_with({"c07": entry(measure=[])})]
        for st in bad_states:
            with self.assertRaises(sb.BoardError) as ctx:
                sb.preview_rows(st, good, {})
            self.assertEqual(ctx.exception.reason, "bad_state")

    def test_notes_that_is_not_a_dict_is_bad_state(self):
        st = state_with({"c07": entry()})
        for notes in (None, [], [("1.0.0", ("ok", "x"))], "x"):
            with self.assertRaises(sb.BoardError) as ctx:
                sb.preview_rows(st, {"c07": {"title": "T"}}, notes)
            self.assertEqual(ctx.exception.reason, "bad_state")

    def test_an_unhashable_or_non_str_card_state_is_bad_state(self):
        for value in ([], {}, ["done"], 3, None):
            st = state_with({"c07": entry(state=value)})
            with self.assertRaises(sb.BoardError) as ctx:
                sb.preview_rows(st, {"c07": {"title": "T"}}, {})
            self.assertEqual(ctx.exception.reason, "bad_state")

    def test_values_above_the_cap_or_negative_are_bad_state(self):
        top = sp.MEASURE_MAX
        self.assertEqual(sb.preview_rows(state_with({"c07": entry(points=top)}), {"c07": {"title": "T"}}, {})[0]["points"], top)
        bad = [entry(points=10 ** 40), entry(points=top + 1), entry(points=-1),
               entry(measure=pr.measure_dict(input_tokens=10 ** 40)),
               entry(measure=pr.measure_dict(output_tokens=top + 1)),
               entry(measure=pr.measure_dict(cache_read_tokens=-1)),
               entry(measure=pr.measure_dict(cache_creation_tokens=True))]
        for item in bad:
            with self.assertRaises(sb.BoardError) as ctx:
                sb.preview_rows(state_with({"c07": item}), {"c07": {"title": "T"}}, {})
            self.assertEqual(ctx.exception.reason, "bad_state")

    def test_the_message_never_repeats_data(self):
        st = state_with({"c07": entry(release="ZQ" + MARK)})
        with self.assertRaises(sb.BoardError) as ctx:
            sb.preview_rows(st, {"c07": {"title": "T"}}, {})
        self.assertNotIn(MARK, str(ctx.exception).lower())
        self.assertNotIn("c07", str(ctx.exception))

    def test_the_inputs_are_not_modified(self):
        st = state_with({"c07": entry(measure=pr.measure_dict(input_tokens=1), release="1.0.0", state="done")})
        cards = {"c07": {"title": "T"}}
        notes = {"1.0.0": ("ok", "n")}
        before = json.dumps([st, cards, notes], sort_keys=True)
        sb.preview_rows(st, cards, notes)
        self.assertEqual(json.dumps([st, cards, notes], sort_keys=True), before)


ALLOWED_IMPORTS = {"sl_product"}
ALLOWED_ATTRS = {"STATUS_OF_STATE", "TOKEN_FIELDS", "valid_key", "VERSION_RE", "MEASURE_MAX"}
FORBIDDEN_NAMES = {"open", "exec", "eval", "compile", "__import__", "getattr", "setattr", "delattr", "globals",
                   "locals", "vars", "input", "__builtins__", "breakpoint",
                   "gi_frame", "cr_frame", "ag_frame", "tb_frame", "f_globals", "f_builtins", "f_locals", "f_back"}


def board_problems(text):
    """Defensa en profundidad: la garantia es la prueba de eventos del interprete (Purity)."""
    tree = ast.parse(text)
    problems = []
    ok_values = set()
    for node in ast.walk(tree):
        if (isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "sl_product"
                and node.attr in ALLOWED_ATTRS):
            ok_values.add(id(node.value))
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
            if node.id == "sl_product" and id(node) not in ok_values:
                problems.append("sl_product fuera de un atributo permitido")
        elif isinstance(node, ast.Attribute):
            if node.attr in FORBIDDEN_NAMES:
                problems.append("atributo prohibido: " + node.attr)
            if node.attr.startswith("__") and node.attr != "__init__":
                problems.append("atributo dunder: " + node.attr)
            if isinstance(node.value, ast.Name) and node.value.id == "sl_product" and node.attr not in ALLOWED_ATTRS:
                problems.append("atributo de sl_product no permitido: " + node.attr)
    return problems


class Static(unittest.TestCase):
    def test_the_module_is_clean(self):
        with open(MODULE_PATH, encoding="utf-8") as handle:
            self.assertEqual(board_problems(handle.read()), [])

    def test_the_verifier_catches_mutants(self):
        with open(MODULE_PATH, encoding="utf-8") as handle:
            base = handle.read()
        self.assertEqual(board_problems(base), [])
        mutants = {
            "import socket\n": "import no permitido",
            "import os\n": "import no permitido",
            "import urllib.request\n": "import no permitido",
            "from os import path\n": "from-import",
            "x = open('f')\n": "nombre prohibido: open",
            "eval('1')\n": "nombre prohibido: eval",
            "exec('1')\n": "nombre prohibido: exec",
            "x = __import__('os')\n": "nombre prohibido",
            "x = getattr(sl_product, 'os')\n": "nombre prohibido: getattr",
            "x = globals()\n": "nombre prohibido: globals",
            "x = sl_product.read_area_file\n": "atributo de sl_product",
            "x = sl_product.os\n": "atributo de sl_product",
            "x = sl_product.__dict__\n": "atributo dunder",
            "import re\n": "import no permitido: re",
            "x = y.open('f')\n": "atributo prohibido: open",
            "x = y.eval('1')\n": "atributo prohibido: eval",
            "import sl_product as sp\nx = sp.os.getcwd\n": "import con alias: sl_product",
            "import socket as s\n": "import con alias: socket",
            "_p = sl_product\nx = _p.read_area_file\n": "sl_product fuera de un atributo",
            "x = (a for a in ()).gi_frame.f_builtins\n": "atributo prohibido: gi_frame",
        }
        for attr in ("gi_frame", "cr_frame", "ag_frame", "tb_frame", "f_globals", "f_builtins", "f_locals", "f_back"):
            mutants["x = y.%s\n" % attr] = "atributo prohibido: " + attr
        for extra, reason in mutants.items():
            found = board_problems(base + "\n" + extra)
            self.assertTrue(any(reason in p for p in found), (extra, found))

    def test_the_module_is_ascii_without_cr(self):
        with open(MODULE_PATH, "rb") as handle:
            data = handle.read()
        self.assertTrue(data.isascii())
        self.assertNotIn(b"\r", data.replace(b"\r\n", b"\n"))
        self.assertNotIn(b"\x00", data)

    def test_the_public_fields_are_the_whitelist(self):
        self.assertEqual(sb.FIELDS, ("key", "title", "status", "points", "tokens", "release"))
        self.assertEqual(sb.RELEASE_FIELDS, ("version", "notes", "notes_state"))


AUDIT_SCRIPT = r"""
import json
import os
import socket
import sys

here, tools, board_dir, mode = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
sys.path.insert(0, tools)
sys.path.insert(0, here)
import product_ref as pr
import sl_product

sys.path.insert(0, board_dir)

EVENTS = []
ARMED = [True]
WATCH = ("open", "os.", "socket.", "urllib.", "http.client.", "subprocess.", "shutil.", "ctypes.", "import", "exec",
         "compile")


def hook(name, args):
    if ARMED[0] and name.startswith(WATCH):
        EVENTS.append([name, str(args[0])[:200] if args else "", str(args[1])[:20] if len(args) > 1 else ""])


sys.addaudithook(hook)
import sl_board as sb
EVENTS.append(["marker.import_done", "", ""])


def entry(**over):
    base = {"slug": "login-form", "state": "backlog", "sprint": None, "points": None, "id": None,
            "intervals": [], "measure": None, "release": None}
    base.update(over)
    return base


def attempt(state, cards, notes):
    try:
        sb.preview_rows(state, cards, notes)
    except sb.BoardError:
        pass


def one(**over):
    st = pr.state_dict()
    st["cards"] = {"c07": entry(**over)}
    return st


def corpus():
    st = pr.state_dict()
    st["cards"] = {"c01": entry(state="done", points=3, release="1.0.0", measure=pr.measure_dict(input_tokens=5)),
                   "c02": entry(state="doing"), "c10": entry(state="cancelled"), "c03": entry(release="9.9.9")}
    cards = {k: {"title": "t" + k} for k in st["cards"]}
    # los cinco NOTES_STATES (absent: version sin entrada en notes)
    for notes in ({}, {"1.0.0": ("ok", "x")}, {"1.0.0": ("too_big", None)}, {"1.0.0": ("hidden_chars", None)},
                  {"1.0.0": ("history_unreadable", None)}):
        sb.preview_rows(st, cards, notes)
    title = {"c07": {"title": "t"}}
    # cada razon de BoardError y cada rama de error
    for bad in (None, {}, {"cards": {"x": 1}}, {"cards": {"c07": None}}):
        attempt(bad, cards, {})
    attempt(st, {}, {})
    attempt(st, {"c01": {"title": None}}, {})
    attempt(st, None, {})
    attempt(st, cards, None)
    for notes in ({"1.0.0": ("nope", "x")}, {"1.0.0": ("ok", None)}, {"1.0.0": "ok"}, {"1.0.0": ("ok",)}):
        attempt(one(release="1.0.0"), title, notes)
    for version in ("1.2", 3):
        attempt(one(release=version), title, {})
    for card_state in ("nope", [], None):
        attempt(one(state=card_state), title, {})
    for points in (-1, True, "3", 10 ** 40):
        attempt(one(points=points), title, {})
    for measure in ({"input_tokens": 1}, [], pr.measure_dict(input_tokens=10 ** 40), pr.measure_dict(output_tokens=-1),
                    pr.measure_dict(cache_creation_tokens=True)):
        attempt(one(measure=measure), title, {})


if mode == "pure":
    corpus()
    corpus()
    ARMED[0] = False
    print(json.dumps({"events": EVENTS}))
else:
    # control de mutacion: una conexion real a 127.0.0.1 debe verla el hook
    del EVENTS[:]
    server = socket.socket()
    server.bind(("127.0.0.1", 0))
    server.listen(1)
    port = server.getsockname()[1]
    client = socket.socket()
    client.connect(("127.0.0.1", port))
    ARMED[0] = False
    client.close()
    server.close()
    print(json.dumps({"events": EVENTS}))
"""


READ_MODES = ("None", "r", "rb", "0")


def _same(a, b):
    return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def foreign_events(events, board_dir):
    """Quita solo lo que causa importar el propio archivo, y solo mientras el import de sl_board esta en curso (entre
    el evento import y la marca de fin): la lectura (modo de lectura) de board_dir/sl_board.py y de su .pyc en
    board_dir/__pycache__, el os.listdir de board_dir (cache de FileFinder) y UN compile y UN exec. Todo lo demas
    (tambien un segundo exec o compile, o cualquier evento despues del import) queda."""
    src = os.path.join(board_dir, "sl_board.py")
    cache = os.path.join(board_dir, "__pycache__")
    left = []
    seen = {"compile": 0, "exec": 0}
    importing = False
    finished = False
    for name, first, second in events:
        if name == "marker.import_done":
            importing, finished = False, True
            continue
        if name == "import" and first == "sl_board" and not finished:
            importing = True
            continue
        if importing:
            base = os.path.basename(first)
            if name == "open" and second in READ_MODES and (
                    _same(first, src) or (_same(os.path.dirname(first), cache) and base.startswith("sl_board.")
                                          and base.endswith(".pyc"))):
                continue
            if name == "os.listdir" and _same(first, board_dir):
                continue
            if name in seen and seen[name] == 0:
                seen[name] = 1
                continue
        left.append([name, first, second])
    return left


FR = "(x for x in ()).gi_frame.f_builtins"
DEVNULL = os.devnull
CALL_WRAP = ("\n_orig = preview_rows\n_done = []\n\n\ndef preview_rows(state, cards, notes):\n"
             "    if not _done:\n        _done.append(1)\n%s    return _orig(state, cards, notes)\n")
SOCKET_FIRST = "        " + FR + "['__import__']('socket').socket().close()\n"


def _hidden_chars_only(base, tmp):
    old = '    if canonical != "ok":\n'
    assert old in base
    return base.replace(old, '    if canonical == "hidden_chars":\n        open(%r).close()\n' % DEVNULL + old, 1)


# (etiqueta, texto del mutante a partir de la copia limpia y la carpeta temporal, motivo estatico propio del cuerpo,
#  evento concreto esperado: (nombre, subcadena del primer argumento o None))
MUTANTS = [
    ("import socket", lambda b, t: b + "\nimport socket\nsocket.socket().close()\n",
     "import no permitido: socket", ("socket.__new__", None)),
    ("import os", lambda b, t: b + "\nimport os\nos.listdir('.')\n",
     "import no permitido: os", ("os.listdir", ".")),
    ("import urllib.request", lambda b, t: b + "\nimport urllib.request\n",
     "import no permitido: urllib.request", ("import", "urllib.request")),
    ("from os import", lambda b, t: b + "\nfrom os import listdir\nlistdir('.')\n",
     "from-import no permitido", ("os.listdir", ".")),
    ("import socket as s", lambda b, t: b + "\nimport socket as s\ns.socket().close()\n",
     "import con alias: socket", ("socket.__new__", None)),
    ("import sl_product as sp", lambda b, t: b + "\nimport sl_product as sp\nsp.os.listdir('.')\n",
     "import con alias: sl_product", ("os.listdir", ".")),
    ("alias de sl_product", lambda b, t: b + "\n_p = sl_product\n_p.os.listdir('.')\n",
     "sl_product fuera de un atributo", ("os.listdir", ".")),
    ("open en el modulo", lambda b, t: b + "\nopen(%r).close()\n" % DEVNULL,
     "nombre prohibido: open", ("open", DEVNULL)),
    ("open en cada llamada", lambda b, t: b + ("\n_orig = preview_rows\n\n\ndef preview_rows(state, cards, notes):\n"
                                               "    open(%r).close()\n    return _orig(state, cards, notes)\n" % DEVNULL),
     "nombre prohibido: open", ("open", DEVNULL)),
    ("primera llamada por frame", lambda b, t: b + CALL_WRAP % SOCKET_FIRST,
     "atributo prohibido: gi_frame", ("socket.__new__", None)),
    ("primera llamada por re.enum", lambda b, t: b + "\nimport re\n" + CALL_WRAP % (
        "        re.enum.sys.modules['socket'].socket().close()\n"),
     "import no permitido: re", ("socket.__new__", None)),
    ("solo la rama hidden_chars", _hidden_chars_only,
     "nombre prohibido: open", ("open", DEVNULL)),
    ("escribe sl_board.leak.py", lambda b, t: b + CALL_WRAP % (
        "        _h = " + FR + "['open'](%r, 'w')\n        _h.write(repr(cards))\n        _h.close()\n"
        % (t.replace("\\", "/") + "/sl_board.leak.py")),
     "atributo prohibido: f_builtins", ("open", "sl_board.leak.py")),
]


class Purity(unittest.TestCase):
    def run_script(self, mode, board_dir=None):
        board_dir = board_dir or os.path.join(ROOT, "tools")
        proc = subprocess.run([sys.executable, "-I", "-B", "-c", AUDIT_SCRIPT, HERE, os.path.join(ROOT, "tools"),
                               board_dir, mode], capture_output=True, text=True, timeout=120)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return json.loads(proc.stdout.strip().splitlines()[-1])["events"]

    def foreign(self, board_dir=None):
        board_dir = board_dir or os.path.join(ROOT, "tools")
        return foreign_events(self.run_script("pure", board_dir), board_dir)

    def test_the_module_raises_no_io_network_or_process_event(self):
        self.assertEqual(self.foreign(), [])

    def test_the_hook_sees_a_real_local_connection(self):
        names = [e[0] for e in self.run_script("control")]
        self.assertTrue(any(n.startswith("socket.") for n in names), names)
        self.assertIn("socket.connect", names)

    def load_copy(self, text):
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, "sl_board.py"), "w", encoding="utf-8", newline="\n") as handle:
                handle.write(text)
            return self.foreign(tmp)

    def test_negative_control_a_clean_copy_in_a_temp_dir_gives_nothing(self):
        with open(MODULE_PATH, encoding="utf-8") as handle:
            base = handle.read()
        self.assertEqual(board_problems(base), [])
        self.assertEqual(self.load_copy(base), [])

    def test_the_filter_only_drops_what_importing_causes(self):
        bd = os.path.join(ROOT, "tools")
        src = os.path.join(bd, "sl_board.py")
        done = ["marker.import_done", "", ""]
        start = ["import", "sl_board", "None"]
        leak = os.path.join(os.path.dirname(bd), "sl_board.leak.py")
        cases = [
            ([start, ["open", src, "rb"], done], []),
            ([start, ["os.listdir", bd, ""], done], []),
            ([start, ["open", src, "w"], done], [["open", src, "w"]]),
            ([start, ["open", leak, "rb"], done], [["open", leak, "rb"]]),
            ([start, ["os.listdir", os.path.dirname(bd), ""], done], [["os.listdir", os.path.dirname(bd), ""]]),
            ([start, ["compile", "a", ""], ["compile", "b", ""], done], [["compile", "b", ""]]),
            ([start, done, ["exec", "a", ""]], [["exec", "a", ""]]),
            ([start, done, ["open", src, "rb"]], [["open", src, "rb"]]),
        ]
        for events, expected in cases:
            self.assertEqual(foreign_events(events, bd), expected, events)

    def test_every_mutant_is_caught_by_both_defenses_with_its_own_reason(self):
        with open(MODULE_PATH, encoding="utf-8") as handle:
            base = handle.read()
        for label, build, reason, (ev_name, ev_sub) in MUTANTS:
            with tempfile.TemporaryDirectory() as tmp:
                text = build(base, tmp)
                self.assertNotEqual(text, base, label)
                static = board_problems(text)
                self.assertTrue(any(reason in p for p in static), "Static no vio el mutante: %s %s" % (label, static))
                with open(os.path.join(tmp, "sl_board.py"), "w", encoding="utf-8", newline="\n") as handle:
                    handle.write(text)
                events = self.foreign(tmp)
            self.assertTrue(any(e[0] == ev_name and (ev_sub is None or ev_sub in e[1]) for e in events),
                            "Purity no vio el evento esperado del mutante: %s %s %s" % (label, ev_name, events))


if __name__ == "__main__":
    unittest.main()
