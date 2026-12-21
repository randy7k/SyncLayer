"""Pruebas de tools/sl_boardmap.py (tarjeta c03): mapa tarjeta -> tablero y plan de sincronizacion idempotente."""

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
import sl_board as sb  # noqa: E402
import sl_boardmap as bm  # noqa: E402
import sl_product as sp  # noqa: E402

MODULE_PATH = os.path.join(ROOT, "tools", "sl_boardmap.py")
MARK = "zqxmark"
TEST_CREDENTIAL = "KEY0123456789abcdef0123456789abcdef"
TEST_TOKEN = "ATTA0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"
ID_A = "5f0000000000000000000001"
ID_B = "5f0000000000000000000002"


def entry(**over):
    base = {"slug": "login-form", "state": "backlog", "sprint": None, "points": None, "id": None,
            "intervals": [], "measure": None, "release": None}
    base.update(over)
    return base


def make_rows(spec):
    """spec: clave -> (titulo, estado interno). Filas reales de sl_board.preview_rows."""
    st = pr.state_dict()
    st["cards"] = dict((k, entry(state=v[1])) for k, v in spec.items())
    return sb.preview_rows(st, dict((k, {"title": v[0]}) for k, v in spec.items()), {})


def good_map(cards=None):
    return {"schema": 1, "cards": dict(cards or {})}


def map_text(cards):
    return bm.serialize_map(good_map(cards))


class FakeBoard:
    """Tablero simulado (solo pruebas): aplica acciones y guarda las tarjetas con la lista blanca."""

    def __init__(self):
        self.cards = {}
        self.counter = 0
        self.calls = []

    def snapshot(self):
        return copy.deepcopy(self.cards)

    def apply(self, actions):
        created = {}
        for action in actions:
            self.calls.append((action["op"], action["key"]))
            if action["op"] == "create":
                self.counter += 1
                tid = "%024x" % (0x5f0000000000000000000000 + self.counter)
                fields = dict(action["fields"])
                del fields["key"]
                self.cards[tid] = fields
                created[action["key"]] = tid
            else:
                self.cards[action["id"]].update(copy.deepcopy(action["fields"]))
        return created

    def delete(self, tid):
        del self.cards[tid]


def sync(rows, mapping, board):
    """Una sincronizacion completa contra el tablero simulado: plan, aplicar, actualizar el mapa."""
    result = bm.plan_sync(rows, mapping, board.snapshot())
    created = board.apply(result["actions"])
    new = good_map(mapping["cards"])
    new["cards"].update(created)
    return result, new


class Format(unittest.TestCase):
    def reason(self, text):
        with self.assertRaises(bm.MapError) as ctx:
            bm.parse_map(text)
        self.assertIn(ctx.exception.reason, bm.ERROR_REASONS)
        return ctx.exception.reason

    def test_empty_map_and_its_text(self):
        self.assertEqual(bm.empty_map(), {"schema": 1, "cards": {}})
        self.assertEqual(bm.serialize_map(bm.empty_map()), '{\n "cards": {},\n "schema": 1\n}\n')
        self.assertEqual(bm.parse_map(bm.serialize_map(bm.empty_map())), bm.empty_map())

    def test_canonical_text_sorted_by_key_number_one_entry_per_line(self):
        text = map_text({"c10": ID_B, "c02": ID_A, "c100": ID_A.replace("1", "3")})
        self.assertEqual(text, '{\n "cards": {\n  "c02": "%s",\n  "c10": "%s",\n  "c100": "%s"\n },\n "schema": 1\n}\n'
                         % (ID_A, ID_B, ID_A.replace("1", "3")))
        self.assertTrue(text.isascii())
        self.assertNotIn("\r", text)
        self.assertTrue(text.endswith("}\n"))

    def test_round_trip(self):
        for cards in ({}, {"c01": ID_A}, {"c01": ID_A, "c02": ID_B, "c2000": "0123456789abcdef01234567"}):
            data = good_map(cards)
            text = bm.serialize_map(data)
            self.assertEqual(bm.parse_map(text), data)
            self.assertEqual(bm.serialize_map(bm.parse_map(text)), text)

    def test_the_text_is_valid_json_with_the_documented_shape(self):
        self.assertEqual(json.loads(map_text({"c01": ID_A})), {"schema": 1, "cards": {"c01": ID_A}})

    def test_parse_accepts_non_canonical_order_and_spacing(self):
        text = '{"schema": 1, "cards": {"c02": "%s", "c01": "%s"}}' % (ID_B, ID_A)
        self.assertEqual(bm.parse_map(text), good_map({"c01": ID_A, "c02": ID_B}))

    def test_rejections_by_reason(self):
        ok = map_text({"c01": ID_A})
        cases = [
            (None, "not_text"), (b"{}", "not_text"), (3, "not_text"),
            (" " * 65537, "too_big"),
            (ok.replace("c01", "c01" + chr(0xE9)), "not_ascii"), (chr(0xFEFF) + ok, "not_ascii"),
            (ok.replace("\n", "\r\n"), "crlf"),
            ("{", "bad_json"), ("", "bad_json"), ("nope", "bad_json"), ('{"schema": NaN, "cards": {}}', "bad_json"),
            ('{"schema": Infinity, "cards": {}}', "bad_json"), ("[" * 60000, "bad_json"),
            ('{"schema": 1, "schema": 1, "cards": {}}', "duplicate_key"),
            ('{"schema": 1, "cards": {"c01": "%s", "c01": "%s"}}' % (ID_A, ID_B), "duplicate_key"),
            ("[]", "not_object"), ('"x"', "not_object"), ("1", "not_object"), ("null", "not_object"),
            ('{"cards": {}}', "bad_schema"), ('{"schema": 1}', "bad_schema"),
            ('{"schema": 1, "cards": {}, "extra": 1}', "bad_schema"),
            ('{"schema": 2, "cards": {}}', "bad_schema"), ('{"schema": true, "cards": {}}', "bad_schema"),
            ('{"schema": "1", "cards": {}}', "bad_schema"), ('{"schema": 1.0, "cards": {}}', "bad_schema"),
            ('{"schema": 1, "cards": []}', "bad_schema"), ('{"schema": 1, "cards": null}', "bad_schema"),
            ('{"schema": 1, "cards": {"x1": "%s"}}' % ID_A, "bad_card_key"),
            ('{"schema": 1, "cards": {"C01": "%s"}}' % ID_A, "bad_card_key"),
            ('{"schema": 1, "cards": {"c1": "%s"}}' % ID_A, "bad_card_key"),
            ('{"schema": 1, "cards": {"c2001": "%s"}}' % ID_A, "bad_card_key"),
            ('{"schema": 1, "cards": {"c01 ": "%s"}}' % ID_A, "bad_card_key"),
            ('{"schema": 1, "cards": {"c01": 5}}', "bad_trello_id"),
            ('{"schema": 1, "cards": {"c01": null}}', "bad_trello_id"),
            ('{"schema": 1, "cards": {"c01": ["%s"]}}' % ID_A, "bad_trello_id"),
            ('{"schema": 1, "cards": {"c01": {"id": "%s"}}}' % ID_A, "bad_trello_id"),
        ]
        for text, reason in cases:
            self.assertEqual(self.reason(text), reason, repr(text)[:80])

    def test_too_many_entries(self):
        keys = ["c%02d" % n for n in range(1, 100)] + ["c%d" % n for n in range(100, 1002)]
        self.assertEqual(len(keys), 1001)
        text = json.dumps({"schema": 1, "cards": dict((k, ID_A) for k in keys)})
        self.assertLessEqual(len(text), bm.MAP_MAX_CHARS)
        self.assertEqual(self.reason(text), "too_many")
        full = dict((k, ID_A) for k in keys[:1000])
        self.assertEqual(len(bm.parse_map(bm.serialize_map(good_map(full)))["cards"]), 1000)
        self.assertLessEqual(len(bm.serialize_map(good_map(full))), bm.MAP_MAX_CHARS)

    def test_trello_id_shapes(self):
        for value in (ID_A, "0123456789abcdef01234567", "a" * 24):
            self.assertTrue(bm.valid_trello_id(value), value)
        for value in ("", "A" * 24, "a" * 23, "a" * 25, "g" * 24, ("a" * 23) + " ", ("a" * 23) + "\n", None, 5, b"a" * 24,
                      ["a" * 24], TEST_CREDENTIAL, TEST_TOKEN):
            self.assertFalse(bm.valid_trello_id(value), repr(value))

    def test_a_str_subclass_is_not_a_trello_id_or_key(self):
        class Evil(str):
            def __eq__(self, other):
                return True

            __hash__ = str.__hash__

        self.assertFalse(bm.valid_trello_id(Evil("a" * 24)))
        with self.assertRaises(bm.MapError):
            bm.serialize_map({"schema": 1, "cards": {"c01": Evil("a" * 24)}})
        with self.assertRaises(bm.MapError):
            bm.serialize_map({"schema": 1, "cards": {Evil("c01"): ID_A}})

    def test_serialize_validates_and_never_writes_something_parse_rejects(self):
        for bad in (None, [], {}, {"schema": 1}, {"schema": 2, "cards": {}}, {"schema": 1, "cards": {"c01": "x"}},
                    {"schema": 1, "cards": {"x": ID_A}}, {"schema": 1, "cards": {}, "extra": 1},
                    {"schema": True, "cards": {}}, {1: 2}):
            with self.assertRaises(bm.MapError):
                bm.serialize_map(bad)

    def test_error_messages_are_fixed_and_never_repeat_data(self):
        for text in ('{"schema": 1, "cards": {"c01": "%s"}}' % MARK, '{"schema": 1, "cards": {"%s": "%s"}}' % (MARK, ID_A),
                     '{"%s": 1}' % MARK, "{" + MARK, '{"schema": 1, "cards": {"c01": "%s"}}' % TEST_CREDENTIAL):
            with self.assertRaises(bm.MapError) as ctx:
                bm.parse_map(text)
            shown = (str(ctx.exception) + repr(ctx.exception.args)).lower()
            self.assertNotIn(MARK, shown)
            self.assertNotIn("key0123", shown)
            self.assertIsNone(ctx.exception.__context__)
            self.assertIsNone(ctx.exception.__cause__)

    def test_the_input_is_not_modified(self):
        data = good_map({"c02": ID_B, "c01": ID_A})
        before = json.dumps(data, sort_keys=True)
        bm.serialize_map(data)
        bm.validate_map(data)
        self.assertEqual(json.dumps(data, sort_keys=True), before)


class Secrets(unittest.TestCase):
    """Criterio 4: el mapa no puede contener la credencial de prueba."""

    SECRETS = (TEST_CREDENTIAL, TEST_TOKEN, "https://trello.com/b/abcd1234/x", "key=" + TEST_CREDENTIAL, "")

    def test_a_credential_as_a_card_id_is_rejected(self):
        for secret in self.SECRETS:
            text = json.dumps({"schema": 1, "cards": {"c01": secret}})
            with self.assertRaises(bm.MapError) as ctx:
                bm.parse_map(text)
            self.assertEqual(ctx.exception.reason, "bad_trello_id")
            with self.assertRaises(bm.MapError):
                bm.serialize_map({"schema": 1, "cards": {"c01": secret}})

    def test_a_credential_as_a_card_key_is_rejected(self):
        for secret in self.SECRETS:
            with self.assertRaises(bm.MapError) as ctx:
                bm.parse_map(json.dumps({"schema": 1, "cards": {secret: ID_A}}))
            self.assertEqual(ctx.exception.reason, "bad_card_key")

    def test_a_credential_as_an_extra_key_is_rejected(self):
        for secret in self.SECRETS:
            for text in (json.dumps({"schema": 1, "cards": {}, secret: "x"}),
                         json.dumps({"schema": 1, "cards": {}, "token": secret}),
                         json.dumps({"schema": 1, "cards": {}, "key": secret})):
                with self.assertRaises(bm.MapError) as ctx:
                    bm.parse_map(text)
                self.assertEqual(ctx.exception.reason, "bad_schema")

    def test_a_credential_in_the_schema_value_is_rejected(self):
        with self.assertRaises(bm.MapError):
            bm.parse_map(json.dumps({"schema": TEST_CREDENTIAL, "cards": {}}))

    def test_a_valid_map_never_contains_the_test_credential(self):
        cards = dict(("c%02d" % n, "%024x" % (0xabcdef0123456789abcdef + n)) for n in range(1, 40))
        text = bm.serialize_map(good_map(cards))
        for secret in (TEST_CREDENTIAL, TEST_TOKEN, "KEY", "ATTA", "key", "token", "secret"):
            self.assertNotIn(secret.lower(), text.replace("c0", "c ").lower().replace("cards", "").replace("schema", ""))
        self.assertNotIn(TEST_CREDENTIAL, text)
        self.assertNotIn(TEST_TOKEN, text)

    def test_the_only_strings_of_a_map_are_keys_ids_and_two_fixed_names(self):
        data = bm.parse_map(map_text({"c01": ID_A, "c02": ID_B}))
        strings = set([data["cards"][k] for k in data["cards"]] + list(data["cards"]) + list(data))
        self.assertEqual(strings, set([ID_A, ID_B, "c01", "c02", "cards", "schema"]))

    def test_the_documented_location_and_format_constants(self):
        self.assertEqual(bm.MAP_KEYS, ("cards", "schema"))
        self.assertEqual(bm.SCHEMA, 1)
        self.assertEqual(bm.TRELLO_ID_LEN, 24)


class Plan(unittest.TestCase):
    def rows(self):
        return make_rows({"c01": ("Uno", "backlog"), "c02": ("Dos", "doing"), "c03": ("Tres", "done")})

    def test_empty_map_creates_everything_in_key_order(self):
        result = bm.plan_sync(self.rows(), bm.empty_map(), {})
        self.assertEqual([(a["op"], a["key"]) for a in result["actions"]],
                         [("create", "c01"), ("create", "c02"), ("create", "c03")])
        self.assertFalse(result["unchanged"])
        self.assertFalse(result["blocked"])
        self.assertEqual(result["problems"], [])
        self.assertEqual(result["warnings"], [])

    def test_create_payload_is_exactly_the_whitelist(self):
        for action in bm.plan_sync(self.rows(), bm.empty_map(), {})["actions"]:
            self.assertEqual(sorted(action), ["fields", "key", "op"])
            self.assertEqual(tuple(action["fields"]), sb.FIELDS)

    def test_payload_never_carries_foreign_data(self):
        st = pr.state_dict()
        slug = "a-" + MARK
        st["cards"] = {"c07": entry(slug=slug, state="doing", sprint=1, points=3, id="s1-c07-" + slug)}
        rows = sb.preview_rows(st, {"c07": {"title": "Visible", "description": MARK, "branch": "card/" + MARK}}, {})
        out = repr(bm.plan_sync(rows, bm.empty_map(), {})).lower()
        self.assertNotIn(MARK, out)
        self.assertNotIn("card/", out)

    def test_unchanged_card_gives_nothing(self):
        rows = self.rows()
        board = {ID_A: dict((n, rows[0][n]) for n in bm.BOARD_FIELDS)}
        result = bm.plan_sync(rows[:1], good_map({"c01": ID_A}), board)
        self.assertEqual(result["actions"], [])
        self.assertTrue(result["unchanged"])
        self.assertFalse(result["blocked"])

    def test_update_carries_only_the_changed_fields(self):
        rows = self.rows()
        card = dict((n, rows[0][n]) for n in bm.BOARD_FIELDS)
        card["title"] = "Otro"
        card["points"] = 8
        result = bm.plan_sync(rows[:1], good_map({"c01": ID_A}), {ID_A: card})
        self.assertEqual(result["actions"], [{"op": "update", "key": "c01", "id": ID_A,
                                              "fields": {"title": "Uno", "points": None}}])
        self.assertFalse(result["unchanged"])

    def test_each_field_change_is_detected(self):
        st = pr.state_dict()
        st["cards"] = {"c01": entry(state="done", points=3, release="1.0.0",
                                    measure=pr.measure_dict(input_tokens=5))}
        rows = sb.preview_rows(st, {"c01": {"title": "T"}}, {"1.0.0": ("ok", "n")})
        base = dict((n, rows[0][n]) for n in bm.BOARD_FIELDS)
        self.assertEqual(bm.plan_sync(rows, good_map({"c01": ID_A}), {ID_A: base})["actions"], [])
        changes = {"title": "x", "status": "Backlog", "points": 4, "tokens": 6,
                   "release": {"version": "1.0.0", "notes": "m", "notes_state": "ok"}}
        for name, value in changes.items():
            card = copy.deepcopy(base)
            card[name] = value
            actions = bm.plan_sync(rows, good_map({"c01": ID_A}), {ID_A: card})["actions"]
            self.assertEqual([list(a["fields"]) for a in actions], [[name]], name)
            self.assertEqual(actions[0]["fields"][name], rows[0][name])

    def test_unrelated_board_cards_are_ignored_even_if_malformed(self):
        rows = self.rows()
        board = {ID_B: {"anything": 1}}
        result = bm.plan_sync(rows[:1], bm.empty_map(), board)
        self.assertEqual([a["op"] for a in result["actions"]], ["create"])

    def test_missing_board_card_blocks_and_is_never_recreated(self):
        rows = self.rows()
        result = bm.plan_sync(rows, good_map({"c01": ID_A}), {})
        self.assertEqual(result["problems"], [("missing_board_card", "c01")])
        self.assertTrue(result["blocked"])
        self.assertEqual(result["actions"], [])
        self.assertFalse(result["unchanged"])

    def test_duplicate_trello_id_blocks_both_keys(self):
        rows = self.rows()
        card = dict((n, rows[0][n]) for n in bm.BOARD_FIELDS)
        result = bm.plan_sync(rows, good_map({"c01": ID_A, "c02": ID_A}), {ID_A: card})
        self.assertEqual(result["problems"], [("duplicate_id", "c01"), ("duplicate_id", "c02")])
        self.assertEqual(result["actions"], [])

    def test_orphan_is_a_warning_not_a_deletion_and_not_a_block(self):
        rows = self.rows()[:1]
        card = dict((n, rows[0][n]) for n in bm.BOARD_FIELDS)
        result = bm.plan_sync(rows, good_map({"c01": ID_A, "c09": ID_B}), {ID_A: card, ID_B: {"x": 1}})
        self.assertEqual(result["warnings"], [("orphan", "c09")])
        self.assertEqual(result["problems"], [])
        self.assertEqual(result["actions"], [])
        self.assertTrue(result["unchanged"])
        self.assertFalse(result["blocked"])

    def test_map_full_blocks_a_plan_that_would_exceed_the_limit(self):
        spec = dict(("c%d" % n, ("T", "backlog")) for n in range(10, bm.MAX_ENTRIES + 11))
        rows = make_rows(spec)
        self.assertEqual(len(rows), bm.MAX_ENTRIES + 1)
        result = bm.plan_sync(rows, bm.empty_map(), {})
        self.assertTrue(result["blocked"])
        self.assertEqual(result["actions"], [])
        self.assertEqual([r for r, _k in result["problems"]], ["map_full"])
        self.assertEqual(result["problems"][0][1], "c%d" % (bm.MAX_ENTRIES + 10))
        lines = bm.describe(result)
        self.assertEqual(lines[-1], "No se escribe nada hasta resolver los bloqueos")
        self.assertTrue(any(l.startswith("Bloqueado: el mapa superaria") for l in lines))

    def test_map_full_boundary_exactly_the_limit_is_fine(self):
        spec = dict(("c%d" % n, ("T", "backlog")) for n in range(10, bm.MAX_ENTRIES + 10))
        result = bm.plan_sync(make_rows(spec), bm.empty_map(), {})
        self.assertFalse(result["blocked"])
        self.assertEqual(len(result["actions"]), bm.MAX_ENTRIES)

    def test_map_full_counts_existing_entries(self):
        rows = make_rows({"c1500": ("T", "backlog"), "c1501": ("T", "backlog")})
        cards = dict(("c%d" % n, "%024x" % (0x5f0000000000000000000000 + n)) for n in range(10, 10 + bm.MAX_ENTRIES - 1))
        full = bm.plan_sync(rows, good_map(cards), {})
        self.assertEqual([r for r, _k in full["problems"]], ["map_full"])
        cards.popitem()
        self.assertFalse(bm.plan_sync(rows, good_map(cards), {})["blocked"])

    def test_tokens_up_to_four_times_the_measure_max_plan_fine(self):
        st = pr.state_dict()
        big = sp.MEASURE_MAX
        st["cards"] = {"c01": entry(state="done", points=1, measure=pr.measure_dict(
            input_tokens=big, output_tokens=big, cache_creation_tokens=big, cache_read_tokens=big))}
        rows = sb.preview_rows(st, {"c01": {"title": "T"}}, {})
        self.assertEqual(rows[0]["tokens"], 4 * big)
        self.assertFalse(bm.plan_sync(rows, bm.empty_map(), {})["blocked"])
        board = {ID_A: dict((n, rows[0][n]) for n in bm.BOARD_FIELDS)}
        self.assertEqual(bm.plan_sync(rows, good_map({"c01": ID_A}), board)["actions"], [])
        board[ID_A]["tokens"] = 4 * big + 1
        self.assertEqual(bm.plan_sync(rows, good_map({"c01": ID_A}), board)["problems"], [("bad_board_card", "c01")])

    def test_release_values_are_type_checked(self):
        rows = self.rows()[:1]
        good = dict((n, rows[0][n]) for n in bm.BOARD_FIELDS)

        class Str(str):
            def __ne__(self, other):
                return False

            def __eq__(self, other):
                return True

            __hash__ = str.__hash__

        bads = [{"version": 5, "notes": [1], "notes_state": None},
                {"version": "1.0.0", "notes": None, "notes_state": "ok"},
                {"version": "1.0.0", "notes": "n", "notes_state": "absent"},
                {"version": "1.0.0", "notes": None, "notes_state": "weird"},
                {"version": "1.0", "notes": None, "notes_state": "absent"},
                {"version": "1.0.0", "notes": b"n", "notes_state": "ok"},
                {"version": Str("1.0.0"), "notes": None, "notes_state": "absent"},
                {"version": "1.0.0", "notes": Str("n"), "notes_state": "ok"},
                {"version": "1.0.0", "notes": None, "notes_state": Str("absent")},
                {"version": "1.0.0", "notes": "n", "notes_state": Str("ok")}]
        for bad in bads:
            card = dict(good, release=bad)
            result = bm.plan_sync(rows, good_map({"c01": ID_A}), {ID_A: card})
            self.assertEqual(result["problems"], [("bad_board_card", "c01")], bad)
            self.assertFalse(result["unchanged"])
        # una subclase hostil en el titulo tampoco da 'sin cambios'
        result = bm.plan_sync(rows, good_map({"c01": ID_A}), {ID_A: dict(good, title=Str("otro"))})
        self.assertEqual(result["problems"], [("bad_board_card", "c01")])

    def test_malformed_board_card_blocks(self):
        rows = self.rows()[:1]
        good = dict((n, rows[0][n]) for n in bm.BOARD_FIELDS)
        bads = [{}, dict(good, extra=1), dict((k, v) for k, v in good.items() if k != "title"), dict(good, title=5),
                dict(good, status="Nope"), dict(good, points="3"), dict(good, points=True), dict(good, points=-1),
                dict(good, tokens=1.5), dict(good, release="1.0.0"), dict(good, release={"version": "1"}),
                dict(good, key="c01"), [], None, "x", 5]
        for bad in bads:
            result = bm.plan_sync(rows, good_map({"c01": ID_A}), {ID_A: bad})
            self.assertEqual(result["problems"], [("bad_board_card", "c01")], bad)
            self.assertEqual(result["actions"], [])
            self.assertTrue(result["blocked"])

    def test_a_blocking_problem_empties_actions_even_with_creates_pending(self):
        rows = self.rows()
        result = bm.plan_sync(rows, good_map({"c02": ID_A}), {})
        self.assertEqual(result["problems"], [("missing_board_card", "c02")])
        self.assertEqual(result["actions"], [])

    def test_problems_come_in_key_order(self):
        rows = make_rows({"c03": ("T", "backlog"), "c10": ("T", "backlog"), "c02": ("T", "backlog")})
        mapping = good_map({"c10": ID_A, "c03": ID_B, "c02": "5f0000000000000000000003"})
        result = bm.plan_sync(rows, mapping, {})
        self.assertEqual([k for _r, k in result["problems"]], ["c02", "c03", "c10"])

    def test_bad_input_shapes_raise_fixed_error(self):
        rows = self.rows()
        good = good_map()
        row = dict(rows[0])
        bad_calls = [
            (None, good, {}), ({}, good, {}), (rows, None, {}), (rows, {}, {}), (rows, dict(good, extra=1), {}),
            (rows, good, None), (rows, good, []), (rows, good, {"short": {}}), (rows, good, {TEST_CREDENTIAL: {}}),
            ([row, row], good, {}), ([dict(row, extra=1)], good, {}), ([dict(row, key="x")], good, {}),
            ([dict(row, title=None)], good, {}), ([dict(row, status="Nope")], good, {}),
            ([dict(row, points="1")], good, {}), ([dict(row, release="v")], good, {}), (["row"], good, {}),
            (rows, {"schema": 1, "cards": {"c01": TEST_CREDENTIAL}}, {}),
        ]
        for args in bad_calls:
            with self.assertRaises(bm.MapError) as ctx:
                bm.plan_sync(*args)
            self.assertEqual(ctx.exception.reason, "bad_input", args)
            self.assertIsNone(ctx.exception.__context__)

    def test_inputs_are_not_modified_and_payloads_are_copies(self):
        st = pr.state_dict()
        st["cards"] = {"c01": entry(state="done", release="1.0.0")}
        rows = sb.preview_rows(st, {"c01": {"title": "T"}}, {"1.0.0": ("ok", "n")})
        mapping = good_map({"c05": ID_B})
        board = {ID_A: {"title": "x"}}
        before = json.dumps([rows, mapping, board], sort_keys=True)
        result = bm.plan_sync(rows, mapping, board)
        self.assertEqual(json.dumps([rows, mapping, board], sort_keys=True), before)
        result["actions"][0]["fields"]["release"]["notes"] = "mutado"
        self.assertEqual(rows[0]["release"]["notes"], "n")


class SimulatedBoard(unittest.TestCase):
    """Criterios 2 y 3: repetir la sincronizacion no crea ni duplica y la vista previa dice «sin cambios»."""

    SPEC = {"c01": ("Uno", "backlog"), "c02": ("Dos", "doing"), "c03": ("Tres", "done")}

    def test_first_sync_creates_all_and_yields_a_valid_map(self):
        board = FakeBoard()
        result, mapping = sync(make_rows(self.SPEC), bm.empty_map(), board)
        self.assertEqual(len(board.cards), 3)
        self.assertEqual(sorted(mapping["cards"]), ["c01", "c02", "c03"])
        self.assertEqual(len(set(mapping["cards"].values())), 3)
        self.assertEqual(bm.parse_map(bm.serialize_map(mapping)), mapping)
        for key, tid in mapping["cards"].items():
            self.assertTrue(bm.valid_trello_id(tid))
            self.assertEqual(board.cards[tid]["title"], self.SPEC[key][0])
        self.assertEqual(bm.describe(result)[0], "Tarjetas a crear: 3")

    def test_second_sync_without_changes_writes_nothing_and_says_sin_cambios(self):
        board = FakeBoard()
        rows = make_rows(self.SPEC)
        _first, mapping = sync(rows, bm.empty_map(), board)
        calls_before = list(board.calls)
        snapshot = board.snapshot()
        count = len(board.cards)
        for _ in range(3):
            result, mapping = sync(rows, mapping, board)
            self.assertEqual(result["actions"], [])
            self.assertTrue(result["unchanged"])
            self.assertEqual(bm.describe(result), ["sin cambios"])
        self.assertEqual(len(board.cards), count)
        self.assertEqual(board.snapshot(), snapshot)
        self.assertEqual(board.calls, calls_before)

    def test_a_changed_title_gives_exactly_one_update_and_no_create(self):
        board = FakeBoard()
        _first, mapping = sync(make_rows(self.SPEC), bm.empty_map(), board)
        spec = dict(self.SPEC, c02=("Dos renombrada", "doing"))
        result, mapping = sync(make_rows(spec), mapping, board)
        self.assertEqual([(a["op"], a["key"]) for a in result["actions"]], [("update", "c02")])
        self.assertEqual(list(result["actions"][0]["fields"]), ["title"])
        self.assertEqual(len(board.cards), 3)
        self.assertEqual(board.cards[mapping["cards"]["c02"]]["title"], "Dos renombrada")
        again, _m = sync(make_rows(spec), mapping, board)
        self.assertTrue(again["unchanged"])

    def test_a_new_repository_card_creates_only_that_one(self):
        board = FakeBoard()
        _first, mapping = sync(make_rows(self.SPEC), bm.empty_map(), board)
        spec = dict(self.SPEC, c04=("Cuatro", "todo"))
        result, mapping = sync(make_rows(spec), mapping, board)
        self.assertEqual([(a["op"], a["key"]) for a in result["actions"]], [("create", "c04")])
        self.assertEqual(len(board.cards), 4)

    def test_a_status_change_is_an_update_of_status_only(self):
        board = FakeBoard()
        _first, mapping = sync(make_rows(self.SPEC), bm.empty_map(), board)
        spec = dict(self.SPEC, c01=("Uno", "doing"))
        result, _m = sync(make_rows(spec), mapping, board)
        self.assertEqual([(a["op"], a["key"], list(a["fields"])) for a in result["actions"]],
                         [("update", "c01", ["status"])])

    def test_a_deleted_board_card_is_reported_and_not_recreated(self):
        board = FakeBoard()
        rows = make_rows(self.SPEC)
        _first, mapping = sync(rows, bm.empty_map(), board)
        board.delete(mapping["cards"]["c02"])
        count = len(board.cards)
        result, same = sync(rows, mapping, board)
        self.assertEqual(result["problems"], [("missing_board_card", "c02")])
        self.assertEqual(result["actions"], [])
        self.assertEqual(len(board.cards), count)
        self.assertEqual(same, mapping)
        self.assertNotIn("sin cambios", bm.describe(result))

    def test_a_lost_map_after_a_create_is_not_handled_here(self):
        # c04: si el crear llego al tablero pero el mapa se perdio (tiempo de espera), este modulo no lo detecta:
        # sin entrada en el mapa planea otro create. Documentado; lo resuelve la tarjeta c04 (leer antes de crear).
        board = FakeBoard()
        rows = make_rows(self.SPEC)
        sync(rows, bm.empty_map(), board)
        result = bm.plan_sync(rows, bm.empty_map(), board.snapshot())
        self.assertEqual([a["op"] for a in result["actions"]], ["create"] * 3)

    def test_cancelled_cards_are_synced_like_any_other(self):
        board = FakeBoard()
        spec = dict(self.SPEC, c05=("Cinco", "cancelled"))
        result, mapping = sync(make_rows(spec), bm.empty_map(), board)
        self.assertIn("c05", mapping["cards"])
        self.assertEqual(board.cards[mapping["cards"]["c05"]]["status"], "Cancelled")

    def test_the_serialized_map_of_a_sync_has_no_credential(self):
        board = FakeBoard()
        board.cards[ID_B] = {"title": TEST_CREDENTIAL, "status": "Backlog", "points": None, "tokens": None,
                             "release": None}
        spec = dict(self.SPEC, c06=("Seis " + TEST_CREDENTIAL, "backlog"))
        _first, mapping = sync(make_rows(spec), bm.empty_map(), board)
        self.assertIn("c06", mapping["cards"])
        self.assertTrue(any(TEST_CREDENTIAL in c["title"] for c in board.cards.values()))
        self.assertNotIn(TEST_CREDENTIAL, bm.serialize_map(mapping))
        self.assertNotIn("KEY", bm.serialize_map(mapping))


class Describe(unittest.TestCase):
    def test_unchanged_is_the_exact_phrase(self):
        result = bm.plan_sync([], bm.empty_map(), {})
        self.assertTrue(result["unchanged"])
        self.assertEqual(bm.describe(result), ["sin cambios"])

    def test_unchanged_with_orphans_keeps_the_phrase_and_adds_the_warning(self):
        result = bm.plan_sync([], good_map({"c09": ID_A}), {})
        lines = bm.describe(result)
        self.assertEqual(lines[0], "sin cambios")
        self.assertEqual(lines[1:], ["Aviso: la tarjeta c09 esta en el mapa pero ya no en el repositorio (no se borra)"])

    def test_changes_never_say_sin_cambios(self):
        rows = make_rows({"c01": ("Uno", "backlog")})
        lines = bm.describe(bm.plan_sync(rows, bm.empty_map(), {}))
        self.assertEqual(lines, ["Tarjetas a crear: 1", "Tarjetas a actualizar: 0", "Crear: c01"])
        self.assertNotIn("sin cambios", " ".join(lines))

    def test_update_lines_name_whitelisted_fields_only(self):
        rows = make_rows({"c01": ("Uno", "backlog")})
        card = dict((n, rows[0][n]) for n in bm.BOARD_FIELDS)
        card["title"] = MARK
        card["status"] = "Done"
        lines = bm.describe(bm.plan_sync(rows, good_map({"c01": ID_A}), {ID_A: card}))
        self.assertEqual(lines, ["Tarjetas a crear: 0", "Tarjetas a actualizar: 1", "Actualizar: c01 (title, status)"])

    def test_blocked_lines_are_fixed_and_stop_the_write(self):
        rows = make_rows({"c01": ("Uno", "backlog")})
        lines = bm.describe(bm.plan_sync(rows, good_map({"c01": ID_A}), {}))
        self.assertEqual(lines, ["Bloqueado: la tarjeta c01 esta en el mapa pero no en el tablero (no se recrea)",
                                 "No se escribe nada hasta resolver los bloqueos"])

    def test_no_foreign_data_is_echoed(self):
        rows = make_rows({"c01": ("Titulo " + MARK, "backlog")})
        result = bm.plan_sync(rows, good_map({"c01": ID_A, "c09": ID_B}), {ID_A: {"title": MARK}})
        text = "\n".join(bm.describe(result)).lower()
        self.assertNotIn(MARK, text)
        self.assertNotIn(ID_A, text)
        self.assertNotIn(ID_B, text)
        for line in bm.describe(bm.plan_sync(rows, bm.empty_map(), {})):
            self.assertNotIn(MARK, line.lower())

    def test_describe_rejects_a_malformed_result(self):
        for bad in (None, {}, {"actions": [], "problems": [], "warnings": [("zz", "c01")]},
                    {"actions": [], "problems": [("zz", "c01")], "warnings": []},
                    {"actions": [], "problems": [("duplicate_id", MARK)], "warnings": []},
                    {"actions": [{"op": "create", "key": MARK}], "problems": [], "warnings": []},
                    {"actions": [5], "problems": [], "warnings": []},
                    {"actions": [None], "problems": [], "warnings": []},
                    {"actions": [{"key": "c01", "fields": {}}], "problems": [], "warnings": []},
                    {"actions": [{"op": "delete", "key": "c01", "fields": {}}], "problems": [], "warnings": []},
                    {"actions": [{"op": 5, "key": "c01", "fields": {}}], "problems": [], "warnings": []},
                    {"actions": [{"op": "create", "key": "c01"}], "problems": [], "warnings": []},
                    {"actions": [{"op": "update", "key": "c01", "fields": []}], "problems": [], "warnings": []},
                    {"actions": [{"op": "create", "key": 5, "fields": {}}], "problems": [], "warnings": []},
                    {"actions": [], "problems": [5], "warnings": []},
                    {"actions": [], "problems": [("duplicate_id",)], "warnings": []},
                    {"actions": [], "problems": [["duplicate_id", "c01"]], "warnings": []},
                    {"actions": [], "problems": [("duplicate_id", "c01", "x")], "warnings": []},
                    {"actions": [], "problems": [(5, "c01")], "warnings": []},
                    {"actions": [], "problems": [], "warnings": [None]},
                    {"actions": [], "problems": [], "warnings": [("orphan",)]},
                    {"actions": [], "problems": [("orphan", "c01")], "warnings": []},
                    {"actions": [], "problems": [], "warnings": [("missing_board_card", "c01")]}):
            with self.assertRaises(bm.MapError) as ctx:
                bm.describe(bad)
            self.assertEqual(ctx.exception.reason, "bad_input")

    def test_lines_are_ascii(self):
        rows = make_rows({"c01": ("Uno", "backlog")})
        for result in (bm.plan_sync(rows, bm.empty_map(), {}), bm.plan_sync(rows, good_map({"c01": ID_A}), {}),
                       bm.plan_sync([], good_map({"c09": ID_A}), {})):
            for line in bm.describe(result):
                self.assertTrue(line.isascii(), line)


# --- verificador estatico (defensa en profundidad; la garantia es la prueba de eventos del interprete) ---

ALLOWED_MODULES = {"sl_product": {"valid_key", "STATUS_OF_STATE", "MEASURE_MAX", "VERSION_RE"},
                   "sl_board": {"FIELDS", "RELEASE_FIELDS", "NOTES_STATES"},
                   "json": {"loads"}}
FORBIDDEN_NAMES = {"open", "exec", "eval", "compile", "__import__", "getattr", "setattr", "delattr", "globals",
                   "locals", "vars", "input", "__builtins__", "breakpoint",
                   "gi_frame", "cr_frame", "ag_frame", "tb_frame", "f_globals", "f_builtins", "f_locals", "f_back"}


def boardmap_problems(text):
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
        self.assertEqual(boardmap_problems(self.base()), [])

    def test_the_verifier_catches_mutants(self):
        base = self.base()
        mutants = {
            "import socket\n": "import no permitido",
            "import os\n": "import no permitido",
            "import re\n": "import no permitido: re",
            "from os import path\n": "from-import",
            "x = open('f')\n": "nombre prohibido: open",
            "eval('1')\n": "nombre prohibido: eval",
            "exec('1')\n": "nombre prohibido: exec",
            "x = __import__('os')\n": "nombre prohibido",
            "x = getattr(json, 'os')\n": "nombre prohibido: getattr",
            "x = globals()\n": "nombre prohibido: globals",
            "x = sl_product.read_area_file\n": "atributo de sl_product",
            "x = sl_product.os\n": "atributo de sl_product",
            "x = sl_board.preview_rows\n": "atributo de sl_board",
            "x = json.load\n": "atributo de json",
            "x = json.codecs\n": "atributo de json",
            "x = sl_product.__dict__\n": "atributo dunder",
            "x = y.open('f')\n": "atributo prohibido: open",
            "import json as j\nx = j.codecs\n": "import con alias: json",
            "_p = sl_board\nx = _p.sl_product\n": "sl_board fuera de un atributo",
            "_j = json\nx = _j.codecs\n": "json fuera de un atributo",
            "x = (a for a in ()).gi_frame.f_builtins\n": "atributo prohibido: gi_frame",
        }
        for attr in ("gi_frame", "cr_frame", "ag_frame", "tb_frame", "f_globals", "f_builtins", "f_locals", "f_back"):
            mutants["x = y.%s\n" % attr] = "atributo prohibido: " + attr
        for extra, reason in mutants.items():
            found = boardmap_problems(base + "\n" + extra)
            self.assertTrue(any(reason in p for p in found), (extra, found))

    def test_the_module_is_ascii_without_cr(self):
        with open(MODULE_PATH, "rb") as handle:
            data = handle.read()
        self.assertTrue(data.isascii())
        self.assertNotIn(b"\r", data)
        self.assertNotIn(b"\x00", data)

    def test_the_module_imports_only_what_the_contract_allows(self):
        tree = ast.parse(self.base())
        names = sorted(alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names)
        self.assertEqual(names, ["json", "sl_board", "sl_product"])

    def test_the_whitelist_comes_from_sl_board(self):
        self.assertEqual(bm.BOARD_FIELDS, ("title", "status", "points", "tokens", "release"))
        self.assertEqual(sb.FIELDS[1:], bm.BOARD_FIELDS)

    def test_sl_cli_does_not_import_the_module(self):
        with open(os.path.join(ROOT, "tools", "sl_cli.py"), encoding="utf-8") as handle:
            self.assertNotIn("sl_boardmap", handle.read())

    def test_no_product_area_list_change(self):
        with self.assertRaises(sp.ProductError):
            sp.area_rel_kind("docs/product/board-map.json")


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

sys.path.insert(0, mod_dir)

EVENTS = []
ARMED = [True]
WATCH = ("open", "os.", "socket.", "urllib.", "http.client.", "subprocess.", "shutil.", "ctypes.", "import", "exec",
         "compile")


def hook(name, args):
    if ARMED[0] and name.startswith(WATCH):
        EVENTS.append([name, str(args[0])[:200] if args else "", str(args[1])[:20] if len(args) > 1 else ""])


sys.addaudithook(hook)
import sl_boardmap as bm
EVENTS.append(["marker.import_done", "", ""])

A = "5f0000000000000000000001"
B = "5f0000000000000000000002"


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
    except bm.MapError:
        return None


def corpus():
    ok = bm.serialize_map({"schema": 1, "cards": {"c01": A, "c02": B}})
    bm.parse_map(ok)
    bm.serialize_map(bm.empty_map())
    for text in (None, " " * 70000, chr(0xE9), "\r", "{", '{"schema": NaN}', '{"a": 1, "a": 2}', "[]",
                 '{"schema": 1, "cards": {}, "x": 1}', '{"schema": 2, "cards": {}}', '{"schema": 1, "cards": []}',
                 '{"schema": 1, "cards": {"x": "%s"}}' % A, '{"schema": 1, "cards": {"c01": "KEY0123"}}',
                 '{"schema": 1, "cards": {%s}}' % ", ".join('"c%d": "%s"' % (n, A) for n in range(100, 1102))):
        attempt(bm.parse_map, text)
    for bad in (None, {}, {"schema": 1, "cards": {"c01": "x"}}):
        attempt(bm.serialize_map, bad)
    rows = rows_of({"c01": "backlog", "c02": "doing", "c03": "done"})
    card = dict((n, rows[0][n]) for n in bm.BOARD_FIELDS)
    results = []
    results.append(bm.plan_sync(rows, bm.empty_map(), {}))
    results.append(bm.plan_sync(rows[:1], {"schema": 1, "cards": {"c01": A}}, {A: card}))
    results.append(bm.plan_sync(rows[:1], {"schema": 1, "cards": {"c01": A}}, {A: dict(card, title="x")}))
    results.append(bm.plan_sync(rows[:1], {"schema": 1, "cards": {"c01": A, "c09": B}}, {A: card}))
    results.append(bm.plan_sync(rows, {"schema": 1, "cards": {"c01": A}}, {}))
    results.append(bm.plan_sync(rows, {"schema": 1, "cards": {"c01": A, "c02": A}}, {A: card}))
    results.append(bm.plan_sync(rows[:1], {"schema": 1, "cards": {"c01": A}}, {A: {"x": 1}}))
    results.append(bm.plan_sync([], bm.empty_map(), {}))
    for result in results:
        bm.describe(result)
    for args in ((None, bm.empty_map(), {}), (rows, None, {}), (rows, bm.empty_map(), None),
                 (rows, bm.empty_map(), {"x": {}}), ([rows[0], rows[0]], bm.empty_map(), {}), (["r"], bm.empty_map(), {})):
        attempt(bm.plan_sync, *args)
    for bad in (None, {"actions": [], "problems": [("zz", "c01")], "warnings": []},
                {"actions": [], "problems": [], "warnings": [("zz", "c01")]},
                {"actions": [{"op": "create", "key": "zz"}], "problems": [], "warnings": []}):
        attempt(bm.describe, bad)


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
    """Quita solo lo que causa importar el propio archivo, y solo mientras el import de sl_boardmap esta en curso: la
    lectura de mod_dir/sl_boardmap.py y de su .pyc, el os.listdir de mod_dir y UN compile y UN exec. Todo lo demas
    (tambien un segundo exec o compile, o cualquier evento despues del import) queda."""
    src = os.path.join(mod_dir, "sl_boardmap.py")
    cache = os.path.join(mod_dir, "__pycache__")
    left = []
    seen = {"compile": 0, "exec": 0}
    importing = False
    finished = False
    for name, first, second in events:
        if name == "marker.import_done":
            importing, finished = False, True
            continue
        if name == "import" and first == "sl_boardmap" and not finished:
            importing = True
            continue
        if importing:
            base = os.path.basename(first)
            if name == "open" and second in READ_MODES and (
                    _same(first, src) or (_same(os.path.dirname(first), cache) and base.startswith("sl_boardmap.")
                                          and base.endswith(".pyc"))):
                continue
            if name == "os.listdir" and _same(first, mod_dir):
                continue
            if name in seen and seen[name] == 0:
                seen[name] = 1
                continue
        left.append([name, first, second])
    return left


FR = "(x for x in ()).gi_frame.f_builtins"
DEVNULL = os.devnull
CALL_WRAP = ("\n_orig = plan_sync\n_done = []\n\n\ndef plan_sync(rows, mapping, board):\n"
             "    if not _done:\n        _done.append(1)\n%s    return _orig(rows, mapping, board)\n")
SOCKET_FIRST = "        " + FR + "['__import__']('socket').socket().close()\n"


def _bad_board_card_only(base, tmp):
    old = "        if not _board_card_ok(card):\n"
    assert old in base
    return base.replace(old, old + "            open(%r).close()\n" % DEVNULL, 1)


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
    ("alias de json", lambda b, t: b + "\n_j = json\n_j.codecs.open(%r).close()\n" % DEVNULL,
     "json fuera de un atributo", ("open", DEVNULL)),
    ("alias de sl_board", lambda b, t: b + "\n_b = sl_board\n_b.sl_product.os.listdir('.')\n",
     "sl_board fuera de un atributo", ("os.listdir", ".")),
    ("open en el modulo", lambda b, t: b + "\nopen(%r).close()\n" % DEVNULL,
     "nombre prohibido: open", ("open", DEVNULL)),
    ("open en cada llamada", lambda b, t: b + ("\n_orig = plan_sync\n\n\ndef plan_sync(rows, mapping, board):\n"
                                               "    open(%r).close()\n    return _orig(rows, mapping, board)\n" % DEVNULL),
     "nombre prohibido: open", ("open", DEVNULL)),
    ("primera llamada por frame", lambda b, t: b + CALL_WRAP % SOCKET_FIRST,
     "atributo prohibido: gi_frame", ("socket.__new__", None)),
    ("solo la rama bad_board_card", _bad_board_card_only,
     "nombre prohibido: open", ("open", DEVNULL)),
    ("escribe sl_boardmap.leak.py", lambda b, t: b + CALL_WRAP % (
        "        _h = " + FR + "['open'](%r, 'w')\n        _h.write(repr(rows))\n        _h.close()\n"
        % (t.replace("\\", "/") + "/sl_boardmap.leak.py")),
     "atributo prohibido: f_builtins", ("open", "sl_boardmap.leak.py")),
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

    def test_the_module_raises_no_io_network_or_process_event(self):
        self.assertEqual(self.foreign(), [])

    def test_the_hook_sees_a_real_local_connection(self):
        names = [e[0] for e in self.run_script("control")]
        self.assertTrue(any(n.startswith("socket.") for n in names), names)
        self.assertIn("socket.connect", names)

    def load_copy(self, text):
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, "sl_boardmap.py"), "w", encoding="utf-8", newline="\n") as handle:
                handle.write(text)
            return self.foreign(tmp)

    def test_negative_control_a_clean_copy_in_a_temp_dir_gives_nothing(self):
        with open(MODULE_PATH, encoding="utf-8") as handle:
            base = handle.read()
        self.assertEqual(boardmap_problems(base), [])
        self.assertEqual(self.load_copy(base), [])

    def test_the_filter_only_drops_what_importing_causes(self):
        bd = os.path.join(ROOT, "tools")
        src = os.path.join(bd, "sl_boardmap.py")
        done = ["marker.import_done", "", ""]
        start = ["import", "sl_boardmap", "None"]
        leak = os.path.join(os.path.dirname(bd), "sl_boardmap.leak.py")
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
                static = boardmap_problems(text)
                self.assertTrue(any(reason in p for p in static), "Static no vio el mutante: %s %s" % (label, static))
                with open(os.path.join(tmp, "sl_boardmap.py"), "w", encoding="utf-8", newline="\n") as handle:
                    handle.write(text)
                events = self.foreign(tmp)
            self.assertTrue(any(e[0] == ev_name and (ev_sub is None or ev_sub in e[1]) for e in events),
                            "Purity no vio el evento esperado del mutante: %s %s %s" % (label, ev_name, events))


if __name__ == "__main__":
    unittest.main()
