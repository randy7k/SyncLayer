"""Pruebas de tools/sl_dash.py (tarjeta c18, T2): datos puros del Dashboard del proyecto."""

import ast
import copy
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import product_ref as pr  # noqa: E402
import sl_dash as sd  # noqa: E402
import sl_product as sp  # noqa: E402

MODULE_PATH = os.path.join(ROOT, "tools", "sl_dash.py")
MARK = "zqxmark"
NOW = "2026-12-24T12:00:00Z"
START = "2026-12-20T10:00:00Z"


def entry(**over):
    base = {"slug": "login-form", "state": "backlog", "sprint": None, "points": None, "id": None,
            "intervals": [], "measure": None, "release": None}
    base.update(over)
    return base


def card(title, estimate=3, priority=2, **extra):
    out = {"title": title, "estimate": estimate, "priority": priority}
    out.update(extra)
    return out


def sprint_closed():
    return pr.sprint_dict(n=1, state="closed", started="2026-12-10T10:00:00Z", closed="2026-12-18T10:00:00Z",
                          committed=["c01"], points_committed=3, points_done=3, budget_tokens=100, measured_tokens=50)


def sprint_open(**over):
    base = dict(n=2, state="open", started=START, committed=["c02", "c03", "c04"], points_committed=8,
                budget_tokens=1000, cap_days=5, measured_tokens=40)
    base.update(over)
    return pr.sprint_dict(**base)


def full_state():
    st = pr.state_dict()
    st["cards"] = {
        "c01": entry(state="done", sprint=1, points=3, release="1.0.0"),
        "c02": entry(state="done", sprint=2, points=5),
        "c03": entry(state="doing", sprint=2),
        "c04": entry(state="todo", sprint=2),
        "c05": entry(state="backlog"),
        "c06": entry(state="cancelled"),
    }
    st["sprints"] = [sprint_closed(), sprint_open()]
    st["releases"] = [{"version": "1.0.0", "date": "2026-12-18", "cards": ["c01"]}]
    st["config"]["integration_branch"] = "main"
    return st


def full_cards():
    return dict((k, card("Title " + k, estimate=1 + i, priority=1 + i % 3, description=MARK, criteria=[MARK],
                         slug=MARK + "-" + k, branch="card/" + MARK, requirement=MARK, dependencies=[MARK]))
                for i, k in enumerate(("c01", "c02", "c03", "c04", "c05", "c06", "c07")))


FULL_ORDER = [("c07", "nueva"), ("c05", "backlog"), ("c04", "todo"), ("c03", "doing"), ("c02", "done"), ("c01", "done"),
              ("c06", "cancelled")]


def args(**over):
    base = dict(state_status="ok", state=full_state(), prd_status="ok", cards=full_cards(), order=list(FULL_ORDER),
                problems=["tarjeta c04: algo"], blocked=["c04"], cancel_blocked=[],
                figures={"tokens_spent": 40, "measured": True, "cap_expired": False, "next": ("c04", "Tarjeta"),
                         "new": ["c07"], "records": [1]},
                board="configured", now=NOW, card_files=7)
    base.update(over)
    return base


def run(**over):
    return sd.build(**args(**over))


class Shape(unittest.TestCase):
    def test_top_level_keys_are_exact(self):
        self.assertEqual(tuple(run()), sd.TOP_KEYS)

    def test_sprint_and_card_keys_are_exact(self):
        out = run()
        self.assertEqual(tuple(out["sprint"]), sd.SPRINT_KEYS)
        self.assertEqual(sd.SPRINT_KEYS, ("n", "tokens_spent", "measured", "tokens_note", "budget_tokens", "points_committed",
                                          "points_done", "days_used", "cap_days", "cap_expired", "integration_branch_set",
                                          "cards_total", "columns"))
        self.assertEqual(tuple(out["doing"][0]), sd.CARD_KEYS)
        for group in (out["upcoming"]["backlog"], out["upcoming"]["todo"], out["upcoming"]["new"], out["done"]["cards"],
                      out["sprint"]["columns"]["todo"]):
            for item in group:
                self.assertEqual(tuple(item), sd.CARD_KEYS)

    def test_counts_keys_are_exact_in_every_status(self):
        for status in ("ok", "absent", "invalid", "internal"):
            out = run(state_status=status, state=None if status != "ok" else full_state())
            self.assertEqual(tuple(out["counts"]), sd.COUNT_KEYS)

    def test_the_constants(self):
        self.assertEqual(sd.STATE_STATUSES, ("ok", "absent", "invalid", "internal"))
        self.assertEqual(sd.APPROVAL_STATUSES, ("draft", "approved", "changed"))
        self.assertEqual(sd.CARDS_STATUSES, ("ok", "absent", "unreadable"))
        self.assertEqual(sd.PLANNED_KEYS, ("n", "cards", "points_estimated", "cards_total"))
        self.assertEqual(sd.COUNT_KEYS[:2], ("card_files", "cards_status"))
        self.assertEqual(sd.TOP_KEYS[3:5], ("prd", "prd_approval"))
        self.assertEqual(sd.BOARD_STATUSES, ("configured", "not_configured"))
        self.assertEqual(sd.TOP_KEYS[0], "valid")
        self.assertEqual(sd.ERROR_REASONS, ("bad_input", "bad_state"))
        self.assertEqual(sd.NEXT_KEYS, ("key", "label", "title", "blocked"))
        self.assertEqual(sd.FIGURE_KEYS, ("tokens_spent", "measured", "cap_expired", "next", "new", "records"))

    def test_next_keys_are_exact(self):
        self.assertEqual(tuple(run()["upcoming"]["next"]), sd.NEXT_KEYS)

    def test_the_constants_are_tied_to_sl_cli(self):
        try:
            import sl_cli as sc
        except ImportError:
            self.skipTest("sl_cli no se puede importar")
        self.assertEqual(sd.NEW, sc.BOARD_NEW)
        self.assertEqual(sd.COLUMNS, tuple(sc.BOARD_COLUMNS))
        st = full_state()
        live = [i for i in st["sprints"] if i["state"] == "open"][0]
        for column, label in (("doing", "En curso"), ("todo", "Tarjeta")):
            an = {"entries": {"c09": {"state": column, "sprint": live["n"]}}, "valid": {"c09": {"dependencies": [],
                                                                                              "priority": 1}},
                  "blocked": []}
            got = sc._sprint_pick(live, an)
            self.assertEqual(got[1], label)
            self.assertIn(got[1], sd.NEXT_LABELS)
        self.assertEqual(set(sd.NEXT_LABELS), {"En curso", "Tarjeta"})

    def test_the_output_is_json_serializable(self):
        json.dumps(run())


class Groups(unittest.TestCase):
    def test_doing_and_upcoming_follow_the_given_order(self):
        out = run()
        self.assertEqual([c["key"] for c in out["doing"]], ["c03"])
        self.assertEqual([c["key"] for c in out["upcoming"]["backlog"]], ["c05"])
        self.assertEqual([c["key"] for c in out["upcoming"]["todo"]], ["c04"])
        self.assertEqual([c["key"] for c in out["upcoming"]["new"]], ["c07"])
        self.assertEqual(out["upcoming"]["next"], {"key": "c04", "label": "Tarjeta", "title": "Title c04",
                                                    "blocked": False})

    def test_done_has_cards_sprints_and_releases(self):
        out = run()
        self.assertEqual([c["key"] for c in out["done"]["cards"]], ["c02", "c01"])
        self.assertEqual(out["done"]["sprints"], [{"n": 1, "started": "2026-12-10T10:00:00Z",
                                                   "closed": "2026-12-18T10:00:00Z", "points_committed": 3,
                                                   "points_done": 3, "budget_tokens": 100, "measured_tokens": 50,
                                                   "record": True}])
        self.assertEqual(out["done"]["releases"], [{"version": "1.0.0", "date": "2026-12-18", "cards": ["c01"]}])

    def test_the_record_flag_follows_the_records(self):
        self.assertFalse(run(figures=dict(args()["figures"], records=[]))["done"]["sprints"][0]["record"])

    def test_cancelled_cards_only_count(self):
        out = run()
        text = json.dumps(out)
        self.assertNotIn("c06", text)
        self.assertEqual(out["counts"]["cancelled"], 1)

    def test_card_fields(self):
        out = run()
        self.assertEqual(out["doing"][0], {"key": "c03", "title": "Title c03", "state": "doing", "points": None,
                                           "estimate": 3, "priority": 3, "blocked": False})
        self.assertEqual(out["upcoming"]["todo"][0]["blocked"], True)   # la marca de la tarjeta es la de `blocked`
        self.assertEqual(out["done"]["cards"][0]["points"], 5)
        self.assertEqual(out["upcoming"]["new"][0]["points"], None)
        self.assertEqual(out["upcoming"]["new"][0]["state"], "nueva")

    def test_counts(self):
        counts = run()["counts"]
        self.assertEqual(counts, {"card_files": 7, "cards_status": "ok", "admitted": 6, "backlog": 1, "todo": 1, "doing": 1, "done": 2,
                                  "cancelled": 1, "new": 1, "blocked": 1, "problems": 1, "sprint_message": None})

    def test_planned(self):
        st = full_state()
        st["sprints"] = [sprint_closed(), pr.sprint_dict(n=2, state="planning", committed=["c04", "c05"])]
        st["cards"]["c04"]["sprint"] = 2
        st["cards"]["c05"] = entry(state="todo", sprint=2)
        st["cards"]["c02"]["sprint"] = 1
        st["cards"]["c03"] = entry(state="backlog")
        out = run(state=st, order=[("c07", "nueva"), ("c03", "backlog"), ("c05", "todo"), ("c04", "todo"),
                                   ("c02", "done"), ("c01", "done"), ("c06", "cancelled")],
                  figures=dict(args()["figures"], next=None))
        self.assertIsNone(out["sprint"])
        self.assertEqual(out["planned"]["n"], 2)
        self.assertEqual(out["counts"]["sprint_message"], sd.MSG_NO_SPRINT)
        self.assertEqual([c["key"] for c in out["planned"]["cards"]], ["c05", "c04"])
        self.assertEqual(out["planned"]["points_estimated"], 5 + 4)
        self.assertEqual(tuple(out["planned"]), sd.PLANNED_KEYS)
        self.assertEqual(out["planned"]["cards_total"], 2)

    def test_cards_total_counts_the_admitted_cards_of_the_sprint_even_without_a_valid_card(self):
        order = [t for t in FULL_ORDER if t[0] != "c03"]
        cards = full_cards()
        del cards["c03"]
        out = run(order=order, cards=cards, figures=dict(args()["figures"], next=None), card_files=7)
        self.assertEqual(out["sprint"]["cards_total"], 3)             # c02, c03 y c04 de product.json
        self.assertEqual(sum(len(v) for v in out["sprint"]["columns"].values()), 2)

    def test_a_tarjeta_is_blocked_without_an_integration_branch(self):
        st = full_state()
        st["config"]["integration_branch"] = None
        out = run(state=st)
        self.assertFalse(out["sprint"]["integration_branch_set"])
        self.assertEqual(out["upcoming"]["next"], {"key": "c04", "label": "Tarjeta", "title": "Title c04", "blocked": True})
        self.assertTrue(run()["sprint"]["integration_branch_set"])
        out = run(state=st, figures=dict(args()["figures"], next=("c03", "En curso")), blocked=[], cancel_blocked=[])
        self.assertTrue(out["upcoming"]["next"]["blocked"])
        out = run(state=st, figures=dict(args()["figures"], next=None))
        self.assertIsNone(out["upcoming"]["next"])

    def test_prd_approval_and_cards_status_pass_through(self):
        out = run(prd_approval="changed", cards_status="unreadable")
        self.assertEqual((out["prd_approval"], out["counts"]["cards_status"]), ("changed", "unreadable"))
        self.assertIsNone(run()["prd_approval"])
        self.assertEqual(run(state_status="invalid", state=None, cards_status="absent")["counts"]["cards_status"], "absent")

    def test_no_planned_with_an_open_sprint(self):
        self.assertIsNone(run()["planned"])

    def test_next_can_be_none(self):
        fig = dict(args()["figures"], next=None)
        self.assertIsNone(run(figures=fig)["upcoming"]["next"])
        self.assertIsNone(run(figures=dict(fig, next=(None, None)))["upcoming"]["next"])

    def test_next_with_a_broken_card_file_keeps_the_dashboard_valid(self):
        order = [t for t in FULL_ORDER if t[0] != "c03"]
        cards = full_cards()
        del cards["c03"]
        out = run(order=order, cards=cards, figures=dict(args()["figures"], next=("c03", "En curso")),
                  problems=["tarjeta c03: archivo"], blocked=["c03", "c04"],
                  cancel_blocked=["c03"], card_files=7)
        self.assertTrue(out["valid"])
        self.assertEqual(out["upcoming"]["next"], {"key": "c03", "label": "En curso", "title": None, "blocked": True})
        self.assertEqual([c["key"] for c in out["upcoming"]["todo"]], ["c04"])
        self.assertEqual([c["key"] for c in out["upcoming"]["backlog"]], ["c05"])
        self.assertEqual([c["key"] for c in out["done"]["cards"]], ["c02", "c01"])
        self.assertIsNotNone(out["sprint"])
        self.assertEqual(out["counts"]["blocked"], 2)
        # un archivo roto es un archivo de tarjeta: `card_files` es len(recs) de `_cards_load`, no el numero de tarjetas validas
        self.assertEqual(out["counts"]["card_files"], 7)
        self.assertEqual(len(out["doing"]) + len(out["upcoming"]["backlog"]) + len(out["upcoming"]["todo"])
                         + len(out["upcoming"]["new"]) + len(out["done"]["cards"]), 5)

    def nxt(self, key, label, **over):
        return run(figures=dict(args()["figures"], next=(key, label)), **over)["upcoming"]["next"]

    def test_a_doing_card_with_only_a_content_problem_is_not_blocked(self):
        # `sprint next` imprime `En curso` y sale 0 cuando el problema es de contenido (esta en blocked, no en cancel_blocked)
        got = self.nxt("c03", "En curso", blocked=["c03"], cancel_blocked=[])
        self.assertEqual(got, {"key": "c03", "label": "En curso", "title": "Title c03", "blocked": False})

    def test_a_doing_card_in_cancel_blocked_is_blocked_and_keeps_its_title(self):
        got = self.nxt("c03", "En curso", blocked=["c03"], cancel_blocked=["c03"])
        self.assertEqual(got, {"key": "c03", "label": "En curso", "title": "Title c03", "blocked": True})

    def test_a_doing_card_with_a_broken_file_is_blocked_even_outside_cancel_blocked(self):
        order = [t for t in FULL_ORDER if t[0] != "c03"]
        cards = full_cards()
        del cards["c03"]
        got = self.nxt("c03", "En curso", order=order, cards=cards, blocked=[], cancel_blocked=[], card_files=7)
        self.assertEqual(got, {"key": "c03", "label": "En curso", "title": None, "blocked": True})

    def test_a_tarjeta_is_never_blocked(self):
        for blocked, cancel in (([], []), (["c04"], []), (["c04"], ["c04"])):
            got = self.nxt("c04", "Tarjeta", blocked=blocked, cancel_blocked=cancel)
            self.assertFalse(got["blocked"], (blocked, cancel))
            self.assertEqual(got["title"], "Title c04")

    def test_a_tarjeta_that_is_not_a_valid_card_is_bad_input(self):
        order = [t for t in FULL_ORDER if t[0] != "c04"]
        cards = full_cards()
        del cards["c04"]
        with self.assertRaises(sd.DashError):
            self.nxt("c04", "Tarjeta", order=order, cards=cards)

    def test_next_needs_an_open_sprint(self):
        st = full_state()
        st["sprints"] = [sprint_closed()]
        for value in (("c04", "Tarjeta"), ("c03", "En curso")):
            with self.assertRaises(sd.DashError) as ctx:
                run(state=st, figures=dict(args()["figures"], next=value))
            self.assertEqual(ctx.exception.reason, "bad_input")
        for value in (None, (None, None)):
            out = run(state=st, figures=dict(args()["figures"], next=value))
            self.assertIsNone(out["upcoming"]["next"])

    def test_next_with_a_planning_sprint_is_bad_input(self):
        st = full_state()
        st["sprints"] = [sprint_closed(), pr.sprint_dict(n=2, state="planning", committed=["c04"])]
        with self.assertRaises(sd.DashError):
            run(state=st)

    def test_next_not_blocked_when_listed_and_clean(self):
        out = run(blocked=[])
        self.assertFalse(out["upcoming"]["next"]["blocked"])
        self.assertEqual(out["upcoming"]["next"]["title"], "Title c04")

    def test_blocked_counts_distinct_keys_even_without_a_card(self):
        self.assertEqual(run(blocked=["c04", "c04", "c99"])["counts"]["blocked"], 2)

    def test_card_files_is_the_given_number_in_every_mode(self):
        # len(recs) de `_cards_load`: no sale de las tarjetas validas ni de ningun analisis (con estado ausente o invalido tampoco)
        self.assertEqual(run(card_files=0)["counts"]["card_files"], 0)
        self.assertEqual(run(card_files=99)["counts"]["card_files"], 99)
        for status in ("absent", "invalid"):
            self.assertEqual(run(state_status=status, state=None, card_files=99)["counts"]["card_files"], 99)

    def test_problems_pass_through(self):
        self.assertEqual(run(problems=["a", "b"])["problems"], ["a", "b"])

    def test_prd_board_and_generated(self):
        out = run(prd_status="invalid", board="not_configured")
        self.assertEqual((out["prd"], out["board"], out["generated"]), ("invalid", "not_configured", NOW))
        self.assertTrue(out["valid"])
        self.assertIsNone(out["message"])


class Sprint(unittest.TestCase):
    def test_open_sprint_figures(self):
        s = run()["sprint"]
        self.assertEqual((s["n"], s["tokens_spent"], s["budget_tokens"], s["points_committed"], s["points_done"],
                          s["days_used"], s["cap_days"], s["cap_expired"]), (2, 40, 1000, 8, 5, 4, 5, False))
        self.assertEqual(s["tokens_note"], sd.MSG_TOKENS_STALE)
        self.assertIs(s["measured"], True)
        self.assertEqual(s["cards_total"], 3)
        self.assertIs(run(figures=dict(args()["figures"], measured=False))["sprint"]["measured"], False)

    def test_columns(self):
        cols = run()["sprint"]["columns"]
        self.assertEqual(tuple(cols), ("todo", "doing", "done"))
        self.assertEqual([c["key"] for c in cols["todo"]], ["c04"])
        self.assertEqual([c["key"] for c in cols["doing"]], ["c03"])
        self.assertEqual([c["key"] for c in cols["done"]], ["c02"])

    def test_points_done_comes_from_sl_product(self):
        st = full_state()
        self.assertEqual(run()["sprint"]["points_done"], sp.points_done(st, 2))

    def test_no_cap_and_no_budget_are_none(self):
        st = full_state()
        st["sprints"][1]["cap_days"] = None
        st["sprints"][1]["budget_tokens"] = None
        s = run(state=st, figures=dict(args()["figures"], cap_expired=False))["sprint"]
        self.assertIsNone(s["cap_days"])
        self.assertIsNone(s["budget_tokens"])

    def test_cap_expired_passes_through(self):
        for value in (True, False, None):
            self.assertIs(run(figures=dict(args()["figures"], cap_expired=value))["sprint"]["cap_expired"], value)

    def test_tokens_are_the_given_figure(self):
        self.assertEqual(run(figures=dict(args()["figures"], tokens_spent=12345))["sprint"]["tokens_spent"], 12345)

    def test_days_used_uses_now(self):
        self.assertEqual(run(now="2026-12-20T10:00:00Z")["sprint"]["days_used"], 0)
        self.assertEqual(run(now="2026-12-26T09:59:59Z")["sprint"]["days_used"], 5)


class NoSprint(unittest.TestCase):
    def test_no_sprint_gives_none_and_the_message(self):
        st = full_state()
        st["sprints"] = [sprint_closed()]
        out = run(state=st, figures=dict(args()["figures"], next=None))
        self.assertIsNone(out["sprint"])
        self.assertEqual(out["counts"]["sprint_message"], sd.MSG_NO_SPRINT)
        self.assertTrue(out["valid"])
        self.assertIsNone(out["message"])

    def test_the_other_groups_stay(self):
        st = full_state()
        st["sprints"] = [sprint_closed()]
        out = run(state=st, figures=dict(args()["figures"], next=None))
        self.assertEqual([c["key"] for c in out["upcoming"]["backlog"]], ["c05"])
        self.assertEqual([c["key"] for c in out["done"]["cards"]], ["c02", "c01"])
        self.assertEqual(len(out["done"]["sprints"]), 1)

    def test_empty_product(self):
        st = pr.state_dict()
        st["cards"] = {}
        out = sd.build("ok", st, "absent", {}, [], [], [], [], {"tokens_spent": 0, "cap_expired": False, "next": None,
                                                              "new": [], "records": [], "measured": False}, "not_configured", NOW, 0)
        self.assertIsNone(out["sprint"])
        self.assertEqual(out["counts"]["admitted"], 0)
        self.assertEqual(out["doing"], [])


class Invalid(unittest.TestCase):
    def check(self, status):
        out = run(state_status=status, state=None, order=[], figures=None, problems=None, blocked=None,
                  cancel_blocked=None)
        self.assertFalse(out["valid"])
        self.assertEqual(out["state_status"], status)
        self.assertEqual(out["message"], sd.MESSAGES[status])
        self.assertIsNone(out["sprint"])
        self.assertIsNone(out["planned"])
        self.assertEqual(out["doing"], [])
        self.assertEqual(out["done"], {"cards": [], "sprints": [], "releases": []})
        self.assertEqual(out["upcoming"], {"backlog": [], "next": None, "todo": [], "new": []})
        self.assertEqual(out["problems"], [])
        self.assertEqual(out["prd"], "ok")
        self.assertEqual(out["board"], "configured")
        self.assertEqual(out["generated"], NOW)
        self.assertEqual(out["counts"]["card_files"], 7)
        self.assertEqual(tuple(out), sd.TOP_KEYS)
        for name in sd.COUNT_KEYS:
            if name not in ("card_files", "cards_status"):
                self.assertIn(out["counts"][name], (0, None), name)

    def test_absent(self):
        self.check("absent")

    def test_invalid(self):
        self.check("invalid")

    def test_internal(self):
        self.check("internal")
        self.assertNotEqual(sd.MESSAGES["internal"], sd.MESSAGES["invalid"])
        self.assertNotIn("restaura", sd.MESSAGES["internal"])        # no manda a tocar el archivo

    def test_the_messages_are_distinct_fixed_texts(self):
        self.assertEqual(set(sd.MESSAGES), {"absent", "invalid", "internal"})
        self.assertEqual(len(set(sd.MESSAGES.values())), 3)
        for text in sd.MESSAGES.values():
            self.assertTrue(text.isascii())

    def test_a_broken_state_is_ignored_when_not_ok(self):
        out = run(state_status="invalid", state={"cards": 1})
        self.assertFalse(out["valid"])

    def test_prd_invalid_with_a_valid_state_still_builds(self):
        out = run(prd_status="invalid")
        self.assertTrue(out["valid"])
        self.assertEqual(out["prd"], "invalid")


class Days(unittest.TestCase):
    def test_boundaries(self):
        cases = [("2026-12-20T10:00:00Z", 0), ("2026-12-21T09:59:59Z", 0), ("2026-12-21T10:00:00Z", 1),
                 ("2026-12-25T09:59:59Z", 4), ("2026-12-25T10:00:00Z", 5), ("2026-12-25T10:00:01Z", 5),
                 ("2027-12-20T10:00:00Z", 365)]
        for now, expected in cases:
            self.assertEqual(sd.days_used(START, now), expected, now)

    def test_a_clock_before_the_start_gives_zero(self):
        self.assertEqual(sd.days_used(START, "2026-12-01T00:00:00Z"), 0)

    def test_text_that_does_not_parse_gives_none(self):
        for bad in (None, 5, "", "nope", "2026-12-20", "2026-12-20T10:00:00", "2026-13-20T10:00:00Z",
                    "0000-01-01T00:00:00Z", ["x"], True):
            self.assertIsNone(sd.days_used(bad, NOW), bad)
            self.assertIsNone(sd.days_used(START, bad), bad)

    def test_valid_instant_requires_the_exact_padded_ascii_form(self):
        self.assertTrue(sd.valid_instant("2099-01-04T01:02:03Z"))
        for bad in ("2099-1-4T1:2:3Z", "2099-01-4T01:02:03Z", "2099-01-04T1:02:03Z", " 2099-01-04T01:02:03Z",
                    "2099-01-04T01:02:03Z\n", "\uff12\uff10\uff19\uff19-01-04T01:02:03Z", "2099-01-04T01:02:03z"):
            with self.subTest(text=bad):
                self.assertFalse(sd.valid_instant(bad))
                self.assertIsNone(sd.days_used(bad, NOW))
        with self.assertRaises(sd.DashError):
            sd.build("absent", None, "absent", {}, [], [], [], [], None, "not_configured", "2099-1-4T1:2:3Z", 0)

    def test_near_the_max_year_it_stays_an_int_unlike_the_cap_check(self):
        import sl_cli as sc
        late = "9999-12-31T00:00:00Z"
        self.assertEqual(sd.days_used(late, late), 0)
        self.assertIs(type(sd.days_used(late, late)), int)
        self.assertIsNone(sc._sprint_cap_expired({"cap_days": 5, "started": late}, late))

    def test_it_returns_an_int(self):
        self.assertIs(type(sd.days_used(START, NOW)), int)

    def test_it_matches_the_cap_boundary_of_sl_cli(self):
        import sl_cli as sc
        base = sc.datetime.datetime.strptime(START, "%Y-%m-%dT%H:%M:%SZ")
        for cap in (1, 2, 5, 30):
            for offset in (-86401, -1, 0, 1, 3600, 86399, 86400, 86401, 5 * 86400 - 1, 5 * 86400, 5 * 86400 + 1,
                           cap * 86400 - 1, cap * 86400, cap * 86400 + 1, 100 * 86400):
                now = (base + sc.datetime.timedelta(seconds=offset)).strftime("%Y-%m-%dT%H:%M:%SZ")
                live = {"cap_days": cap, "started": START}
                self.assertEqual(sd.days_used(START, now) >= cap, sc._sprint_cap_expired(live, now), (cap, offset))


class Marker(unittest.TestCase):
    def test_nothing_from_a_card_body_reaches_the_output(self):
        st = full_state()
        for e in st["cards"].values():
            e["slug"] = MARK + "-slug"
            e["id"] = MARK + "-id"
            e["intervals"] = [{"opened": MARK + "-iv"}]
            e["measure"] = {"note": MARK + "-me"}
        st["config"]["integration_branch"] = MARK + "-branch"
        out = run(state=st)
        self.assertNotIn(MARK, repr(out))

    def test_only_the_whitelisted_card_fields_are_read(self):
        cards = full_cards()
        for c in cards.values():
            c["id"] = MARK
            c["status"] = MARK
        self.assertNotIn(MARK, repr(run(cards=cards)))

    def test_the_title_does_come_out_as_is(self):
        cards = full_cards()
        cards["c03"]["title"] = "hostil \u202e " + MARK
        self.assertIn(MARK, repr(run(cards=cards)["doing"]))


class Untouched(unittest.TestCase):
    def test_arguments_are_not_modified(self):
        a = args()
        before = copy.deepcopy(a)
        sd.build(**a)
        self.assertEqual(a, before)

    def test_arguments_are_not_modified_when_not_ok(self):
        a = args(state_status="invalid", state=None)
        before = copy.deepcopy(a)
        sd.build(**a)
        self.assertEqual(a, before)

    def test_the_output_does_not_alias_the_input(self):
        a = args()
        before = copy.deepcopy(a)
        out = sd.build(**a)
        out["problems"].append("x")
        out["done"]["releases"][0]["cards"].append("c99")
        out["doing"][0]["title"] = "changed"
        self.assertEqual(a, before)

    def test_it_is_deterministic(self):
        self.assertEqual(run(), run())


class Errors(unittest.TestCase):
    def bad(self, reason=None, **over):
        with self.assertRaises(sd.DashError) as ctx:
            run(**over)
        self.assertIn(ctx.exception.reason, sd.ERROR_REASONS)
        if reason is not None:
            self.assertEqual(ctx.exception.reason, reason)
        self.assertEqual(str(ctx.exception), sd._ERROR_TEXT[ctx.exception.reason])
        self.assertNotIn(MARK, str(ctx.exception))
        self.assertTrue(isinstance(ctx.exception, ValueError))
        return ctx.exception

    def test_bad_common_inputs(self):
        self.bad("bad_input", state_status="nope")
        self.bad("bad_input", state_status=None)
        self.bad("bad_input", prd_status="nope")
        self.bad("bad_input", prd_approval="nope")
        self.bad("bad_input", prd_approval=True)
        self.bad("bad_input", prd_status="absent", prd_approval="approved")
        self.bad("bad_input", cards_status="nope")
        self.bad("bad_input", cards_status=None)
        self.bad("bad_input", board=MARK)
        self.bad("bad_input", cards=None)
        self.bad("bad_input", now="nope")
        self.bad("bad_input", now=None)

    def test_bad_order(self):
        self.bad("bad_input", order=None)
        self.bad("bad_input", order=[("c01",)])
        self.bad("bad_input", order=[(MARK, "done")])
        self.bad("bad_input", order=[("c01", MARK)])
        self.bad("bad_input", order=[("c05", "backlog"), ("c05", "backlog")])
        self.bad("bad_input", order=[("c09", "backlog")])
        self.bad("bad_input", order=[("c05", "doing")])
        self.bad("bad_input", order=[("c05", "nueva")])
        self.bad("bad_input", order=[("c07", "backlog")])

    def test_bad_cards(self):
        cards = full_cards()
        cards["c05"]["title"] = None
        self.bad("bad_input", cards=cards)
        cards = full_cards()
        cards["c05"]["estimate"] = "3"
        self.bad("bad_input", cards=cards)
        cards = full_cards()
        cards["c05"]["priority"] = True
        self.bad("bad_input", cards=cards)

    def test_bad_figures(self):
        good = args()["figures"]
        self.bad("bad_input", figures=None)
        self.bad("bad_input", figures=dict(good, tokens_spent=-1))
        self.bad("bad_input", figures=dict(good, tokens_spent=True))
        self.bad("bad_input", figures=dict(good, tokens_spent=10 ** 40))
        self.bad("bad_input", figures=dict(good, cap_expired=1))
        self.bad("bad_input", figures=dict(good, measured=1))
        self.bad("bad_input", figures=dict(good, measured=None))
        self.bad("bad_input", figures=dict(good, next=("c04",)))
        self.bad("bad_input", figures=dict(good, next=("c04", MARK)))
        self.bad("bad_input", figures=dict(good, next=("zz", "Tarjeta")))
        self.bad("bad_input", figures=dict(good, new=[]))
        self.bad("bad_input", figures=dict(good, new=[MARK]))
        self.bad("bad_input", figures=dict(good, records=None))
        self.bad("bad_input", figures=dict(good, records=["1"]))
        for name in sd.FIGURE_KEYS:
            missing = dict(good)
            del missing[name]
            self.bad("bad_input", figures=missing)
        self.bad("bad_input", figures=dict(good, extra=1))
        self.bad("bad_input", card_files=-1)
        self.bad("bad_input", card_files="7")
        self.bad("bad_input", card_files=None)
        self.bad("bad_input", figures=dict(good, next=("c04", "x")))
        self.bad("bad_input", blocked=[MARK])
        self.bad("bad_input", cancel_blocked=[MARK])
        self.bad("bad_input", cancel_blocked=None)

    def test_bad_problems_and_blocked(self):
        self.bad("bad_input", problems=None)
        self.bad("bad_input", problems=[1])
        self.bad("bad_input", blocked=None)

    def test_bad_state(self):
        self.bad("bad_state", state=None)
        self.bad("bad_state", state={"cards": {}})
        st = full_state()
        del st["config"]
        self.bad("bad_state", state=st)
        st = full_state()
        st["config"]["integration_branch"] = 5
        self.bad("bad_state", state=st)
        st = full_state()
        del st["config"]["integration_branch"]
        self.bad("bad_state", state=st)
        st = full_state()
        st["cards"]["c01"]["state"] = MARK
        self.bad("bad_state", state=st)
        st = full_state()
        st["cards"]["c01"]["points"] = -1
        self.bad("bad_state", state=st)
        st = full_state()
        st["cards"][MARK] = entry()
        self.bad("bad_state", state=st)
        st = full_state()
        st["sprints"][0].pop("measured_tokens")
        self.bad("bad_state", state=st)
        st = full_state()
        st["sprints"].append("x")
        self.bad("bad_state", state=st)
        st = full_state()
        st["releases"] = [{"version": "1.x", "date": "d", "cards": []}]
        self.bad("bad_state", state=st)
        st = full_state()
        st["releases"] = [{"version": "1.0.0", "date": "d", "cards": [MARK]}]
        self.bad("bad_state", state=st)

    def test_every_reason_has_a_fixed_ascii_message(self):
        self.assertEqual(set(sd._ERROR_TEXT), set(sd.ERROR_REASONS))
        for text in sd._ERROR_TEXT.values():
            self.assertTrue(text.isascii())

    def test_the_error_has_no_cause_with_data(self):
        exc = self.bad(order=[(MARK, "done")])
        self.assertIsNone(exc.__cause__)
        self.assertNotIn(MARK, repr(exc.args))


ALLOWED_IMPORTS = {"datetime", "sl_product"}
ALLOWED_ATTRS = {"STATES", "STATUS_OF_STATE", "valid_key", "VERSION_RE", "MEASURE_MAX", "points_done", "TIMESTAMP_RE"}
FORBIDDEN_NAMES = {"open", "exec", "eval", "compile", "__import__", "getattr", "setattr", "delattr", "globals",
                   "locals", "vars", "input", "__builtins__", "breakpoint",
                   "gi_frame", "cr_frame", "ag_frame", "tb_frame", "f_globals", "f_builtins", "f_locals", "f_back"}
FORBIDDEN_TEXT = ("sl_trello", "environ", "getenv")


def dash_problems(text):
    """Defensa en profundidad: la garantia es la prueba de eventos del interprete (Purity)."""
    tree = ast.parse(text)
    problems = []
    ok_values = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            if node.value.id == "sl_product" and node.attr in ALLOWED_ATTRS:
                ok_values.add(id(node.value))
            if node.value.id == "datetime" and node.attr == "datetime":
                ok_values.add(id(node.value))
    for word in FORBIDDEN_TEXT:
        if word in text:
            problems.append("texto prohibido: " + word)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name not in ALLOWED_IMPORTS:
                    problems.append("import no permitido: " + alias.name)
                if alias.asname is not None:
                    problems.append("import con alias: " + alias.name)
        elif isinstance(node, ast.ImportFrom):
            problems.append("from-import no permitido")
        elif isinstance(node, ast.Name):
            if node.id in FORBIDDEN_NAMES:
                problems.append("nombre prohibido: " + node.id)
            if node.id in ("sl_product", "datetime") and id(node) not in ok_values:
                problems.append("%s fuera de un atributo permitido" % node.id)
        elif isinstance(node, ast.Attribute):
            if node.attr in FORBIDDEN_NAMES:
                problems.append("atributo prohibido: " + node.attr)
            if node.attr.startswith("__") and node.attr != "__init__":
                problems.append("atributo dunder: " + node.attr)
            if isinstance(node.value, ast.Name) and node.value.id == "sl_product" and node.attr not in ALLOWED_ATTRS:
                problems.append("atributo de sl_product no permitido: " + node.attr)
            if isinstance(node.value, ast.Name) and node.value.id == "datetime" and node.attr != "datetime":
                problems.append("atributo de datetime no permitido: " + node.attr)
    return problems


class Static(unittest.TestCase):
    def test_the_module_is_clean(self):
        with open(MODULE_PATH, encoding="utf-8") as handle:
            self.assertEqual(dash_problems(handle.read()), [])

    def test_the_verifier_catches_mutants(self):
        with open(MODULE_PATH, encoding="utf-8") as handle:
            base = handle.read()
        self.assertEqual(dash_problems(base), [])
        mutants = {
            "import socket\n": "import no permitido",
            "import os\n": "import no permitido",
            "import sys\n": "import no permitido: sys",
            "import urllib.request\n": "import no permitido",
            "from os import path\n": "from-import",
            "import sl_trello\n": "import no permitido: sl_trello",
            "import sl_cli\n": "import no permitido: sl_cli",
            "import sl_boardmap\n": "import no permitido: sl_boardmap",
            "x = open('f')\n": "nombre prohibido: open",
            "eval('1')\n": "nombre prohibido: eval",
            "exec('1')\n": "nombre prohibido: exec",
            "x = __import__('os')\n": "nombre prohibido",
            "x = getattr(sl_product, 'os')\n": "nombre prohibido: getattr",
            "x = globals()\n": "nombre prohibido: globals",
            "x = sl_product.read_area_file\n": "atributo de sl_product",
            "x = sl_product.os\n": "atributo de sl_product",
            "x = sl_product.__dict__\n": "atributo dunder",
            "x = y.open('f')\n": "atributo prohibido: open",
            "import sl_product as sp\nx = sp.os.getcwd\n": "import con alias: sl_product",
            "import datetime as d\n": "import con alias: datetime",
            "_p = sl_product\nx = _p.read_area_file\n": "sl_product fuera de un atributo",
            "_d = datetime\nx = _d.sys\n": "datetime fuera de un atributo",
            "x = datetime.sys\n": "atributo de datetime no permitido",
            "x = (a for a in ()).gi_frame.f_builtins\n": "atributo prohibido: gi_frame",
            "# sl_trello\n": "texto prohibido: sl_trello",
            "x = 'environ'\n": "texto prohibido: environ",
            "x = 'getenv'\n": "texto prohibido: getenv",
        }
        for attr in ("gi_frame", "cr_frame", "ag_frame", "tb_frame", "f_globals", "f_builtins", "f_locals", "f_back"):
            mutants["x = y.%s\n" % attr] = "atributo prohibido: " + attr
        for extra, reason in mutants.items():
            found = dash_problems(base + "\n" + extra)
            self.assertTrue(any(reason in p for p in found), (extra, found))

    def test_the_module_is_ascii_without_cr(self):
        with open(MODULE_PATH, "rb") as handle:
            data = handle.read()
        self.assertTrue(data.isascii())
        self.assertNotIn(b"\r", data.replace(b"\r\n", b"\n"))
        self.assertNotIn(b"\x00", data)

    def test_the_module_never_names_the_trello_engine(self):
        with open(MODULE_PATH, encoding="utf-8") as handle:
            text = handle.read()
        for word in FORBIDDEN_TEXT:
            self.assertNotIn(word, text)

    def test_only_the_closed_list_of_sl_product_attributes_is_used(self):
        with open(MODULE_PATH, encoding="utf-8") as handle:
            tree = ast.parse(handle.read())
        used = set(n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name)
                   and n.value.id == "sl_product")
        self.assertTrue(used)
        self.assertLessEqual(used, ALLOWED_ATTRS)


AUDIT_SCRIPT = r"""
import datetime
import json
import os
import socket
import sys

here, tools, dash_dir, mode = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
sys.path.insert(0, tools)
sys.path.insert(0, here)
import product_ref as pr
import sl_product

sys.path.insert(0, dash_dir)
# strptime importa `_strptime` la primera vez (lectura de la biblioteca estandar, no del modulo): se calienta antes del hook
datetime.datetime.strptime("2026-01-01T00:00:00Z", "%Y-%m-%dT%H:%M:%SZ")

EVENTS = []
ARMED = [True]
WATCH = ("open", "os.", "socket.", "urllib.", "http.client.", "subprocess.", "shutil.", "ctypes.", "import", "exec",
         "compile")


def hook(name, args):
    if ARMED[0] and name.startswith(WATCH):
        EVENTS.append([name, str(args[0])[:200] if args else "", str(args[1])[:20] if len(args) > 1 else ""])


sys.addaudithook(hook)
import sl_dash as sd
EVENTS.append(["marker.import_done", "", ""])


def entry(**over):
    base = {"slug": "login-form", "state": "backlog", "sprint": None, "points": None, "id": None,
            "intervals": [], "measure": None, "release": None}
    base.update(over)
    return base


def B(*a):
    return sd.build(*a[:7], [], *a[7:], 6)


def attempt(*a):
    try:
        B(*a)
    except sd.DashError:
        pass


NOW = "2026-12-24T12:00:00Z"
FIG = {"tokens_spent": 5, "measured": True, "cap_expired": False, "next": ("c04", "Tarjeta"), "new": ["c07"], "records": [1]}


def state(sprints):
    st = pr.state_dict()
    st["cards"] = {"c01": entry(state="done", sprint=1, points=3, release="1.0.0"),
                   "c03": entry(state="doing", sprint=2), "c04": entry(state="todo", sprint=2),
                   "c05": entry(state="backlog"), "c06": entry(state="cancelled")}
    st["sprints"] = sprints
    st["releases"] = [{"version": "1.0.0", "date": "2026-12-18", "cards": ["c01"]}]
    return st


def cards():
    return dict((k, {"title": "t" + k, "estimate": 3, "priority": 1}) for k in
                ("c01", "c03", "c04", "c05", "c06", "c07"))


ORDER = [("c07", "nueva"), ("c05", "backlog"), ("c04", "todo"), ("c03", "doing"), ("c01", "done"), ("c06", "cancelled")]
CLOSED = pr.sprint_dict(n=1, state="closed", started="2026-12-10T10:00:00Z", closed="2026-12-18T10:00:00Z",
                        committed=["c01"], points_committed=3, points_done=3, budget_tokens=1, measured_tokens=1)
OPEN = pr.sprint_dict(n=2, state="open", started="2026-12-20T10:00:00Z", committed=["c03", "c04"], points_committed=6,
                      budget_tokens=10, cap_days=5, measured_tokens=2)
PLAN = pr.sprint_dict(n=2, state="planning", committed=["c04"])


def corpus():
    for sprints in ([CLOSED, OPEN], [CLOSED, PLAN], [CLOSED], []):
        live_open = bool(sprints) and sprints[-1]["state"] == "open"
        B("ok", state(sprints), "ok", cards(), ORDER, ["p"], ["c04"], FIG if live_open else dict(FIG, next=None), "configured", NOW)
    for status in ("absent", "invalid"):
        B(status, None, "invalid", cards(), [], [], [], None, "not_configured", NOW)
    B("ok", state([CLOSED, OPEN]), "ok", cards(), ORDER, [], set(), dict(FIG, next=None), "configured", NOW)
    for when in (NOW, "nope", None, "2026-12-01T00:00:00Z"):
        sd.days_used("2026-12-20T10:00:00Z", when)
        sd.days_used(when, NOW)
    good = (state([CLOSED, OPEN]), "ok", cards(), ORDER, [], [], FIG, "configured", NOW)
    attempt("nope", None, "ok", {}, [], [], [], FIG, "configured", NOW)
    attempt("ok", None, "ok", cards(), ORDER, [], [], FIG, "configured", NOW)
    attempt("ok", good[0], "nope", cards(), ORDER, [], [], FIG, "configured", NOW)
    attempt("ok", good[0], "ok", cards(), ORDER, [], [], FIG, "nope", NOW)
    attempt("ok", good[0], "ok", cards(), ORDER, [], [], FIG, "configured", "nope")
    attempt("ok", good[0], "ok", None, ORDER, [], [], FIG, "configured", NOW)
    for bad_order in (None, [("c01",)], [("zz", "done")], [("c01", "x")], [("c05", "backlog")] * 2, [("c09", "backlog")],
                      [("c05", "doing")]):
        attempt("ok", good[0], "ok", cards(), bad_order, [], [], FIG, "configured", NOW)
    for bad_fig in (None, dict(FIG, tokens_spent=-1), dict(FIG, cap_expired=1), dict(FIG, next=("c04",)),
                    dict(FIG, next=("c99", "x")), dict(FIG, new=[]), dict(FIG, new=["zz"]), dict(FIG, records=None),
                    dict(FIG, records=["1"])):
        attempt("ok", good[0], "ok", cards(), ORDER, [], [], bad_fig, "configured", NOW)
    attempt("ok", good[0], "ok", cards(), ORDER, None, [], FIG, "configured", NOW)
    attempt("ok", good[0], "ok", cards(), ORDER, [1], [], FIG, "configured", NOW)
    attempt("ok", good[0], "ok", cards(), ORDER, [], None, FIG, "configured", NOW)
    broken = state([CLOSED, OPEN])
    broken["cards"]["c01"]["state"] = "x"
    attempt("ok", broken, "ok", cards(), ORDER, [], [], FIG, "configured", NOW)
    broken = state([CLOSED, OPEN])
    broken["sprints"] = [{"n": 1, "state": "closed"}]
    attempt("ok", broken, "ok", cards(), ORDER, [], [], FIG, "configured", NOW)
    broken = state([CLOSED, OPEN])
    broken["releases"] = [{"version": "x", "date": "d", "cards": []}]
    attempt("ok", broken, "ok", cards(), ORDER, [], [], FIG, "configured", NOW)
    attempt("ok", {"cards": 1}, "ok", cards(), ORDER, [], [], FIG, "configured", NOW)


if mode == "pure":
    corpus()
    corpus()
    ARMED[0] = False
    print(json.dumps({"events": EVENTS}))
else:
    # control de mutacion: una conexion real a 127.0.0.1 debe verla el hook
    del EVENTS[:]
    server = socket.socket()
    server.bind(("127.0.0.1", 0))
    server.listen(1)
    port = server.getsockname()[1]
    client = socket.socket()
    client.connect(("127.0.0.1", port))
    ARMED[0] = False
    client.close()
    server.close()
    print(json.dumps({"events": EVENTS}))
"""


READ_MODES = ("None", "r", "rb", "0")


def _same(a, b):
    return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def foreign_events(events, dash_dir):
    """Quita solo lo que causa importar el propio archivo, y solo mientras el import de sl_dash esta en curso (entre
    el evento import y la marca de fin): la lectura (modo de lectura) de dash_dir/sl_dash.py y de su .pyc en
    dash_dir/__pycache__, el os.listdir de dash_dir (cache de FileFinder) y UN compile y UN exec. Todo lo demas
    (tambien un segundo exec o compile, o cualquier evento despues del import) queda."""
    src = os.path.join(dash_dir, "sl_dash.py")
    cache = os.path.join(dash_dir, "__pycache__")
    left = []
    seen = {"compile": 0, "exec": 0}
    importing = False
    finished = False
    for name, first, second in events:
        if name == "marker.import_done":
            importing, finished = False, True
            continue
        if name == "import" and first == "sl_dash" and not finished:
            importing = True
            continue
        if importing:
            base = os.path.basename(first)
            if name == "open" and second in READ_MODES and (
                    _same(first, src) or (_same(os.path.dirname(first), cache) and base.startswith("sl_dash.")
                                          and base.endswith(".pyc"))):
                continue
            if name == "os.listdir" and _same(first, dash_dir):
                continue
            if name in seen and seen[name] == 0:
                seen[name] = 1
                continue
        left.append([name, first, second])
    return left


FR = "(x for x in ()).gi_frame.f_builtins"
DEVNULL = os.devnull
CALL_WRAP = ("\n_orig = build\n_done = []\n\n\ndef build(*a):\n"
             "    if not _done:\n        _done.append(1)\n%s    return _orig(*a)\n")
SOCKET_FIRST = "        " + FR + "['__import__']('socket').socket().close()\n"


def _invalid_branch_only(base, tmp):
    old = '    if state_status != "ok":\n'
    assert old in base
    return base.replace(old, old + '        open(%r).close()\n' % DEVNULL, 1)


# (etiqueta, texto del mutante a partir de la copia limpia y la carpeta temporal, motivo estatico propio del cuerpo,
#  evento concreto esperado: (nombre, subcadena del primer argumento o None))
MUTANTS = [
    ("import socket", lambda b, t: b + "\nimport socket\nsocket.socket().close()\n",
     "import no permitido: socket", ("socket.__new__", None)),
    ("import os", lambda b, t: b + "\nimport os\nos.listdir('.')\n",
     "import no permitido: os", ("os.listdir", ".")),
    ("import urllib.request", lambda b, t: b + "\nimport urllib.request\n",
     "import no permitido: urllib.request", ("import", "urllib.request")),
    ("from os import", lambda b, t: b + "\nfrom os import listdir\nlistdir('.')\n",
     "from-import no permitido", ("os.listdir", ".")),
    ("import socket as s", lambda b, t: b + "\nimport socket as s\ns.socket().close()\n",
     "import con alias: socket", ("socket.__new__", None)),
    ("import sl_product as sp", lambda b, t: b + "\nimport sl_product as sp\nsp.os.listdir('.')\n",
     "import con alias: sl_product", ("os.listdir", ".")),
    ("alias de sl_product", lambda b, t: b + "\n_p = sl_product\n_p.os.listdir('.')\n",
     "sl_product fuera de un atributo", ("os.listdir", ".")),
    ("open en el modulo", lambda b, t: b + "\nopen(%r).close()\n" % DEVNULL,
     "nombre prohibido: open", ("open", DEVNULL)),
    ("open en cada llamada", lambda b, t: b + ("\n_orig = build\n\n\ndef build(*a):\n"
                                               "    open(%r).close()\n    return _orig(*a)\n" % DEVNULL),
     "nombre prohibido: open", ("open", DEVNULL)),
    ("primera llamada por frame", lambda b, t: b + CALL_WRAP % SOCKET_FIRST,
     "atributo prohibido: gi_frame", ("socket.__new__", None)),
    ("primera llamada por re.enum", lambda b, t: b + "\nimport re\n" + CALL_WRAP % (
        "        re.enum.sys.modules['socket'].socket().close()\n"),
     "import no permitido: re", ("socket.__new__", None)),
    ("solo la rama de estado invalido", _invalid_branch_only,
     "nombre prohibido: open", ("open", DEVNULL)),
    ("escribe sl_dash.leak.py", lambda b, t: b + CALL_WRAP % (
        "        _h = " + FR + "['open'](%r, 'w')\n        _h.write(repr(a))\n        _h.close()\n"
        % (t.replace("\\", "/") + "/sl_dash.leak.py")),
     "atributo prohibido: f_builtins", ("open", "sl_dash.leak.py")),
    ("proceso", lambda b, t: b + CALL_WRAP % (
        "        " + FR + "['__import__']('subprocess').Popen([%r, '-c', '0']).wait()\n" % sys.executable),
     "atributo prohibido: gi_frame", ("subprocess.Popen", None)),
]


class Purity(unittest.TestCase):
    def run_script(self, mode, dash_dir=None):
        dash_dir = dash_dir or os.path.join(ROOT, "tools")
        proc = subprocess.run([sys.executable, "-I", "-B", "-c", AUDIT_SCRIPT, HERE, os.path.join(ROOT, "tools"),
                               dash_dir, mode], capture_output=True, text=True, timeout=120)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return json.loads(proc.stdout.strip().splitlines()[-1])["events"]

    def foreign(self, dash_dir=None):
        dash_dir = dash_dir or os.path.join(ROOT, "tools")
        return foreign_events(self.run_script("pure", dash_dir), dash_dir)

    def test_the_module_raises_no_io_network_or_process_event(self):
        self.assertEqual(self.foreign(), [])

    def test_the_hook_sees_a_real_local_connection(self):
        names = [e[0] for e in self.run_script("control")]
        self.assertTrue(any(n.startswith("socket.") for n in names), names)
        self.assertIn("socket.connect", names)

    def load_copy(self, text):
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, "sl_dash.py"), "w", encoding="utf-8", newline="\n") as handle:
                handle.write(text)
            return self.foreign(tmp)

    def test_negative_control_a_clean_copy_in_a_temp_dir_gives_nothing(self):
        with open(MODULE_PATH, encoding="utf-8") as handle:
            base = handle.read()
        self.assertEqual(dash_problems(base), [])
        self.assertEqual(self.load_copy(base), [])

    def test_the_filter_only_drops_what_importing_causes(self):
        bd = os.path.join(ROOT, "tools")
        src = os.path.join(bd, "sl_dash.py")
        done = ["marker.import_done", "", ""]
        start = ["import", "sl_dash", "None"]
        leak = os.path.join(os.path.dirname(bd), "sl_dash.leak.py")
        cases = [
            ([start, ["open", src, "rb"], done], []),
            ([start, ["os.listdir", bd, ""], done], []),
            ([start, ["open", src, "w"], done], [["open", src, "w"]]),
            ([start, ["open", leak, "rb"], done], [["open", leak, "rb"]]),
            ([start, ["os.listdir", os.path.dirname(bd), ""], done], [["os.listdir", os.path.dirname(bd), ""]]),
            ([start, ["compile", "a", ""], ["compile", "b", ""], done], [["compile", "b", ""]]),
            ([start, done, ["exec", "a", ""]], [["exec", "a", ""]]),
            ([start, done, ["open", src, "rb"]], [["open", src, "rb"]]),
        ]
        for events, expected in cases:
            self.assertEqual(foreign_events(events, bd), expected, events)

    def test_every_mutant_is_caught_by_both_defenses_with_its_own_reason(self):
        with open(MODULE_PATH, encoding="utf-8") as handle:
            base = handle.read()
        for label, build, reason, (ev_name, ev_sub) in MUTANTS:
            with tempfile.TemporaryDirectory() as tmp:
                text = build(base, tmp)
                self.assertNotEqual(text, base, label)
                static = dash_problems(text)
                self.assertTrue(any(reason in p for p in static), "Static no vio el mutante: %s %s" % (label, static))
                with open(os.path.join(tmp, "sl_dash.py"), "w", encoding="utf-8", newline="\n") as handle:
                    handle.write(text)
                events = self.foreign(tmp)
            self.assertTrue(any(e[0] == ev_name and (ev_sub is None or ev_sub in e[1]) for e in events),
                            "Purity no vio el evento esperado del mutante: %s %s %s" % (label, ev_name, events))


if __name__ == "__main__":
    unittest.main()
