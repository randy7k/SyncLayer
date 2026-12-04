"""Pruebas del alcance de proyecto de tools/sl_cli.py, Fase 9 T2 (proyecto actual, nivel del proyecto y status con origen;
solo biblioteca estandar).

Casos del plan docs/plans/2026-12-01-fase9-nivel-por-proyecto.md, seccion 3.11: P8 (resolucion del proyecto), P9 (`level N`
escribe en el proyecto y nunca en la global; `level N --global` hace lo contrario) y la parte de P10 que no necesita el
ensayo (`status` y `level` con nivel efectivo y origen). Lo que depende del ensayo (copias K de 5, atrasadas, alias viejos,
copia editada, la linea del agente con guarda) es de T3. Cada prueba usa carpetas temporales con HOME y USERPROFILE temporales y nunca
toca ~/.claude ni este repositorio como proyecto. El archivo es ASCII y no lleva ningun nombre de agente como literal (salen
de names). Normaliza CRLF a LF al leer fuentes (core.autocrlf).
"""

import contextlib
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
import test_sl_cli as tc  # noqa: E402
import ui_config  # noqa: E402

SCRIPT = tc.SCRIPT
CONFIG = "synclayer-config.json"
SECRET = "SECRETVALUE"
COPY_ROLES = [r for r in nm.LEVEL_ROLES if r != nm.QA]   # los cinco que copia el modo proyecto (D21)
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
        with mock.patch.object(sl_cli, "_pending", return_value="no se pudo determinar"):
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

    def test_only_the_five_roles_with_a_valid_dest_are_a_valid_project_state(self):
        self.global_installed(4)
        shutil.rmtree(self.claude, True)
        self.write_project_state(5)   # cinco copias legitimas: sigue valiendo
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
# Estaticas (defensa en profundidad; la garantia es el comportamiento de arriba)
# ---------------------------------------------------------------------------------------------------------------

class StaticGuarantees(unittest.TestCase):
    def test_the_project_comes_only_from_the_cwd_argument_and_through_one_function(self):
        text = source_lf()
        self.assertEqual(tc.cwd_problems(text), [])
        self.assertEqual(len(re.findall(r"_resolve_project\(args\.cwd, target\)", text)), 3)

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
        self.assertEqual(tc.process_problems(text), [])

    def test_project_config_rejects_aliases_and_plans_dir_like_level_only(self):
        text = source_lf()
        self.assertIn('"project_keys"', text)
        self.assertIn('"no_level"', text)


if __name__ == "__main__":
    unittest.main()
