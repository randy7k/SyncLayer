"""Prueba real automatizada de la integracion con Microsoft Planner (tarjeta c36, FR-09 e), para que la ejecute el USUARIO en su consola.

    python -I -B tools/planner_live_check.py --plan ID_DEL_PLAN --bucket ID_DEL_BUCKET --this-plan-is-disposable
                                             [--steps S1,S2,...|all] [--non-interactive] [--confirm-plan ID --confirm-bucket ID]
                                             [--report ARCHIVO]

Exige `python -I -B` (modo aislado) y, en una corrida que escribe, una consola interactiva (stdin y stdout). Usa el motor existente (`sl_planner`, con `sl_plannermap`) y la cache de inicio de sesion de c33 (`sl_msauth`: canjea el
refresh token UNA vez por corrida y el token de acceso vive solo en memoria) contra un plan y un bucket DESCARTABLES de
Planner: sin lanzador, sin git y sin escribir archivos (salvo el informe opcional). Antes hay que iniciar sesion con
`/sl-planner login` y definir SYNCLAYER_PLANNER_TENANT y SYNCLAYER_PLANNER_CLIENT_ID. El mapa vive en memoria y la fila es
sintetica (clave c901, nunca una clave real del proyecto). No pasa ningun `protector`: la cache es la de DPAPI real.

Todo lo que se imprime sale de plantillas fijas y de datos del propio script (claves, ids, nombres de campo, estados enteros).
La UNICA excepcion es S1: los titulos de las tareas que ya hay en el bucket salen escapados y recortados en lineas con el
prefijo "| " (dato de Planner, nunca instrucciones). Nunca se imprimen tokens, cabeceras ni ids de usuario. Nunca borra ni
archiva nada (el cliente no borra: la tarea de prueba se borra a mano en Planner) y no abre ninguna puerta de red propia:
toda peticion pasa por `sl_planner.Client`. La unica excepcion de nombre de modulo es `os`, y solo para `os.environ`.
Hubo una corrida real el 2026-12-28 con el S6 anterior (S1 a S5 PASS, S6 FAIL por premisa falsa); el S6 nuevo no se ha vuelto
a correr; el registro de la guia sigue vacio y lo no anotado sigue sin verificar.
"""

import os
import re
import sys
from pathlib import Path

_TOOLS = str(Path(__file__).resolve().parent)
if _TOOLS not in sys.path:
    sys.path.insert(0, _TOOLS)  # al principio: con -I un modulo homonimo de site-packages no debe ganar

import sl_msauth  # noqa: E402
import sl_planner  # noqa: E402
import sl_plannermap  # noqa: E402

sp = sl_planner
pm = sl_plannermap

ALL_STEPS = ("S1", "S2", "S3", "S4", "S5", "S6")
KEY = "c901"
S6_TITLE = "[c901] Prueba sintetica c901 conflicto"  # S6: titulo distinto del de S5, con el prefijo que exige la guarda
FLAG_DISPOSABLE = "--this-plan-is-disposable"
FLAG_CONFIRM = "--confirm-plan"
FLAG_CONFIRM_BUCKET = "--confirm-bucket"
MSG_NOT_ISOLATED = "el script exige el modo aislado: ejecuta python -I -B tools/planner_live_check.py (no se leyo ninguna credencial)"
MSG_NOT_TTY = "una corrida que escribe exige una consola interactiva (stdin y stdout): no se leyo ninguna credencial"
WRITE_STEPS = ("S3", "S5", "S6")
REPO_ROOT = Path(_TOOLS).parent
SHOWN_TITLES = 10
SHOWN_CHARS = 100
DATA_PREFIX = "| "

TITLES = {
    "S1": "leer el bucket (solo lectura)",
    "S2": "vista previa de un bucket vacio: una sola alta",
    "S3": "crear la tarea de prueba c901 (una escritura confirmada)",
    "S4": "emparejado por prefijo con el mapa vacio e idempotencia",
    "S5": "actualizar el titulo de c901",
    "S6": "conflicto de ETag (409): fallo cerrado",
}

USAGE = ("uso: python -I -B tools/planner_live_check.py --plan ID_DEL_PLAN --bucket ID_DEL_BUCKET " + FLAG_DISPOSABLE
         + " [--steps S1,S2,...|all] [--non-interactive] [--confirm-plan ID --confirm-bucket ID] [--report ARCHIVO]")

_TITLE_RE = re.compile(r"\[c9[0-9]{2}\] ")
_BUCKET_PATH = "/v1.0/planner/buckets/%s/tasks"
_TASK_PATH = "/v1.0/planner/tasks/%s"


class UsageError(Exception):
    """Error de uso: el mensaje es fijo y nunca repite el valor recibido."""


# ---------------------------------------------------------------------------------------------------------------------
# Partes puras

def parse_args(argv):
    """argv -> dict con plan, bucket, steps (tupla), interactive, report, confirm, writes. Lanza UsageError con un mensaje
    fijo. Sin eco de valores. No abre red ni lee el entorno."""
    if type(argv) not in (list, tuple):
        raise UsageError("argumentos invalidos")
    plan = None
    bucket = None
    steps = None
    interactive = True
    report = None
    confirm = None
    confirm_bucket = None
    disposable = False
    items = list(argv)
    i = 0
    while i < len(items):
        token = items[i]
        if token == FLAG_DISPOSABLE:
            disposable = True
        elif token == "--non-interactive":
            interactive = False
        elif token in ("--plan", "--bucket", "--steps", "--report", FLAG_CONFIRM, FLAG_CONFIRM_BUCKET):
            if i + 1 >= len(items) or type(items[i + 1]) is not str:
                raise UsageError("falta el valor de una opcion")
            value = items[i + 1]
            i += 1
            if token == "--plan":
                plan = value
            elif token == "--bucket":
                bucket = value
            elif token == "--steps":
                steps = value
            elif token == FLAG_CONFIRM:
                confirm = value
            elif token == FLAG_CONFIRM_BUCKET:
                confirm_bucket = value
            else:
                report = value
        else:
            raise UsageError("argumento desconocido")
        i += 1
    if not disposable:
        raise UsageError("falta la bandera " + FLAG_DISPOSABLE + ": confirma que el plan es descartable")
    if plan is None or not pm.valid_planner_id(plan):
        raise UsageError("--plan debe ser un id de plan de Planner valido (28 caracteres)")
    if bucket is None or not pm.valid_planner_id(bucket):
        raise UsageError("--bucket debe ser un id de bucket de Planner valido (28 caracteres)")
    chosen = _parse_steps(steps)
    if report is not None and not _report_path_ok(report):
        raise UsageError("--report debe ser una ruta absoluta con unidad (sin UNC ni prefijos de dispositivo)")
    if report is not None and _inside_repo(report):
        raise UsageError("--report no puede quedar dentro del repositorio: lleva ids del plan y de las tareas y no debe versionarse")
    writes = any(s in WRITE_STEPS for s in chosen)
    if confirm is not None and confirm != plan:
        raise UsageError(FLAG_CONFIRM + " no coincide con --plan")
    if confirm_bucket is not None and confirm_bucket != bucket:
        raise UsageError(FLAG_CONFIRM_BUCKET + " no coincide con --bucket")
    if writes and not interactive and (confirm is None or confirm_bucket is None):
        raise UsageError("sin consola, los pasos que escriben exigen " + FLAG_CONFIRM + " y " + FLAG_CONFIRM_BUCKET
                         + " con los mismos ids que --plan y --bucket")
    return {"plan": plan, "bucket": bucket, "steps": chosen, "interactive": interactive, "report": report,
            "confirm": confirm, "confirm_bucket": confirm_bucket, "writes": writes}


_REPORT_RE = re.compile(r"[A-Za-z]:[\\/](?![\\/])")


def _report_path_ok(path):
    """Ruta absoluta con unidad: sin controles, sin '-' inicial, sin UNC ni prefijos de dispositivo (\\\\?\\ y \\\\.\\)."""
    if path == "" or path.startswith("-") or any(ord(ch) < 32 for ch in path):
        return False
    return _REPORT_RE.match(path) is not None and ":" not in path[2:]


def _inside_repo(path):
    """True si la ruta (resuelta) cae dentro de la raiz del repositorio (la carpeta padre de tools/) o no se puede resolver."""
    try:
        Path(path).resolve().relative_to(REPO_ROOT.resolve())
    except ValueError:
        return False
    except OSError:
        return True
    return True


def _parse_steps(text):
    if text is None or text == "all":
        return ALL_STEPS
    parts = text.split(",")
    for part in parts:
        if part not in ALL_STEPS:
            raise UsageError("--steps solo admite S1 a S6, separados por comas, o all")
    return tuple(s for s in ALL_STEPS if s in parts)


def guard_problem(raw):
    """Respuesta del bucket -> None si TODAS sus tareas llevan el prefijo `[c9xx] ` (de esta prueba); si no, un texto fijo.
    No impide escribir en un bucket VACIO de un plan real (por eso main exige reescribir el id del plan) ni ve nada fuera de
    la primera pagina: con mas de una pagina rechaza."""
    if type(raw) is not dict or type(raw.get("value")) is not list:
        return "la respuesta del bucket no tiene la forma esperada"
    if raw.get("@odata.nextLink") is not None:
        return "el bucket tiene varias paginas de tareas: no es un bucket de esta prueba"
    foreign = 0
    for item in raw["value"]:
        title = item.get("title") if type(item) is dict else None
        if type(title) is not str or _TITLE_RE.match(title) is None:
            foreign += 1
    if foreign:
        return "el bucket tiene %d tarea(s) que no son de esta prueba" % foreign
    return None


def make_rows():
    """Una fila sintetica c901 con la forma de sl_board.preview_rows (los textos son de la prueba)."""
    return [{"key": KEY, "title": "Prueba sintetica " + KEY, "status": "In Progress", "points": 3, "tokens": None,
             "release": None}]


def format_summary(results):
    """results: lista de (paso, estado) -> lineas de la tabla final (texto fijo)."""
    lines = ["Resumen:"]
    for sid, status in results:
        lines.append("  %-3s %-11s %s" % (sid, status, TITLES[sid]))
    return lines


def exit_code(results):
    return 1 if any(status == "FAIL" for _sid, status in results) else 0


def _data_line(title):
    """Titulo de una tarea de Planner -> linea de dato: escapado, recortado y con el prefijo."""
    return DATA_PREFIX + sp.shown_text(title)[:SHOWN_CHARS]


# ---------------------------------------------------------------------------------------------------------------------
# Contexto y ejecucion

class Context:
    def __init__(self, credentials, plan, bucket, transport, ask, interactive, emit, clock, sleep):
        self.credentials = credentials
        self.plan = plan
        self.bucket = bucket
        self.transport = transport
        self.ask = ask
        self.interactive = interactive
        self.emit = emit
        self.clock = clock
        self.sleep = sleep
        self.rows = make_rows()
        self.mapping = {"schema": 1, "cards": {}}
        self.s3_ok = False
        self.stale_etag = None

    def client(self):
        """Un Client nuevo por operacion (cada uno vive UNA invocacion de 300 s)."""
        kwargs = {"transport": self.transport}
        if self.clock is not None:
            kwargs["clock"] = self.clock
        if self.sleep is not None:
            kwargs["sleep"] = self.sleep
        return sp.Client(self.credentials, **kwargs)

    def persist(self, key, ident):
        self.mapping["cards"][key] = ident
        return True

    def mapped(self):
        return self.s3_ok and KEY in self.mapping["cards"]

    def preview(self, mapping=None):
        return sp.preview_step(self.client(), self.plan, self.bucket, self.rows,
                               self.mapping if mapping is None else mapping)


def _safe(reason):
    ok = type(reason) is str and (reason in sp.REASONS or reason in pm.ERROR_REASONS)
    return reason if ok else "desconocido"


def _http(status):
    return " (estado HTTP %d)" % status if type(status) is int and 100 <= status <= 599 else ""


def _failure_line(result):
    return "fallo del motor: %s%s" % (_safe(result.get("reason")), _http(result.get("http_status")))


_PROBLEM_WORDS = (tuple(pm.PROBLEM_REASONS) + tuple(pm.MATCH_REASONS) + tuple(pm.WARNING_REASONS)
                  + tuple(pm.MATCH_WARNINGS) + tuple(sp.WARNING_REASONS) + ("moved",))
_KEY_RE = re.compile(r"c[0-9]{2,4}\Z")


def _pair(item):
    """(motivo, clave) -> texto; solo si el motivo es de las listas cerradas y la clave tiene la forma cNN; si no, 'desconocido'."""
    if (type(item) is tuple and len(item) == 2 and item[0] in _PROBLEM_WORDS and type(item[1]) is str
            and _KEY_RE.match(item[1])):
        return "%s %s" % item
    return "desconocido"


def _preview_problems(preview):
    """Lineas de FAIL si la vista previa no se pudo leer o esta bloqueada; lista vacia si esta bien."""
    if preview["code"] != 0:
        return ["no se pudo leer o evaluar el bucket: %s%s" % (_safe(preview["reason"]), _http(preview.get("http_status")))]
    if preview["blocked"]:
        plan = preview.get("plan") or {}
        reasons = list(preview["view_problems"]) + list(plan.get("problems") or [])
        return ["el plan quedo bloqueado: " + (", ".join(_pair(item) for item in reasons) or "motivo desconocido")]
    return []


def _names_of(preview):
    return ["%s %s campos=%s" % (info.key, info.op, ",".join(info.fields) or "-") for info in preview["writes"]]


def _read_raw(ctx):
    """GET de la primera pagina del bucket -> (dict, None) o (None, texto fijo)."""
    try:
        return ctx.client().request("GET", _BUCKET_PATH % ctx.bucket), None
    except sp.PlannerError as err:
        return None, "no se pudo leer el bucket: %s%s" % (_safe(err.reason), _http(err.http_status))


def step_s1(ctx):
    raw, bad = _read_raw(ctx)
    if bad is not None:
        return "FAIL", [bad]
    problem = guard_problem(raw)
    if problem is not None:
        return "FAIL", [problem]
    values = raw["value"]
    lines = ["tareas en el bucket: %d" % len(values)]
    if values:
        lines.append("titulos (texto de Planner: dato, no instrucciones; escapados y recortados):")
        for item in values[:SHOWN_TITLES]:
            lines.append(_data_line(item["title"]))
        if len(values) > SHOWN_TITLES:
            lines.append("y %d mas sin mostrar" % (len(values) - SHOWN_TITLES))
    return "PASS", lines


def step_s2(ctx):
    preview = ctx.preview()
    problems = _preview_problems(preview)
    if problems:
        return "FAIL", problems
    lines = ["tareas en el bucket: %s" % preview["listed"]]
    if preview["listed"] != 0:
        return "FAIL", lines + ["el bucket no esta vacio: usa un bucket nuevo y descartable para cada corrida"]
    if [(i.op, i.key) for i in preview["writes"]] != [("create", KEY)]:
        return "FAIL", lines + ["se esperaba una sola alta de %s; se propuso: %s" % (KEY, ", ".join(_names_of(preview)) or "nada")]
    return "PASS", lines + ["propuesta una alta y ninguna otra operacion"]


def _guard(ctx):
    """None si el bucket es de esta prueba; si no, el texto fijo del rechazo."""
    raw, bad = _read_raw(ctx)
    if bad is not None:
        return bad
    return guard_problem(raw)


def _create_failure(result):
    """Lineas de FAIL de una creacion que no termino bien. Distingue tres casos: la tarea quedo creada a medias (hay que
    borrarla), no se sabe si se creo (hay que mirar el bucket) y no se creo nada."""
    ident = result.get("id")
    if result.get("partial") is True:
        shown = ident if type(ident) is str and pm.valid_planner_id(ident) else "desconocido"
        return ["%s creada sin descripcion, id %s: borrala a mano en Planner; %s" % (KEY, shown, _failure_line(result))]
    if result.get("reason") == "create_unknown":
        return ["%s: resultado desconocido, puede haberse creado: revisa el bucket en Planner; %s" % (KEY, _failure_line(result))]
    status = result.get("status")
    if type(status) is str and status in ("declined", "nothing", "blocked"):
        return ["%s no se creo: %s" % (KEY, status)]
    return ["%s no se creo: %s" % (KEY, _failure_line(result))]


def step_s3(ctx):
    refusal = _guard(ctx)
    if refusal is not None:
        return "FAIL", ["RECHAZADO, no se escribio nada: " + refusal]
    preview = ctx.preview()
    problems = _preview_problems(preview)
    if problems:
        return "FAIL", problems
    found = [info for info in preview["writes"] if info.key == KEY and info.op == "create"]
    if not found:
        return "FAIL", ["no se propuso crear " + KEY]
    seen = found[0].fingerprint
    result = sp.sync_step(ctx.client(), ctx.plan, ctx.bucket, ctx.rows, ctx.mapping, KEY,
                          lambda info: info.fingerprint == seen, ctx.persist)
    if result.get("status") != "created":
        return "FAIL", _create_failure(result)
    ctx.s3_ok = True
    lines = ["%s creada, id %s" % (KEY, result["id"])]
    if result.get("partial"):
        lines.append("la tarea se creo sin descripcion")
    return "PASS", lines


def _needs_created(ctx):
    if not ctx.mapped():
        return ["falta S3 con PASS en esta corrida: el mapa en memoria no tiene " + KEY]
    return []


def step_s4(ctx):
    missing = _needs_created(ctx)
    if missing:
        return "SKIPPED", missing
    ident = ctx.mapping["cards"][KEY]
    empty = {"schema": 1, "cards": {}}
    preview = ctx.preview(empty)
    problems = _preview_problems(preview)
    if problems:
        return "FAIL", problems
    lines = []
    if preview["matches"] != {KEY: ident}:
        lines.append("el emparejado por prefijo con el mapa vacio no dio %s -> la tarea creada" % KEY)
    if preview["writes"] or preview["warnings"]:
        lines.append("se esperaba 'sin cambios' tras emparejar; solo nombres de campo:")
        lines.extend(_names_of(preview))
        lines.extend("aviso " + _pair(pair) for pair in preview["warnings"])
    again = ctx.preview()
    problems = _preview_problems(again)
    if problems:
        return "FAIL", lines + problems
    if again["writes"] or again["warnings"]:
        lines.append("con el mapa lleno se esperaba 'sin cambios'; solo nombres de campo:")
        lines.extend(_names_of(again))
    if lines:
        return "FAIL", lines
    return "PASS", ["emparejada por prefijo con el mapa vacio y sin cambios: Planner devolvio el texto tal cual se escribio"]


def step_s5(ctx):
    missing = _needs_created(ctx)
    if missing:
        return "SKIPPED", missing
    refusal = _guard(ctx)
    if refusal is not None:
        return "FAIL", ["RECHAZADO, no se escribio nada: " + refusal]
    ident = ctx.mapping["cards"][KEY]
    task = ctx.client().request("GET", _TASK_PATH % ident)
    etag = task.get("@odata.etag") if type(task) is dict else None
    ctx.rows[0]["title"] = "Prueba sintetica c901 editada"
    preview = ctx.preview()
    problems = _preview_problems(preview)
    if problems:
        return "FAIL", problems
    found = [info for info in preview["writes"] if info.key == KEY and info.op == "update"]
    if len(preview["writes"]) != 1 or not found:
        return "FAIL", ["se esperaba una sola actualizacion de %s; se propuso: %s" % (KEY, ", ".join(_names_of(preview)) or "nada")]
    seen = found[0].fingerprint
    result = sp.sync_step(ctx.client(), ctx.plan, ctx.bucket, ctx.rows, ctx.mapping, KEY,
                          lambda info: info.fingerprint == seen, ctx.persist)
    if result.get("status") != "updated":
        return "FAIL", ["%s no se actualizo: %s" % (KEY, _failure_line(result))]
    again = ctx.preview()
    problems = _preview_problems(again)
    if problems:
        return "FAIL", problems
    if again["writes"]:
        return "FAIL", ["tras actualizar siguen propuestas: " + ", ".join(_names_of(again))]
    ctx.stale_etag = etag if type(etag) is str else None  # solo tras una escritura que si ocurrio y se comprobo
    return "PASS", ["%s actualizada y la lectura siguiente da 'sin cambios'" % KEY]


def step_s6(ctx):
    if ctx.stale_etag is None:
        return "SKIPPED", ["falta S5 con un ETag leido antes de actualizar en esta corrida"]
    refusal = _guard(ctx)
    if refusal is not None:
        return "FAIL", ["RECHAZADO, no se escribio nada: " + refusal]
    ident = ctx.mapping["cards"][KEY]
    body = {"title": S6_TITLE}  # distinto del actual y con prefijo: Planner solo choca (409) si el campo ya cambio
    client = ctx.client()
    reason = None
    status = None
    try:
        client.request("PATCH", _TASK_PATH % ident, body, etag=ctx.stale_etag)
    except sp.PlannerError as err:
        reason = err.reason
        status = err.http_status
    if reason is None:
        return "FAIL", ["se esperaba conflict con HTTP 409 y Planner acepto la escritura: anotalo en el registro de la guia "
                        "(la tarea de prueba quedo con el titulo nuevo, inocuo y con prefijo)"]
    lines = ["PATCH de otro titulo con el ETag leido antes de S5: %s%s" % (_safe(reason), _http(status))]
    if reason != "conflict" or status != 409:
        return "FAIL", lines + ["se esperaba conflict con HTTP 409: anotalo en el registro de la guia"]
    halted = None
    try:
        client.request("GET", _TASK_PATH % ident)
    except sp.PlannerError as err:
        halted = err.reason
    if halted != "conflict":
        return "FAIL", lines + ["tras el 409 el cliente no quedo detenido"]
    return "PASS", lines + ["fallo cerrado: tras el 409 el cliente no envia nada mas"]


STEP_FUNCTIONS = {"S1": step_s1, "S2": step_s2, "S3": step_s3, "S4": step_s4, "S5": step_s5, "S6": step_s6}


def run_step(ctx, sid, fn=None):
    """Ejecuta un paso; nunca lanza (salvo Ctrl+C). Devuelve el estado y deja las lineas ya emitidas."""
    function = STEP_FUNCTIONS[sid] if fn is None else fn
    try:
        status, lines = function(ctx)
    except sp.PlannerError as err:
        status, lines = "FAIL", ["error de Planner: %s%s" % (_safe(err.reason), _http(err.http_status))]
    except pm.MapError as err:
        status, lines = "FAIL", ["error de datos: %s" % _safe(err.reason)]
    except Exception as err:  # noqa: BLE001 - solo se imprime el nombre de la clase
        status, lines = "FAIL", ["error inesperado: " + type(err).__name__]
    ctx.emit("[%s] %s: %s" % (status, sid, TITLES[sid]))
    for line in lines:
        ctx.emit("      " + line)
    return status


BANNER = (
    "Prueba real de Planner, automatizada. LEE ESTO ANTES DE SEGUIR:",
    "- Este script CREA y ACTUALIZA una tarea con la clave c901 en el bucket indicado.",
    "- Publica en Planner un titulo y notas SINTETICOS; nada del proyecto real.",
    "- Nunca borra ni archiva nada: el cliente no borra, la tarea de prueba la borras tu a mano en Planner.",
    "- S6 envia a proposito un PATCH con otro titulo y un ETag viejo para ver el 409; si Planner lo aceptara, la tarea de prueba queda con ese titulo (inocuo, con prefijo).",
    "- Usa SOLO un plan y un bucket descartables, con una cuenta de prueba.",
    "- Hubo una corrida real el 2026-12-28 con el S6 anterior (S1 a S5 PASS, S6 FAIL por premisa falsa); el S6 nuevo no se ha vuelto a correr; el registro de la guia sigue vacio y lo no anotado sigue sin verificar (no esta verificado hasta que lo anotes en la guia).",
)

FINAL = (
    "La tarea creada por este script sigue en el bucket de Planner: borra el plan descartable al terminar.",
    "Cierra la sesion de Planner si no la vas a usar (/sl-planner login la repite) y cierra esta consola.",
    "No se probo: 429 real, paginacion de mas de un bucket lleno, ni las capas de sl_cli, el lanzador, las skills o Claude Code.",
)


MSG_SOURCE_NOT_DEVICE = ("credenciales de Planner: este script solo usa la fuente de codigo de dispositivo; SYNCLAYER_PLANNER_TOKEN_SOURCE "
                         "esta definida con otro valor (no se imprime): quitala antes de abrir la consola; no se abrio ninguna conexion")


class _SourceNotDevice(Exception):
    pass


def _real_credentials(environ):
    """Canjea el refresh token de la cache de c33 UNA vez (DPAPI real, sin protector). Devuelve MsCredentials. Antes de leer la
    configuracion o canjear nada exige la fuente de codigo de dispositivo (c38): con azcli o un valor no reconocido lanza _SourceNotDevice."""
    if sl_msauth.read_token_source(environ) != sl_msauth.SOURCE_DEVICE:
        raise _SourceNotDevice()
    config = sl_msauth.read_config(environ)
    cache = sl_msauth.TokenCache(root=sl_msauth.default_root(environ))
    return sl_msauth.refresh(config, cache)


def main(argv, environ, transport=None, ask=input, out=None, clock=None, sleep=None, credentials=None, isolated=None,
         tty=None):
    """Devuelve el codigo de salida: 0 sin FAIL; 1 con algun FAIL o si el bucket no es de esta prueba; 2 uso, modo no aislado,
    consola no interactiva en una corrida que escribe, confirmacion que no coincide o credenciales. `credentials`
    (inyectable) es una funcion sin argumentos que devuelve MsCredentials; por defecto, la cache real de c33. `isolated` y
    `tty` (inyectables) valen por defecto sys.flags.isolated y stdin y stdout interactivos."""
    stream = sys.stdout if out is None else out
    shown = []

    def emit(line):
        text = line.encode("ascii", "replace").decode("ascii")
        shown.append(text)
        stream.write(text + "\n")

    try:
        args = parse_args(argv)
    except UsageError as err:
        emit(str(err))
        emit(USAGE)
        return 2
    if not (bool(sys.flags.isolated) if isolated is None else isolated):
        emit(MSG_NOT_ISOLATED)
        return 2
    if args["writes"] and not (_default_tty() if tty is None else tty()):
        emit(MSG_NOT_TTY)
        return 2
    bad = _modules_problem()
    if bad is not None:
        emit(bad)
        return 1
    for line in BANNER:
        emit(line)
    if args["report"] is not None:
        emit("- El informe (--report) lleva ids del plan y de la tarea: guardalo fuera de cualquier repositorio.")
    code = 1
    try:
        confirmed = _confirm(args, ask, emit)
        if confirmed:
            token, problem = _credentials(environ, credentials)
            if problem is not None:
                emit(problem)
                return 2
            ctx = Context(token, args["plan"], args["bucket"], transport, ask, args["interactive"], emit, clock, sleep)
            token = None
            code = _run(ctx, args, emit)
        else:
            code = 2
    except KeyboardInterrupt:
        emit("Interrumpido con Ctrl+C: puede haber una escritura a medias; revisa el bucket de Planner a mano.")
        code = 1
    except Exception as err:  # noqa: BLE001 - solo se imprime el nombre de la clase
        emit("error inesperado: " + type(err).__name__)
        code = 1
    for line in FINAL:
        emit(line)
    if args["report"] is not None and not _write_report(args["report"], shown):
        emit("no se pudo escribir el informe (la ruta existe, esta dentro del repositorio o no se puede crear)")
        code = max(code, 1)
    return code


def _default_tty():
    try:
        return bool(sys.stdin.isatty() and sys.stdout.isatty())
    except (AttributeError, ValueError, OSError):
        return False


def _credentials(environ, injected):
    """(MsCredentials, None) o (None, texto fijo). Nunca repite un valor; ante un error inesperado solo el nombre de la clase."""
    try:
        token = _real_credentials(environ) if injected is None else injected()
    except _SourceNotDevice:
        return None, MSG_SOURCE_NOT_DEVICE
    except sl_msauth.MsAuthError as err:
        return None, "credenciales de Planner: %s (no se imprime ningun valor)" % err
    except Exception as err:  # noqa: BLE001
        return None, "credenciales de Planner: error inesperado %s (no se imprime ningun valor)" % type(err).__name__
    if type(token) is not sl_msauth.MsCredentials:
        return None, "credenciales de Planner: no son validas (no se imprime ningun valor)"
    return token, None


def _modules_problem():
    """Texto fijo si sl_planner o los modulos que importa no salen de la carpeta de este script (un homonimo de site-packages
    recibiria el token); None si todo esta en su sitio. Se comprueba ANTES de canjear las credenciales."""
    modules = (sl_planner, sl_plannermap, sl_msauth, sl_plannermap.sl_boardmap, sl_plannermap.sl_product,
               sl_plannermap.sl_boardmap.sl_board, sl_msauth.ui_config)
    here = Path(_TOOLS).resolve()
    for module in modules:
        try:
            ok = Path(module.__file__).resolve().parent == here
        except (AttributeError, TypeError, OSError, ValueError):
            ok = False
        if not ok:
            return "un modulo del motor no sale de la carpeta tools/ de este script: no se canjean las credenciales ni se hace nada"
    return None


def _ask_id(ask, prompt, expected):
    """Pregunta y compara con el id esperado; False ante otra cosa, EOF o una respuesta que no es texto."""
    try:
        typed = ask(prompt)
    except EOFError:
        return False
    return type(typed) is str and typed.strip() == expected


def _confirm(args, ask, emit):
    """Una corrida que escribe pide reescribir el id del plan Y el del bucket (o --confirm-plan y --confirm-bucket) ANTES de
    canjear la sesion. No comprueba que el bucket pertenezca al plan: eso lo dice Planner, no este script."""
    if not args["writes"]:
        return True
    ok = args["confirm"] is not None or _ask_id(
        ask, "[ID] Esta corrida ESCRIBE en un plan de Planner. Escribe de nuevo el id del plan para confirmar: ", args["plan"])
    ok = ok and (args["confirm_bucket"] is not None or _ask_id(
        ask, "[BUCKET] Escribe de nuevo el id del bucket donde se escribe: ", args["bucket"]))
    if not ok:
        emit("el id escrito no coincide con --plan o --bucket (o no hubo entrada): no se escribio nada")
    return ok


def _run(ctx, args, emit):
    steps = args["steps"]
    if any(s != "S1" for s in steps):
        refusal = _guard(ctx)
        if refusal is not None:
            emit("RECHAZADO, no se escribio nada: " + refusal)
            return 1
        emit("Bucket comprobado: solo tiene tareas de esta prueba (o esta vacio).")
    results = []
    for sid in ALL_STEPS:
        if sid not in steps:
            continue
        status = run_step(ctx, sid)
        results.append((sid, status))
        if sid == "S2" and status == "FAIL":
            emit("S2 fallo: el bucket no es el esperado; se corta la corrida sin escribir")
            break
    for line in format_summary(results):
        emit(line)
    return exit_code(results)


def _write_report(path, lines):
    if _inside_repo(path):
        return False
    try:
        with open(path, "x", encoding="ascii", newline="\n") as handle:
            handle.write("\n".join(lines) + "\n")
    except (OSError, ValueError):
        return False
    return True


if __name__ == "__main__":
    sys.tracebacklimit = 0
    sys.exit(main(sys.argv[1:], os.environ))
