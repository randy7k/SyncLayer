"""Pruebas estaticas de la pagina de la UI local (Fase 7, T8): casos 37, 38, 39 y 41 del plan
docs/plans/2026-11-30-fase7-ui-local.md (seccion 3.10) y los controles de 3.4 (S7) y 3.8.

No hay motor de JavaScript en la biblioteca estandar: la pagina se vigila leyendo sus tres archivos. El servidor real se
levanta en 127.0.0.1, puerto 0, solo para comprobar que sirve esos bytes y la CSP exacta de S7; se cierra siempre. No se
toca ~/.claude ni se crea nada en el repositorio. Solo biblioteca estandar.
"""

import glob
import http.client
import io
import os
import re
import shutil
import sys
import tempfile
import threading
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import names as nm  # noqa: E402
import test_levels as tl  # noqa: E402  (la misma lista PROMISE_PATTERNS)
import ui_config as uc  # noqa: E402
import ui_server as us  # noqa: E402

STATIC_DIR = os.path.join(ROOT, "tools", "ui_static")
STATIC_FILES = ("index.html", "app.js", "app.css")
ROUTE_OF = {"index.html": "/", "app.js": "/app.js", "app.css": "/app.css"}
TYPE_OF = {"index.html": "text/html; charset=utf-8", "app.js": "text/javascript; charset=utf-8",
           "app.css": "text/css; charset=utf-8"}
# Oraculo independiente: la CSP de S7 tal como la fija el plan (3.4).
EXPECTED_CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
                "base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
# Palabras espanolas que llevan un nombre anterior dentro (escribe = es-cribe): no son un nombre de agente.
SPANISH_WORDS = re.compile("escriben|escribe|describe|reescribe|sobrescribe")


def read_bytes(name):
    with open(os.path.join(STATIC_DIR, name), "rb") as f:
        return f.read()


def read_text(name):
    return read_bytes(name).decode("ascii").replace("\r\n", "\n")


def unescape(text):
    """El texto con los escapes de cuatro cifras (barra, u) y de dos (barra, x) resueltos: app.js es ASCII y sus textos
    reales llevan tildes; un nombre escrito con escapes tampoco debe esconderse de las pruebas."""
    pattern = re.escape(chr(92)) + r"(?:u([0-9a-fA-F]{4})|x([0-9a-fA-F]{2}))"
    return re.sub(pattern, lambda m: chr(int(m.group(1) or m.group(2), 16)), text)


def static_bytes_problems(data):
    """Problemas de un archivo estatico: ASCII sobre los bytes tal cual; el texto se compara tras normalizar CRLF a LF
    (como el resto de pruebas del repo), de modo que un checkout con core.autocrlf=true no lo rompe."""
    problems = []
    try:
        data.decode("ascii")
    except UnicodeDecodeError:
        problems.append("no ascii")
    text = data.replace(b"\r\n", b"\n")
    if b"\r" in text:
        problems.append("cr suelto")
    if b"marcador" in text:
        problems.append("marcador")
    if not text.endswith(b"\n"):
        problems.append("sin salto final")
    return problems


def strip_js_comments(js):
    """app.js sin comentarios (de bloque y de linea); las cadenas con comillas dobles se respetan."""
    js = re.sub(r"/\*.*?\*/", "", js, flags=re.S)
    return re.sub(r'"(?:[^"\\\n]|\\.)*"|//[^\n]*', lambda m: m.group(0) if m.group(0)[0] == '"' else "", js)


def strip_js_strings(js):
    """El texto con el contenido de las cadenas de comillas dobles vaciado."""
    return re.sub(r'"(?:[^"\\\n]|\\.)*"', '""', js)


def token_problems(js):
    """Heuristica (defensa en profundidad, no una prueba de ausencia de fugas): el fragmento se lee con el patron #t=,
    se quita de la barra con una llamada real a history.replaceState (no en comentarios) y la variable token solo
    llega al encabezado: nunca a una concatenacion, plantilla, URL, cuerpo o texto. Admite alias como
    `var hash = location.hash;` o un ayudante `setToken`."""
    problems = []
    code = strip_js_comments(js)
    bare = strip_js_strings(code)
    if "location.hash" not in code:
        problems.append("no lee location.hash")
    if "#t=" not in code:
        problems.append("sin patron #t=")
    if not re.search(r"history\.replaceState\(", code):
        problems.append("sin replaceState real")
    if len(re.findall(r"\bvar token\b", code)) != 1:
        problems.append("var token no unica")
    if not re.search(r'\["X-SyncLayer-Token"\]\s*=\s*token\s*;', code):
        problems.append("el encabezado no recibe token")
    if re.search(r"\btoken\s*\+|\+\s*token\b|\btoken\s*\+=", bare):
        problems.append("token en una concatenacion")
    if re.search(r"\$\{[^}]*\btoken\b", code) or re.search(r"`[^`]*\btoken\b", code):
        problems.append("token en una plantilla")
    for line in bare.split("\n"):
        if re.search(r"\btoken\b", line) and re.search(r"(body|payload|path|url|JSON|textContent|\?|`)", line):
            problems.append("token junto a cuerpo, ruta o texto: " + line.strip())
    for line in code.split("\n"):
        if re.search(r"\btoken\b", line) and re.search(r'"[^"]*(/api|\?|&)[^"]*"', line):
            problems.append("token junto a una URL: " + line.strip())
    for forbidden in ("localStorage", "sessionStorage", "document.cookie", "location.search", "URLSearchParams",
                      "document.URL", "document.referrer", "window.name", "indexedDB", "caches."):
        if forbidden in code:
            problems.append("fuente o destino prohibido: " + forbidden)
    return problems


def replace_invalid_problems(js):
    """replace_invalid solo vale true tras confirmar: una unica asignacion `replace === true` y save(true) solo en
    el escucha de btn-confirm."""
    problems = []
    code = strip_js_comments(js)
    assigns = re.findall(r"\breplace_invalid\s*=(?!=)\s*([^;]*);", code)
    if assigns != ["replace === true"]:
        problems.append("asignacion de replace_invalid: %r" % assigns)
    trues = [l for l in code.split("\n") if re.search(r"\bsave\(\s*true\s*\)", l)]
    if len(trues) != 1 or '$("btn-confirm").addEventListener("click"' not in trues[0]:
        problems.append("save(true) fuera del escucha de btn-confirm: %r" % trues)
    return problems


def block_of(js, name):
    """Cuerpo del literal `var NAME = { ... };` de app.js (una clave por linea) o None."""
    m = re.search(r"^  var " + name + r" = \{\n(.*?)\n  \};$", js, re.S | re.M)
    return None if m is None else m.group(1)


def block_keys(js, name):
    body = block_of(js, name)
    return [] if body is None else re.findall(r"^\s+([a-z0-9_]+): ", body, re.M)


def block_values(js, name):
    body = block_of(js, name)
    return [] if body is None else re.findall(r'^\s+[a-z0-9_]+: ("(?:[^"\\]|\\.)*")', body, re.M)


# --- caso 38: lista prohibida de 3.8 (patron, ejemplo que debe detectarse) ---

# Cada entrada: nombre, patron (se busca en el texto tal cual) y un ejemplo malo que el patron debe encontrar.
FORBIDDEN = [
    ("innerHTML", r"innerHTML", "el.innerHTML = x;"),
    ("outerHTML", r"outerHTML", "el.outerHTML = x;"),
    ("insertAdjacentHTML", r"insertAdjacentHTML", "el.insertAdjacentHTML('beforeend', x);"),
    ("document.write", r"document\s*\.\s*write", "document.write(x);"),
    ("eval", r"\beval\b", "eval(x);"),
    ("new Function", r"\bnew\s+Function\b", "var f = new Function('x');"),
    ("Function(", r"\bFunction\s*\(", "Function('x')();"),
    ("setTimeout con texto", r"\bset(?:Timeout|Interval)\s*\(\s*[\"']", "setTimeout('x()', 1);"),
    ("localStorage", r"localStorage", "localStorage.setItem('a', t);"),
    ("sessionStorage", r"sessionStorage", "sessionStorage.a = t;"),
    ("document.cookie", r"document\s*\.\s*cookie", "document.cookie = t;"),
    ("cookie", r"[Cc]ookie", "var c = 'Cookie: x';"),
    ("script sin src", r"<script\b(?![^>]*\bsrc\s*=)", "<script>var a = 1;</script>"),
    ("script con cuerpo", r"<script\b[^>]*>(?!\s*</script>)", "<script src=\"/app.js\">var a;</script>"),
    ("style en linea", r"<style\b", "<style>p{}</style>"),
    ("atributo style=", r"\sstyle\s*=", "<p style=\"color:red\">"),
    ("setAttribute style", r"setAttribute\(\s*[\"']style", "el.setAttribute('style', 'a:b');"),
    ("setAttribute on...", r"setAttribute\(\s*[\"']on", "el.setAttribute('onclick', 'f()');"),
    ("setAttribute href/src/action", r"setAttribute\(\s*[\"'](href|src|action)", "el.setAttribute('href', u);"),
    ("propiedad href/src/action", r"\.(href|src|action)\s*=(?!=)", "a.href = u;"),
    ("atributo on...=", r"[\s.]on[a-z]+\s*=(?!=)", "<button onclick=\"f()\">"),
    ("propiedad on...=", r"[\s.]on[a-z]+\s*=(?!=)", "el.onclick = f;"),
    ("URL con esquema", r"\b[a-z][a-z0-9+.-]*://", "var u = 'ws://x.example/a';"),
    ("URL externa https", r"https?://", "var u = 'https://x.example/a.js';"),
    ("URL relativa a protocolo", r"[\"'(=]\s*//[a-z0-9]", "var u = '//x.example/a.js';"),
    ("javascript:", r"javascript:", "<a href=\"javascript:f()\">"),
    ("data:", r"[\"'(]data:", "var u = 'data:text/html,x';"),
]
# Ademas, el CSS no puede traer recursos: ni url(), ni @import, ni esquemas.
FORBIDDEN_CSS = [
    ("url(", r"url\s*\(", "a { background: url(x.png); }"),
    ("@import", r"@import", "@import 'x.css';"),
    ("URL con esquema", r"\b[a-z][a-z0-9+.-]*://", "a { src: 'http://x'; }"),
    ("//host", r"[\"'(=]\s*//[a-z0-9]", "a { src: '//x.example'; }"),
]


def forbidden_hits(text, table=FORBIDDEN):
    return [name for name, pattern, _ in table if re.search(pattern, text)]


# --- caso 39: nombres de agente ---

def name_hits(text, names):
    """Nombres (en minuscula) que aparecen como subcadena, sin distinguir mayusculas, tras quitar las palabras
    espanolas que llevan un nombre anterior dentro."""
    flat = SPANISH_WORDS.sub(" ", text.lower())
    return sorted(n for n in names if n in flat)


def word_hits(text, names):
    return sorted(n for n in names if re.search(r"(?<![a-z0-9_])" + re.escape(n) + r"(?![a-z0-9_])", text.lower()))


def all_names():
    return sorted(set(nm.ROLES) | set(nm.LEGACY) | set(nm.LEGACY.values()))


def name_scanned_files():
    files = sorted(glob.glob(os.path.join(ROOT, "tools", "ui_*.py")))
    files += [os.path.join(STATIC_DIR, n) for n in STATIC_FILES]
    return files


# --- servidor real, solo para servir ---

class Served(unittest.TestCase):
    """Un servidor por clase en 127.0.0.1:0; se cierra siempre."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="synclayer-test-ui-")
        cls.server = us.make_server(us.ServerConfig(target=cls.tmp))
        cls.thread = threading.Thread(target=cls.server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
        cls.thread.start()
        cls.port = cls.server.server_address[1]
        cls.quiet = mock.patch.object(sys, "stderr", io.StringIO())  # el registro del servidor va a stderr
        cls.quiet.start()

    @classmethod
    def tearDownClass(cls):
        cls.quiet.stop()
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(5)
        shutil.rmtree(cls.tmp, True)

    def get(self, path):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            conn.request("GET", path)
            resp = conn.getresponse()
            return resp.status, dict((k.lower(), v) for k, v in resp.getheaders()), resp.read()
        finally:
            conn.close()


# --- caso 37 ---

class StaticFiles(Served):
    def test_list_is_closed(self):
        self.assertEqual(sorted(os.listdir(STATIC_DIR)), sorted(STATIC_FILES))
        self.assertEqual(sorted(us.STATIC_FILES), sorted(STATIC_FILES))
        self.assertEqual(sorted(us.STATIC_ROUTES), sorted(ROUTE_OF.values()))

    def test_files_are_ascii_and_real_pages_not_markers(self):
        for name in STATIC_FILES:
            self.assertEqual(static_bytes_problems(read_bytes(name)), [], name)
        self.assertGreater(len(read_bytes("app.js")), 4000)
        self.assertGreater(len(read_bytes("index.html")), 800)
        self.assertGreater(len(read_bytes("app.css")), 800)

    def test_served_byte_for_byte_with_type_and_csp(self):
        for name in STATIC_FILES:
            status, headers, body = self.get(ROUTE_OF[name])
            self.assertEqual(status, 200, name)
            self.assertEqual(body, read_bytes(name), name)
            self.assertEqual(headers["content-type"], TYPE_OF[name], name)
            self.assertEqual(headers["content-security-policy"], EXPECTED_CSP, name)
            self.assertEqual(headers["x-content-type-options"], "nosniff")

    def test_crlf_checkout_is_accepted_but_lone_cr_and_non_ascii_are_not(self):
        # Con core.autocrlf=true git deja CRLF al hacer checkout o merge: es el mismo texto. ASCII se mira en los bytes.
        for name in STATIC_FILES:
            lf = read_bytes(name).replace(b"\r\n", b"\n")
            self.assertEqual(static_bytes_problems(lf.replace(b"\n", b"\r\n")), [], name)
            self.assertIn("cr suelto", static_bytes_problems(lf + b"a\rb\n"), name)
            self.assertIn("no ascii", static_bytes_problems(lf + "ó\n".encode("utf-8")), name)
            self.assertIn("sin salto final", static_bytes_problems(lf.rstrip(b"\n")), name)
            self.assertIn("marcador", static_bytes_problems(lf + b"marcador\n"), name)

    def test_server_csp_is_the_s7_csp(self):
        self.assertEqual(dict(us.SECURITY_HEADERS)["Content-Security-Policy"], EXPECTED_CSP)


# --- caso 38 ---

class Forbidden(unittest.TestCase):
    def test_real_files_have_no_forbidden_construct(self):
        for name in ("index.html", "app.js"):
            self.assertEqual(forbidden_hits(read_text(name)), [], name)
        self.assertEqual(forbidden_hits(read_text("app.css"), FORBIDDEN_CSS), [], "app.css")

    def test_mutation_every_pattern_detects_its_sample(self):
        # Control de mutacion sobre copias en memoria: cada ejemplo malo se detecta solo y tambien al sumarlo a un
        # archivo real; un patron que no encuentre su propio ejemplo dejaria pasar la construccion en silencio.
        for table, files in ((FORBIDDEN, ("index.html", "app.js")), (FORBIDDEN_CSS, ("app.css",))):
            for name, pattern, sample in table:
                self.assertIn(name, forbidden_hits(sample, table), name)
                for fname in files:
                    mutated = read_text(fname) + "\n" + sample + "\n"
                    self.assertIn(name, forbidden_hits(mutated, table), (fname, name))

    def test_pattern_names_are_unique_per_table_except_on_handlers(self):
        names = [n for n, _, _ in FORBIDDEN]
        self.assertEqual(len(set(names)), len(names))

    def test_comparison_operators_are_not_handlers(self):
        self.assertEqual(forbidden_hits("if (x.ok === true && y == 1) {}"), [])

    def test_page_uses_only_what_the_csp_allows(self):
        html = read_text("index.html")
        self.assertEqual(re.findall(r"<script\b[^>]*>", html), ['<script src="/app.js" defer>'])
        self.assertEqual(re.findall(r"<link\b[^>]*>", html), ['<link rel="stylesheet" href="/app.css">'])
        # default-src 'none': sin imagenes, marcos, objetos, medios, formularios (form-action 'none') ni base.
        for tag in ("img", "iframe", "frame", "object", "embed", "audio", "video", "source", "form", "base", "svg",
                    "canvas", "style", "picture"):
            self.assertIsNone(re.search(r"<" + tag + r"\b", html), tag)
        self.assertIsNone(re.search(r"http-equiv", html))
        # connect-src 'self': fetch solo a rutas relativas del servidor.
        js = read_text("app.js")
        self.assertEqual(len(re.findall(r"\bfetch\(", js)), 1)
        for forbidden in ("XMLHttpRequest", "WebSocket", "EventSource", "sendBeacon", "importScripts", "Worker(",
                          "window.open", "location.href", "location.assign", "location.replace"):
            self.assertNotIn(forbidden, js, forbidden)

    def test_page_is_accessible_and_responsive(self):
        html, css = read_text("index.html"), read_text("app.css")
        self.assertIn('<html lang="es">', html)
        self.assertIn('<meta charset="utf-8">', html)
        self.assertIn('name="viewport"', html)
        self.assertIn("aria-live", html)
        self.assertIn("<noscript>", html)
        self.assertIn("<label", html)
        self.assertIn("prefers-color-scheme: dark", css)
        self.assertIn("@media", css)
        self.assertIn(":focus-visible", css)
        self.assertIn("[hidden]", css)
        js = read_text("app.js")
        self.assertIn("aria-invalid", js)
        self.assertIn("aria-describedby", js)


# --- caso 39 ---

class NoAgentNames(unittest.TestCase):
    def test_scanned_files_exist(self):
        files = [os.path.basename(p) for p in name_scanned_files()]
        for expected in ("ui_config.py", "ui_jobs.py", "ui_server.py", "index.html", "app.js", "app.css"):
            self.assertIn(expected, files)

    def test_no_current_or_former_name_in_ui_code_or_static(self):
        names = all_names()
        self.assertGreaterEqual(len(names), 17)
        for path in name_scanned_files():
            with open(path, "rb") as f:
                text = unescape(f.read().decode("utf-8"))  # un nombre escrito con escapes tampoco se esconde
            self.assertEqual(name_hits(text, names), [], os.path.basename(path))
            self.assertEqual(word_hits(text, names), [], os.path.basename(path))

    def test_mutation_scan_detects_substring_word_and_case(self):
        for name in all_names():
            self.assertEqual(name_hits("x %s y" % name.upper(), [name]), [name])
            self.assertEqual(name_hits("x%sx" % name, [name]), [name])
            self.assertEqual(word_hits("pre %s post" % name.capitalize(), [name]), [name])
            self.assertEqual(word_hits("x%sx" % name, [name]), [])
        for name in all_names():
            mutated = read_text("app.js") + "\nvar x = '" + name + "';\n"
            self.assertEqual(name_hits(mutated, [name]), [name])
        self.assertEqual(name_hits("escribe describe reescribe sobrescribe escriben", all_names()), [])

    def test_mutation_escaped_name_is_found_only_after_unescaping(self):
        # El nombre sale de nm.ROLES (sin literal): su primera letra como escape de cuatro cifras y, aparte, de dos.
        bs = chr(92)
        for name in all_names():
            for escaped in (bs + "u%04x" % ord(name[0]) + name[1:], bs + "x%02x" % ord(name[0]) + name[1:]):
                self.assertNotEqual(escaped, name)
                self.assertEqual(name_hits(escaped, [name]), [], escaped)  # a simple vista no esta
                mutated = read_text("app.js") + '\nvar x = "' + escaped + '";\n'
                self.assertEqual(name_hits(unescape(mutated), [name]), [name], escaped)
                self.assertEqual(word_hits(unescape(mutated), [name]), [name], escaped)


# --- caso 41 ---

class NoPromises(unittest.TestCase):
    def test_texts_have_no_promise(self):
        for name in ("index.html", "app.js"):
            text = unescape(read_text(name))
            self.assertEqual(tl.promise_hits(text), [], name)
        js = unescape(read_text("app.js"))
        for catalog in ("TEXTS", "ERRORS", "REASONS"):
            for value in block_values(js, catalog):
                self.assertEqual(tl.promise_hits(value), [], (catalog, value))

    def test_mutation_promise_scan_detects(self):
        for sample in ("ahorra tokens", "reduce el costo en 30 %", "mejora la calidad", "mas barato".replace("mas", "más"),
                       "garantizado", "gratis"):
            self.assertTrue(tl.promise_hits(sample), sample)
            mutated = unescape(read_text("app.js")) + "\n" + sample
            self.assertTrue(tl.promise_hits(mutated), sample)


# --- coherencia con el servidor y el token ---

class AppJs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.js = read_text("app.js")

    def test_api_paths_and_methods_exist_in_the_server_table(self):
        calls = re.findall(r'\bapi\(\s*"([A-Z]+)"\s*,\s*"(/api/[^"]*)"', self.js)
        self.assertGreaterEqual(len(calls), 4)
        for method, path in calls:
            self.assertIn(path, us.API_ROUTES)
            self.assertEqual(us.API_ROUTES[path][0], method, path)
        # toda llamada a api( lleva una ruta literal (la definicion es la unica excepcion)
        self.assertEqual(len(re.findall(r"\bapi\(", self.js)), len(calls) + 1)
        for path in re.findall(r'"(/api[^"]*)"', self.js):
            self.assertIn(path, us.API_ROUTES)
        used = set(p for _, p in calls)
        self.assertTrue({"/api/state", "/api/config", "/api/config/validate", "/api/config/save"} <= used)

    def test_body_keys_are_the_closed_keys_of_the_routes(self):
        for key in us.API_ROUTES["/api/config/save"][1]:
            self.assertIn(key, self.js, key)
        for key in ("claude_dir", "project_dir", "backup_dir"):
            self.assertIsNone(re.search(r"\b" + key + r"\b", self.js), key)

    def test_token_is_read_only_from_the_hash_kept_in_memory_and_sent_only_in_the_header(self):
        js = self.js
        self.assertEqual(token_problems(js), [])
        self.assertEqual(js.count('"X-SyncLayer-Token"'), 1)

    def test_token_scan_survives_harmless_changes_and_catches_leaks(self):
        # Control de mutacion de la heuristica: lo inofensivo pasa; cada fuga o la falta de replaceState se detecta.
        js = self.js
        call = 'history.replaceState(null, "", location.pathname);'
        self.assertIn(call, js)
        harmless = (js + "\nvar hash = location.hash;\n",
                    js + "\nfunction setToken(value) { token = value; }\n",
                    js.replace("location.hash", "window.location.hash"))
        for mutated in harmless:
            self.assertEqual(token_problems(mutated), [])
        leaks = (
            js.replace(call, "/* " + call + " */"),
            js.replace(call, "// " + call),
            js.replace(call, ""),
            js + '\nvar u = "/api/state?t=" + token;\n',
            js + "\nvar v = token + 1;\n",
            js + "\ntoken += 1;\n",
            js + "\nvar w = `/api/${token}`;\n",
            js + "\nvar y = JSON.stringify(token);\n",
            js + "\nvar z = location.search;\n",
            js + "\nlocalStorage.a = 1;\n",
            js.replace('["X-SyncLayer-Token"] = token;', '["X-SyncLayer-Token"] = "x";'),
        )
        for mutated in leaks:
            self.assertNotEqual(token_problems(mutated), [], mutated[-80:])

    def test_comment_stripping_keeps_strings(self):
        self.assertEqual(strip_js_comments('a /* b */ "c // d" // e\nf'), 'a  "c // d" \nf')

    def test_api_wrapper_sets_content_type_only_for_post(self):
        m = re.search(r"function api\(method, path, body\) \{(.*?)\n  \}\n", self.js, re.S)
        self.assertIsNotNone(m)
        wrapper = m.group(1)
        self.assertIn('"Content-Type"', wrapper)
        self.assertIn('"application/json"', wrapper)
        self.assertIn('method === "POST"', wrapper)
        self.assertIn("status: 0", wrapper)  # error de red
        self.assertEqual(self.js.count('"Content-Type"'), 1)

    def test_output_goes_through_textcontent(self):
        self.assertGreaterEqual(len(re.findall(r"\.textContent\s*=", self.js)), 5)
        for forbidden in ("createContextualFragment", "DOMParser", "srcdoc", ".html(", "appendChild(document.createTextNode"):
            self.assertNotIn(forbidden, self.js, forbidden)

    def test_roles_come_from_the_state(self):
        self.assertRegex(self.js, r"\.roles\b")
        self.assertRegex(self.js, r"/api/state")

    def test_target_path_is_shown_from_the_state(self):
        self.assertRegex(self.js, r"target\.path")
        self.assertRegex(self.js, r"target\.kind")

    def test_confirm_replace_invalid_only_after_confirmation(self):
        self.assertEqual(replace_invalid_problems(self.js), [])
        self.assertRegex(self.js, r"save\(false\)")
        extra = '\n$("btn-save").addEventListener("click", function () { save(true); });\n'
        for mutated in (self.js.replace("data.replace_invalid = replace === true;", "data.replace_invalid = true;"),
                        self.js + "\ndata.replace_invalid = true;\n",
                        self.js.replace("function () { save(true); }", "function () { save(false); }") + extra,
                        self.js.replace("save(false);\n  }", "save(true);\n  }")):
            self.assertNotEqual(replace_invalid_problems(mutated), [], mutated[-80:])

    def test_fetch_options_and_no_console(self):
        code = strip_js_comments(self.js)
        self.assertEqual(len(re.findall(r'redirect:\s*"error"', code)), 1)
        self.assertEqual(len(re.findall(r'credentials:\s*"omit"', code)), 1)
        self.assertEqual(len(re.findall(r'cache:\s*"no-store"', code)), 1)
        self.assertIsNone(re.search(r"\bconsole\s*\.", code))
        self.assertIsNotNone(re.search(r"\bconsole\s*\.", code + "\nconsole.log(x);"))

    def test_no_dom_id_for_or_name_is_built_from_a_role(self):
        # un rol viene del servidor: ni id, ni htmlFor, ni name, ni setAttribute de esos se arman con el
        code = strip_js_comments(self.js)
        pattern = r"(\.id\s*=|htmlFor\s*=|\.name\s*=|setAttribute\(\s*\"(id|for|name)\")"
        lines = [l for l in code.split("\n") if re.search(pattern, l)]
        self.assertGreaterEqual(len(lines), 3)
        for line in lines:
            self.assertIsNone(re.search(r"\brole\b", line), line)
        self.assertIsNotNone(re.search(pattern, 'input.id = "f-alias-" + role;'))
        self.assertIsNotNone(re.search(r"\brole\b", 'input.id = "f-alias-" + role;'))

    def test_aliases_object_has_no_prototype(self):
        # un rol llamado como la propiedad de prototipo no puede perder su alias: el objeto no tiene prototipo
        code = strip_js_comments(self.js)
        m = re.search(r"function readForm\(\) \{(.*?)\n  \}\n", code, re.S)
        self.assertIsNotNone(m)
        body = m.group(1)
        self.assertRegex(body, r"var aliases = Object\.create\(null\);")
        self.assertIsNone(re.search(r"var aliases = (\{\}|new Object)", body))

    def test_structural_invalid_file_cannot_be_replaced(self):
        # link, not_file, unreadable y el etag 'ilegible' no se reemplazan en el servidor: la pagina no ofrece el reemplazo
        code = strip_js_comments(self.js)
        self.assertEqual(uc.ETAG_UNREADABLE, "ilegible")
        self.assertIn('"' + uc.ETAG_UNREADABLE + '"', code)
        for reason in ("link", "not_file", "unreadable"):
            self.assertIn('"' + reason + '"', code)
        self.assertRegex(code, r"var blocked\b")
        refresh = code.split("function refreshButtons")[1].split("function setPending")[0]
        self.assertIn("blocked", refresh)
        for fn in ("requestSave", "showConfirm", "save"):
            m = re.search(r"function " + fn + r"\(.*?\n  \}\n", code, re.S)
            self.assertIsNotNone(m, fn)
            self.assertIn("blocked", m.group(0), fn)
        for key in ("file_blocked",):
            self.assertIn(key, block_keys(self.js, "TEXTS"))

    def test_load_disables_buttons_and_drops_stale_responses(self):
        code = strip_js_comments(self.js)
        m = re.search(r"function load\(\) \{(.*?)\n  \}\n", code, re.S)
        self.assertIsNotNone(m)
        body = m.group(1)
        self.assertLess(body.index("setPending(true)"), body.index("api("))
        self.assertIn("setPending(false)", body.split(".finally(")[1])
        self.assertIn("generation", body)
        self.assertRegex(body, r"then\(function \(results\) \{\s*if \(mine !== generation\) \{ return; \}")
        self.assertRegex(body, r"catch\(function \(\) \{\s*if \(mine !== generation\) \{ return; \}")

    def test_api_survives_a_body_read_failure(self):
        code = strip_js_comments(self.js)
        m = re.search(r"function api\(method, path, body\) \{(.*?)\n  \}\n", code, re.S)
        self.assertIsNotNone(m)
        wrapper = m.group(1)
        self.assertEqual(len(re.findall(r"status: 0", wrapper)), 2)  # red caida y cuerpo cortado
        self.assertRegex(wrapper, r"(?s)resp\.text\(\)\.then\(function \(raw\) \{.*?\}, function \(\) \{\s*return \{ status: 0, body: null \};")

    def test_confirmation_focus_is_not_on_the_destructive_button(self):
        code = strip_js_comments(self.js)
        m = re.search(r"function showConfirm\(\) \{(.*?)\n  \}", code, re.S)
        self.assertIsNotNone(m)
        self.assertIn('$("btn-cancel").focus()', m.group(1))
        self.assertNotIn('$("btn-confirm").focus()', code)

    def test_error_focus_goes_to_the_first_field_in_dom_order(self):
        code = strip_js_comments(self.js)
        m = re.search(r"function showProblems\(.*?\n  \}\n", code, re.S)
        self.assertIsNotNone(m)
        self.assertIn("fieldOrder()", m.group(0))
        self.assertNotIn("focusTarget === null", m.group(0))  # no el primero que llega: el primero del DOM
        o = re.search(r"function fieldOrder\(\) \{(.*?)\n  \}", code, re.S)
        self.assertIsNotNone(o)
        self.assertLess(o.group(1).index('"level"'), o.group(1).index('"plans_dir"'))
        self.assertLess(o.group(1).index('"plans_dir"'), o.group(1).index("roleOrder"))

    def test_hints_are_linked_to_their_fields(self):
        html, js = read_text("index.html"), strip_js_comments(self.js)
        for hint in ("hint-level", "hint-plans", "hint-aliases"):
            self.assertEqual(len(re.findall(r'\bid="' + hint + r'"', html)), 1, hint)
            self.assertIn('"' + hint + '"', js, hint)
        self.assertIn('aria-describedby="hint-level"', html)
        self.assertIn('aria-describedby="hint-plans"', html)

    def test_invalid_file_keeps_the_field_name_as_text(self):
        code = strip_js_comments(self.js)
        m = re.search(r"function problemLabel\(.*?\n  \}\n", code, re.S)
        self.assertIsNotNone(m)
        self.assertIn("TEXTS.aliases_legend", m.group(0))
        self.assertIn("return name", m.group(0))


# --- catalogos ---

class Catalogs(unittest.TestCase):
    """ERRORS tiene exactamente los codigos de ui_server.ERROR_CODES (42 hoy, no 44): ni uno mas ni uno menos.
    REASONS trae claves que el servidor en la practica nunca manda (la revision conto 15): estan por contrato (el
    catalogo cubre todo lo que ui_config PUEDE devolver, y varias claves sirven a campo, archivo y error a la vez),
    no son restos; se dejan a proposito."""

    @classmethod
    def setUpClass(cls):
        cls.js = read_text("app.js")

    def test_blocks_exist_and_have_no_duplicate_keys(self):
        for name in ("TEXTS", "ERRORS", "REASONS"):
            keys = block_keys(self.js, name)
            self.assertGreater(len(keys), 10, name)
            self.assertEqual(len(keys), len(set(keys)), name)
            self.assertEqual(len(keys), len(block_values(self.js, name)), name)

    def test_every_server_error_code_has_a_message(self):
        keys = set(block_keys(self.js, "ERRORS"))
        self.assertEqual(sorted(set(us.ERROR_CODES) - keys), [])
        self.assertEqual(sorted(keys - set(us.ERROR_CODES)), [])
        self.assertEqual(len(block_keys(self.js, "ERRORS")), len(set(us.ERROR_CODES)))
        self.assertEqual(len(set(us.ERROR_CODES)), 42)
        # los de T7 que usara T9 no se pueden olvidar
        for code in ("job_hung_busy", "panel_disabled", "busy", "job_timeout", "job_hung", "output_truncated",
                     "job_failed", "invalid_claude_dir", "invalid_project_dir", "invalid_path", "bad_kind", "bad_lang",
                     "bad_date", "bad_all", "bad_window"):
            self.assertIn(code, keys)
        values = dict(zip(block_keys(self.js, "ERRORS"), block_values(self.js, "ERRORS")))
        self.assertIn("reinicia el servidor", unescape(values["job_hung_busy"]))

    def test_every_config_error_reason_maps_to_a_known_code(self):
        self.assertEqual(sorted(us.CONFIG_ERROR_CODES), sorted(uc.ERROR_REASONS))
        keys = set(block_keys(self.js, "ERRORS"))
        for status_code in us.CONFIG_ERROR_CODES.values():
            self.assertIn(status_code[1], keys)

    def test_reasons_cover_everything_ui_config_can_return(self):
        keys = set(block_keys(self.js, "REASONS"))
        wanted = set(uc.ALIAS_REASONS) | set(uc.ALL_REASONS) | set(uc.READ_REASONS) | set(uc.ERROR_REASONS) | set(
            uc.TARGET_REASONS)
        wanted |= {"not_text", "bad_shape", "type_marker", "windows_reserved", "contains_role_name", "invalid"}
        self.assertEqual(sorted(wanted - keys), [])

    def test_unknown_reason_and_code_fall_back_to_a_fixed_text(self):
        keys = set(block_keys(self.js, "TEXTS"))
        for key in ("unknown_reason", "unknown_error", "network_error", "no_token", "conflict_text", "confirm_text",
                    "file_ausente", "file_valido", "file_invalido", "user_dir_warning", "level_hint"):
            self.assertIn(key, keys, key)
        self.assertRegex(self.js, r"function own\(obj, key\) \{ return Object\.prototype\.hasOwnProperty\.call\(obj, key\); \}")
        self.assertRegex(self.js, r"function reasonText\(")
        self.assertRegex(self.js, r"function errorText\(")
        for fn in ("reasonText", "errorText"):
            m = re.search(r"function " + fn + r"\(.*?\n  \}\n", self.js, re.S)
            self.assertIsNotNone(m, fn)
            self.assertIn("own(", m.group(0), fn)

    def test_catalog_values_are_ascii_escapes_with_spanish_accents(self):
        raw = read_text("app.js")
        self.assertIn("\\u00f3", raw)
        self.assertIn("\\u00e1", raw)
        raw.encode("ascii")
        # los textos ya resueltos llevan tildes reales y no quedan restos de un escape mal escrito
        self.assertIsNone(re.search(r"\\u(?![0-9a-fA-F]{4})", raw))
        self.assertIn("configuración", unescape(raw).lower())

    def test_static_text_ids_in_html_exist_in_texts(self):
        html = read_text("index.html")
        keys = set(block_keys(self.js, "TEXTS"))
        used = re.findall(r'data-t="([a-z_]+)"', html)
        self.assertGreater(len(used), 5)
        for key in used:
            self.assertIn(key, keys, key)
        ids = set(re.findall(r'\bid="([a-z-]+)"', html))
        for ident in re.findall(r'\$\("([a-z-]+)"\)', self.js):
            self.assertIn(ident, ids, ident)
        for target in re.findall(r'\bfor="([a-z-]+)"', html):
            self.assertIn(target, ids, target)


if __name__ == "__main__":
    unittest.main()
