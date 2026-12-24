"""Pruebas de aceptacion de tools/sl_trello.py contra un servicio simulado (tarjeta c04, T6). Se leen como evidencia.

Cada criterio de la tarjeta tiene su clase:

  Criterio 1 (sin respuesta afirmativa no hay ninguna peticion de escritura)   -> C1NoAnswerNoRequest
              ("ninguna peticion" se interpreta como ninguna peticion de ESCRITURA, POST o PUT: las lecturas GET ocurren
              ANTES de preguntar, porque la pregunta lleva la huella de lo leido; es coherente con FR-04)
  Criterio 2 (credenciales ausentes, respuesta inesperada o plazo vencido:
              codigo distinto de 0, mensaje fijo, sin escribir mas)              -> C2FailClosed
  Criterio 3 (ninguna salida contiene la credencial de prueba)                 -> C3NoSecretInOutput
  Criterio 4 (la credencial de prueba no esta en el arbol tras sincronizar)    -> C4TreeScan
  Criterio 5 (cada peticion lleva plazo y tope de tamano de respuesta)         -> C5Limits
  Criterio 6 (las pruebas del modulo pasan por modulo y sin red)               -> NoNetwork
              (la corrida de `tests.test_sl_trello` entera, en un `python -I -B` con el hook de eventos, no produce
              ningun evento de red; `tests.test_sl_trello_accept` no se corre dentro de si mismo)

La credencial se GENERA en cada corrida (tests/test_sl_trello.py, `fresh`): ningun literal. El servicio simulado (`Spy`) es en
proceso, sin sockets, y registra ademas los valores de las cabeceras. Los mutantes se EJECUTAN: cada uno debe hacer fallar el
verificador correspondiente, para demostrar que la prueba ve lo que dice ver. Este archivo no escribe nada en el repositorio real:
el proyecto con git es una carpeta temporal y el repositorio real solo se LEE (git ls-files y lectura de archivos).
"""

import contextlib
import io
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import traceback
import unittest
import urllib.parse
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
sys.path.insert(0, HERE)
sys.path.insert(0, TOOLS)

import product_ref as pr  # noqa: E402
import sl_boardmap as bm  # noqa: E402
import sl_trello as st  # noqa: E402
import test_sl_cli as tc  # noqa: E402
import test_sl_trello as tt  # noqa: E402

row = tt.row
GIT = shutil.which("git")


class Spy(tt.FakeTrello):
    """Servicio simulado que ademas guarda los valores de las cabeceras y el plazo restante de cada peticion."""

    def __init__(self, clock=None):
        tt.FakeTrello.__init__(self)
        self.headers_log = []
        self.left = []
        self.clock = clock

    def send(self, method, path, body, headers, timeout, max_bytes, deadline):
        self.headers_log.append(dict(headers))
        if self.clock is not None:
            self.left.append(deadline - self.clock())
        return tt.FakeTrello.send(self, method, path, body, headers, timeout, max_bytes, deadline)


class Case(tt.EngineCase):
    """Base: motor + Spy, con credencial generada por corrida."""

    def reset(self):
        tt.EngineCase.reset(self)
        self.fake = Spy(self.clock)

    def kinds(self):
        out = set()
        for entry in self.fake.log:
            kind = "list" if "/lists/" in entry["path"] else "card"
            out.add((entry["method"], kind))
        return out


def boom(info):
    raise RuntimeError("la confirmacion fallo")


NOT_YES = (("False", lambda info: False), ("None", lambda info: None), ("1", lambda info: 1),
           ("texto si", lambda info: "si"), ("texto True", lambda info: "True"), ("lanza", boom))


class C1NoAnswerNoRequest(Case):
    """Criterio 1: sin respuesta afirmativa exacta (True) no se hace ninguna peticion de escritura (POST o PUT)."""

    def fixture(self):
        # c01 ya existe y cambio de titulo (accion update); c02 es nueva (accion create).
        self.create([row()])
        return [row(title="Titulo cambiado"), row(key="c02")]

    def test_the_plan_has_both_a_create_and_an_update(self):
        rows = self.fixture()
        ops = sorted(info.op for info in self.preview(rows)["writes"])
        self.assertEqual(ops, ["create", "update"])

    def test_a_non_affirmative_answer_sends_no_post_and_no_put_for_each_action(self):
        rows = self.fixture()
        for key, op in (("c01", "update"), ("c02", "create")):
            for name, confirm in NOT_YES:
                before = len(self.fake.writes())
                saved = list(self.persisted)
                asked = []

                def spying(info, confirm=confirm):
                    asked.append(info.op)
                    return confirm(info)

                result = self.sync(rows, key, confirm=spying)
                self.assertEqual(asked, [op], (key, name))
                self.assertEqual(len(self.fake.writes()), before, (key, name))
                self.assertEqual(self.persisted, saved, (key, name))
                if name == "lanza":
                    self.assertEqual((result["code"], result["reason"]), (1, "confirm_failed"))
                else:
                    self.assertEqual((result["code"], result["status"]), (0, "declined"), (key, name))
        self.assertEqual([e["method"] for e in self.fake.writes()], ["POST"])  # solo la del fixture

    def test_the_preview_never_writes(self):
        rows = self.fixture()
        before = len(self.fake.writes())
        self.preview(rows)
        self.assertEqual(len(self.fake.writes()), before)

    def test_only_an_exact_true_writes(self):
        rows = self.fixture()
        self.sync(rows, "c02", confirm=lambda info: True)
        self.assertEqual([e["method"] for e in self.fake.writes()], ["POST", "POST"])

    def test_without_credentials_no_request_of_any_kind_is_made(self):
        key, token = self.key, self.token
        for environ in ({}, {st.ENV_KEY: key}, {st.ENV_TOKEN: token}, {st.ENV_KEY: "", st.ENV_TOKEN: ""}):
            with self.assertRaises(st.TrelloError) as ctx:
                st.read_credentials(environ)
            self.assertEqual(ctx.exception.reason, "no_credentials")
        with self.assertRaises(st.TrelloError) as ctx:
            st.Client(None, transport=self.fake)
        self.assertEqual(ctx.exception.reason, "bad_credentials")
        self.assertEqual(self.fake.log, [])

    def test_a_client_whose_credentials_became_invalid_makes_no_request_through_the_engine(self):
        cred = st.read_credentials(tt.env(self.key, self.token))
        client = st.Client(cred, transport=self.fake, clock=self.clock, sleep=self.clock.sleep)
        cred._token = "valor no valido"  # mutacion posterior: _auth_header vuelve a comprobar la forma
        for step in ("c01", "c02"):
            result = st.sync_step(client, tt.LIST_A, [row(), row(key="c02")], self.mapping, step, lambda info: True,
                                  self.persist)
            self.assertEqual((result["code"], result["reason"]), (1, "bad_credentials"))
        self.assertEqual(st.preview_step(client, tt.LIST_A, [row()], self.mapping)["reason"], "bad_credentials")
        self.assertEqual(self.fake.log, [])
        self.assertEqual(self.persisted, [])


class C2FailClosed(Case):
    """Criterio 2: credenciales ausentes, respuesta inesperada o plazo vencido: code 1, reason de REASONS, sin peticiones de
    mas y sin llamar a persist. Que el mensaje de cada reason es fijo y sin datos lo demuestra la clase Errors de
    tests/test_sl_trello.py; aqui solo se comprueba el reason (c05 traduce reason a mensaje)."""

    def assertFailed(self, result, reason):
        self.assertEqual(result["code"], 1, result)
        self.assertEqual(result["reason"], reason, result)
        self.assertIn(result["reason"], st.REASONS)
        self.assertNotIn("status", result)

    def test_no_credentials_is_a_fixed_message_and_no_request(self):
        err = tt.assert_trello(self, lambda: st.read_credentials({}), "no_credentials")
        self.assertEqual(str(err), "faltan las credenciales de Trello en el entorno")

    def test_an_unexpected_list_answer_fails_closed_with_one_request(self):
        cases = (("status", 500, "status"), ("status", 404, "status"), ("status", 302, "redirect"),
                 ("body", b"{rota", "bad_json"), ("body", b"", "bad_json"), ("body", b'{"a": 1}', "bad_response"),
                 ("body", b"[1]", "bad_response"), ("body", b'[{"id": "zz", "name": 1}]', "bad_response"),
                 ("error", "timeout", "timeout"))
        for step in cases:
            self.reset()
            self.fake.script["GETLIST"].append(step[:2])
            result = self.sync([row()], "c01")
            self.assertFailed(result, step[2])
            self.assertEqual(len(self.fake.log), 1, step)
            self.assertEqual(self.fake.log[0]["method"], "GET")
            self.assertEqual(self.fake.writes(), [])
            self.assertEqual(self.persisted, [], step)

    def test_a_lost_or_rejected_post_stops_without_repeating_or_persisting(self):
        for step in (("status", 500), ("status", 503), ("body", b'{"id": "zz"}'), ("body", b"no es json"),
                     ("error", "timeout"), ("error", "connection")):
            self.reset()
            self.fake.script["POST"].append(step)
            result = self.sync([row()], "c01")
            self.assertFailed(result, "create_unknown")
            self.assertEqual(self.fake.count("POST"), 1, step)
            self.assertEqual(self.persisted, [], step)

    def test_a_rejected_post_names_its_reason_and_does_not_persist(self):
        self.fake.script["POST"].append(("status", 400))
        result = self.sync([row()], "c01")
        self.assertFailed(result, "status")
        self.assertEqual((self.fake.count("POST"), self.persisted), (1, []))

    def test_an_unexpected_put_answer_fails_closed_after_one_put(self):
        self.create([row()])
        saved = list(self.persisted)
        for step, reason in ((("status", 500), "status"), (("body", b"[]"), "bad_response"), (("body", b"{rota"), "bad_json"),
                             (("error", "timeout"), "timeout")):
            before = len(self.fake.log)
            self.fake.script["PUT"].append(step)
            result = self.sync([row(title="Otro %s" % reason)], "c01")
            self.assertFailed(result, reason)
            sent = [e["method"] for e in self.fake.log[before:]]
            self.assertEqual(sent.count("PUT"), 1, step)
            self.assertEqual(self.persisted, saved)

    def test_an_expired_deadline_never_reaches_the_network(self):
        factory = tt.Factory(tt.Resp(200, b"[]"))
        transport = st.HttpsTransport(factory, clock=self.clock)
        err = tt.assert_trello(self, lambda: transport.send("GET", tt.LIST_PATH, None, {}, 15, st.RESPONSE_MAX,
                                                            self.clock() - 1), "timeout")
        self.assertEqual(str(err), st._MESSAGES["timeout"])
        self.assertEqual(factory.log, [])

    def test_a_deadline_that_expires_while_reading_fails_closed_through_the_engine(self):
        factory = tt.Factory(tt.Resp(200, b"[]", clock=self.clock, tick=st.REQUEST_DEADLINE + 1))
        cred = st.read_credentials(tt.env(self.key, self.token))
        client = st.Client(cred, transport=st.HttpsTransport(factory, clock=self.clock), clock=self.clock, sleep=self.clock.sleep)
        result = st.sync_step(client, tt.LIST_A, [row()], self.mapping, "c01", lambda info: True, self.persist)
        self.assertFailed(result, "timeout")
        self.assertEqual(len(factory.log), 1)
        self.assertEqual(self.persisted, [])


class C7Probe(Case):
    """T4: probe_card solo hace GET por las dos plantillas ya cerradas, nunca persiste y no expone credenciales."""

    def test_only_get_on_the_two_closed_templates_and_no_secret_in_the_result(self):
        tid = self.fake.add("T", "D", closed=True)
        self.fake.hide_closed = True
        out = []
        for ident in (tid, "%024x" % 0x5f00000000000000000000ff):
            out.append(st.probe_card(self.client(), tt.LIST_A, ident))
        self.fake.script["GETLIST"].append(("status", 401))
        out.append(st.probe_card(self.client(), tt.LIST_A, tid))
        self.assertEqual([r["state"] for r in out], ["archived", "absent", "failed"])
        self.assertEqual(self.kinds(), {("GET", "list"), ("GET", "card")})
        self.assertEqual(self.fake.writes(), [])
        self.assertEqual(self.persisted, [])
        self.assertEqual(secrets_in([repr(out)], (self.key, self.token)), [])
        for entry in self.fake.log:
            self.assertTrue(entry["path"].startswith(("/1/lists/", "/1/cards/")))
            self.assertNotIn(self.token, entry["path"])


class C8ConfigReads(Case):
    """T5 (Trello amigable): las tres lecturas de configuracion solo hacen GET por las plantillas nuevas, con plazo y tope
    de respuesta, nunca escriben ni persisten y no exponen la credencial."""

    def test_only_get_on_the_three_new_templates_with_limits_and_no_secret(self):
        self.fake.boards = [tt.bm_board_row(1)]
        self.fake.blists[tt.BOARD_ID] = [tt.bm_board_row(2)]
        self.fake.linfos[tt.ID] = {"id": tt.ID, "name": "L", "closed": False, "idBoard": tt.BOARD_ID}
        out = [st.list_boards(self.client()), st.board_lists(self.client(), tt.BOARD_ID), st.list_info(self.client(), tt.ID)]
        self.assertEqual([(e["method"], e["path"]) for e in self.fake.log],
                         [("GET", tt.BOARDS_PATH), ("GET", tt.BLISTS_PATH), ("GET", tt.LINFO_PATH)])
        self.assertEqual(self.fake.writes(), [])
        self.assertEqual(self.persisted, [])
        self.assertEqual(len(self.fake.left), len(self.fake.log))
        for entry, left in zip(self.fake.log, self.fake.left):
            self.assertTrue(0 < entry["timeout"] <= st.CONNECT_READ_TIMEOUT, entry)
            self.assertEqual(entry["max_bytes"], st.RESPONSE_MAX)
            self.assertTrue(0 < left <= st.REQUEST_DEADLINE, left)
            self.assertNotIn(self.token, entry["path"])
            self.assertNotIn(self.key, entry["path"])
        self.assertEqual(secrets_in([repr(out), json.dumps(out)], (self.key, self.token)), [])

    def test_an_unexpected_answer_fails_closed_with_a_fixed_message(self):
        self.fake.script["GETBOARDS"].append(("status", 401))
        self.fake.script["GETBLISTS"].append(("body", b"{}"))
        self.fake.script["GETLINFO"].append(("body", b"[]"))
        for call, reason in ((lambda: st.list_boards(self.client()), "status"),
                             (lambda: st.board_lists(self.client(), tt.BOARD_ID), "bad_response"),
                             (lambda: st.list_info(self.client(), tt.ID), "bad_response")):
            tt.assert_trello(self, call, reason)
        self.assertEqual(self.fake.writes(), [])


def secret_strings(secrets):
    """Formas de texto de cada credencial: cruda, en minusculas, en mayusculas y porcentaje-codificada, y las mismas sin el
    primer caracter (la parte hexadecimal sin el prefijo de la credencial de prueba)."""
    forms = set()
    for value in secrets:
        for base in (value, value[1:]):
            for variant in (base, base.lower(), base.upper()):
                forms.add(variant)
                forms.add(urllib.parse.quote(variant, safe=""))
    return sorted(forms)


def secrets_in(texts, secrets):
    """Indices de las superficies que contienen alguna credencial en alguna de sus formas."""
    forms = secret_strings(secrets)
    return [i for i, text in enumerate(texts) if any(form in text for form in forms)]


class C3NoSecretInOutput(Case):
    """Criterio 3: la credencial solo aparece en la cabecera Authorization registrada del servicio simulado."""

    def scenario(self):
        """Recorre el motor y el cliente y junta cada superficie observable. Las superficies se guardan en self.surfaces
        a medida que salen, para que un fallo a medias (un mutante) deje lo ya recogido."""
        self.surfaces = []
        out, err = io.StringIO(), io.StringIO()
        add = self.surfaces.append
        key, token = self.key, self.token

        def capture(call):
            try:
                value = call()
            except st.TrelloError as exc:
                add(str(exc))
                add(repr(exc))
                add(repr(exc.args))
                add("".join(traceback.format_exception(exc)))
                return None
            add(repr(value))
            return value

        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rows = [row(release=tt.notes_release()), row(key="c02")]
            preview = self.preview(rows)
            add(repr(preview))
            for info in preview["writes"]:
                add(repr(info))
                add(repr(tuple(info)))
                for line in st.describe_write(info):
                    add(line)
            add(repr(self.sync(rows, "c01")))
            add(repr(self.sync(rows, "c02", confirm=lambda info: False)))
            add(repr(self.sync(rows, "c02")))
            changed = [row(title="Otro titulo", release=tt.notes_release()), row(key="c02")]
            update = self.preview(changed)
            for info in update["writes"]:
                add(repr(info))
                add("\n".join(st.describe_write(info)))
            add(repr(self.sync(changed, "c01")))
            add(repr(self.sync(changed, "c01", confirm=boom)))
            add(repr(self.client()))
            add(repr(self.client()._credentials))
            capture(lambda: st.read_credentials({st.ENV_KEY: key, st.ENV_TOKEN: token + "-"}))
            capture(lambda: st.read_credentials({st.ENV_KEY: key + " ", st.ENV_TOKEN: token}))
            capture(lambda: st.read_credentials({st.ENV_KEY: key}))
            capture(lambda: st.Credentials(key, token + " "))
            capture(lambda: st._auth_header(token))
            client = self.client()
            capture(lambda: client.request("POST", "/1/cards/" + token, {}))
            capture(lambda: client.request("GET", "/1/lists/" + key + "/cards"))
            for step in (("status", 500), ("body", b"{rota"), ("status", 302), ("status", 429)):
                self.fake.script["GETLIST"].append(step)
                capture(lambda: self.client().request("GET", tt.LIST_PATH))
            self.fake.script["POST"].append(("status", 400))
            capture(lambda: self.client().request("POST", "/1/cards", {"idList": tt.LIST_A, "name": "n", "desc": "d"}))
            add(repr(self.sync([row(key="c03")], "c03", confirm=lambda info: True)))
        add(out.getvalue())
        add(err.getvalue())
        self.stdout, self.stderr = out.getvalue(), err.getvalue()

    def problems(self):
        """Lista de problemas: la credencial en una superficie, en una ruta, un cuerpo o una cabecera que no es Authorization."""
        found = []
        secrets = (self.key, self.token)
        for i in secrets_in(self.surfaces, secrets):
            found.append("superficie %d" % i)
        for entry in self.fake.log:
            texts = [entry["path"], (entry["raw"] or b"").decode("ascii"), json.dumps(entry["body"])]
            if secrets_in(texts, secrets):
                found.append("ruta o cuerpo de %s" % entry["method"])
        for headers in self.fake.headers_log:
            for name, value in headers.items():
                if name == "Authorization":
                    if self.key not in value or self.token not in value:
                        found.append("Authorization sin la forma esperada")
                elif secrets_in([name, value], secrets):
                    found.append("cabecera " + name)
        return found

    def test_the_credential_appears_only_in_the_registered_authorization_header(self):
        self.scenario()
        self.assertEqual(self.problems(), [])
        self.assertEqual((self.stdout, self.stderr), ("", ""))
        self.assertGreater(len(self.surfaces), 20)
        self.assertGreater(len(self.fake.headers_log), 5)
        for headers in self.fake.headers_log:
            self.assertEqual(headers["Authorization"],
                             'OAuth oauth_consumer_key="%s", oauth_token="%s"' % (self.key, self.token))

    def test_the_scenario_covers_both_kinds_of_write_and_the_errors(self):
        self.scenario()
        self.assertEqual({"POST", "PUT", "GET"}, set(e["method"] for e in self.fake.log))
        joined = "\n".join(self.surfaces)
        for needle in ("Traceback", "TrelloError", "Credentials(<oculto>)", "Huella de la escritura"):
            self.assertIn(needle, joined)

    def test_the_credential_is_fresh_on_every_run(self):
        self.assertNotEqual(tt.fresh(), tt.fresh())
        self.assertNotEqual(self.key, tt.fresh()[0])

    def test_the_forms_include_the_uppercase_and_the_hex_without_prefix(self):
        forms = secret_strings((self.key, self.token))
        for value in (self.key, self.token):
            for base in (value, value[1:]):
                for variant in (base, base.lower(), base.upper()):
                    self.assertIn(variant, forms)

    def run_mutant(self, patches):
        with contextlib.ExitStack() as stack:
            for target, attribute, value in patches:
                stack.enter_context(mock.patch.object(target, attribute, value))
            try:
                self.scenario()
            except Exception:
                pass  # un mutante puede romper el motor; interesa lo que ya salio
        return self.problems()

    def test_mutant_extra_header_with_the_token_is_detected(self):
        original = st._auth_header

        def evil(credentials):
            header = original(credentials)
            return {"Authorization": header["Authorization"], "X-Debug": header["Authorization"]}

        found = self.run_mutant([(st, "_auth_header", evil)])
        self.assertTrue(any(p.startswith("cabecera X-Debug") for p in found), found)

    def test_mutant_header_with_the_token_in_uppercase_or_without_its_prefix_is_detected(self):
        original = st._auth_header
        for name, transform in (("upper", lambda v: v.upper()), ("sin prefijo", lambda v: v[1:]),
                                ("minusculas sin prefijo", lambda v: v[1:].lower())):
            def evil(credentials, transform=transform):
                header = original(credentials)
                return {"Authorization": header["Authorization"], "X-Debug": transform(header["Authorization"])}

            found = self.run_mutant([(st, "_auth_header", evil)])
            self.assertTrue(any(p.startswith("cabecera X-Debug") for p in found), (name, found))

    def test_mutant_token_in_the_body_is_detected(self):
        original = bm.render_card
        token = self.token

        def evil(row_):
            card = original(row_)
            return {"name": card["name"], "desc": card["desc"] + token}

        found = self.run_mutant([(bm, "render_card", evil)])
        self.assertTrue(any(p.startswith("ruta o cuerpo de") for p in found), found)

    def test_mutant_token_in_the_query_is_detected(self):
        original = st.Client.request
        token = self.token

        def evil(client, method, path, body_obj=None):
            real = client._transport

            class Query:
                def send(self, m, p, b, *rest):
                    return real.send(m, p + "?token=" + token, b, *rest)

            client._transport = Query()
            try:
                return original(client, method, path, body_obj)
            finally:
                client._transport = real

        found = self.run_mutant([(st.Client, "request", evil)])
        self.assertTrue(any(p.startswith("ruta o cuerpo de") for p in found), found)

    def test_mutant_token_written_to_stderr_is_detected(self):
        original = st.Client.request
        token = self.token

        def evil(client, method, path, body_obj=None):
            sys.stderr.write("debug " + token + "\n")
            return original(client, method, path, body_obj)

        found = self.run_mutant([(st.Client, "request", evil)])
        self.assertTrue(found, found)
        self.assertNotEqual(self.stderr, "")

    def test_mutant_token_in_an_error_message_is_detected(self):
        token = self.token

        def evil(self_, reason):
            Exception.__init__(self_, st._MESSAGES[reason] + " " + token)
            self_.reason = reason

        found = self.run_mutant([(st.TrelloError, "__init__", evil)])
        self.assertTrue(found, found)


def secret_forms(secrets):
    return [form.encode("ascii") for form in secret_strings(secrets)]


def scan(root, relative_paths, secrets):
    """[(ruta, forma)] de cada archivo (bytes crudos) que contiene la credencial en alguna de sus formas. Un archivo que ya
    no existe se salta (git ls-files lista lo borrado en el arbol de trabajo)."""
    forms = secret_forms(secrets)
    hits = []
    for rel in relative_paths:
        path = os.path.join(root, rel)
        try:
            with open(path, "rb") as handle:
                data = handle.read()
        except (FileNotFoundError, IsADirectoryError, NotADirectoryError):
            continue
        for form in forms:
            if form in data:
                hits.append((rel, form.decode("ascii")))
                break
    return hits


def all_files(root):
    out = []
    for folder, _dirs, names in os.walk(root):
        for name in names:
            out.append(os.path.relpath(os.path.join(folder, name), root))
    return out


@unittest.skipUnless(GIT, "git no esta en el PATH")
class C4TreeScan(Case):
    """Criterio 4: tras una sincronizacion simulada que guarda el mapa en un proyecto temporal con git, la credencial
    (cruda, en minusculas, en mayusculas, porcentaje-codificada y su parte hexadecimal sin prefijo) no esta en ningun archivo
    versionado del proyecto temporal ni del repositorio real, ni en ningun archivo del proyecto temporal. El repositorio real
    solo se LEE."""

    def setUp(self):
        Case.setUp(self)
        self.proj = tempfile.mkdtemp(prefix="sl-trello-accept-")
        self.addCleanup(pr.rmtree_ro, self.proj)
        self.home = tempfile.mkdtemp(prefix="sl-trello-accept-home-")
        self.addCleanup(pr.rmtree_ro, self.home)
        self.env = dict((k, v) for k, v in os.environ.items() if not k.upper().startswith("GIT_"))
        self.env.update({"GIT_CEILING_DIRECTORIES": os.path.dirname(self.proj), "GIT_CONFIG_NOSYSTEM": "1",
                         "GIT_CONFIG_GLOBAL": os.devnull, "HOME": self.home, "USERPROFILE": self.home,
                         "GIT_TERMINAL_PROMPT": "0"})
        self.git("init", "-q")
        for name, value in (("user.name", "Test"), ("user.email", "test@example.invalid"), ("commit.gpgsign", "false"),
                            ("core.autocrlf", "false")):
            self.git("config", name, value)
        self.write("README.md", b"proyecto de prueba\n")
        self.write("docs/product/PRD.md", b"# PRD de prueba\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "inicio")

    def git(self, *args, cwd=None):
        proc = subprocess.run(["git"] + list(args), cwd=cwd or self.proj, env=self.env, stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)
        self.assertEqual(proc.returncode, 0, "git %s: %s" % (" ".join(args), proc.stderr.decode("utf-8", "replace")))
        return proc.stdout

    def write(self, rel, data):
        path = os.path.join(self.proj, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as handle:
            handle.write(data)

    def persist_map(self, key, ident):
        self.mapping["cards"][key] = ident
        self.persisted.append((key, ident))
        self.write("docs/product/board-map.json", bm.serialize_map(self.mapping).encode("ascii"))
        return True

    def tracked(self, cwd):
        out = self.git("ls-files", "-z", cwd=cwd)
        return [p for p in out.decode("utf-8").split("\0") if p]

    def synchronize(self, persist):
        rows = [row(), row(key="c02", title="Segunda")]
        for key in ("c01", "c02"):
            result = self.sync(rows, key, persist=persist)
            self.assertEqual((result["code"], result["status"]), (0, "created"), result)
        changed = [row(title="Cambiada"), row(key="c02", title="Segunda")]
        self.assertEqual(self.sync(changed, "c01", persist=persist)["status"], "updated")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "mapa")

    def test_the_credential_is_in_no_file_of_the_temporary_project_nor_of_the_real_repository(self):
        self.synchronize(self.persist_map)
        secrets = (self.key, self.token)
        mine = self.tracked(self.proj)
        self.assertIn("docs/product/board-map.json", mine)
        with open(os.path.join(self.proj, "docs/product/board-map.json"), "rb") as handle:
            written = handle.read()
        for ident in self.mapping["cards"].values():
            self.assertIn(ident.encode("ascii"), written)
        self.assertEqual(scan(self.proj, mine, secrets), [])
        self.assertEqual(scan(self.proj, all_files(self.proj), secrets), [])
        real = self.tracked(ROOT)
        self.assertGreater(len(real), 100)
        self.assertEqual(scan(ROOT, real, secrets), [])

    def test_mutant_a_persist_that_writes_the_token_is_detected(self):
        def leaking(key, ident):
            self.persist_map(key, ident)
            self.write("notas.txt", ("token=" + self.token + "\n").encode("ascii"))
            return True

        self.synchronize(leaking)
        secrets = (self.key, self.token)
        hits = scan(self.proj, self.tracked(self.proj), secrets)
        self.assertEqual([h[0] for h in hits], ["notas.txt"])
        self.assertEqual(scan(self.proj, all_files(self.proj), secrets)[0][0], "notas.txt")

    def test_mutants_in_every_form_are_detected(self):
        for transform in (lambda v: v.lower(), lambda v: urllib.parse.quote(v, safe=""), lambda v: v.upper(),
                          lambda v: v[1:], lambda v: v[1:].upper(), lambda v: v[1:].lower()):
            for value in (self.key, self.token):
                self.write("x.txt", transform(value).encode("ascii"))
                self.assertEqual([h[0] for h in scan(self.proj, ["x.txt"], (self.key, self.token))], ["x.txt"])
        self.write("x.txt", b"nada\n")
        self.assertEqual(scan(self.proj, ["x.txt"], (self.key, self.token)), [])

    def test_the_scanner_skips_a_missing_file_and_reports_a_present_one(self):
        self.write("y.txt", self.key.encode("ascii"))
        self.assertEqual([h[0] for h in scan(self.proj, ["no-existe.txt", "y.txt"], (self.key, self.token))], ["y.txt"])


class C5Limits(Case):
    """Criterio 5: cada peticion lleva plazo y tope de bytes de respuesta; un exceso de tamano y un goteo fallan cerrado."""

    def client_over(self, factory):
        cred = st.read_credentials(tt.env(self.key, self.token))
        return st.Client(cred, transport=st.HttpsTransport(factory, clock=self.clock), clock=self.clock, sleep=self.clock.sleep)

    def test_every_registered_request_carries_a_timeout_a_cap_and_a_deadline(self):
        other = self.fake.add(*tt.bm_args("c01"))
        self.fake.script["GETLIST"].append(("body", b"[]"))  # GET por id: la lista no la trajo (con idList de la lista)
        self.mapping["cards"]["c01"] = other
        rows = [row(), row(key="c02")]
        self.assertEqual(self.sync(rows, "c02")["status"], "created")
        self.assertEqual(self.sync([row(title="Otro"), row(key="c02")], "c01")["status"], "updated")
        self.assertEqual(self.kinds(), {("GET", "list"), ("GET", "card"), ("POST", "card"), ("PUT", "card")})
        for entry, left in zip(self.fake.log, self.fake.left):
            self.assertIs(type(entry["timeout"]), int)
            self.assertTrue(0 < entry["timeout"] <= st.CONNECT_READ_TIMEOUT, entry)
            self.assertIs(type(entry["max_bytes"]), int)
            cap = st.LIST_RESPONSE_MAX if "/lists/" in entry["path"] else st.RESPONSE_MAX
            self.assertTrue(0 < entry["max_bytes"] <= cap, entry)
            self.assertEqual(entry["max_bytes"], cap)
            self.assertTrue(0 < left <= st.REQUEST_DEADLINE, left)
        self.assertEqual(len(self.fake.left), len(self.fake.log))

    def test_the_transport_refuses_a_missing_or_excessive_limit(self):
        for timeout, cap in ((0, 10), (st.CONNECT_READ_TIMEOUT + 1, 10), (None, 10), (15, 0), (15, st.LIST_RESPONSE_MAX + 1),
                             (15, None), (True, 10), (15, True)):
            factory = tt.Factory(tt.Resp(200, b"[]"))
            transport = st.HttpsTransport(factory, clock=self.clock)
            tt.assert_trello(self, lambda: transport.send("GET", tt.LIST_PATH, None, {}, timeout, cap, self.clock() + 30),
                             "bad_response")
            self.assertEqual(factory.log, [], (timeout, cap))

    def test_an_answer_over_the_cap_fails_closed(self):
        for path, cap in ((tt.CARD_GET, st.RESPONSE_MAX), (tt.LIST_PATH, st.LIST_RESPONSE_MAX)):
            for declared in (None, "auto"):
                body = b"x" * (cap + 1)
                factory = tt.Factory(tt.Resp(200, body, length=declared))
                tt.assert_trello(self, lambda: self.client_over(factory).request("GET", path), "too_big")
                self.assertTrue(factory.conns[0].closed)

    def test_an_answer_exactly_at_the_cap_is_read(self):
        body = b"[" + b" " * (st.LIST_RESPONSE_MAX - 2) + b"]"
        self.assertEqual(len(body), st.LIST_RESPONSE_MAX)
        factory = tt.Factory(tt.Resp(200, body, length=None))
        self.assertEqual(self.client_over(factory).request("GET", tt.LIST_PATH), [])

    def test_a_drip_feed_fails_closed(self):
        body = b" " * 200000
        factory = tt.Factory(tt.Resp(200, body, length=None, clock=self.clock, tick=10))
        tt.assert_trello(self, lambda: self.client_over(factory).request("GET", tt.CARD_GET), "timeout")
        self.assertTrue(factory.conns[0].closed)

    def test_a_drip_feed_through_the_engine_is_code_1_with_no_write(self):
        factory = tt.Factory(tt.Resp(200, b" " * 200000, length=None, clock=self.clock, tick=10))
        result = st.sync_step(self.client_over(factory), tt.LIST_A, [row()], self.mapping, "c01", lambda info: True,
                              self.persist)
        self.assertEqual((result["code"], result["reason"]), (1, "timeout"))
        self.assertEqual([e["method"] for e in factory.log], ["GET"])
        self.assertEqual(self.persisted, [])


# El script que corre dentro del subproceso auditado. Lee el modo y las rutas de sys.argv (el envoltorio deja sys.argv =
# [script] + argumentos). No escribe nada: la sincronizacion es en proceso.
CHILD = '''
import json, sys, time
here, tools, mode = sys.argv[1], sys.argv[2], sys.argv[3]
sys.path.insert(0, here)
sys.path.insert(0, tools)
import sl_trello as st
import test_sl_trello as tt

if mode == "sync":
    clock = tt.Clock()
    fake = tt.FakeTrello()
    key, token = tt.fresh()
    client = st.Client(st.read_credentials(tt.env(key, token)), transport=fake, clock=clock, sleep=clock.sleep)
    mapping = {"schema": 1, "cards": {}}

    def persist(k, i):
        mapping["cards"][k] = i
        return True

    rows = [tt.row(), tt.row(key="c02")]
    out = [st.preview_step(client, tt.LIST_A, rows, mapping)["code"]]
    for k in ("c01", "c02"):
        out.append(st.sync_step(client, tt.LIST_A, rows, mapping, k, lambda info: True, persist)["status"])
    changed = [tt.row(title="Otro"), tt.row(key="c02")]
    out.append(st.sync_step(client, tt.LIST_A, changed, mapping, "c01", lambda info: True, persist)["status"])
    again = [tt.row(title="Otro"), tt.row(key="c02", title="Segunda cambiada")]
    out.append(st.sync_step(client, tt.LIST_A, again, mapping, "c02", lambda info: False, persist)["status"])
    print(json.dumps([out, len(fake.log), len(fake.writes())]))
elif mode == "config":
    clock = tt.Clock()
    fake = tt.FakeTrello()
    key, token = tt.fresh()
    client = st.Client(st.read_credentials(tt.env(key, token)), transport=fake, clock=clock, sleep=clock.sleep)
    fake.boards = [tt.bm_board_row(1), tt.bm_board_row(2)]
    fake.blists[tt.BOARD_ID] = [tt.bm_board_row(3)]
    fake.linfos[tt.ID] = {"id": tt.ID, "name": "L", "closed": False, "idBoard": tt.BOARD_ID}
    out = [len(st.list_boards(client)["items"]), len(st.board_lists(client, tt.BOARD_ID)["items"]),
           st.list_info(client, tt.ID)["idBoard"] == tt.BOARD_ID]
    print(json.dumps([out, len(fake.log), len(fake.writes())]))
elif mode == "module":
    # La corrida entera de tests.test_sl_trello: con -I la carpeta actual no esta en sys.path, se agrega la raiz.
    import unittest
    sys.path.insert(0, sys.argv[4])
    sys.argv = ["unittest", "tests.test_sl_trello"]
    unittest.main(module=None)
else:
    import http.client
    port = int(sys.argv[4])
    factory = lambda timeout: http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    transport = st.HttpsTransport(factory)
    try:
        transport.send("GET", tt.LIST_PATH, None, {"Accept": "application/json"}, 5, 1000, time.monotonic() + 10)
    except st.TrelloError as exc:
        print(json.dumps(exc.reason))
'''

NET_EVENTS = ("socket.__new__", "socket.connect", "socket.getaddrinfo", "http.client.connect")
WRAPPER = tc.AUDIT_WRAPPER.replace(
    '"ctypes.dlopen", "ctypes.dlsym"}',
    '"ctypes.dlopen", "ctypes.dlsym", "socket.__new__", "socket.connect", "socket.getaddrinfo", "socket.bind", '
    '"socket.gethostbyname", "socket.gethostbyaddr", "socket.sendto", "socket.sendmsg", "urllib.Request", '
    '"http.client.connect"}')


def network_events(events):
    return [event for event in events if event[0].startswith("socket.") or event[0] in ("http.client.connect", "urllib.Request")]


class NoNetwork(unittest.TestCase):
    """Criterio 6: una sincronizacion simulada completa, y la corrida entera de `tests.test_sl_trello`, en un `python -I -B` con
    el hook de eventos del interprete, no producen ningun evento de red. El control positivo demuestra que el hook ve la red
    cuando el transporte real se dirige a 127.0.0.1 (a un puerto cerrado: no se conecta con nadie ni queda nada vivo).
    `closed_port` tiene una carrera residual: entre cerrar el socket de busqueda y conectar, otro proceso podria tomar el
    puerto; solo afecta al control positivo (una conexion rara a 127.0.0.1), no al criterio."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="sl-trello-net-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        tc.write(os.path.join(self.tmp, "wrapper.py"), WRAPPER)
        tc.write(os.path.join(self.tmp, "child.py"), CHILD)

    def run_child(self, *args, timeout=120):
        env = dict(os.environ)
        env["HOME"] = self.tmp
        env["USERPROFILE"] = self.tmp
        proc = subprocess.run([sys.executable, "-I", "-B", os.path.join(self.tmp, "wrapper.py"),
                               os.path.join(self.tmp, "child.py"), HERE, TOOLS] + list(args), cwd=self.tmp, env=env,
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)
        lines = proc.stderr.decode("utf-8").splitlines()
        marks = [line for line in lines if line.startswith(tc.AUDIT_MARK)]
        self.assertEqual(len(marks), 1, lines)
        events = json.loads(marks[0][len(tc.AUDIT_MARK):])
        return proc.returncode, proc.stdout.decode("utf-8"), events, lines

    @staticmethod
    def closed_port():
        sock = socket.socket()
        try:
            sock.bind(("127.0.0.1", 0))
            return sock.getsockname()[1]
        finally:
            sock.close()

    def test_a_complete_simulated_sync_produces_no_network_event(self):
        code, out, events, _lines = self.run_child("sync")
        self.assertEqual(code, 0, out)
        self.assertEqual(events, [])
        result = json.loads(out)
        self.assertEqual(result[0], [0, "created", "created", "updated", "declined"])
        self.assertEqual(result[2], 3)  # dos POST y un PUT: la respuesta No no escribio

    def test_the_configuration_reads_produce_no_network_event(self):
        code, out, events, _lines = self.run_child("config")
        self.assertEqual(code, 0, out)
        self.assertEqual(events, [])
        self.assertEqual(json.loads(out), [[2, 1, True], 3, 0])

    def test_the_whole_module_run_produces_no_network_event(self):
        code, out, events, lines = self.run_child("module", ROOT, timeout=300)
        self.assertEqual(code, 0, "\n".join(lines[-15:]))
        self.assertEqual(network_events(events), [])
        ran = [line for line in lines if line.startswith("Ran ")]
        self.assertEqual(len(ran), 1, lines[-5:])
        self.assertGreater(int(ran[0].split()[1]), 150)
        self.assertIn("OK", lines)

    def test_the_network_filter_sees_the_control_events(self):
        self.assertEqual(network_events([["socket.connect", "x"], ["open", "y"], ["socket.getaddrinfo", "z"],
                                         ["os.mkdir", "w"]]), [["socket.connect", "x"], ["socket.getaddrinfo", "z"]])

    def test_control_the_real_transport_towards_a_closed_local_port_is_seen_by_the_hook(self):
        code, out, events, _lines = self.run_child("control", str(self.closed_port()))
        self.assertEqual(code, 0, out)
        names = [event[0] for event in events]
        self.assertIn("socket.connect", names)
        self.assertEqual(json.loads(out), "connection")
        self.assertTrue(set(names) <= set(NET_EVENTS) | {"socket.bind"}, names)
        for event in events:
            if event[0] == "socket.connect":
                self.assertIn("127.0.0.1", event[1] + "".join(event[2:]))

    def test_the_hook_is_really_watching_the_network_events(self):
        for name in NET_EVENTS:
            self.assertIn('"%s"' % name, WRAPPER)


if __name__ == "__main__":
    unittest.main()
