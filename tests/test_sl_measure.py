"""Pruebas de `sl_cli sprint measure` (Fase 13A, T7; solo biblioteca estandar).

Caso A13 del plan docs/plans/2026-12-10-fase13-prd-y-flujo-del-producto.md (3.5, 3.6, 3.8, 3.9 y 3.12): llamadas dentro, fuera y a caballo de
la ventana de una tarjeta; intervalo abierto; suma exacta; `doubtful`; el lector que falla da exit 1 y no escribe (la medida sigue
siendo la anterior: sin medir); sin textos de transcripciones ni nombres en ninguna salida ni en product.json.
Decision de T7 (la contabilidad del presupuesto): `measure` de una tarjeta es ACUMULADA (todos sus intervalos) y `measured_tokens` del
sprint es lo medido EN ese sprint (las llamadas que caen en intervalos que empiezan despues de su inicio, de CUALQUIER tarjeta: tambien
las quitadas con drop o cancel y sin contar lo gastado en sprints anteriores por una tarjeta arrastrada). Solo `measured_tokens` cuenta
contra el presupuesto.
Cada prueba usa carpetas temporales con HOME y USERPROFILE temporales; las transcripciones son SINTETICAS (tests/usage_synth.py) bajo el
destino temporal, nunca el ~/.claude real. El archivo es ASCII y no lleva ningun nombre de agente como literal (esta en PARAMETRIZED de
tests/test_rename.py).
"""

import ast
import datetime
import os
import random
import re
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
sys.path.insert(0, HERE)
sys.path.insert(0, TOOLS)

import names as nm  # noqa: E402
import product_ref as pr  # noqa: E402
import sl_cli  # noqa: E402
import sl_product as sp  # noqa: E402
import test_sl_cli as tc  # noqa: E402
import test_sl_launcher as tl  # noqa: E402
import test_sl_sprint as ts  # noqa: E402
import test_sl_sprint_move as tm  # noqa: E402
import usage_synth as us  # noqa: E402

SECRET = "SECRETVALUE"
T0 = tm.T0
T1 = tm.T1
T2 = tm.T2
T3 = tm.T3
T4 = tm.T4
UTC = datetime.timezone.utc


def at(hour, minute=0, second=0):
    return "2099-01-01T%02d:%02d:%02dZ" % (hour, minute, second)


def dt(text):
    return datetime.datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)


def mcall(start, end=None, inp=10, out=5, cw=2, cr=3, requests=1, doubtful=False):
    """Una llamada ya reducida a lo que usa la medida (sl_cli._MeasureCall)."""
    return sl_cli._MeasureCall(dt(start), None if end is None else dt(end), inp, out, cw, cr, requests, doubtful)


class Base(tm.Base):
    def setUp(self):
        super().setUp()
        # claude_dir de usage_synth == el destino temporal (--target)
        self.tree = us.Tree(self.tmp, claude_name="dest")
        self.folder = us.folder_name_for(self.proj)
        self.calls_written = 0

    def put_call(self, start, end, inp=10, out=5, cw=2, cr=3, version=None, usage_value="default", session="sess"):
        """Un subagente sintetico (un archivo) con una linea al inicio y otra al final; los ids son unicos."""
        self.calls_written += 1
        n = self.calls_written
        kw = {} if version is None else {"version": version}
        use = us.usage(inp=inp, out=out, cache_w=cw, cache_r=cr) if usage_value == "default" else usage_value
        items = [us.user(start, **kw), us.assistant("msg-%d" % n, end, usage_value=use, **kw)]
        self.tree.subagent(self.folder, session, "a%d" % n, items)

    def run_measure(self, now=T4):
        return self.sin_process(sl_cli, ["measure"], None, now)

    def card_measure(self, key):
        return self.read_state()["cards"][key]["measure"]

    def sprint_tokens(self, index=0):
        return self.read_state()["sprints"][index]["measured_tokens"]

    def window_scenario(self):
        """c01 en doing de 01:00 a 02:00 (sprint abierto a las 00:00) y unas llamadas alrededor."""
        self.opened()
        self.assertEqual(self.mv("c01", "doing", at(1))[0], 0)
        self.assertEqual(self.mv("c01", "done", at(2))[0], 0)


# ---------------------------------------------------------------------------------------------------------------
# la suma (funcion pura)
# ---------------------------------------------------------------------------------------------------------------

def base_state(intervals, started=T0, extra_cards=None):
    """Un estado con el sprint 1 abierto desde `started` y una tarjeta c01 con esos intervalos (lista de pares de texto)."""
    state = pr.state_dict()
    state["cards"] = {"c01": {"slug": "a", "state": "done", "sprint": 1, "points": 3, "id": "s1-c01-a", "intervals": intervals,
                              "measure": None, "release": None}}
    state["cards"].update(extra_cards or {})
    state["sprints"] = [pr.sprint_dict(n=1, state="open", started=started, committed=["c01"], points_committed=3, budget_tokens=100)]
    return state


class A13PureSum(unittest.TestCase):
    def compute(self, state, calls, now=T4):
        return sl_cli._measure_compute(state, calls, now)

    def test_a_call_inside_outside_and_straddling_the_window(self):
        state = base_state([[at(1), at(2)]])
        calls = [mcall(at(0, 30), at(0, 40)),                     # antes: no
                 mcall(at(1, 10), at(1, 20)),                     # dentro: si
                 mcall(at(1, 50), at(2, 10)),                     # empieza dentro y termina fuera: si (cuenta por su inicio)
                 mcall(at(0, 50), at(1, 10)),                     # empieza antes de la ventana: no
                 mcall(at(2, 0), at(2, 5)),                       # justo en el fin (semiabierto): no
                 mcall(at(1, 0), at(1, 5)),                       # justo en el inicio: si
                 mcall(at(3, 0), at(3, 5))]                       # despues: no
        per_card, tokens = self.compute(state, calls)
        self.assertEqual(per_card["c01"], pr.measure_dict(input_tokens=30, output_tokens=15, cache_creation_tokens=6,
                                                           cache_read_tokens=9, requests=3, calls=3, agent_seconds=600 + 1200 + 300,
                                                           wall_seconds=3600, doubtful=0))
        self.assertEqual(tokens, 60)

    def test_an_open_interval_counts_until_now(self):
        state = base_state([[at(1), None]])
        state["cards"]["c01"].update(state="doing")
        calls = [mcall(at(1, 30), at(1, 40)), mcall(at(2, 30), at(2, 40)), mcall(at(3, 30), at(3, 40))]
        per_card, tokens = self.compute(state, calls, now=at(3))
        self.assertEqual((per_card["c01"]["calls"], per_card["c01"]["wall_seconds"], tokens), (2, 7200, 40))
        # una llamada que empieza en el instante exacto de ahora ya no cabe (semiabierto)
        per_card, tokens = self.compute(state, [mcall(at(3), at(3, 1))], now=at(3))
        self.assertEqual((per_card["c01"]["calls"], tokens), (0, 0))

    def test_several_intervals_and_exact_sums(self):
        state = base_state([[at(1), at(2)], [at(5), at(6)]])
        calls = [mcall(at(1, 10), at(1, 11), inp=1, out=2, cw=3, cr=4, requests=2),
                 mcall(at(5, 10), at(5, 12), inp=10, out=20, cw=30, cr=40, requests=5),
                 mcall(at(3, 0), at(3, 1), inp=1000)]
        per_card, tokens = self.compute(state, calls, now=at(9))
        self.assertEqual(per_card["c01"], pr.measure_dict(input_tokens=11, output_tokens=22, cache_creation_tokens=33,
                                                           cache_read_tokens=44, requests=7, calls=2, agent_seconds=60 + 120,
                                                           wall_seconds=7200, doubtful=0))
        self.assertEqual(tokens, 110)

    def test_doubtful_calls_are_counted_and_still_add_tokens(self):
        state = base_state([[at(1), at(2)]])
        per_card, tokens = self.compute(state, [mcall(at(1, 1), at(1, 2), doubtful=True), mcall(at(1, 3), at(1, 4))])
        self.assertEqual((per_card["c01"]["doubtful"], per_card["c01"]["calls"], tokens), (1, 2, 40))

    def test_a_call_without_an_end_adds_no_agent_time(self):
        state = base_state([[at(1), at(2)]])
        per_card, tokens = self.compute(state, [mcall(at(1, 1), None)])
        self.assertEqual((per_card["c01"]["calls"], per_card["c01"]["agent_seconds"]), (1, 0))

    def test_a_card_without_intervals_has_no_measure_entry(self):
        extra = {"c02": {"slug": "b", "state": "backlog", "sprint": None, "points": None, "id": None, "intervals": [],
                         "measure": None, "release": None}}
        state = base_state([[at(1), at(2)]], extra_cards=extra)
        per_card, _ = self.compute(state, [])
        self.assertEqual(sorted(per_card), ["c01"])
        self.assertEqual(per_card["c01"]["calls"], 0)
        self.assertEqual(per_card["c01"]["wall_seconds"], 3600)

    def test_the_sprint_counts_only_intervals_inside_its_window_and_every_card(self):
        # c01 tiene un intervalo del sprint anterior (00:10 a 00:20) y otro de este (01:00 a 02:00); c02 fue quitada pero tiene el suyo
        extra = {"c02": {"slug": "b", "state": "backlog", "sprint": None, "points": None, "id": "s2-c02-b",
                         "intervals": [[at(2, 10), at(2, 20)]], "measure": None, "release": None}}
        state = base_state([[at(0, 10), at(0, 20)], [at(1), at(2)]], started=at(1), extra_cards=extra)
        calls = [mcall(at(0, 11), at(0, 12), inp=100), mcall(at(1, 30), at(1, 31), inp=1), mcall(at(2, 15), at(2, 16), inp=1000)]
        per_card, tokens = self.compute(state, calls, now=at(9))
        self.assertEqual(per_card["c01"]["input_tokens"], 101)        # acumulada: los dos intervalos
        self.assertEqual(per_card["c02"]["input_tokens"], 1000)
        self.assertEqual(tokens, (1 + 5 + 2 + 3) + (1000 + 5 + 2 + 3))   # el sprint: solo desde su inicio, de las dos tarjetas

    def test_overlapping_intervals_of_two_cards_count_a_call_once_for_the_sprint(self):
        extra = {"c02": {"slug": "b", "state": "done", "sprint": 1, "points": 2, "id": "s1-c02-b", "intervals": [[at(1, 30), at(2, 30)]],
                         "measure": None, "release": None}}
        state = base_state([[at(1), at(2)]], extra_cards=extra)
        per_card, tokens = self.compute(state, [mcall(at(1, 40), at(1, 41))])
        self.assertEqual((per_card["c01"]["calls"], per_card["c02"]["calls"], tokens), (1, 1, 20))

    def test_against_an_independent_reference_with_random_data(self):
        rng = random.Random(7)
        for round_ in range(25):
            minute = lambda m: at(m // 60, m % 60)
            starts = sorted(rng.sample(range(0, 1400, 10), 6))
            intervals = [[minute(starts[0]), minute(starts[1])], [minute(starts[2]), minute(starts[3])], [minute(starts[4]), None]]
            sprint_start = rng.choice([0, starts[2], starts[4]])
            state = base_state(intervals, started=minute(sprint_start))
            state["cards"]["c01"]["state"] = "doing"
            now = 1430
            calls = []
            for _ in range(40):
                s = rng.randrange(0, 1430)
                calls.append(mcall(minute(s), minute(s + rng.randrange(0, 9)), inp=rng.randrange(0, 50), out=rng.randrange(0, 50),
                                   cw=rng.randrange(0, 50), cr=rng.randrange(0, 50), requests=rng.randrange(1, 4),
                                   doubtful=rng.random() < 0.3))
            spans = [(starts[0], starts[1]), (starts[2], starts[3]), (starts[4], now)]
            want_tokens = 0
            want = dict((name, 0) for name in pr.MEASURE_KEYS)
            for call, s_min in zip(calls, [int((c.start - dt(at(0))).total_seconds() // 60) for c in calls]):
                hit = [(a, b) for a, b in spans if a <= s_min < b]
                if not hit:
                    continue
                total = call.input_tokens + call.output_tokens + call.cache_creation_tokens + call.cache_read_tokens
                want["input_tokens"] += call.input_tokens
                want["output_tokens"] += call.output_tokens
                want["cache_creation_tokens"] += call.cache_creation_tokens
                want["cache_read_tokens"] += call.cache_read_tokens
                want["requests"] += call.requests
                want["calls"] += 1
                want["doubtful"] += 1 if call.doubtful else 0
                want["agent_seconds"] += int((call.end - call.start).total_seconds())
                if any(a >= sprint_start for a, b in hit):
                    want_tokens += total
            want["wall_seconds"] = sum((b - a) * 60 for a, b in spans)
            per_card, tokens = self.compute(state, calls, now=minute(now))
            self.assertEqual(per_card["c01"], want, round_)
            self.assertEqual(tokens, want_tokens, round_)

    def test_the_output_is_a_state_next_state_accepts(self):
        state = base_state([[at(1), at(2)]])
        per_card, tokens = self.compute(state, [mcall(at(1, 1), at(1, 2))])
        out = sp.next_state(state, "measure", measures=per_card, sprint_tokens=tokens)
        self.assertEqual(sp.validate_state(out), [])


# ---------------------------------------------------------------------------------------------------------------
# de punta a punta con transcripciones sinteticas
# ---------------------------------------------------------------------------------------------------------------

class A13EndToEnd(Base):
    def test_calls_inside_outside_and_straddling_the_window_with_the_real_reader(self):
        self.window_scenario()
        self.put_call(at(0, 30), at(0, 40))                     # antes
        self.put_call(at(1, 10), at(1, 20))                     # dentro
        self.put_call(at(1, 50), at(2, 10))                     # a caballo del fin: cuenta por su inicio
        self.put_call(at(0, 50), at(1, 10))                     # a caballo del inicio: no
        self.put_call(at(2, 30), at(2, 40))                     # despues
        code, out, err = self.run_measure()
        self.assertEqual((code, err), (0, ""), out)
        measure = self.card_measure("c01")
        self.assertEqual(measure["calls"], 2, measure)
        self.assertEqual((measure["input_tokens"], measure["output_tokens"], measure["cache_creation_tokens"], measure["cache_read_tokens"]),
                         (20, 10, 4, 6))
        self.assertEqual((measure["requests"], measure["wall_seconds"], measure["agent_seconds"], measure["doubtful"]), (2, 3600, 600 + 1200, 0))
        self.assertEqual(self.sprint_tokens(), 40)
        self.assertIsNone(self.card_measure("c02"))
        self.assertEqual(sp.validate_state(self.read_state()), [])
        self.assertIn("Guardado: docs/product/product.json", out)
        self.assertNotIn("Guardado: docs/product/cards", out)      # solo product.json: ninguna linea espejo cambia
        self.assertEqual(self.problems(self.board()), [])

    def test_a_call_with_an_inherited_prefix_counts_for_the_card_of_its_real_start(self):
        # c01 en doing 01:00-02:00; c02 en doing 03:00-04:00. La llamada empieza a las 03:10 pero su
        # transcripcion trae lineas `attachment` heredadas de las 01:30 (ventana de c01).
        self.opened()
        self.assertEqual(self.mv("c01", "doing", at(1))[0], 0)
        self.assertEqual(self.mv("c01", "done", at(2))[0], 0)
        self.assertEqual(self.mv("c02", "doing", at(3))[0], 0)
        self.assertEqual(self.mv("c02", "done", at(4))[0], 0)
        self.calls_written += 1
        n = self.calls_written
        items = [{"type": "attachment", "timestamp": at(1, 30), "attachment": {"type": "queued_command"}},
                 {"type": "attachment", "timestamp": at(1, 31), "attachment": {"type": "queued_command"}},
                 us.user(at(3, 10)),
                 us.assistant("msg-%d" % n, at(3, 20), usage_value=us.usage(inp=10, out=5, cache_w=2, cache_r=3))]
        self.tree.subagent(self.folder, "sess", "a%d" % n, items)
        code, out, err = self.run_measure(at(5))
        self.assertEqual((code, err), (0, ""), out)
        self.assertEqual(self.card_measure("c02")["calls"], 1)
        self.assertEqual(self.card_measure("c02")["agent_seconds"], 600)
        self.assertEqual(self.card_measure("c01")["calls"], 0)

    def test_an_open_interval_counts_until_now(self):
        self.opened()
        self.assertEqual(self.mv("c01", "doing", at(1))[0], 0)
        self.put_call(at(1, 10), at(1, 20))
        self.put_call(at(3, 10), at(3, 20))
        code, out, err = self.run_measure(at(3))
        self.assertEqual((code, err), (0, ""), out)
        measure = self.card_measure("c01")
        self.assertEqual((measure["calls"], measure["wall_seconds"]), (1, 7200))
        self.assertEqual(self.sprint_tokens(), 20)

    def test_a_doubtful_version_is_counted_and_warned(self):
        self.window_scenario()
        self.put_call(at(1, 10), at(1, 20), version="2.1.320")
        self.put_call(at(1, 30), at(1, 40))
        code, out, err = self.run_measure()
        self.assertEqual((code, err), (0, ""), out)
        measure = self.card_measure("c01")
        self.assertEqual((measure["doubtful"], measure["calls"]), (1, 2))
        self.assertIn("Aviso: 1 llamadas en rango de version dudoso", out)

    def test_a_call_without_usage_is_not_counted(self):
        self.window_scenario()
        self.put_call(at(1, 10), at(1, 20), usage_value=None)
        self.put_call(at(1, 30), at(1, 40))
        self.assertEqual(self.run_measure()[0], 0)
        self.assertEqual(self.card_measure("c01")["calls"], 1)

    def test_measuring_again_the_same_data_changes_nothing_and_writes_nothing(self):
        self.window_scenario()
        self.put_call(at(1, 10), at(1, 20))
        self.assertEqual(self.run_measure()[0], 0)
        before = self.snap()
        code, out, err = self.run_measure()
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn(sl_cli.MSG_MEASURE_SAME, out)
        self.assertNotIn("Guardado", out)
        self.assertEqual(self.snap(), before)

    def test_a_new_measure_replaces_the_last_one_and_does_not_add_to_it(self):
        self.window_scenario()
        self.put_call(at(1, 10), at(1, 20))
        self.run_measure()
        self.put_call(at(1, 30), at(1, 40))
        self.run_measure()
        self.assertEqual((self.card_measure("c01")["calls"], self.sprint_tokens()), (2, 40))
        self.run_measure()
        self.assertEqual((self.card_measure("c01")["calls"], self.sprint_tokens()), (2, 40))

    def test_nothing_of_a_transcript_a_path_or_an_agent_leaves(self):
        self.window_scenario()
        markers = us.ALL_MARKERS
        items = [us.user(at(1, 10), text=us.M_PROMPT), us.assistant("msg-x", at(1, 20), blocks=[us.text_block(us.M_CONTENT)])]
        # el meta por defecto de usage_synth trae un nombre de agente (anterior) y un texto de descripcion: ninguno puede salir
        self.tree.subagent(self.folder, "sess", "zz", items)
        self.put_call(at(1, 30), at(1, 40))
        code, out, err = self.run_measure()
        self.assertEqual((code, err), (0, ""), out)
        scope = [l for l in out.splitlines() if l.startswith("Alcance:")]
        self.assertEqual(scope, ["Alcance: proyecto " + sl_cli.visible_escapes(self.proj)])
        text = "\n".join(l for l in out.splitlines() if not l.startswith("Alcance:")) + err + self.file_bytes(self.state_path).decode("ascii")
        for marker in markers + tuple(nm.LEGACY) + tuple(nm.ROLES) + (self.tmp, self.folder, "sess", "agent-", "claude", "projects"):
            self.assertNotIn(marker, text, marker)
        self.assertNotIn(self.target, text)
        self.assertNotIn("Traceback", text)

    def test_a_hostile_session_name_and_folder_name_do_not_leak(self):
        self.window_scenario()
        self.put_call(at(1, 30), at(1, 40), session=us.M_SESSION)
        code, out, err = self.run_measure()
        self.assertEqual((code, err), (0, ""), out)
        self.assertNotIn(us.M_SESSION, out + err + self.file_bytes(self.state_path).decode("ascii"))

    def test_only_the_project_folder_is_read(self):
        self.window_scenario()
        self.put_call(at(1, 30), at(1, 40))
        other = os.path.join(self.tmp, "other-project")
        os.makedirs(other)
        self.tree.subagent(us.folder_name_for(other), "sess", "other", [us.user(at(1, 31)), us.assistant("msg-o", at(1, 32))])
        self.assertEqual(self.run_measure()[0], 0)
        self.assertEqual(self.card_measure("c01")["calls"], 1)


# ---------------------------------------------------------------------------------------------------------------
# el lector que falla
# ---------------------------------------------------------------------------------------------------------------

class A13ReaderFails(Base):
    def assert_unmeasured(self, code, out, err, before):
        self.assertEqual(code, 1, out)
        self.assertIn(sl_cli.MSG_MEASURE_UNREADABLE, err)
        self.assertNotIn("Guardado", out)
        self.assertEqual(self.snap(), before)
        self.assertNotIn(self.tmp, self.without_scope(out) + err)
        self.assertNotIn("Traceback", out + err)

    def without_scope(self, out):
        """La salida sin la linea `Alcance:` (la unica ruta que sale sin --show-paths: la del proyecto)."""
        return "\n".join(l for l in out.splitlines() if not l.startswith("Alcance:"))

    def test_a_missing_projects_folder_is_unmeasured_exit_1_and_writes_nothing(self):
        self.window_scenario()
        os.rmdir(self.tree.projects)
        before = self.snap()
        code, out, err = self.run_measure()
        self.assert_unmeasured(code, out, err, before)
        self.assertIsNone(self.card_measure("c01"))
        self.assertIsNone(self.sprint_tokens())

    def test_the_reader_errors_are_unmeasured(self):
        import usage_report
        self.window_scenario()
        self.put_call(at(1, 10), at(1, 20))
        self.assertEqual(self.run_measure()[0], 0)
        before = self.snap()
        for exc in (usage_report.SchemaError("detalle " + SECRET), usage_report.EnvError("detalle " + SECRET), OSError(SECRET),
                    ValueError(SECRET), MemoryError()):
            with self.subTest(exc=type(exc).__name__):
                with mock.patch.object(usage_report, "read_calls", side_effect=exc):
                    code, out, err = self.run_measure()
                self.assert_unmeasured(code, out, err, before)
                self.assertNotIn(SECRET, out + err)
        # la ultima medida buena sigue ahi
        self.assertEqual(self.card_measure("c01")["calls"], 1)

    def test_too_many_damaged_files_is_unmeasured(self):
        self.window_scenario()
        for n in range(3):
            self.tree.subagent(self.folder, "sess", "bad%d" % n, ["{ esto no es json", "tampoco"], final_newline=True)
        before = self.snap()
        code, out, err = self.run_measure()
        self.assert_unmeasured(code, out, err, before)

    def test_an_unmeasured_sprint_can_still_move_cards(self):
        self.window_scenario()
        self.assertEqual(self.mv("c01", "todo", at(3))[0], 0)
        os.rmdir(self.tree.projects)
        self.assertEqual(self.run_measure(at(4))[0], 1)
        self.assertEqual(self.mv("c02", "doing", at(4))[0], 0)
        self.assertEqual(self.mv("c02", "done", at(5))[0], 0)
        self.close_sprint(at(6))
        self.assertEqual(self.read_state()["sprints"][0]["state"], "closed")

    def test_nothing_is_read_without_a_state_or_an_open_sprint(self):
        calls = []
        with mock.patch.object(sl_cli, "_measure_read", side_effect=lambda *a: calls.append(a)):
            self.put_prd()
            code, out, err = self.run_measure()
            self.assertEqual(code, 1, out)
            self.assertIn(sl_cli.MSG_SPRINT_NO_STATE, err)
            self.three()
            code, out, err = self.run_measure()
            self.assertEqual(code, 1, out)
            self.assertIn(sl_cli.MSG_SPRINT_NOT_OPEN, err)
            self.assertEqual(self.sp_run(["add", "c01"])[0], 0)        # en planificacion
            code, out, err = self.run_measure()
            self.assertEqual(code, 1, out)
            self.assertIn(sl_cli.MSG_SPRINT_NOT_OPEN, err)
            self.opened()
            self.close_sprint(T3)                                       # cerrado
            code, out, err = self.run_measure(T4)
            self.assertEqual(code, 1, out)
            self.assertIn(sl_cli.MSG_SPRINT_NOT_OPEN, err)
        self.assertEqual(calls, [])

    def test_the_conflict_when_product_json_changes_while_reading_writes_nothing(self):
        self.window_scenario()
        self.put_call(at(1, 10), at(1, 20))
        real = sl_cli._measure_read
        path = self.state_path

        def edited(target, root):
            result = real(target, root)
            with open(path, "ab") as f:
                f.write(b" ")
            return result
        before = self.file_bytes(path)
        with mock.patch.object(sl_cli, "_measure_read", edited):
            code, out, err = self.run_measure()
        self.assertEqual(code, 1, out)
        self.assertNotIn("Guardado", out)
        self.assertEqual(self.file_bytes(path), before + b" ")


# ---------------------------------------------------------------------------------------------------------------
# el presupuesto: solo lo gastado en ESE sprint (decision de T7)
# ---------------------------------------------------------------------------------------------------------------

class A13BudgetPerSprint(Base):
    def test_the_measured_tokens_are_what_the_budget_refusal_reads(self):
        self.opened()
        self.assertEqual(self.sp_run(["set", "budget", "40"])[0], 0)
        self.assertEqual(self.mv("c01", "doing", at(1))[0], 0)
        self.put_call(at(1, 10), at(1, 20))                    # 20 tokens
        self.put_call(at(1, 30), at(1, 40))                    # 40 en total: igual al presupuesto
        self.assertEqual(self.run_measure(at(1, 50))[0], 0)
        self.assertEqual(self.sprint_tokens(), 40)
        self.assertEqual(self.mv("c01", "done", at(2))[0], 0)
        before = self.snap()
        code, out, err = self.mv("c02", "doing", at(3))
        self.assertEqual(code, 1, out)
        self.assertIn(sp.MESSAGES["budget_exhausted"], err)
        self.assertEqual(self.snap(), before)
        # subirlo desbloquea; con menos gasto que el presupuesto se permite
        self.assertEqual(self.sp_run(["set", "budget", "41"], at(3))[0], 0)
        self.assertEqual(self.mv("c02", "doing", at(3))[0], 0)

    def test_the_budget_is_exhausted_warning_in_the_measure_output(self):
        self.opened()
        self.assertEqual(self.sp_run(["set", "budget", "10"])[0], 0)
        self.assertEqual(self.mv("c01", "doing", at(1))[0], 0)
        self.put_call(at(1, 10), at(1, 20))
        code, out, err = self.run_measure(at(1, 50))
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn(sl_cli.MSG_MEASURE_EXHAUSTED, out)

    def test_a_card_dropped_after_being_measured_keeps_counting(self):
        self.opened()
        self.assertEqual(self.sp_run(["set", "budget", "20"])[0], 0)
        self.assertEqual(self.mv("c01", "doing", at(1))[0], 0)
        self.put_call(at(1, 10), at(1, 20))
        self.assertEqual(self.mv("c01", "todo", at(2))[0], 0)
        self.assertEqual(self.sp_run(["drop", "c01"], at(2, 10))[0], 0)
        self.assertEqual(self.run_measure(at(3))[0], 0)
        self.assertEqual(self.sprint_tokens(), 20)
        self.assertEqual(self.card_measure("c01")["calls"], 1)       # la tarjeta quitada conserva su medida acumulada
        self.assertEqual(self.mv("c02", "doing", at(4))[0], 1)       # y sus tokens siguen contando: el sprint esta agotado

    def test_a_card_cancelled_after_being_measured_keeps_counting(self):
        self.opened()
        self.assertEqual(self.sp_run(["set", "budget", "20"])[0], 0)
        self.assertEqual(self.mv("c01", "doing", at(1))[0], 0)
        self.put_call(at(1, 10), at(1, 20))
        self.assertEqual(self.mv("c01", "todo", at(2))[0], 0)
        code, out, err = self.tc_cancel("c01", at(2, 10))
        self.assertEqual(code, 0, out + err)
        self.assertEqual(self.run_measure(at(3))[0], 0)
        self.assertEqual(self.sprint_tokens(), 20)
        self.assertEqual(self.mv("c02", "doing", at(4))[0], 1)

    def tc_cancel(self, key, now):
        token = ts.TOKEN_RE.findall(self.bcli("cancel", key)[1])[0]
        return self.bcli("cancel", key, "--confirm", token)

    def test_a_carried_card_does_not_bring_the_tokens_of_the_old_sprint(self):
        self.opened()
        self.assertEqual(self.mv("c01", "doing", at(1))[0], 0)
        self.put_call(at(1, 10), at(1, 20))                    # sprint 1: 20 tokens
        self.assertEqual(self.run_measure(at(1, 30))[0], 0)
        self.assertEqual(self.sprint_tokens(0), 20)
        self.close_sprint(at(2))                               # c01 vuelve a backlog con su ID, su rama y su medida
        card = self.read_state()["cards"]["c01"]
        self.assertEqual((card["state"], card["id"], card["measure"]["calls"]), ("backlog", "s1-c01-a", 1))
        for key in ("c01", "c02"):
            self.assertEqual(self.sp_run(["add", key], at(3))[0], 0)
        self.assertEqual(self.sp_run(["set", "budget", "10"], at(3))[0], 0)     # menos que lo que costo c01 en el sprint 1
        self.start_at(at(3))
        self.assertIsNone(self.sprint_tokens(1))
        self.assertEqual(self.mv("c02", "doing", at(4))[0], 0)                 # el sprint 2 NO nace agotado
        self.assertEqual(self.mv("c02", "done", at(4, 10))[0], 0)
        self.assertEqual(self.run_measure(at(5))[0], 0)
        self.assertEqual(self.sprint_tokens(1), 0)
        self.assertEqual(self.sprint_tokens(0), 20)                            # el sprint cerrado conserva lo suyo
        self.assertEqual(self.card_measure("c01")["calls"], 1)                 # la medida de la tarjeta sigue acumulada
        # c01 se trabaja en el sprint 2: gasta 20 mas; el sprint 2 cuenta 20, la tarjeta 40 y el sprint 1 sigue en 20
        self.assertEqual(self.mv("c01", "doing", at(6))[0], 0)
        self.put_call(at(6, 10), at(6, 20))
        self.assertEqual(self.run_measure(at(7))[0], 0)
        self.assertEqual((self.sprint_tokens(1), self.sprint_tokens(0)), (20, 20))
        self.assertEqual(self.card_measure("c01")["calls"], 2)
        self.assertEqual(self.card_measure("c01")["input_tokens"], 20)
        self.assertEqual(self.mv("c01", "done", at(8))[0], 0)
        self.assertEqual(self.mv("c01", "todo", at(8, 1))[0], 0)
        self.assertEqual(self.mv("c01", "doing", at(8, 2))[0], 1)             # 20 >= 10: ahora si agotado, por lo gastado EN este sprint

    def test_the_cards_cumulative_measure_never_counts_for_the_budget(self):
        self.opened()
        state = self.read_state()
        state["cards"]["c01"]["measure"] = pr.measure_dict(input_tokens=10 ** 9)
        self.put_state(state)
        self.sync_mirrors()
        self.assertEqual(self.mv("c01", "doing", at(1))[0], 0)

    def test_the_four_token_fields_count_and_requests_calls_and_seconds_do_not(self):
        self.window_scenario()
        self.put_call(at(1, 10), at(1, 20), inp=1, out=2, cw=3, cr=4)
        self.put_call(at(1, 30), at(1, 40), inp=0, out=0, cw=0, cr=0)       # requests y calls suben, los tokens no
        self.assertEqual(self.run_measure()[0], 0)
        self.assertEqual(self.sprint_tokens(), 10)
        measure = self.card_measure("c01")
        self.assertEqual((measure["calls"], measure["requests"]), (2, 2))
        self.assertGreater(measure["agent_seconds"] + measure["wall_seconds"], 10)


# ---------------------------------------------------------------------------------------------------------------
# ronda de correcciones de T7: monotonia, solo tarjetas vivas, lector, aviso dudoso, rendimiento y tope
# ---------------------------------------------------------------------------------------------------------------

class A13PureCorrections(unittest.TestCase):
    def test_a_card_whose_intervals_all_ended_before_the_sprint_is_not_recomputed(self):
        extra = {"c02": {"slug": "b", "state": "done", "sprint": None, "points": 2, "id": "s0-c02-b", "intervals": [[at(0, 10), at(0, 20)]],
                         "measure": pr.measure_dict(input_tokens=77, calls=1), "release": None}}
        state = base_state([[at(1), at(2)]], started=at(1), extra_cards=extra)
        per_card, tokens = sl_cli._measure_compute(state, [mcall(at(0, 11), at(0, 12), inp=100), mcall(at(1, 5), at(1, 6))], at(9))
        self.assertEqual(sorted(per_card), ["c01"])
        self.assertEqual(tokens, 20)
        # un intervalo que termina justo en el inicio del sprint tampoco se recalcula; uno abierto o que lo pasa, si
        for end, recomputed in ((at(1), False), (at(1, 0, 1), True), (None, True)):
            with self.subTest(end=end):
                extra["c02"]["intervals"] = [[at(0, 50), end]]
                per_card, _ = sl_cli._measure_compute(state, [], at(9))
                self.assertEqual("c02" in per_card, recomputed)

    def test_the_doubtful_warning_counts_the_calls_of_the_sprint_once(self):
        extra = {"c02": {"slug": "b", "state": "done", "sprint": 1, "points": 2, "id": "s1-c02-b", "intervals": [[at(1, 30), at(2, 30)]],
                         "measure": None, "release": None}}
        state = base_state([[at(0, 10), at(0, 20)], [at(1), at(2)]], started=at(1), extra_cards=extra)
        calls = [mcall(at(0, 11), at(0, 12), doubtful=True),       # sprint anterior: no
                 mcall(at(1, 40), at(1, 41), doubtful=True),       # en dos tarjetas solapadas: una vez
                 mcall(at(1, 10), at(1, 11)),
                 mcall(at(2, 20), at(2, 21), doubtful=True)]       # solo c02
        indexes = sl_cli._measure_sprint_calls(state, calls, at(9))
        self.assertEqual(indexes, [1, 2, 3])
        self.assertEqual(sum(1 for i in indexes if calls[i].doubtful), 2)

    def test_the_agent_seconds_round_half_up(self):
        state = base_state([[at(1), at(2)]])
        for half, want in ((0.5, 1), (1.5, 2), (2.5, 3), (0.4, 0)):
            with self.subTest(half=half):
                end = dt(at(1, 1)) + datetime.timedelta(seconds=half)
                call = sl_cli._MeasureCall(dt(at(1, 1)), end, 1, 1, 1, 1, 1, False)
                per_card, _ = sl_cli._measure_compute(state, [call], at(9))
                self.assertEqual(per_card["c01"]["agent_seconds"], want)

    def test_a_huge_sum_is_capped_and_still_a_valid_state(self):
        state = base_state([[at(1), at(2)]])
        big = sp.MEASURE_MAX
        calls = [mcall(at(1, 1), at(1, 2), inp=big, out=big, cw=big, cr=big, requests=big), mcall(at(1, 3), at(1, 4), inp=big)]
        per_card, tokens = sl_cli._measure_compute(state, calls, at(9))
        self.assertTrue(all(0 <= per_card["c01"][name] <= sp.MEASURE_MAX for name in sp.MEASURE_KEYS), per_card)
        self.assertEqual((per_card["c01"]["input_tokens"], tokens), (sp.MEASURE_MAX, sp.MEASURE_MAX))
        out = sp.next_state(state, "measure", measures=per_card, sprint_tokens=tokens)
        self.assertEqual(sp.validate_state(out), [])

    def test_thousands_of_intervals_and_calls_finish_quickly(self):
        import time
        base = dt(at(0))
        stamp = lambda n: (base + datetime.timedelta(seconds=n)).strftime("%Y-%m-%dT%H:%M:%SZ")
        intervals = [[stamp(2 * n), stamp(2 * n + 1)] for n in range(3000)]
        state = base_state(intervals, started=stamp(0))
        calls = [sl_cli._MeasureCall(base + datetime.timedelta(seconds=n // 2, microseconds=(n % 2) * 100), None, 1, 1, 1, 1, 1, False)
                 for n in range(20000)]
        began = time.monotonic()
        per_card, tokens = sl_cli._measure_compute(state, calls, stamp(7000))
        spent = time.monotonic() - began
        self.assertLess(spent, 5.0)
        self.assertEqual(per_card["c01"]["calls"], 6000)       # dos llamadas empiezan dentro de cada intervalo de un segundo
        self.assertEqual(tokens, 6000 * 4)
        self.assertEqual(per_card["c01"]["wall_seconds"], 3000)


class A13Corrections(Base):
    def measured_once(self):
        self.window_scenario()
        self.put_call(at(1, 10), at(1, 20))
        self.assertEqual(self.run_measure()[0], 0)
        self.assertEqual((self.card_measure("c01")["calls"], self.sprint_tokens()), (1, 20))

    def test_deleted_transcripts_do_not_lower_anything_and_warn(self):
        import shutil
        self.measured_once()
        shutil.rmtree(self.tree.projects)
        os.makedirs(self.tree.projects)
        before = self.snap()
        code, out, err = self.run_measure()
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn(sl_cli.MSG_MEASURE_LOWER, out)
        self.assertIn(sl_cli.MSG_MEASURE_SAME, out)
        self.assertNotIn("Guardado", out)
        self.assertEqual(self.snap(), before)
        self.assertEqual((self.card_measure("c01")["calls"], self.sprint_tokens()), (1, 20))

    def test_another_clone_with_an_empty_list_does_not_zero_the_measure(self):
        self.measured_once()
        before = self.snap()
        with mock.patch.object(sl_cli, "_measure_read", return_value=[]):
            code, out, err = self.run_measure()
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn(sl_cli.MSG_MEASURE_LOWER, out)
        self.assertEqual(self.snap(), before)

    def test_a_partial_read_keeps_the_maximum_per_field_and_still_saves_the_growth(self):
        self.measured_once()
        self.put_call(at(1, 30), at(1, 40))
        with mock.patch.object(sl_cli, "_measure_read", return_value=[mcall(at(1, 10), at(1, 20)), mcall(at(1, 30), at(1, 40))]):
            code, out, err = self.run_measure()
        self.assertEqual((code, err), (0, ""), out)
        self.assertNotIn(sl_cli.MSG_MEASURE_LOWER, out)
        self.assertEqual((self.card_measure("c01")["calls"], self.sprint_tokens()), (2, 40))
        with mock.patch.object(sl_cli, "_measure_read", return_value=[mcall(at(1, 10), at(1, 20))]):
            code, out, err = self.run_measure()
        self.assertEqual(code, 0, out)
        self.assertIn(sl_cli.MSG_MEASURE_LOWER, out)
        self.assertEqual((self.card_measure("c01")["calls"], self.sprint_tokens()), (2, 40))

    def test_the_budget_barrier_cannot_be_opened_by_losing_the_transcripts(self):
        import shutil
        self.opened()
        self.assertEqual(self.sp_run(["set", "budget", "20"])[0], 0)
        self.assertEqual(self.mv("c01", "doing", at(1))[0], 0)
        self.put_call(at(1, 10), at(1, 20))
        self.assertEqual(self.run_measure(at(1, 30))[0], 0)
        self.assertEqual(self.mv("c01", "done", at(2))[0], 0)
        shutil.rmtree(self.tree.projects)
        os.makedirs(self.tree.projects)
        self.assertEqual(self.run_measure(at(2, 30))[0], 0)
        self.assertEqual(self.sprint_tokens(), 20)
        self.assertEqual(self.mv("c02", "doing", at(3))[0], 1)

    def test_a_card_of_a_closed_sprint_keeps_its_measure(self):
        import shutil
        self.measured_once()
        self.assertEqual(self.mv("c01", "todo", at(2, 30))[0], 0)
        self.close_sprint(at(3))
        for key in ("c01", "c02"):
            self.assertEqual(self.sp_run(["add", key], at(4))[0], 0)
        self.start_at(at(4))
        shutil.rmtree(self.tree.projects)
        os.makedirs(self.tree.projects)
        self.assertEqual(self.mv("c02", "doing", at(5))[0], 0)
        code, out, err = self.run_measure(at(6))
        self.assertEqual((code, err), (0, ""), out)
        self.assertEqual(self.card_measure("c01")["calls"], 1)
        self.assertEqual(self.sprint_tokens(0), 20)

    def test_a_programming_error_is_not_a_reader_failure(self):
        import usage_report
        self.window_scenario()
        before = self.snap()
        for exc in (AttributeError(SECRET), NameError(SECRET), ImportError(SECRET)):
            with self.subTest(exc=type(exc).__name__):
                with mock.patch.object(usage_report, "read_calls", side_effect=exc):
                    code, out, err = self.run_measure()
                self.assertEqual(code, 1, out)
                self.assertIn(sl_cli.MSG_MEASURE_INTERNAL, err)
                self.assertNotIn(sl_cli.MSG_MEASURE_UNREADABLE, err)
                self.assertNotIn(SECRET, out + err)
                self.assertEqual(self.snap(), before)

    def test_the_key_is_released_even_when_a_call_cannot_be_reduced(self):
        import usage_report
        released = []

        class Result:
            calls = [object()]

            def release_key(self):
                released.append(True)
        with mock.patch.object(usage_report, "read_calls", return_value=Result()):
            with self.assertRaises(sl_cli._MeasureInternal):
                sl_cli._measure_read(self.target, self.proj)
        self.assertEqual(released, [True])

    def test_the_limits_text_declares_the_whole_history_and_the_folder_collision(self):
        text = sl_cli.MSG_MEASURE_LIMITS.lower()
        for phrase in ("historial", "sesion principal", "colision"):
            self.assertIn(phrase, text)
        self.assertNotIn("git", text)


# ---------------------------------------------------------------------------------------------------------------
# gramatica y lanzador
# ---------------------------------------------------------------------------------------------------------------

class A15MeasureGrammar(Base):
    def test_the_valid_forms(self):
        parser = sl_cli.build_parser()
        base = ["--target", "C:" + chr(92) + "x", "--cwd", "C:" + chr(92) + "y"]
        for form in (["sprint", "measure"], ["sprint", "measure", "--show-paths"]):
            parsed = parser.parse_args(base + form)
            self.assertEqual((parsed.mode, parsed.first, parsed.second, parsed.confirm), ("measure", None, None, None))
            self.assertIsNone(sl_cli._sprint_form_problem(parsed.mode, parsed.first, parsed.second, parsed.confirm))
        self.assertIn("measure", sl_cli.SPRINT_MODES)

    def test_the_form_problem_function(self):
        f = sl_cli._sprint_form_problem
        self.assertIsNone(f("measure", None, None, None))
        for args in (("measure", "c01", None, None), ("measure", None, "x", None), ("measure", None, None, "0" * 12), ("measure", "x", "y", None)):
            with self.subTest(args=args):
                self.assertEqual(f(*args), "usage")

    def test_every_invalid_form_is_exit_2_before_reading_and_without_echo(self):
        self.window_scenario()
        before = self.snap()
        forms = (["measure", "c01"], ["measure", "x"], ["measure", "--confirm", tm.ZERO], ["measure", "--global"], ["measure", "--inherit"],
                 ["MEASURE"], ["measure", "all"], ["measure", SECRET], ["measure", "--target", self.target], ["measure", "--cwd", self.proj],
                 ["measure", "now"], ["measure", "-"])
        with mock.patch.object(sl_cli, "_measure_read", side_effect=AssertionError("leyo")):
            for form in forms:
                for cwd in ("proj", os.path.join(self.tmp, "no-existe-" + SECRET)):
                    with self.subTest(form=form, cwd=os.path.basename(cwd)):
                        code, out, err = self.scli(*form, cwd=cwd)
                        self.assertEqual((code, out), (2, ""), err)
                        self.assertNotIn(SECRET, err)
        self.assertEqual(self.snap(), before)

    def test_the_launcher_accepts_the_form_and_it_fits(self):
        for args in (["sprint", "measure"], ["sprint", "measure", "--show-paths"]):
            self.assertTrue(tl.L.args_valid(list(args)), args)
            self.assertLessEqual(len(args), tl.L.MAX_ARGS)
        for args in (["sprint", "measure", "--show-paths", "--show-paths"], ["sprint", "measure", "--target", "x"]):
            self.assertFalse(tl.L.args_valid(list(args)), args)

    def test_the_exit_codes_stay_in_the_known_set(self):
        tree = ast.parse(tc.source_text())
        seen = 0
        for fn in tree.body:
            if isinstance(fn, ast.FunctionDef) and fn.name in ("_sprint_measure_plan", "_measure_read", "_measure_compute"):
                seen += 1
                for node in ast.walk(fn):
                    if isinstance(node, ast.Return) and isinstance(node.value, ast.Constant) and type(node.value.value) is int:
                        self.assertIn(node.value.value, (0, 1), fn.name)
        self.assertEqual(seen, 3)


# ---------------------------------------------------------------------------------------------------------------
# garantias estaticas y de comportamiento
# ---------------------------------------------------------------------------------------------------------------

class StaticAndAudited(Base):
    def test_the_events_of_a_measure_are_one_temporary_and_one_publication_of_product_json(self):
        self.window_scenario()
        self.put_call(at(1, 10), at(1, 20))
        code, out, events = self.saudit(["measure"])
        self.assertEqual(code, 0, out)
        events, native = tc.split_native(events)
        self.assertEqual([e[0] for e in events], ["open", "os.rename"], events)
        self.assertEqual(native, [])
        self.assertEqual(os.path.basename(events[1][2]), "product.json")
        for event in events:
            for path in event[1:]:
                self.assertEqual(self.norm(os.path.dirname(path)), self.norm(self.area), events)

    def test_a_measure_that_fails_to_read_has_no_events(self):
        self.window_scenario()
        os.rmdir(self.tree.projects)
        code, out, events = self.saudit(["measure"])
        self.assertEqual((code, events), (1, []), out)

    def test_the_command_goes_through_next_state_and_the_one_step_writer(self):
        text = tc.source_text()
        body = text.split("def _sprint_measure_plan(")[1].split("\ndef ")[0]
        self.assertIn("sl_product.next_state(", body)
        self.assertIn('"measure"', body)
        self.assertIn("measures=", body)
        self.assertIn("sprint_tokens=", body)
        for forbidden in ("_sprint_write", "_sprint_commit", "write_area_file", "open(", "subprocess", "ui_jobs", "ui_server"):
            self.assertNotIn(forbidden, body)
        cmd = text.split("def cmd_sprint(")[1].split("\nCOMMANDS = ")[0]
        self.assertIn("_sprint_one_step(root, _sprint_measure_plan(", cmd)
        self.assertEqual(ts.sprint_problems(text), [])
        self.assertEqual(ts.process_or_git_problems(text), [])

    def test_the_reader_is_the_defensive_one_and_never_a_process(self):
        text = tc.source_text()
        body = text.split("def _measure_read(")[1].split("\ndef ")[0]
        self.assertIn("import usage_report", body)
        self.assertIn("usage_report.read_calls(", body)
        self.assertIn("release_key()", body)
        for forbidden in ("subprocess", "os.", "open(", "print(", "_say("):
            self.assertNotIn(forbidden, body)
        self.assertEqual(tc.process_problems(text), [])
        self.assertEqual(tc.import_problems(text, tc.tests_modules()), [])

    def test_the_new_functions_are_listed_for_the_static_verifier(self):
        for name in ("_sprint_measure_plan", "_measure_read", "_measure_compute"):
            self.assertIn(name, ts.SPRINT_FUNCS)

    def test_no_text_of_a_transcript_can_reach_the_calls_the_module_keeps(self):
        fields = sl_cli._MeasureCall._fields
        self.assertEqual(fields, ("start", "end", "input_tokens", "output_tokens", "cache_creation_tokens", "cache_read_tokens",
                                  "requests", "doubtful"))

    def test_the_measure_keys_copy_is_tied_to_the_domain_module(self):
        self.assertEqual(sl_cli.SPRINT_MEASURE_KEYS, sp.MEASURE_KEYS)

    def test_usage_report_is_not_changed_by_t7(self):
        import usage_report
        self.assertTrue(callable(usage_report.read_calls))


class MeasureMutants(Base):
    """El escenario de comportamiento falla contra cada mutante (el modulo real no da ningun problema)."""

    def scenario(self, module):
        problems = []
        # ventana semiabierta y a caballo
        state = base_state([[at(1), at(2)]])
        calls = [mcall(at(1, 0), at(1, 1)), mcall(at(2, 0), at(2, 1)), mcall(at(0, 59), at(1, 5)), mcall(at(1, 59), at(2, 5))]
        per_card, tokens = module._measure_compute(state, calls, T4)
        if per_card["c01"]["calls"] != 2:
            problems.append("window-bounds")
        if tokens != 40:
            problems.append("sprint-tokens")
        # un intervalo abierto cuenta hasta ahora
        open_state = base_state([[at(1), None]])
        per_card, tokens = module._measure_compute(open_state, [mcall(at(2), at(2, 1))], at(3))
        if per_card["c01"]["wall_seconds"] != 7200 or per_card["c01"]["calls"] != 1:
            problems.append("open-interval")
        # lo ocurrido antes del inicio del sprint no cuenta para el sprint, si para la tarjeta
        carried = base_state([[at(0, 10), at(0, 20)], [at(1), at(2)]], started=at(1))
        per_card, tokens = module._measure_compute(carried, [mcall(at(0, 11), at(0, 12), inp=100), mcall(at(1, 1), at(1, 2))], at(9))
        if tokens != 20:
            problems.append("old-sprint-counted")
        if per_card["c01"]["input_tokens"] != 110:
            problems.append("card-not-cumulative")
        # una tarjeta quitada sigue contando para el sprint
        extra = {"c02": {"slug": "b", "state": "backlog", "sprint": None, "points": None, "id": "s1-c02-b",
                         "intervals": [[at(3), at(4)]], "measure": None, "release": None}}
        dropped = base_state([[at(1), at(2)]], extra_cards=extra)
        per_card, tokens = module._measure_compute(dropped, [mcall(at(3, 1), at(3, 2))], at(9))
        if tokens != 20 or "c02" not in per_card:
            problems.append("dropped-card-not-counted")
        # un doble conteo entre tarjetas que se solapan
        both = {"c02": {"slug": "b", "state": "done", "sprint": 1, "points": 2, "id": "s1-c02-b", "intervals": [[at(1, 30), at(2, 30)]],
                        "measure": None, "release": None}}
        overlap = base_state([[at(1), at(2)]], extra_cards=both)
        per_card, tokens = module._measure_compute(overlap, [mcall(at(1, 40), at(1, 41))], at(9))
        if tokens != 20:
            problems.append("double-count")
        # una tarjeta de un sprint ya cerrado conserva su medida (no se recalcula)
        closed_card = {"c02": {"slug": "b", "state": "done", "sprint": None, "points": 2, "id": "s0-c02-b", "intervals": [[at(0, 10), at(0, 20)]],
                               "measure": None, "release": None}}
        per_card, tokens = module._measure_compute(base_state([[at(1), at(2)]], started=at(1), extra_cards=closed_card),
                                                    [mcall(at(0, 11), at(0, 12))], at(9))
        if "c02" in per_card:
            problems.append("closed-card-recomputed")
        # el doubtful y los segundos de agente
        per_card, tokens = module._measure_compute(state, [mcall(at(1, 1), at(1, 2), doubtful=True)], T4)
        if per_card["c01"]["doubtful"] != 1 or per_card["c01"]["agent_seconds"] != 60:
            problems.append("doubtful-or-seconds")
        return problems

    def test_the_real_module_has_no_problem_and_each_mutant_has_one(self):
        self.assertEqual(self.scenario(sl_cli), [])
        text = tc.source_text()
        mutants = {
            "end-inclusive": ("bisect.bisect_left(order_starts, span[1])", "bisect.bisect_right(order_starts, span[1])"),
            "start-exclusive": ("bisect.bisect_left(order_starts, span[0])", "bisect.bisect_right(order_starts, span[0])"),
            "no-sprint-window": ("if span[0] >= sprint_from:", "if True:"),
            "recompute-all": ("if not _measure_alive(item, sprint_from):", 'if not item["intervals"]:'),
            "only-sprint-cards": ("if not _measure_alive(item, sprint_from):", 'if not item["intervals"] or item["sprint"] != 1:'),
        }
        for name, (old, new) in mutants.items():
            with self.subTest(mutant=name):
                self.assertIn(old, text)
                variant = tc.load_variant(old, new)
                self.assertNotEqual(self.scenario(variant), [], name)


if __name__ == "__main__":
    unittest.main()
