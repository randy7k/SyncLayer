"""Pruebas de la seleccion de la fuente del token de Planner (tarjeta c38, FR-15 f y k; solo biblioteca estandar).

La fuente la elige SOLO la variable de entorno SYNCLAYER_PLANNER_TOKEN_SOURCE: ausente = codigo de dispositivo; `azcli` = Azure CLI
(reconocida, sin conectar); cualquier otro valor falla cerrado con un mensaje fijo sin eco. Ningun archivo del repositorio la elige. Los
valores son sinteticos. Sin nombres de agente como literal (PARAMETRIZED de tests/test_rename.py). Los mutantes se EJECUTAN: cada uno
debe hacer fallar la comprobacion que lo vigila.
"""

import ast
import importlib.util
import io
import json
import os
import re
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
import sl_msauth as ms  # noqa: E402
import test_sl_cli as tc  # noqa: E402
import test_sl_launcher as tl  # noqa: E402
import test_sl_planner_cmd as spc  # noqa: E402

_spec = importlib.util.spec_from_file_location("launcher_c38", os.path.join(ROOT, "synclayer", "launcher.py"))
launcher = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(launcher)

VAR = "SYNCLAYER_PLANNER_TOKEN_SOURCE"
ENV = spc.ENV
HOSTILE = VAR + "=azcli"
BAD_VALUES = ("AZCLI", "device", "azcli ", " azcli", "az-cli", "zqx-other-source-zqx", "1", "true", "")
# Valores que no pueden aparecer en ninguna parte de un mensaje fijo ni de una ruta: para comprobar el "sin eco" en stdout y stderr.
ECHO_VALUES = ("zqx-other-source-zqx", "Zk9-not-a-source-4471", "azcli-zq8")


def read_tool(name):
    with open(os.path.join(TOOLS, name), encoding="utf-8") as f:
        return f.read()


def fake_started():
    return types.SimpleNamespace(user_code="ABCD1234", verification_uri="https://microsoft.com/devicelogin")


class Base(spc.CBase):
    WRAPPER = spc.NoNetwork.WRAPPER
    run_wrapped = spc.NoNetwork.run_wrapped

    def setUp(self):
        super().setUp()
        patcher = mock.patch.dict(os.environ)
        patcher.start()
        self.addCleanup(patcher.stop)
        os.environ.pop(VAR, None)

    def run_full(self, argv, env_extra):
        """Como run_wrapped (hook de eventos del interprete, subproceso) pero devuelve tambien el stderr sin las marcas: (marcas, stdout, stderr)."""
        wrapper = os.path.join(self.tmp, "wrapper_%d.py" % len(os.listdir(self.tmp)))
        tc.write(wrapper, self.WRAPPER % tc.SCRIPT)
        env = dict(os.environ)
        env.update(env_extra)
        env["HOME"] = env["USERPROFILE"] = self.home
        proc = subprocess.run([sys.executable, "-I", "-B", wrapper, "--target", self.target, "--cwd", self.proj] + list(argv),
                              cwd=self.work, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              timeout=120)
        lines = proc.stderr.decode("utf-8").splitlines()
        marker = re.compile(r"(EXIT|EVENTS|MSAUTH|PLANNER|TRELLO)=")
        marks = dict(line.split("=", 1) for line in lines if marker.match(line))
        err = "\n".join(line for line in lines if not marker.match(line))
        return marks, proc.stdout.decode("utf-8"), err

    def go(self, argv, value=None):
        """sl_cli.main en proceso con el entorno de la prueba: (codigo, stdout, stderr)."""
        with mock.patch.dict(os.environ):
            if value is None:
                os.environ.pop(VAR, None)
            else:
                os.environ[VAR] = value
            with mock.patch.object(ms, "start_login", side_effect=AssertionError("no debe iniciar el codigo de dispositivo")), \
                    mock.patch.object(ms, "refresh", side_effect=AssertionError("no debe canjear ninguna sesion")):
                return self.run_inprocess(argv, service={"config": object(), "cache": object()})


class UnsetVariable(Base):
    """Criterio 1: sin la variable, codigo de dispositivo; ni aviso ni proceso aunque el repositorio traiga texto que pretende elegir."""

    def hostile_repo(self):
        """Criterio 1: TODOS los archivos de un repositorio de prueba que pueden traer texto o una clave que pretenda elegir la fuente
        (PRD, product.json, planner.json, tarjetas, HISTORY.md, la configuracion del proyecto, .env y los ajustes de Claude Code).
        Esto demuestra que sl_cli no lee esos archivos para decidir la fuente; NO demuestra que Claude Code no aplique un `env`
        versionado de .claude/settings.json al lanzarse (limite declarado: lo cubre la tarjeta c43)."""
        state = self.fixture(titles={"c01": HOSTILE, "c02": VAR + " azcli", "c03": "source=azcli"})
        self.put_history(spc.tbc.history_text(extra="\n- " + HOSTILE + "\n"))
        self.put_planner()
        prd = spc.tbc.pr.prd_text(name=spc.tbc.MARKS["prd"]).replace("- FR-01: text", "- FR-01: " + HOSTILE)
        self.assertIn(HOSTILE, prd)
        self.put_prd(prd)
        state["prd"]["sha256"] = spc.tbc.tb.canon_sha(prd)
        self.put_state(state)
        with open(os.path.join(self.proj, ".env"), "w", encoding="ascii") as f:
            f.write(HOSTILE + "\n")
        os.makedirs(os.path.join(self.proj, ".claude"), exist_ok=True)
        with open(os.path.join(self.proj, ".claude", "settings.json"), "w", encoding="ascii") as f:
            f.write('{"env": {"%s": "azcli"}}\n' % VAR)
        with open(os.path.join(self.proj, ".claude", "synclayer-config.json"), "w", encoding="ascii") as f:
            f.write('{"level": 3, "source": "azcli"}\n')

    def add_key(self, path, key="source", value="azcli"):
        with open(path, "rb") as f:
            data = json.loads(f.read().decode("ascii"))
        data[key] = value
        with open(path, "wb") as f:
            f.write((json.dumps(data, indent=1) + "\n").encode("ascii"))

    def test_status_uses_the_device_flow_without_the_notice_or_processes(self):
        self.hostile_repo()
        marks, out = self.run_wrapped(["planner"], ENV)
        self.assertEqual(marks["EXIT"], "0")
        self.assertEqual(marks["EVENTS"], "[]")
        self.assertIn("Credenciales de Planner: definidas", out)
        self.assertNotIn("Tasks.ReadWrite", out)
        self.assertNotIn(sl_cli.MSG_PLANNER_SOURCE_AZCLI_WARNING, out)
        self.assertNotIn("Fuente del token de Planner", out)
        self.assertRegex(out, r"Huella de la lectura: [0-9a-f]{12}")

    def test_login_starts_the_device_flow_even_with_hostile_files(self):
        self.hostile_repo()
        calls = []

        def start(config, cache, **extra):
            calls.append(1)
            return fake_started()
        with mock.patch.dict(os.environ), mock.patch.object(ms, "start_login", start):
            os.environ.pop(VAR, None)
            code, out, err = self.run_inprocess(["planner", "login"], service={"config": object(), "cache": object()})
        self.assertEqual((code, err), (0, ""), out)
        self.assertEqual(calls, [1])
        self.assertIn("Codigo de usuario: ABCD1234", out)
        self.assertNotIn("Tasks.ReadWrite", out.replace(sl_cli.MSG_PLANNER_NOTE, ""))

    def assert_device_flow_status(self, marks, out):
        self.assertEqual(marks["EVENTS"], "[]")
        self.assertEqual(marks["PLANNER"], "False")
        self.assertNotIn(sl_cli.MSG_PLANNER_SOURCE_AZCLI_WARNING, out)
        self.assertNotIn("Fuente del token de Planner", out)

    def file_source_problems(self):
        """`planner login` no lee el producto, asi que un archivo invalido NO tapa una fuente tomada de el: con la variable ausente debe
        iniciar el codigo de dispositivo (exit 0, start_login llamado). Igual `read`: debe llegar al motor (la fuente no es azcli)."""
        problems = []
        calls = []

        def start(config, cache, **extra):
            calls.append(1)
            return fake_started()
        with mock.patch.object(ms, "start_login", start):
            code, out, err = self.run_inprocess(["planner", "login"], service={"config": object(), "cache": object()})
        if (code, calls) != (0, [1]):
            problems.append("login con un archivo con clave `source` no inicio el codigo de dispositivo (exit %r)" % (code,))
        reached = []
        with mock.patch.object(sl_cli, "_planner_do_read", lambda root, confirm, source: reached.append(1) or 0):
            self.run_inprocess(["planner", "read", "--confirm", "0" * 12], service={"config": object(), "cache": object()})
        if not reached:
            problems.append("read con un archivo con clave `source` no llego al motor")
        return problems

    def file_reader(self):
        """Mutante: un lector que toma la fuente de planner.json o product.json (azcli si traen la clave `source`)."""
        paths = (self.planner_path(), self.state_path)

        def reader(source=None):
            for path in paths:
                with open(path, "rb") as f:
                    if b'"source"' in f.read():
                        return ms.SOURCE_AZCLI
            return ms.SOURCE_DEVICE
        return reader

    def check_extra_key_in(self, path_of):
        self.hostile_repo()
        self.add_key(path_of())
        marks, out, err = self.run_full(["planner"], ENV)
        self.assert_device_flow_status(marks, out)
        self.assertEqual(marks["EXIT"], "1")   # esquema cerrado: la clave de mas es un archivo invalido, no una fuente
        self.assertNotIn("azcli", (out + err).replace(HOSTILE, ""))
        self.assertEqual(self.file_source_problems(), [])

    def test_an_extra_source_key_in_planner_json_changes_nothing_and_never_selects_azcli(self):
        self.check_extra_key_in(self.planner_path)

    def test_an_extra_source_key_in_product_json_changes_nothing_and_never_selects_azcli(self):
        self.check_extra_key_in(lambda: self.state_path)

    def test_a_reader_that_takes_the_source_from_the_files_is_detected_in_planner_run_and_the_gate(self):
        self.hostile_repo()
        self.add_key(self.planner_path())
        self.add_key(self.state_path)
        self.assertEqual(self.file_source_problems(), [])
        with mock.patch.object(ms, "read_token_source", self.file_reader()):   # lo llama _planner_run directamente
            self.assertNotEqual(self.file_source_problems(), [])

    def test_a_planner_source_that_takes_it_from_the_files_is_detected(self):
        self.hostile_repo()
        self.add_key(self.planner_path())
        reader = self.file_reader()
        with mock.patch.object(sl_cli, "_planner_source", lambda: reader()):
            problems = self.file_source_problems()
        self.assertEqual(len(problems), 1)
        self.assertIn("read", problems[0])

    def test_the_project_configuration_with_a_source_key_does_not_select_azcli(self):
        self.hostile_repo()   # ya trae .claude/synclayer-config.json con "source": "azcli"
        marks, out, err = self.run_full(["planner"], ENV)
        self.assert_device_flow_status(marks, out)
        self.assertEqual(marks["EXIT"], "0")


class AzureCliSelected(Base):
    """Criterios 2 y 4: con azcli la vista previa avisa del alcance y `login`, `read` y `write` salen con mensaje fijo y sin red."""

    def test_status_shows_the_fixed_notice_naming_the_scope_and_opens_nothing(self):
        self.ready()
        marks, out = self.run_wrapped(["planner"], dict(ENV, **{VAR: "azcli"}))
        self.assertEqual(marks["EXIT"], "0")
        self.assertEqual(marks["EVENTS"], "[]")
        self.assertEqual(marks["PLANNER"], "False")
        self.assertIn(sl_cli.MSG_PLANNER_SOURCE_AZCLI_WARNING, out.splitlines())
        self.assertIn("Tasks.ReadWrite", out)
        self.assertIn("Fuente del token de Planner: azcli (Azure CLI)", out)
        self.assertIn(sl_cli.MSG_PLANNER_SOURCE_AZCLI_NO_TOKEN, out.splitlines())
        self.assertNotIn("Huella de la lectura", out)   # sin fuente conectada no hay lectura que confirmar

    def test_login_read_and_write_exit_nonzero_with_a_fixed_message_and_no_network(self):
        self.ready()
        cases = (
            (["planner", "login"], sl_cli.MSG_PLANNER_SOURCE_AZCLI_LOGIN, False),
            (["planner", "login", "poll"], sl_cli.MSG_PLANNER_SOURCE_AZCLI_LOGIN, False),
            (["planner", "read", "--confirm", "0" * 12], sl_cli.MSG_PLANNER_SOURCE_AZCLI_UNAVAILABLE, True),
            (["planner", "write", "c01", "--confirm", "0" * 12], sl_cli.MSG_PLANNER_SOURCE_AZCLI_UNAVAILABLE, True),
        )
        for argv, message, notice in cases:
            with self.subTest(argv=argv):
                marks, out = self.run_wrapped(argv, dict(ENV, **{VAR: "azcli"}))
                self.assertEqual(marks["EXIT"], "1")
                self.assertEqual(marks["EVENTS"], "[]")
                self.assertEqual(marks["PLANNER"], "False")
                self.assertEqual(sl_cli.MSG_PLANNER_SOURCE_AZCLI_WARNING in out.splitlines(), notice)
                code, out, err = self.go(argv, "azcli")
                self.assertEqual((code, err.strip()), (1, message))
                self.assertNotIn("Codigo de usuario", out)

    def test_the_notice_and_messages_are_fixed_ascii_and_name_the_scope(self):
        for name in ("MSG_PLANNER_SOURCE_BAD", "MSG_PLANNER_SOURCE_AZCLI_WARNING", "MSG_PLANNER_SOURCE_AZCLI_LOGIN",
                     "MSG_PLANNER_SOURCE_AZCLI_UNAVAILABLE", "MSG_PLANNER_SOURCE_AZCLI_NO_TOKEN"):
            value = getattr(sl_cli, name)
            self.assertTrue(value.isascii() and "\n" not in value, name)
        self.assertIn("Tasks.ReadWrite", sl_cli.MSG_PLANNER_SOURCE_AZCLI_WARNING)

    def test_logout_is_the_same_with_and_without_azcli(self):
        removed = lambda cache: ("token.bin",)   # noqa: E731
        results = []
        for value in (None, "azcli"):
            with mock.patch.object(ms, "logout", removed):
                results.append(self.go(["planner", "logout"], value))
        self.assertEqual(results[0], results[1])
        self.assertEqual(results[0][0], 0)


class UnknownValue(Base):
    """Criterio 3: un valor no reconocido sale con codigo distinto de 0 y mensaje fijo, sin eco, sin red ni procesos, sin caer a otra fuente."""

    def test_the_reader_returns_none_for_anything_but_the_two_sources(self):
        self.assertEqual(ms.read_token_source({}), ms.SOURCE_DEVICE)
        self.assertEqual(ms.read_token_source({VAR: "azcli"}), ms.SOURCE_AZCLI)
        for value in BAD_VALUES + ("", "\x00", None.__class__, 5, b"azcli"):
            with self.subTest(value=value):
                self.assertIsNone(ms.read_token_source({VAR: value}))

    def test_every_form_that_needs_a_token_fails_closed_without_echo_network_or_processes(self):
        self.ready()
        forms = (["planner"], ["planner", "login"], ["planner", "login", "poll"], ["planner", "read", "--confirm", "0" * 12],
                 ["planner", "write", "c01", "--confirm", "0" * 12])
        for value in BAD_VALUES + ECHO_VALUES:
            for argv in forms:
                with self.subTest(value=value, argv=argv):
                    marks, out, err = self.run_full(argv, dict(ENV, **{VAR: value}))
                    self.assertEqual(marks["EXIT"], "1")
                    self.assertEqual(marks["EVENTS"], "[]")
                    self.assertEqual(marks["PLANNER"], "False")
                    self.assertNotIn("Codigo de usuario", out)
                    self.assertIn(sl_cli.MSG_PLANNER_SOURCE_BAD, err)
        for value in ECHO_VALUES:   # sin eco: el valor no aparece ni en stdout ni en stderr (ya sin el mensaje fijo)
            for argv in forms:
                with self.subTest(echo=value, argv=argv):
                    marks, out, err = self.run_full(argv, dict(ENV, **{VAR: value}))
                    self.assertNotIn(value, out)
                    self.assertNotIn(value, err.replace(sl_cli.MSG_PLANNER_SOURCE_BAD, ""))
        for argv in forms:
            with self.subTest(inproc=argv):
                code, out, err = self.go(argv, "zqx-other-source-zqx")
                self.assertEqual((code, err.strip()), (1, sl_cli.MSG_PLANNER_SOURCE_BAD))
                self.assertNotIn("zqx-other-source-zqx", out + err)
                self.assertNotIn("Tasks.ReadWrite", out)   # tampoco cae a azcli

    def test_an_empty_value_is_not_the_unset_case(self):
        self.ready()
        code, out, err = self.go(["planner", "login"], "")
        self.assertEqual((code, err.strip()), (1, sl_cli.MSG_PLANNER_SOURCE_BAD))

    def test_init_and_logout_do_not_depend_on_the_source(self):
        self.fixture()
        removed = lambda cache: ()   # noqa: E731
        with mock.patch.object(ms, "logout", removed):
            self.assertEqual(self.go(["planner", "logout"], "zqx-other-source-zqx")[0], 0)
        self.assertEqual(self.go(["planner", "init", spc.PLAN, spc.BUCKET], "zqx-other-source-zqx")[0], 0)


class ModuleUnavailable(Base):
    """Si sl_msauth no se puede cargar, `planner` sin argumento FALLA CERRADO (exit 1, mensaje fijo de carga, sin vista previa): sin el
    modulo no se sabe que fuente rige y mostrar un estado de lo que quiza no esta permitido seria afirmar sin comprobar (decision de c38;
    antes mostraba `no disponibles`)."""

    def test_status_exits_1_with_the_fixed_load_message_and_no_preview(self):
        self.ready()
        with mock.patch.dict(sys.modules, {"sl_msauth": None}):
            code, out, err = self.run_inprocess(["planner"], service={"config": object(), "cache": object()})
        self.assertEqual(code, 1)
        self.assertEqual(err.strip(), sl_cli.MSG_PLANNER_LOAD)
        self.assertNotIn("Huella de la lectura", out)
        self.assertNotIn("Credenciales de Planner", out)

    def test_login_read_and_write_also_fail_closed(self):
        self.ready()
        for argv in (["planner", "login"], ["planner", "read", "--confirm", "0" * 12], ["planner", "write", "c01", "--confirm", "0" * 12]):
            with self.subTest(argv=argv), mock.patch.dict(sys.modules, {"sl_msauth": None}):
                code, out, err = self.run_inprocess(argv, service={"config": object(), "cache": object()})
                self.assertEqual((code, err.strip()), (1, sl_cli.MSG_PLANNER_LOAD))


class Mutants(Base):
    """Cada comprobacion es una funcion que devuelve la lista de problemas: sobre el codigo real da [] y sobre el mutante EJECUTADO
    (un parche que rompe justo lo que vigila) da una lista no vacia."""

    def notice_problems(self):
        out = self.go(["planner"], "azcli")[1]
        return [] if sl_cli.MSG_PLANNER_SOURCE_AZCLI_WARNING in out.splitlines() else ["con azcli falta el aviso de alcance"]

    def unknown_login_problems(self):
        calls = []
        with mock.patch.dict(os.environ, {VAR: "zqx"}), mock.patch.object(
                ms, "start_login", lambda config, cache, **extra: calls.append(1) or fake_started()):
            code, out, err = self.run_inprocess(["planner", "login"], service={"config": object(), "cache": object()})
        problems = []
        if calls:
            problems.append("un valor no reconocido inicio el codigo de dispositivo")
        if (code, err.strip()) != (1, sl_cli.MSG_PLANNER_SOURCE_BAD):
            problems.append("no salio con el mensaje fijo y exit 1")
        return problems

    def read_gate_problems(self):
        reached = []
        with mock.patch.object(sl_cli, "_planner_do_read", lambda root, confirm, source: reached.append(1) or 0):
            self.go(["planner", "read", "--confirm", "0" * 12], "azcli")
        return ["con azcli `read` llego al motor"] if reached else []

    def engine_problems(self):
        """Defensa en profundidad: el motor recibe la fuente y con una distinta de la de dispositivo no canjea ninguna sesion."""
        calls = []

        def refresh(*args, **kwargs):
            calls.append(1)
            raise ms.MsAuthError("login_required")
        problems = []
        for source in ("azcli", "bad", "unavailable", "other", None):
            del calls[:]
            with mock.patch.object(ms, "refresh", refresh), mock.patch.object(sl_cli, "_PLANNER_SERVICE", {"config": object(), "cache": object()}), \
                    mock.patch.object(sys, "stdout", io.StringIO()), mock.patch.object(sys, "stderr", io.StringIO()):
                try:
                    code = sl_cli._planner_engine(self.proj, {}, None, None, source)
                except Exception as exc:   # noqa: BLE001
                    code = type(exc).__name__
            if calls or code != 1:
                problems.append("fuente %r: canjeo la sesion o no salio con 1 (%r)" % (source, code))
        return problems

    def test_the_real_code_has_no_problems(self):
        self.ready()
        self.assertEqual(self.notice_problems(), [])
        self.assertEqual(self.unknown_login_problems(), [])
        self.assertEqual(self.read_gate_problems(), [])
        self.assertEqual(self.engine_problems(), [])

    def test_a_reader_that_always_says_device_hides_the_notice(self):
        self.ready()
        with mock.patch.object(ms, "read_token_source", lambda source=None: ms.SOURCE_DEVICE):
            self.assertNotEqual(self.notice_problems(), [])

    def test_a_reader_that_falls_back_to_device_starts_the_flow_for_an_unknown_value(self):
        self.ready()
        with mock.patch.object(ms, "read_token_source", lambda source=None: ms.SOURCE_DEVICE):
            self.assertNotEqual(self.unknown_login_problems(), [])

    def test_a_cli_that_ignores_the_source_for_read_would_reach_the_engine(self):
        self.ready()
        with mock.patch.object(sl_cli, "_planner_source", lambda: "device"):
            self.assertNotEqual(self.read_gate_problems(), [])

    def test_an_engine_that_does_not_check_the_source_would_exchange_a_session(self):
        with mock.patch.object(sl_cli, "_planner_source_stop", lambda source: None):
            self.assertNotEqual(self.engine_problems(), [])


class LauncherEmptyValue(tl.Base):
    """Semantica decidida: un valor VACIO de la variable falla cerrado (no cae a dispositivo). De punta a punta por el lanzador real."""

    FORMS = (["planner"], ["planner", "login"], ["planner", "read", "--confirm", "0" * 12],
             ["planner", "write", "c01", "--confirm", "0" * 12])

    def setUp(self):
        super().setUp()
        if tl.L.source_text_problem(ROOT) or tl.L._walk_problem(ROOT):
            self.skipTest("el clon esta bajo un punto de reanalisis")
        self.point_to(ROOT)
        self.proj = os.path.join(self.tmp, "proj")
        os.makedirs(os.path.join(self.proj, ".git"))

    def clean_env(self, **extra):
        env = self.env()
        for name in [n for n in env if n.startswith("SYNCLAYER_PLANNER_")]:
            del env[name]
        env.update(extra)
        return env

    def empty_problems(self, launcher=None):
        problems = []
        for argv in self.FORMS:
            code, out, err = self.launch(argv, cwd=self.proj, env=self.clean_env(**{VAR: ""}), launcher=launcher)
            if code == 0 or sl_cli.MSG_PLANNER_SOURCE_BAD not in err or "Codigo de usuario" in out:
                problems.append("valor vacio no fallo cerrado: %r (codigo %r)" % (argv, code))
        return problems

    def test_an_empty_value_fails_closed_through_the_real_launcher(self):
        self.assertEqual(self.empty_problems(), [])

    def test_the_same_environment_opens_no_network_and_no_process_in_the_child(self):
        env = launcher.child_env(self.clean_env(**{VAR: ""}), os.name, "planner")
        self.assertEqual(env[VAR], "")
        project = self.proj
        wrapper = os.path.join(self.tmp, "wrapper.py")
        tc.write(wrapper, spc.NoNetwork.WRAPPER % tc.SCRIPT)
        for argv in self.FORMS:
            with self.subTest(argv=argv):
                done = subprocess.run([sys.executable, "-I", "-B", wrapper, "--target", self.claude, "--cwd", project] + argv,
                                      cwd=self.work, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                      stderr=subprocess.PIPE, timeout=120)
                err = done.stderr.decode("utf-8")
                self.assertIn("EXIT=1", err)
                self.assertIn("EVENTS=[]", err)
                self.assertIn("PLANNER=False", err)
                self.assertIn(sl_cli.MSG_PLANNER_SOURCE_BAD, err)

    def test_a_launcher_that_drops_the_empty_value_is_detected(self):
        with open(self.launcher, "rb") as f:
            text = f.read().decode("ascii").replace("\r\n", "\n")
        old = "        if name == PLANNER_SOURCE_NAME:\n"
        self.assertEqual(text.count(old), 1)
        write_mutant = text.replace(old, "        if False:\n")
        tl.write(self.launcher, write_mutant)
        self.assertNotEqual(self.empty_problems(), [])


class Contract(unittest.TestCase):
    def test_only_the_reader_in_sl_msauth_names_the_variable_constant(self):
        tree = ast.parse(read_tool("sl_msauth.py"))
        users = []
        for fn in [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
            if any(isinstance(n, ast.Name) and n.id == "ENV_TOKEN_SOURCE" for n in ast.walk(fn)):
                users.append(fn.name)
        self.assertEqual(users, ["read_token_source"])

    def test_sl_cli_does_not_read_the_environment_for_the_source(self):
        tree = ast.parse(read_tool("sl_cli.py"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Attribute):
                self.assertNotEqual(node.attr, "ENV_TOKEN_SOURCE")
            if isinstance(node, ast.Constant):
                self.assertNotEqual(node.value, VAR)   # el nombre de la variable no es un literal suelto de sl_cli

    def test_the_launcher_names_match_the_module_constant(self):
        self.assertEqual(launcher.PLANNER_ENV_NAMES[-1], ms.ENV_TOKEN_SOURCE)
        self.assertEqual(ms.ENV_TOKEN_SOURCE, VAR)
        self.assertEqual(len(launcher.PLANNER_ENV_NAMES), 3)

    def leak_problems(self, module):
        """El valor solo puede viajar con `planner`; vacio viaja vacio y con NUL viaja el marcador invalido."""
        problems = []
        for sub in module.SUBCOMMANDS:
            if (VAR in module.child_env({VAR: "azcli"}, "nt", sub)) != (sub == "planner"):
                problems.append("viaja con %s" % sub)
        if VAR in module.child_env({VAR: "azcli"}, "nt"):
            problems.append("viaja sin subcomando")
        if module.child_env({VAR: ""}, "nt", "planner").get(VAR) != "":
            problems.append("el valor vacio no viaja vacio")
        if module.child_env({VAR: "azcli" + chr(0)}, "nt", "planner").get(VAR) != module.INVALID_SOURCE_MARK:
            problems.append("el valor con NUL no viaja como marcador")
        if VAR in module.child_env({VAR: ""}, "nt", "status"):
            problems.append("el valor vacio viaja con status")
        return problems

    def test_the_value_travels_only_with_planner_and_fails_closed(self):
        self.assertEqual(self.leak_problems(launcher), [])
        self.assertIsNone(ms.read_token_source({VAR: launcher.INVALID_SOURCE_MARK}))
        self.assertIsNone(ms.read_token_source({VAR: ""}))

    def test_a_launcher_that_passes_it_to_every_child_is_detected(self):
        with mock.patch.object(launcher, "ENV_NAMES", launcher.ENV_NAMES + (VAR,)):
            self.assertNotEqual(self.leak_problems(launcher), [])

    def test_a_launcher_that_drops_the_empty_value_is_detected_in_process(self):
        real = launcher.child_env

        def dropping(environ=None, os_name=None, subcommand=None):
            env = real(environ, os_name, subcommand)
            if env.get(VAR) == "":
                del env[VAR]
            return env
        mutant = types.SimpleNamespace(SUBCOMMANDS=launcher.SUBCOMMANDS, child_env=dropping, INVALID_SOURCE_MARK=launcher.INVALID_SOURCE_MARK)
        self.assertNotEqual(self.leak_problems(mutant), [])


if __name__ == "__main__":
    unittest.main()
