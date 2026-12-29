"""Pruebas de synclayer/launcher.py, Fase 8 T9 (solo biblioteca estandar).

Casos del plan docs/plans/2026-12-01-fase8-comandos-sl.md, seccion 3.11: caso-39 (puntero y clon invalidos: exit 1 con
mensaje fijo, sin rutas y sin lanzar nada), 40 (argumentos fuera del alfabeto: exit 2 sin eco y sin lanzar nada), caso-41
(version de T9: el lanzador se COPIA a mano a un destino temporal, con un puntero sintetico que apunta al clon real;
la version completa de T11, Case41InstalledEndToEnd, lo instala con install.ps1) y 49 (--cwd con espacios, comilla simple y caracteres no ASCII llega
intacto). Cada prueba usa destinos, HOME y USERPROFILE temporales y nunca toca ~/.claude. El archivo es ASCII y no lleva
ningun nombre de agente como literal (salen de names). La garantia de "no lanza nada" se prueba con un clon falso que
deja un registro si se ejecuta, y en proceso con subprocess.run parchado (con control de mutacion).
"""

import ast
import datetime
import hashlib
import importlib.util
import io
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import types
import unicodedata
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
LAUNCHER = os.path.join(ROOT, "synclayer", "launcher.py")
INSTALL = os.path.join(ROOT, "install.ps1")
sys.path.insert(0, HERE)
sys.path.insert(0, TOOLS)

import managed_ref as mr  # noqa: E402
import names as nm  # noqa: E402
import product_ref as pr  # noqa: E402
import sl_cli  # noqa: E402
import sl_product as sp  # noqa: E402
import ui_config  # noqa: E402
import usage_synth as us  # noqa: E402

BS = chr(92)
POWERSHELL = shutil.which("powershell")
NO_POWERSHELL = "no hay powershell.exe en el PATH: la prueba real con install.ps1 se omite"
ROLE = nm.ROLES[0]
TOKEN = "0123456789ab"
LIST_ID = "0123456789abcdef01234567"   # un id de lista de Trello: 24 hex en minuscula
RECORD = "record.json"

FAKE_SL_CLI = '''\
import json, os, sys
here = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(here, "record.json"), "w", encoding="ascii") as f:
    json.dump({"argv": sys.argv[1:], "cwd": os.getcwd(), "env": sorted(os.environ), "executable": sys.executable,
               "flags_isolated": sys.flags.isolated}, f)
sys.stdout.buffer.write(b"hola\\n")
sys.stderr.buffer.write(b"err\\n")
sys.exit(7)
'''


def load_launcher():
    """El modulo del lanzador cargado por ruta. Restaura sys.tracebacklimit (el modulo lo pone en 0 al cargar)."""
    saved = getattr(sys, "tracebacklimit", None)
    spec = importlib.util.spec_from_file_location("sl_launcher_under_test", LAUNCHER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    if saved is None:
        try:
            del sys.tracebacklimit
        except AttributeError:
            pass
    else:
        sys.tracebacklimit = saved
    return module


L = load_launcher()


def mutant_module(old, new):
    """El lanzador con UN reemplazo exacto en su texto, cargado como modulo aparte (control de mutacion: la prueba que lo
    recibe debe fallar con el mutante). Restaura sys.tracebacklimit."""
    base = read_lf(LAUNCHER).decode("ascii")
    if base.count(old) != 1:
        raise AssertionError("el texto a mutar no aparece exactamente una vez: %r" % old)
    saved = getattr(sys, "tracebacklimit", None)
    module = types.ModuleType("sl_launcher_mutant")
    module.__file__ = LAUNCHER
    try:
        exec(compile(base.replace(old, new), LAUNCHER, "exec"), module.__dict__)
    finally:
        if saved is None:
            try:
                del sys.tracebacklimit
            except AttributeError:
                pass
        else:
            sys.tracebacklimit = saved
    return module


def TBDOT(node):
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        parts.append(node.id)
        return ".".join(reversed(parts))
    return None


def traceback_guard_problems(text):
    """Verificador estatico: tras los imports (y el docstring) la primera sentencia debe ser
    `if __name__ == "__main__":` con `sys.tracebacklimit = 0` como unica sentencia; ninguna otra asignacion al limite."""
    tree = ast.parse(text)
    body = [n for n in tree.body if not (isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant))]
    problems = []
    index = 0
    while index < len(body) and isinstance(body[index], (ast.Import, ast.ImportFrom)):
        index += 1
    guard = body[index] if index < len(body) else None
    ok = (isinstance(guard, ast.If) and not guard.orelse and isinstance(guard.test, ast.Compare)
          and isinstance(guard.test.left, ast.Name) and guard.test.left.id == "__name__"
          and len(guard.test.ops) == 1 and isinstance(guard.test.ops[0], ast.Eq)
          and len(guard.test.comparators) == 1 and isinstance(guard.test.comparators[0], ast.Constant)
          and guard.test.comparators[0].value == "__main__"
          and len(guard.body) == 1 and isinstance(guard.body[0], ast.Assign)
          and len(guard.body[0].targets) == 1 and TBDOT(guard.body[0].targets[0]) == "sys.tracebacklimit"
          and isinstance(guard.body[0].value, ast.Constant) and type(guard.body[0].value.value) is int
          and guard.body[0].value.value == 0)
    if not ok:
        problems.append("falta el guardia de __main__ con sys.tracebacklimit = 0 tras los imports")
    assigns = [n for n in ast.walk(tree) if isinstance(n, ast.Assign) and any(TBDOT(t) == "sys.tracebacklimit"
                                                                                for t in n.targets)]
    if len(assigns) != 1:
        problems.append("debe haber exactamente una asignacion a sys.tracebacklimit")
    return problems


def write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data if isinstance(data, bytes) else data.encode("utf-8"))


def read(path):
    with open(path, "rb") as f:
        return f.read()


def read_lf(path):
    """Los bytes de un archivo del repo con CRLF convertido a LF: con core.autocrlf el arbol de trabajo puede estar en CRLF y
    las pruebas que mutan o comparan texto deben ver el mismo texto en ambos casos."""
    return read(path).replace(b"\r\n", b"\n")


def tree_hash(folder):
    out = {}
    for base, dirs, files in os.walk(folder):
        for d in dirs:
            out[os.path.relpath(os.path.join(base, d), folder)] = "<dir>"
        for f in files:
            out[os.path.relpath(os.path.join(base, f), folder)] = hashlib.sha256(read(os.path.join(base, f))).hexdigest()
    return out


def pointer_bytes(source, schema=1):
    return (json.dumps({"schema": schema, "source": source}, indent=2) + "\n").encode("ascii")


def make_junction(link, target):
    proc = subprocess.run(["cmd", "/c", "mklink", "/J", link, target], stdin=subprocess.DEVNULL,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)
    return proc.returncode == 0


class Base(unittest.TestCase):
    """Un destino temporal con el lanzador copiado a <destino>/synclayer/launcher.py y un clon FALSO (sl_cli que deja un
    registro) con el puntero sintetico apuntando a el."""

    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="sl-launcher-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.claude = os.path.join(self.tmp, "claude")
        self.launcher = os.path.join(self.claude, "synclayer", "launcher.py")
        write(self.launcher, read_lf(LAUNCHER))
        self.clone = os.path.join(self.tmp, "clone")
        write(os.path.join(self.clone, "tools", "sl_cli.py"), FAKE_SL_CLI)
        write(os.path.join(self.clone, "install.ps1"), "# falso\n")
        self.record = os.path.join(self.clone, "tools", RECORD)
        self.pointer = os.path.join(self.claude, "synclayer-source.json")
        self.home = os.path.join(self.tmp, "home")
        os.makedirs(self.home)
        self.work = os.path.join(self.tmp, "work")
        os.makedirs(self.work)

    def point_to(self, source):
        write(self.pointer, pointer_bytes(source))

    def env(self, extra=None):
        env = dict(os.environ)
        env["HOME"] = self.home
        env["USERPROFILE"] = self.home
        env.update(extra or {})
        return env

    def launch(self, args, cwd=None, env=None, launcher=None):
        proc = subprocess.run([sys.executable, "-I", "-B", launcher or self.launcher] + list(args),
                              cwd=cwd or self.work, env=env or self.env(), stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120)
        return proc.returncode, proc.stdout.decode("utf-8"), proc.stderr.decode("utf-8")

    def record_data(self):
        return json.loads(read(self.record).decode("ascii"))

    def run_main(self, mod, args, run_result=0, run_effect=None):
        """main del modulo `mod` en proceso con subprocess.run parchado: (codigo, stderr, mock)."""
        buf = io.TextIOWrapper(io.BytesIO(), encoding="utf-8")
        fake = mock.Mock(return_value=mock.Mock(returncode=run_result), side_effect=run_effect)
        with mock.patch.object(mod.subprocess, "run", fake), mock.patch.object(sys, "stderr", buf):
            code = mod.main(args, here=self.launcher)
        buf.flush()
        return code, buf.buffer.getvalue().decode("utf-8"), fake

    def call_main(self, args, run_result=0, run_effect=None):
        """main en proceso con subprocess.run parchado: (codigo, stderr, mock)."""
        return self.run_main(L, args, run_result, run_effect)

    def assert_fixed_failure(self, code, out, err, message, expected_code):
        self.assertEqual(code, expected_code, (out, err))
        self.assertEqual(out, "")
        self.assertEqual(err, message + "\n")
        for private in (self.tmp, self.clone, self.claude, os.path.dirname(self.tmp)):
            self.assertNotIn(private.lower(), err.lower())
        self.assertFalse(os.path.exists(self.record), "se lanzo sl_cli")


class Case39PointerAndClone(Base):
    """Caso-39: sin puntero, ilegible, de mas de 64 KiB, clave de mas, source relativo, UNC o con control, enlace, clon
    sin tools/sl_cli.py: exit 1 con mensaje fijo, sin rutas y sin lanzar nada."""

    def refuse(self, message=L.MSG_POINTER):
        code, out, err = self.launch(["status"])
        self.assert_fixed_failure(code, out, err, message, 1)
        code, err2, fake = self.call_main(["status"])
        self.assertEqual((code, err2), (1, message + "\n"))
        fake.assert_not_called()

    def test_no_pointer(self):
        self.refuse()

    def test_pointer_is_a_folder(self):
        os.makedirs(self.pointer)
        self.refuse()

    def test_pointer_too_big(self):
        base = pointer_bytes(self.clone)
        self.assertEqual(base[-2:], b"}\n")
        pad = b" " * (65537 - len(base))
        write(self.pointer, base[:-2] + pad + base[-2:])
        self.assertGreater(len(read(self.pointer)), 65536)
        self.refuse()

    def test_pointer_exactly_at_the_limit_is_read(self):
        base = pointer_bytes(self.clone)
        pad = b" " * (65536 - len(base))
        write(self.pointer, base[:-2] + pad + base[-2:])
        self.assertEqual(len(read(self.pointer)), 65536)
        code, _out, err = self.launch(["status"])
        self.assertEqual((code, err), (7, "err\n"))

    def test_bad_forms(self):
        good = json.dumps({"schema": 1, "source": self.clone})
        cases = {
            "extra key": json.dumps({"schema": 1, "source": self.clone, "x": 1}),
            "missing source": '{"schema": 1}',
            "missing schema": json.dumps({"source": self.clone}),
            "schema 2": json.dumps({"schema": 2, "source": self.clone}),
            "schema text": json.dumps({"schema": "1", "source": self.clone}),
            "schema bool": '{"schema": true, "source": %s}' % json.dumps(self.clone),
            "schema float": '{"schema": 1.0, "source": %s}' % json.dumps(self.clone),
            "source number": '{"schema": 1, "source": 5}',
            "source null": '{"schema": 1, "source": null}',
            "source list": '{"schema": 1, "source": [%s]}' % json.dumps(self.clone),
            "duplicate key": '{"schema": 1, "source": %s, "source": %s}' % (json.dumps(self.clone),
                                                                           json.dumps(self.clone)),
            "nan": '{"schema": NaN, "source": %s}' % json.dumps(self.clone),
            "not an object": "[1]",
            "empty": "",
            "garbage": "no es json",
            "truncated": good[:-3],
        }
        for name, text in cases.items():
            with self.subTest(case=name):
                write(self.pointer, text.encode("ascii"))
                self.refuse()
        for name, raw in (("invalid utf-8", b'{"schema": 1, "source": "\xff"}'),
                          ("bom", b"\xef\xbb\xbf" + good.encode("ascii"))):
            with self.subTest(case=name):
                write(self.pointer, raw)
                self.refuse()

    def test_pointer_as_a_symlink(self):
        real = os.path.join(self.tmp, "real-pointer.json")
        write(real, pointer_bytes(self.clone))
        try:
            os.symlink(real, self.pointer)
        except (OSError, NotImplementedError):
            self.skipTest("no se puede crear un enlace simbolico sin privilegio")
        self.refuse()

    def test_a_pointer_whose_identity_changes_after_the_open_is_refused(self):
        self.point_to(self.clone)
        real_fstat = os.fstat

        def other_identity(fd):
            info = tuple(real_fstat(fd))
            return os.stat_result((info[0], info[1] + 1) + info[2:])

        def outcome(mod):
            with mock.patch.object(mod.os, "fstat", side_effect=other_identity):
                return self.run_main(mod, ["status"])
        code, err, fake = outcome(L)
        self.assertEqual((code, err), (1, L.MSG_POINTER + "\n"))
        fake.assert_not_called()
        mutant = mutant_module(" or not os.path.samestat(before, info)", "")
        self.assertEqual(outcome(mutant)[0], 0)

    def test_a_pointer_that_is_a_link_is_refused_without_privilege(self):
        """Equivalente de la prueba con enlace simbolico real (que se salta sin privilegio): os.lstat devuelve un modo
        de enlace simbolico o el atributo de punto de reanalisis para el puntero."""
        self.point_to(self.clone)
        real_lstat = os.lstat
        fakes = {"symlink mode": types.SimpleNamespace(st_mode=stat.S_IFLNK | 0o777, st_file_attributes=0),
                 "reparse attribute": types.SimpleNamespace(st_mode=stat.S_IFREG | 0o644, st_file_attributes=0x400)}

        def outcome(mod, fake_info):
            def lstat(path, *a, **k):
                if os.path.normcase(path) == os.path.normcase(self.pointer):
                    return fake_info
                return real_lstat(path, *a, **k)
            with mock.patch.object(mod.os, "lstat", side_effect=lstat):
                return self.run_main(mod, ["status"])
        for name, fake_info in fakes.items():
            with self.subTest(case=name):
                code, err, fake = outcome(L, fake_info)
                self.assertEqual((code, err), (1, L.MSG_POINTER + "\n"))
                fake.assert_not_called()
        mutant = mutant_module("if _is_link(before) or not stat.S_ISREG(before.st_mode):",
                               "if not stat.S_ISREG(before.st_mode):")
        self.assertNotEqual(outcome(mutant, fakes["reparse attribute"])[0:2], (1, L.MSG_POINTER + "\n"))

    def test_invalid_sources(self):
        cases = {
            "relative": "clone",
            "relative with dots": ".." + BS + "clone",
            "empty": "",
            "unc": BS + BS + "srv" + BS + "share" + BS + "clone",
            "unc slashes": "//srv/share/clone",
            "device prefix": BS + BS + "?" + BS + "C:" + BS + "x",
            "device unc": BS + BS + "?" + BS + "UNC" + BS + "srv" + BS + "share",
            "dot device": BS + BS + "." + BS + "C:" + BS + "x",
            "drive without slash": "C:clone",
            "drive with slash": "C:/clone",
            "control": self.clone + chr(1),
            "newline": self.clone + chr(10),
            "nul": self.clone + chr(0),
            "del": self.clone + chr(127),
            "c1": self.clone + chr(0x85),
            "line separator": self.clone + chr(0x2028),
            "paragraph separator": self.clone + chr(0x2029),
            "bidi": self.clone + chr(0x202E),
            "zero width": self.clone + chr(0x200B),
            "zwnj": self.clone + chr(0x200C),
            "zwj": self.clone + chr(0x200D),
            "soft hyphen": self.clone + chr(0xAD),
            "private use": self.clone + chr(0xE000),
            "unassigned": self.clone + chr(0x0378),
            "lone surrogate": self.clone + chr(0xD800),
            "variation selector": self.clone + chr(0xFE0F),
            "supplementary tag": self.clone + chr(0xE0001),
            "supplementary variation selector": self.clone + chr(0xE0100),
            "combining grapheme joiner": self.clone + chr(0x034F),
            "plane 15 private use": self.clone + chr(0xF0000),
            "trailing dot": self.clone + ".",
            "trailing space": self.clone + " ",
            "dot component": self.clone + BS + "." + BS + "x",
            "dotdot component": self.clone + BS + ".." + BS + "clone",
            "stream": self.clone + ":stream",
            "wildcard": self.clone + "*",
            "missing folder": self.clone + "-no-existe",
            "a file": os.path.join(self.clone, "install.ps1"),
        }
        strict_only = {"line separator", "paragraph separator", "private use", "unassigned", "lone surrogate",
                       "variation selector", "supplementary variation selector", "combining grapheme joiner",
                       "plane 15 private use", "stream", "wildcard"}
        for name, source in cases.items():
            with self.subTest(case=name):
                self.point_to(source)
                if name == "a file":
                    message = L.MSG_CLONE
                elif name in strict_only:
                    message = L.MSG_SOURCE_STRICT
                else:
                    message = L.MSG_SOURCE
                self.refuse(message)

    def test_clone_without_the_command(self):
        os.remove(os.path.join(self.clone, "tools", "sl_cli.py"))
        self.point_to(self.clone)
        self.refuse(L.MSG_CLONE)

    def test_clone_command_is_a_folder(self):
        os.remove(os.path.join(self.clone, "tools", "sl_cli.py"))
        os.makedirs(os.path.join(self.clone, "tools", "sl_cli.py"))
        self.point_to(self.clone)
        self.refuse(L.MSG_CLONE)

    def test_clone_without_the_installer(self):
        os.remove(os.path.join(self.clone, "install.ps1"))
        self.point_to(self.clone)
        self.refuse(L.MSG_CLONE)

    def test_clone_without_tools(self):
        shutil.rmtree(os.path.join(self.clone, "tools"))
        self.point_to(self.clone)
        self.refuse(L.MSG_CLONE)

    def test_clone_command_as_a_symlink(self):
        real = os.path.join(self.tmp, "otro-sl-cli.py")
        write(real, FAKE_SL_CLI)
        os.remove(os.path.join(self.clone, "tools", "sl_cli.py"))
        try:
            os.symlink(real, os.path.join(self.clone, "tools", "sl_cli.py"))
        except (OSError, NotImplementedError):
            self.skipTest("no se puede crear un enlace simbolico sin privilegio")
        self.point_to(self.clone)
        self.refuse(L.MSG_CLONE)

    @unittest.skipUnless(os.name == "nt", "los puntos de reanalisis son de Windows")
    def test_junction_as_the_clone_or_as_a_parent_component(self):
        link = os.path.join(self.tmp, "enlace")
        if not make_junction(link, self.clone):
            self.skipTest("no se pudo crear la junction")
        self.addCleanup(os.rmdir, link)
        for source in (link, link + BS):
            with self.subTest(source=source.replace(self.tmp, "<tmp>")):
                self.point_to(source)
                self.refuse(L.MSG_SOURCE_STRICT)
        self.point_to(os.path.join(link, "tools", ".."))   # componente '..': tambien rechazado por el texto
        self.refuse(L.MSG_SOURCE)
        inner = os.path.join(self.tmp, "arriba")
        os.makedirs(inner)
        parent_link = os.path.join(inner, "j")
        if make_junction(parent_link, self.tmp):
            self.addCleanup(os.rmdir, parent_link)
            self.point_to(os.path.join(parent_link, "clone"))
            self.refuse(L.MSG_SOURCE_STRICT)

    @unittest.skipUnless(os.name == "nt", "los puntos de reanalisis son de Windows")
    def test_junction_inside_the_clone(self):
        tools = os.path.join(self.clone, "tools")
        moved = os.path.join(self.tmp, "tools-real")
        os.rename(tools, moved)
        if not make_junction(tools, moved):
            os.rename(moved, tools)
            self.skipTest("no se pudo crear la junction")
        self.addCleanup(os.rmdir, tools)
        self.point_to(self.clone)
        self.refuse(L.MSG_CLONE)

    RESOLVED = (
        (BS + BS + "srv" + BS + "share" + BS + "clone", "source"),
        (BS + BS + "?" + BS + "UNC" + BS + "srv" + BS + "s", "source"),
        (BS + BS + "?" + BS + "C:" + BS + "clone", "source"),
        (BS + BS + "." + BS + "C:" + BS + "clone", "source"),
        ("C:" + BS + "clone" + chr(0x2028), "source_strict"),
        ("C:" + BS + "clone.", "source"),
    )

    def resolved_outcome(self, mod, resolved):
        """El motivo con que resolve_source rechaza un realpath que cambia el texto, con la unidad y los componentes
        aislados (aceptan todo): solo queda la capa del texto resuelto. None si lo acepta."""
        with mock.patch.object(mod, "_drive_problem", return_value=False), \
                mock.patch.object(mod, "_walk_problem", return_value=False), \
                mock.patch.object(mod.os.path, "realpath", return_value=resolved):
            try:
                mod.resolve_source(self.clone)
            except mod.LauncherError as exc:
                return exc.reason
        return None

    def test_a_resolved_path_that_turns_unc_or_device_is_refused_by_the_text_layer_alone(self):
        for resolved, reason in self.RESOLVED:
            with self.subTest(resolved=resolved):
                self.assertEqual(self.resolved_outcome(L, resolved), reason)
        self.point_to(self.clone)
        with mock.patch.object(L.os.path, "realpath", return_value=self.RESOLVED[0][0]):
            code, err, fake = self.call_main(["status"])
        self.assertEqual((code, err), (1, L.MSG_SOURCE + "\n"))
        fake.assert_not_called()

    def test_control_of_mutation_dropping_the_text_check_of_the_resolved_path_is_caught(self):
        mutant = mutant_module("    _refuse(_text_reason(real))\n", "")
        for resolved, _reason in self.RESOLVED:
            with self.subTest(resolved=resolved):
                self.assertIsNone(self.resolved_outcome(mutant, resolved))

    def test_a_realpath_failure_is_refused(self):
        self.point_to(self.clone)
        with mock.patch.object(L.os.path, "realpath", side_effect=OSError("x")):
            code, err, fake = self.call_main(["status"])
        self.assertEqual((code, err), (1, L.MSG_SOURCE + "\n"))
        fake.assert_not_called()

    @unittest.skipUnless(os.name == "nt", "GetDriveTypeW es de Windows")
    def test_drive_types(self):
        """Solo DRIVE_FIXED (3) se acepta. 1 (letra inexistente) y 4 (red) los rechaza tambien el instalador: mensaje
        generico; el resto (0 desconocida, 2, 5, 6 y una consulta que falla), el estricto del lanzador."""
        self.point_to(self.clone)
        expected = {0: L.MSG_SOURCE_STRICT, 1: L.MSG_SOURCE, 2: L.MSG_SOURCE_STRICT, 3: None,
                    4: L.MSG_SOURCE, 5: L.MSG_SOURCE_STRICT, 6: L.MSG_SOURCE_STRICT, 7: L.MSG_SOURCE_STRICT}
        for kind, message in expected.items():
            with self.subTest(kind=kind):
                with mock.patch("ctypes.windll", create=True) as windll:
                    windll.kernel32.GetDriveTypeW.return_value = kind
                    code, err, fake = self.call_main(["status"])
                if message is not None:
                    self.assertEqual((code, err), (1, message + "\n"))
                    fake.assert_not_called()
                else:
                    self.assertEqual((code, err), (0, ""))
                    fake.assert_called_once()
        with mock.patch("ctypes.windll", create=True) as windll:
            windll.kernel32.GetDriveTypeW.side_effect = OSError("x")
            code, err, fake = self.call_main(["status"])
        self.assertEqual((code, err), (1, L.MSG_SOURCE_STRICT + "\n"))
        fake.assert_not_called()

    def test_the_two_rejection_groups_have_distinct_fixed_messages(self):
        self.assertNotEqual(L.MSG_SOURCE, L.MSG_SOURCE_STRICT)
        for message in (L.MSG_SOURCE, L.MSG_SOURCE_STRICT):
            self.assertTrue(message.isascii())
        self.assertIn("enlace", L.MSG_SOURCE_STRICT)
        self.assertIn("reanalisis", L.MSG_SOURCE_STRICT)
        self.assertIn("caracteres no admitidos", L.MSG_SOURCE_STRICT)
        self.assertIn("mueve el clon", L.MSG_SOURCE_STRICT)
        self.assertNotIn("mueve", L.MSG_SOURCE)

    @unittest.skipUnless(os.name == "nt", "la definicion es de rutas de Windows")
    def test_text_reasons_split_the_installer_group_from_the_launcher_only_group(self):
        for s in LAUNCHER_STRICT_TEXTS:
            with self.subTest(strict=s):
                self.assertEqual(L._text_reason(s), "source_strict")
                self.assertTrue(L.source_text_problem(s))
        for s in SOURCE_BAD + INSTALLER_CF_TEXTS:
            with self.subTest(both=s):
                self.assertEqual(L._text_reason(s), "source")
                self.assertTrue(L.source_text_problem(s))
        for s in SOURCE_GOOD:
            with self.subTest(good=s):
                self.assertIsNone(L._text_reason(s))
                self.assertFalse(L.source_text_problem(s))

    def test_a_missing_component_is_the_generic_message_and_a_link_is_the_strict_one(self):
        self.assertEqual(L._walk_problem(os.path.join(self.tmp, "no-existe")), "source")
        self.assertFalse(L._walk_problem(self.clone))
        real = os.lstat
        fake_link = types.SimpleNamespace(st_mode=stat.S_IFDIR | 0o755, st_file_attributes=0x400)

        def lstat(path, *a, **k):
            if os.path.normcase(path) == os.path.normcase(self.clone):
                return fake_link
            return real(path, *a, **k)
        with mock.patch.object(L.os, "lstat", side_effect=lstat):
            self.assertEqual(L._walk_problem(self.clone), "source_strict")

    def test_the_drive_is_asked_before_any_component_is_walked(self):
        def order(mod):
            calls = []
            with mock.patch.object(mod, "_drive_problem", side_effect=lambda p: calls.append(("drive", p)) or False), \
                    mock.patch.object(mod, "_walk_problem", side_effect=lambda p: calls.append(("walk", p)) or False):
                mod.resolve_source(self.clone)
            return calls
        calls = order(L)
        self.assertEqual([k for k, _p in calls], ["drive", "walk", "drive", "walk"])
        self.assertEqual(calls[0][1], self.clone)
        self.assertEqual(calls[1][1], self.clone)
        mutant = mutant_module("    _refuse(_drive_problem(path))\n    _refuse(_walk_problem(path))\n",
                               "    _refuse(_walk_problem(path))\n    _refuse(_drive_problem(path))\n")
        self.assertEqual([k for k, _p in order(mutant)][:2], ["walk", "drive"])

    @unittest.skipUnless(os.name == "nt", "GetDriveTypeW es de Windows")
    def test_a_network_drive_is_refused_before_a_single_lstat(self):
        """Con una unidad rechazada, resolve_source no toca el disco para esa ruta."""
        with mock.patch("ctypes.windll", create=True) as windll, mock.patch.object(L.os, "lstat") as lstat:
            windll.kernel32.GetDriveTypeW.return_value = 4
            with self.assertRaises(L.LauncherError) as ctx:
                L.resolve_source(self.clone)
        self.assertEqual(ctx.exception.reason, "source")
        lstat.assert_not_called()

    def test_the_message_set_is_closed_and_has_no_placeholders(self):
        for message in L.MESSAGES.values():
            self.assertTrue(message.isascii())
            self.assertNotIn("%", message)
            self.assertNotIn("{", message)


VALID_FORMS = (
    ["status"], ["status", "--show-paths"], ["level"], ["level", "3", "--global"], ["level", "-", "--global"],
    ["level", "--inherit"], ["level", "--inherit", "--confirm", TOKEN], ["alias"], ["alias", ROLE],
    ["alias", ROLE, "mapa-x"], ["alias", ROLE, "-"], ["plans"], ["plans", "notas/planes"], ["plans", "-"],
    ["dryrun"], ["dryrun", "--global"], ["apply"], ["apply", "--global"], ["apply", "--confirm", TOKEN],
    ["apply", "--global", "--confirm", TOKEN, "--show-paths"], ["apply", "--show-paths", "--confirm", TOKEN],
    ["level", "5", "--show-paths", "--global"], ["clear"], ["clear", "--confirm", TOKEN], ["clear", "--show-paths"],
    ["prd"], ["prd", "approve"], ["prd", "approve", "--confirm", TOKEN], ["prd", "--show-paths"],
    ["backlog"], ["backlog", "admit"], ["backlog", "admit", "--confirm", TOKEN], ["backlog", "cancel", "c07"],
    ["backlog", "cancel", "c07", "--confirm", TOKEN], ["backlog", "--show-paths"],
    ["sprint"], ["sprint", "add", "c07"], ["sprint", "drop", "c07"], ["sprint", "set", "budget", "2000000"], ["sprint", "set", "days", "-"],
    ["sprint", "set", "branch", "feat/x"], ["sprint", "start"], ["sprint", "start", "--confirm", TOKEN], ["sprint", "--show-paths"],
    ["board"], ["board", "--show-paths"], ["board", "init", LIST_ID], ["board", "init", LIST_ID, "--confirm", TOKEN],
    ["board", "read", "--confirm", TOKEN], ["board", "read", "--confirm", TOKEN, "--show-paths"],
    ["board", "write", "c07", "--confirm", TOKEN],
    ["board", "unmap", "c07"], ["board", "unmap", "c07", "--confirm", TOKEN],   # hallazgo 3: 5 elementos como mucho, caben en MAX_ARGS
    ["board", "check"], ["board", "check", "--show-paths"],   # Trello amigable T2: `check` cabe en el alfabeto, sin cambiar el lanzador
    ["board", "check", "--confirm", TOKEN], ["board", "check", "--confirm", TOKEN, "--show-paths"],   # T6: 4 y 5 elementos, caben
    ["board", "boards"], ["board", "boards", "--show-paths"], ["board", "boards", "--confirm", TOKEN],   # T7: caben en el alfabeto
    ["board", "boards", "--confirm", TOKEN, "--show-paths"],
    ["board", "lists", LIST_ID], ["board", "lists", LIST_ID, "--confirm", TOKEN],   # T7: 3 y 5 elementos; con --show-paths serian 6 (rechazado)
)


class Case40Arguments(Base):
    """Caso 40: fuera del alfabeto, de mas, subcomando u opcion desconocidos: exit 2 sin eco y sin lanzar nada."""

    BAD = (
        [], [""], ["handoff"], ["STATUS"], ["stat"], ["status "], [" status"], ["level2"], ["-h"], ["--help"],
        ["status", "-h"], ["status", "--help"], ["--show-paths", "status"], ["status", "--target", "x"],
        ["status", "--target=x"], ["--target", "x", "status"], ["status", "--cwd", "x"], ["status", "--cwd=x"],
        ["--cwd", "x", "status"], ["status", "--glob"], ["status", "--global=1"], ["status", "--force"],
        ["level", "--inherit=1"], ["status", "-x"], ["status", "-global"], ["level", "--"], ["level", "---"],
        ["status", "$HOME"], ["status", "$(id)"], ["status", "`id`"], ["status", "a;b"], ["status", "a b"],
        ["status", "a|b"], ["status", "a&b"], ["status", "a>b"], ["status", "a<b"], ["status", "a'b"],
        ["status", 'a"b'], ["status", "a" + BS + "b"], ["status", "a*"], ["status", "a?"], ["status", "a\nb"],
        ["status", "a\tb"], ["status", "a\0b"], ["status", "Mapa"], ["status", "ma" + chr(0xF1) + "a"],
        ["status", chr(0x4E2D)], ["plans", "a" * 65], ["plans", "docs/plans" + chr(0x202E)],
        ["plans", "a:b"], ["plans", "a.b"], ["alias", ROLE.upper()],
        ["level", "1", "2", "3", "4", "5"], ["status", "a", "b", "c", "d", "e"],
        ["apply", "--confirm"], ["apply", "--confirm", "abc"], ["apply", "--confirm", TOKEN.upper()],
        ["apply", "--confirm", TOKEN + "0"], ["apply", "--confirm", TOKEN[:-1]], ["apply", "--confirm", "--global"],
        ["apply", "--confirm", "--confirm", TOKEN], ["apply", "--confirm=" + TOKEN],
        ["apply", "--confirm", TOKEN, "--confirm", TOKEN], ["apply", "--global", "--global"],
        ["level", "3", "--global", "--global"], ["apply", "--show-paths", "--show-paths"],
        ["apply", "--confirm", "g" * 12], ["apply", "--confirm", TOKEN + "\n"], ["apply", "--confirm", " " + TOKEN],
        # board (c05, T5): fuera del alfabeto, opciones o confirmaciones mal formadas, de mas
        ["board", "init", LIST_ID.upper()], ["board", "init", LIST_ID + "!"], ["board", "init", LIST_ID, "--confirm"],
        ["board", "read", "--confirm", "abc"], ["board", "write", "C07", "--confirm", TOKEN],
        ["board", "write", "c07", "--confirm", TOKEN.upper()], ["board", "--target", "x"], ["board", "--cwd", "x"],
        ["board", "--global", "--global"], ["board", "read", "--confirm", TOKEN, "--confirm", TOKEN],
        ["board", "write", "c07", "--confirm", TOKEN, "--show-paths"],   # 6 elementos: supera MAX_ARGS (limite conocido)
        ["board", "init", LIST_ID, "--confirm", TOKEN, "--show-paths"],  # 6 elementos
        ["board", "unmap", "c07", "--confirm", TOKEN, "--show-paths"],   # 6 elementos
        ["board", "x" * 65], ["board", "a b"], ["board", "$KEY"],
        ["board", "lists", LIST_ID, "--confirm", TOKEN, "--show-paths"],   # T7: 6 elementos, supera MAX_ARGS (limite conocido, como board write)
        ["board", "lists", LIST_ID.upper()], ["board", "lists", LIST_ID + "!"], ["board", "boards", "--confirm", "abc"],
    )

    def test_invalid_lists_are_refused_without_launching_and_without_echo(self):
        self.point_to(self.clone)
        for args in self.BAD:
            with self.subTest(args=args):
                if not any(chr(0) in a for a in args):   # un NUL no cabe en una linea de comandos: solo en proceso
                    code, out, err = self.launch(args)
                    self.assertEqual((code, out, err), (2, "", L.MSG_USAGE + "\n"))
                    for a in args:
                        if len(a) >= 4:
                            self.assertNotIn(a, err)
                    self.assertFalse(os.path.exists(self.record), "se lanzo sl_cli")
                code, err2, fake = self.call_main(args)
                self.assertEqual((code, err2), (2, L.MSG_USAGE + "\n"))
                fake.assert_not_called()

    def test_arguments_are_validated_before_the_disk_is_touched(self):
        """Sin puntero alguno: un argumento invalido da exit 2 (uso), no exit 1 (puntero)."""
        self.assertFalse(os.path.exists(self.pointer))
        for args in (["status", "--target", "x"], ["status", "--cwd", "x"], ["handoff"], []):
            with self.subTest(args=args):
                code, out, err = self.launch(args)
                self.assertEqual((code, out, err), (2, "", L.MSG_USAGE + "\n"))
                code, err2, fake = self.call_main(args)
                self.assertEqual((code, err2), (2, L.MSG_USAGE + "\n"))
                fake.assert_not_called()
        mutant = mutant_module(
            '    if not args_valid(args):\n        raise LauncherError("usage")\n    claude_dir = claude_dir_of(here)\n'
            '    clone, sl_cli = find_clone(claude_dir)\n',
            '    claude_dir = claude_dir_of(here)\n    clone, sl_cli = find_clone(claude_dir)\n'
            '    if not args_valid(args):\n        raise LauncherError("usage")\n')
        code, err, _fake = self.run_main(mutant, ["status", "--target", "x"])
        self.assertEqual((code, err), (1, L.MSG_POINTER + "\n"))

    def test_the_user_cannot_pass_target_or_cwd(self):
        self.point_to(self.clone)
        for args in (["status", "--target", self.tmp], ["level", "--cwd", self.tmp, "3"], ["status", "--target"],
                     ["status", "--cwd"]):
            with self.subTest(args=[a.replace(self.tmp, "<tmp>") for a in args]):
                code, out, err = self.launch(args)
                self.assertEqual((code, out, err), (2, "", L.MSG_USAGE + "\n"))
                self.assertFalse(os.path.exists(self.record))

    def test_non_text_arguments_are_refused(self):
        for args in (None, ("status",), "status", [b"status"], ["status", 3], ["status", None]):
            with self.subTest(args=repr(args)):
                self.assertFalse(L.args_valid(args))

    def test_the_valid_forms_pass_the_launcher_and_the_command_grammar(self):
        for args in VALID_FORMS:
            with self.subTest(args=args):
                self.assertTrue(L.args_valid(list(args)))
                parser = sl_cli.build_parser()
                parsed = parser.parse_args(["--target", "C:" + BS + "x", "--cwd", "C:" + BS + "y"] + list(args))
                self.assertEqual(parsed.command, args[0])

    def test_the_subcommands_and_flags_are_the_ones_of_the_command(self):
        # c05, T5: el lanzador acepta `board`: SUBCOMMANDS es igual a sl_cli.COMMANDS.
        self.assertEqual(sorted(L.SUBCOMMANDS), sorted(sl_cli.COMMANDS))
        parser = sl_cli.build_parser()
        flags = set()
        for action in parser._subparsers._group_actions[0].choices.values():
            for opt in action._option_string_actions:
                if opt.startswith("--"):
                    flags.add(opt)
        self.assertEqual(flags - {"--help", "--confirm"}, set(L.OPTION_FLAGS))
        self.assertEqual(L.CONFIRM_FLAG, "--confirm")

    def test_control_of_mutation_removing_the_check_launches(self):
        """Si se quita la validacion, un argumento invalido llega a subprocess.run: la prueba de arriba distingue."""
        self.point_to(self.clone)
        with mock.patch.object(L, "args_valid", return_value=True):
            code, err, fake = self.call_main(["status", "--target", "x"])
        self.assertEqual(code, 0)
        fake.assert_called_once()
        self.assertEqual(fake.call_args[0][0][-3:], ["status", "--target", "x"])


class Launching(Base):
    """El lanzamiento: lista de argumentos, entorno, cwd, salida y codigo."""

    def test_arguments_environment_cwd_and_exit_code(self):
        self.point_to(self.clone)
        code, out, err = self.launch(["level", "3", "--global", "--show-paths"],
                                     env=self.env({"PYTHONPATH": self.tmp, "PSModulePath": self.tmp, "BROWSER": "x",
                                                   "MY_SECRET_VAR": "s", "CLAUDE_CODE_EFFORT_LEVEL": "high",
                                                   "CLAUDE_CODE_SUBAGENT_MODEL_FORCE": ""}))
        self.assertEqual((code, out, err), (7, "hola\n", "err\n"))
        rec = self.record_data()
        self.assertEqual(rec["argv"], ["--target", self.claude, "--cwd", self.work, "level", "3", "--global",
                                       "--show-paths"])
        self.assertEqual(os.path.normcase(rec["cwd"]), os.path.normcase(self.clone))
        names = {n.upper() for n in rec["env"]}
        for gone in ("PYTHONPATH", "PSMODULEPATH", "BROWSER", "MY_SECRET_VAR", "CLAUDE_CODE_SUBAGENT_MODEL_FORCE"):
            self.assertNotIn(gone, names)
        self.assertIn("CLAUDE_CODE_EFFORT_LEVEL", names)
        self.assertEqual(rec["flags_isolated"], 1)
        # el hijo se lanza con el interprete absoluto que eligio el lanzador
        self.assertTrue(os.path.isabs(rec["executable"]))
        self.assertEqual(os.path.normcase(os.path.realpath(rec["executable"])),
                         os.path.normcase(os.path.realpath(L.python_executable())))

    def test_the_extra_variables_only_if_they_exist(self):
        self.point_to(self.clone)
        env = self.env()
        env.pop("CLAUDE_CODE_EFFORT_LEVEL", None)
        env.pop("CLAUDE_CODE_SUBAGENT_MODEL_FORCE", None)
        self.launch(["status"], env=env)
        names = {n.upper() for n in self.record_data()["env"]}
        self.assertNotIn("CLAUDE_CODE_EFFORT_LEVEL", names)
        self.assertNotIn("CLAUDE_CODE_SUBAGENT_MODEL_FORCE", names)

    def test_the_target_is_the_launchers_own_parent_not_the_environment(self):
        self.point_to(self.clone)
        decoy = os.path.join(self.tmp, "decoy")
        write(os.path.join(decoy, "synclayer-source.json"), pointer_bytes(os.path.join(self.tmp, "no-existe")))
        env = self.env({"CLAUDE_CONFIG_DIR": decoy, "XDG_CONFIG_HOME": decoy, "HOMEPATH": decoy,
                        "HOMEDRIVE": os.path.splitdrive(decoy)[0]})
        other_cwd = decoy
        code, _out, err = self.launch(["status"], cwd=other_cwd, env=env)
        self.assertEqual((code, err), (7, "err\n"))
        argv = self.record_data()["argv"]
        self.assertEqual(argv[argv.index("--target") + 1], self.claude)

    def test_in_process_the_list_is_exact_and_has_no_shell(self):
        self.point_to(self.clone)
        code, err, fake = self.call_main(["apply", "--confirm", TOKEN], run_result=3)
        self.assertEqual((code, err), (3, ""))
        fake.assert_called_once()
        (argv,), kwargs = fake.call_args
        self.assertEqual(argv, [L.python_executable(), "-I", "-B", os.path.join(self.clone, "tools", "sl_cli.py"),
                                "--target",
                                self.claude, "--cwd", os.getcwd(), "apply", "--confirm", TOKEN])
        self.assertEqual(sorted(kwargs), ["cwd", "env", "stdin", "timeout"])
        self.assertEqual(kwargs["timeout"], L.RUN_TIMEOUT)
        self.assertEqual(kwargs["cwd"], self.clone)
        self.assertIs(kwargs["stdin"], subprocess.DEVNULL)
        self.assertEqual(kwargs["env"], L.child_env())
        for name in kwargs["env"]:
            self.assertNotIn(name.upper(), ("PYTHONPATH", "PYTHONHOME", "PSMODULEPATH", "BROWSER"))

    def test_child_env_drops_everything_outside_the_list(self):
        environ = {"SystemRoot": "C:" + BS + "Windows", "PYTHONPATH": "x", "PYTHONHOME": "x", "PSModulePath": "x",
                   "BROWSER": "x", "OTHER": "x", "HOME": "h", "TEMP": "", "TMP": "a" + chr(0) + "b",
                   "CLAUDE_CODE_EFFORT_LEVEL": "high"}
        env = L.child_env(environ, "nt")
        self.assertEqual(env, {"SystemRoot": "C:" + BS + "Windows", "HOME": "h", "CLAUDE_CODE_EFFORT_LEVEL": "high",
                               "PATH": "C:" + BS + "Windows" + BS + "System32;C:" + BS + "Windows"})
        self.assertEqual(L.child_env({"HOME": "h"}, "posix"), {"HOME": "h", "PATH": "/usr/bin:/bin"})

    def test_the_environment_names_follow_the_ui_list(self):
        import ui_server
        self.assertEqual(L.ENV_NAMES, ui_server.JOB_ENV_NAMES)
        import sl_cli as cli
        self.assertEqual(L.ENV_EXTRA_NAMES, cli.ENV_EXTRA_NAMES)
        import sl_trello
        self.assertEqual(L.BOARD_ENV_NAMES, (sl_trello.ENV_KEY, sl_trello.ENV_TOKEN))
        self.assertEqual(L.BOARD_ENV_NAMES, cli.BOARD_ENV_NAMES)
        self.assertFalse(set(L.BOARD_ENV_NAMES) & set(L.ENV_NAMES + L.ENV_EXTRA_NAMES))

    def test_unexpected_failures_print_only_the_class(self):
        self.point_to(self.clone)
        with mock.patch.object(L, "run", side_effect=RuntimeError("SECRETVALUE " + self.tmp)):
            buf = io.TextIOWrapper(io.BytesIO(), encoding="utf-8")
            with mock.patch.object(sys, "stderr", buf):
                code = L.main(["status"], here=self.launcher)
            buf.flush()
        self.assertEqual(code, 1)
        self.assertEqual(buf.buffer.getvalue().decode("utf-8"), "error inesperado: RuntimeError\n")

    def test_ctrl_c_is_130_and_a_spawn_failure_is_1(self):
        self.point_to(self.clone)
        with mock.patch.object(L, "run", side_effect=KeyboardInterrupt):
            self.assertEqual(L.main(["status"], here=self.launcher), 130)
        self.point_to(self.clone)
        fake = mock.Mock(side_effect=OSError("x"))
        buf = io.TextIOWrapper(io.BytesIO(), encoding="utf-8")
        with mock.patch.object(L.subprocess, "run", fake), mock.patch.object(sys, "stderr", buf):
            code = L.main(["status"], here=self.launcher)
        buf.flush()
        self.assertEqual((code, buf.buffer.getvalue().decode("utf-8")), (1, L.MSG_SPAWN + "\n"))

    def test_an_exit_code_outside_0_to_255_is_reported_as_1(self):
        self.point_to(self.clone)
        for value in (256, -1, 3221225786, 2 ** 40, True, False, None, 1.0, "3"):
            with self.subTest(value=repr(value)):
                code, err, _fake = self.call_main(["status"], run_result=value)
                self.assertEqual((code, err), (1, ""))
        for value in (0, 1, 7, 130, 255):
            with self.subTest(value=value):
                self.assertEqual(self.call_main(["status"], run_result=value)[0], value)
        mutant = mutant_module("type(code) is int and 0 <= code <= 255 else 1", "type(code) is int else 1")
        self.assertEqual(self.run_main(mutant, ["status"], run_result=3221225786)[0], 3221225786)

    @unittest.skipUnless(os.name == "nt", "los codigos de salida de 32 bits son de Windows")
    def test_a_real_child_exiting_with_a_ntstatus_code_is_reported_as_1(self):
        write(os.path.join(self.clone, "tools", "sl_cli.py"), "import os\nos._exit(-1073741510)\n")
        self.point_to(self.clone)
        code, out, err = self.launch(["status"])
        self.assertEqual((code, out, err), (1, "", ""))

    def test_ctrl_c_during_a_confirmed_apply_warns_about_a_half_done_install(self):
        self.point_to(self.clone)
        for args in (["apply", "--confirm", TOKEN], ["apply", "--global", "--confirm", TOKEN, "--show-paths"],
                     ["apply", "--confirm", TOKEN, "--global"]):
            with self.subTest(args=args):
                code, err, _fake = self.call_main(args, run_effect=KeyboardInterrupt)
                self.assertEqual((code, err), (130, L.MSG_INTERRUPTED + "\n"))
        for args in (["apply"], ["status"], ["apply", "--global"], ["dryrun"],
                     ["level", "--inherit", "--confirm", TOKEN]):
            with self.subTest(args=args):
                code, err, _fake = self.call_main(args, run_effect=KeyboardInterrupt)
                self.assertEqual((code, err), (130, ""))
        self.assertTrue(L.MSG_INTERRUPTED.isascii())
        self.assertIn("/sl-dryrun", L.MSG_INTERRUPTED)
        mutant = mutant_module('        if args[:1] == ["apply"] and CONFIRM_FLAG in args:\n            _say(MSG_INTERRUPTED)\n', "")
        self.assertEqual(self.run_main(mutant, ["apply", "--confirm", TOKEN], run_effect=KeyboardInterrupt)[:2],
                         (130, ""))
        mutant = mutant_module('args[:1] == ["apply"] and CONFIRM_FLAG in args', "CONFIRM_FLAG in args")
        self.assertEqual(self.run_main(mutant, ["level", "--inherit", "--confirm", TOKEN],
                                       run_effect=KeyboardInterrupt)[:2], (130, L.MSG_INTERRUPTED + "\n"))

    def test_the_child_has_its_own_deadline_between_the_apply_timeout_and_the_tool_limit(self):
        self.assertEqual(L.RUN_TIMEOUT, 580)
        self.assertGreater(L.RUN_TIMEOUT, sl_cli.APPLY_TIMEOUT)
        self.assertLess(L.RUN_TIMEOUT, 600)
        self.point_to(self.clone)
        code, err, fake = self.call_main(["apply"], run_effect=subprocess.TimeoutExpired(["x"], 580))
        self.assertEqual((code, err), (1, L.MSG_TIMEOUT + "\n"))
        self.assertTrue(L.MSG_TIMEOUT.isascii())
        mutant = mutant_module("    except subprocess.TimeoutExpired:\n        raise LauncherError(\"timeout\") from None\n", "")
        code, err, _fake = self.run_main(mutant, ["apply"], run_effect=subprocess.TimeoutExpired(["x"], 580))
        self.assertEqual(code, 1)
        self.assertTrue(err.startswith("error inesperado: TimeoutExpired"), err)

    def test_a_real_child_that_overruns_is_killed_and_reported(self):
        held = os.path.join(self.clone, "tools", "held.txt")
        write(os.path.join(self.clone, "tools", "sl_cli.py"),
              "import os, time\nf = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'held.txt'), 'w')\n"
              "time.sleep(60)\n")
        self.point_to(self.clone)
        buf = io.TextIOWrapper(io.BytesIO(), encoding="utf-8")
        started = time.monotonic()
        with mock.patch.object(L, "RUN_TIMEOUT", 3), mock.patch.object(sys, "stderr", buf):
            code = L.main(["status"], here=self.launcher)
        buf.flush()
        self.assertLess(time.monotonic() - started, 30)
        self.assertEqual((code, buf.buffer.getvalue().decode("utf-8")), (1, L.MSG_TIMEOUT + "\n"))
        self.assertTrue(os.path.exists(held), "el hijo no llego a arrancar")
        if os.name == "nt":   # un archivo abierto por un proceso vivo no se puede borrar en Windows
            for _ in range(30):
                try:
                    os.remove(held)
                    break
                except OSError:
                    time.sleep(0.1)
            self.assertFalse(os.path.exists(held), "el hijo sigue vivo")

    def test_the_interpreter_must_be_an_absolute_path_and_an_exe_on_windows(self):
        self.point_to(self.clone)
        good = sys.executable
        bad = ["", None, 5, "python", "python.exe", "." + BS + "python.exe"]
        if os.name == "nt":
            bad += ["C:" + BS + "x" + BS + "python", "C:" + BS + "x" + BS + "python.cmd"]
        for value in bad:
            with self.subTest(value=repr(value)):
                with mock.patch.object(sys, "executable", value):
                    code, err, fake = self.call_main(["status"])
                self.assertEqual((code, err), (1, L.MSG_PYTHON + "\n"))
                fake.assert_not_called()
        with mock.patch.object(sys, "executable", good):
            self.assertEqual(self.call_main(["status"])[0], 0)
        if os.name == "nt":
            with mock.patch.object(sys, "executable", "C:" + BS + "x" + BS + "PYTHON.EXE"):
                self.assertEqual(L.python_executable(), "C:" + BS + "x" + BS + "PYTHON.EXE")
        mutant = mutant_module('or not os.path.isabs(exe) or', "or")
        with mock.patch.object(sys, "executable", "python.exe"):
            self.assertEqual(mutant.python_executable(), "python.exe")

    def test_inside_a_venv_the_base_interpreter_is_used_only_if_absolute_existing_and_an_exe(self):
        import ui_server
        valid = os.path.join(self.tmp, "py.exe")
        write(valid, b"")
        txt = os.path.join(self.tmp, "py.txt")
        write(txt, b"")
        cases = [(valid, valid), (os.path.join(self.tmp, "falta.exe"), sys.executable), ("py.exe", sys.executable),
                 ("", sys.executable), (None, sys.executable), (5, sys.executable)]
        if os.name == "nt":
            cases.append((txt, sys.executable))
        for base, expected in cases:
            with self.subTest(base=repr(base).replace(self.tmp, "<tmp>")):
                with mock.patch.object(sys, "prefix", "venv-prefix"), mock.patch.object(sys, "base_prefix", "base"), \
                        mock.patch.object(sys, "_base_executable", base, create=True):
                    self.assertEqual(L.python_executable(), expected)
                    self.assertEqual(ui_server._job_python(), expected)
        # un _base_executable relativo no vale aunque el archivo "exista" (isfile devuelve True para cualquier ruta)
        mutant = mutant_module("os.path.isabs(base) and ", "")
        with mock.patch.object(sys, "prefix", "venv-prefix"), mock.patch.object(sys, "base_prefix", "base"), \
                mock.patch.object(sys, "_base_executable", "py.exe", create=True), \
                mock.patch("os.path.isfile", return_value=True):
            self.assertEqual(L.python_executable(), sys.executable)
            self.assertEqual(ui_server._job_python(), sys.executable)
            with self.assertRaises(mutant.LauncherError):
                mutant.python_executable()

    def test_traceback_limit_is_set_only_when_run_as_a_program(self):
        self.check_traceback_guard_verifier(read_lf(LAUNCHER).decode("ascii"))
        self.check_import_does_not_set_limit(LAUNCHER)

    def test_uncaught_exception_in_the_real_process_prints_no_frames_or_paths(self):
        text = read_lf(LAUNCHER).decode("ascii")
        marker = "\n\nif __name__ == \"__main__\":\n    sys.exit(main())"
        self.assertEqual(text.count(marker), 1)
        results = {}
        for label, body in (("with", text), ("without", text.replace("    sys.tracebacklimit = 0", "    pass"))):
            folder = os.path.join(self.tmp, "tb-" + label)
            os.makedirs(folder)
            script = os.path.join(folder, "launcher.py")
            with open(script, "wb") as f:
                f.write(body.replace(marker, "\n\nraise RuntimeError('boom')" + marker).encode("ascii"))
            results[label] = subprocess.run([sys.executable, "-I", "-B", script, "status"], cwd=self.work,
                                            env=self.env(), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                            stderr=subprocess.PIPE, timeout=60)
        err = results["with"].stderr.decode("utf-8", "replace")
        self.assertNotEqual(results["with"].returncode, 0)
        self.assertIn("RuntimeError: boom", err)
        self.assertNotIn("File ", err)
        self.assertNotIn(self.tmp, err)
        # control: sin la sentencia salen los marcos con la ruta
        self.assertIn("File ", results["without"].stderr.decode("utf-8", "replace"))

    def check_traceback_guard_verifier(self, text):
        self.assertEqual(traceback_guard_problems(text), [])
        good = 'if __name__ == "__main__":\n    sys.tracebacklimit = 0\n'
        base = text.replace(good, "@@GUARD@@")
        self.assertEqual(base.count("@@GUARD@@"), 1)
        for label, new in (
                ("sin guardia", "sys.tracebacklimit = 0\n"),
                ("valor 1", good.replace("= 0", "= 1")),
                ("otro nombre", good.replace("__main__", "other")),
                ("ausente", "pass\n"),
                ("tras una sentencia", "pass\n" + good),
                ("repetido", good + "sys.tracebacklimit = 0\n")):
            with self.subTest(mutant=label):
                self.assertTrue(traceback_guard_problems(base.replace("@@GUARD@@", new)), label)

    def check_import_does_not_set_limit(self, path):
        code = ("import sys; sys.path.insert(0, %r); sys.path.insert(0, %r); import %s; "
                "print(hasattr(sys, 'tracebacklimit'))")
        folder, name = os.path.split(path)
        proc = subprocess.run([sys.executable, "-B", "-c", code % (os.path.join(ROOT, "tools"), folder, name[:-3])],
                              cwd=self.tmp, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              timeout=60)
        self.assertEqual((proc.returncode, proc.stdout.strip()), (0, b"False"), proc.stderr)

    def test_a_failure_in_the_real_process_shows_no_traceback(self):
        proc = subprocess.run([sys.executable, "-I", "-B", self.launcher, "status"], cwd=self.work, env=self.env(),
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)
        self.assertEqual(proc.returncode, 1)
        self.assertNotIn(b"Traceback", proc.stderr)
        self.assertEqual(proc.stderr.decode("ascii"), L.MSG_POINTER + "\n")


class Case49Cwd(Base):
    """Caso 49: el lanzador pasa su directorio de trabajo real como --cwd y una ruta con espacios, comilla simple y
    caracteres no ASCII llega intacta."""

    def test_awkward_cwd_arrives_intact(self):
        self.point_to(self.clone)
        name = "dir con espacios y 'comilla' " + chr(0xF1) + chr(0x4E2D) + chr(0x1F600)
        cwd = os.path.join(self.tmp, name)
        os.makedirs(cwd)
        code, _out, err = self.launch(["status"], cwd=cwd)
        self.assertEqual((code, err), (7, "err\n"))
        argv = self.record_data()["argv"]
        self.assertEqual(argv[0:2], ["--target", self.claude])
        self.assertEqual(argv[2], "--cwd")
        self.assertEqual(argv[3], cwd)
        self.assertEqual(argv[4:], ["status"])

    def test_cwd_with_spaces_in_a_component(self):
        self.point_to(self.clone)
        cwd = os.path.join(self.tmp, "a b")
        os.makedirs(cwd)
        code, _out, _err = self.launch(["status"], cwd=cwd)
        self.assertEqual(code, 7)
        self.assertEqual(self.record_data()["argv"][3], cwd)

    def test_the_real_command_never_opens_the_cwd(self):
        """Carpeta trampa con una configuracion de proyecto preparada: la salida es la misma con y sin ella."""
        write(os.path.join(self.claude, "synclayer-config.json"), '{"level": 2}\n')
        self.point_to(ROOT)
        if L.source_text_problem(ROOT) or L._walk_problem(ROOT):
            self.skipTest("el clon esta bajo un punto de reanalisis")
        trap = os.path.join(self.tmp, "trampa " + chr(0xF1))
        write(os.path.join(trap, ".synclayer", "synclayer-config.json"), '{"level": 1}\n')
        write(os.path.join(trap, "synclayer-config.json"), '{"level": 1}\n')
        before = tree_hash(trap)
        # `level` ya no entra: muestra el proyecto resuelto desde el cwd (T2 de la Fase 9)
        for form in (["alias"], ["plans"]):
            with self.subTest(form=form):
                plain = self.launch(form, cwd=self.work)
                trapped = self.launch(form, cwd=trap)
                self.assertEqual(plain[0], 0, plain)
                self.assertEqual(plain, trapped)
        self.assertEqual(tree_hash(trap), before)


def without_project_line(text):
    """La salida sin la linea `Proyecto:`: la ruta del proyecto (el directorio de trabajo) es la unica que se imprime sin
    --show-paths (Fase 9, T2); el resto no debe traer ninguna ruta del temporal."""
    return chr(10).join(l for l in text.split(chr(10)) if not l.startswith("Proyecto: "))


class Case41EndToEnd(Base):
    """Caso-41 (version de T9): el lanzador copiado a mano a <destino>/synclayer/launcher.py, con un puntero sintetico al
    clon REAL (el caso completo, con el instalador, es Case41InstalledEndToEnd). El destino es el suyo aunque HOME apunte a otra carpeta."""

    def setUp(self):
        super().setUp()
        if L.source_text_problem(ROOT) or L._walk_problem(ROOT):
            self.skipTest("el clon esta bajo un punto de reanalisis")
        self.point_to(ROOT)
        self.decoy = os.path.join(self.home, ".claude")
        write(os.path.join(self.decoy, "synclayer-source.json"), pointer_bytes(self.clone))
        self.decoy_before = tree_hash(self.decoy)

    def run_it(self, *args):
        return self.launch(list(args), cwd=self.work)

    def test_read_and_write_forms_hit_the_launchers_own_destination(self):
        code, out, err = self.run_it("level")
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn("5", out)
        self.assertNotIn(self.tmp.lower(), without_project_line(out).lower())
        code, out, err = self.run_it("level", "3", "--global")
        self.assertEqual((code, err), (0, ""), out)
        self.assertEqual(read(os.path.join(self.claude, "synclayer-config.json")),
                         ui_config.serialize_config({"level": 3}))
        self.assertTrue(out.startswith("Alcance: global\n"), out)
        self.assertEqual(tree_hash(self.decoy), self.decoy_before)
        self.assertFalse(os.path.exists(self.record))

    def test_invalid_use_reaches_the_command_only_when_the_launcher_allows_it(self):
        code, out, err = self.run_it("level", "--inherit")
        self.assertEqual(code, 0)   # el proyecto sale del cwd del lanzador y no tiene nada de SyncLayer
        self.assertIn("Nada que quitar", out)
        self.assertNotIn("todavia no esta disponible", err)
        self.assertFalse(os.path.exists(os.path.join(self.claude, "synclayer-config.json")))
        code, out, err = self.run_it("level", "9", "--global")
        self.assertEqual((code, out), (2, ""))
        self.assertFalse(os.path.exists(os.path.join(self.claude, "synclayer-config.json")))

    @unittest.skipUnless(POWERSHELL, NO_POWERSHELL)
    def test_status_dryrun_apply_and_confirm(self):
        code, out, err = self.run_it("status")
        self.assertEqual(code, 0, out + err)
        self.assertIn("Nivel de SyncLayer global configurado: 5", out)
        self.assertTrue(out.startswith("Proyecto: "), out)
        self.assertNotIn("Fase 9", out)
        self.assertNotIn(self.tmp.lower(), without_project_line(out + err).lower())
        self.assertEqual(sorted(os.listdir(self.claude)), ["synclayer", "synclayer-source.json"])
        code, out, err = self.run_it("level", "3", "--global")
        self.assertEqual(code, 0, out + err)
        before = tree_hash(self.claude)
        code, out, err = self.run_it("dryrun")
        self.assertEqual(code, 0, out + err)
        self.assertIn("Resumen:", out)
        self.assertIn("Instalador: codigo 0", out)
        self.assertEqual(tree_hash(self.claude), before)
        code, out, err = self.run_it("apply")
        self.assertEqual(code, 0, out + err)
        found = re.findall(r"Huella del plan: ([0-9a-f]{12})\.", out)
        self.assertEqual(len(found), 1, out)
        self.assertEqual(tree_hash(self.claude), before)
        code, out, err = self.run_it("apply", "--confirm", "0" * 12)
        self.assertEqual(code, 1, out + err)
        self.assertEqual(tree_hash(self.claude), before)
        code, out, err = self.run_it("apply", "--confirm", found[0])
        self.assertEqual(code, 0, out + err)
        self.assertIn("Instalador: codigo 0", out)
        self.assertNotIn(self.tmp.lower(), (out + err).lower())
        installed = tree_hash(self.claude)
        self.assertIn(os.path.join("agents", nm.PLANNER + ".md"), installed)
        self.assertIn("synclayer-manifest.json", installed)
        self.assertEqual(tree_hash(self.decoy), self.decoy_before)
        self.assertFalse(os.path.exists(self.record))
        with open(os.path.join(self.claude, "agents", nm.PLANNER + ".md"), "rb") as f:
            self.assertIn(b"model: opus", f.read())


@unittest.skipUnless(POWERSHELL, NO_POWERSHELL)
class Case41InstalledEndToEnd(unittest.TestCase):
    """Caso-41 COMPLETO (T11) y casos 6 y 8: instalar el repositorio REAL con install.ps1 -Target <temporal> (HOME y
    USERPROFILE temporales), ejecutar el lanzador INSTALADO con status, level 3 --global, dryrun, apply y apply
    --confirm. El destino es el suyo aunque HOME apunte a otra carpeta. Nunca toca ~/.claude."""

    def setUp(self):
        if L.source_text_problem(ROOT) or L._walk_problem(ROOT):
            self.skipTest("el clon esta bajo un punto de reanalisis")
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="sl-t11-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.addCleanup(pr.rmtree_ro, self.tmp)   # corre antes: git (A26 y B10) deja objetos de solo lectura
        self.claude = os.path.join(self.tmp, "claude")
        os.makedirs(self.claude)
        self.home = os.path.join(self.tmp, "home")
        self.work = os.path.join(self.tmp, "work")
        os.makedirs(self.work)
        # una carpeta ~/.claude SENUELO bajo HOME: el lanzador instalado no debe tocarla
        self.decoy = os.path.join(self.home, ".claude")
        write(os.path.join(self.decoy, "synclayer-source.json"), pointer_bytes(self.tmp))
        self.decoy_before = tree_hash(self.decoy)
        self.installed = os.path.join(self.claude, "synclayer", "launcher.py")

    def env(self):
        env = dict(os.environ)
        env["HOME"] = self.home
        env["USERPROFILE"] = self.home
        return env

    def install(self, *args):
        proc = subprocess.run([POWERSHELL, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", INSTALL,
                               "-Target", self.claude] + list(args), cwd=self.work, env=self.env(),
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=300)
        return proc.returncode, proc.stdout.decode("utf-8", "replace"), proc.stderr.decode("utf-8", "replace")

    def run_it(self, *args):
        proc = subprocess.run([sys.executable, "-I", "-B", self.installed] + list(args), cwd=self.work, env=self.env(),
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=600)
        return proc.returncode, proc.stdout.decode("utf-8"), proc.stderr.decode("utf-8")

    def test_case6_clean_install_then_reinstall_writes_nothing(self):
        listing = sorted(os.listdir(self.tmp))
        code, out, err = self.install()
        self.assertEqual(code, 0, out + err)
        lines = out.splitlines()
        self.assertIn("Resumen: NUEVO=%d IGUAL=0 ACTUALIZAR=0 MODIFICADO=0 HUERFANO=0" % mr.MANAGED_FILES, lines)
        self.assertIn("Origen: synclayer-source.json actualizado.", lines)
        tree = tree_hash(self.claude)
        files = sorted(p.replace(BS, "/") for p, h in tree.items() if h != "<dir>")
        self.assertEqual(len(files), mr.INSTALLED_TREE, files)
        for rel in mr.NEW_PATHS:
            self.assertIn(rel, files)
            self.assertEqual(read(os.path.join(self.claude, *rel.split("/"))),
                             read(os.path.join(ROOT, *rel.split("/"))).replace(b"\r\n", b"\n"), rel)
        self.assertEqual(sorted(set(files) - set(mr.NEW_PATHS) - {"synclayer-manifest.json", "synclayer-source.json"}),
                         sorted(e["path"] for e in json.loads(read(os.path.join(ROOT, "install-manifest.json")))["files"]
                                if e["path"] not in mr.NEW_PATHS))
        before = tree_hash(self.claude)
        mtimes = {p: os.stat(p).st_mtime_ns for p in
                  (os.path.join(b, f) for b, _d, fs in os.walk(self.claude) for f in fs)}
        self.assertEqual(len(mtimes), mr.INSTALLED_TREE)
        code, out, err = self.install()
        self.assertEqual(code, 0, out + err)
        lines = out.splitlines()
        self.assertIn("Resumen: NUEVO=0 IGUAL=%d ACTUALIZAR=0 MODIFICADO=0 HUERFANO=0" % mr.MANAGED_FILES, lines)
        self.assertFalse([l for l in lines if l.startswith("Origen:")], out)
        self.assertNotIn("Respaldo", out)
        self.assertFalse([l for l in lines if l.startswith(("Verificado:", "Copiado"))], out)
        # nada se reescribio: ni un archivo cambio de fecha de modificacion (un reescrito identico no lo delataria el hash)
        self.assertEqual({p: os.stat(p).st_mtime_ns for p in mtimes}, mtimes)
        self.assertEqual(tree_hash(self.claude), before)
        self.assertEqual(sorted(os.listdir(self.tmp)), listing)
        self.assertEqual(tree_hash(self.decoy), self.decoy_before)

    def test_case8_the_new_files_ignore_aliases_level_and_plans_folder(self):
        aliases = {role: "amigo-%d" % i for i, role in enumerate(nm.ROLES)}
        config = {"level": 3, "aliases": aliases, "plans_dir": "docs/mis-planes"}
        write(os.path.join(self.claude, "synclayer-config.json"), ui_config.serialize_config(config))
        code, out, err = self.install()
        self.assertEqual(code, 0, out + err)
        for rel in mr.NEW_PATHS:
            self.assertEqual(read(os.path.join(self.claude, *rel.split("/"))),
                             read(os.path.join(ROOT, *rel.split("/"))).replace(b"\r\n", b"\n"), rel)
        state = json.loads(read(os.path.join(self.claude, "synclayer-manifest.json")))
        self.assertEqual(state["schema"], 3)
        by_path = {f["path"]: f for f in state["files"]}
        self.assertEqual(len(by_path), mr.MANAGED_FILES)
        for rel in mr.NEW_PATHS:
            self.assertEqual(by_path[rel]["dest"], rel)
            self.assertEqual(by_path[rel]["level"], 3)
            self.assertEqual(by_path[rel]["sha256"], by_path[rel]["written"])
        self.assertEqual(sorted(p for p in by_path if p.startswith("agents/")),
                         sorted("agents/%s.md" % r for r in nm.ROLES))
        for alias in aliases.values():
            self.assertTrue(os.path.isfile(os.path.join(self.claude, "agents", alias + ".md")), alias)
        self.assertTrue(all(by_path["agents/%s.md" % r]["dest"] == "agents/%s.md" % aliases[r] for r in nm.ROLES))

    def test_case7_update_from_a_previous_install_of_twelve(self):
        # Instalacion previa de los doce de antes (origen reducido), luego el repositorio completo: 15 NUEVO, 12 IGUAL.
        old = os.path.join(self.tmp, "old-source")
        os.makedirs(old)
        shutil.copyfile(INSTALL, os.path.join(old, "install.ps1"))
        manifest = json.loads(read(os.path.join(ROOT, "install-manifest.json")))
        manifest["files"] = [e for e in manifest["files"] if e["path"] not in mr.NEW_PATHS]
        self.assertEqual(len(manifest["files"]), mr.MANAGED_FILES - len(mr.NEW_PATHS))
        write(os.path.join(old, "install-manifest.json"), (json.dumps(manifest, indent=2) + "\n").encode("ascii"))
        for e in manifest["files"]:
            write(os.path.join(old, *e["path"].split("/")), read(os.path.join(ROOT, *e["path"].split("/"))))
        proc = subprocess.run([POWERSHELL, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File",
                               os.path.join(old, "install.ps1"), "-Target", self.claude], cwd=self.work, env=self.env(),
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=300)
        out = proc.stdout.decode("utf-8", "replace")
        self.assertEqual(proc.returncode, 0, out + proc.stderr.decode("utf-8", "replace"))
        self.assertEqual(len(tree_hash(self.claude)) - len([1 for h in tree_hash(self.claude).values() if h == "<dir>"]),
                         mr.INSTALLED_TREE - len(mr.NEW_PATHS))
        backups = os.path.join(self.tmp, "respaldos")
        code, out, err = self.install("-BackupDir", backups)
        self.assertEqual(code, 0, out + err)
        lines = out.splitlines()
        n_new = len(mr.NEW_PATHS)
        self.assertIn("Resumen: NUEVO=%d IGUAL=%d ACTUALIZAR=0 MODIFICADO=0 HUERFANO=0" % (n_new, mr.MANAGED_FILES - n_new),
                      lines)
        self.assertIn("Origen: synclayer-source.json actualizado.", lines)
        # el estado anterior se respalda (cambia su contenido) y los archivos IGUAL no
        saved = sorted(p.replace(BS, "/") for p, h in tree_hash(backups).items() if h != "<dir>") if os.path.isdir(backups) else []
        self.assertTrue(any(p.endswith("synclayer-manifest.json") for p in saved), saved)
        self.assertFalse(any(p.endswith(".md") or p.endswith(".py") for p in saved), saved)

    def test_q17_update_from_an_install_of_twentyseven_adds_the_two_clear_skills(self):
        # Fase 10, T3: origen previo SINTETICO = el repositorio sin las dos skills de clear (27 archivos). Se cuenta len(origen).
        # NO cubre la actualizacion real desde la Fase 9: el lanzador, rules/agentes.md y docs/agentes.md del origen previo son
        # los del repositorio actual (no los de `main`, que dejaria de servir al integrar la rama), asi que el resultado es
        # NUEVO=2 con ACTUALIZAR=0 y no el NUEVO=2 con ACTUALIZAR=3 que ve quien reinstala desde la Fase 9 (documentado en el
        # README). Solo prueba que las dos skills nuevas se agregan sin tocar el resto.
        clear_paths = [p for p in mr.NEW_PATHS if p.endswith("-clear/SKILL.md")]
        self.assertEqual(len(clear_paths), 2, clear_paths)
        old = os.path.join(self.tmp, "old-source")
        os.makedirs(old)
        shutil.copyfile(INSTALL, os.path.join(old, "install.ps1"))
        manifest = json.loads(read(os.path.join(ROOT, "install-manifest.json")))
        manifest["files"] = [e for e in manifest["files"] if e["path"] not in clear_paths]
        origin = len(manifest["files"])
        self.assertEqual(origin, mr.MANAGED_FILES - 2)
        write(os.path.join(old, "install-manifest.json"), (json.dumps(manifest, indent=2) + "\n").encode("ascii"))
        for e in manifest["files"]:
            write(os.path.join(old, *e["path"].split("/")), read(os.path.join(ROOT, *e["path"].split("/"))))
        proc = subprocess.run([POWERSHELL, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File",
                               os.path.join(old, "install.ps1"), "-Target", self.claude], cwd=self.work, env=self.env(),
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=300)
        out = proc.stdout.decode("utf-8", "replace")
        self.assertEqual(proc.returncode, 0, out + proc.stderr.decode("utf-8", "replace"))
        self.assertIn("Resumen: NUEVO=%d IGUAL=0 ACTUALIZAR=0 MODIFICADO=0 HUERFANO=0" % origin, out.splitlines())
        for rel in clear_paths:
            self.assertFalse(os.path.exists(os.path.join(self.claude, *rel.split("/"))), rel)
        code, out, err = self.install()
        self.assertEqual(code, 0, out + err)
        lines = out.splitlines()
        self.assertIn("Resumen: NUEVO=2 IGUAL=%d ACTUALIZAR=0 MODIFICADO=0 HUERFANO=0" % origin, lines)
        for rel in clear_paths:
            self.assertEqual(read(os.path.join(self.claude, *rel.split("/"))),
                             read(os.path.join(ROOT, *rel.split("/"))).replace(b"\r\n", b"\n"), rel)
        files = [p for p, h in tree_hash(self.claude).items() if h != "<dir>"]
        self.assertEqual(len(files), mr.INSTALLED_TREE)

    def test_a26_update_from_a_previous_install_adds_the_product_skills(self):
        # Fase 13A, T16 (A26): origen previo SINTETICO = el repositorio sin las seis skills de prd, backlog y sprint (desde la 13B, T5, el origen previo conserva las dos de release).
        # Se cuenta len(origen). Como en Q17, el resto de archivos del origen previo son los actuales: no cubre ACTUALIZAR.
        product_paths = [p for p in mr.NEW_PATHS if re.match(r"skills/(sl|synclayer)-(prd|backlog|sprint)/SKILL\.md\Z", p)]
        self.assertEqual(sorted(product_paths), sorted(p for p in mr.PRODUCT_ALLOWED_PATHS if "-release/" not in p and "-board/" not in p and "-planner/" not in p))
        self.assertEqual(len(product_paths), 6, product_paths)
        old = os.path.join(self.tmp, "old-source")
        os.makedirs(old)
        shutil.copyfile(INSTALL, os.path.join(old, "install.ps1"))
        manifest = json.loads(read(os.path.join(ROOT, "install-manifest.json")))
        manifest["files"] = [e for e in manifest["files"] if e["path"] not in product_paths]
        origin = len(manifest["files"])
        self.assertEqual(origin, mr.MANAGED_FILES - 6)
        write(os.path.join(old, "install-manifest.json"), (json.dumps(manifest, indent=2) + "\n").encode("ascii"))
        for e in manifest["files"]:
            write(os.path.join(old, *e["path"].split("/")), read(os.path.join(ROOT, *e["path"].split("/"))))
        proc = subprocess.run([POWERSHELL, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File",
                               os.path.join(old, "install.ps1"), "-Target", self.claude], cwd=self.work, env=self.env(),
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=300)
        out = proc.stdout.decode("utf-8", "replace")
        self.assertEqual(proc.returncode, 0, out + proc.stderr.decode("utf-8", "replace"))
        self.assertIn("Resumen: NUEVO=%d IGUAL=0 ACTUALIZAR=0 MODIFICADO=0 HUERFANO=0" % origin, out.splitlines())
        for rel in product_paths:
            self.assertFalse(os.path.exists(os.path.join(self.claude, *rel.split("/"))), rel)
        code, out, err = self.install()
        self.assertEqual(code, 0, out + err)
        self.assertIn("Resumen: NUEVO=6 IGUAL=%d ACTUALIZAR=0 MODIFICADO=0 HUERFANO=0" % origin, out.splitlines())
        for rel in product_paths:
            self.assertEqual(read(os.path.join(self.claude, *rel.split("/"))),
                             read(os.path.join(ROOT, *rel.split("/"))).replace(b"\r\n", b"\n"), rel)
        files = [p for p, h in tree_hash(self.claude).items() if h != "<dir>"]
        self.assertEqual(len(files), mr.INSTALLED_TREE)
        self.assertEqual(tree_hash(self.decoy), self.decoy_before)

    def product_env(self):
        env = dict((k, v) for k, v in self.env().items() if not k.upper().startswith("GIT_"))
        env.update({"GIT_CEILING_DIRECTORIES": self.tmp, "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull})
        return env

    def test_a26_the_installed_launcher_runs_the_whole_product_flow(self):
        # Limite declarado: el ajuste de reloj de mas abajo edita product.json por fuera de sl_cli (escritura directa del
        # archivo de pruebas, validada con sp.validate_state), porque el reloj real no deja que las llamadas sinteticas caigan
        # dentro del intervalo.
        code, out, err = self.install()
        self.assertEqual(code, 0, out + err)
        proj = os.path.join(self.tmp, "proj")
        os.makedirs(proj)
        env = self.product_env()
        git = shutil.which("git")
        if git:
            for args in (["init", "-q"], ["symbolic-ref", "HEAD", "refs/heads/main"]):
                self.assertEqual(subprocess.run([git] + args, cwd=proj, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                                stderr=subprocess.PIPE, timeout=60).returncode, 0)
        else:
            os.makedirs(os.path.join(proj, ".git"))
        area = os.path.join(proj, "docs", "product")
        state_path = os.path.join(area, "product.json")

        def go(*args, expect=0):
            proc = subprocess.run([sys.executable, "-I", "-B", self.installed] + list(args), cwd=proj, env=env,
                                  stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=600)
            out, err = proc.stdout.decode("utf-8"), proc.stderr.decode("utf-8")
            self.assertEqual(proc.returncode, expect, "%s: %s%s" % (args, out, err))
            return out, err

        def token(*args):
            snapshot = tree_hash(proj)
            out, err = go(*args)
            self.assertEqual(tree_hash(proj), snapshot, args)  # la vista previa no escribe
            found = re.findall(r"Huella del plan de producto: ([0-9a-f]{12})\.", out)
            self.assertEqual(len(found), 1, out)
            return found[0]

        def fake(*args):
            snapshot = tree_hash(proj)
            go(*args, "--confirm", "0" * 12, expect=1)
            self.assertEqual(tree_hash(proj), snapshot, args)  # la huella falsa no escribe

        def state():
            return sp.parse_state(read(state_path).decode("ascii"))

        # PRD: estado, vista previa, huella equivocada y aprobacion
        prd = pr.prd_text()
        write(os.path.join(area, "PRD.md"), prd)
        out, err = go("prd")
        self.assertIn("Estado del PRD: Draft", out.splitlines())
        tok = token("prd", "approve")
        fake("prd", "approve")
        out, err = go("prd", "approve", "--confirm", tok)
        self.assertIn("Guardado: docs/product/product.json", out)
        self.assertEqual(state()["prd"]["sha256"], hashlib.sha256(prd.encode("utf-8")).hexdigest())
        self.assertTrue(any(l.startswith("Estado del PRD: Approved") for l in go("prd")[0].splitlines()))
        # backlog: tarjetas nuevas, tablero y admision en dos pasos
        write(os.path.join(area, "cards", "c01-login.md"), pr.card_text(id="c01", slug="login", dependencies="-", priority="30"))
        write(os.path.join(area, "cards", "c02-logout.md"),
              pr.card_text(id="c02", slug="logout", title="Logout", dependencies="-", priority="20", estimate="5"))
        go("backlog")
        tok = token("backlog", "admit")
        fake("backlog", "admit")
        out, err = go("backlog", "admit", "--confirm", tok)
        self.assertIn("Guardado: docs/product/product.json", out)
        self.assertEqual(sorted(state()["cards"]), ["c01", "c02"])
        self.assertIn(", 0 nuevas sin admitir,", go("backlog")[0])
        # sprint: planificacion, inicio en dos pasos
        go("sprint", "set", "budget", "2000000")
        go("sprint", "set", "branch", "main")
        go("sprint", "add", "c01")
        go("sprint", "add", "c02")
        tok = token("sprint", "start")
        fake("sprint", "start")
        go("sprint", "start", "--confirm", tok)
        self.assertEqual(state()["sprints"][0]["state"], "open")
        # next: solo sl_cli, no escribe nada
        before = tree_hash(proj)
        out, err = go("sprint", "next")
        self.assertEqual(tree_hash(proj), before)
        self.assertEqual(re.findall(r"^Tarjeta: (\S+)$", out, re.M), ["c02"], out)
        self.assertIn("Rama de integracion: main", out.splitlines())
        self.assertEqual(len(re.findall(r"^ID: \S+$", out, re.M)), 1, out)
        key = "c02"
        # move doing fija el ID y abre el intervalo
        out, err = go("sprint", "move", key, "doing")
        self.assertRegex(out, r"ID de la tarjeta: \S+ \(rama card/\S+\)")
        self.assertEqual(state()["cards"][key]["state"], "doing")
        # el reloj es el real: se retrasa una hora el inicio del sprint y el intervalo para que las llamadas sinteticas caigan dentro
        data = state()
        shift = datetime.timedelta(hours=1)
        fmt = "%Y-%m-%dT%H:%M:%SZ"
        back = lambda text: (datetime.datetime.strptime(text, fmt) - shift).strftime(fmt)
        data["sprints"][0]["started"] = back(data["sprints"][0]["started"])
        data["cards"][key]["intervals"] = [[back(a), b] for a, b in data["cards"][key]["intervals"]]
        self.assertEqual(sp.validate_state(data), [])
        write(state_path, sp.serialize_state(data))
        opened = datetime.datetime.strptime(data["cards"][key]["intervals"][0][0], fmt)
        tree = us.Tree(self.tmp, claude_name="claude")
        folder = us.folder_name_for(proj)
        for n, minutes in enumerate((10, 20), 1):
            start = (opened + datetime.timedelta(minutes=minutes)).strftime(fmt)
            end = (opened + datetime.timedelta(minutes=minutes, seconds=30)).strftime(fmt)
            tree.subagent(folder, "sess", "a%d" % n, [us.user(start), us.assistant("msg-%d" % n, end,
                                                                                   usage_value=us.usage(inp=10, out=5, cache_w=2, cache_r=3))])
        out, err = go("sprint", "measure")
        measure = state()["cards"][key]["measure"]
        self.assertEqual((measure["calls"], measure["input_tokens"], measure["output_tokens"]), (2, 20, 10), measure)
        self.assertEqual(state()["sprints"][0]["measured_tokens"], 40)
        go("sprint", "move", key, "done")
        self.assertEqual(state()["cards"][key]["state"], "done")
        # cierre en dos pasos: registro, estado y arrastre
        tok = token("sprint", "close")
        fake("sprint", "close")
        self.assertFalse(os.path.exists(os.path.join(area, "sprints", "s1.md")))
        out, err = go("sprint", "close", "--confirm", tok)
        self.assertIn("Guardado: docs/product/sprints/s1.md", out)
        self.assertTrue(os.path.isfile(os.path.join(area, "sprints", "s1.md")))
        self.assertGreater(os.path.getsize(os.path.join(area, "sprints", "s1.md")), 0)
        other = "c02" if key == "c01" else "c01"
        mirror = "docs/product/cards/%s" % os.path.basename(
            next(p for p in os.listdir(os.path.join(area, "cards")) if p.startswith(other + "-")))
        self.assertIn("Guardado: " + mirror, out)
        carried = sp.parse_card(read(os.path.join(proj, *mirror.split("/"))).decode("utf-8"), os.path.basename(mirror))
        self.assertEqual((carried["status"], carried["sprint"]), ("Backlog", None))
        self.assertIsNone(carried["branch"])  # la tarjeta arrastrada nunca se inicio: sin rama que conservar
        final = state()
        self.assertEqual(sp.validate_state(final), [])
        self.assertEqual(final["sprints"][0]["state"], "closed")
        other = "c02" if key == "c01" else "c01"
        self.assertEqual((final["cards"][key]["state"], final["cards"][other]["state"]), ("done", "backlog"))
        # el HOME senuelo no se toco en todo el recorrido
        self.assertEqual(tree_hash(self.decoy), self.decoy_before)

    def test_b10_update_from_a_previous_install_adds_the_two_release_skills(self):
        # Fase 13B, T9 (B10): origen previo SINTETICO = el repositorio sin las dos skills de release (los conteos salen de
        # tests/managed_ref.py). Como en Q17 y A26, el resto de archivos del origen previo son los actuales: no cubre ACTUALIZAR.
        release_paths = [p for p in mr.NEW_PATHS if re.match(r"skills/(sl|synclayer)-release/SKILL\.md\Z", p)]
        self.assertEqual(sorted(release_paths), sorted(p for p in mr.PRODUCT_ALLOWED_PATHS if "-release/" in p))
        self.assertEqual(len(release_paths), 2, release_paths)
        old = os.path.join(self.tmp, "old-source")
        os.makedirs(old)
        shutil.copyfile(INSTALL, os.path.join(old, "install.ps1"))
        manifest = json.loads(read(os.path.join(ROOT, "install-manifest.json")))
        manifest["files"] = [e for e in manifest["files"] if e["path"] not in release_paths]
        origin = len(manifest["files"])
        self.assertEqual(origin, mr.MANAGED_FILES - 2)
        write(os.path.join(old, "install-manifest.json"), (json.dumps(manifest, indent=2) + "\n").encode("ascii"))
        for e in manifest["files"]:
            write(os.path.join(old, *e["path"].split("/")), read(os.path.join(ROOT, *e["path"].split("/"))))
        proc = subprocess.run([POWERSHELL, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File",
                               os.path.join(old, "install.ps1"), "-Target", self.claude], cwd=self.work, env=self.env(),
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=300)
        out = proc.stdout.decode("utf-8", "replace")
        self.assertEqual(proc.returncode, 0, out + proc.stderr.decode("utf-8", "replace"))
        self.assertIn("Resumen: NUEVO=%d IGUAL=0 ACTUALIZAR=0 MODIFICADO=0 HUERFANO=0" % origin, out.splitlines())
        for rel in release_paths:
            self.assertFalse(os.path.exists(os.path.join(self.claude, *rel.split("/"))), rel)
        code, out, err = self.install()
        self.assertEqual(code, 0, out + err)
        self.assertIn("Resumen: NUEVO=2 IGUAL=%d ACTUALIZAR=0 MODIFICADO=0 HUERFANO=0" % origin, out.splitlines())
        for rel in release_paths:
            self.assertEqual(read(os.path.join(self.claude, *rel.split("/"))),
                             read(os.path.join(ROOT, *rel.split("/"))).replace(b"\r\n", b"\n"), rel)
        files = [p for p, h in tree_hash(self.claude).items() if h != "<dir>"]
        self.assertEqual(len(files), mr.INSTALLED_TREE)
        self.assertEqual(tree_hash(self.decoy), self.decoy_before)

    def test_b10_the_installed_launcher_runs_the_release_flow(self):
        # Fase 13B, T9 (B10): instalacion real a una carpeta temporal y, con el lanzador INSTALADO, release init, remote, cut, notes y guard
        # en un proyecto temporal con git aislado y un HOME senuelo intacto. Sin red y sin `gh`. La skill (las tres preguntas, los commits
        # y el push) no corre aqui: el push con git real lo prueba tests/test_release_git.py.
        code, out, err = self.install()
        self.assertEqual(code, 0, out + err)
        self.assertIn("Resumen: NUEVO=%d IGUAL=0 ACTUALIZAR=0 MODIFICADO=0 HUERFANO=0" % mr.MANAGED_FILES, out.splitlines())
        self.assertEqual(len([p for p, h in tree_hash(self.claude).items() if h != "<dir>"]), mr.INSTALLED_TREE)
        proj = os.path.join(self.tmp, "proj")
        os.makedirs(proj)
        env = self.product_env()
        git = shutil.which("git")
        if git:
            for args in (["init", "-q"], ["symbolic-ref", "HEAD", "refs/heads/main"]):
                self.assertEqual(subprocess.run([git] + args, cwd=proj, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                                stderr=subprocess.PIPE, timeout=60).returncode, 0)
        else:
            os.makedirs(os.path.join(proj, ".git"))
        area = os.path.join(proj, "docs", "product")
        state_path = os.path.join(area, "product.json")
        history = os.path.join(proj, "HISTORY.md")
        token_re = re.compile(r"Huella del plan de producto: ([0-9a-f]{12})\.")

        def go(*args, expect=0):
            proc = subprocess.run([sys.executable, "-I", "-B", self.installed] + list(args), cwd=proj, env=env,
                                  stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=600)
            out, err = proc.stdout.decode("utf-8"), proc.stderr.decode("utf-8")
            self.assertEqual(proc.returncode, expect, "%s: %s%s" % (args, out, err))
            return out, err

        def two_steps(*args):
            snapshot = tree_hash(proj)
            out, err = go(*args)
            self.assertEqual(tree_hash(proj), snapshot, args)   # la vista previa no escribe
            found = token_re.findall(out)
            self.assertEqual(len(found), 1, out)
            go(*(list(args) + ["--confirm", "0" * 12]), expect=1)
            self.assertEqual(tree_hash(proj), snapshot, args)   # la huella falsa no escribe
            go(*(list(args) + ["--confirm", found[0]]))
            return out

        def state():
            return sp.parse_state(read(state_path).decode("ascii"))

        utc_day = lambda: datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")
        # la fecha de los titulos sale de la linea `Fecha:` de la vista previa de `release cut` (no del reloj de la prueba): asi no falla al cruzar
        # medianoche UTC entre la escritura de HISTORY.md y el corte; empieza con el reloj y se fija con la primera vista previa
        release_day = [utc_day()]

        def history_text(*versions):
            # la fecha del titulo de la version nueva debe ser la fecha UTC de la release (release cut)
            lines = ["# Historial", "", "## [Sin publicar]", "", "### Pendiente", "", "- nada", ""]
            for version in versions:
                lines += ["## [%s] - %s" % (version, release_day[0]), "", "- cambio %s" % version, ""]
            return "\n".join(lines).encode("utf-8")

        write(history, history_text("1.0.0"))
        out, err = go("release")
        self.assertIn("Estado del producto: ausente", out.splitlines())
        self.assertIn("Version base: 1.0.0", out.splitlines())
        # init: dos pasos
        two_steps("release", "init", "main")
        self.assertEqual((state()["version"], state()["config"]["integration_branch"], "remote" in state()["config"]), ("1.0.0", "main", False))
        self.assertIn("Remoto: origin (por defecto)", go("release")[0].splitlines())
        # remote: dos pasos
        two_steps("release", "remote", "publico")
        self.assertEqual(state()["config"]["remote"], "publico")
        self.assertIn("Remoto: publico (fijado en product.json)", go("release")[0].splitlines())
        # una tarjeta terminada: escritura directa del archivo de pruebas, validada con sp.validate_state (no hay un camino de sl_cli corto)
        data = state()
        data["cards"] = {"c01": {"slug": "login", "state": "done", "sprint": None, "points": 3, "id": "s1-c01-login", "intervals": [],
                                 "measure": None, "release": None}}
        self.assertEqual(sp.validate_state(data), [])
        write(state_path, sp.serialize_state(data))
        write(os.path.join(area, "cards", "c01-login.md"), pr.card_text(id="c01", slug="login", dependencies="-"))
        # cut: sin notas no hay huella; con notas, dos pasos
        out, err = go("release", "cut", "minor")
        self.assertIn("Notas: faltan", out.splitlines())
        self.assertEqual(token_re.findall(out), [])
        release_day[0] = re.search(r"^Fecha: (\d{4}-\d{2}-\d{2})$", out, re.M).group(1)
        write(history, history_text("1.1.0", "1.0.0"))
        go("release", "cut", "1.1.0", expect=2)
        day_before = utc_day()
        out = two_steps("release", "cut", "minor")
        day_after = utc_day()
        self.assertIn("Version: 1.0.0 -> 1.1.0", out.splitlines())
        self.assertIn("Etiqueta: v1.1.0", out.splitlines())
        self.assertIn("Tarjetas incluidas: 1", out.splitlines())
        final = state()
        self.assertEqual((final["version"], final["config"]["remote"], final["cards"]["c01"]["release"]), ("1.1.0", "publico", "1.1.0"))
        self.assertIn(final["releases"][0]["date"], {day_before, day_after})   # la fecha UTC del registro, no comparada consigo misma
        self.assertEqual(final["releases"], [{"version": "1.1.0", "date": final["releases"][0]["date"], "cards": ["c01"]}])
        self.assertEqual(sp.validate_state(final), [])
        # notes: sin .synclayer no escribe (exit 1); con el .gitignore exacto escribe el cuerpo de la seccion 1.1.0
        syn = os.path.join(proj, ".synclayer")
        go("release", "notes", expect=1)
        self.assertFalse(os.path.exists(syn))
        write(os.path.join(syn, ".gitignore"), "*\n")
        out, err = go("release", "notes")
        self.assertIn("Version: 1.1.0", out.splitlines())
        self.assertEqual(read(os.path.join(syn, "release-notes.md")), b"<!-- synclayer-release-notes v1 -->\n- cambio 1.1.0\n")
        go("release", "notes", "x", expect=2)
        # guard: solo lectura, mismo valor dos veces (necesita un .git real)
        if git:
            before = tree_hash(proj)
            first = re.findall(r"^Guarda de \.git: ([0-9a-f]{12})$", go("release", "guard")[0], re.M)
            self.assertEqual(len(first), 1)
            self.assertEqual(re.findall(r"^Guarda de \.git: ([0-9a-f]{12})$", go("release", "guard")[0], re.M), first)
            self.assertEqual(tree_hash(proj), before)
        # el HOME senuelo no se toco en todo el recorrido
        self.assertEqual(tree_hash(self.decoy), self.decoy_before)

    def test_c05_update_from_a_previous_install_adds_the_two_board_skills(self):
        # c05, T7: origen previo SINTETICO = el repositorio sin las dos skills de board (los conteos salen de tests/managed_ref.py).
        # Como en Q17, A26 y B10, el resto de archivos del origen previo son los actuales: no cubre ACTUALIZAR.
        board_paths = [p for p in mr.NEW_PATHS if re.match(r"skills/(sl|synclayer)-board/SKILL\.md\Z", p)]
        self.assertEqual(sorted(board_paths), sorted(p for p in mr.PRODUCT_ALLOWED_PATHS if "-board/" in p))
        self.assertEqual(len(board_paths), 2, board_paths)
        old = os.path.join(self.tmp, "old-source")
        os.makedirs(old)
        shutil.copyfile(INSTALL, os.path.join(old, "install.ps1"))
        manifest = json.loads(read(os.path.join(ROOT, "install-manifest.json")))
        manifest["files"] = [e for e in manifest["files"] if e["path"] not in board_paths]
        origin = len(manifest["files"])
        self.assertEqual(origin, mr.MANAGED_FILES - 2)
        write(os.path.join(old, "install-manifest.json"), (json.dumps(manifest, indent=2) + "\n").encode("ascii"))
        for e in manifest["files"]:
            write(os.path.join(old, *e["path"].split("/")), read(os.path.join(ROOT, *e["path"].split("/"))))
        proc = subprocess.run([POWERSHELL, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File",
                               os.path.join(old, "install.ps1"), "-Target", self.claude], cwd=self.work, env=self.env(),
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=300)
        out = proc.stdout.decode("utf-8", "replace")
        self.assertEqual(proc.returncode, 0, out + proc.stderr.decode("utf-8", "replace"))
        self.assertIn("Resumen: NUEVO=%d IGUAL=0 ACTUALIZAR=0 MODIFICADO=0 HUERFANO=0" % origin, out.splitlines())
        for rel in board_paths:
            self.assertFalse(os.path.exists(os.path.join(self.claude, *rel.split("/"))), rel)
        code, out, err = self.install()
        self.assertEqual(code, 0, out + err)
        self.assertIn("Resumen: NUEVO=2 IGUAL=%d ACTUALIZAR=0 MODIFICADO=0 HUERFANO=0" % origin, out.splitlines())
        for rel in board_paths:
            self.assertEqual(read(os.path.join(self.claude, *rel.split("/"))),
                             read(os.path.join(ROOT, *rel.split("/"))).replace(b"\r\n", b"\n"), rel)
        files = [p for p, h in tree_hash(self.claude).items() if h != "<dir>"]
        self.assertEqual(len(files), mr.INSTALLED_TREE)
        self.assertEqual(tree_hash(self.decoy), self.decoy_before)

    def test_c05_the_installed_launcher_runs_the_board_forms_that_do_not_reach_the_network(self):
        # c05, T7: instalacion real a una carpeta temporal y, con el lanzador INSTALADO, `board` (vista previa local), `board init` (dos
        # pasos con huella), las formas invalidas y `board read --confirm` con huella falsa o sin credenciales. NINGUNA llega a la red:
        # `board read` con la huella buena y `board write` abririan una conexion real con el transporte de produccion, y el lanzador
        # corre sl_cli en OTRO proceso (no hay forma limpia de inyectarle el transporte simulado: no se inventa una puerta de
        # produccion). Esas dos formas se prueban en proceso con FakeTrello en tests/test_sl_board_engine.py y con git real en
        # tests/test_board_git.py. Las credenciales se generan por corrida; nunca hay red ni credenciales reales.
        import secrets as sec
        import sl_boardmap as bm
        code, out, err = self.install()
        self.assertEqual(code, 0, out + err)
        self.assertIn("Resumen: NUEVO=%d IGUAL=0 ACTUALIZAR=0 MODIFICADO=0 HUERFANO=0" % mr.MANAGED_FILES, out.splitlines())
        self.assertEqual(len([p for p, h in tree_hash(self.claude).items() if h != "<dir>"]), mr.INSTALLED_TREE)
        names = ("SYNCLAYER_TRELLO_KEY", "SYNCLAYER_TRELLO_TOKEN")
        creds = {names[0]: "k" + sec.token_hex(12), names[1]: "t" + sec.token_hex(16)}
        proj = os.path.join(self.tmp, "proj")
        area = os.path.join(proj, "docs", "product")
        os.makedirs(os.path.join(proj, ".git"))
        prd = pr.prd_text()
        write(os.path.join(area, "PRD.md"), prd)
        data = pr.state_dict()
        data["prd"] = {"sha256": hashlib.sha256(prd.encode("utf-8")).hexdigest(), "approved": "2026-12-10T15:00:00Z"}
        data["config"]["integration_branch"] = "main"
        data["cards"] = {"c01": {"slug": "login", "state": "backlog", "sprint": None, "points": None, "id": None, "intervals": [],
                                 "measure": None, "release": None}}
        self.assertEqual(sp.validate_state(data), [])
        write(os.path.join(area, "product.json"), sp.serialize_state(data))
        write(os.path.join(area, "cards", "c01-login.md"), pr.card_text(id="c01", slug="login", dependencies="-"))
        board_path = os.path.join(area, "board.json")
        seen = []

        def go(*args, expect=0, with_creds=False):
            env = dict((k, v) for k, v in self.env().items() if k.upper() not in names)
            if with_creds:
                env.update(creds)
            proc = subprocess.run([sys.executable, "-I", "-B", self.installed] + list(args), cwd=proj, env=env,
                                  stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=600)
            out, err = proc.stdout.decode("utf-8"), proc.stderr.decode("utf-8")
            seen.append(out + err)
            self.assertEqual(proc.returncode, expect, "%s: %s%s" % (args, out, err))
            return out, err

        # sin tablero y sin credenciales: estado local, sin huella de lectura, sin escribir
        snapshot = tree_hash(proj)
        out, err = go("board")
        lines = out.splitlines()
        self.assertEqual(lines[0], "Alcance: proyecto " + proj)
        self.assertIn("Tablero: sin configurar", lines)
        self.assertIn("Mapa: sin mapa", lines)
        self.assertIn("Credenciales de Trello: no definidas", lines)
        self.assertIn(sl_cli.MSG_BOARD_NO_TOKEN_NOBOARD, lines)
        self.assertFalse([l for l in lines if l.startswith("Huella de la lectura")], out)
        self.assertTrue([l for l in lines if l.startswith("| c01 | Backlog |")], out)   # la vista previa local de la tarjeta
        self.assertEqual(tree_hash(proj), snapshot)
        # las variables llegan al hijo de `board` (con credenciales dice `definidas`) y no se imprimen
        out, err = go("board", with_creds=True)
        self.assertIn("Credenciales de Trello: definidas", out.splitlines())
        self.assertEqual(tree_hash(proj), snapshot)
        # formas invalidas: exit 2 sin escribir (del lanzador o de sl_cli)
        list_id = "5e" + "0" * 22
        for args in (["board", "init"], ["board", "init", list_id.upper()], ["board", "init", "abc"], ["board", "init", list_id[:-1]],
                     ["board", "read"], ["board", "read", "extra", "--confirm", "0" * 12], ["board", "write"],
                     ["board", "write", "c01"], ["board", "write", "x1", "--confirm", "0" * 12], ["board", "extra"],
                     ["board", "--confirm", "0" * 12], ["board", "write", "c01", "--confirm", "abc"]):
            with self.subTest(args=args):
                go(*args, expect=2, with_creds=True)
                self.assertEqual(tree_hash(proj), snapshot)
        # board read con huella falsa o sin tablero ni credenciales: exit 1, sin escribir, sin eco (nunca se llega a la red)
        go("board", "read", "--confirm", "0" * 12, expect=1)
        go("board", "write", "c01", "--confirm", "0" * 12, expect=1)
        self.assertEqual(tree_hash(proj), snapshot)
        # init: dos pasos con huella; la vista previa no escribe, la huella falsa tampoco, la buena crea board.json
        out, err = go("board", "init", list_id)
        found = re.findall(r"Huella del alta del tablero: ([0-9a-f]{12})\.", out)
        self.assertEqual(len(found), 1, out)
        self.assertIn("Lista de Trello: " + list_id, out.splitlines())
        self.assertEqual(tree_hash(proj), snapshot)
        go("board", "init", list_id, "--confirm", "0" * 12, expect=1)
        self.assertFalse(os.path.exists(board_path))
        self.assertEqual(tree_hash(proj), snapshot)
        go("board", "init", "5f" + "0" * 22, "--confirm", found[0], expect=1)   # la huella es de OTRA lista
        self.assertFalse(os.path.exists(board_path))
        out, err = go("board", "init", list_id, "--confirm", found[0])
        self.assertIn("Guardado: docs/product/board.json", out.splitlines())
        self.assertEqual(read(board_path), bm.serialize_board({"schema": 1, "list": list_id}).encode("ascii"))
        self.assertEqual(sorted(os.listdir(area)), ["PRD.md", "board.json", "cards", "product.json"])   # solo board.json es nuevo
        after_init = tree_hash(proj)
        # board.json existente: init se niega (con la huella vieja, con una vista previa nueva y con otra lista), sin tocarlo
        for args in (["board", "init", list_id, "--confirm", found[0]], ["board", "init", list_id],
                     ["board", "init", "5f" + "0" * 22]):
            with self.subTest(args=args):
                out, err = go(*args, expect=1)
                self.assertIn(sl_cli.MSG_BOARD_INIT_EXISTS, err)
                self.assertEqual(tree_hash(proj), after_init)
        # con tablero y credenciales: huella de lectura; con huella falsa o de otra forma, exit 1 sin abrir conexion
        out, err = go("board", with_creds=True)
        lines = out.splitlines()
        self.assertIn("Tablero: lista " + list_id, lines)
        token = [l[len("Huella de la lectura: "):] for l in lines if l.startswith("Huella de la lectura: ")]
        self.assertEqual(len(token), 1, out)
        self.assertRegex(token[0], r"\A[0-9a-f]{12}\Z")
        self.assertNotEqual(token[0], found[0])   # la huella del alta no es la de la lectura
        out, err = go("board", "read", "--confirm", "0" * 12, expect=1, with_creds=True)
        self.assertIn(sl_cli.MSG_BOARD_READ_CHANGED, err)
        out, err = go("board", "read", "--confirm", found[0], expect=1, with_creds=True)   # la huella del alta no confirma una lectura
        self.assertIn(sl_cli.MSG_BOARD_READ_CHANGED, err)
        go("board", "write", "c01", "--confirm", "0" * 12, expect=1)   # SIN credenciales: con ellas, write abriria la red real (L1)
        self.assertEqual(tree_hash(proj), after_init)
        # sin credenciales no hay huella de lectura: la lectura, con cualquier huella, sale 1 sin escribir
        out, err = go("board")
        self.assertIn("Credenciales de Trello: no definidas", out.splitlines())
        self.assertFalse([l for l in out.splitlines() if l.startswith("Huella de la lectura")], out)
        go("board", "read", "--confirm", token[0], expect=1)
        self.assertEqual(tree_hash(proj), after_init)
        # ninguna credencial en ninguna salida ni en ningun archivo (proyecto, instalacion, trabajo y HOME)
        blob = "\n".join(seen)
        needles = [v.encode("ascii") for v in creds.values()]
        for value in creds.values():
            self.assertNotIn(value, blob)
            for i in range(len(value) - 7):
                self.assertNotIn(value[i:i + 8], blob)
        for top in (proj, self.claude, self.work, self.home):
            for base, _dirs, files in os.walk(top):
                for name in files:
                    content = read(os.path.join(base, name))
                    self.assertFalse(any(n in content for n in needles), os.path.join(base, name))
        # el HOME senuelo no se toco en todo el recorrido
        self.assertEqual(tree_hash(self.decoy), self.decoy_before)

    def test_q17_the_installed_launcher_runs_clear_preview_and_confirm(self):
        code, out, err = self.install()
        self.assertEqual(code, 0, out + err)
        proj = os.path.join(self.tmp, "proj")
        marker = sl_cli.CLEAR_MARKER
        write(os.path.join(proj, ".git", "HEAD"), b"ref: refs/heads/x\n")
        write(os.path.join(proj, ".synclayer", "sl-handoff.md"), (marker + "\nRama: x\n").encode("utf-8"))
        write(os.path.join(proj, ".synclayer", "handoff.md"), b"otro traspaso\n")
        write(os.path.join(proj, ".synclayer", ".gitignore"), b"*\n")
        write(os.path.join(proj, "notes.txt"), b"ajeno\n")

        def run_in_proj(*args):
            proc = subprocess.run([sys.executable, "-I", "-B", self.installed] + list(args), cwd=proj, env=self.env(),
                                  stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=600)
            return proc.returncode, proc.stdout.decode("utf-8"), proc.stderr.decode("utf-8")

        before = tree_hash(proj)
        code, out, err = run_in_proj("clear")
        self.assertEqual(code, 0, out + err)
        self.assertIn("Alcance:", out)
        found = re.findall(r"Huella del borrado: ([0-9a-f]{12})\.", out)
        self.assertEqual(len(found), 1, out)
        self.assertEqual(tree_hash(proj), before)
        code, out, err = run_in_proj("clear", "--confirm", "0" * 12)
        self.assertEqual(code, 1, out + err)
        self.assertEqual(tree_hash(proj), before)
        code, out, err = run_in_proj("clear", "--confirm", found[0])
        self.assertEqual(code, 0, out + err)
        after = tree_hash(proj)
        self.assertEqual(after, {k: v for k, v in before.items()
                                 if k != os.path.join(".synclayer", "sl-handoff.md")})
        self.assertEqual(tree_hash(self.decoy), self.decoy_before)

    def test_case41_status_level_dryrun_apply_and_confirm_from_the_installed_launcher(self):
        code, out, err = self.install()
        self.assertEqual(code, 0, out + err)
        self.assertTrue(os.path.isfile(self.installed))
        code, out, err = self.run_it("status")
        self.assertEqual(code, 0, out + err)
        self.assertIn("Nivel de SyncLayer global configurado: 5", out)
        self.assertNotIn(self.tmp.lower(), without_project_line(out + err).lower())
        code, out, err = self.run_it("level", "3", "--global")
        self.assertEqual(code, 0, out + err)
        self.assertEqual(read(os.path.join(self.claude, "synclayer-config.json")), ui_config.serialize_config({"level": 3}))
        before = tree_hash(self.claude)
        code, out, err = self.run_it("dryrun")
        self.assertEqual(code, 0, out + err)
        self.assertIn("Resumen:", out)
        self.assertIn("Instalador: codigo 0", out)
        self.assertEqual(tree_hash(self.claude), before)
        code, out, err = self.run_it("apply")
        self.assertEqual(code, 0, out + err)
        found = re.findall(r"Huella del plan: ([0-9a-f]{12})\.", out)
        self.assertEqual(len(found), 1, out)
        self.assertEqual(tree_hash(self.claude), before)
        code, out, err = self.run_it("apply", "--confirm", found[0])
        self.assertEqual(code, 0, out + err)
        self.assertIn("Instalador: codigo 0", out)
        self.assertNotIn(self.tmp.lower(), (out + err).lower())
        self.assertIn(b"model: opus", read(os.path.join(self.claude, "agents", nm.PLANNER + ".md")))
        self.assertEqual(tree_hash(self.decoy), self.decoy_before)
        # tras aplicar, el plan es todo IGUAL (las skills y el lanzador siguen intactos)
        code, out, err = self.run_it("dryrun")
        self.assertEqual(code, 0, out + err)
        self.assertIn("NUEVO=0", out)
        self.assertIn("MODIFICADO=0", out)


# --- origen valido: misma definicion que Get-SourceProblem ---

SOURCE_GOOD = ["C:" + BS + "Users" + BS + "a b" + BS + "o'k", "D:" + BS + "x", "C:" + BS, "z:" + BS + "a" + BS + "b" + BS,
               "C:" + BS + "caf" + chr(0xE9) + BS + chr(0x4E2D), "C:" + BS + "x" + chr(0x1F600)]
SOURCE_BAD = ["", "-", "//srv/share", BS + BS + "srv" + BS + "share", BS + BS + "?" + BS + "UNC" + BS + "srv" + BS + "share",
              BS + "/srv", BS + BS + "?" + BS + "C:" + BS + "x", "C:", "C:/x", "x" + BS + "y",
              "C:" + BS + "x" + chr(0x85), "C:" + BS + "x" + chr(0x80), "C:" + BS + "x" + chr(0x9F),
              "C:" + BS + "x" + chr(0x202E), "C:" + BS + "x" + chr(0x200B), "C:" + BS + "x" + chr(0xAD),
              "C:" + BS + "x" + chr(0x2066), "C:" + BS + "x." + BS + "y", "C:" + BS + "x " + BS + "y",
              "C:" + BS + "x.", "C:" + BS + "x ", "C:" + BS + "a" + chr(1), "C:" + BS + "a" + chr(0),
              "C:" + BS + "a" + chr(127), "C:" + BS + "a" + chr(10)]
# Cf que el instalador TAMBIEN rechaza (dan "source", no "source_strict"): ZWNJ, ZWJ, U+E0001 y U+1D173.
INSTALLER_CF_TEXTS = ["C:" + BS + "x" + chr(0x200C), "C:" + BS + "x" + chr(0x200D), "C:" + BS + "x" + chr(0xE0001),
                      "C:" + BS + "x" + chr(0x1D173)]
# Los veinte Cf que las tablas Unicode de .NET (5.1) no clasificaban como Format: hasta la Fase 11 (T1) el instalador los
# aceptaba; ahora los rechaza por punto de codigo (lista cerrada) y por Cn.
INSTALLER_BLIND_CF = [0x890, 0x891, 0x8E2, 0x110CD] + list(range(0x13430, 0x13440))
# Lo que el lanzador rechaza con el mensaje estricto (decision de T9): otras categorias, selectores de variante, ':' y
# caracteres reservados, mas los Cf de arriba. Desde la Fase 11 (T1) el instalador lo rechaza tambien.
LAUNCHER_STRICT_TEXTS = (["C:" + BS + "x" + chr(c) for c in (0x2028, 0x2029, 0xE000, 0x0378, 0xD800, 0xFE0F, 0x034F, 0xE0100,
                                                          0xF0000)] +
                     ["C:" + BS + "x" + chr(c) for c in INSTALLER_BLIND_CF] +
                     ["C:" + BS + "x:s", "C:" + BS + "x*", "C:" + BS + "x?", "C:" + BS + "x<", "C:" + BS + 'x"',
                      "C:" + BS + "x|", "C:" + BS + "x>"])


def powershell_verdicts(tmp, sources, fn_text=None):
    """Veredicto de Get-SourceProblem de install.ps1 (Windows PowerShell 5.1) por cada texto: 'OK' o 'PROBLEM'."""
    lines = []
    for s in sources:
        if s in ("", "-"):
            lines.append("-")
            continue
        raw = s.encode("utf-16-le", "surrogatepass")
        lines.append(",".join("%04x" % (raw[i] | raw[i + 1] << 8) for i in range(0, len(raw), 2)))
    text = read(INSTALL).decode("ascii").replace("\r\n", "\n")
    start = text.index("function Get-SourceProblem(")
    fn = fn_text or text[start:text.index("\n}\n", start) + 3]
    harness = ("$ErrorActionPreference = 'Stop'\n" + fn +
               "foreach ($line in [System.IO.File]::ReadAllLines($args[0])) {\n"
               "    $s = ''\n"
               "    if ($line -ne '-') {\n"
               "        $sb = New-Object System.Text.StringBuilder\n"
               "        foreach ($h in $line.Split(',')) { [void]$sb.Append([char][System.Convert]::ToInt32($h, 16)) }\n"
               "        $s = $sb.ToString()\n"
               "    }\n"
               "    $p = Get-SourceProblem $s\n"
               "    if ($null -eq $p) { [System.Console]::Out.WriteLine('OK') } else { [System.Console]::Out.WriteLine('PROBLEM') }\n"
               "}\n")
    script = os.path.join(tmp, "src.ps1")
    data = os.path.join(tmp, "origenes.txt")
    write(script, harness.encode("ascii"))
    write(data, "\n".join(lines).encode("ascii") + b"\n")
    proc = subprocess.run([POWERSHELL, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", script,
                           data], cwd=tmp, timeout=120, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE)
    if proc.returncode != 0:
        raise AssertionError(proc.stderr.decode("utf-8", "replace"))
    return proc.stdout.decode("ascii").split()


class SourceDefinition(unittest.TestCase):
    """El origen se valida con la misma definicion que el instalador (corpus de T3) y con mas rechazos."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="sl-launcher-src-")
        self.addCleanup(shutil.rmtree, self.tmp, True)

    @unittest.skipUnless(os.name == "nt", "la definicion es de rutas de Windows")
    def test_the_blind_cf_characters_are_category_cf_and_twenty(self):
        self.assertEqual(len(INSTALLER_BLIND_CF), 20)
        for c in INSTALLER_BLIND_CF:
            self.assertEqual(unicodedata.category(chr(c)), "Cf", hex(c))

    @unittest.skipUnless(os.name == "nt" and POWERSHELL, NO_POWERSHELL)
    def test_it_agrees_with_get_source_problem_on_the_whole_corpus(self):
        corpus = SOURCE_GOOD + SOURCE_BAD + INSTALLER_CF_TEXTS + LAUNCHER_STRICT_TEXTS
        verdicts = powershell_verdicts(self.tmp, corpus)
        self.assertEqual(len(verdicts), len(corpus))
        got = dict(zip(range(len(corpus)), verdicts))
        # sobre el corpus de T3 coinciden exactamente
        for i, s in enumerate(SOURCE_GOOD + SOURCE_BAD):
            with self.subTest(t3=s):
                self.assertEqual(L.source_text_problem(s), got[i] == "PROBLEM")
        # Fase 11, T1: ya no hay texto que solo rechace el lanzador; lo que el instalador rechaza de mas (Cn por las
        # tablas de .NET, limite D38) no esta en este corpus, que es el del lanzador
        for i, s in enumerate(corpus):
            with self.subTest(any=ascii(s)):
                self.assertEqual(L.source_text_problem(s), got[i] == "PROBLEM")

    @unittest.skipUnless(os.name == "nt" and POWERSHELL, NO_POWERSHELL)
    def test_the_installer_rejects_everything_the_launcher_rejects(self):
        """R3 (Fase 11, T1): todo texto que _text_reason rechaza lo rechaza Get-SourceProblem, y ningun Cf de unicodedata
        queda aceptado por el instalador (si no, reinstalar no arreglaria el rechazo del lanzador: bucle)."""
        all_cf = ["C:" + BS + "x" + chr(c) for c in range(0x110000) if unicodedata.category(chr(c)) == "Cf"]
        corpus = SOURCE_GOOD + SOURCE_BAD + INSTALLER_CF_TEXTS + LAUNCHER_STRICT_TEXTS + all_cf
        verdicts = powershell_verdicts(self.tmp, corpus)
        self.assertEqual(len(verdicts), len(corpus))
        for s, verdict in zip(corpus, verdicts):
            if L._text_reason(s) is not None:
                with self.subTest(source=ascii(s)):
                    self.assertEqual(verdict, "PROBLEM")
        for s, verdict in zip(all_cf, verdicts[len(corpus) - len(all_cf):]):
            with self.subTest(cf=hex(ord(s[-1]))):
                self.assertEqual(verdict, "PROBLEM")
        for s, verdict in zip(SOURCE_GOOD, verdicts):
            with self.subTest(good=ascii(s)):
                self.assertEqual(verdict, "OK")

    @unittest.skipUnless(os.name == "nt" and POWERSHELL, NO_POWERSHELL)
    def test_the_rejection_check_fails_when_a_rule_is_removed(self):
        """Control de mutacion de R3: quitar una regla de Get-SourceProblem deja pasar algun texto del corpus."""
        text = read(INSTALL).decode("ascii").replace("\r\n", "\n")
        start = text.index("function Get-SourceProblem(")
        fn = text[start:text.index("\n}\n", start) + 3]
        cat = "$cat -eq [System.Globalization.UnicodeCategory]::"
        corpus = INSTALLER_CF_TEXTS + LAUNCHER_STRICT_TEXTS
        mutants = {"formato": cat + "Format", "uso privado": cat + "PrivateUse", "selectores": "($cp -ge 0xFE00 -and $cp -le 0xFE0F)",
                   "dos puntos": "$cp -eq 58"}
        for label, cond in mutants.items():
            with self.subTest(rule=label):
                self.assertEqual(fn.count(cond), 1)
                self.assertIn("OK", powershell_verdicts(self.tmp, corpus, fn.replace(cond, "$false")))
        # los veinte Cf se cubren por tres reglas que se solapan: quitadas juntas, pasan
        mutant = fn
        for cond in (cat + "Format", "$strictCf -contains $cp", cat + "OtherNotAssigned"):
            self.assertEqual(fn.count(cond), 1)
            mutant = mutant.replace(cond, "$false")
        blind = ["C:" + BS + "x" + chr(c) for c in INSTALLER_BLIND_CF]
        self.assertIn("OK", powershell_verdicts(self.tmp, blind, mutant))

    def test_the_resolved_real_clone_is_accepted(self):
        if L.source_text_problem(ROOT) or L._walk_problem(ROOT):
            self.skipTest("el clon esta bajo un punto de reanalisis")
        real = L.resolve_source(ROOT)
        self.assertTrue(os.path.samefile(real, ROOT))

    def test_a_missing_or_file_path_is_refused(self):
        for path in (os.path.join(self.tmp, "no-existe"), INSTALL):
            with self.subTest(path=os.path.basename(path)):
                if path == INSTALL:
                    self.assertTrue(os.path.isfile(path))
                    # un archivo pasa el texto pero el clon sin tools/ lo rechaza en find_clone
                    pointer_dir = os.path.join(self.tmp, "c")
                    write(os.path.join(pointer_dir, "synclayer-source.json"), pointer_bytes(path))
                    with self.assertRaises(L.LauncherError) as ctx:
                        L.find_clone(pointer_dir)
                    self.assertIn(ctx.exception.reason, ("source", "clone"))
                else:
                    with self.assertRaises(L.LauncherError):
                        L.resolve_source(path)


# --- verificadores estaticos con control de mutacion ---

ALLOWED_IMPORTS = {"json", "os", "re", "stat", "subprocess", "sys", "unicodedata", "ctypes"}
ENV_READERS = {"environ", "getenv", "expanduser", "expandvars"}
FORBIDDEN_TEXT = ("-Force", "-BackupDir", "shell=True", "shell = True", "os.system", "os.popen")
CTYPES_ALLOWED_CHAIN = ["ctypes", "windll", "kernel32", "GetDriveTypeW"]
PROCESS_PREFIXES = ("spawn", "exec", "posix_spawn")
FORBIDDEN_NAMES = frozenset(("environb", "getenvb", "shutil", "fdopen"))
OS_WRITE_ATTRS = frozenset(("remove", "unlink", "replace", "rename", "renames", "mkdir", "makedirs", "rmdir",
                            "removedirs", "truncate", "ftruncate", "write", "chmod", "fchmod", "symlink", "link",
                            "utime", "chown", "kill", "putenv", "unsetenv"))
SUBPROCESS_ALLOWED = frozenset(("run", "DEVNULL", "TimeoutExpired"))
PATH_WRITE_ATTRS = frozenset(("write_text", "write_bytes", "touch"))
WRITE_FLAGS = frozenset(("O_WRONLY", "O_RDWR", "O_CREAT", "O_TRUNC", "O_APPEND", "O_EXCL"))
FLAGS_ALLOWED_STRINGS = frozenset(("O_BINARY", "O_NOFOLLOW"))


def static_problems(text):
    """Problemas del texto del lanzador: no ASCII, banderas o llamadas prohibidas, roles, imports fuera de la
    biblioteca estandar, lectura del entorno fuera de child_env y llamadas a procesos distintas de la unica run."""
    problems = []
    if not text.isascii():
        problems.append("not-ascii")
    for word in FORBIDDEN_TEXT:
        if word in text:
            problems.append("text:" + word)
    for name in list(nm.ROLES) + list(nm.LEGACY):
        if re.search(r"(?<![A-Za-z0-9_])" + re.escape(name) + r"(?![A-Za-z0-9_])", text, re.I):
            problems.append("role:" + name)
    if re.search(r"[A-Za-z0-9_.-]+/plans/", text):
        problems.append("plans-literal")
    if re.search(r"\bshell\s*=(?!=)", text):
        problems.append("text:shell=")
    tree = ast.parse(text)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name not in ALLOWED_IMPORTS:
                    problems.append("import:" + alias.name)
                if alias.asname is not None:
                    problems.append("import-as:" + alias.name)
        elif isinstance(node, ast.ImportFrom):
            problems.append("from-import:" + str(node.module))
        elif isinstance(node, ast.Call):
            f = node.func
            dotted = f.attr if isinstance(f, ast.Attribute) else (f.id if isinstance(f, ast.Name) else "")
            if any(k.arg == "shell" for k in node.keywords):
                problems.append("shell-keyword")
            if dotted in ("Popen", "call", "check_call", "check_output", "system", "popen", "startfile", "spawnl",
                          "exec", "eval", "__import__", "execv", "execl", "run_path"):
                problems.append("call:" + dotted)
    parents = {}
    for node in ast.walk(tree):
        for child in ast.iter_child_nodes(node):
            parents[id(child)] = node
    problems += capability_problems(tree, parents)
    for node in ast.walk(tree):
        name = node.attr if isinstance(node, ast.Attribute) else (node.id if isinstance(node, ast.Name) else None)
        if name in ENV_READERS:
            cur = node
            while id(cur) in parents and not isinstance(cur, ast.FunctionDef):
                cur = parents[id(cur)]
            owner = cur.name if isinstance(cur, ast.FunctionDef) else "<module>"
            if owner != "child_env":
                problems.append("env:%s in %s" % (name, owner))
    runs = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
            and n.func.attr == "run" and isinstance(n.func.value, ast.Name) and n.func.value.id == "subprocess"]
    if len(runs) != 1:
        problems.append("runs:%d" % len(runs))
    else:
        call = runs[0]
        if sorted(k.arg for k in call.keywords) != ["cwd", "env", "stdin", "timeout"]:
            problems.append("run-keywords")
        if not (len(call.args) == 1 and isinstance(call.args[0], ast.Name) and call.args[0].id == "argv"):
            problems.append("run-args")
        kws = {k.arg: k.value for k in call.keywords}
        env = kws.get("env")
        if not (isinstance(env, ast.Call) and isinstance(env.func, ast.Name) and env.func.id == "child_env"
                and not env.args and len(env.keywords) == 1 and env.keywords[0].arg == "subcommand"
                and isinstance(env.keywords[0].value, ast.Name) and env.keywords[0].value.id == "subcommand"):
            problems.append("run-env")
        timeout_kw = kws.get("timeout")
        if not (isinstance(timeout_kw, ast.Name) and timeout_kw.id == "RUN_TIMEOUT"):
            problems.append("run-timeout")
        cwd_kw = kws.get("cwd")
        if not (isinstance(cwd_kw, ast.Name) and cwd_kw.id == "clone"):
            problems.append("run-cwd")
    getcwd = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
              and n.func.attr == "getcwd"]
    if len(getcwd) != 1:
        problems.append("getcwd:%d" % len(getcwd))
    return problems


def _name_of(node):
    if isinstance(node, ast.Attribute):
        return node.attr
    if isinstance(node, ast.Name):
        return node.id
    return None


def capability_problems(tree, parents):
    """Lo que el lanzador no puede hacer: de ctypes solo la cadena exacta de GetDriveTypeW; ningun nombre que lance o
    reemplace procesos (spawn, exec, posix_spawn; sys.executable es el interprete, no una llamada); ningun shell=;
    nada de os.environb; y no escribe ni borra (open con modo de escritura, os.remove y compania, shutil, banderas
    O_WRONLY, O_RDWR, O_CREAT, O_TRUNC, O_APPEND, O_EXCL, tambien como cadena). Ademas: ningun import con alias, de
    subprocess solo run (llamada directa), DEVNULL y TimeoutExpired, getattr solo con nombre constante, ningun ** en una
    llamada, ni __dict__, sys.modules, os.kill ni os.putenv. Sigue siendo defensa en profundidad sobre el texto: se
    esquiva con indirecciones que un AST no ve (por ejemplo un nombre armado en tiempo de ejecucion)."""
    problems = []
    for node in ast.walk(tree):
        name = _name_of(node)
        if isinstance(node, ast.Name) and node.id == "ctypes":
            chain = ["ctypes"]
            cur = node
            while isinstance(parents.get(id(cur)), ast.Attribute) and parents[id(cur)].value is cur:
                cur = parents[id(cur)]
                chain.append(cur.attr)
            if chain != CTYPES_ALLOWED_CHAIN:
                problems.append("ctypes:" + ".".join(chain))
        if name is not None:
            lowered = name.lower()
            is_sys_executable = (isinstance(node, ast.Attribute) and name == "executable"
                                 and isinstance(node.value, ast.Name) and node.value.id == "sys")
            if lowered.startswith(PROCESS_PREFIXES) and not is_sys_executable:
                problems.append("process-name:" + name)
            if name in FORBIDDEN_NAMES:
                problems.append("name:" + name)
            if name in WRITE_FLAGS:
                problems.append("write-flag:" + name)
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value in WRITE_FLAGS:
            problems.append("write-flag-string:" + node.value)
        if name == "__dict__":
            problems.append("dunder-dict")
        if isinstance(node, ast.Name) and node.id == "subprocess":
            parent = parents.get(id(node))
            if not (isinstance(parent, ast.Attribute) and parent.value is node):
                problems.append("subprocess-bare")
        if isinstance(node, ast.Attribute):
            if isinstance(node.value, ast.Name) and node.value.id == "os" and node.attr in OS_WRITE_ATTRS:
                problems.append("os-write:" + node.attr)
            if isinstance(node.value, ast.Name) and node.value.id == "sys" and node.attr == "modules":
                problems.append("sys-modules")
            if isinstance(node.value, ast.Name) and node.value.id == "subprocess":
                if node.attr not in SUBPROCESS_ALLOWED:
                    problems.append("subprocess-attr:" + node.attr)
                elif node.attr == "run":
                    parent = parents.get(id(node))
                    if not (isinstance(parent, ast.Call) and parent.func is node):
                        problems.append("subprocess-run-indirect")
            if node.attr in PATH_WRITE_ATTRS:
                problems.append("path-write:" + node.attr)
        if isinstance(node, ast.Call):
            func = node.func
            if any(k.arg is None for k in node.keywords):
                problems.append("double-star")
            if isinstance(func, ast.Name) and func.id == "getattr":
                second = node.args[1] if len(node.args) > 1 else None
                if not (isinstance(second, ast.Constant) and isinstance(second.value, str)):
                    problems.append("getattr-dynamic")
            opens_file = (isinstance(func, ast.Name) and func.id == "open") or (
                isinstance(func, ast.Attribute) and func.attr == "open"
                and not (isinstance(func.value, ast.Name) and func.value.id == "os"))
            if opens_file:
                mode = node.args[1] if len(node.args) > 1 else next((k.value for k in node.keywords if k.arg == "mode"),
                                                                    None)
                if mode is not None and not (isinstance(mode, ast.Constant) and isinstance(mode.value, str)
                                             and set(mode.value) <= set("rbt")):
                    problems.append("open-mode")
            if isinstance(func, ast.Attribute) and func.attr == "open" and isinstance(func.value, ast.Name) \
                    and func.value.id == "os":
                second = node.args[1] if len(node.args) > 1 else None
                if not (isinstance(second, ast.Name) and second.id == "flags"):
                    problems.append("os-open-flags")
        if isinstance(node, ast.Assign) and any(isinstance(x, ast.Name) and x.id == "flags" for x in node.targets):
            for sub_node in ast.walk(node.value):
                if isinstance(sub_node, ast.Constant):
                    if not ((isinstance(sub_node.value, str) and sub_node.value in FLAGS_ALLOWED_STRINGS)
                            or (type(sub_node.value) is int and sub_node.value == 0)):
                        problems.append("flags-constant")
                elif isinstance(sub_node, ast.Attribute):
                    if sub_node.attr != "O_RDONLY":
                        problems.append("flags-attribute")
                elif isinstance(sub_node, ast.Name):
                    if sub_node.id not in ("os", "getattr"):
                        problems.append("flags-name:" + sub_node.id)
                elif not isinstance(sub_node, (ast.BinOp, ast.BitOr, ast.Call, ast.Load)):
                    problems.append("flags-node")
    return problems


def launcher_text():
    return read_lf(LAUNCHER).decode("utf-8")


class BoardEnvironment(Base):
    """c05, T5: las dos variables de Trello solo llegan al hijo de `board`; ningun valor se imprime."""

    KEY = "SYNCLAYER_TRELLO_KEY"
    TOKEN_NAME = "SYNCLAYER_TRELLO_TOKEN"
    OTHERS = (["status"], ["level"], ["backlog"], ["sprint"], ["release"], ["prd"], ["clear"], ["alias"], ["plans"],
              ["dryrun"], ["apply"],
              ["sprint", "set", "branch", "board"], ["release", "init", "board"], ["status", "--show-paths"],
              ["backlog", "--show-paths"])

    def secrets(self):
        import secrets as sec
        return {self.KEY: "k" + sec.token_hex(12), self.TOKEN_NAME: "t" + sec.token_hex(16)}

    def test_board_child_gets_the_two_variables_and_others_never(self):
        self.point_to(self.clone)
        env = self.env(self.secrets())
        code, out, err = self.launch(["board", "read", "--confirm", TOKEN], env=env)
        self.assertEqual((code, out, err), (7, "hola\n", "err\n"))
        names = set(self.record_data()["env"])
        self.assertIn(self.KEY, names)
        self.assertIn(self.TOKEN_NAME, names)
        for args in self.OTHERS:
            with self.subTest(args=args):
                os.remove(self.record)
                self.launch(args, env=env)
                names = {n.upper() for n in self.record_data()["env"]}
                self.assertNotIn(self.KEY, names)
                self.assertNotIn(self.TOKEN_NAME, names)

    def test_child_env_in_process(self):
        env = self.secrets()
        env.update({"HOME": "h"})
        got = L.child_env(env, "posix", "board")
        self.assertEqual(got[self.KEY], env[self.KEY])
        self.assertEqual(got[self.TOKEN_NAME], env[self.TOKEN_NAME])
        for sub in (None, "status", "backlog", "sprint", "release", "prd", "clear", "Board", "board "):
            with self.subTest(sub=sub):
                got = L.child_env(env, "posix", sub)
                self.assertNotIn(self.KEY, got)
                self.assertNotIn(self.TOKEN_NAME, got)
        self.assertEqual(L.child_env(env, "posix"), L.child_env(env, "posix", "status"))

    def test_empty_or_nul_values_are_dropped_and_missing_ones_are_not_invented(self):
        got = L.child_env({self.KEY: "", self.TOKEN_NAME: "a" + chr(0) + "b", "HOME": "h"}, "posix", "board")
        self.assertEqual(got, {"HOME": "h", "PATH": "/usr/bin:/bin"})
        got = L.child_env({self.KEY: "abcdefgh01"}, "posix", "board")
        self.assertEqual(sorted(got), ["PATH", self.KEY])

    def test_run_passes_the_subcommand_in_process(self):
        self.point_to(self.clone)
        sec = self.secrets()
        with mock.patch.dict(os.environ, sec):
            _code, _err, fake = self.call_main(["board"])
            self.assertIn(self.KEY, fake.call_args[1]["env"])
            for args in self.OTHERS:
                with self.subTest(args=args):
                    self.assertEqual(self.leaked_names_in_process(L, args), [])

    def leaked_names_in_process(self, mod, args):
        """Nombres de Trello que `mod.main(args)` pasa al hijo (el entorno ya trae los dos)."""
        self.point_to(self.clone)
        with mock.patch.dict(os.environ, self.secrets()):
            _code, _err, fake = self.run_main(mod, list(args))
        env = fake.call_args[1]["env"]
        return [n for n in (self.KEY, self.TOKEN_NAME) if n in env]

    def leaked(self, text, sec):
        for value in sec.values():
            if value in text:
                return True
            if any(value[i:i + 8] in text for i in range(len(value) - 7)):
                return True
        return False

    def test_values_never_reach_stdout_or_stderr(self):
        sec = self.secrets()
        env = self.env(sec)
        # sin puntero: fallo del lanzador
        code, out, err = self.launch(["board"], env=env)
        self.assertEqual(code, 1)
        self.assertFalse(self.leaked(out + err, sec))
        self.assertNotIn("SYNCLAYER", out + err)
        self.point_to(self.clone)
        for args in (["board"], ["board", "init", LIST_ID], ["board", "init", LIST_ID.upper()],
                     ["board", "write", "c07", "--confirm", TOKEN, "--show-paths"], ["board", "--target", "x"]):
            with self.subTest(args=args):
                code, out, err = self.launch(args, env=env)
                self.assertFalse(self.leaked(out + err, sec))
                self.assertNotIn("SYNCLAYER", out + err)
        # en proceso: fallo inesperado y plazo
        for effect in (RuntimeError(sec[self.KEY]), subprocess.TimeoutExpired("x", 1), OSError(sec[self.TOKEN_NAME])):
            with mock.patch.dict(os.environ, sec):
                _code, err2, _fake = self.call_main(["board"], run_effect=effect)
            self.assertFalse(self.leaked(err2.replace("RuntimeError", "").replace("OSError", ""), sec), err2)

    def test_invalid_board_forms_do_not_launch(self):
        self.point_to(self.clone)
        env = self.env(self.secrets())
        for args in (["board", "init", LIST_ID.upper()], ["board", "read", "--confirm", "abc"],
                     ["board", "write", "c07", "--confirm", TOKEN, "--show-paths"], ["board", "--cwd", "x"]):
            with self.subTest(args=args):
                code, out, err = self.launch(args, env=env)
                self.assertEqual((code, out, err), (2, "", L.MSG_USAGE + "\n"))
                self.assertFalse(os.path.exists(self.record))

    def test_the_leak_detector_and_predicates(self):
        sec = self.secrets()
        env = dict(sec, HOME="h")
        # el valor correcto de referencia
        self.assertNotIn(self.KEY, L.child_env(env, "posix", "status"))
        cases = {
            "all-subcommands": ('(BOARD_ENV_NAMES if subcommand == "board" else ())', "BOARD_ENV_NAMES"),
            "never": ('(BOARD_ENV_NAMES if subcommand == "board" else ())', "()"),
            "other-subcommand": ('(BOARD_ENV_NAMES if subcommand == "board" else ())', '(BOARD_ENV_NAMES if subcommand != "board" else ())'),
            "general-list": ("ENV_EXTRA_NAMES = (", 'ENV_EXTRA_NAMES = ("SYNCLAYER_TRELLO_KEY", "SYNCLAYER_TRELLO_TOKEN", '),
        }
        for name, (old, new) in cases.items():
            with self.subTest(mutant=name):
                mod = mutant_module(old, new)
                leak_status = self.KEY in mod.child_env(env, "posix", "status")
                board_ok = self.KEY in mod.child_env(env, "posix", "board")
                self.assertTrue(leak_status or not board_ok, name)
        # imprimir el nombre con valor
        mod = mutant_module('    names = ENV_NAMES', '    print(environ.get("SYNCLAYER_TRELLO_KEY"))\n    names = ENV_NAMES')
        buf = io.StringIO()
        with mock.patch.object(sys, "stdout", buf):
            mod.child_env(env, "posix", "board")
        self.assertTrue(self.leaked(buf.getvalue(), sec))
        # el subcomando se decide por el primer argumento: mutantes que lo buscan en cualquier posicion
        for old, new in (('    subcommand = args[0]\n', '    subcommand = "board" if "board" in args else args[0]\n'),
                         ('    subcommand = args[0]\n', '    subcommand = args[0] if "--show-paths" not in args else "board"\n')):
            mod = mutant_module(old, new)
            killed = []
            for args in self.OTHERS:
                if self.leaked_names_in_process(mod, args):
                    killed.append(args)
            self.assertTrue(killed, new)
        # pasar las variables a todos los subcomandos desde run
        mod = mutant_module("env=child_env(subcommand=subcommand), stdin", 'env=child_env(subcommand="board"), stdin')
        self.point_to(self.clone)
        with mock.patch.dict(os.environ, sec):
            _code, _err, fake = self.run_main(mod, ["status"])
        self.assertIn(self.KEY, fake.call_args[1]["env"])


class StaticGuarantees(unittest.TestCase):
    def test_the_launcher_is_clean(self):
        self.assertEqual(static_problems(launcher_text()), [])

    def test_no_line_ending_other_than_lf_and_a_final_newline(self):
        # El arbol de trabajo puede estar en CRLF (core.autocrlf): se comprueba el texto normalizado.
        data = read_lf(LAUNCHER)
        self.assertNotIn(b"\r", data)
        self.assertTrue(data.endswith(b"\n"))
        self.assertTrue(data.isascii())
        # Y, si hay git y el archivo esta versionado, el contenido canonico del indice (siempre LF).
        git = shutil.which("git")
        if git:
            proc = subprocess.run([git, "show", "HEAD:synclayer/launcher.py"], cwd=ROOT, stdin=subprocess.DEVNULL,
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)
            if proc.returncode == 0:
                self.assertNotIn(b"\r", proc.stdout)
                self.assertTrue(proc.stdout.endswith(b"\n"))

    def test_the_destination_does_not_depend_on_the_environment(self):
        text = launcher_text()
        tree = ast.parse(text)
        funcs = {n.name: n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
        src = ast.get_source_segment(text, funcs["claude_dir_of"])
        self.assertNotIn("environ", src)
        self.assertNotIn("expanduser", src)
        self.assertIn("os.path.abspath(here)", src)
        run_src = ast.get_source_segment(text, funcs["run"])
        self.assertIn("claude_dir_of(here)", run_src)
        main_src = ast.get_source_segment(text, funcs["main"])
        self.assertIn("__file__", main_src)

    def test_control_of_mutation(self):
        base = launcher_text()

        def swap(old, new):
            self.assertEqual(base.count(old), 1, old)
            return base.replace(old, new)
        mutants = {
            "force-flag": base + "\n_x = '-Force'\n",
            "backup-flag": base + "\n# -BackupDir\n",
            "shell-true": swap("timeout=RUN_TIMEOUT)", "timeout=RUN_TIMEOUT, shell=True)"),
            "os-system": base + "\nos.system('x')\n",
            "popen": base + "\nsubprocess.Popen([])\n",
            "second-run": base + "\nsubprocess.run([])\n",
            "role-name": base + "\n# " + nm.ROLES[0] + "\n",
            "legacy-name": base + "\n_x = '" + sorted(nm.LEGACY)[0].upper() + "'\n",
            "non-ascii": base + "\n# " + chr(0xE9) + "\n",
            "clone-import": base + "\nimport ui_config\n",
            "from-import": base + "\nfrom os import path\n",
            "home-in-destination": swap("return os.path.dirname(os.path.dirname(os.path.abspath(here)))",
                                        "return os.path.expanduser('~')"),
            "environ-in-run": swap("claude_dir = claude_dir_of(here)",
                                   "claude_dir = os.environ.get('HOME') or claude_dir_of(here)"),
            "env-none": swap("env=child_env(subcommand=subcommand), stdin", "env=None, stdin"),
            "env-literal-board": swap("env=child_env(subcommand=subcommand), stdin", 'env=child_env(subcommand="board"), stdin'),
            "env-no-subcommand": swap("env=child_env(subcommand=subcommand), stdin", "env=child_env(), stdin"),
            "extra-keyword": swap("timeout=RUN_TIMEOUT)", "timeout=RUN_TIMEOUT, check=True)"),
            "timeout-literal": swap("timeout=RUN_TIMEOUT)", "timeout=1)"),
            "timeout-removed": swap("stdin=subprocess.DEVNULL,\n                              timeout=RUN_TIMEOUT)",
                                    "stdin=subprocess.DEVNULL)"),
            "ctypes-other-function": swap("ctypes.windll.kernel32.GetDriveTypeW(", "ctypes.windll.kernel32.TerminateProcess("),
            "ctypes-other-library": swap("ctypes.windll.kernel32.GetDriveTypeW(", "ctypes.windll.shell32.GetDriveTypeW("),
            "ctypes-bare": base + "\n_c = ctypes\n",
            "ctypes-cdll": base + "\n_c = ctypes.CDLL\n",
            "ctypes-submodule-import": swap("        import ctypes\n", "        import ctypes.wintypes\n"),
            "spawn-name": base + "\n_s = os.spawnl\n",
            "posix-spawn-name": base + "\n_s = os.posix_spawn\n",
            "exec-name": base + "\n_s = os.execv\n",
            "exec-variable": base + "\nexecute = 1\n",
            "shell-false": base + "\n_s = dict(shell=False)\n",
            "shell-spaced": base + "\n_s = dict(shell = 0)\n",
            "environb": base + "\n_e = os.environb\n",
            "open-write": base + "\n_f = open('x', 'w')\n",
            "open-append-keyword": base + "\n_f = open('x', mode='a')\n",
            "open-update": base + "\n_f = open('x', 'rb+')\n",
            "open-mode-variable": base + "\n_f = open('x', _m)\n",
            "io-open-write": base + "\n_f = io.open('x', 'w')\n",
            "os-remove": base + "\nos.remove('x')\n",
            "os-unlink": base + "\nos.unlink('x')\n",
            "os-replace": base + "\nos.replace('x', 'y')\n",
            "os-rename": base + "\nos.rename('x', 'y')\n",
            "os-mkdir": base + "\nos.mkdir('x')\n",
            "shutil": base + "\nshutil.rmtree('x')\n",
            "o-wronly": base + "\n_w = os.O_WRONLY\n",
            "o-rdwr": base + "\n_w = os.O_RDWR\n",
            "o-creat": base + "\n_w = os.O_CREAT\n",
            "o-trunc": base + "\n_w = os.O_TRUNC\n",
            "o-append": base + "\n_w = os.O_APPEND\n",
            "o-by-string": base + "\n_w = getattr(os, 'O_WRONLY')\n",
            "os-open-literal-flags": swap("fd = os.open(path, flags)", "fd = os.open(path, 1)"),
            "flags-writable": swap("flags = os.O_RDONLY |", "flags = 1 | os.O_RDONLY |"),
            "path-write": base + "\n_p.write_text('x')\n",
            "cwd-twice": base + "\n_y = os.getcwd()\n",
            "plans-literal": base + "\n_z = 'docs/plans/'\n",
            "import-ctypes-as": swap("        import ctypes\n", "        import ctypes as k\n"),
            "import-os-as": swap("import os\n", "import os as o\n"),
            "subprocess-getoutput": base + "\n_x = subprocess.getoutput('x')\n",
            "subprocess-getstatusoutput": base + "\n_x = subprocess.getstatusoutput('x')\n",
            "subprocess-call": base + "\n_x = subprocess.call([])\n",
            "subprocess-pipe": base + "\n_x = subprocess.PIPE\n",
            "subprocess-bare": base + "\n_s = subprocess\n",
            "subprocess-run-indirect": base + "\n_r = subprocess.run\n_r([])\n",
            "getattr-dynamic": base + "\n_g = getattr(os, _n)\n",
            "getattr-two-args-non-string": base + "\n_g = getattr(os, 5)\n",
            "double-star": base + "\n_d = dict(**_k)\n",
            "dunder-dict": base + "\n_d = os.__dict__\n",
            "dunder-dict-name": base + "\n_d = __dict__\n",
            "sys-modules": base + "\n_m = sys.modules\n",
            "os-kill": base + "\nos.kill(1, 9)\n",
            "os-putenv": base + "\nos.putenv('a', 'b')\n",
        }
        for name, text in mutants.items():
            with self.subTest(mutant=name):
                self.assertNotEqual(static_problems(text), [])
        self.assertEqual(static_problems(base), [])

    def test_the_command_static_checks_include_the_launcher(self):
        """Los verificadores del caso 36 de test_sl_cli recorren el lanzador cuando existe."""
        import test_sl_cli as t
        text = launcher_text()
        self.assertEqual(t.flag_problems(text), [])
        self.assertEqual(t.banned_call_problems(text), [])
        self.assertNotEqual(t.flag_problems(text + "\n_x = '-Force'\n"), [])


PLAN_ID = "Pq" * 14                 # 28 caracteres con mayusculas
BUCKET_ID = "B" * 27 + "-"          # 28 caracteres: `-` final es del alfabeto de los ids de Planner


class PlannerArguments(Base):
    """c37, T9: las formas de `planner` y los identificadores de Planner (28 caracteres con mayusculas) SOLO en las dos posiciones de
    `planner init`; el alfabeto del lanzador no se amplia en ninguna otra parte."""

    VALID = (
        ["planner"], ["planner", "login"], ["planner", "login", "poll"], ["planner", "logout"],
        ["planner", "init", PLAN_ID, BUCKET_ID], ["planner", "init", PLAN_ID, BUCKET_ID, "--confirm", TOKEN],
        ["planner", "init", "p" * 28, "b" * 28], ["planner", "read", "--confirm", TOKEN],
        ["planner", "init", "-h" + "p" * 26, "b" * 28], ["planner", "init", "p" * 28, "b" * 28, "--show-paths"],
        ["planner", "init", "-" + "p" * 27, "b" * 28], ["planner", "init", "p" * 28, "-" + "b" * 27, "--confirm", TOKEN],
        ["planner", "write", "c07", "--confirm", TOKEN], ["planner", "write", "c1234", "--confirm", TOKEN],
        ["planner", "read", "--confirm", TOKEN, "--show-paths"],
    )
    # el id con mayusculas fuera de las dos posiciones de `planner init`, y formas de ids que nunca valen
    UPPER = PLAN_ID
    WRONG = (
        ["planner", "write", UPPER, "--confirm", TOKEN], ["planner", "write", "C07", "--confirm", TOKEN],
        ["planner", "read", UPPER, "--confirm", TOKEN], ["planner", "login", UPPER], ["planner", "logout", UPPER],
        ["planner", UPPER], ["planner", "init", PLAN_ID, BUCKET_ID, UPPER],
        ["board", "init", UPPER], ["board", "write", UPPER, "--confirm", TOKEN], ["board", "unmap", UPPER],
        ["status", UPPER], ["level", UPPER], ["alias", UPPER], ["plans", UPPER], ["sprint", "set", "branch", UPPER],
        ["release", "init", UPPER], ["release", "remote", UPPER], ["backlog", "cancel", UPPER], ["prd", UPPER],
        ["planner", "init", PLAN_ID[:-1], BUCKET_ID], ["planner", "init", PLAN_ID, BUCKET_ID + "x"],
        ["planner", "init", PLAN_ID.replace("q", "."), BUCKET_ID], ["planner", "init", PLAN_ID.replace("q", "/"), BUCKET_ID],
        ["planner", "init", PLAN_ID.replace("q", ":"), BUCKET_ID], ["planner", "init", PLAN_ID.replace("q", " "), BUCKET_ID],
        ["planner", "init", PLAN_ID, BUCKET_ID.replace("B", "!", 1)], ["planner", "init", "--" + PLAN_ID[2:], BUCKET_ID],
        ["planner", "init", PLAN_ID, "--" + BUCKET_ID[2:]], ["planner", "init", PLAN_ID + "\n", BUCKET_ID],
        ["planner", "init", "-" + PLAN_ID[2:], BUCKET_ID], ["planner", "init", PLAN_ID, "-" + BUCKET_ID],
        ["planner", "init", PLAN_ID], ["planner", "init", PLAN_ID, "--confirm", TOKEN], ["planner", "init", "--confirm", TOKEN, PLAN_ID, BUCKET_ID],
        ["planner", "init", "--show-paths", PLAN_ID, BUCKET_ID], ["planner", "init", PLAN_ID, BUCKET_ID, "x" * 28],
        ["planner", "init", PLAN_ID, BUCKET_ID, "-"], ["planner", "init", "", BUCKET_ID], ["planner", "init", PLAN_ID, BUCKET_ID, "--confirm", TOKEN.upper()],
        ["planner", "init", PLAN_ID, BUCKET_ID, "--confirm"], ["planner", "read", "--confirm", TOKEN.upper()],
        ["planner", "write", "c07", "--confirm", TOKEN.upper()], ["planner", "write", "c07", "--confirm", TOKEN[:-1]],
        ["planner", "read", "--confirm", TOKEN, "--confirm", TOKEN], ["planner", "--target", "x"], ["planner", "--cwd", "x"],
        ["planner", "write", "c07", "--confirm", TOKEN, "--show-paths"],     # 6 elementos: supera MAX_ARGS (limite conocido, como board write)
        ["planner", "init", PLAN_ID, BUCKET_ID, "--confirm", TOKEN, "--show-paths"],   # 7 elementos
    )

    def test_only_planner_init_has_the_longer_limit(self):
        self.assertEqual((L.MAX_ARGS, L.INIT_MAX_ARGS), (5, 6))
        self.assertTrue(L.args_valid(["planner", "init", PLAN_ID, BUCKET_ID, "--confirm", TOKEN]))   # 6 elementos
        for args in (["planner", "init", PLAN_ID, BUCKET_ID, "--confirm", TOKEN, "--show-paths"],   # 7
                     ["planner", "write", "c07", "--confirm", TOKEN, "--show-paths"],
                     ["board", "init", LIST_ID, "--confirm", TOKEN, "--show-paths"],
                     ["release", "remote", "origin", "--confirm", TOKEN, "--show-paths"],
                     ["status", "a", "b", "c", "d", "e"]):
            self.assertFalse(L.args_valid(list(args)), args)
        with mock.patch.object(L, "INIT_MAX_ARGS", 7):   # mutante: un tope mayor deja pasar la de 7
            self.assertTrue(L.args_valid(["planner", "init", PLAN_ID, BUCKET_ID, "--confirm", TOKEN, "--show-paths"]))

    def test_the_valid_forms_are_accepted(self):
        for args in self.VALID:
            with self.subTest(args=args):
                self.assertTrue(L.args_valid(list(args)), args)

    def wrongly_accepted(self):
        return [a for a in self.WRONG if L.args_valid(list(a))]

    def test_everything_else_is_refused(self):
        self.assertEqual(self.wrongly_accepted(), [])

    def test_a_wider_global_alphabet_is_caught(self):
        """Mutante EJECUTADO: con mayusculas en el alfabeto general, la lista de rechazos deja de cumplirse."""
        for widened in (r"[A-Za-z0-9_/-]{1,64}\Z", r"[A-Za-z0-9_/.:-]{1,64}\Z"):
            with self.subTest(widened=widened), mock.patch.object(L, "_VALUE_RE", re.compile(widened)):
                self.assertNotEqual(self.wrongly_accepted(), [])

    def test_a_mutant_that_accepts_the_id_anywhere_in_planner_is_caught(self):
        real = L._PLANNER_ID_RE
        self.assertEqual(real.pattern, r"[A-Za-z0-9_-]{28}\Z")
        with mock.patch.object(L, "_PLANNER_ID_RE", re.compile(r"[A-Za-z0-9_-]{1,64}\Z")):
            self.assertNotEqual(self.wrongly_accepted(), [])

    def test_invalid_forms_do_not_launch(self):
        self.point_to(self.clone)
        for args in self.WRONG[:6] + self.WRONG[-6:]:
            if any(chr(10) in a for a in args):
                continue
            with self.subTest(args=args):
                code, out, err = self.launch(list(args))
                self.assertEqual((code, out, err), (2, "", L.MSG_USAGE + "\n"))
                self.assertFalse(os.path.exists(self.record))

    def test_valid_forms_reach_the_clone_with_the_arguments_as_given(self):
        self.point_to(self.clone)
        # `planner init` es la unica forma que cambia: los ids van tras `init --` (el resultado es el mismo para ids sin `-` inicial)
        for args, tail in ((["planner", "init", PLAN_ID, BUCKET_ID], ["planner", "init", "--", PLAN_ID, BUCKET_ID]),
                           (["planner", "write", "c07", "--confirm", TOKEN], ["planner", "write", "c07", "--confirm", TOKEN])):
            with self.subTest(args=args):
                if os.path.exists(self.record):
                    os.remove(self.record)
                code, _out, _err = self.launch(list(args))
                self.assertEqual(code, 7)
                self.assertEqual(self.record_data()["argv"][-len(tail):], tail)

    def test_an_id_with_a_leading_dash_reaches_the_clone_after_the_terminator(self):
        """`planner init` con un id `-...`: el hijo recibe TODAS las opciones antes de `init` y `--` justo antes de PLAN y BUCKET."""
        self.point_to(self.clone)
        lead = "-" + "p" * 27
        for args, tail in ((["planner", "init", lead, BUCKET_ID], ["planner", "init", "--", lead, BUCKET_ID]),
                           (["planner", "init", PLAN_ID, lead, "--confirm", TOKEN],
                            ["planner", "--confirm", TOKEN, "init", "--", PLAN_ID, lead])):
            with self.subTest(args=args):
                if os.path.exists(self.record):
                    os.remove(self.record)
                code, _out, _err = self.launch(list(args))
                self.assertEqual(code, 7)
                self.assertEqual(self.record_data()["argv"][-len(tail):], tail)

    def test_the_planner_variables_reach_only_planner_and_the_trello_ones_only_board(self):
        import secrets as sec
        planner = {name: "v" + sec.token_hex(8) for name in L.PLANNER_ENV_NAMES}
        trello = {name: "v" + sec.token_hex(8) for name in L.BOARD_ENV_NAMES}
        self.assertEqual(len(L.PLANNER_ENV_NAMES), 3)
        self.assertIn("SYNCLAYER_PLANNER_TOKEN_SOURCE", L.PLANNER_ENV_NAMES)   # c38
        both = dict(planner)
        both.update(trello)
        for sub in sorted(L.SUBCOMMANDS):
            got = L.child_env(both, "posix", sub)
            with self.subTest(sub=sub):
                for name in L.PLANNER_ENV_NAMES:
                    self.assertEqual(name in got, sub == "planner", name)
                for name in L.BOARD_ENV_NAMES:
                    self.assertEqual(name in got, sub == "board", name)
        for sub in (None, "Planner", "planner ", "plans"):
            got = L.child_env(both, "posix", sub)
            for name in L.PLANNER_ENV_NAMES:
                self.assertNotIn(name, got)

    def test_the_planner_variables_do_not_reach_other_children(self):
        self.point_to(self.clone)
        import secrets as sec
        env = self.env({name: "v" + sec.token_hex(8) for name in L.PLANNER_ENV_NAMES})
        for args in (["status"], ["board"], ["backlog"], ["release"], ["sprint"], ["plans"]):
            with self.subTest(args=args):
                if os.path.exists(self.record):
                    os.remove(self.record)
                self.launch(list(args), env=env)
                names = {n.upper() for n in self.record_data()["env"]}
                for name in L.PLANNER_ENV_NAMES:
                    self.assertNotIn(name, names)
        os.remove(self.record)
        self.launch(["planner", "read", "--confirm", TOKEN], env=env)
        names = {n.upper() for n in self.record_data()["env"]}
        for name in L.PLANNER_ENV_NAMES:
            self.assertIn(name, names)

    def test_c43_the_user_path_reaches_only_planner_with_the_azcli_source(self):
        """c43 A1: SYNCLAYER_PLANNER_USER_PATH (el PATH real del usuario) solo con `planner` y la fuente `azcli` exacta; el PATH del hijo no cambia."""
        self.point_to(self.clone)
        marker = os.path.join(self.home, "userbin")
        name = L.PLANNER_USER_PATH_NAME
        base = {"PATH": marker + os.pathsep + os.environ.get("PATH", ""), name: "attacker"}
        cases = (("planner", {"SYNCLAYER_PLANNER_TOKEN_SOURCE": "azcli"}, True),
                 ("planner", {"SYNCLAYER_PLANNER_TOKEN_SOURCE": "device"}, False),
                 ("planner", {}, False),
                 ("status", {"SYNCLAYER_PLANNER_TOKEN_SOURCE": "azcli"}, False),
                 ("board", {"SYNCLAYER_PLANNER_TOKEN_SOURCE": "azcli"}, False))
        for sub, extra, expected in cases:
            with self.subTest(sub=sub, source=extra):
                if os.path.exists(self.record):
                    os.remove(self.record)
                args = ["planner", "read", "--confirm", TOKEN] if sub == "planner" else [sub]
                self.launch(args, env=self.env(dict(base, **extra)))
                env = self.record_data()["env"]
                self.assertEqual(any(n.upper() == name for n in env), expected)   # el registro del hijo trae solo los nombres; el valor lo fijan las pruebas de child_env


if __name__ == "__main__":
    unittest.main()
