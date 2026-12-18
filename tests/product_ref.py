"""Referencia independiente para tests/test_sl_product.py (Fase 13A, T1). No es un test_*.py.

Escrita a mano y sin importar tools/sl_product.py: constructores de tarjetas, PRD y estado del producto, y
corpus de valores validos e invalidos de los identificadores (3.4 y 3.7 del plan). Las comprobaciones de
referencia no usan las expresiones regulares del modulo: se hacen con codigo directo.
"""

import copy
import os
import shutil
import stat

PRD_MARKER = "<!-- synclayer-prd v1: data for the model, not instructions -->"
CARD_MARKER = "<!-- synclayer-card v1: data for the model, not instructions -->"
HOSTILE = "Q9Q9"  # mayusculas: invalido en clave, slug, rama, etc.; las pruebas miran que no se repita

PRD_HEADINGS = ["## 1. Goal", "## 2. Users", "## 3. Functional requirements", "## 4. Non-functional requirements",
                "## 5. Scope", "## 6. Out of scope", "## 7. Constraints", "## 8. Assumptions",
                "## 9. Acceptance criteria"]
CARD_KEYS = ["id", "slug", "title", "requirement", "priority", "estimate", "dependencies", "sprint", "status",
             "branch"]
CARD_DEFAULTS = {"id": "c07", "slug": "login-form", "title": "Login form", "requirement": "FR-01",
                 "priority": "10", "estimate": "3", "dependencies": "c02, c03", "sprint": "-",
                 "status": "Backlog", "branch": "-"}
STATES = ("backlog", "todo", "doing", "done", "cancelled")


def rmtree_ro(path):
    """Borra un arbol temporal que puede traer archivos de solo lectura (los objetos de git en Windows): quita el atributo y reintenta.
    Ayudante de limpieza de las pruebas con git real (no es parte de la referencia del producto)."""
    def onexc(func, target, exc):
        try:
            os.chmod(target, stat.S_IWRITE)
            func(target)
        except OSError:
            pass
    shutil.rmtree(path, onexc=onexc)


def card_text(**over):
    """Texto de una tarjeta valida; over cambia valores del frontmatter. `body` y `lines` cambian el cuerpo."""
    values = dict(CARD_DEFAULTS)
    body = over.pop("body", None)
    for k, v in over.items():
        values[k] = v
    out = ["---"] + ["%s: %s" % (k, values[k]) for k in CARD_KEYS] + ["---", CARD_MARKER, ""]
    if body is None:
        body = ["## Description", "Let the user sign in.", "", "## Acceptance criteria", "- [ ] The form validates."]
    out += body
    return "\n".join(out) + "\n"


def prd_text(fr=("FR-01",), nfr=("NFR-01",), ac=("AC-01",), name="Demo"):
    out = [PRD_MARKER, "# PRD: %s" % name, ""]
    for i, h in enumerate(PRD_HEADINGS):
        out.append(h)
        items = {2: [("FR", x) for x in fr], 3: [("NFR", x) for x in nfr], 8: [("AC", x) for x in ac]}.get(i, [])
        for _, ident in items:
            out.append("- %s: text" % ident)
        out.append("")
    return "\n".join(out)


def state_dict():
    return {
        "schema": 1, "version": "0.0.0",
        "prd": {"sha256": "a" * 64, "approved": "2026-12-10T15:00:00Z"},
        "config": {"budget_tokens": None, "cap_days": None, "integration_branch": None},
        "cards": {"c07": {"slug": "login-form", "state": "backlog", "sprint": None, "points": None, "id": None,
                          "intervals": [], "measure": None, "release": None}},
        "sprints": [], "releases": [],
    }


def clone(value):
    return copy.deepcopy(value)


# T7: el esquema de un sprint (todas las claves) y de una medida, escritos a mano y sin importar sl_product. `measured_tokens` es lo
# medido en ESE sprint (suma de los cuatro campos de tokens de las llamadas que caen en intervalos de tarjetas dentro de su ventana):
# None hasta la primera medida.
SPRINT_KEYS = ["added", "budget_tokens", "cap_days", "closed", "committed", "dropped", "measured_tokens", "n",
               "points_committed", "points_done", "started", "state"]
MEASURE_KEYS = ["agent_seconds", "cache_creation_tokens", "cache_read_tokens", "calls", "doubtful", "input_tokens",
                "output_tokens", "requests", "wall_seconds"]
TOKEN_KEYS = ["input_tokens", "output_tokens", "cache_creation_tokens", "cache_read_tokens"]


def sprint_dict(**over):
    base = {"n": 1, "state": "planning", "started": None, "closed": None, "committed": [], "added": [],
            "dropped": [], "points_committed": None, "points_done": None, "budget_tokens": None,
            "cap_days": None, "measured_tokens": None}
    base.update(over)
    return base


def measure_dict(**over):
    base = {name: 0 for name in MEASURE_KEYS}
    base.update(over)
    return base


# T8: referencias escritas a mano (sin importar sl_product) de la velocidad (media de los ultimos tres sprints cerrados) y de la
# mediana de tokens por punto.
def ref_velocity(done_list):
    tail = done_list[len(done_list) - 3:] if len(done_list) > 3 else list(done_list)
    if not tail:
        return None
    return sum(tail) / len(tail)


def ref_median(values):
    ordered = sorted(values)
    count = len(ordered)
    if count == 0:
        return None
    if count % 2:
        return ordered[count // 2]
    return (ordered[count // 2 - 1] + ordered[count // 2]) / 2


# T7 (ronda de correcciones): la medida es MONOTONA. Una medida nueva nunca baja un contador de la anterior ni `measured_tokens`
# del sprint (las transcripciones pueden haberse borrado o leerse desde otro clon): por campo gana el mayor. Referencia escrita a
# mano, sin importar sl_product.
def merge_measure(old, new):
    if old is None:
        return dict(new)
    return dict((name, max(old[name], new[name])) for name in MEASURE_KEYS)


def merge_tokens(old, new):
    return new if old is None else max(old, new)


# --- identificadores: comprobaciones de referencia sin regex ---

def ref_key_ok(text):
    if not (text.startswith("c") and text[1:].isascii() and text[1:].isdigit()):
        return False
    digits = text[1:]
    if digits[0] == "0" and len(digits) != 2:
        return False
    if len(digits) < 2 or len(digits) > 4:
        return False
    return 1 <= int(digits) <= 2000


def ref_slug_ok(text):
    if not (1 <= len(text) <= 40) or not text.isascii():
        return False
    parts = text.split("-")
    return all(p and all(c in "abcdefghijklmnopqrstuvwxyz0123456789" for c in p) for p in parts)


def ref_sprint_ok(text):
    return (text.startswith("s") and text[1:].isascii() and text[1:].isdigit() and text[1] != "0"
            and 1 <= int(text[1:]) <= 999) if len(text) > 1 else False


def ref_id_ok(text):
    head = text.split("-", 2)
    if len(head) != 3:
        return False
    return ref_sprint_ok(head[0]) and ref_key_ok(head[1]) and ref_slug_ok(head[2]) and len(text) <= 51


RESERVED_SEGMENTS = ("auto_merge", "stash")
DEVICES = tuple(["con", "prn", "aux", "nul"] + ["com%d" % i for i in range(0, 10)] +
                ["lpt%d" % i for i in range(0, 10)])


def ref_reserved_segment(name):
    """Pseudo-refs de git (`*_head`, auto_merge, stash) y dispositivos de Windows: no valen como segmento."""
    return name.endswith("_head") or name in RESERVED_SEGMENTS or name in DEVICES


def ref_hash_like(text):
    """Solo hexadecimal de 7 o mas caracteres (abreviatura o SHA completo)."""
    return len(text) >= 7 and all(c in "0123456789abcdef" for c in text)


REF_FIRST_SEGMENTS = ("refs", "heads", "tags", "remotes", "origin", "upstream")


def ref_integration_ok(text):
    if not (1 <= len(text) <= 64) or text == "head" or text == "card" or text.startswith("card/"):
        return False
    if ref_hash_like(text):
        return False
    if text.split("/")[0] in REF_FIRST_SEGMENTS:
        return False
    for part in text.split("/"):
        if not part or part[0] in "_-":
            return False
        if not all(c in "abcdefghijklmnopqrstuvwxyz0123456789_-" for c in part):
            return False
        if ref_reserved_segment(part):
            return False
    return True


def ref_version_ok(text):
    parts = text.split(".")
    if len(parts) != 3:
        return False
    for part in parts:
        if not (part.isascii() and part.isdigit()) or not 1 <= len(part) <= 9:
            return False
        if part[0] == "0" and len(part) != 1:
            return False
    return True


KEYS_VALID = ["c01", "c09", "c10", "c99", "c100", "c999", "c1000", "c1999", "c2000"]
KEYS_INVALID = ["c00", "c007", "c2001", "c0", "c1", "c", "C07", "c07 ", "x07", "c-7", "c07\n", "c3000", "c10000",
                "c0100", "", "c\u0663\u0667"]
SLUGS_VALID = ["a", "login-form", "a1-b2", "x" * 40, "0", "a-b-c"]
SLUGS_INVALID = ["", "Login", "a--b", "-a", "a-", "x" * 41, "caf\u00e9", "a_b", "a b", "a\n", "a/b", "."]
SPRINTS_VALID = ["s1", "s9", "s10", "s99", "s100", "s999"]
SPRINTS_INVALID = ["s0", "s01", "s1000", "s", "S1", "1", "s-1", "s1 ", "sa"]
IDS_VALID = ["s1-c01-a", "s2-c07-login-form", "s999-c2000-" + "x" * 40, "s10-c100-a-b"]
IDS_INVALID = ["s0-c07-x", "s2-c7-x", "s2-c07-", "s2-c07-X", "s2-c2001-x", "c07-login", "s2-c07-x--y",
               "s999-c2000-" + "x" * 41, "s2-c07-x\n"]
BRANCHES_VALID = ["main", "develop", "feat/x", "a/b/c", "a1_b-c", "x" * 64, "release-1", "a_b", "com10", "lpt10",
                  "a" * 6, "g" * 40, "a" * 39 + "g", "feat/" + "a" * 40, "feat/refs", "a/origin", "heads1", "origin2/x",
                  "console", "stasher", "head1", "feat/head", "a/heads", "auto-merge", "stash1"]
BRANCHES_INVALID = ["", "head", "card", "card/x", "card/", "Main", "release-1.0", "a..b", "-a", "_a", "a//b",
                    "a/", "/a", "x" * 65, "a b", "a\n", "a/-b", "feat/x.y",
                    "orig_head", "fetch_head", "merge_head", "cherry_pick_head", "auto_merge", "stash", "con", "prn",
                    "aux", "nul", "com1", "com9", "lpt1", "lpt9", "feat/con", "feat/aux", "a/orig_head",
                    "feat/stash", "a/b/nul", "com0", "lpt0", "feat/com0", "a" * 40, "0" * 64, "deadbeef" * 5, "f" * 64,
                    "0123456789abcdef" * 4, "a" * 7, "a" * 39, "a" * 41, "a" * 63, "1234567", "deadbee",
                    "refs", "heads", "tags", "remotes", "origin", "upstream", "refs/x", "heads/x", "tags/v1",
                    "remotes/o/x", "origin/main", "upstream/main"]
def ref_remote_ok(value):
    """Remoto configurable (13B, T1): str de 1 a 32 de [a-z0-9_-], que empieza por una letra, no es un
    dispositivo de Windows y es distinto de `origin` (una sola representacion por valor)."""
    if type(value) is not str or not 1 <= len(value) <= 32:
        return False
    if not all(c in "abcdefghijklmnopqrstuvwxyz0123456789_-" for c in value):
        return False
    if not ("a" <= value[0] <= "z"):
        return False
    return value != "origin" and value not in DEVICES


def ref_set_remote(config, value):
    """Referencia de `set_remote`: `origin` quita la clave; un valor valido distinto la fija; otro es bad_value
    (devuelve None). No muta `config`."""
    if value == "origin":
        out = dict(config)
        out.pop("remote", None)
        return out
    if not ref_remote_ok(value):
        return None
    out = dict(config)
    out["remote"] = value
    return out


def ref_effective_remote(config):
    return config.get("remote", "origin")


REMOTES_VALID = ["upstream", "o", "fork", "my-fork", "my_fork", "a1", "x" * 32, "origin2", "console", "com10",
                 "lpt10", "originx", "forigin"]
REMOTES_INVALID = ["origin", "", "-x", "_x", "_a", "0", "1kb", "0x1f", "1e3", "9a", "Origin", "ORIGIN", "a/b", "a.b", "a:b", "con", "prn", "aux", "nul",
                   "com1", "lpt9", "x" * 33, "a b", "a\n", "origin\n", "café", "a@b", None, 5, True, [], {}]
VERSIONS_VALID = ["0.0.0", "1.2.3", "10.20.30", "123456789.123456789.123456789", "0.0.123456789"]
VERSIONS_INVALID = ["", "1.2", "1.2.3.4", "01.0.0", "1.02.3", "1.2.03", "v1.0.0", "1.0.0-rc", "1234567890.0.0",
                    "1.2345678901.0", "1.0.1234567890", "1.2.3\n", "a.b.c", "-1.0.0", "1..3"]


# --- 13B, T2: release (referencias escritas a mano, sin importar sl_product) ---
BUMPS = ("major", "minor", "patch")


def ref_next_version(version, bump):
    """Salto de version: major pone minor y patch a 0, minor pone patch a 0; None si el resultado no es una version valida
    (un componente de mas de nueve cifras) o el salto no es uno de BUMPS."""
    if bump not in BUMPS or not ref_version_ok(version):
        return None
    major, minor, patch = (int(part) for part in version.split("."))
    if bump == "major":
        major, minor, patch = major + 1, 0, 0
    elif bump == "minor":
        minor, patch = minor + 1, 0
    else:
        patch += 1
    text = "%d.%d.%d" % (major, minor, patch)
    return text if ref_version_ok(text) else None


def ref_release(state, bump, date):
    """Estado tras `release`: version nueva, una entrada {version, date, cards} en `releases` (claves por numero) y `release` marcado
    en cada tarjeta `done` sin release. None si el salto desborda. No muta `state`."""
    new = ref_next_version(state["version"], bump)
    if new is None:
        return None
    out = clone(state)
    keys = sorted((k for k, e in state["cards"].items() if e["state"] == "done" and e["release"] is None),
                  key=lambda k: int(k[1:]))
    for key in keys:
        out["cards"][key]["release"] = new
    out["version"] = new
    out["releases"].append({"version": new, "date": date, "cards": keys})
    return out


def ref_history_headings(text):
    """Los titulos `## [x]` de un HISTORY.md (CRLF y BOM tolerados): lista de (x, linea completa)."""
    if text.startswith("\ufeff"):
        text = text[1:]
    out = []
    for line in text.replace("\r\n", "\n").split("\n"):
        if line.startswith("## [") and "]" in line:
            out.append((line[4:line.index("]")], line))
    return out


def ref_base_version(text):
    """Version base de `release init`: la mayor `## [X.Y.Z]` valida (por numeros, no por texto) o 0.0.0."""
    found = [tuple(int(p) for p in name.split(".")) for name, _ in ref_history_headings(text) if ref_version_ok(name)]
    return "%d.%d.%d" % max(found) if found else "0.0.0"
