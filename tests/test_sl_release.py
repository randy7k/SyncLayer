"""Pruebas de `sl_cli release` (Fase 13B, T2; solo biblioteca estandar).

Casos B1, B2, B4 y B14 del plan docs/plans/2026-12-10-fase13b-release-y-agentes.md (3.2, 3.3 y 3.12): `release` (estado, solo lectura),
`release init NOMBRE-DE-RAMA`, `release cut (major|minor|patch)` y `release remote NOMBRE` (los tres en dos pasos con huella de dominios
`release-init`, `release` y `release-remote`), la accion `release` de `sl_product.next_state`, la comprobacion de HISTORY.md, el alta de
`release` en el lanzador y los verificadores estaticos con mutantes ejecutados y el hook de eventos del interprete.
`release notes` (T3, caso B3) escribe .synclayer/release-notes.md por _release_notes_write: temporal O_EXCL y os.replace, solo con el
.gitignore de .synclayer `exacto`; sus verificadores estaticos (con mutantes ejecutados) y el hook de eventos estan al final.
Cada prueba usa carpetas temporales con HOME y USERPROFILE temporales y nunca toca ~/.claude ni este repositorio como proyecto.
El archivo es ASCII y no lleva ningun nombre de agente como literal (esta en PARAMETRIZED de tests/test_rename.py).
"""

import ast
import contextlib
import datetime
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
# La fecha de hoy (UTC): el titulo de la seccion de HISTORY.md debe coincidir con la fecha de la release, que sale del reloj.
TODAY = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")
TOMORROW = (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=1)).strftime("%Y-%m-%d")
NOW = TODAY + "T10:00:00Z"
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


RELEASED = {"version": "1.1.0", "date": TODAY, "cards": ["c01"]}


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

    def put_dated_history(self, new, older=("1.0.0",)):
        """HISTORY.md con la seccion `new` fechada con la `Fecha:` que imprime la vista previa de `release cut minor` (reloj real de
        un proceso hijo), no con el reloj de la prueba: asi no falla si el dia UTC cambia entre importar el modulo y correr la prueba."""
        self.put_history(history_text(None, older=older))
        code, out, err = self.rcli("cut", "minor")
        found = re.findall(r"^Fecha: (\d{4}-\d{2}-\d{2})$", out, re.M)
        self.assertEqual((code, len(found)), (0, 1), out + err)
        self.put_history(history_text(new, date=found[0], older=older))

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
        code, out, err = self.rin(["cut", "minor"])
        self.assertEqual((code, err), (0, ""), out)
        token = TOKEN_RE.findall(out)[0]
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
        code, out, err = self.rin(["cut", "minor"], now=TODAY + "T23:59:59Z")
        token = TOKEN_RE.findall(out)[0]
        # el titulo de HISTORY.md lleva la fecha del dia siguiente, como lo exige la comprobacion de fecha
        self.put_history(history_text(date=TOMORROW))
        code, out, err = self.rin(["cut", "minor", "--confirm", token], now=TOMORROW + "T00:00:01Z")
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
            ("the new version twice", history_text() + "\n## [1.1.0] - %s\n" % TODAY, ["Notas: seccion repetida"]),
            ("an old version twice", history_text() + "\n## [1.0.0] - 2026-11-02\n", ["Notas: seccion repetida"]),
            ("unreleased after the new version", "# H\n\n## [1.1.0] - %s\n\n## [Sin publicar]\n\n" % TODAY + "\n".join(ok_old) + "\n",
             ["Notas: orden de secciones no valido"]),
            ("a bad date", history_text(date="2026-13-45"), ["Notas: fecha no valida"]),
            ("a title without a date", history_text().replace("## [1.1.0] - " + TODAY, "## [1.1.0]"), ["Notas: fecha no valida"]),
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

    def test_an_unterminated_heading_is_a_bad_version_and_not_ready(self):
        base = history_text()
        cases = [
            ("unterminated after the sections", base + "\n## [1.0.0\n- leaked\n]\n"),
            ("unterminated inside the new body", history_text().replace("- cambio nuevo", "- cambio nuevo\n## [1.0.0\n- leaked\n]")),
            ("bare opener", base + "\n## [\n"),
            ("unterminated at the end without newline", base + "\n## [1.0.0"),
        ]
        for name, text in cases:
            for crlf in (False, True):
                with self.subTest(case=name, crlf=crlf):
                    code, notes, out, err = self.notes(text, crlf=crlf)
                    self.assertEqual((code, notes), (0, ["Notas: version no valida"]), out + err)
                    self.assertEqual(TOKEN_RE.findall(out), [])
        with self.subTest(case="bom"):
            code, notes, out, err = self.notes(base + "\n## [1.0.0\n- leaked\n]\n", bom=True)
            self.assertEqual(notes, ["Notas: version no valida"])
        code, notes, out, err = self.notes(base)
        self.assertEqual(notes, ["Notas: listas"])

    def test_a_title_with_another_valid_date_is_not_ready_and_gives_no_token(self):
        # con el reloj fijado: la fecha del titulo debe ser la fecha UTC de la release (la `Fecha:` de la vista previa)
        self.product()
        for label, date, expected in (("same day", TODAY, ["Notas: listas"]), ("the day before", "2025-12-31", ["Notas: fecha distinta"]),
                                      ("the day after", TOMORROW, ["Notas: fecha distinta"])):
            with self.subTest(case=label):
                self.put_history(history_text(date=date))
                code, out, err = self.rin(["cut", "minor"])
                self.assertEqual(code, 0, out + err)
                self.assertEqual([l for l in out.splitlines() if l.startswith("Notas:")], expected)
                self.assertEqual(len(TOKEN_RE.findall(out)), 1 if expected == ["Notas: listas"] else 0, out)
                self.assertIn("Fecha: " + TODAY, out.splitlines())

    def test_a_bad_date_keeps_its_own_line_and_the_mismatch_needs_a_valid_one(self):
        self.product()
        self.put_history(history_text(date="2026-13-45"))
        code, out, err = self.rin(["cut", "minor"])
        self.assertEqual([l for l in out.splitlines() if l.startswith("Notas:")], ["Notas: fecha no valida"])

    def test_the_pure_check_compares_the_date_only_when_one_is_given(self):
        text = history_text(date="2025-05-05")
        self.assertEqual(sl_cli._history_problems(text, "1.1.0"), [])
        self.assertEqual(sl_cli._history_problems(text, "1.1.0", "2025-05-05"), [])
        self.assertEqual(sl_cli._history_problems(text, "1.1.0", "2025-05-06"), ["date_mismatch"])
        self.assertIn(("date_mismatch", "Notas: fecha distinta"), sl_cli.RELEASE_NOTES_PROBLEMS)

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
        # `notes` (T3) es de un solo paso: sin nombre ni huella
        self.assertIsNone(f("notes", None, None))
        self.assertEqual(f("notes", "x", None), "usage")
        self.assertEqual(f("notes", None, ZERO), "usage")
        self.assertEqual(f("notes", "major", ZERO), "usage")

    def test_notes_with_an_argument_or_a_token_is_exit_2_and_reads_nothing(self):
        self.product(version="1.1.0", releases=[RELEASED])
        before = self.snap()
        for args in (["notes", "x"], ["notes", "major"], ["notes", "--confirm", ZERO], ["notes", "x", "--confirm", ZERO],
                     ["notes", "--global"]):
            self.assertEqual(self.rcli(*args)[0], 2, args)
        self.assertEqual(self.snap(), before)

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
        # c05, T5: el lanzador acepta `board`: SUBCOMMANDS es igual a sl_cli.COMMANDS.
        self.assertEqual(len(sl_cli.COMMANDS), 12)
        self.assertEqual(sorted(tl.L.SUBCOMMANDS), sorted(sl_cli.COMMANDS))
        self.assertEqual(len(tl.L.SUBCOMMANDS), 12)

    FORMS = (["release"], ["release", "notes"], ["release", "notes", "--show-paths"], ["release", "init", "main"], ["release", "init", "feat/x"], ["release", "init", "main", "--confirm", ZERO],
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

    def put_dated_history_launcher(self, new):
        """Como RBase.put_dated_history, por el lanzador: la fecha sale de la `Fecha:` de la vista previa, no del reloj de la prueba."""
        history = os.path.join(self.proj, "HISTORY.md")
        tl.write(history, history_text(None, older=("1.0.0",)))
        code, out, err = self.launch("release", "cut", "minor")
        found = re.findall(r"^Fecha: (\d{4}-\d{2}-\d{2})$", out, re.M)
        self.assertEqual((code, len(found)), (0, 1), out + err)
        tl.write(history, history_text(new, date=found[0], older=("1.0.0",)))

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
        self.put_dated_history_launcher("1.1.0")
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

    def test_notes_through_the_installed_launcher(self):
        """T3: `release notes` por el lanzador instalado: sin estado y sin .synclayer sale 1 sin escribir; con el .gitignore exacto escribe."""
        self.assertEqual(self.launch("release", "notes")[0], 1)   # sin product.json
        code, out, err = self.launch("release", "init", "main")
        self.assertEqual(self.launch("release", "init", "main", "--confirm", TOKEN_RE.findall(out)[0])[0], 0)
        self.put_dated_history_launcher("1.1.0")
        code, out, err = self.launch("release", "cut", "minor")
        self.assertEqual(self.launch("release", "cut", "minor", "--confirm", TOKEN_RE.findall(out)[0])[0], 0)
        syn = os.path.join(self.proj, ".synclayer")
        self.assertEqual(self.launch("release", "notes")[0], 1)   # sin .synclayer: no lo crea
        self.assertFalse(os.path.exists(syn))
        tl.write(os.path.join(syn, ".gitignore"), b"*\n")
        before = tl.tree_hash(self.decoy)
        code, out, err = self.launch("release", "notes")
        self.assertEqual((code, err), (0, ""), out)
        with open(os.path.join(syn, "release-notes.md"), "rb") as f:
            self.assertEqual(f.read(), (MARKER + "\n- cambio nuevo\n").encode("ascii"))
        self.assertEqual(self.launch("release", "notes", "--show-paths")[0], 0)
        self.assertEqual(self.launch("release", "notes", "x")[0], 2)
        self.assertEqual(self.launch("release", "notes", "--confirm", ZERO)[0], 2)
        self.assertEqual(tl.tree_hash(self.decoy), before)

    def test_guard_through_the_installed_launcher(self):
        """Fase 13B: `release guard` por el lanzador instalado (mismo alfabeto, 2 elementos): solo lee, no escribe, y con el mismo valor dos veces."""
        before = tl.tree_hash(self.proj)
        code, out, err = self.launch("release", "guard")
        self.assertEqual((code, err), (0, ""), out)
        first = re.findall(r"^Guarda de \.git: ([0-9a-f]{12})$", out, re.M)
        self.assertEqual(len(first), 1, out)
        self.assertEqual(re.findall(r"^Guarda de \.git: ([0-9a-f]{12})$", self.launch("release", "guard")[1], re.M), first)
        self.assertEqual(self.launch("release", "guard", "x")[0], 2)
        self.assertEqual(self.launch("release", "guard", "--confirm", ZERO)[0], 2)
        self.assertEqual(tl.tree_hash(self.proj), before)
        self.assertEqual(tl.tree_hash(self.decoy), self.decoy_before)


# ---------------------------------------------------------------------------------------------------------------
# `release notes` (T3, caso B3)
# ---------------------------------------------------------------------------------------------------------------

MARKER = "<!-- synclayer-release-notes v1 -->"
NOTES_REL = os.path.join(".synclayer", "release-notes.md")


class B3Notes(RBase):
    def setUp(self):
        super().setUp()
        self.syn = os.path.join(self.proj, ".synclayer")
        self.dest = os.path.join(self.syn, "release-notes.md")

    def ready(self, history=None, releases=(RELEASED,), version="1.1.0", ignore=b"*\n"):
        """product.json con los releases dados, HISTORY.md valido y un .synclayer con el .gitignore indicado (None: sin carpeta)."""
        cards = {"c01": done_entry(release=releases[-1]["version"])} if releases and releases[-1]["cards"] else None
        self.product(version=version, releases=releases, cards=cards)
        self.put_history(history if history is not None else history_text(version))
        if ignore is not None:
            os.makedirs(self.syn, exist_ok=True)
            with open(os.path.join(self.syn, ".gitignore"), "wb") as f:
                f.write(ignore)

    def notes(self):
        with open(self.dest, "rb") as f:
            return f.read()

    def listing(self):
        return sorted(os.listdir(self.syn)) if os.path.isdir(self.syn) else None

    def refused(self, *needles, code=1):
        before = self.snap()
        got, out, err = self.rcli("notes")
        self.assertEqual(got, code, (out, err))
        self.assertEqual(self.snap(), before)
        for needle in needles:
            self.assertIn(needle, out + err)
        return out, err

    # -- lo que escribe --
    def test_writes_the_marker_and_the_body_of_the_last_release_without_the_title(self):
        self.ready()
        code, out, err = self.rcli("notes")
        self.assertEqual((code, err), (0, ""), out)
        self.assertEqual(self.notes(), (MARKER + "\n- cambio nuevo\n").encode("ascii"))
        self.assertEqual(self.listing(), [".gitignore", "release-notes.md"])
        self.assertIn("Escrito: .synclayer/release-notes.md", out)
        self.assertIn("Version: 1.1.0", out)
        self.assertIn("Lineas: 1", out)
        self.assertIn("Gitignore de .synclayer: exacto", out)
        self.assertNotIn("cambio nuevo", out)   # nunca imprime el cuerpo

    def test_the_body_is_only_that_section_with_inner_blank_lines_and_without_outer_ones(self):
        body = ["", "", "### Agregado", "", "- uno", "- dos", "", "### Corregido", "", "- tres  ", "", ""]
        text = "\n".join(["# Historial", "", "## [Sin publicar]", "", "- nada", "", "## [1.1.0] - %s" % TODAY] + body +
                         ["## [1.0.0] - 2026-11-01", "", "- antes", ""])
        self.ready(history=text)
        self.assertEqual(self.rcli("notes")[0], 0)
        self.assertEqual(self.notes().decode("utf-8"), MARKER + "\n### Agregado\n\n- uno\n- dos\n\n### Corregido\n\n- tres  \n")

    def test_the_last_section_of_the_file_and_the_last_registered_version_are_used(self):
        text = "\n".join(["## [Sin publicar]", "", "## [1.1.0] - %s" % TODAY, "", "- ultima", ""])
        self.ready(history=text, releases=(RELEASED,))
        self.assertEqual(self.rcli("notes")[0], 0)
        self.assertEqual(self.notes().decode("utf-8"), MARKER + "\n- ultima\n")
        self.product(version="1.2.0", releases=[{"version": "1.0.0", "date": "2026-11-01", "cards": []},
                                                 {"version": "1.2.0", "date": TODAY, "cards": []}])
        self.put_history(history_text("1.2.0", older=("1.0.0",)))
        self.assertEqual(self.rcli("notes")[0], 0)
        self.assertEqual(self.notes().decode("utf-8"), MARKER + "\n- cambio nuevo\n")

    def test_crlf_and_bom_in_history_give_a_clean_lf_body(self):
        self.ready()
        self.put_history(history_text("1.1.0"), crlf=True, bom=True)
        self.assertEqual(self.rcli("notes")[0], 0)
        data = self.notes()
        self.assertEqual(data, (MARKER + "\n- cambio nuevo\n").encode("ascii"))
        self.assertNotIn(b"\r", data)

    def test_it_is_rewritten_on_every_call_and_leaves_no_temporary(self):
        self.ready()
        self.assertEqual(self.rcli("notes")[0], 0)
        first = self.notes()
        self.assertEqual(self.rcli("notes")[0], 0)
        self.assertEqual(self.notes(), first)
        self.put_history(history_text("1.1.0").replace("- cambio nuevo", "- otro texto"))
        self.assertEqual(self.rcli("notes")[0], 0)
        self.assertEqual(self.notes(), (MARKER + "\n- otro texto\n").encode("ascii"))
        self.assertEqual(self.listing(), [".gitignore", "release-notes.md"])

    def test_h1_a_cwd_that_is_not_the_project_root_is_refused_without_writing(self):
        self.ready()
        sub = os.path.join(self.proj, "sub")
        os.makedirs(sub)
        before = self.snap()
        code, out, err = self.rcli("notes", cwd=sub)
        self.assertEqual(code, 1, (out, err))
        self.assertIn("raiz del proyecto", err)
        self.assertNotIn(sub, out + err)
        self.assertFalse(os.path.exists(self.dest))
        self.assertEqual(self.snap(), before)
        self.assertEqual(self.rcli("notes")[0], 0)   # desde la raiz si escribe

    def test_it_changes_nothing_else(self):
        self.ready()
        before = self.snap()
        history = self.read_history_bytes()
        state = tc.tree_hash(os.path.join(self.proj, "docs"))
        self.assertEqual(self.rcli("notes")[0], 0)
        after = self.snap()
        self.assertEqual({k: v for k, v in after.items() if k != "proj"}, {k: v for k, v in before.items() if k != "proj"})
        self.assertEqual(self.read_history_bytes(), history)
        self.assertEqual(tc.tree_hash(os.path.join(self.proj, "docs")), state)

    # -- lo que lo detiene --
    def test_a_gitignore_that_is_not_exact_stops_it_and_writes_nothing(self):
        cases = (("ausente", None), ("ausente", "folder-without-file"), ("distinto", b"*\r\n"), ("distinto", b"*"),
                 ("distinto", b"*\n*\n"), ("distinto", b"\xef\xbb\xbf*\n"), ("distinto", b""))
        for state, ignore in cases:
            with self.subTest(state=state, ignore=ignore):
                shutil_rmtree(self.syn)
                self.ready(ignore=None if ignore in (None, "folder-without-file") else ignore)
                if ignore == "folder-without-file":
                    os.makedirs(self.syn, exist_ok=True)
                out, err = self.refused("Gitignore de .synclayer: " + state)
                self.assertIn("no se escribio nada", err)
                self.assertNotIn("release-notes.md", " ".join(self.listing() or []))

    def test_a_linked_synclayer_folder_stops_it(self):
        self.ready(ignore=None)
        real = os.path.join(self.tmp, "elsewhere")
        os.makedirs(real)
        with open(os.path.join(real, ".gitignore"), "wb") as f:
            f.write(b"*\n")
        self.make_link_dir(self.syn, real)
        before = tc.tree_hash(real)
        self.refused("Gitignore de .synclayer: no verificable")
        self.assertEqual(tc.tree_hash(real), before)

    def test_no_state_no_release_or_a_bad_history_stops_it_with_fixed_lines(self):
        self.ready()
        os.remove(self.state_path)
        self.refused("product.json")
        self.product(version="1.0.0", releases=())
        self.refused("ningun release")
        self.ready()
        os.remove(self.history)
        out, _err = self.refused("HISTORY.md ausente")
        self.ready(history=history_text("1.1.0", unreleased=False))
        self.refused("Notas: falta [Sin publicar]")
        self.ready(history=history_text("1.2.0", older=("1.0.0",)))
        self.refused("Notas: faltan")
        self.ready(history=history_text("1.1.0", date="2026-13-40"))
        self.refused("Notas: fecha no valida")
        self.ready(history=history_text("1.1.0", older=("1.1.0",)))
        self.refused("Notas: seccion repetida")
        self.assertNotIn("release-notes.md", self.listing())

    def test_the_date_of_the_title_must_be_the_date_of_the_recorded_release(self):
        # la release se registro con RELEASED["date"]; el titulo trae otra fecha valida: no se escribe nada
        self.ready(history=history_text("1.1.0", date="2025-01-01"))
        self.refused("Notas: fecha distinta")
        self.assertNotIn("release-notes.md", self.listing())
        self.ready(releases=({"version": "1.1.0", "date": "2025-01-01", "cards": ["c01"]},))
        self.refused("Notas: fecha distinta")
        self.ready(releases=({"version": "1.1.0", "date": "2025-01-01", "cards": ["c01"]},), history=history_text("1.1.0", date="2025-01-01"))
        code, out, err = self.rcli("notes")
        self.assertEqual((code, err), (0, ""), out)

    def test_an_empty_section_stops_it(self):
        self.ready(history="\n".join(["## [Sin publicar]", "", "## [1.1.0] - %s" % TODAY, "", "", "## [1.0.0] - 2026-11-01", "", "- a", ""]))
        self.refused("no tiene cuerpo")

    def test_a_state_that_is_not_valid_stops_it(self):
        self.ready()
        with open(self.state_path, "wb") as f:
            f.write(b"{}")
        self.refused()

    # -- el destino --
    def test_a_destination_that_is_not_ours_is_never_touched(self):
        self.ready()
        for data in (b"mi archivo\n", b"", (" " + MARKER + "\n").encode("ascii"), MARKER.encode("ascii")[:-1]):
            with self.subTest(data=data):
                with open(self.dest, "wb") as f:
                    f.write(data)
                self.refused("no se toco")
                self.assertEqual(self.notes(), data)
                self.assertEqual(self.listing(), [".gitignore", "release-notes.md"])

    def test_a_destination_with_the_marker_is_replaced(self):
        self.ready()
        with open(self.dest, "wb") as f:
            f.write((MARKER + "\nviejo\n").encode("ascii"))
        self.assertEqual(self.rcli("notes")[0], 0)
        self.assertEqual(self.notes(), (MARKER + "\n- cambio nuevo\n").encode("ascii"))

    def test_a_destination_that_is_a_folder_is_never_touched(self):
        self.ready()
        os.makedirs(os.path.join(self.dest, "x"))
        self.refused("no se toco")
        self.assertTrue(os.path.isdir(os.path.join(self.dest, "x")))

    def test_a_destination_with_two_hard_links_is_never_touched(self):
        self.ready()
        with open(self.dest, "wb") as f:
            f.write((MARKER + "\nviejo\n").encode("ascii"))
        twin = os.path.join(self.tmp, "twin.md")
        try:
            os.link(self.dest, twin)
        except (OSError, NotImplementedError, AttributeError) as exc:
            self.skipTest("no se pudo crear el enlace duro: %s" % exc)
        before = (self.notes(), tc.tree_hash(self.tmp))
        self.refused("no se toco")
        self.assertEqual((self.notes(), tc.tree_hash(self.tmp)), before)

    def test_a_destination_that_is_a_link_is_never_touched(self):
        self.ready()
        real = os.path.join(self.tmp, "real-folder")
        self.make_link_dir(self.dest, real)
        before = tc.tree_hash(real)
        self.refused("no se toco")
        self.assertEqual(tc.tree_hash(real), before)

    # -- fallos a mitad de camino --
    def test_a_failing_replace_leaves_no_temporary_and_the_old_file(self):
        self.ready()
        with open(self.dest, "wb") as f:
            f.write((MARKER + "\nviejo\n").encode("ascii"))
        before = self.snap()
        with mock.patch("os.replace", side_effect=OSError("x")):
            code, out, err = self.rin(["notes"])
        self.assertEqual(code, 1, (out, err))
        self.assertIn("no se pudo escribir", err)
        self.assertEqual(self.snap(), before)
        self.assertEqual(self.listing(), [".gitignore", "release-notes.md"])

    def test_a_failing_write_leaves_no_temporary(self):
        self.ready()
        before = self.snap()
        with mock.patch("os.write", side_effect=OSError("x")):
            code, out, err = self.rin(["notes"])
        self.assertEqual(code, 1, (out, err))
        self.assertEqual(self.snap(), before)
        self.assertEqual(self.listing(), [".gitignore"])

    def test_a_failing_open_of_the_temporary_is_a_fixed_message(self):
        self.ready()
        before = self.snap()
        real = os.open

        def fail_on_create(path, flags, *rest):
            if flags & os.O_CREAT:
                raise OSError(SECRET)
            return real(path, flags, *rest)
        with mock.patch("os.open", fail_on_create):
            code, out, err = self.rin(["notes"])
        self.assertEqual(code, 1, (out, err))
        self.assertNotIn(SECRET, out + err)
        self.assertEqual(self.snap(), before)

    def test_a_change_between_the_checks_and_the_publication_keeps_the_old_file(self):
        self.ready()
        before = self.snap()
        with mock.patch.object(sl_cli, "_release_notes_target_ok", side_effect=[True, False]):
            code, out, err = self.rin(["notes"])
        self.assertEqual(code, 1, (out, err))
        self.assertIn("cambio mientras se escribia", err)
        self.assertEqual(self.snap(), before)
        self.assertEqual(self.listing(), [".gitignore"])
        real = sl_cli._gitignore_state
        calls = []

        def flip(folder):
            calls.append(folder)
            return real(folder) if len(calls) < 3 else "distinto"
        with mock.patch.object(sl_cli, "_gitignore_state", flip):
            code, out, err = self.rin(["notes"])
        self.assertEqual(code, 1, (out, err))
        self.assertEqual(self.snap(), before)
        self.assertEqual(self.listing(), [".gitignore"])

    def test_a_change_after_the_temporary_keeps_an_old_file_of_ours_intact(self):
        self.ready()
        old = (MARKER + "\nviejo\n").encode("ascii")
        with open(self.dest, "wb") as f:
            f.write(old)
        before = self.snap()
        with mock.patch.object(sl_cli, "_release_notes_target_ok", side_effect=[True, False]):
            code, out, err = self.rin(["notes"])
        self.assertEqual(code, 1, (out, err))
        self.assertIn("cambio mientras se escribia", err)
        self.assertEqual(self.notes(), old)
        self.assertEqual(self.snap(), before)
        self.assertEqual(self.listing(), [".gitignore", "release-notes.md"])

    def test_ctrl_c_during_the_replace_removes_only_the_temporary(self):
        self.ready()
        old = (MARKER + "\nviejo\n").encode("ascii")
        with open(self.dest, "wb") as f:
            f.write(old)
        before = self.snap()
        with mock.patch("os.replace", side_effect=KeyboardInterrupt):
            code, out, err = self.rin(["notes"])
        self.assertEqual(code, 130)
        self.assertEqual(self.notes(), old)
        self.assertEqual(self.snap(), before)
        self.assertEqual(self.listing(), [".gitignore", "release-notes.md"])

    def test_a_body_with_hidden_characters_stops_it_but_a_tab_is_fine(self):
        for char in ("\u202e", "\u200b", "\x07", "\x1b", "\u2028", "\x00"):
            with self.subTest(char=repr(char)):
                shutil_rmtree(self.syn)
                self.ready(history=history_text("1.1.0").replace("- cambio nuevo", "- cambio" + char + "nuevo"))
                out, err = self.refused("Notas: cuerpo con caracteres ocultos")
                self.assertNotIn("cambio", out + err)
                self.assertNotEqual(self.listing(), None)
                self.assertNotIn("release-notes.md", self.listing())
        shutil_rmtree(self.syn)
        self.ready(history=history_text("1.1.0").replace("- cambio nuevo", "- cambio\tnuevo"))
        self.assertEqual(self.rcli("notes")[0], 0)
        self.assertEqual(self.notes().decode("utf-8"), MARKER + "\n- cambio\tnuevo\n")

    def test_an_unterminated_heading_never_leaks_into_the_published_notes(self):
        text = history_text("1.1.0").replace("- cambio nuevo", "- cambio nuevo\n## [1.0.0\n- leaked\n]")
        self.ready(history=text)
        out, err = self.refused("Notas: version no valida")
        self.assertNotIn("leaked", out + err)
        self.assertNotIn("release-notes.md", self.listing())

    def test_the_body_has_a_size_cap(self):
        self.ready(history=history_text("1.1.0").replace("- cambio nuevo", "a" * 124999))
        self.assertEqual(self.rcli("notes")[0], 0)
        self.assertEqual(len(self.notes().decode("utf-8")), len(MARKER) + 1 + 125000)
        os.remove(self.dest)
        self.put_history(history_text("1.1.0").replace("- cambio nuevo", "a" * 125000))
        self.refused("Notas: cuerpo demasiado grande")

    def test_the_helper_refuses_a_bad_name_a_linked_folder_and_a_false_check(self):
        self.ready()
        ui = sl_cli.ui_config
        for name in ("", "a/b", "..", "a b", "x" * 80, 5):
            with self.assertRaises(ui.ConfigError):
                ui.write_data_file(self.syn, name, b"x", lambda: True)
        with self.assertRaises(ui.ConfigError):
            ui.write_data_file(self.syn, "f.md", "texto", lambda: True)
        with self.assertRaises(ui.ConfigError):
            ui.write_data_file(os.path.join(self.tmp, "no-existe"), "f.md", b"x", lambda: True)
        before = tc.tree_hash(self.syn)
        for check in (lambda: False, lambda: None, lambda: 1):
            with self.assertRaises(ui.ConfigError) as caught:
                ui.write_data_file(self.syn, "f.md", b"x", check)
            self.assertEqual(caught.exception.reason, "changed")
        self.assertEqual(tc.tree_hash(self.syn), before)
        ui.write_data_file(self.syn, "f.md", b"x", lambda: True)
        self.assertEqual(self.listing(), [".gitignore", "f.md"])

    def test_the_temporary_is_in_the_same_folder_and_created_exclusively(self):
        self.ready()
        seen = []
        real = os.open

        def spy(path, flags, *rest):
            seen.append((path, flags))
            return real(path, flags, *rest)
        with mock.patch("os.open", spy):
            self.assertEqual(self.rin(["notes"])[0], 0)
        mine = [s for s in seen if os.path.dirname(s[0]) == self.syn and s[1] & os.O_CREAT]
        self.assertEqual(len(mine), 1, seen)
        self.assertTrue(mine[0][1] & os.O_EXCL)
        self.assertTrue(mine[0][1] & os.O_WRONLY)
        self.assertRegex(os.path.basename(mine[0][0]), r"^\.release-notes\.md\.[0-9a-f]{16}\.tmp$")

    # -- hook de eventos del interprete --
    def test_audit_only_the_temporary_and_its_replace_and_no_process(self):
        self.ready()
        code, out, events = self.raudit(["notes"])
        self.assertEqual(code, 0, out)
        self.assertEqual([e[0] for e in events], ["open", "os.rename"], events)
        opened, renamed = events
        for path in (opened[1], renamed[1], renamed[2]):
            self.assertEqual(os.path.normcase(os.path.dirname(os.path.abspath(path))), os.path.normcase(self.syn), events)
        self.assertRegex(os.path.basename(opened[1]), r"^\.release-notes\.md\.[0-9a-f]{16}\.tmp$")
        self.assertEqual(renamed[1], opened[1])
        self.assertEqual(os.path.basename(renamed[2]), "release-notes.md")
        self.assertFalse([e for e in events if e[0] == "subprocess.Popen"])
        self.assertEqual(self.notes(), (MARKER + "\n- cambio nuevo\n").encode("ascii"))

    def test_audit_a_refusal_produces_no_event_at_all(self):
        for ignore in (None, b"*"):
            with self.subTest(ignore=ignore):
                shutil_rmtree(self.syn)
                self.ready(ignore=ignore)
                code, out, events = self.raudit(["notes"])
                self.assertEqual(code, 1, out)
                self.assertEqual(events, [])
        self.ready(ignore=b"*\n")
        with open(self.dest, "wb") as f:
            f.write(b"ajeno\n")
        code, out, events = self.raudit(["notes"])
        self.assertEqual((code, events), (1, []))

    def test_audit_the_other_release_forms_never_write_the_notes(self):
        self.ready()
        for args in ([], ["remote", "fork"], ["cut", "minor"]):
            code, out, events = self.raudit(args)
            self.assertEqual(code, 0, (args, out))
            self.assertEqual(events, [], args)
        self.assertFalse(os.path.exists(self.dest))


class GuardBase(RBase):
    """Fase 13B, guarda de .git: `release guard` imprime `Guarda de .git: <12 hex>` (solo lectura de .git/config, HEAD, info/exclude y attributes,
    los hooks y la carpeta de core.hooksPath y los cuatro archivos de git del usuario) o `no verificable` con exit 1. Nunca imprime contenido ni
    rutas, nunca escribe."""

    LINE = re.compile(r"^Guarda de \.git: ([0-9a-f]{12})$", re.M)

    def mkgit(self, config=b"[core]\n\tbare = false\n", hooks=(("pre-commit", b"#!/bin/sh\n"),), exclude=None):
        gdir = os.path.join(self.proj, ".git")
        os.makedirs(gdir, exist_ok=True)
        if config is not None:
            self.put(os.path.join(gdir, "config"), config)
        if hooks is not None:
            os.makedirs(os.path.join(gdir, "hooks"), exist_ok=True)
            for name, body in hooks:
                self.put(os.path.join(gdir, "hooks", name), body)
        if exclude is not None:
            self.put(os.path.join(gdir, "info", "exclude"), exclude)
        return gdir

    @staticmethod
    def put(path, data):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data)

    def guard(self):
        code, out, err = self.rcli("guard")
        found = self.LINE.findall(out)
        return code, (found[0] if found else None), out, err

    def value(self):
        code, value, out, err = self.guard()
        self.assertEqual((code, err), (0, ""), out)
        self.assertIsNotNone(value, out)
        return value



class B15Guard(GuardBase):
    """Pruebas de comportamiento de `release guard` (ver GuardBase)."""

    def test_it_prints_the_scope_and_twelve_hex_and_is_stable(self):
        self.mkgit()
        code, out, err = self.rcli("guard")
        self.assertEqual((code, err), (0, ""), out)
        lines = out.splitlines()
        self.assertTrue(lines[0].startswith("Alcance: proyecto "), lines)
        self.assertEqual(len(lines), 2, lines)
        self.assertRegex(lines[1], r"^Guarda de \.git: [0-9a-f]{12}$")
        self.assertEqual(self.value(), self.value())

    def test_every_watched_change_changes_the_value(self):
        gdir = self.mkgit(exclude=b"x\n")
        base = self.value()
        steps = (
            ("config", lambda: self.put(os.path.join(gdir, "config"), b"[core]\n\tfsmonitor = x\n")),
            ("hook-edited", lambda: self.put(os.path.join(gdir, "hooks", "pre-commit"), b"#!/bin/sh\nx\n")),
            ("hook-added", lambda: self.put(os.path.join(gdir, "hooks", "post-merge"), b"x")),
            ("hook-removed", lambda: (os.remove(os.path.join(gdir, "hooks", "post-merge")), os.remove(os.path.join(gdir, "hooks", "pre-commit")))),
            ("nonregular", lambda: os.makedirs(os.path.join(gdir, "hooks", "sub"))),
            ("exclude-removed", lambda: os.remove(os.path.join(gdir, "info", "exclude"))),
        )
        seen = [base]
        for label, step in steps:
            with self.subTest(step=label):
                step()
                now = self.value()
                self.assertNotIn(now, seen)
                seen.append(now)

    def test_a_change_that_is_undone_gives_the_same_value(self):
        gdir = self.mkgit()
        before = self.value()
        self.put(os.path.join(gdir, "config"), b"changed")
        self.assertNotEqual(self.value(), before)
        self.put(os.path.join(gdir, "config"), b"[core]\n\tbare = false\n")
        self.assertEqual(self.value(), before)

    def test_hooks_absent_and_exclude_absent_are_valid_and_differ_from_an_empty_folder(self):
        self.mkgit(hooks=None)
        absent = self.value()
        os.makedirs(os.path.join(self.proj, ".git", "hooks"))
        self.assertNotEqual(self.value(), absent)

    def test_the_value_does_not_depend_on_the_content_being_utf8(self):
        self.mkgit(config=b"\xff\xfe\x00bin", hooks=(("h", b"\x80\x81"),))
        self.value()

    def test_it_is_not_verifiable_without_a_real_git_folder(self):
        # sin .git no hay raiz de git: el proyecto es --cwd y no tiene la carpeta
        shutil_rmtree(os.path.join(self.proj, ".git"))
        code, value, out, err = self.guard()
        self.assertEqual((code, value), (1, None), out)
        self.assertIn("Guarda de .git: no verificable", out)
        # un archivo puntero (worktree o submodulo)
        self.put(os.path.join(self.proj, ".git"), b"gitdir: elsewhere\n")
        code, value, out, err = self.guard()
        self.assertEqual((code, value), (1, None), out)
        self.assertIn("Guarda de .git: no verificable", out)

    def test_it_is_not_verifiable_when_something_is_not_what_it_should_be(self):
        cases = {
            "config-is-a-folder": lambda g: (os.remove(os.path.join(g, "config")), os.makedirs(os.path.join(g, "config"))),
            "hooks-is-a-file": lambda g: (shutil_rmtree(os.path.join(g, "hooks")), self.put(os.path.join(g, "hooks"), b"x")),
            "config-too-big": lambda g: self.put(os.path.join(g, "config"), b"x" * (sl_cli.GUARD_FILE_MAX + 1)),
            "hook-too-big": lambda g: self.put(os.path.join(g, "hooks", "big"), b"x" * (sl_cli.GUARD_FILE_MAX + 1)),
        }
        for label, mutate in cases.items():
            with self.subTest(case=label):
                shutil_rmtree(os.path.join(self.proj, ".git"))
                gdir = self.mkgit()
                mutate(gdir)
                code, value, out, err = self.guard()
                self.assertEqual((code, value), (1, None), out)
                self.assertIn("Guarda de .git: no verificable", out)

    def test_the_caps_on_entries_and_total_size_fail_closed(self):
        gdir = self.mkgit(hooks=(("a", b"x"), ("b", b"x"), ("c", b"x")))
        with mock.patch.object(sl_cli, "GUARD_ENTRY_MAX", 2):
            code, value, out, err = self.guard_in_process()
            self.assertEqual((code, value), (1, None), out)
        self.put(os.path.join(gdir, "hooks", "a"), b"x" * 10)
        with mock.patch.object(sl_cli, "GUARD_TOTAL_MAX", 5):
            code, value, out, err = self.guard_in_process()
            self.assertEqual((code, value), (1, None), out)
        code, value, out, err = self.guard_in_process()
        self.assertEqual(code, 0, out)

    def guard_in_process(self):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), \
                mock.patch.dict(os.environ, {"HOME": self.home, "USERPROFILE": self.home}):
            code = sl_cli.main(["--target", self.target, "--cwd", self.proj, "release", "guard"])
        found = self.LINE.findall(out.getvalue())
        return code, (found[0] if found else None), out.getvalue(), err.getvalue()

    def test_a_link_is_never_followed(self):
        gdir = self.mkgit()
        outside = os.path.join(self.tmp, "outside")
        os.makedirs(outside)
        self.put(os.path.join(outside, "config"), b"x")
        shutil_rmtree(os.path.join(gdir, "hooks"))
        try:
            os.symlink(outside, os.path.join(gdir, "hooks"), target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("sin privilegio para crear enlaces simbolicos")
        code, value, out, err = self.guard()
        self.assertEqual((code, value), (1, None), out)

    def test_nothing_of_the_content_or_the_paths_is_printed(self):
        self.mkgit(config=("[remote \"fork\"]\n\turl = https://example.invalid/" + SECRET + "\n").encode("ascii"),
                   hooks=((SECRET.lower() + "-hook", SECRET.encode("ascii")),))
        code, out, err = self.rcli("guard")
        self.assertEqual((code, err), (0, ""), out)
        self.assertNotIn(SECRET, out + err)
        self.assertNotIn(SECRET.lower(), out + err)
        self.assertNotIn("http", out + err)
        self.assertNotIn(os.path.join(self.proj, ".git"), out + err)

    def test_the_grammar(self):
        f = sl_cli._release_form_problem
        self.assertIsNone(f("guard", None, None))
        self.assertEqual(f("guard", "x", None), "usage")
        self.assertEqual(f("guard", None, ZERO), "usage")
        self.mkgit()
        for args in (("guard", "x"), ("guard", "--confirm", ZERO), ("guard", "main")):
            with self.subTest(args=args):
                code, out, err = self.rcli(*args)
                self.assertEqual(code, 2, (out, err))

    def test_it_writes_nothing_and_runs_no_process_and_only_lists_the_hooks_folder(self):
        gdir = self.mkgit()
        before = self.snap()
        gdir_before = tl.tree_hash(gdir)
        wrapper = os.path.join(self.tmp, "audit_wrapper.py")
        tc.write(wrapper, tc.AUDIT_WRAPPER.replace('"ctypes.dlopen", "ctypes.dlsym"}', '"ctypes.dlopen", "ctypes.dlsym", "os.scandir"}'))
        env = dict(os.environ)
        env["HOME"] = self.home
        env["USERPROFILE"] = self.home
        full = ["--target", self.target, "--cwd", self.proj, "release", "guard"]
        proc = subprocess.run([sys.executable, "-I", "-B", wrapper, SCRIPT] + full, cwd=self.work, env=env,
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120)
        marks = [l for l in proc.stderr.decode("utf-8").splitlines() if l.startswith(tc.AUDIT_MARK)]
        self.assertEqual(len(marks), 1)
        events = json.loads(marks[0][len(tc.AUDIT_MARK):])
        self.assertEqual(proc.returncode, 0, proc.stdout)
        # ningun open de escritura, ningun proceso, ningun otro cambio: solo listados de nombres de hooks y de .git (y .git/info si existe)
        self.assertEqual([e[0] for e in events], ["os.scandir"] * 2, events)
        self.assertEqual([os.path.normcase(os.path.abspath(e[1])) for e in events],
                         [os.path.normcase(os.path.join(gdir, "hooks")), os.path.normcase(gdir)])
        self.assertEqual(self.snap(), before)
        self.assertEqual(tl.tree_hash(gdir), gdir_before)

    def test_a_refusal_also_produces_no_write_event(self):
        shutil_rmtree(os.path.join(self.proj, ".git"))
        code, out, events = self.raudit(["guard"])
        self.assertEqual((code, events), (1, []), out)


class B15GuardHardening(GuardBase):
    """Fase 13B, endurecimiento de `release guard`: cambios del mismo tamano, HEAD, el contenido de info/exclude y attributes, la carpeta de
    core.hooksPath, la configuracion global de git, y los casos que fallan cerrado (modules, config.worktree, include, hookspath fuera del proyecto,
    enlaces y junctions). Cada rama nueva tiene un mutante EJECUTADO: el codigo de sl_cli con esa rama quitada, que debe dejar de detectarlo."""

    def setUp(self):
        super().setUp()
        self.gdir = os.path.join(self.proj, ".git")
        self.clear_git()
        self.mkgit()

    # -- ejecucion en proceso con HOME y USERPROFILE temporales y sobre un modulo dado (el real o un mutante) --
    def run_guard(self, module=None):
        mod = module or sl_cli
        with mock.patch.dict(os.environ, {"HOME": self.home, "USERPROFILE": self.home}):
            return mod._git_guard(self.proj)

    def junction(self, link, target):
        winapi = __import__("_winapi") if os.name == "nt" else None
        if winapi is None or not hasattr(winapi, "CreateJunction"):
            self.skipTest("sin junctions (solo Windows)")
        winapi.CreateJunction(target, link)

    # -- escenarios: devuelven True si la guarda se porta como debe (detecta el cambio o falla cerrado) --
    def clear_git(self):
        """Borra .git aunque sea una junction (se quita con rmdir, sin seguirla)."""
        try:
            st = os.lstat(self.gdir)
        except OSError:
            return
        if sl_cli.ui_config.is_link(st):
            os.rmdir(self.gdir)
        else:
            shutil_rmtree(self.gdir)

    def changes(self, mod, setup, change):
        self.clear_git()
        self.mkgit()
        setup()
        before = self.run_guard(mod)
        change()
        after = self.run_guard(mod)
        return before is not None and after is not None and before != after

    def refuses(self, mod, setup):
        self.clear_git()
        self.mkgit()
        setup()
        return self.run_guard(mod) is None

    def passes(self, mod, setup):
        self.clear_git()
        self.mkgit()
        setup()
        return self.run_guard(mod) is not None

    def drop_link(self, path):
        try:
            st = os.lstat(path)
        except OSError:
            return
        if sl_cli.ui_config.is_link(st):
            os.rmdir(path)

    def p(self, *parts):
        return os.path.join(self.gdir, *parts)

    def scenarios(self):
        put = self.put
        home_cfg = os.path.join(self.home, ".gitconfig")
        xdg_cfg = os.path.join(self.home, ".config", "git", "config")
        def hookspath_set():
            put(self.p("config"), b"[core]\n\thooksPath = custom\n")
            put(os.path.join(self.proj, "custom", "pre-commit"), b"a")
        return {
            "config-same-size": lambda mod: self.changes(mod, lambda: put(self.p("config"), b"[core]\n\tfsmonitor = a\n"),
                                                         lambda: put(self.p("config"), b"[core]\n\tfsmonitor = b\n")),
            "hook-same-size": lambda mod: self.changes(mod, lambda: None, lambda: put(self.p("hooks", "pre-commit"), b"#!/bin/sh\r")),
            "head": lambda mod: self.changes(mod, lambda: put(self.p("HEAD"), b"ref: refs/heads/main\n"),
                                             lambda: put(self.p("HEAD"), b"ref: refs/heads/other\n")),
            "exclude-added": lambda mod: self.changes(mod, lambda: None, lambda: put(self.p("info", "exclude"), b"x\n")),
            "exclude-same-size": lambda mod: self.changes(mod, lambda: put(self.p("info", "exclude"), b"a\n"),
                                                          lambda: put(self.p("info", "exclude"), b"b\n")),
            "attributes": lambda mod: self.changes(mod, lambda: put(self.p("info", "attributes"), b"* a\n"),
                                                   lambda: put(self.p("info", "attributes"), b"* b\n")),
            "global-gitconfig": lambda mod: self.changes(mod, lambda: put(home_cfg, b"[core]\n\tfsmonitor = a\n"),
                                                         lambda: put(home_cfg, b"[core]\n\tfsmonitor = b\n")),
            "global-xdg-config": lambda mod: self.changes(mod, lambda: None, lambda: put(xdg_cfg, b"")),
            "hookspath-folder": lambda mod: self.changes(mod, hookspath_set, lambda: put(os.path.join(self.proj, "custom", "pre-commit"), b"b")),
            "modules": lambda mod: self.refuses(mod, lambda: os.makedirs(self.p("modules", "sub"))),
            "config-worktree": lambda mod: self.refuses(mod, lambda: put(self.p("config.worktree"), b"")),
            "include": lambda mod: self.refuses(mod, lambda: put(self.p("config"), b"[include]\n\tpath = ../x\n")),
            "includeif": lambda mod: self.refuses(mod, lambda: put(self.p("config"), b"[includeIf \"gitdir:/\"]\n\tpath = ../x\n")),
            "worktreeconfig": lambda mod: self.refuses(mod, lambda: put(self.p("config"), b"[extensions]\n\tworktreeConfig = true\n")),
            "hookspath-outside": lambda mod: self.refuses(mod, lambda: put(self.p("config"), b"[core]\n\thooksPath = ../elsewhere\n")),
            "hookspath-absolute": lambda mod: self.refuses(mod, lambda: put(self.p("config"), b"[core]\n\thooksPath = /tmp/h\n")),
            "hookspath-twice": lambda mod: self.refuses(mod, lambda: put(self.p("config"), b"[core]\n\thooksPath = a\n\thooksPath = b\n")),
            "commondir": lambda mod: self.refuses(mod, lambda: put(self.p("commondir"), b"../x\n")),
            "include-upper": lambda mod: self.refuses(mod, lambda: put(self.p("config"), b"  [INCLUDE]\n\tpath = ../x\n")),
            # Fail-closed ACEPTADO: git rechaza `[ includeIf ... ]` con espacios tras `[`, pero la guarda lo trata como include (positivo seguro).
            "includeif-spaced": lambda mod: self.refuses(mod, lambda: put(self.p("config"), b"[ includeIf \"gitdir:x\" ]\n\tpath = ../x\n")),
            "include-bom": lambda mod: self.refuses(mod, lambda: put(self.p("config"), b"\xef\xbb\xbf[include]\n\tpath = ../x\n")),
            "include-same-line-core": lambda mod: self.refuses(mod, lambda: put(self.p("config"), b"[core] [include]\n\tpath = ../x\n")),
            "include-same-line-glued": lambda mod: self.refuses(mod, lambda: put(self.p("config"), b"[core][include]path=../x\n")),
            "include-lone-cr": lambda mod: self.refuses(mod, lambda: put(self.p("config"), b"[core]\r[include]\r\tpath = ../x\r")),
            "remotes-index": lambda mod: self.refuses(mod, lambda: put(self.p("remotes", "index"), b"URL: x\n")),
            "remotes-fetch-head": lambda mod: self.refuses(mod, lambda: put(self.p("remotes", "FETCH_HEAD"), b"URL: x\n")),
            "branches-index": lambda mod: self.refuses(mod, lambda: put(self.p("branches", "index"), b"URL: x\n")),
            "url-with-include-word": lambda mod: self.passes(mod, lambda: put(
                self.p("config"), b"[remote \"origin\"]\n\turl = https://example.com/acme/include-tools.git\n")),
            "remotes-entry": lambda mod: self.refuses(mod, lambda: put(self.p("remotes", "origin"), b"URL: x\n")),
            "branches-entry": lambda mod: self.refuses(mod, lambda: put(self.p("branches", "b"), b"URL: x\n")),
            "branches-file": lambda mod: self.refuses(mod, lambda: put(self.p("branches"), b"")),
            "remotes-empty-folders": lambda mod: self.passes(mod, lambda: (os.makedirs(self.p("remotes")), os.makedirs(self.p("branches")))),
            "git-new-entry": lambda mod: self.changes(mod, lambda: None, lambda: put(self.p("rr-cache", "x"), b"x\n")),
            "git-new-file": lambda mod: self.changes(mod, lambda: None, lambda: put(self.p("newfile"), b"")),
            "info-new-entry": lambda mod: self.changes(mod, lambda: put(self.p("info", "exclude"), b"a\n"), lambda: put(self.p("info", "sparse-checkout"), b"")),
            "info-not-a-folder": lambda mod: self.refuses(mod, lambda: put(self.p("info"), b"x")),
            "global-ignore": lambda mod: self.changes(mod, lambda: None, lambda: put(os.path.join(self.home, ".config", "git", "ignore"), b"x\n")),
            "global-attributes": lambda mod: self.changes(mod, lambda: put(os.path.join(self.home, ".config", "git", "attributes"), b"* a\n"),
                                                          lambda: put(os.path.join(self.home, ".config", "git", "attributes"), b"* b\n")),
            "volatile-names": lambda mod: self.stable(mod),
        }

    def stable(self, mod):
        """Una delegacion simulada que solo toca lo que git crea en el uso normal no cambia el valor."""
        self.clear_git()
        self.mkgit()
        for sub in ("objects", "logs", "refs"):
            os.makedirs(self.p(sub), exist_ok=True)
        before = self.run_guard(mod)
        for name in ("COMMIT_EDITMSG", "FETCH_HEAD", "ORIG_HEAD", "MERGE_HEAD", "index", "index.lock", "gc.log"):
            self.put(self.p(name), b"x")
        self.put(self.p("objects", "ab", "cdef"), b"x")
        self.put(self.p("logs", "HEAD"), b"x")
        self.put(self.p("refs", "heads", "main"), b"x")
        return before is not None and self.run_guard(mod) == before

    def link_scenarios(self):
        """Los que necesitan una junction (solo Windows)."""
        put = self.put
        def hook_junction():
            outside = os.path.join(self.tmp, "outside_hooks")
            os.makedirs(outside, exist_ok=True)
            self.junction(self.p("hooks", "linked"), outside)
        def git_junction():
            real = os.path.join(self.tmp, "real_git")
            self.clear_git()
            os.makedirs(real, exist_ok=True)
            self.junction(self.gdir, real)
        def hookspath_junction():
            outside = os.path.join(self.tmp, "outside_custom")
            os.makedirs(os.path.join(outside, "b"), exist_ok=True)
            self.drop_link(os.path.join(self.proj, "custom"))
            put(self.p("config"), b"[core]\n\thooksPath = custom/b\n")   # un ANCESTRO de la carpeta es la junction
            self.junction(os.path.join(self.proj, "custom"), outside)
        def hooks_dir_junction():
            outside = os.path.join(self.tmp, "outside_hooks2")
            os.makedirs(outside, exist_ok=True)
            shutil_rmtree(self.p("hooks"))
            self.junction(self.p("hooks"), outside)
        return {
            "hook-is-a-junction": lambda mod: self.refuses(mod, hook_junction),
            "git-is-a-junction": lambda mod: self.refuses(mod, git_junction),
            "hookspath-is-a-junction": lambda mod: self.refuses(mod, hookspath_junction),
            "hooks-folder-is-a-junction": lambda mod: self.refuses(mod, hooks_dir_junction),
        }

    def test_the_real_guard_passes_every_scenario(self):
        for name, scenario in self.scenarios().items():
            with self.subTest(scenario=name):
                self.assertTrue(scenario(sl_cli), name)

    def test_the_real_guard_passes_the_junction_scenarios(self):
        for name, scenario in self.link_scenarios().items():
            with self.subTest(scenario=name):
                self.assertTrue(scenario(sl_cli), name)

    def test_a_valid_hookspath_inside_the_project_is_verifiable(self):
        self.put(self.p("config"), b"[core]\n\thooksPath = tools/hooks\n")
        self.assertIsNotNone(self.run_guard())                       # carpeta ausente: valido
        self.put(os.path.join(self.proj, "tools", "hooks", "pre-commit"), b"x")
        first = self.run_guard()
        self.assertIsNotNone(first)
        os.makedirs(os.path.join(self.proj, "tools", "hooks", "sub"))   # una carpeta dentro: nonregular, valido y distinto
        second = self.run_guard()
        self.assertNotIn(second, (None, first))

    def test_absent_is_not_the_same_as_empty_for_every_file_that_is_hashed(self):
        for label, path in (("exclude", self.p("info", "exclude")), ("attributes", self.p("info", "attributes")),
                            ("HEAD", self.p("HEAD")), ("global", os.path.join(self.home, ".gitconfig")),
                            ("global-xdg", os.path.join(self.home, ".config", "git", "config")), ("config", self.p("config"))):
            with self.subTest(file=label):
                if os.path.exists(path):
                    os.remove(path)
                absent = self.run_guard()
                self.put(path, b"")
                self.assertNotIn(self.run_guard(), (None, absent))
                os.remove(path)

    def test_a_subfolder_of_hooks_is_nonregular_and_is_not_followed(self):
        os.makedirs(self.p("hooks", "sub"))
        self.put(self.p("hooks", "sub", "inner"), b"a")
        first = self.run_guard()
        self.put(self.p("hooks", "sub", "inner"), b"b")
        self.assertIsNotNone(first)
        self.assertEqual(self.run_guard(), first)

    def test_the_global_files_are_never_printed_and_unreadable_ones_fail_closed(self):
        self.put(os.path.join(self.home, ".gitconfig"), ("[user]\n\tname = " + SECRET + "\n").encode("ascii"))
        code, out, err = self.rcli("guard")
        self.assertEqual((code, err), (0, ""), out)
        self.assertNotIn(SECRET, out + err)
        self.assertNotIn(self.home, out + err)
        self.put(os.path.join(self.home, ".gitconfig"), b"x" * (sl_cli.GUARD_FILE_MAX + 1))
        self.assertIsNone(self.run_guard())

    # -- mutantes ejecutados: el codigo de sl_cli con una rama quitada deja de detectar su escenario --
    def mutant(self, old, new, count=1, extra=()):
        path = os.path.join(TOOLS, "sl_cli.py")
        with open(path, "rb") as f:
            source = f.read().decode("ascii").replace("\r\n", "\n")
        self.assertEqual(source.count(old), count, old)
        namespace = {"__name__": "sl_cli_mutant", "__file__": path}
        mutated = source.replace(old, new)
        for more_old, more_new in extra:
            self.assertEqual(mutated.count(more_old), 1, more_old)
            mutated = mutated.replace(more_old, more_new)
        exec(compile(mutated, path, "exec"), namespace)
        return type("Mutant", (), namespace)

    MUTANTS = (
        ("config-same-size", 'hashlib.sha256(config_raw).hexdigest() if config_raw is not None else "absent"', 'str(len(config_raw)) if config_raw is not None else "absent"', 1),
        ("hook-same-size", "return (\"absent\", 0) if raw is None else (hashlib.sha256(raw).hexdigest(), len(raw))", "return (\"absent\", 0) if raw is None else (str(len(raw)), len(raw))", 1),
        ("head", 'os.path.join(gdir, "HEAD"), ', "", 1),
        ("exclude-same-size", 'os.path.join(gdir, "info", "exclude"), ', "", 1),
        ("attributes", 'os.path.join(gdir, "info", "attributes"),', "", 1),
        ("global-gitconfig", 'os.path.join(home, ".gitconfig"), ', "", 1),
        ("global-xdg-config", 'os.path.join(home, ".config", "git", "config"),\n', "\n", 1),
        ("global-ignore", 'os.path.join(home, ".config", "git", "ignore"), ', "", 1),
        ("global-attributes", ', os.path.join(home, ".config", "git", "attributes")]', "]", 1),
        ("commondir", 'for name in ("modules", "config.worktree", "commondir"):', 'for name in ("modules", "config.worktree"):', 1),
        ("git-new-entry", "for folder in (gdir, os.path.join(gdir, \"info\")):", "for folder in (os.path.join(gdir, \"info\"),):", 1),
        ("git-new-file", "for folder in (gdir, os.path.join(gdir, \"info\")):", "for folder in (os.path.join(gdir, \"info\"),):", 1),
        ("info-new-entry", "for folder in (gdir, os.path.join(gdir, \"info\")):", "for folder in (gdir,):", 1),
        ("info-not-a-folder", "    if status != \"ok\" or ui_config.is_link(st) or not stat.S_ISDIR(st.st_mode):\n        return None\n    names = []\n    try:\n        with os.scandir(folder)",
         "    if status != \"ok\" or ui_config.is_link(st):\n        return None\n    if not stat.S_ISDIR(st.st_mode):\n        return \"absent\"\n    names = []\n    try:\n        with os.scandir(folder)", 1),
        ("volatile-names", "        if volatile and name in _GUARD_VOLATILE:", "        if False:", 1),
        ("remotes-index", "_guard_names(os.path.join(gdir, name), False)", "_guard_names(os.path.join(gdir, name))", 1),
        ("remotes-fetch-head", "_guard_names(os.path.join(gdir, name), False)", "_guard_names(os.path.join(gdir, name))", 1),
        ("branches-index", "_guard_names(os.path.join(gdir, name), False)", "_guard_names(os.path.join(gdir, name))", 1),
        ("include-bom", '_GUARD_INCLUDE_RE = re.compile(rb"\\[[ \\t]*(include|includeif)(?=[ \\t.\\"\\]])")',
         '_GUARD_INCLUDE_RE = re.compile(rb"^[ \\t]*\\[[ \\t]*(include|includeif)(?=[ \\t.\\"\\]])", re.M)', 1),
        ("include-same-line-core", '_GUARD_INCLUDE_RE = re.compile(rb"\\[[ \\t]*(include|includeif)(?=[ \\t.\\"\\]])")',
         '_GUARD_INCLUDE_RE = re.compile(rb"^[ \\t]*\\[[ \\t]*(include|includeif)(?=[ \\t.\\"\\]])", re.M)', 1),
        ("include-same-line-glued", '_GUARD_INCLUDE_RE = re.compile(rb"\\[[ \\t]*(include|includeif)(?=[ \\t.\\"\\]])")',
         '_GUARD_INCLUDE_RE = re.compile(rb"^[ \\t]*\\[[ \\t]*(include|includeif)(?=[ \\t.\\"\\]])", re.M)', 1),
        ("include-lone-cr", '_GUARD_INCLUDE_RE = re.compile(rb"\\[[ \\t]*(include|includeif)(?=[ \\t.\\"\\]])")',
         '_GUARD_INCLUDE_RE = re.compile(rb"^[ \\t]*\\[[ \\t]*(include|includeif)(?=[ \\t.\\"\\]])", re.M)', 1),
        ("hookspath-folder", "        if b\"hookspath\" in lowered:\n", "        if False:\n", 1),
        ("modules", 'for name in ("modules", "config.worktree", "commondir"):', 'for name in ("config.worktree", "commondir"):', 1),
        ("config-worktree", 'for name in ("modules", "config.worktree", "commondir"):', 'for name in ("modules", "commondir"):', 1),
        ("include", 'if _GUARD_INCLUDE_RE.search(lowered) is not None or b"worktreeconfig" in lowered:', 'if b"worktreeconfig" in lowered:', 1),
        ("includeif", 'if _GUARD_INCLUDE_RE.search(lowered) is not None or b"worktreeconfig" in lowered:', "if False:", 1),
        ("include-upper", 'if _GUARD_INCLUDE_RE.search(lowered) is not None or b"worktreeconfig" in lowered:', 'if _GUARD_INCLUDE_RE.search(config_raw) is not None or b"worktreeconfig" in lowered:', 1),
        ("includeif-spaced", 'if _GUARD_INCLUDE_RE.search(lowered) is not None or b"worktreeconfig" in lowered:', 'if b"[include" in lowered or b"[includeif " in lowered:', 1),
        ("url-with-include-word", 'if _GUARD_INCLUDE_RE.search(lowered) is not None or b"worktreeconfig" in lowered:', 'if b"include" in lowered or b"worktreeconfig" in lowered:', 1),
        ("worktreeconfig", 'if _GUARD_INCLUDE_RE.search(lowered) is not None or b"worktreeconfig" in lowered:', 'if _GUARD_INCLUDE_RE.search(lowered) is not None:', 1),
        ("remotes-entry", 'for name in ("branches", "remotes"):', 'for name in ("branches",):', 1),
        ("branches-entry", 'for name in ("branches", "remotes"):', 'for name in ("remotes",):', 1),
        ("branches-file", "        if got is None or (got != \"absent\" and got):\n            return None\n", "        if got is not None and got != \"absent\" and got:\n            return None\n", 1),
        ("hookspath-outside", 'if any(p in ("", ".", "..") for p in parts) or value.startswith("/"):', 'if any(p in ("", ".") for p in parts) or value.startswith("/"):', 1),
        ("hookspath-absolute", 'if any(p in ("", ".", "..") for p in parts) or value.startswith("/"):', 'if any(p in (".", "..") for p in parts):', 1),
        ("hookspath-twice", "if len(lines) != 1 or raw.lower().count(b\"hookspath\") != 1:", "if len(lines) < 1:", 1),
    )

    def test_each_branch_has_an_executed_mutant_that_stops_detecting_it(self):
        scenarios = self.scenarios()
        self.assertEqual({m[0] for m in self.MUTANTS} - set(scenarios), set())
        for name, old, new, count in self.MUTANTS:
            with self.subTest(mutant=name):
                mod = self.mutant(old, new, count)
                self.assertTrue(scenarios[name](sl_cli), name)
                self.assertFalse(scenarios[name](mod), "el mutante %s no rompe el escenario" % name)

    def test_junction_mutants(self):
        scenarios = self.link_scenarios()
        for name, old, new in (
                ("hook-is-a-junction", "        if est is None or estatus != \"ok\" or ui_config.is_link(est):\n            return None\n",
                 "        if est is None or estatus != \"ok\":\n            return None\n"),
                ("git-is-a-junction", "    if st is None or ui_config.is_link(st) or not stat.S_ISDIR(st.st_mode):\n        return None\n    for name in",
                 "    if st is None or not stat.S_ISDIR(st.st_mode):\n        return None\n    for name in"),
                ("hookspath-is-a-junction", "        if status != \"ok\" or ui_config.is_link(st):\n            return None\n    return os.path.join(root, *parts)",
                 "        if status != \"ok\":\n            return None\n    return os.path.join(root, *parts)"),
                ("hooks-folder-is-a-junction", "ui_config.is_link(st) or not stat.S_ISDIR(st.st_mode):\n        return None\n    names = []\n    try:\n        with os.scandir(hooks_dir)",
                 "not stat.S_ISDIR(st.st_mode):\n        return None\n    names = []\n    try:\n        with os.scandir(hooks_dir)")):
            with self.subTest(mutant=name):
                extra = ()
                if name == "git-is-a-junction":
                    # la lista de nombres de .git tambien rechaza el enlace: el mutante la deja pasar
                    extra = (("    if status != \"ok\" or ui_config.is_link(st) or not stat.S_ISDIR(st.st_mode):\n        return None\n    names = []\n    try:\n        with os.scandir(folder)",
                              "    if status != \"ok\" or not stat.S_ISDIR(st.st_mode):\n        return None\n    names = []\n    try:\n        with os.scandir(folder)"),)
                mod = self.mutant(old, new, extra=extra)
                self.assertTrue(scenarios[name](sl_cli), name)
                self.assertFalse(scenarios[name](mod), name)


def shutil_rmtree(path):
    import shutil
    shutil.rmtree(path, ignore_errors=True)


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
    if len(calls) != 6:   # prd, backlog, sprint, release, board (c05) y planner (c37)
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


WRITER = "_release_notes_write"
WRITERS = ("_release_notes_write", "_dash_write")   # c20: la lista cerrada de funciones que llaman a ui_config.write_data_file
UI_WRITE_ORDER = ["_folder_state", "_check_destination", "_open_temporary", "_fill_temporary", "_same_identity", "_folder_state",
                  "_check_destination", "check", "_replace", "_unlink_temporary"]


def _call_names(func, wanted):
    """Los nombres de las llamadas simples de `func` que estan en `wanted`, en orden de aparicion en el texto."""
    found = [(n.lineno, n.col_offset, n.func.id) for n in ast.walk(func) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in wanted]
    return [name for _, _, name in sorted(found)]


def release_notes_problems(text):
    """La escritura de `release notes` (T3): `_release_notes_write` no usa `os` (ni sl_product, STATE_REL, ui_jobs, ui_server ni subprocess)
    y escribe con UNA llamada a ui_config.write_data_file(folder, RELEASE_NOTES_FILE, data, check) sin palabras clave, con `check` una
    lambda asignada una sola vez que llama a `_gitignore_state` y a `_release_notes_target_ok`; esas dos comprobaciones tambien se llaman
    ANTES de esa llamada. El escritor solo lo llama `_release_notes`, con (root, body), y `_release_notes` exige `exacto` y revisa el
    cuerpo (visible_escapes) ANTES de llamarlo. Nada del modulo llama a write_data_file fuera del escritor. Defensa en profundidad:
    comprueba el ORDEN de las llamadas por posicion en el texto, no por flujo de control; la garantia es la prueba de comportamiento con
    el hook de eventos. Cada problema es (clase, detalle, linea). Desde c20 hay un segundo escritor cerrado (`_dash_write`, el Dashboard):
    con la decision F3 = pisar, su impacto incluye REEMPLAZAR un archivo ajeno llamado dashboard.html en la carpeta ignorada .synclayer
    (el de las notas, en cambio, exige su marcador); lo revisa `dash_write_problems` de tests/test_sl_dashcmd.py."""
    problems = []
    tree = ast.parse(text)
    parents = {}
    for node in ast.walk(tree):
        for child in ast.iter_child_nodes(node):
            parents[id(child)] = node
    writer = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == WRITER]
    if len(writer) != 1:
        return [("writer-count", len(writer), None)]
    all_calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and tc._dotted(n.func) == "ui_config.write_data_file"]
    # c20: lista CERRADA de escritores (uno por archivo de datos); este verificador revisa a fondo el de las notas y deja el del Dashboard a
    # `dash_write_problems` (tests/test_sl_dashcmd.py). Cada escritor hace UNA llamada y ninguna otra funcion llama a write_data_file.
    owners = sorted(str(tc._enclosing_function(c, parents)) for c in all_calls)
    if owners != sorted(WRITERS):
        problems.append(("write-data-file-count", owners, None))
    calls = [c for c in all_calls if tc._enclosing_function(c, parents) == WRITER]
    for call in calls:
        names = [a.id if isinstance(a, ast.Name) else None for a in call.args]
        if names != ["folder", "RELEASE_NOTES_FILE", "data", "check"] or call.keywords:
            problems.append(("write-data-file-args", names, call.lineno))
    for node in ast.walk(writer[0]):
        if isinstance(node, ast.Name) and node.id in ("os", "sl_product", "STATE_REL", "ui_jobs", "ui_server", "subprocess"):
            parent = parents.get(id(node))
            if not (node.id == "os" and isinstance(parent, ast.Attribute) and parent.attr == "path"):   # os.path.join de las rutas: si
                problems.append(("forbidden-name", node.id, node.lineno))
    assigns = [n for n in ast.walk(writer[0]) if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "check" for t in n.targets)]
    if len(assigns) != 1 or not isinstance(assigns[0].value, ast.Lambda):
        problems.append(("check-assign", len(assigns), None))
    else:
        inside = {n.func.id for n in ast.walk(assigns[0].value) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
        if not {"_gitignore_state", "_release_notes_target_ok"} <= inside:
            problems.append(("check-body", sorted(inside), assigns[0].lineno))
    if calls:
        in_check = {id(n) for n in ast.walk(assigns[0].value)} if len(assigns) == 1 else set()
        before = [n.func.id for n in ast.walk(writer[0]) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.lineno < calls[0].lineno
                  and id(n) not in in_check and n.func.id in ("_gitignore_state", "_release_notes_target_ok")]
        if sorted(before) != ["_gitignore_state", "_release_notes_target_ok"]:
            problems.append(("checks-before-write", sorted(before), None))
    for node in ast.walk(tree):
        if isinstance(node, (ast.Name, ast.Attribute)) and (node.id if isinstance(node, ast.Name) else node.attr) == WRITER:
            if tc._enclosing_function(node, parents) not in ("_release_notes", WRITER):
                problems.append(("writer-caller", None, node.lineno))
        if isinstance(node, ast.Call) and tc._dotted(node.func) == WRITER:
            if [a.id if isinstance(a, ast.Name) else None for a in node.args] != ["root", "body"] or node.keywords:
                problems.append(("writer-args", None, node.lineno))
    notes = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_release_notes"]
    if len(notes) != 1:
        problems.append(("notes-count", len(notes), None))
    else:
        src = ast.get_source_segment(text, notes[0]) or ""
        write_at = src.find(WRITER + "(")
        for needle in ('"exacto"', "visible_escapes("):
            if src.find(needle) < 0 or src.find(needle) > write_at:
                problems.append(("before-write", needle, notes[0].lineno))
    return problems


def ui_write_problems(text):
    """ui_config.write_data_file: las llamadas de comprobacion y escritura salen en el ORDEN de UI_WRITE_ORDER (carpeta, destino,
    temporal, grabacion, identidad de la carpeta, destino otra vez, `check`, reemplazo, y el borrado del temporal), el manejador es
    `except BaseException` (incluye Ctrl+C) y solo tiene un os.replace y ningun otro os.unlink. Orden por posicion en el texto, no por
    flujo de control. Cada problema es (clase, detalle, linea)."""
    tree = ast.parse(text)
    fns = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "write_data_file"]
    if len(fns) != 1:
        return [("count", len(fns), None)]
    problems = []
    order = _call_names(fns[0], set(UI_WRITE_ORDER))
    if order != UI_WRITE_ORDER:
        problems.append(("order", order, fns[0].lineno))
    handlers = [h for h in ast.walk(fns[0]) if isinstance(h, ast.ExceptHandler)]
    if [h.type.id if isinstance(h.type, ast.Name) else None for h in handlers] != ["BaseException"]:
        problems.append(("handler", None, fns[0].lineno))
    for node in ast.walk(fns[0]):
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "os" and node.attr not in ("path", "urandom"):
            problems.append(("os-attr", node.attr, node.lineno))
    return problems


class StaticGuarantees(unittest.TestCase):
    def test_the_real_module_is_clean(self):
        text = tc.source_text()
        self.assertEqual(release_problems(text), [])
        self.assertEqual(release_notes_problems(text), [])
        self.assertEqual(len(re.findall(r"sl_product\.write_area_file\(", text)), 6)   # prd, backlog, sprint, release, board (c05) y planner (c37)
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

    def test_the_notes_verifier_catches_mutants(self):
        base = tc.source_text()
        self.assertEqual(release_notes_problems(base), [])

        def swap(old, new):
            self.assertEqual(base.count(old), 1, old)
            return base.replace(old, new)
        guard = '    if _gitignore_state(root) != "exacto":\n        _say(MSG_RELEASE_NOTES_GITIGNORE, sys.stderr)\n        return False\n    if not _release_notes_target_ok(dest):'
        mutants = {
            "second-call": base + "\nui_config.write_data_file(1, 2, 3, 4)\n",
            "call-elsewhere": base + "\ndef _sneaky(folder, data, check):\n    return ui_config.write_data_file(folder, RELEASE_NOTES_FILE, data, check)\n",
            "other-name": swap("ui_config.write_data_file(folder, RELEASE_NOTES_FILE, data, check)", "ui_config.write_data_file(folder, 'x.md', data, check)"),
            "keyword": swap("ui_config.write_data_file(folder, RELEASE_NOTES_FILE, data, check)", "ui_config.write_data_file(folder, RELEASE_NOTES_FILE, data, check=check)"),
            "no-check": swap("ui_config.write_data_file(folder, RELEASE_NOTES_FILE, data, check)", "ui_config.write_data_file(folder, RELEASE_NOTES_FILE, data, lambda: True)"),
            "weak-check": swap('check = lambda: _gitignore_state(root) == "exacto" and _release_notes_target_ok(dest)', "check = lambda: True"),
            "check-not-a-lambda": swap('check = lambda: _gitignore_state(root) == "exacto" and _release_notes_target_ok(dest)', "check = None"),
            "os-in-the-writer": swap("    data = (RELEASE_NOTES_MARKER", "    os.replace('a', 'b')\n    data = (RELEASE_NOTES_MARKER"),
            "product-in-the-writer": swap("    data = (RELEASE_NOTES_MARKER", "    sl_product.ETAG_ABSENT\n    data = (RELEASE_NOTES_MARKER"),
            "no-first-check": swap(guard, "    if not _release_notes_target_ok(dest):"),
            "dash-call-elsewhere": base + "\ndef _sneaky2(folder, page, check):\n    return ui_config.write_data_file(folder, DASH_PAGE_FILE, page, check)\n",
            "dash-second-call": swap("ui_config.write_data_file(folder, DASH_PAGE_FILE, page, check)",
                                     "ui_config.write_data_file(folder, DASH_PAGE_FILE, page, check)\n        ui_config.write_data_file(folder, DASH_PAGE_FILE, page, check)"),
            "dash-no-call": swap("ui_config.write_data_file(folder, DASH_PAGE_FILE, page, check)", "None"),
            "other-caller": base + "\ndef _sneaky(root, body):\n    return _release_notes_write(root, body)\n",
            "other-args": swap("if not _release_notes_write(root, body):", "if not _release_notes_write(root, text):"),
            "no-exact-check": swap('    if ignore != "exacto":\n        _say(MSG_RELEASE_NOTES_GITIGNORE, sys.stderr)', '    if False:\n        _say(MSG_RELEASE_NOTES_GITIGNORE, sys.stderr)'),
            "no-body-check": swap("any(visible_escapes(line) != line for line in body.split(chr(10)))", "False"),
        }
        for name, body in mutants.items():
            with self.subTest(mutant=name):
                self.assertNotEqual(body, base)
                self.assertNotEqual(release_notes_problems(body), [], name)

    def test_the_ui_helper_verifier_catches_mutants(self):
        base = tc.source_text(os.path.join(TOOLS, "ui_config.py"))
        self.assertEqual(ui_write_problems(base), [])

        def swap(old, new):
            self.assertEqual(base.count(old), 1, old)
            return base.replace(old, new)
        mutants = {
            "no-check": swap("        if check() is not True:\n            raise ConfigError(\"changed\")\n", ""),
            "check-after-replace": swap("        if check() is not True:\n            raise ConfigError(\"changed\")\n        if not _replace(tmp, dest):\n            raise ConfigError(\"replace\")\n",
                                        "        if not _replace(tmp, dest):\n            raise ConfigError(\"replace\")\n        if check() is not True:\n            raise ConfigError(\"changed\")\n"),
            "no-identity": swap("        if not _same_identity(folder_before, _folder_state(folder)):\n            raise ConfigError(\"changed\")\n", ""),
        }
        mutants["exception-only"] = base.replace("    except BaseException:\n        if owned:\n            _unlink_temporary(tmp)\n        raise\n\n\ndef _same_place",
                                                 "    except Exception:\n        if owned:\n            _unlink_temporary(tmp)\n        raise\n\n\ndef _same_place")
        mutants["os-in-helper"] = base.replace("    tmp = os.path.join(folder, \".\" + name", "    os.remove(folder)\n    tmp = os.path.join(folder, \".\" + name")
        for name, body in mutants.items():
            with self.subTest(mutant=name):
                self.assertNotEqual(body, base)
                self.assertNotEqual(ui_write_problems(body), [], name)

    def test_the_writer_module_keeps_the_shared_rules_unrelaxed(self):
        # T3 (decision del propietario): el modulo no abre, reemplaza ni borra por su cuenta: UN solo os.unlink (en _delete_owned) y ningun os.open/os.replace
        base = tc.source_text()
        self.assertEqual(len(re.findall(r"\bos\.unlink\(", base)), 1)
        for pattern in (r"\bos\.open\b", r"\bos\.replace\b", r"\bos\.write\b", r"\bos\.rename\b"):
            self.assertIsNone(re.search(pattern, base), pattern)
        for verifier in (tc.write_problems, tc.os_problems, tc.unlink_problems):
            self.assertNotEqual(verifier(base + "\ndef _release_notes_write2(tmp, flags):\n    os.open(tmp, flags, 0o600)\n    os.replace(tmp, tmp)\n    os.unlink(tmp)\n"), [])

    def test_the_six_write_calls_are_the_closed_list(self):
        tree = ast.parse(tc.source_text())
        parents = {}
        for node in ast.walk(tree):
            for child in ast.iter_child_nodes(node):
                parents[id(child)] = node
        calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and tc._dotted(n.func) == "sl_product.write_area_file"]
        self.assertEqual(sorted(tc._enclosing_function(c, parents) for c in calls),
                         ["_backlog_write", "_board_write", "_planner_write", "_prd_write", "_release_write", "_sprint_write"])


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
