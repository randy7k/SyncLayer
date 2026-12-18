"""B7 de la Fase 13B (T9): las ordenes de git de `/sl-release` (plan 3.4), ejecutadas de verdad.

Cada orden de la lista cerrada `RELEASE_ALLOWED` de `tools/build_commands.py` (todas menos `gh`) corre contra un repositorio git REAL y
temporal con DOS remotos `bare` temporales (`origin` y `publico`, carpetas locales: ninguna red), con los valores sustituidos desde
lineas reales de `sl_cli release` (la version de `Version: a -> b`, la rama de `Rama de integracion:` y el remoto de `Remoto:`) y
validados antes con las mismas formas que exige la skill (SemVer, `valid_integration_branch`, `valid_remote` y que el remoto salga como
linea EXACTA de `git remote`). Git va aislado como en tests/test_sprint_git.py: variables GIT_* quitadas, GIT_CONFIG_NOSYSTEM y
GIT_CONFIG_GLOBAL a devnull, HOME temporal. Se salta sin `git` en el PATH.

`gh` NUNCA se ejecuta: el ayudante `L` solo corre lineas que empiezan por `git` (y las lanza con la ruta absoluta de git), rechaza las de
`gh` con un error y una prueba estatica comprueba que ninguna llamada a `subprocess` de este archivo lanza otra cosa que `[GIT] + ...`.
La prueba de la cadena completa (`test_every_git_line...`) exige que el conjunto de plantillas ejecutadas sea igual a las lineas de git de
`RELEASE_ALLOWED`. Los hijos de `sl_cli` y de git corren sin GH_TOKEN, GITHUB_TOKEN ni SSH_AUTH_SOCK (el entorno del proceso se
restaura al terminar cada prueba; `tc.run` global no cambia).
Lo que NO prueba: la skill es texto y la sesion del modelo no corre aqui; tampoco `gh release create` ni GitHub. La parte de la skill
(las tres preguntas, el aviso de varios remotos) la fijan las pruebas de presencia de frases de tests/test_commands.py.
El archivo es ASCII y no lleva ningun nombre de agente como literal (esta en PARAMETRIZED de tests/test_rename.py).
"""

import ast
import os
import re
import shlex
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

import build_commands as bc  # noqa: E402
import product_ref as pr  # noqa: E402
import sl_product as sp  # noqa: E402
import test_sl_release as tr  # noqa: E402

TC = tr.tc

GIT = shutil.which("git")   # ruta absoluta, una sola vez: todas las llamadas a git la usan
SECRET_ENV = ("GH_TOKEN", "GITHUB_TOKEN", "SSH_AUTH_SOCK")   # nada de esto llega a git ni a los hijos de sl_cli
SEMVER_RE = re.compile(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\Z")
VALUE_CHECKS = {
    "X.Y.Z": lambda v: SEMVER_RE.match(v) is not None,
    "rama-de-integracion": sp.valid_integration_branch,
    "remoto": lambda v: v == sp.DEFAULT_REMOTE or sp.valid_remote(v),   # `origin` es el valor por defecto: valid_remote lo rechaza a proposito
}


def remote_listed(name, remote_output):
    """La comprobacion exacta de la skill: el nombre debe ser una linea COMPLETA de la salida de `git remote`."""
    return name in remote_output.splitlines()


@unittest.skipUnless(GIT, "git no esta en el PATH")
class ReleaseGit(tr.RBase):
    def setUp(self):
        super().setUp()
        self.addCleanup(pr.rmtree_ro, self.tmp)   # registrada despues de la de la base: corre antes (git deja objetos de solo lectura)
        patch = mock.patch.dict(os.environ)   # los hijos de sl_cli (tc.run copia os.environ) tampoco ven las credenciales
        patch.start()
        self.addCleanup(patch.stop)
        for name in SECRET_ENV:
            os.environ.pop(name, None)
        self.executed = set()
        # ninguna variable GIT_* del entorno real (GIT_DIR, GIT_WORK_TREE, GIT_INDEX_FILE...) puede llegar a estos git
        self.env = dict((k, v) for k, v in os.environ.items() if not k.upper().startswith("GIT_"))
        self.env.update({"GIT_CEILING_DIRECTORIES": os.path.dirname(self.tmp), "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull,
                         "HOME": self.home, "USERPROFILE": self.home, "XDG_CONFIG_HOME": os.path.join(self.home, "xdg"),
                         "GIT_TERMINAL_PROMPT": "0"})
        os.rmdir(os.path.join(self.proj, ".git"))   # la base crea una carpeta .git vacia: aqui va un repositorio de verdad
        self.git("init", "-q")
        self.git("symbolic-ref", "HEAD", "refs/heads/main")
        for key, value in (("user.name", "Test"), ("user.email", "test@example.invalid"), ("core.autocrlf", "false"),
                           ("commit.gpgsign", "false"), ("tag.gpgsign", "false"), ("core.safecrlf", "false")):
            self.git("config", key, value)
        self.bare = {}
        for name in ("origin", "publico"):
            path = os.path.join(self.tmp, "remotes", name + ".git")
            os.makedirs(path)
            self.git("init", "--bare", "-q", path, cwd=self.tmp)
            self.bare[name] = path
            self.git("remote", "add", name, path)
        self.home_before = TC.tree_hash(self.home)

    def tearDown(self):
        self.assertEqual(TC.tree_hash(self.home), self.home_before)   # ni git ni sl_cli tocaron la carpeta personal

    # -- git --
    def git(self, *args, check=True, cwd=None):
        proc = subprocess.run([GIT] + list(args), cwd=cwd or self.proj, env=self.env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, timeout=60)
        out, err = proc.stdout.decode("utf-8"), proc.stderr.decode("utf-8")
        if check:
            self.assertEqual(proc.returncode, 0, "git %s: %s" % (" ".join(args), err))
        return proc.returncode, out, err

    def L(self, template, **values):
        """Corre UNA orden de la lista cerrada con los valores sustituidos (validados como los valida la skill). Nunca `gh`."""
        self.assertIn(template, bc.RELEASE_ALLOWED)
        line = template
        for name, value in values.items():
            self.assertTrue(VALUE_CHECKS[name](value), "valor invalido para %s: %r" % (name, value))
            self.assertIn("<%s>" % name, line)
            line = line.replace("<%s>" % name, value)
        self.assertNotRegex(line, r"<[A-Za-z.-]+>", "marcador sin sustituir")
        argv = shlex.split(line)
        self.assertEqual(argv[0], "git", "solo se ejecuta git en estas pruebas: %r" % argv[:1])
        self.executed.add(template)
        return self.git(*argv[1:], check=False)

    def bare_refs(self, name):
        code, out, err = self.git("for-each-ref", "--format=%(refname)", cwd=self.bare[name], check=False)
        # el bare no es el repositorio de trabajo: --git-dir implicito por estar dentro de el
        self.assertEqual((code, err), (0, ""))
        return sorted(out.split())

    def bare_git(self, name, *args):
        return self.git("--git-dir=" + self.bare[name], *args)[1].strip()

    def head(self):
        return self.git("rev-parse", "HEAD")[1].strip()

    def subject(self):
        return self.git("log", "-1", "--format=%s")[1].strip()

    def clean(self):
        code, out, err = self.L("git status --porcelain=v1 --untracked-files=all")
        self.assertEqual((code, err), (0, ""))
        return out.strip() == ""

    # -- el recorrido de /sl-release hasta el push, con valores de lineas reales de sl_cli --
    def base_commit(self):
        if self.git("rev-parse", "--verify", "-q", "HEAD", check=False)[0] == 0:
            return
        self.put_history(tr.history_text("1.0.0", older=()))
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "initial")

    def confirm(self, *args):
        code, out, err = self.rcli(*args)
        self.assertEqual((code, err), (0, ""), out)
        token = tr.TOKEN_RE.findall(out)
        self.assertEqual(len(token), 1, out)
        code, out2, err = self.rcli(*(list(args) + ["--confirm", token[0]]))
        self.assertEqual((code, err), (0, ""), out2)
        return out

    def label(self, out, label):
        found = [l[len(label) + 2:] for l in out.splitlines() if l.startswith(label + ": ")]
        self.assertEqual(len(found), 1, out)
        return found[0]

    def register_release(self, remote="publico"):
        """init, remote y cut con sl_cli y los tres commits de la skill; devuelve (version, rama, remoto) leidos de lineas de sl_cli."""
        self.base_commit()
        self.assertEqual(self.L("git branch --show-current")[1].strip(), "main")
        self.confirm("init", "main")
        self.assertEqual(self.L("git add -- docs/product")[0], 0)
        code, out, err = self.L('git commit -m "product: release init" -- docs/product')
        self.assertEqual(code, 0, err)
        self.assertEqual(self.subject(), "product: release init")
        self.assertTrue(self.clean())
        self.confirm("remote", remote)
        self.assertEqual(self.L("git add -- docs/product")[0], 0)
        code, out, err = self.L('git commit -m "product: release remote" -- docs/product')
        self.assertEqual(code, 0, err)
        self.assertEqual(self.subject(), "product: release remote")
        self.assertTrue(self.clean())
        # el agente de documentacion renombra [Sin publicar]: HISTORY.md queda modificado y sin commit
        self.put_history(tr.history_text("1.1.0", older=("1.0.0",)))
        preview = self.confirm("cut", "minor")
        new = self.label(preview, "Version").split(" -> ")[1]
        self.assertEqual(self.label(preview, "Etiqueta"), "v" + new)
        status = "\n".join(self.lines())
        branch = self.label(status, "Rama de integracion")
        shown = self.label(status, "Remoto")
        self.assertEqual(self.label(status, "Version"), new)
        return new, branch, shown.split(" ")[0]

    def release_and_tag(self, remote="publico"):
        version, branch, shown = self.register_release(remote)
        self.assertEqual((version, branch, shown), ("1.1.0", "main", remote))
        code, out, err = self.L("git tag --list v<X.Y.Z>", **{"X.Y.Z": version})
        self.assertEqual((code, out.strip()), (0, ""))   # la etiqueta no existe
        self.assertEqual(self.L("git add -- docs/product HISTORY.md")[0], 0)
        code, out, err = self.L('git commit -m "release: v<X.Y.Z>" -- docs/product HISTORY.md', **{"X.Y.Z": version})
        self.assertEqual(code, 0, err)
        self.assertEqual(self.subject(), "release: v" + version)
        self.assertTrue(self.clean())
        code, out, err = self.L('git tag -a v<X.Y.Z> -m "v<X.Y.Z>"', **{"X.Y.Z": version})
        self.assertEqual(code, 0, err)
        listed = self.L("git remote")[1]   # como la skill: el remoto de product.json debe ser una linea EXACTA
        self.assertTrue(remote_listed(shown, listed), listed)
        return version, branch, shown

    def push(self, version, branch, remote):
        template = next(l for l in bc.RELEASE_LINES if l.startswith("git push "))
        return self.L(template, **{"X.Y.Z": version, "rama-de-integracion": branch, "remoto": remote})

    def test_the_commit_the_annotated_tag_and_the_push_leave_the_refs_only_in_the_configured_remote(self):
        version, branch, remote = self.release_and_tag()
        self.assertEqual(self.git("cat-file", "-t", "refs/tags/v" + version)[1].strip(), "tag")   # anotada, no ligera
        self.assertEqual(self.git("log", "-1", "--format=%s", "refs/tags/v" + version)[1].strip(), "release: v" + version)
        self.assertEqual(self.git("tag", "--list", "-n1", "v" + version)[1].split(None, 1)[1].strip(), "v" + version)
        self.assertEqual((self.bare_refs("origin"), self.bare_refs("publico")), ([], []))   # nada salio antes del push
        code, out, err = self.push(version, branch, remote)
        self.assertEqual(code, 0, err)
        self.assertEqual(self.bare_refs("publico"), ["refs/heads/main", "refs/tags/v" + version])
        self.assertEqual(self.bare_refs("origin"), [])   # el otro remoto no recibio nada
        self.assertEqual(self.bare_git("publico", "rev-parse", "refs/heads/main"), self.head())
        self.assertEqual(self.bare_git("publico", "cat-file", "-t", "refs/tags/v" + version), "tag")
        self.assertEqual(self.bare_git("publico", "rev-parse", "refs/tags/v" + version + "^{commit}"), self.head())
        self.assertTrue(self.clean())

    def test_the_default_remote_origin_receives_the_push_when_product_json_has_no_remote_key(self):
        self.base_commit()
        self.confirm("init", "main")
        self.git("add", "--", "docs/product")
        self.git("commit", "-q", "-m", "init", "--", "docs/product")
        self.put_history(tr.history_text("1.1.0", older=("1.0.0",)))
        preview = self.confirm("cut", "minor")
        version = self.label(preview, "Version").split(" -> ")[1]
        status = "\n".join(self.lines())
        self.assertIn("Remoto: origin (por defecto)", status.splitlines())
        remote = self.label(status, "Remoto").split(" ")[0]
        self.assertEqual(self.L("git add -- docs/product HISTORY.md")[0], 0)
        self.assertEqual(self.L('git commit -m "release: v<X.Y.Z>" -- docs/product HISTORY.md', **{"X.Y.Z": version})[0], 0)
        self.assertEqual(self.L('git tag -a v<X.Y.Z> -m "v<X.Y.Z>"', **{"X.Y.Z": version})[0], 0)
        code, out, err = self.push(version, self.label(status, "Rama de integracion"), remote)
        self.assertEqual(code, 0, err)
        self.assertEqual(self.bare_refs("origin"), ["refs/heads/main", "refs/tags/v" + version])
        self.assertEqual(self.bare_refs("publico"), [])

    def test_the_push_does_not_follow_other_tags(self):
        """--no-follow-tags: una etiqueta anotada anterior que apunta a un commit empujado NO viaja con el push."""
        self.git("config", "push.followTags", "true")   # sin --no-follow-tags la configuracion haria viajar las anotadas
        self.base_commit()
        self.git("tag", "-a", "v0.9.0", "-m", "old")   # anotada, sobre un commit que el push enviara
        version, branch, remote = self.release_and_tag()
        code, out, err = self.push(version, branch, remote)
        self.assertEqual(code, 0, err)
        self.assertEqual(self.bare_refs("publico"), ["refs/heads/main", "refs/tags/v" + version])
        self.assertEqual(self.git("tag", "--list")[1].split(), ["v0.9.0", "v" + version])   # sigue solo en local

    def test_an_atomic_push_that_fails_leaves_nothing_in_the_remote(self):
        version, branch, remote = self.release_and_tag()
        # el remoto ya tiene una etiqueta con ese nombre sobre otro commit: el push (sin --force) se rechaza y --atomic no deja la rama
        self.git("push", "-q", "publico", "HEAD~1:refs/heads/side")   # un commit previo, para tener un objeto en el remoto
        sha = self.git("rev-parse", "HEAD~1")[1].strip()
        self.git("--git-dir=" + self.bare["publico"], "tag", "v" + version, sha)
        code, out, err = self.push(version, branch, remote)
        self.assertNotEqual(code, 0)
        self.assertEqual(self.bare_refs("publico"), ["refs/heads/side", "refs/tags/v" + version])   # ni la rama ni la etiqueta nueva
        self.assertEqual(self.bare_git("publico", "rev-parse", "refs/tags/v" + version), sha)

    # -- `git remote` y la comprobacion exacta --
    def test_git_remote_lists_both_names_one_per_line_and_never_a_path(self):
        code, out, err = self.L("git remote")
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(sorted(out.splitlines()), ["origin", "publico"])
        self.assertTrue(out.endswith("\n"))
        for path in self.bare.values():
            self.assertNotIn(path, out)
            self.assertNotIn(os.path.basename(path), out)
        self.assertNotIn(self.tmp, out)
        self.assertNotIn(os.sep, out)
        self.assertNotIn("/", out)

    def test_git_remote_with_one_remote_lists_one_line(self):
        self.git("remote", "remove", "publico")
        code, out, err = self.L("git remote")
        self.assertEqual((code, out, err), (0, "origin\n", ""))

    def test_the_exact_check_detects_a_name_that_is_not_listed(self):
        out = self.L("git remote")[1]
        for name in ("origin", "publico"):
            self.assertTrue(remote_listed(name, out), name)
        for name in ("fork", "publi", "publico2", "origin ", "Origin", "", "origin\npublico"):
            self.assertFalse(remote_listed(name, out), repr(name))
        self.git("remote", "remove", "publico")
        self.assertFalse(remote_listed("publico", self.L("git remote")[1]))
        self.assertTrue(remote_listed("origin", self.L("git remote")[1]))

    def test_a_remote_set_in_product_json_but_missing_in_git_is_caught_after_sl_cli_accepts_it(self):
        """sl_cli valida el texto del nombre, no si existe: la comprobacion con `git remote` es la de la skill."""
        self.base_commit()
        self.confirm("init", "main")
        self.confirm("remote", "fork")
        status = "\n".join(self.lines())
        shown = self.label(status, "Remoto").split(" ")[0]
        self.assertEqual(shown, "fork")
        self.assertFalse(remote_listed(shown, self.L("git remote")[1]))

    def test_the_push_to_a_remote_that_does_not_exist_fails_and_writes_nothing(self):
        version, branch, remote = self.release_and_tag()
        code, out, err = self.push(version, branch, "fork")
        self.assertNotEqual(code, 0)
        self.assertEqual((self.bare_refs("origin"), self.bare_refs("publico")), ([], []))

    # -- las listas y el runner --
    def test_every_git_line_of_the_closed_list_runs_in_the_chain_and_gh_is_refused_for_the_right_reason(self):
        self.release_and_tag()
        self.clean()
        self.assertEqual(self.executed, {l for l in bc.RELEASE_ALLOWED if l.split()[0] == "git" and not l.startswith("git push")})
        self.push("1.1.0", "main", "publico")
        git_lines = {l for l in bc.RELEASE_ALLOWED if l.split()[0] == "git"}
        self.assertEqual(self.executed, git_lines)   # las once lineas de git de la lista cerrada, ni una mas ni una menos
        gh_lines = [l for l in bc.RELEASE_ALLOWED if l.split()[0] == "gh"]
        self.assertEqual(len(gh_lines), 2)
        self.assertEqual(len(git_lines) + len(gh_lines), len(bc.RELEASE_ALLOWED))
        for line in gh_lines:
            with self.assertRaisesRegex(AssertionError, "solo se ejecuta git"):
                self.L(line, **({"X.Y.Z": "1.2.3"} if "<X.Y.Z>" in line else {}))
        self.assertEqual(self.executed, git_lines)   # lo rechazado no cuenta como ejecutado

    def test_values_outside_the_validated_forms_are_refused_before_running_anything(self):
        push = next(l for l in bc.RELEASE_LINES if l.startswith("git push "))
        good = {"X.Y.Z": "1.2.3", "rama-de-integracion": "main", "remoto": "origin"}
        for name, bad in (("X.Y.Z", "1.2"), ("X.Y.Z", "v1.2.3"), ("remoto", "Origin"), ("remoto", "-f"), ("rama-de-integracion", "refs/heads/x")):
            values = dict(good)
            values[name] = bad
            with self.subTest(name=name, bad=bad):
                with self.assertRaisesRegex(AssertionError, "valor invalido para %s" % re.escape(name)):
                    self.L(push, **values)
        with self.assertRaises(AssertionError):
            self.L("git push --force origin main")   # fuera de la lista cerrada
        self.assertEqual(self.executed, set())


class GhIsNeverExecuted(unittest.TestCase):
    """Sin git: ninguna llamada a subprocess de este archivo lanza `gh`, y el ayudante solo corre lineas de git."""

    def test_every_subprocess_call_of_this_file_launches_git_or_the_interpreter(self):
        with open(os.path.join(HERE, "test_release_git.py"), encoding="ascii") as f:
            tree = ast.parse(f.read())
        calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                 and isinstance(n.func.value, ast.Name) and n.func.value.id == "subprocess"]
        self.assertTrue(calls)
        for call in calls:
            first = ast.unparse(call.args[0]) if call.args else ""
            self.assertTrue(first.startswith("[GIT]"), first)
        names = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id == "shutil"}
        self.assertEqual(names, {"which"})
        which = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and ast.unparse(n.func) == "shutil.which"]
        self.assertEqual([ast.unparse(c.args[0]) for c in which], ["'git'"])

    def test_the_release_lines_with_gh_are_exactly_the_two_of_the_plan(self):
        gh = [l for l in bc.RELEASE_LINES if l.split()[0] == "gh"]
        self.assertEqual(gh, ["gh --version",
                              'gh release create v<X.Y.Z> --verify-tag --title "v<X.Y.Z>" --notes-file .synclayer/release-notes.md'])

    def test_the_push_line_has_the_exact_form_of_the_plan(self):
        push = [l for l in bc.RELEASE_LINES if l.startswith("git push")]
        self.assertEqual(push, ["git push --atomic --no-follow-tags --recurse-submodules=no <remoto> refs/heads/<rama-de-integracion> "
                                "refs/tags/v<X.Y.Z>"])
        for forbidden in ("--force", " -f", "--force-with-lease", "--tags", "--all", "--mirror", "--delete", "--no-verify", "+refs"):
            self.assertNotIn(forbidden, push[0])


if __name__ == "__main__":
    unittest.main()
