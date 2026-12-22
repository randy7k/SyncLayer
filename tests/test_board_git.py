"""Pruebas de las ordenes de git de la skill `board` con git REAL (tarjeta c05, T7; solo biblioteca estandar).

Cada orden de git de la lista cerrada `BOARD_ALLOWED` de `tools/build_commands.py` corre contra un repositorio temporal con git aislado
(variables GIT_* quitadas, GIT_CONFIG_NOSYSTEM y GIT_CONFIG_GLOBAL a devnull, HOME temporal): `git branch --show-current`, `git status`,
`git add -- docs/product/board.json`, el commit `product: board init`, `git add -- docs/product/board-map.json` y el commit
`product: board map <clave>` y `product: board unmap <clave>`. Los archivos que se commitean los escribe el propio comando (`board init`, `board write`) con el
transporte simulado `FakeTrello` inyectado en proceso (`sl_cli._BOARD_TRANSPORT`); `<clave>` sale de una linea `Escritura:` real y se valida
como la skill (`sp.valid_key`: c mas 2 a 4 cifras); la rama, de `Rama de integracion:` y de `git branch --show-current`. Se comprueba que
cada commit toca SOLO la ruta de su pathspec dentro de docs/product, aunque haya otros cambios sin commitear. Ninguna prueba abre red,
usa `gh` ni una credencial literal (se generan por corrida; GH_TOKEN, GITHUB_TOKEN y SSH_AUTH_SOCK se quitan del entorno). Se salta sin git.
El archivo es ASCII y no lleva ningun nombre de agente como literal (esta en PARAMETRIZED de tests/test_rename.py).
"""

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
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import build_commands as bc  # noqa: E402
import sl_boardmap as bm  # noqa: E402
import product_ref as pr  # noqa: E402
import sl_product as sp  # noqa: E402
import test_sl_board_engine as eng  # noqa: E402

GIT = shutil.which("git")   # ruta absoluta, una sola vez: todas las llamadas a git la usan
SECRET_ENV = ("GH_TOKEN", "GITHUB_TOKEN", "SSH_AUTH_SOCK")
VALUE_CHECKS = {"clave": sp.valid_key}
BOARD_REL = "docs/product/board.json"
MAP_REL = "docs/product/board-map.json"
BRANCH_RE = re.compile(r"Rama de integracion: (.+)\Z")


@unittest.skipUnless(GIT, "git no esta en el PATH")
class BoardGit(eng.EBase):
    def setUp(self):
        super().setUp()
        self.addCleanup(pr.rmtree_ro, self.tmp)   # registrada despues de la de la base: corre antes (git deja objetos de solo lectura)
        patch = mock.patch.dict(os.environ)
        patch.start()
        self.addCleanup(patch.stop)
        for name in SECRET_ENV:
            os.environ.pop(name, None)
        self.executed = set()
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
        os.remove(self.board_path())   # EBase da de alta el tablero: aqui lo hace `board init`
        with open(os.path.join(self.proj, "other.txt"), "wb") as f:
            f.write(b"ajeno\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "initial")
        self.home_before = eng.tcmd.tc.tree_hash(self.home)

    def tearDown(self):
        self.assertEqual(eng.tcmd.tc.tree_hash(self.home), self.home_before)   # ni git ni sl_cli tocaron la carpeta personal

    # -- git --
    def git(self, *args, check=True):
        proc = subprocess.run([GIT] + list(args), cwd=self.proj, env=self.env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, timeout=60)
        out, err = proc.stdout.decode("utf-8"), proc.stderr.decode("utf-8")
        if check:
            self.assertEqual(proc.returncode, 0, "git %s: %s" % (" ".join(args), err))
        return proc.returncode, out, err

    def L(self, template, **values):
        """Corre UNA orden de la lista cerrada con los valores sustituidos (validados como los valida la skill). Nunca `gh`."""
        self.assertIn(template, bc.BOARD_ALLOWED)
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

    def unmap_c02(self):
        """Lo que `board unmap c02` deja en disco: el mapa sin la entrada (el 404 real es de otra prueba; aqui solo importa el commit)."""
        path = os.path.join(self.proj, *MAP_REL.split("/"))
        with open(path, "rb") as f:
            mapping = bm.parse_map(f.read().decode("ascii"))
        del mapping["cards"]["c02"]
        with open(path, "wb") as f:
            f.write(bm.serialize_map(mapping).encode("ascii"))

    def status(self):
        code, out, err = self.L("git status --porcelain=v1 --untracked-files=all")
        self.assertEqual((code, err), (0, ""))
        return out.splitlines()

    def changed(self):
        return self.git("show", "--name-only", "--format=", "HEAD")[1].split()

    def subject(self):
        return self.git("log", "-1", "--format=%s")[1].strip()

    def integration_ok(self):
        """El control de la skill antes de escribir: rama actual = `Rama de integracion:` (o `sin fijar`), nunca card/..., arbol limpio."""
        code, out, err = self.L("git branch --show-current")
        self.assertEqual((code, err), (0, ""))
        current = out.strip()
        self.assertFalse(current.startswith("card/"))
        shown = self.run_board()[1].splitlines()
        wanted = [BRANCH_RE.fullmatch(l).group(1) for l in shown if BRANCH_RE.fullmatch(l)]
        self.assertEqual(len(wanted), 1, shown)
        if wanted[0] != "sin fijar":
            self.assertTrue(sp.valid_integration_branch(wanted[0]), wanted[0])
            self.assertEqual(current, wanted[0])
        else:
            self.assertEqual(current, "main")
        self.assertEqual(self.status(), [])

    def init_board(self):
        code, out, err = self.run_board("init", eng.LIST_A)
        self.assertEqual((code, err), (0, ""), out)
        found = eng.tcmd.INIT_RE.findall(out)
        self.assertEqual(len(found), 1, out)
        code, out, err = self.run_board("init", eng.LIST_A, "--confirm", found[0])
        self.assertEqual((code, err), (0, ""), out)

    def write_key(self, key):
        code, found, out, err = self.read()
        self.assertEqual(code, 0, out + err)
        self.assertIn(key, found, out)
        self.assertEqual(self.write(key, found[key][1])[0], 0)
        return key

    # -- pruebas --
    def test_the_board_commands_commit_only_their_own_file(self):
        self.integration_ok()
        self.init_board()
        self.assertEqual(self.status(), ["?? " + BOARD_REL])
        self.assertEqual(self.L("git add -- docs/product/board.json")[0], 0)
        code, out, err = self.L('git commit -m "product: board init" -- docs/product/board.json')
        self.assertEqual(code, 0, err)
        self.assertEqual(self.subject(), "product: board init")
        self.assertEqual(self.changed(), [BOARD_REL])
        self.assertEqual(self.status(), [])
        # primera escritura: el mapa es nuevo; la clave sale de una linea `Escritura:` real
        self.integration_ok()
        key = self.write_key("c01")
        self.assertEqual(self.status(), ["?? " + MAP_REL])
        # un cambio ajeno sin commitear no entra en el commit de la skill (pathspec)
        with open(os.path.join(self.proj, "other.txt"), "wb") as f:
            f.write(b"cambiado\n")
        self.assertEqual(self.L("git add -- docs/product/board-map.json")[0], 0)
        code, out, err = self.L('git commit -m "product: board map <clave>" -- docs/product/board-map.json', clave=key)
        self.assertEqual(code, 0, err)
        self.assertEqual(self.subject(), "product: board map c01")
        self.assertEqual(self.changed(), [MAP_REL])
        self.assertEqual(self.status(), [" M other.txt"])
        self.git("checkout", "--", "other.txt")
        # segunda escritura: el mapa existe y cambia
        self.integration_ok()
        self.write_key("c02")
        self.assertEqual(self.status(), [" M " + MAP_REL])
        self.assertEqual(self.L("git add -- docs/product/board-map.json")[0], 0)
        code, out, err = self.L('git commit -m "product: board map <clave>" -- docs/product/board-map.json', clave="c02")
        self.assertEqual(code, 0, err)
        self.assertEqual(self.subject(), "product: board map c02")
        self.assertEqual(self.changed(), [MAP_REL])
        self.assertEqual(self.status(), [])
        # todo lo commiteado por los comandos vive bajo docs/product; nada de Trello ni de credenciales
        everything = self.git("log", "--name-only", "--format=%s")[1]
        self.assertEqual(sorted(set(self.git("log", "--name-only", "--format=", "--diff-filter=AM", "-3")[1].split())),
                         sorted([BOARD_REL, MAP_REL]))
        self.assertIn("product: board init", everything)

    def test_every_git_line_of_the_list_runs_and_the_rest_is_never_needed(self):
        self.integration_ok()
        self.init_board()
        self.L("git add -- docs/product/board.json")
        self.L('git commit -m "product: board init" -- docs/product/board.json')
        self.write_key("c01")
        self.L("git add -- docs/product/board-map.json")
        self.L('git commit -m "product: board map <clave>" -- docs/product/board-map.json', clave="c01")
        # unmap: el mapa cambia (baja de una entrada) y se commitea con la linea cerrada propia
        self.integration_ok()
        self.write_key("c02")
        self.L("git add -- docs/product/board-map.json")
        self.L('git commit -m "product: board map <clave>" -- docs/product/board-map.json', clave="c02")
        self.unmap_c02()
        self.assertEqual(self.status(), [" M " + MAP_REL])
        with open(os.path.join(self.proj, "other.txt"), "wb") as f:
            f.write(b"cambiado\n")
        self.assertEqual(self.L("git add -- docs/product/board-map.json")[0], 0)
        code, out, err = self.L('git commit -m "product: board unmap <clave>" -- docs/product/board-map.json', clave="c02")
        self.assertEqual(code, 0, err)
        self.assertEqual(self.subject(), "product: board unmap c02")
        head_map = bm.parse_map(self.git("show", "HEAD:" + MAP_REL)[1])
        self.assertNotIn("c02", head_map["cards"])
        self.assertIn("c01", head_map["cards"])
        self.assertEqual(self.changed(), [MAP_REL])
        self.assertEqual(self.status(), [" M other.txt"])
        self.assertEqual(self.executed, set(bc.BOARD_ALLOWED))
        self.assertEqual(len(bc.BOARD_ALLOWED), 7)
        self.assertTrue(all(line.split()[0] == "git" for line in bc.BOARD_ALLOWED))   # ninguna orden de gh ni de push

    def test_helper_l_refuses_values_and_lines_outside_the_closed_list(self):
        """Prueba del AYUDANTE de esta clase (`L`), no del producto: que el propio arnes no pueda ejecutar nada fuera de la lista cerrada."""
        for bad in ("c1", "C01", "c01;ls", "c01 ", "", "x01", "c12345", "c0a", "../c01"):
            with self.subTest(clave=bad):
                with self.assertRaisesRegex(AssertionError, "valor invalido para clave"):
                    self.L('git commit -m "product: board map <clave>" -- docs/product/board-map.json', clave=bad)
        with self.assertRaisesRegex(AssertionError, "not found in"):
            self.L("git push origin main")
        with self.assertRaisesRegex(AssertionError, "not found in"):
            self.L("git add -- docs/product")   # una orden de otra skill no es de esta lista
        with self.assertRaisesRegex(AssertionError, "marcador sin sustituir"):
            self.L('git commit -m "product: board map <clave>" -- docs/product/board-map.json')   # marcador sin sustituir
        self.assertEqual(self.executed, set())
        self.assertEqual(self.git("rev-list", "--count", "HEAD")[1].strip(), "1")

    def test_helper_integration_ok_fails_on_a_card_branch_or_a_dirty_tree(self):
        """Prueba del AYUDANTE `integration_ok` (la precondicion que la skill hace en texto), no del producto."""
        self.git("switch", "-q", "-c", "card/s1-c01-x")
        with self.assertRaisesRegex(AssertionError, "True is not false"):
            self.integration_ok()
        self.git("switch", "-q", "main")
        with open(os.path.join(self.proj, "other.txt"), "wb") as f:
            f.write(b"sucio\n")
        with self.assertRaisesRegex(AssertionError, "Lists differ"):
            self.integration_ok()

    def test_no_secret_reaches_the_repository_the_outputs_or_the_home(self):
        self.integration_ok()
        self.init_board()
        self.L("git add -- docs/product/board.json")
        self.L('git commit -m "product: board init" -- docs/product/board.json')
        self.write_key("c01")
        self.L("git add -- docs/product/board-map.json")
        self.L('git commit -m "product: board map <clave>" -- docs/product/board-map.json', clave="c01")
        self.assertFalse(self.tree_has(self.values.values()))   # recorre tambien .git (archivos sueltos; los objetos van comprimidos: el log lo cubre abajo)
        log = self.git("log", "-p", "--all")[1]
        for value in self.values.values():
            self.assertNotIn(value, log)
        for text in self.outputs:
            for value in self.values.values():
                self.assertNotIn(value, text)
        # control de mutacion: el detector ve un valor plantado en un archivo del proyecto
        with open(os.path.join(self.proj, "leak.txt"), "wb") as f:
            f.write(next(iter(self.values.values())).encode("ascii"))
        self.assertTrue(self.tree_has(self.values.values()))


if __name__ == "__main__":
    unittest.main()
