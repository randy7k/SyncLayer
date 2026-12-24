"""Datos del Dashboard del proyecto (tarjeta c18): construccion pura del diccionario que leeran c19 y c20.

Solo biblioteca estandar (`datetime`) y atributos cerrados de sl_product. Sin E/S, sin red, sin procesos y sin entorno:
recibe datos ya leidos y validados por el lector de sl_cli y devuelve un diccionario con EXACTAMENTE las claves de TOP_KEYS.
Nunca devuelve descripcion, criterios, slug, ID, rama, requisito ni dependencias de una tarjeta; los titulos salen tal cual
(quien los muestre debe escaparlos). Un estado ausente o invalido no lanza: da `valid` falso y un mensaje fijo.
"""

import datetime

import sl_product

STATE_STATUSES = ("ok", "absent", "invalid", "internal")
PRD_STATUSES = ("ok", "absent", "invalid")
APPROVAL_STATUSES = ("draft", "approved", "changed")
CARDS_STATUSES = ("ok", "absent", "unreadable")
BOARD_STATUSES = ("configured", "not_configured")
MESSAGES = {
    "absent": "todavia no hay estado del producto (docs/product/product.json): el usuario lo crea al aprobar el PRD con /sl-prd approve",
    "invalid": "el estado del producto no se pudo validar: el Dashboard no lo repara; el usuario lo corrige o lo restaura desde el control de versiones",
    "internal": "fallo interno de la herramienta al leer el producto: no hace falta tocar ningun archivo; el usuario puede repetirlo y avisar si sigue",
}
MSG_CARDS_UNREADABLE = "la carpeta de tarjetas no se pudo leer"
MSG_NO_SPRINT = "no hay sprint en curso"
MSG_TOKENS_STALE = "la cifra es la ultima medida guardada y puede estar desfasada"
TOP_KEYS = ("valid", "state_status", "message", "prd", "prd_approval", "board", "generated", "sprint", "doing", "done", "upcoming",
            "planned", "problems", "counts")
SPRINT_KEYS = ("n", "tokens_spent", "measured", "tokens_note", "budget_tokens", "points_committed", "points_done", "days_used",
               "cap_days", "cap_expired", "integration_branch_set", "cards_total", "columns")
PLANNED_KEYS = ("n", "cards", "points_estimated", "cards_total")
CARD_KEYS = ("key", "title", "state", "points", "estimate", "priority", "blocked")
COUNT_KEYS = ("card_files", "cards_status", "admitted", "backlog", "todo", "doing", "done", "cancelled", "new", "blocked", "problems",
              "sprint_message")
NEXT_KEYS = ("key", "label", "title", "blocked")
FIGURE_KEYS = ("tokens_spent", "measured", "cap_expired", "next", "new", "records")
NEW = "nueva"
COLUMNS = (NEW,) + sl_product.STATES
NEXT_LABELS = ("En curso", "Tarjeta")
ERROR_REASONS = ("bad_input", "bad_state")

_FMT = "%Y-%m-%dT%H:%M:%SZ"
_ERROR_TEXT = {
    "bad_input": "los datos entregados al Dashboard no tienen la forma esperada",
    "bad_state": "el estado del producto no tiene la forma esperada",
}


class DashError(ValueError):
    """Error del Dashboard; `reason` sale de ERROR_REASONS y el mensaje es fijo, sin datos."""

    def __init__(self, reason):
        self.reason = reason
        ValueError.__init__(self, _ERROR_TEXT[reason])


def _is_int(value):
    return type(value) is int


def _count(value):
    return _is_int(value) and 0 <= value <= sl_product.MEASURE_MAX


def _parse(text):
    """Instante `AAAA-MM-DDTHH:MM:SSZ` o None si no se entiende."""
    if type(text) is not str or sl_product.TIMESTAMP_RE.fullmatch(text) is None:   # forma exacta: sin campos sin relleno ni digitos Unicode
        return None
    try:
        return datetime.datetime.strptime(text, _FMT)
    except (OverflowError, ValueError):
        return None


def valid_instant(text):
    """Verdadero si `text` es un instante `AAAA-MM-DDTHH:MM:SSZ` que se entiende."""
    return _parse(text) is not None


def days_used(started, now):
    """Dias completos transcurridos entre `started` y `now` (D3): el sprint vence justo cuando el resultado es igual al
    tope, la misma frontera (`>=`) que `_sprint_cap_expired` de sl_cli. Un reloj anterior al inicio da 0. Texto que no se
    entiende (o None) da None. Diferencia declarada: `_sprint_cap_expired` da None si `started` mas el tope desborda la
    fecha maxima (cerca del anio 9999); aqui no hay tope, restar dos fechas validas no desborda y el resultado es un
    entero."""
    first = _parse(started)
    last = _parse(now)
    if first is None or last is None:
        return None
    return max(0, (last - first).days)


def _bad(reason):
    raise DashError(reason)


def _card(key, column, cards, entry, blocked):
    card = cards[key]
    points = entry["points"] if entry is not None else None
    return {"key": key, "title": card["title"], "state": column, "points": points, "estimate": card["estimate"],
            "priority": card["priority"], "blocked": key in blocked}


def _empty_counts(card_files, cards_status):
    out = dict((name, 0) for name in COUNT_KEYS)
    out["card_files"] = card_files
    out["cards_status"] = cards_status
    out["sprint_message"] = None
    return out


def _check_common(state_status, prd_status, cards, board, now, card_files, prd_approval, cards_status):
    if not _count(card_files):
        _bad("bad_input")
    if type(cards_status) is not str or cards_status not in CARDS_STATUSES:
        _bad("bad_input")
    if prd_approval is not None and (type(prd_approval) is not str or prd_approval not in APPROVAL_STATUSES):
        _bad("bad_input")
    if prd_approval is not None and prd_status != "ok":
        _bad("bad_input")
    if type(state_status) is not str or state_status not in STATE_STATUSES:
        _bad("bad_input")
    if type(prd_status) is not str or prd_status not in PRD_STATUSES:
        _bad("bad_input")
    if type(board) is not str or board not in BOARD_STATUSES:
        _bad("bad_input")
    if not isinstance(cards, dict) or _parse(now) is None:
        _bad("bad_input")


def _check_order(order, cards, state):
    seen = set()
    out = []
    if not isinstance(order, (list, tuple)):
        _bad("bad_input")
    for item in order:
        if not isinstance(item, (list, tuple)) or len(item) != 2:
            _bad("bad_input")
        key, column = item
        if not sl_product.valid_key(key) or key in seen or type(column) is not str or column not in COLUMNS:
            _bad("bad_input")
        card = cards.get(key)
        if (not isinstance(card, dict) or type(card.get("title")) is not str or not _is_int(card.get("estimate"))
                or not _is_int(card.get("priority"))):
            _bad("bad_input")
        entry = state["cards"].get(key)
        if (entry is None) != (column == NEW) or (entry is not None and entry["state"] != column):
            _bad("bad_input")
        seen.add(key)
        out.append((key, column))
    return out


def _check_state(state):
    if (not isinstance(state, dict) or not isinstance(state.get("cards"), dict) or not isinstance(state.get("sprints"), list)
            or not isinstance(state.get("releases"), list)):
        _bad("bad_state")
    for key, entry in state["cards"].items():
        if (not sl_product.valid_key(key) or not isinstance(entry, dict) or type(entry.get("state")) is not str
                or entry["state"] not in sl_product.STATES):
            _bad("bad_state")
        points = entry.get("points")
        if points is not None and not _count(points):
            _bad("bad_state")
    config = state.get("config")
    if not isinstance(config, dict) or "integration_branch" not in config or (
            config["integration_branch"] is not None and type(config["integration_branch"]) is not str):
        _bad("bad_state")
    for item in state["sprints"]:
        if not isinstance(item, dict) or not _is_int(item.get("n")) or item.get("state") not in ("planning", "open", "closed"):
            _bad("bad_state")
        for name in ("started", "closed", "budget_tokens", "cap_days", "points_committed", "points_done", "measured_tokens"):
            if name not in item:
                _bad("bad_state")


def _check_figures(figures, order, state):
    if not isinstance(figures, dict) or set(figures) != set(FIGURE_KEYS):
        _bad("bad_input")
    spent = figures.get("tokens_spent")
    if not _count(spent) or type(figures.get("measured")) is not bool:
        _bad("bad_input")
    if figures.get("cap_expired") not in (True, False, None) or (
            figures.get("cap_expired") is not None and type(figures["cap_expired"]) is not bool):
        _bad("bad_input")
    nxt = figures.get("next")
    if nxt is not None:
        if not isinstance(nxt, (list, tuple)) or len(nxt) != 2:
            _bad("bad_input")
        if nxt[0] is not None or nxt[1] is not None:
            if not sl_product.valid_key(nxt[0]) or nxt[1] not in NEXT_LABELS:
                _bad("bad_input")
    new = figures.get("new")
    if (not isinstance(new, (list, tuple)) or not all(sl_product.valid_key(k) for k in new)
            or sorted(new) != sorted(k for k, c in order if c == NEW)):
        _bad("bad_input")
    records = figures.get("records")
    if not isinstance(records, (list, tuple, set, frozenset)) or not all(_is_int(n) for n in records):
        _bad("bad_input")
    return spent


def _closed_sprint(item, records):
    out = {}
    for name in ("n", "started", "closed", "points_committed", "points_done", "budget_tokens", "measured_tokens"):
        if name not in item:
            _bad("bad_state")
        out[name] = item[name]
    out["record"] = item["n"] in records
    return out


def _release(item):
    if (not isinstance(item, dict) or type(item.get("version")) is not str
            or sl_product.VERSION_RE.fullmatch(item["version"]) is None or type(item.get("date")) is not str
            or not isinstance(item.get("cards"), list)):
        _bad("bad_state")
    for key in item["cards"]:
        if not sl_product.valid_key(key):
            _bad("bad_state")
    return {"version": item["version"], "date": item["date"], "cards": list(item["cards"])}


def build(state_status, state, prd_status, cards, order, problems, blocked, cancel_blocked, figures, board, now,
          card_files, prd_approval=None, cards_status="ok"):
    """Diccionario del Dashboard con EXACTAMENTE TOP_KEYS. `state_status` ok|absent|invalid|internal; `state` el estado validado de
    product.json (None si no es ok); `cards` clave -> dict analizado (solo se toman title, estimate y priority); `order` la
    lista (clave, columna) de las tarjetas VALIDAS ya ordenada, columna `nueva` o un estado; `problems` textos fijos;
    `blocked` claves con algun problema (el "BLOQUEADA" de `backlog`); `cancel_blocked` claves con un problema de archivo o
    de divergencia (lo unico que detiene a `sprint next`); `figures` {tokens_spent, measured, cap_expired, next, new,
    records} (exactas: `_check_figures` exige ese conjunto); `board` configured|not_configured; `now` el instante UTC; `card_files` el numero de archivos de tarjeta que
    devolvio `_cards_load` de sl_cli (`len(recs)`: todo archivo con nombre de forma cerrada, valido o no; los ignorados no
    cuentan), el mismo en todos los modos y calculado sin analizar nada. `prd_approval` es None o draft|approved|changed (de
    sl_product.prd_status; solo con `prd_status` ok): `valid` NO implica un PRD aprobado, `prd` ok solo dice que se leyo y se
    analizo. `cards_status` ok|absent|unreadable (la carpeta de tarjetas; con `unreadable` quien llama no analiza archivos
    faltantes y da un problema fijo, MSG_CARDS_UNREADABLE).
    `upcoming["next"]` es None o {key, label, title, blocked}. `blocked` es verdadero SOLO cuando `sprint next` se detiene:
    sin rama de integracion fijada (`sprint["integration_branch_set"]` falso) una `Tarjeta` tambien esta bloqueada (`sprint next`
    sale con 1 antes de elegir); si no, la etiqueta es `En curso` y la clave no esta entre las tarjetas validas de `order` (archivo roto o ausente: entonces
    `title` es None) o esta en `cancel_blocked`. Con la rama fijada una `Tarjeta` nunca esta bloqueada (`_sprint_pick` ya descarta las de
    `blocked`) y una `En curso` con solo un problema de contenido (en `blocked` pero no en `cancel_blocked`) tampoco: `sprint
    next` imprime `En curso` y sale 0. `next` None significa "Sin tarjetas listas" (exit 0 de `sprint next`) SOLO con
    `cards_status == "ok"` y `integration_branch_set` verdadero: con `cards_status == "unreadable"` los comandos reales salen con 1
    y no hay tarjeta que elegir, aunque `next` sea None. Con `state_status == "internal"` ningun campo de `counts`, `prd` o `board`
    es fiable (la reserva final de sl_cli no mide nada: `card_files` 0, `cards_status` absent). Sin sprint abierto `next` debe ser None o (None, None) (`sprint next` sale con 1): otra
    cosa es DashError. `counts["blocked"]` cuenta las claves distintas de `blocked`, como el "N con problemas" de `backlog`.
    `sprint` suma `measured` (verdadero si hubo alguna medida: falso = "sin medir", `tokens_spent` 0 no lo dice), `integration_branch_set`
    y `cards_total` (las tarjetas de product.json con `sprint == n`, tambien las de archivo roto: el N de `Tarjetas del sprint`); `planned`
    suma `cards_total`. Con un estado ausente, invalido o `internal` (fallo de la herramienta, no del archivo) no lanza: `valid` falso,
    mensaje fijo y grupos vacios (D4). DashError solo ante datos con
    forma inesperada. Pura: no modifica sus argumentos."""
    _check_common(state_status, prd_status, cards, board, now, card_files, prd_approval, cards_status)
    if state_status != "ok":
        return {"valid": False, "state_status": state_status, "message": MESSAGES[state_status], "prd": prd_status,
                "prd_approval": prd_approval, "board": board, "generated": now, "sprint": None, "doing": [],
                "done": {"cards": [], "sprints": [], "releases": []},
                "upcoming": {"backlog": [], "next": None, "todo": [], "new": []}, "planned": None, "problems": [],
                "counts": _empty_counts(card_files, cards_status)}
    _check_state(state)
    rows = _check_order(order, cards, state)
    spent = _check_figures(figures, rows, state)
    if not isinstance(problems, (list, tuple)) or not all(type(p) is str for p in problems):
        _bad("bad_input")
    for group in (blocked, cancel_blocked):
        if not isinstance(group, (list, tuple, set, frozenset)) or not all(sl_product.valid_key(k) for k in group):
            _bad("bad_input")

    def make(key, column):
        return _card(key, column, cards, state["cards"].get(key), blocked)

    by_column = dict((name, []) for name in COLUMNS)
    for key, column in rows:
        by_column[column].append(make(key, column))
    live = None
    for item in state["sprints"]:
        if item["state"] != "closed":
            live = item
    sprint = None
    planned = None
    branch_set = state["config"]["integration_branch"] is not None
    if live is not None:
        mine = [(k, c) for k, c in rows if state["cards"].get(k, {}).get("sprint") == live["n"]]
        total = sum(1 for e in state["cards"].values() if e.get("sprint") == live["n"])
        if live["state"] == "open":
            columns = dict((name, [make(k, c) for k, c in mine if c == name]) for name in ("todo", "doing", "done"))
            sprint = {"n": live["n"], "tokens_spent": spent, "measured": figures["measured"],
                      "tokens_note": MSG_TOKENS_STALE,
                      "budget_tokens": live["budget_tokens"], "points_committed": live["points_committed"],
                      "points_done": sl_product.points_done(state, live["n"]),
                      "days_used": days_used(live["started"], now), "cap_days": live["cap_days"],
                      "cap_expired": figures["cap_expired"], "integration_branch_set": branch_set,
                      "cards_total": total, "columns": columns}
        else:
            planned = {"n": live["n"], "cards": [make(k, c) for k, c in mine],
                       "points_estimated": sum(cards[k]["estimate"] for k, _ in mine), "cards_total": total}
    nxt = figures["next"]
    upcoming_next = None
    if nxt is not None and nxt[0] is not None:
        if sprint is None:
            _bad("bad_input")
        listed = nxt[0] in [k for k, _ in rows]
        if nxt[1] == "Tarjeta" and not listed:
            _bad("bad_input")
        upcoming_next = {"key": nxt[0], "label": nxt[1], "title": cards[nxt[0]]["title"] if listed else None,
                         "blocked": (not branch_set) or (nxt[1] == "En curso" and ((not listed) or nxt[0] in cancel_blocked))}
    records = set(figures["records"])
    done = {"cards": by_column["done"],
            "sprints": [_closed_sprint(i, records) for i in state["sprints"] if i["state"] == "closed"],
            "releases": [_release(r) for r in state["releases"]]}
    counts = _empty_counts(card_files, cards_status)
    counts["admitted"] = len(state["cards"])
    for name in sl_product.STATES:
        counts[name] = sum(1 for e in state["cards"].values() if e["state"] == name)
    counts["new"] = len(by_column[NEW])
    counts["blocked"] = len(set(blocked))
    counts["problems"] = len(problems)
    counts["sprint_message"] = MSG_NO_SPRINT if sprint is None else None
    return {"valid": True, "state_status": "ok", "message": None, "prd": prd_status, "prd_approval": prd_approval, "board": board,
            "generated": now,
            "sprint": sprint, "doing": by_column["doing"], "done": done,
            "upcoming": {"backlog": by_column["backlog"], "next": upcoming_next, "todo": by_column["todo"],
                         "new": by_column[NEW]},
            "planned": planned, "problems": list(problems), "counts": counts}
