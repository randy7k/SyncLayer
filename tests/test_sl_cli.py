"""Pruebas de tools/sl_cli.py, Fase 8 T6 a T8 (lectura, gramatica, escritura, ensayo y aplicar; solo biblioteca
estandar).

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
import types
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
import ui_server as us  # noqa: E402

ROLES, _PATHS = ui_config.read_manifest()
CONFIG = "synclayer-config.json"
POWERSHELL = shutil.which("powershell")
NO_POWERSHELL = "no hay powershell.exe en el PATH: la prueba real de install.ps1 se omite"
SCOPE = "Alcance: global\n"
PENDING = ("Pendiente de aplicar (global): el usuario puede revisarlo con /sl-dryrun --global y aplicarlo con "
           "/sl-apply --global\n")
ROLE = nm.ROLES[0]
OTHER_ROLE = nm.ROLES[1]
TOKEN = "0123456789ab"
BS = chr(92)
MSG_TARGET = "destino invalido: use una ruta absoluta con unidad (no UNC)"
MSG_LOAD = "no se pudo cargar el modulo de configuracion"
SECRET = "SECRETVALUE"


def run(args, cwd=None, script=SCRIPT, home=None, env_extra=None):
    """Corre el script con -I -B, sin shell. Devuelve (codigo, stdout, stderr) como texto UTF-8."""
    env = dict(os.environ)
    env.update(env_extra or {})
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

    LABELS = ("Proyecto:", "Nivel de SyncLayer efectivo aqui:", "Nivel de SyncLayer global configurado:",
              "Nivel de SyncLayer global instalado:", "Nivel de SyncLayer del proyecto configurado:",
              "Nivel de SyncLayer del proyecto instalado:", "Copias del proyecto:", "Alias configurados:",
              "Alias instalados:", "Carpeta de planes configurada:", "Agentes instalados:",
              "Pendiente de aplicar (global):", "Pendiente de aplicar (proyecto):", "Glosario:")

    def lines(self, out):
        return out.splitlines()

    def check_labels(self, out, pending=None):
        """Con PowerShell real la linea Pendiente tiene el valor exacto de cada destino (`pending`); la forma laxa
        (si, no o no se pudo determinar) solo vale sin PowerShell o sin valor esperado."""
        lines = self.lines(out)
        idx = [next(i for i, l in enumerate(lines) if l.startswith(lab)) for lab in self.LABELS]
        self.assertEqual(idx, sorted(idx))
        # T2: la linea final de la Fase 9 desaparece; la ultima es la segunda del glosario
        self.assertTrue(lines[-1].startswith("  agente (lo escribe el instalador"), lines[-1])
        self.assertFalse(any("Fase 9" in l for l in lines))
        found = [l for l in lines if l.startswith("Pendiente de aplicar (global): ")]
        self.assertEqual(len(found), 1)
        if POWERSHELL and pending is not None:
            self.assertEqual(found[0], "Pendiente de aplicar (global): " + pending)
        else:
            self.assertIn(found[0], ("Pendiente de aplicar (global): si", "Pendiente de aplicar (global): no",
                                     "Pendiente de aplicar (global): no se pudo determinar"))
        # sin --cwd no hay proyecto: la linea del proyecto no aplica
        self.assertIn("Pendiente de aplicar (proyecto): no aplica", lines)

    def test_empty_target(self):
        code, out, err = self.cli("status")
        self.assertEqual((code, err), (0, ""))
        self.check_labels(out, "si")   # nada instalado: todo es NUEVO
        self.assertIn("Nivel de SyncLayer global configurado: 5 (por defecto; no hay synclayer-config.json)", out)
        self.assertIn("Nivel de SyncLayer global instalado: desconocido (sin estado valido)", out)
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
        self.check_labels(out, "si")   # nivel 3 configurado frente a un estado y archivos sinteticos
        self.assertIn("Nivel de SyncLayer global configurado: 3 (synclayer-config.json)", out)
        self.assertIn("Nivel de SyncLayer global instalado: 5", out.splitlines())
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
        self.check_labels(out, "si")   # alias y carpeta de planes frente a archivos sinteticos
        self.assertIn("Alias configurados: %s -> zeta-x" % ROLE, out)
        self.assertIn("Alias instalados: %s -> zeta-x" % ROLE, out)
        self.assertIn("Carpeta de planes configurada: notas/planes", out)
        self.assertIn("  %s: agents/zeta-x.md" % ROLE, out)
        self.assertIn("Nivel de SyncLayer global instalado: 4", out.splitlines())

    def test_mixed_levels(self):
        write_state(self.target, 4)
        path = os.path.join(self.target, "synclayer-manifest.json")
        with open(path, "rb") as f:
            data = json.loads(f.read())
        data["files"][0]["level"] = 2
        write(path, json.dumps(data))
        code, out, _err = self.cli("status")
        self.assertEqual(code, 0)
        self.assertIn("Nivel de SyncLayer global instalado: mezclado", out.splitlines())

    def test_schema_1_state_means_level_5(self):
        entries = [{"path": p, "sha256": "0" * 64} for p in _PATHS]
        write(os.path.join(self.target, "synclayer-manifest.json"),
              json.dumps({"schema": 1, "algorithm": "sha256", "eol": "lf", "files": entries}))
        write_agents(self.target)
        code, out, err = self.cli("status")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("Nivel de SyncLayer global instalado: 5", out.splitlines())
        self.assertIn("Alias instalados: ninguno", out)

    def test_oversized_state_is_unknown(self):
        write_state(self.target, 4)
        path = os.path.join(self.target, "synclayer-manifest.json")
        with open(path, "ab") as f:
            f.write(b" " * 70000)
        code, out, err = self.cli("status")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("Nivel de SyncLayer global instalado: desconocido (sin estado valido)", out)

    def test_unreadable_state(self):
        for content in ("not json {", "[]", '{"schema": 99, "files": []}', '{"schema": 2}', ""):
            with self.subTest(content=content):
                write(os.path.join(self.target, "synclayer-manifest.json"), content)
                code, out, err = self.cli("status")
                self.assertEqual((code, err), (0, ""))
                self.check_labels(out, "si")   # un estado ilegible cuenta como ausente: todo es NUEVO o MODIFICADO
                self.assertIn("Nivel de SyncLayer global instalado: desconocido (sin estado valido)", out)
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
                    self.assertIn("Nivel de SyncLayer global instalado: desconocido (sin estado valido)", out)
                    self.assertIn("Alias instalados: desconocido", out)

    def test_invalid_config_is_reported_without_echo(self):
        # Pendiente esperado: el instalador falla (exit 1, sin Resumen) con una configuracion que no entiende; con la
        # clave repetida es mas laxo que la UI (gana la ultima) y el ensayo sale 0 con todo NUEVO.
        undetermined = "no se pudo determinar"
        bodies = (('{"level": 9, "%s": "%s"}' % (SECRET, SECRET), undetermined), ("{" + SECRET, undetermined),
                  ("[1]", undetermined), ("", undetermined), ('{"level": 3, "level": 4}', "si"),
                  ('{"aliases": {"%s": "__type%s"}}' % (ROLE, SECRET), undetermined))
        for body, pending in bodies:
            with self.subTest(body=body):
                write(os.path.join(self.target, "synclayer-config.json"), body)
                code, out, err = self.cli("status")
                self.assertEqual((code, err), (0, ""))
                self.check_labels(out, pending)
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
        self.assertIn("Nivel de SyncLayer global configurado: 2 (synclayer-config.json)\n", out)
        self.assertTrue(out.startswith("Proyecto: no determinado ("), out)   # sin --cwd no hay proyecto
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
        code, out, err = self.cli("level")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("Nivel de SyncLayer global configurado: 5 (por defecto; no hay synclayer-config.json)\n", out)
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

    def test_the_usage_line_never_teaches_confirm_or_inherit(self):
        # H1: el uso que sale por stderr lo lee el modelo; --confirm y --inherit se aceptan pero no se muestran
        for args in (["--target", self.target, "level", "0"], ["--target", self.target, "apply", "--confirm", "0123"],
                     ["--target", self.target, "dryrun", "--confirm", TOKEN], ["--target", self.target, "alias", "--x"],
                     ["--target", self.target, "level", "--inherit", "--global"],
                     ["--target", self.target, "level", "--confirm", TOKEN], ["--target", self.target, "nope"]):
            with self.subTest(args=args):
                code, _out, err = run(args, cwd=self.other, home=self.home)
                self.assertEqual(code, 2)
                self.assertIn("usage:", err)
                self.assertNotIn("--confirm", err)
                self.assertNotIn("--inherit", err)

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


class ReservedGrammarIsRetired(Base):
    """P9 (Fase 9, T3): `level --inherit` ya no es la gramatica reservada de la Fase 9. La constante del rechazo deja de
    existir (con sus citas en el codigo) y la forma sin proyecto resoluble da el motivo fijo del proyecto, sin tocar nada."""

    def test_the_reserved_message_constant_no_longer_exists(self):
        import sl_cli
        self.assertFalse(hasattr(sl_cli, "MSG_PROJECT_PHASE9"))
        text = source_text()
        self.assertNotIn("MSG_PROJECT_PHASE9", text)
        self.assertNotIn("todavia no esta disponible", text)

    def test_inherit_without_a_project_answers_with_the_project_reason_and_touches_nothing(self):
        write(os.path.join(self.target, CONFIG), '{"level": 2}' + chr(10))
        before = tree_hash(self.target), tree_hash(self.other)
        for form in (["level", "--inherit"], ["level", "--inherit", "--confirm", TOKEN]):
            with self.subTest(form=form):
                code, out, err = run(["--target", self.target] + form, cwd=self.other, home=self.home)
                self.assertEqual((code, out), (1, ""))
                self.assertIn("no se indico el directorio de trabajo", err)
                self.assertEqual((tree_hash(self.target), tree_hash(self.other)), before)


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
        self.assertEqual(err, "configuracion no valida: bad_json; no se escribio nada. El usuario arregla el archivo a mano o con la "
                              "UI local\n")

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
        self.assertEqual(err, "el archivo de configuracion cambio desde que se leyo; el usuario vuelve a escribir el comando\n")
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
    """Caso 49, parte que no escribe. Desde T2 de la Fase 9 --cwd SOLO sirve para resolver el proyecto actual."""

    def make_trap(self):
        trap = os.path.join(self.tmp, "trap dir 'q' " + chr(0xE9) + chr(0xF1))
        write(os.path.join(trap, "synclayer-config.json"), '{"level": 1}\n')
        write(os.path.join(trap, ".synclayer", "config.json"), '{"level": 2}\n')
        write(os.path.join(trap, ".claude", "settings.json"), "{}\n")
        return trap

    def test_output_is_identical_with_and_without_cwd(self):
        # Solo las formas que NO son del proyecto: status y level muestran el proyecto, y level N sin --global lo escribe.
        # forma canonica: `level 3 --global` (T7) reescribe el archivo y con otra forma el arbol cambiaria
        write(os.path.join(self.target, "synclayer-config.json"), canon({"level": 3}).decode("ascii"))
        write_state(self.target, 5)
        trap = self.make_trap()
        before = tree_hash(trap)
        target_before = tree_hash(self.target)
        forms = (["alias"], ["plans"], ["dryrun"], ["apply"], ["level", "3", "--global"])

        def same(result):
            # el ensayo muestra la carpeta de respaldo por defecto, que lleva la hora: se compara sin ella
            return tuple(re.sub(r"-backup-[0-9]{8}-[0-9]{6}", "-backup-X", part) if isinstance(part, str) else part
                         for part in result)
        for form in forms:
            with self.subTest(form=form):
                plain = same(run(["--target", self.target] + form, cwd=self.other, home=self.home))
                with_cwd = same(run(["--target", self.target, "--cwd", trap] + form, cwd=self.other, home=self.home))
                self.assertEqual(plain, with_cwd)
                inside = same(run(["--target", self.target, "--cwd", trap] + form, cwd=trap, home=self.home))
                self.assertEqual(plain, inside)
        self.assertEqual(tree_hash(trap), before)
        self.assertEqual(tree_hash(self.target), target_before)

    def test_cwd_value_that_does_not_exist_is_accepted_and_reported_as_undetermined(self):
        code, out, _err = self.cli("--cwd", os.path.join(self.tmp, "nonexistent"), "level")
        self.assertEqual(code, 0)
        self.assertIn("Nivel de SyncLayer global configurado", out)
        self.assertTrue(out.startswith("Proyecto: no determinado ("), out)

    def test_static_cwd_never_reaches_a_call(self):
        self.assertEqual(cwd_problems(source_text()), [])

    def test_cwd_verifier_catches_evasions(self):
        base = source_text()
        mutants = {
            "getattr": "\n_x = getattr(args, 'cwd_' + 'x')\n",
            "getattr-alias": "\n_x = getattr(ns, 'cw' + 'd')\n",
            "listdir": "\n_x = os.listdir(args.cwd)\n",
            "vars": "\n_x = vars(args)\n",
            "dict": "\n_x = args.__dict__\n",
            "argv": "\n_x = sys.argv\n",
            "alias-args": "\n_x = args\n",
            "getcwd": "\n_x = os.getcwd()\n",
            "cwd-kw": "\nrun_job([], cwd=_other)\n",
            "cwd-kw-args": "\nrun_job([], cwd=args.cwd)\n",
            "const": "\n_x = 'cwd_ignored'\n",
            "cwd-to-other-call": "\n_x = _other_function(args.cwd, target)\n",
            "cwd-second-position": "\n_x = _resolve_project(target, args.cwd)\n",
            "cwd-keyword": "\n_x = _resolve_project(target, cwd=args.cwd)\n",
            "cwd-second-position-in-the-warning": "\n_warn_rejected_project(target, args.cwd)\n",
            "cwd-bare-alias": "\n_c = args.cwd\n",
            "args-to-other-function": "\n_x = _other_function(args, target)\n",
            "cwd-to-stat": "\n_x = os.lstat(args.cwd)\n",
            "cwd-attr-other-object": "\n_x = other.cwd\n",
            "read-config-claude-elsewhere": "\ndef _other_function():\n    return ui_config.read_config(claude)\n",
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
            "write-config-cwd": "\nui_config.write_config(args.cwd, {}, 'x')\n",
            "write-config-args": "\nui_config.write_config(target, args, 'x')\n",
            "write-config-vars": "\nui_config.write_config(target, vars(args), 'x')\n",
            "read-config-cwd": "\nui_config.read_config(args.cwd)\n",
        }
        for name, extra in mutants.items():
            with self.subTest(mutant=name):
                self.assertNotEqual(cwd_problems(base + extra), [])
        self.assertEqual(cwd_problems(base + "\nREPO_ROOT = 1\nrun_job([], cwd=REPO_ROOT)\n"), [])
        # sin ninguna llamada a una de las dos funciones de resolucion con args.cwd, el verificador falla
        for name in ("_resolve_project", "_resolve_folder"):
            with self.subTest(removed=name):
                mutant = base.replace(name + "(args.cwd", name + "(None")
                self.assertNotEqual(mutant, base)
                self.assertIn(("no-resolve-call", name, None), cwd_problems(mutant))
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
    """El texto del script con CRLF convertido a LF (con core.autocrlf el arbol de trabajo puede estar en CRLF)."""
    with open(SCRIPT if path is None else path, "rb") as f:
        return f.read().decode("ascii").replace("\r\n", "\n")


def load_variant(old=None, new=None, count=1):
    """Modulo sl_cli cargado desde el texto (con un cambio opcional, el MUTANTE) bajo otro nombre: las pruebas de
    comportamiento se corren contra el mutante y deben fallar."""
    text = source_text()
    if old is not None:
        assert text.count(old) == count, old
        text = text.replace(old, new)
    module = types.ModuleType("sl_cli_variant")
    module.__file__ = SCRIPT
    exec(compile(text, SCRIPT, "exec"), module.__dict__)
    return module


def _dotted(node):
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
          and len(guard.body[0].targets) == 1 and _dotted(guard.body[0].targets[0]) == "sys.tracebacklimit"
          and isinstance(guard.body[0].value, ast.Constant) and type(guard.body[0].value.value) is int
          and guard.body[0].value.value == 0)
    if not ok:
        problems.append("falta el guardia de __main__ con sys.tracebacklimit = 0 tras los imports")
    assigns = [n for n in ast.walk(tree) if isinstance(n, ast.Assign) and any(_dotted(t) == "sys.tracebacklimit"
                                                                                for t in n.targets)]
    if len(assigns) != 1:
        problems.append("debe haber exactamente una asignacion a sys.tracebacklimit")
    return problems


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
    """--cwd llega a dos funciones de resolucion (T2 de la Fase 9 y T1 de la Fase 10): `_resolve_project(args.cwd, target)` y
    `_resolve_folder(args.cwd, target)` (esta ultima, la de `clear`), con `args.cwd` como PRIMER argumento posicional y sin
    palabras clave; hace falta AL MENOS una llamada a cada una (si se quitan las de una, es un problema), y `args.cwd` solo
    puede ser el primer argumento de esas dos o de _warn_rejected_project. El valor solo existe como dest `cwd`, 'args' solo se lee por atributo
    publico (o se pasa a COMMANDS[...]), ningun atributo de args que empiece por '_', ninguna forma de lectura indirecta
    (getattr fuera de _say, vars, argv y orig_argv por cualquier via, listados, el cwd del proceso, read_config con otro
    argumento que 'target' o, solo dentro de _project_config, 'claude') ni 'cwd=' distinto de REPO_ROOT. Ajuste de T7: la escritura (ui_config.write_config) no cambia nada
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
    resolve_calls = {"_resolve_project": 0, "_resolve_folder": 0}
    for node in ast.walk(tree):
        line = getattr(node, "lineno", None)
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docs:
            if "cwd" in node.value.lower():
                if node.value == "cwd":
                    dest_count += 1
                    dest_line = line
                elif node.value != "--cwd":
                    problems.append(("const", node.value, line))
        elif isinstance(node, ast.Attribute):
            if node.attr == "cwd":
                call = parents.get(id(node))
                allowed = (isinstance(node.value, ast.Name) and node.value.id == "args" and isinstance(call, ast.Call)
                           and _dotted(call.func) in ("_resolve_project", "_resolve_folder", "_warn_rejected_project", "_cwd_is_root", "_planner_confirmed", "_planner_status") and not call.keywords and
                           bool(call.args) and call.args[0] is node)
                if allowed:
                    if _dotted(call.func) in resolve_calls:
                        resolve_calls[_dotted(call.func)] += 1
                else:
                    problems.append(("attr", node.attr, line))
            elif "cwd" in node.attr.lower() or node.attr in ("__dict__", "argv", "orig_argv", "curdir"):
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
                if isinstance(parent, ast.Call) and _dotted(parent.func) in ("_level_project", "_level_show", "_level_inherit", "_run_scope") and \
                        node in parent.args and not parent.keywords:
                    ok = True
                if not ok:
                    problems.append(("bare-args", None, line))
        elif isinstance(node, ast.Call):
            dotted = _dotted(node.func)
            if dotted == "os.scandir":
                first = node.args[0] if node.args else None
                where = _enclosing_function(node, parents)
                if not (where in ("_agent_files", "_guard_folder", "_guard_names") and len(node.args) == 1 and not node.keywords and
                        isinstance(first, ast.Name) and first.id == ("hooks_dir" if where == "_guard_folder" else "folder")):
                    problems.append(("call", dotted, line))
            elif dotted in ("os.listdir", "os.walk", "os.chdir", "os.getcwd", "os.getcwdb"):
                problems.append(("call", dotted, line))
            if dotted in ("ui_config.read_config", "read_config"):
                first = node.args[0] if node.args else None
                ok_name = isinstance(first, ast.Name) and (
                    first.id == "target" or (first.id == "claude" and
                                             _enclosing_function(node, parents) == "_project_config"))
                if not (len(node.args) == 1 and not node.keywords and ok_name):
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
    for name, count in resolve_calls.items():
        if count < 1:
            problems.append(("no-resolve-call", name, None))
    return problems


WRITE_ATTRS = ("write_text", "write_bytes", "touch", "mkdir", "unlink", "rmdir", "symlink_to", "hardlink_to")


def write_problems(text):
    """Ninguna llamada abre para escribir ni cambia el disco (AST: comillas simples o dobles, mode= por nombre,
    Path.open, pathlib.write_*). Ajuste de T7: una escritura permitida es ui_config.write_config, que ESTE
    verificador no ve (no es open, ni os.open, ni un metodo de pathlib: no abre nada por su cuenta); de ella se
    ocupa write_config_problems, que fija una sola llamada con tres argumentos y sin replace_invalid. La otra, de la
    Fase 13A (T3), es sl_product.write_area_file, que tampoco ve: la fija product_problems de tests/test_sl_prd.py. Todo lo demas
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
        if isinstance(func, ast.Attribute) and func.attr in WRITE_ATTRS and dotted not in ("os.mkdir", "os.unlink"):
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


def mkdir_problems(text):
    """T2 de la Fase 9: UNICA llamada a os.mkdir del modulo, dentro de `_make_project_dir`, con un solo argumento
    posicional (`path`) y sin palabras clave (sin `mode`, `dir_fd`): crea una carpeta, no varias (nada de makedirs, que
    os_problems prohibe). Cada problema es (clase, detalle, linea)."""
    problems = []
    tree = ast.parse(text)
    parents = {}
    for node in ast.walk(tree):
        for child in ast.iter_child_nodes(node):
            parents[id(child)] = node
    calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and _dotted(n.func) == "os.mkdir"]
    if len(calls) != 1:
        problems.append(("mkdir-count", len(calls), calls[1].lineno if len(calls) > 1 else None))
    for call in calls:
        if _enclosing_function(call, parents) != "_make_project_dir":
            problems.append(("mkdir-where", None, call.lineno))
        if len(call.args) != 1 or call.keywords or not (isinstance(call.args[0], ast.Name) and
                                                         call.args[0].id == "path"):
            problems.append(("mkdir-args", None, call.lineno))
    return problems


def unlink_problems(text):
    """Fase 9, T3 (P15): UNICA llamada a os.unlink del modulo, dentro de `_delete_owned`, con un argumento posicional (`path`) y
    sin palabras clave; `_delete_owned` solo la llaman `_inherit_run` y `_clear_run` (Fase 10), `_inherit_run` solo
    `_level_inherit` y `_clear_run` solo `cmd_clear`. Toda llamada a `_inspect_owned`, `_delete_owned` o `_read_owned` pasa como area (segundo
    argumento) una de las dos constantes cerradas PROJECT_DIR o HANDOFF_DIR, nunca una expresion. Ni os.remove, os.rmdir,
    os.removedirs ni shutil (os_problems y el texto lo vigilan). Cada problema es (clase, detalle, linea)."""
    problems = []
    tree = ast.parse(text)
    parents = {}
    for node in ast.walk(tree):
        for child in ast.iter_child_nodes(node):
            parents[id(child)] = node
    calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and _dotted(n.func) == "os.unlink"]
    if len(calls) != 1:
        problems.append(("unlink-count", len(calls), calls[1].lineno if len(calls) > 1 else None))
    for call in calls:
        if _enclosing_function(call, parents) != "_delete_owned":
            problems.append(("unlink-where", None, call.lineno))
        if len(call.args) != 1 or call.keywords or not (isinstance(call.args[0], ast.Name) and
                                                         call.args[0].id == "path"):
            problems.append(("unlink-args", None, call.lineno))
    for call in ast.walk(tree):
        if isinstance(call, ast.Call) and _dotted(call.func) in ("_inspect_owned", "_delete_owned", "_read_owned"):
            area = call.args[1] if len(call.args) > 1 else None
            # las unicas excepciones: _delete_owned reenvia su propio parametro `area` a _inspect_owned y _inspect_owned a
            # _read_owned (Fase 11, T5; ya validado por sus llamadores)
            forwarded = (isinstance(area, ast.Name) and area.id == "area" and
                         ((_enclosing_function(call, parents) == "_delete_owned" and
                           _dotted(call.func) == "_inspect_owned") or
                          (_enclosing_function(call, parents) == "_inspect_owned" and
                           _dotted(call.func) == "_read_owned")))
            if not (forwarded or (isinstance(area, ast.Name) and area.id in ("PROJECT_DIR", "HANDOFF_DIR"))):
                problems.append(("owned-area", _dotted(call.func), call.lineno))
    for name, allowed in (("_delete_owned", ("_inherit_run", "_clear_run")), ("_inherit_run", ("_level_inherit",)),
                          ("_clear_run", ("cmd_clear",))):
        for node in ast.walk(tree):
            mentioned = (isinstance(node, ast.Name) and node.id == name) or \
                        (isinstance(node, ast.Attribute) and node.attr == name)
            if mentioned and _enclosing_function(node, parents) not in allowed + (name,):
                problems.append(("unlink-caller", name, node.lineno))
    return problems


def scandir_problems(text):
    """Fase 9, T2 (M-B): llamadas a os.scandir, una dentro de `_agent_files` con un argumento posicional (`folder`) y, desde la Fase 13B,
    otra dentro de `_guard_folder` (`hooks_dir`, la carpeta de hooks de la guarda de .git), las tres sin palabras clave (la tercera, `_guard_names`, lista nombres de .git y .git/info). Solo listan nombres: el modulo no abre nada para escribir
    (write_problems lo sigue vigilando).
    Cada problema es (clase, detalle, linea)."""
    problems = []
    tree = ast.parse(text)
    parents = {}
    for node in ast.walk(tree):
        for child in ast.iter_child_nodes(node):
            parents[id(child)] = node
    calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and _dotted(n.func) == "os.scandir"]
    allowed = {"_agent_files": "folder", "_guard_folder": "hooks_dir", "_guard_names": "folder"}
    if len(calls) != len(allowed):
        problems.append(("scandir-count", len(calls), calls[len(allowed)].lineno if len(calls) > len(allowed) else None))
    seen = []
    for call in calls:
        where = _enclosing_function(call, parents)
        seen.append(where)
        if where not in allowed:
            problems.append(("scandir-where", None, call.lineno))
        if where not in allowed or len(call.args) != 1 or call.keywords or not (
                isinstance(call.args[0], ast.Name) and call.args[0].id == allowed[where]):
            problems.append(("scandir-args", None, call.lineno))
    if sorted(w for w in seen if w in allowed) != sorted(allowed):
        problems.append(("scandir-each", None, None))
    return problems


GUARD_READERS = {"GIT_MARKER": {"_resolve_project", "_warn_rejected_project", "_git_guard"}, "GUARD_LINE": {"_release_guard"}}
# quien puede llamar a cada funcion de la guarda (una funcion se puede llamar a si misma)
GUARD_CALLERS = {"_release_guard": {"cmd_release"}, "_git_guard": {"_release_guard"}, "_guard_folder": {"_git_guard"}, "_guard_names": {"_git_guard"},
                 "_guard_file": {"_guard_folder", "_git_guard"}, "_guard_bytes": {"_guard_file", "_git_guard"},
                 "_hooks_path_folder": {"_git_guard"}}
# las UNICAS cadenas (nombres de archivo y palabras) que las funciones de la guarda pueden contener: leer otra ruta es un cambio de la lista
GUARD_CONSTANTS = {"absent", "ok", "nonregular", "", ".", "..", "/", "=", "hookspath", "latin-1", ".config", ".gitconfig", "HEAD", "attributes",
                   "config", "config.worktree", "exclude", "git", "hooks", "info", "modules", "release-guard", "~", b"hookspath",
                   b"worktreeconfig", "commondir", "ignore", "dir", "file", "link", "other", "branches", "remotes"}
GUARD_FUNCTIONS = ("_git_guard", "_guard_bytes", "_guard_file", "_guard_folder", "_guard_names", "_hooks_path_folder")
# `..` y `~` solo donde hacen falta: el rechazo de segmentos de hooksPath y el expanduser del HOME
GUARD_DOTS = {"..": {"_hooks_path_folder"}, "~": {"_git_guard"}}


def git_guard_problems(text):
    """Fase 13B (excepcion acotada a 'sl_cli no lee .git'): el nombre `.git` (GIT_MARKER) solo se usa en las dos funciones que miran si
    existe (solo lstat) y en `_git_guard`, que es la unica que lee dentro de `.git`; GUARD_LINE solo en `_release_guard`; `_git_guard` solo la
    llama `_release_guard`, y `_release_guard` solo `cmd_release`. (Un literal `.git` suelto lo ve la prueba de las constantes de git.) Defensa en
    profundidad (se esquiva); la garantia es la prueba de comportamiento con el hook de eventos. Cada problema es (clase, detalle, linea)."""
    problems = []
    tree = ast.parse(text)
    parents = {}
    for node in ast.walk(tree):
        for child in ast.iter_child_nodes(node):
            parents[id(child)] = node
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load) and node.id in GUARD_READERS:
            where = _enclosing_function(node, parents)
            if where not in GUARD_READERS[node.id]:
                problems.append(("guard-name-where", node.id, node.lineno))
        if isinstance(node, ast.Name) and node.id in GUARD_CALLERS:
            where = _enclosing_function(node, parents)
            if where != node.id and where not in GUARD_CALLERS[node.id]:
                problems.append(("guard-caller", node.id, node.lineno))
    for fn in tree.body:
        if isinstance(fn, ast.FunctionDef) and fn.name in GUARD_FUNCTIONS:
            doc = ast.get_docstring(fn, clean=False)
            for node in ast.walk(fn):
                if isinstance(node, ast.Constant) and isinstance(node.value, (str, bytes)) and node.value != doc \
                        and node.value not in GUARD_CONSTANTS:
                    problems.append(("guard-constant", fn.name, node.lineno))
                if isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value in GUARD_DOTS \
                        and fn.name not in GUARD_DOTS[node.value]:
                    problems.append(("guard-dots", fn.name, node.lineno))
    if sorted(f.name for f in tree.body if isinstance(f, ast.FunctionDef) and f.name in GUARD_FUNCTIONS) != sorted(GUARD_FUNCTIONS):
        problems.append(("guard-functions", None, None))
    return problems


def write_config_problems(text):
    """T7: la UNICA escritura de configuracion de sl_cli es ui_config.write_config(target, data, etag) (la otra, la del producto, la
    fija product_problems de tests/test_sl_prd.py) y replace_invalid nunca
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
OS_ALLOWED = ("lstat", "name", "path", "environ", "mkdir", "scandir", "unlink")
OS_PATH_ALLOWED = ("join", "dirname", "abspath", "isabs", "normcase", "basename", "samefile", "expanduser")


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


def _is_env_loop_name(arg, parents):
    """El argumento de os.environ.get es el nombre de un bucle `for name in ENV_EXTRA_NAMES` que lo contiene, o (tarjeta c05, T3) de un
    bucle `for name in BOARD_ENV_NAMES` DENTRO de `_board_credentials` (la unica funcion que lee las dos variables de Trello)."""
    if not isinstance(arg, ast.Name):
        return False
    node = parents.get(id(arg))
    while node is not None:
        if isinstance(node, ast.For) and isinstance(node.target, ast.Name) and node.target.id == arg.id and \
                isinstance(node.iter, ast.Name):
            if node.iter.id == "ENV_EXTRA_NAMES":
                return True
            if node.iter.id == "BOARD_ENV_NAMES" and _enclosing_function(node, parents) == "_board_credentials":
                return True
        node = parents.get(id(node))
    return False


def os_problems(text):
    """T7: LISTA BLANCA de lo que sl_cli usa de os: os.lstat, os.name, os.path.* y (T8, solo lectura de las dos variables
    de los avisos del instalador) os.environ.get(...): nada de os.environ[...], copy, update, pop, setdefault ni
    `os.environ` suelto. Todo lo demas (os.popen, os.spawn*,
    os.exec*, os.startfile, os.posix_spawn, os.write, os.truncate, os.link, os.symlink, os.rmdir, os.removedirs,
    os.renames, os.chmod...) esta prohibido; tambien `os` sin atributo (una copia o un getattr), `from os import` y
    `import os as x`. Cada problema es (clase, detalle, linea)."""
    problems = []
    tree = ast.parse(text)
    parents = {}
    for node in ast.walk(tree):
        for child in ast.iter_child_nodes(node):
            parents[id(child)] = node
    attr_values = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "os":
            attr_values.add(id(node.value))
            if node.attr not in OS_ALLOWED:
                problems.append(("os-attr", node.attr, node.lineno))
            elif node.attr == "environ":
                get = parents.get(id(node))
                call = parents.get(id(get))
                if not (isinstance(get, ast.Attribute) and get.attr == "get" and isinstance(call, ast.Call) and
                        call.func is get and len(call.args) == 1 and not call.keywords):
                    problems.append(("os-environ", None, node.lineno))
                elif not _is_env_loop_name(call.args[0], parents):
                    problems.append(("os-environ-arg", None, node.lineno))
            elif node.attr == "path":
                # Cadena con raiz os.path: solo os.path.<funcion de OS_PATH_ALLOWED>(...), llamada y sin mas atributos
                # (os.path.os es el modulo os entero: os.path.os.spawnv, os.path.os.remove, os.path.os.environ[...]).
                sub = parents.get(id(node))
                call = parents.get(id(sub))
                if not (isinstance(sub, ast.Attribute) and sub.value is node and sub.attr in OS_PATH_ALLOWED and
                        isinstance(call, ast.Call) and call.func is sub):
                    problems.append(("os-path-chain", getattr(sub, "attr", None), node.lineno))
            else:
                # os.lstat(...) llamado y os.name suelto: sin cadena de atributos detras (os.name.x, os.lstat.x).
                sub = parents.get(id(node))
                if isinstance(sub, ast.Attribute) and sub.value is node:
                    problems.append(("os-chain", sub.attr, node.lineno))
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


# Tarjeta c05, T3: la red solo llega a sl_cli por sl_trello, importado DENTRO de estas dos funciones (nunca al cargar el modulo) y solo con
# los nombres de la interfaz que fijo c04 (Client, read_credentials, TrelloError, preview_step, sync_step, describe_write, WriteInfo, probe_card).
BOARD_NET_FUNCTIONS = ("_board_credentials", "_board_engine")
SL_TRELLO_ALLOWED = ("Client", "read_credentials", "TrelloError", "preview_step", "sync_step", "describe_write", "WriteInfo", "probe_card",
                      "list_info", "list_boards", "board_lists")


def board_net_problems(text):
    """`import sl_trello` solo dentro de `_board_credentials` y `_board_engine` (nada a nivel de modulo ni en otra funcion, ni `as`, ni
    `from sl_trello import`); cada uso `sl_trello.<atributo>` esta dentro de esas dos funciones y el atributo es de SL_TRELLO_ALLOWED;
    `sl_trello` nunca va suelto (alias); y hace falta al menos una importacion dentro de `_board_credentials`. Defensa en profundidad
    (se esquiva con importacion dinamica, que import_problems prohibe); la garantia es la prueba de comportamiento (sys.modules y hook de
    eventos). Cada problema es (clase, detalle, linea)."""
    problems = []
    tree = ast.parse(text)
    parents = {}
    for node in ast.walk(tree):
        for child in ast.iter_child_nodes(node):
            parents[id(child)] = node
    imported_in = set()
    for node in ast.walk(tree):
        line = getattr(node, "lineno", None)
        if isinstance(node, ast.Import):
            for a in node.names:
                if a.name.split(".")[0] == "sl_trello":
                    where = _enclosing_function(node, parents)
                    if a.asname or a.name != "sl_trello":
                        problems.append(("import-alias", a.name, line))
                    elif where not in BOARD_NET_FUNCTIONS:
                        problems.append(("import-where", where, line))
                    else:
                        imported_in.add(where)
        elif isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[0] == "sl_trello":
            problems.append(("import-from", node.module, line))
        elif isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "sl_trello":
            if node.attr not in SL_TRELLO_ALLOWED:
                problems.append(("attr", node.attr, line))
            if _enclosing_function(node, parents) not in BOARD_NET_FUNCTIONS:
                problems.append(("use-where", node.attr, line))
        elif isinstance(node, ast.Name) and node.id == "sl_trello":
            parent = parents.get(id(node))
            if not (isinstance(parent, ast.Attribute) and parent.value is node):
                problems.append(("bare", None, line))
        elif isinstance(node, ast.Name) and node.id == "_BOARD_TRANSPORT":
            # T4: el punto de inyeccion de las pruebas lo LEE solo `_board_engine`; fuera, solo la asignacion de modulo (a None)
            where = _enclosing_function(node, parents)
            if isinstance(node.ctx, ast.Load) and where != "_board_engine":
                problems.append(("transport-read", where, line))
            if isinstance(node.ctx, ast.Store) and (where is not None or not isinstance(parents.get(id(node)), ast.Assign)
                                                    or not isinstance(parents[id(node)].value, ast.Constant)
                                                    or parents[id(node)].value.value is not None):
                problems.append(("transport-store", where, line))
    for name in BOARD_NET_FUNCTIONS:
        if name not in imported_in:
            problems.append(("no-import", name, None))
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
        self.assertEqual(process_problems(text), [])
        self.assertEqual(mkdir_problems(text), [])
        self.assertEqual(scandir_problems(text), [])
        self.assertEqual(unlink_problems(text), [])
        self.assertEqual(ctypes_problems(text), [])
        self.assertEqual(len(re.findall(r"\bos\.unlink\(", text)), 1)
        for forbidden in (r"\bos\.open\b", r"\bos\.replace\b", r"\bos\.remove\b", r"\bos\.rmdir\b",
                          r"\bos\.removedirs\b", r"\brmtree\b", r"\bos\.makedirs\b", r"\bos\.rename\b", r"\bos\.system\b", r"\bsubprocess\b", r"\bshutil\b",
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
                      "os.open('x', 1)", "os.environ", "_o = os", "getattr(os, 'remove')", "os.environ['X']",
                      "os.environ.copy()", "os.environ.update({})", "os.environ.pop('X')",
                      "os.environ.setdefault('X', 'y')", "os.environ.get", "os.environ.get('X', 'y')",
                      "_e = os.environ.get", "os.getenv('X')", "os.putenv('X', 'y')",
                      # N6: cadenas con raiz os.path (os.path.os es el modulo os), nombres de proceso y el argumento de get
                      "os.path.os.spawnv(0, 'x', [])", "os.path.os.remove('x')", "os.path.os.environ['X']",
                      "os.path.os", "_p = os.path", "os.path.walk('x')", "os.path.join.__globals__",
                      "os.name.upper()", "os.lstat.__call__('x')", "os.environ.get('X')",
                      "os.environ.get(ENV_EXTRA_NAMES[0])",
                      "for n in ('A',):\n    os.environ.get(n)",
                      "for name in OTHER_NAMES:\n    os.environ.get(name)",
                      "for name in ENV_EXTRA_NAMES:\n    pass\nos.environ.get(name)",
                      # c05: el bucle de BOARD_ENV_NAMES solo vale dentro de _board_credentials
                      "for name in BOARD_ENV_NAMES:\n    os.environ.get(name)",
                      "def _other():\n    for name in BOARD_ENV_NAMES:\n        os.environ.get(name)",
                      "def _board_credentials_x():\n    for name in BOARD_ENV_NAMES:\n        os.environ.get(name)")
        for extra in os_mutants:
            with self.subTest(os_mutant=extra):
                self.assertNotEqual(os_problems(base + "\n" + extra + "\n"), [])
        for extra in ("from os import remove", "from os.path import join", "import os as _o", "import os.path"):
            with self.subTest(os_mutant=extra):
                self.assertNotEqual(os_problems(base + "\n" + extra + "\n"), [])
        for extra in ("os.lstat('x')", "os.name", "os.path.join('a', 'b')", "os.path.isabs('x')",
                      "os.path.normcase('x')", "os.path.basename('x')",
                      "for name in ENV_EXTRA_NAMES:\n    os.environ.get(name)",
                      "def _board_credentials():\n    for name in BOARD_ENV_NAMES:\n        os.environ.get(name)"):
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

    def test_scandir_verifier_catches_mutants(self):
        base = source_text()
        self.assertEqual(scandir_problems(base), [])
        self.assertEqual(cwd_problems(base), [])
        mutants = {
            "second-call": base + "\nos.scandir(folder)\n",
            "elsewhere": base + "\ndef _other(folder):\n    return os.scandir(folder)\n",
            "other-argument": base.replace("os.scandir(folder)", "os.scandir(_p)"),
            "keyword": base.replace("os.scandir(folder)", "os.scandir(path=folder)"),
            "none": base.replace("os.scandir(folder)", "iter(())"),
            "dot": base + "\nos.scandir('.')\n",
            "guard-other-argument": base.replace("os.scandir(hooks_dir)", "os.scandir(gdir)"),
            "guard-keyword": base.replace("os.scandir(hooks_dir)", "os.scandir(path=hooks_dir)"),
            "guard-none": base.replace("os.scandir(hooks_dir)", "iter(())"),
            "guard-elsewhere": base + "\ndef _other(hooks_dir):\n    return os.scandir(hooks_dir)\n",
            "guard-moved": base.replace("def _guard_folder(", "def _guard_other(").replace("_guard_folder(", "_guard_other("),
            "names-moved": base.replace("def _guard_names(", "def _guard_other(").replace("_guard_names(", "_guard_other("),
            "names-elsewhere": base + "\ndef _other2(folder):\n    return os.scandir(folder)\n",
        }
        for name, body in mutants.items():
            with self.subTest(mutant=name):
                self.assertNotEqual(scandir_problems(body), [])
        for name in ("guard-other-argument", "guard-keyword", "guard-elsewhere", "guard-moved", "names-moved"):
            with self.subTest(cwd=name):
                self.assertNotEqual(cwd_problems(mutants[name]), [])
        self.assertNotEqual(cwd_problems(mutants["dot"]), [])
        self.assertNotEqual(cwd_problems(mutants["elsewhere"]), [])
        self.assertNotEqual(write_problems(base + "\nopen(_p, 'w')\n"), [])

    def test_unlink_verifier_catches_mutants(self):
        base = source_text()
        self.assertEqual(unlink_problems(base), [])
        self.assertEqual(write_problems(base), [])
        self.assertEqual(os_problems(base), [])
        mutants = {
            "second-call": base + "\nos.unlink(_p)\n",
            "second-call-in-other-function": base + "\ndef _other(path):\n    os.unlink(path)\n",
            "other-argument": base.replace("os.unlink(path)", "os.unlink(_p)"),
            "keyword": base.replace("os.unlink(path)", "os.unlink(path=path)"),
            "none": base.replace("os.unlink(path)", "pass"),
            "moved": base.replace("def _delete_owned(", "def _delete_other(").replace(
                "_delete_owned(root, PROJECT_DIR, rel, expected)", "_delete_other(root, PROJECT_DIR, rel, expected)"),
            "area-from-the-folder-name": base.replace("_delete_owned(folder, HANDOFF_DIR,", "_delete_owned(folder, os.path.basename(folder),"),
            "area-as-a-literal": base.replace("_inspect_owned(folder, HANDOFF_DIR,", "_inspect_owned(folder, '.synclayer',"),
            "read-owned-area-as-a-literal": base.replace("_read_owned(folder, HANDOFF_DIR,", "_read_owned(folder, '.synclayer',"),
            "read-owned-area-computed": base.replace("_read_owned(folder, HANDOFF_DIR,",
                                                      "_read_owned(folder, os.path.basename(folder),"),
            "read-owned-forward-computed": base.replace("= _read_owned(root, area, rel)",
                                                         "= _read_owned(root, os.path.basename(root), rel)"),
            "inspect-without-area": base + "\ndef _sneaky(root):\n    return _inspect_owned(root)\n",
            "new-caller-of-the-delete": base + "\ndef _sneaky(claude):\n    return _delete_owned(claude, PROJECT_DIR, 'x', 'y')\n",
            "new-caller-of-the-run": base + "\ndef _sneaky(root, plan):\n    return _inherit_run(root, plan)\n",
            "new-caller-of-the-clear-run": base + "\ndef _sneaky(folder, digest):\n    return _clear_run(folder, digest)\n",
        }
        for name, body in mutants.items():
            with self.subTest(mutant=name):
                self.assertNotEqual(unlink_problems(body), [])
        for extra in ("os.remove('x')", "os.rmdir('x')", "os.removedirs('x')"):
            with self.subTest(extra=extra):
                self.assertNotEqual(os_problems(base + "\n" + extra + "\n"), [])

    def test_mkdir_verifier_catches_mutants(self):
        base = source_text()
        self.assertEqual(mkdir_problems(base), [])
        self.assertEqual(write_problems(base), [])
        mutants = {
            "second-call": "\nos.mkdir(_p)\n",
            "second-call-in-function": "\ndef _other():\n    os.mkdir(path)\n",
            "mode": base.replace("os.mkdir(path)", "os.mkdir(path, 0o777)"),
            "keyword": base.replace("os.mkdir(path)", "os.mkdir(path, mode=0o777)"),
            "other-name": base.replace("os.mkdir(path)", "os.mkdir(_p)"),
            "moved": base.replace("def _make_project_dir(", "def _make_other_dir(")
                         .replace("not _make_project_dir(claude)", "not _make_other_dir(claude)"),
            "none": base.replace("os.mkdir(path)", "pass"),
        }
        for name, body in mutants.items():
            with self.subTest(mutant=name):
                text = body if len(body) > len(base) // 2 else base + body
                self.assertNotEqual(mkdir_problems(text), [])
        self.assertNotEqual(os_problems(base + "\nos.makedirs('x')\n"), [])

    def test_the_project_never_comes_from_git_or_from_the_process(self):
        text = source_text()
        # sin llamar a git: ningun proceso salvo las dos funciones del instalador, y la constante .git solo se usa para
        # mirar si existe (os.lstat de os.path.join(<carpeta>, GIT_MARKER))
        self.assertEqual(process_problems(text), [])
        tree = ast.parse(text)
        git_consts = [n for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)
                      and "git" in n.value.lower() and n.value != "--cwd"]
        docs = _docstring_ids(tree)
        git_consts = [n for n in git_consts if id(n) not in docs]
        # las lineas de aviso de versionado de `status` (S2, texto atado a install.ps1) hablan de git pero no lo ejecutan
        # solo se eximen los nodos Constant DENTRO de la asignacion de STATUS_VERSION_LINES (por id de nodo): las lineas 0 y 4
        exempt = set()
        for n in ast.walk(tree):
            if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "STATUS_VERSION_LINES"
                                                 for t in n.targets):
                exempt.update(id(c) for c in ast.walk(n) if isinstance(c, ast.Constant))
        # Fase 12, T4 (D50): GITIGNORE_LINE y GITIGNORE_NAME (el nombre del archivo que solo se lee) hablan de git pero no lo ejecutan
        gi_exempt = set()
        for n in ast.walk(tree):
            if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id in ("GITIGNORE_LINE", "GITIGNORE_NAME", "GUARD_LINE")
                                                 for t in n.targets):
                gi_exempt.update(id(c) for c in ast.walk(n) if isinstance(c, ast.Constant))
        self.assertEqual(len([n for n in git_consts if id(n) in gi_exempt]), 3)   # GITIGNORE_LINE, GITIGNORE_NAME y (Fase 13B) GUARD_LINE
        # ... y solo se USAN dentro de _gitignore_state y cmd_clear
        users = {}
        for fn in ast.walk(tree):
            if isinstance(fn, ast.FunctionDef):
                for n in ast.walk(fn):
                    if isinstance(n, ast.Name) and n.id in ("GITIGNORE_LINE", "GITIGNORE_NAME", "GUARD_LINE") and isinstance(n.ctx, ast.Load):
                        users.setdefault(n.id, set()).add(fn.name)
        # Fase 13B, T3: `release notes` imprime la misma linea del estado del .gitignore (solo texto, no ejecuta nada); c20: `sprint dashboard` tambien
        self.assertEqual({k: v for k, v in users.items() if k != "GUARD_LINE"},
                         {"GITIGNORE_LINE": {"cmd_clear", "_release_notes", "_sprint_dashboard"}, "GITIGNORE_NAME": {"_gitignore_state"}})
        git_consts = [n for n in git_consts if id(n) not in gi_exempt]
        # Fase 13B: las cadenas de las funciones de la guarda de .git (nombres de archivo de git) las fija GUARD_CONSTANTS en git_guard_problems
        guard_ids = set()
        for fn in tree.body:
            if isinstance(fn, ast.FunctionDef) and fn.name in GUARD_FUNCTIONS:
                guard_ids.update(id(c) for c in ast.walk(fn) if isinstance(c, ast.Constant))
        git_consts = [n for n in git_consts if id(n) not in guard_ids]
        exempted = [n for n in git_consts if id(n) in exempt]
        self.assertEqual(len(exempted), 2, [n.value for n in exempted])
        git_consts = [n for n in git_consts if id(n) not in exempt]
        self.assertEqual([n.value for n in git_consts], [".git"])
        uses = [n for n in ast.walk(tree) if isinstance(n, ast.Name) and n.id == "GIT_MARKER"
                and isinstance(n.ctx, ast.Load)]
        # tres usos: _resolve_project y el aviso de _warn_rejected_project (la misma candidata, solo lstat) y, desde la Fase 13B, _git_guard
        self.assertEqual(len(uses), 3)
        self.assertEqual(git_guard_problems(text), [])
        self.assertEqual(users.get("GUARD_LINE"), {"_release_guard"})
        self.assertNotIn("getcwd", text)

    def test_the_git_guard_exception_is_limited_to_its_function(self):
        """Fase 13B: fuera de `_git_guard` leer dentro de `.git` sigue prohibido (mutantes ejecutados sobre el verificador)."""
        base = source_text()
        self.assertEqual(git_guard_problems(base), [])
        mutants = {
            "read-config-elsewhere": base + "\ndef _sneaky(root):\n    return open(os.path.join(root, GIT_MARKER, 'config'), 'rb')\n",
            "marker-in-another-reader": base.replace("def _release_notes(root):", "def _release_notes(root):\n    _x = os.path.join(root, GIT_MARKER)", 1),
            "reads-packed-refs": base.replace("os.path.join(gdir, \"HEAD\")", "os.path.join(gdir, \"packed-refs\")", 1),
            "reads-a-dotfile-of-the-user": base.replace("os.path.join(home, \".gitconfig\")", "os.path.join(home, \".ssh\")", 1),
            "reads-the-xdg-variable": base.replace("os.path.join(home, \".config\", \"git\", \"config\")", "os.path.join(home, \".config\", \"git\", \"credentials\")", 1),
            "helper-from-elsewhere": base.replace("def _release_notes(root):", "def _release_notes(root):\n    _x = _guard_file(root)", 1),
            "folder-from-elsewhere": base.replace("def _release_notes(root):", "def _release_notes(root):\n    _x = _guard_folder(root)", 1),
            "hookspath-from-elsewhere": base.replace("def _release_notes(root):", "def _release_notes(root):\n    _x = _hooks_path_folder(root, b'')", 1),
            "guard-from-status": base.replace("def _release_status(root, info):", "def _release_status(root, info):\n    _g = _git_guard(root)", 1),
            "line-elsewhere": base.replace("def _release_notes(root):", "def _release_notes(root):\n    _l = GUARD_LINE", 1),
            "names-from-elsewhere": base.replace("def _release_notes(root):", "def _release_notes(root):\n    _x = _guard_names(root)", 1),
            "dots-outside-hookspath": base.replace("def _guard_names(folder, volatile=True):", "def _guard_names(folder, volatile=True):\n    _d = '..'", 1),
            "tilde-outside-git-guard": base.replace("def _guard_names(folder, volatile=True):", "def _guard_names(folder, volatile=True):\n    _d = '~'", 1),
            "reads-another-global-file": base.replace("os.path.join(home, \".config\", \"git\", \"ignore\")", "os.path.join(home, \".config\", \"git\", \"hosts\")", 1),
            "release-guard-from-notes": base.replace("def _release_notes(root):", "def _release_notes(root):\n    _r = _release_guard(root)", 1),
        }
        for name, body in mutants.items():
            with self.subTest(mutant=name):
                self.assertNotEqual(body, base)
                self.assertNotEqual(git_guard_problems(body), [])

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


UI_JOBS_ALLOWED = ("run_job", "build_dryrun_argv", "DRYRUN_TIMEOUT", "MAX_STREAM_BYTES", "JobError", "JobArgError")
UI_SERVER_ALLOWED = ("resolve_powershell", "job_env")
RUN_FUNCTIONS = {"_run_ensayo": ("ui_jobs.build_dryrun_argv", "build_apply_argv"),
                 "_run_install": ("build_apply_argv", "ui_jobs.build_dryrun_argv")}
# Fase 11, T7: ctypes sale de esta lista y lo vigila ctypes_problems (lista cerrada de funciones).
PROCESS_IMPORTS = ("subprocess", "multiprocessing", "pty", "asyncio", "shlex", "signal", "socket")
CTYPES_ALLOWED_ATTRS = ("WinDLL", "c_void_p", "c_wchar_p", "c_uint32", "c_int", "sizeof")
CTYPES_FUNCTIONS = ("_kernel32", "_pin_folders", "_unpin")
KERNEL32_ALLOWED = ("CreateFileW", "CloseHandle")


def ctypes_problems(text):
    """Fase 11, T7 (R26): `import ctypes` exactamente una vez y plano; ningun `from ctypes`, `ctypes.wintypes` ni alias; de
    `ctypes` solo los atributos de CTYPES_ALLOWED_ATTRS, y el nombre `ctypes` solo dentro de CTYPES_FUNCTIONS (nunca suelto);
    `ctypes.WinDLL` solo con "kernel32" (un argumento posicional y use_last_error); dentro de esas funciones los atributos
    con mayuscula inicial (funciones de la biblioteca) son solo los de KERNEL32_ALLOWED. Defensa en profundidad (se esquiva
    con getattr, que otros verificadores no prohiben aqui): la garantia es el hook de eventos. Cada problema es (clase,
    detalle, linea)."""
    problems = []
    tree = ast.parse(text)
    parents = {}
    for node in ast.walk(tree):
        for child in ast.iter_child_nodes(node):
            parents[id(child)] = node
    imports = 0
    for node in ast.walk(tree):
        line = getattr(node, "lineno", None)
        if isinstance(node, ast.Import):
            for a in node.names:
                if a.name.split(".")[0] == "ctypes":
                    imports += 1
                    if a.name != "ctypes" or a.asname:
                        problems.append(("import-form", a.name, line))
        elif isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[0] == "ctypes":
            problems.append(("import-from", node.module, line))
        elif isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "ctypes":
            if node.attr not in CTYPES_ALLOWED_ATTRS:
                problems.append(("ctypes-attr", node.attr, line))
            if _enclosing_function(node, parents) not in CTYPES_FUNCTIONS:
                problems.append(("ctypes-where", node.attr, line))
        elif isinstance(node, ast.Name) and node.id == "ctypes":
            parent = parents.get(id(node))
            if not (isinstance(parent, ast.Attribute) and parent.value is node):
                problems.append(("ctypes-bare", None, line))
        elif isinstance(node, ast.Name) and node.id in ("_kernel32", "_KERNEL"):
            # El objeto kernel32 (y su cache) solo se tocan en _kernel32, _pin_folders y _unpin: nada de llamar a otra
            # funcion nativa por un camino distinto (ni de pasarlo a otra parte).
            where = _enclosing_function(node, parents)
            module_init = where is None and node.id == "_KERNEL" and isinstance(node.ctx, ast.Store)
            if where not in CTYPES_FUNCTIONS and not module_init:
                problems.append(("kernel32-where", node.id, line))
        elif isinstance(node, ast.Attribute) and _enclosing_function(node, parents) in CTYPES_FUNCTIONS:
            # Sin depender de la mayuscula inicial: un atributo sobre el objeto kernel es solo una funcion de KERNEL32_ALLOWED; un
            # atributo sobre esa funcion es solo restype o argtypes.
            value = node.value
            on_kernel = (isinstance(value, ast.Name) and value.id == "kernel") or (
                isinstance(value, ast.Call) and isinstance(value.func, ast.Name) and value.func.id == "_kernel32")
            if on_kernel and node.attr not in KERNEL32_ALLOWED:
                problems.append(("native-function", node.attr, line))
            elif (isinstance(value, ast.Attribute) and isinstance(value.value, ast.Name) and value.value.id == "kernel"
                  and node.attr not in ("restype", "argtypes")):
                problems.append(("native-function", node.attr, line))
        if isinstance(node, ast.Call) and _dotted(node.func) == "ctypes.WinDLL":
            first = node.args[0] if node.args else None
            if not (len(node.args) == 1 and isinstance(first, ast.Constant) and first.value == "kernel32"
                    and [k.arg for k in node.keywords] == ["use_last_error"]):
                problems.append(("windll-args", None, line))
    if imports != 1:
        problems.append(("import-count", imports, None))
    return problems
PROCESS_ATTRS = ("Popen", "check_output", "check_call", "getoutput", "getstatusoutput", "popen", "startfile", "system",
                 "spawnl", "spawnle", "spawnlp", "spawnlpe", "spawnv", "spawnve", "spawnvp", "spawnvpe", "execl", "execle",
                 "execlp", "execlpe", "execv", "execve", "execvp", "execvpe", "posix_spawn", "posix_spawnp")


def process_problems(text):
    """T8: unico camino a un proceso hijo = ui_jobs.run_job, en dos funciones fijas (_run_ensayo con
    ui_jobs.build_dryrun_argv y _run_install con build_apply_argv, definida en este modulo). Exige: ningun modulo de
    procesos importado (subprocess y demas), de ui_jobs solo los nombres de UI_JOBS_ALLOWED y de ui_server solo los de
    UI_SERVER_ALLOWED (por atributo; nada de `from ui_jobs import`, ni el modulo suelto), ninguna palabra clave `shell`,
    ningun Popen/system/startfile, exactamente dos llamadas a ui_jobs.run_job, cada una dentro de su funcion, con tres
    argumentos posicionales (el primero `argv`), solo las palabras clave env (_child_env(): job_env de la UI mas dos nombres) y cwd (REPO_ROOT), y
    el constructor correcto en su funcion y el otro ausente; build_apply_argv definida una sola vez. Defensa en
    profundidad (se esquiva con getattr, que cwd_problems prohibe); la garantia es la prueba de comportamiento con el
    hook de audit. Cada problema es (clase, detalle, linea)."""
    problems = []
    tree = ast.parse(text)
    parents = {}
    for node in ast.walk(tree):
        for child in ast.iter_child_nodes(node):
            parents[id(child)] = node
    run_calls = []
    defs = []
    for node in ast.walk(tree):
        line = getattr(node, "lineno", None)
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            if node.value.id == "ui_jobs" and node.attr not in UI_JOBS_ALLOWED:
                problems.append(("ui-jobs-attr", node.attr, line))
            if node.value.id == "ui_server" and node.attr not in UI_SERVER_ALLOWED:
                problems.append(("ui-server-attr", node.attr, line))
        if isinstance(node, ast.Attribute) and node.attr in PROCESS_ATTRS:
            problems.append(("process-attr", node.attr, line))
        if isinstance(node, ast.Name) and node.id in PROCESS_ATTRS:
            problems.append(("process-name", node.id, line))
        if isinstance(node, ast.Name) and node.id in ("ui_jobs", "ui_server"):
            parent = parents.get(id(node))
            if not (isinstance(parent, ast.Attribute) and parent.value is node):
                problems.append(("module-bare", node.id, line))
        if isinstance(node, ast.Import):
            for a in node.names:
                top = a.name.split(".")[0]
                if top in PROCESS_IMPORTS:
                    problems.append(("import", top, line))
                if top in ("ui_jobs", "ui_server") and (a.asname or a.name != top):
                    problems.append(("import-alias", a.name, line))
        if isinstance(node, ast.ImportFrom):
            top = (node.module or "").split(".")[0]
            if top in PROCESS_IMPORTS or top in ("ui_jobs", "ui_server"):
                problems.append(("import-from", top, line))
        if isinstance(node, ast.keyword) and node.arg == "shell":
            problems.append(("shell", None, node.value.lineno))
        if isinstance(node, ast.FunctionDef) and node.name == "build_apply_argv":
            defs.append(node)
        if isinstance(node, ast.Call) and _dotted(node.func) == "ui_jobs.run_job":
            run_calls.append(node)
    if len(defs) != 1 or not isinstance(parents.get(id(defs[0])), ast.Module):
        problems.append(("build-apply-def", len(defs), None))
    if len(run_calls) != 2:
        problems.append(("run-job-count", len(run_calls), run_calls[2].lineno if len(run_calls) > 2 else None))
    seen = set()
    for call in run_calls:
        func = _enclosing_function(call, parents)
        seen.add(func)
        if func not in RUN_FUNCTIONS:
            problems.append(("run-job-place", func, call.lineno))
            continue
        first = call.args[0] if call.args else None
        if len(call.args) != 3 or any(isinstance(a, ast.Starred) for a in call.args) or \
                not (isinstance(first, ast.Name) and first.id == "argv"):
            problems.append(("run-job-args", func, call.lineno))
        kws = {kw.arg: kw.value for kw in call.keywords}
        if sorted(kws) != ["cwd", "env"]:
            problems.append(("run-job-keywords", func, call.lineno))
        else:
            if not (isinstance(kws["cwd"], ast.Name) and kws["cwd"].id == "REPO_ROOT"):
                problems.append(("run-job-cwd", func, call.lineno))
            env = kws["env"]
            if not (isinstance(env, ast.Call) and _dotted(env.func) == "_child_env" and not env.args
                    and not env.keywords):
                problems.append(("run-job-env", func, call.lineno))
        fn_node = call
        while id(fn_node) in parents and not isinstance(fn_node, ast.FunctionDef):
            fn_node = parents[id(fn_node)]
        want, other = RUN_FUNCTIONS[func]
        called = [_dotted(n.func) for n in ast.walk(fn_node) if isinstance(n, ast.Call)]
        if want not in called or other in called:
            problems.append(("run-job-builder", func, call.lineno))
    if run_calls and seen != set(RUN_FUNCTIONS):
        problems.append(("run-job-functions", sorted(str(x) for x in seen), None))
    return problems


FLAG_WORDS = ("-Force", "-BackupDir")


def flag_problems(text):
    """Caso 36: ni -Force ni -BackupDir aparecen (ni en un comentario, ni en una constante): ninguna forma de pedirlos."""
    return [w for w in FLAG_WORDS if w in text]


def apply_name_problems(text):
    """Caso 36: tools/ui_server.py y tools/ui_jobs.py no importan ni nombran build_apply_argv (la UI sigue sin camino a
    la instalacion real)."""
    return ["build_apply_argv"] if "build_apply_argv" in text else []


def banned_call_problems(text):
    """Caso 36: shell=True y os.system no aparecen en el texto."""
    return [w for w in ("shell=True", "shell = True", "os.system") if w in text]


def files_under(*parts):
    base = os.path.join(ROOT, *parts)
    if os.path.isfile(base):
        return [base]
    out = []
    for folder, _dirs, files in os.walk(base):
        out.extend(os.path.join(folder, f) for f in files)
    return out


class Case36StaticGuarantees(unittest.TestCase):
    """Caso 36: sin camino a -Force ni -BackupDir, la UI sin build_apply_argv y sin shell. Con mutacion: cada
    verificador se EJECUTA sobre el texto mutado."""

    def texts(self, paths):
        out = {}
        for path in paths:
            with open(path, "rb") as f:
                out[path] = f.read().decode("utf-8", "replace").replace("\r\n", "\n")
        return out

    def test_no_flag_in_the_command_code_the_launcher_the_skills_or_the_templates(self):
        paths = [SCRIPT]
        paths += files_under("synclayer", "launcher.py") if os.path.exists(
            os.path.join(ROOT, "synclayer", "launcher.py")) else []
        for folder in (("skills",), ("tools", "commands_src")):
            if os.path.isdir(os.path.join(ROOT, *folder)):
                paths += files_under(*folder)
        for path, text in self.texts(paths).items():
            with self.subTest(path=os.path.relpath(path, ROOT)):
                self.assertEqual(flag_problems(text), [])
                self.assertEqual(banned_call_problems(text), [])

    def test_the_ui_has_no_way_to_the_real_install(self):
        for name in ("ui_server.py", "ui_jobs.py"):
            with open(os.path.join(TOOLS, name), "rb") as f:
                text = f.read().decode("utf-8", "replace").replace("\r\n", "\n")
            with self.subTest(name=name):
                self.assertEqual(apply_name_problems(text), [])
        self.assertFalse(hasattr(uj, "build_apply_argv"))
        self.assertFalse(hasattr(us, "build_apply_argv"))

    def test_flag_and_name_verifiers_catch_mutants(self):
        base = source_text()
        for extra in ("\n_x = '-Force'\n", "\n# -BackupDir\n", "\n_x = ['-File', '-Force']\n"):
            with self.subTest(extra=extra):
                self.assertNotEqual(flag_problems(base + extra), [])
        for extra in ("\nsubprocess.run([], shell=True)\n", "\nos.system('x')\n", "\n_x = dict(shell = True)\n"):
            with self.subTest(extra=extra):
                self.assertNotEqual(banned_call_problems(base + extra), [])
        self.assertNotEqual(apply_name_problems("from sl_cli import build_apply_argv"), [])
        self.assertNotEqual(apply_name_problems("x = build_apply_argv"), [])
        self.assertEqual(flag_problems(base), [])
        self.assertEqual(banned_call_problems(base), [])


class ProcessVerifier(unittest.TestCase):
    """El verificador de procesos acepta el modulo real y rechaza cada mutante (se ejecuta sobre el texto mutado)."""

    def test_base_is_clean(self):
        self.assertEqual(process_problems(source_text()), [])

    def test_mutants_are_caught(self):
        base = source_text()

        def swap(old, new, count=1):
            self.assertEqual(base.count(old), count, old)
            return base.replace(old, new)
        mutants = {
            "popen-direct": base + "\nimport subprocess\nsubprocess.Popen([])\n",
            "run-direct": base + "\nimport subprocess\nsubprocess.run([])\n",
            "shell-true": base + "\n_x = dict(shell=True)\n",
            "os-system": base + "\nos.system('x')\n",
            "dryrun-removed-from-the-trial": swap("ui_jobs.build_dryrun_argv(powershell, INSTALL_SCRIPT, target)",
                                                  "build_apply_argv(powershell, INSTALL_SCRIPT, target)"),
            "dryrun-in-the-install": swap("argv = build_apply_argv(powershell, INSTALL_SCRIPT, target)",
                                          "argv = ui_jobs.build_dryrun_argv(powershell, INSTALL_SCRIPT, target)"),
            "cwd-to-run-job": swap("cwd=REPO_ROOT)", "cwd=args.cwd_ignored)", 2),
            "cwd-other": swap("cwd=REPO_ROOT)", "cwd=target)", 2),
            "env-inherited": swap("env=_child_env()", "env=None", 2),
            "env-bare-job-env": swap("env=_child_env()", "env=ui_server.job_env()", 2),
            "extra-run-job": base + "\nui_jobs.run_job([], 1, 1, env=_child_env(), cwd=REPO_ROOT)\n",
            "extra-keyword": swap("cwd=REPO_ROOT)", "cwd=REPO_ROOT, max_bytes=1)", 2),
            "from-import": base + "\nfrom ui_jobs import run_job\n",
            "report-argv": base + "\n_x = ui_jobs.build_report_argv\n",
            "server-private": base + "\n_x = ui_server._job_env\n",
            "server-other": base + "\n_x = ui_server.make_server\n",
            "bare-module": base + "\n_x = ui_jobs\n",
            "import-alias": base + "\nimport ui_jobs as j\n",
            "startfile": base + "\nstartfile('x')\n",
            "spawnv-through-os-path": base + "\nos.path.os.spawnv(0, 'x', [])\n",
            "spawnl-name": base + "\nspawnl(0, 'x')\n",
            "execve-attr": base + "\n_x.execve('x', [], {})\n",
            "execv-attr": base + "\n_x.execv('x', [])\n",
            "posix-spawn-attr": base + "\n_x.posix_spawn('x', [], {})\n",
            "no-apply-def": swap("def build_apply_argv(", "def build_other_argv("),
        }
        for name, body in mutants.items():
            with self.subTest(mutant=name):
                problems = process_problems(body)
                self.assertNotEqual(problems, [])
                self.assertTrue(all(len(p) == 3 for p in problems))
        self.assertNotEqual(cwd_problems(mutants["cwd-to-run-job"]), [])
        self.assertNotEqual(os_problems(mutants["os-system"]), [])
        self.assertNotEqual(write_config_problems(base + "\n_x = '-Force'\n"), [])
        self.assertEqual(process_problems(base), [])


class CtypesVerifier(unittest.TestCase):
    """Fase 11, T7 (R26): ctypes solo con la lista cerrada de funciones; el verificador se prueba con mutantes EJECUTADOS."""

    def test_the_real_module_is_clean_and_uses_ctypes_once(self):
        text = source_text()
        self.assertEqual(ctypes_problems(text), [])
        self.assertEqual(len(re.findall(r"^\s+import ctypes\b", text, re.M)), 1)
        self.assertEqual(len(re.findall(r"^import ctypes\b", text, re.M)), 0)  # perezoso: ninguno de nivel de modulo

    def test_mutants_are_caught(self):
        base = source_text()

        def swap(old, new):
            self.assertIn(old, base)
            return base.replace(old, new, 1)

        mutants = {
            "import-removed": swap("import ctypes  # perezoso", "pass  # perezoso"),
            "import-alias": swap("import ctypes  # perezoso", "import ctypes as c  # perezoso"),
            "import-wintypes": swap("import ctypes  # perezoso", "import ctypes, ctypes.wintypes  # perezoso"),
            "native-lowercase": swap("kernel.CloseHandle(handle)", 'kernel._lcreat("x", 0)'),
            "native-unpin-lcreat": swap("    for handle in reversed(handles):\n        kernel.CloseHandle(handle)",
                                        '    for handle in reversed(handles):\n        kernel._lcreat("x", 0)\n        kernel.CloseHandle(handle)'),
            "native-unpin-lstrcpy": swap("    for handle in reversed(handles):\n        kernel.CloseHandle(handle)",
                                         "    for handle in reversed(handles):\n        kernel.lstrcpyW(handle, handle)\n        kernel.CloseHandle(handle)"),
            "native-restype-other": swap("kernel.CloseHandle.restype", "kernel.CloseHandle.errcheck"),
            "from-import": base + "\nfrom ctypes import windll\n",
            "double-import": base + "\nimport ctypes\n",
            "bare-name": base + "\n_c = ctypes\n",
            "other-attr": base + "\ndef _x():\n    return ctypes.windll\n",
            "cdll": swap("ctypes.WinDLL(", "ctypes.CDLL("),
            "ctypes-outside": base + "\ndef _other():\n    return ctypes.sizeof(ctypes.c_int)\n",
            "other-library": swap('"kernel32"', '"user32"'),
            "no-last-error": swap('"kernel32", use_last_error=True', '"kernel32"'),
            "native-function": swap("kernel.CloseHandle(handle)", "kernel.TerminateProcess(handle)"),
            "native-in-kernel32": swap("kernel.CloseHandle.restype", "kernel.DeleteFileW.restype"),
            "kernel32-called-elsewhere": base + '\ndef _evil():\n    return _kernel32().WinExec("calc", 1)\n',
            "kernel32-object-kept-elsewhere": base + '\nk = _kernel32()\nk.DeleteFileW("x")\n',
            "kernel32-in-a-normal-function": swap("def _delete_owned(root, area, rel, expected):\n",
                                                  "def _delete_owned(root, area, rel, expected):\n    _kernel32().DeleteFileW(root)\n"),
            "cache-read-elsewhere": base + "\ndef _evil2():\n    return _KERNEL.DeleteFileW('x')\n",
        }
        for name, body in mutants.items():
            with self.subTest(mutant=name):
                self.assertNotEqual(ctypes_problems(body), [])
                self.assertTrue(all(len(p) == 3 for p in ctypes_problems(body)))


AUDIT_MARK = "AUDIT:"
# Fase 11, T7 (R26): lo unico nativo que admite una corrida que BORRA (clear --confirm, level --inherit --confirm), en Windows:
# kernel32 una vez y los dos simbolos de la lista cerrada. Las formas de solo lectura y los rechazos no producen ninguno.
KERNEL32_EVENTS = [["ctypes.dlopen", "kernel32"], ["ctypes.dlsym", "CreateFileW"], ["ctypes.dlsym", "CloseHandle"]]


def split_native(events):
    """(eventos no nativos, eventos de ctypes) de una corrida con el hook de AUDIT_WRAPPER."""
    return ([e for e in events if not e[0].startswith("ctypes.")], [e for e in events if e[0].startswith("ctypes.")])


def native_problem(native, deleting):
    """Texto del problema, o None: con borrado en Windows, exactamente KERNEL32_EVENTS; si no, ningun evento de ctypes."""
    expected = KERNEL32_EVENTS if (deleting and os.name == "nt") else []
    return None if native == expected else "eventos de ctypes %r, se esperaba %r" % (native, expected)
AUDIT_WRAPPER = '''
import json, os, runpy, sys
import ctypes  # antes del hook: el propio import carga kernel32 en Windows; el hook solo debe ver lo que hace sl_cli
script = sys.argv[1]
events = []
live = [True]
WATCH = {"os.remove", "os.rename", "os.rmdir", "os.mkdir", "os.chmod", "os.chown", "os.truncate", "os.link",
         "os.symlink", "os.utime", "subprocess.Popen", "os.system", "os.exec", "os.spawn", "os.startfile",
         "os.posix_spawn", "shutil.rmtree", "shutil.move", "shutil.copyfile", "shutil.copytree", "shutil.chown",
         "ctypes.dlopen", "ctypes.dlsym"}
MASK = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_APPEND | os.O_TRUNC


def hook(event, args):
    if not live[0]:
        return
    if event == "open":
        flags = args[2]
        if isinstance(flags, int) and flags & MASK:
            events.append([event, str(args[0])])
    elif event == "subprocess.Popen":
        events.append([event, None if args[0] is None else str(args[0]),
                       args[1] if isinstance(args[1], str) else [str(a) for a in args[1]]])
    elif event == "ctypes.dlopen":
        events.append([event, str(args[0])])
    elif event == "ctypes.dlsym":
        events.append([event, str(args[-1])])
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
        forms = (["level"], ["alias"], ["alias", ROLE], ["plans"],
                 ["level", "2", "--global"], ["alias", ROLE, "mapa-x"], ["plans", "notas/planes"],
                 ["alias", OTHER_ROLE, "-"], ["level", "3"], ["level", "--inherit"], ["apply", "--confirm", TOKEN])
        for form in forms:
            with self.subTest(form=form):
                code, _out, _err, events = self.audit(form)
                self.assertIn(code, (0, 1))
                self.assertEqual(events, [])
        self.reset()
        for form in (["level"], ["plans"], ["plans", "-"], ["level", "-", "--global"]):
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

    def process_events(self, events, powershell):
        """Cada evento es un Popen del ejecutable fijo de PowerShell y nada mas: lo unico que se tolera es la apertura de
        os.devnull que hace el propio Popen por stdin (en Windows, la linea de comandos llega como una sola cadena)."""
        devnull = os.path.normcase(os.devnull)
        out = []
        for event in events:
            if event[0] == "open" and os.path.normcase(event[1]) == devnull:
                continue
            if event[0].startswith("ctypes."):
                # El Job Object de ui_jobs.run_job (Windows): kernel32 y solo sus simbolos de la lista cerrada.
                self.assertIn(event[1], ("kernel32", "CreateJobObjectW", "SetInformationJobObject", "AssignProcessToJobObject",
                                         "TerminateJobObject", "CloseHandle"), events)
                continue
            self.assertEqual(event[0], "subprocess.Popen", events)
            line = event[2] if isinstance(event[2], str) else subprocess.list2cmdline(event[2])
            self.assertTrue(os.path.normcase(line).startswith(os.path.normcase(powershell)), events)
            for word in ("-Force", "-BackupDir"):
                self.assertNotIn(word, line)
            out.append(line)
        return out

    def test_process_events_only_in_status_dryrun_and_apply_and_only_the_fixed_executable(self):
        if not POWERSHELL:
            self.skipTest(NO_POWERSHELL)
        powershell, _reason = us.resolve_powershell()
        self.assertIsNotNone(powershell)
        for form in (["status"], ["dryrun"], ["apply"], ["dryrun", "--global"], ["apply", "--global"]):
            with self.subTest(form=form):
                code, out, _err, events = self.audit(form)
                self.assertIn(code, (0, 3), out)
                argvs = self.process_events(events, powershell)
                self.assertEqual(len(argvs), 1, events)
                self.assertTrue(argvs[0].endswith(" -DryRun"), argvs[0])
                self.assertEqual(self.listing(), [])
        token = TOKEN_RE.search(self.audit(["apply"])[1]).group(1)
        code, out, _err, events = self.audit(["apply", "--confirm", token])
        self.assertEqual(code, 0, out)
        argvs = self.process_events(events, powershell)
        self.assertEqual(len(argvs), 1, events)   # el --confirm no corre el ensayo: solo la instalacion
        self.assertNotIn("-DryRun", argvs[0])
        self.assertIn(" -Target ", argvs[0])

    def test_a_wrong_token_has_no_process_event(self):
        code, _out, _err, events = self.audit(["apply", "--confirm", TOKEN])
        self.assertEqual(code, 1)
        self.assertEqual(events, [])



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
        self.assertIn("Nivel de SyncLayer global configurado: 5", out)
        self.assertFalse(os.path.exists(marker))

    def test_relative_script_path_from_the_repo_root(self):
        code, out, _err = run(["--target", self.target, "level"], cwd=ROOT, home=self.home,
                              script=os.path.join("tools", "sl_cli.py"))
        self.assertEqual(code, 0)
        self.assertIn("Nivel de SyncLayer global configurado: 5", out)


class BoardNetVerifier(unittest.TestCase):
    """Tarjeta c05, T3: la importacion diferida de sl_trello y su alcance (verificador estatico con mutantes EJECUTADOS)."""

    def test_the_real_module_is_clean(self):
        self.assertEqual(board_net_problems(source_text()), [])

    def test_sl_cli_never_names_sl_trello_outside_the_two_functions(self):
        text = source_text()
        tree = ast.parse(text)
        parents = {}
        for node in ast.walk(tree):
            for child in ast.iter_child_nodes(node):
                parents[id(child)] = node
        for node in ast.walk(tree):
            if isinstance(node, ast.Name) and node.id == "sl_trello":
                self.assertIn(_enclosing_function(node, parents), BOARD_NET_FUNCTIONS)
        # y ningun import de modulo: ni el cargador de arriba nombra sl_trello
        head = text.split("MSG_PROJECT_HINT", 1)[0]
        self.assertNotIn("import sl_trello", head)

    def test_the_verifier_catches_mutants(self):
        base = source_text()
        engine = "\ndef _board_engine():\n    import sl_trello\n    return sl_trello.Client\n"
        self.assertEqual(board_net_problems(base + engine), [])
        mutants = {
            "module-level": "import sl_trello\n" + base,
            "module-level-try": base + "\ntry:\n    import sl_trello\nexcept ImportError:\n    pass\n",
            "other-function": base + "\ndef _other():\n    import sl_trello\n    return sl_trello.Client\n",
            "alias": base.replace("        import sl_trello\n", "        import sl_trello as _t\n", 1),
            "from-import": base + "\nfrom sl_trello import Client\n",
            "submodule": base + "\ndef _board_engine():\n    import sl_trello.x\n",
            "private-attribute": base + "\ndef _board_engine():\n    import sl_trello\n    return sl_trello._MESSAGES\n",
            "transport": base + "\ndef _board_engine():\n    import sl_trello\n    return sl_trello.HttpsTransport\n",
            "use-outside": base + engine + "\ndef _other():\n    return sl_trello.Client\n",
            "bare-name": base + "\ndef _board_engine():\n    import sl_trello\n    return sl_trello\n",
            "module-as-argument": base + "\ndef _board_engine():\n    import sl_trello\n    return _board_probe(sl_trello, 1)\n",
            "alias-assignment": base + "\ndef _board_engine():\n    import sl_trello\n    _t = sl_trello\n    return _t.Client\n",
            "no-import-in-credentials": base.replace("        import sl_trello\n", "        pass\n", 1),
            "no-import-in-engine": base.replace("    import sl_trello\n    if listing is not None:\n", "    if listing is not None:\n", 1),
            "transport-read-elsewhere": base + "\ndef _other():\n    return _BOARD_TRANSPORT\n",
            "transport-read-in-credentials": base.replace("    env = {}\n    for name in BOARD_ENV_NAMES:",
                                                          "    env = {}\n    _t = _BOARD_TRANSPORT\n    for name in BOARD_ENV_NAMES:", 1),
            "transport-store-in-function": base + "\ndef _board_engine2():\n    global _BOARD_TRANSPORT\n    _BOARD_TRANSPORT = 1\n",
            "transport-not-none": base.replace("_BOARD_TRANSPORT = None ", "_BOARD_TRANSPORT = object() ", 1),
        }
        for name, body in mutants.items():
            with self.subTest(mutant=name):
                self.assertNotEqual(body, base)
                problems = board_net_problems(body)
                self.assertNotEqual(problems, [])
                self.assertTrue(all(len(p) == 3 for p in problems))

    def test_the_two_environment_names_are_the_ones_of_the_engine(self):
        import sl_cli
        import sl_trello
        self.assertEqual(sl_cli.BOARD_ENV_NAMES, (sl_trello.ENV_KEY, sl_trello.ENV_TOKEN))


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
        for name in ("ui_jobs.py", "ui_server.py", "sl_product.py", "sl_board.py", "sl_boardmap.py", "sl_dash.py", "sl_dashpage.py"):
            shutil.copy(os.path.join(TOOLS, name), os.path.join(repo, "tools"))
        write(os.path.join(repo, "tools", "ui_config.py"), ui_config_text)
        return os.path.join(repo, "tools", "sl_cli.py")

    def test_uncaught_exception_prints_no_frames_or_paths(self):
        with open(os.path.join(TOOLS, "ui_config.py"), "rb") as f:
            real_ui_config = f.read().decode("ascii").replace("\r\n", "\n")
        text = source_text()
        marker = '\nif __name__ == "__main__":\n    sys.exit(main())'
        self.assertEqual(text.count(marker), 1)
        results = {}
        for label, body in (("with", text), ("without", text.replace("sys.tracebacklimit = 0", "pass"))):
            body = body.replace(marker, "\nraise RuntimeError('boom')" + marker)
            repo = os.path.join(self.tmp, "tb-" + label)
            os.makedirs(os.path.join(repo, "tools"))
            shutil.copy(os.path.join(ROOT, "install-manifest.json"), repo)
            write(os.path.join(repo, "tools", "ui_config.py"), real_ui_config)
            for name in ("ui_jobs.py", "ui_server.py", "sl_product.py", "sl_board.py", "sl_boardmap.py", "sl_dash.py", "sl_dashpage.py"):
                shutil.copy(os.path.join(TOOLS, name), os.path.join(repo, "tools"))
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
        # solo como programa: el guardia de __main__ va justo tras los imports
        self.check_traceback_guard_verifier(source_text())

    def test_importing_the_module_does_not_set_the_traceback_limit(self):
        self.check_import_does_not_set_limit(SCRIPT)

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


FAKE_PS = os.path.join(ROOT, "fake-ps", "powershell.exe")   # ruta absoluta de forma valida; nunca se ejecuta
INSTALL = os.path.join(ROOT, "install.ps1")
TOKEN_RE = re.compile(r"Huella del plan: ([0-9a-f]{12})\.")
MSG_NO_POWERSHELL = "no hay Windows PowerShell en su ruta fija: no se puede ejecutar el instalador"
MSG_TIMED_OUT = "el instalador no termino en el plazo y se detuvo"
MSG_TRUNCATED = "la salida del instalador paso el tope y se detuvo"
MSG_NO_CODE = "el instalador no devolvio un codigo de salida"
MSG_JOB = "no se pudo lanzar el instalador"
MSG_PLAN_CHANGED = ("el plan cambio desde que se mostro: no se aplico nada. Para ver el plan nuevo, el usuario vuelve a "
                    "escribir /sl-apply --global")
MSG_NO_FORCE = ("/sl-apply nunca fuerza la instalacion; solo el usuario, fuera del chat, puede resolverlo corriendo "
                "install.ps1 a mano desde el clon")
MSG_HALF_DONE = "la instalacion pudo quedar a medias; el usuario puede ver el estado con /sl-dryrun --global"


def summary(n=0, i=0, a=0, m=0, h=0):
    return "Resumen: NUEVO=%d IGUAL=%d ACTUALIZAR=%d MODIFICADO=%d HUERFANO=%d\n" % (n, i, a, m, h)


def format_safe(text):
    """Lo que imprime Format-Safe de install.ps1: cada unidad UTF-16 fuera de 0x20..0x7E como barra, u y 4 hex en
    minuscula (la barra invertida misma no se escapa)."""
    raw = text.encode("utf-16-le")
    out = []
    for i in range(0, len(raw), 2):
        unit = raw[i] | (raw[i + 1] << 8)
        out.append(chr(unit) if 0x20 <= unit <= 0x7E else BS + "u%04x" % unit)
    return "".join(out)


def path_variants(path):
    """Todas las formas en que una ruta puede salir en la salida de un hijo: tal cual, con barras normales, con la
    barra duplicada (solo en los separadores y en todo) y cada una pasada por Format-Safe; con hex en mayuscula."""
    base = [path, path.replace(BS, "/"), path.replace(BS, BS * 2)]
    forms = []
    for form in base:
        forms += [form, format_safe(form)]
    forms.append(format_safe(path).replace(BS, BS * 2))
    forms += [f.replace("u00e9", "u00E9") for f in forms]
    out = []
    for f in forms:
        if f not in out:
            out.append(f)
    return out


def done(stdout="", code=0, stderr="", timed_out=False, truncated=False):
    return uj.JobResult(code, stdout, stderr, timed_out, truncated)


class Runner(object):
    """Ejecutor falso de run_job: guarda cada llamada y devuelve los resultados en orden (el ultimo se repite)."""

    def __init__(self, *results):
        self.results = list(results)
        self.calls = []
        self.busy = False
        self.overlap = False

    def __call__(self, argv, timeout, max_bytes, env=None, cwd=None):
        if self.busy:
            self.overlap = True
        self.busy = True
        try:
            self.calls.append({"argv": list(argv), "timeout": timeout, "max_bytes": max_bytes, "env": env,
                               "cwd": cwd})
            result = self.results[min(len(self.calls), len(self.results)) - 1]
            if isinstance(result, BaseException):
                raise result
            return result
        finally:
            self.busy = False


class FakeBase(Base):
    """Pruebas en el mismo proceso con ejecutor falso: sl_cli.main con ui_jobs.run_job y resolve_powershell parcheados."""

    def go(self, args, *results, ps=FAKE_PS, patches=(), module=None):
        import sl_cli
        mod = sl_cli if module is None else module
        runner = Runner(*results)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.ExitStack() as stack:
            stack.enter_context(mock.patch.object(uj, "run_job", runner))
            ps_result = (ps, None) if ps else (None, "sin powershell")
            stack.enter_context(mock.patch.object(us, "resolve_powershell", return_value=ps_result))
            for patch in patches:
                stack.enter_context(patch)
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = mod.main(["--target", self.target] + list(args))
        return code, out.getvalue(), err.getvalue(), runner

    @property
    def real_target(self):
        return ui_config.check_target(self.target, allow_user_dir=True)

    def token(self, *results, args=("apply",), patches=()):
        code, out, err, _runner = self.go(list(args), *(results or (done("plan\n" + summary(n=12)),)),
                                          patches=patches)
        self.assertEqual(code, 0, out + err)
        return TOKEN_RE.search(out).group(1)


class DryrunWithFakeRunner(FakeBase):
    """Caso 32, ejecutor falso."""

    def test_the_list_is_the_one_of_build_dryrun_argv(self):
        code, out, err, runner = self.go(["dryrun"], done("x\n" + summary()))
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(len(runner.calls), 1)
        call = runner.calls[0]
        self.assertEqual(call["argv"], uj.build_dryrun_argv(FAKE_PS, INSTALL, self.real_target))
        self.assertEqual(call["argv"][-1], "-DryRun")
        for word in ("-Force", "-BackupDir"):
            self.assertNotIn(word, call["argv"])
        self.assertEqual(call["timeout"], uj.DRYRUN_TIMEOUT)
        self.assertEqual(call["max_bytes"], uj.MAX_STREAM_BYTES)
        self.assertEqual(os.path.normcase(call["cwd"]), os.path.normcase(ROOT))

    def test_the_child_environment_is_the_minimal_one(self):
        import sl_cli
        hostile = {"PYTHONPATH": "x", "PYTHONHOME": "h", "PSModulePath": "y", "BROWSER": "z"}
        with mock.patch.dict(os.environ, hostile):
            _code, _out, _err, runner = self.go(["dryrun"], done(summary()))
            expected = sl_cli._child_env()
        env = runner.calls[0]["env"]
        self.assertEqual(env, expected)
        for name in hostile:
            self.assertNotIn(name, env)

    def test_output_shape_and_escapes(self):
        raw = "Destino\r\n\x1b[31mrojo\x1b[0m \u202e fin\nsuelto\rretorno\n" + summary(n=3)
        code, out, err, _runner = self.go(["dryrun"], done(raw, stderr="aviso \x07\r\n"))
        import sl_cli
        self.assertEqual(code, 0)
        # CRLF (lo que escribe PowerShell) pasa a LF; un retorno suelto se escapa
        self.assertEqual(out, SCOPE + sl_cli.visible_escapes(raw.replace("\r\n", "\n")) + "Instalador: codigo 0\n")
        self.assertEqual(err, sl_cli.visible_escapes("aviso \x07\n"))
        for bad in ("\r", "\x1b", "\u202e", "\x07"):
            self.assertNotIn(bad, out + err)
        self.assertIn("<U+001B>", out)
        self.assertIn("<U+202E>", out)
        self.assertIn("suelto<U+000D>retorno", out)
        self.assertNotIn("Destino<U+000D>", out)

    def test_a_missing_final_newline_is_added(self):
        _code, out, _err, _runner = self.go(["dryrun"], done("sin salto"))
        self.assertEqual(out, SCOPE + "sin salto\nInstalador: codigo 0\n")

    def test_with_and_without_global_the_result_is_the_same(self):
        results = (done("x\n" + summary(n=2)),)
        plain = self.go(["dryrun"], *results)
        glob = self.go(["dryrun", "--global"], *results)
        self.assertEqual(plain[:3], glob[:3])
        self.assertEqual(plain[3].calls, glob[3].calls)

    def test_a_nonzero_code_is_exit_3_with_the_real_code_and_no_invented_meaning(self):
        for code in (1, 2, 3, 4, 7, 255):
            with self.subTest(code=code):
                got, out, err, _runner = self.go(["dryrun"], done("algo\n", code=code))
                self.assertEqual(got, 3)
                self.assertEqual(out, SCOPE + "algo\nInstalador: codigo %d\n" % code)
                if code == 3:
                    self.assertEqual(err, MSG_NO_FORCE + "\n")
                else:
                    self.assertEqual(err, "")

    def test_timeout_and_truncation_are_checked_before_the_code(self):
        for result, msg in ((done("parcial\n", code=0, timed_out=True), MSG_TIMED_OUT),
                            (done("parcial\n", code=0, truncated=True), MSG_TRUNCATED),
                            (done("parcial\n", code=None, timed_out=True), MSG_TIMED_OUT),
                            (done("parcial\n", code=1, truncated=True), MSG_TRUNCATED)):
            with self.subTest(msg=msg, code=result.code):
                code, out, err, _runner = self.go(["dryrun"], result)
                self.assertEqual(code, 1)
                self.assertNotIn("Instalador: codigo", out)
                self.assertEqual(err, msg + "\n")

    def test_failures_to_launch_have_fixed_messages(self):
        for exc in (uj.JobError("spawn"), uj.JobError("job"), uj.JobArgError("path")):
            with self.subTest(exc=type(exc).__name__):
                code, out, err, _runner = self.go(["dryrun"], exc)
                self.assertEqual((code, out), (1, SCOPE))
                self.assertEqual(err, MSG_JOB + "\n")

    def test_a_result_without_an_integer_code_is_a_failure(self):
        for code in (None, "0", True):
            with self.subTest(code=code):
                got, out, err, _runner = self.go(["dryrun"], done("x\n", code=code))
                self.assertEqual(got, 1)
                self.assertNotIn("Instalador: codigo", out)
                self.assertEqual(err, MSG_NO_CODE + "\n")

    def test_without_powershell_nothing_runs(self):
        code, out, err, runner = self.go(["dryrun"], done(summary()), ps=None)
        self.assertEqual((code, out, err, runner.calls), (1, SCOPE, MSG_NO_POWERSHELL + "\n", []))

    def test_the_target_and_the_clone_never_appear_without_show_paths(self):
        target = self.real_target
        raw = ("Destino: %s\notra: %s\nforma: %s\nescapada: %s\nclon: %s\nmayusculas: %s\n"
               % (target, target.replace(os.sep, "/"), target.upper(), target.replace(BS, BS * 2), ROOT,
                  ROOT.upper().replace(os.sep, "/")))
        code, out, err, _runner = self.go(["dryrun"], done(raw + summary(), stderr="err " + target + "\n"))
        self.assertEqual(code, 0)
        seen = (out + err).lower().replace(BS * 2, BS)
        for needle in (target, ROOT, self.tmp):
            self.assertNotIn(needle.lower(), seen)
            self.assertNotIn(needle.lower().replace(os.sep, "/"), seen)
        self.assertIn("<destino>", out)
        self.assertIn("<clon>", out)
        self.assertIn("err <destino>", err)

    def test_show_paths_keeps_the_paths(self):
        target = self.real_target
        code, out, _err, _runner = self.go(["--show-paths", "dryrun"], done("Destino: %s\n" % target))
        self.assertEqual(code, 0)
        self.assertIn("Destino: " + target, out)
        self.assertNotIn("<destino>", out)

    def non_ascii_target(self, name):
        self.target = os.path.join(self.tmp, name)
        os.makedirs(self.target)
        return self.real_target

    def test_a_non_ascii_target_is_hidden_in_every_escaped_form(self):
        """H6: Format-Safe escapa cada unidad UTF-16 fuera de 0x20..0x7E como barra-u-hex; esa forma tambien se oculta."""
        target = self.non_ascii_target("destino-Jos" + chr(0xe9) + "-" + chr(0x1F600))
        forms = path_variants(target)
        self.assertIn(BS + "u00e9", format_safe(target))
        raw = "".join("Destino: %s\n" % f for f in forms)
        code, out, err, _runner = self.go(["dryrun"], done(raw + summary(), stderr="err " + forms[1] + "\n"))
        self.assertEqual(code, 0, err)
        seen = (out + err).lower()
        for form in forms:
            self.assertNotIn(form.lower(), seen)
        self.assertNotIn("u00e9", seen)
        self.assertNotIn("ud83d", seen)
        self.assertEqual(out.count("Destino: <destino>"), len(forms))
        self.assertIn("err <destino>", err)

    def test_show_paths_keeps_the_escaped_form(self):
        target = self.non_ascii_target("destino-Jos" + chr(0xe9))
        code, out, _err, _runner = self.go(["--show-paths", "dryrun"], done("Destino: %s\n" % format_safe(target)))
        self.assertEqual(code, 0)
        self.assertIn(format_safe(target), out)

    def test_dotted_capital_i_and_long_s_never_raise(self):
        """La coincidencia sin distinguir mayusculas no indexa un diccionario por lower(): con U+0130 y U+017F no hay
        KeyError ni falla el comando; la forma exacta y la forma en mayusculas se ocultan."""
        target = self.non_ascii_target(chr(0x130) + "s-" + chr(0x17f) + "x")
        raw = "a %s\nb %s\nc %s\nd %s\n" % (target, target.upper(), target.lower(), format_safe(target))
        code, out, err, _runner = self.go(["dryrun"], done(raw + summary(), stderr=target))
        self.assertEqual(code, 0, out + err)
        self.assertNotIn("error inesperado", err)
        lines = out.splitlines()
        self.assertEqual(lines[1], "a <destino>")
        self.assertEqual(lines[2], "b <destino>")
        self.assertEqual(lines[4], "d <destino>")

    def test_the_hiding_never_raises_whatever_the_text(self):
        import sl_cli
        target = self.non_ascii_target(chr(0x130) + chr(0x17f) + chr(0x212a))
        for text in ("", "x", target, target.upper(), chr(0x17f) * 5 + chr(0x130), "S" + "k" * 3, BS * 7, "u00e9"):
            with self.subTest(text=text):
                self.assertIsInstance(sl_cli._hide_paths(text, target), str)

    def test_nothing_is_written_and_one_child_at_a_time(self):
        write(os.path.join(self.target, CONFIG), '{"level": 2}\n')
        before = tree_hash(self.target)
        _code, _out, _err, runner = self.go(["dryrun"], done(summary()))
        self.assertEqual(tree_hash(self.target), before)
        self.assertFalse(runner.overlap)


class PendingLine(FakeBase):
    """La linea Pendiente de status sale del ensayo (3.7)."""

    CASES = (
        (done("x\n" + summary(), code=0), "no"),
        (done(summary(i=12), code=0), "no"),
        (done(summary(h=3), code=0), "no"),
        (done(summary(n=1)), "si"),
        (done(summary(a=1)), "si"),
        (done(summary(m=1)), "si"),
        (done(summary(m=1), code=3), "si"),
        (done(summary(i=12), code=3), "si"),
        (done("sin resumen\n", code=0), "no se pudo determinar"),
        (done("sin resumen\n", code=1), "no se pudo determinar"),
        (done("Resumen: NUEVO=x\n", code=0), "no se pudo determinar"),
        (done(summary(n=1), code=0, timed_out=True), "no se pudo determinar"),
        (done(summary(n=1), code=0, truncated=True), "no se pudo determinar"),
        (done(summary(n=1), code=None), "no se pudo determinar"),
        (uj.JobError("spawn"), "no se pudo determinar"),
        (uj.JobArgError("path"), "no se pudo determinar"),
    )

    def pending(self, result, **kw):
        code, out, err, runner = self.go(["status"], result, **kw)
        self.assertEqual((code, err), (0, ""))
        lines = [l for l in out.splitlines() if l.startswith("Pendiente de aplicar (global): ")]
        self.assertEqual(len(lines), 1, out)
        return lines[0][len("Pendiente de aplicar (global): "):], out, runner

    def test_cases(self):
        for result, want in self.CASES:
            with self.subTest(result=str(result)[:60]):
                got, out, runner = self.pending(result)
                self.assertEqual(got, want)
                self.assertEqual(len(runner.calls), 1)
                self.assertEqual(runner.calls[0]["argv"][-1], "-DryRun")

    def test_with_crlf_output(self):
        got, _out, _runner = self.pending(done("x\r\n" + summary(n=2).replace("\n", "\r\n")))
        self.assertEqual(got, "si")

    def test_without_powershell_it_is_unknown_and_nothing_runs(self):
        got, _out, runner = self.pending(done(summary(n=1)), ps=None)
        self.assertEqual(got, "no se pudo determinar")
        self.assertEqual(runner.calls, [])

    def test_the_output_of_the_trial_is_not_shown_by_status(self):
        _got, out, _runner = self.pending(done("LINEA-DEL-ENSAYO\n" + summary(n=1)))
        self.assertNotIn("LINEA-DEL-ENSAYO", out)
        self.assertNotIn("Instalador:", out)
        self.assertTrue(out.splitlines()[-1].startswith("  agente (lo escribe el instalador"), out)


class ApplyPlanWithFakeRunner(FakeBase):
    """Caso 33: apply sin --confirm."""

    PLAN = "Destino\n" + summary(n=12)

    def test_it_shows_the_trial_and_the_token_and_writes_nothing(self):
        write(os.path.join(self.target, CONFIG), '{"level": 2}\n')
        before = tree_hash(self.target)
        code, out, err, runner = self.go(["apply"], done(self.PLAN))
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(tree_hash(self.target), before)
        self.assertEqual(len(runner.calls), 1)
        self.assertEqual(runner.calls[0]["argv"], uj.build_dryrun_argv(FAKE_PS, INSTALL, self.real_target))
        lines = out.splitlines()
        self.assertEqual(lines[0], "Alcance: global")
        self.assertIn(self.PLAN.splitlines()[0], lines)
        self.assertIn("Instalador: codigo 0", lines)
        self.assertRegex(lines[-1], r"^Huella del plan: [0-9a-f]{12}\. Aplicarlo es decision del usuario: hace falta "
                                    r"su respuesta afirmativa a la pregunta de confirmacion de /sl-apply\.$")
        self.assertEqual(len(TOKEN_RE.findall(out)), 1)
        token = TOKEN_RE.search(out).group(1)
        self.assertEqual(lines[-1].count(token), 1)
        # la salida no propone argumentos ni un turno: lo que la skill de apply acepta es la respuesta a la pregunta
        for word in ("--confirm", "este turno", "expresamente", "aprobado", "autorizad", "ejecuta", "corre "):
            self.assertNotIn(word, lines[-1].lower())

    def test_the_token_is_stable_and_global_does_not_change_it(self):
        a = self.token(done(self.PLAN))
        b = self.token(done(self.PLAN))
        c = self.token(done(self.PLAN), args=("apply", "--global"))
        self.assertEqual(a, b)
        self.assertEqual(a, c)

    def test_a_trial_with_a_nonzero_code_has_no_token(self):
        for code in (1, 3, 4, 9):
            with self.subTest(code=code):
                got, out, err, runner = self.go(["apply"], done(self.PLAN, code=code))
                self.assertEqual(got, 3)
                self.assertIsNone(TOKEN_RE.search(out + err))
                self.assertNotIn("--confirm", out + err)
                self.assertIn("Instalador: codigo %d" % code, out)
                self.assertEqual(len(runner.calls), 1)
                self.assertEqual(MSG_NO_FORCE in err, code == 3)

    def test_failures_of_the_trial_have_no_token(self):
        for result, msg in ((done(self.PLAN, timed_out=True), MSG_TIMED_OUT), (done(self.PLAN, truncated=True),
                                                                                MSG_TRUNCATED),
                            (uj.JobError("job"), MSG_JOB)):
            with self.subTest(msg=msg):
                code, out, err, _runner = self.go(["apply"], result)
                self.assertEqual(code, 1)
                self.assertNotIn("--confirm", out + err)
                self.assertIn(msg, err)

    def test_without_powershell_there_is_no_token_and_nothing_runs(self):
        code, out, err, runner = self.go(["apply"], done(self.PLAN), ps=None)
        self.assertEqual((code, runner.calls), (1, []))
        self.assertNotIn("--confirm", out + err)
        self.assertIn(MSG_NO_POWERSHELL, err)

    def test_the_trial_is_the_only_process_and_has_no_install_argv(self):
        _code, _out, _err, runner = self.go(["apply"], done(self.PLAN))
        self.assertEqual(len(runner.calls), 1)
        self.assertEqual(runner.calls[0]["argv"][-1], "-DryRun")


class ApplyConfirmWithFakeRunner(FakeBase):
    """Casos 34 y el camino correcto de 35 con ejecutor falso. El --confirm NO corre el ensayo: recalcula la huella
    (alcance, etag de la configuracion, estado, install-manifest.json e install.ps1) y, solo si coincide, lanza UN
    proceso, la instalacion."""

    PLAN = "Destino\n" + summary(n=12)

    def install_copy(self, name, mutate):
        """Copia de install.ps1 con un cambio (bytes); devuelve la ruta."""
        with open(INSTALL, "rb") as f:
            data = f.read()
        path = os.path.join(self.tmp, name)
        with open(path, "wb") as f:
            f.write(mutate(data))
        return path

    def test_a_wrong_token_never_calls_the_runner(self):
        for token in ("000000000000", "ffffffffffff", TOKEN):
            with self.subTest(token=token):
                code, out, err, runner = self.go(["apply", "--confirm", token], done(self.PLAN))
                self.assertEqual(code, 1)
                self.assertEqual(runner.calls, [])
                self.assertIn(MSG_PLAN_CHANGED, err)
                self.assertNotIn(token, out + err)

    def test_changing_config_state_manifest_or_install_script_never_calls_the_runner(self):
        import sl_cli
        for label in ("config", "state", "manifest", "install-head", "install-tail", "install-mtime"):
            with self.subTest(change=label):
                self.setUp()
                token = self.token(done(self.PLAN))
                patches = []
                if label == "config":
                    write(os.path.join(self.target, CONFIG), '{"level": 2}\n')
                elif label == "state":
                    write_state(self.target, 4)
                elif label == "manifest":
                    alt = os.path.join(self.tmp, "alt-manifest.json")
                    with open(os.path.join(ROOT, "install-manifest.json"), "rb") as f:
                        write(alt, f.read().decode("utf-8") + " ")
                    patches.append(mock.patch.object(sl_cli, "MANIFEST_FILE", alt))
                else:
                    mutate = {"install-head": lambda d: b"#\n" + d, "install-tail": lambda d: d + b"\n#\n",
                              "install-mtime": lambda d: d}[label]
                    alt = self.install_copy("alt-install.ps1", mutate)
                    if label == "install-mtime":
                        st = os.stat(INSTALL)
                        os.utime(alt, ns=(st.st_atime_ns, st.st_mtime_ns + 7000000000))
                    patches.append(mock.patch.object(sl_cli, "INSTALL_SCRIPT", alt))
                code, out, err, runner = self.go(["apply", "--confirm", token], done(self.PLAN), patches=patches)
                self.assertEqual(code, 1)
                self.assertEqual(runner.calls, [])
                self.assertIn(MSG_PLAN_CHANGED, err)

    def test_a_change_only_in_the_install_script_changes_the_token(self):
        """Mutantes: cambio dentro de los primeros 64 KiB (contenido), al final de un archivo mayor que el tope
        (tamano) y solo de fecha (mtime_ns). El archivo mide mas que el tope de lectura: sin el sello no se ve."""
        import sl_cli
        self.assertGreater(os.path.getsize(INSTALL), ui_config.CONFIG_MAX_BYTES)
        base = self.token(done(self.PLAN))
        self.assertEqual(self.token(done(self.PLAN)), base)
        mtime = os.stat(INSTALL).st_mtime_ns
        for label, mutate, ns in (("head", lambda d: b"#\n" + d, None), ("tail", lambda d: d + b"\n#\n", None),
                                  ("mtime", lambda d: d, mtime + 7000000000)):
            with self.subTest(change=label):
                alt = self.install_copy("alt-" + label + ".ps1", mutate)
                if ns is not None:
                    os.utime(alt, ns=(ns, ns))
                patch = mock.patch.object(sl_cli, "INSTALL_SCRIPT", alt)
                self.assertNotEqual(self.token(done(self.PLAN), patches=(patch,)), base)

    def test_a_state_over_the_cap_is_tied_by_its_stamp(self):
        write_state(self.target, 4)
        path = os.path.join(self.target, "synclayer-manifest.json")
        with open(path, "ab") as f:
            f.write(b" " * 70000)
        first = self.token(done(self.PLAN))
        self.assertEqual(self.token(done(self.PLAN)), first)
        st = os.stat(path)
        os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns + 7000000000))
        self.assertNotEqual(self.token(done(self.PLAN)), first)

    def test_a_state_that_goes_from_absent_to_present_or_changes_changes_the_token(self):
        t_absent = self.token(done(self.PLAN))
        write_state(self.target, 4)
        t_four = self.token(done(self.PLAN))
        write_state(self.target, 3)
        t_three = self.token(done(self.PLAN))
        write(os.path.join(self.target, CONFIG), '{"level": 2}\n')
        t_cfg = self.token(done(self.PLAN))
        self.assertEqual(len({t_absent, t_four, t_three, t_cfg}), 4)

    def test_the_trial_output_is_not_part_of_the_token_and_confirm_runs_no_trial(self):
        """El plan que se ve es el de apply; la huella no depende de la salida del ensayo (sin mitad B)."""
        first = "Respaldo: <destino>-backup-20261202-101010\n" + summary(a=2)
        later = "Otra salida distinta\n" + summary(a=3)
        token = self.token(done(first))
        self.assertEqual(self.token(done(later)), token)
        code, _out, _err, runner = self.go(["apply", "--confirm", token], done("ok\n"))
        self.assertEqual(code, 0)
        self.assertEqual(len(runner.calls), 1)
        self.assertNotIn("-DryRun", runner.calls[0]["argv"])

    def test_a_matching_token_runs_only_the_install_with_the_fixed_list(self):
        import sl_cli
        token = self.token(done(self.PLAN))
        before = tree_hash(self.target)
        code, out, err, runner = self.go(["apply", "--confirm", token],
                                         done("instalado\nreinicia las sesiones\n", stderr="aviso\n"))
        self.assertEqual((code, err), (0, "aviso\n"))
        self.assertEqual(tree_hash(self.target), before)
        self.assertEqual(len(runner.calls), 1)
        install = runner.calls[0]
        self.assertEqual(install["argv"], sl_cli.build_apply_argv(FAKE_PS, INSTALL, self.real_target))
        self.assertEqual(install["argv"], [FAKE_PS, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                                           "-File", INSTALL, "-Target", self.real_target])
        for word in ("-DryRun", "-Force", "-BackupDir"):
            self.assertNotIn(word, install["argv"])
        self.assertEqual(install["timeout"], 540)
        self.assertEqual(install["max_bytes"], uj.MAX_STREAM_BYTES)
        self.assertEqual(os.path.normcase(install["cwd"]), os.path.normcase(ROOT))
        self.assertEqual(install["env"], sl_cli._child_env())
        self.assertEqual(out, SCOPE + "instalado\nreinicia las sesiones\nInstalador: codigo 0\n")
        self.assertFalse(runner.overlap)

    def test_the_apply_timeout_leaves_room_under_the_tool_limit(self):
        """H7: la herramienta Bash corta a los 600 s; la skill de T10 debe fijar timeout 600000."""
        import sl_cli
        self.assertEqual(sl_cli.APPLY_TIMEOUT, 540)
        self.assertLess(sl_cli.APPLY_TIMEOUT, 600)
        self.assertIn("600000", sl_cli.__doc__)

    def test_the_fingerprint_is_recomputed_right_before_launching(self):
        """H3: si cambia entre la comprobacion y el lanzamiento, no se lanza nada."""
        import sl_cli
        patch = mock.patch.object(sl_cli, "_fingerprint", side_effect=[TOKEN, "ffffffffffff"])
        code, _out, err, runner = self.go(["apply", "--confirm", TOKEN], done("ok\n"), patches=(patch,))
        self.assertEqual(code, 1)
        self.assertEqual(runner.calls, [])
        self.assertIn(MSG_PLAN_CHANGED, err)

    def test_the_fingerprint_is_recomputed_after_the_trial_of_apply(self):
        import sl_cli
        patch = mock.patch.object(sl_cli, "_fingerprint", side_effect=["a" * 12, "b" * 12])
        code, out, err, runner = self.go(["apply"], done(self.PLAN), patches=(patch,))
        self.assertEqual(code, 1)
        self.assertIsNone(TOKEN_RE.search(out + err))
        self.assertIn(MSG_PLAN_CHANGED, err)

    def test_the_install_exit_code_and_messages(self):
        token = self.token(done(self.PLAN))
        for code in (1, 3, 4, 8):
            with self.subTest(code=code):
                got, out, err, runner = self.go(["apply", "--confirm", token], done("salida\n", code=code))
                self.assertEqual(got, 3)
                self.assertIn("Instalador: codigo %d" % code, out)
                self.assertEqual(len(runner.calls), 1)
                self.assertEqual(MSG_NO_FORCE in err, code == 3)

    def test_the_force_sentence_also_follows_a_flag_in_the_output(self):
        """H9: el texto lo dirige al usuario y sale tambien si la salida nombra una de las dos opciones de forzar."""
        import sl_cli
        for flag in ("-Force", "-BackupDir"):
            with self.subTest(flag=flag):
                token = self.token(done(self.PLAN))
                got, out, err, _r = self.go(["apply", "--confirm", token],
                                            done("error: usa otro %s.\n" % flag, code=1))
                self.assertEqual(got, 3)
                self.assertIn(MSG_NO_FORCE, err)
                got, _out, err, _r = self.go(["dryrun"], done("nota %s\n" % flag + summary(), code=0))
                self.assertEqual((got, MSG_NO_FORCE in err), (0, False))
        for word in ("-" + "Force", "-" + "BackupDir"):
            self.assertNotIn(word, sl_cli.MSG_NO_FORCE)
        self.assertIn("solo el usuario, fuera del chat", sl_cli.MSG_NO_FORCE)
        self.assertIn("install.ps1 a mano desde el clon", sl_cli.MSG_NO_FORCE)

    def test_install_failures_forward_the_partial_output_and_say_it_may_be_half_done(self):
        """H5: plazo, tope, codigo ausente y fallo de lanzamiento: la salida parcial se reenvia filtrada y sale el
        mensaje fijo propio."""
        token = self.token(done(self.PLAN))
        target = self.real_target
        partial = "parcial " + target + "\n\x1b[31m"
        for result, msg, half in ((done(partial, stderr="e " + target + "\n", timed_out=True), MSG_TIMED_OUT, True),
                                  (done(partial, truncated=True), MSG_TRUNCATED, True),
                                  (done(partial, code=None), MSG_NO_CODE, True), (uj.JobError("spawn"), MSG_JOB, False),
                                  (uj.JobArgError("path"), MSG_JOB, False), (uj.JobError("job"), MSG_JOB, True)):
            with self.subTest(msg=msg, kind=type(result).__name__):
                got, out, err, _runner = self.go(["apply", "--confirm", token], result)
                self.assertEqual(got, 1)
                self.assertNotIn("Instalador: codigo", out)
                self.assertIn(msg, err)
                self.assertEqual(MSG_HALF_DONE in err, half)
                self.assertNotIn(target.lower(), (out + err).lower())
                self.assertNotIn("\x1b", out + err)
                if isinstance(result, uj.JobResult):
                    self.assertIn("parcial <destino>", out)
        self.assertNotIn("-" + "Force", MSG_HALF_DONE)

    def test_nothing_launched_means_no_half_done_message(self):
        token = self.token(done(self.PLAN))
        got, _out, err, runner = self.go(["apply", "--confirm", token], done("x\n"), ps=None)
        self.assertEqual((got, runner.calls), (1, []))
        self.assertNotIn(MSG_HALF_DONE, err)
        got, _out, err, _runner = self.go(["apply", "--confirm", "000000000000"], done("x\n"))
        self.assertEqual(got, 1)
        self.assertNotIn(MSG_HALF_DONE, err)

    def test_ctrl_c_during_the_install_says_it_may_be_half_done(self):
        token = self.token(done(self.PLAN))
        got, _out, err, _runner = self.go(["apply", "--confirm", token], KeyboardInterrupt())
        self.assertEqual(got, 130)
        self.assertIn(MSG_HALF_DONE, err)

    def test_without_powershell_the_confirm_runs_nothing(self):
        token = self.token(done(self.PLAN))
        code, _out, err, runner = self.go(["apply", "--confirm", token], done("ok\n"), ps=None)
        self.assertEqual((code, runner.calls), (1, []))
        self.assertIn(MSG_NO_POWERSHELL, err)

    def test_the_install_output_hides_the_paths_too(self):
        token = self.token(done(self.PLAN))
        target = self.real_target
        code, out, err = self.go(["apply", "--confirm", token],
                                 done("Escrito en %s\nclon %s\n" % (target, ROOT), stderr=target + "\n"))[:3]
        self.assertEqual(code, 0)
        seen = (out + err).lower()
        self.assertNotIn(target.lower(), seen)
        self.assertNotIn(ROOT.lower(), seen)

    def test_build_apply_argv(self):
        import inspect
        import sl_cli
        target = self.real_target
        argv = sl_cli.build_apply_argv(FAKE_PS, INSTALL, target)
        self.assertEqual(argv, uj.build_dryrun_argv(FAKE_PS, INSTALL, target)[:-1])
        self.assertEqual(list(inspect.signature(sl_cli.build_apply_argv).parameters), ["powershell", "script", "target"])
        for args in (("powershell.exe", INSTALL, target), (FAKE_PS, "install.ps1", target), (FAKE_PS, INSTALL, "dest"),
                     (FAKE_PS, INSTALL, "-x"), (FAKE_PS, INSTALL, target + "\x00")):
            with self.subTest(args=args):
                with self.assertRaises(uj.JobArgError):
                    sl_cli.build_apply_argv(*args)


class ApplyHardening(FakeBase):
    """Ronda final de T8: la huella ata el destino (N1); install.ps1 y el manifiesto del repositorio deben ser archivos
    legibles (N2); MSG_HALF_DONE solo con el proceso lanzado (N5)."""

    PLAN = "Destino\n" + summary(n=12)

    def test_two_empty_targets_give_different_tokens(self):
        first = self.token(done(self.PLAN))
        self.target = self.other
        second = self.token(done(self.PLAN))
        self.assertNotEqual(first, second)
        self.assertEqual(second, self.token(done(self.PLAN)))

    def test_a_token_from_one_target_never_launches_against_another(self):
        token = self.token(done(self.PLAN))
        self.target = self.other
        before = tree_hash(self.other)
        code, out, err, runner = self.go(["apply", "--confirm", token], done("ok\n"))
        self.assertEqual(code, 1)
        self.assertEqual(runner.calls, [])
        self.assertIn(MSG_PLAN_CHANGED, err)
        self.assertEqual(tree_hash(self.other), before)

    def test_the_target_enters_by_its_normalized_path_only(self):
        """Mismo destino escrito con otra forma (barras normales, mayusculas en Windows) = misma huella."""
        if os.name != "nt":
            self.skipTest("normcase solo cambia la forma en Windows")
        first = self.token(done(self.PLAN))
        self.target = self.target.replace(os.sep, "/").upper()
        self.assertEqual(self.token(done(self.PLAN)), first)

    def unreadable(self, module, attr, kind, args):
        """(codigo, stderr, llamadas) de un apply con install.ps1 o el manifiesto en forma `kind`."""
        if kind == "dir":
            path = os.path.join(self.tmp, "as-dir")
            os.makedirs(path, exist_ok=True)
        elif kind == "missing":
            path = os.path.join(self.tmp, "no-such-file")
        else:
            path = os.path.join(self.tmp, "as-link")
            try:
                os.symlink(INSTALL, path)
            except (OSError, NotImplementedError, AttributeError):
                self.skipTest("no se puede crear un enlace simbolico sin privilegio")
        patch = mock.patch.object(module, attr, path)
        code, out, err, runner = self.go(args, done(self.PLAN), patches=(patch,), module=module)
        return code, out, err, runner

    def test_an_unreadable_install_script_or_manifest_aborts_apply_and_confirm(self):
        import sl_cli
        token = self.token(done(self.PLAN))
        for attr in ("INSTALL_SCRIPT", "MANIFEST_FILE"):
            for kind in ("dir", "missing", "link"):
                for args in (["apply"], ["apply", "--confirm", token]):
                    with self.subTest(attr=attr, kind=kind, confirm=len(args) == 3):
                        code, out, err, runner = self.unreadable(sl_cli, attr, kind, args)
                        self.assertEqual(code, 1)
                        self.assertEqual(runner.calls, [])
                        self.assertIn(sl_cli.MSG_FILES_UNREADABLE, err)
                        self.assertIsNone(TOKEN_RE.search(out + err))
                        self.assertNotIn("error inesperado", err)

    def test_mutants_that_hash_the_state_instead_of_aborting_die(self):
        """El verificador de comportamiento EJECUTADO contra el mutante: sin `required`, apply sigue y lanza."""
        for attr, old in (("MANIFEST_FILE", "_file_digest(MANIFEST_FILE, True)"),
                          ("INSTALL_SCRIPT", "_file_digest(INSTALL_SCRIPT, True)")):
            with self.subTest(attr=attr):
                mutant = load_variant(old, old.replace(", True", ""), 2)   # la global y la de proyecto
                code, _out, _err, runner = self.unreadable(mutant, attr, "dir", ["apply"])
                self.assertNotEqual(runner.calls, [], "el mutante no aborta: la prueba real lo detecta")

    def test_an_absent_state_is_still_valid(self):
        code, out, err, runner = self.go(["apply"], done(self.PLAN))
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(len(runner.calls), 1)

    def test_half_done_only_when_the_process_was_launched(self):
        token = self.token(done(self.PLAN))
        cases = ((uj.JobError("spawn"), False, MSG_JOB), (uj.JobArgError("path"), False, MSG_JOB),
                 (uj.JobError("argv"), False, MSG_JOB), (uj.JobError("env"), False, MSG_JOB),
                 (uj.JobError("job"), True, MSG_JOB), (done("p\n", timed_out=True), True, MSG_TIMED_OUT),
                 (done("p\n", truncated=True), True, MSG_TRUNCATED), (done("p\n", code=None), True, MSG_NO_CODE))
        for result, half, msg in cases:
            with self.subTest(result=str(result)[:50], half=half):
                code, _out, err, runner = self.go(["apply", "--confirm", token], result)
                self.assertEqual((code, len(runner.calls)), (1, 1))
                self.assertEqual(MSG_HALF_DONE in err, half)
                self.assertIn(msg, err)

    def test_the_documented_gaps_stay_in_the_docstring(self):
        import sl_cli
        doc = " ".join((sl_cli.__doc__ + (sl_cli._fingerprint.__doc__ or "")).split())
        for phrase in ("NO ata el destino instalado", "contenido de los archivos instalados", "exit 3",
                       "Ctrl+C", "codigo de salida propio"):
            self.assertIn(phrase, doc)


class HidingHome(FakeBase):
    """N7 / revision 1: HOME y USERPROFILE del entorno se ocultan como <home>; el separador de la regex es una o mas
    barras de cualquier tipo (mezcladas, duplicadas, normales)."""

    USER = "usuario-secreto-xyz"

    def warning(self, home, ps_home):
        target = self.real_target
        return ("aviso: la variable de entorno HOME (%s) difiere de $HOME de PowerShell (%s). Los hooks: de los agentes "
                "usan $HOME del shell que los lanza: un shell con HOME=%s correra %s/.claude/hooks/agent_guard.py y uno "
                "con $HOME=%s correra %s/.claude/hooks/agent_guard.py. Esta instalacion escribio en %s.\n"
                % (format_safe(home), format_safe(ps_home), format_safe(home), format_safe(home), format_safe(ps_home),
                   format_safe(ps_home), format_safe(target)))

    def env(self, home, ps_home):
        return mock.patch.dict(os.environ, {"HOME": home, "USERPROFILE": ps_home})

    def test_the_installer_warning_with_mixed_separators_and_another_home_leaks_nothing(self):
        home = os.path.join(self.tmp, "Users", self.USER)
        ps_home = os.path.join(self.tmp, "Users", "otro-" + self.USER)
        raw = self.warning(home, ps_home)
        mixed = (home + "/.claude/hooks/agent_guard.py", ps_home + "/.claude/hooks/agent_guard.py",
                 home.replace(os.sep, "/") + "/.claude", home.replace(os.sep, BS * 2) + BS * 2 + ".claude",
                 home.upper() + "/x", ps_home.replace(os.sep, "/").upper() + BS + "y")
        if os.name != "nt":
            mixed = mixed[:4]
        raw += "".join("ruta: %s\n" % m for m in mixed)
        with self.env(home, ps_home):
            code, out, err, _runner = self.go(["dryrun"], done(summary(), stderr=raw))
        self.assertEqual(code, 0, err)
        seen = (out + err).lower()
        for needle in (self.USER, self.tmp.lower(), self.tmp.lower().replace(os.sep, "/")):
            self.assertNotIn(needle, seen)
        self.assertNotIn(self.USER, seen)
        self.assertIn("<home>", err)
        self.assertIn("<destino>", err)
        self.assertIn("<home>/.claude/hooks/agent_guard.py", err)

    def test_the_hiding_is_safe_with_a_mixed_form_of_the_target_and_the_clone(self):
        target = self.real_target
        raw = "a %s\nb %s\nc %s\n" % (target.replace(os.sep, "/") + "/x", target + "/x", ROOT + "/tools")
        code, out, err, _runner = self.go(["dryrun"], done(raw + summary()))
        self.assertEqual(code, 0, err)
        self.assertIn("a <destino>/x", out)
        self.assertIn("b <destino>/x", out)
        self.assertIn("c <clon>/tools", out)

    def test_the_target_and_the_clone_win_over_home_when_they_are_inside_it(self):
        target = self.real_target
        raw = "t %s\nh %s\n" % (target + os.sep + "sub", self.tmp + os.sep + "otra")
        with self.env(self.tmp, self.tmp):
            code, out, err, _runner = self.go(["dryrun"], done(raw + summary()))
        self.assertEqual(code, 0, err)
        self.assertIn("t <destino>" + os.sep + "sub", out)
        self.assertIn("h <home>" + os.sep + "otra", out)

    def test_a_home_with_less_than_two_segments_hides_nothing(self):
        with self.env(os.sep + "x", os.sep):
            code, out, err, _runner = self.go(["dryrun"], done("ruta /x/y y \\x\\z\n" + summary()))
        self.assertEqual(code, 0, err)
        self.assertIn("ruta /x/y y \\x\\z", out)
        self.assertNotIn("<home>", out)

    def test_show_paths_keeps_the_home(self):
        home = os.path.join(self.tmp, "Users", self.USER)
        with self.env(home, home):
            code, out, _err, _runner = self.go(["--show-paths", "dryrun"], done("h %s\n" % home + summary()))
        self.assertIn(home, out)
        self.assertNotIn("<home>", out)

    def test_the_home_of_a_non_ascii_user_is_hidden_in_every_form(self):
        home = os.path.join(self.tmp, "Users", "Jos" + chr(0xe9) + "-" + self.USER)
        raw = "".join("h %s\n" % f for f in path_variants(home) + [format_safe(home) + "/.claude"])
        with self.env(home, home):
            code, out, err, _runner = self.go(["dryrun"], done(raw + summary()))
        self.assertEqual(code, 0, err)
        seen = out.lower()
        self.assertNotIn(self.USER, seen)
        self.assertNotIn("u00e9", seen)


class HideFailureBranch(FakeBase):
    """revision 2: si no se pueden ocultar las rutas, la salida no pasa (MSG_HIDE_FAILED)."""

    def outcome(self, module):
        target = self.real_target
        patch = mock.patch.object(module, "_path_forms", side_effect=RuntimeError("fallo"))
        code, out, err, _runner = self.go(["dryrun"], done("Destino: %s\n" % target + summary(), stderr="e " + target),
                                          patches=(patch,), module=module)
        return code, out + err, target

    def test_a_failure_hides_the_whole_output(self):
        import sl_cli
        code, text, target = self.outcome(sl_cli)
        self.assertEqual(code, 0)
        self.assertIn(sl_cli.MSG_HIDE_FAILED, text)
        self.assertNotIn(target.lower(), text.lower())
        self.assertNotIn("Destino:", text)
        self.assertNotIn("fallo", text)

    def test_the_mutant_that_returns_the_text_dies(self):
        mutant = load_variant("        return MSG_HIDE_FAILED\n", "        return text\n")
        _code, text, target = self.outcome(mutant)
        self.assertIn(target, text, "el mutante filtra la ruta: la prueba real lo detecta")

    def test_the_mutant_that_swallows_nothing_dies(self):
        mutant = load_variant("    except Exception:\n        return MSG_HIDE_FAILED\n",
                              "    except KeyError:\n        return MSG_HIDE_FAILED\n")
        code, text, _target = self.outcome(mutant)
        self.assertNotEqual(code, 0, "el mutante deja escapar la excepcion: la prueba real lo detecta")


class ChildEnvironment(FakeBase):
    """H8: los avisos de entorno de install.ps1 dependen de dos variables que job_env (UI) no pasa; sl_cli las suma, solo
    si existen, con el valor tal cual (el instalador nunca lo imprime)."""

    NAMES = ("CLAUDE_CODE_SUBAGENT_MODEL_FORCE", "CLAUDE_CODE_EFFORT_LEVEL")

    def test_the_names_reach_every_child_when_set(self):
        values = {self.NAMES[0]: "valor-uno-xyz", self.NAMES[1]: "valor-dos-xyz"}
        with mock.patch.dict(os.environ, values):
            token = self.token(done(summary(n=1)))
            runs = {"status": self.go(["status"], done(summary(n=1))), "dryrun": self.go(["dryrun"], done(summary())),
                    "apply": self.go(["apply"], done(summary(n=1))),
                    "confirm": self.go(["apply", "--confirm", token], done("ok\n"))}
        for label, (_code, out, err, runner) in runs.items():
            with self.subTest(command=label):
                env = runner.calls[0]["env"]
                for name, value in values.items():
                    self.assertEqual(env[name], value)
                self.assertNotIn("valor-uno-xyz", out + err)
                self.assertNotIn("valor-dos-xyz", out + err)
        self.assertNotIn(self.NAMES[0], us.job_env(), "la UI local no cambia")

    def test_the_loop_names_are_exactly_the_two_of_the_installer_warnings(self):
        import sl_cli
        self.assertEqual(sl_cli.ENV_EXTRA_NAMES, self.NAMES)

    def test_the_names_are_absent_when_unset_or_empty(self):
        with mock.patch.dict(os.environ, {self.NAMES[0]: ""}):
            os.environ.pop(self.NAMES[1], None)
            _code, _out, _err, runner = self.go(["dryrun"], done(summary()))
        env = runner.calls[0]["env"]
        for name in self.NAMES:
            self.assertNotIn(name, env)

    def test_nothing_else_is_added(self):
        hostile = {"PYTHONPATH": "x", "PSModulePath": "y", "BROWSER": "z", self.NAMES[0]: "1"}
        with mock.patch.dict(os.environ, hostile):
            _code, _out, _err, runner = self.go(["dryrun"], done(summary()))
            expected = dict(us.job_env())
            expected[self.NAMES[0]] = "1"
        self.assertEqual(runner.calls[0]["env"], expected)
        for name in ("PYTHONPATH", "PSModulePath", "BROWSER"):
            self.assertNotIn(name, runner.calls[0]["env"])


class RealDryrun(Base):
    """Caso 32 con Windows PowerShell real contra un destino temporal."""

    def setUp(self):
        if not POWERSHELL:
            self.skipTest(NO_POWERSHELL)
        super().setUp()

    def test_it_shows_the_plan_and_does_not_change_the_tree(self):
        write(os.path.join(self.target, CONFIG), canon({"level": 3}).decode("ascii"))
        before = tree_hash(self.target)
        code, out, err = self.cli("dryrun")
        self.assertEqual(code, 0, out + err)
        self.assertEqual(tree_hash(self.target), before)
        lines = out.splitlines()
        self.assertEqual(lines[0], "Alcance: global")
        self.assertEqual(lines[-1], "Instalador: codigo 0")
        self.assertIn("Nivel: 3 (synclayer-config.json)", lines)
        self.assertIn("Resumen: NUEVO=%d IGUAL=0 ACTUALIZAR=0 MODIFICADO=0 HUERFANO=0" % len(_PATHS), lines)
        self.assertEqual(self.cli("dryrun", "--global"), (code, out, err))
        self.assertEqual(tree_hash(self.target), before)

    def test_the_target_path_is_hidden_without_show_paths(self):
        code, out, err = self.cli("dryrun")
        self.assertEqual(code, 0)
        self.assertIn("Destino: <destino>", out)
        for needle in (self.target, ROOT, self.tmp):
            self.assertNotIn(needle.lower(), (out + err).lower())
        code, out, _err = self.cli("--show-paths", "dryrun")
        self.assertIn("Destino: " + self.target, out)

    def test_a_non_ascii_target_is_hidden_with_the_real_installer(self):
        """H6, caso real: el destino con e acentuada sale de install.ps1 como barra-u00e9; ni esa forma, ni la ruta, ni
        el nombre de usuario aparecen sin --show-paths."""
        self.target = os.path.join(self.tmp, "destino-Jos" + chr(0xe9))
        os.makedirs(self.target)
        target = ui_config.check_target(self.target, allow_user_dir=True)
        code, out, err = self.cli("--show-paths", "dryrun")
        self.assertEqual(code, 0, out + err)
        self.assertIn("Destino: " + format_safe(target), out, "la prueba exige que PowerShell imprima la forma escapada")
        code, out, err = self.cli("dryrun")
        self.assertEqual(code, 0, out + err)
        self.assertIn("Destino: <destino>", out)
        seen = (out + err).lower()
        for form in path_variants(target) + path_variants(self.tmp):
            self.assertNotIn(form.lower(), seen)
        self.assertNotIn("u00e9", seen)
        user = os.environ.get("USERNAME") or ""
        if len(user) >= 4 and user.lower() in self.tmp.lower():
            self.assertNotIn(user.lower(), seen)

    def test_the_environment_warnings_reach_the_user(self):
        """H8: con el nivel 1 a 4 y la variable definida, el aviso del instalador sale (y nunca el valor)."""
        write(os.path.join(self.target, CONFIG), canon({"level": 3}).decode("ascii"))
        for name in ("CLAUDE_CODE_SUBAGENT_MODEL_FORCE", "CLAUDE_CODE_EFFORT_LEVEL"):
            with self.subTest(name=name):
                for command in ("dryrun", "status"):
                    code, out, err = self.cli(command, env_extra={name: "valor-secreto-xyz"})
                    self.assertEqual(code, 0, out + err)
                    self.assertNotIn("valor-secreto-xyz", out + err)
                    if command == "dryrun":
                        self.assertIn("aviso: %s esta definida" % name, err)
        os.remove(os.path.join(self.target, CONFIG))
        code, out, err = self.cli("dryrun", env_extra={"CLAUDE_CODE_EFFORT_LEVEL": "valor-secreto-xyz"})
        self.assertNotIn("aviso:", err)

    def test_status_derives_the_pending_line_from_the_real_trial(self):
        code, out, _err = self.cli("status")
        self.assertEqual(code, 0)
        self.assertIn("Pendiente de aplicar (global): si", out.splitlines())


class RealApply(Base):
    """Casos 33 y 35 con PowerShell real contra un destino temporal (nunca el ~/.claude real)."""

    def setUp(self):
        if not POWERSHELL:
            self.skipTest(NO_POWERSHELL)
        super().setUp()

    def plan(self):
        code, out, err = self.cli("apply")
        self.assertEqual(code, 0, out + err)
        return TOKEN_RE.search(out).group(1), out

    def test_case33_apply_without_confirm_writes_nothing_and_prints_the_token(self):
        before = tree_hash(self.target)
        token, out = self.plan()
        self.assertEqual(tree_hash(self.target), before)
        self.assertEqual(before, {})
        self.assertRegex(token, r"^[0-9a-f]{12}$")
        self.assertEqual(out.splitlines()[0], "Alcance: global")
        self.assertIn("Instalador: codigo 0", out.splitlines())

    def test_case35_confirm_installs_and_the_second_time_everything_is_igual(self):
        token, _out = self.plan()
        code, out, err = self.cli("apply", "--confirm", token)
        self.assertEqual(code, 0, out + err)
        lines = out.splitlines()
        self.assertEqual((lines[0], lines[-1]), ("Alcance: global", "Instalador: codigo 0"))
        for role in ROLES:
            self.assertTrue(os.path.isfile(os.path.join(self.target, "agents", role + ".md")), role)
        self.assertTrue(os.path.isfile(os.path.join(self.target, "synclayer-manifest.json")))
        self.assertNotIn(self.target.lower(), (out + err).lower())
        installed = tree_hash(self.target)
        code, out, err = self.cli("status")
        self.assertIn("Pendiente de aplicar (global): no", out.splitlines())
        token2, out2 = self.plan()
        self.assertIn("Resumen: NUEVO=0 IGUAL=%d ACTUALIZAR=0 MODIFICADO=0 HUERFANO=0" % len(_PATHS),
                      out2.splitlines())
        self.assertEqual(tree_hash(self.target), installed)
        code, out, err = self.cli("apply", "--confirm", token2)
        self.assertEqual(code, 0, out + err)
        self.assertEqual(tree_hash(self.target), installed)

    def test_a_stale_or_wrong_token_installs_nothing(self):
        token, _out = self.plan()
        for bad in ("000000000000", token[:6] + "000000", TOKEN):
            with self.subTest(bad=bad):
                if bad == token:
                    continue
                code, out, err = self.cli("apply", "--confirm", bad)
                self.assertEqual(code, 1)
                self.assertIn(MSG_PLAN_CHANGED, err)
                self.assertEqual(tree_hash(self.target), {})
        write(os.path.join(self.target, CONFIG), canon({"level": 3}).decode("ascii"))
        before = tree_hash(self.target)
        code, _out, err = self.cli("apply", "--confirm", token)
        self.assertEqual(code, 1)
        self.assertIn(MSG_PLAN_CHANGED, err)
        self.assertEqual(tree_hash(self.target), before)

    def test_a_hand_edited_file_is_never_overwritten(self):
        token, _out = self.plan()
        self.assertEqual(self.cli("apply", "--confirm", token)[0], 0)
        victim = os.path.join(self.target, "agents", ROLE + ".md")
        with open(victim, "ab") as f:
            f.write(b"\nedicion a mano\n")
        before = tree_hash(self.target)
        code, out, err = self.cli("apply")
        self.assertEqual(code, 3, out + err)
        self.assertIn("Instalador: codigo 3", out.splitlines())
        self.assertIn("MODIFICADO", out)
        self.assertNotIn("--confirm", out + err)
        self.assertIn(MSG_NO_FORCE, err)
        code, out, err = self.cli("apply", "--confirm", "0123456789ab")
        self.assertEqual(code, 1)
        self.assertEqual(tree_hash(self.target), before)
        self.assertIn("Pendiente de aplicar (global): si", self.cli("status")[1].splitlines())

    def test_an_old_token_over_an_edited_destination_is_stopped_by_the_installer(self):
        """revision 3: la huella no ata el destino instalado ni sus archivos: tras editar un agente y borrar otro la huella
        sigue valiendo y se lanza; la proteccion es del instalador (exit 3, MODIFICADO, arbol intacto)."""
        token0, _out = self.plan()
        self.assertEqual(self.cli("apply", "--confirm", token0)[0], 0)
        token, _out = self.plan()
        with open(os.path.join(self.target, "agents", ROLE + ".md"), "ab") as f:
            f.write(b"\nedicion a mano\n")
        os.remove(os.path.join(self.target, "agents", OTHER_ROLE + ".md"))
        before = tree_hash(self.target)
        code, out, err = self.cli("apply", "--confirm", token)
        self.assertNotIn(MSG_PLAN_CHANGED, err, "la huella sigue valiendo")
        self.assertEqual(code, 3, out + err)
        self.assertIn("Instalador: codigo 3", out.splitlines())
        self.assertIn("MODIFICADO", out)
        self.assertIn(MSG_NO_FORCE, err)
        self.assertEqual(tree_hash(self.target), before)

    def test_a_different_home_is_hidden_with_the_real_installer(self):
        """N7: con HOME distinto de $HOME de PowerShell, el aviso de la instalacion real (solo sin -DryRun, en el Paso 10)
        nombra las dos carpetas; sin --show-paths ni el usuario ni ninguna de las dos rutas aparecen (<home>)."""
        user = "hogar-secreto-xyz"
        home_var = os.path.join(self.tmp, "Users", user)
        os.makedirs(home_var)
        env_extra = {"HOME": home_var, "USERPROFILE": self.home}
        args = ["--target", self.target]

        def apply_with(*flags):
            code, out, err = run(args + list(flags) + ["apply"], cwd=self.other, env_extra=env_extra)
            self.assertEqual(code, 0, out + err)
            token = TOKEN_RE.search(out).group(1)
            return run(args + list(flags) + ["apply", "--confirm", token], cwd=self.other, env_extra=env_extra)
        code, out, err = apply_with("--show-paths")
        self.assertEqual(code, 0, out + err)
        self.assertIn("aviso: la variable de entorno HOME", err, "la prueba exige que el instalador avise")
        self.assertIn(home_var, err)
        self.assertIn(self.home + "/.claude/hooks/agent_guard.py", err.replace(BS + "/", "/"))
        code, out, err = apply_with()
        self.assertEqual(code, 0, out + err)
        self.assertIn("aviso: la variable de entorno HOME", err)
        seen = (out + err).lower()
        self.assertNotIn(user, seen)
        self.assertNotIn(self.tmp.lower(), seen)
        self.assertNotIn(self.home.lower(), seen)
        self.assertNotIn(self.tmp.lower().replace(BS, "/"), seen.replace(BS, "/"))
        self.assertIn("<home>", err)
        real_user = os.environ.get("USERNAME") or ""
        if len(real_user) >= 4 and real_user.lower() in self.tmp.lower():
            self.assertNotIn(real_user.lower(), seen, "user leak")

    def test_global_gives_the_same_token(self):
        token, _out = self.plan()
        code, out, _err = self.cli("apply", "--global")
        self.assertEqual(code, 0)
        self.assertEqual(TOKEN_RE.search(out).group(1), token)


if __name__ == "__main__":
    unittest.main()
