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
import ntpath
import os
import re
import shutil
import socket
import subprocess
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
import ui_config as uc  # noqa: E402
import ui_server as us  # noqa: E402

SERVER_FILE = os.path.join(ROOT, "tools", "ui_server.py")
STATIC_DIR = os.path.join(ROOT, "tools", "ui_static")
STATIC_FILES = ("index.html", "app.js", "app.css")
TOKEN_HEADER = "X-SyncLayer-Token"
MSG_BROWSER_TEXT = "no se pudo abrir el navegador; abra la URL a mano"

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

    CLIENT_TIMEOUT = 10  # segundos del cliente HTTP; las pruebas con procesos reales lo suben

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
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=self.CLIENT_TIMEOUT)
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

    def test_default_job_handlers_are_real_and_need_their_panels(self):
        # T7 reemplazo los de relleno (los cubre tests/test_ui_api.py): sin paneles (ServerConfig vacio) no se lanza
        # nada y la respuesta es 409 panel_disabled, ya no 501.
        self.start()
        for path, body in (("/api/dryrun", {}), ("/api/report", {"kind": "global", "lang": "es"})):
            status, _, data = self.post(path, body)
            self.assertEqual(status, 409, path)
            self.assertEqual(json.loads(data.decode("ascii")),
                             {"ok": False, "error": "panel_disabled", "reason": None})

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
        # Los manejadores reales validan el cuerpo y miran el panel ANTES del candado (T7): aqui se prueba el candado
        # (S10) con manejadores que entran directamente a run_exclusive.
        real = dict(self.server.handlers)
        for path in ("/api/dryrun", "/api/report"):
            self.server.handlers[path] = lambda server, body: us.run_exclusive(server, lambda: (200, {"ok": True}))
        self.assertTrue(self.server.job_lock.acquire(blocking=False))
        try:
            for path in ("/api/dryrun", "/api/report"):
                status, _, body = self.post(path, {})
                self.assertEqual(status, 409, path)
                self.assertEqual(json.loads(body.decode("ascii")), {"ok": False, "error": "busy"})
        finally:
            self.server.job_lock.release()
        self.assertEqual(self.post("/api/dryrun", {})[0], 200)
        # Liberado el candado, la ruta real responde por su panel (sin paneles: panel_disabled), ya no "busy".
        self.server.handlers.update(real)
        status, _, body = self.post("/api/dryrun", {})
        self.assertEqual((status, json.loads(body.decode("ascii"))["error"]), (409, "panel_disabled"))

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

    def test_save_route_uses_save_lock(self):
        self.start()
        self.assertTrue(self.server.save_lock.acquire(blocking=False))
        results = []
        t = threading.Thread(target=lambda: results.append(self.post("/api/config/save", {"etag": "ausente"})[0]))
        t.start()
        t.join(0.3)
        self.assertTrue(t.is_alive())  # espera el candado
        self.server.save_lock.release()
        t.join(10)
        self.assertEqual(results, [200])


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


# --- T5: arranque por linea de comandos (casos 29 y 30) ---

URL_RE = re.compile(r"http://127\.0\.0\.1:([0-9]+)/#t=([A-Za-z0-9_-]+)")


def make_junction(link, target):
    if os.name != "nt":
        return False
    try:
        r = subprocess.run(["cmd", "/c", "mklink", "/J", link, target], capture_output=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return False
    return r.returncode == 0 and os.path.exists(link)


def make_symlink(link, target):
    try:
        os.symlink(target, link, target_is_directory=True)
    except (OSError, NotImplementedError):
        return False
    return True


class MustNotOpen(BaseException):
    """BaseException: main() no la atrapa como error de entorno, asi que abrir el puerto rompe la prueba."""


class MainCase(unittest.TestCase):
    """main() en proceso: HOME y USERPROFILE temporales, sin servidor real (serve inyectado), sin navegador real."""

    def setUp(self):
        self.base = tempfile.mkdtemp(prefix="synclayer-test-ui-")
        self.addCleanup(shutil.rmtree, self.base, True)
        self.home = os.path.join(self.base, "home")
        os.mkdir(self.home)
        env = mock.patch.dict(os.environ, {"HOME": self.home, "USERPROFILE": self.home})
        env.start()
        self.addCleanup(env.stop)
        self.made = []
        real = tempfile.mkdtemp

        def spy_mkdtemp(*a, **kw):
            path = real(*a, **kw)
            self.made.append(path)
            return path

        mk = mock.patch.object(tempfile, "mkdtemp", side_effect=spy_mkdtemp)
        mk.start()
        self.addCleanup(mk.stop)
        self.addCleanup(lambda: [shutil.rmtree(p, True) for p in self.made])
        self.opened = []
        self.seen = {}

    def run_main(self, argv, serve=None, opener=None, powershell=None):
        out, err = io.StringIO(), io.StringIO()

        def default_serve(server):
            self.seen["server"] = server
            self.seen["target"] = server.config.target
            self.seen["exists"] = server.config.target is not None and os.path.isdir(server.config.target)
            self.seen["listing"] = (sorted(os.listdir(server.config.target))
                                    if self.seen["exists"] else None)

        def default_opener(url):
            self.opened.append(url)
            return True

        patches = [mock.patch.object(sys, "stdout", out), mock.patch.object(sys, "stderr", err)]
        if powershell is not None:
            patches.append(mock.patch.object(us, "resolve_powershell", return_value=powershell))
        for p in patches:
            p.start()
        try:
            code = us.main(argv, serve=serve or default_serve, opener=opener or default_opener)
        finally:
            for p in reversed(patches):
                p.stop()
        self.out, self.err = out.getvalue(), err.getvalue()
        return code

    def no_server(self):
        return mock.patch.object(us, "make_server", side_effect=MustNotOpen())


class CliDefaults(MainCase):
    def test_parser_defaults(self):
        ns = us.build_parser().parse_args([])
        self.assertEqual((ns.target, ns.allow_user_dir, ns.claude_dir, ns.project_dir, ns.port, ns.open,
                          ns.show_paths), (None, False, None, None, 0, False, False))

    def test_parser_flags_set(self):
        ns = us.build_parser().parse_args(["--allow-user-dir", "--open", "--show-paths", "--port", "1024"])
        self.assertEqual((ns.allow_user_dir, ns.open, ns.show_paths, ns.port), (True, True, True, 1024))

    def test_port_range_edges(self):
        for ok in ("0", "1024", "65535"):
            self.assertEqual(us.build_parser().parse_args(["--port", ok]).port, int(ok))

    def test_port_out_of_range_is_exit_2_without_echo(self):
        for bad in ("1", "80", "1023", "65536", "-1", "abc", "", " 1500", "1500 ", "1e3", "\uff11\uff15\uff10\uff10",
                    "99999999999999999999"):
            with self.no_server():
                self.assertEqual(self.run_main(["--port", bad]), 2, repr(bad))
            if bad.strip():
                self.assertNotIn(bad, (self.err + self.out).replace(us.MSG_PORT, "").replace("usage:", ""), repr(bad))
            self.assertEqual(self.out, "")

    def test_no_host_option_exit_2_without_echo(self):
        with self.no_server():
            self.assertEqual(self.run_main(["--host", "secreto-host"]), 2)
            self.assertNotIn("secreto-host", self.err)
            self.assertEqual(self.run_main(["--host=0.0.0.0"]), 2)
            self.assertNotIn("0.0.0.0", self.err)

    def test_no_abbreviations(self):
        with self.no_server():
            self.assertEqual(self.run_main(["--tar", self.base]), 2)
            self.assertEqual(self.run_main(["--allow"]), 2)
            self.assertEqual(self.run_main(["--po", "2000"]), 2)

    def test_stray_positional_is_exit_2_without_echo(self):
        with self.no_server():
            self.assertEqual(self.run_main(["valor-suelto-xyz"]), 2)
        self.assertNotIn("valor-suelto-xyz", self.err)

    def test_dirs_must_not_start_with_dash(self):
        for opt in ("--target", "--claude-dir", "--project-dir"):
            with self.no_server():
                self.assertEqual(self.run_main([opt + "=-algo"]), 2, opt)
            self.assertNotIn("-algo", self.err.replace("--", ""), opt)
        with self.no_server():
            self.assertEqual(self.run_main(["--claude-dir="]), 2)
            self.assertEqual(self.run_main(["--target=a\0b"]), 2)

    def test_help_exits_zero(self):
        with self.no_server():
            self.assertEqual(self.run_main(["-h"]), 0)

    def test_script_entry_exit_2(self):
        env = dict(os.environ)
        for bad in (["--host", "x"], ["--port", "80"]):
            r = subprocess.run([sys.executable, "-B", SERVER_FILE] + bad, env=env, capture_output=True, timeout=60,
                               cwd=self.base, stdin=subprocess.DEVNULL)
            self.assertEqual(r.returncode, 2, bad)
            self.assertNotIn(b"Traceback", r.stderr)


class CliTarget(MainCase):
    def test_missing_target_exit_1_before_port(self):
        with self.no_server():
            code = self.run_main(["--target", os.path.join(self.base, "no-existe")])
        self.assertEqual(code, 1)
        self.assertNotIn(self.base, self.err + self.out)
        self.assertNotIn("Traceback", self.err)
        self.assertEqual(self.made, [])

    def test_file_target_exit_1(self):
        f = os.path.join(self.base, "archivo")
        open(f, "w").close()
        with self.no_server():
            self.assertEqual(self.run_main(["--target", f]), 1)

    def test_root_target_exit_1(self):
        with self.no_server():
            self.assertEqual(self.run_main(["--target", os.path.abspath(os.sep)]), 1)

    def test_link_and_junction_target_exit_1(self):
        real = os.path.join(self.base, "real")
        os.mkdir(real)
        made = False
        for maker, name in ((make_symlink, "sym"), (make_junction, "jun")):
            link = os.path.join(self.base, name)
            if maker(link, real):
                made = True
                with self.no_server():
                    self.assertEqual(self.run_main(["--target", link]), 1, name)
        if not made:
            self.skipTest("no se pueden crear enlaces ni junctions")

    def test_user_dir_refused_without_flag_and_accepted_with_it(self):
        user = os.path.join(self.home, ".claude")
        os.mkdir(user)
        with self.no_server():
            self.assertEqual(self.run_main(["--target", user]), 1)
        self.assertNotIn(self.home, self.err + self.out)
        self.assertEqual(self.run_main(["--target", user, "--allow-user-dir"]), 0)
        self.assertIn("carpeta de usuario", self.out)
        self.assertEqual(self.seen["target"], os.path.abspath(user))
        self.assertTrue(os.path.isdir(user))

    def test_user_dir_via_odd_spelling_refused(self):
        user = os.path.join(self.home, ".claude")
        os.mkdir(user)
        os.mkdir(os.path.join(self.home, "x"))
        odd = os.path.join(self.home, "x", "..", ".claude")
        with self.no_server():
            self.assertEqual(self.run_main(["--target", odd]), 1)

    def test_given_target_is_kept_and_labelled_indicated(self):
        t = os.path.join(self.base, "dest")
        os.mkdir(t)
        keep = os.path.join(t, "synclayer-config.json")
        with open(keep, "w") as f:
            f.write("{}\n")
        self.assertEqual(self.run_main(["--target", t]), 0)
        self.assertTrue(os.path.isfile(keep))
        self.assertIn("indicado", self.out)
        self.assertEqual(self.made, [])
        self.assertEqual(self.seen["target"], os.path.abspath(t))

    def test_main_hands_the_server_its_target_and_kind_in_the_three_cases(self):
        # serve falso: captura lo que main() deja en server.config (lo que luego muestra GET /api/state).
        got = []

        def serve(server):
            got.append((server.config.target_kind, server.config.target))

        self.assertEqual(self.run_main([], serve=serve), 0)
        self.assertEqual(got[-1][0], "temporary")
        self.assertEqual(got[-1][1], self.made[0])
        t = os.path.join(self.base, "dest")
        os.mkdir(t)
        self.assertEqual(self.run_main(["--target", t], serve=serve), 0)
        self.assertEqual(got[-1], ("given", os.path.abspath(t)))
        user = os.path.join(self.home, ".claude")
        os.mkdir(user)
        self.assertEqual(self.run_main(["--target", user, "--allow-user-dir"], serve=serve), 0)
        self.assertEqual(got[-1], ("user_dir", os.path.abspath(user)))
        self.assertEqual(len(got), 3)

    def test_claude_and_project_dirs_become_absolute(self):
        cwd = os.getcwd()
        self.assertEqual(self.run_main(["--claude-dir", "rel-c", "--project-dir", "rel-p"]), 0)
        cfg = self.seen["server"].config
        self.assertEqual(cfg.claude_dir, os.path.abspath(os.path.join(cwd, "rel-c")))
        self.assertEqual(cfg.project_dir, os.path.abspath(os.path.join(cwd, "rel-p")))
        self.assertTrue(os.path.isabs(cfg.claude_dir) and os.path.isabs(cfg.project_dir))


class CliTempDir(MainCase):
    def test_temp_dir_created_and_removed(self):
        self.assertEqual(self.run_main([]), 0)
        self.assertEqual(len(self.made), 1)
        self.assertTrue(os.path.basename(self.made[0]).startswith("synclayer-ui-"))
        self.assertTrue(self.seen["exists"])
        self.assertEqual(self.seen["listing"], [])
        self.assertIn("temporal", self.out)
        self.assertFalse(os.path.exists(self.made[0]))

    def test_own_files_are_removed(self):
        def serve(server):
            t = server.config.target
            with open(os.path.join(t, uc.CONFIG_NAME), "w") as f:
                f.write("{}\n")
            with open(os.path.join(t, "." + uc.CONFIG_NAME + "." + "ab" * 8 + ".tmp"), "w") as f:
                f.write("x")

        self.assertEqual(self.run_main([], serve=serve), 0)
        self.assertFalse(os.path.exists(self.made[0]))

    def test_foreign_file_keeps_everything(self):
        def serve(server):
            t = server.config.target
            with open(os.path.join(t, uc.CONFIG_NAME), "w") as f:
                f.write("{}\n")
            with open(os.path.join(t, "ajeno.txt"), "w") as f:
                f.write("mio")

        self.assertEqual(self.run_main([], serve=serve), 0)
        self.assertTrue(os.path.isfile(os.path.join(self.made[0], "ajeno.txt")))
        self.assertTrue(os.path.isfile(os.path.join(self.made[0], uc.CONFIG_NAME)))
        self.assertNotIn(self.made[0], self.out + self.err)

    def test_foreign_subfolder_is_never_removed_recursively(self):
        def serve(server):
            sub = os.path.join(server.config.target, "carpeta")
            os.mkdir(sub)
            with open(os.path.join(sub, "dato"), "w") as f:
                f.write("x")

        self.assertEqual(self.run_main([], serve=serve), 0)
        self.assertTrue(os.path.isfile(os.path.join(self.made[0], "carpeta", "dato")))

    def test_config_name_that_is_a_folder_is_kept(self):
        def serve(server):
            os.mkdir(os.path.join(server.config.target, uc.CONFIG_NAME))

        self.assertEqual(self.run_main([], serve=serve), 0)
        self.assertTrue(os.path.isdir(os.path.join(self.made[0], uc.CONFIG_NAME)))

    def test_cleanup_on_ctrl_c(self):
        def serve(server):
            raise KeyboardInterrupt()

        self.assertEqual(self.run_main([], serve=serve), 130)
        self.assertFalse(os.path.exists(self.made[0]))
        self.assertNotIn("Traceback", self.err)

    def test_cleanup_on_unexpected_error_only_class_name(self):
        def serve(server):
            raise RuntimeError("secreto-interno " + server.config.target)

        self.assertEqual(self.run_main([], serve=serve), 1)
        self.assertIn("RuntimeError", self.err)
        self.assertNotIn("secreto-interno", self.err + self.out)
        self.assertNotIn(self.made[0], self.err + self.out)
        self.assertFalse(os.path.exists(self.made[0]))

    def test_server_is_closed_after_serve(self):
        self.assertEqual(self.run_main([]), 0)
        self.assertEqual(self.seen["server"].socket.fileno(), -1)

    def test_server_is_closed_after_ctrl_c(self):
        def serve(server):
            self.seen["server"] = server
            raise KeyboardInterrupt()

        self.run_main([], serve=serve)
        self.assertEqual(self.seen["server"].socket.fileno(), -1)

    def test_busy_port_exit_1_without_traceback(self):
        taken = us.make_server(us.ServerConfig(target=None))
        self.addCleanup(taken.server_close)
        port = taken.server_address[1]
        if port < 1024:
            self.skipTest("puerto efimero por debajo de 1024")
        code = self.run_main(["--port", str(port)])
        self.assertEqual(code, 1)
        self.assertIn("puerto", self.err)
        self.assertNotIn("Traceback", self.err)
        self.assertNotIn(self.made[0], self.err + self.out)
        self.assertFalse(os.path.exists(self.made[0]))
        self.assertNotIn("http://", self.out)


class CliConsole(MainCase):
    def test_url_printed_once_with_loopback_and_token(self):
        self.assertEqual(self.run_main([]), 0)
        found = URL_RE.findall(self.out)
        self.assertEqual(len(found), 1)
        server = self.seen["server"]
        self.assertEqual(int(found[0][0]), server.server_address[1])
        self.assertEqual(found[0][1], server.token)
        self.assertEqual(self.out.count("http://"), 1)
        self.assertEqual((self.out + self.err).count(server.token), 1)
        low = (self.out + self.err).lower()
        self.assertNotIn("localhost", low)
        self.assertNotIn("0.0.0.0", low)

    def test_url_exact_form(self):
        self.run_main([])
        server = self.seen["server"]
        self.assertIn("http://127.0.0.1:%d/#t=%s" % (server.server_address[1], server.token), self.out)

    def test_no_paths_without_show_paths(self):
        t = os.path.join(self.base, "dest-visible")
        os.mkdir(t)
        c = os.path.join(self.base, "claude-visible")
        p = os.path.join(self.base, "proj-visible")
        self.assertEqual(self.run_main(["--target", t, "--claude-dir", c, "--project-dir", p]), 0)
        text = self.out + self.err
        for needle in (self.base, "dest-visible", "claude-visible", "proj-visible", self.home):
            self.assertNotIn(needle, text)
        self.run_main([])
        self.assertNotIn(self.made[0], self.out + self.err)

    def test_show_paths_prints_them(self):
        t = os.path.join(self.base, "dest-visible")
        os.mkdir(t)
        self.assertEqual(self.run_main(["--target", t, "--show-paths"]), 0)
        self.assertIn(os.path.abspath(t), self.out)
        self.assertEqual(len(URL_RE.findall(self.out)), 1)

    def test_error_message_hides_path(self):
        with self.no_server():
            self.run_main(["--target", os.path.join(self.base, "fantasma-zzz")])
        self.assertNotIn("fantasma-zzz", self.err + self.out)

    def test_open_not_called_by_default(self):
        self.assertEqual(self.run_main([]), 0)
        self.assertEqual(self.opened, [])

    def test_open_called_once_with_the_url(self):
        with mock.patch.object(os, "name", "nt"):
            self.assertEqual(self.run_main(["--open"]), 0)
        server = self.seen["server"]
        self.assertEqual(self.opened, ["http://127.0.0.1:%d/#t=%s" % (server.server_address[1], server.token)])

    def run_default_open(self, wd, environ=None):
        """main(--open) como en Windows, sin opener inyectado: WindowsDefault parcheado; get/open/open_new prohibidos."""
        out, err = io.StringIO(), io.StringIO()
        served = []
        env = dict(os.environ)
        env.update(environ or {})
        with mock.patch.object(os, "name", "nt"), mock.patch.dict(os.environ, env, clear=True), \
                mock.patch("webbrowser.WindowsDefault", wd, create=True), \
                mock.patch("webbrowser.get", side_effect=AssertionError("no webbrowser.get")) as get, \
                mock.patch("webbrowser.open", side_effect=AssertionError("no webbrowser.open")) as wo, \
                mock.patch("webbrowser.open_new", side_effect=AssertionError("no webbrowser.open_new")) as won, \
                mock.patch.object(sys, "stdout", out), mock.patch.object(sys, "stderr", err):
            code = us.main(["--open"], serve=lambda s: served.append(1))
        get.assert_not_called()
        wo.assert_not_called()
        won.assert_not_called()
        self.assertEqual(code, 0)
        self.assertEqual(served, [1])
        return err.getvalue()

    def test_open_default_uses_windows_default_browser_on_windows(self):
        wd = mock.MagicMock()
        wd.return_value.open.return_value = True
        err = self.run_default_open(wd)
        wd.assert_called_once_with()
        self.assertEqual(wd.return_value.open.call_count, 1)
        self.assertRegex(wd.return_value.open.call_args[0][0], r"^http://127\.0\.0\.1:[0-9]+/#t=[A-Za-z0-9_-]+\Z")
        self.assertNotIn(MSG_BROWSER_TEXT, err)

    def test_open_default_ignores_browser_variable(self):
        wd = mock.MagicMock()
        wd.return_value.open.return_value = True
        err = self.run_default_open(wd, {"BROWSER": "windows-default"})
        wd.assert_called_once_with()
        self.assertEqual(wd.return_value.open.call_count, 1)
        self.assertNotIn(MSG_BROWSER_TEXT, err)

    def test_open_default_failure_prints_notice(self):
        for case in ("raises", "false", "ctor"):
            wd = mock.MagicMock()
            if case == "raises":
                wd.return_value.open.side_effect = OSError("x")
            elif case == "false":
                wd.return_value.open.return_value = False
            else:
                wd.side_effect = RuntimeError("x")
            err = self.run_default_open(wd)
            self.assertIn(MSG_BROWSER_TEXT, err, case)
            wd.assert_called_once_with()

    def test_docstring_says_no_browser_variable_or_registry(self):
        self.assertIn("BROWSER", us.__doc__)
        self.assertIn("WindowsDefault", us.__doc__)
        self.assertNotIn('webbrowser.get("windows-default")', us.__doc__)

    def test_open_outside_windows_opens_nothing_and_keeps_serving(self):
        out, err = io.StringIO(), io.StringIO()
        served = []
        with mock.patch.object(os, "name", "posix"), mock.patch("webbrowser.open") as wb, \
                mock.patch("webbrowser.get") as wg, \
                mock.patch.object(sys, "stdout", out), mock.patch.object(sys, "stderr", err):
            code = us.main(["--open"], serve=lambda s: served.append(1),
                           opener=lambda url: self.fail("el opener no debe llamarse fuera de Windows"))
        self.assertEqual(code, 0)
        self.assertEqual(served, [1])
        wb.assert_not_called()
        wg.assert_not_called()
        self.assertIn("copie la URL", err.getvalue())
        self.assertEqual(len(URL_RE.findall(out.getvalue())), 1)
        self.assertNotIn("#t=", err.getvalue())

    def test_open_browser_notice_when_opener_returns_false_or_raises(self):
        with mock.patch.object(os, "name", "nt"):
            self.assertEqual(self.run_main(["--open"], opener=lambda url: False), 0)
            self.assertIn(MSG_BROWSER_TEXT, self.err)
            self.assertEqual(self.run_main(["--open"], opener=lambda url: True), 0)
            self.assertNotIn(MSG_BROWSER_TEXT, self.err)

    def test_open_docstring_warns_about_command_line(self):
        doc = us.__doc__
        self.assertIn("linea de comandos", doc)
        self.assertIn("administradores", doc)

    def test_default_never_opens_browser(self):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch("webbrowser.open") as wb, mock.patch.object(sys, "stdout", out), \
                mock.patch.object(sys, "stderr", err):
            self.assertEqual(us.main([], serve=lambda s: None), 0)
        wb.assert_not_called()

    def test_open_failure_does_not_stop_server(self):
        def boom(url):
            raise OSError("fallo-navegador " + url)

        with mock.patch.object(os, "name", "nt"):
            self.assertEqual(self.run_main(["--open"], opener=boom), 0)
        self.assertNotIn("fallo-navegador", self.err + self.out)
        self.assertEqual(len(URL_RE.findall(self.out)), 1)

    def test_server_really_answers_inside_serve(self):
        def serve(server):
            t = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
            t.start()
            try:
                conn = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=10)
                conn.request("GET", "/", headers={"Host": "127.0.0.1:%d" % server.server_address[1]})
                self.seen["status"] = conn.getresponse().status
                conn.close()
            finally:
                server.shutdown()
                t.join(5)

        self.assertEqual(self.run_main([], serve=serve), 0)
        self.assertEqual(self.seen["status"], 200)


class Panels(MainCase):
    def test_powershell_path_is_fixed_not_which(self):
        root = r"C:\fake\win"
        want = ntpath.join(root, "System32", "WindowsPowerShell", "v1.0", "powershell.exe")
        with mock.patch.object(shutil, "which", side_effect=AssertionError("no which")):
            path, reason = us.resolve_powershell(os_name="nt", environ={"SystemRoot": root},
                                                 isfile=lambda p: p == want)
            self.assertEqual((path, reason), (want, None))
            path, reason = us.resolve_powershell(os_name="nt", environ={"SystemRoot": root}, isfile=lambda p: False)
            self.assertIsNone(path)
            self.assertTrue(reason)
            path, reason = us.resolve_powershell(os_name="nt", environ={}, isfile=lambda p: True)
            self.assertIsNone(path)
            self.assertTrue(reason)
            path, reason = us.resolve_powershell(os_name="nt", environ={"SystemRoot": "rel"}, isfile=lambda p: True)
            self.assertIsNone(path)
            self.assertIsNone(us.resolve_powershell(os_name="nt", environ={"SystemRoot": r"\Windows"},
                                                    isfile=lambda p: True)[0])

    def test_posix_never_looks_for_pwsh(self):
        def isfile(p):
            raise AssertionError("no se debe buscar pwsh en POSIX: " + p)

        for name in ("posix", "java"):
            path, reason = us.resolve_powershell(os_name=name, environ={"SystemRoot": r"C:\Windows"}, isfile=isfile)
            self.assertIsNone(path)
            self.assertEqual(reason, us.MSG_NO_POWERSHELL)

    def test_system_root_must_be_drive_letter_form(self):
        good = r"C:\Windows"
        want = ntpath.join(good, "System32", "WindowsPowerShell", "v1.0", "powershell.exe")
        self.assertEqual(us.resolve_powershell(os_name="nt", environ={"SystemRoot": good},
                                               isfile=lambda p: p == want), (want, None))
        self.assertIsNone(us.resolve_powershell(os_name="nt", environ={"SystemRoot": r"d:\Win dows"},
                                                isfile=lambda p: True)[1])
        bad = (r"\Windows", r"\\h\s", r"\\?\UNC\h\s", r"\\.\pipe\x", "C:\\Windows\n", "C:\\Win\ndows",
               "C:\\Win\x01dows", "C:\\Win\x7fdows", "C:Windows", "C:/Windows", "Windows", r"rel\x", r"1:\Windows",
               "\u00c9:\\Windows", "C:\\Windows\r", r"\\?\C:\Windows", r"C:\Win*dows", r"C:\Win?dows",
               "C:\\Win\0dows", "", None, 5)
        for root in bad:
            path, reason = us.resolve_powershell(os_name="nt", environ={"SystemRoot": root}, isfile=lambda p: True)
            self.assertEqual((path, reason), (None, us.MSG_NO_POWERSHELL), repr(root))

    def test_system_root_rejects_traversal_streams_and_odd_separators(self):
        for root in ("C:\\Windows\\..\\x", "C:\\..", "C:\\Windows:ads", "C:\\Windows::$DATA", "C:\\\\\\\\",
                     "C:\\\\x", "C:\\Windows\\\\x", "C:\\Windows/x", "C:\\%windir%", "C:\\Win%dows", "C:\\a:b"):
            path, reason = us.resolve_powershell(os_name="nt", environ={"SystemRoot": root}, isfile=lambda p: True)
            self.assertEqual((path, reason), (None, us.MSG_NO_POWERSHELL), repr(root))

    def test_system_root_plain_forms_stay_valid(self):
        for root in ("C:\\Windows", "c:\\windows", "C:\\", "C:\\Windows\\", "C:\\Win..dows", "D:\\a.b\\c"):
            path, reason = us.resolve_powershell(os_name="nt", environ={"SystemRoot": root}, isfile=lambda p: True)
            self.assertIsNone(reason, repr(root))
            self.assertTrue(path.endswith("powershell.exe"), repr(root))

    def test_no_powershell_disables_dryrun_with_reason(self):
        self.assertEqual(self.run_main([], powershell=(None, "motivo de prueba")), 0)
        panels = self.seen["server"].config.panels
        self.assertEqual(panels["dryrun"], {"enabled": False, "reason": "motivo de prueba"})

    def test_powershell_present_enables_dryrun(self):
        self.assertEqual(self.run_main([], powershell=("C:\\fijo\\powershell.exe", None)), 0)
        cfg = self.seen["server"].config
        self.assertEqual(cfg.panels["dryrun"], {"enabled": True, "reason": None})
        self.assertEqual(cfg.powershell, "C:\\fijo\\powershell.exe")

    def test_no_claude_dir_disables_report(self):
        self.assertEqual(self.run_main([], powershell=(None, "x")), 0)
        panels = self.seen["server"].config.panels
        for key in ("report_global", "report_project"):
            self.assertFalse(panels[key]["enabled"], key)
            self.assertTrue(panels[key]["reason"], key)

    def test_claude_dir_without_project_dir_only_global(self):
        self.assertEqual(self.run_main(["--claude-dir", self.base], powershell=(None, "x")), 0)
        panels = self.seen["server"].config.panels
        self.assertEqual(panels["report_global"], {"enabled": True, "reason": None})
        self.assertFalse(panels["report_project"]["enabled"])
        self.assertTrue(panels["report_project"]["reason"])

    def test_both_dirs_enable_both(self):
        self.assertEqual(self.run_main(["--claude-dir", self.base, "--project-dir", self.base],
                                       powershell=(None, "x")), 0)
        panels = self.seen["server"].config.panels
        self.assertTrue(panels["report_global"]["enabled"] and panels["report_project"]["enabled"])

    def test_project_dir_without_claude_dir_disables_both(self):
        self.assertEqual(self.run_main(["--project-dir", self.base], powershell=(None, "x")), 0)
        panels = self.seen["server"].config.panels
        self.assertFalse(panels["report_global"]["enabled"])
        self.assertFalse(panels["report_project"]["enabled"])

    def test_reasons_are_fixed_without_paths(self):
        self.assertEqual(self.run_main(["--claude-dir", self.base], powershell=(None, "x")), 0)
        text = json.dumps(self.seen["server"].config.panels)
        self.assertNotIn(os.path.basename(self.base), text)

    def test_default_resolver_runs_without_error(self):
        self.assertEqual(self.run_main([]), 0)
        self.assertIn(self.seen["server"].config.panels["dryrun"]["enabled"], (True, False))


class CliHardening(MainCase):
    def last_error_line(self):
        lines = [ln for ln in self.err.splitlines() if ln.startswith("ui_server.py: error: ")]
        self.assertEqual(len(lines), 1, self.err)
        return lines[0][len("ui_server.py: error: "):]

    def test_explicit_flag_argument_is_not_echoed(self):
        with self.no_server():
            for opt in ("--open", "--show-paths", "--allow-user-dir"):
                self.assertEqual(self.run_main([opt + "=secreto1"]), 2, opt)
                self.assertNotIn("secreto1", self.err + self.out, opt)
                self.assertEqual(self.last_error_line(), us.MSG_USAGE, opt)

    def test_every_usage_message_is_from_the_closed_list(self):
        allowed = {us.MSG_PORT, us.MSG_DIR, us.MSG_UNKNOWN_ARGS, us.MSG_USAGE}
        cases = (["--port", "secreto2"], ["--port"], ["--target"], ["--claude-dir=-secreto3"], ["--target="],
                 ["secreto4"], ["--secreto5"], ["--secreto6=x"], ["--po=secreto7"], ["--port=secreto8"],
                 ["--target", "a", "--target", "-secreto9"])
        with self.no_server():
            for argv in cases:
                self.assertEqual(self.run_main(argv), 2, argv)
                self.assertIn(self.last_error_line(), allowed, argv)
                self.assertNotIn("secreto", self.err + self.out, argv)

    def test_help_still_works(self):
        with self.no_server():
            self.assertEqual(self.run_main(["-h"]), 0)
        self.assertIn("--open", self.out)


class CliEncoding(MainCase):
    NON_ASCII = "d中文"

    def run_cp1252(self, argv, serve):
        so = io.TextIOWrapper(io.BytesIO(), encoding="cp1252", write_through=True)
        se = io.TextIOWrapper(io.BytesIO(), encoding="cp1252", write_through=True)
        with mock.patch.object(sys, "stdout", so), mock.patch.object(sys, "stderr", se):
            code = us.main(argv, serve=serve, opener=lambda url: True)
        return code, so.buffer.getvalue(), se.buffer.getvalue()

    def test_say_without_buffer_falls_back_to_backslashreplace(self):
        class Narrow:
            def __init__(self):
                self.written = []
                self.flushed = 0

            def write(self, s):
                s.encode("ascii")  # UnicodeEncodeError ante texto no ASCII
                self.written.append(s)

            def flush(self):
                self.flushed += 1

        stream = Narrow()
        us._say("ruta " + self.NON_ASCII, stream)
        self.assertEqual(stream.written, ["ruta d\\xe4\\xb8\\xad\\xe6\\x96\\x87\n"])
        self.assertEqual(stream.flushed, 1)
        plain = Narrow()
        us._say("abc", plain)
        self.assertEqual(plain.written, ["abc\n"])

    def test_say_flushes_text_stream_before_writing_buffer(self):
        calls = []

        class Buf:
            def write(self, data):
                calls.append(("buffer.write", data))

            def flush(self):
                calls.append(("buffer.flush",))

        class Stream:
            buffer = Buf()

            def flush(self):
                calls.append(("flush",))

            def write(self, s):
                calls.append(("write", s))

        us._say("d" + "中", Stream())
        self.assertEqual(calls, [("flush",), ("buffer.write", ("d中\n").encode("utf-8")), ("buffer.flush",)])

    def test_show_paths_with_unrepresentable_path_writes_utf8_bytes(self):
        t = os.path.join(self.base, self.NON_ASCII)
        os.mkdir(t)
        code, out, err = self.run_cp1252(["--target", t, "--show-paths"], lambda s: None)
        self.assertEqual(code, 0, err)
        self.assertIn(("Ruta del destino: " + os.path.abspath(t)).encode("utf-8"), out)
        self.assertNotIn(b"UnicodeEncodeError", err)
        self.assertNotIn(b"Traceback", err)

    def test_cleanup_notice_with_unrepresentable_path(self):
        made = os.path.join(self.base, "synclayer-ui-" + self.NON_ASCII)

        def mk(*a, **kw):
            os.mkdir(made)
            return made

        def serve(server):
            with open(os.path.join(server.config.target, "ajeno.txt"), "w") as f:
                f.write("mio")

        with mock.patch.object(tempfile, "mkdtemp", side_effect=mk):
            code, out, err = self.run_cp1252(["--show-paths"], serve)
        self.assertEqual(code, 0, err)
        self.assertIn(made.encode("utf-8"), err)
        self.assertNotIn(b"Traceback", err)
        self.assertTrue(os.path.isfile(os.path.join(made, "ajeno.txt")))

    def test_error_path_with_cp1252_streams_never_raises(self):
        def serve(server):
            raise RuntimeError("x")

        code, out, err = self.run_cp1252(["--show-paths"], serve)
        self.assertEqual(code, 1)
        self.assertIn(b"RuntimeError", err)

    def test_plain_text_stream_without_buffer_still_works(self):
        self.assertEqual(self.run_main([]), 0)
        self.assertIn("URL: http://127.0.0.1:", self.out)


class CliMessages(MainCase):
    def test_every_target_reason_has_a_fixed_ascii_text(self):
        for reason in uc.TARGET_REASONS:
            text = us.TARGET_ERROR_TEXT.get(reason)
            self.assertIsInstance(text, str, reason)
            self.assertTrue(text, reason)
            text.encode("ascii")
        self.assertIn("--allow-user-dir", us.TARGET_ERROR_TEXT["user_dir"])

    def test_user_dir_error_mentions_the_flag(self):
        user = os.path.join(self.home, ".claude")
        os.mkdir(user)
        with self.no_server():
            self.assertEqual(self.run_main(["--target", user]), 1)
        self.assertIn("--allow-user-dir", self.err)
        self.assertNotIn(self.home, self.err + self.out)

    def test_missing_target_uses_the_fixed_text(self):
        with self.no_server():
            self.assertEqual(self.run_main(["--target", os.path.join(self.base, "no-existe")]), 1)
        self.assertIn(us.TARGET_ERROR_TEXT["missing"], self.err)

    def test_static_read_failure_is_not_reported_as_busy_port(self):
        with mock.patch.object(us, "_load_static", side_effect=OSError("secreto-estatico")), self.no_server():
            self.assertEqual(self.run_main([]), 1)
        self.assertIn(us.MSG_STATIC, self.err)
        self.assertNotIn("puerto", self.err)
        self.assertNotIn("secreto-estatico", self.err + self.out)
        self.assertNotIn("Traceback", self.err)
        self.assertFalse(os.path.exists(self.made[0]))

    def test_bind_failure_is_still_busy_port(self):
        with mock.patch.object(us, "make_server", side_effect=OSError("x")):
            self.assertEqual(self.run_main([]), 1)
        self.assertIn(us.MSG_PORT_BUSY, self.err)
        self.assertNotIn(us.MSG_STATIC, self.err)


class CliCloseAndCleanup(MainCase):
    def interrupting_close(self):
        real = us.UIServer.server_close

        def close(server):
            real(server)
            raise KeyboardInterrupt()

        return mock.patch.object(us.UIServer, "server_close", close)

    def test_second_ctrl_c_in_server_close_still_cleans_and_exits_130(self):
        with self.interrupting_close():
            self.assertEqual(self.run_main([]), 130)
        self.assertFalse(os.path.exists(self.made[0]))
        self.assertNotIn("Traceback", self.err)
        self.assertEqual(self.seen["server"].socket.fileno(), -1)

    def test_ctrl_c_in_serve_then_in_close_still_cleans_and_exits_130(self):
        def serve(server):
            self.seen["server"] = server
            raise KeyboardInterrupt()

        with self.interrupting_close():
            self.assertEqual(self.run_main([], serve=serve), 130)
        self.assertFalse(os.path.exists(self.made[0]))
        self.assertNotIn("Traceback", self.err)

    def test_other_error_in_close_does_not_skip_cleanup(self):
        def close(server):
            raise RuntimeError("secreto-cierre")

        with mock.patch.object(us.UIServer, "server_close", close):
            self.assertEqual(self.run_main([]), 0)
        self.assertFalse(os.path.exists(self.made[0]))
        self.assertNotIn("secreto-cierre", self.err + self.out)
        self.seen["server"].socket.close()

    def test_docstring_says_a_killed_process_leaves_the_folder(self):
        self.assertIn("matado", us.__doc__)

    def test_is_user_dir_uses_same_place_with_realpath_fallback(self):
        user = os.path.join(self.home, ".claude")
        os.mkdir(user)
        self.assertTrue(us._is_user_dir(user))
        with mock.patch.object(os.path, "samefile", side_effect=OSError("x")):
            self.assertTrue(us._is_user_dir(user))
            self.assertTrue(us._is_user_dir(os.path.join(self.home, "x", "..", ".claude")))
            self.assertFalse(us._is_user_dir(self.home))
        self.assertFalse(us._is_user_dir(self.home))

    def test_is_user_dir_delegates_to_ui_config(self):
        with mock.patch.object(uc, "_same_place", return_value=True) as sp:
            self.assertTrue(us._is_user_dir(self.home))
        self.assertEqual(sp.call_count, 1)

    def test_cleanup_keeps_everything_when_a_name_is_a_folder(self):
        d = os.path.join(self.base, "tmpdir")
        os.mkdir(d)
        own = os.path.join(d, "." + uc.CONFIG_NAME + "." + "cd" * 8 + ".tmp")
        with open(own, "w") as f:
            f.write("x")
        os.mkdir(os.path.join(d, uc.CONFIG_NAME))
        self.assertFalse(us._cleanup_temp(d))
        self.assertTrue(os.path.isfile(own))
        self.assertTrue(os.path.isdir(os.path.join(d, uc.CONFIG_NAME)))

    def test_cleanup_keeps_everything_when_the_tmp_name_is_a_folder(self):
        d = os.path.join(self.base, "tmpdir2")
        os.mkdir(d)
        with open(os.path.join(d, uc.CONFIG_NAME), "w") as f:
            f.write("{}\n")
        os.mkdir(os.path.join(d, "." + uc.CONFIG_NAME + "." + "ef" * 8 + ".tmp"))
        self.assertFalse(us._cleanup_temp(d))
        self.assertTrue(os.path.isfile(os.path.join(d, uc.CONFIG_NAME)))

    def test_own_tmp_pattern_matches_the_real_temporary_of_write_config(self):
        d = os.path.join(self.base, "real")
        os.mkdir(d)
        etag = uc.read_config(d).etag
        # Se fuerza el fallo tras crear el temporal y se impide que write_config lo borre: queda el real.
        with mock.patch.object(uc, "_replace", return_value=False), \
                mock.patch.object(uc, "_unlink_temporary", return_value=None):
            with self.assertRaises(uc.ConfigError):
                uc.write_config(d, {"level": 3}, etag)
        names = os.listdir(d)
        self.assertEqual(len(names), 1, names)
        self.assertRegex(names[0], us._OWN_TMP.pattern)
        self.assertTrue(us._OWN_TMP.match(names[0]))
        self.assertTrue(us._cleanup_temp(d))
        self.assertFalse(os.path.exists(d))

    def test_cleanup_recognises_a_real_written_config(self):
        d = os.path.join(self.base, "real2")
        os.mkdir(d)
        uc.write_config(d, {"level": 3}, uc.read_config(d).etag)
        self.assertEqual(os.listdir(d), [uc.CONFIG_NAME])
        self.assertTrue(us._cleanup_temp(d))
        self.assertFalse(os.path.exists(d))


class CliStatic(unittest.TestCase):
    def test_no_which_no_host_option_in_source(self):
        text = read_text(SERVER_FILE)
        tree = ast.parse(text)
        attrs = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
        self.assertNotIn("which", attrs)
        self.assertNotIn("--host", text)

    def test_no_job_is_run_by_the_cli(self):
        # T7: ui_server importa los constructores y run_job de ui_jobs, y SOLO de ahi (sin subprocess ni os.system);
        # main() y sus ayudantes de arranque no los usan: el unico uso de run_job es el ejecutor por defecto.
        text = read_text(SERVER_FILE)
        self.assertNotIn("subprocess", text)
        tree = ast.parse(text)
        imports = [n for n in tree.body if isinstance(n, (ast.Import, ast.ImportFrom))]
        from_jobs = [n for n in imports if isinstance(n, ast.ImportFrom) and n.module == "ui_jobs"]
        self.assertEqual(len(from_jobs), 1)
        self.assertEqual(from_jobs[0].level, 0)
        self.assertEqual(sorted(a.name for a in from_jobs[0].names),
                         sorted(("build_dryrun_argv", "build_report_argv", "run_job", "JobArgError",
                                 "JobResult", "DRYRUN_TIMEOUT", "REPORT_TIMEOUT", "MAX_STREAM_BYTES")))
        self.assertTrue(all(a.asname is None for a in from_jobs[0].names))
        self.assertFalse([n for n in imports if isinstance(n, ast.Import) and any(a.name == "ui_jobs" for a in n.names)])
        funcs = dict((n.name, n) for n in tree.body if isinstance(n, ast.FunctionDef))
        for name in ("main", "build_parser", "resolve_powershell", "_panels", "_cleanup_temp", "_open_url",
                     "_start_url", "_say", "_default_serve"):
            used = set(n.id for n in ast.walk(funcs[name]) if isinstance(n, ast.Name))
            self.assertFalse(used & {"run_job", "build_dryrun_argv", "build_report_argv"}, name)

    def test_cli_is_wired(self):
        text = read_text(SERVER_FILE)
        self.assertIn("allow_abbrev=False", text)
        self.assertIn('__name__ == "__main__"', text)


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


class PublicJobEnvAlias(unittest.TestCase):
    """Fase 8, T8: tools/sl_cli.py reutiliza el entorno minimo de los hijos por un alias publico (sin copiar la lista)."""

    def test_job_env_is_the_same_function_as_the_private_one(self):
        self.assertIs(us.job_env, us._job_env)

    def test_job_env_is_minimal_like_the_private_one(self):
        env = us.job_env({"HOME": "/h", "PYTHONPATH": "x", "PSModulePath": "y", "BROWSER": "z"}, "posix")
        self.assertEqual(env, {"HOME": "/h", "PATH": "/usr/bin:/bin"})


if __name__ == "__main__":
    unittest.main()
