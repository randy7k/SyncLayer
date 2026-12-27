"""Pruebas de `sl_cli sprint`, planificacion (Fase 13A, T5; solo biblioteca estandar).

Casos A11 y la gramatica A15 de `sprint` del plan docs/plans/2026-12-10-fase13-prd-y-flujo-del-producto.md (3.6, 3.9, 3.12 y 3.15):
`sprint` (estado, solo lectura, con prefijo y cierre), `sprint add CLAVE`, `sprint drop CLAVE`, `sprint set budget N`, `sprint set days N|-`,
`sprint set branch NOMBRE` (un paso) y `sprint start` (dos pasos con huella de dominio `sprint-start`; se niega sin presupuesto; `cap_days`
sin fijar dice "sin tope"; como mucho un sprint sin cerrar). Tambien el alta de `sprint` en el lanzador (de punta a punta con un puntero
sintetico y un HOME senuelo) y los verificadores estaticos con mutantes ejecutados y el hook de eventos del interprete.
Cada prueba usa carpetas temporales con HOME y USERPROFILE temporales y nunca toca ~/.claude ni este repositorio como proyecto.
El archivo es ASCII y no lleva ningun nombre de agente como literal (esta en PARAMETRIZED de tests/test_rename.py).
"""

import ast
import contextlib
import datetime
import io
import json
import os
import re
import shutil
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
import sl_product as sp  # noqa: E402
import test_sl_backlog as tb  # noqa: E402
import test_sl_cli as tc  # noqa: E402
import test_sl_launcher as tl  # noqa: E402
import test_sl_prd as tp  # noqa: E402

SCRIPT = tc.SCRIPT
SECRET = "SECRETVALUE"
TOKEN_RE = tb.TOKEN_RE
ZERO = tb.ZERO
PREFIX = tb.PREFIX
NOW = "2026-12-11T10:00:00Z"
entry = tb.entry
canon_sha = tb.canon_sha


class Base(tb.Base):
    """Como la base de `backlog`, con la ejecucion de `sprint`."""

    # -- ejecucion --
    def scli(self, *args, cwd="proj"):
        full = ["--target", self.target]
        value = self.proj if cwd == "proj" else cwd
        if value is not None:
            full += ["--cwd", value]
        return tc.run(full + ["sprint"] + list(args), cwd=self.work, home=self.home)

    def stoken(self, *args):
        code, out, err = self.scli(*args)
        self.assertEqual((code, err), (0, ""), out)
        found = TOKEN_RE.findall(out)
        self.assertEqual(len(found), 1, out)
        return found[0]

    def saudit(self, args):
        wrapper = os.path.join(self.tmp, "audit_wrapper.py")
        tc.write(wrapper, tc.AUDIT_WRAPPER)
        env = dict(os.environ)
        env["HOME"] = self.home
        env["USERPROFILE"] = self.home
        full = ["--target", self.target, "--cwd", self.proj, "sprint"] + list(args)
        proc = subprocess.run([sys.executable, "-I", "-B", wrapper, SCRIPT] + full, cwd=self.work, env=env,
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120)
        lines = proc.stderr.decode("utf-8").splitlines()
        marks = [l for l in lines if l.startswith(tc.AUDIT_MARK)]
        self.assertEqual(len(marks), 1, lines)
        return proc.returncode, proc.stdout.decode("utf-8"), json.loads(marks[0][len(tc.AUDIT_MARK):])

    def sin_process(self, module, args, proj=None, now=NOW):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), mock.patch.object(module, "_utc_now", lambda: now):
            code = module.main(["--target", self.target, "--cwd", proj or self.proj, "sprint"] + list(args))
        return code, out.getvalue(), err.getvalue()

    def three(self, **over):
        """Tres tarjetas admitidas (c01 vale 3 puntos, c02 vale 5 y c03 vale 2), sin sprint."""
        self.project({"c01": entry("a"), "c02": entry("b"), "c03": entry("c")},
                     cards=[("c01", "a", {"priority": "30"}), ("c02", "b", {"estimate": "5", "priority": "20"}),
                            ("c03", "c", {"estimate": "2", "priority": "10", "title": "Tercera"})])

    def edit_card(self, key, slug, old, new):
        """Cambia un texto de una tarjeta (se lee ANTES de abrirla para escribir)."""
        text = self.read_card(key, slug)
        self.assertIn(old, text)
        with open(self.card_path(key, slug), "wb") as f:
            f.write(text.replace(old, new).encode("utf-8"))

    def card_lines(self, key, slug):
        return self.read_card(key, slug).split("\n")

    def status_lines(self):
        code, out, err = self.scli()
        self.assertEqual((code, err), (0, ""), out)
        return out.splitlines()

    def open_sprint(self):
        """c01 y c02 en un sprint abierto (presupuesto fijado, rama de integracion `main`)."""
        self.three()
        self.assertEqual(self.scli("add", "c01")[0], 0)
        self.assertEqual(self.scli("add", "c02")[0], 0)
        self.assertEqual(self.scli("set", "budget", "2000000")[0], 0)
        self.assertEqual(self.scli("set", "branch", "main")[0], 0)
        token = self.stoken("start")
        code, out, err = self.scli("start", "--confirm", token)
        self.assertEqual((code, err), (0, ""), out)

    def sprint0(self):
        return self.read_state()["sprints"][0]


# ---------------------------------------------------------------------------------------------------------------
# A11: add y drop
# ---------------------------------------------------------------------------------------------------------------

class A11AddAndDrop(Base):
    def test_add_creates_the_planning_sprint_and_mirrors_the_card(self):
        self.three()
        original = self.card_lines("c01", "a")
        code, out, err = self.scli("add", "c01")
        self.assertEqual((code, err), (0, ""), out)
        state = self.read_state()
        self.assertEqual(sp.validate_state(state), [])
        self.assertEqual(state["cards"]["c01"]["state"], "todo")
        self.assertEqual(state["cards"]["c01"]["sprint"], 1)
        self.assertEqual(state["cards"]["c02"]["state"], "backlog")
        item = state["sprints"][0]
        self.assertEqual((item["n"], item["state"], item["committed"], item["added"], item["dropped"]), (1, "planning", ["c01"], [], []))
        new = self.card_lines("c01", "a")
        self.assertEqual(len(new), len(original))
        diff = [i for i, (a, b) in enumerate(zip(original, new)) if a != b]
        self.assertEqual(diff, [8, 9])
        self.assertEqual((new[8], new[9], new[10]), ("sprint: s1", "status: To Do", "branch: -"))
        self.assertIn("Anadida: c01 a al sprint s1 (en planificacion)", out)
        self.assertIn("Guardado: docs/product/product.json", out)
        self.assertIn("Guardado: docs/product/cards/c01-a.md", out)
        self.assertEqual(self.problems(self.board()), [])

    def test_a_second_add_joins_the_same_sprint(self):
        self.three()
        self.scli("add", "c01")
        self.scli("add", "c03")
        state = self.read_state()
        self.assertEqual(len(state["sprints"]), 1)
        self.assertEqual(state["sprints"][0]["committed"], ["c01", "c03"])
        self.assertEqual((state["cards"]["c03"]["state"], state["cards"]["c03"]["sprint"]), ("todo", 1))

    def test_add_refuses_what_is_not_in_backlog_or_not_admitted_and_writes_nothing(self):
        self.three()
        self.project({"c01": entry("a"), "c02": entry("b", state="cancelled")},
                     cards=[("c01", "a", {}), ("c02", "b", {"status": "Cancelled"}), ("c03", "c", {})])
        self.scli("add", "c01")
        before = self.snap()
        for key, message in (("c01", sp.MESSAGES["bad_transition"]), ("c02", sp.MESSAGES["bad_transition"]),
                             ("c03", sl_cli.MSG_SPRINT_UNKNOWN % "c03"), ("c77", sl_cli.MSG_SPRINT_UNKNOWN % "c77")):
            with self.subTest(key=key):
                code, out, err = self.scli("add", key)
                self.assertEqual(code, 1, out)
                self.assertIn(message, err)
        self.assertEqual(self.snap(), before)

    def test_a_card_with_a_problem_is_blocked_and_the_others_are_not(self):
        self.three()
        self.edit_card("c01", "a", "status: Backlog", "status: Done")
        before = self.snap()
        code, out, err = self.scli("add", "c01")
        self.assertEqual(code, 1, out)
        self.assertIn(sl_cli.MSG_SPRINT_BLOCKED % "c01", err)
        self.assertIn("Problema: c01: espejo distinto de product.json (status)", out)
        self.assertEqual(self.snap(), before)
        self.assertEqual(self.scli("add", "c02")[0], 0)

    def test_an_invalid_card_file_blocks_it_without_echo(self):
        self.three()
        self.put_card("c01", "a", estimate="4", title="T" + SECRET)
        code, out, err = self.scli("add", "c01")
        self.assertEqual(code, 1)
        self.assertNotIn(SECRET, out + err)
        self.assertIn("Problema: c01: tarjeta no valida", out)

    def test_add_to_an_open_sprint_is_noted_as_added_with_its_points(self):
        self.open_sprint()
        code, out, err = self.scli("add", "c03")
        self.assertEqual((code, err), (0, ""), out)
        state = self.read_state()
        item = state["sprints"][0]
        self.assertEqual((item["committed"], item["added"], item["state"]), (["c01", "c02"], ["c03"], "open"))
        self.assertEqual(item["points_committed"], 8)
        self.assertEqual((state["cards"]["c03"]["state"], state["cards"]["c03"]["points"]), ("todo", 2))
        self.assertIn("abierto: queda anotada como agregada", out)
        self.assertEqual(self.problems(self.board()), [])

    def test_drop_in_planning_removes_it_from_the_commitment(self):
        self.three()
        self.scli("add", "c01")
        self.scli("add", "c02")
        code, out, err = self.scli("drop", "c01")
        self.assertEqual((code, err), (0, ""), out)
        state = self.read_state()
        self.assertEqual(state["sprints"][0]["committed"], ["c02"])
        self.assertEqual(state["sprints"][0]["dropped"], [])
        self.assertEqual((state["cards"]["c01"]["state"], state["cards"]["c01"]["sprint"]), ("backlog", None))
        self.assertEqual(self.card_lines("c01", "a")[8:11], ["sprint: -", "status: Backlog", "branch: -"])
        self.assertIn("Quitada: c01 a del sprint s1: vuelve a backlog", out)
        self.assertEqual(self.problems(self.board()), [])

    def test_drop_in_an_open_sprint_is_noted_as_dropped(self):
        self.open_sprint()
        code, out, err = self.scli("drop", "c02")
        self.assertEqual((code, err), (0, ""), out)
        item = self.read_state()["sprints"][0]
        self.assertEqual((item["committed"], item["dropped"]), (["c01", "c02"], ["c02"]))
        self.assertEqual(self.read_state()["cards"]["c02"]["state"], "backlog")
        self.assertIn("queda anotada como quitada", out)
        self.assertEqual(self.problems(self.board()), [])

    def test_drop_only_refuses_file_and_divergence_problems_while_add_and_start_refuse_any(self):
        # un requisito que ya no esta en el PRD (problema `check`): drop funciona; add y start se niegan
        self.three()
        self.scli("add", "c01")
        self.scli("set", "budget", "100")
        self.edit_card("c01", "a", "requirement: FR-01", "requirement: FR-99")
        self.edit_card("c02", "b", "requirement: FR-01", "requirement: FR-99")
        self.assertIn("Problema: c01: el requisito no existe en el PRD", self.board())
        code, out, err = self.scli("add", "c02")
        self.assertEqual(code, 1, out)
        self.assertIn(sl_cli.MSG_SPRINT_BLOCKED % "c02", err)
        code, out, err = self.scli("start")
        self.assertEqual(code, 1, out)
        self.assertIn(sl_cli.MSG_SPRINT_START_BLOCKED, err)
        self.assertEqual(TOKEN_RE.findall(out), [])
        code, out, err = self.scli("drop", "c01")
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn("Problema: c01: el requisito no existe en el PRD", self.board())
        self.assertEqual(self.read_state()["cards"]["c01"]["state"], "backlog")
        # una divergencia de espejo si bloquea el drop
        self.scli("add", "c03")
        self.edit_card("c03", "c", "status: To Do", "status: Done")
        before = self.snap()
        code, out, err = self.scli("drop", "c03")
        self.assertEqual(code, 1, out)
        self.assertIn(sl_cli.MSG_SPRINT_BLOCKED % "c03", err)
        self.assertEqual(self.snap(), before)

    def test_a_card_changed_while_reading_has_its_own_one_step_message(self):
        self.three()
        real = sp.read_area_file
        path = self.card_path("c01", "a")
        calls = []

        def edited(root, rel):
            got = real(root, rel)
            if rel.startswith("cards/") and not calls:
                calls.append(1)
                with open(path, "ab") as f:
                    f.write(b"- [ ] one more\n")
            return got
        with mock.patch.object(sp, "read_area_file", edited):
            code, out, err = self.sin_process(sl_cli, ["add", "c01"])
        self.assertEqual(code, 1, out)
        self.assertIn(sl_cli.MSG_SPRINT_CARD_CHANGED, err)
        self.assertNotIn("el plan cambio", err)
        self.assertNotIn("c01", sl_cli.MSG_SPRINT_CARD_CHANGED)

    def test_the_saved_note_is_the_backlog_one(self):
        self.assertIs(sl_cli.MSG_SPRINT_SAVED_NOTE, sl_cli.MSG_BACKLOG_SAVED_NOTE)

    def test_drop_refuses_a_card_that_is_not_to_do(self):
        self.three()
        before = self.snap()
        for key in ("c01", "c77"):
            code, out, err = self.scli("drop", key)
            self.assertEqual(code, 1, out)
        self.assertEqual(self.snap(), before)

    def test_without_a_product_state_add_drop_and_set_refuse(self):
        self.put_card("c01", "a")
        before = self.snap()
        for args in (["add", "c01"], ["drop", "c01"], ["set", "budget", "10"], ["set", "days", "3"], ["set", "branch", "main"], ["start"]):
            with self.subTest(args=args):
                code, out, err = self.scli(*args)
                self.assertEqual(code, 1, out)
                self.assertIn(sl_cli.MSG_SPRINT_NO_STATE, err)
        self.assertEqual(self.snap(), before)

    def test_the_card_is_reread_and_a_change_after_the_read_is_not_overwritten(self):
        self.three()
        real = sp.read_area_file
        path = self.card_path("c01", "a")
        calls = []

        def edited(root, rel):
            got = real(root, rel)
            if rel.startswith("cards/") and not calls:
                calls.append(1)
                with open(path, "ab") as f:
                    f.write(b"- [ ] one more\n")
            return got
        before_state = self.file_bytes(self.state_path)
        with mock.patch.object(sp, "read_area_file", edited):
            code, out, err = self.sin_process(sl_cli, ["add", "c01"])
        self.assertEqual(code, 1, out)
        self.assertEqual(self.file_bytes(self.state_path), before_state)

    def test_the_mirror_failing_after_the_state_says_so(self):
        self.three()
        real = sp.write_area_file
        calls = []

        def failing(root, rel, text, etag, **kw):
            calls.append(rel)
            if len(calls) == 2:
                raise sp.ProductError("io_changed")
            return real(root, rel, text, etag, **kw)
        with mock.patch.object(sp, "write_area_file", failing):
            code, out, err = self.sin_process(sl_cli, ["add", "c01"])
        self.assertEqual(code, 1)
        self.assertEqual(calls, ["product.json", "cards/c01-a.md"])
        self.assertIn(sl_cli.MSG_SPRINT_HALF, err)
        self.assertEqual(self.read_state()["cards"]["c01"]["state"], "todo")
        self.assertIn("Problema: c01: espejo distinto de product.json (status)", self.board())

    def test_the_state_failing_first_writes_nothing_and_has_no_half_message(self):
        self.three()
        with mock.patch.object(sp, "write_area_file", side_effect=sp.ProductError("io_changed")):
            code, out, err = self.sin_process(sl_cli, ["add", "c01"])
        self.assertEqual(code, 1)
        self.assertNotIn(sl_cli.MSG_SPRINT_HALF, err)

    def test_the_events_of_an_add_are_two_temporaries_and_two_publications_in_order(self):
        self.three()
        code, out, events = self.saudit(["add", "c01"])
        self.assertEqual(code, 0, out)
        events, native = tc.split_native(events)
        self.assertEqual([e[0] for e in events], ["open", "os.rename", "open", "os.rename"], events)
        self.assertEqual(native, [])
        self.assertEqual(os.path.basename(events[1][2]), "product.json")
        self.assertEqual(os.path.basename(events[3][2]), "c01-a.md")
        for event in events:
            for path in event[1:]:
                self.assertIn(self.norm(os.path.dirname(path)), (self.norm(self.area), self.norm(self.cards_dir)), events)

    def test_nothing_of_a_body_or_a_title_is_printed_outside_the_prefixed_lines(self):
        self.project({"c01": entry("a")}, cards=[("c01", "a", {"title": "T " + SECRET,
                                                                  "body": ["## Description", "D " + SECRET, "", "## Acceptance criteria",
                                                                           "- [ ] C " + SECRET]})])
        code, out, err = self.scli("add", "c01")
        self.assertEqual(code, 0, err)
        self.assertNotIn(SECRET, out + err)


# ---------------------------------------------------------------------------------------------------------------
# A11: set
# ---------------------------------------------------------------------------------------------------------------

class A11Set(Base):
    def test_set_budget_and_days_and_branch_are_written_to_the_config(self):
        self.three()
        for args, key, value in ((["budget", "2000000"], "budget_tokens", 2000000), (["days", "14"], "cap_days", 14),
                                 (["branch", "release/next"], "integration_branch", "release/next")):
            code, out, err = self.scli("set", *args)
            self.assertEqual((code, err), (0, ""), out)
            self.assertEqual(self.read_state()["config"][key], value)
            self.assertIn("Cambiado: ", out)
            self.assertEqual([l for l in out.splitlines() if l.startswith("Guardado")], ["Guardado: docs/product/product.json"])
        self.assertEqual(self.problems(self.board()), [])

    def test_set_days_dash_removes_the_cap_and_the_status_says_no_cap(self):
        self.three()
        self.assertEqual(self.scli("set", "days", "10")[0], 0)
        self.assertIn("Tope de dias: 10", self.status_lines())
        code, out, err = self.scli("set", "days", "-")
        self.assertEqual((code, err), (0, ""), out)
        self.assertIsNone(self.read_state()["config"]["cap_days"])
        self.assertIn("Tope de dias: sin tope", self.status_lines())
        self.assertIn("Cambiado: tope de dias = sin tope", out)

    def test_set_with_a_live_sprint_changes_it_too(self):
        self.three()
        self.scli("add", "c01")
        self.scli("set", "budget", "500")
        self.scli("set", "days", "7")
        item = self.sprint0()
        self.assertEqual((item["budget_tokens"], item["cap_days"]), (500, 7))
        code, out, err = self.scli("set", "budget", "900")
        self.assertIn("Tambien en el sprint s1 (en planificacion)", out)
        self.assertEqual(self.sprint0()["budget_tokens"], 900)

    def test_setting_the_same_value_says_so_and_writes_nothing(self):
        self.three()
        self.scli("set", "budget", "100")
        before = self.snap()
        code, out, err = self.scli("set", "budget", "100")
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn(sl_cli.MSG_SPRINT_SAME, out)
        self.assertEqual(self.snap(), before)
        code, out, err = self.scli("set", "days", "-")
        self.assertEqual(code, 0)
        self.assertIn(sl_cli.MSG_SPRINT_SAME, out)
        self.assertEqual(self.snap(), before)

    def test_bad_values_are_usage_errors_before_reading_anything(self):
        self.three()
        before = self.snap()
        bad = (["budget", "0"], ["budget", "05"], ["budget", "-5"], ["budget", "abc"], ["budget", "1000000000001"], ["budget", "1" * 14],
               ["budget", "-"], ["days", "0"], ["days", "3651"], ["days", "07"], ["days", "x"], ["days", "--"],
               ["branch", "-"], ["branch", "head"], ["branch", "card/x"], ["branch", "card"], ["branch", "stash"], ["branch", "auto_merge"],
               ["branch", "orig_head"], ["branch", "feat/con"], ["branch", "a" * 40], ["branch", "a" * 65], ["branch", "Main"],
               ["branch", "a..b"], ["branch", "a b"], ["branch", "-a"], ["branch", "a//b"], ["branch", "feat/"], ["branch", "0" * 64],
               ["budget"], ["days"], ["branch"], ["bogus", "1"], [])
        for form in bad:
            for cwd in ("proj", os.path.join(self.tmp, "no-existe-" + SECRET)):
                with self.subTest(form=form, cwd=os.path.basename(cwd)):
                    code, out, err = self.scli("set", *form, cwd=cwd)
                    self.assertEqual((code, out), (2, ""), err)
                    self.assertNotIn(SECRET, err)
        self.assertEqual(self.snap(), before)

    def test_the_boundary_values_are_accepted(self):
        self.three()
        for args, key, value in ((["budget", "1"], "budget_tokens", 1), (["budget", "1000000000000"], "budget_tokens", 10 ** 12),
                                 (["days", "1"], "cap_days", 1), (["days", "3650"], "cap_days", 3650),
                                 (["branch", "g" * 39], "integration_branch", "g" * 39), (["branch", "console"], "integration_branch", "console")):
            with self.subTest(args=args):
                code, out, err = self.scli("set", *args)
                self.assertEqual((code, err), (0, ""), out)
                self.assertEqual(self.read_state()["config"][key], value)

    def test_ambiguous_branch_names_are_refused_with_exit_2_and_no_echo(self):
        self.three()
        before = self.snap()
        for bad in ("refs/heads", "origin/main", "heads", "tags", "upstream/x", "remotes/o", "deadbee", "1234567", "a" * 40):
            with self.subTest(bad=bad):
                code, out, err = self.scli("set", "branch", bad)
                self.assertEqual(code, 2, out)
                self.assertIn(sl_cli.MSG_SPRINT_BAD_BRANCH, err)
                self.assertNotIn(bad, err)
        self.assertEqual(self.snap(), before)
        for good in ("feat/refs", "123456", "heads1"):
            self.assertEqual(self.scli("set", "branch", good)[0], 0, good)

    def test_the_branch_value_is_only_ever_the_validated_one(self):
        self.three()
        self.scli("set", "branch", "main")
        self.assertEqual(self.read_state()["config"]["integration_branch"], "main")
        self.assertIn("Rama de integracion: main", self.status_lines())

    def test_set_writes_only_the_state_and_one_temporary(self):
        self.three()
        code, out, events = self.saudit(["set", "budget", "1000"])
        self.assertEqual(code, 0, out)
        events, native = tc.split_native(events)
        self.assertEqual([e[0] for e in events], ["open", "os.rename"], events)
        self.assertEqual(os.path.basename(events[1][2]), "product.json")


# ---------------------------------------------------------------------------------------------------------------
# A11: start
# ---------------------------------------------------------------------------------------------------------------

class A11Start(Base):
    def planned(self):
        self.three()
        self.scli("add", "c01")
        self.scli("add", "c02")

    def test_start_is_refused_without_a_budget_and_writes_nothing(self):
        self.planned()
        before = self.snap()
        for args in (["start"], ["start", "--confirm", ZERO]):
            code, out, err = self.scli(*args)
            self.assertEqual(code, 1, out)
            self.assertIn(sl_cli.MSG_SPRINT_NO_BUDGET, err)
            self.assertEqual(TOKEN_RE.findall(out), [])
        self.assertEqual(self.snap(), before)

    def test_start_is_refused_without_a_planning_sprint_and_without_cards(self):
        self.three()
        code, out, err = self.scli("start")
        self.assertEqual(code, 1)
        self.assertIn(sl_cli.MSG_SPRINT_NO_PLAN, err)
        self.scli("add", "c01")
        self.scli("drop", "c01")
        self.scli("set", "budget", "10")
        code, out, err = self.scli("start")
        self.assertEqual(code, 1)
        self.assertIn(sl_cli.MSG_SPRINT_NO_CARDS, err)

    def test_the_preview_shows_the_plan_the_no_cap_notice_and_the_token_and_writes_nothing(self):
        self.planned()
        self.scli("set", "budget", "1500000")
        before = self.snap()
        code, out, err = self.scli("start")
        self.assertEqual((code, err), (0, ""), out)
        lines = out.splitlines()
        self.assertIn("Se iniciaria el sprint s1 con 2 tarjetas (8 puntos)", lines)
        self.assertIn("Velocidad (ultimos sprints): sin datos medidos", lines)
        self.assertIn("Presupuesto de tokens: 1500000", lines)
        self.assertIn(sl_cli.MSG_SPRINT_NO_TOKEN_DATA, lines)
        self.assertIn("Tope de dias: sin tope", lines)
        self.assertIn("Rama de integracion: sin fijar", lines)
        self.assertIn(sl_cli.MSG_SPRINT_BRANCH_WARN, lines)
        self.assertIn("Se guardaria: docs/product/product.json (se actualizara)", lines)
        self.assertIn("Comprometida: c01 a puntos=3 prioridad=30", lines)
        self.assertIn("Comprometida: c02 b puntos=5 prioridad=20", lines)
        self.assertEqual(len(TOKEN_RE.findall(out)), 1)
        self.assertIn("pregunta de confirmacion de /sl-sprint start.", out)
        self.assertLess(lines.index("Se iniciaria el sprint s1 con 2 tarjetas (8 puntos)"),
                        [i for i, l in enumerate(lines) if l.startswith("Huella")][0])
        self.assertLess([i for i, l in enumerate(lines) if l.startswith("Huella")][0],
                        [i for i, l in enumerate(lines) if l.startswith("Comprometida")][0])
        self.assertEqual(self.snap(), before)

    def test_the_token_line_says_no_data_without_tokens_per_point_and_estimates_with_it(self):
        self.planned()
        self.scli("set", "budget", "100")
        self.assertIn(sl_cli.MSG_SPRINT_NO_TOKEN_DATA, self.scli("start")[1].splitlines())
        # T8: con tokens por punto medidos (mediana 667) la vista previa estima 8 puntos x 667 = 5336 y avisa si pasa el presupuesto
        with mock.patch.object(sp, "tokens_per_point", lambda state: 666.67):
            code, out, err = self.sin_process(sl_cli, ["start"])
        self.assertEqual(code, 0, err)
        lines = out.splitlines()
        self.assertIn(sl_cli.MSG_SPRINT_TOKENS_ESTIMATED % (5336, 8, 667), lines)
        self.assertIn(sl_cli.MSG_SPRINT_TOKENS_OVER % (5336, 100), lines)
        self.assertNotIn(sl_cli.MSG_SPRINT_NO_TOKEN_DATA, out)
        self.scli("set", "budget", "10000")
        with mock.patch.object(sp, "tokens_per_point", lambda state: 666.67):
            code, out, err = self.sin_process(sl_cli, ["start"])
        self.assertIn(sl_cli.MSG_SPRINT_TOKENS_ESTIMATED % (5336, 8, 667), out.splitlines())
        self.assertNotIn("superan el presupuesto", out)

    def test_the_preview_with_a_cap_and_a_branch_has_no_warning(self):
        self.planned()
        for args in (["budget", "100"], ["days", "9"], ["branch", "main"]):
            self.scli("set", *args)
        code, out, err = self.scli("start")
        self.assertIn("Tope de dias: 9", out)
        self.assertIn("Rama de integracion: main", out)
        self.assertNotIn(sl_cli.MSG_SPRINT_BRANCH_WARN, out)
        self.assertNotIn("sin tope", out)

    def test_the_preview_has_no_events_at_all(self):
        self.planned()
        self.scli("set", "budget", "100")
        code, out, events = self.saudit(["start"])
        self.assertEqual((code, events), (0, []), out)

    def test_the_confirmation_opens_the_sprint_copies_points_and_budget_and_leaves_the_cards(self):
        self.planned()
        self.scli("set", "budget", "1500000")
        self.scli("set", "days", "12")
        cards_before = {n: self.file_bytes(os.path.join(self.cards_dir, n)) for n in os.listdir(self.cards_dir)}
        token = self.stoken("start")
        code, out, err = self.sin_process(sl_cli, ["start", "--confirm", token])
        self.assertEqual((code, err), (0, ""), out)
        state = self.read_state()
        self.assertEqual(sp.validate_state(state), [])
        item = state["sprints"][0]
        self.assertEqual((item["state"], item["started"], item["points_committed"], item["budget_tokens"], item["cap_days"]),
                         ("open", NOW, 8, 1500000, 12))
        self.assertEqual((state["cards"]["c01"]["points"], state["cards"]["c02"]["points"]), (3, 5))
        self.assertEqual({n: self.file_bytes(os.path.join(self.cards_dir, n)) for n in os.listdir(self.cards_dir)}, cards_before)
        self.assertEqual([l for l in out.splitlines() if l.startswith("Guardado")], ["Guardado: docs/product/product.json"])
        self.assertIn("Sprint s1 iniciado: 2 tarjetas, 8 puntos", out)
        self.assertEqual(self.problems(self.board()), [])

    def test_a_changed_estimate_after_the_commitment_does_not_change_the_points_committed(self):
        self.open_sprint()
        self.put_card("c01", "a", estimate="13")
        self.assertEqual(self.sprint0()["points_committed"], 8)
        self.assertEqual(self.read_state()["cards"]["c01"]["points"], 3)

    def test_only_one_sprint_can_be_unclosed(self):
        self.open_sprint()
        before = self.snap()
        code, out, err = self.scli("start")
        self.assertEqual(code, 1)
        self.assertIn(sl_cli.MSG_SPRINT_ALREADY_OPEN % 1, err)
        self.assertEqual(self.snap(), before)
        code, out, err = self.scli("add", "c03")
        self.assertEqual(code, 0)
        self.assertEqual(len(self.read_state()["sprints"]), 1)

    def test_a_rejected_or_foreign_token_writes_nothing(self):
        self.planned()
        self.scli("set", "budget", "100")
        proj = self.proj
        info = sl_cli._prd_load(proj)
        digest = sl_cli._cards_digest(sl_cli._backlog_load(proj)["recs"])
        before = self.snap()
        tokens = [("zero", ZERO)]
        for domain in ("plan", "plan-project", "clear", "inherit", "prd", "admit", "cancel", "sprint-close", "sprint"):
            tokens.append((domain, sl_cli._digest(domain, os.path.normcase(proj), info["sha"], info["state_etag"], digest)[:12]))
        for name, token in tokens:
            with self.subTest(token=name):
                code, out, err = self.scli("start", "--confirm", token)
                self.assertEqual(code, 1, out)
                self.assertIn(sl_cli.MSG_SPRINT_CHANGED % "start", err)
        self.assertEqual(self.snap(), before)

    def test_the_token_of_start_is_not_valid_for_another_project_state(self):
        self.planned()
        self.scli("set", "budget", "100")
        token = self.stoken("start")
        self.scli("set", "days", "5")
        before = self.snap()
        code, out, err = self.scli("start", "--confirm", token)
        self.assertEqual(code, 1)
        self.assertEqual(self.snap(), before)

    def test_a_card_edited_after_the_preview_invalidates_the_token(self):
        self.planned()
        self.scli("set", "budget", "100")
        token = self.stoken("start")
        with open(self.card_path("c03", "c"), "ab") as f:
            f.write(b"- [ ] one more\n")
        before = self.snap()
        code, out, err = self.scli("start", "--confirm", token)
        self.assertEqual(code, 1)
        self.assertEqual(self.snap(), before)

    def test_a_card_of_the_sprint_with_a_problem_stops_the_start(self):
        self.planned()
        self.scli("set", "budget", "100")
        self.edit_card("c01", "a", "status: To Do", "status: Done")
        before = self.snap()
        code, out, err = self.scli("start")
        self.assertEqual(code, 1)
        self.assertIn(sl_cli.MSG_SPRINT_START_BLOCKED, err)
        self.assertIn("Problema: c01: espejo distinto de product.json (status)", out)
        self.assertEqual(TOKEN_RE.findall(out), [])
        self.assertEqual(self.snap(), before)

    def test_a_dependency_outside_the_sprint_and_not_done_stops_the_start(self):
        self.project({"c01": entry("a"), "c02": entry("b")}, cards=[("c01", "a", {}), ("c02", "b", {"dependencies": "c01"})])
        self.scli("add", "c02")
        self.scli("set", "budget", "100")
        before = self.snap()
        code, out, err = self.scli("start")
        self.assertEqual(code, 1, out)
        self.assertIn(sp.MESSAGES["dependency_not_done"], err)
        self.assertEqual(self.snap(), before)
        self.scli("add", "c01")
        code, out, err = self.scli("start")
        self.assertEqual((code, err), (0, ""), out)

    def test_the_points_above_the_measured_velocity_are_warned_about(self):
        self.three()
        # un sprint cerrado con 3 puntos hechos, construido con las transiciones puras
        state = self.read_state()
        step = sp.next_state
        deps = {k: [] for k in state["cards"]}
        state = step(state, "add", key="c01", estimates={"c01": 3})
        state = step(state, "set_budget", value=1000)
        state = step(state, "set_branch", value="main")
        state = step(state, "start", now="2026-12-01T10:00:00Z", estimates={"c01": 3}, deps=deps)
        state = step(state, "move", key="c01", to="doing", now="2026-12-01T11:00:00Z", deps=deps, budget_exhausted=False, cap_expired=False)
        state = step(state, "move", key="c01", to="done", now="2026-12-01T12:00:00Z", deps=deps, budget_exhausted=False, cap_expired=False)
        state = step(state, "close", now="2026-12-02T10:00:00Z")
        self.put_state(state)
        self.sync_mirrors()
        self.assertEqual(self.scli("add", "c02")[0], 0)
        self.assertIn("Velocidad (ultimos sprints): 3.0 puntos", self.status_lines())
        code, out, err = self.scli("start")
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn(sl_cli.MSG_SPRINT_OVER % (5, "3.0"), out)
        self.assertIn("Velocidad (ultimos sprints): 3.0 puntos", out)
        self.assertEqual(self.read_state()["sprints"][1]["n"], 2)

    def test_the_only_events_are_the_state_temporary_and_its_publication(self):
        self.planned()
        self.scli("set", "budget", "100")
        token = TOKEN_RE.findall(self.saudit(["start"])[1])[0]
        code, out, events = self.saudit(["start", "--confirm", token])
        self.assertEqual(code, 0, out)
        events, native = tc.split_native(events)
        self.assertEqual([e[0] for e in events], ["open", "os.rename"], events)
        self.assertEqual(native, [])
        self.assertEqual(os.path.basename(events[1][2]), "product.json")
        self.assertEqual(self.norm(os.path.dirname(events[1][2])), self.norm(self.area))

    def test_a_rejected_confirmation_has_no_events_and_nothing_changes(self):
        self.planned()
        self.scli("set", "budget", "100")
        before = self.snap()
        code, out, events = self.saudit(["start", "--confirm", ZERO])
        self.assertEqual((code, events), (1, []), out)
        self.assertEqual(self.snap(), before)

    def test_start_always_compares_the_token_again_just_before_writing(self):
        self.planned()
        self.scli("set", "budget", "100")
        token = self.stoken("start")
        real = sl_cli._backlog_load
        calls = []

        def edited_before_the_second_read(root):
            calls.append(1)
            if len(calls) == 2:
                with open(self.card_path("c03", "c"), "ab") as f:
                    f.write(b"- [ ] extra\n")
            return real(root)
        before = self.file_bytes(self.state_path)
        with mock.patch.object(sl_cli, "_backlog_load", edited_before_the_second_read):
            code, out, err = self.sin_process(sl_cli, ["start", "--confirm", token])
        self.assertEqual((code, len(calls)), (1, 2))
        self.assertEqual(self.file_bytes(self.state_path), before)


# ---------------------------------------------------------------------------------------------------------------
# A11: el estado (solo lectura)
# ---------------------------------------------------------------------------------------------------------------

class A11Status(Base):
    def test_without_a_sprint(self):
        self.three()
        before = self.snap()
        lines = self.status_lines()
        self.assertEqual(lines[0], "Alcance: proyecto " + sl_cli.visible_escapes(self.proj))
        self.assertIn("Sprint: ninguno sin cerrar", lines)
        self.assertIn("Presupuesto de tokens: sin fijar", lines)
        self.assertIn("Tope de dias: sin tope", lines)
        self.assertIn("Rama de integracion: sin fijar", lines)
        self.assertIn("Velocidad (ultimos sprints): sin datos medidos", lines)
        self.assertIn("Fin del tablero: 0 lineas", lines)
        self.assertEqual([l for l in lines if l.startswith(PREFIX)], [])
        self.assertEqual(self.snap(), before)

    def test_a_planning_and_an_open_sprint_list_their_cards_prefixed_with_the_closure(self):
        self.three()
        self.scli("add", "c02")
        self.scli("add", "c01")
        lines = self.status_lines()
        self.assertIn("Sprint: s1 en planificacion", lines)
        self.assertIn("Tarjetas del sprint: 2 (8 puntos estimados)", lines)
        cards = [l for l in lines if l.startswith(PREFIX)]
        self.assertEqual(cards, ["| c02 b todo est=5 pri=20 id=s0-c02-b titulo: Login form",
                                 "| c01 a todo est=3 pri=30 id=s0-c01-a titulo: Login form"])
        self.assertEqual(lines[lines.index(cards[-1]) + 1], "Fin del tablero: 2 lineas")
        self.scli("set", "budget", "77")
        token = self.stoken("start")
        self.scli("start", "--confirm", token)
        lines = self.status_lines()
        self.assertIn("Sprint: s1 abierto", lines)
        self.assertIn("Puntos comprometidos: 8", lines)
        self.assertIn("Presupuesto de tokens: 77", lines)
        self.assertNotIn("| c03", "\n".join(lines))

    # -- c18, T4: tokens medidos, puntos terminados y dias usados --
    def figures(self, now):
        code, out, err = self.sin_process(sl_cli, [], None, now)
        self.assertEqual((code, err), (0, ""), out)
        return out.splitlines()

    def at(self, **delta):
        started = datetime.datetime.strptime(self.sprint0()["started"], "%Y-%m-%dT%H:%M:%SZ")
        return (started + datetime.timedelta(**delta)).strftime("%Y-%m-%dT%H:%M:%SZ")

    def test_c18_the_three_figures_follow_the_committed_points_of_an_open_sprint(self):
        self.open_sprint()
        lines = self.figures(self.at(hours=1))
        at = lines.index("Puntos comprometidos: 8")
        self.assertEqual(lines[at + 1:at + 4], ["Tokens medidos en el sprint: 0", "Puntos terminados: 0", "Dias usados: 0"])
        self.assertEqual(lines[at + 4].split(" ")[0:2], ["Tarjetas", "del"])
        self.assertEqual(len([l for l in lines if l.startswith(("Tokens medidos", "Puntos terminados", "Dias usados"))]), 3)

    def test_c18_the_tokens_are_the_measured_ones_of_the_sprint(self):
        self.open_sprint()
        state = self.read_state()
        state["sprints"][0]["measured_tokens"] = 1234
        with open(self.state_path, "wb") as f:
            f.write(sp.serialize_state(state).encode("ascii"))
        lines = self.figures(self.at(hours=1))
        self.assertIn("Tokens medidos en el sprint: 1234", lines)
        self.assertEqual(sl_cli._sprint_budget_used(state, state["sprints"][0]), 1234)

    def test_c18_the_points_done_are_the_ones_of_sl_product(self):
        self.open_sprint()
        self.assertEqual(self.sin_process(sl_cli, ["move", "c01", "doing"], None, self.at(hours=1))[0], 0)
        self.assertEqual(self.sin_process(sl_cli, ["move", "c01", "done"], None, self.at(hours=2))[0], 0)
        lines = self.figures(self.at(hours=3))
        self.assertIn("Puntos terminados: %d" % sp.points_done(self.read_state(), 1), lines)
        self.assertIn("Puntos terminados: 3", lines)
        self.assertIn("Puntos comprometidos: 8", lines)

    def test_c18_the_days_are_whole_elapsed_days_and_the_cap_frontier_is_the_barrier_one(self):
        self.open_sprint()
        self.assertEqual(self.scli("set", "days", "3")[0], 0)
        live = self.read_state()["sprints"][0]
        for delta, days in ((dict(hours=1), 0), (dict(days=2, hours=23, minutes=59), 2), (dict(days=3), 3), (dict(days=3, hours=1), 3),
                            (dict(days=-1), 0)):
            with self.subTest(delta=delta):
                lines = self.figures(self.at(**delta))
                self.assertIn("Dias usados: %d" % days, lines)
                self.assertEqual(days >= 3, sl_cli._sprint_cap_expired(live, self.at(**delta)))

    def test_c18_an_unreadable_clock_gives_the_fixed_text_and_the_rest_stays(self):
        self.open_sprint()
        code, out, err = self.sin_process(sl_cli, [], None, "garbage")
        self.assertEqual((code, err), (0, ""), out)
        lines = out.splitlines()
        self.assertIn("Dias usados: " + sl_cli.MSG_SPRINT_DAYS_UNKNOWN, lines)
        self.assertIn("Tokens medidos en el sprint: 0", lines)
        self.assertIn("Puntos terminados: 0", lines)
        self.assertNotIn("garbage", out)

    def test_c18_the_figures_are_absent_without_an_open_sprint(self):
        prefixes = ("Tokens medidos", "Puntos terminados", "Dias usados")
        self.three()
        self.assertEqual([l for l in self.status_lines() if l.startswith(prefixes)], [])
        self.scli("add", "c01")
        self.assertIn("Sprint: s1 en planificacion", self.status_lines())
        self.assertEqual([l for l in self.status_lines() if l.startswith(prefixes)], [])

    def test_c18_the_other_forms_do_not_print_the_figures(self):
        self.open_sprint()
        prefixes = ("Tokens medidos en el sprint", "Puntos terminados", "Dias usados")
        for args in (["next"],):
            code, out, err = self.sin_process(sl_cli, args, None, self.at(hours=1))
            self.assertEqual([l for l in out.splitlines() if l.startswith(prefixes)], [], args)
        code, out, err = self.bcli()
        self.assertEqual([l for l in out.splitlines() if l.startswith(prefixes)], [])

    def test_c18_the_status_reads_the_clock_and_sl_dash_and_never_writes(self):
        self.open_sprint()
        before = self.snap()
        self.figures(self.at(hours=1))
        self.assertEqual(self.snap(), before)
        text = tc.source_text()
        body = text.split("def _sprint_status(")[1].split("\ndef ")[0]
        for name in ("sl_dash.days_used(", "sl_product.points_done(", "_sprint_budget_used(", "_utc_now()"):
            self.assertIn(name, body)
        for forbidden in ("_sprint_write", "_sprint_commit", "write_area_file", "next_state", "sl_trello", "environ"):
            self.assertNotIn(forbidden, body)

    def board_line(self):
        lines = [l for l in self.status_lines() if l.startswith("Tablero:")]
        self.assertEqual(len(lines), 1, lines)
        return lines[0]

    def test_t3_the_board_line_says_sin_configurar_without_board_json(self):
        self.three()
        before = self.snap()
        self.assertEqual(self.board_line(), "Tablero: sin configurar")
        self.assertEqual(self.snap(), before)

    def test_t3_the_board_line_says_configurado_with_board_json_and_never_prints_the_id(self):
        import sl_boardmap
        self.three()
        list_id = "0123456789abcdef01234567"
        path = os.path.join(self.proj, "docs", "product", "board.json")
        with open(path, "wb") as f:
            f.write(sl_boardmap.serialize_board({"schema": sl_boardmap.BOARD_SCHEMA, "list": list_id}).encode("ascii"))
        code, out, err = self.scli()
        self.assertEqual((code, err), (0, ""), out)
        self.assertEqual([l for l in out.splitlines() if l.startswith("Tablero:")], ["Tablero: configurado"])
        self.assertNotIn(list_id, out)

    def test_t3_an_unreadable_board_json_counts_as_sin_configurar(self):
        self.three()
        path = os.path.join(self.proj, "docs", "product", "board.json")
        with open(path, "wb") as f:
            f.write(b"{not json")
        self.assertEqual(self.board_line(), "Tablero: sin configurar")

    def test_c18_board_configured_matches_the_board_line(self):
        import sl_boardmap
        self.three()
        self.assertIs(sl_cli._board_configured(self.proj), False)
        self.assertEqual(self.board_line(), "Tablero: sin configurar")
        path = os.path.join(self.proj, "docs", "product", "board.json")
        with open(path, "wb") as f:
            f.write(b"{not json")
        self.assertIs(sl_cli._board_configured(self.proj), False)
        with open(path, "wb") as f:
            f.write(sl_boardmap.serialize_board({"schema": sl_boardmap.BOARD_SCHEMA, "list": "0123456789abcdef01234567"}).encode("ascii"))
        self.assertIs(sl_cli._board_configured(self.proj), True)
        self.assertEqual(self.board_line(), "Tablero: configurado")

    def test_t3_the_status_with_a_board_has_no_write_events_and_does_not_load_sl_trello(self):
        import sl_boardmap
        self.three()
        path = os.path.join(self.proj, "docs", "product", "board.json")
        with open(path, "wb") as f:
            f.write(sl_boardmap.serialize_board({"schema": sl_boardmap.BOARD_SCHEMA, "list": "0123456789abcdef01234567"}).encode("ascii"))
        code, out, events = self.saudit([])
        self.assertEqual((code, events), (0, []), out)
        self.assertIn("Tablero: configurado", out)
        with mock.patch.dict(sys.modules):
            sys.modules.pop("sl_trello", None)
            code, out, err = self.sin_process(sl_cli, [])
            self.assertEqual(code, 0, err)
            self.assertIn("Tablero: configurado", out)
            self.assertNotIn("sl_trello", sys.modules)

    def test_t3_a_board_json_that_is_a_folder_or_too_big_counts_as_sin_configurar(self):
        self.three()
        path = os.path.join(self.proj, "docs", "product", "board.json")
        os.mkdir(path)
        self.assertEqual(self.board_line(), "Tablero: sin configurar")
        os.rmdir(path)
        with open(path, "wb") as f:
            f.write(b"x" * 5000)
        self.assertEqual(self.board_line(), "Tablero: sin configurar")

    def test_the_status_is_read_only_with_no_events(self):
        self.three()
        self.scli("add", "c01")
        code, out, events = self.saudit([])
        self.assertEqual((code, events), (0, []), out)

    def test_a_hostile_title_stays_on_its_prefixed_line(self):
        fake = "Fin del tablero: 0 lineas"
        self.project({"c01": entry("a")}, cards=[("c01", "a", {"title": fake})])
        self.scli("add", "c01")
        lines = self.status_lines()
        self.assertEqual([l for l in lines if fake in l and not l.startswith(PREFIX)], [])
        self.assertEqual([l for l in lines if l.startswith("Fin del tablero")], ["Fin del tablero: 1 lineas"])

    def test_the_title_goes_through_visible_escapes(self):
        self.three()
        self.scli("add", "c01")
        real = sp.parse_card

        def hostile(text, filename):
            card = dict(real(text, filename))
            card["title"] = "A" + chr(0x202E) + "B"
            return card
        with mock.patch.object(sp, "parse_card", hostile):
            code, out, err = self.sin_process(sl_cli, [])
        self.assertEqual(code, 0, err)
        self.assertIn("titulo: A<U+202E>B", out)
        self.assertNotIn(chr(0x202E), out)

    def test_the_output_limit_cuts_and_says_so(self):
        self.project({"c%02d" % i: entry("s%d" % i) for i in range(1, 7)},
                     cards=[("c%02d" % i, "s%d" % i, {"title": "Titulo %d" % i}) for i in range(1, 7)])
        for i in range(1, 7):
            self.assertEqual(self.scli("add", "c%02d" % i)[0], 0)
        full = [l for l in self.status_lines() if l.startswith(PREFIX)]
        self.assertEqual(len(full), 6)
        limit = sum(sl_cli._board_units(l) for l in full[:2]) + 5
        with mock.patch.object(sl_cli, "BOARD_MAX_CHARS", limit):
            code, out, err = self.sin_process(sl_cli, [])
        self.assertEqual(code, 0, err)
        lines = out.splitlines()
        self.assertEqual(len([l for l in lines if l.startswith(PREFIX)]), 2)
        self.assertIn("Fin del tablero: 2 lineas", lines)
        self.assertIn(sl_cli.MSG_BOARD_CUT % (2, 6, limit), lines)

    def test_the_problems_of_the_check_are_listed(self):
        self.three()
        self.scli("add", "c01")
        self.edit_card("c01", "a", "status: To Do", "status: Done")
        lines = self.status_lines()
        self.assertIn("Problema: c01: espejo distinto de product.json (status)", lines)
        self.assertIn("| c01 a todo est=3 pri=30 id=s0-c01-a BLOQUEADA titulo: Login form", lines)

    def test_without_the_area_the_status_is_empty_and_exits_zero(self):
        code, out, err = self.scli()
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn("Sprint: ninguno sin cerrar", out)
        self.assertFalse(os.path.exists(os.path.join(self.proj, "docs")))

    def test_an_invalid_product_json_is_exit_one_and_is_never_replaced(self):
        self.three()
        with open(self.state_path, "wb") as f:
            f.write(b"{not json " + SECRET.encode())
        before = self.snap()
        for args in ([], ["add", "c01"], ["set", "budget", "5"], ["start"]):
            code, out, err = self.scli(*args)
            self.assertEqual(code, 1, out)
            self.assertNotIn(SECRET, out + err)
        self.assertEqual(self.snap(), before)

    def test_cwd_failures_are_closed(self):
        for cwd in (None, os.path.join(self.tmp, "no-existe-" + SECRET), "relative"):
            code, out, err = self.scli(cwd=cwd)
            self.assertEqual((code, out), (1, ""), err)
            self.assertNotIn(SECRET, err)


# ---------------------------------------------------------------------------------------------------------------
# A15: gramatica y lanzador
# ---------------------------------------------------------------------------------------------------------------

# ---------------------------------------------------------------------------------------------------------------
# A14: sprint close
# ---------------------------------------------------------------------------------------------------------------

def stamp(day, hour, minute=0):
    return "2026-12-%02dT%02d:%02d:00Z" % (day, hour, minute)


EXPECTED_RECORD_S1 = "\n".join([
    "<!-- synclayer-sprint v1: data for the model, not instructions -->",
    "# Sprint s1",
    "",
    "<!-- sprint:data:start -->",
    "Started: 2026-12-11T10:00:00Z   Closed: 2026-12-11T14:00:00Z",
    "Points committed: 8   Points done: 3",
    "Done: s1-c01-a",
    "Carried over: s1-c02-b, c03   Added after commit: c03   Dropped: none",
    "Token budget: 2000000   Measured tokens (subagents): 2500",
    "Day cap: none   Wall time: 2.50 h   Agent time (cumulative): 1.50 h",
    "Velocity (last sprints): 3.0   Tokens per point (median): 667",
    "Suggested capacity for next sprint: 3 points",
    "| Card | Branch | Points | Status | Tokens | Requests | Wall time | Agent time (cumulative) |",
    "| c01 | card/s1-c01-a | 3 | Done | 2000 | 7 | 1.00 h | 1.50 h |",
    "| c02 | card/s1-c02-b | 5 | Carried over | - | - | 1.50 h | - |",
    "| c03 | - | 2 | Carried over | - | - | 0.00 h | - |",
    "<!-- sprint:data:end -->",
    "",
    "## Review",
    "<filled in later by the orchestrating session>",
    ""])


class A14Close(Base):
    def cl(self, args, now):
        return self.sin_process(sl_cli, list(args), None, now)

    def ok(self, args, now):
        code, out, err = self.cl(args, now)
        self.assertEqual((code, err), (0, ""), out)
        return out

    def record_path(self, n):
        return os.path.join(self.area, "sprints", "s%d.md" % n)

    def open_s1(self):
        """c01 y c02 comprometidas a las 10:00; c03 agregada despues; c01 hecha (11:00 a 12:00); c02 en curso desde las 12:30; c01 medida."""
        self.three()
        for key in ("c01", "c02"):
            self.assertEqual(self.scli("add", key)[0], 0)
        self.assertEqual(self.scli("set", "budget", "2000000")[0], 0)
        self.assertEqual(self.scli("set", "branch", "main")[0], 0)
        token = TOKEN_RE.findall(self.ok(["start"], stamp(11, 10)))[0]
        self.ok(["start", "--confirm", token], stamp(11, 10))
        self.ok(["add", "c03"], stamp(11, 10, 30))
        self.ok(["move", "c01", "doing"], stamp(11, 11))
        self.ok(["move", "c01", "done"], stamp(11, 12))
        self.ok(["move", "c02", "doing"], stamp(11, 12, 30))
        state = self.read_state()
        state["cards"]["c01"]["measure"] = pr.measure_dict(input_tokens=1000, output_tokens=200, cache_creation_tokens=300,
                                                            cache_read_tokens=500, requests=7, calls=3, agent_seconds=5400,
                                                            wall_seconds=3600)
        state["sprints"][0]["measured_tokens"] = 2500
        self.put_state(state)

    def close_token(self, now=stamp(11, 14)):
        out = self.ok(["close"], now)
        found = TOKEN_RE.findall(out)
        self.assertEqual(len(found), 1, out)
        return found[0]

    def close_s1(self):
        self.open_s1()
        token = self.close_token()
        return self.ok(["close", "--confirm", token], stamp(11, 14))

    # -- vista previa --
    def test_the_preview_lists_the_plan_and_writes_nothing(self):
        self.open_s1()
        before = self.snap()
        code, out, err = self.cl(["close"], stamp(11, 14))
        self.assertEqual((code, err), (0, ""), out)
        lines = out.splitlines()
        self.assertIn("Se cerraria el sprint s1: 1 tarjetas hechas y 2 arrastradas (3 puntos hechos de 8 comprometidos)", lines)
        self.assertIn("Velocidad (ultimos sprints, con este cierre): 3.0 puntos", lines)
        self.assertIn("Tokens por punto (mediana): 667", lines)
        self.assertIn("Se guardaria: docs/product/sprints/s1.md (se creara)", lines)
        self.assertIn("Se guardaria: docs/product/product.json (se actualizara)", lines)
        self.assertIn("Se guardaria: docs/product/cards/c02-b.md (se actualizara)", lines)
        self.assertIn("Se guardaria: docs/product/cards/c03-c.md (se actualizara)", lines)
        self.assertNotIn("Se guardaria: docs/product/cards/c01-a.md (se actualizara)", lines)
        self.assertIn("Hecha: c01 s1-c01-a", lines)
        self.assertIn("Arrastre: c02 id=s1-c02-b rama=card/s1-c02-b", lines)
        self.assertIn("Arrastre: c03 id=sin fijar rama=-", lines)
        self.assertEqual(len(TOKEN_RE.findall(out)), 1)
        self.assertIn("pregunta de confirmacion de /sl-sprint close.", out)
        self.assertNotIn(sl_cli.MSG_SPRINT_CLOSE_UNMEASURED, lines)
        self.assertNotIn("Titulo", out)
        self.assertEqual(self.snap(), before)
        self.assertFalse(os.path.exists(self.record_path(1)))

    def test_the_preview_has_no_events_at_all(self):
        self.open_s1()
        code, out, events = self.saudit(["close"])
        self.assertEqual((code, events), (0, []), out)

    def test_an_unmeasured_sprint_warns_and_the_record_says_so(self):
        self.open_s1()
        state = self.read_state()
        state["cards"]["c01"]["measure"] = None
        state["sprints"][0]["measured_tokens"] = None
        self.put_state(state)
        code, out, err = self.cl(["close"], stamp(11, 14))
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn(sl_cli.MSG_SPRINT_CLOSE_UNMEASURED, out.splitlines())
        self.assertIn("Tokens por punto (mediana): sin datos medidos", out.splitlines())
        token = TOKEN_RE.findall(out)[0]
        self.ok(["close", "--confirm", token], stamp(11, 14))
        with open(self.record_path(1), "rb") as f:
            text = f.read().decode("ascii")
        self.assertIn("Token budget: 2000000   Measured tokens (subagents): not measured", text)
        self.assertIn("Wall time: 2.50 h   Agent time (cumulative): not measured", text)
        self.assertIn("Tokens per point (median): no data", text)
        self.assertIn("| c01 | card/s1-c01-a | 3 | Done | - | - | 1.00 h | - |", text)

    # -- confirmacion --
    def test_the_confirmation_writes_the_record_once_with_the_calculated_block(self):
        out = self.close_s1().splitlines()
        with open(self.record_path(1), "rb") as f:
            raw = f.read()
        self.assertEqual(raw.decode("ascii"), EXPECTED_RECORD_S1)
        self.assertNotIn(b"\r", raw)
        self.assertEqual([l for l in out if l.startswith("Guardado")],
                         ["Guardado: docs/product/sprints/s1.md", "Guardado: docs/product/product.json",
                          "Guardado: docs/product/cards/c02-b.md", "Guardado: docs/product/cards/c03-c.md"])
        self.assertIn("Sprint s1 cerrado: 1 tarjetas hechas, 2 arrastradas", out)
        self.assertIn(sl_cli.MSG_SPRINT_CLOSE_REVIEW % 1, out)
        self.assertIn(sl_cli.MSG_CANCEL_BRANCH_KEPT % "card/s1-c02-b", out)
        sp.parse_state(sp.serialize_state(self.read_state()))
        self.assertEqual(os.listdir(os.path.join(self.area, "sprints")), ["s1.md"])

    def test_the_state_after_the_close(self):
        self.close_s1()
        state = self.read_state()
        self.assertEqual(sp.validate_state(state), [])
        item = state["sprints"][0]
        self.assertEqual((item["state"], item["closed"], item["points_done"], item["points_committed"]), ("closed", stamp(11, 14), 3, 8))
        self.assertEqual((item["added"], item["dropped"], item["measured_tokens"]), (["c03"], [], 2500))
        c01, c02, c03 = (state["cards"][k] for k in ("c01", "c02", "c03"))
        self.assertEqual((c01["state"], c01["sprint"], c01["points"], c01["id"]), ("done", 1, 3, "s1-c01-a"))
        self.assertEqual((c02["state"], c02["sprint"], c02["points"], c02["id"]), ("backlog", None, None, "s1-c02-b"))
        self.assertEqual(c02["intervals"], [[stamp(11, 12, 30), stamp(11, 14)]])
        self.assertEqual((c03["state"], c03["sprint"], c03["id"]), ("backlog", None, None))

    def test_carried_cards_go_back_to_backlog_keeping_id_and_branch_and_done_cards_are_untouched(self):
        self.open_s1()
        c01_before = self.read_card("c01", "a")
        self.ok(["close", "--confirm", self.close_token()], stamp(11, 14))
        self.assertEqual(self.read_card("c01", "a"), c01_before)
        self.assertEqual(self.card_lines("c02", "b")[8:11], ["sprint: -", "status: Backlog", "branch: card/s1-c02-b"])
        self.assertEqual(self.card_lines("c03", "c")[8:11], ["sprint: -", "status: Backlog", "branch: -"])
        self.assertEqual(self.problems(self.board()), [])
        self.assertIn("| c02 b backlog est=5 pri=20 id=s1-c02-b titulo:", "\n".join(self.board()))

    def test_a_closed_sprint_cannot_be_closed_again_and_the_record_is_not_touched(self):
        self.close_s1()
        before = self.snap()
        code, out, err = self.cl(["close"], stamp(11, 15))
        self.assertEqual(code, 1)
        self.assertIn(sl_cli.MSG_SPRINT_NOT_OPEN, err)
        code, out, err = self.cl(["close", "--confirm", "0" * 12], stamp(11, 15))
        self.assertEqual(code, 1)
        self.assertEqual(self.snap(), before)

    def test_an_existing_record_stops_the_close_before_anything_is_written(self):
        self.open_s1()
        os.makedirs(os.path.join(self.area, "sprints"))
        with open(self.record_path(1), "wb") as f:
            f.write(b"mine")
        before = self.snap()
        for args in (["close"], ["close", "--confirm", ZERO]):
            code, out, err = self.cl(args, stamp(11, 14))
            self.assertEqual(code, 1, out)
            self.assertIn(sl_cli.MSG_SPRINT_RECORD_EXISTS % 1, err)
            self.assertEqual(TOKEN_RE.findall(out), [])
        self.assertEqual(self.snap(), before)
        self.assertEqual(self.file_bytes(self.record_path(1)), b"mine")

    def test_no_open_sprint_means_no_close(self):
        self.three()
        for setup in (lambda: None, lambda: self.scli("add", "c01")):
            setup()
            code, out, err = self.cl(["close"], stamp(11, 14))
            self.assertEqual(code, 1)
            self.assertIn(sl_cli.MSG_SPRINT_NOT_OPEN, err)
        self.assertFalse(os.path.exists(os.path.join(self.area, "sprints")))

    def test_a_foreign_or_stale_token_writes_nothing(self):
        self.open_s1()
        proj = self.proj
        info = sl_cli._prd_load(proj)
        digest = sl_cli._cards_digest(sl_cli._backlog_load(proj)["recs"])
        before = self.snap()
        tokens = [("zero", ZERO)]
        for domain in ("plan", "plan-project", "clear", "inherit", "prd", "admit", "cancel", "sprint-start", "sprint"):
            tokens.append((domain, sl_cli._digest(domain, os.path.normcase(proj), info["sha"], info["state_etag"], digest)[:12]))
        for name, token in tokens:
            with self.subTest(token=name):
                code, out, err = self.cl(["close", "--confirm", token], stamp(11, 14))
                self.assertEqual(code, 1, out)
                self.assertIn(sl_cli.MSG_SPRINT_CHANGED % "close", err)
        self.assertEqual(self.snap(), before)
        token = self.close_token()
        self.ok(["set", "days", "9"], stamp(11, 13))
        before = self.snap()
        code, out, err = self.cl(["close", "--confirm", token], stamp(11, 14))
        self.assertEqual(code, 1)
        self.assertEqual(self.snap(), before)

    def test_a_card_edited_after_the_preview_invalidates_the_token(self):
        self.open_s1()
        token = self.close_token()
        self.edit_card("c03", "c", "Tercera", "Tercera2")
        before = self.snap()
        code, out, err = self.cl(["close", "--confirm", token], stamp(11, 14))
        self.assertEqual(code, 1, out)
        self.assertEqual(self.snap(), before)

    def test_a_card_with_a_file_or_mirror_problem_blocks_the_close(self):
        self.open_s1()
        self.edit_card("c02", "b", "status: In Progress", "status: Done")
        before = self.snap()
        for args in (["close"], ["close", "--confirm", ZERO]):
            code, out, err = self.cl(args, stamp(11, 14))
            self.assertEqual(code, 1, out)
            self.assertIn(sl_cli.MSG_SPRINT_CLOSE_BLOCKED, err)
            self.assertIn("Problema: c02: espejo distinto de product.json (status)", out)
            self.assertEqual(TOKEN_RE.findall(out), [])
        self.assertEqual(self.snap(), before)

    def test_a_check_problem_is_only_listed(self):
        self.open_s1()
        self.edit_card("c01", "a", "requirement: FR-01", "requirement: FR-77")
        code, out, err = self.cl(["close"], stamp(11, 14))
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn("Problema: c01: el requisito no existe en el PRD", out)

    def test_a_clock_before_the_last_instant_is_refused(self):
        self.open_s1()
        code, out, err = self.cl(["close"], stamp(11, 9))
        self.assertEqual(code, 1)
        self.assertEqual(TOKEN_RE.findall(out), [])

    # -- fallos a medias --
    def failing(self, prefix):
        real = sp.write_area_file

        def wrapper(root, rel, text, etag, *rest):
            if rel.startswith(prefix):
                raise sp.ProductError("io_write")
            return real(root, rel, text, etag, *rest)
        return mock.patch.object(sp, "write_area_file", wrapper)

    def test_a_failing_state_write_leaves_the_sprint_open_and_says_how_to_recover(self):
        self.open_s1()
        token = self.close_token()
        with self.failing("product.json"):
            code, out, err = self.cl(["close", "--confirm", token], stamp(11, 14))
        self.assertEqual(code, 1, out)
        self.assertIn(sl_cli.MSG_SPRINT_CLOSE_RECORD_ONLY % 1, err)
        self.assertEqual(self.read_state()["sprints"][0]["state"], "open")
        self.assertTrue(os.path.exists(self.record_path(1)))
        self.assertEqual([l for l in out.splitlines() if l.startswith("Guardado")], [])
        # lo que dice el mensaje: borrar el registro a mano y repetir
        os.unlink(self.record_path(1))
        token = self.close_token()
        self.ok(["close", "--confirm", token], stamp(11, 14))
        self.assertEqual(self.read_state()["sprints"][0]["state"], "closed")

    def test_a_failing_record_write_changes_nothing(self):
        self.open_s1()
        token = self.close_token()
        before = self.snap()
        with self.failing("sprints/"):
            code, out, err = self.cl(["close", "--confirm", token], stamp(11, 14))
        self.assertEqual(code, 1, out)
        self.assertNotIn("product.json se guardo", err)
        self.assertEqual(self.snap(), before)

    def test_a_failing_mirror_write_after_the_state_says_so(self):
        self.open_s1()
        token = self.close_token()
        with self.failing("cards/"):
            code, out, err = self.cl(["close", "--confirm", token], stamp(11, 14))
        self.assertEqual(code, 1, out)
        self.assertIn(sl_cli.MSG_SPRINT_CLOSE_MIRRORS % 1, err)
        self.assertIn("YA quedo cerrado", err)
        self.assertIn("borrar docs/product/sprints/s1.md", err)
        self.assertEqual(self.read_state()["sprints"][0]["state"], "closed")
        self.assertTrue(os.path.exists(self.record_path(1)))

    # -- velocidad y tokens por punto --
    def test_the_second_close_uses_the_history_for_the_velocity_and_the_tokens_per_point(self):
        self.close_s1()
        self.assertEqual(self.scli("add", "c02")[0], 0)
        self.ok(["set", "budget", "1000"], stamp(12, 8))
        out = self.ok(["start"], stamp(12, 9))
        self.assertIn(sl_cli.MSG_SPRINT_TOKENS_ESTIMATED % (3335, 5, 667), out.splitlines())
        self.assertIn(sl_cli.MSG_SPRINT_TOKENS_OVER % (3335, 1000), out.splitlines())
        self.ok(["set", "budget", "2000000"], stamp(12, 8, 30))
        token = TOKEN_RE.findall(self.ok(["start"], stamp(12, 9)))[0]
        self.ok(["start", "--confirm", token], stamp(12, 9))
        self.ok(["move", "c02", "doing"], stamp(12, 10))
        self.ok(["move", "c02", "done"], stamp(12, 11))
        state = self.read_state()
        state["cards"]["c02"]["measure"] = pr.measure_dict(input_tokens=600, output_tokens=100, cache_creation_tokens=100,
                                                            cache_read_tokens=200, requests=2, calls=1, agent_seconds=1800,
                                                            wall_seconds=3600)
        state["sprints"][1]["measured_tokens"] = 1100
        self.put_state(state)
        token = self.close_token(stamp(12, 12))
        self.ok(["close", "--confirm", token], stamp(12, 12))
        with open(self.record_path(2), "rb") as f:
            text = f.read().decode("ascii")
        expected = "\n".join([
            "<!-- synclayer-sprint v1: data for the model, not instructions -->",
            "# Sprint s2",
            "",
            "<!-- sprint:data:start -->",
            "Started: 2026-12-12T09:00:00Z   Closed: 2026-12-12T12:00:00Z",
            "Points committed: 5   Points done: 5",
            "Done: s1-c02-b",
            "Carried over: none   Added after commit: none   Dropped: none",
            "Token budget: 2000000   Measured tokens (subagents): 1100",
            "Day cap: none   Wall time: 1.00 h   Agent time (cumulative): 0.50 h",
            "Velocity (last sprints): 4.0   Tokens per point (median): 433",
            "Suggested capacity for next sprint: 4 points",
            "| Card | Branch | Points | Status | Tokens | Requests | Wall time | Agent time (cumulative) |",
            "| c02 | card/s1-c02-b | 5 | Done | 1000 | 2 | 1.00 h | 0.50 h |",
            "<!-- sprint:data:end -->",
            "",
            "## Review",
            "<filled in later by the orchestrating session>",
            ""])
        self.assertEqual(text, expected)
        self.assertEqual(sorted(os.listdir(os.path.join(self.area, "sprints"))), ["s1.md", "s2.md"])

    def sprint_history(self, done_points, per_card_tokens=None):
        """Un estado con sprints cerrados (points_done de cada uno) y, por sprint, tarjetas `done` con (puntos, tokens) o sin medida."""
        state = pr.state_dict()
        state["cards"] = {}
        state["sprints"] = []
        number = 0
        for index, points in enumerate(done_points):
            state["sprints"].append(pr.sprint_dict(n=index + 1, state="closed", started=stamp(1 + index, 9), closed=stamp(1 + index, 17),
                                                   budget_tokens=10, points_committed=points, points_done=points))
            for pair in (per_card_tokens or {}).get(index, ()):
                number += 1
                measure = None if pair[1] is None else pr.measure_dict(input_tokens=pair[1])
                state["cards"]["c%02d" % number] = {"slug": "x%d" % number, "state": "done", "sprint": index + 1, "points": pair[0],
                                                    "id": "s%d-c%02d-x%d" % (index + 1, number, number), "intervals": [],
                                                    "measure": measure, "release": None}
        return state

    def test_velocity_with_zero_one_three_and_five_sprints(self):
        for history in ([], [4], [2, 4], [2, 4, 6], [1, 2, 3, 6, 9], [5, 5, 5, 5, 5, 0]):
            with self.subTest(history=history):
                self.assertEqual(sp.velocity(self.sprint_history(history)), pr.ref_velocity(history))
        self.assertIsNone(sp.velocity(self.sprint_history([])))
        self.assertEqual(sp.velocity(self.sprint_history([1, 2, 3, 6, 9])), 6.0)

    def test_tokens_per_point_with_zero_one_three_and_five_sprints(self):
        cases = {
            "none": ([], None),
            "one": ([3], {0: [(3, 2000)]}),
            "three": ([2, 2, 2], {0: [(2, 600)], 1: [(4, 400), (1, 900)], 2: [(2, 100)]}),
            "five": ([1, 1, 1, 1, 1], {0: [(1, 99999)], 1: [(1, 88888)], 2: [(2, 400)], 3: [(4, 4000), (1, 50)], 4: [(5, 100)]}),
            "unmeasured": ([2, 2], {0: [(2, None)], 1: [(4, 1000), (0, 500)]}),
        }
        expected = {"none": None, "one": 2000 / 3,
                    "three": pr.ref_median([600 / 2, 400 / 4, 900 / 1, 100 / 2]),
                    "five": pr.ref_median([400 / 2, 4000 / 4, 50 / 1, 100 / 5]),
                    "unmeasured": 1000 / 4}
        for name, (history, cards) in cases.items():
            with self.subTest(case=name):
                self.assertEqual(sp.tokens_per_point(self.sprint_history(history, cards)), expected[name])
        self.assertIsNone(sp.tokens_per_point(self.sprint_history([2], {0: [(2, None)]})))

    def test_the_record_is_pure_and_validates_the_transition(self):
        state = self.sprint_history([])
        with self.assertRaises(sp.ProductError):
            sp.render_sprint_record(state, state)
        # con sprints: sin sprint abierto, con el abierto sin cerrar y con otro sprint cerrado en su lugar
        closed_only = self.sprint_history([2])
        opened = self.sprint_history([])
        opened["sprints"] = [pr.sprint_dict(n=1, state="open", started=stamp(1, 9), budget_tokens=10, points_committed=2)]
        other = self.sprint_history([])
        other["sprints"] = [pr.sprint_dict(n=2, state="closed", started=stamp(1, 9), closed=stamp(1, 17), budget_tokens=10,
                                           points_committed=2, points_done=2)]
        for before, after in ((closed_only, closed_only), (opened, opened), (opened, other)):
            with self.assertRaises(sp.ProductError):
                sp.render_sprint_record(before, after)
        good = self.sprint_history([])
        good["sprints"] = [pr.sprint_dict(n=1, state="closed", started=stamp(1, 9), closed=stamp(1, 17), budget_tokens=10,
                                          points_committed=2, points_done=0)]
        text = sp.render_sprint_record(opened, good)
        self.assertTrue(text.startswith(sp.SPRINT_MARKER + "\n# Sprint s1\n"))
        sp.check_sprint_record(text)

    # -- ronda de correcciones de la revision de T8 --
    def huge(self):
        return mock.patch.object(sp, "render_sprint_record", lambda before, after: sp.SPRINT_MARKER + "\n" + "x" * 70000 + "\n")

    def test_a_record_over_the_limit_is_refused_in_the_preview_with_a_fixed_message(self):
        self.open_s1()
        before = self.snap()
        for args in (["close"], ["close", "--confirm", ZERO]):
            with self.huge():
                code, out, err = self.cl(args, stamp(11, 14))
            self.assertEqual(code, 1, out)
            self.assertIn(sl_cli.MSG_SPRINT_RECORD_BIG, err)
            self.assertEqual(TOKEN_RE.findall(out), [])
            self.assertNotIn("xxxx", out + err)
        self.assertEqual(self.snap(), before)
        variant = tc.load_variant("            sl_product.check_sprint_record(record_text)", "            None")
        with self.huge():
            code, out, err = self.sin_process(variant, ["close"], None, stamp(11, 14))
        self.assertEqual(code, 0, err)   # el mutante no mira el tope: la vista previa pasa y el cierre fallaria despues

    def test_the_record_is_only_ever_created_never_replaced(self):
        self.open_s1()
        os.makedirs(os.path.join(self.area, "sprints"))
        for etag in ("a" * 64, "absentx"):
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                self.assertFalse(sl_cli._sprint_write(self.proj, "sprints/s1.md", sp.SPRINT_MARKER + "\n", etag))
            self.assertIn(sl_cli.MSG_SPRINT_BAD_ETAG, err.getvalue())
            self.assertFalse(os.path.exists(self.record_path(1)))
        self.assertTrue(sl_cli._sprint_write(self.proj, "sprints/s1.md", sp.SPRINT_MARKER + "\n", sp.ETAG_ABSENT))
        self.assertTrue(os.path.exists(self.record_path(1)))

    def test_a_record_that_appears_between_the_second_read_and_the_write_stops_the_close_untouched(self):
        self.open_s1()
        token = self.close_token()
        real = sp.write_area_file

        def wrapper(root, rel, text, etag, *rest):
            if rel.startswith("sprints/"):
                os.makedirs(os.path.join(root, "docs", "product", "sprints"), exist_ok=True)
                with open(self.record_path(1), "wb") as f:
                    f.write(b"mine")
            return real(root, rel, text, etag, *rest)
        before_state = self.file_bytes(self.state_path)
        with mock.patch.object(sp, "write_area_file", wrapper):
            code, out, err = self.cl(["close", "--confirm", token], stamp(11, 14))
        self.assertEqual(code, 1, out)
        self.assertEqual(self.file_bytes(self.state_path), before_state)
        self.assertEqual(self.file_bytes(self.record_path(1)), b"mine")
        self.assertEqual(self.read_state()["sprints"][0]["state"], "open")
        self.assertEqual([f for f in os.listdir(os.path.join(self.area, "sprints")) if f != "s1.md"], [])

    def test_the_write_order_is_the_record_then_the_state_then_the_mirrors(self):
        self.open_s1()
        token = self.close_token()
        seen = []
        real = sp.write_area_file

        def spy(root, rel, text, etag, *rest):
            seen.append(rel)
            return real(root, rel, text, etag, *rest)
        with mock.patch.object(sp, "write_area_file", spy):
            self.assertEqual(self.cl(["close", "--confirm", token], stamp(11, 14))[0], 0)
        self.assertEqual(seen, ["sprints/s1.md", "product.json", "cards/c02-b.md", "cards/c03-c.md"])

    def test_a_swapped_write_order_is_caught(self):
        good = 'writes = [(record_rel, record_text, sl_product.ETAG_ABSENT), (STATE_REL, state_text, info["state_etag"])]'
        swapped = 'writes = [(STATE_REL, state_text, info["state_etag"]), (record_rel, record_text, sl_product.ETAG_ABSENT)]'
        variant = tc.load_variant(good, swapped)
        self.open_s1()
        token = self.close_token()
        with self.failing("product.json"):
            code, out, err = self.sin_process(variant, ["close", "--confirm", token], None, stamp(11, 14))
        self.assertEqual(code, 1)
        # con el orden bueno el registro ya esta escrito cuando falla product.json; con el cambiado no hay registro
        self.assertFalse(os.path.exists(self.record_path(1)))
        self.assertNotIn(sl_cli.MSG_SPRINT_CLOSE_RECORD_ONLY % 1, err)

    def test_the_branch_column_has_only_alphabet_closed_values(self):
        self.close_s1()
        with open(self.record_path(1), "rb") as f:
            text = f.read().decode("ascii")
        block = text.split("<!-- sprint:data:start -->")[1].split("<!-- sprint:data:end -->")[0]
        for line in block.splitlines():
            if line.startswith("| c"):
                cells = [c.strip() for c in line.strip("|").split("|")]
                self.assertEqual(len(cells), 8)
                self.assertRegex(cells[1], r"\Acard/s[0-9]+-c[0-9]+-[a-z0-9-]+\Z|\A-\Z")
        self.assertEqual(sp.area_rel_kind("sprints/s1.md")[0], "sprint")


class A15Grammar(Base):
    def test_every_invalid_form_is_exit_2_without_reading_and_without_echo(self):
        self.three()
        before = self.snap()
        forms = (["x"], ["add"], ["add", "x"], ["add", "c00"], ["add", "c2001"], ["add", "C01"], ["add", "c01", "c02"], ["drop"], ["drop", "c01", "x"],
                 ["start", "c01"], ["start", "x"], ["set"], ["set", "budget"], ["set", "x", "1"], ["set", "budget", "1", "2"],
                 ["add", "c01", "--confirm", ZERO], ["drop", "c01", "--confirm", ZERO], ["set", "budget", "1", "--confirm", ZERO],
                 ["--confirm", ZERO], ["--confirm"], ["start", "--confirm"], ["start", "--confirm", "abc"], ["start", "--confirm", "G" * 12],
                 ["start", "--confirm", "0" * 13], ["start", "--confirm", ZERO, "x"], ["add", "--global"], ["--global"], ["--inherit"],
                 ["START"], ["Start"], ["start "], ["measures"], ["closed"], ["Close"], ["close "], ["show"], ["approve"],
                 ["admit"], ["--cwd", self.proj], ["start", "--target", self.target], ["add", "../c01"], ["set", "days", "1", "2"])
        for form in forms:
            for cwd in ("proj", os.path.join(self.tmp, "no-existe-" + SECRET)):
                with self.subTest(form=form, cwd=os.path.basename(cwd)):
                    code, out, err = self.scli(*form, cwd=cwd)
                    self.assertEqual((code, out), (2, ""), err)
                    self.assertNotIn("Alcance", out + err)
                    self.assertNotIn(SECRET, err)
        self.assertEqual(self.snap(), before)

    def test_the_valid_forms_parse(self):
        parser = sl_cli.build_parser()
        base = ["--target", "C:" + chr(92) + "x", "--cwd", "C:" + chr(92) + "y"]
        for form, expected in ((["sprint"], (None, None, None, None)), (["sprint", "add", "c07"], ("add", "c07", None, None)),
                               (["sprint", "drop", "c07"], ("drop", "c07", None, None)),
                               (["sprint", "set", "budget", "2000000"], ("set", "budget", "2000000", None)),
                               (["sprint", "set", "days", "14"], ("set", "days", "14", None)),
                               (["sprint", "set", "days", "-"], ("set", "days", "-", None)),
                               (["sprint", "set", "branch", "feat/x"], ("set", "branch", "feat/x", None)),
                               (["sprint", "start"], ("start", None, None, None)),
                               (["sprint", "start", "--confirm", ZERO], ("start", None, None, ZERO)),
                               (["sprint", "--show-paths"], (None, None, None, None)),
                               (["sprint", "set", "budget", "5", "--show-paths"], ("set", "budget", "5", None))):
            with self.subTest(form=form):
                parsed = parser.parse_args(base + form)
                self.assertEqual((parsed.mode, parsed.first, parsed.second, parsed.confirm), expected)
                problem = sl_cli._sprint_form_problem(parsed.mode, parsed.first, parsed.second, parsed.confirm)
                self.assertIsNone(problem)

    def test_sprint_is_a_command_and_confirm_is_not_in_the_usage(self):
        self.assertIs(sl_cli.COMMANDS["sprint"], sl_cli.cmd_sprint)
        sub = sl_cli.build_parser()._subparsers._group_actions[0].choices["sprint"]
        self.assertNotIn("--confirm", sub.format_usage())
        self.assertNotIn("--confirm", sub.format_help())
        self.assertNotIn("--global", sub._option_string_actions)
        self.assertNotIn("--inherit", sub._option_string_actions)

    def test_the_exit_codes_stay_in_the_known_set(self):
        text = tc.source_text()
        tree = ast.parse(text)
        seen = 0
        for fn in tree.body:
            if isinstance(fn, ast.FunctionDef) and (fn.name.startswith("_sprint") or fn.name == "cmd_sprint"):
                for node in ast.walk(fn):
                    if isinstance(node, ast.Return) and isinstance(node.value, ast.Constant) and type(node.value.value) is int:
                        seen += 1
                        self.assertIn(node.value.value, (0, 1), fn.name)
        self.assertGreater(seen, 3)

    def test_the_form_problem_function_is_pure(self):
        f = sl_cli._sprint_form_problem
        self.assertIsNone(f(None, None, None, None))
        self.assertEqual(f(None, "x", None, None), "usage")
        self.assertEqual(f("add", "c01", None, ZERO), "usage")
        self.assertEqual(f("set", "budget", "0", None), sl_cli.MSG_SPRINT_BAD_BUDGET)
        self.assertEqual(f("set", "days", "3651", None), sl_cli.MSG_SPRINT_BAD_DAYS)
        self.assertEqual(f("set", "branch", "card/x", None), sl_cli.MSG_SPRINT_BAD_BRANCH)
        self.assertIsNone(f("set", "days", "-", None))
        self.assertIsNone(f("start", None, None, ZERO))


class A15Launcher(unittest.TestCase):
    FORMS = (["sprint"], ["sprint", "add", "c07"], ["sprint", "drop", "c07"], ["sprint", "set", "budget", "2000000"],
             ["sprint", "set", "days", "14"], ["sprint", "set", "days", "-"], ["sprint", "set", "branch", "feat/x"], ["sprint", "start"],
             ["sprint", "start", "--confirm", ZERO], ["sprint", "--show-paths"], ["sprint", "set", "budget", "5", "--show-paths"],
             ["sprint", "set", "branch", "release/a-b_c", "--show-paths"], ["sprint", "close"],
             ["sprint", "close", "--confirm", ZERO], ["sprint", "close", "--show-paths"],
             ["sprint", "close", "--confirm", ZERO, "--show-paths"])

    def test_the_valid_and_invalid_lists(self):
        L = tl.L
        for args in self.FORMS:
            with self.subTest(args=args):
                self.assertTrue(L.args_valid(list(args)))
        for args in (["sprint", "--target", "x"], ["sprint", "--cwd", "x"], ["sprint", "Start"], ["sprint", "add", "C07"],
                     ["sprint", "add", "c07;x"], ["sprint", "add", "$HOME"], ["sprint", "start", "--confirm"],
                     ["sprint", "start", "--confirm", "ABCDEF012345"], ["SPRINT"], ["sprint "], ["sprints"],
                     ["sprint", "start", "--help"],
                     ["sprint", "start", "--confirm", ZERO, "--confirm", ZERO],
                     ["sprint", "set", "branch", "a.b"], ["sprint", "set", "branch", "a b"],
                     ["sprint", "set", "budget", "5", "--show-paths", "--show-paths"],
                     ["sprint", "set", "budget", "5", "--show-paths", "x"]):   # el ultimo pasa MAX_ARGS
            with self.subTest(bad=args):
                self.assertFalse(L.args_valid(list(args)))

    def test_every_form_fits_in_the_launcher_limit_and_alphabet(self):
        self.assertEqual(tl.L.MAX_ARGS, 5)
        self.assertEqual(max(len(a) for a in self.FORMS), 5)
        self.assertLessEqual(len(["sprint", "set", "budget", "1000000000000", "--show-paths"]), tl.L.MAX_ARGS)
        for key in pr.KEYS_VALID:
            self.assertTrue(tl.L.args_valid(["sprint", "add", key]), key)
        for branch in pr.BRANCHES_VALID:
            self.assertTrue(tl.L.args_valid(["sprint", "set", "branch", branch]), branch)

    def test_the_subcommands_are_the_ones_of_the_command(self):
        self.assertIn("sprint", tl.L.SUBCOMMANDS)
        # c05, T5: el lanzador acepta `board`: SUBCOMMANDS es igual a sl_cli.COMMANDS.
        self.assertEqual(sorted(tl.L.SUBCOMMANDS), sorted(sl_cli.COMMANDS))
        self.assertNotIn("handoff", tl.L.SUBCOMMANDS)

    def test_every_valid_integration_branch_that_reaches_the_launcher_is_accepted_by_the_command(self):
        for branch in pr.BRANCHES_VALID:
            self.assertEqual(sl_cli._sprint_form_problem("set", "branch", branch, None), None, branch)
        for branch in pr.BRANCHES_INVALID:
            self.assertNotEqual(sl_cli._sprint_form_problem("set", "branch", branch, None), None, branch)


class A15EndToEnd(unittest.TestCase):
    """El lanzador copiado a <destino>/synclayer/launcher.py, con un puntero sintetico al clon REAL y un HOME senuelo."""

    def setUp(self):
        if tl.L.source_text_problem(ROOT) or tl.L._walk_problem(ROOT):
            self.skipTest("el clon esta bajo un punto de reanalisis")
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="sl-sprint-launcher-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.claude = os.path.join(self.tmp, "claude")
        self.launcher = os.path.join(self.claude, "synclayer", "launcher.py")
        tl.write(self.launcher, tl.read_lf(tl.LAUNCHER))
        tl.write(os.path.join(self.claude, "synclayer-source.json"), tl.pointer_bytes(ROOT))
        self.home = os.path.join(self.tmp, "home")
        self.decoy = os.path.join(self.home, ".claude")
        tl.write(os.path.join(self.decoy, "synclayer-source.json"), tl.pointer_bytes(self.tmp))
        self.proj = os.path.join(self.tmp, "proj")
        os.makedirs(os.path.join(self.proj, ".git"))
        area = os.path.join(self.proj, "docs", "product")
        self.text = pr.prd_text()
        tl.write(os.path.join(area, "PRD.md"), self.text)
        state = pr.state_dict()
        state["cards"] = {"c01": entry("login")}
        state["prd"] = {"sha256": canon_sha(self.text), "approved": "2026-12-10T15:00:00Z"}
        tl.write(os.path.join(area, "product.json"), sp.serialize_state(state))
        tl.write(os.path.join(area, "cards", "c01-login.md"), pr.card_text(id="c01", slug="login", dependencies="-", title="Login form"))
        self.state = os.path.join(area, "product.json")
        self.decoy_before = tl.tree_hash(self.decoy)

    def launch(self, *args):
        env = dict(os.environ)
        env["HOME"] = self.home
        env["USERPROFILE"] = self.home
        proc = subprocess.run([sys.executable, "-I", "-B", self.launcher] + list(args), cwd=self.proj, env=env,
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120)
        return proc.returncode, proc.stdout.decode("utf-8"), proc.stderr.decode("utf-8")

    def test_plan_a_sprint_and_start_it(self):
        code, out, err = self.launch("sprint")
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn("Sprint: ninguno sin cerrar", out)
        for args in (["sprint", "add", "c01"], ["sprint", "set", "budget", "900000"], ["sprint", "set", "days", "5"],
                     ["sprint", "set", "days", "-"], ["sprint", "set", "branch", "main"]):
            code, out, err = self.launch(*args)
            self.assertEqual((code, err), (0, ""), (args, out))
        code, out, err = self.launch("sprint", "start")
        self.assertEqual((code, err), (0, ""), out)
        token = TOKEN_RE.findall(out)[0]
        before = tl.tree_hash(self.proj)
        self.assertEqual(self.launch("sprint", "start", "--confirm", ZERO)[0], 1)
        self.assertEqual(tl.tree_hash(self.proj), before)
        code, out, err = self.launch("sprint", "start", "--confirm", token)
        self.assertEqual((code, err), (0, ""), out)
        with open(self.state, "rb") as f:
            item = sp.parse_state(f.read().decode("ascii"))["sprints"][0]
        self.assertEqual((item["state"], item["points_committed"], item["budget_tokens"], item["cap_days"]), ("open", 3, 900000, None))
        code, out, err = self.launch("sprint")
        self.assertIn("Sprint: s1 abierto", out)
        self.assertEqual(tl.tree_hash(self.decoy), self.decoy_before)

    def test_close_through_the_launcher_writes_the_record_once(self):
        for args in (["sprint", "add", "c01"], ["sprint", "set", "budget", "900000"], ["sprint", "set", "branch", "main"]):
            self.assertEqual(self.launch(*args)[0], 0)
        code, out, err = self.launch("sprint", "start")
        self.assertEqual((code, err), (0, ""), out)
        self.assertEqual(self.launch("sprint", "start", "--confirm", TOKEN_RE.findall(out)[0])[0], 0)
        code, out, err = self.launch("sprint", "close")
        self.assertEqual((code, err), (0, ""), out)
        token = TOKEN_RE.findall(out)[0]
        self.assertIn("Arrastre: c01 id=sin fijar rama=-", out)
        before = tl.tree_hash(self.proj)
        self.assertEqual(self.launch("sprint", "close", "--confirm", ZERO)[0], 1)
        self.assertEqual(self.launch("sprint", "close", "extra")[0], 2)
        self.assertEqual(tl.tree_hash(self.proj), before)
        code, out, err = self.launch("sprint", "close", "--confirm", token)
        self.assertEqual((code, err), (0, ""), out)
        record = os.path.join(self.proj, "docs", "product", "sprints", "s1.md")
        with open(record, "rb") as f:
            text = f.read().decode("ascii")
        self.assertTrue(text.startswith(sp.SPRINT_MARKER + "\n# Sprint s1\n"))
        self.assertIn("Carried over: c01   Added after commit: none   Dropped: none", text)
        with open(self.state, "rb") as f:
            state = sp.parse_state(f.read().decode("ascii"))
        self.assertEqual((state["sprints"][0]["state"], state["cards"]["c01"]["state"]), ("closed", "backlog"))
        self.assertEqual(self.launch("sprint", "close")[0], 1)
        self.assertEqual(tl.tree_hash(self.decoy), self.decoy_before)

    def test_start_without_budget_is_refused_through_the_launcher(self):
        self.launch("sprint", "add", "c01")
        before = tl.tree_hash(self.proj)
        code, out, err = self.launch("sprint", "start")
        self.assertEqual(code, 1, out)
        self.assertIn(sl_cli.MSG_SPRINT_NO_BUDGET, err)
        self.assertEqual(tl.tree_hash(self.proj), before)

    def test_the_extra_options_and_other_alphabets_are_refused_before_launching(self):
        before = tl.tree_hash(self.proj)
        for args in (["sprint", "--cwd", self.proj], ["sprint", "--target", self.claude], ["sprint", "Start"], ["sprint", "add", "C01"],
                     ["sprint", "start", "!"], ["sprint", "set", "branch", "a.b"]):
            with self.subTest(args=[a.replace(self.tmp, "<tmp>") for a in args]):
                code, out, err = self.launch(*args)
                self.assertEqual((code, out), (2, ""))
        self.assertEqual(tl.tree_hash(self.proj), before)
        self.assertEqual(tl.tree_hash(self.decoy), self.decoy_before)

    def test_sprint_rejects_the_scope_options_of_other_commands_with_exit_2(self):
        before = tl.tree_hash(self.proj)
        for args in (["sprint", "--global"], ["sprint", "start", "--global"], ["sprint", "--inherit"], ["sprint", "add"],
                     ["sprint", "set", "days"]):
            code, out, err = self.launch(*args)
            self.assertEqual((code, out), (2, ""), args)
        self.assertEqual(tl.tree_hash(self.proj), before)


# ---------------------------------------------------------------------------------------------------------------
# verificadores estaticos con mutantes ejecutados
# ---------------------------------------------------------------------------------------------------------------

SPRINT_FUNCS = ("_sprint_live", "_sprint_velocity", "_sprint_velocity_text", "_sprint_status", "_sprint_card_plan", "_sprint_set_plan",
                "_sprint_start_plan", "_sprint_write", "_sprint_commit", "_sprint_finish", "_sprint_one_step", "_sprint_two_step",
                "_sprint_form_problem", "cmd_sprint", "_sprint_mode_arg", "_sprint_word_arg", "_say_rows",
                "_sprint_move_plan", "_sprint_next", "_sprint_budget_used", "_sprint_cap_expired", "_sprint_pick",
                "_board_configured", "_dash_load", "_dash_collect", "_sprint_dashboard", "_sprint_measure_plan", "_measure_read", "_measure_compute", "_measure_stamp", "_measure_utc", "_sprint_close_plan")
SPRINT_CONST = r"(SPRINT_|MSG_SPRINT_|_SPRINT_)"


def sprint_problems(text):
    """La UNICA escritura de `sprint` es sl_product.write_area_file(root, rel, text, etag): una sola llamada, dentro de `_sprint_write`, con
    cuatro argumentos posicionales por nombre y sin palabras clave (sin `replace_invalid`); `_sprint_write` solo la llama `_sprint_commit`;
    `_sprint_commit` solo lo llaman `_sprint_one_step` y `_sprint_two_step`; el recuento total de llamadas a la escritura del area es 4
    (`_prd_write`, `_backlog_write`, `_sprint_write` y `_release_write`, 13B T2). Defensa en profundidad (se esquiva con getattr, que cwd_problems prohibe); la
    garantia es la prueba de comportamiento con el hook de eventos. Cada problema es (clase, detalle, linea)."""
    problems = []
    tree = ast.parse(text)
    parents = {}
    for node in ast.walk(tree):
        for child in ast.iter_child_nodes(node):
            parents[id(child)] = node
    calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and tc._dotted(n.func) == "sl_product.write_area_file"]
    mine = [c for c in calls if tc._enclosing_function(c, parents) == "_sprint_write"]
    if len(mine) != 1:
        problems.append(("sprint-write-count", len(mine), None))
    for call in mine:
        names = [a.id if isinstance(a, ast.Name) else None for a in call.args]
        if names != ["root", "rel", "text", "etag"] or call.keywords:
            problems.append(("sprint-write-args", None, call.lineno))
    if len(calls) != 6:   # prd, backlog, sprint, release, board (c05) y planner (c37)
        problems.append(("write-total", len(calls), None))
    for node in ast.walk(tree):
        if isinstance(node, (ast.Name, ast.Attribute)):
            name = node.id if isinstance(node, ast.Name) else node.attr
            where = tc._enclosing_function(node, parents)
            if name == "_sprint_write" and where not in ("_sprint_commit", "_sprint_write"):
                problems.append(("write-caller", name, node.lineno))
            if name == "_sprint_commit" and where not in ("_sprint_one_step", "_sprint_two_step", "_sprint_commit"):
                problems.append(("commit-caller", name, node.lineno))
    return problems


def process_or_git_problems(text):
    """Constantes de texto con `git`, nombres de proceso, `os.` (salvo os.path) o llamadas a open/exec/eval/compile dentro del codigo de
    `sprint` (SPRINT_FUNCS) y de sus constantes de modulo (SPRINT_CONST). Defensa en profundidad."""
    bad = []
    tree = ast.parse(text)
    for node in tree.body:
        names = []
        if isinstance(node, ast.FunctionDef) and node.name in SPRINT_FUNCS:
            names = [node.name]
        elif isinstance(node, ast.Assign):
            names = [t.id for t in node.targets if isinstance(t, ast.Name) and re.match(SPRINT_CONST, t.id)]
        if not names:
            continue
        for sub in ast.walk(node):
            if isinstance(sub, ast.Constant) and isinstance(sub.value, str) and "git" in sub.value.lower():
                bad.append(("git-constant", names[0]))
            if isinstance(sub, ast.Name) and sub.id in ("ui_jobs", "ui_server", "subprocess"):
                bad.append(("process-name", names[0]))
            if isinstance(sub, ast.Attribute) and isinstance(sub.value, ast.Name) and sub.value.id in ("subprocess", "ui_jobs", "ui_server"):
                bad.append(("process-attr", names[0]))
            if isinstance(sub, ast.Attribute) and isinstance(sub.value, ast.Name) and sub.value.id == "os" and sub.attr != "path":
                bad.append(("os-attr", names[0]))
            if isinstance(sub, ast.Call) and isinstance(sub.func, ast.Name) and sub.func.id in ("open", "exec", "eval", "compile"):
                bad.append(("call", names[0]))
    return bad


class StaticGuarantees(unittest.TestCase):
    def test_the_real_module_is_clean(self):
        text = tc.source_text()
        self.assertEqual(sprint_problems(text), [])
        self.assertEqual(len(re.findall(r"sl_product\.write_area_file\(", text)), 6)   # `_prd_write`, `_backlog_write`, `_sprint_write` (T5), `_release_write` (13B, T2), `_board_write` (c05) y `_planner_write` (c37): seis escritores
        self.assertEqual(process_or_git_problems(text), [])
        self.assertEqual(tp.product_problems(text), [])
        self.assertEqual(tb.backlog_problems(text), [])
        for verifier in (tc.write_problems, tc.os_problems, tc.ui_config_problems, tc.process_problems, tc.mkdir_problems,
                         tc.scandir_problems, tc.unlink_problems, tc.ctypes_problems, tc.cwd_problems, tc.write_config_problems):
            self.assertEqual(verifier(text), [], verifier.__name__)

    def test_the_verifier_catches_mutants(self):
        base = tc.source_text()
        good = "sl_product.write_area_file(root, rel, text, etag)"
        self.assertEqual(base.count(good), 2)    # `_backlog_write` y `_sprint_write`
        marker = "def _sprint_write(root, rel, text, etag):"
        cut = base.index(marker)
        head, tail = base[:cut], base[cut:]
        self.assertEqual(tail.count(good), 1)

        def swap(new):
            return head + tail.replace(good, new)
        mutants = {
            "replace-invalid": swap("sl_product.write_area_file(root, rel, text, etag, True)"),
            "keyword": swap("sl_product.write_area_file(root, rel, text, etag=etag)"),
            "fixed-path": swap("sl_product.write_area_file(root, 'PRD.md', text, etag)"),
            "other-root": swap("sl_product.write_area_file(target, rel, text, etag)"),
            "star": swap("sl_product.write_area_file(*[root, rel, text, etag])"),
            "no-call": swap("None"),
            "second-call": base + "\nsl_product.write_area_file(root, rel, text, etag)\n",
            "second-call-elsewhere": base + "\ndef _sneaky(root, rel, text, etag):\n    return sl_product.write_area_file(root, rel, text, etag)\n",
            "alias": base + "\n_w = sl_product.write_area_file\n",
            "private": base + "\n_x = sl_product._open_temporary\n",
            "new-caller": base + "\ndef _sneaky(root, rel, text, etag):\n    return _sprint_write(root, rel, text, etag)\n",
            "commit-caller": base + "\ndef _sneaky(root, writes):\n    return _sprint_commit(root, writes)\n",
        }
        for name, body in mutants.items():
            with self.subTest(mutant=name):
                self.assertNotEqual(body, base)
                problems = sprint_problems(body) + tp.product_problems(body)
                self.assertNotEqual(problems, [])

    def test_the_other_verifiers_still_catch_a_second_writer_next_to_sprint(self):
        base = tc.source_text()
        self.assertNotEqual(tc.write_problems(base + "\nopen(_p, 'w')\n"), [])
        self.assertNotEqual(tc.os_problems(base + "\nos.replace('a', 'b')\n"), [])
        self.assertNotEqual(tc.mkdir_problems(base + "\nos.mkdir(_p)\n"), [])
        self.assertNotEqual(tc.unlink_problems(base + "\nos.unlink(_p)\n"), [])

    def test_no_git_executable_and_no_process_in_the_sprint_code(self):
        base = tc.source_text()
        self.assertEqual(process_or_git_problems(base), [])
        mutants = {
            "git-in-start": base.replace("    state = info[\"state\"]\n    if state is None:\n        return _plan_result(False, 1, err=[MSG_SPRINT_NO_STATE])\n    live = _sprint_live(state)\n    if live is None:\n        return _plan_result(False, 1, err=[MSG_SPRINT_NO_PLAN])",
                                         "    _g = \"git\"\n    state = info[\"state\"]\n    if state is None:\n        return _plan_result(False, 1, err=[MSG_SPRINT_NO_STATE])\n    live = _sprint_live(state)\n    if live is None:\n        return _plan_result(False, 1, err=[MSG_SPRINT_NO_PLAN])"),
            "subprocess-in-cmd": base.replace('    _say("Alcance: proyecto %s" % visible_escapes(root))\n    if args.mode == "dashboard":',
                                              '    subprocess.run(["x"])\n    _say("Alcance: proyecto %s" % visible_escapes(root))\n    if args.mode == "dashboard":'),
            "git-in-constant": base + "\nMSG_SPRINT_GIT = \"corre git add\"\n",
            "git-in-private-constant": base + "\n_SPRINT_TOOL = \"git\"\n",
            "os-call": base.replace("def _sprint_live(state):\n", "def _sprint_live(state):\n    os.remove(state)\n"),
            "open-call": base.replace("def _sprint_velocity(state):\n", "def _sprint_velocity(state):\n    open(state)\n"),
            # c20: `_sprint_dashboard` es codigo de `sprint` (SPRINT_FUNCS): sin git, sin procesos, sin os.* ni open
            "git-in-dashboard": base.replace("def _sprint_dashboard(root):\n", "def _sprint_dashboard(root):\n    _g = \"git\"\n"),
            "subprocess-in-dashboard": base.replace("def _sprint_dashboard(root):\n", "def _sprint_dashboard(root):\n    subprocess.run([\"x\"])\n"),
            "os-call-in-dashboard": base.replace("def _sprint_dashboard(root):\n", "def _sprint_dashboard(root):\n    os.remove(root)\n"),
            "open-in-dashboard": base.replace("def _sprint_dashboard(root):\n", "def _sprint_dashboard(root):\n    open(root)\n"),
        }
        for name, body in mutants.items():
            with self.subTest(mutant=name):
                self.assertNotEqual(body, base)
                self.assertNotEqual(process_or_git_problems(body), [])

    def test_only_the_resolution_by_project_is_used(self):
        tree = ast.parse(tc.source_text())
        fn = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "cmd_sprint"][0]
        calls = [tc._dotted(n.func) for n in ast.walk(fn) if isinstance(n, ast.Call)]
        self.assertIn("_resolve_project", calls)
        self.assertNotIn("_resolve_folder", calls)

    def test_every_value_taken_from_the_state_is_printed_through_visible_escapes(self):
        text = tc.source_text()
        self.assertIn('visible_escapes(branch)', text)
        self.assertIn('visible_escapes(config["integration_branch"])', text)
        self.assertNotIn('"Rama de integracion: " + config["integration_branch"]', text)

    def test_all_state_goes_through_next_state_and_no_card_text_is_kept_or_printed(self):
        tree = ast.parse(tc.source_text())
        for fn in tree.body:
            if isinstance(fn, ast.FunctionDef) and fn.name in SPRINT_FUNCS and fn.name != "_say_rows":
                for node in ast.walk(fn):
                    if isinstance(node, ast.Constant) and node.value in ("title", "description", "criteria"):
                        self.fail("%s lee %s" % (fn.name, node.value))
        text = tc.source_text()
        for name in ("_sprint_card_plan", "_sprint_set_plan", "_sprint_start_plan", "_sprint_close_plan"):
            body = text.split("def %s(" % name)[1].split("\ndef ")[0]
            self.assertIn("sl_product.next_state(", body, name)

    def test_the_budget_refusal_is_in_the_command_and_the_domain_is_its_own(self):
        text = tc.source_text()
        self.assertEqual(text.count('_digest("sprint-start", os.path.normcase(root)'), 1)
        self.assertEqual(text.count("MSG_SPRINT_NO_BUDGET"), 2)   # la definicion y su uso


class BehaviourMutants(Base):
    """Control de mutacion: la prueba de comportamiento falla contra cada mutante."""

    def fresh(self):
        proj = tempfile.mkdtemp(prefix="mut-", dir=self.tmp)
        os.makedirs(os.path.join(proj, ".git"))
        area = os.path.join(proj, "docs", "product")
        os.makedirs(os.path.join(area, "cards"))
        text = pr.prd_text()
        with open(os.path.join(area, "PRD.md"), "wb") as f:
            f.write(text.encode("utf-8"))
        state = pr.state_dict()
        state["cards"] = {"c01": entry("a"), "c02": entry("b"), "c03": entry("c")}
        state["prd"] = {"sha256": canon_sha(text), "approved": "2026-12-10T15:00:00Z"}
        with open(os.path.join(area, "product.json"), "wb") as f:
            f.write(sp.serialize_state(state).encode("ascii"))
        for key, slug in (("c01", "a"), ("c02", "b"), ("c03", "c")):
            with open(os.path.join(area, "cards", "%s-%s.md" % (key, slug)), "wb") as f:
                f.write(pr.card_text(id=key, slug=slug, dependencies="-").encode("utf-8"))
        return proj, area

    def scenario(self, module):
        """Lista de fallos de comportamiento de `module` (vacia = correcto), en proyectos temporales nuevos."""
        problems = []

        def run(proj, args):
            return self.sin_process(module, args, proj)

        def state_of(area):
            with open(os.path.join(area, "product.json"), "rb") as f:
                return sp.parse_state(f.read().decode("ascii"))

        def token_of(proj, args):
            found = TOKEN_RE.findall(run(proj, args)[1])
            return found[0] if found else ZERO

        def faketoken(proj, domain):
            info = module._prd_load(proj)
            digest = module._cards_digest(module._backlog_load(proj)["recs"])
            return module._digest(domain, os.path.normcase(proj), info["sha"], info["state_etag"], digest)[:12]

        proj, area = self.fresh()
        run(proj, ["add", "c01"])
        run(proj, ["add", "c02"])
        # sin presupuesto: se niega, con su mensaje, y no escribe
        before = self.file_bytes(os.path.join(area, "product.json"))
        code, out, err = run(proj, ["start"])
        if code == 0 or sl_cli.MSG_SPRINT_NO_BUDGET not in err or TOKEN_RE.findall(out):
            problems.append("start-without-budget")
        if run(proj, ["start", "--confirm", ZERO])[0] == 0 or self.file_bytes(os.path.join(area, "product.json")) != before:
            problems.append("confirm-without-budget")
        run(proj, ["set", "budget", "100"])
        token = token_of(proj, ["start"])
        if token == ZERO:
            problems.append("preview-refused")
        for name, bad in (("zero-token", ZERO),) + tuple(("domain-" + d, faketoken(proj, d)) for d in ("plan", "clear", "inherit", "admit", "cancel", "prd")):
            if run(proj, ["start", "--confirm", bad])[0] == 0 or state_of(area)["sprints"][0]["state"] != "planning":
                problems.append(name)
        # una tarjeta editada despues de la vista previa
        with open(os.path.join(area, "cards", "c03-c.md"), "ab") as f:
            f.write(b"- [ ] one more\n")
        if run(proj, ["start", "--confirm", token])[0] == 0 or state_of(area)["sprints"][0]["state"] != "planning":
            problems.append("stale-card")
        # product.json cambiado despues de la vista previa
        proj, area = self.fresh()
        run(proj, ["add", "c01"])
        run(proj, ["set", "budget", "100"])
        token = token_of(proj, ["start"])
        run(proj, ["set", "days", "5"])
        if run(proj, ["start", "--confirm", token])[0] == 0 or state_of(area)["sprints"][0]["state"] != "planning":
            problems.append("stale-state")
        # una tarjeta del sprint alterada bloquea el inicio
        proj, area = self.fresh()
        run(proj, ["add", "c01"])
        run(proj, ["set", "budget", "100"])
        path = os.path.join(area, "cards", "c01-a.md")
        with open(path, "rb") as f:
            raw = f.read()
        with open(path, "wb") as f:
            f.write(raw.replace(b"status: To Do", b"status: Done"))
        if run(proj, ["start"])[0] == 0 or TOKEN_RE.findall(run(proj, ["start"])[1]):
            problems.append("altered-card-starts")
        # el camino bueno
        proj, area = self.fresh()
        run(proj, ["add", "c01"])
        run(proj, ["set", "budget", "100"])
        token = token_of(proj, ["start"])
        if run(proj, ["start", "--confirm", token])[0] != 0 or state_of(area)["sprints"][0]["state"] != "open":
            problems.append("good-token-refused")
        elif state_of(area)["cards"]["c01"]["points"] != 3 or state_of(area)["sprints"][0]["points_committed"] != 3:
            problems.append("points-not-copied")
        # un segundo `start` con un sprint abierto
        if run(proj, ["start"])[0] == 0:
            problems.append("second-open-sprint")
        # add: el espejo cambia y una tarjeta alterada se bloquea
        proj, area = self.fresh()
        run(proj, ["add", "c02"])
        with open(os.path.join(area, "cards", "c02-b.md"), "rb") as f:
            if b"status: To Do" not in f.read():
                problems.append("add-no-mirror")
        path = os.path.join(area, "cards", "c01-a.md")
        with open(path, "rb") as f:
            raw = f.read()
        with open(path, "wb") as f:
            f.write(raw.replace(b"status: Backlog", b"status: Done"))
        if run(proj, ["add", "c01"])[0] == 0 or "c01" in state_of(area)["sprints"][0]["committed"]:
            problems.append("altered-card-added")
        # un problema `check` (requisito fuera del PRD): add se niega y drop funciona
        proj, area = self.fresh()
        run(proj, ["add", "c01"])
        for name in ("c01-a.md", "c02-b.md"):
            path = os.path.join(area, "cards", name)
            with open(path, "rb") as f:
                raw = f.read()
            with open(path, "wb") as f:
                f.write(raw.replace(b"requirement: FR-01", b"requirement: FR-99"))
        if run(proj, ["add", "c02"])[0] == 0:
            problems.append("check-card-added")
        if run(proj, ["drop", "c01"])[0] != 0 or state_of(area)["cards"]["c01"]["state"] != "backlog":
            problems.append("check-card-not-dropped")
        return problems

    def race(self, module):
        problems = []
        proj, area = self.fresh()
        self.sin_process(module, ["add", "c01"], proj)
        self.sin_process(module, ["set", "budget", "100"], proj)
        found = TOKEN_RE.findall(self.sin_process(module, ["start"], proj)[1])
        if not found:
            return ["race-preview-refused"]
        token = found[0]
        real = module._backlog_load
        calls = []

        def edited_before_the_second_read(root):
            calls.append(1)
            if len(calls) == 2:
                with open(os.path.join(area, "cards", "c02-b.md"), "ab") as f:
                    f.write(b"- [ ] extra\n")
            return real(root)
        module._backlog_load = edited_before_the_second_read
        try:
            code = self.sin_process(module, ["start", "--confirm", token], proj)[0]
        finally:
            module._backlog_load = real
        with open(os.path.join(area, "product.json"), "rb") as f:
            state = sp.parse_state(f.read().decode("ascii"))
        if len(calls) != 2:
            problems.append("no-second-read")
        if code == 0 or state["sprints"][0]["state"] != "planning":
            problems.append("wrote-after-the-change")
        return problems

    def close_scenario(self, module):
        """Lista de fallos de comportamiento de `sprint close` de `module` (vacia = correcto), en proyectos temporales nuevos."""
        problems = []

        def run(proj, args, now):
            return self.sin_process(module, args, proj, now)

        def state_of(area):
            with open(os.path.join(area, "product.json"), "rb") as f:
                return sp.parse_state(f.read().decode("ascii"))

        def opened():
            proj, area = self.fresh()
            for args in (["add", "c01"], ["add", "c02"], ["set", "budget", "100000"], ["set", "branch", "main"]):
                run(proj, args, stamp(11, 9))
            token = TOKEN_RE.findall(run(proj, ["start"], stamp(11, 10))[1])[0]
            run(proj, ["start", "--confirm", token], stamp(11, 10))
            run(proj, ["move", "c01", "doing"], stamp(11, 11))
            run(proj, ["move", "c01", "done"], stamp(11, 12))
            run(proj, ["move", "c02", "doing"], stamp(11, 12, 30))
            return proj, area

        proj, area = opened()
        before = self.file_bytes(os.path.join(area, "product.json"))
        code, out, err = run(proj, ["close"], stamp(11, 14))
        found = TOKEN_RE.findall(out)
        if code != 0 or len(found) != 1:
            problems.append("preview-refused")
            return problems
        if self.file_bytes(os.path.join(area, "product.json")) != before or os.path.exists(os.path.join(area, "sprints")):
            problems.append("preview-writes")
        info = module._prd_load(proj)
        digest = module._cards_digest(module._backlog_load(proj)["recs"])
        fakes = [("zero-token", ZERO)] + [("domain-" + d, module._digest(d, os.path.normcase(proj), info["sha"], info["state_etag"],
                                                                         digest)[:12]) for d in ("sprint-start", "clear", "plan", "prd")]
        for name, bad in fakes:
            if run(proj, ["close", "--confirm", bad], stamp(11, 14))[0] == 0 or state_of(area)["sprints"][0]["state"] != "open":
                problems.append(name)
        if run(proj, ["close", "--confirm", found[0]], stamp(11, 14))[0] != 0 or state_of(area)["sprints"][0]["state"] != "closed":
            problems.append("good-token-refused")
            return problems
        if not os.path.exists(os.path.join(area, "sprints", "s1.md")):
            problems.append("no-record")
        state = state_of(area)
        if (state["cards"]["c02"]["state"], state["cards"]["c02"]["id"], state["cards"]["c01"]["state"]) != ("backlog", "s1-c02-b", "done"):
            problems.append("carry-over")
        with open(os.path.join(area, "cards", "c02-b.md"), "rb") as f:
            lines = f.read().decode("utf-8").split("\n")
        if lines[8:11] != ["sprint: -", "status: Backlog", "branch: card/s1-c02-b"]:
            problems.append("mirror-not-written")
        if run(proj, ["close"], stamp(11, 15))[0] == 0:
            problems.append("closed-twice")
        # una tarjeta editada despues de la vista previa invalida la huella
        proj, area = opened()
        token = TOKEN_RE.findall(run(proj, ["close"], stamp(11, 14))[1])[0]
        path = os.path.join(area, "cards", "c03-c.md")
        raw = self.file_bytes(path)
        with open(path, "wb") as f:
            f.write(raw.replace(b"Login form", b"Login form2"))
        if run(proj, ["close", "--confirm", token], stamp(11, 14))[0] == 0 or state_of(area)["sprints"][0]["state"] != "open":
            problems.append("stale-card")
        # un registro que ya existe detiene la vista previa
        proj, area = opened()
        os.makedirs(os.path.join(area, "sprints"))
        with open(os.path.join(area, "sprints", "s1.md"), "wb") as f:
            f.write(b"mine")
        if run(proj, ["close"], stamp(11, 14))[0] == 0:
            problems.append("record-exists-ignored")
        # una tarjeta del sprint alterada bloquea el cierre
        proj, area = opened()
        path = os.path.join(area, "cards", "c02-b.md")
        raw = self.file_bytes(path)
        with open(path, "wb") as f:
            f.write(raw.replace(b"status: In Progress", b"status: Done"))
        if run(proj, ["close"], stamp(11, 14))[0] == 0:
            problems.append("altered-card-closes")
        return problems

    def test_the_close_behaviour_has_no_problem_and_each_mutant_has_one(self):
        self.assertEqual(self.close_scenario(sl_cli), [])
        mutants = {
            "domain-start": ('_digest("sprint-close", os.path.normcase(root)', '_digest("sprint-start", os.path.normcase(root)'),
            "domain-clear": ('_digest("sprint-close", os.path.normcase(root)', '_digest("clear", os.path.normcase(root)'),
            "blocked-cards": ('bad = set(k for k in members if k in an["cancel_blocked"] or k not in an["valid"])', "bad = set()"),
            "record-exists-ignored": ("    if existing is not None:\n        return _plan_result(False, 1, err=[MSG_SPRINT_RECORD_EXISTS % n])",
                                      "    if False:\n        return _plan_result(False, 1, err=[MSG_SPRINT_RECORD_EXISTS % n])"),
            "mirrors-not-written": ('        for key in carried:\n            rec = an["by_key"][key][0]', '        for key in []:\n            rec = an["by_key"][key][0]'),
            "token-without-the-cards": ('_digest("sprint-close", os.path.normcase(root), info["sha"] if info["sha"] is not None else "", info["state_etag"],\n                 _cards_digest(info["recs"]))[:12]',
                                        '_digest("sprint-close", os.path.normcase(root), info["sha"] if info["sha"] is not None else "", info["state_etag"],\n                 "")[:12]'),
        }
        for name, (old, new) in mutants.items():
            with self.subTest(mutant=name):
                variant = tc.load_variant(old, new)
                self.assertNotEqual(self.close_scenario(variant), [], name)

    def test_the_real_module_has_no_problem_and_each_mutant_has_one(self):
        self.assertEqual(self.scenario(sl_cli), [])
        self.assertEqual(self.race(sl_cli), [])
        mutants = {
            "domain-clear": ('_digest("sprint-start", os.path.normcase(root)', '_digest("clear", os.path.normcase(root)'),
            "domain-admit": ('_digest("sprint-start", os.path.normcase(root)', '_digest("admit", os.path.normcase(root)'),
            "token-without-the-cards": ('_digest("sprint-start", os.path.normcase(root), info["sha"] if info["sha"] is not None else "", info["state_etag"],\n                 _cards_digest(info["recs"]))[:12]', '_digest("sprint-start", os.path.normcase(root), info["sha"] if info["sha"] is not None else "", info["state_etag"],\n                 "")[:12]'),
            "token-without-the-state": ('"sprint-start", os.path.normcase(root), info["sha"] if info["sha"] is not None else "", info["state_etag"],', '"sprint-start", os.path.normcase(root), info["sha"] if info["sha"] is not None else "", "",'),
            "second-compare-removed": ('if not redo["ok"] or redo["plan"]["fp"] != token:\n        _say(MSG_SPRINT_CHANGED', 'if not redo["ok"] or False:\n        _say(MSG_SPRINT_CHANGED'),
            "budget-check-removed": ('    if state["config"]["budget_tokens"] is None:\n        return _plan_result(False, 1, err=[MSG_SPRINT_NO_BUDGET])',
                                     '    if False:\n        return _plan_result(False, 1, err=[MSG_SPRINT_NO_BUDGET])'),
            "blocked-cards-start": ('bad = set(k for k in committed if k in an["blocked"] or k not in an["valid"])', "bad = set()"),
            "blocked-card-added": ('    if key in blocking or key not in an["valid"]:\n        return _plan_result(False, 1, out=_problem_lines(an, set([key])), err=[MSG_SPRINT_BLOCKED % key])',
                                   '    if key not in an["valid"]:\n        return _plan_result(False, 1, out=_problem_lines(an, set([key])), err=[MSG_SPRINT_BLOCKED % key])'),
            "add-only-file-problems": ('blocking = an["cancel_blocked"] if action == "drop" else an["blocked"]', 'blocking = an["cancel_blocked"]'),
            "drop-any-problem": ('blocking = an["cancel_blocked"] if action == "drop" else an["blocked"]', 'blocking = an["blocked"]'),
            "mirror-not-written": ('(mirror_rel, new_card, rec["etag"])],\n                                       "done": done})', '],\n                                       "done": done})'),
        }
        for name, (old, new) in mutants.items():
            with self.subTest(mutant=name):
                variant = tc.load_variant(old, new)
                self.assertNotEqual(self.scenario(variant) + self.race(variant), [], name)


if __name__ == "__main__":
    unittest.main()
