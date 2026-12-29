"""Pruebas de `sl_cli planner` sin argumento, `planner init` y `planner logout` (tarjeta c37, T8a; solo biblioteca estandar).

Cubren la salida exacta de `planner` (sin plan, sin configuracion, lista), la huella de la lectura (dominio `planner-read`: ni credenciales
ni mapa), el alta en dos pasos (`planner init PLAN BUCKET`), `logout`, las formas invalidas (exit 2 antes de leer), que ninguna forma abre
red (hook de eventos del interprete) y que los otros subcomandos no cargan `sl_msauth` ni `sl_planner`. `planner login` y `planner login
poll` (c34) no cambian: los cubre tests/test_c34_planner.py. Sin nombres de agente como literal (PARAMETRIZED de tests/test_rename.py).
"""

import contextlib
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
sys.path.insert(0, HERE)
sys.path.insert(0, TOOLS)

import sl_cli  # noqa: E402
import sl_boardmap as sbm  # noqa: E402
import sl_plannermap as pm  # noqa: E402
import test_sl_board_cli as tbc  # noqa: E402
import test_sl_cli as tc  # noqa: E402
import test_sl_planner as tp  # noqa: E402
import sl_msauth as ms  # noqa: E402
import sl_planner as spl  # noqa: E402

PLAN = "P" * 28
BUCKET = "B" * 28
OTHER_PLAN = "Q" * 27 + "-"
TENANT = "11111111-2222-3333-4444-555555555555"
CLIENT = "66666666-7777-8888-9999-aaaaaaaaaaaa"
ENV = {"SYNCLAYER_PLANNER_TENANT": TENANT, "SYNCLAYER_PLANNER_CLIENT_ID": CLIENT}
HASH_RE = re.compile(r"Huella de la lectura: ([0-9a-f]{12})\Z")
INIT_RE = re.compile(r"Huella del alta de Planner: ([0-9a-f]{12})\.")
NET_EVENTS = ("socket.", "urllib.", "http.client.")


class CBase(tbc.PBase):
    def setUp(self):
        super().setUp()
        # c38: la fuente del token no puede venir de la consola real de quien corre las pruebas
        patcher = mock.patch.dict(os.environ)
        patcher.start()
        self.addCleanup(patcher.stop)
        os.environ.pop("SYNCLAYER_PLANNER_TOKEN_SOURCE", None)

    def pl(self, *args, env=None):
        return tc.run(["--target", self.target, "--cwd", self.proj, "planner"] + list(args), cwd=self.work, home=self.home,
                      env_extra=env)

    def run_inprocess(self, argv, service=None):
        """sl_cli.main en proceso con la configuracion inyectada (sin tocar el entorno): (codigo, stdout, stderr)."""
        out = io.TextIOWrapper(io.BytesIO(), encoding="utf-8", newline="")
        err = io.TextIOWrapper(io.BytesIO(), encoding="utf-8", newline="")
        with mock.patch.object(sys, "stdout", out), mock.patch.object(sys, "stderr", err), \
                mock.patch.object(sl_cli, "_PLANNER_SERVICE", {"config": object()} if service is None else service):
            code = sl_cli.main(["--target", self.target, "--cwd", self.proj] + list(argv))
            out.flush()
            err.flush()
            return code, out.buffer.getvalue().decode("utf-8"), err.buffer.getvalue().decode("utf-8")

    def planner_path(self):
        return os.path.join(self.area, "planner.json")

    def put_planner(self, plan=PLAN, bucket=BUCKET):
        os.makedirs(self.area, exist_ok=True)
        with open(self.planner_path(), "wb") as f:
            f.write(pm.serialize_planner({"schema": 1, "plan": plan, "bucket": bucket}).encode("ascii"))

    def put_map(self, text=None):
        with open(os.path.join(self.area, "planner-map.json"), "wb") as f:
            f.write((text if text is not None else pm.serialize_map(pm.empty_map())).encode("ascii"))

    def tail_of(self, out):
        """Comprueba el ORDEN de la salida de `planner`: Alcance, rama, Plan, Mapa, credenciales, sesion, la vista previa de `backlog
        preview` (byte a byte, sin su linea Alcance) y devuelve lo que sigue (la huella o los motivos)."""
        prev = self.preview()[1].splitlines()
        lines = out.splitlines()
        self.assertEqual(lines[0], prev[0])
        for index, start in ((1, "Rama de integracion: "), (2, "Plan: "), (3, "Mapa: "), (4, "Credenciales de Planner: "),
                             (5, "Sesion de Planner: ")):
            self.assertTrue(lines[index].startswith(start), lines[index])
        self.assertEqual(lines[6:6 + len(prev) - 1], prev[1:])
        return lines[6 + len(prev) - 1:]

    def ready(self):
        self.fixture()
        self.put_planner()


class Status(CBase):
    def test_no_plan_gives_no_hash(self):
        self.fixture()
        code, out, err = self.pl(env=ENV)
        self.assertEqual((code, err), (0, ""), out)
        lines = out.splitlines()
        self.assertEqual(lines[0], "Alcance: proyecto " + self.proj)
        self.assertEqual(lines[2:5], ["Plan: sin configurar", "Mapa: sin mapa", "Credenciales de Planner: definidas"])
        self.assertEqual(lines[5], sl_cli.MSG_PLANNER_SESSION_UNVERIFIED)
        self.assertEqual(self.tail_of(out), [sl_cli.MSG_PLANNER_NO_TOKEN_NOPLAN])

    def test_no_configuration_gives_no_hash(self):
        self.ready()
        code, out, err = self.pl(env={"SYNCLAYER_PLANNER_TENANT": "", "SYNCLAYER_PLANNER_CLIENT_ID": ""})
        self.assertEqual((code, err), (0, ""), out)
        lines = out.splitlines()
        self.assertEqual(lines[2], "Plan: plan %s, bucket %s" % (PLAN, BUCKET))
        self.assertEqual(lines[4], "Credenciales de Planner: ausentes o con forma no valida")
        self.assertEqual(self.tail_of(out), [sl_cli.MSG_PLANNER_NO_TOKEN_CONFIG % "ausentes o con forma no valida"])

    def test_a_bad_form_is_not_echoed(self):
        self.ready()
        bad = {"SYNCLAYER_PLANNER_TENANT": "zqx-not-a-guid-zqx", "SYNCLAYER_PLANNER_CLIENT_ID": CLIENT}
        code, out, err = self.pl(env=bad)
        self.assertEqual((code, err), (0, ""), out)
        self.assertNotIn("zqx-not-a-guid-zqx", out + err)
        self.assertEqual(self.tail_of(out), [sl_cli.MSG_PLANNER_NO_TOKEN_CONFIG % "ausentes o con forma no valida"])

    def test_everything_ready_gives_a_hash(self):
        self.ready()
        code, out, err = self.pl(env=ENV)
        self.assertEqual((code, err), (0, ""), out)
        tail = self.tail_of(out)
        self.assertEqual(len(tail), 1)
        self.assertRegex(tail[0], HASH_RE)
        self.assertNotIn(TENANT, out)
        self.assertNotIn(CLIENT, out)

    def test_the_hash_ignores_credentials_and_the_map_and_changes_with_the_ids_and_rows(self):
        self.ready()
        first = HASH_RE.fullmatch(self.tail_of(self.pl(env=ENV)[1])[0]).group(1)
        other_env = {"SYNCLAYER_PLANNER_TENANT": "aaaaaaaa-2222-3333-4444-555555555555", "SYNCLAYER_PLANNER_CLIENT_ID": CLIENT}
        self.assertEqual(HASH_RE.fullmatch(self.tail_of(self.pl(env=other_env)[1])[0]).group(1), first)
        self.put_map(pm.serialize_map({"schema": 1, "cards": {"c01": "T" * 28}}))
        self.assertEqual(HASH_RE.fullmatch(self.tail_of(self.pl(env=ENV)[1])[0]).group(1), first)
        self.put_planner(plan=OTHER_PLAN)
        second = HASH_RE.fullmatch(self.tail_of(self.pl(env=ENV)[1])[0]).group(1)
        self.assertNotEqual(second, first)
        self.put_planner()
        self.fixture(titles={"c01": "Otro titulo", "c02": "Title two", "c03": "Title three"})
        third = HASH_RE.fullmatch(self.tail_of(self.pl(env=ENV)[1])[0]).group(1)
        self.assertNotEqual(third, first)

    def expected_hash(self):
        info = sl_cli._backlog_load(self.proj)
        rows, _message = sl_cli._preview_rows(self.proj, info)
        with open(self.planner_path(), "rb") as f:
            etag = hashlib.sha256(f.read()).hexdigest()
        return sl_cli._digest("planner-read", os.path.normcase(self.proj), etag, PLAN, BUCKET, sl_cli._rows_digest(rows))[:12]

    def printed_hash(self, patch=None):
        with contextlib.ExitStack() as stack:
            if patch is not None:
                stack.enter_context(patch)
            code, out, err = self.run_inprocess(["planner"])
        self.assertEqual((code, err), (0, ""), out)
        found = [HASH_RE.fullmatch(line) for line in out.splitlines()]
        return [m.group(1) for m in found if m][0]

    def test_the_hash_is_exactly_the_planner_read_digest_of_its_ingredients(self):
        self.ready()
        self.assertEqual(self.printed_hash(), self.expected_hash())

    def test_a_mutant_with_another_domain_prints_another_hash(self):
        self.ready()
        real = sl_cli._digest

        def other_domain(domain, *parts):
            return real("board-read" if domain == "planner-read" else domain, *parts)
        self.assertNotEqual(self.printed_hash(mock.patch.object(sl_cli, "_digest", other_domain)), self.expected_hash())

    def test_notes_not_ready_give_no_hash(self):
        self.ready()
        self.put_history(tbc.history_text(notes="- ok") .replace("## [1.1.0] - 2026-12-01", "## [1.1.0] - 2026-11-30"))
        code, out, err = self.pl(env=ENV)
        self.assertEqual((code, err), (0, ""), out)
        tail = self.tail_of(out)
        self.assertEqual(len(tail), 1)
        self.assertTrue(tail[0].startswith("Sin huella de lectura: las notas de la release 1.1.0"), tail)

    def test_status_writes_nothing(self):
        self.ready()
        before = tc.tree_hash(self.proj)
        self.pl(env=ENV)
        self.assertEqual(tc.tree_hash(self.proj), before)

    def test_a_corrupt_planner_file_is_exit_1_without_echo(self):
        self.fixture()
        os.makedirs(self.area, exist_ok=True)
        with open(self.planner_path(), "wb") as f:
            f.write(b'{"schema": 1, "zqxmark": 1}')
        code, out, err = self.pl(env=ENV)
        self.assertEqual(code, 1)
        self.assertNotIn("zqxmark", out + err)

    def test_a_corrupt_map_is_exit_1(self):
        self.ready()
        self.put_map("not json")
        code, out, err = self.pl(env=ENV)
        self.assertEqual(code, 1)
        self.assertNotIn("not json", out + err)


class Init(CBase):
    def step1(self, plan=PLAN, bucket=BUCKET):
        return self.pl("init", plan, bucket)

    def token(self, out):
        found = INIT_RE.search(out)
        self.assertIsNotNone(found, out)
        return found.group(1)

    def test_the_first_step_shows_the_plan_and_writes_nothing(self):
        self.fixture()
        before = tc.tree_hash(self.proj)
        code, out, err = self.step1()
        self.assertEqual((code, err), (0, ""), out)
        lines = out.splitlines()
        self.assertEqual(lines[0], "Alcance: proyecto " + self.proj)
        self.assertEqual(lines[1], "Se guardaria: docs/product/planner.json (se creara)")
        self.assertEqual(lines[2], "Plan de Planner: " + PLAN)
        self.assertEqual(lines[3], "Bucket de Planner: " + BUCKET)
        self.token(out)
        self.assertEqual(tc.tree_hash(self.proj), before)

    def test_the_second_step_writes_exactly_the_canonical_file(self):
        self.fixture()
        token = self.token(self.step1()[1])
        code, out, err = self.pl("init", PLAN, BUCKET, "--confirm", token)
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn("Guardado: docs/product/planner.json", out.splitlines())
        with open(self.planner_path(), "rb") as f:
            self.assertEqual(f.read(), pm.serialize_planner({"schema": 1, "plan": PLAN, "bucket": BUCKET}).encode("ascii"))
        self.assertEqual(sorted(os.listdir(self.area)).count("planner-map.json"), 0)

    def test_an_old_or_foreign_token_writes_nothing(self):
        self.fixture()
        token = self.token(self.step1()[1])
        before = tc.tree_hash(self.proj)
        for wrong in ("0" * 12, "f" * 12, token[::-1] if token[::-1] != token else "1" * 12):
            code, out, err = self.pl("init", PLAN, BUCKET, "--confirm", wrong)
            self.assertEqual(code, 1, wrong)
            self.assertEqual(err.strip(), sl_cli.MSG_PLANNER_INIT_CHANGED)
            self.assertEqual(tc.tree_hash(self.proj), before)
        # la huella de OTRO plan no sirve para este
        other = self.token(self.step1(plan=OTHER_PLAN)[1])
        code, _out, err = self.pl("init", PLAN, BUCKET, "--confirm", other)
        self.assertEqual(code, 1)
        self.assertFalse(os.path.exists(self.planner_path()))

    def test_a_board_or_read_token_is_not_accepted(self):
        self.fixture()
        code, out, err = self.pl("init", PLAN, BUCKET, "--confirm", sl_cli._digest("board-init", "x")[:12])
        self.assertEqual(code, 1)
        self.assertFalse(os.path.exists(self.planner_path()))

    def test_the_token_binds_the_bucket(self):
        self.fixture()
        token = self.token(self.step1()[1])
        other = self.token(self.step1(bucket="C" * 28)[1])
        self.assertNotEqual(token, other)
        code, _out, err = self.pl("init", PLAN, "C" * 28, "--confirm", token)
        self.assertEqual((code, err.strip()), (1, sl_cli.MSG_PLANNER_INIT_CHANGED))
        self.assertFalse(os.path.exists(self.planner_path()))

    def test_a_mutant_that_drops_the_bucket_from_the_digest_is_caught(self):
        """El mismo flujo con `_digest` sin el bucket: la huella de un bucket valdria para otro y se escribiria."""
        self.fixture()
        real = sl_cli._digest

        def without_bucket(domain, *parts):
            return real(domain, *(parts[:2] + parts[3:])) if domain == "planner-init" else real(domain, *parts)
        with mock.patch.object(sl_cli, "_digest", without_bucket):
            token = self.token(self.run_inprocess(["planner", "init", PLAN, BUCKET])[1])
            code, _out, _err = self.run_inprocess(["planner", "init", PLAN, "C" * 28, "--confirm", token])
        self.assertEqual(code, 0)
        self.assertTrue(os.path.exists(self.planner_path()))   # lo que el mutante deja pasar y el codigo real no

    def test_the_map_change_between_the_steps_invalidates_the_token(self):
        self.fixture()
        token = self.token(self.step1()[1])
        self.put_map()
        code, out, err = self.pl("init", PLAN, BUCKET, "--confirm", token)
        self.assertEqual(code, 1)
        self.assertFalse(os.path.exists(self.planner_path()))

    def test_it_refuses_when_planner_json_exists_in_both_steps(self):
        self.fixture()
        self.put_planner(plan=OTHER_PLAN)
        before = tc.tree_hash(self.proj)
        code, out, err = self.step1()
        self.assertEqual((code, out.splitlines()[0], err.strip()), (1, "Alcance: proyecto " + self.proj, sl_cli.MSG_PLANNER_INIT_EXISTS))
        code, out, err = self.pl("init", PLAN, BUCKET, "--confirm", "0" * 12)
        self.assertEqual((code, err.strip()), (1, sl_cli.MSG_PLANNER_INIT_EXISTS))
        self.assertEqual(tc.tree_hash(self.proj), before)

    def test_invalid_ids_are_exit_2_before_reading_anything(self):
        before = tc.tree_hash(self.proj)
        bad = ("short", "P" * 27, "P" * 29, "P" * 27 + "!", "P" * 27 + "/", "P" * 27 + " ", "\u00e9" * 28, "P" * 27 + ".")
        for plan, bucket in [(b, BUCKET) for b in bad] + [(PLAN, b) for b in bad]:
            code, out, err = self.pl("init", plan, bucket)
            self.assertEqual(code, 2, (plan, bucket))
            self.assertEqual(out, "")
            self.assertNotIn("Alcance", out + err)
        self.assertEqual(tc.tree_hash(self.proj), before)
        # sin proyecto resoluble (la carpeta no tiene ni siquiera area): el uso incorrecto sale antes de mirar el proyecto
        code, out, err = tc.run(["--target", self.target, "--cwd", os.path.join(self.tmp, "nowhere"), "planner", "init", "x", BUCKET],
                                cwd=self.work, home=self.home)
        self.assertEqual(code, 2)

    def test_the_forms_that_are_not_init_forms_are_usage(self):
        for args in (["init"], ["init", PLAN], ["init", PLAN, BUCKET, "extra"], ["init", PLAN, BUCKET, "--confirm"]):
            code, _out, _err = self.pl(*args)
            self.assertEqual(code, 2, args)

    def test_ids_with_a_leading_dash_arrive_after_the_terminator_and_write_the_canonical_file(self):
        """Ids reales de Graph pueden empezar por `-`: con el terminador `--` que pone el lanzador, `sl_cli` los toma por ids."""
        self.fixture()
        lead_plan, lead_bucket = "-" + "P" * 27, "-" + "B" * 27
        code, out, err = self.pl("init", "--", lead_plan, lead_bucket)
        self.assertEqual((code, err), (0, ""), out)
        lines = out.splitlines()
        self.assertEqual((lines[2], lines[3]), ("Plan de Planner: " + lead_plan, "Bucket de Planner: " + lead_bucket))
        token = self.token(out)
        code, out, err = self.pl("--confirm", token, "init", "--", lead_plan, lead_bucket)
        self.assertEqual((code, err), (0, ""), out)
        with open(self.planner_path(), "rb") as f:
            self.assertEqual(f.read(), pm.serialize_planner({"schema": 1, "plan": lead_plan, "bucket": lead_bucket}).encode("ascii"))

    def via_launcher(self, *args):
        """El argv REAL del lanzador (build_argv) contra el sl_cli REAL, sin red: (codigo, stdout, stderr)."""
        import importlib.util
        spec = importlib.util.spec_from_file_location("sl_launcher_under_test", os.path.join(ROOT, "synclayer", "launcher.py"))
        launcher = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(launcher)
        args = ["planner", "init"] + list(args)
        self.assertTrue(launcher.args_valid(args), args)
        argv = launcher.build_argv(sys.executable, os.path.join(TOOLS, "sl_cli.py"), self.target, self.proj, args)
        return tc.run(argv[4:], cwd=self.work, home=self.home)

    def test_the_launcher_argv_writes_the_file_for_ids_with_a_leading_dash_end_to_end(self):
        """H5(3): lanzador + sl_cli real, vista previa y confirmacion, con ids `-...` y con un id `-h...` (no se lee como opcion)."""
        for lead_plan, lead_bucket in (("-" + "P" * 27, "-" + "B" * 27), ("-h" + "p" * 26, "-" + "B" * 27)):
            with self.subTest(plan=lead_plan):
                self.fixture()
                code, out, err = self.via_launcher(lead_plan, lead_bucket)
                self.assertEqual((code, err), (0, ""), out)
                token = self.token(out)
                code, out, err = self.via_launcher(lead_plan, lead_bucket, "--confirm", token)
                self.assertEqual((code, err), (0, ""), out)
                with open(self.planner_path(), "rb") as f:
                    self.assertEqual(f.read(), pm.serialize_planner({"schema": 1, "plan": lead_plan, "bucket": lead_bucket}).encode("ascii"))
                os.remove(self.planner_path())

    def test_the_launcher_argv_confirms_with_show_paths_too(self):
        self.fixture()
        code, out, err = self.via_launcher(PLAN, BUCKET, "--show-paths")
        self.assertEqual((code, err), (0, ""), out)
        token = self.token(out)
        code, out, err = self.via_launcher(PLAN, BUCKET, "--confirm", token)
        self.assertEqual((code, err), (0, ""), out)
        self.assertTrue(os.path.exists(self.planner_path()))

    def test_the_terminator_form_gives_the_same_token_and_file_as_the_plain_form_for_ids_without_a_leading_dash(self):
        """Regresion: para el mismo par de ids sin `-` inicial, la huella y el archivo no cambian con el terminador."""
        self.fixture()
        plain = self.token(self.pl("init", PLAN, BUCKET)[1])
        termed = self.token(self.pl("init", "--", PLAN, BUCKET)[1])
        self.assertEqual(plain, termed)
        self.assertRegex(plain, r"\A[0-9a-f]{12}\Z")
        code, _out, err = self.pl("--confirm", termed, "init", "--", PLAN, BUCKET)
        self.assertEqual((code, err), (0, ""))
        with open(self.planner_path(), "rb") as f:
            self.assertEqual(f.read(), pm.serialize_planner({"schema": 1, "plan": PLAN, "bucket": BUCKET}).encode("ascii"))

    def test_a_dash_id_without_the_terminator_is_usage_and_touches_nothing(self):
        """Sin el terminador (por ejemplo, un mutante del lanzador), argparse lo lee como opcion: exit 2 sin leer ni escribir."""
        self.fixture()
        before = tc.tree_hash(self.proj)
        code, out, err = self.pl("init", "-" + "P" * 27, BUCKET)
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertEqual(tc.tree_hash(self.proj), before)

    def test_the_cli_refuses_a_bad_dash_id_after_the_terminator(self):
        self.fixture()
        before = tc.tree_hash(self.proj)
        for plan in ("-" + "P" * 26, "-" + "P" * 28, "-" + "P" * 26 + "!"):
            code, out, err = self.pl("init", "--", plan, BUCKET)
            self.assertEqual(code, 2, plan)
            self.assertEqual(out, "")
        self.assertEqual(tc.tree_hash(self.proj), before)

    def test_a_malformed_confirm_is_usage(self):
        code, _out, _err = self.pl("init", PLAN, BUCKET, "--confirm", "XYZ")
        self.assertEqual(code, 2)

    def test_the_valid_alphabet_includes_dash_and_underscore(self):
        self.fixture()
        plan, bucket = "A_-" * 9 + "A", "b" * 27 + "-"
        self.assertTrue(pm.valid_planner_id(plan))
        self.assertTrue(pm.valid_planner_id(bucket))
        code, out, err = self.pl("init", plan, bucket)
        self.assertEqual((code, err), (0, ""), out)


class Logout(CBase):
    def test_confirm_and_arguments_are_usage(self):
        for args in (["logout", "--confirm", "0" * 12], ["logout", "x"], ["logout", "poll"], ["logout", PLAN]):
            code, out, _err = self.pl(*args)
            self.assertEqual((code, out), (2, ""), args)

    @unittest.skipUnless(os.name == "nt", "la proteccion real de la cache es solo de Windows")
    def test_without_a_session_it_says_so_and_touches_nothing(self):
        local = os.path.join(self.tmp, "local-appdata")
        os.makedirs(local)
        before = tc.tree_hash(local)
        code, out, err = self.pl("logout", env={"LOCALAPPDATA": local})
        self.assertEqual((code, err), (0, ""), out)
        self.assertEqual(out.splitlines(), [sl_cli.MSG_PLANNER_SCOPE, sl_cli.MSG_PLANNER_LOGOUT_NONE])
        self.assertEqual(tc.tree_hash(local), before)

    @unittest.skipUnless(os.name == "nt", "la proteccion real de la cache es solo de Windows")
    def test_it_removes_only_the_two_own_files(self):
        folder = os.path.join(self.tmp, "local-appdata", "SyncLayer", "planner")
        os.makedirs(folder)
        for name in ("token.bin", "pending.bin", "otro.txt"):
            with open(os.path.join(folder, name), "wb") as f:
                f.write(b"x")
        code, out, err = self.pl("logout", env={"LOCALAPPDATA": os.path.join(self.tmp, "local-appdata")})
        self.assertEqual((code, err), (0, ""), out)
        self.assertEqual(out.splitlines(), [sl_cli.MSG_PLANNER_SCOPE, sl_cli.MSG_PLANNER_LOGOUT_DONE])
        self.assertEqual(sorted(os.listdir(folder)), ["otro.txt"])

    @unittest.skipUnless(os.name == "nt", "la proteccion real de la cache es solo de Windows")
    def test_a_bad_cache_path_is_a_fixed_message_without_echo(self):
        code, out, err = self.pl("logout", env={"LOCALAPPDATA": "relativa\\zqxpath"})
        self.assertEqual(code, 1)
        self.assertNotIn("zqxpath", out + err)
        self.assertEqual(err.strip(), sl_cli.PLANNER_LOGOUT_MESSAGES["bad_cache_path"])

    def test_every_failure_has_its_own_fixed_text_about_closing_the_session(self):
        import sl_msauth as ms
        self.assertEqual(sorted(sl_cli.PLANNER_LOGOUT_MESSAGES),
                         ["bad_cache_path", "cache_link", "cache_unreadable", "cache_write", "unavailable"])
        texts = list(sl_cli.PLANNER_LOGOUT_MESSAGES.values())
        self.assertEqual(len(set(texts)), len(texts))
        for reason, text in sl_cli.PLANNER_LOGOUT_MESSAGES.items():
            self.assertTrue(text.isascii(), reason)
            self.assertNotIn("/sl-planner login", text)   # los textos de iniciar sesion no sirven al cerrarla

        class Failing:
            def __init__(self, reason):
                self.reason = reason

            def logout(self):
                raise ms.MsAuthError(self.reason)

        for reason in list(sl_cli.PLANNER_LOGOUT_MESSAGES) + ["oauth_error", "bad_config"]:
            with self.subTest(reason=reason):
                code, out, err = self.run_inprocess(["planner", "logout"], {"cache": Failing(reason)})
                self.assertEqual((code, out), (1, ""))
                self.assertEqual(err.strip(), sl_cli.PLANNER_LOGOUT_MESSAGES.get(reason, sl_cli.MSG_PLANNER_LOGOUT_FAILED))



TOKEN_RE = re.compile(r"Escritura: (c\d+) \((crear|actualizar)\) ([0-9a-f]{12})\Z")
HOSTILE = "Hostil\u202eRLO\u2028LS\u200bZW"


class EBase(CBase):
    """Lectura y escritura con red SIMULADA: el transporte de Graph es FakePlanner (`graph` del punto de inyeccion), `sl_msauth.refresh`
    devuelve un token generado por corrida y se cuentan los Client y las llamadas a refresh. Ninguna conexion real."""

    def setUp(self):
        super().setUp()
        self.token = tp.fresh_token()
        self.fake = tp.FakePlanner(self.token)
        self.clients = []
        self.refreshes = []
        self.persists = []

    def service(self, **over):
        svc = {"config": object(), "cache": object(), "graph": self.fake, "sleep": lambda seconds: None}
        svc.update(over)
        return svc

    def real_refresh(self):
        def refresh(config, cache, **extra):
            self.refreshes.append(extra)
            return ms.MsCredentials(self.token)
        return refresh

    def go(self, *args, service=None, patches=()):
        """sl_cli.main en proceso con la red simulada: (codigo, stdout, stderr)."""
        real = spl.Client

        def counting(*a, **k):
            self.clients.append(1)
            return real(*a, **k)
        with contextlib.ExitStack() as stack:
            stack.enter_context(mock.patch.object(ms, "refresh", self.real_refresh()))
            stack.enter_context(mock.patch.object(spl, "Client", counting))
            for patch in patches:
                stack.enter_context(patch)
            return self.run_inprocess(["planner"] + list(args), self.service() if service is None else service)

    def hash_of_read(self):
        code, out, err = self.run_inprocess(["planner"], self.service())
        self.assertEqual(code, 0, err)
        return [HASH_RE.fullmatch(l).group(1) for l in out.splitlines() if HASH_RE.fullmatch(l)][0]

    def read(self, **kw):
        code, out, err = self.go("read", "--confirm", self.hash_of_read(), **kw)
        return code, out, err

    def writes_of(self, out):
        found = {}
        for line in out.splitlines():
            m = TOKEN_RE.match(line)
            if m:
                found[m.group(1)] = (m.group(2), m.group(3))
        return found

    def prepare(self):
        self.ready()
        code, out, err = self.read()
        self.assertEqual(code, 0, err)
        return self.writes_of(out)

    def map_path(self):
        return os.path.join(self.area, "planner-map.json")

    def map_cards(self):
        if not os.path.exists(self.map_path()):
            return None
        with open(self.map_path(), encoding="ascii") as f:
            return pm.parse_map(f.read())["cards"]

    def project_bytes(self):
        out = []
        for base, _dirs, files in os.walk(self.proj):
            for name in files:
                with open(os.path.join(base, name), "rb") as f:
                    out.append(f.read())
        return b"\n".join(out)

    def methods(self):
        return [(e["method"], e["path"]) for e in self.fake.log]


class Read(EBase):
    def test_a_stale_hash_opens_no_network_and_asks_for_no_credentials(self):
        self.ready()
        code, out, err = self.go("read", "--confirm", "0" * 12)
        self.assertEqual((code, out.count("Escritura"), err.strip()), (1, 0, sl_cli.MSG_PLANNER_READ_CHANGED))
        self.assertEqual((self.fake.log, self.clients, self.refreshes), ([], [], []))

    def test_it_prints_names_escaped_and_one_line_per_write_and_changes_nothing(self):
        self.ready()
        self.fake.plan_name = "Plan\u202e\n\u2028X"
        self.fake.bucket_name = "Buck\u200bet\t"
        before = tc.tree_hash(self.proj)
        code, out, err = self.read()
        self.assertEqual((code, err), (0, ""), out)
        lines = out.splitlines()
        self.assertIn("| Nombre del plan (dato de Planner): Plan<U+202E><U+000A><U+2028>X", lines)
        self.assertIn("| Nombre del bucket (dato de Planner): Buck<U+200B>et<U+0009>", lines)
        for bad in ("\u202e", "\u2028", "\u200b", "\t"):
            self.assertNotIn(bad, out)
        found = self.writes_of(out)
        self.assertEqual(sorted(found), ["c01", "c02", "c03"])
        self.assertEqual(lines[-1], "Fin de la lectura: 3 escrituras")
        self.assertEqual(lines[lines.index("Resumen:") + 1][:2], "- ")
        self.assertIn(sl_cli.BOARD_PREFIX + "Titulo: [c01] Title one", lines)
        self.assertEqual([m for m, _p in self.methods() if m != "GET"], [])
        self.assertEqual(tc.tree_hash(self.proj), before)          # nunca persiste nada
        self.assertEqual(len(self.clients), 1)
        self.assertEqual(len(self.refreshes), 1)

    def test_hostile_names_are_escaped_and_flagged_with_a_fixed_warning(self):
        cases = (("Plan\u2003X", "Plan<U+2003>X"),                     # Zs distinto de U+0020 (imita un espacio)
                 ("a\u0301\u0302\u0303b", "a\u0301<U+0302><U+0303>b"),   # marcas apiladas: solo la primera pasa
                 ("\u0301abc", "<U+0301>abc"),                          # marca sin base
                 ("P\u202eQ\u2028R\nS\tT", "P<U+202E>Q<U+2028>R<U+000A>S<U+0009>T"),
                 ("Plan <U+0041>", "Plan <U+0041>"))                     # el literal imitaria un escape
        for hostile, expected in cases:
            with self.subTest(hostile=hostile):
                self.ready()
                self.fake.plan_name = hostile
                self.fake.bucket_name = "Bucket limpio"
                code, out, err = self.read()
                self.assertEqual((code, err), (0, ""), out)
                lines = out.splitlines()
                self.assertIn("| Nombre del plan (dato de Planner): " + expected, lines)
                self.assertEqual(lines.count(sl_cli.MSG_PLANNER_NAME_HIDDEN), 1)
                for bad in ("\u2003", "\u202e", "\u2028", "\t"):
                    self.assertNotIn(bad, out)
        self.ready()
        self.fake.plan_name = "Plan normal"
        self.fake.bucket_name = "e\u0301 con acento"                     # una sola marca tras su base: nombre legitimo
        code, out, err = self.read()
        self.assertEqual((code, err), (0, ""), out)
        self.assertNotIn(sl_cli.MSG_PLANNER_NAME_HIDDEN, out)
        self.assertIn("| Nombre del bucket (dato de Planner): e\u0301 con acento", out.splitlines())

    def test_a_mutant_that_hides_nothing_is_caught(self):
        self.ready()
        self.fake.plan_name = "Plan\u2003X"
        mutant = mock.patch.object(sl_cli, "_planner_name_text", lambda name: (name, False))
        code, out, err = self.read(patches=[mutant])
        self.assertIn("\u2003", out)                                      # lo que el codigo real nunca deja pasar
        self.assertNotIn(sl_cli.MSG_PLANNER_NAME_HIDDEN, out)

    def test_the_names_come_before_the_preview_and_a_failure_to_read_them_stops(self):
        self.ready()
        self.fake.script["GETPLAN"].append(("status", 404))
        code, out, err = self.read()
        self.assertEqual(code, 1)
        self.assertNotIn("Escritura", out)
        self.assertNotIn("Nombre del plan", out)
        self.assertEqual([m for m, _p in self.methods()], ["GET"])
        self.assertNotIn(tp.FakePlanner.ECHO, out + err)

    def test_a_missing_session_gives_the_login_text_and_nothing_else(self):
        self.ready()

        def refresh(config, cache, **extra):
            raise ms.MsAuthError("login_required")
        code, out, err = self.go("read", "--confirm", self.hash_of_read(), patches=[mock.patch.object(ms, "refresh", refresh)])
        self.assertEqual((code, err.strip()), (1, sl_cli.PLANNER_REFRESH_MESSAGES["login_required"]))
        self.assertIn("/sl-planner login", err)
        self.assertEqual(self.fake.log, [])

    def test_each_refresh_failure_has_its_own_fixed_text(self):
        self.ready()
        for reason in ms.REASONS:
            with self.subTest(reason=reason):
                def refresh(config, cache, **extra):
                    raise ms.MsAuthError(reason)
                code, out, err = self.go("read", "--confirm", self.hash_of_read(), patches=[mock.patch.object(ms, "refresh", refresh)])
                self.assertEqual(code, 1)
                self.assertEqual(err.strip(), sl_cli.PLANNER_REFRESH_MESSAGES.get(reason, sl_cli.MSG_PLANNER_REFRESH_FAILED))
                self.assertEqual(self.fake.log, [])

    def test_a_graph_failure_has_a_summary_a_fixed_line_and_no_graph_text(self):
        self.ready()
        self.fake.script["GETLIST"].append(("status", 503))
        code, out, err = self.read()
        self.assertEqual(code, 1)
        self.assertIn("Resumen:", out)
        self.assertIn("No se escribira nada", out)
        self.assertNotIn(tp.FakePlanner.ECHO, out + err)
        self.assertRegex(err, r"estado HTTP 503")

    def test_blocked_by_a_planted_marker_shows_the_problem(self):
        self.ready()
        self.fake.add("[c02] una", description=None)
        self.fake.add("[c02] otra", description=None)   # dos candidatas con el prefijo de la misma clave
        code, out, err = self.read()
        self.assertEqual(code, 1)
        self.assertIn("Problema: c02 ambiguous_match", out)
        self.assertIn("No se escribira nada", out)

    def test_the_credential_never_appears_in_output_or_in_the_project(self):
        self.ready()
        code, out, err = self.read()
        self.assertEqual(code, 0, err)
        for text in (out, err, self.project_bytes().decode("latin-1")):
            self.assertNotIn(self.token, text)
        self.assertNotIn("Bearer", out + err)


class Write(EBase):
    def synced_c02(self):
        """Crea c02 por la via normal y cambia su titulo en el servicio simulado: la siguiente lectura propone un `update`."""
        found = self.prepare()
        code, out, err = self.go("write", "c02", "--confirm", found["c02"][1])
        self.assertEqual(code, 0, err)
        tid = self.map_cards()["c02"]
        self.fake.tasks[tid]["title"] = "titulo viejo"
        self.fake.log[:] = []
        code, out, err = self.read()
        found = self.writes_of(out)
        self.assertEqual(found["c02"][0], "actualizar", out + err)
        return found

    def test_it_creates_persists_the_map_before_the_details_and_prints_the_result(self):
        found = self.prepare()
        order = []
        real = sl_cli._planner_persist

        def watching(root, cur, key, ident):
            order.append([m + " " + p.rsplit("/", 1)[-1] for m, p in self.methods()])
            return real(root, cur, key, ident)
        before = len(self.fake.log)
        code, out, err = self.go("write", "c02", "--confirm", found["c02"][1], patches=[mock.patch.object(sl_cli, "_planner_persist", watching)])
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn("Resultado: creada", out)
        self.assertIn("Guardado: docs/product/planner-map.json", out)
        cards = self.map_cards()
        self.assertEqual(list(cards), ["c02"])
        self.assertIn(cards["c02"], self.fake.tasks)
        self.assertEqual(self.fake.count("POST"), 1)
        # al persistir ya habia un POST y todavia ninguna peticion de detalles
        self.assertEqual(len(order), 1)
        self.assertEqual(order[0][-1].split()[0], "POST")
        self.assertFalse([x for x in order[0] if x.endswith("details")])
        self.assertEqual(len(self.clients), 2)   # una lectura (preparar) y una escritura: un Client por invocacion
        self.assertEqual(len(self.refreshes), 2)
        self.assertGreater(len(self.fake.log), before)

    def test_a_wrong_hash_or_another_keys_hash_writes_nothing(self):
        found = self.prepare()
        before = tc.tree_hash(self.proj)
        n = len(self.fake.log)
        for wrong in ("0" * 12, found["c01"][1], found["c03"][1]):
            code, out, err = self.go("write", "c02", "--confirm", wrong)
            self.assertEqual((code, err.strip()), (1, sl_cli.MSG_PLANNER_WRITE_CHANGED), wrong)
            self.assertNotIn("Guardado", out)
            self.assertEqual(self.fake.count("POST") + self.fake.count("PATCH"), 0)
        self.assertEqual(tc.tree_hash(self.proj), before)
        self.assertGreater(len(self.fake.log), n)   # leyo (GET) para comparar, pero no escribio

    def test_a_mutant_confirm_that_does_not_compare_the_hash_is_caught(self):
        self.prepare()
        mutant = mock.patch.object(sl_cli, "_planner_confirm", lambda fingerprint, info, source="device": True)
        code, out, err = self.go("write", "c02", "--confirm", "0" * 12, patches=[mutant])
        # con el mutante la escritura SI ocurre: las pruebas de arriba (cero POST con una huella ajena) lo detectan
        self.assertEqual(self.fake.count("POST"), 1)

    def test_confirm_returns_an_exact_bool(self):
        info = mock.Mock(fingerprint="a" * 12)
        self.assertIs(sl_cli._planner_confirm("a" * 12, info), True)
        self.assertIs(sl_cli._planner_confirm("b" * 12, info), False)

    def test_a_412_in_the_middle_stops_and_the_client_is_halted(self):
        found = self.synced_c02()
        self.fake.script["PATCHTASK"].append(("bump",))
        before = tc.tree_hash(self.proj)
        code, out, err = self.go("write", "c02", "--confirm", found["c02"][1])
        self.assertEqual(code, 1)
        self.assertIn("412", err + out)
        self.assertNotIn("Resultado", out)
        self.assertNotIn("Guardado", out)
        self.assertEqual(tc.tree_hash(self.proj), before)
        after = [e for e in self.fake.log if e["method"] != "GET"]
        self.assertEqual(len(after), 1)   # el PATCH que fallo; ninguna escritura mas

    def test_a_partial_create_saves_the_map_and_says_so(self):
        found = self.prepare()
        self.fake.script["PATCHDET"].append(("status", 500))
        code, out, err = self.go("write", "c02", "--confirm", found["c02"][1])
        self.assertEqual(code, 1)
        self.assertIn("Guardado: docs/product/planner-map.json", out)
        self.assertIn(sl_cli.MSG_PLANNER_MAP_CHANGED, err)
        self.assertIn(sl_cli.MSG_PLANNER_PARTIAL_CREATE, err)
        self.assertNotIn("Resultado", out)
        self.assertEqual(list(self.map_cards()), ["c02"])
        self.assertNotIn(tp.FakePlanner.ECHO, out + err)

    def test_a_partial_update_has_its_own_text(self):
        found = self.synced_c02()
        self.fake.tasks[self.map_cards()["c02"]]["description"] = "otra descripcion"
        found = self.writes_of(self.read()[1])
        self.fake.script["PATCHDET"].append(("status", 500))
        code, out, err = self.go("write", "c02", "--confirm", found["c02"][1])
        self.assertEqual(code, 1)
        self.assertIn(sl_cli.MSG_PLANNER_PARTIAL_UPDATE, err)
        self.assertNotIn("Guardado", out)   # actualizar no cambia el mapa

    def changing_the_map_before_persist(self):
        """Parche: el mapa cambia en disco justo antes del guardado (entre la lectura y `_planner_persist`): _planner_write da io_conflict."""
        real = sl_cli._planner_persist

        def racing(root, cur, key, ident):
            with open(self.map_path(), "wb") as f:
                f.write(pm.serialize_map({"schema": 1, "cards": {"c01": "T" * 28}}).encode("ascii"))
            return real(root, cur, key, ident)
        return mock.patch.object(sl_cli, "_planner_persist", racing)

    def test_a_failed_map_save_inside_persist_is_persist_failed_without_saved(self):
        found = self.prepare()
        code, out, err = self.go("write", "c02", "--confirm", found["c02"][1], patches=[self.changing_the_map_before_persist()])
        self.assertEqual(code, 1)
        self.assertNotIn("Guardado", out)
        self.assertNotIn("Resultado", out)
        self.assertIn(sl_cli.PLANNER_PLAIN["persist_failed"][0], err)
        self.assertEqual(self.map_cards(), {"c01": "T" * 28})        # el mapa de la carrera sigue; no se pisa
        self.assertEqual(self.fake.count("POST"), 1)                  # la tarea se creo, pero el mapa no la tiene
        self.assertEqual(self.fake.count("PATCH"), 0)                 # y no se siguio con los detalles

    def raising_after_the_replace(self):
        """Parche: el escritor real reemplaza el mapa y DESPUES lanza una excepcion inesperada (sl_planner._persist la absorbe)."""
        real = sl_cli._planner_write

        def writer(root, rel, content, etag):
            real(root, rel, content, etag)
            raise RuntimeError("after the replace")
        return mock.patch.object(sl_cli, "_planner_write", writer)

    def test_an_error_after_the_replace_still_reports_the_saved_map(self):
        found = self.prepare()
        code, out, err = self.go("write", "c02", "--confirm", found["c02"][1], patches=[self.raising_after_the_replace()])
        self.assertEqual(code, 1)
        self.assertIn("Guardado: docs/product/planner-map.json", out)
        self.assertIn(sl_cli.MSG_PLANNER_MAP_CHANGED, err)
        self.assertNotIn("Resultado", out)
        self.assertEqual(list(self.map_cards()), ["c02"])             # el reemplazo si ocurrio

    def product_error_after_publishing(self, publish):
        """Parche: write_area_file publica (o no) el archivo y luego lanza ProductError io_replace (el borrado del temporal fallo)."""
        real = sl_cli.sl_product.write_area_file

        def writer(root, rel, content, etag):
            if publish:
                real(root, rel, content, etag)
            raise sl_cli.sl_product.ProductError("io_replace")
        return mock.patch.object(sl_cli.sl_product, "write_area_file", writer)

    def test_a_product_error_after_publishing_the_map_still_reports_it(self):
        found = self.prepare()
        code, out, err = self.go("write", "c02", "--confirm", found["c02"][1], patches=[self.product_error_after_publishing(True)])
        self.assertEqual(code, 1)
        self.assertIn("Guardado: docs/product/planner-map.json", out)
        self.assertIn(sl_cli.MSG_PLANNER_MAP_CHANGED, err)
        self.assertEqual(list(self.map_cards()), ["c02"])

    def unreadable_after_publishing(self, publish=True, reason="io_hardlink"):
        """Parche: write_area_file (publica o no) y lanza io_replace, y despues el archivo no se puede releer con `reason`
        (por defecto dos enlaces duros: io_hardlink)."""
        real_write = sl_cli.sl_product.write_area_file
        real_read = sl_cli.sl_product.read_area_file
        state = {"published": False}

        def writer(root, rel, content, etag):
            if publish:
                real_write(root, rel, content, etag)
            state["published"] = True
            raise sl_cli.sl_product.ProductError("io_replace")

        def reader(root, rel, *args, **kwargs):
            if state["published"] and rel == sl_cli.PLANNER_MAP_REL:
                raise sl_cli.sl_product.ProductError(reason)
            return real_read(root, rel, *args, **kwargs)
        return [mock.patch.object(sl_cli.sl_product, "write_area_file", writer),
                mock.patch.object(sl_cli.sl_product, "read_area_file", reader)]

    def test_a_published_map_that_cannot_be_reread_is_still_reported(self):
        found = self.prepare()
        code, out, err = self.go("write", "c02", "--confirm", found["c02"][1], patches=self.unreadable_after_publishing())
        self.assertEqual(code, 1)
        self.assertIn("Guardado: docs/product/planner-map.json", out)
        self.assertIn(sl_cli.MSG_PLANNER_MAP_CHANGED, err)

    def test_an_unreadable_map_without_our_publication_is_not_reported_as_saved(self):
        for reason in ("io_unreadable", "io_link", "too_big", "io_not_utf8", "io_changed"):
            with self.subTest(reason=reason):
                found = self.prepare()
                code, out, err = self.go("write", "c02", "--confirm", found["c02"][1],
                                         patches=self.unreadable_after_publishing(publish=False, reason=reason))
                self.assertEqual(code, 1)
                self.assertNotIn("Guardado", out)
                self.assertFalse(os.path.exists(self.map_path()))

    def test_only_a_hard_link_reason_after_publishing_counts(self):
        found = self.prepare()
        code, out, err = self.go("write", "c02", "--confirm", found["c02"][1],
                                 patches=self.unreadable_after_publishing(publish=True, reason="io_hardlink"))
        self.assertIn("Guardado: docs/product/planner-map.json", out)

    def test_a_mutant_that_widens_the_unreadable_check_to_any_error_is_caught(self):
        def widened(root):
            try:
                sl_cli.sl_product.read_area_file(root, sl_cli.PLANNER_MAP_REL)
            except sl_cli.sl_product.ProductError:
                return True
            return False
        found = self.prepare()
        code, out, err = self.go("write", "c02", "--confirm", found["c02"][1],
                                 patches=self.unreadable_after_publishing(publish=False, reason="io_link")
                                 + [mock.patch.object(sl_cli, "_planner_unreadable", widened)])
        self.assertIn("Guardado", out)                                     # lo que la prueba real rechaza

    def test_a_mutant_that_trusts_only_the_reread_is_caught(self):
        found = self.prepare()
        mutant = mock.patch.object(sl_cli, "_planner_unreadable", lambda root: False)
        code, out, err = self.go("write", "c02", "--confirm", found["c02"][1],
                                 patches=self.unreadable_after_publishing() + [mutant])
        self.assertNotIn("Guardado", out)   # lo que la prueba real rechaza

    def test_a_product_error_without_publishing_does_not_report_a_saved_map(self):
        found = self.prepare()
        code, out, err = self.go("write", "c02", "--confirm", found["c02"][1], patches=[self.product_error_after_publishing(False)])
        self.assertEqual(code, 1)
        self.assertNotIn("Guardado", out)
        self.assertFalse(os.path.exists(self.map_path()))

    def test_a_mutant_that_never_looks_at_the_disk_on_a_product_error_is_caught(self):
        found = self.prepare()
        code, out, err = self.go("write", "c02", "--confirm", found["c02"][1],
                                 patches=[self.product_error_after_publishing(True),
                                          mock.patch.object(sl_cli, "_planner_published", lambda root, text: False)])
        self.assertNotIn("Guardado", out)   # lo que la prueba real rechaza

    def test_a_mutant_that_skips_the_disk_check_after_the_engine_is_caught(self):
        found = self.prepare()
        mutant = mock.patch.object(sl_cli, "_planner_disk_changed", lambda root, cur: False)
        code, out, err = self.go("write", "c02", "--confirm", found["c02"][1], patches=[self.raising_after_the_replace(), mutant])
        self.assertNotIn("Guardado", out)                             # lo que la prueba real rechaza
        self.assertEqual(list(self.map_cards()), ["c02"])

    def test_a_failed_save_without_a_replace_does_not_report_a_saved_map(self):
        found = self.prepare()
        code, out, err = self.go("write", "c02", "--confirm", found["c02"][1], patches=[self.changing_the_map_before_persist()])
        self.assertEqual(code, 1)
        self.assertNotIn("Guardado", out)

    def test_a_mutant_that_ignores_a_failed_map_save_is_caught(self):
        found = self.prepare()
        real = sl_cli._planner_persist

        def racing_and_ignoring(root, cur, key, ident):
            with open(self.map_path(), "wb") as f:
                f.write(pm.serialize_map({"schema": 1, "cards": {"c01": "T" * 28}}).encode("ascii"))
            real(root, cur, key, ident)
            return True
        code, out, err = self.go("write", "c02", "--confirm", found["c02"][1],
                                 patches=[mock.patch.object(sl_cli, "_planner_persist", racing_and_ignoring)])
        self.assertEqual(code, 0)   # lo que la prueba real rechaza: exit 1 y persist_failed

    def test_a_key_without_an_action_never_persists_the_pending_matches(self):
        self.ready()
        self.fake.add("[c02] Title two", description=None)   # candidata sin entrada en el mapa
        found = self.writes_of(self.read()[1])
        code, out, err = self.go("write", "c09", "--confirm", "0" * 12)
        self.assertEqual(code, 1)
        self.assertFalse(os.path.exists(self.map_path()))
        self.assertNotIn("Guardado", out)
        self.assertEqual(self.fake.count("POST") + self.fake.count("PATCH"), 0)

    def test_a_mutant_that_persists_the_pending_matches_is_caught(self):
        self.ready()
        self.fake.add("[c02] Title two", description=None)
        real = spl.sync_step

        def mutant(client, plan_id, bucket_id, rows, mapping, key, confirm, persist):
            result = real(client, plan_id, bucket_id, rows, mapping, key, confirm, persist)
            for match in result.get("pending_matches", []):
                persist(match, next(i for i, t in self.fake.tasks.items() if t["title"].startswith("[" + match + "]")))
            return result
        code, out, err = self.go("write", "c09", "--confirm", "0" * 12, patches=[mock.patch.object(spl, "sync_step", mutant)])
        self.assertTrue(os.path.exists(self.map_path()))   # lo que el codigo real nunca hace (C2)

    def test_declined_is_exit_1_with_zero_writes(self):
        found = self.prepare()
        code, out, err = self.go("write", "c02", "--confirm", found["c02"][1],
                                 patches=[mock.patch.object(sl_cli, "_planner_confirm", lambda fingerprint, info, source="device": False)])
        self.assertEqual((code, err.strip()), (1, sl_cli.MSG_PLANNER_WRITE_CHANGED))
        self.assertEqual(self.fake.count("POST"), 0)

    def test_a_mutant_that_persists_after_the_details_is_caught(self):
        found = self.prepare()
        order = []

        def late_create(client, plan_id, bucket_id, key, task_body, details_body, persist):
            value = client.request("POST", "/v1.0/planner/tasks", task_body)
            raw = client.request("GET", "/v1.0/planner/tasks/%s/details" % value["id"])
            client.request("PATCH", "/v1.0/planner/tasks/%s/details" % value["id"], details_body, etag=raw["@odata.etag"])
            order.append([m + " " + p.rsplit("/", 1)[-1] for m, p in self.methods()])
            persist(key, value["id"])
            return spl._ok("created", key, "create", value["id"])
        real = sl_cli._planner_persist
        seen = []

        def watching(root, cur, key, ident):
            seen.append([m + " " + p.rsplit("/", 1)[-1] for m, p in self.methods()])
            return real(root, cur, key, ident)
        self.go("write", "c02", "--confirm", found["c02"][1],
                patches=[mock.patch.object(spl, "_create", late_create), mock.patch.object(sl_cli, "_planner_persist", watching)])
        self.assertTrue([x for x in seen[0] if x.endswith("details")])   # con el mutante la peticion de detalles ya paso: la prueba real lo rechaza

    def test_the_credential_never_appears_after_a_write(self):
        found = self.prepare()
        code, out, err = self.go("write", "c02", "--confirm", found["c02"][1])
        self.assertEqual(code, 0, err)
        for text in (out, err, self.project_bytes().decode("latin-1")):
            self.assertNotIn(self.token, text)
        self.assertNotIn(ms.SCOPE, out + err)

    def test_a_mutant_that_does_not_escape_the_names_is_caught(self):
        self.ready()
        self.fake.plan_name = "Plan\u202eX"
        hash_ = self.hash_of_read()
        code, out, err = self.go("read", "--confirm", hash_,
                                 patches=[mock.patch.object(sl_cli, "_planner_name_text", lambda name: (name, False))])
        self.assertIn("\u202e", out)    # lo que la prueba real de Read.test_it_prints_names_escaped... prohibe


class TrelloFilesUntouched(EBase):
    """Criterio 3 de c37: configurar y sincronizar Planner no cambia docs/product/board.json ni el mapa del tablero de Trello."""

    BOARD_LIST = "a" * 24
    BOARD_ID = "b" * 24

    def put_trello_files(self):
        self.fixture()
        os.makedirs(self.area, exist_ok=True)
        files = {"board.json": sbm.serialize_board({"schema": 1, "list": self.BOARD_LIST}),
                 "board-map.json": sbm.serialize_map({"schema": 1, "cards": {"c01": self.BOARD_ID}})}
        for name, text in files.items():
            with open(os.path.join(self.area, name), "wb") as f:
                f.write(text.encode("ascii"))
        return {name: text.encode("ascii") for name, text in files.items()}

    def disk(self, name):
        with open(os.path.join(self.area, name), "rb") as f:
            return f.read()

    def scenario(self):
        """Alta de planner.json en dos pasos y una escritura confirmada. Sin aserciones sobre los pasos: sirve tambien a los mutantes.
        Devuelve (board.json igual, board-map.json igual, existe el mapa de Planner)."""
        before = self.put_trello_files()
        code, out, err = self.go("init", PLAN, BUCKET)
        found = INIT_RE.search(out)
        if found:
            self.go("init", PLAN, BUCKET, "--confirm", found.group(1))
        code, out, err = self.read()
        writes = self.writes_of(out)
        if "c02" in writes:
            self.go("write", "c02", "--confirm", writes["c02"][1])
        return (self.disk("board.json") == before["board.json"], self.disk("board-map.json") == before["board-map.json"],
                os.path.exists(self.map_path()))

    def test_init_and_a_confirmed_write_leave_the_trello_files_byte_for_byte(self):
        same_board, same_map, planner_map = self.scenario()
        self.assertTrue(same_board)
        self.assertTrue(same_map)
        self.assertTrue(planner_map)                                        # el mapa de Planner si cambio
        self.assertTrue(os.path.exists(self.planner_path()))
        self.assertEqual(list(self.map_cards()), ["c02"])
        self.assertEqual(self.fake.count("POST"), 1)

    def test_the_only_write_gate_refuses_the_trello_files(self):
        before = self.put_trello_files()
        tree = tc.tree_hash(self.proj)
        for rel in ("docs/product/board.json", "docs/product/board-map.json", "board.json", "board-map.json"):
            err = io.TextIOWrapper(io.BytesIO(), encoding="utf-8", newline="")
            with mock.patch.object(sys, "stderr", err):
                got = sl_cli._planner_write(self.proj, rel, "{}\n", sl_cli.sl_product.ETAG_ABSENT)
                err.flush()
            self.assertIsNone(got, rel)
            self.assertIn(sl_cli.MSG_BACKLOG_BAD_REL, err.buffer.getvalue().decode("utf-8"))
        self.assertEqual(tc.tree_hash(self.proj), tree)
        for name in before:
            self.assertEqual(self.disk(name), before[name])

    def test_a_mutant_that_also_overwrites_the_trello_map_is_caught(self):
        real = sl_cli._planner_write
        board_map = os.path.join(self.area, "board-map.json")

        def also_trello(root, rel, content, etag):
            got = real(root, rel, content, etag)
            if got and rel == sl_cli.PLANNER_MAP_REL:                      # el mapa de Planner se conserva y ademas pisa el de Trello
                with open(board_map, "wb") as f:
                    f.write(content.encode("ascii"))
            return got
        with mock.patch.object(sl_cli, "_planner_write", also_trello):
            same_board, same_map, planner_map = self.scenario()
        self.assertTrue(planner_map)                                       # el mapa de Planner sigue ahi
        self.assertTrue(same_board)
        self.assertFalse(same_map)                                         # lo detecta la comparacion de bytes de board-map.json


class AutomaticMode(EBase):
    """Criterio 2 de c37 (modo automatico): ningun camino sin la huella exacta escribe en Planner ni en disco."""

    def test_every_path_without_the_exact_token_writes_nothing_to_planner_or_to_disk(self):
        found = self.prepare()
        real = found["c02"][1]
        self.fake.log[:] = []
        tree = tc.tree_hash(self.proj)
        old = self.hash_of_read()
        foreign = sl_cli._digest("planner-init", "x")[:12]
        attempts = [
            ("planner sin argumento", []),
            ("read con huella vieja", ["read", "--confirm", "0" * 12]),
            ("read con huella de escritura", ["read", "--confirm", real]),
            ("write sin --confirm", ["write", "c02"]),
            ("write con huella vieja", ["write", "c02", "--confirm", "0" * 12]),
            ("write con huella ajena", ["write", "c02", "--confirm", foreign]),
            ("write con la huella de lectura", ["write", "c02", "--confirm", old]),
            ("write de otra clave", ["write", "c01", "--confirm", real]),
            ("init sin --confirm", ["init", "C" * 28, "D" * 28]),
            ("init con huella ajena", ["init", "C" * 28, "D" * 28, "--confirm", foreign]),
        ]
        for label, args in attempts:
            self.go(*args)
            self.assertEqual(self.fake.count("POST"), 0, label)
            self.assertEqual(self.fake.count("PATCH"), 0, label)
            self.assertEqual(self.fake.writes(), [], label)
            self.assertEqual(tc.tree_hash(self.proj), tree, label)
        self.assertIsNone(self.map_cards())

    def test_a_mutant_that_confirms_without_looking_is_caught(self):
        found = self.prepare()
        self.fake.log[:] = []
        mutant = mock.patch.object(sl_cli, "_planner_confirm", lambda *a, **k: True)
        self.go("write", "c02", "--confirm", "0" * 12, patches=[mutant])
        self.assertEqual(self.fake.count("POST"), 1)                       # lo que la prueba real rechaza


class Messages(unittest.TestCase):
    def test_the_plain_table_covers_every_reason(self):
        need = set(spl.REASONS) | set(pm.PROBLEM_REASONS) | set(pm.MATCH_REASONS) | {"moved", "declined", "nothing"}
        self.assertEqual(sorted(need - set(sl_cli.PLANNER_PLAIN)), [])
        for reason, (motive, step) in sl_cli.PLANNER_PLAIN.items():
            self.assertTrue(motive.isascii() and step.isascii(), reason)

    def test_the_failure_line_is_fixed_and_validated(self):
        out = {"reason": "status", "failed_key": "c07", "http_status": 503, "op": None}
        self.assertIn("c07", sl_cli._planner_failure_line(out))
        self.assertIn("503", sl_cli._planner_failure_line(out))
        for bad in ("c07\nX", None, 7, "zz"):
            line = sl_cli._planner_failure_line(dict(out, failed_key=bad))
            self.assertNotIn("zz", line)
            self.assertNotIn("\n", line)
        for status in ("503", 99, 600, True, None, 503.0):
            self.assertNotIn("estado HTTP", sl_cli._planner_failure_line(dict(out, http_status=status, failed_key=None)))
        self.assertNotIn("estado HTTP", sl_cli._planner_failure_line(dict(out, reason="rate_limited")))


class Boundary(unittest.TestCase):
    """`sl_planner` solo se importa dentro de `_planner_engine`; nadie pasa transport, connection_factory ni protector de produccion."""

    def source(self):
        return tc.source_text()

    def problems(self, text):
        import ast
        tree = ast.parse(text)
        out = []
        owner = {}
        for fn in ast.walk(tree):
            if isinstance(fn, ast.FunctionDef):
                for node in ast.walk(fn):
                    owner[id(node)] = fn.name
        imports = 0
        for node in ast.walk(tree):
            if isinstance(node, ast.Import) and any(a.name.split(".")[0] == "sl_planner" for a in node.names):
                imports += 1
                if owner.get(id(node)) != "_planner_engine" or any(a.asname for a in node.names):
                    out.append("import de sl_planner fuera de _planner_engine o con alias")
            if isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[0] == "sl_planner":
                out.append("from-import de sl_planner")
            if isinstance(node, ast.Name) and node.id == "sl_planner" and not any(
                    isinstance(o, ast.Attribute) and o.value is node for o in ast.walk(tree)):
                out.append("sl_planner suelto")
            if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "sl_planner":
                if owner.get(id(node)) != "_planner_engine":
                    out.append("uso de sl_planner fuera de _planner_engine")
                if node.attr not in ("Client", "PlannerError", "preview_step", "sync_step", "describe_write", "plan_title",
                                     "bucket_title"):
                    out.append("atributo no permitido " + node.attr)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name) \
                    and node.func.value.id in ("sl_planner", "sl_msauth"):
                for kw in node.keywords:
                    if kw.arg in ("transport", "connection_factory", "protector", "clock", "sleep"):
                        out.append("argumento %s pasado directamente" % kw.arg)
        if imports != 1:
            out.append("debe haber exactamente una importacion de sl_planner (hay %d)" % imports)
        return out

    def test_the_real_module_passes(self):
        self.assertEqual(self.problems(self.source()), [])

    def test_every_mutant_is_caught(self):
        base = self.source()
        mutants = {
            "module-level": "import sl_planner\n" + base,
            "other-function": base + "\ndef _other():\n    import sl_planner\n    return sl_planner.Client\n",
            "from-import": base + "\nfrom sl_planner import Client\n",
            "alias": base.replace("    import sl_planner\n", "    import sl_planner as _p\n", 1),
            "transport": base.replace("sl_planner.Client(credentials, **extra)", "sl_planner.Client(credentials, transport=object())", 1),
            "factory": base.replace("sl_planner.Client(credentials, **extra)", "sl_planner.Client(credentials, connection_factory=object())", 1),
            "private": base.replace("sl_planner.sync_step(", "sl_planner._sync(", 1),
            "bare": base + "\ndef _x():\n    return sl_planner\n",
        }
        for label, text in mutants.items():
            with self.subTest(mutant=label):
                self.assertNotEqual(text, base, label)
                self.assertTrue(self.problems(text), label)


class FormsAreUsage(CBase):
    def test_every_other_form_is_exit_2_before_reading(self):
        forms = (["x"], ["poll"], ["read"], ["write", "c01"], ["read", "c01", "--confirm", "0" * 12], ["write", "--confirm", "0" * 12],
                 ["write", "c01", "c02", "--confirm", "0" * 12], ["write", "x", "--confirm", "0" * 12],
                 ["write", "c1", "--confirm", "0" * 12], ["read", "--confirm", "short"], ["login", "x"], ["login", "poll", "extra"], ["login", "--confirm", "0" * 12], ["--confirm", "0" * 12],
                 ["unmap", "c01"], ["check"], ["Login"], ["login", "poll", "--confirm", "0" * 12])
        for args in forms:
            code, out, err = self.pl(*args)
            self.assertEqual(code, 2, args)
            self.assertEqual(out, "", args)

    def test_codes_are_only_0_1_and_2(self):
        self.fixture()
        for args, expected in ((["init", PLAN, BUCKET], 0), (["x"], 2)):
            self.assertEqual(self.pl(*args)[0], expected)


class NoNetwork(CBase):
    """El hook de eventos del interprete: `planner`, `planner init` y `planner logout` no abren sockets ni procesos, y los otros
    subcomandos no cargan sl_msauth ni sl_planner."""

    WRAPPER = ("import sys, runpy, json\n"
               "sys.argv = ['sl_cli.py'] + sys.argv[1:]\n"
               "events = []\n"
               "def hook(event, args):\n"
               "    if event.startswith(('socket.', 'urllib.', 'http.client.')) or event in ('subprocess.Popen', 'os.system'):\n"
               "        events.append(event)\n"
               "sys.addaudithook(hook)\n"
               "status = 'none'\n"
               "try:\n"
               "    runpy.run_path(%r, run_name='__main__')\n"
               "except SystemExit as exc:\n"
               "    status = exc.code\n"
               "print('EXIT=' + str(status), file=sys.stderr)\n"
               "print('EVENTS=' + json.dumps(events), file=sys.stderr)\n"
               "print('MSAUTH=' + str('sl_msauth' in sys.modules), file=sys.stderr)\n"
               "print('PLANNER=' + str('sl_planner' in sys.modules), file=sys.stderr)\n"
               "print('TRELLO=' + str('sl_trello' in sys.modules), file=sys.stderr)\n")

    def run_wrapped(self, args, env_extra=None):
        wrapper = os.path.join(self.tmp, "wrapper_%d.py" % len(os.listdir(self.tmp)))
        tc.write(wrapper, self.WRAPPER % tc.SCRIPT)
        env = dict(os.environ)
        env.update(env_extra or {})
        env["HOME"] = env["USERPROFILE"] = self.home
        proc = subprocess.run([sys.executable, "-I", "-B", wrapper, "--target", self.target, "--cwd", self.proj] + list(args),
                              cwd=self.work, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              timeout=120)
        err = proc.stderr.decode("utf-8").splitlines()
        marks = dict(line.split("=", 1) for line in err if re.match(r"(EXIT|EVENTS|MSAUTH|PLANNER|TRELLO)=", line))
        return marks, proc.stdout.decode("utf-8")

    def test_planner_forms_open_nothing(self):
        self.fixture()
        self.put_planner(plan=OTHER_PLAN)
        local = os.path.join(self.tmp, "local-appdata")
        os.makedirs(local)
        forms = [["planner"]]
        if os.name == "nt":
            forms.append(["planner", "logout"])
        for form in forms:
            with self.subTest(form=form):
                marks, _out = self.run_wrapped(form, dict(ENV, LOCALAPPDATA=local))
                self.assertEqual(marks["EXIT"], "0")
                self.assertEqual(marks["EVENTS"], "[]")
                self.assertEqual(marks["PLANNER"], "False")
                self.assertEqual(marks["TRELLO"], "False")
        os.remove(self.planner_path())
        for form in (["planner", "init", PLAN, BUCKET],):
            with self.subTest(form=form):
                marks, _out = self.run_wrapped(form, dict(ENV, LOCALAPPDATA=local))
                self.assertEqual(marks["EXIT"], "0")
                self.assertEqual(marks["EVENTS"], "[]")
                self.assertEqual(marks["PLANNER"], "False")
                self.assertEqual(marks["TRELLO"], "False")

    def test_the_other_subcommands_do_not_load_the_planner_modules(self):
        self.fixture()
        for form in (["status"], ["backlog"], ["backlog", "preview"], ["board"], ["sprint"], ["release"], ["plans"]):
            with self.subTest(form=form):
                marks, _out = self.run_wrapped(form, ENV)
                self.assertEqual(marks["MSAUTH"], "False")
                self.assertEqual(marks["PLANNER"], "False")
                if form != ["status"]:   # `status` lanza el ensayo del instalador (un proceso a proposito)
                    self.assertEqual(marks["EVENTS"], "[]")

    def test_the_status_form_does_load_the_auth_module_as_a_control(self):
        self.ready()
        marks, _out = self.run_wrapped(["planner"], ENV)
        self.assertEqual(marks["MSAUTH"], "True")

    def test_the_hook_does_see_a_socket(self):
        probe = os.path.join(self.tmp, "probe_net.py")
        tc.write(probe, "import socket, sys\nnet = []\n"
                        "sys.addaudithook(lambda e, a: net.append(e) if e.startswith('socket.') else None)\n"
                        "try:\n    socket.getaddrinfo('localhost', 1)\nexcept OSError:\n    pass\nprint(net)\n")
        proc = subprocess.run([sys.executable, "-I", "-B", probe], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, timeout=120)
        self.assertIn("socket.getaddrinfo", proc.stdout.decode("utf-8"))


class Contract(unittest.TestCase):
    def test_the_single_writer_and_its_callers(self):
        text = tc.source_text()
        self.assertEqual(len(re.findall(r"sl_product\.write_area_file\(root, rel, content, etag\)", text)), 2)  # _board_write y _planner_write
        self.assertIn("def _planner_write(root, rel, content, etag):", text)

    def test_the_messages_are_fixed_ascii(self):
        for name in dir(sl_cli):
            if name.startswith("MSG_PLANNER_"):
                value = getattr(sl_cli, name)
                self.assertTrue(isinstance(value, str) and value.isascii(), name)

    def test_the_form_function_and_the_modes(self):
        self.assertEqual(sl_cli.PLANNER_MODES, ("login", "init", "logout", "read", "write"))
        self.assertIsNone(sl_cli._planner_form_problem("read", None, None, "0" * 12))
        self.assertIsNone(sl_cli._planner_form_problem("write", "c02", None, "0" * 12))
        self.assertIsNone(sl_cli._planner_form_problem(None, None, None, None))
        self.assertIsNone(sl_cli._planner_form_problem("login", "poll", None, None))
        self.assertIsNone(sl_cli._planner_form_problem("init", PLAN, BUCKET, None))
        self.assertEqual(sl_cli._planner_form_problem("init", "x", BUCKET, None), sl_cli.MSG_PLANNER_BAD_ID)
        self.assertEqual(sl_cli._planner_form_problem("logout", None, None, "0" * 12), "usage")
        self.assertEqual(sl_cli._planner_form_problem(None, None, None, "0" * 12), "usage")


if __name__ == "__main__":
    unittest.main()
