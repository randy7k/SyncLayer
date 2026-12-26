"""Pruebas de aceptacion de tools/sl_planner.py contra un servicio simulado (tarjeta c35). Se leen como evidencia.

Cada criterio de la tarjeta tiene su clase:

  Criterio 1 (ante 412, 409 o 401: ninguna escritura mas, codigo distinto de 0, mensaje fijo sin eco,
              para cada uno de los tres codigos)                                         -> C1ClosedFailures
  Criterio 2 (sin confirmacion con la huella de la escritura no hay peticion de
              escritura)                                                                 -> C2NoConfirmNoWrite
  Criterio 3 (un texto marcado del titulo no aparece en docs/product y el mapa solo
              cambia con identificadores)                                                -> C3OnlyIdentifiers
  Criterio 4 (cada peticion lleva plazo y tope de tamano de respuesta; el cliente no
              importa el modulo de Trello)                                               -> C4Limits
  Criterio 5 (el hook de eventos del interprete no ve conexiones fuera de la maquina)   -> C5NoNetwork
  Criterio 6 (las pruebas pasan por modulo, sin red)                                     -> C5NoNetwork.test_the_whole_module_run...

("ninguna peticion de escritura" = ninguna peticion POST o PATCH: las lecturas GET ocurren ANTES de preguntar, porque la
pregunta lleva la huella de lo leido.) El token de acceso se GENERA en cada corrida (tests/test_sl_planner.py,
`fresh_token`): ningun literal. El servicio simulado es en proceso, sin sockets. Los mutantes se EJECUTAN: cada uno debe hacer
fallar el verificador correspondiente. Este archivo no escribe nada en el repositorio real: el proyecto es una carpeta
temporal y el repositorio real solo se LEE.
"""

import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
sys.path.insert(0, HERE)
sys.path.insert(0, TOOLS)

import sl_msauth as ms  # noqa: E402
import sl_planner as sp  # noqa: E402
import sl_plannermap as pm  # noqa: E402
import test_sl_cli as tc  # noqa: E402
import test_sl_planner as tp  # noqa: E402

row = tp.row


class Case(tp.EngineCase):
    def reset(self):
        tp.EngineCase.reset(self)

    def request_count(self):
        return len(self.fake.log)


def boom(info):
    raise RuntimeError("la confirmacion fallo")


NOT_YES = (("False", lambda info: False), ("None", lambda info: None), ("1", lambda info: 1),
           ("texto si", lambda info: "si"), ("texto True", lambda info: "True"), ("lista", lambda info: [True]),
           ("lanza", boom))

CODES = ((412, "precondition"), (409, "conflict"), (401, "unauthorized"))


class C1ClosedFailures(Case):
    """Criterio 1: ante 412, 409 o 401 el cliente no hace ninguna peticion mas, el resultado es code 1 con el motivo propio,
    el mensaje es el FIJO del motivo y no repite nada de la respuesta del servicio (que lleva una marca de eco)."""

    def scenario(self, name, status):
        """Prepara el escenario, corre la operacion y devuelve (resultado, cliente, peticiones esperadas hasta el fallo)."""
        client = self.client()
        step = ("status", status)
        if name == "read_list":
            self.fake.script["GETLIST"].append(step)
            rows, key, expected = [row()], "c01", 1
        elif name == "read_details":
            self.seed(row())
            self.fake.script["GETDET"].append(step)
            rows, key, expected = [row(title="Otro")], "c01", 2
        elif name == "update_task":
            self.seed(row())
            self.fake.script["PATCHTASK"].append(step)
            rows, key, expected = [row(title="Otro")], "c01", 3
        elif name == "update_details":
            self.seed(row())
            self.fake.script["PATCHDET"].append(step)
            rows, key, expected = [row(status="In Progress")], "c01", 4
        elif name == "create_post":
            self.fake.script["POST"].append(step)
            rows, key, expected = [row()], "c01", 2
        elif name == "create_details_get":
            self.fake.script["GETDET"].append(step)
            rows, key, expected = [row()], "c01", 3
        else:
            self.fake.script["PATCHDET"].append(step)
            rows, key, expected = [row()], "c01", 4
        result = sp.sync_step(client, tp.PLAN, tp.BUCKET, rows, self.mapping, key, lambda info: True, self.persist)
        return result, client, expected

    NAMES = ("read_list", "read_details", "update_task", "update_details", "create_post", "create_details_get",
             "create_details_patch")

    def test_each_scenario_fails_closed_for_each_code(self):
        for status, reason in CODES:
            for name in self.NAMES:
                self.reset()
                result, client, expected = self.scenario(name, status)
                label = (status, name)
                # un 409 del POST de creacion es ambiguo: create_unknown (la creacion pudo haberse hecho)
                want = "create_unknown" if (name, status) == ("create_post", 409) else reason
                self.assertEqual((result["code"], result["reason"], result["http_status"]), (1, want, status), label)
                self.assertNotEqual(result["code"], 0)
                self.assertEqual(len(self.fake.log), expected, label)  # el fallo es la ultima peticion
                self.assertEqual(str(sp.PlannerError(reason)), sp._MESSAGES[reason])
                self.assertNotIn(tp.FakePlanner.ECHO, repr(result), label)
                self.assertNotIn(self.token, repr(result), label)
                sent = len(self.fake.log)
                for method, path, body, etag in (("GET", tp.LIST_PATH, None, None), ("GET", tp.TASK_PATH, None, None),
                                                 ("POST", "/v1.0/planner/tasks", {"title": "t"}, None),
                                                 ("PATCH", tp.TASK_PATH, {"title": "t"}, tp.etag_of(1)),
                                                 ("PATCH", tp.DETAILS_PATH, {"description": "d"}, 'W/"d1"')):
                    err = tp.assert_planner(self, lambda: client.request(method, path, body, etag=etag), reason)
                    self.assertNotIn(tp.FakePlanner.ECHO, str(err))
                self.assertEqual(len(self.fake.log), sent, label)  # el cliente detenido no envia nada

    def test_a_failure_in_a_write_never_leaves_a_second_write(self):
        for status, reason in CODES:
            for name, writes in (("update_task", 1), ("update_details", 2), ("create_post", 1), ("create_details_patch", 2)):
                self.reset()
                self.scenario(name, status)
                self.assertEqual(len(self.fake.writes()), writes, (status, name))

    def test_the_message_of_each_code_is_its_own_and_has_no_data(self):
        texts = [sp._MESSAGES[reason] for _status, reason in CODES]
        self.assertEqual(len(set(texts)), 3)
        for text in texts:
            self.assertTrue(text.isascii())
            self.assertNotIn("%", text)
            self.assertNotIn("{", text)
        for status, reason in CODES:
            self.assertIn(str(status), sp._MESSAGES[reason])

    def test_no_retry_and_no_refresh_attempt_after_the_failure(self):
        for status, reason in CODES:
            self.reset()
            self.seed(row())
            self.fake.script["PATCHTASK"].append(("status", status))
            self.sync([row(title="Otro")], "c01")
            self.assertEqual(self.fake.count("PATCH"), 1)
            self.assertEqual(self.clock.sleeps, [sp.MIN_INTERVAL] * len(self.clock.sleeps))  # solo el ritmo, nunca un reintento

    def test_mutant_a_client_that_keeps_sending_after_a_halting_status_is_detected(self):
        # El mutante: _outcome no deja detenido al cliente. La comprobacion de "ninguna peticion mas" debe verlo.
        original = sp.Client._outcome

        def lax(self, method, status, data):
            try:
                return original(self, method, status, data)
            finally:
                self._halt = None

        sp.Client._outcome = lax
        try:
            # el CUERPO de la prueba de cierre debe fallar con el mutante (no basta con ver que el mutante envia algo)
            with self.assertRaises(AssertionError):
                self.test_each_scenario_fails_closed_for_each_code()
        finally:
            sp.Client._outcome = original


class C2NoConfirmNoWrite(Case):
    """Criterio 2: sin confirmacion exacta con la huella de la escritura no hay ninguna peticion de escritura."""

    def fixture(self):
        self.seed(row())
        return [row(title="Titulo cambiado"), row(key="c02")]

    def test_the_plan_has_both_a_create_and_an_update(self):
        ops = sorted(info.op for info in self.preview(self.fixture())["writes"])
        self.assertEqual(ops, ["create", "update"])

    def test_a_non_affirmative_answer_sends_no_write_for_each_action(self):
        rows = self.fixture()
        for key, op in (("c01", "update"), ("c02", "create")):
            for name, confirm in NOT_YES:
                asked = []

                def spying(info, confirm=confirm):
                    asked.append(info.op)
                    return confirm(info)

                result = self.sync(rows, key, confirm=spying)
                self.assertEqual(asked, [op], (key, name))
                self.assertEqual(self.fake.writes(), [], (key, name))
                self.assertEqual(self.persisted, [], (key, name))
                if name == "lanza":
                    self.assertEqual((result["code"], result["reason"]), (1, "confirm_failed"))
                else:
                    self.assertEqual((result["code"], result["status"]), (0, "declined"), (key, name))

    def test_only_the_fingerprint_of_this_write_confirms_it(self):
        rows = self.fixture()
        seen = dict((w.key, w.fingerprint) for w in self.preview(rows)["writes"])
        stale = lambda key: (lambda info: info.fingerprint == "0" * 12)
        self.assertEqual(self.sync(rows, "c01", confirm=stale("c01"))["status"], "declined")
        self.assertEqual(self.fake.writes(), [])
        # la huella de OTRA escritura tampoco confirma esta
        self.assertEqual(self.sync(rows, "c01", confirm=lambda info: info.fingerprint == seen["c02"])["status"], "declined")
        self.assertEqual(self.fake.writes(), [])
        self.assertEqual(self.sync(rows, "c01", confirm=lambda info: info.fingerprint == seen["c01"])["status"], "updated")
        self.assertEqual(len(self.fake.writes()), 1)

    def test_the_preview_never_writes(self):
        self.preview(self.fixture())
        self.assertEqual(self.fake.writes(), [])
        self.assertEqual(self.persisted, [])

    def test_without_valid_credentials_no_request_of_any_kind_is_made(self):
        for bad in (None, "texto", {"a": 1}, self.token):
            tp.assert_planner(self, lambda: sp.Client(bad, transport=self.fake), "bad_credentials")
        self.assertEqual(self.fake.log, [])

    def test_a_client_whose_credentials_were_corrupted_makes_no_request_through_the_engine(self):
        cred = ms.MsCredentials(self.token)
        client = sp.Client(cred, transport=self.fake, clock=self.clock, sleep=self.clock.sleep)
        cred._token = "valor no valido\n"  # mutacion posterior: bearer_header vuelve a comprobar la forma
        for step in ("c01", "c02"):
            result = sp.sync_step(client, tp.PLAN, tp.BUCKET, [row(), row(key="c02")], self.mapping, step,
                                  lambda info: True, self.persist)
            self.assertEqual((result["code"], result["reason"]), (1, "bad_credentials"))
        self.assertEqual(sp.preview_step(client, tp.PLAN, tp.BUCKET, [row()], self.mapping)["reason"], "bad_credentials")
        self.assertEqual(self.fake.log, [])

    def test_mutant_a_motor_that_ignores_the_answer_is_detected(self):
        original = sp._sync
        src = sp._sync

        def eager(client, plan_id, bucket_id, rows, mapping, key, confirm, persist, matched, pending, warnings):
            return src(client, plan_id, bucket_id, rows, mapping, key, lambda info: (confirm(info), True)[1], persist,
                       matched, pending, warnings)

        sp._sync = eager
        try:
            self.fixture()
            self.sync([row(title="Titulo cambiado")], "c01", confirm=lambda info: False)
            self.assertEqual(len(self.fake.writes()), 1)  # el mutante escribio sin respuesta afirmativa
        finally:
            sp._sync = original


class C3OnlyIdentifiers(Case):
    """Criterio 3: un texto marcado del titulo de una tarea no aparece en ningun archivo de docs/product (ni del proyecto
    temporal ni del repositorio real) y el mapa solo cambia con identificadores de tarea."""

    def setUp(self):
        Case.setUp(self)
        self.proj = tempfile.mkdtemp(prefix="sl-planner-accept-")
        self.addCleanup(shutil.rmtree, self.proj, True)
        os.makedirs(os.path.join(self.proj, "docs", "product"))
        self.marker = "MARCA-" + tp.secrets.token_hex(8)

    def map_path(self):
        return os.path.join(self.proj, "docs", "product", "planner-map.json")

    def persist_map(self, key, ident):
        self.mapping["cards"][key] = ident
        self.persisted.append((key, ident))
        with open(self.map_path(), "wb") as handle:
            handle.write(pm.serialize_map(self.mapping).encode("ascii"))
        return True

    def files(self, root):
        out = []
        for folder, _dirs, names in os.walk(root):
            for name in names:
                out.append(os.path.join(folder, name))
        return out

    def hits(self, root, forms):
        found = []
        for path in self.files(root):
            with open(path, "rb") as handle:
                data = handle.read()
            if any(form.encode("utf-8") in data for form in forms):
                found.append(os.path.relpath(path, root))
        return found

    def synchronize(self, persist):
        rows = [row(title=self.marker), row(key="c02", title="Segunda " + self.marker)]
        for key in ("c01", "c02"):
            result = self.sync(rows, key, persist=persist)
            self.assertEqual((result["code"], result["status"]), (0, "created"), result)
        changed = [row(title=self.marker + " cambiada"), row(key="c02", title="Segunda " + self.marker)]
        self.assertEqual(self.sync(changed, "c01", persist=persist)["status"], "updated")

    def test_the_marked_text_reached_the_service_but_no_file_of_the_product(self):
        self.synchronize(self.persist_map)
        self.assertTrue(any(self.marker in t["title"] for t in self.fake.tasks.values()))  # control: si se envio
        self.assertIn(self.marker.encode("ascii"), b"".join(e["raw"] or b"" for e in self.fake.log))
        self.assertEqual(self.hits(self.proj, (self.marker, self.token)), [])
        product = os.path.join(ROOT, "docs", "product")
        self.assertTrue(os.path.isdir(product))
        self.assertEqual(self.hits(product, (self.marker, self.token)), [])

    def test_the_map_changes_only_with_identifiers(self):
        self.synchronize(self.persist_map)
        with open(self.map_path(), "rb") as handle:
            written = handle.read()
        text = written.decode("ascii")
        parsed = pm.parse_map(text)
        self.assertEqual(sorted(parsed["cards"]), ["c01", "c02"])
        for key, ident in parsed["cards"].items():
            self.assertTrue(pm.valid_planner_id(ident))
            self.assertIn(ident, self.fake.tasks)
        # CONTROLES (no pueden fallar por un cambio del motor: el archivo lo escribe persist_map con serialize_map):
        self.assertEqual(text, pm.serialize_map(parsed))
        self.assertEqual(set(json.loads(text)), {"schema", "cards"})
        # lo que decide el motor son los ARGUMENTOS de persist: la clave y el id de la tarea creada con ese prefijo
        self.assertEqual(sorted(key for key, _ident in self.persisted), ["c01", "c02"])
        for key, ident in self.persisted:
            self.assertTrue(pm.valid_planner_id(ident), (key, ident))
            self.assertTrue(self.fake.tasks[ident]["title"].startswith("[%s] " % key), (key, ident))

    def test_a_marked_text_cannot_enter_the_map_through_any_persist_value(self):
        for bad in (self.marker, "MARCA", "t" * 27, "t" * 29, "t" * 27 + "!", 5, None):
            with self.assertRaises(pm.MapError):
                pm.serialize_map({"schema": 1, "cards": {"c01": bad}})

    def test_mutant_a_persist_that_writes_the_title_is_detected(self):
        def leaking(key, ident):
            self.persist_map(key, ident)
            with open(os.path.join(self.proj, "docs", "product", "notas.txt"), "wb") as handle:
                handle.write(self.marker.encode("ascii"))
            return True

        self.synchronize(leaking)
        self.assertEqual(self.hits(self.proj, (self.marker,)), [os.path.join("docs", "product", "notas.txt")])

    def test_the_engine_itself_writes_no_file(self):
        before = sorted(self.files(self.proj))
        self.sync([row(title=self.marker)], "c01")  # persist en memoria: el motor no toca el disco
        self.assertEqual(sorted(self.files(self.proj)), before)


class C4Limits(Case):
    """Criterio 4: cada peticion lleva plazo y tope de bytes de respuesta; un exceso de tamano y un goteo fallan cerrado; y
    el cliente no importa el modulo de Trello."""

    def client_over(self, factory):
        return sp.Client(ms.MsCredentials(self.token), transport=sp.HttpsTransport(factory, clock=self.clock),
                         clock=self.clock, sleep=self.clock.sleep)

    def test_every_registered_request_carries_a_timeout_a_cap_and_a_deadline(self):
        self.seed(row())
        sent_at = []
        real_send = self.fake.send

        def spy(*args):
            sent_at.append(self.clock())  # instante (reloj simulado) en que la peticion llega al transporte
            return real_send(*args)

        self.fake.send = spy
        rows = [row(status="In Progress"), row(key="c02")]
        self.assertEqual(self.sync(rows, "c02")["status"], "created")
        self.assertEqual(self.sync(rows, "c01")["status"], "updated")
        kinds = set((e["method"], "list" if "/buckets/" in e["path"] else "other") for e in self.fake.log)
        self.assertEqual(kinds, {("GET", "list"), ("GET", "other"), ("POST", "other"), ("PATCH", "other")})
        for entry in self.fake.log:
            self.assertIs(type(entry["timeout"]), int)
            self.assertTrue(0 < entry["timeout"] <= sp.CONNECT_READ_TIMEOUT, entry)
            self.assertIs(type(entry["max_bytes"]), int)
            cap = sp.LIST_RESPONSE_MAX if "/buckets/" in entry["path"] else sp.RESPONSE_MAX
            self.assertEqual(entry["max_bytes"], cap)
        # el plazo restante de cada peticion esta entre 0 y REQUEST_DEADLINE (reloj simulado: el instante de envio)
        self.assertEqual(len(sent_at), len(self.fake.log))
        for sent, entry in zip(sent_at, self.fake.log):
            self.assertLess(sent, entry["deadline"], entry)
            self.assertLessEqual(entry["deadline"], sent + sp.REQUEST_DEADLINE, entry)

    def test_the_socket_timeouts_never_exceed_the_per_operation_limit(self):
        factory = tp.tt.Factory(tp.Resp(200, b'{"value": []}'))
        client = self.client_over(factory)
        start = self.clock()
        client.request("GET", tp.LIST_PATH)
        self.assertEqual(len(factory.log), 1)
        self.assertLessEqual(factory.conns[0].timeout, sp.CONNECT_READ_TIMEOUT)
        for value in factory.conns[0].sock.timeouts:
            self.assertTrue(0 < value <= sp.CONNECT_READ_TIMEOUT)
        self.assertEqual(start, self.clock())

    def test_the_transport_refuses_a_missing_or_excessive_limit(self):
        for timeout, cap in ((0, 10), (sp.CONNECT_READ_TIMEOUT + 1, 10), (None, 10), (15, 0), (15, sp.LIST_RESPONSE_MAX + 1),
                             (15, None), (True, 10), (15, True)):
            factory = tp.tt.Factory(tp.Resp(200, b"{}"))
            transport = sp.HttpsTransport(factory, clock=self.clock)
            tp.assert_planner(self, lambda: transport.send("GET", tp.TASK_PATH, None, {}, timeout, cap, self.clock() + 30),
                              "bad_response")
            self.assertEqual(factory.log, [], (timeout, cap))

    def test_an_answer_over_the_cap_fails_closed(self):
        for path, cap in ((tp.TASK_PATH, sp.RESPONSE_MAX), (tp.LIST_PATH, sp.LIST_RESPONSE_MAX)):
            for declared in (None, "auto"):
                factory = tp.tt.Factory(tp.Resp(200, b"x" * (cap + 1), length=declared))
                tp.assert_planner(self, lambda: self.client_over(factory).request("GET", path), "too_big")
                self.assertTrue(factory.conns[0].closed)

    def test_an_answer_exactly_at_the_cap_is_read(self):
        body = b'{"value": [' + b" " * (sp.LIST_RESPONSE_MAX - 13) + b"]}"
        self.assertEqual(len(body), sp.LIST_RESPONSE_MAX)
        factory = tp.tt.Factory(tp.Resp(200, body, length=None))
        self.assertEqual(self.client_over(factory).request("GET", tp.LIST_PATH), {"value": []})

    def test_a_drip_feed_fails_closed_through_the_engine_with_no_write(self):
        factory = tp.tt.Factory(tp.Resp(200, b" " * 200000, length=None, clock=self.clock, tick=10))
        result = sp.sync_step(self.client_over(factory), tp.PLAN, tp.BUCKET, [row()], self.mapping, "c01",
                              lambda info: True, self.persist)
        self.assertEqual((result["code"], result["reason"]), (1, "timeout"))
        self.assertEqual([e["method"] for e in factory.log], ["GET"])
        self.assertEqual(self.persisted, [])

    def test_the_client_does_not_import_the_trello_module(self):
        tree = tp.ast.parse(tp.module_text())
        names = set()
        for node in tp.ast.walk(tree):
            if isinstance(node, tp.ast.Import):
                names.update(alias.name for alias in node.names)
            elif isinstance(node, tp.ast.ImportFrom):
                names.add(node.module)
        self.assertEqual([n for n in names if "trello" in n.lower() or n in ("sl_board", "sl_boardmap")], [])
        proc = subprocess.run([sys.executable, "-I", "-B", "-c",
                               "import sys; sys.path.insert(0, sys.argv[1]); import sl_planner; "
                               "print(sorted(m for m in sys.modules if 'trello' in m.lower()))", TOOLS],
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)
        self.assertEqual(proc.returncode, 0, proc.stderr.decode("utf-8", "replace"))
        self.assertEqual(proc.stdout.decode("ascii").strip(), "[]")

    def test_mutant_an_import_of_the_trello_module_is_detected(self):
        found = tp.planner_problems(tp.module_text() + "\nimport sl_trello\n")
        self.assertTrue(any("import no permitido: sl_trello" in p for p in found), found)

    def test_the_client_reads_no_configuration_nor_environment_of_any_service(self):
        text = tp.module_text()
        for word in ("TRELLO", "environ", "getenv", "LOCALAPPDATA", "PLANNER_TENANT", "docs/product", "planner.json"):
            self.assertNotIn(word, text, word)


CHILD = '''
import json, sys, time
here, tools, mode = sys.argv[1], sys.argv[2], sys.argv[3]
sys.path.insert(0, here)
sys.path.insert(0, tools)
import sl_msauth as ms
import sl_planner as sp
import test_sl_planner as tp

if mode == "sync":
    clock = tp.Clock()
    token = tp.fresh_token()
    fake = tp.FakePlanner(token)
    client = sp.Client(ms.MsCredentials(token), transport=fake, clock=clock, sleep=clock.sleep)
    mapping = {"schema": 1, "cards": {}}

    def persist(k, i):
        mapping["cards"][k] = i
        return True

    rows = [tp.row(), tp.row(key="c02")]
    out = [sp.preview_step(client, tp.PLAN, tp.BUCKET, rows, mapping)["code"]]
    for k in ("c01", "c02"):
        out.append(sp.sync_step(client, tp.PLAN, tp.BUCKET, rows, mapping, k, lambda info: True, persist)["status"])
    changed = [tp.row(title="Otro"), tp.row(key="c02")]
    out.append(sp.sync_step(client, tp.PLAN, tp.BUCKET, changed, mapping, "c01", lambda info: True, persist)["status"])
    again = [tp.row(title="Otro"), tp.row(key="c02", title="Segunda cambiada")]
    out.append(sp.sync_step(client, tp.PLAN, tp.BUCKET, again, mapping, "c02", lambda info: False, persist)["status"])
    print(json.dumps([out, len(fake.log), len(fake.writes())]))
elif mode == "module":
    import unittest
    sys.path.insert(0, sys.argv[4])
    sys.argv = ["unittest", "tests.test_sl_planner"]
    unittest.main(module=None)
else:
    import http.client
    port = int(sys.argv[4])
    factory = lambda timeout: http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    transport = sp.HttpsTransport(factory)
    try:
        transport.send("GET", tp.TASK_PATH, None, {"Accept": "application/json"}, 5, 1000, time.monotonic() + 10)
    except sp.PlannerError as exc:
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


class C5NoNetwork(unittest.TestCase):
    """Criterios 5 y 6: una sincronizacion simulada completa, y la corrida entera de `tests.test_sl_planner`, en un
    `python -I -B` con el hook de eventos del interprete, no producen ningun evento de red. El control positivo demuestra que
    el hook ve la red cuando el transporte real se dirige a 127.0.0.1 (a un puerto cerrado: no se conecta con nadie).
    `closed_port` tiene una carrera residual: solo afecta al control positivo, no al criterio."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="sl-planner-net-")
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
        self.assertEqual(result[2], 5)  # dos POST con sus detalles y un PATCH: la respuesta No no escribio

    def test_the_whole_module_run_produces_no_network_event(self):
        code, out, events, lines = self.run_child("module", ROOT, timeout=300)
        self.assertEqual(code, 0, "\n".join(lines[-15:]))
        self.assertEqual(network_events(events), [])
        ran = [line for line in lines if line.startswith("Ran ")]
        self.assertEqual(len(ran), 1, lines[-5:])
        self.assertGreater(int(ran[0].split()[1]), 80)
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
