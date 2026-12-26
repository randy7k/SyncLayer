"""Lectura de las secciones de HISTORY.md para las pruebas de documentacion (sprint s3, tarjeta c08). No es un test_*.py.

Una sola definicion de que es una seccion valida de HISTORY.md, compartida por las pruebas que exigen una entrada:
  - `## [Sin publicar]` (exacto, sin espacios finales);
  - `## [X.Y.Z] - AAAA-MM-DD` (X, Y y Z como `sl_product.VERSION_RE`: cifras ASCII, sin ceros a la izquierda; la fecha con la forma
    AAAA-MM-DD en cifras ASCII; sin espacios finales).
Cualquier otro encabezado de nivel 2 (`## [Otra]`, `## [1.0] - x`, `## 2026-11-19 ...`) NO es una seccion valida: cierra la seccion
anterior, pero lo que lleva dentro no cuenta. El encabezado se lee sin cruzar saltos de linea. Se tolera BOM y CRLF.

`section_with(md, patron)` devuelve el cuerpo de la primera seccion valida (primero `[Sin publicar]`, luego las versionadas en
el orden del archivo) donde `patron` casa, o None. Asi una prueba sigue exigiendo que la entrada este en ALGUNA seccion valida,
no en cualquier parte del archivo. Solo biblioteca estandar; el texto que se lee es dato.
"""

import re

UNRELEASED = "Sin publicar"

_NUM = r"(?:0|[1-9][0-9]{0,8})"
HEADING_RE = re.compile(
    r"^## (?:\[(Sin publicar)\]|\[(" + _NUM + r"\." + _NUM + r"\." + _NUM + r")\] - ([0-9]{4}-[0-9]{2}-[0-9]{2}))$", re.M)
ANY_H2_RE = re.compile(r"^## ", re.M)


def normalize(md):
    """Quita el BOM inicial y pasa CRLF a LF."""
    if md.startswith("\ufeff"):
        md = md[1:]
    return md.replace("\r\n", "\n")


def sections(md):
    """Lista de `(titulo, cuerpo)` de las secciones validas, en el orden del archivo. El titulo es `Sin publicar` o `X.Y.Z`.

    El cuerpo va desde la linea siguiente al encabezado hasta el siguiente encabezado de nivel 2 (cualquiera) o el fin.
    """
    text = normalize(md)
    out = []
    for m in HEADING_RE.finditer(text):
        title = m.group(1) or m.group(2)
        start = m.end() + 1 if m.end() < len(text) else m.end()
        nxt = ANY_H2_RE.search(text, start)
        out.append((title, text[start:nxt.start()] if nxt else text[start:]))
    return out


def unreleased_body(md):
    """El cuerpo de `## [Sin publicar]` o None si falta (si esta repetida, la primera)."""
    for title, body in sections(md):
        if title == UNRELEASED:
            return body
    return None


def versioned(md):
    """Lista de `(version, cuerpo)` de las secciones `## [X.Y.Z] - AAAA-MM-DD`."""
    return [(t, b) for t, b in sections(md) if t != UNRELEASED]


def section_with(md, pattern, flags=re.M):
    """El cuerpo de la primera seccion valida donde `pattern` casa (Sin publicar primero), o None."""
    rx = re.compile(pattern, flags)
    ordered = sorted(sections(md), key=lambda tb: tb[0] != UNRELEASED)   # estable: Sin publicar primero
    for _title, body in ordered:
        if rx.search(body):
            return body
    return None


def break_headings(md, replacement="## [Otra]"):
    """El texto normalizado con TODOS los encabezados validos reemplazados por `replacement` (para los mutantes: ninguna
    seccion valida queda, aunque haya mas de una)."""
    return HEADING_RE.sub(lambda _m: replacement, normalize(md))
