"""Pagina del Dashboard del proyecto (tarjeta c19): escapado, constantes y `render` del modulo puro.

Solo atributos cerrados de sl_dash y sl_product. Sin E/S, sin red, sin procesos y sin entorno. Todo texto que sale de los
datos pasa por `escape`: la salida es ASCII imprimible, sin marcado y sin caracteres ocultos. La pagina no lleva scripts,
estilos, enlaces, formularios ni controles (decisiones E1 a E8 del plan de c19). `render` nunca lanza: ante una forma
inesperada devuelve la pagina fija de fallo interno (E4), sin eco de los datos.
"""

import sl_dash
import sl_product

PAGE_FILE = "dashboard.html"
PAGE_MARKER = "<!-- synclayer-dashboard v1: pagina generada, datos del repositorio sin verificar -->"
PAGE_PREFIX = b"<!DOCTYPE html>\n" + PAGE_MARKER.encode("ascii") + b"\n"
PAGE_CSP = "default-src 'none'; base-uri 'none'; form-action 'none'"
SECTION_IDS = ("avisos", "sprint", "en-curso", "hecho", "por-hacer", "planificado")
CAP_PROBLEMS = 200
CAP_CARDS = 100
CAP_SPRINTS = 10
CAP_RELEASES = 10
CAP_RELEASE_KEYS = 50
CAP_TEXT = 200
CAP_NUMBER = 10 ** 15
ALLOWED_TAGS = ("html", "head", "meta", "title", "body", "main", "section", "h1", "h2", "h3", "p", "ul", "li", "table",
                "caption", "thead", "tbody", "tr", "th", "td", "strong", "bdi")

# Los valores de enumeracion de los datos nunca se imprimen: se traducen con estas tablas cerradas. Que cubran exactamente
# las enumeraciones de sl_dash lo comprueba la prueba, no un assert al importar (un fallo de import tumbaria sl_cli).
ENUM_TEXTS = {
    "state_status": {
        "ok": "leido y con forma valida",
        "absent": "ausente",
        "invalid": "INVALIDO",
        "internal": "fallo interno",
    },
    "prd": {
        "ok": "leido",
        "absent": "ausente",
        "invalid": "invalido",
    },
    "approval": {
        "draft": "en borrador",
        "approved": "aprobado",
        "changed": "cambiado despues de aprobarse",
    },
    "cards_status": {
        "ok": "leida",
        "absent": "ausente",
        "unreadable": "ilegible",
    },
    "board": {
        "configured": "configurado",
        "not_configured": "sin configurar",
    },
    "label": {
        "En curso": "tarjeta en curso",
        "Tarjeta": "la siguiente tarjeta",
    },
    "state": {
        "nueva": "nueva, sin admitir",
        "backlog": "backlog",
        "todo": "por hacer",
        "doing": "en curso",
        "done": "terminada",
        "cancelled": "cancelada",
    },
}

# Textos fijos de la pagina (ASCII, sin marcado ni comillas).
TEXTS = {
    "title": "Dashboard de SyncLayer",
    "not_available": "no disponible: el estado no se pudo validar",
    "more": "y %d mas",
    "more_old": "y %d mas antiguos",
    "cut": "(recortado)",
    "too_big": "demasiado grande",
    "no_sprint_planned": "no hay sprint en planificacion",
    "generated": "Generado: ",
    "utc": " UTC",
    "note_stale": "Esta pagina no se actualiza sola y puede estar desfasada respecto del repositorio.",
    "note_data": "Los datos salen de docs/product del repositorio y no estan verificados; los titulos son texto de terceros.",
    "h_avisos": "Avisos",
    "h_sprint": "Sprint",
    "h_doing": "En curso",
    "h_done": "Hecho",
    "h_todo": "Por hacer",
    "h_planned": "Planificado",
    "h_problems": "Problemas",
    "h_sprints": "Sprints cerrados",
    "h_releases": "Releases",
    "h_done_cards": "Tarjetas terminadas",
    "h_next": "Siguiente tarjeta",
    "h_next_blocked": "Tarjeta que sprint next no puede retomar",
    "h_todo_cards": "Tarjetas por hacer",
    "h_backlog": "Backlog",
    "h_new": "Tarjetas nuevas sin admitir",
    "h_col_todo": "Por hacer del sprint",
    "h_col_doing": "En curso del sprint",
    "h_col_done": "Hecho del sprint",
    "empty": "sin tarjetas",
    "none_data": "sin dato",
    "no_points": "sin puntos",
    "no_budget": "sin presupuesto",
    "no_cap": "sin tope",
    "no_calc": "no se pudo calcular",
    "no_measure": "sin medir",
    "no_file": "sin archivo valido",
    "yes": "si",
    "no": "no",
    "has_problems": "con problemas",
    "record_yes": "hay una entrada con ese nombre",
    "record_no": "sin registro",
    "next_blocked": "tarjeta que no se puede retomar",
    "next_none_ready": "sin tarjetas listas",
    "next_unknown": "no se pudo determinar",
    "next_branch": "la rama de integracion no esta fijada",
    "branch_set": "fijada",
    "branch_unset": "sin fijar",
    "l_state": "Estado del producto: ",
    "l_board": "Tablero de Trello: ",
    "l_prd": "PRD: ",
    "l_approval": "Aprobacion del PRD: ",
    "l_cards": "Carpeta de tarjetas: ",
    "l_sprint_n": "Sprint abierto: s",
    "l_tokens": "Tokens gastados: ",
    "l_budget": "Presupuesto de tokens: ",
    "l_committed": "Puntos comprometidos: ",
    "l_done_points": "Puntos terminados: ",
    "l_days": "Dias usados: ",
    "l_cap": "Tope de dias: ",
    "l_cap_expired": "Tope vencido: ",
    "l_branch": "Rama de integracion: ",
    "l_cards_total": "Tarjetas del sprint: ",
    "l_planned_n": "Sprint en planificacion: s",
    "l_planned_cards": "Tarjetas: ",
    "l_planned_points": "Puntos estimados: ",
    "w_prd": "Aviso: el PRD no se pudo leer o analizar.",
    "w_approval_none": "Aviso: sin dato de la aprobacion del PRD.",
    "w_approval": "Aviso: el PRD no esta aprobado o cambio despues de aprobarse.",
    "w_cards": "Aviso: la carpeta de tarjetas no esta completa.",
    "w_problems": "Aviso: hay problemas en el producto (ver la lista).",
    "w_branch": "Aviso: la rama de integracion no esta fijada.",
}

HEADERS = {
    "card": ("Clave", "Titulo", "Estado", "Puntos", "Estimacion", "Prioridad", "Problemas"),
    "sprint": ("Sprint", "Inicio", "Cierre", "Puntos comprometidos", "Puntos terminados", "Presupuesto de tokens",
               "Tokens medidos", "Registro"),
    "release": ("Version", "Fecha", "Tarjetas"),
}
COUNT_LABELS = (("admitted", "Tarjetas admitidas"), ("backlog", "En backlog"), ("todo", "Por hacer"), ("doing", "En curso"),
                ("done", "Terminadas"), ("cancelled", "Canceladas"), ("new", "Nuevas sin admitir"),
                ("blocked", "Con problemas"), ("card_files", "Archivos de tarjeta"))
UPCOMING_KEYS = ("backlog", "next", "todo", "new")
DONE_KEYS = ("cards", "sprints", "releases")
COLUMN_KEYS = ("todo", "doing", "done")
CLOSED_KEYS = ("n", "started", "closed", "points_committed", "points_done", "budget_tokens", "measured_tokens", "record")
RELEASE_KEYS = ("version", "date", "cards")

_SPECIALS = {
    "&": "&#x26;",
    "<": "&#x3C;",
    ">": "&#x3E;",
    '"': "&#x22;",
    "'": "&#x27;",
    "`": "&#x60;",
    "=": "&#x3D;",
}


def escape(text):
    """Escapa un texto de datos para el contenido de un elemento: ASCII imprimible, nunca marcado.

    Recorre el texto una sola vez, caracter a caracter: un oculto (saltos y tabuladores incluidos), un espacio Zs distinto
    de U+0020 o una marca combinante apilada sobre otra (`lookalike_indexes`) sale en forma visible
    `&lt;U+XXXX&gt;`; & < > comillas, comilla invertida e igual salen como referencia numerica; todo otro caracter fuera de
    ASCII imprimible sale como `&#xHHHH;`; el resto, tal cual. Solo admite `str` exacto."""
    if type(text) is not str:
        raise TypeError("se esperaba un texto")
    out = []
    lookalikes = sl_product.lookalike_indexes(text)
    for i, c in enumerate(text):
        o = ord(c)
        if c == "\n" or c == "\t" or c == "\r" or i in lookalikes or sl_product.has_hidden_chars(c):
            out.append("&lt;U+%04X&gt;" % o)
        elif c in _SPECIALS:
            out.append(_SPECIALS[c])
        elif 0x20 <= o <= 0x7E:
            out.append(c)
        else:
            out.append("&#x%X;" % o)
    return "".join(out)


class _Unexpected(ValueError):
    """Forma inesperada de los datos: interna, nunca sale de `render` ni lleva datos."""


def _bad():
    raise _Unexpected("forma inesperada")


def _is_str(value):
    if type(value) is not str:
        _bad()
    return value


def _int(value):
    if type(value) is not int:
        _bad()
    return value


def _flag(value):
    if type(value) is not bool:
        _bad()
    return value


def _list(value):
    if type(value) is not list:
        _bad()
    return value


def _keys(value, keys):
    if type(value) is not dict or len(value) != len(keys) or set(value) != set(keys):
        _bad()
    return value


def _enum(table, value):
    if type(value) is not str or value not in table:
        _bad()
    return table[value]


def _t(text):
    """Texto de datos listo para el contenido: recortado a CAP_TEXT puntos de codigo y escapado (sin marcador)."""
    _is_str(text)
    return escape(text[:CAP_TEXT])


def _bdi(text):
    """Texto de datos aislado en <bdi>; el marcador de recorte es propio, fuera del <bdi> y en <strong>."""
    out = "<bdi>" + _t(text) + "</bdi>"
    if len(text) > CAP_TEXT:
        out += " <strong>" + TEXTS["cut"] + "</strong>"
    return out


def _n(value):
    if abs(_int(value)) > CAP_NUMBER:
        return TEXTS["too_big"]
    return "%d" % value


def _opt_n(value, none_key):
    return TEXTS[none_key] if value is None else _n(value)


def _opt_text(value, none_key):
    return TEXTS[none_key] if value is None else _bdi(value)


def _yes_no(value):
    return TEXTS["yes"] if _flag(value) else TEXTS["no"]


def _li(inner):
    return "<li>" + inner + "</li>"


def _p(inner):
    return "<p>" + inner + "</p>"


def _more(count, key="more"):
    return _p(TEXTS[key] % count)


def _table(caption, cols, rows):
    head = "".join('<th scope="col">' + c + "</th>" for c in cols)
    return ("<table>\n<caption>" + caption + "</caption>\n<thead><tr>" + head + "</tr></thead>\n<tbody>\n" +
            "\n".join(rows) + "\n</tbody>\n</table>")


def _card_row(card):
    _keys(card, sl_dash.CARD_KEYS)
    return ("<tr><td>" + _bdi(card["key"]) + "</td><td>" + _bdi(card["title"]) + "</td><td>" +
            _enum(ENUM_TEXTS["state"], card["state"]) + "</td><td>" + _opt_n(card["points"], "no_points") + "</td><td>" +
            _n(card["estimate"]) + "</td><td>" + _n(card["priority"]) + "</td><td>" +
            (TEXTS["has_problems"] if _flag(card["blocked"]) else TEXTS["no"]) + "</td></tr>")


def _cards(caption, cards):
    rows = [_card_row(c) for c in _list(cards)]
    if not rows:
        return _p(TEXTS["empty"])
    out = _table(caption, HEADERS["card"], rows[:CAP_CARDS])
    if len(rows) > CAP_CARDS:
        out += "\n" + _more(len(rows) - CAP_CARDS)
    return out


def _when(text):
    """AAAA-MM-DDTHH:MM:SSZ -> AAAA-MM-DD HH:MM:SS UTC; otra forma es inesperada."""
    _is_str(text)
    if len(text) != 20:
        _bad()
    digits = "0123456789"
    for i, c in enumerate(text):
        if i in (4, 7):
            ok = c == "-"
        elif i == 10:
            ok = c == "T"
        elif i in (13, 16):
            ok = c == ":"
        elif i == 19:
            ok = c == "Z"
        else:
            ok = c in digits
        if not ok:
            _bad()
    return text[:10] + " " + text[11:19] + TEXTS["utc"]


def _avisos(data, counts):
    state_status = data["state_status"]
    items = [_li(TEXTS["l_state"] + _enum(ENUM_TEXTS["state_status"], state_status))]
    if data["message"] is not None:
        items.append(_li(_bdi(data["message"])))
    problems = []
    if state_status != "internal":
        items.append(_li(TEXTS["l_board"] + _enum(ENUM_TEXTS["board"], data["board"])))
        items.append(_li(TEXTS["l_prd"] + _enum(ENUM_TEXTS["prd"], data["prd"])))
        approval = data["prd_approval"]
        shown = TEXTS["none_data"] if approval is None else _enum(ENUM_TEXTS["approval"], approval)
        items.append(_li(TEXTS["l_approval"] + shown))
        items.append(_li(TEXTS["l_cards"] + _enum(ENUM_TEXTS["cards_status"], counts["cards_status"])))
        for name, label in COUNT_LABELS:
            # Con un estado no valido los demas recuentos son ceros de relleno, no medidas: solo se muestra card_files.
            if data["valid"] or name == "card_files":
                items.append(_li(label + ": " + _n(counts[name])))
        problems = _list(data["problems"])
    if data["valid"]:
        if data["prd"] != "ok":
            items.append(_li(TEXTS["w_prd"]))
        approval = data["prd_approval"]
        if approval is None:
            items.append(_li(TEXTS["w_approval_none"]))
        elif approval != "approved":
            items.append(_li(TEXTS["w_approval"]))
        if counts["cards_status"] != "ok":
            items.append(_li(TEXTS["w_cards"]))
        if counts["problems"] > 0:
            items.append(_li(TEXTS["w_problems"]))
        sprint = data["sprint"]
        if sprint is not None and sprint["integration_branch_set"] is False:
            items.append(_li(TEXTS["w_branch"]))
    out = "<ul>\n" + "\n".join(items) + "\n</ul>"
    if problems:
        rows = [_li(_bdi(p)) for p in problems]
        out += "\n<h3>" + TEXTS["h_problems"] + "</h3>\n<ul>\n" + "\n".join(rows[:CAP_PROBLEMS]) + "\n</ul>"
        if len(rows) > CAP_PROBLEMS:
            out += "\n" + _more(len(rows) - CAP_PROBLEMS)
    return out


def _sprint(data, counts):
    sprint = data["sprint"]
    if sprint is None:
        message = counts["sprint_message"]
        return _p(_bdi(sl_dash.MSG_NO_SPRINT if message is None else message))
    _keys(sprint, sl_dash.SPRINT_KEYS)
    tokens = _int(sprint["tokens_spent"])
    spent = _n(tokens) if _flag(sprint["measured"]) else TEXTS["no_measure"]
    cap_expired = sprint["cap_expired"]
    expired = TEXTS["no_calc"] if cap_expired is None else _yes_no(cap_expired)
    items = [
        _li(TEXTS["l_sprint_n"] + _n(sprint["n"])),
        _li(TEXTS["l_tokens"] + spent),
        _li(_bdi(sprint["tokens_note"])),
        _li(TEXTS["l_budget"] + _opt_n(sprint["budget_tokens"], "no_budget")),
        _li(TEXTS["l_committed"] + _opt_n(sprint["points_committed"], "none_data")),
        _li(TEXTS["l_done_points"] + _opt_n(sprint["points_done"], "none_data")),
        _li(TEXTS["l_days"] + _opt_n(sprint["days_used"], "no_calc")),
        _li(TEXTS["l_cap"] + _opt_n(sprint["cap_days"], "no_cap")),
        _li(TEXTS["l_cap_expired"] + expired),
        _li(TEXTS["l_branch"] + (TEXTS["branch_set"] if _flag(sprint["integration_branch_set"]) else TEXTS["branch_unset"])),
        _li(TEXTS["l_cards_total"] + _n(sprint["cards_total"])),
    ]
    out = "<ul>\n" + "\n".join(items) + "\n</ul>"
    columns = _keys(sprint["columns"], COLUMN_KEYS)
    for name in COLUMN_KEYS:
        out += "\n<h3>" + TEXTS["h_col_" + name] + "</h3>\n" + _cards(TEXTS["h_col_" + name], columns[name])
    return out


def _closed_row(item):
    _keys(item, CLOSED_KEYS)
    return ("<tr><td>s" + _n(item["n"]) + "</td><td>" + _opt_text(item["started"], "none_data") + "</td><td>" +
            _opt_text(item["closed"], "none_data") + "</td><td>" + _opt_n(item["points_committed"], "none_data") +
            "</td><td>" + _opt_n(item["points_done"], "none_data") + "</td><td>" +
            _opt_n(item["budget_tokens"], "no_budget") + "</td><td>" + _opt_n(item["measured_tokens"], "no_measure") +
            "</td><td>" + (TEXTS["record_yes"] if _flag(item["record"]) else TEXTS["record_no"]) + "</td></tr>")


def _release_row(item):
    _keys(item, RELEASE_KEYS)
    keys = [_bdi(k) for k in _list(item["cards"])]
    shown = ", ".join(keys[:CAP_RELEASE_KEYS])
    if len(keys) > CAP_RELEASE_KEYS:
        shown += " " + TEXTS["more"] % (len(keys) - CAP_RELEASE_KEYS)
    return "<tr><td>" + _bdi(item["version"]) + "</td><td>" + _bdi(item["date"]) + "</td><td>" + shown + "</td></tr>"


def _recent(caption, cols, rows, cap):
    if not rows:
        return _p(TEXTS["empty"])
    out = _table(caption, cols, rows[-cap:])
    if len(rows) > cap:
        out += "\n" + _more(len(rows) - cap, "more_old")
    return out


def _done(data):
    done = _keys(data["done"], DONE_KEYS)
    out = "<h3>" + TEXTS["h_done_cards"] + "</h3>\n" + _cards(TEXTS["h_done_cards"], done["cards"])
    sprints = [_closed_row(i) for i in _list(done["sprints"])]
    out += "\n<h3>" + TEXTS["h_sprints"] + "</h3>\n" + _recent(TEXTS["h_sprints"], HEADERS["sprint"], sprints, CAP_SPRINTS)
    releases = [_release_row(i) for i in _list(done["releases"])]
    out += "\n<h3>" + TEXTS["h_releases"] + "</h3>\n" + _recent(TEXTS["h_releases"], HEADERS["release"], releases,
                                                                 CAP_RELEASES)
    return out


def _next(data, counts):
    upcoming = _keys(data["upcoming"], UPCOMING_KEYS)
    sprint = data["sprint"]
    nxt = upcoming["next"]
    heading = TEXTS["h_next"]
    if nxt is None:
        ready = sprint is not None and sprint["integration_branch_set"] is True and counts["cards_status"] == "ok"
        text = _p(TEXTS["next_none_ready"] if ready else TEXTS["next_unknown"])
    else:
        _keys(nxt, sl_dash.NEXT_KEYS)
        label = _enum(ENUM_TEXTS["label"], nxt["label"])
        blocked = _flag(nxt["blocked"])
        if blocked:
            heading = TEXTS["h_next_blocked"]
        head = TEXTS["next_blocked"] if blocked else label
        text = "<p><strong>" + head + "</strong>: " + _bdi(nxt["key"]) + " " + _opt_text(nxt["title"], "no_file") + "</p>"
        if blocked and sprint is not None and sprint["integration_branch_set"] is False:
            text += "\n" + _p(TEXTS["next_branch"])
    out = "<h3>" + heading + "</h3>\n" + text
    for name, key in (("h_todo_cards", "todo"), ("h_backlog", "backlog"), ("h_new", "new")):
        out += "\n<h3>" + TEXTS[name] + "</h3>\n" + _cards(TEXTS[name], upcoming[key])
    return out


def _planned(data):
    planned = data["planned"]
    if planned is None:
        return _p(TEXTS["no_sprint_planned"])
    _keys(planned, sl_dash.PLANNED_KEYS)
    items = [_li(TEXTS["l_planned_n"] + _n(planned["n"])), _li(TEXTS["l_planned_cards"] + _n(planned["cards_total"])),
             _li(TEXTS["l_planned_points"] + _n(planned["points_estimated"]))]
    return "<ul>\n" + "\n".join(items) + "\n</ul>\n" + _cards(TEXTS["h_planned"], planned["cards"])


def _section(index, title, body):
    return '<section id="' + SECTION_IDS[index] + '">\n<h2>' + title + "</h2>\n" + body + "\n</section>"


def _head():
    return ('<html lang="es">\n<head>\n<meta charset="utf-8">\n<meta http-equiv="Content-Security-Policy" content="' +
            PAGE_CSP + '">\n<meta name="referrer" content="no-referrer">\n<title>' + TEXTS["title"] +
            "</title>\n</head>\n")


def _wrap(parts):
    return _head() + "<body>\n<main>\n" + "\n".join(parts) + "\n</main>\n</body>\n</html>\n"


def _fail():
    """Pagina fija de fallo interno: se arma solo con constantes, sin tocar los datos."""
    message = escape(sl_dash.MESSAGES["internal"])
    body = ("<ul>\n" + _li(TEXTS["l_state"] + ENUM_TEXTS["state_status"]["internal"]) + "\n" + _li(message) + "\n</ul>")
    parts = ["<h1>" + TEXTS["title"] + "</h1>", _p(TEXTS["note_stale"]), _p(TEXTS["note_data"]),
             _section(0, TEXTS["h_avisos"], body)]
    for index, name in ((1, "h_sprint"), (2, "h_doing"), (3, "h_done"), (4, "h_todo"), (5, "h_planned")):
        parts.append(_section(index, TEXTS[name], _p(TEXTS["not_available"])))
    return PAGE_PREFIX + _wrap(parts).encode("ascii")


def _page(data):
    _keys(data, sl_dash.TOP_KEYS)
    valid = _flag(data["valid"])
    state_status = data["state_status"]
    _enum(ENUM_TEXTS["state_status"], state_status)
    if valid != (state_status == "ok"):
        _bad()
    if data["message"] is not None:
        _is_str(data["message"])
    if not valid:
        # sl_dash.build arma todo lo demas vacio con un estado no valido; cualquier otra cosa es una forma inesperada.
        done = _keys(data["done"], DONE_KEYS)
        upcoming = _keys(data["upcoming"], UPCOMING_KEYS)
        if (data["sprint"] is not None or data["planned"] is not None or data["problems"] != [] or data["doing"] != [] or
                upcoming["next"] is not None or any(done[k] != [] for k in DONE_KEYS) or
                any(upcoming[k] != [] for k in ("backlog", "todo", "new"))):
            _bad()
    counts = _keys(data["counts"], sl_dash.COUNT_KEYS)
    for name in sl_dash.COUNT_KEYS:
        if name == "cards_status":
            _enum(ENUM_TEXTS["cards_status"], counts[name])
        elif name == "sprint_message":
            if counts[name] is not None:
                _is_str(counts[name])
        else:
            _int(counts[name])
    generated = _when(data["generated"])
    parts = ["<h1>" + TEXTS["title"] + "</h1>", _p(TEXTS["generated"] + generated), _p(TEXTS["note_stale"]),
             _p(TEXTS["note_data"])]
    if state_status != "internal":
        _enum(ENUM_TEXTS["board"], data["board"])
        _enum(ENUM_TEXTS["prd"], data["prd"])
        if data["prd_approval"] is not None:
            _enum(ENUM_TEXTS["approval"], data["prd_approval"])
    parts.append(_section(0, TEXTS["h_avisos"], _avisos(data, counts)))
    if valid:
        parts.append(_section(1, TEXTS["h_sprint"], _sprint(data, counts)))
        parts.append(_section(2, TEXTS["h_doing"], _cards(TEXTS["h_doing"], data["doing"])))
        parts.append(_section(3, TEXTS["h_done"], _done(data)))
        parts.append(_section(4, TEXTS["h_todo"], _next(data, counts)))
        parts.append(_section(5, TEXTS["h_planned"], _planned(data)))
    else:
        for index, name in ((1, "h_sprint"), (2, "h_doing"), (3, "h_done"), (4, "h_todo"), (5, "h_planned")):
            parts.append(_section(index, TEXTS[name], _p(TEXTS["not_available"])))
    return PAGE_PREFIX + _wrap(parts).encode("ascii")


def render(data):
    """Pagina completa del Dashboard como bytes ASCII con LF, que empiezan por PAGE_PREFIX y terminan en LF.

    Pura y determinista: no modifica `data`, no lee el reloj (la hora mostrada es `data["generated"]`). Nunca lanza: ante
    cualquier forma inesperada o excepcion devuelve la pagina fija de fallo interno, sin repetir ningun dato recibido."""
    try:
        return _page(data)
    except Exception:
        return _fail()
