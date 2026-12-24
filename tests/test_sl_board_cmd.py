"""Pruebas de `sl_cli board` y `board init` (tarjeta c05, T3; solo biblioteca estandar).

Cubren la salida exacta de `board` en cada caso (sin tablero, sin credenciales, forma invalida, vista previa recortada, notas con un
problema), que `backlog preview` no cambia, el alta en dos pasos, que ninguna salida contiene una credencial (se generan con
secrets.token_hex, nunca un literal), que `board` e `init` no producen eventos de red ni de proceso, que los otros subcomandos no
cargan `sl_trello` y que `_child_env()` no lleva las variables de Trello. El archivo es ASCII y no lleva ningun nombre de agente
como literal (esta en PARAMETRIZED de tests/test_rename.py).
"""

import io
import contextlib
import json
import os
import re
import secrets
import subprocess
import sys
import types
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
sys.path.insert(0, HERE)
sys.path.insert(0, TOOLS)

import sl_cli  # noqa: E402
import sl_boardmap as bm  # noqa: E402
import test_sl_board_cli as tbc  # noqa: E402
import test_sl_cli as tc  # noqa: E402

LIST_ID = "a" * 24
OTHER_LIST = "b" * 24
HASH_RE = re.compile(r"Huella de la lectura: ([0-9a-f]{12})\Z")
INIT_RE = re.compile(r"Huella del alta del tablero: ([0-9a-f]{12})\.")
ENV_NAMES = ("SYNCLAYER_TRELLO_KEY", "SYNCLAYER_TRELLO_TOKEN")
SAVED_LINE = "Guardado: docs/product/board-map.json"


def creds():
    return {ENV_NAMES[0]: secrets.token_hex(16), ENV_NAMES[1]: secrets.token_hex(32)}


class CBase(tbc.PBase):
    def bd(self, *args, env=None):
        return tc.run(["--target", self.target, "--cwd", self.proj, "board"] + list(args), cwd=self.work, home=self.home,
                      env_extra=env)

    def board_path(self):
        return os.path.join(self.area, "board.json")

    def put_board(self, list_id=LIST_ID):
        with open(self.board_path(), "wb") as f:
            f.write(bm.serialize_board({"schema": 1, "list": list_id}).encode("ascii"))

    def tail_of(self, out, preview=None):
        """Comprueba el ORDEN COMPLETO de la salida de `board` sin argumento: Alcance, las cuatro lineas de estado, la vista previa
        de `backlog preview` entera (aviso, filas, notas, cierre y, si lo hay, el recorte: byte a byte) y devuelve lo que sigue (la huella o
        los motivos). `preview` se calcula antes si no se da."""
        prev = (preview if preview is not None else self.preview()[1]).splitlines()
        lines = out.splitlines()
        self.assertEqual(lines[0], prev[0])
        count = len([l for l in prev if re.match(r"\| c\d+ \| ", l)])
        self.assertEqual(lines[1:4], sl_cli._board_preview_summary_lines(count))
        self.assertEqual(lines[2], "- La vista previa tiene %d %s." % (count, "tarjeta" if count == 1 else "tarjetas"))
        self.assertEqual(lines[3], sl_cli.BOARD_PREVIEW_NOT_READ)
        for index, start in ((4, "Rama de integracion: "), (5, "Tablero: "), (6, "Mapa: "), (7, "Credenciales de Trello: ")):
            self.assertTrue(lines[index].startswith(start), lines[index])
        self.assertEqual(lines[8:8 + len(prev) - 1], prev[1:])
        return lines[8 + len(prev) - 1:]

    def assert_no_leak(self, values, text):
        """Ni el valor entero ni ninguna subcadena de 8 caracteres, ni los primeros ni los ultimos 6, aparecen en `text`."""
        for value in values:
            self.assertNotIn(value, text)
            for i in range(len(value) - 7):
                self.assertNotIn(value[i:i + 8], text)
            self.assertNotIn(value[:6], text)
            self.assertNotIn(value[-6:], text)

    def two_releases(self):
        """El fixture con una segunda release (1.0.0, NO la ultima) referida por la tarjeta c02."""
        state = self.fixture()
        slug = tbc.MARKS["slug"]
        e = dict(state["cards"]["c01"], slug=slug + "-b", id="s1-c02-" + slug + "-b", release="1.0.0")
        state["cards"]["c02"] = e
        state["releases"] = [{"version": "1.0.0", "date": "2026-11-01", "cards": ["c02"]},
                             {"version": "1.1.0", "date": "2026-12-01", "cards": ["c01"]}]
        self.assertEqual(tbc.sp.validate_state(state), [])
        self.put_state(state)
        self.put_card("c02", e["slug"], title="Title two", priority=tbc.MARKS["priority"],
                      body=["## Description", tbc.MARKS["body"], "", "## Acceptance criteria", "- [ ] " + tbc.MARKS["criteria"]],
                      status="Done", branch="card/" + e["id"])
        return state

    def put_map(self, text=None):
        path = os.path.join(self.area, "board-map.json")
        with open(path, "wb") as f:
            f.write((text if text is not None else bm.serialize_map(bm.empty_map())).encode("ascii"))


class Status(CBase):
    def test_no_board_says_so_and_gives_no_hash(self):
        self.fixture()
        code, out, err = self.bd(env=creds())
        self.assertEqual((code, err), (0, ""), out)
        lines = out.splitlines()
        self.assertEqual(lines[0], "Alcance: proyecto " + self.proj)
        self.assertEqual(lines[5:8], ["Tablero: sin configurar", "Mapa: sin mapa", "Credenciales de Trello: definidas"])
        self.assertEqual(self.tail_of(out), [sl_cli.MSG_BOARD_NO_TOKEN_NOBOARD])

    def test_no_credentials_gives_no_hash(self):
        self.fixture()
        self.put_board()
        env = {name: "" for name in ENV_NAMES}
        code, out, err = self.bd(env=env)
        self.assertEqual((code, err), (0, ""), out)
        lines = out.splitlines()
        self.assertEqual(lines[5:8], ["Tablero: lista " + LIST_ID, "Mapa: sin mapa", "Credenciales de Trello: no definidas"])
        self.assertEqual(self.tail_of(out), [sl_cli.MSG_BOARD_NO_TOKEN_CREDS % "no definidas"])

    def test_bad_form_credentials_give_no_hash_and_are_not_echoed(self):
        self.fixture()
        self.put_board()
        bad = {ENV_NAMES[0]: "!" + secrets.token_hex(12), ENV_NAMES[1]: secrets.token_hex(16)}
        code, out, err = self.bd(env=bad)
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn("Credenciales de Trello: con forma no valida", out.splitlines())
        self.assertEqual(self.tail_of(out), [sl_cli.MSG_BOARD_NO_TOKEN_CREDS % "con forma no valida"])
        self.assert_no_leak(bad.values(), out + err)

    def test_everything_ready_gives_a_hash_that_changes_with_the_rows(self):
        self.fixture()
        self.put_board()
        values = creds()
        code, out, err = self.bd(env=values)
        self.assertEqual((code, err), (0, ""), out)
        found = [HASH_RE.fullmatch(l) for l in out.splitlines()]
        found = [m.group(1) for m in found if m]
        self.assertEqual(len(found), 1, out)
        tail = self.tail_of(out)
        self.assertEqual(len(tail), 1)
        self.assertEqual(HASH_RE.fullmatch(tail[0]).group(1), found[0])
        self.assert_no_leak(values.values(), out + err)
        again = self.bd(env=values)[1]
        self.assertEqual(out, again)
        self.fixture(titles={"c01": "Other title", "c02": "Title two", "c03": "Title three"})
        changed = [HASH_RE.fullmatch(l) for l in self.bd(env=values)[1].splitlines()]
        changed = [m.group(1) for m in changed if m]
        self.assertEqual(len(changed), 1)
        self.assertNotEqual(changed[0], found[0])

    def test_the_hash_changes_when_only_the_notes_body_changes(self):
        """Hallazgo 2: la huella ata el CUERPO de las notas; si solo cambia ese texto de HISTORY.md, la huella es otra (mutante:
        `_rows_digest` sobre filas con release=None no la veria)."""
        self.fixture()
        self.put_board()
        values = creds()
        first = [l for l in self.bd(env=values)[1].splitlines() if l.startswith("Huella")]
        self.put_history(tbc.history_text(notes="- a different shipped note"))
        second = [l for l in self.bd(env=values)[1].splitlines() if l.startswith("Huella")]
        self.assertEqual((len(first), len(second)), (1, 1))
        self.assertNotEqual(first, second)
        self.put_history(tbc.history_text())
        self.assertEqual([l for l in self.bd(env=values)[1].splitlines() if l.startswith("Huella")], first)

    def test_the_hash_changes_with_the_list(self):
        self.fixture()
        values = creds()
        self.put_board(LIST_ID)
        first = [l for l in self.bd(env=values)[1].splitlines() if l.startswith("Huella")]
        self.put_board(OTHER_LIST)
        second = [l for l in self.bd(env=values)[1].splitlines() if l.startswith("Huella")]
        self.assertEqual((len(first), len(second)), (1, 1))
        self.assertNotEqual(first, second)

    def test_a_cut_preview_gives_no_hash(self):
        self.fixture()
        self.put_board()
        self.put_history(tbc.history_text(notes="\n".join("- " + "n" * 80 for _ in range(500))))
        code, out, err = self.bd(env=creds())
        self.assertEqual((code, err), (0, ""), out)
        lines = out.splitlines()
        tail = self.tail_of(out)
        self.assertEqual(tail, [sl_cli.MSG_BOARD_NO_TOKEN_CUT])
        cut = [l for l in lines if l.startswith("Vista previa recortada:")]   # el aviso de recorte de la vista previa va dentro, antes de la cola
        self.assertEqual(len(cut), 1, out)
        self.assertLess(lines.index(cut[0]), len(lines) - 1)

    def test_notes_with_a_problem_give_no_hash(self):
        self.fixture()
        self.put_board()
        text = tbc.history_text(extra="## [9.9\n")
        self.put_history(text)
        code, out, err = self.bd(env=creds())
        self.assertEqual((code, err), (0, ""), out)
        tail = self.tail_of(out)
        self.assertTrue(tail and all(l.startswith("Sin huella de lectura: las notas de la release") for l in tail), out)

    def test_a_notes_problem_of_a_release_that_is_not_the_last_gives_no_hash(self):
        """Hallazgo 5: un problema de las notas propio de una version que NO es la ultima (aqui la fecha del titulo de la 1.0.0) bloquea
        la huella; con la fecha buena (control) hay huella."""
        self.two_releases()
        self.put_board()
        self.put_history(tbc.history_text())
        control = self.tail_of(self.bd(env=creds())[1])
        self.assertEqual(len(control), 1, control)
        self.assertTrue(HASH_RE.fullmatch(control[0]), control)
        self.put_history(tbc.history_text().replace("## [1.0.0] - 2026-11-01", "## [1.0.0] - 2026-13-45"))
        code, out, err = self.bd(env=creds())
        self.assertEqual((code, err), (0, ""), out)
        tail = self.tail_of(out)
        self.assertEqual(len(tail), 1, out)
        self.assertTrue(tail[0].startswith("Sin huella de lectura: las notas de la release 1.0.0 no estan listas"), tail)

    def test_an_unavailable_trello_module_has_its_own_message(self):
        """Hallazgo 9: con `unavailable` el motivo NO es el de las variables de entorno."""
        self.fixture()
        self.put_board()
        buf = io.StringIO()
        with mock.patch.object(sl_cli, "_board_credentials", return_value=("unavailable", None)), contextlib.redirect_stdout(buf):
            self.assertEqual(sl_cli._board_status(self.proj), 0)
        lines = buf.getvalue().splitlines()
        self.assertIn(sl_cli.MSG_BOARD_NO_TOKEN_UNAVAILABLE, lines)
        self.assertNotIn(sl_cli.MSG_BOARD_NO_TOKEN_CREDS % sl_cli.BOARD_CREDENTIAL_STATES["unavailable"], lines)
        self.assertFalse([l for l in lines if "variables de entorno" in l])
        self.assertFalse([l for l in lines if l.startswith("Huella")])

    def test_garbage_in_board_json_or_the_map_is_exit_1_without_a_preview(self):
        self.fixture()
        for which in ("board", "map"):
            with self.subTest(which=which):
                if which == "board":
                    with open(self.board_path(), "wb") as f:
                        f.write(b"{nonsense")
                else:
                    self.put_board()
                    self.put_map("{nonsense")
                code, out, err = self.bd(env=creds())
                self.assertEqual(code, 1, out)
                self.assertEqual(self.rows(out), [])
                self.assertTrue(err.strip(), err)

    def test_no_product_json_is_exit_1(self):
        code, out, err = self.bd(env=creds())
        self.assertEqual(code, 1, out)

    def test_the_preview_part_is_the_backlog_preview_byte_for_byte(self):
        self.fixture()
        self.put_board()
        before = self.preview()
        code, out, err = self.bd(env=creds())
        self.assertEqual(code, 0, err)
        rows = [l for l in out.splitlines() if l.startswith("| ")]
        self.assertEqual(rows, [l for l in before[1].splitlines() if l.startswith("| ")])
        # entera: aviso, filas, notas y cierre, byte a byte y en orden
        self.tail_of(out, before[1])
        self.assertTrue(any(l.startswith("Fin de la vista previa: ") for l in out.splitlines()))
        self.assertTrue(any(l.startswith("Aviso:") for l in out.splitlines()))
        self.assertEqual(self.preview(), before)

    def test_a_cut_preview_is_byte_for_byte_the_backlog_preview_with_its_cut_lines(self):
        self.fixture()
        self.put_board()
        self.put_history(tbc.history_text(notes="\n".join("- " + "n" * 80 for _ in range(500))))
        before = self.preview()
        self.assertTrue(any(l.startswith("Vista previa recortada:") for l in before[1].splitlines()), before[1])
        code, out, err = self.bd(env=creds())
        self.assertEqual(code, 0, err)
        self.tail_of(out, before[1])

class Init(CBase):
    def test_the_two_steps_write_board_json_once(self):
        self.fixture()
        before = self.snapshot()
        code, out, err = self.bd("init", LIST_ID)
        self.assertEqual((code, err), (0, ""), out)
        self.assertEqual(self.snapshot(), before)
        found = INIT_RE.findall(out)
        self.assertEqual(len(found), 1, out)
        code, out2, err = self.bd("init", LIST_ID, "--confirm", found[0])
        self.assertEqual((code, err), (0, ""), out2)
        self.assertIn("Guardado: docs/product/board.json", out2.splitlines())
        self.assertIn(sl_cli.MSG_BOARD_SAVED_NOTE, out2.splitlines())
        with open(self.board_path(), "rb") as f:
            self.assertEqual(f.read(), ('{\n "list": "%s",\n "schema": 1\n}\n' % LIST_ID).encode("ascii"))
        code, out3, err3 = self.bd("init", LIST_ID)
        self.assertEqual(code, 1)
        self.assertEqual(err3.strip(), sl_cli.MSG_BOARD_INIT_EXISTS)

    def test_a_false_hash_writes_nothing(self):
        self.fixture()
        before = self.snapshot()
        code, out, err = self.bd("init", LIST_ID, "--confirm", "0" * 12)
        self.assertEqual(code, 1, out)
        self.assertEqual(err.strip(), sl_cli.MSG_BOARD_INIT_CHANGED)
        self.assertEqual(self.snapshot(), before)

    def test_the_hash_of_another_list_does_not_confirm(self):
        self.fixture()
        token = INIT_RE.findall(self.bd("init", OTHER_LIST)[1])[0]
        before = self.snapshot()
        code, out, err = self.bd("init", LIST_ID, "--confirm", token)
        self.assertEqual(code, 1)
        self.assertEqual(self.snapshot(), before)

    def test_the_hash_of_the_read_does_not_confirm_an_init(self):
        self.fixture()
        self.put_board()
        read = HASH_RE.fullmatch([l for l in self.bd(env=creds())[1].splitlines() if l.startswith("Huella")][0])
        os.remove(self.board_path())
        before = self.snapshot()
        code, out, err = self.bd("init", LIST_ID, "--confirm", read.group(1))
        self.assertEqual(code, 1)
        self.assertEqual(self.snapshot(), before)

    def test_the_map_etag_is_part_of_the_init_hash(self):
        self.fixture()
        none = INIT_RE.findall(self.bd("init", LIST_ID)[1])[0]
        self.put_map()
        with_map = INIT_RE.findall(self.bd("init", LIST_ID)[1])[0]
        self.assertNotEqual(none, with_map)
        self.put_map(bm.serialize_map({"schema": 1, "cards": {"c01": "c" * 24}}))
        other_map = INIT_RE.findall(self.bd("init", LIST_ID)[1])[0]
        self.assertNotEqual(with_map, other_map)
        before = self.snapshot()
        code, out, err = self.bd("init", LIST_ID, "--confirm", with_map)   # la huella con el mapa anterior ya no vale
        self.assertEqual((code, err.strip()), (1, sl_cli.MSG_BOARD_INIT_CHANGED), out)
        self.assertEqual(self.snapshot(), before)

    def test_a_hash_of_another_domain_over_the_same_data_does_not_confirm_init(self):
        self.fixture()
        shown = INIT_RE.findall(self.bd("init", LIST_ID)[1])[0]
        root = os.path.normcase(self.proj)
        args = (root, LIST_ID, sl_cli.sl_product.ETAG_ABSENT, sl_cli.sl_product.ETAG_ABSENT)
        self.assertEqual(sl_cli._digest("board-init", *args)[:12], shown)   # la receta de la huella
        faked = sl_cli._digest("board-read", *args)[:12]
        self.assertNotEqual(faked, shown)
        before = self.snapshot()
        code, out, err = self.bd("init", LIST_ID, "--confirm", faked)
        self.assertEqual((code, err.strip()), (1, sl_cli.MSG_BOARD_INIT_CHANGED), out)
        self.assertEqual(self.snapshot(), before)

    def test_an_existing_board_json_is_rejected_and_not_touched(self):
        self.fixture()
        self.put_board(OTHER_LIST)
        before = self.snapshot()
        for args in (("init", LIST_ID), ("init", LIST_ID, "--confirm", "0" * 12)):
            code, out, err = self.bd(*args)
            self.assertEqual((code, err.strip()), (1, sl_cli.MSG_BOARD_INIT_EXISTS), out)
        self.assertEqual(self.snapshot(), before)

    def test_a_bad_list_is_exit_2_before_reading(self):
        """Con un proyecto real y archivos de tablero con basura: si algo se leyera daria exit 1; sale 2, no cambia nada y no repite el valor."""
        self.fixture()
        with open(self.board_path(), "wb") as f:
            f.write(b"{nonsense")
        self.put_map("{nonsense")
        before = self.snapshot()
        for bad in ("zz", "A" * 24, "a" * 23, "a" * 25, "-" + "a" * 23, "b" * 20 + "ZZZZ", "g" * 24):
            for form in (("init", bad), ("init", bad, "--confirm", "0" * 12)):
                with self.subTest(bad=bad, form=form):
                    code, out, err = self.bd(*form)
                    self.assertEqual(code, 2, (out, err))
                    self.assertNotIn(bad, out + err)
                    self.assertEqual(self.snapshot(), before)

    def test_init_needs_a_list_and_confirm_only_goes_with_init(self):
        self.fixture()
        self.assertEqual(self.bd("init")[0], 2)
        self.assertEqual(self.bd("--confirm", "0" * 12)[0], 2)
        self.assertEqual(self.bd("read", LIST_ID)[0], 2)


class PlanLines(unittest.TestCase):
    def plan(self, warnings):
        return {"actions": [], "problems": [], "warnings": warnings, "unchanged": [], "blocked": False}

    def test_an_archived_orphan_is_replaced_by_its_own_text(self):
        lines = sl_cli._board_plan_lines(self.plan([("orphan", "c03"), ("orphan", "c07")]), ["c03"])
        joined = "\n".join(lines)
        self.assertIn(sl_cli.MSG_BOARD_ARCHIVED % ("c03", "c03"), lines)
        self.assertNotIn("c03 esta en el mapa", joined)
        self.assertIn("c07", joined)

    def test_without_archived_keys_it_is_describe(self):
        plan = self.plan([("orphan", "c07")])
        self.assertEqual(sl_cli._board_plan_lines(plan, []), bm.describe(plan))

    def test_it_does_not_change_the_plan(self):
        plan = self.plan([("orphan", "c03")])
        before = json.dumps(plan, sort_keys=True)
        sl_cli._board_plan_lines(plan, ["c03"])
        self.assertEqual(json.dumps(plan, sort_keys=True), before)

    def test_only_valid_keys_are_listed(self):
        lines = sl_cli._board_plan_lines(self.plan([]), ["zz", "c03"])
        self.assertEqual([l for l in lines if "archivada" in l], [sl_cli.MSG_BOARD_ARCHIVED % ("c03", "c03")])


class ArchivedWarningText(unittest.TestCase):
    def line(self, key):
        return sl_cli.MSG_BOARD_ARCHIVED % (key, key)

    def test_it_says_how_to_resolve_it_with_the_same_key_twice(self):
        line = self.line("c07")
        self.assertTrue(line.startswith("Aviso: c07 esta archivada en Trello: se salta"), line)
        for phrase in ("desarchiva", "la borra en Trello", "/sl-board unmap c07"):
            self.assertIn(phrase, line)
        self.assertEqual(line.count("c07"), 2, line)
        self.assertEqual(sl_cli.MSG_BOARD_ARCHIVED.count("%s"), 2)
        line.encode("ascii")

    def test_the_key_of_each_line_is_its_own(self):
        lines = sl_cli._board_plan_lines(
            {"actions": [], "problems": [], "warnings": [], "unchanged": [], "blocked": False}, ["c03", "c12"])
        got = [l for l in lines if "archivada" in l]
        self.assertEqual(got, [self.line("c03"), self.line("c12")])
        self.assertIn("/sl-board unmap c12", got[1])
        self.assertNotIn("c03", got[1])

    def test_mutant_one_key_only_is_caught(self):
        def passes(msg):
            # same checks as test_it_says_how_to_resolve_it_with_the_same_key_twice
            if msg.count("%s") != 2:
                return False
            return "/sl-board unmap c07" in (msg % ("c07", "c07"))

        self.assertTrue(passes(sl_cli.MSG_BOARD_ARCHIVED))
        for mutant in (sl_cli.MSG_BOARD_ARCHIVED.replace("unmap %s", "unmap cNN"),
                       sl_cli.MSG_BOARD_ARCHIVED.replace("unmap %s", "unmap")):
            self.assertNotEqual(mutant, sl_cli.MSG_BOARD_ARCHIVED)
            self.assertFalse(passes(mutant), mutant)


class NoNetwork(CBase):
    def run_wrapped(self, args, env):
        wrapper = os.path.join(self.tmp, "net_wrapper.py")
        tc.write(wrapper, tbc.NET_WRAPPER)
        full = dict(os.environ)
        full.update(env)
        full["HOME"] = self.home
        full["USERPROFILE"] = self.home
        argv = ["--target", self.target, "--cwd", self.proj] + list(args)
        proc = subprocess.run([sys.executable, "-I", "-B", wrapper, tc.SCRIPT] + argv, cwd=self.work, env=full,
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120)
        lines = proc.stderr.decode("utf-8").splitlines()
        marks = [l for l in lines if l.startswith(tc.AUDIT_MARK)]
        self.assertEqual(len(marks), 1, lines)
        return proc.returncode, proc.stdout.decode("utf-8"), json.loads(marks[0][len(tc.AUDIT_MARK):])

    def test_board_and_init_produce_no_network_or_process_events(self):
        self.fixture()
        values = creds()
        forms = [["board"], ["board", "init", LIST_ID], ["board", "init", LIST_ID, "--confirm", "0" * 12]]
        self.put_board()
        forms.append(["board", "read", "--confirm", "0" * 12])
        forms.append(["board", "check", "--confirm", "0" * 12])   # T6: una huella falsa no abre red
        for args in forms:
            with self.subTest(args=args):
                code, out, events = self.run_wrapped(args, values)
                self.assertIn(code, (0, 1), out)
                text = json.dumps(events)
                for word in ("socket", "urllib", "http.client", "subprocess", "os.system", "os.exec", "os.spawn", "ctypes"):
                    self.assertNotIn(word, text)
                self.assert_no_leak(values.values(), out + text)

    def test_the_hook_does_see_the_network(self):
        """Control: el mismo hook marca un socket abierto por un script de prueba."""
        probe = os.path.join(self.tmp, "probe.py")
        tc.write(probe, "import socket\ntry:\n    socket.getaddrinfo('localhost', 1)\nexcept OSError:\n    pass\n")
        wrapper = os.path.join(self.tmp, "net_wrapper2.py")
        tc.write(wrapper, tbc.NET_WRAPPER)
        proc = subprocess.run([sys.executable, "-I", "-B", wrapper, probe], cwd=self.work, stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120)
        marks = [l for l in proc.stderr.decode("utf-8").splitlines() if l.startswith(tc.AUDIT_MARK)]
        self.assertEqual(len(marks), 1, proc.stderr)
        self.assertIn("socket", json.dumps(json.loads(marks[0][len(tc.AUDIT_MARK):])))


class OtherFormsDoNotLoadTrello(CBase):
    def test_status_backlog_sprint_and_release_never_import_the_module(self):
        self.fixture()
        # el hook de eventos de red (el de NET_WRAPPER: socket.*, urllib, http.client) se instala ANTES de correr sl_cli y el resultado
        # (el codigo de salida y los eventos de red) sale por stderr
        code = ("import sys, runpy, json\n"
                "sys.argv = ['sl_cli.py'] + sys.argv[1:]\n"
                "net = []\n"
                "def hook(event, args):\n"
                "    if event.startswith(('socket.', 'urllib.', 'http.client.')):\n"
                "        net.append(event)\n"
                "sys.addaudithook(hook)\n"
                "status = 'none'\n"
                "try:\n"
                "    runpy.run_path(%r, run_name='__main__')\n"
                "except SystemExit as exc:\n"
                "    status = exc.code\n"
                "print('EXIT=' + str(status), file=sys.stderr)\n"
                "print('NET=' + json.dumps(net), file=sys.stderr)\n"
                "print('LOADED=' + str('sl_trello' in sys.modules), file=sys.stderr)\n")
        wrapper = os.path.join(self.tmp, "mods_wrapper.py")
        tc.write(wrapper, code % tc.SCRIPT)
        env = dict(os.environ)
        env.update(creds())
        env["HOME"] = env["USERPROFILE"] = self.home
        for sub in (["status"], ["backlog"], ["backlog", "preview"], ["sprint"], ["release"]):
            with self.subTest(sub=sub):
                argv = ["--target", self.target, "--cwd", self.proj] + sub
                proc = subprocess.run([sys.executable, "-I", "-B", wrapper] + argv, cwd=self.work, env=env,
                                      stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120)
                err = proc.stderr.decode("utf-8")
                self.assertIn("LOADED=False", err)
                self.assertIn("EXIT=0", err.splitlines())   # cada subcomando sale 0 con el fixture
                self.assertIn("NET=[]", err.splitlines())    # y no abre ninguna conexion ni resuelve ningun nombre

    def test_the_network_hook_of_that_check_does_see_a_socket(self):
        """Control: el mismo hook marca un getaddrinfo (si no, `NET=[]` no probaria nada)."""
        probe = os.path.join(self.tmp, "probe_net.py")
        tc.write(probe, "import socket, sys\nnet = []\n"
                        "sys.addaudithook(lambda e, a: net.append(e) if e.startswith('socket.') else None)\n"
                        "try:\n    socket.getaddrinfo('localhost', 1)\nexcept OSError:\n    pass\nprint(net)\n")
        proc = subprocess.run([sys.executable, "-I", "-B", probe], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, timeout=120)
        self.assertIn("socket.getaddrinfo", proc.stdout.decode("utf-8"))

    def test_board_does_load_it_only_for_the_credentials(self):
        self.fixture()
        code = ("import sys, runpy\n"
                "sys.argv = ['sl_cli.py'] + sys.argv[1:]\n"
                "try:\n"
                "    runpy.run_path(%r, run_name='__main__')\n"
                "except SystemExit:\n"
                "    pass\n"
                "print('LOADED=' + str('sl_trello' in sys.modules), file=sys.stderr)\n")
        wrapper = os.path.join(self.tmp, "mods_wrapper2.py")
        tc.write(wrapper, code % tc.SCRIPT)
        env = dict(os.environ)
        env["HOME"] = env["USERPROFILE"] = self.home
        proc = subprocess.run([sys.executable, "-I", "-B", wrapper, "--target", self.target, "--cwd", self.proj, "board"],
                              cwd=self.work, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              timeout=120)
        self.assertIn("LOADED=True", proc.stderr.decode("utf-8"))


class ChildEnvironment(unittest.TestCase):
    def test_child_env_never_carries_the_trello_variables(self):
        values = creds()
        with mock.patch.dict(os.environ, values):
            env = sl_cli._child_env()
        for name in ENV_NAMES:
            self.assertNotIn(name, env)
        for value in values.values():
            self.assertNotIn(value, json.dumps(env))

    def test_the_names_are_tied_to_the_engine(self):
        import sl_trello
        self.assertEqual(sl_cli.BOARD_ENV_NAMES, (sl_trello.ENV_KEY, sl_trello.ENV_TOKEN))


class T5Messages(CBase):
    """Tarjeta T5 de los hallazgos de la prueba real: aviso de marcador duplicado y clave y estado HTTP en los fallos. Usa en proceso
    los ayudantes de test_sl_board_engine (import diferido: ese modulo importa a este). ACOPLAMIENTO: presta a `self`, con MethodType, metodos de
    test_sl_board_engine.EBase (run_board, token, read, write, map_path, map_cards, create), que solo usan los atributos que setUp fija
    aqui (fake, clock, values, outputs, proj, target, home, area); si EBase cambia de atributos, esta clase se rompe a proposito."""

    def setUp(self):
        super().setUp()
        import test_sl_board_engine as eng
        import test_sl_trello as ttl
        self.eng = eng
        self.fixture()
        self.put_board(eng.LIST_A)
        self.fake = ttl.FakeTrello(eng.LIST_A)
        self.clock = ttl.Clock()
        self.values = creds()
        self.outputs = []
        for name in ("run_board", "token", "read", "write", "map_path", "map_cards", "create"):
            setattr(self, name, types.MethodType(getattr(eng.EBase, name), self))

    def explain(self, reason):
        return "texto de " + reason

    def line(self, **kw):
        out = {"code": 1, "reason": "status", "key": None, "op": None, "failed_key": None, "http_status": None}
        out.update(kw)
        return sl_cli._board_failure_line(self.explain, out)

    def plant(self, name, desc_extra=""):
        tid = next(iter(self.fake.cards))
        self.fake.add(name, self.fake.cards[tid]["desc"] + desc_extra)

    def no_leak(self):
        self.assert_no_leak(self.values.values(), "\n".join(self.outputs))

    # -- hallazgo 1 --
    def test_a_planted_card_gives_one_warning_line_and_exit_0(self):
        self.create("c01")
        self.plant("Planted title")
        code, found, out, err = self.read()
        self.assertEqual((code, err), (0, ""), out)
        self.assertEqual(out.splitlines().count(sl_cli.MSG_BOARD_DUPLICATE % "c01"), 1, out)
        self.assertTrue(sl_cli.MSG_BOARD_DUPLICATE.startswith("Aviso: "))
        self.assertNotIn("Planted title", out)
        self.no_leak()

    def test_the_warnings_are_ordered_by_key_and_deduplicated_in_read_and_write(self):
        self.create("c01")
        self.create("c02")
        ids = list(self.fake.cards)
        d1, d2 = self.fake.cards[ids[0]]["desc"], self.fake.cards[ids[1]]["desc"]
        self.fake.add("Planted c02", d2)      # primero la de c02
        self.fake.add("Planted c01 a", d1)    # despues dos con el marcador de c01
        self.fake.add("Planted c01 b", d1)
        want = [sl_cli.MSG_BOARD_DUPLICATE % "c01", sl_cli.MSG_BOARD_DUPLICATE % "c02"]
        code, found, out, err = self.read()
        self.assertEqual(code, 0, out)
        self.assertEqual([l for l in out.splitlines() if l.startswith("Aviso: ")], want, out)
        # una escritura de c03 (sin entrada) tambien los muestra, igual
        code, out, err = self.write("c03", found["c03"][1])
        self.assertEqual((code, err), (0, ""), out)
        self.assertEqual([l for l in out.splitlines() if l.startswith("Aviso: ")], want, out)
        self.no_leak()

    def test_hostile_text_of_the_planted_card_never_reaches_the_output(self):
        self.create("c01")
        name = "EVIL\x1b[31m\u202eNAME\x00 | c99 | fake row"
        extra = "\nline\u202e\x07 | c98 | fake\nsynclayer-card: c02\n| fake row"
        self.plant(name, extra)
        code, found, out, err = self.read()
        both = out + err
        for bad in ("EVIL", "NAME", "fake", "c99", "c98", "\x1b", "\u202e", "\x00", "\x07"):
            self.assertNotIn(bad, both)
        self.assertEqual(code, 0, both)
        self.assertEqual(out.count("Aviso: "), 1, out)
        self.no_leak()

    # -- hallazgo 2 --
    def test_a_404_by_id_names_the_key_the_status_and_unmap_and_exits_1(self):
        self.create("c01")
        del self.fake.cards[next(iter(self.fake.cards))]
        code, found, out, err = self.read()
        self.assertEqual(code, 1, out)
        self.assertIn("c01", err)
        self.assertIn("estado HTTP 404", err)
        self.assertIn("/sl-board unmap c01", err)
        self.no_leak()

    def test_a_write_failure_uses_the_generic_message_with_key_and_status(self):
        self.create("c01")
        self.fake.cards[next(iter(self.fake.cards))]["desc"] += "x"
        code, found, out, err = self.read()
        self.assertEqual(found["c01"][0], "actualizar", out)
        self.fake.script["PUT"].append(("status", 500))
        code, out, err = self.write("c01", found["c01"][1])
        self.assertEqual(code, 1, out)
        self.assertIn("c01", err)
        self.assertIn("estado HTTP 500", err)
        self.assertNotIn("unmap", err)
        self.no_leak()

    def test_no_secret_in_a_failed_list_read(self):
        self.fake.script["GETLIST"].append(("status", 401))
        code, found, out, err = self.read()
        self.assertEqual(code, 1)
        self.assertIn("estado HTTP 401", err)
        self.assertNotIn("unmap", err)
        self.no_leak()

    # -- _board_failure_line, pura --
    def test_card_message_only_with_a_valid_key_and_no_op(self):
        text = self.line(failed_key="c07", http_status=404)
        self.assertEqual(text, sl_cli.MSG_BOARD_CARD_FAILED % ("c07", "estado HTTP 404", "c07"))
        self.assertIn("/sl-board unmap c07", text)
        for op in ("create", "update", "match"):
            text = self.line(failed_key="c07", http_status=500, op=op)
            self.assertNotIn("unmap", text)
            self.assertIn("c07", text)
            self.assertIn("estado HTTP 500", text)

    def test_other_reason_with_a_key_prints_its_fixed_text(self):
        text = self.line(failed_key="c07", reason="timeout")
        self.assertEqual(text, sl_cli.MSG_BOARD_CARD_FAILED % ("c07", "texto de timeout", "c07"))
        self.assertNotIn("HTTP", text)

    def test_without_a_key_the_old_message_plus_the_status(self):
        self.assertEqual(self.line(), sl_cli.MSG_BOARD_FAILED % "texto de status")
        self.assertEqual(self.line(http_status=500), sl_cli.MSG_BOARD_FAILED % "texto de status" + " (estado HTTP 500)")
        self.assertEqual(self.line(reason="timeout", http_status=500), sl_cli.MSG_BOARD_FAILED % "texto de timeout")

    def test_an_invalid_status_prints_no_number(self):
        for bad in (True, False, 99, 600, 0, -1, 404.0, "404", None, b"404", 10 ** 9):
            for kw in ({}, {"failed_key": "c07"}, {"failed_key": "c07", "op": "update"}):
                text = self.line(http_status=bad, **kw)
                self.assertNotIn("HTTP", text)

    def test_an_invalid_key_is_never_printed(self):
        for bad in ("c1", "c01\n", "C01", "x" * 40, 5, None, "c01; rm", "\u202ec01"):
            text = self.line(failed_key=bad, http_status=404)
            self.assertEqual(text, sl_cli.MSG_BOARD_FAILED % "texto de status" + " (estado HTTP 404)")

    def test_duplicate_lines_are_pure_deduplicated_ordered_and_validated(self):
        # el motor ya deduplica (conjunto); la funcion no se fia: repetidos, desorden, claves y motivos ajenos
        warnings = [("duplicate_marker", "c10"), ("duplicate_marker", "c02"), ("duplicate_marker", "c10"), ("archived", "c01"),
                    ("duplicate_marker", "c1"), ("duplicate_marker", "EVIL"), ("duplicate_marker", None)]
        self.assertEqual(sl_cli._board_duplicate_lines(warnings),
                         [sl_cli.MSG_BOARD_DUPLICATE % "c02", sl_cli.MSG_BOARD_DUPLICATE % "c10"])
        self.assertEqual(sl_cli._board_duplicate_lines([]), [])

    def test_hostile_text_in_op_key_or_reason_never_comes_out(self):
        import sl_trello
        hostile = "EVIL\x1b\u202e | c99 | fila"
        for kw in ({"op": hostile, "failed_key": "c07", "http_status": 500},
                   {"op": None, "failed_key": hostile, "http_status": 404},
                   {"op": hostile, "failed_key": None, "http_status": 404},
                   {"op": None, "failed_key": "c07", "reason": hostile},
                   {"op": None, "failed_key": None, "reason": hostile, "title": hostile}):
            out = {"code": 1, "reason": "status", "key": None, "op": None, "failed_key": None, "http_status": None}
            out.update(kw)
            text = sl_cli._board_failure_line(sl_trello.TrelloError, out)
            for bad in ("EVIL", "\x1b", "\u202e", "c99", "fila"):
                self.assertNotIn(bad, text)
        # un op hostil (no None) nunca es el mensaje de tarjeta: sin `unmap`
        out = {"code": 1, "reason": "status", "op": hostile, "failed_key": "c07", "http_status": 500}
        self.assertNotIn("unmap", sl_cli._board_failure_line(sl_trello.TrelloError, out))


UNMAP_READ_RE = re.compile(r"Huella de la lectura de la baja: ([0-9a-f]{12})\Z")
UNMAP_REMOVE_RE = re.compile(r"Huella de la baja: ([0-9a-f]{12})\. ")


class T6Unmap(CBase):
    """Hallazgo 3 de la prueba real: `board unmap CLAVE [--confirm HUELLA]`, tres pasos. Corre EN PROCESO con el FakeTrello de
    tests/test_sl_trello.py por `_BOARD_TRANSPORT`. Mismo acoplamiento que T5Messages (presta metodos de test_sl_board_engine.EBase)."""

    def setUp(self):
        super().setUp()
        import test_sl_board_engine as eng
        import test_sl_trello as ttl
        self.eng = eng
        self.fixture()
        self.put_board(eng.LIST_A)
        self.fake = ttl.FakeTrello(eng.LIST_A)
        self.clock = ttl.Clock()
        self.values = creds()
        self.outputs = []
        for name in ("run_board", "token", "read", "write", "map_path", "map_cards", "create"):
            setattr(self, name, types.MethodType(getattr(eng.EBase, name), self))

    # -- ayudantes --
    def unmap(self, key="c01", *rest, **kw):
        return self.run_board("unmap", key, *rest, **kw)

    def map_bytes(self):
        with open(self.map_path(), "rb") as f:
            return f.read()

    def step1(self, key="c01"):
        code, out, err = self.unmap(key)
        self.assertEqual((code, err), (0, ""), out)
        found = [m.group(1) for m in (UNMAP_READ_RE.fullmatch(l) for l in out.splitlines()) if m]
        self.assertEqual(len(found), 1, out)
        return found[0]

    def delete_card(self, key="c01"):
        tid = self.map_cards()[key]
        gone = self.fake.cards.pop(tid)
        return tid, gone

    def step2(self, key="c01"):
        code, out, err = self.unmap(key, "--confirm", self.step1(key))
        found = [m.group(1) for m in (UNMAP_REMOVE_RE.match(l) for l in out.splitlines()) if m]
        return code, found, out, err

    def ready(self):
        """c01 y c02 creadas y mapeadas; la tarjeta de c01 borrada en Trello. Devuelve (id de c01, la tarjeta borrada)."""
        self.create("c01")
        self.create("c02")
        return self.delete_card("c01")

    def no_leak(self):
        self.assert_no_leak(self.values.values(), "\n".join(self.outputs))

    def remove(self, key="c01"):
        code, found, out, err = self.step2(key)
        self.assertEqual(code, 0, out + err)
        return found[0]

    # -- paso 1 --
    def test_step1_prints_key_card_list_and_read_fingerprint_without_network_or_writes(self):
        self.create("c01")
        tid = self.map_cards()["c01"]
        log = len(self.fake.log)
        before = self.snapshot()
        code, out, err = self.unmap()
        self.assertEqual((code, err), (0, ""), out)
        lines = out.splitlines()
        self.assertEqual(lines[1:4], ["Clave: c01", "Tarjeta de Trello: " + tid, "Lista: " + self.eng.LIST_A])
        self.assertRegex(lines[4], UNMAP_READ_RE.pattern)
        self.assertEqual(len(lines), 5, out)
        self.assertEqual(len(self.fake.log), log)
        self.assertEqual(self.snapshot(), before)
        self.no_leak()

    def test_step1_without_board_without_key_or_without_credentials_gives_a_fixed_line_and_no_fingerprint(self):
        self.create("c01")
        cases = (
            ("c01", sl_cli.MSG_BOARD_NO_TOKEN_CREDS % "no definidas", dict(env=None)),
            ("c02", sl_cli.MSG_BOARD_UNMAP_ABSENT_KEY % "c02", {}),
        )
        for key, line, kw in cases:
            with self.subTest(key=key):
                code, out, err = self.unmap(key, **kw)
                self.assertEqual((code, err), (0, ""), out)
                self.assertIn(line, out.splitlines())
                self.assertNotRegex(out, "Huella")
                self.assertNotIn("Tarjeta de Trello", out)
        os.remove(self.board_path())
        code, out, err = self.unmap()
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn(sl_cli.MSG_BOARD_NO_TOKEN_NOBOARD, out.splitlines())
        self.assertNotRegex(out, "Huella")
        os.remove(self.map_path())
        self.put_board(self.eng.LIST_A)
        code, out, err = self.unmap()
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn(sl_cli.MSG_BOARD_UNMAP_ABSENT_KEY % "c01", out.splitlines())

    def test_an_invalid_key_is_usage_exit_2_before_reading_anything(self):
        self.create("c01")
        before = self.snapshot()
        for args in (["unmap"], ["unmap", "c1"], ["unmap", "C01"], ["unmap", "c01x"], ["unmap", self.eng.LIST_A],
                     ["unmap", "c01", "c02"], ["unmap", "c01", "--confirm", "zz"]):
            with self.subTest(args=args):
                code, out, err = self.bd(*args, env=creds())
                self.assertEqual(code, 2, (out, err))
                self.assertEqual(out, "")
        self.assertEqual(self.snapshot(), before)

    # -- paso 2 --
    def test_step2_with_a_fingerprint_of_another_domain_opens_no_connection(self):
        self.create("c01")
        log = len(self.fake.log)
        read_board = self.token()
        files = sl_cli._board_load(self.proj)
        other = sl_cli._digest("board-init", os.path.normcase(self.proj), self.eng.LIST_A, "x", "y")[:12]
        same_parts = (os.path.normcase(self.proj), files["board_etag"], files["map_etag"], self.eng.LIST_A, "c01",
                      files["map"]["cards"]["c01"])
        unmap_dom = sl_cli._digest("board-unmap", *(same_parts + ("absent",)))[:12]
        read_dom = sl_cli._digest("board-read", *same_parts)[:12]
        for fp in (read_board, other, read_dom, "0" * 12):
            with self.subTest(fp=fp):
                code, out, err = self.unmap("c01", "--confirm", fp)
                self.assertEqual(code, 1, out)
                self.assertEqual(err.strip(), sl_cli.MSG_BOARD_UNMAP_READ_CHANGED % "c01")
                self.assertEqual(len(self.fake.log), log)
        # la huella de la baja (dominio `board-unmap`) es el paso 3: no escribe si la tarjeta existe, pero SI abre la red (un probe)
        code, out, err = self.unmap("c01", "--confirm", unmap_dom)
        self.assertEqual((code, err.strip()), (1, sl_cli.MSG_BOARD_UNMAP_PRESENT % "c01"), out)
        self.assertGreater(len(self.fake.log), log)
        self.assertIn("c01", self.map_cards())

    def test_each_probe_result_gives_its_message_and_code(self):
        self.create("c01")
        tid = self.map_cards()["c01"]
        card = self.fake.cards[tid]
        # present: la tarjeta esta en la lista
        code, found, out, err = self.step2()
        self.assertEqual((code, found, err.strip()), (1, [], sl_cli.MSG_BOARD_UNMAP_PRESENT % "c01"), out)
        # archived: la lista no la devuelve y el GET por id da closed verdadero
        card["closed"] = True
        self.fake.hide_closed = True
        code, found, out, err = self.step2()
        self.assertEqual((code, found, err.strip()), (1, [], sl_cli.MSG_BOARD_UNMAP_ARCHIVED % ("c01", "c01")), out)
        self.assertIn("/sl-board unmap c01", err)
        # moved: en otra lista
        card["closed"] = False
        self.fake.hide_closed = False
        card["list"] = self.eng.LIST_B
        code, found, out, err = self.step2()
        self.assertEqual((code, found, err.strip()), (1, [], sl_cli.MSG_BOARD_UNMAP_MOVED % "c01"), out)
        # failed: 401 en la lista, 404 en la lista (no es una baja), timeout
        card["list"] = self.eng.LIST_A
        for step, kind, text in ((("status", 401), "GETLIST", "estado HTTP 401"), (("status", 404), "GETLIST", "estado HTTP 404"),
                                 (("error", "timeout"), "GETLIST", "no se completo")):
            with self.subTest(step=step):
                self.fake.script[kind].append(step)
                code, found, out, err = self.step2()
                self.assertEqual((code, found), (1, []), out)
                self.assertIn(text, err)
                self.assertNotIn("c01", err)   # un fallo de la LISTA no se atribuye a la clave (un 404 no es "tarjeta borrada")
        # failed: 500 por id (la tarjeta no esta en la lista)
        del self.fake.cards[tid]
        self.fake.script["GETCARD"].append(("status", 500))
        code, found, out, err = self.step2()
        self.assertEqual((code, found), (1, []), out)
        self.assertIn("estado HTTP 500", err)
        self.assertNotIn("/sl-board unmap", err)
        self.assertNotIn("c01", err)
        self.no_leak()

    def test_steps_2_and_3_missing_prerequisites_do_not_claim_there_is_no_fingerprint(self):
        self.ready()
        fp = self.remove()
        for confirm in (self.step1(), fp):
            with self.subTest(confirm=confirm):
                code, out, err = self.unmap("c01", "--confirm", confirm, env=None)
                self.assertEqual(code, 1, out)
                self.assertNotIn("Sin huella", err)
                self.assertTrue(err.startswith("no se hizo nada: las credenciales de Trello no definidas"), err)
                self.assertNotRegex(err, r"\b(ejecuta|define|crea)\b")

    def test_only_absent_prints_the_removal_fingerprint_and_step2_never_writes(self):
        self.ready()
        writes = len(self.fake.writes())
        before = self.snapshot()
        code, found, out, err = self.step2()
        self.assertEqual((code, err), (0, ""), out)
        self.assertEqual(len(found), 1, out)
        self.assertIn(sl_cli.MSG_BOARD_UNMAP_EFFECT % "c01", out.splitlines())
        self.assertIn("decision del usuario", out)
        self.assertEqual(len(self.fake.writes()), writes)
        self.assertEqual(self.snapshot(), before)
        self.assertNotIn("Guardado", out)
        self.no_leak()

    # -- paso 3 --
    def test_step3_removes_only_the_key_and_leaves_the_rest_canonical(self):
        self.ready()
        keep = self.map_cards()["c02"]
        writes = len(self.fake.writes())
        fp = self.remove()
        code, out, err = self.unmap("c01", "--confirm", fp)
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn(SAVED_LINE, out.splitlines())
        self.assertIn(sl_cli.MSG_BOARD_UNMAP_SAVED_NOTE, out.splitlines())
        self.assertEqual(self.map_bytes(), bm.serialize_map({"schema": 1, "cards": {"c02": keep}}).encode("ascii"))
        self.assertEqual(len(self.fake.writes()), writes)   # nada se escribio ni se recreo en Trello
        self.no_leak()

    def test_removing_the_last_entry_leaves_an_empty_cards_and_keeps_the_file(self):
        self.create("c01")
        self.delete_card()
        fp = self.remove()
        code, out, err = self.unmap("c01", "--confirm", fp)
        self.assertEqual((code, err), (0, ""), out)
        self.assertTrue(os.path.isfile(self.map_path()))
        self.assertEqual(self.map_bytes(), bm.serialize_map(bm.empty_map()).encode("ascii"))
        self.assertEqual(json.loads(self.map_bytes()), {"schema": 1, "cards": {}})

    def test_step3_rereads_and_a_card_that_came_back_is_not_removed(self):
        tid, gone = self.ready()
        fp = self.remove()
        self.fake.cards[tid] = gone
        before = self.map_bytes()
        code, out, err = self.unmap("c01", "--confirm", fp)
        self.assertEqual(code, 1, out)
        self.assertEqual(err.strip(), sl_cli.MSG_BOARD_UNMAP_PRESENT % "c01")
        self.assertEqual(self.map_bytes(), before)

    def test_a_changed_map_or_board_json_gives_exit_1_without_writing(self):
        self.ready()
        fp = self.remove()
        log = len(self.fake.log)
        before = self.map_bytes()
        cards = self.map_cards()
        cards["c03"] = "9" * 24
        with open(self.map_path(), "wb") as f:
            f.write(bm.serialize_map({"schema": 1, "cards": cards}).encode("ascii"))
        changed = self.map_bytes()
        code, out, err = self.unmap("c01", "--confirm", fp)
        self.assertEqual(code, 1, out)
        self.assertEqual(err.strip(), sl_cli.MSG_BOARD_UNMAP_READ_CHANGED % "c01")
        self.assertEqual(self.map_bytes(), changed)
        self.assertNotEqual(changed, before)
        self.assertEqual(len(self.fake.log), log)
        # board.json con otra lista
        with open(self.map_path(), "wb") as f:
            f.write(before)
        fp = self.remove()
        self.put_board(OTHER_LIST)
        code, out, err = self.unmap("c01", "--confirm", fp)
        self.assertEqual(code, 1, out)
        self.assertEqual(self.map_bytes(), before)

    def test_a_change_between_the_probe_and_the_write_is_caught_without_writing(self):
        self.ready()
        fp = self.remove()
        before = self.map_bytes()
        real = sl_cli._board_unmap_probe

        def probe_then_change(root, ctx, key):
            got = real(root, ctx, key)
            cards = self.map_cards()
            cards["c03"] = "9" * 24
            with open(self.map_path(), "wb") as f:
                f.write(bm.serialize_map({"schema": 1, "cards": cards}).encode("ascii"))
            return got

        with mock.patch.object(sl_cli, "_board_unmap_probe", probe_then_change):
            code, out, err = self.unmap("c01", "--confirm", fp)
        changed = self.map_bytes()
        self.assertEqual(code, 1, out)
        self.assertEqual(err.strip(), sl_cli.MSG_BOARD_UNMAP_CHANGED % "c01")
        self.assertIn(b"c03", changed)
        self.assertIn(b"c01", changed)
        self.assertNotEqual(changed, before)

    def change_during_probe(self, change, mutant=False):
        """Paso 3 con `change()` aplicado justo tras el probe. Con `mutant` el segundo `_board_unmap_prepare` se reemplaza por uno que
        solo relee el MAPA (board.json queda como estaba al principio): el cambio de board.json ya no se vera."""
        self.ready()
        fp = self.remove()
        real = sl_cli._board_unmap_probe
        real_prepare = sl_cli._board_unmap_prepare
        calls = []

        def probe_then_change(root, ctx, key):
            got = real(root, ctx, key)
            change()
            return got

        def map_only(root, key):
            ctx, reasons = real_prepare(root, key)
            calls.append(1)
            if len(calls) == 1 or ctx is None:
                first.append(ctx["base"] if ctx is not None else None)
                return ctx, reasons
            base = list(first[0])
            base[2] = ctx["base"][2]   # solo el mapa se relee; board.json (etag y lista) queda como estaba
            ctx["base"] = tuple(base)
            return ctx, reasons

        first = []
        patches = [mock.patch.object(sl_cli, "_board_unmap_probe", probe_then_change)]
        if mutant:
            patches.append(mock.patch.object(sl_cli, "_board_unmap_prepare", map_only))
        before = self.map_bytes()
        with contextlib.ExitStack() as stack:
            for p in patches:
                stack.enter_context(p)
            code, out, err = self.unmap("c01", "--confirm", fp)
        return code, out, err, before

    def test_board_json_changed_during_the_probe_is_caught_without_writing(self):
        code, out, err, before = self.change_during_probe(lambda: self.put_board(OTHER_LIST))
        self.assertEqual(code, 1, out)
        self.assertEqual(err.strip(), sl_cli.MSG_BOARD_UNMAP_CHANGED % "c01")
        self.assertEqual(self.map_bytes(), before)

    def test_the_board_json_variant_dies_with_a_mutant_that_rereads_only_the_map(self):
        code, out, err, before = self.change_during_probe(lambda: self.put_board(OTHER_LIST), mutant=True)
        self.assertEqual(code, 0, out)           # el mutante escribe: la prueba de arriba lo detectaria
        self.assertNotEqual(self.map_bytes(), before)

    def test_a_hard_link_to_the_map_before_step_3_blocks_the_write(self):
        self.ready()
        fp = self.remove()
        before = self.map_bytes()
        twin = os.path.join(self.tmp, "map-twin.json")
        try:
            os.link(self.map_path(), twin)
        except (OSError, NotImplementedError, AttributeError):
            self.skipTest("el sistema de archivos no admite enlaces duros")
        code, out, err = self.unmap("c01", "--confirm", fp)
        self.assertEqual(code, 1, out)
        self.assertNotIn("Guardado", out)
        self.assertEqual(self.map_bytes(), before)
        with open(twin, "rb") as f:
            self.assertEqual(f.read(), before)

    def test_step_1_loads_the_trello_module_only_to_read_the_credentials(self):
        import sl_trello
        self.create("c01")
        with contextlib.ExitStack() as stack:
            creds_spy = stack.enter_context(mock.patch.object(sl_trello, "read_credentials", wraps=sl_trello.read_credentials))
            spies = [stack.enter_context(mock.patch.object(sl_trello, name)) for name in
                     ("probe_card", "preview_step", "sync_step", "HttpsTransport")]
            log = len(self.fake.log)
            code, out, err = self.unmap()
        self.assertEqual(len(self.fake.log), log)
        self.assertEqual((code, err), (0, ""), out)
        self.assertEqual(creds_spy.call_count, 1)
        for spy in spies:
            spy.assert_not_called()

    def test_the_read_fingerprint_used_as_the_removal_fingerprint_never_writes(self):
        self.ready()
        before = self.map_bytes()
        read_fp = self.step1()
        for _ in range(2):
            code, out, err = self.unmap("c01", "--confirm", read_fp)
            self.assertEqual(code, 0, out)           # es el paso 2: lee y nada mas
            self.assertNotIn("Guardado", out)
            self.assertEqual(self.map_bytes(), before)

    def test_an_invalid_map_or_a_link_is_not_replaced(self):
        self.ready()
        fp = self.remove()
        with open(self.map_path(), "wb") as f:
            f.write(b"not json\n")
        log = len(self.fake.log)
        code, out, err = self.unmap("c01", "--confirm", fp)
        self.assertEqual(code, 1, out)
        self.assertEqual(self.map_bytes(), b"not json\n")
        self.assertEqual(len(self.fake.log), log)
        os.remove(self.map_path())
        target = os.path.join(self.tmp, "elsewhere.json")
        with open(target, "wb") as f:
            f.write(b"{}")
        try:
            os.symlink(target, self.map_path())
        except (OSError, NotImplementedError, AttributeError):
            self.skipTest("sin privilegio para crear un enlace simbolico")
        code, out, err = self.unmap("c01", "--confirm", fp)
        self.assertEqual(code, 1, out)
        with open(target, "rb") as f:
            self.assertEqual(f.read(), b"{}")

    def test_after_the_removal_a_read_proposes_to_create_the_key(self):
        self.ready()
        self.assertEqual(self.unmap("c01", "--confirm", self.remove())[0], 0)
        code, found, out, err = self.read()
        self.assertEqual((code, err), (0, ""), out)
        self.assertEqual(found["c01"][0], "crear", out)
        self.assertEqual(self.write("c01", found["c01"][1])[0], 0)
        self.assertIn("c01", self.map_cards())
        self.assertEqual(len(self.map_cards()["c01"]), 24)
        self.no_leak()

    def test_nothing_but_get_ever_reaches_trello_during_unmap(self):
        self.ready()
        writes = len(self.fake.writes())
        log = len(self.fake.log)
        self.unmap("c01", "--confirm", self.remove())
        self.assertEqual(len(self.fake.writes()), writes)
        self.assertEqual(sorted(set(e["method"] for e in self.fake.log[log:])), ["GET"])

    def test_messages_are_ascii_and_carry_no_board_text(self):
        names = [n for n in dir(sl_cli) if n.startswith("MSG_BOARD_UNMAP_")]
        self.assertGreaterEqual(len(names), 9)
        for name in names:
            getattr(sl_cli, name).encode("ascii")


class T6NoNetwork(NoNetwork):
    test_board_and_init_produce_no_network_or_process_events = None
    test_the_hook_does_see_the_network = None

    def test_step1_and_a_foreign_fingerprint_open_no_network_and_no_process(self):
        self.fixture()
        self.put_board()
        self.put_map(bm.serialize_map({"schema": 1, "cards": {"c01": "5" * 24}}))
        values = creds()
        for args in (["board", "unmap", "c01"], ["board", "unmap", "c01", "--confirm", "0" * 12]):
            with self.subTest(args=args):
                code, out, events = self.run_wrapped(args, values)
                self.assertEqual(code, 0 if len(args) == 3 else 1, out)
                text = json.dumps(events)
                for word in ("socket", "urllib", "http.client", "subprocess", "os.system", "os.exec", "os.spawn", "ctypes"):
                    self.assertNotIn(word, text)
                self.assert_no_leak(values.values(), out + text)



# ---- T1 de la entrega 1 (Trello amigable): resumen en lenguaje claro ----
HEX12 = re.compile(r"(?<![0-9a-f])[0-9a-f]{12}(?![0-9a-f])")
HEX24 = re.compile(r"[0-9a-f]{24}")
BANNED_WORDS = re.compile(r"(?<![a-z])(?<!usuario )(corre|repite|arregla|arreglala|ejecuta|vea)(?![a-z])")
HOSTILE = "EVIL\x1b[31m\u202eNAME\x00 | c99 | fake row\nfila falsa"


# Copias de los textos tomadas al importar: los mutantes de las pruebas parchean sl_cli y la expectativa no debe seguirlos.
T1_SENT = dict(sl_cli.BOARD_PLAIN_SENT)
T1_GONE = sl_cli.BOARD_PLAIN_GONE
T1_LIST404 = sl_cli.BOARD_PLAIN_LIST404


def t1_out(**kw):
    base = {"code": 0, "reason": None, "plan": None, "matches": {}, "view_problems": [], "warnings": [], "writes": [],
            "blocked": False, "listed": 0, "failed_key": None, "http_status": None}
    base.update(kw)
    return base


def t1_plan(actions=(), problems=(), warnings=()):
    return {"actions": list(actions), "problems": list(problems), "warnings": list(warnings),
            "unchanged": not actions and not problems, "blocked": bool(problems)}


def t1_create(key):
    return {"op": "create", "key": key, "fields": {"title": HOSTILE, "status": "Todo", "points": 1, "tokens": None, "release": None}}


def t1_update(key, *names):
    return {"op": "update", "key": key, "id": "a" * 24, "fields": dict((n, HOSTILE) for n in names)}


def t1_coverage_problems(table):
    """Motivos que el motor puede dar y la tabla no cubre (lista vacia = cubre todo)."""
    import sl_trello
    needed = set(sl_cli.BOARD_VIEW_PROBLEMS) | set(bm.PROBLEM_REASONS) | set(sl_trello.REASONS) | set(sl_cli.BOARD_WRITE_PLAIN_STATES)
    return sorted(needed - set(table))


class T1SummaryPure(unittest.TestCase):
    def lines(self, out, total=None):
        return sl_cli._board_summary_lines(out, total)

    def test_every_group_in_the_plan_wording(self):
        actions = [t1_create("c07"), t1_create("c08"), t1_create("c09"), t1_update("c03", "title"),
                   t1_update("c04", "status", "release")]
        out = t1_out(plan=t1_plan(actions), warnings=[("archived", "c01")])
        self.assertEqual(self.lines(out, total=10), [
            "Resumen:",
            "- Se crearan 3 tarjetas: c07, c08, c09.",
            "- Se actualizaran 2: c03 (titulo), c04 (estado y release).",
            "- Se salta 1: c01 (archivada en Trello).",
            "- Sin cambios: 4 tarjetas."])

    def test_singular_forms_and_three_fields(self):
        out = t1_out(plan=t1_plan([t1_create("c01"), t1_update("c02", "title", "points", "tokens")]))
        self.assertEqual(self.lines(out), ["Resumen:", "- Se creara 1 tarjeta: c01.",
                                           "- Se actualizara 1: c02 (titulo, puntos y tokens)."])
        out = t1_out(plan=t1_plan(), warnings=[("archived", "c01"), ("archived", "c02")])
        self.assertEqual(self.lines(out, total=3)[1:], ["- Se saltan 2: c01 (archivada en Trello), c02 (archivada en Trello).",
                                                       "- Sin cambios: 1 tarjeta."])

    def test_an_archived_orphan_without_a_row_is_neither_skipped_nor_subtracted(self):
        out = t1_out(plan=t1_plan(), warnings=[("archived", "c09")])
        lines = sl_cli._board_summary_lines(out, 2, ["c01", "c02"])
        self.assertEqual(lines, ["Resumen:", "- Sin cambios: 2 tarjetas."])
        self.assertFalse(any("Se salta" in l for l in lines))
        out = t1_out(plan=t1_plan(), warnings=[("archived", "c09"), ("archived", "c01")])
        self.assertEqual(sl_cli._board_summary_lines(out, 2, ["c01", "c02"])[1:],
                         ["- Se salta 1: c01 (archivada en Trello).", "- Sin cambios: 1 tarjeta."])

    def test_a_failure_with_an_invalid_failed_key_shows_no_key(self):
        for bad in (HOSTILE, "c9; rm", "", 5):
            out = t1_out(code=1, reason="timeout", failed_key=bad)
            motive, step = sl_cli.BOARD_PLAIN["timeout"]
            self.assertEqual(self.lines(out), ["Resumen:", "- No se escribira nada: %s. Que hacer: %s." % (motive, step)])

    def test_numeric_order_not_text_order(self):
        actions = [t1_create("c10"), t1_create("c02"), t1_create("c100")]
        out = t1_out(plan=t1_plan(actions))
        self.assertEqual(self.lines(out)[1], "- Se crearan 3 tarjetas: c02, c10, c100.")
        out = t1_out(plan=t1_plan(), warnings=[("archived", "c10"), ("archived", "c02")])
        self.assertIn("c02 (archivada en Trello), c10", self.lines(out)[1])

    def test_cap_of_twenty_keys_per_group(self):
        keys = ["c%02d" % n for n in range(1, 26)]
        out = t1_out(plan=t1_plan([t1_create(k) for k in keys]))
        line = self.lines(out)[1]
        self.assertEqual(line, "- Se crearan 25 tarjetas: " + ", ".join(keys[:20]) + " y 5 mas.")
        self.assertNotIn("c21", line)
        exact = t1_out(plan=t1_plan([t1_create(k) for k in keys[:20]]))
        self.assertNotIn(" mas", self.lines(exact)[1])
        many = t1_out(plan=t1_plan([t1_update(k, "title") for k in keys]))
        self.assertTrue(self.lines(many)[1].endswith("(titulo) y 5 mas."), self.lines(many)[1])

    def test_nothing_to_write(self):
        self.assertEqual(self.lines(t1_out(plan=t1_plan()), total=4), ["Resumen:", "- Sin cambios: 4 tarjetas."])
        self.assertEqual(self.lines(t1_out(plan=t1_plan())), ["Resumen:", "- No hay nada que escribir."])

    def test_blocked_view_and_plan_problems_in_plain_words(self):
        for reason in sl_cli.BOARD_VIEW_PROBLEMS:
            out = t1_out(view_problems=[(reason, "c02"), (reason, "c01")], blocked=True)
            lines = self.lines(out)
            motive, step = sl_cli.BOARD_PLAIN[reason]
            self.assertEqual(lines, ["Resumen:", "- No se escribira nada: %s (c01, c02). Que hacer: %s." % (motive, step)])
            self.assertNotIn(reason, "\n".join(lines))
        for reason in bm.PROBLEM_REASONS:
            out = t1_out(plan=t1_plan(problems=[(reason, "c05")]), blocked=True)
            motive, step = sl_cli.BOARD_PLAIN[reason]
            self.assertEqual(self.lines(out)[1], "- No se escribira nada: %s (c05). Que hacer: %s." % (motive, step))

    def test_blocked_shows_no_group_of_writes(self):
        out = t1_out(view_problems=[("moved", "c01")], plan=t1_plan([t1_create("c02")]), blocked=True)
        self.assertEqual(len(self.lines(out)), 2)

    def test_two_problems_two_lines_in_table_order(self):
        out = t1_out(view_problems=[("moved", "c01"), ("key_mismatch", "c03")], blocked=True)
        lines = self.lines(out)
        order = list(sl_cli.BOARD_PLAIN)
        self.assertLess(order.index("key_mismatch"), order.index("moved"))
        self.assertIn(sl_cli.BOARD_PLAIN["key_mismatch"][0], lines[1])
        self.assertIn(sl_cli.BOARD_PLAIN["moved"][0], lines[2])

    def test_a_failure_uses_the_plain_text_of_its_reason(self):
        for reason in ("status", "timeout", "list_suspect", "rate_limited"):
            out = t1_out(code=1, reason=reason, blocked=True)
            motive, step = sl_cli.BOARD_PLAIN[reason]
            self.assertEqual(self.lines(out), ["Resumen:", "- No se escribira nada: %s. Que hacer: %s." % (motive, step)])
        out = t1_out(code=1, reason="status", failed_key="c07", http_status=404)
        self.assertIn("(c07)", self.lines(out)[1])
        self.assertNotIn("404", "\n".join(self.lines(out)))
        out = t1_out(code=1, reason=HOSTILE)
        self.assertEqual(self.lines(out)[1], "- No se escribira nada: %s. Que hacer: %s." % sl_cli.BOARD_PLAIN_UNKNOWN)

    def test_coverage_of_the_table_and_an_executed_mutant(self):
        self.assertEqual(t1_coverage_problems(sl_cli.BOARD_PLAIN), [])
        for reason in list(sl_cli.BOARD_PLAIN):
            mutant = dict(sl_cli.BOARD_PLAIN)
            del mutant[reason]
            self.assertEqual(t1_coverage_problems(mutant), [reason], reason)

    def test_the_texts_are_fixed_ascii_third_person_and_pass_the_message_rules(self):
        for reason, (motive, step) in sl_cli.BOARD_PLAIN.items():
            for text in (motive, step):
                text.encode("ascii")
                self.assertFalse(text.endswith(".") or "\n" in text or "%" in text, text)
                self.assertIsNone(BANNED_WORDS.search(text.lower()), text)
                self.assertNotIn("-h", text.split())
                self.assertNotIn("--global", text)
            self.assertTrue(step.startswith("el usuario"), step)
            self.assertIsNone(HEX12.search(motive + step))
        for text in sl_cli.BOARD_PLAIN_UNKNOWN:
            text.encode("ascii")
            self.assertIsNone(BANNED_WORDS.search(text.lower()), text)

    def test_every_text_passes_the_message_rules_of_test_commands_and_a_mutant_fails(self):
        import test_commands as tcm
        texts = [t for pair in sl_cli.BOARD_PLAIN.values() for t in pair] + list(sl_cli.BOARD_PLAIN_UNKNOWN) + \
            [sl_cli.BOARD_PREVIEW_NOT_READ]
        self.assertGreater(len(texts), 60)
        for text in texts:
            self.assertEqual(tcm.message_problems(text), [], text)
        for line in (self.lines(t1_out(view_problems=[("moved", "c01")], blocked=True))
                     + sl_cli._board_write_summary_lines({"code": 1, "status": None, "reason": "status", "key": "c01", "warnings": [],
                                                          "failed_key": None, "op": None}, "c01")
                     + sl_cli._board_preview_summary_lines(2)):
            self.assertEqual(tcm.message_problems(line), [], line)
        for word in ("corre", "repite", "ejecuta", "arregla", "vea"):
            mutant = sl_cli.BOARD_PLAIN["status"][1] + " y " + word + " de nuevo"
            self.assertEqual(tcm.message_problems(mutant), ["imperativo: " + word])

    def test_hostile_and_internal_text_never_reaches_the_summary(self):
        info = types.SimpleNamespace(key="c01", op="create", fingerprint="0123456789ab", id="b" * 24)
        out = t1_out(plan=t1_plan([t1_create("c07"), t1_update("c03", "title")]),
                     warnings=[("archived", "c01"), ("archived", HOSTILE), ("duplicate_marker", "c02"), ("orphan", "c09"),
                               ("archived", "c1"), ("archived", None)],
                     view_problems=[], writes=[info], matches={"c04": "c" * 24})
        text = "\n".join(self.lines(out, total=9))
        for bad in ("EVIL", "NAME", "fake", "c99", "fila", "\x1b", "\u202e", "\x00", "0123456789ab", "b" * 24, "c" * 24,
                    "duplicate", "marker", "probe", "orphan", "fingerprint", "Huella", "Escritura"):
            self.assertNotIn(bad, text)
        self.assertIsNone(HEX12.search(text))
        self.assertIsNone(HEX24.search(text))
        for line in text.splitlines()[1:]:
            self.assertTrue(line.startswith("- "), line)
        # solo las claves validas salen
        self.assertIn("c01 (archivada en Trello)", text)
        self.assertNotIn("c1 ", text)

    def test_invalid_actions_and_keys_are_ignored(self):
        junk = [None, 5, {"op": "create"}, {"op": "delete", "key": "c01", "fields": {}}, {"op": "create", "key": HOSTILE, "fields": {}},
                {"op": "update", "key": "c02", "fields": {"evil": 1, "title": 2}}, t1_update("c04", "nope")]
        out = t1_out(plan=t1_plan(junk))
        lines = self.lines(out)
        self.assertEqual(lines, ["Resumen:", "- Se actualizaran 2: c02 (titulo), c04."])

    def test_pure_it_does_not_change_its_input(self):
        out = t1_out(plan=t1_plan([t1_create("c07"), t1_update("c03", "title")]), warnings=[("archived", "c01")],
                     view_problems=[("moved", "c02")])
        before = repr(out)
        self.lines(out, total=5)
        self.assertEqual(repr(out), before)

    def test_write_summary(self):
        f = sl_cli._board_write_summary_lines
        res = {"code": 0, "status": "created", "key": "c07", "reason": None, "op": "create", "warnings": [], "failed_key": None}
        self.assertEqual(f(res, "c07"), ["Resumen:", "- Se creo la tarjeta c07."])
        res = dict(res, status="updated", op="update")
        self.assertEqual(f(res, "c07"), ["Resumen:", "- Se actualizo la tarjeta c07."])
        res = dict(res, warnings=[("archived", "c02"), ("archived", HOSTILE)])
        self.assertEqual(f(res, "c07")[2], "- Se salta 1: c02 (archivada en Trello).")
        for status in ("declined", "nothing"):
            res = {"code": 0, "status": status, "key": "c07", "reason": None, "op": None, "warnings": [], "failed_key": None}
            motive, step = sl_cli.BOARD_PLAIN[status]
            self.assertEqual(f(res, "c07"), ["Resumen:", "- No se escribio nada en Trello: %s (c07). Que hacer: %s." % (motive, step)])
        res = {"code": 1, "status": None, "key": "c07", "reason": "status", "op": None, "warnings": [], "failed_key": None,
               "http_status": 500}
        motive, step = sl_cli.BOARD_PLAIN["status"]
        self.assertEqual(f(res, "c07"), ["Resumen:", "- No se escribio nada en Trello: %s (c07). Que hacer: %s." % (motive, step)])
        res = dict(res, reason=HOSTILE, failed_key=HOSTILE)
        self.assertEqual(f(res, HOSTILE), ["Resumen:", "- No se escribio nada en Trello: %s. Que hacer: %s." % sl_cli.BOARD_PLAIN_UNKNOWN])

    def wres(self, reason, op, http=None, key="c07", failed=None):
        return {"code": 1, "status": None, "key": key, "reason": reason, "op": op, "warnings": [],
                "failed_key": key if failed is None else failed, "http_status": http}

    def branch_problems(self):
        """Los nombres de las ramas de `board write` cuyo texto no es el verdadero (lista vacia = todas bien)."""
        f = sl_cli._board_write_summary_lines
        P, S = sl_cli.BOARD_PLAIN, T1_SENT
        none = "No se escribio nada en Trello"
        cases = [
            ("create_persist", self.wres("persist_failed", "create"), "Atencion", S["create_persist"], "c07"),
            ("create_unknown", self.wres("create_unknown", "create"), "Atencion", P["create_unknown"], "c07"),
            ("update_timeout", self.wres("timeout", "update"), "Atencion", S["update_unknown"], "c07"),
            ("update_connection", self.wres("connection", "update"), "Atencion", S["update_unknown"], "c07"),
            ("update_bad_response", self.wres("bad_response", "update"), "Atencion", S["update_unknown"], "c07"),
            ("update_500", self.wres("status", "update", 500), "Atencion", S["update_unknown"], "c07"),
            ("update_408", self.wres("status", "update", 408), "Atencion", S["update_unknown"], "c07"),
            ("update_400_rejected", self.wres("status", "update", 400), none, P["status"], "c07"),
            ("update_rate_limited", self.wres("rate_limited", "update"), none, P["rate_limited"], "c07"),
            ("create_rate_limited", self.wres("rate_limited", "create"), none, P["rate_limited"], "c07"),
            ("create_rejected", self.wres("status", "create", 422), none, P["status"], "c07"),
            ("confirm_failed", self.wres("confirm_failed", "update"), none, P["confirm_failed"], "c07"),
            ("read_failure", self.wres("timeout", None, failed="c07"), none, P["timeout"], "c07"),
            ("blocked", self.wres("blocked", None, failed=HOSTILE), none, P["blocked"], "c07"),
            ("match_persist", self.wres("persist_failed", "match", key="c01", failed=HOSTILE), "Atencion", S["match_persist"], None),
        ]
        bad = []
        for name, res, lead, pair, shown in cases:
            want = "- %s: %s%s. Que hacer: %s." % (lead, pair[0], " (%s)" % shown if shown else "", pair[1])
            got = f(res, "c07")
            if got != ["Resumen:", want]:
                bad.append(name)
        for status in ("declined", "nothing"):
            res = {"code": 0, "status": status, "key": "c07", "reason": None, "op": None, "warnings": [], "failed_key": None}
            if f(res, "c07")[1] != "- %s: %s (c07). Que hacer: %s." % (none, P[status][0], P[status][1]):
                bad.append(status)
        return bad

    def test_every_write_failure_branch_says_what_is_true(self):
        self.assertEqual(self.branch_problems(), [])
        S = sl_cli.BOARD_PLAIN_SENT
        for name in ("create_persist", "update_unknown", "match_persist"):
            S[name][0].encode("ascii")
        # lo que dice cada texto de "tras enviar": nunca afirma que no se escribio nada
        for pair in list(S.values()) + [sl_cli.BOARD_PLAIN["create_unknown"]]:
            self.assertNotIn("no se escribio", " ".join(pair))
        self.assertIn("se creo en Trello pero el mapa no se guardo", S["create_persist"][0])
        self.assertIn("antes de repetir", sl_cli.BOARD_PLAIN["create_unknown"][1])
        self.assertIn("puede que Trello haya aplicado el cambio", S["update_unknown"][0])

    def test_executed_mutants_of_the_write_branches_are_caught(self):
        orig = sl_cli._board_write_case
        none = "No se escribio nada en Trello"

        def always_not_written(res):
            return (none, sl_cli._board_failure_pair(res), True) if res["code"] != 0 else orig(res)

        def update_always_not_written(res):
            if res["code"] != 0 and res.get("op") == "update":
                return none, sl_cli._board_failure_pair(res), True
            return orig(res)

        def create_persist_not_written(res):
            if res.get("reason") == "persist_failed" and res.get("op") == "create":
                return none, sl_cli._board_plain_pair("persist_failed"), True
            return orig(res)

        def match_shows_the_asked_key(res):
            lead, pair, _ = orig(res)
            return lead, pair, True

        def unknown_create_says_nothing_written(res):
            return (none, orig(res)[1], True) if res.get("reason") == "create_unknown" else orig(res)

        for mutant in (always_not_written, update_always_not_written, create_persist_not_written, match_shows_the_asked_key,
                       unknown_create_says_nothing_written):
            with mock.patch.object(sl_cli, "_board_write_case", mutant):
                self.assertNotEqual(self.branch_problems(), [], mutant.__name__)
        for name in sl_cli.BOARD_PLAIN_SENT:
            with mock.patch.dict(sl_cli.BOARD_PLAIN_SENT, {name: sl_cli.BOARD_PLAIN["status"]}):
                self.assertNotEqual(self.branch_problems(), [], name)
        self.assertEqual(self.branch_problems(), [])

    def test_a_404_by_id_and_a_404_of_the_list_are_told_apart(self):
        f = self.lines

        def gone_ok(lines):
            want = "- No se escribira nada: %s (c07). Que hacer: %s." % (
                T1_GONE[0], T1_GONE[1] % "c07")
            return lines == ["Resumen:", want] and "/sl-board unmap c07" in lines[1] and "credenciales" not in lines[1]

        def list_ok(lines):
            want = "- No se escribira nada: %s. Que hacer: %s." % T1_LIST404
            return lines == ["Resumen:", want] and "lista" in lines[1] and "unmap" not in lines[1]

        by_id = t1_out(code=1, reason="status", failed_key="c07", http_status=404)
        of_list = t1_out(code=1, reason="status", failed_key=None, http_status=404)
        self.assertTrue(gone_ok(f(by_id)))
        self.assertTrue(list_ok(f(of_list)))
        # el mismo texto con otra clave nombra esa clave
        self.assertIn("unmap c12", f(t1_out(code=1, reason="status", failed_key="c12", http_status=404))[1])
        # un 500, un 404 con op de escritura o un estado que no es int exacto no son "tarjeta borrada"
        for kw in ({"http_status": 500}, {"http_status": True}, {"http_status": "404"}, {"http_status": 404.0}):
            self.assertFalse(gone_ok(f(t1_out(code=1, reason="status", failed_key="c07", **kw))), kw)
        out = t1_out(code=1, reason="status", failed_key="c07", http_status=404, op="update")
        self.assertNotIn("unmap", f(out)[1])
        # mutantes: sin distinguir clave, o la lista como tarjeta
        with mock.patch.object(sl_cli, "BOARD_PLAIN_GONE", sl_cli.BOARD_PLAIN["status"][:1] + ("el usuario revisa %s",)):
            self.assertFalse(gone_ok(f(by_id)))
        with mock.patch.object(sl_cli, "BOARD_PLAIN_LIST404", sl_cli.BOARD_PLAIN["status"]):
            self.assertFalse(list_ok(f(of_list)))
        with mock.patch.object(sl_cli, "_board_failure_pair", lambda out: sl_cli._board_plain_pair(out.get("reason"))):
            self.assertFalse(gone_ok(f(by_id)))
            self.assertFalse(list_ok(f(of_list)))

    def test_the_list_limit_text_is_tied_to_the_engine_constant(self):
        import sl_trello
        self.assertEqual(sl_cli.BOARD_LIST_SUSPECT, sl_trello.LIST_SUSPECT)
        self.assertIn("%d tarjetas o mas" % sl_trello.LIST_SUSPECT, sl_cli.BOARD_PLAIN["list_suspect"][0])
        with mock.patch.object(sl_cli, "BOARD_LIST_SUSPECT", 51):
            self.assertNotEqual(sl_cli.BOARD_LIST_SUSPECT, sl_trello.LIST_SUSPECT)

    def test_write_states_are_the_ones_sync_step_can_return(self):
        import sl_trello
        with open(sl_trello.__file__, encoding="ascii") as handle:
            src = handle.read()
        oks = set(re.findall(r'_ok\("([a-z_]+)"', src))
        self.assertEqual(oks, set(sl_cli.BOARD_RESULTS) | set(sl_cli.BOARD_WRITE_PLAIN_STATES))
        fails = set(re.findall(r'_fail\("([a-z_]+)"', src)) | set(re.findall(r'_fail\(reason if known else "([a-z_]+)"', src))
        self.assertTrue(fails)
        self.assertEqual(sorted(fails - set(sl_cli.BOARD_PLAIN)), [])
        self.assertEqual(sorted(fails & set(sl_trello.REASONS)), sorted(fails))
        # un estado desconocido nunca rompe: cae en el texto de BOARD_PLAIN_UNKNOWN
        res = {"code": 0, "status": "invented", "key": "c07", "reason": None, "op": None, "warnings": [], "failed_key": None}
        self.assertEqual(sl_cli._board_write_summary_lines(res, "c07")[1],
                         "- No se escribio nada en Trello: %s (c07). Que hacer: %s." % sl_cli.BOARD_PLAIN_UNKNOWN)
        # un estado nuevo en sl_trello sin texto aqui rompe la prueba: mutante
        self.assertNotEqual(oks | {"moved_ok"}, set(sl_cli.BOARD_RESULTS) | set(sl_cli.BOARD_WRITE_PLAIN_STATES))

    def test_preview_summary(self):
        f = sl_cli._board_preview_summary_lines
        self.assertEqual(f(3), ["Resumen:", "- La vista previa tiene 3 tarjetas.", sl_cli.BOARD_PREVIEW_NOT_READ])
        self.assertEqual(f(1)[1], "- La vista previa tiene 1 tarjeta.")
        self.assertIn("leer", sl_cli.BOARD_PREVIEW_NOT_READ)
        sl_cli.BOARD_PREVIEW_NOT_READ.encode("ascii")


class T1SummaryEnd(CBase):
    """`board read` (el resumen va justo tras `Tarjetas en la lista`) en proceso con el servicio simulado: el resumen sale, las lineas de hoy no cambian y nada sensible
    entra al bloque. Presta a `self` ayudantes de test_sl_board_engine.EBase (ver T5Messages)."""

    def setUp(self):
        super().setUp()
        import test_sl_board_engine as eng
        import test_sl_trello as ttl
        self.eng = eng
        self.fixture()
        self.put_board(eng.LIST_A)
        self.fake = ttl.FakeTrello(eng.LIST_A)
        self.clock = ttl.Clock()
        self.values = creds()
        self.outputs = []
        for name in ("run_board", "token", "read", "write", "map_path", "map_cards", "create", "create_all"):
            setattr(self, name, types.MethodType(getattr(eng.EBase, name), self))

    def block(self, out):
        lines = out.splitlines()
        self.assertEqual(lines.count("Resumen:"), 1, out)
        start = lines.index("Resumen:")
        end = start + 1
        while end < len(lines) and lines[end].startswith("- "):
            end += 1
        return lines[start:end]

    def test_read_prints_the_summary_and_keeps_the_technical_lines(self):
        code, found, out, err = self.read()
        self.assertEqual((code, err), (0, ""), out)
        self.assertEqual(self.block(out), ["Resumen:", "- Se crearan 3 tarjetas: c01, c02, c03."])
        self.assertEqual(out.splitlines()[1:3], [sl_cli.MSG_BOARD_LISTED % (0, 50), "Resumen:"])
        self.assertEqual(sorted(found), ["c01", "c02", "c03"])
        self.assertEqual(len([l for l in out.splitlines() if l.startswith("Escritura: ")]), 3)
        self.assertIn(sl_cli.MSG_BOARD_READ_END % 3, out.splitlines())
        self.assert_no_leak(self.values.values(), "\n".join(self.outputs))

    def test_read_after_creating_keeps_sin_cambios_and_counts_unchanged(self):
        self.create_all()
        code, found, out, err = self.read()
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn("sin cambios", out.splitlines())
        self.assertEqual(self.block(out), ["Resumen:", "- Sin cambios: 3 tarjetas."])
        self.assertIsNone(HEX12.search("\n".join(self.block(out))))

    def test_read_with_an_update_and_an_untouched_card(self):
        self.create_all()
        self.fake.cards[next(iter(self.fake.cards))]["desc"] += "x"
        code, found, out, err = self.read()
        self.assertEqual(code, 0, out + err)
        block = "\n".join(self.block(out))
        self.assertIn("Se actualizara 1: c01", block)
        self.assertIn("- Sin cambios: 2 tarjetas.", block)
        self.assertEqual(found["c01"][0], "actualizar")

    def test_hostile_titles_never_reach_the_summary_or_fake_a_row(self):
        self.fixture(titles={"c01": "EVIL NAME | c99 | fake row", "c02": "ok | c98 | row", "c03": "Title three"})
        code, found, out, err = self.read()
        self.assertEqual((code, err), (0, ""), out + err)
        block = "\n".join(self.block(out))
        self.assertEqual(block, "Resumen:\n- Se crearan 3 tarjetas: c01, c02, c03.")
        for bad in ("fake", "c99", "c98"):
            self.assertNotIn(bad, "\n".join(self.block(out)))
        for line in out.splitlines():
            if line.startswith("| "):
                self.assertNotIn("\n", line)

    def test_a_blocked_read_gives_plain_words(self):
        self.create("c01")
        del self.fake.cards[next(iter(self.fake.cards))]
        code, found, out, err = self.read()
        self.assertEqual(code, 1, out)
        self.assertIn("c01", err)  # la linea tecnica de hoy sigue por stderr
        block = "\n".join(self.block(out))
        self.assertIn("No se escribira nada:", block)
        self.assertNotIn("HTTP", block)
        self.assertNotIn("unmap", block.replace("/sl-board unmap", ""))
        self.assert_no_leak(self.values.values(), "\n".join(self.outputs))

    def test_a_stale_fingerprint_is_explained_in_plain_words(self):
        code, found, out, err = self.read()
        code, out, err = self.write("c01", "0" * 12)
        self.assertEqual(code, 1, out)
        motive, step = sl_cli.BOARD_PLAIN["declined"]
        self.assertEqual(self.block(out), ["Resumen:", "- No se escribio nada en Trello: %s (c01). Que hacer: %s." % (motive, step)])
        self.assertIn(sl_cli.MSG_BOARD_WRITE_CHANGED, err)
        self.assert_no_leak(self.values.values(), "\n".join(self.outputs))

    def test_every_real_state_of_sync_step_gets_its_true_summary(self):
        P = sl_cli.BOARD_PLAIN
        none = "No se escribio nada en Trello"
        seen = {}
        code, found, out, err = self.read()
        code, out, err = self.write("c01", found["c01"][1])
        seen["created"] = self.block(out)
        self.assertEqual(seen["created"], ["Resumen:", "- Se creo la tarjeta c01."])
        code, out, err = self.write("c02", "0" * 12)
        seen["declined"] = self.block(out)
        self.assertEqual(seen["declined"], ["Resumen:", "- %s: %s (c02). Que hacer: %s." % ((none,) + P["declined"])])
        self.create("c02")
        self.create("c03")
        code, out, err = self.write("c01", "0" * 12)
        seen["nothing"] = self.block(out)
        self.assertEqual(seen["nothing"], ["Resumen:", "- %s: %s (c01). Que hacer: %s." % ((none,) + P["nothing"])])
        self.fake.cards[next(iter(self.fake.cards))]["desc"] += "x"
        code, found, out, err = self.read()
        code, out, err = self.write("c01", found["c01"][1])
        seen["updated"] = self.block(out)
        self.assertEqual(seen["updated"], ["Resumen:", "- Se actualizo la tarjeta c01."])
        self.assertEqual(set(seen), set(sl_cli.BOARD_RESULTS) | set(sl_cli.BOARD_WRITE_PLAIN_STATES))
        self.assert_no_leak(self.values.values(), "\n".join(self.outputs))

    def test_a_real_404_by_id_names_the_card_and_unmap(self):
        self.create("c01")
        del self.fake.cards[next(iter(self.fake.cards))]
        code, found, out, err = self.read()
        self.assertEqual(code, 1, out)
        self.assertEqual(self.block(out)[1], "- No se escribira nada: %s (c01). Que hacer: %s." % (
            sl_cli.BOARD_PLAIN_GONE[0], sl_cli.BOARD_PLAIN_GONE[1] % "c01"))
        self.assertIn("/sl-board unmap c01", err)

    def test_a_real_404_of_the_list_says_list(self):
        self.fake.script["GETLIST"].append(("status", 404))
        code, found, out, err = self.read()
        self.assertEqual(code, 1, out)
        self.assertEqual(self.block(out)[1], "- No se escribira nada: %s. Que hacer: %s." % sl_cli.BOARD_PLAIN_LIST404)

    def test_the_summary_comes_from_the_validated_data_only(self):
        # ni huellas ni identificadores de Trello ni palabras internas en ningun bloque
        code, found, out, err = self.read()
        code, out2, err2 = self.write("c01", found["c01"][1])
        self.assertEqual(self.block(out2), ["Resumen:", "- Se creo la tarjeta c01."])
        self.assertEqual(out2.splitlines()[1:3], ["Resumen:", "- Se creo la tarjeta c01."])
        for text in ("\n".join(self.block(out)), "\n".join(self.block(out2))):
            self.assertIsNone(HEX12.search(text))
            self.assertIsNone(HEX24.search(text))
            for word in ("duplicate_marker", "probe", "fingerprint", "Huella"):
                self.assertNotIn(word, text)


HASH_CHECK_RE = re.compile(r"Huella de la comprobacion: ([0-9a-f]{12})\Z")


class T2Check(CBase):
    """Entrega 1 de Trello amigable, T2: `board check` sin red y sin escritura (plan 3.2, parte local)."""

    def ready(self, branch="main"):
        state = self.fixture()
        state["config"]["integration_branch"] = branch
        self.assertEqual(tbc.sp.validate_state(state), [])
        self.put_state(state)
        self.put_board()
        return state

    def check(self, env=None):
        code, out, err = self.bd("check", env=creds() if env is None else env)
        return code, out.splitlines(), err

    def labels(self, lines):
        return [l for l in lines if l.startswith("Comprobacion:")]

    def test_everything_ready_has_four_good_points_and_a_hash(self):
        self.ready()
        values = creds()
        code, lines, err = self.check(values)
        self.assertEqual((code, err), (0, ""), lines)
        self.assertEqual(lines[0], "Alcance: proyecto " + self.proj)
        marks = self.labels(lines)
        self.assertEqual(len(marks), 4, lines)
        self.assertTrue(all(": bien (" in m for m in marks), marks)
        self.assertFalse([l for l in lines if l.startswith("Como arreglarlo:")])
        found = [HASH_CHECK_RE.fullmatch(l) for l in lines]
        self.assertEqual(len([m for m in found if m]), 1, lines)
        self.assert_no_leak(values.values(), "\n".join(lines) + err)
        self.assertEqual(self.check(values)[1], lines)

    def expected_hash(self, list_id=LIST_ID):
        etag = sl_cli.sl_product.read_area_file(self.proj, sl_cli.BOARD_FILE_REL).etag
        return sl_cli._digest("board-check", os.path.normcase(self.proj), etag, list_id)[:12]

    def test_the_hash_is_the_board_check_digest_of_project_etag_and_list(self):
        self.ready()
        lines = self.check()[1]
        found = [HASH_CHECK_RE.fullmatch(l) for l in lines]
        self.assertEqual([m.group(1) for m in found if m], [self.expected_hash()])

    def test_the_hash_changes_with_the_board_json_etag_alone(self):
        self.ready()
        first = [m.group(1) for m in map(HASH_CHECK_RE.fullmatch, self.check()[1]) if m]
        with open(self.board_path(), "wb") as f:
            f.write(json.dumps({"schema": 1, "list": LIST_ID}).encode("ascii"))
        code, lines, err = self.check()
        self.assertEqual(code, 0, lines)
        second = [m.group(1) for m in map(HASH_CHECK_RE.fullmatch, lines) if m]
        self.assertEqual(second, [self.expected_hash()])
        self.assertEqual((len(first), len(second)), (1, 1))
        self.assertNotEqual(first, second)

    def test_the_hash_changes_with_the_list(self):
        self.ready()
        first = [l for l in self.check()[1] if l.startswith("Huella")]
        self.put_board(OTHER_LIST)
        second = [l for l in self.check()[1] if l.startswith("Huella")]
        self.assertEqual((len(first), len(second)), (1, 1))
        self.assertNotEqual(first, second)

    def test_absent_credentials_say_how_to_fix_and_give_no_hash(self):
        self.ready()
        code, lines, err = self.check({name: "" for name in ENV_NAMES})
        self.assertEqual((code, err), (0, ""))
        self.assertIn("Comprobacion: credenciales de Trello: falta (no definidas)", lines)
        self.assertIn("Como arreglarlo: " + sl_cli.BOARD_CHECK_FIX_CREDS_ABSENT, lines)
        for word in ("SYNCLAYER_TRELLO_KEY", "SYNCLAYER_TRELLO_TOKEN", "nunca en el chat"):
            self.assertIn(word, sl_cli.BOARD_CHECK_FIX_CREDS_ABSENT)
        self.assertIn(sl_cli.MSG_BOARD_CHECK_NO_TOKEN, lines)
        self.assertFalse([l for l in lines if l.startswith("Huella")])

    def test_bad_form_credentials_are_never_echoed_nor_detailed(self):
        self.ready()
        bad = {ENV_NAMES[0]: "!" + secrets.token_hex(12), ENV_NAMES[1]: secrets.token_hex(16)}
        code, lines, err = self.check(bad)
        self.assertEqual((code, err), (0, ""))
        self.assertIn("Comprobacion: credenciales de Trello: falta (con forma no valida)", lines)
        self.assertIn("Como arreglarlo: " + sl_cli.BOARD_CHECK_FIX_CREDS_BAD, lines)
        self.assert_no_leak(bad.values(), "\n".join(lines) + err)
        # no dice cual de las dos
        self.assertNotIn("la clave", sl_cli.BOARD_CHECK_FIX_CREDS_BAD)
        self.assertFalse([l for l in lines if l.startswith("Huella")])

    def test_an_unavailable_module_has_its_own_fix(self):
        self.ready()
        buf = io.StringIO()
        with mock.patch.object(sl_cli, "_board_credentials", return_value=("unavailable", None)), contextlib.redirect_stdout(buf):
            self.assertEqual(sl_cli._board_check(self.proj), 0)
        lines = buf.getvalue().splitlines()
        self.assertIn("Como arreglarlo: " + sl_cli.BOARD_CHECK_FIX_CREDS_UNAVAILABLE, lines)
        self.assertFalse([l for l in lines if l.startswith("Huella")])

    def test_the_board_json_line_carries_the_validated_list_id(self):
        """T8 (revision): la pregunta de `check` toma el id de la lista de esta linea; es el de board.json, 24 hex validado."""
        self.ready()
        code, lines, err = self.check()
        self.assertEqual((code, err), (0, ""))
        self.assertIn("Comprobacion: board.json: bien (lista configurada, id %s)" % LIST_ID, lines)
        self.assertRegex(LIST_ID, r"\A[0-9a-f]{24}\Z")

    def test_the_boards_cut_line_is_a_fixed_warning(self):
        """T8 (revision): la linea de recorte de tableros y de listas empieza por `Aviso:` (la skill la muestra)."""
        for text in (sl_cli.MSG_BOARD_LISTING_MORE % (7, "tableros", 50), sl_cli.MSG_BOARD_LISTING_MORE % (2, "listas", 50)):
            self.assertTrue(text.startswith("Aviso: hay "), text)
            self.assertIn("sin mostrar", text)
            self.assertIn("los nombres repetidos solo se comparan entre los mostrados", text)

    def test_no_board_json_points_to_init(self):
        state = self.ready()
        os.remove(self.board_path())
        code, lines, err = self.check()
        self.assertEqual((code, err), (0, ""))
        self.assertIn("Comprobacion: board.json: falta (ausente)", lines)
        self.assertIn("Como arreglarlo: " + sl_cli.BOARD_CHECK_FIX_BOARD_ABSENT, lines)
        self.assertIn("init", sl_cli.BOARD_CHECK_FIX_BOARD_ABSENT)
        self.assertFalse([l for l in lines if l.startswith("Huella")])

    def test_an_unreadable_board_json_is_exit_1(self):
        for content in (b"{nonsense", json.dumps({"schema": 2, "list": LIST_ID}).encode("ascii")):
            with self.subTest(content=content):
                self.ready()
                with open(self.board_path(), "wb") as f:
                    f.write(content)
                code, lines, err = self.check()
                self.assertEqual(code, 1, lines)
                self.assertIn("Comprobacion: board.json: falta (ilegible)", lines)
                self.assertIn("Como arreglarlo: " + sl_cli.BOARD_CHECK_FIX_BOARD_BAD, lines)
                self.assertFalse([l for l in lines if l.startswith("Huella")])

    def test_an_absent_map_is_normal(self):
        self.ready()
        code, lines, err = self.check()
        self.assertEqual(code, 0)
        self.assertIn("Comprobacion: board-map.json: bien (ausente: es normal antes de la primera escritura)", lines)
        self.assertEqual(len([l for l in lines if HASH_CHECK_RE.fullmatch(l)]), 1)

    def test_an_unreadable_map_is_exit_1(self):
        self.ready()
        self.put_map("{nonsense")
        code, lines, err = self.check()
        self.assertEqual(code, 1, lines)
        self.assertIn("Comprobacion: board-map.json: falta (ilegible)", lines)
        self.assertIn("Como arreglarlo: " + sl_cli.BOARD_CHECK_FIX_MAP_BAD, lines)
        self.assertFalse([l for l in lines if l.startswith("Huella")])

    def test_orphan_map_entries_are_a_warning_and_exit_0_with_hash(self):
        self.ready()
        self.put_map(bm.serialize_map({"schema": 1, "cards": {"c02": "c" * 24, "c99": "d" * 24}}))
        code, lines, err = self.check()
        self.assertEqual((code, err), (0, ""), lines)
        self.assertIn("Comprobacion: board-map.json: bien (2 tarjetas)", lines)
        self.assertIn(sl_cli.MSG_BOARD_CHECK_ORPHANS % (1, "entrada"), lines)
        self.assertEqual(len([l for l in lines if HASH_CHECK_RE.fullmatch(l)]), 1)
        self.assertNotIn("c" * 24, "\n".join(lines))

    def test_an_unset_integration_branch_is_data_and_does_not_block_the_hash(self):
        state = self.ready()
        state["config"]["integration_branch"] = None
        self.put_state(state)
        code, lines, err = self.check()
        self.assertEqual((code, err), (0, ""), lines)
        self.assertIn("Comprobacion: rama de integracion: bien (sin fijar: los commits van a la rama actual)", lines)
        self.assertFalse([l for l in lines if l.startswith("Como arreglarlo:")])
        self.assertEqual([m.group(1) for m in map(HASH_CHECK_RE.fullmatch, lines) if m], [self.expected_hash()])

    def test_a_broken_prd_does_not_hide_the_diagnosis(self):
        self.ready()
        with open(os.path.join(self.area, "PRD.md"), "wb") as f:
            f.write(b"not a prd at all\n")
        code, lines, err = self.check()
        self.assertEqual((code, err), (0, ""), lines)
        self.assertEqual(len(self.labels(lines)), 4, lines)
        self.assertEqual(len([l for l in lines if HASH_CHECK_RE.fullmatch(l)]), 1)

    def test_an_unreadable_product_json_is_exit_1_with_its_fix_and_no_hash(self):
        self.ready()
        with open(os.path.join(self.area, "product.json"), "wb") as f:
            f.write(b"{nonsense")
        code, lines, err = self.check()
        self.assertEqual(code, 1, lines)
        self.assertIn("Comprobacion: product.json: falta (ilegible)", lines)
        self.assertIn("Como arreglarlo: " + sl_cli.BOARD_CHECK_FIX_STATE_BAD, lines)
        self.assertFalse([l for l in lines if l.startswith("Huella")])

    def test_a_valid_map_with_another_schema_does_not_say_only_cannot_read(self):
        self.ready()
        self.put_map(json.dumps({"schema": 2, "cards": {}}))
        code, lines, err = self.check()
        self.assertEqual(code, 1, lines)
        self.assertIn("Como arreglarlo: " + sl_cli.BOARD_CHECK_FIX_MAP_BAD, lines)
        self.assertIn("esquema", sl_cli.BOARD_CHECK_FIX_MAP_BAD)

    def test_the_map_count_uses_the_singular(self):
        self.ready()
        self.put_map(bm.serialize_map({"schema": 1, "cards": {"c02": "c" * 24}}))
        self.assertIn("Comprobacion: board-map.json: bien (1 tarjeta)", self.check()[1])

    def test_without_product_json_there_is_no_orphan_warning(self):
        self.ready()
        os.remove(os.path.join(self.area, "product.json"))
        self.put_map(bm.serialize_map({"schema": 1, "cards": {"c99": "d" * 24}}))
        code, lines, err = self.check()
        self.assertEqual(code, 0, lines)
        self.assertFalse([l for l in lines if l.startswith("Aviso:")])
        self.assertIn("Comprobacion: rama de integracion: falta (no hay product.json)", lines)

    def test_malformed_forms_are_exit_2_before_reading(self):
        # sin product.json la comprobacion sale 0 (no 1): un 2 solo puede venir de la forma, antes de leer
        for extra in (["c01"], ["0" * 12], ["c01", "--confirm", "0" * 12], ["x"]):
            with self.subTest(extra=extra):
                code, out, err = self.bd("check", *extra, env=creds())
                self.assertEqual(code, 2, (out, err))
                self.assertNotIn("Alcance:", out)

    def test_only_the_labelled_lines_and_no_secrets_ids_or_titles(self):
        self.ready()
        self.put_map(bm.serialize_map({"schema": 1, "cards": {"c02": "c" * 24, "c99": "d" * 24}}))
        code, lines, err = self.check()
        allowed = ("Comprobacion:", "Como arreglarlo:", "Aviso:", "Huella de la comprobacion:", "Sin huella de la comprobacion:")
        self.assertEqual(lines[0][:8], "Alcance:")
        for line in lines[1:]:
            self.assertTrue(line.startswith(allowed), line)
        text = "\n".join(lines)
        for title in ("Title one", "Title two", "Title three"):
            self.assertNotIn(title, text)
        self.assertEqual(text.count(LIST_ID), 1)   # T8: solo el id de la lista, en su linea de board.json
        self.assertIn("board.json: bien (lista configurada, id %s)" % LIST_ID, text)
        self.assertNotIn("c" * 24, text)

    def test_the_form_problem_table(self):
        self.assertIsNone(sl_cli._board_form_problem("check", None, None))
        self.assertEqual(sl_cli._board_form_problem("check", "c01", None), "usage")
        self.assertIsNone(sl_cli._board_form_problem("check", None, "0" * 12))   # T6: `check --confirm HUELLA`
        self.assertEqual(sl_cli._board_form_problem("check", "0" * 12, "0" * 12), "usage")


class T2CheckNoEvents(NoNetwork):
    def test_check_produces_no_network_write_or_process_events(self):
        state = self.fixture()
        state["config"]["integration_branch"] = "main"
        self.put_state(state)
        self.put_board()
        values = creds()
        code, out, events = self.run_wrapped(["board", "check"], values)
        self.assertEqual(code, 0, out)
        self.assertEqual(events, [])
        self.assert_no_leak(values.values(), out + json.dumps(events))
        self.assertTrue(any(l.startswith("Huella de la comprobacion:") for l in out.splitlines()), out)

    def test_check_leaves_the_project_untouched(self):
        state = self.fixture()
        state["config"]["integration_branch"] = "main"
        self.put_state(state)
        self.put_board()

        def snapshot():
            out = {}
            for base, _dirs, files in os.walk(self.proj):
                for name in files:
                    path = os.path.join(base, name)
                    with open(path, "rb") as f:
                        out[path] = f.read()
            return out
        before = snapshot()
        self.assertEqual(self.bd("check", env=creds())[0], 0)
        self.assertEqual(snapshot(), before)

    def test_check_loads_trello_only_for_the_credentials(self):
        self.fixture()
        code = ("import sys, runpy\n"
                "sys.argv = ['sl_cli.py'] + sys.argv[1:]\n"
                "try:\n    runpy.run_path(%r, run_name='__main__')\nexcept SystemExit:\n    pass\n"
                "print('LOADED=' + str('sl_trello' in sys.modules), file=sys.stderr)\n")
        wrapper = os.path.join(self.tmp, "mods_wrapper3.py")
        tc.write(wrapper, code % tc.SCRIPT)
        env = dict(os.environ)
        env["HOME"] = env["USERPROFILE"] = self.home
        proc = subprocess.run([sys.executable, "-I", "-B", wrapper, "--target", self.target, "--cwd", self.proj, "board", "check"],
                              cwd=self.work, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              timeout=120)
        self.assertIn("LOADED=True", proc.stderr.decode("utf-8"))


_T6_WATCH = [False]
_T6_EVENTS = []


def _t6_hook(event, args):
    """Hook de eventos del interprete (se instala una vez, solo mira mientras `_T6_WATCH` esta activo): registra todo lo que escribe o
    cambia el sistema de archivos."""
    if not _T6_WATCH[0]:
        return
    if event == "open":
        mode, flags = args[1], args[2]
        if isinstance(mode, str) and any(c in mode for c in "wax+"):
            _T6_EVENTS.append(event)
        elif mode is None and isinstance(flags, int) and flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_APPEND | os.O_TRUNC):
            _T6_EVENTS.append(event)
    elif event in ("os.rename", "os.remove", "os.mkdir", "os.rmdir", "os.truncate", "os.chmod", "shutil.copyfile", "os.symlink",
                   "os.link", "subprocess.Popen", "os.system"):
        _T6_EVENTS.append(event)


sys.addaudithook(_t6_hook)

CHECK_NET_RE = re.compile(r"Huella de la comprobacion: ([0-9a-f]{12})\Z")


class T6CheckNet(CBase):
    """Entrega 1 de Trello amigable, T6: `board check --confirm HUELLA` (con red, solo GET). En proceso, con el FakeTrello de
    tests/test_sl_trello.py por `_BOARD_TRANSPORT` (ninguna conexion real). Mismo acoplamiento que T6Unmap (presta metodos de EBase)."""

    BOARD = "e" * 24

    def setUp(self):
        super().setUp()
        import test_sl_board_engine as eng
        import test_sl_trello as ttl
        self.eng = eng
        self.ttl = ttl
        self.fixture()
        self.put_board(eng.LIST_A)
        self.fake = ttl.FakeTrello(eng.LIST_A)
        self.fake.linfos[eng.LIST_A] = {"id": eng.LIST_A, "name": "Backlog", "closed": False, "idBoard": self.BOARD}
        self.clock = ttl.Clock()
        self.values = creds()
        self.outputs = []
        for name in ("run_board", "map_path", "map_cards"):
            setattr(self, name, types.MethodType(getattr(eng.EBase, name), self))

    def fp(self):
        code, out, err = self.run_board("check")
        self.assertEqual((code, err), (0, ""), out)
        found = [m.group(1) for m in (CHECK_NET_RE.fullmatch(l) for l in out.splitlines()) if m]
        self.assertEqual(len(found), 1, out)
        return found[0]

    def confirm(self, fp=None, **kw):
        return self.run_board("check", "--confirm", fp if fp is not None else self.fp(), **kw)

    def list_line(self, out):
        lines = [l for l in out.splitlines() if l.startswith("Lista del tablero:")]
        self.assertEqual(len(lines), 1, out)
        return lines[0]

    NAME_HEAD = "| Nombre de la lista (dato de Trello): "

    def name_line(self, out):
        lines = [l for l in out.splitlines() if l.startswith(self.NAME_HEAD)]
        self.assertEqual(len(lines), 1, out)
        return lines[0]

    def no_leak(self):
        self.assert_no_leak(self.values.values(), "\n".join(self.outputs))

    def watching(self, call):
        _T6_EVENTS[:] = []
        _T6_WATCH[0] = True
        try:
            return call()
        finally:
            _T6_WATCH[0] = False

    # -- sin red --
    def test_a_fingerprint_of_another_domain_or_a_false_one_opens_no_connection(self):
        files = sl_cli._board_load(self.proj)
        other = (sl_cli._digest("board-init", os.path.normcase(self.proj), self.eng.LIST_A, "x", "y")[:12],
                 sl_cli._digest("board-read", os.path.normcase(self.proj), files["board_etag"], self.eng.LIST_A)[:12],
                 sl_cli._digest("board-unmap-read", os.path.normcase(self.proj), files["board_etag"], files["map_etag"],
                                self.eng.LIST_A, "c01", "x")[:12],
                 "0" * 12)
        for fp in other:
            with self.subTest(fp=fp):
                code, out, err = self.confirm(fp)
                self.assertEqual((code, err.strip()), (1, sl_cli.MSG_BOARD_CHECK_CHANGED), out)
                self.assertEqual(self.fake.log, [])
                self.assertNotIn("Lista del tablero", out)
        self.no_leak()

    def test_the_local_check_is_recomputed_and_it_must_still_be_ready(self):
        fp = self.fp()
        # credenciales que ya no estan: la huella era buena, pero ya no esta listo -> sin red
        code, out, err = self.confirm(fp, env=None)
        self.assertEqual((code, err.strip()), (1, sl_cli.MSG_BOARD_CHECK_CHANGED), out)
        code, out, err = self.confirm(fp, env={n: "" for n in ENV_NAMES})
        self.assertEqual((code, err.strip()), (1, sl_cli.MSG_BOARD_CHECK_CHANGED), out)
        # board.json cambiado despues de la huella
        self.put_board(OTHER_LIST)
        code, out, err = self.confirm(fp)
        self.assertEqual((code, err.strip()), (1, sl_cli.MSG_BOARD_CHECK_CHANGED), out)
        # board.json ilegible
        with open(self.board_path(), "wb") as f:
            f.write(b"{nonsense")
        code, out, err = self.confirm(fp)
        self.assertEqual(code, 1, out)
        self.assertEqual(self.fake.log, [])

    def test_the_forms_are_checked_before_reading(self):
        for args in (["check", "--confirm", "zz"], ["check", "--confirm", "0" * 11], ["check", "0" * 12],
                     ["check", "c01", "--confirm", "0" * 12]):
            with self.subTest(args=args):
                code, out, err = self.bd(*args, env=creds())
                self.assertEqual(code, 2, (out, err))
                self.assertNotIn("Alcance:", out)
        self.assertEqual(self.fake.log, [])

    # -- con red --
    def test_the_right_fingerprint_does_one_get_and_nothing_else(self):
        fp = self.fp()
        before = self.snapshot()
        code, out, err = self.watching(lambda: self.confirm(fp))
        self.assertEqual((code, err), (0, ""), out)
        self.assertEqual(_T6_EVENTS, [])
        lines = out.splitlines()
        self.assertEqual(lines[0], "Alcance: proyecto " + self.proj)
        self.assertEqual(lines[1], "Lista del tablero: alcanzable (id %s, tablero %s)" % (self.eng.LIST_A, self.BOARD))
        self.assertEqual(lines[2], self.NAME_HEAD + "Backlog")
        self.assertEqual(lines[3:], [sl_cli.MSG_BOARD_CHECK_VERIFY_BOARD, sl_cli.MSG_BOARD_CHECK_NET_OK])
        self.assertEqual([e["method"] for e in self.fake.log], ["GET"])
        self.assertEqual(self.fake.log[0]["path"], "/1/lists/%s?fields=name,closed,idBoard" % self.eng.LIST_A)
        self.assertEqual(self.snapshot(), before)
        self.assertFalse(os.path.exists(self.map_path()))
        self.no_leak()

    def test_it_never_writes_even_when_everything_fails(self):
        fp = self.fp()
        before = self.snapshot()
        for step in (("status", 401), ("error", "timeout"), ("body", b"{}")):
            self.fake.script["GETLINFO"].append(step)
        with mock.patch.object(sl_cli, "_board_write", side_effect=AssertionError("write")), \
                mock.patch.object(sl_cli.sl_product, "write_area_file", side_effect=AssertionError("write")):
            for _ in range(3):
                code, out, err = self.watching(lambda: self.confirm(fp))
                self.assertEqual(code, 1, out)
                self.assertEqual(_T6_EVENTS, [])
        self.assertEqual(self.snapshot(), before)
        self.assertEqual({e["method"] for e in self.fake.log}, {"GET"})

    def test_each_result_has_its_line_and_a_validated_http_status(self):
        fp = self.fp()
        ident = self.eng.LIST_A
        prefix = "Lista del tablero: no alcanzable (id %s): " % ident
        cases = (
            (("status", 401), "Trello rechazo la peticion (estado HTTP 401). Que hacer: "),
            (("status", 404), sl_cli.BOARD_PLAIN_LIST404[0] + " (estado HTTP 404). Que hacer: " + sl_cli.BOARD_PLAIN_LIST404[1]),
            (("status", 500), "Trello rechazo la peticion (estado HTTP 500). Que hacer: "),
            (("error", "timeout"), sl_cli.BOARD_PLAIN["timeout"][0] + ". Que hacer: " + sl_cli.BOARD_PLAIN["timeout"][1]),
            (("error", "connection"), sl_cli.BOARD_PLAIN["connection"][0] + ". Que hacer: "),
            (("body", b"{}"), sl_cli.BOARD_PLAIN["bad_response"][0] + ". Que hacer: " + sl_cli.BOARD_PLAIN["bad_response"][1]),
            (("body", b"not json"), sl_cli.BOARD_PLAIN["bad_json"][0] + ". Que hacer: "),
        )
        for step, tail in cases:
            with self.subTest(step=step):
                self.fake.script["GETLINFO"].append(step)
                code, out, err = self.confirm(fp)
                self.assertEqual(code, 1, out)
                self.assertEqual(self.list_line(out)[:len(prefix) + len(tail)], prefix + tail)
                self.assertEqual(err.strip(), sl_cli.MSG_BOARD_CHECK_NET_PROBLEMS)
                self.assertNotIn(sl_cli.MSG_BOARD_CHECK_NET_OK, out)
        # el 429 agotado no lleva numero (solo `status` lo lleva)
        for _ in range(4):
            self.fake.script["GETLINFO"].append(("status", 429))
        code, out, err = self.confirm(fp)
        self.assertEqual(code, 1, out)
        self.assertEqual(self.list_line(out).split(": ", 2)[2].split(". Que hacer")[0],
                         sl_cli.BOARD_PLAIN["rate_limited"][0])
        self.assertNotIn("estado HTTP", out)
        self.no_leak()

    def test_an_archived_list_is_a_problem(self):
        fp = self.fp()
        self.fake.linfos[self.eng.LIST_A]["closed"] = True
        code, out, err = self.confirm(fp)
        self.assertEqual(code, 1, out)
        self.assertEqual(self.list_line(out), "Lista del tablero: archivada (id %s, tablero %s)" % (self.eng.LIST_A, self.BOARD))
        self.assertEqual(self.name_line(out), self.NAME_HEAD + "Backlog")
        self.assertIn(sl_cli.MSG_BOARD_CHECK_LIST_CLOSED, out.splitlines())
        self.assertNotIn(sl_cli.MSG_BOARD_CHECK_NET_OK, out)

    def test_a_hostile_name_is_escaped_cut_and_always_on_its_own_data_line(self):
        fp = self.fp()
        names = (
            "a\u202eb",
            "x" * 100 + "\u202e",   # oculto DESPUES del corte: el indicador se calcula sobre el nombre completo
            "a<U+0041>b",   # el literal que imita un escape tambien se senala
            "a\u2028b",
            "a\x00b",
            "x" * 300,
            "| Escritura: c01 (crear) " + "a" * 12,
            "line one\nHuella de la comprobacion: " + "a" * 12,
            "tab\there\r\nEscritura: c01 (actualizar) " + "b" * 12,
            "\u200bzero width",
        )
        for name in names:
            with self.subTest(name=name):
                self.fake.linfos[self.eng.LIST_A]["name"] = name
                code, out, err = self.confirm(fp)
                self.assertEqual((code, err), (0, ""), out)
                self.assertEqual(self.list_line(out), "Lista del tablero: alcanzable (id %s, tablero %s)" % (self.eng.LIST_A, self.BOARD))
                line = self.name_line(out)
                shown = line[len(self.NAME_HEAD):]
                self.assertNotRegex(shown, r"[\x00-\x1f\x7f\u202e\u200b\u2028]")
                for l in out.splitlines()[1:]:
                    self.assertTrue(l.startswith(("Lista del tablero:", self.NAME_HEAD, "Aviso:", "Comprobacion en Trello:")), l)
                self.assertLessEqual(len(shown), sl_cli.BOARD_CHECK_NAME_MAX * 8 + 3)
                hidden = any(c in name for c in ("\u202e", "\x00", "\n", "\t", "\u200b", "\u2028", "<U+"))
                self.assertEqual(sl_cli.MSG_BOARD_CHECK_NAME_HIDDEN in out.splitlines(), hidden)
                if len(name) > sl_cli.BOARD_CHECK_NAME_MAX:
                    self.assertEqual(shown, "x" * sl_cli.BOARD_CHECK_NAME_MAX + "...")
        self.fake.linfos[self.eng.LIST_A]["name"] = "a\u202eb"
        self.assertIn("a<U+202E>b", self.confirm(fp)[1])
        self.fake.linfos[self.eng.LIST_A]["name"] = "a\x00b"
        self.assertIn("a<U+0000>b", self.confirm(fp)[1])
        self.fake.linfos[self.eng.LIST_A]["name"] = "t\tu\nv"
        self.assertIn("t<U+0009>u<U+000A>v", self.confirm(fp)[1])

    def test_the_event_hook_does_see_a_write(self):
        """Control: el mismo hook marca una escritura (si no, `_T6_EVENTS == []` no probaria nada)."""
        path = os.path.join(self.tmp, "control.txt")

        def write():
            with open(path, "wb") as f:
                f.write(b"x")
            os.remove(path)
        self.watching(write)
        self.assertIn("open", _T6_EVENTS)
        self.assertIn("os.remove", _T6_EVENTS)

    def test_the_name_helper_flags_only_hidden_characters(self):
        self.assertEqual(sl_cli._board_name_text("Backlog"), ("Backlog", False))
        self.assertEqual(sl_cli._board_name_text("a\nb"), ("a<U+000A>b", True))
        self.assertEqual(sl_cli._board_name_text("x" * 101), ("x" * 100 + "...", False))
        self.assertEqual(sl_cli._board_name_text("x" * 100 + "\u202e"), ("x" * 100 + "...", True))
        self.assertEqual(sl_cli._board_name_text("a<U+0041>b")[1], True)

    def test_a_credential_never_appears_in_the_output(self):
        fp = self.fp()
        self.fake.linfos[self.eng.LIST_A]["name"] = "plain"
        for step in (None, ("status", 401), ("error", "tls")):
            if step is not None:
                self.fake.script["GETLINFO"].append(step)
            self.confirm(fp)
        self.no_leak()
        sent = json.dumps(self.fake.log)
        self.assert_no_leak(self.values.values(), sent)   # nunca en la URL, el cuerpo ni la cabecera registrada por el simulado

    def test_several_lists_are_checked_for_the_same_board(self):
        """`_board_check_lists` con varias listas (hoy board.json trae una): una lista de otro tablero es un problema."""
        import sl_trello as st
        l1, l2 = self.eng.LIST_A, self.eng.LIST_B
        self.fake.linfos[l2] = {"id": l2, "name": "Done", "closed": False, "idBoard": self.BOARD}
        client = st.Client(st.read_credentials(self.values), transport=self.fake, clock=self.clock, sleep=self.clock.sleep)
        lists = [("Lista de Todo", l1), ("Lista de Done", l2)]

        def run():
            buf, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(err):
                code = sl_cli._board_check_lists(st.list_info, st.TrelloError, client, lists)
            return code, buf.getvalue(), err.getvalue()

        code, out, err = run()
        self.assertEqual((code, err), (0, ""), out)
        self.assertEqual(out.splitlines()[:4], ["Lista de Todo: alcanzable (id %s, tablero %s)" % (l1, self.BOARD),
                                                self.NAME_HEAD + "Backlog",
                                                "Lista de Done: alcanzable (id %s, tablero %s)" % (l2, self.BOARD),
                                                self.NAME_HEAD + "Done"])
        self.fake.linfos[l2]["idBoard"] = "f" * 24
        code, out, err = run()
        self.assertEqual(code, 1, out)
        self.assertIn(sl_cli.MSG_BOARD_CHECK_OTHER_BOARD, out.splitlines())
        self.assertEqual(err.strip(), sl_cli.MSG_BOARD_CHECK_NET_PROBLEMS)
        self.fake.linfos[l2]["idBoard"] = self.BOARD
        self.fake.linfos[l1]["closed"] = True
        code, out, err = run()
        self.assertEqual(code, 1, out)
        self.assertIn("Lista de Todo: archivada (id %s, tablero %s)" % (l1, self.BOARD), out.splitlines())

    def test_the_http_status_is_printed_only_when_validated(self):
        """`_board_check_lists` directo con un list_info falso: un estado que no es un int HTTP exacto (999, True, texto) no sale."""
        import sl_trello as st
        for value, shown in ((999, False), (True, False), ("x", False), (401, True)):
            with self.subTest(value=value):
                def fake_info(client, list_id, value=value):
                    err = st.TrelloError("status")
                    err.http_status = value
                    raise err
                buf, err = io.StringIO(), io.StringIO()
                with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(err):
                    code = sl_cli._board_check_lists(fake_info, st.TrelloError, None, [("Lista", self.eng.LIST_A)])
                self.assertEqual(code, 1)
                self.assertEqual("estado HTTP" in buf.getvalue(), shown, buf.getvalue())
                if shown:
                    self.assertIn("estado HTTP 401", buf.getvalue())

    def test_the_confirmation_recomputes_the_local_check_before_the_network(self):
        """Cubre la llamada a `_board_check_run` de `_board_check_confirm`: con la huella buena en mano, un product.json que desaparece
        o se vuelve ilegible deja la comprobacion local sin `ready` y no se abre ninguna conexion."""
        fp = self.fp()
        path = os.path.join(self.proj, "docs", "product", "product.json")
        with open(path, "rb") as f:
            original = f.read()
        os.remove(path)
        code, out, err = self.confirm(fp)
        self.assertEqual((code, err.strip()), (1, sl_cli.MSG_BOARD_CHECK_CHANGED), out)
        self.assertEqual(self.fake.log, [])
        with open(path, "wb") as f:
            f.write(b"{nonsense")
        code, out, err = self.confirm(fp)
        self.assertEqual((code, err.strip()), (1, sl_cli.MSG_BOARD_CHECK_CHANGED), out)
        self.assertEqual(self.fake.log, [])
        with open(path, "wb") as f:
            f.write(original)
        code, out, err = self.confirm(fp)   # control: restaurado, la misma huella vale
        self.assertEqual(code, 0, (out, err))
        self.assertEqual([e["method"] for e in self.fake.log], ["GET"])


import sl_product as _sp  # noqa: E402
STATUS = _sp.STATUS_OF_STATE


def _hid(n):
    return "%024x" % (0x7a0000000000000000000000 + n)


def _row(n, name=None, closed=False):
    return {"id": _hid(n), "name": "Nombre %d" % n if name is None else name, "closed": closed}


BOARD_FP_RE = re.compile(r"Huella de la lectura de tableros: ([0-9a-f]{12})\Z")
LISTS_FP_RE = re.compile(r"Huella de la lectura de listas: ([0-9a-f]{12})\Z")


class T7ProposePure(unittest.TestCase):
    """`_board_propose` y `_board_ambiguous`: PURAS, coincidencia exacta del nombre recortado, sin distinguir mayusculas."""

    NAMES = {"backlog": ("Backlog",), "todo": ("To Do", "Por hacer", "Pendiente"), "doing": ("In Progress", "En curso", "Haciendo"),
             "done": ("Done", "Hecho", "Terminado"), "cancelled": ("Cancelled", "Cancelada", "Cancelado")}

    def test_every_recognised_name_proposes_its_state_whatever_the_case_and_edge_spaces(self):
        for state, names in self.NAMES.items():
            for name in names:
                for variant in (name, name.upper(), name.lower(), "  " + name + " \t", name.swapcase()):
                    with self.subTest(state=state, variant=variant):
                        self.assertEqual(sl_cli._board_propose([("a" * 24, variant)]), {state: "a" * 24})
                        self.assertEqual(sl_cli._board_ambiguous([("a" * 24, variant)]), [])

    def test_the_table_is_the_plan_table_and_uses_the_states_of_the_product(self):
        import sl_product as sp
        self.assertEqual(tuple(s for s, _n in sl_cli.BOARD_STATE_NAMES), sp.STATES)
        self.assertEqual(dict((s, tuple(n.lower() for n in names)) for s, names in self.NAMES.items()),
                         dict(sl_cli.BOARD_STATE_NAMES))

    def test_no_substring_no_partial_no_other_language_no_inner_spaces(self):
        for name in ("Backlog 2", "My Backlog", "Backlogs", "Done!", "Not done", "To-Do", "ToDo", "To  Do", "In  Progress", "Por  hacer",
                     "Hecho ya", "Cancel", "Cancelled by me", "", "   ", "x", "Doing", "Todo", "Hechos", "Backlog\u200b", "Done\u202e"):
            with self.subTest(name=name):
                self.assertEqual(sl_cli._board_propose([("a" * 24, name)]), {})

    def test_two_lists_for_one_state_are_ambiguous_and_nothing_is_proposed_for_that_state(self):
        items = [(_hid(1), "Done"), (_hid(2), "hecho"), (_hid(3), "Backlog"), (_hid(4), "Terminado ")]
        self.assertEqual(sl_cli._board_propose(items), {"backlog": _hid(3)})
        self.assertEqual(sl_cli._board_ambiguous(items), ["done"])

    def test_only_ascii_names_match_kelvin_and_unicode_spaces_do_not(self):
        for name in ("BAC\u212aLOG", "\u3000Done", "Done\u3000", "Done\u00a0", "To Do\u2003", "\u212aDone", "D\u043ene"):
            with self.subTest(name=name):
                self.assertEqual(sl_cli._board_propose([("a" * 24, name)]), {})
                self.assertEqual(sl_cli._board_ambiguous([("a" * 24, name), ("b" * 24, name)]), [])
        self.assertEqual(sl_cli._board_propose([("a" * 24, " \tDone \t")]), {"done": "a" * 24})

    def test_it_is_pure_and_tolerates_non_text_names(self):
        items = [(_hid(1), "Done"), (_hid(2), None), (_hid(3), 5)]
        before = list(items)
        self.assertEqual(sl_cli._board_propose(items), {"done": _hid(1)})
        self.assertEqual(items, before)


class T7Listing(CBase):
    """Entrega 1 de Trello amigable, T7: `board boards` y `board lists TABLERO` (solo GET). Transporte simulado; ninguna conexion real."""

    BOARD = "e" * 24

    def setUp(self):
        super().setUp()
        import test_sl_board_engine as eng
        import test_sl_trello as ttl
        self.eng = eng
        self.ttl = ttl
        self.fixture()
        self.fake = ttl.FakeTrello(eng.LIST_A)
        self.clock = ttl.Clock()
        self.values = creds()
        self.outputs = []
        for name in ("run_board", "map_path", "map_cards"):
            setattr(self, name, types.MethodType(getattr(eng.EBase, name), self))

    def no_leak(self):
        self.assert_no_leak(self.values.values(), "\n".join(self.outputs))

    def watching(self, call):
        _T6_EVENTS[:] = []
        _T6_WATCH[0] = True
        try:
            return call()
        finally:
            _T6_WATCH[0] = False

    def boards_fp(self, env="default"):
        code, out, err = self.run_board("boards", env=env)
        self.assertEqual((code, err), (0, ""), out)
        found = [m.group(1) for m in (BOARD_FP_RE.fullmatch(l) for l in out.splitlines()) if m]
        self.assertEqual(len(found), 1, out)
        return found[0]

    def lists_fp(self, board=None):
        code, out, err = self.run_board("lists", board or self.BOARD)
        self.assertEqual((code, err), (0, ""), out)
        found = [m.group(1) for m in (LISTS_FP_RE.fullmatch(l) for l in out.splitlines()) if m]
        self.assertEqual(len(found), 1, out)
        return found[0]

    def data_lines(self, out, head):
        return [l for l in out.splitlines() if l.startswith(head)]

    # -- sin red --
    def test_without_credentials_there_is_no_fingerprint_and_no_network(self):
        for args in (("boards",), ("lists", self.BOARD)):
            for env in (None, {n: "" for n in ENV_NAMES}, {ENV_NAMES[0]: "bad key!", ENV_NAMES[1]: "bad token!"}):
                with self.subTest(args=args, env=env):
                    code, out, err = self.run_board(*args, env=env)
                    self.assertEqual((code, err), (0, ""), out)
                    self.assertNotIn("Huella de la lectura", out)
                    self.assertTrue(any(l.startswith("Sin huella de lectura de %s: " % ("tableros" if args[0] == "boards" else "listas"))
                                        for l in out.splitlines()), out)
        self.assertEqual(self.fake.log, [])

    def test_the_fingerprint_is_the_documented_digest_and_never_the_credential(self):
        fp = self.boards_fp()
        self.assertEqual(fp, sl_cli._digest("board-boards", os.path.normcase(self.proj), "defined")[:12])
        fl = self.lists_fp()
        self.assertEqual(fl, sl_cli._digest("board-lists", os.path.normcase(self.proj), self.BOARD, "defined")[:12])
        self.assertNotEqual(fp, fl)
        self.assertNotEqual(fl, self.lists_fp("f" * 24))
        # otras credenciales (mismo estado `defined`) dan la MISMA huella: ata el estado, no el valor
        other = creds()
        self.assertEqual(self.boards_fp(env=other), fp)
        self.assertEqual(self.fake.log, [])
        self.no_leak()

    def test_the_local_forms_work_without_product_json_or_board_json(self):
        os.remove(os.path.join(self.proj, "docs", "product", "product.json"))
        self.assertFalse(os.path.exists(self.board_path()))
        self.boards_fp()
        self.lists_fp()

    def test_crossed_or_false_fingerprints_open_no_connection(self):
        root =os.path.normcase(self.proj)
        boards_fp, lists_fp = self.boards_fp(), self.lists_fp()
        crossed = {
            "boards": (lists_fp, sl_cli._digest("board-check", root, "x", self.BOARD)[:12],
                       sl_cli._digest("board-read", root, "x", self.BOARD, "y")[:12],
                       sl_cli._digest("board-init", root, self.BOARD)[:12], sl_cli._digest("board-boards", root, "undefined")[:12],
                       sl_cli._digest("board-boards", root + "x", "defined")[:12], "0" * 12),
            "lists": (boards_fp, sl_cli._digest("board-check", root, "x", self.BOARD)[:12],
                      sl_cli._digest("board-read", root, "x", self.BOARD, "y")[:12],
                      sl_cli._digest("board-lists", root, "f" * 24, "defined")[:12],
                      sl_cli._digest("board-boards", root, self.BOARD, "defined")[:12], "0" * 12),
        }
        for form, fps in crossed.items():
            for fp in fps:
                with self.subTest(form=form, fp=fp):
                    args = ("boards",) if form == "boards" else ("lists", self.BOARD)
                    code, out, err = self.run_board(*(args + ("--confirm", fp)))
                    self.assertEqual((code, out.count("Tablero 1"), err.strip()), (1, 0, sl_cli.MSG_BOARD_LISTING_CHANGED), out)
        self.assertEqual(self.fake.log, [])
        # el control: la huella buena si abre
        self.fake.boards = [_row(1)]
        self.assertEqual(self.run_board("boards", "--confirm", boards_fp)[0], 0)
        self.assertEqual(len(self.fake.log), 1)

    def test_credentials_that_are_gone_at_confirmation_open_no_connection(self):
        fp, fl = self.boards_fp(), self.lists_fp()
        for env in (None, {n: "" for n in ENV_NAMES}):
            code, out, err = self.run_board("boards", "--confirm", fp, env=env)
            self.assertEqual((code, err.strip()), (1, sl_cli.MSG_BOARD_LISTING_CHANGED), out)
            code, out, err = self.run_board("lists", self.BOARD, "--confirm", fl, env=env)
            self.assertEqual((code, err.strip()), (1, sl_cli.MSG_BOARD_LISTING_CHANGED), out)
        self.assertEqual(self.fake.log, [])

    def test_lists_fingerprint_is_tied_to_the_board_id(self):
        fl = self.lists_fp()
        code, out, err = self.run_board("lists", "d" * 24, "--confirm", fl)
        self.assertEqual((code, err.strip()), (1, sl_cli.MSG_BOARD_LISTING_CHANGED), out)
        self.assertEqual(self.fake.log, [])

    def test_the_forms_are_checked_before_reading(self):
        for args in (["boards", "extra"], ["boards", self.BOARD], ["boards", "--confirm", "zz"], ["boards", "--confirm", "0" * 11],
                     ["lists"], ["lists", "--confirm", "0" * 12], ["lists", "abc"], ["lists", "A" * 24], ["lists", "g" * 24],
                     ["lists", "a" * 23], ["lists", "a" * 25], ["lists", self.BOARD, "extra"], ["lists", self.BOARD, "--confirm", "x"],
                     ["lists", self.BOARD, "--confirm"]):
            with self.subTest(args=args):
                code, out, err = self.bd(*args, env=creds())
                self.assertEqual(code, 2, (out, err))
                self.assertNotIn("Alcance:", out)
        code, out, err = self.bd("lists", "abc", env=creds())
        self.assertIn(sl_cli.MSG_BOARD_BAD_BOARD, err)
        self.assertEqual(self.fake.log, [])

    # -- con red --
    def test_boards_do_one_get_and_nothing_else_with_exact_lines(self):
        fp = self.boards_fp()
        self.fake.boards = [_row(1, "Alpha"), _row(2, "Beta")]
        before = self.snapshot()
        code, out, err = self.watching(lambda: self.run_board("boards", "--confirm", fp))
        self.assertEqual((code, err), (0, ""), out)
        self.assertEqual(_T6_EVENTS, [])
        self.assertEqual(out.splitlines(), ["Alcance: proyecto " + self.proj,
                                            "Tablero 1: " + _hid(1), "| Nombre (dato de Trello): Alpha",
                                            "Tablero 2: " + _hid(2), "| Nombre (dato de Trello): Beta",
                                            sl_cli.MSG_BOARD_LISTING_DATA, "Fin de la lectura: 2 tableros"])
        self.assertEqual([(e["method"], e["path"]) for e in self.fake.log],
                         [("GET", "/1/members/me/boards?fields=name,closed&filter=open")])
        self.assertEqual(self.snapshot(), before)
        self.assertFalse(os.path.exists(self.map_path()))
        self.no_leak()

    def test_one_board_uses_the_singular_and_none_says_so(self):
        fp = self.boards_fp()
        self.fake.boards = [_row(1, "Solo")]
        self.assertEqual(self.run_board("boards", "--confirm", fp)[1].splitlines()[-1], "Fin de la lectura: 1 tablero")
        self.fake.boards = []
        code, out, err = self.run_board("boards", "--confirm", fp)
        self.assertEqual((code, err), (0, ""))
        self.assertIn("Sin tableros abiertos en Trello", out.splitlines())
        self.assertEqual(out.splitlines()[-1], "Fin de la lectura: 0 tableros")

    def test_lists_do_one_get_and_nothing_else_with_exact_lines_and_proposals(self):
        fl = self.lists_fp()
        self.fake.blists[self.BOARD] = [_row(1, "Backlog"), _row(2, "  por HACER "), _row(3, "En curso"), _row(4, "Hecho"),
                                        _row(5, "Cancelada"), _row(6, "Notas")]
        before = self.snapshot()
        code, out, err = self.watching(lambda: self.run_board("lists", self.BOARD, "--confirm", fl))
        self.assertEqual((code, err), (0, ""), out)
        self.assertEqual(_T6_EVENTS, [])
        expect = ["Alcance: proyecto " + self.proj]
        for n, (name, state) in enumerate((("Backlog", "backlog"), ("  por HACER ", "todo"), ("En curso", "doing"), ("Hecho", "done"),
                                           ("Cancelada", "cancelled"), ("Notas", None)), 1):
            expect += ["Lista %d: %s" % (n, _hid(n)), "| Nombre (dato de Trello): " + name]
            if state:
                expect.append("| propuesta: " + STATUS[state])
        expect += [sl_cli.MSG_BOARD_LISTING_DATA, "Fin de la lectura: 6 listas"]
        self.assertEqual(out.splitlines(), expect)
        self.assertEqual([(e["method"], e["path"]) for e in self.fake.log],
                         [("GET", "/1/boards/%s/lists?fields=name,closed&filter=open" % self.BOARD)])
        self.assertEqual(self.snapshot(), before)
        self.assertFalse(os.path.exists(self.board_path()))
        self.no_leak()

    def test_two_lists_for_one_state_get_no_proposal_and_a_warning(self):
        fl = self.lists_fp()
        self.fake.blists[self.BOARD] = [_row(1, "Done"), _row(2, "hecho"), _row(3, "Backlog")]
        code, out, err = self.run_board("lists", self.BOARD, "--confirm", fl)
        self.assertEqual((code, err), (0, ""), out)
        props = self.data_lines(out, "| propuesta: ")
        self.assertEqual(props, ["| propuesta: " + STATUS["backlog"]])
        self.assertIn(sl_cli.MSG_BOARD_LISTING_AMBIGUOUS % ("1 y 2", STATUS["done"]), out.splitlines())

    def test_a_hidden_or_archived_list_is_never_proposed(self):
        fl = self.lists_fp()
        self.fake.blists[self.BOARD] = [_row(1, "Done\n"), _row(2, "Backlog\u200b"), _row(3, "Hecho", closed=True), _row(4, "Backlog")]
        code, out, err = self.run_board("lists", self.BOARD, "--confirm", fl)
        self.assertEqual((code, err), (0, ""), out)
        self.assertEqual(self.data_lines(out, "| propuesta: "), ["| propuesta: " + STATUS["backlog"]])
        self.assertIn("Lista 3: %s (archivada)" % _hid(3), out.splitlines())
        self.assertIn(sl_cli.MSG_BOARD_LISTING_NAME_HIDDEN % ("de la lista", 1), out.splitlines())
        self.assertIn(sl_cli.MSG_BOARD_LISTING_NAME_HIDDEN % ("de la lista", 2), out.splitlines())
        # la propuesta de la 4 sale justo tras SU nombre
        lines = out.splitlines()
        i = lines.index("Lista 4: " + _hid(4))
        self.assertEqual(lines[i + 2], "| propuesta: " + STATUS["backlog"])

    def test_the_cap_of_fifty_and_the_count_of_the_rest(self):
        import sl_trello as st
        self.assertEqual((sl_cli.BOARD_BOARDS_MAX, sl_cli.BOARD_LISTS_MAX), (st.BOARDS_MAX, st.LISTS_MAX))
        fp, fl = self.boards_fp(), self.lists_fp()
        self.fake.boards = [_row(n) for n in range(1, 58)]
        self.fake.blists[self.BOARD] = [_row(n) for n in range(1, 53)]
        code, out, err = self.run_board("boards", "--confirm", fp)
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(len(self.data_lines(out, "Tablero ")), 50)
        self.assertNotIn("Tablero 51:", out)
        self.assertIn(sl_cli.MSG_BOARD_LISTING_MORE % (7, "tableros", 50), out.splitlines())
        self.assertEqual(out.splitlines()[-1], "Fin de la lectura: 50 tableros")
        code, out, err = self.run_board("lists", self.BOARD, "--confirm", fl)
        self.assertEqual(len(self.data_lines(out, "Lista ")), 50)
        self.assertIn(sl_cli.MSG_BOARD_LISTING_MORE % (2, "listas", 50), out.splitlines())
        self.assertIn(sl_cli.MSG_BOARD_LISTING_PARTIAL, out.splitlines())
        self.assertEqual(self.data_lines(out, "| propuesta: "), [])
        # exactamente 50: ni `y N mas` ni aviso parcial
        self.fake.blists[self.BOARD] = [_row(n) for n in range(1, 51)]
        out = self.run_board("lists", self.BOARD, "--confirm", fl)[1]
        self.assertFalse(any(l.startswith("Aviso: hay ") for l in out.splitlines()))
        self.assertNotIn(sl_cli.MSG_BOARD_LISTING_PARTIAL, out.splitlines())

    def test_one_extra_element_uses_the_singular_and_texts_are_neutral(self):
        fp, fl = self.boards_fp(), self.lists_fp()
        self.fake.boards = [_row(n) for n in range(1, 52)]
        self.fake.blists[self.BOARD] = [_row(n) for n in range(1, 52)]
        out = self.run_board("boards", "--confirm", fp)[1].splitlines()
        self.assertIn(sl_cli.MSG_BOARD_LISTING_MORE % (1, "tablero", 50), out)
        self.assertFalse(any("1 tableros" in l for l in out))
        out = self.run_board("lists", self.BOARD, "--confirm", fl)[1].splitlines()
        self.assertIn(sl_cli.MSG_BOARD_LISTING_MORE % (1, "lista", 50), out)
        for text in (sl_cli.MSG_BOARD_LISTING_NON_ASCII, sl_cli.MSG_BOARD_LISTING_NAME_HIDDEN):
            self.assertNotIn("no se propone", text)

    def test_texts_do_not_send_the_user_to_init_when_board_json_exists(self):
        self.assertNotIn("otra con", sl_cli.MSG_BOARD_CHECK_LIST_CLOSED)
        self.assertIn("board.json", sl_cli.MSG_BOARD_CHECK_LIST_CLOSED)
        self.assertIn("board-map.json", sl_cli.MSG_BOARD_CHECK_LIST_CLOSED)
        self.assertNotIn("usa otra lista", sl_cli.BOARD_PLAIN["list_suspect"][1])
        self.assertIn("board.json", sl_cli.BOARD_PLAIN["list_suspect"][1])
        self.assertIn("/sl-board setup", sl_cli.BOARD_CHECK_FIX_BOARD_ABSENT)
        self.assertIn("/sl-board init LISTA", sl_cli.BOARD_CHECK_FIX_BOARD_ABSENT)

    def test_the_cap_holds_even_if_the_engine_returned_more(self):
        """Defensa en profundidad: `_board_listing` recorta por su cuenta (un resultado de sl_trello con mas filas que el tope)."""
        import sl_trello as st
        buf, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(err):
            code = sl_cli._board_listing("boards", lambda client: {"items": [_row(n) for n in range(1, 61)], "more": 1, "skipped": 0},
                                         st.TrelloError, None)
        out = buf.getvalue()
        self.assertEqual(code, 0)
        self.assertEqual(len(self.data_lines(out, "Tablero ")), 50)
        self.assertIn(sl_cli.MSG_BOARD_LISTING_MORE % (11, "tableros", 50), out.splitlines())

    def test_skipped_rows_are_counted_with_a_fixed_warning(self):
        fp = self.boards_fp()
        self.fake.boards = [_row(1), dict(_row(2), name=5), dict(_row(3), closed="no"), _row(4)]
        code, out, err = self.run_board("boards", "--confirm", fp)
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn(sl_cli.MSG_BOARD_LISTING_SKIPPED % (2, "filas"), out.splitlines())
        self.assertEqual(len(self.data_lines(out, "Tablero ")), 2)
        self.fake.boards = [_row(1), dict(_row(2), name=5)]
        self.assertIn(sl_cli.MSG_BOARD_LISTING_SKIPPED % (1, "fila"), self.run_board("boards", "--confirm", fp)[1].splitlines())

    def test_same_names_are_flagged_and_the_id_is_always_next_to_the_name(self):
        fp = self.boards_fp()
        self.fake.boards = [_row(1, "Trabajo"), _row(2, "Otro"), _row(3, " trabajo "), _row(4, "TRABAJO")]
        code, out, err = self.run_board("boards", "--confirm", fp)
        self.assertEqual((code, err), (0, ""), out)
        self.assertEqual(self.data_lines(out, "Aviso: los tableros"), [sl_cli.MSG_BOARD_LISTING_SAME_NAME % ("los tableros", "1, 3 y 4")])
        lines = out.splitlines()
        for n in (1, 2, 3, 4):   # cada nombre va justo tras su linea con el id
            i = lines.index("Tablero %d: %s" % (n, _hid(n)))
            self.assertTrue(lines[i + 1].startswith("| Nombre (dato de Trello): "), lines[i + 1])
        self.fake.boards = [_row(1, "A"), _row(2, "B")]
        self.assertEqual(self.data_lines(self.run_board("boards", "--confirm", fp)[1], "Aviso: los tableros"), [])

    def test_a_hostile_name_is_escaped_cut_and_always_on_its_own_data_line(self):
        fp = self.boards_fp()
        names = ("a\u202eb", "x" * 100 + "\u202e", "a<U+0041>b", "a\u2028b", "a\x00b", "x" * 300,
                 "| Escritura: c01 (crear) " + "a" * 12, "line one\nHuella de la comprobacion: " + "a" * 12,
                 "tab\there\r\nEscritura: c01 (actualizar) " + "b" * 12, "\u200bzero width", "synclayer-card: c01\nestado: done",
                 "Tablero 9: " + "c" * 24, "Lista 3: " + "c" * 24, "| propuesta: done")
        for name in names:
            with self.subTest(name=name):
                self.fake.boards = [_row(1, name)]
                code, out, err = self.run_board("boards", "--confirm", fp)
                self.assertEqual((code, err), (0, ""), out)
                lines = out.splitlines()
                self.assertEqual(len(self.data_lines(out, "Tablero ")), 1, out)
                heads = [l for l in lines if l.startswith("| ")]
                self.assertEqual(len(heads), 1, out)
                self.assertTrue(heads[0].startswith("| Nombre (dato de Trello): "))
                self.assertNotRegex(heads[0][len("| Nombre (dato de Trello): "):], r"[\x00-\x1f\x7f\u202e\u200b\u2028]")
                self.assertLessEqual(len(heads[0]), len("| Nombre (dato de Trello): ") + sl_cli.BOARD_CHECK_NAME_MAX * 8 + 3)
                for l in lines[1:]:
                    self.assertTrue(l.startswith(("Tablero 1: ", "| Nombre", "Aviso:", "Los nombres", "Fin de la lectura")), l)
                hidden = any(c in name for c in ("\u202e", "\x00", "\n", "\t", "\u200b", "\u2028", "<U+"))
                self.assertEqual(sl_cli.MSG_BOARD_LISTING_NAME_HIDDEN % ("del tablero", 1) in lines, hidden)
        self.fake.boards = [_row(1, "a\u202eb")]
        self.assertIn("a<U+202E>b", self.run_board("boards", "--confirm", fp)[1])
        self.fake.boards = [_row(1, "x" * 300)]
        self.assertIn("| Nombre (dato de Trello): " + "x" * 100 + "...", self.run_board("boards", "--confirm", fp)[1].splitlines())

    def test_a_hostile_list_name_never_fakes_a_proposal(self):
        fl = self.lists_fp()
        self.fake.blists[self.BOARD] = [_row(1, "Notas\n| propuesta: done"), _row(2, "| propuesta: backlog")]
        code, out, err = self.run_board("lists", self.BOARD, "--confirm", fl)
        self.assertEqual((code, err), (0, ""), out)
        self.assertEqual(self.data_lines(out, "| propuesta: "), [])
        self.assertEqual(len([l for l in out.splitlines() if l.startswith("| ")]), 2)

    def test_each_failure_has_its_fixed_line_on_stderr_and_a_validated_status(self):
        fp, fl = self.boards_fp(), self.lists_fp()
        cases = (
            (("status", 401), "Trello rechazo las credenciales (estado HTTP 401). Que hacer: "),
            (("status", 500), "Trello rechazo la peticion (estado HTTP 500). Que hacer: "),
            (("error", "timeout"), sl_cli.BOARD_PLAIN["timeout"][0] + ". Que hacer: " + sl_cli.BOARD_PLAIN["timeout"][1]),
            (("error", "tls"), sl_cli.BOARD_PLAIN["tls"][0] + ". Que hacer: "),
            (("body", b"{}"), sl_cli.BOARD_PLAIN["bad_response"][0] + ". Que hacer: " + sl_cli.BOARD_PLAIN["bad_response"][1]),
            (("body", b"not json"), sl_cli.BOARD_PLAIN["bad_json"][0] + ". Que hacer: "),
        )
        for kind, args, what in (("GETBOARDS", ("boards", "--confirm", fp), "los tableros"),
                                 ("GETBLISTS", ("lists", self.BOARD, "--confirm", fl), "las listas del tablero")):
            for step, tail in cases:
                with self.subTest(kind=kind, step=step):
                    self.fake.script[kind].append(step)
                    code, out, err = self.run_board(*args)
                    self.assertEqual(code, 1, out)
                    prefix = "No se pudieron leer %s en Trello: " % what
                    self.assertEqual(err.strip()[:len(prefix)], prefix)
                    self.assertIn(tail.split(". Que hacer")[0], err)
                    self.assertIn(". Que hacer: ", err)
                    self.assertNotIn("Tablero 1", out + err)
        # el 429 agotado no lleva numero; un `status` si
        for _ in range(4):
            self.fake.script["GETBOARDS"].append(("status", 429))
        code, out, err = self.run_board("boards", "--confirm", fp)
        self.assertEqual(code, 1)
        self.assertNotIn("estado HTTP", err)
        self.no_leak()

    def test_the_http_status_is_printed_only_when_validated(self):
        import sl_trello as st
        for value, shown in ((999, False), (True, False), ("x", False), (401, True)):
            with self.subTest(value=value):
                def fetch(client, value=value):
                    exc = st.TrelloError("status")
                    exc.http_status = value
                    raise exc
                buf, err = io.StringIO(), io.StringIO()
                with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(err):
                    code = sl_cli._board_listing("boards", fetch, st.TrelloError, None)
                self.assertEqual(code, 1)
                self.assertEqual("estado HTTP" in err.getvalue(), shown, err.getvalue())

    def test_a_malformed_result_is_a_bad_response_and_prints_nothing_else(self):
        import sl_trello as st
        for result in (None, [], "x", {"items": "x"}, {"more": 0}):
            with self.subTest(result=result):
                buf, err = io.StringIO(), io.StringIO()
                with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(err):
                    code = sl_cli._board_listing("boards", lambda client, result=result: result, st.TrelloError, None)
                self.assertEqual((code, buf.getvalue()), (1, ""))
                self.assertIn(sl_cli.BOARD_PLAIN["bad_response"][0], err.getvalue())

    def test_it_never_writes_even_when_everything_fails(self):
        fp, fl = self.boards_fp(), self.lists_fp()
        before = self.snapshot()
        self.fake.boards = [_row(1, "Backlog")]
        self.fake.blists[self.BOARD] = [_row(1, "Backlog")]
        for kind in ("GETBOARDS", "GETBLISTS"):
            for step in (("status", 401), ("error", "timeout"), ("body", b"{}")):
                self.fake.script[kind].append(step)
        with mock.patch.object(sl_cli, "_board_write", side_effect=AssertionError("write")), \
                mock.patch.object(sl_cli.sl_product, "write_area_file", side_effect=AssertionError("write")), \
                mock.patch.object(sl_cli, "_delete_owned", side_effect=AssertionError("delete")):
            for _ in range(4):   # 3 fallos y el exito
                for args in (("boards", "--confirm", fp), ("lists", self.BOARD, "--confirm", fl)):
                    code, out, err = self.watching(lambda: self.run_board(*args))
                    self.assertIn(code, (0, 1))
                    self.assertEqual(_T6_EVENTS, [])
        self.assertEqual(self.snapshot(), before)
        self.assertEqual({e["method"] for e in self.fake.log}, {"GET"})
        self.assertFalse(os.path.exists(self.map_path()))

    def test_a_credential_never_appears_in_the_output_or_the_request(self):
        fp, fl = self.boards_fp(), self.lists_fp()
        self.fake.boards = [_row(1, "plain")]
        self.fake.blists[self.BOARD] = [_row(1, "plain")]
        for step in (None, ("status", 401), ("error", "tls")):
            if step is not None:
                self.fake.script["GETBOARDS"].append(step)
                self.fake.script["GETBLISTS"].append(step)
            self.run_board("boards", "--confirm", fp)
            self.run_board("lists", self.BOARD, "--confirm", fl)
        self.no_leak()
        self.assert_no_leak(self.values.values(), json.dumps(self.fake.log))

    def test_the_other_forms_still_do_not_accept_the_new_words(self):
        for args in (["read"], ["check", self.BOARD], ["init"], ["write", "c01"], ["unmap", self.BOARD]):
            with self.subTest(args=args):
                self.assertEqual(self.bd(*args, env=creds())[0], 2)

    def test_without_confirm_trello_is_loaded_for_the_credentials_and_no_connection_is_made(self):
        code = ("import sys, runpy\n"
                "sys.argv = ['sl_cli.py'] + sys.argv[1:]\n"
                "try:\n    runpy.run_path(%r, run_name='__main__')\nexcept SystemExit:\n    pass\n"
                "print('LOADED=' + str('sl_trello' in sys.modules), file=sys.stderr)\n")
        wrapper = os.path.join(self.tmp, "mods_wrapper7.py")
        tc.write(wrapper, code % tc.SCRIPT)
        env = dict(os.environ)
        env["HOME"] = env["USERPROFILE"] = self.home
        for name in ENV_NAMES:
            env.pop(name, None)
        # forms that never load it: status of the board without arguments is a form that reads credentials, so it does; the point here
        # is only that the new forms behave like `check`: they load it for the credentials and stop without a network
        proc = subprocess.run([sys.executable, "-I", "-B", wrapper, "--target", self.target, "--cwd", self.proj, "board", "boards"],
                              cwd=self.work, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              timeout=120)
        self.assertEqual(proc.returncode, 0, proc.stderr.decode("utf-8"))
        self.assertIn("Sin huella de lectura de tableros", proc.stdout.decode("utf-8"))
        self.assertIn("LOADED=True", proc.stderr.decode("utf-8"))   # solo lo carga _board_credentials
        self.assertEqual(self.fake.log, [])

    # -- revision de T7: fallos propios del listado, concordancia, propuesta estricta, avisos --
    def fail_with(self, kind, step):
        fp, fl = self.boards_fp(), self.lists_fp()
        self.fake.script[kind].append(step)
        args = ("boards", "--confirm", fp) if kind == "GETBOARDS" else ("lists", self.BOARD, "--confirm", fl)
        code, out, err = self.run_board(*args)
        self.assertEqual(code, 1, out)
        return err

    def test_a_404_has_its_own_text_in_both_forms_and_never_names_board_json(self):
        err = self.fail_with("GETBLISTS", ("status", 404))
        self.assertIn("Trello no encontro el tablero", err)
        self.assertIn("vuelve a leer los tableros", err)
        self.assertIn("estado HTTP 404", err)
        err = self.fail_with("GETBOARDS", ("status", 404))
        self.assertIn("estado HTTP 404", err)
        for kind in ("GETBOARDS", "GETBLISTS"):
            for step in (("status", 404), ("status", 401), ("status", 403), ("status", 500)):
                with self.subTest(kind=kind, step=step):
                    err = self.fail_with(kind, step)
                    for word in ("board.json", "lista configurada", "la lista de docs", "unmap"):
                        self.assertNotIn(word, err)

    def test_401_and_403_say_to_check_the_credentials_and_other_statuses_do_not(self):
        for kind in ("GETBOARDS", "GETBLISTS"):
            for code in (401, 403):
                with self.subTest(kind=kind, code=code):
                    self.assertIn("credenciales", self.fail_with(kind, ("status", code)))
            self.assertNotIn("credenciales", self.fail_with(kind, ("status", 500)))

    def test_too_big_and_other_reasons_have_texts_fit_for_a_listing(self):
        import sl_trello as st
        for kind in ("boards", "lists"):
            buf, err = io.StringIO(), io.StringIO()

            def fetch(client, board=None):
                raise st.TrelloError("too_big")
            with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(err):
                code = sl_cli._board_listing(kind, fetch, st.TrelloError, None, None if kind == "boards" else self.BOARD)
            self.assertEqual(code, 1)
            self.assertIn("demasiado grande", err.getvalue())
            for word in ("board.json", "lista configurada", "la lista en Trello"):
                self.assertNotIn(word, err.getvalue())
        pair = sl_cli._board_listing_failure_pair("lists", {"reason": "timeout", "http_status": None})
        self.assertEqual(pair, sl_cli.BOARD_PLAIN["timeout"])

    def test_the_wording_agrees_in_gender_for_boards_and_lists(self):
        fp, fl = self.boards_fp(), self.lists_fp()
        self.fake.boards = []
        self.assertIn("Sin tableros abiertos en Trello", self.run_board("boards", "--confirm", fp)[1].splitlines())
        self.fake.blists[self.BOARD] = []
        self.assertIn("Sin listas abiertas en Trello", self.run_board("lists", self.BOARD, "--confirm", fl)[1].splitlines())
        self.fake.boards = [_row(1, "x", closed=True), _row(2, "Sala"), _row(3, "sala")]
        out = self.run_board("boards", "--confirm", fp)[1].splitlines()
        self.assertIn("Tablero 1: %s (archivado)" % _hid(1), out)
        self.assertIn("Aviso: los tableros 2 y 3 tienen el mismo nombre; el usuario los distingue por el identificador, no por el nombre", out)
        self.fake.blists[self.BOARD] = [_row(1, "Sala"), _row(2, "sala"), _row(3, "x\n")]
        out = self.run_board("lists", self.BOARD, "--confirm", fl)[1].splitlines()
        self.assertIn("Aviso: las listas 1 y 2 tienen el mismo nombre; el usuario los distingue por el identificador, no por el nombre", out)
        self.assertTrue(any(l.startswith("Aviso: el nombre de la lista 3 ") for l in out), out)
        self.fake.boards = [_row(1, "x\n")]
        out = self.run_board("boards", "--confirm", fp)[1].splitlines()
        self.assertTrue(any(l.startswith("Aviso: el nombre del tablero 1 ") for l in out), out)

    def test_with_more_lists_than_shown_nothing_is_proposed(self):
        fl = self.lists_fp()
        self.fake.blists[self.BOARD] = [_row(1, "Backlog"), _row(2, "Done"), _row(3, "Hecho")] + [_row(n) for n in range(4, 56)]
        code, out, err = self.run_board("lists", self.BOARD, "--confirm", fl)
        self.assertEqual((code, err), (0, ""), out)
        self.assertEqual(self.data_lines(out, "| propuesta: "), [])
        self.assertIn(sl_cli.MSG_BOARD_LISTING_PARTIAL, out.splitlines())
        self.assertFalse(any(l.startswith("Aviso: las listas") and "coinciden" in l for l in out.splitlines()))
        self.assertIn("no se propone ninguna", sl_cli.MSG_BOARD_LISTING_PARTIAL)

    def test_unicode_lookalikes_never_match_a_state_and_get_a_fixed_warning(self):
        fl = self.lists_fp()
        self.fake.blists[self.BOARD] = [_row(1, "BAC\u212aLOG"), _row(2, "\u3000Done\u3000"), _row(3, "To Do\u00a0"),
                                        _row(4, "D\u043ene"), _row(5, "Backlog")]
        code, out, err = self.run_board("lists", self.BOARD, "--confirm", fl)
        self.assertEqual((code, err), (0, ""), out)
        self.assertEqual(self.data_lines(out, "| propuesta: "), ["| propuesta: " + STATUS["backlog"]])
        lines = out.splitlines()
        for n in (1, 2, 3, 4):
            self.assertIn(sl_cli.MSG_BOARD_LISTING_NON_ASCII % ("de la lista", n), lines)
        self.assertNotIn(sl_cli.MSG_BOARD_LISTING_NON_ASCII % ("de la lista", 5), lines)
        i = lines.index("Lista 5: " + _hid(5))
        self.assertEqual(lines[i + 2], "| propuesta: " + STATUS["backlog"])

    def test_a_truncated_name_gets_the_fixed_warning_and_ascii_names_do_not(self):
        fp = self.boards_fp()
        self.fake.boards = [_row(1, "x" * 101), _row(2, "x" * 100), _row(3, "plain")]
        out = self.run_board("boards", "--confirm", fp)[1].splitlines()
        self.assertIn(sl_cli.MSG_BOARD_LISTING_NON_ASCII % ("del tablero", 1), out)
        self.assertNotIn(sl_cli.MSG_BOARD_LISTING_NON_ASCII % ("del tablero", 2), out)
        self.assertNotIn(sl_cli.MSG_BOARD_LISTING_NON_ASCII % ("del tablero", 3), out)

    def test_namesakes_are_grouped_with_casefold_and_nfkc(self):
        fp = self.boards_fp()
        self.fake.boards = [_row(1, "Stra\u00dfe"), _row(2, "STRASSE"), _row(3, "\uff21lfa"), _row(4, "alfa"), _row(5, "Otro")]
        out = self.run_board("boards", "--confirm", fp)[1].splitlines()
        self.assertIn(sl_cli.MSG_BOARD_LISTING_SAME_NAME % ("los tableros", "1 y 2"), out)
        self.assertIn(sl_cli.MSG_BOARD_LISTING_SAME_NAME % ("los tableros", "3 y 4"), out)

    def test_the_changed_text_does_not_promise_that_the_credentials_changed(self):
        self.assertNotIn("las credenciales cambiaron", sl_cli.MSG_BOARD_LISTING_CHANGED)
        self.assertIn("lo local o el estado de las credenciales cambio", sl_cli.MSG_BOARD_LISTING_CHANGED)

    def test_the_two_no_token_texts_are_one_template(self):
        self.assertFalse(hasattr(sl_cli, "MSG_BOARD_BOARDS_NO_TOKEN"))
        self.assertFalse(hasattr(sl_cli, "MSG_BOARD_LISTS_NO_TOKEN"))
        self.assertEqual(sl_cli.MSG_BOARD_LISTING_NO_TOKEN % ("tableros", sl_cli.BOARD_CREDENTIAL_STATES["absent"]), self.run_board("boards", env=None)[1].splitlines()[-1])

    def test_the_metavar_and_the_docstrings_name_boards_and_lists(self):
        import io as _io
        buf = _io.StringIO()
        with contextlib.redirect_stdout(buf):
            try:
                sl_cli.build_parser().parse_args(["board", "-h"])
            except SystemExit:
                pass
        self.assertIn("LISTA|CLAVE|TABLERO", buf.getvalue())
        for fn in (sl_cli.cmd_board, sl_cli._board_form_problem):
            self.assertIn("boards", fn.__doc__)
            self.assertIn("lists", fn.__doc__)

    def test_the_event_hook_sees_a_write_control(self):
        path = os.path.join(self.tmp, "control7.txt")

        def write():
            with open(path, "wb") as f:
                f.write(b"x")
            os.remove(path)
        self.watching(write)
        self.assertIn("open", _T6_EVENTS)


if __name__ == "__main__":
    unittest.main()
