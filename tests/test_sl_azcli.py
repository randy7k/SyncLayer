"""Pruebas de tools/sl_azcli.py (c39). Sin red, sin Azure CLI, sin lanzar procesos del modulo."""
import ast
import contextlib
import importlib.util
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import types
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
SRC = os.path.join(TOOLS, "sl_azcli.py")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import sl_azcli  # noqa: E402

try:
    import _winapi
except ImportError:  # pragma: no cover
    _winapi = None

NT = os.name == "nt"
PROCESS_EVENTS = ("subprocess.Popen", "os.system", "os.exec", "os.spawn", "os.posix_spawn",
                  "os.startfile", "ctypes.dlopen", "ctypes.dlsym")
_SEEN = []
_ACTIVE = [False]


def _hook(event, args):
    if _ACTIVE[0] and event in PROCESS_EVENTS:
        _SEEN.append(event)


sys.addaudithook(_hook)


def _plant(folder, name=None):
    os.makedirs(folder, exist_ok=True)
    name = name or ("az.cmd" if NT else "az")
    path = os.path.join(folder, name)
    with open(path, "w", encoding="ascii", newline="") as f:
        f.write("@echo off\n" if NT else "#!/bin/sh\n")
    if not NT:
        os.chmod(path, 0o755)
    return path


def _load_mutant(*pairs):
    with open(SRC, "r", encoding="ascii") as f:
        text = f.read()
    for old, new in pairs:
        assert text.count(old) == 1, old
        text = text.replace(old, new)
    spec = importlib.util.spec_from_loader("sl_azcli_mutant", loader=None)
    mod = importlib.util.module_from_spec(spec)
    exec(compile(text, "sl_azcli_mutant", "exec"), mod.__dict__)
    return mod


class _P:
    """Proxy: delega en `target` salvo los atributos de `over`."""

    def __init__(self, target, over):
        self._t = target
        self._o = over

    def __getattr__(self, name):
        if name in self._o:
            return self._o[name]
        return getattr(self._t, name)


def _fake_os(lstat=None, isdir=None):
    over = {}
    if lstat is not None:
        over["lstat"] = lstat
    if isdir is not None:
        over["path"] = _P(os.path, {"isdir": isdir})
    return _P(os, over)


def _fake_lstat(path):
    base = os.path.basename(path).lower()
    if base in ("az.cmd", "az.exe", "az"):
        return types.SimpleNamespace(st_mode=stat.S_IFREG | 0o755, st_nlink=1, st_ino=7, st_dev=1)
    return types.SimpleNamespace(st_mode=stat.S_IFDIR | 0o755, st_nlink=1, st_dev=1,
                                 st_ino=(hash(os.path.normcase(path)) & 0xFFFFFF) + 1)


@contextlib.contextmanager
def _patched(mod, **attrs):
    with contextlib.ExitStack() as st:
        for k, v in attrs.items():
            st.enter_context(mock.patch.object(mod, k, v))
        yield


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="sl-az-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.cwd = os.path.join(self.tmp, "cwd")
        self.repo = os.path.join(self.tmp, "repo")
        self.clone = os.path.join(self.tmp, "clone")
        self.good = os.path.join(self.tmp, "good", "bin")
        for d in (self.cwd, self.repo, self.clone, self.good):
            os.makedirs(d)

    def path(self, *entries):
        return os.pathsep.join(entries)

    def resolve(self, mod, *entries):
        return mod.resolve_az(self.path(*entries), self.cwd, self.repo, self.clone)

    def assertReason(self, mod, reason, *entries, **kw):
        with self.assertRaises(Exception) as cm:
            if "args" in kw:
                mod.resolve_az(*kw["args"])
            else:
                self.resolve(mod, *entries)
        self.assertEqual(type(cm.exception).__name__, "AzError")
        self.assertEqual(cm.exception.reason, reason)

    def assertNotFound(self, mod, *entries):
        self.assertReason(mod, "not_found", *entries)

    def assertFound(self, mod, *entries):
        got = self.resolve(mod, *entries)
        self.assertTrue(os.path.isabs(got))
        return got


class C1PlantedNotChosen(Base):
    def test_cwd_and_repo_not_chosen_even_in_path(self):
        _plant(self.cwd)
        _plant(os.path.join(self.repo, "tools"))
        _plant(self.clone)
        self.assertNotFound(sl_azcli, self.cwd, os.path.join(self.repo, "tools"), self.clone)

    def test_valid_later_entry_wins_over_planted(self):
        _plant(self.cwd)
        _plant(os.path.join(self.repo, "tools"))
        want = _plant(self.good)
        got = self.resolve(sl_azcli, self.cwd, os.path.join(self.repo, "tools"), self.good)
        self.assertEqual(os.path.normcase(got), os.path.normcase(want))

    def test_zone_inside_other_zone(self):
        sub = os.path.join(self.cwd, "deep", "er")
        _plant(sub)
        self.assertNotFound(sl_azcli, sub)

    def test_sibling_with_same_prefix_is_accepted(self):
        sib = os.path.join(self.tmp, "repo2", "bin")
        want = _plant(sib)
        self.assertEqual(os.path.normcase(self.resolve(sl_azcli, sib)), os.path.normcase(want))
        _plant(os.path.join(self.repo, "sub"))
        self.assertNotFound(sl_azcli, os.path.join(self.repo, "sub"))


class C2BadEntries(Base):
    def test_empty_and_relative_entries_give_nothing(self):
        _plant(self.good)
        old = os.getcwd()
        os.chdir(self.good)
        try:
            for entry in (".", "bin", ".." + os.sep + "bin", "   "):
                with self.subTest(entry=entry):
                    self.assertNotFound(sl_azcli, entry)
            self.assertReason(sl_azcli, "bad_input", "")
            self.assertNotFound(sl_azcli, "", "", ".")
        finally:
            os.chdir(old)

    def test_quoted_and_missing_entries(self):
        _plant(self.good)
        self.assertNotFound(sl_azcli, self.good + '"')
        self.assertNotFound(sl_azcli, '"' + self.good + '"')
        self.assertNotFound(sl_azcli, os.path.join(self.tmp, "nope"))

    def test_quoted_entry_is_refused_even_if_the_resolver_strips_quotes(self):
        _plant(self.good)

        def lax_real(p):
            return os.path.realpath(p.replace('"', ""), strict=True)

        with _patched(sl_azcli, _real=lax_real):
            self.assertNotFound(sl_azcli, self.good + '"')

    @unittest.skipIf(_winapi is None, "sin _winapi")
    def test_junction_to_repo_or_cwd_gives_nothing(self):
        _plant(os.path.join(self.repo, "bin"))
        _plant(self.cwd)
        j1 = os.path.join(self.tmp, "j-repo")
        j2 = os.path.join(self.tmp, "j-cwd")
        try:
            _winapi.CreateJunction(os.path.join(self.repo, "bin"), j1)
            _winapi.CreateJunction(self.cwd, j2)
        except OSError:
            self.skipTest("no se pudo crear la junction")
        self.assertNotFound(sl_azcli, j1, j2)

    def test_wrong_files_not_candidates(self):
        os.makedirs(os.path.join(self.good, "az.cmd" if NT else "az"))
        with open(os.path.join(self.good, "az.txt"), "w") as f:
            f.write("x")
        with open(os.path.join(self.good, "az.bat"), "w") as f:
            f.write("x")
        self.assertNotFound(sl_azcli, self.good)

    @unittest.skipUnless(NT, "solo Windows")
    def test_pure_entry_rules(self):
        ok = sl_azcli._entry_ok
        for bad in ("C:bin", "\\x", "/x", "\\\\srv\\share\\bin", "//srv/share/bin", "",
                    "C:\\x::$INDEX_ALLOCATION\\bin", 'C:\\x"', "C:\\x\x00"):
            with self.subTest(bad=bad):
                self.assertFalse(ok(bad))
        self.assertTrue(ok("C:\\x\\bin"))

    @unittest.skipUnless(NT, "solo Windows")
    def test_pure_real_rules(self):
        ok = sl_azcli._real_ok
        for bad in ("rel", "C:bin", "\\\\?\\C:\\x", "\\\\.\\C:\\x", "\\\\srv\\s\\x", "//srv/s/x",
                    "C:\\x::$DATA\\bin", "C:\\x\x01\\bin", "C:\\x\x7f"):
            with self.subTest(bad=bad):
                self.assertFalse(ok(bad))
                self.assertFalse(ok(bad, True))
        self.assertTrue(ok("C:\\Program Files (x86)\\bin", True))
        self.assertTrue(ok("C:\\R&D\\bin"))
        for ch in "&|<>^%!,;=":
            self.assertFalse(ok("C:\\a" + ch + "b", True), ch)
            self.assertTrue(ok("C:\\a" + ch + "b"), ch)

    @unittest.skipUnless(NT, "solo Windows")
    def test_cmd_metacharacters_in_the_real_path_are_refused(self):
        for folder in ("R&D", "%x%", "a!b", "a^b"):
            with self.subTest(folder=folder):
                d = os.path.join(self.tmp, folder, "bin")
                _plant(d)
                self.assertNotFound(sl_azcli, d)
        d = os.path.join(self.tmp, "with space (x)", "bin")
        want = _plant(d)
        self.assertEqual(os.path.normcase(self.resolve(sl_azcli, d)), os.path.normcase(want))

    @unittest.skipUnless(NT, "solo Windows")
    def test_unc_resolved_dir_is_refused(self):
        unc = "\\\\localhost\\c$\\sl\\bin"
        fake = _fake_os(lstat=_fake_lstat, isdir=lambda p: True)

        def fake_real(p):
            return unc if p == "Z:\\bin" else p

        with _patched(sl_azcli, _real=fake_real, os=fake):
            self.assertNotFound(sl_azcli, "Z:\\bin")

    @unittest.skipUnless(NT, "solo Windows")
    def test_unc_resolved_zone_or_relative_zone_is_zone_error(self):
        fake = _fake_os(lstat=_fake_lstat, isdir=lambda p: True)
        for bad in ("\\\\localhost\\c$\\x\\repo", "rel\\repo"):
            def fake_real(p, bad=bad):
                return bad if p == self.repo else p

            with self.subTest(bad=bad), _patched(sl_azcli, _real=fake_real, os=fake):
                self.assertReason(sl_azcli, "zone", self.good)

    def test_missing_zone_is_zone_error(self):
        nope = os.path.join(self.tmp, "nope")
        for args in ((nope, self.repo, self.clone), (self.cwd, nope, self.clone),
                     (self.cwd, self.repo, nope)):
            with self.subTest(args=args):
                self.assertReason(sl_azcli, "zone", args=(self.good,) + args)


class C3Resolves(Base):
    def test_valid_az_resolves_to_absolute_path(self):
        want = _plant(self.good)
        got = self.resolve(sl_azcli, self.tmp, self.good)
        self.assertTrue(os.path.isabs(got))
        self.assertEqual(os.path.normcase(got), os.path.normcase(want))

    def test_first_path_entry_wins(self):
        other = os.path.join(self.tmp, "other")
        _plant(other)
        want = _plant(self.good)
        got = self.resolve(sl_azcli, self.good, other)
        self.assertEqual(os.path.normcase(got), os.path.normcase(want))

    def test_bad_params(self):
        for args in ((None, self.cwd, self.repo, self.clone), ("x", "rel", self.repo, self.clone),
                     ("x", self.cwd, "", self.clone), ("x", self.cwd, self.repo, 3),
                     ("", self.cwd, self.repo, self.clone)):
            self.assertReason(sl_azcli, "bad_input", args=args)

    @unittest.skipUnless(NT, "solo Windows")
    def test_az_exe_is_a_candidate(self):
        want = _plant(self.good, "az.exe")
        self.assertEqual(os.path.normcase(self.resolve(sl_azcli, self.good)), os.path.normcase(want))

    def test_hardlinked_candidate_is_refused(self):
        p = _plant(self.good)
        other = os.path.join(self.tmp, "other")
        os.makedirs(other)
        try:
            os.link(p, os.path.join(other, os.path.basename(p)))
        except (OSError, AttributeError):
            self.skipTest("sin enlaces duros")
        self.assertNotFound(sl_azcli, self.good)
        self.assertNotFound(sl_azcli, other)

    def test_symlinked_candidate_is_refused(self):
        real = _plant(os.path.join(self.tmp, "elsewhere"))
        os.makedirs(os.path.join(self.tmp, "lnk"))
        try:
            os.symlink(real, os.path.join(self.tmp, "lnk", os.path.basename(real)))
        except (OSError, NotImplementedError):
            self.skipTest("sin enlaces simbolicos")
        self.assertNotFound(sl_azcli, os.path.join(self.tmp, "lnk"))


class C4FailsClosedNoProcess(Base):
    def test_fixed_message_no_paths_no_process(self):
        _plant(self.cwd)
        del _SEEN[:]
        _ACTIVE[0] = True
        try:
            with self.assertRaises(sl_azcli.AzError) as cm:
                self.resolve(sl_azcli, self.cwd, self.good)
            _plant(self.good)
            self.resolve(sl_azcli, self.good)
        finally:
            _ACTIVE[0] = False
        self.assertEqual(_SEEN, [])
        msg = str(cm.exception)
        self.assertEqual(msg, sl_azcli.MESSAGES["not_found"])
        for p in (self.tmp, self.cwd, self.good, "\\", "/"):
            self.assertNotIn(p, msg)
        self.assertEqual(set(sl_azcli.REASONS), set(sl_azcli.MESSAGES))

    def test_error_raised_outside_except(self):
        with self.assertRaises(sl_azcli.AzError) as cm:
            self.resolve(sl_azcli)
        self.assertIsNone(cm.exception.__context__)

    def test_hook_control_sees_a_process(self):
        del _SEEN[:]
        _ACTIVE[0] = True
        try:
            subprocess.run([sys.executable, "-I", "-B", "-c", "pass"], check=True)
        finally:
            _ACTIVE[0] = False
        self.assertIn("subprocess.Popen", _SEEN)


class Identity(Base):
    def test_alias_with_zone_identity_is_refused(self):
        alias = os.path.join(self.tmp, "alias")
        _plant(os.path.join(alias, "bin"))
        orig = sl_azcli._ident
        repo_id = orig(self.repo)
        self.assertIsNotNone(repo_id)

        def fake(p):
            if sl_azcli._norm(p) == sl_azcli._norm(alias):
                return repo_id
            return orig(p)

        with _patched(sl_azcli, _ident=fake):
            self.assertNotFound(sl_azcli, os.path.join(alias, "bin"))
        self.assertTrue(self.resolve(sl_azcli, os.path.join(alias, "bin")))

    def test_unidentifiable_candidate_is_dropped(self):
        _plant(self.good)
        orig = sl_azcli._ident

        def fake(p):
            if sl_azcli._norm(p) == sl_azcli._norm(self.good):
                return None
            return orig(p)

        with _patched(sl_azcli, _ident=fake):
            self.assertNotFound(sl_azcli, self.good)

    def test_unidentifiable_zone_is_zone_error(self):
        orig = sl_azcli._ident

        def fake(p):
            if sl_azcli._norm(p) == sl_azcli._norm(self.repo):
                return None
            return orig(p)

        with _patched(sl_azcli, _ident=fake):
            self.assertReason(sl_azcli, "zone", self.good)

    def test_zero_inode_is_unidentifiable(self):
        info = types.SimpleNamespace(st_ino=0, st_dev=1)
        with _patched(sl_azcli, os=_fake_os(lstat=lambda p: info)):
            self.assertIsNone(sl_azcli._ident("x"))


class Mutants(Base):
    def test_drop_cwd_exclusion(self):
        mod = _load_mutant(("for raw in (cwd, project_root, clone_root):",
                            "for raw in (project_root, clone_root):"))
        _plant(self.cwd)
        self.assertEqual(os.path.normcase(self.resolve(mod, self.cwd)),
                         os.path.normcase(os.path.join(self.cwd, os.listdir(self.cwd)[0])))
        self.assertNotFound(sl_azcli, self.cwd)

    def test_drop_repo_exclusion(self):
        mod = _load_mutant(("for raw in (cwd, project_root, clone_root):",
                            "for raw in (cwd, clone_root):"))
        _plant(self.repo)
        self.assertTrue(self.resolve(mod, self.repo))
        self.assertNotFound(sl_azcli, self.repo)

    def test_drop_clone_exclusion(self):
        mod = _load_mutant(("for raw in (cwd, project_root, clone_root):",
                            "for raw in (cwd, project_root):"))
        _plant(self.clone)
        self.assertTrue(self.resolve(mod, self.clone))
        self.assertNotFound(sl_azcli, self.clone)

    def test_drop_relative_exclusion(self):
        mod = _load_mutant(("if not _text_ok(entry) or not _absolute(entry):",
                            "if not _text_ok(entry):"))
        _plant(self.good)
        old = os.getcwd()
        os.chdir(self.good)
        try:
            self.assertTrue(self.resolve(mod, "."))
            self.assertNotFound(sl_azcli, ".")
        finally:
            os.chdir(old)

    @unittest.skipIf(_winapi is None, "sin _winapi")
    def test_drop_junction_resolution(self):
        mod = _load_mutant(("return os.path.realpath(path, strict=True)",
                            "return os.path.abspath(path)"))
        _plant(os.path.join(self.repo, "bin"))
        j = os.path.join(self.tmp, "j-repo")
        try:
            _winapi.CreateJunction(os.path.join(self.repo, "bin"), j)
        except OSError:
            self.skipTest("no se pudo crear la junction")
        self.assertTrue(mod.resolve_az(j, self.cwd, self.repo, self.clone))
        self.assertNotFound(sl_azcli, j)

    @unittest.skipIf(_winapi is None, "sin _winapi")
    def test_zone_given_as_junction(self):
        mod = _load_mutant(("real = _real(raw)", "real = os.path.abspath(raw)"))
        _plant(self.cwd)
        j = os.path.join(self.tmp, "j-cwd")
        try:
            _winapi.CreateJunction(self.cwd, j)
        except OSError:
            self.skipTest("no se pudo crear la junction")
        args = (self.cwd, j, self.repo, self.clone)
        self.assertTrue(mod.resolve_az(args[0], *args[1:]))
        self.assertReason(sl_azcli, "not_found", args=args)

    @unittest.skipIf(_winapi is None, "sin _winapi")
    def test_junction_inside_repo_pointing_outside(self):
        mod = _load_mutant(("if _in_any(os.path.abspath(entry), zones):", "if False:"),
                           ("if _excluded_resolved(os.path.abspath(entry), ids):", "if False:"))
        _plant(self.good)
        link = os.path.join(self.repo, "link")
        try:
            _winapi.CreateJunction(self.good, link)
        except OSError:
            self.skipTest("no se pudo crear la junction")
        self.assertTrue(self.resolve(mod, link))
        self.assertNotFound(sl_azcli, link)

    @unittest.skipIf(_winapi is None, "sin _winapi")
    def test_unresolved_entry_through_zone_junction_with_inner_link(self):
        # H-N1: J -> repo; repo\link -> good (fuera). La entrada J\link no esta en zonas por texto.
        mod = _load_mutant(("if _excluded_resolved(os.path.abspath(entry), ids):", "if False:"))
        _plant(self.good)
        link = os.path.join(self.repo, "link")
        j = os.path.join(self.tmp, "j-repo")
        try:
            _winapi.CreateJunction(self.good, link)
            _winapi.CreateJunction(self.repo, j)
        except OSError:
            self.skipTest("no se pudo crear la junction")
        entry = os.path.join(j, "link")
        self.assertTrue(self.resolve(mod, entry))
        self.assertNotFound(sl_azcli, entry)

    @unittest.skipIf(_winapi is None, "sin _winapi")
    def test_zone_text_of_unresolved_zone_argument(self):
        # S-M2a: la zona llega como junction J; el texto sin resolver de J debe contar.
        mod = _load_mutant(("texts.append(_norm(os.path.abspath(raw)))", "pass"),
                           ("if _excluded_resolved(os.path.abspath(entry), ids):", "if False:"))
        _plant(self.good)
        link = os.path.join(self.cwd, "link")
        j = os.path.join(self.tmp, "j-cwd")
        try:
            _winapi.CreateJunction(self.good, link)
            _winapi.CreateJunction(self.cwd, j)
        except OSError:
            self.skipTest("no se pudo crear la junction")
        args = (os.path.join(j, "link"), j, self.repo, self.clone)
        self.assertTrue(mod.resolve_az(*args))
        self.assertReason(sl_azcli, "not_found", args=args)

    @unittest.skipUnless(NT, "solo Windows")
    def test_cmd_before_exe_and_stops_at_first(self):
        # S-M2b: con az.cmd y az.exe en la misma carpeta gana az.cmd (orden de WINDOWS_NAMES).
        mod = _load_mutant(("                found = real\n                break",
                            "                found = real"))
        _plant(self.good, "az.cmd")
        _plant(self.good, "az.exe")
        self.assertEqual(os.path.basename(self.resolve(sl_azcli, self.good)).lower(), "az.cmd")
        self.assertEqual(os.path.basename(self.resolve(mod, self.good)).lower(), "az.exe")

    def test_zone_with_shell_characters_still_resolves(self):
        # S-M1: cwd y proyecto en una carpeta con caracteres de cmd: las zonas no usan el filtro estricto.
        mod = _load_mutant(("if _real_ok(real) and os.path.isdir(real):",
                            "if _real_ok(real, True) and os.path.isdir(real):"))
        odd = os.path.join(self.tmp, "R&D 100% (x)!")
        cwd = os.path.join(odd, "cwd")
        proj = os.path.join(odd, "proj")
        os.makedirs(cwd)
        os.makedirs(proj)
        want = _plant(self.good)
        args = (self.good, cwd, proj, self.clone)
        self.assertEqual(os.path.normcase(sl_azcli.resolve_az(*args)), os.path.normcase(want))
        self.assertReason(mod, "zone", args=args)

    def test_prefix_without_separator(self):
        mod = _load_mutant(("return n.startswith(z.rstrip(os.sep) + os.sep)", "return n.startswith(z)"))
        sib = os.path.join(self.tmp, "repo2", "bin")
        _plant(sib)
        self.assertReason(mod, "not_found", sib)
        self.assertTrue(self.resolve(sl_azcli, sib))

    @unittest.skipUnless(NT, "solo Windows")
    def test_norm_without_normcase(self):
        mod = _load_mutant(("return os.path.normcase(os.path.normpath(path))",
                            "return os.path.normpath(path)"))
        self.assertTrue(sl_azcli._inside(self.repo.upper(), self.repo.lower()))
        self.assertFalse(mod._inside(self.repo.upper(), self.repo.lower()))

    @unittest.skipUnless(NT, "solo Windows")
    def test_drive_relative_and_root_relative(self):
        m1 = _load_mutant((r'r"^[A-Za-z]:[\\/]"', r'r"^[A-Za-z]:"'))
        self.assertTrue(m1._entry_ok("C:bin"))
        self.assertFalse(sl_azcli._entry_ok("C:bin"))
        m2 = _load_mutant(("return bool(_DRIVE_RE.match(entry))",
                           'return entry.startswith(("\\\\", "/")) or bool(_DRIVE_RE.match(entry))'))
        self.assertTrue(m2._entry_ok("\\x"))
        self.assertFalse(sl_azcli._entry_ok("\\x"))

    @unittest.skipUnless(NT, "solo Windows")
    def test_unc_literal(self):
        mod = _load_mutant(("return bool(_DRIVE_RE.match(entry))",
                            'return entry.startswith("\\\\") or bool(_DRIVE_RE.match(entry))'),
                           ("if _unc(entry):", "if False:"))
        self.assertTrue(mod._entry_ok("\\\\srv\\share\\bin"))
        self.assertFalse(sl_azcli._entry_ok("\\\\srv\\share\\bin"))

    def test_quote_rule(self):
        mod = _load_mutant(("if '\"' in entry:", "if False:"))
        _plant(self.good)

        def lax_real(p):
            return os.path.realpath(p.replace('"', ""), strict=True)

        with mock.patch.object(mod, "_real", lax_real):
            self.assertTrue(self.resolve(mod, self.good + '"'))

    @unittest.skipUnless(NT, "solo Windows")
    def test_colon_rules(self):
        m1 = _load_mutant(('if os.name == "nt" and ":" in entry[2:]:', "if False:"))
        self.assertTrue(m1._entry_ok("C:\\x::$INDEX_ALLOCATION\\bin"))
        self.assertFalse(sl_azcli._entry_ok("C:\\x::$INDEX_ALLOCATION\\bin"))
        m2 = _load_mutant(('if os.name == "nt" and ":" in path[2:]:', "if False:"))
        self.assertTrue(m2._real_ok("C:\\x::$INDEX_ALLOCATION\\bin"))
        self.assertFalse(sl_azcli._real_ok("C:\\x::$INDEX_ALLOCATION\\bin"))

    @unittest.skipUnless(NT, "solo Windows")
    def test_cmd_characters_rule(self):
        mod = _load_mutant(("if strict_chars and _CMD_RE.search(path):", "if False:"))
        d = os.path.join(self.tmp, "R&D", "bin")
        _plant(d)
        self.assertTrue(self.resolve(mod, d))
        self.assertNotFound(sl_azcli, d)

    def test_reparse_attribute(self):
        mod = _load_mutant(('if getattr(info, "st_file_attributes", 0) & _REPARSE:', "if False:"))
        want = _plant(self.good)
        real_lstat = os.lstat

        def lstat(p):
            if os.path.normcase(p) == os.path.normcase(want):
                return types.SimpleNamespace(st_mode=stat.S_IFREG | 0o755, st_nlink=1, st_ino=5,
                                             st_dev=1, st_file_attributes=0x400)
            return real_lstat(p)

        fake = _fake_os(lstat=lstat)
        with mock.patch.object(mod, "os", fake):
            self.assertTrue(self.resolve(mod, self.good))
        with _patched(sl_azcli, os=fake):
            self.assertNotFound(sl_azcli, self.good)

    def test_hardlink_count(self):
        mod = _load_mutant(('if getattr(info, "st_nlink", 1) != 1:', "if False:"))
        p = _plant(self.good)
        other = os.path.join(self.tmp, "other")
        os.makedirs(other)
        try:
            os.link(p, os.path.join(other, os.path.basename(p)))
        except (OSError, AttributeError):
            self.skipTest("sin enlaces duros")
        self.assertTrue(self.resolve(mod, self.good))
        self.assertNotFound(sl_azcli, self.good)

    def test_candidate_dirname_and_basename(self):
        _plant(self.good)
        name = "az.cmd" if NT else "az"
        elsewhere = _plant(os.path.join(self.tmp, "elsewhere"))
        sibling = _plant(self.good, "az-other.cmd" if NT else "az-other")

        def to_other_dir(p):
            if os.path.basename(p) == name:
                return elsewhere
            return os.path.realpath(p, strict=True)

        def to_sibling(p):
            if os.path.basename(p) == name:
                return sibling
            return os.path.realpath(p, strict=True)

        m1 = _load_mutant(("if _norm(os.path.dirname(real)) != _norm(real_dir):", "if False:"))
        with mock.patch.object(m1, "_real", to_other_dir):
            self.assertTrue(self.resolve(m1, self.good))
        with _patched(sl_azcli, _real=to_other_dir):
            self.assertNotFound(sl_azcli, self.good)
        m2 = _load_mutant(("if _norm(os.path.basename(real)) != _norm(name):", "if False:"))
        with mock.patch.object(m2, "_real", to_sibling):
            self.assertTrue(self.resolve(m2, self.good))
        with _patched(sl_azcli, _real=to_sibling):
            self.assertNotFound(sl_azcli, self.good)

    @unittest.skipUnless(NT, "solo Windows")
    def test_names_without_az_exe(self):
        mod = _load_mutant(('WINDOWS_NAMES = ("az.cmd", "az.exe")', 'WINDOWS_NAMES = ("az.cmd",)'))
        _plant(self.good, "az.exe")
        self.assertNotFound(mod, self.good)
        self.assertTrue(self.resolve(sl_azcli, self.good))

    def test_identity_checks(self):
        m_cmp = _load_mutant(("if ident is None or ident in zone_ids:", "if ident is None:"))
        m_none = _load_mutant(("if ident is None or ident in zone_ids:", "if ident in zone_ids:"))
        for mod, ident, ids, expect in ((m_cmp, (1, 2), {(1, 2)}, False),
                                        (m_none, None, {(1, 2)}, False)):
            with mock.patch.object(mod, "_ident", lambda p, i=ident: i):
                self.assertEqual(mod._excluded("/a/b", ids), expect)
        for ident, ids in (((1, 2), {(1, 2)}), (None, {(1, 2)})):
            with mock.patch.object(sl_azcli, "_ident", lambda p, i=ident: i):
                self.assertTrue(sl_azcli._excluded("/a/b", ids))
        with mock.patch.object(sl_azcli, "_ident", lambda p: (9, 9)):
            self.assertFalse(sl_azcli._excluded("/a/b", {(1, 2)}))

    def test_zone_failed_and_strict(self):
        nope = os.path.join(self.tmp, "nope")
        args = (self.good, nope, self.repo, self.clone)
        m1 = _load_mutant(("if failed:", "if False:"))
        self.assertReason(m1, "not_found", args=args)
        self.assertReason(sl_azcli, "zone", args=args)
        m2 = _load_mutant(("return os.path.realpath(path, strict=True)", "return os.path.realpath(path)"))
        fake = _fake_os(lstat=_fake_lstat, isdir=lambda p: True)
        with mock.patch.object(m2, "os", fake):
            try:
                m2.resolve_az(*args)
                reason = None
            except Exception as exc:
                reason = getattr(exc, "reason", None)
            self.assertNotEqual(reason, "zone")
        with _patched(sl_azcli, os=fake):
            self.assertReason(sl_azcli, "zone", args=args)

    @unittest.skipUnless(NT, "solo Windows")
    def test_unc_resolution_checks(self):
        fake = _fake_os(lstat=_fake_lstat, isdir=lambda p: True)
        unc = "\\\\localhost\\c$\\sl\\bin"

        def fake_real(p):
            return unc if p == "Z:\\bin" else p

        mod = _load_mutant(("if not _real_ok(real_dir, True):", "if False:"),
                           ("if not _real_ok(real, True):", "if False:"))
        with mock.patch.object(mod, "_real", fake_real), mock.patch.object(mod, "os", fake):
            self.assertTrue(self.resolve(mod, "Z:\\bin"))
        zone_mod = _load_mutant(("if _real_ok(real) and os.path.isdir(real):",
                                 "if os.path.isdir(real):"))

        def zone_real(p):
            return "rel\\repo" if p == self.repo else p

        with mock.patch.object(zone_mod, "_real", zone_real), mock.patch.object(zone_mod, "os", fake):
            self.assertTrue(self.resolve(zone_mod, self.good))
        with _patched(sl_azcli, _real=zone_real, os=fake):
            self.assertReason(sl_azcli, "zone", self.good)

    def test_zone_unidentifiable_mutant(self):
        mod = _load_mutant(("if ident is None:\n            failed = True", "if False:\n            failed = True"))
        orig = mod._ident
        with mock.patch.object(mod, "_ident",
                               lambda p: None if mod._norm(p) == mod._norm(self.repo) else orig(p)):
            with self.assertRaises(Exception) as cm:
                self.resolve(mod, self.good)
            self.assertNotEqual(getattr(cm.exception, "reason", None), "zone")


class Static(unittest.TestCase):
    OS_ATTRS = ("path", "name", "sep", "pathsep", "lstat", "access", "X_OK")
    PATH_ATTRS = ("realpath", "abspath", "normpath", "normcase", "dirname", "basename", "join", "isdir", "lexists")
    BANNED_NAMES = ("__import__", "setattr", "eval", "exec", "open", "compile", "globals",
                    "vars", "subprocess", "ctypes", "shutil", "socket", "ssl", "importlib")

    def tree(self, text=None):
        if text is None:
            with open(SRC, "r", encoding="ascii") as f:
                text = f.read()
        return ast.parse(text)

    def problems(self, text=None):
        tree = self.tree(text)
        found = []
        os_values = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for a in node.names:
                    if a.name not in ("os", "re", "stat"):
                        found.append("import " + a.name)
            elif isinstance(node, ast.ImportFrom):
                found.append("from " + str(node.module))
            elif isinstance(node, ast.Attribute):
                v = node.value
                if isinstance(v, ast.Name) and v.id == "os":
                    os_values.add(id(v))
                    if node.attr not in self.OS_ATTRS:
                        found.append("os." + node.attr)
                elif (isinstance(v, ast.Attribute) and isinstance(v.value, ast.Name)
                      and v.value.id == "os" and v.attr == "path"):
                    if node.attr not in self.PATH_ATTRS:
                        found.append("os.path." + node.attr)
            elif isinstance(node, ast.Name) and node.id in self.BANNED_NAMES:
                found.append("name " + node.id)
            elif (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                  and node.func.id == "getattr" and node.args
                  and isinstance(node.args[0], ast.Name) and node.args[0].id == "os"):
                found.append("getattr(os)")
        for node in ast.walk(tree):
            if isinstance(node, ast.Name) and node.id == "os" and id(node) not in os_values:
                found.append("os usado como valor")
        bases = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Attribute) and self._is_os_path(node.value):
                bases.add(id(node.value))
        for node in ast.walk(tree):
            if self._is_os_path(node) and id(node) not in bases:
                found.append("os.path usado como valor")
        return found

    @staticmethod
    def _is_os_path(node):
        return (isinstance(node, ast.Attribute) and node.attr == "path"
                and isinstance(node.value, ast.Name) and node.value.id == "os")

    def test_clean(self):
        self.assertEqual(self.problems(), [])

    def test_ascii(self):
        with open(SRC, "rb") as f:
            data = f.read()
        data.decode("ascii")
        self.assertNotIn(b"\r", data.replace(b"\r\n", b"\n"))

    def test_verifier_mutants(self):
        with open(SRC, "r", encoding="ascii") as f:
            base = f.read()
        for extra in ("import subprocess", "import shutil", "x = os.environ", "y = os.getenv('A')",
                      "import ctypes", "import socket", "z = os.system('a')", "w = os.getcwd()",
                      "os.posix_spawn('a', [], {})", "os.fork()", "os.open('a', 0)",
                      "__import__('subprocess')", "getattr(os, 'system')", "q = os",
                      "from os import system", "os.path.expanduser('~')", "os.startfile('a')",
                      "os.spawnl(0, 'a')", "os.execv('a', [])", "os.popen('a')",
                      "p = os.path\np.expanduser('~')", "os.path.expanduser",
                      "os.chdir('a')", "os.putenv('a', 'b')", "eval('1')", "open('a')"):
            with self.subTest(extra=extra):
                self.assertTrue(self.problems(base + "\n" + extra + "\n"), extra)

    def test_module_imports_nothing_dangerous_at_runtime(self):
        code = ("import sys; before = set(sys.modules); sys.path.insert(0, %r); import sl_azcli; "
                "new = set(sys.modules) - before; "
                "bad = [m for m in new if m.split('.')[0] in ('subprocess','socket','ssl','ctypes',"
                "'shutil','tempfile','urllib','http','_socket')]; "
                "sys.exit(1 if bad else 0)" % TOOLS)
        self.assertEqual(subprocess.run([sys.executable, "-I", "-B", "-c", code]).returncode, 0)


if __name__ == "__main__":
    unittest.main()
