"""Pruebas del servidor de la UI local (Fase 7, T4): casos 20 a 28 del plan
docs/plans/2026-11-30-fase7-ui-local.md y los controles S1 a S10 de su seccion 3.4.

El servidor se levanta en 127.0.0.1, puerto 0, dentro de un hilo y se cierra siempre (addCleanup). Las peticiones usan
http.client o un socket crudo; no hay red externa, no se toca ~/.claude ni se crea nada en el repositorio. Los
manejadores de API de T4 son de relleno: las pruebas los reemplazan por espias en server.handlers. Solo biblioteca
estandar.
"""

import ast
import builtins
import http.client
import http.server
import io
import json
import os
import re
import shutil
import socket
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import names as nm  # noqa: E402
import ui_server as us  # noqa: E402

SERVER_FILE = os.path.join(ROOT, "tools", "ui_server.py")
STATIC_DIR = os.path.join(ROOT, "tools", "ui_static")
STATIC_FILES = ("index.html", "app.js", "app.css")
TOKEN_HEADER = "X-SyncLayer-Token"

# Oraculo independiente: las cabeceras de S7 tal como las fija el plan (3.4).
EXPECTED_SECURITY = {
    "Content-Security-Policy": ("default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
                                "base-uri 'none'; form-action 'none'; frame-ancestors 'none'"),
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Cross-Origin-Opener-Policy": "same-origin",
}


def read_text(path):
    with open(path, "rb") as f:
        return f.read().decode("utf-8").replace("\r\n", "\n")


class ServerCase(unittest.TestCase):
    """Base: levanta un servidor por prueba y lo cierra siempre."""

    def start(self, runner=None, **kw):
        tmp = tempfile.mkdtemp(prefix="synclayer-test-ui-")
        self.addCleanup(shutil.rmtree, tmp, True)
        config = us.ServerConfig(target=tmp)
        server = us.make_server(config, runner=runner, **kw)
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
        thread.start()
        quiet = mock.patch.object(sys, "stderr", io.StringIO())
        quiet.start()
        self.addCleanup(quiet.stop)

        def stop():
            server.shutdown()
            server.server_close()
            thread.join(5)

        self.addCleanup(stop)
        self.server = server
        self.thread = thread
        self.port = server.server_address[1]
        self.token = server.token
        self.calls = []
        return server

    def spy(self, status=200, obj=None):
        def handler(server, body):
            self.calls.append(body)
            return status, (obj if obj is not None else {"ok": True})

        return handler

    def spy_all(self):
        for path in us.API_ROUTES:
            self.server.handlers[path] = self.spy()

    def hostv(self):
        return "127.0.0.1:%d" % self.port

    def req(self, method, path, headers=(), body=None, host="default", token="default", raw_headers=False):
        """Peticion con http.client. headers: lista de (nombre, valor) (se permiten repetidos).
        host: 'default', None (omitir), una cadena o una lista. token: 'default', None o cadena."""
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            conn.putrequest(method, path, skip_host=True, skip_accept_encoding=True)
            if host == "default":
                host = self.hostv()
            if host is not None:
                for h in (host if isinstance(host, list) else [host]):
                    conn.putheader("Host", h)
            if token == "default":
                token = self.token
            if token is not None:
                conn.putheader(TOKEN_HEADER, token)
            for name, value in headers:
                conn.putheader(name, value)
            conn.endheaders(message_body=body)
            resp = conn.getresponse()
            data = resp.read()
            return resp.status, resp.getheaders(), data
        finally:
            conn.close()

    def post(self, path, obj=None, raw=None, ctype="application/json", origin="default", extra=(), **kw):
        data = raw if raw is not None else json.dumps(obj if obj is not None else {}).encode("ascii")
        if origin == "default":
            origin = "http://127.0.0.1:%d" % self.port
        headers = []
        if origin is not None:
            headers.append(("Origin", origin))
        if ctype is not None:
            headers.append(("Content-Type", ctype))
        headers.append(("Content-Length", str(len(data))))
        headers.extend(extra)
        return self.req("POST", path, headers=headers, body=data, **kw)

    def raw(self, data, shutdown_write=False):
        s = socket.create_connection(("127.0.0.1", self.port), timeout=10)
        try:
            s.sendall(data)
            if shutdown_write:
                s.shutdown(socket.SHUT_WR)
            chunks = []
            while True:
                try:
                    c = s.recv(65536)
                except OSError:
                    break
                if not c:
                    break
                chunks.append(c)
            return b"".join(chunks)
        finally:
            s.close()


def header_map(headers):
    out = {}
    for k, v in headers:
        out.setdefault(k.lower(), []).append(v)
    return out


# --- caso 20: escucha (S1) ---

class Listen(ServerCase):
    def test_address_is_loopback(self):
        self.start()
        self.assertEqual(self.server.server_address[0], "127.0.0.1")
        self.assertEqual(us.BIND_HOST, "127.0.0.1")

    def test_reuse_address_false(self):
        self.start()
        self.assertIs(us.UIServer.allow_reuse_address, False)
        self.assertIs(self.server.allow_reuse_address, False)

    def test_daemon_threads_and_handler_base(self):
        self.start()
        self.assertTrue(self.server.daemon_threads)
        self.assertTrue(issubclass(us.UIHandler, http.server.BaseHTTPRequestHandler))
        self.assertFalse(issubclass(us.UIHandler, http.server.SimpleHTTPRequestHandler))

    def test_port_cannot_be_taken_twice(self):
        # allow_reuse_address falso y SO_EXCLUSIVEADDRUSE en Windows: ni otro servidor ni un socket crudo con
        # SO_REUSEADDR (el caso que SO_EXCLUSIVEADDRUSE impide en Windows) pueden ligar el mismo puerto.
        self.start()
        with self.assertRaises(OSError):
            second = us.make_server(us.ServerConfig(target=None, port=self.port))
            second.server_close()
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.addCleanup(s.close)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        with self.assertRaises(OSError):
            s.bind(("127.0.0.1", self.port))

    def test_static_no_wildcard_address_no_host_option(self):
        text = read_text(SERVER_FILE)
        self.assertNotIn("--host", text)
        tree = ast.parse(text)
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                self.assertNotEqual(node.value, "0.0.0.0")
            if isinstance(node, ast.Tuple) and len(node.elts) == 2:
                first = node.elts[0]
                if isinstance(first, ast.Constant) and isinstance(first.value, str):
                    self.assertNotEqual(first.value, "")
        names = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
        names |= {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
        self.assertNotIn("SimpleHTTPRequestHandler", names)
        self.assertIn("SO_EXCLUSIVEADDRUSE", text)

    def test_bind_literal_is_fixed(self):
        # make_server siempre liga (BIND_HOST, puerto): el argumento de configuracion no puede cambiar la direccion.
        cfg = us.ServerConfig(target=None)
        self.assertFalse(hasattr(cfg, "host"))
        server = us.make_server(cfg)
        self.addCleanup(server.server_close)
        self.assertEqual(server.server_address[0], "127.0.0.1")

    def test_port_validation(self):
        for bad in (-1, 65536, "80", None, True, 1.5):
            with self.assertRaises(ValueError):
                us.ServerConfig(target=None, port=bad)

    def test_token_per_server(self):
        self.start()
        a = self.token
        self.assertGreaterEqual(len(a), 43)
        self.assertRegex(a, r"^[A-Za-z0-9_-]+\Z")
        other = us.make_server(us.ServerConfig(target=None))
        self.addCleanup(other.server_close)
        self.assertNotEqual(a, other.token)

    def test_static_token_compare_digest(self):
        text = read_text(SERVER_FILE)
        tree = ast.parse(text)
        attrs = [n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)]
        self.assertIn("compare_digest", attrs)
        self.assertIn("token_urlsafe", attrs)


# --- caso 21: Host (S2) ---

class HostCheck(ServerCase):
    def setUp(self):
        self.start()
        self.spy_all()

    def test_valid_hosts_pass(self):
        h = "127.0.0.1:%d" % self.port
        self.assertEqual(self.req("GET", "/", host=h)[0], 200, h)
        self.assertEqual(self.req("GET", "/api/state", host=h)[0], 200, h)

    def test_localhost_rejected(self):
        # localhost resuelve primero a ::1 y el servidor solo escucha IPv4: no es un Host valido.
        h = "localhost:%d" % self.port
        for path in ("/", "/api/state"):
            self.assertEqual(self.req("GET", path, host=h)[0], 403, path)
        self.assertEqual(self.calls, [])

    def test_invalid_hosts_rejected(self):
        p = self.port
        bad = ["evil.example:%d" % p, "127.0.0.1:%d" % (p + 1), "127.0.0.1", "localhost", "LOCALHOST:%d" % p,
               "Localhost:%d" % p, "[::1]:%d" % p, "127.0.0.1:%d:80" % p, "", "127.0.0.1.evil.example:%d" % p,
               "0.0.0.0:%d" % p, "127.0.0.1:0%d" % p]
        for h in bad:
            for path in ("/", "/app.js", "/api/state", "/nope"):
                status, headers, body = self.req("GET", path, host=h)
                self.assertEqual(status, 403, (h, path))
        self.assertEqual(self.calls, [])

    def test_host_absent_and_repeated(self):
        for path in ("/", "/api/state"):
            self.assertEqual(self.req("GET", path, host=None)[0], 403)
            self.assertEqual(self.req("GET", path, host=[self.hostv(), self.hostv()])[0], 403)
            self.assertEqual(self.req("GET", path, host=[self.hostv(), "evil.example:1"])[0], 403)
        self.assertEqual(self.calls, [])

    def test_host_checked_before_route_and_method(self):
        self.assertEqual(self.req("PUT", "/", host="evil.example:1")[0], 403)
        self.assertEqual(self.req("GET", "/nope", host="evil.example:1")[0], 403)


# --- caso 22: Origin (S4) ---

class OriginCheck(ServerCase):
    def setUp(self):
        self.start()
        self.spy_all()

    def origins(self):
        return ["http://127.0.0.1:%d" % self.port]

    def test_localhost_origin_rejected(self):
        o = "http://localhost:%d" % self.port
        self.assertEqual(self.req("GET", "/api/state", headers=[("Origin", o)])[0], 403)
        self.assertEqual(self.post("/api/dryrun", {}, origin=o)[0], 403)
        self.assertEqual(self.calls, [])

    def test_same_origin_passes(self):
        for o in self.origins():
            self.assertEqual(self.req("GET", "/api/state", headers=[("Origin", o)])[0], 200)
            self.assertEqual(self.post("/api/dryrun", {}, origin=o)[0], 200)
        self.assertEqual(self.req("GET", "/api/state", headers=[("Sec-Fetch-Site", "same-origin")])[0], 200)

    def test_bad_origin_rejected(self):
        p = self.port
        bad = ["http://evil.example", "http://evil.example:%d" % p, "null", "http://127.0.0.1:%d" % (p + 1),
               "https://127.0.0.1:%d" % p, "http://127.0.0.1:%d/" % p, "HTTP://127.0.0.1:%d" % p, "http://127.0.0.1",
               "", "http://127.0.0.1:%d.evil.example" % p]
        for o in bad:
            self.assertEqual(self.req("GET", "/api/state", headers=[("Origin", o)])[0], 403, o)
            self.assertEqual(self.post("/api/dryrun", {}, origin=o)[0], 403, o)
        self.assertEqual(self.calls, [])

    def test_repeated_origin_rejected(self):
        o = self.origins()[0]
        self.assertEqual(self.req("GET", "/api/state", headers=[("Origin", o), ("Origin", o)])[0], 403)
        self.assertEqual(self.calls, [])

    def test_post_without_origin_rejected(self):
        self.assertEqual(self.post("/api/dryrun", {}, origin=None)[0], 403)
        self.assertEqual(self.calls, [])

    def test_sec_fetch_site_must_be_same_origin(self):
        for v in ("cross-site", "same-site", "none", "", "SAME-ORIGIN"):
            self.assertEqual(self.req("GET", "/api/state", headers=[("Sec-Fetch-Site", v)])[0], 403, v)
            self.assertEqual(self.post("/api/dryrun", {}, extra=[("Sec-Fetch-Site", v)])[0], 403, v)
        self.assertEqual(self.req("GET", "/api/state", headers=[("Sec-Fetch-Site", "same-origin"),
                                                                ("Sec-Fetch-Site", "same-origin")])[0], 403)
        self.assertEqual(self.calls, [])

    def test_csrf_text_plain_form_post(self):
        # Un formulario ajeno: POST text/plain, sin token, con Origin ajeno. Nunca llega al manejador.
        status, _, _ = self.post("/api/config/save", raw=b'{"level":1}', ctype="text/plain",
                                 origin="http://evil.example", token=None)
        self.assertEqual(status, 403)
        status, _, _ = self.post("/api/config/save", raw=b'{"level":1}', ctype="text/plain", token=None)
        self.assertEqual(status, 401)
        status, _, _ = self.post("/api/config/save", raw=b'{"level":1}', ctype="text/plain")
        self.assertEqual(status, 415)
        self.assertEqual(self.calls, [])

    def test_static_ignores_origin(self):
        # S4 es solo de /api/: los estaticos no llevan datos.
        self.assertEqual(self.req("GET", "/", headers=[("Origin", "http://evil.example")])[0], 200)


# --- caso 23: token (S5) ---

class TokenCheck(ServerCase):
    def setUp(self):
        self.start()
        self.spy_all()

    def test_missing_and_wrong_token(self):
        t = self.token
        for tok in (None, "", "x", t[:-1], t + "x", t.upper() if t.upper() != t else t[::-1]):
            self.assertEqual(self.req("GET", "/api/state", token=tok)[0], 401, repr(tok))
            self.assertEqual(self.post("/api/dryrun", {}, token=tok)[0], 401, repr(tok))
        self.assertEqual(self.calls, [])

    def test_prefix_and_length(self):
        for n in range(0, len(self.token)):
            self.assertEqual(self.req("GET", "/api/state", token=self.token[:n])[0], 401)
        self.assertEqual(self.calls, [])

    def test_token_in_url_body_cookie_not_accepted(self):
        t = self.token
        self.assertEqual(self.req("GET", "/api/state?t=" + t, token=None)[0], 404)
        self.assertEqual(self.req("GET", "/api/state?token=" + t)[0], 404)
        self.assertEqual(self.req("GET", "/api/state/" + t, token=None)[0], 404)
        self.assertEqual(self.post("/api/dryrun", raw=json.dumps({"token": t}).encode(), token=None)[0], 401)
        self.assertEqual(self.req("GET", "/api/state", token=None, headers=[("Cookie", "token=" + t)])[0], 401)
        self.assertEqual(self.req("GET", "/api/state", token=None, headers=[("Authorization", "Bearer " + t)])[0], 401)
        self.assertEqual(self.calls, [])

    def test_repeated_token_header_rejected(self):
        status, _, _ = self.req("GET", "/api/state", headers=[(TOKEN_HEADER, self.token)])
        self.assertEqual(status, 401)
        self.assertEqual(self.calls, [])

    def test_valid_token_case_insensitive_name(self):
        status, _, _ = self.req("GET", "/api/state", token=None, headers=[("x-synclayer-token", self.token)])
        self.assertEqual(status, 200)

    def test_token_not_in_any_response_nor_log(self):
        log = io.StringIO()
        with mock.patch.object(sys, "stderr", log), mock.patch.object(sys, "stdout", log):
            seen = []
            for status, headers, body in (
                    self.req("GET", "/api/state"), self.req("GET", "/api/state", token="bad"),
                    self.req("GET", "/api/state?t=" + self.token, token=None),
                    self.req("GET", "/", token=None), self.req("GET", "/app.js"),
                    self.post("/api/dryrun", {}), self.post("/api/dryrun", raw=b"{", token=None)):
                seen.append(body)
                seen.append(repr(headers).encode("utf-8"))
        for blob in seen:
            self.assertNotIn(self.token.encode("ascii"), blob)
        self.assertNotIn(self.token, log.getvalue())

    def test_static_without_token_allowed_with_s7(self):
        for path in ("/", "/app.js", "/app.css"):
            status, headers, body = self.req("GET", path, token=None)
            self.assertEqual(status, 200, path)
            hm = header_map(headers)
            for k, v in EXPECTED_SECURITY.items():
                self.assertEqual(hm[k.lower()], [v], (path, k))
        self.assertEqual(self.req("GET", "/", token=None, host="evil.example:1")[0], 403)
        self.assertEqual(self.req("GET", "/app.js?x=1", token=None)[0], 404)


# --- caso 24: metodos (S3) ---

class Methods(ServerCase):
    def setUp(self):
        self.start()
        self.spy_all()

    def test_other_methods_405_without_cors(self):
        for method in ("PUT", "DELETE", "PATCH", "OPTIONS", "HEAD"):
            for path in ("/", "/api/state", "/api/dryrun", "/nope"):
                status, headers, body = self.req(method, path)
                self.assertEqual(status, 405, (method, path))
                for k in header_map(headers):
                    self.assertFalse(k.startswith("access-control-"), (method, path, k))
                if method != "HEAD":
                    self.assertEqual(json.loads(body.decode("ascii"))["error"], "method_not_allowed")
        self.assertEqual(self.calls, [])

    def test_options_preflight_never_approved(self):
        status, headers, _ = self.req("OPTIONS", "/api/config/save", headers=[
            ("Origin", "http://evil.example"), ("Access-Control-Request-Method", "POST"),
            ("Access-Control-Request-Headers", "x-synclayer-token")])
        self.assertEqual(status, 405)
        self.assertNotIn("access-control-allow-origin", header_map(headers))

    def test_wrong_method_on_known_path(self):
        self.assertEqual(self.req("POST", "/", headers=[("Origin", "http://127.0.0.1:%d" % self.port)])[0], 405)
        self.assertEqual(self.req("GET", "/api/dryrun")[0], 405)
        self.assertEqual(self.req("GET", "/api/config/save")[0], 405)
        self.assertEqual(self.post("/app.js", {})[0], 405)
        self.assertEqual(self.calls, [])

    def test_unknown_method_gets_error_with_s7(self):
        status, headers, _ = self.req("FOO", "/")
        self.assertEqual(status, 501)
        hm = header_map(headers)
        for k, v in EXPECTED_SECURITY.items():
            self.assertEqual(hm[k.lower()], [v])


# --- caso 25: cuerpo (S6) ---

class BodyCheck(ServerCase):
    PATH = "/api/config/validate"

    def setUp(self):
        self.start()
        self.spy_all()

    def assertRejected(self, expected, **kw):
        status, headers, body = self.post(self.PATH, **kw)
        self.assertEqual(status, expected, kw)
        self.assertEqual(self.calls, [], kw)
        return json.loads(body.decode("ascii"))

    def test_valid_body_reaches_handler(self):
        status, _, body = self.post(self.PATH, {"level": 3, "aliases": {}, "plans_dir": "x"})
        self.assertEqual(status, 200)
        self.assertEqual(self.calls, [{"level": 3, "aliases": {}, "plans_dir": "x"}])

    def test_content_length_boundary(self):
        base = b'{"level":3}'
        ok = base + b" " * (us.MAX_BODY - len(base))
        self.assertEqual(len(ok), 65536)
        self.assertEqual(self.post(self.PATH, raw=ok)[0], 200)
        self.assertEqual(us.MAX_BODY, 65536)

    def test_too_large_413(self):
        status, _, body = self.req("POST", self.PATH, headers=[
            ("Origin", "http://127.0.0.1:%d" % self.port), ("Content-Type", "application/json"),
            ("Content-Length", str(65537))])
        self.assertEqual(status, 413)
        self.assertEqual(json.loads(body.decode("ascii"))["error"], "payload_too_large")
        self.assertEqual(self.req("POST", self.PATH, headers=[
            ("Origin", "http://127.0.0.1:%d" % self.port), ("Content-Type", "application/json"),
            ("Content-Length", "99999999999999999999")])[0], 413)
        self.assertEqual(self.calls, [])

    def test_no_content_length_411(self):
        status, _, body = self.req("POST", self.PATH, headers=[
            ("Origin", "http://127.0.0.1:%d" % self.port), ("Content-Type", "application/json")])
        self.assertEqual(status, 411)
        self.assertEqual(self.calls, [])

    def test_bad_content_length_400(self):
        for v in ("abc", "-1", "+5", "5.0", "0x5", "1 2", "", "\u0665"):
            try:
                status, _, _ = self.req("POST", self.PATH, headers=[
                    ("Origin", "http://127.0.0.1:%d" % self.port), ("Content-Type", "application/json"),
                    ("Content-Length", v)], body=None)
            except UnicodeEncodeError:
                continue
            self.assertEqual(status, 400, repr(v))
        self.assertEqual(self.calls, [])

    def test_repeated_content_length_400(self):
        status, _, _ = self.req("POST", self.PATH, headers=[
            ("Origin", "http://127.0.0.1:%d" % self.port), ("Content-Type", "application/json"),
            ("Content-Length", "2"), ("Content-Length", "2")], body=b"{}")
        self.assertEqual(status, 400)
        self.assertEqual(self.calls, [])

    def test_content_type_exact(self):
        for ct in ("text/plain", "application/json; charset=utf-8", "APPLICATION/JSON", "application/json ;x=1",
                   "application/x-www-form-urlencoded", "multipart/form-data", "application/jsonx", None):
            self.assertRejected(415, obj={}, ctype=ct)

    def test_repeated_content_type_415(self):
        status, _, _ = self.post(self.PATH, {}, extra=[("Content-Type", "application/json")])
        self.assertEqual(status, 415)
        self.assertEqual(self.calls, [])

    def test_transfer_encoding_rejected(self):
        status, _, _ = self.req("POST", self.PATH, headers=[
            ("Origin", "http://127.0.0.1:%d" % self.port), ("Content-Type", "application/json"),
            ("Transfer-Encoding", "chunked")])
        self.assertEqual(status, 400)
        status, _, _ = self.req("POST", self.PATH, headers=[
            ("Origin", "http://127.0.0.1:%d" % self.port), ("Content-Type", "application/json"),
            ("Content-Length", "2"), ("Transfer-Encoding", "identity")], body=b"{}")
        self.assertEqual(status, 400)
        self.assertEqual(self.calls, [])

    def test_bad_json_400(self):
        cases = [b"", b"{", b"not json", b"[]", b"[1]", b"null", b'"x"', b"3", b"true", b'{"level":1,"level":2}',
                 b'{"aliases":{"a":1,"a":2}}', b'{"level":NaN}', b'{"level":Infinity}', b'{"level":-Infinity}',
                 b"\xff\xfe{}", b"\xef\xbb\xbf{}", b"{'level':1}", b'{"level":1}garbage', b"[" * 60000]
        for raw in cases:
            self.assertRejected(400, raw=raw)

    def test_unknown_keys_400_per_route(self):
        for key in ("target", "path", "claude_dir", "project_dir", "backup_dir", "x"):
            self.assertRejected(400, obj={key: "v"})
        self.calls.clear()
        self.assertEqual(self.post("/api/dryrun", {})[0], 200)
        self.assertEqual(self.post("/api/dryrun", {"level": 1})[0], 400)
        self.assertEqual(self.post("/api/report", {"kind": "global", "lang": "es", "since": "2026-01-01",
                                                   "until": "2026-01-02", "all": False})[0], 200)
        self.assertEqual(self.post("/api/report", {"kind": "global", "claude_dir": "x"})[0], 400)
        self.assertEqual(self.post("/api/config/save", {"level": 1, "aliases": {}, "plans_dir": "a", "etag": "e",
                                                        "replace_invalid": False})[0], 200)
        self.assertEqual(self.post("/api/config/save", {"level": 1, "path": "a"})[0], 400)

    def test_short_body_400(self):
        t = self.token
        req = ("POST %s HTTP/1.1\r\nHost: %s\r\nOrigin: http://127.0.0.1:%d\r\n%s: %s\r\n"
               "Content-Type: application/json\r\nContent-Length: 50\r\n\r\n{}" % (
                   self.PATH, self.hostv(), self.port, TOKEN_HEADER, t)).encode("ascii")
        out = self.raw(req, shutdown_write=True)
        self.assertTrue(out.startswith(b"HTTP/1.0 400") or out.startswith(b"HTTP/1.1 400"), out[:40])
        self.assertEqual(self.calls, [])

    def test_auth_failures_never_read_body(self):
        # Sin token un cuerpo enorme declarado no se lee ni se valida: 401 y no 413.
        status, _, _ = self.req("POST", self.PATH, headers=[
            ("Origin", "http://127.0.0.1:%d" % self.port), ("Content-Type", "application/json"),
            ("Content-Length", "999999")], token=None)
        self.assertEqual(status, 401)
        self.assertEqual(self.calls, [])


# --- caso 26: cabeceras en toda respuesta (S7) ---

class Headers(ServerCase):
    def setUp(self):
        self.start()
        self.spy_all()

    def check(self, headers, label):
        hm = header_map(headers)
        for k, v in EXPECTED_SECURITY.items():
            self.assertEqual(hm.get(k.lower()), [v], (label, k))
        for k in hm:
            self.assertFalse(k.startswith("access-control-"), (label, k))
        server = hm["server"][0]
        self.assertNotIn("Python", server)
        self.assertNotRegex(server, r"[0-9]\.[0-9]")
        self.assertEqual(len(hm["server"]), 1)

    def test_all_status_classes(self):
        origin = [("Origin", "http://127.0.0.1:%d" % self.port)]
        self.server.handlers["/api/config"] = lambda server, body: (_ for _ in ()).throw(RuntimeError("boom"))
        responses = {
            "200 static": self.req("GET", "/"),
            "200 css": self.req("GET", "/app.css"),
            "200 api": self.req("GET", "/api/state"),
            "401": self.req("GET", "/api/state", token=None),
            "403 host": self.req("GET", "/", host="evil.example:1"),
            "403 origin": self.req("GET", "/api/state", headers=[("Origin", "null")]),
            "404": self.req("GET", "/nope"),
            "404 query": self.req("GET", "/?x"),
            "405": self.req("PUT", "/"),
            "415": self.post("/api/dryrun", {}, ctype="text/plain"),
            "400": self.post("/api/dryrun", raw=b"{"),
            "411": self.req("POST", "/api/dryrun", headers=origin + [("Content-Type", "application/json")]),
            "413": self.req("POST", "/api/dryrun", headers=origin + [("Content-Type", "application/json"),
                                                                     ("Content-Length", "70000")]),
            "500": self.req("GET", "/api/config"),
            "501": self.req("FOO", "/"),
        }
        for label, (status, headers, body) in responses.items():
            self.assertEqual(str(status), label.split()[0], label)
            self.check(headers, label)

    def test_malformed_request_line_has_s7(self):
        out = self.raw(b"NOTHTTP\r\n\r\n")
        head = out.split(b"\r\n\r\n", 1)[0].decode("latin-1")
        self.assertIn("400", head.split("\r\n", 1)[0])
        for k, v in EXPECTED_SECURITY.items():
            self.assertIn("%s: %s" % (k, v), head)
        self.assertNotIn("Access-Control", head)
        self.assertNotIn("Python", head)

    def test_content_types_of_statics(self):
        want = {"/": "text/html; charset=utf-8", "/app.js": "text/javascript; charset=utf-8",
                "/app.css": "text/css; charset=utf-8"}
        for path, ctype in want.items():
            status, headers, _ = self.req("GET", path)
            self.assertEqual(header_map(headers)["content-type"], [ctype])

    def test_error_bodies_are_json_with_closed_codes(self):
        _, _, body = self.req("GET", "/nope")
        self.assertEqual(json.loads(body.decode("ascii")), {"ok": False, "error": "not_found"})
        _, _, body = self.req("GET", "/api/state", token=None)
        self.assertEqual(json.loads(body.decode("ascii")), {"ok": False, "error": "unauthorized"})
        _, _, body = self.req("GET", "/", host="evil.example:1")
        self.assertEqual(json.loads(body.decode("ascii")), {"ok": False, "error": "forbidden_host"})
        _, _, body = self.req("GET", "/api/state", headers=[("Origin", "null")])
        self.assertEqual(json.loads(body.decode("ascii")), {"ok": False, "error": "forbidden_origin"})
        for code in us.ERROR_CODES:
            self.assertRegex(code, r"^[a-z_]+\Z")


# --- caso 27: rutas (S3) ---

class Routes(ServerCase):
    def setUp(self):
        self.start()
        self.spy_all()

    def test_unknown_paths_404(self):
        paths = ["/x", "/index.html", "/static/x", "/static/app.js", "/app.js/", "/api", "/api/", "/api/unknown",
                 "/..", "/../install.ps1", "/%2e%2e/install.ps1", "/%2E%2E%2Finstall.ps1", "/..%2finstall.ps1",
                 "//", "//app.js", "/./app.js", "/app.js%00", "/app.js%20", "/APP.JS", "/api/state/",
                 "/api//state", "/%61pp.js", "/favicon.ico", "http://127.0.0.1/"]
        for p in paths:
            status, _, _ = self.req("GET", p)
            self.assertEqual(status, 404, p)
        self.assertEqual(self.calls, [])

    def test_any_query_rejected(self):
        for p in ("/?", "/?x=1", "/app.js?v=1", "/app.css?", "/api/state?", "/api/state?x=1", "/api/config?etag=1"):
            self.assertEqual(self.req("GET", p)[0], 404, p)
        self.assertEqual(self.post("/api/dryrun?x=1", {})[0], 404)
        self.assertEqual(self.calls, [])

    def test_no_file_opened_by_requests(self):
        opened = []
        real_open = builtins.open

        def recording(*a, **k):
            opened.append(a[:1])
            return real_open(*a, **k)

        with mock.patch.object(builtins, "open", recording):
            for p in ("/x", "/../install.ps1", "/%2e%2e/install.ps1", "//", "/static/x", "/app.js?x"):
                self.req("GET", p)
            self.req("GET", "/")
            self.req("GET", "/app.js")
            self.req("GET", "/app.css")
        self.assertEqual(opened, [])

    def test_statics_served_from_memory_after_startup(self):
        # Los bytes se leen al arrancar: con STATIC_DIR apuntando a una carpeta inexistente (y open fallando) lo
        # servido no cambia, asi que ninguna peticion lee del disco.
        gone = os.path.join(tempfile.gettempdir(), "synclayer-test-ui-no-such-dir")
        self.assertFalse(os.path.exists(gone))
        with mock.patch.object(us, "STATIC_DIR", gone), \
                mock.patch.object(builtins, "open", side_effect=AssertionError("no se abre nada")):
            for name, path in zip(STATIC_FILES, ("/", "/app.js", "/app.css")):
                status, _, body = self.req("GET", path)
                self.assertEqual(status, 200, name)
                self.assertTrue(body.strip(), name)

    def test_statics_byte_for_byte(self):
        for name, path in zip(STATIC_FILES, ("/", "/app.js", "/app.css")):
            with open(os.path.join(STATIC_DIR, name), "rb") as f:
                want = f.read()
            status, headers, body = self.req("GET", path)
            self.assertEqual(status, 200)
            self.assertEqual(body, want)
            body.decode("ascii")
            self.assertEqual(header_map(headers)["content-length"], [str(len(want))])

    def test_static_list_is_closed(self):
        self.assertEqual(tuple(sorted(us.STATIC_FILES)), tuple(sorted(STATIC_FILES)))
        self.assertEqual(sorted(us.STATIC_ROUTES), ["/", "/app.css", "/app.js"])
        self.assertEqual(sorted(us.API_ROUTES), ["/api/config", "/api/config/save", "/api/config/validate",
                                                 "/api/dryrun", "/api/report", "/api/state"])
        self.assertEqual(sorted(os.listdir(STATIC_DIR)), sorted(STATIC_FILES))

    def test_placeholder_files_ascii_marker(self):
        for name in STATIC_FILES:
            with open(os.path.join(STATIC_DIR, name), "rb") as f:
                data = f.read()
            data.decode("ascii")
            self.assertTrue(data.strip())


# --- caso 28: errores y orden ---

class ErrorsAndOrder(ServerCase):
    def test_handler_exception_500_fixed_body(self):
        self.start()

        def boom(server, body):
            raise RuntimeError("secret C:\\private\\path value=hunter2")

        self.server.handlers["/api/state"] = boom
        status, _, body = self.req("GET", "/api/state")
        self.assertEqual(status, 500)
        self.assertEqual(json.loads(body.decode("ascii")),
                         {"ok": False, "error": "internal_error", "exception": "RuntimeError"})
        for leak in (b"secret", b"hunter2", b"private", b"Traceback"):
            self.assertNotIn(leak, body)
        # el servidor sigue vivo
        self.server.handlers["/api/state"] = self.spy()
        self.calls = []
        self.assertEqual(self.req("GET", "/api/state")[0], 200)

    def test_bad_handler_result_is_500(self):
        self.start()
        self.server.handlers["/api/state"] = lambda server, body: "not a tuple"
        self.assertEqual(self.req("GET", "/api/state")[0], 500)
        self.server.handlers["/api/state"] = lambda server, body: (200, {"x": object()})
        status, _, body = self.req("GET", "/api/state")
        self.assertEqual(status, 500)
        self.assertEqual(json.loads(body.decode("ascii"))["exception"], "TypeError")

    def test_nan_in_handler_result_is_500(self):
        self.start()
        for bad in (float("nan"), float("inf"), float("-inf")):
            self.server.handlers["/api/state"] = lambda server, body, bad=bad: (200, {"x": bad})
            status, _, body = self.req("GET", "/api/state")
            self.assertEqual(status, 500)
            self.assertEqual(json.loads(body.decode("ascii")),
                             {"ok": False, "error": "internal_error", "exception": "ValueError"})

    def test_handle_error_is_silent(self):
        server = us.make_server(us.ServerConfig(target=None))
        self.addCleanup(server.server_close)
        err = io.StringIO()
        with mock.patch.object(sys, "stderr", err), mock.patch.object(sys, "stdout", err):
            try:
                raise RuntimeError("secret-leak-xyz")
            except RuntimeError:
                server.handle_error(None, ("127.0.0.1", 1))
        self.assertEqual(err.getvalue(), "")

    def test_log_does_not_leak_error_text(self):
        self.start()

        def boom(server, body):
            raise RuntimeError("secret-leak-xyz")

        self.server.handlers["/api/state"] = boom
        log = io.StringIO()
        with mock.patch.object(sys, "stderr", log):
            self.req("GET", "/api/state")
        self.assertNotIn("secret-leak-xyz", log.getvalue())
        self.assertNotIn("Traceback", log.getvalue())

    def test_failed_controls_never_reach_runner(self):
        runs = []

        def runner(argv):
            runs.append(argv)
            return None

        self.start(runner=runner)
        for path in us.API_ROUTES:
            self.server.handlers[path] = (lambda server, body: (server.runner(["x"]), (200, {"ok": True}))[1])
        o = "http://127.0.0.1:%d" % self.port
        # S2
        self.assertEqual(self.post("/api/dryrun", {}, host="evil.example:1")[0], 403)
        self.assertEqual(self.post("/api/dryrun", {}, host=None)[0], 403)
        # S4
        self.assertEqual(self.post("/api/dryrun", {}, origin="http://evil.example")[0], 403)
        self.assertEqual(self.post("/api/dryrun", {}, origin=None)[0], 403)
        self.assertEqual(self.post("/api/dryrun", {}, origin="null")[0], 403)
        self.assertEqual(self.post("/api/dryrun", {}, extra=[("Sec-Fetch-Site", "cross-site")])[0], 403)
        # S5
        self.assertEqual(self.post("/api/dryrun", {}, token=None)[0], 401)
        self.assertEqual(self.post("/api/dryrun", {}, token="wrong")[0], 401)
        self.assertEqual(self.req("GET", "/api/state", token="wrong")[0], 401)
        # S3 y S6
        self.assertEqual(self.post("/api/dryrun?x=1", {})[0], 404)
        self.assertEqual(self.post("/api/dryrun", {}, ctype="text/plain")[0], 415)
        self.assertEqual(self.post("/api/dryrun", raw=b"{")[0], 400)
        self.assertEqual(runs, [])
        self.assertEqual(self.post("/api/dryrun", {})[0], 200)
        self.assertEqual(runs, [["x"]])
        self.assertEqual(self.server.runner, runner)

    def test_default_placeholders_not_implemented(self):
        self.start()
        for path in us.API_ROUTES:
            if us.API_ROUTES[path][0] == "GET":
                status, _, body = self.req("GET", path)
            else:
                status, _, body = self.post(path, {})
            self.assertIn(status, (501,), path)
            self.assertEqual(json.loads(body.decode("ascii")), {"ok": False, "error": "not_implemented"})

    def test_http_server_thread_cleanup(self):
        quiet = mock.patch.object(sys, "stderr", io.StringIO())
        quiet.start()
        self.addCleanup(quiet.stop)
        before = set(threading.enumerate())
        server = us.make_server(us.ServerConfig(target=None))
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
        thread.start()
        port = server.server_address[1]
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        c.request("GET", "/", headers={"Host": "127.0.0.1:%d" % port})
        c.getresponse().read()
        c.close()
        server.shutdown()
        server.server_close()
        thread.join(5)
        self.assertFalse(thread.is_alive())
        self.assertEqual(server.socket.fileno(), -1)
        with self.assertRaises(OSError):
            socket.create_connection(("127.0.0.1", port), timeout=1).close()
        for t in list(threading.enumerate()):
            if t not in before:
                t.join(5)
        self.assertEqual([t for t in threading.enumerate() if t not in before], [])


# --- S9: registro ---

class Logging(ServerCase):
    def test_log_prints_no_headers_bodies_paths_or_token(self):
        self.start()
        self.spy_all()
        log = io.StringIO()
        with mock.patch.object(sys, "stderr", log), mock.patch.object(sys, "stdout", log):
            self.req("GET", "/leakpath-xyz", headers=[("X-Secret-Header", "leakme")])
            self.post("/api/dryrun", raw=b'{"bodyleak":1}')
            self.req("GET", "/api/state", headers=[("X-Secret-Header", "leakme")])
            self.req("GET", "/api/state?t=" + self.token, token=None)
            self.raw(b"BAD leakraw\r\n\r\n")
        text = log.getvalue()
        for leak in ("leakpath", "leakme", "bodyleak", "leakraw", self.token, "Host", "Origin", "X-SyncLayer"):
            self.assertNotIn(leak, text)

    def test_log_message_writes_nothing(self):
        # log_message lo usan log_error y los errores de la base (tiempo agotado, etc.): nunca imprime sus argumentos.
        log = io.StringIO()
        handler = object.__new__(us.UIHandler)
        with mock.patch.object(sys, "stderr", log), mock.patch.object(sys, "stdout", log):
            handler.log_message("%s %s", "leak-secret", "Host: x")
            handler.log_error("%s", "leak-secret")
        self.assertEqual(log.getvalue(), "")

    def test_log_message_method_static(self):
        tree = ast.parse(read_text(SERVER_FILE))
        defs = {n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
        self.assertIn("log_message", defs)
        self.assertIn("log_request", defs)


# --- S10: candados ---

class Locks(ServerCase):
    def test_job_lock_held_gives_409(self):
        self.start()
        self.assertTrue(self.server.job_lock.acquire(blocking=False))
        try:
            for path in ("/api/dryrun", "/api/report"):
                status, _, body = self.post(path, {})
                self.assertEqual(status, 409, path)
                self.assertEqual(json.loads(body.decode("ascii")), {"ok": False, "error": "busy"})
        finally:
            self.server.job_lock.release()
        self.assertEqual(self.post("/api/dryrun", {})[0], 501)

    def test_only_one_job_at_a_time_over_http(self):
        self.start()
        entered = threading.Event()
        release = threading.Event()
        active = []

        def slow(server, body):
            def work():
                active.append(1)
                entered.set()
                release.wait(10)
                return 200, {"ok": True}

            return us.run_exclusive(server, work)

        self.server.handlers["/api/dryrun"] = slow
        self.server.handlers["/api/report"] = slow
        results = []
        t = threading.Thread(target=lambda: results.append(self.post("/api/dryrun", {})[0]))
        t.start()
        self.addCleanup(release.set)
        self.assertTrue(entered.wait(10))
        self.assertEqual(self.post("/api/report", {})[0], 409)
        self.assertEqual(self.post("/api/dryrun", {})[0], 409)
        release.set()
        t.join(10)
        self.assertEqual(results, [200])
        self.assertEqual(len(active), 1)
        self.assertFalse(self.server.job_lock.locked())

    def test_job_lock_released_after_exception(self):
        self.start()

        def boom(server, body):
            return us.run_exclusive(server, lambda: 1 / 0)

        self.server.handlers["/api/dryrun"] = boom
        self.assertEqual(self.post("/api/dryrun", {})[0], 500)
        self.assertFalse(self.server.job_lock.locked())

    def test_save_lock_serializes(self):
        self.start()
        state = {"now": 0, "max": 0}
        guard = threading.Lock()

        def work():
            with guard:
                state["now"] += 1
                state["max"] = max(state["max"], state["now"])
            threading.Event().wait(0.05)
            with guard:
                state["now"] -= 1
            return 200, {"ok": True}

        threads = [threading.Thread(target=us.save_exclusive, args=(self.server, work)) for _ in range(6)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(10)
        self.assertEqual(state["max"], 1)
        self.assertFalse(self.server.save_lock.locked())

    def test_placeholder_save_uses_save_lock(self):
        self.start()
        self.assertTrue(self.server.save_lock.acquire(blocking=False))
        results = []
        t = threading.Thread(target=lambda: results.append(self.post("/api/config/save", {})[0]))
        t.start()
        t.join(0.3)
        self.assertTrue(t.is_alive())  # espera el candado
        self.server.save_lock.release()
        t.join(10)
        self.assertEqual(results, [501])


# --- HTTP/0.9 (H2) ---

class Http09(ServerCase):
    def test_http09_gets_400_with_s7_and_no_handler(self):
        self.start()
        self.spy_all()
        t = self.token
        host = self.hostv()
        reqs = [("GET /\r\nHost: %s\r\n\r\n" % host).encode("ascii"),
                b"GET /\r\n\r\n",
                ("GET /api/state\r\nHost: %s\r\n%s: %s\r\n\r\n" % (host, TOKEN_HEADER, t)).encode("ascii"),
                b"GET /\r\n",
                ("GET /api/state HTTP/0.9\r\nHost: %s\r\n%s: %s\r\n\r\n" % (host, TOKEN_HEADER, t)).encode("ascii")]
        with mock.patch.object(us.UIHandler, "_route", side_effect=AssertionError("no debe enrutar")) as route:
            for data in reqs:
                out = self.raw(data, shutdown_write=True)
                head = out.split(b"\r\n\r\n", 1)[0].decode("latin-1")
                first = head.split("\r\n", 1)[0]
                self.assertTrue(first.startswith("HTTP/1.") and " 400" in first, (data, out[:60]))
                for k, v in EXPECTED_SECURITY.items():
                    self.assertIn("%s: %s" % (k, v), head, data)
                self.assertNotIn("Python", head)
            self.assertEqual(route.call_count, 0)
        self.assertEqual(self.calls, [])


# --- tope de conexiones y plazo total (H3) ---

class Limits(ServerCase):
    def wait_threads(self, n, limit=5.0):
        end = time.monotonic() + limit
        while time.monotonic() < end and threading.active_count() < n:
            time.sleep(0.02)

    def test_connection_cap_bounds_threads(self):
        self.start(max_connections=3, request_deadline=30)
        base = threading.active_count()
        idle = []
        for _ in range(3):
            idle.append(socket.create_connection(("127.0.0.1", self.port), timeout=10))
        for s in idle:
            self.addCleanup(s.close)
        self.wait_threads(base + 3)
        self.assertEqual(threading.active_count(), base + 3)
        extra = []
        for _ in range(6):
            s = socket.create_connection(("127.0.0.1", self.port), timeout=10)
            self.addCleanup(s.close)
            extra.append(s)
        for s in extra:
            out = b""
            while True:
                try:
                    c = s.recv(65536)
                except OSError:
                    break
                if not c:
                    break
                out += c
            head = out.split(b"\r\n\r\n", 1)[0].decode("latin-1")
            self.assertIn(" 503", head.split("\r\n", 1)[0], out[:60])
            for k, v in EXPECTED_SECURITY.items():
                self.assertIn("%s: %s" % (k, v), head)
        self.assertLessEqual(threading.active_count(), base + 3)
        # al cerrar las ociosas se liberan los cupos
        for s in idle:
            s.close()
        end = time.monotonic() + 10
        status = None
        while time.monotonic() < end:
            status = self.req("GET", "/")[0]
            if status == 200:
                break
            time.sleep(0.05)
        self.assertEqual(status, 200)

    def drip(self, first, piece, limit=5.0):
        """Envia first y luego una pieza cada 0.15 s. Devuelve (conexion cerrada por el servidor, segundos)."""
        s = socket.create_connection(("127.0.0.1", self.port), timeout=10)
        self.addCleanup(s.close)
        s.settimeout(0.05)
        start = time.monotonic()
        closed = False
        s.sendall(first)
        while time.monotonic() - start < limit and not closed:
            try:
                s.sendall(piece)
            except OSError:
                closed = True
                break
            try:
                if s.recv(65536) == b"":
                    closed = True
            except socket.timeout:
                pass
            except OSError:
                closed = True
            time.sleep(0.15)
        return closed, time.monotonic() - start

    def test_slow_headers_cut_by_total_deadline(self):
        self.start(request_deadline=0.6)
        closed, secs = self.drip(b"GET / HTTP/1.1\r\n", b"X-Drip: a\r\n")
        self.assertTrue(closed)
        self.assertLess(secs, 3.0)

    def test_slow_body_cut_by_total_deadline(self):
        self.start(request_deadline=0.6)
        self.spy_all()
        head = ("POST /api/dryrun HTTP/1.1\r\nHost: %s\r\nOrigin: http://127.0.0.1:%d\r\n%s: %s\r\n"
                "Content-Type: application/json\r\nContent-Length: 100\r\n\r\n" % (
                    self.hostv(), self.port, TOKEN_HEADER, self.token)).encode("ascii")
        closed, secs = self.drip(head, b" ")
        self.assertTrue(closed)
        self.assertLess(secs, 3.0)
        self.assertEqual(self.calls, [])

    def test_fast_request_unaffected_by_deadline(self):
        self.start(request_deadline=0.6)
        self.assertEqual(self.req("GET", "/")[0], 200)
        threading.Event().wait(0.8)
        self.assertEqual(self.req("GET", "/")[0], 200)


class NoAgentNames(unittest.TestCase):
    def test_no_role_names_in_server_source(self):
        text = read_text(SERVER_FILE).lower()
        for name in list(nm.ROLES) + list(nm.LEGACY):
            self.assertIsNone(re.search(r"(?<![a-z0-9_])" + re.escape(name.lower()) + r"(?![a-z0-9_])", text), name)

    def test_source_is_ascii(self):
        with open(SERVER_FILE, "rb") as f:
            f.read().decode("ascii")

    def test_no_shell_or_ignorecase(self):
        text = read_text(SERVER_FILE)
        for bad in ("shell=True", "os.system", "os.popen", "re.I", "IGNORECASE"):
            self.assertNotIn(bad, text)


if __name__ == "__main__":
    unittest.main()
