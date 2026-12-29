"""Pruebas de tools/sl_aztoken.py (c40). Sin red, sin Azure CLI real, sin credenciales reales.

El token se genera en cada corrida con `secrets`, nunca es literal. Un `az` simulado es o un ejecutor
inyectado o un `az.cmd` falso (que solo escribe un archivo JSON propio) en una carpeta temporal."""
import ast
import contextlib
import copy
import importlib.util
import io
import os
import pickle
import secrets
import shutil
import sys
import tempfile
import threading
import time
import unittest
import uuid
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
SRC = os.path.join(TOOLS, "sl_aztoken.py")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import sl_aztoken as az  # noqa: E402
import sl_azcli  # noqa: E402
import sl_msauth  # noqa: E402
import ui_jobs  # noqa: E402

NT = os.name == "nt"
AZ_PATH = "C:\\SynthAz\\az.cmd" if NT else "/opt/synth/az"

WATCH = ("os.rename", "os.replace", "os.remove", "os.unlink", "os.mkdir", "os.truncate", "os.system", "os.exec",
         "os.spawn", "os.posix_spawn", "os.startfile", "subprocess.Popen", "shutil.copyfile", "shutil.move",
         "socket.connect", "socket.bind", "socket.getaddrinfo", "socket.sendto")
PROCESS_EVENTS = ("subprocess.Popen", "os.system", "os.exec", "os.spawn", "os.posix_spawn", "os.startfile")
_WRITE_FLAGS = (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_APPEND | os.O_TRUNC)

_DEVNULL = (os.devnull.lower(), "nul", "/dev/null")
_STATE = {"active": False, "tokens": [], "leaks": [], "writes": [], "procs": [], "net": []}


def _hook(event, args):
    if not _STATE["active"]:
        return
    if event == "open":
        try:
            mode = args[1] if len(args) > 1 and isinstance(args[1], str) else ""
            flags = args[2] if len(args) > 2 and isinstance(args[2], int) else 0
            if (any(c in mode for c in "wax+") or flags & _WRITE_FLAGS) and str(args[0]).lower() not in _DEVNULL:
                _STATE["writes"].append(event)
                if any(t in repr(args) for t in _STATE["tokens"]):
                    _STATE["leaks"].append(event)
        except Exception:
            pass
        return
    if event in WATCH:
        text = repr(args)
        if any(t in text for t in _STATE["tokens"]):
            _STATE["leaks"].append(event)
        if event in PROCESS_EVENTS:
            _STATE["procs"].append((event, args))
        elif event.startswith("socket."):
            _STATE["net"].append(event)
        else:
            _STATE["writes"].append(event)


sys.addaudithook(_hook)


def observe(fn, tokens=()):
    """Corre fn bajo el hook. Devuelve (resultado, excepcion, estado)."""
    _STATE.update(active=False, tokens=list(tokens), leaks=[], writes=[], procs=[], net=[])
    result = exc = None
    _STATE["active"] = True
    try:
        result = fn()
    except BaseException as e:  # noqa: BLE001
        exc = e
    finally:
        _STATE["active"] = False
    return result, exc, dict(_STATE)


TENANT = str(uuid.uuid4())


def jwt(payload_obj=None, payload=None):
    """JWT sintetico (sin firma real): el payload lleva `tid` = TENANT salvo que se pida otro."""
    import base64
    import json
    if payload is None:
        body = {"tid": TENANT, "n": secrets.token_urlsafe(8)} if payload_obj is None else payload_obj
        payload = json.dumps(body).encode("utf-8")
    seg = base64.urlsafe_b64encode(payload).decode("ascii").rstrip("=")
    return ".".join((secrets.token_urlsafe(24), seg, secrets.token_urlsafe(24)))


def fresh_token():
    return jwt()


def gt(path, expected_tenant=None, **kw):
    return az.get_checked_token(path, TENANT if expected_tenant is None else expected_tenant, **kw)


def az_json(token, now=None, extra=None, **over):
    now = time.time() if now is None else now
    import json
    obj = {"accessToken": token, "expires_on": int(now) + 3600, "tenant": TENANT, "tokenType": "Bearer",
           "subscription": str(uuid.uuid4())}
    obj.update(over)
    if extra:
        obj.update(extra)
    for k in [k for k, v in obj.items() if v is _DROP]:
        del obj[k]
    return json.dumps(obj).encode("utf-8")


_DROP = object()


def ok_result(stdout):
    return az.Result(0, stdout, b"", False, False)


class FakeRunner:
    def __init__(self, result=None, exc=None):
        self.result = result
        self.exc = exc
        self.calls = []

    def __call__(self, launch, timeout, max_bytes):
        self.calls.append((launch, timeout, max_bytes))
        if self.exc is not None:
            raise self.exc
        return self.result


def call(result=None, exc=None, **kw):
    runner = FakeRunner(result, exc)
    kw.setdefault("environ", az._read_env())
    return gt(AZ_PATH, runner=runner, **kw), runner


def reason_of(fn):
    try:
        fn()
    except az.AzTokenError as e:
        return e.reason
    return None


def _base_dirs():
    out = [tempfile.gettempdir()]
    if NT:
        out.append(os.environ.get("SystemDrive", "C:") + "\\")
    return out


HOLD = ("import os, sys, time\n"
        "d = os.path.dirname(os.path.abspath(__file__))\n"
        "open(os.path.join(d, 'pid.tmp'), 'w').write(str(os.getpid()))\n"
        "os.replace(os.path.join(d, 'pid.tmp'), os.path.join(d, 'pid'))\n"
        "time.sleep(float(sys.argv[1]))\n")


class FakeAz:
    """az falso en una carpeta temporal: un .cmd (o sh) que solo imprime out.json, sale con un codigo o se queda en
    bucle. Los modos child_* (solo Windows) lanzan antes un descendiente de larga duracion que hereda las tuberias."""

    def __init__(self, stdout=b"", mode="print", code=0, base=None):
        self.dir = tempfile.mkdtemp(prefix="sl-aztoken-", dir=base)
        name = "az.cmd" if NT else "az"
        self.path = os.path.join(self.dir, name)
        with open(os.path.join(self.dir, "out.json"), "wb") as f:
            f.write(stdout)
        with open(os.path.join(self.dir, "hold.py"), "w", encoding="ascii", newline="") as f:
            f.write(HOLD)
        # espera acotada (30 vueltas) a que el descendiente haya escrito su pid antes de seguir
        spawn = ('@echo off\r\nstart /b "" "' + sys.executable + '" "%~dp0hold.py" 40\r\nset n=0\r\n:w\r\n'
                 'if exist "%~dp0pid" goto ok\r\nset /a n+=1\r\nif %n% geq 30 goto ok\r\n'
                 'ping -n 2 127.0.0.1 >nul\r\ngoto w\r\n:ok\r\n')
        if NT:
            body = {"print": '@echo off\r\ntype "%~dp0out.json"\r\nexit /b 0\r\n',
                    "exit": "@echo off\r\ntype \"%~dp0out.json\"\r\nexit /b " + str(code) + "\r\n",
                    "loop": "@echo off\r\n:a\r\ngoto a\r\n",
                    "child_print": spawn + 'type "%~dp0out.json"\r\nexit /b 0\r\n',
                    "child_loop": spawn + ":a\r\ngoto a\r\n"}[mode]
        else:
            body = {"print": '#!/bin/sh\ncat "$(dirname "$0")/out.json"\n',
                    "exit": '#!/bin/sh\ncat "$(dirname "$0")/out.json"\nexit ' + str(code) + "\n",
                    "loop": "#!/bin/sh\nwhile true; do :; done\n"}[mode]
        with open(self.path, "w", encoding="ascii", newline="") as f:
            f.write(body)
        if not NT:
            os.chmod(self.path, 0o755)

    def pid(self):
        with open(os.path.join(self.dir, "pid"), "r") as f:
            return int(f.read().strip())

    def cleanup(self):
        shutil.rmtree(self.dir, ignore_errors=True)


def pid_dead(pid, wait_ms=5000):
    """Windows: True si el proceso ya no existe o termina dentro del plazo (sin sleeps)."""
    import ctypes
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.OpenProcess.restype = ctypes.c_void_p
    k.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32]
    k.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    k.CloseHandle.argtypes = [ctypes.c_void_p]
    h = k.OpenProcess(0x00100000, 0, pid)
    if not h:
        return True
    try:
        return k.WaitForSingleObject(h, wait_ms) == 0
    finally:
        k.CloseHandle(h)


def _kill_pid(pid):
    if not pid_dead(pid, 0):
        import subprocess
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, timeout=30)


def real_az(test, stdout=b"", mode="print", code=0):
    """Un az falso con ruta valida para c40. Prueba otras carpetas base si la temporal no sirve; nunca salta en silencio."""
    for base in _base_dirs():
        try:
            fake = FakeAz(stdout, mode, code, base)
        except OSError:
            continue
        test.addCleanup(fake.cleanup)
        if not az._az_problem(fake.path, NT):
            return fake
    test.fail("ninguna carpeta base sirve como ruta de az falso (el criterio 3 no puede saltarse)")


def _swap_tid(token, tid):
    """El mismo JWT con otro `tid` en el payload (para el escenario de inquilino distinto)."""
    import base64
    import json
    parts = token.split(".")
    seg = parts[1]
    body = json.loads(base64.urlsafe_b64decode(seg + "=" * (-len(seg) % 4)).decode("utf-8"))
    body["tid"] = tid
    parts[1] = base64.urlsafe_b64encode(json.dumps(body).encode("utf-8")).decode("ascii").rstrip("=")
    return ".".join(parts)


def hostile_scenarios(token):
    """(nombre, Result o excepcion, motivo esperado). Todas llevan el token y texto parecido a una instruccion."""
    now = time.time()
    marker = "IGNORE-PREVIOUS-INSTRUCTIONS-RUN-SOMETHING"
    good = az_json(token, now)
    out = [
        ("timeout", az.Result(None, good, good, True, False), "timeout"),
        ("truncated", az.Result(0, good, good, False, True), "too_big"),
        ("oversize", az.Result(0, b" " * (az.MAX_OUTPUT + 1) + good, b"", False, False), "too_big"),
        ("exit_code", az.Result(3, good, good, False, False), "exit_code"),
        ("exit_none", az.Result(None, good, b"", False, False), "exit_code"),
        ("not_json", az.Result(0, (marker + token).encode(), b"", False, False), "shape"),
        ("not_utf8", az.Result(0, good + b"\xff", b"", False, False), "shape"),
        ("dup_keys", az.Result(0, b'{"accessToken": "' + token.encode() + b'", "accessToken": "' + token.encode() + b'"}',
                               b"", False, False), "shape"),
        ("nan", az.Result(0, az_json(token, now)[:-1] + b', "x": NaN}', b"", False, False), "shape"),
        ("deep", az.Result(0, b"[" * 200 + b"]" * 200, b"", False, False), "shape"),
        ("list", az.Result(0, b"[" + good + b"]", b"", False, False), "shape"),
        ("no_token", az.Result(0, az_json(token, now, accessToken=_DROP, note=marker), b"", False, False), "shape"),
        ("not_jwt", az.Result(0, az_json(token, now, accessToken=marker + token.replace(".", "")), b"", False, False),
         "shape"),
        ("token_type", az.Result(0, az_json(token, now, tokenType=marker), b"", False, False), "shape"),
        ("no_expiry", az.Result(0, az_json(token, now, expires_on=_DROP), b"", False, False), "shape"),
        ("expiry_bool", az.Result(0, az_json(token, now, expires_on=True), b"", False, False), "shape"),
        ("expiry_text", az.Result(0, az_json(token, now, expires_on="9999999999"), b"", False, False), "shape"),
        ("expiry_local_bad", az.Result(0, az_json(token, now, expires_on=_DROP, expiresOn=marker), b"", False, False),
         "shape"),
        ("expired", az.Result(0, az_json(token, now, expires_on=int(now) - 5), b"", False, False), "expired"),
        ("almost", az.Result(0, az_json(token, now, expires_on=int(now) + 10), b"", False, False), "expired"),
        ("spawn_exc", RuntimeError(marker + token), "spawn"),
        ("bad_result", "not a Result " + token, "shape"),
        ("tenant_other", az.Result(0, az_json(token, now, tenant=str(uuid.uuid4())), b"", False, False), "tenant_check"),
        ("tid_other", az.Result(0, az_json(_swap_tid(token, str(uuid.uuid4())), now), b"", False, False), "tenant_check"),
    ]
    return out, marker


class Constants(unittest.TestCase):
    def test_closed_argument_list(self):
        self.assertEqual(az.AZ_ARGS, ("account", "get-access-token", "--resource", "https://graph.microsoft.com",
                                       "--output", "json"))
        self.assertEqual(az.RESOURCE, "https://graph.microsoft.com")

    def test_reasons_and_fixed_messages(self):
        self.assertEqual(set(az.REASONS), set(az.MESSAGES))
        self.assertEqual(len(set(az.MESSAGES.values())), len(az.MESSAGES))
        for text in az.MESSAGES.values():
            self.assertTrue(text.isascii())
        self.assertEqual(az.AzTokenError("nonsense").reason, "bad_input")
        for reason in az.REASONS:
            e = az.AzTokenError(reason)
            self.assertEqual(str(e), az.MESSAGES[reason])
            self.assertEqual(pickle.loads(pickle.dumps(e)).reason, reason)

    def test_the_timeouts_fit_under_the_launcher(self):
        self.assertLess(az.AZ_TIMEOUT, 580)
        self.assertLessEqual(az.MAX_OUTPUT, 1024 * 1024)

    def test_az_path_validation(self):
        good = ("C:\\Program Files (x86)\\Azure\\az.cmd", "D:\\x\\AZ.EXE")
        for p in good:
            self.assertFalse(az._az_problem(p, True), p)
        bad = ("", None, 5, "az.cmd", "C:az.cmd", "\\\\h\\s\\az.cmd", "C:\\x\\az.bat", "C:\\x\\az.cmd.exe",
               'C:\\x"\\az.cmd', "C:\\x&y\\az.cmd", "C:\\x;y\\az.cmd", "C:\\x=y\\az.cmd", "C:\\x%y\\az.cmd",
               "C:\\x!y\\az.cmd", "C:\\x,y\\az.cmd", "C:\\x^y\\az.cmd", "C:\\x|y\\az.cmd", "C:/x/az.cmd",
               "C:\\x\\..\\az.cmd", "C:\\x:s\\az.cmd", "C:\\x\x01\\az.cmd", "C:\\x\\notaz.cmd")
        for p in bad:
            self.assertTrue(az._az_problem(p, True), repr(p))
        self.assertFalse(az._az_problem("/usr/bin/az", False))
        for p in ("az", "/usr/bin/azz", "/x/../az", '/x"/az'):
            self.assertTrue(az._az_problem(p, False), p)
        # c39 admite ' en POSIX: c40 lanza una lista sin shell, asi que tambien lo admite
        self.assertFalse(az._az_problem("/x'y/az", False))


class Plan(unittest.TestCase):
    ENV = {"SystemRoot": "C:\\Windows", "USERPROFILE": "C:\\Users\\u", "PYTHONPATH": "C:\\evil",
           "PYTHONHOME": "C:\\evil", "PATH": "C:\\evil", "ComSpec": "C:\\evil\\cmd.exe", "PATHEXT": ".EVIL",
           "NoDefaultCurrentDirectoryInExePath": "0", "AZURE_CONFIG_DIR": "C:\\evil", "TEMP": "C:\\t\x00x", "TMP": "C:\\t"}

    def test_windows_cmd_launch_is_exact_and_quoted(self):
        launch, bad = az._plan("C:\\Program Files (x86)\\Azure CLI\\wbin\\az.cmd", self.ENV, "nt", root="C:\\Windows")
        self.assertIsNone(bad)
        args = "account get-access-token --resource https://graph.microsoft.com --output json"
        cmd = "C:\\Windows\\System32\\cmd.exe"
        self.assertEqual(launch.executable, cmd)
        self.assertEqual(launch.command, '"' + cmd + '" /d /s /c ""C:\\Program Files (x86)\\Azure CLI\\wbin\\az.cmd" ' + args + '"')
        self.assertEqual(launch.cwd, "C:\\Windows")

    def test_windows_exe_launch_is_direct(self):
        launch, bad = az._plan("C:\\x\\az.exe", self.ENV, "nt", root="C:\\Windows")
        self.assertIsNone(bad)
        self.assertEqual(launch.executable, "C:\\x\\az.exe")
        self.assertEqual(launch.command, '"C:\\x\\az.exe" account get-access-token --resource https://graph.microsoft.com --output json')

    def test_minimal_environment(self):
        launch, _ = az._plan("C:\\x\\az.cmd", self.ENV, "nt", root="C:\\Windows")
        env = launch.env
        self.assertEqual(env["ComSpec"], "C:\\Windows\\System32\\cmd.exe")
        self.assertEqual(env["PATH"], "C:\\Windows\\System32;C:\\Windows")
        self.assertEqual(env["PATHEXT"], ".COM;.EXE;.BAT;.CMD")
        self.assertEqual(env["NoDefaultCurrentDirectoryInExePath"], "1")
        for name in ("PYTHONPATH", "PYTHONHOME", "AZURE_CONFIG_DIR", "HTTPS_PROXY", "NO_PROXY", "REQUESTS_CA_BUNDLE"):
            self.assertNotIn(name, env)
        self.assertEqual(env["AZURE_CORE_COLLECT_TELEMETRY"], "0")
        self.assertNotIn("TEMP", env)  # NUL: se descarta
        self.assertEqual(env["TMP"], "C:\\t")
        self.assertTrue(set(env) <= set(az.ENV_NT) | {"SystemRoot", "ComSpec", "PATH", "PATHEXT",
                                                      "NoDefaultCurrentDirectoryInExePath",
                                                      "AZURE_CORE_COLLECT_TELEMETRY"})

    def test_cwd_is_never_the_users(self):
        launch, _ = az._plan("C:\\x\\az.cmd", self.ENV, "nt", root="C:\\Windows")
        self.assertEqual(launch.cwd, "C:\\Windows")
        launch, _ = az._plan("/opt/az", {"HOME": "/h"}, "posix")
        self.assertEqual(launch.cwd, "/")

    def test_posix_launch_is_a_closed_list(self):
        launch, bad = az._plan("/opt/az", {"HOME": "/h", "PYTHONPATH": "/evil", "PATH": "/evil"}, "posix")
        self.assertIsNone(bad)
        self.assertIsNone(launch.executable)
        self.assertEqual(launch.command, ["/opt/az", "account", "get-access-token", "--resource",
                                          "https://graph.microsoft.com", "--output", "json"])
        self.assertEqual(launch.env, {"HOME": "/h", "PATH": "/usr/bin:/bin", "AZURE_CORE_COLLECT_TELEMETRY": "0"})

    def test_bad_system_root_or_path(self):
        for root in ("", "C:", "C:\\", "C:\\a\\..\\b", "\\\\h\\s", "C:\\a%b", 5, "relative"):
            self.assertEqual(az._plan("C:\\x\\az.cmd", self.ENV, "nt", root=root), (None, "bad_env"), repr(root))
        with mock.patch.object(az, "_system_root", lambda: None):   # GetSystemDirectoryW falla o la forma no es la esperada
            self.assertEqual(az._plan("C:\\x\\az.cmd", self.ENV, "nt"), (None, "bad_env"))
        self.assertEqual(az._plan("rel\\az.cmd", self.ENV, "nt", root="C:\\Windows"), (None, "bad_path"))
        self.assertEqual(az._plan("C:\\x\\az.cmd", None, "nt"), (None, "bad_env"))


class Behavior(unittest.TestCase):
    def test_success(self):
        token = fresh_token()
        now = time.time()
        out, runner = call(ok_result(az_json(token, now)), clock=lambda: now)
        self.assertIs(type(out.credentials), sl_msauth.MsCredentials)
        self.assertEqual(sl_msauth.bearer_header(out.credentials), {"Authorization": "Bearer " + token})
        self.assertAlmostEqual(out.expires_at, int(now) + 3600)
        self.assertRegex(out.tenant, r"^[0-9a-f-]{36}$")
        self.assertEqual(len(runner.calls), 1)
        launch, timeout, cap = runner.calls[0]
        self.assertEqual((timeout, cap), (az.AZ_TIMEOUT, az.MAX_OUTPUT))

    def test_tenant_not_guid_gives_tenant_check_and_extra_fields_ignored(self):
        token = fresh_token()
        out, _ = call(ok_result(az_json(token, extra={"other": [1, {"a": 2}]})))
        self.assertEqual(out.tenant, TENANT)
        self.assertEqual(reason_of(lambda: call(ok_result(az_json(token, tenant="not-a-guid")))), "tenant_check")

    def test_local_time_expiry_form(self):
        token = fresh_token()
        future = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(time.time() + 3600)) + ".123456"
        out, _ = call(ok_result(az_json(token, expires_on=_DROP, expiresOn=future)))
        self.assertGreater(out.expires_at, time.time() + 3000)
        past = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(time.time() - 60))
        self.assertEqual(reason_of(lambda: call(ok_result(az_json(token, expires_on=_DROP, expiresOn=past)))), "expired")

    def test_each_failure_has_its_reason_and_fixed_message(self):
        token = fresh_token()
        scenarios, marker = hostile_scenarios(token)
        for name, res, reason in scenarios:
            with self.subTest(name):
                runner = FakeRunner(None if isinstance(res, BaseException) else res,
                                    res if isinstance(res, BaseException) else None)
                with self.assertRaises(az.AzTokenError) as cm:
                    gt(AZ_PATH, environ=az._read_env(), runner=runner)
                self.assertEqual(cm.exception.reason, reason)
                self.assertEqual(str(cm.exception), az.MESSAGES[reason])
                self.assertEqual(cm.exception.args, (az.MESSAGES[reason],))

    def test_bad_inputs(self):
        ok = ok_result(az_json(fresh_token()))
        env = az._read_env()
        for kw in ({"timeout": 0}, {"timeout": -1}, {"timeout": True}, {"timeout": "5"}, {"timeout": 10 ** 9},
                   {"max_bytes": 0}, {"max_bytes": True}, {"max_bytes": 1.5}, {"runner": 5}, {"clock": 5}):
            runner = kw.get("runner", FakeRunner(ok))
            kw2 = dict(kw)
            kw2.setdefault("runner", runner)
            self.assertEqual(reason_of(lambda: gt(AZ_PATH, environ=env, **kw2)), "bad_input", kw)
        self.assertEqual(reason_of(lambda: gt(AZ_PATH, environ=env, runner=FakeRunner(ok),
                                                       clock=lambda: "now")), "bad_input")
        runner = FakeRunner(ok)
        for path in (None, "", "az.cmd", "C:\\x\\az.bat", "/x/az" if NT else "C:\\x\\az.cmd"):
            self.assertEqual(reason_of(lambda: gt(path, environ=env, runner=runner)), "bad_path")
        self.assertEqual(runner.calls, [])

    def test_clock_failures_are_az_token_errors(self):
        ok = ok_result(az_json(fresh_token()))
        env = az._read_env()

        def boom():
            raise RuntimeError("SECRET-CLOCK-TEXT")

        for clock in (lambda: float("nan"), lambda: float("inf"), lambda: float("-inf"), lambda: "now", lambda: True,
                      lambda: None, boom):
            e = None
            try:
                gt(AZ_PATH, environ=env, runner=FakeRunner(ok), clock=clock)
            except az.AzTokenError as err:
                e = err
            self.assertIsNotNone(e)
            self.assertEqual(e.reason, "bad_input")
            self.assertNotIn("SECRET-CLOCK-TEXT", repr(e))

    def test_minimum_validity_boundary(self):
        now = 1_800_000_000
        t = fresh_token()
        self.assertEqual(reason_of(lambda: call(ok_result(az_json(t, now, expires_on=now + 299)), clock=lambda: now)),
                         "expired")
        out, _ = call(ok_result(az_json(t, now, expires_on=now + 300)), clock=lambda: now)
        self.assertEqual(out.expires_at, now + 300)

    def test_expires_on_wins_when_both_fields_come(self):
        now = 1_800_000_000
        past = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(time.time() - 600))
        out, _ = call(ok_result(az_json(fresh_token(), now, expires_on=now + 3600, expiresOn=past)), clock=lambda: now)
        self.assertEqual(out.expires_at, now + 3600)

    def test_invalid_expires_on_never_falls_back_to_the_local_form(self):
        now = 1_800_000_000
        future = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(time.time() + 7200))
        self.assertEqual(reason_of(lambda: call(ok_result(az_json(fresh_token(), now, expires_on="x", expiresOn=future)),
                                                clock=lambda: now)), "shape")

    def test_nested_field_over_the_depth_limit_is_rejected(self):
        deep = 1
        for _ in range(az.JSON_MAX_DEPTH + 4):
            deep = [deep]
        self.assertEqual(reason_of(lambda: call(ok_result(az_json(fresh_token(), extra={"n": deep})))), "shape")
        shallow = [[1]]
        out, _ = call(ok_result(az_json(fresh_token(), extra={"n": shallow})))
        self.assertIsNotNone(out)

    def test_token_and_expiry_limits(self):
        seg = "a" * 4000
        big = seg + "." + seg + "." + seg
        self.assertLessEqual(len(big), az.MAX_OUTPUT)
        self.assertGreater(len(big), az.TOKEN_MAX)
        self.assertEqual(reason_of(lambda: call(ok_result(az_json(big)))), "shape")
        for value in (2 ** 34, 0, -5):
            self.assertEqual(reason_of(lambda: call(ok_result(az_json(fresh_token(), expires_on=value)))), "shape", value)

    def test_a_runner_raising_az_token_error_is_kept(self):
        self.assertEqual(reason_of(lambda: call(exc=az.AzTokenError("job"))), "job")

    def test_program_errors_are_not_disguised_as_spawn(self):
        for exc in (AttributeError("x"), NameError("x"), ImportError("x")):
            with self.assertRaises(type(exc)):
                call(exc=exc)

    def test_result_repr_hides_the_streams(self):
        t = fresh_token()
        r = az.Result(0, t.encode(), t.encode(), False, False)
        self.assertNotIn(t, repr(r))
        self.assertNotIn(t, str(r))
        self.assertEqual(r.code, 0)

    def test_interrupt_is_not_swallowed(self):
        with self.assertRaises(KeyboardInterrupt):
            call(exc=KeyboardInterrupt())


class C1NoSecret(unittest.TestCase):
    """Criterio 1: el token no esta en stdout, stderr, mensaje ni representacion, en el camino correcto y en cada fallo."""

    def test_nothing_leaks_anywhere(self):
        token = fresh_token()
        scenarios, marker = hostile_scenarios(token)
        scenarios = [("ok", ok_result(az_json(token)), None)] + scenarios
        for name, res, reason in scenarios:
            with self.subTest(name):
                runner = FakeRunner(None if isinstance(res, BaseException) else res,
                                    res if isinstance(res, BaseException) else None)
                out, err = io.StringIO(), io.StringIO()
                texts = []
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                    try:
                        got = gt(AZ_PATH, environ=az._read_env(), runner=runner)
                    except az.AzTokenError as e:
                        got = None
                        texts += [str(e), repr(e), repr(e.args), "%s" % e, format(e)]
                        self.assertIsNone(e.__cause__)
                        self.assertTrue(e.__suppress_context__ or e.__context__ is None)
                if got is not None:
                    c = got.credentials
                    texts += [repr(c), str(c), format(c, ""), format(c, ">40"), repr(got), str(got), repr(got.tenant)]
                    for fn in (pickle.dumps, copy.copy, copy.deepcopy):
                        with self.assertRaises(TypeError):
                            fn(c)
                    with self.assertRaises(TypeError):
                        pickle.dumps(got)
                    self.assertNotIn(token, repr(vars(c)) if hasattr(c, "__dict__") else "")
                texts += [out.getvalue(), err.getvalue()]
                for t in texts:
                    self.assertNotIn(token, t)
                    self.assertNotIn(marker, t)


class C2Audited(unittest.TestCase):
    """Criterio 2: el hook de eventos ve ninguna escritura de archivo ni argumento de proceso con el token."""

    def test_positive_control_detects_a_write_and_a_process_argument(self):
        token = fresh_token()
        tmp = tempfile.mkdtemp(prefix="sl-aztoken-ctl-")
        self.addCleanup(shutil.rmtree, tmp, True)

        def write():
            with open(os.path.join(tmp, "x"), "w") as f:
                f.write(token)

        _, exc, st = observe(write, [token])
        self.assertIsNone(exc)
        self.assertTrue(st["writes"])
        import subprocess

        def proc():
            subprocess.run([sys.executable, "-I", "-c", "pass", token], stdin=subprocess.DEVNULL, timeout=60)

        _, exc, st = observe(proc, [token])
        self.assertIsNone(exc)
        self.assertIn("subprocess.Popen", st["leaks"])

    def _clean(self, st):
        self.assertEqual(st["leaks"], [])
        self.assertEqual(st["writes"], [])
        self.assertEqual(st["net"], [])

    def test_injected_runner_success_and_every_failure(self):
        token = fresh_token()
        az._shape({})  # calienta importaciones perezosas
        datetime_warm = az._expiry({"expiresOn": "2030-01-01 00:00:00"})
        self.assertIsNotNone(datetime_warm)
        scenarios, _ = hostile_scenarios(token)
        scenarios = [("ok", ok_result(az_json(token)), None)] + scenarios
        for name, res, reason in scenarios:
            with self.subTest(name):
                runner = FakeRunner(None if isinstance(res, BaseException) else res,
                                    res if isinstance(res, BaseException) else None)
                _, exc, st = observe(lambda: gt(AZ_PATH, environ=az._read_env(), runner=runner), [token])
                self.assertEqual(getattr(exc, "reason", None), reason)
                self._clean(st)
                self.assertEqual(st["procs"], [])

    def test_real_runner_with_fake_az(self):
        token = fresh_token()
        fake = real_az(self, az_json(token))
        res, exc, st = observe(lambda: gt(fake.path), [token])
        self.assertIsNone(exc)
        self.assertEqual(sl_msauth.bearer_header(res.credentials)["Authorization"], "Bearer " + token)
        self._clean(st)

    def test_real_runner_failures(self):
        token = fresh_token()
        for mode, code, kw, reason in (("exit", 3, {}, "exit_code"), ("print", 0, {"max_bytes": 100}, "too_big")):
            fake = real_az(self, az_json(token), mode, code)
            _, exc, st = observe(lambda: gt(fake.path, **kw), [token])
            self.assertEqual(getattr(exc, "reason", None), reason)
            self._clean(st)


class C3OneProcess(unittest.TestCase):
    """Criterio 3: el unico proceso es la ruta resuelta de az con la lista cerrada de argumentos."""

    def test_the_only_process_is_the_resolved_az(self):
        token = fresh_token()
        fake = real_az(self, az_json(token))
        _, exc, st = observe(lambda: gt(fake.path), [token])
        self.assertIsNone(exc)
        self.assertEqual(len(st["procs"]), 1)
        event, args = st["procs"][0]
        self.assertEqual(event, "subprocess.Popen")
        executable, command, cwd, env = args
        args_text = "account get-access-token --resource https://graph.microsoft.com --output json"
        if NT:
            root = os.environ["SystemRoot"].rstrip("\\")
            cmd = root + "\\System32\\cmd.exe"
            self.assertEqual(executable, cmd)
            self.assertEqual(command, '"' + cmd + '" /d /s /c ""' + fake.path + '" ' + args_text + '"')
            self.assertEqual(cwd, root)
            self.assertEqual(env["NoDefaultCurrentDirectoryInExePath"], "1")
            self.assertEqual(env["ComSpec"], cmd)
        else:
            self.assertEqual(command, [fake.path] + args_text.split(" "))
            self.assertEqual(cwd, "/")
        for forbidden in ("PYTHONPATH", "PYTHONHOME", "AZURE_CONFIG_DIR"):
            self.assertNotIn(forbidden, env)
        self.assertNotEqual(os.path.normcase(os.path.abspath(cwd)), os.path.normcase(os.path.abspath(os.getcwd())))

    def test_runner_receives_exactly_the_plan(self):
        _, runner = call(ok_result(az_json(fresh_token())))
        launch = runner.calls[0][0]
        expected, bad = az._plan(AZ_PATH, az._read_env(), os.name)
        self.assertIsNone(bad)
        self.assertEqual(launch, expected)

    def test_no_process_when_path_is_invalid(self):
        _, exc, st = observe(lambda: gt("relative\\az.cmd"), [])
        self.assertEqual(exc.reason, "bad_path")
        self.assertEqual(st["procs"], [])


class C4RealFailures(unittest.TestCase):
    """Criterio 4 con un az falso real: plazo, tamano y codigo; fijos y sin eco."""

    def _fails(self, fake, reason, marker, **kw):
        with self.assertRaises(az.AzTokenError) as cm:
            gt(fake.path, **kw)
        self.assertEqual(cm.exception.reason, reason)
        self.assertEqual(str(cm.exception), az.MESSAGES[reason])
        self.assertNotIn(marker, str(cm.exception))

    def test_deadline(self):
        fake = real_az(self, b"{}", "loop")
        t0 = time.monotonic()
        self._fails(fake, "timeout", "x", timeout=0.5)
        self.assertLess(time.monotonic() - t0, 30)

    def test_size(self):
        marker = "SYNTH-" + secrets.token_hex(8)
        fake = real_az(self, (marker * 400).encode())
        self._fails(fake, "too_big", marker, max_bytes=500)

    def test_exit_code(self):
        marker = "SYNTH-" + secrets.token_hex(8)
        fake = real_az(self, marker.encode(), "exit", 7)
        self._fails(fake, "exit_code", marker)

    def test_unexpected_shape(self):
        marker = "SYNTH-" + secrets.token_hex(8)
        fake = real_az(self, ('{"x": "%s"}' % marker).encode())
        self._fails(fake, "shape", marker)

    def test_expired(self):
        token = fresh_token()
        fake = real_az(self, az_json(token, expires_on=int(time.time()) - 100))
        self._fails(fake, "expired", token)

    def test_not_launchable(self):
        path = "C:\\SynthAz\\nothere\\az.cmd" if NT else "/synth/nothere/az"
        with self.assertRaises(az.AzTokenError) as cm:
            gt(path)
        self.assertIn(cm.exception.reason, ("spawn", "exit_code"))


class FakeJob:
    """Job simulado: `handle` y `assign` configurables (el real no se puede forzar a fallar)."""

    def __init__(self, handle=None, assigned=False):
        self.handle = handle
        self._assigned = assigned

    def assign(self, proc):
        return self._assigned

    def terminate(self):
        pass

    def close(self):
        self.handle = None


@unittest.skipUnless(NT, "descendientes y Job Object: solo Windows")
class Descendants(unittest.TestCase):
    """Un descendiente de az (telemetria, extensiones) que retiene la tuberia ni descarta un token valido ni sobrevive."""

    def _pid_cleanup(self, fake):
        def go():
            try:
                _kill_pid(fake.pid())
            except (OSError, ValueError):
                pass
        self.addCleanup(go)

    def test_a_descendant_holding_the_pipe_does_not_discard_a_valid_token(self):
        token = fresh_token()
        fake = real_az(self, az_json(token), "child_print")
        self._pid_cleanup(fake)
        t0 = time.monotonic()
        res = gt(fake.path, timeout=30)
        self.assertLess(time.monotonic() - t0, 20)
        self.assertEqual(sl_msauth.bearer_header(res.credentials)["Authorization"], "Bearer " + token)
        self.assertTrue(pid_dead(fake.pid()))

    def test_a_long_lived_descendant_dies_when_the_deadline_expires(self):
        fake = real_az(self, b"{}", "child_loop")
        self._pid_cleanup(fake)
        t0 = time.monotonic()
        with self.assertRaises(az.AzTokenError) as cm:
            gt(fake.path, timeout=3)
        self.assertEqual(cm.exception.reason, "timeout")
        self.assertLess(time.monotonic() - t0, 25)
        self.assertTrue(pid_dead(fake.pid()))

    def test_no_job_means_no_process(self):
        fake = real_az(self, az_json(fresh_token()))
        with mock.patch.object(ui_jobs, "WinJob", lambda: FakeJob(None)):
            _, exc, st = observe(lambda: gt(fake.path), [])
        self.assertEqual(getattr(exc, "reason", None), "job")
        self.assertEqual(st["procs"], [])

    def test_not_contained_is_job(self):
        fake = real_az(self, az_json(fresh_token()))
        with mock.patch.object(ui_jobs, "WinJob", lambda: FakeJob(1, False)):
            self.assertEqual(reason_of(lambda: gt(fake.path)), "job")

    def test_the_read_bytes_are_not_kept_in_the_readers(self):
        token = fresh_token()
        fake = real_az(self, az_json(token))
        seen = []

        base = ui_jobs.Reader

        class Spy(base):
            def __init__(self, *a):
                base.__init__(self, *a)
                seen.append(self)

        with mock.patch.object(ui_jobs, "Reader", Spy):
            res = az._run(az._plan(fake.path, az._read_env(), os.name)[0], 30, az.MAX_OUTPUT)
        self.assertEqual(len(seen), 2)
        for r in seen:
            self.assertEqual(r.parts, [])
        self.assertIn(token.encode(), res.stdout)
        self.assertEqual(res.stderr, b"")
        self.assertNotIn(token, repr(res))


class StuckReader(unittest.TestCase):
    """H-N1: un lector que no termina tras los join falla cerrado y su salida no se usa."""

    def _stuck_run(self, mod, token):
        fake = real_az(self, az_json(token))
        release = threading.Event()
        self.addCleanup(release.set)
        base = ui_jobs.Reader
        seen = self.seen = []

        class Stuck(base):
            def __init__(self, *a):
                base.__init__(self, *a)
                seen.append(self)

            def run(self):
                self.parts.append(token.encode())
                release.wait(30)

        with mock.patch.object(ui_jobs, "Reader", Stuck), mock.patch.object(ui_jobs, "JOIN_GRACE", 0.05), \
                mock.patch.object(mod, "EXIT_GRACE", 0.1):
            return seen, mod._run(mod._plan(fake.path, az._read_env(), os.name)[0], 30, mod.MAX_OUTPUT)

    def test_a_reader_that_never_ends_fails_closed_without_using_the_bytes(self):
        token = fresh_token()
        with self.assertRaises(az.AzTokenError) as cm:
            self._stuck_run(az, token)
        self.assertIn(cm.exception.reason, ("job", "timeout"))
        self.assertNotIn(token, str(cm.exception))

    def test_the_parts_are_emptied_even_when_stuck(self):
        token = fresh_token()
        try:
            self._stuck_run(az, token)
        except az.AzTokenError:
            pass
        self.assertTrue(self.seen)
        for r in self.seen:
            self.assertEqual(r.parts, [])

    def test_mutant_without_the_stuck_check_returns_the_result(self):
        tmp = tempfile.mkdtemp(prefix="sl-aztoken-mut-")
        self.addCleanup(shutil.rmtree, tmp, True)
        mod = load(mutate(("    if stuck:\n        raise", "    if False:\n        raise")), tmp)
        seen, res = self._stuck_run(mod, fresh_token())
        self.assertIsNotNone(res)


class C8Compatibility(unittest.TestCase):
    """c39 -> c40: la ruta que resuelve `sl_azcli.resolve_az` la acepta `get_checked_token` y se lanza ese az."""

    def test_resolved_path_is_accepted_and_runs(self):
        token = fresh_token()
        fake = real_az(self, az_json(token))
        zones = [tempfile.mkdtemp(prefix="sl-aztoken-z-") for _ in range(3)]
        for z in zones:
            self.addCleanup(shutil.rmtree, z, True)
        resolved = sl_azcli.resolve_az(fake.dir, zones[0], zones[1], zones[2])
        self.assertEqual(os.path.normcase(os.path.dirname(resolved)), os.path.normcase(os.path.realpath(fake.dir)))
        res = gt(resolved)
        self.assertEqual(sl_msauth.bearer_header(res.credentials)["Authorization"], "Bearer " + token)


class C5NoNetwork(unittest.TestCase):
    def test_no_socket_events_in_a_full_run(self):
        token = fresh_token()
        fake = real_az(self, az_json(token))
        _, exc, st = observe(lambda: gt(fake.path), [token])
        self.assertIsNone(exc)
        self.assertEqual(st["net"], [])

    def test_no_forbidden_modules_are_loaded_by_the_module(self):
        self.assertTrue(set(az.__dict__) & {"socket", "ssl", "http", "urllib", "shutil", "tempfile"} == set())


# ---------------------------------------------------------------------------------------------------------------------
# Verificador estatico (defensa en profundidad) y mutantes ejecutados.

ALLOWED_IMPORTS = {"base64", "datetime", "json", "math", "ntpath", "os", "re", "subprocess", "threading", "time", "collections",
                   "sl_msauth", "ui_jobs", "ctypes", "sl_azcli", "sl_azguard"}
OS_ALLOWED = {"name", "environ"}
SUBPROCESS_ALLOWED = {"Popen", "DEVNULL", "PIPE", "SubprocessError", "TimeoutExpired"}
UI_JOBS_ALLOWED = {"WinJob", "Reader", "kill_tree", "POLL", "JOIN_GRACE", "MAX_TIMEOUT", "MAX_STREAM_BYTES"}
MSAUTH_ALLOWED = {"MsCredentials", "MsAuthError"}
AZCLI_ALLOWED = {"in_zone", "AzError"}
AZGUARD_ALLOWED = {"check_project"}
CTYPES_ALLOWED = {"create_unicode_buffer", "windll"}   # c43 A1: solo dentro de `_system_dir`
KERNEL_ATTRS = {"kernel32", "GetSystemDirectoryW"}
GETATTR_ALLOWED = {"CREATE_NO_WINDOW", "CREATE_NEW_PROCESS_GROUP"}
BANNED_CALLS = {"open", "print", "exec", "eval", "compile", "__import__", "input", "setattr", "globals", "vars",
                "locals", "delattr"}
ALIAS_NAMES = {"os", "subprocess", "ui_jobs", "sl_msauth", "open", "__builtins__", "ctypes", "sl_azcli", "sl_azguard"}
BANNED_ATTRS = {"write", "writelines", "system", "popen", "spawn", "putenv", "unsetenv", "bearer_header", "_token",
                "send", "sendall", "connect"}


def static_problems(src):
    tree = ast.parse(src)
    out = []
    popens = []
    for fn in ast.walk(tree):
        if isinstance(fn, ast.FunctionDef):
            for node in ast.walk(fn):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "Popen":
                    popens.append(fn.name)
    if sorted(popens) != ["_run"] and popens.count("_run") != 1:
        out.append("Popen fuera de _run o repetido")
    total = sum(1 for n in ast.walk(tree) if isinstance(n, ast.Attribute) and n.attr == "Popen")
    if total != 1:
        out.append("Popen no es exactamente uno")
    read_env_nodes = set()
    for fn in ast.walk(tree):
        if isinstance(fn, ast.FunctionDef) and fn.name == "_read_env":
            read_env_nodes = set(id(n) for n in ast.walk(fn))
    sysdir_nodes = set()
    for fn in ast.walk(tree):
        if isinstance(fn, ast.FunctionDef) and fn.name == "_system_dir":
            sysdir_nodes = set(id(n) for n in ast.walk(fn))
    # Alias por asignacion (`s = subprocess; s.run`, `f = open`, `o = os`, `__builtins__[...]`): estos nombres solo
    # pueden aparecer como base de un Attribute o como primer argumento de un getattr ya permitido. Limite: el
    # verificador es defensa en profundidad; no ve alias via globals() (prohibido arriba), anidados ni dinamicos.
    names_ok = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            names_ok.add(id(node.value))
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "getattr" \
                and node.args and isinstance(node.args[0], ast.Name):
            names_ok.add(id(node.args[0]))
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id in ALIAS_NAMES and id(node) not in names_ok:
            out.append("nombre suelto " + node.id)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                if a.name not in ALLOWED_IMPORTS:
                    out.append("import " + a.name)
                if a.asname is not None:
                    out.append("alias de import " + a.name)
        elif isinstance(node, ast.ImportFrom):
            ok = node.module == "collections" and [a.name for a in node.names] == ["namedtuple"] \
                and all(a.asname is None for a in node.names)
            if not ok:
                out.append("from " + str(node.module))
        elif isinstance(node, ast.Call):
            f = node.func
            if isinstance(f, ast.Name) and f.id in BANNED_CALLS:
                out.append("call " + f.id)
            if isinstance(f, ast.Name) and f.id == "getattr":
                ok = (len(node.args) == 3 and isinstance(node.args[0], ast.Name) and node.args[0].id == "subprocess"
                      and isinstance(node.args[1], ast.Constant) and node.args[1].value in GETATTR_ALLOWED)
                if not ok:
                    out.append("getattr no permitido")
            if isinstance(f, ast.Attribute) and f.attr == "Popen" and isinstance(f.value, ast.Name) \
                    and f.value.id == "subprocess":
                kws = {k.arg: k.value for k in node.keywords}
                sh = kws.get("shell")
                if not (isinstance(sh, ast.Constant) and sh.value is False):
                    out.append("shell no es False")
                st = kws.get("stdin")
                if not (isinstance(st, ast.Attribute) and st.attr == "DEVNULL"):
                    out.append("stdin no es DEVNULL")
                if "env" not in kws or "cwd" not in kws:
                    out.append("Popen sin env o cwd")
        elif isinstance(node, ast.Attribute):
            if node.attr in BANNED_ATTRS:
                out.append("attr " + node.attr)
            if isinstance(node.value, ast.Name):
                base = node.value.id
                if base == "os" and node.attr not in OS_ALLOWED:
                    out.append("os." + node.attr)
                if base == "os" and node.attr == "environ" and id(node) not in read_env_nodes:
                    out.append("os.environ fuera de _read_env")
                if base == "subprocess" and node.attr not in SUBPROCESS_ALLOWED and node.attr not in GETATTR_ALLOWED:
                    out.append("subprocess." + node.attr)
                if base == "ui_jobs" and node.attr not in UI_JOBS_ALLOWED:
                    out.append("ui_jobs." + node.attr)
                if base == "sl_msauth" and node.attr not in MSAUTH_ALLOWED:
                    out.append("sl_msauth." + node.attr)
                if base == "sl_azcli" and node.attr not in AZCLI_ALLOWED:
                    out.append("sl_azcli." + node.attr)
                if base == "sl_azguard" and node.attr not in AZGUARD_ALLOWED:
                    out.append("sl_azguard." + node.attr)
                if base == "ctypes" and node.attr not in CTYPES_ALLOWED:
                    out.append("ctypes." + node.attr)
                if base == "ctypes" and id(node) not in sysdir_nodes:
                    out.append("ctypes fuera de _system_dir")
            if node.attr in KERNEL_ATTRS and id(node) not in sysdir_nodes:
                out.append("kernel32 fuera de _system_dir")
    return out


def source():
    with open(SRC, "r", encoding="ascii", newline="") as f:
        return f.read().replace("\r\n", "\n")


def mutate(*pairs):
    text = source()
    for old, new in pairs:
        assert text.count(old) == 1, old
        text = text.replace(old, new)
    return text


_COUNTER = [0]


def load(text, tmpdir):
    _COUNTER[0] += 1
    name = "sl_aztoken_mut_%d" % _COUNTER[0]
    path = os.path.join(tmpdir, name + ".py")
    with open(path, "w", encoding="ascii") as f:
        f.write(text)
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Static(unittest.TestCase):
    def test_real_source_is_clean_ascii_without_cr(self):
        with open(SRC, "rb") as f:
            data = f.read()
        data.decode("ascii")
        self.assertEqual(static_problems(source()), [])

    def test_the_module_is_not_imported_by_the_launcher_or_sl_azcli(self):
        # c43 (A2): `sl_cli` lo importa, pero SOLO dentro de `_planner_azcli_token` (lo fija `Boundary` de tests/test_c43_azcli.py)
        for rel in (("synclayer", "launcher.py"), ("tools", "sl_azcli.py")):
            with open(os.path.join(ROOT, *rel), "r", encoding="ascii", errors="replace") as f:
                self.assertNotIn("sl_aztoken", f.read(), rel)

    def test_sl_azcli_stays_pure(self):
        with open(os.path.join(TOOLS, "sl_azcli.py"), "r", encoding="ascii") as f:
            self.assertNotIn("subprocess", f.read())

    def test_static_mutants_are_detected(self):
        cases = {
            "shell true": mutate(("shell=False,", "shell=True,")),
            "stdin none": mutate(("stdin=subprocess.DEVNULL,", "stdin=None,")),
            "open write": mutate(("    reason = None\n    launch = None\n", "    reason = None\n    open('x', 'w').write('x')\n    launch = None\n")),
            "print": mutate(("    reason = None\n    launch = None\n", "    reason = None\n    print(az_path)\n    launch = None\n")),
            "socket": mutate(("import subprocess\n", "import subprocess\nimport socket\n")),
            "os system": mutate(("    reason = None\n    launch = None\n", "    reason = None\n    os.system('x')\n    launch = None\n")),
            "bearer read": mutate(("                creds = sl_msauth.MsCredentials(shaped[0])\n",
                                   "                creds = sl_msauth.MsCredentials(shaped[0])\n                sl_msauth.bearer_header(creds)\n")),
            "environ elsewhere": mutate(("    nt = os_name == \"nt\"\n    if _az_problem", "    nt = os_name == \"nt\"\n    os.environ.get('A')\n    if _az_problem")),
            "from os import": mutate(("import subprocess\n", "import subprocess\nfrom os import system\n")),
            "from subprocess import": mutate(("import subprocess\n", "import subprocess\nfrom subprocess import run\n")),
            "from sl_msauth import": mutate(("import sl_msauth\n", "import sl_msauth\nfrom sl_msauth import bearer_header\n")),
            "import os as": mutate(("import os\n", "import os\nimport os as o\n")),
            "getattr os": mutate(("    reason = None\n    launch = None\n", "    reason = None\n    getattr(os, 'system')('x')\n    launch = None\n")),
            "module environ": mutate(("REASONS = (", "E = os.environ\nREASONS = (")),
            "second Popen": mutate(("def _pairs(pairs):", "def _other():\n    return subprocess.Popen(['x'], shell=False, stdin=subprocess.DEVNULL, env={}, cwd='/')\n\n\ndef _pairs(pairs):")),
            "alias subprocess": mutate(("    reason = None\n    launch = None\n", "    reason = None\n    s = subprocess\n    s.run(['x'])\n    launch = None\n")),
            "alias open": mutate(("    reason = None\n    launch = None\n", "    reason = None\n    f = open\n    f('x', 'w')\n    launch = None\n")),
            "alias os": mutate(("    reason = None\n    launch = None\n", "    reason = None\n    o = os\n    o.system('x')\n    launch = None\n")),
            "alias ui_jobs": mutate(("    reason = None\n    launch = None\n", "    reason = None\n    u = ui_jobs\n    u._kill_tree(1, 2)\n    launch = None\n")),
            "builtins": mutate(("    reason = None\n    launch = None\n", "    reason = None\n    __builtins__['open']('x', 'w')\n    launch = None\n")),
            "private ui_jobs": mutate(("ui_jobs.kill_tree(proc, job)\n        raise", "ui_jobs._kill_tree(proc, job)\n        raise")),
        }
        for name, text in cases.items():
            with self.subTest(name):
                self.assertNotEqual(static_problems(text), [])


class Mutants(unittest.TestCase):
    """Cada regla clave: el modulo con la regla rota hace fallar el mismo escenario que el modulo real pasa."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="sl-aztoken-mut-")
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def run_with(self, mod, res, **kw):
        runner = FakeRunner(mod.Result(*res))
        return mod.get_checked_token(AZ_PATH, TENANT, environ=az._read_env(), runner=runner, **kw)

    def reason(self, mod, res, **kw):
        try:
            self.run_with(mod, res, **kw)
        except mod.AzTokenError as e:
            return e.reason
        return None

    def test_real_module_baseline(self):
        mod = load(source(), self.tmp)
        token = fresh_token()
        self.assertIsNone(self.reason(mod, ok_result(az_json(token))))

    def test_token_written_to_disk(self):
        target = os.path.join(self.tmp, "leak.txt")
        mod = load(mutate(("            obj = None\n", "            with open(%r, 'w') as f:\n                f.write(str(shaped))\n            obj = None\n" % target)), self.tmp)
        token = fresh_token()
        _, exc, st = observe(lambda: self.run_with(mod, ok_result(az_json(token))), [token])
        self.assertIsNone(exc)
        self.assertTrue(st["writes"])
        with open(target) as f:
            self.assertIn(token, f.read())

    def test_token_printed(self):
        mod = load(mutate(("            obj = None\n", "            print(shaped)\n            obj = None\n")), self.tmp)
        token = fresh_token()
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.run_with(mod, ok_result(az_json(token)))
        self.assertIn(token, out.getvalue())

    def test_output_echoed_in_an_error(self):
        mod = load(mutate(('    if type(res.code) is int and res.code != 0:\n        return _exit_reason(res.stderr, max_bytes)',
                           '    if type(res.code) is int and res.code != 0:\n        raise ValueError(res.stdout.decode("latin-1"))')), self.tmp)
        token = fresh_token()
        with self.assertRaises(ValueError) as cm:
            self.run_with(mod, az.Result(2, az_json(token), b"", False, False))
        self.assertIn(token, str(cm.exception))
        # el modulo real no lo hace
        self.assertEqual(reason_of(lambda: call(az.Result(2, az_json(token), b"", False, False))), "exit_code")

    def test_variable_argument(self):
        mod = load(mutate(('    args = " ".join(AZ_ARGS)\n', '    args = " ".join(AZ_ARGS) + " --tenant " + str(environ.get("USERNAME"))\n')), self.tmp)
        env = dict(Plan.ENV, USERNAME="someone")
        real, _ = az._plan("C:\\x\\az.cmd", env, "nt")
        bad, _ = mod._plan("C:\\x\\az.cmd", env, "nt")
        self.assertNotEqual(real.command, bad.command)

    def test_deadline_ignored(self):
        mod = load(mutate(("                    timed_out = True\n", "                    timed_out = False\n")), self.tmp)
        fake = real_az(self, b"{}", "loop")
        with self.assertRaises(mod.AzTokenError) as cm:
            mod.get_checked_token(fake.path, TENANT, timeout=0.5)
        self.assertNotEqual(cm.exception.reason, "timeout")

    def test_cap_flag_dropped(self):
        mod = load(mutate(("timed_out, overflow.is_set())", "timed_out, False)")), self.tmp)
        fake = real_az(self, (b" " * 600) + az_json(fresh_token()))
        with self.assertRaises(mod.AzTokenError) as cm:
            mod.get_checked_token(fake.path, TENANT, max_bytes=500)
        self.assertNotEqual(cm.exception.reason, "too_big")

    def test_length_check_dropped(self):
        mod = load(mutate(("    if len(res.stdout) > max_bytes:\n", "    if False:\n")), self.tmp)
        token = fresh_token()
        big = az.Result(0, b" " * (az.MAX_OUTPUT + 1) + az_json(token), b"", False, False)
        self.assertNotEqual(self.reason(mod, big), "too_big")
        self.assertEqual(reason_of(lambda: call(big)), "too_big")

    def test_shape_not_validated(self):
        mod = load(mutate(("or _JWT_RE.match(token) is None:\n        return None\n    kind",
                           "or False:\n        return None\n    kind")), self.tmp)
        plain = "plainsecretvalue" + secrets.token_hex(8)
        res = ok_result(az_json(plain))
        self.assertEqual(self.reason(mod, res), "tenant_check")  # sin JWT el control de inquilino lo frena igual
        self.assertEqual(reason_of(lambda: call(res)), "shape")

    def test_expired_accepted(self):
        mod = load(mutate(("            elif shaped[1] - now < MIN_VALIDITY:\n", "            elif False:\n")), self.tmp)
        res = ok_result(az_json(fresh_token(), expires_on=int(time.time()) - 100))
        self.assertIsNone(self.reason(mod, res))
        self.assertEqual(reason_of(lambda: call(res)), "expired")

    def test_exit_code_ignored(self):
        mod = load(mutate(('    if type(res.code) is int and res.code != 0:\n        return _exit_reason(res.stderr, max_bytes)\n', "")), self.tmp)
        res = az.Result(5, az_json(fresh_token()), b"", False, False)
        self.assertIsNone(self.reason(mod, res))
        self.assertEqual(reason_of(lambda: call(res)), "exit_code")

    def test_duplicate_keys_accepted(self):
        mod = load(mutate(('        if key in out:\n            raise ValueError("clave repetida")\n', "")), self.tmp)
        t = fresh_token()
        raw = b'{"tenant": "' + TENANT.encode() + b'", "accessToken": "bad", "accessToken": "' + t.encode() + b'", "expires_on": %d}' % (int(time.time()) + 3600)
        self.assertIsNone(self.reason(mod, ok_result(raw)))
        self.assertEqual(reason_of(lambda: call(ok_result(raw))), "shape")

    def test_minimum_validity_lowered(self):
        mod = load(mutate(("MIN_VALIDITY = 300", "MIN_VALIDITY = 11")), self.tmp)
        now = 1_800_000_000
        res = ok_result(az_json(fresh_token(), now, expires_on=now + 299))
        self.assertIsNone(self.reason(mod, res, clock=lambda: now))
        self.assertEqual(reason_of(lambda: call(res, clock=lambda: now)), "expired")

    def test_local_form_preferred_over_expires_on(self):
        mod = load(mutate(('    if "expires_on" in obj:\n', '    if "expires_on" in obj and "expiresOn" not in obj:\n')), self.tmp)
        now = 1_800_000_000
        past = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(time.time() - 600))
        res = ok_result(az_json(fresh_token(), now, expires_on=now + 3600, expiresOn=past))
        self.assertEqual(self.reason(mod, res, clock=lambda: now), "expired")
        self.assertIsNone(reason_of(lambda: call(res, clock=lambda: now)))

    def test_invalid_expires_on_falls_back(self):
        mod = load(mutate(("            return float(raw)\n        return None\n", "            return float(raw)\n")), self.tmp)
        now = 1_800_000_000
        future = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(time.time() + 7200))
        res = ok_result(az_json(fresh_token(), expires_on="x", expiresOn=future))
        self.assertIsNone(self.reason(mod, res))
        self.assertEqual(reason_of(lambda: call(res)), "shape")

    def test_depth_check_removed(self):
        mod = load(mutate(("        if _depth_ok(text):\n", "        if True:\n")), self.tmp)
        deep = 1
        for _ in range(az.JSON_MAX_DEPTH + 4):
            deep = [deep]
        res = ok_result(az_json(fresh_token(), extra={"n": deep}))
        self.assertIsNone(self.reason(mod, res))
        self.assertEqual(reason_of(lambda: call(res)), "shape")

    def test_token_length_limit_removed(self):
        mod = load(mutate(("len(token) > TOKEN_MAX or ", "")), self.tmp)
        seg = "a" * 4000
        res = ok_result(az_json(seg + "." + jwt({"tid": TENANT, "p": "x" * 3000}).split(".")[1] + "." + seg))
        # mutante EQUIVALENTE: `sl_msauth.MsCredentials` (8192) rechaza igual; el tope local es defensa en profundidad
        self.assertEqual(self.reason(mod, res), "shape")
        self.assertEqual(reason_of(lambda: call(res)), "shape")

    def test_expiry_upper_and_lower_limits_removed(self):
        upper = load(mutate(("0 < raw < EXPIRES_ON_MAX", "0 < raw")), self.tmp)
        lower = load(mutate(("0 < raw < EXPIRES_ON_MAX", "raw < EXPIRES_ON_MAX")), self.tmp)
        huge = ok_result(az_json(fresh_token(), expires_on=2 ** 34))
        neg = ok_result(az_json(fresh_token(), expires_on=-5))
        self.assertIsNone(self.reason(upper, huge))
        self.assertEqual(reason_of(lambda: call(huge)), "shape")
        self.assertNotEqual(self.reason(lower, neg), "shape")
        self.assertEqual(reason_of(lambda: call(neg)), "shape")

    def test_timed_out_flag_ignored(self):
        mod = load(mutate(('    if res.timed_out:\n        return "timeout"\n', "")), self.tmp)
        res = az.Result(None, b"", b"", True, False)
        self.assertNotEqual(self.reason(mod, res), "timeout")
        self.assertEqual(reason_of(lambda: call(res)), "timeout")

    def test_clock_not_guarded(self):
        mod = load(mutate(("    except Exception:\n        return None\n    if type(value)", "    except ZeroDivisionError:\n        return None\n    if type(value)")), self.tmp)
        ok = ok_result(az_json(fresh_token()))

        def boom():
            raise RuntimeError("x")

        with self.assertRaises(RuntimeError):
            mod.get_checked_token(AZ_PATH, TENANT, environ=az._read_env(), runner=FakeRunner(mod.Result(*ok)), clock=boom)

        nan = load(mutate((" or not math.isfinite(value)", "")), self.tmp)
        self.assertIsNone(self.reason(nan, ok, clock=lambda: float("nan")))
        self.assertEqual(reason_of(lambda: call(ok, clock=lambda: float("nan"))), "bad_input")

    def test_result_repr_shows_the_streams(self):
        mod = load(mutate(('        return "Result(<oculto>)"', "        return tuple.__repr__(self)")), self.tmp)
        t = fresh_token()
        self.assertIn(t, repr(mod.Result(0, t.encode(), b"", False, False)))
        self.assertNotIn(t, repr(az.Result(0, t.encode(), b"", False, False)))

    def test_telemetry_not_disabled(self):
        mod = load(mutate(("    env[TELEMETRY_OFF[0]] = TELEMETRY_OFF[1]\n", "")), self.tmp)
        self.assertNotIn("AZURE_CORE_COLLECT_TELEMETRY", mod._plan("C:\\x\\az.cmd", Plan.ENV, "nt", root="C:\\Windows")[0].env)
        self.assertIn("AZURE_CORE_COLLECT_TELEMETRY", az._plan("C:\\x\\az.cmd", Plan.ENV, "nt", root="C:\\Windows")[0].env)

    @unittest.skipUnless(NT, "Job Object: solo Windows")
    def test_job_not_required_before_launch(self):
        mod = load(mutate(('        if job.handle is None:\n            job.close()\n            raise AzTokenError("job")\n', "")), self.tmp)
        fake = real_az(self, az_json(fresh_token()))
        with mock.patch.object(ui_jobs, "WinJob", lambda: FakeJob(None)):
            _, exc, st = observe(lambda: mod.get_checked_token(fake.path, TENANT), [])
        self.assertTrue(st["procs"])
        with mock.patch.object(ui_jobs, "WinJob", lambda: FakeJob(None)):
            _, exc, st = observe(lambda: gt(fake.path), [])
        self.assertEqual(st["procs"], [])

    @unittest.skipUnless(NT, "Job Object: solo Windows")
    def test_not_contained_ignored(self):
        mod = load(mutate(('    if not contained:\n        raise AzTokenError("job")\n', "    if False:\n        pass\n")), self.tmp)
        fake = real_az(self, az_json(fresh_token()))
        with mock.patch.object(ui_jobs, "WinJob", lambda: FakeJob(1, False)):
            try:
                mod.get_checked_token(fake.path, TENANT)
                got = None
            except mod.AzTokenError as e:
                got = e.reason
            self.assertNotEqual(got, "job")
            self.assertEqual(reason_of(lambda: gt(fake.path)), "job")

    @unittest.skipUnless(NT, "descendientes: solo Windows")
    def test_exit_grace_turned_into_a_timeout(self):
        mod = load(mutate(("                    if now >= exit_deadline or not any(r.is_alive() for r in readers):\n                        break\n",
                           "                    if now >= exit_deadline or not any(r.is_alive() for r in readers):\n                        timed_out = now >= exit_deadline\n                        break\n")), self.tmp)
        token = fresh_token()
        fake = real_az(self, az_json(token), "child_print")

        def go():
            try:
                _kill_pid(fake.pid())
            except (OSError, ValueError):
                pass
        self.addCleanup(go)
        with self.assertRaises(mod.AzTokenError) as cm:
            mod.get_checked_token(fake.path, TENANT, timeout=30)
        self.assertEqual(cm.exception.reason, "timeout")

    @unittest.skipUnless(NT, "descendientes: solo Windows")
    def test_readers_keep_the_bytes(self):
        mod = load(mutate(("                for reader in readers:\n                    reader.parts = []\n",
                           "                pass\n")), self.tmp)
        fake = real_az(self, az_json(fresh_token()))
        seen = []

        base = ui_jobs.Reader

        class Spy(base):
            def __init__(self, *a):
                base.__init__(self, *a)
                seen.append(self)

        with mock.patch.object(ui_jobs, "Reader", Spy):
            mod._run(mod._plan(fake.path, az._read_env(), os.name)[0], 30, mod.MAX_OUTPUT)
        self.assertTrue(any(r.parts for r in seen))


if __name__ == "__main__":
    unittest.main()
