"""Pruebas de la API de la UI local (Fase 7, T6 y T7): casos 31 a 36 del plan docs/plans/2026-11-30-fase7-ui-local.md
(secciones 3.4 a 3.7): configuracion (31 a 33 y 36), ensayo (34) y reporte (35), mas el candado de trabajos.

El servidor se levanta en 127.0.0.1, puerto 0, dentro de un hilo y se cierra siempre. El destino es siempre una
carpeta temporal y HOME, USERPROFILE, HOMEDRIVE y HOMEPATH tambien: nunca se toca el ~/.claude real ni se crea nada
en el repositorio. Varias clases lanzan PROCESOS REALES: el caso 33 (InstallerAccepts) y RealDryRunEndToEnd lanzan
install.ps1 (copiado a un origen temporal) con -DryRun y se saltan sin powershell.exe; RealReportEndToEnd y
JobLocks.test_a_hung_worker_leaves_no_orphan_process lanzan python (el reporte de uso y un hijo que duerme). Solo
RealDryRunEndToEnd y RealReportEndToEnd usan un plazo de cliente HTTP mayor (CLIENT_TIMEOUT). Solo biblioteca estandar.
"""

import ast
import hashlib
import inspect
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import names as nm  # noqa: E402
import plans_ref as pr  # noqa: E402
import test_ui_jobs as tuj  # noqa: E402
import test_ui_server as tus  # noqa: E402
import ui_config as uc  # noqa: E402
import ui_jobs as uj  # noqa: E402
import ui_server as us  # noqa: E402
import usage_synth as usyn  # noqa: E402

SERVER_FILE = os.path.join(ROOT, "tools", "ui_server.py")
INSTALL = os.path.join(ROOT, "install.ps1")
POWERSHELL = shutil.which("powershell")
NO_POWERSHELL = "no hay powershell.exe en el PATH: pruebas reales de install.ps1 omitidas"
CONFIG = "synclayer-config.json"

STATE_KEYS = {"ok", "target", "roles", "defaults", "panels"}
CONFIG_KEYS = {"ok", "status", "data", "reason", "problems", "etag"}
PANEL_KEYS = ("dryrun", "report_global", "report_project")
# Claves que una ruta jamas debe aceptar: son rutas de disco (plan 3.5).
PATH_KEYS = ("target", "path", "claude_dir", "project_dir", "backup_dir", "dir", "file")
ALIAS_DEV = "mi-dev"
ALIAS_REV = "mi-rev"
# La tabla se recorre en el orden del manifiesto: el duplicado se marca en el segundo rol que aparece.
_ORDER = uc.read_manifest()[0]
LATER_OF_DEV_REV = max((nm.DEVELOPER, nm.REVIEWER), key=_ORDER.index)


def jload(data):
    return json.loads(data.decode("ascii"))


def sha(data):
    return hashlib.sha256(data).hexdigest()


# ----------------------------------------------------------------- analisis estatico (ast)


def _functions(tree):
    return dict((n.name, n) for n in tree.body if isinstance(n, ast.FunctionDef))


def _reachable(tree, start="_default_handlers"):
    """Funciones de nivel de modulo alcanzables desde `start` por cualquier referencia a su nombre."""
    funcs = _functions(tree)
    seen, todo = set(), [start]
    while todo:
        name = todo.pop()
        if name in seen or name not in funcs:
            continue
        seen.add(name)
        for sub in ast.walk(funcs[name]):
            if isinstance(sub, ast.Name) and sub.id in funcs:
                todo.append(sub.id)
    return [funcs[n] for n in sorted(seen)]


def exception_text_problems(source):
    """Fugas de texto de excepcion posibles en las funciones alcanzables desde _default_handlers: raise, formatos
    (%, f-string, .format, str/repr/format/ascii) y cualquier uso de la excepcion capturada que no sea `.reason`."""
    tree = ast.parse(source)
    found = []
    for func in _reachable(tree):
        parents = {}
        for node in ast.walk(func):
            for child in ast.iter_child_nodes(node):
                parents[child] = node
        names = set(n.name for n in ast.walk(func) if isinstance(n, ast.ExceptHandler) and n.name)
        for sub in ast.walk(func):
            where = "%s:%d" % (func.name, getattr(sub, "lineno", 0))
            if isinstance(sub, ast.Raise):
                found.append(where + " raise")
            elif isinstance(sub, ast.JoinedStr):
                found.append(where + " f-string")
            elif isinstance(sub, ast.BinOp) and isinstance(sub.op, ast.Mod):
                found.append(where + " %")
            elif isinstance(sub, ast.Call):
                fn = sub.func
                if isinstance(fn, ast.Name) and fn.id in ("str", "repr", "format", "ascii", "print"):
                    found.append(where + " " + fn.id)
                if isinstance(fn, ast.Attribute) and fn.attr in ("format", "format_map"):
                    found.append(where + " ." + fn.attr)
            elif isinstance(sub, ast.Name) and sub.id in names and isinstance(sub.ctx, ast.Load):
                parent = parents.get(sub)
                if not (isinstance(parent, ast.Attribute) and parent.attr == "reason"):
                    found.append(where + " uso de la excepcion " + sub.id)
    return found


_ATTR_FUNCS = ("getattr", "setattr", "delattr", "vars")


def target_problems(source, path_keys):
    """Violaciones de la regla "el destino sale solo de server.config.target": asignaciones a cualquier `*.target`
    fuera de ServerConfig.__init__, claves de ruta del cuerpo (Subscript o get/pop/setdefault, con cualquier tipo de
    comillas), getattr/setattr/delattr/vars sobre ui_config o dentro de las funciones alcanzables, y subindices del
    cuerpo con clave no constante (salvo _config_data, que se comprueba aparte)."""
    tree = ast.parse(source)
    found = []
    allowed = set()
    for cls in tree.body:
        if isinstance(cls, ast.ClassDef) and cls.name == "ServerConfig":
            for fn in cls.body:
                if isinstance(fn, ast.FunctionDef) and fn.name == "__init__":
                    allowed = set(ast.walk(fn))
    for node in ast.walk(tree):
        where = "L%d" % getattr(node, "lineno", 0)
        targets = []
        if isinstance(node, ast.Assign):
            targets = node.targets
        elif isinstance(node, (ast.AugAssign, ast.AnnAssign)):
            targets = [node.target]
        for t in targets:
            for leaf in ast.walk(t):
                if isinstance(leaf, ast.Attribute) and leaf.attr == "target" and node not in allowed:
                    found.append(where + " asignacion a .target")
        if isinstance(node, ast.Call):
            fn = node.func
            if isinstance(fn, ast.Name) and fn.id in _ATTR_FUNCS and node.args \
                    and isinstance(node.args[0], ast.Name) and node.args[0].id == "ui_config":
                found.append(where + " " + fn.id + " sobre ui_config")
            if isinstance(fn, ast.Attribute) and isinstance(fn.value, ast.Name) and fn.value.id == "body" \
                    and fn.attr in ("get", "pop", "setdefault") and node.args:
                key = node.args[0]
                if not isinstance(key, ast.Constant) or key.value in path_keys:
                    found.append(where + " clave de ruta o dinamica en body." + fn.attr)
        if isinstance(node, ast.Subscript) and isinstance(node.value, ast.Name) and node.value.id == "body":
            key = node.slice
            if isinstance(key, ast.Constant) and key.value in path_keys:
                found.append(where + " clave de ruta en el cuerpo")
    for func in _reachable(tree):
        for sub in ast.walk(func):
            where = "%s:%d" % (func.name, getattr(sub, "lineno", 0))
            if isinstance(sub, ast.Call) and isinstance(sub.func, ast.Name) and sub.func.id in _ATTR_FUNCS:
                found.append(where + " " + sub.func.id)
            if isinstance(sub, ast.Subscript) and isinstance(sub.value, ast.Name) and sub.value.id == "body" \
                    and not isinstance(sub.slice, ast.Constant) and func.name != "_config_data":
                found.append(where + " clave dinamica en el cuerpo")
    return found


class ApiCase(tus.ServerCase):
    """Servidor con destino temporal; HOME y USERPROFILE temporales."""

    def setUp(self):
        home = tempfile.mkdtemp(prefix="synclayer-test-ui-home-")
        self.addCleanup(shutil.rmtree, home, True)
        drive, tail = os.path.splitdrive(home)
        env = mock.patch.dict(os.environ, {"HOME": home, "USERPROFILE": home, "HOMEDRIVE": drive,
                                           "HOMEPATH": tail or home})
        env.start()
        self.addCleanup(env.stop)
        self.home = home

    def start_api(self, runner=None, target="auto", **cfg):
        if target == "auto":
            target = tempfile.mkdtemp(prefix="synclayer-test-ui-")
            self.addCleanup(shutil.rmtree, target, True)
        self.target = target
        server = us.make_server(us.ServerConfig(target=target, **cfg), runner=runner)
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
        thread.start()
        quiet = mock.patch.object(sys, "stderr", io.StringIO())
        quiet.start()
        self.addCleanup(quiet.stop)

        def stop():
            server.shutdown()
            server.server_close()
            thread.join(5)

        self.addCleanup(stop)
        self.server = server
        self.port = server.server_address[1]
        self.token = server.token
        self.calls = []
        return server

    def get(self, path):
        status, _, data = self.req("GET", path)
        return status, jload(data), data

    def put(self, path, obj=None, raw=None):
        status, _, data = self.post(path, obj, raw=raw)
        return status, jload(data), data

    def cfg_file(self):
        return os.path.join(self.target, CONFIG)

    def write_file(self, data):
        with open(self.cfg_file(), "wb") as f:
            f.write(data)

    def read_file(self):
        with open(self.cfg_file(), "rb") as f:
            return f.read()

    def assert_only_config(self, present=True):
        self.assertEqual(sorted(os.listdir(self.target)), [CONFIG] if present else [])


# ----------------------------------------------------------------- caso 31: GET /api/state


class State(ApiCase):
    def test_case31_keys_are_closed_and_roles_come_from_the_manifest(self):
        self.start_api()
        status, obj, _ = self.get("/api/state")
        self.assertEqual(status, 200)
        self.assertEqual(set(obj), STATE_KEYS)
        self.assertIs(obj["ok"], True)
        self.assertEqual(obj["roles"], uc.read_manifest()[0])
        self.assertEqual(sorted(obj["roles"]), sorted(nm.ROLES))
        self.assertEqual(obj["defaults"], {"level": 5, "plans_dir": "docs/plans"})
        self.assertEqual(set(obj["target"]), {"kind", "path"})
        self.assertEqual(set(obj["panels"]), set(PANEL_KEYS))

    def test_case31_the_defaults_are_the_constants_of_the_validator(self):
        self.start_api()
        obj = self.get("/api/state")[1]
        self.assertEqual(obj["defaults"], {"level": uc.DEFAULT_LEVEL, "plans_dir": uc.PLANS_DIR_DEFAULT})

    def test_case31_the_target_path_always_comes_out_and_no_token_nor_other_path(self):
        # Decision del propietario (plan 3.5 y 3.8): la ruta del destino sale siempre; --show-paths solo gobierna la
        # consola. Nunca sale el token ni la ruta de --claude-dir o --project-dir.
        claude = os.path.join(self.home, "claude-dir-Zq9")
        project = os.path.join(self.home, "project-dir-Zq9")
        self.start_api(claude_dir=claude, project_dir=project)
        status, obj, data = self.get("/api/state")
        text = data.decode("ascii")
        self.assertEqual(obj["target"]["path"], self.target)
        self.assertNotIn(self.token, text)
        for fragment in (claude, project, "Zq9"):
            self.assertNotIn(fragment, text)
            self.assertNotIn(json.dumps(fragment)[1:-1], text)

    def test_case31_a_reason_that_is_not_text_is_not_passed_on(self):
        # reason es str o None: cualquier otro tipo (dict, lista, ruta como bytes, numero) sale como None.
        leak = {"path": os.path.join(self.home, "leak-Zq9")}
        panels = {"dryrun": {"enabled": False, "reason": leak},
                  "report_global": {"enabled": False, "reason": ["Zq9"]},
                  "report_project": {"enabled": False, "reason": 7}}
        self.start_api(panels=panels)
        got, data = self.get("/api/state")[1:]
        for key in PANEL_KEYS:
            self.assertEqual(got["panels"][key], {"enabled": False, "reason": None}, key)
        self.assertNotIn(b"Zq9", data)

    def test_case31_the_target_kind_is_a_closed_code(self):
        seen = {}
        for kind in us.API_TARGET_KINDS:
            self.start_api(target_kind=kind)
            seen[kind] = self.get("/api/state")[1]["target"]["kind"]
        self.assertEqual(seen, dict((k, k) for k in us.API_TARGET_KINDS))
        self.start_api()
        self.assertIn(self.get("/api/state")[1]["target"]["kind"], us.API_TARGET_KINDS)

    def test_case31_a_kind_outside_the_list_is_rejected_by_the_config(self):
        with self.assertRaises(ValueError):
            us.ServerConfig(target=None, target_kind="otra")
        with self.assertRaises(TypeError):  # show_paths ya no es parametro: la API no lo usa
            us.ServerConfig(target=None, show_paths=True)

    def test_case31_panels_carry_their_reason(self):
        panels = {"dryrun": {"enabled": False, "reason": "no hay powershell"},
                  "report_global": {"enabled": True, "reason": None},
                  "report_project": {"enabled": False, "reason": "falta --project-dir"}}
        self.start_api(panels=panels)
        got = self.get("/api/state")[1]["panels"]
        self.assertEqual(got, panels)

    def test_case31_panels_are_closed_keys_whatever_the_config_carries(self):
        # Un panel con claves de mas (una ruta, un secreto) o un panel de mas no sale: solo enabled y reason.
        leak = os.path.join(self.home, "leak-Zq9")
        panels = {"dryrun": {"enabled": True, "reason": None, "path": leak, "extra": "Zq9"},
                  "report_global": {"enabled": False, "reason": "motivo", "claude_dir": leak},
                  "report_project": {"enabled": False, "reason": None},
                  "otro": {"enabled": True, "reason": None, "path": leak}}
        self.start_api(panels=panels)
        got, data = self.get("/api/state")[1:]
        self.assertEqual(set(got["panels"]), set(PANEL_KEYS))
        for key in PANEL_KEYS:
            self.assertEqual(set(got["panels"][key]), {"enabled", "reason"}, key)
        self.assertEqual(got["panels"]["dryrun"], {"enabled": True, "reason": None})
        self.assertEqual(got["panels"]["report_global"], {"enabled": False, "reason": "motivo"})
        self.assertNotIn(b"Zq9", data)
        self.assertNotIn(b"otro", data)

    def test_case31_panels_without_config_are_all_disabled(self):
        self.start_api()
        got = self.get("/api/state")[1]["panels"]
        for key in PANEL_KEYS:
            self.assertEqual(got[key], {"enabled": False, "reason": None})

    def test_case31_the_manifest_failing_gives_a_fixed_error_without_text(self):
        boom = OSError("SECRETQ7 " + self.home)
        with mock.patch.object(uc, "read_manifest", side_effect=boom):
            self.start_api()
            status, obj, data = self.get("/api/state")
        self.assertEqual(status, 500)
        self.assertEqual(obj, {"ok": False, "error": "config_manifest"})
        self.assertNotIn(b"SECRETQ7", data)
        self.assertNotIn("exception", obj)

    def test_case31_a_manifest_that_failed_at_start_is_retried(self):
        with mock.patch.object(uc, "read_manifest", side_effect=ValueError("x")):
            self.start_api()
            self.assertEqual(self.get("/api/state")[0], 500)
        self.assertEqual(self.get("/api/state")[0], 200)


# ----------------------------------------------------------------- caso 32: configuracion por API


class ConfigRead(ApiCase):
    def test_case32_absent_file(self):
        self.start_api()
        status, obj, _ = self.get("/api/config")
        self.assertEqual(status, 200)
        self.assertEqual(set(obj), CONFIG_KEYS)
        self.assertEqual(obj, {"ok": True, "status": "ausente", "data": {}, "reason": None, "problems": [],
                               "etag": uc.ETAG_ABSENT})

    def test_case32_valid_file(self):
        self.start_api()
        data = {"level": 3, "aliases": {nm.DEVELOPER: ALIAS_DEV}, "plans_dir": "docs/mis-planes"}
        raw = uc.serialize_config(data)
        self.write_file(raw)
        status, obj, _ = self.get("/api/config")
        self.assertEqual(status, 200)
        self.assertEqual(obj, {"ok": True, "status": "valido", "data": data, "reason": None, "problems": [],
                               "etag": sha(raw)})

    def test_case32_invalid_files_give_a_fixed_reason_and_never_their_content(self):
        self.start_api()
        cases = {
            "bad_json": b'{"level": SECRETQ7}',
            "empty": b"   \n",
            "duplicate_key": b'{"level": 3, "level": 4, "x": "SECRETQ7"}',
            "type_marker": b'{"plans_dir": "SECRETQ7__type"}',
            "not_utf8": b'{"plans_dir": "SECRETQ7\xff"}',
            "not_object": b'["SECRETQ7"]',
            "too_large": b'{"plans_dir": "' + b"SECRETQ7" * 9000 + b'"}',
            "invalid_config": b'{"level": 9, "plans_dir": "SECRETQ7 bad", "aliases": {"SECRETQ7": "x"}}',
        }
        for reason, raw in cases.items():
            with self.subTest(reason=reason):
                self.write_file(raw)
                status, obj, data = self.get("/api/config")
                self.assertEqual(status, 200)
                self.assertEqual(set(obj), CONFIG_KEYS)
                self.assertEqual(obj["status"], "invalido")
                self.assertEqual(obj["reason"], reason)
                self.assertIn(obj["reason"], uc.READ_REASONS)
                self.assertIsNone(obj["data"])
                self.assertNotIn(b"SECRETQ7", data)
                if reason == "invalid_config":
                    self.assertEqual(obj["problems"], [["level", "invalid"], ["aliases", "unknown_role"],
                                                       ["plans_dir", "bad_shape"]])
                else:
                    self.assertEqual(obj["problems"], [])

    def test_case32_a_folder_with_the_name_of_the_file_is_invalid(self):
        self.start_api()
        os.mkdir(self.cfg_file())
        status, obj, _ = self.get("/api/config")
        self.assertEqual(status, 200)
        self.assertEqual((obj["status"], obj["reason"], obj["etag"]), ("invalido", "not_file", uc.ETAG_UNREADABLE))

    def test_case32_the_manifest_failing_gives_a_fixed_error(self):
        with mock.patch.object(uc, "read_manifest", side_effect=OSError("SECRETQ7")):
            self.start_api()
            status, obj, data = self.get("/api/config")
        self.assertEqual(status, 500)
        self.assertEqual(obj, {"ok": False, "error": "config_manifest"})
        self.assertNotIn(b"SECRETQ7", data)


class Validate(ApiCase):
    def setUp(self):
        super().setUp()
        self.start_api()

    def test_case32_valid_bodies_pass_and_nothing_is_written(self):
        good = [{}, {"level": 1}, {"level": 5}, {"plans_dir": "docs/mis-planes"}, {"plans_dir": "docs/plans"},
                {"aliases": {}}, {"aliases": {nm.DEVELOPER: ALIAS_DEV, nm.REVIEWER: ALIAS_REV}},
                {"level": 3, "aliases": {nm.DEVELOPER: ALIAS_DEV}, "plans_dir": "planes"}]
        for body in good:
            with self.subTest(body=body):
                status, obj, _ = self.put("/api/config/validate", body)
                self.assertEqual((status, obj), (200, {"ok": True, "problems": []}))
        self.assert_only_config(False)

    def test_case32_invalid_bodies_give_the_field_and_a_closed_reason(self):
        bad = [
            ({"level": 0}, [["level", "invalid"]]),
            ({"level": 6}, [["level", "invalid"]]),
            ({"level": -1}, [["level", "invalid"]]),
            ({"level": "3"}, [["level", "invalid"]]),
            ({"level": 3.0}, [["level", "invalid"]]),
            ({"level": True}, [["level", "invalid"]]),
            ({"level": None}, [["level", "invalid"]]),
            ({"level": [3]}, [["level", "invalid"]]),
            ({"plans_dir": "Bad Dir"}, [["plans_dir", "bad_shape"]]),
            ({"plans_dir": 7}, [["plans_dir", "not_text"]]),
            ({"plans_dir": "docs/a__type"}, [["plans_dir", "type_marker"]]),
            ({"plans_dir": "docs/con"}, [["plans_dir", "windows_reserved"]]),
            ({"aliases": []}, [["aliases", "not_object"]]),
            ({"aliases": {"nadie": "x-y"}}, [["aliases", "unknown_role"]]),
            ({"aliases": {nm.DEVELOPER: "Mal Alias"}}, [["aliases." + nm.DEVELOPER, "bad_shape"]]),
            ({"aliases": {nm.DEVELOPER: 4}}, [["aliases." + nm.DEVELOPER, "not_text"]]),
            ({"aliases": {nm.DEVELOPER: "true"}}, [["aliases." + nm.DEVELOPER, "yaml_word"]]),
            ({"aliases": {nm.DEVELOPER: "explore"}}, [["aliases." + nm.DEVELOPER, "builtin_agent"]]),
            ({"aliases": {nm.DEVELOPER: nm.REVIEWER}}, [["aliases." + nm.DEVELOPER, "is_role_name"]]),
            ({"aliases": {nm.DEVELOPER: ALIAS_DEV, nm.REVIEWER: ALIAS_DEV}},
             [["aliases." + LATER_OF_DEV_REV, "duplicate_alias"]]),
        ]
        for body, problems in bad:
            with self.subTest(body=body):
                status, obj, _ = self.put("/api/config/validate", body)
                self.assertEqual(status, 400)
                self.assertEqual(obj, {"ok": False, "error": "invalid_config", "problems": problems})
        self.assert_only_config(False)

    def test_case32_raw_numbers_and_surrogates_the_parser_lets_through_are_rejected(self):
        for raw, field in ((b'{"level": 1e999}', "level"), (b'{"level": -1e999}', "level"),
                           (b'{"level": 1E400}', "level"), (b'{"plans_dir": "\\ud800"}', "plans_dir"),
                           (b'{"plans_dir": "docs/\\udfff"}', "plans_dir"),
                           (b'{"aliases": {"\\ud800": "x-y"}}', "aliases"),
                           (b'{"aliases": {"%s": "\\ud800"}}' % nm.DEVELOPER.encode("ascii"),
                            "aliases." + nm.DEVELOPER)):
            with self.subTest(raw=raw):
                status, obj, _ = self.put("/api/config/validate", raw=raw)
                self.assertEqual(status, 400)
                self.assertEqual(obj["error"], "invalid_config")
                self.assertEqual([p[0] for p in obj["problems"]], [field])

    def test_case32_a_huge_integer_and_other_non_json_are_a_400(self):
        for raw in (b'{"level": NaN}', b'{"level": Infinity}', b'{"level": -Infinity}',
                    b'{"level": ' + b"9" * 5000 + b"}", b"[]", b"3", b'{"level": 1, "level": 2}', b"{"):
            with self.subTest(raw=raw[:30]):
                status, obj, _ = self.put("/api/config/validate", raw=raw)
                self.assertEqual((status, obj), (400, {"ok": False, "error": "bad_request"}))

    def test_case32_no_response_repeats_a_hostile_value(self):
        hostile = "Zq9<script>Zq9"
        bodies = [{"level": hostile}, {"plans_dir": hostile}, {"aliases": {nm.DEVELOPER: hostile}},
                  {"aliases": {hostile: "x-y"}}, {"aliases": {nm.DEVELOPER: ALIAS_DEV, hostile: hostile}},
                  {"aliases": hostile}, {"level": [hostile]}, {"plans_dir": {hostile: hostile}}]
        for body in bodies:
            with self.subTest(body=body):
                status, obj, data = self.put("/api/config/validate", body)
                self.assertEqual(status, 400)
                self.assertNotIn(b"Zq9", data)
                for field, reason in obj["problems"]:
                    self.assertIn(reason, uc.ALL_REASONS)
                    self.assertRegex(field, r"^(config|level|plans_dir|aliases(\.[a-z0-9_-]+)?)\Z")

    def test_case32_the_response_fields_use_roles_of_the_manifest_only(self):
        status, obj, _ = self.put("/api/config/validate", {"aliases": {"Zq9": "x-y", nm.DEVELOPER: "Mal Alias"}})
        self.assertEqual(obj["problems"], [["aliases", "unknown_role"], ["aliases." + nm.DEVELOPER, "bad_shape"]])

    def test_case32_validate_uses_the_validator_of_the_module(self):
        # Pasa siempre al validador los roles y las rutas del manifiesto leido (no listas vacias).
        seen = []
        real = uc.validate_config

        def spy(data, roles, paths):
            seen.append((list(roles), list(paths)))
            return real(data, roles, paths)

        with mock.patch.object(uc, "validate_config", spy):
            self.put("/api/config/validate", {"level": 3})
        self.assertTrue(seen)
        for roles, paths in seen:
            self.assertEqual((roles, paths), tuple(uc.read_manifest()))

    def test_case32_validate_rereads_the_manifest_like_save_does(self):
        # validate y save validan contra el mismo manifiesto (el leido ahora), para no divergir si cambia con el
        # servidor en marcha.
        roles, paths = uc.read_manifest()
        extra = "rol-nuevo-zq"
        more = (list(roles) + [extra], list(paths) + ["agents/%s.md" % extra])
        fewer = ([r for r in roles if r != nm.DEVELOPER], list(paths))
        with mock.patch.object(uc, "read_manifest", return_value=more):
            self.assertEqual(self.put("/api/config/validate", {"aliases": {extra: "otro-x"}})[0], 200)
        with mock.patch.object(uc, "read_manifest", return_value=fewer):
            status, obj, _ = self.put("/api/config/validate", {"aliases": {nm.DEVELOPER: ALIAS_DEV}})
        self.assertEqual((status, obj["error"]), (400, "invalid_config"))
        self.assertEqual(obj["problems"], [["aliases", "unknown_role"]])

    def test_case32_the_manifest_failing_gives_a_fixed_error(self):
        # arrancado con un manifiesto bueno; el cache se vacia para simular un fallo al arrancar
        self.server.manifest = None
        with mock.patch.object(uc, "read_manifest", side_effect=ValueError("SECRETQ7")):
            status, obj, data = self.put("/api/config/validate", {})
        self.assertEqual((status, obj), (500, {"ok": False, "error": "config_manifest"}))
        self.assertNotIn(b"SECRETQ7", data)


class Save(ApiCase):
    def setUp(self):
        super().setUp()
        self.start_api()
        self.data = {"level": 3, "aliases": {nm.DEVELOPER: ALIAS_DEV}, "plans_dir": "docs/mis-planes"}

    def save(self, body):
        return self.put("/api/config/save", body)

    def test_case32_load_validate_save_round_trip(self):
        etag = self.get("/api/config")[1]["etag"]
        self.assertEqual(self.put("/api/config/validate", self.data)[0], 200)
        status, obj, _ = self.save(dict(self.data, etag=etag))
        raw = uc.serialize_config(self.data)
        self.assertEqual((status, obj), (200, {"ok": True, "etag": sha(raw)}))
        self.assertEqual(self.read_file(), raw)
        self.assert_only_config()
        again = self.get("/api/config")[1]
        self.assertEqual((again["status"], again["data"], again["etag"]), ("valido", self.data, sha(raw)))

    def test_case32_each_save_needs_the_etag_of_the_previous_one(self):
        etag = self.save(dict(self.data, etag=uc.ETAG_ABSENT))[1]["etag"]
        status, obj, _ = self.save({"level": 4, "etag": etag})
        self.assertEqual(status, 200)
        self.assertEqual(self.read_file(), uc.serialize_config({"level": 4}))

    def test_case32_an_old_etag_is_a_409_and_the_file_is_untouched(self):
        self.save(dict(self.data, etag=uc.ETAG_ABSENT))
        before = self.read_file()
        for etag in (uc.ETAG_ABSENT, "0" * 64, "", sha(b"otra cosa")):
            with self.subTest(etag=etag):
                status, obj, _ = self.save({"level": 1, "etag": etag})
                self.assertEqual((status, obj), (409, {"ok": False, "error": "conflict"}))
                self.assertEqual(self.read_file(), before)
        self.assert_only_config()

    def test_case32_a_hand_edit_between_load_and_save_is_not_overwritten(self):
        etag = self.get("/api/config")[1]["etag"]
        self.write_file(b'{"level": 2}\n')
        status, obj, _ = self.save({"level": 4, "etag": etag})
        self.assertEqual((status, obj["error"]), (409, "conflict"))
        self.assertEqual(self.read_file(), b'{"level": 2}\n')

    def test_case32_an_invalid_file_needs_replace_invalid(self):
        self.write_file(b'{"level": SECRETQ7}')
        etag = self.get("/api/config")[1]["etag"]
        for body in ({"level": 4, "etag": etag}, {"level": 4, "etag": etag, "replace_invalid": False}):
            with self.subTest(body=body):
                status, obj, data = self.save(body)
                self.assertEqual((status, obj), (409, {"ok": False, "error": "invalid_file"}))
                self.assertEqual(self.read_file(), b'{"level": SECRETQ7}')
        status, obj, _ = self.save({"level": 4, "etag": etag, "replace_invalid": True})
        self.assertEqual(status, 200)
        self.assertEqual(self.read_file(), uc.serialize_config({"level": 4}))
        self.assert_only_config()

    def test_case32_replace_invalid_does_not_skip_the_etag(self):
        self.write_file(b"{")
        status, obj, _ = self.save({"level": 4, "etag": "0" * 64, "replace_invalid": True})
        self.assertEqual((status, obj["error"]), (409, "conflict"))
        self.assertEqual(self.read_file(), b"{")

    def test_case32_replace_invalid_is_only_an_exact_bool(self):
        self.write_file(b"{")
        etag = self.get("/api/config")[1]["etag"]
        for value in ("true", 1, 0, None, [], {}, "", 1.0):
            with self.subTest(value=value):
                status, obj, _ = self.save({"level": 4, "etag": etag, "replace_invalid": value})
                self.assertEqual((status, obj), (400, {"ok": False, "error": "bad_request"}))
                self.assertEqual(self.read_file(), b"{")

    def test_case32_the_etag_is_required_and_must_be_text(self):
        for body in ({"level": 4}, {"level": 4, "etag": None}, {"level": 4, "etag": 5}, {"level": 4, "etag": []},
                     {"level": 4, "etag": True}, {"level": 4, "etag": {}}):
            with self.subTest(body=body):
                status, obj, _ = self.save(body)
                self.assertEqual((status, obj), (400, {"ok": False, "error": "bad_request"}))
        self.assert_only_config(False)

    def test_case32_a_surrogate_etag_is_a_400(self):
        status, obj, data = self.put("/api/config/save", raw=b'{"level": 4, "etag": "\\ud800"}')
        self.assertEqual((status, obj), (400, {"ok": False, "error": "bad_request"}))
        self.assert_only_config(False)

    def test_case32_invalid_data_is_a_400_with_problems_and_nothing_is_written(self):
        for body, problems in (({"level": True}, [["level", "invalid"]]),
                               ({"plans_dir": "Zq9 bad"}, [["plans_dir", "bad_shape"]]),
                               ({"aliases": {nm.DEVELOPER: "Zq9 bad"}}, [["aliases." + nm.DEVELOPER, "bad_shape"]])):
            with self.subTest(body=body):
                status, obj, data = self.save(dict(body, etag=uc.ETAG_ABSENT))
                self.assertEqual(status, 400)
                self.assertEqual(obj, {"ok": False, "error": "invalid_config", "problems": problems})
                self.assertNotIn(b"Zq9", data)
        status, obj, data = self.put("/api/config/save", raw=b'{"level": 1e999, "etag": "ausente"}')
        self.assertEqual((status, obj["error"]), (400, "invalid_config"))
        self.assert_only_config(False)

    def test_case32_invalid_data_does_not_replace_a_good_file(self):
        etag = self.save(dict(self.data, etag=uc.ETAG_ABSENT))[1]["etag"]
        before = self.read_file()
        status, obj, _ = self.save({"level": 9, "etag": etag})
        self.assertEqual(status, 400)
        self.assertEqual(self.read_file(), before)

    def test_case32_empty_data_saves_an_empty_object(self):
        status, obj, _ = self.save({"etag": uc.ETAG_ABSENT})
        self.assertEqual(status, 200)
        self.assertEqual(self.read_file(), b"{}\n")

    def test_case32_a_structural_problem_is_a_fixed_error_and_changes_nothing(self):
        os.mkdir(self.cfg_file())
        status, obj, _ = self.save({"level": 4, "etag": uc.ETAG_UNREADABLE})
        self.assertEqual((status, obj), (409, {"ok": False, "error": "config_not_file"}))
        self.assertEqual(os.listdir(self.target), [CONFIG])
        self.assertTrue(os.path.isdir(self.cfg_file()))

    def test_case32_a_failed_save_leaves_the_file_and_no_temporary(self):
        etag = self.save(dict(self.data, etag=uc.ETAG_ABSENT))[1]["etag"]
        before = self.read_file()
        with mock.patch.object(uc, "_replace", return_value=False):
            status, obj, _ = self.save({"level": 4, "etag": etag})
        self.assertEqual((status, obj), (500, {"ok": False, "error": "config_replace"}))
        self.assertEqual(self.read_file(), before)
        self.assert_only_config()
        # y un fallo al grabar el temporal tampoco
        with mock.patch.object(uc, "_fill_temporary", side_effect=lambda fd, data: (os.close(fd), False)[1]):
            status, obj, _ = self.save({"level": 4, "etag": etag})
        self.assertEqual((status, obj), (500, {"ok": False, "error": "config_write"}))
        self.assertEqual(self.read_file(), before)
        self.assert_only_config()

    def test_case32_every_config_error_reason_has_a_closed_code_and_no_text(self):
        for reason in uc.ERROR_REASONS:
            with self.subTest(reason=reason):
                err = uc.ConfigConflict() if reason == "conflict" else uc.ConfigError(reason)
                with mock.patch.object(uc, "write_config", side_effect=err):
                    status, obj, data = self.save({"level": 4, "etag": uc.ETAG_ABSENT})
                self.assertIn(status, (400, 409, 500))
                self.assertIn(obj["error"], us.ERROR_CODES)
                self.assertEqual(set(obj), {"ok", "error"})
                self.assertIs(obj["ok"], False)
                self.assertNotIn("exception", obj)
        self.assertEqual(us.CONFIG_ERROR_CODES["conflict"], (409, "conflict"))
        self.assertEqual(us.CONFIG_ERROR_CODES["invalid_file"], (409, "invalid_file"))
        self.assertEqual(set(us.CONFIG_ERROR_CODES), set(uc.ERROR_REASONS))

    def test_case32_an_unexpected_exception_gives_only_the_class_name(self):
        with mock.patch.object(uc, "write_config", side_effect=RuntimeError("SECRETQ7 " + self.target)):
            status, obj, data = self.save({"level": 4, "etag": uc.ETAG_ABSENT})
        self.assertEqual((status, obj), (500, {"ok": False, "error": "internal_error", "exception": "RuntimeError"}))
        self.assertNotIn(b"SECRETQ7", data)

    def test_case32_the_manifest_failing_gives_a_fixed_error_and_writes_nothing(self):
        self.server.manifest = None
        with mock.patch.object(uc, "read_manifest", side_effect=OSError("SECRETQ7")):
            status, obj, data = self.save({"level": 4, "etag": uc.ETAG_ABSENT})
        self.assertEqual((status, obj), (500, {"ok": False, "error": "config_manifest"}))
        self.assertNotIn(b"SECRETQ7", data)
        self.assert_only_config(False)

    def test_case32_a_save_validates_against_the_manifest_read_now_not_the_cached_one(self):
        # El manifiesto cacheado al arrancar puede divergir del que relee write_config: el guardado lo recarga dentro
        # del candado y valida contra el mismo que usara write_config.
        roles, paths = uc.read_manifest()
        extra = "rol-nuevo-zq"
        changed = (list(roles) + [extra], list(paths) + ["agents/%s.md" % extra])
        with mock.patch.object(uc, "read_manifest", return_value=changed):
            status, obj, _ = self.save({"aliases": {extra: "otro-x"}, "etag": uc.ETAG_ABSENT})
        self.assertEqual((status, obj["ok"]), (200, True), obj)
        # a la inversa: un rol que ya no esta en el manifiesto no se acepta aunque estuviera en el cache
        etag = self.get("/api/config")[1]["etag"]
        fewer = ([r for r in roles if r != nm.DEVELOPER], list(paths))
        with mock.patch.object(uc, "read_manifest", return_value=fewer):
            status, obj, _ = self.save({"aliases": {nm.DEVELOPER: ALIAS_DEV}, "etag": etag})
        self.assertEqual((status, obj["error"]), (400, "invalid_config"))
        self.assertEqual(obj["problems"], [["aliases", "unknown_role"]])

    def test_case32_the_save_takes_the_save_lock(self):
        self.assertTrue(self.server.save_lock.acquire(blocking=False))
        results = []
        t = threading.Thread(target=lambda: results.append(self.save({"level": 2, "etag": uc.ETAG_ABSENT})[0]))
        t.start()
        t.join(0.3)
        self.assertTrue(t.is_alive())
        self.assert_only_config(False)
        self.server.save_lock.release()
        t.join(15)
        self.assertEqual(results, [200])

    def test_case32_two_saves_with_the_same_etag_one_wins_and_one_conflicts_20_times(self):
        # Concurrencia real contra el servidor: dos POST simultaneos (barrera) con el mismo etag. Exactamente un 200 y
        # un 409 conflict; el archivo final es el del ganador y no queda ningun temporal. Se repite 20 veces.
        # NO es la guarda del candado: con o sin candado, write_config compara el etag y deja un solo ganador. Esa guarda
        # es test_case32_the_save_takes_the_save_lock.
        for turn in range(20):
            with self.subTest(turn=turn):
                try:
                    self.one_concurrent_turn()
                finally:
                    # Limpieza de la prueba (la UI nunca borra la configuracion): una vuelta fallida no deja el
                    # archivo y las siguientes no fallan en cascada con otro etag.
                    if os.path.exists(self.cfg_file()):
                        os.unlink(self.cfg_file())

    def one_concurrent_turn(self):
        etag = self.get("/api/config")[1]["etag"]
        results = {}
        errors = []
        gate = threading.Barrier(2)

        def run(level):
            try:
                gate.wait(10)
                results[level] = self.save({"level": level, "etag": etag})
            except BaseException as exc:  # el hilo no debe morir en silencio
                errors.append(type(exc).__name__)

        threads = [threading.Thread(target=run, args=(n,)) for n in (1, 2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(30)
        self.assertEqual(errors, [])
        self.assertEqual(sorted(results), [1, 2])
        self.assertEqual(sorted(r[0] for r in results.values()), [200, 409])
        winner = [lvl for lvl, r in results.items() if r[0] == 200][0]
        loser = [lvl for lvl, r in results.items() if r[0] == 409][0]
        self.assertEqual(results[winner][1], {"ok": True, "etag": sha(uc.serialize_config({"level": winner}))})
        self.assertEqual(results[loser][1], {"ok": False, "error": "conflict"})
        self.assertEqual(self.read_file(), uc.serialize_config({"level": winner}))
        self.assert_only_config()


# ----------------------------------------------------------------- caso 36: ninguna ruta acepta rutas de disco


class NoDiskPaths(ApiCase):
    def setUp(self):
        super().setUp()
        self.start_api()

    def test_case36_a_path_key_in_any_body_is_a_400_and_nothing_runs(self):
        other = tempfile.mkdtemp(prefix="synclayer-test-ui-")
        self.addCleanup(shutil.rmtree, other, True)
        seen = []
        with mock.patch.object(uc, "write_config", side_effect=lambda *a, **k: seen.append(a)), \
                mock.patch.object(uc, "read_config", side_effect=lambda *a, **k: seen.append(a)):
            for path in ("/api/config/validate", "/api/config/save", "/api/dryrun", "/api/report"):
                for key in PATH_KEYS:
                    with self.subTest(path=path, key=key):
                        # Sin etag salvo en save: el 400 tiene que salir de la clave de ruta y no de otra clave
                        # desconocida (etag no es clave de validate, dryrun ni report). En save va un etag valido
                        # para que, si la clave de ruta se aceptara, el guardado llegara a escribir.
                        body = {key: other, "etag": uc.ETAG_ABSENT} if path == "/api/config/save" else {key: other}
                        if path == "/api/report":
                            # T7: con kind y lang validos, para que un 400 nazca de la clave de ruta y no de que
                            # falten kind o lang (si la ruta aceptara la clave, el 400 desapareceria).
                            body.update({"kind": "global", "lang": "es"})
                        status, obj, data = self.put(path, body)
                        self.assertEqual((status, obj), (400, {"ok": False, "error": "bad_request"}))
                        self.assertNotIn(os.path.basename(other).encode("ascii"), data)
        self.assertEqual(seen, [])
        self.assertEqual(os.listdir(other), [])
        self.assert_only_config(False)

    def test_case36_nested_path_keys_do_not_become_paths_either(self):
        other = tempfile.mkdtemp(prefix="synclayer-test-ui-")
        self.addCleanup(shutil.rmtree, other, True)
        status, obj, _ = self.put("/api/config/save", {"aliases": {"target": other}, "etag": "ausente"})
        self.assertEqual(status, 400)
        self.assertEqual(obj["problems"], [["aliases", "unknown_role"]])
        self.assertEqual(os.listdir(other), [])
        self.assert_only_config(False)

    def test_case36_every_api_route_uses_the_target_of_the_server_config(self):
        # El destino sale SIEMPRE de server.config (el que dejo check_target al arrancar): lo que lleguen a read_config
        # y a write_config desde cualquier ruta es esa cadena y ninguna otra.
        paths = []
        real_read, real_write = uc.read_config, uc.write_config

        def read(target):
            paths.append(target)
            return real_read(target)

        def write(target, data, etag, replace_invalid=False):
            paths.append(target)
            return real_write(target, data, etag, replace_invalid)

        with mock.patch.object(uc, "read_config", read), mock.patch.object(uc, "write_config", write):
            self.get("/api/state")
            self.get("/api/config")
            self.put("/api/config/validate", {"level": 2})
            self.put("/api/config/save", {"level": 2, "etag": uc.ETAG_ABSENT})
            self.put("/api/config/save", {"level": 3, "etag": "0" * 64})
            self.get("/api/config")
        self.assertGreaterEqual(len(paths), 4)
        for p in paths:
            self.assertIs(p, self.server.config.target)
        self.assertEqual(self.read_file(), uc.serialize_config({"level": 2}))

    def test_case36_another_target_in_the_config_is_the_one_used(self):
        other = tempfile.mkdtemp(prefix="synclayer-test-ui-")
        self.addCleanup(shutil.rmtree, other, True)
        self.server.config.target = other
        self.assertEqual(self.put("/api/config/save", {"level": 2, "etag": uc.ETAG_ABSENT})[0], 200)
        self.assertEqual(os.listdir(other), [CONFIG])
        self.assert_only_config(False)

    def test_case36_static_every_call_to_the_file_functions_uses_the_config_target(self):
        tree = ast.parse(tus.read_text(SERVER_FILE))
        want = ast.dump(ast.parse("server.config.target", mode="eval").body)
        names = ("read_config", "write_config")
        found = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in names:
                found.append((node.func.attr, node))
        by_name = dict((n, [c for a, c in found if a == n]) for n in names)
        self.assertTrue(by_name["read_config"] and by_name["write_config"])
        for fname in ("read_config", "write_config"):
            for call in by_name[fname]:
                self.assertEqual(ast.dump(call.args[0]), want, fname)
        # y las rutas de disco nunca salen del cuerpo (comillas simples o dobles, [] o get): ver
        # test_the_target_never_comes_from_a_body_or_is_reassigned


# ----------------------------------------------------------------- peticiones hostiles contra el servidor real


class Hostile(ApiCase):
    MARK = b"Zq9"

    def setUp(self):
        super().setUp()
        self.start_api()

    def tails(self):
        # Lo que va tras la llave de apertura de un objeto; en /save se le antepone un etag valido, para que un cuerpo
        # que pasara la validacion llegara a escribir.
        m = self.MARK
        dev = nm.DEVELOPER.encode("ascii")
        return [
            ("clave repetida", b'"level": 3, "level": 4, "plans_dir": "' + m + b'"}'),
            ("clave repetida de alias", b'"aliases": {"x": "' + m + b'", "x": "y"}}'),
            ("clave __type escapada", b'"\\u005f_type": "' + m + b'"}'),
            ("__type escapado en un valor", b'"plans_dir": "docs/a\\u005f\\u005ftype' + m + b'"}'),
            ("__type escapado en un alias", b'"aliases": {"' + dev + b'": "a\\u005f\\u005ftype' + m + b'"}}'),
            ("1e999", b'"level": 1e999, "plans_dir": "' + m + b'"}'),
            ("-1e999", b'"level": -1e999}'),
            ("NaN", b'"level": NaN}'),
            ("Infinity", b'"level": Infinity}'),
            ("entero de 5000 digitos", b'"level": ' + b"9" * 5000 + b"}"),
            ("entero negativo de 5000 digitos", b'"level": -' + b"9" * 5000 + b"}"),
            ("sustituto en plans_dir", b'"plans_dir": "\\ud800' + m + b'"}'),
            ("sustituto en clave de alias", b'"aliases": {"\\udfff' + m + b'": "x-y"}}'),
            ("clave desconocida con eco", b'"' + m + b'": 1}'),
            ("UTF-8 invalido", b'"plans_dir": "' + m + b'\xff"}'),
        ]

    def raws(self, route):
        prefix = b'{"etag": "ausente", ' if route == "/api/config/save" else b"{"
        out = [(label, prefix + tail) for label, tail in self.tails()]
        out.append(("lista", b'["' + self.MARK + b'"]'))
        out.append(("anidamiento profundo", b"[" * 20000 + self.MARK + b"]" * 20000))
        return out

    def test_hostile_bodies_on_validate_and_save_are_never_a_200_and_never_echo(self):
        for route in ("/api/config/validate", "/api/config/save"):
            for label, raw in self.raws(route):
                with self.subTest(route=route, body=label):
                    status, obj, data = self.put(route, raw=raw)
                    self.assertEqual(status, 400)
                    self.assertFalse(obj["ok"])
                    self.assertNotIn(self.MARK, data)
                    self.assertNotIn(b"Infinity", data)
                    self.assertNotIn(b"9" * 20, data)
                    self.assertFalse(os.path.exists(self.cfg_file()))
                    self.assert_only_config(False)

    def head(self, route, declared):
        host = "127.0.0.1:%d" % self.port
        return ("POST %s HTTP/1.1\r\nHost: %s\r\nOrigin: http://%s\r\nContent-Type: application/json\r\n"
                "%s: %s\r\nContent-Length: %s\r\nConnection: close\r\n\r\n"
                % (route, host, host, us.TOKEN_HEADER, self.token, declared)).encode("ascii")

    def test_inconsistent_content_length_is_refused_without_a_200(self):
        body = b'{"level": 3, "plans_dir": "' + self.MARK + b'", "etag": "ausente"}'
        for route in ("/api/config/validate", "/api/config/save"):
            for label, declared, sent, close in (("declara de mas", len(body) + 40, body, True),
                                                 ("declara de menos", 9, body, False),
                                                 ("declara cero", 0, body, False),
                                                 ("declara de mas y no envia", 30, b"", True)):
                with self.subTest(route=route, case=label):
                    data = self.raw(self.head(route, declared) + sent, shutdown_write=close)
                    first = data.split(b"\r\n", 1)[0]
                    self.assertRegex(first, br"^HTTP/1\.[01] 4[0-9][0-9] ")
                    self.assertNotIn(self.MARK, data)
                    self.assertNotIn(self.token.encode("ascii"), data)
                    self.assertFalse(os.path.exists(self.cfg_file()))

    def test_a_bad_content_length_header_is_refused(self):
        for value in ("-1", "+5", "5 ", "0x10", "1e3", "abc", "", "99999999999999999999", "65537"):
            for route in ("/api/config/validate", "/api/config/save"):
                with self.subTest(value=value, route=route):
                    data = self.raw(self.head(route, value) + b'{"level": 3, "etag": "ausente"}', shutdown_write=True)
                    first = data.split(b"\r\n", 1)[0]
                    self.assertRegex(first, br"^HTTP/1\.[01] 4[0-9][0-9] ")
                    self.assertFalse(os.path.exists(self.cfg_file()))

    def test_a_valid_body_still_works_after_the_hostile_ones(self):
        # control: un cuerpo bueno si da 200 (las pruebas de arriba no son un 400 por defecto)
        status, obj, _ = self.put("/api/config/save", {"level": 3, "etag": uc.ETAG_ABSENT})
        self.assertEqual((status, obj["ok"]), (200, True))


# ----------------------------------------------------------------- estaticas


class Static(unittest.TestCase):
    def test_serialize_config_has_no_public_parameters_besides_data(self):
        self.assertEqual(list(inspect.signature(uc.serialize_config).parameters), ["data"])

    def test_the_module_is_ascii_without_ignorecase(self):
        with open(SERVER_FILE, "rb") as f:
            text = f.read().decode("ascii")
        self.assertNotIn("re.I", text)
        self.assertNotIn("IGNORECASE", text)

    def test_the_new_error_codes_are_in_the_closed_list(self):
        for code in ("invalid_config", "conflict", "invalid_file", "config_manifest", "config_replace"):
            self.assertIn(code, us.ERROR_CODES)
        for status, code in us.CONFIG_ERROR_CODES.values():
            self.assertIn(code, us.ERROR_CODES)

    def test_no_exception_text_is_ever_put_in_a_response_by_the_config_handlers(self):
        # Recorre TODAS las funciones alcanzables desde _default_handlers (los manejadores, _save, _config_error,
        # _error, run_exclusive...), no solo las que empiezan por _api_. Limites: es un analisis estatico del modulo
        # (no sigue funciones de otros modulos, ni llamadas por getattr, ni valores que lleguen por un atributo del
        # servidor); _dispatch pone type(e).__name__ en el 500 de forma deliberada y queda fuera del alcance.
        self.assertEqual(exception_text_problems(tus.read_text(SERVER_FILE)), [])

    def test_the_exception_text_check_reaches_helpers_and_detects_each_kind_of_leak(self):
        # Control de mutacion del analisis: sobre un modulo sintetico, cada fuga se detecta.
        template = (
            "def _default_handlers():\n    return {'/x': _api_x}\n"
            "def _api_x(server, body):\n    return _helper(body)\n"
            "def _helper(body):\n    try:\n        return 1\n    except ValueError as exc:\n        %s\n")
        self.assertEqual(exception_text_problems(template % "return _config_error(exc.reason)"), [])
        for leak in ("return {'e': str(exc)}", "return {'e': '%s' % exc}", "return {'e': f'{exc}'}",
                     "return {'e': '{}'.format(exc)}", "return {'e': repr(exc)}", "return {'e': exc.args}",
                     "raise", "return {'e': 'x' + str(1)}", "return {'e': 'x %d' % 1}"):
            with self.subTest(leak=leak):
                self.assertTrue(exception_text_problems(template % leak), leak)
        # una funcion que no se alcanza desde los manejadores no se recorre
        unreachable = (template % "return {'e': str(exc)}").replace("return _helper(body)", "return 1")
        self.assertEqual(exception_text_problems(unreachable), [])

    def test_the_target_never_comes_from_a_body_or_is_reassigned(self):
        # Limites del analisis: no sigue claves dinamicas salvo _config_data (que recorre ui_config.KEYS, sin claves
        # de ruta), ni `**body`, ni copias del cuerpo con otro nombre; el contrato de comportamiento lo dan las
        # pruebas de red de arriba.
        self.assertEqual(uc.KEYS, ("level", "aliases", "plans_dir"))
        self.assertEqual(target_problems(tus.read_text(SERVER_FILE), PATH_KEYS), [])

    def test_the_target_check_detects_each_kind_of_mutation(self):
        base = ("class ServerConfig(object):\n    def __init__(self, target):\n        self.target = target\n"
                "def _default_handlers():\n    return {'/x': _api_x}\n"
                "def _api_x(server, body):\n    %s\n    return 200, {}\n")
        self.assertEqual(target_problems(base % "pass", PATH_KEYS), [])
        for stmt in ("server.config.target = body['target']", 'x = body["path"]', "x = body.get('claude_dir')",
                     'x = body.get("dir", None)', "server.config.target = 'otra'", "server.target = 'otra'",
                     "x = getattr(ui_config, 'write_config')", "setattr(ui_config, 'KEYS', ())",
                     "x = getattr(server, 'config')", "x = body.pop('file')", "x = body.setdefault('target', 1)",
                     "x = body[key]", "server.config.target += 'x'"):
            with self.subTest(stmt=stmt):
                self.assertTrue(target_problems(base % stmt, PATH_KEYS), stmt)


# ----------------------------------------------------------------- caso 33: lo que guarda la UI lo acepta el instalador


@unittest.skipUnless(POWERSHELL, NO_POWERSHELL)
class InstallerAccepts(ApiCase):
    def setUp(self):
        super().setUp()
        self.base = tempfile.mkdtemp(prefix="synclayer-test-ui-")
        self.addCleanup(shutil.rmtree, self.base, True)
        self.src = os.path.join(self.base, "origen")
        self.dest = os.path.join(self.base, "destino")
        for path in (self.src, self.dest):
            os.makedirs(path)
        shutil.copyfile(INSTALL, os.path.join(self.src, "install.ps1"))
        shutil.copyfile(os.path.join(ROOT, "install-manifest.json"), os.path.join(self.src, "install-manifest.json"))
        for rel in pr.managed_paths():
            dest = os.path.join(self.src, *rel.split("/"))
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            shutil.copyfile(os.path.join(ROOT, *rel.split("/")), dest)
        self.start_api(target=self.dest)

    def env(self):
        drive, tail = os.path.splitdrive(self.home)
        env = dict(os.environ)
        env.update({"HOME": self.home, "USERPROFILE": self.home, "HOMEDRIVE": drive, "HOMEPATH": tail or self.home})
        return env

    def dryrun(self):
        argv = uj.build_dryrun_argv(POWERSHELL, os.path.join(self.src, "install.ps1"), self.dest)
        return uj.run_job(argv, uj.DRYRUN_TIMEOUT, uj.MAX_STREAM_BYTES, env=self.env(), cwd=self.base)

    def test_case33_what_the_ui_saves_passes_a_real_dryrun(self):
        matrix = [
            ("nivel 3", {"level": 3}, ["Nivel: 3 (synclayer-config.json)"], ["Alias:", "Planes:"]),
            ("dos alias", {"aliases": {nm.DEVELOPER: ALIAS_DEV, nm.REVIEWER: ALIAS_REV}},
             ["Alias: %s -> %s (agents/%s.md)" % (nm.DEVELOPER, ALIAS_DEV, ALIAS_DEV),
              "Alias: %s -> %s (agents/%s.md)" % (nm.REVIEWER, ALIAS_REV, ALIAS_REV)], ["Planes:"]),
            ("carpeta", {"plans_dir": "docs/mis-planes"}, ["Planes: docs/mis-planes"], ["Alias:"]),
            ("todo junto", {"level": 2, "aliases": {nm.DEVELOPER: ALIAS_DEV}, "plans_dir": "planes/mios"},
             ["Nivel: 2 (synclayer-config.json)", "Alias: %s -> %s (agents/%s.md)" % (nm.DEVELOPER, ALIAS_DEV, ALIAS_DEV),
              "Planes: planes/mios"], []),
            ("por defecto", {"level": 5, "plans_dir": "docs/plans"}, ["Nivel: 5 (synclayer-config.json)"],
             ["Alias:", "Planes:"]),
            ("vacia", {}, ["Nivel: 5 (synclayer-config.json)"], ["Alias:", "Planes:"]),
        ]
        for label, body, want, absent in matrix:
            with self.subTest(label):
                etag = self.get("/api/config")[1]["etag"]
                status, obj, _ = self.put("/api/config/save", dict(body, etag=etag))
                self.assertEqual(status, 200, obj)
                self.assertEqual(self.read_file(), uc.serialize_config(body))
                result = self.dryrun()
                self.assertEqual(result.code, 0, result.stdout + result.stderr)
                self.assertFalse(result.timed_out or result.truncated)
                lines = result.stdout.splitlines()
                for line in want:
                    self.assertIn(line, lines, result.stdout)
                for prefix in absent:
                    self.assertFalse(any(l.startswith(prefix) for l in lines), prefix + "\n" + result.stdout)
                self.assertEqual(sorted(os.listdir(self.dest)), [CONFIG])
                os.unlink(self.cfg_file())  # limpieza de la prueba: la UI nunca borra la configuracion

    # ---- matriz ampliada (limites de los validadores): lo que la UI acepta lo acepta el instalador

    def alias_line(self, role, alias):
        return "Alias: %s -> %s (agents/%s.md)" % (role, alias, alias)

    def edge_cases(self):
        dev, rev = nm.DEVELOPER, nm.REVIEWER
        long_aliases = dict((role, "a" + "b" * 62 + str(i)) for i, role in enumerate(nm.ROLES))
        self.assertTrue(all(len(a) == 64 for a in long_aliases.values()))
        four = "/".join(("0" + "a" * 15, "1" + "b" * 15, "2" + "c" * 15, "3" + "d" * 12))
        self.assertEqual((len(four), four.count("/")), (64, 3))
        return [
            ("nueve alias de 64", {"aliases": long_aliases},
             [self.alias_line(r, a) for r, a in long_aliases.items()], ["Planes:"]),
            ("alias que terminan en - y _", {"aliases": {dev: "a-", rev: "z_"}},
             [self.alias_line(dev, "a-"), self.alias_line(rev, "z_")], ["Planes:"]),
            ("alias igual a su rol", {"aliases": {dev: dev}}, [], ["Alias:", "Planes:"]),
            ("alias cerca de __type", {"aliases": {dev: "a__typ"}}, [self.alias_line(dev, "a__typ")], ["Planes:"]),
            ("com10", {"aliases": {dev: "com10"}}, [self.alias_line(dev, "com10")], ["Planes:"]),
            ("lpt10", {"aliases": {dev: "lpt10"}}, [self.alias_line(dev, "lpt10")], ["Planes:"]),
            ("plans_dir 4 segmentos y 64", {"plans_dir": four}, ["Planes: " + four], ["Alias:"]),
            ("plans_dir con digitos", {"plans_dir": "0a/b-c/d_e/f9"}, ["Planes: 0a/b-c/d_e/f9"], ["Alias:"]),
            ("docs/plans/x", {"plans_dir": "docs/plans/x"}, ["Planes: docs/plans/x"], ["Alias:"]),
        ]

    def rejected_cases(self):
        dev = nm.DEVELOPER
        return [
            ("a__type", {"aliases": {dev: "a__type"}}),
            ("docs/a__type", {"plans_dir": "docs/a__type"}),
            ("com1", {"aliases": {dev: "com1"}}),
            ("lpt1", {"aliases": {dev: "lpt1"}}),
            ("rol con mayuscula", {"aliases": {dev: nm.PLANNER.capitalize()}}),
            ("rol de otro agente", {"aliases": {dev: nm.REVIEWER}}),
            ("alias de 65", {"aliases": {dev: "a" * 65}}),
            ("plans_dir de 65", {"plans_dir": "0" + "a" * 15 + "/1" + "b" * 15 + "/2" + "c" * 15 + "/3" + "d" * 13}),
            ("plans_dir con con", {"plans_dir": "docs/con"}),
            ("plans_dir con 5 segmentos", {"plans_dir": "a/b/c/d/e"}),
            ("alias que empieza por digito", {"aliases": {dev: "1abc"}}),
            ("alias con punto", {"aliases": {dev: "a.b"}}),
            ("alias integrado", {"aliases": {dev: "explore"}}),
        ]

    def test_case33_the_limits_of_the_validators_are_accepted_by_the_installer(self):
        for label, body, want, absent in self.edge_cases():
            with self.subTest(label):
                etag = self.get("/api/config")[1]["etag"]
                status, obj, _ = self.put("/api/config/save", dict(body, etag=etag))
                self.assertEqual(status, 200, obj)
                self.assertEqual(self.read_file(), uc.serialize_config(body))
                result = self.dryrun()
                self.assertEqual(result.code, 0, result.stdout + result.stderr)
                self.assertFalse(result.timed_out or result.truncated)
                lines = result.stdout.splitlines()
                for line in want:
                    self.assertIn(line, lines, result.stdout)
                for prefix in absent:
                    self.assertFalse(any(l.startswith(prefix) for l in lines), prefix + "\n" + result.stdout)
                self.assertEqual(sorted(os.listdir(self.dest)), [CONFIG])
                os.unlink(self.cfg_file())

    def test_case33_what_the_ui_rejects_is_never_saved(self):
        status, obj, _ = self.put("/api/config/save", {"level": 4, "etag": uc.ETAG_ABSENT})
        self.assertEqual(status, 200)
        before = self.read_file()
        etag = self.get("/api/config")[1]["etag"]
        for label, body in self.rejected_cases():
            with self.subTest(label):
                status, obj, _ = self.put("/api/config/save", dict(body, etag=etag))
                self.assertEqual((status, obj["error"]), (400, "invalid_config"), obj)
                self.assertEqual(self.read_file(), before)
                self.assertEqual(sorted(os.listdir(self.dest)), [CONFIG])


# ----------------------------------------------------------------- T7: POST /api/dryrun y POST /api/report (casos 34 a 36)

PS_FAKE = os.path.join(os.path.abspath(os.sep), "ps dir", "powershell.exe")
REPORT_SCRIPT = os.path.join(ROOT, "tools", "usage_report.py")
OK_RESULT = uj.JobResult(0, "out", "err", False, False)
MARK = "Zq9marker"


class FakeRunner(object):
    """Ejecutor falso con la firma de run_job: cuenta llamadas, anota los argumentos y mide la concurrencia."""

    def __init__(self, result=OK_RESULT, hook=None):
        self.calls = []
        self.result = result
        self.hook = hook
        self.guard = threading.Lock()
        self.active = 0
        self.max_active = 0

    def __call__(self, argv, timeout, max_bytes, env=None, cwd=None):
        with self.guard:
            self.calls.append({"argv": list(argv), "timeout": timeout, "max_bytes": max_bytes, "env": env,
                               "cwd": cwd})
            self.active += 1
            self.max_active = max(self.max_active, self.active)
        try:
            if self.hook is not None:
                return self.hook()
            return self.result
        finally:
            with self.guard:
                self.active -= 1


def make_link(link, target):
    """Enlace simbolico o, en Windows, junction; None si no se puede crear (la prueba se salta)."""
    try:
        os.symlink(target, link, target_is_directory=True)
        return True
    except (OSError, NotImplementedError, AttributeError):
        pass
    if os.name == "nt":
        try:
            import _winapi
            _winapi.CreateJunction(target, link)
            return True
        except (OSError, ImportError, AttributeError):
            pass
    return False


class JobCase(ApiCase):
    def start_jobs(self, runner=None, ps=True, claude=True, project=True, panels="auto", **cfg):
        base = tempfile.mkdtemp(prefix="synclayer-test-ui-")
        self.addCleanup(shutil.rmtree, base, True)
        self.base = base
        self.claude = os.path.join(base, "claude home")
        self.project = os.path.join(base, "mi proyecto")
        os.makedirs(self.claude)
        os.makedirs(self.project)
        claude_dir = self.claude if claude else None
        project_dir = self.project if project else None
        powershell = PS_FAKE if ps else None
        if panels == "auto":
            panels = us._panels(claude_dir, project_dir, powershell, None if ps else us.MSG_NO_POWERSHELL)
        self.runner = runner if runner is not None else FakeRunner()
        return self.start_api(runner=self.runner, panels=panels, claude_dir=claude_dir, project_dir=project_dir,
                              powershell=powershell, **cfg)

    def dry(self, body=None):
        return self.put("/api/dryrun", {} if body is None else body)

    def rep(self, **body):
        return self.put("/api/report", body)

    def runs(self):
        return self.runner.calls

    def assert_free_and_idle(self):
        self.assertFalse(self.server.job_lock.locked())

    def assert_error(self, status, obj, want_status, code, extra=None):
        want = {"ok": False, "error": code}
        if extra is not None:
            want.update(extra)
        self.assertEqual((status, obj), (want_status, want))
        self.assertIn(code, us.ERROR_CODES)


# ---- caso 34: POST /api/dryrun


class DryRunApi(JobCase):
    def test_case34_returns_code_stdout_and_stderr_of_the_runner(self):
        self.start_jobs(FakeRunner(uj.JobResult(3, "salida", "fallo", False, False)))
        status, obj, _ = self.dry()
        self.assertEqual((status, obj), (200, {"ok": True, "code": 3, "stdout": "salida", "stderr": "fallo",
                                               "cut": False}))
        self.assertEqual(len(self.runs()), 1)
        call = self.runs()[0]
        self.assertEqual(call["argv"], uj.build_dryrun_argv(PS_FAKE, os.path.join(ROOT, "install.ps1"), self.target))
        self.assertEqual((call["timeout"], call["max_bytes"]), (uj.DRYRUN_TIMEOUT, uj.MAX_STREAM_BYTES))
        self.assert_free_and_idle()

    def test_case34_the_argv_is_the_fixed_list_with_dryrun_last(self):
        self.start_jobs()
        self.dry()
        argv = self.runs()[0]["argv"]
        self.assertEqual(argv[-1], "-DryRun")
        for banned in ("-Force", "-BackupDir"):
            self.assertNotIn(banned, argv)
        self.assertEqual(argv[argv.index("-Target") + 1], self.target)
        self.assertEqual(argv[0], PS_FAKE)

    def test_case34_exit_codes_come_back_as_they_are(self):
        for code in (0, 1, 2, 3, 4, 255):
            with self.subTest(code=code):
                self.start_jobs(FakeRunner(uj.JobResult(code, "o", "e", False, False)))
                status, obj, _ = self.dry()
                self.assertEqual((status, obj["ok"], obj["code"]), (200, True, code))
                self.assert_free_and_idle()

    def test_case34_a_body_other_than_empty_is_400_and_nothing_runs(self):
        self.start_jobs()
        for body in ({"level": 1}, {"x": 1}, {"kind": "global"}, {"dry_run": False}):
            with self.subTest(body=body):
                self.assert_error(*self.dry(body)[:2], 400, "bad_request")
        for raw in (b"[]", b"null", b"1", b'"x"'):
            with self.subTest(raw=raw):
                self.assert_error(*self.put("/api/dryrun", raw=raw)[:2], 400, "bad_request")
        self.assertEqual(self.runs(), [])

    def test_case34_busy_is_409_and_runs_nothing(self):
        self.start_jobs()
        self.assertTrue(self.server.job_lock.acquire(False))
        try:
            self.assert_error(*self.dry()[:2], 409, "busy")
        finally:
            self.server.job_lock.release()
        self.assertEqual(self.runs(), [])
        self.assertEqual(self.dry()[0], 200)

    def test_case34_a_timeout_is_504_whatever_the_exit_code_says(self):
        # Un proceso matado por el plazo deja code 1 (o None): se mira timed_out ANTES de interpretar code.
        for code in (0, 1, 2, None):
            with self.subTest(code=code):
                self.start_jobs(FakeRunner(uj.JobResult(code, "algo", "otro", True, False)))
                status, obj, data = self.dry()
                self.assert_error(status, obj, 504, "job_timeout")
                self.assertNotIn(b"algo", data)
                self.assert_free_and_idle()

    def test_case34_truncated_output_is_502_whatever_the_exit_code_says(self):
        for code in (0, 1, None):
            with self.subTest(code=code):
                self.start_jobs(FakeRunner(uj.JobResult(code, "x", "y", False, True)))
                self.assert_error(*self.dry()[:2], 502, "output_truncated")
                self.assert_free_and_idle()
        self.start_jobs(FakeRunner(uj.JobResult(1, "x", "y", True, True)))
        self.assert_error(*self.dry()[:2], 504, "job_timeout")  # el plazo manda sobre el tope

    def test_case34_a_disabled_panel_is_409_with_its_reason_and_runs_nothing(self):
        self.start_jobs(ps=False)
        self.assert_error(*self.dry()[:2], 409, "panel_disabled", {"reason": us.MSG_NO_POWERSHELL})
        self.assertEqual(self.runs(), [])
        # panel habilitado pero sin ruta de PowerShell: no se lanza nada
        panels = {"dryrun": {"enabled": True, "reason": None}}
        self.start_jobs(ps=False, panels=panels)
        self.assert_error(*self.dry()[:2], 409, "panel_disabled", {"reason": None})
        # ruta presente pero panel deshabilitado
        panels = {"dryrun": {"enabled": False, "reason": us.MSG_NO_POWERSHELL}}
        self.start_jobs(panels=panels)
        self.assert_error(*self.dry()[:2], 409, "panel_disabled", {"reason": us.MSG_NO_POWERSHELL})
        self.assertEqual(self.runs(), [])

    def test_case34_the_reason_is_only_ever_one_of_the_fixed_texts(self):
        leak = "SECRETQ7 " + os.path.join(self.home, "leak")
        self.start_jobs(ps=False, panels={"dryrun": {"enabled": False, "reason": leak}})
        status, obj, data = self.dry()
        self.assert_error(status, obj, 409, "panel_disabled", {"reason": None})
        self.assertNotIn(b"SECRETQ7", data)

    def test_case34_runner_failures_are_a_fixed_error_without_text(self):
        boom = [uj.JobError("spawn"), RuntimeError("SECRETQ7 " + os.path.join("C:\\", "leak")), OSError("SECRETQ7"),
                ValueError("SECRETQ7")]
        for exc in boom:
            with self.subTest(exc=type(exc).__name__):
                def hook(exc=exc):
                    raise exc

                self.start_jobs(FakeRunner(hook=hook))
                status, obj, data = self.dry()
                self.assert_error(status, obj, 500, "job_failed")
                self.assertNotIn(b"SECRETQ7", data)
                self.assert_free_and_idle()
                self.assertEqual(self.get("/api/state")[0], 200)

    def test_case34_a_result_that_is_not_a_jobresult_is_a_fixed_error(self):
        bad = [(0, "a", "b", False, False), {"code": 0}, None, "x", 0,
               uj.JobResult("0", "a", "b", False, False), uj.JobResult(True, "a", "b", False, False),
               uj.JobResult(1.0, "a", "b", False, False), uj.JobResult(0, b"a", "b", False, False),
               uj.JobResult(0, "a", None, False, False), uj.JobResult(0, "a", "b", 1, False),
               uj.JobResult(0, "a", "b", False, 0), uj.JobResult(None, "a", "b", False, False)]
        for result in bad:
            with self.subTest(result=repr(result)):
                self.start_jobs(FakeRunner(result))
                self.assert_error(*self.dry()[:2], 500, "job_failed")
                self.assert_free_and_idle()

    def test_case34_the_output_is_text_inside_json_and_is_not_interpreted(self):
        evil = "<script>alert(1)</script>\x00\x1b[31m </pre> \\u0041 \u00e9\u4e2d\U0001f600 **x** [a](b)"
        self.start_jobs(FakeRunner(uj.JobResult(0, evil, evil[::-1], False, False)))
        status, headers, data = self.post("/api/dryrun", {})
        self.assertEqual(status, 200)
        data.decode("ascii")  # la salida va escapada: ningun byte no ASCII en el cuerpo
        obj = json.loads(data.decode("ascii"))
        self.assertEqual((obj["stdout"], obj["stderr"]), (evil, evil[::-1]))
        hm = tus.header_map(headers)
        self.assertEqual(hm["content-type"], [us.JSON_TYPE])
        self.assertEqual(hm["x-content-type-options"], ["nosniff"])

    def test_case34_the_response_text_is_capped_and_says_so(self):
        self.assertEqual(us.RESPONSE_TEXT_CAP, 512 * 1024)
        self.start_jobs(FakeRunner(uj.JobResult(0, "a" * 80, "b" * 10, False, False)))
        self.assertEqual(self.server.text_cap, us.RESPONSE_TEXT_CAP)
        self.server.text_cap = 50
        status, obj, _ = self.dry()
        self.assertEqual((status, obj), (200, {"ok": True, "code": 0, "stdout": "a" * 50, "stderr": "b" * 10,
                                               "cut": True}))
        self.server.text_cap = 80
        self.assertIs(self.dry()[1]["cut"], False)
        self.server.text_cap = 79
        self.assertIs(self.dry()[1]["cut"], True)
        self.server.text_cap = 9
        self.assertEqual(self.dry()[1]["stderr"], "b" * 9)

    def test_case34_cut_is_true_when_only_one_of_the_two_streams_goes_over_the_cap(self):
        self.start_jobs(FakeRunner(uj.JobResult(0, "abc", "x" * 6, False, False)))
        self.server.text_cap = 5  # stdout <= tope, stderr > tope
        status, obj, _ = self.dry()
        self.assertEqual((status, obj), (200, {"ok": True, "code": 0, "stdout": "abc", "stderr": "x" * 5,
                                               "cut": True}))
        self.runner.result = uj.JobResult(0, "y" * 6, "abc", False, False)  # stdout > tope, stderr <= tope
        self.assertEqual(self.dry()[1], {"ok": True, "code": 0, "stdout": "y" * 5, "stderr": "abc", "cut": True})
        self.runner.result = uj.JobResult(0, "abcde", "vwxyz", False, False)  # justo en el tope: sin recorte
        self.assertIs(self.dry()[1]["cut"], False)

    def test_case34_a_big_real_sized_output_survives_s6_s7_and_the_headers(self):
        big = "x\u00e9\n" * (us.RESPONSE_TEXT_CAP // 3 + 500)
        self.start_jobs(FakeRunner(uj.JobResult(0, big, big, False, False)))
        status, headers, data = self.post("/api/dryrun", {})
        self.assertEqual(status, 200)
        obj = json.loads(data.decode("ascii"))
        self.assertEqual((len(obj["stdout"]), obj["cut"]), (us.RESPONSE_TEXT_CAP, True))
        self.assertEqual(int(tus.header_map(headers)["content-length"][0]), len(data))
        self.assertIn("content-security-policy", tus.header_map(headers))
        self.assertEqual(self.get("/api/state")[0], 200)

    def test_case34_the_job_env_is_minimal_and_explicit(self):
        extra = {"PYTHONPATH": "pp", "PYTHONHOME": "ph", "PSModulePath": "pm", "BROWSER": "br",
                 "SECRET_TOKEN_Q7": "tk", "PYTHONSTARTUP": "ps", "PYTHONINSPECT": "1"}
        with mock.patch.dict(os.environ, extra):
            self.start_jobs()
            self.dry()
        env = self.runs()[0]["env"]
        self.assertIs(type(env), dict)
        allowed = set(n.upper() for n in us.JOB_ENV_NAMES) | {"PATH"}
        self.assertLessEqual(set(k.upper() for k in env), allowed)
        for name in list(extra) + ["PYTHONUTF8", "PYTHONIOENCODING"]:
            self.assertNotIn(name.upper(), set(k.upper() for k in env), name)
        for key, value in env.items():
            self.assertIs(type(key), str)
            self.assertIs(type(value), str)
        self.assertEqual(env.get("HOME"), self.home)
        self.assertEqual(env.get("USERPROFILE"), self.home)
        for key, value in env.items():
            if key.upper() != "PATH":
                self.assertEqual(value, os.environ.get(key), key)
        self.assertNotEqual(env.get("PATH"), os.environ.get("PATH"))
        if os.name == "nt":
            root = os.environ["SystemRoot"]
            self.assertEqual(env["PATH"], os.path.join(root, "System32") + os.pathsep + root)
        self.assertIsNone(os.environ.get("PYTHONPATH"))  # el parche de la prueba ya se deshizo

    def test_case34_the_env_is_built_by_a_pure_function_of_the_environment(self):
        win = "C:" + chr(92) + "Windows"
        fake = {"HOME": "h", "USERPROFILE": "u", "TEMP": "t", "TMP": "t2", "SystemRoot": win,
                "PYTHONPATH": "x", "PATH": "mala", "BROWSER": "b", "OTRA": "y"}
        env = us._job_env(fake, "nt")
        self.assertEqual(env, {"SystemRoot": win, "TEMP": "t", "TMP": "t2", "HOME": "h", "USERPROFILE": "u",
                               "PATH": win + chr(92) + "System32;" + win})
        posix = us._job_env({"HOME": "/h", "PATH": "/evil", "PYTHONPATH": "x", "TMPDIR": "/t"}, "posix")
        self.assertEqual(posix, {"HOME": "/h", "TMPDIR": "/t", "PATH": "/usr/bin:/bin"})
        self.assertEqual(us._job_env({}, "posix"), {"PATH": "/usr/bin:/bin"})
        # un valor que no es texto o lleva NUL no pasa
        self.assertEqual(us._job_env({"HOME": "a" + chr(0) + "b", "TEMP": 5, "TMP": "ok", "TMPDIR": ""}, "posix"),
                         {"TMP": "ok", "PATH": "/usr/bin:/bin"})

    def test_case34_the_cwd_is_the_repo_folder_and_never_a_shared_temp_folder(self):
        # .NET y PowerShell buscan DLL en el cwd: no puede ser una carpeta temporal compartida (endurecimiento del hijo).
        self.start_jobs()
        self.dry()
        self.rep(kind="global", lang="es")
        for call in self.runs():
            cwd = call["cwd"]
            self.assertTrue(os.path.isabs(cwd) and os.path.isdir(cwd))
            self.assertEqual(os.path.normcase(cwd), os.path.normcase(ROOT))
            self.assertEqual(os.path.normcase(cwd), os.path.normcase(os.path.dirname(os.path.dirname(
                os.path.abspath(us.__file__)))))
            self.assertNotEqual(os.path.normcase(cwd), os.path.normcase(os.path.abspath(tempfile.gettempdir())))
            for path in (self.target, self.claude, self.project):
                self.assertNotEqual(os.path.normcase(cwd), os.path.normcase(path))

    def test_the_child_python_is_the_base_interpreter_inside_a_venv(self):
        exe_dir = tempfile.mkdtemp(prefix="synclayer-test-ui-")
        self.addCleanup(shutil.rmtree, exe_dir, True)
        base_exe = os.path.join(exe_dir, "python.exe")
        with open(base_exe, "wb") as f:
            f.write(b"x")
        venv, base = os.path.join(exe_dir, "venv"), os.path.join(exe_dir, "base")
        real = sys.executable

        def pick(prefix, base_prefix, base_executable):
            with mock.patch.object(sys, "prefix", prefix), mock.patch.object(sys, "base_prefix", base_prefix), \
                    mock.patch.object(sys, "_base_executable", base_executable, create=True):
                return us._job_python()

        self.assertEqual(pick(venv, base, base_exe), base_exe)  # venv: el interprete base, sin el redirector
        self.assertEqual(pick(base, base, base_exe), real)  # sin venv: sys.executable
        self.assertEqual(pick(venv, base, os.path.join("rel", "python.exe")), real)  # no absoluto
        self.assertEqual(pick(venv, base, os.path.join(exe_dir, "no existe.exe")), real)  # no existe
        self.assertEqual(pick(venv, base, exe_dir), real)  # no es archivo
        self.assertEqual(pick(venv, base, None), real)
        self.assertEqual(pick(venv, base, 5), real)
        if os.name == "nt":
            plain = os.path.join(exe_dir, "python.txt")
            with open(plain, "wb") as f:
                f.write(b"x")
            self.assertEqual(pick(venv, base, plain), real)  # run_job exige .exe en Windows

    def test_the_report_runs_with_the_chosen_child_python(self):
        # El interprete del argv sale de _job_python y de nada mas: un ejecutable distinto de sys.executable lo prueba
        # (con sys.executable de por medio, `build_report_argv(sys.executable, ...)` pasaria igual).
        exe_dir = tempfile.mkdtemp(prefix="synclayer-test-ui-")
        self.addCleanup(shutil.rmtree, exe_dir, True)
        marker_exe = os.path.join(exe_dir, "python-marcador.exe")
        with open(marker_exe, "wb") as f:
            f.write(b"x")
        self.assertNotEqual(os.path.normcase(marker_exe), os.path.normcase(sys.executable))
        self.start_jobs()
        with mock.patch.object(us, "_job_python", return_value=marker_exe):
            self.assertEqual(self.rep(kind="global", lang="es")[0], 200)
        self.assertEqual(self.runs()[0]["argv"][:3], [marker_exe, "-I", "-B"])
        self.assertEqual(self.runs()[0]["argv"][0], marker_exe)
        self.assertNotIn(sys.executable, self.runs()[0]["argv"])

    def test_a_relative_base_executable_is_never_chosen_even_if_it_exists_under_the_cwd(self):
        # Cubre la condicion isabs de _job_python: el archivo relativo EXISTE bajo el cwd (isfile seria verdadero), y
        # solo isabs lo descarta. El cwd es temporal y se restaura siempre.
        cwd_dir = tempfile.mkdtemp(prefix="synclayer-test-ui-")
        self.addCleanup(shutil.rmtree, cwd_dir, True)
        rel = os.path.join("rel", "python.exe")
        os.makedirs(os.path.join(cwd_dir, "rel"))
        with open(os.path.join(cwd_dir, rel), "wb") as f:
            f.write(b"x")
        venv, base = os.path.join(cwd_dir, "venv"), os.path.join(cwd_dir, "base")
        real = sys.executable
        old = os.getcwd()
        os.chdir(cwd_dir)
        try:
            self.assertTrue(os.path.isfile(rel) and not os.path.isabs(rel))
            with mock.patch.object(sys, "prefix", venv), mock.patch.object(sys, "base_prefix", base), \
                    mock.patch.object(sys, "_base_executable", rel, create=True):
                self.assertEqual(us._job_python(), real)
        finally:
            os.chdir(old)
        self.assertEqual(os.getcwd(), old)

    def test_case34_the_target_comes_from_the_server_config_only(self):
        self.start_jobs()
        self.dry()
        other = tempfile.mkdtemp(prefix="synclayer-test-ui-")
        self.addCleanup(shutil.rmtree, other, True)
        self.server.config.target = other
        self.dry()
        targets = [c["argv"][c["argv"].index("-Target") + 1] for c in self.runs()]
        self.assertEqual(targets, [self.target, other])


# ---- caso 35: POST /api/report


class ReportApi(JobCase):
    WINDOWS = ((None, None, False), ("2026-03-01", None, False), (None, "2026-03-31", False),
               ("2026-03-01", "2026-03-31", False), (None, None, True))

    def body(self, kind, lang, since=None, until=None, all_time=False):
        body = {"kind": kind, "lang": lang}
        if since is not None:
            body["since"] = since
        if until is not None:
            body["until"] = until
        if all_time:
            body["all"] = True
        return body

    def test_case35_every_valid_combination_builds_the_argv_of_the_constructor(self):
        self.start_jobs()
        seen = 0
        for kind in uj.KINDS:
            for lang in uj.LANGS:
                for since, until, all_time in self.WINDOWS:
                    with self.subTest(kind=kind, lang=lang, since=since, until=until, all=all_time):
                        status, obj, _ = self.rep(**self.body(kind, lang, since, until, all_time))
                        self.assertEqual((status, obj["ok"], obj["code"]), (200, True, 0))
                        seen += 1
                        argv = self.runs()[-1]["argv"]
                        self.assertEqual(argv, uj.build_report_argv(
                            us._job_python(), REPORT_SCRIPT, kind, self.claude,
                            self.project if kind == "project" else None, lang, since, until, all_time))
                        self.assertIn("--stdout", argv)
                        self.assertNotIn("--show-paths", argv)
        self.assertEqual((seen, len(self.runs())), (20, 20))
        self.assertEqual(self.runs()[0]["timeout"], uj.REPORT_TIMEOUT)
        self.assertEqual(self.runs()[0]["max_bytes"], uj.MAX_STREAM_BYTES)

    def test_case35_the_response_has_code_text_and_the_cut_mark(self):
        self.start_jobs(FakeRunner(uj.JobResult(2, "texto", "mal", False, False)))
        self.assertEqual(self.rep(kind="global", lang="en")[:2],
                         (200, {"ok": True, "code": 2, "stdout": "texto", "stderr": "mal", "cut": False}))

    def test_case35_exit_codes_0_1_2_and_3_come_back_as_they_are(self):
        for code in (0, 1, 2, 3):
            with self.subTest(code=code):
                self.start_jobs(FakeRunner(uj.JobResult(code, "o", "e", False, False)))
                status, obj, _ = self.rep(kind="global", lang="es")
                self.assertEqual((status, obj["ok"], obj["code"]), (200, True, code))
                self.assert_free_and_idle()

    def invalid_bodies(self):
        good = {"kind": "global", "lang": "es"}
        cases = []
        for label, value in (("None", None), ("otro", MARK), ("mayuscula", "Global"), ("espacio", "global "),
                             ("entero", 5), ("lista", ["global"]), ("dict", {"a": 1}), ("vacio", ""), ("bool", True)):
            cases.append(("kind " + label, dict(good, kind=value), "bad_kind"))
        cases.append(("kind ausente", {"lang": "es"}, "bad_kind"))
        for label, value in (("None", None), ("otro", MARK), ("mayuscula", "ES"), ("region", "en-US"),
                             ("entero", 1), ("lista", ["es"]), ("vacio", "")):
            cases.append(("lang " + label, dict(good, lang=value), "bad_lang"))
        cases.append(("lang ausente", {"kind": "global"}, "bad_lang"))
        bad_dates = (None, "", MARK, "2026-02-30", "2026-13-01", "2026-00-10", "2026-1-01", "2026-01-1", "2026-01-01\n",
                     " 2026-01-01", "2026-01-01 ", "2026-01-01T00:00:00", "20260101", 20260101, True, ["2026-01-01"],
                     "\u0662\u0660\u0662\u0666-01-01", "0000-01-01", "-2026-01-01", "2026/01/01")
        for key in ("since", "until"):
            for value in bad_dates:
                cases.append(("%s %r" % (key, value), dict(good, **{key: value}), "bad_date"))
        for value in (None, "true", "yes", 1, 0, "", [True], {"a": 1}, "False"):
            cases.append(("all %r" % (value,), dict(good, **{"all": value}), "bad_all"))
        cases.append(("all con since", dict(good, **{"all": True, "since": "2026-01-01"}), "bad_window"))
        cases.append(("all con until", dict(good, **{"all": True, "until": "2026-01-01"}), "bad_window"))
        cases.append(("all con ambas", dict(good, **{"all": True, "since": "2026-01-01", "until": "2026-01-31"}),
                      "bad_window"))
        return cases

    def test_case35_invalid_parameters_are_400_without_running_anything(self):
        self.start_jobs()
        for label, body, code in self.invalid_bodies():
            with self.subTest(label):
                status, obj, data = self.put("/api/report", body)
                self.assert_error(status, obj, 400, code)
                self.assertNotIn(MARK.encode("ascii"), data)
                self.assert_free_and_idle()
        self.assertEqual(self.runs(), [])

    def test_case35_all_false_is_the_same_as_absent_and_with_dates_is_fine(self):
        self.start_jobs()
        self.assertEqual(self.rep(kind="global", lang="es", **{"all": False})[0], 200)
        self.assertEqual(self.rep(kind="global", lang="es", since="2026-01-01", **{"all": False})[0], 200)
        self.assertNotIn("--all", self.runs()[1]["argv"])

    def test_case35_parameters_are_validated_before_the_panels(self):
        # Con el panel deshabilitado, un parametro invalido sigue siendo 400 (nunca se llega a mirar el panel).
        self.start_jobs(claude=False)
        for label, body, code in self.invalid_bodies():
            with self.subTest(label):
                self.assert_error(*self.put("/api/report", body)[:2], 400, code)
        self.assertEqual(self.runs(), [])

    def test_case35_extra_and_path_keys_are_400(self):
        self.start_jobs()
        for key in PATH_KEYS + ("show_paths", "stdout", "out", "extra"):
            with self.subTest(key=key):
                self.assert_error(*self.rep(kind="global", lang="es", **{key: self.claude})[:2], 400, "bad_request")
        self.assertEqual(self.runs(), [])

    def test_case35_project_without_project_dir_is_409_and_global_still_works(self):
        self.start_jobs(project=False)
        self.assert_error(*self.rep(kind="project", lang="es")[:2], 409, "panel_disabled",
                          {"reason": us.MSG_NO_PROJECT_DIR})
        self.assertEqual(self.runs(), [])
        status, obj, _ = self.rep(kind="global", lang="es")
        self.assertEqual((status, obj["ok"]), (200, True))
        self.assertEqual(len(self.runs()), 1)

    def test_case35_without_claude_dir_both_reports_are_409(self):
        self.start_jobs(claude=False)
        for kind in uj.KINDS:
            with self.subTest(kind=kind):
                self.assert_error(*self.rep(kind=kind, lang="es")[:2], 409, "panel_disabled",
                                  {"reason": us.MSG_NO_CLAUDE_DIR})
        self.assertEqual(self.runs(), [])

    def test_case35_a_panel_enabled_without_its_path_runs_nothing(self):
        panels = dict((k, {"enabled": True, "reason": None}) for k in PANEL_KEYS)
        self.start_jobs(claude=False, project=False, panels=panels)
        for kind in uj.KINDS:
            self.assert_error(*self.rep(kind=kind, lang="es")[:2], 409, "panel_disabled", {"reason": None})
        self.start_jobs(project=False, panels=panels)
        self.assert_error(*self.rep(kind="project", lang="es")[:2], 409, "panel_disabled", {"reason": None})
        self.assertEqual(self.runs(), [])

    def test_case35_a_disabled_global_panel_blocks_global_but_not_project_and_vice_versa(self):
        panels = {"dryrun": {"enabled": False, "reason": None},
                  "report_global": {"enabled": False, "reason": us.MSG_NO_CLAUDE_DIR},
                  "report_project": {"enabled": True, "reason": None}}
        self.start_jobs(panels=panels)
        self.assert_error(*self.rep(kind="global", lang="es")[:2], 409, "panel_disabled",
                          {"reason": us.MSG_NO_CLAUDE_DIR})
        self.assertEqual(self.rep(kind="project", lang="es")[0], 200)

    def test_case35_global_never_carries_the_project_dir(self):
        self.start_jobs()
        self.server.config.project_dir = "-no es una ruta"  # no se usa en global: ni se valida ni se pasa
        self.assertEqual(self.rep(kind="global", lang="es")[0], 200)
        argv = self.runs()[0]["argv"]
        self.assertNotIn("--project-dir", argv)
        self.assertNotIn("-no es una ruta", argv)

    def test_case35_timeout_truncation_and_failures_map_like_the_dryrun(self):
        for result, status, code in ((uj.JobResult(1, "a", "b", True, False), 504, "job_timeout"),
                                     (uj.JobResult(None, "a", "b", True, False), 504, "job_timeout"),
                                     (uj.JobResult(0, "a", "b", False, True), 502, "output_truncated"),
                                     (uj.JobResult(None, "a", "b", False, False), 500, "job_failed")):
            with self.subTest(code=code):
                self.start_jobs(FakeRunner(result))
                self.assert_error(*self.rep(kind="global", lang="es")[:2], status, code)
                self.assert_free_and_idle()

    def test_case35_busy_is_409_and_a_failure_of_the_runner_is_fixed(self):
        self.start_jobs()
        self.assertTrue(self.server.job_lock.acquire(False))
        try:
            self.assert_error(*self.rep(kind="global", lang="es")[:2], 409, "busy")
        finally:
            self.server.job_lock.release()
        self.assertEqual(self.runs(), [])
        for exc in (uj.JobError("job"), RuntimeError("SECRETQ7")):
            def hook(exc=exc):
                raise exc

            self.start_jobs(FakeRunner(hook=hook))
            status, obj, data = self.rep(kind="global", lang="es")
            self.assert_error(status, obj, 500, "job_failed")
            self.assertNotIn(b"SECRETQ7", data)
            self.assert_free_and_idle()

    def test_case35_the_dirs_come_from_the_server_config_only(self):
        self.start_jobs()
        self.rep(kind="project", lang="es")
        other = tempfile.mkdtemp(prefix="synclayer-test-ui-")
        self.addCleanup(shutil.rmtree, other, True)
        self.server.config.claude_dir = other
        self.rep(kind="project", lang="es")
        dirs = [c["argv"][c["argv"].index("--claude-dir") + 1] for c in self.runs()]
        self.assertEqual(dirs, [self.claude, other])


# ---- (c) --claude-dir y --project-dir se validan al usarlos


class JobDirs(JobCase):
    def bad_values(self):
        return [("relativa", os.path.join("rel", "dir")), ("guion", "-x"), ("nul", os.path.join(self.base, "a\0b")),
                ("control", os.path.join(self.base, "a\nb")), ("tab", os.path.join(self.base, "a\tb")),
                ("unc", "\\\\host\\share\\x"), ("unc barras", "//host/share/x"),
                ("unc extendida", "\\\\?\\UNC\\host\\share"), ("vacia", ""), ("entero", 5), ("lista", [self.base]),
                ("bytes", self.base.encode("ascii", "replace"))]

    def test_a_bad_dir_is_a_fixed_409_and_touches_nothing(self):
        self.start_jobs()
        for kind, attr, code in (("global", "claude_dir", "invalid_claude_dir"),
                                 ("project", "claude_dir", "invalid_claude_dir"),
                                 ("project", "project_dir", "invalid_project_dir")):
            for label, value in self.bad_values():
                with self.subTest(kind=kind, attr=attr, value=label):
                    good = getattr(self.server.config, attr)
                    setattr(self.server.config, attr, value)
                    try:
                        with mock.patch.object(os, "lstat", wraps=os.lstat) as spy:
                            status, obj, data = self.rep(kind=kind, lang="es")
                        self.assert_error(status, obj, 409, code)
                        # solo se consulta la otra carpeta (la valida): la ruta no valida nunca llega al disco
                        touched = [c.args[0] for c in spy.call_args_list]
                        self.assertEqual([p for p in touched if p != self.claude], [],
                                         "se toco el disco con una ruta no valida")
                        self.assertNotIn(b"host", data)
                    finally:
                        setattr(self.server.config, attr, good)
        self.assertEqual(self.runs(), [])
        self.assert_free_and_idle()

    def test_a_missing_dir_or_a_file_is_refused(self):
        self.start_jobs()
        gone = os.path.join(self.base, "no existe")
        a_file = os.path.join(self.base, "archivo.txt")
        with open(a_file, "wb") as f:
            f.write(b"x")
        for value in (gone, a_file):
            with self.subTest(value=os.path.basename(value)):
                self.server.config.claude_dir = value
                status, obj, data = self.rep(kind="global", lang="es")
                self.assert_error(status, obj, 409, "invalid_claude_dir")
                self.assertNotIn(b"existe", data)
                self.assertNotIn(b"archivo", data)
        self.server.config.claude_dir = self.claude
        for value in (gone, a_file):
            self.server.config.project_dir = value
            self.assert_error(*self.rep(kind="project", lang="es")[:2], 409, "invalid_project_dir")
        self.assertEqual(self.runs(), [])
        self.server.config.project_dir = self.project
        self.assertEqual(self.rep(kind="project", lang="es")[0], 200)

    def test_a_link_or_junction_is_refused(self):
        self.start_jobs()
        link = os.path.join(self.base, "enlace")
        if not make_link(link, self.claude):
            self.skipTest("no se pueden crear enlaces ni junctions aqui")
        self.server.config.claude_dir = link
        self.assert_error(*self.rep(kind="global", lang="es")[:2], 409, "invalid_claude_dir")
        self.server.config.claude_dir = self.claude
        self.server.config.project_dir = link
        self.assert_error(*self.rep(kind="project", lang="es")[:2], 409, "invalid_project_dir")
        self.assertEqual(self.runs(), [])
        # el enlace no se borra con una carpeta real ni se sigue: sigue siendo enlace
        self.assertTrue(os.path.islink(link) or os.path.exists(link))

    def test_both_dirs_bad_reports_the_claude_dir_first(self):
        self.start_jobs()
        self.server.config.claude_dir = os.path.join(self.base, "no existe")
        self.server.config.project_dir = os.path.join(self.base, "tampoco")
        self.assert_error(*self.rep(kind="project", lang="es")[:2], 409, "invalid_claude_dir")

    # ---- el destino del ensayo pasa por la misma comprobacion

    def test_a_bad_target_is_a_fixed_409_invalid_path_and_runs_nothing(self):
        self.start_jobs()
        for label, value in self.bad_values():
            with self.subTest(value=label):
                self.server.config.target = value
                with mock.patch.object(os, "lstat", wraps=os.lstat) as spy:
                    status, obj, data = self.dry()
                self.assert_error(status, obj, 409, "invalid_path")
                for call in spy.call_args_list:
                    arg = call.args[0] if call.args else None
                    self.assertFalse(isinstance(arg, str) and arg[:2] in ("\\\\", "//"),
                                     "lstat recibio una ruta UNC")
                self.assertNotIn(b"host", data)
        self.assertEqual(self.runs(), [])
        self.assert_free_and_idle()

    def test_a_missing_or_file_target_is_refused_without_running(self):
        self.start_jobs()
        a_file = os.path.join(self.base, "archivo.txt")
        with open(a_file, "wb") as f:
            f.write(b"x")
        for value in (os.path.join(self.base, "no existe"), a_file):
            self.server.config.target = value
            self.assert_error(*self.dry()[:2], 409, "invalid_path")
        self.assertEqual(self.runs(), [])
        self.server.config.target = self.target
        self.assertEqual(self.dry()[0], 200)

    def test_a_target_that_became_a_link_or_junction_is_refused(self):
        self.start_jobs()
        link = os.path.join(self.base, "enlace")
        if not make_link(link, self.target):
            self.skipTest("no se pueden crear enlaces ni junctions aqui")
        self.server.config.target = link
        self.assert_error(*self.dry()[:2], 409, "invalid_path")
        self.assertEqual(self.runs(), [])
        self.assertTrue(os.path.islink(link) or os.path.exists(link))

    def test_an_argument_error_of_the_constructor_reaches_invalid_path_over_http(self):
        # Con el panel habilitado, una ruta de PowerShell que el constructor rechaza (relativa) llega a 409 invalid_path.
        self.start_jobs()
        self.assertTrue(self.server.config.panels["dryrun"]["enabled"])
        self.server.config.powershell = os.path.join("rel", "powershell.exe")
        self.assert_error(*self.dry()[:2], 409, "invalid_path")
        self.assertEqual(self.runs(), [])
        self.assert_free_and_idle()

    def test_the_dir_check_function_is_a_closed_set_of_reasons(self):
        self.start_jobs()
        self.assertIsNone(us._dir_problem(self.claude))
        got = set(us._dir_problem(v) for _, v in self.bad_values())
        got.add(us._dir_problem(os.path.join(self.base, "no existe")))
        self.assertLessEqual(got, set(us.DIR_PROBLEMS))
        self.assertNotIn(None, got)


# ---- S10: candado de trabajos, plazo propio y abandono


class JobLocks(JobCase):
    def wait_until(self, cond, seconds=10.0):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if cond():
                return True
            time.sleep(0.01)
        return cond()

    def test_two_simultaneous_requests_give_one_200_and_one_409(self):
        release = threading.Event()
        self.addCleanup(release.set)
        runner = FakeRunner(hook=lambda: (release.wait(30), OK_RESULT)[1])
        self.start_jobs(runner)
        barrier = threading.Barrier(2)
        results, errors = [], []

        def run():
            try:
                barrier.wait(10)
                results.append(self.dry()[:2])
            except BaseException as exc:
                errors.append(type(exc).__name__)

        threads = [threading.Thread(target=run) for _ in range(2)]
        for t in threads:
            t.start()
        # el perdedor responde enseguida (409) mientras el ganador sigue ocupado
        self.assertTrue(self.wait_until(lambda: len(results) == 1))
        self.assertEqual(results[0], (409, {"ok": False, "error": "busy"}))
        release.set()
        for t in threads:
            t.join(30)
        self.assertEqual(errors, [])
        self.assertEqual(sorted(r[0] for r in results), [200, 409])
        self.assertEqual(len(runner.calls), 1)
        self.assertEqual(runner.max_active, 1)
        self.assert_free_and_idle()

    def test_a_dryrun_and_a_report_never_run_at_the_same_time(self):
        release = threading.Event()
        self.addCleanup(release.set)
        runner = FakeRunner(hook=lambda: (release.wait(30), OK_RESULT)[1])
        self.start_jobs(runner)
        first = []
        t = threading.Thread(target=lambda: first.append(self.dry()[0]))
        t.start()
        self.assertTrue(self.wait_until(lambda: len(runner.calls) == 1))
        self.assert_error(*self.rep(kind="global", lang="es")[:2], 409, "busy")
        self.assert_error(*self.dry()[:2], 409, "busy")
        release.set()
        t.join(30)
        self.assertEqual(first, [200])
        self.assertEqual((len(runner.calls), runner.max_active), (1, 1))
        self.assertEqual(self.rep(kind="global", lang="es")[0], 200)

    def test_other_routes_keep_serving_while_a_job_runs(self):
        release = threading.Event()
        self.addCleanup(release.set)
        runner = FakeRunner(hook=lambda: (release.wait(30), OK_RESULT)[1])
        self.start_jobs(runner)
        t = threading.Thread(target=self.dry)
        t.start()
        self.assertTrue(self.wait_until(lambda: len(runner.calls) == 1))
        self.assertEqual(self.get("/api/state")[0], 200)
        self.assertEqual(self.get("/api/config")[0], 200)
        release.set()
        t.join(30)

    def test_the_lock_is_always_released(self):
        outcomes = [uj.JobResult(0, "a", "b", False, False), uj.JobResult(1, "a", "b", True, False),
                    uj.JobResult(1, "a", "b", False, True), uj.JobResult(None, "a", "b", False, False), None,
                    "raise"]
        self.start_jobs()
        for i, result in enumerate(outcomes):
            with self.subTest(i=i):
                def hook(result=result):
                    if result == "raise":
                        raise RuntimeError("x")
                    return result

                self.runner.hook = hook
                self.dry()
                self.assert_free_and_idle()
        self.runner.hook = None
        self.assertEqual(self.dry()[0], 200)
        self.assertEqual(len(self.runner.calls), len(outcomes) + 1)

    def test_a_worker_that_does_not_return_gives_504_and_the_server_keeps_serving(self):
        # Decision: se espera con join(plazo propio algo mayor que el de run_job). Si el hilo no vuelve: 504 job_hung,
        # el candado SIGUE tomado (nunca dos procesos hijos a la vez) y se abandona el hilo; se recupera SOLO cuando el
        # hilo termina (nunca por tiempo).
        release = threading.Event()
        self.addCleanup(release.set)
        runner = FakeRunner(hook=lambda: (release.wait(30), OK_RESULT)[1])
        self.start_jobs(runner)
        self.server.job_limits = {"dryrun": (0.05, 0.3), "report": (0.05, 0.3)}
        t0 = time.monotonic()
        status, obj, _ = self.dry()
        self.assert_error(status, obj, 504, "job_hung")
        self.assertLess(time.monotonic() - t0, 5)
        self.assertTrue(self.server.job_lock.locked())
        self.assertEqual(self.get("/api/state")[0], 200)
        self.assertEqual(self.get("/api/config")[0], 200)
        # mientras el hilo vive: 409 con el codigo del estado abandonado, sin lanzar un segundo proceso
        self.assert_error(*self.dry()[:2], 409, "job_hung_busy")
        self.assert_error(*self.rep(kind="global", lang="es")[:2], 409, "job_hung_busy")
        self.assertEqual(len(runner.calls), 1)
        # cuando el hilo vuelve, el candado se recupera y el siguiente trabajo corre
        release.set()
        thread = self.server.job_abandoned
        thread.join(10)
        self.assertFalse(thread.is_alive())
        status, obj, _ = self.dry()
        self.assertEqual((status, obj["ok"]), (200, True))
        self.assertEqual(len(runner.calls), 2)
        self.assertIsNone(self.server.job_abandoned)
        self.assert_free_and_idle()

    def test_the_abandoned_lock_never_expires_by_time_and_only_the_end_of_the_thread_frees_it(self):
        # Decision (fallar cerrado): un candado abandonado NO se recupera por plazo. Con el hilo vivo, 409 para siempre
        # y nunca dos ejecuciones a la vez; cuando el hilo termina, la siguiente peticion lo recupera.
        release = threading.Event()
        self.addCleanup(release.set)
        state = {"n": 0}

        def hook():
            state["n"] += 1
            if state["n"] == 1:
                release.wait(30)
            return OK_RESULT

        runner = FakeRunner(hook=hook)
        self.start_jobs(runner)
        self.assertFalse(hasattr(us, "ABANDON_LIMIT"))
        self.assertFalse(hasattr(self.server, "abandon_limit"))
        self.server.job_limits = {"dryrun": (0.05, 0.2), "report": (0.05, 0.2)}
        self.assert_error(*self.dry()[:2], 504, "job_hung")
        thread = self.server.job_abandoned
        for _ in range(3):
            time.sleep(0.4)  # mucho mas que el plazo propio (0,2 s): por tiempo no se recupera
            self.assertTrue(thread.is_alive())
            self.assert_error(*self.dry()[:2], 409, "job_hung_busy")
            self.assert_error(*self.rep(kind="global", lang="es")[:2], 409, "job_hung_busy")
        self.assertTrue(self.server.job_lock.locked())
        self.assertEqual((len(runner.calls), runner.max_active), (1, 1))
        release.set()
        thread.join(10)
        self.assertFalse(thread.is_alive())
        status, obj, _ = self.dry()  # el hilo termino: se recupera
        self.assertEqual((status, obj["ok"]), (200, True))
        self.assertEqual((len(runner.calls), runner.max_active), (2, 1))
        self.assertIsNone(self.server.job_abandoned)
        self.assert_free_and_idle()
        self.assertEqual(self.dry()[0], 200)

    def test_concurrent_recoveries_of_a_finished_abandoned_lock_let_only_one_through(self):
        # Varios hilos intentan recuperar a la vez un candado abandonado cuyo hilo ya termino: solo uno lo toma. El
        # "hilo" abandonado tarda un poco en responder is_alive() para ensanchar la ventana entre leer el estado y
        # liberar el candado: sin job_meta, dos recuperadores lo liberan y lo toman los dos.
        class SlowDone(object):
            def is_alive(self):
                time.sleep(0.02)
                return False

        self.start_jobs()
        for round_ in range(15):
            self.server.job_lock = threading.Lock()
            self.assertTrue(self.server.job_lock.acquire(False))
            self.server.job_abandoned = SlowDone()
            barrier = threading.Barrier(8)
            got, errors = [], []

            def attempt():
                try:
                    barrier.wait(10)
                    got.append(us._job_acquire(self.server))
                except BaseException as exc:
                    errors.append(type(exc).__name__)

            threads = [threading.Thread(target=attempt) for _ in range(8)]
            for t in threads:
                t.start()
            for t in threads:
                t.join(30)
            self.assertEqual(errors, [], round_)
            self.assertEqual(got.count(True), 1, "ronda %d: %r" % (round_, got))
            self.assertEqual(len(got), 8)
            self.assertIsNone(self.server.job_abandoned)

    def test_the_defaults_of_the_limits(self):
        self.start_jobs()
        self.assertEqual(self.server.job_limits["dryrun"], (uj.DRYRUN_TIMEOUT, uj.DRYRUN_TIMEOUT + us.JOB_MARGIN))
        self.assertEqual(self.server.job_limits["report"], (uj.REPORT_TIMEOUT, uj.REPORT_TIMEOUT + us.JOB_MARGIN))
        self.assertGreater(us.JOB_MARGIN, 0)
        self.assertGreaterEqual(us.JOB_MARGIN, 15)  # run_job espera hasta 5 s tres veces tras matar el arbol

    def test_a_hung_worker_leaves_no_orphan_process(self):
        # Ejecutor que lanza el run_job real (un python que duerme 600 s con plazo de 1,5 s) y despues no vuelve. El
        # servidor responde 504 antes de que el proceso muera; run_job lo mata por su plazo aunque el hilo se abandone.
        release = threading.Event()
        self.addCleanup(release.set)
        pidfile = os.path.join(tempfile.mkdtemp(prefix="synclayer-test-ui-"), "pid.txt")
        self.addCleanup(shutil.rmtree, os.path.dirname(pidfile), True)
        code = "import os, time\nopen(%r, 'w').write(str(os.getpid()))\ntime.sleep(600)\n" % pidfile
        pids = []

        def kill(pid):
            if os.name == "nt":
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)], stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL, timeout=30)
            else:
                try:
                    os.kill(pid, 9)
                except OSError:
                    pass

        def hook():
            result = uj.run_job([sys.executable, "-B", "-c", code], 1.5, 1 << 20, cwd=self.base)
            release.wait(30)
            return result

        runner = FakeRunner(hook=hook)
        self.start_jobs(runner)
        self.server.job_limits = {"dryrun": (1.5, 0.4), "report": (1.5, 0.4)}
        self.assert_error(*self.dry()[:2], 504, "job_hung")
        self.assertTrue(self.wait_until(lambda: os.path.exists(pidfile) and os.path.getsize(pidfile) > 0, 20))
        with open(pidfile) as f:
            pid = int(f.read())
        pids.append(pid)
        self.addCleanup(kill, pid)
        self.assertTrue(tuj.wait_dead(pid, 30), "el proceso hijo sigue vivo tras abandonar el hilo")
        release.set()
        self.server.job_abandoned.join(30)
        runner.hook = lambda: OK_RESULT  # el siguiente trabajo ya no lanza otro proceso
        self.assertEqual(self.dry()[0], 200)
        self.assertEqual(len(runner.calls), 2)


# ---- de punta a punta con procesos reales

REAL_POWERSHELL = us.resolve_powershell()[0]
NO_REAL_POWERSHELL = "no hay Windows PowerShell en su ruta fija: la prueba real de -DryRun se omite"


def tree_snapshot(path):
    return tuj.snapshot(path)


def repo_snapshot():
    """(ruta relativa, tamano, mtime_ns) de cada archivo del repositorio salvo .git y __pycache__: los hijos corren con
    el repositorio como cwd y no deben escribir nada ahi."""
    out = []
    for folder, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d not in (".git", "__pycache__")]
        for name in files:
            path = os.path.join(folder, name)
            try:
                info = os.lstat(path)
            except OSError:
                continue
            out.append((os.path.relpath(path, ROOT), info.st_size, info.st_mtime_ns))
    return sorted(out)


@unittest.skipUnless(REAL_POWERSHELL, NO_REAL_POWERSHELL)
class RealDryRunEndToEnd(JobCase):
    CLIENT_TIMEOUT = 60  # procesos reales: la suite cargada tarda mas que los 10 s de las demas pruebas

    def setUp(self):
        super().setUp()
        self.base = tempfile.mkdtemp(prefix="synclayer-test-ui-")
        self.addCleanup(shutil.rmtree, self.base, True)
        self.src = os.path.join(self.base, "origen")
        self.dest = os.path.join(self.base, "destino")
        os.makedirs(self.src)
        os.makedirs(self.dest)
        shutil.copyfile(INSTALL, os.path.join(self.src, "install.ps1"))
        shutil.copyfile(os.path.join(ROOT, "install-manifest.json"), os.path.join(self.src, "install-manifest.json"))
        for rel in pr.managed_paths():
            dest = os.path.join(self.src, *rel.split("/"))
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            shutil.copyfile(os.path.join(ROOT, *rel.split("/")), dest)
        panels = us._panels(None, None, REAL_POWERSHELL, None)
        self.start_api(target=self.dest, powershell=REAL_POWERSHELL, panels=panels)
        self.server.scripts["install"] = os.path.join(self.src, "install.ps1")

    def test_case34_real_dryrun_writes_nothing_and_comes_back_as_json_text(self):
        before = {"src": tree_snapshot(self.src), "dest": tree_snapshot(self.dest)}
        repo_before = repo_snapshot()
        status, obj, _ = self.put("/api/dryrun", {})
        self.assertEqual(status, 200, obj)
        self.assertEqual(repo_snapshot(), repo_before, "el hijo escribio en la carpeta del repositorio (su cwd)")
        self.assertEqual((obj["ok"], obj["code"]), (True, 0), obj)
        rows = [l for l in obj["stdout"].splitlines() if l.startswith("NUEVO")]
        self.assertEqual(len(rows), len(pr.managed_paths()), obj["stdout"])
        self.assertIs(obj["cut"], False)
        self.assertEqual({"src": tree_snapshot(self.src), "dest": tree_snapshot(self.dest)}, before)
        self.assertEqual(os.listdir(self.dest), [])
        self.assert_free_and_idle()

    def test_case34_real_dryrun_with_an_invalid_config_returns_its_exit_code_as_it_is(self):
        with open(os.path.join(self.dest, CONFIG), "wb") as f:
            f.write(b'{"level": 9}\n')
        before = {"src": tree_snapshot(self.src), "dest": tree_snapshot(self.dest)}
        status, obj, _ = self.put("/api/dryrun", {})
        self.assertEqual((status, obj["ok"], obj["code"]), (200, True, 1), obj)
        self.assertIn("level debe ser un entero de 1 a 5", obj["stderr"])
        self.assertEqual({"src": tree_snapshot(self.src), "dest": tree_snapshot(self.dest)}, before)


class RealReportEndToEnd(JobCase):
    CLIENT_TIMEOUT = 60  # procesos reales: la suite cargada tarda mas que los 10 s de las demas pruebas

    def setUp(self):
        super().setUp()
        self.base = tempfile.mkdtemp(prefix="synclayer-test-ui-")
        self.addCleanup(shutil.rmtree, self.base, True)
        self.tree = usyn.Tree(self.base)
        self.project = os.path.join(self.base, "mi proyecto")
        os.makedirs(self.project)
        folder = usyn.folder_name_for(os.path.abspath(self.project))
        for i in range(2):
            self.tree.subagent(folder, "s1", "a%d" % i, [
                usyn.user("2026-03-05T10:00:00Z"),
                usyn.assistant("m%d" % i, "2026-03-05T10:00:%02dZ" % (i + 1)),
            ])
        panels = us._panels(self.tree.claude_dir, self.project, None, us.MSG_NO_POWERSHELL)
        self.start_api(claude_dir=self.tree.claude_dir, project_dir=self.project, panels=panels)

    def direct(self, kind, lang, window):
        cmd = [sys.executable, "-B", REPORT_SCRIPT, kind, "--claude-dir", self.tree.claude_dir]
        if kind == "project":
            cmd += ["--project-dir", self.project]
        cmd += ["--stdout", "--lang", lang] + window
        proc = subprocess.run(cmd, cwd=self.base, env=tuj.probe_env(self.home), stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=300)
        return proc.returncode, proc.stdout.decode("utf-8"), proc.stderr.decode("utf-8")

    def snaps(self):
        return {"claude": tree_snapshot(self.tree.claude_dir), "project": tree_snapshot(self.project),
                "home": tree_snapshot(self.home)}

    def test_case35_real_report_equals_the_direct_cli_and_writes_nothing(self):
        before = self.snaps()
        repo_before = repo_snapshot()
        for kind, lang in (("global", "es"), ("project", "en")):
            with self.subTest(kind=kind, lang=lang):
                status, obj, _ = self.put("/api/report", {"kind": kind, "lang": lang, "since": "2026-03-01",
                                                          "until": "2026-03-31"})
                self.assertEqual((status, obj["ok"], obj["code"]), (200, True, 0), obj)
                code, out, err = self.direct(kind, lang, ["--since", "2026-03-01", "--until", "2026-03-31"])
                self.assertEqual(code, 0, err)
                self.assertEqual(obj["stdout"], out)
                self.assertEqual(obj["stderr"], err)
                self.assertTrue(obj["stdout"].startswith("<!-- synclayer-usage-report v1 -->"))
                self.assertIs(obj["cut"], False)
        status, obj, _ = self.put("/api/report", {"kind": "global", "lang": "en", "all": True})
        self.assertEqual((status, obj["code"]), (200, 0), obj)
        self.assertEqual(self.snaps(), before)
        self.assertEqual(repo_snapshot(), repo_before, "el hijo escribio en la carpeta del repositorio (su cwd)")
        self.assertFalse(os.path.exists(os.path.join(self.project, ".synclayer")))
        self.assert_free_and_idle()


# ---- estaticas de T7


class JobStatic(unittest.TestCase):
    def test_the_new_error_codes_are_in_the_closed_list(self):
        for code in ("panel_disabled", "invalid_claude_dir", "invalid_project_dir", "invalid_path", "bad_kind",
                     "bad_lang", "bad_date", "bad_all", "bad_window", "job_timeout", "job_hung", "job_hung_busy",
                     "output_truncated", "job_failed"):
            self.assertIn(code, us.ERROR_CODES)
        self.assertEqual(len(us.ERROR_CODES), len(set(us.ERROR_CODES)))

    def test_ui_server_only_spawns_through_run_job(self):
        text = tus.read_text(SERVER_FILE)
        self.assertEqual(tuj.shell_problems(text), [])
        tree = ast.parse(text)
        names = [n.id for n in ast.walk(tree) if isinstance(n, ast.Name) and n.id == "run_job"]
        self.assertEqual(len(names), 1, "run_job solo es el ejecutor por defecto")
        called = set(n.func.id for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name))
        self.assertIn("build_dryrun_argv", called)
        self.assertIn("build_report_argv", called)
        for bad in ("shell=True", "os.system", "os.popen", "startfile", "Popen", "subprocess"):
            self.assertNotIn(bad, text)

    def test_the_env_is_never_the_process_environment_as_it_is(self):
        text = tus.read_text(SERVER_FILE)
        tree = ast.parse(text)
        for node in ast.walk(tree):
            if isinstance(node, ast.keyword) and node.arg == "env":
                self.assertNotIsInstance(node.value, ast.Constant)  # env=None heredaria PYTHONPATH y PSModulePath
                self.assertNotEqual(ast.dump(node.value), ast.dump(ast.parse("os.environ", mode="eval").body))

    def test_the_default_limits_are_the_ones_of_the_plan(self):
        self.assertEqual((uj.DRYRUN_TIMEOUT, uj.REPORT_TIMEOUT, uj.MAX_STREAM_BYTES), (120, 900, 16 * 1024 * 1024))
        # PATH no se hereda: _job_env lo arma aparte, asi que no debe estar en la lista de nombres heredados.
        self.assertNotIn("PATH", [n.upper() for n in us.JOB_ENV_NAMES])
        # Defensa en profundidad: esta prueba estatica solo mira la lista de nombres; el comportamiento real del entorno
        # (nada heredado fuera de la lista, PATH propio) lo fija test_case34_the_job_env_is_minimal_and_explicit.
        for banned in ("PYTHONPATH", "PYTHONHOME", "PSModulePath", "BROWSER"):
            self.assertNotIn(banned.upper(), [n.upper() for n in us.JOB_ENV_NAMES])


if __name__ == "__main__":
    unittest.main()
