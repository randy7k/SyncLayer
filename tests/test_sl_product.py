"""Fase 13A, T1: tools/sl_product.py (modelo, identificadores y validacion puros). Casos A1 a A5 del plan
docs/plans/2026-12-10-fase13-prd-y-flujo-del-producto.md. Sin nombres de agente como literal (PARAMETRIZED)."""

import ast
import json
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import product_ref as pr  # noqa: E402
import sl_product as sp  # noqa: E402

MODULE_PATH = os.path.join(ROOT, "tools", "sl_product.py")
LAUNCHER_PATH = os.path.join(ROOT, "synclayer", "launcher.py")


def card_error(text, filename=None):
    if filename is None:
        filename = filename_for(text)
    try:
        sp.parse_card(text, filename)
    except sp.ProductError as exc:
        return exc
    return None


def err_text(exc):
    return str(exc) + repr(exc.problems) + exc.reason


class A1Card(unittest.TestCase):
    def test_valid_card_parses(self):
        card = sp.parse_card(pr.card_text(), "c07-login-form.md")
        self.assertEqual(card["id"], "c07")
        self.assertEqual(card["slug"], "login-form")
        self.assertEqual(card["priority"], 10)
        self.assertEqual(card["estimate"], 3)
        self.assertEqual(card["dependencies"], ("c02", "c03"))
        self.assertIsNone(card["sprint"])
        self.assertIsNone(card["branch"])
        self.assertEqual(card["status"], "Backlog")
        self.assertEqual(card["description"], "Let the user sign in.")
        self.assertEqual(card["criteria"], ((False, "The form validates."),))

    def test_valid_variants(self):
        for over in ({"dependencies": "-"}, {"sprint": "s2", "status": "In Progress",
                                              "branch": "card/s2-c07-login-form"},
                     {"status": "Cancelled"}, {"status": "Done"}, {"estimate": "13"}, {"requirement": "NFR-0001"},
                     {"priority": "999"}, {"priority": "1"}, {"title": "x" * 100}):
            self.assertIsNone(card_error(pr.card_text(**over)), over)
        card = card_of(sprint="s2", branch="card/s2-c07-login-form")
        self.assertEqual((card["sprint"], card["branch"]), (2, "card/s2-c07-login-form"))
        body = ["## Description", "a", "", "## Acceptance criteria", "- [x] done one", "- [ ] two"]
        card = card_of(body=body)
        self.assertEqual(card["criteria"], ((True, "done one"), (False, "two")))

    def expect(self, reason, text, filename=None):
        exc = card_error(text, filename)
        self.assertIsNotNone(exc, reason)
        self.assertEqual(exc.reason, reason)
        self.assertNotIn(pr.HOSTILE, err_text(exc))

    def test_invalid_field_values(self):
        H = pr.HOSTILE
        cases = [
            ("bad_key", {"id": "c00"}), ("bad_key", {"id": "c007"}), ("bad_key", {"id": "c2001"}),
            ("bad_key", {"id": H}),
            ("bad_slug", {"slug": "Login"}), ("bad_slug", {"slug": "a--b"}), ("bad_slug", {"slug": "a-"}),
            ("bad_slug", {"slug": "x" * 41}), ("bad_slug", {"slug": "caf\u00e9"}), ("bad_slug", {"slug": H}),
            ("bad_title", {"title": "-" * 0 + " "}), ("bad_title", {"title": "x" * 101}),
            ("hidden_char", {"title": H + "\u202e"}), ("hidden_char", {"title": H + "\u200b"}),
            ("hidden_char", {"title": H + "\x1b"}), ("bad_title", {"title": " padded "}),
            ("bad_requirement", {"requirement": "FR-1"}), ("bad_requirement", {"requirement": "AC-01"}),
            ("bad_requirement", {"requirement": H}),
            ("bad_priority", {"priority": "0"}), ("bad_priority", {"priority": "1000"}),
            ("bad_priority", {"priority": "01"}), ("bad_priority", {"priority": H}),
            ("bad_estimate", {"estimate": "4"}), ("bad_estimate", {"estimate": "0"}),
            ("bad_estimate", {"estimate": "21"}), ("bad_estimate", {"estimate": H}),
            ("dependency_self", {"dependencies": "c07"}), ("dependency_self", {"dependencies": "c02, c07"}),
            ("bad_dependencies", {"dependencies": "c02,c03"}), ("bad_dependencies", {"dependencies": "c02, c02"}),
            ("bad_dependencies", {"dependencies": H}), ("bad_dependencies", {"dependencies": "c02, c0"}),
            ("bad_sprint", {"sprint": "s0"}), ("bad_sprint", {"sprint": H}),
            ("bad_status", {"status": "Cancelado"}), ("bad_status", {"status": "done"}),
            ("bad_status", {"status": H}),
            ("bad_branch", {"branch": "card/x"}), ("bad_branch", {"branch": H}),
            ("bad_branch", {"branch": "card/s2-c08-login-form"}),
            ("bad_branch", {"branch": "card/s2-c07-other"}),
        ]
        for reason, over in cases:
            with self.subTest(over=over):
                self.expect(reason, pr.card_text(**over))

    def test_invalid_structure(self):
        good = pr.card_text()
        lines = good.split("\n")
        # clave de mas, de menos, repetida y en otro orden
        extra = lines[:11] + ["extra: 1"] + lines[11:]
        self.expect("frontmatter", "\n".join(extra))
        self.expect("frontmatter", "\n".join(lines[:5] + lines[6:]))
        self.expect("frontmatter", "\n".join(lines[:5] + [lines[4]] + lines[6:]))
        swapped = list(lines)
        swapped[1], swapped[2] = swapped[2], swapped[1]
        self.expect("frontmatter", "\n".join(swapped))
        self.expect("frontmatter", good.replace("title: Login form", "title:Login form"))
        self.expect("frontmatter", good.replace("---\n", "", 1))
        self.expect("marker", good.replace(pr.CARD_MARKER, "<!-- other -->"))
        self.expect("sections", good.replace("## Description", "## Descripcion"))
        self.expect("sections", good.replace("## Acceptance criteria", "## Criterios"))
        self.expect("no_description", pr.card_text(body=["## Description", "", "## Acceptance criteria",
                                                         "- [ ] a"]))
        self.expect("no_criteria", pr.card_text(body=["## Description", "d", "", "## Acceptance criteria"]))
        self.expect("criteria_format", pr.card_text(body=["## Description", "d", "", "## Acceptance criteria",
                                                          "- [ ] ok", "free text"]))
        self.expect("criteria_format", pr.card_text(body=["## Description", "d", "", "## Acceptance criteria",
                                                          "- [] ok"]))

    def test_file_level_checks(self):
        good = pr.card_text()
        self.expect("crlf", good.replace("\n", "\r\n"))
        self.expect("bom", "\ufeff" + good)
        self.expect("too_big", good + "x" * 33000)
        self.expect("hidden_char", good.replace("Let the user", "Let\u202e the user"))
        self.expect("hidden_char", good.replace("Let the user", "Let\x00 the user"))
        self.expect("hidden_char", good.replace("Let the user", "Let\u2060 the user"))
        self.expect("name_mismatch", good, "c08-login-form.md")
        self.expect("name_mismatch", good, "c07-other.md")
        self.expect("name_mismatch", good, "c07-login-form.txt")
        self.expect("not_text", b"bytes")
        self.assertIsNone(card_error(good, "c07-login-form.md"))

    def test_size_limit_is_on_bytes(self):
        body = ["## Description", "\u00e9" * 17000, "", "## Acceptance criteria", "- [ ] a"]
        self.expect("too_big", pr.card_text(body=body))

    def test_messages_never_repeat_the_value(self):
        for reason in sp.REASONS:
            self.assertNotIn(pr.HOSTILE, sp.MESSAGES[reason])
            self.assertTrue(sp.MESSAGES[reason].isascii())
        self.assertEqual(set(sp.MESSAGES), set(sp.REASONS))
        with self.assertRaises(ValueError):
            sp.ProductError("not a reason")


class A2Prd(unittest.TestCase):
    def expect(self, reason, text):
        with self.assertRaises(sp.ProductError) as cm:
            sp.parse_prd(text)
        self.assertEqual(cm.exception.reason, reason)
        self.assertNotIn(pr.HOSTILE, err_text(cm.exception))

    def test_valid(self):
        prd = sp.parse_prd(pr.prd_text(fr=("FR-01", "FR-02"), nfr=("NFR-01", "NFR-0002"), ac=("AC-01",)))
        self.assertEqual(prd["name"], "Demo")
        self.assertEqual(prd["fr"], ("FR-01", "FR-02"))
        self.assertEqual(prd["nfr"], ("NFR-01", "NFR-0002"))
        self.assertEqual(prd["ac"], ("AC-01",))

    def test_no_nfr_is_valid_and_crlf_is_normalized(self):
        sp.parse_prd(pr.prd_text(nfr=()))
        self.assertEqual(sp.parse_prd(pr.prd_text().replace("\n", "\r\n"))["fr"], ("FR-01",))
        self.assertEqual(sp.canonical_sha256(pr.prd_text()), sp.canonical_sha256(pr.prd_text().replace("\n", "\r\n")))
        self.assertEqual(len(sp.canonical_sha256("x")), 64)

    def test_invalid(self):
        good = pr.prd_text()
        self.expect("marker", good.replace(pr.PRD_MARKER, "<!-- synclayer-prd v2 -->"))
        self.expect("prd_title", good.replace("# PRD: Demo", "# PRD:"))
        self.expect("prd_title", good.replace("# PRD: Demo", "# Demo"))
        self.expect("prd_headings", good.replace("## 1. Goal", "## 1. Objetivo"))
        self.expect("prd_headings", good.replace("## 2. Users", "## 2. Usuarios"))
        self.expect("prd_headings", good.replace("## 6. Out of scope\n", ""))
        self.expect("prd_headings", good + "## 9. Acceptance criteria\n")
        swapped = good.replace("## 5. Scope", "## TMP").replace("## 6. Out of scope", "## 5. Scope") \
            .replace("## TMP", "## 6. Out of scope")
        self.expect("prd_headings", swapped)
        self.expect("prd_items", pr.prd_text(fr=("FR-01", "FR-01")))
        self.expect("prd_items", pr.prd_text(ac=("AC-01", "AC-01")))
        self.expect("prd_items", pr.prd_text(fr=("FR-1",)))
        self.expect("prd_items", pr.prd_text(fr=("FR-12345",)))
        self.expect("prd_items", pr.prd_text(fr=(pr.HOSTILE,)))
        self.expect("prd_items", good.replace("- NFR-01: text", "- FR-09: text"))
        self.expect("prd_no_fr", pr.prd_text(fr=()))
        self.expect("prd_no_ac", pr.prd_text(ac=()))
        self.expect("bom", "\ufeff" + good)
        self.expect("too_big", good + "x" * (256 * 1024))
        self.expect("hidden_char", good.replace("Demo", "De\u202emo"))
        self.expect("hidden_char", good.replace("Demo", "De\u200bmo"))
        self.expect("hidden_char", good.replace("Demo", "De\x07mo"))
        self.expect("not_text", None)

    def test_old_spanish_titles_are_rejected(self):
        spanish = ["## 1. Objetivo", "## 2. Usuarios", "## 3. Requisitos funcionales",
                   "## 4. Requisitos no funcionales", "## 5. Alcance", "## 6. Fuera de alcance",
                   "## 7. Restricciones", "## 8. Supuestos", "## 9. Criterios de aceptacion"]
        text = pr.prd_text()
        for en, es in zip(pr.PRD_HEADINGS, spanish):
            text = text.replace(en, es)
        self.expect("prd_headings", text)


def parse_ok(text):
    return sp.parse_state(text)


class A3State(unittest.TestCase):
    def problems(self, data):
        return sp.validate_state(data)

    def test_valid_and_round_trip(self):
        state = pr.state_dict()
        self.assertEqual(self.problems(state), [])
        text = sp.serialize_state(state)
        self.assertTrue(text.isascii())
        self.assertTrue(text.endswith("\n"))
        self.assertNotIn("\r", text)
        self.assertEqual(json.loads(text), state)
        self.assertEqual(sp.parse_state(text), state)
        self.assertEqual(sp.serialize_state(sp.parse_state(text)), text)

    def test_serialization_is_stable_sorted_one_entry_per_line(self):
        state = pr.state_dict()
        state["cards"]["c08"] = dict(state["cards"]["c07"], slug="other")
        a = sp.serialize_state(state)
        shuffled = {k: state[k] for k in reversed(list(state))}
        shuffled["cards"] = {k: shuffled["cards"][k] for k in reversed(list(shuffled["cards"]))}
        self.assertEqual(sp.serialize_state(shuffled), a)
        lines = a.split("\n")
        keys = [l.split('"')[1] for l in lines if l.startswith(' "')]
        self.assertEqual(keys, sorted(keys))
        self.assertEqual(sum(1 for l in lines if l.startswith('  "c0')), 2)

    def test_closed_keys(self):
        for path, mutate in (
            ("top", lambda s: s.update(extra=1)), ("top", lambda s: s.pop("releases")),
            ("top", lambda s: s.pop("version")),
            ("config", lambda s: s["config"].update(extra=1)), ("config", lambda s: s["config"].pop("cap_days")),
            ("prd", lambda s: s["prd"].update(extra=1)),
            ("card", lambda s: s["cards"]["c07"].update(extra=1)),
            ("card", lambda s: s["cards"]["c07"].pop("release")),
            ("card", lambda s: s["cards"]["c07"].pop("measure")),
            ("card", lambda s: s["cards"]["c07"].update(__type=1)),
        ):
            state = pr.state_dict()
            mutate(state)
            got = self.problems(state)
            self.assertTrue(got, path)
            self.assertTrue(any(f.startswith(path) for f, _ in got), (path, got))

    def test_exact_types(self):
        def set_schema(s, v):
            s["schema"] = v

        for bad in (True, 1.0, "1", 2, 0, None):
            state = pr.state_dict()
            set_schema(state, bad)
            self.assertTrue(self.problems(state), bad)
        for bad in (True, 3.0, "3", 4, 0, 21):
            state = pr.state_dict()
            state["cards"]["c07"].update(state="done", points=bad)
            self.assertTrue(self.problems(state), bad)
        state = pr.state_dict()
        state["cards"]["c07"].update(state="done", points=5)
        self.assertEqual(self.problems(state), [])
        for bad in (True, 1.5, "10", 0, -1, 10 ** 13):
            state = pr.state_dict()
            state["config"]["budget_tokens"] = bad
            self.assertTrue(self.problems(state), bad)
        state = pr.state_dict()
        state["config"].update(budget_tokens=2000000, cap_days=14, integration_branch="main")
        self.assertEqual(self.problems(state), [])
        for bad in ("Main", "head", "card/x", "a.b", 5):
            state = pr.state_dict()
            state["config"]["integration_branch"] = bad
            self.assertTrue(self.problems(state), bad)
        for bad in ("0.0", "v1.0.0", "1.0.0-rc", "01.0.0", 1, None):
            state = pr.state_dict()
            state["version"] = bad
            self.assertTrue(self.problems(state), bad)
        for bad in ({"sha256": "A" * 64, "approved": "2026-12-10T15:00:00Z"},
                    {"sha256": "a" * 63, "approved": "2026-12-10T15:00:00Z"},
                    {"sha256": "a" * 64, "approved": "2026-13-10T15:00:00Z"},
                    {"sha256": "a" * 64, "approved": "2026-12-10 15:00:00"}, [], "x"):
            state = pr.state_dict()
            state["prd"] = bad
            self.assertTrue(self.problems(state), bad)
        state = pr.state_dict()
        state["prd"] = None
        self.assertEqual(self.problems(state), [])
        self.assertTrue(self.problems([]))
        self.assertTrue(self.problems(None))

    def test_cards_rules(self):
        for key_bad in ("c00", "C07", "c2001", pr.HOSTILE):
            state = pr.state_dict()
            state["cards"][key_bad] = state["cards"].pop("c07")
            self.assertTrue(self.problems(state), key_bad)
        for field, value in (("state", "Done"), ("state", "x"), ("slug", "Bad"), ("sprint", 0), ("sprint", 1000),
                             ("sprint", "s1"), ("id", "s1-c08-login-form"), ("id", "s0-c07-login-form"),
                             ("id", "s1-c07-other"), ("release", 1), ("release", "v1"),
                             ("intervals", [["2026-12-10T15:00:00Z"]]), ("intervals", [["bad", None]]),
                             ("intervals", [[None, None]]), ("intervals", {}),
                             ("measure", {"input_tokens": 1}), ("measure", []),
                             ("measure", dict(input_tokens=-1, output_tokens=0, cache_creation_tokens=0,
                                              cache_read_tokens=0, requests=0, calls=0, agent_seconds=0,
                                              wall_seconds=0, doubtful=False))):
            state = pr.state_dict()
            state["cards"]["c07"][field] = value
            self.assertTrue(self.problems(state), (field, value))
        state = pr.state_dict()
        state["sprints"] = [{"n": 2, "state": "open", "started": "2026-12-10T14:00:00Z", "closed": None,
                             "committed": ["c07"], "added": [], "dropped": [], "points_committed": 3,
                             "points_done": None, "budget_tokens": 100, "cap_days": None}]
        state["cards"]["c07"].update(
            id="s2-c07-login-form", sprint=2, state="doing", points=3, release="1.2.3",
            intervals=[["2026-12-10T15:00:00Z", "2026-12-10T16:00:00Z"], ["2026-12-11T15:00:00Z", None]],
            measure=dict(input_tokens=1, output_tokens=2, cache_creation_tokens=3, cache_read_tokens=4,
                         requests=5, calls=6, agent_seconds=7, wall_seconds=8, doubtful=2))
        state["releases"] = [{"version": "1.2.3", "date": "2026-12-10", "cards": ["c07"]}]
        state["version"] = "1.2.3"
        self.assertEqual(self.problems(state), [])
        # solo un intervalo abierto y al final
        state["cards"]["c07"]["intervals"] = [["2026-12-10T15:00:00Z", None], ["2026-12-11T15:00:00Z", None]]
        self.assertTrue(self.problems(state))

    def test_sprints_rules(self):
        def sprint(**over):
            base = {"n": 1, "state": "planning", "started": None, "closed": None, "committed": [], "added": [],
                    "dropped": [], "points_committed": None, "points_done": None, "budget_tokens": None,
                    "cap_days": None}
            base.update(over)
            return base

        state = pr.state_dict()
        state["sprints"] = [sprint(n=1, state="closed", started="2026-12-01T10:00:00Z",
                                   closed="2026-12-08T10:00:00Z", committed=["c07"], points_committed=3,
                                   points_done=3, budget_tokens=100),
                            sprint(n=2, state="open", started="2026-12-09T10:00:00Z", committed=["c07"],
                                   points_committed=3, budget_tokens=100)]
        self.assertEqual(self.problems(state), [])
        bad_cases = [
            [sprint(n=0)], [sprint(n=1000)], [sprint(n=True)], [sprint(state="x")],
            [sprint(), sprint(n=2)],                      # dos planning
            [sprint(), sprint(n=2, state="open", started="2026-12-09T10:00:00Z")],
            [sprint(n=2), sprint(n=1, state="closed")],  # desorden
            [sprint(n=1), sprint(n=1, state="closed")],   # repetido
            [sprint(committed=["C07"])], [sprint(committed=["c07", "c07"])], [sprint(added=["x"])],
            [sprint(dropped="c07")], [sprint(extra=1)], [sprint(started="x")], [sprint(budget_tokens=0)],
            [sprint(cap_days=0)], [sprint(points_committed=-1)], [sprint(points_done=1.5)],
            ["x"],
        ]
        for bad in bad_cases:
            state = pr.state_dict()
            state["sprints"] = bad
            self.assertTrue(self.problems(state), bad)
        state = pr.state_dict()
        state["sprints"] = {}
        self.assertTrue(self.problems(state))

    def test_releases_reserved(self):
        state = pr.state_dict()
        state["releases"] = [{"version": "1.0.0", "date": "2026-12-10", "cards": ["c07"]}]
        state["version"] = "1.0.0"
        self.assertEqual(self.problems(state), [])
        for bad in ([{"version": "1.0", "date": "2026-12-10", "cards": []}],
                    [{"version": "1.0.0", "date": "x", "cards": []}], ["x"], [{"version": "1.0.0"}],
                    [{"version": "1.0.0", "date": "2026-12-10"}],
                    [{"version": "1.0.0", "date": "2026-12-10", "cards": [], "extra": 1}], {}):
            state["releases"] = bad
            self.assertTrue(self.problems(state), bad)

    def test_problems_never_echo_values(self):
        state = pr.state_dict()
        state["version"] = pr.HOSTILE
        state["cards"][pr.HOSTILE] = state["cards"]["c07"]
        state["cards"]["c07"]["slug"] = pr.HOSTILE
        state["config"]["integration_branch"] = pr.HOSTILE
        state["extra" + pr.HOSTILE] = 1
        got = self.problems(state)
        self.assertTrue(got)
        self.assertNotIn(pr.HOSTILE, repr(got))
        for field, reason in got:
            self.assertIn(reason, sp.REASONS)

    def parse_error(self, text):
        with self.assertRaises(sp.ProductError) as cm:
            sp.parse_state(text)
        self.assertNotIn(pr.HOSTILE, err_text(cm.exception))
        return cm.exception.reason

    def test_parse_state_rejections(self):
        good = sp.serialize_state(pr.state_dict())
        self.assertEqual(self.parse_error(good.replace('"schema": 1', '"schema": 1, "schema": 1')), "duplicate_key")
        self.assertEqual(self.parse_error(good.replace('"schema": 1', '"schema": NaN')), "bad_json")
        self.assertEqual(self.parse_error(good.replace('"schema": 1', '"schema": Infinity')), "bad_json")
        self.assertEqual(self.parse_error(good.replace('"schema": 1', '"schema": 1e999')), "invalid_state")
        self.assertEqual(self.parse_error("{"), "bad_json")
        self.assertEqual(self.parse_error(""), "bad_json")
        self.assertEqual(self.parse_error("[]"), "not_object")
        self.assertEqual(self.parse_error(good.replace('"schema": 1', '"schema": 2')), "invalid_state")
        self.assertEqual(self.parse_error(good + " " * (1024 * 1024)), "too_big")
        self.assertEqual(self.parse_error(good.replace("login-form", "login-f\u00f6rm")), "not_ascii")
        self.assertEqual(self.parse_error("\ufeff" + good), "not_ascii")
        self.assertEqual(self.parse_error(good.replace("\n", "\r\n")), "crlf")
        self.assertEqual(self.parse_error(good.replace('"schema"', '"__type"')), "invalid_state")
        self.assertEqual(self.parse_error(None), "not_text")
        exc = None
        try:
            sp.parse_state(good.replace('"schema": 1', '"schema": 2'))
        except sp.ProductError as e:
            exc = e
        self.assertTrue(exc.problems)

    def test_serialize_rejects_invalid_and_oversize(self):
        state = pr.state_dict()
        state["schema"] = 2
        with self.assertRaises(sp.ProductError):
            sp.serialize_state(state)
        state = pr.state_dict()
        for i in range(8, 1500):
            state["cards"]["c%02d" % i if i < 100 else "c%d" % i] = dict(state["cards"]["c07"], slug="s%d" % i)
        text = sp.serialize_state(state)
        self.assertLess(len(text), 1024 * 1024)
        self.assertEqual(sp.parse_state(text), state)


def planned_state():
    """Estado con PRD aprobado y tres tarjetas admitidas."""
    state = pr.state_dict()
    state["cards"] = {}
    cards = [card_of(id="c%02d" % n, slug="card-%d" % n, dependencies=dep, estimate="2")
             for n, dep in ((1, "-"), (2, "c01"), (3, "c01, c02"))]
    deps = {c["id"]: c["dependencies"] for c in cards}
    return sp.next_state(state, "admit", cards=cards, deps={}, prd_sha256="a" * 64), deps


NOW = "2026-12-10T15:00:00Z"
NOW2 = "2026-12-10T16:00:00Z"


class A4Transitions(unittest.TestCase):
    def fail(self, reason, *args, **kw):
        with self.assertRaises(sp.ProductError) as cm:
            sp.next_state(*args, **kw)
        self.assertEqual(cm.exception.reason, reason)

    def test_admit(self):
        state, deps = planned_state()
        sha = "a" * 64
        self.assertEqual(sorted(state["cards"]), ["c01", "c02", "c03"])
        self.assertEqual(state["cards"]["c01"]["state"], "backlog")
        self.assertEqual(sp.validate_state(state), [])
        # el original no se muta
        before = pr.clone(state)
        sp.next_state(state, "add", key="c01")
        self.assertEqual(state, before)
        card = card_of(id="c04", slug="card-4", dependencies="-")
        # PRD sin aprobar y PRD cambiado
        self.fail("prd_not_approved", dict(state, prd=None), "admit", cards=[card], deps=deps, prd_sha256=sha)
        self.fail("prd_changed", state, "admit", cards=[card], deps=deps, prd_sha256="b" * 64)
        sp.next_state(state, "admit", cards=[card], deps=deps, prd_sha256=sha)
        # clave ya conocida, slug repetido (frente a la entrada, al lote y a tarjetas canceladas)
        self.fail("card_known", state, "admit", cards=[card_of(id="c01", slug="zzz", dependencies="-")], deps=deps,
                  prd_sha256=sha)
        self.fail("slug_repeated", state, "admit", cards=[card_of(id="c09", slug="card-1", dependencies="-")],
                  deps=deps, prd_sha256=sha)
        dup = [card_of(id="c09", slug="dup", dependencies="-"), card_of(id="c10", slug="dup", dependencies="-")]
        self.fail("slug_repeated", state, "admit", cards=dup, deps=deps, prd_sha256=sha)
        cancelled = sp.next_state(state, "cancel", key="c03", deps=deps)
        self.fail("slug_repeated", cancelled, "admit", cards=[card_of(id="c09", slug="card-3", dependencies="-")],
                  deps=deps, prd_sha256=sha)
        # dependencia inexistente y ciclo dentro del lote
        self.fail("dependency_unknown", state, "admit", cards=[card_of(id="c09", slug="x9", dependencies="c50")],
                  deps=deps, prd_sha256=sha)
        cyc = [card_of(id="c09", slug="x9", dependencies="c10"), card_of(id="c10", slug="x10", dependencies="c09")]
        self.fail("dependency_cycle", state, "admit", cards=cyc, deps=deps, prd_sha256=sha)
        self.fail("no_cards", state, "admit", cards=[], deps=deps, prd_sha256=sha)
        # una tarjeta que no esta en su estado inicial
        self.fail("card_not_new", state, "admit", cards=[card_of(id="c09", slug="x9", dependencies="-",
                                                                  status="Done")], deps=deps, prd_sha256=sha)

    def test_cycles(self):
        self.assertFalse(sp.has_cycle({"c01": (), "c02": ("c01",), "c03": ("c01", "c02")}))
        self.assertTrue(sp.has_cycle({"c01": ("c02",), "c02": ("c01",)}))
        self.assertTrue(sp.has_cycle({"c01": ("c01",)}))
        self.assertTrue(sp.has_cycle({"c01": ("c02",), "c02": ("c03",), "c03": ("c01",)}))
        self.assertFalse(sp.has_cycle({}))
        big = {"c%02d" % i: ("c%02d" % (i - 1),) for i in range(2, 100)}
        self.assertFalse(sp.has_cycle(big))

    def test_cancel(self):
        state, deps = planned_state()
        self.fail("has_dependents", state, "cancel", key="c01", deps=deps)
        out = sp.next_state(state, "cancel", key="c03", deps=deps)
        self.assertEqual(out["cards"]["c03"]["state"], "cancelled")
        self.fail("bad_transition", out, "cancel", key="c03", deps=deps)
        # un dependiente cancelado ya no bloquea
        out = sp.next_state(out, "cancel", key="c02", deps=deps)
        out = sp.next_state(out, "cancel", key="c01", deps=deps)
        self.fail("unknown_card", state, "cancel", key="c50", deps=deps)
        # de todo
        todo = sp.next_state(state, "add", key="c03")
        todo = sp.next_state(todo, "cancel", key="c03", deps=deps)
        self.assertEqual(todo["cards"]["c03"]["state"], "cancelled")
        self.assertIsNone(todo["cards"]["c03"]["sprint"])
        self.assertEqual(todo["sprints"][0]["committed"], [])
        # una tarjeta doing se devuelve antes a todo
        doing = self.start_and_move(state, "c01")
        self.fail("bad_transition", doing, "cancel", key="c01", deps={})

    def start_and_move(self, state, key, to="doing"):
        state = sp.next_state(state, "set_branch", value="main")
        state = sp.next_state(state, "set_budget", value=1000)
        state = sp.next_state(state, "add", key=key)
        state = sp.next_state(state, "start", now=NOW, estimates={key: 2}, deps={key: ()})
        return sp.next_state(state, "move", key=key, to=to, now=NOW, deps={key: ()}, budget_exhausted=False, cap_expired=False)

    def test_add_drop_and_sprint_lifecycle(self):
        state, deps = planned_state()
        s = sp.next_state(state, "add", key="c01")
        self.assertEqual(s["cards"]["c01"]["state"], "todo")
        self.assertEqual(s["cards"]["c01"]["sprint"], 1)
        self.assertEqual([(x["n"], x["state"], x["committed"]) for x in s["sprints"]], [(1, "planning", ["c01"])])
        self.fail("bad_transition", s, "add", key="c01")
        self.fail("unknown_card", s, "add", key="c50")
        d = sp.next_state(s, "drop", key="c01")
        self.assertEqual(d["cards"]["c01"]["state"], "backlog")
        self.assertIsNone(d["cards"]["c01"]["sprint"])
        self.assertEqual(d["sprints"][0]["committed"], [])
        self.fail("bad_transition", d, "drop", key="c01")
        # start exige presupuesto, tarjetas y dependencias
        self.fail("no_budget", s, "start", now=NOW, estimates={"c01": 2}, deps=deps)
        s = sp.next_state(s, "set_budget", value=5000)
        self.fail("no_cards", d, "start", now=NOW, estimates={}, deps=deps)
        s2 = sp.next_state(sp.next_state(state, "set_budget", value=5000), "add", key="c02")
        self.fail("dependency_not_done", s2, "start", now=NOW, estimates={"c02": 2}, deps=deps)
        started = sp.next_state(s, "start", now=NOW, estimates={"c01": 2}, deps=deps)
        sprint = started["sprints"][0]
        self.assertEqual((sprint["state"], sprint["started"], sprint["points_committed"], sprint["budget_tokens"]),
                         ("open", NOW, 2, 5000))
        self.assertEqual(started["cards"]["c01"]["points"], 2)
        self.assertEqual(sp.validate_state(started), [])
        self.fail("bad_transition", started, "start", now=NOW, estimates={"c01": 2}, deps=deps)
        # en un sprint open, add anota en added y drop en dropped
        added = sp.next_state(started, "add", key="c03", estimates={"c03": 3})
        self.assertEqual(added["sprints"][0]["added"], ["c03"])
        self.assertEqual(added["sprints"][0]["committed"], ["c01"])
        dropped = sp.next_state(added, "drop", key="c01")
        self.assertEqual(dropped["sprints"][0]["dropped"], ["c01"])
        self.assertEqual(sp.validate_state(dropped), [])
        # dependencia dentro del mismo sprint si vale
        s3 = sp.next_state(sp.next_state(sp.next_state(state, "set_budget", value=5), "add", key="c01"), "add",
                           key="c02")
        sp.next_state(s3, "start", now=NOW, estimates={"c01": 2, "c02": 2}, deps=deps)

    def test_set_commands(self):
        state, _ = planned_state()
        self.fail("bad_value", state, "set_budget", value=0)
        self.fail("bad_value", state, "set_budget", value=True)
        self.fail("bad_value", state, "set_days", value=0)
        self.fail("bad_value", state, "set_branch", value="Main")
        self.fail("bad_value", state, "set_branch", value="card/x")
        out = sp.next_state(sp.next_state(sp.next_state(state, "set_days", value=14), "set_budget", value=9),
                            "set_branch", value="feat/x")
        self.assertEqual(out["config"], {"budget_tokens": 9, "cap_days": 14, "integration_branch": "feat/x"})
        self.assertIsNone(sp.next_state(out, "set_days", value=None)["config"]["cap_days"])
        # con el sprint abierto, subir el presupuesto llega al sprint
        o = self.start_and_move(state, "c01")
        o = sp.next_state(o, "set_budget", value=7777)
        self.assertEqual(o["sprints"][0]["budget_tokens"], 7777)
        self.assertEqual(o["config"]["budget_tokens"], 7777)

    def test_move_rules(self):
        state, deps = planned_state()
        base = sp.next_state(sp.next_state(state, "set_budget", value=100), "add", key="c01")
        base = sp.next_state(base, "start", now=NOW, estimates={"c01": 2}, deps=deps)
        self.fail("no_integration_branch", base, "move", key="c01", to="doing", now=NOW, deps=deps, budget_exhausted=False, cap_expired=False)
        base = sp.next_state(base, "set_branch", value="main")
        self.fail("budget_exhausted", base, "move", key="c01", to="doing", now=NOW, deps=deps,
                  budget_exhausted=True, cap_expired=False)
        self.fail("cap_expired", base, "move", key="c01", to="doing", now=NOW, deps=deps, cap_expired=True, budget_exhausted=False)
        self.fail("bad_transition", base, "move", key="c01", to="done", now=NOW, deps=deps)
        self.fail("bad_value", base, "move", key="c01", to="cancelled", now=NOW, deps=deps)
        doing = sp.next_state(base, "move", key="c01", to="doing", now=NOW, deps=deps, budget_exhausted=False, cap_expired=False)
        card = doing["cards"]["c01"]
        self.assertEqual((card["state"], card["id"], card["intervals"]), ("doing", "s1-c01-card-1", [[NOW, None]]))
        self.assertEqual(sp.validate_state(doing), [])
        # una sola en doing
        both = sp.next_state(doing, "add", key="c02", estimates={"c02": 2})
        self.fail("another_doing", both, "move", key="c02", to="doing", now=NOW, deps={"c02": ()}, budget_exhausted=False, cap_expired=False)
        # done cierra el intervalo
        done = sp.next_state(doing, "move", key="c01", to="done", now=NOW2, deps=deps)
        self.assertEqual(done["cards"]["c01"]["intervals"], [[NOW, NOW2]])
        self.assertEqual(done["cards"]["c01"]["state"], "done")
        self.assertEqual(sp.validate_state(done), [])
        # done -> todo -> doing: el ID fijado no cambia
        again = sp.next_state(done, "move", key="c01", to="todo", now=NOW2, deps=deps)
        self.assertEqual(again["cards"]["c01"]["state"], "todo")
        redo = sp.next_state(again, "move", key="c01", to="doing", now="2026-12-11T10:00:00Z", deps=deps, budget_exhausted=False, cap_expired=False)
        self.assertEqual(redo["cards"]["c01"]["id"], "s1-c01-card-1")
        self.assertEqual(len(redo["cards"]["c01"]["intervals"]), 2)
        self.assertEqual(sp.validate_state(redo), [])
        # doing -> todo cierra el intervalo
        back = sp.next_state(doing, "move", key="c01", to="todo", now=NOW2, deps=deps)
        self.assertEqual(back["cards"]["c01"]["intervals"], [[NOW, NOW2]])
        # dependencia sin terminar
        s2 = sp.next_state(sp.next_state(doing, "move", key="c01", to="todo", now=NOW2, deps=deps), "add",
                           key="c02", estimates={"c02": 2})
        self.fail("dependency_not_done", s2, "move", key="c02", to="doing", now=NOW2, deps=deps, budget_exhausted=False, cap_expired=False)
        # sin sprint abierto
        self.fail("no_open_sprint", state, "move", key="c01", to="doing", now=NOW, deps=deps, budget_exhausted=False, cap_expired=False)

    def test_close_carries_over_and_keeps_ids(self):
        state, deps = planned_state()
        s = sp.next_state(sp.next_state(state, "set_budget", value=100), "set_branch", value="main")
        s = sp.next_state(sp.next_state(s, "add", key="c01"), "add", key="c02")
        s = sp.next_state(s, "start", now=NOW, estimates={"c01": 2, "c02": 2}, deps=deps)
        s = sp.next_state(s, "move", key="c01", to="doing", now=NOW, deps=deps, budget_exhausted=False, cap_expired=False)
        s = sp.next_state(s, "move", key="c01", to="done", now=NOW2, deps=deps)
        s = sp.next_state(s, "move", key="c02", to="doing", now=NOW2, deps=deps, budget_exhausted=False, cap_expired=False)
        closed = sp.next_state(s, "close", now="2026-12-12T10:00:00Z")
        sprint = closed["sprints"][0]
        self.assertEqual((sprint["state"], sprint["closed"], sprint["points_done"]),
                         ("closed", "2026-12-12T10:00:00Z", 2))
        self.assertEqual(closed["cards"]["c01"]["state"], "done")
        c2 = closed["cards"]["c02"]
        self.assertEqual((c2["state"], c2["sprint"], c2["id"]), ("backlog", None, "s1-c02-card-2"))
        self.assertEqual(c2["intervals"], [[NOW2, "2026-12-12T10:00:00Z"]])
        self.assertEqual(sp.validate_state(closed), [])
        self.fail("bad_transition", closed, "close", now=NOW)
        self.assertEqual(sp.carried_over(s, closed), ["c02"])
        # sprint nuevo: la tarjeta arrastrada conserva su ID y se puede volver a empezar sin cambiarlo
        n = sp.next_state(closed, "add", key="c02")
        self.assertEqual(n["sprints"][-1]["n"], 2)
        n = sp.next_state(n, "start", now="2026-12-13T10:00:00Z", estimates={"c02": 2}, deps={"c02": ("c01",)})
        n = sp.next_state(n, "move", key="c02", to="doing", now="2026-12-13T11:00:00Z", deps={"c02": ("c01",)}, budget_exhausted=False, cap_expired=False)
        self.assertEqual(n["cards"]["c02"]["id"], "s1-c02-card-2")
        self.assertEqual(n["cards"]["c02"]["sprint"], 2)
        self.assertEqual(sp.validate_state(n), [])

    def test_unknown_action_and_extra_arguments(self):
        state, _ = planned_state()
        self.fail("bad_action", state, "explode")
        self.fail("bad_action", state, 5)
        with self.assertRaises(TypeError):
            sp.next_state(state, "add", key="c01", nonsense=1)

    def test_fibonacci(self):
        self.assertEqual(sp.ESTIMATES, (1, 2, 3, 5, 8, 13))
        for n in (1, 2, 3, 5, 8, 13):
            self.assertIsNone(card_error(pr.card_text(estimate=str(n))))
        for n in (0, 4, 6, 7, 9, 10, 12, 14, 21):
            self.assertEqual(card_error(pr.card_text(estimate=str(n))).reason, "bad_estimate")

    def test_next_key(self):
        self.assertEqual(sp.next_key([]), "c01")
        self.assertEqual(sp.next_key(["c01", "c02"]), "c03")
        self.assertEqual(sp.next_key(["c01", "c07", "c03"]), "c08")
        self.assertEqual(sp.next_key(["c99"]), "c100")
        self.assertEqual(sp.next_key(["c1999"]), "c2000")
        with self.assertRaises(sp.ProductError) as cm:
            sp.next_key(["c2000"])
        self.assertEqual(cm.exception.reason, "keys_exhausted")
        # claves de estado y de archivo juntas; una cancelada no se reutiliza porque sigue en el estado
        state, deps = planned_state()
        state = sp.next_state(state, "cancel", key="c03", deps=deps)
        self.assertEqual(sp.next_key(list(state["cards"]) + ["c05"]), "c06")
        with self.assertRaises(sp.ProductError) as cm:
            sp.next_key(["c01", pr.HOSTILE])
        self.assertEqual(cm.exception.reason, "bad_key")
        self.assertNotIn(pr.HOSTILE, err_text(cm.exception))


class A5Identifiers(unittest.TestCase):
    def test_regexes_against_reference(self):
        for text in pr.KEYS_VALID + pr.KEYS_INVALID:
            self.assertEqual(sp.KEY_RE.fullmatch(text) is not None, pr.ref_key_ok(text), repr(text))
        for text in pr.SLUGS_VALID + pr.SLUGS_INVALID:
            self.assertEqual(sp.SLUG_RE.fullmatch(text) is not None, pr.ref_slug_ok(text), repr(text))
        for text in pr.SPRINTS_VALID + pr.SPRINTS_INVALID:
            self.assertEqual(sp.SPRINT_RE.fullmatch(text) is not None, pr.ref_sprint_ok(text), repr(text))
        for text in pr.IDS_VALID + pr.IDS_INVALID:
            self.assertEqual(sp.ID_RE.fullmatch(text) is not None, pr.ref_id_ok(text), repr(text))
        for text in pr.BRANCHES_VALID + pr.BRANCHES_INVALID:
            self.assertEqual(sp.valid_integration_branch(text), pr.ref_integration_ok(text), repr(text))

    def test_reference_corpora_are_what_they_say(self):
        for valid, invalid, ok in ((pr.KEYS_VALID, pr.KEYS_INVALID, pr.ref_key_ok),
                                   (pr.SLUGS_VALID, pr.SLUGS_INVALID, pr.ref_slug_ok),
                                   (pr.SPRINTS_VALID, pr.SPRINTS_INVALID, pr.ref_sprint_ok),
                                   (pr.IDS_VALID, pr.IDS_INVALID, pr.ref_id_ok),
                                   (pr.BRANCHES_VALID, pr.BRANCHES_INVALID, pr.ref_integration_ok),
                                   (pr.VERSIONS_VALID, pr.VERSIONS_INVALID, pr.ref_version_ok)):
            self.assertTrue(valid and invalid)
            for text in valid:
                self.assertTrue(ok(text), text)
            for text in invalid:
                self.assertFalse(ok(text), text)

    def test_regexes_do_not_accept_a_trailing_newline_with_match(self):
        # las funciones validan con fullmatch: un salto final no puede colarse; cada expresion acepta su forma
        # valida y rechaza esa misma forma con un salto de linea al final
        for rx, good in ((sp.KEY_RE, "c07"), (sp.SLUG_RE, "a"), (sp.SPRINT_RE, "s1"), (sp.ID_RE, "s1-c01-a"),
                         (sp.INTEGRATION_RE, "main"), (sp.VERSION_RE, "1.2.3")):
            self.assertIsNotNone(rx.fullmatch(good), good)
            self.assertIsNone(rx.fullmatch(good + "\n"), good)
        self.assertTrue(sp.valid_integration_branch("main"))
        self.assertFalse(sp.valid_integration_branch("main\n"))
        self.assertFalse(sp.valid_integration_branch(None))
        self.assertFalse(sp.valid_integration_branch(5))

    def test_card_id_and_branch_name(self):
        self.assertEqual(sp.card_id(2, "c07", "login-form"), "s2-c07-login-form")
        self.assertEqual(sp.branch_name("s2-c07-login-form"), "card/s2-c07-login-form")
        longest = sp.card_id(999, "c2000", "x" * 40)
        self.assertEqual(len(longest), 51)
        self.assertEqual(len(sp.branch_name(longest)), 56)
        for args in ((0, "c07", "a"), (1000, "c07", "a"), (True, "c07", "a"), ("2", "c07", "a"),
                     (1, "c7", "a"), (1, "c07", "A"), (1, "c07", "x" * 41), (1, "c07", ""), (1, pr.HOSTILE, "a"),
                     (1, "c07", pr.HOSTILE)):
            with self.assertRaises(sp.ProductError) as cm:
                sp.card_id(*args)
            self.assertNotIn(pr.HOSTILE, err_text(cm.exception))
        for bad in ("s0-c07-x", "c07-x", "s2-c07-X", "", None, 5, "s2-c07-x\n"):
            with self.assertRaises(sp.ProductError):
                sp.branch_name(bad)

    def test_integration_branch_rules(self):
        for bad in ("head", "card", "card/x", "Main", "release-1.0", "x" * 65):
            self.assertFalse(sp.valid_integration_branch(bad), bad)
        for good in ("main", "feat/x", "x" * 64):
            self.assertTrue(sp.valid_integration_branch(good), good)

    def test_every_valid_form_fits_the_launcher_alphabet(self):
        with open(LAUNCHER_PATH, encoding="utf-8") as handle:
            tree = ast.parse(handle.read())
        pattern = None
        for node in ast.walk(tree):
            if (isinstance(node, ast.Assign) and any(getattr(t, "id", None) == "_VALUE_RE" for t in node.targets)
                    and isinstance(node.value, ast.Call)):
                pattern = ast.literal_eval(node.value.args[0])
        self.assertEqual(pattern, "[a-z0-9_/-]{1,64}\\Z")
        import re
        value_re = re.compile(pattern)
        # viaja por el lanzador: la clave y el nombre de la rama de integracion (el ID y la rama de la tarjeta los
        # imprime sl_cli y no viajan de vuelta)
        for text in pr.KEYS_VALID + [t for t in pr.BRANCHES_VALID if sp.valid_integration_branch(t)]:
            self.assertIsNotNone(value_re.match(text), text)
        for text in pr.IDS_VALID:
            self.assertIsNotNone(value_re.match(text), text)
        self.assertIsNotNone(value_re.match(sp.branch_name(sp.card_id(999, "c2000", "x" * 40))))

    def test_markers_and_constants(self):
        self.assertEqual(sp.PRD_MARKER, pr.PRD_MARKER)
        self.assertEqual(sp.CARD_MARKER, pr.CARD_MARKER)
        self.assertEqual(sp.CARD_MAX_BYTES, 32 * 1024)
        self.assertEqual(sp.PRD_MAX_BYTES, 256 * 1024)
        self.assertEqual(sp.STATE_MAX_BYTES, 1024 * 1024)
        self.assertEqual(sp.STATES, pr.STATES)


def filename_for(text):
    """Nombre de archivo que corresponde a la clave y al slug del texto de una tarjeta (para las pruebas)."""
    if type(text) is not str:
        return "x.md"
    ident = slug = None
    for line in text.split("\n")[:12]:
        if line.startswith("id: "):
            ident = line[4:]
        elif line.startswith("slug: "):
            slug = line[6:]
    return "%s-%s.md" % (ident, slug)


def card_of(**over):
    text = pr.card_text(**over)
    return sp.parse_card(text, filename_for(text))


def open_state(keys=("c01",)):
    """Estado con el sprint 1 abierto con las tarjetas indicadas (estimacion 2); devuelve (estado, deps)."""
    state, deps = planned_state()
    state = sp.next_state(sp.next_state(state, "set_budget", value=100), "set_branch", value="main")
    for key in keys:
        state = sp.next_state(state, "add", key=key)
    state = sp.next_state(state, "start", now=NOW, estimates=dict((k, 2) for k in keys), deps=deps)
    return state, deps


def move_doing(state, key, deps, now=NOW, **extra):
    kw = dict(key=key, to="doing", now=now, deps=deps, budget_exhausted=False, cap_expired=False)
    kw.update(extra)
    return sp.next_state(state, "move", **kw)


def module_constant(path, name):
    """Valor de una constante de modulo leida por ast (sin importar el modulo)."""
    with open(path, encoding="utf-8") as handle:
        tree = ast.parse(handle.read())
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", None) == name for t in node.targets):
            expr = ast.Expression(node.value)
            ast.fix_missing_locations(expr)
            return eval(compile(expr, path, "eval"), {"__builtins__": {}},
                        {"frozenset": frozenset, "list": list, "range": range})
    raise AssertionError(name)


class B1Review(unittest.TestCase):
    """Correcciones de la revision de T1 (hallazgos S1 a S16 y los de seguridad)."""

    def refuse(self, reason, *args, **kw):
        with self.assertRaises(sp.ProductError) as cm:
            sp.next_state(*args, **kw)
        self.assertEqual(cm.exception.reason, reason)
        return cm.exception

    # S1
    def test_add_in_an_open_sprint_needs_a_fibonacci_estimate(self):
        base, deps = open_state(("c01",))
        for est in (None, {}, {"c03": 4}, {"c03": True}, {"c03": 3.0}, {"c03": "3"}, {"c01": 3}, [("c03", 3)]):
            self.refuse("bad_value", base, "add", key="c03", estimates=est)
        out = sp.next_state(base, "add", key="c03", estimates={"c03": 3})
        self.assertEqual(out["cards"]["c03"]["points"], 3)
        self.assertEqual(out["sprints"][0]["added"], ["c03"])
        # en un sprint planning no hace falta
        state, _ = planned_state()
        self.assertEqual(sp.next_state(state, "add", key="c01")["cards"]["c01"]["state"], "todo")

    # S2
    def test_release_schema_and_version_forms(self):
        self.assertEqual(sp.RELEASE_KEYS, ("cards", "date", "version"))
        state = pr.state_dict()
        state["releases"] = [{"version": "1.0.0", "date": "2026-12-10", "cards": ["c07"]},
                             {"version": "123456789.0.0", "date": "2026-12-11", "cards": []}]
        state["version"] = "123456789.0.0"
        self.assertEqual(sp.validate_state(state), [])
        for bad in ([{"version": "1.0.0", "date": "2026-12-10"}],
                    [{"version": "1.0.0", "date": "2026-12-10", "cards": "c07"}],
                    [{"version": "1.0.0", "date": "2026-12-10", "cards": ["c07", "c07"]}],
                    [{"version": "1.0.0", "date": "2026-12-10", "cards": ["C07"]}],
                    [{"version": "1.0.0", "date": "2026-12-10", "cards": [7]}],
                    [{"version": "1.0.0", "date": "2026-12-10", "cards": [], "extra": 1}],
                    [{"version": "1234567890.0.0", "date": "2026-12-10", "cards": []}]):
            state["releases"] = bad
            self.assertTrue(sp.validate_state(state), bad)
        for text in pr.VERSIONS_VALID + pr.VERSIONS_INVALID:
            self.assertEqual(sp.VERSION_RE.fullmatch(text) is not None, pr.ref_version_ok(text), repr(text))
            state = pr.state_dict()
            state["version"] = text
            self.assertEqual(sp.validate_state(state) == [], pr.ref_version_ok(text), repr(text))
            state = pr.state_dict()
            state["cards"]["c07"]["release"] = text
            if pr.ref_version_ok(text):
                state["version"] = text
                state["releases"] = [{"version": text, "date": "2026-12-10", "cards": ["c07"]}]
            self.assertEqual(sp.validate_state(state) == [], pr.ref_version_ok(text), repr(text))
            state = pr.state_dict()
            state["version"] = text
            state["releases"] = [{"version": text, "date": "2026-12-10", "cards": []}]
            self.assertEqual(sp.validate_state(state) == [], pr.ref_version_ok(text), repr(text))

    # S3 y M1
    def test_integrity_arguments_are_required_in_admit_and_cancel(self):
        state, deps = planned_state()
        card = card_of(id="c04", slug="card-4", dependencies="-")
        sha = "a" * 64
        ok = dict(cards=[card], deps=deps, prd_sha256=sha)
        self.assertEqual(sorted(sp.next_state(state, "admit", **ok)["cards"]), ["c01", "c02", "c03", "c04"])
        for name in ("deps", "prd_sha256", "cards"):
            kw = dict(ok)
            del kw[name]
            self.refuse("bad_value", state, "admit", **kw)
        for bad in ({"prd_sha256": 5}, {"prd_sha256": "x"}, {"prd_sha256": "A" * 64}, {"prd_sha256": None},
                    {"deps": []}, {"deps": None}, {"deps": {"C1": ()}}, {"deps": {"c01": "c02"}},
                    {"deps": {"c01": ()}}, {"cards": None}, {"cards": (card,)}, {"cards": [{}]},
                    {"cards": [{"id": "c09"}]}, {"cards": ["x"]}):
            self.refuse("bad_value", state, "admit", **dict(ok, **bad))
        self.refuse("bad_value", state, "cancel", key="c03")
        self.refuse("bad_value", state, "cancel", key="c03", deps=[])
        self.refuse("bad_value", state, "cancel", key="c03", deps={"c01": ()})
        self.refuse("bad_value", state, "cancel", key="c03", deps={"c01": "c02", "c02": ()})
        self.assertEqual(sp.next_state(state, "cancel", key="c03", deps=deps)["cards"]["c03"]["state"], "cancelled")

    def test_integrity_arguments_are_required_in_start(self):
        state, deps = planned_state()
        s = sp.next_state(sp.next_state(state, "set_budget", value=100), "add", key="c01")
        self.refuse("bad_value", s, "start", now=NOW, deps=deps)
        self.refuse("bad_value", s, "start", now=NOW, estimates=None, deps=deps)
        self.refuse("bad_value", s, "start", now=NOW, estimates={"c01": 2})
        self.refuse("bad_value", s, "start", now=NOW, estimates={"c01": 2}, deps={})
        self.refuse("bad_value", s, "start", now=NOW, estimates={"c01": 2}, deps={"c01": "c02"})
        self.refuse("bad_value", s, "start", now=NOW, estimates=[("c01", 2)], deps=deps)
        self.assertEqual(sp.next_state(s, "start", now=NOW, estimates={"c01": 2}, deps=deps)["sprints"][0]["state"],
                         "open")

    def test_integrity_arguments_are_required_in_move_doing(self):
        base, deps = open_state(("c01",))
        kw = dict(key="c01", to="doing", now=NOW, deps=deps, budget_exhausted=False, cap_expired=False)
        self.assertEqual(sp.next_state(base, "move", **kw)["cards"]["c01"]["state"], "doing")
        for name in ("deps", "budget_exhausted", "cap_expired"):
            partial = dict(kw)
            del partial[name]
            self.refuse("bad_value", base, "move", **partial)
        for bad in (0, 1, None, "no", [], 1.0):
            self.refuse("bad_value", base, "move", **dict(kw, budget_exhausted=bad))
            self.refuse("bad_value", base, "move", **dict(kw, cap_expired=bad))
        self.refuse("bad_value", base, "move", **dict(kw, deps={}))
        self.refuse("bad_value", base, "move", **dict(kw, deps={"c01": "c02"}))
        self.refuse("bad_value", base, "move", **dict(kw, deps=None))
        # las marcas verdaderas siguen negando
        self.refuse("budget_exhausted", base, "move", **dict(kw, budget_exhausted=True))
        self.refuse("cap_expired", base, "move", **dict(kw, cap_expired=True))

    def test_parse_card_requires_the_filename(self):
        with self.assertRaises(TypeError):
            sp.parse_card(pr.card_text())
        for bad in (None, 5, b"c07-login-form.md", ""):
            with self.assertRaises(sp.ProductError) as cm:
                sp.parse_card(pr.card_text(), bad)
            self.assertEqual(cm.exception.reason, "name_mismatch")
        sp.parse_card(pr.card_text(), "c07-login-form.md")

    # S4 y L3
    def test_state_invariants(self):
        base, deps = open_state(("c01", "c02"))
        doing = move_doing(base, "c01", deps)
        self.assertEqual(sp.validate_state(doing), [])
        done = sp.next_state(doing, "move", key="c01", to="done", now=NOW2, deps=deps)
        self.assertEqual(sp.validate_state(done), [])

        def two_doing(s):
            s["cards"]["c02"].update(state="doing", id="s1-c02-card-2", intervals=[[NOW2, None]])

        def sprint_closed(s):
            s["sprints"][0].update(state="closed", closed=NOW2)

        def second_sprint(s):
            s["sprints"].append({"n": 2, "state": "closed", "started": NOW, "closed": NOW2, "committed": [],
                                 "added": [], "dropped": [], "points_committed": 0, "points_done": 0,
                                 "budget_tokens": 5, "cap_days": None})

        cases = [
            (doing, two_doing, ("cards", "another_doing")),
            (doing, lambda s: s["cards"]["c02"].update(sprint=None), ("card.sprint", "bad_value")),
            (doing, lambda s: s["cards"]["c02"].update(sprint=5), ("card.sprint", "bad_value")),
            (doing, sprint_closed, ("card.sprint", "bad_value")),
            (doing, lambda s: s["cards"]["c02"].update(state="backlog"), ("card.sprint", "bad_value")),
            (doing, lambda s: s["cards"]["c02"].update(state="cancelled"), ("card.sprint", "bad_value")),
            (doing, lambda s: s["cards"]["c02"].update(state="backlog", sprint=None), ("card.points", "bad_value")),
            (doing, lambda s: s["cards"]["c02"].update(state="cancelled", sprint=None), ("card.points", "bad_value")),
            (doing, lambda s: s["cards"]["c03"].update(sprint=1), ("card.sprint", "bad_value")),
            (doing, lambda s: s["cards"]["c03"].update(points=2), ("card.points", "bad_value")),
            (doing, lambda s: s["cards"]["c01"].update(id=None), ("card.id", "bad_value")),
            (doing, lambda s: s["cards"]["c01"].update(intervals=[[NOW, NOW2]]), ("card.intervals", "bad_value")),
            (doing, lambda s: s["cards"]["c01"].update(intervals=[]), ("card.intervals", "bad_value")),
            (doing, lambda s: s["cards"]["c02"].update(intervals=[[NOW, None]]), ("card.intervals", "bad_value")),
            (done, lambda s: s["cards"]["c01"].update(intervals=[[NOW, None]]), ("card.intervals", "bad_value")),
            (doing, lambda s: s["cards"]["c01"].update(intervals=[[NOW2, NOW], [NOW2, None]]),
             ("card.intervals", "bad_value")),
            (doing, lambda s: s["cards"]["c01"].update(intervals=[[NOW, NOW2], [NOW, None]]),
             ("card.intervals", "bad_value")),
            (doing, lambda s: s["sprints"][0]["committed"].append("c09"), ("sprint.committed", "bad_value")),
            (doing, lambda s: s["sprints"][0]["added"].append("c09"), ("sprint.added", "bad_value")),
            (doing, lambda s: s["sprints"][0]["dropped"].append("c09"), ("sprint.dropped", "bad_value")),
            (doing, lambda s: s["sprints"][0].update(budget_tokens=None), ("sprint.budget_tokens", "bad_value")),
            (done, lambda s: (sprint_closed(s), s["sprints"][0].update(budget_tokens=None)),
             ("sprint.budget_tokens", "bad_value")),
            (doing, second_sprint, ("sprints", "bad_value")),
        ]
        for source, mutate, expected in cases:
            state = pr.clone(source)
            mutate(state)
            self.assertIn(expected, sp.validate_state(state), expected)
        # un sprint planning puede no tener presupuesto; un sprint cerrado antes del vivo es valido
        planning, _ = planned_state()
        planning = sp.next_state(planning, "add", key="c01")
        self.assertIsNone(planning["sprints"][0]["budget_tokens"])
        self.assertEqual(sp.validate_state(planning), [])

    def test_a_card_with_a_closed_sprint_before_the_live_one_is_valid(self):
        base, deps = open_state(("c01",))
        done = sp.next_state(sp.next_state(move_doing(base, "c01", deps), "move", key="c01", to="done", now=NOW2,
                                           deps=deps), "close", now="2026-12-12T10:00:00Z")
        nxt = sp.next_state(done, "add", key="c02")
        self.assertEqual([s["n"] for s in nxt["sprints"]], [1, 2])
        self.assertEqual(sp.validate_state(nxt), [])

    def test_a_hand_made_bad_state_never_raises_keyerror(self):
        base, deps = open_state(("c01",))
        broken = pr.clone(base)
        broken["sprints"][0]["committed"].append("c09")
        for action, kw in (("start", dict(now=NOW, estimates={"c09": 2}, deps=deps)), ("add", dict(key="c02")),
                           ("close", dict(now=NOW2)), ("drop", dict(key="c01")),
                           ("move", dict(key="c01", to="doing", now=NOW, deps=deps, budget_exhausted=False,
                                         cap_expired=False))):
            self.assertEqual(self.refuse("invalid_state", broken, action, **kw).reason, "invalid_state")
        planning, _ = planned_state()
        planning = sp.next_state(planning, "set_budget", value=5)
        planning = sp.next_state(planning, "add", key="c01")
        planning["sprints"][0]["committed"].append("c09")
        self.refuse("invalid_state", planning, "start", now=NOW, estimates={"c01": 2, "c09": 2}, deps={"c01": ()})

    # S5
    def test_cancel_from_todo_follows_the_sprint_state(self):
        base, deps = open_state(("c01", "c02", "c03"))
        out = sp.next_state(base, "cancel", key="c03", deps=deps)
        sprint = out["sprints"][0]
        self.assertEqual((sprint["committed"], sprint["added"], sprint["dropped"]),
                         (["c01", "c02", "c03"], [], ["c03"]))
        self.assertEqual(out["cards"]["c03"]["state"], "cancelled")
        self.assertEqual(sp.validate_state(out), [])
        # una tarjeta agregada despues del compromiso: sale de added y queda en dropped
        base, deps = open_state(("c01",))
        added = sp.next_state(base, "add", key="c03", estimates={"c03": 3})
        out = sp.next_state(added, "cancel", key="c03", deps=deps)
        sprint = out["sprints"][0]
        self.assertEqual((sprint["committed"], sprint["added"], sprint["dropped"]), (["c01"], [], ["c03"]))
        self.assertIsNone(out["cards"]["c03"]["points"])
        self.assertEqual(sp.validate_state(out), [])
        # en planning sale de committed y no se anota nada mas
        state, deps = planned_state()
        planning = sp.next_state(sp.next_state(state, "add", key="c03"), "cancel", key="c03", deps=deps)
        self.assertEqual((planning["sprints"][0]["committed"], planning["sprints"][0]["dropped"]), ([], []))
        # una tarjeta del backlog no toca las listas del sprint vivo
        base, deps = open_state(("c01",))
        out = sp.next_state(base, "cancel", key="c03", deps=deps)
        sprint = out["sprints"][0]
        self.assertEqual((sprint["committed"], sprint["added"], sprint["dropped"]), (["c01"], [], []))

    # S7
    def test_drop_in_an_open_sprint_always_notes_dropped(self):
        base, deps = open_state(("c01",))
        added = sp.next_state(base, "add", key="c03", estimates={"c03": 3})
        out = sp.next_state(added, "drop", key="c03")
        sprint = out["sprints"][0]
        self.assertEqual((sprint["added"], sprint["dropped"]), ([], ["c03"]))
        self.assertEqual(sp.validate_state(out), [])
        # volver a agregarla y soltarla otra vez no repite la clave
        again = sp.next_state(sp.next_state(out, "add", key="c03", estimates={"c03": 3}), "drop", key="c03")
        self.assertEqual(again["sprints"][0]["dropped"], ["c03"])
        self.assertEqual(sp.validate_state(again), [])

    # S6 y L6
    def test_tabs_are_allowed_in_the_body_only(self):
        self.assertFalse(sp.has_hidden_chars("a\tb\nc"))
        for bad in ("a\x0bb", "a\rb", "a\x00b", chr(0x202E), chr(0x200B), chr(0x2028)):
            self.assertTrue(sp.has_hidden_chars(bad), repr(bad))
        body = ["## Description", "a\tb", "", "## Acceptance criteria", "- [ ] c\td"]
        card = sp.parse_card(pr.card_text(body=body), "c07-login-form.md")
        self.assertEqual(card["description"], "a\tb")
        self.assertEqual(card["criteria"], ((False, "c\td"),))
        exc = card_error(pr.card_text(title="a\tb"))
        self.assertEqual(exc.reason, "hidden_char")
        with self.assertRaises(sp.ProductError) as cm:
            sp.parse_prd(pr.prd_text(name="De\tmo"))
        self.assertEqual(cm.exception.reason, "hidden_char")
        prd = pr.prd_text().replace("## 1. Goal\n", "## 1. Goal\nsome\ttext\n")
        self.assertEqual(sp.parse_prd(prd)["name"], "Demo")

    def test_hidden_character_tables_match_sl_cli(self):
        cli = os.path.join(ROOT, "tools", "sl_cli.py")
        cats = module_constant(MODULE_PATH, "_HIDDEN_CATEGORIES")
        self.assertEqual(cats, module_constant(cli, "_ESCAPED_CATEGORIES"))
        mine = module_constant(MODULE_PATH, "_INVISIBLE_MARKS")
        theirs = module_constant(cli, "_INVISIBLE_MARKS")
        self.assertTrue(theirs <= mine)
        # los siete invisibles que sl_cli todavia no cubre (se anota en el reporte; sl_cli no se toca)
        self.assertEqual(mine - theirs, frozenset([0x115F, 0x1160, 0x3164, 0xFFA0, 0x2800, 0x17B4, 0x17B5]))
        for code in sorted(mine):
            self.assertTrue(sp.has_hidden_chars("a" + chr(code) + "b"), hex(code))

    # S8
    def test_measure_doubtful_is_a_count(self):
        base = dict(input_tokens=1, output_tokens=2, cache_creation_tokens=3, cache_read_tokens=4, requests=5,
                    calls=6, agent_seconds=7, wall_seconds=8)
        for good in (0, 3, 10 ** 13):
            state = pr.state_dict()
            state["cards"]["c07"]["measure"] = dict(base, doubtful=good)
            self.assertEqual(sp.validate_state(state), [], good)
        for bad in (True, False, -1, "1", 1.0, None, 10 ** 13 + 1):
            state = pr.state_dict()
            state["cards"]["c07"]["measure"] = dict(base, doubtful=bad)
            self.assertTrue(sp.validate_state(state), bad)

    # S9 y L4
    def test_errors_are_raised_outside_any_except(self):
        good = sp.serialize_state(pr.state_dict())
        texts = ["{", "", good.replace('"schema": 1', '"schema": NaN'), good.replace('"schema": 1', '"schema": 1, "schema": 1'),
                 "[]", good.replace('"schema": 1', '"schema": 1e999'), "[" * 100000]
        for text in texts:
            with self.assertRaises(sp.ProductError) as cm:
                sp.parse_state(text)
            self.assertIsNone(cm.exception.__context__, text[:20])
        sur = chr(0xD800)
        calls = [(sp.parse_state, (sur,)), (sp.canonical_sha256, (sur,)), (sp.parse_prd, (sur,)),
                 (sp.parse_card, (pr.card_text().replace("Let", sur), "c07-login-form.md")),
                 (sp.parse_prd, (pr.prd_text(name="x" + sur),))]
        for fn, args in calls:
            with self.assertRaises(sp.ProductError) as cm:
                fn(*args)
            self.assertIsNone(cm.exception.__context__, fn.__name__)
            self.assertNotIn(sur, err_text(cm.exception))

    # S10
    def test_slug_repeated_lists_each_pair(self):
        state, deps = planned_state()
        cards = [card_of(id="c09", slug="card-1", dependencies="-"), card_of(id="c10", slug="card-3", dependencies="-"),
                 card_of(id="c11", slug="dup", dependencies="-"), card_of(id="c12", slug="dup", dependencies="-"),
                 card_of(id="c13", slug="fine", dependencies="-")]
        exc = self.refuse("slug_repeated", state, "admit", cards=cards, deps=deps, prd_sha256="a" * 64)
        self.assertEqual(exc.problems, (("c09", "c01"), ("c10", "c03"), ("c12", "c11")))
        for pair in exc.problems:
            self.assertTrue(all(sp.valid_key(k) for k in pair))
        self.assertNotIn(pr.HOSTILE, err_text(exc))

    # S11 y L5
    def test_requirement_ids_are_compared_by_number(self):
        for kw in (dict(fr=("FR-01", "FR-001")), dict(fr=("FR-0001", "FR-01")), dict(nfr=("NFR-02", "NFR-002")),
                   dict(ac=("AC-03", "AC-0003"))):
            with self.assertRaises(sp.ProductError) as cm:
                sp.parse_prd(pr.prd_text(**kw))
            self.assertEqual(cm.exception.reason, "prd_items", kw)
        prd = sp.parse_prd(pr.prd_text(fr=("FR-01", "FR-002", "FR-0003")))
        self.assertEqual(prd["fr"], ("FR-01", "FR-002", "FR-0003"))
        big = tuple("FR-%04d" % n for n in range(1, 4000))
        self.assertEqual(len(sp.parse_prd(pr.prd_text(fr=big))["fr"]), 3999)

    def test_a_card_needs_at_least_one_open_criterion(self):
        only_done = ["## Description", "d", "", "## Acceptance criteria", "- [x] done"]
        self.assertEqual(card_error(pr.card_text(body=only_done)).reason, "no_criteria")
        both = ["## Description", "d", "", "## Acceptance criteria", "- [x] done", "- [ ] open"]
        self.assertIsNone(card_error(pr.card_text(body=both)))

    # S12 y L2
    def test_reserved_branch_names(self):
        for bad in ("orig_head", "fetch_head", "merge_head", "cherry_pick_head", "auto_merge", "stash", "con", "prn",
                    "aux", "nul", "com1", "com9", "lpt1", "lpt9", "feat/con", "feat/aux", "a/orig_head", "feat/stash",
                    "a/b/nul", "head", "card", "card/x", "com0", "lpt0"):
            self.assertFalse(sp.valid_integration_branch(bad), bad)
        for good in ("com10", "lpt10", "console", "stasher", "head1", "feat/head", "heads", "a/heads", "auto-merge"):
            self.assertTrue(sp.valid_integration_branch(good), good)

    # S13 y L7
    def test_the_size_is_checked_before_encoding(self):
        sur = chr(0xD800)
        for fn, args, limit in ((sp.parse_card, ("c07-login-form.md",), sp.CARD_MAX_BYTES),
                                (sp.parse_prd, (), sp.PRD_MAX_BYTES)):
            with self.assertRaises(sp.ProductError) as cm:
                fn(sur * (limit + 1), *args)
            self.assertEqual(cm.exception.reason, "too_big")
            with self.assertRaises(sp.ProductError) as cm:
                fn(sur, *args)
            self.assertEqual(cm.exception.reason, "hidden_char")

    # S16
    def test_a_valid_state_over_the_limit_is_too_big(self):
        import datetime
        base = datetime.datetime(2026, 1, 1)
        stamp = "%Y-%m-%dT%H:%M:%SZ"
        pairs = [[(base + datetime.timedelta(seconds=2 * i)).strftime(stamp),
                  (base + datetime.timedelta(seconds=2 * i + 1)).strftime(stamp)] for i in range(22000)]
        state = pr.state_dict()
        state["cards"]["c07"]["intervals"] = pairs
        self.assertEqual(sp.validate_state(state), [])
        with self.assertRaises(sp.ProductError) as cm:
            sp.serialize_state(state)
        self.assertEqual(cm.exception.reason, "too_big")


class C1SecondRound(unittest.TestCase):
    """Segunda tanda de correcciones de T1: cada caso falla SOLO por la regla que prueba."""

    def refuse(self, reason, *args, **kw):
        with self.assertRaises(sp.ProductError) as cm:
            sp.next_state(*args, **kw)
        self.assertEqual(cm.exception.reason, reason)
        return cm.exception

    def only(self, state, expected):
        self.assertEqual(sp.validate_state(state), expected)

    @staticmethod
    def sprint(**over):
        base = {"n": 1, "state": "planning", "started": None, "closed": None, "committed": [], "added": [],
                "dropped": [], "points_committed": None, "points_done": None, "budget_tokens": None,
                "cap_days": None}
        base.update(over)
        return base

    def closed(self, n, started="2026-12-01T10:00:00Z", closed="2026-12-02T10:00:00Z"):
        return self.sprint(n=n, state="closed", started=started, closed=closed, points_committed=0, points_done=0,
                           budget_tokens=10)

    # A
    def test_a_dependency_on_a_cancelled_card_is_refused(self):
        state = pr.state_dict()
        state["cards"] = {}
        first = card_of(id="c01", slug="one", dependencies="-")
        state = sp.next_state(state, "admit", cards=[first], deps={}, prd_sha256="a" * 64)
        state = sp.next_state(state, "cancel", key="c01", deps={"c01": ()})
        self.assertEqual(state["cards"]["c01"]["state"], "cancelled")
        second = card_of(id="c02", slug="two", dependencies="c01")
        exc = self.refuse("dependency_cancelled", state, "admit", cards=[second], deps={"c01": ()},
                          prd_sha256="a" * 64)
        self.assertNotIn(pr.HOSTILE, err_text(exc))
        # una dependencia viva sigue valiendo y una desconocida sigue siendo desconocida
        live, deps = planned_state()
        sp.next_state(live, "admit", cards=[card_of(id="c09", slug="x9", dependencies="c02")], deps=deps,
                      prd_sha256="a" * 64)
        self.refuse("dependency_unknown", live, "admit", cards=[card_of(id="c09", slug="x9", dependencies="c50")],
                    deps=deps, prd_sha256="a" * 64)

    # B
    def test_closed_sprints_must_have_increasing_n(self):
        state = pr.state_dict()
        state["sprints"] = [self.closed(2), self.closed(1)]
        self.only(state, [("sprint.n", "bad_value")])
        state["sprints"] = [self.closed(1), self.closed(1)]
        self.only(state, [("sprint.n", "bad_value")])
        state["sprints"] = [self.closed(1), self.closed(2)]
        self.only(state, [])

    def test_closed_sprint_dates(self):
        state = pr.state_dict()
        state["sprints"] = [self.closed(1, started="2026-12-02T10:00:00Z", closed="2026-12-01T10:00:00Z")]
        self.only(state, [("sprint.dates", "bad_value")])
        state["sprints"] = [self.closed(1, closed=None)]
        self.only(state, [("sprint.dates", "bad_value")])
        state["sprints"] = [self.closed(1, started=None)]
        self.only(state, [("sprint.dates", "bad_value")])
        state["sprints"] = [self.closed(1, started="2026-12-01T10:00:00Z", closed="2026-12-01T10:00:00Z")]
        self.only(state, [])

    def test_doing_needs_an_open_sprint(self):
        state = pr.state_dict()
        state["sprints"] = [self.sprint(committed=["c07"])]
        state["cards"]["c07"].update(state="todo", sprint=1)
        self.only(state, [])
        state["cards"]["c07"].update(state="doing", id="s1-c07-login-form", intervals=[[NOW, None]])
        self.only(state, [("card.state", "bad_value")])
        state["sprints"] = [self.sprint(state="open", started=NOW, committed=["c07"], budget_tokens=5)]
        self.only(state, [])

    def test_a_repeated_slug_in_a_hand_made_state(self):
        state = pr.state_dict()
        state["cards"]["c08"] = dict(state["cards"]["c07"])
        self.only(state, [("card.slug", "slug_repeated")])
        state["cards"]["c08"]["slug"] = "other"
        self.only(state, [])
        text = sp.serialize_state(state).replace('"slug": "other"', '"slug": "login-form"')
        with self.assertRaises(sp.ProductError) as cm:
            sp.parse_state(text)
        self.assertEqual(cm.exception.reason, "invalid_state")
        self.assertIn(("card.slug", "slug_repeated"), cm.exception.problems)

    def test_set_days_and_set_budget_reach_the_live_sprint(self):
        state, _ = planned_state()
        state = sp.next_state(state, "add", key="c01")
        out = sp.next_state(state, "set_days", value=5)
        self.assertEqual((out["config"]["cap_days"], out["sprints"][0]["cap_days"]), (5, 5))
        out = sp.next_state(out, "set_days", value=None)
        self.assertEqual((out["config"]["cap_days"], out["sprints"][0]["cap_days"]), (None, None))
        out = sp.next_state(state, "set_budget", value=77)
        self.assertEqual((out["config"]["budget_tokens"], out["sprints"][0]["budget_tokens"]), (77, 77))

    # C
    def test_a_closed_sprint_cannot_close_before_it_started(self):
        # cubierto con exactitud en test_closed_sprint_dates; aqui, el cierre por la orden
        base, deps = open_state(("c01",))
        self.refuse("bad_timestamp", base, "close", now="2026-12-10T14:59:59Z")
        self.assertEqual(sp.next_state(base, "close", now=NOW)["sprints"][0]["closed"], NOW)

    def test_move_and_close_refuse_a_time_before_the_last_recorded_one(self):
        base, deps = open_state(("c01", "c02"))
        before_start = "2026-12-10T14:00:00Z"
        self.refuse("bad_timestamp", base, "move", key="c01", to="doing", now=before_start, deps=deps,
                    budget_exhausted=False, cap_expired=False)
        doing = move_doing(base, "c01", deps, now=NOW2)
        # c01 empezo a NOW2: ni mover ni cerrar antes de ese instante
        self.refuse("bad_timestamp", doing, "move", key="c01", to="done", now=NOW, deps=deps)
        self.refuse("bad_timestamp", doing, "move", key="c01", to="todo", now=NOW, deps=deps)
        self.refuse("bad_timestamp", doing, "close", now=NOW)
        done = sp.next_state(doing, "move", key="c01", to="done", now=NOW2, deps=deps)
        # un instante igual al ultimo vale
        out = move_doing(done, "c02", deps, now=NOW2)
        self.assertEqual(out["cards"]["c02"]["intervals"], [[NOW2, None]])
        self.refuse("bad_timestamp", out, "close", now="2026-12-10T15:30:00Z")
        closed = sp.next_state(out, "close", now=NOW2)
        self.assertEqual(sp.validate_state(closed), [])
        # tras cerrar, el cierre cuenta como ultimo instante
        nxt = sp.next_state(closed, "add", key="c02")
        nxt = sp.next_state(sp.next_state(nxt, "set_budget", value=9), "set_branch", value="main")
        started = sp.next_state(nxt, "start", now="2026-12-11T10:00:00Z", estimates={"c02": 2}, deps=deps)
        self.refuse("bad_timestamp", started, "move", key="c02", to="doing", now=NOW2, deps=deps,
                    budget_exhausted=False, cap_expired=False)

    # D
    def test_release_cross_references(self):
        state = pr.state_dict()
        state["releases"] = [{"version": "1.0.0", "date": "2026-12-10", "cards": ["c99"]}]
        state["version"] = "1.0.0"
        self.only(state, [("release.cards", "bad_value")])
        state = pr.state_dict()
        state["cards"]["c07"]["release"] = "1.0.0"
        self.only(state, [("card.release", "bad_value")])
        state["releases"] = [{"version": "1.0.0", "date": "2026-12-10", "cards": ["c07"]}]
        state["version"] = "1.0.0"
        self.only(state, [])
        state["version"] = "0.9.9"
        self.only(state, [("version", "bad_version")])
        state["version"] = "1.0.1"
        self.only(state, [])
        state["releases"].append({"version": "2.0.0", "date": "2026-12-11", "cards": []})
        self.only(state, [("version", "bad_version")])
        state["version"] = "10.0.0"
        self.only(state, [])

    def test_a_release_init_state_is_valid(self):
        state = {"schema": 1, "version": "1.0.0", "prd": None,
                 "config": {"budget_tokens": None, "cap_days": None, "integration_branch": "main"},
                 "cards": {}, "sprints": [], "releases": []}
        self.assertEqual(sp.validate_state(state), [])
        self.assertEqual(sp.parse_state(sp.serialize_state(state)), state)

    # E
    def test_card_markdown_headings_are_refused(self):
        for line in ("## Other", " ## Other", "   ## Other", "### x", "# x", "#", "###### x", "## Description",
                     "#\tx", "  #"):
            for where in ("description", "criteria"):
                if where == "description":
                    body = ["## Description", "text", line, "", "## Acceptance criteria", "- [ ] a"]
                else:
                    body = ["## Description", "text", "", "## Acceptance criteria", "- [ ] a", line]
                self.assertEqual(card_error(pr.card_text(body=body)).reason, "sections", (line, where))
        for line in ("    ## code", "#tag", "####### seven", "a # b", "x ## y"):
            body = ["## Description", "text", line, "", "## Acceptance criteria", "- [ ] a"]
            self.assertIsNone(card_error(pr.card_text(body=body)), line)

    def test_prd_markdown_headings_and_list_forms(self):
        good = pr.prd_text()
        for line in ("# Other", " ## Other", "   ## 3. Functional requirements", "### x", "#", "# PRD: Again"):
            self.assertEqual(self.prd_reason(good.replace("## 5. Scope\n", "## 5. Scope\n" + line + "\n")),
                             "prd_headings", line)
        for line in ("    ## code", "#tag", "####### seven"):
            sp.parse_prd(good.replace("## 5. Scope\n", "## 5. Scope\n" + line + "\n"))
        for heading in ("## 3. Functional requirements", "## 4. Non-functional requirements",
                        "## 9. Acceptance criteria"):
            for line in ("* FR-09: x", "+ FR-09: x", " - FR-09: x", "   - FR-09: x", "1. text", "2) text",
                         "123456789. text", "-\tFR-09: x", "*\tx", "+ x"):
                text = good.replace(heading + "\n", heading + "\n" + line + "\n")
                self.assertEqual(self.prd_reason(text), "prd_items", (heading, line))
            for line in ("-FR-09: x", "----", "    - code", "1234567890. text", "text", "*bold*"):
                text = good.replace(heading + "\n", heading + "\n" + line + "\n")
                sp.parse_prd(text)
        # fuera de las secciones de requisitos, las vinetas siguen libres
        sp.parse_prd(good.replace("## 5. Scope\n", "## 5. Scope\n* a\n1. b\n- c\n"))

    @staticmethod
    def prd_reason(text):
        try:
            sp.parse_prd(text)
        except sp.ProductError as exc:
            return exc.reason
        return None

    # F
    def test_helpers_refuse_unexpected_types_with_bad_value(self):
        def reason(fn, *args):
            try:
                fn(*args)
            except sp.ProductError as exc:
                return exc.reason
            return "no-error"

        good = {"cards": {"c01": {"state": "todo"}}}
        after = {"cards": {"c01": {"state": "backlog"}}}
        self.assertEqual(sp.carried_over(good, after), ["c01"])
        for bad in (None, 5, [], "x", {}, {"cards": None}, {"cards": []}, {"cards": {"c01": 5}},
                    {"cards": {"c01": {}}}):
            self.assertEqual(reason(sp.carried_over, bad, after), "bad_value", bad)
            self.assertEqual(reason(sp.carried_over, good, bad), "bad_value", bad)
        self.assertEqual(sp.carried_over({"cards": {}}, {"cards": {}}), [])
        # una tarjeta que ya no esta en `after` no es un error
        self.assertEqual(sp.carried_over(good, {"cards": {}}), [])
        for bad in (None, 5, "c01", b"c01", {"c01": 1}.items, object()):
            self.assertEqual(reason(sp.next_key, bad), "bad_value", bad)
        for bad in ([5], [None], [["c01"]], [b"c01"]):
            self.assertEqual(reason(sp.next_key, bad), "bad_value", bad)
        self.assertEqual(sp.next_key(("c01",)), "c02")
        self.assertEqual(sp.next_key({"c01", "c04"}), "c05")
        self.assertEqual(sp.next_key({"c03": 1}.keys()), "c04")
        for bad in (None, [], 5, "x", {"c01": 5}, {"c01": None}, {"c01": "c02"}, {"c01": [5]}, {"c01": [["c02"]]},
                    {5: ()}, {"c01": {"c02": 1}}):
            self.assertEqual(reason(sp.has_cycle, bad), "bad_value", bad)
        self.assertFalse(sp.has_cycle({"c01": ["c02"], "c02": ()}))
        self.assertFalse(sp.has_cycle({"c01": {"c02"}}))
        self.assertTrue(sp.has_cycle({"c01": ("c01",)}))

    # G
    def test_parse_state_rethrows_a_fresh_error_without_the_parser_frames(self):
        good = sp.serialize_state(pr.state_dict())
        for text in (good.replace('"schema": 1', '"schema": 1, "schema": 1'), good.replace('"schema": 1', '"schema": NaN'),
                     "{"):
            caught = None
            try:
                sp.parse_state(text)
            except sp.ProductError as exc:
                caught = exc
            frames = []
            tb = caught.__traceback__
            while tb is not None:
                frames.append(tb.tb_frame.f_code.co_name)
                tb = tb.tb_next
            self.assertEqual(frames[-1], "parse_state", text[:20])
            self.assertLessEqual(set(frames), {"parse_state", "test_parse_state_rethrows_a_fresh_error_without_the_parser_frames"})
            self.assertIsNone(caught.__context__)
            self.assertIsNone(caught.__cause__)

    # H
    def test_khmer_inherent_vowels_are_hidden(self):
        for code in (0x17B4, 0x17B5):
            self.assertTrue(sp.has_hidden_chars("a" + chr(code) + "b"), hex(code))
            self.assertIn(code, sp._INVISIBLE_MARKS)

    # I
    def test_the_static_verifier_refuses_loader_tricks(self):
        with open(MODULE_PATH, encoding="utf-8") as handle:
            base = handle.read()
        for extra in ("x = __loader__\n", "x = __spec__\n", "import json\njson.__loader__\n",
                      "import json\njson.__spec__.loader\n", "import json\njson.x.get_data('f')\n",
                      "import json\njson.x.exec_module(1)\n", "import json\njson.x.load_module('a')\n"):
            self.assertTrue(io_problems(base + "\n" + extra), extra)

    # J
    def test_more_reserved_and_hash_like_branches(self):
        for bad in ("com0", "lpt0", "feat/com0", "a/lpt0", "a" * 40, "0" * 64, "deadbeef" * 5, "f" * 64,
                    "0123456789abcdef" * 4):
            self.assertFalse(sp.valid_integration_branch(bad), bad)
        for good in ("com10", "lpt10", "a" * 39, "a" * 41, "a" * 63, "g" * 40, "a" * 39 + "g", "feat/" + "a" * 40,
                     "release-1"):
            self.assertTrue(sp.valid_integration_branch(good), good)

    # K
    def test_the_docstrings_state_the_contract(self):
        self.assertIn("slug_repeated", sp.ProductError.__doc__)
        self.assertIn("tarjeta de archivo invalido", sp.next_state.__doc__)


# --- verificador estatico: sin E/S ni procesos (defensa en profundidad; se esquiva) ---

ALLOWED_IMPORTS = {"re", "json", "hashlib", "copy", "datetime", "unicodedata"}
FORBIDDEN_CALLS = {"open", "exec", "eval", "compile", "__import__", "input", "breakpoint", "getattr", "setattr",
                   "globals", "vars"}
FORBIDDEN_ATTRS = {"open", "read_text", "read_bytes", "write_text", "write_bytes", "system", "popen", "Popen",
                   "check_call", "check_output", "unlink", "mkdir", "rename", "scandir", "listdir", "walk",
                   "lstat", "fdopen", "urlopen", "builtins", "__builtins__", "__import__", "sys", "os", "codecs",
                   "__dict__", "__globals__", "__subclasses__", "modules", "run", "__loader__", "__spec__", "get_data",
                   "exec_module", "load_module"}


def io_problems(source):
    problems = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.split(".")[0] not in ALLOWED_IMPORTS:
                    problems.append("import %s" % alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.level or (node.module or "").split(".")[0] not in ALLOWED_IMPORTS:
                problems.append("from %s" % node.module)
        elif isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name) and node.func.id in FORBIDDEN_CALLS:
                problems.append("call %s" % node.func.id)
        elif isinstance(node, ast.Attribute) and node.attr in FORBIDDEN_ATTRS:
            problems.append("attr %s" % node.attr)
        elif isinstance(node, ast.Name) and node.id in ("subprocess", "os", "sys", "io", "pathlib", "shutil",
                                                         "__builtins__", "__loader__", "__spec__"):
            problems.append("name %s" % node.id)
    return problems


AUDIT_SCRIPT = r"""
import json
import sys

here, tools = sys.argv[1], sys.argv[2]
sys.path.insert(0, here)
sys.path.insert(0, tools)
import product_ref as pr
import sl_product as sp

EVENTS = []
ARMED = [False]
WATCH = ("open", "os.", "subprocess.", "socket.", "shutil.", "ctypes.", "winreg.", "msvcrt.", "import", "_winapi.",
         "exec", "compile")


def hook(name, args):
    if ARMED[0] and name.startswith(WATCH):
        EVENTS.append(name)


sys.addaudithook(hook)
T1 = "2026-12-10T15:00:00Z"
T2 = "2026-12-10T16:00:00Z"
T3 = "2026-12-11T16:00:00Z"
SHA = "a" * 64


def attempt(fn, *a, **k):
    try:
        return fn(*a, **k)
    except sp.ProductError:
        return None


def corpus():
    texts = ["", "a", "a\tb", "x" + chr(0x202E), chr(0xD800), "e" + chr(233), "c07", "s1-c01-a", "main", "con"]
    for text in texts:
        sp.has_hidden_chars(text)
        attempt(sp.canonical_sha256, text)
        for f in (sp.valid_key, sp.valid_slug, sp.valid_id, sp.valid_integration_branch):
            f(text)
        attempt(sp.branch_name, text)
        attempt(sp.parse_card, text, "c07-login-form.md")
        attempt(sp.parse_prd, text)
        attempt(sp.parse_state, text)
    for card_text in (pr.card_text(), pr.card_text(estimate="4"),
                      pr.card_text(body=["## Description", "d\tx", "", "## Acceptance criteria", "- [ ] a"])):
        attempt(sp.parse_card, card_text, "c07-login-form.md")
        attempt(sp.parse_card, card_text, None)
    attempt(sp.parse_prd, pr.prd_text())
    attempt(sp.parse_prd, pr.prd_text(fr=()))
    attempt(sp.validate_state, pr.state_dict())
    attempt(sp.validate_state, None)
    state = pr.state_dict()
    sp.parse_state(sp.serialize_state(state))
    attempt(sp.serialize_state, {})
    attempt(sp.card_id, 1, "c07", "a")
    attempt(sp.card_id, 0, "x", "A")
    attempt(sp.next_key, ["c01"])
    attempt(sp.next_key, ["x"])
    sp.has_cycle({"c01": ("c02",), "c02": ("c01",)})
    card = sp.parse_card(pr.card_text(id="c01", slug="one", dependencies="-"), "c01-one.md")
    st = pr.state_dict()
    st["cards"] = {}
    st = sp.next_state(st, "admit", cards=[card], deps={}, prd_sha256=SHA)
    attempt(sp.next_state, st, "admit", cards=[], deps={}, prd_sha256=SHA)
    attempt(sp.next_state, st, "explode")
    st = sp.next_state(sp.next_state(st, "set_budget", value=10), "set_branch", value="main")
    st = sp.next_state(st, "set_days", value=3)
    st = sp.next_state(st, "add", key="c01")
    st = sp.next_state(st, "drop", key="c01")
    st = sp.next_state(st, "add", key="c01")
    started = sp.next_state(st, "start", now=T1, estimates={"c01": 1}, deps={"c01": ()})
    flags = dict(budget_exhausted=False, cap_expired=False)
    doing = sp.next_state(started, "move", key="c01", to="doing", now=T1, deps={"c01": ()}, **flags)
    attempt(sp.next_state, started, "move", key="c99", to="doing", now=T1, deps={"c01": ()}, **flags)
    done = sp.next_state(doing, "move", key="c01", to="done", now=T2, deps={"c01": ()}, **flags)
    sp.carried_over(doing, sp.next_state(doing, "close", now=T3))
    sp.next_state(done, "close", now=T3)
    attempt(sp.next_state, doing, "cancel", key="c01", deps={"c01": ()})


corpus()
ARMED[0] = True
corpus()
ARMED[0] = False
mark = len(EVENTS)
ARMED[0] = True
import os
os.listdir(here)
ARMED[0] = False
print(json.dumps({"events": EVENTS[:mark], "control": len(EVENTS) - mark}))
"""


class NoIO(unittest.TestCase):
    def test_the_module_has_no_io(self):
        with open(MODULE_PATH, encoding="utf-8") as handle:
            self.assertEqual(io_problems(handle.read()), [])

    def test_the_verifier_catches_mutants(self):
        with open(MODULE_PATH, encoding="utf-8") as handle:
            base = handle.read()
        self.assertEqual(io_problems(base), [])
        mutants = [
            "import subprocess\n", "from subprocess import run\n", "import os\n", "import pathlib\n",
            "import tempfile\n", "from os import path\n", "x = open('f')\n", "x = __import__('subprocess')\n",
            "import json\nx = json.open\nx()\n", "from pathlib import Path\nPath('f').read_text()\n",
            "import io\nio.open('f')\n", "import re\nre.os\nimport shutil\n", "eval('1')\n",
            "import json\njson.x.unlink('f')\n", "import socket\n", "from . import x\n",
            "import json\njson.builtins\n", "import json\njson.__builtins__\n", "x = __builtins__\n",
            "import json\njson.__import__('os')\n", "import json\njson.sys\n", "import json\njson.os\n",
            "import json\njson.codecs\n", "import json\njson.__dict__\n", "f.__globals__\n",
            "().__class__.__subclasses__()\n", "import json\njson.modules\n", "import json\njson.run\n",
        ]
        for extra in mutants:
            self.assertTrue(io_problems(base + "\n" + extra), extra)

    def test_the_module_is_ascii_without_cr_or_hidden_chars(self):
        with open(MODULE_PATH, "rb") as handle:
            data = handle.read()
        self.assertTrue(data.isascii())
        self.assertNotIn(b"\r", data)
        self.assertNotIn(b"\x00", data)

    def test_the_module_namespace_has_no_io_modules(self):
        # el espacio de nombres del modulo no trae modulos de E/S (el comportamiento lo mide la prueba de eventos del interprete)
        for name in ("subprocess", "os", "sys", "io", "pathlib", "shutil", "socket", "builtins"):
            self.assertNotIn(name, sp.__dict__)

    def test_public_functions_produce_no_io_events(self):
        proc = subprocess.run([sys.executable, "-I", "-B", "-c", AUDIT_SCRIPT, HERE, os.path.join(ROOT, "tools")],
                              capture_output=True, text=True, timeout=120)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["events"], [])
        # control: el gancho ve una E/S de verdad
        self.assertGreaterEqual(data["control"], 1)


if __name__ == "__main__":
    unittest.main()
