"""Criterio 3 de la tarjeta c20 (T3): `sprint dashboard` con git REAL no toca `docs/product` ni cambia `git status`.

Un repositorio git temporal y aislado (variables GIT_* quitadas, GIT_CONFIG_NOSYSTEM y GIT_CONFIG_GLOBAL a devnull, HOME temporal; como
tests/test_sprint_git.py y tests/test_release_git.py) con `docs/product` (PRD, product.json y tarjetas) commiteado y la carpeta
`.synclayer` con su `.gitignore` exacto SIN versionar. Se comparan el hash del arbol de `docs/product` y la salida de
`git status --porcelain=v1 --untracked-files=all` antes y despues de correr `sprint dashboard` dos veces: deben ser iguales (ni rutas nuevas
ni modificadas); la pagina existe en `.synclayer/dashboard.html` y queda ignorada (`git status --ignored`, `git check-ignore`,
`git ls-files`). El estado invalido y el `.gitignore` ausente van en pruebas aparte, cada una con su repositorio. Se salta sin `git`.
Lo que NO prueba: la skill (texto) ni que `exacto` impida versionar la pagina con `git add -f` en un repositorio ajeno.
El archivo es ASCII y no lleva ningun nombre de agente como literal (esta en PARAMETRIZED de tests/test_rename.py).
"""

import ast
import os
import shutil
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
import test_sl_cli as tc  # noqa: E402
import test_sl_dashcmd as tdc  # noqa: E402
import test_sl_sprint as ts  # noqa: E402

GIT = shutil.which("git")   # ruta absoluta, una sola vez: todas las llamadas a git la usan
STATUS = ("status", "--porcelain=v1", "--untracked-files=all")
NOW1 = "2099-01-01T05:00:00Z"
NOW2 = "2099-01-01T06:00:00Z"


def subprocess_problems(text):
    """Toda llamada a `subprocess` del texto lanza `[GIT] + ...` (git por su ruta absoluta) o `[sys.executable, ...]`; cualquier otra
    cosa, o una llamada `shell=True`, es un problema. Defensa en profundidad (se esquiva): la garantia es el hook de eventos de
    tests/test_sl_dashcmd.py. Cada problema es (linea, detalle)."""
    problems = []
    for node in ast.walk(ast.parse(text)):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name)
                and node.func.value.id == "subprocess"):
            continue
        first = node.args[0] if node.args else None
        ok = False
        if isinstance(first, ast.BinOp) and isinstance(first.op, ast.Add) and isinstance(first.left, ast.List):
            first = first.left
        if isinstance(first, ast.List) and first.elts:
            head = first.elts[0]
            ok = (isinstance(head, ast.Name) and head.id == "GIT") or (
                isinstance(head, ast.Attribute) and isinstance(head.value, ast.Name) and head.value.id == "sys" and head.attr == "executable")
        if not ok:
            problems.append((node.lineno, "otra-orden"))
        if any(k.arg == "shell" for k in node.keywords):
            problems.append((node.lineno, "shell"))
    return problems


@unittest.skipUnless(GIT, "git no esta en el PATH")
class DashGit(ts.Base):
    def setUp(self):
        super().setUp()
        self.addCleanup(pr.rmtree_ro, self.tmp)   # registrada despues de la de la base: corre antes (git deja objetos de solo lectura)
        # ninguna variable GIT_* del entorno real (GIT_DIR, GIT_WORK_TREE, GIT_INDEX_FILE...) puede llegar a estos git
        self.env = dict((k, v) for k, v in os.environ.items() if not k.upper().startswith("GIT_"))
        self.env.update({"GIT_CEILING_DIRECTORIES": os.path.dirname(self.tmp), "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull,
                         "HOME": self.home, "USERPROFILE": self.home, "XDG_CONFIG_HOME": os.path.join(self.home, "xdg"),
                         "GIT_TERMINAL_PROMPT": "0"})
        os.rmdir(os.path.join(self.proj, ".git"))   # la base crea una carpeta .git vacia: aqui va un repositorio de verdad
        self.git("init", "-q")
        self.git("symbolic-ref", "HEAD", "refs/heads/main")
        for key, value in (("user.name", "Test"), ("user.email", "test@example.invalid"), ("core.autocrlf", "false"),
                           ("commit.gpgsign", "false"), ("core.safecrlf", "false")):
            self.git("config", key, value)
        self.syn = os.path.join(self.proj, ".synclayer")
        self.dest = os.path.join(self.syn, "dashboard.html")

    def git(self, *args, check=True):
        proc = subprocess.run([GIT] + list(args), cwd=self.proj, env=self.env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, timeout=60)
        out, err = proc.stdout.decode("utf-8"), proc.stderr.decode("utf-8")
        if check:
            self.assertEqual(proc.returncode, 0, "git %s: %s" % (" ".join(args), err))
        return proc.returncode, out, err

    def committed_project(self, gitignore=b"*\n"):
        """Sprint abierto con c01 y c02 y TODO `docs/product` commiteado en `main`; `.synclayer/.gitignore` (si se da) sin versionar."""
        self.open_sprint()
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "initial")
        if gitignore is not None:
            os.makedirs(self.syn, exist_ok=True)
            with open(os.path.join(self.syn, ".gitignore"), "wb") as handle:
                handle.write(gitignore)

    def observe(self):
        """(hash del arbol de docs/product, salida de git status, HEAD)."""
        code, out, err = self.git(*STATUS)
        self.assertEqual(err, "")
        return tc.tree_hash(self.area), out, self.git("rev-parse", "HEAD")[1].strip()

    def dashboard(self, now):
        return self.sin_process(sl_cli, ["dashboard"], None, now)

    def test_two_runs_change_neither_docs_product_nor_git_status(self):
        self.committed_project()
        before = self.observe()
        self.assertEqual(before[1], "")   # punto de partida: nada pendiente (el .gitignore de .synclayer se ignora a si mismo)
        for now in (NOW1, NOW2):
            code, out, err = self.dashboard(now)
            self.assertEqual((code, err), (0, ""), out)
        after = self.observe()
        self.assertEqual(after, before)                 # mismo hash de docs/product, MISMA salida de git status (vacia) y mismo HEAD
        self.assertEqual(after[1], "")                  # ni rutas nuevas ni modificadas
        self.assertTrue(os.path.isfile(self.dest))
        with open(self.dest, "rb") as handle:
            self.assertTrue(handle.read().startswith(sl_cli.sl_dashpage.PAGE_PREFIX))
        self.assertEqual(sorted(os.listdir(self.syn)), [".gitignore", "dashboard.html"])
        # la pagina queda ignorada y no versionada
        ignored = self.git("status", "--porcelain=v1", "--ignored", "--untracked-files=all")[1].splitlines()
        self.assertIn("!! .synclayer/dashboard.html", ignored)
        self.assertEqual(self.git("check-ignore", "-q", ".synclayer/dashboard.html", check=False)[0], 0)
        tracked = self.git("ls-files")[1].splitlines()
        self.assertFalse([p for p in tracked if p.endswith("dashboard.html") or p.startswith(".synclayer")], tracked)

    def test_the_page_shows_the_card_state_that_git_holds(self):
        # tras mover una tarjeta y commitear, la pagina refleja el estado y git sigue sin ver cambios por la pagina
        self.committed_project()
        code, out, err = self.sin_process(sl_cli, ["move", "c01", "doing"], None, NOW1)
        self.assertEqual((code, err), (0, ""), out)
        self.git("add", "--", "docs/product")
        self.git("commit", "-q", "-m", "product: doing", "--", "docs/product")
        before = self.observe()
        self.assertEqual(self.dashboard(NOW2)[0], 0)
        self.assertEqual(self.observe(), before)
        self.assertEqual(before[1], "")
        # la tarjeta movida y commiteada aparece en la seccion correcta de la pagina, y ya no en la de por hacer
        with open(self.dest, "rb") as handle:
            page = handle.read()
        self.assertIn("c01", tdc.keys_in(page, "en-curso"))
        self.assertNotIn("c01", tdc.keys_in(page, "por-hacer"))

    def test_an_invalid_state_still_leaves_docs_product_and_git_status_alone(self):
        # repositorio propio: product.json roto y commiteado, para no mezclar el diff con el del caso valido
        self.committed_project()
        with open(self.state_path, "wb") as handle:
            handle.write(b"{ roto")
        self.git("add", "--", "docs/product")
        self.git("commit", "-q", "-m", "broken state", "--", "docs/product")
        before = self.observe()
        self.assertEqual(before[1], "")
        for now in (NOW1, NOW2):
            code, out, err = self.dashboard(now)
            self.assertEqual((code, err), (0, ""), out)
        self.assertEqual(self.observe(), before)
        self.assertTrue(os.path.isfile(self.dest))
        self.assertIn("!! .synclayer/dashboard.html", self.git("status", "--porcelain=v1", "--ignored", "--untracked-files=all")[1].splitlines())

    def test_an_absent_gitignore_writes_no_page_and_git_status_does_not_change(self):
        self.committed_project(gitignore=None)
        before = self.observe()
        code, out, err = self.dashboard(NOW1)
        self.assertEqual((code, out.splitlines()[-1:]), (1, ["Gitignore de .synclayer: ausente"]), err)
        self.assertEqual(err, sl_cli.MSG_DASH_GITIGNORE + "\n")
        self.assertFalse(os.path.exists(self.syn))
        self.assertEqual(self.observe(), before)

    def test_the_comparison_sees_a_hand_written_change_under_docs_product(self):
        # control de mutacion: sin esto, `iguales` no probaria que la comparacion mira lo que debe
        self.committed_project()
        before = self.observe()
        with open(os.path.join(self.area, "extra.md"), "wb") as handle:
            handle.write(b"x\n")
        changed = self.observe()
        self.assertNotEqual(changed[0], before[0])
        self.assertNotEqual(changed[1], before[1])
        os.remove(os.path.join(self.area, "extra.md"))
        with open(os.path.join(self.area, "cards", "c01-a.md"), "ab") as handle:
            handle.write(b"x\n")
        edited = self.observe()
        self.assertNotEqual(edited[0], before[0])
        self.assertIn("docs/product/cards/c01-a.md", edited[1])

    def test_a_mutant_that_writes_under_docs_product_is_seen_by_the_comparison(self):
        self.committed_project()
        before = self.observe()
        real = sl_cli._dash_write

        def sloppy(root, page):
            with open(os.path.join(root, "docs", "product", "dashboard.md"), "wb") as handle:
                handle.write(b"x\n")
            return real(root, page)
        with mock.patch.object(sl_cli, "_dash_write", sloppy):
            self.assertEqual(self.dashboard(NOW1)[0], 0)
        after = self.observe()
        self.assertNotEqual(after[0], before[0])
        self.assertNotEqual(after[1], before[1])


class StaticSubprocess(unittest.TestCase):
    def test_every_subprocess_call_of_this_file_launches_git_or_the_interpreter(self):
        with open(os.path.abspath(__file__), "rb") as handle:
            text = handle.read().decode("ascii")
        self.assertEqual(subprocess_problems(text), [])
        self.assertIn("subprocess.run(", text)

    def test_the_verifier_catches_mutants(self):
        base = "import subprocess\nsubprocess.run([GIT] + list(a))\nsubprocess.run([sys.executable, 'x'])\n"
        self.assertEqual(subprocess_problems(base), [])
        for label, body in (("gh", base + "subprocess.run(['gh', 'x'])\n"),
                            ("string", base + "subprocess.run('git status')\n"),
                            ("shell", base + "subprocess.run([GIT, 'x'], shell=True)\n"),
                            ("relative", base + "subprocess.run(['git', 'x'])\n"),
                            ("popen", base + "subprocess.Popen(['rm', 'x'])\n")):
            with self.subTest(mutant=label):
                self.assertNotEqual(subprocess_problems(body), [])


if __name__ == "__main__":
    unittest.main()
