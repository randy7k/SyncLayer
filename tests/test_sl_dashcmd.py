"""Pruebas de la escritura del Dashboard de `sl_cli` (sprint s2, tarjeta c20, T1; solo biblioteca estandar).

T1 cubre `_dash_target_ok` y `_dash_write` (la unica escritura nueva, por ui_config.write_data_file), la carga de `sl_dashpage` en
`sl_cli` y el verificador estatico `dash_write_problems` con mutantes EJECUTADOS. T2 (forma `sprint dashboard`): Grammar, OneOrder (criterio 1),
Gitignore (criterio 4), InvalidState (criterio 5), Console, Refusals y Mutants.
Decision del propietario (F3 = pisar): una `dashboard.html` existente que NO empieza por el marcador SE REEMPLAZA; el destino no puede
ser un enlace, una carpeta, un archivo con mas de un enlace duro ni un reanalisis. F5: con el `.gitignore` de `.synclayer` distinto de
`exacto` no se escribe ni se crea nada.
Cada prueba usa carpetas temporales. El archivo es ASCII y no lleva ningun nombre de agente como literal (esta en PARAMETRIZED de
tests/test_rename.py).
"""

import ast
import contextlib
import html.parser
import io
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import types
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
sys.path.insert(0, HERE)
sys.path.insert(0, TOOLS)

import product_ref as pr  # noqa: E402
import sl_cli  # noqa: E402
import sl_dash  # noqa: E402
import sl_dashpage  # noqa: E402
import test_sl_cli as tc  # noqa: E402
import test_sl_launcher as tl  # noqa: E402
import test_sl_sprint_move as tsm  # noqa: E402

PAGE = sl_dashpage.PAGE_PREFIX + b"<html><body>pagina</body></html>\n"
WRITER = "_dash_write"
CALL = "ui_config.write_data_file(folder, DASH_PAGE_FILE, page, check)"


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="sl-dashcmd-"))
        self.junctions = []
        self.addCleanup(self.cleanup)
        self.root = os.path.join(self.tmp, "proj")
        os.makedirs(self.root)
        self.syn = os.path.join(self.root, ".synclayer")
        self.dest = os.path.join(self.syn, "dashboard.html")

    def cleanup(self):
        for path in self.junctions:
            try:
                os.rmdir(path)
            except OSError:
                pass
        shutil.rmtree(self.tmp, ignore_errors=True)

    def ready(self, ignore=b"*\n"):
        """`.synclayer` con el .gitignore indicado (None: sin carpeta)."""
        if ignore is not None:
            os.makedirs(self.syn, exist_ok=True)
            with open(os.path.join(self.syn, ".gitignore"), "wb") as handle:
                handle.write(ignore)

    def put(self, data):
        os.makedirs(self.syn, exist_ok=True)
        with open(self.dest, "wb") as handle:
            handle.write(data)

    def page(self):
        with open(self.dest, "rb") as handle:
            return handle.read()

    def listing(self):
        return sorted(os.listdir(self.syn)) if os.path.isdir(self.syn) else None

    def snap(self):
        return tc.tree_hash(self.root)

    def write(self, page=PAGE):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            result = sl_cli._dash_write(self.root, page)
        return result, err.getvalue()

    def make_link_dir(self, link, real):
        os.makedirs(real, exist_ok=True)
        try:
            os.symlink(real, link, target_is_directory=True)
            return
        except (OSError, NotImplementedError, AttributeError):
            pass
        try:
            import _winapi
            _winapi.CreateJunction(real, link)
        except (ImportError, OSError, AttributeError) as exc:
            self.skipTest("no se pudo crear un enlace: %s" % exc)
        self.junctions.append(link)


class Constants(unittest.TestCase):
    def test_the_page_module_is_loaded_and_the_file_name_comes_from_it(self):
        self.assertIs(sl_cli.sl_dashpage, sl_dashpage)
        self.assertEqual(sl_cli.DASH_PAGE_FILE, sl_dashpage.PAGE_FILE)
        self.assertEqual(sl_cli.DASH_PAGE_FILE, "dashboard.html")

    def test_the_messages_are_fixed_ascii_without_data(self):
        for name in ("MSG_DASH_GITIGNORE", "MSG_DASH_CWD", "MSG_DASH_TARGET", "MSG_DASH_CHANGED", "MSG_DASH_FAILED", "MSG_DASH_NOTE"):
            value = getattr(sl_cli, name)
            self.assertIsInstance(value, str, name)
            self.assertTrue(value and value.isascii(), name)
            self.assertNotIn("%", value, name)
            self.assertNotIn("cwd", value.lower(), name)

    def test_the_state_texts_cover_every_dash_state(self):
        self.assertEqual(sorted(sl_cli.DASH_STATE_TEXTS), ["absent", "internal", "invalid", "ok"])
        self.assertTrue(set(sl_dash.MESSAGES) <= set(sl_cli.DASH_STATE_TEXTS))
        for value in sl_cli.DASH_STATE_TEXTS.values():
            self.assertTrue(value and value.isascii() and "%" not in value)

    def test_the_gitignore_message_does_not_promise_to_create_it(self):
        text = sl_cli.MSG_DASH_GITIGNORE
        self.assertIn("no se escribio nada", text)
        for promise in ("se creo", "se crea", "se reescribe", "se corrige"):
            self.assertNotIn(promise, text)
        # si falta lo crea /sl-clear (o a mano); si es distinto, el usuario lo deja como el asterisco y el salto de linea
        self.assertIn("Si falta, lo mas simple es crearlo a mano con un asterisco y un salto de linea", text)
        self.assertIn("/sl-clear tambien lo crea, pero ademas escribe un traspaso y lleva al flujo de /clear", text)
        self.assertIn("si no se pudo verificar", text)
        self.assertNotIn("/sl-clear lo crea", text)
        self.assertIn("si es distinto, el usuario lo deja como un asterisco mas un salto de linea", text)


class Target(Base):
    def ok(self):
        return sl_cli._dash_target_ok(self.dest)

    def test_an_absent_destination_is_fine(self):
        self.ready()
        self.assertTrue(self.ok())
        shutil.rmtree(self.syn)
        self.assertTrue(self.ok())   # tampoco existe la carpeta

    def test_any_regular_file_is_fine_with_or_without_the_marker(self):
        self.ready()
        other = (sl_cli.RELEASE_NOTES_MARKER + "\n").encode("ascii")
        for data in (PAGE, sl_dashpage.PAGE_PREFIX, sl_dashpage.PAGE_PREFIX.split(b"\n")[0] + b"\n", b"", b"mi archivo\n", other,
                     b"\xef\xbb\xbf" + PAGE):
            with self.subTest(data=data[:20]):
                self.put(data)
                self.assertTrue(self.ok())

    def test_a_folder_is_refused(self):
        self.ready()
        os.makedirs(os.path.join(self.dest, "x"))
        self.assertFalse(self.ok())

    def test_two_hard_links_are_refused(self):
        self.ready()
        self.put(PAGE)
        try:
            os.link(self.dest, os.path.join(self.tmp, "twin.html"))
        except (OSError, NotImplementedError, AttributeError) as exc:
            self.skipTest("no se pudo crear el enlace duro: %s" % exc)
        self.assertFalse(self.ok())

    def test_a_link_or_junction_is_refused(self):
        self.ready()
        self.make_link_dir(self.dest, os.path.join(self.tmp, "real"))
        self.assertFalse(self.ok())

    def test_a_failing_lstat_that_is_not_absence_is_refused(self):
        self.ready()
        self.put(PAGE)
        real = os.lstat

        def fail(path, *rest, **kw):
            if os.path.normcase(str(path)) == os.path.normcase(self.dest):
                raise PermissionError("x")
            return real(path, *rest, **kw)
        with mock.patch("os.lstat", fail):
            self.assertFalse(self.ok())

    def simulated_reparse(self):
        """Un lstat que dice archivo regular con UN enlace duro Y el atributo de reanalisis (como un marcador de nube): solo `_reparse` lo ve."""
        self.ready()
        self.put(PAGE)
        real = os.lstat
        mode = real(self.dest).st_mode

        def fake(path, *rest, **kw):
            if os.path.normcase(str(path)) == os.path.normcase(self.dest):
                return types.SimpleNamespace(st_mode=mode, st_nlink=1, st_file_attributes=0x400)
            return real(path, *rest, **kw)
        return mock.patch("os.lstat", fake)

    def test_a_regular_file_with_the_reparse_attribute_is_refused(self):
        with self.simulated_reparse():
            self.assertFalse(self.ok())

    def test_the_reparse_check_is_what_refuses_it(self):
        # mutante: sin `not _reparse(st)` el archivo simulado se aceptaria
        variant = tc.load_variant("return st is not None and not _reparse(st) and stat.S_ISREG(st.st_mode) and st.st_nlink == 1",
                                  "return st is not None and stat.S_ISREG(st.st_mode) and st.st_nlink == 1")
        with self.simulated_reparse():
            self.assertTrue(variant._dash_target_ok(self.dest))
            self.assertFalse(sl_cli._dash_target_ok(self.dest))


class Writer(Base):
    def test_writes_exactly_the_bytes_given_and_leaves_no_temporary(self):
        self.ready()
        result, err = self.write()
        self.assertEqual((result, err), (True, ""))
        self.assertEqual(self.page(), PAGE)
        self.assertEqual(self.listing(), [".gitignore", "dashboard.html"])

    def test_a_page_of_the_worst_case_size_is_written_whole(self):
        # c19 midio unos 3,45 MB en el peor caso; write_data_file no tiene tope propio
        self.ready()
        big = sl_dashpage.PAGE_PREFIX + (b"a" * 70 + b"\n") * 60000
        self.assertGreater(len(big), 4000000)
        self.assertEqual(self.write(big), (True, ""))
        self.assertEqual(self.page(), big)

    def test_a_real_page_of_the_collected_data_is_written(self):
        self.ready()
        page = sl_dashpage.render(sl_cli._dash_collect(self.root))
        self.assertEqual(self.write(page), (True, ""))
        self.assertEqual(self.page(), page)
        self.assertTrue(self.page().startswith(sl_dashpage.PAGE_PREFIX))

    def test_a_foreign_destination_is_replaced(self):
        # F3 = pisar: un archivo sin el marcador se reemplaza sin avisar de el
        self.ready()
        for data in (b"mi archivo\n", b"", (sl_cli.RELEASE_NOTES_MARKER + "\n").encode("ascii"), sl_dashpage.PAGE_PREFIX[:10]):
            with self.subTest(data=data):
                self.put(data)
                self.assertEqual(self.write(), (True, ""))
                self.assertEqual(self.page(), PAGE)
                self.assertEqual(self.listing(), [".gitignore", "dashboard.html"])

    def test_a_destination_with_the_marker_is_replaced(self):
        self.ready()
        self.put(sl_dashpage.PAGE_PREFIX + b"viejo\n")
        self.assertEqual(self.write(), (True, ""))
        self.assertEqual(self.page(), PAGE)

    def test_a_gitignore_that_is_not_exact_writes_and_creates_nothing(self):
        cases = ((None, None), ("folder-without-file", None), (b"*\r\n", b"*\r\n"), (b"*", b"*"), (b"*\n*\n", b"*\n*\n"),
                 (b"\xef\xbb\xbf*\n", b"\xef\xbb\xbf*\n"), (b"", b""))
        for label, ignore in cases:
            with self.subTest(case=label):
                shutil.rmtree(self.syn, ignore_errors=True)
                existed = False
                if label == "folder-without-file":
                    os.makedirs(self.syn)
                    existed = True
                elif ignore is not None:
                    self.ready(ignore)
                    existed = True
                before = self.snap()
                result, err = self.write()
                self.assertFalse(result)
                self.assertEqual(err.strip(), sl_cli.MSG_DASH_GITIGNORE)
                self.assertEqual(self.snap(), before)
                self.assertEqual(os.path.exists(self.syn), existed)
                self.assertFalse(os.path.exists(self.dest))

    def test_a_linked_synclayer_folder_writes_nothing(self):
        real = os.path.join(self.tmp, "elsewhere")
        os.makedirs(real)
        with open(os.path.join(real, ".gitignore"), "wb") as handle:
            handle.write(b"*\n")
        self.make_link_dir(self.syn, real)
        before = tc.tree_hash(real)
        result, err = self.write()
        self.assertFalse(result)
        self.assertEqual(err.strip(), sl_cli.MSG_DASH_GITIGNORE)
        self.assertEqual(tc.tree_hash(real), before)

    def test_a_folder_a_link_or_two_hard_links_as_destination_are_never_touched(self):
        self.ready()
        os.makedirs(os.path.join(self.dest, "x"))
        result, err = self.write()
        self.assertEqual((result, err.strip()), (False, sl_cli.MSG_DASH_TARGET))
        self.assertTrue(os.path.isdir(os.path.join(self.dest, "x")))
        shutil.rmtree(self.dest)
        real = os.path.join(self.tmp, "real-folder")
        self.make_link_dir(self.dest, real)
        before = tc.tree_hash(real)
        result, err = self.write()
        self.assertEqual((result, err.strip()), (False, sl_cli.MSG_DASH_TARGET))
        self.assertEqual(tc.tree_hash(real), before)

    def test_two_hard_links_are_never_touched(self):
        self.ready()
        self.put(PAGE)
        twin = os.path.join(self.tmp, "twin.html")
        try:
            os.link(self.dest, twin)
        except (OSError, NotImplementedError, AttributeError) as exc:
            self.skipTest("no se pudo crear el enlace duro: %s" % exc)
        before = (self.page(), tc.tree_hash(self.tmp))
        result, err = self.write(sl_dashpage.PAGE_PREFIX + b"otra\n")
        self.assertEqual((result, err.strip()), (False, sl_cli.MSG_DASH_TARGET))
        self.assertEqual((self.page(), tc.tree_hash(self.tmp)), before)

    def test_bytes_that_do_not_start_with_the_marker_are_never_written(self):
        self.ready()
        before = self.snap()
        for bad in (b"<html></html>\n", b"", sl_dashpage.PAGE_PREFIX[:-1], PAGE.decode("ascii"), bytearray(PAGE), None,
                    b" " + PAGE):
            with self.subTest(bad=repr(bad)[:30]):
                result, err = self.write(bad)
                self.assertEqual((result, err.strip()), (False, sl_cli.MSG_DASH_FAILED))
                self.assertEqual(self.snap(), before)

    def test_a_change_between_the_checks_and_the_publication_keeps_the_old_file(self):
        self.ready()
        self.put(b"viejo\n")
        before = self.snap()
        with mock.patch.object(sl_cli, "_dash_target_ok", side_effect=[True, False]):
            result, err = self.write()
        self.assertEqual((result, err.strip()), (False, sl_cli.MSG_DASH_CHANGED))
        self.assertEqual(self.snap(), before)
        self.assertEqual(self.listing(), [".gitignore", "dashboard.html"])
        real = sl_cli._gitignore_state
        calls = []

        def flip(folder):
            calls.append(folder)
            return real(folder) if len(calls) < 2 else "distinto"
        with mock.patch.object(sl_cli, "_gitignore_state", flip):
            result, err = self.write()
        self.assertEqual((result, err.strip()), (False, sl_cli.MSG_DASH_CHANGED))
        self.assertEqual(self.snap(), before)

    def test_a_failing_replace_leaves_no_temporary_and_the_old_file(self):
        self.ready()
        self.put(b"viejo\n")
        before = self.snap()
        with mock.patch("os.replace", side_effect=OSError("secreto")):
            result, err = self.write()
        self.assertEqual((result, err.strip()), (False, sl_cli.MSG_DASH_FAILED))
        self.assertNotIn("secreto", err)
        self.assertEqual(self.snap(), before)
        self.assertEqual(self.listing(), [".gitignore", "dashboard.html"])

    def test_a_failing_write_leaves_no_temporary(self):
        self.ready()
        before = self.snap()
        with mock.patch("os.write", side_effect=OSError("x")):
            result, err = self.write()
        self.assertEqual((result, err.strip()), (False, sl_cli.MSG_DASH_FAILED))
        self.assertEqual(self.snap(), before)
        self.assertEqual(self.listing(), [".gitignore"])

    def test_ctrl_c_during_the_replace_removes_only_the_temporary(self):
        self.ready()
        self.put(b"viejo\n")
        before = self.snap()
        with mock.patch("os.replace", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                self.write()
        self.assertEqual(self.snap(), before)
        self.assertEqual(self.listing(), [".gitignore", "dashboard.html"])

    def test_the_config_error_reasons_map_to_the_right_fixed_message(self):
        self.ready()
        before = self.snap()
        # `target` y `link` hablan de la carpeta .synclayer (el destino ya se comprobo): es un cambio durante la escritura
        table = {"changed": sl_cli.MSG_DASH_CHANGED, "target": sl_cli.MSG_DASH_CHANGED, "link": sl_cli.MSG_DASH_CHANGED,
                 "not_file": sl_cli.MSG_DASH_TARGET, "hardlink": sl_cli.MSG_DASH_TARGET, "unreadable": sl_cli.MSG_DASH_TARGET,
                 "tmp_create": sl_cli.MSG_DASH_FAILED, "write": sl_cli.MSG_DASH_FAILED, "replace": sl_cli.MSG_DASH_FAILED,
                 "bad_argument": sl_cli.MSG_DASH_FAILED}
        for reason, message in table.items():
            with self.subTest(reason=reason):
                with mock.patch.object(sl_cli.ui_config, "write_data_file", side_effect=sl_cli.ui_config.ConfigError(reason)):
                    result, err = self.write()
                self.assertEqual((result, err.strip()), (False, message))
                self.assertEqual(self.snap(), before)

    def test_it_never_creates_the_synclayer_folder(self):
        before = self.snap()
        result, _err = self.write()
        self.assertFalse(result)
        self.assertFalse(os.path.exists(self.syn))
        self.assertEqual(self.snap(), before)


# ---------------------------------------------------------------------------------------------------------------
# verificador estatico del escritor (defensa en profundidad: la garantia es la prueba de comportamiento y el hook de eventos de T3)
# ---------------------------------------------------------------------------------------------------------------

def dash_write_problems(text):
    """`_dash_write` no usa `os` (salvo os.path), sl_product, STATE_REL, ui_jobs, ui_server ni subprocess; hace UNA llamada a
    ui_config.write_data_file(folder, DASH_PAGE_FILE, page, check), sin palabras clave, con `check` una lambda asignada una sola vez que
    llama a `_gitignore_state` y a `_dash_target_ok`; esas dos comprobaciones se llaman tambien ANTES de la llamada, y antes de ellas se
    exige que `page` sea `bytes` y empiece por sl_dashpage.PAGE_PREFIX. El escritor solo lo llama `_sprint_dashboard` (T2) con
    (root, page). Orden por posicion en el texto, no por flujo de control. Cada problema es (clase, detalle, linea)."""
    problems = []
    tree = ast.parse(text)
    parents = {}
    for node in ast.walk(tree):
        for child in ast.iter_child_nodes(node):
            parents[id(child)] = node
    writer = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == WRITER]
    if len(writer) != 1:
        return [("writer-count", len(writer), None)]
    calls = [n for n in ast.walk(writer[0]) if isinstance(n, ast.Call) and tc._dotted(n.func) == "ui_config.write_data_file"]
    if len(calls) != 1:
        return [("write-data-file-count", len(calls), None)]
    call = calls[0]
    names = [a.id if isinstance(a, ast.Name) else None for a in call.args]
    if names != ["folder", "DASH_PAGE_FILE", "page", "check"] or call.keywords:
        problems.append(("write-data-file-args", names, call.lineno))
    for node in ast.walk(writer[0]):
        if isinstance(node, ast.Name) and node.id in ("os", "sl_product", "STATE_REL", "ui_jobs", "ui_server", "subprocess"):
            parent = parents.get(id(node))
            if not (node.id == "os" and isinstance(parent, ast.Attribute) and parent.attr == "path"):
                problems.append(("forbidden-name", node.id, node.lineno))
    assigns = [n for n in ast.walk(writer[0]) if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "check" for t in n.targets)]
    if len(assigns) != 1 or not isinstance(assigns[0].value, ast.Lambda):
        problems.append(("check-assign", len(assigns), None))
        in_check = set()
    else:
        inside = {n.func.id for n in ast.walk(assigns[0].value) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
        if not {"_gitignore_state", "_dash_target_ok"} <= inside:
            problems.append(("check-body", sorted(inside), assigns[0].lineno))
        in_check = {id(n) for n in ast.walk(assigns[0].value)}
    before = [n.func.id for n in ast.walk(writer[0]) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.lineno < call.lineno
              and id(n) not in in_check and n.func.id in ("_gitignore_state", "_dash_target_ok")]
    if sorted(before) != ["_dash_target_ok", "_gitignore_state"]:
        problems.append(("checks-before-write", sorted(before), None))
    src = ast.get_source_segment(text, writer[0]) or ""
    write_at = src.find("ui_config.write_data_file(")
    page_checks = ("type(page) is not bytes", "page.startswith(sl_dashpage.PAGE_PREFIX)")
    for needle in page_checks:
        if src.find(needle) < 0 or src.find(needle) > src.find('_gitignore_state(root) != "exacto"'):
            problems.append(("page-check-before-the-checks", needle, writer[0].lineno))
    if write_at < 0:
        problems.append(("no-write", None, writer[0].lineno))
    for node in ast.walk(tree):
        if isinstance(node, (ast.Name, ast.Attribute)) and (node.id if isinstance(node, ast.Name) else node.attr) == WRITER:
            if tc._enclosing_function(node, parents) not in ("_sprint_dashboard", WRITER):
                problems.append(("writer-caller", None, node.lineno))
        if isinstance(node, ast.Call) and tc._dotted(node.func) == WRITER:
            if [a.id if isinstance(a, ast.Name) else None for a in node.args] != ["root", "page"] or node.keywords:
                problems.append(("writer-args", None, node.lineno))
    return problems


class StaticWriter(unittest.TestCase):
    def test_the_real_module_is_clean(self):
        self.assertEqual(dash_write_problems(tc.source_text()), [])

    def test_the_verifier_catches_mutants(self):
        base = tc.source_text()
        self.assertEqual(dash_write_problems(base), [])

        def swap(old, new):
            self.assertEqual(base.count(old), 1, old)
            return base.replace(old, new)
        check = 'check = lambda: _gitignore_state(root) == "exacto" and _dash_target_ok(dest)'
        guard = '    if _gitignore_state(root) != "exacto":\n        _say(MSG_DASH_GITIGNORE, sys.stderr)\n        return False\n    if not _dash_target_ok(dest):'
        mutants = {
            "second-call-in-the-writer": swap(CALL, CALL + "\n        " + CALL),
            "no-call": swap(CALL, "None"),
            "other-name": swap(CALL, "ui_config.write_data_file(folder, 'x.html', page, check)"),
            "keyword": swap(CALL, "ui_config.write_data_file(folder, DASH_PAGE_FILE, page, check=check)"),
            "no-check": swap(CALL, "ui_config.write_data_file(folder, DASH_PAGE_FILE, page, lambda: True)"),
            "other-data": swap(CALL, "ui_config.write_data_file(folder, DASH_PAGE_FILE, dest, check)"),
            "weak-check": swap(check, "check = lambda: True"),
            "check-without-target": swap(check, 'check = lambda: _gitignore_state(root) == "exacto"'),
            "check-not-a-lambda": swap(check, "check = None"),
            "os-in-the-writer": swap("    folder = os.path.join(root, HANDOFF_DIR)\n    dest = os.path.join(folder, DASH_PAGE_FILE)\n    if type(page)",
                                     "    folder = os.path.join(root, HANDOFF_DIR)\n    dest = os.path.join(folder, DASH_PAGE_FILE)\n    os.replace('a', 'b')\n    if type(page)"),
            "product-in-the-writer": swap("    dest = os.path.join(folder, DASH_PAGE_FILE)\n    if type(page)",
                                          "    dest = os.path.join(folder, DASH_PAGE_FILE)\n    sl_product.ETAG_ABSENT\n    if type(page)"),
            "no-gitignore-check": swap(guard, "    if not _dash_target_ok(dest):"),
            "no-page-type-check": swap("if type(page) is not bytes or not page.startswith(sl_dashpage.PAGE_PREFIX):", "if not page.startswith(sl_dashpage.PAGE_PREFIX):"),
            "no-page-prefix-check": swap("if type(page) is not bytes or not page.startswith(sl_dashpage.PAGE_PREFIX):", "if type(page) is not bytes:"),
            "other-caller": base + "\ndef _sneaky(root, page):\n    return _dash_write(root, page)\n",
            "other-args": base + "\ndef _sprint_dashboard(root, page, other):\n    return _dash_write(other, page)\n",
        }
        for name, body in mutants.items():
            with self.subTest(mutant=name):
                self.assertNotEqual(body, base)
                self.assertNotEqual(dash_write_problems(body), [], name)

    def test_only_the_two_closed_writers_call_the_helper(self):
        tree = ast.parse(tc.source_text())
        parents = {}
        for node in ast.walk(tree):
            for child in ast.iter_child_nodes(node):
                parents[id(child)] = node
        calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and tc._dotted(n.func) == "ui_config.write_data_file"]
        self.assertEqual(sorted(tc._enclosing_function(c, parents) for c in calls), ["_dash_write", "_release_notes_write"])

    def test_there_is_still_a_single_unlink_and_no_new_open_or_replace(self):
        import re
        base = tc.source_text()
        self.assertEqual(len(re.findall(r"\bos\.unlink\(", base)), 1)
        for pattern in (r"\bos\.open\b", r"\bos\.replace\b", r"\bos\.write\b", r"\bos\.rename\b"):
            self.assertIsNone(re.search(pattern, base), pattern)

    def test_the_page_module_is_imported_once_and_only_in_the_load_block(self):
        text = tc.source_text()
        self.assertEqual(text.count("import sl_dashpage"), 1)
        self.assertLess(text.index("import sl_dashpage"), text.index("MSG_PROJECT_HINT"))


# ---------------------------------------------------------------------------------------------------------------
# T2: la forma `sprint dashboard` de punta a punta (criterios 1, 4 y 5 de la tarjeta)
# ---------------------------------------------------------------------------------------------------------------

class Sections(html.parser.HTMLParser):
    """El texto y las filas de tabla (lista de celdas) de cada `<section id=...>` de la pagina (analizada con html.parser)."""

    def __init__(self):
        super().__init__()
        self.current = None
        self.text = {}
        self.rows = {}
        self.row = None
        self.cell = None

    def handle_starttag(self, tag, attrs):
        if tag == "section":
            self.current = dict(attrs).get("id")
            self.text.setdefault(self.current, [])
            self.rows.setdefault(self.current, [])
        elif tag == "tr" and self.current is not None:
            self.row = []
            self.rows[self.current].append(self.row)
        elif tag in ("td", "th") and self.row is not None:
            self.cell = []
            self.row.append(self.cell)

    def handle_endtag(self, tag):
        if tag == "section":
            self.current = None
            self.row = None
            self.cell = None
        elif tag in ("td", "th"):
            self.cell = None
        elif tag == "tr":
            self.row = None

    def handle_data(self, data):
        if self.current is not None:
            self.text[self.current].append(data)
        if self.cell is not None:
            self.cell.append(data)


def parsed(page):
    parser = Sections()
    parser.feed(page.decode("ascii"))
    parser.close()
    return parser


def sections(page):
    return dict((name, " ".join(parts)) for name, parts in parsed(page).text.items())


def keys_in(page, section):
    """Las claves de la primera celda de cada fila de tabla de una seccion (ej. `c01`)."""
    rows = parsed(page).rows[section]
    return [" ".join(row[0]).strip() for row in rows if row and " ".join(row[0]).strip().startswith("c")]


T1, T2, T3 = tsm.T1, tsm.T2, tsm.T3
TITLE_ONE = "zqxone"
TITLE_TWO = "zqxtwo"
MARK = "zqxmark"


class PBase(tsm.Base):
    """Un proyecto con repositorio vacio, un destino global y un HOME senuelo (como los de sprint) y la carpeta .synclayer a gusto."""

    def setUp(self):
        super().setUp()
        self.syn = os.path.join(self.proj, ".synclayer")
        self.dest = os.path.join(self.syn, "dashboard.html")

    def ready(self, ignore=b"*\n"):
        if ignore is not None:
            os.makedirs(self.syn, exist_ok=True)
            with open(os.path.join(self.syn, ".gitignore"), "wb") as handle:
                handle.write(ignore)

    def page(self):
        with open(self.dest, "rb") as handle:
            return handle.read()

    def listing(self):
        return sorted(os.listdir(self.syn)) if os.path.isdir(self.syn) else None

    def dashboard(self, now=T2, proj=None, module=sl_cli):
        return self.sin_process(module, ["dashboard"], proj, now)

    def titled(self):
        """c01 y c02 por hacer, con titulos propios y una marca en el texto de un problema (requisito inexistente en c02)."""
        self.opened()
        self.edit_card("c01", "a", "Login form", TITLE_ONE)
        self.edit_card("c02", "b", "Login form", TITLE_TWO + " " + MARK)

    def success_lines(self, now=T2):
        return ["Alcance: proyecto " + sl_cli.visible_escapes(self.proj), "Gitignore de .synclayer: exacto",
                "Escrito: .synclayer/dashboard.html", "Estado del producto: " + sl_cli.DASH_STATE_TEXTS["ok"],
                "Generado: %s %s UTC" % (now[:10], now[11:19]), "Nota: " + sl_cli.MSG_DASH_NOTE]


class Grammar(PBase):
    def test_dashboard_is_a_sprint_mode_and_the_launcher_accepts_it(self):
        self.assertIn("dashboard", sl_cli.SPRINT_MODES)
        launcher = tl.load_launcher()
        self.assertTrue(launcher.args_valid(["sprint", "dashboard"]))
        parsed = sl_cli.build_parser().parse_args(["--target", "C:\\x", "--cwd", "C:\\y", "sprint", "dashboard"])
        self.assertEqual((parsed.command, parsed.mode, parsed.first, parsed.second, parsed.confirm), ("sprint", "dashboard", None, None, None))

    def test_extra_words_or_a_confirmation_are_a_usage_error_before_anything_is_read(self):
        self.opened()
        self.ready()
        before = self.snapshot()
        for extra in (["x"], ["x", "y"], ["c01"], ["--confirm", "0" * 12], ["x", "--confirm", "0" * 12]):
            with self.subTest(extra=extra):
                code, out, err = self.scli("dashboard", *extra)
                self.assertEqual((code, out), (2, ""), err)
                self.assertFalse(os.path.exists(self.dest))
                self.assertEqual(self.snapshot(), before)

    def test_the_form_problem_is_none_only_for_the_bare_form(self):
        self.assertIsNone(sl_cli._sprint_form_problem("dashboard", None, None, None))
        for args in (("x", None, None), (None, "x", None), (None, None, "0" * 12), ("x", "y", None)):
            self.assertEqual(sl_cli._sprint_form_problem("dashboard", *args), "usage", args)
        # las demas formas no cambian
        self.assertIsNone(sl_cli._sprint_form_problem("next", None, None, None))
        self.assertEqual(sl_cli._sprint_form_problem("next", "x", None, None), "usage")


class OneOrder(PBase):
    """Criterio 1: tras cambiar el estado de una tarjeta, UNA orden muestra el estado nuevo."""

    def test_the_card_moves_from_to_do_to_doing_with_one_order(self):
        self.titled()
        self.ready()
        code, out, err = self.dashboard(T2)
        self.assertEqual((code, err), (0, ""), out)
        first = self.page()
        self.assertIn("c01", keys_in(first, "por-hacer"))
        self.assertNotIn("c01", keys_in(first, "en-curso"))
        self.assertIn(TITLE_ONE, sections(first)["por-hacer"])
        self.assertEqual(self.mv("c01", "doing", T2)[0], 0)
        code, out, err = self.dashboard(T3)          # UNA sola orden
        self.assertEqual((code, err), (0, ""), out)
        second = self.page()
        self.assertIn("c01", keys_in(second, "en-curso"))
        self.assertIn(TITLE_ONE, sections(second)["en-curso"])
        self.assertNotIn("c01", keys_in(second, "por-hacer"))        # ya no esta en la tabla de por hacer
        self.assertIn("c02", keys_in(second, "por-hacer"))           # la otra sigue por hacer
        self.assertEqual(self.listing(), [".gitignore", "dashboard.html"])

    def test_the_page_is_exactly_render_of_the_collected_data(self):
        self.titled()
        self.ready()
        self.assertEqual(self.dashboard(T2)[0], 0)
        expected = sl_dashpage.render(sl_cli._dash_collect(self.proj, now=T2))
        self.assertEqual(self.page(), expected)
        self.assertTrue(self.page().startswith(sl_dashpage.PAGE_PREFIX))

    def test_the_command_touches_nothing_but_the_page(self):
        self.titled()
        self.ready()
        docs = tc.tree_hash(self.area)
        before = self.snapshot()
        self.assertEqual(self.dashboard(T2)[0], 0)
        after = self.snapshot()
        self.assertEqual(tc.tree_hash(self.area), docs)
        changed = [(k, p) for k in before for p in set(before[k]) | set(after[k]) if before[k].get(p) != after[k].get(p)]
        self.assertEqual(changed, [("proj", os.path.join(".synclayer", "dashboard.html"))])


class Gitignore(PBase):
    """Criterio 4: con el .gitignore de .synclayer ausente o distinto no se escribe ninguna pagina y el mensaje es fijo."""

    CASES = (("no-folder", None), ("folder-without-file", "folder"), ("crlf", b"*\r\n"), ("no-lf", b"*"), ("twice", b"*\n*\n"),
             ("bom", b"\xef\xbb\xbf*\n"), ("empty", b""))

    def test_every_non_exact_state_refuses_and_leaves_the_project_as_it_was(self):
        self.titled()
        for label, ignore in self.CASES:
            with self.subTest(case=label):
                shutil.rmtree(self.syn, ignore_errors=True)
                existed = False
                if ignore == "folder":
                    os.makedirs(self.syn)
                    existed = True
                elif ignore is not None:
                    self.ready(ignore)
                    existed = True
                state = sl_cli._gitignore_state(self.proj)
                self.assertIn(state, sl_cli.GITIGNORE_STATES)
                self.assertNotEqual(state, "exacto")
                before = self.snapshot()
                code, out, err = self.dashboard(T2)
                self.assertEqual(code, 1)
                self.assertEqual(out.splitlines(), ["Alcance: proyecto " + sl_cli.visible_escapes(self.proj),
                                                    "Gitignore de .synclayer: " + state])
                self.assertEqual(err, sl_cli.MSG_DASH_GITIGNORE + "\n")
                self.assertEqual(self.snapshot(), before)
                self.assertEqual(os.path.exists(self.syn), existed)
                self.assertFalse(os.path.exists(self.dest))

    def test_the_states_are_the_ones_the_message_talks_about(self):
        self.titled()
        shutil.rmtree(self.syn, ignore_errors=True)
        self.assertEqual(sl_cli._gitignore_state(self.proj), "ausente")
        self.ready(b"*\r\n")
        self.assertEqual(sl_cli._gitignore_state(self.proj), "distinto")


class InvalidState(PBase):
    """Criterio 5: con product.json ausente o invalido no falla, escribe la pagina de estado y la consola lo dice."""

    def broken(self, kind):
        if kind == "absent-area":
            return
        os.makedirs(self.area, exist_ok=True)
        if kind == "absent-file":
            return
        if kind == "bad-json":
            data = b"{ " + MARK.encode("ascii")
        elif kind == "bad-schema":
            state = pr.state_dict()
            state["schema"] = 2
            data = json.dumps(state).encode("ascii")
        elif kind == "not-object":
            data = b"[1, 2]"
        else:
            data = None
        if data is not None:
            with open(self.state_path, "wb") as handle:
                handle.write(data)
            return
        # product.json es un enlace: la carpeta del area apunta a otra
        shutil.rmtree(self.area)
        real = os.path.join(self.tmp, "real-product")
        os.makedirs(real)
        self.make_link_dir(self.area, real)

    KINDS = (("absent-area", "absent"), ("absent-file", "absent"), ("bad-json", "invalid"), ("bad-schema", "invalid"),
             ("not-object", "invalid"), ("linked-area", "invalid"))

    def test_each_case_exits_0_writes_the_state_page_and_says_so(self):
        for kind, status in self.KINDS:
            with self.subTest(kind=kind):
                shutil.rmtree(self.syn, ignore_errors=True)
                shutil.rmtree(self.area, ignore_errors=True)
                self.ready()
                self.broken(kind)
                code, out, err = self.dashboard(T2)
                self.assertEqual((code, err), (0, ""), out)
                lines = out.splitlines()
                self.assertEqual(lines[:3], self.success_lines()[:3])
                state_line = [l for l in lines if l.startswith("Estado del producto: ")]
                self.assertEqual(len(state_line), 1)
                text = state_line[0][len("Estado del producto: "):]
                self.assertIn(text, sl_cli.DASH_STATE_TEXTS.values())
                self.assertNotEqual(text, sl_cli.DASH_STATE_TEXTS["ok"])
                self.assertEqual(text, sl_cli.DASH_STATE_TEXTS[status])
                self.assertEqual(sl_cli._dash_collect(self.proj, now=T2)["state_status"], status)
                parts = sections(self.page())
                self.assertEqual(sorted(parts), sorted(sl_dashpage.SECTION_IDS))
                data = sl_cli._dash_collect(self.proj, now=T2)
                self.assertFalse(data["valid"])
                self.assertIn(sl_dash.MESSAGES[data["state_status"]], parts["avisos"])
                for name in ("sprint", "en-curso", "hecho", "por-hacer", "planificado"):
                    self.assertIn(sl_dashpage.TEXTS["not_available"], parts[name], name)
                self.assertEqual(self.listing(), [".gitignore", "dashboard.html"])
                self.assertNotIn(MARK, self.page().decode("ascii"))

    def test_an_internal_failure_of_the_reader_still_writes_a_page_and_exits_0(self):
        self.titled()
        self.ready()
        with mock.patch.object(sl_cli, "_backlog_analyze", side_effect=RuntimeError(MARK)):
            code, out, err = self.dashboard(T2)
        self.assertEqual((code, err), (0, ""), out)
        self.assertEqual([l for l in out.splitlines() if l.startswith("Estado del producto: ")],
                         ["Estado del producto: " + sl_cli.DASH_STATE_TEXTS["internal"]])
        self.assertNotIn(MARK, out)
        self.assertNotIn(MARK, self.page().decode("ascii"))


class Console(PBase):
    """La consola muestra solo textos fijos y la hora UTC validada: nunca un titulo, una clave de tarjeta ni un problema."""

    def seeded(self):
        self.titled()
        self.edit_card("c02", "b", "FR-01", "FR-99")        # un problema de contenido (aparece en `Problema:` de otras formas)

    def test_the_success_lines_are_exactly_the_fixed_ones_in_order(self):
        self.seeded()
        self.ready()
        code, out, err = self.dashboard(T2)
        self.assertEqual((code, err), (0, ""), out)
        self.assertEqual(out.splitlines(), self.success_lines())

    def test_no_card_text_reaches_the_console_in_any_case(self):
        self.seeded()
        key = "c01"
        cases = {}
        self.ready()
        cases["success"] = self.dashboard(T2)
        shutil.rmtree(self.syn)
        cases["refused-gitignore"] = self.dashboard(T2)
        self.ready()
        cases["subfolder-cwd"] = self.dashboard(T2, proj=os.path.join(self.proj, "src", "deep"))
        shutil.rmtree(self.area)
        cases["absent-state"] = self.dashboard(T2)
        os.makedirs(self.area)
        with open(self.state_path, "wb") as handle:
            handle.write(b"{ " + MARK.encode("ascii"))
        cases["invalid-state"] = self.dashboard(T2)
        for name, (code, out, err) in cases.items():
            with self.subTest(case=name):
                joined = "\n".join([l for l in out.splitlines() if not l.startswith("Alcance:")] + [err])   # la ruta del proyecto (temporal) no cuenta
                for needle in (TITLE_ONE, TITLE_TWO, MARK, "Login", "FR-99", key, "c02", "login"):
                    self.assertNotIn(needle, joined, needle)

    def test_the_generated_time_is_printed_only_when_valid(self):
        self.seeded()
        self.ready()
        real = sl_cli._dash_collect

        def bad_clock(root, now=None):
            data = real(root, now)
            data = dict(data)
            data["generated"] = "mal " + MARK
            return data
        with mock.patch.object(sl_cli, "_dash_collect", bad_clock):
            code, out, err = self.dashboard(T2)
        self.assertEqual((code, err), (0, ""), out)
        self.assertFalse([l for l in out.splitlines() if l.startswith("Generado:")])
        self.assertNotIn(MARK, out)

    def test_an_unknown_state_status_prints_the_internal_text(self):
        self.seeded()
        self.ready()
        real = sl_cli._dash_collect

        def odd(root, now=None):
            data = dict(real(root, now))
            data["state_status"] = ["x", MARK]
            return data
        with mock.patch.object(sl_cli, "_dash_collect", odd), mock.patch.object(sl_dashpage, "render", return_value=PAGE):
            code, out, err = self.dashboard(T2)
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn("Estado del producto: " + sl_cli.DASH_STATE_TEXTS["internal"], out.splitlines())
        self.assertNotIn(MARK, out)


class Refusals(PBase):
    def test_a_cwd_that_is_not_the_root_refuses_without_writing_or_naming_the_path(self):
        self.titled()
        self.ready()
        before = self.snapshot()
        deep = os.path.join(self.proj, "src", "deep")
        code, out, err = self.dashboard(T2, proj=deep)
        self.assertEqual(code, 1)
        self.assertEqual(err, sl_cli.MSG_DASH_CWD + "\n")
        self.assertEqual(out.splitlines(), ["Alcance: proyecto " + sl_cli.visible_escapes(self.proj)])
        self.assertNotIn(deep, out + err)
        self.assertEqual(self.snapshot(), before)
        self.assertFalse(os.path.exists(self.dest))

    def test_a_foreign_destination_is_replaced_and_one_with_the_marker_too(self):
        self.titled()
        self.ready()
        marker = sl_dashpage.PAGE_PREFIX + b"viejo\n"
        for old in (b"mi archivo\n", b"", marker):
            with self.subTest(old=old[:12]):
                with open(self.dest, "wb") as handle:
                    handle.write(old)
                code, out, err = self.dashboard(T2)
                self.assertEqual((code, err), (0, ""), out)
                self.assertEqual(self.page(), sl_dashpage.render(sl_cli._dash_collect(self.proj, now=T2)))

    def test_a_folder_a_link_or_two_hard_links_as_destination_are_never_touched(self):
        self.titled()
        self.ready()
        os.makedirs(os.path.join(self.dest, "x"))
        before = self.snapshot()
        code, out, err = self.dashboard(T2)
        self.assertEqual((code, err), (1, sl_cli.MSG_DASH_TARGET + "\n"), out)
        self.assertEqual(self.snapshot(), before)
        shutil.rmtree(self.dest)
        real = os.path.join(self.tmp, "real-folder")
        self.make_link_dir(self.dest, real)
        before = self.snapshot()
        code, out, err = self.dashboard(T2)
        self.assertEqual((code, err), (1, sl_cli.MSG_DASH_TARGET + "\n"), out)
        self.assertEqual(self.snapshot(), before)
        os.rmdir(self.dest)
        with open(self.dest, "wb") as handle:
            handle.write(b"x\n")
        try:
            os.link(self.dest, os.path.join(self.tmp, "twin.html"))
        except (OSError, NotImplementedError, AttributeError) as exc:
            self.skipTest("no se pudo crear el enlace duro: %s" % exc)
        before = (self.page(), tc.tree_hash(self.tmp))
        code, out, err = self.dashboard(T2)
        self.assertEqual((code, err), (1, sl_cli.MSG_DASH_TARGET + "\n"), out)
        self.assertEqual((self.page(), tc.tree_hash(self.tmp)), before)

    def test_two_runs_leave_only_the_gitignore_and_the_page(self):
        self.titled()
        self.ready()
        self.assertEqual(self.dashboard(T2)[0], 0)
        self.assertEqual(self.dashboard(T3)[0], 0)
        self.assertEqual(self.listing(), [".gitignore", "dashboard.html"])
        self.assertEqual(self.page(), sl_dashpage.render(sl_cli._dash_collect(self.proj, now=T3)))

    def test_the_other_sprint_forms_print_what_they_printed_before(self):
        self.titled()
        code, out, err = self.scli()
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn("Sprint: s1 abierto", out.splitlines())
        self.assertFalse(os.path.exists(self.syn))


class Mutants(PBase):
    """La prueba de comportamiento falla contra cada mutante (el modulo real no da ningun problema)."""

    def scenario(self, module):
        problems = []
        # 1. proyecto valido: pagina igual a render(_dash_collect), exit 0
        self.titled()
        self.ready()
        code, out, err = self.dashboard(T2, module=module)
        if code != 0 or not os.path.exists(self.dest):
            problems.append("valid-failed")
        elif self.page() != sl_dashpage.render(sl_cli._dash_collect(self.proj, now=T2)):
            problems.append("page-is-not-the-collected-data")
        # 2. product.json ausente o ilegible: sale 0 (el despacho va antes de _backlog_load, que con un JSON roto da exit 1)
        shutil.rmtree(self.area)
        code, out, err = self.dashboard(T2, module=module)
        if code != 0:
            problems.append("absent-state-fails")
        os.makedirs(self.area)
        with open(self.state_path, "wb") as handle:
            handle.write(b"{ roto")
        code, out, err = self.dashboard(T2, module=module)
        if code != 0:
            problems.append("invalid-state-fails")
        # 3. --cwd en una subcarpeta: no escribe
        os.remove(self.dest)
        code, out, err = self.dashboard(T2, proj=os.path.join(self.proj, "src", "deep"), module=module)
        if code != 1 or os.path.exists(self.dest):
            problems.append("subfolder-cwd-writes")
        # 4. .gitignore no exacto: exit 1, sin pagina y SIN leer el producto
        self.ready(b"*\r\n")
        with mock.patch.object(module, "_dash_collect", wraps=module._dash_collect) as spy:
            code, out, err = self.dashboard(T2, module=module)
        if code != 1 or os.path.exists(self.dest):
            problems.append("gitignore-not-checked")
        if spy.call_count:
            problems.append("product-read-before-the-gitignore-check")
        return problems

    def test_the_real_module_has_no_problem_and_each_mutant_has_one(self):
        self.assertEqual(self.scenario(sl_cli), [])
        mutants = {
            "dispatch-after-backlog-load": (
                '    if args.mode == "dashboard":   # ANTES de _backlog_load: con product.json ausente o invalido sale 0 (NFR-09), no 1\n'
                '        if not _cwd_is_root(args.cwd, root):\n            _say(MSG_DASH_CWD, sys.stderr)\n            return 1\n'
                '        return _sprint_dashboard(root)\n    info = _backlog_load(root)\n    if info is None:\n        return 1\n',
                '    info = _backlog_load(root)\n    if info is None:\n        return 1\n    if args.mode == "dashboard":\n'
                '        if not _cwd_is_root(args.cwd, root):\n            _say(MSG_DASH_CWD, sys.stderr)\n            return 1\n'
                '        return _sprint_dashboard(root)\n'),
            "no-cwd-is-root": (
                '        if not _cwd_is_root(args.cwd, root):\n            _say(MSG_DASH_CWD, sys.stderr)\n            return 1\n        return _sprint_dashboard(root)\n',
                '        return _sprint_dashboard(root)\n'),
            "no-gitignore-check-before-reading": (
                '    if ignore != "exacto":\n        _say(MSG_DASH_GITIGNORE, sys.stderr)\n        return 1\n    data = _dash_collect(root)\n',
                '    data = _dash_collect(root)\n'),
            "raw-loader-instead-of-collect": ("    data = _dash_collect(root)\n    page = sl_dashpage.render(data)\n",
                                              "    data = _dash_load(root)\n    page = sl_dashpage.render(data)\n"),
        }
        reasons = {"dispatch-after-backlog-load": "invalid-state-fails", "no-cwd-is-root": "subfolder-cwd-writes",
                   "no-gitignore-check-before-reading": "product-read-before-the-gitignore-check",
                   "raw-loader-instead-of-collect": "page-is-not-the-collected-data"}
        self.assertEqual(sorted(reasons), sorted(mutants))
        for name, (old, new) in mutants.items():
            with self.subTest(mutant=name):
                variant = tc.load_variant(old, new)
                found = self.fresh_scenario(variant)
                self.assertIn(reasons[name], found, name)   # falla por SU motivo, no por otro

    def fresh_scenario(self, module):
        """Cada mutante parte de un proyecto nuevo (el escenario modifica el disco)."""
        shutil.rmtree(self.proj, ignore_errors=True)
        for path in (os.path.join(self.proj, ".git"), os.path.join(self.proj, "src", "deep")):
            os.makedirs(path)
        return self.scenario(module)


# ---------------------------------------------------------------------------------------------------------------
# Criterio 2 (T3): el hook de eventos del interprete (patron de AUDIT_WRAPPER de tests/test_sl_cli.py, con red y proceso)
# ---------------------------------------------------------------------------------------------------------------

DASH_AUDIT = r"""
import json, os, runpy, sys
script = sys.argv[1]
events = []
live = [True]
WATCH_PREFIXES = ("socket.", "http.client.", "urllib.", "subprocess.", "_winapi.", "os.system", "os.exec", "os.spawn",
                  "os.posix_spawn", "os.startfile", "ctypes.", "shutil.")
WATCH = {"os.rename", "os.remove", "os.rmdir", "os.mkdir", "os.chmod", "os.chown", "os.truncate", "os.link", "os.symlink",
         "os.utime"}
MASK = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_APPEND | os.O_TRUNC


def hook(event, args):
    if not live[0]:
        return
    if event == "open":
        flags = args[2]
        if isinstance(flags, int) and flags & MASK:
            events.append([event, str(args[0]), ""])
    elif event.startswith(WATCH_PREFIXES) or event in WATCH:
        events.append([event] + [str(a) for a in args[:2]])


sys.addaudithook(hook)
sys.argv = [script] + sys.argv[2:]
code = 0
try:
    runpy.run_path(script, run_name="__main__")
except SystemExit as exc:
    code = exc.code
live[0] = False
sys.stderr.write("AUDIT:" + json.dumps({"events": events, "trello": "sl_trello" in sys.modules}) + "\n")
sys.stderr.flush()
sys.exit(code)
"""

TMP_RE = re.compile(r"^\.dashboard\.html\.[0-9a-f]{16}\.tmp$")
FORBIDDEN = ("socket.", "http.client.", "urllib.", "subprocess.", "_winapi.", "os.system", "os.exec", "os.spawn", "os.posix_spawn",
             "os.startfile")


def in_folder(path, folder):
    return os.path.normcase(os.path.realpath(os.path.dirname(path))) == os.path.normcase(os.path.realpath(folder))


def audit_problems(events, trello, syn, expect_write):
    """Problemas de una corrida (lista vacia = correcta). Con escritura, los UNICOS eventos son el `open` del temporal
    `.dashboard.html.<16 hex>.tmp` y su `os.rename` a `dashboard.html`, los dos en `.synclayer`; sin escritura, ninguno. Nunca red ni
    proceso, y `sl_trello` no se carga."""
    problems = []
    if trello:
        problems.append("sl_trello-loaded")
    names = [e[0] for e in events]
    problems.extend("forbidden-event:" + n for n in names if n.startswith(FORBIDDEN))
    if names != (["open", "os.rename"] if expect_write else []):
        problems.append("events:%r" % (names,))
    for event in events:
        if event[0] == "open" and not (in_folder(event[1], syn) and TMP_RE.match(os.path.basename(event[1]))):
            problems.append("open-outside:" + os.path.basename(event[1]))
        if event[0] == "os.rename":
            if not (in_folder(event[1], syn) and TMP_RE.match(os.path.basename(event[1]))):
                problems.append("rename-source:" + os.path.basename(event[1]))
            if not (in_folder(event[2], syn) and os.path.basename(event[2]) == "dashboard.html"):
                problems.append("rename-target:" + os.path.basename(event[2]))
    return problems


class Audited(PBase):
    def run_audited(self, argv):
        wrapper = os.path.join(self.tmp, "dash_audit.py")
        tc.write(wrapper, DASH_AUDIT)
        env = dict(os.environ)
        env["HOME"] = self.home
        env["USERPROFILE"] = self.home
        proc = subprocess.run([sys.executable, "-I", "-B", wrapper] + list(argv), cwd=self.work, env=env, stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120)
        lines = proc.stderr.decode("utf-8").splitlines()
        marks = [l for l in lines if l.startswith(tc.AUDIT_MARK)]
        self.assertEqual(len(marks), 1, lines)
        data = json.loads(marks[0][len(tc.AUDIT_MARK):])
        return proc.returncode, proc.stdout.decode("utf-8"), data["events"], data["trello"]

    def dash(self, proj=None, script=None):
        return self.run_audited([script or tc.SCRIPT, "--target", self.target, "--cwd", proj or self.proj, "sprint", "dashboard"])

    def test_success_only_writes_the_temporary_and_replaces_it_inside_synclayer(self):
        self.titled()
        self.ready()
        code, out, events, trello = self.dash()
        self.assertEqual(code, 0, out)
        self.assertEqual(audit_problems(events, trello, self.syn, True), [], events)
        self.assertEqual(self.listing(), [".gitignore", "dashboard.html"])

    def test_a_foreign_destination_is_replaced_with_the_same_two_events(self):
        self.titled()
        self.ready()
        with open(self.dest, "wb") as handle:
            handle.write(b"mi archivo\n")
        code, out, events, trello = self.dash()
        self.assertEqual(code, 0, out)
        self.assertEqual(audit_problems(events, trello, self.syn, True), [], events)
        self.assertTrue(self.page().startswith(sl_dashpage.PAGE_PREFIX))

    def test_an_invalid_state_gives_the_same_two_events(self):
        self.titled()
        self.ready()
        with open(self.state_path, "wb") as handle:
            handle.write(b"{ roto")
        code, out, events, trello = self.dash()
        self.assertEqual(code, 0, out)
        self.assertEqual(audit_problems(events, trello, self.syn, True), [], events)

    def test_the_refusals_produce_no_write_event_at_all(self):
        self.titled()
        # .gitignore no exacto (ausente con la carpeta, y distinto)
        for label, ignore in (("no-folder", None), ("crlf", b"*\r\n")):
            with self.subTest(case=label):
                shutil.rmtree(self.syn, ignore_errors=True)
                self.ready(ignore)
                code, out, events, trello = self.dash()
                self.assertEqual(code, 1, out)
                self.assertEqual(audit_problems(events, trello, self.syn, False), [], events)
                self.assertFalse(os.path.exists(self.dest))
        # --cwd distinto de la raiz
        shutil.rmtree(self.syn, ignore_errors=True)
        self.ready()
        code, out, events, trello = self.dash(proj=os.path.join(self.proj, "src", "deep"))
        self.assertEqual(code, 1, out)
        self.assertEqual(audit_problems(events, trello, self.syn, False), [], events)
        # destino que es una carpeta: no se toca
        os.makedirs(os.path.join(self.dest, "x"))
        code, out, events, trello = self.dash()
        self.assertEqual(code, 1, out)
        self.assertEqual(audit_problems(events, trello, self.syn, False), [], events)

    def test_the_hook_sees_a_socket_a_process_and_a_stray_write(self):
        """Controles positivos: sin ellos, `sin eventos` no probaria nada."""
        listener = socket.socket()
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        listener.close()   # puerto cerrado: la conexion falla, el evento `socket.connect` sale igual
        stray = os.path.join(self.tmp, "stray.txt")
        probe = os.path.join(self.tmp, "probe_dash.py")
        tc.write(probe, "import socket, subprocess, sys\ntry:\n    socket.create_connection(('127.0.0.1', %d), timeout=1)\nexcept OSError:\n"
                        "    pass\nsubprocess.run([sys.executable, '-c', '0'])\nopen(%r, 'w').close()\n" % (port, stray))
        code, out, events, trello = self.run_audited([probe])
        names = [e[0] for e in events]
        self.assertIn("socket.connect", names)
        self.assertIn("subprocess.Popen", names)
        self.assertIn("open", names)
        found = audit_problems(events, trello, self.syn, True)
        self.assertTrue(any(p.startswith("forbidden-event:socket.") for p in found), found)
        self.assertTrue(any(p.startswith("forbidden-event:subprocess.") for p in found), found)
        self.assertTrue(any(p.startswith("open-outside:") for p in found), found)

    def mutated_script(self, label, new_code):
        """Copia de tools con `new_code` insertado en `_sprint_dashboard` justo antes de la nota final."""
        old = '    _say("Nota: " + MSG_DASH_NOTE)\n    return 0\n'
        text = tc.source_text()
        self.assertEqual(text.count(old), 1)
        repo = os.path.join(self.tmp, "mut-" + label)
        shutil.copytree(TOOLS, os.path.join(repo, "tools"), ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copy(os.path.join(ROOT, "install-manifest.json"), repo)
        script = os.path.join(repo, "tools", "sl_cli.py")
        tc.write(script, text.replace(old, new_code + old))
        return script

    def test_a_mutant_that_opens_a_socket_starts_a_process_writes_elsewhere_or_loads_trello_is_seen(self):
        mutants = {
            "socket": ('    import socket\n    try:\n        socket.create_connection(("127.0.0.1", 9), timeout=1)\n    except OSError:\n'
                       '        pass\n', "forbidden-event:socket."),
            "process": ('    import subprocess\n    subprocess.run([sys.executable, "-c", "0"])\n', "forbidden-event:subprocess."),
            "stray-write": ('    with open(os.path.join(root, "stray.txt"), "w") as _h:\n        _h.write("x")\n', "open-outside:stray.txt"),
            "trello": ('    import sl_trello\n', "sl_trello-loaded"),
        }
        for label, (code_text, reason) in mutants.items():
            with self.subTest(mutant=label):
                self.titled()
                shutil.rmtree(self.syn, ignore_errors=True)
                self.ready()
                code, out, events, trello = self.dash(script=self.mutated_script(label, code_text))
                self.assertEqual(code, 0, out)
                found = audit_problems(events, trello, self.syn, True)
                self.assertTrue(any(p.startswith(reason) for p in found), (label, found))
        # el control del control: la copia sin mutar da una corrida correcta
        shutil.rmtree(self.syn, ignore_errors=True)
        self.ready()
        code, out, events, trello = self.dash(script=self.mutated_script("none", ""))
        self.assertEqual((code, audit_problems(events, trello, self.syn, True)), (0, []), out)


if __name__ == "__main__":
    unittest.main()
