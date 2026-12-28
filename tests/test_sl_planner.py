"""Pruebas de tools/sl_planner.py (tarjeta c35): errores, verificador estatico, transporte HTTP, cliente y motor de escritura
con un servicio simulado en proceso (`FakePlanner`). Ninguna prueba abre un socket ni usa una credencial literal: el token se
genera en cada corrida."""

import ast
import json
import os
import pickle
import re
import secrets
import ssl
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import sl_msauth as ms  # noqa: E402
import sl_planner as sp  # noqa: E402
import sl_plannermap as pm  # noqa: E402
import test_sl_trello as tt  # noqa: E402

MODULE_PATH = os.path.join(ROOT, "tools", "sl_planner.py")
PLAN = "P" * 28
BUCKET = "B" * 28
OTHER_BUCKET = "O" * 28
TID = "t%027d" % 1
TASK_PATH = "/v1.0/planner/tasks/" + TID
DETAILS_PATH = TASK_PATH + "/details"
LIST_PATH = "/v1.0/planner/buckets/%s/tasks" % BUCKET
row = tt.row
notes_release = tt.notes_release
Clock = tt.Clock


def fresh_token():
    """Token de acceso de prueba GENERADO en cada corrida (nunca un literal)."""
    return "T" + secrets.token_hex(24)


def module_text():
    with open(MODULE_PATH, encoding="utf-8") as handle:
        return handle.read()


def assert_planner(case, call, reason):
    with case.assertRaises(sp.PlannerError) as ctx:
        call()
    err = ctx.exception
    case.assertEqual(err.reason, reason)
    case.assertEqual(str(err), sp._MESSAGES[reason])
    case.assertIsNone(err.__context__)
    case.assertIsNone(err.__cause__)
    return err


class Constants(unittest.TestCase):
    def test_the_table_of_limits(self):
        self.assertEqual(sp.API_HOST, "graph.microsoft.com")
        self.assertEqual(sp.CONNECT_READ_TIMEOUT, 15)
        self.assertEqual(sp.REQUEST_DEADLINE, 30)
        self.assertEqual(sp.INVOCATION_DEADLINE, 300)
        self.assertLess(sp.INVOCATION_DEADLINE, 580)  # RUN_TIMEOUT del lanzador
        self.assertEqual(sp.RESPONSE_MAX, 1024 * 1024)
        self.assertEqual(sp.LIST_RESPONSE_MAX, 8 * 1024 * 1024)
        self.assertEqual((sp.PAGES_MAX, sp.TASKS_SUSPECT, sp.MAX_REQUESTS), (20, 200, 1100))
        self.assertEqual(sp.RETRY_429, (2, 4, 8))
        self.assertEqual(sp.MIN_INTERVAL, 0.25)

    def test_the_codec_limits_are_the_ones_of_the_codec_module(self):
        self.assertEqual(sp.DESCRIPTION_MAX, pm.DESCRIPTION_MAX)


class Errors(unittest.TestCase):
    def test_every_reason_has_one_fixed_message(self):
        self.assertEqual(len(set(sp.REASONS)), len(sp.REASONS))
        self.assertEqual(set(sp.REASONS), set(sp._MESSAGES))
        texts = set()
        for reason in sp.REASONS:
            err = sp.PlannerError(reason)
            self.assertEqual((err.reason, str(err)), (reason, sp._MESSAGES[reason]))
            self.assertTrue(str(err).isascii())
            self.assertNotIn("%", str(err))
            self.assertNotIn("{", str(err))
            texts.add(str(err))
        self.assertEqual(len(texts), len(sp.REASONS))  # un texto por motivo

    def test_the_three_closed_failures_have_their_own_texts(self):
        for reason, code in (("unauthorized", "401"), ("precondition", "412"), ("conflict", "409")):
            self.assertIn(code, sp._MESSAGES[reason])
            self.assertIn(reason, sp.HALTING)

    def test_the_error_survives_pickle(self):
        for reason in sp.REASONS:
            back = pickle.loads(pickle.dumps(sp.PlannerError(reason)))
            self.assertIs(type(back), sp.PlannerError)
            self.assertEqual((back.reason, str(back)), (reason, sp._MESSAGES[reason]))

    def test_unknown_reason_is_refused(self):
        with self.assertRaises(KeyError):
            sp.PlannerError("nope")

    def test_no_raise_inside_an_except_handler(self):
        self.assertEqual(tt.raise_in_except_problems(module_text()), [])


FORBIDDEN_NAMES = {"os", "urllib", "socket", "print", "logging", "subprocess", "eval", "exec", "__import__", "getattr",
                   "setattr", "delattr", "globals", "locals", "vars", "compile", "open", "input", "breakpoint"}
FORBIDDEN_ATTRS = {"_create_unverified_context", "_create_default_https_context", "check_hostname", "verify_mode",
                   "set_tunnel", "CERT_NONE", "environ", "getenv", "system", "popen", "urlopen", "gi_frame",
                   "cr_frame", "ag_frame", "tb_frame", "f_globals", "f_builtins", "f_locals", "f_back",
                   "socket", "os", "sys", "modules", "SSLContext", "_create_stdlib_context"}
ALLOWED_IMPORTS = {"hashlib", "http.client", "json", "re", "ssl", "time", "unicodedata", "sl_plannermap", "sl_msauth"}
MSAUTH_ATTRS = {"MsCredentials", "bearer_header", "MsAuthError"}
TRANSPORT_FUNC = "_default_connection"
AUTH_FUNC = "_auth_header"


def planner_problems(text):
    """Defensa en profundidad (se esquiva): la garantia de TLS es la prueba de comportamiento de _tls_context."""
    tree = ast.parse(text)
    problems = []
    auth_defs = [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == AUTH_FUNC]
    if len(auth_defs) != 1 or auth_defs[0] not in tree.body:
        problems.append("_auth_header no es unico a nivel de modulo")

    def visit(node, funcs):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name not in ALLOWED_IMPORTS:
                    problems.append("import no permitido: " + alias.name)
                if alias.asname is not None:
                    problems.append("import con alias: " + alias.name)
        elif isinstance(node, ast.ImportFrom):
            problems.append("from-import no permitido")
        elif isinstance(node, ast.Name):
            if node.id in FORBIDDEN_NAMES:
                problems.append("nombre prohibido: " + node.id)
            if node.id.startswith("__") and node.id.endswith("__") and node.id != "__slots__":
                problems.append("nombre dunder: " + node.id)
            if node.id in ("HTTPConnection", "HTTPSConnection"):
                problems.append("conexion fuera de la fabrica: " + node.id)
        elif isinstance(node, ast.Attribute):
            if node.attr in FORBIDDEN_ATTRS:
                problems.append("atributo prohibido: " + node.attr)
            if node.attr.startswith("__") and node.attr != "__init__":
                problems.append("atributo dunder: " + node.attr)
            if isinstance(node.value, ast.Name) and node.value.id == "sl_msauth":
                if node.attr not in MSAUTH_ATTRS:
                    problems.append("atributo de sl_msauth no permitido: " + node.attr)
                if node.attr == "bearer_header" and funcs[-1:] != [AUTH_FUNC]:
                    problems.append("bearer_header fuera de _auth_header")
            if isinstance(node.value, ast.Name) and node.value.id == "http" and node.attr != "client":
                problems.append("atributo de http no permitido: " + node.attr)
            if isinstance(node.value, ast.Name) and node.value.id == "ssl" and (
                    node.attr.startswith("_") or node.attr.startswith("PROTOCOL_")):
                problems.append("atributo de ssl no permitido: " + node.attr)
            if node.attr in ("HTTPConnection", "HTTPSConnection") and funcs[-1:] != [TRANSPORT_FUNC]:
                problems.append("conexion fuera de la fabrica: " + node.attr)
            if node.attr == "_token":
                problems.append("lectura del token de acceso: _token")
        elif isinstance(node, ast.Call):
            func = node.func
            name = func.attr if isinstance(func, ast.Attribute) else (func.id if isinstance(func, ast.Name) else None)
            if name == "HTTPSConnection":
                first = node.args[0] if node.args else None
                if not (isinstance(first, ast.Name) and first.id == "API_HOST"):
                    problems.append("HTTPSConnection sin el literal API_HOST")
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            if "Authorization" in node.value or "Bearer" in node.value:
                problems.append("palabra de cabecera de autorizacion: " + node.value)
        for child in ast.iter_child_nodes(node):
            visit(child, funcs + [node.name] if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) else funcs)

    visit(tree, [])
    return problems


class Static(unittest.TestCase):
    def test_the_module_is_clean(self):
        self.assertEqual(planner_problems(module_text()), [])

    def test_the_verifier_catches_mutants(self):
        base = module_text()
        mutants = {
            "import os\n": "import no permitido: os",
            "import urllib.request\n": "import no permitido: urllib.request",
            "import socket\n": "import no permitido: socket",
            "import sl_trello\n": "import no permitido: sl_trello",
            "import sl_boardmap\n": "import no permitido: sl_boardmap",
            "import sl_product\n": "import no permitido: sl_product",
            "from os import path\n": "from-import",
            "import json as j\n": "import con alias: json",
            "print('x')\n": "nombre prohibido: print",
            "x = __import__('os')\n": "nombre prohibido: __import__",
            "x = open('f')\n": "nombre prohibido: open",
            "import ssl\nc = ssl.create_default_context()\nc.check_hostname = False\n": "atributo prohibido: check_hostname",
            "import ssl\nx = ssl.CERT_NONE\n": "atributo prohibido: CERT_NONE",
            "import ssl\nx = ssl.PROTOCOL_TLS\n": "atributo de ssl no permitido: PROTOCOL_TLS",
            "x = conn.set_tunnel('h')\n": "atributo prohibido: set_tunnel",
            "import http.client\nx = http.client.HTTPSConnection('example.com', 443)\n": "HTTPSConnection sin el literal API_HOST",
            "import http.client\nx = http.client.HTTPConnection(API_HOST)\n": "conexion fuera de la fabrica",
            "import http.client\ndef f():\n    return http.client.HTTPSConnection\n": "conexion fuera de la fabrica",
            "x = y.environ\n": "atributo prohibido: environ",
            "x = {'Authorization': 'v'}\n": "palabra de cabecera de autorizacion",
            "x = 'Bearer ' + t\n": "palabra de cabecera de autorizacion",
            "x = sl_msauth.refresh\n": "atributo de sl_msauth no permitido: refresh",
            "x = sl_msauth.read_config\n": "atributo de sl_msauth no permitido: read_config",
            "x = sl_msauth.TokenCache\n": "atributo de sl_msauth no permitido: TokenCache",
            "def other(c):\n    return sl_msauth.bearer_header(c)\n": "bearer_header fuera de _auth_header",
            "def other(c):\n    return c._token\n": "lectura del token de acceso",
            "def _auth_header(c):\n    return 1\n": "_auth_header no es unico",
            "x = y.__dict__\n": "atributo dunder",
        }
        for extra, reason in mutants.items():
            found = planner_problems(base + "\n" + extra)
            self.assertTrue(any(reason in p for p in found), (extra, found))

    def test_the_module_is_ascii_without_cr(self):
        with open(MODULE_PATH, "rb") as handle:
            data = handle.read()
        self.assertTrue(data.isascii())
        self.assertNotIn(b"\r", data.replace(b"\r\n", b"\n"))

    def test_the_module_imports_only_what_the_contract_allows(self):
        tree = ast.parse(module_text())
        names = sorted(alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names)
        self.assertEqual(names, ["hashlib", "http.client", "json", "re", "sl_msauth", "sl_plannermap", "ssl", "time",
                                 "unicodedata"])
        self.assertFalse(any(isinstance(node, ast.ImportFrom) for node in ast.walk(tree)))

    def test_only_one_https_connection_to_the_fixed_host(self):
        tree = ast.parse(module_text())
        calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                 and n.func.attr == "HTTPSConnection"]
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0].args[0].id, "API_HOST")


class Tls(unittest.TestCase):
    def test_the_context_verifies_and_demands_tls12(self):
        context = sp._tls_context()
        self.assertTrue(context.check_hostname)
        self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)
        self.assertEqual(context.minimum_version, ssl.TLSVersion.TLSv1_2)
        self.assertIsNone(context.keylog_filename)

    def test_the_default_connection_goes_to_the_fixed_host_on_443(self):
        conn = sp._default_connection(7)
        self.assertEqual((conn.host, conn.port, conn.timeout), (sp.API_HOST, 443, 7))


class Classify(unittest.TestCase):
    def test_the_closed_templates(self):
        cases = (("POST", "/v1.0/planner/tasks", "create"), ("GET", TASK_PATH, "task"), ("PATCH", TASK_PATH, "task"),
                 ("GET", DETAILS_PATH, "details"), ("PATCH", DETAILS_PATH, "details"), ("GET", LIST_PATH, "list"),
                 ("GET", LIST_PATH + "?$skiptoken=abc_-.~%3D", "list"), ("GET", LIST_PATH + "?%24skiptoken=abc", "list"))
        for method, path, kind in cases:
            self.assertEqual(sp._classify(method, path), kind, (method, path))

    def test_everything_else_is_refused(self):
        bad = (("GET", "/v1.0/planner/tasks"), ("PATCH", "/v1.0/planner/tasks"), ("POST", TASK_PATH), ("POST", DETAILS_PATH),
               ("POST", LIST_PATH), ("PATCH", LIST_PATH), ("DELETE", TASK_PATH), ("PUT", TASK_PATH), ("GET", "/v1.0/me"),
               ("GET", "/v1.0/planner/plans"), ("GET", TASK_PATH + "/"), ("GET", TASK_PATH + "?$expand=x"),
               ("GET", TASK_PATH + "/x"), ("GET", "/v1.0/planner/tasks/short"), ("GET", "/v1.0/planner/tasks/" + "t" * 27 + "!"),
               ("GET", "/v1.0/planner/tasks/" + "t" * 29), ("GET", LIST_PATH + "?$top=5"), ("GET", LIST_PATH + "?$skiptoken="),
               ("GET", LIST_PATH + "?$skiptoken=a&$top=1"), ("GET", LIST_PATH + "/x"), ("GET", "/v1.0/planner/buckets/short/tasks"),
               ("GET", "/beta/planner/tasks/" + TID), ("GET", "https://graph.microsoft.com" + TASK_PATH), ("GET", ""),
               ("GET", TASK_PATH + "\n"), (None, TASK_PATH), ("GET", None), ("get", TASK_PATH), ("GET", TASK_PATH + "%0d"))
        for method, path in bad:
            assert_planner(self, lambda: sp._classify(method, path), "bad_response")

    def test_the_next_link_must_be_the_same_bucket_host_and_only_skiptoken(self):
        good = "https://graph.microsoft.com" + LIST_PATH + "?$skiptoken=abc"
        self.assertEqual(sp._next_path(good, BUCKET), LIST_PATH + "?$skiptoken=abc")
        for link in ("https://evil.example" + LIST_PATH + "?$skiptoken=abc",
                     "http://graph.microsoft.com" + LIST_PATH + "?$skiptoken=abc",
                     "https://graph.microsoft.com.evil.example" + LIST_PATH + "?$skiptoken=abc",
                     "https://graph.microsoft.com/v1.0/planner/buckets/%s/tasks?$skiptoken=abc" % OTHER_BUCKET,
                     "https://graph.microsoft.com" + LIST_PATH, "https://graph.microsoft.com" + LIST_PATH + "?$top=1",
                     "https://graph.microsoft.com" + LIST_PATH + "?$skiptoken=a&x=1",
                     "https://graph.microsoft.com/v1.0/me", None, 5, ""):
            assert_planner(self, lambda: sp._next_path(link, BUCKET), "bad_response")


def etag_of(n):
    return 'W/"v%d"' % n


class Resp(tt.Resp):
    pass


class Transport(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()

    def send(self, factory, method="GET", path=TASK_PATH, body=None, max_bytes=sp.RESPONSE_MAX, timeout=15):
        transport = sp.HttpsTransport(factory, clock=self.clock)
        return transport.send(method, path, body, {"Accept": "application/json"}, timeout, max_bytes, self.clock() + 30)

    def test_a_normal_answer(self):
        factory = tt.Factory(Resp(200, b'{"a": 1}'))
        self.assertEqual(self.send(factory), (200, b'{"a": 1}', None))
        self.assertTrue(factory.conns[0].closed)
        self.assertEqual(factory.log[0]["method"], "GET")

    def test_retry_after_travels_as_text(self):
        resp = Resp(429, b"")
        resp.headers["Retry-After"] = "7"
        self.assertEqual(self.send(tt.Factory(resp)), (429, b"", "7"))

    def test_refused_inputs_never_reach_the_network(self):
        for kwargs in ({"path": "/v1.0/me"}, {"method": "DELETE"}, {"timeout": 0}, {"timeout": 16}, {"timeout": None},
                       {"max_bytes": 0}, {"max_bytes": sp.LIST_RESPONSE_MAX + 1}, {"max_bytes": True},
                       {"body": "texto"}, {"timeout": True}):
            factory = tt.Factory(Resp(200, b"{}"))
            assert_planner(self, lambda: self.send(factory, **kwargs), "bad_response")
            self.assertEqual(factory.log, [], kwargs)
        factory = tt.Factory(Resp(200, b"{}"))
        transport = sp.HttpsTransport(factory, clock=self.clock)
        assert_planner(self, lambda: transport.send("GET", TASK_PATH, None, "no es dict", 15, 10, self.clock() + 30),
                       "bad_response")
        self.assertEqual(factory.log, [])

    def test_an_expired_deadline_never_reaches_the_network(self):
        factory = tt.Factory(Resp(200, b"{}"))
        transport = sp.HttpsTransport(factory, clock=self.clock)
        assert_planner(self, lambda: transport.send("GET", TASK_PATH, None, {}, 15, 10, self.clock() - 1), "timeout")
        self.assertEqual(factory.log, [])

    def test_network_errors_become_fixed_reasons(self):
        cases = ((("connect", ssl.SSLError("x")), "tls"), (("connect", TimeoutError("x")), "timeout"),
                 (("connect", OSError("x")), "connection"), (("request", ConnectionResetError("x")), "connection"),
                 (("response", ValueError("x")), "bad_response"),
                 (("response", __import__("http.client").client.RemoteDisconnected("x")), "connection"))
        for item, reason in cases:
            factory = tt.Factory(item)
            assert_planner(self, lambda: self.send(factory), reason)

    def test_an_answer_over_the_cap_fails_closed(self):
        for declared in (None, "auto"):
            factory = tt.Factory(Resp(200, b"x" * (sp.RESPONSE_MAX + 1), length=declared))
            assert_planner(self, lambda: self.send(factory), "too_big")
            self.assertTrue(factory.conns[0].closed)

    def test_a_drip_feed_fails_closed(self):
        factory = tt.Factory(Resp(200, b" " * 200000, length=None, clock=self.clock, tick=10))
        assert_planner(self, lambda: self.send(factory), "timeout")
        self.assertTrue(factory.conns[0].closed)

    def test_the_socket_timeout_is_armed_with_what_is_left(self):
        factory = tt.Factory(Resp(200, b"{}"))
        self.send(factory)
        for value in factory.conns[0].sock.timeouts:
            self.assertTrue(0 < value <= 15)

    def test_headers_are_not_kept_in_the_traceback_frames(self):
        factory = tt.Factory(("request", OSError("x")))
        transport = sp.HttpsTransport(factory, clock=self.clock)
        secret = fresh_token()
        try:
            transport.send("GET", TASK_PATH, None, {"Authorization": "Bearer " + secret}, 15, 10, self.clock() + 30)
        except sp.PlannerError as exc:
            tb = exc.__traceback__
            while tb is not None:
                if os.path.basename(tb.tb_frame.f_code.co_filename) == "sl_planner.py":
                    self.assertNotIn(secret, repr(tb.tb_frame.f_locals))
                tb = tb.tb_next
        else:
            self.fail("no lanzo")


class FakePlanner:
    """Transporte en proceso con el estado de un bucket y de sus tareas. Registra cada peticion y admite fallos programados:
    script[tipo] es una cola de pasos (tipos 'POST', 'PATCHTASK', 'PATCHDET', 'GETLIST', 'GETTASK', 'GETDET'), cada uno una
    tupla: ('error', motivo) lanza PlannerError; ('lost', motivo) aplica la escritura y despues lanza; ('status', n[, aplica])
    responde con ese estado y un cuerpo con una marca; ('body', bytes) responde 200 con ese cuerpo; ('retry', n, texto)
    responde con ese estado y Retry-After; ('bump',) cambia la tarea justo antes (provoca el 412 real de If-Match)."""

    ECHO = "ECHO-" + secrets.token_hex(6)

    def __init__(self, token, plan=PLAN, bucket=BUCKET):
        self.token = token
        self.plan = plan
        self.bucket = bucket
        self.tasks = {}
        self.n = 0
        self.log = []
        self.page = 1000
        self.crlf = False
        self.no_content = False
        self.real_etag = False  # True: 409 por choque en el mismo campo, con version por campo (ver _normal)
        self.script = dict((kind, []) for kind in ("POST", "PATCHTASK", "PATCHDET", "GETLIST", "GETTASK", "GETDET", "GETPLAN", "GETBUCKET"))
        self.plan_name = "Plan de prueba"
        self.bucket_name = "Bucket de prueba"

    def add(self, title, description=None, percent=0, bucket=None, plan=None):
        self.n += 1
        tid = "t%027d" % self.n
        self.tasks[tid] = {"title": title, "percent": percent, "bucket": bucket or self.bucket, "plan": plan or self.plan,
                           "v": 1, "dv": 1, "description": description,
                           "fv": {"title": 1, "percentComplete": 1, "description": 1}}
        return tid

    def writes(self):
        return [e for e in self.log if e["method"] in ("POST", "PATCH")]

    def count(self, method):
        return [e["method"] for e in self.log].count(method)

    def _task(self, tid):
        t = self.tasks[tid]
        return {"id": tid, "title": t["title"], "percentComplete": t["percent"], "bucketId": t["bucket"],
                "planId": t["plan"], "@odata.etag": etag_of(t["v"])}

    def _kind(self, method, path):
        if path == "/v1.0/planner/tasks":
            return "POST", None
        if path.startswith("/v1.0/planner/tasks/"):
            rest = path[len("/v1.0/planner/tasks/"):]
            if rest.endswith("/details"):
                return ("GETDET" if method == "GET" else "PATCHDET"), rest[:-len("/details")]
            return ("GETTASK" if method == "GET" else "PATCHTASK"), rest
        if path.startswith("/v1.0/planner/plans/"):
            return "GETPLAN", path[len("/v1.0/planner/plans/"):]
        if path.startswith("/v1.0/planner/buckets/") and not path.endswith("/tasks") and "/tasks?" not in path:
            return "GETBUCKET", path[len("/v1.0/planner/buckets/"):]
        return "GETLIST", None

    def send(self, method, path, body, headers, timeout, max_bytes, deadline):
        parsed = json.loads(body.decode("ascii")) if body is not None else None
        self.log.append({"method": method, "path": path, "body": parsed, "raw": body, "headers": dict(headers),
                         "timeout": timeout, "max_bytes": max_bytes, "deadline": deadline})
        if headers.get("Authorization") != "Bearer " + self.token:
            raise AssertionError("falta la cabecera de autorizacion esperada")
        kind, tid = self._kind(method, path)
        step = self.script[kind].pop(0) if self.script[kind] else None
        if step is not None:
            if step[0] == "error":
                raise sp.PlannerError(step[1])
            if step[0] == "lost":
                self._apply(kind, tid, parsed)
                raise sp.PlannerError(step[1])
            if step[0] == "status":
                if len(step) > 2 and step[2]:
                    self._apply(kind, tid, parsed)
                return step[1], json.dumps({"error": {"code": "X", "message": self.ECHO}}).encode("ascii"), None
            if step[0] == "body":
                return 200, step[1], None
            if step[0] == "retry":
                return step[1], b"", step[2]
            if step[0] == "bump":
                self.tasks[tid]["v"] += 1
                self.tasks[tid]["dv"] += 1
        return self._normal(kind, tid, path, parsed, headers)

    def _apply(self, kind, tid, parsed):
        if kind == "POST":
            return self.add(parsed["title"], None, parsed["percentComplete"], bucket=parsed["bucketId"],
                            plan=parsed["planId"])
        task = self.tasks[tid]
        task.setdefault("fv", {"title": 1, "percentComplete": 1, "description": 1})  # tareas armadas a mano en otras pruebas
        if kind == "PATCHTASK":
            task["v"] += 1
            if "title" in parsed:
                if parsed["title"] != task["title"]:
                    task["fv"]["title"] = task["v"]
                task["title"] = parsed["title"]
            if "percentComplete" in parsed:
                if parsed["percentComplete"] != task["percent"]:
                    task["fv"]["percentComplete"] = task["v"]
                task["percent"] = parsed["percentComplete"]
        else:
            task["dv"] += 1
            if parsed["description"] != task["description"]:
                task["fv"]["description"] = task["dv"]
            task["description"] = parsed["description"]
        return tid

    def _normal(self, kind, tid, path, parsed, headers):
        if kind == "GETLIST":
            ident = path.split("/")[4]
            offset = 0
            if "skiptoken=P" in path:
                offset = int(path.split("skiptoken=P")[1])
            mine = [t for t in sorted(self.tasks) if self.tasks[t]["bucket"] == ident]
            chunk = mine[offset:offset + self.page]
            out = {"value": [self._task(t) for t in chunk]}
            if offset + self.page < len(mine):
                out["@odata.nextLink"] = "https://graph.microsoft.com/v1.0/planner/buckets/%s/tasks?$skiptoken=P%d" % (
                    ident, offset + self.page)
            return 200, json.dumps(out).encode("ascii"), None
        if kind == "GETPLAN":
            return 200, json.dumps({"id": tid, "title": self.plan_name}).encode("utf-8"), None
        if kind == "GETBUCKET":
            return 200, json.dumps({"id": tid, "name": self.bucket_name}).encode("utf-8"), None
        if kind == "POST":
            new = self._apply(kind, tid, parsed)
            return 201, json.dumps(self._task(new)).encode("ascii"), None
        if tid not in self.tasks:
            return 404, b"{}", None
        task = self.tasks[tid]
        task.setdefault("fv", {"title": 1, "percentComplete": 1, "description": 1})
        if kind == "GETTASK":
            return 200, json.dumps(self._task(tid)).encode("ascii"), None
        if kind == "GETDET":
            text = task["description"]
            if text is not None and self.crlf:
                text = text.replace("\n", "\r\n")
            return 200, json.dumps({"@odata.etag": 'W/"d%d"' % task["dv"], "id": tid, "description": text}).encode("ascii"), None
        current = etag_of(task["v"]) if kind == "PATCHTASK" else 'W/"d%d"' % task["dv"]
        if headers.get("If-Match") != current:
            if self.real_etag:
                # Medido contra Graph real (2026-12-28): un If-Match viejo no da 412. Se acepta si el valor escrito es
                # igual al actual o si el campo no cambio despues de ese ETag; 409 si el campo ya cambio y el valor
                # escrito es distinto. Se recuerda la version del ultimo cambio por campo.
                used = re.search(r'"[vd](\d+)"', headers.get("If-Match") or "")
                used = int(used.group(1)) if used else 0
                if kind == "PATCHTASK":
                    pairs = [(f, parsed[f], task["title"] if f == "title" else task["percent"])
                             for f in ("title", "percentComplete") if f in parsed]
                else:
                    pairs = [("description", parsed["description"], task["description"])] if "description" in parsed else []
                if any(new != cur and task["fv"][f] > used for f, new, cur in pairs):
                    return 409, json.dumps({"error": {"code": "conflict", "message": self.ECHO}}).encode("ascii"), None
            else:
                return 412, json.dumps({"error": {"code": "preconditionFailed", "message": self.ECHO}}).encode("ascii"), None
        self._apply(kind, tid, parsed)
        if self.no_content:
            return 204, b"", None
        return 200, json.dumps(self._task(tid)).encode("ascii"), None


class Died(BaseException):
    """Simula que el proceso muere (no es una Exception: el motor no puede tragarla)."""


class EngineCase(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.token = fresh_token()
        self.reset()

    def reset(self):
        self.fake = FakePlanner(self.token)
        self.mapping = {"schema": 1, "cards": {}}
        self.persisted = []

    def client(self):
        return sp.Client(ms.MsCredentials(self.token), transport=self.fake, clock=self.clock, sleep=self.clock.sleep)

    def persist(self, key, ident):
        self.persisted.append((key, ident))
        self.mapping["cards"][key] = ident
        return True

    def sync(self, rows, key, confirm=None, persist=None):
        return sp.sync_step(self.client(), PLAN, BUCKET, rows, self.mapping, key,
                            (lambda info: True) if confirm is None else confirm,
                            self.persist if persist is None else persist)

    def preview(self, rows):
        return sp.preview_step(self.client(), PLAN, BUCKET, rows, self.mapping)

    def seed(self, source_row, **over):
        """Tarea ya existente en el servicio simulado con el codec, y entrada del mapa."""
        want = pm.render_task(source_row)
        tid = self.fake.add(over.get("title", want["title"]), over.get("description", want["description"]),
                            over.get("percent", want["percentComplete"]))
        if over.get("mapped", True):
            self.mapping["cards"][source_row["key"]] = tid
        return tid


class FakeRealEtag(EngineCase):
    """El simulador con real_etag=True: lo medido contra Graph real (2026-12-28). Un If-Match viejo no da 412: se acepta si el
    campo no cambio despues de ese ETag o si el valor escrito es igual al actual; 409 si el campo cambio y el valor difiere."""

    def setUp(self):
        super().setUp()
        self.fake.real_etag = True
        self.tid = self.fake.add("[c01] x", "d0", 0)

    def patch(self, body, etag, details=False):
        path = "/v1.0/planner/tasks/" + self.tid + ("/details" if details else "")
        return self.client().request("PATCH", path, body, etag=etag)

    def test_another_field_that_did_not_change_is_accepted_with_an_old_etag(self):
        self.fake._apply("PATCHTASK", self.tid, {"title": "[c01] ajeno"})  # sube v a 2: etag_of(1) ya es viejo
        self.patch({"percentComplete": 50}, etag_of(1))
        self.assertEqual((self.fake.tasks[self.tid]["percent"], self.fake.tasks[self.tid]["title"]), (50, "[c01] ajeno"))

    def test_the_control_without_real_etag_answers_412_for_the_same_old_etag(self):
        self.fake.real_etag = False
        self.fake._apply("PATCHTASK", self.tid, {"title": "[c01] ajeno"})
        assert_planner(self, lambda: self.patch({"percentComplete": 50}, etag_of(1)), "precondition")
        self.assertEqual(self.fake.tasks[self.tid]["percent"], 0)

    def test_percent_complete_conflicts_when_it_changed_and_the_value_differs(self):
        self.fake._apply("PATCHTASK", self.tid, {"percentComplete": 100})
        assert_planner(self, lambda: self.patch({"percentComplete": 50}, etag_of(1)), "conflict")
        self.assertEqual(self.fake.tasks[self.tid]["percent"], 100)

    def test_percent_complete_is_accepted_when_the_value_is_the_current_one(self):
        self.fake._apply("PATCHTASK", self.tid, {"percentComplete": 100})
        self.patch({"percentComplete": 100}, etag_of(1))
        self.assertEqual(self.fake.tasks[self.tid]["percent"], 100)

    def test_the_title_conflicts_when_it_changed_and_the_value_differs(self):
        self.fake._apply("PATCHTASK", self.tid, {"title": "[c01] ajeno"})
        assert_planner(self, lambda: self.patch({"title": "[c01] otro"}, etag_of(1)), "conflict")
        self.assertEqual(self.fake.tasks[self.tid]["title"], "[c01] ajeno")

    def test_the_description_conflicts_when_it_changed_and_the_value_differs(self):
        self.fake._apply("PATCHDET", self.tid, {"description": "ajena"})
        assert_planner(self, lambda: self.patch({"description": "mia"}, 'W/"d1"', details=True), "conflict")
        self.assertEqual(self.fake.tasks[self.tid]["description"], "ajena")

    def test_the_description_is_accepted_when_the_value_is_the_current_one_or_it_did_not_change(self):
        self.fake._apply("PATCHDET", self.tid, {"description": "ajena"})
        self.patch({"description": "ajena"}, 'W/"d1"', details=True)  # igual al actual
        other = self.fake.add("[c02] y", "d0", 0)
        self.fake._apply("PATCHDET", other, {"description": "d0"})  # sube dv pero el valor no cambio
        self.client().request("PATCH", "/v1.0/planner/tasks/" + other + "/details", {"description": "mia"}, etag='W/"d1"')
        self.assertEqual(self.fake.tasks[other]["description"], "mia")

    def test_sync_step_accepts_a_foreign_change_in_another_field_without_warning(self):
        tid = self.seed(row())

        def confirm(info):
            self.fake._apply("PATCHTASK", tid, {"percentComplete": 100})  # cambio ajeno entre la lectura y el PATCH
            return True

        result = self.sync([row(title="Otro titulo")], "c01", confirm=confirm)
        self.assertEqual((result["code"], result["status"]), (0, "updated"))
        patch = [e for e in self.fake.log if e["method"] == "PATCH"][0]
        self.assertEqual(patch["headers"]["If-Match"], etag_of(1))  # el ETag leido ya era viejo
        self.assertEqual((self.fake.tasks[tid]["title"], self.fake.tasks[tid]["percent"]), ("[c01] Otro titulo", 100))

    def test_sync_step_stops_with_a_conflict_when_the_same_field_changed_and_halts_the_client(self):
        tid = self.seed(row())

        def confirm(info):
            self.fake._apply("PATCHTASK", tid, {"title": "[c01] ajeno"})
            return True

        made = []
        original = self.client

        def spy():
            made.append(original())
            return made[-1]

        self.client = spy
        result = self.sync([row(title="Otro titulo")], "c01", confirm=confirm)
        self.assertEqual((result["code"], result["reason"]), (1, "conflict"))
        self.assertEqual(self.fake.tasks[tid]["title"], "[c01] ajeno")
        self.assertEqual(len(made), 1)
        self.assertEqual(self.fake.log[-1]["method"], "PATCH")
        sent = len(self.fake.log)
        assert_planner(self, lambda: made[0].request("GET", "/v1.0/planner/tasks/" + tid), "conflict")
        self.assertEqual(len(self.fake.log), sent)  # el cliente detenido no envia nada mas


class ClientRequests(EngineCase):
    def request(self, method, path, body=None, etag=None):
        return self.client().request(method, path, body, etag=etag)

    def test_the_expected_statuses(self):
        tid = self.fake.add("[c01] x")
        self.assertEqual(self.request("GET", "/v1.0/planner/tasks/" + tid)["id"], tid)
        created = self.request("POST", "/v1.0/planner/tasks", {"planId": PLAN, "bucketId": BUCKET, "title": "[c02] y",
                                                                  "percentComplete": 0})
        self.assertTrue(pm.valid_planner_id(created["id"]))
        etag = self.request("GET", "/v1.0/planner/tasks/" + tid)["@odata.etag"]
        self.assertEqual(self.request("PATCH", "/v1.0/planner/tasks/" + tid, {"title": "[c01] z"}, etag=etag)["title"], "[c01] z")

    def test_a_patch_with_204_returns_none(self):
        tid = self.fake.add("[c01] x")
        self.fake.no_content = True
        etag = etag_of(1)
        self.assertIsNone(self.request("PATCH", "/v1.0/planner/tasks/" + tid, {"title": "[c01] z"}, etag=etag))
        self.assertEqual(self.fake.tasks[tid]["title"], "[c01] z")

    def test_a_204_with_a_body_is_a_bad_response(self):
        factory = tt.Factory(Resp(204, b"{}"))
        client = sp.Client(ms.MsCredentials(self.token), transport=sp.HttpsTransport(factory, clock=self.clock),
                           clock=self.clock, sleep=self.clock.sleep)
        assert_planner(self, lambda: client.request("PATCH", TASK_PATH, {"title": "t"}, etag=etag_of(1)), "bad_response")

    def test_a_status_that_is_not_the_expected_one_for_the_method(self):
        for method, path, body, etag, status in (("POST", "/v1.0/planner/tasks", {"title": "t"}, None, 200),
                                                 ("GET", TASK_PATH, None, None, 201), ("GET", TASK_PATH, None, None, 204),
                                                 ("PATCH", TASK_PATH, {"title": "t"}, etag_of(1), 201)):
            factory = tt.Factory(Resp(status, b"{}"))
            client = sp.Client(ms.MsCredentials(self.token), transport=sp.HttpsTransport(factory, clock=self.clock),
                               clock=self.clock, sleep=self.clock.sleep)
            assert_planner(self, lambda: client.request(method, path, body, etag=etag), "status")

    def test_the_known_statuses_map_to_their_reason(self):
        for status, reason in ((401, "unauthorized"), (412, "precondition"), (409, "conflict"), (404, "not_found"),
                               (403, "forbidden"), (500, "status"), (503, "status"), (400, "status"), (302, "redirect"),
                               (301, "redirect"), (399, "redirect")):
            self.reset()
            self.fake.script["GETTASK"].append(("status", status))
            tid = self.fake.add("[c01] x")
            err = assert_planner(self, lambda: self.request("GET", "/v1.0/planner/tasks/" + tid), reason)
            if reason != "redirect":
                self.assertEqual(err.http_status, status)
            self.assertNotIn(FakePlanner.ECHO, str(err))

    def test_a_plan_limit_403_has_its_own_reason(self):
        for code, reason in (("MaximumActiveTasksInProject", "plan_full"), ("MaximumTasksInProject", "plan_full"),
                             ("Other", "forbidden")):
            factory = tt.Factory(Resp(403, json.dumps({"error": {"code": code}}).encode("ascii")))
            client = sp.Client(ms.MsCredentials(self.token), transport=sp.HttpsTransport(factory, clock=self.clock),
                               clock=self.clock, sleep=self.clock.sleep)
            assert_planner(self, lambda: client.request("GET", TASK_PATH), reason)
        for body in (b"no json", b"[]", b'{"error": 5}', b""):
            factory = tt.Factory(Resp(403, body))
            client = sp.Client(ms.MsCredentials(self.token), transport=sp.HttpsTransport(factory, clock=self.clock),
                               clock=self.clock, sleep=self.clock.sleep)
            assert_planner(self, lambda: client.request("GET", TASK_PATH), "forbidden")

    def test_401_409_and_412_halt_the_client_with_no_further_request(self):
        for status, reason in ((401, "unauthorized"), (409, "conflict"), (412, "precondition")):
            self.reset()
            tid = self.fake.add("[c01] x")
            client = self.client()
            self.fake.script["GETTASK"].append(("status", status))
            assert_planner(self, lambda: client.request("GET", "/v1.0/planner/tasks/" + tid), reason)
            sent = len(self.fake.log)
            for method, path, body, etag in (("GET", "/v1.0/planner/tasks/" + tid, None, None),
                                             ("PATCH", "/v1.0/planner/tasks/" + tid, {"title": "t"}, etag_of(1)),
                                             ("POST", "/v1.0/planner/tasks", {"title": "t"}, None)):
                assert_planner(self, lambda: client.request(method, path, body, etag=etag), reason)
            self.assertEqual(len(self.fake.log), sent)

    def test_other_errors_do_not_halt_the_client(self):
        tid = self.fake.add("[c01] x")
        client = self.client()
        self.fake.script["GETTASK"].append(("status", 500))
        assert_planner(self, lambda: client.request("GET", "/v1.0/planner/tasks/" + tid), "status")
        self.assertEqual(client.request("GET", "/v1.0/planner/tasks/" + tid)["id"], tid)

    def test_if_match_is_sent_only_on_patch_and_must_have_the_etag_form(self):
        tid = self.fake.add("[c01] x")
        client = self.client()
        client.request("PATCH", "/v1.0/planner/tasks/" + tid, {"title": "t"}, etag=etag_of(1))
        self.assertEqual(self.fake.log[0]["headers"]["If-Match"], etag_of(1))
        self.assertEqual(self.fake.log[0]["headers"]["Prefer"], "return=representation")
        client.request("GET", "/v1.0/planner/tasks/" + tid)
        self.assertNotIn("If-Match", self.fake.log[1]["headers"])
        before = len(self.fake.log)
        for etag in (None, "", "abc", 'W/"a"\r\nX: y', 'W/"a b"', "W/\"" + "a" * 257 + "\"", 5, 'w/"a"'):
            assert_planner(self, lambda: client.request("PATCH", "/v1.0/planner/tasks/" + tid, {"title": "t"}, etag=etag),
                           "bad_input")
        assert_planner(self, lambda: client.request("GET", "/v1.0/planner/tasks/" + tid, None, etag=etag_of(1)), "bad_input")
        assert_planner(self, lambda: client.request("GET", "/v1.0/planner/tasks/" + tid, {"a": 1}), "bad_input")
        assert_planner(self, lambda: client.request("POST", "/v1.0/planner/tasks", None), "bad_input")
        assert_planner(self, lambda: client.request("POST", "/v1.0/planner/tasks", {"a": float("nan")}), "bad_input")
        self.assertEqual(len(self.fake.log), before)

    def test_the_bearer_header_is_the_only_credential_on_the_wire_and_never_in_the_url_or_body(self):
        tid = self.fake.add("[c01] x")
        self.client().request("GET", "/v1.0/planner/tasks/" + tid)
        entry = self.fake.log[0]
        self.assertEqual(entry["headers"]["Authorization"], "Bearer " + self.token)
        self.assertNotIn(self.token, entry["path"])
        self.assertIsNone(entry["raw"])

    def test_a_client_needs_the_opaque_credentials(self):
        for bad in (None, self.token, "Bearer x", {"a": 1}):
            assert_planner(self, lambda: sp.Client(bad, transport=self.fake), "bad_credentials")
        self.assertEqual(self.fake.log, [])

    def test_429_waits_the_retry_after_when_it_is_an_integer_from_1_to_30(self):
        tid = self.fake.add("[c01] x")
        for value, wait in (("5", 5), ("1", 1), ("30", 30), ("0", 2), ("31", 2), ("-1", 2), ("9999", 2), ("abc", 2),
                            ("", 2), (None, 2), ("5.5", 2), ("\u0665", 2), ("+5", 2)):
            self.reset()
            tid = self.fake.add("[c01] x")
            self.fake.script["GETTASK"].append(("retry", 429, value))
            self.request("GET", "/v1.0/planner/tasks/" + tid)
            self.assertEqual(self.clock.sleeps[-1:], [wait] if wait != 2 else [2], value)
            self.assertEqual(self.fake.count("GET"), 2)

    def test_429_retries_at_most_three_times_then_rate_limited(self):
        tid = self.fake.add("[c01] x")
        for _ in range(4):
            self.fake.script["GETTASK"].append(("retry", 429, None))
        assert_planner(self, lambda: self.request("GET", "/v1.0/planner/tasks/" + tid), "rate_limited")
        self.assertEqual(self.fake.count("GET"), 4)
        self.assertEqual(self.clock.sleeps[:3], [2, 4, 8])

    def test_a_post_is_repeated_only_after_a_429(self):
        self.fake.script["POST"].append(("retry", 429, None))
        created = self.request("POST", "/v1.0/planner/tasks", {"planId": PLAN, "bucketId": BUCKET, "title": "[c01] x",
                                                               "percentComplete": 0})
        self.assertTrue(pm.valid_planner_id(created["id"]))
        self.assertEqual(self.fake.count("POST"), 2)
        self.reset()
        self.fake.script["POST"].append(("status", 500))
        assert_planner(self, lambda: self.request("POST", "/v1.0/planner/tasks", {"planId": PLAN, "bucketId": BUCKET,
                                                                                  "title": "[c01] x", "percentComplete": 0}),
                       "status")
        self.assertEqual(self.fake.count("POST"), 1)

    def test_the_request_budget(self):
        tid = self.fake.add("[c01] x")
        client = self.client()
        with mock.patch.object(sp, "MAX_REQUESTS", 3):
            for _ in range(3):
                client.request("GET", "/v1.0/planner/tasks/" + tid)
            assert_planner(self, lambda: client.request("GET", "/v1.0/planner/tasks/" + tid), "budget")
        self.assertEqual(len(self.fake.log), 3)

    def test_the_invocation_deadline(self):
        tid = self.fake.add("[c01] x")
        client = self.client()
        client.request("GET", "/v1.0/planner/tasks/" + tid)
        self.clock.t += sp.INVOCATION_DEADLINE
        assert_planner(self, lambda: client.request("GET", "/v1.0/planner/tasks/" + tid), "timeout")
        self.assertEqual(len(self.fake.log), 1)

    def test_bad_json_forms_are_refused(self):
        for body in (b"{rota", b"", b'{"a": 1, "a": 2}', b'{"a": NaN}', b"\xff\xfe", b"[" * 40 + b"]" * 40):
            factory = tt.Factory(Resp(200, body))
            client = sp.Client(ms.MsCredentials(self.token), transport=sp.HttpsTransport(factory, clock=self.clock),
                               clock=self.clock, sleep=self.clock.sleep)
            assert_planner(self, lambda: client.request("GET", TASK_PATH), "bad_json")

    def test_every_request_is_paced(self):
        tid = self.fake.add("[c01] x")
        client = self.client()
        client.request("GET", "/v1.0/planner/tasks/" + tid)
        client.request("GET", "/v1.0/planner/tasks/" + tid)
        self.assertEqual(self.clock.sleeps, [sp.MIN_INTERVAL])


class TracebackHygiene(EngineCase):
    def test_the_token_is_in_no_traceback_frame_nor_message_of_a_failure(self):
        tid = self.fake.add("[c01] x")
        client = self.client()
        self.fake.script["GETTASK"].append(("status", 412))
        try:
            client.request("GET", "/v1.0/planner/tasks/" + tid)
        except sp.PlannerError as exc:
            self.assertNotIn(self.token, str(exc) + repr(exc))
            tb = exc.__traceback__
            while tb is not None:
                for name, value in tb.tb_frame.f_locals.items():
                    if isinstance(value, (str, bytes, dict)):
                        self.assertNotIn(self.token, repr(value), name)
                tb = tb.tb_next
        else:
            self.fail("no lanzo")

    def test_the_credentials_object_is_opaque(self):
        cred = ms.MsCredentials(self.token)
        for text in (repr(cred), str(cred), "%s" % cred, format(cred, "")):
            self.assertNotIn(self.token, text)


class EngineCreate(EngineCase):
    def test_a_create_is_three_writes_requests_in_order_and_persists_before_the_details(self):
        r = row(points=3, tokens=40, release=notes_release())
        order = []

        def persist(key, ident):
            order.append(("persist", [e["method"] for e in self.fake.log]))
            return EngineCase.persist(self, key, ident)

        result = self.sync([r], "c01", persist=persist)
        self.assertEqual((result["code"], result["status"], result["op"], result["key"]), (0, "created", "create", "c01"))
        self.assertTrue(pm.valid_planner_id(result["id"]))
        self.assertEqual([(e["method"], e["path"].split("/")[3] if e["method"] != "GET" else "") for e in self.fake.log][:2],
                         [("GET", ""), ("POST", "tasks")])
        methods = [e["method"] for e in self.fake.log]
        self.assertEqual(methods, ["GET", "POST", "GET", "PATCH"])
        self.assertEqual(order, [("persist", ["GET", "POST"])])  # persistido antes de pedir los detalles
        want = pm.render_task(r)
        self.assertEqual(self.fake.log[1]["body"], {"planId": PLAN, "bucketId": BUCKET, "title": want["title"],
                                                    "percentComplete": 0})
        self.assertEqual(self.fake.log[3]["body"], {"description": want["description"]})
        self.assertTrue(self.fake.log[3]["path"].endswith("/details"))
        self.assertEqual(self.fake.log[3]["headers"]["If-Match"], 'W/"d1"')
        self.assertEqual(self.persisted, [("c01", result["id"])])
        self.assertEqual(self.fake.tasks[result["id"]]["description"], want["description"])

    def test_repeating_says_no_changes(self):
        self.sync([row()], "c01")
        out = self.preview([row()])
        self.assertEqual((out["code"], out["blocked"], out["writes"]), (0, False, []))
        self.assertEqual(pm.describe(out["plan"]), ["sin cambios"])
        result = self.sync([row()], "c01")
        self.assertEqual((result["status"], self.fake.count("POST")), ("nothing", 1))

    def test_only_the_requested_key_is_written(self):
        rows = [row(), row(key="c02", title="Dos")]
        self.assertEqual(self.sync(rows, "c02")["key"], "c02")
        self.assertEqual(self.fake.count("POST"), 1)
        self.assertEqual(self.persisted[0][0], "c02")

    def test_a_key_without_an_action_is_nothing(self):
        result = self.sync([row()], "c09")
        self.assertEqual((result["code"], result["status"]), (0, "nothing"))
        self.assertEqual(self.fake.writes(), [])

    def test_a_failure_of_persist_stops_before_the_details(self):
        for persist in (lambda k, i: False, lambda k, i: None, lambda k, i: 1, lambda k, i: 1 / 0):
            self.reset()
            result = self.sync([row()], "c01", persist=persist)
            self.assertEqual((result["code"], result["reason"], result["op"]), (1, "persist_failed", "create"))
            self.assertEqual([e["method"] for e in self.fake.log], ["GET", "POST"])

    def test_the_details_failing_after_the_post_is_partial_and_already_persisted(self):
        for step, reason in ((("status", 412), "precondition"), (("status", 409), "conflict"), (("status", 401), "unauthorized"),
                             (("status", 500), "status"), (("error", "timeout"), "timeout")):
            self.reset()
            self.fake.script["PATCHDET"].append(step)
            result = self.sync([row()], "c01")
            self.assertEqual((result["code"], result["reason"], result["partial"]), (1, reason, True), step)
            self.assertEqual(len(self.persisted), 1)
            self.assertEqual(self.fake.count("PATCH"), 1)
            self.assertEqual(result["id"], self.persisted[0][1])

    def test_the_get_of_the_details_failing_after_the_post_is_partial(self):
        self.fake.script["GETDET"].append(("status", 500))
        result = self.sync([row()], "c01")
        self.assertEqual((result["reason"], result["partial"], self.fake.count("PATCH")), ("status", True, 0))

    def test_a_post_with_an_unknown_result_is_never_repeated_nor_persisted(self):
        for step in (("status", 500), ("status", 503), ("status", 408), ("body", b'{"id": "zz"}'), ("body", b"no es json"),
                     ("error", "timeout"), ("error", "connection"), ("error", "tls"), ("lost", "timeout")):
            self.reset()
            self.fake.script["POST"].append(step)
            result = self.sync([row()], "c01")
            reason = result["reason"]
            self.assertEqual((result["code"], reason, result["op"], result["failed_key"]), (1, "create_unknown", "create", "c01"), step)
            self.assertEqual((self.fake.count("POST"), self.persisted, result["partial"]), (1, [], False), step)

    def test_a_known_rejection_of_the_post_names_its_reason(self):
        for status, reason in ((400, "status"), (401, "unauthorized"), (403, "forbidden"), (404, "not_found"),
                               (412, "precondition")):
            self.reset()
            self.fake.script["POST"].append(("status", status))
            result = self.sync([row()], "c01")
            self.assertEqual((result["code"], result["reason"], result["http_status"]), (1, reason, status), status)
            self.assertEqual((self.fake.count("POST"), self.persisted), (1, []))

    def test_a_409_of_the_post_is_ambiguous_and_never_repeated(self):
        # un 409 de un POST de creacion puede haber creado la tarea: create_unknown, sin persistir ni repetir
        self.fake.script["POST"].append(("status", 409))
        result = self.sync([row()], "c01")
        self.assertEqual((result["code"], result["reason"], result["http_status"], result["partial"]),
                         (1, "create_unknown", 409, False))
        self.assertEqual((self.fake.count("POST"), self.persisted), (1, []))

    def test_a_full_plan_is_plan_full_and_not_repeated(self):
        factory = tt.Factory(Resp(200, b'{"value": []}'),
                             Resp(403, json.dumps({"error": {"code": "MaximumActiveTasksInProject"}}).encode("ascii")))
        client = sp.Client(ms.MsCredentials(self.token), transport=sp.HttpsTransport(factory, clock=self.clock),
                           clock=self.clock, sleep=self.clock.sleep)
        result = sp.sync_step(client, PLAN, BUCKET, [row()], self.mapping, "c01", lambda i: True, self.persist)
        self.assertEqual((result["code"], result["reason"]), (1, "plan_full"))
        self.assertEqual(len(factory.log), 2)

    def test_a_lost_post_is_matched_by_prefix_on_the_next_invocation(self):
        self.fake.script["POST"].append(("lost", "timeout"))
        self.assertEqual(self.sync([row()], "c01")["reason"], "create_unknown")
        self.assertEqual(self.persisted, [])
        self.assertEqual(len(self.fake.tasks), 1)
        before = self.fake.count("POST")
        out = self.preview([row()])
        self.assertEqual(list(out["matches"]), ["c01"])
        self.assertEqual([w.op for w in out["writes"]], ["update"])
        self.assertEqual(self.persisted, [])  # la vista previa nunca persiste
        result = self.sync([row()], "c01")
        self.assertEqual((result["status"], result["matched"]), ("updated", ["c01"]))
        self.assertEqual(self.fake.count("POST"), before)  # no se creo una segunda tarea
        self.assertEqual(len(self.fake.tasks), 1)
        self.assertEqual(self.persisted, [("c01", next(iter(self.fake.tasks)))])
        self.assertEqual(self.fake.tasks[next(iter(self.fake.tasks))]["description"], pm.render_task(row())["description"])


class EngineUpdate(EngineCase):
    def test_a_changed_title_is_one_patch_with_the_etag_read(self):
        tid = self.seed(row())
        result = self.sync([row(title="Otro titulo")], "c01")
        self.assertEqual((result["code"], result["status"], result["op"], result["id"]), (0, "updated", "update", tid))
        patches = [e for e in self.fake.log if e["method"] == "PATCH"]
        self.assertEqual(len(patches), 1)
        self.assertEqual(patches[0]["body"], {"title": "[c01] Otro titulo"})
        self.assertEqual(patches[0]["headers"]["If-Match"], etag_of(1))
        self.assertTrue(patches[0]["path"].endswith(tid))
        self.assertEqual(self.persisted, [])

    def test_a_status_change_sends_percent_and_description_in_their_own_patches(self):
        tid = self.seed(row())
        result = self.sync([row(status="In Progress")], "c01")
        self.assertEqual(result["status"], "updated")
        patches = [e for e in self.fake.log if e["method"] == "PATCH"]
        self.assertEqual([p["path"].endswith("/details") for p in patches], [False, True])
        self.assertEqual(patches[0]["body"], {"percentComplete": 50})
        self.assertEqual(list(patches[1]["body"]), ["description"])
        self.assertEqual(patches[0]["headers"]["If-Match"], etag_of(1))
        self.assertEqual(patches[1]["headers"]["If-Match"], 'W/"d1"')
        self.assertEqual(self.fake.tasks[tid]["percent"], 50)

    def test_only_what_changed_is_sent_and_nothing_else_ever(self):
        self.seed(row())
        self.sync([row(status="Done", points=5)], "c01")
        for entry in self.fake.writes():
            self.assertTrue(set(entry["body"]) <= {"title", "percentComplete", "description"}, entry)
            for banned in ("orderHint", "priority", "dueDateTime", "assignments", "planId", "bucketId", "previewType"):
                self.assertNotIn(banned, entry["body"])

    def test_a_task_without_prefix_is_restored(self):
        tid = self.seed(row(), title="alguien lo cambio")
        result = self.sync([row()], "c01")
        self.assertEqual(result["status"], "updated")
        self.assertEqual(self.fake.tasks[tid]["title"], "[c01] Titulo uno")

    def test_a_task_outside_the_listed_bucket_is_read_by_id_and_flagged_as_moved(self):
        tid = self.seed(row())
        self.fake.tasks[tid]["bucket"] = OTHER_BUCKET
        out = self.preview([row(title="Otro")])
        self.assertEqual((out["blocked"], out["view_problems"]), (True, [("moved", "c01")]))
        self.assertEqual(out["writes"], [])
        result = self.sync([row(title="Otro")], "c01")
        self.assertEqual((result["code"], result["reason"]), (1, "blocked"))
        self.assertEqual(self.fake.writes(), [])

    def test_a_task_missing_from_planner_is_a_blocking_problem_and_never_recreated(self):
        self.mapping["cards"]["c01"] = "t%027d" % 99
        out = self.preview([row()])
        self.assertEqual(out["plan"]["problems"], [("missing_task", "c01")])
        self.assertTrue(out["blocked"])
        self.assertEqual(self.sync([row()], "c01")["reason"], "blocked")
        self.assertEqual(self.fake.writes(), [])

    def test_crlf_in_the_details_from_graph_is_tolerated(self):
        self.seed(row(points=3, release=notes_release()))
        self.fake.crlf = True
        out = self.preview([row(points=3, release=notes_release())])
        self.assertEqual((out["code"], out["blocked"], out["writes"]), (0, False, []))
        self.assertEqual(pm.describe(out["plan"]), ["sin cambios"])
        self.assertEqual(self.sync([row(points=3, release=notes_release())], "c01")["status"], "nothing")
        self.assertEqual(self.fake.writes(), [])

    def test_a_task_without_a_description_gets_one(self):
        tid = self.seed(row(), description=None)
        out = self.preview([row()])
        self.assertEqual([w.fields for w in out["writes"]], [("description",)])
        self.sync([row()], "c01")
        self.assertEqual(self.fake.tasks[tid]["description"], pm.render_task(row())["description"])

    def test_a_204_from_the_patch_is_a_success(self):
        self.seed(row())
        self.fake.no_content = True
        self.assertEqual(self.sync([row(title="Otro")], "c01")["status"], "updated")

    def test_the_update_stops_at_the_first_failure_and_the_second_patch_is_not_sent(self):
        self.seed(row())
        self.fake.script["PATCHTASK"].append(("status", 412))
        result = self.sync([row(status="In Progress")], "c01")
        self.assertEqual((result["code"], result["reason"], result["partial"]), (1, "precondition", False))
        self.assertEqual(self.fake.count("PATCH"), 1)

    def test_a_failure_of_the_second_patch_is_partial(self):
        self.seed(row())
        self.fake.script["PATCHDET"].append(("status", 409))
        result = self.sync([row(status="In Progress")], "c01")
        self.assertEqual((result["code"], result["reason"], result["partial"]), (1, "conflict", True))
        self.assertEqual(self.fake.count("PATCH"), 2)

    def test_a_real_concurrent_change_gives_a_412_through_if_match(self):
        tid = self.seed(row())
        self.fake.script["PATCHTASK"].append(("bump",))
        result = self.sync([row(title="Otro")], "c01")
        self.assertEqual((result["code"], result["reason"], result["http_status"]), (1, "precondition", 412))
        self.assertEqual(self.fake.tasks[tid]["title"], "[c01] Titulo uno")
        self.assertEqual(self.fake.count("PATCH"), 1)


class EngineFingerprint(EngineCase):
    def info(self, rows, key="c01"):
        return [w for w in self.preview(rows)["writes"] if w.key == key][0]

    def test_the_fingerprint_is_12_hex_and_stable(self):
        self.seed(row())
        one = self.info([row(title="Otro")])
        self.assertRegex(one.fingerprint, r"^[0-9a-f]{12}$")
        self.assertEqual(one.fingerprint, self.info([row(title="Otro")]).fingerprint)
        self.assertIs(type(one), sp.WriteInfo)
        self.assertEqual(len(one), 11)

    def test_the_fingerprint_changes_with_each_ingredient(self):
        tid = self.seed(row())
        base = self.info([row(title="Otro")]).fingerprint
        self.assertNotEqual(base, self.info([row(title="Distinto")]).fingerprint)  # carga
        self.fake.tasks[tid]["v"] += 1
        self.assertNotEqual(base, self.info([row(title="Otro")]).fingerprint)  # ETag de la tarea
        self.fake.tasks[tid]["v"] -= 1
        self.assertEqual(base, self.info([row(title="Otro")]).fingerprint)
        # el bucket y el plan tambien entran
        fake2 = FakePlanner(self.token, plan="Q" * 28, bucket=OTHER_BUCKET)
        tid2 = fake2.add(*(lambda w: (w["title"], w["description"], 0))(pm.render_task(row())))
        out = sp.preview_step(sp.Client(ms.MsCredentials(self.token), transport=fake2, clock=self.clock, sleep=self.clock.sleep),
                              "Q" * 28, OTHER_BUCKET, [row(title="Otro")], {"schema": 1, "cards": {"c01": tid2}})
        self.assertNotEqual(base, out["writes"][0].fingerprint)

    def test_the_details_etag_enters_the_fingerprint(self):
        tid = self.seed(row())
        base = self.info([row(status="In Progress")]).fingerprint
        self.fake.tasks[tid]["dv"] += 1
        self.assertNotEqual(base, self.info([row(status="In Progress")]).fingerprint)

    def test_matches_enter_the_fingerprint(self):
        one = self.seed(row())
        two = self.fake.add(*(lambda w: (w["title"], w["description"], 0))(pm.render_task(row(key="c02", title="Dos"))))
        rows = [row(title="Otro"), row(key="c02", title="Dos")]
        before = self.info(rows).fingerprint
        self.assertEqual(self.info(rows).matches, ((("c02", two)),))
        self.mapping["cards"]["c02"] = two
        self.assertNotEqual(before, self.info(rows).fingerprint)
        self.assertEqual(one, self.mapping["cards"]["c01"])

    def test_a_task_changed_between_the_preview_and_the_write_is_not_written(self):
        tid = self.seed(row())
        seen = self.info([row(title="Otro")]).fingerprint
        self.fake.tasks[tid]["v"] += 1  # alguien la toco tras la vista previa
        result = self.sync([row(title="Otro")], "c01", confirm=lambda info: info.fingerprint == seen)
        self.assertEqual((result["code"], result["status"]), (0, "declined"))
        self.assertEqual(self.fake.writes(), [])
        result = self.sync([row(title="Otro")], "c01", confirm=lambda info: info.fingerprint == self.info([row(title="Otro")]).fingerprint)
        self.assertEqual(result["status"], "updated")


class EngineConfirm(EngineCase):
    def test_only_an_exact_true_writes(self):
        self.seed(row())
        for name, answer in (("False", False), ("None", None), ("1", 1), ("si", "si"), ("True texto", "True"), ("lista", [True])):
            result = self.sync([row(title="Otro")], "c01", confirm=lambda info, a=answer: a)
            self.assertEqual((result["code"], result["status"]), (0, "declined"), name)
        self.assertEqual(self.fake.writes(), [])
        self.assertEqual(self.sync([row(title="Otro")], "c01", confirm=lambda info: True)["status"], "updated")

    def test_a_confirm_that_raises_is_confirm_failed_with_no_write(self):
        self.seed(row())

        def boom(info):
            raise RuntimeError("x")

        result = self.sync([row(title="Otro")], "c01", confirm=boom)
        self.assertEqual((result["code"], result["reason"]), (1, "confirm_failed"))
        self.assertEqual(self.fake.writes(), [])

    def test_confirm_receives_the_info_and_the_matches_are_persisted_only_after_it(self):
        seen = []
        self.seed(row())
        extra = self.fake.add(*(lambda w: (w["title"], w["description"], 0))(pm.render_task(row(key="c02", title="Dos"))))
        rows = [row(title="Otro"), row(key="c02", title="Dos")]
        result = self.sync(rows, "c01", confirm=lambda info: (seen.append(info), False)[1])
        self.assertEqual(self.persisted, [])
        self.assertEqual(seen[0].matches, (("c02", extra),))
        self.assertEqual(self.sync(rows, "c01")["matched"], ["c02"])
        self.assertEqual(self.persisted, [("c02", extra)])
        self.assertEqual(result["status"], "declined")

    def test_a_declined_or_nothing_never_persists_matches(self):
        extra = self.fake.add(*(lambda w: (w["title"], w["description"], 0))(pm.render_task(row(title="Dos"))))
        out = self.sync([row(title="Dos")], "c09")
        self.assertEqual((out["status"], out["pending_matches"], self.persisted), ("nothing", ["c01"], []))
        self.assertEqual(self.persisted, [])
        self.assertTrue(extra)

    def test_a_blocked_plan_persists_nothing(self):
        self.fake.add(*(lambda w: (w["title"], w["description"], 0))(pm.render_task(row())))
        self.fake.add(*(lambda w: (w["title"], w["description"], 0))(pm.render_task(row())))  # ambiguo
        result = self.sync([row()], "c01")
        self.assertEqual((result["code"], result["reason"]), (1, "blocked"))
        self.assertEqual((self.persisted, self.fake.writes()), ([], []))


class EngineGuards(EngineCase):
    def test_pagination_follows_the_next_link(self):
        for i in range(5):
            self.fake.add("[c9%d] ajena" % i)
        self.fake.page = 2
        out = self.preview([row()])
        self.assertEqual((out["code"], out["listed"]), (0, 5))
        self.assertEqual(self.fake.count("GET"), 3)

    def test_a_hostile_next_link_fails_closed(self):
        for link in ("https://evil.example" + LIST_PATH + "?$skiptoken=P1",
                     "https://graph.microsoft.com/v1.0/planner/buckets/%s/tasks?$skiptoken=P1" % OTHER_BUCKET,
                     "https://graph.microsoft.com" + LIST_PATH + "?$top=9", "https://graph.microsoft.com/v1.0/me"):
            self.reset()
            body = json.dumps({"value": [], "@odata.nextLink": link}).encode("ascii")
            self.fake.script["GETLIST"].append(("body", body))
            out = self.preview([row()])
            self.assertEqual((out["code"], out["reason"]), (1, "bad_response"), link)
            self.assertEqual(self.fake.count("GET"), 1)

    def test_a_next_link_that_repeats_fails_closed(self):
        link = "https://graph.microsoft.com" + LIST_PATH + "?$skiptoken=P1"
        body = json.dumps({"value": [], "@odata.nextLink": link}).encode("ascii")
        self.fake.script["GETLIST"].extend([("body", body), ("body", body)])
        self.assertEqual(self.preview([row()])["reason"], "bad_response")

    def test_more_than_the_page_limit_is_bucket_suspect(self):
        for i in range(sp.PAGES_MAX + 2):
            self.fake.add("[c9%d] ajena" % (i % 10))
        self.fake.page = 1
        out = self.preview([row()])
        self.assertEqual((out["code"], out["reason"]), (1, "bucket_suspect"))
        self.assertEqual(self.fake.count("GET"), sp.PAGES_MAX)
        self.assertEqual(self.fake.writes(), [])

    def test_a_suspicious_bucket_blocks_the_plan_while_rows_are_unmapped_but_not_a_fully_mapped_one(self):
        for i in range(3):
            self.fake.add("ajena %d" % i)
        tid = self.seed(row())
        with mock.patch.object(sp, "TASKS_SUSPECT", 4):
            out = self.preview([row(), row(key="c02", title="Dos")])
            self.assertEqual((out["code"], out["reason"]), (1, "bucket_suspect"))
            self.assertEqual(self.sync([row(), row(key="c02", title="Dos")], "c02")["reason"], "bucket_suspect")
            ok = self.preview([row(title="Otro")])
            self.assertEqual((ok["code"], ok["blocked"], len(ok["writes"])), (0, False, 1))
        self.assertEqual(self.fake.writes(), [])
        self.assertTrue(tid)

    def test_malformed_answers_fail_closed(self):
        good = {"id": "t%027d" % 1, "title": "x", "percentComplete": 0, "bucketId": BUCKET, "planId": PLAN,
                "@odata.etag": etag_of(1)}
        variants = [{"value": "no"}, {"value": [5]}, [1], {"a": 1}, {"value": [dict(good, id="corto")]},
                    {"value": [dict(good, percentComplete=True)]}, {"value": [dict(good, percentComplete=101)]},
                    {"value": [dict(good, percentComplete="0")]}, {"value": [dict(good, title=5)]},
                    {"value": [dict(good, bucketId=OTHER_BUCKET)]}, {"value": [dict(good, planId="Q" * 28)]},
                    {"value": [dict(good, **{"@odata.etag": "sin forma"})]}, {"value": [good, good]},
                    {"value": [dict(good, title="x" * (sp.TITLE_READ_MAX + 1))]},
                    {"value": [dict(good, title="\ud800")]}]
        for variant in variants:
            self.reset()
            self.fake.script["GETLIST"].append(("body", json.dumps(variant).encode("ascii")))
            out = self.preview([row()])
            self.assertEqual((out["code"], out["reason"]), (1, "bad_response"), variant)
            self.assertEqual(self.fake.writes(), [])

    def test_a_malformed_details_answer_fails_closed(self):
        self.seed(row())
        for variant in ({"description": "x"}, {"@odata.etag": "mal", "description": "x"}, {"@odata.etag": etag_of(1), "description": 5},
                        {"@odata.etag": etag_of(1), "id": "t%027d" % 77, "description": "x"}, [1]):
            self.reset()
            self.seed(row())
            self.fake.script["GETDET"].append(("body", json.dumps(variant).encode("ascii")))
            self.assertEqual(self.preview([row()])["reason"], "bad_response", variant)

    def test_bad_inputs_are_refused_before_any_request(self):
        client = self.client()
        for args in ((PLAN, "corto", [row()], self.mapping), ("corto", BUCKET, [row()], self.mapping),
                     (PLAN, BUCKET, "no es lista", self.mapping), (PLAN, BUCKET, [row(), row()], self.mapping),
                     (PLAN, BUCKET, [{"key": "c01"}], self.mapping), (PLAN, BUCKET, [row()], {"schema": 2, "cards": {}})):
            out = sp.preview_step(client, *args)
            self.assertEqual((out["code"], out["reason"]), (1, "bad_input"), args)
        self.assertEqual(self.fake.log, [])
        self.assertEqual(sp.sync_step(client, PLAN, BUCKET, [row()], self.mapping, 5, lambda i: True, self.persist)["reason"],
                         "bad_input")

    def test_a_row_with_notes_over_the_limit_is_a_problem_of_its_key_not_of_the_plan(self):
        big = row(key="c02", release=notes_release("n" * (sp.DESCRIPTION_MAX + 1)))
        rows = [row(), big]
        out = self.preview(rows)
        self.assertEqual((out["code"], out["blocked"], [w.key for w in out["writes"]]), (0, False, ["c01"]))
        self.assertIn(("desc_too_big", "c02"), out["warnings"])
        self.assertEqual(self.sync(rows, "c01")["status"], "created")
        result = self.sync(rows, "c02")
        self.assertEqual((result["code"], result["reason"], result["failed_key"]), (1, "desc_too_big", "c02"))
        self.assertEqual(self.fake.count("POST"), 1)
        self.assertIn(("desc_too_big", "c02"), result["warnings"])

    def test_a_skipped_key_in_the_map_is_not_reported_as_orphan(self):
        big = row(release=notes_release("n" * (sp.DESCRIPTION_MAX + 1)))
        self.mapping["cards"]["c01"] = self.fake.add("[c01] x")
        out = self.preview([big])
        self.assertEqual(out["warnings"], [("desc_too_big", "c01")])
        self.assertTrue(out["plan"]["unchanged"])

    def test_the_utf16_size_of_the_notes_counts(self):
        edge = row(release=notes_release("\U0001f600" * (sp.DESCRIPTION_MAX // 2)))
        self.assertEqual(self.sync([edge], "c01")["reason"], "desc_too_big")

    def test_an_orphan_of_the_map_is_a_warning_and_nothing_is_deleted(self):
        tid = self.fake.add("[c05] vieja")
        self.mapping["cards"]["c05"] = tid
        out = self.preview([row()])
        self.assertIn(("orphan", "c05"), out["warnings"])
        self.assertEqual(self.fake.writes(), [])

    def test_a_planted_duplicate_marker_only_warns(self):
        self.seed(row())
        self.fake.add("[c01] copia plantada")
        out = self.preview([row()])
        self.assertIn(("duplicate_marker", "c01"), out["warnings"])
        self.assertFalse(out["blocked"])
        self.assertEqual(self.persisted, [])

    def test_a_foreign_task_is_ignored(self):
        self.fake.add("tarea de otra persona")
        out = self.preview([row()])
        self.assertEqual([w.op for w in out["writes"]], ["create"])

    def test_the_listing_error_carries_the_status_and_nothing_else(self):
        self.fake.script["GETLIST"].append(("status", 503))
        out = self.preview([row()])
        self.assertEqual((out["code"], out["reason"], out["http_status"]), (1, "status", 503))
        self.assertNotIn(FakePlanner.ECHO, repr(out))

    def test_a_failed_read_by_id_names_the_key(self):
        self.mapping["cards"]["c01"] = "t%027d" % 5
        self.fake.script["GETTASK"].append(("status", 500))
        out = self.preview([row()])
        self.assertEqual((out["reason"], out["failed_key"], out["http_status"]), ("status", "c01", 500))

    def test_a_401_in_the_listing_stops_everything(self):
        self.fake.script["GETLIST"].append(("status", 401))
        result = self.sync([row()], "c01")
        self.assertEqual((result["code"], result["reason"]), (1, "unauthorized"))
        self.assertEqual(len(self.fake.log), 1)

    def test_died_during_the_write_is_not_swallowed(self):
        self.seed(row())

        def die(info):
            raise Died()

        with self.assertRaises(Died):
            self.sync([row(title="Otro")], "c01", confirm=die)
        self.assertEqual(self.fake.writes(), [])



class EngineNames(EngineCase):
    """plan_title y bucket_title: dos GET de plantilla cerrada, sin query, solo 200."""

    def test_they_return_the_titles_with_one_get_each(self):
        self.fake.plan_name = "Mi plan"
        self.fake.bucket_name = "Mi bucket"
        client = self.client()
        self.assertEqual(sp.plan_title(client, PLAN), "Mi plan")
        self.assertEqual(sp.bucket_title(client, BUCKET), "Mi bucket")
        self.assertEqual([(e["method"], e["path"]) for e in self.fake.log],
                         [("GET", "/v1.0/planner/plans/" + PLAN), ("GET", "/v1.0/planner/buckets/" + BUCKET)])

    def test_the_templates_are_closed(self):
        for method, path in (("POST", "/v1.0/planner/plans/" + PLAN), ("PATCH", "/v1.0/planner/plans/" + PLAN),
                             ("POST", "/v1.0/planner/buckets/" + BUCKET), ("PATCH", "/v1.0/planner/buckets/" + BUCKET),
                             ("GET", "/v1.0/planner/plans/" + PLAN + "?x=1"), ("GET", "/v1.0/planner/buckets/" + BUCKET + "?x=1"),
                             ("GET", "/v1.0/planner/plans/bad id"), ("GET", "/v1.0/planner/plans/" + PLAN + "/x"),
                             ("GET", "/v1.0/planner/plans/"), ("GET", "/v1.0/planner/buckets/")):
            with self.assertRaises(sp.PlannerError, msg=(method, path)) as ctx:
                sp._classify(method, path)
            self.assertEqual(ctx.exception.reason, "bad_response")
        self.assertEqual(sp._classify("GET", "/v1.0/planner/plans/" + PLAN), "plan")
        self.assertEqual(sp._classify("GET", "/v1.0/planner/buckets/" + BUCKET), "bucket")

    def test_a_response_with_another_id_or_a_bad_title_is_bad_response(self):
        bad = (b'{"id": "%s", "title": "x"}' % (b"Z" * 28), b'{"id": "%s"}' % PLAN.encode(), b'{"id": "%s", "title": 5}' % PLAN.encode(),
               b'{"id": "%s", "title": "%s"}' % (PLAN.encode(), b"a" * 513), b'{"id": "%s", "title": "\\ud800"}' % PLAN.encode(),
               b'[]', b'{"id": "%s", "title": null}' % PLAN.encode())
        for body in bad:
            self.reset()
            self.fake.script["GETPLAN"].append(("body", body))
            with self.assertRaises(sp.PlannerError, msg=body) as ctx:
                sp.plan_title(self.client(), PLAN)
            self.assertEqual(ctx.exception.reason, "bad_response")

    def test_a_title_of_exactly_the_maximum_is_accepted(self):
        self.fake.bucket_name = "b" * sp.NAME_MAX
        self.assertEqual(sp.bucket_title(self.client(), BUCKET), "b" * sp.NAME_MAX)
        self.fake.bucket_name = "\U0001F600" * (sp.NAME_MAX // 2)
        self.assertEqual(len(sp.bucket_title(self.client(), BUCKET)), sp.NAME_MAX // 2)
        self.fake.bucket_name = "\U0001F600" * (sp.NAME_MAX // 2 + 1)
        with self.assertRaises(sp.PlannerError):
            sp.bucket_title(self.client(), BUCKET)

    def test_invalid_ids_ask_nothing(self):
        for ident in ("", "x", None, "a b" * 10):
            with self.assertRaises(sp.PlannerError) as ctx:
                sp.plan_title(self.client(), ident)
            self.assertEqual(ctx.exception.reason, "bad_input")
        self.assertEqual(self.fake.log, [])

    def test_errors_keep_their_fixed_reasons_and_status(self):
        self.fake.script["GETBUCKET"].append(("status", 404))
        with self.assertRaises(sp.PlannerError) as ctx:
            sp.bucket_title(self.client(), BUCKET)
        self.assertEqual((ctx.exception.reason, ctx.exception.http_status), ("not_found", 404))
        self.fake.script["GETPLAN"].append(("status", 401))
        client = self.client()
        with self.assertRaises(sp.PlannerError) as ctx:
            sp.plan_title(client, PLAN)
        self.assertEqual(ctx.exception.reason, "unauthorized")
        n = len(self.fake.log)
        with self.assertRaises(sp.PlannerError):
            sp.bucket_title(client, BUCKET)
        self.assertEqual(len(self.fake.log), n)   # cliente detenido


class EngineProbe(EngineCase):
    """probe_task: solo GET; `absent` es la unica respuesta que autoriza quitar la entrada del mapa. Que un 404 de Graph
    signifique tarea borrada es un SUPUESTO sin verificar contra Microsoft real."""

    GONE = "t%027d" % 99

    def probe(self, ident=None):
        return sp.probe_task(self.client(), PLAN, BUCKET, self.GONE if ident is None else ident)

    def writes_seen(self):
        return [e["method"] for e in self.fake.log if e["method"] != "GET"]

    def test_absent_needs_a_listing_without_the_id_and_a_404_by_id(self):
        self.fake.add("otra")
        out = self.probe()
        self.assertEqual(out, {"code": 0, "state": "absent", "reason": None, "http_status": None})
        self.assertEqual([e["method"] for e in self.fake.log], ["GET", "GET"])
        self.assertEqual(self.writes_seen(), [])

    def test_present_when_listed_and_no_second_request(self):
        tid = self.fake.add("x")
        out = self.probe(tid)
        self.assertEqual((out["code"], out["state"]), (0, "present"))
        self.assertEqual(len(self.fake.log), 1)

    def test_moved_to_another_bucket_or_plan(self):
        for kwargs in ({"bucket": "C" * 28}, {"bucket": "C" * 28, "plan": "Q" * 28}, {"plan": "Q" * 28}):
            self.reset()
            tid = self.fake.add("x", **kwargs)
            if "bucket" not in kwargs:
                self.fake.script["GETLIST"].append(("body", b'{"value": []}'))  # Graph no la listaria en este bucket
            out = self.probe(tid)
            self.assertEqual((out["code"], out["state"]), (0, "moved"), kwargs)

    def test_a_task_in_place_but_not_listed_is_present_never_absent(self):
        tid = self.fake.add("x")
        self.fake.script["GETLIST"].append(("body", b'{"value": []}'))
        self.assertEqual(self.probe(tid)["state"], "present")

    def test_every_other_status_by_id_fails_and_authorizes_nothing(self):
        for status in (401, 403, 409, 412, 500, 503, 400, 410):
            self.reset()
            self.fake.script["GETTASK"].append(("status", status))
            out = self.probe()
            self.assertEqual((out["code"], out["state"], out["http_status"]), (1, "failed", status), status)
            self.assertIsNotNone(out["reason"])
            self.assertNotIn(FakePlanner.ECHO, repr(out))

    def test_every_status_of_the_listing_fails_without_a_second_request(self):
        for status in (401, 403, 404, 409, 412, 500):
            self.reset()
            self.fake.script["GETLIST"].append(("status", status))
            out = self.probe()
            self.assertEqual((out["code"], out["state"], out["http_status"]), (1, "failed", status), status)
            self.assertEqual(len(self.fake.log), 1)

    def test_a_404_of_the_listing_is_not_a_deleted_task(self):
        self.fake.script["GETLIST"].append(("status", 404))
        out = self.probe()
        self.assertEqual((out["state"], out["reason"]), ("failed", "not_found"))

    def test_transport_errors_and_rate_limit_are_failed_with_their_fixed_reason(self):
        for reason in ("timeout", "connection", "tls", "bad_json"):
            self.reset()
            self.fake.script["GETLIST"].append(("error", reason))
            out = self.probe()
            self.assertEqual((out["code"], out["state"], out["reason"]), (1, "failed", reason))
        self.reset()
        self.fake.script["GETLIST"].extend([("retry", 429, "1")] * 4)
        out = self.probe()
        self.assertEqual((out["state"], out["reason"]), ("failed", "rate_limited"))

    def test_invalid_answers_fail(self):
        self.fake.script["GETLIST"].append(("body", b'{"value": 3}'))
        self.assertEqual(self.probe()["state"], "failed")
        self.reset()
        tid = self.fake.add("x", bucket="C" * 28)
        self.fake.script["GETTASK"].append(("body", b'{"id": "nope"}'))
        out = self.probe(tid)
        self.assertEqual((out["state"], out["reason"]), ("failed", "bad_response"))

    def test_too_many_pages_or_tasks_fail_as_bucket_suspect(self):
        self.fake.page = 1
        for _n in range(sp.PAGES_MAX + 1):
            self.fake.add("t")
        out = self.probe("t%027d" % 999)
        self.assertEqual((out["state"], out["reason"]), ("failed", "bucket_suspect"))
        self.reset()
        for _n in range(sp.TASKS_SUSPECT):
            self.fake.add("t")
        out = self.probe("t%027d" % 999)
        self.assertEqual((out["state"], out["reason"]), ("failed", "bucket_suspect"))
        self.assertEqual(self.probe(sorted(self.fake.tasks)[0])["state"], "present")

    def test_401_409_and_412_halt_the_client(self):
        for status in (401, 412, 409):
            self.reset()
            client = self.client()
            self.fake.script["GETTASK"].append(("status", status))
            self.assertEqual(sp.probe_task(client, PLAN, BUCKET, self.GONE)["state"], "failed")
            before = len(self.fake.log)
            with self.assertRaises(sp.PlannerError):
                client.request("GET", "/v1.0/planner/tasks/" + "t%027d" % 1)
            self.assertEqual(len(self.fake.log), before)

    def test_a_401_in_the_listing_stops_before_the_second_request(self):
        self.fake.script["GETLIST"].append(("status", 401))
        out = self.probe()
        self.assertEqual((out["state"], out["reason"], out["http_status"]), ("failed", "unauthorized", 401))
        self.assertEqual(len(self.fake.log), 1)

    def test_never_writes_in_any_scenario(self):
        for pick in ("here", "gone", "moved"):
            self.reset()
            ids = {"here": self.fake.add("x"), "gone": self.GONE, "moved": self.fake.add("y", bucket="C" * 28)}
            self.probe(ids[pick])
            self.assertEqual(self.writes_seen(), [], pick)
        self.assertEqual(self.persisted, [])

    def test_invalid_ids_raise_before_sending_anything(self):
        good = "t%027d" % 1
        for plan, bucket, ident in (("x", BUCKET, good), (PLAN, "x", good), (PLAN, BUCKET, "x"), (PLAN, BUCKET, None),
                                    (PLAN, BUCKET, good + "/details"), (PLAN, BUCKET, "t" * 27 + "?"),
                                    (None, BUCKET, good)):
            with self.assertRaises(sp.PlannerError) as cm:
                sp.probe_task(self.client(), plan, bucket, ident)
            self.assertEqual(cm.exception.reason, "bad_input")
        self.assertEqual(self.fake.log, [])

    def test_the_result_has_exactly_four_keys_and_no_graph_text(self):
        self.fake.script["GETTASK"].append(("status", 500))
        out = self.probe()
        self.assertEqual(sorted(out), ["code", "http_status", "reason", "state"])
        self.assertNotIn(FakePlanner.ECHO, repr(out))
        self.assertIn(out["reason"], sp.REASONS)

    def test_a_200_by_id_that_answers_another_id_fails_as_bad_response(self):
        other = json.dumps({"id": "t%027d" % 7, "title": "otra", "percentComplete": 0, "bucketId": BUCKET, "planId": PLAN,
                            "@odata.etag": 'W/"x1"'}).encode("ascii")
        self.fake.script["GETTASK"].append(("body", other))
        out = self.probe()
        self.assertEqual((out["code"], out["state"], out["reason"]), (1, "failed", "bad_response"))

    def test_an_id_on_page_two_is_present_and_the_requests_are_counted(self):
        self.fake.page = 2
        ids = [self.fake.add("t%d" % n) for n in range(3)]
        out = self.probe(sorted(ids)[2])
        self.assertEqual((out["code"], out["state"]), (0, "present"))
        self.assertEqual([e["method"] for e in self.fake.log], ["GET", "GET"])
        self.assertIn("skiptoken", self.fake.log[1]["path"])

    def test_a_hostile_next_link_through_the_probe_fails_closed(self):
        for link in ("https://evil.example/v1.0/planner/buckets/%s/tasks?$skiptoken=P1" % BUCKET,
                     "https://graph.microsoft.com/v1.0/planner/buckets/%s/tasks?$skiptoken=P1" % ("C" * 28),
                     "https://graph.microsoft.com/v1.0/planner/buckets/%s/tasks?$top=1" % BUCKET):
            self.reset()
            body = json.dumps({"value": [], "@odata.nextLink": link}).encode("ascii")
            self.fake.script["GETLIST"].append(("body", body))
            out = self.probe()
            self.assertEqual((out["code"], out["state"], out["reason"]), (1, "failed", "bad_response"), link)
            self.assertEqual(len(self.fake.log), 1)

    def test_the_closed_tuple_of_states(self):
        self.assertEqual(sp.PROBE_STATES, ("absent", "present", "moved", "failed"))
        for ident in (self.GONE, self.fake.add("x"), self.fake.add("y", bucket="C" * 28)):
            self.assertIn(self.probe(ident)["state"], sp.PROBE_STATES)
        with self.assertRaises(ValueError):
            sp._probe("archived")

    def test_only_closed_get_templates_are_used(self):
        self.fake.add("x")
        self.probe()
        for entry in self.fake.log:
            self.assertEqual(entry["method"], "GET")
            self.assertTrue(entry["path"].startswith("/v1.0/planner/"))


class ProbeMutants(EngineCase):
    """Mutantes ejecutados: cada cambio roto del modulo debe cambiar el resultado del escenario que lo vigila."""

    def run_mutant(self, old, new, scenario):
        text = module_text()
        self.assertEqual(text.count(old), 1, old)
        namespace = {"__name__": "sl_planner_mutant"}
        exec(compile(text.replace(old, new), "sl_planner_mutant", "exec"), namespace)
        fake = FakePlanner(self.token)
        client = namespace["Client"](ms.MsCredentials(self.token), transport=fake, clock=self.clock,
                                     sleep=self.clock.sleep)
        return scenario(namespace["probe_task"], client, fake)

    @staticmethod
    def listing_404(probe, client, fake):
        fake.script["GETLIST"].append(("status", 404))
        return probe(client, PLAN, BUCKET, "t%027d" % 99)["state"]

    @staticmethod
    def status_410(probe, client, fake):
        fake.script["GETTASK"].append(("status", 410))
        return probe(client, PLAN, BUCKET, "t%027d" % 99)["state"]

    @staticmethod
    def moved(probe, client, fake):
        return probe(client, PLAN, BUCKET, fake.add("x", bucket="C" * 28))["state"]

    @staticmethod
    def present(probe, client, fake):
        return probe(client, PLAN, BUCKET, fake.add("x"))["state"]

    def test_the_unmutated_module_gives_the_expected_states(self):
        real = lambda scenario: self.run_mutant("UNMAP_ABSENT_STATUS = 404", "UNMAP_ABSENT_STATUS = 404", scenario)
        self.assertEqual(real(self.listing_404), "failed")
        self.assertEqual(real(self.status_410), "failed")
        self.assertEqual(real(self.moved), "moved")
        self.assertEqual(real(self.present), "present")

    def test_any_status_by_id_as_absent_is_caught(self):
        self.assertEqual(self.run_mutant('failure[0] == "not_found" and failure[1] == UNMAP_ABSENT_STATUS',
                                         'failure[0] == "status" or failure[0] == "not_found"', self.status_410),
                         "absent")

    def test_a_listing_404_ignored_is_caught(self):
        self.assertEqual(self.run_mutant('        return _probe("failed", failure[0], failure[1])\n    if task_id in',
                                         '        return _probe("absent")\n    if task_id in', self.listing_404),
                         "absent")

    def test_moved_collapsed_into_absent_or_present_is_caught(self):
        self.assertEqual(self.run_mutant('return _probe("moved")', 'return _probe("absent")', self.moved), "absent")
        self.assertEqual(self.run_mutant('if task["bucketId"] != bucket_id or task["planId"] != plan_id:\n        return _probe("moved")',
                                         'if task["planId"] != plan_id:\n        return _probe("moved")', self.moved), "present")

    def test_dropping_the_wanted_id_check_is_caught(self):
        other = json.dumps({"id": "t%027d" % 7, "title": "otra", "percentComplete": 0, "bucketId": BUCKET, "planId": PLAN,
                            "@odata.etag": 'W/"x1"'}).encode("ascii")

        def scenario(probe, client, fake):
            fake.script["GETTASK"].append(("body", other))
            return probe(client, PLAN, BUCKET, "t%027d" % 99)["state"]
        self.assertEqual(scenario(sp.probe_task, self.client(), self.fake), "failed")
        self.assertEqual(self.run_mutant("_one_task(item, plan_id, bucket_id, wanted=task_id, same_place=False)",
                                         "_one_task(item, plan_id, bucket_id, same_place=False)", scenario), "present")

    def test_a_write_method_in_the_probe_is_caught_by_the_template_check(self):
        text = module_text()
        start = text.index("def probe_task(")
        body = text[start:text.index("\ndef _name_of", start)]
        self.assertNotIn('"POST"', body)
        self.assertNotIn('"PATCH"', body)
        self.assertEqual(body.count("client.request("), 1)


class EngineDescribe(EngineCase):
    def test_the_text_is_fixed_and_hides_the_description_and_hidden_characters(self):
        self.seed(row())
        out = self.preview([row(title="Con\u202eoculto", status="Done", release=notes_release("- una nota secreta"))])
        lines = sp.describe_write(out["writes"][0])
        text = "\n".join(lines)
        self.assertIn("Operacion: actualizar una tarea de Planner", text)
        self.assertIn("<U+202E>", text)
        self.assertNotIn("\u202e", text)
        self.assertNotIn("una nota secreta", text)
        self.assertIn("Huella de la escritura: " + out["writes"][0].fingerprint, text)
        self.assertIn("escritura externa", text)
        self.assertTrue(text.isascii())

    def test_the_question_shows_the_plan_id_and_says_an_update_replaces_the_description(self):
        self.seed(row())
        lines = sp.describe_write(self.preview([row(title="Otro")])["writes"][0])
        self.assertIn("Plan destino (id): " + PLAN, lines)
        self.assertTrue(any("ya existe" in line and "descripcion se reemplaza" in line for line in lines), lines)
        create = sp.describe_write(self.preview([row(key="c02", title="Dos")])["writes"][0])
        self.assertTrue(any(line.startswith("Plan destino") for line in create))
        self.assertFalse(any("ya existe" in line for line in create))

    def test_a_create_names_no_task_id_and_a_match_lists_the_pairs(self):
        lines = sp.describe_write(self.preview([row()])["writes"][0])
        self.assertIn("Operacion: crear una tarea en Planner", lines)
        self.assertFalse(any(line.startswith("Tarea de Planner") for line in lines))

    def test_only_a_write_info_is_accepted(self):
        for bad in (None, (), ("a",) * 10, [1] * 10):
            assert_planner(self, lambda: sp.describe_write(bad), "bad_input")


class EngineForeignTask(EngineCase):
    """Revision de seguridad, M1: una tarea ajena con prefijo [cNN] y descripcion propia no se empareja ni se actualiza."""

    def test_a_foreign_task_with_text_is_neither_matched_nor_overwritten(self):
        foreign = self.fake.add("[c01] de otra persona", "notas ajenas que nadie debe pisar")
        out = self.preview([row()])
        self.assertEqual((out["code"], out["matches"], out["blocked"]), (0, {}, False))
        self.assertEqual([w.op for w in out["writes"]], ["create"])
        result = self.sync([row()], "c01")
        self.assertEqual((result["code"], result["status"], result["matched"]), (0, "created", []))
        self.assertEqual(self.fake.tasks[foreign]["description"], "notas ajenas que nadie debe pisar")
        self.assertEqual(self.fake.tasks[foreign]["title"], "[c01] de otra persona")
        for entry in self.fake.writes():
            self.assertNotIn(foreign, entry["path"])
        self.assertEqual(self.persisted[0][0], "c01")
        self.assertNotEqual(self.persisted[0][1], foreign)  # queda un duplicado de prefijo, documentado

    def test_a_task_with_an_empty_or_null_description_is_still_matched(self):
        for text in (None, ""):
            self.reset()
            tid = self.fake.add(pm.render_task(row())["title"], text)
            out = self.preview([row()])
            self.assertEqual(out["matches"], {"c01": tid}, text)
            self.assertEqual([w.op for w in out["writes"]], ["update"], text)


class EngineEarlyReturnsKeepTheWarnings(EngineCase):
    def test_the_oversize_description_warning_survives_a_blocked_or_suspect_plan(self):
        big = row(key="c02", release=notes_release("n" * (sp.DESCRIPTION_MAX + 1)))
        self.fake.add("[c01] uno")
        self.fake.add("[c01] dos")  # ambiguo: el plan se bloquea antes de plan_sync
        out = self.preview([row(), big])
        self.assertTrue(out["blocked"])
        self.assertIn(("desc_too_big", "c02"), out["warnings"])
        self.reset()
        for i in range(3):
            self.fake.add("ajena %d" % i)
        with mock.patch.object(sp, "TASKS_SUSPECT", 3):
            out = self.preview([row(), big])
        self.assertEqual(out["reason"], "bucket_suspect")
        self.assertIn(("desc_too_big", "c02"), out["warnings"])


class EngineShown(unittest.TestCase):
    def test_lookalikes_and_stray_marks_are_shown_as_codes(self):
        self.assertEqual(sp._shown("a\u202eb"), "a<U+202E>b")
        self.assertEqual(sp._shown("\u0301x"), "<U+0301>x")
        self.assertEqual(sp._shown("a\u00a0b"), "a<U+00A0>b")
        self.assertEqual(sp._shown("texto normal"), "texto normal")


class EngineBadShapeNeverRaises(EngineCase):
    def test_a_failure_building_the_writes_is_bad_input_without_raising(self):
        self.seed(row())
        with mock.patch.object(sp, "_infos", side_effect=KeyError("x")):
            out = self.preview([row(title="Otro")])
            self.assertEqual((out["code"], out["reason"], out["blocked"], out["writes"]), (1, "bad_input", True, []))
            result = self.sync([row(title="Otro")], "c01")
            self.assertEqual((result["code"], result["reason"]), (1, "bad_input"))
        self.assertEqual(self.fake.writes(), [])


class EngineUntrustedText(EngineCase):
    def test_text_from_planner_never_reaches_the_results_or_the_description_lines(self):
        marker = "MARCA-" + secrets.token_hex(6)
        self.fake.add("[c01] " + marker)
        self.fake.add("tarea con " + marker)
        out = self.preview([row()])
        lines = "\n".join(sp.describe_write(w) and "\n".join(sp.describe_write(w)) for w in out["writes"])
        self.assertNotIn(marker, repr(out["warnings"]) + repr(out["view_problems"]) + lines)

    def test_the_result_dicts_are_made_of_plain_data(self):
        self.seed(row())
        result = self.sync([row(title="Otro")], "c01")
        self.assertEqual(sorted(result), ["code", "failed_key", "http_status", "id", "key", "matched", "op", "partial",
                                          "pending_matches", "status", "warnings"])
        json.dumps(result)


if __name__ == "__main__":
    unittest.main()
