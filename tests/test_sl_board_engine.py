"""Pruebas de `sl_cli board read` y `board write` (tarjeta c05, T4; solo biblioteca estandar).

Todo corre EN PROCESO con el servicio simulado `FakeTrello` de tests/test_sl_trello.py inyectado por `sl_cli._BOARD_TRANSPORT`: ninguna
prueba abre un socket hacia Trello ni usa una credencial literal (se generan por corrida con secrets.token_hex). Cubren las condiciones
C1 a C3 de la revision de seguridad (la huella que se confirma es la de ESA escritura; el mapa solo cambia tras una escritura confirmada; un fallo
tras guardar emparejados dice que el mapa cambio), la repeticion sin cambios (AC-04), los fallos cerrados (AC-05), la ausencia de
credenciales en salidas y archivos (AC-06) y, con mutantes EJECUTADOS, que cada prueba clave muere si se quita la comprobacion. El
archivo es ASCII y no lleva ningun nombre de agente como literal (esta en PARAMETRIZED de tests/test_rename.py).
"""

import contextlib
import io
import json
import os
import re
import secrets
import socket
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import sl_boardmap as bm  # noqa: E402
import sl_cli  # noqa: E402
import sl_trello as st  # noqa: E402
import test_sl_board_cmd as tcmd  # noqa: E402
import test_sl_board_cli as tbc  # noqa: E402
import test_sl_trello as ttl  # noqa: E402

LIST_A = ttl.LIST_A
LIST_B = ttl.LIST_B
ENV_NAMES = tcmd.ENV_NAMES
WRITE_RE = re.compile(r"Escritura: (c[0-9]{2,4}) \((crear|actualizar)\) ([0-9a-f]{12})\Z")
MAP_REL = "board-map.json"
SAVED = "Guardado: docs/product/board-map.json"


class EBase(tcmd.CBase):
    """Proyecto del fixture de c02 (c01 Done con release, c02 en backlog, c03 cancelada), tablero configurado y un FakeTrello."""

    def setUp(self):
        super().setUp()
        self.fixture()
        self.put_board(LIST_A)
        self.fake = ttl.FakeTrello(LIST_A)
        self.clock = ttl.Clock()
        self.values = tcmd.creds()
        self.outputs = []

    def run_board(self, *args, env="default", fake="default", patches=()):
        """`sl_cli.main` en proceso: (codigo, stdout, stderr). Las credenciales de `env` (por defecto las de la prueba; None = ninguna)
        van por os.environ; el transporte es el FakeTrello; el reloj del cliente es el falso (ni una espera real)."""
        values = self.values if env == "default" else env
        transport = self.fake if fake == "default" else fake
        real_init = st.Client.__init__
        clock = self.clock

        def init(client, credentials, transport=None, clock_=None, sleep_=None):
            real_init(client, credentials, transport=transport, clock=clock, sleep=clock.sleep)

        out, err = io.StringIO(), io.StringIO()
        with contextlib.ExitStack() as stack:
            stack.enter_context(mock.patch.dict(os.environ, {"HOME": self.home, "USERPROFILE": self.home}))
            for name in ENV_NAMES:
                os.environ.pop(name, None)
            if values:
                os.environ.update(values)
            stack.enter_context(mock.patch.object(sl_cli, "_BOARD_TRANSPORT", transport))
            stack.enter_context(mock.patch.object(st.Client, "__init__", init))
            for patch in patches:
                stack.enter_context(patch)
            stack.enter_context(contextlib.redirect_stdout(out))
            stack.enter_context(contextlib.redirect_stderr(err))
            code = sl_cli.main(["--target", self.target, "--cwd", self.proj, "board"] + list(args))
        self.outputs.append(out.getvalue() + err.getvalue())
        return code, out.getvalue(), err.getvalue()

    # -- ayudantes --
    def token(self):
        code, out, err = self.run_board()
        self.assertEqual((code, err), (0, ""), out)
        found = [m.group(1) for m in (tcmd.HASH_RE.fullmatch(l) for l in out.splitlines()) if m]
        self.assertEqual(len(found), 1, out)
        return found[0]

    def read(self):
        """(codigo, {clave: (operacion, huella)}, salida completa) de `board read` con la huella vigente."""
        code, out, err = self.run_board("read", "--confirm", self.token())
        found = {}
        for line in out.splitlines():
            m = WRITE_RE.fullmatch(line)
            if m:
                found[m.group(1)] = (m.group(2), m.group(3))
        return code, found, out, err

    def write(self, key, fingerprint, **kw):
        return self.run_board("write", key, "--confirm", fingerprint, **kw)

    def map_path(self):
        return os.path.join(self.area, MAP_REL)

    def map_cards(self):
        with open(self.map_path(), "rb") as f:
            return bm.parse_map(f.read().decode("ascii"))["cards"]

    def create(self, key):
        code, found, out, err = self.read()
        self.assertEqual(code, 0, out + err)
        self.assertEqual(found[key][0], "crear", out)
        result = self.write(key, found[key][1])
        self.assertEqual(result[0], 0, result)
        return result

    def create_all(self):
        for key in ("c01", "c02", "c03"):
            self.create(key)

    def tree_has(self, values):
        """True si alguno de los valores aparece en algun archivo de las carpetas de la prueba (bytes)."""
        needles = [v.encode("ascii") for v in values]
        for name in ("proj", "home", "target", "work"):
            for base, _dirs, files in os.walk(getattr(self, name)):
                for fname in files:
                    with open(os.path.join(base, fname), "rb") as f:
                        data = f.read()
                    if any(n in data for n in needles):
                        return True
        return False


class Read(EBase):
    def test_read_shows_one_write_per_key_with_its_own_fingerprint_and_never_writes(self):
        before = self.snapshot()
        code, found, out, err = self.read()
        self.assertEqual((code, err), (0, ""), out)
        self.assertEqual(sorted(found), ["c01", "c02", "c03"])
        self.assertEqual(len(set(fp for _, fp in found.values())), 3)
        lines = out.splitlines()
        self.assertEqual(lines[0], "Alcance: proyecto " + self.proj)
        self.assertEqual(lines[1], sl_cli.MSG_BOARD_LISTED % (0, 50))
        self.assertEqual(lines[-1], sl_cli.MSG_BOARD_READ_END % 3)
        self.assertEqual(self.fake.writes(), [])
        self.assertEqual(self.fake.count("GET"), 1)
        self.assertEqual(self.snapshot(), before)
        self.assertFalse(os.path.exists(self.map_path()))

    def test_every_describe_line_is_prefixed_and_nothing_of_the_board_is_printed(self):
        code, found, out, err = self.read()
        self.assertEqual(code, 0, out)
        body = [l for l in out.splitlines() if l.startswith("| ")]
        self.assertTrue(any("Huella de la escritura: " + found["c01"][1] in l for l in body), out)
        # los titulos del fixture salen (son datos de la fila) pero solo dentro de lineas con prefijo
        for line in out.splitlines():
            if "Title" in line:
                self.assertTrue(line.startswith("| "), line)

    def test_a_stale_read_hash_opens_no_connection(self):
        before = self.snapshot()
        code, out, err = self.run_board("read", "--confirm", "0" * 12)
        self.assertEqual((code, err.strip()), (1, sl_cli.MSG_BOARD_READ_CHANGED), out)
        self.assertEqual(self.fake.log, [])
        self.assertEqual(self.snapshot(), before)

    def test_the_hash_of_a_write_does_not_confirm_a_read(self):
        code, found, out, err = self.read()
        seen = len(self.fake.log)
        code, out, err = self.run_board("read", "--confirm", found["c01"][1])
        self.assertEqual((code, err.strip()), (1, sl_cli.MSG_BOARD_READ_CHANGED), out)
        self.assertEqual(len(self.fake.log), seen)   # ninguna peticion nueva

    def test_repeating_the_read_gives_the_same_plan(self):
        first = self.read()
        second = self.read()
        self.assertEqual(first[1], second[1])
        self.assertEqual(first[2], second[2])

    def test_a_blocked_plan_exits_1_and_lists_the_problem(self):
        self.create("c01")
        tid = list(self.fake.cards)[0]
        self.fake.cards[tid]["list"] = LIST_B
        code, found, out, err = self.read()
        self.assertEqual(code, 1, out)
        self.assertIn("Problema: c01 moved", out.splitlines())
        self.assertEqual(found, {})
        self.assertEqual(self.fake.count("POST"), 1)

    def test_a_list_of_fifty_cards_fails_closed_and_prints_the_count(self):
        for n in range(50):
            self.fake.add("other %d" % n, "plain")
        code, found, out, err = self.read()
        self.assertEqual(code, 1, out)
        self.assertEqual(out.splitlines()[1], sl_cli.MSG_BOARD_LISTED % (50, 50))
        self.assertIn(st.TrelloError("list_suspect").args[0], err)
        self.assertEqual(found, {})
        self.assertEqual(self.fake.writes(), [])

    def test_the_suspect_threshold_is_the_one_of_the_engine(self):
        self.assertEqual(sl_cli.BOARD_LIST_SUSPECT, st.LIST_SUSPECT)


class Write(EBase):
    def test_a_confirmed_write_creates_the_card_and_saves_the_map(self):
        code, found, out, err = self.read()
        before = self.fake.count("POST")
        code, out, err = self.write("c01", found["c01"][1])
        self.assertEqual((code, err), (0, ""), out)
        self.assertEqual(out.splitlines()[1:], ["Resumen:", "- Se creo la tarjeta c01.", "Resultado: creada", SAVED])
        self.assertEqual(self.fake.count("POST"), before + 1)
        self.assertEqual(list(self.map_cards()), ["c01"])
        self.assertEqual(self.map_cards()["c01"], list(self.fake.cards)[0])
        post = self.fake.writes()[0]
        self.assertEqual(sorted(post["body"]), ["desc", "idList", "name"])
        self.assertEqual(post["body"]["idList"], LIST_A)

    def test_repeating_everything_creates_nothing_more(self):
        """AC-04 a nivel de comando: tras crear todo, leer dice `sin cambios`, no hay escrituras y no se duplica nada."""
        self.create_all()
        posts = self.fake.count("POST")
        self.assertEqual(posts, 3)
        code, found, out, err = self.read()
        self.assertEqual((code, found), (0, {}), out)
        self.assertIn("sin cambios", out.splitlines())
        self.assertEqual(self.fake.count("POST"), 3)
        self.assertEqual(self.fake.count("PUT"), 0)
        self.assertEqual(len(self.map_cards()), 3)
        self.assertEqual(out.splitlines()[-1], sl_cli.MSG_BOARD_READ_END % 0)

    def test_a_changed_title_is_an_update_and_the_map_does_not_change(self):
        self.create_all()
        with open(self.map_path(), "rb") as f:
            before = f.read()
        self.fixture(titles={"c01": "Title one", "c02": "Another title two", "c03": "Title three"})
        code, found, out, err = self.read()
        self.assertEqual((code, sorted(found)), (0, ["c02"]), out)
        self.assertEqual(found["c02"][0], "actualizar")
        code, out, err = self.write("c02", found["c02"][1])
        self.assertEqual((code, err), (0, ""), out)
        self.assertEqual(out.splitlines()[1:], ["Resumen:", "- Se actualizo la tarjeta c02.", "Resultado: actualizada"])
        self.assertEqual(self.fake.count("PUT"), 1)
        put = self.fake.writes()[-1]
        self.assertEqual(sorted(put["body"]), ["name"])
        with open(self.map_path(), "rb") as f:
            self.assertEqual(f.read(), before)

    def test_c1_the_fingerprint_of_another_key_writes_nothing(self):
        code, found, out, err = self.read()
        before = self.snapshot()
        code, out, err = self.write("c02", found["c01"][1])
        self.assertEqual((code, err.strip()), (1, sl_cli.MSG_BOARD_WRITE_CHANGED), out)
        self.assertEqual(self.fake.writes(), [])
        self.assertEqual(self.snapshot(), before)
        self.assertFalse(os.path.exists(self.map_path()))

    def test_c1_a_false_fingerprint_and_a_changed_payload_write_nothing(self):
        code, found, out, err = self.read()
        for bad in ("0" * 12, "f" * 12):
            code, out, err = self.write("c01", bad)
            self.assertEqual((code, err.strip()), (1, sl_cli.MSG_BOARD_WRITE_CHANGED), out)
        self.fixture(titles={"c01": "Retitled one", "c02": "Title two", "c03": "Title three"})
        code, out, err = self.write("c01", found["c01"][1])   # la huella de antes del cambio de la carga
        self.assertEqual((code, err.strip()), (1, sl_cli.MSG_BOARD_WRITE_CHANGED), out)
        self.assertEqual(self.fake.writes(), [])
        self.assertFalse(os.path.exists(self.map_path()))

    def test_c1_the_fingerprint_of_another_read_does_not_confirm_after_the_board_changed(self):
        code, found, out, err = self.read()
        self.fake.add(*ttl.bm_args("c01"))   # alguien creo la tarjeta de c01 entre la lectura y la escritura
        code, out, err = self.write("c01", found["c01"][1])
        self.assertEqual(code, 1, out)
        self.assertEqual(self.fake.writes(), [])

    def test_c2_matches_are_never_saved_by_a_read_or_a_declined_write(self):
        self.create("c01")
        os.remove(self.map_path())   # la tarjeta de c01 existe en Trello pero el mapa no la conoce
        code, found, out, err = self.read()
        self.assertEqual(code, 0, out)
        self.assertIn(sl_cli.MSG_BOARD_UNPAIRED % "c01", out.splitlines())
        self.assertNotIn("c01", found)
        self.assertFalse(os.path.exists(self.map_path()))
        code, out, err = self.write("c02", "0" * 12)
        self.assertEqual(code, 1)
        self.assertFalse(os.path.exists(self.map_path()))
        self.assertEqual(self.fake.count("POST"), 1)

    def test_c2_a_key_without_an_action_leaves_its_match_unsaved(self):
        self.create("c01")
        os.remove(self.map_path())
        code, out, err = self.write("c01", "0" * 12)
        self.assertEqual((code, err.strip()), (1, sl_cli.MSG_BOARD_NOTHING % "c01"), out)
        self.assertIn(sl_cli.MSG_BOARD_UNPAIRED % "c01", out.splitlines())
        self.assertFalse(os.path.exists(self.map_path()))

    def test_c2_a_confirmed_write_saves_the_matches_with_it(self):
        self.create("c01")
        os.remove(self.map_path())
        code, found, out, err = self.read()
        code, out, err = self.write("c02", found["c02"][1])
        self.assertEqual((code, err), (0, ""), out)
        self.assertEqual(out.splitlines()[1:], ["Resumen:", "- Se creo la tarjeta c02.", "Resultado: creada",
                                                sl_cli.MSG_BOARD_PAIRED_SAVED % "c01", SAVED])
        self.assertEqual(sorted(self.map_cards()), ["c01", "c02"])
        self.assertEqual(self.fake.count("POST"), 2)   # c01 no se volvio a crear

    def test_c3_a_failure_after_saving_matches_says_the_map_changed(self):
        self.create("c01")
        os.remove(self.map_path())
        code, found, out, err = self.read()
        self.fake.script["POST"].append(("error", "timeout"))
        code, out, err = self.write("c02", found["c02"][1])
        self.assertEqual(code, 1, out)
        motive, step = sl_cli.BOARD_PLAIN["create_unknown"]
        self.assertEqual(out.splitlines()[1:], ["Resumen:", "- Atencion: %s (c02). Que hacer: %s." % (motive, step),
                                                sl_cli.MSG_BOARD_PAIRED_BEFORE % "c01", SAVED])
        self.assertIn(sl_cli.MSG_BOARD_MAP_CHANGED, err.splitlines())
        self.assertIn(st.TrelloError("create_unknown").args[0], err)
        self.assertEqual(sorted(self.map_cards()), ["c01"])

    def test_a_failing_save_of_a_match_makes_no_further_request(self):
        self.create("c01")
        os.remove(self.map_path())
        code, found, out, err = self.read()
        posts = self.fake.count("POST")
        code, out, err = self.write("c02", found["c02"][1], patches=(mock.patch.object(sl_cli, "_board_write", return_value=None),))
        self.assertEqual(code, 1, out)
        self.assertIn(sl_cli.MSG_BOARD_PERSIST_MATCH, err.splitlines())
        self.assertNotIn(st.TrelloError("persist_failed").args[0], err.splitlines())
        self.assertEqual(self.fake.count("POST"), posts)
        self.assertNotIn(SAVED, out.splitlines())
        self.assertFalse(os.path.exists(self.map_path()))

    def test_a_failure_after_saving_some_matches_lists_the_saved_keys(self):
        self.create("c01")
        self.create("c02")
        os.remove(self.map_path())
        code, found, out, err = self.read()
        real = sl_cli._board_write
        calls = []

        def flaky(root, rel, content, etag):
            calls.append(rel)
            return real(root, rel, content, etag) if len(calls) == 1 else None

        code, out, err = self.write("c03", found["c03"][1], patches=(mock.patch.object(sl_cli, "_board_write", flaky),))
        self.assertEqual(code, 1, out)
        self.assertEqual(len(calls), 2)
        self.assertIn(sl_cli.MSG_BOARD_PERSIST_MATCH, err.splitlines())
        self.assertIn(sl_cli.MSG_BOARD_PAIRED_BEFORE % "c01", out.splitlines())
        self.assertIn(SAVED, out.splitlines())
        self.assertIn(sl_cli.MSG_BOARD_MAP_CHANGED, err.splitlines())
        self.assertEqual(sorted(self.map_cards()), ["c01"])

    def test_a_failure_after_creating_does_not_list_matches_when_there_were_none(self):
        code, found, out, err = self.read()
        self.fake.script["POST"].append(("error", "timeout"))
        code, out, err = self.write("c01", found["c01"][1])
        self.assertEqual(code, 1, out)
        self.assertNotIn("antes del fallo", out)

    def interrupted_write(self, patches, key="c02"):
        self.create("c01")
        os.remove(self.map_path())
        code, found, out, err = self.read()
        return self.write(key, found[key][1], patches=patches)

    def test_ctrl_c_during_the_create_after_saving_a_match_says_the_map_changed(self):
        real = self.fake.send

        def send(method, path, body, headers, timeout, max_bytes, deadline):
            if method == "POST":
                raise KeyboardInterrupt
            return real(method, path, body, headers, timeout, max_bytes, deadline)

        code, out, err = self.interrupted_write((mock.patch.object(self.fake, "send", send),))
        self.assertEqual(code, 130, out + err)
        self.assertIn(SAVED, out.splitlines())
        self.assertIn(sl_cli.MSG_BOARD_MAP_CHANGED, err.splitlines())
        self.assertEqual(sorted(self.map_cards()), ["c01"])

    def test_ctrl_c_right_after_the_map_is_replaced_still_says_the_map_changed(self):
        real = sl_cli._board_write

        def after(root, rel, content, etag):
            real(root, rel, content, etag)
            raise KeyboardInterrupt

        code, out, err = self.interrupted_write((mock.patch.object(sl_cli, "_board_write", after),))
        self.assertEqual(code, 130, out + err)
        self.assertIn(SAVED, out.splitlines())
        self.assertIn(sl_cli.MSG_BOARD_MAP_CHANGED, err.splitlines())
        self.assertEqual(sorted(self.map_cards()), ["c01"])

    def test_ctrl_c_before_the_map_is_replaced_says_nothing_changed(self):
        def before(root, rel, content, etag):
            raise KeyboardInterrupt

        code, out, err = self.interrupted_write((mock.patch.object(sl_cli, "_board_write", before),))
        self.assertEqual(code, 130, out + err)
        self.assertNotIn(SAVED, out.splitlines())
        self.assertNotIn(sl_cli.MSG_BOARD_MAP_CHANGED, err)
        self.assertFalse(os.path.exists(self.map_path()))

    def test_a_read_with_an_invalid_key_in_a_write_fails_closed_and_prints_nothing_of_it(self):
        import types
        real = st.preview_step

        def bad(client, list_id, rows, mapping):
            out = real(client, list_id, rows, mapping)
            out["writes"] = list(out["writes"]) + [types.SimpleNamespace(key="c09\x1b[31m", op="create", fingerprint="0" * 12)]
            return out

        code, out, err = self.run_board("read", "--confirm", self.token(), patches=(mock.patch.object(st, "preview_step", bad),))
        self.assertEqual(code, 1)
        self.assertIn(sl_cli.MSG_BOARD_BAD_KEY, err.splitlines())
        self.assertNotIn("Escritura:", out)
        self.assertNotIn("\x1b", out + err)

    def test_a_failing_save_after_creating_is_recovered_by_the_marker_next_time(self):
        code, found, out, err = self.read()
        code, out, err = self.write("c01", found["c01"][1], patches=(mock.patch.object(sl_cli, "_board_write", return_value=None),))
        self.assertEqual(code, 1, out)
        self.assertEqual(self.fake.count("POST"), 1)
        self.assertNotIn(SAVED, out.splitlines())
        self.assertFalse(os.path.exists(self.map_path()))
        code, found, out, err = self.read()
        self.assertIn(sl_cli.MSG_BOARD_UNPAIRED % "c01", out.splitlines())
        self.assertNotIn("c01", found)
        code, out, err = self.write("c02", found["c02"][1])
        self.assertEqual(code, 0, out + err)
        self.assertEqual(sorted(self.map_cards()), ["c01", "c02"])
        self.assertEqual(self.fake.count("POST"), 2)

    def test_the_map_etag_chain_saves_two_ids_in_one_invocation(self):
        self.create("c01")
        self.create("c02")
        os.remove(self.map_path())
        code, found, out, err = self.read()
        code, out, err = self.write("c03", found["c03"][1])
        self.assertEqual((code, err), (0, ""), out)
        self.assertEqual(sorted(self.map_cards()), ["c01", "c02", "c03"])

    def test_a_mapped_card_missing_from_trello_blocks_the_write_and_keeps_the_map(self):
        code, found, out, err = self.read()
        with open(self.map_path(), "wb") as f:
            f.write(bm.serialize_map({"schema": 1, "cards": {"c03": "c" * 24}}).encode("ascii"))
        code, out, err = self.write("c01", found["c01"][1])
        self.assertEqual(self.fake.writes(), [])
        with open(self.map_path(), "rb") as f:
            self.assertEqual(bm.parse_map(f.read().decode("ascii"))["cards"], {"c03": "c" * 24})
        self.assertEqual(code, 1, out)

    def test_an_archived_card_is_skipped_alone(self):
        self.create_all()
        tid = self.map_cards()["c01"]
        self.fake.cards[tid]["closed"] = True
        self.fixture(titles={"c01": "Title one", "c02": "Another two", "c03": "Title three"})
        code, found, out, err = self.read()
        self.assertEqual((code, sorted(found)), (0, ["c02"]), out)
        self.assertIn(sl_cli.MSG_BOARD_ARCHIVED % ("c01", "c01"), out.splitlines())
        code, out, err = self.write("c01", "0" * 12)
        self.assertEqual(code, 1, out)
        self.assertIn(sl_cli.MSG_BOARD_ARCHIVED % ("c01", "c01"), out.splitlines())
        code, out, err = self.write("c02", found["c02"][1])
        self.assertEqual((code, err), (0, ""), out)
        self.assertEqual(self.fake.count("PUT"), 1)
        self.assertEqual(self.fake.count("POST"), 3)   # c01 no se recreo
        self.assertTrue(self.fake.cards[tid]["closed"])

    def test_a_hidden_archived_card_is_read_by_id_and_still_skipped(self):
        self.create_all()
        tid = self.map_cards()["c01"]
        self.fake.cards[tid]["closed"] = True
        self.fake.hide_closed = True
        code, found, out, err = self.read()
        self.assertEqual(code, 0, out)
        self.assertIn(sl_cli.MSG_BOARD_ARCHIVED % ("c01", "c01"), out.splitlines())
        self.assertEqual(found, {})
        self.assertEqual(self.fake.count("POST"), 3)

    def test_rate_limits_are_retried_and_then_fail_closed(self):
        code, found, out, err = self.read()
        self.fake.script["POST"] += [("status", 429), ("status", 429)]
        code, out, err = self.write("c01", found["c01"][1])
        self.assertEqual((code, err), (0, ""), out)
        self.assertEqual(self.clock.sleeps[-2:], [2, 4])
        self.fake.script["POST"] += [("status", 429)] * 4
        code, found, out, err = self.read()
        code, out, err = self.write("c02", found["c02"][1])
        self.assertEqual(code, 1, out)
        self.assertIn(st.TrelloError("rate_limited").args[0], err)
        self.assertEqual(sorted(self.map_cards()), ["c01"])

    def test_a_server_error_on_a_post_is_unknown_and_not_retried(self):
        code, found, out, err = self.read()
        self.fake.script["POST"].append(("status", 503))
        code, out, err = self.write("c01", found["c01"][1])
        self.assertEqual(code, 1, out)
        self.assertIn(st.TrelloError("create_unknown").args[0], err)
        self.assertEqual(self.fake.count("POST"), 1)
        self.assertFalse(os.path.exists(self.map_path()))

    def test_a_failing_list_read_is_exit_1_with_a_fixed_message(self):
        self.fake.script["GETLIST"].append(("status", 500))
        code, found, out, err = self.read()
        self.assertEqual(code, 1, out)
        self.assertIn(st.TrelloError("status").args[0], err)
        self.assertEqual(self.fake.writes(), [])

    def test_the_invocation_deadline_fails_closed(self):
        code, found, out, err = self.read()
        real = self.fake.send

        def slow(method, path, body, headers, timeout, max_bytes, deadline):
            self.clock.t += st.INVOCATION_DEADLINE + 1
            return real(method, path, body, headers, timeout, max_bytes, deadline)

        self.fake.send = slow
        code, out, err = self.write("c01", found["c01"][1])
        self.assertEqual(code, 1, out)
        self.assertEqual(self.fake.writes(), [])


class Preconditions(EBase):
    def test_without_credentials_nothing_is_read_or_written(self):
        token = self.token()
        before = self.snapshot()
        for args in (("read", "--confirm", token), ("write", "c01", "--confirm", token)):
            with self.subTest(args=args):
                code, out, err = self.run_board(*args, env={})
                self.assertEqual(code, 1, out)
                self.assertIn(sl_cli.MSG_BOARD_NO_TOKEN_CREDS % "no definidas", err)
                self.assertEqual(self.fake.log, [])
                self.assertEqual(self.snapshot(), before)

    def test_bad_form_credentials_are_not_echoed_and_open_no_connection(self):
        token = self.token()
        bad = {ENV_NAMES[0]: "!" + secrets.token_hex(12), ENV_NAMES[1]: secrets.token_hex(16)}
        code, out, err = self.run_board("read", "--confirm", token, env=bad)
        self.assertEqual(code, 1)
        self.assertEqual(self.fake.log, [])
        for value in bad.values():
            self.assertNotIn(value, out + err)

    def test_without_a_board_there_is_nothing_to_do(self):
        os.remove(self.board_path())
        for args in (("read", "--confirm", "0" * 12), ("write", "c01", "--confirm", "0" * 12)):
            with self.subTest(args=args):
                code, out, err = self.run_board(*args)
                self.assertEqual((code, err.strip()), (1, sl_cli.MSG_BOARD_NO_TOKEN_NOBOARD), out)
                self.assertEqual(self.fake.log, [])

    def test_notes_with_a_problem_or_a_cut_preview_block_read_and_write(self):
        self.put_history(tbc.history_text(extra="## [9.9\n"))
        for args in (("read", "--confirm", "0" * 12), ("write", "c01", "--confirm", "0" * 12)):
            with self.subTest(args=args):
                code, out, err = self.run_board(*args)
                self.assertEqual(code, 1, out)
                self.assertIn("las notas de la release", err)
                self.assertEqual(self.fake.log, [])
        self.put_history(tbc.history_text(notes="\n".join("- " + "n" * 80 for _ in range(500))))
        for args in (("read", "--confirm", "0" * 12), ("write", "c01", "--confirm", "0" * 12)):
            with self.subTest(args=args, cut=True):
                code, out, err = self.run_board(*args)
                self.assertEqual((code, err.strip()), (1, sl_cli.MSG_BOARD_NO_TOKEN_CUT), out)
                self.assertEqual(self.fake.log, [])

    def test_a_write_for_a_key_that_has_no_row_writes_nothing(self):
        code, out, err = self.run_board("write", "c99", "--confirm", "0" * 12)
        self.assertEqual((code, err.strip()), (1, sl_cli.MSG_BOARD_NOTHING % "c99"), out)
        self.assertEqual(self.fake.writes(), [])

    def test_the_forms_are_checked_before_reading_anything(self):
        for args in (("read",), ("read", "c01", "--confirm", "0" * 12), ("write", "--confirm", "0" * 12),
                     ("write", "c01"), ("write", "zz", "--confirm", "0" * 12)):
            with self.subTest(args=args):
                code, out, err = self.run_board(*args)   # uso incorrecto: exit 2 antes de leer nada
                self.assertEqual(code, 2, (out, err))
                self.assertEqual(self.fake.log, [])


class NoLeaks(EBase):
    def full_run(self):
        self.create_all()
        self.fake.script["POST"].append(("error", "timeout"))
        self.fixture(titles={"c01": "Title one", "c02": "Title two", "c03": "Title three"})
        self.read()
        self.run_board("write", "c01", "--confirm", "0" * 12)
        self.run_board("read", "--confirm", "0" * 12, env={})
        self.run_board("read", "--confirm", self.token(), env={ENV_NAMES[0]: "!" + secrets.token_hex(12),
                                                               ENV_NAMES[1]: secrets.token_hex(16)})

    def test_the_credentials_never_reach_an_output_or_a_file(self):
        self.full_run()
        text = "\n".join(self.outputs)
        self.assert_no_leak(self.values.values(), text)
        self.assertFalse(self.tree_has(self.values.values()))

    def test_the_headers_the_engine_sends_carry_the_credential_only_as_authorization(self):
        self.create("c01")
        for entry in self.fake.log:
            self.assertEqual(entry["headers"], ["Accept", "Authorization", "Content-Type", "User-Agent"])
            self.assertNotIn("key=", entry["path"])
            self.assertNotIn("token=", entry["path"])
            for value in self.values.values():
                self.assertNotIn(value, entry["path"])
                self.assertNotIn(value, json.dumps(entry["body"]))

    def test_the_tree_scan_does_see_a_planted_credential(self):
        """Control del mutante: si una credencial acabara en un archivo del proyecto, la busqueda la ve."""
        self.create("c01")
        self.assertFalse(self.tree_has(self.values.values()))
        with open(os.path.join(self.proj, "leak.txt"), "w") as f:
            f.write("x " + list(self.values.values())[1] + " y")
        self.assertTrue(self.tree_has(self.values.values()))

    def test_no_real_connection_is_ever_opened(self):
        """Con transporte simulado ni un socket ni una conexion HTTPS: si el motor los abriera, la prueba fallaria."""
        boom = mock.Mock(side_effect=AssertionError("conexion real"))
        patches = (mock.patch.object(socket.socket, "connect", boom), mock.patch.object(socket, "getaddrinfo", boom),
                   mock.patch.object(st.HttpsTransport, "send", boom))
        self.create("c01")
        code, found, out, err = self.read()
        self.assertEqual(code, 0, out)
        code, out, err = self.write("c02", found["c02"][1], patches=patches)
        self.assertEqual(code, 0, out + err)
        boom.assert_not_called()

    def test_l1_write_with_credentials_and_no_injected_transport_does_try_the_network_but_here_it_is_cut(self):
        """Documenta L1 con control positivo: `board write` con credenciales y SIN transporte inyectado SI intenta resolver el nombre
        (los GET salen ANTES de comparar la huella). Aqui `getaddrinfo` y `connect` estan parcheados para fallar: ninguna conexion real.
        Por eso ninguna prueba que ejecute `write` en otro proceso (lanzador instalado) debe llevar credenciales."""
        self.create("c01")
        boom = mock.Mock(side_effect=OSError("cortada por la prueba"))
        patches = (mock.patch.object(socket, "getaddrinfo", boom), mock.patch.object(socket.socket, "connect", boom))
        code, out, err = self.run_board("write", "c02", "--confirm", "0" * 12, fake=None, patches=patches)
        self.assertEqual(code, 1, out + err)
        self.assertTrue(boom.called)

    def test_the_default_transport_is_none(self):
        self.assertIsNone(sl_cli._BOARD_TRANSPORT)


class Mutants(EBase):
    """Cada comprobacion clave, quitada, hace fallar la prueba que la cubre: se EJECUTA el mutante y se mira que el resultado cambie."""

    def wrong_fingerprint_write(self, patches=()):
        code, found, out, err = self.read()
        before = self.fake.count("POST")
        result = self.write("c02", found["c01"][1], patches=patches)
        return result[0], self.fake.count("POST") - before, os.path.exists(self.map_path())

    def test_a_blind_confirm_is_caught_by_the_fingerprint_tests(self):
        self.assertEqual(self.wrong_fingerprint_write(), (1, 0, False))
        blind = mock.patch.object(sl_cli, "_board_confirm", lambda fingerprint, info: True)
        # con el mutante la escritura de c02 se hace con la huella de c01: el resultado deja de ser (1, 0, False)
        self.setUp()
        self.assertEqual(self.wrong_fingerprint_write(patches=(blind,)), (0, 1, True))

    def test_a_confirm_that_compares_nothing_is_caught(self):
        def key_only(fingerprint, info):
            return info.key == "c02"
        self.assertEqual(self.wrong_fingerprint_write(), (1, 0, False))
        self.setUp()
        self.assertNotEqual(self.wrong_fingerprint_write(patches=(mock.patch.object(sl_cli, "_board_confirm", key_only),)),
                            (1, 0, False))

    def test_a_confirm_that_returns_the_fingerprint_instead_of_true_never_writes(self):
        """`True` EXACTO: una confirmacion que devuelve un valor verdadero que no es True no escribe (D9)."""
        code, found, out, err = self.read()
        loose = mock.patch.object(sl_cli, "_board_confirm", lambda fingerprint, info: info.fingerprint)
        code, out, err = self.write("c01", found["c01"][1], patches=(loose,))
        self.assertEqual(code, 1, out)
        self.assertEqual(self.fake.writes(), [])

    def test_saving_before_the_confirmation_is_caught_by_the_map_tests(self):
        real = st.sync_step

        def early(client, list_id, rows, mapping, key, confirm, persist):
            persist("c01", "a" * 24)   # el mutante guarda antes de preguntar
            return real(client, list_id, rows, mapping, key, confirm, persist)

        self.assertEqual(self.wrong_fingerprint_write(), (1, 0, False))
        self.setUp()
        mutant = mock.patch.object(st, "sync_step", early)
        self.assertEqual(self.wrong_fingerprint_write(patches=(mutant,)), (1, 0, True))

    def test_not_telling_about_the_saved_map_is_caught_by_the_c3_test(self):
        self.create("c01")
        os.remove(self.map_path())
        code, found, out, err = self.read()
        self.fake.script["POST"].append(("error", "timeout"))
        silent = mock.patch.object(sl_cli, "_board_saved_lines", lambda cur, ok: None)
        code, out, err = self.write("c02", found["c02"][1], patches=(silent,))
        self.assertEqual(code, 1)
        self.assertNotIn(SAVED, out.splitlines())    # lo que la prueba C3 exige que este
        self.assertNotIn(sl_cli.MSG_BOARD_MAP_CHANGED, err)
        self.assertTrue(os.path.exists(self.map_path()))   # y el mapa SI cambio: el aviso es lo unico que faltaba


class ModuleWiring(unittest.TestCase):
    def test_the_two_sources_of_the_limits_agree(self):
        self.assertEqual(sl_cli.BOARD_LIST_SUSPECT, st.LIST_SUSPECT)
        self.assertEqual(tuple(sl_cli.BOARD_VIEW_PROBLEMS), tuple(bm.MATCH_REASONS) + ("moved",))

    def test_preview_step_reports_how_many_cards_the_list_had(self):
        fake = ttl.FakeTrello(LIST_A)
        fake.add("x", "y")
        fake.add("z", "w")
        cred = st.read_credentials({st.ENV_KEY: "K" + secrets.token_hex(8), st.ENV_TOKEN: "T" + secrets.token_hex(8)})
        clock = ttl.Clock()
        client = st.Client(cred, transport=fake, clock=clock, sleep=clock.sleep)
        out = st.preview_step(client, LIST_A, [], bm.empty_map())
        self.assertEqual(out["listed"], 2)
        bad = st.preview_step(client, "zz", [], bm.empty_map())
        self.assertEqual((bad["code"], bad["listed"]), (1, None))


if __name__ == "__main__":
    unittest.main()
