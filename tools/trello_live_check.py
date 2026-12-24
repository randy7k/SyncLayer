"""Prueba real automatizada de la integracion con Trello (V1 a V6 y las rutas de configuracion guiada), para que la ejecute el USUARIO en su consola.

    python -I -B tools/trello_live_check.py --list ID_DE_LA_LISTA --this-list-is-disposable [--steps S1,S2,...]
                                            [--non-interactive] [--report ARCHIVO]

Usa el motor existente (`sl_trello`, con `sl_boardmap`) contra una lista DESCARTABLE de un tablero descartable: sin lanzador,
sin git y sin escribir archivos (salvo el informe opcional). De `sl_cli` solo usa dos funciones PURAS de S12 (la propuesta de
listas por nombre). El mapa vive en memoria y las filas son sinteticas (claves c901 a c905, nunca claves reales del proyecto).
S10 a S12 son de SOLO LECTURA (tableros, listas y propuesta por nombres) y no imprimen ningun nombre de Trello. Las credenciales salen SOLO de SYNCLAYER_TRELLO_KEY y
SYNCLAYER_TRELLO_TOKEN; nunca se imprimen, ni van en argumentos, archivos o excepciones.

Todo lo que se imprime sale de plantillas fijas y de datos del propio script (claves, ids, nombres de campo, estados enteros):
JAMAS se imprime texto devuelto por Trello. Nunca borra ni archiva nada, y no abre ninguna puerta de red propia: toda peticion
pasa por `sl_trello.Client`. La unica excepcion de nombre de modulo es `os`, y solo para `os.environ` al arrancar.
Al importarse importa `sl_cli`, que puede terminar el proceso con exit 1 si falla la carga de sus modulos; fuera de eso no hace nada. Nunca se ha ejecutado contra un Trello real: nada de lo que hace esta verificado.
"""

import os
import re
import secrets
import sys
from pathlib import Path

_TOOLS = str(Path(__file__).resolve().parent)
if _TOOLS not in sys.path:
    sys.path.insert(0, _TOOLS)  # al principio: con -I un modulo homonimo de site-packages no debe ganar

import sl_boardmap  # noqa: E402
import sl_cli  # noqa: E402
import sl_trello  # noqa: E402

st = sl_trello

ALL_STEPS = ("S1", "S2", "S3", "S4", "S5", "S6", "S7", "S8", "S10", "S11", "S12")
SEMI_MANUAL = ("S6", "S7", "S8")
LIVE_KEYS = ("c901", "c902", "c903")
ALL_KEYS = ("c901", "c902", "c903", "c904", "c905")
FLAG_DISPOSABLE = "--this-list-is-disposable"
FLAG_CONFIRM = "--confirm-list"
WRITE_STEPS = ("S3", "S5")
READ_ONLY_STEPS = ("S10", "S11", "S12")
REPO_ROOT = Path(_TOOLS).parent

TITLES = {
    "S1": "credenciales falsas: estado HTTP real",
    "S2": "vista previa de una lista vacia: solo altas",
    "S3": "crear c901 a c903 (una escritura por invocacion)",
    "S4": "ida y vuelta e idempotencia: sin cambios",
    "S5": "actualizar el titulo de c901",
    "S6": "marcador plantado (duplicado de c902)",
    "S7": "tarjeta archivada (c903)",
    "S8": "tarjeta eliminada (c902) y sondeo de c901, c902 y c903",
    "S10": "tableros: el tablero descartable aparece (solo lectura)",
    "S11": "listas del tablero y datos de la lista usada (solo lectura)",
    "S12": "propuesta de listas por nombre (solo lectura)",
}

USAGE = ("uso: python -I -B tools/trello_live_check.py --list ID_DE_24_HEX " + FLAG_DISPOSABLE
         + " [--steps S1,S2,...|all] [--non-interactive] [--confirm-list ID] [--report ARCHIVO]")

_MARKER_RE = re.compile(re.escape(sl_boardmap.CARD_MARKER) + r"c9[0-9]{2}")
_LIST_PATH = "/1/lists/%s/cards"
_CARD_PATH = "/1/cards/%s?fields=name,desc,closed,idList"


class UsageError(Exception):
    """Error de uso: el mensaje es fijo y nunca repite el valor recibido."""


# ---------------------------------------------------------------------------------------------------------------------
# Partes puras

def parse_args(argv):
    """argv -> dict con list, steps (tupla), interactive, report. Lanza UsageError con un mensaje fijo. Sin eco de valores."""
    if type(argv) not in (list, tuple):
        raise UsageError("argumentos invalidos")
    list_id = None
    steps = None
    interactive = True
    report = None
    confirm = None
    disposable = False
    i = 0
    items = list(argv)
    while i < len(items):
        token = items[i]
        if token == FLAG_DISPOSABLE:
            disposable = True
        elif token == "--non-interactive":
            interactive = False
        elif token in ("--list", "--steps", "--report", FLAG_CONFIRM):
            if i + 1 >= len(items) or type(items[i + 1]) is not str:
                raise UsageError("falta el valor de una opcion")
            value = items[i + 1]
            i += 1
            if token == "--list":
                list_id = value
            elif token == "--steps":
                steps = value
            elif token == FLAG_CONFIRM:
                confirm = value
            else:
                report = value
        else:
            raise UsageError("argumento desconocido")
        i += 1
    if not disposable:
        raise UsageError("falta la bandera " + FLAG_DISPOSABLE + ": confirma que la lista es de un tablero descartable")
    if list_id is None or not sl_boardmap.valid_trello_id(list_id):
        raise UsageError("--list debe ser un id de 24 caracteres hexadecimales en minuscula")
    chosen = _parse_steps(steps, interactive)
    if report is not None and (report == "" or "\x00" in report or report.startswith("-")):
        raise UsageError("--report no es una ruta valida")
    if report is not None and _inside_repo(report):
        raise UsageError("--report no puede quedar dentro del repositorio: lleva ids de lista y de tarjetas y no debe versionarse")
    writes = any(s in WRITE_STEPS for s in chosen)
    if confirm is not None and confirm != list_id:
        raise UsageError(FLAG_CONFIRM + " no coincide con --list")
    if writes and confirm is None and not interactive:
        raise UsageError("sin consola, los pasos que escriben exigen " + FLAG_CONFIRM + " con el mismo id que --list")
    return {"list": list_id, "steps": chosen, "interactive": interactive, "report": report, "confirm": confirm,
            "writes": writes}


def _inside_repo(path):
    """True si la ruta (resuelta) cae dentro de la raiz del repositorio (la carpeta padre de tools/) o no se puede resolver."""
    try:
        Path(path).resolve().relative_to(REPO_ROOT.resolve())
    except ValueError:
        return False
    except OSError:
        return True
    return True


def _parse_steps(text, interactive):
    if text is None:
        return tuple(s for s in ALL_STEPS if interactive or s not in SEMI_MANUAL)
    if text == "all":
        return ALL_STEPS
    parts = text.split(",")
    for part in parts:
        if part not in ALL_STEPS:
            raise UsageError("--steps solo admite S1 a S8 y S10 a S12, separados por comas, o all")
    return tuple(s for s in ALL_STEPS if s in parts)


def guard_problem(raw):
    """Respuesta de la lista -> None si TODAS sus tarjetas llevan el marcador de una clave c9xx; si no, un texto fijo.
    Rechaza una lista con tarjetas que no son de esta prueba (o con otra forma). NO impide escribir en una lista VACIA de un
    tablero real (por eso main exige reescribir el id de la lista) ni ve las tarjetas archivadas, que la API no devuelve."""
    if type(raw) is not list:
        return "la respuesta de la lista no tiene la forma esperada"
    foreign = 0
    for item in raw:
        desc = item.get("desc") if type(item) is dict else None
        if type(desc) is not str or _MARKER_RE.fullmatch(desc.split("\n", 1)[0]) is None:
            foreign += 1
    if foreign:
        return "la lista tiene %d tarjeta(s) que no son de esta prueba" % foreign
    return None


def make_rows():
    """Cinco filas sinteticas c901 a c905 con la forma de sl_board.preview_rows (los textos son de la prueba)."""
    notes = {"version": "0.0.1", "notes": "- nota sintetica uno\n- nota sintetica dos", "notes_state": "ok"}
    rows = []
    for number, key in enumerate(ALL_KEYS, start=1):
        rows.append({"key": key, "title": "Prueba sintetica " + key, "status": "Backlog", "points": None,
                     "tokens": None, "release": None})
    rows[1]["status"] = "In Progress"
    rows[1]["points"] = 3
    rows[2]["points"] = 5
    rows[2]["tokens"] = 1200
    rows[2]["release"] = notes
    return rows


def format_summary(results):
    """results: lista de (paso, estado) -> lineas de la tabla final (texto fijo)."""
    lines = ["Resumen:"]
    for sid, status in results:
        lines.append("  %-3s %-11s %s" % (sid, status, TITLES[sid]))
    lines.append("  S9  NO PROBADO  429 real y visibilidad: no se fuerzan desde este script")
    return lines


def exit_code(results):
    return 1 if any(status == "FAIL" for _sid, status in results) else 0


# ---------------------------------------------------------------------------------------------------------------------
# Contexto y ejecucion

class Context:
    def __init__(self, credentials, list_id, transport, ask, interactive, emit, clock, sleep):
        self.credentials = credentials
        self.list_id = list_id
        self.transport = transport
        self.ask = ask
        self.interactive = interactive
        self.emit = emit
        self.clock = clock
        self.sleep = sleep
        self.rows = make_rows()
        self.mapping = {"schema": 1, "cards": {}}
        self.archived_asked = False
        self.s3_ok = False
        self.board_id = None

    def client(self, credentials=None):
        """Un Client nuevo por operacion (cada uno vive UNA invocacion de 300 s; las esperas manuales no lo agotan)."""
        kwargs = {"transport": self.transport}
        if self.clock is not None:
            kwargs["clock"] = self.clock
        if self.sleep is not None:
            kwargs["sleep"] = self.sleep
        return st.Client(self.credentials if credentials is None else credentials, **kwargs)

    def live_rows(self):
        return [row for row in self.rows if row["key"] in LIVE_KEYS]

    def persist(self, key, ident):
        self.mapping["cards"][key] = ident
        return True

    def mapped(self):
        return self.s3_ok and all(key in self.mapping["cards"] for key in LIVE_KEYS)

    def preview(self, rows=None):
        return st.preview_step(self.client(), self.list_id, self.rows if rows is None else rows, self.mapping)

    def write_keys(self, preview):
        return [info.key for info in preview["writes"]]


def _safe(reason):
    return reason if type(reason) is str and (reason in st.REASONS or reason in sl_boardmap.ERROR_REASONS) else "desconocido"


def _http(status):
    return " (estado HTTP %d)" % status if type(status) is int and 100 <= status <= 599 else ""


def _failure_line(result):
    return "fallo del motor: %s%s" % (_safe(result.get("reason")), _http(result.get("http_status")))


def _preview_problems(preview):
    """Lineas de FAIL si la vista previa no se pudo leer o esta bloqueada; lista vacia si esta bien."""
    if preview["code"] != 0:
        return ["no se pudo leer o evaluar la lista: %s%s" % (_safe(preview["reason"]), _http(preview.get("http_status")))]
    if preview["blocked"]:
        plan = preview.get("plan") or {}
        reasons = list(preview["view_problems"]) + list(plan.get("problems") or [])
        shown = [_pair(item) for item in reasons]
        return ["el plan quedo bloqueado: " + (", ".join(shown) or "motivo desconocido")]
    return []


_KEY_RE = re.compile(r"c[0-9]{2,4}\Z")
_PROBLEM_WORDS = (tuple(sl_boardmap.PROBLEM_REASONS) + tuple(sl_boardmap.MATCH_REASONS) + ("moved",))


def _pair(item):
    """(motivo, clave) -> texto; solo si el motivo es de las listas cerradas y la clave tiene la forma cNN; si no, 'desconocido'."""
    if (type(item) is tuple and len(item) == 2 and item[0] in _PROBLEM_WORDS and type(item[1]) is str
            and _KEY_RE.match(item[1])):
        return "%s %s" % item
    return "desconocido"


def _names_of(preview):
    return ["%s %s campos=%s" % (info.key, info.op, ",".join(info.fields) or "-") for info in preview["writes"]]


def step_s1(ctx):
    bad = st.Credentials(secrets.token_hex(16), secrets.token_hex(16))
    reason = None
    status = None
    message = ""
    try:
        ctx.client(bad).request("GET", _LIST_PATH % ctx.list_id)
    except st.TrelloError as err:
        reason = err.reason
        status = err.http_status
        message = str(err)
    if reason is None:
        return "FAIL", ["Trello acepto unas credenciales inventadas: no deberia"]
    if reason != "status":
        return "FAIL", ["el error no fue de estado: %s" % _safe(reason)]
    if "oauth" in message.lower() or "Authorization" in message:
        return "FAIL", ["el mensaje de error parece contener credenciales"]
    lines = ["estado HTTP real con credenciales falsas: %s" % (status if type(status) is int else "desconocido")]
    if status != 401:
        lines.append("no fue 401: anotalo en el registro de la guia")
    return "PASS", lines


def step_s2(ctx):
    preview = ctx.preview()
    problems = _preview_problems(preview)
    if problems:
        return "FAIL", problems
    lines = ["tarjetas en la lista: %s" % preview["listed"]]
    if preview["listed"] != 0:
        return "FAIL", lines + ["la lista no esta vacia: usa una lista nueva y descartable para cada corrida"]
    ops = sorted(set(info.op for info in preview["writes"]))
    if ops != ["create"] or len(preview["writes"]) != len(ALL_KEYS):
        return "FAIL", lines + ["se esperaban %d altas y nada mas; se propuso: %s" % (len(ALL_KEYS), ", ".join(_names_of(preview)) or "nada")]
    return "PASS", lines + ["propuestas %d altas y ninguna otra operacion" % len(ALL_KEYS)]


def step_s3(ctx):
    lines = []
    for key in LIVE_KEYS:
        refusal = _guard(ctx)
        if refusal is not None:
            return "FAIL", lines + ["RECHAZADO, no se escribio mas: " + refusal]
        preview = ctx.preview(ctx.live_rows())
        problems = _preview_problems(preview)
        if problems:
            return "FAIL", lines + problems
        found = [info for info in preview["writes"] if info.key == key and info.op == "create"]
        if not found:
            return "FAIL", lines + ["no se propuso crear " + key]
        seen = found[0].fingerprint

        def confirm(info, seen=seen):
            return info.fingerprint == seen

        result = st.sync_step(ctx.client(), ctx.list_id, ctx.live_rows(), ctx.mapping, key, confirm, ctx.persist)
        if result.get("status") != "created":
            return "FAIL", lines + ["%s no se creo: %s" % (key, result.get("status") or _failure_line(result))]
        lines.append("%s creada, id %s" % (key, result["id"]))
    ctx.s3_ok = True
    return "PASS", lines


def _needs_created(ctx):
    if not ctx.mapped():
        return ["falta S3 con PASS en esta corrida: el mapa en memoria no tiene c901 a c903"]
    return []


def step_s4(ctx):
    missing = _needs_created(ctx)
    if missing:
        return "SKIPPED", missing
    preview = ctx.preview(ctx.live_rows())
    problems = _preview_problems(preview)
    if problems:
        return "FAIL", problems
    lines = ["tarjetas en la lista: %s" % preview["listed"]]
    if preview["writes"] or preview["warnings"]:
        lines.append("se esperaba 'sin cambios' y hubo diferencias (solo nombres de campo):")
        lines.extend(_names_of(preview))
        lines.extend("aviso %s %s" % pair for pair in preview["warnings"])
        return "FAIL", lines
    return "PASS", lines + ["sin cambios: Trello devolvio el texto tal cual se escribio"]


def step_s5(ctx):
    missing = _needs_created(ctx)
    if missing:
        return "SKIPPED", missing
    refusal = _guard(ctx)
    if refusal is not None:
        return "FAIL", ["RECHAZADO, no se escribio nada: " + refusal]
    ctx.rows[0]["title"] = "Prueba sintetica c901 editada"
    rows = ctx.live_rows()
    preview = ctx.preview(rows)
    problems = _preview_problems(preview)
    if problems:
        return "FAIL", problems
    found = [info for info in preview["writes"] if info.key == "c901" and info.op == "update"]
    if len(preview["writes"]) != 1 or not found:
        return "FAIL", ["se esperaba una sola actualizacion de c901; se propuso: " + (", ".join(_names_of(preview)) or "nada")]
    seen = found[0].fingerprint
    result = st.sync_step(ctx.client(), ctx.list_id, rows, ctx.mapping, "c901",
                          lambda info: info.fingerprint == seen, ctx.persist)
    if result.get("status") != "updated":
        return "FAIL", ["c901 no se actualizo: %s" % (result.get("status") or _failure_line(result))]
    again = ctx.preview(rows)
    problems = _preview_problems(again)
    if problems:
        return "FAIL", problems
    if again["writes"]:
        return "FAIL", ["tras actualizar siguen propuestas: " + ", ".join(_names_of(again))]
    return "PASS", ["c901 actualizada y la lectura siguiente da 'sin cambios'"]


def _ask(ctx, prompt):
    """True si el usuario contesto; False si no hay entrada (EOF)."""
    try:
        ctx.ask(prompt)
    except EOFError:
        return False
    return True


def step_s6(ctx):
    missing = _needs_created(ctx)
    if missing:
        return "SKIPPED", missing
    for line in ("En Trello, en ESA lista, crea a mano una tarjeta nueva con el titulo 'plantada c902'.",
                 "Su descripcion debe empezar, en la primera linea, por exactamente:  synclayer-card: c902",
                 "No toques las demas tarjetas."):
        ctx.emit("  " + line)
    if not _ask(ctx, "[S6] Pulsa Enter cuando la hayas creado: "):
        return "SKIPPED", ["sin entrada del usuario"]
    preview = ctx.preview(ctx.live_rows())
    problems = _preview_problems(preview)
    if problems:
        return "FAIL", problems
    lines = []
    if ("duplicate_marker", "c902") not in preview["warnings"]:
        lines.append("no hubo aviso duplicate_marker para c902 (avisos: %s)"
                     % (", ".join("%s %s" % pair for pair in preview["warnings"]) or "ninguno"))
    if "c902" in ctx.write_keys(preview):
        lines.append("se propuso una escritura para c902")
    result = st.sync_step(ctx.client(), ctx.list_id, ctx.live_rows(), ctx.mapping, "c902", lambda info: False, ctx.persist)
    if result.get("status") != "nothing":
        lines.append("sync_step de c902 no dio 'nothing': %s" % (result.get("status") or _failure_line(result)))
    if lines:
        return "FAIL", lines
    return "PASS", ["aviso duplicate_marker para c902 y ninguna escritura sobre c902"]


def step_s7(ctx):
    missing = _needs_created(ctx)
    if missing:
        return "SKIPPED", missing
    ctx.emit("  En Trello, ARCHIVA (no la elimines) la tarjeta de c903: la que tiene el titulo 'Prueba sintetica c903'.")
    ctx.emit("  (id de la tarjeta, solo como dato; la interfaz de Trello no lo muestra: %s)" % ctx.mapping["cards"]["c903"])
    if not _ask(ctx, "[S7] Pulsa Enter cuando la hayas archivado: "):
        return "SKIPPED", ["sin entrada del usuario"]
    ctx.archived_asked = True
    preview = ctx.preview(ctx.live_rows())
    problems = _preview_problems(preview)
    if problems:
        return "FAIL", problems
    lines = []
    if ("archived", "c903") not in preview["warnings"]:
        lines.append("no hubo aviso archived para c903")
    if "c903" in ctx.write_keys(preview):
        lines.append("se propuso una escritura para c903")
    others = [name for name in _names_of(preview) if not name.startswith("c903")]
    if others:
        lines.append("las otras claves cambiaron: " + ", ".join(others))
    result = st.sync_step(ctx.client(), ctx.list_id, ctx.live_rows(), ctx.mapping, "c903", lambda info: False, ctx.persist)
    if result.get("status") != "nothing":
        lines.append("sync_step de c903 no dio 'nothing': %s" % (result.get("status") or _failure_line(result)))
    if lines:
        return "FAIL", lines
    return "PASS", ["aviso archived para c903, c903 se salta y las demas claves no cambian"]


def _list_board(ctx):
    """list_info de la lista usada -> (datos, None) o (None, lineas de FAIL). Solo GET."""
    info = st.list_info(ctx.client(), ctx.list_id)
    if info["id"] != ctx.list_id:  # defensa en profundidad: list_info ya valida el id y falla con bad_response
        return None, ["la lista devuelta no es la pedida"]
    return info, None


def step_s10(ctx):
    info, bad = _list_board(ctx)
    if bad:
        return "FAIL", bad
    board = info["idBoard"]
    found = st.list_boards(ctx.client())
    ids = [item["id"] for item in found["items"]]
    lines = ["tableros abiertos leidos: %d (y %d mas fuera del tope, %d filas descartadas)"
             % (len(ids), found["more"], found["skipped"]), "tablero de la lista usada: " + board]
    if board not in ids:
        if found["more"]:
            return "SKIPPED", lines + ["hay tableros fuera del tope de lectura: no se puede afirmar que falte (inconcluso)"]
        return "FAIL", lines + ["el tablero de la lista no aparece entre los tableros abiertos del token"]
    ctx.board_id = board
    return "PASS", lines + ["el tablero descartable aparece por su id"]


def step_s11(ctx):
    info, bad = _list_board(ctx)
    if bad:
        return "FAIL", bad
    board = info["idBoard"]
    lines = ["lista %s: closed=%s, tablero %s" % (info["id"], "true" if info["closed"] else "false", board)]
    problems = []
    if info["closed"]:
        problems.append("la lista esta archivada (closed true)")
    if ctx.board_id is not None and ctx.board_id != board:
        problems.append("idBoard no coincide con el tablero hallado en S10")
    lists = st.board_lists(ctx.client(), board)
    ids = [item["id"] for item in lists["items"]]
    lines.append("listas abiertas del tablero: %d (y %d mas fuera del tope)" % (len(ids), lists["more"]))
    absent = ctx.list_id not in ids
    if absent and lists["more"] and not problems:
        return "SKIPPED", lines + ["hay listas fuera del tope de lectura: no se puede afirmar que falte (inconcluso)"]
    if absent:
        problems.append("la lista usada no aparece entre las listas abiertas de su tablero")
    if problems:
        return "FAIL", lines + problems
    compared = "idBoard coincide" if ctx.board_id is not None else "sin S10: idBoard no comparado"
    return "PASS", lines + [compared + " y la lista esta abierta y listada"]


def step_s12(ctx):
    info, bad = _list_board(ctx)
    if bad:
        return "FAIL", bad
    lists = st.board_lists(ctx.client(), info["idBoard"])
    pairs = [(item["id"], item["name"]) for item in lists["items"]]
    proposal = sl_cli._board_propose(pairs)
    ambiguous = sl_cli._board_ambiguous(pairs)
    states = [state for state, _names in sl_cli.BOARD_STATE_NAMES]
    lines = ["listas leidas: %d" % len(pairs)]
    if lists["more"]:
        # como `board lists`: con listas sin mostrar no se propone nada (inconcluso)
        return "SKIPPED", lines + ["hay listas fuera del tope de lectura: no se propone ninguna (inconcluso)"]
    for state in states:
        if state in proposal:
            lines.append("estado %s -> lista %s" % (state, proposal[state]))
    ids = list(proposal.values())
    # defensa en profundidad: la propuesta ya sale de `pairs` (ids unicos); se vuelve a comprobar a proposito
    if len(proposal) == len(states) and len(set(ids)) == len(ids) and all(i in [p[0] for p in pairs] for i in ids):
        return "PASS", lines + ["la propuesta empareja los %d estados por nombre" % len(states)]
    missing = [state for state in states if state not in proposal and state not in ambiguous]
    if missing:
        lines.append("sin lista para: " + ", ".join(missing))
    if ambiguous:
        lines.append("ambiguos (mas de una lista): " + ", ".join(ambiguous))
    lines.append("en Trello, crea a mano en ese tablero listas llamadas Backlog, Por hacer, En curso, Hecho y Cancelada y repite S12")
    if lists["more"]:
        lines.append("hay listas fuera del tope de lectura")
    return "SKIPPED", lines


def step_s8(ctx):
    missing = _needs_created(ctx)
    if missing:
        return "SKIPPED", missing
    ident = ctx.mapping["cards"]["c902"]
    ctx.emit("  En Trello, ELIMINA la tarjeta ORIGINAL de c902: la que tiene el titulo 'Prueba sintetica c902'.")
    ctx.emit("  Trello solo deja eliminar una tarjeta tras archivarla: archivala y luego usa 'Eliminar'; archivarla sola no vale.")
    ctx.emit("  NO elimines la que plantaste a mano en S6 ('plantada c902').")
    ctx.emit("  (id de la tarjeta, solo como dato; la interfaz de Trello no lo muestra: %s)" % ident)
    if not _ask(ctx, "[S8] Pulsa Enter cuando la hayas borrado: "):
        return "SKIPPED", ["sin entrada del usuario"]
    lines = []
    ok = True
    expected = [("c902", "absent"), ("c901", "present")]
    if ctx.archived_asked:
        expected.append(("c903", "archived"))
    for key, want in expected:
        result = st.probe_card(ctx.client(), ctx.list_id, ctx.mapping["cards"][key])
        lines.append("%s: estado %s (se esperaba %s)%s" % (key, result["state"], want, _http(result["http_status"])))
        if result["state"] != want:
            ok = False
    reason = None
    status = None
    try:
        ctx.client().request("GET", _CARD_PATH % ident)
    except st.TrelloError as err:
        reason = err.reason
        status = err.http_status
    lines.append("GET por id de c902: %s" % ("estado HTTP %s" % status if type(status) is int else
                                             "sin error" if reason is None else "error " + _safe(reason)))
    if status != st.UNMAP_ABSENT_STATUS:
        ok = False
        lines.append("el estado de una tarjeta borrada no fue %d: anotalo en el registro" % st.UNMAP_ABSENT_STATUS)
    return ("PASS" if ok else "FAIL"), lines


STEP_FUNCTIONS = {"S1": step_s1, "S2": step_s2, "S3": step_s3, "S4": step_s4, "S5": step_s5, "S6": step_s6,
                  "S7": step_s7, "S8": step_s8, "S10": step_s10, "S11": step_s11, "S12": step_s12}


def run_step(ctx, sid, fn=None):
    """Ejecuta un paso; nunca lanza (salvo Ctrl+C). Devuelve el estado y deja las lineas ya emitidas."""
    function = STEP_FUNCTIONS[sid] if fn is None else fn
    try:
        status, lines = function(ctx)
    except st.TrelloError as err:
        status, lines = "FAIL", ["error de Trello: %s%s" % (_safe(err.reason), _http(err.http_status))]
    except sl_boardmap.MapError as err:
        status, lines = "FAIL", ["error de datos: %s" % _safe(err.reason)]
    except Exception as err:  # noqa: BLE001 - solo se imprime el nombre de la clase
        status, lines = "FAIL", ["error inesperado: " + type(err).__name__]
    ctx.emit("[%s] %s: %s" % (status, sid, TITLES[sid]))
    for line in lines:
        ctx.emit("      " + line)
    return status


BANNER = (
    "Prueba real de Trello, automatizada. LEE ESTO ANTES DE SEGUIR:",
    "- Este script CREA y ACTUALIZA tarjetas con las claves c901 a c905 en la lista indicada (en la practica c901 a c903).",
    "- Publica en Trello titulos y notas SINTETICOS; nada del proyecto real.",
    "- Nunca borra ni archiva nada: las bajas de S7 (archivar) y S8 (archivar y eliminar) las haces tu a mano en Trello.",
    "- Usa SOLO un tablero y una lista descartables, con una key y un token de expiracion corta.",
    "- Nunca se ha ejecutado contra un Trello real: lo que informa no esta verificado hasta que lo anotes en la guia.",
)

FINAL = (
    "Las tarjetas creadas por este script siguen en la lista de Trello: borra el tablero descartable al terminar.",
    "Revoca el token de Trello y cierra esta consola (o borra las variables SYNCLAYER_TRELLO_*).",
    "No se probo: 429 real, paginacion y el limite de 50 tarjetas, ni las capas de sl_cli, el lanzador, las skills o Claude Code.",
)


def main(argv, environ, transport=None, ask=input, out=None, clock=None, sleep=None):
    """Devuelve el codigo de salida: 0 sin FAIL; 1 con algun FAIL o si la lista no es de esta prueba; 2 uso o credenciales."""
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
    bad = _modules_problem()
    if bad is not None:
        emit(bad)
        return 1
    credentials = None
    problem = None
    try:
        credentials = sl_trello.read_credentials(environ)
    except st.TrelloError as err:
        problem = err.reason
    if problem is not None:
        emit("credenciales: " + ("faltan las variables SYNCLAYER_TRELLO_KEY y SYNCLAYER_TRELLO_TOKEN"
                                  if problem == "no_credentials" else "no tienen la forma esperada")
             + " (no se imprime ningun valor)")
        return 2
    for line in BANNER:
        if line is BANNER[1] and all(s in READ_ONLY_STEPS for s in args["steps"]):
            line = "- Ninguno de los pasos elegidos escribe en Trello (no crean ni actualizan tarjetas); con otros pasos el script puede crear y actualizar c901 a c905."
        emit(line)
    if args["report"] is not None:
        emit("- El informe (--report) lleva ids del tablero, de sus listas y de las tarjetas: guardalo fuera de cualquier repositorio.")
    ctx = Context(credentials, args["list"], transport, ask, args["interactive"], emit, clock, sleep)
    try:
        code = _body(ctx, args, emit)
    except KeyboardInterrupt:
        emit("Interrumpido con Ctrl+C: puede haber una escritura a medias; revisa la lista de Trello a mano.")
        code = 1
    for line in FINAL:
        emit(line)
    if args["report"] is not None and not _write_report(args["report"], shown):
        emit("no se pudo escribir el informe (la ruta existe o no se puede crear)")
        code = max(code, 1)
    return code


def _modules_problem():
    """Texto fijo si sl_trello o los modulos que importa no salen de la carpeta de este script (un homonimo de site-packages
    recibiria las credenciales); None si todo esta en su sitio. Se comprueba ANTES de leer las credenciales."""
    # sl_cli y lo que sl_cli importa tambien se ejecutan al importar
    modules = (sl_trello, sl_boardmap, sl_boardmap.sl_board, sl_boardmap.sl_product, sl_cli,
               sl_cli.ui_config, sl_cli.ui_jobs, sl_cli.ui_server)
    here = Path(_TOOLS).resolve()
    for module in modules:
        try:
            ok = Path(module.__file__).resolve().parent == here
        except (AttributeError, TypeError, OSError, ValueError):
            ok = False
        if not ok:
            return "un modulo del motor no sale de la carpeta tools/ de este script: no se leen las credenciales ni se hace nada"
    return None


def _body(ctx, args, emit):
    if args["writes"] and args["confirm"] is None:
        typed = None
        try:
            typed = ctx.ask("[ID] Esta corrida ESCRIBE en una lista de Trello. Escribe de nuevo el id de la lista para confirmar: ")
        except EOFError:
            typed = None
        if typed is None or type(typed) is not str or typed.strip() != args["list"]:
            emit("el id escrito no coincide con --list (o no hubo entrada): no se escribio nada")
            return 2
    return _run(ctx, args, emit)


def _guard(ctx):
    """None si la lista es de esta prueba; si no, el texto fijo del rechazo."""
    raw = None
    reason = None
    status = None
    try:
        raw = ctx.client().request("GET", _LIST_PATH % ctx.list_id)
    except st.TrelloError as err:
        reason = err.reason
        status = err.http_status
    if reason is not None:
        return "no se pudo leer la lista: %s%s" % (_safe(reason), _http(status))
    return guard_problem(raw)


def _run(ctx, args, emit):
    steps = args["steps"]
    if any(s != "S1" for s in steps):
        refusal = _guard(ctx)
        if refusal is not None:
            emit("RECHAZADO, no se escribio nada: " + refusal)
            return 1
        emit("Lista comprobada: solo tiene tarjetas de esta prueba (o esta vacia).")
    results = []
    for sid in ALL_STEPS:
        if sid not in steps:
            continue
        if sid in SEMI_MANUAL and not ctx.interactive:
            emit("[SKIPPED] %s: %s" % (sid, TITLES[sid]))
            emit("      paso semimanual y --non-interactive")
            results.append((sid, "SKIPPED"))
            continue
        status = run_step(ctx, sid)
        results.append((sid, status))
        if sid == "S2" and status == "FAIL":
            emit("S2 fallo: la lista no es la esperada; se corta la corrida sin escribir")
            break
    for line in format_summary(results):
        emit(line)
    return exit_code(results)


def _write_report(path, lines):
    try:
        with open(path, "x", encoding="ascii", newline="\n") as handle:
            handle.write("\n".join(lines) + "\n")
    except (OSError, ValueError):
        return False
    return True


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:], os.environ))
