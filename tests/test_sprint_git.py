"""A24 de la Fase 13A (T14): las ordenes de git de la rama por tarjeta (plan 3.7), ejecutadas de verdad.

Cada orden de la lista cerrada `GIT_LINES` de `tools/build_commands.py` corre contra un repositorio git REAL y temporal (carpeta
temporal, sin remoto, con user.name y user.email locales y SIN tocar la configuracion global ni del sistema de git, ni ~/.claude), en el
orden de los pasos de `/sl-sprint next`, con los valores sustituidos desde lineas reales de `sl_cli` (el ID, la rama de integracion) y
validados antes con las mismas formas que exige la skill. Un proyecto temporal con un sprint abierto y una tarjeta pasa de `todo` a
`doing` y a `done`. Se salta sin `git` en el PATH.

Lo que NO prueba: la skill es texto y la sesion del modelo no corre aqui; estas pruebas ejecutan las ordenes con git y comprueban su
efecto (rama creada desde integracion, estado commiteado en integracion y no en la rama de la tarjeta, merge --no-ff, merge --abort ante
un conflicto, una rama preexistente homonima que no se trata como propia). La parte de la skill (que pare ante una rama ajena) la fijan
las pruebas de presencia de frases de tests/test_commands.py; aqui `skill_step3` solo repite esa regla sobre salidas reales.
El archivo es ASCII y no lleva ningun nombre de agente como literal (esta en PARAMETRIZED de tests/test_rename.py).
"""

import os
import re
import shlex
import shutil
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
sys.path.insert(0, HERE)
sys.path.insert(0, TOOLS)

import build_commands as bc  # noqa: E402
import product_ref as pr  # noqa: E402
import sl_cli  # noqa: E402
import sl_product as sp  # noqa: E402
import test_sl_sprint as ts  # noqa: E402

GIT = shutil.which("git")
T_DOING = "2099-01-01T01:00:00Z"
T_DONE = "2099-01-01T02:00:00Z"


def skill_step3(fixed, listed):
    """La regla del paso 3 de la skill sobre salidas reales: `fixed` es el valor de `ID fijado:` y `listed` la salida de
    `git branch --list card/<ID>`. `stop` = parar y dejar la decision al usuario."""
    if fixed == "no":
        return "stop" if listed.strip() else "go"
    return "go" if listed.strip() else "stop"


@unittest.skipUnless(GIT, "git no esta en el PATH")
class SprintGit(ts.Base):
    def setUp(self):
        super().setUp()
        self.addCleanup(pr.rmtree_ro, self.tmp)   # registrada despues de la de la base: corre antes (git deja objetos de solo lectura)
        # ninguna variable GIT_* del entorno real (GIT_DIR, GIT_WORK_TREE, GIT_INDEX_FILE...) puede llegar a estos git
        self.env = dict((k, v) for k, v in os.environ.items() if not k.upper().startswith("GIT_"))
        self.env.update({"GIT_CEILING_DIRECTORIES": os.path.dirname(self.tmp), "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull, "HOME": self.home, "USERPROFILE": self.home,
                         "XDG_CONFIG_HOME": os.path.join(self.home, "xdg"), "GIT_TERMINAL_PROMPT": "0"})
        os.rmdir(os.path.join(self.proj, ".git"))   # la base crea una carpeta .git vacia: aqui va un repositorio de verdad
        self.git("init", "-q")
        self.git("symbolic-ref", "HEAD", "refs/heads/main")
        for key, value in (("user.name", "Test"), ("user.email", "test@example.invalid"), ("core.autocrlf", "false"),
                           ("commit.gpgsign", "false"), ("core.safecrlf", "false")):
            self.git("config", key, value)

    # -- git --
    def git(self, *args, check=True):
        proc = subprocess.run(["git"] + list(args), cwd=self.proj, env=self.env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, timeout=60)
        out, err = proc.stdout.decode("utf-8"), proc.stderr.decode("utf-8")
        if check:
            self.assertEqual(proc.returncode, 0, "git %s: %s" % (" ".join(args), err))
        return proc.returncode, out, err

    def L(self, template, **values):
        """Corre UNA orden de la lista cerrada con los valores sustituidos (validados como los valida la skill)."""
        self.assertIn(template, bc.GIT_LINES)
        line = template
        for name, value in values.items():
            check = {"ID": sp.valid_id, "rama-de-integracion": sp.valid_integration_branch,
                     "N": lambda v: sp.SPRINT_RE.fullmatch("s" + v) is not None,
                     "clave": lambda v: sp.KEY_RE.fullmatch(v) is not None}[name]
            self.assertTrue(check(value), value)
            self.assertIn("<%s>" % name, line)
            line = line.replace("<%s>" % name, value)
        self.assertNotRegex(line, r"<[A-Za-z-]+>")
        argv = shlex.split(line)
        self.assertEqual(argv[0], "git")
        return self.git(*argv[1:], check=False)

    def branch(self):
        return self.L("git branch --show-current")[1].strip()

    def status_paths(self):
        code, out, err = self.L("git status --porcelain=v1 --untracked-files=all")
        self.assertEqual((code, err), (0, ""))
        return sorted(line[3:] for line in out.splitlines())

    def tip(self, ref="HEAD"):
        return self.git("rev-parse", ref)[1].strip()

    def subject(self, ref="HEAD"):
        return self.git("log", "-1", "--format=%s", ref)[1].strip()

    def write(self, rel, text):
        path = os.path.join(self.proj, *rel.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(text.encode("utf-8"))

    def commit_work(self, message):
        """El flujo normal de la tarjeta (no son lineas de la skill): un commit de trabajo."""
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message)

    # -- sl_cli --
    def next_lines(self):
        code, out, err = self.scli("next")
        self.assertEqual((code, err), (0, ""), out)
        found = {}
        for line in out.splitlines():
            for label in ("Rama de integracion", "En curso", "Tarjeta", "ID", "ID fijado", "Rama"):
                if line.startswith(label + ": "):
                    found[label] = line[len(label) + 2:]
        return found

    def sprint_open(self):
        """Proyecto con c01 y c02 en un sprint abierto (rama de integracion `main`) y todo commiteado en `main`."""
        self.open_sprint()
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "initial")
        self.write("src/shared.txt", "one\n")
        self.commit_work("shared")

    def move(self, key, to, now):
        code, out, err = self.sin_process(sl_cli, ["move", key, to], None, now)
        self.assertEqual((code, err), (0, ""), out)
        return sorted(line.split(": ", 1)[1] for line in out.splitlines() if line.startswith("Guardado: "))

    def save_state(self, saved, message_template, **values):
        """Lo que la skill hace tras una orden que escribe: el git status solo trae las rutas de `Guardado:`, `git add` y el commit."""
        self.assertEqual(self.status_paths(), saved)
        self.assertEqual(self.L("git add -- docs/product")[0], 0)
        code, out, err = self.L(message_template, **values)
        self.assertEqual(code, 0, err)
        self.assertEqual(self.status_paths(), [])

    def card_state(self, ref, key):
        text = self.git("show", "%s:docs/product/product.json" % ref)[1]
        return sp.parse_state(text)["cards"][key]["state"]

    # -- el ciclo completo --
    def test_the_full_cycle_branch_from_integration_state_only_on_integration_merge_no_ff(self):
        self.sprint_open()
        info = self.next_lines()
        key = info["Tarjeta"]   # la de mayor prioridad (c02 en este proyecto)
        slug = {"c01": "a", "c02": "b"}[key]
        self.assertEqual((info["ID fijado"], info["Rama de integracion"]), ("no", "main"))
        ident, integration = info["ID"], info["Rama de integracion"]
        self.assertTrue(sp.valid_id(ident) and sp.valid_integration_branch(integration))
        self.assertEqual(info["Rama"], "card/" + ident)
        # pasos 2 y 3: rama actual, arbol limpio y la rama de la tarjeta no existe
        self.assertEqual(self.branch(), integration)
        self.assertEqual(self.status_paths(), [])
        code, out, err = self.L("git branch --list card/<ID>", ID=ident)
        self.assertEqual((code, out.strip(), skill_step3(info["ID fijado"], out)), (0, "", "go"))
        # paso 5: el estado `doing` se commitea en integracion ANTES de crear la rama
        saved = self.move(key, "doing", T_DOING)
        self.assertEqual(saved, ["docs/product/cards/%s-%s.md" % (key, slug), "docs/product/product.json"])
        self.save_state(saved, 'git commit -m "product: <ID> doing" -- docs/product', ID=ident)
        self.assertEqual(self.subject(), "product: %s doing" % ident)
        integration_tip = self.tip()
        code, out, err = self.L("git switch -c card/<ID>", ID=ident)
        self.assertEqual(code, 0, err)
        self.assertEqual((self.branch(), self.tip()), ("card/" + ident, integration_tip))   # nace de integracion
        self.assertEqual(self.card_state("HEAD", key), "doing")
        # paso 6: el trabajo (flujo normal) en la rama de la tarjeta
        self.write("src/work.txt", "work\n")
        self.commit_work("work of the card")
        self.assertEqual(self.status_paths(), [])
        # paso 7: volver a integracion; el trabajo no esta en integracion
        code, out, err = self.L("git switch --no-guess <rama-de-integracion>", **{"rama-de-integracion": integration})
        self.assertEqual(code, 0, err)
        self.assertEqual(self.branch(), integration)
        self.assertFalse(os.path.exists(os.path.join(self.proj, "src", "work.txt")))
        # la siguiente invocacion de next retoma la tarjeta: En curso, ID fijado
        again = self.next_lines()
        self.assertEqual((again["En curso"], again["ID fijado"], again["ID"], again["Rama"]), (key, "si", ident, "card/" + ident))
        code, out, err = self.L("git branch --list card/<ID>", ID=ident)
        self.assertEqual((code, skill_step3(again["ID fijado"], out)), (0, "go"))
        self.assertIn("card/" + ident, out)
        # paso 4: volver a la rama existente de la tarjeta y a integracion otra vez
        code, out, err = self.L("git switch --no-guess card/<ID>", ID=ident)
        self.assertEqual((code, self.branch()), (0, "card/" + ident))
        self.L("git switch --no-guess <rama-de-integracion>", **{"rama-de-integracion": integration})
        # paso 8: merge --no-ff de la rama completa
        before = self.tip()
        code, out, err = self.L("git merge --no-ff --no-edit refs/heads/card/<ID>", ID=ident)
        self.assertEqual(code, 0, err)
        parents = self.git("rev-list", "--parents", "-n", "1", "HEAD")[1].split()
        self.assertEqual(len(parents), 3)   # un commit de merge: el commit y sus dos padres
        self.assertEqual(parents[1], before)
        self.assertTrue(os.path.exists(os.path.join(self.proj, "src", "work.txt")))
        self.assertEqual(self.status_paths(), [])
        # el estado `done` tambien en integracion, tras el merge
        saved = self.move(key, "done", T_DONE)
        self.save_state(saved, 'git commit -m "product: <ID> done" -- docs/product', ID=ident)
        self.assertEqual(self.subject(), "product: %s done" % ident)
        # el estado vive solo en integracion: la rama de la tarjeta sigue en `doing` y no toco docs/product
        self.assertEqual((self.card_state("main", key), self.card_state("card/" + ident, key)), ("done", "doing"))
        changed = self.git("diff", "--name-only", integration_tip, "card/" + ident)[1].split()
        self.assertEqual(changed, ["src/work.txt"])
        self.assertEqual([ln for ln in self.status_lines() if ln.startswith("Problema:")], [])
        self.assertEqual(self.next_lines()["Tarjeta"], "c01" if key == "c02" else "c02")

    # -- una rama preexistente homonima no es de la tarjeta --
    def test_a_preexisting_branch_with_the_name_of_the_card_is_not_taken_as_its_own(self):
        self.sprint_open()
        info = self.next_lines()
        ident = info["ID"]
        self.assertEqual(info["ID fijado"], "no")
        self.git("branch", "card/" + ident)   # un resto de otro intento, o una rama que trajo otro repositorio
        left_over = self.tip("card/" + ident)
        state_before = self.git("show", "HEAD:docs/product/product.json")[1]
        code, out, err = self.L("git branch --list card/<ID>", ID=ident)
        self.assertEqual(code, 0)
        self.assertIn("card/" + ident, out)
        self.assertEqual(skill_step3(info["ID fijado"], out), "stop")
        # la skill se detiene aqui: nada cambio (ni rama actual, ni estado, ni la rama ajena) y nada se escribio
        self.assertEqual(self.branch(), "main")
        self.assertEqual(self.status_paths(), [])
        self.assertEqual(self.tip("card/" + ident), left_over)
        self.assertEqual(self.git("show", "HEAD:docs/product/product.json")[1], state_before)
        self.assertEqual(self.next_lines()["ID fijado"], "no")

    def test_a_fixed_id_with_no_branch_stops_and_a_fixed_id_with_a_branch_goes_on(self):
        self.sprint_open()
        info = self.next_lines()
        ident = info["ID"]
        saved = self.move(self.next_lines()["Tarjeta"], "doing", T_DOING)
        self.save_state(saved, 'git commit -m "product: <ID> doing" -- docs/product', ID=ident)
        again = self.next_lines()
        self.assertEqual(again["ID fijado"], "si")
        code, out, err = self.L("git branch --list card/<ID>", ID=ident)
        self.assertEqual((code, out.strip(), skill_step3("si", out)), (0, "", "stop"))   # nadie la creo, o la borraron
        self.assertEqual(self.branch(), "main")
        self.L("git switch -c card/<ID>", ID=ident)
        self.L("git switch --no-guess <rama-de-integracion>", **{"rama-de-integracion": "main"})
        self.assertEqual(skill_step3("si", self.L("git branch --list card/<ID>", ID=ident)[1]), "go")

    # -- un conflicto de merge --
    def test_a_conflicting_merge_is_aborted_and_the_tree_is_back_to_the_integration_branch(self):
        self.sprint_open()
        ident = self.next_lines()["ID"]
        saved = self.move(self.next_lines()["Tarjeta"], "doing", T_DOING)
        self.save_state(saved, 'git commit -m "product: <ID> doing" -- docs/product', ID=ident)
        self.L("git switch -c card/<ID>", ID=ident)
        self.write("src/shared.txt", "card side\n")
        self.commit_work("card edit")
        self.L("git switch --no-guess <rama-de-integracion>", **{"rama-de-integracion": "main"})
        self.write("src/shared.txt", "main side\n")
        self.commit_work("main edit")
        main_tip = self.tip()
        code, out, err = self.L("git merge --no-ff --no-edit refs/heads/card/<ID>", ID=ident)
        self.assertNotEqual(code, 0)
        self.assertNotEqual(self.status_paths(), [])
        code, out, err = self.L("git merge --abort")
        self.assertEqual(code, 0, err)
        self.assertEqual((self.tip(), self.branch(), self.status_paths()), (main_tip, "main", []))
        self.assertEqual(self.card_state("HEAD", self.next_lines()["En curso"]), "doing")   # la tarjeta sigue en curso
        with open(os.path.join(self.proj, "src", "shared.txt"), encoding="utf-8") as f:
            self.assertEqual(f.read(), "main side\n")
        self.assertIn("En curso", self.next_lines())

    # -- las ordenes de solo lectura de T14 (log y diff entre la rama de integracion y la de la tarjeta) --
    def card_branch_with(self, files):
        """Una tarjeta en `doing` con su rama; `files` = {ruta: texto} se commitea en esa rama; deja el repositorio en `main`."""
        self.sprint_open()
        ident = self.next_lines()["ID"]
        saved = self.move(self.next_lines()["Tarjeta"], "doing", T_DOING)
        self.save_state(saved, 'git commit -m "product: <ID> doing" -- docs/product', ID=ident)
        self.L("git switch -c card/<ID>", ID=ident)
        for rel, text in files.items():
            self.write(rel, text)
        if files:
            self.commit_work("work")
        self.L("git switch --no-guess <rama-de-integracion>", **{"rama-de-integracion": "main"})
        return ident

    def read_only(self, ident):
        main = {"rama-de-integracion": "main"}
        log = self.L("git log --oneline --no-decorate refs/heads/<rama-de-integracion>..refs/heads/card/<ID>", ID=ident, **main)
        names_product = self.L("git diff --name-only refs/heads/<rama-de-integracion>...refs/heads/card/<ID> -- docs/product",
                               ID=ident, **main)
        names = self.L("git diff --name-only refs/heads/<rama-de-integracion>...refs/heads/card/<ID>", ID=ident, **main)
        for code, out, err in (log, names_product, names):
            self.assertEqual((code, err), (0, ""))
        return log[1], names_product[1], names[1]

    def test_the_read_only_lines_are_empty_for_a_card_branch_without_changes(self):
        ident = self.card_branch_with({})
        self.assertEqual(self.read_only(ident), ("", "", ""))

    def test_the_read_only_lines_list_the_commits_and_the_paths_of_the_card_branch(self):
        ident = self.card_branch_with({"src/work.txt": "work\n", ".github/workflows/ci.yml": "x\n", ".gitattributes": "* text\n"})
        log, names_product, names = self.read_only(ident)
        self.assertEqual(len(log.splitlines()), 1)
        self.assertTrue(log.rstrip().endswith("work"))
        self.assertEqual(names_product, "")
        self.assertEqual(names.split(), [".gitattributes", ".github/workflows/ci.yml", "src/work.txt"])
        # la skill llama sensibles a las rutas que empiezan por .github/ o .husky/ o terminan en .gitattributes
        sensitive = [p for p in names.split() if p.startswith((".github/", ".husky/")) or p.endswith(".gitattributes")]
        self.assertEqual(sensitive, [".gitattributes", ".github/workflows/ci.yml"])

    def test_a_card_branch_that_touches_docs_product_is_detected(self):
        ident = self.card_branch_with({"src/work.txt": "work\n", "docs/product/extra.md": "x\n"})
        log, names_product, names = self.read_only(ident)
        self.assertEqual(names_product.split(), ["docs/product/extra.md"])   # la skill para sin preguntar ni fusionar
        self.assertEqual(names.split(), ["docs/product/extra.md", "src/work.txt"])

    def test_the_state_commits_of_the_integration_branch_do_not_show_as_changes_of_the_card(self):
        ident = self.card_branch_with({"src/work.txt": "work\n"})
        key = self.next_lines()["En curso"]
        saved = self.move(key, "done", T_DONE)   # el estado avanza SOLO en integracion
        self.save_state(saved, 'git commit -m "product: <ID> done" -- docs/product', ID=ident)
        log, names_product, names = self.read_only(ident)
        self.assertEqual((names_product, names.split()), ("", ["src/work.txt"]))   # los tres puntos comparan desde el ancestro comun
        self.assertEqual(len(log.splitlines()), 1)

    def test_a_path_with_another_capitalization_is_caught_by_the_full_list_of_paths(self):
        """El diff con pathspec `-- docs/product` es sensible a mayusculas; la skill revisa ademas la lista completa en minusculas."""
        self.sprint_open()
        ident = self.next_lines()["ID"]
        saved = self.move(self.next_lines()["Tarjeta"], "doing", T_DOING)
        self.save_state(saved, 'git commit -m "product: <ID> doing" -- docs/product', ID=ident)
        self.L("git switch -c card/<ID>", ID=ident)
        proc = subprocess.run(["git", "hash-object", "-w", "--stdin"], cwd=self.proj, env=self.env, input=b"x\n",
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)
        sha = proc.stdout.decode("ascii").strip()
        self.git("update-index", "--add", "--cacheinfo", "100644,%s,docs/PRODUCT/x.md" % sha)
        self.git("commit", "-q", "-m", "case")
        self.git("reset", "-q", "--hard")
        self.L("git switch --no-guess <rama-de-integracion>", **{"rama-de-integracion": "main"})
        log, names_product, names = self.read_only(ident)
        lowered = [p.lower().lstrip('"') for p in names.split()]
        self.assertTrue([p for p in lowered if p == "docs/product" or p.startswith("docs/product")], names)

    def test_git_quotes_unusual_paths_with_a_leading_quote(self):
        ident = self.card_branch_with({"src/ni\u00f1o.txt": "x\n"})
        names = self.read_only(ident)[2]
        self.assertTrue(names.startswith('"'), names)   # core.quotePath: la skill quita la comilla inicial al comparar

    # -- los limites de las ordenes --
    def test_no_guess_never_creates_a_branch_and_the_creation_needs_a_free_name(self):
        self.sprint_open()
        ident = "s1-c09-ghost"
        self.assertTrue(sp.valid_id(ident))
        # una rama de seguimiento remota con ese nombre: sin --no-guess git crearia la rama local; con --no-guess no
        self.git("config", "remote.origin.url", os.path.join(self.tmp, "no-such-remote"))
        self.git("config", "remote.origin.fetch", "+refs/heads/*:refs/remotes/origin/*")
        self.git("update-ref", "refs/remotes/origin/card/" + ident, "HEAD")
        code, out, err = self.L("git switch --no-guess card/<ID>", ID=ident)
        self.assertNotEqual(code, 0)
        self.assertEqual(self.L("git branch --list card/<ID>", ID=ident)[1], "")
        self.assertEqual(self.branch(), "main")
        code, out, err = self.git("switch", "-q", "card/" + ident, check=False)   # sin --no-guess: lo que la lista cerrada evita
        self.assertEqual(code, 0, err)
        self.assertNotEqual(self.L("git branch --list card/<ID>", ID=ident)[1], "")
        self.git("switch", "-q", "main")
        self.git("branch", "-q", "-D", "card/" + ident)
        # una rama `card` a secas hace fallar la creacion de `card/<ID>`: no se crea nada y se queda donde estaba
        self.git("branch", "card")
        code, out, err = self.L("git switch -c card/<ID>", ID=ident)
        self.assertNotEqual(code, 0)
        self.assertEqual((self.branch(), self.L("git branch --list card/<ID>", ID=ident)[1]), ("main", ""))

    def test_the_merge_names_the_full_ref_so_a_tag_does_not_win(self):
        self.sprint_open()
        ident = self.next_lines()["ID"]
        self.git("switch", "-q", "-c", "card/" + ident)
        self.write("src/work.txt", "work\n")
        self.commit_work("work")
        self.git("switch", "-q", "main")
        self.git("tag", "card/" + ident, "main")   # una etiqueta con el mismo nombre que la rama (la lista cerrada nunca crea etiquetas)
        code, out, err = self.L("git merge --no-ff --no-edit refs/heads/card/<ID>", ID=ident)
        self.assertEqual(code, 0, err)
        self.assertTrue(os.path.exists(os.path.join(self.proj, "src", "work.txt")))

    def test_every_commit_line_of_the_closed_list_runs_with_its_message(self):
        self.sprint_open()
        ident = "s3-c07-un-slug"
        for index, message in enumerate(bc.GIT_COMMIT_MESSAGES):
            template = 'git commit -m "%s" -- docs/product' % message
            self.assertIn(template, bc.GIT_LINES)
            self.write("docs/product/note-%d.txt" % index, "x\n")
            self.assertEqual(self.L("git add -- docs/product")[0], 0)
            values = {}
            for name, value in (("ID", ident), ("N", "3"), ("clave", "c07")):
                if "<%s>" % name in template:
                    values[name] = value
            code, out, err = self.L(template, **values)
            self.assertEqual(code, 0, err)
            self.assertEqual(self.subject(), message.replace("<ID>", ident).replace("<N>", "3").replace("<clave>", "c07"))
            self.assertEqual(self.status_paths(), [])


class ClosedListIsTheOneOfThePlan(unittest.TestCase):
    """Sin git: las nueve ordenes que `next` agrega (las seis de la tabla de 3.7 y las tres de solo lectura de la revision) estan en la
    lista cerrada y cada una corre en las pruebas de arriba."""

    def test_the_nine_branch_lines_are_in_the_closed_list(self):
        for line in ("git log --oneline --no-decorate refs/heads/<rama-de-integracion>..refs/heads/card/<ID>",
                     "git diff --name-only refs/heads/<rama-de-integracion>...refs/heads/card/<ID> -- docs/product",
                     "git diff --name-only refs/heads/<rama-de-integracion>...refs/heads/card/<ID>","git branch --list card/<ID>", "git switch --no-guess card/<ID>", "git switch -c card/<ID>",
                     "git switch --no-guess <rama-de-integracion>", "git merge --no-ff --no-edit refs/heads/card/<ID>",
                     "git merge --abort"):
            self.assertIn(line, bc.GIT_LINES)
        for line in bc.GIT_LINES:
            self.assertNotRegex(line, r"push|fetch|pull|rebase|reset|stash|clean|checkout|restore|tag|--force|--no-verify|config|-D|-d |-m card")

    def test_the_decision_of_step_three(self):
        self.assertEqual([skill_step3("no", ""), skill_step3("no", "  card/x\n"), skill_step3("si", ""), skill_step3("si", "* card/x\n")],
                         ["go", "stop", "stop", "go"])

    def test_sl_cli_prints_the_labels_the_tests_read(self):
        with open(os.path.join(TOOLS, "sl_cli.py"), encoding="ascii") as f:
            source = f.read()
        for literal in ('"Rama de integracion: "', '"ID: %s"', '"ID fijado: "', '"Rama: %s"', '"En curso"', '"Tarjeta"'):
            self.assertIn(literal, source)
        self.assertTrue(re.fullmatch(sp.KEY_PATTERN, "c01"))


if __name__ == "__main__":
    unittest.main()
