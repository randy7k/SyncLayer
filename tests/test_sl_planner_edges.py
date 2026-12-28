"""Pruebas de bordes de la integracion con Planner (tarjeta c37, T12): paginacion, ETag, 429, estados HTTP, Unicode, datos hostiles
de Graph, nombres del plan y del bucket, `probe_task`, archivos `planner.json` y `planner-map.json` por la CLI y argumentos del
lanzador. Todo con el servicio simulado `FakePlanner` de tests/test_sl_planner.py y tokens GENERADOS por corrida (ningun literal,
ninguna red). Cada comportamiento de seguridad lleva un MUTANTE EJECUTADO: se compila una copia del modulo de produccion con UNA
guarda quitada o debilitada (`mutant`) y la misma comprobacion debe fallar contra ella. Los mutantes se cargan en un modulo aparte
y no tocan los archivos. Sin nombres de agente como literal (PARAMETRIZED de tests/test_rename.py)."""

import contextlib
import json
import os
import re
import secrets
import sys
import types
import shutil
import subprocess
import unicodedata
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import sl_cli  # noqa: E402
import sl_msauth as ms  # noqa: E402
import sl_planner as sp  # noqa: E402
import sl_plannermap as pm  # noqa: E402
import test_sl_cli as tc  # noqa: E402
import test_sl_launcher as tl  # noqa: E402
import test_sl_planner as tp  # noqa: E402
import test_sl_planner_cmd as tcmd  # noqa: E402
import test_sl_trello as tt  # noqa: E402

PLAN = tp.PLAN
BUCKET = tp.BUCKET
OTHER_BUCKET = tp.OTHER_BUCKET
LIST_PATH = tp.LIST_PATH
row = tp.row
DEL = object()
L = tl.L


def jb(obj):
    return json.dumps(obj).encode("ascii")


def mutant(old, new, path=None, name="sl_planner_mutant", count=None):
    """Copia del modulo de produccion con `old` cambiado por `new` (la primera aparicion, o `count` si se da). Falla si `old` no esta:
    asi un refactor del modulo rompe la prueba en vez de dejar un mutante que no muta."""
    path = path or tp.MODULE_PATH
    with open(path, encoding="utf-8") as handle:
        text = handle.read()
    if old not in text:
        raise AssertionError("el mutante no aplica: no esta %r" % old)
    mod = types.ModuleType(name)
    mod.__file__ = path
    exec(compile(text.replace(old, new, 1 if count is None else count), path, "exec"), mod.__dict__)
    return mod


def pmutant(old, new):
    return mutant(old, new, path=os.path.join(ROOT, "tools", "sl_plannermap.py"), name="sl_plannermap_mutant")


def caught(case, check, mod):
    """`check(mod)` debe FALLAR (AssertionError o un error del modulo mutante) contra el mutante `mod`."""
    try:
        check(mod)
    except (AssertionError, mod.PlannerError, IndexError):     # IndexError: sin el tope de reintentos se agota RETRY_429
        return
    case.fail("el mutante no fue detectado")


def hidden(text):
    return any(unicodedata.category(c) in ("Cc", "Cf", "Zl", "Zp", "Cs") or (unicodedata.category(c) == "Zs" and c != " ")
               for c in text)


class OddPlanner(tp.FakePlanner):
    """FakePlanner con respuestas forzadas por tipo: override[tipo] = (estado, cuerpo) se usa UNA vez en lugar de la respuesta normal."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.override = {}

    def _normal(self, kind, tid, path, parsed, headers):
        if kind in self.override:
            status, body = self.override.pop(kind)
            return status, body, None
        return super()._normal(kind, tid, path, parsed, headers)


class EdgeCase(tp.EngineCase):
    def reset(self):
        self.fake = OddPlanner(self.token)
        self.mapping = {"schema": 1, "cards": {}}
        self.persisted = []

    def cl(self, mod=sp):
        return mod.Client(ms.MsCredentials(self.token), transport=self.fake, clock=self.clock, sleep=self.clock.sleep)

    def prev(self, rows, mod=sp):
        return mod.preview_step(self.cl(mod), PLAN, BUCKET, rows, self.mapping)

    def sync_with(self, rows, key, confirm=None, mod=sp, client=None):
        return mod.sync_step(client or self.cl(mod), PLAN, BUCKET, rows, self.mapping, key,
                             (lambda info: True) if confirm is None else confirm, self.persist)

    def real_client(self, *items):
        factory = tt.Factory(*items)
        return sp.Client(ms.MsCredentials(self.token), transport=sp.HttpsTransport(factory, clock=self.clock),
                         clock=self.clock, sleep=self.clock.sleep), factory

    def foreign(self, n):
        return [self.fake.add("ajena %d" % i) for i in range(n)]

    def page(self, tids, link=None, extra=None):
        out = {"value": [self.fake._task(t) for t in tids]}
        if link is not None:
            out["@odata.nextLink"] = link
        if extra:
            out.update(extra)
        return jb(out)

    def script_list(self, *bodies):
        for body in bodies:
            self.fake.script["GETLIST"].append(("body", body))

    def mangle(self, **over):
        orig = self.fake._task

        def task(tid):
            data = orig(tid)
            for name, value in over.items():
                if value is DEL:
                    data.pop(name, None)
                else:
                    data[name] = value
            return data
        self.fake._task = task

    def link(self, tail="?$skiptoken=P0", base="https://graph.microsoft.com", bucket=BUCKET):
        return "%s/v1.0/planner/buckets/%s/tasks%s" % (base, bucket, tail)

    def gets(self, path_part):
        return len([e for e in self.fake.log if e["method"] == "GET" and path_part in e["path"]])


# ---------------------------------------------------------------------------------------------------------------------
# Paginacion

class Pagination(EdgeCase):
    def test_exactly_pages_max_pages_is_read_and_one_more_is_a_suspect_bucket(self):
        self.fake.page = 1
        self.foreign(sp.PAGES_MAX)
        out = self.prev([row()])
        self.assertEqual((out["code"], out["listed"], len(out["writes"])), (0, sp.PAGES_MAX, 1))
        self.assertEqual(self.gets("/tasks"), sp.PAGES_MAX)
        self.reset()
        self.fake.page = 1
        self.foreign(sp.PAGES_MAX + 1)
        out = self.prev([row()])
        self.assertEqual((out["code"], out["reason"], out["blocked"], out["writes"]), (1, "bucket_suspect", True, []))
        self.assertEqual(self.gets("/tasks"), sp.PAGES_MAX)          # no pide la pagina siguiente

    def test_a_mutant_without_the_page_cap_is_caught(self):
        def check(mod):
            self.reset()
            self.fake.page = 1
            self.foreign(sp.PAGES_MAX + 1)
            out = self.prev([row()], mod)
            self.assertEqual((out["code"], out["reason"]), (1, "bucket_suspect"))
        check(sp)
        caught(self, check, mutant("PAGES_MAX = 20", "PAGES_MAX = 2000"))

    def test_the_task_count_boundary_199_and_200_with_and_without_unmapped_rows(self):
        self.fake.page = 50
        self.foreign(199)
        out = self.prev([row()])
        self.assertEqual((out["code"], out["listed"], len(out["writes"])), (0, 199, 1))
        self.reset()
        self.fake.page = 50
        self.foreign(200)
        out = self.prev([row()])
        self.assertEqual((out["code"], out["reason"], out["listed"]), (1, "bucket_suspect", 200))
        self.assertEqual(out["writes"], [])
        # 200 tareas y TODAS las filas con entrada en el mapa: no es sospechoso
        self.reset()
        self.fake.page = 50
        self.foreign(199)
        self.seed(row())
        out = self.prev([row()])
        self.assertEqual((out["code"], out["listed"], out["writes"]), (0, 200, []))
        # ... pero una segunda fila sin entrada si lo vuelve sospechoso (bloquea TODO el plan)
        out = self.prev([row(), row("c02", "Titulo dos")])
        self.assertEqual((out["code"], out["reason"]), (1, "bucket_suspect"))
        # 200 tareas y la fila sin entrada se empareja por prefijo: no es sospechoso
        self.reset()
        self.fake.page = 50
        self.foreign(199)
        self.fake.add("[c01] Titulo uno", description=None)
        out = self.prev([row()])
        self.assertEqual((out["code"], out["matches"], [w.op for w in out["writes"]]), (0, {"c01": "t%027d" % 200}, ["update"]))

    def test_a_mutant_without_the_suspect_threshold_is_caught(self):
        def check(mod):
            self.reset()
            self.fake.page = 50
            self.foreign(200)
            out = self.prev([row()], mod)
            self.assertEqual((out["code"], out["reason"]), (1, "bucket_suspect"))
        check(sp)
        caught(self, check, mutant("TASKS_SUSPECT = 200", "TASKS_SUSPECT = 20000"))

    def test_next_link_forms_that_are_never_followed(self):
        other = "https://graph.microsoft.com/v1.0/planner/buckets/%s/tasks?$skiptoken=P0" % OTHER_BUCKET
        bad = (
            "https://evil.example/v1.0/planner/buckets/%s/tasks?$skiptoken=P0" % BUCKET,
            "https://graph.microsoft.com.evil.example/v1.0/planner/buckets/%s/tasks?$skiptoken=P0" % BUCKET,
            "https://graph.microsoft.com@evil.example/v1.0/planner/buckets/%s/tasks?$skiptoken=P0" % BUCKET,
            "https://graph.microsoft.com:443/v1.0/planner/buckets/%s/tasks?$skiptoken=P0" % BUCKET,
            "http://graph.microsoft.com/v1.0/planner/buckets/%s/tasks?$skiptoken=P0" % BUCKET,
            "HTTPS://graph.microsoft.com/v1.0/planner/buckets/%s/tasks?$skiptoken=P0" % BUCKET,
            "/v1.0/planner/buckets/%s/tasks?$skiptoken=P0" % BUCKET,
            other, self.link("?$skiptoken=P0&$top=5"), self.link("?$top=5"), self.link(""), self.link("?$skiptoken="),
            self.link("?$skiptoken=" + "a" * 1025), self.link("?$skiptoken=a b"), self.link("?$skiptoken=P0#frag"),
            self.link("?$skiptoken=P0\n"), self.link("/extra?$skiptoken=P0"),
            "https://graph.microsoft.com/v1.0/me", "https://graph.microsoft.com/v1.0/planner/tasks/" + "t" * 28,
            "", 5, True, False, 0, ["x"], {"a": 1},
        )
        for link in bad:
            with self.subTest(link=link):
                self.reset()
                self.foreign(1)
                self.script_list(self.page([], link))
                out = self.prev([row()])
                self.assertEqual((out["code"], out["reason"]), (1, "bad_response"))
                self.assertEqual(self.gets("/tasks"), 1)
                self.assertEqual(len(self.fake.writes()), 0)

    def test_a_null_next_link_ends_the_list_and_the_two_absolute_spellings_are_followed(self):
        for tail in ("?$skiptoken=P0", "?%24skiptoken=P0"):
            with self.subTest(tail=tail):
                self.reset()
                self.foreign(1)
                self.script_list(self.page([], self.link(tail)))     # primera pagina vacia con enlace; la segunda trae todo
                out = self.prev([row()])
                self.assertEqual((out["code"], out["listed"]), (0, 1))
                self.assertEqual(self.gets("/tasks"), 2)
        self.reset()
        self.foreign(1)
        self.script_list(jb({"value": [], "@odata.nextLink": None}))
        out = self.prev([row()])
        self.assertEqual((out["code"], out["listed"], self.gets("/tasks")), (0, 0, 1))

    def test_the_skiptoken_length_boundary_of_the_next_link(self):
        sp._next_path(self.link("?$skiptoken=" + "a" * 1024), BUCKET)
        tp.assert_planner(self, lambda: sp._next_path(self.link("?$skiptoken=" + "a" * 1025), BUCKET), "bad_response")

    def test_a_next_link_to_another_bucket_or_another_host_is_caught_by_mutants(self):
        other = self.link(bucket=OTHER_BUCKET)
        host = "https://evil.example/v1.0/planner/buckets/%s/tasks?$skiptoken=P0" % BUCKET

        def check_for(link):
            def check(mod):
                self.reset()
                self.foreign(1)
                self.script_list(self.page([], link))
                out = self.prev([row()], mod)
                self.assertEqual((out["code"], out["reason"]), (1, "bad_response"))
                self.assertEqual(self.gets("/tasks"), 1)
            return check
        check_for(other)(sp)
        check_for(host)(sp)
        caught(self, check_for(other), mutant("found.group(1) != bucket_id or ", "False or "))
        caught(self, check_for(host), mutant_no_host())

    def test_loops_are_bad_responses_and_a_mutant_without_the_memory_is_caught(self):
        a = self.link("?$skiptoken=A")
        b = self.link("?$skiptoken=B")

        def check_self(mod):
            self.reset()
            self.foreign(1)
            self.script_list(self.page([], a), self.page([], a))
            out = self.prev([row()], mod)
            self.assertEqual((out["code"], out["reason"]), (1, "bad_response"))
            self.assertEqual(self.gets("/tasks"), 2)

        def check_cycle(mod):
            self.reset()
            self.foreign(1)
            self.script_list(self.page([], a), self.page([], b), self.page([], a))
            out = self.prev([row()], mod)
            self.assertEqual((out["code"], out["reason"]), (1, "bad_response"))
            self.assertEqual(self.gets("/tasks"), 3)
        check_self(sp)
        check_cycle(sp)
        caught(self, check_self, mutant("if path in visited:", "if False:"))
        caught(self, check_cycle, mutant("if path in visited:", "if False:"))

    def test_page_shapes_and_duplicate_ids(self):
        tid = self.fake.add("ajena")
        cases = ((jb({}), "bad_response"), (jb({"value": {}}), "bad_response"), (jb({"value": None}), "bad_response"),
                 (jb([]), "bad_response"), (b"null", "bad_response"), (b"5", "bad_response"),
                 (self.page([tid, tid]), "bad_response"),
                 (self.page([tid], self.link("?$skiptoken=P0")), "bad_response"))   # P0 repite el id de la pagina anterior
        for body, reason in cases:
            with self.subTest(body=body[:40]):
                self.fake.script["GETLIST"][:] = []
                self.script_list(body)
                out = self.prev([row()])
                self.assertEqual((out["code"], out["reason"]), (1, reason))


def mutant_no_host():
    """Mutante del anfitrion de `_next_path`: no comprueba el prefijo y toma la ruta desde `/v1.0` (un enlace a otro anfitrion)."""
    path = tp.MODULE_PATH
    with open(path, encoding="utf-8") as handle:
        text = handle.read()
    first = 'if type(link) is not str or not link.startswith(prefix):'
    second = "path = link[len(prefix):]"
    assert first in text and second in text
    text = text.replace(first, "if type(link) is not str:", 1).replace(second, 'path = link[link.index("/v1.0"):]', 1)
    mod = types.ModuleType("sl_planner_mutant_host")
    mod.__file__ = path
    exec(compile(text, path, "exec"), mod.__dict__)
    return mod


# ---------------------------------------------------------------------------------------------------------------------
# ETag

class EtagEdges(EdgeCase):
    GOOD = ('W/"a"', 'W/"' + "a" * 256 + '"', 'W/"a+b/c=d_e.f-g"', 'W/"JzEtVGFzayAgQEBAQEBAQEBAQEBAQEBAWCc="')
    BAD = (DEL, None, 5, ["W/\"a\""], "", "abc", 'W/""', 'w/"a"', 'W/"a b"', 'W/"a"\n', 'W/"a"\r\n', 'W/"a\r\nb"', ' W/"a"',
           'W/"' + "a" * 257 + '"', 'W/"\u00e9"', 'W/"a\u0000"', "W/'a'", 'W/"a"x')

    def test_list_etags_with_a_bad_form_are_bad_responses(self):
        for etag in self.BAD:
            with self.subTest(etag=etag):
                self.reset()
                self.foreign(1)
                self.mangle(**{"@odata.etag": etag})
                out = self.prev([row()])
                self.assertEqual((out["code"], out["reason"], out["writes"]), (1, "bad_response", []))

    def test_list_etags_with_a_good_form_are_accepted(self):
        for etag in self.GOOD:
            with self.subTest(etag=etag):
                self.reset()
                self.foreign(1)
                self.mangle(**{"@odata.etag": etag})
                self.assertEqual(self.prev([row()])["code"], 0)

    def test_mutants_that_accept_any_etag_or_a_trailing_newline_are_caught(self):
        def check(mod):
            for etag in ('W/"a"\n', "abc", 5):
                self.reset()
                self.foreign(1)
                self.mangle(**{"@odata.etag": etag})
                self.assertEqual(self.prev([row()], mod)["code"], 1)
        check(sp)
        caught(self, check, mutant("return type(value) is str and _ETAG_RE.match(value) is not None", "return True"))
        caught(self, check, mutant('{1,256}"\\Z\')', '{1,256}"$\')'))

    def test_details_etags_and_descriptions_with_a_bad_shape(self):
        long_ok = "a" * sp.DESCRIPTION_READ_MAX
        cases = (
            ({"description": "x"}, "bad_response"),                                   # sin ETag
            ({"@odata.etag": 5, "description": "x"}, "bad_response"),
            ({"@odata.etag": 'W/"a"\n', "description": "x"}, "bad_response"),
            ({"@odata.etag": 'W/"d1"', "id": "z" * 28, "description": "x"}, "bad_response"),   # id de otra tarea
            ({"@odata.etag": 'W/"d1"', "description": 5}, "bad_response"),
            ({"@odata.etag": 'W/"d1"', "description": ["x"]}, "bad_response"),
            ({"@odata.etag": 'W/"d1"', "description": {"a": 1}}, "bad_response"),
            ({"@odata.etag": 'W/"d1"', "description": "a" * (sp.DESCRIPTION_READ_MAX + 1)}, "bad_response"),
        )
        for body, reason in cases:
            with self.subTest(body=str(body)[:50]):
                self.reset()
                self.seed(row())
                self.fake.script["GETDET"].append(("body", jb(body)))
                out = self.prev([row()])
                self.assertEqual((out["code"], out["reason"]), (1, reason))
        # un cuerpo con un sustituto suelto
        self.reset()
        self.seed(row())
        self.fake.script["GETDET"].append(("body", b'{"@odata.etag": "W/\\"d1\\"", "description": "\\ud800"}'))
        self.assertEqual(self.prev([row()])["reason"], "bad_response")
        # justo en el tope se lee; una tarea MAPEADA sin marcador es suya (alguien lo borro): la actualizacion lo restaura
        self.reset()
        tid = self.seed(row())
        self.fake.script["GETDET"].append(("body", jb({"@odata.etag": 'W/"d1"', "id": tid, "description": long_ok})))
        out = self.prev([row()])
        self.assertEqual((out["code"], [(w.op, w.fields) for w in out["writes"]]), (0, [("update", ("description",))]))
        # null = leida y vacia (no es "sin leer"): no es una tarea ajena y la actualizacion le pone la descripcion
        self.reset()
        tid = self.seed(row())
        self.fake.script["GETDET"].append(("body", jb({"@odata.etag": 'W/"d1"', "id": tid, "description": None})))
        out = self.prev([row()])
        self.assertEqual((out["code"], [(w.op, w.fields) for w in out["writes"]]), (0, [("update", ("description",))]))

    def test_mutants_that_skip_the_details_checks_are_caught(self):
        def check(mod):
            self.reset()
            tid = self.seed(row())
            self.fake.script["GETDET"].append(("body", jb({"@odata.etag": 'W/"d1"', "id": "z" * 28, "description": "x"})))
            self.assertEqual(self.prev([row()], mod)["reason"], "bad_response")

        def check_big(mod):
            self.reset()
            self.seed(row())
            self.fake.script["GETDET"].append(
                ("body", jb({"@odata.etag": 'W/"d1"', "description": "a" * (sp.DESCRIPTION_READ_MAX + 1)})))
            self.assertEqual(self.prev([row()], mod)["reason"], "bad_response")
        check(sp)
        check_big(sp)
        caught(self, check, mutant('if "id" in raw and raw["id"] != ident:', "if False:"))
        caught(self, check_big, mutant("size > DESCRIPTION_READ_MAX", "size > 10 ** 9"))

    def update_both(self):
        """Tarea mapeada con titulo y descripcion distintos de los de la fila: el plan hace dos PATCH (tarea y detalles)."""
        tid = self.seed(row(), title="[c01] viejo", description=pm.render_task(row(points=5))["description"])
        return tid

    def test_each_patch_carries_its_own_etag_and_they_differ(self):
        tid = self.update_both()
        out = self.sync_with([row()], "c01")
        self.assertEqual((out["code"], out["status"], out["partial"]), (0, "updated", False))
        patches = [e for e in self.fake.log if e["method"] == "PATCH"]
        self.assertEqual([e["path"].rsplit("/", 1)[-1] for e in patches], [tid, "details"])
        self.assertEqual(patches[0]["headers"]["If-Match"], tp.etag_of(1))
        self.assertEqual(patches[1]["headers"]["If-Match"], 'W/"d1"')
        self.assertNotEqual(patches[0]["headers"]["If-Match"], patches[1]["headers"]["If-Match"])

    def test_a_mutant_that_swaps_the_etags_is_caught(self):
        def check(mod):
            self.reset()
            self.update_both()
            out = self.sync_with([row()], "c01", mod=mod)
            self.assertEqual((out["code"], out.get("status")), (0, "updated"))
        check(sp)
        caught(self, check, mutant('etag=dict(etags)["details"]', 'etag=dict(etags)["task"]'))

    def test_a_412_on_the_task_stops_before_the_details_and_halts_the_client(self):
        tid = self.update_both()
        client = self.cl()
        self.fake.script["PATCHTASK"].append(("status", 412))
        out = self.sync_with([row()], "c01", client=client)
        self.assertEqual((out["code"], out["reason"], out["partial"], out["http_status"]), (1, "precondition", False, 412))
        self.assertEqual(self.fake.count("PATCH"), 1)
        sent = len(self.fake.log)
        out = self.sync_with([row()], "c01", client=client)           # el mismo cliente: ninguna peticion mas
        self.assertEqual((out["code"], out["reason"]), (1, "precondition"))
        self.assertEqual(len(self.fake.log), sent)
        self.assertEqual(self.fake.tasks[tid]["title"], "[c01] viejo")

    def test_a_412_on_the_details_is_partial_and_halts_the_client(self):
        tid = self.update_both()
        client = self.cl()
        self.fake.script["PATCHDET"].append(("status", 412))
        out = self.sync_with([row()], "c01", client=client)
        self.assertEqual((out["code"], out["reason"], out["partial"], out["http_status"]), (1, "precondition", True, 412))
        self.assertEqual(self.fake.tasks[tid]["title"], "[c01] Titulo uno")      # la tarea SI se actualizo
        sent = len(self.fake.log)
        self.assertEqual(self.sync_with([row()], "c01", client=client)["reason"], "precondition")
        self.assertEqual(len(self.fake.log), sent)

    def test_a_mutant_that_does_not_halt_after_412_409_401_is_caught(self):
        def check(mod):
            for status in (401, 409, 412):
                self.reset()
                tid = self.fake.add("[c01] x")
                client = self.cl(mod)
                self.fake.script["GETTASK"].append(("status", status))
                with self.assertRaises(mod.PlannerError):
                    client.request("GET", "/v1.0/planner/tasks/" + tid)
                sent = len(self.fake.log)
                with self.assertRaises(mod.PlannerError):
                    client.request("GET", "/v1.0/planner/tasks/" + tid)
                self.assertEqual(len(self.fake.log), sent)
        check(sp)
        caught(self, check, mutant("if reason in HALTING:", "if False:"))

    def test_a_stale_etag_between_the_read_and_the_write_changes_the_fingerprint(self):
        tid = self.seed(row(), title="[c01] viejo")
        first = self.prev([row()])["writes"][0].fingerprint
        self.assertEqual(self.prev([row()])["writes"][0].fingerprint, first)          # estable sin cambios
        self.fake.tasks[tid]["v"] += 1                                                 # otra persona edita la tarea
        second = self.prev([row()])["writes"][0].fingerprint
        self.assertNotEqual(first, second)
        # con la huella vieja la confirmacion se niega y no se escribe nada
        out = self.sync_with([row()], "c01", confirm=lambda info: info.fingerprint == first)
        self.assertEqual((out["code"], out["status"]), (0, "declined"))
        self.assertEqual(self.fake.writes(), [])
        # lo mismo con los detalles
        self.reset()
        tid = self.seed(row(), description=pm.render_task(row(points=3))["description"])
        first = self.prev([row()])["writes"][0].fingerprint
        self.fake.tasks[tid]["dv"] += 1
        self.assertNotEqual(self.prev([row()])["writes"][0].fingerprint, first)

    def test_a_mutant_that_leaves_the_etags_out_of_the_fingerprint_is_caught(self):
        def check(mod):
            self.reset()
            tid = self.seed(row(), title="[c01] viejo")
            first = self.prev([row()], mod)["writes"][0].fingerprint
            self.fake.tasks[tid]["v"] += 1
            self.assertNotEqual(self.prev([row()], mod)["writes"][0].fingerprint, first)
        check(sp)
        caught(self, check, mutant('"etags": [list(pair) for pair in etags],', '"etags": [],'))


# ---------------------------------------------------------------------------------------------------------------------
# 429 y estados HTTP

class RateLimitEdges(EdgeCase):
    def waits_for(self, value):
        self.reset()
        self.clock.sleeps[:] = []
        tid = self.fake.add("[c01] x")
        self.fake.script["GETTASK"].append(("retry", 429, value))
        self.cl().request("GET", "/v1.0/planner/tasks/" + tid)
        return self.clock.sleeps[-1], self.fake.count("GET")

    def test_retry_after_forms(self):
        cases = (("0", 2), ("1", 1), ("30", 30), ("31", 2), ("-1", 2), ("5, 5", 2), (" 5", 2), ("5 ", 2), ("5\n", 2),
                 ("05", 5), ("005", 5), ("030", 30), ("0030", 2), ("1e1", 2), ("0x5", 2), ("\uff15", 2),
                 ("99999999999999999999", 2), ("", 2), (None, 2))
        for value, wait in cases:
            with self.subTest(value=value):
                self.assertEqual(self.waits_for(value), (wait, 2))

    def test_mutants_of_the_retry_after_rule_are_caught(self):
        def check(mod):
            for value, wait in (("0", 2), ("31", 2), ("\uff15", 2)):
                self.reset()
                self.clock.sleeps[:] = []
                tid = self.fake.add("[c01] x")
                self.fake.script["GETTASK"].append(("retry", 429, value))
                self.cl(mod).request("GET", "/v1.0/planner/tasks/" + tid)
                self.assertEqual(self.clock.sleeps[-1], wait)
        check(sp)
        caught(self, check, mutant("if RETRY_AFTER_MIN <= seconds <= RETRY_AFTER_MAX:", "if True:"))
        caught(self, check, mutant("value.isascii() and value.isdigit()", "value.isdigit()"))

    def test_retry_after_is_ignored_on_other_statuses(self):
        tid = self.fake.add("[c01] x")
        self.fake.script["GETTASK"].append(("retry", 503, "7"))
        with self.assertRaises(sp.PlannerError) as ctx:
            self.cl().request("GET", "/v1.0/planner/tasks/" + tid)
        self.assertEqual((ctx.exception.reason, self.clock.sleeps, self.fake.count("GET")), ("status", [], 1))

    def test_three_retries_then_rate_limited_for_every_method_and_the_post_is_the_only_one_repeated_blindly(self):
        for status_kind, method, path, body, etag in (
                ("GETTASK", "GET", "/v1.0/planner/tasks/" + "t%027d" % 1, None, None),
                ("PATCHTASK", "PATCH", "/v1.0/planner/tasks/" + "t%027d" % 1, {"title": "x"}, tp.etag_of(1)),
                ("POST", "POST", "/v1.0/planner/tasks", {"planId": PLAN, "bucketId": BUCKET, "title": "[c01] x",
                                                         "percentComplete": 0}, None)):
            with self.subTest(method=method):
                self.reset()
                self.clock.sleeps[:] = []
                self.fake.add("[c01] x")
                for _ in range(4):
                    self.fake.script[status_kind].append(("retry", 429, None))
                with self.assertRaises(sp.PlannerError) as ctx:
                    self.cl().request(method, path, body, etag=etag)
                self.assertEqual(ctx.exception.reason, "rate_limited")
                self.assertEqual(len(self.fake.log), 4)
                self.assertEqual(self.clock.sleeps[:3], [2, 4, 8])

    def test_a_create_that_is_rate_limited_four_times_is_rate_limited_not_unknown_and_persists_nothing(self):
        for _ in range(4):
            self.fake.script["POST"].append(("retry", 429, None))
        out = self.sync_with([row()], "c01")
        self.assertEqual((out["code"], out["reason"], out["partial"]), (1, "rate_limited", False))
        self.assertEqual((self.fake.count("POST"), self.persisted, self.fake.tasks), (4, [], {}))
        # tres 429 y luego el exito: UNA tarea y se guarda una vez
        self.reset()
        for _ in range(3):
            self.fake.script["POST"].append(("retry", 429, "1"))
        out = self.sync_with([row()], "c01")
        self.assertEqual((out["code"], out["status"]), (0, "created"))
        self.assertEqual((self.fake.count("POST"), len(self.fake.tasks), len(self.persisted)), (4, 1, 1))

    def test_a_mutant_without_the_retry_cap_is_caught(self):
        def check(mod):
            self.reset()
            tid = self.fake.add("[c01] x")
            for _ in range(4):
                self.fake.script["GETTASK"].append(("retry", 429, None))
            with self.assertRaises(mod.PlannerError) as ctx:
                self.cl(mod).request("GET", "/v1.0/planner/tasks/" + tid)
            self.assertEqual(ctx.exception.reason, "rate_limited")
        check(sp)
        caught(self, check, mutant("if retries >= len(RETRY_429):", "if False:"))

    def test_429_counts_against_the_request_budget(self):
        tid = self.fake.add("[c01] x")
        for _ in range(3):
            self.fake.script["GETTASK"].append(("retry", 429, None))
        with mock.patch.object(sp, "MAX_REQUESTS", 2):
            with self.assertRaises(sp.PlannerError) as ctx:
                self.cl().request("GET", "/v1.0/planner/tasks/" + tid)
        self.assertEqual((ctx.exception.reason, len(self.fake.log)), ("budget", 2))

    def test_waiting_for_retry_after_can_exhaust_the_invocation_deadline(self):
        tid = self.fake.add("[c01] x")
        client = self.cl()
        self.clock.t += sp.INVOCATION_DEADLINE - 1
        self.fake.script["GETTASK"].append(("retry", 429, "30"))
        with self.assertRaises(sp.PlannerError) as ctx:
            client.request("GET", "/v1.0/planner/tasks/" + tid)
        self.assertEqual(ctx.exception.reason, "timeout")
        self.assertEqual(self.fake.count("GET"), 1)


class StatusEdges(EdgeCase):
    def test_statuses_outside_the_accepted_ones_for_each_method(self):
        for status, reason in ((100, "status"), (199, "status"), (205, "status"), (299, "status"), (300, "redirect"),
                               (303, "redirect"), (307, "redirect"), (308, "redirect"), (399, "redirect"), (400, "status"),
                               (418, "status"), (422, "status"), (500, "status"), (502, "status"), (504, "status"),
                               (599, "status"), (600, "status")):
            with self.subTest(status=status):
                self.reset()
                tid = self.fake.add("[c01] x")
                self.fake.script["GETTASK"].append(("status", status))
                err = tp.assert_planner(self, lambda: self.cl().request("GET", "/v1.0/planner/tasks/" + tid), reason)
                self.assertEqual(err.http_status, None if reason == "redirect" else status)

    def test_204_and_empty_200_on_patch(self):
        tid = self.fake.add("[c01] x")
        client, _factory = self.real_client(tp.Resp(204, b""))
        self.assertIsNone(client.request("PATCH", "/v1.0/planner/tasks/" + tid, {"title": "t"}, etag=tp.etag_of(1)))
        client, _factory = self.real_client(tp.Resp(200, b""))
        tp.assert_planner(self, lambda: client.request("PATCH", "/v1.0/planner/tasks/" + tid, {"title": "t"}, etag=tp.etag_of(1)),
                          "bad_json")
        for body in (b" ", b"\n"):
            client, _factory = self.real_client(tp.Resp(204, body))
            tp.assert_planner(self, lambda: client.request("PATCH", "/v1.0/planner/tasks/" + tid, {"title": "t"}, etag=tp.etag_of(1)),
                              "bad_response")

    def test_a_mutant_that_accepts_a_204_with_a_body_is_caught(self):
        def check(mod):
            client = mod.Client(ms.MsCredentials(self.token),
                                transport=mod.HttpsTransport(tt.Factory(tp.Resp(204, b'{"x":1}')), clock=self.clock),
                                clock=self.clock, sleep=self.clock.sleep)
            with self.assertRaises(mod.PlannerError) as ctx:
                client.request("PATCH", "/v1.0/planner/tasks/" + "t%027d" % 1, {"title": "t"}, etag=tp.etag_of(1))
            self.assertEqual(ctx.exception.reason, "bad_response")
        check(sp)
        caught(self, check, mutant('if data != b"":', "if False:"))

    def test_a_create_with_an_unknown_result_is_never_repeated_and_persists_nothing(self):
        for status in (301, 302, 307, 408, 409, 500, 502, 503, 504, 599):
            with self.subTest(status=status):
                self.reset()
                self.fake.script["POST"].append(("status", status))
                out = self.sync_with([row()], "c01")
                self.assertEqual((out["code"], out["reason"], out["partial"]), (1, "create_unknown", False))
                self.assertEqual((self.fake.count("POST"), self.persisted), (1, []))
        for status, reason in ((400, "status"), (404, "not_found"), (403, "forbidden"), (401, "unauthorized"),
                               (412, "precondition"), (422, "status")):
            with self.subTest(status=status):
                self.reset()
                self.fake.script["POST"].append(("status", status))
                out = self.sync_with([row()], "c01")
                self.assertEqual((out["code"], out["reason"], self.fake.count("POST"), self.persisted),
                                 (1, reason, 1, []))

    def test_a_409_on_a_create_is_unknown_but_the_client_stays_halted(self):
        client = self.cl()
        self.fake.script["POST"].append(("status", 409))
        out = self.sync_with([row()], "c01", client=client)
        self.assertEqual(out["reason"], "create_unknown")
        sent = len(self.fake.log)
        with self.assertRaises(sp.PlannerError) as ctx:
            client.request("GET", "/v1.0/planner/tasks/" + "t%027d" % 1)
        self.assertEqual((ctx.exception.reason, len(self.fake.log)), ("conflict", sent))

    def test_mutants_of_the_unknown_create_classification_are_caught(self):
        def check_409(mod):
            self.reset()
            self.fake.script["POST"].append(("status", 409))
            self.assertEqual(self.sync_with([row()], "c01", mod=mod)["reason"], "create_unknown")

        def check_500(mod):
            self.reset()
            self.fake.script["POST"].append(("status", 500))
            self.assertEqual(self.sync_with([row()], "c01", mod=mod)["reason"], "create_unknown")
        check_409(sp)
        check_500(sp)
        caught(self, check_409, mutant('(reason in _PRE_SEND_FAILURES and reason != "conflict")', "(reason in _PRE_SEND_FAILURES)"))
        caught(self, check_500, mutant("400 <= status < 500", "400 <= status < 600"))

    def test_a_201_with_a_useless_body_is_unknown_and_a_valid_one_is_saved(self):
        for body in (b"[]", b"{}", b"", b"null", jb({"id": "short"}), jb({"id": 5}), jb({"id": "t" * 27 + "/"}), b"{rota"):
            with self.subTest(body=body):
                self.reset()
                self.fake.override["POST"] = (201, body)
                out = self.sync_with([row()], "c01")
                self.assertEqual((out["code"], out["reason"]), (1, "create_unknown"))
                self.assertEqual((self.fake.count("POST"), self.persisted), (1, []))
        self.reset()
        self.fake.override["POST"] = (201, jb({"id": "N" * 28}))
        self.fake.tasks["N" * 28] = {"title": "x", "percent": 0, "bucket": BUCKET, "plan": PLAN, "v": 1, "dv": 1,
                                     "description": None}
        out = self.sync_with([row()], "c01")
        self.assertEqual((out["status"], self.persisted), ("created", [("c01", "N" * 28)]))

    def test_the_details_failing_after_the_create_is_partial_with_the_failure_status(self):
        for step, reason in ((("status", 500), "status"), (("status", 404), "not_found"), (("status", 403), "forbidden")):
            with self.subTest(step=step):
                self.reset()
                self.fake.script["GETDET"].append(step)
                out = self.sync_with([row()], "c01")
                self.assertEqual((out["code"], out["reason"], out["partial"], out["op"]), (1, reason, True, "create"))
                self.assertEqual(self.persisted, [("c01", "t%027d" % 1)])
                self.assertEqual(self.fake.count("PATCH"), 0)
        # un cuerpo de detalles invalido tras crear
        for body in (b"[]", jb({"description": "x"}), jb({"@odata.etag": 5})):
            self.reset()
            self.fake.override["GETDET"] = (200, body)
            out = self.sync_with([row()], "c01")
            self.assertEqual((out["code"], out["reason"], out["partial"]), (1, "bad_response", True))

    def test_a_200_with_empty_body_on_the_first_patch_of_an_update_is_not_partial_but_may_have_applied(self):
        """Limite documentado en sync_step: un fallo tras enviar un PATCH puede haberlo aplicado; releer antes de reintentar."""
        self.seed(row(), title="[c01] viejo")
        self.fake.override["PATCHTASK"] = (200, b"")
        out = self.sync_with([row()], "c01")
        self.assertEqual((out["code"], out["reason"], out["partial"]), (1, "bad_json", False))


# ---------------------------------------------------------------------------------------------------------------------
# Unicode

class UnicodeEdges(EdgeCase):
    TITLES = {"bidi": "a\u202eb", "isolate": "a\u2066b\u2069", "ls": "a\u2028b", "ps": "a\u2029b", "zw": "a\u200bb\u200d",
              "bom": "a\ufeffb", "comb": "a\u0301\u0302\u0303\u0304b", "lone mark": "\u0301abc", "zs": "a\u2003b\u00a0c\u3000",
              "nul": "a\x00b", "tab": "a\tb", "lf": "a\nb", "cr": "a\rb", "del": "a\x7fb", "c1": "a\x85b",
              "tag": "a\U000e0041b", "astral": "a\U0001f600b", "fake escape": "a <U+202E> b"}

    def test_every_title_goes_to_graph_as_ascii_json_and_back_unchanged_and_is_shown_escaped(self):
        for name, title in self.TITLES.items():
            with self.subTest(name=name):
                self.reset()
                out = self.prev([row(title=title)])
                self.assertEqual((out["code"], len(out["writes"])), (0, 1), name)
                info = out["writes"][0]
                self.assertEqual(dict(info.values)["title"], "[c01] " + title)
                shown = sp.describe_write(info)
                self.assertFalse(any(hidden(line) for line in shown), (name, shown))
                res = self.sync_with([row(title=title)], "c01")
                self.assertEqual((res["code"], res["status"]), (0, "created"), name)
                post = [e for e in self.fake.log if e["method"] == "POST"][0]
                self.assertTrue(post["raw"].isascii())
                self.assertEqual(post["body"]["title"], "[c01] " + title)
                self.assertEqual(self.fake.tasks[res["id"]]["title"], "[c01] " + title)
                # y la tarea creada se relee sin cambios (ida y vuelta del codec)
                again = self.prev([row(title=title)])
                self.assertEqual((again["code"], again["writes"]), (0, []), name)

    def test_the_hidden_forms_come_out_as_visible_escapes_and_a_fake_escape_stays_literal(self):
        info = self.prev([row(title="a\u202eb\u2003c\u0301\u0302d")])["writes"][0]
        shown = "\n".join(sp.describe_write(info))
        self.assertIn("Titulo: [c01] a<U+202E>b<U+2003>c\u0301<U+0302>d", shown)
        info = self.prev([row(title="x <U+202E> y")])["writes"][0]
        self.assertIn("Titulo: [c01] x <U+202E> y", "\n".join(sp.describe_write(info)))

    def test_mutants_that_show_hidden_characters_are_caught(self):
        def check(mod):
            self.reset()
            info = self.prev([row(title="a\u202eb\u2003c")])["writes"][0]
            self.assertFalse(any(hidden(line) for line in mod.describe_write(mod.WriteInfo(tuple(info)))))
        check(sp)
        caught(self, check, mutant("odd = set(sl_plannermap.sl_product.lookalike_indexes(text))", "odd = set()"))
        caught(self, check, mutant('_HIDDEN_CATEGORIES = ("Cc", "Cf", "Cs", "Co", "Cn", "Zl", "Zp")', "_HIDDEN_CATEGORIES = ()"))

    def test_a_lone_surrogate_in_a_row_is_bad_input_and_nothing_is_requested(self):
        for bad in ("a\ud800b", "\udfff"):
            with self.subTest(bad=bad):
                self.reset()
                out = self.prev([row(title=bad)])
                self.assertEqual((out["code"], out["reason"], self.fake.log), (1, "bad_input", []))
                res = self.sync_with([row(title=bad)], "c01")
                self.assertEqual((res["code"], res["reason"], self.fake.log), (1, "bad_input", []))

    def test_the_title_cut_at_255_utf16_units(self):
        astral = "\U0001f600"
        full = lambda t: pm.render_task(row(title=t))["title"]      # noqa: E731
        units = lambda t: len(t) + sum(1 for c in t if ord(c) > 0xFFFF)   # noqa: E731
        self.assertEqual(full("a" * 249), "[c01] " + "a" * 249)
        self.assertEqual(units(full("a" * 249)), 255)
        cut = full("a" * 250)
        self.assertEqual((units(cut), cut.endswith("..."), cut[:-3] == ("[c01] " + "a" * 250)[:252]), (255, True, True))
        self.assertEqual(units(full("a" * 247 + astral)), 255)                       # cabe justo
        cut = full("a" * 248 + astral)
        self.assertEqual((units(cut), cut.endswith("...")), (255, True))
        self.assertNotIn(astral, cut)
        straddle = full("a" * 245 + astral + "a" * 10)                                # el par no se parte
        self.assertEqual((units(straddle), straddle.endswith("..."), astral in straddle), (254, True, False))
        for text in (full("\u00e9" * 400), full(astral * 300), full("a" * 5000)):
            self.assertLessEqual(units(text), 255)
            self.assertFalse(any(0xD800 <= ord(c) <= 0xDFFF for c in text))
            text.encode("utf-8")

    def test_a_mutant_that_counts_an_astral_as_one_unit_is_caught(self):
        def check(mod):
            title = mod.render_task(row(title="a" * 245 + "\U0001f600" * 10))["title"]
            self.assertLessEqual(len(title) + sum(1 for c in title if ord(c) > 0xFFFF), 255)
        check(pm)
        caught_pm(self, check, pmutant("if used + width > room:", "if used + 1 > room:"))

    def test_titles_that_look_like_a_prefix(self):
        for title in ("[c01] Hola", "[c02] otra", "[C01] x", "", "[c01]", "x [c01] y"):
            with self.subTest(title=title):
                self.reset()
                self.seed(row(title=title))
                out = self.prev([row(title=title)])
                self.assertEqual((out["code"], out["writes"]), (0, []))
        self.assertEqual(pm.render_task(row(title="[c01] Hola"))["title"], "[c01] [c01] Hola")
        self.assertEqual(pm.parse_title("[c01] [c01] Hola"), ("c01", "[c01] Hola"))

    def test_foreign_titles_that_only_look_like_a_prefix_are_ignored(self):
        for title in ("[C01] x", "[c01]x", "[c01]", "[c1] x", "x [c01] y", " [c01] x", "[c01]\u00a0x", "[c01\u200b] x", "[c01 ] x",
                      "\u2018c01\u2019 x", "[\uff43\uff10\uff11] x", "[c\uff10\uff11] x", "[c0\uff11] x"):
            with self.subTest(title=title):
                self.reset()
                self.fake.add(title, description=None)
                out = self.prev([row()])
                self.assertEqual((out["code"], out["matches"], out["view_problems"], out["warnings"]), (0, {}, [], []))
                self.assertEqual([w.op for w in out["writes"]], ["create"])
        # el unico que si es candidato: prefijo valido con espacio
        self.reset()
        tid = self.fake.add("[c01] ", description=None)
        out = self.prev([row()])
        self.assertEqual(out["matches"], {"c01": tid})

    def test_a_foreign_task_with_a_description_and_the_key_prefix_is_ignored_and_a_second_task_is_created(self):
        """Callejon documentado de c35: la tarea ajena no se pisa; la clave se crea aparte."""
        tid = self.fake.add("[c01] mia", description="texto que no es de SyncLayer")
        out = self.prev([row()])
        self.assertEqual((out["code"], out["matches"], [w.op for w in out["writes"]]), (0, {}, ["create"]))
        self.assertEqual(self.fake.tasks[tid]["description"], "texto que no es de SyncLayer")

    def test_a_mutant_that_pairs_a_foreign_description_is_caught(self):
        def check(mod):
            self.reset()
            self.fake.add("[c01] mia", description="texto ajeno")
            out = self.prev([row()], mod)
            self.assertEqual(out["matches"], {})
        check(sp)
        caught_pm_engine(self, check)


class NotesEdges(EdgeCase):
    """Notas de release en la descripcion: Unicode, saltos de linea, sustitutos y el tope."""

    def rel(self, notes):
        return tp.notes_release(notes=notes)

    def test_hostile_notes_round_trip_without_an_update_and_travel_as_ascii(self):
        for name, notes in (("bidi", "- a\u202eb\n- c"), ("ls", "- a\u2028b"), ("zw", "- a\u200bb\n\n\n- c"), ("marker", "synclayer-card: c09\n---\nx"),
                            ("dashes", "---\n---"), ("astral", "- \U0001f600\n- x"), ("blank edge", "- a\n\n"), ("tabs", "-\ta\n\t")):
            with self.subTest(name=name):
                self.reset()
                r = row(release=self.rel(notes))
                res = self.sync_with([r], "c01")
                self.assertEqual((res["code"], res["status"]), (0, "created"), name)
                post_details = [e for e in self.fake.log if e["method"] == "PATCH" and e["path"].endswith("/details")][0]
                self.assertTrue(post_details["raw"].isascii())
                self.assertEqual(post_details["body"]["description"], pm.render_task(r)["description"])
                again = self.prev([r])
                self.assertEqual((again["code"], again["writes"], again["view_problems"]), (0, [], []), name)

    def test_crlf_from_graph_is_normalized_for_multiline_notes_but_a_lone_cr_is_not(self):
        r = row(release=self.rel("- a\n\n- b"))
        self.seed(r)
        self.fake.crlf = True
        self.assertEqual(self.prev([r])["writes"], [])
        # un CR suelto (sin LF) no se normaliza: la descripcion deja de coincidir y la tarea mapeada se restaura, sin fallar
        self.reset()
        tid = self.seed(r)
        self.fake.tasks[tid]["description"] = self.fake.tasks[tid]["description"].replace("\n", "\r")
        out = self.prev([r])
        self.assertEqual((out["code"], out["reason"] if out["code"] else None), (0, None))
        self.assertEqual(len(self.fake.writes()), 0)

    def test_rows_that_cannot_be_rendered_are_bad_input_before_any_request(self):
        for notes in ("- a\r\n- b", "x\ud800y", "- \udfff"):
            with self.subTest(notes=notes):
                self.reset()
                r = row(release=self.rel(notes))
                out = self.prev([r])
                self.assertEqual((out["code"], out["reason"], self.fake.log), (1, "bad_input", []))
                res = self.sync_with([r], "c01")
                self.assertEqual((res["code"], res["reason"], self.fake.log), (1, "bad_input", []))

    def test_the_description_cap_skips_only_that_key_and_the_boundary_is_exact(self):
        import sl_boardmap
        limit = sl_boardmap.DESC_MAX
        base = len(pm.render_task(row(release=self.rel("x")))["description"]) - 1
        exact = self.rel("x" * (limit - base))
        self.assertEqual(len(pm.render_task(row(release=exact))["description"]), limit)
        out = self.prev([row(release=exact)])
        self.assertEqual((out["code"], out["warnings"], len(out["writes"])), (0, [], 1))
        over = self.rel("x" * (limit - base + 1))
        out = self.prev([row(release=over), row("c02", "Titulo dos")])
        self.assertEqual((out["code"], out["warnings"], [w.key for w in out["writes"]]), (0, [("desc_too_big", "c01")], ["c02"]))
        res = self.sync_with([row(release=over), row("c02", "Titulo dos")], "c01")
        self.assertEqual((res["code"], res["reason"], res["failed_key"]), (1, "desc_too_big", "c01"))
        self.assertEqual(self.fake.log[-1]["method"], "GET")
        self.assertEqual(self.fake.writes(), [])
        res = self.sync_with([row(release=over), row("c02", "Titulo dos")], "c02")
        self.assertEqual((res["code"], res["status"]), (0, "created"))
        # una fila saltada que ya esta en el mapa no es una huerfana
        self.reset()
        self.mapping["cards"]["c01"] = "t" * 28
        out = self.prev([row(release=over)])
        self.assertEqual([w for w in out["warnings"] if w[0] == "orphan"], [])

    def test_describe_write_refuses_anything_that_is_not_a_full_write_info(self):
        info = self.prev([row()])["writes"][0]
        for bad in (tuple(info), list(info), None, "x", 5, sp.WriteInfo(tuple(info)[:10]), sp.WriteInfo(tuple(info) + (1,))):
            tp.assert_planner(self, lambda: sp.describe_write(bad), "bad_input")

    def test_rows_with_a_bad_shape_are_bad_input_before_any_request(self):
        good = row()
        for rows in (None, (good,), [None], [{}], [dict(good, key="C01")], [dict(good, key=None)], [dict(good, status="Otro")],
                     [dict(good, title=5)], [dict(good, points=-1)], [dict(good, points=True)], [good, dict(good)],
                     [dict(good, extra=1)], [dict(good, release={"version": "1", "notes": None, "notes_state": "ok"})]):
            with self.subTest(rows=str(rows)[:60]):
                self.reset()
                out = self.prev(rows)
                self.assertEqual((out["code"], out["reason"], self.fake.log), (1, "bad_input", []))
        for key in (None, 5, b"c01"):
            self.reset()
            res = self.sync_with([good], key)
            self.assertEqual((res["code"], res["reason"], self.fake.log), (1, "bad_input", []))
        for bad in ({"schema": 2, "cards": {}}, {"cards": {}}, [], None, {"schema": 1, "cards": {"c01": "short"}},
                    {"schema": 1, "cards": {"C01": "t" * 28}}):
            self.reset()
            self.mapping = bad
            out = self.prev([good])
            self.assertEqual((out["code"], out["reason"], self.fake.log), (1, "bad_input", []))


def caught_pm(case, check, mod):
    try:
        check(mod)
    except AssertionError:
        return
    case.fail("el mutante no fue detectado")


def caught_pm_engine(case, check):
    """Mutante de plannermap cargado en el motor: se sustituye `sl_plannermap` en una copia de sl_planner."""
    mod = mutant('API_HOST = "graph.microsoft.com"', 'API_HOST = "graph.microsoft.com"')    # copia sin cambios del motor
    mod.sl_plannermap = pmutant('if state == "none" and task["description"]:', 'if False:')
    try:
        check(mod)
    except (AssertionError, mod.PlannerError):
        return
    case.fail("el mutante no fue detectado")


# ---------------------------------------------------------------------------------------------------------------------
# Datos hostiles de Graph

class HostileGraph(EdgeCase):
    def bad(self, expect="bad_response", rows=None):
        out = self.prev(rows if rows is not None else [row()])
        self.assertEqual((out["code"], out["reason"], out["writes"]), (1, expect, []))
        self.assertEqual(self.fake.writes(), [])
        return out

    def test_ids_with_an_invalid_shape(self):
        valid = "t%027d" % 1
        ids = (valid[:27], valid + "x", "t" * 27 + "/", "t" * 27 + "?", "t" * 25 + "..", "t" * 27 + "\x00", "\u0410" * 28,
               "t" * 27 + "\n", "t" * 27 + " ", "", None, 5, ["a"], "t" * 14 + "%2f" + "t" * 11)
        for ident in ids:
            with self.subTest(ident=ident):
                self.reset()
                self.foreign(1)
                self.mangle(id=ident)
                self.bad()

    def test_mutants_that_skip_the_id_checks_are_caught(self):
        def check(mod):
            self.reset()
            self.foreign(1)
            self.mangle(id="t" * 27)
            out = self.prev([row()], mod)
            self.assertEqual((out["code"], out["reason"]), (1, "bad_response"))
        check(sp)
        caught(self, check, mutant("if (not sl_plannermap.valid_planner_id(ident) or", "if (False or"))

    def test_ids_in_a_request_path_never_reach_the_network(self):
        client = self.cl()
        for tid in ("t" * 27, "t" * 29, "t" * 27 + "/", "t" * 27 + "?x", "..", "t" * 27 + "\x00", "t" * 26 + "%", "",
                    "\u0410" * 28):
            for path in ("/v1.0/planner/tasks/" + tid, "/v1.0/planner/tasks/%s/details" % tid,
                         "/v1.0/planner/buckets/%s/tasks" % tid, "/v1.0/planner/plans/" + tid, "/v1.0/planner/buckets/" + tid):
                with self.subTest(path=path):
                    tp.assert_planner(self, lambda: client.request("GET", path), "bad_response")
        self.assertEqual(self.fake.log, [])
        for path in ("/v1.0/planner/tasks/%s/details/x" % ("t" * 28), "/v1.0/planner/tasks/%s/other" % ("t" * 28),
                     "/v1.0/planner/tasks/", "/v1.0/planner/tasks//details", "/v1.0/planner/tasks/%s?x=1" % ("t" * 28),
                     "/v1.0/planner/tasks/%s/details?x=1" % ("t" * 28), "v1.0/planner/tasks", "//v1.0/planner/tasks",
                     "/v1.0/planner/tasks?x=1", "/v1.0/planner/tasks ", "/v1.0/planner/plans/%s/tasks" % ("t" * 28),
                     "/v1.0/planner/buckets/%s/tasks?$top=1" % ("t" * 28), "/v1.0/planner/buckets/%s/tasks/x" % ("t" * 28)):
            with self.subTest(path=path):
                tp.assert_planner(self, lambda: client.request("GET", path), "bad_response")
        self.assertEqual(self.fake.log, [])
        for method, path in (("DELETE", "/v1.0/planner/tasks/" + "t" * 28), ("PUT", "/v1.0/planner/tasks/" + "t" * 28),
                             ("POST", "/v1.0/planner/tasks/" + "t" * 28), ("GET", "/v1.0/planner/tasks"),
                             ("POST", "/v1.0/planner/buckets/%s/tasks" % ("t" * 28)), ("PATCH", "/v1.0/planner/plans/" + "t" * 28),
                             ("get", "/v1.0/planner/tasks/" + "t" * 28), (None, "/v1.0/planner/tasks"), ("GET", None)):
            with self.subTest(method=method, path=path):
                tp.assert_planner(self, lambda: client.request(method, path, {"a": 1} if method in ("POST", "PATCH") else None,
                                                               etag=tp.etag_of(1) if method == "PATCH" else None), "bad_response")
        self.assertEqual(self.fake.log, [])

    def test_a_mutant_that_does_not_validate_a_task_id_in_the_path_is_caught(self):
        def check(mod):
            self.reset()
            with self.assertRaises(mod.PlannerError):
                self.cl(mod).request("GET", "/v1.0/planner/tasks/" + "t" * 27)
            self.assertEqual(self.fake.log, [])
        check(sp)
        caught(self, check, mutant('or "?" in rest or not sl_plannermap.valid_planner_id(rest):', 'or "?" in rest:'))

    def test_percent_complete_titles_and_places(self):
        for name, value in (("percentComplete", "50"), ("percentComplete", 50.0), ("percentComplete", -1),
                            ("percentComplete", 101), ("percentComplete", True), ("percentComplete", None),
                            ("percentComplete", 10 ** 30), ("percentComplete", DEL), ("percentComplete", [50]),
                            ("title", DEL), ("title", None), ("title", 5), ("title", ["x"]), ("title", "x" * 1025),
                            ("title", "\U0001f600" * 513), ("title", "a\ud800b"),
                            ("bucketId", OTHER_BUCKET), ("bucketId", DEL), ("bucketId", "short"), ("bucketId", None),
                            ("planId", "Q" * 28), ("planId", DEL), ("planId", 5)):
            with self.subTest(field=name, value=value if value is not DEL else "DEL"):
                self.reset()
                self.foreign(1)
                self.mangle(**{name: value})
                self.bad()

    def test_boundaries_that_are_accepted(self):
        for name, value in (("percentComplete", 0), ("percentComplete", 100), ("title", "x" * 1024), ("title", "\U0001f600" * 512),
                            ("title", ""), ("title", "\u202e\u2028"), ("extra", {"a": [1, 2]}), ("orderHint", "x" * 100)):
            with self.subTest(field=name):
                self.reset()
                self.foreign(1)
                self.mangle(**{name: value})
                self.assertEqual(self.prev([row()])["code"], 0)

    def test_mutants_that_skip_the_field_checks_are_caught(self):
        cases = (("percentComplete", "50", "type(percent) is not int or not 0 <= percent <= 100", "False"),
                 ("percentComplete", 101, "type(percent) is not int or not 0 <= percent <= 100", "False"),
                 ("bucketId", OTHER_BUCKET, "(same_place and (where != bucket_id or plan != plan_id))", "False"),
                 ("title", "x" * 1025, "size > TITLE_READ_MAX", "size > 10 ** 9"),
                 ("title", "a\ud800b", "if 0xD800 <= code <= 0xDFFF:", "if False:"))
        for name, value, old, new in cases:
            with self.subTest(field=name, value=str(value)[:10]):
                def check(mod, name=name, value=value):
                    self.reset()
                    self.foreign(1)
                    self.mangle(**{name: value})
                    self.assertEqual(self.prev([row()], mod)["reason"], "bad_response")
                check(sp)
                caught(self, check, mutant(old, new))

    def test_duplicate_ids_in_one_page_and_between_pages(self):
        tid = self.fake.add("x")
        self.script_list(self.page([tid, tid]))
        self.bad()

    def test_raw_bodies(self):
        deep = b'{"value": [], "x": ' + b"[" * 33 + b"]" * 33 + b"}"
        ok_deep = b'{"value": [], "x": ' + b"[" * 30 + b"]" * 30 + b"}"
        cases = ((b"\xff\xfe", "bad_json"), (b"\xef\xbb\xbf{}", "bad_json"), (b"{", "bad_json"), (b"", "bad_json"),
                 (b'{"value": [], "value": []}', "bad_json"), (b'{"value": [], "x": NaN}', "bad_json"),
                 (b'{"value": [], "x": Infinity}', "bad_json"), (b'{"value": [], "x": -Infinity}', "bad_json"),
                 (deep, "bad_json"), (b"[]", "bad_response"), (b"null", "bad_response"), (b'"x"', "bad_response"),
                 (b'{"value": [], "x": 1e999999}', None), (ok_deep, None), (b'{"value": []}', None),
                 (b'{"value": [], "x": "' + b"[" * 100 + b'"}', None),          # corchetes dentro de una cadena no cuentan
                 (b'{"value": [], "x": 1' + b"0" * 5000 + b"}", "bad_json"))      # entero gigante: el limite de digitos de Python
        for body, reason in cases:
            with self.subTest(body=body[:40]):
                self.reset()
                self.script_list(body)
                out = self.prev([row()])
                if reason is None:
                    self.assertEqual(out["code"], 0)
                else:
                    self.assertEqual((out["code"], out["reason"]), (1, reason))

    def test_mutants_of_the_json_guards_are_caught(self):
        deep = b'{"value": [], "x": ' + b"[" * 33 + b"]" * 33 + b"}"

        def case(body):
            def check(mod):
                self.reset()
                self.script_list(body)
                self.assertEqual(self.prev([row()], mod)["reason"], "bad_json")
            return check
        for body, old, new in ((deep, "if depth > JSON_MAX_DEPTH:", "if False:"),
                               (b'{"value": [], "value": []}', "if key in out:", "if False:"),
                               (b'{"value": [], "x": NaN}', 'raise ValueError("constante no valida")', "return 0")):
            with self.subTest(old=old):
                case(body)(sp)
                caught(self, case(body), mutant(old, new))

    def test_response_size_limits(self):
        cap = sp.RESPONSE_MAX
        head = b'{"id": "%s", "pad": "' % ("t" * 28).encode("ascii")
        tail = b'"}'
        exact = head + b"x" * (cap - len(head) - len(tail)) + tail
        self.assertEqual(len(exact), cap)
        client, _f = self.real_client(tp.Resp(200, exact))
        self.assertEqual(client.request("GET", "/v1.0/planner/tasks/" + "t" * 28)["id"], "t" * 28)
        client, factory = self.real_client(tp.Resp(200, exact + b" "))
        tp.assert_planner(self, lambda: client.request("GET", "/v1.0/planner/tasks/" + "t" * 28), "too_big")
        self.assertTrue(factory.conns[0].closed)
        # una lista admite hasta LIST_RESPONSE_MAX
        big = b'{"value": [], "pad": "' + b"x" * (cap + 1000) + b'"}'
        client, _f = self.real_client(tp.Resp(200, big))
        self.assertEqual(client.request("GET", LIST_PATH)["value"], [])
        prefix, suffix = b'{"value": [], "pad": "', b'"}'
        edge = prefix + b"x" * (sp.LIST_RESPONSE_MAX - len(prefix) - len(suffix)) + suffix
        self.assertEqual(len(edge), sp.LIST_RESPONSE_MAX)
        client, _f = self.real_client(tp.Resp(200, edge))
        self.assertEqual(client.request("GET", LIST_PATH)["value"], [])
        client, _f = self.real_client(tp.Resp(200, edge + b" "))
        tp.assert_planner(self, lambda: client.request("GET", LIST_PATH), "too_big")
        # la cabecera Content-Length mayor que el tope corta sin leer el cuerpo
        client, _f = self.real_client(tp.Resp(200, b"{}", length=sp.RESPONSE_MAX + 1))
        tp.assert_planner(self, lambda: client.request("GET", "/v1.0/planner/tasks/" + "t" * 28), "too_big")

    def test_a_task_of_another_place_by_id_is_moved_and_blocks(self):
        for over in ({"bucket": OTHER_BUCKET}, {"bucket": OTHER_BUCKET, "plan": "Q" * 28}):
            with self.subTest(over=over):
                self.reset()
                tid = self.seed(row())
                self.fake.tasks[tid].update(over)
                out = self.prev([row()])
                self.assertEqual((out["code"], out["blocked"], out["view_problems"], out["writes"]),
                                 (0, True, [("moved", "c01")], []))
                res = self.sync_with([row()], "c01")
                self.assertEqual((res["code"], res["reason"]), (1, "blocked"))
                self.assertEqual(self.fake.writes(), [])
        # el mismo bucket con OTRO plan no existe en Graph: la lista lo rechaza como respuesta invalida (nunca se trata como suya)
        self.reset()
        tid = self.seed(row())
        self.fake.tasks[tid]["plan"] = "Q" * 28
        out = self.prev([row()])
        self.assertEqual((out["code"], out["reason"]), (1, "bad_response"))

    def test_a_task_by_id_with_another_id_or_a_missing_place_is_a_bad_response(self):
        tid = self.seed(row())
        self.fake.tasks[tid]["bucket"] = OTHER_BUCKET
        other = dict(self.fake._task(tid))
        for over in ({"id": "z" * 28}, {"planId": DEL}, {"bucketId": DEL}, {"@odata.etag": DEL}, {"percentComplete": "x"}):
            with self.subTest(over=list(over)):
                self.fake.script["GETTASK"][:] = []
                body = dict(other)
                for name, value in over.items():
                    if value is DEL:
                        body.pop(name, None)
                    else:
                        body[name] = value
                self.fake.script["GETTASK"].append(("body", jb(body)))
                self.assertEqual(self.prev([row()])["reason"], "bad_response")

    def test_a_missing_mapped_task_blocks_and_is_never_recreated(self):
        self.mapping["cards"]["c01"] = "z" * 28
        out = self.prev([row()])
        self.assertEqual((out["code"], out["blocked"], out["writes"], out["view_problems"]), (0, True, [], []))
        self.assertEqual(out["plan"]["problems"], [("missing_task", "c01")])
        res = self.sync_with([row()], "c01")
        self.assertEqual((res["code"], res["reason"]), (1, "blocked"))
        self.assertEqual(self.fake.count("POST"), 0)

    def test_other_statuses_on_the_by_id_read_of_a_mapped_task_fail_with_the_key_and_the_status(self):
        self.mapping["cards"]["c01"] = "z" * 28
        for status, reason in ((403, "forbidden"), (410, "status"), (500, "status"), (401, "unauthorized")):
            with self.subTest(status=status):
                self.fake.script["GETTASK"][:] = [("status", status)]
                out = self.prev([row()])
                self.assertEqual((out["code"], out["reason"], out["failed_key"], out["http_status"]), (1, reason, "c01", status))


# ---------------------------------------------------------------------------------------------------------------------
# Nombres del plan y del bucket

class NameEdges(EdgeCase):
    def names(self, fn, ident, kind, body):
        self.fake.script[kind].append(("body", body))
        return fn(self.cl(), ident)

    def test_plan_and_bucket_title_boundaries_and_shapes(self):
        astral = "\U0001f600"
        for fn, ident, kind, field in ((sp.plan_title, PLAN, "GETPLAN", "title"), (sp.bucket_title, BUCKET, "GETBUCKET", "name")):
            with self.subTest(fn=fn.__name__):
                for name in ("a" * 512, astral * 256, "", "\u202e\u2028x", "x" + astral):
                    self.reset()
                    self.assertEqual(self.names(fn, ident, kind, jb({"id": ident, field: name})), name)
                for name in ("a" * 513, astral * 257, "a" * 511 + astral):
                    self.reset()
                    tp.assert_planner(self, lambda: self.names(fn, ident, kind, jb({"id": ident, field: name})), "bad_response")
                for body in (jb({"id": ident, field: None}), jb({"id": ident, field: 5}), jb({"id": ident, field: ["x"]}),
                             jb({"id": ident}), jb({"id": "z" * 28, field: "x"}), jb({field: "x"}), jb({"id": 5, field: "x"}),
                             jb([]), b"null", b'"x"', b"5",
                             b'{"id": "%s", "%s": "\\ud800"}' % (ident.encode(), field.encode())):
                    self.reset()
                    tp.assert_planner(self, lambda: self.names(fn, ident, kind, body), "bad_response")
                self.reset()
                value = self.names(fn, ident, kind, jb({"id": ident, field: "ok", "owner": "x" * 5000, "deep": [[[1]]]}))
                self.assertEqual(value, "ok")                                     # los campos de mas se ignoran
                self.reset()
                tp.assert_planner(self, lambda: self.names(fn, ident, kind, b'{"id": 1, "id": 2}'), "bad_json")

    def test_invalid_ids_and_http_failures(self):
        for ident in ("short", "P" * 27, "P" * 29, "P" * 27 + "/", "", None, 5, "\u0410" * 28):
            for fn in (sp.plan_title, sp.bucket_title):
                tp.assert_planner(self, lambda: fn(self.cl(), ident), "bad_input")
        self.assertEqual(self.fake.log, [])
        for status, reason in ((404, "not_found"), (403, "forbidden"), (500, "status"), (401, "unauthorized")):
            self.reset()
            self.fake.script["GETPLAN"].append(("status", status))
            tp.assert_planner(self, lambda: sp.plan_title(self.cl(), PLAN), reason)

    def test_the_plan_title_of_a_plan_and_a_bucket_are_two_different_templates(self):
        sp.plan_title(self.cl(), PLAN)
        sp.bucket_title(self.cl(), BUCKET)
        self.assertEqual([e["path"] for e in self.fake.log], ["/v1.0/planner/plans/" + PLAN, "/v1.0/planner/buckets/" + BUCKET])

    def test_mutants_of_the_name_checks_are_caught(self):
        def too_long(mod):
            self.reset()
            self.fake.script["GETPLAN"].append(("body", jb({"id": PLAN, "title": "a" * 513})))
            with self.assertRaises(mod.PlannerError):
                mod.plan_title(self.cl(mod), PLAN)

        def other_id(mod):
            self.reset()
            self.fake.script["GETBUCKET"].append(("body", jb({"id": "z" * 28, "name": "x"})))
            with self.assertRaises(mod.PlannerError):
                mod.bucket_title(self.cl(mod), BUCKET)
        too_long(sp)
        other_id(sp)
        caught(self, too_long, mutant("NAME_MAX = 512", "NAME_MAX = 10 ** 6"))
        caught(self, other_id, mutant('item.get("id") != ident or ', "False or "))


# ---------------------------------------------------------------------------------------------------------------------
# probe_task

class ProbeEdges(EdgeCase):
    def probe(self, task_id, mod=sp):
        return mod.probe_task(self.cl(mod), PLAN, BUCKET, task_id)

    def test_listed_on_a_later_page_is_present_without_asking_by_id(self):
        self.fake.page = 1
        self.foreign(3)
        tid = self.fake.add("x")
        out = self.probe(tid)
        self.assertEqual((out["state"], out["code"]), ("present", 0))
        self.assertEqual(self.gets("/tasks/"), 0)

    def test_the_boundary_of_a_suspect_bucket_199_and_200(self):
        self.fake.page = 50
        self.foreign(199)
        out = self.probe("z" * 28)
        self.assertEqual((out["state"], out["http_status"]), ("absent", None))
        self.assertEqual(self.gets("/tasks/" + "z" * 28), 1)
        self.reset()
        self.fake.page = 50
        self.foreign(200)
        out = self.probe("z" * 28)
        self.assertEqual((out["state"], out["code"], out["reason"]), ("failed", 1, "bucket_suspect"))
        self.assertEqual(self.gets("/tasks/" + "z" * 28), 0)

    def test_a_mutant_that_removes_the_suspect_guard_would_report_absent(self):
        def check(mod):
            self.reset()
            self.fake.page = 50
            self.foreign(200)
            self.assertEqual(self.probe("z" * 28, mod)["state"], "failed")
        check(sp)
        caught(self, check, mutant("if len(tasks) >= TASKS_SUSPECT:", "if False:"))

    def test_only_an_exact_404_is_absent(self):
        for status, state, reason in ((404, "absent", None), (410, "failed", "status"), (403, "failed", "forbidden"),
                                      (401, "failed", "unauthorized"), (500, "failed", "status"), (429, "failed", "rate_limited")):
            with self.subTest(status=status):
                self.reset()
                self.foreign(1)
                step = ("retry", 429, None) if status == 429 else ("status", status)
                for _ in range(4 if status == 429 else 1):
                    self.fake.script["GETTASK"].append(step)
                out = self.probe("z" * 28)
                self.assertEqual((out["state"], out["reason"]), (state, reason))

    def test_a_404_on_the_bucket_list_is_failed_never_absent(self):
        self.fake.script["GETLIST"].append(("status", 404))
        out = self.probe("z" * 28)
        self.assertEqual((out["state"], out["reason"], out["http_status"]), ("failed", "not_found", 404))
        self.assertEqual(self.gets("/tasks/" + "z" * 28), 0)

    def test_hostile_by_id_answers_are_failed_and_never_absent(self):
        tid = self.fake.add("x")
        self.fake.tasks.pop(tid)                    # no esta en el bucket
        bodies = (b"[]", b"null", b"{rota", jb({"id": "z" * 28}), jb({"id": tid, "title": 5}))
        for body in bodies:
            with self.subTest(body=body):
                self.fake.script["GETTASK"][:] = [("body", body)]
                out = self.probe(tid)
                self.assertEqual(out["state"], "failed")
                self.assertNotEqual(out["code"], 0)

    def test_the_by_id_answer_in_another_place_is_moved_and_the_probe_never_writes(self):
        tid = self.fake.add("x", bucket=OTHER_BUCKET)
        self.assertEqual(self.probe(tid)["state"], "moved")
        tid2 = self.fake.add("y", bucket=OTHER_BUCKET, plan="Q" * 28)
        self.assertEqual(self.probe(tid2)["state"], "moved")
        self.assertEqual(self.fake.writes(), [])

    def test_invalid_ids_are_bad_input_before_any_request(self):
        for args in (("short", BUCKET, "z" * 28), (PLAN, "short", "z" * 28), (PLAN, BUCKET, "short"), (PLAN, BUCKET, None),
                     (PLAN, BUCKET, "z" * 27 + "/"), (None, BUCKET, "z" * 28)):
            tp.assert_planner(self, lambda: sp.probe_task(self.cl(), *args), "bad_input")
        self.assertEqual(self.fake.log, [])


# ---------------------------------------------------------------------------------------------------------------------
# planner.json y planner-map.json por la CLI

class FileEdges(tcmd.EBase):
    JUNK = "zq" + secrets.token_hex(6)

    def map_file(self):
        return os.path.join(self.area, "planner-map.json")

    def raw(self, path):
        with open(path, "rb") as f:
            return f.read()

    def put_raw(self, path, data):
        os.makedirs(self.area, exist_ok=True)
        with open(path, "wb") as f:
            f.write(data)

    def status(self):
        return self.run_inprocess(["planner"])

    def good_map(self, **cards):
        return pm.serialize_map({"schema": 1, "cards": cards})

    def test_crlf_files_are_read_like_lf_and_a_bom_or_junk_is_refused_without_echo(self):
        self.ready()
        text = pm.serialize_planner({"schema": 1, "plan": tcmd.PLAN, "bucket": tcmd.BUCKET})
        self.put_raw(self.planner_path(), text.replace("\n", "\r\n").encode("ascii"))
        code, out, err = self.status()
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn("Plan: plan %s, bucket %s" % (tcmd.PLAN, tcmd.BUCKET), out)
        self.put_raw(self.map_file(), self.good_map(c02="M" * 28).replace("\n", "\r\n").encode("ascii"))
        code, out, err = self.status()
        self.assertEqual((code, err, "Mapa: 1 tareas" in out), (0, "", True), out)
        bad = {
            "bom": b"\xef\xbb\xbf" + self.good_map().encode("ascii"),
            "junk": self.good_map().encode("ascii") + self.JUNK.encode("ascii"),
            "duplicate": ('{"schema": 1, "cards": {}, "cards": {"%s": 1}}' % self.JUNK).encode("ascii"),
            "unknown key": ('{"schema": 1, "cards": {}, "%s": 1}' % self.JUNK).encode("ascii"),
            "unknown card key": ('{"schema": 1, "cards": {"%s": "%s"}}' % (self.JUNK, "M" * 28)).encode("ascii"),
            "upper key": ('{"schema": 1, "cards": {"C01": "%s"}}' % ("M" * 28)).encode("ascii"),
            "short id": ('{"schema": 1, "cards": {"c01": "%s"}}' % self.JUNK).encode("ascii"),
            "int id": b'{"schema": 1, "cards": {"c01": 5}}',
            "schema 2": b'{"schema": 2, "cards": {}}', "schema str": b'{"schema": "1", "cards": {}}',
            "bool schema": b'{"schema": true, "cards": {}}', "float schema": b'{"schema": 1.0, "cards": {}}',
            "nan": b'{"schema": 1, "cards": {}, "x": NaN}', "array": b"[]", "null": b"null", "empty": b"", "only ws": b"  \n",
            "non ascii": ('{"schema": 1, "cards": {"c01": "%s\u00e9"}}' % self.JUNK).encode("utf-8"),
            "invalid utf8": b'{"schema": 1, "cards": {}}\xff',
            "too big": b'{"schema": 1, "cards": {}}' + b" " * 70000,
        }
        for name, data in bad.items():
            with self.subTest(name=name):
                self.put_raw(self.map_file(), data)
                code, out, err = self.status()
                self.assertEqual(code, 1, (name, out, err))
                self.assertNotIn(self.JUNK, out + err)
                self.assertTrue(err.strip(), name)
                self.assertNotIn("Huella de la lectura", out)

    def test_planner_json_bad_files_are_refused_without_echo(self):
        self.ready()
        good = pm.serialize_planner({"schema": 1, "plan": tcmd.PLAN, "bucket": tcmd.BUCKET})
        bad = {
            "bom": b"\xef\xbb\xbf" + good.encode("ascii"),
            "junk": good.encode("ascii") + self.JUNK.encode("ascii"),
            "duplicate": ('{"bucket": "%s", "plan": "%s", "plan": "%s", "schema": 1}' % (tcmd.BUCKET, tcmd.PLAN, self.JUNK)).encode(),
            "unknown": ('{"bucket": "%s", "plan": "%s", "schema": 1, "%s": 1}' % (tcmd.BUCKET, tcmd.PLAN, self.JUNK)).encode(),
            "missing bucket": ('{"plan": "%s", "schema": 1}' % tcmd.PLAN).encode(),
            "short plan": ('{"bucket": "%s", "plan": "%s", "schema": 1}' % (tcmd.BUCKET, self.JUNK)).encode(),
            "url as plan": ('{"bucket": "%s", "plan": "https://%s.example/x", "schema": 1}' % (tcmd.BUCKET, self.JUNK)).encode(),
            "bucket int": ('{"bucket": 5, "plan": "%s", "schema": 1}' % tcmd.PLAN).encode(),
            "too big": good.encode("ascii") + b" " * 2000, "empty": b"", "array": b"[]",
        }
        for name, data in bad.items():
            with self.subTest(name=name):
                self.put_raw(self.planner_path(), data)
                code, out, err = self.status()
                self.assertEqual(code, 1, (name, out, err))
                self.assertNotIn(self.JUNK, out + err)
                self.assertNotIn("Huella de la lectura", out)
        # y el alta no pisa un archivo basura: sale 1 sin escribir
        before = self.raw(self.planner_path())
        code, out, err = self.run_inprocess(["planner", "init", tcmd.PLAN, tcmd.BUCKET])
        self.assertEqual(code, 1)
        self.assertEqual(self.raw(self.planner_path()), before)

    def test_a_non_canonical_but_valid_file_is_accepted_and_a_thousand_entries_are_the_cap(self):
        self.ready()
        self.put_raw(self.planner_path(), ('{"schema":1,"plan":"%s","bucket":"%s"}' % (tcmd.PLAN, tcmd.BUCKET)).encode())
        code, out, err = self.status()
        self.assertEqual((code, err), (0, ""), out)
        keys = ["c%02d" % n for n in range(1, 100)] + ["c%d" % n for n in range(100, 1001)]
        self.assertEqual(len(keys), 1000)
        cards = dict((key, "M" * 28) for key in keys)
        self.put_raw(self.map_file(), pm.serialize_map({"schema": 1, "cards": cards}).encode("ascii"))
        code, out, err = self.status()
        self.assertEqual((code, err, "Mapa: 1000 tareas" in out), (0, "", True), out)
        cards["c1001"] = "M" * 28
        with self.assertRaises(pm.MapError):
            pm.serialize_map({"schema": 1, "cards": cards})
        text = '{"schema": 1, "cards": {%s}}' % ", ".join('"%s": "%s"' % (key, "M" * 28) for key in sorted(cards))
        self.assertLess(len(text), pm.MAP_MAX_CHARS)
        self.put_raw(self.map_file(), text.encode("ascii"))
        code, out, err = self.status()
        self.assertEqual(code, 1)
        self.assertNotIn("Huella de la lectura", out)

    def test_a_directory_or_a_hard_link_in_place_of_the_files_is_refused(self):
        self.ready()
        for path in (self.planner_path(), self.map_file()):
            with self.subTest(path=os.path.basename(path)):
                if os.path.exists(path):
                    os.remove(path)
                os.makedirs(path)
                code, out, err = self.status()
                self.assertEqual(code, 1, (out, err))
                self.assertNotIn("Huella de la lectura", out)
                os.rmdir(path)
        self.put_planner()
        self.put_map()
        copy = os.path.join(self.tmp, "second-name.json")
        os.link(self.map_file(), copy)
        code, out, err = self.status()
        self.assertEqual(code, 1, (out, err))
        os.remove(copy)
        copy = os.path.join(self.tmp, "second-planner.json")
        os.link(self.planner_path(), copy)
        code, out, err = self.status()
        self.assertEqual(code, 1, (out, err))

    @unittest.skipUnless(os.name == "nt", "las junctions son de Windows")
    def test_a_junction_in_the_area_or_in_place_of_a_file_is_refused(self):
        import _winapi
        self.ready()
        self.put_map()
        real = os.path.join(self.tmp, "real-product")
        os.rename(self.area, real)
        _winapi.CreateJunction(real, self.area)
        code, out, err = self.status()
        self.assertEqual(code, 1, (out, err))
        self.assertNotIn("Huella de la lectura", out)
        before = tc.tree_hash(real)
        code, out, err = self.run_inprocess(["planner", "init", tcmd.PLAN, "C" * 28])
        self.assertEqual(code, 1)
        self.assertEqual(tc.tree_hash(real), before)
        os.rmdir(self.area)
        os.rename(real, self.area)
        # el archivo del mapa sustituido por una junction a una carpeta
        os.remove(self.map_file())
        target = os.path.join(self.tmp, "elsewhere")
        os.makedirs(target)
        _winapi.CreateJunction(target, self.map_file())
        code, out, err = self.status()
        self.assertEqual(code, 1, (out, err))
        os.rmdir(self.map_file())

    def write_with_map_changed_before_the_write(self, mutate_etag=False):
        """Lee, canjea la sesion (aqui otro proceso cambia el mapa) y escribe: devuelve (codigo, salida, error, bytes del mapa)."""
        found = self.prepare_for_write()
        other = self.good_map(c03="M" * 28)
        real_refresh = self.real_refresh()

        def refresh(config, cache, **extra):
            self.put_raw(self.map_file(), other.encode("ascii"))
            return real_refresh(config, cache, **extra)
        patches = [mock.patch.object(ms, "refresh", refresh)]
        if mutate_etag:
            original = sl_cli._planner_write

            def fresh_etag(root, rel, content, etag):
                got = sl_cli.sl_product.read_area_file(root, rel)
                return original(root, rel, content, sl_cli.sl_product.ETAG_ABSENT if got is None else got.etag)
            patches.append(mock.patch.object(sl_cli, "_planner_write", fresh_etag))
        code, out, err = self.go("write", "c02", "--confirm", found["c02"][1], patches=patches)
        with open(self.map_file(), "rb") as f:
            return code, out, err, f.read(), other

    def prepare_for_write(self):
        self.ready()
        self.put_map()
        code, out, err = self.read()
        self.assertEqual(code, 0, err)
        return self.writes_of(out)

    def test_a_map_replaced_between_the_read_and_the_write_is_never_overwritten(self):
        code, out, err, on_disk, other = self.write_with_map_changed_before_the_write()
        self.assertEqual(code, 1, (out, err))
        self.assertEqual(on_disk.decode("ascii"), other)                     # lo que dejo el otro proceso
        self.assertNotIn("Guardado:", out)
        self.assertEqual(self.fake.count("POST"), 1)                         # la tarea si se creo: la siguiente lectura la empareja
        self.assertEqual(self.fake.count("PATCH"), 0)                        # y no se hicieron los detalles
        self.assertTrue(err.strip())

    def test_a_mutant_that_ignores_the_etag_of_the_map_is_caught(self):
        code, out, err, on_disk, other = self.write_with_map_changed_before_the_write(mutate_etag=True)
        self.assertNotEqual(on_disk.decode("ascii"), other)                  # el mutante pisa lo que el codigo real conserva

    def test_a_map_deleted_between_the_read_and_the_write_is_not_recreated(self):
        found = self.prepare_for_write()
        real = self.real_refresh()

        def refresh(config, cache, **extra):
            os.remove(self.map_file())
            return real(config, cache, **extra)
        code, out, err = self.go("write", "c02", "--confirm", found["c02"][1], patches=[mock.patch.object(ms, "refresh", refresh)])
        self.assertEqual(code, 1, (out, err))
        self.assertFalse(os.path.exists(self.map_file()))
        self.assertNotIn("Guardado:", out)

    def test_planner_json_replaced_between_the_two_steps_of_init_is_not_overwritten(self):
        self.fixture()
        code, out, err = self.run_inprocess(["planner", "init", tcmd.PLAN, tcmd.BUCKET])
        token = tcmd.INIT_RE.search(out).group(1)
        self.put_planner(plan="Z" * 28)
        before = self.raw(self.planner_path())
        code, out, err = self.run_inprocess(["planner", "init", tcmd.PLAN, tcmd.BUCKET, "--confirm", token])
        self.assertEqual(code, 1)
        self.assertEqual(self.raw(self.planner_path()), before)


# ---------------------------------------------------------------------------------------------------------------------
# Argumentos del lanzador

class LauncherEdges(unittest.TestCase):
    P = "Pq" * 14
    B = "B" * 27 + "-"
    T = "0123456789ab"

    def accepted(self, *args):
        return L.args_valid(list(args))

    def test_ids_with_lookalikes_controls_and_bad_edges_are_refused_in_both_positions(self):
        bad = ("\u0420" + "q" * 27, "P" * 27 + "\u0430", "\uff30" * 28, "P" * 27 + "\n", "P" * 27 + "\r", "P" * 27 + "\x00",
               "\x00" + "P" * 27, "P" * 27 + " ", " " + "P" * 27, "P" * 27 + "\t", "P" * 14 + "\u200b" + "P" * 13,
               "P" * 14 + "\u0301" + "P" * 13, "P" * 27 + "\u00e9", "--" + "P" * 26, "-" * 28, "P" * 28 + "\n",
               "P" * 26 + "..", "\U0001f600" * 14, "P" * 28 + "\x00", b"P" * 28, None, 5, ["P" * 28])
        for ident in bad:
            self.assertFalse(self.accepted("planner", "init", ident, self.B), ident)
            self.assertFalse(self.accepted("planner", "init", self.P, ident), ident)
            self.assertFalse(self.accepted("planner", "init", ident, ident), ident)

    def test_the_valid_28_character_ids_including_the_dash_and_underscore(self):
        for ident in ("A" * 28, "a" * 28, "0" * 28, "_" * 28, "A_" * 14, "a" * 27 + "-", "a-" * 13 + "bc", "9" + "_-" * 13 + "z"):
            self.assertTrue(self.accepted("planner", "init", ident, ident), ident)

    def test_an_id_with_a_leading_dash_is_valid_but_a_leading_double_dash_is_not(self):
        """Evidencia real (Graph): un bucket empezaba por `-`. Un `--` inicial se lee como opcion y se rechaza."""
        lead = "-" + "a" * 27
        self.assertTrue(self.accepted("planner", "init", lead, self.B))
        self.assertTrue(self.accepted("planner", "init", self.P, lead))
        self.assertTrue(self.accepted("planner", "init", lead, lead, "--confirm", self.T))
        for ident in ("--" + "a" * 26, "-" * 28, "-", "-" + "a" * 26, "-" + "a" * 28, "-" + "a" * 26 + ".", "-" + "a" * 26 + " "):
            self.assertFalse(self.accepted("planner", "init", ident, self.B), ident)
            self.assertFalse(self.accepted("planner", "init", self.P, ident), ident)
        # el alfabeto de ids no se amplia fuera de las dos posiciones de `planner init`
        for args in (("planner", "write", lead, "--confirm", self.T), ("planner", lead), ("planner", "login", lead),
                     ("planner", "init", self.P, self.B, lead), ("level", lead), ("alias", lead), ("plans", lead),
                     ("board", "init", lead), ("release", "remote", lead)):
            self.assertFalse(self.accepted(*args), args)
        # mutante: volver a rechazar `-` inicial rompe lo anterior
        with mock.patch.object(L, "_PLANNER_ID_RE", re.compile(r"[A-Za-z0-9_][A-Za-z0-9_-]{27}\Z")):
            self.assertFalse(self.accepted("planner", "init", lead, self.B))

    def test_the_launcher_id_regex_is_tied_to_the_map_definition(self):
        """Una sola definicion de id valido: el lanzador y `sl_plannermap.valid_planner_id` coinciden (salvo `--` inicial, que el
        lanzador rechaza antes por ser una opcion)."""
        for ident in ("A" * 28, "-" + "a" * 27, "a" * 27 + "-", "_" * 28, "-" * 28, "a" * 27, "a" * 29, "a" * 27 + ".", "", "a" * 27 + "\n"):
            self.assertEqual(L._PLANNER_ID_RE.match(ident) is not None, pm.valid_planner_id(ident), ident)
        self.assertEqual(L._PLANNER_ID_RE.pattern, r"[A-Za-z0-9_-]{28}\Z")

    def test_the_real_cli_parser_never_reads_an_id_with_a_leading_dash_as_an_option(self):
        """El argv REAL del hijo (build_argv) pasa por el parser REAL de sl_cli: ninguna posicion se lee como opcion."""
        lead = "-" + "a" * 27
        tok = self.T
        cases = (
            (["planner", "init", lead, self.B], (lead, self.B, None)),
            (["planner", "init", self.P, lead], (self.P, lead, None)),
            (["planner", "init", lead, lead, "--confirm", tok], (lead, lead, tok)),
            (["planner", "init", self.P, self.B, "--confirm", tok], (self.P, self.B, tok)),
        )
        for args, (first, second, confirm) in cases:
            with self.subTest(args=args):
                self.assertTrue(L.args_valid(list(args)))
                argv = L.build_argv("python", "sl_cli.py", "C:\\claude", "C:\\proj", list(args))
                self.assertEqual(argv[4:9], ["--target", "C:\\claude", "--cwd", "C:\\proj", "planner"])
                self.assertEqual(argv.count("--"), 1)
                self.assertEqual(argv[-4:-2], ["init", "--"])
                # ninguna opcion entre `init` y los ids: todas antes de `init`
                self.assertEqual(argv[argv.index("init"):], ["init", "--", first, second])
                ns = sl_cli.build_parser().parse_args(argv[4:])
                self.assertEqual((ns.command, ns.mode, ns.first, ns.second, ns.confirm), ("planner", "init", first, second, confirm))
                self.assertFalse(ns.show_paths)
                self.assertEqual(ns.target, "C:\\claude")
                self.assertEqual(ns.cwd, "C:\\proj")

    def test_a_mutant_without_the_terminator_makes_the_dash_id_an_option(self):
        lead = "-" + "a" * 27
        with mock.patch.object(L, "_child_args", lambda args: list(args)):
            argv = L.build_argv("python", "sl_cli.py", "C:\\claude", "C:\\proj", ["planner", "init", lead, self.B])
        self.assertNotIn("--", argv)
        with self.assertRaises(SystemExit):
            with mock.patch.object(sys, "stderr", types.SimpleNamespace(write=lambda text: None, flush=lambda: None)):
                sl_cli.build_parser().parse_args(argv[4:])

    def test_the_terminator_does_not_open_a_way_to_pass_user_options(self):
        """`--target`, `--cwd` y cualquier opcion en la forma de `init` siguen rechazados por el lanzador, con o sin ids validos."""
        lead = "-" + "a" * 27
        for args in (("planner", "init", lead, self.B, "--target", "x"), ("planner", "init", lead, self.B, "--cwd", "x"),
                     ("planner", "init", "--target", lead, self.B), ("planner", "init", "--", lead, self.B),
                     ("planner", "init", lead, "--", self.B), ("planner", "init", lead, self.B, "--"),
                     ("planner", "init", "--confirm", self.T, lead, self.B)):
            self.assertFalse(self.accepted(*args), args)
        # las opciones del usuario van antes de `init`; tras `init` solo el terminador y los ids
        argv = L.build_argv("python", "sl_cli.py", "C:\\claude", "C:\\proj", ["planner", "init", lead, self.B, "--confirm", self.T, "--show-paths"])
        self.assertEqual(argv[8:], ["planner", "--confirm", self.T, "--show-paths", "init", "--", lead, self.B])
        # otras formas no cambian
        self.assertEqual(L.build_argv("python", "s", "c", "d", ["planner", "write", "c07", "--confirm", self.T])[8:],
                         ["planner", "write", "c07", "--confirm", self.T])

    def test_a_mutant_without_the_end_anchor_accepts_a_trailing_newline(self):
        self.assertFalse(self.accepted("planner", "init", self.P + "\n", self.B))
        with mock.patch.object(L, "_PLANNER_ID_RE", re.compile(r"[A-Za-z0-9_-]{28}")):
            self.assertTrue(self.accepted("planner", "init", self.P + "\n", self.B))      # lo que `\Z` impide

    def test_confirm_forms(self):
        self.assertTrue(self.accepted("planner", "init", self.P, self.B, "--confirm", self.T))
        for args in (("planner", "init", self.P, self.B, "--CONFIRM", self.T), ("planner", "init", self.P, self.B, "--confirm=" + self.T),
                     ("planner", "init", self.P, self.B, "--confirm", self.T.upper()),
                     ("planner", "init", self.P, self.B, "--confirm", self.T + "0"), ("planner", "init", self.P, self.B, "--confirm", self.T[:-1]),
                     ("planner", "init", self.P, self.B, "--confirm", self.T, "--confirm", self.T),
                     ("planner", "init", self.P, self.B, "--confirm", self.T, "--confirm"),
                     ("planner", "init", self.P, self.B, "--confirm", self.T + "\n"),
                     ("planner", "init", self.P, self.B, "--confirm", " " + self.T[:-1]),
                     ("planner", "init", self.P, self.B, "--confirm", self.T[:-1] + "\u0661"),
                     ("planner", "read", "--confirm", self.T, "--confirm", self.T), ("planner", "read", "--confirm", self.T + "\n"),
                     ("planner", "write", "c07", "--confirm", self.T.upper()), ("planner", "write", "c07", "--confirm=" + self.T)):
            self.assertFalse(self.accepted(*args), args)

    def test_a_confirm_in_the_id_positions_is_not_an_id(self):
        # `--confirm` ocupa la posicion de un id: el lanzador no lo toma por id y la gramatica general lo exige completo
        self.assertFalse(self.accepted("planner", "init", "--confirm", self.T, self.B))
        self.assertFalse(self.accepted("planner", "init", self.P, "--confirm", self.T, self.B))

    def test_forms_without_ids_or_for_other_modes_pass_the_launcher_and_are_refused_by_the_cli(self):
        """El lanzador valida el ALFABETO, no la gramatica de `planner`: `init` sin ids y las formas de otros modos con un valor de mas pasan y `sl_cli` las rechaza con exit 2 sin leer nada (un id solo o un valor de mas en `init` ya los rechaza el lanzador)."""
        passing = (("planner", "init"), ("planner", "init", "--show-paths"), ("planner", "init", "--confirm", self.T),
                   ("planner", "read", "q" * 28, "--confirm", self.T), ("planner", "login", "q" * 28),
                   ("planner", "logout", "q" * 28), ("planner", "write", "q" * 28, "--confirm", self.T))
        for args in passing:
            with self.subTest(args=args):
                self.assertTrue(self.accepted(*args))

    def test_init_needs_the_exact_form_ids_first_options_after(self):
        """H2: `planner init ID ID [--show-paths] [--confirm H]`; un solo id, valores de mas u opciones antes de los ids se rechazan."""
        P, B, T = self.P, self.B, self.T
        for args in (("planner", "init", P), ("planner", "init", P, B, "x" * 28), ("planner", "init", P, "--confirm", T),
                     ("planner", "init", "--show-paths", B), ("planner", "init", "--show-paths", P, B),
                     ("planner", "init", "--confirm", T, P, B), ("planner", "init", P, B, "q" * 28, "--confirm", T),
                     ("planner", "init", P, B, "--show-paths", "x"), ("planner", "init", P, B, "-"),
                     ("planner", "init", "--" + "a" * 26, B), ("planner", "init", P, "--" + "a" * 26)):
            with self.subTest(args=args):
                self.assertFalse(self.accepted(*args), args)
        for args in (("planner", "init", P, B), ("planner", "init", P, B, "--show-paths"), ("planner", "init", P, B, "--confirm", T)):
            with self.subTest(args=args):
                self.assertTrue(self.accepted(*args), args)

    def child_layout_problem(self, child_args_fn, args, lead):
        """Devuelve None si tras `init` solo van `--` y los dos ids y las opciones quedan antes; si no, el motivo."""
        child = child_args_fn(list(args))
        i = child.index("init")
        if child[i:] != ["init", "--", lead, self.B]:
            return "tras init hay algo distinto de -- y los ids"
        if sorted(child[1:i]) != sorted(a for a in args[4:]):
            return "las opciones no quedaron antes de init"
        return None

    def test_no_option_sits_between_init_and_the_ids(self):
        """H5(1): en el argv del hijo, tras `init` solo van `--` y los dos ids; todas las opciones quedan antes de `init`."""
        lead = "-" + "a" * 27
        for tail in ([], ["--show-paths"], ["--confirm", self.T]):
            args = ["planner", "init", lead, self.B] + tail
            with self.subTest(tail=tail):
                self.assertTrue(L.args_valid(list(args)))
                self.assertIsNone(self.child_layout_problem(L._child_args, args, lead))

    def test_the_real_argv_parses_with_python_311(self):
        """H5(6): en 3.11 los posicionales opcionales consumian los ids al llegar a `--confirm`; la forma nueva funciona."""
        if sys.platform != "win32" or shutil.which("py") is None:
            self.skipTest("sin Python 3.11 (py -3.11)")
        try:
            probe = subprocess.run(["py", "-3.11", "-c", "pass"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=20)
        except (OSError, subprocess.SubprocessError):
            self.skipTest("sin Python 3.11 (py -3.11)")
        if probe.returncode != 0:
            self.skipTest("sin Python 3.11 (py -3.11)")
        code = ("import sys,importlib.util;sys.path.insert(0,sys.argv[1]);import sl_cli;"
                "s=importlib.util.spec_from_file_location('l',sys.argv[2]);L=importlib.util.module_from_spec(s);s.loader.exec_module(L);"
                "a=['planner','init',sys.argv[3],sys.argv[4],'--confirm',sys.argv[5]];assert L.args_valid(a);"
                "n=sl_cli.build_parser().parse_args(L.build_argv('p','s','C:\\\\c','C:\\\\p',a)[4:]);"
                "print(n.mode,n.first,n.second,n.confirm,n.show_paths)")
        lead = "-" + "a" * 27
        proc = subprocess.run(["py", "-3.11", "-I", "-B", "-c", code, os.path.join(ROOT, "tools"), os.path.join(ROOT, "synclayer", "launcher.py"),
                               lead, self.B, self.T], stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)
        self.assertEqual(proc.returncode, 0, proc.stderr.decode("utf-8", "replace"))
        self.assertEqual(proc.stdout.decode().split(), ["init", lead, self.B, self.T, "False"])

    def test_a_mutant_with_the_old_layout_is_caught(self):
        """Mutante EJECUTADO: con las opciones tras `init` (forma vieja) la comprobacion de posicion falla."""
        lead = "-" + "a" * 27
        for tail in (["--show-paths"], ["--confirm", self.T]):
            args = ["planner", "init", lead, self.B] + tail
            old = lambda a, tail=tail: a[:2] + ["--"] + a[2:4] + tail
            with self.subTest(tail=tail):
                self.assertIsNotNone(self.child_layout_problem(old, args, lead))
        # control: el mutante que no cambia nada de la forma nueva pasa
        args = ["planner", "init", lead, self.B, "--show-paths"]
        self.assertIsNone(self.child_layout_problem(lambda a: ["planner", "--show-paths", "init", "--", lead, self.B], args, lead))

    def test_a_dash_dash_id_cannot_move_an_option_behind_the_terminator(self):
        """H2: la eleccion es por posicion; ni un id con `--` inicial ni un valor de mas llegan a `_child_args` por `args_valid`."""
        lead = "-" + "a" * 27
        for args in (("planner", "init", "--" + "a" * 26, self.B, "--confirm", self.T),
                     ("planner", "init", lead, self.B, self.P, "--confirm", self.T),
                     ("planner", "init", "--confirm", self.T, lead, self.B)):
            self.assertFalse(self.accepted(*args), args)


class LauncherEdgesAgainstTheCli(tcmd.CBase):
    def test_the_forms_the_launcher_lets_through_are_exit_2_and_touch_nothing(self):
        self.fixture()
        before = tc.tree_hash(self.proj)
        for args in (["init"], ["init", tcmd.PLAN], ["init", tcmd.PLAN, tcmd.BUCKET, "x" * 28],
                     ["init", tcmd.PLAN, "--confirm", "0" * 12], ["init", "--show-paths", tcmd.BUCKET],
                     ["read", "q" * 28, "--confirm", "0" * 12], ["login", "q" * 28], ["logout", "q" * 28],
                     ["write", "q" * 28, "--confirm", "0" * 12], ["write", "c07", "--confirm"], ["read"],
                     ["init", tcmd.PLAN + "\n", tcmd.BUCKET]):
            with self.subTest(args=args):
                code, out, err = self.pl(*args)
                self.assertEqual(code, 2, (out, err))
                self.assertEqual(out, "")
        self.assertEqual(tc.tree_hash(self.proj), before)


if __name__ == "__main__":
    unittest.main()
