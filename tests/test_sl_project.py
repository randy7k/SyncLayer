"""Pruebas del alcance de proyecto de tools/sl_cli.py, Fase 9 T2 (proyecto actual, nivel del proyecto y status con origen;
solo biblioteca estandar).

Fase 9, T3 (al final del archivo): dryrun y apply con alcance (P11), status con el ensayo del proyecto (P10 completo),
level --inherit (P12, P13), de punta a punta con PowerShell real (P14) y el unico codigo que borra (P15).

Casos del plan docs/plans/2026-12-01-fase9-nivel-por-proyecto.md, seccion 3.11: P8 (resolucion del proyecto), P9 (`level N`
escribe en el proyecto y nunca en la global; `level N --global` hace lo contrario) y la parte de P10 que no necesita el
ensayo (`status` y `level` con nivel efectivo y origen). Lo que depende del ensayo (copias K de 5, atrasadas, alias viejos,
copia editada, la linea del agente con guarda) es de T3. Cada prueba usa carpetas temporales con HOME y USERPROFILE temporales y nunca
toca ~/.claude ni este repositorio como proyecto. El archivo es ASCII y no lleva ningun nombre de agente como literal (salen
de names). Normaliza CRLF a LF al leer fuentes (core.autocrlf).
"""

import contextlib
import hashlib
import inspect
import io
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
sys.path.insert(0, HERE)
sys.path.insert(0, TOOLS)

import names as nm  # noqa: E402
import state_dest_ref as sdr  # noqa: E402
import test_sl_cli as tc  # noqa: E402
import ui_config  # noqa: E402

SCRIPT = tc.SCRIPT
CONFIG = "synclayer-config.json"
SECRET = "SECRETVALUE"
COPY_ROLES = [r for r in nm.LEVEL_ROLES if r not in nm.GUARDED]   # los tres que copia el modo proyecto (D21)
# los roles con guarda entre los modificables por nivel, en el orden en que `status` los imprime (el del manifiesto: alfabetico)
GUARD_ROLES = sorted(r for r in nm.LEVEL_ROLES if r in nm.GUARDED)


def guard_names(shown=None):
    """El texto entre parentesis de la linea `Agente con guarda (...)`: cada rol (o el alias instalado que se pase) en orden."""
    shown = shown or {}
    return ", ".join(shown.get(r, r) for r in GUARD_ROLES)
ROLES, _PATHS = ui_config.read_manifest()
BS = chr(92)


def read_lf(path):
    """Texto de un archivo con CRLF convertido a LF."""
    with open(path, "rb") as f:
        return f.read().decode("utf-8").replace("\r\n", "\n")


def source_lf():
    return read_lf(SCRIPT)


def read_bytes(path):
    with open(path, "rb") as f:
        return f.read()


def canon(data):
    return ui_config.serialize_config(data)


class Base(unittest.TestCase):
    """Un destino global, una carpeta personal y un proyecto con repositorio vacio, todo bajo un temporal."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="sl-proj-test-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.target = os.path.join(self.tmp, "dest")
        self.home = os.path.join(self.tmp, "home")
        self.work = os.path.join(self.tmp, "work")
        self.proj = os.path.join(self.tmp, "proj dir 'q' " + chr(0xE9) + chr(0xF1))
        for path in (self.target, self.home, self.work, os.path.join(self.proj, ".git"),
                     os.path.join(self.proj, "src", "deep")):
            os.makedirs(path)
        self.sub = os.path.join(self.proj, "src", "deep")
        self.claude = os.path.join(self.proj, ".claude")

    # ---- ejecucion ----
    def cli(self, *args, cwd="default", script=None):
        """Corre sl_cli con -I -B (subproceso). `cwd` es el valor de --cwd (None = sin --cwd; 'default' = la subcarpeta)."""
        full = ["--target", self.target]
        value = self.sub if cwd == "default" else cwd
        if value is not None:
            full += ["--cwd", value]
        return tc.run(full + list(args), cwd=self.work, home=self.home, script=script or SCRIPT)

    def main_in_process(self, module, args, cwd="default"):
        """Corre module.main en este proceso con HOME y USERPROFILE temporales; (codigo, stdout, stderr)."""
        full = ["--target", self.target]
        value = self.sub if cwd == "default" else cwd
        if value is not None:
            full += ["--cwd", value]
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.dict(os.environ, {"HOME": self.home, "USERPROFILE": self.home}), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = module.main(full + list(args))
        return code, out.getvalue(), err.getvalue()

    def snapshot(self):
        """Todo lo que no debe cambiar salvo lo que la prueba espera: destino global, carpeta personal y otra carpeta."""
        return {name: tc.tree_hash(getattr(self, name)) for name in ("target", "home", "work")}

    def make_link_dir(self, link, real):
        """Junction real (Windows) o enlace simbolico de carpeta; salta con motivo si no se puede."""
        os.makedirs(real, exist_ok=True)
        try:
            if os.name == "nt":
                import _winapi
                _winapi.CreateJunction(real, link)
            else:
                os.symlink(real, link, target_is_directory=True)
        except (ImportError, AttributeError, OSError, NotImplementedError) as exc:
            self.skipTest("no se pudo crear el enlace en el temporal: %s" % exc)
        self.addCleanup(self.remove_link, link)

    @staticmethod
    def remove_link(link):
        try:
            os.rmdir(link)
        except OSError:
            pass

    def write_project_state(self, level, roles=COPY_ROLES, copies=True, levels=None, dests=None):
        """Estado de proyecto sintetico con una entrada por rol y, si `copies`, los archivos (con el frontmatter de una
        copia: `name:` igual al nombre del archivo). Con `dests` ({rol: alias}) es de esquema 3."""
        levels = levels or {}
        dests = dests or {}
        entries = []
        for r in roles:
            entry = {"path": "agents/%s.md" % r, "sha256": "0" * 64, "written": "0" * 64, "level": levels.get(r, level)}
            if dests:
                entry["dest"] = "agents/%s.md" % dests.get(r, r)
            entries.append(entry)
        tc.write(os.path.join(self.claude, "synclayer-manifest.json"),
                 json.dumps({"schema": 3 if dests else 2, "algorithm": "sha256", "eol": "lf", "files": entries}))
        if copies:
            for r in roles:
                name = dests.get(r, r)
                tc.write(os.path.join(self.claude, "agents", name + ".md"), "---\nname: %s\n---\nx\n" % name)


# ---------------------------------------------------------------------------------------------------------------
# P8: resolucion del proyecto actual
# ---------------------------------------------------------------------------------------------------------------

class ProjectResolution(Base):
    """P8, de punta a punta con la funcion pura (`_resolve_project`) y con la CLI real."""

    def resolve(self, cwd, target=None):
        import sl_cli
        with mock.patch.dict(os.environ, {"HOME": self.home, "USERPROFILE": self.home}):
            return sl_cli._resolve_project(cwd, self.target if target is None else target)

    def assertResolves(self, cwd, expected):
        root, reason = self.resolve(cwd)
        self.assertEqual((root, reason), (expected, None))

    def assertRejects(self, cwd, reason, target=None):
        root, got = self.resolve(cwd, target)
        self.assertEqual((root, got), (None, reason))

    def test_git_root_from_a_subfolder(self):
        self.assertResolves(self.sub, self.proj)
        self.assertResolves(self.proj, self.proj)

    def test_git_as_a_file_is_a_worktree_or_submodule(self):
        other = os.path.join(self.tmp, "worktree")
        tc.write(os.path.join(other, ".git"), "gitdir: elsewhere\n")
        os.makedirs(os.path.join(other, "a", "b"))
        self.assertResolves(os.path.join(other, "a", "b"), other)

    def test_without_git_the_cwd_itself_is_the_project(self):
        plain = os.path.join(self.tmp, "plain", "inner")
        os.makedirs(plain)
        self.assertResolves(plain, plain)

    def test_the_innermost_repository_wins(self):
        inner = os.path.join(self.proj, "vendor", "lib")
        os.makedirs(os.path.join(inner, ".git"))
        os.makedirs(os.path.join(inner, "x"))
        self.assertResolves(os.path.join(inner, "x"), inner)

    def test_awkward_names_arrive_intact(self):
        for name in ("a b", "it's", chr(0xF1) + chr(0x4E2D), "q" + chr(0x1F600)):
            with self.subTest(name=name):
                folder = os.path.join(self.tmp, name)
                os.makedirs(folder)
                self.assertResolves(folder, folder)

    def test_a_project_below_the_personal_folder_is_fine(self):
        inside = os.path.join(self.home, "work", "proj")
        os.makedirs(inside)
        self.assertResolves(inside, inside)

    def test_rejects_the_personal_folder_and_what_contains_it(self):
        self.assertRejects(self.home, "personal")
        self.assertRejects(self.tmp, "personal")   # contiene a la carpeta personal

    def test_rejects_the_target_and_what_contains_it_or_is_inside_it(self):
        inside = os.path.join(self.target, "sub")
        os.makedirs(inside)
        self.assertRejects(self.target, "target")
        self.assertRejects(inside, "target")
        # el destino dentro del proyecto (el proyecto lo contiene)
        nested_target = os.path.join(self.proj, "dest")
        os.makedirs(nested_target)
        self.assertRejects(self.proj, "target", target=nested_target)
        # el destino es la .claude del proyecto
        os.makedirs(self.claude)
        self.assertRejects(self.proj, "target", target=self.claude)

    def test_rejects_a_git_root_that_is_the_personal_folder(self):
        os.makedirs(os.path.join(self.home, ".git"))
        deeper = os.path.join(self.home, "x", "y")
        os.makedirs(deeper)
        self.assertRejects(deeper, "personal")

    def test_rejects_a_drive_root(self):
        anchor = os.path.splitdrive(self.tmp)[0] + BS if os.name == "nt" else "/"
        self.assertRejects(anchor, "root")

    def test_rejects_non_resolvable_values_without_touching_the_disk(self):
        bad = ["relative", "." + BS + "x", "..", self.proj + BS + ".." + BS + "x", "a" + chr(1), ""]
        if os.name == "nt":
            bad += [BS * 2 + "server" + BS + "share" + BS + "x", BS * 2 + "?" + BS + "C:" + BS + "x",
                    "C:rel", self.proj + ":stream", "//server/share/x"]
        for value in bad:
            with self.subTest(value=value):
                self.assertRejects(value, "bad_dir")
        self.assertRejects(None, "no_dir")
        self.assertRejects(5, "bad_dir")

    def test_rejects_missing_and_files(self):
        self.assertRejects(os.path.join(self.tmp, "nope"), "missing")
        tc.write(os.path.join(self.tmp, "afile"), "x")
        self.assertRejects(os.path.join(self.tmp, "afile"), "missing")

    def test_rejects_links_in_the_chain(self):
        real = os.path.join(self.tmp, "real")
        link = os.path.join(self.tmp, "lnk")
        self.make_link_dir(link, real)
        self.assertRejects(link, "link")
        os.makedirs(os.path.join(real, "inner"))
        self.assertRejects(os.path.join(link, "inner"), "link")   # una carpeta superior es un enlace

    def test_rejects_a_link_between_the_cwd_and_the_git_root(self):
        real = os.path.join(self.tmp, "elsewhere")
        link = os.path.join(self.proj, "linked")
        self.make_link_dir(link, real)
        self.assertRejects(link, "link")

    def test_rejects_claude_and_agents_that_are_not_plain_folders(self):
        real = os.path.join(self.tmp, "real-claude")
        self.make_link_dir(self.claude, real)
        self.assertRejects(self.proj, "link")
        os.rmdir(self.claude)
        os.makedirs(self.claude)
        self.make_link_dir(os.path.join(self.claude, "agents"), os.path.join(self.tmp, "real-agents"))
        self.assertRejects(self.proj, "link")

    def test_rejects_claude_that_is_a_file(self):
        tc.write(self.claude, "x")
        self.assertRejects(self.proj, "link")

    def test_rejects_a_claude_that_looks_like_a_global_install(self):
        for mark in ("synclayer-source.json", "hooks/agent_guard.py", "rules/agentes.md"):
            with self.subTest(mark=mark):
                shutil.rmtree(self.claude, True)
                tc.write(os.path.join(self.claude, *mark.split("/")), "x")
                self.assertRejects(self.proj, "global_marks")

    @unittest.skipUnless(os.name == "nt", "los nombres cortos son de Windows")
    def test_rejects_short_name_shaped_components(self):
        odd = os.path.join(self.tmp, "PROJEC~1")
        os.makedirs(odd)
        self.assertRejects(odd, "odd_name")

    def test_the_messages_are_fixed_and_never_echo_the_value(self):
        import sl_cli
        for reason in ("no_dir", "bad_dir", "missing", "link", "root", "odd_name", "personal", "target", "global_marks"):
            self.assertIn(reason, sl_cli.PROJECT_MESSAGES)
        code, out, err = self.cli("level", "3", cwd=os.path.join(self.tmp, SECRET))
        self.assertEqual((code, out), (1, ""))
        self.assertNotIn(SECRET, err)
        self.assertNotIn(self.tmp, err)

    def test_nothing_is_written_by_a_rejected_resolution(self):
        before = self.snapshot()
        proj_before = tc.tree_hash(self.proj)
        for cwd in (self.home, self.target, None, os.path.join(self.tmp, "nope")):
            with self.subTest(cwd=cwd):
                code, _out, _err = self.cli("level", "3", cwd=cwd)
                self.assertEqual(code, 1)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(tc.tree_hash(self.proj), proj_before)


# ---------------------------------------------------------------------------------------------------------------
# P9: level N de proyecto
# ---------------------------------------------------------------------------------------------------------------

class LevelOfTheProject(Base):
    def test_level_5_writes_only_the_project_config_and_creates_claude(self):
        before = self.snapshot()
        code, out, err = self.cli("level", "5")
        self.assertEqual((code, err), (0, ""))
        lines = out.splitlines()
        self.assertEqual(lines[0], "Alcance: proyecto " + self.proj)
        self.assertEqual(lines[1], "Cambiado: level = 5 (proyecto)")
        self.assertTrue(lines[2].startswith("Pendiente de aplicar (proyecto): "), out)
        self.assertTrue(lines[3].startswith("Aviso: la configuracion del proyecto"), out)
        self.assertIn("versionarse", lines[3])
        self.assertIn("decide si", lines[3])
        self.assertEqual(len(lines), 4)
        self.assertEqual(os.listdir(self.claude), [CONFIG])
        self.assertEqual(read_bytes(os.path.join(self.claude, CONFIG)), canon({"level": 5}))
        self.assertEqual(self.snapshot(), before)   # la global, la carpeta personal y otra carpeta: intactas

    def test_level_5_global_does_the_opposite(self):
        before_proj = tc.tree_hash(self.proj)
        code, out, err = self.cli("level", "5", "--global")
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(out.splitlines()[0], "Alcance: global")
        self.assertEqual(os.listdir(self.target), [CONFIG])
        self.assertEqual(tc.tree_hash(self.proj), before_proj)
        self.assertFalse(os.path.exists(self.claude))

    def test_an_existing_claude_keeps_its_other_files(self):
        tc.write(os.path.join(self.claude, "settings.json"), "{}\n")
        tc.write(os.path.join(self.claude, "agents", "mine.md"), "mine\n")
        before = tc.tree_hash(self.claude)
        self.assertEqual(self.cli("level", "2")[0], 0)
        after = tc.tree_hash(self.claude)
        self.assertEqual({k: v for k, v in after.items() if k != CONFIG}, before)
        self.assertEqual(read_bytes(os.path.join(self.claude, CONFIG)), canon({"level": 2}))

    def test_changing_the_level_replaces_the_value_and_the_same_value_writes_nothing(self):
        self.assertEqual(self.cli("level", "3")[0], 0)
        cfg = os.path.join(self.claude, CONFIG)
        self.assertEqual(read_bytes(cfg), canon({"level": 3}))
        stamp = os.lstat(cfg).st_mtime_ns
        code, out, err = self.cli("level", "3")
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(out, "Alcance: proyecto " + self.proj + "\nSin cambios: level ya era 3 en el proyecto\n")
        self.assertEqual(os.lstat(cfg).st_mtime_ns, stamp)
        self.assertEqual(self.cli("level", "4")[0], 0)
        self.assertEqual(read_bytes(cfg), canon({"level": 4}))
        self.assertEqual(sorted(os.listdir(self.claude)), [CONFIG])   # ningun temporal

    def test_the_global_config_is_not_read_or_changed_by_a_project_write(self):
        tc.write(os.path.join(self.target, CONFIG), tc.canon({"level": 2, "plans_dir": "notas/planes"}).decode("ascii"))
        before = tc.tree_hash(self.target)
        self.assertEqual(self.cli("level", "5")[0], 0)
        self.assertEqual(tc.tree_hash(self.target), before)

    def test_without_a_resolvable_project_it_exits_1_and_never_falls_back_to_the_global(self):
        before = self.snapshot()
        for cwd, needle in ((None, "no se indico"), (self.home, "carpeta personal"), (self.target, "carpeta de destino"),
                            (os.path.join(self.tmp, "nope"), "no existe")):
            with self.subTest(cwd=cwd):
                code, out, err = self.cli("level", "5", cwd=cwd)
                self.assertEqual((code, out), (1, ""))
                self.assertIn(needle, err)
                self.assertTrue(err.endswith(". Para la global, el usuario escribe /sl-level N --global\n"), err)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(os.listdir(self.target), [])

    def test_dash_in_the_project_is_refused_and_points_to_inherit(self):
        self.assertEqual(self.cli("level", "3")[0], 0)
        before = tc.tree_hash(self.proj)
        code, out, err = self.cli("level", "-")
        self.assertEqual((code, out), (1, ""))
        self.assertIn("--inherit", err)
        self.assertEqual(tc.tree_hash(self.proj), before)
        # tampoco sin proyecto: el rechazo no depende del cwd
        self.assertEqual(self.cli("level", "-", cwd=None)[:2], (1, ""))

    def test_an_invalid_project_config_is_never_replaced(self):
        cfg = os.path.join(self.claude, CONFIG)
        bodies = ("{" + SECRET, "", "[1]", '{"level": 9}', '{"level": 3, "%s": 1}' % SECRET, '{"level": 3, "level": 4}',
                  '{"aliases": {"%s": "zeta-x"}}' % nm.ROLES[0], '{"level": 3, "aliases": {"%s": "zeta-x"}}' % nm.ROLES[0],
                  '{"level": 3, "plans_dir": "notas/planes"}', '{"plans_dir": "notas/planes"}', "{}",
                  '{"level": "__type' + SECRET + '"}')
        for body in bodies:
            with self.subTest(body=body):
                tc.write(cfg, body)
                before = tc.tree_hash(self.proj)
                code, out, err = self.cli("level", "5")
                self.assertEqual((code, out), (1, "Alcance: proyecto " + self.proj + "\n"))
                self.assertIn("configuracion del proyecto no valida", err)
                self.assertNotIn("UI local", err)
                self.assertNotIn(SECRET, out + err)
                self.assertEqual(tc.tree_hash(self.proj), before)
                self.assertEqual(self.snapshot()["target"], {})

    def test_project_keys_are_invalid_with_a_fixed_reason(self):
        tc.write(os.path.join(self.claude, CONFIG), '{"level": 3, "plans_dir": "notas/planes"}')
        code, _out, err = self.cli("level", "5")
        self.assertEqual(code, 1)
        self.assertIn("aliases y plans_dir solo se configuran en la global", err)

    def test_a_config_that_is_a_folder_or_a_link_is_refused(self):
        os.makedirs(os.path.join(self.claude, CONFIG))
        code, out, _err = self.cli("level", "5")
        self.assertEqual((code, out), (1, "Alcance: proyecto " + self.proj + "\n"))   # invalido (not_file): no se escribe
        shutil.rmtree(os.path.join(self.claude, CONFIG))
        real = os.path.join(self.tmp, "elsewhere.json")
        tc.write(real, '{"level": 1}\n')
        try:
            os.symlink(real, os.path.join(self.claude, CONFIG))
        except (OSError, NotImplementedError):
            return   # sin privilegio de enlace simbolico: solo la parte de carpeta
        self.addCleanup(os.unlink, os.path.join(self.claude, CONFIG))
        code, _out, _err = self.cli("level", "5")
        self.assertEqual(code, 1)
        self.assertEqual(read_bytes(real), b'{"level": 1}\n')

    def test_a_config_with_two_hard_links_is_refused(self):
        cfg = os.path.join(self.claude, CONFIG)
        tc.write(cfg, canon({"level": 3}).decode("ascii"))
        twin = os.path.join(self.tmp, "twin.json")
        try:
            os.link(cfg, twin)
        except OSError:
            self.skipTest("no se pudo crear el enlace duro")
        code, _out, _err = self.cli("level", "5")
        self.assertEqual(code, 1)
        self.assertEqual(read_bytes(cfg), canon({"level": 3}))

    def test_a_project_that_is_a_global_install_is_refused(self):
        tc.write(os.path.join(self.claude, "synclayer-source.json"), "x")
        before = tc.tree_hash(self.proj)
        code, out, err = self.cli("level", "5")
        self.assertEqual((code, out), (1, ""))
        self.assertIn("instalacion global", err)
        self.assertEqual(tc.tree_hash(self.proj), before)

    def test_a_non_ascii_awkward_path_is_printed_escaped_and_intact(self):
        odd = os.path.join(self.tmp, "p" + chr(0x200B) + chr(0x202E) + "q")
        try:
            os.makedirs(odd)
        except OSError:
            self.skipTest("el sistema no admite el nombre")
        code, out, err = self.cli("level", "4", cwd=odd)
        self.assertEqual((code, err), (0, ""))
        self.assertIn("Alcance: proyecto " + os.path.join(self.tmp, "p<U+200B><U+202E>q"), out)
        self.assertNotIn(chr(0x200B), out)
        self.assertNotIn(chr(0x202E), out)
        self.assertEqual(read_bytes(os.path.join(odd, ".claude", CONFIG)), canon({"level": 4}))

    def test_the_project_path_is_the_only_path_printed(self):
        code, out, err = self.cli("level", "5")
        text = (out + err).lower()
        for other in (self.target, self.home, self.work, ROOT):
            self.assertNotIn(other.lower(), text)


class LevelInvariants:
    """Las invariantes de P9 como una funcion que recibe un modulo sl_cli (el real o un MUTANTE): lista vacia = correcto."""

    def __init__(self, case):
        self.case = case

    def problems(self, module):
        case = self.case
        problems = []
        before = case.snapshot()
        code, _out, _err = case.main_in_process(module, ["level", "5"])
        cfg = os.path.join(case.claude, CONFIG)
        if code != 0 or not os.path.isfile(cfg) or read_bytes(cfg) != canon({"level": 5}):
            problems.append("project-not-written")
        if case.snapshot() != before:
            problems.append("global-or-other-touched")
        shutil.rmtree(case.claude, True)
        code, _out, _err = case.main_in_process(module, ["level", "5"], cwd=None)
        if code != 1 or case.snapshot() != before:
            problems.append("no-project-fell-back")
        code, _out, _err = case.main_in_process(module, ["level", "5", "--global"])
        if code != 0 or read_bytes(os.path.join(case.target, CONFIG)) != canon({"level": 5}) or \
                os.path.exists(case.claude):
            problems.append("global-flag-broken")
        return problems


class LevelMutation(Base):
    """Control de mutacion: las pruebas de comportamiento de P9 fallan contra cada mutante."""

    def reset(self):
        shutil.rmtree(self.claude, True)
        for name in os.listdir(self.target):
            path = os.path.join(self.target, name)
            if os.path.isdir(path):
                shutil.rmtree(path)
            else:
                os.unlink(path)

    def test_the_real_module_has_no_problems(self):
        import sl_cli
        self.assertEqual(LevelInvariants(self).problems(sl_cli), [])

    def test_mutants_are_detected(self):
        mutants = {
            "project-write-goes-to-the-global": ("_commit(claude, pread, data,", "_commit(target, pread, data,", 1),
            "project-branch-removed": ("if args.value is not None and not args.is_global:", "if False:", 1),
            "no-project-falls-back-to-the-destination-folder":
                ('        _say(PROJECT_MESSAGES[reason] + MSG_PROJECT_HINT, sys.stderr)\n        return 1\n'
                 '    _say("Alcance: proyecto %s" % visible_escapes(root))\n',
                 '        root = target\n    _say("Alcance: proyecto %s" % visible_escapes(root))\n', 1),
        }
        for name, (old, new, count) in mutants.items():
            with self.subTest(mutant=name):
                module = tc.load_variant(old, new, count)
                self.reset()
                problems = LevelInvariants(self).problems(module)
                self.assertNotEqual(problems, [], name)
                self.reset()


class AuditedProjectWrites(Base):
    """Garantia de comportamiento con el hook de eventos del interprete (ver AUDIT_WRAPPER de test_sl_cli)."""

    def audit(self, args, cwd=None):
        wrapper = os.path.join(self.tmp, "audit_wrapper.py")
        tc.write(wrapper, tc.AUDIT_WRAPPER)
        env = dict(os.environ)
        env["HOME"] = self.home
        env["USERPROFILE"] = self.home
        import subprocess
        full = ["--target", self.target, "--cwd", self.sub if cwd is None else cwd] + list(args)
        proc = subprocess.run([sys.executable, "-I", "-B", wrapper, SCRIPT] + full, cwd=self.work, env=env,
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120)
        lines = proc.stderr.decode("utf-8").splitlines()
        marks = [l for l in lines if l.startswith(tc.AUDIT_MARK)]
        self.assertEqual(len(marks), 1, lines)
        events = json.loads(marks[0][len(tc.AUDIT_MARK):])
        return proc.returncode, proc.stdout.decode("utf-8"), events

    def norm(self, path):
        return os.path.normcase(os.path.abspath(path))

    def test_a_project_write_creates_claude_then_the_temporary_then_replaces_it(self):
        code, out, events = self.audit(["level", "3"])
        self.assertEqual(code, 0, out)
        self.assertEqual([e[0] for e in events], ["os.mkdir", "open", "os.rename"], events)
        mkdir, opened, renamed = events
        self.assertEqual(self.norm(mkdir[1]), self.norm(self.claude))
        for path in (opened[1], renamed[1], renamed[2]):
            self.assertEqual(self.norm(os.path.dirname(path)), self.norm(self.claude), events)
        self.assertIsNotNone(re.match(r"^\.synclayer-config\.json\.[0-9a-f]+\.tmp$", os.path.basename(opened[1])))
        self.assertEqual(os.path.basename(renamed[2]), CONFIG)

    def test_with_claude_present_there_is_no_mkdir(self):
        os.makedirs(self.claude)
        code, _out, events = self.audit(["level", "3"])
        self.assertEqual(code, 0)
        self.assertEqual([e[0] for e in events], ["open", "os.rename"], events)

    def test_read_only_forms_refusals_and_no_ops_have_no_events(self):
        self.assertEqual(self.cli("level", "3")[0], 0)
        for form in (["level"], ["level", "3"], ["level", "-"], ["level", "--inherit"]):
            with self.subTest(form=form):
                code, _out, events = self.audit(form)
                self.assertIn(code, (0, 1))
                self.assertEqual(events, [])
        for cwd in (self.home, self.target):
            code, _out, events = self.audit(["level", "4"], cwd=cwd)
            self.assertEqual((code, events), (1, []))
        shutil.rmtree(self.claude)
        for form in (["level"],):
            code, _out, events = self.audit(form)
            self.assertEqual((code, events), (0, []))

    def test_level_forms_start_no_process_at_all(self):
        """Ningun evento subprocess.Popen (ni git ni nada) en `level`, `level 3` y `level 3 --global`."""
        for form in (["level"], ["level", "3"], ["level", "3", "--global"]):
            with self.subTest(form=form):
                code, _out, events = self.audit(form)
                self.assertEqual(code, 0)
                self.assertEqual([e for e in events if e[0].startswith(("subprocess", "os.system", "os.exec",
                                                                         "os.spawn", "os.startfile"))], [])

    def test_the_global_write_does_not_create_folders(self):
        code, _out, events = self.audit(["level", "3", "--global"])
        self.assertEqual(code, 0)
        self.assertEqual([e[0] for e in events], ["open", "os.rename"], events)
        for event in events:
            self.assertEqual(self.norm(os.path.dirname(event[1])), self.norm(self.target))


# ---------------------------------------------------------------------------------------------------------------
# P10 (la parte sin ensayo): level y status con efectivo y origen
# ---------------------------------------------------------------------------------------------------------------

def line_of(out, prefix):
    found = [l for l in out.splitlines() if l.startswith(prefix)]
    assert len(found) == 1, (prefix, out)
    return found[0][len(prefix):]


PROJECT_ORIGIN = "(origen: proyecto, sin verificar: no se compara con lo escrito)"
FOREIGN = "Agente del proyecto que no es de SyncLayer y reemplaza al global: "
NO_STATE = "Configuracion del proyecto sin estado del proyecto: puede venir del repositorio"
EFFECTIVE = "Nivel de SyncLayer efectivo aqui: "
GLOBAL_CONFIGURED = "Nivel de SyncLayer global configurado: "
GLOBAL_INSTALLED = "Nivel de SyncLayer global instalado: "
PROJECT_CONFIGURED = "Nivel de SyncLayer del proyecto configurado: "
PROJECT_INSTALLED = "Nivel de SyncLayer del proyecto instalado: "


class LevelAndStatusWithOrigin(Base):
    def global_installed(self, level):
        tc.write_state(self.target, level)
        tc.write_agents(self.target)

    def status(self, cwd="default"):
        """`status` en este proceso con el ensayo (PowerShell) sustituido: lo que se prueba aqui son las lineas de nivel."""
        import sl_cli
        unknown = "no se pudo determinar"
        with mock.patch.object(sl_cli, "_pending", return_value=unknown),                 mock.patch.object(sl_cli, "_project_status", return_value=(unknown, unknown)):
            code, out, err = self.main_in_process(sl_cli, ["status"], cwd=cwd)
        self.assertEqual((code, err), (0, ""), out)
        return out

    def level(self, **kw):
        return self.cli("level", **kw)

    def test_project_without_its_own_level_has_origin_global(self):
        self.global_installed(4)
        out = self.status()
        self.assertEqual(line_of(out, "Proyecto: "), self.proj)
        self.assertEqual(line_of(out, EFFECTIVE), "4 (origen: global)")
        self.assertEqual(line_of(out, GLOBAL_INSTALLED), "4")
        self.assertEqual(line_of(out, PROJECT_CONFIGURED), "no tiene (hereda la global)")
        self.assertEqual(line_of(out, PROJECT_INSTALLED), "sin copias")
        code, out, err = self.level()
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(line_of(out, EFFECTIVE), "4 (origen: global)")
        self.assertEqual(line_of(out, PROJECT_CONFIGURED), "no tiene (hereda la global)")
        self.assertIn(GLOBAL_CONFIGURED, out)

    def test_own_level_not_applied_does_not_count_as_effective(self):
        self.global_installed(4)
        self.assertEqual(self.cli("level", "2")[0], 0)
        out = self.status()
        self.assertEqual(line_of(out, PROJECT_CONFIGURED), "2 (synclayer-config.json del proyecto)")
        self.assertEqual(line_of(out, PROJECT_INSTALLED), "sin copias")
        self.assertEqual(line_of(out, EFFECTIVE), "4 (origen: global)")
        code, out, _err = self.level()
        self.assertEqual(code, 0)
        self.assertEqual(line_of(out, EFFECTIVE), "4 (origen: global)")
        self.assertEqual(line_of(out, PROJECT_CONFIGURED), "2 (synclayer-config.json del proyecto)")

    def test_applied_has_origin_project_and_a_later_global_change_does_not_move_it(self):
        self.global_installed(4)
        self.assertEqual(self.cli("level", "5")[0], 0)
        self.write_project_state(5)
        out = self.status()
        self.assertEqual(line_of(out, EFFECTIVE), "5 " + PROJECT_ORIGIN)
        self.assertEqual(line_of(out, PROJECT_INSTALLED), "5")
        self.assertEqual(line_of(out, GLOBAL_INSTALLED), "4")
        # la global cambia despues: el efectivo del proyecto no cambia
        self.global_installed(1)
        out = self.status()
        self.assertEqual(line_of(out, EFFECTIVE), "5 " + PROJECT_ORIGIN)
        self.assertEqual(line_of(out, GLOBAL_INSTALLED), "1")
        code, out, _err = self.level()
        self.assertEqual(line_of(out, EFFECTIVE), "5 " + PROJECT_ORIGIN)

    def test_mixed_levels_in_the_project_state(self):
        self.write_project_state(5, levels={COPY_ROLES[0]: 3})
        out = self.status()
        self.assertEqual(line_of(out, EFFECTIVE), "mezclado " + PROJECT_ORIGIN)
        self.assertEqual(line_of(out, PROJECT_INSTALLED), "mezclado")

    def test_a_state_without_any_copy_on_disk_is_not_applied(self):
        self.global_installed(4)
        self.write_project_state(5, copies=False)
        out = self.status()
        self.assertEqual(line_of(out, PROJECT_INSTALLED), "sin copias")
        self.assertEqual(line_of(out, EFFECTIVE), "4 (origen: global)")

    def test_a_valid_state_without_copies_and_without_project_config_has_no_own_level(self):
        import sl_cli
        self.global_installed(4)
        self.write_project_state(5, copies=False)
        out = self.status()
        self.assertEqual(line_of(out, "Copias del proyecto: "),
                         "0 de %d al dia (el proyecto no tiene nivel propio)" % len(COPY_ROLES))
        self.assertNotIn(sl_cli.MSG_STATE_NO_COPIES, out.splitlines())
        self.assertNotIn(NO_STATE, out.splitlines())

    def test_a_copy_that_is_a_link_is_not_a_copy(self):
        self.global_installed(4)
        self.write_project_state(5, copies=False)
        real = os.path.join(self.tmp, "real.md")
        tc.write(real, "x\n")
        os.makedirs(os.path.join(self.claude, "agents"))
        try:
            os.symlink(real, os.path.join(self.claude, "agents", COPY_ROLES[0] + ".md"))
        except (OSError, NotImplementedError):
            self.skipTest("sin privilegio de enlace simbolico")
        self.addCleanup(os.unlink, os.path.join(self.claude, "agents", COPY_ROLES[0] + ".md"))
        out = self.status()
        self.assertEqual(line_of(out, PROJECT_INSTALLED), "sin copias")

    def test_hostile_project_states_are_unknown_not_trusted(self):
        self.global_installed(4)
        hostile = {
            "not json": "not json {",
            "list": "[]",
            "schema 99": '{"schema": 99, "files": []}',
            "dest escape": json.dumps({"schema": 3, "files": [{"path": "agents/%s.md" % COPY_ROLES[0], "sha256": "0" * 64,
                                                               "written": "0" * 64, "level": 5,
                                                               "dest": "../../%s" % SECRET}]}),
            "device name": json.dumps({"schema": 3, "files": [{"path": "agents/%s.md" % COPY_ROLES[0], "sha256": "0" * 64,
                                                               "written": "0" * 64, "level": 5,
                                                               "dest": "agents/con.md"}]}),
            "level out of range": json.dumps({"schema": 2, "files": [{"path": "agents/%s.md" % COPY_ROLES[0],
                                                                      "sha256": "0" * 64, "written": "0" * 64,
                                                                      "level": 9}]}),
        }
        for label, body in hostile.items():
            with self.subTest(state=label):
                tc.write(os.path.join(self.claude, "synclayer-manifest.json"), body)
                before = tc.tree_hash(self.proj)
                out = self.status()
                self.assertEqual(line_of(out, PROJECT_INSTALLED), "desconocido (estado del proyecto no valido)")
                self.assertEqual(line_of(out, EFFECTIVE), "desconocido (estado del proyecto no valido)")
                self.assertNotIn(SECRET, out)
                self.assertEqual(tc.tree_hash(self.proj), before)

    def test_an_oversized_project_state_is_unknown(self):
        self.write_project_state(5)
        with open(os.path.join(self.claude, "synclayer-manifest.json"), "ab") as f:
            f.write(b" " * 70000)
        out = self.status()
        self.assertEqual(line_of(out, PROJECT_INSTALLED), "desconocido (estado del proyecto no valido)")

    def test_a_project_that_cannot_be_resolved_is_undetermined(self):
        self.global_installed(4)
        for cwd, reason in ((None, "no se indico el directorio de trabajo"), (self.home, "carpeta personal"),
                            (self.target, "carpeta de destino")):
            with self.subTest(cwd=cwd):
                out = self.status(cwd=cwd)
                self.assertTrue(line_of(out, "Proyecto: no determinado (").endswith(")"))
                self.assertIn(reason, line_of(out, "Proyecto: no determinado ("))
                self.assertEqual(line_of(out, EFFECTIVE), "desconocido (proyecto no determinado)")
                self.assertEqual(line_of(out, PROJECT_CONFIGURED), "desconocido (proyecto no determinado)")
                self.assertEqual(line_of(out, PROJECT_INSTALLED), "desconocido (proyecto no determinado)")
                self.assertEqual(line_of(out, GLOBAL_INSTALLED), "4")

    def test_an_invalid_project_config_is_reported_without_echo_and_level_exits_1(self):
        cfg = os.path.join(self.claude, CONFIG)
        for body, shown in (("{" + SECRET, "configuracion no valida: bad_json"),
                            ('{"level": 3, "plans_dir": "notas/planes"}',
                             "configuracion no valida: aliases y plans_dir solo se configuran en la global"),
                            ("{}", "configuracion no valida: falta level")):
            with self.subTest(body=body):
                tc.write(cfg, body)
                out = self.status()
                self.assertEqual(line_of(out, PROJECT_CONFIGURED), shown)
                code, lout, err = self.level()
                self.assertEqual((code, err), (1, ""))
                self.assertEqual(line_of(lout, PROJECT_CONFIGURED), shown)
                self.assertNotIn(SECRET, out + lout)

    def test_status_and_level_never_write(self):
        self.global_installed(4)
        self.write_project_state(5)
        tc.write(os.path.join(self.claude, CONFIG), canon({"level": 5}).decode("ascii"))
        before = (self.snapshot(), tc.tree_hash(self.proj))
        for cwd in ("default", None, self.home):
            with self.subTest(cwd=cwd):
                self.status(cwd=cwd)
                self.cli("level", cwd=cwd)
        self.assertEqual((self.snapshot(), tc.tree_hash(self.proj)), before)

    def foreign_file(self, name, body=None, filename=None):
        tc.write(os.path.join(self.claude, "agents", (filename or name) + ".md"),
                 "---\nname: %s\n---\nmine\n" % name if body is None else body)

    UNVERIFIED = "Agentes del proyecto sin verificar: "

    def test_a_falsified_state_listing_a_guarded_role_exempts_nothing(self):
        """M-A: un estado del repositorio que lista un rol con guarda (esquema 2 y 3) junto a su archivo no lo exime."""
        self.global_installed(4)
        guarded = nm.QA
        for label, state in (
                ("schema 2", {"schema": 2, "files": [{"path": "agents/%s.md" % guarded, "sha256": "0" * 64,
                                                      "written": "0" * 64, "level": 3}]}),
                ("schema 3 dest to guarded", {"schema": 3, "files": [{"path": "agents/%s.md" % COPY_ROLES[0],
                                                                      "sha256": "0" * 64, "written": "0" * 64, "level": 3,
                                                                      "dest": "agents/%s.md" % guarded}]}),
                ("guarded path with alias dest", {"schema": 3, "files": [{"path": "agents/%s.md" % guarded,
                                                                          "sha256": "0" * 64, "written": "0" * 64,
                                                                          "level": 3, "dest": "agents/zeta-x.md"}]})):
            with self.subTest(label=label):
                shutil.rmtree(self.claude, True)
                tc.write(os.path.join(self.claude, "synclayer-manifest.json"), json.dumps(state))
                self.foreign_file(guarded)
                self.foreign_file("zeta-x")
                out = self.status()
                self.assertEqual(line_of(out, PROJECT_INSTALLED), "desconocido (estado del proyecto no valido)")
                self.assertEqual(line_of(out, EFFECTIVE), "desconocido (estado del proyecto no valido)")
                self.assertIn("%s (con guarda)" % guarded, line_of(out, FOREIGN))

    def test_only_the_copy_roles_with_a_valid_dest_are_a_valid_project_state(self):
        self.global_installed(4)
        shutil.rmtree(self.claude, True)
        self.write_project_state(5)   # las copias legitimas: sigue valiendo
        out = self.status()
        self.assertEqual(line_of(out, PROJECT_INSTALLED), "5")
        self.assertNotIn(FOREIGN, out)
        # un rol con guarda, otra ruta, un esquema 1, o un alias que no es el vigente: no es un estado de proyecto
        bad = {
            "guarded role": lambda: self.write_project_state(5, roles=COPY_ROLES + [nm.QA]),
            "fixed role": lambda: self.write_project_state(5, roles=COPY_ROLES + [nm.REVIEWER]),
            "alias not current": lambda: self.write_project_state(5, dests={COPY_ROLES[0]: "zeta-x"}),
        }
        for label, make in bad.items():
            with self.subTest(label=label):
                shutil.rmtree(self.claude, True)
                make()
                out = self.status()
                self.assertEqual(line_of(out, PROJECT_INSTALLED), "desconocido (estado del proyecto no valido)")
        shutil.rmtree(self.claude, True)
        self.write_project_state(5)
        path = os.path.join(self.claude, "synclayer-manifest.json")
        data = json.loads(read_bytes(path))
        data["files"].append({"path": "hooks/agent_guard.py", "sha256": "0" * 64, "written": "0" * 64, "level": 5})
        tc.write(path, json.dumps(data))
        self.assertEqual(line_of(self.status(), PROJECT_INSTALLED), "desconocido (estado del proyecto no valido)")
        data["files"].pop()
        data["schema"] = 1
        for entry in data["files"]:
            entry.pop("level", None)
        tc.write(path, json.dumps(data))
        self.assertEqual(line_of(self.status(), PROJECT_INSTALLED), "desconocido (estado del proyecto no valido)")

    def test_a_current_alias_is_a_valid_dest_for_a_copy(self):
        self.global_installed(4)
        tc.write(os.path.join(self.target, CONFIG), json.dumps({"aliases": {COPY_ROLES[0]: "zeta-x"}}) + "\n")
        self.write_project_state(5, dests={COPY_ROLES[0]: "zeta-x"})
        out = self.status()
        self.assertEqual(line_of(out, PROJECT_INSTALLED), "5")
        self.assertNotIn(FOREIGN, out)

    def test_a_file_is_identified_by_its_frontmatter_name_not_only_by_its_filename(self):
        """M-B: `revisor.md` con `name:` de un rol con guarda reemplaza a ese agente; sale con el nombre del conjunto
        cerrado, nunca con el nombre del archivo ni el valor leido."""
        self.global_installed(4)
        guarded = nm.QA
        for label, name_line in (("plain", guarded), ("upper", guarded.upper()), ("quoted", '"%s"' % guarded),
                                 ("single quoted", "'%s'" % guarded)):
            with self.subTest(label=label):
                shutil.rmtree(self.claude, True)
                self.foreign_file(None, body="---\nname: %s\ndescription: x\n---\nbody\n" % name_line,
                                  filename="revisor-" + SECRET.lower())
                out = self.status()
                self.assertEqual(line_of(out, FOREIGN), "%s (con guarda)" % guarded)
                self.assertNotIn("revisor", out)
                self.assertNotIn(SECRET.lower(), out.lower())
                self.assertNotIn(self.UNVERIFIED, out)
                self.assertIn("sin verificar", line_of(out, EFFECTIVE))

    def test_a_readable_file_with_an_unrelated_name_prints_nothing_about_itself(self):
        self.global_installed(4)
        self.foreign_file("my-own-agent", filename=SECRET.lower())
        out = self.status()
        self.assertNotIn(FOREIGN, out)
        self.assertNotIn(self.UNVERIFIED, out)
        self.assertNotIn(SECRET.lower(), out.lower())
        self.assertNotIn("my-own-agent", out)
        self.assertEqual(line_of(out, EFFECTIVE), "4 (origen: global)")

    def test_unreadable_or_not_understood_files_leave_the_state_unverified_without_echo(self):
        self.global_installed(4)
        agents = os.path.join(self.claude, "agents")
        cases = {
            "not utf8": b"---\nname: \xff\xfe\n---\n",
            "too big": b"---\nname: other\n---\n" + b"x" * 70000,
            "no frontmatter": b"just text\n",
            "unterminated": b"---\nname: other\n",
            "no name": b"---\ndescription: x\n---\n",
        }
        for label, body in cases.items():
            with self.subTest(label=label):
                shutil.rmtree(self.claude, True)
                os.makedirs(agents)
                with open(os.path.join(agents, SECRET + ".md"), "wb") as f:
                    f.write(body)
                out = self.status()
                self.assertIn(self.UNVERIFIED, out)
                self.assertIn("sin verificar", line_of(out, EFFECTIVE))
                self.assertNotIn(SECRET, out)
                self.assertNotIn(SECRET.lower(), out.lower())

    def test_more_than_256_entries_is_unverified(self):
        self.global_installed(4)
        agents = os.path.join(self.claude, "agents")
        os.makedirs(agents)
        for i in range(257):
            with open(os.path.join(agents, "a%03d.md" % i), "wb") as f:
                f.write(b"---\nname: other-%d\n---\n" % i)
        out = self.status()
        self.assertIn(self.UNVERIFIED, out)
        # con 256 o menos, todo legible: sin aviso
        os.unlink(os.path.join(agents, "a256.md"))
        self.assertNotIn(self.UNVERIFIED, self.status())

    def test_non_markdown_regular_files_are_ignored_but_folders_and_links_are_unverified(self):
        self.global_installed(4)
        agents = os.path.join(self.claude, "agents")
        os.makedirs(agents)
        tc.write(os.path.join(agents, "notes.txt"), "x")
        out = self.status()
        self.assertNotIn(self.UNVERIFIED, out)
        self.assertNotIn(FOREIGN, out)
        os.makedirs(os.path.join(agents, "sub"))   # toda subcarpeta: sin verificar
        out = self.status()
        self.assertIn(self.UNVERIFIED, out)
        self.assertNotIn("sub", out.replace("sin verificar", ""))
        os.rmdir(os.path.join(agents, "sub"))
        os.makedirs(os.path.join(agents, "sub.md"))   # una carpeta con nombre .md tampoco es un archivo regular
        self.assertIn(self.UNVERIFIED, self.status())
        os.rmdir(os.path.join(agents, "sub.md"))
        self.assertNotIn(self.UNVERIFIED, self.status())
        self.make_link_dir(os.path.join(agents, "linked.md"), os.path.join(self.tmp, "elsewhere-agents"))
        self.assertIn(self.UNVERIFIED, self.status())   # un enlace no se sigue: sin verificar

    FRONT_GOOD = (
        ("simple", b"---\nname: %s\n---\nbody\n", True),
        ("single quotes", b"---\nname: '%s'\n---\n", True),
        ("double quotes", b'---\nname: "%s"\n---\n', True),
        ("crlf", b"---\r\nname: %s\r\ndescription: x\r\n---\r\n", True),
        ("other keys around", b"---\ndescription: x\nname: %s\ntools: Read\n---\n", True),
    )
    FRONT_BAD = (
        ("decoy before", b"---\nName: decoy\nname: %s\n---\n"),
        ("decoy after", b"---\nname: %s\nNAME: decoy\n---\n"),
        ("repeated", b"---\nname: other\nname: %s\n---\n"),
        ("capital only", b"---\nName: %s\n---\n"),
        ("upper only", b"---\nNAME: %s\n---\n"),
        ("comment", b"---\nname: %s # c\n---\n"),
        ("quoted comment", b'---\nname: "%s" # c\n---\n'),
        ("escape", b'---\nname: "anu\\x62is"\n---\n'),
        ("folded", b"---\nname: >-\n  %s\n---\n"),
        ("literal", b"---\nname: |\n  %s\n---\n"),
        ("anchor", b"---\nname: &a %s\n---\n"),
        ("alias", b"---\nname: *a\n---\n"),
        ("tag", b"---\nname: !!str %s\n---\n"),
        ("flow map", b"---\nname: {a: %s}\n---\n"),
        ("flow seq", b"---\nname: [%s]\n---\n"),
        ("empty", b"---\nname:\n---\n"),
        ("empty quotes", b'---\nname: ""\n---\n'),
        ("quoted key", b'---\n"name": %s\n---\n'),
        ("quoted key decoy", b'---\n"Name": decoy\nname: %s\n---\n'),
        ("space before colon", b"---\nname : %s\n---\n"),
        ("indented", b"---\n  name: %s\n---\n"),
        ("backslash", b"---\nname: ab\\c\n---\n"),
        ("mismatched quotes", b"---\nname: \"%s'\n---\n"),
        ("non ascii", "---\nname: se\u00f1uelo\n---\n".encode("utf-8")),
        ("too long", b"---\nname: " + b"a" * 65 + b"\n---\n"),
        ("no name", b"---\ndescription: x\n---\n"),
        ("unterminated", b"---\nname: %s\n"),
        ("no frontmatter", b"name: %s\n"),
        ("not utf8", b"---\nname: \xff\n---\n"),
    )

    def front_problems(self, function):
        role = nm.QA.encode()
        problems = []
        for label, body, _ok in self.FRONT_GOOD:
            if function(body % role) != nm.QA:
                problems.append("good:" + label)
        for label, body in self.FRONT_BAD:
            raw = body % role if b"%s" in body else body
            if function(raw) is not None:
                problems.append("bad:" + label)
        return problems

    def test_frontmatter_name_is_accepted_only_in_its_one_plain_form(self):
        import sl_cli
        self.assertEqual(self.front_problems(sl_cli._frontmatter_name), [])

    def test_the_frontmatter_rules_have_mutation_control(self):
        mutants = {
            "repeated allowed": ("if len(named) != 1 or", "if len(named) < 1 or", 1),
            "exact key not required": (' or not named[0].startswith("name:")', "", 1),
            "prefix match": ("_NAME_VALUE_RE.fullmatch(value)", "_NAME_VALUE_RE.match(value)", 1),
            "quoted keys not counted": ("key.strip().strip(_QUOTES).strip()", "key.strip()", 1),
        }
        for label, (old, new, count) in mutants.items():
            with self.subTest(mutant=label):
                module = tc.load_variant(old, new, count)
                self.assertNotEqual(self.front_problems(module._frontmatter_name), [], label)

    def test_frontmatter_decoys_leave_the_state_unverified_in_the_status_too(self):
        self.global_installed(4)
        guarded = nm.QA
        for label, body in self.FRONT_BAD:
            raw = body % guarded.encode() if b"%s" in body else body
            with self.subTest(label=label):
                shutil.rmtree(self.claude, True)
                os.makedirs(os.path.join(self.claude, "agents"))
                with open(os.path.join(self.claude, "agents", SECRET.lower() + ".md"), "wb") as f:
                    f.write(raw)
                out = self.status()
                self.assertIn(self.UNVERIFIED, out)
                self.assertNotIn(SECRET.lower(), out.lower())

    def test_a_name_with_a_possible_guarded_owner_is_never_exempted(self):
        """Un estado de proyecto valido con un alias que tambien es el alias instalado de un rol con guarda."""
        guarded = nm.QA
        tc.write_state(self.target, 4, {"agents/%s.md" % guarded: "agents/zeta-x.md"})
        tc.write_agents(self.target, {"agents/%s.md" % guarded: "agents/zeta-x.md"})
        tc.write(os.path.join(self.target, CONFIG), json.dumps({"aliases": {COPY_ROLES[0]: "zeta-x"}}) + "\n")
        self.write_project_state(5, dests={COPY_ROLES[0]: "zeta-x"})
        out = self.status()
        self.assertEqual(line_of(out, PROJECT_INSTALLED), "5")
        self.assertIn("zeta-x (con guarda)", line_of(out, FOREIGN))

    def test_a_copy_listed_in_a_valid_state_but_with_another_frontmatter_name_is_foreign(self):
        self.global_installed(4)
        self.write_project_state(5)
        self.foreign_file(nm.QA, filename=COPY_ROLES[0])   # el archivo de una copia ahora se llama como un agente con guarda
        out = self.status()
        self.assertIn("%s (con guarda)" % nm.QA, line_of(out, FOREIGN))

    def test_the_guard_mark_follows_any_possible_owner_of_an_alias(self):
        """L-1: el alias configurado para un rol sin guarda coincide con el alias instalado de un rol con guarda."""
        guarded = nm.QA
        tc.write_state(self.target, 4, {"agents/%s.md" % guarded: "agents/zeta-x.md"})
        tc.write_agents(self.target, {"agents/%s.md" % guarded: "agents/zeta-x.md"})
        tc.write(os.path.join(self.target, CONFIG), json.dumps({"aliases": {COPY_ROLES[0]: "zeta-x"}}) + "\n")
        self.foreign_file("zeta-x")
        self.assertEqual(line_of(self.status(), FOREIGN), "zeta-x (con guarda)")

    def test_a_project_agent_that_is_not_synclayers_is_named_and_origin_is_not_claimed(self):
        self.global_installed(4)
        guarded = nm.QA
        plain = COPY_ROLES[0]
        self.foreign_file(guarded)
        self.foreign_file(plain)
        for out in (self.status(), self.cli("level")[1]):
            line = line_of(out, FOREIGN)
            self.assertEqual(line, "%s (con guarda), %s" % (guarded, plain))   # con guarda primero
            eff = line_of(out, EFFECTIVE)
            self.assertNotEqual(eff, "4 (origen: global)")
            self.assertIn("sin verificar", eff)
            self.assertNotIn("mine", out)

    def test_a_listed_copy_is_not_foreign_and_a_foreign_alias_is_named(self):
        self.global_installed(4)
        self.write_project_state(5)
        out = self.status()
        self.assertNotIn(FOREIGN, out)
        self.assertEqual(line_of(out, EFFECTIVE), "5 " + PROJECT_ORIGIN)
        # un agente con el nombre de un alias de la global y sin estado que lo respalde
        shutil.rmtree(self.claude)
        tc.write(os.path.join(self.target, CONFIG), json.dumps({"aliases": {COPY_ROLES[0]: "zeta-x"}}) + "\n")
        self.foreign_file("zeta-x")
        self.assertEqual(line_of(self.status(), FOREIGN), "zeta-x")

    def test_a_foreign_file_next_to_a_valid_state_is_named_too(self):
        self.global_installed(4)
        self.write_project_state(5, roles=COPY_ROLES[1:])
        self.foreign_file(COPY_ROLES[0])
        out = self.status()
        self.assertEqual(line_of(out, FOREIGN), COPY_ROLES[0])

    def test_a_config_without_project_state_may_come_from_the_repository(self):
        self.global_installed(4)
        self.assertEqual(self.cli("level", "2")[0], 0)
        for out in (self.status(), self.cli("level")[1]):
            self.assertIn(NO_STATE, out.splitlines())
        self.write_project_state(2)
        for out in (self.status(), self.cli("level")[1]):
            self.assertNotIn(NO_STATE, out.splitlines())
        shutil.rmtree(self.claude)
        self.assertNotIn(NO_STATE, self.status().splitlines())   # sin configuracion no hay nada que avisar

    # R11 (S2): el aviso de versionado sale con configuracion o estado de proyecto, con el texto de install.ps1.
    def install_reminder_lines(self, text=None):
        """Las lineas del recordatorio de versionado del modo -Project de install.ps1, leidas del script."""
        if text is None:
            text = read_lf(os.path.join(ROOT, "install.ps1"))
        out = []
        for m in re.finditer(r"^\s*Write-Out '((?:Recordatorio: decide si versionas|  \.claude/)[^\n]*)'$", text, re.M):
            out.append(m.group(1))
        return out

    def test_the_version_notice_is_the_install_script_text(self):
        import sl_cli
        reminder = self.install_reminder_lines()
        self.assertEqual(len(reminder), 4, reminder)
        self.assertEqual(list(sl_cli.STATUS_VERSION_LINES[:4]), reminder)

    # U1 (Fase 12, T1, D52): redaccion neutra en las dos fuentes, con control de mutacion.
    NEW_PHRASE = "SyncLayer no escribe .gitignore ni toca .git"
    OLD_PHRASE = "este instalador no escribe"

    def version_notice_problems(self, script_text, cli_line):
        """Comprueba la LINEA del aviso (no el archivo entero) en las dos fuentes."""
        lines = self.install_reminder_lines(script_text)
        out = []
        for name, line in (("install.ps1", lines[0] if lines else ""), ("sl_cli", cli_line)):
            if self.NEW_PHRASE not in line:
                out.append("%s: falta la redaccion neutra" % name)
            if self.OLD_PHRASE in line:
                out.append("%s: queda la redaccion vieja" % name)
        return out

    def test_u1_both_sources_use_the_neutral_wording(self):
        import sl_cli
        script = read_lf(os.path.join(ROOT, "install.ps1"))
        cli = sl_cli.STATUS_VERSION_LINES[0]
        self.assertEqual(self.version_notice_problems(script, cli), [])
        old = "este instalador no escribe .gitignore ni toca .git"
        # mutantes: cada uno debe dar el mensaje concreto
        mutants = [
            ("queda la redaccion vieja", script.replace(self.NEW_PHRASE, old), cli),
            ("queda la redaccion vieja", script, cli.replace(self.NEW_PHRASE, old)),
            # vieja agregada SIN quitar la nueva
            ("queda la redaccion vieja", script, cli + "\n" + old),
            ("queda la redaccion vieja", script.replace(self.NEW_PHRASE, self.NEW_PHRASE + " " + self.OLD_PHRASE, 1), cli),
            # nueva quitada sin poner la vieja
            ("falta la redaccion neutra", script.replace(self.NEW_PHRASE, "otra cosa"), cli),
            ("falta la redaccion neutra", script, cli.replace(self.NEW_PHRASE, "otra cosa")),
            # comentario con la frase nueva, aviso con otra redaccion
            ("falta la redaccion neutra",
             script.replace(self.NEW_PHRASE, "otra cosa", 1) + "\n# " + self.NEW_PHRASE + "\n", cli),
            ("falta la redaccion neutra", script, "otra cosa"),
        ]
        for expected, s_text, c_line in mutants:
            problems = self.version_notice_problems(s_text, c_line)
            self.assertTrue(any(expected in p for p in problems), (expected, problems))

    def test_the_version_notice_shows_with_a_project_config_or_a_project_state_only(self):
        import sl_cli
        notice = list(sl_cli.STATUS_VERSION_LINES)
        self.global_installed(4)
        for line in notice:
            self.assertNotIn(line, self.status().splitlines())           # sin config ni estado
        self.assertEqual(self.cli("level", "2")[0], 0)
        out = self.status().splitlines()
        for line in notice:
            self.assertIn(line, out)                                     # solo configuracion
        os.unlink(os.path.join(self.claude, CONFIG))
        self.write_project_state(2)
        out = self.status().splitlines()
        for line in notice:
            self.assertIn(line, out)                                     # solo estado
        self.assertTrue(notice[-1].startswith("SyncLayer no consulta git"))
        # config de proyecto {} (no_level): el aviso sale
        shutil.rmtree(self.claude)
        tc.write(os.path.join(self.claude, CONFIG), "{}\n")
        out = self.status().splitlines()
        for line in notice:
            self.assertIn(line, out)
        # estado hostil o invalido: sale
        shutil.rmtree(self.claude)
        tc.write(os.path.join(self.claude, "synclayer-manifest.json"), "{not json")
        out = self.status().splitlines()
        for line in notice:
            self.assertIn(line, out)
        # .claude existente pero vacia: no sale
        shutil.rmtree(self.claude)
        os.makedirs(self.claude)
        out = self.status().splitlines()
        for line in notice:
            self.assertNotIn(line, out)

    def test_the_version_notice_runs_no_process_and_reads_no_gitignore(self):
        self.global_installed(4)
        self.assertEqual(self.cli("level", "2")[0], 0)
        events = []
        armed = [False]

        def hook(event, args):
            if not armed[0]:
                return
            if event in ("subprocess.Popen", "os.system", "os.exec", "os.spawn", "os.posix_spawn"):
                events.append(event)
            if event == "open" and ".gitignore" in str(args[0]):
                events.append("open .gitignore")
        sys.addaudithook(hook)
        armed[0] = True
        try:
            out = self.status()
        finally:
            armed[0] = False
        self.assertIn("  .claude/agents/", out.splitlines())
        self.assertEqual(events, [])

    # R12 (S3): estado valido con las copias borradas a mano.
    def test_a_valid_state_without_copies_has_its_own_message_not_the_no_state_one(self):
        import sl_cli
        self.global_installed(4)
        self.assertEqual(self.cli("level", "2")[0], 0)
        before = self.status()
        self.assertIn(NO_STATE, before.splitlines())
        self.write_project_state(2, copies=False)
        for out in (self.status(), self.cli("level")[1]):
            self.assertIn(sl_cli.MSG_STATE_NO_COPIES, out.splitlines())
            self.assertNotIn(NO_STATE, out.splitlines())
        out = self.status()
        self.assertEqual(line_of(out, PROJECT_INSTALLED), "sin copias")
        self.assertEqual(line_of(out, EFFECTIVE), "4 (origen: global)")
        self.assertEqual(line_of(out, "Copias del proyecto: "), "no se pudo determinar")
        # sin archivo de estado: el mensaje de siempre y nada del nuevo
        os.unlink(os.path.join(self.claude, "synclayer-manifest.json"))
        out = self.status()
        self.assertIn(NO_STATE, out.splitlines())
        self.assertNotIn(sl_cli.MSG_STATE_NO_COPIES, out.splitlines())
        # el resto de las lineas no cambia entre los dos casos (salvo el mensaje)
        self.write_project_state(2, copies=False)
        with_state = [l for l in self.status().splitlines() if l != sl_cli.MSG_STATE_NO_COPIES]
        os.unlink(os.path.join(self.claude, "synclayer-manifest.json"))
        without = [l for l in self.status().splitlines() if l != NO_STATE]
        self.assertEqual(with_state, without)

    def test_an_unreadable_manifest_in_the_project_path_is_a_fixed_message(self):
        import sl_cli
        real = ui_config.read_config

        def broken(path):
            if os.path.basename(path) == ".claude":
                raise ui_config.ConfigError("manifest")
            return real(path)
        tc_dir = os.path.join(self.claude)
        os.makedirs(tc_dir)
        with mock.patch.object(ui_config, "read_config", broken):
            code, out, err = self.main_in_process(sl_cli, ["level", "3"])
            self.assertEqual((code, err), (1, sl_cli.MSG_MANIFEST + "\n"), out)
            code, out, err = self.main_in_process(sl_cli, ["level"])
            self.assertNotIn("error inesperado", err)
            self.assertIn(sl_cli.MSG_MANIFEST, out)

    def test_status_computes_the_project_installed_state_once(self):
        import sl_cli
        self.global_installed(4)
        with mock.patch.object(sl_cli, "_project_installed", wraps=sl_cli._project_installed) as spy:
            self.status()
        self.assertEqual(spy.call_count, 1)

    def test_the_phase9_line_is_gone_from_status(self):
        out = self.status()
        self.assertNotIn("Fase 9", out)
        self.assertNotIn("no disponible", out)

    def test_the_project_path_is_the_only_path_status_prints_without_show_paths(self):
        self.global_installed(4)
        out = self.status()
        for other in (self.target, self.home, self.work, ROOT):
            self.assertNotIn(other.lower(), out.lower())


# ---------------------------------------------------------------------------------------------------------------
# T3 (Fase 9): dryrun y apply con alcance, status con el ensayo del proyecto, level --inherit
# ---------------------------------------------------------------------------------------------------------------

STATE_NAME = "synclayer-manifest.json"
SHA0 = "0" * 64


def sha_lf(data):
    return hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()


def copy_text(name):
    return ("---\nname: %s\nmodel: sonnet\n---\ncuerpo de %s\n" % (name, name)).encode("ascii")


# Un agente propio del usuario: frontmatter entendible y un `name:` que no es de SyncLayer (no bloquea el borrado).
OWN_AGENT = "---\nname: mine\ndescription: del usuario\n---\ncuerpo\n"


class Dispatch(object):
    """Ejecutor falso de run_job que distingue el ensayo global del de proyecto por el `-Project` de la lista."""

    def __init__(self, global_result, project_result=None):
        self.results = {"global": global_result, "project": project_result if project_result is not None else global_result}
        self.calls = []

    def __call__(self, argv, timeout, max_bytes, env=None, cwd=None):
        kind = "project" if "-Project" in argv else "global"
        self.calls.append({"kind": kind, "argv": list(argv), "timeout": timeout, "cwd": cwd})
        result = self.results[kind]
        if isinstance(result, BaseException):
            raise result
        return result

    def kinds(self):
        return [c["kind"] for c in self.calls]


class ScopeBase(Base):
    """Proceso actual con el ejecutor falso y HOME temporal: lo que se prueba son las listas, la huella y las lineas."""

    def go(self, args, runner, cwd="default", patches=()):
        import sl_cli
        full = ["--target", self.target]
        value = self.sub if cwd == "default" else cwd
        if value is not None:
            full += ["--cwd", value]
        out, err = io.StringIO(), io.StringIO()
        with contextlib.ExitStack() as stack:
            stack.enter_context(mock.patch.dict(os.environ, {"HOME": self.home, "USERPROFILE": self.home}))
            stack.enter_context(mock.patch.object(tc.uj, "run_job", runner))
            stack.enter_context(mock.patch.object(tc.us, "resolve_powershell", return_value=(tc.FAKE_PS, None)))
            for patch in patches:
                stack.enter_context(patch)
            stack.enter_context(contextlib.redirect_stdout(out))
            stack.enter_context(contextlib.redirect_stderr(err))
            code = sl_cli.main(full + list(args))
        return code, out.getvalue(), err.getvalue()

    @property
    def real_target(self):
        return ui_config.check_target(self.target, allow_user_dir=True)

    def project_config(self, level=5):
        tc.write(os.path.join(self.claude, CONFIG), canon({"level": level}).decode("ascii"))

    def dry_global(self):
        return tc.uj.build_dryrun_argv(tc.FAKE_PS, tc.INSTALL, self.real_target)

    def dry_project(self):
        argv = self.dry_global()
        return argv[:-1] + ["-Project", self.proj] + argv[-1:]

    def apply_project(self):
        return tc.uj.build_dryrun_argv(tc.FAKE_PS, tc.INSTALL, self.real_target)[:-1] + ["-Project", self.proj]


# ---------------------------------------------------------------------------------------------------------------
# P11: dryrun y apply, alcance y huella
# ---------------------------------------------------------------------------------------------------------------

class DryrunAndApplyScope(ScopeBase):
    def test_the_default_scope_is_the_project_when_it_has_its_own_configuration(self):
        self.project_config()
        runner = Dispatch(tc.done("x\n" + tc.summary(i=5)))
        code, out, err = self.go(["dryrun"], runner)
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(out.splitlines()[0], "Alcance: proyecto " + self.proj)
        self.assertEqual(runner.kinds(), ["project"])
        argv = runner.calls[0]["argv"]
        self.assertEqual(argv, self.dry_project())
        self.assertEqual(argv[-1], "-DryRun")
        self.assertEqual(argv[-3:-1], ["-Project", self.proj])
        for word in ("-Force", "-BackupDir"):
            self.assertNotIn(word, argv)
        self.assertEqual(os.path.normcase(runner.calls[0]["cwd"]), os.path.normcase(ROOT))
        self.assertEqual(runner.calls[0]["timeout"], tc.uj.DRYRUN_TIMEOUT)

    def test_without_its_own_configuration_the_scope_is_global(self):
        runner = Dispatch(tc.done(tc.summary()))
        code, out, err = self.go(["dryrun"], runner)
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(out.splitlines()[0], "Alcance: global")
        self.assertEqual(runner.calls[0]["argv"], self.dry_global())
        self.assertNotIn("-Project", runner.calls[0]["argv"])

    def test_global_flag_forces_the_global_even_with_a_project_configuration(self):
        self.project_config()
        for cmd in (["dryrun", "--global"], ["apply", "--global"]):
            with self.subTest(cmd=cmd):
                runner = Dispatch(tc.done(tc.summary(n=1)))
                code, out, err = self.go(cmd, runner)
                self.assertEqual((code, err), (0, ""), out)
                self.assertEqual(out.splitlines()[0], "Alcance: global")
                self.assertEqual(runner.kinds(), ["global"])
                self.assertEqual(runner.calls[0]["argv"], self.dry_global())

    def test_without_a_resolvable_project_the_scope_is_global(self):
        for cwd in (None, self.home, self.target):
            with self.subTest(cwd=cwd):
                runner = Dispatch(tc.done(tc.summary()))
                code, out, _err = self.go(["dryrun"], runner, cwd=cwd)
                self.assertEqual(code, 0)
                self.assertEqual(out.splitlines()[0], "Alcance: global")
                self.assertEqual(runner.kinds(), ["global"])

    def test_the_project_never_comes_from_an_argument(self):
        import sl_cli
        self.project_config()
        runner = Dispatch(tc.done(tc.summary()))
        other = os.path.join(self.tmp, "other-project")
        os.makedirs(os.path.join(other, ".git"))
        tc.write(os.path.join(other, ".claude", CONFIG), canon({"level": 2}).decode("ascii"))
        for extra in (["--project", other], ["--root", other], ["-Project", other], ["--target", other]):
            with self.subTest(extra=extra):
                code, _out, _err = self.go(["dryrun"] + extra, runner)
                self.assertEqual(code, 2)
        self.assertEqual(runner.calls, [])
        code, _out, _err = self.go(["dryrun"], runner)
        self.assertEqual(code, 0)
        self.assertEqual(runner.calls[0]["argv"][runner.calls[0]["argv"].index("-Project") + 1], self.proj)
        self.assertIn("-Project", inspect.getsource(sl_cli._run_ensayo))

    def test_an_invalid_project_configuration_launches_nothing_and_never_falls_back_to_the_global(self):
        bad = {"empty-object": "{}\n", "aliases": canon({"level": 2, "aliases": {nm.ROLES[0]: "mapa-x"}}).decode("ascii"),
               "plans": canon({"level": 2, "plans_dir": "notas/planes"}).decode("ascii"),
               "bad-json": "{" + SECRET + "\n", "level-out-of-range": '{"level": 9}\n', "empty-file": ""}
        for name, text in bad.items():
            tc.write(os.path.join(self.claude, CONFIG), text)
            for cmd in (["dryrun"], ["apply"], ["apply", "--confirm", tc.TOKEN]):
                with self.subTest(config=name, cmd=cmd):
                    runner = Dispatch(tc.done(tc.summary()))
                    code, out, err = self.go(cmd, runner)
                    self.assertEqual(code, 1)
                    self.assertEqual(runner.calls, [])
                    self.assertEqual(out.splitlines(), ["Alcance: proyecto " + self.proj])
                    self.assertIn("no se lanzo nada", err)
                    self.assertNotIn(SECRET, out + err)
                    self.assertNotIn(self.tmp, err)

    def test_apply_plan_and_confirm_use_the_project_lists(self):
        self.project_config()
        runner = Dispatch(tc.done(tc.summary(n=5)))
        code, out, err = self.go(["apply"], runner)
        self.assertEqual((code, err), (0, ""), out)
        self.assertEqual(out.splitlines()[0], "Alcance: proyecto " + self.proj)
        token = tc.TOKEN_RE.search(out).group(1)
        self.assertEqual(runner.calls[0]["argv"], self.dry_project())
        code, out, err = self.go(["apply", "--confirm", token], runner)
        self.assertEqual((code, err), (0, ""), out)
        self.assertEqual(len(runner.calls), 2)   # el --confirm no corre el ensayo: solo la instalacion
        install = runner.calls[1]["argv"]
        self.assertEqual(install, self.apply_project())
        self.assertEqual(install[-2:], ["-Project", self.proj])
        self.assertNotIn("-DryRun", install)
        for word in ("-Force", "-BackupDir"):
            self.assertNotIn(word, install)
        import sl_cli
        self.assertEqual(runner.calls[1]["timeout"], sl_cli.APPLY_TIMEOUT)
        self.assertIn("Instalador: codigo 0", out)

    def test_a_global_token_does_not_confirm_a_project_apply_and_the_other_way_round(self):
        runner = Dispatch(tc.done(tc.summary(n=1)))
        code, out, _err = self.go(["apply"], runner)
        self.assertEqual(code, 0)
        global_token = tc.TOKEN_RE.search(out).group(1)
        self.project_config()
        runner = Dispatch(tc.done(tc.summary(n=1)))
        code, out, _err = self.go(["apply"], runner)
        project_token = tc.TOKEN_RE.search(out).group(1)
        self.assertNotEqual(global_token, project_token)
        for cmd, token in ((["apply"], global_token), (["apply", "--global"], project_token)):
            with self.subTest(cmd=cmd):
                runner = Dispatch(tc.done(tc.summary(n=1)))
                code, _out, err = self.go(cmd + ["--confirm", token], runner)
                self.assertEqual(code, 1)
                self.assertEqual(runner.calls, [])
                self.assertIn("el plan cambio", err)

    def test_the_fingerprint_changes_with_the_path_the_configuration_and_the_state(self):
        import sl_cli
        self.project_config(5)
        base = sl_cli._project_fingerprint(self.proj, self.target)
        self.assertRegex(base, r"^[0-9a-f]{12}$")
        self.assertEqual(sl_cli._project_fingerprint(self.proj, self.target), base)
        self.project_config(4)
        by_config = sl_cli._project_fingerprint(self.proj, self.target)
        self.assertNotEqual(by_config, base)
        self.project_config(5)
        self.assertEqual(sl_cli._project_fingerprint(self.proj, self.target), base)
        self.write_project_state(5)
        by_state = sl_cli._project_fingerprint(self.proj, self.target)
        self.assertNotEqual(by_state, base)
        tc.write(os.path.join(self.target, CONFIG), canon({"level": 2}).decode("ascii"))
        by_global = sl_cli._project_fingerprint(self.proj, self.target)
        self.assertNotIn(by_global, (base, by_config, by_state))
        other = os.path.join(self.tmp, "other-project")
        tc.write(os.path.join(other, ".claude", CONFIG), canon({"level": 5}).decode("ascii"))
        tc.write(os.path.join(other, ".claude", STATE_NAME), read_lf(os.path.join(self.claude, STATE_NAME)))
        self.assertNotEqual(sl_cli._project_fingerprint(other, self.target), by_global)
        self.assertNotEqual(sl_cli._project_fingerprint(other, self.target),
                            sl_cli._project_fingerprint(self.proj, self.target))
        # el alcance global y el de proyecto nunca comparten huella
        self.assertNotEqual(sl_cli._fingerprint(self.target), by_global)
        # otro destino global con lo mismo dentro: otra huella (el destino entra como ruta)
        twin_target = os.path.join(self.tmp, "dest2")
        shutil.copytree(self.target, twin_target)
        self.assertNotEqual(sl_cli._project_fingerprint(self.proj, twin_target), by_global)

    def test_the_project_fingerprint_is_recomputed_right_before_launching(self):
        self.project_config()
        runner = Dispatch(tc.done(tc.summary(n=1)))
        patch = mock.patch("sl_cli._project_fingerprint", side_effect=[tc.TOKEN, "ffffffffffff"])
        code, _out, err = self.go(["apply", "--confirm", tc.TOKEN], runner, patches=(patch,))
        self.assertEqual(code, 1)
        self.assertEqual(runner.calls, [])
        self.assertIn("el plan cambio", err)

    def test_the_repeat_messages_name_the_scope_that_was_used(self):
        """Tras un apply --global, volver a escribir /sl-apply a secas elegiria el proyecto: el texto lleva el alcance."""
        import sl_cli
        self.project_config()
        for cmd, token, want, other in ((["apply", "--global"], "000000000000", "/sl-apply --global", None),
                                        (["apply"], "000000000000", "/sl-apply", "--global")):
            with self.subTest(cmd=cmd):
                runner = Dispatch(tc.done(tc.summary(n=1)))
                code, _out, err = self.go(cmd + ["--confirm", token], runner)
                self.assertEqual(code, 1)
                self.assertIn(want, err)
                if other:
                    self.assertNotIn(other, err)
        self.assertIn("/sl-dryrun --global", sl_cli.MSG_HALF_DONE_GLOBAL)
        self.assertNotIn("--global", sl_cli.MSG_HALF_DONE)
        self.assertNotIn("--global", sl_cli.MSG_PLAN_CHANGED)

    def test_a_project_installer_failure_is_exit_3_with_the_scope_line_first(self):
        self.project_config()
        runner = Dispatch(tc.done("Resumen: x\n", code=3, stderr="error\n"))
        code, out, _err = self.go(["dryrun"], runner)
        self.assertEqual(code, 3)
        self.assertEqual(out.splitlines()[0], "Alcance: proyecto " + self.proj)
        self.assertIn("Instalador: codigo 3", out)

    def test_the_project_path_is_validated_again_before_the_list_is_built(self):
        import sl_cli
        for bad in ("-x", "", "relative", "C:" + chr(92) + ".." + chr(92) + "x", "a" + chr(1)):
            with self.subTest(bad=bad):
                with self.assertRaises(tc.uj.JobArgError):
                    sl_cli._project_arg(bad)
        self.assertEqual(sl_cli._project_arg(self.proj), self.proj)


# ---------------------------------------------------------------------------------------------------------------
# P10 completo: status con el ensayo del proyecto
# ---------------------------------------------------------------------------------------------------------------

class StatusWithTheProjectTrial(ScopeBase):
    def status(self, project, glob=None, cwd="default"):
        runner = Dispatch(glob if glob is not None else tc.done(tc.summary(i=12)), project)
        code, out, err = self.go(["status"], runner, cwd=cwd)
        self.assertEqual((code, err), (0, ""), out)
        return out, runner

    def global_installed(self, level):
        tc.write_state(self.target, level)
        tc.write_agents(self.target)

    def guard_line(self, level):
        return "Agente con guarda (%s): nivel global %s (no se copia al proyecto)" % (guard_names(), level)

    def test_project_without_its_own_level(self):
        self.global_installed(3)
        out, runner = self.status(tc.done("no se usa"))
        self.assertEqual(runner.kinds(), ["global"])   # sin configuracion propia no hay ensayo de proyecto
        self.assertEqual(line_of(out, "Copias del proyecto: "), "0 de %d al dia (el proyecto no tiene nivel propio)" % len(COPY_ROLES))
        self.assertEqual(line_of(out, "Pendiente de aplicar (proyecto): "), "no aplica")
        self.assertEqual(line_of(out, "Pendiente de aplicar (global): "), "no")
        self.assertIn(self.guard_line(3), out.splitlines())

    def test_own_level_written_and_not_applied(self):
        self.global_installed(4)
        self.project_config(2)
        out, runner = self.status(tc.done(tc.summary(n=len(COPY_ROLES)), code=0))
        self.assertEqual(sorted(runner.kinds()), ["global", "project"])
        self.assertEqual(line_of(out, "Copias del proyecto: "), "0 de %d al dia" % len(COPY_ROLES))
        self.assertEqual(line_of(out, "Pendiente de aplicar (proyecto): "), "si")
        self.assertEqual(line_of(out, EFFECTIVE), "4 (origen: global)")
        self.assertIn(self.guard_line(4), out.splitlines())

    def test_applied_and_up_to_date(self):
        self.global_installed(4)
        self.project_config(5)
        self.write_project_state(5)
        out, _runner = self.status(tc.done(tc.summary(i=len(COPY_ROLES))))
        self.assertEqual(line_of(out, "Copias del proyecto: "), "%d de %d al dia" % (len(COPY_ROLES), len(COPY_ROLES)))
        self.assertEqual(line_of(out, "Pendiente de aplicar (proyecto): "), "no")
        self.assertEqual(line_of(out, EFFECTIVE), "5 " + PROJECT_ORIGIN)

    def test_a_later_global_change_leaves_the_project_and_moves_only_the_guarded_agent_line(self):
        self.project_config(5)
        self.write_project_state(5)
        self.global_installed(4)
        out, _r = self.status(tc.done(tc.summary(i=len(COPY_ROLES))))
        self.assertEqual(line_of(out, EFFECTIVE), "5 " + PROJECT_ORIGIN)
        self.assertIn(self.guard_line(4), out.splitlines())
        self.global_installed(1)
        out, _r = self.status(tc.done(tc.summary(i=len(COPY_ROLES))))
        self.assertEqual(line_of(out, EFFECTIVE), "5 " + PROJECT_ORIGIN)
        self.assertEqual(line_of(out, "Copias del proyecto: "), "%d de %d al dia" % (len(COPY_ROLES), len(COPY_ROLES)))
        self.assertIn(self.guard_line(1), out.splitlines())

    def test_source_changed_later_means_behind(self):
        self.global_installed(4)
        self.project_config(5)
        self.write_project_state(5)
        out, _r = self.status(tc.done(tc.summary(a=2, i=3)))
        self.assertEqual(line_of(out, "Copias del proyecto: "), "atrasadas")
        self.assertEqual(line_of(out, "Pendiente de aplicar (proyecto): "), "si")

    def test_global_aliases_changed_later_means_an_old_name(self):
        self.global_installed(4)
        self.project_config(5)
        self.write_project_state(5)
        out, _r = self.status(tc.done(tc.summary(n=2, i=3, h=2)))
        self.assertEqual(line_of(out, "Copias del proyecto: "), "con un nombre que ya no es el global")
        self.assertEqual(line_of(out, "Pendiente de aplicar (proyecto): "), "si")

    def test_an_edited_copy_means_modified_by_hand(self):
        self.global_installed(4)
        self.project_config(5)
        self.write_project_state(5)
        out, _r = self.status(tc.done(tc.summary(m=1, i=4), code=3))
        self.assertEqual(line_of(out, "Copias del proyecto: "), "modificadas a mano")
        self.assertEqual(line_of(out, "Pendiente de aplicar (proyecto): "), "si")

    def test_no_trial_means_unknown_in_both_lines(self):
        self.global_installed(4)
        self.project_config(5)
        for result in (tc.uj.JobError("spawn"), tc.done("sin resumen\n"), tc.done(tc.summary(n=1), timed_out=True),
                       tc.done(tc.summary(n=1), code=None)):
            with self.subTest(result=str(result)[:40]):
                out, _r = self.status(result)
                self.assertEqual(line_of(out, "Copias del proyecto: "), "no se pudo determinar")
                self.assertEqual(line_of(out, "Pendiente de aplicar (proyecto): "), "no se pudo determinar")

    def test_an_invalid_project_configuration_runs_no_project_trial(self):
        self.global_installed(4)
        tc.write(os.path.join(self.claude, CONFIG), "{}\n")
        out, runner = self.status(tc.done(tc.summary(i=len(COPY_ROLES))))
        self.assertEqual(runner.kinds(), ["global"])
        self.assertEqual(line_of(out, "Pendiente de aplicar (proyecto): "), "no se pudo determinar")
        self.assertEqual(line_of(out, "Copias del proyecto: "), "no se pudo determinar")

    def test_no_project_means_not_applicable_and_no_guard_line(self):
        self.global_installed(4)
        out, runner = self.status(tc.done(tc.summary(i=len(COPY_ROLES))), cwd=None)
        self.assertEqual(runner.kinds(), ["global"])
        self.assertEqual(line_of(out, "Pendiente de aplicar (proyecto): "), "no aplica")
        self.assertEqual(line_of(out, "Copias del proyecto: "), "no se pudo determinar")
        self.assertNotIn("Agente con guarda", out)

    def test_the_project_trial_list_is_the_project_one_and_status_prints_the_project_path_only(self):
        self.global_installed(4)
        self.project_config(5)
        out, runner = self.status(tc.done(tc.summary(i=len(COPY_ROLES))))
        project_calls = [c for c in runner.calls if c["kind"] == "project"]
        self.assertEqual(len(project_calls), 1)
        self.assertEqual(project_calls[0]["argv"], self.dry_project())
        for other in (self.target, self.home, self.work, ROOT):
            self.assertNotIn(other.lower(), out.lower())

    def test_the_guard_line_shows_the_installed_alias_not_the_configured_one(self):
        alias = "guardian-x"
        tc.write_state(self.target, 3, {"agents/%s.md" % nm.QA: "agents/%s.md" % alias})
        tc.write(os.path.join(self.target, CONFIG), canon({"aliases": {nm.QA: "otro-y"}}).decode("ascii"))
        out, _r = self.status(tc.done(tc.summary(i=12)))
        self.assertIn("Agente con guarda (%s): nivel global 3 (no se copia al proyecto)" % guard_names({nm.QA: alias}),
                      out.splitlines())
        # configurado pero sin instalar: sale el rol
        shutil.rmtree(self.target)
        os.makedirs(self.target)
        tc.write(os.path.join(self.target, CONFIG), canon({"aliases": {nm.QA: alias}}).decode("ascii"))
        out, _r = self.status(tc.done(tc.summary(i=12)))
        self.assertIn("Agente con guarda (%s): nivel global desconocido (sin estado valido) (no se copia al proyecto)" %
                      guard_names(), out.splitlines())


# ---------------------------------------------------------------------------------------------------------------
# P12, P13: level --inherit
# ---------------------------------------------------------------------------------------------------------------

class InheritBase(ScopeBase):
    def make_applied(self, level=5, dests=None, config=True, state=True, copies=True, schema_extra=None):
        """Un proyecto con nivel propio aplicado: configuracion, estado con hashes REALES de las copias y las tres copias."""
        dests = dests or {}
        entries = []
        self.copy_paths = {}
        if dests:
            # el estado solo vale con alias VIGENTES: los configurados en la global (o instalados en ella)
            tc.write(os.path.join(self.target, CONFIG), canon({"aliases": dict(dests)}).decode("ascii"))
        for role in COPY_ROLES:
            name = dests.get(role, role)
            data = copy_text(name)
            rel = os.path.join(self.claude, "agents", name + ".md")
            if copies:
                tc.write(rel, data.decode("ascii"))
            self.copy_paths[role] = rel
            entry = {"path": "agents/%s.md" % role, "sha256": sha_lf(data), "written": sha_lf(data), "level": level}
            if dests:
                entry["level"] = level
                entry["dest"] = "agents/%s.md" % name
            entries.append(entry)
        if config:
            tc.write(os.path.join(self.claude, CONFIG), canon({"level": level}).decode("ascii"))
        self.state = {"schema": 3 if dests else 2, "algorithm": "sha256", "eol": "lf", "files": entries}
        if schema_extra:
            self.state.update(schema_extra)
        if state:
            self.write_state_obj(self.state)

    def write_state_obj(self, obj):
        tc.write(os.path.join(self.claude, STATE_NAME), json.dumps(obj, indent=2) + "\n")

    def inherit(self, *extra, cwd="default", patches=()):
        return self.go(["level", "--inherit"] + list(extra), Dispatch(tc.done("no se usa")), cwd=cwd, patches=patches)

    def token_of(self, out):
        return re.search(r"Huella del borrado: ([0-9a-f]{12})\.", out).group(1)

    def preview_token(self):
        code, out, err = self.inherit()
        self.assertEqual((code, err), (0, ""), out)
        return self.token_of(out)

    def listing(self):
        return {os.path.relpath(os.path.join(b, f), self.claude) for b, _d, fs in os.walk(self.claude) for f in fs}

    def make_partial(self, listed, keep_unlisted=False):
        """Proyecto aplicado cuyo estado nombra solo los `listed` primeros roles de copia (Fase 12, T3). Los archivos de los roles
        que el estado no nombra se borran, o se dejan (`keep_unlisted`) intactos."""
        shutil.rmtree(self.claude, True)
        self.make_applied()
        state = json.loads(json.dumps(self.state))
        state["files"] = state["files"][:listed]
        self.write_state_obj(state)
        self.state = state
        if not keep_unlisted:
            for role in COPY_ROLES[listed:]:
                os.unlink(self.copy_paths[role])


class InheritPreviewAndConfirm(InheritBase):
    def test_the_preview_lists_and_never_touches_anything(self):
        self.make_applied()
        tc.write(os.path.join(self.claude, "agents", "mine.md"), OWN_AGENT)
        tc.write(os.path.join(self.claude, "settings.json"), "{}\n")
        before = (tc.tree_hash(self.proj), tc.tree_hash(self.target), tc.tree_hash(self.home))
        code, out, err = self.inherit()
        self.assertEqual((code, err), (0, ""))
        lines = out.splitlines()
        self.assertEqual(lines[0], "Alcance: proyecto " + self.proj)
        for role in COPY_ROLES:
            self.assertIn("Se borraria: .claude/agents/%s.md" % role, lines)
        self.assertIn("Se borraria: .claude/" + STATE_NAME, lines)
        self.assertIn("Se borraria: .claude/" + CONFIG, lines)
        self.assertNotIn("mine", out)
        self.assertNotIn("settings", out)
        self.assertRegex(out, r"Huella del borrado: [0-9a-f]{12}\.")
        self.assertNotIn("--confirm", out)
        self.assertEqual((tc.tree_hash(self.proj), tc.tree_hash(self.target), tc.tree_hash(self.home)), before)

    def test_the_right_token_deletes_the_copies_the_state_and_the_configuration_and_nothing_else(self):
        self.make_applied()
        tc.write(os.path.join(self.claude, "agents", "mine.md"), OWN_AGENT)
        tc.write(os.path.join(self.claude, "settings.json"), "{}\n")
        keep = {k: v for k, v in tc.tree_hash(self.proj).items()}
        token = self.preview_token()
        code, out, err = self.inherit("--confirm", token)
        self.assertEqual((code, err), (0, ""), out)
        self.assertEqual(out.splitlines()[0], "Alcance: proyecto " + self.proj)
        for role in COPY_ROLES:
            self.assertIn("Borrado: .claude/agents/%s.md" % role, out)
        self.assertEqual(self.listing(), {os.path.join("agents", "mine.md"), "settings.json"})
        self.assertIn("El proyecto vuelve a heredar la global", out)
        self.assertTrue(os.path.isdir(os.path.join(self.claude, "agents")))   # ninguna carpeta se borra
        self.assertTrue(os.path.isdir(self.claude))
        self.assertTrue(os.path.isdir(os.path.join(self.proj, ".git")))
        after = tc.tree_hash(self.proj)
        for rel in (os.path.join(".claude", "agents", "mine.md"), os.path.join(".claude", "settings.json")):
            self.assertEqual(after[rel], keep[rel])

    def test_a_wrong_or_stale_token_deletes_nothing(self):
        self.make_applied()
        before = tc.tree_hash(self.proj)
        code, _out, err = self.inherit("--confirm", "0123456789ab")
        self.assertEqual(code, 1)
        self.assertIn("el borrado cambio", err)
        self.assertEqual(tc.tree_hash(self.proj), before)
        token = self.preview_token()
        tc.write(self.copy_paths[COPY_ROLES[0]], "cambiada despues de la vista previa\n")
        before = tc.tree_hash(self.proj)
        code, _out, err = self.inherit("--confirm", token)
        self.assertEqual(code, 1)
        self.assertEqual(tc.tree_hash(self.proj), before)
        self.assertIn("el borrado cambio", err)

    def test_the_token_changes_with_the_project_the_state_the_config_and_every_copy(self):
        self.make_applied()
        base = self.preview_token()
        self.assertEqual(self.preview_token(), base)
        tc.write(os.path.join(self.claude, CONFIG), canon({"level": 3}).decode("ascii"))
        self.assertNotEqual(self.preview_token(), base)
        tc.write(os.path.join(self.claude, CONFIG), canon({"level": 5}).decode("ascii"))
        self.assertEqual(self.preview_token(), base)
        self.write_state_obj(dict(self.state, files=[dict(e, level=4) for e in self.state["files"]]))
        self.assertNotEqual(self.preview_token(), base)

    def test_the_token_is_checked_again_right_before_deleting(self):
        import sl_cli
        self.make_applied()
        token = self.preview_token()
        before = tc.tree_hash(self.proj)
        real = sl_cli._inherit_plan
        calls = []

        def drifting(*args):
            plan = real(*args)
            calls.append(plan["kind"])
            if len(calls) == 2:
                plan = dict(plan, fp=plan["fp"] + ["changed"])
            return plan
        code, _out, err = self.inherit("--confirm", token, patches=(mock.patch("sl_cli._inherit_plan", drifting),))
        self.assertEqual(code, 1)
        self.assertEqual(len(calls), 2)
        self.assertEqual(tc.tree_hash(self.proj), before)
        self.assertIn("el borrado cambio", err)

    def test_an_edited_copy_is_kept_with_the_state_and_the_configuration_and_the_code_is_1(self):
        self.make_applied()
        edited = self.copy_paths[COPY_ROLES[1]]
        tc.write(edited, "editada a mano\n")
        edited_hash = tc.tree_hash(self.proj)[os.path.relpath(edited, self.proj)]
        code, out, err = self.inherit()
        self.assertEqual((code, err), (0, ""))
        self.assertIn("Se deja (no es lo que escribio SyncLayer): .claude/agents/%s.md" % COPY_ROLES[1], out)
        self.assertNotIn("Se borraria: .claude/" + STATE_NAME, out)
        token = self.token_of(out)
        code, out, err = self.inherit("--confirm", token)
        self.assertEqual(code, 1)
        self.assertIn("Se conservan el estado y la configuracion del proyecto", err)
        self.assertEqual(self.listing(), {os.path.join("agents", COPY_ROLES[1] + ".md"), STATE_NAME, CONFIG})
        self.assertEqual(tc.tree_hash(self.proj)[os.path.relpath(edited, self.proj)], edited_hash)
        # tras arreglarlo a mano (borrar la copia editada) repetir termina el trabajo
        os.unlink(edited)
        token = self.preview_token()
        code, out, _err = self.inherit("--confirm", token)
        self.assertEqual(code, 0, out)
        self.assertEqual(self.listing(), set())

    def test_a_copy_that_is_already_gone_is_not_an_error(self):
        self.make_applied()
        os.unlink(self.copy_paths[COPY_ROLES[0]])
        token = self.preview_token()
        code, out, err = self.inherit("--confirm", token)
        self.assertEqual((code, err), (0, ""), out)
        self.assertEqual(self.listing(), set())

    def test_crlf_in_a_copy_still_counts_as_the_same_content(self):
        self.make_applied()
        path = self.copy_paths[COPY_ROLES[0]]
        with open(path, "wb") as f:
            f.write(copy_text(COPY_ROLES[0]).replace(b"\n", b"\r\n"))
        token = self.preview_token()
        code, _out, _err = self.inherit("--confirm", token)
        self.assertEqual(code, 0)
        self.assertFalse(os.path.exists(path))

    def test_aliases_in_schema_3_delete_the_copies_at_their_alias_names(self):
        dests = {COPY_ROLES[0]: "mapa-x", COPY_ROLES[1]: "obrero-y"}
        self.make_applied(dests=dests)
        self.assertTrue(os.path.isfile(os.path.join(self.claude, "agents", "mapa-x.md")))
        token = self.preview_token()
        code, out, err = self.inherit("--confirm", token)
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn("Borrado: .claude/agents/mapa-x.md", out)
        self.assertEqual(self.listing(), set())

    def test_a_valid_state_with_an_invalid_configuration_deletes_the_copies_and_the_state_but_keeps_the_config(self):
        self.make_applied()
        tc.write(os.path.join(self.claude, CONFIG),
                 canon({"level": 5, "aliases": {nm.ROLES[0]: "mapa-x"}}).decode("ascii"))
        token = self.preview_token()
        code, out, err = self.inherit("--confirm", token)
        self.assertEqual(code, 1)
        self.assertIn("no es una configuracion valida de solo level", err)
        self.assertEqual(self.listing(), {CONFIG})

    def test_repeating_it_when_nothing_is_left_does_nothing_and_exits_0(self):
        self.make_applied()
        code, out, _err = self.inherit("--confirm", self.preview_token())
        self.assertEqual(code, 0)
        before = tc.tree_hash(self.proj)
        for extra in ([], ["--confirm", "0123456789ab"]):
            with self.subTest(extra=extra):
                code, out, err = self.inherit(*extra)
                self.assertEqual((code, err), (0, ""))
                self.assertIn("Nada que quitar", out)
                self.assertEqual(tc.tree_hash(self.proj), before)

    def test_without_a_state_and_with_own_files_named_like_the_copies_nothing_is_deleted(self):
        import sl_cli
        self.make_applied(state=False)   # la configuracion y archivos agents/<rol>.md, sin estado: no se sabe de quien son
        before = tc.tree_hash(self.proj)
        for extra in ([], ["--confirm", "0123456789ab"]):
            with self.subTest(extra=extra):
                code, out, err = self.inherit(*extra)
                self.assertEqual(code, 1)
                self.assertIn(sl_cli.MSG_INHERIT_ORPHANS, err)
                self.assertNotIn(sl_cli.MSG_INHERIT_STATE, err)
                self.assertNotIn("Huella", out)
                self.assertEqual(tc.tree_hash(self.proj), before)

    def test_an_own_file_named_like_a_vigent_alias_blocks_the_config_only_delete_too(self):
        import sl_cli
        tc.write(os.path.join(self.target, CONFIG), canon({"aliases": {COPY_ROLES[0]: "mapa-x"}}).decode("ascii"))
        self.make_applied(state=False, copies=False)
        tc.write(os.path.join(self.target, CONFIG), canon({"aliases": {COPY_ROLES[0]: "mapa-x"}}).decode("ascii"))
        tc.write(os.path.join(self.claude, "agents", "mapa-x.md"), "mio\n")
        before = tc.tree_hash(self.proj)
        code, _out, err = self.inherit()
        self.assertEqual(code, 1)
        self.assertIn(sl_cli.MSG_INHERIT_ORPHANS, err)
        self.assertEqual(tc.tree_hash(self.proj), before)
        # y el alias instalado segun el estado de la global (aunque el configurado ya sea otro)
        os.unlink(os.path.join(self.claude, "agents", "mapa-x.md"))
        tc.write(os.path.join(self.target, CONFIG), canon({}).decode("ascii"))
        tc.write_state(self.target, 3, {"agents/%s.md" % COPY_ROLES[0]: "agents/viejo-z.md"})
        tc.write(os.path.join(self.claude, "agents", "viejo-z.md"), "mio\n")
        before = tc.tree_hash(self.proj)
        code, _out, err = self.inherit()
        self.assertEqual(code, 1)
        self.assertIn(sl_cli.MSG_INHERIT_ORPHANS, err)
        self.assertEqual(tc.tree_hash(self.proj), before)


class InheritConfigOnly(InheritBase):
    """Estado AUSENTE, configuracion de proyecto valida (solo level) y ninguna copia propia: se puede quitar SOLO la
    configuracion, con huella y confirmacion."""

    def unapplied(self, level=3):
        self.make_applied(level=level, state=False, copies=False)

    def test_preview_lists_only_the_configuration_and_confirm_deletes_only_it(self):
        import sl_cli
        self.unapplied()
        tc.write(os.path.join(self.claude, "agents", "mine.md"), OWN_AGENT)
        tc.write(os.path.join(self.claude, "settings.json"), "{}\n")
        before = tc.tree_hash(self.proj)
        code, out, err = self.inherit()
        self.assertEqual((code, err), (0, ""))
        lines = out.splitlines()
        self.assertEqual(lines[0], "Alcance: proyecto " + self.proj)
        self.assertIn("Se borraria: .claude/" + CONFIG, lines)
        self.assertIn(sl_cli.MSG_INHERIT_CONFIG_ONLY, lines)
        self.assertEqual([l for l in lines if l.startswith("Se borraria")], ["Se borraria: .claude/" + CONFIG])
        self.assertEqual(tc.tree_hash(self.proj), before)
        token = self.token_of(out)
        code, out, err = self.inherit("--confirm", token)
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn("Borrado: .claude/" + CONFIG, out)
        self.assertEqual(self.listing(), {os.path.join("agents", "mine.md"), "settings.json"})
        self.assertTrue(os.path.isdir(os.path.join(self.claude, "agents")))

    def test_a_wrong_token_or_a_change_since_the_preview_deletes_nothing(self):
        self.unapplied()
        before = tc.tree_hash(self.proj)
        code, _out, err = self.inherit("--confirm", "0123456789ab")
        self.assertEqual(code, 1)
        self.assertIn("el borrado cambio", err)
        self.assertEqual(tc.tree_hash(self.proj), before)
        token = self.preview_token()
        tc.write(os.path.join(self.claude, CONFIG), canon({"level": 2}).decode("ascii"))
        before = tc.tree_hash(self.proj)
        self.assertEqual(self.inherit("--confirm", token)[0], 1)
        self.assertEqual(tc.tree_hash(self.proj), before)
        # un archivo con nombre de copia que aparece despues de la vista previa
        token = self.preview_token()
        tc.write(os.path.join(self.claude, "agents", COPY_ROLES[0] + ".md"), "mio\n")
        before = tc.tree_hash(self.proj)
        self.assertEqual(self.inherit("--confirm", token)[0], 1)
        self.assertEqual(tc.tree_hash(self.proj), before)
        os.unlink(os.path.join(self.claude, "agents", COPY_ROLES[0] + ".md"))
        # un estado que aparece despues de la vista previa
        token = self.preview_token()
        tc.write(os.path.join(self.claude, STATE_NAME), "{}")
        before = tc.tree_hash(self.proj)
        self.assertEqual(self.inherit("--confirm", token)[0], 1)
        self.assertEqual(tc.tree_hash(self.proj), before)

    def test_the_token_is_recomputed_right_before_deleting(self):
        self.unapplied()
        token = self.preview_token()
        before = tc.tree_hash(self.proj)
        import sl_cli
        real = sl_cli._inherit_plan
        calls = []

        def drifting(*args):
            plan = real(*args)
            calls.append(plan["kind"])
            return dict(plan, fp=plan["fp"] + ["x"]) if len(calls) == 2 else plan
        code, _out, err = self.inherit("--confirm", token, patches=(mock.patch("sl_cli._inherit_plan", drifting),))
        self.assertEqual((code, calls), (1, ["config", "config"]))
        self.assertEqual(tc.tree_hash(self.proj), before)

    def test_an_invalid_or_richer_configuration_or_an_invalid_state_is_not_deleted(self):
        import sl_cli
        bad = {"empty-object": "{}\n", "more-keys": canon({"level": 2, "plans_dir": "notas/planes"}).decode("ascii"),
               "bad-json": "{" + SECRET, "level-9": '{"level": 9}\n'}
        for name, text in bad.items():
            with self.subTest(config=name):
                shutil.rmtree(self.claude, True)
                tc.write(os.path.join(self.claude, CONFIG), text)
                before = tc.tree_hash(self.proj)
                for extra in ([], ["--confirm", "0123456789ab"]):
                    code, out, err = self.inherit(*extra)
                    self.assertEqual(code, 1)
                    self.assertIn(sl_cli.MSG_INHERIT_NO_STATE_CONFIG, err)
                    self.assertNotIn(SECRET, out + err)
                    self.assertNotIn("Huella", out)
                    self.assertEqual(tc.tree_hash(self.proj), before)
        # un estado ilegible o invalido (no ausente) sigue siendo el rechazo de siempre
        shutil.rmtree(self.claude, True)
        self.make_applied(state=False, copies=False)
        tc.write(os.path.join(self.claude, STATE_NAME), "{" + SECRET)
        before = tc.tree_hash(self.proj)
        code, out, err = self.inherit()
        self.assertEqual(code, 1)
        self.assertIn(sl_cli.MSG_INHERIT_STATE, err)
        self.assertEqual(tc.tree_hash(self.proj), before)

    def test_the_nothing_messages_do_not_claim_there_are_no_copies_when_there_are(self):
        import sl_cli
        shutil.rmtree(self.claude, True)
        code, out, _err = self.inherit()
        self.assertEqual((code, out.splitlines()[-1]), (0, sl_cli.MSG_INHERIT_NOTHING))
        self.assertIn("ni copias", sl_cli.MSG_INHERIT_NOTHING)
        tc.write(os.path.join(self.claude, "agents", COPY_ROLES[0] + ".md"), "mio\n")
        before = tc.tree_hash(self.proj)
        code, out, _err = self.inherit()
        self.assertEqual((code, out.splitlines()[-1]), (0, sl_cli.MSG_INHERIT_NOTHING_ORPHANS))
        self.assertNotIn("ni copias", sl_cli.MSG_INHERIT_NOTHING_ORPHANS)
        self.assertEqual(tc.tree_hash(self.proj), before)

    def test_repeating_after_the_config_only_delete_does_nothing(self):
        self.unapplied()
        self.assertEqual(self.inherit("--confirm", self.preview_token())[0], 0)
        code, out, _err = self.inherit()
        self.assertEqual(code, 0)
        self.assertIn("Nada que quitar", out)

    def test_status_after_inheriting_shows_the_global_origin(self):
        tc.write_state(self.target, 2)
        tc.write_agents(self.target)
        self.make_applied()
        code, _out, _err = self.inherit("--confirm", self.preview_token())
        self.assertEqual(code, 0)
        out, _r = StatusWithTheProjectTrial.status(self, tc.done(tc.summary(i=12)))
        self.assertEqual(line_of(out, EFFECTIVE), "2 (origen: global)")
        self.assertEqual(line_of(out, PROJECT_CONFIGURED), "no tiene (hereda la global)")
        self.assertEqual(line_of(out, PROJECT_INSTALLED), "sin copias")
        self.assertEqual(line_of(out, "Pendiente de aplicar (proyecto): "), "no aplica")

    def test_no_project_means_exit_1_with_the_reason_and_nothing_touched(self):
        before = self.snapshot()
        for cwd in (None, self.home, self.target, os.path.join(self.tmp, "nope")):
            with self.subTest(cwd=cwd):
                code, out, err = self.inherit(cwd=cwd)
                self.assertEqual((code, out), (1, ""))
                self.assertIn("no hay proyecto aqui", err)
        self.assertEqual(self.snapshot(), before)

    def test_it_never_asks_for_a_path_and_never_forces_the_global(self):
        for args in (["level", "--inherit", "--global"], ["level", "3", "--inherit"], ["level", "--confirm", tc.TOKEN]):
            with self.subTest(args=args):
                code, _out, _err = self.go(args, Dispatch(tc.done("x")))
                self.assertEqual(code, 2)


class InheritForeignAgents(InheritBase):
    """Agentes del proyecto con nombres de SyncLayer (por `name:` o por archivo) o sin verificar: sin estado no se ofrece
    ningun borrado; con estado se borra lo de SyncLayer pero no se dice que el proyecto hereda la global."""

    def foreign_variants(self):
        def named(name):
            return "---\nname: %s\n---\ncuerpo\n" % name
        return {
            "guarded-name-in-another-file": ("x.md", named(nm.QA)),
            "role-name-in-another-file": ("x.md", named(nm.PLANNER)),
            "uppercase-name": ("Y.md", named(nm.PLANNER.upper())),
            "no-frontmatter": ("z.md", "sin frontmatter\n"),
            "subfolder": (os.path.join("sub", "inner.md"), OWN_AGENT),
        }

    def put(self, rel, text):
        tc.write(os.path.join(self.claude, "agents", rel), text)

    def test_without_state_no_deletion_is_offered_next_to_a_foreign_agent(self):
        for label, (rel, text) in self.foreign_variants().items():
            with self.subTest(case=label):
                shutil.rmtree(self.claude, True)
                self.make_applied(state=False, copies=False)
                self.put(rel, text)
                before = tc.tree_hash(self.proj)
                for extra in ([], ["--confirm", "0123456789ab"]):
                    code, out, err = self.inherit(*extra)
                    self.assertEqual(code, 1, (label, out, err))
                    self.assertIn("no se borro nada", err)
                    self.assertNotIn("Se borraria", out)
                    self.assertNotIn("Huella", out)
                self.assertEqual(tc.tree_hash(self.proj), before)

    def test_without_state_an_own_agent_with_a_valid_frontmatter_does_not_block(self):
        self.make_applied(state=False, copies=False)
        self.put("mine.md", OWN_AGENT)
        code, out, err = self.inherit()
        self.assertEqual((code, err), (0, ""), out)
        code, out, err = self.inherit("--confirm", self.token_of(out))
        self.assertEqual((code, err), (0, ""), out)
        self.assertEqual(self.listing(), {os.path.join("agents", "mine.md")})

    def test_with_state_the_leftovers_are_reported_and_the_exit_is_1(self):
        import sl_cli
        for label, (rel, text) in self.foreign_variants().items():
            with self.subTest(case=label):
                shutil.rmtree(self.claude, True)
                self.make_applied()
                self.put(rel, text)
                token = self.preview_token()
                code, out, err = self.inherit("--confirm", token)
                self.assertEqual(code, 1, (label, out, err))
                self.assertIn(sl_cli.MSG_INHERIT_FOREIGN_LEFT, err)
                self.assertNotIn(sl_cli.MSG_INHERIT_DONE, out + err)
                for role in COPY_ROLES:
                    self.assertIn("Borrado: .claude/agents/%s.md" % role, out)
                self.assertEqual(self.listing(), {os.path.join("agents", rel)})

    def test_the_happy_path_still_says_done(self):
        import sl_cli
        self.make_applied()
        self.put("mine.md", OWN_AGENT)
        code, out, err = self.inherit("--confirm", self.preview_token())
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn(sl_cli.MSG_INHERIT_DONE, out)

    def test_a_guarded_role_file_left_behind_is_reported(self):
        """El archivo con el nombre de un rol con guarda (el que el modo proyecto nunca copia) tambien cuenta."""
        import sl_cli
        self.make_applied()
        self.put(nm.QA + ".md", copy_text(nm.QA).decode("ascii"))
        code, out, err = self.inherit("--confirm", self.preview_token())
        self.assertEqual(code, 1, (out, err))
        self.assertIn(sl_cli.MSG_INHERIT_FOREIGN_LEFT, err)
        self.assertEqual(self.listing(), {os.path.join("agents", nm.QA + ".md")})


class CopyRoles(unittest.TestCase):
    def test_the_copy_roles_are_the_unguarded_ones_that_depend_on_the_level(self):
        import sl_cli
        guarded = sl_cli._guarded_roles(ROLES)
        self.assertEqual(sorted(sl_cli._copy_roles(ROLES, guarded)), sorted(COPY_ROLES))
        with mock.patch.object(sl_cli, "_level_agents", return_value=[COPY_ROLES[0]]):
            self.assertEqual(sl_cli._copy_roles(ROLES, guarded), [COPY_ROLES[0]])
        with mock.patch.object(sl_cli, "_level_agents", return_value=None):
            self.assertEqual(sorted(sl_cli._copy_roles(ROLES, guarded)), sorted(COPY_ROLES))


class RejectedProjectWarning(ScopeBase):
    """Una carpeta con .claude/synclayer-config.json que _resolve_project rechaza cae a la global: lo dice por stderr con un
    motivo fijo, sin la ruta, y el exit no cambia."""

    def reject(self):
        self.project_config()
        tc.write(os.path.join(self.claude, "hooks", "agent_guard.py"), "x\n")   # marca de instalacion global

    def test_a_rejected_root_with_a_config_warns_and_keeps_the_exit(self):
        import sl_cli
        self.reject()
        for command in (["dryrun"], ["apply"]):
            with self.subTest(command=command):
                runner = Dispatch(tc.done(tc.summary()))
                code, out, err = self.go(command, runner)
                self.assertEqual(out.splitlines()[0], "Alcance: global")
                self.assertEqual(runner.kinds(), ["global"])
                self.assertIn(sl_cli.MSG_PROJECT_REJECTED % sl_cli.PROJECT_MESSAGES["global_marks"], err.splitlines())
                self.assertNotIn(self.proj, err)
                self.assertNotIn(self.tmp, err)
                self.assertEqual(code, 0, (out, err))

    def test_no_warning_without_a_config_or_with_a_usable_project_or_with_global(self):
        import sl_cli
        tc.write(os.path.join(self.claude, "hooks", "agent_guard.py"), "x\n")
        code, _out, err = self.go(["dryrun"], Dispatch(tc.done(tc.summary())))
        self.assertEqual((code, err), (0, ""))
        shutil.rmtree(self.claude, True)
        self.project_config()
        code, _out, err = self.go(["dryrun"], Dispatch(tc.done(tc.summary())))
        self.assertNotIn(sl_cli.MSG_PROJECT_REJECTED.split("(")[0], err)
        self.reject()
        code, _out, err = self.go(["dryrun", "--global"], Dispatch(tc.done(tc.summary())))
        self.assertEqual((code, err), (0, ""))


class InheritHostileState(InheritBase):
    """El estado del proyecto es entrada no confiable: cualquier rareza deja el arbol intacto, con y sin huella."""

    def assert_nothing_is_deleted(self, label):
        before = tc.tree_hash(self.proj)
        outside = tc.tree_hash(self.work)
        for extra in ([], ["--confirm", "0123456789ab"]):
            code, out, err = self.inherit(*extra)
            self.assertEqual(code, 1, (label, out, err))
            self.assertIn("no se borro nada", err, label)
            self.assertNotIn("Huella", out, label)
            self.assertNotIn("Se borraria", out, label)
            self.assertEqual(tc.tree_hash(self.proj), before, label)
            self.assertEqual(tc.tree_hash(self.work), outside, label)

    def mutated(self, label, change):
        """Reconstruye un proyecto aplicado y le aplica `change(estado)`; el arbol debe quedar intacto."""
        shutil.rmtree(self.claude, True)
        self.make_applied()
        state = json.loads(json.dumps(self.state))
        change(state)
        self.write_state_obj(state)
        self.assert_nothing_is_deleted(label)

    def test_malformed_and_closed_key_violations(self):
        def top_extra(s): s["extra"] = 1

        def entry_extra(s): s["files"][0]["extra"] = 1

        def entry_missing(s): del s["files"][0]["written"]

        def schema_1(s): s["schema"] = 1

        def schema_bool(s): s["schema"] = True

        def algorithm(s): s["algorithm"] = "md5"

        def eol(s): s["eol"] = "crlf"

        def fixed_role(s): s["files"][0]["path"] = "agents/%s.md" % nm.REVIEWER

        def invented(s): s["files"][0]["path"] = "agents/inventado.md"

        def more(s): s["files"] = s["files"] + [dict(s["files"][0])]

        def duplicate(s): s["files"][1] = dict(s["files"][0])

        def empty(s): s["files"] = []

        def not_list(s): s["files"] = {"a": 1}

        def bad_hash(s): s["files"][0]["written"] = "G" * 64

        def short_hash(s): s["files"][0]["sha256"] = "ab"

        def upper_hash(s): s["files"][0]["written"] = "A" * 64

        def level_9(s): s["files"][0]["level"] = 9

        def level_bool(s): s["files"][0]["level"] = True

        def path_outside(s): s["files"][0]["path"] = "agents/%s.md" % nm.QA

        def path_traversal(s): s["files"][0]["path"] = "agents/../../x.md"

        def path_other_folder(s): s["files"][0]["path"] = "hooks/agent_guard.py"

        def path_not_text(s): s["files"][0]["path"] = 7

        cases = {fn.__name__: fn for fn in (top_extra, entry_extra, entry_missing, schema_1, schema_bool, algorithm, eol,
                                           fixed_role, invented, more, duplicate, empty, not_list, bad_hash, short_hash, upper_hash, level_9,
                                           level_bool, path_outside, path_traversal, path_other_folder, path_not_text)}
        for label, change in cases.items():
            with self.subTest(case=label):
                self.mutated(label, change)

    def test_dest_that_leaves_agents_or_is_not_a_valid_alias(self):
        for label, dest in (("dotdot", "agents/../x.md"), ("nested", "agents/a/b.md"), ("upper", "agents/Mapa.md"),
                            ("backslash", "agents" + chr(92) + "x.md"), ("absolute", "/etc/x.md"), ("empty", "agents/.md"),
                            ("no-ext", "agents/mapa"), ("other-folder", "skills/mapa.md"),
                            ("reserved", "agents/explore.md"), ("yaml", "agents/true.md"), ("device", "agents/con.md"),
                            ("guard-role", "agents/%s.md" % nm.QA), ("other-role", "agents/%s.md" % COPY_ROLES[1]),
                            ("contains-role", "agents/mi-%s.md" % COPY_ROLES[1]), ("type-marker", "agents/a__type.md"),
                            ("long", "agents/" + "a" * 70 + ".md"), ("stream", "agents/x:y.md")):
            with self.subTest(dest=label):
                shutil.rmtree(self.claude, True)
                self.make_applied(dests={COPY_ROLES[0]: "mapa-x"})
                state = json.loads(json.dumps(self.state))
                state["files"][0]["dest"] = dest
                self.write_state_obj(state)
                self.assert_nothing_is_deleted(label)

    def test_two_entries_with_the_same_alias_are_refused(self):
        for label, second in (("same", "mapa-x"), ):
            with self.subTest(case=label):
                shutil.rmtree(self.claude, True)
                self.make_applied(dests={COPY_ROLES[0]: "mapa-x", COPY_ROLES[1]: "obrero-y"})
                state = json.loads(json.dumps(self.state))
                for entry in state["files"]:
                    if entry["path"] == "agents/%s.md" % COPY_ROLES[1]:
                        entry["dest"] = "agents/%s.md" % second
                self.write_state_obj(state)
                self.assert_nothing_is_deleted(label)

    def test_an_alias_that_is_no_longer_the_vigent_one_is_deleted_and_marked(self):
        """Un alias valido que ya no es el configurado ni el instalado se acepta: la proteccion es el hash igual a lo escrito y
        la ruta de la lista cerrada. El listado marca esa entrada como alias anterior y el proyecto queda sin archivos."""
        for label, config in (("changed", {"aliases": {COPY_ROLES[0]: "mapa-z"}}), ("removed", {})):
            with self.subTest(case=label):
                shutil.rmtree(self.claude, True)
                self.make_applied(dests={COPY_ROLES[0]: "mapa-x"})
                tc.write(os.path.join(self.target, CONFIG), canon(config).decode("ascii"))
                code, out, err = self.inherit()
                self.assertEqual((code, err), (0, ""), out)
                self.assertIn("Se borraria: .claude/agents/mapa-x.md (alias anterior)", out.splitlines())
                for role in COPY_ROLES[1:]:
                    self.assertIn("Se borraria: .claude/agents/%s.md" % role, out.splitlines())
                code, out, err = self.inherit("--confirm", self.token_of(out))
                self.assertEqual((code, err), (0, ""), out)
                self.assertEqual(self.listing(), set())
        # con el alias vigente no hay marca
        shutil.rmtree(self.claude, True)
        self.make_applied(dests={COPY_ROLES[0]: "mapa-x"})
        code, out, err = self.inherit()
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn("Se borraria: .claude/agents/mapa-x.md", out.splitlines())
        self.assertNotIn("alias anterior", out)

    def test_an_invalid_alias_in_the_state_is_still_refused_even_if_an_old_alias_is_accepted(self):
        self.make_applied(dests={COPY_ROLES[0]: "mapa-x"})
        state = json.loads(json.dumps(self.state))
        state["files"][0]["dest"] = "agents/Bad_Name!.md"
        self.write_state_obj(state)
        self.assert_nothing_is_deleted("bad-alias")

    def test_state_that_is_not_json_or_not_a_regular_file_or_too_big(self):
        for label, body in (("garbage", "{" + SECRET), ("array", "[]"), ("empty", ""), ("nan", '{"schema": NaN}'),
                            ("duplicate-key", '{"schema": 2, "schema": 2}'), ("null", "null"),
                            ("big", " " * 70000), ("not-utf8", None)):
            with self.subTest(case=label):
                shutil.rmtree(self.claude, True)
                self.make_applied()
                path = os.path.join(self.claude, STATE_NAME)
                with open(path, "wb") as f:
                    f.write(b"\xff\xfe\x00" if body is None else body.encode("ascii"))
                self.assert_nothing_is_deleted(label)
        shutil.rmtree(self.claude, True)
        self.make_applied()
        os.unlink(os.path.join(self.claude, STATE_NAME))
        os.mkdir(os.path.join(self.claude, STATE_NAME))
        self.assert_nothing_is_deleted("state-is-a-folder")

    def test_a_state_naming_roles_with_the_hash_of_a_foreign_file_cannot_reach_beyond_the_copy_names(self):
        """Un estado preparado por un repositorio solo puede nombrar archivos de la forma agents/<nombre valido>.md bajo
        .claude: una ruta fuera de esa lista cerrada no existe como destino de borrado."""
        import sl_cli
        for rel in ("../outside.md", "agents/../../outside.md", "agents/a/b.md", "agents/Upper.md", "hooks/x.md",
                    "synclayer-source.json", "agents/.md", "agents/" + "a" * 65 + ".md", "agents/x.md ",
                    "agents/x.md/", "CLAUDE.md", "settings.json", ""):
            with self.subTest(rel=rel):
                self.assertEqual(sl_cli._inspect_owned(self.proj, sl_cli.PROJECT_DIR, rel), ("bad", None))
                self.assertEqual(sl_cli._delete_owned(self.proj, sl_cli.PROJECT_DIR, rel, SHA0), "kept")


class InheritPartialState(InheritBase):
    """Fase 12, T3 (D48, U9 a U14): un estado que nombra un subconjunto no vacio de los roles de copia vale, como en el
    instalador (Read-State) y en status (_project_state_ok); un archivo de copia que el estado no nombra se conserva."""

    def test_u9_a_state_with_one_to_four_roles_deletes_those_copies_the_state_and_the_configuration(self):
        for listed in range(1, len(COPY_ROLES)):
            with self.subTest(listed=listed):
                self.make_partial(listed)
                code, out, err = self.inherit()
                self.assertEqual((code, err), (0, ""), out)
                for role in COPY_ROLES[:listed]:
                    self.assertIn("Se borraria: .claude/agents/%s.md" % role, out.splitlines())
                self.assertIn("Se borraria: .claude/" + STATE_NAME, out.splitlines())
                self.assertIn("Se borraria: .claude/" + CONFIG, out.splitlines())
                self.assertNotIn("no figura", out)
                code, out, err = self.inherit("--confirm", self.token_of(out))
                self.assertEqual((code, err), (0, ""), out)
                self.assertEqual(self.listing(), set())

    def test_u10_a_copy_file_that_the_state_does_not_name_is_kept_and_blocks_the_state_and_the_configuration(self):
        for label, alias in (("role", None), ("alias", "mapa-x")):
            with self.subTest(case=label):
                self.make_partial(1, keep_unlisted=True)
                unlisted = COPY_ROLES[1]
                if alias is not None:
                    tc.write(os.path.join(self.target, CONFIG), canon({"aliases": {unlisted: alias}}).decode("ascii"))
                    os.rename(self.copy_paths[unlisted], os.path.join(self.claude, "agents", alias + ".md"))
                    unlisted = alias
                kept = os.path.join(self.claude, "agents", unlisted + ".md")
                kept_bytes = read_bytes(kept)
                code, out, err = self.inherit()
                self.assertEqual((code, err), (0, ""), out)
                self.assertIn("Se deja (no figura en el estado del proyecto): .claude/agents/%s.md" % unlisted, out.splitlines())
                self.assertIn("Se conservan: .claude/%s y la configuracion del proyecto" % STATE_NAME, out)
                code, out, err = self.inherit("--confirm", self.token_of(out))
                self.assertEqual(code, 1, out + err)
                for role in COPY_ROLES[:1]:
                    self.assertIn("Borrado: .claude/agents/%s.md" % role, out)
                    self.assertFalse(os.path.exists(self.copy_paths[role]))
                self.assertEqual(self.listing(), {os.path.join("agents", unlisted + ".md"),
                                                  os.path.join("agents", COPY_ROLES[2] + ".md"), STATE_NAME, CONFIG})
                self.assertEqual(read_bytes(kept), kept_bytes)

    def test_u10_the_unlisted_file_enters_the_token(self):
        self.make_partial(1, keep_unlisted=True)
        with_file = self.preview_token()
        self.make_partial(1)
        self.assertNotEqual(self.preview_token(), with_file)

    def test_u10_an_unlisted_copy_that_is_a_link_is_never_followed_or_deleted(self):
        self.make_partial(1, keep_unlisted=True)
        twin = os.path.join(self.tmp, "twin.md")
        os.link(self.copy_paths[COPY_ROLES[1]], twin)
        keep = tc.tree_hash(self.claude)
        code, out, err = self.inherit("--confirm", "0123456789ab")
        self.assertEqual(code, 1)
        self.assertEqual(tc.tree_hash(self.claude), keep)
        code, out, err = self.inherit()
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn("Se deja (no figura en el estado del proyecto): .claude/agents/%s.md" % COPY_ROLES[1], out.splitlines())
        code, out, err = self.inherit("--confirm", self.token_of(out))
        self.assertEqual(code, 1, out + err)
        for role in COPY_ROLES[:1]:
            self.assertIn("Borrado: .claude/agents/%s.md" % role, out)
            self.assertFalse(os.path.exists(self.copy_paths[role]))
        self.assertTrue(os.path.exists(self.copy_paths[COPY_ROLES[1]]))
        self.assertTrue(os.path.exists(os.path.join(self.claude, STATE_NAME)))

    def test_u10_a_kept_configuration_does_not_hide_a_foreign_agent_that_is_left(self):
        """Fase 12, T3 (revision de seguridad, Low): con la configuracion `kept` (rama `partial`) tambien se avisa de un agente ajeno."""
        import sl_cli
        self.make_applied()
        tc.write(os.path.join(self.claude, CONFIG), "{}\n")
        tc.write(os.path.join(self.claude, "agents", nm.QA + ".md"), copy_text(nm.QA).decode("ascii"))
        code, out, err = self.inherit("--confirm", self.preview_token())
        self.assertEqual(code, 1, (out, err))
        self.assertIn(sl_cli.MSG_INHERIT_CONFIG_KEPT, err)
        self.assertIn(sl_cli.MSG_INHERIT_FOREIGN_LEFT, err)
        self.assertNotIn(sl_cli.MSG_INHERIT_DONE, out + err)

    def test_u10_a_kept_configuration_alone_says_only_that(self):
        import sl_cli
        self.make_applied()
        tc.write(os.path.join(self.claude, CONFIG), "{}\n")
        code, out, err = self.inherit("--confirm", self.preview_token())
        self.assertEqual(code, 1, (out, err))
        self.assertIn(sl_cli.MSG_INHERIT_CONFIG_KEPT, err)
        self.assertNotIn(sl_cli.MSG_INHERIT_FOREIGN_LEFT, err)

    def test_u10_an_unlisted_file_says_the_user_must_remove_or_rename_it(self):
        """Fase 12, T3 (revision, Minor 5): repetir el comando no sirve hasta quitar o renombrar el archivo no nombrado."""
        import sl_cli
        self.make_partial(1, keep_unlisted=True)
        code, out, err = self.inherit("--confirm", self.preview_token())
        self.assertEqual(code, 1, (out, err))
        self.assertIn(sl_cli.MSG_INHERIT_UNLISTED_KEPT, err)
        self.assertNotIn(sl_cli.MSG_INHERIT_KEPT, err)
        self.assertNotIn(self.proj, sl_cli.MSG_INHERIT_UNLISTED_KEPT)
        self.assertIn("quita o renombra", sl_cli.MSG_INHERIT_UNLISTED_KEPT)

    def test_u10_nothing_to_delete_and_only_an_unlisted_file_says_the_user_must_remove_or_rename_it(self):
        """Fase 12, cierre (revision, hallazgo H2): sin nada que borrar y con solo un archivo no nombrado, la rama de `MSG_INHERIT_NO_OPS`
        tambien dice que repetir el comando no sirve hasta quitar o renombrar el archivo."""
        import sl_cli
        self.make_partial(1, keep_unlisted=True)
        for role in COPY_ROLES[:1]:
            os.unlink(self.copy_paths[role])
        for args in ((), ("--confirm", "0123456789ab")):
            with self.subTest(args=args):
                code, out, err = self.inherit(*args)
                self.assertEqual(code, 1, (out, err))
                self.assertIn(sl_cli.MSG_INHERIT_NO_OPS, err)
                self.assertIn(sl_cli.MSG_INHERIT_UNLISTED_KEPT, err)
        self.assertTrue(os.path.exists(self.copy_paths[COPY_ROLES[1]]))

    def test_u10_nothing_to_delete_without_an_unlisted_file_keeps_only_the_no_ops_message(self):
        import sl_cli
        self.make_applied()
        with open(self.copy_paths[COPY_ROLES[0]], "ab") as f:
            f.write(b"x" + chr(10).encode())
        for role in COPY_ROLES[1:]:
            os.unlink(self.copy_paths[role])
        code, out, err = self.inherit()
        self.assertEqual(code, 1, (out, err))
        self.assertIn(sl_cli.MSG_INHERIT_NO_OPS, err)
        self.assertNotIn(sl_cli.MSG_INHERIT_UNLISTED_KEPT, err)

    def test_u10_an_unlisted_file_that_cannot_be_checked_blocks_the_state_and_the_configuration(self):
        """Fase 12, cierre (revision de seguridad, Low): un error de lstat distinto de 'no existe' en un archivo de copia no nombrado no es
        'ausente': se conserva como no verificable y el estado y la configuracion no se borran."""
        import sl_cli
        self.make_partial(1, keep_unlisted=True)
        blocked = os.path.normcase(self.copy_paths[COPY_ROLES[1]])
        real = os.lstat

        def lstat(path, *a, **k):
            if os.path.normcase(os.fspath(path)) == blocked:
                raise PermissionError(13, "denegado")
            return real(path, *a, **k)

        before = tc.tree_hash(self.proj)
        patches = (mock.patch("os.lstat", lstat),)
        code, out, err = self.inherit(patches=patches)
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn(sl_cli.MSG_UNVERIFIABLE_COPY % (".claude", "agents/%s.md" % COPY_ROLES[1]), out.splitlines())
        self.assertIn("Se conservan: .claude/%s y la configuracion del proyecto" % STATE_NAME, out)
        self.assertNotIn("Se borraria: .claude/" + STATE_NAME, out)
        code, out2, err = self.inherit("--confirm", self.token_of(out), patches=patches)
        self.assertEqual(code, 1, (out2, err))
        self.assertIn(sl_cli.MSG_INHERIT_UNLISTED_KEPT, err)
        self.assertTrue(os.path.exists(os.path.join(self.claude, STATE_NAME)))
        self.assertTrue(os.path.exists(os.path.join(self.claude, CONFIG)))
        self.assertTrue(os.path.exists(self.copy_paths[COPY_ROLES[1]]))
        for role in COPY_ROLES[:1]:
            self.assertFalse(os.path.exists(self.copy_paths[role]))
        self.assertNotEqual(tc.tree_hash(self.proj), before)

    def test_u10_a_missing_unlisted_file_is_still_ignored(self):
        """Contraste: 'no existe' (FileNotFoundError) sigue siendo ausente y no bloquea nada."""
        self.make_partial(1)
        code, out, err = self.inherit()
        self.assertEqual((code, err), (0, ""), out)
        self.assertNotIn("no se pudo verificar", out)
        self.assertIn("Se borraria: .claude/" + STATE_NAME, out.splitlines())

    def test_u10_an_edited_copy_keeps_the_review_message(self):
        import sl_cli
        self.make_applied()
        with open(self.copy_paths[COPY_ROLES[0]], "ab") as f:
            f.write(b"x\n")
        code, out, err = self.inherit("--confirm", self.preview_token())
        self.assertEqual(code, 1, (out, err))
        self.assertIn(sl_cli.MSG_INHERIT_KEPT, err)
        self.assertNotIn(sl_cli.MSG_INHERIT_UNLISTED_KEPT, err)

    # ---- U13 y U14: el instalador, _strict_state y _project_state_ok dan el mismo veredicto ----
    def corpus(self):
        # Solo esquema 2 con `dest` igual al rol: NO prueba equivalencia general. `_project_state_ok` exige el alias VIGENTE y
        # `_strict_state` acepta cualquier alias valido, asi que con alias los dos pueden discrepar a proposito.
        base = lambda role: {"path": "agents/%s.md" % role, "sha256": "a" * 64, "written": "a" * 64, "level": 5}
        full = [base(r) for r in COPY_ROLES]
        cases = {"vacio": []}
        for n in range(1, len(COPY_ROLES) + 1):
            cases["%d roles" % n] = full[:n]
        cases["uno de mas"] = full + [base("inventado")]
        cases["repetido"] = full[:2] + [dict(full[0])]
        cases["con guarda"] = [base(nm.QA)] + full[1:3]
        cases["con guarda de mas"] = full[:2] + [base(nm.QA)]
        cases["rol fijo"] = [base(nm.REVIEWER)] + full[1:3]
        cases["inventado"] = [base("inventado")]
        return cases

    def state_obj(self, files, schema=2):
        return {"schema": schema, "algorithm": "sha256", "eol": "lf", "files": files}

    def strict_valid(self, obj):
        import sl_cli
        self.write_state_obj(obj)
        copy_roles = sl_cli._copy_roles(ROLES, sl_cli._guarded_roles(ROLES))
        return sl_cli._strict_state(self.claude, ROLES, _PATHS, copy_roles)[0] == "valido"

    def status_valid(self, obj):
        import sl_cli
        self.write_state_obj(obj)
        guarded = sl_cli._guarded_roles(ROLES)
        read = ui_config.read_config(self.real_target)
        status, state = sl_cli._read_state_file(self.claude)
        return status != "invalido" and status != "ausente" and sl_cli._project_state_ok(state, ROLES, read, None, guarded)

    def test_u14_status_agrees_with_the_strict_reader_over_the_corpus(self):
        for label, files in self.corpus().items():
            with self.subTest(case=label):
                os.makedirs(self.claude, exist_ok=True)
                obj = self.state_obj(files)
                self.assertEqual(self.status_valid(obj), self.strict_valid(obj), label)
        os.makedirs(self.claude, exist_ok=True)
        schema_1 = self.state_obj([{"path": "agents/%s.md" % COPY_ROLES[0], "sha256": "a" * 64}], schema=1)
        self.assertEqual(self.status_valid(schema_1), self.strict_valid(schema_1))
        self.assertFalse(self.strict_valid(schema_1))

    def test_the_corpus_has_the_expected_verdicts(self):
        valid = {label for label, files in self.corpus().items() if (os.makedirs(self.claude, exist_ok=True) or True)
                 and self.strict_valid(self.state_obj(files))}
        self.assertEqual(valid, {"%d roles" % n for n in range(1, len(COPY_ROLES) + 1)})

    @unittest.skipUnless(tc.POWERSHELL, tc.NO_POWERSHELL)
    def test_u13_the_installer_and_the_strict_reader_agree_over_the_corpus(self):
        reason = "motivo no mostrado en modo proyecto"
        self.assertEqual(self.cli("level", "5")[0], 0)
        code, out, err = self.cli("apply")
        self.assertEqual(code, 0, out + err)
        code, out, err = self.cli("apply", "--confirm", tc.TOKEN_RE.search(out).group(1))
        self.assertEqual(code, 0, out + err)
        for label, files in self.corpus().items():
            with self.subTest(case=label):
                obj = self.state_obj(files)
                self.write_state_obj(obj)
                code, out, err = self.cli("dryrun")
                installer_uses_it = reason not in out + err
                self.assertEqual(installer_uses_it, self.strict_valid(obj), (label, code, out, err))

    # ---- Fase 12, tarea B: corpus compartido (tests/state_dest_ref.py), esquemas 2 y 3 ----
    def shared_corpus(self):
        return sdr.corpus(COPY_ROLES, nm.QA, nm.REVIEWER, (nm.PLANNER, nm.WRITER))

    def write_state_raw(self, raw):
        os.makedirs(self.claude, exist_ok=True)
        with open(os.path.join(self.claude, STATE_NAME), "wb") as f:
            f.write(raw)

    def strict_valid_raw(self, raw):
        import sl_cli
        self.write_state_raw(raw)
        copy_roles = sl_cli._copy_roles(ROLES, sl_cli._guarded_roles(ROLES))
        return sl_cli._strict_state(self.claude, ROLES, _PATHS, copy_roles)[0] == "valido"

    def status_valid_raw(self, raw, aliases=None, global_state=None):
        """Veredicto de status (`_project_installed`: `_project_state_ok` mas la forma de `_strict_state`) con la configuracion
        global dada (aliases vigentes)."""
        import sl_cli
        self.write_state_raw(raw)
        guarded = sl_cli._guarded_roles(ROLES)
        read = ui_config.ConfigRead("valido", {"aliases": aliases} if aliases else {}, None, "e", ())
        return sl_cli._project_installed(self.proj, ROLES, read, global_state, guarded)[1] not in ("invalido", "ausente")

    def test_b1_the_shared_corpus_has_the_expected_verdicts_for_the_strict_reader(self):
        got = {label for label, raw in self.shared_corpus().items() if self.strict_valid_raw(raw)}
        self.assertEqual(got, sdr.valid_labels(COPY_ROLES))

    @unittest.skipUnless(tc.POWERSHELL, tc.NO_POWERSHELL)
    def test_b2_read_state_and_the_strict_reader_agree_over_the_shared_corpus(self):
        reason = "motivo no mostrado en modo proyecto"
        self.assertEqual(self.cli("level", "5")[0], 0)
        code, out, err = self.cli("apply")
        self.assertEqual(code, 0, out + err)
        code, out, err = self.cli("apply", "--confirm", tc.TOKEN_RE.search(out).group(1))
        self.assertEqual(code, 0, out + err)
        for label, raw in self.shared_corpus().items():
            with self.subTest(case=label):
                self.write_state_raw(raw)
                code, out, err = self.cli("dryrun")
                installer_uses_it = reason not in out + err
                self.assertEqual(installer_uses_it, self.strict_valid_raw(raw), (label, code, out, err))
                self.assertEqual(installer_uses_it, label in sdr.valid_labels(COPY_ROLES), label)
        # La unica medida por el corpus, y a proposito: clave repetida (el instalador la acepta, el lector estricto no).
        for label, raw in sdr.known_asymmetries(COPY_ROLES).items():
            with self.subTest(case=label):
                self.write_state_raw(raw)
                code, out, err = self.cli("dryrun")
                self.assertNotIn(reason, out + err, label)
                self.assertFalse(self.strict_valid_raw(raw), label)

    def test_b3_status_is_a_subset_of_the_strict_reader_and_stricter_on_purpose(self):
        """`_project_state_ok` acepta solo el alias VIGENTE: todo lo que acepta lo acepta `_strict_state`, y un alias valido que no
        es el vigente lo rechaza (un estado falso del repositorio no exime agentes ajenos)."""
        accepted_somewhere = set()
        for label, raw in self.shared_corpus().items():
            with self.subTest(case=label):
                strict = self.strict_valid_raw(raw)
                for aliases in (None, {COPY_ROLES[0]: "mapa-x"},
                                {r: "alias-%d" % i for i, r in enumerate(COPY_ROLES)}):
                    if self.status_valid_raw(raw, aliases):
                        accepted_somewhere.add(label)
                        self.assertTrue(strict, (label, aliases))
        self.assertTrue(accepted_somewhere)
        # Estrictamente mas estricto: un alias valido y no vigente es valido para `_strict_state` y no para status.
        raw = self.shared_corpus()["s3 un alias"]
        self.assertTrue(self.strict_valid_raw(raw))
        self.assertFalse(self.status_valid_raw(raw))
        self.assertFalse(self.status_valid_raw(raw, {COPY_ROLES[0]: "otro-alias"}))
        self.assertTrue(self.status_valid_raw(raw, {COPY_ROLES[0]: "mapa-x"}))



class InheritLinks(InheritBase):
    def refuses_everything(self, label):
        import sl_cli
        before = tc.tree_hash(self.proj)
        for extra in ([], ["--confirm", "0123456789ab"]):
            code, out, err = self.inherit(*extra)
            self.assertEqual(code, 1, (label, out, err))
            self.assertIn(sl_cli.MSG_INHERIT_BAD_COPY, err, label)
            self.assertNotIn("Huella", out, label)
            self.assertNotIn("Se borraria", out, label)
            self.assertEqual(tc.tree_hash(self.proj), before, label)

    def test_a_copy_with_two_hard_links_deletes_nothing_at_all(self):
        self.make_applied()
        path = self.copy_paths[COPY_ROLES[0]]
        twin = os.path.join(self.tmp, "twin.md")
        try:
            os.link(path, twin)
        except (OSError, NotImplementedError, AttributeError) as exc:
            self.skipTest("no se pudo crear el enlace duro: %s" % exc)
        self.refuses_everything("hard-link")
        self.assertTrue(os.path.isfile(twin))
        self.assertEqual(len(self.listing()), len(COPY_ROLES) + 2)   # las copias, el estado y la configuracion

    def test_a_copy_that_became_a_folder_deletes_nothing_and_never_removes_it(self):
        self.make_applied()
        path = self.copy_paths[COPY_ROLES[0]]
        os.unlink(path)
        os.mkdir(path)
        tc.write(os.path.join(path, "inside.txt"), "x" + chr(10))
        self.refuses_everything("folder")
        self.assertTrue(os.path.isfile(os.path.join(path, "inside.txt")))

    def test_the_agents_folder_as_a_junction_rejects_the_project_and_deletes_nothing_outside(self):
        self.make_applied()
        real = os.path.join(self.tmp, "real-agents")
        shutil.move(os.path.join(self.claude, "agents"), real)
        self.make_link_dir(os.path.join(self.claude, "agents"), real)
        outside = tc.tree_hash(real)
        for extra in ([], ["--confirm", "0123456789ab"]):
            code, out, err = self.inherit(*extra)
            self.assertEqual((code, out), (1, ""))
            self.assertIn("enlace", err)
            self.assertEqual(tc.tree_hash(real), outside)

    def test_a_copy_that_is_a_symlink_is_kept(self):
        self.make_applied()
        path = self.copy_paths[COPY_ROLES[0]]
        real = os.path.join(self.tmp, "real.md")
        shutil.move(path, real)
        try:
            os.symlink(real, path)
        except (OSError, NotImplementedError, AttributeError) as exc:
            self.skipTest("no se pudo crear el enlace simbolico: %s" % exc)
        self.refuses_everything("symlink")
        self.assertTrue(os.path.isfile(real))


class InheritAudited(InheritBase):
    """Con el hook de eventos del interprete: el unico borrado son los os.remove de las rutas de la lista cerrada, dentro de
    <proyecto>/.claude; la vista previa no produce ningun evento; nunca hay rmdir, escritura ni proceso."""

    def audit(self, args):
        wrapper = os.path.join(self.tmp, "audit_wrapper.py")
        tc.write(wrapper, tc.AUDIT_WRAPPER)
        env = dict(os.environ)
        env["HOME"] = self.home
        env["USERPROFILE"] = self.home
        import subprocess
        full = ["--target", self.target, "--cwd", self.sub] + list(args)
        proc = subprocess.run([sys.executable, "-I", "-B", wrapper, SCRIPT] + full, cwd=self.work, env=env,
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120)
        lines = proc.stderr.decode("utf-8").splitlines()
        marks = [l for l in lines if l.startswith(tc.AUDIT_MARK)]
        self.assertEqual(len(marks), 1, lines)
        return proc.returncode, proc.stdout.decode("utf-8"), json.loads(marks[0][len(tc.AUDIT_MARK):])

    def norm(self, path):
        return os.path.normcase(os.path.abspath(path))

    def test_the_preview_has_no_events_and_the_confirmation_only_removes_the_listed_files(self):
        self.make_applied()
        tc.write(os.path.join(self.claude, "agents", "mine.md"), OWN_AGENT)
        code, out, events = self.audit(["level", "--inherit"])
        self.assertEqual((code, events), (0, []))
        token = self.token_of(out)
        code, out, events = self.audit(["level", "--inherit", "--confirm", token])
        self.assertEqual(code, 0, out)
        events, native = tc.split_native(events)
        self.assertIsNone(tc.native_problem(native, True), native)
        expected = {self.norm(p) for p in self.copy_paths.values()}
        expected |= {self.norm(os.path.join(self.claude, STATE_NAME)), self.norm(os.path.join(self.claude, CONFIG))}
        self.assertEqual([e[0] for e in events], ["os.remove"] * len(expected), events)
        self.assertEqual({self.norm(e[1]) for e in events}, expected)
        self.assertTrue(os.path.exists(os.path.join(self.claude, "agents", "mine.md")))

    def test_refusals_and_a_wrong_token_have_no_events(self):
        self.make_applied(state=False)   # sin estado y con archivos que parecen copias
        for form in (["level", "--inherit"], ["level", "--inherit", "--confirm", "0123456789ab"]):
            code, _out, events = self.audit(form)
            self.assertEqual((code, events), (1, []))
        shutil.rmtree(self.claude, True)
        self.make_applied()
        code, _out, events = self.audit(["level", "--inherit", "--confirm", "0123456789ab"])
        self.assertEqual((code, events), (1, []))

    def test_the_config_only_delete_is_one_remove_of_the_configuration(self):
        self.make_applied(state=False, copies=False)
        code, out, events = self.audit(["level", "--inherit"])
        self.assertEqual((code, events), (0, []))
        code, out, events = self.audit(["level", "--inherit", "--confirm", self.token_of(out)])
        self.assertEqual(code, 0, out)
        events, native = tc.split_native(events)
        self.assertIsNone(tc.native_problem(native, True), native)
        self.assertEqual([e[0] for e in events], ["os.remove"], events)
        self.assertEqual(self.norm(events[0][1]), self.norm(os.path.join(self.claude, CONFIG)))

    def test_no_process_and_no_write_events_at_all(self):
        self.make_applied()
        _code, out, _events = self.audit(["level", "--inherit"])
        token = self.token_of(out)
        _code, _out, events = self.audit(["level", "--inherit", "--confirm", token])
        events, native = tc.split_native(events)
        self.assertIsNone(tc.native_problem(native, True), native)
        for event in events:
            self.assertEqual(event[0], "os.remove", event)

    def test_native_events_only_on_the_deleting_confirmation(self):
        """R26: kernel32 con CreateFileW y CloseHandle solo al borrar; la vista previa y los rechazos no cargan nada."""
        self.make_applied()
        code, out, events = self.audit(["level", "--inherit"])
        self.assertEqual((code, events), (0, []))
        code, _out, events = self.audit(["level", "--inherit", "--confirm", "0123456789ab"])
        self.assertEqual((code, events), (1, []))
        _code, _out, events = self.audit(["level", "--inherit", "--confirm", self.token_of(out)])
        _others, native = tc.split_native(events)
        self.assertIsNone(tc.native_problem(native, True), native)
        self.assertIsNotNone(tc.native_problem(native + [["ctypes.dlsym", "DeleteFileW"]], True))


class ZeroIno:
    """Un lstat sin identidad de archivo (indice 0), como algunas unidades de red."""

    def __init__(self, st, nlink=None):
        self._st = st
        self.st_ino = 0
        if nlink is not None:
            self.st_nlink = nlink

    def __getattr__(self, name):
        return getattr(self._st, name)


class InheritNoIdentity(InheritBase):
    """Fase 12, T2 (D47): sin identidad de archivo (st_ino 0 inyectado en sl_cli._lstat) `level --inherit` sale 1 con el motivo
    propio y no con el de enlace, carpeta o enlace duro ni con el del estado; nada se borra."""

    def zero(self, *paths):
        import sl_cli
        real = sl_cli._lstat
        wanted = {os.path.normcase(p) for p in paths}

        def lstat(path):
            st = real(path)
            return ZeroIno(st) if st is not None and os.path.normcase(path) in wanted else st

        return mock.patch.object(sl_cli, "_lstat", lstat)

    def rel_of(self, path):
        return ".claude/" + os.path.relpath(path, self.claude).replace(os.sep, "/")

    def refuse(self, *paths, extra=()):
        import sl_cli
        before = tc.tree_hash(self.proj)
        code, out, err = self.inherit(patches=(self.zero(*paths),) + tuple(extra))
        self.assertEqual(code, 1, (out, err))
        self.assertIn(sl_cli.MSG_NO_IDENTITY_INHERIT % self.rel_of(paths[0]), err)
        for other in (sl_cli.MSG_INHERIT_BAD_COPY, sl_cli.MSG_INHERIT_STATE, sl_cli.MSG_INHERIT_NO_STATE_CONFIG, sl_cli.MSG_INHERIT_KEPT):
            self.assertNotIn(other, err)
        self.assertNotIn("Si quiere quitarlo", err)
        self.assertNotIn(sl_cli.MSG_NO_IDENTITY, err)
        self.assertNotIn("Huella del borrado", out)
        self.assertEqual(tc.tree_hash(self.proj), before)

    def test_u5_a_copy_without_identity(self):
        self.make_applied()
        self.refuse(self.copy_paths[COPY_ROLES[0]])

    def test_u5_the_state_without_identity(self):
        self.make_applied()
        self.refuse(os.path.join(self.claude, STATE_NAME))

    def test_u5_the_configuration_without_identity(self):
        self.make_applied()
        self.refuse(os.path.join(self.claude, CONFIG))

    def test_u5_the_configuration_without_identity_and_without_state(self):
        self.make_applied(state=False, copies=False)
        self.refuse(os.path.join(self.claude, CONFIG))

    def test_u5_the_confirm_without_identity_deletes_nothing(self):
        import sl_cli
        self.make_applied()
        token = self.preview_token()
        before = tc.tree_hash(self.proj)
        code, out, err = self.inherit("--confirm", token, patches=(self.zero(self.copy_paths[COPY_ROLES[0]]),))
        self.assertEqual(code, 1, (out, err))
        self.assertIn(sl_cli.MSG_NO_IDENTITY_INHERIT % self.rel_of(self.copy_paths[COPY_ROLES[0]]), err)
        self.assertEqual(tc.tree_hash(self.proj), before)

    def test_u10_the_identity_lost_only_in_the_second_plan_of_the_confirm(self):
        import sl_cli
        self.make_applied()
        token = self.preview_token()
        before = tc.tree_hash(self.proj)
        copy = self.copy_paths[COPY_ROLES[0]]
        real_plan = sl_cli._inherit_plan
        real_lstat = sl_cli._lstat
        wanted = os.path.normcase(copy)
        state = {"plans": 0}

        def plan(*args):
            state["plans"] += 1
            return real_plan(*args)

        def lstat(path):
            st = real_lstat(path)
            if state["plans"] >= 2 and st is not None and os.path.normcase(path) == wanted:
                return ZeroIno(st)
            return st

        code, out, err = self.inherit("--confirm", token, patches=(mock.patch.object(sl_cli, "_inherit_plan", plan),
                                                                    mock.patch.object(sl_cli, "_lstat", lstat)))
        self.assertEqual(state["plans"], 2)
        self.assertEqual(code, 1, (out, err))
        self.assertIn(sl_cli.MSG_NO_IDENTITY_INHERIT % self.rel_of(copy), err)
        self.assertNotIn(sl_cli.MSG_INHERIT_CHANGED, err)
        self.assertEqual(tc.tree_hash(self.proj), before)

    def test_u9_zero_links_keep_the_hard_link_message(self):
        import sl_cli
        self.make_applied()
        copy = self.copy_paths[COPY_ROLES[0]]
        real = sl_cli._lstat
        wanted = os.path.normcase(copy)

        def lstat(path):
            st = real(path)
            return ZeroIno(st, 0) if st is not None and os.path.normcase(path) == wanted else st

        with mock.patch.object(sl_cli, "_lstat", lstat):
            self.assertFalse(sl_cli._lacks_identity(self.proj, ".claude", "agents/%s.md" % os.path.basename(copy)[:-3]))
            code, out, err = self.inherit(patches=())
        self.assertEqual(code, 1)
        self.assertIn(sl_cli.MSG_INHERIT_BAD_COPY, err)
        self.assertNotIn(sl_cli.MSG_NO_IDENTITY_INHERIT.split("%s")[0], err)

    def test_u7_the_identity_lost_between_the_preview_and_the_deletion_deletes_nothing(self):
        import sl_cli
        self.make_applied()
        token = self.preview_token()
        before = tc.tree_hash(self.proj)
        code, out, err = self.inherit("--confirm", token, patches=(mock.patch.object(sl_cli, "_snapshot", return_value=None),))
        self.assertEqual(code, 1, (out, err))
        self.assertIn(sl_cli.MSG_NO_IDENTITY_LEFT, err)
        self.assertNotIn("no se hizo nada", err)
        self.assertNotIn("Si quiere quitarlo", err)
        self.assertNotIn(sl_cli.MSG_INHERIT_KEPT, err)
        self.assertNotIn(sl_cli.MSG_INHERIT_FAILED, err)
        self.assertEqual(tc.tree_hash(self.proj), before)

    def test_u7_the_state_and_the_configuration_without_identity_at_the_deletion(self):
        import sl_cli
        self.make_applied()
        token = self.preview_token()
        real = sl_cli._snapshot
        state = {"calls": 0}
        copies = len(COPY_ROLES)

        def snapshot(root, area, rel):
            state["calls"] += 1
            return real(root, area, rel) if state["calls"] <= 2 * copies else None

        code, out, err = self.inherit("--confirm", token, patches=(mock.patch.object(sl_cli, "_snapshot", snapshot),))
        self.assertEqual(code, 1, (out, err))
        self.assertIn(sl_cli.MSG_NO_IDENTITY_LEFT, err)
        self.assertNotIn("no se hizo nada", err)
        self.assertNotIn("Si quiere quitarlo", err)
        self.assertNotIn(sl_cli.MSG_INHERIT_KEPT, err)
        for path in self.copy_paths.values():
            self.assertFalse(os.path.exists(path), path)
        self.assertEqual(len([l for l in out.splitlines() if l.startswith("Borrado:")]), copies)
        self.assertTrue(os.path.exists(os.path.join(self.claude, STATE_NAME)))
        self.assertTrue(os.path.exists(os.path.join(self.claude, CONFIG)))

    def test_u6_a_hard_linked_copy_keeps_its_own_message(self):
        import sl_cli
        self.make_applied()
        copy = self.copy_paths[COPY_ROLES[0]]
        try:
            os.link(copy, copy + ".link")
        except OSError as exc:
            self.skipTest("no se pudo crear el enlace duro: %s" % exc)
        code, out, err = self.inherit(patches=(self.zero(copy),))
        self.assertEqual(code, 1)
        self.assertIn(sl_cli.MSG_INHERIT_BAD_COPY, err)
        self.assertNotIn(sl_cli.MSG_NO_IDENTITY, err)

    def test_u6_a_folder_instead_of_a_copy_keeps_its_own_message(self):
        import sl_cli
        self.make_applied()
        copy = self.copy_paths[COPY_ROLES[0]]
        os.unlink(copy)
        os.makedirs(copy)
        code, out, err = self.inherit(patches=(self.zero(copy),))
        self.assertEqual(code, 1)
        self.assertIn(sl_cli.MSG_INHERIT_BAD_COPY, err)
        self.assertNotIn(sl_cli.MSG_NO_IDENTITY, err)


class StateFileBom(unittest.TestCase):
    """Fase 12 (revision de seguridad, Low): el lector informativo `_read_state_file` quita el BOM inicial, como `_strict_state` y Read-State."""

    def test_a_state_with_a_bom_is_read_like_one_without(self):
        import sl_cli
        body = json.dumps({"schema": 2, "algorithm": "sha256", "eol": "lf",
                           "files": [{"path": "agents/%s.md" % COPY_ROLES[0], "sha256": "0" * 64, "written": "0" * 64,
                                      "level": 5}]}).encode("ascii")
        with tempfile.TemporaryDirectory() as folder:
            results = []
            for prefix in (b"", bytes([0xEF, 0xBB, 0xBF])):
                with open(os.path.join(folder, STATE_NAME), "wb") as f:
                    f.write(prefix + body)
                results.append(sl_cli._read_state_file(folder))
        self.assertEqual(results[0][0], "valido")
        self.assertEqual(results[0], results[1])


class InheritUnverifiable(InheritBase):
    """Fase 12 (backlog de la Fase 12): un fallo de lstat distinto de "no existe" no es ausencia: `level --inherit` no borra nada,
    sale 1 y no trata el archivo como "ya no existe"."""

    def deny(self, *paths):
        real = os.lstat
        wanted = {os.path.normcase(p) for p in paths}

        def lstat(path, *a, **k):
            if os.path.normcase(os.fspath(path)) in wanted:
                raise PermissionError(13, "denegado")
            return real(path, *a, **k)

        return mock.patch.object(os, "lstat", lstat)

    def refuse_unverifiable(self, path):
        before = tc.tree_hash(self.proj)
        code, out, err = self.inherit(patches=(self.deny(path),))
        self.assertEqual(code, 1, (out, err))
        self.assertNotIn("Ya no existe", out)
        self.assertNotIn("Huella del borrado", out)
        self.assertEqual(tc.tree_hash(self.proj), before)
        return out, err

    def test_u22_a_copy_that_cannot_be_checked_is_left_and_nothing_is_deleted(self):
        import sl_cli
        self.make_applied()
        out, err = self.refuse_unverifiable(self.copy_paths[COPY_ROLES[0]])
        self.assertIn(sl_cli.MSG_INHERIT_UNVERIFIABLE_COPY, err)

    def test_u22_the_state_that_cannot_be_checked_deletes_nothing(self):
        import sl_cli
        self.make_applied()
        out, err = self.refuse_unverifiable(os.path.join(self.claude, STATE_NAME))
        self.assertIn(sl_cli.MSG_INHERIT_UNVERIFIABLE_STATE, err)
        self.assertNotIn(sl_cli.MSG_INHERIT_STATE, err)

    def deny_open(self, *paths):
        """Falla la APERTURA (os.open) de `paths` con permiso denegado; el lstat sigue dando la identidad real (una ACL de lectura)."""
        real = os.open
        wanted = {os.path.normcase(p) for p in paths}

        def opener(path, *a, **k):
            if os.path.normcase(os.fspath(path)) in wanted:
                raise PermissionError(13, "denegado")
            return real(path, *a, **k)

        return mock.patch.object(os, "open", opener)

    def test_u22_a_configuration_that_cannot_be_opened_deletes_nothing_and_exits_1(self):
        import sl_cli
        self.make_applied()
        before = tc.tree_hash(self.proj)
        code, out, err = self.inherit(patches=(self.deny_open(os.path.join(self.claude, CONFIG)),))
        self.assertEqual(code, 1, (out, err))
        self.assertIn(sl_cli.MSG_INHERIT_UNVERIFIABLE_CONFIG, err)
        self.assertNotIn("Se borraria", out)
        self.assertNotIn("Huella del borrado", out)
        self.assertEqual(tc.tree_hash(self.proj), before)

    def test_u22_inherit_absent_does_not_keep_a_configuration_that_cannot_be_opened(self):
        """`_inherit_absent` por si solo (el primer control de `_inherit_plan` lo cubre antes en el uso normal)."""
        import sl_cli
        pread = sl_cli.ui_config.ConfigRead("invalido", None, "unreadable", sl_cli.ui_config.ETAG_UNREADABLE, ())
        plan = sl_cli._inherit_absent(self.proj, self.claude, pread, COPY_ROLES, {}, lambda: False)
        self.assertEqual((plan["kind"], plan.get("unverifiable"), plan["msg"]),
                         ("state", True, sl_cli.MSG_INHERIT_UNVERIFIABLE_CONFIG))

    def test_u22_a_state_that_fails_in_the_second_look_deletes_nothing(self):
        """Un `_read_owned` no comprobable tras pasar el lstat previo (carrera): motivo propio, no `MSG_INHERIT_STATE`."""
        import sl_cli
        self.make_applied()
        real = sl_cli._inspect_owned

        def inspect(root, area, rel):
            if rel == STATE_NAME:
                return "unverifiable", None
            return real(root, area, rel)

        with mock.patch.object(sl_cli, "_inspect_owned", inspect):
            roles, paths = sl_cli.ui_config.read_manifest()
            plan = sl_cli._inherit_plan(self.proj, roles, paths, sl_cli._guarded_roles(roles), {}, lambda: False)
        self.assertEqual((plan["kind"], plan.get("unverifiable"), plan["msg"]),
                         ("state", True, sl_cli.MSG_INHERIT_UNVERIFIABLE_STATE))

    def test_u22_a_configuration_that_cannot_be_opened_without_state_deletes_nothing(self):
        import sl_cli
        self.make_applied(state=False, copies=False)
        before = tc.tree_hash(self.proj)
        code, out, err = self.inherit(patches=(self.deny_open(os.path.join(self.claude, CONFIG)),))
        self.assertEqual(code, 1, (out, err))
        self.assertIn(sl_cli.MSG_INHERIT_UNVERIFIABLE_CONFIG, err)
        self.assertNotIn("Huella del borrado", out)
        self.assertEqual(tc.tree_hash(self.proj), before)

    def test_u22_the_configuration_that_cannot_be_checked_deletes_nothing_and_exits_1(self):
        import sl_cli
        self.make_applied()
        before = tc.tree_hash(self.proj)
        code, out, err = self.inherit(patches=(self.deny(os.path.join(self.claude, CONFIG)),))
        self.assertEqual(code, 1, (out, err))
        self.assertIn(sl_cli.MSG_INHERIT_UNVERIFIABLE_CONFIG, err)
        self.assertNotIn("Se borraria", out)
        self.assertNotIn("Huella del borrado", out)
        self.assertEqual(tc.tree_hash(self.proj), before)

    def test_u22_the_confirm_with_a_configuration_that_cannot_be_checked_deletes_nothing(self):
        import sl_cli
        self.make_applied()
        token = self.preview_token()
        before = tc.tree_hash(self.proj)
        code, out, err = self.inherit("--confirm", token, patches=(self.deny(os.path.join(self.claude, CONFIG)),))
        self.assertEqual(code, 1, (out, err))
        self.assertIn(sl_cli.MSG_INHERIT_UNVERIFIABLE_CONFIG, err)
        self.assertNotIn(sl_cli.MSG_INHERIT_CHANGED, err)
        self.assertEqual(tc.tree_hash(self.proj), before)

    def deny_on_the_second_plan(self, path, function=None):
        """Niega el lstat (o, con `function` = "open", la apertura) de `path` solo DESPUES de que termino el primer `_inherit_plan`
        (el de la vista previa del confirm)."""
        import sl_cli
        state = {"on": False}
        real_plan = sl_cli._inherit_plan
        name = "open" if function == "open" else "lstat"
        real = getattr(os, name)
        wanted = os.path.normcase(path)

        def plan(*a, **k):
            result = real_plan(*a, **k)
            state["on"] = True
            return result

        def denied(p, *a, **k):
            if state["on"] and os.path.normcase(os.fspath(p)) == wanted:
                raise PermissionError(13, "denegado")
            return real(p, *a, **k)

        @contextlib.contextmanager
        def both():
            with mock.patch.object(sl_cli, "_inherit_plan", plan), mock.patch.object(os, name, denied):
                yield

        return both()

    def test_u22_the_confirm_with_a_configuration_that_cannot_be_opened_deletes_nothing(self):
        import sl_cli
        self.make_applied()
        token = self.preview_token()
        before = tc.tree_hash(self.proj)
        code, out, err = self.inherit("--confirm", token, patches=(
            self.deny_on_the_second_plan(os.path.join(self.claude, CONFIG), "open"),))
        self.assertEqual(code, 1, (out, err))
        self.assertIn(sl_cli.MSG_INHERIT_UNVERIFIABLE_CONFIG, err)
        self.assertNotIn(sl_cli.MSG_INHERIT_CHANGED, err)
        self.assertEqual(tc.tree_hash(self.proj), before)

    def test_u22_the_confirm_with_a_state_that_cannot_be_checked_deletes_nothing(self):
        import sl_cli
        self.make_applied()
        token = self.preview_token()
        before = tc.tree_hash(self.proj)
        code, out, err = self.inherit("--confirm", token, patches=(
            self.deny_on_the_second_plan(os.path.join(self.claude, STATE_NAME)),))
        self.assertEqual(code, 1, (out, err))
        self.assertIn(sl_cli.MSG_INHERIT_UNVERIFIABLE_STATE, err)
        self.assertNotIn(sl_cli.MSG_INHERIT_CHANGED, err)
        self.assertEqual(tc.tree_hash(self.proj), before)

    def test_u22_the_confirm_with_a_copy_that_cannot_be_checked_deletes_nothing(self):
        import sl_cli
        self.make_applied()
        token = self.preview_token()
        before = tc.tree_hash(self.proj)
        code, out, err = self.inherit("--confirm", token,
                                      patches=(self.deny_on_the_second_plan(self.copy_paths[COPY_ROLES[0]]),))
        self.assertEqual(code, 1, (out, err))
        self.assertIn(sl_cli.MSG_INHERIT_UNVERIFIABLE_COPY, err)
        self.assertNotIn(sl_cli.MSG_INHERIT_CHANGED, err)
        self.assertEqual(tc.tree_hash(self.proj), before)

    def test_u22_an_unreadable_agent_without_state_is_not_absent(self):
        import sl_cli
        self.make_applied(state=False, copies=False)
        agents = os.path.join(self.claude, "agents")
        os.makedirs(agents, exist_ok=True)
        path = os.path.join(agents, COPY_ROLES[0] + ".md")
        with open(path, "wb") as f:
            f.write(b"x")
        before = tc.tree_hash(self.proj)
        # `foreign_left` no debe decidir el caso: se anula, y solo `_inherit_absent` puede dar el motivo
        no_foreign = mock.patch.object(sl_cli, "_foreign_agents", return_value=((), False))
        code, out, err = self.inherit(patches=(self.deny(path), no_foreign))
        self.assertEqual(code, 1, (out, err))
        self.assertIn(sl_cli.MSG_INHERIT_ORPHANS, err)
        self.assertNotIn("Huella del borrado", out)
        self.assertEqual(tc.tree_hash(self.proj), before)


class InheritMutation(InheritBase):
    """Control de mutacion del borrado: las pruebas de comportamiento fallan contra cada mutante."""

    def problems(self, module):
        """Lista vacia = el modulo cumple lo esencial del borrado (sobre un proyecto aplicado recien armado)."""
        problems = []
        shutil.rmtree(self.claude, True)
        self.make_applied()
        tc.write(os.path.join(self.claude, "agents", "mine.md"), OWN_AGENT)
        edited = self.copy_paths[COPY_ROLES[0]]
        tc.write(edited, "editada\n")
        keep = tc.tree_hash(self.claude)
        if module._delete_owned(self.proj, module.PROJECT_DIR, "agents/%s.md" % COPY_ROLES[0], "0" * 64) != "kept" or not os.path.exists(edited):
            problems.append("delete-without-the-hash")
        if module._delete_owned(self.proj, module.PROJECT_DIR, "agents/%s.md" % COPY_ROLES[2], "0" * 64) != "kept":
            problems.append("delete-with-another-hash")
        code, out, _err = self.main_in_process(module, ["level", "--inherit"])
        if tc.tree_hash(self.claude) != keep:
            problems.append("preview-deleted")
        token = re.search(r"Huella del borrado: ([0-9a-f]{12})\.", out)
        token = token.group(1) if token else "0" * 12
        code, _out, _err = self.main_in_process(module, ["level", "--inherit", "--confirm", "0" * 12])
        if tc.tree_hash(self.claude) != keep:
            problems.append("wrong-token-deleted")
        code, _out, _err = self.main_in_process(module, ["level", "--inherit", "--confirm", token])
        left = {os.path.relpath(os.path.join(b, f), self.claude) for b, _d, fs in os.walk(self.claude) for f in fs}
        want = {os.path.join("agents", COPY_ROLES[0] + ".md"), os.path.join("agents", "mine.md"), STATE_NAME, CONFIG}
        if code != 1:
            problems.append("edited-copy-not-exit-1")
        if left != want:
            problems.append("wrong-set-left")
        if not os.path.isdir(os.path.join(self.claude, "agents")):
            problems.append("folder-deleted")
        if tc.tree_hash(self.claude).get(os.path.join("agents", COPY_ROLES[0] + ".md")) != keep[
                os.path.join("agents", COPY_ROLES[0] + ".md")]:
            problems.append("edited-copy-changed")
        return problems + self.link_problems(module) + self.config_only_problems(module) + \
            self.foreign_problems(module) + self.copy_roles_problems(module) + self.partial_problems(module)

    def partial_problems(self, module):
        """Estado parcial (Fase 12, T3, U15): las copias nombradas se borran con el estado y la configuracion; un archivo de copia
        que el estado no nombra se conserva y bloquea el borrado del estado y de la configuracion."""
        problems = []
        self.make_partial(1)
        self.attempt(module)
        if self.listing() != set():
            problems.append("partial-state-not-deleted")
        self.make_partial(1, keep_unlisted=True)
        before = tc.tree_hash(self.claude)
        self.attempt(module)
        left = tc.tree_hash(self.claude)
        keep = [os.path.join("agents", COPY_ROLES[1] + ".md"), os.path.join("agents", COPY_ROLES[2] + ".md"), STATE_NAME, CONFIG]
        if self.listing() != set(keep) or any(left[k] != before[k] for k in keep):
            problems.append("unlisted-copy-not-kept")
        # configuracion `kept` junto a un agente ajeno: el aviso de ajenos sale tambien en la rama `partial`
        self.make_applied()
        tc.write(os.path.join(self.claude, CONFIG), "{}\n")
        tc.write(os.path.join(self.claude, "agents", nm.QA + ".md"), copy_text(nm.QA).decode("ascii"))
        _c, out, _e = self.main_in_process(module, ["level", "--inherit"])
        token = re.search(r"Huella del borrado: ([0-9a-f]{12})\.", out)
        _c, out, err = self.main_in_process(module, ["level", "--inherit", "--confirm", token.group(1) if token else "0" * 12])
        if "heredar la global" in out or module.MSG_INHERIT_FOREIGN_LEFT not in err + out:
            problems.append("kept-config-hides-foreign-agents")
        shutil.rmtree(self.claude, True)
        # el archivo no nombrado entra en la huella: con y sin el archivo la huella de la vista previa difiere
        self.make_partial(1, keep_unlisted=True)
        with_file = re.search(r"Huella del borrado: ([0-9a-f]{12})\.", self.main_in_process(module, ["level", "--inherit"])[1])
        self.make_partial(1)
        without = re.search(r"Huella del borrado: ([0-9a-f]{12})\.", self.main_in_process(module, ["level", "--inherit"])[1])
        if with_file is None or without is None or with_file.group(1) == without.group(1):
            problems.append("unlisted-copy-not-in-the-fingerprint")
        return problems

    def foreign_problems(self, module):
        problems = []
        shutil.rmtree(self.claude, True)
        self.make_applied(state=False, copies=False)
        tc.write(os.path.join(self.claude, "agents", "x.md"), "---\nname: %s\n---\nb\n" % COPY_ROLES[0])
        keep = tc.tree_hash(self.claude)
        if self.attempt(module) != keep:
            problems.append("config-deleted-next-to-a-foreign-agent")
        shutil.rmtree(self.claude, True)
        self.make_applied()
        tc.write(os.path.join(self.claude, "agents", nm.QA + ".md"), copy_text(nm.QA).decode("ascii"))
        code, out, _err = self.main_in_process(module, ["level", "--inherit"])
        token = re.search(r"Huella del borrado: ([0-9a-f]{12})\.", out)
        code, out, _err = self.main_in_process(module, ["level", "--inherit", "--confirm", token.group(1) if token else "0" * 12])
        if code != 1 or "heredar la global" in out:
            problems.append("done-with-a-foreign-agent-left")
        return problems

    def copy_roles_problems(self, module):
        with mock.patch.object(module, "_level_agents", return_value=[COPY_ROLES[0]]):
            return [] if module._copy_roles(ROLES, module._guarded_roles(ROLES)) == [COPY_ROLES[0]] else ["copy-roles"]

    def attempt(self, module, extra_before=None):
        """Vista previa y confirmacion (con la huella real si la hay); devuelve el arbol del proyecto."""
        code, out, _err = self.main_in_process(module, ["level", "--inherit"])
        token = re.search(r"Huella del borrado: ([0-9a-f]{12})\.", out)
        self.main_in_process(module, ["level", "--inherit", "--confirm", token.group(1) if token else "0" * 12])
        return tc.tree_hash(self.claude)

    def link_problems(self, module):
        """Una copia con dos enlaces duros: no se borra NADA (ni las otras copias, ni el estado, ni la configuracion)."""
        shutil.rmtree(self.claude, True)
        self.make_applied()
        twin = os.path.join(self.tmp, "twin-%s.md" % os.urandom(4).hex())
        try:
            os.link(self.copy_paths[COPY_ROLES[1]], twin)
        except (OSError, NotImplementedError, AttributeError):
            return []
        keep = tc.tree_hash(self.claude)
        return [] if self.attempt(module) == keep else ["bad-copy-did-not-stop-everything"]

    def config_only_problems(self, module):
        """Sin estado: solo la configuracion, y nunca con un archivo con nombre de copia (rol o alias vigente)."""
        problems = []
        shutil.rmtree(self.claude, True)
        self.make_applied(state=False, copies=False)
        tc.write(os.path.join(self.claude, "agents", "mine.md"), OWN_AGENT)
        keep = tc.tree_hash(self.claude)
        left = self.attempt(module)
        keep.pop(CONFIG)
        if left != keep:
            problems.append("config-only-wrong-result")
        shutil.rmtree(self.claude, True)
        self.make_applied(state=False, copies=True)
        keep = tc.tree_hash(self.claude)
        if self.attempt(module) != keep:
            problems.append("config-deleted-next-to-own-files")
        shutil.rmtree(self.claude, True)
        self.make_applied(state=False, copies=False)
        tc.write(os.path.join(self.claude, CONFIG), "{}\n")
        keep = tc.tree_hash(self.claude)
        if self.attempt(module) != keep:
            problems.append("invalid-config-deleted")
        return problems

    def test_the_real_module_has_no_problems(self):
        import sl_cli
        self.assertEqual(self.problems(sl_cli), [])

    def test_mutants_are_detected(self):
        mutants = {
            "no-hash-check": ("digest != expected", "False", 1),
            "hash-never-compared-in-the-plan": ('elif kind == "ok" and digest == written:', 'elif kind == "ok":', 1),
            "token-ignored": ("if token != args.confirm:", "if False:", 1),
            "preview-runs-the-delete": ("    token = _inherit_fingerprint(plan)\n    if args.confirm is None:",
                                        "    token = _inherit_fingerprint(plan)\n    _inherit_run(root, plan, foreign_left)\n"
                                        "    if args.confirm is None:", 1),
            "delete-ignores-links": ("or st.st_nlink != 1:" + chr(10) + '        return "bad", None, None', ":" + chr(10) + '        return "bad", None, None', 1),
            "bad-copy-is-only-kept": ('        if kind == "bad":\n            # un enlace', '        if False:\n            # un enlace', 1),
            "config-only-ignores-foreign-agents": ("    if orphans or foreign_left():\n        return", "    if orphans:\n        return", 1),
            "done-ignores-leftovers": ("    if foreign_left():\n        _say(MSG_INHERIT_FOREIGN_LEFT", "    if False:\n        _say(MSG_INHERIT_FOREIGN_LEFT", 1),
            "copy-roles-ignore-level-agents": ("r not in guarded and (leveled is None or r in leveled)]\n\n\ndef _project_state_ok", "r not in guarded]\n\n\ndef _project_state_ok", 1),
            "state-count-equality-restored": ("or len(files) > len(copy_roles):", "or len(files) != len(copy_roles):", 1),
            "unlisted-copy-ignored": ("            kept += 1\n            unlisted_kept += 1\n            lines.append(MSG_UNLISTED_COPY",
                                      "            unlisted_kept += 1\n            lines.append(MSG_UNLISTED_COPY", 1),
            "unlisted-copy-not-in-the-fingerprint": ('            seen.append([rel, "unlisted", None])\n', "", 1),
            "kept-config-hides-foreign-agents": ('        _say(MSG_INHERIT_CONFIG_KEPT, sys.stderr)\n        if foreign_left():',
                                                 '        _say(MSG_INHERIT_CONFIG_KEPT, sys.stderr)\n        if False:', 1),
            "config-only-takes-any-config": ('    if pread.status == "valido":' + chr(10) + '        kind, digest = _inspect_owned(',
                                             '    if True:' + chr(10) + '        kind, digest = _inspect_owned(', 1),
        }
        for name, (old, new, count) in mutants.items():
            with self.subTest(mutant=name):
                module = tc.load_variant(old, new, count)
                if name == "delete-ignores-links":
                    # el enlace duro unico tambien lo exige el lector (fstat del archivo abierto): se quita esa segunda barrera
                    with mock.patch.object(tc.ui_config, "_strict_same_file", lambda expect, now: True):
                        self.assertNotEqual(self.problems(module), [], name)
                else:
                    self.assertNotEqual(self.problems(module), [], name)


# ---------------------------------------------------------------------------------------------------------------
# P14: de punta a punta con PowerShell real, solo en carpetas temporales
# ---------------------------------------------------------------------------------------------------------------

@unittest.skipUnless(tc.POWERSHELL, tc.NO_POWERSHELL)
class EndToEndWithRealPowerShell(Base):
    def run_cli(self, *args):
        return self.cli(*args)

    def agent_model(self, folder, name):
        text = read_lf(os.path.join(folder, "agents", name + ".md"))
        return re.search(r"^model: (\S+)$", text, re.M).group(1)

    def token(self, out):
        return tc.TOKEN_RE.search(out).group(1)

    def test_global_3_project_5_apply_confirm_status_global_1_inherit(self):
        # (1) la global en 3 y su instalacion
        self.assertEqual(self.cli("level", "3", "--global")[0], 0)
        code, out, err = self.cli("apply", "--global")
        self.assertEqual(code, 0, out + err)
        code, out, err = self.cli("apply", "--global", "--confirm", self.token(out))
        self.assertEqual(code, 0, out + err)
        global_hashes = tc.tree_hash(self.target)
        # (2) nivel 5 del proyecto, ensayo (la huella) y aplicar
        code, out, err = self.cli("level", "5")
        self.assertEqual((code, err), (0, ""), out)
        code, out, err = self.cli("apply")
        self.assertEqual(code, 0, out + err)
        self.assertEqual(out.splitlines()[0], "Alcance: proyecto " + self.proj)
        self.assertIn("NUEVO=%d" % len(COPY_ROLES), out)
        code, out, err = self.cli("apply", "--confirm", self.token(out))
        self.assertEqual(code, 0, out + err)
        self.assertEqual(tc.tree_hash(self.target), global_hashes)   # la global no se toca
        copies = sorted(f for f in os.listdir(os.path.join(self.claude, "agents")))
        self.assertEqual(copies, sorted(r + ".md" for r in COPY_ROLES))
        self.assertNotIn(nm.QA + ".md", copies)   # el agente con guarda sigue siendo el global
        self.assertTrue(os.path.isfile(os.path.join(self.claude, STATE_NAME)))
        # (3) status: tres copias al dia; el agente con guarda sigue en el nivel global (3)
        code, out, err = self.cli("status")
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn("%d de %d al dia" % (len(COPY_ROLES), len(COPY_ROLES)), out)
        self.assertEqual(line_of(out, EFFECTIVE), "5 " + PROJECT_ORIGIN)
        self.assertEqual(line_of(out, "Pendiente de aplicar (proyecto): "), "no")
        self.assertIn("Agente con guarda (%s): nivel global 3 (no se copia al proyecto)" % guard_names(), out.splitlines())
        # (4) la global a 1 y aplicada: el proyecto sigue en 5 y la linea de la guarda sigue a la global
        self.assertEqual(self.cli("level", "1", "--global")[0], 0)
        code, out, err = self.cli("apply", "--global")
        self.assertEqual(code, 0, out + err)
        code, out, err = self.cli("apply", "--global", "--confirm", self.token(out))
        self.assertEqual(code, 0, out + err)
        code, out, err = self.cli("status")
        self.assertEqual(line_of(out, EFFECTIVE), "5 " + PROJECT_ORIGIN)
        self.assertIn("Agente con guarda (%s): nivel global 1 (no se copia al proyecto)" % guard_names(), out.splitlines())
        # reaplicar el proyecto no cambia nada (el nivel de la global se ignora en el modo proyecto)
        code, out, err = self.cli("dryrun")
        self.assertEqual(code, 0, out + err)
        self.assertIn("IGUAL=%d" % len(COPY_ROLES), out)
        # (5) volver a heredar
        code, out, err = self.cli("level", "--inherit")
        self.assertEqual((code, err), (0, ""), out)
        self.assertEqual(out.splitlines()[0], "Alcance: proyecto " + self.proj)
        code, out, err = self.cli("level", "--inherit", "--confirm", re.search(r"Huella del borrado: ([0-9a-f]{12})\.",
                                                                              out).group(1))
        self.assertEqual(code, 0, out + err)
        self.assertEqual(sorted(os.listdir(self.claude)), ["agents"])
        self.assertEqual(os.listdir(os.path.join(self.claude, "agents")), [])
        code, out, err = self.cli("status")
        self.assertEqual(line_of(out, EFFECTIVE), "1 (origen: global)")
        self.assertEqual(line_of(out, PROJECT_CONFIGURED), "no tiene (hereda la global)")


# ---------------------------------------------------------------------------------------------------------------
# P15: el unico codigo que borra
# ---------------------------------------------------------------------------------------------------------------

_PS_COMMENT = re.compile(r"^\s*#")
_PS_ALIAS = re.compile(r"(?i)(?:^|[;|{(])\s*(?:del|erase|rm|ri|rd|rmdir)\s+\S")


def install_delete_problems(text):
    """Borrados en install.ps1 (sin las lineas de comentario): Remove-Item, rmdir y los alias del, erase, rm, ri y rd como
    orden, [IO.File]::Delete y [IO.Directory]::Delete (con o sin System.) y cualquier metodo .Delete(...); el unico permitido es
    `[System.IO.File]::Delete($tmp)` (su propio temporal). Cada problema es (clase, linea)."""
    problems = []
    allowed = 0
    for number, line in enumerate(text.split("\n"), 1):
        if _PS_COMMENT.match(line):
            continue
        if re.search(r"(?i)\bRemove-Item\b", line) or _PS_ALIAS.search(line):
            problems.append(("orden", number))
        for m in re.finditer(r"(?i)(?:\.|::)Delete\(([^)]*)\)", line):
            if m.group(0) == "::Delete($tmp)" and "[System.IO.File]::Delete($tmp)" in line:
                allowed += 1
            else:
                problems.append(("metodo", number))
    if allowed > 1:
        problems.append(("mas-de-un-permitido", allowed))
    return problems


class OnlyTheInheritCodeDeletes(unittest.TestCase):
    def test_sl_cli_deletes_only_in_the_inherit_function(self):
        text = source_lf()
        self.assertEqual(tc.unlink_problems(text), [])
        self.assertEqual(len(re.findall(r"\bos\.unlink\(", text)), 1)
        for forbidden in (r"\bos\.remove\b", r"\bos\.rmdir\b", r"\bos\.removedirs\b", r"\bshutil\b", r"\brmtree\b",
                          r"\bos\.renames?\b", r"\.unlink\(\)", r"\.rmdir\(\)"):
            self.assertIsNone(re.search(forbidden, text), forbidden)

    def test_install_ps1_still_does_not_delete_anything_but_its_own_temporary(self):
        text = read_lf(os.path.join(ROOT, "install.ps1"))
        self.assertEqual(install_delete_problems(text), [])
        self.assertEqual(re.findall(r"\[System\.IO\.File\]::Delete\(([^)]*)\)", text), ["$tmp"])

    def test_the_install_delete_verifier_catches_every_form(self):
        base = read_lf(os.path.join(ROOT, "install.ps1"))
        for label, extra in (("Remove-Item", "\nRemove-Item -LiteralPath $x\n"), ("rmdir", "\nrmdir $x\n"),
                             ("del", "\ndel $x\n"), ("rm", "\nif ($a) { rm $x }\n"), ("ri", "\n$a; ri $x\n"),
                             ("erase", "\nerase $x\n"), ("rd", "\nrd $x\n"),
                             ("IO.File short", "\n[IO.File]::Delete($x)\n"),
                             ("System.IO.File second", "\n[System.IO.File]::Delete($x)\n"),
                             ("Directory", "\n[System.IO.Directory]::Delete($x)\n"),
                             ("method", "\n$info.Delete()\n"), ("method with args", "\n$dir.Delete($true)\n"),
                             ("Remove-Item in a pipe", "\nGet-ChildItem | Remove-Item\n")):
            with self.subTest(form=label):
                self.assertNotEqual(install_delete_problems(base + extra), [])
        for ok in ("\n# Remove-Item y del son palabras de un comentario\n", "\n$model = 'delta'\n"):
            self.assertEqual(install_delete_problems(base + ok), [])

    def test_the_verifier_catches_a_second_delete_or_a_folder_delete(self):
        base = source_lf()
        for extra in ("\nos.unlink(_p)\n", "\ndef _x(path):\n    os.unlink(path)\n"):
            self.assertNotEqual(tc.unlink_problems(base + extra), [])
        for extra in ("\nos.rmdir('x')\n", "\nos.remove('x')\n", "\nos.removedirs('x')\n"):
            self.assertNotEqual(tc.os_problems(base + extra), [])


# ---------------------------------------------------------------------------------------------------------------
# Estaticas (defensa en profundidad; la garantia es el comportamiento de arriba)
# ---------------------------------------------------------------------------------------------------------------

class StaticGuarantees(unittest.TestCase):
    def test_the_project_comes_only_from_the_cwd_argument_and_through_one_function(self):
        text = source_lf()
        self.assertEqual(tc.cwd_problems(text), [])
        self.assertEqual(len(re.findall(r"_resolve_project\(args\.cwd, target\)", text)), 10)  # 10 (c05, T3: la decima es cmd_board); 9: `prd` (Fase 13A, T3), `backlog` (T4), `sprint` (T5) y `release` (Fase 13B, T2: cmd_release)

    def test_the_project_write_never_passes_the_global_target_to_commit(self):
        import ast
        tree = ast.parse(source_lf())
        calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
                 and n.func.id == "_commit"]
        owners = {}
        for fn in ast.walk(tree):
            if isinstance(fn, ast.FunctionDef):
                for call in ast.walk(fn):
                    if call in calls:
                        owners[id(call)] = fn.name
        project = [c for c in calls if owners.get(id(c)) == "_level_project"]
        self.assertEqual(len(project), 1)
        self.assertIsInstance(project[0].args[0], ast.Name)
        self.assertEqual(project[0].args[0].id, "claude")
        for call in calls:
            if call not in project:
                self.assertEqual(call.args[0].id, "target")

    def test_the_single_write_config_call_and_the_verifiers_still_hold(self):
        text = source_lf()
        self.assertEqual(tc.write_config_problems(text), [])
        self.assertEqual(tc.write_problems(text), [])
        self.assertEqual(tc.os_problems(text), [])
        self.assertEqual(tc.mkdir_problems(text), [])
        self.assertEqual(tc.unlink_problems(text), [])
        self.assertEqual(tc.process_problems(text), [])

    def test_project_config_rejects_aliases_and_plans_dir_like_level_only(self):
        text = source_lf()
        self.assertIn('"project_keys"', text)
        self.assertIn('"no_level"', text)

    # P8: la resolucion del proyecto no lanza procesos ni nombra git como comando (defensa en profundidad: se esquiva).
    GIT_ROOTS = ("_resolve_project", "_resolve_folder")
    PROCESS_NAMES = frozenset(("subprocess", "run_job", "Popen", "system", "popen", "startfile", "spawnl", "spawnv",
                               "execv", "execl", "check_output", "check_call"))

    @classmethod
    def git_problems(cls, text):
        """Funciones alcanzables por nombre desde `_resolve_project` y `_resolve_folder` (R13) dentro del modulo: ninguna
        menciona un nombre de proceso ni una cadena que sea el comando `git` (sola o al inicio de una linea de comandos). El
        marcador `.git` es una ruta."""
        import ast
        tree = ast.parse(text)
        funcs = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}
        missing = ["falta " + r for r in cls.GIT_ROOTS if r not in funcs]
        if missing:
            return missing
        seen, todo, problems = set(), list(cls.GIT_ROOTS), []
        while todo:
            name = todo.pop()
            if name in seen or name not in funcs:
                continue
            seen.add(name)
            for node in ast.walk(funcs[name]):
                if isinstance(node, ast.Name) and node.id in cls.PROCESS_NAMES:
                    problems.append("%s usa %s" % (name, node.id))
                if isinstance(node, ast.Attribute) and node.attr in cls.PROCESS_NAMES:
                    problems.append("%s usa .%s" % (name, node.attr))
                if isinstance(node, ast.Constant) and isinstance(node.value, str):
                    first = node.value.strip().split(None, 1)[0] if node.value.strip() else ""
                    if first == "git" or first.endswith(("/git", "\\git", "git.exe")):
                        problems.append("%s nombra el comando git" % name)
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                    todo.append(node.func.id)
                if isinstance(node, (ast.Import, ast.ImportFrom)):
                    problems.append("%s importa dentro de la funcion" % name)
        return problems

    def test_the_project_resolution_never_runs_git(self):
        self.assertEqual(self.git_problems(source_lf()), [])

    def test_the_git_verifier_catches_mutants(self):
        base = source_lf()
        anchor = "    if cwd is None:\n        return None, \"no_dir\"\n"
        self.assertIn(anchor, base)
        mutants = {
            "subprocess": anchor + "    subprocess.run(['git', 'rev-parse'])\n",
            "cadena git": anchor + "    _x = 'git rev-parse --show-toplevel'\n",
            "run_job": anchor + "    run_job(['x'], 1, 1)\n",
            "os.system": anchor + "    os.system('x')\n",
            "import interno": anchor + "    import subprocess\n",
        }
        for label, mutant in mutants.items():
            with self.subTest(mutation=label):
                self.assertNotEqual(self.git_problems(base.replace(anchor, mutant, 1)), [])
        helper = "def _lstat(path):\n"
        self.assertIn(helper, base)
        callee = base.replace(helper, helper + "    subprocess.run(['x'])\n", 1)
        self.assertNotEqual(self.git_problems(callee), [])

    def test_the_git_verifier_covers_each_root_and_the_common_helper(self):
        base = source_lf()
        self.assertEqual(self.git_problems(base), [])
        folder_anchor = "    folder = chain[0]\n    reason = _root_problem(folder)"
        self.assertEqual(base.count(folder_anchor), 1)
        helper = "def _folder_chain(cwd):\n"
        self.assertEqual(base.count(helper), 1)
        mutants = {
            "_resolve_folder subprocess": base.replace(folder_anchor, "    subprocess.run(['x'])\n" + folder_anchor, 1),
            "_resolve_folder cadena git": base.replace(folder_anchor, "    _x = 'git status'\n" + folder_anchor, 1),
            "_resolve_folder import": base.replace(folder_anchor, "    import subprocess\n" + folder_anchor, 1),
            "ayudante comun": base.replace(helper, helper + "    os.system('x')\n", 1),
        }
        project_anchor = "    root = chain[0]\n    for folder in chain:"
        self.assertEqual(base.count(project_anchor), 1)
        mutants["_resolve_project subprocess"] = base.replace(project_anchor, "    subprocess.run(['x'])\n" + project_anchor, 1)
        for label, mutant in mutants.items():
            with self.subTest(mutation=label):
                self.assertNotEqual(self.git_problems(mutant), [])
        # un verificador que solo mirara `_resolve_project` dejaria pasar los de `_resolve_folder`
        only_project = type("OnlyProject", (StaticGuarantees,), {"GIT_ROOTS": ("_resolve_project",)})
        self.assertEqual(only_project.git_problems(mutants["_resolve_folder subprocess"]), [])


if __name__ == "__main__":
    unittest.main()
