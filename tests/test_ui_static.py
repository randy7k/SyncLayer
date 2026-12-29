"""Pruebas estaticas de la pagina de la UI local (Fase 7, T8): casos 37, 38, 39 y 41 del plan
docs/plans/2026-11-30-fase7-ui-local.md (seccion 3.10) y los controles de 3.4 (S7) y 3.8.

No hay motor de JavaScript en la biblioteca estandar: la pagina se vigila leyendo sus tres archivos. El servidor real se
levanta en 127.0.0.1, puerto 0, solo para comprobar que sirve esos bytes y la CSP exacta de S7; se cierra siempre. No se
toca ~/.claude ni se crea nada en el repositorio. Solo biblioteca estandar.
"""

import glob
import html
import http.client
import io
import json
import os
import re
import shutil
import subprocess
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
import ui_jobs as uj  # noqa: E402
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
    """El texto con los escapes de cuatro cifras (barra, u), de llaves (barra, u, llave) y de dos (barra, x) resueltos:
    app.js es ASCII y sus textos reales llevan tildes; un nombre escrito con escapes tampoco debe esconderse."""
    pattern = re.escape(chr(92)) + r"(?:u\{([0-9a-fA-F]{1,6})\}|u([0-9a-fA-F]{4})|x([0-9a-fA-F]{2}))"

    def one(m):
        cp = int(m.group(1) or m.group(2) or m.group(3), 16)
        return chr(cp) if cp <= 0x10FFFF else m.group(0)
    return re.sub(pattern, one, text)


def deobfuscate(text):
    """Escapes de JavaScript y entidades HTML (&#115; y &#x73;) resueltos: lo que el navegador acabaria viendo."""
    return html.unescape(unescape(text))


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
    """El texto con el contenido de las cadenas de comillas dobles y simples vaciado (conserva las comillas)."""
    pattern = r'"(?:[^"\\\n]|\\.)*"' + "|" + r"'(?:[^'\\\n]|\\.)*'"
    return re.sub(pattern, lambda m: m.group(0)[0] * 2, js)


HEADER_LINE = 'opts.headers["X-SyncLayer-Token"] = token;'
# La unica asignacion real de la variable: la lee del patron #t= (linea exacta, una sola vez).
ASSIGN_LINE = "if (m) { token = m[1]; }"


def token_problems(js):
    """Heuristica (defensa en profundidad, no una prueba de ausencia de fugas): el fragmento se lee con el patron #t=,
    se quita de la barra con una llamada real a history.replaceState (no en comentarios) y la variable token solo
    llega al encabezado: nunca a una concatenacion, plantilla, URL, cuerpo o texto. Admite alias como
    `var hash = location.hash;`; la unica asignacion de token es la linea exacta ASSIGN_LINE."""
    problems = []
    code = strip_js_comments(js)
    bare = strip_js_strings(code)
    if "location.hash" not in code:
        problems.append("no lee location.hash")
    if "#t=" not in code:
        problems.append("sin patron #t=")
    if not re.search(r"history\.replaceState\(", bare):  # con las cadenas vaciadas: dentro de una cadena no cuenta
        problems.append("sin replaceState real")
    if len(re.findall(r"\bvar token\b", code)) != 1:
        problems.append("var token no unica")
    if code.count(HEADER_LINE) != 1:
        problems.append("el encabezado no recibe token (la linea exacta no aparece una sola vez)")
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
    # Guardian del encabezado, sobre `code` (comentarios quitados, cadenas CONSERVADAS): la unica asignacion con
    # corchetes cuyo valor menciona el token es la linea exacta HEADER_LINE, y aparece una sola vez. Asi
    # `$("status")["textContent"] = token;`, `data["t"] = token;` u `opts.headers["X-Other"] = token;` se detectan.
    bracket = [l.strip() for l in code.split("\n") if re.search(r"\]\s*=(?!=)[^;]*\btoken\b", l)]
    if bracket != [HEADER_LINE]:
        problems.append("asignacion con corchetes del token distinta del encabezado: %r" % bracket)
    # Lista blanca: cada aparicion de la variable (con las cadenas vaciadas, y sin la linea exacta del encabezado) es una
    # de estas formas y nada mas: asignarle o compararla con la cadena vacia. Asi
    # encodeURIComponent(token), [token].join(""), f(token) o una asignacion a otra variable se detectan sin listarlas.
    if [l.strip() for l in code.split("\n")].count(ASSIGN_LINE) != 1:
        problems.append("la asignacion del token no es la linea exacta, una sola vez: " + ASSIGN_LINE)
    bare = strip_js_strings("\n".join(l for l in code.split("\n") if l.strip() not in (HEADER_LINE, ASSIGN_LINE)))
    allowed = (r'var token = ""', r'\btoken === ""', r'\btoken !== ""')
    for line in bare.split("\n"):
        rest = line
        for form in allowed:
            rest = re.sub(form, " ", rest)
        if re.search(r"\btoken\b", rest):
            problems.append("token fuera de las formas permitidas: " + line.strip())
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


def fn_body(code, name):
    """Texto de `function NAME(...) { ... }` (cierre con dos espacios de sangria) o cadena vacia."""
    m = re.search(r"function " + name + r"\(.*?\n  \}\n", code, re.S)
    return "" if m is None else m.group(0)


# --- verificadores de T8 que T9 amplia: cada uno devuelve la lista de problemas y tiene control de mutacion ---

def blocked_problems(js):
    """(a) el calculo de `blocked` de applyConfig: solo con archivo invalido y solo por un motivo estructural."""
    code = strip_js_comments(js)
    m = re.search(r'blocked = status === "invalido" && \(([^;]*)\);', code)
    if m is None:
        return ["el calculo de blocked no es `status === \"invalido\" && (...)`"]
    problems = []
    for needle in ('etag === "ilegible"', 'body.reason === "link"', 'body.reason === "not_file"',
                   'body.reason === "unreadable"'):
        if needle not in m.group(1):
            problems.append("blocked no mira " + needle)
    return problems


def generation_problems(js):
    """(b) load(): `generation += 1` antes de `var mine = generation`, y `.finally(` solo suelta el pendiente si la
    generacion sigue siendo la propia."""
    body = fn_body(strip_js_comments(js), "load")
    problems = []
    if not re.search(r"generation \+= 1;\s*var mine = generation;", body):
        problems.append("falta generation += 1 antes de var mine = generation")
    tail = body.split(".finally(")[1] if ".finally(" in body else ""
    if not re.search(r"if \(mine === generation\) \{ setPending\(false\); \}", tail):
        problems.append("el finally no compara mine === generation")
    return problems


def focus_problems(js):
    """(d) el foco va al primer campo con error en el orden del documento (bucle ascendente) y cada campo con error
    se describe con su mensaje (describe(field, true)) ademas de su pista (field.hint)."""
    code = strip_js_comments(js)
    problems = []
    body = fn_body(code, "showProblems")
    if "var order = fieldOrder();" not in body:
        problems.append("showProblems no usa fieldOrder()")
    if not re.search(r"for \(var i = 0; i < order\.length; i \+= 1\) \{", body):
        problems.append("el bucle de foco no es ascendente")
    if not re.search(r'candidate\.input\.getAttribute\("aria-invalid"\) === "true"\) \{\s*candidate\.input\.focus\(\);\s*break;',
                     body):
        problems.append("el foco no va al primer campo invalido con break")
    if "describe(field, true);" not in body:
        problems.append("showProblems no llama a describe(field, true)")
    if "describe(field, false);" not in fn_body(code, "clearProblems"):
        problems.append("clearProblems no llama a describe(field, false)")
    if "describe(fields[key], false)" not in fn_body(code, "buildForm"):
        problems.append("buildForm no describe los campos")
    desc = fn_body(code, "describe")
    if "ids.push(field.hint);" not in desc:
        problems.append("describe no suma field.hint")
    if "ids.push(field.error.id);" not in desc:
        problems.append("describe no suma el mensaje de error")
    return problems


def focus_state_problems(js, html_text):
    """(h) tras bloquear o guardar el foco no se pierde (va a #status, con tabindex=-1) y el estado del archivo
    dice file_blocked tras un bloqueo; (j) config_hardlink y config_target tambien bloquean."""
    code = strip_js_comments(js)
    problems = []
    if not re.search(r'<p id="status"[^>]*tabindex="-1"', html_text):
        problems.append("#status sin tabindex=-1")
    fail = fn_body(code, "handleFailure")
    branches = re.findall(r"if \(((?:code === \"[a-z_]+\"(?:\s*\|\|\s*)?)+)\) \{\n(.*?)\n    \}", fail, re.S)
    blocking = [b for b in branches if "config_link" in b[0]]
    if len(blocking) != 1:
        problems.append("handleFailure no tiene la rama de bloqueo")
    else:
        codes = sorted(re.findall(r'"([a-z_]+)"', blocking[0][0]))
        wanted = ["config_hardlink", "config_link", "config_not_file", "config_target", "config_unreadable"]
        if codes != wanted:
            problems.append("la rama de bloqueo cubre %r" % codes)
        for needle in ("blocked = true;", '$("file-state").textContent = TEXTS.file_blocked;', '$("status").focus();'):
            if needle not in blocking[0][1]:
                problems.append("la rama de bloqueo no tiene " + needle)
    if not re.search(r'setStatus\(TEXTS\.save_ok, "ok"\);\s*\$\("status"\)\.focus\(\);', fn_body(code, "save")):
        problems.append("tras guardar el foco no va a #status")
    for fn in ("save", "requestSave"):
        if not re.search(r'setStatus\(TEXTS\.file_blocked, "error"\);\s*\$\("status"\)\.focus\(\);', fn_body(code, fn)):
            problems.append(fn + " no mueve el foco tras bloquear")
    return problems


def label_problems(js):
    """(i) un problema del archivo se rotula con el nombre humano del campo, no con la clave."""
    body = fn_body(strip_js_comments(js), "problemLabel")
    problems = []
    if not re.search(r'name === "level"\) \{ return TEXTS\.level_label; \}', body):
        problems.append("level no usa TEXTS.level_label")
    if not re.search(r'name === "plans_dir"\) \{ return TEXTS\.plans_name; \}', body):
        problems.append("plans_dir no usa TEXTS.plans_name")
    if body.find("TEXTS.level_label") > body.find("own(fields"):
        problems.append("la clave se devuelve antes que su nombre humano")
    return problems


def reload_problems(js):
    """(k) sin token Recargar queda deshabilitado."""
    body = fn_body(strip_js_comments(js), "refreshButtons")
    if not re.search(r'\$\("btn-reload"\)\.disabled = pending \|\| token === "";', body):
        return ["Recargar no se deshabilita sin token"]
    return []


# --- T9: paneles de ensayo y de reporte ---

def job_problems(js, html_text):
    """Un solo trabajo a la vez: los dos botones y los controles del reporte se deshabilitan mientras corre uno; el
    estado ocupado se anuncia (aria-busy en la pagina, aria-live en el html) y se suelta siempre en finally."""
    code = strip_js_comments(js)
    problems = []
    if not re.search(r"^  var jobRunning = false;$", code, re.M):
        problems.append("falta var jobRunning")
    refresh = fn_body(code, "refreshJobs")
    for ident in ("btn-dryrun", "btn-report", "f-report-kind", "f-report-lang", "f-report-all", "f-report-since",
                  "f-report-until"):
        if not re.search(r'\$\("' + ident + r'"\)\.disabled = [^;]*\bjobRunning\b', refresh):
            problems.append("refreshJobs no deshabilita %s con jobRunning" % ident)
    run = fn_body(code, "runJob")
    guard = run.find("if (jobRunning) { return; }")
    start = run.find("setJobRunning(true")
    call = run.find("then(call)")
    if guard < 0 or not (guard < start < call):
        problems.append("runJob: guarda, setJobRunning(true) y la llamada fuera de orden")
    tail = run.split(".finally(")[1] if ".finally(" in run else ""
    if "setJobRunning(false" not in tail:
        problems.append("runJob no suelta jobRunning en finally")
    if "Promise.resolve().then(call).then(function (res) {" not in run:
        problems.append("runJob no envuelve call() en Promise.resolve().then(call)")
    if '"aria-busy"' not in fn_body(code, "setJobRunning"):
        problems.append("setJobRunning no marca aria-busy")
    for ident in ("dryrun-status", "report-status"):
        if not re.search(r'<p id="' + ident + r'"[^>]*role="status"[^>]*aria-live="polite"', html_text):
            problems.append(ident + " sin role=status y aria-live")
    for ident in ("dryrun-code", "report-code"):  # el significado del codigo llega a un lector de pantalla
        if not re.search(r'<p id="' + ident + r'"[^>]*role="status"', html_text):
            problems.append(ident + " sin role=status")
    return problems


def deadline_problems(js):
    """El plazo de la pagina (AbortController) es ESTRICTAMENTE mayor que la espera total del servidor (plazo de run_job
    mas JOB_MARGIN, leidos de ui_jobs y ui_server): si fuera igual, el reloj de la pagina (que arranca antes) ganaria
    siempre y un 504 job_hung nunca llegaria. Hoy 150 s el ensayo y 930 s el reporte (espera del servidor mas 10 s)."""
    code = strip_js_comments(js)
    problems = []
    if len(re.findall(r"new AbortController\(\)", code)) != 1:
        problems.append("falta un AbortController unico")
    for needle in ("opts.signal = controller.signal;", "controller.abort();", "clearTimeout(timer);"):
        if needle not in code:
            problems.append("falta " + needle)
    m = re.search(r"var LIMITS = \{ dryrun: ([0-9]+), report: ([0-9]+) \};", code)
    if m is None:
        problems.append("falta LIMITS")
    else:
        dry, rep = int(m.group(1)), int(m.group(2))
        if dry <= (uj.DRYRUN_TIMEOUT + us.JOB_MARGIN) * 1000:
            problems.append("el plazo del ensayo no supera estrictamente la espera del servidor")
        if rep <= (uj.REPORT_TIMEOUT + us.JOB_MARGIN) * 1000:
            problems.append("el plazo del reporte no supera estrictamente la espera del servidor")
    if 'api("POST", "/api/dryrun", {}, LIMITS.dryrun)' not in code:
        problems.append("el ensayo no usa su plazo")
    if not re.search(r'api\("POST", "/api/report", reportBody\(\), LIMITS\.report\)', code):
        problems.append("el reporte no usa su plazo")
    return problems


def api_timeout_problems(js):
    """El aborto del plazo: el bloque exacto de api() (condicion numerica, bandera timedOut y abort juntos, limitMs)."""
    body = fn_body(strip_js_comments(js), "api")
    block = ('if (typeof limitMs === "number") {' + chr(10) +
             '      timer = setTimeout(function () { timedOut = true; controller.abort(); }, limitMs);' + chr(10) +
             '    }')
    problems = []
    if body.count(block) != 1:
        problems.append("api: falta el bloque exacto del plazo")
    if body.count("aborted: timedOut") != 2:
        problems.append("api: aborted no sale de timedOut en las dos salidas")
    if "var timedOut = false;" not in body:
        problems.append("api: timedOut no parte de false")
    return problems


def output_problems(js, html_text):
    """Toda salida entra con textContent: cada <pre> del html se escribe solo por fillPre (textContent), y las
    escrituras a un elemento de id dinamico solo tocan propiedades de una lista cerrada."""
    code = strip_js_comments(js)
    problems = []
    pres = re.findall(r'<pre id="([a-z-]+)"', html_text)
    if len(pres) < 4:
        problems.append("faltan <pre>: %r" % pres)
    if not re.search(r"function fillPre\(id, text\) \{\s*\$\(id\)\.textContent = visibleEscapes\(text\);\s*\}", code):
        problems.append("fillPre no escribe con textContent tras visibleEscapes")
    views = re.search(r"var VIEWS = \{(.*?)\n  \};", code, re.S)
    for ident in pres:
        if views is None or '"' + ident + '"' not in views.group(1):
            problems.append("el <pre> %s no esta en VIEWS" % ident)
        if len(re.findall(r'"' + ident + r'"', code)) != 1:
            problems.append("el <pre> %s se nombra fuera de VIEWS" % ident)
    shown = fn_body(code, "showJobResult")
    if "fillPre(view.out, " not in shown or "fillPre(view.err, " not in shown:
        problems.append("la salida no pasa por fillPre")
    for prop in re.findall(r"\$\((?!\")[^)]*\)\.(\w+)\s*=(?!=)", code):
        if prop not in ("textContent", "className", "hidden", "disabled"):
            problems.append("propiedad no permitida en un elemento dinamico: " + prop)
    for forbidden in ("innerText", ".append(", ".prepend(", ".replaceChildren(", "createTextNode"):
        if forbidden in code:
            problems.append("construccion prohibida: " + forbidden)
    return problems


def report_body_problems(js):
    """El cuerpo de /api/report: solo las claves cerradas del servidor; las vacias se omiten; con `all` no hay fechas."""
    code = strip_js_comments(js)
    body = fn_body(code, "reportBody")
    problems = []
    if not re.search(r"var body = \{\};", body):
        problems.append("el cuerpo no parte de {}")
    keys = set(re.findall(r"\bbody\.([a-z_]+)\s*=", body))
    if keys != set(us.API_ROUTES["/api/report"][1]):
        problems.append("claves del cuerpo: %r" % sorted(keys))
    for key in ("since", "until"):
        if not re.search(r'if \(' + key + r' !== ""\) \{ body\.' + key + r' = ' + key + r'; \}', body):
            problems.append(key + " vacia no se omite")
    if not re.search(r"if \(\$\(\"f-report-all\"\)\.checked\) \{\s*body\.all = true;\s*\} else \{", body):
        problems.append("con todo el historial no se excluyen las fechas")
    if re.search(r"\bbody\.all = false", body):
        problems.append("all falso se envia")
    if 'body.lang = $("f-report-lang").value === "en" ? "en" : "es";' not in body:
        problems.append("lang no es un ?: cerrado a en o es")
    return problems


def date_rule_problems(js):
    """Las fechas del reporte se validan con la misma regla que el servidor: AAAA-MM-DD estricto y fecha real."""
    code = strip_js_comments(js)
    body = fn_body(code, "validDate")
    problems = []
    server = uj._DATE_RE.pattern  # ^[0-9]{4}-[0-9]{2}-[0-9]{2}\Z
    page = r"^([0-9]{4})-([0-9]{2})-([0-9]{2})$"
    if server.replace(chr(92) + "Z", "$") != "^[0-9]{4}-[0-9]{2}-[0-9]{2}$":
        problems.append("la regla del servidor cambio")
    if "/" + page + "/" not in body:
        problems.append("la regla de la pagina no es la del servidor")
    for needle in ("if (y < 1) { return false; }", "setUTCFullYear(y, mo - 1, d)", "getUTCFullYear() === y",
                   "getUTCMonth() === mo - 1", "getUTCDate() === d"):
        if needle not in body:
            problems.append("validDate: falta " + needle)
    return problems


# --- T9, revision: cada verificador es ANCLADO (linea o bloque exacto) y tiene su control de mutacion en las pruebas ---

REFRESH_BUTTONS_LINES = (
    '$("btn-validate").disabled = pending || jobRunning || !loaded;',
    '$("btn-save").disabled = pending || jobRunning || !loaded || blocked;',
    '$("btn-confirm").disabled = pending || jobRunning;',
)
REFRESH_JOBS_LINES = (
    'var dry = panelState("dryrun");',
    'var rep = panelState(reportPanelKey());',
    'var reportAny = panelState("report_global").enabled || project.enabled;',
    '$("btn-dryrun").disabled = jobRunning || pending || !dry.enabled;',
    '$("btn-report").disabled = jobRunning || !rep.enabled;',
    '$("f-report-kind").disabled = jobRunning || !reportAny;',
    '$("f-report-lang").disabled = jobRunning || !rep.enabled;',
    '$("f-report-all").disabled = jobRunning || !rep.enabled;',
    '$("f-report-since").disabled = jobRunning || !rep.enabled || all;',
    '$("f-report-until").disabled = jobRunning || !rep.enabled || all;',
)
SHOW_OFF_STATEMENTS = (
    'showOff("dryrun-off", state !== null && !dry.enabled ? fmt(TEXTS.panel_off, panelReasonText(dry.reason)) : "");',
    'showOff("report-off", state !== null && !rep.enabled ? fmt(TEXTS.panel_off, panelReasonText(rep.reason)) : "");',
    'showOff("report-project-off", state !== null && panelState("report_global").enabled && !project.enabled ?\n'
    '      fmt(TEXTS.report_project_off, panelReasonText(project.reason)) : "");',
)


def button_state_problems(js):
    """(B1, B2, D1) la expresion COMPLETA de `disabled` de cada boton y control, y las tres condiciones de showOff."""
    code = strip_js_comments(js)
    problems = []
    for fn, lines in (("refreshButtons", REFRESH_BUTTONS_LINES), ("refreshJobs", REFRESH_JOBS_LINES + SHOW_OFF_STATEMENTS)):
        body = fn_body(code, fn)
        for line in lines:
            if body.count(line) != 1:
                problems.append("%s: falta o se repite %s" % (fn, line))
    if "refreshButtons();" not in fn_body(code, "setJobRunning"):
        problems.append("setJobRunning no refresca tambien Validar, Guardar y Confirmar")
    return problems


def valid_date_anchor_problems(js):
    """(B4) validDate sin ningun `return true`: la ultima palabra la tiene la comparacion de calendario."""
    body = fn_body(strip_js_comments(js), "validDate")
    problems = []
    if "return true" in body:
        problems.append("validDate: hay un return true")
    for needle in ("if (m === null) { return false; }", "if (y < 1) { return false; }"):
        if needle not in body:
            problems.append("validDate: falta " + needle)
    last = "return dt.getUTCFullYear() === y && dt.getUTCMonth() === mo - 1 && dt.getUTCDate() === d;\n  }\n"
    if not body.endswith(last):
        problems.append("validDate no termina en la comparacion de calendario")
    return problems


def focus_return_problems(js):
    """(B5, C1) el foco vuelve al boton solo si sigue en el boton, en el cuerpo o dentro del panel."""
    code = strip_js_comments(js)
    problems = []
    tail = ("var keepFocus = focusIsFree(view);\n      setJobRunning(false, view.panel);\n"
            "      if (keepFocus) { $(view.button).focus(); }")
    if fn_body(code, "runJob").count(tail) != 1:
        problems.append("runJob: el foco no vuelve solo si focusIsFree")
    free = ("return active === null || active === document.body || active === $(view.button) ||\n"
            "      $(view.panel).contains(active);")
    if free not in fn_body(code, "focusIsFree"):
        problems.append("focusIsFree: condicion distinta de la acordada")
    if "var active = document.activeElement;" not in fn_body(code, "focusIsFree"):
        problems.append("focusIsFree no lee document.activeElement")
    if code.count("$(view.button).focus();") != 1:
        problems.append("el foco del boton se mueve en mas de un sitio")
    return problems


def exit_text_problems(js):
    """(B6) un codigo o un motivo sin significado documentado muestra el numero o el texto fijo, nunca inventa ni eco."""
    code = strip_js_comments(js)
    problems = []
    exit_body = fn_body(code, "exitText")
    for needle in ('if (code === null) { return fmt(TEXTS.exit_unknown, "?"); }',
                   'if (own(TEXTS, key)) { return fmt(TEXTS.exit_line, code) + " " + TEXTS[key]; }'):
        if needle not in exit_body:
            problems.append("exitText: falta " + needle)
    if not exit_body.endswith("return fmt(TEXTS.exit_unknown, code);\n  }\n"):
        problems.append("exitText no termina en return fmt(TEXTS.exit_unknown, code)")
    reason_body = fn_body(code, "panelReasonText")
    lookup = 'if (typeof reason === "string" && own(PANEL_REASONS, reason)) { return TEXTS[PANEL_REASONS[reason]]; }'
    if lookup not in reason_body:
        problems.append("panelReasonText: falta la busqueda cerrada")
    if not reason_body.endswith("return TEXTS.panel_reason_unknown;\n  }\n"):
        problems.append("panelReasonText no termina en return TEXTS.panel_reason_unknown")
    if "String(reason)" in reason_body:
        problems.append("panelReasonText devuelve el motivo crudo")
    return problems


def load_problems(js):
    """(B7, C3, C4) buildReportForm() se llama en load() y en init(); un fallo de /api/state deja state en null."""
    code = strip_js_comments(js)
    problems = []
    body = fn_body(code, "load")
    if "buildForm(state);\n      buildReportForm();" not in body:
        problems.append("load no llama a buildReportForm() tras buildForm(state)")
    if not re.search(r"if \(!isOk\(st\)\) \{\s*state = null;\s*buildReportForm\(\);\s*loaded = false;\s*blocked = false;\s*"
                     r"refreshButtons\(\);", body):
        problems.append("un fallo de /api/state no deja state = null y los botones refrescados")
    if "buildReportForm();\n    refreshButtons();" not in fn_body(code, "init"):
        problems.append("init no construye el formulario del reporte antes de refrescar")
    return problems


def window_problems(js):
    """(C5) since > until se rechaza en la pagina, con el texto fijo bad_window y sin lanzar la peticion."""
    body = fn_body(strip_js_comments(js), "startReport")
    problems = []
    cond = 'if (sinceValue !== "" && untilValue !== "" && sinceValue > untilValue) {'
    if cond not in body:
        problems.append("startReport: falta la condicion since > until")
    elif not (body.index("validDate(") < body.index(cond) < body.index("runJob(")):
        problems.append("startReport: since > until fuera de orden")
    else:
        branch = body[body.index(cond):body.index("runJob(")]
        for needle in ("ERRORS.bad_window", "return;", 'setAttribute("aria-invalid", "true")'):
            if needle not in branch:
                problems.append("la rama de since > until no tiene " + needle)
    return problems


def stale_problems(js, html_text):
    """(D1) tras guardar con exito, la salida del ensayo se marca como anterior al guardado; la intro no la presenta
    como la comprobacion definitiva de lo guardado; empezar otro trabajo o limpiar la vista quita la marca."""
    code = strip_js_comments(js)
    problems = []
    stale = '$(VIEWS.dryrun.stale).hidden = $(VIEWS.dryrun.status).textContent === "";'
    if stale not in fn_body(code, "markDryrunStale"):
        problems.append("markDryrunStale: condicion distinta de la acordada")
    save = fn_body(code, "save")
    if not re.search(r'TEXTS\.file_valido;\s*markDryrunStale\(\);\s*setStatus\(TEXTS\.save_ok, "ok"\);', save):
        problems.append("save no marca el ensayo como anterior antes del mensaje de exito")
    if code.count("markDryrunStale();") != 1:
        problems.append("markDryrunStale se llama fuera del guardado con exito")
    if "if (view.stale) { $(view.stale).hidden = true; }" not in fn_body(code, "clearView"):
        problems.append("clearView no quita la marca")
    if not re.search(r'<p id="dryrun-stale"[^>]*data-t="dryrun_stale"[^>]*hidden>', html_text):
        problems.append("falta <p id=dryrun-stale> oculto")
    if 'stale: "dryrun-stale"' not in code:
        problems.append("VIEWS.dryrun no trae stale")
    texts = dict(zip(block_keys(js, "TEXTS"), block_values(js, "TEXTS")))
    intro = unescape(texts.get("dryrun_intro", ""))
    if "después de guardar" not in intro or "Es la comprobación definitiva" in intro:
        problems.append("dryrun_intro presenta cualquier resultado como la comprobacion definitiva")
    if "anterior al guardado" not in unescape(texts.get("dryrun_stale", "")):
        problems.append("dryrun_stale no dice «anterior al guardado»")
    return problems


def fill_pre_problems(js):
    """(D2) fillPre pasa el texto por visibleEscapes: bidi, NUL y C0/C1 (salvo salto de linea, retorno y tabulador)."""
    code = strip_js_comments(js)
    problems = []
    if "$(id).textContent = visibleEscapes(text);" not in fn_body(code, "fillPre"):
        problems.append("fillPre no usa visibleEscapes")
    bs = chr(92)
    m = re.search(r"^  var UNSAFE_CHARS = /\[(.*)\]/g;$", code, re.M)
    if m is None:
        return problems + ["falta UNSAFE_CHARS"]
    for item in ("u0000-" + bs + "u0008", "u000b", "u000c", "u000e-" + bs + "u001f", "u007f-" + bs + "u009f", "u061c",
                 "u200e", "u200f", "u202a-" + bs + "u202e", "u2066-" + bs + "u2069"):
        if bs + item not in m.group(1):
            problems.append("UNSAFE_CHARS no cubre " + item)
    for kept in ("u0009", "u000a", "u000d"):
        if bs + kept in m.group(1):
            problems.append("UNSAFE_CHARS escapa " + kept)
    if '"<U+" + ("0000" + ch.charCodeAt(0).toString(16).toUpperCase()).slice(-4) + ">"' not in fn_body(code, "visibleEscapes"):
        problems.append("visibleEscapes: la forma del escape no es <U+XXXX>")
    return problems


# Motor de JavaScript solo si existe (la biblioteca estandar no trae uno): las funciones puras se ejecutan aisladas.
NODE = shutil.which("node")


def run_node(functions, expr, cases):
    """Evalua `expr` (con `x` ligado a cada caso) tras definir `functions`; devuelve la lista de resultados."""
    script = ('"use strict";\n' + functions + "\nvar cases = JSON.parse(process.argv[process.argv.length - 1]);\n"
              "process.stdout.write(JSON.stringify(cases.map(function (x) { return " + expr + "; })));\n")
    out = subprocess.run([NODE, "-e", script, json.dumps(cases)], capture_output=True, timeout=30)
    if out.returncode != 0:
        raise AssertionError("node fallo: " + out.stderr.decode("utf-8", "replace")[:500])
    return json.loads(out.stdout.decode("utf-8"))


def escape_source(js):
    """Texto de UNSAFE_CHARS y visibleEscapes, listo para run_node."""
    code = strip_js_comments(js)
    m = re.search(r"^  var UNSAFE_CHARS = .*;$", code, re.M)
    return (m.group(0) if m else "") + "\n" + fn_body(code, "visibleEscapes")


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
    ("setAttribute formaction/xlink", r"setAttribute\(\s*[\"'](formaction|xlink)", "el.setAttribute('formaction', u);"),
    ("xlink:href", r"xlink\s*:\s*href", "<use xlink:href=\"#a\">"),
    ("corchetes on...", r"\[\s*[\"']on[a-z]+[\"']\s*\]\s*=(?!=)", "el[\"onclick\"] = f;"),
    ("corchetes href/src/action", r"\[\s*[\"'](href|src|action|formaction)[\"']\s*\]\s*=(?!=)", "a['href'] = u;"),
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
                text = deobfuscate(f.read().decode("utf-8"))  # escapes y entidades tampoco esconden un nombre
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

    def test_mutation_braced_escape_and_html_entities_are_found_after_deobfuscating(self):
        # (e) la forma con llaves del escape de JavaScript y las entidades HTML numericas (decimal y hexadecimal)
        # tampoco esconden un nombre, ni en app.js ni en index.html.
        bs = chr(92)
        for name in all_names():
            first = ord(name[0])
            forms = (bs + "u{%x}" % first + name[1:], "&#%d;" % first + name[1:], "&#x%x;" % first + name[1:],
                     "&#X%X;" % first + name[1:])
            for escaped in forms:
                self.assertEqual(name_hits(escaped, [name]), [], escaped)  # a simple vista no esta
                for fname in ("app.js", "index.html"):
                    mutated = read_text(fname) + "\n" + escaped + "\n"
                    self.assertEqual(name_hits(deobfuscate(mutated), [name]), [name], (fname, escaped))
                    self.assertEqual(word_hits(deobfuscate("x " + escaped + " y"), [name]), [name], escaped)
                    self.assertEqual(name_hits(read_text(fname), [name]), [], fname)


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
                    js + "\nfunction setToken(value) { return value; }\n",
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
            js + "\nfunction setToken(value) { token = value; }\n",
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
        m = re.search(r"function api\(method, path, body, limitMs\) \{(.*?)\n  \}\n", self.js, re.S)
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
        roles = r"\broles?\b|info\.roles"  # el rol suelto, los roles o la lista del estado
        lines = [l for l in code.split("\n") if re.search(pattern, l)]
        self.assertGreaterEqual(len(lines), 3)
        for line in lines:
            self.assertIsNone(re.search(roles, line), line)
        for sample in ('input.id = "f-alias-" + role;', 'input.id = "f-alias-" + info.roles[i];',
                       'label.htmlFor = "f-" + roles[i];', 'err.id = "e-" + roles;'):
            self.assertIsNotNone(re.search(pattern, sample), sample)
            self.assertIsNotNone(re.search(roles, sample), sample)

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
        m = re.search(r"function api\(method, path, body, limitMs\) \{(.*?)\n  \}\n", code, re.S)
        self.assertIsNotNone(m)
        wrapper = m.group(1)
        self.assertEqual(len(re.findall(r"status: 0", wrapper)), 2)  # red caida y cuerpo cortado
        self.assertRegex(wrapper, r"(?s)resp\.text\(\)\.then\(function \(raw\) \{.*?\}, function \(\) \{\s*done\(\);\s*return \{ status: 0, body: null, aborted: timedOut \};")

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


def report_project_problems(js):
    """La opcion de proyecto del reporte solo se agrega si el servidor dice que el panel esta habilitado."""
    body = fn_body(strip_js_comments(js), "buildReportForm")
    problems = []
    if not re.search(r'if \(panelState\("report_project"\)\.enabled\) \{', body):
        problems.append("la opcion de proyecto no depende de panelState")
    if 'option.value = "project";' not in body or body.count('"project"') != 1:
        problems.append("la opcion de proyecto no es unica")
    if 'option.value = "global";' not in body:
        problems.append("falta la opcion global")
    return problems


def mutate(js, old, new):
    """Copia en memoria de app.js con `old` cambiado por `new`; `old` tiene que existir (una mutacion real)."""
    if old not in js:
        raise AssertionError("la mutacion no encuentra su ancla: %r" % old)
    return js.replace(old, new, 1)


def readme_exit_codes():
    """Codigos de la tabla de salida del instalador en README.md (columnas Codigo, Significado, Se escribio algo)."""
    with open(os.path.join(ROOT, "README.md"), "rb") as f:
        text = f.read().decode("utf-8").replace("\r\n", "\n")
    m = re.search(r"\| Código \| Significado \| ¿Se escribió algo\? \|\n\|[-| ]+\|\n((?:\| [0-9] \|[^\n]*\n)+)", text)
    return None if m is None else sorted(int(c) for c in re.findall(r"^\| ([0-9]) \|", m.group(1), re.M))


def readme_report_exit_codes():
    """Codigos de la tabla «Códigos de salida» del reporte de uso en README.md (columnas Código y Significado)."""
    with open(os.path.join(ROOT, "README.md"), "rb") as f:
        text = f.read().decode("utf-8").replace("\r\n", "\n")
    m = re.search(r"\*\*Códigos de salida\*\*\n\n\| Código \| Significado \|\n\|[-| ]+\|\n"
                  r"((?:\| [0-9] \|[^\n]*\n)+)", text)
    return None if m is None else sorted(int(c) for c in re.findall(r"^\| ([0-9]) \|", m.group(1), re.M))


# --- caso 40 y paneles de T9 ---

class Panels(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.js = read_text("app.js")
        cls.html = read_text("index.html")

    def test_case40_every_server_route_is_used_and_every_used_route_exists(self):
        # Coherencia inversa: el conjunto de (metodo, ruta) de app.js es EXACTAMENTE la tabla del servidor.
        calls = re.findall(r'\bapi\(\s*"([A-Z]+)"\s*,\s*"(/api/[^"]*)"', self.js)
        used = sorted(set((method, path) for method, path in calls))
        table = sorted((method, path) for path, (method, _keys) in us.API_ROUTES.items())
        self.assertEqual(used, table)
        for path in re.findall(r'"(/api[^"]*)"', self.js):
            self.assertIn(path, us.API_ROUTES)
        # control de mutacion: una ruta de mas, una de menos o un metodo cambiado rompen la igualdad
        for old, new in (('"/api/dryrun"', '"/api/dryrun2"'), ('"/api/report"', '"/api/state"'),
                         ('api("POST", "/api/dryrun"', 'api("GET", "/api/dryrun"')):
            mutated = mutate(self.js, old, new)
            got = sorted(set(re.findall(r'\bapi\(\s*"([A-Z]+)"\s*,\s*"(/api/[^"]*)"', mutated)))
            self.assertNotEqual(got, table, old)

    def test_dryrun_body_is_the_empty_object(self):
        calls = re.findall(r'\bapi\("POST", "/api/dryrun", ([^,]*),', self.js)
        self.assertEqual(calls, ["{}"])
        self.assertEqual(us.API_ROUTES["/api/dryrun"][1], frozenset())
        mutated = mutate(self.js, 'api("POST", "/api/dryrun", {}', 'api("POST", "/api/dryrun", { target: "x" }')
        self.assertNotEqual(re.findall(r'\bapi\("POST", "/api/dryrun", ([^,]*),', mutated), ["{}"])

    def test_report_body_has_only_the_closed_keys_and_omits_the_empty_ones(self):
        self.assertEqual(report_body_problems(self.js), [])
        mutations = (
            mutate(self.js, "body.lang = ", "body.target = $(\"f-report-lang\").value; body.lang = "),
            mutate(self.js, "if (since !== \"\") { body.since = since; }", "body.since = since;"),
            mutate(self.js, "if (until !== \"\") { body.until = until; }", "body.until = until;"),
            mutate(self.js, "body.all = true;", "body.all = false;"),
            mutate(self.js, "var body = {};", "var body = { all: false };"),
        )
        for mutated in mutations:
            self.assertNotEqual(report_body_problems(mutated), [], mutated[-60:])

    def test_dates_use_the_server_rule(self):
        self.assertEqual(date_rule_problems(self.js), [])
        self.assertEqual(uj._DATE_RE.pattern, "^[0-9]{4}-[0-9]{2}-[0-9]{2}" + chr(92) + "Z")
        for old, new in (("([0-9]{2})$/", "([0-9]{2})/"),
                         ("if (y < 1) { return false; }", ""), ("getUTCDate() === d", "true"),
                         ("([0-9]{2})-([0-9]{2})$", "([0-9]{1,2})-([0-9]{2})$")):
            self.assertNotEqual(date_rule_problems(mutate(self.js, old, new)), [], old)
        # (B4) ningun `return true` antes de la comparacion final: el verificador ANCLADO falla con el mutante
        self.assertEqual(valid_date_anchor_problems(self.js), [])
        anchor = "if (m === null) { return false; }"
        for new in (anchor + chr(10) + "    return true;", anchor + " return true;"):
            self.assertNotEqual(valid_date_anchor_problems(mutate(self.js, anchor, new)), [], new)
        self.assertNotEqual(valid_date_anchor_problems(mutate(self.js, "if (y < 1) { return false; }", "")), [])

    def test_every_output_goes_through_textcontent(self):
        self.assertEqual(output_problems(self.js, self.html), [])
        for old, new in (("$(id).textContent = text;", "$(id).innerText = text;"),
                         ("$(id).textContent = text;", "$(id).value = text;"),
                         ("fillPre(view.out, typeof body.stdout", "fillOut(view.out, typeof body.stdout"),
                         ("$(view.status).className", "$(view.status).title")):
            self.assertNotEqual(output_problems(mutate(self.js, old, new), self.html), [], new)
        self.assertNotEqual(output_problems(self.js + '\n$(view.out).append(x);\n', self.html), [])
        # un <pre> nuevo que la pagina no conoce tambien se detecta
        extra = self.html.replace("</main>", '<pre id="otra-salida"></pre></main>')
        self.assertNotEqual(output_problems(self.js, extra), [])
        # y el reporte (texto que puede traer lo que elige un modelo) nunca entra como HTML
        self.assertEqual(forbidden_hits(self.js), [])

    def test_page_deadlines_and_abort_controller(self):
        self.assertEqual(deadline_problems(self.js), [])
        self.assertEqual(api_timeout_problems(self.js), [])
        # el plazo es el del servidor mas 10 s, estrictamente mayor que su espera (120 + 20 s y 900 + 20 s)
        self.assertIn("dryrun: %d" % ((uj.DRYRUN_TIMEOUT + us.JOB_MARGIN + 10) * 1000), self.js)
        self.assertIn("report: %d" % ((uj.REPORT_TIMEOUT + us.JOB_MARGIN + 10) * 1000), self.js)
        for old, new in (("dryrun: 150000", "dryrun: 140000"), ("report: 930000", "report: 920000"),  # igual a la espera
                         ("dryrun: 150000", "dryrun: 100000"), ("report: 930000", "report: 900000"),
                         ("controller.abort();", ""), ("opts.signal = controller.signal;", ""),
                         ("LIMITS.report)", "undefined)"), ("clearTimeout(timer);", "")):
            self.assertNotEqual(deadline_problems(mutate(self.js, old, new)), [], old)
        # (B3) el bloque del plazo: condicion, bandera y abort, y el uso de limitMs
        for old, new in (('if (typeof limitMs === "number") {', "if (false) {"),
                         ("timedOut = true; controller.abort();", "controller.abort();"),
                         ("timedOut = true; controller.abort();", "timedOut = true;"),
                         ("}, limitMs);", "}, 0);"),
                         ("var timedOut = false;", "var timedOut = true;"),
                         ("aborted: timedOut };\n      });", "aborted: false };\n      });")):
            self.assertNotEqual(api_timeout_problems(mutate(self.js, old, new)), [], new)

    def test_buttons_are_disabled_while_a_job_runs(self):
        self.assertEqual(job_problems(self.js, self.html), [])
        mutations = (
            mutate(self.js, "if (jobRunning) { return; }", ""),
            mutate(self.js, '$("btn-dryrun").disabled = jobRunning || pending || !dry.enabled;',
                   '$("btn-dryrun").disabled = pending || !dry.enabled;'),
            mutate(self.js, '$("f-report-kind").disabled = jobRunning || !reportAny;',
                   '$("f-report-kind").disabled = false;'),
            mutate(self.js, "setJobRunning(false, view.panel);", ""),
            mutate(self.js, '"aria-busy"', '"aria-label"'),
        )
        for mutated in mutations:
            self.assertNotEqual(job_problems(mutated, self.html), [], mutated[-60:])
        self.assertNotEqual(job_problems(self.js, self.html.replace('aria-live="polite"', "")), [])

    def test_panel_state_comes_from_the_state_and_reasons_are_the_server_texts(self):
        code = strip_js_comments(self.js)
        for key in us.API_PANEL_KEYS:
            self.assertIn('"' + key + '"', code, key)
        self.assertIn("state.panels", code)
        self.assertIn("panelState(", code)
        reasons = block_of(self.js, "PANEL_REASONS")
        self.assertIsNotNone(reasons)
        for message in (us.MSG_NO_POWERSHELL, us.MSG_NO_CLAUDE_DIR, us.MSG_NO_PROJECT_DIR):
            self.assertIn('"' + message + '": "', reasons, message)
        keys = set(block_keys(self.js, "TEXTS"))
        for target in re.findall(r': "(panel_reason_[a-z_]+)"', reasons):
            self.assertIn(target, keys)
        self.assertEqual(len(re.findall(r': "panel_reason_[a-z_]+"', reasons)), 3)
        self.assertIn("panel_reason_unknown", keys)
        # panel_disabled muestra su motivo; el boton queda deshabilitado con el motivo visible
        self.assertRegex(code, r'errorCode\(res\) === "panel_disabled"')
        self.assertRegex(code, r"panelReasonText\(res\.body\.reason\)")
        self.assertIn('id="dryrun-off"', self.html)
        self.assertIn('id="report-off"', self.html)
        self.assertIn("fmt(TEXTS.panel_off, ", code)

    def test_report_project_only_when_the_panel_is_enabled(self):
        code = strip_js_comments(self.js)
        body = fn_body(code, "buildReportForm")
        self.assertRegex(body, r'if \(panelState\("report_project"\)\.enabled\) \{')
        self.assertIn('option.value = "project"', body)
        self.assertEqual(body.count('"project"'), 1)  # no hay otro camino que agregue la opcion
        self.assertEqual(self.html.count('value="project"'), 0)
        self.assertIn('option.value = "global"', body)
        self.assertEqual(report_project_problems(self.js), [])
        mutated = mutate(self.js, 'if (panelState("report_project").enabled) {', "if (true) {")
        self.assertNotEqual(report_project_problems(mutated), [])
        self.assertNotEqual(report_project_problems(mutate(self.js, 'option.value = "project";', 'option.value = "x";')), [])

    def test_exit_codes_have_the_documented_meanings_only(self):
        keys = block_keys(self.js, "TEXTS")
        dry = sorted(int(k[len("dryrun_exit_"):]) for k in keys if k.startswith("dryrun_exit_"))
        self.assertEqual(dry, readme_exit_codes())  # los de README, ni uno mas
        self.assertEqual(dry, [0, 1, 2, 3, 4])
        rep = sorted(int(k[len("report_exit_"):]) for k in keys if k.startswith("report_exit_"))
        self.assertEqual(rep, readme_report_exit_codes())  # los de la tabla de README, ni uno mas
        self.assertTrue({0, 1, 2, 3} <= set(rep))
        values = dict(zip(keys, block_values(self.js, "TEXTS")))
        self.assertIn("-Force", unescape(values["dryrun_exit_3"]))
        self.assertIn("manifiesto", unescape(values["dryrun_exit_2"]))
        # un codigo desconocido solo muestra el numero
        unknown = unescape(values["exit_unknown"])
        self.assertIn("%s", unknown)
        self.assertIn("Código", unknown)
        code = strip_js_comments(self.js)
        body = fn_body(code, "exitText")
        self.assertIn("own(TEXTS, key)", body)
        self.assertIn("TEXTS.exit_unknown", body)

    def test_states_busy_hung_timeout_truncated_cut_and_bad_parameters_have_fixed_texts(self):
        errors = dict(zip(block_keys(self.js, "ERRORS"), block_values(self.js, "ERRORS")))
        self.assertIn("otro trabajo en curso", unescape(errors["busy"]))
        self.assertIn("reinicia el servidor", unescape(errors["job_hung_busy"]))
        for code in ("job_timeout", "job_hung", "output_truncated", "bad_kind", "bad_lang", "bad_date", "bad_all",
                     "bad_window", "job_failed", "panel_disabled"):
            self.assertIn(code, errors)
        texts = dict(zip(block_keys(self.js, "TEXTS"), block_values(self.js, "TEXTS")))
        self.assertIn("recortada", unescape(texts["cut_warning"]).lower())
        self.assertIn("minutos", unescape(texts["report_all_warning"]))
        self.assertIn("page_timeout", texts)
        timeout_text = unescape(texts["page_timeout"])
        self.assertIn("puede seguir trabajando", timeout_text)
        self.assertIn("reinicia el servidor", timeout_text)
        code = strip_js_comments(self.js)
        # cut verdadero muestra el aviso; solo cuando cut es exactamente true
        self.assertRegex(code, r"\$\(view\.cut\)\.hidden = body\.cut !== true;")
        # el fallo de red y el plazo de la pagina se distinguen
        self.assertRegex(fn_body(code, "failureText"), r"res\.aborted === true \? TEXTS\.page_timeout : TEXTS\.network_error")

    def test_all_history_warning_and_date_exclusion(self):
        code = strip_js_comments(self.js)
        self.assertIn('id="report-all-warning"', self.html)
        self.assertRegex(self.html, r'<p id="report-all-warning"[^>]*role="alert"[^>]*hidden>')
        self.assertRegex(code, r'\$\("report-all-warning"\)\.hidden = !\$\("f-report-all"\)\.checked;')
        self.assertRegex(code, r'\$\("f-report-since"\)\.disabled = jobRunning \|\| !rep\.enabled \|\| all;')
        self.assertRegex(code, r'\$\("f-report-until"\)\.disabled = jobRunning \|\| !rep\.enabled \|\| all;')
        self.assertIn('data-t="report_all_warning"', self.html)

    def test_report_dates_are_validated_before_the_request(self):
        code = strip_js_comments(self.js)
        body = fn_body(code, "startReport")
        self.assertRegex(body, r"if \(!all\) \{")
        self.assertIn("validDate(", body)
        self.assertLess(body.index("validDate("), body.index("runJob("))
        self.assertIn("ERRORS.bad_date", body)
        self.assertIn('"aria-invalid"', body)

    def test_new_texts_have_no_promise_and_ids_exist(self):
        keys = set(block_keys(self.js, "TEXTS"))
        for key in re.findall(r'data-t="([a-z_0-9]+)"', self.html):
            self.assertIn(key, keys, key)
        ids = set(re.findall(r'\bid="([a-z-]+)"', self.html))
        for ident in re.findall(r'"((?:dryrun|report)-[a-z]+)"', strip_js_comments(self.js)):
            self.assertIn(ident, ids, ident)
        for ident in re.findall(r'\$\("([a-z-]+)"\)', self.js):
            self.assertIn(ident, ids, ident)


class T8Scope(unittest.TestCase):
    """Los Minor abiertos de T8 que T9 cierra: cada verificador pasa sobre el archivo real y falla con su mutacion."""

    @classmethod
    def setUpClass(cls):
        cls.js = read_text("app.js")
        cls.html = read_text("index.html")

    def test_blocked_calculation_is_anchored(self):
        self.assertEqual(blocked_problems(self.js), [])
        for old, new in (('blocked = status === "invalido" && (', "blocked = false && ("),
                         ('blocked = status === "invalido" && (', 'blocked = status === "valido" && ('),
                         ('blocked = status === "invalido" && (', 'blocked = status !== "invalido" || ('),
                         ('body.reason === "link" || ', ""), ('etag === "ilegible" || ', "")):
            self.assertNotEqual(blocked_problems(mutate(self.js, old, new)), [], new)

    def test_generation_guard(self):
        self.assertEqual(generation_problems(self.js), [])
        for old, new in (("generation += 1;", "generation = generation;"),
                         ("var mine = generation;", "var mine = 0;"),
                         ("if (mine === generation) { setPending(false); }", "setPending(false);"),
                         ("if (mine === generation) { setPending(false); }", "if (mine !== generation) { setPending(false); }")):
            self.assertNotEqual(generation_problems(mutate(self.js, old, new)), [], new)

    def test_focus_loop_and_describe_calls(self):
        self.assertEqual(focus_problems(self.js), [])
        for old, new in (("for (var i = 0; i < order.length; i += 1) {", "for (var i = order.length - 1; i >= 0; i -= 1) {"),
                         ("candidate.input.focus();\n        break;", "candidate.input.focus();"),
                         ("describe(field, true);", "describe(field, false);"),
                         ("describe(field, false);\n      }", "}"),
                         ("ids.push(field.hint);", ""),
                         ("ids.push(field.error.id);", ""),
                         ("var order = fieldOrder();", "var order = Object.keys(fields);")):
            self.assertNotEqual(focus_problems(mutate(self.js, old, new)), [], new)

    def test_focus_survives_blocking_and_saving_and_file_state_says_blocked(self):
        self.assertEqual(focus_state_problems(self.js, self.html), [])
        for old, new in (('$("file-state").textContent = TEXTS.file_blocked;', ""),
                         ('setStatus(TEXTS.save_ok, "ok");\n        $("status").focus();', 'setStatus(TEXTS.save_ok, "ok");'),
                         ('code === "config_hardlink"', 'code === "config_x"'),
                         ('code === "config_target"', 'code === "config_x"'),
                         ("blocked = true;\n      hideConfirm();", "blocked = false;\n      hideConfirm();")):
            self.assertNotEqual(focus_state_problems(mutate(self.js, old, new), self.html), [], new)
        self.assertNotEqual(focus_state_problems(self.js, self.html.replace(' tabindex="-1"', "")), [])

    def test_hardlink_and_target_also_block(self):
        fail = fn_body(strip_js_comments(self.js), "handleFailure")
        self.assertIn('"config_hardlink"', fail)
        self.assertIn('"config_target"', fail)
        for code in ("config_hardlink", "config_target"):
            self.assertIn(code, us.ERROR_CODES)
        for code in ("config_hardlink", "config_target"):  # el verificador real, sobre el mutante
            mutated = mutate(self.js, 'code === "%s"' % code, 'code === "config_x"')
            self.assertNotEqual(focus_state_problems(mutated, self.html), [], code)

    def test_problem_labels_are_human(self):
        self.assertEqual(label_problems(self.js), [])
        texts = dict(zip(block_keys(self.js, "TEXTS"), block_values(self.js, "TEXTS")))
        self.assertEqual(unescape(texts["plans_name"]), '"Carpeta de planes"')
        self.assertEqual(unescape(texts["level_label"]), '"Nivel de esfuerzo"')
        for old, new in (('if (name === "level") { return TEXTS.level_label; }', ""),
                         ('if (name === "plans_dir") { return TEXTS.plans_name; }', ""),
                         ("TEXTS.plans_name", "name")):
            self.assertNotEqual(label_problems(mutate(self.js, old, new)), [], new)

    def test_reload_is_disabled_without_token(self):
        self.assertEqual(reload_problems(self.js), [])
        for old, new in (('pending || token === "";', "pending;"), ('pending || token === "";', 'pending || token !== "";')):
            self.assertNotEqual(reload_problems(mutate(self.js, old, new)), [], new)

    def test_token_heuristic_is_stricter(self):
        # (f) la lista blanca de usos del token, y replaceState dentro de una cadena no cuenta
        self.assertEqual(token_problems(self.js), [])
        call = 'history.replaceState(null, "", location.pathname);'
        for mutated in (self.js + '\nvar a = encodeURIComponent(token);\n',
                        self.js + '\nvar b = [token].join("");\n',
                        self.js + '\nvar c = token;\n',
                        self.js + '\nsend(token);\n',
                        self.js.replace(call, 'var s = "history.replaceState(";'),
                        self.js.replace(call, "var s = 'history.replaceState(';"),
                        # (B9) asignaciones con corchetes: solo vale la linea exacta del encabezado, una vez
                        self.js + '\n$("status")["textContent"] = token;\n',
                        self.js + '\ndata["t"] = token;\n',
                        self.js + '\nobj["cualquier"] = token;\n',
                        self.js + "\n" + HEADER_LINE + "\n",
                        self.js.replace(HEADER_LINE, 'opts.headers["X-Other"] = token;'),
                        self.js.replace(HEADER_LINE, '$("status")["textContent"] = token;')):
            self.assertNotEqual(token_problems(mutated), [], mutated[-70:])
        # lo inofensivo sigue pasando
        for mutated in (self.js + '\nif (token === "") { return; }\n',
                        self.js + '\nvar d = "token";\n',
                        self.js + "\n/* token = 1 */\n"):
            self.assertEqual(token_problems(mutated), [], mutated[-70:])


class T9Review(unittest.TestCase):
    """Revision de T9: cada verificador pasa sobre el archivo real y FALLA sobre cada mutante (el verificador corre
    sobre el mutante: no se comprueba que la cadena mutada haya perdido lo que se le quito)."""

    @classmethod
    def setUpClass(cls):
        cls.js = read_text("app.js")
        cls.html = read_text("index.html")

    def fails(self, verifier, old, new, *extra):
        mutated = mutate(self.js, old, new)
        self.assertNotEqual(verifier(mutated, *extra), [], new)

    def test_disabled_expressions_of_the_buttons_are_anchored(self):
        self.assertEqual(button_state_problems(self.js), [])
        for line in REFRESH_BUTTONS_LINES + REFRESH_JOBS_LINES:
            mutant = line.replace("jobRunning", "false") if "jobRunning" in line else line.replace("panelState", "panelStat")
            self.fails(button_state_problems, line, mutant)
        # la mutacion de la revision: el boton del reporte solo mira jobRunning (un panel apagado lo dejaria activo)
        self.fails(button_state_problems, '$("btn-report").disabled = jobRunning || !rep.enabled;',
                   '$("btn-report").disabled = jobRunning;')
        self.fails(button_state_problems, '$("btn-dryrun").disabled = jobRunning || pending || !dry.enabled;',
                   '$("btn-dryrun").disabled = jobRunning || !dry.enabled;')
        self.fails(button_state_problems, '$("btn-save").disabled = pending || jobRunning || !loaded || blocked;',
                   '$("btn-save").disabled = pending || !loaded || blocked;')
        self.fails(button_state_problems, '$("btn-validate").disabled = pending || jobRunning || !loaded;',
                   '$("btn-validate").disabled = pending || !loaded;')
        self.fails(button_state_problems, '$("btn-confirm").disabled = pending || jobRunning;',
                   '$("btn-confirm").disabled = pending;')
        self.fails(button_state_problems, '$("f-report-since").disabled = jobRunning || !rep.enabled || all;',
                   '$("f-report-since").disabled = jobRunning || all;')
        self.fails(button_state_problems, "    refreshButtons();\n  }\n\n  /* La opcion de proyecto",
                   "    refreshJobs();\n  }\n\n  /* La opcion de proyecto")

    def test_show_off_conditions_are_anchored(self):
        for statement in SHOW_OFF_STATEMENTS:
            name = statement.split(",")[0]
            self.fails(button_state_problems, name + ", state", name + ", false && state")
            self.fails(button_state_problems, name + ", state", name + ", true || state")
        self.fails(button_state_problems, "state !== null && !dry.enabled ?", "!dry.enabled ?")
        self.fails(button_state_problems, "state !== null && panelState(\"report_global\").enabled && !project.enabled ?",
                   "state !== null && !project.enabled ?")

    def test_valid_date_has_no_early_return_true_and_behaves(self):
        # anclado, sin motor de JavaScript
        self.assertEqual(valid_date_anchor_problems(self.js), [])
        for new in ("if (m === null) { return false; }\n    return true;", "if (m === null) { return true; }"):
            self.fails(valid_date_anchor_problems, "if (m === null) { return false; }", new)

    @unittest.skipIf(NODE is None, "sin node: validDate se vigila solo con las anclas")
    def test_valid_date_behaviour_in_an_isolated_function(self):
        code = strip_js_comments(self.js)
        source = fn_body(code, "validDate")
        good = ["2026-12-01", "2024-02-29", "2000-02-29", "0001-01-01", "9999-12-31", "2026-01-31", "2026-04-30"]
        bad = ["", "2026-12-1", "2026-1-01", "26-12-01", "2026/12/01", "2026-12-01 ", " 2026-12-01", "2026-12-01\n",
               "2023-02-29", "1900-02-29", "2026-13-01", "2026-00-10", "2026-04-31", "2026-12-32", "2026-12-00",
               "0000-01-01", "abcd-ef-gh", "2026-12-01x"]
        got = run_node(source, "validDate(x)", good + bad)
        self.assertEqual(got, [True] * len(good) + [False] * len(bad))
        # el mutante (la regex devuelve true antes de la comparacion de calendario) NO da lo mismo
        mutant = source.replace("if (m === null) { return false; }", "if (m === null) { return false; }\n    return true;")
        self.assertNotEqual(mutant, source)
        self.assertNotEqual(run_node(mutant, "validDate(x)", good + bad), got)
        # y sin el rango de anos
        no_year = source.replace("if (y < 1) { return false; }", "")
        self.assertNotEqual(run_node(no_year, "validDate(x)", good + bad), got)

    def test_page_deadline_is_strictly_above_the_server_wait(self):
        self.assertEqual(deadline_problems(self.js), [])
        for old, new in (("dryrun: 150000", "dryrun: %d" % ((uj.DRYRUN_TIMEOUT + us.JOB_MARGIN) * 1000)),
                         ("report: 930000", "report: %d" % ((uj.REPORT_TIMEOUT + us.JOB_MARGIN) * 1000))):
            self.fails(deadline_problems, old, new)

    def test_focus_returns_only_when_the_user_did_not_move_it(self):
        self.assertEqual(focus_return_problems(self.js), [])
        self.fails(focus_return_problems, "if (keepFocus) { $(view.button).focus(); }", "$(view.button).focus();")
        self.fails(focus_return_problems, "if (keepFocus) { $(view.button).focus(); }", "if (true) { $(view.button).focus(); }")
        self.fails(focus_return_problems, "var keepFocus = focusIsFree(view);", "var keepFocus = true;")
        self.fails(focus_return_problems, " ||\n      $(view.panel).contains(active);", ";")
        self.fails(focus_return_problems, "active === $(view.button) ||", "")
        self.fails(focus_return_problems, "return active === null ||", "return true ||")
        # leer el foco ANTES de soltar el trabajo: despues, el boton ya esta habilitado
        self.fails(focus_return_problems,
                   "var keepFocus = focusIsFree(view);\n      setJobRunning(false, view.panel);",
                   "setJobRunning(false, view.panel);\n      var keepFocus = focusIsFree(view);")

    def test_exit_and_panel_reason_texts_never_invent_meaning(self):
        self.assertEqual(exit_text_problems(self.js), [])
        self.fails(exit_text_problems, "return fmt(TEXTS.exit_unknown, code);\n  }",
                   'return fmt(TEXTS.exit_line, code) + " todo bien";\n  }')
        self.fails(exit_text_problems, "return fmt(TEXTS.exit_unknown, code);\n  }", "return String(code);\n  }")
        self.fails(exit_text_problems, "return TEXTS.panel_reason_unknown;", "return String(reason);")
        self.fails(exit_text_problems, "return TEXTS.panel_reason_unknown;", 'return "el servidor dice: " + reason;')
        self.fails(exit_text_problems, "if (own(TEXTS, key)) {", "if (true) {")
        self.fails(exit_text_problems, 'if (code === null) { return fmt(TEXTS.exit_unknown, "?"); }', "")

    def test_report_form_is_built_in_load_and_init_and_a_state_failure_resets(self):
        self.assertEqual(load_problems(self.js), [])
        self.fails(load_problems, "buildForm(state);\n      buildReportForm();", "buildForm(state);")
        self.fails(load_problems, "if (!isOk(st)) {\n        state = null;", "if (!isOk(st)) {")
        self.fails(load_problems, "        state = null;\n        buildReportForm();", "        buildReportForm();")
        self.fails(load_problems, "buildReportForm();\n    refreshButtons();\n    if (token", "refreshButtons();\n    if (token")

    def test_report_lang_is_a_closed_conditional(self):
        self.assertEqual(report_body_problems(self.js), [])
        self.fails(report_body_problems, 'body.lang = $("f-report-lang").value === "en" ? "en" : "es";',
                   'body.lang = $("f-report-lang").value;')
        self.fails(report_body_problems, 'body.lang = $("f-report-lang").value === "en" ? "en" : "es";',
                   'body.lang = $("f-report-lang").value === "en" ? "en" : $("f-report-lang").value;')

    def test_since_after_until_is_rejected_in_the_page(self):
        self.assertEqual(window_problems(self.js), [])
        cond = 'if (sinceValue !== "" && untilValue !== "" && sinceValue > untilValue) {'
        self.fails(window_problems, cond, 'if (sinceValue !== "" && untilValue !== "" && sinceValue < untilValue) {')
        self.fails(window_problems, cond, 'if (false) {')
        self.fails(window_problems, "setJobStatus(VIEWS.report, ERRORS.bad_window, \"error\");",
                   "setJobStatus(VIEWS.report, ERRORS.bad_date, \"error\");")
        self.assertIn("bad_window", block_keys(self.js, "ERRORS"))

    def test_a_stale_dryrun_is_marked_after_saving(self):
        self.assertEqual(stale_problems(self.js, self.html), [])
        self.fails(stale_problems, "        markDryrunStale();\n", "", self.html)
        self.fails(stale_problems, 'textContent === "";', 'textContent !== "";', self.html)
        self.fails(stale_problems, "if (view.stale) { $(view.stale).hidden = true; }", "", self.html)
        self.fails(stale_problems, 'stale: "dryrun-stale"', 'stale: "otro"', self.html)
        self.assertNotEqual(stale_problems(self.js, self.html.replace(" hidden>", ">")), [])
        self.assertNotEqual(stale_problems(self.js, self.html.replace("dryrun_stale", "otra")), [])
        # la intro ya no presenta cualquier resultado como la comprobacion definitiva
        self.fails(stale_problems, "Ejec~u00fatalo despu~u00e9s de guardar".replace("~", chr(92)), "Ejecutalo", self.html)

    def test_validate_save_confirm_are_disabled_while_a_job_runs(self):
        code = strip_js_comments(self.js)
        run = fn_body(code, "runJob")
        self.assertLess(run.index("setJobRunning(true"), run.index("then(call)"))
        self.assertEqual(button_state_problems(self.js), [])
        # el mutante: Guardar deja de mirar jobRunning (un trabajo en curso no lo deshabilitaria)
        self.fails(button_state_problems, '$("btn-save").disabled = pending || jobRunning || !loaded || blocked;',
                   '$("btn-save").disabled = pending || !loaded || blocked;')
        # y setJobRunning ya no refresca Validar, Guardar y Confirmar
        self.fails(button_state_problems, "    refreshButtons();\n  }\n\n  /* La opcion de proyecto solo", "  }\n\n  /* La opcion de proyecto solo")

    def test_html_job_code_is_a_live_region_and_job_problems_catch_its_removal(self):
        self.assertEqual(job_problems(self.js, self.html), [])
        for ident in ("dryrun-code", "report-code"):
            mutated = self.html.replace('<p id="%s" class="job-code" role="status">' % ident, '<p id="%s" class="job-code">' % ident)
            self.assertNotEqual(mutated, self.html)
            self.assertNotEqual(job_problems(self.js, mutated), [], ident)
        self.fails(job_problems, "Promise.resolve().then(call).then(", "call().then(", self.html)

    def test_fill_pre_escapes_controls_with_a_visible_form(self):
        self.assertEqual(fill_pre_problems(self.js), [])
        bs = chr(92)
        for old, new in (("$(id).textContent = visibleEscapes(text);", "$(id).textContent = text;"),
                         (bs + "u202a-" + bs + "u202e", bs + "u202a-" + bs + "u202d"),
                         (bs + "u2066-" + bs + "u2069", bs + "u2066-" + bs + "u2068"),
                         (bs + "u200e" + bs + "u200f", bs + "u200e"),
                         (bs + "u061c", ""),
                         (bs + "u000e-" + bs + "u001f", bs + "u000e-" + bs + "u001e"),
                         (bs + "u007f-" + bs + "u009f", bs + "u007f-" + bs + "u009e"),
                         (bs + "u0000-" + bs + "u0008", bs + "u0001-" + bs + "u0008"),
                         (bs + "u0000-" + bs + "u0008", bs + "u0000-" + bs + "u0009"),
                         ('"<U+"', '"<"')):
            self.fails(fill_pre_problems, old, new)

    @unittest.skipIf(NODE is None, "sin node: visibleEscapes se vigila solo con las anclas")
    def test_visible_escapes_in_an_isolated_function(self):
        source = escape_source(self.js)
        cases = ["a\u202eb", "\x00", "x\x1b[31mred", "\u2066x\u2069", "\u061c", "\u200e\u200f", "\u202a\u202b\u202c\u202d",
                 "\x7f", "\x80\x85\x9f", "\x01\x08\x0b\x0c\x0e\x1f", "<img src=x onerror=alert(1)>", "</pre><script>",
                 "a\nb\r\nc\td", "éñ 中 \U0001f600", "  ", "", "x" * 5000]
        got = run_node(source, "visibleEscapes(x)", cases)
        expected = []
        for text in cases:
            out = []
            for ch in text:
                cp = ord(ch)
                bad = (cp <= 8 or cp in (0x0B, 0x0C) or 0x0E <= cp <= 0x1F or 0x7F <= cp <= 0x9F or cp in (0x61C, 0x200E, 0x200F)
                       or 0x202A <= cp <= 0x202E or 0x2066 <= cp <= 0x2069)
                out.append("<U+%04X>" % cp if bad else ch)
            expected.append("".join(out))
        self.assertEqual(got, expected)
        self.assertEqual(got[0], "a<U+202E>b")
        self.assertEqual(got[2], "x<U+001B>[31mred")
        self.assertEqual(got[12], "a\nb\r\nc\td")
        # cada mutante cambia el resultado
        bs = chr(92)
        for old, new in ((bs + "u202a-" + bs + "u202e", bs + "u202a-" + bs + "u202d"), (bs + "u061c", ""),
                         (bs + "u0000-" + bs + "u0008", bs + "u0001-" + bs + "u0008"),
                         (bs + "u000e-" + bs + "u001f", bs + "u000f-" + bs + "u001f"),
                         (bs + "u2066-" + bs + "u2069", bs + "u2067-" + bs + "u2069"),
                         (bs + "u007f-" + bs + "u009f", bs + "u007f-" + bs + "u009e")):
            self.assertNotEqual(run_node(source.replace(old, new, 1), "visibleEscapes(x)", cases), expected, new)

    def test_token_guardian_accepts_only_the_exact_header_line(self):
        self.assertEqual(token_problems(self.js), [])
        self.assertEqual(self.js.count(HEADER_LINE), 1)
        for leak in ('$("status")["textContent"] = token;', 'data["t"] = token;', 'opts.headers["X-Other"] = token;',
                     'obj["cualquier"] = token;', 'opts.headers["X-SyncLayer-Token"] = token + "";'):
            self.assertNotEqual(token_problems(self.js + "\n" + leak + "\n"), [], leak)
            self.assertNotEqual(token_problems(self.js.replace(HEADER_LINE, leak)), [], leak)
        # la unica asignacion real es la linea exacta, una sola vez: las encadenadas o repetidas se detectan
        self.assertEqual(self.js.count(ASSIGN_LINE), 1)
        for chained in ("if (m) { document.title = token = m[1]; }", "if (m) { token = document.title = m[1]; }",
                        "if (m) { token = m[1]; other = token; }", "if (m) { token = m[1] + ''; }",
                        "if (m) { token = m[1]; } token = token;"):
            self.assertNotEqual(token_problems(self.js.replace(ASSIGN_LINE, chained)), [], chained)
        self.assertNotEqual(token_problems(self.js.replace(ASSIGN_LINE, "")), [])
        self.assertNotEqual(token_problems(self.js + "\n" + ASSIGN_LINE + "\n"), [])
        self.assertNotEqual(token_problems(self.js + "\ntoken = 'x';\n"), [])


# --- caracteres invisibles (Trojan Source): ningun archivo de la UI los lleva literales ---

HIDDEN_RANGES = ((0x202A, 0x202E), (0x2066, 0x2069), (0x200B, 0x200F), (0x061C, 0x061C), (0xFEFF, 0xFEFF),
                 (0x00, 0x08), (0x0B, 0x0C), (0x0E, 0x1F), (0x7F, 0x9F))


def hidden_char_hits(text):
    """Pares (linea, punto de codigo) de los caracteres bidi, de ancho cero y de control (salvo LF, CR y TAB)."""
    hits = []
    for number, line in enumerate(text.split("\n"), 1):
        for ch in line:
            cp = ord(ch)
            if any(lo <= cp <= hi for lo, hi in HIDDEN_RANGES):
                hits.append((number, "U+%04X" % cp))
    return hits


class NoHiddenChars(unittest.TestCase):
    def files(self):
        found = (glob.glob(os.path.join(STATIC_DIR, "*")) + glob.glob(os.path.join(ROOT, "tools", "ui_*.py"))
                 + glob.glob(os.path.join(HERE, "test_ui_*.py")))
        # Fase 8 (T10): las skills, el lanzador, sl_cli, las plantillas y el generador, que dirigen la ejecucion de comandos
        found += glob.glob(os.path.join(ROOT, "skills", "*", "*"))
        found += glob.glob(os.path.join(ROOT, "synclayer", "*"))
        found += glob.glob(os.path.join(ROOT, "tools", "commands_src", "*"))
        found += [os.path.join(ROOT, "tools", "sl_cli.py"), os.path.join(ROOT, "tools", "build_commands.py"),
                  os.path.join(HERE, "test_commands.py"), os.path.join(HERE, "test_sl_clear.py")]
        # Fase 13A (T1): el modelo del producto y sus pruebas
        found += [os.path.join(ROOT, "tools", "sl_product.py"), os.path.join(HERE, "test_sl_product.py"),
                  os.path.join(HERE, "product_ref.py"), os.path.join(HERE, "test_sl_prd.py"),
                  os.path.join(HERE, "test_sl_backlog.py"), os.path.join(HERE, "test_sl_sprint.py"),
                  os.path.join(HERE, "test_sl_sprint_move.py"),
                  os.path.join(HERE, "test_sl_measure.py"), os.path.join(HERE, "test_sprint_git.py"),
                  os.path.join(HERE, "test_sl_release.py"), os.path.join(HERE, "test_release_git.py"), os.path.join(HERE, "test_board_git.py"),
                  os.path.join(HERE, "test_phase13b_docs.py"),
                  os.path.join(HERE, "test_c05_docs.py"), os.path.join(HERE, "test_c37_docs.py"), os.path.join(HERE, "test_c43_docs.py"), os.path.join(HERE, "test_c44_docs.py"),
                  os.path.join(HERE, "test_phase13b_verif.py"),
                  os.path.join(ROOT, "tools", "sl_board.py"), os.path.join(HERE, "test_sl_board.py"),
                  os.path.join(ROOT, "tools", "sl_dash.py"), os.path.join(HERE, "test_sl_dash.py"), os.path.join(HERE, "test_sl_dash_data.py"),
                  os.path.join(ROOT, "tools", "sl_dashpage.py"), os.path.join(HERE, "test_sl_dashpage.py"), os.path.join(HERE, "test_sl_dashcmd.py"), os.path.join(HERE, "test_dash_git.py"),
                  os.path.join(HERE, "test_c20_docs.py"),
                  os.path.join(HERE, "test_c34_planner.py"),
                  os.path.join(HERE, "test_c06_docs.py"),
                  os.path.join(HERE, "test_history_sections.py"), os.path.join(HERE, "history_ref.py"),
                  os.path.join(HERE, "test_sl_board_cli.py"),
                  os.path.join(HERE, "test_sl_board_cmd.py"),
                  os.path.join(HERE, "test_sl_planner_cmd.py"),
                  os.path.join(HERE, "test_c38_token_source.py"),
                  os.path.join(HERE, "test_sl_planner_edges.py"),
                  os.path.join(HERE, "test_sl_board_engine.py"),
                  os.path.join(ROOT, "tools", "sl_boardmap.py"), os.path.join(HERE, "test_sl_boardmap.py"),
                  os.path.join(ROOT, "tools", "sl_plannermap.py"), os.path.join(HERE, "test_sl_plannermap.py"),
                  os.path.join(ROOT, "tools", "sl_msauth.py"), os.path.join(HERE, "test_sl_msauth.py"),
                  os.path.join(ROOT, "tools", "sl_azcli.py"), os.path.join(HERE, "test_sl_azcli.py"),
                  os.path.join(ROOT, "tools", "sl_aztoken.py"), os.path.join(HERE, "test_sl_aztoken.py"), os.path.join(HERE, "test_sl_aztenant.py"), os.path.join(HERE, "test_sl_azsession.py"),
                  os.path.join(ROOT, "tools", "sl_azguard.py"), os.path.join(HERE, "test_c43_a1.py"), os.path.join(HERE, "test_c43_azcli.py"),
                  os.path.join(ROOT, "tools", "sl_trello.py"), os.path.join(HERE, "test_sl_trello.py"),
                  os.path.join(HERE, "test_sl_trello_accept.py"),
                  os.path.join(ROOT, "tools", "sl_planner.py"), os.path.join(HERE, "test_sl_planner.py"),
                  os.path.join(HERE, "test_sl_planner_accept.py"),
                  os.path.join(ROOT, "tools", "trello_live_check.py"), os.path.join(HERE, "test_trello_live_check.py"),
                  os.path.join(ROOT, "tools", "planner_live_check.py"), os.path.join(HERE, "test_planner_live_check.py")]
        self.assertGreaterEqual(len(found), 10)
        for part in ("skills", "synclayer", "commands_src", "sl_cli.py", "build_commands.py"):
            self.assertTrue(any(part in os.path.relpath(f, ROOT).split(os.sep) for f in found), part)
        return sorted(found)

    def test_no_bidi_zero_width_or_control_characters_in_ui_files(self):
        for path in self.files():
            with open(path, encoding="utf-8", newline="") as handle:
                text = handle.read()
            self.assertEqual(hidden_char_hits(text), [], os.path.relpath(path, ROOT))

    def test_the_scan_detects_a_planted_character(self):
        base = "x = 1\n"
        for cp in (0x202E, 0x2066, 0x2069, 0x200E, 0x061C, 0x200B, 0xFEFF, 0x1B, 0x85):
            self.assertEqual(hidden_char_hits(base), [])
            self.assertEqual(hidden_char_hits(base + "y = '" + chr(cp) + "'\n"), [(2, "U+%04X" % cp)])
        self.assertEqual(hidden_char_hits("a\tb\r\nc\n"), [])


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
