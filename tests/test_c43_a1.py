"""Pruebas de la parte previa (A1) de la tarjeta c43: canal del PATH del usuario, entorno del hijo de az, guarda de la configuracion del proyecto
y mapa de motivos en llano. Sin red, sin Azure CLI real, sin credenciales reales (los GUID y tokens se generan en cada corrida)."""
import ast
import importlib.util
import os
import shutil
import sys
import tempfile
import unittest
import uuid
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
for _p in (TOOLS, HERE):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import sl_azcli  # noqa: E402
import sl_azguard  # noqa: E402
import sl_aztoken as az  # noqa: E402
import sl_msauth as ms  # noqa: E402
import test_sl_aztoken as tt  # noqa: E402

NT = os.name == "nt"
LAUNCHER = os.path.join(ROOT, "synclayer", "launcher.py")
_spec = importlib.util.spec_from_file_location("launcher_c43", LAUNCHER)
L = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(L)


def read_text(path):
    with open(path, "r", encoding="ascii", newline="") as f:
        return f.read().replace("\r\n", "\n")


def load_text(text, tmp, name):
    path = os.path.join(tmp, name + ".py")
    with open(path, "w", encoding="ascii", newline="") as f:
        f.write(text)
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def mutate_text(text, *pairs):
    for old, new in pairs:
        assert text.count(old) == 1, old
        text = text.replace(old, new)
    return text


# ---------------------------------------------------------------------------------------------------------------------
# 1. Canal del PATH del usuario (lanzador y lector)

class UserPathChannel(unittest.TestCase):
    SUBS = sorted(L.SUBCOMMANDS) + [None, "Planner", "planner ", "plans"]

    def env(self, source=None, path="/home/u/bin:/opt/az/bin"):
        env = {"HOME": "/home/u", "SystemRoot": "C:\\Windows"}
        if source is not None:
            env[ms.ENV_TOKEN_SOURCE] = source
        if path is not None:
            env["PATH"] = path
        return env

    def test_the_names_are_tied_between_launcher_and_reader(self):
        self.assertEqual(L.PLANNER_USER_PATH_NAME, ms.ENV_USER_PATH)
        self.assertEqual(L.USER_PATH_MAX, ms.USER_PATH_MAX)
        self.assertEqual(L.SOURCE_AZCLI_VALUE, ms.SOURCE_AZCLI)
        self.assertNotIn(L.PLANNER_USER_PATH_NAME, L.PLANNER_ENV_NAMES)   # no se reenvia desde el entorno
        self.assertNotIn(L.PLANNER_USER_PATH_NAME, L.ENV_NAMES + L.ENV_EXTRA_NAMES + L.BOARD_ENV_NAMES)
        self.assertEqual(len(L.PLANNER_ENV_NAMES), 3)

    def test_it_travels_only_with_planner_and_the_azcli_source(self):
        for sub in self.SUBS:
            for source in (None, "azcli", "device", "AZCLI", "azcli ", "", "Azcli", "x" * 10):
                with self.subTest(sub=sub, source=source):
                    got = L.child_env(self.env(source), "posix", sub)
                    expected = sub == "planner" and source == "azcli"
                    self.assertEqual(L.PLANNER_USER_PATH_NAME in got, expected)
                    if expected:
                        self.assertEqual(got[L.PLANNER_USER_PATH_NAME], "/home/u/bin:/opt/az/bin")

    def test_a_source_with_a_nul_never_enables_it(self):
        got = L.child_env(self.env("azcli" + chr(0)), "posix", "planner")
        self.assertNotIn(L.PLANNER_USER_PATH_NAME, got)
        self.assertEqual(got[ms.ENV_TOKEN_SOURCE], L.INVALID_SOURCE_MARK)

    def test_the_child_path_stays_reduced(self):
        got = L.child_env(self.env("azcli"), "posix", "planner")
        self.assertEqual(got["PATH"], "/usr/bin:/bin")
        got = L.child_env(self.env("azcli", path="C:\\evil"), "nt", "planner")
        self.assertEqual(got["PATH"], "C:\\Windows\\System32;C:\\Windows")
        self.assertEqual(got[L.PLANNER_USER_PATH_NAME], "C:\\evil")

    def test_an_environment_value_of_that_name_is_never_forwarded(self):
        hostile = self.env("azcli")
        hostile[L.PLANNER_USER_PATH_NAME] = "/attacker/bin"
        for sub in self.SUBS:
            got = L.child_env(hostile, "posix", sub)
            with self.subTest(sub=sub):
                if sub == "planner":
                    self.assertEqual(got[L.PLANNER_USER_PATH_NAME], "/home/u/bin:/opt/az/bin")
                else:
                    self.assertNotIn(L.PLANNER_USER_PATH_NAME, got)
        no_path = dict(hostile)
        del no_path["PATH"]
        self.assertNotIn(L.PLANNER_USER_PATH_NAME, L.child_env(no_path, "posix", "planner"))

    def test_invalid_paths_are_not_passed(self):
        for value in (None, "", 5, ["x"], "a" + chr(0) + "b", "x" * (L.USER_PATH_MAX + 1)):
            with self.subTest(value=repr(value)[:20]):
                got = L.child_env(self.env("azcli", path=value), "posix", "planner")
                self.assertNotIn(L.PLANNER_USER_PATH_NAME, got)
        edge = "x" * L.USER_PATH_MAX
        self.assertEqual(L.child_env(self.env("azcli", path=edge), "posix", "planner")[L.PLANNER_USER_PATH_NAME], edge)

    def test_the_planner_variables_of_c38_keep_their_rules(self):
        got = L.child_env({"HOME": "/h", ms.ENV_TOKEN_SOURCE: ""}, "posix", "planner")
        self.assertEqual(got[ms.ENV_TOKEN_SOURCE], "")
        self.assertNotIn(L.PLANNER_USER_PATH_NAME, got)

    def test_the_reader_only_accepts_valid_text(self):
        good = "C:\\a;C:\\b"
        self.assertEqual(ms.read_user_path({ms.ENV_USER_PATH: good}), good)
        for value in (None, "", 5, b"x", "a" + chr(0), "x" * (ms.USER_PATH_MAX + 1)):
            self.assertIsNone(ms.read_user_path({ms.ENV_USER_PATH: value}), repr(value)[:20])
        self.assertIsNone(ms.read_user_path({}))
        self.assertIsNone(ms.read_user_path(object()))
        self.assertEqual(ms.read_user_path({ms.ENV_USER_PATH: "x" * ms.USER_PATH_MAX}), "x" * ms.USER_PATH_MAX)

    def test_the_reader_reads_only_its_variable_from_the_process_environment(self):
        with mock.patch.dict(os.environ, {ms.ENV_USER_PATH: "/q/bin", "PATH": "/other"}, clear=False):
            self.assertEqual(ms.read_user_path(), "/q/bin")
        with mock.patch.dict(os.environ, {"PATH": "/other"}, clear=False):
            os.environ.pop(ms.ENV_USER_PATH, None)
            self.assertIsNone(ms.read_user_path())   # no cae al PATH del proceso

    def test_only_the_reader_names_the_variable_constant(self):
        tree = ast.parse(read_text(os.path.join(TOOLS, "sl_msauth.py")))
        users = []
        for fn in [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
            if any(isinstance(n, ast.Name) and n.id == "ENV_USER_PATH" for n in ast.walk(fn)):
                users.append(fn.name)
        self.assertEqual(users, ["read_user_path"])
        for rel in ("sl_cli.py",):
            self.assertNotIn(ms.ENV_USER_PATH, read_text(os.path.join(TOOLS, rel)))   # sl_cli no lo nombra en A1

    def test_launcher_mutants_are_detected(self):
        tmp = tempfile.mkdtemp(prefix="sl-c43-")
        self.addCleanup(shutil.rmtree, tmp, True)
        src = read_text(LAUNCHER)
        cond = '    if subcommand == "planner" and environ.get(PLANNER_SOURCE_NAME) == SOURCE_AZCLI_VALUE:\n'
        mutants = {
            "any subcommand": mutate_text(src, (cond, '    if environ.get(PLANNER_SOURCE_NAME) == SOURCE_AZCLI_VALUE:\n')),
            "any source": mutate_text(src, (cond, '    if subcommand == "planner":\n')),
            "nul allowed": mutate_text(src, (' and chr(0) not in user_path', '')),
            "no length cap": mutate_text(src, (' and len(user_path) <= USER_PATH_MAX', '')),
            "empty allowed": mutate_text(src, ('type(user_path) is str and user_path != ""', 'type(user_path) is str')),
            "reduced path leaks": mutate_text(src, ('        env["PATH"] = "/usr/bin:/bin"\n', '        env["PATH"] = environ.get("PATH") or "/usr/bin:/bin"\n')),
        }
        for n, (name, text) in enumerate(sorted(mutants.items())):
            mod = load_text(text, tmp, "launcher_c43_mut_%d" % n)
            with self.subTest(name):
                self.assertNotEqual(self.problems(mod), [])
        self.assertEqual(self.problems(L), [])

    @staticmethod
    def problems(mod):
        out = []
        env = {"HOME": "/h", "PATH": "/u/bin", mod.PLANNER_SOURCE_NAME: "azcli"}
        if mod.PLANNER_USER_PATH_NAME in mod.child_env(env, "posix", "status"):
            out.append("subcommand")
        if mod.PLANNER_USER_PATH_NAME in mod.child_env(dict(env, **{mod.PLANNER_SOURCE_NAME: "device"}), "posix", "planner"):
            out.append("source")
        if mod.PLANNER_USER_PATH_NAME in mod.child_env(dict(env, PATH="a" + chr(0)), "posix", "planner"):
            out.append("nul")
        if mod.PLANNER_USER_PATH_NAME in mod.child_env(dict(env, PATH="x" * (mod.USER_PATH_MAX + 1)), "posix", "planner"):
            out.append("length")
        if mod.PLANNER_USER_PATH_NAME in mod.child_env(dict(env, PATH=""), "posix", "planner"):
            out.append("empty")
        if mod.child_env(env, "posix", "planner")["PATH"] != "/usr/bin:/bin":
            out.append("reduced")
        if mod.child_env(env, "posix", "planner").get(mod.PLANNER_USER_PATH_NAME) != "/u/bin":
            out.append("missing")
        return out


# ---------------------------------------------------------------------------------------------------------------------
# 2. Carpeta del sistema (GetSystemDirectoryW) y entorno del hijo

@unittest.skipUnless(NT, "GetSystemDirectoryW es de Windows")
class SystemRoot(unittest.TestCase):
    def test_the_real_value_has_the_expected_form(self):
        raw = az._system_dir()
        self.assertTrue(raw.lower().endswith("\\system32"))
        root = az._system_root()
        self.assertEqual(root.lower() + "\\system32", raw.lower())

    def test_the_form_is_checked(self):
        good = {"C:\\Windows\\System32": "C:\\Windows", "d:\\WINNT\\system32\\": "d:\\WINNT"}
        for raw, root in good.items():
            with mock.patch.object(az, "_system_dir", lambda raw=raw: raw):
                self.assertEqual(az._system_root(), root)
        for raw in (None, "", 5, "System32", "C:\\System32", "C:\\Windows\\Other", "C:\\Windows", "\\\\h\\s\\System32",
                    "C:\\a%b\\System32", "C:\\a\\..\\System32", "C:\\a:b\\System32", "relative\\System32", "C:\\Win\x01\\System32"):
            with mock.patch.object(az, "_system_dir", lambda raw=raw: raw):
                self.assertIsNone(az._system_root(), repr(raw))

    def test_a_failing_api_gives_none(self):
        class Kernel:
            def __init__(self, value):
                self.value = value

            def GetSystemDirectoryW(self, buf, size):  # noqa: N802
                if self.value == "raise":
                    raise OSError("fallo")
                return self.value

        class Win:
            def __init__(self, value):
                self.kernel32 = Kernel(value)
        for value in (0, 260, 300, -1, "raise"):
            with mock.patch.object(az.ctypes, "windll", Win(value), create=True):
                self.assertIsNone(az._system_dir(), value)

    def test_the_variable_systemroot_is_ignored(self):
        env = dict(az._read_env(), SystemRoot="C:\\evil")
        runner = tt.FakeRunner(tt.ok_result(tt.az_json(tt.fresh_token())))
        az.get_checked_token(tt.AZ_PATH, tt.TENANT, environ=env, runner=runner)
        launch = runner.calls[0][0]
        root = az._system_root()
        self.assertEqual(launch.cwd, root)
        self.assertEqual(launch.env["SystemRoot"], root)
        self.assertEqual(launch.env["ComSpec"], root + "\\System32\\cmd.exe")
        self.assertNotIn("evil", repr(launch))

    def test_a_failure_to_resolve_it_fails_closed_without_launching(self):
        runner = tt.FakeRunner(tt.ok_result(tt.az_json(tt.fresh_token())))
        with mock.patch.object(az, "_system_root", lambda: None):
            self.assertEqual(tt.reason_of(lambda: az.get_checked_token(tt.AZ_PATH, tt.TENANT, environ=az._read_env(),
                                                                       runner=runner)), "bad_env")
        self.assertEqual(runner.calls, [])

    def test_a_mutant_that_trusts_the_variable_is_detected(self):
        tmp = tempfile.mkdtemp(prefix="sl-c43-")
        self.addCleanup(shutil.rmtree, tmp, True)
        mod = tt.load(tt.mutate(("    if root is None:\n        root = _system_root()\n", "    if root is None:\n        root = environ.get('SystemRoot')\n")), tmp)
        env = dict(mod._read_env(), SystemRoot="C:\\evil")
        runner = tt.FakeRunner(mod.Result(0, tt.az_json(tt.fresh_token()), b"", False, False))
        try:
            mod.get_checked_token(tt.AZ_PATH, tt.TENANT, environ=env, runner=runner)
        except mod.AzTokenError:
            pass
        self.assertNotEqual(runner.calls and runner.calls[0][0].cwd, az._system_root())   # el mutante usa el valor hostil o no lanza

    def test_azure_variables_are_not_passed_to_the_child(self):
        env = dict(az._read_env(), AZURE_CONFIG_DIR="C:\\elsewhere", AZURE_FOO="x")
        runner = tt.FakeRunner(tt.ok_result(tt.az_json(tt.fresh_token())))
        az.get_checked_token(tt.AZ_PATH, tt.TENANT, environ=env, runner=runner)
        child = runner.calls[0][0].env
        self.assertNotIn("AZURE_CONFIG_DIR", child)
        self.assertNotIn("AZURE_FOO", child)
        self.assertIn("AZURE_CONFIG_DIR", az._read_env())   # solo se LEE, para la comprobacion del perfil


# ---------------------------------------------------------------------------------------------------------------------
# 3. in_zone y perfil

class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="sl-c43-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.cwd = self.mk("project", "work")   # el cwd real siempre esta dentro de la raiz del proyecto
        self.project = self.mk("project")
        self.clone = self.mk("clone")
        self.home = self.mk("home")

    def mk(self, *parts):
        path = os.path.join(self.tmp, *parts)
        os.makedirs(path, exist_ok=True)
        return path

    def zones(self):
        return (self.cwd, self.project, self.clone)


class InZone(Base):
    def test_inside_each_zone(self):
        for zone in self.zones():
            for sub in ("", "x", os.path.join("x", "y")):
                path = os.path.join(zone, sub) if sub else zone
                with self.subTest(zone=os.path.basename(zone), sub=sub):
                    self.assertTrue(sl_azcli.in_zone(path, *self.zones()))

    def test_outside_and_parent(self):
        self.assertFalse(sl_azcli.in_zone(self.home, *self.zones()))
        self.assertFalse(sl_azcli.in_zone(os.path.join(self.home, "nope", "deeper"), *self.zones()))
        self.assertFalse(sl_azcli.in_zone(self.tmp, *self.zones()))   # el padre de las zonas no esta DENTRO de ellas

    def test_fail_closed_forms(self):
        for value in ("", None, 5, "relative", "x\\y" if NT else "x/y", "\\\\?\\" + self.project if NT else "rel"):
            with self.subTest(value=repr(value)):
                self.assertTrue(sl_azcli.in_zone(value, *self.zones()))

    def test_bad_zone_parameters(self):
        for bad in ("", None, "relative", 5):
            with self.assertRaises(sl_azcli.AzError) as cm:
                sl_azcli.in_zone(self.home, bad, self.project, self.clone)
            self.assertEqual(cm.exception.reason, "bad_input")
        with self.assertRaises(sl_azcli.AzError) as cm:
            sl_azcli.in_zone(self.home, os.path.join(self.tmp, "missing"), self.project, self.clone)
        self.assertEqual(cm.exception.reason, "zone")

    @unittest.skipUnless(NT, "junction de Windows")
    def test_a_junction_into_a_zone_is_inside(self):
        import _winapi
        link = os.path.join(self.home, "link")
        _winapi.CreateJunction(self.project, link)
        self.assertTrue(sl_azcli.in_zone(link, *self.zones()))
        self.assertTrue(sl_azcli.in_zone(os.path.join(link, "sub", "deeper"), *self.zones()))

    @unittest.skipUnless(NT, "mayusculas de Windows")
    def test_case_does_not_matter_on_windows(self):
        self.assertTrue(sl_azcli.in_zone(self.project.upper() + "\\X", *self.zones()))

    def test_it_does_not_launch_or_write(self):
        _, exc, st = tt.observe(lambda: sl_azcli.in_zone(os.path.join(self.project, "x"), *self.zones()))
        self.assertIsNone(exc)
        self.assertEqual((st["procs"], st["writes"], st["net"]), ([], [], []))


class Profile(Base):
    def env(self, **over):
        drive, tail = os.path.splitdrive(self.home)
        env = {"USERPROFILE": self.home, "HOME": self.home, "HOMEDRIVE": drive, "HOMEPATH": tail, "AZURE_CONFIG_DIR": None}
        env.update(over)
        return env

    def call(self, env, zones=True, runner=None):
        runner = runner or tt.FakeRunner(tt.ok_result(tt.az_json(tt.fresh_token())))
        base = dict(az._read_env())
        base.update(env)
        kw = {"zones": self.zones()} if zones is True else ({} if zones is None else {"zones": zones})
        reason = tt.reason_of(lambda: az.get_checked_token(tt.AZ_PATH, tt.TENANT, environ=base, runner=runner, **kw))
        return reason, runner

    def test_a_clean_profile_passes(self):
        reason, runner = self.call(self.env())
        self.assertIsNone(reason)
        self.assertEqual(len(runner.calls), 1)

    def test_each_profile_variable_inside_a_zone_is_rejected_before_launching(self):
        for zone in self.zones():
            inside = os.path.join(zone, "p")
            drive, tail = os.path.splitdrive(inside)
            for name, over in (("USERPROFILE", {"USERPROFILE": inside}), ("HOME", {"HOME": inside}),
                               ("HOMEDRIVE+HOMEPATH", {"HOMEDRIVE": drive, "HOMEPATH": tail}),
                               ("AZURE_CONFIG_DIR", {"AZURE_CONFIG_DIR": inside})):
                with self.subTest(zone=os.path.basename(zone), name=name):
                    reason, runner = self.call(self.env(**over))
                    self.assertEqual(reason, "profile")
                    self.assertEqual(runner.calls, [])

    def test_a_zone_itself_and_relative_values_are_rejected(self):
        for value in (self.project, "relative", "\\\\?\\" + self.project if NT else "rel"):
            reason, runner = self.call(self.env(USERPROFILE=value))
            self.assertEqual(reason, "profile", value)
            self.assertEqual(runner.calls, [])

    def test_absent_or_non_text_values_are_ignored(self):
        reason, _ = self.call(self.env(USERPROFILE=None, HOME=5, HOMEDRIVE=None, HOMEPATH=None))
        self.assertIsNone(reason)

    def test_zones_that_cannot_be_determined_fail_closed(self):
        reason, runner = self.call(self.env(), zones=(self.cwd, os.path.join(self.tmp, "missing"), self.clone))
        self.assertEqual(reason, "profile")
        self.assertEqual(runner.calls, [])

    def test_bad_zones_parameter(self):
        for zones in ((self.cwd, self.project), "abc", (1, 2, 3), (self.cwd, self.project, ""), [self.cwd, self.project, "a\x00b"]):
            reason, runner = self.call(self.env(), zones=zones)
            self.assertEqual(reason, "bad_input", repr(zones))
            self.assertEqual(runner.calls, [])

    def test_without_zones_nothing_is_checked(self):
        reason, runner = self.call(self.env(USERPROFILE=os.path.join(self.project, "p")), zones=None)
        self.assertIsNone(reason)
        self.assertEqual(len(runner.calls), 1)

    def test_the_message_never_echoes_the_path(self):
        runner = tt.FakeRunner(tt.ok_result(tt.az_json(tt.fresh_token())))
        base = dict(az._read_env(), **self.env(USERPROFILE=os.path.join(self.project, "secretdir")))
        with self.assertRaises(az.AzTokenError) as cm:
            az.get_checked_token(tt.AZ_PATH, tt.TENANT, environ=base, runner=runner, zones=self.zones())
        self.assertNotIn("secretdir", str(cm.exception))
        self.assertNotIn(self.tmp, str(cm.exception))

    def test_a_mutant_without_the_profile_check_is_detected(self):
        mod = tt.load(tt.mutate(("if type(value) is str and value != \"\" and sl_azcli.in_zone(value, zones[0], zones[1], zones[2]):",
                                 "if False:")), self.tmp)
        base = dict(mod._read_env(), **self.env(USERPROFILE=os.path.join(self.project, "p")))
        runner = tt.FakeRunner(mod.Result(0, tt.az_json(tt.fresh_token()), b"", False, False))
        mod.get_checked_token(tt.AZ_PATH, tt.TENANT, environ=base, runner=runner, zones=self.zones())
        self.assertEqual(len(runner.calls), 1)   # el real da `profile` y no lanza (ver arriba)


# ---------------------------------------------------------------------------------------------------------------------
# 4. Guarda de la configuracion del proyecto

NAMES = ("PATH", "Path", "path", "SYNCLAYER_PLANNER_TOKEN_SOURCE", "synclayer_planner_tenant", "SYNCLAYER_PLANNER_X", "AZURE_CONFIG_DIR",
         "azure_config_dir", "USERPROFILE", "HOME", "home", "HOMEDRIVE", "HOMEPATH", "APPDATA", "LocalAppData", "TEMP", "tmp", "ProgramData",
         "windir", "SystemRoot", "ComSpec", "PATHEXT", "pathext")


def settings(env_names=(), extra=None):
    import json
    data = {"permissions": {"allow": []}}
    if env_names:
        data["env"] = dict((n, "v") for n in env_names)
    if extra:
        data.update(extra)
    return json.dumps(data)


class EnvProblem(unittest.TestCase):
    def test_clean_texts(self):
        for text in ("{}", '{"env": {}}', settings(), settings(("FOO", "SYNCLAYER_OTHER", "MYHOME", "AZURE_X", "TEMPDIR", "MYTMP"))):
            self.assertIsNone(sl_azguard.env_problem(text), text)
        self.assertIsNone(sl_azguard.env_problem('{"hooks": {"env": {"PATH": "x"}}}'))   # solo el bloque `env` de la raiz

    def test_each_watched_name_is_a_problem(self):
        for name in NAMES:
            with self.subTest(name):
                self.assertEqual(sl_azguard.env_problem(settings((name,))), "project_env")

    def test_unusable_texts_fail_closed(self):
        deep = "[" * 200 + "]" * 200
        for text in ("", "not json", "[]", "null", '{"env": []}', '{"env": null}', '{"env": "x"}', '{"env": {}, "env": {}}',
                     '{"a": NaN}', '{"a": Infinity}', '{"env": {"A": 1, "A": 2}}', '{"a": ' + deep + "}", 5, None, b"{}"):
            with self.subTest(text=repr(text)[:30]):
                self.assertEqual(sl_azguard.env_problem(text), "project_env")

    def test_odd_variable_names_are_a_problem(self):
        import json
        for name in ("A=B", "=", "PATH ", " PATH", "A\tB", "A\nB", "A\x00B", "A\x7fB", "\u00e9", 5):
            data = {"env": {name: "v"}} if type(name) is str else {"env": {"A": "v"}}
            text = json.dumps(data)
            with self.subTest(name=repr(name)):
                if type(name) is str:
                    self.assertEqual(sl_azguard.env_problem(text), "project_env" if (name != name.strip() or "=" in name or any(ord(c) < 32 or ord(c) == 127 for c in name)) else None)
        self.assertTrue(sl_azguard._forbidden(5))
        for name in ("A=B", "A B ", " A", "A\x01"):
            self.assertTrue(sl_azguard._forbidden(name), repr(name))
        self.assertFalse(sl_azguard._forbidden("FOO"))

    def test_it_never_returns_a_name_or_value(self):
        out = sl_azguard.env_problem(settings(("SYNCLAYER_PLANNER_TOKEN_SOURCE",)))
        self.assertEqual(out, "project_env")
        self.assertEqual(sl_azguard.REASONS, ("project_env",))


class CheckProjectChain(Base):
    """S-M1: `check_project(raiz, cwd)` mira cada carpeta desde el cwd hasta la raiz, ambas incluidas."""

    def hostile(self, *parts):
        folder = self.mk(*(parts + (".claude",)))
        with open(os.path.join(folder, "settings.json"), "w", encoding="utf-8") as f:
            f.write(settings(("PATH",)))

    def test_clean_chain_passes_and_cwd_may_be_the_root(self):
        sub = self.mk("project", "a", "b")
        self.assertIsNone(sl_azguard.check_project(self.project, sub))
        self.assertIsNone(sl_azguard.check_project(self.project, self.project))
        self.assertIsNone(sl_azguard.check_project(self.project, self.project + os.sep))

    def test_hostile_settings_at_the_cwd_an_intermediate_folder_or_the_root(self):
        for where in (("project", "a", "b"), ("project", "a"), ("project",)):
            with self.subTest(where=where):
                shutil.rmtree(self.project, ignore_errors=True)
                sub = self.mk("project", "a", "b")
                self.hostile(*where)
                self.assertEqual(sl_azguard.check_project(self.project, sub), "project_env")

    def test_a_cwd_outside_the_root_or_invalid_fails_closed(self):
        outside = self.mk("elsewhere", "x")
        self.hostile("elsewhere")
        for cwd in (outside, self.tmp, os.path.dirname(self.project), "", "rel", None.__class__, "a\x00b"):
            with self.subTest(cwd=repr(cwd)):
                self.assertEqual(sl_azguard.check_project(self.project, cwd), "project_env")
        # un hermano cuyo nombre empieza igual no es la raiz
        sibling = self.mk("project-sibling", "x")
        self.assertEqual(sl_azguard.check_project(self.project, sibling), "project_env")

    def test_without_cwd_only_the_root_is_looked_at(self):
        self.mk("project", "a", "b")
        self.hostile("project", "a")
        self.assertIsNone(sl_azguard.check_project(self.project))

    def test_a_chain_mutant_that_looks_only_at_the_root_is_caught(self):
        src = read_text(os.path.join(TOOLS, "sl_azguard.py"))
        mod = load_text(mutate_text(src, ("        folders = chain + [project_root]\n", "        folders = [project_root]\n")), self.tmp, "sl_azguard_chain_mut")
        sub = self.mk("project", "a", "b")
        self.hostile("project", "a")
        self.assertEqual(sl_azguard.check_project(self.project, sub), "project_env")
        self.assertIsNone(mod.check_project(self.project, sub))
        mod2 = load_text(mutate_text(src, ("        if chain is None:\n            return PROBLEM\n", "")), self.tmp, "sl_azguard_chain_mut2")
        self.assertRaises(TypeError, mod2.check_project, self.project, self.mk("elsewhere2"))

    def test_the_new_watched_names_have_a_mutant(self):
        src = read_text(os.path.join(TOOLS, "sl_azguard.py"))
        for old, new, name in (('"APPDATA", ', "", "APPDATA"), ('"COMSPEC", ', "", "ComSpec"), ('"PATHEXT")', '"HOME")', "PATHEXT"),
                               ('"TEMP", "TMP",', '"TMP",', "TEMP"),
                               (' or "=" in name', "", "A=B"), ("name != name.strip() or ", "", " PATH")):
            mod = load_text(mutate_text(src, (old, new)), self.tmp, "sl_azguard_n_mut")
            with self.subTest(name=name):
                self.assertNotEqual(mod.env_problem(settings((name,))), "project_env")
                self.assertEqual(sl_azguard.env_problem(settings((name,))), "project_env")


class CheckProjectAncestors(Base):
    """H-N2: `check_project` mira tambien TODAS las carpetas por encima de la raiz (proyecto sin .git, submodulos, sesion abierta en un
    ancestro) hasta la raiz de la unidad, salvo la carpeta personal del usuario (comparada por identidad)."""

    def home_env(self, folder):
        return mock.patch.dict(os.environ, {"USERPROFILE": folder, "HOME": folder})

    def hostile(self, *parts):
        folder = self.mk(*(parts + (".claude",)))
        with open(os.path.join(folder, "settings.json"), "w", encoding="utf-8") as f:
            f.write(settings(("PATH",)))

    def deep(self):
        return self.mk("a", "b", "root"), self.mk("a", "b", "root", "w")

    def test_hostile_settings_in_an_ancestor_above_the_root_are_rejected(self):
        root, cwd = self.deep()
        with self.home_env(self.home):
            self.assertIsNone(sl_azguard.check_project(root, cwd))
            for where in (("a", "b"), ("a",), ()):
                with self.subTest(where=where):
                    for stale in (("a", "b"), ("a",), ()):
                        shutil.rmtree(os.path.join(self.tmp, *(stale + (".claude",))), ignore_errors=True)
                    self.hostile(*where)
                    self.assertEqual(sl_azguard.check_project(root, cwd), "project_env")
                    self.assertEqual(sl_azguard.check_project(root), "project_env")   # tambien sin cwd

    def test_a_clean_ancestor_chain_passes(self):
        root, cwd = self.deep()
        self.mk("a", ".claude")   # carpeta sin ajustes: ausente vale
        with self.home_env(self.home):
            self.assertIsNone(sl_azguard.check_project(root, cwd))

    def test_an_unreadable_settings_file_in_an_ancestor_fails_closed(self):
        root, cwd = self.deep()
        folder = self.mk("a", ".claude")
        with open(os.path.join(folder, "settings.json"), "w", encoding="utf-8") as f:
            f.write("not json")
        with self.home_env(self.home):
            self.assertEqual(sl_azguard.check_project(root, cwd), "project_env")

    def personal(self, *names, parts=("a",)):
        folder = self.mk(*(parts + (".claude",)))
        with open(os.path.join(folder, "settings.json"), "w", encoding="utf-8") as f:
            f.write(settings(names))

    def test_the_personal_folder_only_watches_the_profile_variables(self):
        root, cwd = self.deep()
        self.hostile("a")   # fija PATH
        with self.home_env(os.path.join(self.tmp, "a")):
            self.assertIsNone(sl_azguard.check_project(root, cwd))   # `~/.claude` es configuracion de usuario: PATH vale ahi
        with self.home_env(self.home):
            self.assertEqual(sl_azguard.check_project(root, cwd), "project_env")   # otra carpeta igual: se mira entera
        with mock.patch.object(sl_azguard, "_home", lambda: None):   # `~` sin expandir: se mira entera
            self.assertEqual(sl_azguard.check_project(root, cwd), "project_env")
        # lo que esta por ENCIMA de la carpeta personal no se omite
        self.hostile()
        with self.home_env(os.path.join(self.tmp, "a")):
            self.assertEqual(sl_azguard.check_project(root, cwd), "project_env")

    def test_the_personal_folder_still_rejects_the_profile_variables(self):
        root, cwd = self.deep()
        home = os.path.join(self.tmp, "a")
        for name in ("USERPROFILE", "HOME", "HOMEDRIVE", "HOMEPATH", "userprofile", "Home"):
            with self.subTest(name=name):
                shutil.rmtree(os.path.join(home, ".claude"), ignore_errors=True)
                self.personal(name)
                with self.home_env(home):
                    self.assertEqual(sl_azguard.check_project(root, cwd), "project_env")
        # otras variables legitimas de usuario siguen permitidas ahi (y el JSON roto sigue siendo un problema)
        shutil.rmtree(os.path.join(home, ".claude"), ignore_errors=True)
        self.personal("PATH", "AZURE_CONFIG_DIR", "SYNCLAYER_PLANNER_TOKEN_SOURCE", "FOO")
        with self.home_env(home):
            self.assertIsNone(sl_azguard.check_project(root, cwd))
        with open(os.path.join(home, ".claude", "settings.local.json"), "w", encoding="utf-8") as f:
            f.write("not json")
        with self.home_env(home):
            self.assertEqual(sl_azguard.check_project(root, cwd), "project_env")

    def test_a_self_referential_profile_settings_file_is_rejected(self):
        """El settings de la carpeta apuntada por USERPROFILE que fija USERPROFILE (para declararse personal) falla cerrado."""
        root, cwd = self.deep()
        home = os.path.join(self.tmp, "a")
        self.personal("USERPROFILE", "PATH")
        with self.home_env(home):
            self.assertEqual(sl_azguard.check_project(root, cwd), "project_env")
            self.assertEqual(sl_azguard.check_project(root), "project_env")
        self.assertEqual(sl_azguard.env_problem(settings(("PATH", "FOO")), True), None)
        self.assertEqual(sl_azguard.env_problem(settings(("HOMEPATH",)), True), "project_env")
        self.assertEqual(sl_azguard.env_problem(settings(("A=B",)), True), "project_env")

    def test_an_exhausted_ancestor_walk_fails_closed(self):
        root, cwd = self.deep()
        with mock.patch.object(sl_azguard.os.path, "dirname", lambda p: p + "x"):
            self.assertIsNone(sl_azguard._ancestors(root))
        with mock.patch.object(sl_azguard, "_ancestors", lambda r: None), self.home_env(self.home):
            self.assertEqual(sl_azguard.check_project(root, cwd), "project_env")
        src = read_text(os.path.join(TOOLS, "sl_azguard.py"))
        mod = load_text(mutate_text(src, ("    return None\n\n\ndef _personal", "    return out\n\n\ndef _personal")), self.tmp, "sl_azguard_exh_mut")
        with mock.patch.object(mod.os.path, "dirname", lambda p: p + "x"):
            self.assertIsNotNone(mod._ancestors(root))
        mod = load_text(mutate_text(src, ("    if ancestors is None:\n        return PROBLEM\n", "    ancestors = ancestors or []\n")), self.tmp, "sl_azguard_exh_mut2")
        with mock.patch.object(mod, "_ancestors", lambda r: None), self.home_env(self.home):
            self.assertIsNone(mod.check_project(root, cwd))

    def test_the_ancestors_reach_the_drive_root(self):
        root, _cwd = self.deep()
        chain = sl_azguard._ancestors(root)
        self.assertIn(os.path.normcase(self.tmp), [os.path.normcase(c) for c in chain])
        self.assertEqual(os.path.normcase(chain[-1]), os.path.normcase(os.path.splitdrive(root)[0] + os.sep))
        self.assertEqual(os.path.normcase(chain[0]), os.path.normcase(os.path.dirname(root)))
        self.assertNotIn(os.path.normcase(root), [os.path.normcase(c) for c in chain])

    def test_an_identity_of_zero_never_matches(self):
        a = self.mk("a")
        fake = mock.Mock(st_ino=0, st_dev=7)
        with mock.patch.object(os, "stat", lambda path: fake):
            self.assertFalse(sl_azguard._same_folder(a, a))
        self.assertTrue(sl_azguard._same_folder(a, a))
        self.assertFalse(sl_azguard._same_folder(a, os.path.join(self.tmp, "missing")))

    def test_mutants_of_the_ancestor_walk_are_caught(self):
        src = read_text(os.path.join(TOOLS, "sl_azguard.py"))
        root, cwd = self.deep()
        self.hostile("a")
        loop = "    for folder in ancestors:\n"
        check = "_folder_problem(folder, _personal(folder, home))"
        with self.home_env(self.home):
            self.assertEqual(sl_azguard.check_project(root, cwd), "project_env")
            for label, old, new in (("no ancestors", loop, "    for folder in ():\n"),
                                    ("everything personal", check, "_folder_problem(folder, True)"),
                                    ("first ancestor only", loop, "    for folder in ancestors[:1]:\n")):
                with self.subTest(mutant=label):
                    mod = load_text(mutate_text(src, (old, new)), self.tmp, "sl_azguard_anc_mut")
                    self.assertIsNone(mod.check_project(root, cwd))
        with self.home_env(os.path.join(self.tmp, "a")):
            self.assertIsNone(sl_azguard.check_project(root, cwd))
            mod = load_text(mutate_text(src, (check, "_folder_problem(folder, False)")), self.tmp, "sl_azguard_anc_mut2")
            self.assertEqual(mod.check_project(root, cwd), "project_env")   # sin el modo de perfil, la carpeta personal se rechaza
            mod = load_text(mutate_text(src, ('PROFILE_NAMES = ("USERPROFILE", "HOME", "HOMEDRIVE", "HOMEPATH")', "PROFILE_NAMES = ()")), self.tmp, "sl_azguard_anc_mut3")
            self.personal("USERPROFILE")
            self.assertEqual(sl_azguard.check_project(root, cwd), "project_env")
            self.assertIsNone(mod.check_project(root, cwd))   # sin vigilar el perfil, el caso autorreferente pasaria
        fake = mock.Mock(st_ino=0, st_dev=7)
        ino_free = load_text(mutate_text(src, ("return bool(sa.st_ino) and sa.st_ino", "return sa.st_ino")), self.tmp, "sl_azguard_ino_mut")
        with mock.patch.object(os, "stat", lambda path: fake):
            self.assertFalse(sl_azguard._same_folder(self.tmp, self.tmp))
            self.assertTrue(ino_free._same_folder(self.tmp, self.tmp))


class CheckProject(Base):
    def write(self, name, text, binary=False):
        folder = self.mk("project", ".claude")
        path = os.path.join(folder, name)
        with open(path, "wb" if binary else "w", **({} if binary else {"encoding": "utf-8", "newline": ""})) as f:
            f.write(text)
        return path

    def test_absent_files_are_fine(self):
        self.assertIsNone(sl_azguard.check_project(self.project))
        self.mk("project", ".claude")
        self.assertIsNone(sl_azguard.check_project(self.project))

    def test_clean_settings_pass(self):
        self.write("settings.json", settings(("FOO",)))
        self.write("settings.local.json", "{}")
        self.assertIsNone(sl_azguard.check_project(self.project))
        self.write("settings.json", b"\xef\xbb\xbf" + settings().encode("utf-8"), binary=True)   # BOM
        self.assertIsNone(sl_azguard.check_project(self.project))

    def test_either_file_with_a_watched_name_is_rejected(self):
        for name in NAMES:
            for fname in sl_azguard.SETTINGS_FILES:
                with self.subTest(name=name, file=fname):
                    for other in sl_azguard.SETTINGS_FILES:
                        p = os.path.join(self.project, ".claude", other)
                        if os.path.exists(p):
                            os.remove(p)
                    self.write(fname, settings((name,)))
                    self.assertEqual(sl_azguard.check_project(self.project), "project_env")

    def test_unreadable_forms_fail_closed(self):
        self.write("settings.json", "x" * (sl_azguard.SETTINGS_MAX + 1))
        self.assertEqual(sl_azguard.check_project(self.project), "project_env")
        self.write("settings.json", b"\xff\xfe{}", binary=True)
        self.assertEqual(sl_azguard.check_project(self.project), "project_env")
        self.write("settings.json", "not json")
        self.assertEqual(sl_azguard.check_project(self.project), "project_env")
        os.remove(os.path.join(self.project, ".claude", "settings.json"))
        os.mkdir(os.path.join(self.project, ".claude", "settings.json"))   # una carpeta con el nombre
        self.assertEqual(sl_azguard.check_project(self.project), "project_env")

    def test_the_exact_limit_is_accepted(self):
        pad = " " * (sl_azguard.SETTINGS_MAX - 2)
        self.write("settings.json", "{}" + pad)
        self.assertIsNone(sl_azguard.check_project(self.project))

    def test_the_claude_folder_as_a_file_fails_closed(self):
        shutil.rmtree(os.path.join(self.project, ".claude"), ignore_errors=True)
        with open(os.path.join(self.project, ".claude"), "w") as f:
            f.write("x")
        self.assertEqual(sl_azguard.check_project(self.project), "project_env")

    def test_a_hard_link_fails_closed(self):
        path = self.write("settings.json", "{}")
        os.link(path, os.path.join(self.home, "other.json"))
        self.assertEqual(sl_azguard.check_project(self.project), "project_env")

    @unittest.skipUnless(NT, "junction de Windows")
    def test_junctions_fail_closed(self):
        import _winapi
        target = self.mk("outside")
        with open(os.path.join(target, "settings.json"), "w") as f:
            f.write("{}")
        _winapi.CreateJunction(target, os.path.join(self.project, ".claude"))
        self.assertEqual(sl_azguard.check_project(self.project), "project_env")

    def test_bad_project_values(self):
        for value in (None, "", 5, "relative", "a\x00b"):
            self.assertEqual(sl_azguard.check_project(value), "project_env", repr(value))

    def test_it_only_reads(self):
        self.write("settings.json", settings())
        _, exc, st = tt.observe(lambda: sl_azguard.check_project(self.project))
        self.assertIsNone(exc)
        self.assertEqual((st["procs"], st["writes"], st["net"]), ([], [], []))

    def test_get_checked_token_stops_before_launching_and_never_echoes(self):
        self.write("settings.local.json", settings(("SYNCLAYER_PLANNER_TOKEN_SOURCE", "SECRETNAMEXYZ")))
        runner = tt.FakeRunner(tt.ok_result(tt.az_json(tt.fresh_token())))
        env = dict(az._read_env(), USERPROFILE=self.home, HOME=self.home, HOMEDRIVE=None, HOMEPATH=None, AZURE_CONFIG_DIR=None)
        with self.assertRaises(az.AzTokenError) as cm:
            az.get_checked_token(tt.AZ_PATH, tt.TENANT, environ=env, runner=runner, zones=self.zones())
        self.assertEqual(cm.exception.reason, "project_env")
        self.assertEqual(runner.calls, [])
        for leak in ("SYNCLAYER_PLANNER", "SECRETNAMEXYZ", self.project):
            self.assertNotIn(leak, str(cm.exception))

    def test_clean_project_gives_the_token_through_get_checked_token(self):
        self.write("settings.json", settings(("FOO",)))
        runner = tt.FakeRunner(tt.ok_result(tt.az_json(tt.fresh_token())))
        env = dict(az._read_env(), USERPROFILE=self.home, HOME=self.home, HOMEDRIVE=None, HOMEPATH=None, AZURE_CONFIG_DIR=None)
        out = az.get_checked_token(tt.AZ_PATH, tt.TENANT, environ=env, runner=runner, zones=self.zones())
        self.assertEqual(out.tenant, tt.TENANT)
        self.assertEqual(len(runner.calls), 1)

    def test_guard_mutants_are_detected(self):
        src = read_text(os.path.join(TOOLS, "sl_azguard.py"))
        cases = {
            "local skipped": (('SETTINGS_FILES = ("settings.json", "settings.local.json")', 'SETTINGS_FILES = ("settings.json",)'), "local"),
            "PATH not watched": (('FORBIDDEN_NAMES = ("PATH", ', 'FORBIDDEN_NAMES = ('), "PATH"),
            "case sensitive": (('upper = name.upper()', 'upper = name'), "Path"),
            "prefix not watched": (('upper.startswith(FORBIDDEN_PREFIX) or ', ''), "SYNCLAYER_PLANNER_TOKEN_SOURCE"),
            "bad json allowed": (('    except (ValueError, RecursionError):\n        return PROBLEM\n    if type(data) is not dict:',
                                  '    except (ValueError, RecursionError):\n        return None\n    if type(data) is not dict:'), "badjson"),
            "dup keys allowed": (('            raise ValueError("clave repetida")\n', '            pass\n'), "dup"),
            "env type ignored": (('    if type(env) is not dict:\n        return PROBLEM\n', ''), "envlist"),
            "missing file is a problem": (('    except (FileNotFoundError, NotADirectoryError):\n        return None\n    except (OSError, ValueError):\n        return PROBLEM\n    if ui_config.is_link(st)',
                                           '    except (FileNotFoundError, NotADirectoryError):\n        return PROBLEM\n    except (OSError, ValueError):\n        return PROBLEM\n    if ui_config.is_link(st)'), "absent"),
            "size not bounded": ((('max_bytes=SETTINGS_MAX)', 'max_bytes=10 ** 9)'), (' or len(raw) > SETTINGS_MAX', '')), "big"),
            "hard link allowed": (((' or st.st_nlink != 1', ''), ('expect=st, ', '')), "hardlink"),
        }
        hard_source = os.path.join(self.project, ".claude", "settings.json")
        for n, (name, (pairs, kind)) in enumerate(sorted(cases.items())):
            pairs = pairs if type(pairs[0]) is tuple else (pairs,)
            mod = load_text(mutate_text(src, *pairs), self.tmp, "sl_azguard_mut_%d" % n)
            with self.subTest(name):
                self.assertNotEqual(self.mutant_problems(mod, kind, hard_source), [])
        # el modulo real pasa todos los escenarios
        real = load_text(src, self.tmp, "sl_azguard_real")
        for kind in ("local", "PATH", "Path", "SYNCLAYER_PLANNER_TOKEN_SOURCE", "badjson", "dup", "envlist", "absent", "big", "hardlink"):
            self.assertEqual(self.mutant_problems(real, kind, hard_source), [], kind)

    def mutant_problems(self, mod, kind, path):
        """Lista vacia si el modulo `mod` se comporta como el real en el escenario `kind` (lista no vacia: el mutante se delata)."""
        shutil.rmtree(os.path.join(self.project, ".claude"), ignore_errors=True)
        folder = self.mk("project", ".claude")
        if kind == "local":
            with open(os.path.join(folder, "settings.local.json"), "w") as f:
                f.write(settings(("HOME",)))
            return [] if mod.check_project(self.project) == "project_env" else ["local"]
        if kind in ("PATH", "Path", "SYNCLAYER_PLANNER_TOKEN_SOURCE"):
            with open(path, "w") as f:
                f.write(settings((kind,)))
            return [] if mod.check_project(self.project) == "project_env" else [kind]
        if kind == "absent":
            return [] if mod.check_project(self.project) is None else ["absent"]
        text = {"badjson": "not json", "dup": '{"env": {}, "env": {}}', "envlist": '{"env": []}'}.get(kind)
        if kind == "big":
            text = "{}" + " " * (sl_azguard.SETTINGS_MAX + 5)
        if kind == "hardlink":
            with open(path, "w") as f:
                f.write("{}")
            os.link(path, os.path.join(self.home, "hl-%d.json" % id(mod)))
            return [] if mod.check_project(self.project) == "project_env" else [kind]
        with open(path, "w") as f:
            f.write(text)
        return [] if mod.check_project(self.project) == "project_env" else [kind]


def guard_static_problems(src):
    tree = ast.parse(src)
    out = []
    allowed = {"json", "os", "stat", "ui_config"}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                if a.name not in allowed or a.asname:
                    out.append("import " + a.name)
        elif isinstance(node, ast.ImportFrom):
            out.append("from " + str(node.module))
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in (
                "open", "print", "exec", "eval", "compile", "__import__", "input", "getattr", "setattr"):
            out.append("call " + node.func.id)
        elif isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            if node.value.id == "os" and node.attr not in ("lstat", "stat", "path"):
                out.append("os." + node.attr)
            if node.value.id == "ui_config" and node.attr not in ("is_link", "read_bounded_file"):
                out.append("ui_config." + node.attr)
            if node.value.id == "json" and node.attr not in ("loads",):
                out.append("json." + node.attr)
            if node.value.id == "os" and node.attr in ("environ", "system", "popen"):
                out.append("os." + node.attr)
    return out


class GuardStatic(unittest.TestCase):
    def test_real_module_is_clean_ascii(self):
        path = os.path.join(TOOLS, "sl_azguard.py")
        with open(path, "rb") as f:
            f.read().decode("ascii")
        self.assertEqual(guard_static_problems(read_text(path)), [])

    def test_static_mutants_are_detected(self):
        src = read_text(os.path.join(TOOLS, "sl_azguard.py"))
        cases = {
            "socket": mutate_text(src, ("import stat\n", "import stat\nimport socket\n")),
            "subprocess": mutate_text(src, ("import stat\n", "import stat\nimport subprocess\n")),
            "from os": mutate_text(src, ("import stat\n", "import stat\nfrom os import remove\n")),
            "open": mutate_text(src, ("    raw = None\n", "    open('x', 'w')\n    raw = None\n")),
            "print": mutate_text(src, ("    raw = None\n", "    print(text)\n    raw = None\n")),
            "environ": mutate_text(src, ("    raw = None\n", "    os.environ.get('A')\n    raw = None\n")),
            "remove": mutate_text(src, ("    raw = None\n", "    os.remove('x')\n    raw = None\n")),
            "ui_config write": mutate_text(src, ("    raw = None\n", "    ui_config.write_config('x', {}, 'e')\n    raw = None\n")),
        }
        for name, text in cases.items():
            with self.subTest(name):
                self.assertNotEqual(guard_static_problems(text), [])

    def test_the_aztoken_static_verifier_covers_the_new_imports(self):
        src = tt.source()
        self.assertEqual(tt.static_problems(src), [])
        cases = {
            "ctypes elsewhere": tt.mutate(("    reason = None\n    launch = None\n", "    reason = None\n    ctypes.windll\n    launch = None\n")),
            "ctypes dll": tt.mutate(("ctypes.create_unicode_buffer(_SYSDIR_BUF)", "ctypes.CDLL(None)")),
            "kernel32 elsewhere": tt.mutate(("    reason = None\n    launch = None\n", "    reason = None\n    x = k.kernel32\n    launch = None\n")),
            "azcli private": tt.mutate(("sl_azcli.in_zone(value", "sl_azcli._real(value")),
            "azguard other": tt.mutate(("sl_azguard.check_project(zones[1], zones[0])", "sl_azguard.env_problem(zones[1])")),
            "from ctypes": tt.mutate(("import subprocess\n", "import subprocess\nfrom ctypes import windll\n")),
            "alias ctypes": tt.mutate(("    reason = None\n    launch = None\n", "    reason = None\n    c = ctypes\n    launch = None\n")),
        }
        for name, text in cases.items():
            with self.subTest(name):
                self.assertNotEqual(tt.static_problems(text), [])


# ---------------------------------------------------------------------------------------------------------------------
# 5. Mapa cerrado de motivos en llano

def plain_problems(mod, azcli):
    out = []
    expected = set(mod.REASONS) | set(azcli.REASONS)
    if set(mod.PLAIN) != expected:
        out.append("cobertura")
    for key, text in mod.PLAIN.items():
        if type(text) is not str or not text or not text.isascii() or len(text) > 300:
            out.append("texto " + key)
            continue
        low = text.lower()
        for banned in ("az login", "get-access-token", "login", "\\", "/", "ejecuta ", "ejecute ", "escribe ", "pega"):
            if banned in low:
                out.append(key + " contiene " + banned)
    general = mod.PLAIN.get("exit_code")
    if mod.PLAIN.get("spawn") != general:
        out.append("spawn distinto de exit_code")
    for key in ("exit_code", "spawn"):
        low = mod.PLAIN.get(key, "").lower()
        if "puede faltar la instalacion o la sesion" not in low or "no se pudo ejecutar o termino con un error" not in low:
            out.append("general " + key)
    others = [t for k, t in mod.PLAIN.items() if k not in ("exit_code", "spawn")]
    if len(set(others)) != len(others) or general in others:
        out.append("repetidos")
    ns = mod.PLAIN.get("no_session", "")
    for phrase in ("consola propia", "fuera de Claude Code", "variable de entorno"):
        if phrase not in ns:
            out.append("no_session " + phrase)
    nf = mod.PLAIN.get("not_found", "")
    for phrase in ("instalado", "proyecto", "caracteres"):
        if phrase not in nf:
            out.append("not_found " + phrase)
    default = getattr(mod, "PLAIN_DEFAULT", None)
    if type(default) is not str or not default.isascii() or default in mod.PLAIN.values() or "login" in default:
        out.append("default")
    return out


class Plain(unittest.TestCase):
    def test_coverage_and_content(self):
        self.assertEqual(plain_problems(az, sl_azcli), [])

    def test_new_reasons_are_in_both_tables(self):
        for reason in ("profile", "project_env"):
            self.assertIn(reason, az.REASONS)
            self.assertIn(reason, az.MESSAGES)
            self.assertIn(reason, az.PLAIN)
            self.assertEqual(az.AzTokenError(reason).reason, reason)
        self.assertFalse([n for n, v in vars(az).items() if callable(v) and not n.startswith("_") and getattr(v, "__module__", "") == az.__name__
                          and n not in ("get_checked_token",) and isinstance(v, type) is False])

    def test_no_session_is_not_merged_with_the_others(self):
        self.assertNotEqual(az.PLAIN["no_session"], az.PLAIN["exit_code"])
        self.assertNotEqual(az.PLAIN["no_session"], az.PLAIN["not_found"])
        self.assertNotEqual(az.PLAIN["not_found"], az.PLAIN["exit_code"])

    def test_mutants_are_detected(self):
        tmp = tempfile.mkdtemp(prefix="sl-c43-")
        self.addCleanup(shutil.rmtree, tmp, True)
        pairs = {
            "missing key": ('    "zone": "no se pudieron determinar las carpetas excluidas para buscar Azure CLI",\n', ""),
            "login advice": ('"profile": "el perfil de Azure CLI', '"profile": "ejecuta az login: el perfil de Azure CLI'),
            "no_session merged": ('    "no_session": "falta la sesion de Azure CLI o caduco: el usuario la inicia en una consola propia, fuera de Claude Code, y SyncLayer "\n                  "no la inicia; esta fuente la eligio una variable de entorno",\n',
                                  '    "no_session": _GENERAL,\n'),
            "spawn differs": ('    "spawn": _GENERAL,\n', '    "spawn": "no se pudo lanzar az",\n'),
            "default merged": ('PLAIN_DEFAULT = "no se pudo obtener el token de Azure CLI"', 'PLAIN_DEFAULT = _GENERAL'),
        }
        for n, (name, pair) in enumerate(sorted(pairs.items())):
            mod = tt.load(tt.mutate(pair), tmp)
            with self.subTest(name):
                self.assertNotEqual(plain_problems(mod, sl_azcli), [])


if __name__ == "__main__":
    unittest.main()
