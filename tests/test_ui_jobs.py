"""Pruebas de las listas de argumentos y la ejecucion de procesos de la UI local (Fase 7, T3): casos 14 a 19 del
plan docs/plans/2026-11-30-fase7-ui-local.md. Los casos 14 a 16 no necesitan PowerShell; los reales (17 a 19) lanzan
install.ps1 (copiado a un origen temporal) y tools/usage_report.py solo con carpetas, HOME y USERPROFILE temporales:
nunca el ~/.claude real. Solo biblioteca estandar.
"""

import ast
import datetime
import hashlib
import inspect
import itertools
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import names as nm  # noqa: E402
import plans_ref as pr  # noqa: E402
import ui_jobs as uj  # noqa: E402
import usage_report as ur  # noqa: E402
import usage_synth as us  # noqa: E402

INSTALL = os.path.join(ROOT, "install.ps1")
REPORT = os.path.join(ROOT, "tools", "usage_report.py")
POWERSHELL = shutil.which("powershell")
NO_POWERSHELL = "no hay powershell.exe en el PATH: pruebas reales de install.ps1 omitidas"
MIB = 1024 * 1024


def snapshot(path):
    """Instantanea de una carpeta: ruta relativa -> (tipo, tamano, sha256)."""
    found = {}
    for dirpath, dirnames, filenames in os.walk(path):
        for name in dirnames:
            found[os.path.relpath(os.path.join(dirpath, name), path)] = ("d", 0, "")
        for name in filenames:
            full = os.path.join(dirpath, name)
            with open(full, "rb") as f:
                data = f.read()
            found[os.path.relpath(full, path)] = ("f", len(data), hashlib.sha256(data).hexdigest())
    return found


def pid_alive(pid):
    if os.name == "nt":
        import ctypes
        kernel = ctypes.windll.kernel32
        kernel.OpenProcess.restype = ctypes.c_void_p
        kernel.OpenProcess.argtypes = [ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong]
        kernel.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
        kernel.CloseHandle.argtypes = [ctypes.c_void_p]
        handle = kernel.OpenProcess(0x00100000, 0, pid)   # SYNCHRONIZE
        if not handle:
            return False
        try:
            return kernel.WaitForSingleObject(handle, 0) == 0x102   # WAIT_TIMEOUT: sigue vivo
        finally:
            kernel.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def wait_dead(pid, seconds=10.0):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if not pid_alive(pid):
            return True
        time.sleep(0.05)
    return not pid_alive(pid)


def probe_env(home):
    drive, tail = os.path.splitdrive(home)
    env = dict(os.environ)
    env.update({"HOME": home, "USERPROFILE": home, "HOMEDRIVE": drive, "HOMEPATH": tail or home})
    return env


class TmpCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="ui jobs ", ignore_cleanup_errors=True)
        self.addCleanup(self._tmp.cleanup)
        self.tmp = self._tmp.name

    def py(self, code, *args, **kw):
        """run_job de un `python -c` pequeno, con cwd temporal."""
        argv = [sys.executable, "-B", "-c", code] + list(args)
        kw.setdefault("timeout", 60)
        kw.setdefault("max_bytes", MIB)
        kw.setdefault("cwd", self.tmp)
        return uj.run_job(argv, **kw)


# ---------------------------------------------------------------- caso 14


class DryRunArgv(unittest.TestCase):
    PS = os.path.join(os.path.abspath(os.sep), "ps dir", "powershell.exe")
    SCRIPT = os.path.join(os.path.abspath(os.sep), "repo dir", "install.ps1")
    TARGET = os.path.join(os.path.abspath(os.sep), "destino con espacios")

    def test_case14_the_list_is_the_one_of_the_plan(self):
        argv = uj.build_dryrun_argv(self.PS, self.SCRIPT, self.TARGET)
        self.assertEqual(argv, [self.PS, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                                "-File", self.SCRIPT, "-Target", self.TARGET, "-DryRun"])
        self.assertIsInstance(argv, list)

    def test_case14_dryrun_is_fixed_and_force_never_appears(self):
        argv = uj.build_dryrun_argv(self.PS, self.SCRIPT, self.TARGET)
        self.assertEqual(argv.count("-DryRun"), 1)
        self.assertEqual(argv[-1], "-DryRun")
        for bad in ("-Force", "-BackupDir"):
            self.assertNotIn(bad, argv)
        for arg in argv:
            self.assertFalse(arg.lower().startswith("-force"))
            self.assertFalse(arg.lower().startswith("-backupdir"))

    def test_case14_the_constructor_has_no_parameter_to_change_it(self):
        params = list(inspect.signature(uj.build_dryrun_argv).parameters)
        self.assertEqual(params, ["powershell", "script", "target"])
        for forbidden in ("dry_run", "dryrun", "force", "backup_dir", "backupdir", "extra", "args", "kwargs"):
            self.assertNotIn(forbidden, params)
        for kwargs in ({"dry_run": False}, {"DryRun": False}, {"force": True}, {"BackupDir": self.TARGET}):
            with self.assertRaises(TypeError):
                uj.build_dryrun_argv(self.PS, self.SCRIPT, self.TARGET, **kwargs)

    def test_case14_paths_must_be_absolute_and_not_start_with_a_dash(self):
        good = (self.PS, self.SCRIPT, self.TARGET)
        bad_values = ("rel/dir", "", ".", "-Force", "-Target", "--x", "-" + self.TARGET, None, 7, b"x",
                      self.TARGET + "\x00x")
        for pos in range(3):
            for value in bad_values:
                with self.subTest(pos=pos, value=repr(value)):
                    args = list(good)
                    args[pos] = value
                    with self.assertRaises(ValueError) as ctx:
                        uj.build_dryrun_argv(*args)
                    self.assertIn(ctx.exception.args[0], uj.ARG_MESSAGES.values())
                    if isinstance(value, str) and len(value) > 3:
                        self.assertNotIn(value, str(ctx.exception))
                    self.assertIn(ctx.exception.reason, uj.ARG_MESSAGES)

    @unittest.skipUnless(os.name == "nt", "rutas de unidad de Windows")
    def test_case14_a_rooted_path_without_a_drive_is_not_absolute_on_windows(self):
        for value in ("\\sin\\unidad", "/sin/unidad"):
            with self.assertRaises(ValueError):
                uj.build_dryrun_argv(self.PS, self.SCRIPT, value)


# ---------------------------------------------------------------- caso 15


class ReportArgv(unittest.TestCase):
    ROOT_ = os.path.abspath(os.sep)
    PY = os.path.join(ROOT_, "py dir", "python.exe")
    SCRIPT = os.path.join(ROOT_, "repo dir", "tools", "usage_report.py")
    CLAUDE = os.path.join(ROOT_, "claude dir")
    PROJECT = os.path.join(ROOT_, "proyecto con espacios")

    def build(self, kind="project", lang="es", since=None, until=None, all_time=False, claude="auto", project="auto"):
        if project == "auto":
            project = self.PROJECT if kind == "project" else None
        return uj.build_report_argv(self.PY, self.SCRIPT, kind, self.CLAUDE if claude == "auto" else claude, project, lang, since,
                                    until, all_time)

    def test_case15_the_list_is_the_one_of_the_plan(self):
        self.assertEqual(
            self.build("project", "en", "2026-03-01", "2026-03-31"),
            [self.PY, "-I", "-B", self.SCRIPT, "project", "--claude-dir", self.CLAUDE, "--project-dir", self.PROJECT,
             "--stdout", "--lang", "en", "--since", "2026-03-01", "--until", "2026-03-31"])
        self.assertEqual(
            self.build("global", "es", all_time=True),
            [self.PY, "-I", "-B", self.SCRIPT, "global", "--claude-dir", self.CLAUDE, "--stdout", "--lang", "es",
             "--all"])

    def test_case15_the_child_python_runs_isolated_and_without_bytecode(self):
        # Endurecimiento del hijo: -I (sin PYTHONPATH, sin sitio de usuario, sin la carpeta del script en sys.path) y -B.
        for kind in ("project", "global"):
            argv = self.build(kind)
            self.assertEqual(argv[:4], [self.PY, "-I", "-B", self.SCRIPT])

    def test_case15_every_valid_combination_builds_and_parses_with_the_real_cli_parser(self):
        windows = [(None, None, False), ("2026-03-01", None, False), (None, "2026-03-31", False),
                   ("2026-03-01", "2026-03-31", False), (None, None, True)]
        count = 0
        for kind, lang, (since, until, all_time) in itertools.product(("project", "global"), ("es", "en"), windows):
            argv = self.build(kind, lang, since, until, all_time)
            count += 1
            self.assertIn("--stdout", argv)
            self.assertNotIn("--show-paths", argv)
            self.assertEqual(argv.count("--stdout"), 1)
            self.assertEqual("--project-dir" in argv, kind == "project")
            self.assertEqual("--all" in argv, all_time)
            self.assertEqual("--since" in argv, since is not None)
            self.assertEqual("--until" in argv, until is not None)
            args = ur._build_parser().parse_args(argv[4:])
            self.assertEqual((args.stdout, args.lang, args.since is None, args.all),
                             (True, lang, since is None, all_time))
        self.assertEqual(count, 20)

    def test_case15_the_signature_has_no_show_paths_or_extra_arguments(self):
        params = list(inspect.signature(uj.build_report_argv).parameters)
        self.assertEqual(params, ["python", "script", "kind", "claude_dir", "project_dir", "lang", "since", "until",
                                  "all_time"])

    def assert_fixed_error(self, value, reason, **kw):
        with self.assertRaises(ValueError) as ctx:
            self.build(**kw)
        message = str(ctx.exception)
        self.assertEqual(ctx.exception.reason, reason)
        self.assertEqual(message, uj.ARG_MESSAGES[reason])
        if isinstance(value, str) and len(value) > 1:
            self.assertNotIn(value, message)
        return ctx.exception.reason

    def test_case15_invalid_kind_lang_and_dates_raise_a_fixed_message(self):
        for kind in ("Project", "GLOBAL", "", " global", "global ", "inspect", "project\n", None, 1, b"global"):
            with self.subTest(kind=repr(kind)):
                self.assert_fixed_error(kind, "kind", kind=kind, project=self.PROJECT)
                self.assert_fixed_error(kind, "kind", kind=kind, project=None)
        for lang in ("EN", "en-US", "en ", "", "fr", "es\n", None, 1, ("es",)):
            with self.subTest(lang=repr(lang)):
                self.assert_fixed_error(lang, "lang", lang=lang)
        bad_dates = ("2026-3-1", "2026-02-30", "2026-13-01", "20260301", "2026-03-01\n", " 2026-03-01", "2026-03-01x",
                     "--all", "-1", "", "2026-03-01T00:00", "２０２６-03-01", "0000-01-01",
                     "9999-99-99", None.__class__, datetime.date(2026, 3, 1), 20260301)
        for field in ("since", "until"):
            for value in bad_dates:
                with self.subTest(field=field, value=repr(value)):
                    self.assert_fixed_error(value, "date", **{field: value})

    def test_case15_all_time_must_be_an_exact_bool_and_excludes_dates(self):
        for value in (1, 0, "true", "", None, [True]):
            with self.subTest(value=repr(value)):
                self.assert_fixed_error(value, "all", all_time=value)
        self.assert_fixed_error(True, "window", all_time=True, since="2026-03-01")
        self.assert_fixed_error(True, "window", all_time=True, until="2026-03-01")

    def test_case15_project_dir_is_required_for_project_and_forbidden_for_global(self):
        self.assert_fixed_error(None, "project_dir", kind="project", project=None)
        self.assert_fixed_error(None, "project_dir", kind="global", project=self.PROJECT)

    def test_case15_paths_must_be_absolute_and_not_start_with_a_dash(self):
        bad_values = ("rel", "", "-x", "--claude-dir", "-" + os.path.join(self.ROOT_, "x"), 5, None,
                      self.PROJECT + "\x00")
        for value in bad_values:
            with self.subTest(value=repr(value)):
                self.assert_fixed_error(value, "path", claude=value)
                self.assert_fixed_error(value, "project_dir" if value is None else "path", kind="project",
                                        project=value)
        for pos, name in ((0, "python"), (1, "script")):
            for value in ("rel/python", "-B", ""):
                args = [self.PY, self.SCRIPT, "global", self.CLAUDE, None, "es", None, None, False]
                args[pos] = value
                with self.subTest(arg=name, value=value):
                    with self.assertRaises(ValueError) as ctx:
                        uj.build_report_argv(*args)
                    self.assertEqual(ctx.exception.reason, "path")

    def test_case15_control_characters_are_rejected_in_paths(self):
        for ch in ("\n", "\r", "\t", "\x01", "\x1f"):
            for value in (os.path.join(self.ROOT_, "a" + ch + "b"), self.PROJECT + ch):
                with self.subTest(ch=repr(ch)):
                    self.assert_fixed_error(value, "path", claude=value)
                    with self.assertRaises(uj.JobArgError):
                        uj.build_dryrun_argv(value, self.PROJECT, self.PROJECT)

    @unittest.skipUnless(os.name == "nt", "UNC de Windows")
    def test_case15_a_unc_path_is_still_accepted(self):
        unc = "\\\\servidor\\recurso\\carpeta"
        self.assertIn(unc, self.build("global", claude=unc))

    def test_case15_the_error_never_carries_the_value(self):
        secret = "ZZSECRET" + os.sep
        for kw in ({"kind": secret}, {"lang": secret}, {"since": secret}, {"until": secret},
                   {"claude": secret}, {"project": secret}):
            try:
                self.build(**kw)
            except ValueError as exc:
                self.assertNotIn("ZZSECRET", str(exc))
                self.assertNotIn("ZZSECRET", repr(exc.args))
                self.assertIsNone(exc.__context__)
            else:
                self.fail("debia fallar: %r" % (kw,))


# ---------------------------------------------------------------- caso 16


def calls_in(tree):
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            yield node


def dotted(node):
    if isinstance(node, ast.Attribute):
        return dotted(node.value) + "." + node.attr
    if isinstance(node, ast.Name):
        return node.id
    return "?"


SPAWNERS = {"Popen", "run", "call", "check_call", "check_output", "getoutput", "getstatusoutput"}
OS_BANNED_PREFIXES = ("exec", "spawn", "posix_spawn")
OS_BANNED = {"system", "popen", "startfile"}
ASYNC_BANNED = {"create_subprocess_shell", "create_subprocess_exec"}


def shell_problems(source):
    """Problemas de ejecucion de procesos en un texto fuente: shell distinto de False (tambien por **kwargs o alias
    de import), os.system/popen/exec*/spawn*/startfile, asyncio.create_subprocess_* o una cadena (f-string,
    concatenacion) como comando de subprocess. Resuelve `import m as x` y `from m import n as x`."""
    problems = []
    tree = ast.parse(source)
    mods = {}      # alias -> modulo
    names = {}     # alias -> (modulo, nombre)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for al in node.names:
                mods[al.asname or al.name.split(".")[0]] = al.name
        elif isinstance(node, ast.ImportFrom) and node.module:
            for al in node.names:
                names[al.asname or al.name] = (node.module, al.name)
    for call in calls_in(tree):
        parts = dotted(call.func).split(".")
        if "?" in parts:
            continue
        if len(parts) == 1 and parts[0] in names:
            mod, attr = names[parts[0]]
        elif len(parts) == 2 and parts[0] in mods:
            mod, attr = mods[parts[0]], parts[1]
        else:
            mod, attr = "", parts[-1]
        label = mod + "." + attr
        if mod == "os" and (attr in OS_BANNED or attr.startswith(OS_BANNED_PREFIXES)):
            problems.append("llamada a " + label)
        if mod.startswith("asyncio") and attr in ASYNC_BANNED:
            problems.append("llamada a " + label)
        if mod == "subprocess" and attr in SPAWNERS:
            for kw in call.keywords:
                if kw.arg is None:
                    problems.append("**kwargs en subprocess")
                elif kw.arg == "shell" and not (isinstance(kw.value, ast.Constant) and kw.value.value is False):
                    problems.append("shell distinto de False")
            first = call.args[0] if call.args else None
            if isinstance(first, (ast.Constant, ast.JoinedStr, ast.BinOp)) and not (
                    isinstance(first, ast.Constant) and not isinstance(first.value, str)):
                problems.append("cadena como comando")
    return problems


class Runner(TmpCase):
    def test_case16_exit_code_and_both_streams(self):
        result = self.py("import sys; sys.stdout.write('hola'); sys.stderr.write('mal'); sys.exit(7)")
        self.assertEqual((result.code, result.stdout, result.stderr, result.timed_out, result.truncated),
                         (7, "hola", "mal", False, False))
        ok = self.py("print('x')")
        self.assertEqual((ok.code, ok.stdout.strip()), (0, "x"))

    def test_case16_arguments_are_not_interpreted_by_a_shell(self):
        weird = 'a & b; $(x) `y` "z" | > <'
        result = self.py("import sys; sys.stdout.write(sys.argv[1])", weird)
        self.assertEqual((result.code, result.stdout), (0, weird))

    def test_case16_stdin_is_closed(self):
        result = self.py("import sys; sys.stdout.write(repr(sys.stdin.read()))", timeout=20)
        self.assertEqual((result.code, result.stdout, result.timed_out), (0, "''", False))

    def test_case16_the_env_is_injected_and_cwd_is_used(self):
        env = dict(os.environ)
        env["UI_JOBS_PROBE"] = "valor"
        result = self.py("import os; print(os.environ['UI_JOBS_PROBE']); print(os.getcwd())", env=env)
        lines = result.stdout.split()
        self.assertEqual(lines[0], "valor")
        self.assertEqual(os.path.normcase(os.path.realpath(" ".join(lines[1:]))),
                         os.path.normcase(os.path.realpath(self.tmp)))

    def test_case16_output_is_decoded_with_replacement(self):
        result = self.py("import sys; sys.stdout.buffer.write(b'a\\xff\\xfeb'); sys.stderr.buffer.write(b'\\xc3')")
        self.assertEqual(result.stdout, "a��b")
        self.assertEqual(result.stderr, "�")
        utf8 = self.py("import sys; sys.stdout.buffer.write('\\u00e1'.encode('utf-8'))")
        self.assertEqual(utf8.stdout, "á")

    def test_case16_a_process_over_the_time_limit_dies(self):
        pidfile = os.path.join(self.tmp, "pid.txt")
        code = ("import os, time, sys\nopen(%r, 'w').write(str(os.getpid()))\nsys.stdout.write('antes')\n"
                "sys.stdout.flush()\ntime.sleep(600)\n" % pidfile)
        start = time.monotonic()
        result = self.py(code, timeout=2)
        self.assertLess(time.monotonic() - start, 30)
        self.assertTrue(result.timed_out)
        self.assertFalse(result.truncated)
        self.assertEqual(result.stdout, "antes")
        with open(pidfile) as f:
            pid = int(f.read())
        self.assertTrue(wait_dead(pid), "el proceso sigue vivo")

    def test_case16_the_children_of_the_process_die_too(self):
        pidfile = os.path.join(self.tmp, "pids.txt")
        child = "import os, time\ntime.sleep(600)\n"
        code = ("import os, subprocess, sys, time\n"
                "kid = subprocess.Popen([sys.executable, '-B', '-c', %r])\n"
                "open(%r, 'w').write('%%d %%d' %% (os.getpid(), kid.pid))\n"
                "time.sleep(600)\n" % (child, pidfile))
        result = self.py(code, timeout=3)
        self.assertTrue(result.timed_out)
        with open(pidfile) as f:
            pids = [int(p) for p in f.read().split()]
        self.assertEqual(len(pids), 2)
        for pid in pids:
            self.assertTrue(wait_dead(pid), "queda un proceso huerfano (%d)" % pid)

    def test_case16_a_child_that_keeps_the_pipe_open_does_not_hang_the_runner(self):
        pidfile = os.path.join(self.tmp, "pid2.txt")
        child = "import time\ntime.sleep(600)\n"
        code = ("import subprocess, sys\n"
                "kid = subprocess.Popen([sys.executable, '-B', '-c', %r])\n"
                "open(%r, 'w').write(str(kid.pid))\n" % (child, pidfile))
        start = time.monotonic()
        result = self.py(code, timeout=3)
        self.assertLess(time.monotonic() - start, 30)
        self.assertTrue(result.timed_out)
        with open(pidfile) as f:
            self.assertTrue(wait_dead(int(f.read())))

    def test_case16_output_over_the_limit_truncates_and_kills(self):
        pidfile = os.path.join(self.tmp, "pid3.txt")
        code = ("import os, sys\nopen(%r, 'w').write(str(os.getpid()))\n"
                "chunk = b'x' * 4096\nwhile True:\n    sys.stdout.buffer.write(chunk)\n    sys.stdout.buffer.flush()\n"
                % pidfile)
        start = time.monotonic()
        result = self.py(code, timeout=60, max_bytes=10000)
        self.assertLess(time.monotonic() - start, 45)
        self.assertTrue(result.truncated)
        self.assertFalse(result.timed_out)
        self.assertLessEqual(len(result.stdout), 10000)
        self.assertGreater(len(result.stdout), 0)
        with open(pidfile) as f:
            self.assertTrue(wait_dead(int(f.read())))

    def test_case16_stderr_has_its_own_limit(self):
        code = "import sys\nwhile True:\n    sys.stderr.write('e' * 4096)\n    sys.stderr.flush()\n"
        result = self.py(code, timeout=60, max_bytes=5000)
        self.assertTrue(result.truncated)
        self.assertLessEqual(len(result.stderr), 5000)
        self.assertEqual(result.stdout, "")

    def test_case16_output_exactly_at_the_limit_is_not_truncated(self):
        result = self.py("import sys; sys.stdout.write('y' * 3000)", max_bytes=3000)
        self.assertEqual((len(result.stdout), result.truncated, result.code), (3000, False, 0))
        over = self.py("import sys; sys.stdout.write('y' * 3001)", max_bytes=3000)
        self.assertTrue(over.truncated)
        self.assertEqual(len(over.stdout), 3000)

    def test_case16_bad_arguments_raise_a_fixed_message(self):
        good = [sys.executable, "-B", "-c", "pass"]
        for argv in ("python -c pass", [], [1], ["x", None], (sys.executable,), [sys.executable, "a\x00b"],
                     [""], None):
            with self.subTest(argv=repr(argv)):
                with self.assertRaises(ValueError) as ctx:
                    uj.run_job(argv, 5, 100)
                self.assertIn(str(ctx.exception), uj.JOB_MESSAGES.values())
        for timeout, max_bytes in ((0, 10), (-1, 10), (True, 10), ("5", 10), (None, 10), (5, 0), (5, -1), (5, True),
                                   (5, 1.5), (5, None), (float("nan"), 10), (float("inf"), 10)):
            with self.subTest(timeout=repr(timeout), max_bytes=repr(max_bytes)):
                with self.assertRaises(ValueError):
                    uj.run_job(good, timeout, max_bytes)
        for cwd in ("relativa", 5, os.path.join(self.tmp, "no existe")):
            with self.subTest(cwd=repr(cwd)):
                with self.assertRaises(ValueError):
                    uj.run_job(good, 5, 100, cwd=cwd)

    def test_case16_a_program_that_does_not_exist_gives_a_fixed_error_without_the_path(self):
        missing = os.path.join(self.tmp, "ZZNOEXISTE", "x.exe")
        with self.assertRaises(uj.JobError) as ctx:
            uj.run_job([missing], 5, 100)
        self.assertNotIn("ZZNOEXISTE", str(ctx.exception))
        self.assertIn(str(ctx.exception), uj.JOB_MESSAGES.values())
        self.assertIsNone(ctx.exception.__context__)

    def test_case16_the_program_must_be_an_absolute_executable(self):
        bad = ["python", "relativo/python", "./python"]
        if os.name == "nt":
            bad += ["x.bat", "C:\\x\\y.cmd", "C:\\x\\y.EXE.txt", "C:relativa.exe", "\\sin\\unidad.exe",
                    "y.exe", "C:\\x\\y"]
        for exe in bad:
            with self.subTest(exe=exe):
                with self.assertRaises(uj.JobError) as ctx:
                    uj.run_job([exe, "-c", "pass"], 5, 100)
                self.assertEqual(ctx.exception.reason, "argv")
                self.assertEqual(str(ctx.exception), uj.JOB_MESSAGES["argv"])
                self.assertNotIn(exe, str(ctx.exception))
        if os.name == "nt":
            upper = sys.executable[:-4] + ".EXE"
            result = uj.run_job([upper, "-B", "-c", "pass"], 30, 100, cwd=self.tmp)
            self.assertEqual(result.code, 0)

    def test_case16_huge_or_odd_timeouts_raise_joberror_not_overflow(self):
        good = [sys.executable, "-B", "-c", "pass"]
        for timeout in (10 ** 400, -10 ** 400, 1e300, 10 ** 12, uj.MAX_TIMEOUT + 1, float("-inf")):
            with self.subTest(timeout=repr(timeout)):
                with self.assertRaises(uj.JobError) as ctx:
                    uj.run_job(good, timeout, 100)
                self.assertEqual(ctx.exception.reason, "timeout")
        self.assertEqual(uj.run_job(good, uj.MAX_TIMEOUT, 100).code, 0)

    def test_case16_bad_env_and_bad_cwd_give_their_reason(self):
        good = [sys.executable, "-B", "-c", "pass"]
        for env in ("x=1", [("a", "b")], {"a": 1}, {1: "a"}, {"a": None}, {"a": b"x"}):
            with self.subTest(env=repr(env)):
                with self.assertRaises(uj.JobError) as ctx:
                    uj.run_job(good, 5, 100, env=env)
                self.assertEqual(ctx.exception.reason, "env")
        with self.assertRaises(uj.JobError) as ctx:
            uj.run_job(good, 5, 100, cwd="relativa")
        self.assertEqual(ctx.exception.reason, "cwd")

    def spy_popen(self):
        """Parchea Popen para recordar los procesos lanzados y mata los que queden vivos al terminar la prueba."""
        real = subprocess.Popen
        procs = []

        def wrapper(*a, **kw):
            p = real(*a, **kw)
            procs.append(p)
            return p

        def cleanup():
            for p in procs:
                try:
                    p.kill()
                except OSError:
                    pass
                try:
                    p.wait(10)
                except subprocess.SubprocessError:
                    pass

        self.addCleanup(cleanup)
        patcher = mock.patch.object(subprocess, "Popen", side_effect=wrapper)
        patcher.start()
        self.addCleanup(patcher.stop)
        return procs

    @unittest.skipUnless(os.name == "nt", "Job Object de Windows")
    def test_case16_a_failed_job_assignment_fails_closed_and_leaves_no_process(self):
        procs = self.spy_popen()
        with mock.patch.object(uj._WinJob, "assign", return_value=False):
            with self.assertRaises(uj.JobError) as ctx:
                self.py("import time; time.sleep(600)", timeout=30)
        self.assertEqual(ctx.exception.reason, "job")
        self.assertEqual(len(procs), 1)
        self.assertTrue(wait_dead(procs[0].pid), "el proceso sigue vivo")

    @unittest.skipUnless(os.name == "nt", "Job Object de Windows")
    def test_case16_a_job_that_cannot_be_created_fails_closed(self):
        procs = self.spy_popen()

        def inert(self_):
            self_.handle = None

        with mock.patch.object(uj._WinJob, "__init__", inert):
            with self.assertRaises(uj.JobError) as ctx:
                self.py("import time; time.sleep(600)", timeout=30)
        self.assertEqual(ctx.exception.reason, "job")
        self.assertTrue(wait_dead(procs[0].pid), "el proceso sigue vivo")

    def test_case16_if_a_reader_cannot_start_the_process_dies(self):
        procs = self.spy_popen()
        with mock.patch.object(uj._Reader, "start", side_effect=RuntimeError("no hay hilos")):
            with self.assertRaises(RuntimeError):
                self.py("import time; time.sleep(600)", timeout=30)
        self.assertEqual(len(procs), 1)
        self.assertTrue(wait_dead(procs[0].pid), "el proceso sigue vivo")

    def test_case16_a_keyboard_interrupt_while_waiting_kills_the_process(self):
        procs = self.spy_popen()
        with mock.patch.object(uj.time, "sleep", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                self.py("import time; time.sleep(600)", timeout=30)
        self.assertTrue(wait_dead(procs[0].pid), "el proceso sigue vivo")

    @staticmethod
    def force_kill(pid):
        if pid_alive(pid):
            try:
                os.kill(pid, 9)
            except OSError:
                pass

    @unittest.skipUnless(os.name == "nt", "Job Object de Windows")
    def test_case16_kill_on_job_close_alone_kills_the_grandchild(self):
        # Sin TerminateJobObject explicito: solo cerrar el handle debe matar al nieto (mata la mutacion LimitFlags=0).
        with mock.patch.object(uj._WinJob, "terminate", lambda self_: None):
            self.grandchild_dies_after_a_normal_exit()

    def test_case16_a_grandchild_without_pipes_dies_when_the_parent_ends_normally(self):
        # Windows: Job Object; POSIX: killpg (rama sin verificar aqui). El padre sale solo y deja un nieto.
        self.grandchild_dies_after_a_normal_exit()

    def grandchild_dies_after_a_normal_exit(self):
        pidfile = os.path.join(self.tmp, "nieto.txt")
        child = "import time\ntime.sleep(600)\n"
        code = ("import subprocess, sys\n"
                "kid = subprocess.Popen([sys.executable, '-B', '-c', %r], stdin=subprocess.DEVNULL,\n"
                "                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True)\n"
                "open(%r, 'w').write(str(kid.pid))\n" % (child, pidfile))
        result = self.py(code, timeout=60)
        self.assertEqual((result.code, result.timed_out, result.truncated), (0, False, False))
        with open(pidfile) as f:
            pid = int(f.read())
        self.addCleanup(self.force_kill, pid)
        self.assertTrue(wait_dead(pid), "el nieto sigue vivo")

    def test_case16_jobresult_fields(self):
        self.assertEqual(uj.JobResult._fields, ("code", "stdout", "stderr", "timed_out", "truncated"))
        self.assertEqual(list(inspect.signature(uj.run_job).parameters),
                         ["argv", "timeout", "max_bytes", "env", "cwd"])
        self.assertEqual(uj.DRYRUN_TIMEOUT, 120)
        self.assertEqual(uj.REPORT_TIMEOUT, 900)
        self.assertEqual(uj.MAX_STREAM_BYTES, 16 * MIB)


class PublicProcessApi(unittest.TestCase):
    """c40: sl_aztoken usa estos nombres publicos; un cambio aqui debe verse en las pruebas."""

    def test_public_aliases_are_the_private_pieces(self):
        self.assertIs(uj.WinJob, uj._WinJob)
        self.assertIs(uj.Reader, uj._Reader)
        self.assertIs(uj.kill_tree, uj._kill_tree)
        self.assertEqual(uj.POLL, uj._POLL)
        self.assertEqual(uj.JOIN_GRACE, uj._JOIN_GRACE)
        self.assertTrue(callable(uj.WinJob.assign) and callable(uj.WinJob.terminate) and callable(uj.WinJob.close))
        r = uj.Reader(None, 1, None)
        self.assertEqual(r.parts, [])
        self.assertGreater(uj.MAX_TIMEOUT, 0)
        self.assertGreater(uj.MAX_STREAM_BYTES, 0)


class StaticChecks(unittest.TestCase):
    def ui_sources(self):
        names = sorted(n for n in os.listdir(os.path.join(ROOT, "tools")) if n.startswith("ui_") and n.endswith(".py"))
        self.assertIn("ui_jobs.py", names)
        for name in names:
            with open(os.path.join(ROOT, "tools", name), "rb") as f:
                yield name, f.read()

    def test_case16_no_shell_no_os_system_no_command_strings_in_tools_ui(self):
        for name, data in self.ui_sources():
            with self.subTest(file=name):
                self.assertEqual(shell_problems(data.decode("utf-8")), [])

    def test_case16_the_checker_detects_what_it_forbids(self):
        for bad in ("import subprocess\nsubprocess.run('ls', shell=True)",
                    "import subprocess\nsubprocess.run(['ls'], shell=True)",
                    "import subprocess\nsubprocess.run(['ls'], shell=flag)",
                    "import os\nos.system('ls')", "import os\nos.popen('ls')",
                    "import subprocess\nsubprocess.Popen('ls -l')",
                    "import subprocess\nsubprocess.run(f'ls {x}')",
                    "import subprocess\nsubprocess.run('ls ' + x)",
                    "import subprocess as sp\nsp.run(['ls'], shell=True)",
                    "import subprocess as sp\nsp.run('ls')",
                    "from subprocess import Popen as P\nP(['ls'], shell=True)",
                    "from subprocess import run\nrun('ls')",
                    "import subprocess\nsubprocess.run(['ls'], **{'shell': True})",
                    "import subprocess\nsubprocess.run(['ls'], **opts)",
                    "import os\nos.execv('/bin/ls', ['ls'])", "import os\nos.execvp('ls', ['ls'])",
                    "import os\nos.spawnl(os.P_WAIT, 'x')", "import os\nos.spawnv(os.P_WAIT, 'x', [])",
                    "import os\nos.startfile('x')", "import os as o\no.system('ls')",
                    "from os import system as s\ns('ls')", "from os import popen\npopen('ls')",
                    "import asyncio\nasyncio.create_subprocess_shell('ls')",
                    "import asyncio as a\na.create_subprocess_shell('ls')"):
            with self.subTest(code=bad):
                self.assertNotEqual(shell_problems(bad), [])
        self.assertEqual(shell_problems("import subprocess\nsubprocess.Popen(argv, shell=False)"), [])
        self.assertEqual(shell_problems("import subprocess as sp\nsp.Popen(argv, shell=False)"), [])
        self.assertEqual(shell_problems("import os\nos.path.join('a', 'b')\nos.kill(1, 9)"), [])

    def test_case16_popen_is_called_without_shell_and_with_closed_stdin(self):
        with open(os.path.join(ROOT, "tools", "ui_jobs.py"), "rb") as f:
            tree = ast.parse(f.read().decode("utf-8"))
        popens = [c for c in calls_in(tree) if dotted(c.func) == "subprocess.Popen"]
        self.assertEqual(len(popens), 1)
        kw = {k.arg: k.value for k in popens[0].keywords}
        self.assertIsInstance(kw["shell"], ast.Constant)
        self.assertIs(kw["shell"].value, False)
        self.assertEqual(dotted(kw["stdin"]), "subprocess.DEVNULL")

    def test_the_module_is_ascii_and_uses_no_ignorecase(self):
        with open(os.path.join(ROOT, "tools", "ui_jobs.py"), "rb") as f:
            data = f.read()
        data.decode("ascii")
        self.assertNotIn(b"re.I", data)
        self.assertNotIn(b"IGNORECASE", data)

    def test_the_module_names_no_role(self):
        with open(os.path.join(ROOT, "tools", "ui_jobs.py"), "rb") as f:
            text = f.read().decode("ascii").lower()
        for role in list(nm.ROLES) + list(nm.LEGACY):
            self.assertNotIn(role, text)


# ------------------------------------------------------- casos 17 a 19 (reales)


@unittest.skipUnless(POWERSHELL, NO_POWERSHELL)
class RealDryRun(TmpCase):
    def setUp(self):
        super().setUp()
        self.src = os.path.join(self.tmp, "origen")
        self.home = os.path.join(self.tmp, "home")
        self.target = os.path.join(self.tmp, "destino")
        for path in (self.src, self.home, self.target):
            os.makedirs(path)
        shutil.copyfile(INSTALL, os.path.join(self.src, "install.ps1"))
        shutil.copyfile(os.path.join(ROOT, "install-manifest.json"), os.path.join(self.src, "install-manifest.json"))
        for rel in pr.managed_paths():
            dest = os.path.join(self.src, *rel.split("/"))
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            shutil.copyfile(os.path.join(ROOT, *rel.split("/")), dest)

    def dryrun(self):
        argv = uj.build_dryrun_argv(POWERSHELL, os.path.join(self.src, "install.ps1"), self.target)
        return uj.run_job(argv, uj.DRYRUN_TIMEOUT, uj.MAX_STREAM_BYTES, env=probe_env(self.home), cwd=self.tmp)

    def snaps(self):
        # El HOME temporal no entra: el propio PowerShell crea ahi AppData al arrancar (no es el instalador).
        return {name: snapshot(getattr(self, name)) for name in ("src", "target")}

    def test_case17_real_dryrun_writes_nothing(self):
        before = self.snaps()
        result = self.dryrun()
        self.assertEqual(result.code, 0, result.stdout + result.stderr)
        self.assertFalse(result.timed_out or result.truncated)
        rows = [l for l in result.stdout.splitlines() if l.startswith("NUEVO")]
        self.assertEqual(len(rows), len(pr.managed_paths()), result.stdout)
        self.assertEqual(self.snaps(), before)
        self.assertEqual(os.listdir(self.target), [])

    def write_config(self, text):
        with open(os.path.join(self.target, "synclayer-config.json"), "wb") as f:
            f.write(text.encode("ascii"))

    def test_case18_invalid_config_exits_1_with_its_message(self):
        self.write_config('{"level": 9}\n')
        before = self.snaps()
        result = self.dryrun()
        self.assertEqual(result.code, 1, result.stdout)
        self.assertIn("error", result.stderr.lower())
        self.assertIn("level debe ser un entero de 1 a 5", result.stderr)
        self.assertNotIn("NUEVO", result.stdout)
        self.assertEqual(self.snaps(), before)

    def test_case18_config_with_level_alias_and_plans_dir(self):
        self.write_config(json.dumps({"level": 3, "aliases": {nm.DEVELOPER: "mi-dev"}, "plans_dir": "docs/mis-planes"}))
        before = self.snaps()
        result = self.dryrun()
        self.assertEqual(result.code, 0, result.stdout + result.stderr)
        lines = result.stdout.splitlines()
        for prefix in ("Nivel:", "Alias:", "Planes:"):
            self.assertTrue(any(l.startswith(prefix) for l in lines), prefix + "\n" + result.stdout)
        self.assertEqual(self.snaps(), before)


class RealReport(TmpCase):
    def setUp(self):
        super().setUp()
        self.tree = us.Tree(self.tmp)
        self.project = os.path.join(self.tmp, "mi proyecto")
        os.makedirs(self.project)
        folder = us.folder_name_for(os.path.abspath(self.project))
        for i in range(2):
            self.tree.subagent(folder, "s1", "a%d" % i, [
                us.user("2026-03-05T10:00:00Z"),
                us.assistant("m%d" % i, "2026-03-05T10:00:%02dZ" % (i + 1)),
            ])
        self.home = os.path.join(self.tmp, "home")
        os.makedirs(self.home)

    def direct(self, kind, lang, window):
        cmd = [sys.executable, "-B", REPORT, kind, "--claude-dir", self.tree.claude_dir]
        if kind == "project":
            cmd += ["--project-dir", self.project]
        cmd += ["--stdout", "--lang", lang] + window
        proc = subprocess.run(cmd, cwd=self.tmp, env=probe_env(self.home), stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=300)
        return proc.returncode, proc.stdout, proc.stderr

    def test_case19_real_report_equals_the_direct_cli_and_writes_nothing(self):
        before = {"claude": snapshot(self.tree.claude_dir), "project": snapshot(self.project),
                  "home": snapshot(self.home)}
        for kind in ("project", "global"):
            for lang in ("es", "en"):
                with self.subTest(kind=kind, lang=lang):
                    argv = uj.build_report_argv(sys.executable, REPORT, kind, self.tree.claude_dir,
                                                self.project if kind == "project" else None, lang,
                                                "2026-03-01", "2026-03-31", False)
                    result = uj.run_job(argv, uj.REPORT_TIMEOUT, uj.MAX_STREAM_BYTES, env=probe_env(self.home),
                                        cwd=self.tmp)
                    code, out, err = self.direct(kind, lang, ["--since", "2026-03-01", "--until", "2026-03-31"])
                    self.assertEqual(code, 0, err)
                    self.assertEqual(result.code, 0, result.stderr)
                    self.assertEqual(result.stdout.encode("utf-8"), out)
                    self.assertEqual(result.stderr.encode("utf-8"), err)
                    self.assertTrue(result.stdout.startswith("<!-- synclayer-usage-report v1 -->"))
                    self.assertFalse(result.timed_out or result.truncated)
        self.assertEqual({"claude": snapshot(self.tree.claude_dir), "project": snapshot(self.project),
                          "home": snapshot(self.home)}, before)
        self.assertFalse(os.path.exists(os.path.join(self.project, ".synclayer")))

    def test_case19_all_time_window_is_passed_through(self):
        argv = uj.build_report_argv(sys.executable, REPORT, "global", self.tree.claude_dir, None, "en", None, None,
                                    True)
        result = uj.run_job(argv, uj.REPORT_TIMEOUT, uj.MAX_STREAM_BYTES, env=probe_env(self.home), cwd=self.tmp)
        code, out, err = self.direct("global", "en", ["--all"])
        self.assertEqual((result.code, code), (0, 0))
        self.assertEqual(result.stdout.encode("utf-8"), out)

    def test_case19_a_cli_error_comes_back_as_its_exit_code(self):
        missing = os.path.join(self.tmp, "no existe")
        argv = uj.build_report_argv(sys.executable, REPORT, "global", missing, None, "es", None, None, False)
        result = uj.run_job(argv, 120, MIB, env=probe_env(self.home), cwd=self.tmp)
        self.assertNotEqual(result.code, 0)
        self.assertFalse(os.path.exists(missing))


if __name__ == "__main__":
    unittest.main()
