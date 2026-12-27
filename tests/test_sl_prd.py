"""Pruebas de `sl_cli prd` (Fase 13A, T3; solo biblioteca estandar).

Caso A8 del plan docs/plans/2026-12-10-fase13-prd-y-flujo-del-producto.md (3.9 y 3.15): `prd` solo lee y dice el estado del PRD
(sin PRD, Draft o Approved, con el hash de su contenido); `prd approve` va en dos pasos con huella (dominio `prd` de _digest): sin
--confirm no toca nada, con la huella vigente escribe docs/product/product.json por la UNICA funcion de escritura del area
(sl_product.write_area_file) y una huella vieja o de otro dominio sale con 1 sin escribir; editar el PRD despues de aprobar lo
desaprueba. Tambien el alta de `prd` en el lanzador y los verificadores estaticos (con mutantes ejecutados) de la escritura.
Cada prueba usa carpetas temporales con HOME y USERPROFILE temporales y nunca toca ~/.claude ni este repositorio como proyecto.
El archivo es ASCII y no lleva ningun nombre de agente como literal (esta en PARAMETRIZED de tests/test_rename.py).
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
sys.path.insert(0, HERE)
sys.path.insert(0, TOOLS)

import product_ref as pr  # noqa: E402
import sl_cli  # noqa: E402
import sl_product as sp  # noqa: E402
import test_sl_cli as tc  # noqa: E402
import test_sl_launcher as tl  # noqa: E402

SCRIPT = tc.SCRIPT
SECRET = "SECRETVALUE"
TOKEN_RE = re.compile(r"Huella del plan de producto: ([0-9a-f]{12})\.")
STAMP_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z\Z")
NOW = "2026-12-11T10:00:00Z"
ZERO = "0" * 12


def canon_sha(text):
    return hashlib.sha256(text.replace("\r\n", "\n").encode("utf-8")).hexdigest()


APPROVED_LINE = "Estado del PRD: Approved (segun product.json del repositorio; no prueba quien lo aprobo)"


class Base(unittest.TestCase):
    """Un destino global, una carpeta personal y un proyecto con repositorio vacio, todo bajo un temporal."""

    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="sl-prd-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.target = os.path.join(self.tmp, "dest")
        self.home = os.path.join(self.tmp, "home")
        self.work = os.path.join(self.tmp, "work")
        self.proj = os.path.join(self.tmp, "proj")
        for path in (self.target, self.home, self.work, os.path.join(self.proj, ".git"), os.path.join(self.proj, "src", "deep")):
            os.makedirs(path)
        self.area = os.path.join(self.proj, "docs", "product")
        self.prd_path = os.path.join(self.area, "PRD.md")
        self.state_path = os.path.join(self.area, "product.json")

    # -- ayudantes de contenido --
    def put_prd(self, text=None, crlf=False):
        text = pr.prd_text() if text is None else text
        os.makedirs(self.area, exist_ok=True)
        data = text.replace("\n", "\r\n") if crlf else text
        with open(self.prd_path, "wb") as f:
            f.write(data.encode("utf-8"))
        return text

    def put_state(self, state=None):
        os.makedirs(self.area, exist_ok=True)
        text = sp.serialize_state(pr.state_dict() if state is None else state)
        with open(self.state_path, "wb") as f:
            f.write(text.encode("ascii"))
        return text

    def approved(self, prd_text=None, when="2026-12-10T15:00:00Z"):
        """Escribe el PRD y un product.json con ese PRD aprobado (con la tarjeta c07 del estado de referencia)."""
        text = self.put_prd(prd_text)
        state = pr.state_dict()
        state["prd"] = {"sha256": canon_sha(text), "approved": when}
        self.put_state(state)
        return text

    def read_state(self):
        with open(self.state_path, "rb") as f:
            return sp.parse_state(f.read().decode("ascii"))

    def file_bytes(self, path):
        with open(path, "rb") as f:
            return f.read()

    # -- ejecucion --
    def cli(self, *args, cwd="proj"):
        full = ["--target", self.target]
        value = self.proj if cwd == "proj" else cwd
        if value is not None:
            full += ["--cwd", value]
        return tc.run(full + ["prd"] + list(args), cwd=self.work, home=self.home)

    def token(self):
        code, out, err = self.cli("approve")
        self.assertEqual((code, err), (0, ""), out)
        found = TOKEN_RE.findall(out)
        self.assertEqual(len(found), 1, out)
        return found[0]

    def snapshot(self):
        return {name: tc.tree_hash(getattr(self, name)) for name in ("target", "home", "work", "proj")}

    def make_link_dir(self, link, real):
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

    def audit(self, args):
        wrapper = os.path.join(self.tmp, "audit_wrapper.py")
        tc.write(wrapper, tc.AUDIT_WRAPPER)
        env = dict(os.environ)
        env["HOME"] = self.home
        env["USERPROFILE"] = self.home
        full = ["--target", self.target, "--cwd", self.proj, "prd"] + list(args)
        proc = subprocess.run([sys.executable, "-I", "-B", wrapper, SCRIPT] + full, cwd=self.work, env=env,
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120)
        lines = proc.stderr.decode("utf-8").splitlines()
        marks = [l for l in lines if l.startswith(tc.AUDIT_MARK)]
        self.assertEqual(len(marks), 1, lines)
        return proc.returncode, proc.stdout.decode("utf-8"), json.loads(marks[0][len(tc.AUDIT_MARK):])

    def norm(self, path):
        return os.path.normcase(os.path.abspath(path))


# ---------------------------------------------------------------------------------------------------------------
# funciones puras de sl_product (T3)
# ---------------------------------------------------------------------------------------------------------------

class PureHelpers(unittest.TestCase):
    def test_the_initial_state_is_valid_and_serializes(self):
        state = sp.initial_state()
        self.assertEqual(sp.validate_state(state), [])
        self.assertEqual(sp.parse_state(sp.serialize_state(state)), state)
        self.assertIsNone(state["prd"])
        self.assertEqual((state["version"], state["cards"], state["sprints"], state["releases"]), ("0.0.0", {}, [], []))
        self.assertIsNot(sp.initial_state(), sp.initial_state())

    def test_prd_status(self):
        sha = "a" * 64
        self.assertEqual(sp.prd_status(None, sha), "draft")
        self.assertEqual(sp.prd_status(sp.initial_state(), sha), "draft")
        state = pr.state_dict()
        state["prd"] = {"sha256": sha, "approved": NOW}
        self.assertEqual(sp.prd_status(state, sha), "approved")
        self.assertEqual(sp.prd_status(state, "b" * 64), "changed")
        for bad in ("", "A" * 64, "a" * 63, None, 5):
            with self.assertRaises(sp.ProductError) as ctx:
                sp.prd_status(state, bad)
            self.assertEqual(ctx.exception.reason, "bad_value")
        with self.assertRaises(sp.ProductError) as ctx:
            sp.prd_status({"x": 1}, sha)
        self.assertEqual(ctx.exception.reason, "invalid_state")

    def test_approve_prd_sets_only_the_prd_and_does_not_mutate(self):
        state = pr.state_dict()
        state["prd"] = None
        before = pr.clone(state)
        new = sp.approve_prd(state, "c" * 64, NOW)
        self.assertEqual(state, before)
        self.assertEqual(new["prd"], {"sha256": "c" * 64, "approved": NOW})
        rest = {k: v for k, v in new.items() if k != "prd"}
        self.assertEqual(rest, {k: v for k, v in before.items() if k != "prd"})
        again = sp.approve_prd(new, "d" * 64, "2026-12-12T10:00:00Z")
        self.assertEqual(again["prd"]["sha256"], "d" * 64)
        self.assertEqual(sp.validate_state(again), [])

    def test_approve_prd_rejects_bad_input_with_fixed_reasons(self):
        state = sp.initial_state()
        for sha in ("", "A" * 64, "a" * 65, None, 5, b"a" * 64):
            with self.subTest(sha=sha):
                with self.assertRaises(sp.ProductError) as ctx:
                    sp.approve_prd(state, sha, NOW)
                self.assertEqual(ctx.exception.reason, "bad_value")
        for now in ("", "2026-12-11", "2026-13-11T10:00:00Z", "2026-12-11T10:00:00", None, 7):
            with self.subTest(now=now):
                with self.assertRaises(sp.ProductError) as ctx:
                    sp.approve_prd(state, "a" * 64, now)
                self.assertEqual(ctx.exception.reason, "bad_timestamp")
        with self.assertRaises(sp.ProductError) as ctx:
            sp.approve_prd({"schema": 1}, "a" * 64, NOW)
        self.assertEqual(ctx.exception.reason, "invalid_state")

    def test_the_new_helpers_are_in_the_pure_core(self):
        # el verificador del nucleo puro de test_sl_product (sin E/S) las cubre: no estan en IO_FUNCTIONS
        import test_sl_product as tsp
        for name in ("initial_state", "prd_status", "approve_prd"):
            self.assertNotIn(name, tsp.IO_FUNCTIONS)
        with open(os.path.join(TOOLS, "sl_product.py"), "rb") as f:
            self.assertEqual(tsp.io_problems(f.read().decode("ascii").replace("\r\n", "\n")), [])


# ---------------------------------------------------------------------------------------------------------------
# `prd` sin argumento: solo lee
# ---------------------------------------------------------------------------------------------------------------

class A8Status(Base):
    def lines(self, out):
        return out.splitlines()

    def test_without_a_prd_the_state_is_none_and_the_exit_is_zero(self):
        code, out, err = self.cli()
        self.assertEqual((code, err), (0, ""), out)
        lines = self.lines(out)
        self.assertEqual(lines[0], "Alcance: proyecto " + sl_cli.visible_escapes(self.proj))
        self.assertIn("Estado del PRD: sin PRD", lines)
        self.assertEqual([l for l in lines if l.startswith("Huella del plan de producto")], [])

    def test_a_valid_prd_without_product_json_is_draft_with_its_hash(self):
        text = self.put_prd()
        code, out, err = self.cli()
        self.assertEqual((code, err), (0, ""), out)
        lines = self.lines(out)
        self.assertIn("Estado del PRD: Draft", lines)
        self.assertIn("Contenido del PRD (sha256, 12 hex): " + canon_sha(text)[:12], lines)
        self.assertIn("Requisitos: FR=1 NFR=1 AC=1", lines)
        self.assertEqual([l for l in lines if l.startswith("Huella del plan de producto")], [])
        self.assertFalse(os.path.exists(self.state_path))

    def test_a_state_without_an_approved_prd_is_draft(self):
        self.put_prd()
        state = pr.state_dict()
        state["prd"] = None
        self.put_state(state)
        code, out, err = self.cli()
        self.assertEqual((code, err), (0, ""))
        self.assertIn("Estado del PRD: Draft", self.lines(out))

    def test_the_approved_prd_is_approved_with_its_instant(self):
        text = self.approved()
        code, out, err = self.cli()
        self.assertEqual((code, err), (0, ""), out)
        lines = self.lines(out)
        self.assertIn(APPROVED_LINE, lines)
        self.assertIn("Aprobado: 2026-12-10T15:00:00Z", lines)
        self.assertIn("Contenido del PRD (sha256, 12 hex): " + canon_sha(text)[:12], lines)

    def test_editing_the_prd_after_the_approval_makes_it_draft_again(self):
        self.approved()
        self.put_prd(pr.prd_text(fr=("FR-01", "FR-02")))
        code, out, err = self.cli()
        self.assertEqual((code, err), (0, ""), out)
        lines = self.lines(out)
        self.assertIn("Estado del PRD: Draft", lines)
        self.assertNotIn(APPROVED_LINE, lines)
        self.assertIn("Aviso: el PRD cambio despues de aprobarse: hace falta aprobarlo otra vez", lines)
        self.assertIn("Requisitos: FR=2 NFR=1 AC=1", lines)

    def test_crlf_and_lf_give_the_same_hash_and_the_same_status(self):
        text = self.approved()
        self.put_prd(text, crlf=True)
        code, out, err = self.cli()
        self.assertEqual((code, err), (0, ""))
        self.assertIn(APPROVED_LINE, self.lines(out))

    def test_prd_status_returns_a_value_of_prd_statuses_in_the_three_states(self):
        sha = canon_sha(pr.prd_text())
        other = canon_sha(pr.prd_text(fr=("FR-01", "FR-02")))
        state = sp.approve_prd(sp.initial_state(), sha, "2026-12-10T15:00:00Z")
        got = [sp.prd_status(None, sha), sp.prd_status(state, sha), sp.prd_status(state, other)]
        self.assertEqual(got, ["draft", "approved", "changed"])
        for value in got:
            self.assertIn(value, sp.PRD_STATUSES)
        self.assertEqual(sorted(got), sorted(sp.PRD_STATUSES))

    def test_nothing_of_the_body_or_the_title_is_printed_and_nothing_changes(self):
        body = pr.prd_text(name="Titulo " + SECRET).replace("## 1. Goal\n", "## 1. Goal\nObjetivo " + SECRET + "\n")
        self.approved(body)
        before = self.snapshot()
        for form in ([], ["--show-paths"]):
            code, out, err = self.cli(*form)
            self.assertEqual((code, err), (0, ""), out)
            self.assertNotIn(SECRET, out + err)
        self.assertEqual(self.snapshot(), before)

    def test_the_read_only_form_has_no_write_process_or_native_events(self):
        self.approved()
        code, out, events = self.audit([])
        self.assertEqual((code, events), (0, []), out)

    def test_an_invalid_prd_is_exit_one_with_a_fixed_message_and_no_echo(self):
        bad = pr.prd_text().replace("## 5. Scope\n", "## 5. Scope\nlinea " + SECRET + chr(0x202E) + "\n")
        self.put_prd(bad)
        before = self.snapshot()
        code, out, err = self.cli()
        self.assertEqual(code, 1)
        self.assertNotIn(SECRET, out + err)
        self.assertIn("PRD.md: " + sp.MESSAGES["hidden_char"], err)
        self.assertEqual(self.snapshot(), before)

    def test_a_prd_with_a_missing_heading_is_invalid(self):
        self.put_prd(pr.prd_text().replace("## 6. Out of scope\n", ""))
        code, out, err = self.cli()
        self.assertEqual(code, 1)
        self.assertIn(sp.MESSAGES["prd_headings"], err)

    def test_an_invalid_product_json_is_exit_one_and_is_never_replaced(self):
        self.put_prd()
        os.makedirs(self.area, exist_ok=True)
        junk = ('{"schema": 1, "extra": "' + SECRET + '"}\n').encode("ascii")
        with open(self.state_path, "wb") as f:
            f.write(junk)
        for form in ([], ["approve"]):
            code, out, err = self.cli(*form)
            self.assertEqual(code, 1, form)
            self.assertNotIn(SECRET, out + err)
            self.assertIn("product.json: " + sp.MESSAGES["invalid_state"], err)
        self.assertEqual(self.file_bytes(self.state_path), junk)

    def test_an_oversized_prd_is_refused(self):
        self.put_prd(pr.prd_text().replace("## 5. Scope\n", "## 5. Scope\n" + "x" * (sp.PRD_MAX_BYTES + 10) + "\n"))
        code, out, err = self.cli()
        self.assertEqual(code, 1)
        self.assertIn(sp.MESSAGES["too_big"], err)

    def test_the_project_comes_from_cwd_and_climbs_to_the_repository_root(self):
        text = self.put_prd()
        code, out, err = self.cli(cwd=os.path.join(self.proj, "src", "deep"))
        self.assertEqual((code, err), (0, ""), out)
        self.assertEqual(out.splitlines()[0], "Alcance: proyecto " + sl_cli.visible_escapes(self.proj))
        self.assertIn(canon_sha(text)[:12], out)

    def test_cwd_failures_are_closed_without_reading(self):
        self.put_prd()
        for cwd in (None, os.path.join(self.tmp, "no-existe"), "relativo", self.home):
            with self.subTest(cwd=os.path.basename(str(cwd))):
                code, out, err = self.cli(cwd=cwd)
                self.assertEqual((code, out), (1, ""), err)
                self.assertNotIn("Alcance", out)
                self.assertIn(err.strip(), set(sl_cli.PROJECT_MESSAGES.values()))

    def test_a_linked_product_folder_is_refused(self):
        real = os.path.join(self.tmp, "real-product")
        os.makedirs(real)
        with open(os.path.join(real, "PRD.md"), "wb") as f:
            f.write(pr.prd_text().encode("utf-8"))
        os.makedirs(os.path.join(self.proj, "docs"))
        self.make_link_dir(self.area, real)
        for form in ([], ["approve"]):
            code, out, err = self.cli(*form)
            self.assertEqual(code, 1, form)
            self.assertIn(sp.MESSAGES["io_link"], err)
        self.assertFalse(os.path.exists(os.path.join(real, "product.json")))

    def test_a_prd_with_two_hard_links_is_refused(self):
        self.put_prd()
        try:
            os.link(self.prd_path, os.path.join(self.tmp, "other-name.md"))
        except (OSError, NotImplementedError, AttributeError):
            self.skipTest("no se pudo crear un enlace duro")
        code, out, err = self.cli()
        self.assertEqual(code, 1)
        self.assertIn(sp.MESSAGES["io_hardlink"], err)


# ---------------------------------------------------------------------------------------------------------------
# `prd approve`: dos pasos con huella
# ---------------------------------------------------------------------------------------------------------------

class A8ApprovePreview(Base):
    def test_the_preview_shows_the_plan_and_the_token_and_writes_nothing(self):
        text = self.put_prd()
        before = self.snapshot()
        code, out, err = self.cli("approve")
        self.assertEqual((code, err), (0, ""), out)
        lines = out.splitlines()
        self.assertEqual(lines[0], "Alcance: proyecto " + sl_cli.visible_escapes(self.proj))
        self.assertIn("Estado del PRD: Draft", lines)
        self.assertIn("Contenido del PRD (sha256, 12 hex): " + canon_sha(text)[:12], lines)
        self.assertEqual(len(TOKEN_RE.findall(out)), 1, out)
        self.assertIn("Se guardaria la aprobacion en: docs/product/product.json (se creara)", lines)
        self.assertIn("/sl-prd approve", out)
        self.assertEqual(self.snapshot(), before)
        self.assertFalse(os.path.exists(self.state_path))

    def test_the_preview_of_an_existing_state_says_it_is_updated(self):
        self.put_prd()
        self.put_state()
        code, out, err = self.cli("approve")
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn("Se guardaria la aprobacion en: docs/product/product.json (se actualizara)", out.splitlines())

    def test_the_preview_has_no_events_at_all(self):
        self.put_prd()
        code, out, events = self.audit(["approve"])
        self.assertEqual((code, events), (0, []), out)

    def test_the_token_does_not_depend_on_the_time_and_changes_with_the_content(self):
        self.put_prd()
        first = self.token()
        self.assertEqual(self.token(), first)
        self.put_prd(pr.prd_text(fr=("FR-01", "FR-02")))
        self.assertNotEqual(self.token(), first)

    def test_the_token_depends_on_the_project_folder_and_on_product_json(self):
        self.put_prd()
        first = self.token()
        self.put_state()
        self.assertNotEqual(self.token(), first)
        other = os.path.join(self.tmp, "proj2")
        os.makedirs(os.path.join(other, ".git"))
        os.makedirs(os.path.join(other, "docs", "product"))
        with open(os.path.join(other, "docs", "product", "PRD.md"), "wb") as f:
            f.write(pr.prd_text().encode("utf-8"))
        code, out, err = tc.run(["--target", self.target, "--cwd", other, "prd", "approve"], cwd=self.work, home=self.home)
        self.assertEqual(code, 0, err)
        self.assertNotEqual(TOKEN_RE.findall(out)[0], first)

    def test_without_a_prd_there_is_nothing_to_approve(self):
        before = self.snapshot()
        code, out, err = self.cli("approve")
        self.assertEqual(code, 1)
        self.assertIn("no hay docs/product/PRD.md: no hay nada que aprobar", err)
        self.assertEqual([l for l in out.splitlines() if "Huella" in l], [])
        self.assertEqual(self.snapshot(), before)
        code, out, err = self.cli("approve", "--confirm", ZERO)
        self.assertEqual(code, 1)
        self.assertEqual(self.snapshot(), before)

    def test_an_already_approved_prd_has_no_token_and_exits_zero(self):
        self.approved()
        before = self.snapshot()
        code, out, err = self.cli("approve")
        self.assertEqual((code, err), (0, ""), out)
        notice = [l for l in out.splitlines() if l.startswith("Sin cambios")]
        self.assertEqual(len(notice), 1, out)
        self.assertIn("ya esta aprobado", notice[0])
        self.assertIn("compara", notice[0])
        self.assertNotIn("este contenido", out)
        self.assertRegex(notice[0], r"\b[0-9a-f]{12}\b")
        self.assertEqual(TOKEN_RE.findall(out), [])
        code, out, err = self.cli("approve", "--confirm", ZERO)
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn("Sin cambios", out)
        self.assertNotIn("este contenido", out)
        self.assertEqual(self.snapshot(), before)


class A8ApproveConfirm(Base):
    def test_the_confirmation_creates_product_json_with_the_hash_of_the_prd(self):
        text = self.put_prd()
        prd_before = self.file_bytes(self.prd_path)
        token = self.token()
        code, out, err = self.cli("approve", "--confirm", token)
        self.assertEqual((code, err), (0, ""), out)
        state = self.read_state()
        self.assertEqual(state["prd"]["sha256"], canon_sha(text))
        self.assertRegex(state["prd"]["approved"], STAMP_RE)
        self.assertEqual(state["prd"]["approved"], state["prd"]["approved"].strip())
        self.assertEqual({k: v for k, v in state.items() if k != "prd"}, {k: v for k, v in sp.initial_state().items() if k != "prd"})
        self.assertEqual(self.file_bytes(self.prd_path), prd_before)
        self.assertIn("PRD aprobado: docs/product/PRD.md", out.splitlines())
        self.assertIn("Guardado: docs/product/product.json", out.splitlines())
        self.assertEqual(sorted(os.listdir(self.area)), ["PRD.md", "product.json"])
        code, out, err = self.cli()
        self.assertEqual((code, err), (0, ""))
        self.assertIn(APPROVED_LINE, out.splitlines())

    def test_the_instant_is_the_one_of_the_clock(self):
        self.put_prd()
        code, out, err = self.run_inprocess(sl_cli, ["approve"])
        self.assertEqual((code, err), (0, ""), out)
        token = TOKEN_RE.findall(out)[0]
        with mock.patch.object(sl_cli, "_utc_now", return_value=NOW):
            code, out, err = self.run_inprocess(sl_cli, ["approve", "--confirm", token])
        self.assertEqual((code, err), (0, ""), out)
        self.assertEqual(self.read_state()["prd"]["approved"], NOW)

    def test_the_real_clock_gives_a_valid_instant(self):
        self.assertRegex(sl_cli._utc_now(), STAMP_RE)
        self.assertEqual(len(sl_cli._utc_now()), 20)

    def run_inprocess(self, module, args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = module.main(["--target", self.target, "--cwd", self.proj, "prd"] + list(args))
        return code, out.getvalue(), err.getvalue()

    def test_an_existing_state_keeps_everything_but_the_prd(self):
        self.put_prd()
        state = pr.state_dict()
        state["prd"] = {"sha256": "f" * 64, "approved": "2026-12-01T09:00:00Z"}
        state["config"]["budget_tokens"] = 5000
        self.put_state(state)
        token = self.token()
        code, out, err = self.cli("approve", "--confirm", token)
        self.assertEqual((code, err), (0, ""), out)
        new = self.read_state()
        self.assertEqual(new["prd"]["sha256"], canon_sha(pr.prd_text()))
        self.assertNotEqual(new["prd"]["approved"], "2026-12-01T09:00:00Z")
        for key in ("cards", "config", "version", "sprints", "releases", "schema"):
            self.assertEqual(new[key], state[key], key)

    def test_the_confirmation_leaves_nothing_but_the_state_file(self):
        self.put_prd()
        before = tc.tree_hash(self.proj)
        token = self.token()
        self.cli("approve", "--confirm", token)
        after = tc.tree_hash(self.proj)
        added = sorted(set(after) - set(before))
        self.assertEqual(added, [os.path.join("docs", "product", "product.json")])
        self.assertEqual({k: v for k, v in after.items() if k in before}, before)
        for target_tree in (tc.tree_hash(self.target), tc.tree_hash(self.home)):
            self.assertEqual(target_tree, {})

    def test_a_wrong_token_writes_nothing(self):
        self.put_prd()
        before = self.snapshot()
        for token in (ZERO, "f" * 12, self.token()[::-1]):
            code, out, err = self.cli("approve", "--confirm", token)
            self.assertEqual(code, 1, token)
            self.assertIn("la aprobacion cambio desde que se mostro: no se escribio nada", err)
            self.assertEqual(self.snapshot(), before)

    def test_a_token_of_another_domain_is_not_accepted(self):
        text = self.put_prd()
        info_sha = canon_sha(text)
        for domain in ("plan", "plan-project", "inherit", "clear", "admit", "cancel", "sprint-start", "sprint-close"):
            fake = sl_cli._digest(domain, os.path.normcase(self.proj), info_sha, "absent", "0.0.0")[:12]
            with self.subTest(domain=domain):
                before = self.snapshot()
                code, out, err = self.cli("approve", "--confirm", fake)
                self.assertEqual(code, 1, err)
                self.assertEqual(self.snapshot(), before)
        self.assertEqual(sl_cli._digest("prd", os.path.normcase(self.proj), info_sha, "absent", "0.0.0")[:12], self.token())

    def test_the_token_of_a_real_clear_is_not_accepted(self):
        self.put_prd()
        handoff = os.path.join(self.proj, ".synclayer", "sl-handoff.md")
        tc.write(handoff, sl_cli.CLEAR_MARKER + "\ncuerpo\n")
        code, out, err = tc.run(["--target", self.target, "--cwd", self.proj, "clear"], cwd=self.work, home=self.home)
        self.assertEqual((code, err), (0, ""), out)
        clear_token = re.search(r"Huella del borrado: ([0-9a-f]{12})\.", out).group(1)
        before = self.snapshot()
        code, out, err = self.cli("approve", "--confirm", clear_token)
        self.assertEqual(code, 1)
        self.assertEqual(self.snapshot(), before)

    def test_a_stale_token_after_editing_the_prd_writes_nothing(self):
        self.put_prd()
        token = self.token()
        self.put_prd(pr.prd_text(ac=("AC-01", "AC-02")))
        before = self.snapshot()
        code, out, err = self.cli("approve", "--confirm", token)
        self.assertEqual(code, 1)
        self.assertFalse(os.path.exists(self.state_path))
        self.assertEqual(self.snapshot(), before)

    def test_a_stale_token_after_product_json_changed_writes_nothing(self):
        self.put_prd()
        token = self.token()
        self.put_state()
        before = self.snapshot()
        code, out, err = self.cli("approve", "--confirm", token)
        self.assertEqual(code, 1)
        self.assertEqual(self.snapshot(), before)

    def test_approving_twice_is_a_no_op_the_second_time(self):
        self.put_prd()
        token = self.token()
        self.assertEqual(self.cli("approve", "--confirm", token)[0], 0)
        once = self.file_bytes(self.state_path)
        code, out, err = self.cli("approve", "--confirm", token)
        self.assertEqual((code, err), (0, ""))
        self.assertIn("Sin cambios", out)
        self.assertEqual(self.file_bytes(self.state_path), once)

    def test_editing_the_prd_after_approving_disapproves_and_needs_a_new_token(self):
        self.put_prd()
        first = self.token()
        self.assertEqual(self.cli("approve", "--confirm", first)[0], 0)
        self.put_prd(pr.prd_text(nfr=("NFR-01", "NFR-02")))
        code, out, err = self.cli()
        self.assertIn("Estado del PRD: Draft", out.splitlines())
        code, out, err = self.cli("approve", "--confirm", first)
        self.assertEqual(code, 1)
        self.assertEqual(self.read_state()["prd"]["sha256"], canon_sha(pr.prd_text()))
        second = self.token()
        self.assertNotEqual(second, first)
        code, out, err = self.cli("approve", "--confirm", second)
        self.assertEqual((code, err), (0, ""), out)
        self.assertEqual(self.read_state()["prd"]["sha256"], canon_sha(pr.prd_text(nfr=("NFR-01", "NFR-02"))))
        self.assertIn(APPROVED_LINE, self.cli()[1].splitlines())

    def test_an_invalid_prd_is_not_approved(self):
        self.put_prd(pr.prd_text().replace("## 9. Acceptance criteria\n- AC-01: text\n", "## 9. Acceptance criteria\n"))
        before = self.snapshot()
        for form in (["approve"], ["approve", "--confirm", ZERO]):
            code, out, err = self.cli(*form)
            self.assertEqual(code, 1, form)
        self.assertEqual(self.snapshot(), before)

    def test_a_state_written_between_the_preview_and_the_confirmation_is_a_conflict_at_the_writer(self):
        """Si la huella coincide pero el archivo cambia justo antes de escribir, la funcion de escritura lo detiene
        (etag) y el comando sale con 1 con el motivo fijo."""
        self.put_prd()
        token = self.token()
        real = sp.write_area_file

        def racy(root, rel, text, etag, *a, **k):
            self.put_state()
            return real(root, rel, text, etag, *a, **k)

        with mock.patch.object(sp, "write_area_file", side_effect=racy):
            code, out, err = self.run_inprocess(sl_cli, ["approve", "--confirm", token])
        self.assertEqual(code, 1, out)
        self.assertIn(sp.MESSAGES["io_conflict"], err)
        self.assertEqual(self.read_state(), pr.state_dict())

    def test_the_prd_with_crlf_is_approved_with_the_canonical_hash(self):
        text = self.put_prd(crlf=True)
        crlf_token = self.token()
        self.put_prd(text)
        self.assertEqual(self.token(), crlf_token)
        code, out, err = self.cli("approve", "--confirm", crlf_token)
        self.assertEqual((code, err), (0, ""), out)
        self.assertEqual(self.read_state()["prd"]["sha256"], canon_sha(text))

    def test_the_only_events_are_the_temporary_and_its_publication(self):
        self.put_prd()
        code, out, events = self.audit(["approve"])
        token = TOKEN_RE.findall(out)[0]
        code, out, events = self.audit(["approve", "--confirm", token])
        self.assertEqual(code, 0, out)
        events, native = tc.split_native(events)
        self.assertEqual([e[0] for e in events], ["open", "os.rename"], events)
        self.assertEqual(native, [])
        for event in events:
            for path in event[1:]:
                self.assertEqual(self.norm(os.path.dirname(path)), self.norm(self.area), events)
        self.assertEqual(os.path.basename(events[1][2]), "product.json")
        self.assertRegex(os.path.basename(events[0][1]), r"^\.product\.json\.[0-9a-f]{16}\.tmp$")

    def test_a_rejected_confirmation_has_no_events(self):
        self.put_prd()
        for token in (ZERO,):
            code, out, events = self.audit(["approve", "--confirm", token])
            self.assertEqual((code, events), (1, []), out)

    def test_overwriting_an_existing_state_only_writes_a_temporary_and_replaces(self):
        self.put_prd()
        self.put_state()
        token = TOKEN_RE.findall(self.audit(["approve"])[1])[0]
        code, out, events = self.audit(["approve", "--confirm", token])
        self.assertEqual(code, 0, out)
        self.assertEqual([e[0] for e in events if not e[0].startswith("ctypes.")], ["open", "os.rename"], events)

    def test_no_process_is_ever_launched(self):
        self.put_prd()
        for form in ([], ["approve"]):
            code, out, events = self.audit(form)
            self.assertFalse([e for e in events if e[0] in ("subprocess.Popen", "os.system", "os.exec", "os.spawn")], events)


# ---------------------------------------------------------------------------------------------------------------
# Fase 13B (cierre): `prd approve` toma la version base de HISTORY.md al CREAR product.json (como `release init`)
# ---------------------------------------------------------------------------------------------------------------

class B13BaseVersion(Base):
    HISTORY = "# Historial\n\n## [Sin publicar]\n\n## [1.2.0] - 2026-01-01\n\n- algo\n\n## [1.1.0] - 2025-12-01\n"

    def put_history(self, text, raw=None):
        with open(os.path.join(self.proj, "HISTORY.md"), "wb") as f:
            f.write(text.encode("utf-8") if raw is None else raw)

    def test_the_preview_prints_the_base_version_and_the_confirmation_creates_the_state_with_it(self):
        self.put_prd()
        self.put_history(self.HISTORY)
        code, out, err = self.cli("approve")
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn("Version base: 1.2.0", out.splitlines())
        code, out, err = self.cli("approve", "--confirm", TOKEN_RE.findall(out)[0])
        self.assertEqual((code, err), (0, ""), out)
        state = self.read_state()
        self.assertEqual(state["version"], "1.2.0")
        self.assertEqual({k: v for k, v in state.items() if k not in ("prd", "version")},
                         {k: v for k, v in sp.initial_state().items() if k not in ("prd", "version")})

    def test_the_base_is_the_highest_version_by_numbers_not_by_text(self):
        self.put_prd()
        self.put_history("## [Sin publicar]\n\n## [1.9.0] - 2026-01-01\n\n## [1.10.0] - 2026-02-01\n\n## [0.99.9] - 2025-01-01\n")
        code, out, err = self.cli("approve")
        self.assertIn("Version base: 1.10.0", out.splitlines())

    def test_a_release_cut_after_it_does_not_say_the_version_is_not_greater(self):
        self.put_prd()
        self.put_history(self.HISTORY)
        self.cli("approve", "--confirm", TOKEN_RE.findall(self.cli("approve")[1])[0])
        proj_args = ["--target", self.target, "--cwd", self.proj, "release", "cut", "patch"]
        # sin rama de integracion el corte se niega por otro motivo: se fija una
        state = self.read_state()
        state["config"]["integration_branch"] = "main"
        self.put_state(state)
        code, out, err = tc.run(proj_args, cwd=self.work, home=self.home)
        self.assertIn("Version: 1.2.0 -> 1.2.1", out.splitlines(), out + err)
        self.assertNotIn("Notas: version no mayor", out.splitlines())

    def test_without_history_or_without_versions_the_base_is_zero_and_the_state_is_the_one_of_the_13a(self):
        for label, history in (("absent", None), ("no-versions", "# Historial\n\n## [Sin publicar]\n\n- algo\n")):
            with self.subTest(case=label):
                shutil.rmtree(self.area, ignore_errors=True)
                hist = os.path.join(self.proj, "HISTORY.md")
                if os.path.exists(hist):
                    os.remove(hist)
                text = self.put_prd()
                if history is not None:
                    self.put_history(history)
                code, out, err = self.cli("approve")
                self.assertIn("Version base: 0.0.0", out.splitlines())
                token = TOKEN_RE.findall(out)[0]
                out_, err_ = io.StringIO(), io.StringIO()
                with mock.patch.object(sl_cli, "_utc_now", return_value=NOW), contextlib.redirect_stdout(out_), contextlib.redirect_stderr(err_):
                    code = sl_cli.main(["--target", self.target, "--cwd", self.proj, "prd", "approve", "--confirm", token])
                self.assertEqual(code, 0, out_.getvalue() + err_.getvalue())
                self.assertEqual(self.file_bytes(self.state_path).decode("ascii"),
                                 sp.serialize_state(sp.approve_prd(sp.initial_state(), canon_sha(text), NOW)))

    def test_an_existing_state_keeps_its_version_and_prints_no_base_line(self):
        self.put_prd()
        self.put_history(self.HISTORY)
        state = pr.state_dict()
        state["version"] = "3.0.0"
        self.put_state(state)
        code, out, err = self.cli("approve")
        self.assertEqual((code, err), (0, ""), out)
        self.assertEqual([l for l in out.splitlines() if l.startswith("Version base")], [])
        self.cli("approve", "--confirm", TOKEN_RE.findall(out)[0])
        self.assertEqual(self.read_state()["version"], "3.0.0")

    def test_editing_history_after_the_preview_invalidates_the_token(self):
        self.put_prd()
        token = self.token()
        self.put_history(self.HISTORY)
        before = self.snapshot()
        code, out, err = self.cli("approve", "--confirm", token)
        self.assertEqual(code, 1)
        self.assertIn("la aprobacion cambio desde que se mostro", err)
        self.assertEqual(self.snapshot(), before)
        self.assertFalse(os.path.exists(self.state_path))

    def test_an_unreadable_history_stops_without_writing(self):
        self.put_prd()
        self.put_history("", raw=b"\xff\xfe## [1.0.0]\n")
        before = self.snapshot()
        code, out, err = self.cli("approve")
        self.assertEqual(code, 1, out)
        self.assertIn("no se pudo leer HISTORY.md para la version base: no es UTF-8; corrigelo o muevelo para aprobar el PRD", err)
        self.assertNotIn("Notas:", out + err)
        self.assertEqual(TOKEN_RE.findall(out), [])
        self.assertEqual(self.snapshot(), before)
        code, out, err = self.cli("approve", "--confirm", ZERO)
        self.assertEqual(code, 1)
        self.assertEqual(self.snapshot(), before)


# ---------------------------------------------------------------------------------------------------------------
# gramatica: formas invalidas son exit 2 antes de leer
# ---------------------------------------------------------------------------------------------------------------

class A15Grammar(Base):
    def test_invalid_forms_are_usage_errors_before_reading_anything(self):
        self.put_prd()
        before = self.snapshot()
        forms = (["x"], ["approve", "x"], ["approve", "approve"], ["--confirm", ZERO], ["--confirm"], ["approve", "--confirm"],
                 ["approve", "--confirm", "abc"], ["approve", "--confirm", "G" * 12], ["approve", "--confirm", "0" * 11],
                 ["approve", "--confirm", "0" * 13], ["approve", "--confirm", ZERO, "x"], ["approve", "--global"],
                 ["--global"], ["--inherit"], ["APPROVE"], ["Approve"], ["approve "], ["show"], ["level"], ["--cwd", self.proj],
                 ["approve", "--target", self.target])
        for form in forms:
            for cwd in ("proj", os.path.join(self.tmp, "no-existe-" + SECRET)):
                with self.subTest(form=form, cwd=os.path.basename(cwd)):
                    code, out, err = self.cli(*form, cwd=cwd)
                    self.assertEqual((code, out), (2, ""), err)
                    self.assertNotIn("Alcance", out + err)
                    self.assertNotIn(SECRET, err)
        self.assertEqual(self.snapshot(), before)

    def test_the_valid_forms_parse(self):
        parser = sl_cli.build_parser()
        base = ["--target", "C:" + chr(92) + "x", "--cwd", "C:" + chr(92) + "y"]
        for form, mode, confirm in ((["prd"], None, None), (["prd", "approve"], "approve", None),
                                    (["prd", "approve", "--confirm", ZERO], "approve", ZERO),
                                    (["prd", "--show-paths"], None, None), (["prd", "approve", "--show-paths"], "approve", None)):
            with self.subTest(form=form):
                parsed = parser.parse_args(base + form)
                self.assertEqual((parsed.command, parsed.mode, parsed.confirm), ("prd", mode, confirm))

    def test_prd_is_a_command_and_confirm_is_not_in_the_usage(self):
        self.assertIn("prd", sl_cli.COMMANDS)
        self.assertIs(sl_cli.COMMANDS["prd"], sl_cli.cmd_prd)
        sub = sl_cli.build_parser()._subparsers._group_actions[0].choices["prd"]
        self.assertNotIn("--confirm", sub.format_usage())
        self.assertNotIn("--confirm", sub.format_help())
        self.assertNotIn("--global", sub._option_string_actions)
        self.assertNotIn("--inherit", sub._option_string_actions)

    def test_the_exit_codes_stay_in_the_known_set(self):
        # CodeTruth: el conjunto de codigos literales de sl_cli no cambia con `prd`
        codes = set()
        for node in ast.walk(ast.parse(tc.source_text())):
            if isinstance(node, ast.Return) and isinstance(node.value, ast.Constant) and type(node.value.value) is int:
                codes.add(node.value.value)
        self.assertTrue(codes <= {0, 1, 2, 3, 130}, codes)
        text = tc.source_text()
        tree = ast.parse(text)
        for fn in tree.body:
            if isinstance(fn, ast.FunctionDef) and (fn.name.startswith("_prd") or fn.name == "cmd_prd"):
                for node in ast.walk(fn):
                    if isinstance(node, ast.Return) and isinstance(node.value, ast.Constant) and type(node.value.value) is int:
                        self.assertIn(node.value.value, (0, 1), fn.name)


# ---------------------------------------------------------------------------------------------------------------
# lanzador
# ---------------------------------------------------------------------------------------------------------------

class A15Launcher(unittest.TestCase):
    def test_the_valid_and_invalid_lists(self):
        L = tl.L
        for args in (["prd"], ["prd", "approve"], ["prd", "approve", "--confirm", ZERO], ["prd", "--show-paths"],
                     ["prd", "approve", "--show-paths", "--confirm", ZERO]):
            with self.subTest(args=args):
                self.assertTrue(L.args_valid(list(args)))
        for args in (["prd", "--target", "x"], ["prd", "--cwd", "x"], ["prd", "approve", "--target", "x"], ["prd", "Approve"],
                     ["prd", "approve!"], ["prd", "approve;x"], ["prd", "approve", "$HOME"], ["prd", "a" * 65],
                     ["prd", "approve", "--confirm"], ["prd", "approve", "--confirm", "ABCDEF012345"],
                     ["prd", "approve", "--confirm", ZERO, "--confirm", ZERO], ["PRD"], ["prd "], ["prdx"], ["prd", "approve", "--help"],
                     ["prd", "approve", "a", "b", "c", "d"]):
            with self.subTest(bad=args):
                self.assertFalse(L.args_valid(list(args)))

    def test_the_subcommands_are_the_ones_of_the_command(self):
        self.assertIn("prd", tl.L.SUBCOMMANDS)
        # c05, T5: el lanzador acepta `board`: SUBCOMMANDS es igual a sl_cli.COMMANDS.
        self.assertEqual(sorted(tl.L.SUBCOMMANDS), sorted(sl_cli.COMMANDS))
        self.assertNotIn("handoff", tl.L.SUBCOMMANDS)
        self.assertEqual(tl.L.MAX_ARGS, 5)


class A15EndToEnd(unittest.TestCase):
    """El lanzador copiado a <destino>/synclayer/launcher.py, con un puntero sintetico al clon REAL y un HOME senuelo."""

    def setUp(self):
        if tl.L.source_text_problem(ROOT) or tl.L._walk_problem(ROOT):
            self.skipTest("el clon esta bajo un punto de reanalisis")
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="sl-prd-launcher-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.claude = os.path.join(self.tmp, "claude")
        self.launcher = os.path.join(self.claude, "synclayer", "launcher.py")
        tl.write(self.launcher, tl.read_lf(tl.LAUNCHER))
        tl.write(os.path.join(self.claude, "synclayer-source.json"), tl.pointer_bytes(ROOT))
        self.home = os.path.join(self.tmp, "home")
        self.decoy = os.path.join(self.home, ".claude")
        tl.write(os.path.join(self.decoy, "synclayer-source.json"), tl.pointer_bytes(self.tmp))
        self.proj = os.path.join(self.tmp, "proj")
        os.makedirs(os.path.join(self.proj, ".git"))
        self.text = pr.prd_text()
        tl.write(os.path.join(self.proj, "docs", "product", "PRD.md"), self.text)
        self.state = os.path.join(self.proj, "docs", "product", "product.json")
        self.decoy_before = tl.tree_hash(self.decoy)

    def launch(self, *args):
        env = dict(os.environ)
        env["HOME"] = self.home
        env["USERPROFILE"] = self.home
        proc = subprocess.run([sys.executable, "-I", "-B", self.launcher] + list(args), cwd=self.proj, env=env,
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120)
        return proc.returncode, proc.stdout.decode("utf-8"), proc.stderr.decode("utf-8")

    def test_status_preview_wrong_token_and_confirmation(self):
        code, out, err = self.launch("prd")
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn("Alcance: proyecto " + sl_cli.visible_escapes(self.proj), out)
        self.assertIn("Estado del PRD: Draft", out.splitlines())
        code, out, err = self.launch("prd", "approve")
        self.assertEqual((code, err), (0, ""), out)
        token = TOKEN_RE.findall(out)[0]
        before = tl.tree_hash(self.proj)
        code, out, err = self.launch("prd", "approve", "--confirm", ZERO)
        self.assertEqual(code, 1, out + err)
        self.assertEqual(tl.tree_hash(self.proj), before)
        code, out, err = self.launch("prd", "approve", "--confirm", token)
        self.assertEqual((code, err), (0, ""), out)
        with open(self.state, "rb") as f:
            self.assertEqual(sp.parse_state(f.read().decode("ascii"))["prd"]["sha256"], canon_sha(self.text))
        self.assertEqual(tl.tree_hash(self.decoy), self.decoy_before)

    def test_the_extra_options_and_other_alphabets_are_refused_before_launching(self):
        for args in (["prd", "--cwd", self.proj], ["prd", "--target", self.claude], ["prd", "Approve"], ["prd", "approve", "!"]):
            with self.subTest(args=[a.replace(self.tmp, "<tmp>") for a in args]):
                code, out, err = self.launch(*args)
                self.assertEqual((code, out), (2, ""))
        self.assertFalse(os.path.exists(self.state))
        self.assertEqual(tl.tree_hash(self.decoy), self.decoy_before)

    def test_prd_rejects_the_scope_options_of_other_commands_with_exit_2(self):
        for args in (["prd", "--global"], ["prd", "approve", "--global"], ["prd", "--inherit"]):
            code, out, err = self.launch(*args)
            self.assertEqual((code, out), (2, ""), args)
        self.assertFalse(os.path.exists(self.state))


# ---------------------------------------------------------------------------------------------------------------
# verificadores estaticos con mutantes ejecutados
# ---------------------------------------------------------------------------------------------------------------

SP_ALLOWED = ("ProductError", "ETAG_ABSENT", "MEASURE_MAX", "MESSAGES", "read_area_file", "write_area_file", "parse_prd", "parse_state",
              "serialize_state", "canonical_sha256", "approve_prd", "initial_state", "prd_status",
              # Fase 13A, T4 (`backlog`): lectura de tarjetas, transiciones puras y el espejo
              "STATES", "STATUS_OF_STATE", "list_area", "parse_card", "next_state", "next_key", "has_cycle", "cycle_members",
              "mirror_card_text", "branch_name", "valid_key",
              # Fase 13A, T5 (`sprint`): la rama de integracion de `sprint set branch`
              "valid_integration_branch",
              # Fase 13A, T6 (`sprint move` y `next`): el ID que se fijaria con el sprint abierto
              "card_id",
              # Fase 13A, T8 (`sprint close`): velocidad, tokens por punto, el registro de cierre y el arrastre (funciones puras)
              "velocity", "tokens_per_point", "render_sprint_record", "carried_over", "check_sprint_record", "TOKEN_FIELDS",
              # Fase 13B, T2 (`release`): salto de version, remoto efectivo y valido, version y remoto por defecto
              "next_version", "BUMPS", "VERSION_RE", "valid_remote", "effective_remote", "DEFAULT_REMOTE",
              # tarjeta c02 (`backlog preview`): comprobacion pura de caracteres ocultos del cuerpo de las notas
              "has_hidden_chars",
              # tarjeta c37 (T10): nombres del plan y del bucket de Planner, espacios Zs y marcas apiladas (funcion pura)
              "lookalike_indexes",
              # tarjeta c18 (T4): puntos terminados de un sprint, la misma funcion que usa el cierre
              "points_done")
# Las funciones que llaman a la escritura del area y los nombres de sus cuatro argumentos (T3: `_prd_write`; T4: `_backlog_write`; T5: `_sprint_write`).
WRITERS = {"_prd_write": ["root", "STATE_REL", "text", "etag"], "_backlog_write": ["root", "rel", "text", "etag"],
           "_sprint_write": ["root", "rel", "text", "etag"],
           # Fase 13B, T2: `_release_write` (la fija ademas release_problems de tests/test_sl_release.py)
           "_release_write": ["root", "STATE_REL", "new_text", "etag"],
           # tarjeta c05, T3: `_board_write` (board.json por `board init` y, en T4, board-map.json; la fija ademas `board_write_problems` de este archivo)
           "_board_write": ["root", "rel", "content", "etag"],
           # tarjeta c37, T8a: `_planner_write` (planner.json por `planner init`; la fija ademas `planner_write_problems` de este archivo)
           "_planner_write": ["root", "rel", "content", "etag"]}


def product_problems(text):
    """La escritura del area del producto de sl_cli es sl_product.write_area_file con TRES llamadas (WRITERS): una dentro de `_prd_write`
    (root, STATE_REL, text, etag), otra (Fase 13A T4) dentro de `_backlog_write` (root, rel, text, etag; la verifica tambien
    tests/test_sl_backlog.py) y otra (T5) dentro de `_sprint_write` (idem; la verifica tests/test_sl_sprint.py), cada una con cuatro argumentos posicionales por nombre y sin palabras clave (sin `replace_invalid`);
    `_prd_write` solo la llama `_prd_approve`; de sl_product solo los nombres de SP_ALLOWED (nada privado, ningun alias, ningun
    `from sl_product import`). Defensa en profundidad (se esquiva con getattr, que cwd_problems prohibe); la garantia es la prueba
    de comportamiento con el hook de eventos. Cada problema es (clase, detalle, linea)."""
    problems = []
    tree = ast.parse(text)
    parents = {}
    for node in ast.walk(tree):
        for child in ast.iter_child_nodes(node):
            parents[id(child)] = node
    calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and tc._dotted(n.func) == "sl_product.write_area_file"]
    call_funcs = set(id(c.func) for c in calls)
    if len(calls) != len(WRITERS) or sorted(tc._enclosing_function(c, parents) for c in calls) != sorted(WRITERS):
        problems.append(("write-count", len(calls), calls[len(WRITERS)].lineno if len(calls) > len(WRITERS) else None))
    for call in calls:
        where = tc._enclosing_function(call, parents)
        if where not in WRITERS:
            problems.append(("write-where", None, call.lineno))
            continue
        names = [a.id if isinstance(a, ast.Name) else None for a in call.args]
        if names != WRITERS[where] or call.keywords:
            problems.append(("write-args", None, call.lineno))
    for node in ast.walk(tree):
        line = getattr(node, "lineno", None)
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "sl_product":
            if node.attr not in SP_ALLOWED:
                problems.append(("sp-attr", node.attr, line))
            elif node.attr == "write_area_file" and id(node) not in call_funcs:
                problems.append(("write-reference", None, line))
        elif isinstance(node, ast.Name) and node.id == "sl_product":
            parent = parents.get(id(node))
            if not (isinstance(parent, ast.Attribute) and parent.value is node):
                problems.append(("sp-bare", None, line))
        elif isinstance(node, ast.Name) and node.id == "write_area_file":
            problems.append(("write-name", None, line))
        elif isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[0] == "sl_product":
            problems.append(("sp-from", node.module, line))
        elif isinstance(node, ast.Import):
            for a in node.names:
                if a.name.split(".")[0] == "sl_product" and (a.asname or a.name != "sl_product"):
                    problems.append(("sp-alias", a.name, line))
        if isinstance(node, (ast.Name, ast.Attribute)):
            name = node.id if isinstance(node, ast.Name) else node.attr
            if name == "_prd_write" and tc._enclosing_function(node, parents) not in ("_prd_approve", "_prd_write"):
                problems.append(("write-caller", name, line))
    return problems


# Quien puede llamar a `_board_write` (tarjeta c05): `_board_init` (board.json), `_board_unmap` (la baja de una entrada del mapa) y, desde T4, `_board_persist` (el guardado del mapa; es una
# funcion de modulo y no una anidada en `_board_engine` porque el verificador mira la funcion mas cercana). El mutante `new-caller`
# de la prueba usa una funcion que no esta en la lista.
BOARD_WRITE_CALLERS = ("_board_init", "_board_persist", "_board_unmap", "_board_write")


def board_write_problems(text):
    """La escritura de `board` es UNA llamada a sl_product.write_area_file dentro de `_board_write`, con los argumentos (root, rel, content,
    etag) y sin palabras clave (sin `replace_invalid`); `_board_write` solo la llaman las funciones de BOARD_WRITE_CALLERS. Mismo patron
    que los otros cuatro escritores (la cuenta total de llamadas la fija `product_problems`). Defensa en profundidad: se esquiva. Cada
    problema es (clase, detalle, linea)."""
    problems = []
    tree = ast.parse(text)
    parents = {}
    for node in ast.walk(tree):
        for child in ast.iter_child_nodes(node):
            parents[id(child)] = node
    calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and tc._dotted(n.func) == "sl_product.write_area_file"]
    mine = [c for c in calls if tc._enclosing_function(c, parents) == "_board_write"]
    problems.extend(("write-where", None, c.lineno) for c in calls if tc._enclosing_function(c, parents) not in WRITERS)
    if len(mine) != 1:
        problems.append(("board-write-count", len(mine), None))
    for call in mine:
        names = [a.id if isinstance(a, ast.Name) else None for a in call.args]
        if names != ["root", "rel", "content", "etag"] or call.keywords:
            problems.append(("board-write-args", None, call.lineno))
    for node in ast.walk(tree):
        if isinstance(node, (ast.Name, ast.Attribute)):
            name = node.id if isinstance(node, ast.Name) else node.attr
            if name == "_board_write" and tc._enclosing_function(node, parents) not in BOARD_WRITE_CALLERS:
                problems.append(("write-caller", name, node.lineno))
            if name == "_board_persist" and tc._enclosing_function(node, parents) != "_board_engine":
                problems.append(("persist-caller", name, node.lineno))
    return problems


# Quien puede llamar a `_planner_write` (tarjeta c37, T8a): `_planner_init` (planner.json); `_planner_persist` guarda el mapa (T8b).
PLANNER_WRITE_CALLERS = ("_planner_init", "_planner_persist")


def planner_write_problems(text):
    """La escritura de `planner` es UNA llamada a sl_product.write_area_file dentro de `_planner_write`, con los argumentos (root, rel,
    content, etag) y sin palabras clave; `_planner_write` solo la llaman las funciones de PLANNER_WRITE_CALLERS. Defensa en profundidad:
    se esquiva. Cada problema es (clase, detalle, linea)."""
    problems = []
    tree = ast.parse(text)
    parents = {}
    for node in ast.walk(tree):
        for child in ast.iter_child_nodes(node):
            parents[id(child)] = node
    calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and tc._dotted(n.func) == "sl_product.write_area_file"]
    mine = [c for c in calls if tc._enclosing_function(c, parents) == "_planner_write"]
    problems.extend(("write-where", None, c.lineno) for c in calls if tc._enclosing_function(c, parents) not in WRITERS)
    if len(mine) != 1:
        problems.append(("planner-write-count", len(mine), None))
    for call in mine:
        names = [a.id if isinstance(a, ast.Name) else None for a in call.args]
        if names != ["root", "rel", "content", "etag"] or call.keywords:
            problems.append(("planner-write-args", None, call.lineno))
    for node in ast.walk(tree):
        if isinstance(node, (ast.Name, ast.Attribute)):
            name = node.id if isinstance(node, ast.Name) else node.attr
            if name == "_planner_write" and tc._enclosing_function(node, parents) not in PLANNER_WRITE_CALLERS:
                problems.append(("write-caller", name, node.lineno))
    return problems


class StaticGuarantees(unittest.TestCase):
    def test_the_planner_write_verifier_catches_mutants(self):
        base = tc.source_text()
        self.assertEqual(planner_write_problems(base), [])
        good = "sl_product.write_area_file(root, rel, content, etag)"
        self.assertEqual(base.count(good), 2)   # `_board_write` y `_planner_write`
        head = "def _planner_write(root, rel, content, etag):"
        self.assertIn(head, base)
        start = base.index(head)
        end = base.index("\n\n\ndef ", start)
        body = base[start:end]
        self.assertEqual(body.count(good), 1)

        def swap(new):
            return base[:start] + body.replace(good, new) + base[end:]
        mutants = {
            "keyword": swap("sl_product.write_area_file(root, rel, content, etag=etag)"),
            "replace-invalid": swap("sl_product.write_area_file(root, rel, content, etag, True)"),
            "other-arg": swap("sl_product.write_area_file(root, rel, text, etag)"),
            "no-call": swap("None"),
            "second-call": base + "\ndef _planner_write2(root, rel, content, etag):\n    return sl_product.write_area_file(root, rel, content, etag)\n",
            "new-caller": base + "\ndef _sneaky(root, rel, content, etag):\n    return _planner_write(root, rel, content, etag)\n",
            "status-writes": base.replace("    info = _backlog_load(root)\n    if info is None:\n        return 1\n    files = _planner_load(root)",
                                          "    _planner_write(root, 'planner.json', 'x', None)\n    info = _backlog_load(root)\n    if info is None:\n        return 1\n    files = _planner_load(root)"),
        }
        for name, mutated in mutants.items():
            with self.subTest(mutant=name):
                self.assertNotEqual(mutated, base)
                self.assertNotEqual(planner_write_problems(mutated), [])

    def test_the_board_write_verifier_catches_mutants(self):
        base = tc.source_text()
        self.assertEqual(board_write_problems(base), [])
        good = "sl_product.write_area_file(root, rel, content, etag)"
        self.assertEqual(base.count(good), 2)   # `_board_write` (la primera) y `_planner_write`
        mutants = {
            "keyword": base.replace(good, "sl_product.write_area_file(root, rel, content, etag=etag)", 1),
            "replace-invalid": base.replace(good, "sl_product.write_area_file(root, rel, content, etag, True)", 1),
            "other-arg": base.replace(good, "sl_product.write_area_file(root, rel, text, etag)", 1),
            "no-call": base.replace(good, "None", 1),
            "second-call": base + "\ndef _board_write2(root, rel, content, etag):\n    return sl_product.write_area_file(root, rel, content, etag)\n",
            "new-caller": base + "\ndef _sneaky(root, rel, content, etag):\n    return _board_write(root, rel, content, etag)\n",
            "engine-writes-directly": base.replace("    cur = {\"cards\": dict(mapping[\"cards\"]), \"etag\": files[\"map_etag\"], \"saved\": False, \"writing\": False}\n",
                                                   "    cur = {\"cards\": dict(mapping[\"cards\"]), \"etag\": files[\"map_etag\"], \"saved\": False, \"writing\": False}\n    _board_write(root, 'board-map.json', 'x', None)\n"),
            "persist-from-show-read": base.replace("    if out[\"listed\"] is not None:\n        _say(MSG_BOARD_LISTED",
                                                   "    _board_persist(root, {}, 'c01', 'a' * 24)\n    if out[\"listed\"] is not None:\n        _say(MSG_BOARD_LISTED"),
            "new-caller-from-status": base.replace("    info = _backlog_load(root)\n    if info is None:\n        return 1\n    files = _board_load(root)",
                                                   "    _board_write(root, 'board.json', 'x', None)\n    info = _backlog_load(root)\n    if info is None:\n        return 1\n    files = _board_load(root)"),
        }
        for name, body in mutants.items():
            with self.subTest(mutant=name):
                self.assertNotEqual(body, base)
                self.assertNotEqual(board_write_problems(body), [])

    def test_the_real_module_is_clean(self):
        text = tc.source_text()
        self.assertEqual(product_problems(text), [])
        self.assertEqual(board_write_problems(text), [])
        self.assertEqual(planner_write_problems(text), [])
        self.assertEqual(len(re.findall(r"sl_product\.write_area_file\(", text)), 6)   # `_prd_write`, `_backlog_write` (T4), `_sprint_write` (T5), `_release_write` (13B, T2), `_board_write` (c05) y `_planner_write` (c37, T8a)
        # el resto de los verificadores de sl_cli siguen limpios con el codigo nuevo
        for verifier in (tc.write_problems, tc.os_problems, tc.ui_config_problems, tc.process_problems, tc.mkdir_problems,
                         tc.scandir_problems, tc.unlink_problems, tc.ctypes_problems, tc.cwd_problems,
                         tc.write_config_problems):
            self.assertEqual(verifier(text), [], verifier.__name__)

    def test_the_verifier_catches_mutants(self):
        base = tc.source_text()
        good = "sl_product.write_area_file(root, STATE_REL, text, etag)"
        self.assertEqual(base.count(good), 1)

        def swap(new):
            return base.replace(good, new)
        mutants = {
            "replace-invalid": swap("sl_product.write_area_file(root, STATE_REL, text, etag, True)"),
            "keyword": swap("sl_product.write_area_file(root, STATE_REL, text, etag=etag)"),
            "other-path": swap("sl_product.write_area_file(root, 'PRD.md', text, etag)"),
            "other-root": swap("sl_product.write_area_file(target, STATE_REL, text, etag)"),
            "star": swap("sl_product.write_area_file(*[root, STATE_REL, text, etag])"),
            "no-call": swap("None"),
            "second-call": base + "\nsl_product.write_area_file(root, STATE_REL, text, etag)\n",
            "second-call-elsewhere": base + "\ndef _sneaky(root, text, etag):\n    return sl_product.write_area_file(root, STATE_REL, text, etag)\n",
            "alias": base + "\n_w = sl_product.write_area_file\n",
            "from-import": base + "\nfrom sl_product import write_area_file\n",
            "import-alias": base + "\nimport sl_product as sp\n",
            "private": base + "\n_x = sl_product._open_temporary\n",
            "other-public": base + "\n_x = sl_product.valid_slug\n",
            "bare-module": base + "\n_x = sl_product\n",
            "new-caller": base + "\ndef _sneaky(root, text, etag):\n    return _prd_write(root, text, etag)\n",
        }
        for name, body in mutants.items():
            with self.subTest(mutant=name):
                self.assertNotEqual(body, base)
                problems = product_problems(body)
                self.assertNotEqual(problems, [])
                self.assertTrue(all(len(p) == 3 for p in problems))
        self.assertEqual(product_problems(base), [])

    def test_the_existing_verifiers_catch_a_second_writer_next_to_prd(self):
        base = tc.source_text()
        self.assertNotEqual(tc.write_problems(base + "\nopen(_p, 'w')\n"), [])
        self.assertNotEqual(tc.os_problems(base + "\nos.replace('a', 'b')\n"), [])
        self.assertNotEqual(tc.mkdir_problems(base + "\nos.mkdir(_p)\n"), [])

    def test_no_git_executable_and_no_process_in_the_prd_code(self):
        text = tc.source_text()
        tree = ast.parse(text)
        for fn in tree.body:
            if isinstance(fn, ast.FunctionDef) and (fn.name.startswith("_prd") or fn.name == "cmd_prd"):
                for node in ast.walk(fn):
                    if isinstance(node, ast.Constant) and isinstance(node.value, str):
                        self.assertNotIn("git", node.value.lower(), fn.name)
                    if isinstance(node, ast.Name):
                        self.assertNotIn(node.id, ("ui_jobs", "ui_server", "subprocess"), fn.name)
        self.assertEqual(self.git_or_process_problems(text), [])

    @staticmethod
    def git_or_process_problems(text):
        """Constantes de texto con `git` o nombres de proceso dentro del codigo de `prd` (funciones `_prd*` y `cmd_prd`) y en las
        constantes del modulo que ese codigo usa (`PRD_*`, `MSG_PRD_*`, `STATE_*`). Defensa en profundidad."""
        bad = []
        tree = ast.parse(text)
        for node in tree.body:
            names = []
            if isinstance(node, ast.FunctionDef) and (node.name.startswith("_prd") or node.name == "cmd_prd"):
                names = [node.name]
            elif isinstance(node, ast.Assign):
                names = [t.id for t in node.targets if isinstance(t, ast.Name) and re.match(r"(MSG_)?(PRD|STATE)_", t.id)]
            if not names:
                continue
            for sub in ast.walk(node):
                if isinstance(sub, ast.Constant) and isinstance(sub.value, str) and "git" in sub.value.lower():
                    bad.append(("git-constant", names[0]))
                if isinstance(sub, ast.Name) and sub.id in ("ui_jobs", "ui_server", "subprocess"):
                    bad.append(("process-name", names[0]))
                if isinstance(sub, ast.Attribute) and isinstance(sub.value, ast.Name) and sub.value.id in ("subprocess", "ui_jobs", "ui_server"):
                    bad.append(("process-attr", names[0]))
        return bad

    def test_the_git_and_process_verifier_catches_mutants(self):
        base = tc.source_text()
        self.assertEqual(self.git_or_process_problems(base), [])
        mutants = {
            "git-in-write": base.replace("    try:\n        sl_product.write_area_file(root, STATE_REL, text, etag)",
                                         "    _g = \"git\"\n    try:\n        sl_product.write_area_file(root, STATE_REL, text, etag)"),
            "subprocess-in-cmd": base.replace('    _say("Alcance: proyecto %s" % visible_escapes(root))\n    info = _prd_load(root)',
                                              '    subprocess.run(["x"])\n    _say("Alcance: proyecto %s" % visible_escapes(root))\n    info = _prd_load(root)'),
            "git-in-module-constant": base + "\nMSG_PRD_GIT = \"corre git add\"\n",
            "git-in-state-constant": base + "\nSTATE_TOOL = \"git\"\n",
        }
        for name, body in mutants.items():
            with self.subTest(mutant=name):
                self.assertNotEqual(body, base)
                self.assertNotEqual(self.git_or_process_problems(body), [])

    def test_only_the_resolution_by_project_is_used(self):
        # cmd_prd entra al proyecto solo por _resolve_project(args.cwd, target): la carpeta no sube a ninguna otra parte
        tree = ast.parse(tc.source_text())
        fn = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "cmd_prd"][0]
        calls = [tc._dotted(n.func) for n in ast.walk(fn) if isinstance(n, ast.Call)]
        self.assertIn("_resolve_project", calls)
        self.assertNotIn("_resolve_folder", calls)


class BehaviourMutants(Base):
    """Control de mutacion: la prueba de comportamiento falla contra cada mutante del flujo de aprobacion."""

    def scenario(self, module):
        """Lista de fallos de comportamiento de `module` (vacia = correcto), en un proyecto temporal nuevo."""
        problems = []
        proj = os.path.join(self.tmp, "mut-%d" % len(os.listdir(self.tmp)))
        os.makedirs(os.path.join(proj, ".git"))
        area = os.path.join(proj, "docs", "product")
        os.makedirs(area)
        prd = os.path.join(area, "PRD.md")
        state = os.path.join(area, "product.json")

        def put(text):
            with open(prd, "wb") as f:
                f.write(text.encode("utf-8"))

        def run(args):
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = module.main(["--target", self.target, "--cwd", proj, "prd"] + list(args))
            return code, out.getvalue(), err.getvalue()
        put(pr.prd_text())
        code, out, _err = run(["approve"])
        token = TOKEN_RE.findall(out)[0]
        for name, bad in (("zero-token", ZERO),) + tuple(
                ("domain-" + d, module._digest(d, os.path.normcase(proj), canon_sha(pr.prd_text()), "absent", "0.0.0")[:12])
                for d in ("plan", "clear", "inherit", "admit")):
            if run(["approve", "--confirm", bad])[0] == 0 or os.path.exists(state):
                problems.append(name)
                if os.path.exists(state):
                    os.remove(state)
        put(pr.prd_text(fr=("FR-01", "FR-02")))
        if run(["approve", "--confirm", token])[0] == 0 or os.path.exists(state):
            problems.append("stale-prd")
            if os.path.exists(state):
                os.remove(state)
        put(pr.prd_text())
        stale = TOKEN_RE.findall(run(["approve"])[1])[0]
        with open(state, "wb") as f:
            f.write(sp.serialize_state(pr.state_dict()).encode("ascii"))
        written = self.file_bytes(state)
        if run(["approve", "--confirm", stale])[0] == 0 or self.file_bytes(state) != written:
            problems.append("stale-state")
        os.remove(state)
        if run(["approve", "--confirm", token])[0] != 0 or not os.path.exists(state):
            problems.append("good-token-refused")
        elif sp.parse_state(self.file_bytes(state).decode("ascii"))["prd"]["sha256"] != canon_sha(pr.prd_text()):
            problems.append("wrong-hash")
        put(pr.prd_text(fr=("FR-01", "FR-03")))
        if "Approved" in run([])[1]:
            problems.append("edited-still-approved")
        return problems

    def test_the_real_module_has_no_problem_and_each_mutant_has_one(self):
        self.assertEqual(self.scenario(sl_cli), [])
        self.assertEqual(self.history_race(sl_cli), [])
        self.assertEqual(self.state_race(sl_cli), [])
        mutants = {
            "domain-clear": ('_digest("prd", os.path.normcase(root)', '_digest("clear", os.path.normcase(root)'),
            "token-without-the-prd": ('_digest("prd", os.path.normcase(root), info["sha"], ', '_digest("prd", os.path.normcase(root), "", '),
            "token-without-the-state": ('info["sha"], info["state_etag"], info.get("base")', 'info["sha"], "", info.get("base")'),
            "token-without-the-base-version": ('info["state_etag"], info.get("base") or "")', 'info["state_etag"], "")'),
            "second-compare-removed": ("_prd_fingerprint(root, again) != token", "False"),
            "status-ignores-the-hash": ('sl_product.prd_status(info["state"], info["sha"])', '"approved" if info["state"] is not None and info["state"]["prd"] is not None else "draft"'),
        }
        for name, (old, new) in mutants.items():
            with self.subTest(mutant=name):
                variant = tc.load_variant(old, new)
                self.assertNotEqual(self.scenario(variant) + self.race(variant) + self.history_race(variant) + self.state_race(variant), [], name)

    def state_race(self, module):
        """Si product.json (que ya existe) cambia despues de mostrar la huella, la huella no vale y no se escribe nada (lista de fallos)."""
        proj = os.path.join(self.tmp, "stt-%d" % len(os.listdir(self.tmp)))
        area = os.path.join(proj, "docs", "product")
        os.makedirs(os.path.join(proj, ".git"))
        os.makedirs(area)
        with open(os.path.join(area, "PRD.md"), "wb") as f:
            f.write(pr.prd_text().encode("utf-8"))
        state_path = os.path.join(area, "product.json")

        def put_state(budget):
            state = pr.state_dict()
            state["config"]["budget_tokens"] = budget
            with open(state_path, "wb") as f:
                f.write(sp.serialize_state(state).encode("ascii"))

        def run(args):
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = module.main(["--target", self.target, "--cwd", proj, "prd"] + list(args))
            return code, out.getvalue(), err.getvalue()
        put_state(1000)
        found = TOKEN_RE.findall(run(["approve"])[1])
        if not found:
            return ["no-token"]
        token = found[0]
        put_state(2000)
        written = self.file_bytes(state_path)
        problems = []
        if run(["approve", "--confirm", token])[0] == 0 or self.file_bytes(state_path) != written:
            problems.append("state-changed-after-the-token")
        return problems

    def history_race(self, module):
        """Si HISTORY.md cambia despues de mostrar la huella (la version base cambia), la huella no vale y no se escribe nada (lista de fallos)."""
        proj = os.path.join(self.tmp, "hist-%d" % len(os.listdir(self.tmp)))
        area = os.path.join(proj, "docs", "product")
        os.makedirs(os.path.join(proj, ".git"))
        os.makedirs(area)
        with open(os.path.join(area, "PRD.md"), "wb") as f:
            f.write(pr.prd_text().encode("utf-8"))

        def run(args):
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = module.main(["--target", self.target, "--cwd", proj, "prd"] + list(args))
            return code, out.getvalue(), err.getvalue()
        token = TOKEN_RE.findall(run(["approve"])[1])[0]
        with open(os.path.join(proj, "HISTORY.md"), "wb") as f:
            f.write(b"# Historial\n\n## [Sin publicar]\n\n## [1.2.0] - 2026-01-01\n")
        problems = []
        if run(["approve", "--confirm", token])[0] == 0 or os.path.exists(os.path.join(area, "product.json")):
            problems.append("history-changed-after-the-token")
        return problems

    def race(self, module):
        """Si el PRD cambia entre la primera lectura y la de justo antes de escribir, no se escribe nada (lista de fallos)."""
        proj = os.path.join(self.tmp, "race-%d" % len(os.listdir(self.tmp)))
        area = os.path.join(proj, "docs", "product")
        os.makedirs(os.path.join(proj, ".git"))
        os.makedirs(area)

        def put(text):
            with open(os.path.join(area, "PRD.md"), "wb") as f:
                f.write(text.encode("utf-8"))

        def run(args):
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = module.main(["--target", self.target, "--cwd", proj, "prd"] + list(args))
            return code, out.getvalue(), err.getvalue()
        put(pr.prd_text())
        token = TOKEN_RE.findall(run(["approve"])[1])[0]
        real = module._prd_load
        calls = []

        def edited_before_the_second_read(root):
            calls.append(1)
            if len(calls) == 2:
                put(pr.prd_text(fr=("FR-01", "FR-09")))
            return real(root)
        module._prd_load = edited_before_the_second_read
        try:
            code = run(["approve", "--confirm", token])[0]
        finally:
            module._prd_load = real
        problems = []
        if len(calls) != 2:
            problems.append("no-second-read")
        if code == 0 or os.path.exists(os.path.join(area, "product.json")):
            problems.append("wrote-after-the-change")
        return problems

    def test_the_second_read_is_real(self):
        self.assertEqual(self.race(sl_cli), [])


if __name__ == "__main__":
    unittest.main()
