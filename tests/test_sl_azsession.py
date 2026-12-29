"""Pruebas de c42: error fijo sin sesion de Azure CLI (tools/sl_aztoken.py). Sin red, sin Azure CLI real.

La salida de az se simula con un ejecutor inyectado o con un `az.cmd` falso propio en una carpeta temporal. Cada
corrida genera un texto marcador unico que NUNCA debe aparecer en un mensaje, repr, args ni contexto de excepcion."""
import os
import secrets
import shutil
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import test_sl_aztoken as tt  # noqa: E402
import sl_msauth  # noqa: E402

az = tt.az
NT = tt.NT
SESSION_TEXT = b"ERROR: Please run 'az login' to setup account.\n"


def mark():
    return "SESSMARK" + secrets.token_hex(8)


def stderr_with(marker, text=SESSION_TEXT):
    return marker.encode() + b"\n" + text


def failing(stderr, code=1, stdout=b"", mod=None):
    return (mod or az).Result(code, stdout, stderr, False, False)


def outcome(res, mod=None, runner=None, **kw):
    mod = mod or az
    runner = runner or tt.FakeRunner(res)
    try:
        mod.get_checked_token(tt.AZ_PATH, tt.TENANT, environ=az._read_env(), runner=runner, **kw)
    except mod.AzTokenError as e:
        return e, runner
    return None, runner


def texts_of(exc):
    out = [str(exc), repr(exc), repr(exc.args), exc.reason]
    ctx = exc
    while ctx is not None:
        out.append(repr(ctx.args))
        ctx = ctx.__context__ or ctx.__cause__
    return " ".join(out)


class NoSession(unittest.TestCase):
    """Criterio 1: sin sesion, mensaje fijo propio y ningun texto de la salida de az."""

    def test_message_is_fixed_and_has_no_az_text(self):
        m = mark()
        exc, runner = outcome(failing(stderr_with(m)))
        self.assertEqual(exc.reason, "no_session")
        self.assertEqual(str(exc), az.MESSAGES["no_session"])
        self.assertEqual(len(runner.calls), 1)
        blob = texts_of(exc)
        self.assertNotIn(m, blob)
        self.assertNotIn("az login", blob.lower())
        self.assertIn("usuario", str(exc))

    def test_the_message_does_not_name_a_command(self):
        text = az.MESSAGES["no_session"].lower()
        for word in ("login", "az ", "run", "ejecuta"):
            self.assertNotIn(word, text)

    def test_markers_and_case(self):
        for marker in az.SESSION_MARKERS:
            for variant in (marker, marker.upper()):
                with self.subTest(variant):
                    exc, _ = outcome(failing(b"x " + variant.encode() + b" y"))
                    self.assertEqual(exc.reason, "no_session")

    def test_stdout_with_a_token_on_failure_is_not_forwarded(self):
        token = tt.fresh_token()
        exc, _ = outcome(failing(SESSION_TEXT, stdout=tt.az_json(token)))
        self.assertEqual(exc.reason, "no_session")
        self.assertNotIn(token, texts_of(exc))

    def test_real_az_without_session(self):
        m = mark()
        fake = real_az_stderr(self, stderr_with(m))
        try:
            az.get_checked_token(fake, tt.TENANT, environ=az._read_env())
        except az.AzTokenError as e:
            self.assertEqual(e.reason, "no_session")
            self.assertNotIn(m, texts_of(e))
        else:
            self.fail("debio fallar")

    def test_run_keeps_stderr_for_classification_and_hides_repr(self):
        m = mark()
        fake = real_az_stderr(self, stderr_with(m))
        res = az._run(az._plan(fake, az._read_env(), os.name)[0], 30, az.MAX_OUTPUT)
        self.assertEqual(res.code, 1)
        self.assertIn(m.encode(), res.stderr)
        self.assertNotIn(m, repr(res))


def real_az_stderr(test, stderr, code=1):
    """az.cmd falso que solo escribe `stderr` por la salida de error y sale con `code`. Devuelve su ruta."""
    for base in tt._base_dirs():
        try:
            d = tempfile.mkdtemp(prefix="sl-azsess-", dir=base)
        except OSError:
            continue
        test.addCleanup(shutil.rmtree, d, True)
        with open(os.path.join(d, "err.txt"), "wb") as f:
            f.write(stderr)
        path = os.path.join(d, "az.cmd" if NT else "az")
        if NT:
            body = '@echo off\r\ntype "%~dp0err.txt" 1>&2\r\nexit /b ' + str(code) + "\r\n"
        else:
            body = '#!/bin/sh\ncat "$(dirname "$0")/err.txt" >&2\nexit ' + str(code) + "\n"
        with open(path, "w", encoding="ascii", newline="") as f:
            f.write(body)
        if not NT:
            os.chmod(path, 0o755)
        if not az._az_problem(path, NT):
            return path
    test.fail("ninguna carpeta base sirve como ruta de az falso")


class NotRecognized(unittest.TestCase):
    """Criterio 3: lo no reconocido o ambiguo da el mensaje general, nunca el de sesion ausente."""

    def reason(self, stderr, code=1, **kw):
        exc, _ = outcome(failing(stderr, code), **kw)
        return exc.reason

    def test_other_outputs_give_exit_code(self):
        m = mark().encode()
        cases = {
            "empty": b"",
            "other text": m + b" boom",
            "no utf8": SESSION_TEXT + b"\xff",
            "contradictory network": SESSION_TEXT + b" ConnectionError: Max retries exceeded",
            "contradictory proxy": b"ProxyError " + SESSION_TEXT,
            "contradictory tls": b"SSLError certificate " + SESSION_TEXT,
            "partial marker": b"please run 'az",
            "split marker": b"please run 'az" + b"\n" + b" login'",
        }
        for name, data in cases.items():
            with self.subTest(name):
                self.assertEqual(self.reason(data), "exit_code")

    def test_not_bytes_stderr(self):
        for bad in (None, SESSION_TEXT.decode(), 5):
            with self.subTest(repr(bad)):
                self.assertEqual(self.reason(bad), "exit_code")

    def test_oversize_stderr_is_not_classified(self):
        big = SESSION_TEXT + b" " * 300
        self.assertEqual(self.reason(big, max_bytes=100), "exit_code")
        self.assertEqual(self.reason(big, max_bytes=az.MAX_OUTPUT), "no_session")

    def test_only_nonzero_exit_classifies(self):
        # codigo 0 con el texto en stderr y sin token: no es sesion ausente (forma incorrecta)
        exc, _ = outcome(az.Result(0, b"", SESSION_TEXT, False, False))
        self.assertEqual(exc.reason, "shape")
        exc, _ = outcome(az.Result(None, b"", SESSION_TEXT, False, False))
        self.assertEqual(exc.reason, "exit_code")

    def test_aadsts_code_must_not_be_followed_by_a_digit(self):
        for data in (b"AADSTS700431", b"AADSTS7000821", b"AADSTS500731 x", b"AADSTS700082" + b"9"):
            with self.subTest(data):
                self.assertEqual(self.reason(data), "exit_code")
        for data in (b"AADSTS700082", b"AADSTS700082.", b"x AADSTS50173: y"):
            with self.subTest(data):
                self.assertEqual(self.reason(data), "no_session")

    def test_more_network_markers_contradict(self):
        for extra in (b"Connection aborted", b"Connection refused", b"Temporary failure in name resolution"):
            with self.subTest(extra):
                self.assertEqual(self.reason(SESSION_TEXT + extra), "exit_code")

    def test_timeout_and_truncation_win(self):
        exc, _ = outcome(az.Result(1, b"", SESSION_TEXT, True, False))
        self.assertEqual(exc.reason, "timeout")
        exc, _ = outcome(az.Result(1, b"", SESSION_TEXT, False, True))
        self.assertEqual(exc.reason, "too_big")

    def test_real_az_unrecognized_failure(self):
        m = mark()
        fake = real_az_stderr(self, b"ERROR: " + m.encode())
        try:
            az.get_checked_token(fake, tt.TENANT, environ=az._read_env())
        except az.AzTokenError as e:
            self.assertEqual(e.reason, "exit_code")
            self.assertNotIn(m, texts_of(e))
        else:
            self.fail("debio fallar")


class Audited(unittest.TestCase):
    """Criterio 2: az se lanza una vez, nunca `login`, y no se inicia el flujo de codigo de dispositivo."""

    def run_real(self, control=False):
        fake = real_az_stderr(self, SESSION_TEXT)
        boom = mock.Mock(side_effect=AssertionError("flujo de dispositivo"))
        with mock.patch.object(sl_msauth, "start_login", boom), mock.patch.object(sl_msauth, "poll_login", boom):
            _, exc, st = tt.observe(lambda: az.get_checked_token(fake, tt.TENANT, environ=az._read_env()))
        self.assertEqual(boom.call_count, 0)
        return exc, st

    def test_one_launch_no_login_no_network(self):
        exc, st = self.run_real()
        self.assertIsInstance(exc, az.AzTokenError)
        self.assertEqual(exc.reason, "no_session")
        self.assertEqual(len(st["procs"]), 1)
        event, args = st["procs"][0]
        self.assertEqual(event, "subprocess.Popen")
        self.assertNotIn("login", repr(args).lower())
        self.assertEqual(st["net"], [])

    def test_the_launch_arguments_are_the_closed_constant(self):
        self.assertEqual(az.AZ_ARGS, ("account", "get-access-token", "--resource", az.RESOURCE, "--output", "json"))
        self.assertNotIn("login", " ".join(az.AZ_ARGS))
        exc, runner = outcome(failing(SESSION_TEXT))
        self.assertEqual(len(runner.calls), 1)
        self.assertNotIn("login", repr(runner.calls[0][0]).lower())

    def test_positive_control_sees_a_process(self):
        import subprocess
        _, _, st = tt.observe(lambda: subprocess.run([sys.executable, "-I", "-c", "pass"], stdin=subprocess.DEVNULL,
                                                      timeout=60))
        self.assertTrue(st["procs"])


class Mutants(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="sl-azsess-mut-")
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def load(self, *pairs):
        return tt.load(tt.mutate(*pairs), self.tmp)

    def reason(self, mod, res, **kw):
        exc, _ = outcome(res, mod=mod, **kw)
        return exc.reason

    def scenarios(self, mod):
        """(sesion ausente reconocida, no reconocida, contradictoria, enorme con tope chico)."""
        r = mod.Result
        return (self.reason(mod, r(1, b"", SESSION_TEXT, False, False)),
                self.reason(mod, r(1, b"", b"otro error", False, False)),
                self.reason(mod, r(1, b"", SESSION_TEXT + b" ConnectionError", False, False)),
                self.reason(mod, r(1, b"", SESSION_TEXT + b" " * 300, False, False), max_bytes=100))

    def test_baseline(self):
        self.assertEqual(self.scenarios(self.load()), ("no_session", "exit_code", "exit_code", "exit_code"))

    def test_always_session(self):
        mod = self.load(("    if found and not other:\n", "    if True:\n"))
        self.assertEqual(self.scenarios(mod)[1], "no_session")

    def test_never_session(self):
        mod = self.load(("    if found and not other:\n", "    if False:\n"))
        self.assertEqual(self.scenarios(mod)[0], "exit_code")

    def test_ignores_contradictory_markers(self):
        mod = self.load(("    if found and not other:\n", "    if found:\n"))
        self.assertEqual(self.scenarios(mod)[2], "no_session")

    def test_code_none_classified_by_text(self):
        mod = self.load(("    if res.code is None:\n        return \"exit_code\"\n    if type(res.code) is int and res.code != 0:\n",
                          "    if res.code != 0:\n"))
        r = mod.Result(None, b"", SESSION_TEXT, False, False)
        self.assertEqual(self.reason(mod, r), "no_session")
        self.assertEqual(self.reason(az, az.Result(None, b"", SESSION_TEXT, False, False)), "exit_code")

    def test_aadsts_prefix_without_digit_guard(self):
        mod = self.load(('m + r"(?![0-9])"', 'm'))
        r = mod.Result(1, b"", b"AADSTS700431", False, False)
        self.assertEqual(self.reason(mod, r), "no_session")
        self.assertEqual(self.reason(az, az.Result(1, b"", b"AADSTS700431", False, False)), "exit_code")

    def test_no_cap_on_stderr(self):
        mod = self.load((" or len(stderr) > max_bytes:", ":"))
        self.assertEqual(self.scenarios(mod)[3], "no_session")

    def test_forwards_az_text(self):
        mod = self.load(("    text = None\n    if found and not other:\n        return \"no_session\"\n",
                         "    if found and not other:\n        e = AzTokenError(\"no_session\")\n"
                         "        e.args = (text,)\n        raise e\n"))
        m = mark()
        exc, _ = outcome(failing(stderr_with(m), mod=mod), mod=mod)
        self.assertIn(m.lower(), texts_of(exc).lower())
        exc, _ = outcome(failing(stderr_with(m)))
        self.assertNotIn(m, texts_of(exc))

    def test_retries(self):
        mod = self.load(("            reason = _result_problem(res, max_bytes)\n        if reason is None:\n            ok, obj",
                         "            reason = _result_problem(res, max_bytes)\n            if reason == 'no_session':\n"
                         "                res = _launch(runner or _run, launch, timeout, max_bytes)\n"
                         "        if reason is None:\n            ok, obj"))
        _, runner = outcome(failing(SESSION_TEXT, mod=mod), mod=mod)
        self.assertEqual(len(runner.calls), 2)
        _, runner = outcome(failing(SESSION_TEXT))
        self.assertEqual(len(runner.calls), 1)

    def test_login_in_arguments(self):
        mod = self.load(('AZ_ARGS = ("account",', 'AZ_ARGS = ("login", "account",'))
        _, runner = outcome(failing(SESSION_TEXT, mod=mod), mod=mod)
        self.assertIn("login", repr(runner.calls[0][0]))
        _, runner = outcome(failing(SESSION_TEXT))
        self.assertNotIn("login", repr(runner.calls[0][0]))

    def test_run_drops_stderr(self):
        mod = self.load(("                stderr = b\"\".join(readers[1].parts)\n", ""))
        fake = real_az_stderr(self, SESSION_TEXT)
        res = mod._run(mod._plan(fake, mod._read_env(), os.name)[0], 30, mod.MAX_OUTPUT)
        self.assertEqual(res.stderr, b"")
        res = az._run(az._plan(fake, az._read_env(), os.name)[0], 30, az.MAX_OUTPUT)
        self.assertIn(b"az login", res.stderr)


class Static(unittest.TestCase):
    def test_source_is_clean(self):
        self.assertEqual(tt.static_problems(tt.source()), [])

    def test_constants_are_closed_ascii_lowercase(self):
        for group in (az.SESSION_MARKERS, az.OTHER_MARKERS):
            self.assertTrue(group)
            for item in group:
                self.assertEqual(item, item.lower())
                item.encode("ascii")
        self.assertFalse(set(az.SESSION_MARKERS) & set(az.OTHER_MARKERS))
        self.assertEqual(set(az.REASONS), set(az.MESSAGES))
        self.assertIn("no_session", az.REASONS)

    def test_one_popen_only(self):
        self.assertEqual(tt.source().count("subprocess.Popen("), 1)

    def test_module_does_not_use_the_device_flow(self):
        text = tt.source()
        for name in ("start_login", "poll_login", "login.microsoftonline"):
            self.assertNotIn(name, text.split('"""', 2)[2])


if __name__ == "__main__":
    unittest.main()
