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
                             "points_done": None, "budget_tokens": 100, "cap_days": None,
                             "measured_tokens": None}]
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
                    "cap_days": None, "measured_tokens": None}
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
                                 "budget_tokens": 5, "cap_days": None, "measured_tokens": None})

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

    def test_a_card_needs_at_least_one_criterion_in_any_state(self):
        # decision del propietario (2026-12-11): al analizar basta AL MENOS UN criterio, abierto o marcado, en cualquier
        # estado; "al menos uno abierto" se exige al admitir (ver test_admit_needs_an_open_criterion)
        only_done = ["## Description", "d", "", "## Acceptance criteria", "- [x] done"]
        both = ["## Description", "d", "", "## Acceptance criteria", "- [x] done", "- [ ] open"]
        no_criteria = ["## Description", "d", "", "## Acceptance criteria"]
        for status in sp.STATUSES:
            self.assertIsNone(card_error(pr.card_text(status=status, body=only_done)), status)
            self.assertIsNone(card_error(pr.card_text(status=status, body=both)), status)
            self.assertEqual(card_error(pr.card_text(status=status, body=no_criteria)).reason, "no_criteria", status)

    def test_open_criteria_counts_the_unchecked_ones_without_echo(self):
        body = ["## Description", "d", "", "## Acceptance criteria", "- [x] a", "- [ ] b", "- [ ] c"]
        self.assertEqual(sp.parse_card(pr.card_text(body=body), "c07-login-form.md")["open_criteria"], 2)
        done = ["## Description", "d", "", "## Acceptance criteria", "- [x] a"]
        self.assertEqual(sp.parse_card(pr.card_text(body=done), "c07-login-form.md")["open_criteria"], 0)

    def test_admit_needs_an_open_criterion(self):
        state, deps = planned_state()
        done = ["## Description", "d", "", "## Acceptance criteria", "- [x] a"]
        card = card_of(id="c09", slug="x9", dependencies="-", body=done)
        exc = self.refuse("no_open_criteria", state, "admit", cards=[card], deps=deps, prd_sha256="a" * 64)
        self.assertNotIn(pr.HOSTILE, err_text(exc))
        ok = card_of(id="c09", slug="x9", dependencies="-")
        new = sp.next_state(state, "admit", cards=[ok], deps=deps, prd_sha256="a" * 64)
        self.assertEqual(new["cards"]["c09"]["state"], "backlog")
        # sin el dato, o con un tipo incorrecto: fallo cerrado
        for bad in (None, True, "1", -1):
            broken = dict(ok)
            if bad is None:
                del broken["open_criteria"]
            else:
                broken["open_criteria"] = bad
            self.refuse("bad_value", state, "admit", cards=[broken], deps=deps, prd_sha256="a" * 64)

    # S12 y L2
    def test_reserved_branch_names(self):
        for bad in ("orig_head", "fetch_head", "merge_head", "cherry_pick_head", "auto_merge", "stash", "con", "prn",
                    "aux", "nul", "com1", "com9", "lpt1", "lpt9", "feat/con", "feat/aux", "a/orig_head", "feat/stash",
                    "a/b/nul", "head", "card", "card/x", "com0", "lpt0"):
            self.assertFalse(sp.valid_integration_branch(bad), bad)
        for good in ("com10", "lpt10", "console", "stasher", "head1", "feat/head", "heads1", "a/heads", "auto-merge"):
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
                "cap_days": None, "measured_tokens": None}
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
        for good in ("com10", "lpt10", "a" * 6, "g" * 40, "a" * 39 + "g", "feat/" + "a" * 40, "release-1"):
            self.assertTrue(sp.valid_integration_branch(good), good)

    # Fase 13A, T5, correccion (L3 de la revision de seguridad): nombres que un cliente de control de versiones lee como otra cosa
    def test_ambiguous_integration_branches(self):
        for bad in ("refs", "heads", "tags", "remotes", "origin", "upstream", "refs/x", "heads/x", "tags/v1", "remotes/o/x",
                    "origin/main", "upstream/main", "a" * 7, "1234567", "deadbee", "a" * 39, "a" * 41, "a" * 63, "0" * 8):
            self.assertFalse(sp.valid_integration_branch(bad), bad)
        for good in ("a" * 6, "123456", "feat/refs", "a/origin", "heads1", "origin2/x", "feat/" + "a" * 40, "deadbeeg"):
            self.assertTrue(sp.valid_integration_branch(good), good)

    # K
    def test_the_docstrings_state_the_contract(self):
        self.assertIn("slug_repeated", sp.ProductError.__doc__)
        self.assertIn("tarjeta de archivo invalido", sp.next_state.__doc__)


# --- verificador estatico: sin E/S ni procesos (defensa en profundidad; se esquiva) ---

# Desde la T2 el modulo tiene una seccion de E/S (lista cerrada IO_FUNCTIONS). El nucleo puro (todo lo demas) sigue
# sin E/S y se comprueba con io_problems; la seccion de E/S se comprueba con io_section_problems.
EXPECTED_IMPORTS = ["collections", "copy", "datetime", "hashlib", "json", "ntpath", "os", "re", "sl_boardmap",
                    "sl_plannermap", "stat", "ui_config", "unicodedata"]
IO_FUNCTIONS = ("_root_text_ok", "_lstat_folder", "_open_for_read", "_read_regular", "_current_bytes", "_walk_folders",
                "_chain_unchanged", "read_area_file", "list_area", "_temporary_name", "_open_temporary",
                "_fill_temporary", "_close_fd", "_replace_file", "_publish_new", "_make_folder", "_unlink_temporary",
                "_ensure_folders", "_recheck", "write_area_file")
FORBIDDEN_CALLS = {"open", "exec", "eval", "compile", "__import__", "input", "breakpoint", "getattr", "setattr",
                   "globals", "vars"}
FORBIDDEN_ATTRS = {"open", "read_text", "read_bytes", "write_text", "write_bytes", "system", "popen", "Popen",
                   "check_call", "check_output", "unlink", "mkdir", "rename", "scandir", "listdir", "walk",
                   "lstat", "fdopen", "urlopen", "builtins", "__builtins__", "__import__", "sys", "os", "codecs",
                   "__dict__", "__globals__", "__subclasses__", "modules", "run", "__loader__", "__spec__", "get_data",
                   "exec_module", "load_module"}
PURE_FORBIDDEN_NAMES = ("subprocess", "os", "sys", "io", "pathlib", "shutil", "stat", "ui_config", "ntpath",
                        "__builtins__", "__loader__", "__spec__")


def _io_nodes(tree):
    return [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in IO_FUNCTIONS]


def io_problems(source):
    """Nucleo puro: todo salvo las funciones de IO_FUNCTIONS. Solo importa la lista cerrada, sin E/S ni procesos."""
    tree = ast.parse(source)
    problems = []
    imports = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            problems.append("from %s" % node.module)
    if sorted(imports) != EXPECTED_IMPORTS:
        problems.append("imports %s" % sorted(imports))
    skip = set()
    for func in _io_nodes(tree):
        skip.update(id(n) for n in ast.walk(func))
    for node in ast.walk(tree):
        if id(node) in skip:
            continue
        if isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name) and node.func.id in FORBIDDEN_CALLS:
                problems.append("call %s" % node.func.id)
        elif isinstance(node, ast.Attribute) and node.attr in FORBIDDEN_ATTRS:
            problems.append("attr %s" % node.attr)
        elif isinstance(node, ast.Name) and node.id in PURE_FORBIDDEN_NAMES:
            problems.append("name %s" % node.id)
        # el nucleo puro tampoco puede nombrar una funcion de E/S (ni como nombre ni como atributo)
        if isinstance(node, ast.Name) and node.id in IO_FUNCTIONS:
            problems.append("io function %s" % node.id)
        elif isinstance(node, ast.Attribute) and node.attr in IO_FUNCTIONS:
            problems.append("io function attr %s" % node.attr)
    return problems


OS_ALLOWED = {"lstat", "fstat", "open", "read", "write", "close", "fsync", "replace", "mkdir", "unlink", "urandom",
              "scandir", "path", "O_RDONLY", "O_WRONLY", "O_CREAT", "O_EXCL", "O_BINARY", "O_NOFOLLOW", "O_NONBLOCK",
              "fchmod", "rename", "link", "name"}
OS_PATH_ALLOWED = {"join", "isabs", "basename", "dirname"}
NTPATH_ALLOWED = {"splitdrive"}
IO_DANGEROUS_ATTRS = {"read_text", "read_bytes", "write_text", "write_bytes", "system", "popen", "Popen", "check_call",
                      "check_output", "fdopen", "urlopen", "builtins", "__builtins__", "__import__", "sys", "codecs",
                      "__dict__", "__globals__", "__subclasses__", "modules", "run", "__loader__", "__spec__",
                      "get_data", "exec_module", "load_module", "remove", "rmdir", "rename", "removedirs", "walk",
                      "listdir", "makedirs", "link", "symlink", "chmod", "truncate", "utime", "ftruncate", "rmtree",
                      "unlink", "mkdir", "replace", "scandir", "os"}
GUARDED_MODULES = ("os", "ui_config", "stat", "ntpath")
WRITE_FLAGS = {"O_WRONLY", "O_CREAT", "O_EXCL", "O_RDWR", "O_TRUNC", "O_APPEND"}
ONLY_IN = {"unlink": "_unlink_temporary", "mkdir": "_make_folder", "replace": "_replace_file",
           "write": "_fill_temporary", "fsync": "_fill_temporary", "scandir": "list_area", "rename": "_publish_new",
           "link": "_publish_new"}
ONCE = ("unlink", "mkdir", "replace", "rename", "link")
WRITER_HELPERS = ("_open_temporary", "_fill_temporary", "_replace_file", "_make_folder", "_unlink_temporary",
                  "_ensure_folders", "_publish_new", "_close_fd")


def _flag_expr_ok(node):
    """Una expresion de banderas de os.open: solo nombres os.O_* unidos con `|`."""
    if isinstance(node, ast.Attribute):
        return isinstance(node.value, ast.Name) and node.value.id == "os" and node.attr.startswith("O_")
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
        return _flag_expr_ok(node.left) and _flag_expr_ok(node.right)
    return False


def open_flag_problems(func):
    """El segundo argumento de cada os.open es un nombre cuyas asignaciones, todas, son solo os.O_* unidos con `|`."""
    problems = []
    for node in ast.walk(func):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "open"
                and isinstance(node.func.value, ast.Name) and node.func.value.id == "os"):
            if len(node.args) < 2 or not isinstance(node.args[1], ast.Name):
                problems.append("os.open sin banderas por nombre en %s" % func.name)
                continue
            name = node.args[1].id
            assigns = [n for n in ast.walk(func) if (isinstance(n, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == name for t in n.targets))
                or (isinstance(n, ast.AugAssign) and isinstance(n.target, ast.Name) and n.target.id == name)]
            if not assigns or not all(_flag_expr_ok(a.value) for a in assigns):
                problems.append("las banderas de os.open en %s no son solo os.O_*" % func.name)
    return problems


def io_section_problems(source):
    """Seccion de E/S: una sola funcion escribe (write_area_file), una sola llamada a os.unlink (y solo sobre un
    temporal propio), un solo os.mkdir y un solo os.replace; el resto es lectura."""
    tree = ast.parse(source)
    problems = []
    funcs = {n.name: n for n in _io_nodes(tree)}
    for name in IO_FUNCTIONS:
        if name not in funcs:
            problems.append("falta %s" % name)
    counts = {}
    for name, func in funcs.items():
        problems.extend(open_flag_problems(func))
        for node in ast.walk(func):
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                problems.append("import en %s" % name)
            elif isinstance(node, ast.Call):
                if isinstance(node.func, ast.Name):
                    if node.func.id in FORBIDDEN_CALLS:
                        problems.append("call %s en %s" % (node.func.id, name))
                    if (node.func.id in WRITER_HELPERS and name != "write_area_file"
                            and not (name == "_ensure_folders" and node.func.id == "_make_folder")):
                        problems.append("%s llamada desde %s" % (node.func.id, name))
            elif isinstance(node, ast.Attribute):
                base = node.value
                if isinstance(base, ast.Name) and base.id == "os":
                    if node.attr not in OS_ALLOWED and not node.attr.startswith("O_"):
                        problems.append("os.%s en %s" % (node.attr, name))
                    if node.attr.startswith("O_") and node.attr in WRITE_FLAGS and name != "_open_temporary":
                        problems.append("os.%s en %s" % (node.attr, name))
                    if node.attr in ONLY_IN:
                        counts[node.attr] = counts.get(node.attr, 0) + 1
                        if name != ONLY_IN[node.attr]:
                            problems.append("os.%s en %s" % (node.attr, name))
                    if node.attr == "open" and name not in ("_open_for_read", "_open_temporary"):
                        problems.append("os.open en %s" % name)
                elif isinstance(base, ast.Name) and base.id == "ntpath":
                    if node.attr not in NTPATH_ALLOWED:
                        problems.append("ntpath.%s en %s" % (node.attr, name))
                elif (isinstance(base, ast.Attribute) and base.attr == "path" and isinstance(base.value, ast.Name)
                      and base.value.id == "os"):
                    if node.attr not in OS_PATH_ALLOWED:
                        problems.append("os.path.%s en %s" % (node.attr, name))
                elif isinstance(base, ast.Name) and base.id == "stat":
                    if not node.attr.startswith("S_IS"):
                        problems.append("stat.%s en %s" % (node.attr, name))
                elif isinstance(base, ast.Name) and base.id == "ui_config":
                    if node.attr not in ("is_link", "same_identity", "strict_same_file"):
                        problems.append("ui_config.%s en %s" % (node.attr, name))
                elif node.attr in IO_DANGEROUS_ATTRS:
                    problems.append("attr %s en %s" % (node.attr, name))
    for name, func in funcs.items():
        # un nombre de modulo solo vale como base de un atributo (os.x, ui_config.x...) o como primer argumento de
        # hasattr: un alias (`x = os`) o pasarlo como valor esquivaria las listas de arriba
        bases = {id(n.value) for n in ast.walk(func) if isinstance(n, ast.Attribute)}
        probes = {id(n.args[0]) for n in ast.walk(func) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
                  and n.func.id == "hasattr" and n.args}
        for node in ast.walk(func):
            if (isinstance(node, ast.Name) and node.id in GUARDED_MODULES and id(node) not in bases
                    and id(node) not in probes):
                problems.append("nombre de modulo %s suelto en %s" % (node.id, name))
    for attr in ONCE:
        if counts.get(attr, 0) != 1:
            problems.append("os.%s debe aparecer una sola vez" % attr)
    for name in ("write_area_file",):
        called = [n.func.id for n in ast.walk(funcs[name]) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)] \
            if name in funcs else []
        for helper in ("_open_temporary", "_fill_temporary", "_replace_file", "_publish_new", "_unlink_temporary",
                       "_ensure_folders", "_close_fd"):
            if helper not in called:
                problems.append("write_area_file no usa %s" % helper)
    if "_unlink_temporary" in funcs and not any(
            isinstance(n, ast.Name) and n.id == "_OWN_TMP" for n in ast.walk(funcs["_unlink_temporary"])):
        problems.append("_unlink_temporary no comprueba el nombre del temporal")
    if "_open_temporary" in funcs:
        names = {n.attr for n in ast.walk(funcs["_open_temporary"]) if isinstance(n, ast.Attribute)}
        if not {"O_EXCL", "O_CREAT", "O_WRONLY"} <= names:
            problems.append("_open_temporary no abre con O_EXCL")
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
    for rel in ("product.json", "PRD.md", "cards/c07-login-form.md", "sprints/s1.md", "sprints/s0.md", "../x", "", None,
                "cards/x", "product.json\n", "board.json", "board-map.json", "board-map.json.bak", "Board.json"):
        attempt(sp.area_rel_kind, rel)
    card_file = pr.card_text()
    attempt(sp.mirror_card_text, card_file, "c07-login-form.md", 2, "In Progress", "card/s2-c07-login-form")
    attempt(sp.mirror_card_text, card_file, "c07-login-form.md", None, "Backlog", None)
    attempt(sp.mirror_card_text, card_file, "c07-login-form.md", 0, "nope", "main")
    attempt(sp.mirror_card_text, card_file, "other.md", 1, "To Do", None)
    attempt(sp.mirror_card_text, None, "c07-login-form.md", 1, "To Do", None)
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
        # con core.autocrlf el checkout deja CRLF: se normaliza antes de buscar un retorno de carro suelto
        self.assertNotIn(b"\r", data.replace(b"\r\n", b"\n"))
        self.assertNotIn(b"\x00", data)

    def test_the_module_namespace_has_no_io_modules(self):
        # el espacio de nombres del modulo no trae modulos de E/S (el comportamiento lo mide la prueba de eventos del interprete)
        # desde la T2 `os`, `stat` y `ui_config` viven en el modulo solo para la seccion de E/S (IO_FUNCTIONS)
        for name in ("subprocess", "sys", "io", "pathlib", "shutil", "socket", "builtins"):
            self.assertNotIn(name, sp.__dict__)

    def test_public_functions_produce_no_io_events(self):
        proc = subprocess.run([sys.executable, "-I", "-B", "-c", AUDIT_SCRIPT, HERE, os.path.join(ROOT, "tools")],
                              capture_output=True, text=True, timeout=120)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["events"], [])
        # control: el gancho ve una E/S de verdad
        self.assertGreaterEqual(data["control"], 1)


# --- T2: lectura y escritura del area docs/product/ (casos A6 y A7) ---

import hashlib  # noqa: E402
import re  # noqa: E402
import shutil  # noqa: E402
import tempfile  # noqa: E402
from unittest import mock  # noqa: E402

CARD_FILE = "c07-login-form.md"
CARD_REL = "cards/" + CARD_FILE
TMP_RE = re.compile(r"\.[A-Za-z0-9._-]+\.[0-9a-f]{16}\.tmp\Z")
E_ACUTE = chr(233)


def sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def make_junction(link, target):
    try:
        import _winapi
        _winapi.CreateJunction(target, link)
    except (ImportError, AttributeError, OSError):
        return False
    return True


class Proj(unittest.TestCase):
    """Proyecto temporal: `self.root` existe y esta vacio; `self.base` lo contiene."""

    def setUp(self):
        self.base = tempfile.mkdtemp(prefix="slprod-")
        self.addCleanup(shutil.rmtree, self.base, True)
        self.root = os.path.join(self.base, "proj")
        os.mkdir(self.root)

    def area(self, *parts):
        return os.path.join(self.root, "docs", "product", *parts)

    def make_area(self, *subs):
        for sub in subs or ("cards", "sprints"):
            os.makedirs(self.area(sub), exist_ok=True)
        os.makedirs(self.area(), exist_ok=True)

    def put(self, rel, data, binary=False):
        path = self.area(*rel.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as handle:
            handle.write(data if binary else data.encode("utf-8"))
        return path

    def snapshot(self):
        out = {}
        for folder, dirs, files in os.walk(self.base):
            for name in dirs:
                out[os.path.relpath(os.path.join(folder, name), self.base)] = None
            for name in files:
                path = os.path.join(folder, name)
                with open(path, "rb") as handle:
                    out[os.path.relpath(path, self.base)] = handle.read()
        return out

    def leftovers(self):
        found = []
        for _folder, _dirs, files in os.walk(self.base):
            found += [f for f in files if f.endswith(".tmp")]
        return found

    def fail_with(self, reason, fn, *args):
        with self.assertRaises(sp.ProductError) as cm:
            fn(*args)
        self.assertEqual(cm.exception.reason, reason)
        self.assertNotIn(self.base, str(cm.exception) + repr(cm.exception.problems))
        return cm.exception


class A6Mirror(unittest.TestCase):
    def test_only_the_three_mirror_lines_change(self):
        text = pr.card_text()
        combos = [(None, "Backlog", None), (2, "To Do", None), (2, "In Progress", "card/s2-c07-login-form"),
                  (3, "Done", "card/s3-c07-login-form"), (None, "Cancelled", None),
                  (999, "In Progress", "card/s999-c07-login-form")]
        old = text.split("\n")
        for sprint, status, branch in combos:
            new = sp.mirror_card_text(text, CARD_FILE, sprint, status, branch).split("\n")
            self.assertEqual(len(new), len(old))
            changed = [i for i in range(len(old)) if old[i] != new[i]]
            self.assertTrue(set(changed) <= {8, 9, 10}, changed)
            self.assertEqual(new[8], "sprint: " + ("-" if sprint is None else "s%d" % sprint))
            self.assertEqual(new[9], "status: " + status)
            self.assertEqual(new[10], "branch: " + (branch or "-"))

    def test_the_rest_is_kept_byte_for_byte(self):
        body = ["## Description", "Trailing space  ", "\tTabbed line", "caf" + E_ACUTE + " " + chr(0x2014) + " text",
                "", "", "## Acceptance criteria", "- [ ] one", "", "- [x] two"]
        text = pr.card_text(body=body)
        new = sp.mirror_card_text(text, CARD_FILE, 4, "To Do", None)
        self.assertEqual(new.split("\n", 11)[11], text.split("\n", 11)[11])
        self.assertEqual(new.split("\n", 8)[:8], text.split("\n", 8)[:8])
        self.assertTrue(new.endswith("\n"))
        self.assertEqual(new.encode("utf-8").split(b"\n", 11)[11], text.encode("utf-8").split(b"\n", 11)[11])

    def test_it_is_idempotent_and_reversible(self):
        text = pr.card_text()
        self.assertEqual(sp.mirror_card_text(text, CARD_FILE, None, "Backlog", None), text)
        there = sp.mirror_card_text(text, CARD_FILE, 2, "In Progress", "card/s2-c07-login-form")
        self.assertEqual(sp.mirror_card_text(there, CARD_FILE, None, "Backlog", None), text)

    def test_the_result_is_a_valid_card(self):
        new = sp.mirror_card_text(pr.card_text(), CARD_FILE, 2, "In Progress", "card/s2-c07-login-form")
        card = sp.parse_card(new, CARD_FILE)
        self.assertEqual((card["sprint"], card["status"], card["branch"]), (2, "In Progress",
                                                                           "card/s2-c07-login-form"))

    def test_bad_values_are_refused_with_a_closed_reason(self):
        text = pr.card_text()
        cases = [((0, "To Do", None), "bad_sprint"), ((1000, "To Do", None), "bad_sprint"),
                 ((True, "To Do", None), "bad_sprint"), (("s1", "To Do", None), "bad_sprint"),
                 ((1.0, "To Do", None), "bad_sprint"),
                 ((1, "todo", None), "bad_status"), ((1, None, None), "bad_status"),
                 ((1, "Q9Q9", None), "bad_status"), ((1, "To Do\nx: y", None), "bad_status"),
                 ((1, "In Progress", "card/s1-c08-login-form"), "bad_branch"),
                 ((1, "In Progress", "card/s1-c07-other"), "bad_branch"),
                 ((1, "In Progress", "main"), "bad_branch"), ((1, "In Progress", ""), "bad_branch"),
                 ((1, "In Progress", 5), "bad_branch"),
                 ((1, "In Progress", "card/s1-c07-login-form\nstatus: Done"), "bad_branch")]
        for (sprint, status, branch), reason in cases:
            with self.assertRaises(sp.ProductError) as cm:
                sp.mirror_card_text(text, CARD_FILE, sprint, status, branch)
            self.assertEqual(cm.exception.reason, reason, (sprint, status, branch))
            self.assertNotIn("Q9Q9", str(cm.exception))

    def test_an_invalid_original_or_a_wrong_name_is_refused(self):
        with self.assertRaises(sp.ProductError) as cm:
            sp.mirror_card_text(pr.card_text().replace("---\n", "", 1), CARD_FILE, 1, "To Do", None)
        self.assertEqual(cm.exception.reason, "frontmatter")
        with self.assertRaises(sp.ProductError) as cm:
            sp.mirror_card_text(pr.card_text(), "c08-login-form.md", 1, "To Do", None)
        self.assertEqual(cm.exception.reason, "name_mismatch")
        with self.assertRaises(sp.ProductError) as cm:
            sp.mirror_card_text(None, CARD_FILE, 1, "To Do", None)
        self.assertEqual(cm.exception.reason, "not_text")

    def test_a_done_card_with_all_criteria_checked_mirrors_fine(self):
        text = pr.card_text(status="Done", sprint="s2", body=["## Description", "d", "", "## Acceptance criteria",
                                                                "- [x] done"])
        self.assertEqual(sp.mirror_card_text(text, CARD_FILE, 2, "Done", None).count("- [x] done"), 1)

    def test_in_progress_to_done_and_done_to_todo_with_everything_checked(self):
        body = ["## Description", "d", "", "## Acceptance criteria", "- [x] one", "- [x] two"]
        doing = pr.card_text(status="In Progress", sprint="s2", branch="card/s2-c07-login-form", body=body)
        done = sp.mirror_card_text(doing, CARD_FILE, 2, "Done", "card/s2-c07-login-form")
        self.assertEqual(sp.parse_card(done, CARD_FILE)["status"], "Done")
        back = sp.mirror_card_text(done, CARD_FILE, 2, "To Do", None)
        card = sp.parse_card(back, CARD_FILE)
        self.assertEqual((card["status"], card["open_criteria"]), ("To Do", 0))
        for status in sp.STATUSES:
            self.assertEqual(sp.parse_card(sp.mirror_card_text(back, CARD_FILE, None, status, None),
                                           CARD_FILE)["status"], status)


class A7Read(Proj):
    def test_absent_file_and_absent_folders_are_none(self):
        self.assertIsNone(sp.read_area_file(self.root, "product.json"))
        self.make_area()
        self.assertIsNone(sp.read_area_file(self.root, CARD_REL))
        self.assertIsNone(sp.read_area_file(self.root, "PRD.md"))

    def test_reads_text_and_a_byte_etag(self):
        text = pr.card_text()
        self.put(CARD_REL, text)
        got = sp.read_area_file(self.root, CARD_REL)
        self.assertEqual((got.text, got.etag), (text, sha(text)))

    def test_crlf_and_bom_are_returned_as_they_are(self):
        raw = b"\xef\xbb\xbfline\r\nnext\r\n"
        self.put("PRD.md", raw, binary=True)
        got = sp.read_area_file(self.root, "PRD.md")
        self.assertEqual(got.text, chr(0xFEFF) + "line\r\nnext\r\n")
        self.assertEqual(got.etag, hashlib.sha256(raw).hexdigest())

    def test_the_cap_is_per_kind_and_applies_to_what_was_read(self):
        for rel, cap in ((CARD_REL, sp.CARD_MAX_BYTES), ("PRD.md", sp.PRD_MAX_BYTES),
                         ("product.json", sp.STATE_MAX_BYTES), ("sprints/s1.md", sp.SPRINT_MAX_BYTES)):
            self.put(rel, b"x" * cap, binary=True)
            self.assertEqual(len(sp.read_area_file(self.root, rel).text), cap)
            self.put(rel, b"x" * (cap + 1), binary=True)
            self.fail_with("too_big", sp.read_area_file, self.root, rel)

    def test_it_never_reads_more_than_the_cap_plus_one(self):
        self.put(CARD_REL, b"x" * (sp.CARD_MAX_BYTES * 3), binary=True)
        asked = []
        real = os.read

        def spy(fd, n):
            asked.append(n)
            return real(fd, n)

        with mock.patch.object(sp.os, "read", spy):
            self.fail_with("too_big", sp.read_area_file, self.root, CARD_REL)
        self.assertLessEqual(sum(asked), sp.CARD_MAX_BYTES + 1)

    def test_not_utf8_is_refused(self):
        self.put(CARD_REL, b"\xff\xfe\x00bad", binary=True)
        self.fail_with("io_not_utf8", sp.read_area_file, self.root, CARD_REL)

    def test_a_folder_with_the_name_of_the_file_is_not_a_file(self):
        os.makedirs(self.area(*CARD_REL.split("/")))
        self.fail_with("io_not_file", sp.read_area_file, self.root, CARD_REL)

    def test_two_hard_links_are_refused(self):
        path = self.put(CARD_REL, pr.card_text())
        try:
            os.link(path, os.path.join(self.base, "other"))
        except (OSError, NotImplementedError):
            self.skipTest("no hay enlaces duros")
        self.fail_with("io_hardlink", sp.read_area_file, self.root, CARD_REL)

    def test_a_file_symlink_is_refused(self):
        self.make_area()
        real = os.path.join(self.base, "real.md")
        with open(real, "w") as handle:
            handle.write("x")
        try:
            os.symlink(real, self.area("PRD.md"))
        except (OSError, NotImplementedError):
            self.skipTest("no se pueden crear enlaces simbolicos sin privilegio")
        self.fail_with("io_link", sp.read_area_file, self.root, "PRD.md")

    def test_a_folder_symlink_in_the_chain_is_refused(self):
        outside = os.path.join(self.base, "outside")
        os.makedirs(os.path.join(outside, "cards"))
        with open(os.path.join(outside, "cards", CARD_FILE), "w") as handle:
            handle.write(pr.card_text())
        for where in ("docs", "docs/product", "docs/product/cards"):
            shutil.rmtree(os.path.join(self.root, "docs"), True)
            self.make_area()
            link = os.path.join(self.root, *where.split("/"))
            shutil.rmtree(link)
            target = outside if where != "docs/product/cards" else os.path.join(outside, "cards")
            try:
                os.symlink(target, link, target_is_directory=True)
            except (OSError, NotImplementedError):
                self.skipTest("no se pueden crear enlaces simbolicos sin privilegio")
            self.fail_with("io_link", sp.read_area_file, self.root, CARD_REL)

    def test_a_junction_in_the_chain_is_refused(self):
        outside = os.path.join(self.base, "outside")
        os.makedirs(os.path.join(outside, "cards"))
        os.makedirs(os.path.join(self.root, "docs"))
        if not make_junction(os.path.join(self.root, "docs", "product"), outside):
            self.skipTest("no hay junctions")
        self.fail_with("io_link", sp.read_area_file, self.root, CARD_REL)

    def test_a_file_where_a_folder_should_be_is_refused(self):
        os.makedirs(os.path.join(self.root, "docs"))
        with open(os.path.join(self.root, "docs", "product"), "w") as handle:
            handle.write("x")
        self.fail_with("io_not_dir", sp.read_area_file, self.root, "product.json")

    def test_a_bad_root_is_refused(self):
        for bad in ("", "relative", os.path.join(self.base, "missing"), None, 5, self.root + "\0"):
            with self.assertRaises(sp.ProductError) as cm:
                sp.read_area_file(bad, "product.json")
            self.assertIn(cm.exception.reason, ("io_unreadable", "io_not_dir"), repr(bad))
        with open(os.path.join(self.base, "afile"), "w") as handle:
            handle.write("x")
        self.fail_with("io_not_dir", sp.read_area_file, os.path.join(self.base, "afile"), "product.json")

    def test_the_path_is_a_closed_list(self):
        for bad in ("", "../x", "product.json/", "cards/x.md", "cards/c07-Login.md", "sprints/s0.md",
                    "docs/product/product.json", "other.txt", CARD_REL + "\n", "cards\\" + CARD_FILE, "prd.md",
                    "PRD.MD", "cards/c00-x.md", "cards/c07-x.md/..", "/product.json", "sprints/s1000.md",
                    "cards/c07-" + "x" * 41 + ".md", None, 5, b"product.json", "product.json\0"):
            self.fail_with("io_bad_path", sp.read_area_file, self.root, bad)
        for good in ("product.json", "PRD.md", CARD_REL, "sprints/s1.md", "sprints/s999.md",
                     "cards/c2000-" + "x" * 40 + ".md"):
            self.assertIsNone(sp.read_area_file(self.root, good))

    def test_errors_do_not_chain_the_os_error(self):
        self.put(CARD_REL, b"\xff", binary=True)
        exc = self.fail_with("io_not_utf8", sp.read_area_file, self.root, CARD_REL)
        self.assertIsNone(exc.__context__)
        self.assertIsNone(exc.__cause__)

    def test_a_file_that_changes_identity_between_lstat_and_open_is_refused(self):
        self.put(CARD_REL, pr.card_text())
        real_open = os.open
        swapped = []

        def swap(path, flags, *rest):
            if not swapped and path.endswith(CARD_FILE):
                swapped.append(1)
                with open(path + ".other", "w") as handle:   # creado antes de borrar: otra identidad seguro
                    handle.write("other")
                os.replace(path + ".other", path)
            return real_open(path, flags, *rest)

        with mock.patch.object(sp.os, "open", swap):
            self.fail_with("io_changed", sp.read_area_file, self.root, CARD_REL)


class A7List(Proj):
    def test_absent_is_empty(self):
        self.assertEqual(sp.list_area(self.root, "cards"), ((), 0))
        self.make_area("sprints")
        self.assertEqual(sp.list_area(self.root, "cards"), ((), 0))

    def test_lists_closed_names_sorted_and_counts_the_rest(self):
        for name in ("c10-b.md", "c07-login-form.md", "c02-a.md"):
            self.put("cards/" + name, "x")
        for name in ("notes.txt", "c07-Login.md", "c7-x.md", ".DS_Store", "c07-x.md.bak", "c02-a.md.txt"):
            self.put("cards/" + name, "x")
        names, ignored = sp.list_area(self.root, "cards")
        self.assertEqual(names, ("c02-a.md", "c07-login-form.md", "c10-b.md"))
        self.assertEqual(ignored, 6)

    def test_sprints_and_a_closed_sub(self):
        for name in ("s2.md", "s10.md", "s1.md", "s0.md", "s01.md", "x.md"):
            self.put("sprints/" + name, "x")
        self.assertEqual(sp.list_area(self.root, "sprints"), (("s1.md", "s10.md", "s2.md"), 3))
        for bad in ("", "docs", "..", "cards/", "Cards", None, 5):
            self.fail_with("io_bad_path", sp.list_area, self.root, bad)

    def test_a_folder_with_a_card_name_is_listed_and_fails_on_read(self):
        os.makedirs(self.area("cards", "c07-x.md"))
        self.assertEqual(sp.list_area(self.root, "cards"), (("c07-x.md",), 0))
        self.fail_with("io_not_file", sp.read_area_file, self.root, "cards/c07-x.md")

    def test_a_junction_folder_is_refused(self):
        outside = os.path.join(self.base, "outside")
        os.makedirs(outside)
        self.make_area("sprints")
        if not make_junction(self.area("cards"), outside):
            self.skipTest("no hay junctions")
        self.fail_with("io_link", sp.list_area, self.root, "cards")

    def test_too_many_entries_fail_closed(self):
        for number in range(1, 8):
            self.put("cards/c%02d-x.md" % number, "x")
        with mock.patch.object(sp, "LIST_MAX_ENTRIES", 5):
            self.fail_with("io_too_many", sp.list_area, self.root, "cards")
        self.assertEqual(len(sp.list_area(self.root, "cards")[0]), 7)


BOARD_ID = "5f0000000000000000000001"
BOARD_FILES = (("board.json", "board", 1024), ("board-map.json", "boardmap", 65536))


def board_text_for(rel):
    import sl_boardmap
    if rel == "board.json":
        return sl_boardmap.serialize_board({"schema": 1, "list": BOARD_ID})
    return sl_boardmap.serialize_map({"schema": 1, "cards": {"c01": BOARD_ID}})


class BoardFilesInTheArea(Proj):
    """T1 de c05: board.json y board-map.json entran a la lista cerrada del area (exactamente dos rutas mas)."""

    def test_the_closed_list_gains_exactly_these_two_paths(self):
        self.assertEqual(sp.area_rel_kind("board.json"), ("board", ("board.json",)))
        self.assertEqual(sp.area_rel_kind("board-map.json"), ("boardmap", ("board-map.json",)))
        self.assertEqual(sp.AREA_LIMITS["board"], 1024)
        self.assertEqual(sp.AREA_LIMITS["boardmap"], 65536)
        self.assertEqual(sorted(sp.AREA_LIMITS), ["board", "boardmap", "card", "planner", "plannermap", "prd",
                                                  "sprint", "state"])

    def test_near_names_do_not_enter(self):
        for bad in ("board-map.json.bak", "Board.json", "BOARD.json", "board.json.bak", "board.json/", "board.json\n",
                    "board-map.JSON", "board_map.json", "boards.json", "board.jso", "cards/board.json", "sprints/board.json",
                    "docs/product/board.json", "../board.json", "board.json/..", "board.json\0", "board\\board.json",
                    "board-map.json ", " board.json", b"board.json", None):
            self.fail_with("io_bad_path", sp.read_area_file, self.root, bad)
            self.fail_with("io_bad_path", sp.write_area_file, self.root, bad, "x", sp.ETAG_ABSENT)

    def test_absent_is_none_and_round_trip(self):
        for rel, _kind, _cap in BOARD_FILES:
            self.assertIsNone(sp.read_area_file(self.root, rel))
            text = board_text_for(rel)
            etag = sp.write_area_file(self.root, rel, text, sp.ETAG_ABSENT)
            self.assertEqual(sp.read_area_file(self.root, rel), (text, etag))
            with open(self.area(rel), "rb") as handle:
                self.assertEqual(handle.read(), text.encode("utf-8"))
        self.assertEqual(self.leftovers(), [])
        self.assertEqual(sorted(os.listdir(self.area())), ["board-map.json", "board.json"])

    def test_replacing_needs_the_etag_and_a_valid_new_text(self):
        import sl_boardmap
        text = board_text_for("board.json")
        etag = sp.write_area_file(self.root, "board.json", text, sp.ETAG_ABSENT)
        new = sl_boardmap.serialize_board({"schema": 1, "list": "5f0000000000000000000002"})
        before = self.snapshot()
        self.fail_with("io_conflict", sp.write_area_file, self.root, "board.json", new, sp.ETAG_ABSENT)
        self.assertEqual(self.snapshot(), before)
        etag2 = sp.write_area_file(self.root, "board.json", new, etag)
        self.assertEqual(sp.read_area_file(self.root, "board.json"), (new, etag2))

    def test_invalid_text_is_refused_before_touching_the_disk(self):
        import sl_boardmap
        before = self.snapshot()
        good_map = board_text_for("board-map.json")
        good_board = board_text_for("board.json")
        cases = [
            ("board.json", good_map), ("board-map.json", good_board), ("board.json", "{}"), ("board-map.json", "{}"),
            ("board.json", ""), ("board-map.json", ""), ("board.json", None), ("board-map.json", b"x"),
            ("board.json", good_board.replace("\n", "\r\n")), ("board-map.json", good_map.replace("\n", "\r\n")),
            ("board.json", chr(0xFEFF) + good_board), ("board-map.json", chr(0xFEFF) + good_map),
            ("board.json", good_board.replace(BOARD_ID, "KEY0123456789abcdef0123456789abcdef")),
            ("board-map.json", good_map.replace(BOARD_ID, "https://trello.com/b/abcd1234/x")),
            ("board.json", good_board.replace('"schema"', '"token": "x", "schema"')),
            ("board-map.json", good_map.replace('"schema"', '"key": "x", "schema"')),
            ("board.json", '{"schema": 1, "list": "%s", "list": "%s"}' % (BOARD_ID, BOARD_ID)),
            ("board.json", good_board + " " * 1100), ("board-map.json", " " * 65537),
            ("board.json", good_board.replace(BOARD_ID, BOARD_ID.upper())),
        ]
        for rel, text in cases:
            with self.assertRaises(sp.ProductError) as cm:
                sp.write_area_file(self.root, rel, text, sp.ETAG_ABSENT)
            expected = {"board.json": "bad_board_file", "board-map.json": "bad_board_map"}[rel]
            self.assertEqual(cm.exception.reason, expected, (rel, text))
            self.assertEqual(self.snapshot(), before, (rel, text))
        self.assertEqual(self.leftovers(), [])

    def test_the_error_is_a_closed_reason_without_context_or_data(self):
        for rel, reason in (("board.json", "bad_board_file"), ("board-map.json", "bad_board_map")):
            with self.assertRaises(sp.ProductError) as cm:
                sp.write_area_file(self.root, rel, '{"schema": 1, "zqxmark": 1}', sp.ETAG_ABSENT)
            self.assertEqual(cm.exception.reason, reason)
            self.assertIn(reason, sp.REASONS)
            self.assertNotIn("zqxmark", str(cm.exception) + repr(cm.exception.args))
            self.assertIsNone(cm.exception.__context__)
            self.assertIsNone(cm.exception.__cause__)

    def test_the_cap_is_per_kind_and_applies_to_what_was_read(self):
        for rel, _kind, cap in BOARD_FILES:
            self.put(rel, b"x" * cap, binary=True)
            self.assertEqual(len(sp.read_area_file(self.root, rel).text), cap)
            self.put(rel, b"x" * (cap + 1), binary=True)
            self.fail_with("too_big", sp.read_area_file, self.root, rel)

    def test_reading_returns_text_even_if_invalid_and_does_not_validate(self):
        for rel, _kind, _cap in BOARD_FILES:
            self.put(rel, "not json", )
            self.assertEqual(sp.read_area_file(self.root, rel).text, "not json")

    def test_crlf_checkout_is_read_as_lf_with_the_raw_etag(self):
        for rel, _kind, _cap in BOARD_FILES:
            text = board_text_for(rel)
            raw = text.replace("\n", "\r\n").encode("utf-8")
            self.put(rel, raw, binary=True)
            got = sp.read_area_file(self.root, rel)
            self.assertEqual(got.text, text)
            self.assertEqual(got.etag, hashlib.sha256(raw).hexdigest())
            etag = sp.write_area_file(self.root, rel, got.text, got.etag)
            with open(self.area(rel), "rb") as handle:
                self.assertEqual(handle.read(), text.encode("utf-8"))
            self.assertEqual(etag, sha(text))

    def test_an_invalid_current_file_is_not_replaced_without_asking(self):
        for rel, _kind, _cap in BOARD_FILES:
            self.put(rel, "garbage")
            etag = sha("garbage")
            self.fail_with("io_invalid_file", sp.write_area_file, self.root, rel, board_text_for(rel), etag)
            self.assertEqual(sp.read_area_file(self.root, rel).text, "garbage")
            sp.write_area_file(self.root, rel, board_text_for(rel), etag, replace_invalid=True)
            self.assertEqual(sp.read_area_file(self.root, rel).text, board_text_for(rel))

    def test_links_folders_and_hard_links_are_refused(self):
        for rel, _kind, _cap in BOARD_FILES:
            os.makedirs(self.area(rel))
            self.fail_with("io_not_file", sp.read_area_file, self.root, rel)
            self.fail_with("io_not_file", sp.write_area_file, self.root, rel, board_text_for(rel), sha("x"))
            os.rmdir(self.area(rel))
            path = self.put(rel, board_text_for(rel))
            try:
                os.link(path, os.path.join(self.base, "other-" + rel))
            except (OSError, NotImplementedError):
                continue
            self.fail_with("io_hardlink", sp.read_area_file, self.root, rel)
            self.fail_with("io_hardlink", sp.write_area_file, self.root, rel, board_text_for(rel),
                           sha(board_text_for(rel)))

    def test_a_file_symlink_is_refused(self):
        self.make_area()
        real = os.path.join(self.base, "real.json")
        with open(real, "w") as handle:
            handle.write("x")
        try:
            os.symlink(real, self.area("board.json"))
        except (OSError, NotImplementedError):
            self.skipTest("no se pueden crear enlaces simbolicos sin privilegio")
        self.fail_with("io_link", sp.read_area_file, self.root, "board.json")
        self.fail_with("io_link", sp.write_area_file, self.root, "board.json", board_text_for("board.json"), sha("x"))

    def test_a_junction_in_the_chain_is_refused(self):
        outside = os.path.join(self.base, "outside")
        os.makedirs(outside)
        os.makedirs(os.path.join(self.root, "docs"))
        if not make_junction(self.area(), outside):
            self.skipTest("no hay junctions")
        self.fail_with("io_link", sp.write_area_file, self.root, "board.json", board_text_for("board.json"), sp.ETAG_ABSENT)
        self.assertEqual(os.listdir(outside), [])

    def test_the_other_files_of_the_area_are_not_touched(self):
        self.put("PRD.md", pr.prd_text())
        before = self.snapshot()
        sp.write_area_file(self.root, "board.json", board_text_for("board.json"), sp.ETAG_ABSENT)
        after = self.snapshot()
        changed = [k for k in after if before.get(k) != after[k]]
        self.assertEqual(sorted(os.path.basename(k) for k in changed), ["board.json"])

    def test_list_area_does_not_count_them(self):
        self.put("board.json", board_text_for("board.json"))
        self.put("board-map.json", board_text_for("board-map.json"))
        self.make_area()
        self.assertEqual(sp.list_area(self.root, "cards"), ((), 0))


PLANNER_ID = "A" * 28
PLANNER_FILES = (("planner.json", "planner", 1024, "bad_planner_file"),
                 ("planner-map.json", "plannermap", 65536, "bad_planner_map"))


def planner_text_for(rel):
    import sl_plannermap
    if rel == "planner.json":
        return sl_plannermap.serialize_planner({"schema": 1, "plan": PLANNER_ID, "bucket": "B" * 28})
    return sl_plannermap.serialize_map({"schema": 1, "cards": {"c01": PLANNER_ID}})


class PlannerFilesInTheArea(Proj):
    """T7 de c37: planner.json y planner-map.json entran a la lista cerrada del area (exactamente dos rutas mas)."""

    def test_the_closed_list_is_exactly_these_kinds(self):
        self.assertEqual(sorted(sp.AREA_LIMITS), ["board", "boardmap", "card", "planner", "plannermap", "prd",
                                                  "sprint", "state"])
        kinds = {sp.area_rel_kind(rel)[0] for rel in ("product.json", "PRD.md", "board.json", "board-map.json",
                                                       "planner.json", "planner-map.json",
                                                       "cards/c01-a.md", "sprints/s1.md")}
        self.assertEqual(sorted(kinds), sorted(sp.AREA_LIMITS))

    def test_the_closed_list_gains_these_two_paths(self):
        self.assertEqual(sp.area_rel_kind("planner.json"), ("planner", ("planner.json",)))
        self.assertEqual(sp.area_rel_kind("planner-map.json"), ("plannermap", ("planner-map.json",)))
        self.assertEqual(sp.AREA_LIMITS["planner"], 1024)
        self.assertEqual(sp.AREA_LIMITS["plannermap"], 65536)
        self.assertEqual(sp.area_rel_kind("board.json"), ("board", ("board.json",)))
        self.assertEqual(sp.area_rel_kind("board-map.json"), ("boardmap", ("board-map.json",)))
        for _rel, _kind, _cap, reason in PLANNER_FILES:
            self.assertIn(reason, sp.REASONS)

    def test_near_names_do_not_enter(self):
        for bad in ("Planner.json", "PLANNER.json", "planner.json.bak", "planner-map.json.bak", "planner.json.tmp",
                    "planner-map.json.tmp", "planner-map.JSON", "planner_map.json", "planners.json", "planner.jso",
                    "cards/planner.json", "sprints/planner-map.json", "docs/product/planner.json", "../planner.json",
                    "planner.json/", "planner.json\n", "planner.json\0", "planner\\planner.json", " planner.json",
                    "planner-map.json ", "sub/planner.json", b"planner.json", None):
            self.fail_with("io_bad_path", sp.read_area_file, self.root, bad)
            self.fail_with("io_bad_path", sp.write_area_file, self.root, bad, "x", sp.ETAG_ABSENT)

    def test_round_trip_and_absent(self):
        for rel, _kind, _cap, _reason in PLANNER_FILES:
            self.assertIsNone(sp.read_area_file(self.root, rel))
            text = planner_text_for(rel)
            etag = sp.write_area_file(self.root, rel, text, sp.ETAG_ABSENT)
            self.assertEqual(sp.read_area_file(self.root, rel), (text, etag))
        self.assertEqual(self.leftovers(), [])
        self.assertEqual(sorted(os.listdir(self.area())), ["planner-map.json", "planner.json"])

    def test_invalid_text_is_refused_before_touching_the_disk(self):
        before = self.snapshot()
        good_map = planner_text_for("planner-map.json")
        good_planner = planner_text_for("planner.json")
        cases = [
            ("planner.json", good_map), ("planner-map.json", good_planner), ("planner.json", "{}"),
            ("planner-map.json", "{}"), ("planner.json", ""), ("planner-map.json", ""), ("planner.json", None),
            ("planner-map.json", b"x"), ("planner.json", good_planner.replace("\n", "\r\n")),
            ("planner-map.json", good_map.replace("\n", "\r\n")), ("planner.json", chr(0xFEFF) + good_planner),
            ("planner.json", good_planner.replace(PLANNER_ID, "https://planner.cloud.microsoft/x")),
            ("planner-map.json", good_map.replace(PLANNER_ID, "short")),
            ("planner.json", good_planner.replace('"schema"', '"token": "x", "schema"')),
            ("planner.json", good_planner + " " * 1100), ("planner-map.json", " " * 65537),
        ]
        for rel, text in cases:
            with self.assertRaises(sp.ProductError) as cm:
                sp.write_area_file(self.root, rel, text, sp.ETAG_ABSENT)
            expected = {"planner.json": "bad_planner_file", "planner-map.json": "bad_planner_map"}[rel]
            self.assertEqual(cm.exception.reason, expected, (rel, text))
            self.assertIsNone(cm.exception.__context__)
            self.assertEqual(self.snapshot(), before, (rel, text))
        self.assertEqual(self.leftovers(), [])

    def test_the_cap_is_per_kind(self):
        for rel, _kind, cap, _reason in PLANNER_FILES:
            self.put(rel, b"x" * cap, binary=True)
            self.assertEqual(len(sp.read_area_file(self.root, rel).text), cap)
            self.put(rel, b"x" * (cap + 1), binary=True)
            self.fail_with("too_big", sp.read_area_file, self.root, rel)

    def test_crlf_checkout_is_read_as_lf_with_the_raw_etag(self):
        for rel, _kind, _cap, _reason in PLANNER_FILES:
            text = planner_text_for(rel)
            raw = text.replace("\n", "\r\n").encode("utf-8")
            self.put(rel, raw, binary=True)
            got = sp.read_area_file(self.root, rel)
            self.assertEqual(got.text, text)
            self.assertEqual(got.etag, hashlib.sha256(raw).hexdigest())
            etag = sp.write_area_file(self.root, rel, got.text, got.etag)
            with open(self.area(rel), "rb") as handle:
                self.assertEqual(handle.read(), text.encode("utf-8"))
            self.assertEqual(etag, sha(text))

    def test_an_invalid_current_file_is_not_replaced_without_asking(self):
        for rel, _kind, _cap, _reason in PLANNER_FILES:
            self.put(rel, "garbage")
            etag = sha("garbage")
            self.fail_with("io_invalid_file", sp.write_area_file, self.root, rel, planner_text_for(rel), etag)
            self.assertEqual(sp.read_area_file(self.root, rel).text, "garbage")
            sp.write_area_file(self.root, rel, planner_text_for(rel), etag, replace_invalid=True)
            self.assertEqual(sp.read_area_file(self.root, rel).text, planner_text_for(rel))

    def test_the_other_files_of_the_area_are_not_touched(self):
        self.put("board.json", board_text_for("board.json"))
        before = self.snapshot()
        sp.write_area_file(self.root, "planner.json", planner_text_for("planner.json"), sp.ETAG_ABSENT)
        after = self.snapshot()
        changed = [k for k in after if before.get(k) != after[k]]
        self.assertEqual(sorted(os.path.basename(k) for k in changed), ["planner.json"])


class A7Write(Proj):
    def test_creates_the_folders_one_by_one_and_writes_the_exact_bytes(self):
        text = pr.card_text(body=["## Description", "caf" + E_ACUTE, "", "## Acceptance criteria", "- [ ] a"])
        made = []
        real = sp._make_folder

        def spy(path):
            made.append(os.path.relpath(path, self.root))
            self.assertTrue(os.path.isdir(os.path.dirname(path)))
            return real(path)

        with mock.patch.object(sp, "_make_folder", spy):
            etag = sp.write_area_file(self.root, CARD_REL, text, sp.ETAG_ABSENT)
        self.assertEqual(made, ["docs", os.path.join("docs", "product"), os.path.join("docs", "product", "cards")])
        with open(self.area("cards", CARD_FILE), "rb") as handle:
            data = handle.read()
        self.assertEqual(data, text.encode("utf-8"))
        self.assertEqual(etag, hashlib.sha256(data).hexdigest())
        self.assertEqual(self.leftovers(), [])
        self.assertEqual(sorted(os.listdir(self.area("cards"))), [CARD_FILE])

    def test_every_kind_can_be_written(self):
        state = sp.serialize_state(pr.state_dict())
        sprint = sp.SPRINT_MARKER + "\n# Sprint s2\n"
        for rel, text in (("product.json", state), ("PRD.md", pr.prd_text()), (CARD_REL, pr.card_text()),
                          ("sprints/s2.md", sprint)):
            etag = sp.write_area_file(self.root, rel, text, sp.ETAG_ABSENT)
            self.assertEqual(sp.read_area_file(self.root, rel), (text, etag))
        self.assertEqual(self.leftovers(), [])

    def test_replacing_needs_the_current_etag(self):
        text = pr.card_text()
        etag = sp.write_area_file(self.root, CARD_REL, text, sp.ETAG_ABSENT)
        new = sp.mirror_card_text(text, CARD_FILE, 2, "To Do", None)
        before = self.snapshot()
        for bad in (sp.ETAG_ABSENT, "0" * 64, None, 5, "", sha(new)):
            self.fail_with("io_conflict", sp.write_area_file, self.root, CARD_REL, new, bad)
            self.assertEqual(self.snapshot(), before)
        etag2 = sp.write_area_file(self.root, CARD_REL, new, etag)
        self.assertEqual(sp.read_area_file(self.root, CARD_REL), (new, etag2))

    def test_an_absent_etag_means_the_file_must_not_exist(self):
        sp.write_area_file(self.root, "PRD.md", pr.prd_text(), sp.ETAG_ABSENT)
        before = self.snapshot()
        self.fail_with("io_conflict", sp.write_area_file, self.root, "PRD.md", pr.prd_text(name="Other"),
                       sp.ETAG_ABSENT)
        self.assertEqual(self.snapshot(), before)

    def test_missing_folders_are_created_only_for_a_new_file(self):
        before = self.snapshot()
        self.fail_with("io_conflict", sp.write_area_file, self.root, CARD_REL, pr.card_text(), "a" * 64)
        self.assertEqual(self.snapshot(), before)

    def test_invalid_content_writes_nothing_not_even_folders(self):
        before = self.snapshot()
        cases = [(CARD_REL, pr.card_text(estimate="4"), "bad_estimate"),
                 (CARD_REL, pr.card_text(id="c08"), "name_mismatch"),
                 ("PRD.md", "x", "marker"), ("product.json", "{}", "invalid_state"),
                 ("sprints/s1.md", "no marker\n", "marker"),
                 (CARD_REL, "x" * (sp.CARD_MAX_BYTES + 1), "too_big"),
                 (CARD_REL, pr.card_text().replace("\n", "\r\n"), "crlf"),
                 (CARD_REL, b"bytes", "not_text"), (CARD_REL, None, "not_text")]
        for rel, text, reason in cases:
            self.fail_with(reason, sp.write_area_file, self.root, rel, text, sp.ETAG_ABSENT)
            self.assertEqual(self.snapshot(), before)

    def test_the_path_is_a_closed_list(self):
        before = self.snapshot()
        for bad in ("", "../x.md", "other.txt", "cards/x.md", "docs/product/product.json", None, 5,
                    "cards/c07-login-form.md/..", "product.json\n"):
            self.fail_with("io_bad_path", sp.write_area_file, self.root, bad, pr.card_text(), sp.ETAG_ABSENT)
        self.assertEqual(self.snapshot(), before)

    def test_a_bad_root_changes_nothing(self):
        for bad in ("", "relative", os.path.join(self.base, "missing"), None):
            with self.assertRaises(sp.ProductError):
                sp.write_area_file(bad, CARD_REL, pr.card_text(), sp.ETAG_ABSENT)
        self.assertEqual(os.listdir(self.root), [])

    def test_a_file_where_a_folder_should_be_is_refused_and_untouched(self):
        os.makedirs(os.path.join(self.root, "docs"))
        with open(os.path.join(self.root, "docs", "product"), "w") as handle:
            handle.write("mine")
        before = self.snapshot()
        self.fail_with("io_not_dir", sp.write_area_file, self.root, CARD_REL, pr.card_text(), sp.ETAG_ABSENT)
        self.assertEqual(self.snapshot(), before)

    def test_a_folder_with_the_name_of_the_file_is_refused(self):
        os.makedirs(self.area("PRD.md"))
        before = self.snapshot()
        self.fail_with("io_not_file", sp.write_area_file, self.root, "PRD.md", pr.prd_text(), sp.ETAG_ABSENT)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.leftovers(), [])

    def test_two_hard_links_are_not_written(self):
        text = pr.card_text()
        path = self.put(CARD_REL, text)
        other = os.path.join(self.base, "other.md")
        try:
            os.link(path, other)
        except (OSError, NotImplementedError):
            self.skipTest("no hay enlaces duros")
        before = self.snapshot()
        new = sp.mirror_card_text(text, CARD_FILE, 2, "To Do", None)
        self.fail_with("io_hardlink", sp.write_area_file, self.root, CARD_REL, new, sha(text))
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.leftovers(), [])

    def test_a_symlinked_file_or_folder_is_not_written(self):
        outside = os.path.join(self.base, "outside")
        os.makedirs(outside)
        self.make_area()
        probe = os.path.join(self.base, "probe")
        try:
            os.symlink(outside, probe, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("no se pueden crear enlaces simbolicos sin privilegio")
        os.rmdir(probe)
        victim = os.path.join(outside, "victim.md")
        with open(victim, "w") as handle:
            handle.write("victim")
        os.symlink(victim, self.area("PRD.md"))
        self.fail_with("io_link", sp.write_area_file, self.root, "PRD.md", pr.prd_text(), sha("victim"))
        self.fail_with("io_link", sp.write_area_file, self.root, "PRD.md", pr.prd_text(), sp.ETAG_ABSENT)
        with open(victim) as handle:
            self.assertEqual(handle.read(), "victim")
        shutil.rmtree(self.area("sprints"))
        os.symlink(outside, self.area("sprints"), target_is_directory=True)
        self.fail_with("io_link", sp.write_area_file, self.root, "sprints/s1.md", sp.SPRINT_MARKER + "\n",
                       sp.ETAG_ABSENT)
        self.assertEqual(sorted(os.listdir(outside)), ["victim.md"])

    def test_a_junction_is_not_written_through(self):
        outside = os.path.join(self.base, "outside")
        os.makedirs(outside)
        self.make_area("sprints")
        os.rmdir(self.area("sprints"))
        if not make_junction(self.area("sprints"), outside):
            self.skipTest("no hay junctions")
        self.fail_with("io_link", sp.write_area_file, self.root, "sprints/s1.md", sp.SPRINT_MARKER + "\n",
                       sp.ETAG_ABSENT)
        self.assertEqual(os.listdir(outside), [])

    def test_the_temporary_disappears_on_every_failure(self):
        text = pr.card_text()
        sp.write_area_file(self.root, CARD_REL, text, sp.ETAG_ABSENT)
        etag = sha(text)
        new = sp.mirror_card_text(text, CARD_FILE, 2, "To Do", None)
        before = self.snapshot()
        with mock.patch.object(sp, "_fill_temporary", lambda fd, data: (os.close(fd), False)[1]):
            self.fail_with("io_write", sp.write_area_file, self.root, CARD_REL, new, etag)
        self.assertEqual(self.snapshot(), before)
        with mock.patch.object(sp, "_replace_file", lambda src, dst: False):
            self.fail_with("io_replace", sp.write_area_file, self.root, CARD_REL, new, etag)
        self.assertEqual(self.snapshot(), before)
        for exc in (KeyboardInterrupt, RuntimeError, MemoryError):
            def boom(src, dst, exc=exc):
                raise exc()
            with mock.patch.object(sp, "_replace_file", boom):
                with self.assertRaises(exc):
                    sp.write_area_file(self.root, CARD_REL, new, etag)
            self.assertEqual(self.snapshot(), before)
        with mock.patch.object(sp, "_recheck", side_effect=sp.ProductError("io_changed")):
            self.fail_with("io_changed", sp.write_area_file, self.root, CARD_REL, new, etag)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.leftovers(), [])

    def test_a_change_made_between_the_temporary_and_the_replace_is_a_conflict(self):
        text = pr.card_text()
        sp.write_area_file(self.root, CARD_REL, text, sp.ETAG_ABSENT)
        new = sp.mirror_card_text(text, CARD_FILE, 2, "To Do", None)
        real = sp._fill_temporary

        def fill_then_meddle(fd, data):
            ok = real(fd, data)
            with open(self.area("cards", CARD_FILE), "w") as handle:
                handle.write("external edit")
            return ok

        with mock.patch.object(sp, "_fill_temporary", fill_then_meddle):
            self.fail_with("io_conflict", sp.write_area_file, self.root, CARD_REL, new, sha(text))
        with open(self.area("cards", CARD_FILE)) as handle:
            self.assertEqual(handle.read(), "external edit")
        self.assertEqual(self.leftovers(), [])

    def test_a_file_that_appears_when_none_was_expected_is_a_conflict(self):
        real = sp._fill_temporary

        def fill_then_meddle(fd, data):
            ok = real(fd, data)
            with open(self.area("PRD.md"), "w") as handle:
                handle.write("appeared")
            return ok

        with mock.patch.object(sp, "_fill_temporary", fill_then_meddle):
            self.fail_with("io_conflict", sp.write_area_file, self.root, "PRD.md", pr.prd_text(), sp.ETAG_ABSENT)
        with open(self.area("PRD.md")) as handle:
            self.assertEqual(handle.read(), "appeared")
        self.assertEqual(self.leftovers(), [])

    def test_a_replaced_folder_is_detected(self):
        text = pr.card_text()
        sp.write_area_file(self.root, CARD_REL, text, sp.ETAG_ABSENT)
        new = sp.mirror_card_text(text, CARD_FILE, 2, "To Do", None)
        real = sp._fill_temporary

        def fill_then_swap(fd, data):
            ok = real(fd, data)
            os.rename(self.area("cards"), self.area("cards.moved"))
            os.mkdir(self.area("cards"))
            shutil.copy(os.path.join(self.area("cards.moved"), CARD_FILE), self.area("cards", CARD_FILE))
            return ok

        with mock.patch.object(sp, "_fill_temporary", fill_then_swap):
            self.fail_with("io_changed", sp.write_area_file, self.root, CARD_REL, new, sha(text))
        with open(self.area("cards", CARD_FILE), encoding="utf-8") as handle:
            self.assertEqual(handle.read(), text)

    def test_a_foreign_file_with_the_temporary_name_is_never_removed(self):
        self.make_area()
        name = ".c07-login-form.md." + "ab" * 8 + ".tmp"
        foreign = self.put("cards/" + name, "not mine")
        with mock.patch.object(sp, "_temporary_name", lambda folder, base: os.path.join(folder, name)):
            self.fail_with("io_tmp_create", sp.write_area_file, self.root, CARD_REL, pr.card_text(), sp.ETAG_ABSENT)
        with open(foreign) as handle:
            self.assertEqual(handle.read(), "not mine")

    def test_the_temporary_is_random_exclusive_and_in_the_same_folder(self):
        seen = []
        real = sp._temporary_name

        def spy(folder, base):
            name = real(folder, base)
            seen.append(name)
            return name

        with mock.patch.object(sp, "_temporary_name", spy):
            sp.write_area_file(self.root, CARD_REL, pr.card_text(), sp.ETAG_ABSENT)
            sp.write_area_file(self.root, "PRD.md", pr.prd_text(), sp.ETAG_ABSENT)
        self.assertEqual(os.path.dirname(seen[0]), self.area("cards"))
        self.assertEqual(os.path.dirname(seen[1]), self.area())
        self.assertNotEqual(seen[0], seen[1])
        for name in seen:
            self.assertRegex(os.path.basename(name), TMP_RE)

    def test_unlink_only_removes_a_temporary_with_the_own_name(self):
        self.make_area()
        for index, name in enumerate(("PRD.md", "product.json", "x.tmp", ".x.tmp", "." + "a" * 16 + ".tmp")):
            path = self.put("cards/keep%d-%s" % (index, name), "x")
            sp._unlink_temporary(path)
            self.assertTrue(os.path.exists(path), name)
        sp._unlink_temporary(self.area("cards"))
        self.assertTrue(os.path.isdir(self.area("cards")))
        mine = self.put("cards/.c07-x.md." + "0f" * 8 + ".tmp", "x")
        sp._unlink_temporary(mine)
        self.assertFalse(os.path.exists(mine))
        sp._unlink_temporary(mine)  # ya no existe: sin error

    def test_the_other_files_of_the_area_are_not_touched(self):
        self.put("PRD.md", pr.prd_text())
        self.put("cards/c01-other.md", pr.card_text(id="c01", slug="other"))
        self.put("notes.txt", "mine")
        sp.write_area_file(self.root, CARD_REL, pr.card_text(), sp.ETAG_ABSENT)
        before = self.snapshot()
        sp.write_area_file(self.root, CARD_REL, sp.mirror_card_text(pr.card_text(), CARD_FILE, 1, "To Do", None),
                           sha(pr.card_text()))
        after = self.snapshot()
        changed = {k for k in set(before) | set(after) if before.get(k) != after.get(k)}
        self.assertEqual(changed, {os.path.join("proj", "docs", "product", "cards", CARD_FILE)})

    def test_errors_carry_no_context_and_no_paths(self):
        os.makedirs(self.area("PRD.md"))
        exc = self.fail_with("io_not_file", sp.write_area_file, self.root, "PRD.md", pr.prd_text(), sp.ETAG_ABSENT)
        self.assertIsNone(exc.__context__)
        self.assertNotIn("PRD", str(exc))

    def test_a_failing_mkdir_stops_at_once(self):
        with mock.patch.object(sp.os, "mkdir", side_effect=PermissionError("denied")):
            self.fail_with("io_mkdir", sp.write_area_file, self.root, CARD_REL, pr.card_text(), sp.ETAG_ABSENT)
        self.assertEqual(os.listdir(self.root), [])


# --- revision de T2: identidad estricta, texto de la raiz, CRLF, archivo invalido, publicar sin pisar, fd ---

import contextlib  # noqa: E402

BACKSLASH = chr(92)


def with_ino(st, ino):
    """Copia (un SimpleNamespace con los mismos campos st_*) de un os.stat_result con st_ino cambiado (0: un volumen sin identidad estable)."""
    import types
    fields = {name: getattr(st, name) for name in dir(st) if name.startswith("st_")}
    fields["st_ino"] = ino
    return types.SimpleNamespace(**fields)


class B2Identity(Proj):
    def test_a_file_without_identity_fails_closed_on_read(self):
        self.put(CARD_REL, pr.card_text())
        real = os.fstat

        def no_ino(fd):
            return with_ino(real(fd), 0)

        with mock.patch.object(sp.os, "fstat", no_ino):
            self.fail_with("io_changed", sp.read_area_file, self.root, CARD_REL)

    def test_a_before_lstat_without_identity_fails_closed_on_read(self):
        self.put(CARD_REL, pr.card_text())
        real = os.lstat

        def no_ino(path, *a, **k):
            st = real(path, *a, **k)
            return with_ino(st, 0) if str(path).endswith(CARD_FILE) else st

        with mock.patch.object(sp.os, "lstat", no_ino):
            self.fail_with("io_changed", sp.read_area_file, self.root, CARD_REL)

    def test_a_folder_without_identity_fails_closed_in_the_recheck(self):
        text = pr.card_text()
        self.put(CARD_REL, text)
        new = sp.mirror_card_text(text, CARD_FILE, 2, "To Do", None)
        real_lstat = os.lstat
        real_fill = sp._fill_temporary
        armed = []

        def fill_then_arm(fd, data):
            ok = real_fill(fd, data)
            armed.append(1)
            return ok

        def no_ino(path, *a, **k):
            st = real_lstat(path, *a, **k)
            return with_ino(st, 0) if armed and stat_isdir(st) else st

        before = self.snapshot()
        with mock.patch.object(sp, "_fill_temporary", fill_then_arm), mock.patch.object(sp.os, "lstat", no_ino):
            self.fail_with("io_changed", sp.write_area_file, self.root, CARD_REL, new, sha(text))
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.leftovers(), [])

    def test_list_area_fails_closed_without_identity_and_on_a_swapped_folder(self):
        self.put("cards/c01-a.md", "x")
        real_lstat = os.lstat
        calls = []

        def no_ino_second_time(path, *a, **k):
            st = real_lstat(path, *a, **k)
            if str(path).endswith("cards") and stat_isdir(st):
                calls.append(1)
                if len(calls) > 1:
                    return with_ino(st, 0)
            return st

        with mock.patch.object(sp.os, "lstat", no_ino_second_time):
            self.fail_with("io_changed", sp.list_area, self.root, "cards")
        real_scandir = os.scandir

        def scan_then_swap(path):
            with real_scandir(path) as handle:
                entries = list(handle)
            os.rename(path, path + ".moved")
            os.mkdir(path)
            return contextlib.nullcontext(entries)

        with mock.patch.object(sp.os, "scandir", scan_then_swap):
            self.fail_with("io_changed", sp.list_area, self.root, "cards")

    def test_the_strict_alias_is_the_ui_config_helper(self):
        import ui_config
        self.assertIs(sp.ui_config.strict_same_file, ui_config.strict_same_file)


def stat_isdir(st):
    import stat as _stat
    return _stat.S_ISDIR(st.st_mode)


class B2RootText(Proj):
    def test_hostile_root_texts_are_refused(self):
        bad = [self.root + os.sep + "..", self.root + "\t", self.root + "\n", "x" * (sp.MAX_ROOT_CHARS + 1),
               self.root + chr(0x202E)]
        if os.name == "nt":
            drive = self.root[:2]
            bad += [drive + "relative", BACKSLASH * 2 + "host" + BACKSLASH + "share" + BACKSLASH + "x",
                    BACKSLASH * 2 + "?" + BACKSLASH + self.root, BACKSLASH * 2 + "." + BACKSLASH + self.root,
                    BACKSLASH + "Users" + BACKSLASH + "x", drive + BACKSLASH + "a:b", "1:" + BACKSLASH + "x",
                    "//host/share/x"]
        else:
            bad += ["//host/x"]
        for root in bad:
            for fn, args in ((sp.read_area_file, ("product.json",)), (sp.list_area, ("cards",)),
                             (sp.write_area_file, ("PRD.md", pr.prd_text(), sp.ETAG_ABSENT))):
                self.fail_with("io_unreadable", fn, root, *args)
        self.assertEqual(os.listdir(self.root), [])

    def test_a_normal_root_in_either_slash_style_is_fine(self):
        self.assertIsNone(sp.read_area_file(self.root, "product.json"))
        if os.name == "nt":
            self.assertIsNone(sp.read_area_file(self.root.replace(BACKSLASH, "/"), "product.json"))

    def test_a_value_error_from_the_system_is_a_closed_reason(self):
        for fn, args in ((sp._lstat_folder, (self.root,)), (sp._read_regular, (os.path.join(self.root, "x"), 10))):
            with mock.patch.object(sp.os, "lstat", side_effect=ValueError("embedded null byte")):
                with self.assertRaises(sp.ProductError) as cm:
                    fn(*args)
            self.assertEqual(cm.exception.reason, "io_unreadable")
            self.assertIsNone(cm.exception.__context__)
        self.put(CARD_REL, pr.card_text())
        with mock.patch.object(sp.os, "open", side_effect=ValueError("embedded null byte")):
            self.fail_with("io_unreadable", sp.read_area_file, self.root, CARD_REL)


class B2Crlf(Proj):
    def crlf(self, text):
        return text.replace("\n", "\r\n").encode("utf-8")

    def test_card_state_and_sprint_are_read_as_lf_with_the_raw_etag(self):
        sprint = sp.SPRINT_MARKER + "\n# Sprint s2\n"
        state = sp.serialize_state(pr.state_dict())
        for rel, text in ((CARD_REL, pr.card_text()), ("product.json", state), ("sprints/s2.md", sprint)):
            raw = self.crlf(text)
            self.put(rel, raw, binary=True)
            got = sp.read_area_file(self.root, rel)
            self.assertEqual(got.text, text, rel)
            self.assertEqual(got.etag, hashlib.sha256(raw).hexdigest(), rel)
        # los analizadores siguen rechazando CRLF directo
        with self.assertRaises(sp.ProductError) as cm:
            sp.parse_card(pr.card_text().replace("\n", "\r\n"), CARD_FILE)
        self.assertEqual(cm.exception.reason, "crlf")

    def test_the_prd_keeps_its_crlf(self):
        raw = self.crlf(pr.prd_text())
        self.put("PRD.md", raw, binary=True)
        got = sp.read_area_file(self.root, "PRD.md")
        self.assertEqual(got.text, pr.prd_text().replace("\n", "\r\n"))

    def test_read_mirror_write_on_a_crlf_card_leaves_an_lf_file(self):
        text = pr.card_text()
        raw = self.crlf(text)
        self.put(CARD_REL, raw, binary=True)
        got = sp.read_area_file(self.root, CARD_REL)
        new = sp.mirror_card_text(got.text, CARD_FILE, 2, "To Do", None)
        etag = sp.write_area_file(self.root, CARD_REL, new, got.etag)
        with open(self.area("cards", CARD_FILE), "rb") as handle:
            data = handle.read()
        self.assertNotIn(b"\r", data)
        self.assertEqual(data, new.encode("utf-8"))
        self.assertEqual(etag, hashlib.sha256(data).hexdigest())
        self.assertEqual(sp.read_area_file(self.root, CARD_REL), (new, etag))

    def test_a_crlf_card_is_not_taken_for_an_invalid_file(self):
        raw = self.crlf(pr.card_text())
        self.put(CARD_REL, raw, binary=True)
        new = pr.card_text(sprint="s2", status="To Do")
        sp.write_area_file(self.root, CARD_REL, new, hashlib.sha256(raw).hexdigest())

    @unittest.skipUnless(shutil.which("git"), "no hay git en el PATH")
    def test_with_git_autocrlf_the_checkout_is_crlf_and_the_flow_writes_lf(self):
        env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "PYTHONHOME")}
        home = os.path.join(self.base, "home")
        os.mkdir(home)
        env.update({"HOME": home, "USERPROFILE": home, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
                    "GIT_TERMINAL_PROMPT": "0"})
        repo = os.path.join(self.base, "repo")
        os.mkdir(repo)
        base = ["git", "-c", "core.autocrlf=true", "-c", "user.name=t", "-c", "user.email=t@example.invalid"]

        def git(*args, **kw):
            proc = subprocess.run(base + list(args), cwd=repo, env=env, capture_output=True, text=True, timeout=60)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            return proc

        git("init", "-q")
        text = pr.card_text()
        rel = os.path.join(repo, "docs", "product", "cards", CARD_FILE)
        os.makedirs(os.path.dirname(rel))
        with open(rel, "wb") as handle:
            handle.write(text.encode("utf-8"))
        git("add", "-A")
        git("commit", "-q", "-m", "card")
        os.unlink(rel)
        git("checkout", "--", "docs/product/cards/" + CARD_FILE)
        with open(rel, "rb") as handle:
            checked_out = handle.read()
        self.assertIn(b"\r\n", checked_out)   # el checkout con autocrlf dejo CRLF
        got = sp.read_area_file(repo, CARD_REL)
        self.assertEqual(got.text, text)
        self.assertEqual(got.etag, hashlib.sha256(checked_out).hexdigest())
        new = sp.mirror_card_text(got.text, CARD_FILE, 1, "To Do", None)
        sp.write_area_file(repo, CARD_REL, new, got.etag)
        with open(rel, "rb") as handle:
            self.assertEqual(handle.read(), new.encode("utf-8"))
        self.assertEqual(sp.read_area_file(repo, CARD_REL).text, new)


class B2InvalidCurrent(Proj):
    CASES = (("cards/c07-login-form.md", "garbage", None), ("PRD.md", "garbage", None),
             ("product.json", "garbage", None), ("sprints/s2.md", "garbage", None))

    def new_text(self, rel):
        return {CARD_REL: pr.card_text(), "PRD.md": pr.prd_text(), "product.json": sp.serialize_state(pr.state_dict()),
                "sprints/s2.md": sp.SPRINT_MARKER + "\n# Sprint s2\n"}[rel]

    def test_an_invalid_current_file_is_not_replaced_without_asking(self):
        for rel, bad, _ in self.CASES:
            self.put(rel, bad)
            etag = sp.read_area_file(self.root, rel).etag
            before = self.snapshot()
            exc = self.fail_with("io_invalid_file", sp.write_area_file, self.root, rel, self.new_text(rel), etag)
            self.assertIsNone(exc.__context__)
            self.assertEqual(self.snapshot(), before)
            self.assertEqual(self.leftovers(), [])
            new_etag = sp.write_area_file(self.root, rel, self.new_text(rel), etag, replace_invalid=True)
            self.assertEqual(sp.read_area_file(self.root, rel), (self.new_text(rel), new_etag))

    def test_a_current_file_that_is_not_utf8_or_has_a_bom_is_invalid_too(self):
        for raw in (b"\xff\xfe\x00bad", b"\xef\xbb\xbf" + pr.card_text().encode("utf-8")):
            self.put(CARD_REL, raw, binary=True)
            etag = hashlib.sha256(raw).hexdigest()
            self.fail_with("io_invalid_file", sp.write_area_file, self.root, CARD_REL, pr.card_text(), etag)

    def test_a_valid_current_file_is_replaced_as_always(self):
        text = pr.card_text()
        etag = sp.write_area_file(self.root, CARD_REL, text, sp.ETAG_ABSENT)
        sp.write_area_file(self.root, CARD_REL, sp.mirror_card_text(text, CARD_FILE, 2, "To Do", None), etag)

    def test_the_flag_must_be_a_real_bool(self):
        for bad in ("yes", 1, None, 0):
            self.fail_with("bad_value", sp.write_area_file, self.root, CARD_REL, pr.card_text(), sp.ETAG_ABSENT, bad)
        self.assertEqual(os.listdir(self.root), [])

    def test_the_recheck_refuses_a_file_that_turned_invalid(self):
        text = pr.card_text()
        etag = sp.write_area_file(self.root, CARD_REL, text, sp.ETAG_ABSENT)
        new = sp.mirror_card_text(text, CARD_FILE, 2, "To Do", None)
        answers = iter([True, False])
        before = self.snapshot()
        with mock.patch.object(sp, "_current_is_valid", lambda kind, parts, raw: next(answers)):
            self.fail_with("io_invalid_file", sp.write_area_file, self.root, CARD_REL, new, etag)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.leftovers(), [])
        # con replace_invalid el analisis no se hace
        with mock.patch.object(sp, "_current_is_valid", side_effect=AssertionError("no debe analizar")):
            sp.write_area_file(self.root, CARD_REL, new, etag, replace_invalid=True)


class B2Publish(Proj):
    def test_a_file_that_appears_right_after_the_recheck_is_not_overwritten(self):
        real = sp._recheck

        def recheck_then_meddle(*args):
            real(*args)
            with open(self.area("PRD.md"), "w") as handle:
                handle.write("appeared")

        with mock.patch.object(sp, "_recheck", recheck_then_meddle):
            exc = self.fail_with("io_replace", sp.write_area_file, self.root, "PRD.md", pr.prd_text(), sp.ETAG_ABSENT)
        self.assertIsNone(exc.__context__)
        with open(self.area("PRD.md")) as handle:
            self.assertEqual(handle.read(), "appeared")
        self.assertEqual(self.leftovers(), [])

    def test_publish_new_never_overwrites(self):
        self.make_area()
        src = self.area("cards", ".c07-x.md." + "0f" * 8 + ".tmp")
        dst = self.area("cards", CARD_FILE)
        with open(src, "w") as handle:
            handle.write("new")
        with open(dst, "w") as handle:
            handle.write("old")
        self.assertIsNone(sp._publish_new(src, dst))
        with open(dst) as handle:
            self.assertEqual(handle.read(), "old")
        os.unlink(dst)
        self.assertEqual(sp._publish_new(src, dst), "renamed" if os.name == "nt" else "linked")
        with open(dst) as handle:
            self.assertEqual(handle.read(), "new")

    def test_the_posix_branch_links_and_the_writer_removes_its_temporary(self):
        # rama POSIX (sin verificar en un POSIX real): se simula el retorno "linked" con os.link
        def link_new(src, dst):
            os.link(src, dst)
            return "linked"

        with mock.patch.object(sp, "_publish_new", link_new):
            etag = sp.write_area_file(self.root, "PRD.md", pr.prd_text(), sp.ETAG_ABSENT)
        self.assertEqual(self.leftovers(), [])
        self.assertEqual(os.lstat(self.area("PRD.md")).st_nlink, 1)
        self.assertEqual(sp.read_area_file(self.root, "PRD.md").etag, etag)
        real_name = os.name
        self.make_area()
        src = self.area("cards", ".c07-x.md." + "0f" * 8 + ".tmp")
        with open(src, "w") as handle:
            handle.write("new")
        os.name = "posix"
        try:
            how = sp._publish_new(src, self.area("cards", CARD_FILE))
        finally:
            os.name = real_name
        self.assertEqual(how, "linked")
        sp._unlink_temporary(src)
        self.assertTrue(os.path.exists(self.area("cards", CARD_FILE)))
        self.assertFalse(os.path.exists(src))


class B2Descriptor(Proj):
    def test_the_descriptor_is_closed_once_when_the_fill_is_interrupted(self):
        # el _fill_temporary REAL cierra el descriptor en su finally: la propiedad pasa a el antes de llamarlo y el
        # manejador de write_area_file no lo cierra otra vez (un segundo close podria cerrar el de otro hilo)
        opened = []
        closed = []
        real = sp._open_temporary
        real_close = os.close

        def spy(path):
            fd = real(path)
            opened.append(fd)
            return fd

        def spy_close(fd):
            closed.append(fd)
            return real_close(fd)

        def boom(fd, data):
            raise KeyboardInterrupt()

        with mock.patch.object(sp, "_open_temporary", spy), mock.patch.object(sp.os, "write", boom), \
                mock.patch.object(sp.os, "close", spy_close):
            with self.assertRaises(KeyboardInterrupt):
                sp.write_area_file(self.root, CARD_REL, pr.card_text(), sp.ETAG_ABSENT)
        self.assertEqual(len(opened), 1)
        self.assertEqual(closed.count(opened[0]), 1)
        with self.assertRaises(OSError):
            os.fstat(opened[0])   # el descriptor ya no existe
        self.assertEqual(self.leftovers(), [])

    def test_the_descriptor_is_closed_on_a_failed_publish_too(self):
        opened = []
        real = sp._open_temporary

        def spy(path):
            fd = real(path)
            opened.append(fd)
            return fd

        with mock.patch.object(sp, "_open_temporary", spy), mock.patch.object(sp, "_recheck",
                                                                              side_effect=sp.ProductError("io_changed")):
            self.fail_with("io_changed", sp.write_area_file, self.root, CARD_REL, pr.card_text(), sp.ETAG_ABSENT)
        with self.assertRaises(OSError):
            os.fstat(opened[0])
        self.assertEqual(self.leftovers(), [])


class C1PosixLinkCleanup(Proj):
    def test_a_temporary_that_cannot_be_removed_after_the_link_is_a_failure(self):
        # rama POSIX simulada: tras os.link el destino queda con st_nlink 2 si el temporal no se borra; no es un exito
        def link_new(src, dst):
            os.link(src, dst)
            return "linked"

        real_unlink = os.unlink

        def deny(path):
            raise PermissionError("denied")

        with mock.patch.object(sp, "_publish_new", link_new), mock.patch.object(sp.os, "unlink", deny):
            self.fail_with("io_replace", sp.write_area_file, self.root, "PRD.md", pr.prd_text(), sp.ETAG_ABSENT)
        self.assertEqual(os.lstat(self.area("PRD.md")).st_nlink, 2)
        for name in self.leftovers():
            real_unlink(self.area(name))

    def test_unlink_temporary_reports_whether_the_temporary_is_gone(self):
        self.make_area()
        mine = self.area("cards", ".c07-x.md." + "0f" * 8 + ".tmp")
        with open(mine, "w") as handle:
            handle.write("x")
        self.assertTrue(sp._unlink_temporary(mine))
        self.assertTrue(sp._unlink_temporary(mine))   # ya no existe: nada que borrar
        self.assertFalse(sp._unlink_temporary(self.area("cards")))   # nombre ajeno: no se toca
        with open(mine, "w") as handle:
            handle.write("x")

        def deny(path):
            raise PermissionError("denied")

        with mock.patch.object(sp.os, "unlink", deny):
            self.assertFalse(sp._unlink_temporary(mine))


class C1ReadRecheck(Proj):
    def swap_cards(self):
        cards = self.area("cards")
        os.rename(cards, cards + ".moved")
        os.mkdir(cards)

    def test_a_folder_swapped_during_the_read_fails_closed(self):
        self.put(CARD_REL, pr.card_text())
        real = sp._read_regular

        def read_then_swap(path, limit):
            raw = real(path, limit)
            self.swap_cards()
            return raw

        with mock.patch.object(sp, "_read_regular", read_then_swap):
            self.fail_with("io_changed", sp.read_area_file, self.root, CARD_REL)

    def test_a_folder_swapped_during_a_read_that_finds_nothing_fails_closed_too(self):
        self.make_area()

        def swap_then_nothing(path, limit):
            self.swap_cards()
            return None

        with mock.patch.object(sp, "_read_regular", swap_then_nothing):
            self.fail_with("io_changed", sp.read_area_file, self.root, CARD_REL)

    def test_an_unchanged_read_still_works(self):
        text = pr.card_text()
        self.put(CARD_REL, text)
        self.assertEqual(sp.read_area_file(self.root, CARD_REL).text, text)
        self.assertIsNone(sp.read_area_file(self.root, "cards/c99-none.md"))


class C1ChainIdentity(Proj):
    def test_a_before_measure_without_identity_fails_closed(self):
        self.make_area()
        path = self.area("cards")
        st = os.lstat(path)
        sp._chain_unchanged([(path, st)])   # con identidad real y sin cambios: sin error
        with self.assertRaises(sp.ProductError) as cm:
            sp._chain_unchanged([(path, with_ino(st, 0))])
        self.assertEqual(cm.exception.reason, "io_changed")

    def test_a_missing_folder_fails_closed(self):
        self.make_area()
        path = self.area("cards")
        st = os.lstat(path)
        os.rmdir(path)
        with self.assertRaises(sp.ProductError) as cm:
            sp._chain_unchanged([(path, st)])
        self.assertEqual(cm.exception.reason, "io_changed")


class B2FolderCreation(Proj):
    def test_a_parent_swapped_for_a_junction_before_mkdir_is_a_documented_limit(self):
        # LIMITE documentado en la seccion de E/S: la carpeta padre cambiada por una junction entre comprobarla y el mkdir
        # crea una carpeta vacia FUERA del area y el _recheck posterior aborta la escritura; no se pretende evitarlo
        outside = os.path.join(self.base, "outside")
        os.makedirs(outside)
        real = sp._make_folder
        swapped = []

        def swap_then_make(path):
            if not swapped and path.endswith(os.path.join("docs", "product")):
                swapped.append(1)
                os.rmdir(os.path.dirname(path))
                if not make_junction(os.path.dirname(path), outside):
                    swapped.append("nojunction")
            return real(path)

        with mock.patch.object(sp, "_make_folder", swap_then_make):
            with self.assertRaises(sp.ProductError):
                sp.write_area_file(self.root, CARD_REL, pr.card_text(), sp.ETAG_ABSENT)
        if "nojunction" in swapped:
            self.skipTest("no hay junctions")
        # no se escribio ningun archivo en ningun sitio
        written = [f for _d, _s, files in os.walk(self.base) for f in files]
        self.assertEqual(written, [])
        self.assertIn("docs", os.listdir(self.root))


# --- verificadores de la seccion de E/S (defensa en profundidad; se esquivan) ---

def _source():
    with open(MODULE_PATH, encoding="utf-8") as handle:
        return handle.read()


def mutate(source, func, statement=None, rename=None, drop_name=None):
    """Mutante del modulo: inserta `statement` al inicio del cuerpo de `func`, cambia un nombre o quita una referencia."""
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == func:
            if statement:
                node.body.insert(0, ast.parse(statement).body[0])
            if drop_name:
                for sub in ast.walk(node):
                    if isinstance(sub, ast.Name) and sub.id == drop_name:
                        sub.id = "_other_name"
    if rename:
        for node in ast.walk(tree):
            if isinstance(node, ast.Name) and node.id == rename[0]:
                node.id = rename[1]
    return ast.unparse(tree)


class IoSectionVerifier(unittest.TestCase):
    def test_the_real_module_passes_both_verifiers(self):
        self.assertEqual(io_problems(_source()), [])
        self.assertEqual(io_section_problems(_source()), [])

    def test_the_listed_functions_exist(self):
        tree = ast.parse(_source())
        names = {n.name for n in tree.body if isinstance(n, ast.FunctionDef)}
        self.assertTrue(set(IO_FUNCTIONS) <= names)

    def test_the_section_verifier_catches_mutants(self):
        base = _source()
        self.assertEqual(io_section_problems(base), [])
        mutants = {
            "second unlink": mutate(base, "_unlink_temporary", "os.unlink(path)"),
            "unlink elsewhere": mutate(base, "read_area_file", "os.unlink(root)"),
            "remove": mutate(base, "write_area_file", "os.remove(root)"),
            "rmdir": mutate(base, "write_area_file", "os.rmdir(root)"),
            "rename": mutate(base, "write_area_file", "os.rename(root, root)"),
            "makedirs": mutate(base, "_ensure_folders", "os.makedirs(root)"),
            "mkdir elsewhere": mutate(base, "write_area_file", "os.mkdir(root)"),
            "second mkdir": mutate(base, "_make_folder", "os.mkdir(path)"),
            "replace elsewhere": mutate(base, "read_area_file", "os.replace(root, root)"),
            "second replace": mutate(base, "_replace_file", "os.replace(src, dst)"),
            "write flag in the reader": mutate(base, "_open_for_read", "x = os.O_WRONLY"),
            "create flag in the reader": mutate(base, "_read_regular", "x = os.O_CREAT"),
            "open elsewhere": mutate(base, "read_area_file", "os.open(root, 0)"),
            "write elsewhere": mutate(base, "read_area_file", "os.write(1, b'')"),
            "fsync elsewhere": mutate(base, "list_area", "os.fsync(1)"),
            "scandir elsewhere": mutate(base, "read_area_file", "os.scandir(root)"),
            "listdir": mutate(base, "list_area", "os.listdir(root)"),
            "walk": mutate(base, "list_area", "os.walk(root)"),
            "chmod": mutate(base, "write_area_file", "os.chmod(root, 0)"),
            "symlink": mutate(base, "write_area_file", "os.symlink(root, root)"),
            "link": mutate(base, "write_area_file", "os.link(root, root)"),
            "system": mutate(base, "write_area_file", "os.system('x')"),
            "open builtin": mutate(base, "read_area_file", "open(root)"),
            "eval": mutate(base, "read_area_file", "eval('1')"),
            "getattr": mutate(base, "read_area_file", "getattr(os, 'remove')"),
            "import inside": mutate(base, "read_area_file", "import subprocess"),
            "write helper from the reader": mutate(base, "read_area_file", "_unlink_temporary(root)"),
            "write helper from list": mutate(base, "list_area", "_replace_file(root, root)"),
            "mkdir helper from list": mutate(base, "list_area", "_make_folder(root)"),
            "stat attr": mutate(base, "_lstat_folder", "stat.S_IMODE(1)"),
            "ui_config attr": mutate(base, "_lstat_folder", "ui_config.read_config(root)"),
            "temp without the name guard": mutate(base, "_unlink_temporary", drop_name="_OWN_TMP"),
            "temp without O_EXCL": base.replace("os.O_EXCL", "os.O_RDONLY"),
            "writer not used": mutate(base, "write_area_file", rename=("_replace_file", "_other_name")),
            "missing function": base.replace("def _make_folder(", "def _make_folder_x("),
            "rmtree": mutate(base, "write_area_file", "x.rmtree(root)"),
            "write_text": mutate(base, "write_area_file", "x.write_text('a')"),
            "os.path.os.unlink": mutate(base, "write_area_file", "os.path.os.unlink(root)"),
            "x.os.unlink": mutate(base, "read_area_file", "x.os.unlink(root)"),
            "os.path.exists": mutate(base, "read_area_file", "os.path.exists(root)"),
            "os.path.realpath": mutate(base, "_walk_folders", "os.path.realpath(root)"),
            "ntpath other": mutate(base, "_root_text_ok", "ntpath.realpath(root)"),
            "open flags literal": base.replace("os.open(path, flags, 0o600)", "os.open(path, 577, 0o600)"),
            "open flags assigned a literal": mutate(base, "_open_for_read", "flags = 1"),
            "open flags with a call": mutate(base, "_open_temporary", "flags = int(3)"),
            "open without flags": mutate(base, "_read_regular", "os.open(path)"),
            "second rename": mutate(base, "_publish_new", "os.rename(src, dst)"),
            "second link": mutate(base, "_publish_new", "os.link(src, dst)"),
            "rename elsewhere": mutate(base, "_replace_file", "os.rename(src, dst)"),
            "link elsewhere": mutate(base, "_make_folder", "os.link(path, path)"),
            "publish does not rename": base.replace("os.rename(src, dst)", "os.replace(src, dst)"),
            "writer not publishing": mutate(base, "write_area_file", rename=("_publish_new", "_other_name")),
            "publish helper from the reader": mutate(base, "read_area_file", "_publish_new(root, root)"),
            "close helper from the reader": mutate(base, "read_area_file", "_close_fd(1)"),
            "os alias": mutate(mutate(base, "read_area_file", "x.open(root, 0)"), "read_area_file", "x = os"),
            "ui_config alias": mutate(mutate(base, "read_area_file", "u.write_config(root, 0, 0)"),
                                      "read_area_file", "u = ui_config"),
            "stat alias": mutate(base, "_lstat_folder", "s = stat"),
            "ntpath alias": mutate(base, "_root_text_ok", "n = ntpath"),
            "os in a list": mutate(base, "list_area", "x = [os]"),
            "os as an argument": mutate(base, "list_area", "x = id(os)"),
        }
        for label, source in mutants.items():
            self.assertTrue(io_section_problems(source), label)

    def test_the_pure_verifier_catches_io_in_the_pure_core(self):
        base = _source()
        mutants = [base + "\ndef evil(p):\n    return os.listdir(p)\n", base + "\nimport subprocess\n",
                   base + "\nx = stat.S_ISDIR(1)\n", base + "\nx = ui_config.is_link\n",
                   base + "\nimport os\n", base + "\nfrom os import path\n", base + "\nx = open('f')\n",
                   mutate(base, "mirror_card_text", "import shutil"),
                   mutate(base, "mirror_card_text", "os.listdir('.')"),
                   mutate(base, "mirror_card_text", "stat.S_ISDIR(1)"),
                   mutate(base, "area_rel_kind", "ui_config.is_link(1)"),
                   # una funcion de E/S nombrada desde el nucleo puro (como llamada, nombre o atributo)
                   mutate(base, "next_state", "_replace_file(state, action)"),
                   mutate(base, "parse_card", "write_area_file(text, filename, text, text)"),
                   mutate(base, "mirror_card_text", "_unlink_temporary(text)"),
                   mutate(base, "area_rel_kind", "_make_folder(rel)"),
                   mutate(base, "parse_state", "x = [_publish_new]"),
                   mutate(base, "parse_state", "sp._close_fd(1)"),
                   base + "\nimport ntpath\nx = ntpath.splitdrive\n",
                   base.replace("import re\n", "import re\nimport socket\n", 1)]
        for source in mutants:
            self.assertTrue(io_problems(source), source[-80:])


IO_AUDIT_SCRIPT = r"""
import json
import os
import sys

here, tools, root = sys.argv[1], sys.argv[2], sys.argv[3]
sys.path.insert(0, here)
sys.path.insert(0, tools)
import product_ref as pr
import sl_product as sp

EVENTS = []
ARMED = [False]
WATCH = ("open", "os.", "subprocess.", "socket.", "shutil.", "ctypes.", "winreg.", "msvcrt.", "_winapi.", "exec",
         "compile", "pty.", "fcntl.")


def rel(value):
    if isinstance(value, (str, bytes)):
        text = value.decode() if isinstance(value, bytes) else value
        if text.startswith(root):
            return os.path.relpath(text, root).replace(os.sep, "/")
        return text
    return value


def hook(name, args):
    if not ARMED[0] or not name.startswith(WATCH):
        return
    item = {"name": name, "args": [rel(a) if isinstance(a, (str, bytes)) else a for a in args]}
    if name == "os.mkdir":
        item["parent_exists"] = os.path.isdir(os.path.dirname(args[0]))
    EVENTS.append(item)


sys.addaudithook(hook)
CARD = pr.card_text()
NEW = sp.mirror_card_text(CARD, "c07-login-form.md", 2, "To Do", None)
ARMED[0] = True
etag = sp.write_area_file(root, "cards/c07-login-form.md", CARD, sp.ETAG_ABSENT)
etag = sp.write_area_file(root, "cards/c07-login-form.md", NEW, etag)
sp.read_area_file(root, "cards/c07-login-form.md")
sp.list_area(root, "cards")
try:
    sp.write_area_file(root, "cards/c07-login-form.md", CARD, "0" * 64)
except sp.ProductError:
    pass
orig = sp._replace_file
sp._replace_file = lambda a, b: False
try:
    sp.write_area_file(root, "cards/c07-login-form.md", CARD, etag)
except sp.ProductError:
    pass
sp._replace_file = orig
REASONS = {}
# un fallo de mkdir: no se crea nada y el motivo es cerrado (el parche no emite evento de os.mkdir)
real_mkdir = os.mkdir


def broken_mkdir(path, *a):
    raise PermissionError("denied")


os.mkdir = broken_mkdir
try:
    sp.write_area_file(root, "sprints/s1.md", sp.SPRINT_MARKER + "\n", sp.ETAG_ABSENT)
except sp.ProductError as exc:
    REASONS["mkdir"] = exc.reason
os.mkdir = real_mkdir
REASONS["sprints_created"] = os.path.exists(os.path.join(root, "docs", "product", "sprints"))
# io_changed: la carpeta se cambia entre el temporal y la comprobacion final (el cambio lo hace el guion, sin armar)
real_fill = sp._fill_temporary


def fill_then_swap(fd, data):
    ok = real_fill(fd, data)
    ARMED[0] = False
    cards = os.path.join(root, "docs", "product", "cards")
    os.rename(cards, cards + ".moved")
    os.mkdir(cards)
    ARMED[0] = True
    return ok


sp._fill_temporary = fill_then_swap
try:
    sp.write_area_file(root, "cards/c07-login-form.md", NEW, etag)
except sp.ProductError as exc:
    REASONS["changed"] = exc.reason
sp._fill_temporary = real_fill
ARMED[0] = False
print(json.dumps({"events": EVENTS, "reasons": REASONS}))
"""


class IoAudit(Proj):
    def run_script(self, script=IO_AUDIT_SCRIPT):
        decoy = os.path.join(self.base, "decoy-home")
        os.mkdir(decoy)
        env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "PYTHONHOME")}
        env.update({"HOME": decoy, "USERPROFILE": decoy})
        proc = subprocess.run([sys.executable, "-I", "-B", "-c", script, HERE, os.path.join(ROOT, "tools"),
                               self.root], capture_output=True, text=True, timeout=120, env=env)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(os.listdir(decoy), [])
        return json.loads(proc.stdout)

    def test_the_only_write_events_are_the_temporary_its_replace_and_its_removal(self):
        data = self.run_script()
        events = data["events"]
        # fallo de mkdir e io_changed (carpeta cambiada tras el temporal): motivos cerrados y nada creado
        self.assertEqual(data["reasons"], {"mkdir": "io_mkdir", "sprints_created": False, "changed": "io_changed"})
        write = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND
        names = {e["name"] for e in events}
        # Windows publica la creacion con os.rename; POSIX con os.link (y borra despues el temporal enlazado); en los dos
        # el reemplazo es os.replace, que CPython audita como os.rename. La rama POSIX no se ha corrido (sin verificar).
        posix = os.name != "nt"
        allowed = {"open", "os.mkdir", "os.rename", "os.remove", "os.scandir", "os.listdir", "os.chmod"}
        if posix:
            allowed.add("os.link")
        self.assertEqual(names - allowed, set())
        links = [e for e in events if e["name"] == "os.link"]
        self.assertEqual(len(links), 1 if posix else 0)
        for e in links:
            self.assertRegex(os.path.basename(e["args"][0]), TMP_RE)
            self.assertEqual(e["args"][1], "docs/product/cards/c07-login-form.md")
        mkdirs = [e for e in events if e["name"] == "os.mkdir"]
        self.assertEqual([e["args"][0] for e in mkdirs], ["docs", "docs/product", "docs/product/cards"])
        self.assertTrue(all(e["parent_exists"] for e in mkdirs))
        opens = [e for e in events if e["name"] == "open" and isinstance(e["args"][2], int) and e["args"][2] & write]
        for e in opens:
            self.assertRegex(os.path.basename(e["args"][0]), TMP_RE)
            self.assertTrue(e["args"][0].startswith("docs/product/cards/"))
            self.assertTrue(e["args"][2] & os.O_EXCL)
        # creacion, reemplazo, reemplazo fallido (el conflicto se ve antes del temporal) y la carpeta cambiada
        self.assertEqual(len(opens), 4)
        renames = [e for e in events if e["name"] == "os.rename"]
        self.assertEqual(len(renames), 1 if posix else 2)  # Windows: la creacion y el reemplazo; POSIX: solo el reemplazo
        for e in renames:
            self.assertRegex(os.path.basename(e["args"][0]), TMP_RE)
            self.assertEqual(e["args"][1], "docs/product/cards/c07-login-form.md")
        removes = [e for e in events if e["name"] == "os.remove"]
        # el reemplazo fallido y la carpeta cambiada borran solo su temporal; en POSIX tambien la creacion (temporal enlazado)
        self.assertEqual(len(removes), 3 if posix else 2)
        for e in removes:
            self.assertRegex(os.path.basename(e["args"][0]), TMP_RE)

    def test_no_process_network_or_native_events(self):
        for e in self.run_script()["events"]:
            self.assertFalse(e["name"].startswith(("subprocess.", "socket.", "ctypes.", "winreg.", "msvcrt.",
                                                   "_winapi.", "shutil.", "exec", "compile")), e)
            forbidden = ["os.system", "os.exec", "os.spawn", "os.symlink", "os.rmdir", "os.truncate", "os.utime"]
            if os.name == "nt":
                forbidden.append("os.link")   # en POSIX es la publicacion de un archivo nuevo (ver la prueba anterior)
            self.assertNotIn(e["name"], forbidden)

    def test_the_hook_sees_an_extra_write_control(self):
        script = IO_AUDIT_SCRIPT.replace("ARMED[0] = False\nprint",
                                         "os.mkdir(os.path.join(root, 'ctl'))\nARMED[0] = False\nprint")
        self.assertIn("'ctl'", script)
        events = self.run_script(script)["events"]
        self.assertIn("ctl", [e["args"][0] for e in events if e["name"] == "os.mkdir"])


class T7Measure(unittest.TestCase):
    """Fase 13A, T7: `measured_tokens` del sprint y la accion `measure` de next_state (API obligatoria, bad_value cerrado)."""

    def refuse(self, reason, *args, **kw):
        with self.assertRaises(sp.ProductError) as cm:
            sp.next_state(*args, **kw)
        self.assertEqual(cm.exception.reason, reason)
        return cm.exception

    def test_the_sprint_keys_are_the_reference_ones(self):
        self.assertEqual(sorted(sp.SPRINT_KEYS), pr.SPRINT_KEYS)
        self.assertEqual(sorted(sp.MEASURE_KEYS), pr.MEASURE_KEYS)

    def test_a_new_sprint_and_a_started_one_have_no_measure(self):
        base, deps = open_state(("c01", "c02"))
        self.assertEqual(sorted(base["sprints"][0]), pr.SPRINT_KEYS)
        self.assertIsNone(base["sprints"][0]["measured_tokens"])

    def test_measured_tokens_validation(self):
        state, _ = open_state(("c01",))
        for good in (None, 0, 1, 10 ** 13):
            state["sprints"][0]["measured_tokens"] = good
            self.assertEqual(sp.validate_state(state), [], good)
        for bad in (-1, 10 ** 13 + 1, 1.5, "1", True, [], {}):
            state["sprints"][0]["measured_tokens"] = bad
            self.assertEqual(sp.validate_state(state), [("sprint.measured_tokens", "bad_value")], bad)
        # un sprint en planificacion no se mide
        planned, _ = planned_state()
        planned = sp.next_state(planned, "add", key="c01")
        self.assertEqual(sp.validate_state(planned), [])
        planned["sprints"][0]["measured_tokens"] = 5
        self.assertEqual(sp.validate_state(planned), [("sprint.measured_tokens", "bad_value")])
        # la clave es obligatoria
        gone = open_state(("c01",))[0]
        del gone["sprints"][0]["measured_tokens"]
        self.assertIn(("sprint", "bad_keys"), sp.validate_state(gone))

    def test_measure_stores_the_card_measures_and_the_sprint_total(self):
        base, deps = open_state(("c01", "c02"))
        doing = move_doing(base, "c01", deps)
        one = pr.measure_dict(input_tokens=10, output_tokens=5, calls=1, requests=2)
        out = sp.next_state(doing, "measure", measures={"c01": one}, sprint_tokens=15)
        self.assertEqual(out["cards"]["c01"]["measure"], one)
        self.assertIsNone(out["cards"]["c02"]["measure"])
        self.assertEqual(out["sprints"][0]["measured_tokens"], 15)
        self.assertEqual(out["cards"]["c01"]["state"], "doing")
        self.assertEqual(out["cards"]["c01"]["intervals"], doing["cards"]["c01"]["intervals"])
        self.assertIsNone(doing["sprints"][0]["measured_tokens"])          # el original no se muta
        self.assertEqual(sp.validate_state(out), [])
        # idempotente: medir otra vez lo mismo da el mismo estado
        self.assertEqual(sp.next_state(out, "measure", measures={"c01": one}, sprint_tokens=15), out)
        # medir otra vez con una cifra MAYOR reemplaza (la medida es la ultima, no se acumula)
        more = sp.next_state(out, "measure", measures={"c01": pr.measure_dict(input_tokens=11, output_tokens=5, calls=1, requests=2)},
                             sprint_tokens=16)
        self.assertEqual((more["cards"]["c01"]["measure"]["input_tokens"], more["sprints"][0]["measured_tokens"]), (11, 16))
        # una cifra MENOR no baja nada (ronda de correcciones de T7: monotonia por campo)
        again = sp.next_state(out, "measure", measures={"c01": pr.measure_dict(input_tokens=1)}, sprint_tokens=1)
        self.assertEqual(again, out)
        # una lista vacia de tarjetas es valida (nada que medir todavia)
        self.assertEqual(sp.next_state(base, "measure", measures={}, sprint_tokens=0)["sprints"][0]["measured_tokens"], 0)

    def test_measure_needs_an_open_sprint(self):
        planned, _ = planned_state()
        self.refuse("no_open_sprint", planned, "measure", measures={}, sprint_tokens=0)
        planned = sp.next_state(planned, "add", key="c01")
        self.refuse("no_open_sprint", planned, "measure", measures={}, sprint_tokens=0)
        base, deps = open_state(("c01",))
        closed = sp.next_state(base, "close", now=NOW2)
        self.refuse("no_open_sprint", closed, "measure", measures={}, sprint_tokens=0)

    def test_measure_api_is_mandatory_and_bad_value_is_closed(self):
        base, deps = open_state(("c01",))
        good = pr.measure_dict()
        self.refuse("bad_value", base, "measure")
        self.refuse("bad_value", base, "measure", measures={})
        self.refuse("bad_value", base, "measure", sprint_tokens=0)
        for measures in (None, [], (), "x", {"c01": None}, {"c01": {}}, {"c01": dict(good, extra=1)},
                         {"c01": dict(good, calls=-1)}, {"c01": dict(good, calls=True)}, {"c01": dict(good, calls=1.0)},
                         {"c01": dict(good, doubtful=10 ** 13 + 1)}, {"C01": good}, {1: good}, {"c01": [good]}):
            with self.subTest(measures=measures):
                self.refuse("bad_value", base, "measure", measures=measures, sprint_tokens=0)
        for tokens in (None, -1, 1.5, "1", True, 10 ** 13 + 1, [], {}):
            with self.subTest(tokens=tokens):
                self.refuse("bad_value", base, "measure", measures={}, sprint_tokens=tokens)
        self.refuse("unknown_card", base, "measure", measures={"c09": good}, sprint_tokens=0)
        exc = self.refuse("bad_value", base, "measure", measures={"c01": dict(good, calls=-1)}, sprint_tokens=0)
        self.assertNotIn("-1", err_text(exc))

    def test_measure_does_not_touch_anything_else(self):
        base, deps = open_state(("c01", "c02"))
        doing = move_doing(base, "c01", deps)
        out = sp.next_state(doing, "measure", measures={"c01": pr.measure_dict(output_tokens=7)}, sprint_tokens=7)
        for state in (doing, out):
            state["cards"]["c01"]["measure"] = None
            state["sprints"][0]["measured_tokens"] = None
        self.assertEqual(out, doing)

    def test_measure_is_monotone_per_field_against_the_reference(self):
        base, deps = open_state(("c01", "c02"))
        doing = move_doing(base, "c01", deps)
        old = pr.measure_dict(input_tokens=10, output_tokens=5, calls=3, requests=4, wall_seconds=100)
        first = sp.next_state(doing, "measure", measures={"c01": old}, sprint_tokens=15)
        new = pr.measure_dict(input_tokens=2, output_tokens=9, calls=1, requests=7, wall_seconds=50, doubtful=2)
        for tokens in (3, 15, 40):
            with self.subTest(tokens=tokens):
                out = sp.next_state(first, "measure", measures={"c01": new}, sprint_tokens=tokens)
                self.assertEqual(out["cards"]["c01"]["measure"], pr.merge_measure(old, new))
                self.assertEqual(out["sprints"][0]["measured_tokens"], pr.merge_tokens(15, tokens))
                self.assertEqual(sp.validate_state(out), [])
        # una tarjeta sin medida previa toma la nueva tal cual; la que no viene en `measures` no cambia
        out = sp.next_state(first, "measure", measures={"c02": new}, sprint_tokens=15)
        self.assertEqual(out["cards"]["c02"]["measure"], new)
        self.assertEqual(out["cards"]["c01"]["measure"], old)

    def test_start_refuses_a_clock_before_the_last_recorded_instant(self):
        state, deps = planned_state()
        state = sp.next_state(sp.next_state(state, "set_budget", value=100), "set_branch", value="main")
        state = sp.next_state(state, "add", key="c01")
        state["cards"]["c02"]["intervals"] = [["2099-01-01T00:00:00Z", "2099-01-01T01:00:00Z"]]
        self.refuse("bad_timestamp", state, "start", now=NOW, estimates={"c01": 2}, deps=deps)
        out = sp.next_state(state, "start", now="2099-01-01T01:00:00Z", estimates={"c01": 2}, deps=deps)
        self.assertEqual(out["sprints"][0]["state"], "open")


# --- Fase 13B, T1 (B13): remoto configurable en el esquema ---

def remote_problems(mod):
    """Comprueba el contrato de B13 contra el modulo `mod` (el real o un mutante). Devuelve la lista de fallos."""
    out = []

    def check(ok, what):
        if not ok:
            out.append(what)

    def state_with(config):
        data = pr.state_dict()
        data["config"] = config
        return data

    base = {"budget_tokens": None, "cap_days": None, "integration_branch": None}
    check(mod.validate_state(state_with(dict(base))) == [], "13A config valid")
    for good in pr.REMOTES_VALID:
        check(mod.valid_remote(good) is True, "valid_remote %r" % (good,))
        check(mod.validate_state(state_with(dict(base, remote=good))) == [], "state remote %r" % (good,))
    for bad in pr.REMOTES_INVALID:
        check(mod.valid_remote(bad) is False, "invalid_remote %r" % (bad,))
        problems = mod.validate_state(state_with(dict(base, remote=bad)))
        check(problems == [("config.remote", "bad_value")], "state bad remote %r -> %r" % (bad, problems))
    for extra in ("other", "origin2", "Remote", "remotes"):
        check(mod.validate_state(state_with(dict(base, **{extra: "x"}))) != [], "extra key %s" % extra)
        check(mod.validate_state(state_with(dict(base, remote="fork", **{extra: "x"}))) != [],
              "extra key + remote %s" % extra)
    check(mod.validate_state(state_with({"budget_tokens": None, "cap_days": None, "remote": "fork"})) != [],
          "missing key")
    # transiciones; cada llamada valida va en su propio try y registra el motivo
    def attempt(what, fn):
        try:
            return fn()
        except mod.ProductError as exc:
            out.append("%s raises %s" % (what, exc.reason))
            return None

    state = pr.state_dict()
    check(mod.effective_remote(state) == "origin", "effective default")
    for value in pr.REMOTES_VALID:
        out_state = attempt("set_remote %r" % (value,), lambda: mod.next_state(state, "set_remote", value=value))
        if out_state is None:
            continue
        check(out_state["config"] == pr.ref_set_remote(state["config"], value), "set_remote %r" % (value,))
        check(mod.effective_remote(out_state) == value, "effective %r" % (value,))
        back = attempt("origin after %r" % (value,), lambda: mod.next_state(out_state, "set_remote", value="origin"))
        if back is not None:
            check(back == state and "remote" not in back["config"], "origin removes the key after %r" % (value,))
    check(attempt("origin on absent", lambda: mod.next_state(state, "set_remote", value="origin")) == state,
          "origin on absent is a no-op")
    # effective_remote falla cerrado ante una clave invalida
    for bad in ("origin", "Fork", "", None, 5, "1kb"):
        broken = pr.state_dict()
        broken["config"]["remote"] = bad
        try:
            got = mod.effective_remote(broken)
            out.append("effective_remote returns %r for %r" % (got, bad))
        except mod.ProductError as exc:
            check(exc.reason == "invalid_state", "effective_remote reason for %r" % (bad,))
    # valor hostil: una subclase de str con __eq__ que dice ser `origin` no quita la clave ni se acepta
    class Hostile(str):
        def __eq__(self, other):
            return True

        __hash__ = str.__hash__

    keep = mod.next_state(state, "set_remote", value="fork")
    try:
        res = mod.next_state(keep, "set_remote", value=Hostile("x1"))
        out.append("hostile subclass accepted: %r" % (res["config"],))
    except mod.ProductError as exc:
        check(exc.reason == "bad_value", "hostile subclass reason %s" % exc.reason)
    for bad in pr.REMOTES_INVALID:
        if bad == "origin":
            continue
        try:
            mod.next_state(state, "set_remote", value=bad)
            out.append("set_remote accepts %r" % (bad,))
        except mod.ProductError as exc:
            check(exc.reason == "bad_value", "set_remote %r reason %s" % (bad, exc.reason))
    try:
        mod.next_state(state, "set_remote")
        out.append("set_remote without value")
    except mod.ProductError as exc:
        check(exc.reason == "bad_value", "set_remote without value: reason")
    # el original no se muta
    snapshot = pr.state_dict()
    mod.next_state(snapshot, "set_remote", value="fork")
    check(snapshot == pr.state_dict(), "input not mutated")
    # initial_state y serializacion de la 13A
    check(mod.initial_state()["config"] == base, "initial_state unchanged")
    check('"remote"' not in mod.serialize_state(pr.state_dict()), "13A serialization without remote")
    return out


def load_mutant(replacements):
    """Carga una copia de sl_product con las sustituciones de texto (cada ancla debe casar exactamente una vez)."""
    import types
    with open(MODULE_PATH, "r", encoding="ascii") as handle:
        text = handle.read()
    for old, new in replacements:
        if text.count(old) != 1:
            raise AssertionError("mutation anchor not unique: %r (%d)" % (old, text.count(old)))
        text = text.replace(old, new)
    module = types.ModuleType("sl_product_mutant")
    module.__file__ = MODULE_PATH
    exec(compile(text, MODULE_PATH, "exec"), module.__dict__)
    return module


class B13Remote(unittest.TestCase):
    def test_the_contract_holds_for_the_real_module(self):
        self.assertEqual(remote_problems(sp), [])

    def test_valid_remote_matches_the_independent_reference(self):
        for value in pr.REMOTES_VALID + pr.REMOTES_INVALID + ["a" * 32, "a" * 33, "-", "_", "A", "a-"]:
            self.assertEqual(sp.valid_remote(value), pr.ref_remote_ok(value), repr(value))

    def test_set_remote_matches_the_reference(self):
        state = pr.state_dict()
        for value in pr.REMOTES_VALID + ["origin"]:
            out = sp.next_state(state, "set_remote", value=value)
            self.assertEqual(out["config"], pr.ref_set_remote(state["config"], value))
            self.assertEqual(sp.effective_remote(out), pr.ref_effective_remote(out["config"]))

    def test_constants(self):
        self.assertEqual(sp.DEFAULT_REMOTE, "origin")
        self.assertEqual(sp.CONFIG_OPTIONAL_KEYS, ("remote",))
        self.assertEqual(sp.CONFIG_KEYS, ("budget_tokens", "cap_days", "integration_branch"))

    def test_a_13a_product_json_stays_valid_and_serializes_the_same(self):
        state = pr.state_dict()
        text = sp.serialize_state(state)
        self.assertIn(' "config": {"budget_tokens": null, "cap_days": null, "integration_branch": null},\n', text)
        self.assertNotIn("remote", text)
        self.assertEqual(sp.parse_state(text), state)
        self.assertEqual(sp.serialize_state(sp.parse_state(text)), text)
        self.assertEqual(sp.initial_state()["config"],
                         {"budget_tokens": None, "cap_days": None, "integration_branch": None})
        self.assertEqual(sp.validate_state(sp.initial_state()), [])

    def test_a_state_with_a_remote_round_trips(self):
        state = sp.next_state(pr.state_dict(), "set_remote", value="fork")
        text = sp.serialize_state(state)
        self.assertIn(' "config": {"budget_tokens": null, "cap_days": null, "integration_branch": null, '
                      '"remote": "fork"},\n', text)
        self.assertEqual(sp.parse_state(text), state)
        self.assertEqual(sp.serialize_state(sp.parse_state(text)), text)

    def test_a_file_with_a_repeated_or_explicit_origin_remote_is_refused(self):
        text = sp.serialize_state(sp.next_state(pr.state_dict(), "set_remote", value="fork"))
        repeated = text.replace('"remote": "fork"', '"remote": "fork", "remote": "fork"')
        with self.assertRaises(sp.ProductError) as cm:
            sp.parse_state(repeated)
        self.assertEqual(cm.exception.reason, "duplicate_key")
        explicit = text.replace('"remote": "fork"', '"remote": "origin"')
        with self.assertRaises(sp.ProductError) as cm:
            sp.parse_state(explicit)
        self.assertEqual(cm.exception.reason, "invalid_state")
        self.assertEqual(list(cm.exception.problems), [("config.remote", "bad_value")])

    def test_the_problem_does_not_echo_the_value(self):
        data = pr.state_dict()
        data["config"]["remote"] = "SECRET/value"
        self.assertEqual(sp.validate_state(data), [("config.remote", "bad_value")])
        with self.assertRaises(sp.ProductError) as cm:
            sp.next_state(pr.state_dict(), "set_remote", value="SECRET/value")
        self.assertNotIn("SECRET", err_text(cm.exception))

    def test_mutants_are_caught_for_the_expected_reason(self):
        digit = ("(?=[a-z0-9_-]{1,32}\\Z)[a-z][a-z0-9_-]*", "(?=[a-z0-9_-]{1,32}\\Z)[a-z0-9][a-z0-9_-]*")
        slash = ("(?=[a-z0-9_-]{1,32}\\Z)[a-z][a-z0-9_-]*", "(?=[a-z0-9_/-]{1,32}\\Z)[a-z][a-z0-9_/-]*")
        upper = ("(?=[a-z0-9_-]{1,32}\\Z)[a-z][a-z0-9_-]*", "(?=[A-Za-z0-9_-]{1,32}\\Z)[A-Za-z][A-Za-z0-9_-]*")
        mutants = {
            "drops the distinct-from-origin rule": ([
                ("    return value != DEFAULT_REMOTE and value not in _WINDOWS_DEVICES",
                 "    return value not in _WINDOWS_DEVICES")], "valid_remote"),
            "admits a leading digit": ([digit], "invalid_remote '1kb'"),
            "admits a slash": ([slash], "invalid_remote 'a/b'"),
            "accepts uppercase": ([upper], "invalid_remote 'Origin'"),
            "admits null": ([
                ("    if type(value) is not str or REMOTE_RE.fullmatch(value) is None:\n        return False",
                 "    if value is None:\n        return True\n"
                 "    if type(value) is not str or REMOTE_RE.fullmatch(value) is None:\n        return False")],
                "invalid_remote None"),
            "admits another extra key": ([
                ("set(config) not in (set(CONFIG_KEYS), set(CONFIG_KEYS) | set(CONFIG_OPTIONAL_KEYS))",
                 "not set(CONFIG_KEYS) <= set(config)")], "extra key"),
            "ignores the device names": ([("value not in _WINDOWS_DEVICES", "True")], "invalid_remote 'con'"),
            "origin keeps the key": ([
                ('            config.pop("remote", None)', '            config["remote"] = value')],
                "origin after"),
            "no bad_value for an invalid remote": ([
                ('            if not valid_remote(value):\n                _fail("bad_value")\n', "")],
                "reason invalid_state"),
            "effective_remote does not fail closed": ([
                ('    if not valid_remote(config["remote"]):\n        _fail("invalid_state", [("config.remote", "bad_value")])\n', "")],
                "effective_remote returns"),
            "set_remote trusts __eq__ of a subclass": ([
                ("if type(value) is str and value == DEFAULT_REMOTE:", "if value == DEFAULT_REMOTE:")],
                "hostile subclass"),
        }
        for name, (replacements, expected) in mutants.items():
            with self.subTest(mutant=name):
                mutant = load_mutant(replacements)
                found = remote_problems(mutant)
                self.assertTrue(any(expected in item for item in found), (name, expected, found[:5]))


class C18PointsDone(unittest.TestCase):
    """c18, T1: `points_done` es la fuente unica de los puntos terminados de un sprint."""

    def mixed(self):
        """Sprint 1 abierto con c01 done (2), c02 doing (2) y c03 todo (2)."""
        state, deps = open_state(("c01", "c02", "c03"))
        state = move_doing(state, "c01", deps)
        state = sp.next_state(state, "move", key="c01", to="done", now=NOW2, deps=deps)
        state = move_doing(state, "c02", deps, now=NOW2)
        return state, deps

    def test_counts_only_done_cards_of_the_sprint(self):
        state, _ = self.mixed()
        self.assertEqual(sp.points_done(state, 1), 2)

    def test_other_sprints_and_empty_sprints_count_zero(self):
        state, _ = self.mixed()
        self.assertEqual(sp.points_done(state, 2), 0)
        self.assertEqual(sp.points_done(sp.initial_state(), 1), 0)

    def test_points_none_counts_zero(self):
        state, _ = self.mixed()
        state["cards"]["c01"]["points"] = None
        self.assertEqual(sp.points_done(state, 1), 0)

    def test_a_done_card_of_another_sprint_is_not_counted(self):
        state, _ = self.mixed()
        state["cards"]["c01"]["sprint"] = 2
        self.assertEqual(sp.points_done(state, 1), 0)
        self.assertEqual(sp.points_done(state, 2), 2)

    def test_it_does_not_modify_the_state(self):
        import copy
        state, _ = self.mixed()
        before = copy.deepcopy(state)
        sp.points_done(state, 1)
        self.assertEqual(state, before)

    def test_close_leaves_the_same_points_done_and_the_same_bytes(self):
        import copy
        state, _ = self.mixed()
        closed = sp.next_state(state, "close", now="2026-12-12T10:00:00Z")
        expected = copy.deepcopy(state)
        for key in ("c02", "c03"):
            entry = expected["cards"][key]
            entry["intervals"] = closed["cards"][key]["intervals"]
            entry["state"], entry["sprint"], entry["points"] = "backlog", None, None
        live = expected["sprints"][0]
        live["state"], live["closed"], live["points_done"] = "closed", "2026-12-12T10:00:00Z", 2
        self.assertEqual(closed["sprints"][0]["points_done"], sp.points_done(state, 1))
        self.assertEqual(sp.serialize_state(closed), sp.serialize_state(expected))

    def test_a_mutant_counting_doing_too_is_detected(self):
        state, _ = self.mixed()
        mutant = load_mutant([('entry["state"] == "done" and entry["sprint"] == n',
                               'entry["state"] in ("done", "doing") and entry["sprint"] == n')])
        self.assertEqual(mutant.points_done(state, 1), 4)
        self.assertNotEqual(mutant.points_done(state, 1), sp.points_done(state, 1))
        closed = mutant.next_state(state, "close", now="2026-12-12T10:00:00Z")
        self.assertNotEqual(closed["sprints"][0]["points_done"], 2)


class C19Lookalikes(unittest.TestCase):
    def test_every_space_but_the_plain_one_is_flagged(self):
        for n in [0x00A0, 0x1680] + list(range(0x2000, 0x200B)) + [0x202F, 0x205F, 0x3000]:
            self.assertEqual(sp.lookalike_indexes("a" + chr(n) + "b"), {1}, hex(n))
        self.assertEqual(sp.lookalike_indexes("a b"), set())

    def test_only_a_mark_that_follows_another_mark_is_flagged(self):
        mark = "\u030d"
        self.assertEqual(sp.lookalike_indexes("a" + mark), set())
        self.assertEqual(sp.lookalike_indexes("a" + mark * 4), {2, 3, 4})
        self.assertEqual(sp.lookalike_indexes("a" + mark + "b" + mark), set())
        self.assertEqual(sp.lookalike_indexes("a\u0488" + mark), {2})
        self.assertEqual(sp.lookalike_indexes("a\u0903" + mark), {2})
        self.assertEqual(sp.lookalike_indexes(mark + mark), {0, 1})

    def test_a_mark_at_index_zero_has_no_base_and_is_flagged(self):
        self.assertEqual(sp.lookalike_indexes("\u0301Login"), {0})
        self.assertEqual(sp.lookalike_indexes("\u0301"), {0})
        self.assertEqual(sp.lookalike_indexes("\u0488x"), {0})
        self.assertEqual(sp.lookalike_indexes("\u0903x"), set())
        mutant = load_mutant([("    out = set()\n    prev_mark = True", "    out = set()\n    prev_mark = False")])
        self.assertEqual(mutant.lookalike_indexes("\u0301Login"), set())

    def test_a_mark_after_each_hidden_char_is_not_stacked(self):
        text = "a" + ("\u0301\u200d") * 50
        self.assertEqual(sp.lookalike_indexes(text), set())

    def test_empty_and_plain_text(self):
        self.assertEqual(sp.lookalike_indexes(""), set())
        self.assertEqual(sp.lookalike_indexes("Hola, mundo 123"), set())

    def test_has_hidden_chars_does_not_change(self):
        for c in ("\u00a0", "\u3000", "\u030d"):
            self.assertFalse(sp.has_hidden_chars("a" + c + c))


if __name__ == "__main__":
    unittest.main()
