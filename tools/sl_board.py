"""Vista previa pura de los campos del tablero (tarjeta c02, FR-01 y FR-02).

Solo biblioteca estandar y constantes de sl_product. Sin E/S, sin red, sin procesos: recibe datos ya validados y en
memoria y devuelve filas con una lista blanca exacta de campos. Nunca devuelve descripcion, criterios, slug, ID,
rama, requisito, prioridad, dependencias ni sprint.
"""

import sl_product

FIELDS = ("key", "title", "status", "points", "tokens", "release")
RELEASE_FIELDS = ("version", "notes", "notes_state")
NOTES_STATES = ("ok", "absent", "too_big", "hidden_chars", "history_unreadable")
ERROR_REASONS = ("missing_card", "bad_state")

_MESSAGES = {
    "missing_card": "falta el titulo de una tarjeta del estado",
    "bad_state": "el estado del producto no tiene la forma esperada",
}


class BoardError(ValueError):
    """Error de la vista previa; `reason` sale de ERROR_REASONS y el mensaje es fijo, sin datos."""

    def __init__(self, reason):
        self.reason = reason
        ValueError.__init__(self, _MESSAGES[reason])


def _is_int(value):
    return type(value) is int


def _tokens(measure):
    if measure is None:
        return None
    if not isinstance(measure, dict):
        raise BoardError("bad_state")
    total = 0
    for name in sl_product.TOKEN_FIELDS:
        value = measure.get(name)
        if not _is_int(value) or value < 0 or value > sl_product.MEASURE_MAX:
            raise BoardError("bad_state")
        total += value
    return total


def _release(version, notes):
    if version is None:
        return None
    if type(version) is not str or sl_product.VERSION_RE.fullmatch(version) is None:
        raise BoardError("bad_state")
    if not isinstance(notes, dict):
        raise BoardError("bad_state")
    found = notes.get(version)
    if found is None:
        return {"version": version, "notes": None, "notes_state": "absent"}
    if not isinstance(found, tuple) or len(found) != 2:
        raise BoardError("bad_state")
    notes_state, text = found
    if type(notes_state) is not str or notes_state not in NOTES_STATES:
        raise BoardError("bad_state")
    canonical = NOTES_STATES[NOTES_STATES.index(notes_state)]
    if canonical != "ok":
        return {"version": version, "notes": None, "notes_state": canonical}
    if type(text) is not str:
        raise BoardError("bad_state")
    return {"version": version, "notes": text, "notes_state": canonical}


def preview_rows(state, cards, notes):
    """state: dict validado de product.json. cards: clave -> dict de la tarjeta (solo se toma "title"). notes:
    version -> (notes_state, texto o None). Devuelve filas con EXACTAMENTE las claves de FIELDS, por numero de clave;
    las canceladas SI salen, con estado Cancelled (decision P3 del propietario, 2026-12-19). Lanza BoardError. Pura."""
    if (not isinstance(state, dict) or not isinstance(state.get("cards"), dict) or not isinstance(cards, dict)
            or not isinstance(notes, dict)):
        raise BoardError("bad_state")
    keys = []
    for key in state["cards"]:
        if not sl_product.valid_key(key):
            raise BoardError("bad_state")
        keys.append(key)
    keys.sort(key=lambda k: int(k[1:]))
    rows = []
    for key in keys:
        entry = state["cards"][key]
        if not isinstance(entry, dict):
            raise BoardError("bad_state")
        card_state = entry.get("state")
        if type(card_state) is not str or card_state not in sl_product.STATUS_OF_STATE:
            raise BoardError("bad_state")
        card =cards.get(key)
        title = card.get("title") if isinstance(card, dict) else None
        if type(title) is not str:
            raise BoardError("missing_card")
        points = entry.get("points")
        if points is not None and (not _is_int(points) or points < 0 or points > sl_product.MEASURE_MAX):
            raise BoardError("bad_state")
        rows.append({
            "key": key,
            "title": title,
            "status": sl_product.STATUS_OF_STATE[card_state],
            "points": points,
            "tokens": _tokens(entry.get("measure")),
            "release": _release(entry.get("release"), notes),
        })
    return rows
