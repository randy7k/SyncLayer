"""Pruebas de aceptacion del lector del Dashboard (tarjeta c18, T5): `_dash_load` y `_dash_collect` de tools/sl_cli.py.

Los seis criterios de la tarjeta (plan docs/plans/2026-12-24-c18-dashboard-datos.md, 3.5, 3.6 y 6): las cifras de la capa son las que
imprimen `sprint`, `sprint next` y `backlog` (FiguresMatch, con control de mutacion), sin sprint abierto (NoOpenSprint), sin product.json
o con uno invalido (InvalidState), tablero y Trello (Board), hook de eventos del interprete (Audited) y la decision registrada (PlanFile).
Cada prueba usa carpetas temporales con HOME y USERPROFILE temporales y nunca toca ~/.claude ni este repositorio como proyecto.
El archivo es ASCII y no lleva ningun nombre de agente como literal (esta en PARAMETRIZED de tests/test_rename.py).
"""

import ast
import collections.abc
import contextlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
sys.path.insert(0, HERE)
sys.path.insert(0, TOOLS)

import product_ref as pr  # noqa: E402
import sl_cli  # noqa: E402
import sl_dash as sd  # noqa: E402
import sl_product as sp  # noqa: E402
import test_sl_cli as tc  # noqa: E402
import test_sl_sprint as ts  # noqa: E402
import test_sl_sprint_move as tsm  # noqa: E402

entry = ts.entry
MARK = "zqxmark"
T0 = tsm.T0
T5 = "2099-01-01T05:00:00Z"
T6 = "2099-01-02T00:00:00Z"
T7 = "2099-01-02T01:00:00Z"
T8 = "2099-01-02T02:00:00Z"
T9 = "2099-01-02T03:00:00Z"
NOW = "2099-01-04T12:30:00Z"
PLAN_FILE = os.path.join(ROOT, "docs", "plans", "2026-12-24-c18-dashboard-datos.md")

CARDS = [("c01", "a", {"estimate": "3", "priority": "30"}), ("c02", "b", {"estimate": "5", "priority": "20"}),
         ("c03", "c", {"estimate": "2", "priority": "10", "title": "Third card"}),
         ("c04", "d", {"estimate": "3", "priority": "25"}), ("c05", "e", {"estimate": "5", "priority": "15"}),
         ("c06", "f", {"estimate": "2", "priority": "12"}), ("c07", "g", {"estimate": "3", "priority": "40"}),
         ("c08", "h", {"estimate": "3", "priority": "35"}), ("c09", "i", {})]
ENTRIES = dict((k, entry(s)) for k, s, _ in CARDS if k != "c08")


def rows_of(lines):
    """[(clave, columna)] de las lineas de tarjeta (`| cNN slug columna est=...`) de una salida."""
    out = []
    for line in lines:
        if re.match(r"\| c[0-9]+ ", line):
            parts = line[2:].split(" ")
            out.append((parts[0], parts[2]))
    return out


def problems_of(lines):
    return [line[len("Problema: "):] for line in lines if line.startswith("Problema: ")]


def flat(dash):
    """Las tarjetas de la capa en el orden del tablero: nuevas, backlog, por hacer, en curso y hechas."""
    groups = [dash["upcoming"]["new"], dash["upcoming"]["backlog"], dash["upcoming"]["todo"], dash["doing"], dash["done"]["cards"]]
    return [(c["key"], c["state"]) for g in groups for c in g]


class Base(tsm.Base):
    # -- proyectos --
    def build_closed(self):
        """Nueve tarjetas, sprint 1 (c01 y c02 terminadas) cerrado por la orden, y un release; c09 cancelada, c08 solo archivo."""
        self.project(dict(ENTRIES), cards=list(CARDS))
        tok = self.btoken("cancel", "c09")
        code, out, err = self.bcli("cancel", "c09", "--confirm", tok)
        self.assertEqual((code, err), (0, ""), out)
        for key in ("c01", "c02"):
            self.assertEqual(self.sp_run(["add", key], T0)[0], 0)
        self.assertEqual(self.sp_run(["set", "budget", "2000000"])[0], 0)
        self.assertEqual(self.sp_run(["set", "branch", "main"])[0], 0)
        self.start_at(T0)
        self.assertEqual(self.mv("c01", "doing", "2099-01-01T01:00:00Z")[0], 0)
        self.assertEqual(self.mv("c01", "done", "2099-01-01T02:00:00Z")[0], 0)
        self.assertEqual(self.mv("c02", "doing", "2099-01-01T03:00:00Z")[0], 0)
        self.assertEqual(self.mv("c02", "done", "2099-01-01T04:00:00Z")[0], 0)
        code, out, err = self.sp_run(["close"], T5)
        self.assertEqual(code, 0, out + err)
        tok = ts.TOKEN_RE.findall(out)[0]
        code, out, err = self.sp_run(["close", "--confirm", tok], T5)
        self.assertEqual(code, 0, out + err)
        self.put_state(sp.next_state(self.read_state(), "release", to="minor", now=T5))

    def build_planning(self):
        self.build_closed()
        self.assertEqual(self.sp_run(["set", "days", "5"], T6)[0], 0)
        for key in ("c03", "c04", "c05", "c06"):
            self.assertEqual(self.sp_run(["add", key], T6)[0], 0)

    def build_open(self):
        """Sprint 2 abierto: c03 terminada, c04 en curso, c05 y c06 por hacer (c06 con un problema de contenido), 150 tokens medidos."""
        self.build_planning()
        self.start_at(T6)
        self.edit_card("c06", "f", "FR-01", "FR-99")
        self.assertEqual(self.mv("c03", "doing", T7)[0], 0)
        self.assertEqual(self.mv("c03", "done", T8)[0], 0)
        self.assertEqual(self.mv("c04", "doing", T9)[0], 0)
        self.measure("c03", input_tokens=100, output_tokens=50)

    def dash(self):
        return sl_cli._dash_collect(self.proj, now=NOW)

    # -- la comparacion con lo que imprime sl_cli --
    def mismatches(self, dash=None):
        """Lista de diferencias entre la capa y las salidas de `sprint`, `sprint next` y `backlog` (vacia = iguales)."""
        dash = self.dash() if dash is None else dash
        bad = []

        def check(name, got, want):
            if got != want:
                bad.append("%s: %r != %r" % (name, got, want))
        code, out, err = self.sin_process(sl_cli, [], None, NOW)
        check("sprint exit", (code, err), (0, ""))
        lines = out.splitlines()
        check("sprint problems", problems_of(lines), dash["problems"])
        sprint = dash["sprint"]
        planned = dash["planned"]
        if sprint is not None:
            check("sprint header", "Sprint: s%d abierto" % sprint["n"] in lines, True)
            check("branch line", "Rama de integracion: sin fijar" in lines, not sprint["integration_branch_set"])
            check("cards total", any(l.startswith("Tarjetas del sprint: %d (" % sprint["cards_total"]) for l in lines), True)
            check("budget", "Presupuesto de tokens: %d" % sprint["budget_tokens"] in lines, True)
            check("cap", "Tope de dias: " + (sl_cli.MSG_SPRINT_NO_CAP if sprint["cap_days"] is None else "%d" % sprint["cap_days"]) in lines, True)
            check("committed", "Puntos comprometidos: %d" % sprint["points_committed"] in lines, True)
            check("tokens", "Tokens medidos en el sprint: %d" % sprint["tokens_spent"] in lines, True)
            check("points done", "Puntos terminados: %d" % sprint["points_done"] in lines, True)
            check("days", "Dias usados: %d" % sprint["days_used"] in lines, True)
            want = [(c["key"], c["state"]) for name in ("todo", "doing", "done") for c in sprint["columns"][name]]
            check("sprint rows", rows_of(lines), want)
        elif planned is not None:
            check("planning header", "Sprint: s%d en planificacion" % planned["n"] in lines, True)
            check("planned rows", rows_of(lines), [(c["key"], c["state"]) for c in planned["cards"]])
            check("planned total", "Tarjetas del sprint: %d (%d puntos estimados)" % (planned["cards_total"], planned["points_estimated"]) in lines, True)
            check("no sprint lines", [l for l in lines if l.startswith(("Tokens medidos", "Puntos terminados", "Dias usados"))], [])
        else:
            check("no sprint header", "Sprint: ninguno sin cerrar" in lines, True)
            check("no sprint rows", rows_of(lines), [])
        code, out, err = self.nx(NOW)
        lines = out.splitlines()
        nxt = dash["upcoming"]["next"]
        if sprint is None:
            check("next without sprint", code, 1)
            check("next dash", nxt, None)
        elif not sprint["integration_branch_set"]:      # `sprint next` se niega ANTES de elegir tarjeta, tambien sin tarjetas listas
            check("next without branch", (code, "Rama de integracion: sin fijar" in lines, "Sin tarjetas listas" in lines), (1, True, False))
            check("next blocked without branch", nxt is None or nxt["blocked"], True)
        elif nxt is None:
            check("next none", (code, "Sin tarjetas listas" in lines), (0, True))
        else:
            check("next exit", code, 1 if nxt["blocked"] else 0)
            if not nxt["blocked"]:          # `sprint next` se detiene antes de imprimir la tarjeta cuando esta bloqueada
                check("next line", "%s: %s" % (nxt["label"], nxt["key"]) in lines, True)
            else:
                check("next blocked line", "%s: %s" % (nxt["label"], nxt["key"]) in lines, False)
        code, out, err = self.in_process(sl_cli, [])
        check("backlog exit", (code, err), (0, ""))
        lines = out.splitlines()
        check("backlog problems", problems_of(lines), dash["problems"])
        check("backlog rows", [r for r in rows_of(lines) if r[1] != "cancelled"], flat(dash))
        c = dash["counts"]
        check("backlog counts", "Tarjetas: %d admitidas, %d nuevas sin admitir, %d con problemas" % (c["admitted"], c["new"], c["blocked"]) in lines, True)
        check("backlog cancelled", len([r for r in rows_of(lines) if r[1] == "cancelled"]), c["cancelled"])
        return bad


# ---------------------------------------------------------------------------------------------------------------
# criterio 1: las cifras son las que imprime sl_cli
# ---------------------------------------------------------------------------------------------------------------

class FiguresMatch(Base):
    def test_the_open_sprint_matches_sprint_next_and_backlog(self):
        self.build_open()
        dash = self.dash()
        self.assertEqual(self.mismatches(dash), [])
        # y las cifras son las esperadas (la comparacion sola no basta si los dos lados fallan igual)
        s = dash["sprint"]
        self.assertEqual((s["n"], s["tokens_spent"], s["points_done"], s["days_used"], s["cap_days"], s["cap_expired"], s["budget_tokens"],
                          s["points_committed"]), (2, 150, 2, 2, 5, False, 2000000, 12))
        self.assertEqual([[c["key"] for c in s["columns"][n]] for n in ("todo", "doing", "done")], [["c06", "c05"], ["c04"], ["c03"]])        # prioridad 12 antes que 15
        self.assertEqual(dash["upcoming"]["next"], {"key": "c04", "label": "En curso", "title": "Login form", "blocked": False})
        self.assertEqual([c["key"] for c in dash["upcoming"]["backlog"]], ["c07"])
        self.assertEqual([c["key"] for c in dash["upcoming"]["new"]], ["c08"])
        self.assertEqual([c["key"] for c in dash["done"]["cards"]], ["c03", "c02", "c01"])      # el orden del tablero: prioridad 10, 20, 30
        self.assertEqual(dash["done"]["sprints"], [{"n": 1, "started": T0, "closed": T5, "points_committed": 8, "points_done": 8,
                                                    "budget_tokens": 2000000, "measured_tokens": dash["done"]["sprints"][0]["measured_tokens"],
                                                    "record": True}])
        self.assertEqual(dash["done"]["releases"], [{"version": "0.1.0", "date": "2099-01-01", "cards": ["c01", "c02"]}])
        c = dash["counts"]
        self.assertEqual((c["card_files"], c["admitted"], c["new"], c["cancelled"], c["blocked"], c["problems"]), (9, 8, 1, 1, 1, 1))
        self.assertTrue(dash["valid"])
        self.assertEqual(dash["board"], "not_configured")

    def test_a_planning_sprint_matches(self):
        self.build_planning()
        dash = self.dash()
        self.assertEqual(self.mismatches(dash), [])
        self.assertIsNone(dash["sprint"])
        self.assertEqual(dash["planned"]["n"], 2)
        self.assertEqual(sorted(c["key"] for c in dash["planned"]["cards"]), ["c03", "c04", "c05", "c06"])
        self.assertEqual(dash["planned"]["points_estimated"], 12)

    def test_no_open_sprint_matches_with_closed_sprints_and_a_release(self):
        self.build_closed()
        dash = self.dash()
        self.assertEqual(self.mismatches(dash), [])
        self.assertIsNone(dash["sprint"])
        self.assertIsNone(dash["planned"])
        self.assertEqual(len(dash["done"]["sprints"]), 1)
        self.assertEqual(len(dash["done"]["releases"]), 1)

    def test_a_next_card_is_a_tarjeta_when_nothing_is_in_progress(self):
        self.build_open()
        self.assertEqual(self.mv("c04", "todo", "2099-01-03T00:00:00Z")[0], 0)
        dash = self.dash()
        self.assertEqual(self.mismatches(dash), [])
        self.assertEqual(dash["upcoming"]["next"]["label"], "Tarjeta")
        self.assertEqual(dash["upcoming"]["next"]["key"], "c05")        # prioridad 15 va antes que 25; c06 esta bloqueada
        self.assertFalse(dash["upcoming"]["next"]["blocked"])

    def test_nothing_ready_matches(self):
        self.build_open()
        self.assertEqual(self.mv("c04", "done", "2099-01-03T00:00:00Z")[0], 0)
        for key in ("c05", "c06"):
            self.edit_card(key, "e" if key == "c05" else "f", "dependencies: -", "dependencies: c04, c99")   # dependencia inexistente: BLOQUEADA
        dash = self.dash()
        self.assertEqual(self.mismatches(dash), [])
        self.assertIsNone(dash["upcoming"]["next"])

    def test_a_doing_card_with_only_a_content_problem_is_not_blocked(self):
        self.build_open()
        self.edit_card("c04", "d", "FR-01", "FR-99")
        dash = self.dash()
        self.assertTrue(any(p.startswith("c04:") for p in dash["problems"]), dash["problems"])
        self.assertEqual(dash["upcoming"]["next"]["blocked"], False)
        self.assertEqual(dash["counts"]["blocked"], 2)
        self.assertEqual(self.mismatches(dash), [])

    def test_a_doing_card_with_a_divergence_is_blocked(self):
        self.build_open()
        self.edit_card("c04", "d", "status: In Progress", "status: To Do")
        dash = self.dash()
        self.assertEqual(self.nx(NOW)[0], 1)
        self.assertEqual(dash["upcoming"]["next"], {"key": "c04", "label": "En curso", "title": "Login form", "blocked": True})
        self.assertEqual(self.mismatches(dash), [])

    def test_a_doing_card_whose_file_is_gone_is_blocked_and_reported(self):
        self.build_open()
        os.remove(self.card_path("c04", "d"))
        dash = self.dash()
        self.assertEqual(self.nx(NOW)[0], 1)
        self.assertEqual(dash["upcoming"]["next"], {"key": "c04", "label": "En curso", "title": None, "blocked": True})
        self.assertTrue(any(p.startswith("c04:") for p in dash["problems"]), dash["problems"])      # no se pierde en silencio
        self.assertEqual(dash["counts"]["doing"], 1)                                                  # sigue en product.json
        self.assertNotIn("c04", [c["key"] for c in dash["sprint"]["columns"]["doing"]])               # no tiene archivo valido
        self.assertEqual(dash["counts"]["card_files"], 8)
        self.assertEqual(self.mismatches(dash), [])

    def test_a_broken_card_file_counts_as_a_file(self):
        self.build_open()
        with open(self.card_path("c07", "g"), "wb") as handle:
            handle.write(b"not a card " + MARK.encode("ascii") + b"\n")
        with open(os.path.join(self.cards_dir, "notes.txt"), "wb") as handle:
            handle.write(b"ignored")
        dash = self.dash()
        self.assertEqual(dash["counts"]["card_files"], 9)             # len(recs): validas o no; el ignorado no cuenta
        self.assertNotIn(MARK, json.dumps(dash))
        self.assertEqual(self.mismatches(dash), [])

    def test_a_hostile_title_comes_out_as_is_for_the_page_to_escape(self):
        self.build_open()
        self.edit_card("c07", "g", "title: Login form", "title: hostil %s" % MARK)
        dash = self.dash()
        self.assertIn(MARK, json.dumps(dash["upcoming"]["backlog"]))

    def test_the_card_body_never_reaches_the_dictionary(self):
        self.build_open()
        text = self.read_card("c07", "g").replace("Let the user sign in.", MARK)
        with open(self.card_path("c07", "g"), "wb") as handle:
            handle.write(text.encode("utf-8"))
        self.assertNotIn(MARK, json.dumps(self.dash()))

    def test_the_comparison_catches_a_wrong_column_a_wrong_next_and_a_lost_problem(self):
        self.build_open()
        real = sd.build

        def moved(*a, **k):
            out = real(*a, **k)
            out["sprint"]["columns"]["done"].append(out["sprint"]["columns"]["todo"].pop(0))
            return out

        def other_next(*a, **k):
            out = real(*a, **k)
            out["upcoming"]["next"] = dict(out["upcoming"]["next"], key="c05")
            return out

        def lost(*a, **k):
            out = real(*a, **k)
            out["problems"] = []
            return out

        def tokens(*a, **k):
            out = real(*a, **k)
            out["sprint"]["tokens_spent"] += 1
            return out
        for name, wrapper in (("column", moved), ("next", other_next), ("problem", lost), ("tokens", tokens)):
            with self.subTest(mutant=name):
                with mock.patch.object(sd, "build", wrapper):
                    self.assertNotEqual(self.mismatches(), [])
        self.assertEqual(self.mismatches(), [])

    def unset_branch(self):
        st = self.read_state()
        st["config"]["integration_branch"] = None
        self.put_state(st)

    def test_without_an_integration_branch_next_is_blocked_like_the_command(self):
        self.build_open()
        self.unset_branch()
        dash = self.dash()
        self.assertFalse(dash["sprint"]["integration_branch_set"])
        self.assertEqual(self.nx(NOW)[0], 1)
        self.assertEqual(dash["upcoming"]["next"], {"key": "c04", "label": "En curso", "title": "Login form", "blocked": True})
        self.assertEqual(self.mismatches(dash), [])
        self.assertEqual(self.mv("c04", "todo", "2099-01-03T00:00:00Z")[0], 0)
        dash = self.dash()
        nxt = dash["upcoming"]["next"]
        self.assertEqual((nxt["key"], nxt["label"], nxt["blocked"]), ("c05", "Tarjeta", True))
        self.assertEqual(self.mismatches(dash), [])

    def test_without_an_integration_branch_and_without_ready_cards_next_still_stops(self):
        self.build_open()
        self.assertEqual(self.mv("c04", "done", "2099-01-03T00:00:00Z")[0], 0)
        for key in ("c05", "c06"):
            self.edit_card(key, "e" if key == "c05" else "f", "dependencies: -", "dependencies: c04, c99")
        self.unset_branch()
        dash = self.dash()
        self.assertIsNone(dash["upcoming"]["next"])
        code, out, err = self.nx(NOW)
        self.assertEqual(code, 1)
        self.assertIn("Rama de integracion: sin fijar", out.splitlines())
        self.assertNotIn("Sin tarjetas listas", out.splitlines())
        self.assertFalse(dash["sprint"]["integration_branch_set"])
        self.assertEqual(self.mismatches(dash), [])

    def test_the_branch_is_set_in_a_normal_project(self):
        self.build_open()
        self.assertTrue(self.dash()["sprint"]["integration_branch_set"])

    def test_a_card_with_a_broken_file_still_counts_in_the_sprint_total(self):
        self.build_open()
        with open(self.card_path("c05", "e"), "wb") as handle:
            handle.write(b"not a card\n")
        dash = self.dash()
        self.assertEqual(dash["sprint"]["cards_total"], 4)
        self.assertEqual(sum(len(v) for v in dash["sprint"]["columns"].values()), 3)
        self.assertEqual(self.mismatches(dash), [])
        self.assertTrue(any(p.startswith("c05:") for p in dash["problems"]))

    def test_a_planning_sprint_with_a_broken_card_counts_it_too(self):
        self.build_planning()
        with open(self.card_path("c05", "e"), "wb") as handle:
            handle.write(b"not a card\n")
        dash = self.dash()
        self.assertEqual((dash["planned"]["cards_total"], len(dash["planned"]["cards"])), (4, 3))
        self.assertEqual(self.mismatches(dash), [])

    def test_a_deleted_sprint_record_is_reported(self):
        self.build_closed()
        self.assertTrue(self.dash()["done"]["sprints"][0]["record"])
        os.remove(os.path.join(self.area, "sprints", "s1.md"))
        dash = self.dash()
        self.assertIs(dash["done"]["sprints"][0]["record"], False)
        self.assertTrue(dash["valid"])

    def test_measured_tells_never_measured_from_zero(self):
        self.build_planning()
        self.start_at(T6)
        dash = self.dash()
        self.assertEqual((dash["sprint"]["tokens_spent"], dash["sprint"]["measured"]), (0, False))
        self.assertEqual(self.mismatches(dash), [])
        self.measure("c03", input_tokens=0, output_tokens=0)
        dash = self.dash()
        self.assertEqual(dash["sprint"]["tokens_spent"], 0)
        self.assertIs(dash["sprint"]["measured"], True)

    def test_the_approval_of_the_prd_is_its_own_field(self):
        self.build_open()
        dash = self.dash()
        self.assertEqual((dash["prd"], dash["prd_approval"]), ("ok", "approved"))
        with open(self.prd_path, "ab") as handle:
            handle.write(b"\nmas texto\n")
        dash = self.dash()
        self.assertEqual((dash["valid"], dash["prd"], dash["prd_approval"]), (True, "ok", "changed"))
        os.remove(self.prd_path)
        dash = self.dash()
        self.assertEqual((dash["valid"], dash["prd"], dash["prd_approval"]), (True, "absent", None))

    def test_the_comparison_catches_reader_bugs(self):
        self.build_open()
        real_budget = sl_cli._sprint_budget_used
        real_analyze = sl_cli._backlog_analyze

        def analyze_lost(info):
            out = real_analyze(info)
            out["problems"] = []
            return out
        mutants = (("pick", mock.patch.object(sl_cli, "_sprint_pick", lambda live, an: ("c05", "Tarjeta"))),
                   ("budget", mock.patch.object(sl_cli, "_sprint_budget_used", lambda state, live: real_budget(state, live) + 1)),
                   ("problems", mock.patch.object(sl_cli, "_backlog_analyze", analyze_lost)))
        for name, patch in mutants:
            with self.subTest(mutant=name):
                with patch:
                    dash = self.dash()          # solo el lector esta roto: las salidas de sl_cli se leen sin el parche
                self.assertNotEqual(self.mismatches(dash), [])
        self.assertEqual(self.mismatches(), [])

    def test_the_comparison_catches_a_wrong_cancel_blocked_list(self):
        self.build_open()
        self.edit_card("c04", "d", "status: In Progress", "status: To Do")
        real = sd.build

        def wrong(*a, **k):
            a = list(a)
            a[7] = []                       # cancel_blocked
            return real(*a, **k)
        with mock.patch.object(sd, "build", wrong):
            dash = self.dash()
        self.assertFalse(dash["upcoming"]["next"]["blocked"])
        self.assertNotEqual(self.mismatches(dash), [])
        self.assertEqual(self.mismatches(), [])

    def test_the_comparison_catches_a_lost_branch_flag(self):
        self.build_open()
        self.unset_branch()
        real = sd.build

        def lost(*a, **k):
            out = real(*a, **k)
            out["sprint"]["integration_branch_set"] = True
            out["upcoming"]["next"]["blocked"] = False
            return out
        with mock.patch.object(sd, "build", lost):
            dash = self.dash()
        self.assertNotEqual(self.mismatches(dash), [])

    def test_the_cap_expired_flag_follows_the_clock_like_the_barrier(self):
        self.build_open()
        late = "2099-01-20T00:00:00Z"
        dash = sl_cli._dash_collect(self.proj, now=late)
        self.assertTrue(dash["sprint"]["cap_expired"])
        self.assertEqual(dash["sprint"]["days_used"], 18)
        self.assertEqual(self.mv("c04", "todo", late)[0], 0)       # `todo` no mira el tope
        self.assertNotEqual(self.mv("c04", "doing", late)[0], 0)   # `doing` si


# ---------------------------------------------------------------------------------------------------------------
# criterio 2: sin sprint abierto
# ---------------------------------------------------------------------------------------------------------------

class NoOpenSprint(Base):
    def check(self, dash):
        self.assertTrue(dash["valid"])
        self.assertIsNone(dash["sprint"])
        self.assertEqual(dash["counts"]["sprint_message"], sd.MSG_NO_SPRINT)
        self.assertIsNone(dash["upcoming"]["next"])
        self.assertEqual([c["key"] for c in dash["done"]["cards"]], ["c02", "c01"])
        self.assertEqual([c["key"] for c in dash["upcoming"]["new"]], ["c08"])
        self.assertEqual(len(dash["done"]["sprints"]), 1)
        self.assertEqual(dash["done"]["releases"][0]["version"], "0.1.0")

    def test_without_any_sprint_at_all(self):
        self.project(dict(ENTRIES), cards=list(CARDS))
        dash = self.dash()
        self.assertTrue(dash["valid"])
        self.assertIsNone(dash["sprint"])
        self.assertIsNone(dash["planned"])
        self.assertEqual(dash["counts"]["sprint_message"], sd.MSG_NO_SPRINT)
        self.assertEqual(dash["done"], {"cards": [], "sprints": [], "releases": []})
        self.assertEqual(len(dash["upcoming"]["backlog"]), 8)
        self.assertEqual(self.mismatches(dash), [])

    def test_with_only_closed_sprints(self):
        self.build_closed()
        dash = self.dash()
        self.check(dash)
        self.assertIsNone(dash["planned"])
        self.assertEqual([c["key"] for c in dash["upcoming"]["backlog"]], ["c03", "c06", "c05", "c04", "c07"])

    def test_with_a_planning_sprint(self):
        self.build_planning()
        dash = self.dash()
        self.assertTrue(dash["valid"])
        self.assertIsNone(dash["sprint"])
        self.assertEqual(dash["counts"]["sprint_message"], sd.MSG_NO_SPRINT)
        self.assertEqual(dash["planned"]["n"], 2)
        self.assertEqual(len(dash["done"]["cards"]), 2)
        self.assertEqual(len(dash["upcoming"]["backlog"]), 1)
        self.assertIsNone(dash["upcoming"]["next"])


# ---------------------------------------------------------------------------------------------------------------
# criterio 3: sin product.json o invalido
# ---------------------------------------------------------------------------------------------------------------

class InvalidState(Base):
    def collect(self, status):
        before = self.snapshot()
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            dash = sl_cli._dash_collect(self.proj, now=NOW)
        self.assertEqual((out.getvalue(), err.getvalue()), ("", ""))
        self.assertEqual(self.snapshot(), before)                    # no modifica ningun archivo
        self.assertFalse(dash["valid"])
        self.assertEqual(dash["state_status"], status)
        self.assertEqual(dash["message"], sd.MESSAGES[status])
        self.assertIsNone(dash["sprint"])
        self.assertIsNone(dash["planned"])
        self.assertEqual((dash["doing"], dash["problems"]), ([], []))
        self.assertEqual(dash["done"], {"cards": [], "sprints": [], "releases": []})
        self.assertEqual(dash["upcoming"], {"backlog": [], "next": None, "todo": [], "new": []})
        self.assertNotIn(MARK, json.dumps(dash))
        self.assertEqual(tuple(dash), sd.TOP_KEYS)
        return dash

    def test_no_product_json(self):
        self.put_prd()
        self.put_card("c01", "a")
        dash = self.collect("absent")
        self.assertEqual(dash["prd"], "ok")
        self.assertEqual(dash["counts"]["card_files"], 1)

    def test_nothing_at_all(self):
        dash = self.collect("absent")
        self.assertEqual((dash["prd"], dash["counts"]["card_files"], dash["board"]), ("absent", 0, "not_configured"))

    def test_broken_json(self):
        self.put_prd()
        with open(self.state_path, "wb") as handle:
            handle.write(('{"schema": 1, "%s": ' % MARK).encode("ascii"))
        self.collect("invalid")

    def test_an_invalid_schema(self):
        self.put_prd()
        state = pr.state_dict()
        state["schema"] = 2
        state["version"] = MARK
        with open(self.state_path, "wb") as handle:
            handle.write(json.dumps(state).encode("ascii"))
        self.collect("invalid")

    def test_a_repeated_key(self):
        self.put_prd()
        with open(self.state_path, "wb") as handle:
            handle.write(('{"schema": 1, "schema": 1, "%s": 1}' % MARK).encode("ascii"))
        self.collect("invalid")

    def test_not_an_object_and_not_ascii_and_too_big(self):
        self.put_prd()
        for data in (b"[1, 2]", ("{\"x\": \"%s \xe9\"}" % MARK).encode("latin-1"), b"{" + b" " * (sp.STATE_MAX_BYTES + 10) + b"}"):
            with open(self.state_path, "wb") as handle:
                handle.write(data)
            self.collect("invalid")

    def test_a_link_in_the_way(self):
        real = os.path.join(self.tmp, "real-cards")
        self.put_state()
        self.make_link_dir(os.path.join(self.area, "cards"), real)         # `cards` es un enlace; product.json sigue valido
        before = self.snapshot()
        dash = sl_cli._dash_collect(self.proj, now=NOW)                     # tampoco lanza ni escribe
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(dash["counts"]["card_files"], 0)
        self.assertTrue(dash["valid"])
        self.assertEqual(dash["counts"]["cards_status"], "unreadable")      # no es lo mismo que una carpeta vacia
        self.assertEqual(dash["problems"], [sd.MSG_CARDS_UNREADABLE])        # no 'falta el archivo' de cada tarjeta, y no en silencio
        self.assertEqual(dash["counts"]["problems"], 1)
        self.assertEqual(dash["counts"]["blocked"], 0)
        self.assertFalse(any("falta el archivo" in p for p in dash["problems"]))

    def test_an_empty_or_missing_cards_folder_is_absent_and_a_missing_file_is_still_reported(self):
        self.put_state()
        dash = self.dash()                                                   # la carpeta no existe
        self.assertEqual(dash["counts"]["cards_status"], "absent")
        self.assertTrue(any("falta el archivo" in p for p in dash["problems"]))
        os.makedirs(os.path.join(self.area, "cards"))                        # existe pero sin ninguna entrada
        dash = self.dash()
        self.assertEqual((dash["counts"]["cards_status"], dash["counts"]["card_files"]), ("absent", 0))
        self.assertTrue(any("falta el archivo" in p for p in dash["problems"]))
        self.assertNotIn(sd.MSG_CARDS_UNREADABLE, dash["problems"])
        self.put_card("c07", "login-form")
        self.assertEqual(self.dash()["counts"]["cards_status"], "ok")

    def test_unreadable_cards_keep_the_problems_that_do_not_depend_on_cards_and_match_the_real_exit_codes(self):
        self.build_planning()
        self.start_at(T6)                                                    # sprint abierto, ninguna tarjeta en curso
        with open(self.prd_path, "ab") as handle:
            handle.write(b"\nmas texto\n")                                    # PRD cambiado tras aprobarse (problema sin clave)
        cards = os.path.join(self.area, "cards")
        real = os.path.join(self.tmp, "moved-cards")
        os.rename(cards, real)
        self.make_link_dir(cards, real)                                      # la carpeta de tarjetas pasa a ser un enlace
        dash = self.dash()
        self.assertTrue(dash["valid"])
        self.assertEqual(dash["counts"]["cards_status"], "unreadable")
        self.assertEqual(dash["prd_approval"], "changed")
        self.assertEqual(dash["problems"][0], sd.MSG_CARDS_UNREADABLE)
        self.assertEqual(len(dash["problems"]), 2)
        self.assertIn("PRD", dash["problems"][1])
        self.assertEqual(dash["counts"]["problems"], 2)
        # `next` None aqui NO es "Sin tarjetas listas": los comandos reales salen con 1
        self.assertIsNone(dash["upcoming"]["next"])
        self.assertTrue(dash["sprint"]["integration_branch_set"])
        self.assertEqual(self.sin_process(sl_cli, [], None, NOW)[0], 1)
        self.assertEqual(self.sin_process(sl_cli, ["next"], None, NOW)[0], 1)
        self.assertEqual(self.bcli()[0], 1)

    def test_an_unlistable_sprints_folder_hides_every_record_silently(self):
        self.build_closed()
        self.assertTrue(self.dash()["done"]["sprints"][0]["record"])
        sprints = os.path.join(self.area, "sprints")
        real = os.path.join(self.tmp, "moved-sprints")
        os.rename(sprints, real)
        self.make_link_dir(sprints, real)
        dash = self.dash()
        self.assertTrue(dash["valid"])
        self.assertIs(dash["done"]["sprints"][0]["record"], False)           # limite documentado de `_dash_load`
        self.assertEqual(sl_cli._dash_load(self.proj)["records"], set())

    def test_the_reader_never_raises_if_the_final_build_fails_and_the_reserve_claims_nothing_measured(self):
        self.project({"c01": entry("a")}, cards=[("c01", "a", {})])
        real = sd.build
        count = []

        def flaky(*a, **k):
            count.append(1)
            if len(count) <= 2:
                raise RuntimeError(MARK)
            return real(*a, **k)
        with mock.patch.object(sd, "build", flaky):
            dash = self.dash()
        self.assertEqual((dash["valid"], dash["state_status"]), (False, "internal"))
        self.assertEqual((dash["counts"]["cards_status"], dash["counts"]["card_files"]), ("absent", 0))
        self.assertEqual((dash["prd"], dash["board"]), ("absent", "not_configured"))
        self.assertNotIn(MARK, json.dumps(dash))

    def test_the_area_itself_a_link(self):
        real = os.path.join(self.tmp, "real-product")
        os.makedirs(real)
        os.makedirs(os.path.join(self.proj, "docs"), exist_ok=True)
        with open(os.path.join(real, "product.json"), "wb") as handle:
            handle.write(sp.serialize_state(pr.state_dict()).encode("ascii"))
        self.make_link_dir(self.area, real)
        self.collect("invalid")          # una carpeta enlazada no se lee: ni ausente ni valido

    def test_a_valid_state_with_an_invalid_prd_still_builds(self):
        self.project({"c01": entry("a")}, cards=[("c01", "a", {})])
        with open(self.prd_path, "wb") as handle:
            handle.write(("nada util " + MARK).encode("ascii"))
        dash = self.dash()
        self.assertTrue(dash["valid"])
        self.assertEqual(dash["prd"], "invalid")
        self.assertNotIn(MARK, json.dumps(dash))
        self.assertEqual([p for p in dash["problems"] if "requisito" in p], [])      # sin PRD no hay problemas de requisito

    def test_an_absent_prd(self):
        self.project({"c01": entry("a")}, cards=[("c01", "a", {})])
        os.remove(self.prd_path)
        dash = self.dash()
        self.assertEqual((dash["valid"], dash["prd"]), (True, "absent"))

    def test_the_reader_does_not_raise_on_an_unexpected_error_and_does_not_echo_it(self):
        self.project({"c01": entry("a")}, cards=[("c01", "a", {})])
        with mock.patch.object(sl_cli, "_backlog_analyze", side_effect=RuntimeError(MARK)):
            dash = self.dash()
        self.assertEqual((dash["valid"], dash["state_status"], dash["message"]), (False, "internal", sd.MESSAGES["internal"]))
        self.assertEqual(dash["counts"]["card_files"], 1)
        self.assertNotIn(MARK, json.dumps(dash))
        with mock.patch.object(sl_cli, "_cards_load", side_effect=RuntimeError(MARK)):
            dash = self.dash()
        self.assertEqual((dash["valid"], dash["state_status"]), (False, "internal"))
        self.assertNotIn(MARK, json.dumps(dash))

    def test_any_shape_error_of_the_pure_layer_gives_internal(self):
        self.project({"c01": entry("a")}, cards=[("c01", "a", {})])
        real = sd.build
        calls = []

        def once(reason):
            def wrapper(*a, **k):
                if not calls:
                    calls.append(1)
                    raise sd.DashError(reason)
                return real(*a, **k)
            return wrapper
        # parse_state ya acepto el estado: que el modulo puro lo rechace es un fallo de la herramienta, nunca del archivo
        for reason, status in (("bad_state", "internal"), ("bad_input", "internal")):
            del calls[:]
            with self.subTest(reason=reason):
                with mock.patch.object(sd, "build", once(reason)):
                    dash = self.dash()
                self.assertEqual((dash["valid"], dash["state_status"], dash["message"]), (False, status, sd.MESSAGES[status]))

    def test_a_malformed_now_does_not_raise(self):
        self.build_open()
        for bad in ("nope", "", 5, ["x"], "2099-13-01T00:00:00Z", b"2099-01-01T00:00:00Z"):
            with self.subTest(now=bad):
                dash = sl_cli._dash_collect(self.proj, now=bad)
                self.assertEqual((dash["valid"], dash["state_status"], dash["message"]), (False, "internal", sd.MESSAGES["internal"]))
                self.assertIsNotNone(sd._parse(dash["generated"]))
                self.assertEqual(tuple(dash), sd.TOP_KEYS)
        self.assertTrue(sl_cli._dash_collect(self.proj)["valid"])

    def test_the_reader_repairs_and_writes_nothing_in_a_valid_project_either(self):
        self.build_open()
        before = self.snapshot()
        self.dash()
        sl_cli._dash_load(self.proj)
        self.assertEqual(self.snapshot(), before)


# ---------------------------------------------------------------------------------------------------------------
# criterio 4: tablero y Trello
# ---------------------------------------------------------------------------------------------------------------

class Spy(collections.abc.Mapping):
    """Un entorno que anota cada nombre que se le pide."""

    def __init__(self):
        self.asked = []

    def __getitem__(self, key):
        self.asked.append(key)
        raise KeyError(key)

    def __iter__(self):
        self.asked.append("<iter>")
        return iter(())

    def __len__(self):
        return 0


READER_TOP = ("_dash_load", "_dash_collect")
# la clausura cerrada de funciones de sl_cli que alcanzan los dos lectores (por nombre): si aparece otra (o desaparece una) falla la prueba
# y hay que revisarla a mano antes de anadirla aqui
READER_FUNCS = ("_backlog_analyze", "_board_check_read", "_board_configured", "_board_number", "_board_sorted", "_cards_load", "_dash_collect",
                "_dash_load", "_problem", "_requirement_number", "_sprint_budget_used", "_sprint_cap_expired", "_sprint_live", "_sprint_pick",
                "_utc_now")
READER_FORBIDDEN = ("sl_trello", "_board_credentials", "_board_engine", "BOARD_ENV_NAMES", "environ", "getenv", "subprocess", "ui_jobs", "ui_server")
SD_ALLOWED = ("build", "days_used", "valid_instant", "DashError", "MSG_CARDS_UNREADABLE")


def reader_closure(tree):
    """Los nombres de funciones de nivel de modulo que alcanzan READER_TOP, por nombre y sin salir del modulo."""
    fns = dict((n.name, n) for n in tree.body if isinstance(n, ast.FunctionDef))
    seen = set()
    todo = list(READER_TOP)
    while todo:
        name = todo.pop()
        if name in seen or name not in fns:
            continue
        seen.add(name)
        todo.extend(n.id for n in ast.walk(fns[name]) if isinstance(n, ast.Name) and n.id in fns)
    return seen


def reader_problems(text):
    """Defensa en profundidad (se esquiva): el lector Y TODA FUNCION QUE ALCANZA (la clausura cerrada READER_FUNCS) no nombran el cliente
    de Trello, sus credenciales, el entorno ni un proceso, no llaman a `open`, `exec`, `eval` ni `compile` y `sl_dash` solo se usa por
    los nombres de SD_ALLOWED. La garantia es el hook de eventos (Audited)."""
    problems = []
    tree = ast.parse(text)
    closure = reader_closure(tree)
    if closure != set(READER_FUNCS):
        problems.append(("closure", sorted(closure ^ set(READER_FUNCS)), None))
    for fn in tree.body:
        if isinstance(fn, ast.FunctionDef) and fn.name in closure:
            for node in ast.walk(fn):
                name = node.id if isinstance(node, ast.Name) else node.attr if isinstance(node, ast.Attribute) else None
                if name in READER_FORBIDDEN or name in ("open", "exec", "eval", "compile", "__import__", "getattr"):
                    problems.append(("name", fn.name, name))
                if isinstance(node, ast.Constant) and isinstance(node.value, str) and any(w in node.value for w in ("sl_trello", "SYNCLAYER_TRELLO")):
                    problems.append(("text", fn.name, node.value[:20]))
                if isinstance(node, (ast.Import, ast.ImportFrom)):
                    problems.append(("import", fn.name, None))
                if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "os":
                    problems.append(("os", fn.name, node.attr))
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "sl_dash" and node.attr not in SD_ALLOWED:
            problems.append(("sl_dash-attr", node.attr, node.lineno))
    return problems


class Board(Base):
    def put_board(self, text):
        os.makedirs(self.area, exist_ok=True)
        with open(os.path.join(self.area, "board.json"), "wb") as handle:
            handle.write(text.encode("ascii"))

    def run_guarded(self):
        spy = Spy()
        boom = mock.Mock(side_effect=AssertionError("el lector no pide credenciales ni abre el motor"))
        with mock.patch.object(os, "environ", spy), mock.patch.object(sl_cli, "_board_credentials", boom), \
                mock.patch.object(sl_cli, "_board_engine", boom):
            dash = self.dash()
        boom.assert_not_called()
        self.assertEqual([k for k in spy.asked if str(k).startswith("SYNCLAYER_TRELLO")], [])
        return dash

    def test_a_valid_board_json_is_configured_and_the_id_never_comes_out(self):
        self.project({"c01": entry("a")}, cards=[("c01", "a", {})])
        self.put_board('{"schema": 1, "list": "%s"}\n' % ("ab12" * 6))
        dash = self.run_guarded()
        self.assertEqual(dash["board"], "configured")
        self.assertNotIn("ab12ab12", json.dumps(dash))
        code, out, err = self.sin_process(sl_cli, [], None, NOW)
        self.assertIn("Tablero: configurado", out.splitlines())

    def test_absent_unreadable_or_invalid_board_json_is_not_configured(self):
        self.project({"c01": entry("a")}, cards=[("c01", "a", {})])
        self.assertEqual(self.run_guarded()["board"], "not_configured")
        for text in ("{", '{"schema": 2, "list": "%s"}\n' % ("ab12" * 6), '{"schema": 1, "list": "xx"}\n', "[]"):
            self.put_board(text)
            self.assertEqual(self.run_guarded()["board"], "not_configured", text)
        os.remove(os.path.join(self.area, "board.json"))
        os.makedirs(os.path.join(self.area, "board.json"))                    # una carpeta en lugar del archivo
        self.assertEqual(self.run_guarded()["board"], "not_configured")

    def test_the_board_is_reported_with_an_invalid_state_too(self):
        self.put_board('{"schema": 1, "list": "%s"}\n' % ("ab12" * 6))
        dash = self.run_guarded()
        self.assertEqual((dash["valid"], dash["board"]), (False, "configured"))

    def test_the_trello_client_is_not_imported_by_building_the_data(self):
        script = ("import sys\nsys.path.insert(0, %r)\nsys.path.insert(0, %r)\nimport sl_cli\nroot = sys.argv[1]\n"
                  "d = sl_cli._dash_collect(root, now=%r)\nsl_cli._dash_load(root)\n"
                  "print('sl_trello' in sys.modules, d['board'], d['valid'])\n" % (HERE, TOOLS, NOW))
        self.build_open()
        self.put_board('{"schema": 1, "list": "%s"}\n' % ("ab12" * 6))
        env = dict(os.environ)
        env["SYNCLAYER_TRELLO_KEY"] = "k" * 12
        env["SYNCLAYER_TRELLO_TOKEN"] = "t" * 12
        proc = subprocess.run([sys.executable, "-I", "-B", "-c", script, self.proj], capture_output=True, text=True, timeout=120, env=env)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout.split(), ["False", "configured", "True"])

    def test_the_static_verifier_accepts_the_real_reader_and_catches_mutants(self):
        base = tc.source_text()
        self.assertEqual(reader_problems(base), [])
        marker = "def _dash_collect(root, now=None):"
        head, tail = base.split(marker)
        body_end = tail.index("\n\n\n")
        mutants = {
            "trello": head + marker + tail[:body_end] + "\n    import sl_trello" + tail[body_end:],
            "credentials": base.replace("    when = now if (now is not None and clock_ok) else _utc_now()\n    loaded = _dash_load(root)",
                                        "    when = now if (now is not None and clock_ok) else _utc_now()\n    _board_credentials()\n    loaded = _dash_load(root)"),
            "engine": base.replace("    loaded = _dash_load(root)\n    status", "    _board_engine(root)\n    loaded = _dash_load(root)\n    status"),
            "names": base.replace("    loaded = _dash_load(root)\n    status", "    BOARD_ENV_NAMES\n    loaded = _dash_load(root)\n    status"),
            "environ": base.replace("    out = {\"state_status\": \"absent\"", "    os.environ.get('x')\n    out = {\"state_status\": \"absent\""),
            "open": base.replace("    when = now if (now is not None and clock_ok) else _utc_now()\n    loaded", "    open(root)\n    when = now if (now is not None and clock_ok) else _utc_now()\n    loaded"),
            "text": base.replace("    when = now if (now is not None and clock_ok) else _utc_now()\n    loaded", "    _x = 'SYNCLAYER_TRELLO_KEY'\n    when = now if (now is not None and clock_ok) else _utc_now()\n    loaded"),
            "helper open": base.replace("    running = sorted((k for k, e in an[\"entries\"]", "    open(live)\n    running = sorted((k for k, e in an[\"entries\"]"),
            "helper environ": base.replace("def _problem(key, text, scope):\n", "def _problem(key, text, scope):\n    os.environ.get('x')\n"),
            "helper trello": base.replace("def _board_number(key):\n", "def _board_number(key):\n    _board_credentials()\n"),
            "new helper": base.replace("    when = now if (now is not None and clock_ok) else _utc_now()\n", "    when = now if (now is not None and clock_ok) else _utc_now()\n    _brand_new_helper()\n").replace(
                "def _measure_stamp(text):", "def _brand_new_helper():\n    return 1\n\n\ndef _measure_stamp(text):"),
            "sl_dash private": base + "\n_x = sl_dash._parse\n",
            "sl_dash other": base + "\n_y = sl_dash.MESSAGES\n",
        }
        for name, body in mutants.items():
            with self.subTest(mutant=name):
                self.assertNotEqual(body, base)
                self.assertNotEqual(reader_problems(body), [])


# ---------------------------------------------------------------------------------------------------------------
# criterio 5: hook de eventos del interprete
# ---------------------------------------------------------------------------------------------------------------

AUDIT_SCRIPT = r'''
import json, os, socket, subprocess, sys, tempfile
here, tools, mode = sys.argv[1], sys.argv[2], sys.argv[3]
roots = sys.argv[4:]
sys.path.insert(0, here)
sys.path.insert(0, tools)
import sl_cli
trello_before = "sl_trello" in sys.modules
events = []
live = [False]
MASK = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_APPEND | os.O_TRUNC
# LISTA BLANCA (como Purity de tests/test_sl_dash.py): se vigilan estos prefijos y solo se permiten la apertura de lectura, os.listdir y os.scandir
WATCH = ("os.", "socket.", "subprocess.", "_winapi.", "ctypes.", "winreg.", "shutil.", "http.client.", "urllib.", "tempfile.")
ALLOW = {"os.listdir", "os.scandir"}
NET = ("socket.", "http.client.", "urllib.")
PROC = ("subprocess.", "_winapi.", "ctypes.", "winreg.", "os.system", "os.startfile", "os.exec", "os.spawn", "os.posix_spawn")


def hook(event, args):
    if not live[0]:
        return
    if event == "open":
        flags = args[2] if len(args) > 2 else None
        if not isinstance(flags, int) or flags & MASK:
            events.append(["write" if isinstance(flags, int) else "open", str(args[0])])
    elif event.startswith(WATCH) and event not in ALLOW:
        events.append(["net" if event.startswith(NET) else "proc" if event.startswith(PROC) else "write", event])


sys.addaudithook(hook)
live[0] = True
if mode == "reader":
    for root in roots:
        sl_cli._dash_collect(root, now="2099-01-04T12:30:00Z")
        sl_cli._dash_load(root)
else:
    tmp = tempfile.mkdtemp()
    with open(os.path.join(tmp, "x.txt"), "w") as handle:
        handle.write("x")
    sock = socket.socket()
    try:
        sock.connect(("127.0.0.1", 9))
    except OSError:
        pass
    sock.close()
    subprocess.run([sys.executable, "-c", "0"])
live[0] = False
print(json.dumps({"events": events, "trello_before": trello_before, "trello_after": "sl_trello" in sys.modules}))
'''


class Audited(Base):
    def run_script(self, mode, *roots):
        proc = subprocess.run([sys.executable, "-I", "-B", "-c", AUDIT_SCRIPT, HERE, TOOLS, mode] + list(roots), capture_output=True,
                              text=True, timeout=180, cwd=self.work)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return json.loads(proc.stdout.strip().splitlines()[-1])

    def test_building_the_data_writes_nothing_opens_no_connection_and_starts_no_process(self):
        self.build_open()                                                   # proyecto A: sprint abierto
        other = os.path.join(self.tmp, "second")
        os.makedirs(os.path.join(other, "docs", "product"))
        invalid = os.path.join(self.tmp, "third")
        os.makedirs(os.path.join(invalid, "docs", "product"))
        with open(os.path.join(invalid, "docs", "product", "product.json"), "wb") as handle:
            handle.write(b"{")
        empty = os.path.join(self.tmp, "fourth")
        os.makedirs(empty)
        before = self.snapshot()
        result = self.run_script("reader", self.proj, other, invalid, empty, os.path.join(self.tmp, "missing"))
        self.assertEqual(result["events"], [])
        self.assertEqual(self.snapshot(), before)
        self.assertEqual((result["trello_before"], result["trello_after"]), (False, False))

    def test_the_hook_does_see_a_write_a_connection_and_a_process(self):
        result = self.run_script("control")
        kinds = set(e[0] for e in result["events"])
        self.assertEqual(kinds, {"write", "net", "proc"}, result["events"])
        names = set(e[1] for e in result["events"])
        self.assertTrue(any(n.startswith("socket.") for n in names), names)

    def hostile_roots(self):
        """Los proyectos hostiles de InvalidState (JSON roto, esquema, clave repetida, no objeto, no ASCII, demasiado grande, enlaces,
        tarjetas rotas, PRD invalido) como carpetas temporales."""
        roots = []

        def root(files, links=()):
            base = os.path.join(self.tmp, "hostile%d" % len(roots))
            area = os.path.join(base, "docs", "product")
            os.makedirs(area)
            for name, data in files.items():
                path = os.path.join(area, name)
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "wb") as handle:
                    handle.write(data)
            roots.append(base)
            return base, area
        good = sp.serialize_state(pr.state_dict()).encode("ascii")
        state = pr.state_dict()
        state["schema"] = 2
        for data in (('{"schema": 1, "%s": ' % MARK).encode("ascii"), json.dumps(state).encode("ascii"),
                     ('{"schema": 1, "schema": 1, "%s": 1}' % MARK).encode("ascii"), b"[1, 2]",
                     ("{\"x\": \"%s \xe9\"}" % MARK).encode("latin-1"), b"{" + b" " * (sp.STATE_MAX_BYTES + 10) + b"}", b""):
            root({"product.json": data, "PRD.md": b"nada util " + MARK.encode("ascii")})
        root({"product.json": good, "PRD.md": b"x", "cards/c07-login-form.md": b"not a card " + MARK.encode("ascii"),
              "cards/notes.txt": b"ignored", "sprints/s1.md": b"x"})
        root({"product.json": good, "board.json": b"{", "cards/c07-login-form.md": b"\xff\xfe" + MARK.encode("ascii")})
        base, area = root({"product.json": good})
        self.make_link_dir(os.path.join(area, "cards"), os.path.join(self.tmp, "real-cards"))
        base, area = root({})
        os.rmdir(area)
        real = os.path.join(self.tmp, "real-product")
        os.makedirs(real)
        with open(os.path.join(real, "product.json"), "wb") as handle:
            handle.write(good)
        self.make_link_dir(area, real)
        base, area = root({"product.json": good, "PRD.md": b"x"})
        os.makedirs(os.path.join(area, "sprints", "s1.md"))                 # una carpeta con nombre de registro
        return roots

    def test_the_hostile_corpus_of_the_invalid_state_is_clean_under_the_hook_too(self):
        roots = self.hostile_roots()
        before = self.snapshot()
        result = self.run_script("reader", *roots)
        self.assertEqual(result["events"], [])
        self.assertEqual(self.snapshot(), before)

    def test_the_planning_project_is_clean_too(self):
        self.build_planning()
        self.assertEqual(self.run_script("reader", self.proj)["events"], [])

    def test_the_closed_project_is_clean_too(self):
        self.build_closed()
        self.assertEqual(self.run_script("reader", self.proj)["events"], [])


# ---------------------------------------------------------------------------------------------------------------
# criterio 6: la decision registrada
# ---------------------------------------------------------------------------------------------------------------

class PlanFile(unittest.TestCase):
    def test_the_plan_records_the_decision_with_its_reasons(self):
        with open(PLAN_FILE, "rb") as handle:
            text = handle.read().decode("utf-8")
        self.assertIn("### 3.1 Decisi", text)
        self.assertIn("p\u00e1gina generada", text)
        self.assertIn("UI local", text)
        self.assertRegex(text, r"\*\*Elegida: A \(p\u00e1gina generada\)")
        self.assertIn("| D1 |", text)
        self.assertIn("Justificaci\u00f3n para este proyecto", text)
        section = text.split("### 3.1")[1].split("### 3.2")[0]
        self.assertIn("ui_server", section)
        self.assertIn("c19 y c20", section)

    def test_the_plan_contains_the_phrase_that_the_product_area_is_untouched(self):
        with open(PLAN_FILE, "rb") as handle:
            text = handle.read().decode("utf-8")
        self.assertIn("NO cambia nada bajo `docs/product/`", text)


if __name__ == "__main__":
    unittest.main()
