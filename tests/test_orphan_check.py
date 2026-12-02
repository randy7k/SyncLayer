"""Pruebas de tools/orphan_check.py: avisa de procesos de espera huerfanos (until/while + sleep) y nunca mata
nada. Casi todas usan un listador falso; una lee la lista real de procesos (solo lectura, solo en Windows) y otra
parchea subprocess.run para fijar que solo se llama con la ruta fija. Solo biblioteca estandar."""

import io
import ntpath
import os
import subprocess
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import orphan_check as oc  # noqa: E402

LOOP = "bash -c 'until grep -q listo /tmp/log; do sleep 5; done'"
FIXED_PS = "C:\\Windows\\System32\\WindowsPowerShell\\v1.0\\powershell.exe"


def proc(pid, minutes, cmdline, name=None):
    r = {"pid": pid, "age_seconds": minutes * 60.0, "cmdline": cmdline}
    if name is not None:
        r["name"] = name
    return r


def run(procs, argv=()):
    out = io.StringIO()
    code = oc.main(list(argv), lister=lambda: procs, out=out, err=io.StringIO())
    return code, out.getvalue()


def run_err(procs, argv=()):
    out, err = io.StringIO(), io.StringIO()
    code = oc.main(list(argv), lister=lambda: procs, out=out, err=err)
    return code, out.getvalue(), err.getvalue()


class Detect(unittest.TestCase):
    def test_old_loop_reported_without_cmdline(self):
        code, out = run([proc(4242, 18 * 60, LOOP)])
        self.assertEqual(code, 0)
        self.assertIn("PID 4242", out)
        self.assertIn("18 h", out)
        self.assertIn("ejecutable bash", out)
        self.assertNotIn("grep", out)
        self.assertNotIn("/tmp/log", out)

    def test_exe_name_from_record_and_from_path(self):
        _, out = run([proc(1, 999, LOOP, name="bash.exe")])
        self.assertIn("ejecutable bash.exe", out)
        _, out = run([proc(2, 999, "C:\\Git\\bin\\bash.exe -c 'until x; do sleep 1; done'")])
        self.assertIn("ejecutable bash.exe.", out)
        _, out = run([proc(3, 999, '"/usr/bin/bash" -c "until x; do sleep 1; done"')])
        self.assertIn("ejecutable bash.", out)

    def test_secret_in_cmdline_not_on_stdout(self):
        _, out = run([proc(1, 999, "bash -c 'until curl -H token=SECRETO x; do sleep 1; done'")])
        self.assertNotIn("SECRETO", out)

    def test_show_cmdline_goes_to_stderr_cut_at_80(self):
        long = "bash -c 'while true; do sleep 1; done # " + "x" * 200 + "'"
        code, out, err = run_err([proc(7, 120, long)], ["--show-cmdline"])
        self.assertEqual(code, 0)
        self.assertNotIn("while true", out)
        self.assertIn("cmdline: " + long[:80], err)
        self.assertNotIn(long[:81], err)

    def test_show_cmdline_flattens_controls(self):
        _, out, err = run_err([proc(5, 999, "bash -c 'until x\ndo\tsleep 1\x07; done'")],
                              ["--show-cmdline"])
        self.assertEqual(len(err.strip().splitlines()), 1)
        self.assertNotIn("\x07", err)
        self.assertEqual(len(out.strip().splitlines()), 1)

    def test_young_loop_not_reported(self):
        self.assertEqual(run([proc(1, 59, LOOP)]), (0, ""))

    def test_min_age_option(self):
        self.assertEqual(run([proc(1, 10, LOOP)], ["--min-age", "5"])[1].count("PID"), 1)
        self.assertEqual(run([proc(1, 10, LOOP)], ["--min-age", "30"]), (0, ""))
        self.assertEqual(run([proc(1, 60, LOOP)])[1].count("PID"), 1)

    def test_no_loop_not_reported(self):
        procs = [proc(1, 999, "python server.py"), proc(2, 999, "sleep 30"),
                 proc(3, 999, "bash -c 'while read l; do echo $l; done'"),
                 proc(4, 999, "git log --until=2026-01-01")]
        self.assertEqual(run(procs), (0, ""))

    def test_powershell_loop(self):
        _, out = run([proc(9, 200, "powershell -Command while ($true) { Start-Sleep 5 }")])
        self.assertIn("PID 9,", out)

    def test_own_pid_skipped(self):
        self.assertEqual(run([proc(os.getpid(), 999, LOOP)]), (0, ""))

    def test_non_ascii_output_is_ascii(self):
        _, out, err = run_err([proc(5, 999, "bash -c 'until \xf1; do sleep 1; done'", name="\xf1x")],
                              ["--show-cmdline"])
        out.encode("ascii")
        err.encode("ascii")

    def test_bad_records_ignored(self):
        procs = [None, {}, {"pid": "x", "age_seconds": 1, "cmdline": LOOP},
                 {"pid": 3, "age_seconds": None, "cmdline": LOOP},
                 {"pid": 4, "age_seconds": 9999, "cmdline": None}, proc(8, 999, LOOP)]
        code, out = run(procs)
        self.assertEqual(code, 0)
        self.assertEqual(out.count("PID"), 1)
        self.assertIn("PID 8,", out)

    def test_never_kills(self):
        with mock.patch("os.kill") as k, mock.patch("subprocess.run") as r, \
                mock.patch("subprocess.Popen") as p:
            run([proc(4242, 999, LOOP)])
        k.assert_not_called()
        r.assert_not_called()
        p.assert_not_called()

    def test_default_lister_only_calls_fixed_listing_path(self):
        calls = []

        def fake_run(argv, **kw):
            calls.append((argv, kw))
            return mock.Mock(returncode=0, stdout="[]" if os.name == "nt" else "")

        with mock.patch("subprocess.run", side_effect=fake_run), \
                mock.patch("subprocess.Popen") as popen, mock.patch("os.kill") as kill, \
                mock.patch.object(oc, "powershell_path", return_value=FIXED_PS), \
                mock.patch.object(oc, "ps_path", return_value="/bin/ps"), \
                mock.patch.object(os, "getuid", create=True, return_value=1000):
            code = oc.main([], out=io.StringIO(), err=io.StringIO())
        self.assertEqual(code, 0)
        self.assertEqual(len(calls), 1)
        argv, kw = calls[0]
        self.assertEqual(argv[0], FIXED_PS if os.name == "nt" else "/bin/ps")
        self.assertIs(kw.get("shell", False), False)
        popen.assert_not_called()
        kill.assert_not_called()


class ExitZeroAlways(unittest.TestCase):
    def test_lister_raises(self):
        def boom():
            raise RuntimeError("x")
        self.assertEqual(oc.main([], lister=boom, out=io.StringIO()), 0)

    def test_lister_keyboard_interrupt(self):
        def boom():
            raise KeyboardInterrupt()
        self.assertEqual(oc.main([], lister=boom, out=io.StringIO()), 0)

    def test_lister_returns_garbage(self):
        for bad in (None, 5, "x"):
            self.assertEqual(oc.main([], lister=lambda b=bad: b, out=io.StringIO()), 0)

    def test_bad_arguments(self):
        for argv in (["--bogus"], ["--min-age", "abc"], ["--min-age", "-1"], ["--min-age"],
                     ["--show-cmdline=x"]):
            with self.subTest(argv=argv):
                out = io.StringIO()
                self.assertEqual(oc.main(argv, lister=lambda: [proc(8, 999, LOOP)], out=out), 0)
                self.assertEqual(out.getvalue(), "")

    def test_cli_process(self):
        r = subprocess.run([sys.executable, "-I", "-B", os.path.join(ROOT, "tools", "orphan_check.py"),
                            "--min-age", "999999"], capture_output=True, timeout=120)
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.stdout, b"")


class Listers(unittest.TestCase):
    def test_parse_etime(self):
        for text, secs in (("05:03", 303), ("01:05:03", 3903), ("2-01:05:03", 176703), ("7", None)):
            with self.subTest(text=text):
                self.assertEqual(oc.parse_etime(text), secs)

    def test_posix_lister_parses_ps_for_own_uid(self):
        ps = "  10 01:00:00 bash -c 'until x; do sleep 1; done'\n  11 05:00 python a.py\nbasura\n"
        fake = mock.Mock(returncode=0, stdout=ps)
        with mock.patch.object(oc, "ps_path", return_value="/bin/ps"), \
                mock.patch.object(os, "getuid", create=True, return_value=1234), \
                mock.patch("subprocess.run", return_value=fake) as r:
            got = oc.list_processes_posix()
        self.assertEqual(got[0], {"pid": 10, "age_seconds": 3600.0,
                                  "cmdline": "bash -c 'until x; do sleep 1; done'"})
        self.assertEqual(got[1]["pid"], 11)
        self.assertEqual(len(got), 2)
        args = r.call_args[0][0]
        self.assertEqual(args[:3], ["/bin/ps", "-u", "1234"])
        self.assertIs(r.call_args[1].get("shell", False), False)

    def test_posix_lister_without_ps_is_empty(self):
        with mock.patch.object(oc, "ps_path", return_value=None), \
                mock.patch("subprocess.run") as r:
            self.assertEqual(oc.list_processes_posix(), [])
        r.assert_not_called()

    def test_ps_path_prefers_bin_then_usr_bin_never_path(self):
        self.assertEqual(oc.ps_path(isfile=lambda p: True), "/bin/ps")
        self.assertEqual(oc.ps_path(isfile=lambda p: p == "/usr/bin/ps"), "/usr/bin/ps")
        self.assertIsNone(oc.ps_path(isfile=lambda p: False))

    def test_powershell_path_validates_system_root(self):
        ok = oc.powershell_path({"SystemRoot": "C:\\Windows"}, isfile=lambda p: True)
        self.assertEqual(ok.lower(), FIXED_PS.lower())
        self.assertIsNone(oc.powershell_path({"SystemRoot": "C:\\Windows"}, isfile=lambda p: False))
        for bad in (None, "", "Windows", "C:/Windows", "C:\\..\\x", "\\\\srv\\share", "\\\\?\\C:\\Windows",
                    "C:\\Win%x%", "C:\\a:b", "C:\\Windows\\..", "relativo\\x"):
            with self.subTest(bad=bad):
                env = {} if bad is None else {"SystemRoot": bad}
                self.assertIsNone(oc.powershell_path(env, isfile=lambda p: True))

    def test_windows_lister_parses_json_and_drops_bad_record(self):
        js = ('[{"ProcessId": 5, "AgeSeconds": 4000, "CommandLine": "x", "Name": "n.exe"},'
              '{"ProcessId": 6}]')
        fake = mock.Mock(returncode=0, stdout=js)
        with mock.patch.object(oc, "powershell_path", return_value=FIXED_PS), \
                mock.patch("subprocess.run", return_value=fake) as r:
            got = oc.list_processes_windows()
        self.assertEqual(r.call_args[0][0][0], FIXED_PS)
        self.assertIs(r.call_args[1].get("shell", False), False)
        self.assertEqual(len(got), 1)
        self.assertEqual(got[0], {"pid": 5, "age_seconds": 4000.0, "cmdline": "x", "name": "n.exe"})

    def test_windows_lister_single_object(self):
        fake = mock.Mock(returncode=0, stdout='{"ProcessId": 5, "AgeSeconds": 1, "CommandLine": "y"}')
        with mock.patch.object(oc, "powershell_path", return_value=FIXED_PS), \
                mock.patch("subprocess.run", return_value=fake):
            got = oc.list_processes_windows()
        self.assertEqual(len(got), 1)
        self.assertEqual(got[0]["pid"], 5)

    def test_windows_lister_invalid_system_root_does_not_run(self):
        with mock.patch.dict(os.environ, {"SystemRoot": "\\\\srv\\share"}), \
                mock.patch("subprocess.run") as r:
            self.assertEqual(oc.list_processes_windows() if os.name == "nt" else [], [])
        r.assert_not_called()

    def test_lister_failure_gives_empty(self):
        with mock.patch.object(oc, "powershell_path", return_value=FIXED_PS), \
                mock.patch.object(oc, "ps_path", return_value="/bin/ps"), \
                mock.patch.object(os, "getuid", create=True, return_value=1):
            with mock.patch("subprocess.run", side_effect=OSError("x")):
                self.assertEqual(oc.list_processes_windows(), [])
                self.assertEqual(oc.list_processes_posix(), [])
            with mock.patch("subprocess.run", return_value=mock.Mock(returncode=1, stdout="")):
                self.assertEqual(oc.list_processes_windows(), [])

    @unittest.skipUnless(os.name == "nt", "el listador real de Windows solo corre en Windows")
    def test_real_windows_lister_returns_own_process(self):
        got = oc.list_processes_windows()
        self.assertGreaterEqual(len(got), 1)
        mine = [r for r in got if r["pid"] == os.getpid()]
        self.assertEqual(len(mine), 1)
        self.assertGreaterEqual(mine[0]["age_seconds"], 0)
        self.assertIsInstance(mine[0]["cmdline"], str)
        self.assertTrue(mine[0]["name"])
        # de punta a punta con datos reales: el proceso padre, con un bucle de espera inyectado, se avisa
        real = [dict(r, cmdline=r["cmdline"] + " until sleep") if r["pid"] == os.getppid() else r
                for r in got]
        out = io.StringIO()
        self.assertEqual(oc.main(["--min-age", "0"], lister=lambda: real, out=out, err=io.StringIO()), 0)
        self.assertIn("PID %d," % os.getppid(), out.getvalue())


class AsciiSource(unittest.TestCase):
    def test_ascii(self):
        with open(os.path.join(ROOT, "tools", "orphan_check.py"), "rb") as f:
            f.read().decode("ascii")


if __name__ == "__main__":
    unittest.main()
