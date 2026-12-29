"""Pruebas de tools/sl_msauth.py (tarjeta c33): codigo de dispositivo de Microsoft Graph, sondeo, renovacion y cache DPAPI.

Sin red ni credenciales reales: el servicio se simula en proceso (`FakeLogin`, `Factory`) y la proteccion DPAPI se simula con
funciones falsas reversibles, salvo una ida y vuelta REAL con DPAPI en Windows que usa una carpeta temporal (nunca
%LOCALAPPDATA%). Los tokens de prueba se GENERAN en cada corrida (nunca un literal fijo). `_default_connection` esta reemplazada
por una funcion que falla en todas las pruebas: ninguna llega a login.microsoftonline.com."""

import ast
import contextlib
import io
import json
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import traceback
import types
import unittest
import urllib.parse
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
sys.path.insert(0, HERE)
sys.path.insert(0, TOOLS)

import sl_msauth as ms  # noqa: E402
import ui_config  # noqa: E402

MODULE_PATH = os.path.join(TOOLS, "sl_msauth.py")
TENANT = "11111111-2222-3333-4444-555555555555"
CLIENT = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
GIT = shutil.which("git")
WALL0 = 1700000000


def module_text():
    with open(MODULE_PATH, encoding="utf-8") as handle:
        return handle.read()


def fake_protect(data):
    return bytes(b ^ 0x5A for b in data[::-1]) + b"|FP"


def fake_unprotect(blob):
    if not blob.endswith(b"|FP"):
        return None
    return bytes(b ^ 0x5A for b in blob[:-3])[::-1]


FAKE = (fake_protect, fake_unprotect)


class Clock:
    def __init__(self):
        self.t = 1000.0
        self.sleeps = []

    def __call__(self):
        return self.t

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.t += seconds


def body(obj):
    return json.dumps(obj).encode("utf-8")


def good(obj):
    return (200, body(obj))


def oauth(code, status=400):
    return (status, body({"error": code}))


class FakeLogin:
    """Transporte simulado en proceso (misma interfaz que HttpsTransport.send). Registra cada peticion con los campos del
    formulario decodificados, el plazo, el tope y el reloj. Sin cola, el token responde authorization_pending."""

    def __init__(self, clock):
        self.clock = clock
        self.log = []
        self.script = {"devicecode": [], "token": []}

    def send(self, method, path, body_, headers, timeout, max_bytes, deadline):
        kind = ms._classify(method, path)
        fields = dict(urllib.parse.parse_qsl(body_.decode("ascii"), keep_blank_values=True, strict_parsing=True))
        self.log.append({"kind": kind, "path": path, "fields": fields, "body": body_, "timeout": timeout,
                         "max_bytes": max_bytes, "deadline": deadline, "now": self.clock(), "headers": dict(headers)})
        queue = self.script[kind]
        if queue:
            item = queue.pop(0)
            if isinstance(item, BaseException):
                raise item
            return item
        if kind == "token":
            return oauth("authorization_pending")
        raise AssertionError("sin respuesta preparada")


class Resp:
    def __init__(self, status=200, data=b"", length="auto", clock=None, tick=0.0, step=None):
        self.status = status
        self._step = step
        self._data = data
        self._pos = 0
        self._clock = clock
        self._tick = tick
        self.headers = {}
        if length == "auto":
            self.headers["Content-Length"] = str(len(data))
        elif length is not None:
            self.headers["Content-Length"] = str(length)

    def getheader(self, name, default=None):
        return self.headers.get(name, default)

    def read(self, amt=None):
        raise AssertionError("read(n) bloquea hasta reunir n bytes: el transporte debe usar read1")

    def read1(self, amt=-1):
        if self._clock is not None:
            self._clock.t += self._tick
        size = amt if amt and amt > 0 else len(self._data)
        if self._step is not None:
            size = min(size, self._step)
        chunk = self._data[self._pos:self._pos + size]
        self._pos += len(chunk)
        return chunk


class Sock:
    def __init__(self):
        self.timeouts = []

    def settimeout(self, value):
        self.timeouts.append(value)


class Conn:
    def __init__(self, item, log, timeout):
        self.item = item
        self.log = log
        self.timeout = timeout
        self.closed = False
        self.sock = Sock()

    def request(self, method, url, body=None, headers=None):
        self.log.append({"method": method, "url": url, "body": body, "headers": dict(headers or {}),
                         "timeout": self.timeout})
        if isinstance(self.item, tuple) and self.item[0] == "request":
            raise self.item[1]

    def getresponse(self):
        if isinstance(self.item, tuple) and self.item[0] == "response":
            raise self.item[1]
        return self.item

    def close(self):
        self.closed = True


class Factory:
    def __init__(self, *items):
        self.items = list(items)
        self.log = []
        self.conns = []

    def __call__(self, timeout):
        item = self.items.pop(0)
        if isinstance(item, tuple) and item[0] == "connect":
            raise item[1]
        conn = Conn(item, self.log, timeout)
        self.conns.append(conn)
        return conn


def assert_error(case, call, reason):
    with case.assertRaises(ms.MsAuthError) as ctx:
        call()
    err = ctx.exception
    case.assertEqual(err.reason, reason)
    case.assertEqual(str(err), ms._MESSAGES[reason])
    case.assertIsNone(err.__context__)
    case.assertIsNone(err.__cause__)
    return err


def frame_text(exc):
    """Texto de los locales de TODOS los marcos de sl_msauth.py del traceback de `exc` (lo que mostraria un traceback con
    capture_locals=True). Los secretos no deben aparecer ahi."""
    out = []
    tb = exc.__traceback__
    while tb is not None:
        if os.path.basename(tb.tb_frame.f_code.co_filename) == "sl_msauth.py":
            for name, value in tb.tb_frame.f_locals.items():
                out.append(name + "=" + repr(value))
        tb = tb.tb_next
    return "\n".join(out)


def load_mutant(text):
    """Carga una copia (mutada) del modulo con el mismo nombre de archivo, para ejecutar los mismos escenarios."""
    mod = types.ModuleType("sl_msauth_mutant")
    mod.__file__ = MODULE_PATH
    exec(compile(text, MODULE_PATH, "exec"), mod.__dict__)
    return mod


class Case(unittest.TestCase):
    def setUp(self):
        guard = mock.patch.object(ms, "_default_connection", side_effect=AssertionError("conexion real"))
        guard.start()
        self.addCleanup(guard.stop)
        self.root = tempfile.mkdtemp(prefix="sl-msauth-")
        self.addCleanup(shutil.rmtree, self.root, True)
        self.clock = Clock()
        self.wall = lambda: WALL0 + (self.clock.t - 1000.0)
        self.fake = FakeLogin(self.clock)
        self.cache = ms.TokenCache(root=self.root, protector=FAKE)
        self.cfg = ms.MsConfig(TENANT, CLIENT)
        self.access = "A" + secrets.token_hex(24)
        self.refresh = "R" + secrets.token_hex(40)
        self.device = "D" + secrets.token_hex(20)
        self.user_code = "ABCD1234"

    def folder(self):
        return os.path.join(self.root, "SyncLayer", "planner")

    def dev_ok(self, **over):
        obj = {"user_code": self.user_code, "device_code": self.device, "verification_uri": ms.VERIFICATION_URLS[0],
               "expires_in": 900, "interval": 5, "message": "texto de Microsoft que no se usa"}
        obj.update(over)
        return good(obj)

    def tok_ok(self, **over):
        obj = {"token_type": "Bearer", "access_token": self.access, "refresh_token": self.refresh, "expires_in": 3600,
               "scope": "Tasks.ReadWrite"}
        obj.update(over)
        return good(obj)

    def start(self, **over):
        self.fake.script["devicecode"].append(self.dev_ok(**over))
        return ms.start_login(self.cfg, self.cache, transport=self.fake, clock=self.clock, wall=self.wall)

    def poll(self):
        return ms.poll_login(self.cfg, self.cache, transport=self.fake, clock=self.clock, sleep=self.clock.sleep,
                             wall=self.wall)

    def do_refresh(self):
        return ms.refresh(self.cfg, self.cache, transport=self.fake, clock=self.clock)

    def start_call(self):
        return ms.start_login(self.cfg, self.cache, transport=self.fake, clock=self.clock, wall=self.wall)

    def login(self):
        self.start()
        self.fake.script["token"].append(self.tok_ok())
        return self.poll()

    def files(self):
        out = []
        for folder, _dirs, names in os.walk(self.root):
            for name in names:
                out.append(os.path.join(folder, name))
        return out


class Constants(unittest.TestCase):
    def test_the_table(self):
        self.assertEqual(ms.LOGIN_HOST, "login.microsoftonline.com")
        self.assertEqual(ms.CONNECT_READ_TIMEOUT, 15)
        self.assertEqual(ms.REQUEST_DEADLINE, 30)
        self.assertEqual(ms.LOGIN_DEADLINE, 300)
        self.assertEqual(ms.TOKEN_RESPONSE_MAX, 65536)
        self.assertEqual(ms.CACHE_READ_MAX, 16384)
        self.assertEqual((ms.INTERVAL_MIN, ms.INTERVAL_MAX, ms.SLOW_DOWN_STEP), (5, 30, 5))
        self.assertEqual(ms.SCOPE, "https://graph.microsoft.com/Tasks.ReadWrite offline_access")
        self.assertEqual(ms.VERIFICATION_URLS, ("https://microsoft.com/devicelogin", "https://login.microsoft.com/device"))
        self.assertEqual((ms.ENV_TENANT, ms.ENV_CLIENT_ID), ("SYNCLAYER_PLANNER_TENANT", "SYNCLAYER_PLANNER_CLIENT_ID"))

    def test_the_login_deadline_is_below_the_launcher_run_timeout(self):
        with open(os.path.join(ROOT, "synclayer", "launcher.py"), encoding="utf-8") as handle:
            text = handle.read()
        found = re.search(r"^RUN_TIMEOUT = (\d+)", text, re.M)
        self.assertIsNotNone(found)
        self.assertLess(ms.LOGIN_DEADLINE, int(found.group(1)))

    def test_every_reason_has_a_fixed_message_and_no_message_leaks_a_placeholder(self):
        self.assertEqual(set(ms.REASONS), set(ms._MESSAGES))
        for reason in ms.REASONS:
            self.assertNotIn("%", ms._MESSAGES[reason])
            self.assertTrue(ms._MESSAGES[reason].isascii())
        self.assertEqual(ms._MESSAGES["unavailable"], "no disponible en esta plataforma")

    def test_the_error_is_not_serialized_with_data(self):
        err = ms.MsAuthError("declined")
        self.assertEqual(err.__reduce__(), (ms.MsAuthError, ("declined",)))
        self.assertEqual(ms.MsAuthError("no-existe").reason, "oauth_error")


class Config(unittest.TestCase):
    def test_a_good_pair(self):
        cfg = ms.read_config({ms.ENV_TENANT: TENANT, ms.ENV_CLIENT_ID: CLIENT})
        self.assertEqual((cfg.tenant, cfg.client_id), (TENANT, CLIENT))
        cfg = ms.read_config({ms.ENV_TENANT: TENANT.upper(), ms.ENV_CLIENT_ID: CLIENT.upper()})
        self.assertEqual(cfg.tenant, TENANT.upper())

    def test_bad_forms_are_bad_config_without_echo(self):
        for tenant, client in ((None, CLIENT), (TENANT, None), ("", CLIENT), ("common", CLIENT), (TENANT + "x", CLIENT),
                               ("../" + TENANT, CLIENT), (TENANT, "no-es-guid"), (TENANT, CLIENT + "\n"),
                               ("organizations\n", CLIENT), ("organizations", CLIENT), ("common", CLIENT),
                               ("consumers", CLIENT), ("contoso.onmicrosoft.com", CLIENT), (TENANT, CLIENT[:-1] + "g"), (5, CLIENT)):
            env = {}
            if tenant is not None:
                env[ms.ENV_TENANT] = tenant
            if client is not None:
                env[ms.ENV_CLIENT_ID] = client
            err = assert_error(self, lambda: ms.read_config(env), "bad_config")
            for value in (tenant, client):
                if isinstance(value, str) and len(value) > 4:
                    self.assertNotIn(value, str(err) + repr(err))

    def test_a_non_mapping_is_bad_config(self):
        assert_error(self, lambda: ms.read_config(42), "bad_config")

    def test_the_real_environment_is_read_only_through_read_env(self):
        with mock.patch.dict(os.environ, {ms.ENV_TENANT: TENANT, ms.ENV_CLIENT_ID: CLIENT}):
            cfg = ms.read_config()
        self.assertEqual((cfg.tenant, cfg.client_id), (TENANT, CLIENT))
        with mock.patch.dict(os.environ, {ms.ENV_TENANT: "mal"}):
            assert_error(self, ms.read_config, "bad_config")


class ReadTenant(unittest.TestCase):
    """c41: `read_tenant` lee SOLO el inquilino (sin client id), nunca lanza ni repite el valor."""

    def test_valid_tenant_without_a_client_id(self):
        self.assertEqual(ms.read_tenant({ms.ENV_TENANT: TENANT}), TENANT.lower())
        self.assertEqual(ms.read_tenant({ms.ENV_TENANT: TENANT.upper()}), TENANT.lower())

    def test_absent_empty_or_invalid_is_none(self):
        class Sub(str):
            pass
        for env in ({}, {ms.ENV_TENANT: ""}, {ms.ENV_TENANT: "common"}, {ms.ENV_TENANT: TENANT + "x"},
                    {ms.ENV_TENANT: TENANT + "\n"}, {ms.ENV_TENANT: 5}, {ms.ENV_TENANT: None},
                    {ms.ENV_TENANT: Sub(TENANT)}, 42, None.__class__,
                    {ms.ENV_CLIENT_ID: CLIENT}):
            with self.subTest(env=repr(env)[:20]):
                self.assertIsNone(ms.read_tenant(env))

    def test_the_real_environment_is_read_only_through_read_env(self):
        with mock.patch.dict(os.environ, {ms.ENV_TENANT: TENANT}):
            os.environ.pop(ms.ENV_CLIENT_ID, None)
            self.assertEqual(ms.read_tenant(), TENANT.lower())
        with mock.patch.dict(os.environ, {ms.ENV_TENANT: "mal"}):
            self.assertIsNone(ms.read_tenant())
        seen = []
        with mock.patch.object(ms, "_read_env", lambda names: seen.append(tuple(names)) or {}):
            self.assertIsNone(ms.read_tenant())
        self.assertEqual(seen, [(ms.ENV_TENANT,)])


class Credentials(unittest.TestCase):
    def test_opaque(self):
        token = "T" + secrets.token_hex(16)
        cred = ms.MsCredentials(token)
        for text in (repr(cred), str(cred), "%s" % cred, "%r" % cred, format(cred, "x"), "{}".format(cred)):
            self.assertNotIn(token, text)
        import copy
        import pickle
        for action in (lambda: pickle.dumps(cred), lambda: copy.copy(cred), lambda: copy.deepcopy(cred)):
            with self.assertRaises(TypeError):
                action()
        self.assertFalse(hasattr(cred, "__dict__"))
        self.assertEqual(ms.bearer_header(cred), {"Authorization": "Bearer " + token})

    def test_bad_tokens_are_rejected(self):
        for bad in (None, "", 5, "a b", "x\ny", "a" * 9000, "ni\u00f1o"):
            assert_error(self, lambda: ms.MsCredentials(bad), "bad_response")
        assert_error(self, lambda: ms.bearer_header("x"), "bad_response")


class C1Scope(Case):
    """Criterio 1: la peticion del codigo pide SOLO Tasks.ReadWrite de Graph (y el ambito OIDC offline_access)."""

    def test_the_device_code_request_asks_exactly_the_scope(self):
        self.start()
        entry = self.fake.log[0]
        self.assertEqual(entry["kind"], "devicecode")
        self.assertEqual(entry["path"], "/%s/oauth2/v2.0/devicecode" % TENANT)
        self.assertEqual(entry["fields"], {"client_id": CLIENT, "scope": "https://graph.microsoft.com/Tasks.ReadWrite offline_access"})
        scopes = entry["fields"]["scope"].split(" ")
        graph = [s for s in scopes if s.startswith("https://graph.microsoft.com/")]
        self.assertEqual(graph, ["https://graph.microsoft.com/Tasks.ReadWrite"])
        self.assertEqual([s for s in scopes if s not in graph], ["offline_access"])
        self.assertNotIn(b"Tasks.Read&", entry["body"])
        self.assertEqual(entry["headers"]["Content-Type"], "application/x-www-form-urlencoded")

    def test_the_refresh_request_asks_the_same_scope_and_no_other_graph_permission(self):
        self.login()
        self.fake.script["token"].append(self.tok_ok())
        self.do_refresh()
        entry = self.fake.log[-1]
        self.assertEqual(entry["fields"]["scope"], ms.SCOPE)
        self.assertEqual(entry["fields"]["grant_type"], "refresh_token")

    def test_the_return_value_is_only_the_user_code_and_the_link(self):
        result = self.start()
        self.assertEqual(result, (self.user_code, ms.VERIFICATION_URLS[0]))
        self.assertEqual(result._fields, ("user_code", "verification_uri"))
        for text in (repr(result), str(result)):
            self.assertNotIn(self.device, text)

    def test_a_foreign_verification_url_fails_closed_and_is_not_returned_nor_stored(self):
        for uri in ("https://evil.example/devicelogin", "http://microsoft.com/devicelogin", "https://microsoft.com/devicelogin/",
                    "https://microsoft.com.evil.example/", 5, None, ""):
            self.fake.script["devicecode"].append(self.dev_ok(verification_uri=uri))
            err = assert_error(self, lambda: ms.start_login(self.cfg, self.cache, transport=self.fake, clock=self.clock,
                                                           wall=self.wall), "bad_verification_uri")
            if isinstance(uri, str) and uri:
                self.assertNotIn(uri, str(err))
        self.assertEqual(self.files(), [])

    def test_a_bad_user_code_or_device_code_fails_closed(self):
        for over in ({"user_code": "abc"}, {"user_code": "AB CD123"}, {"user_code": "A" * 40}, {"user_code": 5},
                     {"device_code": "x"}, {"device_code": "a b c d e f g h"}, {"device_code": None},
                     {"expires_in": "900"}, {"expires_in": True}, {"expires_in": 0}, {"interval": "5"}, {"interval": -1}):
            self.fake.script["devicecode"].append(self.dev_ok(**over))
            assert_error(self, lambda: ms.start_login(self.cfg, self.cache, transport=self.fake, clock=self.clock,
                                                     wall=self.wall), "bad_response")
        self.assertEqual(self.files(), [])


class Flow(Case):
    def test_poll_success_stores_only_the_refresh_token_and_returns_the_access_token_in_memory(self):
        self.start()
        self.assertTrue(os.path.exists(os.path.join(self.folder(), "pending.bin")))
        self.fake.script["token"].extend([oauth("authorization_pending"), self.tok_ok()])
        cred = self.poll()
        self.assertEqual(ms.bearer_header(cred), {"Authorization": "Bearer " + self.access})
        names = sorted(os.listdir(self.folder()))
        self.assertEqual(names, ["token.bin"])
        self.assertEqual(self.cache.read_refresh(), self.refresh)
        entry = self.fake.log[1]
        self.assertEqual(entry["fields"], {"client_id": CLIENT, "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
                                           "device_code": self.device})

    def test_each_oauth_error_gives_its_reason_and_clears_the_pending_file(self):
        for code, reason in (("authorization_declined", "declined"), ("expired_token", "expired"),
                             ("bad_verification_code", "bad_code"), ("invalid_client", "oauth_error"),
                             ("cualquier_cosa", "oauth_error")):
            self.start()
            self.fake.script["token"].append(oauth(code))
            err = assert_error(self, self.poll, reason)
            self.assertNotIn(code, str(err))
            self.assertFalse(os.path.exists(os.path.join(self.folder(), "pending.bin")), code)
        self.assertFalse(os.path.exists(os.path.join(self.folder(), "token.bin")))

    def test_a_400_without_a_string_error_is_bad_response(self):
        for obj in ({}, {"error": 5}, {"error": None}):
            self.start()
            self.fake.script["token"].append((400, body(obj)))
            assert_error(self, self.poll, "bad_response")

    def test_a_200_without_a_refresh_token_or_with_a_bad_one(self):
        for obj, reason in (({"access_token": self.access}, "no_refresh_token"),
                            ({"access_token": self.access, "refresh_token": "a b"}, "bad_response"),
                            ({"refresh_token": self.refresh}, "bad_response"),
                            ({"access_token": "x y", "refresh_token": self.refresh}, "bad_response")):
            self.start()
            self.fake.script["token"].append(good(obj))
            assert_error(self, self.poll, reason)
        self.assertFalse(os.path.exists(os.path.join(self.folder(), "token.bin")))

    def test_start_login_fails_before_the_network_with_a_bad_cache_root(self):
        for root in ("relativa", os.path.join(self.root, "no-existe"), os.path.splitdrive(self.root)[0] + os.sep, None):
            cache = ms.TokenCache(root=root, protector=FAKE)
            self.fake.script["devicecode"].append(self.dev_ok())
            with mock.patch.dict(os.environ, {"LOCALAPPDATA": "relativa"}):
                assert_error(self, lambda: ms.start_login(self.cfg, cache, transport=self.fake, clock=self.clock,
                                                         wall=self.wall), "bad_cache_path")
            self.assertEqual(self.fake.log, [])
            self.fake.script["devicecode"].clear()
        self.assertEqual(os.listdir(self.root), [])

    def test_a_200_that_fails_afterwards_clears_the_pending_file(self):
        pending = os.path.join(self.folder(), "pending.bin")
        cases = [({"access_token": self.access}, "no_refresh_token"),
                 ({"access_token": self.access, "refresh_token": "a b"}, "bad_response"),
                 ({"access_token": "x y", "refresh_token": self.refresh}, "bad_response"),
                 ({"refresh_token": self.refresh}, "bad_response")]
        for obj, reason in cases:
            self.start()
            self.fake.script["token"].append(good(obj))
            assert_error(self, self.poll, reason)
            self.assertFalse(os.path.exists(pending), reason)
        self.start()
        self.fake.script["token"].append(self.tok_ok())
        with mock.patch.object(ui_config, "_replace", return_value=False):
            assert_error(self, self.poll, "cache_write")
        self.assertFalse(os.path.exists(pending))
        self.start()
        self.fake.script["token"].append(self.tok_ok())
        self.poll()
        self.assertFalse(os.path.exists(pending))

    def test_a_new_start_deletes_the_previous_pending_file_before_asking_for_the_code(self):
        pending = os.path.join(self.folder(), "pending.bin")
        self.start()
        self.assertTrue(os.path.exists(pending))
        seen = []
        original = self.fake.send

        def spy(*args):
            seen.append(os.path.exists(pending))
            return original(*args)

        self.fake.send = spy
        self.fake.script["devicecode"].append(self.dev_ok(verification_uri="https://evil.example/"))
        assert_error(self, self.start_call, "bad_verification_uri")
        self.assertEqual(seen, [False])
        self.assertFalse(os.path.exists(pending))

    def test_the_pending_file_is_tied_to_the_tenant_and_client(self):
        pending = os.path.join(self.folder(), "pending.bin")
        other_tenant = "99999999-2222-3333-4444-555555555555"
        other_client = "99999999-bbbb-cccc-dddd-eeeeeeeeeeee"
        for cfg in (ms.MsConfig(other_tenant, CLIENT), ms.MsConfig(TENANT, other_client)):
            self.start()
            before = len(self.fake.log)
            err = assert_error(self, lambda: ms.poll_login(cfg, self.cache, transport=self.fake, clock=self.clock,
                                                          sleep=self.clock.sleep, wall=self.wall), "pending_mismatch")
            self.assertEqual(len(self.fake.log), before)
            for value in (other_tenant, other_client, TENANT, CLIENT):
                self.assertNotIn(value, str(err))
            self.assertFalse(os.path.exists(pending))
        self.start()
        self.fake.script["token"].append(self.tok_ok())
        self.poll()
        self.assertTrue(os.path.exists(os.path.join(self.folder(), "token.bin")))

    def test_the_stored_pending_carries_the_tenant_and_client(self):
        self.start()
        pend = self.cache.read_pending()
        self.assertEqual((pend["tenant"], pend["client_id"]), (TENANT, CLIENT))
        self.cache._put("pending.bin", json.dumps({"v": 1, "device_code": self.device, "expires_at": WALL0 + 500,
                                                   "interval": 5}).encode("ascii"))
        assert_error(self, self.cache.read_pending, "login_required")

    def test_poll_without_a_pending_file_is_no_pending(self):
        assert_error(self, self.poll, "no_pending")
        self.assertEqual(self.fake.log, [])

    def test_an_expired_pending_file_is_expired_without_a_request(self):
        self.start(expires_in=60)
        self.clock.t += 120
        assert_error(self, self.poll, "expired")
        self.assertEqual(len(self.fake.log), 1)
        self.assertFalse(os.path.exists(os.path.join(self.folder(), "pending.bin")))

    def test_transient_failures_and_ctrl_c_keep_the_pending_file_and_terminal_ones_delete_it(self):
        pending = os.path.join(self.folder(), "pending.bin")
        keep = ((ms.MsAuthError("timeout"), "timeout"), (ms.MsAuthError("connection"), "connection"),
                (ms.MsAuthError("tls"), "tls"), ((500, b"{}"), "status"), ((429, b"{}"), "status"))
        drop = (((200, b"no es json"), "bad_json"), ((302, b""), "redirect"), ((400, body({})), "bad_response"),
                (ms.MsAuthError("too_big"), "too_big"), (oauth("authorization_declined"), "declined"),
                (oauth("expired_token"), "expired"), (oauth("bad_verification_code"), "bad_code"))
        for item, reason in keep:
            self.start()
            self.fake.script["token"].append(item)
            assert_error(self, self.poll, reason)
            self.assertTrue(os.path.exists(pending), reason)
        for item, reason in drop:
            self.start()
            self.fake.script["token"].append(item)
            assert_error(self, self.poll, reason)
            self.assertFalse(os.path.exists(pending), reason)
        self.start()
        self.fake.script["token"].append(KeyboardInterrupt())
        with self.assertRaises(KeyboardInterrupt):
            self.poll()
        self.assertTrue(os.path.exists(pending))
        self.start()
        assert_error(self, self.poll, "login_timeout")
        self.assertTrue(os.path.exists(pending))
        self.assertEqual(self.fake.script["token"], [])

    def test_a_timeout_that_crosses_the_polling_deadline_is_login_timeout_and_keeps_the_pending_file(self):
        pending = os.path.join(self.folder(), "pending.bin")
        self.start(expires_in=20)
        original = self.fake.send

        def late(method, path, body_, headers, timeout, max_bytes, deadline):
            self.fake.send = original
            self.clock.t = deadline + 1
            raise ms.MsAuthError("timeout")

        self.fake.send = late
        assert_error(self, self.poll, "login_timeout")
        self.assertTrue(os.path.exists(pending))

    def test_poll_and_refresh_reject_a_config_that_is_not_an_msconfig_before_touching_anything(self):
        pending = os.path.join(self.folder(), "pending.bin")
        self.start()
        for bad in (None, object(), {"tenant": TENANT}):
            assert_error(self, lambda: ms.poll_login(bad, self.cache, transport=self.fake, clock=self.clock,
                                                    sleep=self.clock.sleep, wall=self.wall), "bad_config")
            assert_error(self, lambda: ms.refresh(bad, self.cache, transport=self.fake, clock=self.clock), "bad_config")
            self.assertTrue(os.path.exists(pending))
        self.assertEqual(len(self.fake.log), 1)

    def test_poll_does_not_delete_a_pending_file_written_by_another_console(self):
        pending = os.path.join(self.folder(), "pending.bin")
        self.start()
        other = FakeLogin(self.clock)
        other_device = "D" + secrets.token_hex(20)
        other.script["devicecode"].append(self.dev_ok(device_code=other_device))
        original = self.fake.send

        def swap(*args):
            self.fake.send = original
            ms.start_login(self.cfg, self.cache, transport=other, clock=self.clock, wall=self.wall)
            return oauth("authorization_declined")

        self.fake.send = swap
        assert_error(self, self.poll, "declined")
        self.assertTrue(os.path.exists(pending))
        self.assertEqual(self.cache.read_pending()["device_code"], other_device)

    def test_refresh_without_a_cache_is_login_required(self):
        assert_error(self, self.do_refresh, "login_required")
        self.assertEqual(self.fake.log, [])

    def test_refresh_returns_an_access_token_and_keeps_the_cache_when_no_new_refresh_token_comes(self):
        self.login()
        self.fake.script["token"].append(good({"access_token": self.access}))
        cred = self.do_refresh()
        self.assertEqual(ms.bearer_header(cred), {"Authorization": "Bearer " + self.access})
        self.assertEqual(self.cache.read_refresh(), self.refresh)
        entry = self.fake.log[-1]
        self.assertEqual(entry["fields"]["refresh_token"], self.refresh)

    def test_refresh_replaces_the_cache_before_returning_a_new_refresh_token(self):
        self.login()
        new = "N" + secrets.token_hex(40)
        self.fake.script["token"].append(self.tok_ok(refresh_token=new))
        seen = []
        real = self.cache.write_refresh

        def spy(token):
            real(token)
            seen.append(self.cache.read_refresh())

        self.cache.write_refresh = spy
        cred = self.do_refresh()
        self.assertEqual(seen, [new])
        self.assertEqual(self.cache.read_refresh(), new)
        self.assertEqual(ms.bearer_header(cred)["Authorization"], "Bearer " + self.access)

    def test_refresh_fails_closed_if_the_new_refresh_token_cannot_be_stored(self):
        self.login()
        self.fake.script["token"].append(self.tok_ok(refresh_token="N" + secrets.token_hex(40)))
        with mock.patch.object(ui_config, "_replace", return_value=False):
            assert_error(self, self.do_refresh, "cache_write")

    def test_refresh_grant_errors_are_login_required(self):
        for code in ("invalid_grant", "interaction_required", "consent_required"):
            self.login()
            self.fake.script["token"].append(oauth(code))
            assert_error(self, self.do_refresh, "login_required")
        self.fake.script["token"].append(oauth("server_error"))
        assert_error(self, self.do_refresh, "oauth_error")
        self.fake.script["token"].append((200, body({"refresh_token": "x"})))
        assert_error(self, self.do_refresh, "bad_response")

    def test_start_login_with_a_400_is_oauth_error(self):
        self.fake.script["devicecode"].append(oauth("invalid_client"))
        assert_error(self, lambda: ms.start_login(self.cfg, self.cache, transport=self.fake, clock=self.clock,
                                                 wall=self.wall), "oauth_error")
        self.assertEqual(self.files(), [])

    def test_logout_removes_only_its_two_files(self):
        self.login()
        self.start()
        other = os.path.join(self.folder(), "otro.txt")
        with open(other, "wb") as handle:
            handle.write(b"x")
        self.assertEqual(ms.logout(self.cache), ("token.bin", "pending.bin"))
        self.assertEqual(os.listdir(self.folder()), ["otro.txt"])
        self.assertEqual(ms.logout(self.cache), ())
        assert_error(self, self.do_refresh, "login_required")

    def test_logout_with_no_folder_does_nothing_and_creates_nothing(self):
        self.assertEqual(ms.logout(self.cache), ())
        self.assertEqual(os.listdir(self.root), [])


class C2NoSecrets(Case):
    """Criterio 2: ni el refresh token, ni el token de acceso, ni el device_code de prueba salen en ninguna salida, mensaje,
    repr, excepcion ni archivo del arbol versionado."""

    def forms(self):
        out = []
        for value in (self.access, self.refresh, self.device):
            for form in (value, value.lower(), value.upper(), urllib.parse.quote(value, safe=""), value[::-1]):
                out.append(form.encode("ascii"))
        return out

    def hits(self, texts):
        found = []
        forms = self.forms()
        for text in texts:
            data = text if isinstance(text, bytes) else text.encode("utf-8", "replace")
            found.extend(f for f in forms if f in data)
        return found

    def collect(self):
        out = io.StringIO()
        err = io.StringIO()
        texts = []
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            result = self.start()
            texts.append(repr(result))
            self.fake.script["token"].append(self.tok_ok())
            cred = self.poll()
            texts.extend([repr(cred), str(cred), format(cred, "s")])
            self.fake.script["token"].append(self.tok_ok(refresh_token="N" + secrets.token_hex(30)))
            texts.append(repr(self.do_refresh()))
            access = self.access.encode("ascii")
            refresh = self.refresh.encode("ascii")
            failures = [
                ("devicecode", self.dev_ok(verification_uri="https://evil.example/"), self.start_call,
                 "bad_verification_uri", False),
                ("token", oauth("authorization_declined"), self.poll, "declined", True),
                ("token", self.tok_ok(refresh_token="a b"), self.poll, "bad_response", True),
                ("token", (500, self.device.encode("ascii")), self.poll, "status", True),
                ("token", oauth("invalid_grant"), self.do_refresh, "login_required", False),
                ("token", (200, b"{" + access + b"}"), self.do_refresh, "bad_json", False),
                ("token", (302, refresh), self.do_refresh, "redirect", False),
                ("token", (500, refresh), self.do_refresh, "status", False),
            ]
            for kind, item, call, reason, needs_start in failures:
                if needs_start:
                    self.start()
                self.fake.script[kind].append(item)
                exc = None
                try:
                    call()
                except ms.MsAuthError as caught:
                    exc = caught
                self.assertIsNotNone(exc, reason)
                self.assertEqual(exc.reason, reason)
                texts.extend([str(exc), repr(exc), "".join(traceback.format_exception(exc)), frame_text(exc)])
        # cada respuesta simulada se consumio: las rutas de error se recorrieron de verdad
        self.assertEqual([k for k, q in self.fake.script.items() if q], [])
        texts.extend([out.getvalue(), err.getvalue()])
        return texts

    def test_no_output_message_repr_or_exception_has_a_secret(self):
        texts = self.collect()
        self.assertGreater(len(texts), 30)
        self.assertEqual(self.hits(texts), [])
        self.assertEqual(texts[-2:], ["", ""])

    def test_the_detector_sees_a_planted_secret_in_every_form(self):
        for secret in (self.access, self.refresh, self.device):
            for form in (secret, secret.lower(), secret.upper(), urllib.parse.quote(secret, safe=""), secret[::-1]):
                self.assertNotEqual(self.hits(["xx " + form + " yy"]), [])
        self.assertEqual(self.hits(["nada"]), [])

    def test_no_argument_of_a_request_line_carries_a_secret(self):
        self.login()
        self.fake.script["token"].append(self.tok_ok())
        self.do_refresh()
        for entry in self.fake.log:
            self.assertEqual(self.hits([entry["path"], json.dumps(entry["headers"])]), [])
            self.assertNotIn("Authorization", entry["headers"])

    def tree_paths(self, cwd, others=True):
        """Archivos versionados y, con `others`, tambien los nuevos sin seguir (no ignorados)."""
        paths = set()
        queries = [["ls-files", "-z"]] + ([["ls-files", "-z", "--others", "--exclude-standard"]] if others else [])
        for args in queries:
            out = subprocess.run([GIT] + args, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                 stdin=subprocess.DEVNULL, timeout=60, check=True).stdout
            paths.update(p for p in out.decode("utf-8").split("\0") if p)
        return sorted(paths)

    def scan(self, cwd, paths):
        forms = self.forms()
        hits = []
        for rel in paths:
            try:
                with open(os.path.join(cwd, rel), "rb") as handle:
                    data = handle.read()
            except (FileNotFoundError, IsADirectoryError, NotADirectoryError, PermissionError):
                continue
            if any(f in data for f in forms):
                hits.append(rel)
        return hits

    @unittest.skipUnless(GIT, "git no esta en el PATH")
    def test_no_file_of_the_tree_has_a_secret_tracked_or_new(self):
        self.collect()
        paths = self.tree_paths(ROOT)
        self.assertGreater(len(paths), 100)
        self.assertIn("tools/sl_msauth.py", paths)
        self.assertEqual(self.scan(ROOT, paths), [])

    @unittest.skipUnless(GIT, "git no esta en el PATH")
    def test_the_scan_sees_a_new_untracked_file_with_the_secret(self):
        """Mutante real del escaneo: un archivo nuevo sin seguir con el secreto se detecta con `--others`; con solo `ls-files`
        (el escaneo anterior) pasaria inadvertido. Se usa un repositorio temporal: no se deja nada en el repositorio real."""
        repo = os.path.join(self.root, "repo")
        os.mkdir(repo)
        subprocess.run([GIT, "init", "-q"], cwd=repo, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                       stderr=subprocess.PIPE, timeout=60, check=True)
        with open(os.path.join(repo, "limpio.txt"), "wb") as handle:
            handle.write(b"nada")
        subprocess.run([GIT, "add", "limpio.txt"], cwd=repo, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                       stderr=subprocess.PIPE, timeout=60, check=True)
        with open(os.path.join(repo, "nuevo.txt"), "wb") as handle:
            handle.write(("refresh=" + self.refresh).encode("ascii"))
        self.assertEqual(self.scan(repo, self.tree_paths(repo)), ["nuevo.txt"])
        self.assertEqual(self.scan(repo, self.tree_paths(repo, others=False)), [])

    def test_scan_sees_a_planted_file_and_ignores_a_clean_one(self):
        planted = os.path.join(self.root, "notas.txt")
        with open(planted, "wb") as handle:
            handle.write(("refresh=" + self.refresh).encode("ascii"))
        with open(os.path.join(self.root, "limpio.txt"), "wb") as handle:
            handle.write(b"nada")
        self.assertEqual(self.scan(self.root, ["limpio.txt", "notas.txt", "no-existe.txt"]), ["notas.txt"])


class C3Cache(Case):
    """Criterio 3: la cache escrita esta cifrada y, sin DPAPI, la autenticacion sale con error y mensaje fijo sin escribir."""

    def test_the_written_cache_does_not_hold_the_refresh_token_in_clear(self):
        self.start()
        pending = os.path.join(self.folder(), "pending.bin")
        with open(pending, "rb") as handle:
            raw = handle.read()
        self.assertNotIn(self.device.encode("ascii"), raw)
        self.assertNotIn(self.device[::-1].encode("ascii"), raw)
        self.fake.script["token"].append(self.tok_ok())
        self.poll()
        with open(os.path.join(self.folder(), "token.bin"), "rb") as handle:
            raw = handle.read()
        for form in (self.refresh, self.refresh[::-1], self.access):
            self.assertNotIn(form.encode("ascii"), raw)
        self.assertTrue(raw.endswith(b"|FP"))
        self.assertEqual(self.cache.read_refresh(), self.refresh)

    def test_the_access_token_is_never_written(self):
        self.login()
        for path in self.files():
            with open(path, "rb") as handle:
                data = handle.read()
            self.assertNotIn(self.access.encode("ascii"), data)
            self.assertNotIn(fake_protect(self.access.encode("ascii")), data)
        self.assertEqual(sorted(os.listdir(self.folder())), ["token.bin"])

    def test_without_dpapi_every_path_fails_closed_with_a_fixed_message_and_writes_nothing(self):
        with mock.patch.object(ms, "_real_protector", return_value=None):
            cache = ms.TokenCache(root=self.root)
            calls = (lambda: ms.start_login(self.cfg, cache, transport=self.fake, clock=self.clock, wall=self.wall),
                     lambda: ms.poll_login(self.cfg, cache, transport=self.fake, clock=self.clock, sleep=self.clock.sleep,
                                           wall=self.wall),
                     lambda: ms.refresh(self.cfg, cache, transport=self.fake, clock=self.clock),
                     lambda: ms.logout(cache), lambda: cache.write_refresh(self.refresh),
                     lambda: cache.write_pending(self.device, WALL0 + 100, 5, TENANT, CLIENT), cache.read_refresh, cache.read_pending,
                     cache.clear_pending)
            for call in calls:
                err = assert_error(self, call, "unavailable")
                self.assertEqual(str(err), "no disponible en esta plataforma")
        self.assertEqual(os.listdir(self.root), [])
        self.assertEqual(self.fake.log, [])

    def test_off_windows_there_is_no_real_protector(self):
        with mock.patch.object(ms.os, "name", "posix"):
            self.assertIsNone(ms._real_protector())
        with mock.patch.object(ms.os, "name", "nt"):
            self.assertEqual(ms._real_protector(), (ms._dpapi_protect, ms._dpapi_unprotect))

    @unittest.skipUnless(os.name == "nt", "DPAPI solo existe en Windows")
    def test_a_real_dpapi_round_trip_in_a_temporary_folder(self):
        real = ms._real_protector()
        blob = real[0](self.refresh.encode("ascii"))
        self.assertIs(type(blob), bytes)
        self.assertNotIn(self.refresh.encode("ascii"), blob)
        self.assertEqual(real[1](blob), self.refresh.encode("ascii"))
        self.assertIsNone(real[1](b"no es un blob de DPAPI"))
        self.assertIsNone(real[1](blob[:-1] + bytes([blob[-1] ^ 1])))
        cache = ms.TokenCache(root=self.root)
        cache.write_refresh(self.refresh)
        with open(os.path.join(self.folder(), "token.bin"), "rb") as handle:
            raw = handle.read()
        self.assertNotIn(self.refresh.encode("ascii"), raw)
        self.assertEqual(cache.read_refresh(), self.refresh)
        self.assertEqual(cache.logout(), ("token.bin",))

    def test_the_cache_path_comes_from_localappdata_and_is_validated(self):
        with mock.patch.dict(os.environ, {"LOCALAPPDATA": self.root}):
            cache = ms.TokenCache(protector=FAKE)
            cache.write_refresh(self.refresh)
        self.assertTrue(os.path.isfile(os.path.join(self.folder(), "token.bin")))
        for bad in ("relativa", "C:relativa", "\\\\servidor\\recurso", "//servidor/recurso", "\\/servidor/recurso/x",
                    "/\\servidor\\recurso\\x", "\\\\?\\C:\\x", "\\\\.\\C:\\x", "\\/?/C:/x", os.path.join(self.root, "..", "x"),
                    os.path.join(self.root, "."), os.path.splitdrive(self.root)[0] + os.sep,
                    os.path.splitdrive(self.root)[0] + "/"):
            with mock.patch.dict(os.environ, {"LOCALAPPDATA": bad}):
                assert_error(self, lambda: ms.TokenCache(protector=FAKE).write_refresh(self.refresh), "bad_cache_path")
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("LOCALAPPDATA", None)
            assert_error(self, lambda: ms.TokenCache(protector=FAKE).write_refresh(self.refresh), "bad_cache_path")
        for bad in (None, 5, "", "a\0b"):
            if bad is None:
                continue
            assert_error(self, lambda: ms.TokenCache(root=bad, protector=FAKE).write_refresh(self.refresh), "bad_cache_path")

    def test_a_drive_root_without_components_is_not_a_valid_cache_root(self):
        drive_root = os.path.splitdrive(self.root)[0] + os.sep
        for root in (drive_root, os.path.splitdrive(self.root)[0] + "/"):
            assert_error(self, ms.TokenCache(root=root, protector=FAKE)._root_ok, "bad_cache_path")
            assert_error(self, ms.TokenCache(root=root, protector=FAKE).read_refresh, "bad_cache_path")
        self.assertEqual(ms.TokenCache(root=self.root, protector=FAKE)._root_ok(), self.root)

    def test_a_missing_root_is_bad_cache_path_and_nothing_is_created(self):
        missing = os.path.join(self.root, "no-existe")
        assert_error(self, lambda: ms.TokenCache(root=missing, protector=FAKE).write_refresh(self.refresh), "bad_cache_path")
        self.assertEqual(os.listdir(self.root), [])

    def test_a_corrupt_or_foreign_cache_file_is_login_required(self):
        self.login()
        path = os.path.join(self.folder(), "token.bin")
        for data in (b"", b"basura", b"x" * 100 + b"|FP", fake_protect(b"no json"), fake_protect(b"[]"),
                     fake_protect(json.dumps({"v": 2, "refresh_token": self.refresh}).encode()),
                     fake_protect(json.dumps({"v": 1, "refresh_token": "a b"}).encode()),
                     fake_protect(json.dumps({"v": 1, "refresh_token": self.refresh, "x": 1}).encode()),
                     fake_protect(b'{"v":1,"v":1,"refresh_token":"abc"}')):
            with open(path, "wb") as handle:
                handle.write(data)
            assert_error(self, self.cache.read_refresh, "login_required")

    def test_a_corrupt_pending_file_is_login_required(self):
        self.start()
        path = os.path.join(self.folder(), "pending.bin")
        for data in (b"basura", fake_protect(b"[]"), fake_protect(json.dumps({"v": 1, "device_code": self.device}).encode())):
            with open(path, "wb") as handle:
                handle.write(data)
            assert_error(self, self.cache.read_pending, "login_required")

    def test_an_oversized_cache_file_is_unreadable(self):
        self.login()
        with open(os.path.join(self.folder(), "token.bin"), "wb") as handle:
            handle.write(b"x" * (ms.CACHE_READ_MAX + 1))
        assert_error(self, self.cache.read_refresh, "cache_unreadable")

    def test_a_hard_link_is_refused_for_reading_writing_and_removing(self):
        self.login()
        path = os.path.join(self.folder(), "token.bin")
        twin = os.path.join(self.root, "gemelo")
        os.link(path, twin)
        assert_error(self, self.cache.read_refresh, "cache_unreadable")
        assert_error(self, lambda: self.cache.write_refresh(self.refresh), "cache_write")
        self.assertEqual(self.cache.logout(), ())
        self.assertTrue(os.path.exists(path))

    def test_a_directory_named_like_the_cache_file_is_not_removed(self):
        self.login()
        path = os.path.join(self.folder(), "token.bin")
        os.remove(path)
        os.mkdir(path)
        assert_error(self, self.cache.read_refresh, "cache_unreadable")
        self.assertEqual(self.cache.logout(), ())
        self.assertTrue(os.path.isdir(path))

    def test_a_key_that_does_not_decrypt_is_login_required(self):
        self.login()
        other = ms.TokenCache(root=self.root, protector=(fake_protect, lambda blob: None))
        assert_error(self, other.read_refresh, "login_required")

    def test_a_protector_that_fails_does_not_write(self):
        cache = ms.TokenCache(root=self.root, protector=(lambda data: None, fake_unprotect))
        assert_error(self, lambda: cache.write_refresh(self.refresh), "cache_write")
        cache = ms.TokenCache(root=self.root, protector=(lambda data: b"", fake_unprotect))
        assert_error(self, lambda: cache.write_refresh(self.refresh), "cache_write")
        self.assertEqual(self.files(), [])


@unittest.skipUnless(os.name == "nt" and hasattr(__import__("_winapi") if os.name == "nt" else None, "CreateJunction"),
                     "las junctions son de Windows")
class Junctions(Case):
    def junction(self, link, target):
        import _winapi
        _winapi.CreateJunction(target, link)

    def test_a_junction_in_the_chain_is_refused(self):
        real = tempfile.mkdtemp(prefix="sl-msauth-real-")
        self.addCleanup(shutil.rmtree, real, True)
        os.mkdir(os.path.join(self.root, "SyncLayer"))
        link = os.path.join(self.root, "SyncLayer", "planner")
        self.junction(link, real)
        assert_error(self, lambda: self.cache.write_refresh(self.refresh), "cache_link")
        assert_error(self, self.cache.read_refresh, "cache_link")
        assert_error(self, self.cache.logout, "cache_link")
        self.assertEqual(os.listdir(real), [])

    def test_a_junction_as_the_root_or_above_it_is_refused(self):
        real = tempfile.mkdtemp(prefix="sl-msauth-real-")
        self.addCleanup(shutil.rmtree, real, True)
        link = os.path.join(self.root, "enlace")
        self.junction(link, real)
        cache = ms.TokenCache(root=link, protector=FAKE)
        assert_error(self, lambda: cache.write_refresh(self.refresh), "cache_link")
        inner = os.path.join(real, "hijo")
        os.mkdir(inner)
        cache = ms.TokenCache(root=os.path.join(link, "hijo"), protector=FAKE)
        assert_error(self, lambda: cache.write_refresh(self.refresh), "cache_link")
        self.assertEqual(os.listdir(inner), [])

    def test_start_login_with_a_junction_in_the_chain_sends_no_request(self):
        real = tempfile.mkdtemp(prefix="sl-msauth-real-")
        self.addCleanup(shutil.rmtree, real, True)
        os.mkdir(os.path.join(self.root, "SyncLayer"))
        self.junction(os.path.join(self.root, "SyncLayer", "planner"), real)
        self.fake.script["devicecode"].append(self.dev_ok())
        assert_error(self, self.start_call, "cache_link")
        self.assertEqual(self.fake.log, [])
        self.assertEqual(os.listdir(real), [])

    def test_a_junction_named_like_a_cache_file_is_not_followed_or_removed(self):
        self.login()
        real = tempfile.mkdtemp(prefix="sl-msauth-real-")
        self.addCleanup(shutil.rmtree, real, True)
        path = os.path.join(self.folder(), "token.bin")
        os.remove(path)
        self.junction(path, real)
        assert_error(self, self.cache.read_refresh, "cache_link")
        self.assertEqual(self.cache.logout(), ())
        self.assertTrue(os.path.isdir(real))


class Interruptions(Case):
    def test_ctrl_c_during_the_write_leaves_no_temporary_file_and_no_cache(self):
        self.cache.write_refresh(self.refresh)
        before = sorted(os.listdir(self.folder()))
        with mock.patch.object(ui_config, "_replace", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                self.cache.write_refresh("N" + secrets.token_hex(30))
        self.assertEqual(sorted(os.listdir(self.folder())), before)
        self.assertEqual(self.cache.read_refresh(), self.refresh)

    def test_a_failed_write_leaves_no_temporary_file(self):
        for patch in (mock.patch.object(ui_config, "_replace", return_value=False),
                      mock.patch.object(ui_config, "_check_destination",
                                        side_effect=[None, ui_config.ConfigError("changed")])):
            with patch:
                assert_error(self, lambda: self.cache.write_refresh(self.refresh), "cache_write")
            if os.path.isdir(self.folder()):
                self.assertEqual(os.listdir(self.folder()), [])

    def test_a_chain_that_changes_before_the_replace_is_refused(self):
        self.cache.write_refresh(self.refresh)
        with mock.patch.object(self.cache, "_chain_clean", return_value=False):
            assert_error(self, lambda: self.cache.write_refresh("N" + secrets.token_hex(30)), "cache_write")
        self.assertEqual(sorted(os.listdir(self.folder())), ["token.bin"])
        self.assertEqual(self.cache.read_refresh(), self.refresh)


class C4Deadline(Case):
    """Criterio 4: con reloj inyectado el sondeo se detiene en LOGIN_DEADLINE (menor que RUN_TIMEOUT) con un error."""

    def test_the_poll_stops_at_the_deadline_with_an_error(self):
        self.start()
        begin = self.clock.t
        err = assert_error(self, self.poll, "login_timeout")
        self.assertIsNotNone(err)
        elapsed = self.clock.t - begin
        self.assertLessEqual(elapsed, ms.LOGIN_DEADLINE)
        self.assertGreaterEqual(elapsed, ms.LOGIN_DEADLINE - ms.INTERVAL_MAX)
        polls = [e for e in self.fake.log if e["kind"] == "token"]
        self.assertGreater(len(polls), 10)
        self.assertLessEqual(len(polls), ms.LOGIN_DEADLINE // ms.INTERVAL_MIN)
        self.assertLess(ms.LOGIN_DEADLINE, 580)
        self.assertTrue(os.path.exists(os.path.join(self.folder(), "pending.bin")))

    def test_the_deadline_bounds_every_request_too(self):
        self.start()
        begin = self.clock.t
        assert_error(self, self.poll, "login_timeout")
        for entry in self.fake.log[1:]:
            self.assertLessEqual(entry["deadline"], begin + ms.LOGIN_DEADLINE)
            self.assertLessEqual(entry["deadline"] - entry["now"], ms.REQUEST_DEADLINE)

    def test_a_short_code_lifetime_bounds_the_poll_below_the_deadline(self):
        self.start(expires_in=60)
        begin = self.clock.t
        assert_error(self, self.poll, "login_timeout")
        self.assertLessEqual(self.clock.t - begin, 60)

    def test_slow_down_adds_five_seconds_each_time(self):
        self.start()
        self.fake.script["token"].extend([oauth("authorization_pending"), oauth("slow_down"), oauth("authorization_pending"),
                                          oauth("slow_down"), self.tok_ok()])
        self.poll()
        self.assertEqual(self.clock.sleeps, [5, 5, 10, 10, 15])

    def test_the_interval_is_clamped_between_five_and_thirty_seconds(self):
        for interval, first in ((1, 5), (0, 5), (5, 5), (12, 12), (30, 30), (100, 30)):
            self.fake.script["devicecode"].append(self.dev_ok(interval=interval))
            ms.start_login(self.cfg, self.cache, transport=self.fake, clock=self.clock, wall=self.wall)
            self.assertEqual(self.cache.read_pending()["interval"], first)
            self.fake.script["token"].append(self.tok_ok())
            self.clock.sleeps.clear()
            self.poll()
            self.assertEqual(self.clock.sleeps, [first])
        self.assertEqual(ms.INTERVAL_MIN, 5)
        self.assertEqual(ms.INTERVAL_MAX, 30)

    def test_a_pending_file_with_a_hostile_interval_is_clamped(self):
        for value in (-5, 0, 3, 31, 10 ** 9):
            self.cache.write_pending(self.device, WALL0 + 900 + int(self.clock.t - 1000), value, TENANT, CLIENT)
            self.fake.script["token"].append(self.tok_ok())
            self.clock.sleeps.clear()
            self.poll()
            self.assertEqual(self.clock.sleeps, [min(max(value, 5), 30)])


class C5Limits(Case):
    """Criterio 5: cada peticion lleva plazo y tope; una respuesta inesperada falla cerrado con mensaje fijo."""

    def over(self, factory):
        return ms.HttpsTransport(factory, clock=self.clock)

    def start_over(self, factory):
        return ms.start_login(self.cfg, self.cache, transport=self.over(factory), clock=self.clock, wall=self.wall)

    def test_every_request_carries_a_timeout_a_cap_and_a_deadline(self):
        self.login()
        self.fake.script["token"].append(self.tok_ok())
        self.do_refresh()
        self.assertEqual([e["kind"] for e in self.fake.log], ["devicecode", "token", "token"])
        for entry in self.fake.log:
            self.assertIs(type(entry["timeout"]), int)
            self.assertTrue(0 < entry["timeout"] <= ms.CONNECT_READ_TIMEOUT)
            self.assertEqual(entry["max_bytes"], ms.TOKEN_RESPONSE_MAX)
            self.assertTrue(0 < entry["deadline"] - entry["now"] <= ms.REQUEST_DEADLINE)

    def test_the_transport_refuses_a_missing_or_excessive_limit(self):
        path = "/%s/oauth2/v2.0/token" % TENANT
        for timeout, cap in ((0, 10), (ms.CONNECT_READ_TIMEOUT + 1, 10), (None, 10), (15, 0), (15, ms.TOKEN_RESPONSE_MAX + 1),
                             (15, None), (True, 10), (15, True)):
            factory = Factory(Resp(200, b"{}"))
            assert_error(self, lambda: self.over(factory).send("POST", path, b"a=b", {}, timeout, cap, self.clock() + 30),
                         "bad_response")
            self.assertEqual(factory.log, [])
        for method, p, data, headers in (("GET", path, b"a=b", {}), ("POST", path, None, {}), ("POST", path, "a=b", {}),
                                         ("POST", path, b"a=b", None), ("POST", "/x/oauth2/v2.0/token", b"a", {}),
                                         ("POST", "/%s/oauth2/v2.0/other" % TENANT, b"a", {}),
                                         ("POST", "/%s/oauth2/v2.0/token?x=1" % TENANT, b"a", {}),
                                         ("POST", "/%s/oauth2/v2.0/token/" % TENANT, b"a", {}),
                                         ("POST", "//%s/oauth2/v2.0/token" % TENANT, b"a", {}), ("POST", 5, b"a", {})):
            factory = Factory(Resp(200, b"{}"))
            assert_error(self, lambda: self.over(factory).send(method, p, data, headers, 15, 100, self.clock() + 30),
                         "bad_response")
            self.assertEqual(factory.log, [])

    def test_an_expired_deadline_sends_nothing(self):
        factory = Factory(Resp(200, b"{}"))
        assert_error(self, lambda: self.over(factory).send("POST", "/%s/oauth2/v2.0/token" % TENANT, b"a=b", {}, 15, 100,
                                                          self.clock()), "timeout")
        self.assertEqual(factory.log, [])

    def test_an_answer_over_the_cap_fails_closed(self):
        for declared in (None, "auto"):
            factory = Factory(Resp(200, b"x" * (ms.TOKEN_RESPONSE_MAX + 1), length=declared))
            assert_error(self, lambda: self.start_over(factory), "too_big")
            self.assertTrue(factory.conns[0].closed)

    def test_an_answer_exactly_at_the_cap_is_read(self):
        pad = b" " * (ms.TOKEN_RESPONSE_MAX - 2)
        factory = Factory(Resp(200, b"{" + pad + b"}", length=None))
        assert_error(self, lambda: self.start_over(factory), "bad_response")  # leida entera: es un objeto sin campos

    def test_a_redirect_is_not_followed(self):
        for code in (301, 302, 303, 307, 308):
            factory = Factory(Resp(code, b"", length=None), Resp(200, b"{}"))
            assert_error(self, lambda: self.start_over(factory), "redirect")
            self.assertEqual(len(factory.log), 1)

    def test_other_statuses_fail_closed(self):
        for code in (201, 204, 401, 403, 404, 429, 500, 503):
            factory = Factory(Resp(code, body({"error": "x"})))
            assert_error(self, lambda: self.start_over(factory), "status")

    def test_a_bad_body_fails_closed(self):
        deep = b"[" * 40 + b"]" * 40
        for data, reason in ((b"", "bad_json"), (b"no es json", "bad_json"), (b'{"a":1,"a":2}', "bad_json"),
                             (b'{"a":NaN}', "bad_json"), (b'{"a":Infinity}', "bad_json"), (b"\xff\xfe", "bad_json"),
                             (b'{"a":' + deep + b"}", "bad_json"), (b"[]", "bad_response"), (b'"x"', "bad_response"),
                             (b"5", "bad_response"), (b"null", "bad_response"), (b"{}", "bad_response")):
            factory = Factory(Resp(200, data))
            assert_error(self, lambda: self.start_over(factory), reason)

    def test_network_errors_have_fixed_messages_and_no_context(self):
        import http.client
        import ssl
        for item, reason in ((("connect", ConnectionRefusedError("secreto " + self.refresh)), "connection"),
                             (("connect", TimeoutError("secreto")), "timeout"),
                             (("request", ssl.SSLError("secreto " + self.device)), "tls"),
                             (("response", http.client.BadStatusLine("secreto")), "connection"),
                             (("response", ValueError("secreto")), "bad_response")):
            factory = Factory(item)
            err = assert_error(self, lambda: self.start_over(factory), reason)
            self.assertNotIn("secreto", str(err) + repr(err))

    def test_a_drip_feed_fails_closed_with_a_timeout(self):
        factory = Factory(Resp(200, b" " * 20000, length=None, clock=self.clock, tick=10, step=100))
        assert_error(self, lambda: self.start_over(factory), "timeout")
        self.assertTrue(factory.conns[0].closed)

    def test_the_real_transport_reaches_the_factory_with_the_form_body(self):
        factory = Factory(Resp(200, body({"user_code": "ABCD1234", "device_code": self.device,
                                         "verification_uri": ms.VERIFICATION_URLS[1], "expires_in": 900})))
        result = self.start_over(factory)
        self.assertEqual(result.verification_uri, ms.VERIFICATION_URLS[1])
        entry = factory.log[0]
        self.assertEqual((entry["method"], entry["url"]), ("POST", "/%s/oauth2/v2.0/devicecode" % TENANT))
        self.assertEqual(entry["body"], ("client_id=%s&scope=https%%3A%%2F%%2Fgraph.microsoft.com%%2FTasks.ReadWrite%%20offline_access"
                                         % CLIENT).encode("ascii"))
        self.assertTrue(0 < entry["timeout"] <= ms.CONNECT_READ_TIMEOUT)
        self.assertEqual(self.cache.read_pending()["interval"], 5)

    def test_the_form_encoder(self):
        self.assertEqual(ms._form([("a", "b c"), ("d", "e&f=g%")]), b"a=b%20c&d=e%26f%3Dg%25")
        for bad in ([("A", "x")], [("a b", "x")], [("a", "ni\u00f1o")], [("a", 5)], [(5, "x")], [("", "x")]):
            assert_error(self, lambda: ms._form(bad), "bad_response")

    def test_an_unexpected_status_type_from_a_transport_fails_closed(self):
        class Odd:
            def send(self, *args):
                return "200", b"{}"

        assert_error(self, lambda: ms.start_login(self.cfg, self.cache, transport=Odd(), clock=self.clock, wall=self.wall),
                     "bad_response")


class C6Isolation(unittest.TestCase):
    def test_nothing_else_loads_the_module_and_the_launcher_is_untouched(self):
        for rel in (("tools", "ui_server.py"), ("tools", "sl_trello.py")):
            with open(os.path.join(ROOT, *rel), encoding="utf-8") as handle:
                self.assertNotIn("sl_msauth", handle.read(), rel)
        # c34: `sl_cli` (importacion diferida dentro de `_planner_run`) y el lanzador (solo nombra las variables, no importa nada del clon)
        # lo mencionan. `sl_cli` no lo importa a nivel de modulo (lo fija la unica importacion permitida de tests/test_c34_planner.py);
        # el lanzador no lo importa en NINGUN nodo (tambien dentro de funciones: ALLOWED_IMPORTS de tests/test_sl_launcher.py lo fija igual).
        with open(os.path.join(ROOT, "tools", "sl_cli.py"), encoding="utf-8") as handle:
            tree = ast.parse(handle.read())
        for node in tree.body:
            self.assertFalse(isinstance(node, ast.Import) and any(a.name.split(".")[0] == "sl_msauth" for a in node.names))
            self.assertFalse(isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[0] == "sl_msauth")
        with open(os.path.join(ROOT, "synclayer", "launcher.py"), encoding="utf-8") as handle:
            self.assertEqual(self.launcher_imports(handle.read()), [])

    @staticmethod
    def launcher_imports(source):
        """Importaciones de sl_msauth en CUALQUIER nodo del arbol (modulo o funcion)."""
        found = []
        for node in ast.walk(ast.parse(source)):
            if isinstance(node, ast.Import) and any(a.name.split(".")[0] == "sl_msauth" for a in node.names):
                found.append(node.lineno)
            elif isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[0] == "sl_msauth":
                found.append(node.lineno)
        return found

    def test_the_launcher_verifier_catches_an_import_inside_a_function(self):
        for text in ("import sl_msauth\n", "def f():\n    import sl_msauth\n", "def f():\n    from sl_msauth import x\n",
                     "class A:\n    def g(self):\n        import sl_msauth as m\n"):
            with self.subTest(text=text):
                self.assertTrue(self.launcher_imports(text))
        self.assertEqual(self.launcher_imports("import os\ndef f():\n    import json\n"), [])

    def test_only_the_known_modules_import_ctypes(self):
        users = []
        for name in sorted(os.listdir(TOOLS)):
            if name.endswith(".py"):
                with open(os.path.join(TOOLS, name), encoding="utf-8") as handle:
                    tree = ast.parse(handle.read())
                for node in ast.walk(tree):
                    if (isinstance(node, ast.Import) and any(a.name.split(".")[0] == "ctypes" for a in node.names)) or \
                            (isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[0] == "ctypes"):
                        users.append(name)
                        break
        self.assertEqual(users, ["sl_aztoken.py", "sl_cli.py", "sl_msauth.py", "ui_jobs.py"])


class Hardening(Case):
    """Escenarios de higiene de secretos y ciclo del pendiente, ejecutados sobre el modulo real (sin problemas) y sobre mutantes
    del texto del modulo (cada uno debe producir al menos un problema). Los marcos se inspeccionan como un traceback con locales."""

    def problems(self, m):
        found = []
        fake = FakeLogin(self.clock)
        cfg = m.MsConfig(TENANT, CLIENT)
        cache = m.TokenCache(root=self.root, protector=FAKE)
        pending_path = os.path.join(self.folder(), "pending.bin")
        secrets_ = (self.access, self.refresh, self.device)

        def start(**over):
            fake.script["devicecode"].append(self.dev_ok(**over))
            return m.start_login(cfg, cache, transport=fake, clock=self.clock, wall=self.wall)

        def poll(config=None):
            return m.poll_login(config or cfg, cache, transport=fake, clock=self.clock, sleep=self.clock.sleep, wall=self.wall)

        def refresh():
            return m.refresh(cfg, cache, transport=fake, clock=self.clock)

        def reset():
            for queue in fake.script.values():
                queue.clear()
            cache.logout()

        def raised(call):
            try:
                call()
            except m.MsAuthError as exc:
                return exc
            return None

        def leak(tag, exc):
            if exc is None:
                found.append("no lanzo: " + tag)
            elif any(s in frame_text(exc) for s in secrets_):
                found.append("fuga en los marcos: " + tag)

        def expect(tag, exc, reason):
            if exc is None or exc.reason != reason:
                found.append("motivo distinto: " + tag)

        # G: el inquilino es un GUID
        expect("tenant organizations", raised(lambda: m.MsConfig("organizations", CLIENT)), "bad_config")
        # H: una raiz de unidad sin componentes no vale
        drive_root = os.path.splitdrive(self.root)[0] + os.sep
        expect("raiz de unidad", raised(m.TokenCache(root=drive_root, protector=FAKE)._root_ok), "bad_cache_path")
        # E: con una raiz invalida no se pide nada a Microsoft
        reset()
        fake.script["devicecode"].append(self.dev_ok())
        bad = m.TokenCache(root="relativa", protector=FAKE)
        raised(lambda: m.start_login(cfg, bad, transport=fake, clock=self.clock, wall=self.wall))
        if fake.log:
            found.append("E: salio una peticion con la raiz invalida")
        fake.log.clear()
        # F(i): un inicio nuevo borra el pendiente anterior antes de pedir el codigo
        reset()
        start()
        seen = []
        original = fake.send

        def spy(*args):
            seen.append(os.path.exists(pending_path))
            return original(*args)

        fake.send = spy
        start()
        fake.send = original
        if seen != [False]:
            found.append("F(i): el pendiente anterior seguia al pedir el codigo")
        # F(ii): cualquier 200 (tambien defectuoso) y todo final terminal borran el pendiente; login_timeout lo conserva
        for obj in ({"access_token": self.access}, {"access_token": self.access, "refresh_token": "a b"}):
            reset()
            start()
            fake.script["token"].append(good(obj))
            raised(poll)
            if os.path.exists(pending_path):
                found.append("F(ii): un 200 defectuoso dejo el pendiente")
        reset()
        start()
        fake.script["token"].append(good({"access_token": self.access, "refresh_token": self.refresh}))
        poll()
        if os.path.exists(pending_path):
            found.append("F(ii): el exito dejo el pendiente")
        reset()
        start()
        expect("login_timeout", raised(poll), "login_timeout")
        if not os.path.exists(pending_path):
            found.append("F(ii): login_timeout borro el pendiente")
        # F(iii): el pendiente va atado al inquilino y al cliente
        reset()
        start()
        before = len(fake.log)
        expect("otro inquilino", raised(lambda: poll(m.MsConfig("99999999-2222-3333-4444-555555555555", CLIENT))),
               "pending_mismatch")
        if len(fake.log) != before or os.path.exists(pending_path):
            found.append("F(iii): con otro inquilino se pidio el token o quedo el pendiente")

        # N3a: los fallos transitorios y Ctrl+C conservan el pendiente; los terminales lo borran
        def pending_after(item):
            reset()
            start()
            fake.script["token"].append(item)
            try:
                poll()
            except BaseException:
                pass
            return os.path.exists(pending_path)

        for item in (m.MsAuthError("timeout"), m.MsAuthError("connection"), m.MsAuthError("tls"), (500, b"{}"),
                     (429, b"{}"), KeyboardInterrupt()):
            if not pending_after(item):
                found.append("N3a: un fallo transitorio borro el pendiente: " + repr(item)[:30])
        for item in (oauth("authorization_declined"), oauth("expired_token"), (200, b"no es json"), (302, b""),
                     m.MsAuthError("too_big")):
            if pending_after(item):
                found.append("N3a: un fallo terminal dejo el pendiente: " + repr(item)[:30])
        reset()
        start(expires_in=20)
        late_orig = fake.send

        def late(method, path, body_, headers, timeout, max_bytes, deadline):
            fake.send = late_orig
            self.clock.t = deadline + 1
            raise m.MsAuthError("timeout")

        fake.send = late
        expect("timeout tardio", raised(poll), "login_timeout")
        fake.send = late_orig
        if not os.path.exists(pending_path):
            found.append("N3a: el timeout del plazo propio borro el pendiente")
        # N3b: un pendiente escrito por otra consola entre la lectura y el borrado no se borra
        reset()
        start()
        other = FakeLogin(self.clock)
        other_device = "D" + secrets.token_hex(20)
        other.script["devicecode"].append(self.dev_ok(device_code=other_device))
        swap_orig = fake.send

        def swap(*args):
            fake.send = swap_orig
            m.start_login(cfg, cache, transport=other, clock=self.clock, wall=self.wall)
            return oauth("authorization_declined")

        fake.send = swap
        expect("declined con otra consola", raised(poll), "declined")
        fake.send = swap_orig
        if not os.path.exists(pending_path) or cache.read_pending()["device_code"] != other_device:
            found.append("N3b: se borro el pendiente de otra consola")
        # N5: una configuracion que no es MsConfig se rechaza antes de leer o borrar nada
        reset()
        start()
        for call in (lambda: m.poll_login(None, cache, transport=fake, clock=self.clock, sleep=self.clock.sleep,
                                          wall=self.wall),
                     lambda: m.refresh(None, cache, transport=fake, clock=self.clock)):
            try:
                call()
                found.append("N5: config None no lanzo")
            except m.MsAuthError as exc:
                expect("config None", exc, "bad_config")
            except Exception:
                found.append("N5: config None lanzo otra cosa")
        if not os.path.exists(pending_path):
            found.append("N5: config None borro el pendiente")
        # N2: la raiz de la cache en Windows es X: exacta (UNC y separadores mezclados no valen)
        if os.name == "nt":
            for bad_root in ("\\/servidor/recurso/x", "/\\servidor\\recurso\\x", "\\\\?\\C:\\x", "\\\\.\\C:\\x"):
                expect("raiz " + bad_root, raised(m.TokenCache(root=bad_root, protector=FAKE)._root_ok), "bad_cache_path")
        # N1: ni el cuerpo parcial de la respuesta del token queda en el marco de send (timeout y too_big)
        token_path = "/%s/oauth2/v2.0/token" % TENANT
        secret_bytes = self.access.encode("ascii")
        for tag, resp, cap in (("send timeout", Resp(200, secret_bytes, clock=self.clock, tick=40), m.TOKEN_RESPONSE_MAX),
                               ("send too_big", Resp(200, secret_bytes, length=None), 8)):
            t0 = self.clock.t
            transport = m.HttpsTransport(connection_factory=Factory(resp), clock=self.clock)
            leak(tag, raised(lambda: transport.send("POST", token_path, b"a=b", {}, 15, cap, self.clock() + 30)))
            self.clock.t = t0
        # A: ningun secreto en los marcos del traceback
        reset()
        fake.script["devicecode"].append(self.dev_ok(user_code="x"))
        leak("start con codigo malo", raised(lambda: m.start_login(cfg, cache, transport=fake, clock=self.clock,
                                                                  wall=self.wall)))
        fake.script["devicecode"].append(self.dev_ok())
        with mock.patch.object(ui_config, "_replace", return_value=False):
            leak("start con la cache sin escribir", raised(lambda: m.start_login(cfg, cache, transport=fake,
                                                                                 clock=self.clock, wall=self.wall)))
        reset()
        start()
        fake.script["token"].append(good({"access_token": self.access, "refresh_token": "a b"}))
        leak("poll 200 defectuoso", raised(poll))
        reset()
        start()
        pending = cache.read_pending()
        fake.script["token"].append((500, b"{}"))
        leak("_poll_token 500", raised(lambda: m._poll_token(cfg, fake, cache, pending, self.clock, self.clock.sleep,
                                                             self.wall)))
        pending = None
        reset()
        start()
        fake.script["token"].append(good({"access_token": self.access, "refresh_token": self.refresh}))
        poll()
        for tag, item in (("refresh 500", (500, self.refresh.encode("ascii"))),
                          ("refresh 200 defectuoso", good({"access_token": "a b", "refresh_token": self.refresh})),
                          ("refresh json roto", (200, b"{" + self.access.encode("ascii") + b"}")),
                          ("refresh sin json de objeto", (200, b"[\"" + self.access.encode("ascii") + b"\"]"))):
            fake.script["token"].append(item)
            leak(tag, raised(refresh))
        fake.script["token"].append(good({"access_token": self.access, "refresh_token": self.refresh}))
        with mock.patch.object(ui_config, "_replace", return_value=False):
            leak("refresh con la cache sin escribir", raised(refresh))
        with mock.patch.object(ui_config, "_replace", return_value=False):
            leak("write_refresh", raised(lambda: cache.write_refresh(self.refresh)))
        cache._put("token.bin", json.dumps({"v": 1, "refresh_token": self.refresh, "x": 1}).encode("ascii"))
        leak("read_refresh con la forma mala", raised(cache.read_refresh))
        reset()
        cache._put("pending.bin", json.dumps({"v": 1, "device_code": self.device}).encode("ascii"))
        leak("read_pending con la forma mala", raised(cache.read_pending))
        reset()
        return found

    def test_the_module_has_no_problems(self):
        self.assertEqual(self.problems(ms), [])

    def test_the_scenarios_see_a_leak_in_a_module_frame(self):
        """Control del detector: un marco del modulo con el secreto en un local se detecta."""
        src = "def f(s):\n    secreto = s\n    raise MsAuthError('bad_response')\n"
        mod = load_mutant(module_text() + "\n" + src)
        exc = None
        try:
            mod.f(self.refresh)
        except mod.MsAuthError as caught:
            exc = caught
        self.assertIn(self.refresh, frame_text(exc))

    MUTANTS = {
        "G tenant organizations": ('_TENANT_RE = re.compile(_GUID + r"\\Z")',
                                   '_TENANT_RE = re.compile(r"(?:" + _GUID + r"|organizations)\\Z")'),
        "H raiz sin componentes": (" or not parts or any(", " or any("),
        "E sin carpeta antes de la red": ('    if cache._folder(True) is None:\n        raise MsAuthError("cache_write")\n', ""),
        "F(i) no borra el pendiente anterior": ('        raise MsAuthError("cache_write")\n    _quiet_clear(cache)\n',
                                                '        raise MsAuthError("cache_write")\n'),
        "F(ii) solo borra en error de OAuth": ('        if finished and failure not in _KEEP_PENDING:',
                                               '        if failure in ("declined", "expired", "bad_code", "oauth_error"):'),
        "N3a solo login_timeout conserva": ('_KEEP_PENDING = frozenset(("login_timeout", "timeout", "connection", "tls", '
                                            '"status"))', '_KEEP_PENDING = frozenset(("login_timeout",))'),
        "N3a conserva todo": ('_KEEP_PENDING = frozenset(("login_timeout", "timeout", "connection", "tls", "status"))',
                              '_KEEP_PENDING = frozenset(REASONS)'),
        "N3a Ctrl+C borra": ("        if finished and failure not in _KEEP_PENDING:", "        if failure not in _KEEP_PENDING:"),
        "N3a timeout del plazo propio": ('if post_failure == "timeout" and clock() >= deadline:', "if False:"),
        "N3b borra sin atar identidad": ("_quiet_clear(cache, seen)", "_quiet_clear(cache)"),
        "N5 poll sin comprobar config": ('    if type(config) is not MsConfig:\n        raise MsAuthError("bad_config")\n'
                                         '    net = HttpsTransport(clock=clock) if transport is None else transport\n'
                                         '    pending, seen =', '    net = HttpsTransport(clock=clock) if transport is None else transport\n'
                                         '    pending, seen ='),
        "N5 refresh sin comprobar config": ('    if type(config) is not MsConfig:\n        raise MsAuthError("bad_config")\n'
                                            '    net = HttpsTransport(clock=clock) if transport is None else transport\n'
                                            '    fields = None\n', '    net = HttpsTransport(clock=clock) if transport is None '
                                            'else transport\n    fields = None\n'),
        "N2 unidad sin forma X:": ("            drive_bad = _DRIVE_RE.match(drive) is None\n", "            drive_bad = not drive\n"),
        "N1 send no anula chunk ni response": ("            chunk = None\n            response = None\n", ""),
        "F(iii) sin atar inquilino": ('if pending["tenant"] != config.tenant.lower() or pending["client_id"] != '
                                      'config.client_id.lower():', "if False:"),
        "A _post sin limpiar": ("    finally:\n        fields = None\n        payload = None\n        headers = None\n"
                                "        data = None\n        value = None\n", "    finally:\n        pass\n"),
        "A _poll_token sin limpiar": ("    finally:\n        fields = None\n        obj = None\n        access = None\n"
                                      "        refresh_token = None\n        pending = None\n", "    finally:\n        pass\n"),
        "A refresh sin limpiar": ("    finally:\n        fields = None\n        obj = None\n        old = None\n"
                                  "        access = None\n        new = None\n", "    finally:\n        pass\n"),
        "A start_login sin limpiar": ("    finally:\n        obj = None\n        device_code = None\n",
                                      "    finally:\n        pass\n"),
        "A poll_login sin limpiar": ("        pending = None\n        if finished and", "        if finished and"),
        "A _put sin limpiar": [("        finally:\n            plain = None\n            blob = None\n",
                                "        finally:\n            pass\n"),
                               ("            blob = protect(plain)\n            plain = None\n",
                                "            blob = protect(plain)\n")],
        "A write_refresh sin limpiar": ("        finally:\n            refresh_token = None\n", "        finally:\n            pass\n"),
        "A read_refresh sin limpiar": ("        finally:\n            plain = None\n            value = None\n"
                                       "            token = None\n", "        finally:\n            pass\n"),
        "A read_pending sin limpiar": ("        finally:\n            plain = None\n            value = None\n"
                                       "            pending = None\n", "        finally:\n            pass\n"),
    }

    def test_every_mutant_is_caught_by_the_scenarios(self):
        text = module_text()
        for name, spec in sorted(self.MUTANTS.items()):
            with self.subTest(mutant=name):
                mutated = text
                for old, new in (spec if isinstance(spec, list) else [spec]):
                    self.assertEqual(mutated.count(old), 1, name)
                    mutated = mutated.replace(old, new)
                self.root = tempfile.mkdtemp(prefix="sl-msauth-mut-")
                self.addCleanup(shutil.rmtree, self.root, True)
                self.assertNotEqual(self.problems(load_mutant(mutated)), [], name)

    @unittest.skipUnless(os.name == "nt", "DPAPI solo existe en Windows")
    def test_dpapi_buffers_are_zeroed_before_they_are_released(self):
        import ctypes
        plain = self.refresh.encode("ascii")
        calls = []
        real = ctypes.memset

        def spy(dst, value, count):
            addr = dst.value if isinstance(dst, ctypes.c_void_p) else ctypes.addressof(dst)
            calls.append((value, count, ctypes.string_at(addr, count)))
            return real(dst, value, count)

        def run(module):
            del calls[:]
            with mock.patch("ctypes.memset", spy):
                blob = module._dpapi_protect(plain)
                protect_calls = list(calls)
                del calls[:]
                got = module._dpapi_unprotect(blob)
                return got, protect_calls, list(calls)

        got, protect_calls, unprotect_calls = run(ms)
        self.assertEqual(got, plain)
        for seen in (protect_calls, unprotect_calls):
            self.assertTrue(all(value == 0 for value, _count, _data in seen))
            self.assertIn(plain, [data for _v, _c, data in seen])
        self.assertGreaterEqual(len(protect_calls), 2)
        self.assertGreaterEqual(len(unprotect_calls), 2)
        mutant = load_mutant(module_text().replace("ctypes.memset(", "(lambda *a: None)("))
        got, protect_calls, unprotect_calls = run(mutant)
        self.assertEqual(got, plain)
        self.assertEqual(protect_calls + unprotect_calls, [])


# ---------------------------------------------------------------------------------------------------------------------
# Verificador estatico (defensa en profundidad: se esquiva) con mutantes EJECUTADOS

_OS_ALLOWED = {"lstat", "path", "name", "sep", "mkdir", "unlink", "environ"}
_BAD_MODULES = {"urllib", "logging", "subprocess", "shutil", "socket", "pickle", "marshal", "requests", "msal", "tempfile",
                "tkinter", "webbrowser", "sys", "warnings", "getpass", "importlib"}
_BAD_CALLS = {"print", "input", "exec", "eval", "compile", "__import__", "open", "breakpoint"}
_BAD_ATTRS = {"CERT_NONE", "_create_unverified_context", "check_hostname", "verify_mode", "HTTPConnection", "urlopen",
              "ProxyHandler", "getproxies", "stdout", "stderr"}


class _Visitor(ast.NodeVisitor):
    def __init__(self):
        self.funcs = []
        self.handlers = 0
        self.problems = []
        self.https = []
        self.bearer = []

    def add(self, text, node):
        self.problems.append("%s (linea %d)" % (text, getattr(node, "lineno", 0)))

    @property
    def fn(self):
        return self.funcs[-1] if self.funcs else None

    def visit_FunctionDef(self, node):
        self.funcs.append(node.name)
        self.generic_visit(node)
        self.funcs.pop()

    def visit_ExceptHandler(self, node):
        self.handlers += 1
        self.generic_visit(node)
        self.handlers -= 1

    def visit_Raise(self, node):
        if self.handlers:
            self.add("raise dentro de un except", node)
        if node.cause is not None:
            self.add("raise ... from", node)
        self.generic_visit(node)

    def visit_Import(self, node):
        for alias in node.names:
            self.module(alias.name, node)

    def visit_ImportFrom(self, node):
        self.module(node.module or "", node)

    def module(self, name, node):
        top = name.split(".")[0]
        if top in _BAD_MODULES:
            self.add("importa " + top, node)
        if top == "ctypes" and self.fn not in ("_dpapi_protect", "_dpapi_unprotect"):
            self.add("ctypes fuera de las dos funciones de DPAPI", node)
        if top == "os" and name != "os":
            self.add("importa un submodulo de os", node)

    def visit_Name(self, node):
        if node.id == "ctypes" and self.fn not in ("_dpapi_protect", "_dpapi_unprotect"):
            self.add("nombre ctypes fuera de las dos funciones de DPAPI", node)
        if node.id in ("environ", "getenv") and self.fn != "_read_env":
            self.add("environ fuera de _read_env", node)
        if node.id == "urllib":
            self.add("urllib", node)
        self.generic_visit(node)

    def visit_Attribute(self, node):
        base = node.value
        if isinstance(base, ast.Name) and base.id == "os":
            if node.attr == "environ" or node.attr.startswith("getenv"):
                if self.fn != "_read_env":
                    self.add("os.%s fuera de _read_env" % node.attr, node)
            elif node.attr not in _OS_ALLOWED:
                self.add("os.%s no permitido" % node.attr, node)
            elif node.attr == "mkdir" and self.fn != "_make_folder":
                self.add("os.mkdir fuera de _make_folder", node)
            elif node.attr == "unlink" and self.fn != "_remove_owned":
                self.add("os.unlink fuera de _remove_owned", node)
        if node.attr in _BAD_ATTRS:
            self.add("atributo " + node.attr, node)
        if node.attr == "HTTPSConnection":
            self.https.append(node)
        self.generic_visit(node)

    def visit_Call(self, node):
        func = node.func
        if isinstance(func, ast.Name) and func.id in _BAD_CALLS:
            self.add("llamada a " + func.id, node)
        if isinstance(func, ast.Attribute) and func.attr == "HTTPSConnection":
            first = node.args[0] if node.args else None
            if not (isinstance(first, ast.Name) and first.id == "LOGIN_HOST") or self.fn != "_default_connection":
                self.add("HTTPSConnection sin LOGIN_HOST o fuera de _default_connection", node)
        self.generic_visit(node)

    def visit_Constant(self, node):
        if isinstance(node.value, str) and "Bearer" in node.value and not self.is_doc(node):
            self.bearer.append((self.fn, node))

    def is_doc(self, node):
        return node.lineno in getattr(self, "docs", ())


def static_problems(text):
    tree = ast.parse(text)
    visitor = _Visitor()
    visitor.docs = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.ClassDef, ast.Module)) and node.body \
                and isinstance(node.body[0], ast.Expr) and isinstance(node.body[0].value, ast.Constant) \
                and isinstance(node.body[0].value.value, str):
            visitor.docs.add(node.body[0].value.lineno)
    visitor.visit(tree)
    problems = list(visitor.problems)
    if len(visitor.https) != 1:
        problems.append("debe haber un solo HTTPSConnection y hay %d" % len(visitor.https))
    if [fn for fn, _ in visitor.bearer] != ["bearer_header"]:
        problems.append("'Bearer' debe aparecer una sola vez, en bearer_header")
    names = set(n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef))
    for required in ("_read_env", "_make_folder", "_remove_owned", "_dpapi_protect", "_dpapi_unprotect", "bearer_header"):
        if required not in names:
            problems.append("falta " + required)
    return problems


class Static(unittest.TestCase):
    def test_the_module_passes(self):
        self.assertEqual(static_problems(module_text()), [])

    def test_the_module_is_ascii_with_lf_and_no_hidden_characters(self):
        with open(MODULE_PATH, "rb") as handle:
            data = handle.read().replace(b"\r\n", b"\n")   # core.autocrlf deja el checkout en CRLF (como en test_sl_dash)
        self.assertTrue(all(b < 128 for b in data))
        self.assertNotIn(b"\r", data)

    def test_the_mutants_are_detected(self):
        text = module_text()
        mutants = {
            "second HTTPSConnection": text + "\n\ndef extra():\n    return http.client.HTTPSConnection('x', 443)\n",
            "HTTPSConnection with another host": text.replace("HTTPSConnection(LOGIN_HOST", "HTTPSConnection('otro'"),
            "urllib import": "import urllib.request\n" + text,
            "urllib name": text + "\nx = urllib\n",
            "environ outside": text + "\ndef leak():\n    return os.environ.get('X')\n",
            "getenv outside": text + "\ndef leak():\n    return os.getenv('X')\n",
            "ctypes outside": text + "\ndef leak():\n    import ctypes\n    return ctypes\n",
            "ctypes at module level": "import ctypes\n" + text,
            "ctypes in a third function": text + "\ndef other():\n    from ctypes import wintypes\n",
            "print": text + "\ndef p():\n    print('x')\n",
            "logging": "import logging\n" + text,
            "stdout": text + "\ndef p():\n    sys.stdout.write('x')\n",
            "raise in except": text + "\ndef r():\n    try:\n        pass\n    except ValueError:\n        raise MsAuthError('x')\n",
            "bare raise": text + "\ndef r():\n    try:\n        pass\n    except ValueError:\n        raise\n",
            "raise from": text + "\ndef r(e):\n    raise MsAuthError('x') from e\n",
            "mkdir outside": text + "\ndef m(p):\n    os.mkdir(p)\n",
            "unlink outside": text + "\ndef m(p):\n    os.unlink(p)\n",
            "remove": text + "\ndef m(p):\n    os.remove(p)\n",
            "open": text + "\ndef m(p):\n    return open(p)\n",
            "second Bearer": text + "\nB = 'Bearer ' + 'x'\n",
            "no verification": text.replace("ssl.create_default_context()", "ssl._create_unverified_context()"),
            "check_hostname off": text.replace("context.keylog_filename = None", "context.check_hostname = False"),
            "proxy": text + "\nP = request.urlopen\n",
            "subprocess": "import subprocess\n" + text,
            "http plain": text + "\ndef h():\n    return http.client.HTTPConnection('x')\n",
        }
        for name, mutant in mutants.items():
            with self.subTest(mutant=name):
                self.assertNotEqual(static_problems(mutant), [], name)

    def test_a_clean_extra_function_is_not_flagged(self):
        self.assertEqual(static_problems(module_text() + "\ndef harmless(x):\n    return x + 1\n"), [])

    def test_the_helpers_names_are_exactly_the_documented_ones(self):
        tree = ast.parse(module_text())
        dpapi = [n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and any(
            isinstance(m, (ast.Import, ast.ImportFrom)) and (getattr(m, "module", None) or m.names[0].name).startswith("ctypes")
            for m in ast.walk(n))]
        self.assertEqual(sorted(set(dpapi)), ["_dpapi_protect", "_dpapi_unprotect"])


# ---------------------------------------------------------------------------------------------------------------------
# Hook de eventos del interprete (subproceso)

WRAPPER = '''
import json, os, runpy, sys
script = sys.argv[1]
events = []
live = [True]
WATCH = {"os.remove", "os.rename", "os.rmdir", "os.mkdir", "os.chmod", "os.chown", "os.truncate", "os.link", "os.symlink",
         "os.utime", "subprocess.Popen", "os.system", "os.exec", "os.spawn", "os.startfile", "os.posix_spawn",
         "shutil.rmtree", "shutil.move", "shutil.copyfile", "shutil.copytree", "ctypes.dlopen", "ctypes.dlsym"}
NET = ("socket.__new__", "socket.connect", "socket.getaddrinfo", "socket.bind", "socket.gethostbyname", "socket.gethostbyaddr",
       "socket.sendto", "socket.sendmsg", "urllib.Request", "http.client.connect")
MASK = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_APPEND | os.O_TRUNC


def hook(event, args):
    if not live[0]:
        return
    if event == "open":
        flags = args[2]
        if isinstance(flags, int) and flags & MASK:
            events.append([event, str(args[0])])
    elif event in NET:
        events.append([event, str(args[1]) if len(args) > 1 else ""])
    elif event in WATCH:
        events.append([event] + [str(a) for a in args[:2]])


sys.addaudithook(hook)
sys.argv = [script] + sys.argv[2:]
code = 0
try:
    runpy.run_path(script, run_name="__main__")
except SystemExit as exc:
    code = exc.code
live[0] = False
sys.stderr.write("AUDIT:" + json.dumps(events) + "\\n")
sys.stderr.flush()
sys.exit(code)
'''

CHILD = '''
import json, sys
here, tools, mode, root = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
sys.path.insert(0, here)
sys.path.insert(0, tools)
import sl_msauth as ms
import test_sl_msauth as t

if mode == "flow":
    clock = t.Clock()
    fake = t.FakeLogin(clock)
    cfg = ms.MsConfig(t.TENANT, t.CLIENT)
    cache = ms.TokenCache(root=root, protector=t.FAKE)
    wall = lambda: t.WALL0 + (clock.t - 1000.0)
    fake.script["devicecode"].append(t.good({"user_code": "ABCD1234", "device_code": "D" + "1" * 30,
                                            "verification_uri": ms.VERIFICATION_URLS[0], "expires_in": 900, "interval": 5}))
    ms.start_login(cfg, cache, transport=fake, clock=clock, wall=wall)
    fake.script["token"].append(t.good({"access_token": "A" + "2" * 30, "refresh_token": "R" + "3" * 40}))
    ms.poll_login(cfg, cache, transport=fake, clock=clock, sleep=clock.sleep, wall=wall)
    fake.script["token"].append(t.good({"access_token": "A" + "4" * 30, "refresh_token": "R" + "5" * 40}))
    ms.refresh(cfg, cache, transport=fake, clock=clock)
    ms.logout(cache)
    print(json.dumps(len(fake.log)))
else:
    import http.client
    port = int(sys.argv[5])
    factory = lambda timeout: http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    transport = ms.HttpsTransport(factory)
    import time
    try:
        transport.send("POST", "/%s/oauth2/v2.0/token" % t.TENANT, b"a=b", {}, 5, 1000, time.monotonic() + 10)
    except ms.MsAuthError as exc:
        print(json.dumps(exc.reason))
'''


class Audited(unittest.TestCase):
    """El flujo completo (codigo, sondeo, renovacion, salida) con la proteccion simulada no abre red, no lanza procesos, no usa
    ctypes y solo escribe dentro de la carpeta inyectada. El control positivo demuestra que el hook ve la red cuando el
    transporte real se dirige a 127.0.0.1 (a un puerto cerrado)."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="sl-msauth-aud-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.cache_root = os.path.join(self.tmp, "cache")
        os.mkdir(self.cache_root)
        for name, text in (("wrapper.py", WRAPPER), ("child.py", CHILD)):
            with open(os.path.join(self.tmp, name), "w", encoding="utf-8", newline="\n") as handle:
                handle.write(text)

    def run_child(self, *args):
        env = dict(os.environ)
        env["HOME"] = self.tmp
        env["USERPROFILE"] = self.tmp
        proc = subprocess.run([sys.executable, "-I", "-B", os.path.join(self.tmp, "wrapper.py"),
                               os.path.join(self.tmp, "child.py"), HERE, TOOLS] + list(args), cwd=self.tmp, env=env,
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120)
        lines = proc.stderr.decode("utf-8").splitlines()
        marks = [line for line in lines if line.startswith("AUDIT:")]
        self.assertEqual(len(marks), 1, lines)
        return proc, json.loads(marks[0][len("AUDIT:"):])

    def closed_port(self):
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            return sock.getsockname()[1]

    def inside(self, path):
        return os.path.normcase(os.path.abspath(path)).startswith(os.path.normcase(self.cache_root) + os.sep)

    def test_the_flow_opens_no_network_no_process_no_ctypes_and_writes_only_in_the_injected_folder(self):
        proc, events = self.run_child("flow", self.cache_root)
        self.assertEqual(proc.returncode, 0, proc.stderr.decode("utf-8")[-2000:])
        self.assertEqual(json.loads(proc.stdout.decode("utf-8")), 3)
        self.assertEqual([e for e in events if e[0].startswith(("socket.", "http.", "urllib.", "subprocess.", "ctypes.",
                                                                "os.system", "os.exec", "os.spawn"))], [])
        self.assertGreater(len(events), 5)
        for event in events:
            if event[0] == "os.rename":
                self.assertTrue(self.inside(event[1]) and self.inside(event[2]), event)
            else:
                self.assertTrue(self.inside(event[1]) or os.path.normcase(os.path.abspath(event[1])) ==
                                os.path.normcase(os.path.join(self.cache_root, "SyncLayer")) or
                                os.path.normcase(os.path.abspath(event[1])) ==
                                os.path.normcase(os.path.join(self.cache_root, "SyncLayer", "planner")), event)
        kinds = set(e[0] for e in events)
        self.assertTrue(kinds <= {"open", "os.rename", "os.mkdir", "os.remove"}, kinds)
        self.assertEqual(sorted(os.listdir(os.path.join(self.cache_root, "SyncLayer", "planner"))), [])

    def test_positive_control_the_hook_sees_a_connection_to_a_closed_local_port(self):
        proc, events = self.run_child("net", self.cache_root, str(self.closed_port()))
        self.assertEqual(proc.returncode, 0, proc.stderr.decode("utf-8")[-2000:])
        self.assertIn(json.loads(proc.stdout.decode("utf-8")), ("connection", "timeout"))
        self.assertTrue([e for e in events if e[0].startswith("socket.")], events)
        self.assertEqual([e for e in events if e[0] == "open"], [])


if __name__ == "__main__":
    unittest.main()
