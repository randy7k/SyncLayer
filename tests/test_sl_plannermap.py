"""Pruebas de tools/sl_plannermap.py (tarjeta c32): codec de tareas de Planner, mapa tarjeta-tarea y plan idempotente."""

import ast
import copy
import inspect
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
import sl_board as sb  # noqa: E402
import sl_boardmap as bm  # noqa: E402
import sl_plannermap as pm  # noqa: E402
import sl_product as sp  # noqa: E402

MODULE_PATH = os.path.join(ROOT, "tools", "sl_plannermap.py")
MARK = "zqxmark"
ID_A = "A" * 27 + "1"
ID_B = "b-" + "x" * 24 + "_9"
ID_C = "C" * 28
ID_D = "D" * 28


def entry(**over):
    base = {"slug": "login-form", "state": "backlog", "sprint": None, "points": None, "id": None,
            "intervals": [], "measure": None, "release": None}
    base.update(over)
    return base


def make_rows(spec, extra=None, entry_over=None):
    """spec: clave -> (titulo, estado interno). Filas reales de sl_board.preview_rows."""
    st = pr.state_dict()
    st["cards"] = dict((k, entry(state=v[1], **(entry_over or {}))) for k, v in spec.items())
    cards = dict((k, dict({"title": v[0]}, **(extra or {}))) for k, v in spec.items())
    return sb.preview_rows(st, cards, {})


def good_map(cards=None):
    return {"schema": 1, "cards": dict(cards or {})}


def task_of(want, tid=None, **over):
    out = {"id": tid, "title": want["title"], "percentComplete": want["percentComplete"],
           "description": want["description"]}
    out.update(over)
    return out


class FakePlanner:
    """Plan simulado (solo pruebas): aplica acciones y guarda las tareas con title, description y percentComplete."""

    def __init__(self):
        self.tasks = {}
        self.counter = 0
        self.calls = []

    def snapshot(self):
        return copy.deepcopy(self.tasks)

    def apply(self, actions):
        created = {}
        for action in actions:
            self.calls.append((action["op"], action["key"]))
            if action["op"] == "create":
                self.counter += 1
                tid = ("T%027d" % self.counter)
                self.tasks[tid] = dict(action["fields"])
                created[action["key"]] = tid
            else:
                self.tasks[action["id"]].update(action["fields"])
        return created


def sync(rows, mapping, planner):
    result = pm.plan_sync(rows, mapping, planner.snapshot())
    created = planner.apply(result["actions"])
    new = good_map(mapping["cards"])
    new["cards"].update(created)
    return result, new


class Ids(unittest.TestCase):
    def test_valid_and_invalid_ids(self):
        for ok in (ID_A, ID_B, ID_C, "a" * 28, "-" * 28, "_" * 28, "0123456789" * 2 + "abcdefgh"):
            self.assertTrue(pm.valid_planner_id(ok), ok)

        class S(str):
            pass
        for bad in ("", "a" * 27, "a" * 29, "5f0000000000000000000001", "a" * 27 + "+", "a" * 27 + "/", "a" * 27 + " ",
                    "a" * 27 + "\n", "a" * 27 + chr(0xE9), "a" * 27 + "\u0661", S("a" * 28), None, 5, b"a" * 28,
                    "a" * 27 + "."):
            self.assertFalse(pm.valid_planner_id(bad), bad)


class MapFormat(unittest.TestCase):
    def reason(self, text):
        with self.assertRaises(pm.MapError) as ctx:
            pm.parse_map(text)
        self.assertIn(ctx.exception.reason, pm.ERROR_REASONS)
        return ctx.exception

    def test_empty_map_and_canonical_text(self):
        self.assertEqual(pm.empty_map(), {"schema": 1, "cards": {}})
        self.assertEqual(pm.serialize_map(pm.empty_map()), '{\n "cards": {},\n "schema": 1\n}\n')
        text = pm.serialize_map(good_map({"c10": ID_B, "c02": ID_A, "c100": ID_C}))
        self.assertEqual(text, '{\n "cards": {\n  "c02": "%s",\n  "c10": "%s",\n  "c100": "%s"\n },\n "schema": 1\n}\n'
                         % (ID_A, ID_B, ID_C))
        self.assertTrue(text.isascii())

    def test_round_trip(self):
        for cards in ({}, {"c01": ID_A}, {"c01": ID_A, "c02": ID_B, "c2000": ID_C}):
            data = good_map(cards)
            text = pm.serialize_map(data)
            self.assertEqual(pm.parse_map(text), data)
            self.assertEqual(pm.serialize_map(pm.parse_map(text)), text)
            self.assertEqual(json.loads(text), data)

    def test_rejections_by_reason_with_a_fixed_message(self):
        ok = pm.serialize_map(good_map({"c01": ID_A}))
        cases = [
            (None, "not_text"), (b"{}", "not_text"), (" " * 65537, "too_big"),
            (ok.replace("c01", "c01" + chr(0xE9)), "not_ascii"), (chr(0xFEFF) + ok, "not_ascii"),
            (ok.replace("\n", "\r\n"), "crlf"), ("{", "bad_json"), ("", "bad_json"),
            ('{"schema": NaN, "cards": {}}', "bad_json"), ('{"schema": Infinity, "cards": {}}', "bad_json"),
            ("[" * 60000, "bad_json"),
            ('{"schema": 1, "schema": 1, "cards": {}}', "duplicate_key"),
            ('{"schema": 1, "cards": {"c01": "%s", "c01": "%s"}}' % (ID_A, ID_B), "duplicate_key"),
            ("[]", "not_object"), ("null", "not_object"),
            ('{"cards": {}}', "bad_schema"), ('{"schema": 1, "cards": {}, "extra": 1}', "bad_schema"),
            ('{"schema": 2, "cards": {}}', "bad_schema"), ('{"schema": true, "cards": {}}', "bad_schema"),
            ('{"schema": 1, "cards": []}', "bad_schema"),
            ('{"schema": 1, "cards": {"x01": "%s"}}' % ID_A, "bad_card_key"),
            ('{"schema": 1, "cards": {"c00": "%s"}}' % ID_A, "bad_card_key"),
            ('{"schema": 1, "cards": {"c2001": "%s"}}' % ID_A, "bad_card_key"),
            ('{"schema": 1, "cards": {"c01": "short"}}', "bad_planner_id"),
            ('{"schema": 1, "cards": {"c01": "5f0000000000000000000001"}}', "bad_planner_id"),
            ('{"schema": 1, "cards": {"c01": 5}}', "bad_planner_id"),
            ('{"schema": 1, "cards": {"c01": null}}', "bad_planner_id"),
            ('{"schema": 1, "cards": {"c01": "%s!"}}' % ID_A[:27], "bad_planner_id"),
            ('{"schema": 1, "cards": {%s}}' % ", ".join('"c%d": "%s"' % (n, ID_A) for n in range(100, 1102)), "too_many"),
        ]
        for text, reason in cases:
            exc = self.reason(text)
            self.assertEqual(exc.reason, reason, text if len(str(text)) < 200 else reason)
            self.assertIsNone(exc.__context__)

    def test_unknown_keys_are_rejected_and_the_message_never_echoes_the_value(self):
        secret = "SECRETTEXT" + "z" * 5
        for text in ('{"schema": 1, "cards": {"c01": "%s"}}' % secret,
                     '{"schema": 1, "cards": {"%s": "%s"}}' % (secret, ID_A),
                     '{"schema": 1, "cards": {}, "%s": 1}' % secret,
                     '{"schema": 1, "cards": {"c01": "%s", "c01": "%s"}}' % (secret, secret)):
            exc = self.reason(text)
            self.assertNotIn(secret, str(exc))
            self.assertNotIn(secret, repr(exc.args))
        for reason in pm.ERROR_REASONS:
            self.assertNotIn(ID_A, str(pm.MapError(reason)))

    def test_planner_text_is_rejected(self):
        for text in ("Plan Q3 / Bucket 1", "Tarea: fix login", "synclayer-card: c01", "[c01] titulo", "https://x.test/y"):
            self.assertRaises(pm.MapError, pm.parse_map, '{"schema": 1, "cards": {"c01": "%s"}}' % text)
            self.assertRaises(pm.MapError, pm.parse_map, text)

    def test_serialize_validates_first(self):
        for bad in (None, {}, {"schema": 1, "cards": {"c01": "x"}}, {"schema": 1, "cards": {"c01": ID_A}, "x": 1},
                    {"schema": 2, "cards": {}}):
            self.assertRaises(pm.MapError, pm.serialize_map, bad)


class PlannerFile(unittest.TestCase):
    def test_round_trip_and_text(self):
        data = {"schema": 1, "plan": ID_A, "bucket": ID_B}
        text = pm.serialize_planner(data)
        self.assertEqual(text, '{\n "bucket": "%s",\n "plan": "%s",\n "schema": 1\n}\n' % (ID_B, ID_A))
        self.assertEqual(pm.parse_planner(text), data)
        self.assertEqual(pm.parse_planner('{"plan": "%s", "schema": 1, "bucket": "%s"}' % (ID_A, ID_B)), data)

    def test_rejections(self):
        ok = pm.serialize_planner({"schema": 1, "plan": ID_A, "bucket": ID_B})
        cases = [
            (None, "planner_not_text"), (" " * 1025, "planner_too_big"), (ok.replace(ID_A, ID_A[:27] + chr(0xE9)),
                                                                        "planner_not_ascii"),
            (chr(0xFEFF) + ok, "planner_not_ascii"), (ok.replace("\n", "\r\n"), "planner_crlf"),
            ("{", "planner_bad_json"), ('{"schema": NaN}', "planner_bad_json"),
            ('{"schema": 1, "schema": 1, "plan": "%s", "bucket": "%s"}' % (ID_A, ID_B), "planner_duplicate_key"),
            ("[]", "planner_not_object"),
            ('{"schema": 1, "plan": "%s"}' % ID_A, "planner_bad_schema"),
            ('{"schema": 1, "plan": "%s", "bucket": "%s", "x": 1}' % (ID_A, ID_B), "planner_bad_schema"),
            ('{"schema": 2, "plan": "%s", "bucket": "%s"}' % (ID_A, ID_B), "planner_bad_schema"),
            ('{"schema": 1, "plan": "x", "bucket": "%s"}' % ID_B, "planner_bad_plan"),
            ('{"schema": 1, "plan": "%s", "bucket": "x"}' % ID_A, "planner_bad_bucket"),
            ('{"schema": 1, "plan": 5, "bucket": "%s"}' % ID_B, "planner_bad_plan"),
        ]
        for text, reason in cases:
            with self.assertRaises(pm.MapError) as ctx:
                pm.parse_planner(text)
            self.assertEqual(ctx.exception.reason, reason)
        for bad in (None, {}, {"schema": 1, "plan": "x", "bucket": ID_B}):
            self.assertRaises(pm.MapError, pm.serialize_planner, bad)


class Codec(unittest.TestCase):
    def test_title_prefix_and_only_preview_fields_criterion_1(self):
        body = "body " + MARK
        rows = make_rows({"c04": ("Login form", "doing")},
                         {"body": body, "criteria": ["- [ ] " + MARK], "requirement": "FR-" + MARK, "id": "s1-c04-" + MARK,
                          "branch": "card/" + MARK, "dependencies": [MARK]},
                         {"slug": "a-" + MARK, "id": "s1-c04-" + MARK})
        task = pm.render_task(rows[0])
        self.assertEqual(sorted(task), ["description", "percentComplete", "title"])
        self.assertEqual(task["title"], "[c04] Login form")
        self.assertEqual(task["percentComplete"], 50)
        self.assertNotIn(MARK, json.dumps(task))
        self.assertNotIn(MARK, json.dumps(rows))
        for forbidden in ("orderHint", "priority", "dueDateTime", "assignments", "startDateTime"):
            self.assertNotIn(forbidden, task)
        self.assertEqual(task["description"].split("\n")[0], "synclayer-card: c04")

    def test_percent_by_status(self):
        for state, want in (("backlog", 0), ("todo", 0), ("doing", 50), ("done", 100), ("cancelled", 100)):
            task = pm.render_task(make_rows({"c01": ("t", state)})[0])
            self.assertEqual(task["percentComplete"], want, state)

    def test_cancelled_is_complete_keeps_the_prefix_and_says_so_criterion_2(self):
        task = pm.render_task(make_rows({"c07": ("Old idea", "cancelled")})[0])
        self.assertEqual(task["percentComplete"], 100)
        self.assertTrue(task["title"].startswith("[c07] "))
        self.assertIn("estado: Cancelled", task["description"].split("\n"))
        done = pm.render_task(make_rows({"c07": ("Old idea", "done")})[0])
        self.assertEqual(done["percentComplete"], 100)
        self.assertNotEqual(done["description"], task["description"])

    def test_the_status_table_covers_every_status(self):
        self.assertEqual(set(pm.PERCENT_OF_STATUS), set(sp.STATUSES))

    def test_description_matches_the_card_block_and_round_trips(self):
        rows = make_rows({"c01": ("t", "done")})
        row = dict(rows[0], points=3, tokens=1500,
                   release={"version": "1.2.3", "notes": "- a\n- b", "notes_state": "ok"})
        task = pm.render_task(row)
        self.assertEqual(task["description"], bm.render_card(row)["desc"])
        key, fields = pm.parse_description(task["description"])
        self.assertEqual(key, "c01")
        self.assertEqual(fields, {"status": "Done", "points": 3, "tokens": 1500, "release": row["release"]})
        self.assertEqual(pm.parse_title(task["title"]), ("c01", "t"))

    def test_title_round_trip_and_strictness(self):
        self.assertEqual(pm.parse_title("[c12] hola"), ("c12", "hola"))
        self.assertEqual(pm.parse_title("[c12] "), ("c12", ""))
        self.assertEqual(pm.parse_title("[c12] a] b"), ("c12", "a] b"))
        for bad in ("c12 hola", "[c12]hola", "[C12] x", "[c1] x", "[c00] x", "[c2001] x", "[ c12] x", "[c12 ] x", " [c12] x",
                    "[[c12]] x", "", "[c12]", "[] x", "[c12]\tx"):
            self.assertIsNone(pm.parse_title(bad), bad)
        for notstr in (None, 5, b"[c12] x"):
            with self.assertRaises(pm.MapError) as ctx:
                pm.parse_title(notstr)
            self.assertEqual(ctx.exception.reason, "bad_input")

    def test_description_strictness(self):
        self.assertIsNone(pm.parse_description("hola"))
        self.assertIsNone(pm.parse_description(""))
        for bad in ("synclayer-card: c01\nestado: nope", "synclayer-card: c01", "synclayer-card: zz\nx",
                    "synclayer-card: c01\nestado: Done\npuntos: 05\ntokens: 1\nrelease: sin release"):
            with self.assertRaises(pm.MapError) as ctx:
                pm.parse_description(bad)
            self.assertEqual(ctx.exception.reason, "bad_task_text")
            self.assertIsNone(ctx.exception.__context__)
        self.assertRaises(pm.MapError, pm.parse_description, None)

    def test_long_title_is_cut_with_a_visible_mark_within_the_limit(self):
        row = make_rows({"c01": ("x" * 400, "backlog")})[0]
        title = pm.render_task(row)["title"]
        self.assertEqual(bm.u16len(title), pm.TITLE_MAX)
        self.assertTrue(title.startswith("[c01] x"))
        self.assertTrue(title.endswith(pm.TITLE_CUT_MARK))
        # el titulo de largo exacto no se recorta
        exact = "y" * (pm.TITLE_MAX - len("[c01] "))
        row = make_rows({"c01": (exact, "backlog")})[0]
        self.assertEqual(pm.render_task(row)["title"], "[c01] " + exact)
        over = make_rows({"c01": (exact + "z", "backlog")})[0]
        self.assertTrue(pm.render_task(over)["title"].endswith(pm.TITLE_CUT_MARK))
        self.assertEqual(bm.u16len(pm.render_task(over)["title"]), pm.TITLE_MAX)

    def test_cut_counts_utf16_units_and_never_splits_a_pair(self):
        emoji = "\U0001F600"
        row = make_rows({"c01": (emoji * 300, "backlog")})[0]
        title = pm.render_task(row)["title"]
        self.assertLessEqual(bm.u16len(title), pm.TITLE_MAX)
        self.assertTrue(title.endswith(pm.TITLE_CUT_MARK))
        title.encode("utf-8")
        room = pm.TITLE_MAX - len(pm.TITLE_CUT_MARK)
        prefix = "[c01] "
        self.assertEqual(title, prefix + emoji * ((room - len(prefix)) // 2) + pm.TITLE_CUT_MARK)

    def test_cut_on_an_odd_remainder_drops_the_pair_that_does_not_fit(self):
        emoji = "\U0001F600"
        row = make_rows({"c100": (emoji * 300, "backlog")})[0]
        title = pm.render_task(row)["title"]
        prefix = "[c100] "
        room = pm.TITLE_MAX - len(pm.TITLE_CUT_MARK)
        self.assertEqual((room - len(prefix)) % 2, 1)
        self.assertEqual(title, prefix + emoji * 122 + pm.TITLE_CUT_MARK)
        self.assertEqual(bm.u16len(title), pm.TITLE_MAX - 1)

    def test_a_cut_title_is_stable_when_planned_again(self):
        rows = make_rows({"c01": ("x" * 400, "backlog")})
        planner = FakePlanner()
        _, mapping = sync(rows, pm.empty_map(), planner)
        result, _ = sync(rows, mapping, planner)
        self.assertTrue(result["unchanged"])

    def test_bad_rows_and_oversized_descriptions(self):
        row = make_rows({"c01": ("t", "backlog")})[0]
        for bad in (None, {}, dict(row, status="x"), dict(row, key="zz"), dict(row, title=5), dict(row, title="\ud800"),
                    dict(row, extra=1)):
            with self.assertRaises(pm.MapError) as ctx:
                pm.render_task(bad)
            self.assertEqual(ctx.exception.reason, "bad_input")
        big = dict(row, release={"version": "1.0.0", "notes": "n" * 20000, "notes_state": "ok"})
        with self.assertRaises(pm.MapError) as ctx:
            pm.render_task(big)
        self.assertEqual(ctx.exception.reason, "desc_too_big")


def view_task(tid, key=None, title="x", pc=0, desc=None, prefix=True):
    full = ("[%s] %s" % (key, title)) if key and prefix else title
    return {"id": tid, "title": full, "percentComplete": pc, "description": desc}


def desc_of(key, state="backlog"):
    return pm.render_task(make_rows({key: ("t", state)})[0])["description"]


class View(unittest.TestCase):
    def view(self, cards, tasks, keys=None):
        return pm.planner_view(good_map(cards), tasks, keys)

    def test_mapped_task_enters_the_board(self):
        result = self.view({"c04": ID_A}, [view_task(ID_A, "c04", desc=desc_of("c04"))])
        self.assertEqual(result["problems"], [])
        self.assertEqual(result["matches"], {})
        self.assertEqual(sorted(result["board"][ID_A]), ["description", "percentComplete", "title"])

    def test_duplicate_id_in_the_map_gives_no_misleading_key_mismatch(self):
        for prefix_key in ("c01", "c02"):
            result = self.view({"c01": ID_A, "c02": ID_A}, [view_task(ID_A, prefix_key, desc=desc_of(prefix_key))])
            self.assertEqual(result["problems"], [], prefix_key)
        rows = make_rows({"c01": ("t", "backlog"), "c02": ("t", "backlog")})
        want = pm.render_task(rows[0])
        plan = pm.plan_sync(rows, good_map({"c01": ID_A, "c02": ID_A}), {ID_A: dict(want)})
        self.assertEqual(plan["problems"], [("duplicate_id", "c01"), ("duplicate_id", "c02")])

    def test_mapped_task_without_prefix_stays_its_own(self):
        result = self.view({"c04": ID_A}, [view_task(ID_A, None, title="renamed")])
        self.assertEqual(result["problems"], [])
        self.assertIn(ID_A, result["board"])

    def test_candidate_by_prefix_is_matched(self):
        result = self.view({}, [view_task(ID_B, "c05")], keys={"c05"})
        self.assertEqual(result["matches"], {"c05": ID_B})
        self.assertIn(ID_B, result["board"])
        self.assertEqual(result["problems"], [])

    def test_keys_filter_ignores_candidates_without_a_row(self):
        result = self.view({}, [view_task(ID_B, "c05"), view_task(ID_C, "c05")], keys={"c01"})
        self.assertEqual(result, {"board": {}, "matches": {}, "problems": [], "warnings": []})

    def test_a_candidate_with_a_foreign_nonempty_description_is_not_matched(self):
        # revision de seguridad, M1: una tarea ajena con un titulo parecido y descripcion propia no se empareja (no se le pisa la descripcion)
        def check(view):
            foreign = view_task(ID_B, "c05", desc="notas de otra persona")
            out = view(good_map({}), [foreign], ["c05"])
            self.assertEqual(out, {"board": {}, "matches": {}, "problems": [], "warnings": []})
            for free in ("", None):  # vacia o aun sin leer: sigue siendo candidata
                out = view(good_map({}), [view_task(ID_B, "c05", desc=free)], ["c05"])
                self.assertEqual(out["matches"], {"c05": ID_B}, free)
            out = view(good_map({}), [view_task(ID_B, "c05", desc=desc_of("c05"))], ["c05"])
            self.assertEqual(out["matches"], {"c05": ID_B})
            # una ajena no hace ambigua a la verdadera
            out = view(good_map({}), [foreign, view_task(ID_C, "c05", desc=desc_of("c05"))], ["c05"])
            self.assertEqual((out["matches"], out["problems"]), ({"c05": ID_C}, []))

        check(pm.planner_view)
        guard = 'state == "none" and task["description"]'
        source = inspect.getsource(pm.planner_view)
        self.assertEqual(source.count(guard), 1)
        space = dict(vars(pm))
        exec(source.replace(guard, "False"), space)  # mutante: sin la guarda
        with self.assertRaises(AssertionError):
            check(space["planner_view"])

    def test_two_candidates_are_ambiguous_and_match_nothing(self):
        result = self.view({}, [view_task(ID_B, "c05"), view_task(ID_C, "c05")])
        self.assertEqual(result["problems"], [("ambiguous_match", "c05")])
        self.assertEqual(result["matches"], {})

    def test_mapped_task_with_another_prefix(self):
        result = self.view({"c04": ID_A, "c05": ID_B}, [view_task(ID_A, "c05")])
        self.assertEqual(result["problems"], [("key_mismatch", "c05")])
        self.assertNotIn(ID_A, result["board"])
        result = self.view({"c04": ID_A}, [view_task(ID_A, "c05")])
        self.assertEqual(result["problems"], [("id_taken", "c05")])

    def test_description_marker_of_another_key_is_a_mismatch(self):
        result = self.view({"c04": ID_A, "c05": ID_B}, [view_task(ID_A, "c04", desc=desc_of("c05"))])
        self.assertEqual(result["problems"], [("key_mismatch", "c05")])
        result = self.view({}, [view_task(ID_B, "c05", desc=desc_of("c06"))])
        self.assertEqual(result["problems"], [("key_mismatch", "c05")])

    def test_bad_description_text_is_bad_task_text(self):
        bad = "synclayer-card: c04\nestado: Nope"
        result = self.view({"c04": ID_A}, [view_task(ID_A, "c04", desc=bad)])
        self.assertEqual(result["problems"], [("bad_task_text", "c04")])
        result = self.view({}, [view_task(ID_B, "c05", desc=bad.replace("c04", "c05"))])
        self.assertEqual(result["problems"], [("bad_task_text", "c05")])
        self.assertEqual(result["matches"], {})

    def test_duplicate_marker_is_a_warning_only(self):
        result = self.view({"c04": ID_A}, [view_task(ID_A, "c04"), view_task(ID_B, "c04")])
        self.assertEqual(result["warnings"], [("duplicate_marker", "c04")])
        self.assertEqual(result["problems"], [])
        self.assertEqual(result["matches"], {})
        self.assertNotIn(ID_B, result["board"])

    def test_foreign_tasks_are_ignored(self):
        result = self.view({}, [view_task(ID_B, None, title="Comprar leche"), view_task(ID_C, None, title="[c1] x"),
                                view_task(ID_D, None, title="[c05]sin espacio")])
        self.assertEqual(result, {"board": {}, "matches": {}, "problems": [], "warnings": []})

    def test_problems_are_ordered_by_key_number_then_reason(self):
        tasks = [view_task("%028d" % n, "c%02d" % k) for n, k in ((1, 20), (2, 20), (3, 3), (4, 3))]
        result = self.view({}, tasks)
        self.assertEqual(result["problems"], [("ambiguous_match", "c03"), ("ambiguous_match", "c20")])

    def test_invalid_input_is_bad_input(self):
        class S(str):
            pass
        good = [view_task(ID_A, "c01")]
        cases = [(None, good), (good_map(), None), (good_map(), [{}]), (good_map(), [dict(good[0], id="x")]),
                 (good_map(), [dict(good[0], percentComplete=True)]), (good_map(), [dict(good[0], percentComplete=101)]),
                 (good_map(), [dict(good[0], description=5)]), (good_map(), good + good),
                 (good_map(), [dict(good[0], extra=1)]), ({"schema": 1}, good)]
        for mapping, tasks in cases:
            with self.assertRaises(pm.MapError) as ctx:
                pm.planner_view(mapping, tasks)
            self.assertEqual(ctx.exception.reason, "bad_input")
        for keys in ("c01", ("c01",), {"x"}, {1}, [S("c01")], 5):
            with self.assertRaises(pm.MapError):
                pm.planner_view(good_map(), good, keys=keys)

    def test_it_does_not_modify_its_arguments(self):
        mapping = good_map({"c04": ID_A})
        tasks = [view_task(ID_A, "c04"), view_task(ID_B, "c05")]
        before = copy.deepcopy((mapping, tasks))
        pm.planner_view(mapping, tasks, keys={"c05"})
        self.assertEqual((mapping, tasks), before)

    def test_the_view_feeds_plan_sync(self):
        rows = make_rows({"c04": ("t", "backlog")})
        want = pm.render_task(rows[0])
        view = pm.planner_view(good_map({"c04": ID_A}), [task_of(want, ID_A)])
        result = pm.plan_sync(rows, good_map({"c04": ID_A}), view["board"])
        self.assertTrue(result["unchanged"])


class Plan(unittest.TestCase):
    def rows(self):
        return make_rows({"c01": ("uno", "backlog"), "c02": ("dos", "doing"), "c03": ("tres", "done")})

    def test_empty_map_creates_everything_in_key_order(self):
        result = pm.plan_sync(self.rows(), pm.empty_map(), {})
        self.assertEqual([(a["op"], a["key"]) for a in result["actions"]],
                         [("create", "c01"), ("create", "c02"), ("create", "c03")])
        for action in result["actions"]:
            self.assertEqual(sorted(action["fields"]), sorted(pm.TASK_FIELDS))
        self.assertFalse(result["unchanged"])
        self.assertFalse(result["blocked"])

    def test_repeating_without_changes_proposes_nothing_and_says_so_criterion_4(self):
        rows = self.rows()
        planner = FakePlanner()
        first, mapping = sync(rows, pm.empty_map(), planner)
        self.assertEqual(len(first["actions"]), 3)
        self.assertEqual(len(mapping["cards"]), 3)
        calls = len(planner.calls)
        for _ in range(3):
            result, mapping = sync(rows, mapping, planner)
            self.assertEqual(result["actions"], [])
            self.assertEqual(result["problems"], [])
            self.assertTrue(result["unchanged"])
            self.assertEqual(pm.describe(result), ["sin cambios"])
        self.assertEqual(len(planner.calls), calls)
        self.assertEqual(len(planner.tasks), 3)

    def test_a_change_updates_the_same_task_and_then_settles(self):
        rows = self.rows()
        planner = FakePlanner()
        _, mapping = sync(rows, pm.empty_map(), planner)
        changed = make_rows({"c01": ("uno", "backlog"), "c02": ("dos", "done"), "c03": ("tres NUEVO", "done")})
        result, mapping = sync(changed, mapping, planner)
        self.assertEqual([(a["op"], a["key"]) for a in result["actions"]], [("update", "c02"), ("update", "c03")])
        self.assertEqual(sorted(result["actions"][0]["fields"]), ["description", "percentComplete"])
        self.assertEqual(sorted(result["actions"][1]["fields"]), ["title"])
        self.assertEqual(len(planner.tasks), 3)
        again, _ = sync(changed, mapping, planner)
        self.assertTrue(again["unchanged"])

    def test_recovered_match_with_unread_description_is_updated_once(self):
        rows = make_rows({"c01": ("uno", "backlog")})
        want = pm.render_task(rows[0])
        view = pm.planner_view(pm.empty_map(), [view_task(ID_A, "c01", title="uno")], keys={"c01"})
        self.assertEqual(view["matches"], {"c01": ID_A})
        result = pm.plan_sync(rows, good_map(view["matches"]), view["board"])
        self.assertEqual([(a["op"], sorted(a["fields"])) for a in result["actions"]], [("update", ["description"])])
        planner = FakePlanner()
        planner.tasks[ID_A] = task_of(want)
        del planner.tasks[ID_A]["id"]
        self.assertTrue(pm.plan_sync(rows, good_map(view["matches"]), planner.snapshot())["unchanged"])

    def test_missing_task_is_a_blocking_problem_and_never_recreated(self):
        result = pm.plan_sync(self.rows(), good_map({"c01": ID_A}), {})
        self.assertEqual(result["problems"], [("missing_task", "c01")])
        self.assertEqual(result["actions"], [])
        self.assertTrue(result["blocked"])
        self.assertFalse(result["unchanged"])
        self.assertEqual(pm.describe(result)[-1], "No se escribe nada hasta resolver los bloqueos")

    def test_duplicate_id_blocks(self):
        rows = self.rows()
        want = pm.render_task(rows[0])
        result = pm.plan_sync(rows, good_map({"c01": ID_A, "c02": ID_A}), {ID_A: dict(want)})
        self.assertEqual(result["problems"], [("duplicate_id", "c01"), ("duplicate_id", "c02")])
        self.assertEqual(result["actions"], [])

    def test_bad_board_task_blocks(self):
        rows = self.rows()[:1]
        for bad in ({"x": 1}, {"title": 5, "description": "", "percentComplete": 0},
                    {"title": "t", "description": "d", "percentComplete": True},
                    {"title": "t", "description": "d", "percentComplete": 0, "id": ID_A}, "x", None):
            result = pm.plan_sync(rows, good_map({"c01": ID_A}), {ID_A: bad})
            self.assertEqual(result["problems"], [("bad_task", "c01")], bad)

    def test_orphans_are_warnings_never_deleted(self):
        rows = self.rows()[:1]
        want = pm.render_task(rows[0])
        result = pm.plan_sync(rows, good_map({"c01": ID_A, "c09": ID_B}), {ID_A: dict(want)})
        self.assertEqual(result["warnings"], [("orphan", "c09")])
        self.assertEqual(result["actions"], [])
        self.assertEqual(pm.describe(result), ["sin cambios", pm.describe(result)[1]])
        self.assertIn("c09", pm.describe(result)[1])
        self.assertTrue(result["unchanged"])

    def test_map_full_blocks(self):
        cards = dict(("c%d" % n, "T%027d" % n) for n in range(100, 1100))
        rows = make_rows({"c01": ("a", "backlog"), "c02": ("b", "backlog")})
        want = dict((k, pm.render_task(make_rows({k: ("x", "backlog")})[0])) for k in cards)
        board = dict((cards[k], dict(want[k])) for k in cards)
        result = pm.plan_sync(rows, good_map(cards), board)
        self.assertEqual(result["problems"], [("map_full", "c01")])
        self.assertEqual(result["actions"], [])

    def test_bad_input(self):
        rows = self.rows()
        for args in ((None, pm.empty_map(), {}), (rows, None, {}), (rows, pm.empty_map(), None),
                     (rows, pm.empty_map(), {"x": {}}), ([rows[0], rows[0]], pm.empty_map(), {}), (["r"], pm.empty_map(), {}),
                     (rows, {"schema": 1, "cards": {"c01": "x"}}, {}), ([dict(rows[0], status="x")], pm.empty_map(), {})):
            with self.assertRaises(pm.MapError):
                pm.plan_sync(*args)

    def test_it_does_not_modify_its_arguments(self):
        rows = self.rows()
        mapping = good_map({"c01": ID_A})
        board = {ID_A: dict(pm.render_task(rows[0]), title="otro")}
        before = copy.deepcopy((rows, mapping, board))
        result = pm.plan_sync(rows, mapping, board)
        self.assertEqual((rows, mapping, board), before)
        result["actions"][0]["fields"]["title"] = "mutado"
        self.assertEqual(board[ID_A]["title"], "otro")

    def test_trello_plan_sync_is_untouched(self):
        # la decision de T1: copia propia, sl_boardmap.plan_sync conserva su firma y su comportamiento
        import inspect
        self.assertEqual(list(inspect.signature(bm.plan_sync).parameters), ["rows", "mapping", "board"])
        rows = make_rows({"c01": ("t", "backlog")})
        self.assertEqual(bm.plan_sync(rows, bm.empty_map(), {})["actions"][0]["op"], "create")


class Describe(unittest.TestCase):
    def test_lines_only_carry_keys_and_field_names(self):
        rows = make_rows({"c01": ("TITULO-SECRETO", "backlog"), "c02": ("dos", "doing")})
        planner = FakePlanner()
        _, mapping = sync(rows, pm.empty_map(), planner)
        changed = make_rows({"c01": ("TITULO-NUEVO", "done"), "c02": ("dos", "doing")})
        result = pm.plan_sync(changed, mapping, planner.snapshot())
        lines = pm.describe(result)
        self.assertEqual(lines, ["Tareas a crear: 0", "Tareas a actualizar: 1", "Actualizar: c01 (title, description, percentComplete)"])
        create = pm.describe(pm.plan_sync(rows, pm.empty_map(), {}))
        self.assertEqual(create[:2], ["Tareas a crear: 2", "Tareas a actualizar: 0"])
        self.assertNotIn("TITULO", "\n".join(lines + create))

    def test_no_changes_is_the_exact_phrase(self):
        self.assertEqual(pm.describe(pm.plan_sync([], pm.empty_map(), {})), ["sin cambios"])

    def test_bad_results_fail_closed(self):
        for bad in (None, {}, {"actions": [], "problems": [("zz", "c01")], "warnings": []},
                    {"actions": [], "problems": [], "warnings": [("zz", "c01")]},
                    {"actions": [{"op": "create", "key": "zz", "fields": {}}], "problems": [], "warnings": []},
                    {"actions": [{"op": "delete", "key": "c01", "fields": {}}], "problems": [], "warnings": []}):
            self.assertRaises(pm.MapError, pm.describe, bad)


ALLOWED_MODULES = {"sl_product": {"valid_key"},
                   "sl_boardmap": {"render_card", "parse_card", "u16len", "BOARD_FIELDS", "MapError", "DESC_MAX"},
                   "json": {"loads"}}
FORBIDDEN_NAMES = {"open", "exec", "eval", "compile", "__import__", "getattr", "setattr", "delattr", "globals",
                   "locals", "vars", "input", "__builtins__", "breakpoint",
                   "gi_frame", "cr_frame", "ag_frame", "tb_frame", "f_globals", "f_builtins", "f_locals", "f_back"}


def plannermap_problems(text):
    tree = ast.parse(text)
    problems = []
    ok_values = set()
    for node in ast.walk(tree):
        if (isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id in ALLOWED_MODULES
                and node.attr in ALLOWED_MODULES[node.value.id]):
            ok_values.add(id(node.value))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name not in ALLOWED_MODULES:
                    problems.append("import no permitido: " + alias.name)
                if alias.asname is not None:
                    problems.append("import con alias: " + alias.name)
        elif isinstance(node, ast.ImportFrom):
            problems.append("from-import no permitido")
        elif isinstance(node, ast.Name):
            if node.id in FORBIDDEN_NAMES:
                problems.append("nombre prohibido: " + node.id)
            if node.id in ALLOWED_MODULES and id(node) not in ok_values:
                problems.append("%s fuera de un atributo permitido" % node.id)
        elif isinstance(node, ast.Attribute):
            if node.attr in FORBIDDEN_NAMES:
                problems.append("atributo prohibido: " + node.attr)
            if node.attr.startswith("__") and node.attr != "__init__":
                problems.append("atributo dunder: " + node.attr)
            if (isinstance(node.value, ast.Name) and node.value.id in ALLOWED_MODULES
                    and node.attr not in ALLOWED_MODULES[node.value.id]):
                problems.append("atributo de %s no permitido: %s" % (node.value.id, node.attr))
    return problems


class Static(unittest.TestCase):
    def base(self):
        with open(MODULE_PATH, encoding="utf-8") as handle:
            return handle.read()

    def test_the_module_is_clean(self):
        self.assertEqual(plannermap_problems(self.base()), [])

    def test_the_verifier_catches_mutants(self):
        base = self.base()
        mutants = {
            "import socket\n": "import no permitido",
            "import os\n": "import no permitido",
            "import ssl\n": "import no permitido",
            "from os import path\n": "from-import",
            "x = open('f')\n": "nombre prohibido: open",
            "eval('1')\n": "nombre prohibido: eval",
            "x = getattr(json, 'os')\n": "nombre prohibido: getattr",
            "x = sl_product.read_area_file\n": "atributo de sl_product",
            "x = sl_boardmap.os\n": "atributo de sl_boardmap",
            "x = sl_boardmap.__dict__\n": "atributo dunder",
            "x = json.load\n": "atributo de json",
            "import json as j\nx = j.codecs\n": "import con alias: json",
            "_b = sl_boardmap\nx = _b.sl_product\n": "sl_boardmap fuera de un atributo",
            "x = (a for a in ()).gi_frame.f_builtins\n": "atributo prohibido: gi_frame",
        }
        for extra, reason in mutants.items():
            found = plannermap_problems(base + "\n" + extra)
            self.assertTrue(any(reason in p for p in found), (extra, found))

    def test_the_module_is_ascii_without_cr(self):
        with open(MODULE_PATH, "rb") as handle:
            data = handle.read()
        self.assertTrue(data.isascii())
        self.assertNotIn(b"\r", data.replace(b"\r\n", b"\n"))
        self.assertNotIn(b"\x00", data)

    def test_the_module_imports_only_what_the_contract_allows(self):
        tree = ast.parse(self.base())
        names = sorted(alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names)
        self.assertEqual(names, ["json", "sl_boardmap", "sl_product"])

    def test_it_adds_no_command_skill_or_managed_file(self):
        # tarjeta c37, T8a: sl_cli lo usa, pero SOLO con una importacion diferida dentro de `_plannermap` (ningun import de modulo)
        with open(os.path.join(ROOT, "tools", "sl_cli.py"), encoding="utf-8") as handle:
            tree = ast.parse(handle.read())
        for node in ast.walk(tree):
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                names = [a.name for a in node.names] + [getattr(node, "module", None) or ""]
                if "sl_plannermap" in names:
                    self.assertIn(node, [n for fn in tree.body if isinstance(fn, ast.FunctionDef) and fn.name == "_plannermap"
                                         for n in ast.walk(fn)])
        with open(os.path.join(ROOT, "install-manifest.json"), encoding="utf-8") as handle:
            self.assertNotIn("sl_plannermap", handle.read())


AUDIT_SCRIPT = r"""
import json
import os
import socket
import sys

here, tools, mod_dir, mode = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
sys.path.insert(0, tools)
sys.path.insert(0, here)
import product_ref as pr
import sl_product
import sl_board
import sl_boardmap

sys.path.insert(0, mod_dir)

EVENTS = []
ARMED = [True]
WATCH = ("open", "os.", "socket.", "urllib.", "http.client.", "subprocess.", "shutil.", "ctypes.", "import", "exec",
         "compile")


def hook(name, args):
    if ARMED[0] and name.startswith(WATCH):
        EVENTS.append([name, str(args[0])[:200] if args else "", str(args[1])[:20] if len(args) > 1 else ""])


sys.addaudithook(hook)
import sl_plannermap as pm
EVENTS.append(["marker.import_done", "", ""])

A = "A" * 27 + "1"
B = "b" * 28


def entry(**over):
    base = {"slug": "login-form", "state": "backlog", "sprint": None, "points": None, "id": None,
            "intervals": [], "measure": None, "release": None}
    base.update(over)
    return base


def rows_of(spec):
    st = pr.state_dict()
    st["cards"] = dict((k, entry(state=v)) for k, v in spec.items())
    return sl_board.preview_rows(st, dict((k, {"title": "t" + k}) for k in spec), {})


def attempt(call, *args):
    try:
        return call(*args)
    except pm.MapError:
        return None


def corpus():
    pm.parse_map(pm.serialize_map({"schema": 1, "cards": {"c01": A, "c02": B}}))
    pm.serialize_map(pm.empty_map())
    for text in (None, " " * 70000, chr(0xE9), "\r", "{", '{"schema": NaN}', '{"a": 1, "a": 2}', "[]",
                 '{"schema": 1, "cards": {"c01": "short"}}', '{"schema": 1, "cards": {"x": "%s"}}' % A):
        attempt(pm.parse_map, text)
    pm.parse_planner(pm.serialize_planner({"schema": 1, "plan": A, "bucket": B}))
    for text in (None, " " * 2000, "{", '{"schema": 1, "plan": "x", "bucket": "%s"}' % B):
        attempt(pm.parse_planner, text)
    for bad in (None, {}, {"schema": 1, "plan": "x", "bucket": B}):
        attempt(pm.serialize_planner, bad)
        attempt(pm.serialize_map, bad)
    rows = rows_of({"c01": "backlog", "c02": "doing", "c03": "cancelled"})
    wants = [pm.render_task(row) for row in rows]
    for row in (None, {}, dict(rows[0], status="x")):
        attempt(pm.render_task, row)
    for title in ("[c01] x", "x", None):
        attempt(pm.parse_title, title)
    for desc in (wants[0]["description"], "hola", "synclayer-card: c01\nestado: x", None):
        attempt(pm.parse_description, desc)
    board = dict((tid, dict(want)) for tid, want in zip((A, B, "C" * 28), wants))
    results = [pm.plan_sync(rows, pm.empty_map(), {}),
               pm.plan_sync(rows, {"schema": 1, "cards": {"c01": A, "c02": B, "c03": "C" * 28}}, board),
               pm.plan_sync(rows, {"schema": 1, "cards": {"c01": A}}, {A: dict(wants[0], title="x")}),
               pm.plan_sync(rows, {"schema": 1, "cards": {"c01": A}}, {}),
               pm.plan_sync(rows, {"schema": 1, "cards": {"c01": A, "c02": A}}, {A: wants[0]}),
               pm.plan_sync(rows[:1], {"schema": 1, "cards": {"c01": A, "c09": B}}, {A: {"x": 1}})]
    for result in results:
        pm.describe(result)
    for args in ((None, pm.empty_map(), {}), (rows, None, {}), (rows, pm.empty_map(), {"x": {}})):
        attempt(pm.plan_sync, *args)
    tasks = [{"id": A, "title": wants[0]["title"], "percentComplete": 0, "description": wants[0]["description"]},
             {"id": B, "title": "[c05] y", "percentComplete": 0, "description": None},
             {"id": "C" * 28, "title": "[c05] z", "percentComplete": 0, "description": "synclayer-card: c05\nbasura"},
             {"id": "D" * 28, "title": "ajena", "percentComplete": 50, "description": None}]
    for mp in (pm.empty_map(), {"schema": 1, "cards": {"c01": A}}, {"schema": 1, "cards": {"c05": B}}):
        attempt(pm.planner_view, mp, tasks)
        attempt(pm.planner_view, mp, tasks, {"c01", "c05"})
    attempt(pm.planner_view, None, tasks)
    attempt(pm.planner_view, pm.empty_map(), tasks + tasks[:1])
    attempt(pm.planner_view, pm.empty_map(), tasks, ["zz"])


if mode == "pure":
    corpus()
    corpus()
    ARMED[0] = False
    print(json.dumps({"events": EVENTS}))
else:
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


def foreign_events(events, mod_dir):
    """Quita solo lo que causa importar el propio archivo, y solo mientras el import de sl_plannermap esta en curso: la
    lectura de su fuente y de su .pyc, el os.listdir de mod_dir y UN compile y UN exec. Todo lo demas queda."""
    src = os.path.join(mod_dir, "sl_plannermap.py")
    cache = os.path.join(mod_dir, "__pycache__")
    left = []
    seen = {"compile": 0, "exec": 0}
    importing = False
    finished = False
    for name, first, second in events:
        if name == "marker.import_done":
            importing, finished = False, True
            continue
        if name == "import" and first == "sl_plannermap" and not finished:
            importing = True
            continue
        if importing:
            base = os.path.basename(first)
            if name == "open" and second in READ_MODES and (
                    _same(first, src) or (_same(os.path.dirname(first), cache) and base.startswith("sl_plannermap.")
                                          and base.endswith(".pyc"))):
                continue
            if name == "os.listdir" and _same(first, mod_dir):
                continue
            if name in seen and seen[name] == 0:
                seen[name] = 1
                continue
        left.append([name, first, second])
    return left


DEVNULL = os.devnull
FR = "(x for x in ()).gi_frame.f_builtins"

MUTANTS = [
    ("import socket", lambda b: b + "\nimport socket\nsocket.socket().close()\n",
     "import no permitido: socket", ("socket.__new__", None)),
    ("import os", lambda b: b + "\nimport os\nos.listdir('.')\n", "import no permitido: os", ("os.listdir", ".")),
    ("open en el modulo", lambda b: b + "\nopen(%r).close()\n" % DEVNULL, "nombre prohibido: open", ("open", DEVNULL)),
    ("open en render_task", lambda b: b + ("\n_ort = render_task\n\n\ndef render_task(row):\n"
                                           "    open(%r).close()\n    return _ort(row)\n" % DEVNULL),
     "nombre prohibido: open", ("open", DEVNULL)),
    ("open en plan_sync", lambda b: b + ("\n_ops = plan_sync\n\n\ndef plan_sync(rows, mapping, board):\n"
                                         "    open(%r).close()\n    return _ops(rows, mapping, board)\n" % DEVNULL),
     "nombre prohibido: open", ("open", DEVNULL)),
    ("open en planner_view", lambda b: b + ("\n_opv = planner_view\n\n\ndef planner_view(mapping, tasks, keys=None):\n"
                                            "    open(%r).close()\n    return _opv(mapping, tasks, keys)\n" % DEVNULL),
     "nombre prohibido: open", ("open", DEVNULL)),
    ("open en parse_planner", lambda b: b + ("\n_opp = parse_planner\n\n\ndef parse_planner(text):\n"
                                             "    open(%r).close()\n    return _opp(text)\n" % DEVNULL),
     "nombre prohibido: open", ("open", DEVNULL)),
    ("socket por frame", lambda b: b + ("\n_opm = parse_map\n_d = []\n\n\ndef parse_map(text):\n    if not _d:\n"
                                        "        _d.append(1)\n        " + FR + "['__import__']('socket').socket().close()\n"
                                        "    return _opm(text)\n"),
     "atributo prohibido: gi_frame", ("socket.__new__", None)),
    ("alias de sl_boardmap", lambda b: b + "\n_b = sl_boardmap\n_b.sl_product.os.listdir('.')\n",
     "sl_boardmap fuera de un atributo", ("os.listdir", ".")),
]


class Purity(unittest.TestCase):
    def run_script(self, mode, mod_dir=None):
        mod_dir = mod_dir or os.path.join(ROOT, "tools")
        proc = subprocess.run([sys.executable, "-I", "-B", "-c", AUDIT_SCRIPT, HERE, os.path.join(ROOT, "tools"),
                               mod_dir, mode], capture_output=True, text=True, timeout=120)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return json.loads(proc.stdout.strip().splitlines()[-1])["events"]

    def foreign(self, mod_dir=None):
        mod_dir = mod_dir or os.path.join(ROOT, "tools")
        return foreign_events(self.run_script("pure", mod_dir), mod_dir)

    def test_the_module_raises_no_io_network_or_process_event_criterion_5(self):
        self.assertEqual(self.foreign(), [])

    def test_the_hook_sees_a_real_local_connection(self):
        names = [e[0] for e in self.run_script("control")]
        self.assertTrue(any(n.startswith("socket.") for n in names), names)
        self.assertIn("socket.connect", names)

    def test_negative_control_a_clean_copy_in_a_temp_dir_gives_nothing(self):
        with open(MODULE_PATH, encoding="utf-8") as handle:
            base = handle.read()
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, "sl_plannermap.py"), "w", encoding="utf-8", newline="\n") as handle:
                handle.write(base)
            self.assertEqual(self.foreign(tmp), [])

    def test_the_filter_only_drops_what_importing_causes(self):
        bd = os.path.join(ROOT, "tools")
        src = os.path.join(bd, "sl_plannermap.py")
        done = ["marker.import_done", "", ""]
        start = ["import", "sl_plannermap", "None"]
        cases = [
            ([start, ["open", src, "rb"], done], []),
            ([start, ["open", src, "w"], done], [["open", src, "w"]]),
            ([start, ["compile", "a", ""], ["compile", "b", ""], done], [["compile", "b", ""]]),
            ([start, done, ["open", src, "rb"]], [["open", src, "rb"]]),
        ]
        for events, expected in cases:
            self.assertEqual(foreign_events(events, bd), expected, events)

    def test_every_mutant_is_caught_by_both_defenses_with_its_own_reason(self):
        with open(MODULE_PATH, encoding="utf-8") as handle:
            base = handle.read()
        for label, build, reason, (ev_name, ev_sub) in MUTANTS:
            with tempfile.TemporaryDirectory() as tmp:
                text = build(base)
                self.assertNotEqual(text, base, label)
                static = plannermap_problems(text)
                self.assertTrue(any(reason in p for p in static), "Static no vio el mutante: %s %s" % (label, static))
                with open(os.path.join(tmp, "sl_plannermap.py"), "w", encoding="utf-8", newline="\n") as handle:
                    handle.write(text)
                events = self.foreign(tmp)
            self.assertTrue(any(e[0] == ev_name and (ev_sub is None or ev_sub in e[1]) for e in events),
                            "Purity no vio el evento esperado del mutante: %s %s %s" % (label, ev_name, events))


if __name__ == "__main__":
    unittest.main()
