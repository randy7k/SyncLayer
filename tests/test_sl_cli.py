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

import aliases_ref as ar  # noqa: E402
import names as nm  # noqa: E402
import plans_ref as pr  # noqa: E402
import ui_config  # noqa: E402
import ui_jobs as uj  # noqa: E402

ROLES, _PATHS = ui_config.read_manifest()
CONFIG = "synclayer-config.json"
POWERSHELL = shutil.which("powershell")
NO_POWERSHELL = "no hay powershell.exe en el PATH: la prueba real de install.ps1 se omite"
SCOPE = "Alcance: global\n"
PENDING = "Pendiente de aplicar: usa /sl-dryrun y /sl-apply\n"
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

    def test_dryrun_and_apply_are_not_available_yet(self):
        self.populate()
        before = tree_hash(self.target)
        forms = (["dryrun"], ["dryrun", "--global"], ["apply"], ["apply", "--global"],
                 ["apply", "--confirm", TOKEN])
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
    write(config, '{"level": 2}\n')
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
        if f.read() != b'{"level": 2}\n':
            problems.append(("config", None))
    if sorted(os.listdir(target)) != [CONFIG]:
        problems.append(("listing", None))
    return problems


class ProjectLevelReserved(Base):
    """Caso 48, parte que no escribe."""

    def test_rejects_project_forms_without_touching_anything(self):
        self.assertEqual(phase9_problems(SCRIPT, self.target, self.other), [])

    def test_the_write_is_never_reached(self):
        import sl_cli
        for form in (["level", "3"], ["level", "-"], ["level", "--inherit"],
                     ["level", "--inherit", "--confirm", TOKEN]):
            with self.subTest(form=form):
                with mock.patch.object(ui_config, "write_config", side_effect=AssertionError("write")) as w, \
                        mock.patch.object(ui_config, "read_config", side_effect=AssertionError("read")) as r, \
                        contextlib.redirect_stderr(io.StringIO()) as err:
                    code = sl_cli.main(["--target", self.target, "--cwd", self.other] + form)
                self.assertEqual(code, 1)
                self.assertTrue(err.getvalue().startswith(MSG_PHASE9))
                w.assert_not_called()
                r.assert_not_called()

    def test_cmd_level_rejects_by_itself_without_global(self):
        """Defensa en profundidad (T7): cmd_level rechaza solo, sin pasar por main, antes de leer o escribir."""
        import sl_cli
        for value in ("3", "-"):
            with self.subTest(value=value):
                args = sl_cli.build_parser().parse_args(["--target", self.target, "level", value])
                self.assertFalse(args.is_global)
                with mock.patch.object(ui_config, "write_config", side_effect=AssertionError("write")) as w, \
                        mock.patch.object(ui_config, "read_config", side_effect=AssertionError("read")) as r, \
                        contextlib.redirect_stderr(io.StringIO()) as err, \
                        contextlib.redirect_stdout(io.StringIO()) as out:
                    code = sl_cli.cmd_level(args, self.target)
                self.assertEqual(code, 1)
                self.assertEqual(err.getvalue(), MSG_PHASE9_HINT + "\n")
                self.assertEqual(out.getvalue(), "")
                w.assert_not_called()
                r.assert_not_called()
                self.assertEqual(os.listdir(self.target), [])

    def test_message_is_a_single_constant(self):
        with open(SCRIPT, "rb") as f:
            text = f.read().decode("ascii")
        self.assertEqual(text.count("Fase 9, no disponible"), 1)
        self.assertEqual(len(re.findall(r"^MSG_PROJECT_PHASE9 = ", text, re.M)), 1)

    def mutant_problems(self, replacements, name):
        repo = os.path.join(self.tmp, "mut-" + name)
        os.makedirs(os.path.join(repo, "tools"))
        shutil.copy(os.path.join(ROOT, "install-manifest.json"), repo)
        shutil.copy(os.path.join(TOOLS, "ui_config.py"), os.path.join(repo, "tools"))
        text = source_text()
        for old, new in replacements:
            self.assertEqual(text.count(old), 1, old)
            text = text.replace(old, new)
        mutant = os.path.join(repo, "tools", "sl_cli.py")
        write(mutant, text)
        t = os.path.join(repo, "mt")
        o = os.path.join(repo, "mo")
        os.makedirs(t)
        os.makedirs(o)
        return phase9_problems(mutant, t, o)

    def test_mutation_removing_the_rejection_fails(self):
        main_old = "if args.value is not None and not args.is_global:"
        level_old = "if not args.is_global:"
        # Quitar solo uno de los dos rechazos queda cubierto por el otro (defensa en profundidad); la prueba directa
        # de cmd_level cubre el de cmd_level. Quitar los dos alcanza la escritura.
        self.assertEqual(self.mutant_problems([(main_old, "if False:")], "main-only"), [])
        self.assertEqual(self.mutant_problems([(level_old, "if False:")], "level-only"), [])
        problems = self.mutant_problems([(main_old, "if False:"), (level_old, "if False:")], "both")
        self.assertIn(("config", None), problems)
        self.assertNotEqual(problems, [])
        problems = self.mutant_problems([("if args.inherit:", "if False:")], "inherit")
        self.assertNotEqual(problems, [])


def canon(data):
    return ui_config.serialize_config(data)


def read_bytes(path):
    with open(path, "rb") as f:
        return f.read()


class WriteBase(Base):
    @property
    def cfg(self):
        return os.path.join(self.target, CONFIG)

    def reset(self):
        if os.path.lexists(self.cfg):
            os.unlink(self.cfg)

    def listing(self):
        return sorted(os.listdir(self.target))


class WriteForms(WriteBase):
    """Casos 26, 27 y 28."""

    def test_case26_each_form_writes_the_serialized_file(self):
        cases = (
            (["level", "3", "--global"], {"level": 3}, "Cambiado: level = 3"),
            (["level", "5", "--global"], {"level": 5}, "Cambiado: level = 5"),
            (["alias", ROLE, "mapa-x"], {"aliases": {ROLE: "mapa-x"}}, "Cambiado: alias %s -> mapa-x" % ROLE),
            (["plans", "notas/planes"], {"plans_dir": "notas/planes"}, "Cambiado: plans_dir = notas/planes"),
        )
        for form, data, line in cases:
            with self.subTest(form=form):
                self.reset()
                code, out, err = self.cli(*form)
                self.assertEqual((code, err), (0, ""))
                self.assertEqual(out, SCOPE + line + "\n" + PENDING)
                self.assertEqual(read_bytes(self.cfg), canon(data))
                self.assertEqual(self.listing(), [CONFIG])

    def test_the_three_keys_accumulate_in_canonical_form(self):
        for form in (["plans", "notas/planes"], ["alias", ROLE, "mapa-x"], ["level", "2", "--global"]):
            self.assertEqual(self.cli(*form)[0], 0)
        self.assertEqual(read_bytes(self.cfg),
                         canon({"level": 2, "aliases": {ROLE: "mapa-x"}, "plans_dir": "notas/planes"}))

    def test_case27_dash_removes_the_key(self):
        self.assertEqual(self.cli("plans", "notas/planes")[0], 0)
        self.assertEqual(self.cli("alias", ROLE, "mapa-x")[0], 0)
        self.assertEqual(self.cli("alias", OTHER_ROLE, "mapa-y")[0], 0)
        self.assertEqual(self.cli("level", "2", "--global")[0], 0)
        full = {"level": 2, "aliases": {ROLE: "mapa-x", OTHER_ROLE: "mapa-y"}, "plans_dir": "notas/planes"}
        self.assertEqual(read_bytes(self.cfg), canon(full))
        code, out, err = self.cli("alias", ROLE, "-")
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(out, SCOPE + "Cambiado: alias %s quitado\n" % ROLE + PENDING)
        full["aliases"] = {OTHER_ROLE: "mapa-y"}
        self.assertEqual(read_bytes(self.cfg), canon(full))
        # quitar el ultimo alias quita la clave aliases entera (no queda un objeto vacio)
        self.assertEqual(self.cli("alias", OTHER_ROLE, "-")[0], 0)
        del full["aliases"]
        self.assertEqual(read_bytes(self.cfg), canon(full))
        self.assertNotIn(b"aliases", read_bytes(self.cfg))
        code, out, err = self.cli("level", "-", "--global")
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(out, SCOPE + "Cambiado: level quitado (vuelve al valor por defecto)\n" + PENDING)
        self.assertEqual(read_bytes(self.cfg), canon({"plans_dir": "notas/planes"}))
        code, out, err = self.cli("plans", "-")
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(out, SCOPE + "Cambiado: plans_dir quitado (vuelve al valor por defecto)\n" + PENDING)
        # quitar la ultima clave deja {} (el archivo no se borra)
        self.assertEqual(read_bytes(self.cfg), b"{}\n")
        self.assertEqual(self.listing(), [CONFIG])

    def test_case27_removing_what_is_not_there_does_not_write(self):
        level, alias, plans = ["level", "-", "--global"], ["alias", ROLE, "-"], ["plans", "-"]
        cases = (
            (None, (level, alias, plans)),
            (b"{}\n", (level, alias, plans)),
            (canon({"plans_dir": "notas/planes"}), (level, alias)),
            (canon({"level": 2}), (alias, plans)),
            (canon({"aliases": {OTHER_ROLE: "mapa-y"}}), (level, alias, plans)),
            (b'{"aliases":{}}', (level, alias, plans)),
        )
        for seed, forms in cases:
            for form in forms:
                with self.subTest(seed=seed, form=form):
                    self.reset()
                    if seed is not None:
                        write(self.cfg, seed.decode("ascii"))
                    before = tree_hash(self.target)
                    code, out, err = self.cli(*form)
                    self.assertEqual((code, err), (0, ""))
                    self.assertTrue(out.startswith("Sin cambios: "), out)
                    self.assertNotIn("Pendiente", out)
                    self.assertEqual(tree_hash(self.target), before)

    def test_same_value_is_not_written(self):
        """Fijar el valor que ya habia (archivo valido existente): sin escribir, 'Sin cambios', exit 0. No
        canonicaliza un archivo ya valido: sus bytes quedan como estaban."""
        forms = (["level", "3", "--global"], ["alias", ROLE, "mapa-x"], ["plans", "notas/planes"])
        seeds = (
            b'{ "level" : 3, "aliases" : {"%s": "mapa-x"}, "plans_dir" : "notas/planes" }' % ROLE.encode("ascii"),
            canon({"level": 3, "aliases": {ROLE: "mapa-x"}, "plans_dir": "notas/planes"}),
        )
        for seed in seeds:
            for form in forms:
                with self.subTest(seed=seed, form=form):
                    self.reset()
                    write(self.cfg, seed.decode("ascii"))
                    before = tree_hash(self.target)
                    code, out, err = self.cli(*form)
                    self.assertEqual((code, err), (0, ""))
                    self.assertTrue(out.startswith("Sin cambios: "), out)
                    self.assertNotIn("Alcance", out)
                    self.assertNotIn("Pendiente", out)
                    self.assertEqual(tree_hash(self.target), before)
                    self.assertEqual(read_bytes(self.cfg), seed)

    def test_case28_changing_one_key_keeps_the_others_in_canonical_form(self):
        seed = ('{"plans_dir":"notas/planes","aliases":{"%s":"mapa-y","%s":"mapa-x"},"level":2}'
                % (OTHER_ROLE, ROLE))
        base = {"level": 2, "aliases": {ROLE: "mapa-x", OTHER_ROLE: "mapa-y"}, "plans_dir": "notas/planes"}
        cases = (
            (["level", "4", "--global"], dict(base, level=4)),
            (["level", "-", "--global"], {k: v for k, v in base.items() if k != "level"}),
            (["alias", ROLE, "mapa-z"], dict(base, aliases={ROLE: "mapa-z", OTHER_ROLE: "mapa-y"})),
            (["alias", ROLE, "-"], dict(base, aliases={OTHER_ROLE: "mapa-y"})),
            (["plans", "otras/notas"], dict(base, plans_dir="otras/notas")),
            (["plans", "-"], {k: v for k, v in base.items() if k != "plans_dir"}),
        )
        for form, expected in cases:
            with self.subTest(form=form):
                write(self.cfg, seed)
                code, _out, err = self.cli(*form)
                self.assertEqual((code, err), (0, ""))
                self.assertEqual(read_bytes(self.cfg), canon(expected))
        # el resto de las claves, byte a byte: lo que produce serialize_config para esas claves
        write(self.cfg, seed)
        self.assertEqual(self.cli("level", "4", "--global")[0], 0)
        rest = {k: v for k, v in json.loads(read_bytes(self.cfg).decode("ascii")).items() if k != "level"}
        self.assertEqual(rest, {k: v for k, v in base.items() if k != "level"})


@unittest.skipUnless(POWERSHELL, NO_POWERSHELL)
class InstallerAcceptsWhatIsWritten(WriteBase):
    """Caso 26: install.ps1 -DryRun real acepta lo que graba sl_cli."""

    def setUp(self):
        super().setUp()
        self.src = os.path.join(self.tmp, "origen")
        os.makedirs(self.src)
        shutil.copyfile(os.path.join(ROOT, "install.ps1"), os.path.join(self.src, "install.ps1"))
        shutil.copyfile(os.path.join(ROOT, "install-manifest.json"), os.path.join(self.src, "install-manifest.json"))
        for rel in pr.managed_paths():
            dest = os.path.join(self.src, *rel.split("/"))
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            shutil.copyfile(os.path.join(ROOT, *rel.split("/")), dest)

    def dryrun(self):
        drive, tail = os.path.splitdrive(self.home)
        env = dict(os.environ)
        env.update({"HOME": self.home, "USERPROFILE": self.home, "HOMEDRIVE": drive, "HOMEPATH": tail or self.home})
        argv = uj.build_dryrun_argv(POWERSHELL, os.path.join(self.src, "install.ps1"), self.target)
        return uj.run_job(argv, uj.DRYRUN_TIMEOUT, uj.MAX_STREAM_BYTES, env=env, cwd=self.tmp)

    def test_case26_a_real_dryrun_accepts_each_written_file(self):
        steps = (
            (["level", "3", "--global"], ["Nivel: 3 (synclayer-config.json)"], ["Alias:", "Planes:"]),
            (["alias", ROLE, "mapa-x"], ["Alias: %s -> mapa-x (agents/mapa-x.md)" % ROLE], ["Planes:"]),
            (["plans", "notas/planes"], ["Planes: notas/planes"], []),
            (["alias", ROLE, "-"], ["Planes: notas/planes"], ["Alias:"]),
            (["plans", "-"], ["Nivel: 3 (synclayer-config.json)"], ["Alias:", "Planes:"]),
            (["level", "-", "--global"], ["Nivel: 5"], ["Alias:", "Planes:"]),
        )
        for form, want, absent in steps:
            with self.subTest(form=form):
                code, _out, err = self.cli(*form)
                self.assertEqual((code, err), (0, ""))
                result = self.dryrun()
                self.assertEqual(result.code, 0, result.stdout + result.stderr)
                self.assertFalse(result.timed_out or result.truncated)
                lines = result.stdout.splitlines()
                for line in want:
                    self.assertTrue(any(l.startswith(line) for l in lines), line + "\n" + result.stdout)
                for prefix in absent:
                    self.assertFalse(any(l.startswith(prefix) for l in lines), prefix + "\n" + result.stdout)
                self.assertEqual(self.listing(), [CONFIG])


class InvalidValues(WriteBase):
    """Caso 29: un valor invalido no escribe y nunca se repite en la salida."""

    def check_refused(self, form, value, seed):
        before = tree_hash(self.target)
        code, out, err = self.cli(*form)
        self.assertEqual(code, 2, (form, out, err))
        self.assertEqual(out, "")
        self.assertEqual(tree_hash(self.target), before)
        self.assertEqual(self.listing(), [CONFIG] if seed is not None else [])
        if len(value) >= 4 and value.strip():
            self.assertNotIn(value, out + err)
        return err

    def test_levels(self):
        for value in ("0", "6", "3.0", "-1", "03", "abc", "", " 3", "3 ", "1e0", "99", SECRET):
            with self.subTest(value=value):
                self.reset()
                write(self.cfg, '{"level": 2}\n')
                self.check_refused(["level", value, "--global"], value, '{"level": 2}\n')
                self.assertEqual(read_bytes(self.cfg), b'{"level": 2}\n')

    def test_plans_corpus(self):
        for value in pr.PLANS_INVALID:
            with self.subTest(invalid=value):
                self.reset()
                write(self.cfg, '{"level": 2}\n')
                self.check_refused(["plans", value], value, '{"level": 2}\n')
                self.assertEqual(read_bytes(self.cfg), b'{"level": 2}\n')
        for value in pr.PLANS_VALID:
            with self.subTest(valid=value):
                self.reset()
                code, _out, err = self.cli("plans", value)
                self.assertEqual((code, err), (0, ""))
                self.assertEqual(read_bytes(self.cfg), canon({"plans_dir": value}))

    ALIAS_VALUES = ("Mapa", "1ab", "a b", "a" * 65, "ma" + chr(0xF1) + "a", "mapa" + chr(10), "yes", "null", "yess",
                    "con", "com1", "lpt9", "explore", "explorer", "general-purpose", "plan", "plans", nm.QA,
                    nm.QA + "-x", "x-" + nm.QA + "-y", nm.DEVELOPER, "a_b-c9", "a" * 64, "mapa", "con1x",
                    ROLE, "mapa" + SECRET)

    def test_alias_corpus_has_the_verdict_of_the_reference(self):
        for value in self.ALIAS_VALUES:
            with self.subTest(value=value):
                self.reset()
                write(self.cfg, '{"level": 2}\n')
                expected_ok = ar.validate_table({ROLE: value}) is None
                if expected_ok:
                    code, _out, err = self.cli("alias", ROLE, value)
                    self.assertEqual((code, err), (0, ""))
                    self.assertEqual(read_bytes(self.cfg), canon({"level": 2, "aliases": {ROLE: value}}))
                else:
                    self.check_refused(["alias", ROLE, value], value, '{"level": 2}\n')
                    self.assertEqual(read_bytes(self.cfg), b'{"level": 2}\n')

    def test_problems_use_the_closed_list_without_the_value(self):
        write(self.cfg, '{"level": 2}\n')
        code, out, err = self.cli("alias", ROLE, "yes")
        self.assertEqual((code, out), (2, ""))
        self.assertEqual(err, "valor invalido: aliases.%s: yaml_word\n" % ROLE)
        code, out, err = self.cli("alias", ROLE, OTHER_ROLE)
        self.assertEqual((code, out), (2, ""))
        self.assertEqual(err, "valor invalido: aliases.%s: is_role_name\n" % ROLE)
        code, out, err = self.cli("plans", "docs/" + nm.DEVELOPER)
        self.assertEqual((code, out), (2, ""))
        self.assertEqual(err, "valor invalido: plans_dir: contains_role_name\n")

    def test_duplicate_alias_is_refused(self):
        write(self.cfg, json.dumps({"aliases": {OTHER_ROLE: "mapa-y"}}) + "\n")
        before = tree_hash(self.target)
        code, out, err = self.cli("alias", ROLE, "mapa-y")
        self.assertEqual((code, out), (2, ""))
        self.assertIn("duplicate_alias", err)
        self.assertNotIn("mapa-y", err)
        self.assertEqual(tree_hash(self.target), before)

    def test_unknown_role_never_writes(self):
        for form in (["alias", "no-such-role", "mapa"], ["alias", "no-such-role", "-"]):
            with self.subTest(form=form):
                code, out, err = self.cli(*form)
                self.assertEqual((code, out), (2, ""))
                self.assertNotIn("no-such-role", err)
                self.assertEqual(self.listing(), [])


FULL_TEXT = canon({"level": 2, "aliases": {ROLE: "mapa-x"}, "plans_dir": "notas/planes"}).decode("ascii")


class BlockedWrites(WriteBase):
    """Caso 30: lo que no se entiende o no es un archivo normal no se escribe (nunca replace_invalid)."""

    FORMS = (["level", "3", "--global"], ["level", "-", "--global"], ["alias", ROLE, "mapa-z"],
             ["alias", ROLE, "-"], ["plans", "otras/notas"], ["plans", "-"])

    def check_all_blocked(self):
        for form in self.FORMS:
            with self.subTest(form=form):
                before = tree_hash(self.target)
                code, out, err = self.cli(*form)
                self.assertEqual((code, out), (1, ""), err)
                self.assertNotIn(SECRET, out + err)
                self.assertNotIn(self.tmp, err)
                self.assertEqual(tree_hash(self.target), before)
                self.assertEqual([n for n in self.listing() if n.endswith(".tmp")], [])

    def test_invalid_file_is_not_replaced(self):
        for body in ("{" + SECRET, '{"level": 9, "%s": 1}' % SECRET, "[1]", "", '{"level": 3, "level": 4}',
                     '{"aliases": {"%s": "x"}}' % SECRET):
            with self.subTest(body=body):
                write(self.cfg, body)
                self.check_all_blocked()
                self.assertEqual(read_bytes(self.cfg), body.encode("ascii"))

    def test_invalid_file_message_is_fixed(self):
        write(self.cfg, "{" + SECRET)
        code, out, err = self.cli("level", "3", "--global")
        self.assertEqual((code, out), (1, ""))
        self.assertEqual(err, "configuracion no valida: bad_json; no se escribio nada. Arreglala a mano o con la UI "
                              "local\n")

    def test_folder_with_that_name(self):
        os.makedirs(self.cfg)
        self.check_all_blocked()
        self.assertTrue(os.path.isdir(self.cfg))

    def test_symbolic_link(self):
        real = os.path.join(self.tmp, "real.json")
        write(real, FULL_TEXT)
        try:
            os.symlink(real, self.cfg)
        except (OSError, NotImplementedError, AttributeError):
            self.skipTest("no se pueden crear enlaces simbolicos aqui")
        self.check_all_blocked()
        self.assertEqual(read_bytes(real), FULL_TEXT.encode("ascii"))

    def test_more_than_one_hard_link(self):
        other = os.path.join(self.tmp, "twin.json")
        write(other, FULL_TEXT)
        try:
            os.link(other, self.cfg)
        except (OSError, NotImplementedError, AttributeError):
            self.skipTest("no se pueden crear enlaces duros aqui")
        self.check_all_blocked()
        self.assertEqual(read_bytes(other), FULL_TEXT.encode("ascii"))
        self.assertEqual(read_bytes(self.cfg), FULL_TEXT.encode("ascii"))

    def test_no_change_ignores_the_file_kind_by_design(self):
        """Limite aceptado (T7): 'Sin cambios' no mira el tipo de archivo; el exit 1 uniforme del caso 30 aplica solo
        cuando hay algo que escribir. Con enlace duro, quitar lo que no esta o fijar el mismo valor sale 0 sin escribir;
        un cambio real sale 1."""
        twin = os.path.join(self.tmp, "twin2.json")
        write(twin, '{"level": 2}\n')
        try:
            os.link(twin, self.cfg)
        except (OSError, NotImplementedError, AttributeError):
            self.skipTest("no se pueden crear enlaces duros aqui")
        before = tree_hash(self.target)
        for form in (["plans", "-"], ["alias", ROLE, "-"], ["level", "2", "--global"]):
            with self.subTest(form=form):
                code, out, err = self.cli(*form)
                self.assertEqual((code, err), (0, ""))
                self.assertTrue(out.startswith("Sin cambios: "), out)
                self.assertNotIn("Pendiente", out)
                self.assertEqual(tree_hash(self.target), before)
        code, out, _err = self.cli("level", "3", "--global")
        self.assertEqual((code, out), (1, ""))
        self.assertEqual(read_bytes(twin), b'{"level": 2}\n')
        self.assertEqual(tree_hash(self.target), before)


class WriteConflict(WriteBase):
    """Caso 31: el archivo cambia entre leer y grabar (inyectado en el mismo proceso)."""

    def run_main(self, form):
        import sl_cli
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = sl_cli.main(["--target", self.target] + form)
        return code, out.getvalue(), err.getvalue()

    def test_change_between_the_read_and_write_config(self):
        write(self.cfg, '{"level": 2}\n')
        real = ui_config.read_config
        calls = []

        def spy(target):
            result = real(target)
            calls.append(1)
            if len(calls) == 1:
                write(self.cfg, '{"level": 4}\n')
            return result
        with mock.patch.object(ui_config, "read_config", spy):
            code, out, err = self.run_main(["level", "3", "--global"])
        self.assertEqual((code, out), (1, ""))
        self.assertEqual(err, "el archivo de configuracion cambio desde que se leyo; repite el comando\n")
        self.assertEqual(read_bytes(self.cfg), b'{"level": 4}\n')
        self.assertEqual(self.listing(), [CONFIG])

    def test_change_after_the_temporary_file_exists(self):
        write(self.cfg, '{"level": 2}\n')
        real = ui_config._open_temporary

        def change_after(path):
            fd = real(path)
            write(self.cfg, '{"level": 4}\n')
            return fd
        with mock.patch.object(ui_config, "_open_temporary", change_after):
            code, out, err = self.run_main(["plans", "notas/planes"])
        self.assertEqual((code, out), (1, ""))
        self.assertIn("cambio desde que se leyo", err)
        self.assertEqual(read_bytes(self.cfg), b'{"level": 4}\n')
        self.assertEqual(self.listing(), [CONFIG])

    def test_file_appears_after_an_absent_read(self):
        real = ui_config.read_config
        calls = []

        def spy(target):
            result = real(target)
            calls.append(1)
            if len(calls) == 1:
                write(self.cfg, '{"level": 4}\n')
            return result
        with mock.patch.object(ui_config, "read_config", spy):
            code, _out, err = self.run_main(["alias", ROLE, "mapa-x"])
        self.assertEqual(code, 1)
        self.assertIn("cambio desde que se leyo", err)
        self.assertEqual(read_bytes(self.cfg), b'{"level": 4}\n')
        self.assertEqual(self.listing(), [CONFIG])

    def test_write_failures_have_fixed_messages(self):
        write(self.cfg, '{"level": 2}\n')
        with mock.patch.object(ui_config, "_replace", lambda src, dst: False):
            code, out, err = self.run_main(["level", "3", "--global"])
        self.assertEqual((code, out), (1, ""))
        self.assertEqual(err, ui_config.ERROR_MESSAGES["replace"] + "\n")
        self.assertEqual(read_bytes(self.cfg), b'{"level": 2}\n')
        self.assertEqual(self.listing(), [CONFIG])


class CwdIsReserved(Base):
    """Caso 49, parte que no escribe."""

    def make_trap(self):
        trap = os.path.join(self.tmp, "trap dir 'q' " + chr(0xE9) + chr(0xF1))
        write(os.path.join(trap, "synclayer-config.json"), '{"level": 1}\n')
        write(os.path.join(trap, ".synclayer", "config.json"), '{"level": 2}\n')
        write(os.path.join(trap, ".claude", "settings.json"), "{}\n")
        return trap

    def test_output_is_identical_with_and_without_cwd(self):
        # forma canonica: `level 3 --global` (T7) reescribe el archivo y con otra forma el arbol cambiaria
        write(os.path.join(self.target, "synclayer-config.json"), canon({"level": 3}).decode("ascii"))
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
            "write-config-cwd": "\nui_config.write_config(args.cwd_ignored, {}, 'x')\n",
            "write-config-args": "\nui_config.write_config(target, args, 'x')\n",
            "write-config-vars": "\nui_config.write_config(target, vars(args), 'x')\n",
            "read-config-cwd": "\nui_config.read_config(args.cwd_ignored)\n",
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
    que 'target') ni 'cwd=' distinto de REPO_ROOT. Ajuste de T7: la escritura (ui_config.write_config) no cambia nada
    aqui, porque este verificador ya cubre lo que importa a --cwd: ningun atributo ni constante con 'cwd' fuera del
    destino unico y 'args' solo por atributo publico, de modo que el valor no puede llegar a write_config ni a ninguna
    llamada de os u open (hay mutantes con write_config). T8 (subprocess, ui_jobs) ajusta lo que le toque. Cada
    problema es (clase, detalle, linea). Lista vacia = correcto."""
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
    Path.open, pathlib.write_*). Ajuste de T7: la unica escritura permitida es ui_config.write_config, que ESTE
    verificador no ve (no es open, ni os.open, ni un metodo de pathlib: no abre nada por su cuenta); de ella se
    ocupa write_config_problems, que fija una sola llamada con tres argumentos y sin replace_invalid. Todo lo demas
    sigue prohibido (open con modo de escritura, os.open, pathlib). Cada problema es (clase, detalle, linea). Lista
    vacia = correcto."""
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


def write_config_problems(text):
    """T7: la UNICA escritura de sl_cli es ui_config.write_config(target, data, etag) y replace_invalid nunca
    existe. Exige exactamente una llamada (por ui_config.write_config o write_config) con tres argumentos
    posicionales (el primero `target`, el tercero un etag: un nombre o atributo que termina en `etag`) y ninguna
    palabra clave; ninguna otra mencion de write_config (un alias o una referencia que no sea la llamada); ninguna
    aparicion de replace_invalid (como palabra clave, nombre, atributo o texto, tambien en una constante) ni de
    `-Force` o `-BackupDir`. Es defensa en profundidad y se esquiva (getattr ya lo prohibe cwd_problems);
    la garantia es la prueba de comportamiento. Cada problema es (clase, detalle, linea)."""
    problems = []
    tree = ast.parse(text)
    docs = _docstring_ids(tree)
    calls = []
    call_funcs = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and _dotted(node.func) in ("ui_config.write_config", "write_config"):
            calls.append(node)
            call_funcs.add(id(node.func))
    if len(calls) != 1:
        problems.append(("write-config-count", len(calls), calls[1].lineno if len(calls) > 1 else None))
    for call in calls:
        first = call.args[0] if call.args else None
        third = call.args[2] if len(call.args) > 2 else None
        third_name = (third.id if isinstance(third, ast.Name) else third.attr if isinstance(third, ast.Attribute)
                      else "")
        if len(call.args) != 3 or call.keywords or any(isinstance(a, ast.Starred) for a in call.args):
            problems.append(("write-config-args", None, call.lineno))
        elif not (isinstance(first, ast.Name) and first.id == "target") or not third_name.endswith("etag"):
            problems.append(("write-config-etag", None, call.lineno))
    for node in ast.walk(tree):
        line = getattr(node, "lineno", None)
        name = None
        if isinstance(node, ast.Name):
            name = node.id
        elif isinstance(node, ast.Attribute):
            name = node.attr
        elif isinstance(node, ast.keyword):
            name = node.arg
            line = node.value.lineno
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            if "replace_invalid" in node.value or "-Force" in node.value or "-BackupDir" in node.value:
                problems.append(("forbidden-text", node.value[:20], line))
            if "write_config" in node.value and id(node) not in docs:
                problems.append(("write-config-text", node.value[:20], line))
            continue
        elif isinstance(node, ast.alias):
            name = node.name
        if name == "replace_invalid":
            problems.append(("replace-invalid", None, line))
        if name == "write_config" and id(node) not in call_funcs:
            problems.append(("write-config-reference", None, line))
    return problems


UI_CONFIG_MODULES = frozenset(n for n in dir(ui_config) if type(getattr(ui_config, n)) is type(os))
OS_ALLOWED = ("lstat", "name", "path")


def ui_config_problems(text):
    """T7: de ui_config solo se usan nombres publicos y propios (nada que empiece por '_', ningun modulo que ui_config
    importa: os, hashlib, json...). Defensa en profundidad (se esquiva con getattr, que cwd_problems prohibe); la
    garantia es la prueba de comportamiento con el hook de eventos de audit. Cada problema es (clase, detalle, linea)."""
    problems = []
    for node in ast.walk(ast.parse(text)):
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "ui_config":
            if node.attr.startswith("_"):
                problems.append(("ui-config-private", node.attr, node.lineno))
            elif node.attr in UI_CONFIG_MODULES:
                problems.append(("ui-config-module", node.attr, node.lineno))
    return problems


def os_problems(text):
    """T7: LISTA BLANCA de lo que sl_cli usa de os: os.lstat, os.name y os.path.*. Todo lo demas (os.popen, os.spawn*,
    os.exec*, os.startfile, os.posix_spawn, os.write, os.truncate, os.link, os.symlink, os.rmdir, os.removedirs,
    os.renames, os.chmod...) esta prohibido; tambien `os` sin atributo (una copia o un getattr), `from os import` y
    `import os as x`. Cada problema es (clase, detalle, linea)."""
    problems = []
    tree = ast.parse(text)
    attr_values = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "os":
            attr_values.add(id(node.value))
            if node.attr not in OS_ALLOWED:
                problems.append(("os-attr", node.attr, node.lineno))
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id == "os" and id(node) not in attr_values:
            problems.append(("os-bare", None, node.lineno))
        elif isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[0] == "os":
            problems.append(("os-from", node.module, node.lineno))
        elif isinstance(node, ast.Import):
            for a in node.names:
                if a.name.split(".")[0] == "os" and (a.asname or a.name != "os"):
                    problems.append(("os-import", a.name, node.lineno))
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
    ALCANCE DE T6; T7 no lo cambia (write_config es de ui_config, no de tests/). T8 (subprocess, ui_jobs) lo ajusta
    a proposito. Cada problema es (clase, detalle, linea)."""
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
        self.assertEqual(os_problems(text), [])
        self.assertEqual(ui_config_problems(text), [])
        for forbidden in (r"\bos\.open\b", r"\bos\.replace\b", r"\bos\.remove\b", r"\bos\.unlink\b", r"\bos\.mkdir",
                          r"\bos\.makedirs\b", r"\bos\.rename\b", r"\bos\.system\b", r"\bsubprocess\b", r"\bshutil\b",
                          r"\btempfile\b", r"shell\s*=\s*True", r"-Force", r"-BackupDir", r"replace_invalid"):
            self.assertIsNone(re.search(forbidden, text), forbidden)

    def test_the_only_write_is_write_config_and_replace_invalid_never_appears(self):
        text = source_text()
        self.assertEqual(write_config_problems(text), [])
        self.assertEqual(len(re.findall(r"ui_config\.write_config\(target, data, read\.etag\)", text)), 1)
        self.assertNotIn("replace_invalid", text)

    def test_write_config_verifier_catches_mutants(self):
        base = source_text()
        good = "ui_config.write_config(target, data, read.etag)"
        self.assertEqual(base.count(good), 1)

        def swap(new):
            return base.replace(good, new)
        mutants = {
            "replace-invalid-true": swap("ui_config.write_config(target, data, read.etag, replace_invalid=True)"),
            "replace-invalid-false": swap("ui_config.write_config(target, data, read.etag, replace_invalid=False)"),
            "fourth-positional": swap("ui_config.write_config(target, data, read.etag, True)"),
            "no-etag": swap("ui_config.write_config(target, data)"),
            "wrong-etag": swap("ui_config.write_config(target, data, 'x')"),
            "wrong-target": swap("ui_config.write_config('x', data, read.etag)"),
            "keyword-etag": swap("ui_config.write_config(target, data, etag=read.etag)"),
            "star": swap("ui_config.write_config(*[target, data, read.etag])"),
            "no-call": swap("None"),
            "second-call": base + "\nui_config.write_config(target, {}, read.etag)\n",
            "bare-second-call": base + "\nwrite_config(target, {}, read.etag)\n",
            "alias": base + "\n_w = ui_config.write_config\n",
            "from-import": base + "\nfrom ui_config import write_config\n",
            "text": base + "\n_x = 'replace_invalid'\n",
            "force-text": base + "\n_x = '-Force'\n",
            "backup-text": base + "\n_x = '-BackupDir'\n",
            "name": base + "\nreplace_invalid = True\n",
            "attribute": base + "\n_x = ns.replace_invalid\n",
        }
        for name, body in mutants.items():
            with self.subTest(mutant=name):
                problems = write_config_problems(body)
                self.assertNotEqual(problems, [])
                self.assertTrue(all(len(p) == 3 for p in problems))
        self.assertEqual(write_config_problems(base), [])

    def test_only_whitelisted_os_and_public_ui_config_names(self):
        text = source_text()
        self.assertEqual(os_problems(text), [])
        self.assertEqual(ui_config_problems(text), [])
        self.assertIn("os", UI_CONFIG_MODULES)
        self.assertIn("hashlib", UI_CONFIG_MODULES)

    def test_os_and_ui_config_verifiers_catch_mutants(self):
        base = source_text()
        os_mutants = ("os.popen('x')", "os.spawnl(0, 'x')", "os.execv('x', [])", "os.startfile('x')",
                      "os.posix_spawn('x', [], {})", "os.write(1, b'x')", "os.truncate('x', 0)", "os.link('a', 'b')",
                      "os.symlink('a', 'b')", "os.rmdir('x')", "os.removedirs('x')", "os.renames('a', 'b')",
                      "os.chmod('x', 0)", "os.remove('x')", "os.replace('a', 'b')", "os.system('x')",
                      "os.open('x', 1)", "os.environ", "_o = os", "getattr(os, 'remove')")
        for extra in os_mutants:
            with self.subTest(os_mutant=extra):
                self.assertNotEqual(os_problems(base + "\n" + extra + "\n"), [])
        for extra in ("from os import remove", "from os.path import join", "import os as _o", "import os.path"):
            with self.subTest(os_mutant=extra):
                self.assertNotEqual(os_problems(base + "\n" + extra + "\n"), [])
        for extra in ("os.lstat('x')", "os.name", "os.path.join('a', 'b')", "os.path.isabs('x')"):
            with self.subTest(os_ok=extra):
                self.assertEqual(os_problems(base + "\n" + extra + "\n"), [])
        ui_mutants = ("ui_config._open_temporary('x')", "ui_config._replace('a', 'b')", "ui_config.os.remove('x')",
                      "ui_config.hashlib.sha256()", "ui_config.json.dumps(1)", "ui_config.os")
        for extra in ui_mutants:
            with self.subTest(ui_config_mutant=extra):
                self.assertNotEqual(ui_config_problems(base + "\n" + extra + "\n"), [])
        for extra in ("ui_config.write_config", "ui_config.ConfigError", "ui_config.DEFAULT_LEVEL"):
            with self.subTest(ui_config_ok=extra):
                self.assertEqual(ui_config_problems(base + "\n" + extra + "\n"), [])
        for extra in ("_x = 'write_config'", "_x = 'ui_config.write_config(a, b, c)'", "_x = ('a', 'x_write_config_y')"):
            with self.subTest(text_mutant=extra):
                self.assertNotEqual(write_config_problems(base + "\n" + extra + "\n"), [])

    def test_other_writes_stay_forbidden_next_to_write_config(self):
        base = source_text()
        for extra in ("\nopen(_p, 'w')\n", "\nopen(_p, 'wb')\n", "\nos.open(_p, 1)\n", "\nPath(_p).write_text('x')\n"):
            with self.subTest(extra=extra):
                self.assertNotEqual(write_problems(base + extra), [])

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


AUDIT_MARK = "AUDIT:"
AUDIT_WRAPPER = '''
import json, os, runpy, sys
script = sys.argv[1]
events = []
live = [True]
WATCH = {"os.remove", "os.rename", "os.rmdir", "os.mkdir", "os.chmod", "os.chown", "os.truncate", "os.link",
         "os.symlink", "os.utime", "subprocess.Popen", "os.system", "os.exec", "os.spawn", "os.startfile",
         "os.posix_spawn", "shutil.rmtree", "shutil.move", "shutil.copyfile", "shutil.copytree", "shutil.chown"}
MASK = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_APPEND | os.O_TRUNC


def hook(event, args):
    if not live[0]:
        return
    if event == "open":
        flags = args[2]
        if isinstance(flags, int) and flags & MASK:
            events.append([event, str(args[0])])
    elif event in WATCH:
        events.append([event] + [str(a) for a in args[:2]])


sys.addaudithook(hook)
sys.argv = [script] + sys.argv[2:]
code = 0
try:
    runpy.run_path(script, run_name="__main__")
except SystemExit as exc:
    code = exc.code
live[0] = False
sys.stderr.write("AUDIT:" + json.dumps(events) + "\\n")
sys.stderr.flush()
sys.exit(code)
'''


class AuditedBehavior(WriteBase):
    """T7: garantia de comportamiento. sl_cli corre en un subproceso (python -I -B) con un sys.addaudithook inyectado
    por un envoltorio que ejecuta el script con runpy; el hook registra apertura para escribir, cambios en disco y
    procesos. En CPython 3.12 os.replace dispara el evento os.rename (mismos argumentos)."""

    def wrapped(self, script, args):
        wrapper = os.path.join(self.tmp, "audit_wrapper.py")
        write(wrapper, AUDIT_WRAPPER)
        env = dict(os.environ)
        env["HOME"] = self.home
        env["USERPROFILE"] = self.home
        proc = subprocess.run([sys.executable, "-I", "-B", wrapper, script] + list(args), cwd=self.other, env=env,
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120)
        err_lines = proc.stderr.decode("utf-8").splitlines()
        marks = [l for l in err_lines if l.startswith(AUDIT_MARK)]
        self.assertEqual(len(marks), 1, err_lines)
        events = json.loads(marks[0][len(AUDIT_MARK):])
        rest = "".join(l + "\n" for l in err_lines if not l.startswith(AUDIT_MARK))
        return proc.returncode, proc.stdout.decode("utf-8"), rest, events

    def audit(self, args):
        return self.wrapped(SCRIPT, ["--target", self.target] + list(args))

    def assert_only_the_config_write(self, events):
        target = os.path.normcase(os.path.abspath(self.target))
        tmp_re = re.compile(r"^\.synclayer-config\.json\.[0-9a-f]+\.tmp$")
        self.assertEqual([e[0] for e in events], ["open", "os.rename"], events)
        opened, renamed = events
        for path in (opened[1], renamed[1], renamed[2]):
            self.assertEqual(os.path.normcase(os.path.dirname(os.path.abspath(path))), target, events)
        self.assertIsNotNone(tmp_re.match(os.path.basename(opened[1])), events)
        self.assertEqual(renamed[1], opened[1])
        self.assertEqual(os.path.basename(renamed[2]), CONFIG)

    def test_write_forms_only_write_the_temporary_and_replace_it(self):
        for form in (["level", "3", "--global"], ["alias", ROLE, "mapa-x"], ["plans", "notas/planes"]):
            with self.subTest(form=form):
                self.reset()
                code, out, err, events = self.audit(form)
                self.assertEqual((code, err), (0, ""))
                self.assertTrue(out.startswith(SCOPE), out)
                self.assert_only_the_config_write(events)
                self.assertEqual(self.listing(), [CONFIG])

    def test_a_change_over_an_existing_file_has_the_same_footprint(self):
        write(self.cfg, '{"level": 2}\n')
        code, _out, err, events = self.audit(["plans", "notas/planes"])
        self.assertEqual((code, err), (0, ""))
        self.assert_only_the_config_write(events)

    def test_read_only_forms_and_no_op_forms_have_no_write_or_process_events(self):
        write(self.cfg, canon({"level": 2, "aliases": {ROLE: "mapa-x"}, "plans_dir": "notas/planes"}).decode("ascii"))
        forms = (["status"], ["level"], ["alias"], ["alias", ROLE], ["plans"], ["dryrun"], ["apply"],
                 ["level", "2", "--global"], ["alias", ROLE, "mapa-x"], ["plans", "notas/planes"],
                 ["alias", OTHER_ROLE, "-"], ["level", "3"], ["level", "--inherit"])
        for form in forms:
            with self.subTest(form=form):
                code, _out, _err, events = self.audit(form)
                self.assertIn(code, (0, 1))
                self.assertEqual(events, [])
        self.reset()
        for form in (["status"], ["level"], ["plans"], ["plans", "-"], ["level", "-", "--global"]):
            with self.subTest(empty=form):
                code, _out, _err, events = self.audit(form)
                self.assertEqual(code, 0)
                self.assertEqual(events, [])
        self.assertEqual(self.listing(), [])

    def test_the_hook_sees_a_real_write(self):
        """Control: el hook no esta ciego (un escritor cualquiera dentro del mismo envoltorio si deja evento)."""
        script = os.path.join(self.tmp, "writer.py")
        write(script, "import os\n"
                      "p = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'x.txt')\n"
                      "open(p, 'w').close()\n"
                      "os.remove(p)\n")
        code, _out, _err, events = self.wrapped(script, [])
        self.assertEqual(code, 0)
        self.assertEqual([e[0] for e in events], ["open", "os.remove"])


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
