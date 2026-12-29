"""Pruebas de la comprobacion del inquilino de tools/sl_aztoken.py (c41, FR-15 i). Sin red, sin Azure CLI real.

Los GUID y los tokens se generan en cada corrida (uuid4, secrets); ninguno es literal ni real. `az` es siempre un
ejecutor inyectado que devuelve la salida JSON simulada."""
import ast
import base64
import json
import os
import secrets
import shutil
import sys
import tempfile
import time
import unittest
import uuid
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.join(os.path.dirname(HERE), "tools")
for _p in (TOOLS, HERE):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import sl_aztoken as az  # noqa: E402
import sl_msauth  # noqa: E402
import test_sl_aztoken as tt  # noqa: E402

EXPECTED = str(uuid.uuid4())
OTHER = str(uuid.uuid4())
FIXED_MESSAGE = az.MESSAGES["tenant_check"]


def run(expected=EXPECTED, tenant=EXPECTED, payload=None, payload_obj=None, drop_tenant=False, token=None, **over):
    """Llama a get_checked_token con una salida de az simulada. Devuelve (AzToken, runner, token)."""
    if token is None:
        token = tt.jwt(payload_obj=payload_obj if payload_obj is not None or payload is not None else {"tid": tenant, "n": 1},
                       payload=payload)
    if drop_tenant:
        over["tenant"] = tt._DROP
    else:
        over.setdefault("tenant", tenant)
    runner = tt.FakeRunner(tt.ok_result(tt.az_json(token, **over)))
    return az.get_checked_token(tt.AZ_PATH, expected, environ=az._read_env(), runner=runner), runner, token


def outcome(fn):
    try:
        fn()
    except az.AzTokenError as e:
        return e
    return None


class Equal(unittest.TestCase):
    def test_same_tenant_gives_the_credential(self):
        out, runner, token = run()
        self.assertIsInstance(out.credentials, sl_msauth.MsCredentials)
        self.assertEqual(out.tenant, EXPECTED)
        self.assertEqual(len(runner.calls), 1)

    def test_only_case_differs_in_any_direction(self):
        for expected, tenant, tid in ((EXPECTED.upper(), EXPECTED, EXPECTED), (EXPECTED, EXPECTED.upper(), EXPECTED),
                                      (EXPECTED, EXPECTED, EXPECTED.upper()), (EXPECTED.upper(), EXPECTED.upper(), EXPECTED.lower())):
            with self.subTest(expected=expected == EXPECTED, tenant=tenant == EXPECTED, tid=tid == EXPECTED):
                out, _, _ = run(expected=expected, tenant=tenant, payload_obj={"tid": tid})
                self.assertEqual(out.tenant, EXPECTED)

    def test_repr_hides_the_credential_and_the_tenant(self):
        out, _, token = run()
        for text in (repr(out), str(out), format(out, "")):
            self.assertEqual(text, "AzToken(<oculto>)")
            self.assertNotIn(EXPECTED, text.lower())
            self.assertNotIn(token, text)
        self.assertEqual(out.tenant, EXPECTED)

    def test_the_credential_is_opaque(self):
        out, _, token = run()
        for text in (repr(out), str(out), repr(out.credentials), str(out.credentials), format(out.credentials, "")):
            self.assertNotIn(token, text)


class Different(unittest.TestCase):
    def check(self, **kw):
        token = tt.jwt(payload_obj=kw["payload_obj"] if "payload_obj" in kw else {"tid": kw.get("tenant", EXPECTED), "n": 1})
        with mock.patch.object(sl_msauth, "MsCredentials", side_effect=AssertionError("credencial creada")) as made:
            _, exc, st = tt.observe(lambda: run(token=token, **kw), [EXPECTED, OTHER, token])
        for text in (str(exc), repr(exc), repr(exc.args)):
            self.assertNotIn(token, text)
        self.assertIsInstance(exc, az.AzTokenError, exc)
        self.assertEqual(made.call_count, 0)
        self.assertEqual(exc.reason, "tenant_check")
        for text in (str(exc), repr(exc), repr(exc.args), exc.reason):
            self.assertNotIn(EXPECTED, text.lower())
            self.assertNotIn(OTHER, text.lower())
        self.assertEqual(str(exc), FIXED_MESSAGE)
        self.assertIsNone(exc.__cause__)
        self.assertIsNone(exc.__context__)
        self.assertEqual(st["leaks"], [])
        return exc

    def test_other_tenant_in_az_field(self):
        self.check(tenant=OTHER, payload_obj={"tid": EXPECTED})

    def test_other_tid_in_the_token(self):
        self.check(tenant=EXPECTED, payload_obj={"tid": OTHER})

    def test_payload_without_tid_fails_closed(self):
        self.check(payload_obj={"sub": "x"})
        self.check(payload_obj={})

    def test_tid_with_other_key_case_fails_closed(self):
        self.check(payload_obj={"TID": EXPECTED})
        self.check(payload_obj={"Tid": EXPECTED})

    def test_both_other(self):
        self.check(tenant=OTHER, payload_obj={"tid": OTHER})

    def test_prefix_or_extension_is_not_equal(self):
        self.check(tenant=EXPECTED[:-1] + ("0" if EXPECTED[-1] != "0" else "1"), payload_obj={"tid": EXPECTED})
        self.check(tenant=EXPECTED, payload_obj={"tid": EXPECTED + "0"})

    def test_message_is_fixed_for_every_failure(self):
        msgs = set()
        for kw in (dict(tenant=OTHER), dict(drop_tenant=True), dict(tenant="no-guid"), dict(payload=b"\xff\xfe")):
            exc = outcome(lambda: run(**kw))
            msgs.add(str(exc))
        self.assertEqual(msgs, {FIXED_MESSAGE})


class FailClosed(unittest.TestCase):
    def failing(self, **kw):
        with mock.patch.object(sl_msauth, "MsCredentials", side_effect=AssertionError("credencial creada")) as made:
            exc = outcome(lambda: run(**kw))
        self.assertIsNotNone(exc)
        self.assertEqual(made.call_count, 0)
        self.assertEqual(str(exc), az.MESSAGES[exc.reason])
        return exc

    def test_az_tenant_missing_wrong_form_or_type(self):
        self.assertEqual(self.failing(drop_tenant=True).reason, "tenant_check")
        for value in ("no-guid", "", EXPECTED[:-1], "{" + EXPECTED + "}", 5, None, [EXPECTED], {"a": EXPECTED}, " " + EXPECTED):
            with self.subTest(value=repr(value)[:12]):
                self.assertEqual(self.failing(tenant=value).reason, "tenant_check")

    def test_tid_unreadable_or_of_other_type(self):
        payloads = {
            "not base64 json": b"no es json",
            "invalid utf8": b"\xff\xfe\xfd",
            "list": b'[1, 2]',
            "string": b'"x"',
            "nan": ('{"tid": "%s", "x": NaN}' % EXPECTED).encode(),
            "duplicate": ('{"tid": "%s", "tid": "%s"}' % (EXPECTED, EXPECTED)).encode(),
            "deep": ('{"tid": "%s", "a": %s1%s}' % (EXPECTED, "[" * 40, "]" * 40)).encode(),
        }
        for name, raw in payloads.items():
            with self.subTest(name):
                self.assertEqual(self.failing(payload=raw).reason, "tenant_check")
        for value in (5, None, [EXPECTED], {"a": 1}, True, "", EXPECTED[:-1]):
            with self.subTest(tid=repr(value)[:12]):
                self.assertEqual(self.failing(payload_obj={"tid": value}).reason, "tenant_check")

    def test_payload_segment_with_bad_alphabet_or_shape(self):
        token = "aaaa.b.c"
        res = tt.ok_result(tt.az_json(token, tenant=EXPECTED))
        exc = outcome(lambda: az.get_checked_token(tt.AZ_PATH, EXPECTED, environ=az._read_env(), runner=tt.FakeRunner(res)))
        self.assertEqual(exc.reason, "tenant_check")

    def test_huge_payload_is_bounded(self):
        big = tt.jwt(payload_obj={"tid": EXPECTED, "p": "x" * 7000})  # payload mayor que el tope del token
        res = tt.ok_result(tt.az_json(big, tenant=EXPECTED))
        exc = outcome(lambda: az.get_checked_token(tt.AZ_PATH, EXPECTED, environ=az._read_env(), runner=tt.FakeRunner(res)))
        self.assertEqual(exc.reason, "shape")
        mid = tt.jwt(payload_obj={"tid": EXPECTED, "p": "x" * 3000})
        out = az.get_checked_token(tt.AZ_PATH, EXPECTED, environ=az._read_env(),
                                   runner=tt.FakeRunner(tt.ok_result(tt.az_json(mid, tenant=EXPECTED))))
        self.assertEqual(out.tenant, EXPECTED)

    def test_variable_absent_or_invalid_runs_nothing(self):
        class Sub(str):
            pass
        for value in (None, "", "no-guid", 5, b"x", EXPECTED[:-1], "  " + EXPECTED, EXPECTED + "\n", Sub(EXPECTED), [EXPECTED]):
            with self.subTest(value=repr(value)[:14]):
                runner = tt.FakeRunner(tt.ok_result(tt.az_json(tt.fresh_token())))
                _, exc, st = tt.observe(lambda: az.get_checked_token(tt.AZ_PATH, value, environ=az._read_env(), runner=runner),
                                        [EXPECTED])
                self.assertIsInstance(exc, az.AzTokenError)
                self.assertEqual(exc.reason, "tenant_config")
                self.assertEqual(runner.calls, [])
                self.assertEqual(st["procs"], [])
                self.assertEqual(str(exc), az.MESSAGES["tenant_config"])
                if str(value):
                    self.assertNotIn(str(value), str(exc))

    def test_expected_tenant_is_mandatory(self):
        with self.assertRaises(TypeError):
            az.get_checked_token(tt.AZ_PATH)
        self.assertFalse(hasattr(az, "get_token"))

    def test_msauth_config_reader_feeds_it(self):
        env = {sl_msauth.ENV_TENANT: EXPECTED.upper(), sl_msauth.ENV_CLIENT_ID: str(uuid.uuid4())}
        cfg = sl_msauth.read_config(env)
        out, _, _ = run(expected=cfg.tenant)
        self.assertEqual(out.tenant, EXPECTED)

    def test_read_tenant_feeds_it_without_a_client_id(self):
        out, _, _ = run(expected=sl_msauth.read_tenant({sl_msauth.ENV_TENANT: EXPECTED.upper()}))
        self.assertEqual(out.tenant, EXPECTED)
        for env in ({}, {sl_msauth.ENV_TENANT: "no-guid"}, {sl_msauth.ENV_TENANT: ""}):
            runner = tt.FakeRunner(tt.ok_result(tt.az_json(tt.fresh_token())))
            exc = outcome(lambda: az.get_checked_token(tt.AZ_PATH, sl_msauth.read_tenant(env), environ=az._read_env(),
                                                       runner=runner))
            self.assertEqual(exc.reason, "tenant_config")
            self.assertEqual(runner.calls, [])


class Static(unittest.TestCase):
    def test_only_the_checked_entry_builds_tokens(self):
        tree = ast.parse(tt.source())
        owners = {}
        for fn in ast.walk(tree):
            if isinstance(fn, ast.FunctionDef):
                for node in ast.walk(fn):
                    if isinstance(node, ast.Call):
                        name = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", "")
                        if name in ("AzToken", "MsCredentials"):
                            owners.setdefault(name, []).append(fn.name)
        self.assertEqual(owners, {"AzToken": ["get_checked_token"], "MsCredentials": ["get_checked_token"]})
        public = [n.name for n in tree.body if isinstance(n, ast.FunctionDef) and not n.name.startswith("_")]
        self.assertEqual(public, ["get_checked_token"])

    def test_the_comparison_precedes_the_credential(self):
        text = tt.source()
        self.assertLess(text.index('reason = "tenant_check"'), text.index("creds = sl_msauth.MsCredentials"))

    def test_the_static_verifier_of_c40_still_passes(self):
        self.assertEqual(tt.static_problems(tt.source()), [])


class Mutants(unittest.TestCase):
    """Cada regla del control: el modulo con la regla rota hace fallar el escenario que el real pasa
    (12 mutantes mas la prueba de referencia `test_baseline`)."""

    CHECK = ('        if reason is None and (shaped[2] != expected or not _claims_tid_ok(shaped[0], expected)):\n'
             '            reason = "tenant_check"\n')

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="sl-aztenant-mut-")
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def mod(self, *pairs):
        return tt.load(tt.mutate(*pairs), self.tmp)

    def result(self, mod, expected=EXPECTED, tenant=EXPECTED, **kw):
        token = tt.jwt(payload_obj=kw.pop("payload_obj", {"tid": tenant}), payload=kw.pop("payload", None))
        runner = tt.FakeRunner(mod.Result(*tt.ok_result(tt.az_json(token, tenant=tenant))))
        try:
            return mod.get_checked_token(tt.AZ_PATH, expected, environ=az._read_env(), runner=runner)
        except mod.AzTokenError as e:
            return e

    def real_fails(self, **kw):
        out = self.result(az, **kw)
        self.assertIsInstance(out, az.AzTokenError)
        self.assertEqual(out.reason, "tenant_check")
        return out

    def test_baseline(self):
        mod = tt.load(tt.source(), self.tmp)
        self.assertNotIsInstance(self.result(mod), Exception)
        self.assertNotIsInstance(self.result(mod, expected=EXPECTED.upper()), Exception)

    def test_comparison_removed(self):
        mod = self.mod((self.CHECK, "        if False:\n            reason = \"tenant_check\"\n"))
        self.assertNotIsInstance(self.result(mod, tenant=OTHER, payload_obj={"tid": OTHER}), Exception)
        self.real_fails(tenant=OTHER, payload_obj={"tid": OTHER})

    def test_az_tenant_not_compared(self):
        mod = self.mod(("shaped[2] != expected or not _claims", "False or not _claims"))
        self.assertNotIsInstance(self.result(mod, tenant=OTHER, payload_obj={"tid": EXPECTED}), Exception)
        self.real_fails(tenant=OTHER, payload_obj={"tid": EXPECTED})

    def test_tid_ignored(self):
        mod = self.mod(("or not _claims_tid_ok(shaped[0], expected)", "or False"))
        self.assertNotIsInstance(self.result(mod, tenant=EXPECTED, payload_obj={"tid": OTHER}), Exception)
        self.real_fails(tenant=EXPECTED, payload_obj={"tid": OTHER})

    def test_no_normalization_of_case(self):
        mod = self.mod(("        return value.lower()\n", "        return value\n"))
        out = self.result(mod, expected=EXPECTED.upper())
        self.assertIsInstance(out, mod.AzTokenError)
        self.assertEqual(out.reason, "tenant_check")
        self.assertNotIsInstance(self.result(az, expected=EXPECTED.upper()), Exception)

    def test_az_tenant_none_accepted(self):
        mod = self.mod(("shaped[2] != expected or", "(shaped[2] is not None and shaped[2] != expected) or"))
        token = tt.jwt(payload_obj={"tid": EXPECTED})
        runner = tt.FakeRunner(mod.Result(*tt.ok_result(tt.az_json(token, tenant="no-guid"))))
        got = mod.get_checked_token(tt.AZ_PATH, EXPECTED, environ=az._read_env(), runner=runner)
        self.assertIsNone(got.tenant)
        real = outcome(lambda: az.get_checked_token(
            tt.AZ_PATH, EXPECTED, environ=az._read_env(), runner=tt.FakeRunner(tt.ok_result(tt.az_json(token, tenant="no-guid")))))
        self.assertIsInstance(real, az.AzTokenError)
        self.assertEqual(real.reason, "tenant_check")

    def test_credential_returned_despite_the_failed_comparison(self):
        # el mutante crea la credencial aunque la comparacion fallo: el control debe impedir llegar a MsCredentials
        text = tt.source()
        mutated = text.replace("        if reason is None:\n            try:\n                creds = sl_msauth.MsCredentials(shaped[0])",
                               "        if reason in (None, \"tenant_check\"):\n            reason = None\n            try:\n                creds = sl_msauth.MsCredentials(shaped[0])")
        self.assertNotEqual(mutated, text)
        mod2 = tt.load(mutated, self.tmp)
        self.assertNotIsInstance(self.result(mod2, tenant=OTHER, payload_obj={"tid": OTHER}), Exception)
        self.real_fails(tenant=OTHER, payload_obj={"tid": OTHER})

    def test_depth_limit_removed(self):
        mod = self.mod(("def _depth_ok(text):\n    depth = 0", "def _depth_ok(text):\n    return True\n    depth = 0"))
        raw = ('{"tid": "%s", "a": %s1%s}' % (EXPECTED, "[" * 40, "]" * 40)).encode()
        self.assertNotIsInstance(self.result(mod, payload=raw), Exception)
        self.real_fails(payload=raw)

    def test_undecodable_payload_accepted(self):
        mod = self.mod(("    except (ValueError, RecursionError):\n        ok = False\n    return ok\n\n\ndef get_checked_token",
                        "    except (ValueError, RecursionError):\n        ok = True\n    return ok\n\n\ndef get_checked_token"))
        self.assertNotIsInstance(self.result(mod, payload=b"no es json"), Exception)
        self.real_fails(payload=b"no es json")

    def test_duplicate_claims_accepted(self):
        mod = self.mod(('        if key in out:\n            raise ValueError("clave repetida")\n', ""))
        raw = ('{"tid": "%s", "tid": "%s"}' % (OTHER, EXPECTED)).encode()
        self.assertNotIsInstance(self.result(mod, payload=raw), Exception)
        self.real_fails(payload=raw)

    TID_OK = 'ok = "tid" in claims and _guid(claims["tid"]) == expected'

    def test_tid_type_not_checked(self):
        mod = self.mod((self.TID_OK, 'ok = "tid" in claims and True'))
        self.assertNotIsInstance(self.result(mod, payload_obj={"tid": 5}), Exception)
        self.real_fails(payload_obj={"tid": 5})

    def test_missing_tid_accepted(self):
        mod = self.mod((self.TID_OK, 'ok = "tid" not in claims or _guid(claims["tid"]) == expected'))
        for obj in ({"sub": "x"}, {"TID": EXPECTED}, {}):
            self.assertNotIsInstance(self.result(mod, payload_obj=obj), Exception)
            self.real_fails(payload_obj=obj)

    def test_invalid_expected_not_rejected(self):
        mod = self.mod(('    if expected is None:\n        raise AzTokenError("tenant_config")\n', "    pass\n"))
        mutant_runner = tt.FakeRunner(mod.Result(*tt.ok_result(tt.az_json(tt.fresh_token()))))
        exc = outcome_mod(mod, lambda: mod.get_checked_token(tt.AZ_PATH, None, environ=az._read_env(), runner=mutant_runner))
        self.assertIsInstance(exc, mod.AzTokenError)
        self.assertEqual(exc.reason, "tenant_check")
        self.assertEqual(len(mutant_runner.calls), 1)
        real_runner = tt.FakeRunner(tt.ok_result(tt.az_json(tt.fresh_token())))
        self.assertEqual(outcome(lambda: az.get_checked_token(tt.AZ_PATH, None, environ=az._read_env(),
                                                              runner=real_runner)).reason, "tenant_config")
        self.assertEqual(real_runner.calls, [])

    def test_message_echoes_the_tenant(self):
        mod = self.mod(('    if reason is not None:\n        raise AzTokenError(reason)\n    return result',
                        '    if reason is not None:\n        e = AzTokenError(reason)\n        e.args = (reason + str(expected),)\n        raise e\n    return result'))
        out = self.result(mod, tenant=OTHER, payload_obj={"tid": OTHER})
        self.assertIn(EXPECTED, str(out))
        self.assertNotIn(EXPECTED, str(self.real_fails(tenant=OTHER, payload_obj={"tid": OTHER})))


def outcome_mod(mod, fn):
    try:
        return fn()
    except mod.AzTokenError as e:
        return e


class NoNetwork(unittest.TestCase):
    def test_no_process_no_network_no_write(self):
        _, exc, st = tt.observe(lambda: run(), [])
        self.assertIsNone(exc)
        self.assertEqual((st["procs"], st["net"], st["writes"]), ([], [], []))
        _, exc, st = tt.observe(lambda: run(tenant=OTHER, payload_obj={"tid": OTHER}), [])
        self.assertIsInstance(exc, az.AzTokenError)
        self.assertEqual((st["procs"], st["net"], st["writes"]), ([], [], []))


if __name__ == "__main__":
    unittest.main()
