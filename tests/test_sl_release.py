"""Pruebas de `sl_cli release` (Fase 13B, T2; solo biblioteca estandar).

Casos B1, B2, B4 y B14 del plan docs/plans/2026-12-10-fase13b-release-y-agentes.md (3.2, 3.3 y 3.12): `release` (estado, solo lectura),
`release init NOMBRE-DE-RAMA`, `release cut (major|minor|patch)` y `release remote NOMBRE` (los tres en dos pasos con huella de dominios
`release-init`, `release` y `release-remote`), la accion `release` de `sl_product.next_state`, la comprobacion de HISTORY.md, el alta de
`release` en el lanzador y los verificadores estaticos con mutantes ejecutados y el hook de eventos del interprete.
`release notes` es de la T3 y todavia no existe.
Cada prueba usa carpetas temporales con HOME y USERPROFILE temporales y nunca toca ~/.claude ni este repositorio como proyecto.
El archivo es ASCII y no lleva ningun nombre de agente como literal (esta en PARAMETRIZED de tests/test_rename.py).
"""

import ast
import contextlib
import io
import json
import os
import re
import subprocess
import sys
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
import test_sl_backlog as tb  # noqa: E402
import test_sl_cli as tc  # noqa: E402
import test_sl_launcher as tl  # noqa: E402
import test_sl_prd as tp  # noqa: E402

SCRIPT = tc.SCRIPT
TOKEN_RE = tb.TOKEN_RE
ZERO = tb.ZERO
NOW = "2026-12-16T10:00:00Z"
TODAY = "2026-12-16"
SECRET = "SECRETVALUE"


def history_text(new="1.1.0", date=TODAY, older=("1.0.0",), unreleased=True):
    """Un HISTORY.md valido para publicar `new`: `[Sin publicar]` arriba, la seccion nueva y las anteriores."""
    out = ["# Historial", ""]
    if unreleased:
        out += ["## [Sin publicar]", "", "### Pendiente", "", "- nada", ""]
    if new is not None:
        out += ["## [%s] - %s" % (new, date), "", "- cambio nuevo", ""]
    for version in older:
        out += ["## [%s] - 2026-11-01" % version, "", "- antes", ""]
    return "\n".join(out)


def done_entry(slug="a", ident="s1-c01-a", release=None):
    return {"slug": slug, "state": "done", "sprint": None, "points": 3, "id": ident, "intervals": [], "measure": None,
            "release": release}


def backlog_entry(slug):
    return {"slug": slug, "state": "backlog", "sprint": None, "points": None, "id": None, "intervals": [], "measure": None,
            "release": None}


class RBase(tb.Base):
    """Un proyecto con repositorio vacio, un destino global y un HOME senuelo; HISTORY.md y product.json a gusto de cada prueba."""

    def setUp(self):
        super().setUp()
        self.history = os.path.join(self.proj, "HISTORY.md")

    # -- contenido --
    def put_history(self, text, crlf=False, bom=False):
        data = text.replace("\n", "\r\n") if crlf else text
        raw = data.encode("utf-8")
        if bom:
            raw = b"\xef\xbb\xbf" + raw
        with open(self.history, "wb") as f:
            f.write(raw)

    def product(self, version="1.0.0", branch="main", remote=None, cards=None, releases=(), sprints=(), titles=True):
        """product.json sin PRD, con `cards` (por defecto c01 terminada y c02 en backlog), la version y la rama dadas."""
        state = pr.state_dict()
        state["prd"] = None
        state["version"] = version
        state["config"]["integration_branch"] = branch
        if remote is not None:
            state["config"]["remote"] = remote
        state["cards"] = {"c01": done_entry(), "c02": backlog_entry("b")} if cards is None else dict(cards)
        state["releases"] = [dict(r) for r in releases]
        state["sprints"] = [dict(s) for s in sprints]
        self.assertEqual(sp.validate_state(state), [])
        self.put_state(state)
        if titles:
            for key, e in state["cards"].items():
                self.put_card(key, e["slug"], title="Title " + key)
        return state

    def snap(self):
        return self.snapshot()

    def read_history_bytes(self):
        with open(self.history, "rb") as f:
            return f.read()

    # -- ejecucion --
    def rcli(self, *args, cwd="proj"):
        full = ["--target", self.target]
        value = self.proj if cwd == "proj" else cwd
        if value is not None:
            full += ["--cwd", value]
        return tc.run(full + ["release"] + list(args), cwd=self.work, home=self.home)

    def rtoken(self, *args):
        code, out, err = self.rcli(*args)
        self.assertEqual((code, err), (0, ""), out)
        found = TOKEN_RE.findall(out)
        self.assertEqual(len(found), 1, out)
        return found[0]

    def rin(self, args, now=NOW, proj=None):
        """En proceso (para fijar el reloj): (codigo, stdout, stderr)."""
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), mock.patch.object(sl_cli, "_utc_now", lambda: now):
            code = sl_cli.main(["--target", self.target, "--cwd", proj or self.proj, "release"] + list(args))
        return code, out.getvalue(), err.getvalue()

    def raudit(self, args):
        wrapper = os.path.join(self.tmp, "audit_wrapper.py")
        tc.write(wrapper, tc.AUDIT_WRAPPER)
        env = dict(os.environ)
        env["HOME"] = self.home
        env["USERPROFILE"] = self.home
        full = ["--target", self.target, "--cwd", self.proj, "release"] + list(args)
        proc = subprocess.run([sys.executable, "-I", "-B", wrapper, SCRIPT] + full, cwd=self.work, env=env,
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120)
        lines = proc.stderr.decode("utf-8").splitlines()
        marks = [l for l in lines if l.startswith(tc.AUDIT_MARK)]
        self.assertEqual(len(marks), 1, lines)
        return proc.returncode, proc.stdout.decode("utf-8"), json.loads(marks[0][len(tc.AUDIT_MARK):])

    def lines(self, *args):
        code, out, err = self.rcli(*args)
        self.assertEqual((code, err), (0, ""), out)
        return out.splitlines()


# ---------------------------------------------------------------------------------------------------------------
# funciones puras de sl_product (T2): next_version y la accion `release`
# ---------------------------------------------------------------------------------------------------------------

class B1Pure(unittest.TestCase):
    def test_next_version_matches_the_reference(self):
        cases = ["0.0.0", "0.9.9", "1.0.0", "1.2.3", "9.99.999", "999999999.0.0", "0.999999999.0", "0.0.999999999",
                 "999999999.999999999.999999999"]
        for version in cases:
            for bump in pr.BUMPS:
                expected = pr.ref_next_version(version, bump)
                if expected is None:
                    with self.assertRaises(sp.ProductError) as caught:
                        sp.next_version(version, bump)
                    self.assertEqual(caught.exception.reason, "bad_version", (version, bump))
                else:
                    self.assertEqual(sp.next_version(version, bump), expected, (version, bump))

    def test_next_version_refuses_bad_input(self):
        for version, bump in (("1.2", "patch"), ("v1.0.0", "patch"), (None, "patch"), ("1.0.0", "Patch"), ("1.0.0", "x"),
                              ("1.0.0", None), ("1.0.0", ""), ("1.0.0", "patch\n"), ("01.0.0", "minor")):
            with self.subTest(version=version, bump=bump):
                with self.assertRaises(sp.ProductError) as caught:
                    sp.next_version(version, bump)
                self.assertEqual(caught.exception.reason, "bad_value")

    def state(self, **over):
        state = pr.state_dict()
        state["prd"] = None
        state["version"] = over.pop("version", "1.0.0")
        state["config"]["integration_branch"] = "main"
        state["cards"] = over.pop("cards", {"c01": done_entry(), "c02": backlog_entry("b"),
                                           "c10": done_entry("j", "s1-c10-j")})
        state["releases"] = over.pop("releases", [])
        return state

    def test_release_matches_the_reference_for_each_bump(self):
        for bump in pr.BUMPS:
            state = self.state()
            before = json.dumps(state, sort_keys=True)
            new = sp.next_state(state, "release", to=bump, now=NOW)
            self.assertEqual(new, pr.ref_release(state, bump, TODAY), bump)
            self.assertEqual(json.dumps(state, sort_keys=True), before, "el estado de entrada no se muta")
            self.assertEqual(new["releases"][-1]["cards"], ["c01", "c10"])
            self.assertEqual(new["cards"]["c01"]["release"], new["version"])
            self.assertIsNone(new["cards"]["c02"]["release"])
            self.assertEqual(sp.validate_state(new), [])

    def test_release_keeps_cards_of_earlier_releases_and_orders_keys_by_number(self):
        cards = {"c99": done_entry("x", "s1-c99-x"), "c100": done_entry("y", "s1-c100-y"),
                 "c01": done_entry("a", "s1-c01-a", release="1.0.0")}
        state = self.state(cards=cards, releases=[{"version": "1.0.0", "date": "2026-11-01", "cards": ["c01"]}])
        new = sp.next_state(state, "release", to="minor", now=NOW)
        self.assertEqual(new["releases"][-1], {"version": "1.1.0", "date": TODAY, "cards": ["c99", "c100"]})
        self.assertEqual(new["cards"]["c01"]["release"], "1.0.0")
        self.assertEqual(len(new["releases"]), 2)

    def test_release_with_no_card_is_allowed(self):
        state = self.state(cards={"c02": backlog_entry("b")})
        new = sp.next_state(state, "release", to="patch", now=NOW)
        self.assertEqual(new["releases"], [{"version": "1.0.1", "date": TODAY, "cards": []}])

    def test_release_refuses_bad_arguments_and_overflow(self):
        state = self.state()
        for kwargs in ({"to": "x", "now": NOW}, {"to": None, "now": NOW}, {"now": NOW}, {"to": "minor", "now": None},
                       {"to": "minor", "now": "2026-12-16"}, {"to": "minor", "now": "2026-13-16T10:00:00Z"}, {"to": "minor"}):
            with self.subTest(kwargs=kwargs):
                with self.assertRaises(sp.ProductError):
                    sp.next_state(state, "release", **kwargs)
        top = self.state(version="999999999.0.0")
        with self.assertRaises(sp.ProductError) as caught:
            sp.next_state(top, "release", to="major", now=NOW)
        self.assertEqual(caught.exception.reason, "bad_version")

    def test_release_is_a_known_action(self):
        self.assertIn("release", sp._ACTIONS)


# ---------------------------------------------------------------------------------------------------------------
# B1: release (estado)
# ---------------------------------------------------------------------------------------------------------------

class B1Status(RBase):
    def test_without_product_json_says_absent_with_the_base_and_the_default_remote(self):
        lines = self.lines()
        self.assertEqual(lines[0], "Alcance: proyecto " + sl_cli.visible_escapes(self.proj))
        self.assertEqual(lines[1:], ["Estado del producto: ausente", "Version base: 0.0.0", "Remoto: origin (por defecto)"])

    def test_the_base_comes_from_history_by_numbers(self):
        for text, expected in (("# H\n\n## [Sin publicar]\n", "0.0.0"), ("## [1.2.0] - 2026-01-01\n", "1.2.0"),
                               ("## [1.2.0]\n## [0.9.0]\n## [10.0.0]\n## [1.10.0]\n## [Sin publicar]\n## [1.2]\n", "10.0.0"),
                               ("## [2.0.0] - 2026-01-01\n## [1.9.9]\n", "2.0.0"), ("## [01.0.0]\n## [x]\n", "0.0.0")):
            with self.subTest(text=text):
                self.put_history(text)
                self.assertEqual(self.lines()[2], "Version base: " + expected)
                self.assertEqual(pr.ref_base_version(text), expected)

    def test_with_product_json_prints_the_state_and_the_done_cards_without_release(self):
        self.product(cards={"c01": done_entry(), "c02": backlog_entry("b"), "c03": done_entry("c", "s1-c03-c", release="1.0.0"),
                            "c04": done_entry("d", "s1-c04-d")},
                     releases=[{"version": "1.0.0", "date": "2026-11-01", "cards": ["c03"]}])
        lines = self.lines()
        self.assertEqual(lines[1:7], ["Version: 1.0.0", "Ultima version: 1.0.0", "Rama de integracion: main",
                                       "Remoto: origin (por defecto)", "Sprint abierto: no", "Tarjetas sin release: 2"])
        self.assertEqual(lines[7:], ["Tarjeta: c01 s1-c01-a", "| Title c01", "Tarjeta: c04 s1-c04-d", "| Title c04"])

    def test_no_releases_and_no_branch_and_a_fixed_remote(self):
        self.product(branch=None, remote="fork", cards={"c02": backlog_entry("b")})
        lines = self.lines()
        self.assertEqual(lines[1:7], ["Version: 1.0.0", "Ultima version: ninguna", "Rama de integracion: sin fijar",
                                       "Remoto: fork (fijado en product.json)", "Sprint abierto: no", "Tarjetas sin release: 0"])
        self.assertEqual(len(lines), 7)

    def test_an_open_sprint_is_reported(self):
        sprint = pr.sprint_dict(n=2, state="open", started="2026-12-10T10:00:00Z", committed=["c05"], points_committed=3,
                                budget_tokens=1000, measured_tokens=0)
        cards = {"c01": done_entry(), "c05": {"slug": "e", "state": "todo", "sprint": 2, "points": 3, "id": None, "intervals": [],
                                               "measure": None, "release": None}}
        self.product(cards=cards, sprints=[sprint])
        self.assertIn("Sprint abierto: si", self.lines())

    def test_a_title_never_leaves_the_prefix_and_a_bad_card_file_is_reported(self):
        self.product(titles=False)
        self.put_card("c01", "a", title="T " + SECRET)
        out = "\n".join(self.lines())
        self.assertIn("| T " + SECRET, out)
        self.assertEqual([l for l in out.splitlines() if SECRET in l], ["| T " + SECRET])
        os.remove(self.card_path("c01", "a"))
        out = "\n".join(self.lines())
        self.assertIn("Tarjeta: c01 s1-c01-a", out)
        self.assertNotIn(SECRET, out)

    def test_status_writes_nothing_and_launches_nothing(self):
        self.product()
        self.put_history(history_text())
        before = self.snap()
        code, out, events = self.raudit([])
        self.assertEqual(code, 0, out)
        self.assertEqual(tc.split_native(events)[0], [])
        self.assertEqual(self.snap(), before)

    def test_an_invalid_product_json_is_exit_1(self):
        os.makedirs(self.area, exist_ok=True)
        with open(self.state_path, "wb") as f:
            f.write(b"{}")
        code, out, err = self.rcli()
        self.assertEqual(code, 1, out)
        self.assertIn("product.json", err)

    def test_a_remote_in_product_json_does_not_leak_a_url_and_git_is_never_read(self):
        self.product(remote="fork")
        os.makedirs(os.path.join(self.proj, ".git"), exist_ok=True)
        tc.write(os.path.join(self.proj, ".git", "config"), '[remote "fork"]\n\turl = https://example.invalid/' + SECRET + '\n')
        code, out, err = self.rcli()
        self.assertEqual(code, 0, err)
        self.assertNotIn(SECRET, out + err)
        self.assertNotIn("http", out + err)


# ---------------------------------------------------------------------------------------------------------------
# B1: release init
# ---------------------------------------------------------------------------------------------------------------

class B1Init(RBase):
    def test_preview_writes_nothing_and_gives_a_token(self):
        self.put_history(history_text("1.0.0", older=()))
        before = self.snap()
        code, out, err = self.rcli("init", "main")
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn("Version base: 1.0.0", out.splitlines())
        self.assertIn("Rama de integracion: main", out.splitlines())
        self.assertIn("Se guardaria: docs/product/product.json (se creara)", out.splitlines())
        self.assertEqual(len(TOKEN_RE.findall(out)), 1)
        self.assertEqual(self.snap(), before)
        self.assertFalse(os.path.exists(self.state_path))

    def test_confirm_creates_a_release_only_product_json_without_remote(self):
        self.put_history(history_text("1.0.0", older=("0.9.0",)))
        token = self.rtoken("init", "feat/x")
        code, out, err = self.rcli("init", "feat/x", "--confirm", token)
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn("Guardado: docs/product/product.json", out.splitlines())
        state = self.read_state()
        self.assertEqual(sp.validate_state(state), [])
        self.assertEqual((state["version"], state["prd"], state["cards"], state["sprints"], state["releases"]),
                         ("1.0.0", None, {}, [], []))
        self.assertEqual(state["config"], {"budget_tokens": None, "cap_days": None, "integration_branch": "feat/x"})
        self.assertNotIn("remote", state["config"])
        expected = sp.initial_state()
        expected["version"] = "1.0.0"
        expected["config"]["integration_branch"] = "feat/x"
        self.assertEqual(self.file_bytes(self.state_path), sp.serialize_state(expected).encode("ascii"))

    def test_without_history_the_base_is_zero(self):
        token = self.rtoken("init", "main")
        self.assertEqual(self.rcli("init", "main", "--confirm", token)[0], 0)
        self.assertEqual(self.read_state()["version"], "0.0.0")

    def test_an_existing_product_json_is_exit_1_and_stays_byte_for_byte(self):
        self.product()
        before = self.snap()
        for args in (["init", "main"], ["init", "main", "--confirm", ZERO]):
            code, out, err = self.rcli(*args)
            self.assertEqual(code, 1, out)
            self.assertIn(sl_cli.MSG_RELEASE_INIT_EXISTS, err)
        self.assertEqual(self.snap(), before)

    def test_a_bad_branch_or_a_missing_one_is_exit_2(self):
        before = self.snap()
        for branch in pr.BRANCHES_INVALID[:30]:
            if not branch or branch.startswith("-") or " " in branch or "\n" in branch or len(branch) > 64:
                continue   # no llegan al argumento (el lanzador o argparse los frenan antes)
            code, out, err = self.rcli("init", branch)
            self.assertEqual((code, out), (2, ""), branch)
        for args in (["init"], ["init", "-"], ["init", "main", "extra"]):
            code, out, err = self.rcli(*args)
            self.assertEqual((code, out), (2, ""), args)
        self.assertEqual(self.snap(), before)

    def test_a_valid_branch_is_accepted(self):
        for branch in pr.BRANCHES_VALID[:8]:
            code, out, err = self.rcli("init", branch)
            self.assertEqual((code, err), (0, ""), branch)

    def test_a_wrong_stale_or_foreign_token_writes_nothing(self):
        self.put_history(history_text("1.0.0", older=()))
        token = self.rtoken("init", "main")
        self.put_history(history_text("1.1.0", older=("1.0.0",)))   # la base cambia: 1.0.0 -> 1.1.0
        before = self.snap()
        for given in (ZERO, token):
            code, out, err = self.rcli("init", "main", "--confirm", given)
            self.assertEqual(code, 1, out)
            self.assertIn("el plan cambio desde que se mostro", err)
        other_branch = self.rtoken("init", "develop")
        self.assertEqual(self.rcli("init", "main", "--confirm", other_branch)[0], 1)
        self.assertEqual(self.snap(), before)

    def test_tokens_of_other_domains_do_not_confirm_init(self):
        self.put_history(history_text("1.0.0", older=()))
        init_token = self.rtoken("init", "main")
        self.assertEqual(self.rcli("init", "main", "--confirm", init_token)[0], 0)
        # con product.json ya creado salen los tokens de cut y remote: ninguno confirma un init (ademas init se niega)
        self.product(version="1.0.0")
        cut_token = self.rtoken("cut", "minor") if self.history_ready("1.1.0") else None
        remote_token = self.rtoken("remote", "fork")
        os.remove(self.state_path)
        before = self.snap()
        for given in (cut_token, remote_token):
            self.assertEqual(self.rcli("init", "main", "--confirm", given)[0], 1)
        self.assertFalse(os.path.exists(self.state_path))
        self.assertEqual(self.snap(), before)

    def history_ready(self, new):
        self.put_history(history_text(new, older=("1.0.0",)))
        return True

    def test_a_history_that_cannot_be_read_is_exit_1(self):
        self.put_history(history_text())
        with open(self.history, "ab") as f:
            f.write(b"\xff\xfe")
        code, out, err = self.rcli("init", "main")
        self.assertEqual(code, 1, out)
        self.assertFalse(os.path.exists(self.state_path))

    def test_the_events_of_a_confirmed_init_are_one_temporary_and_its_publication(self):
        self.put_history(history_text("1.0.0", older=()))
        token = self.rtoken("init", "main")
        code, out, events = self.raudit(["init", "main", "--confirm", token])
        self.assertEqual(code, 0, out)
        events, native = tc.split_native(events)
        names = [e[0] for e in events]
        self.assertEqual(names[-1], "os.rename", events)
        self.assertEqual(os.path.basename(events[-1][2]), "product.json")
        self.assertNotIn("subprocess.Popen", names)
        self.assertEqual(native, [])


# ---------------------------------------------------------------------------------------------------------------
# B1: release cut
# ---------------------------------------------------------------------------------------------------------------

class B1Cut(RBase):
    def ready(self, new="1.1.0", version="1.0.0", **kwargs):
        self.product(version=version, **kwargs)
        self.put_history(history_text(new, older=(version,) if version != "0.0.0" else ()))

    def test_the_preview_of_each_bump_from_zero_and_from_one(self):
        for version, bump, new in (("0.0.0", "major", "1.0.0"), ("0.0.0", "minor", "0.1.0"), ("0.0.0", "patch", "0.0.1"),
                                   ("1.0.0", "major", "2.0.0"), ("1.2.3", "minor", "1.3.0"), ("1.2.3", "patch", "1.2.4")):
            with self.subTest(version=version, bump=bump):
                self.ready(new=new, version=version)
                self.product(version=version)
                lines = self.lines("cut", bump)
                self.assertIn("Version: %s -> %s" % (version, new), lines)
                self.assertIn("Etiqueta: v" + new, lines)
                self.assertIn("Notas: listas", lines)
                self.assertEqual(len(TOKEN_RE.findall("\n".join(lines))), 1)
                self.assertIn("Se guardaria: docs/product/product.json (se actualizara)", lines)

    def test_the_preview_lists_the_cards_and_the_date_and_writes_nothing(self):
        self.ready()
        before = self.snap()
        code, out, err = self.rin(["cut", "minor"])
        self.assertEqual((code, err), (0, ""), out)
        lines = out.splitlines()
        self.assertIn("Fecha: " + TODAY, lines)
        self.assertIn("Tarjetas incluidas: 1", lines)
        self.assertIn("Tarjeta: c01 s1-c01-a", lines)
        self.assertIn("| Title c01", lines)
        self.assertEqual(self.snap(), before)

    def test_notes_missing_gives_no_token_and_exit_0(self):
        self.product()
        self.put_history(history_text(None))
        code, out, err = self.rcli("cut", "minor")
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn("Notas: faltan", out.splitlines())
        self.assertIn("Version: 1.0.0 -> 1.1.0", out.splitlines())
        self.assertEqual(TOKEN_RE.findall(out), [])
        self.assertNotIn("Huella", out)

    def test_overflow_is_exit_1(self):
        self.ready(new="1.0.0", version="999999999.0.0")
        before = self.snap()
        code, out, err = self.rcli("cut", "major")
        self.assertEqual(code, 1, out)
        self.assertEqual(TOKEN_RE.findall(out), [])
        self.assertEqual(self.snap(), before)

    def test_cut_needs_product_json_and_an_integration_branch(self):
        self.put_history(history_text())
        code, out, err = self.rcli("cut", "minor")
        self.assertEqual(code, 1, out)
        self.assertIn(sl_cli.MSG_RELEASE_NO_STATE, err)
        self.product(branch=None)
        before = self.snap()
        for args in (["cut", "minor"], ["cut", "minor", "--confirm", ZERO]):
            code, out, err = self.rcli(*args)
            self.assertEqual(code, 1, out)
            self.assertIn(sl_cli.MSG_RELEASE_NO_BRANCH, err)
            self.assertEqual(TOKEN_RE.findall(out), [])
        self.assertEqual(self.snap(), before)

    def test_confirm_writes_only_product_json_with_the_new_version_the_release_and_the_cards(self):
        self.ready()
        state = self.read_state()
        history_before = self.read_history_bytes()
        card_before = self.file_bytes(self.card_path("c01", "a"))
        code, out, err = self.rin(["cut", "minor"])
        token = TOKEN_RE.findall(out)[0]
        code, out, err = self.rin(["cut", "minor", "--confirm", token])
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn("Guardado: docs/product/product.json", out.splitlines())
        new = self.read_state()
        self.assertEqual(new, pr.ref_release(state, "minor", TODAY))
        self.assertEqual(new["version"], "1.1.0")
        self.assertEqual(new["releases"], [{"version": "1.1.0", "date": TODAY, "cards": ["c01"]}])
        self.assertEqual(new["cards"]["c01"]["release"], "1.1.0")
        self.assertIsNone(new["cards"]["c02"]["release"])
        self.assertEqual(self.read_history_bytes(), history_before)
        self.assertEqual(self.file_bytes(self.card_path("c01", "a")), card_before)

    def test_the_token_needs_the_same_bump_history_and_product_json(self):
        self.ready()
        token = self.rtoken("cut", "minor")
        # otro salto (con el historial que ese salto necesita)
        self.put_history(history_text("1.0.1"))
        other = self.rtoken("cut", "patch")
        self.assertNotEqual(other, token)
        self.assertEqual(self.rcli("cut", "patch", "--confirm", token)[0], 1)
        self.assertEqual(self.read_state()["version"], "1.0.0")
        # el historial cambia tras la vista previa
        self.put_history(history_text("1.1.0"))
        token = self.rtoken("cut", "minor")
        self.put_history(history_text("1.1.0") + "\n- una linea mas\n")
        code, out, err = self.rcli("cut", "minor", "--confirm", token)
        self.assertEqual(code, 1, out)
        self.assertIn("el plan cambio desde que se mostro", err)
        self.assertEqual(self.read_state()["version"], "1.0.0")
        # product.json cambia tras la vista previa
        token = self.rtoken("cut", "minor")
        state = self.read_state()
        state["cards"]["c02"]["slug"] = "bb"
        self.put_state(state)
        self.assertEqual(self.rcli("cut", "minor", "--confirm", token)[0], 1)
        self.assertEqual(self.read_state()["version"], "1.0.0")

    def test_tokens_of_other_domains_or_old_ones_do_not_confirm_a_cut(self):
        self.ready()
        remote_token = self.rtoken("remote", "fork")
        before = self.snap()
        for given in (ZERO, remote_token, "f" * 12):
            code, out, err = self.rcli("cut", "minor", "--confirm", given)
            self.assertEqual(code, 1, out)
        self.assertEqual(self.snap(), before)

    def test_confirm_with_notes_not_ready_is_exit_1_and_writes_nothing(self):
        self.product()
        self.put_history(history_text(None))
        before = self.snap()
        for given in (ZERO,):
            code, out, err = self.rcli("cut", "minor", "--confirm", given)
            self.assertEqual(code, 1, out)
            self.assertIn(sl_cli.MSG_RELEASE_NOTES_NOT_READY, err)
        self.assertEqual(self.snap(), before)

    def test_an_open_sprint_warns_and_goes_on(self):
        sprint = pr.sprint_dict(n=2, state="open", started="2026-12-10T10:00:00Z", committed=["c05"], points_committed=3,
                                budget_tokens=1000, measured_tokens=0)
        cards = {"c01": done_entry(), "c05": {"slug": "e", "state": "todo", "sprint": 2, "points": 3, "id": None, "intervals": [],
                                               "measure": None, "release": None}}
        self.product(cards=cards, sprints=[sprint])
        self.put_history(history_text())
        code, out, err = self.rcli("cut", "minor")
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn(sl_cli.MSG_RELEASE_OPEN_SPRINT % 2, out.splitlines())
        token = TOKEN_RE.findall(out)[0]
        code, out, err = self.rcli("cut", "minor", "--confirm", token)
        self.assertEqual((code, err), (0, ""), out)
        new = self.read_state()
        self.assertEqual(new["version"], "1.1.0")
        self.assertEqual(new["cards"]["c05"]["state"], "todo")
        self.assertEqual(new["sprints"][0]["state"], "open")

    def test_a_release_with_no_new_card_is_allowed(self):
        self.ready(cards={"c02": backlog_entry("b")})
        token = self.rtoken("cut", "minor")
        self.assertEqual(self.rcli("cut", "minor", "--confirm", token)[0], 0)
        self.assertEqual(self.read_state()["releases"][0]["cards"], [])

    def test_a_second_release_leaves_the_first_alone(self):
        self.ready()
        self.assertEqual(self.rcli("cut", "minor", "--confirm", self.rtoken("cut", "minor"))[0], 0)
        state = self.read_state()
        state["cards"]["c03"] = done_entry("c", "s1-c03-c")
        self.put_state(state)
        self.put_card("c03", "c", title="Title c03")
        self.put_history(history_text("1.1.1", older=("1.1.0", "1.0.0")))
        self.assertEqual(self.rcli("cut", "patch", "--confirm", self.rtoken("cut", "patch"))[0], 0)
        new = self.read_state()
        self.assertEqual([r["version"] for r in new["releases"]], ["1.1.0", "1.1.1"])
        self.assertEqual(new["releases"][0]["cards"], ["c01"])
        self.assertEqual(new["releases"][1]["cards"], ["c03"])
        self.assertEqual(new["cards"]["c01"]["release"], "1.1.0")

    def test_the_events_of_a_confirmed_cut_are_one_temporary_and_its_publication(self):
        self.ready()
        token = self.rtoken("cut", "minor")
        code, out, events = self.raudit(["cut", "minor", "--confirm", token])
        self.assertEqual(code, 0, out)
        events, native = tc.split_native(events)
        self.assertEqual([e[0] for e in events], ["open", "os.rename"], events)
        self.assertEqual(os.path.basename(events[1][2]), "product.json")
        self.assertEqual(native, [])

    def test_the_preview_and_the_refusals_produce_no_write_event(self):
        self.ready()
        for args in (["cut", "minor"], ["cut", "minor", "--confirm", ZERO]):
            code, out, events = self.raudit(args)
            self.assertEqual(tc.split_native(events)[0], [], args)

    def test_a_failed_write_prints_the_fixed_message_and_exit_1(self):
        self.ready()
        token = self.rtoken("cut", "minor")
        with mock.patch.object(sp, "write_area_file", side_effect=sp.ProductError("io_changed")):
            code, out, err = self.rin(["cut", "minor", "--confirm", token])
        self.assertEqual(code, 1)
        self.assertIn("product.json", err)
        self.assertEqual(self.read_state()["version"], "1.0.0")


class B1Fixes(RBase):
    """Correcciones de la revision de T2: tarjeta con release no se reabre, fecha en la huella y monotona, mensaje con la orden
    completa, titulo desde el slug del estado y `[Sin publicar]` exacta."""

    def open_state(self):
        sprint = pr.sprint_dict(n=2, state="open", started="2026-12-10T10:00:00Z", committed=["c05"], points_committed=3,
                                budget_tokens=1000, measured_tokens=0)
        card = {"slug": "e", "state": "done", "sprint": 2, "points": 3, "id": "s2-c05-e",
                "intervals": [["2026-12-11T10:00:00Z", "2026-12-11T11:00:00Z"]], "measure": None, "release": None}
        state = pr.state_dict()
        state["prd"] = None
        state["config"]["integration_branch"] = "main"
        state["cards"] = {"c05": card}
        state["sprints"] = [sprint]
        self.assertEqual(sp.validate_state(state), [])
        return state

    def test_a_released_card_is_not_reopened(self):
        state = self.open_state()
        released = sp.next_state(state, "release", to="minor", now="2026-12-16T10:00:00Z")
        self.assertEqual(released["cards"]["c05"]["release"], "0.1.0")
        for to in ("todo", "doing", "done"):
            with self.subTest(to=to):
                with self.assertRaises(sp.ProductError) as caught:
                    sp.next_state(released, "move", key="c05", to=to, now="2026-12-17T10:00:00Z", deps={"c05": []},
                                  budget_exhausted=False, cap_expired=False)
                self.assertEqual(caught.exception.reason, "released")
        self.assertIn("released", sp.REASONS)

    def test_a_card_without_release_is_not_refused_for_that_reason(self):
        state = self.open_state()
        try:
            sp.next_state(state, "move", key="c05", to="todo", now="2026-12-17T10:00:00Z", deps={"c05": []},
                          budget_exhausted=False, cap_expired=False)
        except sp.ProductError as exc:
            self.assertNotEqual(exc.reason, "released")

    def test_the_release_date_cannot_go_back(self):
        state = pr.state_dict()
        state["prd"] = None
        state["version"] = "1.0.0"
        state["cards"] = {}
        state["releases"] = [{"version": "1.0.0", "date": "2026-12-16", "cards": []}]
        with self.assertRaises(sp.ProductError) as caught:
            sp.next_state(state, "release", to="patch", now="2026-12-15T23:59:59Z")
        self.assertEqual(caught.exception.reason, "release_date")
        for now in ("2026-12-16T00:00:00Z", "2026-12-17T00:00:00Z"):
            self.assertEqual(sp.next_state(state, "release", to="patch", now=now)["releases"][-1]["date"], now[:10])
        self.assertIn("release_date", sp.REASONS)

    def test_the_cli_refuses_a_date_before_the_last_release(self):
        self.product(releases=[{"version": "1.0.0", "date": "2026-12-16", "cards": []}])
        self.put_history(history_text())
        code, out, err = self.rin(["cut", "minor"], now="2026-12-10T10:00:00Z")
        self.assertEqual(code, 1, out)
        self.assertEqual(TOKEN_RE.findall(out), [])

    def test_the_token_depends_on_the_date(self):
        self.product()
        self.put_history(history_text())
        code, out, err = self.rin(["cut", "minor"], now="2026-12-16T23:59:59Z")
        token = TOKEN_RE.findall(out)[0]
        code, out, err = self.rin(["cut", "minor", "--confirm", token], now="2026-12-17T00:00:01Z")
        self.assertEqual(code, 1, out)
        self.assertIn("el plan cambio desde que se mostro", err)
        self.assertEqual(self.read_state()["version"], "1.0.0")

    def test_the_changed_message_carries_the_whole_command(self):
        self.product()
        self.put_history(history_text())
        self.assertIn("/sl-release cut minor", self.rcli("cut", "minor", "--confirm", ZERO)[2])
        self.assertIn("/sl-release remote fork", self.rcli("remote", "fork", "--confirm", ZERO)[2])
        os.remove(self.state_path)
        self.assertIn("/sl-release init main", self.rcli("init", "main", "--confirm", ZERO)[2])

    def test_the_title_comes_from_the_slug_of_the_state_not_from_the_folder(self):
        self.product(titles=False)
        self.put_card("c01", "a", title="Right " + "one")
        self.put_card("c01", "zzz", title="Wrong one")
        out = "\n".join(self.lines())
        self.assertIn("| Right one", out)
        self.assertNotIn("Wrong", out)

    def test_unreleased_must_be_the_whole_exact_line(self):
        for variant in ("## [Sin publicar] extra", "## [Sin publicar] ", "## [Sin publicar]\t"):
            with self.subTest(variant=variant):
                self.product()
                self.put_history(history_text().replace("## [Sin publicar]", variant))
                code, out, err = self.rcli("cut", "minor")
                notes = [l for l in out.splitlines() if l.startswith("Notas:")]
                self.assertEqual(code, 0, out)
                self.assertNotEqual(notes, ["Notas: listas"], variant)
                self.assertEqual(TOKEN_RE.findall(out), [])

    def test_max_bytes_of_the_bounded_reader_is_validated(self):
        import ui_config
        path = os.path.join(self.work, "x.txt")
        tc.write(path, "abc")
        for bad in (0, -1, "5", 1.5, True):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    ui_config.read_bounded_file(path, max_bytes=bad)
        self.assertEqual(ui_config.read_bounded_file(path, max_bytes=2)[1], b"abc"[:3])
        self.assertEqual(ui_config.read_bounded_file(path)[1], b"abc")


# ---------------------------------------------------------------------------------------------------------------
# B2: HISTORY.md
# ---------------------------------------------------------------------------------------------------------------

class B2History(RBase):
    def notes(self, text=None, **kwargs):
        """Las lineas `Notas:` de `release cut minor` sobre 1.0.0 -> 1.1.0 (con un historial dado, en bytes o texto)."""
        self.product()
        if text is not None:
            self.put_history(text, **kwargs)
        code, out, err = self.rcli("cut", "minor")
        return code, [l for l in out.splitlines() if l.startswith("Notas:")], out, err

    def test_a_valid_history_is_ready(self):
        code, notes, out, err = self.notes(history_text())
        self.assertEqual((code, notes), (0, ["Notas: listas"]))

    def test_crlf_and_a_bom_are_tolerated(self):
        for kwargs in ({"crlf": True}, {"bom": True}, {"crlf": True, "bom": True}):
            with self.subTest(kwargs=kwargs):
                code, notes, out, err = self.notes(history_text(), **kwargs)
                self.assertEqual((code, notes), (0, ["Notas: listas"]))

    def test_the_token_does_not_depend_on_crlf(self):
        self.product()
        self.put_history(history_text())
        a = self.rtoken("cut", "minor")
        self.put_history(history_text(), crlf=True)
        self.assertEqual(self.rtoken("cut", "minor"), a)

    def test_each_problem_has_its_fixed_line(self):
        ok_old = ["## [1.0.0] - 2026-11-01"]
        cases = [
            ("no section for the new version", history_text(None), ["Notas: faltan"]),
            ("no unreleased", history_text(unreleased=False), ["Notas: falta [Sin publicar]"]),
            ("two unreleased", history_text() + "\n## [Sin publicar]\n", ["Notas: seccion repetida"]),
            ("the new version twice", history_text() + "\n## [1.1.0] - 2026-12-16\n", ["Notas: seccion repetida"]),
            ("an old version twice", history_text() + "\n## [1.0.0] - 2026-11-02\n", ["Notas: seccion repetida"]),
            ("unreleased after the new version", "# H\n\n## [1.1.0] - 2026-12-16\n\n## [Sin publicar]\n\n" + "\n".join(ok_old) + "\n",
             ["Notas: orden de secciones no valido"]),
            ("a bad date", history_text(date="2026-13-45"), ["Notas: fecha no valida"]),
            ("a title without a date", history_text().replace("## [1.1.0] - 2026-12-16", "## [1.1.0]"), ["Notas: fecha no valida"]),
            ("an equal older version", history_text(older=("1.1.0",)), ["Notas: seccion repetida"]),
            ("a greater older version", history_text(older=("1.0.0", "1.2.0")), ["Notas: version no mayor"]),
            ("a heading that is not semver", history_text(older=("1.0.0", "1.2")), ["Notas: version no valida"]),
            ("a leading zero", history_text(older=("1.0.0", "01.0.0")), ["Notas: version no valida"]),
            ("a bidi char in a title", history_text().replace("## [1.0.0]", "## [1.0.0]\u202e"), ["Notas: titulo con caracteres ocultos"]),
            ("a zero width char in a title", history_text().replace("## [1.1.0]", "## [1.1.\u200b0]"),
             ["Notas: titulo con caracteres ocultos"]),
            ("a control char in a title", history_text().replace("## [1.1.0] - ", "## [1.1.0] -\x07 "),
             ["Notas: titulo con caracteres ocultos"]),
        ]
        for name, text, expected in cases:
            with self.subTest(case=name):
                code, notes, out, err = self.notes(text)
                self.assertEqual(code, 0, out + err)
                self.assertEqual(notes, expected, name)
                self.assertEqual(TOKEN_RE.findall(out), [])
                self.assertNotIn("\u202e", out)
                self.assertNotIn("\u200b", out)

    def test_the_lines_never_echo_the_content(self):
        text = history_text(older=("1.0.0",)).replace("- antes", "- " + SECRET).replace("## [Sin publicar]", "## [Sin publicar]")
        text = text + "\n## [9.9.9] - 2026-01-01 " + SECRET + "\n"
        code, notes, out, err = self.notes(text)
        self.assertEqual(notes, ["Notas: version no mayor"])
        self.assertNotIn(SECRET, out + err)

    def test_an_absent_history_is_exit_0_with_its_line(self):
        code, notes, out, err = self.notes()
        self.assertEqual((code, notes), (0, ["Notas: HISTORY.md ausente"]))
        self.assertEqual(TOKEN_RE.findall(out), [])

    def test_a_history_that_is_too_big_is_exit_1(self):
        self.product()
        with open(self.history, "wb") as f:
            f.write(b"x" * (8 * 1024 * 1024 + 1))
        code, out, err = self.rcli("cut", "minor")
        self.assertEqual(code, 1, out)
        self.assertIn("Notas: HISTORY.md supera 8 MiB", out.splitlines())
        self.assertEqual(TOKEN_RE.findall(out), [])

    def test_a_history_of_exactly_the_limit_is_read(self):
        text = history_text()
        pad = 8 * 1024 * 1024 - len(text.encode("utf-8")) - 1
        self.product()
        self.put_history(text + "\n" + "y" * pad)
        self.assertEqual(os.path.getsize(self.history), 8 * 1024 * 1024)
        code, out, err = self.rcli("cut", "minor")
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn("Notas: listas", out.splitlines())

    def test_not_utf8_is_exit_1(self):
        self.product()
        with open(self.history, "wb") as f:
            f.write(b"## [Sin publicar]\n\xff\xfe\n")
        code, out, err = self.rcli("cut", "minor")
        self.assertEqual(code, 1, out)
        self.assertIn("Notas: HISTORY.md no es UTF-8", out.splitlines())

    def test_a_directory_named_history_is_exit_1(self):
        self.product()
        os.makedirs(self.history)
        code, out, err = self.rcli("cut", "minor")
        self.assertEqual(code, 1, out)
        self.assertIn("Notas: HISTORY.md no es un archivo normal", out.splitlines())

    def test_a_hard_link_and_a_symbolic_link_are_not_read(self):
        self.product()
        real = os.path.join(self.work, "real-history.md")
        tc.write(real, history_text())
        try:
            os.link(real, self.history)
        except (OSError, NotImplementedError, AttributeError) as exc:
            self.skipTest("no se pudo crear el enlace duro: %s" % exc)
        code, out, err = self.rcli("cut", "minor")
        self.assertEqual(code, 1, out)
        self.assertIn("Notas: HISTORY.md es un enlace", " ".join(out.splitlines()))
        os.remove(self.history)
        try:
            os.symlink(real, self.history)
        except (OSError, NotImplementedError, AttributeError) as exc:
            self.skipTest("no se pudo crear el enlace simbolico: %s" % exc)
        code, out, err = self.rcli("cut", "minor")
        self.assertEqual(code, 1, out)
        self.assertIn("Notas: HISTORY.md es un enlace", " ".join(out.splitlines()))
        self.assertEqual(self.read_state()["version"], "1.0.0")

    def test_a_history_problem_with_confirm_is_exit_1_and_writes_nothing(self):
        self.product()
        self.put_history(history_text(None))
        before = self.snap()
        self.assertEqual(self.rcli("cut", "minor", "--confirm", ZERO)[0], 1)
        self.assertEqual(self.snap(), before)

    def test_history_is_never_written(self):
        self.product()
        self.put_history(history_text())
        raw = self.read_history_bytes()
        self.rcli("cut", "minor", "--confirm", self.rtoken("cut", "minor"))
        self.assertEqual(self.read_history_bytes(), raw)


# ---------------------------------------------------------------------------------------------------------------
# B14: release remote
# ---------------------------------------------------------------------------------------------------------------

class B14Remote(RBase):
    def test_the_preview_shows_the_change_and_a_token_and_writes_nothing(self):
        self.product()
        before = self.snap()
        code, out, err = self.rcli("remote", "fork")
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn("Remoto: origin -> fork", out.splitlines())
        self.assertIn("Se guardaria: docs/product/product.json (se actualizara)", out.splitlines())
        self.assertEqual(len(TOKEN_RE.findall(out)), 1)
        self.assertEqual(self.snap(), before)

    def test_confirm_writes_only_the_remote_with_the_function_of_the_13a(self):
        state = self.product()
        token = self.rtoken("remote", "fork")
        code, out, err = self.rcli("remote", "fork", "--confirm", token)
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn("Guardado: docs/product/product.json", out.splitlines())
        new = self.read_state()
        self.assertEqual(new, sp.next_state(state, "set_remote", value="fork"))
        self.assertEqual(new["config"]["remote"], "fork")
        self.assertEqual(sp.effective_remote(new), "fork")

    def test_origin_removes_the_key_and_the_same_value_is_no_change(self):
        self.product(remote="fork")
        self.assertIn("Remoto: fork -> origin", self.lines("remote", "origin"))
        self.assertEqual(self.rcli("remote", "origin", "--confirm", self.rtoken("remote", "origin"))[0], 0)
        self.assertNotIn("remote", self.read_state()["config"])
        # origin sobre origin y fork sobre fork: sin cambios, exit 0, sin huella ni escritura
        before = self.snap()
        code, out, err = self.rcli("remote", "origin")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("Sin cambios", out)
        self.assertEqual(TOKEN_RE.findall(out), [])
        self.product(remote="fork")
        before = self.snap()
        for args in (["remote", "fork"], ["remote", "fork", "--confirm", ZERO]):
            code, out, err = self.rcli(*args)
            self.assertEqual((code, err), (0, ""), args)
            self.assertIn("Sin cambios", out)
            self.assertEqual(TOKEN_RE.findall(out), [])
        self.assertEqual(self.snap(), before)

    def test_invalid_names_are_exit_2_before_reading_anything(self):
        self.product()
        before = self.snap()
        for name in ("Origin", "a/b", "1kb", "0x1f", "1e3", "con", "a.b", "a:b", "_a", "x" * 33, "COM1", "a b", "-", "-x"):
            code, out, err = self.rcli("remote", name)
            self.assertEqual((code, out), (2, ""), name)
        for args in (["remote"], ["remote", "fork", "extra"], ["remote", "fork", "--confirm"]):
            self.assertEqual(self.rcli(*args)[0], 2, args)
        self.assertEqual(self.snap(), before)

    def test_every_valid_name_reaches_the_command(self):
        for name in pr.REMOTES_VALID:
            self.assertIsNone(sl_cli._release_form_problem("remote", name, None), name)
        for name in pr.REMOTES_INVALID:
            if isinstance(name, str) and name != "origin":
                self.assertIsNotNone(sl_cli._release_form_problem("remote", name, None), repr(name))

    def test_stale_foreign_and_wrong_tokens_write_nothing(self):
        self.product()
        token = self.rtoken("remote", "fork")
        other_value = self.rtoken("remote", "publico")
        state = self.read_state()
        state["config"]["budget_tokens"] = 5
        self.put_state(state)
        before = self.snap()
        for given in (ZERO, token, other_value):
            code, out, err = self.rcli("remote", "fork", "--confirm", given)
            self.assertEqual(code, 1, given)
            self.assertIn("el plan cambio desde que se mostro", err)
        self.assertEqual(self.snap(), before)
        # un token de otro dominio (release cut) no confirma un remote
        self.put_history(history_text())
        cut_token = self.rtoken("cut", "minor")
        before = self.snap()
        self.assertEqual(self.rcli("remote", "fork", "--confirm", cut_token)[0], 1)
        self.assertEqual(self.snap(), before)

    def test_without_product_json_it_is_exit_1(self):
        before = self.snap()
        for args in (["remote", "fork"], ["remote", "fork", "--confirm", ZERO]):
            code, out, err = self.rcli(*args)
            self.assertEqual(code, 1, args)
            self.assertIn(sl_cli.MSG_RELEASE_NO_STATE, err)
        self.assertEqual(self.snap(), before)

    def test_the_events_of_a_confirmed_remote_are_one_temporary_and_its_publication(self):
        self.product()
        token = self.rtoken("remote", "fork")
        code, out, events = self.raudit(["remote", "fork", "--confirm", token])
        self.assertEqual(code, 0, out)
        events, native = tc.split_native(events)
        self.assertEqual([e[0] for e in events], ["open", "os.rename"], events)
        self.assertEqual(native, [])

    def test_no_git_dir_is_read_and_no_url_is_printed(self):
        self.product()
        tc.write(os.path.join(self.proj, ".git", "config"), '[remote "fork"]\n\turl = https://example.invalid/' + SECRET + "\n")
        code, out, err = self.rcli("remote", "fork")
        self.assertEqual(code, 0, err)
        self.assertNotIn(SECRET, out + err)


# ---------------------------------------------------------------------------------------------------------------
# B4: gramatica y lanzador
# ---------------------------------------------------------------------------------------------------------------

class B4Grammar(RBase):
    def test_the_forms(self):
        f = sl_cli._release_form_problem
        self.assertIsNone(f(None, None, None))
        self.assertEqual(f(None, "x", None), "usage")
        self.assertEqual(f(None, None, ZERO), "usage")
        self.assertIsNone(f("init", "main", None))
        self.assertIsNone(f("init", "feat/x", ZERO))
        self.assertEqual(f("init", None, None), "usage")
        self.assertIsNotNone(f("init", "card/x", None))
        for bump in ("major", "minor", "patch"):
            self.assertIsNone(f("cut", bump, None))
            self.assertIsNone(f("cut", bump, ZERO))
        for bad in (None, "x", "MAJOR", "1.0.0", "v1.0.0", "-"):
            self.assertEqual(f("cut", bad, None), "usage", bad)
        self.assertIsNone(f("remote", "fork", None))
        self.assertIsNone(f("remote", "origin", ZERO))
        self.assertEqual(f("remote", None, None), "usage")
        self.assertEqual(f("notes", None, None), "usage")   # `notes` es de la T3: aun no existe

    def test_notes_does_not_exist_yet(self):
        code, out, err = self.rcli("notes")
        self.assertEqual((code, out), (2, ""))

    def test_a_version_never_travels_as_a_number(self):
        self.product()
        for args in (["cut", "1.1.0"], ["cut", "v1.1.0"], ["cut", "1"], ["cut", "major", "minor"]):
            self.assertEqual(self.rcli(*args)[0], 2, args)

    def test_confirm_without_a_mode_or_on_a_read_only_form_is_exit_2(self):
        for args in (["--confirm", ZERO], ["--confirm", "zz"], ["cut", "major", "--confirm", "ZZZZZZZZZZZZ"]):
            self.assertEqual(self.rcli(*args)[0], 2, args)

    def test_other_scope_options_are_exit_2(self):
        for args in (["--global"], ["cut", "major", "--global"], ["--inherit"]):
            self.assertEqual(self.rcli(*args)[0], 2, args)

    def test_release_is_in_the_commands_and_the_launcher(self):
        self.assertIn("release", sl_cli.COMMANDS)
        self.assertEqual(len(sl_cli.COMMANDS), 11)
        self.assertEqual(sorted(tl.L.SUBCOMMANDS), sorted(sl_cli.COMMANDS))
        self.assertEqual(len(tl.L.SUBCOMMANDS), 11)

    FORMS = (["release"], ["release", "init", "main"], ["release", "init", "feat/x"], ["release", "init", "main", "--confirm", ZERO],
             ["release", "cut", "major"], ["release", "cut", "patch", "--confirm", ZERO], ["release", "remote", "fork"],
             ["release", "remote", "origin"], ["release", "remote", "fork", "--confirm", ZERO], ["release", "--show-paths"],
             ["release", "cut", "minor", "--show-paths"], ["release", "init", "main", "--show-paths"])

    def test_the_launcher_accepts_every_form(self):
        for args in self.FORMS:
            with self.subTest(args=args):
                self.assertTrue(tl.L.args_valid(list(args)))

    def test_remote_with_confirm_and_show_paths_passes_the_argument_limit_and_is_refused(self):
        args = ["release", "remote", "fork", "--confirm", ZERO, "--show-paths"]
        self.assertEqual(len(args), 6)
        self.assertFalse(tl.L.args_valid(args))
        self.assertEqual(tl.L.MAX_ARGS, 5)
        for bad in (["release", "--target", "x"], ["release", "--cwd", "x"], ["Release"], ["release", "cut", "Major"],
                    ["release", "cut", "major", "--confirm"], ["release", "remote", "a b"], ["release", "remote", "$HOME"]):
            self.assertFalse(tl.L.args_valid(bad), bad)

    def test_every_valid_remote_and_branch_that_the_launcher_accepts_is_a_word_for_the_command(self):
        for name in pr.REMOTES_VALID:
            self.assertTrue(tl.L.args_valid(["release", "remote", name]), name)
        for branch in pr.BRANCHES_VALID:
            self.assertTrue(tl.L.args_valid(["release", "init", branch]), branch)

    def test_no_new_literal_exit_code(self):
        # `CodeTruth` de test_phase8_readme compara el conjunto de codigos literales: release solo usa 0, 1 y 2
        tree = ast.parse(tc.source_text())
        for fn in tree.body:
            if isinstance(fn, ast.FunctionDef) and (fn.name.startswith("_release") or fn.name == "cmd_release"):
                for node in ast.walk(fn):
                    if isinstance(node, ast.Return) and isinstance(node.value, ast.Constant) and type(node.value.value) is int:
                        self.assertIn(node.value.value, (0, 1, 2), fn.name)


class B4Launcher(unittest.TestCase):
    """El lanzador copiado a <destino>/synclayer/launcher.py, con un puntero sintetico al clon REAL y un HOME senuelo."""

    def setUp(self):
        import shutil
        import tempfile
        if tl.L.source_text_problem(ROOT) or tl.L._walk_problem(ROOT):
            self.skipTest("el clon esta bajo un punto de reanalisis")
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="sl-release-launcher-"))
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
        tl.write(os.path.join(self.proj, "HISTORY.md"), history_text("1.0.0", older=()))
        self.state = os.path.join(self.proj, "docs", "product", "product.json")
        self.decoy_before = tl.tree_hash(self.decoy)

    def launch(self, *args):
        env = dict(os.environ)
        env["HOME"] = self.home
        env["USERPROFILE"] = self.home
        proc = subprocess.run([sys.executable, "-I", "-B", self.launcher] + list(args), cwd=self.proj, env=env,
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120)
        return proc.returncode, proc.stdout.decode("utf-8"), proc.stderr.decode("utf-8")

    def test_init_remote_and_cut_through_the_installed_launcher(self):
        code, out, err = self.launch("release")
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn("Estado del producto: ausente", out)
        code, out, err = self.launch("release", "init", "main")
        self.assertEqual((code, err), (0, ""), out)
        self.assertEqual(self.launch("release", "init", "main", "--confirm", TOKEN_RE.findall(out)[0])[0], 0)
        with open(self.state, "rb") as f:
            self.assertEqual(sp.parse_state(f.read().decode("ascii"))["version"], "1.0.0")
        code, out, err = self.launch("release", "remote", "fork")
        self.assertEqual((code, err), (0, ""), out)
        self.assertEqual(self.launch("release", "remote", "fork", "--confirm", TOKEN_RE.findall(out)[0])[0], 0)
        tl.write(os.path.join(self.proj, "HISTORY.md"), history_text("1.1.0", older=("1.0.0",)))
        code, out, err = self.launch("release", "cut", "minor")
        self.assertEqual((code, err), (0, ""), out)
        before = tl.tree_hash(self.proj)
        self.assertEqual(self.launch("release", "cut", "minor", "--confirm", ZERO)[0], 1)
        self.assertEqual(self.launch("release", "cut", "1.1.0")[0], 2)
        self.assertEqual(self.launch("release", "remote", "fork", "--confirm", ZERO, "--show-paths")[0], 2)
        self.assertEqual(tl.tree_hash(self.proj), before)
        code, out, err = self.launch("release", "cut", "minor", "--confirm", TOKEN_RE.findall(out)[0])
        self.assertEqual((code, err), (0, ""), out)
        with open(self.state, "rb") as f:
            state = sp.parse_state(f.read().decode("ascii"))
        self.assertEqual((state["version"], state["config"].get("remote")), ("1.1.0", "fork"))
        self.assertEqual(tl.tree_hash(self.decoy), self.decoy_before)


# ---------------------------------------------------------------------------------------------------------------
# verificadores estaticos con mutantes ejecutados
# ---------------------------------------------------------------------------------------------------------------

RELEASE_WRITER_ARGS = ["root", "STATE_REL", "new_text", "etag"]
RELEASE_CONST = r"(RELEASE_|MSG_RELEASE_|_RELEASE_|HISTORY_|MSG_HISTORY_|_HISTORY_)"


def _release_nodes(tree):
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and (node.name.startswith("_release") or node.name.startswith("_history")
                                                  or node.name in ("cmd_release", "_release_mode_arg", "_release_word_arg")):
            yield node.name, node
        elif isinstance(node, ast.Assign):
            names = [t.id for t in node.targets if isinstance(t, ast.Name) and re.match(RELEASE_CONST, t.id)]
            if names:
                yield names[0], node


def release_problems(text):
    """La escritura de `release` es UNA llamada a sl_product.write_area_file dentro de `_release_write`, con los argumentos
    (root, STATE_REL, new_text, etag) y sin palabras clave; `_release_write` solo la llama `_release_two_step`. En el codigo de `release`
    y sus constantes: ningun `git` ni `gh` (como palabra), ningun proceso, ningun `os.` salvo os.path y os.lstat y ninguna llamada a
    open/exec/eval/compile. Defensa en profundidad; la garantia es la prueba de comportamiento con el hook de eventos."""
    problems = []
    tree = ast.parse(text)
    parents = {}
    for node in ast.walk(tree):
        for child in ast.iter_child_nodes(node):
            parents[id(child)] = node
    calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and tc._dotted(n.func) == "sl_product.write_area_file"]
    mine = [c for c in calls if tc._enclosing_function(c, parents) == "_release_write"]
    if len(mine) != 1:
        problems.append(("release-write-count", len(mine), None))
    for call in mine:
        names = [a.id if isinstance(a, ast.Name) else None for a in call.args]
        if names != RELEASE_WRITER_ARGS or call.keywords:
            problems.append(("release-write-args", None, call.lineno))
    if len(calls) != 4:
        problems.append(("write-total", len(calls), None))
    for node in ast.walk(tree):
        if isinstance(node, (ast.Name, ast.Attribute)):
            name = node.id if isinstance(node, ast.Name) else node.attr
            where = tc._enclosing_function(node, parents)
            if name == "_release_write" and where not in ("_release_two_step", "_release_write"):
                problems.append(("write-caller", name, node.lineno))
    for name, node in _release_nodes(tree):
        for sub in ast.walk(node):
            if isinstance(sub, ast.Constant) and isinstance(sub.value, str) and re.search(r"\b(git|gh)\b", sub.value.lower()):
                problems.append(("git-constant", name, getattr(sub, "lineno", None)))
            if isinstance(sub, ast.Name) and sub.id in ("ui_jobs", "ui_server", "subprocess"):
                problems.append(("process-name", name, sub.lineno))
            if isinstance(sub, ast.Attribute) and isinstance(sub.value, ast.Name) and sub.value.id in ("subprocess", "ui_jobs", "ui_server"):
                problems.append(("process-attr", name, sub.lineno))
            if isinstance(sub, ast.Attribute) and isinstance(sub.value, ast.Name) and sub.value.id == "os" and sub.attr not in ("path", "lstat"):
                problems.append(("os-attr", name, sub.lineno))
            if isinstance(sub, ast.Call) and isinstance(sub.func, ast.Name) and sub.func.id in ("open", "exec", "eval", "compile"):
                problems.append(("call", name, sub.lineno))
    return problems


class StaticGuarantees(unittest.TestCase):
    def test_the_real_module_is_clean(self):
        text = tc.source_text()
        self.assertEqual(release_problems(text), [])
        self.assertEqual(len(re.findall(r"sl_product\.write_area_file\(", text)), 4)   # prd, backlog, sprint y release
        self.assertEqual(tp.product_problems(text), [])
        self.assertEqual(tb.backlog_problems(text), [])
        for verifier in (tc.write_problems, tc.os_problems, tc.ui_config_problems, tc.process_problems, tc.mkdir_problems,
                         tc.scandir_problems, tc.unlink_problems, tc.ctypes_problems, tc.cwd_problems, tc.write_config_problems):
            self.assertEqual(verifier(text), [], verifier.__name__)

    def test_the_release_code_exists(self):
        names = [name for name, _ in _release_nodes(ast.parse(tc.source_text()))]
        for needed in ("cmd_release", "_release_write", "_release_two_step", "MSG_RELEASE_TOKEN"):
            self.assertIn(needed, names)

    def test_the_verifier_catches_mutants(self):
        base = tc.source_text()
        good = "sl_product.write_area_file(root, STATE_REL, new_text, etag)"
        self.assertEqual(base.count(good), 1)

        def swap(new):
            return base.replace(good, new)
        mutants = {
            "replace-invalid": swap("sl_product.write_area_file(root, STATE_REL, new_text, etag, True)"),
            "keyword": swap("sl_product.write_area_file(root, STATE_REL, new_text, etag=etag)"),
            "other-path": swap("sl_product.write_area_file(root, 'PRD.md', new_text, etag)"),
            "other-name": swap("sl_product.write_area_file(root, STATE_REL, text, etag)"),
            "no-call": swap("None"),
            "second-call": base + "\nsl_product.write_area_file(root, STATE_REL, new_text, etag)\n",
            "second-call-elsewhere": base + "\ndef _release_sneaky(root, new_text, etag):\n    return sl_product.write_area_file(root, STATE_REL, new_text, etag)\n",
            "new-caller": base + "\ndef _sneaky(root, new_text, etag):\n    return _release_write(root, new_text, etag)\n",
            "git-in-a-message": base + "\nMSG_RELEASE_X = 'ejecuta git tag'\n",
            "gh-in-a-message": base + "\nMSG_RELEASE_Y = 'gh release create'\n",
            "subprocess-in-release": base + "\ndef _release_run():\n    return subprocess.run([])\n",
            "os-remove-in-release": base + "\ndef _release_rm(p):\n    os.remove(p)\n",
            "open-in-release": base + "\ndef _history_open(p):\n    return open(p)\n",
        }
        for name, body in mutants.items():
            with self.subTest(mutant=name):
                self.assertNotEqual(body, base)
                self.assertNotEqual(release_problems(body) + tp.product_problems(body), [], name)
        self.assertEqual(release_problems(base), [])

    def test_the_four_write_calls_are_the_closed_list(self):
        tree = ast.parse(tc.source_text())
        parents = {}
        for node in ast.walk(tree):
            for child in ast.iter_child_nodes(node):
                parents[id(child)] = node
        calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and tc._dotted(n.func) == "sl_product.write_area_file"]
        self.assertEqual(sorted(tc._enclosing_function(c, parents) for c in calls),
                         ["_backlog_write", "_prd_write", "_release_write", "_sprint_write"])


class NoSecretsInTheModule(unittest.TestCase):
    def test_release_messages_have_no_imperative_toward_the_reader(self):
        imperatives = re.compile(r"(?<![a-z])(?<!usuario )(corre|repite|arregla|arreglala|ejecuta|vea)(?![a-z])")
        for name in dir(sl_cli):
            if name.startswith("MSG_RELEASE_") or name.startswith("MSG_HISTORY_"):
                value = getattr(sl_cli, name)
                if isinstance(value, str):
                    self.assertIsNone(imperatives.search(value.lower()), name)
                    self.assertTrue(value.isascii(), name)


if __name__ == "__main__":
    unittest.main()
