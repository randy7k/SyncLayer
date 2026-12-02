"""Pruebas de tools/sl_cli.py, Fase 8 T6 (lectura y gramatica; solo biblioteca estandar).

Casos del plan docs/plans/2026-12-01-fase8-comandos-sl.md, seccion 3.11: 23 (status en cinco destinos), 24 (status no
escribe), 25 (level, alias y plans sin argumento muestran y no escriben), 37 (sin --show-paths ninguna salida lleva
la ruta del destino ni la del clon), 38 (con -I y un cwd ajeno se importa el ui_config propio) y la parte de 48 y 49
que no escribe (rechazos del nivel por proyecto y --cwd que nunca se abre). Cada prueba usa destinos temporales y
nunca toca ~/.claude. El archivo es ASCII y no lleva ningun nombre de agente como literal (salen de names y del
manifiesto). Los verificadores son funciones que reciben la ruta del script, para alimentarlos con una copia mutada:
el control de mutacion EJECUTA el verificador sobre el mutante.
"""

import ast
import contextlib
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
SCRIPT = os.path.join(TOOLS, "sl_cli.py")
sys.path.insert(0, HERE)
sys.path.insert(0, TOOLS)

import names as nm  # noqa: E402
import ui_config  # noqa: E402

ROLES, _PATHS = ui_config.read_manifest()
ROLE = nm.ROLES[0]
OTHER_ROLE = nm.ROLES[1]
MSG_PHASE9 = "nivel por proyecto: Fase 9, no disponible"
MSG_PHASE9_HINT = MSG_PHASE9 + ". Para la global: level N --global"
TOKEN = "0123456789ab"
BS = chr(92)
MSG_TARGET = "destino invalido: use una ruta absoluta con unidad (no UNC)"
MSG_LOAD = "no se pudo cargar el modulo de configuracion"
SECRET = "SECRETVALUE"


def run(args, cwd=None, script=SCRIPT, home=None):
    """Corre el script con -I -B, sin shell. Devuelve (codigo, stdout, stderr) como texto UTF-8."""
    env = dict(os.environ)
    if home is not None:
        env["HOME"] = home
        env["USERPROFILE"] = home
    proc = subprocess.run([sys.executable, "-I", "-B", script] + list(args), cwd=cwd, env=env,
                          stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120)
    return proc.returncode, proc.stdout.decode("utf-8"), proc.stderr.decode("utf-8")


def tree_hash(folder):
    """{ruta relativa: sha256 o carpeta} de todo lo que hay bajo folder."""
    out = {}
    for base, dirs, files in os.walk(folder):
        for d in dirs:
            out[os.path.relpath(os.path.join(base, d), folder)] = "<dir>"
        for f in files:
            with open(os.path.join(base, f), "rb") as fh:
                out[os.path.relpath(os.path.join(base, f), folder)] = hashlib.sha256(fh.read()).hexdigest()
    return out


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(text.encode("utf-8"))


def write_state(target, level, dests=None):
    """Estado de instalacion sintetico: una entrada por ruta del manifiesto (esquema 3 si hay destinos distintos)."""
    dests = dests or {}
    entries = []
    for p in _PATHS:
        entry = {"path": p, "sha256": "0" * 64, "written": "0" * 64, "level": level}
        if dests:
            entry["dest"] = dests.get(p, p)
        entries.append(entry)
    write(os.path.join(target, "synclayer-manifest.json"),
          json.dumps({"schema": 3 if dests else 2, "algorithm": "sha256", "eol": "lf", "files": entries}))


def write_agents(target, dests=None):
    dests = dests or {}
    for role in ROLES:
        p = "agents/%s.md" % role
        write(os.path.join(target, *dests.get(p, p).split("/")), "x\n")


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="sl-cli-test-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.target = os.path.join(self.tmp, "dest")
        self.other = os.path.join(self.tmp, "other")
        os.makedirs(self.target)
        os.makedirs(self.other)
        self.home = os.path.join(self.tmp, "home")
        os.makedirs(self.home)

    def cli(self, *args, **kw):
        return run(["--target", self.target] + list(args), cwd=self.other, home=self.home, **kw)


class StatusFiveTargets(Base):
    """Caso 23."""

    LABELS = ("Nivel de SyncLayer configurado:", "Nivel de SyncLayer instalado:", "Alias configurados:",
              "Alias instalados:", "Carpeta de planes configurada:", "Agentes instalados:",
              "Pendiente de aplicar:", "Glosario:")

    def lines(self, out):
        return out.splitlines()

    def check_labels(self, out):
        lines = self.lines(out)
        idx = [next(i for i, l in enumerate(lines) if l.startswith(lab)) for lab in self.LABELS]
        self.assertEqual(idx, sorted(idx))
        self.assertEqual(lines[-1], "Nivel por proyecto: Fase 9, no disponible")
        self.assertIn("Pendiente de aplicar: no se pudo determinar", lines)

    def test_empty_target(self):
        code, out, err = self.cli("status")
        self.assertEqual((code, err), (0, ""))
        self.check_labels(out)
        self.assertIn("Nivel de SyncLayer configurado: 5 (por defecto; no hay synclayer-config.json)", out)
        self.assertIn("Nivel de SyncLayer instalado: desconocido (sin estado valido)", out)
        self.assertIn("Alias configurados: ninguno", out)
        self.assertIn("Alias instalados: desconocido", out)
        self.assertIn("Carpeta de planes configurada: por defecto", out)
        self.assertIn("Agentes instalados: 0 de %d" % len(ROLES), out)

    def test_level_3_configured_5_installed(self):
        write(os.path.join(self.target, "synclayer-config.json"), '{"level": 3}\n')
        write_state(self.target, 5)
        write_agents(self.target)
        code, out, err = self.cli("status")
        self.assertEqual((code, err), (0, ""))
        self.check_labels(out)
        self.assertIn("Nivel de SyncLayer configurado: 3 (synclayer-config.json)", out)
        self.assertIn("Nivel de SyncLayer instalado: 5", out.splitlines())
        self.assertIn("Alias instalados: ninguno", out)
        self.assertIn("Agentes instalados: %d de %d" % (len(ROLES), len(ROLES)), out)
        for role in ROLES:
            self.assertIn("  %s: agents/%s.md" % (role, role), out)

    def test_aliases_and_plans_folder(self):
        write(os.path.join(self.target, "synclayer-config.json"),
              json.dumps({"aliases": {ROLE: "zeta-x"}, "plans_dir": "notas/planes"}) + "\n")
        dests = {"agents/%s.md" % ROLE: "agents/zeta-x.md"}
        write_state(self.target, 4, dests)
        write_agents(self.target, dests)
        code, out, err = self.cli("status")
        self.assertEqual((code, err), (0, ""))
        self.check_labels(out)
        self.assertIn("Alias configurados: %s -> zeta-x" % ROLE, out)
        self.assertIn("Alias instalados: %s -> zeta-x" % ROLE, out)
        self.assertIn("Carpeta de planes configurada: notas/planes", out)
        self.assertIn("  %s: agents/zeta-x.md" % ROLE, out)
        self.assertIn("Nivel de SyncLayer instalado: 4", out.splitlines())

    def test_mixed_levels(self):
        write_state(self.target, 4)
        path = os.path.join(self.target, "synclayer-manifest.json")
        with open(path, "rb") as f:
            data = json.loads(f.read())
        data["files"][0]["level"] = 2
        write(path, json.dumps(data))
        code, out, _err = self.cli("status")
        self.assertEqual(code, 0)
        self.assertIn("Nivel de SyncLayer instalado: mezclado", out.splitlines())

    def test_schema_1_state_means_level_5(self):
        entries = [{"path": p, "sha256": "0" * 64} for p in _PATHS]
        write(os.path.join(self.target, "synclayer-manifest.json"),
              json.dumps({"schema": 1, "algorithm": "sha256", "eol": "lf", "files": entries}))
        write_agents(self.target)
        code, out, err = self.cli("status")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("Nivel de SyncLayer instalado: 5", out.splitlines())
        self.assertIn("Alias instalados: ninguno", out)

    def test_oversized_state_is_unknown(self):
        write_state(self.target, 4)
        path = os.path.join(self.target, "synclayer-manifest.json")
        with open(path, "ab") as f:
            f.write(b" " * 70000)
        code, out, err = self.cli("status")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("Nivel de SyncLayer instalado: desconocido (sin estado valido)", out)

    def test_unreadable_state(self):
        for content in ("not json {", "[]", '{"schema": 99, "files": []}', '{"schema": 2}', ""):
            with self.subTest(content=content):
                write(os.path.join(self.target, "synclayer-manifest.json"), content)
                code, out, err = self.cli("status")
                self.assertEqual((code, err), (0, ""))
                self.check_labels(out)
                self.assertIn("Nivel de SyncLayer instalado: desconocido (sin estado valido)", out)
                self.assertIn("Alias instalados: desconocido", out)

    def test_state_with_hostile_dest_is_unknown(self):
        write_state(self.target, 3, {"agents/%s.md" % ROLE: "../../%s" % SECRET})
        code, out, err = self.cli("status")
        self.assertEqual(code, 0)
        self.assertNotIn(SECRET, out + err)
        self.assertIn("Alias instalados: desconocido", out)

    def test_state_with_a_device_name_is_unknown(self):
        for name in ("con", "com1", "nul", "lpt9", "aux"):
            for kind in ("dest", "path"):
                with self.subTest(name=name, kind=kind):
                    dev = "agents/%s.md" % name
                    if kind == "dest":
                        write_state(self.target, 3, {"agents/%s.md" % ROLE: dev})
                    else:
                        entries = [{"path": p, "sha256": "0" * 64, "written": "0" * 64, "level": 3} for p in _PATHS]
                        entries.append({"path": dev, "sha256": "0" * 64, "written": "0" * 64, "level": 3})
                        write(os.path.join(self.target, "synclayer-manifest.json"),
                              json.dumps({"schema": 2, "algorithm": "sha256", "eol": "lf", "files": entries}))
                    code, out, err = self.cli("status")
                    self.assertEqual((code, err), (0, ""))
                    self.assertIn("Nivel de SyncLayer instalado: desconocido (sin estado valido)", out)
                    self.assertIn("Alias instalados: desconocido", out)

    def test_invalid_config_is_reported_without_echo(self):
        bodies = ('{"level": 9, "%s": "%s"}' % (SECRET, SECRET), "{" + SECRET, "[1]", "",
                  '{"level": 3, "level": 4}', '{"aliases": {"%s": "__type%s"}}' % (ROLE, SECRET))
        for body in bodies:
            with self.subTest(body=body):
                write(os.path.join(self.target, "synclayer-config.json"), body)
                code, out, err = self.cli("status")
                self.assertEqual((code, err), (0, ""))
                self.check_labels(out)
                self.assertIn("configuracion no valida: ", out)
                self.assertNotIn(SECRET, out + err)


class NoWrites(Base):
    """Casos 24 y 25."""

    def populate(self):
        write(os.path.join(self.target, "synclayer-config.json"),
              json.dumps({"level": 2, "aliases": {ROLE: "zeta-x"}, "plans_dir": "notas/planes"}) + "\n")
        write_state(self.target, 5)
        write_agents(self.target)

    def test_status_never_writes(self):
        for populated in (False, True):
            with self.subTest(populated=populated):
                if populated:
                    self.populate()
                before = tree_hash(self.target)
                other_before = tree_hash(self.other)
                code, _out, _err = self.cli("status")
                self.assertEqual(code, 0)
                self.assertEqual(tree_hash(self.target), before)
                self.assertEqual(tree_hash(self.other), other_before)

    def test_bare_forms_show_and_do_not_write(self):
        self.populate()
        before = tree_hash(self.target)
        code, out, err = self.cli("level")
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(out, "Nivel de SyncLayer configurado: 2 (synclayer-config.json)\n")
        code, out, err = self.cli("alias")
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(out, "Alias configurados: %s -> zeta-x\n" % ROLE)
        code, out, err = self.cli("alias", ROLE)
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(out, "%s -> zeta-x\n" % ROLE)
        code, out, err = self.cli("alias", OTHER_ROLE)
        self.assertEqual((code, out, err), (0, "%s -> ninguno\n" % OTHER_ROLE, ""))
        code, out, err = self.cli("plans")
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(out, "Carpeta de planes configurada: notas/planes\n")
        self.assertEqual(tree_hash(self.target), before)

    def test_bare_forms_on_empty_target(self):
        self.assertEqual(self.cli("level")[:2],
                         (0, "Nivel de SyncLayer configurado: 5 (por defecto; no hay synclayer-config.json)\n"))
        self.assertEqual(self.cli("alias")[:2], (0, "Alias configurados: ninguno\n"))
        self.assertEqual(self.cli("plans")[:2], (0, "Carpeta de planes configurada: por defecto\n"))
        self.assertEqual(tree_hash(self.target), {})

    def test_bare_forms_with_invalid_config_exit_1(self):
        write(os.path.join(self.target, "synclayer-config.json"), "{" + SECRET)
        before = tree_hash(self.target)
        for cmd in ("level", "alias", "plans"):
            with self.subTest(cmd=cmd):
                code, out, err = self.cli(cmd)
                self.assertEqual(code, 1)
                self.assertIn("configuracion no valida: ", out)
                self.assertNotIn(SECRET, out + err)
        self.assertEqual(tree_hash(self.target), before)

    def test_alias_given_instead_of_role_shows_table(self):
        write(os.path.join(self.target, "synclayer-config.json"), json.dumps({"aliases": {ROLE: "zeta-x"}}) + "\n")
        code, out, err = self.cli("alias", "zeta-x")
        self.assertEqual(code, 2)
        self.assertIn("alias vigente", err)
        self.assertIn("%s -> zeta-x" % ROLE, out)
        code, out, err = self.cli("alias", "no-such-role")
        self.assertEqual(code, 2)
        self.assertNotIn("no-such-role", out + err)

    def test_unknown_role_is_exit_2_even_with_invalid_config(self):
        write(os.path.join(self.target, "synclayer-config.json"), "{" + SECRET)
        for form in (["alias", "no-such-role"], ["alias", "no-such-role", "zz"], ["alias", "no-such-role", "-"]):
            with self.subTest(form=form):
                code, out, err = self.cli(*form)
                self.assertEqual(code, 2)
                self.assertNotIn("no-such-role", out + err)
                self.assertNotIn(SECRET, out + err)
        code, _out, _err = self.cli("alias", ROLE)
        self.assertEqual(code, 1)

    def test_write_forms_are_not_available_yet(self):
        self.populate()
        before = tree_hash(self.target)
        forms = (["level", "3", "--global"], ["level", "-", "--global"], ["alias", ROLE, "zeta-y"],
                 ["alias", ROLE, "-"], ["plans", "notas/otra"], ["plans", "-"], ["dryrun"], ["dryrun", "--global"],
                 ["apply"], ["apply", "--global"], ["apply", "--confirm", TOKEN])
        for form in forms:
            with self.subTest(form=form):
                code, out, err = self.cli(*form)
                self.assertEqual((code, out), (1, ""))
                self.assertEqual(err, "no disponible todavia en esta version\n")
        self.assertEqual(tree_hash(self.target), before)


class PathsAndEcho(Base):
    """Caso 37 y el criterio de que ningun mensaje repite un valor."""

    def forms(self):
        return (["status"], ["level"], ["alias"], ["plans"], ["dryrun"], ["apply"], ["level", "3"],
                ["level", "--inherit"], ["level", "3", "--global"], ["alias", "no-such-role"], ["nope"], ["level", "9"])

    def test_no_path_in_any_output(self):
        write(os.path.join(self.target, "synclayer-config.json"), '{"level": 3}\n')
        needles = set()
        for p in (self.target, ROOT, self.tmp, self.other):
            needles.update((p.lower(), p.lower().replace(os.sep, "/")))
        for form in self.forms():
            with self.subTest(form=form):
                _code, out, err = self.cli(*form)
                seen = (out + err).lower().replace(chr(92) * 2, chr(92))
                for needle in needles:
                    self.assertNotIn(needle, seen)

    def test_errors_never_echo_the_value(self):
        bad = (["level", SECRET], ["level", "3", SECRET], ["alias", SECRET.lower() + "!"], ["plans", SECRET],
               ["--bogus-" + SECRET], ["status", "--x=" + SECRET], [SECRET], ["level", "--confirm", SECRET],
               ["--cwd", ""], ["--cwd", "a\x01" + SECRET], ["alias", ROLE, SECRET])
        for args in bad:
            with self.subTest(args=args):
                code, out, err = run(["--target", self.target] + args, cwd=self.other, home=self.home)
                self.assertEqual(code, 2)
                self.assertNotIn(SECRET, out + err)
                self.assertNotIn(SECRET.lower(), out + err)

    def test_target_errors_are_fixed_messages(self):
        missing = os.path.join(self.tmp, "no-" + SECRET)
        code, out, err = run(["--target", missing, "status"], cwd=self.other, home=self.home)
        self.assertEqual((code, out), (1, ""))
        self.assertNotIn(SECRET, err)
        self.assertNotIn(self.tmp, err)
        filepath = os.path.join(self.tmp, "afile")
        write(filepath, "x")
        code, out, err = run(["--target", filepath, "status"], cwd=self.other, home=self.home)
        self.assertEqual(code, 1)
        self.assertNotIn(self.tmp, err)

    def test_show_paths_is_the_only_way_to_print_the_target(self):
        code, out, _err = run(["--target", self.target, "--show-paths", "status"], cwd=self.other, home=self.home)
        self.assertEqual(code, 0)
        self.assertIn("Destino: " + self.target, out)


class VisibleEscapes(Base):
    """Punto F: la ruta impresa con --show-paths no lleva caracteres invisibles ni de direccion."""

    CODEPOINTS = (list(range(0x202A, 0x202F)) + list(range(0x2066, 0x206A)) + list(range(0x2060, 0x2065)) +
                  list(range(0x206A, 0x2070)) + list(range(0xFE00, 0xFE10)) + list(range(0xFFF9, 0xFFFC)) +
                  list(range(0xE0000, 0xE0080)) + list(range(0xE0100, 0xE01F0)) +
                  [0x200E, 0x200F, 0x061C, 0x2028, 0x2029, 0x200B, 0x200C, 0x200D, 0xFEFF, 0, 1, 0x1F, 0x7F, 0x80,
                   0x9F, 0xAD, 0x34F, 0x180B, 0x180C, 0x180D, 0x180E, 0x180F, 0xE000, 0xF8FF, 0x378, 0xD, 0xFFFE])

    def test_function_escapes_every_listed_character(self):
        import sl_cli
        for cp in self.CODEPOINTS:
            with self.subTest(cp=cp):
                self.assertEqual(sl_cli.visible_escapes("a" + chr(cp) + "b"), "a<U+%04X>b" % cp)

    def test_function_keeps_ordinary_text(self):
        import sl_cli
        text = "a\nb\td C:" + BS + "x " + chr(0xE9) + chr(0x4E2D) + chr(0x1F600)
        self.assertEqual(sl_cli.visible_escapes(text), text)

    def test_carriage_return_is_escaped(self):
        import sl_cli
        self.assertEqual(sl_cli.visible_escapes("a" + chr(13) + chr(10) + "b"), "a<U+000D>" + chr(10) + "b")

    def test_show_paths_escapes_the_target(self):
        odd = os.path.join(self.tmp, "d" + chr(0x200B) + chr(0x202E) + "x")
        try:
            os.makedirs(odd)
        except OSError:
            self.skipTest("el sistema no admite el nombre")
        code, out, err = run(["--target", odd, "--show-paths", "status"], cwd=self.other, home=self.home)
        self.assertEqual((code, err), (0, ""))
        self.assertIn("<U+200B><U+202E>", out)
        self.assertNotIn(chr(0x200B), out)
        self.assertNotIn(chr(0x202E), out)


class Grammar(Base):
    def test_usage_errors_exit_2(self):
        bad = (["--target", self.target], ["--target", self.target, "nope"], ["--target", self.target, "status", "x"],
               ["status"], ["--tar", self.target, "status"], ["--target", "-x", "status"],
               ["--target", self.target, "level", "0"], ["--target", self.target, "level", "6"],
               ["--target", self.target, "level", "3.0"], ["--target", self.target, "level", "-1"],
               ["--target", self.target, "alias", ROLE, "Bad"], ["--target", self.target, "plans", "../x"],
               ["--target", self.target, "plans", "docs/Plans"], ["--target", self.target, "alias", "--global"],
               ["--target", self.target, "dryrun", "--confirm", TOKEN], ["--target", self.target, "plans", "--global"],
               ["--target", self.target, "apply", "--confirm", "ABCDEF012345"],
               ["--target", self.target, "apply", "--confirm", "0123"],
               ["--target", self.target, "level", "3", "--inherit"],
               ["--target", self.target, "level", "--inherit", "--global"],
               ["--target", self.target, "level", "--confirm", TOKEN],
               ["--target", self.target, "level", "3", "--global", "--confirm", TOKEN],
               ["--target", self.target, "--cwd", "a\x01b", "status"],
               ["--target", self.target, "--glob", "level", "3"])
        for args in bad:
            with self.subTest(args=args):
                code, out, err = run(args, cwd=self.other, home=self.home)
                self.assertEqual(code, 2)
                self.assertEqual(out, "")
                self.assertNotIn(self.tmp, err)

    def test_accepted_grammar(self):
        ok = (["level"], ["level", "--global"], ["alias"], ["alias", ROLE], ["plans"], ["status"],
              ["--cwd", self.other, "status"], ["--show-paths", "--cwd", self.other, "level"],
              ["status", "--show-paths"], ["level", "--show-paths"], ["alias", "--show-paths"],
              ["plans", "--show-paths"], ["--cwd", self.other, "status", "--show-paths"],
              ["--show-paths", "status", "--show-paths"], ["alias", ROLE, "--show-paths"])
        for args in ok:
            with self.subTest(args=args):
                code, _out, err = self.cli(*args)
                self.assertEqual(code, 0, err)

    def test_show_paths_gives_the_same_output_in_both_positions(self):
        for cmd in (["status"], ["level"], ["alias"], ["plans"], ["dryrun"], ["apply"]):
            with self.subTest(cmd=cmd):
                before = self.cli("--show-paths", *cmd)
                after = self.cli(*cmd, "--show-paths")
                both = self.cli("--show-paths", *cmd, "--show-paths")
                self.assertEqual(before, after)
                self.assertEqual(before, both)
        code, out, _err = self.cli("status", "--show-paths")
        self.assertEqual(code, 0)
        self.assertIn("Destino: " + self.target, out)
        code, out, _err = self.cli("status")
        self.assertNotIn(self.target, out)

    def test_target_must_be_absolute_with_a_drive_and_not_unc(self):
        bad = (BS * 2 + "server" + BS + "share" + BS + "x", BS * 2 + "?" + BS + "C:" + BS + "x",
               BS * 2 + "." + BS + "C:" + BS + "x", "//server/share/x", "//?/C:/x", "relative" + BS + "dir",
               "rel/dir", "C:rel", ".", "..",
               "C:" + BS + "::$INDEX_ALLOCATION", "C:" + BS + "dir::$INDEX_ALLOCATION", "C:" + BS + "dir:stream",
               "C:/dir:stream", "C:" + BS + "dir" + BS + "x:y" + BS + "z")
        for target in bad:
            with self.subTest(target=target):
                code, out, err = run(["--target", target, "status"], cwd=self.other, home=self.home)
                self.assertEqual((code, out), (2, ""))
                self.assertTrue(err.endswith("error: " + MSG_TARGET + "\n"), err)
                self.assertNotIn("server", err)
                self.assertNotIn("relative", err)

    def test_target_with_forward_slashes_is_accepted(self):
        code, _out, err = run(["--target", self.target.replace(os.sep, "/"), "status"], cwd=self.other,
                              home=self.home)
        self.assertEqual(code, 0, err)


def phase9_problems(script, target, other):
    """Problemas del rechazo del nivel por proyecto: lista vacia = correcto (casos 48, parte sin escritura)."""
    problems = []
    config = os.path.join(target, "synclayer-config.json")
    write(config, '{"level": 3}\n')
    write(os.path.join(other, "synclayer-config.json"), '{"level": 1}\n')
    forms = ((["level", "3"], MSG_PHASE9_HINT), (["level", "-"], MSG_PHASE9_HINT),
             (["level", "--inherit"], MSG_PHASE9), (["level", "--inherit", "--confirm", TOKEN], MSG_PHASE9))
    for form, message in forms:
        before = (tree_hash(target), tree_hash(other))
        code, out, err = run(["--target", target, "--cwd", other] + form, cwd=other, script=script)
        if (code, out, err) != (1, "", message + "\n"):
            problems.append(("result", form))
        if (tree_hash(target), tree_hash(other)) != before:
            problems.append(("tree", form))
    with open(config, "rb") as f:
        if f.read() != b'{"level": 3}\n':
            problems.append(("config", None))
    return problems


class ProjectLevelReserved(Base):
    """Caso 48, parte que no escribe."""

    def test_rejects_project_forms_without_touching_anything(self):
        self.assertEqual(phase9_problems(SCRIPT, self.target, self.other), [])

    def test_message_is_a_single_constant(self):
        with open(SCRIPT, "rb") as f:
            text = f.read().decode("ascii")
        self.assertEqual(text.count("Fase 9, no disponible"), 1)
        self.assertEqual(len(re.findall(r"^MSG_PROJECT_PHASE9 = ", text, re.M)), 1)

    def test_mutation_removing_the_rejection_fails(self):
        for old, new in (("if args.value is not None and not args.is_global:", "if False:"),
                         ("if args.inherit:", "if False:")):
            with self.subTest(old=old):
                repo = os.path.join(self.tmp, "mut-" + str(abs(hash(old))))
                os.makedirs(os.path.join(repo, "tools"))
                shutil.copy(os.path.join(ROOT, "install-manifest.json"), repo)
                shutil.copy(os.path.join(TOOLS, "ui_config.py"), os.path.join(repo, "tools"))
                with open(SCRIPT, "rb") as f:
                    text = f.read().decode("ascii")
                self.assertEqual(text.count(old), 1)
                mutant = os.path.join(repo, "tools", "sl_cli.py")
                write(mutant, text.replace(old, new))
                t = os.path.join(repo, "mt")
                o = os.path.join(repo, "mo")
                os.makedirs(t)
                os.makedirs(o)
                self.assertNotEqual(phase9_problems(mutant, t, o), [])


class CwdIsReserved(Base):
    """Caso 49, parte que no escribe."""

    def make_trap(self):
        trap = os.path.join(self.tmp, "trap dir 'q' " + chr(0xE9) + chr(0xF1))
        write(os.path.join(trap, "synclayer-config.json"), '{"level": 1}\n')
        write(os.path.join(trap, ".synclayer", "config.json"), '{"level": 2}\n')
        write(os.path.join(trap, ".claude", "settings.json"), "{}\n")
        return trap

    def test_output_is_identical_with_and_without_cwd(self):
        write(os.path.join(self.target, "synclayer-config.json"), '{"level": 3}\n')
        write_state(self.target, 5)
        trap = self.make_trap()
        before = tree_hash(trap)
        target_before = tree_hash(self.target)
        forms = (["status"], ["level"], ["alias"], ["plans"], ["dryrun"], ["apply"], ["level", "3"],
                 ["level", "--inherit"], ["level", "3", "--global"])
        for form in forms:
            with self.subTest(form=form):
                plain = run(["--target", self.target] + form, cwd=self.other, home=self.home)
                with_cwd = run(["--target", self.target, "--cwd", trap] + form, cwd=self.other, home=self.home)
                self.assertEqual(plain, with_cwd)
                inside = run(["--target", self.target, "--cwd", trap] + form, cwd=trap, home=self.home)
                self.assertEqual(plain, inside)
        self.assertEqual(tree_hash(trap), before)
        self.assertEqual(tree_hash(self.target), target_before)

    def test_cwd_value_that_does_not_exist_is_accepted_and_ignored(self):
        code, out, _err = self.cli("--cwd", os.path.join(self.tmp, "nonexistent"), "level")
        self.assertEqual(code, 0)
        self.assertIn("Nivel de SyncLayer configurado", out)

    def test_static_cwd_never_reaches_a_call(self):
        self.assertEqual(cwd_problems(source_text()), [])

    def test_cwd_verifier_catches_evasions(self):
        base = source_text()
        mutants = {
            "getattr": "\n_x = getattr(args, 'cwd_' + 'ignored')\n",
            "getattr-alias": "\n_x = getattr(ns, 'cw' + 'd_ignored')\n",
            "listdir": "\n_x = os.listdir(args.cwd_ignored)\n",
            "vars": "\n_x = vars(args)\n",
            "dict": "\n_x = args.__dict__\n",
            "argv": "\n_x = sys.argv\n",
            "alias-args": "\n_x = args\n",
            "getcwd": "\n_x = os.getcwd()\n",
            "cwd-kw": "\nrun_job([], cwd=_other)\n",
            "cwd-kw-args": "\nrun_job([], cwd=args.cwd_ignored)\n",
            "const": "\n_x = 'cwd_ignored'\n",
            "scandir": "\n_x = os.scandir('.')\n",
            "glob": "\n_x = glob.glob('*')\n",
            "args-get-kwargs": "\n_x = args._get_kwargs()\n",
            "args-getattribute": "\n_x = args.__getattribute__('cwd_' + 'ignored')\n",
            "args-repr": "\n_x = args.__repr__()\n",
            "orig-argv": "\n_x = sys.orig_argv\n",
            "sys-alias-argv": "\nimport sys as s\n_x = s.argv\n",
            "from-sys-argv": "\nfrom sys import argv\n_x = argv\n",
            "from-sys-orig-argv": "\nfrom sys import orig_argv as o\n_x = o\n",
            "from-sys-star": "\nfrom sys import *\n",
            "getattr-other-function": "\ndef _other(stream):\n    return getattr(stream, 'x')\n",
            "getattr-module-level": "\nstream = 1\n_x = getattr(stream, 'x')\n",
            "read-config-abspath": "\n_x = ui_config.read_config(os.path.abspath('.'))\n",
            "read-config-other": "\n_x = ui_config.read_config(_p)\n",
            "read-config-bare": "\n_x = read_config(os.curdir)\n",
            "abspath-dot": "\n_x = os.path.abspath('.')\n",
            "getcwdb": "\n_x = os.getcwdb()\n",
        }
        for name, extra in mutants.items():
            with self.subTest(mutant=name):
                self.assertNotEqual(cwd_problems(base + extra), [])
        self.assertEqual(cwd_problems(base + "\nREPO_ROOT = 1\nrun_job([], cwd=REPO_ROOT)\n"), [])
        for name, extra in mutants.items():
            with self.subTest(line_of=name):
                problems = cwd_problems(base + extra)
                self.assertTrue(any(isinstance(p[2], int) for p in problems), problems)

    def test_other_verifiers_report_line_numbers(self):
        base = source_text()
        for problem in write_problems(base + "\nopen(_p, 'wb')\n"):
            self.assertIsInstance(problem[2], int)
        for problem in import_problems(base + "\nimport names\n", tests_modules()):
            self.assertIsInstance(problem[2], int)


def source_text(path=None):
    with open(SCRIPT if path is None else path, "rb") as f:
        return f.read().decode("ascii")


def _dotted(node):
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        parts.append(node.id)
        return ".".join(reversed(parts))
    return None


def _docstring_ids(tree):
    ids = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.ClassDef)) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant):
                ids.add(id(first.value))
    return ids


def _enclosing_function(node, parents):
    while id(node) in parents:
        node = parents[id(node)]
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            return node.name
    return None


def cwd_problems(text):
    """--cwd no llega a ningun sitio: el valor solo existe como dest, 'args' solo se lee por atributo publico (o se pasa
    a COMMANDS[...]), ningun atributo de args que empiece por '_', ninguna forma de lectura indirecta (getattr fuera
    de _say, vars, argv y orig_argv por cualquier via, listados, el cwd del proceso, read_config con otro argumento
    que 'target') ni 'cwd=' distinto de REPO_ROOT. Las listas prohibidas son el ALCANCE DE T6: T7 (write_config) y T8
    (subprocess, ui_jobs) las ajustan a proposito. Cada problema es (clase, detalle, linea). Lista vacia = correcto."""
    tree = ast.parse(text)
    docs = _docstring_ids(tree)
    parents = {}
    for node in ast.walk(tree):
        for child in ast.iter_child_nodes(node):
            parents[id(child)] = node
    problems = []
    dest_count = 0
    dest_line = None
    for node in ast.walk(tree):
        line = getattr(node, "lineno", None)
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docs:
            if "cwd" in node.value.lower():
                if node.value == "cwd_ignored":
                    dest_count += 1
                    dest_line = line
                elif node.value != "--cwd":
                    problems.append(("const", node.value, line))
        elif isinstance(node, ast.Attribute):
            if "cwd" in node.attr.lower() or node.attr in ("__dict__", "argv", "orig_argv", "curdir"):
                problems.append(("attr", node.attr, line))
            elif isinstance(node.value, ast.Name) and node.value.id == "args" and node.attr.startswith("_"):
                problems.append(("args-private", node.attr, line))
        elif isinstance(node, ast.ImportFrom):
            if node.module == "sys" and any(a.name in ("argv", "orig_argv", "*") for a in node.names):
                problems.append(("from-sys", node.module, line))
        elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
            parent = parents[id(node)]
            if node.id in ("vars", "glob", "pathlib", "Path", "listdir", "scandir"):
                problems.append(("name", node.id, line))
            if node.id == "args":
                ok = isinstance(parent, ast.Attribute) and parent.value is node
                if isinstance(parent, ast.Call) and isinstance(parent.func, ast.Subscript) and \
                        _dotted(parent.func.value) == "COMMANDS" and node in parent.args:
                    ok = True
                if not ok:
                    problems.append(("bare-args", None, line))
        elif isinstance(node, ast.Call):
            dotted = _dotted(node.func)
            if dotted in ("os.listdir", "os.scandir", "os.walk", "os.chdir", "os.getcwd", "os.getcwdb"):
                problems.append(("call", dotted, line))
            if dotted in ("ui_config.read_config", "read_config"):
                first = node.args[0] if node.args else None
                if not (len(node.args) == 1 and not node.keywords and isinstance(first, ast.Name) and
                        first.id == "target"):
                    problems.append(("read-config-arg", None, line))
            if dotted in ("os.path.abspath", "os.path.realpath", "os.path.normpath") and node.args and \
                    isinstance(node.args[0], ast.Constant) and node.args[0].value in ("", ".", ".."):
                problems.append(("process-cwd", dotted, line))
            if isinstance(node.func, ast.Name) and node.func.id == "getattr":
                first = node.args[0] if node.args else None
                if not (_enclosing_function(node, parents) == "_say" and isinstance(first, ast.Name) and
                        first.id == "stream"):
                    problems.append(("getattr", None, line))
            for kw in node.keywords:
                if kw.arg == "cwd" and not (isinstance(kw.value, ast.Name) and kw.value.id == "REPO_ROOT"):
                    problems.append(("cwd-kw", None, line))
    if dest_count != 1:
        problems.append(("dest-count", dest_count, dest_line))
    return problems


WRITE_ATTRS = ("write_text", "write_bytes", "touch", "mkdir", "unlink", "rmdir", "symlink_to", "hardlink_to")


def write_problems(text):
    """Ninguna llamada abre para escribir ni cambia el disco (AST: comillas simples o dobles, mode= por nombre,
    Path.open, pathlib.write_*). Es el ALCANCE DE T6: T7 (write_config) lo ajusta a proposito. Cada problema es
    (clase, detalle, linea). Lista vacia = correcto."""
    problems = []
    for node in ast.walk(ast.parse(text)):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        dotted = _dotted(func)
        if dotted == "os.open":
            problems.append(("os.open", None, node.lineno))
        if isinstance(func, ast.Attribute) and func.attr in WRITE_ATTRS:
            problems.append(("write-attr", func.attr, node.lineno))
        is_open = (isinstance(func, ast.Name) and func.id == "open") or \
                  (isinstance(func, ast.Attribute) and func.attr == "open" and dotted != "os.open")
        if is_open:
            mode = None
            positional = 1 if isinstance(func, ast.Name) else 0
            if len(node.args) > positional:
                mode = node.args[positional]
            for kw in node.keywords:
                if kw.arg == "mode":
                    mode = kw.value
            if mode is not None and not (isinstance(mode, ast.Constant) and mode.value in ("r", "rb")):
                problems.append(("open-mode", None, node.lineno))
    return problems


def path_problems(text):
    """sys.path: nada de insert (anteponer pisa la biblioteca estandar), append solo de _HERE, ni asignar ni sumar."""
    problems = []
    for node in ast.walk(ast.parse(text)):
        if isinstance(node, ast.Call):
            dotted = _dotted(node.func)
            if dotted == "sys.path.insert":
                problems.append(("insert", None))
            elif dotted in ("sys.path.append", "sys.path.extend"):
                ok = dotted == "sys.path.append" and len(node.args) == 1 and not node.keywords and \
                    isinstance(node.args[0], ast.Name) and node.args[0].id == "_HERE"
                if not ok:
                    problems.append((dotted, None))
        targets = []
        if isinstance(node, ast.Assign):
            targets = node.targets
        elif isinstance(node, (ast.AugAssign, ast.AnnAssign)):
            targets = [node.target]
        for target in targets:
            if _dotted(target) == "sys.path" or (isinstance(target, ast.Subscript) and
                                                 _dotted(target.value) == "sys.path"):
                problems.append(("assign", None))
    return problems


def import_problems(text, forbidden):
    """Nada de importar modulos de tests/ (la lista sale del listado de la carpeta) ni importacion dinamica. Es el
    ALCANCE DE T6: T8 (subprocess, ui_jobs) lo ajusta a proposito. Cada problema es (clase, detalle, linea)."""
    problems = []
    for node in ast.walk(ast.parse(text)):
        names = []
        if isinstance(node, ast.Import):
            names = [a.name.split(".")[0] for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            names = [(node.module or "").split(".")[0]]
        for name in names:
            if name in forbidden or name in ("tests", "importlib", "runpy"):
                problems.append(("import", name, node.lineno))
        if isinstance(node, ast.Call):
            dotted = _dotted(node.func)
            if dotted in ("__import__", "importlib.import_module", "runpy.run_path", "exec", "eval", "compile"):
                problems.append(("dynamic", dotted, node.lineno))
    return problems


def tests_modules():
    return {n[:-3] for n in os.listdir(HERE) if n.endswith(".py") and n != "__init__.py"}


class ModuleContract(unittest.TestCase):
    """Criterios de aceptacion estaticos: ASCII, sin escritura, sin procesos, sin importar tests/."""

    def test_no_file_is_opened_for_writing_and_no_process_runs(self):
        text = source_text()
        self.assertEqual(write_problems(text), [])
        for forbidden in (r"\bos\.open\b", r"\bos\.replace\b", r"\bos\.remove\b", r"\bos\.unlink\b", r"\bos\.mkdir",
                          r"\bos\.makedirs\b", r"\bos\.rename\b", r"\bos\.system\b", r"\bsubprocess\b", r"\bshutil\b",
                          r"\bwrite_config\b", r"\btempfile\b", r"shell\s*=\s*True", r"-Force", r"-BackupDir"):
            self.assertIsNone(re.search(forbidden, text), forbidden)

    def test_write_verifier_catches_mutants(self):
        base = source_text()
        mutants = ("\nopen(_p, 'wb')\n", '\nopen(_p, "w")\n', "\nopen(_p, mode='a')\n", "\nopen(_p, _m)\n",
                   "\nopen(_p, 'r+b')\n", "\npathlib.Path(_p).write_text('x')\n", "\nPath(_p).write_bytes(b'x')\n",
                   "\nPath(_p).open('w')\n", "\nPath(_p).open(mode='wb')\n", "\nPath(_p).touch()\n",
                   "\nos.open(_p, 1)\n")
        for extra in mutants:
            with self.subTest(extra=extra):
                self.assertNotEqual(write_problems(base + extra), [])
        for extra in ("\nopen(_p, 'rb')\n", "\nopen(_p)\n", "\nPath(_p).open('rb')\n"):
            with self.subTest(ok=extra):
                self.assertEqual(write_problems(base + extra), [])

    def test_does_not_import_from_tests(self):
        text = source_text()
        forbidden = tests_modules()
        self.assertIn("names", forbidden)
        self.assertEqual(import_problems(text, forbidden), [])
        self.assertEqual(path_problems(text), [])

    def test_import_and_path_verifiers_catch_mutants(self):
        base = source_text()
        forbidden = tests_modules()
        for extra in ("\nimport names\n", "\nimport json, names\n", "\nfrom aliases_ref import X\n",
                      "\nimport test_install\n", "\nfrom tests import names\n", "\nimport importlib\n",
                      "\n__import__('names')\n", "\nexec('x')\n"):
            with self.subTest(extra=extra):
                self.assertNotEqual(import_problems(base + extra, forbidden), [])
        paths = ("\nsys.path.append(_TESTS)\n", "\nsys.path.append(os.getcwd())\n", "\nsys.path.insert(0, _HERE)\n",
                 "\nsys.path.insert(1, _HERE)\n", "\nsys.path.extend([_HERE])\n", "\nsys.path = []\n",
                 "\nsys.path += ['x']\n", "\nsys.path[0:0] = ['x']\n")
        for extra in paths:
            with self.subTest(extra=extra):
                self.assertNotEqual(path_problems(base + extra), [])
        self.assertNotEqual(path_problems(base.replace("sys.path.append(_HERE)", "sys.path.insert(0, _HERE)")), [])

    def test_import_dir_comes_from_file_not_cwd(self):
        text = source_text()
        self.assertIn("os.path.dirname(os.path.abspath(__file__))", text)
        self.assertNotIn("getcwd", text)

    def test_the_hardened_reader_is_used_for_the_state(self):
        text = source_text()
        self.assertIn("ui_config.read_bounded_file(", text)
        calls = [n for n in ast.walk(ast.parse(text)) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
                 and n.func.id == "open"]
        self.assertEqual(calls, [], "sl_cli no abre archivos por su cuenta")


class RunsFromAForeignCwd(Base):
    """Caso 38."""

    def test_isolated_mode_imports_its_own_ui_config(self):
        trap = os.path.join(self.tmp, "trap")
        os.makedirs(trap)
        marker = os.path.join(trap, "trap-ran.txt")
        write(os.path.join(trap, "ui_config.py"), "open(%r, 'w').write('x')\nraise SystemExit(77)\n" % marker)
        write(os.path.join(trap, "json.py"), "raise SystemExit(78)\n")
        code, out, err = run(["--target", self.target, "status"], cwd=trap, home=self.home)
        self.assertEqual((code, err), (0, ""))
        self.assertIn("Nivel de SyncLayer configurado: 5", out)
        self.assertFalse(os.path.exists(marker))

    def test_relative_script_path_from_the_repo_root(self):
        code, out, _err = run(["--target", self.target, "level"], cwd=ROOT, home=self.home,
                              script=os.path.join("tools", "sl_cli.py"))
        self.assertEqual(code, 0)
        self.assertIn("Nivel de SyncLayer configurado: 5", out)


class MainRobustness(Base):
    """Punto C: parse_args y la carga de ui_config tambien fallan con mensaje fijo."""

    def fake_parser(self, exc):
        class Fake:
            def parse_args(self, _argv):
                raise exc
        return Fake()

    def test_parse_args_keyboard_interrupt_is_130(self):
        import sl_cli
        with mock.patch.object(sl_cli, "build_parser", return_value=self.fake_parser(KeyboardInterrupt())):
            self.assertEqual(sl_cli.main(["--target", self.target, "status"]), 130)

    def test_parse_args_unexpected_error_prints_only_the_class_name(self):
        import sl_cli
        err = io.StringIO()
        with mock.patch.object(sl_cli, "build_parser", return_value=self.fake_parser(RuntimeError(SECRET))):
            with contextlib.redirect_stderr(err):
                self.assertEqual(sl_cli.main(["--target", self.target, "status"]), 1)
        self.assertEqual(err.getvalue(), "error inesperado: RuntimeError\n")

    def mutant_repo(self, ui_config_text):
        repo = os.path.join(self.tmp, "repo-" + str(abs(hash(ui_config_text))))
        os.makedirs(os.path.join(repo, "tools"))
        shutil.copy(os.path.join(ROOT, "install-manifest.json"), repo)
        shutil.copy(SCRIPT, os.path.join(repo, "tools"))
        write(os.path.join(repo, "tools", "ui_config.py"), ui_config_text)
        return os.path.join(repo, "tools", "sl_cli.py")

    def test_uncaught_exception_prints_no_frames_or_paths(self):
        with open(os.path.join(TOOLS, "ui_config.py"), "rb") as f:
            real_ui_config = f.read().decode("ascii")
        text = source_text()
        marker = 'if __name__ == "__main__":'
        self.assertEqual(text.count(marker), 1)
        results = {}
        for label, body in (("with", text), ("without", text.replace("sys.tracebacklimit = 0", "pass"))):
            body = body.replace(marker, "raise RuntimeError('boom')\n" + marker)
            repo = os.path.join(self.tmp, "tb-" + label)
            os.makedirs(os.path.join(repo, "tools"))
            shutil.copy(os.path.join(ROOT, "install-manifest.json"), repo)
            write(os.path.join(repo, "tools", "ui_config.py"), real_ui_config)
            write(os.path.join(repo, "tools", "sl_cli.py"), body)
            results[label] = run(["--target", self.target, "status"], cwd=self.other, home=self.home,
                                 script=os.path.join(repo, "tools", "sl_cli.py"))
        code, _out, err = results["with"]
        self.assertNotEqual(code, 0)
        self.assertIn("RuntimeError: boom", err)
        self.assertNotIn("File ", err)
        self.assertNotIn(self.tmp, err)
        # control: sin la sentencia salen los marcos con la ruta
        self.assertIn("File ", results["without"][2])
        self.assertIn(self.tmp, results["without"][2])

    def test_traceback_limit_is_set_right_after_the_imports(self):
        tree = ast.parse(source_text())
        body = [n for n in tree.body if not (isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant))]
        index = next(i for i, n in enumerate(body) if isinstance(n, ast.Assign) and
                     _dotted(n.targets[0]) == "sys.tracebacklimit")
        self.assertTrue(all(isinstance(n, (ast.Import, ast.ImportFrom)) for n in body[:index]))
        self.assertEqual(body[index].value.value, 0)

    def test_ui_config_that_fails_to_load_gives_a_fixed_message(self):
        bodies = ("raise RuntimeError(%r)\n" % SECRET, "raise SystemExit(77)\n", "import nonexistent_" + SECRET + "\n",
                  'ALIAS_PATTERN = "("\nPLANS_DIR_PATTERN = "x"\nPLANS_DIR_MAX_LENGTH = 1\n', "ALIAS_PATTERN = 1\n")
        for body in bodies:
            with self.subTest(body=body):
                script = self.mutant_repo(body)
                code, out, err = run(["--target", self.target, "status"], cwd=self.other, home=self.home,
                                     script=script)
                self.assertEqual((code, out, err), (1, "", MSG_LOAD + "\n"))
                self.assertNotIn(self.tmp, err)


class Interrupt(unittest.TestCase):
    def test_keyboard_interrupt_exits_130(self):
        import sl_cli
        original = sl_cli.COMMANDS["status"]
        self.addCleanup(sl_cli.COMMANDS.__setitem__, "status", original)

        def boom(_args, _target):
            raise KeyboardInterrupt()
        sl_cli.COMMANDS["status"] = boom
        tmp = tempfile.mkdtemp(prefix="sl-cli-test-")
        self.addCleanup(shutil.rmtree, tmp, True)
        self.assertEqual(sl_cli.main(["--target", tmp, "status"]), 130)


if __name__ == "__main__":
    unittest.main()
