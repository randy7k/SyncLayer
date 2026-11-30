"""Pruebas de la API de configuracion de la UI local (Fase 7, T6): casos 31, 32, 33 y 36 del plan
docs/plans/2026-11-30-fase7-ui-local.md (secciones 3.4, 3.5 y 3.6).

El servidor se levanta en 127.0.0.1, puerto 0, dentro de un hilo y se cierra siempre. El destino es siempre una
carpeta temporal y HOME y USERPROFILE tambien: nunca se toca el ~/.claude real ni se crea nada en el repositorio. El
caso 33 lanza install.ps1 (copiado a un origen temporal) con -DryRun y se salta sin powershell.exe. Solo biblioteca
estandar.
"""

import ast
import hashlib
import inspect
import io
import json
import os
import shutil
import sys
import tempfile
import threading
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import names as nm  # noqa: E402
import plans_ref as pr  # noqa: E402
import test_ui_server as tus  # noqa: E402
import ui_config as uc  # noqa: E402
import ui_jobs as uj  # noqa: E402
import ui_server as us  # noqa: E402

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
        env = mock.patch.dict(os.environ, {"HOME": home, "USERPROFILE": home})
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


if __name__ == "__main__":
    unittest.main()
