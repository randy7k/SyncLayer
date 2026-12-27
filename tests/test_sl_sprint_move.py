"""Pruebas de `sl_cli sprint move CLAVE ESTADO` y `sl_cli sprint next` (Fase 13A, T6; solo biblioteca estandar).

Casos A12 (y la parte de gramatica A15 de estas dos formas) del plan docs/plans/2026-12-10-fase13-prd-y-flujo-del-producto.md (3.6, 3.7, 3.9 y
3.12): una sola tarjeta en `doing`, se niega sin rama de integracion, con el presupuesto agotado (segun la ultima medida) o con el tope de
dias vencido (reloj inyectado, nunca sleep), los intervalos, el ID fijado al primer `doing` con el sprint abierto, y las lineas de `sprint
next` (`En curso`, `Tarjeta`, `Sin tarjetas listas`) con la forma que compara la skill. `move` es de UN paso (reversible, sin huella) y
mueve el espejo de la tarjeta junto con product.json. `next` solo lee.
Cada prueba usa carpetas temporales con HOME y USERPROFILE temporales y nunca toca ~/.claude ni este repositorio como proyecto.
El archivo es ASCII y no lleva ningun nombre de agente como literal (esta en PARAMETRIZED de tests/test_rename.py).
"""

import ast
import contextlib
import datetime
import io
import os
import re
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
sys.path.insert(0, HERE)
sys.path.insert(0, TOOLS)

import product_ref as pr  # noqa: E402
import sl_cli  # noqa: E402
import sl_product as sp  # noqa: E402
import test_sl_cli as tc  # noqa: E402
import test_sl_launcher as tl  # noqa: E402
import test_sl_sprint as ts  # noqa: E402

entry = ts.entry
SECRET = "SECRETVALUE"
ZERO = ts.ZERO
T0 = "2099-01-01T00:00:00Z"
T1 = "2099-01-01T01:00:00Z"
T2 = "2099-01-01T02:00:00Z"
T3 = "2099-01-01T03:00:00Z"
T4 = "2099-01-01T04:00:00Z"


def plus(stamp, **delta):
    value = datetime.datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%SZ") + datetime.timedelta(**delta)
    return value.strftime("%Y-%m-%dT%H:%M:%SZ")


class Base(ts.Base):
    def mv(self, key, to, now=T1, proj=None):
        """`sprint move KEY TO` en el proceso, con el reloj inyectado."""
        return self.sin_process(sl_cli, ["move", key, to], proj, now)

    def nx(self, now=T1):
        return self.sin_process(sl_cli, ["next"], None, now)

    def sp_run(self, args, now=T0):
        return self.sin_process(sl_cli, list(args), None, now)

    def start_at(self, now=T0):
        code, out, err = self.sp_run(["start"], now)
        self.assertEqual((code, err), (0, ""), out)
        token = ts.TOKEN_RE.findall(out)[0]
        code, out, err = self.sp_run(["start", "--confirm", token], now)
        self.assertEqual((code, err), (0, ""), out)

    def opened(self, days=None, branch="main", cards=None, deps=None, start=T0):
        """c01 (3 puntos, prioridad 30) y c02 (5 puntos, prioridad 20) en un sprint abierto a las T0 (presupuesto 2000000)."""
        over2 = {"estimate": "5", "priority": "20"}
        if deps:
            over2["dependencies"] = deps
        self.project({"c01": entry("a"), "c02": entry("b"), "c03": entry("c")},
                     cards=[("c01", "a", {"priority": "30"}), ("c02", "b", over2), ("c03", "c", {"estimate": "2", "priority": "10"})])
        for key in cards or ("c01", "c02"):
            self.assertEqual(self.sp_run(["add", key])[0], 0)
        self.assertEqual(self.sp_run(["set", "budget", "2000000"])[0], 0)
        if branch is not None:
            self.assertEqual(self.sp_run(["set", "branch", branch])[0], 0)
        if days is not None:
            self.assertEqual(self.sp_run(["set", "days", str(days)])[0], 0)
        self.start_at(start)

    def close_sprint(self, now):
        """Cierra el sprint abierto con sl_product (la forma `sprint close` no existe todavia): lo no terminado vuelve a backlog."""
        self.put_state(sp.next_state(self.read_state(), "close", now=now))
        self.sync_mirrors()

    def measure(self, key, **tokens):
        """Lo que dejaria `sprint measure` (T7): la medida acumulada de la tarjeta y lo medido EN el sprint abierto (solo cuentan los cuatro
        campos de tokens; es lo que lee `move ... doing` para el presupuesto)."""
        state = self.read_state()
        base = {name: 0 for name in sp.MEASURE_KEYS}
        base.update(tokens)
        state["cards"][key]["measure"] = base
        live = [item for item in state["sprints"] if item["state"] == "open"][0]
        live["measured_tokens"] = sum(base[name] for name in sl_cli.SPRINT_TOKEN_FIELDS)
        self.put_state(state)

    def lines_of(self, out):
        return out.splitlines()


# ---------------------------------------------------------------------------------------------------------------
# A12: move
# ---------------------------------------------------------------------------------------------------------------

class A12Move(Base):
    def test_doing_opens_an_interval_fixes_the_id_and_mirrors_the_card(self):
        self.opened()
        original = self.card_lines("c01", "a")
        code, out, err = self.mv("c01", "doing", T1)
        self.assertEqual((code, err), (0, ""), out)
        state = self.read_state()
        self.assertEqual(sp.validate_state(state), [])
        card = state["cards"]["c01"]
        self.assertEqual((card["state"], card["id"], card["intervals"]), ("doing", "s1-c01-a", [[T1, None]]))
        new = self.card_lines("c01", "a")
        self.assertEqual([i for i, (a, b) in enumerate(zip(original, new)) if a != b], [9, 10])
        self.assertEqual((new[8], new[9], new[10]), ("sprint: s1", "status: In Progress", "branch: card/s1-c01-a"))
        self.assertIn("Guardado: docs/product/product.json", out)
        self.assertIn("Guardado: docs/product/cards/c01-a.md", out)
        self.assertIn("ID de la tarjeta: s1-c01-a (rama card/s1-c01-a)", out.splitlines())
        self.assertEqual(self.problems(self.board()), [])
        self.assertNotIn("ID de la tarjeta", self.mv("c01", "done", T2)[1])
        self.mv("c01", "todo", T3)
        self.assertEqual(self.mv("c01", "doing", T4)[0], 0)
        self.assertNotIn("ID de la tarjeta", self.mv("c01", "todo", plus(T4, hours=1))[1])

    def test_done_closes_the_interval_and_keeps_the_id_and_the_branch(self):
        self.opened()
        self.mv("c01", "doing", T1)
        code, out, err = self.mv("c01", "done", T2)
        self.assertEqual((code, err), (0, ""), out)
        card = self.read_state()["cards"]["c01"]
        self.assertEqual((card["state"], card["id"], card["intervals"]), ("done", "s1-c01-a", [[T1, T2]]))
        new = self.card_lines("c01", "a")
        self.assertEqual((new[9], new[10]), ("status: Done", "branch: card/s1-c01-a"))
        self.assertEqual(self.problems(self.board()), [])

    def test_a_done_card_with_checked_criteria_and_no_open_one_can_be_moved(self):
        # decision del propietario: una tarjeta Done con `- [x]` y ningun `- [ ]` es valida; move no mira los criterios
        self.opened()
        self.mv("c01", "doing", T1)
        path = self.card_path("c01", "a")
        text = self.read_card("c01", "a")
        self.assertIn("- [ ]", text)
        with open(path, "wb") as f:
            f.write(text.replace("- [ ]", "- [x]").encode("utf-8"))
        code, out, err = self.mv("c01", "done", T2)
        self.assertEqual((code, err), (0, ""), out)
        self.assertEqual(self.problems(self.board()), [])

    def test_todo_closes_or_reopens_and_the_id_does_not_change(self):
        self.opened()
        self.mv("c01", "doing", T1)
        code, out, err = self.mv("c01", "todo", T2)
        self.assertEqual((code, err), (0, ""), out)
        card = self.read_state()["cards"]["c01"]
        self.assertEqual((card["state"], card["id"], card["intervals"]), ("todo", "s1-c01-a", [[T1, T2]]))
        new = self.card_lines("c01", "a")
        self.assertEqual((new[9], new[10]), ("status: To Do", "branch: card/s1-c01-a"))   # el ID fijado deja su rama
        self.assertEqual(self.mv("c01", "doing", T3)[0], 0)
        self.assertEqual(self.mv("c01", "done", T4)[0], 0)
        self.assertEqual(self.mv("c01", "todo", plus(T4, hours=1))[0], 0)
        card = self.read_state()["cards"]["c01"]
        self.assertEqual(card["id"], "s1-c01-a")
        self.assertEqual(card["intervals"], [[T1, T2], [T3, T4]])
        self.assertEqual(self.problems(self.board()), [])

    def test_only_one_card_can_be_doing(self):
        self.opened()
        self.assertEqual(self.mv("c01", "doing", T1)[0], 0)
        before = self.snap()
        code, out, err = self.mv("c02", "doing", T2)
        self.assertEqual((code, out.count("Guardado")), (1, 0), out)
        self.assertIn(sp.MESSAGES["another_doing"], err)
        self.assertEqual(self.snap(), before)
        self.assertEqual(self.mv("c01", "done", T2)[0], 0)
        self.assertEqual(self.mv("c02", "doing", T3)[0], 0)

    def test_it_is_refused_without_an_integration_branch(self):
        self.opened(branch=None)
        before = self.snap()
        code, out, err = self.mv("c01", "doing", T1)
        self.assertEqual(code, 1, out)
        self.assertIn(sp.MESSAGES["no_integration_branch"], err)
        self.assertIn(sl_cli.MSG_SPRINT_MOVE_BRANCH, err)
        self.assertEqual(self.snap(), before)
        self.assertEqual(self.sp_run(["set", "branch", "main"])[0], 0)
        self.assertEqual(self.mv("c01", "doing", T1)[0], 0)

    def test_it_is_refused_when_the_budget_is_used_up_by_the_last_measure(self):
        self.opened()
        self.mv("c01", "doing", T1)
        self.mv("c01", "done", T2)
        self.measure("c01", input_tokens=1500000, output_tokens=499999)
        self.assertEqual(self.mv("c02", "doing", T3)[0], 0)       # 1999999 de 2000000: queda uno
        self.assertEqual(self.mv("c02", "todo", T4)[0], 0)
        self.measure("c01", input_tokens=1500000, output_tokens=500000)
        before = self.snap()
        code, out, err = self.mv("c02", "doing", plus(T4, hours=1))
        self.assertEqual(code, 1, out)
        self.assertIn(sp.MESSAGES["budget_exhausted"], err)
        self.assertIn(sl_cli.MSG_SPRINT_MOVE_BUDGET, err)
        self.assertEqual(self.snap(), before)
        # la salida: subir el presupuesto
        self.assertEqual(self.sp_run(["set", "budget", "2000001"], plus(T4, hours=1))[0], 0)
        self.assertEqual(self.mv("c02", "doing", plus(T4, hours=2))[0], 0)

    def test_the_budget_reads_the_sprint_measured_tokens_and_not_the_card_counters(self):
        # El helper `measure()` calcula `measured_tokens` con SPRINT_TOKEN_FIELDS: esta prueba ya NO garantiza que solo los cuatro
        # campos de tokens cuenten. Esa garantia (producto real, `sprint measure`) vive en tests/test_sl_measure.py
        # (`test_the_four_token_fields_count_and_requests_calls_and_seconds_do_not`); aqui solo se prueba que el presupuesto lee
        # `measured_tokens` del sprint y no los contadores de la tarjeta.
        self.opened()
        self.mv("c01", "doing", T1)
        self.mv("c01", "done", T2)
        self.measure("c01", cache_read_tokens=1000000, cache_creation_tokens=1000000)
        self.assertEqual(self.mv("c02", "doing", T3)[0], 1)
        self.measure("c01", requests=10 ** 9, calls=10 ** 9, agent_seconds=10 ** 9, wall_seconds=10 ** 9, doubtful=10 ** 9)
        self.assertEqual(self.mv("c02", "doing", T3)[0], 0)

    def test_the_cumulative_measure_of_a_card_alone_never_counts_for_the_budget(self):
        self.opened()
        state = self.read_state()
        state["cards"]["c03"]["measure"] = {name: 0 for name in sp.MEASURE_KEYS}
        state["cards"]["c03"]["measure"]["input_tokens"] = 5000000     # la medida acumulada de una tarjeta no es lo medido en el sprint
        self.put_state(state)
        self.sync_mirrors()
        self.assertEqual(self.mv("c01", "doing", T1)[0], 0)

    def test_the_day_cap_is_checked_against_the_injected_clock(self):
        self.opened(days=2)
        before = self.snap()
        code, out, err = self.mv("c01", "doing", plus(T0, days=2))
        self.assertEqual(code, 1, out)
        self.assertIn(sp.MESSAGES["cap_expired"], err)
        self.assertIn(sl_cli.MSG_SPRINT_MOVE_CAP, err)
        self.assertEqual(self.snap(), before)
        self.assertEqual(self.mv("c01", "doing", plus(T0, days=2, seconds=-1))[0], 0)

    def test_without_a_cap_there_is_no_time_limit(self):
        self.opened()
        self.assertEqual(self.mv("c01", "doing", plus(T0, days=3650))[0], 0)

    def test_the_cap_and_the_budget_can_be_raised_in_an_open_sprint_and_then_move_works(self):
        self.opened(days=1)
        late = plus(T0, days=1)
        self.assertEqual(self.mv("c01", "doing", late)[0], 1)
        self.assertEqual(self.sp_run(["set", "days", "5"], late)[0], 0)
        self.assertEqual(self.mv("c01", "doing", late)[0], 0)

    def test_done_and_todo_are_not_blocked_by_the_budget_or_the_cap(self):
        self.opened(days=1)
        self.assertEqual(self.mv("c01", "doing", T1)[0], 0)
        late = plus(T0, days=30)
        self.assertEqual(self.mv("c01", "done", late)[0], 0)
        self.assertEqual(self.mv("c01", "todo", plus(late, hours=1))[0], 0)

    def test_a_dependency_must_be_done(self):
        self.opened(deps="c01")
        before = self.snap()
        code, out, err = self.mv("c02", "doing", T1)
        self.assertEqual(code, 1, out)
        self.assertIn(sp.MESSAGES["dependency_not_done"], err)
        self.assertEqual(self.snap(), before)
        self.mv("c01", "doing", T1)
        self.assertEqual(self.mv("c01", "done", T2)[0], 0)
        self.assertEqual(self.mv("c02", "doing", T3)[0], 0)

    def test_the_card_must_be_admitted_in_the_open_sprint_and_in_the_right_state(self):
        self.opened()
        before = self.snap()
        for key, to, message in (("c03", "doing", sp.MESSAGES["bad_transition"]),     # admitida pero en backlog (fuera del sprint)
                                 ("c04", "doing", sl_cli.MSG_SPRINT_UNKNOWN % "c04"),
                                 ("c01", "done", sp.MESSAGES["bad_transition"]),      # todo -> done no existe
                                 ("c01", "todo", sp.MESSAGES["bad_transition"])):     # todo -> todo tampoco
            with self.subTest(key=key, to=to):
                code, out, err = self.mv(key, to)
                self.assertEqual(code, 1, out)
                self.assertIn(message, err)
        self.assertEqual(self.snap(), before)
        self.assertEqual(self.mv("c01", "doing", T1)[0], 0)
        self.assertEqual(self.mv("c01", "doing", T2)[0], 1)          # doing -> doing tampoco

    def test_a_sprint_in_planning_or_none_refuses_move(self):
        self.three()
        self.assertEqual(self.sp_run(["add", "c01"])[0], 0)
        before = self.snap()
        code, out, err = self.mv("c01", "doing")
        self.assertEqual(code, 1, out)
        self.assertIn(sl_cli.MSG_SPRINT_NOT_OPEN, err)
        self.assertEqual(self.snap(), before)

    def test_without_a_sprint_at_all_or_with_a_closed_one_move_is_refused(self):
        self.three()
        before = self.snap()
        code, out, err = self.mv("c01", "doing")
        self.assertEqual(code, 1, out)
        self.assertIn(sl_cli.MSG_SPRINT_NOT_OPEN, err)
        self.assertEqual(self.snap(), before)
        self.opened()
        self.mv("c01", "doing", T1)
        self.close_sprint(T2)
        self.assertEqual(self.read_state()["sprints"][0]["state"], "closed")
        before = self.snap()
        for key, to in (("c01", "doing"), ("c02", "doing"), ("c01", "todo"), ("c01", "done")):
            with self.subTest(key=key, to=to):
                code, out, err = self.mv(key, to, T3)
                self.assertEqual(code, 1, out)
                self.assertIn(sl_cli.MSG_SPRINT_NOT_OPEN, err)
        self.assertEqual(self.snap(), before)

    def test_without_product_json_it_is_refused(self):
        self.put_prd()
        code, out, err = self.mv("c01", "doing")
        self.assertEqual(code, 1, out)
        self.assertIn(sl_cli.MSG_SPRINT_NO_STATE, err)

    def test_a_clock_before_the_last_instant_is_refused_and_writes_nothing(self):
        self.opened()
        self.mv("c01", "doing", T2)
        before = self.snap()
        code, out, err = self.mv("c01", "done", T1)
        self.assertEqual(code, 1, out)
        self.assertIn(sp.MESSAGES["bad_timestamp"], err)
        self.assertEqual(self.snap(), before)

    def test_a_card_with_a_divergence_is_blocked_and_the_others_are_not(self):
        self.opened()
        self.edit_card("c01", "a", "status: To Do", "status: Done")
        before = self.snap()
        for to in ("doing", "done", "todo"):
            with self.subTest(to=to):
                code, out, err = self.mv("c01", to)
                self.assertEqual(code, 1, out)
                self.assertIn(sl_cli.MSG_SPRINT_BLOCKED % "c01", err)
                self.assertIn("Problema: c01: espejo distinto de product.json (status)", out)
        self.assertEqual(self.snap(), before)
        self.assertEqual(self.mv("c02", "doing", T1)[0], 0)

    def test_a_content_problem_blocks_doing_but_not_done_or_todo(self):
        self.opened()
        self.mv("c01", "doing", T1)
        self.edit_card("c01", "a", "requirement: FR-01", "requirement: FR-99")
        code, out, err = self.mv("c01", "done", T2)
        self.assertEqual((code, err), (0, ""), out)
        self.assertEqual(self.mv("c01", "todo", T3)[0], 0)
        before = self.snap()
        code, out, err = self.mv("c01", "doing", T4)
        self.assertEqual(code, 1, out)
        self.assertIn(sl_cli.MSG_SPRINT_BLOCKED % "c01", err)
        self.assertEqual(self.snap(), before)

    def test_an_invalid_card_file_blocks_it_without_echo(self):
        self.opened()
        self.put_card("c01", "a", estimate="4", title="T" + SECRET)
        code, out, err = self.mv("c01", "doing")
        self.assertEqual(code, 1)
        self.assertNotIn(SECRET, out + err)

    def test_the_body_of_the_card_never_leaves(self):
        self.opened()
        self.put_card("c01", "a", priority="30", title="T" + SECRET, body=["## Description", SECRET + " body", "", "## Acceptance criteria", "- [ ] ok"],
                      status="To Do", sprint="s1")
        code, out, err = self.mv("c01", "doing")
        self.assertNotIn(SECRET, out + err)

    def test_the_card_changing_while_it_is_read_writes_nothing(self):
        self.opened()
        real = sl_cli.sl_product.read_area_file
        path = self.card_path("c01", "a")

        def edited(root, rel, *a, **k):
            if rel.endswith("c01-a.md"):
                edited.count = getattr(edited, "count", 0) + 1
            if rel.endswith("c01-a.md") and edited.count == 2:      # la segunda lectura es la del plan (la primera, la carga)
                with open(path, "ab") as f:
                    f.write(b"- [ ] extra\n")
            return real(root, rel, *a, **k)
        before = self.file_bytes(self.state_path)
        with mock.patch.object(sl_cli.sl_product, "read_area_file", edited):
            code, out, err = self.mv("c01", "doing")
        self.assertEqual(code, 1, out)
        self.assertIn(sl_cli.MSG_SPRINT_CARD_CHANGED, err)
        self.assertEqual(self.file_bytes(self.state_path), before)

    def test_a_half_write_is_exit_1_with_its_message_and_the_board_shows_it(self):
        self.opened()
        real = sl_cli.sl_product.write_area_file
        calls = []

        def second_fails(root, rel, text, etag):
            calls.append(rel)
            if len(calls) == 2:
                with open(self.card_path("c01", "a"), "ab") as f:
                    f.write(b"- [ ] extra\n")
            return real(root, rel, text, etag)
        with mock.patch.object(sl_cli.sl_product, "write_area_file", second_fails):
            code, out, err = self.mv("c01", "doing", T1)
        self.assertEqual(code, 1, out)
        self.assertIn(sl_cli.MSG_SPRINT_HALF, err)
        self.assertEqual(calls, ["product.json", "cards/c01-a.md"])
        self.assertEqual(self.read_state()["cards"]["c01"]["state"], "doing")
        self.assertTrue(any("espejo distinto" in p for p in self.problems(self.board())))

    def test_a_cap_that_does_not_fit_in_a_date_gives_a_fixed_message_only_for_doing(self):
        far = "9999-12-30T00:00:00Z"
        self.opened(start=far)
        self.assertEqual(self.mv("c01", "doing", plus(far, hours=1))[0], 0)
        self.assertEqual(self.sp_run(["set", "days", "5"], far)[0], 0)
        self.assertEqual(self.mv("c01", "done", plus(far, hours=2))[0], 0)       # done y todo no miran el tope
        self.assertEqual(self.mv("c01", "todo", plus(far, hours=3))[0], 0)
        before = self.snap()
        code, out, err = self.mv("c01", "doing", plus(far, hours=4))
        self.assertEqual(code, 1, out)
        self.assertIn(sl_cli.MSG_SPRINT_CLOCK, err)
        self.assertNotIn("Traceback", out + err)
        self.assertNotIn("Guardado", out)
        self.assertEqual(self.snap(), before)

    def test_the_budget_and_the_cap_are_not_calculated_for_done_and_todo(self):
        self.opened(days=1)
        self.mv("c01", "doing", T1)
        with mock.patch.object(sl_cli, "_sprint_budget_used", side_effect=AssertionError("budget")), \
                mock.patch.object(sl_cli, "_sprint_cap_expired", side_effect=AssertionError("cap")):
            self.assertEqual(self.mv("c01", "done", T2)[0], 0)
            self.assertEqual(self.mv("c01", "todo", T3)[0], 0)

    def test_a_carried_card_does_not_bring_its_old_tokens_and_the_new_sprint_is_not_born_exhausted(self):
        # Decision de T7: el presupuesto cuenta lo medido EN el sprint (`measured_tokens`); el `measure` acumulado de la tarjeta no entra.
        self.opened()
        self.mv("c01", "doing", T1)
        self.measure("c01", input_tokens=2000000)
        self.assertEqual(self.mv("c02", "doing", T2)[0], 1)            # en el sprint 1 si esta agotado
        self.close_sprint(T2)
        card = self.read_state()["cards"]["c01"]
        self.assertEqual((card["state"], card["sprint"], card["id"]), ("backlog", None, "s1-c01-a"))   # el ID fijado se conserva (A14)
        self.assertEqual(card["measure"]["input_tokens"], 2000000)      # y su medida acumulada tambien
        self.assertEqual(self.sp_run(["add", "c01"], T3)[0], 0)
        self.assertEqual(self.sp_run(["add", "c02"], T3)[0], 0)
        self.assertEqual(self.sp_run(["set", "branch", "main"], T3)[0], 0)
        self.start_at(T3)
        state = self.read_state()
        self.assertEqual(state["sprints"][1]["state"], "open")
        self.assertIsNone(state["sprints"][1]["measured_tokens"])
        self.assertEqual(state["sprints"][0]["measured_tokens"], 2000000)     # el sprint cerrado conserva lo suyo
        self.assertEqual(state["cards"]["c01"]["id"], "s1-c01-a")
        code, out, err = self.mv("c02", "doing", T4)           # el sprint 2 no ha gastado nada: no esta agotado
        self.assertEqual((code, err), (0, ""), out)
        self.assertEqual(self.mv("c02", "todo", plus(T4, hours=1))[0], 0)
        self.edit_card("c02", "b", "priority: 20", "priority: 40")     # que next ofrezca primero la arrastrada
        lines = self.nx(plus(T4, hours=2))[1].splitlines()
        self.assertIn("Tarjeta: c01", lines)
        self.assertIn("ID: s1-c01-a", lines)                   # el ID fijado sobrevive al arrastre
        self.assertIn("ID fijado: si", lines)

    def test_a_measured_card_removed_with_drop_keeps_counting_for_the_budget(self):
        # Decision de T7: lo gastado en el sprint no se pierde porque la tarjeta salga de el.
        self.opened()
        self.measure("c01", input_tokens=2000000)
        self.assertEqual(self.mv("c02", "doing", T1)[0], 1)
        self.assertEqual(self.sp_run(["drop", "c01"], T1)[0], 0)
        self.assertEqual(self.mv("c02", "doing", T2)[0], 1)
        self.assertEqual(self.read_state()["sprints"][0]["measured_tokens"], 2000000)
        self.assertEqual(self.sp_run(["set", "budget", "2000001"], T2)[0], 0)
        self.assertEqual(self.mv("c02", "doing", T2)[0], 0)

    def test_the_title_and_the_mirror_of_other_cards_do_not_change(self):
        self.opened()
        others = [self.read_card(k, s) for k, s in (("c02", "b"), ("c03", "c"))]
        self.mv("c01", "doing")
        self.assertEqual([self.read_card(k, s) for k, s in (("c02", "b"), ("c03", "c"))], others)

    def test_the_clock_is_read_once_per_command_and_no_sleep_is_used(self):
        self.opened()
        calls = []
        out = io.StringIO()
        with mock.patch.object(sl_cli, "_utc_now", lambda: calls.append(1) or T1), contextlib.redirect_stdout(out):
            code = sl_cli.main(["--target", self.target, "--cwd", self.proj, "sprint", "move", "c01", "doing"])
        out = out.getvalue()
        self.assertEqual(code, 0, out)
        self.assertEqual(len(calls), 1)
        self.assertEqual(sleep_in_sprint_code(tc.source_text()), [])

    def test_the_sleep_check_covers_the_whole_module_except_the_closed_list(self):
        base = tc.source_text()
        self.assertIn("sleep", base)   # los puntos de inyeccion de `planner` (c34, c37) la nombran: lista cerrada
        self.assertEqual(sleep_in_sprint_code(base), [])
        extras = ("\ndef _sprint_wait():\n    time.sleep(1)\n", "\ndef _sprint_import():\n    import time\n    time.sleep(1)\n",
                  "\ndef _sprint_other():\n    sleep(1)\n", "\ndef _planner_wait():\n    time.sleep(1)\n", "\nX = time.sleep\n")
        for extra in extras:
            with self.subTest(extra=extra):
                self.assertNotEqual(sleep_in_sprint_code(base + extra), [])
        for helper in ("def _backlog_load(", "def _preview_rows(", "def _say("):
            with self.subTest(helper=helper):
                at = base.index(helper)
                end = base.index("\n", base.index(":\n", at))   # fin de la linea de la firma (la firma cabe en una linea)
                mutant = base[:end + 1] + "    time.sleep(1)\n" + base[end + 1:]
                self.assertEqual(sleep_in_sprint_code(mutant), [helper[4:-1]])


SLEEP_ALLOWED_FUNCS = ("_planner_run", "_planner_engine")   # inyectan `sleep` a sl_msauth y sl_planner (c34, c37)
SLEEP_ALLOWED_ASSIGN = "_PLANNER_SERVICE"


def sleep_in_sprint_code(text):
    """Los elementos de TODO el modulo (funciones, clases y asignaciones de nivel superior; ast, por segmento de codigo) que nombran
    `sleep` fuera de la lista cerrada: las funciones `_planner_run` y `_planner_engine` y la asignacion de `_PLANNER_SERVICE`. Un
    `time.sleep` en cualquier otro sitio (un ayudante de sprint como `_backlog_load`, `_preview_rows` o `_say`) lo detecta."""
    found = []
    for node in ast.parse(text).body:
        name = getattr(node, "name", None)
        if name is None and isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
            name = node.targets[0].id
        if name in SLEEP_ALLOWED_FUNCS or name == SLEEP_ALLOWED_ASSIGN:
            continue
        if "sleep" in (ast.get_source_segment(text, node) or ""):
            found.append(name or type(node).__name__)
    return found


# ---------------------------------------------------------------------------------------------------------------
# A12: next
# ---------------------------------------------------------------------------------------------------------------

BRANCH_RE = re.compile(r"Rama de integracion: (sin fijar|[a-z0-9][a-z0-9_/-]*)\Z")
CARD_RE = re.compile(r"Tarjeta: (c[0-9]{2,3})\Z")
RUNNING_RE = re.compile(r"En curso: (c[0-9]{2,3})\Z")
ID_RE = re.compile(r"ID: (s[0-9]+-c[0-9]{2,3}-[a-z0-9-]+)\Z")
FIXED_RE = re.compile(r"ID fijado: (si|no)\Z")
BRANCH_OF_CARD_RE = re.compile(r"Rama: (card/s[0-9]+-c[0-9]{2,3}-[a-z0-9-]+)\Z")


class A12Next(Base):
    def test_the_first_ready_card_by_priority_with_the_id_it_would_get(self):
        self.opened()
        before = self.snap()
        code, out, err = self.nx()
        self.assertEqual((code, err), (0, ""), out)
        lines = self.lines_of(out)
        self.assertEqual(lines[0].startswith("Alcance: proyecto "), True)
        self.assertIn("Rama de integracion: main", lines)
        self.assertIn("Tarjeta: c02", lines)                 # prioridad 20 va antes que 30
        self.assertIn("ID: s1-c02-b", lines)
        self.assertIn("ID fijado: no", lines)
        self.assertIn("Rama: card/s1-c02-b", lines)
        self.assertFalse(any(l.startswith("En curso") for l in lines))
        self.assertEqual(self.snap(), before)

    def test_the_lines_match_the_regexes_the_skill_uses(self):
        self.opened()
        lines = self.lines_of(self.nx()[1])
        for regex in (BRANCH_RE, CARD_RE, ID_RE, FIXED_RE, BRANCH_OF_CARD_RE):
            with self.subTest(regex=regex.pattern):
                self.assertEqual(len([l for l in lines if regex.match(l)]), 1, lines)

    def test_a_card_in_progress_is_resumed_with_its_fixed_id(self):
        self.opened()
        self.mv("c02", "doing", T1)
        code, out, err = self.nx(T2)
        self.assertEqual((code, err), (0, ""), out)
        lines = self.lines_of(out)
        self.assertIn("En curso: c02", lines)
        self.assertNotIn("Tarjeta: c01", lines)
        self.assertIn("ID: s1-c02-b", lines)
        self.assertIn("ID fijado: si", lines)
        self.assertIn("Rama: card/s1-c02-b", lines)
        self.assertEqual(len([l for l in lines if RUNNING_RE.match(l)]), 1)
        self.assertFalse(any(CARD_RE.match(l) for l in lines))

    def test_after_done_the_next_is_the_other_and_then_there_are_none(self):
        self.opened()
        self.mv("c02", "doing", T1)
        self.mv("c02", "done", T2)
        self.assertIn("Tarjeta: c01", self.lines_of(self.nx(T3)[1]))
        self.mv("c01", "doing", T3)
        self.mv("c01", "done", T4)
        code, out, err = self.nx(plus(T4, hours=1))
        self.assertEqual((code, err), (0, ""), out)
        lines = self.lines_of(out)
        self.assertIn("Sin tarjetas listas", lines)
        self.assertIn("Rama de integracion: main", lines)
        for prefix in ("Tarjeta:", "En curso:", "ID:", "ID fijado:", "Rama:"):
            self.assertFalse(any(l.startswith(prefix) for l in lines), prefix)

    def test_a_card_that_was_started_before_keeps_its_id_in_next(self):
        self.opened()
        self.mv("c02", "doing", T1)
        self.mv("c02", "todo", T2)
        lines = self.lines_of(self.nx(T3)[1])
        self.assertIn("Tarjeta: c02", lines)
        self.assertIn("ID fijado: si", lines)
        self.assertIn("ID: s1-c02-b", lines)

    def test_a_card_whose_dependency_is_not_done_is_not_ready(self):
        self.opened(deps="c01")
        lines = self.lines_of(self.nx()[1])
        self.assertIn("Tarjeta: c01", lines)                  # c02 (prioridad 20) depende de c01
        self.mv("c01", "doing", T1)
        self.mv("c01", "done", T2)
        self.assertIn("Tarjeta: c02", self.lines_of(self.nx(T3)[1]))

    def test_without_an_integration_branch_it_is_refused_with_the_plan_line(self):
        # supuesto 10 del plan: `next` se niega sin rama de integracion; la linea de 3.9 sale igual (`sin fijar`)
        self.opened(branch=None)
        before = self.snap()
        code, out, err = self.nx()
        self.assertEqual(code, 1, out)
        self.assertIn(sl_cli.MSG_SPRINT_NEXT_BRANCH, err)
        lines = self.lines_of(out)
        self.assertIn("Rama de integracion: sin fijar", lines)
        self.assertEqual(len([l for l in lines if BRANCH_RE.match(l)]), 1)
        self.assertFalse(any(CARD_RE.match(l) or RUNNING_RE.match(l) or l.startswith(("ID", "Sin tarjetas")) for l in lines))
        self.assertEqual(self.snap(), before)
        self.assertEqual(self.sp_run(["set", "branch", "main"])[0], 0)
        self.assertEqual(self.nx()[0], 0)

    def test_the_tie_in_priority_is_broken_by_the_key(self):
        self.opened()
        self.edit_card("c02", "b", "priority: 20", "priority: 30")
        lines = self.lines_of(self.nx()[1])
        self.assertIn("Tarjeta: c01", lines)                  # misma prioridad (30): la clave menor
        self.edit_card("c01", "a", "priority: 30", "priority: 40")
        self.assertIn("Tarjeta: c02", self.lines_of(self.nx()[1]))

    def test_a_running_card_with_only_a_check_problem_is_still_resumed(self):
        self.opened()
        self.mv("c02", "doing", T1)
        self.edit_card("c02", "b", "requirement: FR-01", "requirement: FR-99")
        code, out, err = self.nx(T2)
        self.assertEqual((code, err), (0, ""), out)
        lines = self.lines_of(out)
        self.assertIn("En curso: c02", lines)
        self.assertTrue(any(l.startswith("Problema: c02") for l in lines), lines)

    def test_a_blocked_card_is_not_offered_and_its_problem_is_listed(self):
        self.opened()
        self.edit_card("c02", "b", "status: To Do", "status: Done")
        code, out, err = self.nx()
        self.assertEqual((code, err), (0, ""), out)
        lines = self.lines_of(out)
        self.assertIn("Tarjeta: c01", lines)
        self.assertIn("Problema: c02: espejo distinto de product.json (status)", lines)
        self.edit_card("c01", "a", "status: To Do", "status: Done")
        lines = self.lines_of(self.nx()[1])
        self.assertIn("Sin tarjetas listas", lines)

    def test_a_running_card_with_a_divergence_stops_next(self):
        self.opened()
        self.mv("c02", "doing", T1)
        self.edit_card("c02", "b", "status: In Progress", "status: Done")
        code, out, err = self.nx(T2)
        self.assertEqual(code, 1, out)
        self.assertIn(sl_cli.MSG_SPRINT_BLOCKED % "c02", err)
        self.assertFalse(any(l.startswith(("En curso", "Tarjeta", "ID", "Rama:")) for l in out.splitlines()))

    def test_it_needs_an_open_sprint_and_a_state(self):
        self.put_prd()
        code, out, err = self.nx()
        self.assertEqual(code, 1, out)
        self.assertIn(sl_cli.MSG_SPRINT_NO_STATE, err)
        self.three()
        self.sp_run(["add", "c01"])
        code, out, err = self.nx()
        self.assertEqual(code, 1, out)
        self.assertIn(sl_cli.MSG_SPRINT_NOT_OPEN, err)

    def test_it_never_prints_a_card_body_or_a_title_and_never_writes(self):
        self.opened()
        self.put_card("c02", "b", priority="20", estimate="5", title="T" + SECRET, body=["## Description", SECRET, "", "## Acceptance criteria", "- [ ] ok"],
                      status="To Do", sprint="s1")
        before = self.snap()
        code, out, err = self.nx()
        self.assertNotIn(SECRET, out + err)
        self.assertNotIn("| ", out)
        self.assertEqual(self.snap(), before)

    def test_next_through_the_real_process_writes_nothing(self):
        self.opened()
        before = self.snap()
        code, out, err = self.scli("next")
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn("Tarjeta: c02", out)
        self.assertEqual(self.snap(), before)


# ---------------------------------------------------------------------------------------------------------------
# A15: gramatica de move y next
# ---------------------------------------------------------------------------------------------------------------

class A15MoveNextGrammar(Base):
    def test_the_valid_forms_parse(self):
        parser = sl_cli.build_parser()
        base = ["--target", "C:" + chr(92) + "x", "--cwd", "C:" + chr(92) + "y"]
        for form, expected in ((["sprint", "next"], ("next", None, None, None)),
                               (["sprint", "move", "c07", "doing"], ("move", "c07", "doing", None)),
                               (["sprint", "move", "c07", "done"], ("move", "c07", "done", None)),
                               (["sprint", "move", "c07", "todo"], ("move", "c07", "todo", None)),
                               (["sprint", "move", "c07", "doing", "--show-paths"], ("move", "c07", "doing", None)),
                               (["sprint", "next", "--show-paths"], ("next", None, None, None))):
            with self.subTest(form=form):
                parsed = parser.parse_args(base + form)
                self.assertEqual((parsed.mode, parsed.first, parsed.second, parsed.confirm), expected)
                self.assertIsNone(sl_cli._sprint_form_problem(parsed.mode, parsed.first, parsed.second, parsed.confirm))

    def test_every_invalid_form_is_exit_2_without_reading_and_without_echo(self):
        self.opened()
        before = self.snap()
        forms = (["move"], ["move", "c01"], ["move", "c01", "x"], ["move", "c01", "DOING"], ["move", "c01", "backlog"],
                 ["move", "c01", "cancelled"], ["move", "c00", "doing"], ["move", "C01", "doing"], ["move", "c01", "doing", "x"],
                 ["move", "doing", "c01"], ["move", "c01", "doing", "--confirm", ZERO], ["move", "c01", "-"], ["move", "-", "doing"],
                 ["move", "../c01", "doing"], ["move", "c01", "doing;x"], ["next", "c01"], ["next", "x"], ["next", "--confirm", ZERO],
                 ["next", "--global"], ["next", "--inherit"], ["NEXT"], ["move", "c01", "doing", "--target", self.target],
                 ["move", "c01", "doing", "--cwd", self.proj], ["move", "c01", "doing" + SECRET])
        for form in forms:
            for cwd in ("proj", os.path.join(self.tmp, "no-existe-" + SECRET)):
                with self.subTest(form=form, cwd=os.path.basename(cwd)):
                    code, out, err = self.scli(*form, cwd=cwd)
                    self.assertEqual((code, out), (2, ""), err)
                    self.assertNotIn("Alcance", out + err)
                    self.assertNotIn(SECRET, err)
        self.assertEqual(self.snap(), before)

    def test_the_form_problem_function(self):
        f = sl_cli._sprint_form_problem
        self.assertIsNone(f("move", "c01", "doing", None))
        self.assertIsNone(f("next", None, None, None))
        for args in (("move", "c01", "x", None), ("move", "c01", None, None), ("move", None, "doing", None), ("move", "c01", "doing", ZERO),
                     ("next", "c01", None, None), ("next", None, "x", None), ("next", None, None, ZERO), ("move", "x", "doing", None),
                     ("move", "c01", "Doing", None)):
            with self.subTest(args=args):
                self.assertEqual(f(*args), "usage")

    def test_the_launcher_accepts_the_forms_and_they_fit(self):
        forms = (["sprint", "next"], ["sprint", "move", "c07", "doing"], ["sprint", "move", "c07", "done"],
                 ["sprint", "move", "c07", "todo"], ["sprint", "move", "c07", "doing", "--show-paths"], ["sprint", "next", "--show-paths"])
        for args in forms:
            with self.subTest(args=args):
                self.assertTrue(tl.L.args_valid(list(args)))
                self.assertLessEqual(len(args), tl.L.MAX_ARGS)
        for args in (["sprint", "move", "c07", "doing", "--show-paths", "--show-paths"], ["sprint", "move", "c07", "doing", "x", "y"],
                     ["sprint", "move", "C07", "doing"]):
            with self.subTest(bad=args):
                self.assertFalse(tl.L.args_valid(list(args)))

    def test_move_and_next_are_in_the_closed_list_of_modes_and_confirm_is_not_in_the_usage(self):
        self.assertIn("move", sl_cli.SPRINT_MODES)
        self.assertIn("next", sl_cli.SPRINT_MODES)
        sub = sl_cli.build_parser()._subparsers._group_actions[0].choices["sprint"]
        self.assertNotIn("--confirm", sub.format_help())

    def test_the_exit_codes_stay_in_the_known_set(self):
        tree = ast.parse(tc.source_text())
        seen = 0
        for fn in tree.body:
            if isinstance(fn, ast.FunctionDef) and fn.name in ("_sprint_move_plan", "_sprint_next", "_sprint_budget_used", "_sprint_cap_expired", "_sprint_pick"):
                seen += 1
                for node in ast.walk(fn):
                    if isinstance(node, ast.Return) and isinstance(node.value, ast.Constant) and type(node.value.value) is int:
                        self.assertIn(node.value.value, (0, 1), fn.name)
        self.assertEqual(seen, 5)


# ---------------------------------------------------------------------------------------------------------------
# control de mutacion de comportamiento de move y next
# ---------------------------------------------------------------------------------------------------------------

class MoveNextMutants(Base):
    """La prueba de comportamiento falla contra cada mutante (el modulo real no da ningun problema)."""

    def scenario(self, module):
        problems = []

        def mv(key, to, now):
            return self.sin_process(module, ["move", key, to], None, now)

        def nx(now=T1):
            return self.sin_process(module, ["next"], None, now)
        # el presupuesto: lo medido IGUAL al presupuesto ya esta agotado
        self.opened()
        self.mv("c01", "doing", T1)
        self.mv("c01", "done", T2)
        self.measure("c01", input_tokens=2000000)
        if mv("c02", "doing", T3)[0] == 0:
            problems.append("budget-equal-allowed")
        # la medida acumulada de una tarjeta no cuenta: solo lo medido en el sprint
        self.opened()
        state = self.read_state()
        state["cards"]["c03"]["measure"] = {name: 0 for name in sp.MEASURE_KEYS}
        state["cards"]["c03"]["measure"]["input_tokens"] = 5000000
        self.put_state(state)
        self.sync_mirrors()
        if mv("c01", "doing", T1)[0] != 0:
            problems.append("other-sprint-counted")
        # el tope: el instante igual al limite ya vencio
        self.opened(days=2)
        if mv("c01", "doing", plus(T0, days=2))[0] == 0:
            problems.append("cap-equal-allowed")
        if mv("c01", "doing", plus(T0, days=2, seconds=-1))[0] != 0:
            problems.append("cap-early-refused")
        # next se niega sin rama de integracion
        self.opened(branch=None)
        if nx()[0] != 1:
            problems.append("next-without-branch")
        # next no ofrece una tarjeta con la dependencia sin terminar
        self.opened(deps="c01")
        if "Tarjeta: c01" not in nx()[1].splitlines():
            problems.append("dependency-not-checked")
        return problems

    def test_the_real_module_has_no_problem_and_each_mutant_has_one(self):
        self.assertEqual(self.scenario(sl_cli), [])
        mutants = {
            "budget-equal": ('_sprint_budget_used(state, live) >= live["budget_tokens"]', '_sprint_budget_used(state, live) > live["budget_tokens"]'),
            "cap-equal": ("return datetime.datetime.strptime(now, fmt) >= deadline", "return datetime.datetime.strptime(now, fmt) > deadline"),
            "cards-cumulative": ('return live["measured_tokens"] or 0',
                                 'return sum(sum(i["measure"][n] for n in SPRINT_TOKEN_FIELDS) for i in state["cards"].values() if i["measure"] is not None)'),
            "next-without-branch": ('    if state["config"]["integration_branch"] is None:\n        _say("Rama de integracion: " + MSG_SPRINT_UNSET)',
                                    '    if False:\n        _say("Rama de integracion: " + MSG_SPRINT_UNSET)'),
            "no-dependency-filter": ('if all(dep in an["entries"] and an["entries"][dep]["state"] == "done" for dep in an["valid"][key]["dependencies"]):',
                                     "if True:"),
        }
        for name, (old, new) in mutants.items():
            with self.subTest(mutant=name):
                variant = tc.load_variant(old, new)
                self.assertNotEqual(self.scenario(variant), [], name)


# ---------------------------------------------------------------------------------------------------------------
# garantias estaticas y de comportamiento
# ---------------------------------------------------------------------------------------------------------------

class C18SprintPick(unittest.TestCase):
    """E3 (c18): la seleccion de la tarjeta de `sprint next`, directa sobre datos sinteticos."""

    @staticmethod
    def an(entries, valid, blocked=()):
        return {"entries": entries, "valid": valid, "blocked": set(blocked), "cancel_blocked": set()}

    @staticmethod
    def ent(state, sprint=1):
        return {"state": state, "sprint": sprint}

    @staticmethod
    def card(priority, deps=()):
        return {"priority": priority, "dependencies": tuple(deps)}

    def test_none_ready(self):
        self.assertEqual(sl_cli._sprint_pick({"n": 1}, self.an({}, {})), (None, None))
        an = self.an({"c01": self.ent("done")}, {"c01": self.card(10)})
        self.assertEqual(sl_cli._sprint_pick({"n": 1}, an), (None, None))

    def test_a_doing_card_wins_over_ready_ones(self):
        an = self.an({"c02": self.ent("doing"), "c03": self.ent("doing"), "c01": self.ent("todo")},
                     {"c01": self.card(1), "c02": self.card(9), "c03": self.card(9)})
        self.assertEqual(sl_cli._sprint_pick({"n": 1}, an), ("c02", "En curso"))

    def test_todo_by_priority_then_key(self):
        an = self.an({"c03": self.ent("todo"), "c01": self.ent("todo"), "c02": self.ent("todo")},
                     {"c01": self.card(20), "c02": self.card(10), "c03": self.card(10)})
        self.assertEqual(sl_cli._sprint_pick({"n": 1}, an), ("c02", "Tarjeta"))

    def test_unfinished_dependency_blocked_and_other_sprint_are_skipped(self):
        an = self.an({"c01": self.ent("todo"), "c02": self.ent("todo"), "c03": self.ent("backlog"), "c04": self.ent("todo", 2),
                      "c05": self.ent("doing", 1)},
                     {"c01": self.card(1, ["c02"]), "c02": self.card(5), "c03": self.card(2), "c04": self.card(0)}, blocked=["c02"])
        an["entries"]["c05"]["state"] = "todo"
        an["valid"]["c05"] = self.card(3, ["c09"])
        self.assertEqual(sl_cli._sprint_pick({"n": 1}, an), (None, None))
        an["entries"]["c03"]["state"] = "todo"
        self.assertEqual(sl_cli._sprint_pick({"n": 1}, an), ("c03", "Tarjeta"))

    def test_a_todo_card_that_is_not_valid_is_skipped(self):
        an = self.an({"c01": self.ent("todo"), "c02": self.ent("todo")}, {"c02": self.card(9)})
        self.assertEqual(sl_cli._sprint_pick({"n": 1}, an), ("c02", "Tarjeta"))
        an = self.an({"c01": self.ent("todo")}, {})
        self.assertEqual(sl_cli._sprint_pick({"n": 1}, an), (None, None))

    def test_a_doing_card_with_a_broken_file_is_still_returned(self):
        # en entries pero no en valid: el lector de T5 necesita la clave aunque el archivo de la tarjeta este roto
        an = self.an({"c01": self.ent("doing"), "c02": self.ent("todo")}, {"c02": self.card(1)})
        self.assertEqual(sl_cli._sprint_pick({"n": 1}, an), ("c01", "En curso"))

    def test_a_done_dependency_lets_the_card_through(self):
        an = self.an({"c01": self.ent("done"), "c02": self.ent("todo")}, {"c01": self.card(1), "c02": self.card(1, ["c01"])})
        self.assertEqual(sl_cli._sprint_pick({"n": 1}, an), ("c02", "Tarjeta"))


class StaticAndWiring(Base):
    def test_all_state_goes_through_next_state_with_move(self):
        text = tc.source_text()
        body = text.split("def _sprint_move_plan(")[1].split("\ndef ")[0]
        self.assertIn('sl_product.next_state(', body)
        self.assertIn('"move"', body)
        self.assertIn("budget_exhausted=", body)
        self.assertIn("cap_expired=", body)
        self.assertIn("now=", body)
        self.assertEqual(ts.process_or_git_problems(text), [])
        self.assertEqual(ts.sprint_problems(text), [])

    def test_move_uses_the_one_step_writer_and_next_never_writes(self):
        text = tc.source_text()
        cmd = text.split("def cmd_sprint(")[1].split("\nCOMMANDS = ")[0]
        self.assertIn("_sprint_one_step(root, _sprint_move_plan(", cmd)
        nxt = text.split("def _sprint_next(")[1].split("\ndef ")[0]
        pick = text.split("def _sprint_pick(")[1].split("\ndef ")[0]
        for forbidden in ("_sprint_write", "_sprint_commit", "write_area_file", "next_state"):
            self.assertNotIn(forbidden, nxt)
            self.assertNotIn(forbidden, pick)

    def test_the_new_functions_are_listed_for_the_static_verifier(self):
        for name in ("_sprint_move_plan", "_sprint_next", "_sprint_pick", "_sprint_budget_used", "_sprint_cap_expired"):
            self.assertIn(name, ts.SPRINT_FUNCS)

    def test_the_moved_card_mirror_is_the_card_state(self):
        self.opened()
        for to, status in (("doing", "In Progress"), ("done", "Done"), ("todo", "To Do")):
            self.assertEqual(self.mv("c01", to, plus(T1, hours={"doing": 0, "done": 1, "todo": 2}[to]))[0], 0)
            self.assertEqual(self.card_lines("c01", "a")[9], "status: " + status)
            self.assertEqual(sp.STATUS_OF_STATE[self.read_state()["cards"]["c01"]["state"]], status)
            self.assertEqual(self.problems(self.board()), [])


if __name__ == "__main__":
    unittest.main()
