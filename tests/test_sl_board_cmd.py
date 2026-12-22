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
        for index, start in ((1, "Rama de integracion: "), (2, "Tablero: "), (3, "Mapa: "), (4, "Credenciales de Trello: ")):
            self.assertTrue(lines[index].startswith(start), lines[index])
        self.assertEqual(lines[5:5 + len(prev) - 1], prev[1:])
        return lines[5 + len(prev) - 1:]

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
        self.assertEqual(lines[2:5], ["Tablero: sin configurar", "Mapa: sin mapa", "Credenciales de Trello: definidas"])
        self.assertEqual(self.tail_of(out), [sl_cli.MSG_BOARD_NO_TOKEN_NOBOARD])

    def test_no_credentials_gives_no_hash(self):
        self.fixture()
        self.put_board()
        env = {name: "" for name in ENV_NAMES}
        code, out, err = self.bd(env=env)
        self.assertEqual((code, err), (0, ""), out)
        lines = out.splitlines()
        self.assertEqual(lines[2:5], ["Tablero: lista " + LIST_ID, "Mapa: sin mapa", "Credenciales de Trello: no definidas"])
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
        self.assertIn(sl_cli.MSG_BOARD_ARCHIVED % "c03", lines)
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
        self.assertEqual([l for l in lines if "archivada" in l], [sl_cli.MSG_BOARD_ARCHIVED % "c03"])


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


if __name__ == "__main__":
    unittest.main()
