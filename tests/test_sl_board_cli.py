"""Pruebas de `sl_cli backlog preview` (tarjeta c02, T2; solo biblioteca estandar).

La forma nueva de `backlog` imprime, de solo lectura, los campos que un tablero externo veria de cada tarjeta admitida (clave, titulo,
estado, puntos, tokens, release y sus notas). Criterios de la tarjeta: (1) texto marcado en cuerpo, criterios, slug, requisito, rama, PRD
y otras secciones de HISTORY.md que nunca sale, y la ruta del proyecto nunca en una linea de datos; (2) ningun evento de red con
sys.addaudithook (con un control de mutacion que demuestra que el hook ve la red); (3) ningun evento de escritura ni de proceso y un
arbol identico antes y despues. Cada prueba usa carpetas temporales con HOME y USERPROFILE temporales. El archivo es ASCII y no lleva
ningun nombre de agente como literal (esta en PARAMETRIZED de tests/test_rename.py).
"""

import json
import os
import re
import shutil
import subprocess
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
sys.path.insert(0, HERE)
sys.path.insert(0, TOOLS)

import product_ref as pr  # noqa: E402
import sl_cli  # noqa: E402
import sl_product as sp  # noqa: E402
import test_sl_backlog as tb  # noqa: E402
import test_sl_cli as tc  # noqa: E402
import test_sl_launcher as tl  # noqa: E402

SCRIPT = tc.SCRIPT
PREFIX = "| "
END_RE = re.compile(r"Fin de la vista previa: ([0-9]+) lineas\Z")
MARKS = {"body": "zqxbody", "criteria": "zqxcrit", "slug": "zqxslug", "prd": "ZQXPRD", "old": "ZQXOLD", "unreleased": "ZQXUNREL",
         "priority": "731"}
NET_WATCH = '"ctypes.dlopen", "ctypes.dlsym", "socket.__new__", "socket.connect", "socket.getaddrinfo", "socket.bind", ' \
            '"socket.gethostbyname", "socket.gethostbyaddr", "socket.sendto", "socket.sendmsg", ' \
            '"urllib.Request", "http.client.connect"}'
# Las tres formas de linea de datos, estrictas: una linea `| ` solo puede ser una de ellas (la forja de una nota o de un titulo no
# puede parecer una fila ni un encabezado).
ROW_RE = re.compile(r"\| (c[0-9]{2,4}) \| (Backlog|To Do|In Progress|Done|Cancelled) \| (sin puntos|[0-9]+ puntos) \| "
                    r"(sin medir|[0-9]+ tokens) \| (sin release|release [0-9]+\.[0-9]+\.[0-9]+) \| titulo: (.*)\Z")
HEAD_RE = re.compile(r"\| Notas de la release ([0-9]+\.[0-9]+\.[0-9]+):( ausentes| demasiado grandes| con caracteres ocultos"
                     r"| HISTORY\.md no se pudo leer)?\Z")
NOTE_RE = re.compile(r"\| > (.*)\Z")
CUT_RE = re.compile(r"Vista previa recortada: se muestran ([0-9]+) de ([0-9]+) lineas \(el tope de salida es de ([0-9]+) caracteres\)")
NET_WRAPPER = tc.AUDIT_WRAPPER.replace('"ctypes.dlopen", "ctypes.dlsym"}', NET_WATCH)


def history_text(notes="- shipped the login form", extra=""):
    return "\n".join(["# Historial", "", "## [Sin publicar]", "", "- " + MARKS["unreleased"], "",
                      "## [1.1.0] - 2026-12-01", "", notes, "", "## [1.0.0] - 2026-11-01", "", "- " + MARKS["old"], "", extra])


def measure():
    return pr.measure_dict(input_tokens=100, output_tokens=200, cache_creation_tokens=300, cache_read_tokens=400, requests=77,
                           agent_seconds=55, calls=9)


class PBase(tb.Base):
    """Proyecto con tres tarjetas admitidas (una con release y medida, una en backlog, una cancelada) y marcas por todas partes."""

    def setUp(self):
        super().setUp()
        self.history = os.path.join(self.proj, "HISTORY.md")

    def put_history(self, text):
        with open(self.history, "wb") as f:
            f.write(text.encode("utf-8"))

    def fixture(self, history=True, titles=None):
        prd = pr.prd_text(name=MARKS["prd"])
        self.put_prd(prd)
        state = pr.state_dict()
        state["prd"] = {"sha256": tb.canon_sha(prd), "approved": "2026-12-10T15:00:00Z"}
        state["version"] = "1.1.0"
        slug = MARKS["slug"]
        state["cards"] = {
            "c01": {"slug": slug + "-a", "state": "done", "sprint": None, "points": 3, "id": "s1-c01-" + slug + "-a", "intervals": [],
                    "measure": measure(), "release": "1.1.0"},
            "c02": tb.entry(slug + "-b"),
            "c03": {"slug": slug + "-c", "state": "cancelled", "sprint": None, "points": None, "id": None, "intervals": [],
                    "measure": None, "release": None},
        }
        state["releases"] = [{"version": "1.1.0", "date": "2026-12-01", "cards": ["c01"]}]
        self.assertEqual(sp.validate_state(state), [])
        self.put_state(state)
        titles = titles or {"c01": "Title one", "c02": "Title two", "c03": "Title three"}
        for key, e in state["cards"].items():
            body = ["## Description", MARKS["body"], "", "## Acceptance criteria", "- [ ] " + MARKS["criteria"]]
            self.put_card(key, e["slug"], title=titles[key], priority=MARKS["priority"], body=body,
                          status=sp.STATUS_OF_STATE[e["state"]], branch="card/s1-%s-%s" % (key, e["slug"]) if e["id"] else "-")
        if history:
            self.put_history(history_text())
        return state

    def preview(self, *extra):
        return self.bcli("preview", *extra)

    def rows(self, out):
        return [l for l in out.splitlines() if l.startswith(PREFIX)]

    def run_audited(self, script, args, wrapper_text):
        wrapper = os.path.join(self.tmp, "audit_wrapper.py")
        tc.write(wrapper, wrapper_text)
        env = dict(os.environ)
        env["HOME"] = self.home
        env["USERPROFILE"] = self.home
        full = ["--target", self.target, "--cwd", self.proj, "backlog"] + list(args)
        proc = subprocess.run([sys.executable, "-I", "-B", wrapper, script] + full, cwd=self.work, env=env,
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120)
        lines = proc.stderr.decode("utf-8").splitlines()
        marks = [l for l in lines if l.startswith(tc.AUDIT_MARK)]
        self.assertEqual(len(marks), 1, lines)
        return proc.returncode, proc.stdout.decode("utf-8"), json.loads(marks[0][len(tc.AUDIT_MARK):])


class Output(PBase):
    def test_the_rows_carry_exactly_the_allowed_fields(self):
        self.fixture()
        code, out, err = self.preview()
        self.assertEqual((code, err), (0, ""), out)
        rows = self.rows(out)
        self.assertEqual(rows[0], "| c01 | Done | 3 puntos | 1000 tokens | release 1.1.0 | titulo: Title one")
        self.assertEqual(rows[1], "| c02 | Backlog | sin puntos | sin medir | sin release | titulo: Title two")
        self.assertEqual(rows[2], "| c03 | Cancelled | sin puntos | sin medir | sin release | titulo: Title three")
        self.assertEqual(rows[3], "| Notas de la release 1.1.0:")
        self.assertEqual(rows[4], "| > - shipped the login form")
        self.assertEqual(len(rows), 5)   # P3: las canceladas salen con estado Cancelled

    def test_the_shape_of_the_whole_output(self):
        self.fixture()
        code, out, err = self.preview()
        lines = out.splitlines()
        self.assertEqual(lines[0], "Alcance: proyecto " + self.proj)
        self.assertEqual(lines[1], sl_cli.MSG_PREVIEW_WARNING)
        self.assertEqual(len(lines[1].splitlines()), 1)
        self.assertTrue(all(l.startswith(PREFIX) for l in lines[2:-1]), lines)
        found = END_RE.fullmatch(lines[-1])
        self.assertIsNotNone(found, lines[-1])
        self.assertEqual(int(found.group(1)), len(lines) - 3)

    def test_the_marked_text_never_comes_out_and_the_path_never_enters_a_data_row(self):
        self.fixture()
        code, out, err = self.preview()
        self.assertEqual((code, err), (0, ""), out)
        for name, mark in MARKS.items():
            with self.subTest(mark=name):
                self.assertNotIn(mark, out + err)
                self.assertNotIn(mark.lower(), (out + err).lower())
        for word in ("FR-01", "card/", "s1-c01", "Description", "Acceptance"):
            with self.subTest(word=word):
                self.assertNotIn(word, out + err)
        for row in self.rows(out):
            self.assertNotIn(self.proj, row)
            self.assertNotIn(self.tmp, row)
        self.assertNotIn(self.home, out + err)

    def test_notes_are_published_as_they_are_with_the_fixed_warning(self):
        self.fixture()
        self.put_history(history_text(notes="- changed tools/sl_cli.py and docs/x.md"))
        code, out, err = self.preview()
        self.assertEqual(code, 0, out)
        self.assertIn("| > - changed tools/sl_cli.py and docs/x.md", out.splitlines())
        self.assertIn(sl_cli.MSG_PREVIEW_WARNING, out.splitlines())

    def test_the_warning_names_every_kind_of_risky_content(self):
        text = sl_cli.MSG_PREVIEW_WARNING.lower()
        for word in ("rutas", "archivos", "@", "#n", "propietario/repositorio#n", "enlaces", "imagenes", "html", "secretos", "titulos"):
            with self.subTest(word=word):
                self.assertIn(word, text)

    def test_a_card_without_a_release_lists_no_notes_and_history_is_not_needed(self):
        self.fixture(history=False)
        state = self.read_state()
        state["cards"]["c01"].update(state="backlog", points=None, measure=None, release=None, id=None)
        state["releases"] = []
        state["version"] = "0.0.0"
        self.assertEqual(sp.validate_state(state), [])
        self.put_state(state)
        self.put_card("c01", state["cards"]["c01"]["slug"], title="Title one", priority=MARKS["priority"], status="Backlog", branch="-")
        code, out, err = self.preview()
        self.assertEqual((code, err), (0, ""), out)
        self.assertNotIn("Notas de la release", out)

    def test_the_title_goes_through_visible_escapes(self):
        self.fixture()
        real = sp.parse_card

        def hostile(text, filename):
            card = dict(real(text, filename))
            card["title"] = "A" + chr(0x202E) + "B" + chr(0x200B) + "C"
            return card
        with mock.patch.object(sp, "parse_card", hostile):
            code, out, err = self.in_process(sl_cli, ["preview"])
        self.assertEqual(code, 0, err)
        self.assertIn("| titulo: A<U+202E>B<U+200B>C", out)
        self.assertNotIn(chr(0x202E), out)
        # control de mutacion: sin visible_escapes el caracter sale crudo
        variant = tc.load_variant('visible_escapes(row["title"])', 'row["title"]')
        with mock.patch.object(sp, "parse_card", hostile):
            code, out, err = self.in_process(variant, ["preview"])
        self.assertIn(chr(0x202E), out)

    def test_a_title_with_hidden_characters_makes_the_card_invalid_so_exit_1(self):
        for hidden in (chr(0x202E), chr(0x200B), chr(0x07)):
            with self.subTest(code=ord(hidden)):
                self.fixture(titles={"c01": "Title one", "c02": "Secretvalue" + hidden + "fin", "c03": "x"})
                code, out, err = self.preview()
                self.assertEqual((code, err.strip()), (1, sl_cli.MSG_PREVIEW_CARD), out)
                self.assertNotIn("Secretvalue", out + err)

    def test_the_output_is_capped_like_the_board_and_says_what_was_not_reviewed(self):
        self.fixture()
        self.put_history(history_text(notes="\n".join("- " + "n" * 80 for _ in range(500))))
        code, out, err = self.preview()
        self.assertEqual(code, 0, out)
        lines = out.splitlines()
        shown = len(self.rows(out))
        end = END_RE.fullmatch(lines[-3])
        self.assertIsNotNone(end, lines[-3:])
        self.assertEqual(int(end.group(1)), shown)
        cut = CUT_RE.match(lines[-2])
        self.assertIsNotNone(cut, lines[-2])
        total = 3 + 1 + 500   # tres tarjetas (una cancelada), un encabezado y 500 lineas de notas
        self.assertEqual((int(cut.group(1)), int(cut.group(2)), int(cut.group(3))), (shown, total, sl_cli.BOARD_MAX_CHARS))
        self.assertLess(shown, total)
        self.assertLessEqual(sum(len(l) + 1 for l in self.rows(out)), sl_cli.BOARD_MAX_CHARS)
        self.assertEqual(lines[-2], sl_cli.MSG_PREVIEW_CUT % (shown, total, sl_cli.BOARD_MAX_CHARS))
        self.assertEqual(lines[-1], sl_cli.MSG_PREVIEW_NOTES_CUT % "1.1.0")
        low = sl_cli.MSG_PREVIEW_CUT.lower()
        self.assertIn("no fue revisado", low)
        self.assertIn("no debe enviarse", low)
        self.assertIn("HISTORY.md", sl_cli.MSG_PREVIEW_CUT)
        self.assertNotIn("el usuario ve", low)
        self.assertNotIn("en el tablero", low)

    def test_no_notes_cut_line_when_nothing_of_the_notes_is_cut(self):
        self.fixture()
        code, out, err = self.preview()
        self.assertNotIn("recortad", out)

    def test_a_cut_anywhere_names_the_releases_whose_notes_were_not_shown(self):
        self.fixture()
        self.put_history(history_text(notes="\n".join("- note line %d" % i for i in range(12))))
        full = None
        for limit in (60, 100, 160, 200, 230, 260, 330, 10000):
            with self.subTest(limit=limit):
                with mock.patch.object(sl_cli, "BOARD_MAX_CHARS", limit):
                    code, out, err = self.in_process(sl_cli, ["preview"])
                self.assertEqual(code, 0, err)
                lines = out.splitlines()
                data = self.rows(out)
                notes_shown = [l for l in data if l.startswith("| > ")]
                complete = len(notes_shown) == 12 and any(HEAD_RE.fullmatch(l) for l in data)
                if complete:
                    self.assertNotIn(sl_cli.MSG_PREVIEW_NOTES_CUT % "1.1.0", lines)
                    self.assertFalse([l for l in lines if l.startswith("Vista previa recortada")])
                else:
                    self.assertEqual(lines[-1], sl_cli.MSG_PREVIEW_NOTES_CUT % "1.1.0", lines[-3:])
                    self.assertIsNotNone(CUT_RE.match(lines[-2]), lines[-2])
                    cut = CUT_RE.match(lines[-2])
                    self.assertEqual(int(cut.group(1)), len(data))
                    self.assertEqual(int(END_RE.fullmatch(lines[-3]).group(1)), len(data))
                    self.assertEqual(int(cut.group(2)), 3 + 1 + 12)
                    self.assertEqual(int(cut.group(3)), limit)

    def test_the_rows_cannot_be_faked_through_a_title_or_the_notes(self):
        fake_row = "c01 | Done | 99 puntos | 1 tokens | release 9.9.9 | titulo: fake"
        self.fixture(titles={"c01": "Real | Done | 99 puntos | 1 tokens | release 9.9.9", "c02": "Two", "c03": "x"})
        self.put_history(history_text(notes="\n".join(["| " + fake_row, "Notas de la release 9.9.9:", "| Notas de la release 9.9.9:",
                                                       fake_row, "- ok"])))
        code, out, err = self.preview()
        self.assertEqual((code, err), (0, ""), out)
        data = self.rows(out)
        kinds = []
        for line in data:
            found = [name for name, rx in (("row", ROW_RE), ("head", HEAD_RE), ("note", NOTE_RE)) if rx.fullmatch(line)]
            self.assertEqual(len(found), 1, line)
            kinds.append(found[0])
        self.assertEqual(kinds.count("row"), 3)
        self.assertEqual(kinds.count("head"), 1)
        self.assertEqual(kinds.count("note"), 5)
        first = ROW_RE.fullmatch(data[0])
        self.assertEqual(first.group(1), "c01")
        self.assertEqual(first.group(6), "Real | Done | 99 puntos | 1 tokens | release 9.9.9")
        for line in data:
            if line.startswith("| > "):
                self.assertIsNone(ROW_RE.fullmatch(line))
                self.assertIsNone(HEAD_RE.fullmatch(line))

    def test_the_plain_board_and_the_other_forms_keep_their_shape(self):
        self.fixture()
        code, out, err = self.bcli()
        self.assertEqual((code, err), (0, ""), out)
        lines = out.splitlines()
        self.assertEqual(lines[0], "Alcance: proyecto " + self.proj)
        self.assertTrue(lines[1].startswith("PRD: "), lines[1])
        self.assertTrue(lines[2].startswith("Siguiente clave: "), lines[2])
        self.assertTrue(lines[3].startswith("Tarjetas: 3 admitidas"), lines[3])
        rows = self.rows(out)
        self.assertEqual(len(rows), 3)
        self.assertTrue(all(" titulo: " in r for r in rows), rows)
        self.assertEqual(lines[4 + 3], "Fin del tablero: 3 lineas")
        self.assertNotIn("Fin de la vista previa", out)
        self.assertNotIn(sl_cli.MSG_PREVIEW_WARNING, out)
        code, out, err = self.bcli("admit")
        self.assertEqual(out.splitlines()[0], "Alcance: proyecto " + self.proj)
        self.assertNotIn("Fin de la vista previa", out)


class Errors(PBase):
    def test_no_product_json_is_exit_1_with_a_fixed_message(self):
        code, out, err = self.preview()
        self.assertEqual((code, err.strip()), (1, sl_cli.MSG_PREVIEW_NO_STATE), out)
        self.assertEqual(self.rows(out), [])

    def test_an_admitted_card_without_its_file_is_exit_1_and_no_partial_preview(self):
        self.fixture()
        os.remove(self.card_path("c02", MARKS["slug"] + "-b"))
        code, out, err = self.preview()
        self.assertEqual((code, err.strip()), (1, sl_cli.MSG_PREVIEW_CARD), out)
        self.assertEqual(self.rows(out), [])
        self.assertNotIn("Fin de la vista previa", out)
        self.assertNotIn(MARKS["slug"], err)

    def test_an_impostor_card_next_to_an_unreadable_one_is_exit_1(self):
        self.fixture()
        with open(self.card_path("c02", MARKS["slug"] + "-b"), "wb") as f:
            f.write(b"not a card")
        self.put_card("c02", "impostor", title="Impostor title", priority="10", status="Backlog")
        code, out, err = self.preview()
        self.assertEqual((code, err.strip()), (1, sl_cli.MSG_PREVIEW_CARD), out)
        self.assertEqual(self.rows(out), [])
        self.assertNotIn("Impostor", out + err)

    def test_a_card_file_replaced_by_one_with_another_slug_is_exit_1(self):
        self.fixture()
        os.remove(self.card_path("c02", MARKS["slug"] + "-b"))
        self.put_card("c02", "other-slug", title="Other slug title", priority="10", status="Backlog")
        code, out, err = self.preview()
        self.assertEqual((code, err.strip()), (1, sl_cli.MSG_PREVIEW_CARD), out)
        self.assertEqual(self.rows(out), [])
        self.assertNotIn("Other slug", out + err)

    def test_two_valid_files_for_one_admitted_key_are_exit_1(self):
        self.fixture()
        self.put_card("c02", "second", title="Second file title", priority="10", status="Backlog")
        code, out, err = self.preview()
        self.assertEqual((code, err.strip()), (1, sl_cli.MSG_PREVIEW_CARD), out)
        self.assertNotIn("Second file", out + err)

    def test_a_mirror_that_differs_from_product_json_is_exit_1(self):
        self.fixture()
        self.put_card("c02", MARKS["slug"] + "-b", title="Title two", priority="10", status="Done")
        code, out, err = self.preview()
        self.assertEqual((code, err.strip()), (1, sl_cli.MSG_PREVIEW_CARD), out)
        self.assertEqual(self.rows(out), [])

    def test_a_cancelled_card_with_a_broken_file_is_exit_1_like_a_live_one(self):
        self.fixture()
        os.remove(self.card_path("c03", MARKS["slug"] + "-c"))
        code, out, err = self.preview()
        self.assertEqual((code, err.strip()), (1, sl_cli.MSG_PREVIEW_CARD), out)
        self.assertEqual(self.rows(out), [])

    def test_a_cancelled_card_with_a_different_mirror_or_slug_is_exit_1(self):
        self.fixture()
        self.put_card("c03", MARKS["slug"] + "-c", title="Title three", priority="10", status="Backlog")
        code, out, err = self.preview()
        self.assertEqual((code, err.strip()), (1, sl_cli.MSG_PREVIEW_CARD), out)
        os.remove(self.card_path("c03", MARKS["slug"] + "-c"))
        self.put_card("c03", "other-slug", title="Other slug", priority="10", status="Cancelled")
        code, out, err = self.preview()
        self.assertEqual((code, err.strip()), (1, sl_cli.MSG_PREVIEW_CARD), out)
        self.assertNotIn("Other slug", out + err)

    def test_a_real_cancel_leaves_a_consistent_listed_card(self):
        self.fixture()
        token = self.btoken("cancel", "c02")
        code, out, err = self.bcli("cancel", "c02", "--confirm", token)
        self.assertEqual(code, 0, out + err)
        code, out, err = self.preview()
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn("| c02 | Cancelled | sin puntos | sin medir | sin release | titulo: Title two", out.splitlines())

    def test_notes_with_invisible_fillers_are_hidden_chars_too(self):
        self.fixture()
        for code_point in (0x3164, 0x115F, 0x1160, 0xFFA0, 0x2800, 0x17B4, 0x17B5):
            with self.subTest(code=hex(code_point)):
                self.put_history(history_text(notes="- bad" + chr(code_point) + "text"))
                code, out, err = self.preview()
                self.assertEqual(code, 0, out + err)
                self.assertIn("| Notas de la release 1.1.0: con caracteres ocultos", out.splitlines())
                self.assertNotIn("bad", out)

    def test_history_absent_unreadable_hidden_and_big_notes_are_states_not_errors(self):
        self.fixture(history=False)
        code, out, err = self.preview()
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn("| Notas de la release 1.1.0: ausentes", out.splitlines())
        self.put_history(history_text(notes="- bad " + chr(0x202E) + " text"))
        code, out, err = self.preview()
        self.assertEqual(code, 0, out)
        self.assertIn("| Notas de la release 1.1.0: con caracteres ocultos", out.splitlines())
        self.assertNotIn("bad", out)
        self.put_history(history_text(notes="n" * (sl_cli.RELEASE_NOTES_BODY_MAX + 1)))
        code, out, err = self.preview()
        self.assertEqual(code, 0, out)
        self.assertIn("| Notas de la release 1.1.0: demasiado grandes", out.splitlines())
        with open(self.history, "wb") as f:
            f.write(b"\xff\xfe## [1.1.0]")
        code, out, err = self.preview()
        self.assertEqual(code, 0, out)
        self.assertIn("| Notas de la release 1.1.0: HISTORY.md no se pudo leer", out.splitlines())
        self.put_history("# Historial\n\n## [1.0.0] - 2026-11-01\n\n- old\n")
        code, out, err = self.preview()
        self.assertIn("| Notas de la release 1.1.0: ausentes", out.splitlines())

    def test_the_grammar_is_exit_2_before_reading_anything(self):
        self.fixture()
        for args in (("preview", "c01"), ("preview", "--confirm", "0" * 12), ("preview", "c01", "--confirm", "0" * 12),
                     ("previews",), ("preview", "admit")):
            with self.subTest(args=args):
                before = self.snap()
                code, out, err = self.bcli(*args)
                self.assertEqual(code, 2, (out, err))
                self.assertEqual(self.rows(out), [])
                self.assertEqual(self.snap(), before)

    def test_the_launcher_accepts_the_form_without_changes(self):
        self.assertTrue(tl.L.args_valid(["backlog", "preview"]))
        self.assertFalse(tl.L.args_valid(["backlog", "preview", "--target", "x"]))
        # c05, T5: `board` ya esta en el lanzador
        self.assertEqual(tl.L.SUBCOMMANDS, tuple(sl_cli.COMMANDS))


class NoWrite(PBase):
    def test_no_write_no_process_event_and_the_tree_is_identical(self):
        self.fixture()
        before = self.snap()
        code, out, events = self.baudit(["preview"])
        self.assertEqual(code, 0, out)
        self.assertIn("Fin de la vista previa", out)
        self.assertEqual(events, [])
        self.assertEqual(self.snap(), before)

    def test_the_refusals_also_produce_no_event(self):
        for args in (["preview", "c01"], ["preview", "--confirm", "0" * 12]):
            with self.subTest(args=args):
                code, out, events = self.baudit(args)
                self.assertEqual((code, events), (2, []))
        code, out, events = self.baudit(["preview"])   # sin product.json
        self.assertEqual((code, events), (1, []))


class NoNetwork(PBase):
    def test_no_network_event(self):
        self.fixture()
        code, out, events = self.run_audited(SCRIPT, ["preview"], NET_WRAPPER)
        self.assertEqual(code, 0, out)
        self.assertEqual(events, [])

    def test_the_board_without_argument_has_no_event_either(self):
        self.fixture()
        code, out, events = self.run_audited(SCRIPT, [], NET_WRAPPER)
        self.assertEqual((code, events), (0, []), out)

    def test_mutation_control_the_hook_sees_name_lookups_and_datagrams(self):
        self.fixture()
        code, out, events = self.mutated_run("    import socket\n    try:\n        socket.gethostbyname(\"localhost\")\n"
                                             "        socket.gethostbyaddr(\"127.0.0.1\")\n"
                                             "        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)\n"
                                             "        s.sendto(b\"x\", (\"127.0.0.1\", 9))\n"
                                             "        s.sendmsg([b\"x\"], [], 0, (\"127.0.0.1\", 9))\n"
                                             "    except (OSError, AttributeError):\n        pass\n")
        self.assertEqual(code, 0, out)
        names = [e[0] for e in events]
        import socket
        for name in ("socket.gethostbyname", "socket.gethostbyaddr", "socket.sendto"):
            self.assertIn(name, names, events)
        if hasattr(socket.socket, "sendmsg"):   # Windows no tiene sendmsg
            self.assertIn("socket.sendmsg", names, events)

    def mutated_run(self, mutant):
        copy = os.path.join(self.tmp, "tools_copy2")
        os.makedirs(copy)
        for name in os.listdir(TOOLS):
            if name.endswith(".py"):
                shutil.copyfile(os.path.join(TOOLS, name), os.path.join(copy, name))
        path = os.path.join(copy, "sl_cli.py")
        with open(path, "rb") as f:
            text = f.read().decode("utf-8").replace("\r\n", "\n")
        anchor = '    lines = []\n    blocks = []\n    seen = []\n'
        self.assertEqual(text.count(anchor), 1)
        with open(path, "wb") as f:
            f.write(text.replace(anchor, mutant + anchor).encode("utf-8"))
        return self.run_audited(path, ["preview"], NET_WRAPPER)

    def test_mutation_control_the_hook_sees_a_real_network_event(self):
        """Una copia de tools/ cuyo `backlog preview` intenta una conexion a 127.0.0.1: el hook debe registrarla."""
        self.fixture()
        code, out, events = self.mutated_run("    import socket\n    try:\n        socket.create_connection((\"127.0.0.1\", 9), timeout=1)\n"
                                             "    except OSError:\n        pass\n")
        self.assertEqual(code, 0, out)
        names = [e[0] for e in events]
        self.assertIn("socket.connect", names, events)
        self.assertIn("socket.getaddrinfo", names, events)


if __name__ == "__main__":
    unittest.main()
