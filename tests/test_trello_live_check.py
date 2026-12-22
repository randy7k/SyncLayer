"""Pruebas de `tools/trello_live_check.py` (prueba real automatizada de Trello; solo biblioteca estandar).

Todo corre EN PROCESO con un servicio simulado (`LiveFake`, una subclase de `FakeTrello` de tests/test_sl_trello.py) inyectado como
transporte: ninguna prueba abre un socket hacia Trello ni usa una credencial literal (se genera una por corrida con secrets). Las
acciones manuales del usuario (plantar, archivar, borrar) se simulan con el callback `ask`, que modifica el servicio simulado.
Cubre: errores de uso (exit 2), la guarda de lista ajena (cero escrituras), una corrida completa S1 a S8, las rutas FAIL, que
ni las credenciales ni el texto hostil de Trello salen jamas y una prueba estatica (sin red propia) con mutantes. El archivo es
ASCII y no lleva ningun nombre de agente como literal (esta en PARAMETRIZED de tests/test_rename.py).
"""

import ast
import importlib
import io
import os
import re
import secrets
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import sl_trello as st  # noqa: E402
import test_sl_trello as ttl  # noqa: E402
import trello_live_check as lc  # noqa: E402

SCRIPT = os.path.join(ROOT, "tools", "trello_live_check.py")
LIST = ttl.LIST_A
FLAG = "--this-list-is-disposable"
HOSTILE = ttl.HOSTILE


class LiveFake(ttl.FakeTrello):
    """FakeTrello que comprueba la credencial (401 si no es la buena) y se comporta como Trello real con las archivadas
    (la lista no las devuelve) y con una tarjeta borrada (el GET por id da `gone_status`)."""

    def __init__(self, good_key, list_id=LIST):
        ttl.FakeTrello.__init__(self, list_id)
        self.good_key = good_key
        self.hide_closed = True
        self.gone_status = 404
        self.normalize = None  # funcion (nombre) -> nombre: simula que Trello cambia el texto al crear
        self.deleted = 0
        self.list_gets = 0
        self.tamper_after = None  # n: tras servir el GET n de la lista se ejecuta self.tamper()
        self.tamper = None
        self.tampered = False
        self.gone_sequence = []  # estados sucesivos para el GET por id de una tarjeta que ya no existe

    def send(self, method, path, body, headers, timeout, max_bytes, deadline):
        if self.good_key not in headers["Authorization"]:
            self.log.append({"method": method, "path": path, "body": None, "raw": body, "headers": sorted(headers),
                             "timeout": timeout, "max_bytes": max_bytes})
            return 401, b"{}"
        result = ttl.FakeTrello.send(self, method, path, body, headers, timeout, max_bytes, deadline)
        if method == "GET" and "/lists/" in path:
            self.list_gets += 1
            if self.tamper_after == self.list_gets and self.tamper is not None:
                self.tampered = True
                self.tamper()
        return result

    def _apply(self, kind, path, parsed):
        if kind == "POST" and self.normalize is not None:
            parsed = dict(parsed, name=self.normalize(parsed["name"]))
        return ttl.FakeTrello._apply(self, kind, path, parsed)

    def _normal(self, kind, path, parsed):
        if kind == "GETCARD":
            tid = path[len("/1/cards/"):-len("?fields=name,desc,closed,idList")]
            if tid not in self.cards:
                return (self.gone_sequence.pop(0) if self.gone_sequence else self.gone_status), b"{}"
        return ttl.FakeTrello._normal(self, kind, path, parsed)

    def by_name(self, name):
        found = [tid for tid, card in self.cards.items() if card["name"] == name]
        assert len(found) == 1, name
        return found[0]


class Base(unittest.TestCase):
    def setUp(self):
        self.key = "K" + secrets.token_hex(16)
        self.token = "T" + secrets.token_hex(32)
        self.env = {st.ENV_KEY: self.key, st.ENV_TOKEN: self.token}
        self.fake = LiveFake(self.key)
        self.clock = ttl.Clock()
        self.asked = []

    def run_main(self, *args, env="default", fake="default", ask=None, steps=None, list_id=LIST, disposable=True):
        argv = ["--list", list_id]
        if disposable:
            argv.append(FLAG)
        if steps is not None:
            argv += ["--steps", steps]
        argv += list(args)
        out = io.StringIO()
        code = lc.main(argv, self.env if env == "default" else env, transport=self.fake if fake == "default" else fake,
                       ask=self.user if ask is None else ask, out=out, clock=self.clock, sleep=self.clock.sleep)
        return code, out.getvalue()

    def user(self, prompt):
        """Usuario simulado: hace en el servicio lo que pide cada paso semimanual."""
        if prompt.startswith("[ID]"):
            return LIST
        self.asked.append(prompt)
        if prompt.startswith("[S6]"):
            self.fake.add(HOSTILE, "synclayer-card: c902\n" + HOSTILE)
        elif prompt.startswith("[S7]"):
            self.fake.cards[self.fake.by_name("Prueba sintetica c903")]["closed"] = True
        elif prompt.startswith("[S8]"):
            self.original_id = self.fake.by_name("Prueba sintetica c902")
            del self.fake.cards[self.original_id]
            self.fake.deleted += 1
        else:
            raise AssertionError(prompt)
        return ""

    def assert_clean(self, text):
        for secret in (self.key, self.token):
            self.assertNotIn(secret, text)
        self.assertNotIn("zqxhostile", text)
        self.assertNotIn("IGNORA", text)
        text.encode("ascii")


class Usage(Base):
    def test_missing_disposable_flag_is_exit_2_with_no_request(self):
        code, text = self.run_main(disposable=False)
        self.assertEqual(code, 2)
        self.assertIn(FLAG, text)
        self.assertEqual(self.fake.log, [])

    def test_bad_list_ids_are_exit_2(self):
        for bad in ("", "ABC", "5E" + "00" * 11, "5e" + "00" * 10 + "0", "zz" * 12, "5e" + "00" * 12):
            code, text = self.run_main(list_id=bad)
            self.assertEqual(code, 2, bad)
            self.assertNotIn(bad, text) if bad else None
        self.assertEqual(self.fake.log, [])

    def test_no_credentials_is_exit_2_and_prints_nothing_secret(self):
        for env in ({}, {st.ENV_KEY: self.key}, {st.ENV_TOKEN: self.token}, {st.ENV_KEY: "", st.ENV_TOKEN: ""}):
            code, text = self.run_main(env=env)
            self.assertEqual(code, 2)
            self.assert_clean(text)
        self.assertEqual(self.fake.log, [])

    def test_bad_form_credentials_are_exit_2_without_echo(self):
        code, text = self.run_main(env={st.ENV_KEY: "bad key!", st.ENV_TOKEN: self.token})
        self.assertEqual(code, 2)
        self.assertNotIn("bad key", text)
        self.assert_clean(text)

    def test_unknown_arguments_and_steps_are_exit_2_without_echo(self):
        code, text = self.run_main("--zzunknown")
        self.assertEqual(code, 2)
        self.assertNotIn("zzunknown", text)
        for steps in ("S9", "S0", "", "S1,,S2", "s1"):
            code, text = self.run_main(steps=steps)
            self.assertEqual(code, 2, steps)
        code, _ = self.run_main("--report")
        self.assertEqual(code, 2)
        self.assertEqual(self.fake.log, [])

    def test_a_credential_on_the_command_line_is_not_a_thing(self):
        code, text = self.run_main("--key", self.key)
        self.assertEqual(code, 2)
        self.assert_clean(text)

    def test_the_banner_warns_in_spanish_before_anything_runs(self):
        code, text = self.run_main(steps="S2")
        self.assertEqual(code, 0, text)
        self.assertLess(text.index("c901 a c905"), text.index("[PASS] S2"))
        for needle in ("CREA y ACTUALIZA", "descartables", "Nunca borra ni archiva", "SINTETICOS"):
            self.assertIn(needle, text)
        self.assertIn("Revoca el token", text)


class Guard(Base):
    def refuses(self):
        code, text = self.run_main(steps="S2,S3")
        return code == 1 and "RECHAZADO" in text and self.fake.writes() == [], text

    def test_a_list_with_a_foreign_card_is_refused_with_zero_writes(self):
        self.fake.add(HOSTILE, "una tarjeta real, sin marcador")
        ok, text = self.refuses()
        self.assertTrue(ok, text)
        self.assert_clean(text)
        self.assertEqual([e["method"] for e in self.fake.log], ["GET"])

    def test_a_marker_of_a_real_key_is_foreign(self):
        for desc in ("synclayer-card: c01", "synclayer-card: c9012", "synclayer-card: c9", "x\nsynclayer-card: c901"):
            self.fake = LiveFake(self.key)
            self.fake.add("x", desc)
            ok, text = self.refuses()
            self.assertTrue(ok, desc)

    def test_marker_cards_of_c9xx_and_an_empty_list_are_accepted(self):
        self.fake.add("x", "synclayer-card: c950\n---")
        code, text = self.run_main(steps="S1")
        self.assertEqual(code, 0, text)
        self.assertIsNone(lc.guard_problem([]))
        self.assertIsNone(lc.guard_problem([{"desc": "synclayer-card: c950"}]))
        self.assertIsNotNone(lc.guard_problem([{"desc": "otra"}]))
        self.assertIsNotNone(lc.guard_problem({"desc": "synclayer-card: c950"}))
        self.assertIsNotNone(lc.guard_problem(["synclayer-card: c950"]))

    def test_a_list_that_cannot_be_read_is_refused_without_writes(self):
        self.fake.script["GETLIST"].append(("status", 500))
        code, text = self.run_main(steps="S2,S3")
        self.assertEqual(code, 1)
        self.assertIn("no se pudo leer la lista", text)
        self.assertEqual(self.fake.writes(), [])

    def test_s1_alone_does_not_need_the_guard(self):
        self.fake.add("x", "tarjeta ajena")
        code, text = self.run_main(steps="S1")
        self.assertEqual(code, 0, text)
        self.assertEqual(self.fake.writes(), [])

    def test_mutant_without_the_guard_check_is_caught_by_the_control(self):
        self.fake.add("x", "tarjeta ajena")
        with mock.patch.object(lc, "guard_problem", lambda raw: None):
            ok, _text = self.refuses()
        self.assertFalse(ok)


class FullRun(Base):
    def test_a_full_simulated_run_passes_s1_to_s8(self):
        code, text = self.run_main()
        self.assertEqual(code, 0, text)
        for sid in lc.ALL_STEPS:
            self.assertIn("[PASS] %s:" % sid, text)
        self.assertIn("NO PROBADO", text)
        self.assertEqual(len(self.asked), 3)
        self.assertEqual(self.fake.count("POST"), 3)
        self.assertEqual(self.fake.count("PUT"), 1)
        self.assertEqual(self.fake.deleted, 1)
        self.assert_clean(text)

    def test_only_the_closed_set_of_requests_is_made(self):
        self.run_main()
        allowed = (re.compile(r"/1/lists/[0-9a-f]{24}/cards\Z"), re.compile(r"/1/cards\Z"),
                   re.compile(r"/1/cards/[0-9a-f]{24}(\?fields=name,desc,closed,idList)?\Z"))
        for entry in self.fake.log:
            self.assertIn(entry["method"], ("GET", "POST", "PUT"))
            self.assertTrue(any(p.match(entry["path"]) for p in allowed), entry["path"])
            if entry["method"] == "PUT":
                self.assertTrue(set(entry["body"]) <= {"name", "desc"}, entry["body"])

    def test_every_write_comes_from_a_synthetic_key(self):
        self.run_main()
        for entry in self.fake.writes():
            if entry["method"] == "POST":
                self.assertRegex(entry["body"]["desc"], r"\Asynclayer-card: c90[1-3]\n")
        for card in self.fake.cards.values():
            if card["name"] != HOSTILE:
                self.assertRegex(card["name"], r"\APrueba sintetica c90[1-3]")

    def test_s1_records_the_real_status(self):
        code, text = self.run_main(steps="S1")
        self.assertEqual(code, 0, text)
        self.assertIn("estado HTTP real con credenciales falsas: 401", text)

    def test_s1_with_another_status_still_passes_but_says_to_note_it(self):
        self.fake.script["GETLIST"].append(("status", 400))
        self.fake.good_key = ""  # todo pasa la comprobacion de credencial; el guion fija el 400
        code, text = self.run_main(steps="S1")
        self.assertEqual(code, 0, text)
        self.assertIn("estado HTTP real con credenciales falsas: 400", text)
        self.assertIn("no fue 401", text)

    def test_s1_fails_if_trello_accepts_invented_credentials(self):
        self.fake.good_key = ""
        code, text = self.run_main(steps="S1")
        self.assertEqual(code, 1)
        self.assertIn("[FAIL] S1", text)

    def test_the_run_is_clean_of_secrets_and_hostile_text_with_a_hostile_planted_card(self):
        code, text = self.run_main()
        self.assertEqual(code, 0)
        self.assertTrue(any(card["name"] == HOSTILE for card in self.fake.cards.values()))
        self.assert_clean(text)

    def test_step_subsets_and_dependencies(self):
        code, text = self.run_main(steps="S4")
        self.assertEqual(code, 0)
        self.assertIn("[SKIPPED] S4", text)
        self.assertEqual(self.fake.writes(), [])

    def test_a_fresh_list_per_run_passes_s2_to_s5(self):
        code, text = self.run_main(steps="S2,S3,S4,S5")
        self.assertEqual(code, 0, text)
        self.assertEqual(self.asked, [])

    def test_non_interactive_skips_the_manual_steps_and_never_asks(self):
        code, text = self.run_main("--non-interactive", "--confirm-list", LIST)
        self.assertEqual(code, 0, text)
        self.assertEqual(self.asked, [])
        for sid in lc.SEMI_MANUAL:
            self.assertNotIn("] %s:" % sid, text)
        code, text = self.run_main("--non-interactive", steps="S6", fake=LiveFake(self.key))
        self.assertEqual(code, 0, text)
        self.assertIn("[SKIPPED] S6", text)
        self.assertEqual(self.asked, [])

    def test_no_input_skips_a_manual_step(self):
        def eof(prompt):
            if prompt.startswith("[ID]"):
                return LIST
            raise EOFError

        code, text = self.run_main(ask=eof)
        self.assertEqual(code, 0, text)
        self.assertIn("[SKIPPED] S6", text)

    def test_s8_prints_the_id_of_the_original_c902_card(self):
        _code, text = self.run_main()
        self.assertIn("ELIMINA la tarjeta ORIGINAL de c902: la que tiene el titulo 'Prueba sintetica c902'", text)
        self.assertIn("solo como dato; la interfaz de Trello no lo muestra: " + self.original_id, text)


class Failures(Base):
    def test_an_update_proposed_after_create_fails_s4_and_names_only_fields(self):
        self.fake.normalize = lambda name: name + " zzextra"
        code, text = self.run_main(steps="S2,S3,S4")
        self.assertEqual(code, 1, text)
        self.assertIn("[FAIL] S4", text)
        self.assertIn("campos=title", text)
        self.assertNotIn("zzextra", text)
        self.assertEqual(self.fake.count("PUT"), 0)

    def test_a_non_404_on_a_deleted_card_fails_s8(self):
        self.fake.gone_status = 410
        code, text = self.run_main()
        self.assertEqual(code, 1, text)
        self.assertIn("[FAIL] S8", text)
        self.assertIn("estado HTTP 410", text)
        self.assertIn("[PASS] S7", text)

    def test_a_missing_planted_marker_fails_s6(self):
        def lazy(prompt):
            return LIST if prompt.startswith("[ID]") else ""

        code, text = self.run_main(steps="S2,S3,S6", ask=lazy)
        self.assertEqual(code, 1, text)
        self.assertIn("[FAIL] S6", text)
        self.assertIn("no hubo aviso duplicate_marker", text)

    def test_s7_fails_if_the_card_was_not_archived(self):
        code, text = self.run_main(steps="S2,S3,S7", ask=lambda p: LIST if p.startswith("[ID]") else "")
        self.assertEqual(code, 1, text)
        self.assertIn("[FAIL] S7", text)

    def test_an_engine_error_is_a_fail_with_the_fixed_reason_only(self):
        self.fake.script["GETLIST"].extend([("body", b"[]"), ("status", 500)])
        code, text = self.run_main(steps="S2")
        self.assertEqual(code, 1, text)
        self.assertIn("[FAIL] S2", text)
        self.assertIn("estado HTTP 500", text)

    def test_an_unexpected_exception_prints_only_its_class_name(self):
        def boom(ctx):
            raise ValueError("secreto " + ctx.list_id + self.key)

        out = io.StringIO()
        ctx = lc.Context(None, LIST, None, input, False, lambda line: out.write(line + "\n"), None, None)
        status = lc.run_step(ctx, "S2", fn=boom)
        self.assertEqual(status, "FAIL")
        self.assertIn("ValueError", out.getvalue())
        self.assertNotIn("secreto", out.getvalue())
        self.assertNotIn(self.key, out.getvalue())

    def test_a_confirm_that_does_not_match_the_fingerprint_writes_nothing(self):
        # el callback de S3 compara la huella de ESA vista previa: si el estado cambia entre medias, no escribe
        preview = st.preview_step(st.Client(st.read_credentials(self.env), transport=self.fake, clock=self.clock,
                                            sleep=self.clock.sleep), LIST, lc.make_rows()[:1], {"schema": 1, "cards": {}})
        seen = preview["writes"][0].fingerprint
        result = st.sync_step(st.Client(st.read_credentials(self.env), transport=self.fake, clock=self.clock,
                                        sleep=self.clock.sleep), LIST, lc.make_rows()[:1], {"schema": 1, "cards": {}},
                              "c901", lambda info: info.fingerprint == seen + "0", lambda k, i: True)
        self.assertEqual(result["status"], "declined")
        self.assertEqual(self.fake.writes(), [])


class Report(Base):
    def test_the_report_has_the_same_lines_and_is_never_overwritten(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "informe.txt")
            code, text = self.run_main("--report", path, steps="S1,S2")
            self.assertEqual(code, 0, text)
            with open(path, "rb") as handle:
                data = handle.read().decode("ascii")
            self.assertEqual(data, text)
            self.assert_clean(data)
            code, text = self.run_main("--report", path, steps="S1", fake=LiveFake(self.key))
            self.assertEqual(code, 1)
            self.assertIn("no se pudo escribir el informe", text)
            with open(path, "rb") as handle:
                self.assertEqual(handle.read().decode("ascii"), data)

    def test_a_bad_report_path_is_exit_2(self):
        for bad in ("", "-x", "a\x00b"):
            code, _ = self.run_main("--report", bad)
            self.assertEqual(code, 2, repr(bad))


class Hardening(Base):
    """Un arnes por hallazgo de revision: cada prueba mata un mutante concreto (se indica cual)."""

    def ctx(self, ask=None):
        cred = st.read_credentials(self.env)
        self.lines = []
        return lc.Context(cred, LIST, self.fake, self.user if ask is None else ask, True, self.lines.append, self.clock,
                          self.clock.sleep)

    def arm(self, after, tamper):
        self.fake.tamper_after = self.fake.list_gets + after
        self.fake.tamper = tamper

    # A: el confirm de huella de S3 y de S5 (mutantes: `return True` y `lambda info: True`)
    def test_a_s3_writes_nothing_if_the_state_changes_between_preview_and_write(self):
        ctx = self.ctx()
        name, desc = ttl.bm_args("c902")
        self.arm(2, lambda: self.fake.add(name, desc))  # guarda y vista previa; el GET de sync_step ya ve la tarjeta
        status, lines = lc.step_s3(ctx)
        self.assertTrue(self.fake.tampered)
        self.assertEqual(status, "FAIL", lines)
        self.assertEqual(self.fake.writes(), [])
        self.assertEqual(ctx.mapping["cards"], {})
        self.assertFalse(ctx.s3_ok)

    def test_a_s5_writes_nothing_if_the_state_changes_between_preview_and_write(self):
        ctx = self.ctx()
        self.assertEqual(lc.step_s3(ctx)[0], "PASS")
        before = self.fake.count("PUT")
        done = dict(lc.make_rows()[0], status="Done")
        desc = lc.sl_boardmap.render_card(done)["desc"]
        tid = ctx.mapping["cards"]["c901"]
        self.arm(2, lambda: self.fake.cards[tid].update(desc=desc))
        status, lines = lc.step_s5(ctx)
        self.assertTrue(self.fake.tampered)
        self.assertEqual(status, "FAIL", lines)
        self.assertEqual(self.fake.count("PUT"), before)

    # B: la guarda con cualquier seleccion de pasos (mutante: guarda solo si "S2" esta en --steps)
    def test_b_the_guard_runs_for_every_selection_that_is_not_only_s1(self):
        for steps in ("S3", "S4,S5", "S4", "S5", "S2", "S6,S7,S8"):
            self.fake = LiveFake(self.key)
            self.fake.add(HOSTILE, "tarjeta real sin marcador")
            code, text = self.run_main(steps=steps)
            self.assertEqual(code, 1, steps)
            self.assertIn("RECHAZADO", text)
            self.assertEqual(self.fake.writes(), [], steps)
            self.assertEqual([e["method"] for e in self.fake.log], ["GET"], steps)

    # C1: S2 exige lista vacia (mutante: sin la comprobacion de listed)
    def test_c1_s2_fails_on_a_list_that_only_has_c9xx_cards(self):
        self.fake.add(*ttl.bm_args("c950"))
        code, text = self.run_main(steps="S2")
        self.assertEqual(code, 1, text)
        self.assertIn("[FAIL] S2", text)
        self.assertIn("la lista no esta vacia", text)

    # C2: S4 mira los avisos (mutante: solo writes)
    def test_c2_s4_fails_on_a_warning_even_with_no_writes(self):
        ctx = self.ctx()
        self.assertEqual(lc.step_s3(ctx)[0], "PASS")
        self.fake.add(HOSTILE, "synclayer-card: c902\n" + HOSTILE)
        status, lines = lc.step_s4(ctx)
        self.assertEqual(status, "FAIL", lines)
        self.assertTrue(any("duplicate_marker" in line for line in lines))

    # C3: S7 comprueba las otras claves (mutante: sin `others`)
    def test_c3_s7_fails_if_another_key_changes(self):
        def user(prompt):
            if prompt.startswith("[ID]"):
                return LIST
            self.fake.cards[self.fake.by_name("Prueba sintetica c903")]["closed"] = True
            other = dict(lc.make_rows()[0], status="Done")
            self.fake.cards[self.fake.by_name("Prueba sintetica c901")]["desc"] = lc.sl_boardmap.render_card(other)["desc"]
            return ""

        code, text = self.run_main(steps="S2,S3,S7", ask=user)
        self.assertEqual(code, 1, text)
        self.assertIn("[FAIL] S7", text)
        self.assertIn("las otras claves cambiaron", text)

    # C4: S1 exige reason == status (mutante: acepta cualquier reason)
    def test_c4_s1_fails_if_the_error_is_not_a_status_error(self):
        self.fake.good_key = ""
        self.fake.script["GETLIST"].append(("error", "timeout"))
        code, text = self.run_main(steps="S1")
        self.assertEqual(code, 1, text)
        self.assertIn("[FAIL] S1", text)
        self.assertIn("timeout", text)

    # C5: S8 exige el 404 del GET por id (mutante: sin esa comprobacion; aislada: el sondeo ya vio 404)
    def test_c5_s8_fails_if_the_raw_get_is_not_404_even_if_the_probe_saw_absent(self):
        self.fake.gone_sequence = [404, 410]
        code, text = self.run_main()
        self.assertEqual(code, 1, text)
        self.assertIn("[FAIL] S8", text)
        self.assertIn("c902: estado absent", text)
        self.assertIn("GET por id de c902: estado HTTP 410", text)
        self.assertIn("no fue 404", text)

    # D: dependencia de S3 con PASS
    def test_d_s4_to_s8_need_a_passing_s3(self):
        ctx = self.ctx()
        ctx.mapping["cards"].update({"c901": "5f" + "00" * 11, "c902": "5f" + "00" * 10 + "01",
                                     "c903": "5f" + "00" * 10 + "02"})
        self.assertFalse(ctx.s3_ok)
        for step in (lc.step_s4, lc.step_s5, lc.step_s6, lc.step_s7, lc.step_s8):
            self.assertEqual(step(ctx)[0], "SKIPPED", step.__name__)
        self.assertEqual(self.fake.log, [])
        self.fake.script["POST"].append(("status", 400))
        ctx2 = self.ctx()
        self.assertEqual(lc.step_s3(ctx2)[0], "FAIL")
        self.assertFalse(ctx2.s3_ok)
        self.assertEqual(lc.step_s4(ctx2)[0], "SKIPPED")

    # G: el bloqueo por problemas del plan sale con sus motivos
    def test_g_blocked_lines_list_plan_problems_and_unknown_reasons_are_not_echoed(self):
        preview = {"code": 0, "reason": None, "blocked": True, "view_problems": [("moved", "c902")],
                   "plan": {"problems": [("missing_board_card", "c901"), ("raro " + HOSTILE, "c903"), ("duplicate_id", "xx")]}}
        lines = lc._preview_problems(preview)
        self.assertEqual(len(lines), 1)
        self.assertIn("moved c902", lines[0])
        self.assertIn("missing_board_card c901", lines[0])
        self.assertEqual(lines[0].count("desconocido"), 2)
        self.assertNotIn("zqxhostile", lines[0])
        empty = {"code": 0, "reason": None, "blocked": True, "view_problems": [], "plan": None}
        self.assertIn("motivo desconocido", lc._preview_problems(empty)[0])

    # H: Ctrl+C
    def test_h_ctrl_c_exits_1_with_a_fixed_message_and_a_partial_report(self):
        def interrupt(prompt):
            if prompt.startswith("[ID]"):
                return LIST
            raise KeyboardInterrupt

        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "parcial.txt")
            code, text = self.run_main("--report", path, steps="S2,S3,S6", ask=interrupt)
            self.assertEqual(code, 1, text)
            self.assertIn("Interrumpido con Ctrl+C", text)
            self.assertIn("Revoca el token", text)
            with open(path, "rb") as handle:
                self.assertEqual(handle.read().decode("ascii"), text)
        self.assert_clean(text)

    # J: reescribir el id de la lista antes de la primera escritura
    def test_j_a_writing_run_needs_the_list_id_retyped(self):
        for answer in ("5e" + "00" * 10 + "01", "", "  ", None):
            self.fake = LiveFake(self.key)

            def wrong(prompt, answer=answer):
                if answer is None:
                    raise EOFError
                return answer

            code, text = self.run_main(steps="S3", ask=wrong)
            self.assertEqual(code, 2, answer)
            self.assertIn("no se escribio nada", text)
            self.assertEqual(self.fake.log, [], answer)

    def test_j_the_retyped_id_is_never_echoed_and_a_correct_one_runs(self):
        code, text = self.run_main(steps="S2,S3")
        self.assertEqual(code, 0, text)
        self.assertEqual(self.fake.count("POST"), 3)

    def test_j_confirm_list_replaces_the_prompt_and_must_equal_list(self):
        def never(prompt):
            raise AssertionError(prompt)

        code, text = self.run_main("--confirm-list", LIST, steps="S2,S3", ask=never)
        self.assertEqual(code, 0, text)
        code, text = self.run_main("--confirm-list", "5e" + "00" * 10 + "01", steps="S3", ask=never, fake=LiveFake(self.key))
        self.assertEqual(code, 2)
        code, text = self.run_main("--non-interactive", steps="S3", ask=never, fake=LiveFake(self.key))
        self.assertEqual(code, 2)
        self.assertIn("--confirm-list", text)
        code, text = self.run_main("--non-interactive", steps="S4", ask=never, fake=LiveFake(self.key))
        self.assertEqual(code, 0, text)

    # K: la guarda se repite antes de cada escritura y un S2 en FAIL corta la corrida
    def test_k_the_guard_runs_again_before_each_s3_write(self):
        def foreign():
            self.fake.add(HOSTILE, "tarjeta real")

        self.fake.tamper_after = 1  # tras la guarda de main
        self.fake.tamper = foreign
        code, text = self.run_main(steps="S3")
        self.assertTrue(self.fake.tampered)
        self.assertEqual(code, 1, text)
        self.assertIn("[FAIL] S3", text)
        self.assertIn("RECHAZADO, no se escribio mas", text)
        self.assertEqual(self.fake.writes(), [])
        self.assert_clean(text)

    def test_k_the_guard_runs_again_before_the_s5_write(self):
        ctx = self.ctx()
        self.assertEqual(lc.step_s3(ctx)[0], "PASS")
        puts = self.fake.count("PUT")
        self.fake.add(HOSTILE, "tarjeta real")
        status, lines = lc.step_s5(ctx)
        self.assertEqual(status, "FAIL")
        self.assertTrue(lines[0].startswith("RECHAZADO"))
        self.assertEqual(self.fake.count("PUT"), puts)

    def test_k_a_failed_s2_stops_the_run_before_s3(self):
        self.fake.add(*ttl.bm_args("c950"))
        code, text = self.run_main(steps="S2,S3")
        self.assertEqual(code, 1, text)
        self.assertIn("se corta la corrida", text)
        self.assertNotIn("S3:", text)
        self.assertEqual(self.fake.writes(), [])

    # L: modulos del motor fuera de la carpeta del script
    def test_l_a_module_from_elsewhere_stops_before_reading_credentials(self):
        for module in (lc.sl_trello, lc.sl_boardmap, lc.sl_boardmap.sl_board, lc.sl_boardmap.sl_product):
            with tempfile.TemporaryDirectory() as folder:
                other = os.path.join(folder, "x.py")
                with mock.patch.object(module, "__file__", other), \
                        mock.patch.object(lc.sl_trello, "read_credentials") as read:
                    code, text = self.run_main(steps="S1")
                self.assertEqual(code, 1, module.__name__)
                self.assertIn("no sale de la carpeta tools/", text)
                read.assert_not_called()
                self.assertEqual(self.fake.log, [])

    def test_l_the_real_modules_are_inside_the_script_folder(self):
        self.assertIsNone(lc._modules_problem())

    # M: --report fuera del repositorio
    def test_m_a_report_inside_the_repository_is_exit_2(self):
        for inside in (os.path.join(ROOT, "informe.txt"), os.path.join(ROOT, "docs", "informe.txt"),
                       os.path.join(ROOT, "tools", "..", "informe.txt")):
            code, text = self.run_main("--report", inside)
            self.assertEqual(code, 2, inside)
            self.assertIn("dentro del repositorio", text)
        self.assertEqual(self.fake.log, [])
        self.assertFalse(os.path.exists(os.path.join(ROOT, "informe.txt")))

    def test_m_the_banner_warns_about_the_report(self):
        with tempfile.TemporaryDirectory() as folder:
            code, text = self.run_main("--report", os.path.join(folder, "r.txt"), steps="S1")
        self.assertEqual(code, 0, text)
        self.assertIn("guardalo fuera de cualquier repositorio", text)


class Pure(unittest.TestCase):
    def test_make_rows_are_valid_synthetic_rows(self):
        rows = lc.make_rows()
        self.assertEqual([r["key"] for r in rows], list(lc.ALL_KEYS))
        for row in rows:
            card = lc.sl_boardmap.render_card(row)
            self.assertEqual(lc.sl_boardmap.parse_card(card["name"], card["desc"])[0], row["key"])

    def test_the_summary_and_the_exit_code(self):
        self.assertEqual(lc.exit_code([("S1", "PASS"), ("S6", "SKIPPED")]), 0)
        self.assertEqual(lc.exit_code([("S1", "PASS"), ("S2", "FAIL")]), 1)
        self.assertEqual(lc.exit_code([]), 0)
        lines = lc.format_summary([("S1", "PASS"), ("S2", "FAIL")])
        self.assertTrue(any("S1" in l and "PASS" in l for l in lines))
        self.assertTrue(any("S9" in l and "NO PROBADO" in l for l in lines))

    def test_parse_args_defaults(self):
        args = lc.parse_args(["--list", LIST, FLAG])
        self.assertEqual(args["steps"], lc.ALL_STEPS)
        args = lc.parse_args(["--list", LIST, FLAG, "--non-interactive", "--confirm-list", LIST])
        self.assertEqual(args["steps"], ("S1", "S2", "S3", "S4", "S5"))
        args = lc.parse_args(["--list", LIST, FLAG, "--steps", "S5,S1"])
        self.assertEqual(args["steps"], ("S1", "S5"))

    def test_nothing_happens_at_import_time(self):
        import socket

        def boom(*a, **k):
            raise AssertionError("red al importar")

        with mock.patch.object(socket, "create_connection", boom), mock.patch.object(socket.socket, "connect", boom):
            importlib.reload(lc)


WRITE_ATTRS = {"write_text", "write_bytes", "open", "touch", "mkdir", "unlink", "rmdir", "rename", "chmod", "symlink_to",
               "hardlink_to", "link_to", "samefile_x", "system", "popen", "remove", "makedirs", "rmtree"}


def static_problems(source):
    """Problemas del texto del script: imports fuera de la lista cerrada, usos de `os` distintos de `os.environ`, nombres
    de red o de proceso, escrituras distintas de `open(..., "x")`."""
    tree = ast.parse(source)
    problems = []
    allowed = {"os", "re", "secrets", "sys", "pathlib", "sl_boardmap", "sl_trello"}
    banned = {"subprocess", "socket", "urllib", "http", "ssl", "shutil", "ctypes", "requests", "asyncio", "select"}
    for node in ast.walk(tree):
        names = []
        if isinstance(node, ast.Import):
            names = [a.name.split(".")[0] for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            names = [(node.module or "").split(".")[0]]
            if node.module == "os" and any(a.name != "environ" for a in node.names):
                problems.append("from os import distinto de environ")
            if node.module == "pathlib" and any(a.name != "Path" for a in node.names):
                problems.append("from pathlib import distinto de Path")
        for name in names:
            if name not in allowed:
                problems.append("import " + name)
        if isinstance(node, ast.Name) and node.id in banned:
            problems.append("nombre " + node.id)
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "os" \
                and node.attr != "environ":
            problems.append("os." + node.attr)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "open":
            mode = node.args[1].value if len(node.args) > 1 and isinstance(node.args[1], ast.Constant) else None
            if mode != "x":
                problems.append("open sin modo x")
        if isinstance(node, ast.Attribute) and node.attr in WRITE_ATTRS:
            problems.append("atributo " + node.attr)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in ("exec", "eval", "__import__", "getattr", "setattr", "globals", "compile", "vars"):
            problems.append(node.func.id)
    uses_os = [n for n in ast.walk(tree) if isinstance(n, ast.Name) and n.id == "os"]
    if len(uses_os) != 1:
        problems.append("os se usa %d veces (solo una: os.environ)" % len(uses_os))
    return problems


class Static(unittest.TestCase):
    def read(self):
        with open(SCRIPT, "rb") as handle:
            data = handle.read()
        data.decode("ascii")
        return data.decode("ascii")

    def test_the_script_has_no_network_process_or_os_of_its_own(self):
        self.assertEqual(static_problems(self.read()), [])

    def test_the_script_uses_the_engine_client_only(self):
        source = self.read()
        self.assertIn("st.Client(", source)
        for word in ("HttpsTransport", "http.client", "DELETE"):
            self.assertNotIn(word, source, word)

    def test_mutants_are_caught(self):
        base = self.read()
        mutants = {
            "import socket": base + "\nimport socket\n",
            "from urllib import request": base + "\nfrom urllib import request\n",
            "import subprocess": base + "\nimport subprocess\n",
            "os.getcwd": base + "\nx = os.getcwd()\n",
            "os.system": base + "\nos.system('x')\n",
            "open w": base + "\nopen('x', 'w')\n",
            "eval": base + "\neval('1')\n",
            "http": base + "\nimport http.client\n",
            "from os import system": base + "\nfrom os import system\n",
            "from os import environ, remove": base + "\nfrom os import environ, remove\n",
            "write_text": base + "\nPath('x').write_text('y')\n",
            "Path.open": base + "\nPath('x').open('w')\n",
            "mkdir": base + "\nPath('x').mkdir()\n",
            "from pathlib import PurePath": base + "\nfrom pathlib import PurePath\n",
            "getattr dodge": base + "\ngetattr(sys, 'x')\n",
        }
        for name, source in mutants.items():
            self.assertNotEqual(static_problems(source), [], name)

    def test_no_literal_credentials_or_personal_data(self):
        source = self.read()
        self.assertNotRegex(source, r"[A-Za-z0-9]{32,}")
        self.assertNotIn("Users", source)
        self.assertNotIn("api.trello.com", source)


if __name__ == "__main__":
    unittest.main()
