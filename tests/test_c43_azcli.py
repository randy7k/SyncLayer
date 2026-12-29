"""Pruebas de punta a punta de la fuente azcli conectada a `planner read` y `planner write` (tarjeta c43, A2; solo biblioteca estandar).

Azure CLI es SIMULADO: `sl_aztoken._run` se reemplaza por un ejecutor falso (nunca se lanza el az real) o, en Windows, el az es un `az.cmd` falso
de una carpeta temporal que imprime una salida sintetica. Graph es `FakePlanner` de tests/test_sl_planner.py. El inquilino (GUID) y los tokens
(JWT con `tid`) se GENERAN por corrida: ningun valor real. Cubre los criterios 1 a 5 y 7 de la tarjeta c43 (el 6, la nota de decision, es de otra
tarea). Los mutantes se EJECUTAN: cada uno debe hacer fallar la comprobacion que lo vigila. Sin nombres de agente como literal
(PARAMETRIZED de tests/test_rename.py).
"""

import ast
import contextlib
import json
import os
import re
import shutil
import subprocess
import sys
import unittest
import uuid
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
sys.path.insert(0, HERE)
sys.path.insert(0, TOOLS)

import sl_aztoken as az  # noqa: E402
import sl_azcli  # noqa: E402
import sl_azguard  # noqa: E402
import sl_cli  # noqa: E402
import sl_msauth as ms  # noqa: E402
import sl_planner  # noqa: E402
import ui_jobs  # noqa: E402
import test_sl_aztoken as taz  # noqa: E402
import test_sl_cli as tc  # noqa: E402
import test_sl_planner as tp  # noqa: E402
import test_sl_planner_cmd as spc  # noqa: E402

SOURCE = "SYNCLAYER_PLANNER_TOKEN_SOURCE"
TENANT_VAR = "SYNCLAYER_PLANNER_TENANT"
CLIENT_VAR = "SYNCLAYER_PLANNER_CLIENT_ID"
PATH_VAR = "SYNCLAYER_PLANNER_USER_PATH"
NT = os.name == "nt"
SESSION_STDERR = b"Please run 'az login' to setup account."
NO_WRITES = ("POST", "PATCH")


class Watch:
    """Hook de eventos propio: rutas abiertas para ESCRIBIR y argumentos de procesos mientras `active` (para el camino correcto, S-I4)."""
    active = False
    opens = []
    procs = []


_WRITE_FLAGS = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_APPEND | os.O_TRUNC


def _watch_hook(event, args):
    if not Watch.active:
        return
    if event == "open":
        try:
            mode = args[1] if len(args) > 1 and isinstance(args[1], str) else ""
            flags = args[2] if len(args) > 2 and isinstance(args[2], int) else 0
            if (any(c in mode for c in "wax+") or flags & _WRITE_FLAGS) and isinstance(args[0], (str, bytes)):
                Watch.opens.append(os.fsdecode(args[0]))
        except Exception:
            pass
    elif event in ("subprocess.Popen", "os.system", "os.exec", "os.spawn", "os.startfile"):
        Watch.procs.append(repr(args))


sys.addaudithook(_watch_hook)


def watching(fn):
    """(resultado, rutas abiertas para escribir, argumentos de procesos) de fn."""
    del Watch.opens[:]
    del Watch.procs[:]
    Watch.active = True
    try:
        result = fn()
    finally:
        Watch.active = False
    return result, list(Watch.opens), list(Watch.procs)


def read_tool(name):
    with open(os.path.join(TOOLS, name), encoding="utf-8") as f:
        return f.read().replace("\r\n", "\n")


def jwt_for(tenant, with_tid=True):
    """JWT sintetico (sin firma real) con o sin `tid`, generado por corrida."""
    return taz.jwt({"tid": tenant, "n": uuid.uuid4().hex} if with_tid else {"n": uuid.uuid4().hex})


class Base(spc.EBase):
    """Proyecto listo, Graph simulado y az simulado: el ejecutor falso cuenta cada lanzamiento y resolve_az cuenta cada busqueda."""

    def setUp(self):
        super().setUp()
        self.tenant = str(uuid.uuid4())
        self.token = jwt_for(self.tenant)
        self.issued = []   # CADA token que emite un escenario (el propio y los de otro inquilino): leaks() los busca todos
        self.fake = tp.FakePlanner(self.token)
        self.azdir = os.path.join(self.tmp, "azbin")
        os.makedirs(self.azdir)
        with open(os.path.join(self.azdir, "az.cmd" if NT else "az"), "wb") as f:
            f.write(b"")
        self.runner = taz.FakeRunner(az.Result(0, self.az_json(self.token), b"", False, False))
        self.resolves = []
        real_resolve = sl_azcli.resolve_az

        def counting(*args, **kwargs):
            self.resolves.append(1)
            return real_resolve(*args, **kwargs)
        for patcher in (mock.patch.dict(os.environ), mock.patch.object(az, "_run", self.runner),
                        mock.patch.object(sl_azcli, "resolve_az", counting)):
            patcher.start()
            self.addCleanup(patcher.stop)
        os.environ.pop("AZURE_CONFIG_DIR", None)
        os.environ.update({SOURCE: "azcli", TENANT_VAR: self.tenant, PATH_VAR: self.azdir,
                           "USERPROFILE": self.home, "HOME": self.home})
        os.environ.pop(CLIENT_VAR, None)   # con azcli no hace falta el identificador de cliente

    def issue(self, tenant, with_tid=True):
        token = jwt_for(tenant, with_tid)
        self.issued.append(token)
        return token

    def az_json(self, token, tenant=None):
        return taz.az_json(token, tenant=self.tenant if tenant is None else tenant)

    def put_result(self, code=0, stdout=None, stderr=b""):
        self.runner.result = az.Result(code, self.az_json(self.token) if stdout is None else stdout, stderr, False, False)

    # el motor de EBase llama a ms.refresh: con azcli NUNCA debe llamarse
    def read_hash(self):
        code, out, err = self.run_inprocess(["planner"], self.service())
        self.assertEqual(code, 0, err)
        hashes = [spc.HASH_RE.fullmatch(line).group(1) for line in out.splitlines() if spc.HASH_RE.fullmatch(line)]
        self.assertEqual(len(hashes), 1, out)
        return hashes[0], out

    def confirmed_read(self):
        digest, _ = self.read_hash()
        return self.go("read", "--confirm", digest)

    def tree(self):
        return tc.tree_hash(self.proj)

    def leaks(self, *texts):
        problems = []
        needles = ["Bearer"]
        for token in [self.token] + list(self.issued):
            needles += [token, token.split(".")[1]]
        for text in texts:
            for needle in needles:
                if needle in text:
                    problems.append("un token emitido (o su payload o `Bearer`) aparece en un texto")
        return problems


class Success(Base):
    """Criterio 1: `planner read` y una escritura confirmada funcionan con azcli y el aviso fijo sale en ambas."""

    def test_read_works_with_the_notice_one_az_launch_and_no_client_id(self):
        self.ready()
        before = self.tree()
        code, out, err = self.confirmed_read()
        self.assertEqual((code, err), (0, ""), out)
        lines = out.splitlines()
        self.assertIn(sl_cli.MSG_PLANNER_SOURCE_AZCLI_WARNING, lines)
        self.assertIn("Fuente del token de Planner: azcli (Azure CLI)", lines)
        self.assertEqual(sorted(self.writes_of(out)), ["c01", "c02", "c03"])
        self.assertEqual(len(self.runner.calls), 1)
        self.assertEqual(len(self.resolves), 1)   # solo la lectura confirmada busca az, una vez
        self.assertEqual(self.refreshes, [])      # nunca el flujo de dispositivo
        self.assertEqual(self.methods() and {m for m, _p in self.methods()}, {"GET"})
        self.assertEqual(self.tree(), before)

    def test_write_works_with_the_notice_and_persists_only_ids(self):
        found = self.prepare()
        self.assertEqual(len(self.runner.calls), 1)
        del self.runner.calls[:]
        code, out, err = self.go("write", "c02", "--confirm", found["c02"][1])
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn(sl_cli.MSG_PLANNER_SOURCE_AZCLI_WARNING, out.splitlines())
        self.assertEqual(len(self.runner.calls), 1)    # UNA vez por invocacion
        self.assertEqual(self.refreshes, [])
        self.assertEqual(sorted(self.map_cards()), ["c02"])
        self.assertEqual(len(self.fake.writes()) >= 1, True)

    def test_the_launch_carries_no_token_and_az_is_resolved_once(self):
        self.ready()
        self.confirmed_read()
        self.assertEqual(len(self.runner.calls), 1)
        self.assertEqual(self.leaks(repr(self.runner.calls[0])), [])
        self.assertIn("get-access-token", repr(self.runner.calls[0]))


_DEVNULL_NAMES = (os.devnull.lower(), "nul", "/dev/null")


class Secrecy(Base):
    """Criterio 2: el token no esta en la salida, los errores, los archivos ni los argumentos de proceso: camino correcto Y cada fallo."""

    def test_the_correct_path_leaks_nothing(self):
        found = self.prepare()
        code, out, err = self.go("write", "c02", "--confirm", found["c02"][1])
        self.assertEqual(code, 0, err)
        read_out = self.confirmed_read()
        texts = [out, err, read_out[1], read_out[2], self.project_bytes().decode("latin-1")]
        for call in self.runner.calls:
            texts.append(repr(call))
        self.assertEqual(self.leaks(*texts), [])
        # el servicio simulado SI recibe el token (es su trabajo): solo en la cabecera de autorizacion
        self.assertTrue(self.fake.log)

    def test_every_failure_leaks_nothing(self):
        self.ready()
        digest, _ = self.read_hash()
        for label, setup in Failures.cases(self):
            with self.subTest(label=label):
                self.restore()
                setup()
                code, out, err = self.go("read", "--confirm", digest)
                self.assertEqual(code, 1, label)
                self.assertEqual(self.leaks(out, err, repr(self.runner.calls), self.project_bytes().decode("latin-1")), [], label)
                self.restore()

    def test_a_foreign_token_printed_by_a_failure_is_caught(self):
        """Mutante (S-I3): el mensaje de `tenant_check` lleva el token que az devolvio con el inquilino igual y el tid ausente."""
        self.ready()
        digest, _ = self.read_hash()
        self.restore()
        dict(Failures.cases(self))["tenant de az igual pero sin tid"]()
        code, out, err = self.go("read", "--confirm", digest)
        self.assertEqual((code, self.leaks(out, err)), (1, []))
        self.restore()
        dict(Failures.cases(self))["tenant de az igual pero sin tid"]()
        foreign = self.issued[-1]
        with mock.patch.dict(az.PLAIN, {"tenant_check": foreign}):
            code, out, err = self.go("read", "--confirm", digest)
        self.assertNotEqual(self.leaks(out, err), [])

    def under_tmp(self, path):
        base = os.path.normcase(os.path.realpath(self.tmp))
        folder = os.path.normcase(os.path.realpath(os.path.dirname(os.path.abspath(path))))
        return folder == base or folder.startswith(base + os.sep)

    def correct_path_problems(self, stray=None):
        """Camino correcto (read y write) bajo el hook de eventos: ningun open de escritura fuera de la carpeta temporal del escenario (ni
        %LOCALAPPDATA% ni home ni temporales del sistema), ningun proceso real y ningun token en los archivos ni en los argumentos. `stray`
        es una ruta fuera de la carpeta temporal en la que el escenario ESCRIBE de verdad dentro de la observacion (control del hook)."""
        found = self.prepare()
        digest, _ = self.read_hash()
        problems = []
        for label, fn in (("read", lambda: self.go("read", "--confirm", digest)),
                          ("write", lambda: self.go("write", "c02", "--confirm", found["c02"][1]))):
            def observed(fn=fn):
                if stray is not None:
                    self.addCleanup(lambda: os.path.exists(stray) and os.remove(stray))
                    with open(stray, "wb") as handle:
                        handle.write(b"x")
                return fn()
            (code, out, err), opens, procs = watching(observed)
            if code != 0:
                problems.append("%s: salio %r (%s)" % (label, code, err))
            outside = [o for o in opens if os.path.normcase(o) not in _DEVNULL_NAMES and not self.under_tmp(o)]
            if outside:
                problems.append("%s: escritura fuera de la carpeta temporal" % label)
            if procs:
                problems.append("%s: lanzo un proceso real" % label)
            if self.leaks(repr(procs), repr(opens)):
                problems.append("%s: un token en los argumentos" % label)
            self.runner.calls[:] = []
        problems += self.tree_leaks()
        return problems, len(opens)

    def tree_leaks(self):
        text = b""
        for base, _dirs, names in os.walk(self.tmp):
            for name in names:
                with open(os.path.join(base, name), "rb") as f:
                    text += f.read() + b"\n"
        return ["un token en algun archivo de la carpeta temporal"] if self.leaks(text.decode("latin-1")) else []

    def test_the_correct_path_opens_nothing_for_writing_outside_and_leaves_no_token(self):
        problems, writes = self.correct_path_problems()
        self.assertEqual(problems, [])
        self.assertGreater(writes, 0)   # control positivo: la escritura del mapa SI se observa

    def test_the_hook_catches_a_stray_write_and_a_token_in_a_file(self):
        outside = os.path.join(os.path.dirname(self.tmp), "stray-%s.bin" % uuid.uuid4().hex)
        problems, _ = self.correct_path_problems(stray=outside)
        self.assertTrue(any("fuera de la carpeta temporal" in p for p in problems), problems)   # una escritura REAL observada por el hook
        self.assertEqual([p for p in problems if "token" in p], [])
        with open(os.path.join(self.home, "planted.bin"), "w", encoding="ascii") as f:
            f.write(self.token)
        self.assertNotEqual(self.tree_leaks(), [])

    def restore(self):
        os.environ.update({TENANT_VAR: self.tenant, PATH_VAR: self.azdir, "USERPROFILE": self.home, "HOME": self.home})
        os.environ.pop("AZURE_CONFIG_DIR", None)
        self.put_result()
        settings = os.path.join(self.proj, ".claude", "settings.json")
        if os.path.exists(settings):
            os.remove(settings)
        del self.runner.calls[:]
        del self.fake.log[:]


class Failures(Base):
    """Criterio 3: sin sesion, otro inquilino, inquilino sin comprobar, sin az valido, profile y project_env: exit != 0, mensaje fijo y el
    servicio simulado NO recibe ninguna peticion (ni GET), tanto en `read` como en `write`."""

    @staticmethod
    def cases(test):
        """(etiqueta, preparacion, motivo esperado) sin el motivo: la lista de preparaciones."""
        return [(label, setup) for label, setup, _reason in Failures.scenarios(test)]

    @staticmethod
    def scenarios(test):
        other = str(uuid.uuid4())

        def no_session():
            test.put_result(1, b"", SESSION_STDERR)

        def other_tenant():
            test.put_result(0, test.az_json(test.issue(other), tenant=other))

        def no_tid():
            test.put_result(0, test.az_json(test.issue(test.tenant, with_tid=False)))

        def tid_other():
            test.put_result(0, test.az_json(test.issue(other)))

        def no_az():
            os.environ[PATH_VAR] = os.path.join(test.tmp, "empty-dir-without-az")

        def no_path():
            os.environ.pop(PATH_VAR, None)

        def profile():
            os.environ["AZURE_CONFIG_DIR"] = os.path.join(test.proj, "src")

        def project_env():
            os.makedirs(os.path.join(test.proj, ".claude"), exist_ok=True)
            with open(os.path.join(test.proj, ".claude", "settings.json"), "w", encoding="ascii") as f:
                f.write(json.dumps({"env": {TENANT_VAR: other}}) + "\n")

        def no_tenant_var():
            os.environ.pop(TENANT_VAR, None)

        def bad_tenant_var():
            os.environ[TENANT_VAR] = "zqx-not-a-guid-zqx"

        def exit_code():
            test.put_result(2, b"", b"zqx-unknown-failure")

        return [
            ("sin sesion", no_session, "no_session"),
            ("otro inquilino (campo tenant y tid)", other_tenant, "tenant_check"),
            ("tenant de az igual pero sin tid", no_tid, "tenant_check"),
            ("tenant igual pero tid de otro", tid_other, "tenant_check"),
            ("sin az valido (carpeta sin az)", no_az, "not_found"),
            ("sin PATH del usuario", no_path, "not_found"),
            ("carpeta de configuracion de az dentro del proyecto", profile, "profile"),
            ("settings del proyecto fija variables", project_env, "project_env"),
            ("sin inquilino configurado", no_tenant_var, "config_local"),
            ("inquilino con forma invalida", bad_tenant_var, "config_local"),
            ("az sale con error sin marcador", exit_code, "exit_code"),
        ]

    def check(self, mode):
        self.ready()
        digest, _ = self.read_hash()
        for label, setup, reason in self.scenarios(self):
            self.addCleanup(Secrecy.restore, self)
            with self.subTest(mode=mode, label=label):
                Secrecy.restore(self)
                setup()
                argv = ["read", "--confirm", digest] if mode == "read" else ["write", "c02", "--confirm", digest]
                before = self.tree()
                code, out, err = self.go(*argv)
                self.assertEqual(code, 1)
                if reason == "config_local":   # sin inquilino valido ni se llega a az: lo dice la preparacion local, con su texto fijo
                    self.assertIn(sl_cli.MSG_PLANNER_NO_TOKEN_CONFIG_AZCLI, err)
                    self.assertNotIn("cliente", err.replace("identificador de cliente", ""))
                    self.assertEqual(len(self.runner.calls), 0)
                else:
                    self.assertEqual(err.strip(), az.PLAIN.get(reason, az.PLAIN_DEFAULT))
                self.assertEqual(self.fake.log, [])                  # ni siquiera un GET
                self.assertEqual(self.refreshes, [])                 # no cae al flujo de dispositivo
                self.assertEqual(self.tree(), before)                # nada escrito
                self.assertNotIn("Escritura:", out)
                self.assertEqual(Secrecy.leaks(self, out, err), [])
                self.assertNotIn(self.tenant, out + err)
                Secrecy.restore(self)
                self.runner.calls[:] = []

    def test_read_fails_closed(self):
        self.check("read")

    def test_write_fails_closed(self):
        self.check("write")

    def test_the_messages_are_the_fixed_plain_ones_and_never_order_az_login(self):
        for _label, _setup, reason in self.scenarios(self):
            text = az.PLAIN.get(reason, az.PLAIN_DEFAULT)
            self.assertNotIn("az login", text.lower().replace("az login'", ""))
        self.assertNotEqual(az.PLAIN["no_session"], az.PLAIN["exit_code"])
        self.assertNotEqual(az.PLAIN["not_found"], az.PLAIN["no_session"])

    def test_an_interrupt_or_a_program_error_gives_the_default_message(self):
        self.ready()
        digest, _ = self.read_hash()
        for exc in (KeyboardInterrupt(), AttributeError("zqx"), NameError("zqx"), ImportError("zqx")):
            with self.subTest(exc=type(exc).__name__):
                self.runner.exc = exc
                code, out, err = self.go("read", "--confirm", digest)
                self.assertEqual((code, err.strip()), (1, az.PLAIN_DEFAULT))
                self.assertNotIn("zqx", out + err)
                self.assertEqual(self.fake.log, [])
        self.runner.exc = None


class NothingBeforeTheAnswer(Base):
    """Criterio 4 y 5: ni la vista previa ni una huella distinta lanzan az ni abren red; sin la variable no se ejecuta az."""

    def calls(self):
        return (len(self.runner.calls), len(self.resolves), len(self.fake.log), len(self.refreshes))

    def test_the_preview_launches_and_resolves_nothing_and_gives_a_hash(self):
        self.ready()
        digest, out = self.read_hash()
        self.assertRegex(digest, r"^[0-9a-f]{12}$")
        self.assertEqual(self.calls(), (0, 0, 0, 0))
        self.assertIn(sl_cli.MSG_PLANNER_SOURCE_AZCLI_WARNING, out.splitlines())
        self.assertNotIn(self.tenant, out)

    def test_a_stale_hash_stops_before_resolving_or_launching_az(self):
        self.ready()
        code, out, err = self.go("read", "--confirm", "0" * 12)
        self.assertEqual((code, err.strip()), (1, sl_cli.MSG_PLANNER_READ_CHANGED))
        self.assertEqual(self.calls(), (0, 0, 0, 0))

    def test_without_the_variable_az_is_never_run(self):
        self.ready()
        os.environ.pop(SOURCE)
        os.environ.update({TENANT_VAR: spc.TENANT, CLIENT_VAR: spc.CLIENT})
        digest, _ = self.read_hash()
        self.assertEqual(self.calls(), (0, 0, 0, 0))
        code, out, err = self.go("read", "--confirm", digest)   # flujo de dispositivo con `refresh` simulado
        self.assertEqual(code, 0, err)
        self.assertEqual((len(self.runner.calls), len(self.resolves)), (0, 0))
        self.assertEqual(len(self.refreshes), 1)
        self.assertNotIn(sl_cli.MSG_PLANNER_SOURCE_AZCLI_WARNING, out)

    def test_a_non_recognized_value_runs_nothing(self):
        self.ready()
        os.environ[SOURCE] = "AZCLI"
        code, out, err = self.go("read", "--confirm", "0" * 12)
        self.assertEqual(code, 1)
        self.assertEqual(self.calls(), (0, 0, 0, 0))

    def test_login_with_azcli_runs_no_az(self):
        self.ready()
        code, out, err = self.run_inprocess(["planner", "login"], self.service())
        self.assertEqual((code, err.strip()), (1, sl_cli.MSG_PLANNER_SOURCE_AZCLI_LOGIN))
        self.assertEqual(self.calls(), (0, 0, 0, 0))


@unittest.skipUnless(NT, "az.cmd falso: solo Windows")
class RealProcess(spc.CBase):
    """Procesos REALES con el hook de eventos del interprete y un az.cmd falso (nunca el az real; Graph no se alcanza: todos estos casos
    fallan antes o no llegan a Graph). Con la fuente azcli solo se admite UN proceso, solo dentro de read o write confirmados."""

    WRAPPER = ("import sys, runpy, json\n"
               "sys.argv = ['sl_cli.py'] + sys.argv[1:]\n"
               "procs = []\n"
               "net = []\n"
               "def hook(event, args):\n"
               "    if event == 'subprocess.Popen':\n"
               "        procs.append(repr(args))\n"
               "    elif event.startswith(('socket.', 'urllib.', 'http.client.')) or event == 'os.system':\n"
               "        net.append(event)\n"
               "sys.addaudithook(hook)\n"
               "status = 'none'\n"
               "try:\n"
               "    runpy.run_path(%r, run_name='__main__')\n"
               "except SystemExit as exc:\n"
               "    status = exc.code\n"
               "print('EXIT=' + str(status), file=sys.stderr)\n"
               "print('PROCS=' + json.dumps(procs), file=sys.stderr)\n"
               "print('NET=' + json.dumps(net), file=sys.stderr)\n")

    def setUp(self):
        super().setUp()
        self.tenant = str(uuid.uuid4())
        self.azdir = os.path.join(self.tmp, "azbin")
        os.makedirs(self.azdir)
        self.token = jwt_for(self.tenant)

    def put_az(self, body):
        with open(os.path.join(self.azdir, "az.cmd"), "w", encoding="ascii", newline="") as f:
            f.write(body)

    def run_cli(self, argv, source="azcli", with_path=True):
        wrapper = os.path.join(self.tmp, "wrapper_%d.py" % len(os.listdir(self.tmp)))
        tc.write(wrapper, self.WRAPPER % tc.SCRIPT)
        env = dict(os.environ)
        for name in (SOURCE, TENANT_VAR, CLIENT_VAR, PATH_VAR, "AZURE_CONFIG_DIR"):
            env.pop(name, None)
        env.update({TENANT_VAR: self.tenant, "HOME": self.home, "USERPROFILE": self.home, "LOCALAPPDATA": os.path.join(self.tmp, "lad")})
        if source is not None:
            env[SOURCE] = source
        if with_path:
            env[PATH_VAR] = self.azdir
        proc = subprocess.run([sys.executable, "-I", "-B", wrapper, "--target", self.target, "--cwd", self.proj] + list(argv),
                              cwd=self.work, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=180)
        lines = proc.stderr.decode("utf-8").splitlines()
        marks = dict(line.split("=", 1) for line in lines if re.match(r"(EXIT|PROCS|NET)=", line))
        err = "\n".join(line for line in lines if not re.match(r"(EXIT|PROCS|NET)=", line))
        return marks["EXIT"], json.loads(marks["PROCS"]), json.loads(marks["NET"]), proc.stdout.decode("utf-8"), err

    def digest(self):
        self.ready()
        code, out, err = self.pl(env=dict(spc.ENV, **{SOURCE: "azcli", TENANT_VAR: self.tenant}))
        self.assertEqual(code, 0, err)
        return [spc.HASH_RE.fullmatch(l).group(1) for l in out.splitlines() if spc.HASH_RE.fullmatch(l)][0]

    def test_no_session_launches_exactly_one_az_with_the_closed_arguments_and_nothing_else(self):
        digest = self.digest()
        self.put_az("@echo off\r\necho %s 1>&2\r\nexit /b 1\r\n" % SESSION_STDERR.decode("ascii"))
        code, procs, net, out, err = self.run_cli(["planner", "read", "--confirm", digest])
        self.assertEqual(code, "1")
        self.assertEqual(len(procs), 1)
        self.assertEqual(net, [])
        flat = procs[0]
        self.assertIn("get-access-token", flat)
        self.assertIn("https://graph.microsoft.com", flat)
        self.assertNotIn("login", flat.replace("--output", ""))
        self.assertEqual(err.strip().splitlines()[-1], az.PLAIN["no_session"])

    def test_a_token_in_the_output_of_a_wrong_tenant_never_reaches_the_process_arguments_output_or_errors(self):
        digest = self.digest()
        other = str(uuid.uuid4())
        token = jwt_for(other)
        body = taz.az_json(token, tenant=other).decode("ascii")
        self.put_az("@echo off\r\necho %s\r\nexit /b 0\r\n" % body)
        code, procs, net, out, err = self.run_cli(["planner", "read", "--confirm", digest])
        self.assertEqual(code, "1")
        self.assertEqual(len(procs), 1)
        self.assertEqual(net, [])
        for text in (out, err, repr(procs)):
            self.assertNotIn(token, text)
            self.assertNotIn(token.split(".")[1], text)
        self.assertEqual(err.strip().splitlines()[-1], az.PLAIN["tenant_check"])

    def test_preview_stale_hash_and_other_sources_launch_no_process(self):
        digest = self.digest()
        self.put_az("@echo off\r\nexit /b 1\r\n")
        for argv, source in ((["planner"], "azcli"), (["planner", "read", "--confirm", "0" * 12], "azcli"),
                             (["planner", "read", "--confirm", "0" * 12], None), (["planner", "read", "--confirm", digest], None)):
            with self.subTest(argv=argv, source=source):
                code, procs, net, out, err = self.run_cli(argv, source=source)
                self.assertEqual(procs, [])
                self.assertEqual(net, [])

    def test_without_the_user_path_no_az_is_launched(self):
        digest = self.digest()
        self.put_az("@echo off\r\nexit /b 0\r\n")
        code, procs, net, out, err = self.run_cli(["planner", "read", "--confirm", digest], with_path=False)
        self.assertEqual((code, procs, net), ("1", [], []))
        self.assertEqual(err.strip().splitlines()[-1], az.PLAIN["not_found"])


# --- el verificador de la frontera de sl_cli ---

AZ_MODULES = ("sl_aztoken", "sl_azcli", "sl_azguard")
FUNCS = ("_planner_azcli_token", "_planner_azcli_guard")
ENGINE = ("_planner_engine",)
FORBIDDEN_KW = ("runner", "environ", "clock", "timeout", "max_bytes", "source")


def boundary_problems(src):
    """Lista de problemas de la frontera de sl_cli con los modulos de az (vacia = cumple)."""
    tree = ast.parse(src)
    out = []
    func_of = {}
    for fn in ast.walk(tree):
        if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for node in ast.walk(fn):
                func_of.setdefault(id(node), fn.name)
    gets = 0
    for node in ast.walk(tree):
        where = func_of.get(id(node))
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.split(".")[0] in AZ_MODULES and (where not in FUNCS or alias.asname):
                    out.append("import de %s fuera de la funcion de azcli o con alias (linea %d)" % (alias.name, node.lineno))
        elif isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[0] in AZ_MODULES:
            out.append("from-import (linea %d)" % node.lineno)
        elif isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id in AZ_MODULES:
            if where not in FUNCS:
                out.append("uso de %s fuera de la funcion de azcli (linea %d)" % (node.value.id, node.lineno))
            if node.attr.startswith("_"):
                out.append("atributo privado %s.%s (linea %d)" % (node.value.id, node.attr, node.lineno))
            if node.attr not in ("get_checked_token", "resolve_az", "AzTokenError", "AzError", "PLAIN", "PLAIN_DEFAULT", "read_tenant", "read_user_path", "check_project", "PROBLEM"):
                if node.value.id != "sl_msauth":
                    out.append("atributo no permitido %s.%s (linea %d)" % (node.value.id, node.attr, node.lineno))
        elif isinstance(node, ast.Name) and node.id in AZ_MODULES and node not in [n for n in ast.walk(tree) if isinstance(n, ast.Attribute) and n.value is node]:
            parents = [a for a in ast.walk(tree) if isinstance(a, ast.Attribute) and a.value is node]
            if not parents and not isinstance(getattr(node, "ctx", None), ast.Store):
                out.append("modulo suelto %s (linea %d)" % (node.id, node.lineno))
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name):
            mod, name = node.func.value.id, node.func.attr
            if mod == "sl_aztoken" and name == "get_checked_token":
                gets += 1
                keywords = [k.arg for k in node.keywords]
                if keywords != ["zones"]:
                    out.append("get_checked_token debe llevar SOLO zones= (lleva %r)" % keywords)
                if len(node.args) != 2 or [type(a).__name__ for a in node.args] != ["Name", "Name"] or [a.id for a in node.args] != ["az_path", "tenant"]:
                    out.append("get_checked_token(az_path, tenant): argumentos distintos")
                for kw in node.keywords:
                    if kw.arg == "zones" and not (isinstance(kw.value, ast.Name) and kw.value.id == "zones"):
                        out.append("zones debe ser la variable `zones`")
            if mod == "sl_azcli" and name == "resolve_az":
                if len(node.args) != 4 or node.keywords:
                    out.append("resolve_az debe llevar 4 argumentos posicionales")
                elif [ast.unparse(a) for a in node.args] != ["user_path", "cwd", "root", "REPO_ROOT"]:
                    out.append("resolve_az debe recibir exactamente (user_path, cwd, root, REPO_ROOT)")
            if mod == "sl_azguard":
                if name != "check_project" or node.keywords or [ast.unparse(a) for a in node.args] != ["root", "cwd"]:
                    out.append("sl_azguard.%s: solo check_project(root, cwd)" % name)
            if mod == "sl_aztoken" and name != "get_checked_token":
                out.append("llamada a sl_aztoken.%s" % name)
    if gets != 1:
        out.append("debe haber exactamente una llamada a get_checked_token (hay %d)" % gets)
    # el inquilino sale SOLO de sl_msauth.read_tenant(); el PATH, de read_user_path()
    fn = [f for f in ast.walk(tree) if isinstance(f, ast.FunctionDef) and f.name == "_planner_azcli_token"]
    if len(fn) != 1:
        out.append("falta _planner_azcli_token")
    else:
        assigned = {}
        for node in ast.walk(fn[0]):
            if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
                assigned.setdefault(node.targets[0].id, []).append(node.value)
        def is_call(value, attr):
            return (isinstance(value, ast.Call) and isinstance(value.func, ast.Attribute) and value.func.attr == attr
                    and isinstance(value.func.value, ast.Name) and value.func.value.id == "sl_msauth" and not value.args and not value.keywords)
        if len(assigned.get("tenant", [])) != 1 or not is_call(assigned["tenant"][0], "read_tenant"):
            out.append("tenant debe salir solo de sl_msauth.read_tenant()")
        if len(assigned.get("user_path", [])) != 1 or not is_call(assigned["user_path"][0], "read_user_path"):
            out.append("user_path debe salir solo de sl_msauth.read_user_path()")
        zone = assigned.get("zones", [])
        if len(zone) != 1 or ast.dump(zone[0]) != ast.dump(ast.parse("(cwd, root, REPO_ROOT)", mode="eval").body):
            out.append("zones debe ser (cwd, root, REPO_ROOT)")
    # la funcion de azcli solo la llama el motor; el motor solo do_read/do_write
    callers = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id in ("_planner_azcli_token", "_planner_engine", "_planner_azcli_guard"):
            callers.setdefault(node.id, set()).add(func_of.get(id(node)))
    if callers.get("_planner_azcli_token", set()) - {"_planner_engine", "_planner_azcli_token"}:
        out.append("_planner_azcli_token la llama algo distinto del motor: %r" % sorted(callers["_planner_azcli_token"], key=str))
    if callers.get("_planner_azcli_guard", set()) - {"_planner_status", "_planner_prepare", "_planner_azcli_guard"}:
        out.append("_planner_azcli_guard la llama algo distinto de la vista previa y la preparacion")
    if callers.get("_planner_engine", set()) - {"_planner_do_read", "_planner_do_write", "_planner_engine"}:
        out.append("_planner_engine la llama algo distinto de do_read y do_write")
    return out


class Boundary(unittest.TestCase):
    def source(self):
        return read_tool("sl_cli.py")

    def test_the_real_module_passes(self):
        self.assertEqual(boundary_problems(self.source()), [])

    def test_the_verifier_catches_every_mutant(self):
        base = self.source()
        pairs = {
            "module-level-import": ("import sl_azcli\n        import sl_aztoken\n", None),
            "zones dropped": ("get_checked_token(az_path, tenant, zones=zones)", "get_checked_token(az_path, tenant)"),
            "runner passed": ("get_checked_token(az_path, tenant, zones=zones)", "get_checked_token(az_path, tenant, runner=None, zones=zones)"),
            "environ passed": ("get_checked_token(az_path, tenant, zones=zones)", "get_checked_token(az_path, tenant, environ=os.environ, zones=zones)"),
            "clock passed": ("get_checked_token(az_path, tenant, zones=zones)", "get_checked_token(az_path, tenant, clock=None, zones=zones)"),
            "tenant literal": ("tenant = sl_msauth.read_tenant()", 'tenant = "11111111-2222-3333-4444-555555555555"'),
            "private use": ("sl_aztoken.PLAIN.get(reason", "sl_aztoken._guid(reason) or sl_aztoken.PLAIN.get(reason"),
            "zones changed": ("zones = (cwd, root, REPO_ROOT)", "zones = (root, root, REPO_ROOT)"),
            "resolve zones changed": ("sl_azcli.resolve_az(user_path, cwd, root, REPO_ROOT)", "sl_azcli.resolve_az(user_path, REPO_ROOT, REPO_ROOT, REPO_ROOT)"),
            "resolve cwd dropped": ("sl_azcli.resolve_az(user_path, cwd, root, REPO_ROOT)", "sl_azcli.resolve_az(user_path, root, root, REPO_ROOT)"),
            "guard ignores cwd": ("sl_azguard.check_project(root, cwd)", "sl_azguard.check_project(root)"),
            "guard from logout": ("    failure = None\n    removed = ()\n", "    failure = None\n    removed = ()\n    _planner_azcli_guard(None, None)\n"),
            "path literal": ("user_path = sl_msauth.read_user_path()", 'user_path = "C:\\\\x"'),
            "called from status": ("    source = _planner_source()\n    # Lista cerrada", "    source = _planner_source()\n    _planner_azcli_token(root, root)\n    # Lista cerrada"),
            "extra call": ("creds = sl_aztoken.get_checked_token(az_path, tenant, zones=zones).credentials",
                           "sl_aztoken.get_checked_token(az_path, tenant, zones=zones)\n                creds = sl_aztoken.get_checked_token(az_path, tenant, zones=zones).credentials"),
        }
        for label, (old, new) in pairs.items():
            with self.subTest(mutant=label):
                self.assertIn(old, base, label)
                text = base.replace(old, "pass\n" if new is None else new, 1)
                if label == "module-level-import":
                    text = "import sl_aztoken\n" + base
                self.assertNotEqual(text, base)
                self.assertTrue(boundary_problems(text), label)

    def test_no_other_function_of_planner_launches_or_resolves_az(self):
        """Solo `_planner_azcli_token` nombra los modulos de az (por el verificador); el estado y la vista previa no los cargan."""
        tree = ast.parse(self.source())
        users = []
        for fn in [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
            if any(isinstance(n, ast.Name) and n.id in AZ_MODULES for n in ast.walk(fn)):
                users.append(fn.name)
        self.assertEqual(sorted(users), ["_planner_azcli_guard", "_planner_azcli_token"])


class Zones(Base):
    """S-I2, S-M1 y S-M2: las zonas que recibe az (cwd, raiz, clon) y la guarda del proyecto desde el cwd hasta la raiz."""

    def sub(self):
        folder = os.path.join(self.proj, "src", "deep")
        os.makedirs(folder, exist_ok=True)
        return folder

    def go_in(self, folder, *args):
        real = self.proj
        self.proj = folder
        try:
            return self.go(*args)
        finally:
            self.proj = real

    def planted_problems(self):
        """Un az.cmd plantado en una carpeta del PROYECTO, fijada como PATH del usuario: no se encuentra y no se lanza nada."""
        self.ready()
        digest, _ = self.read_hash()
        planted = os.path.join(self.proj, "bin")
        os.makedirs(planted, exist_ok=True)
        with open(os.path.join(planted, "az.cmd" if NT else "az"), "wb") as f:
            f.write(b"")
        os.environ[PATH_VAR] = planted
        del self.runner.calls[:]
        code, out, err = self.go("read", "--confirm", digest)
        ok = (code, err.strip(), len(self.runner.calls), self.fake.log) == (1, az.PLAIN["not_found"], 0, [])
        return [] if ok else ["un az plantado en el proyecto se encontro o lanzo (%r, %r)" % (code, len(self.runner.calls))]

    def test_an_az_planted_in_the_project_is_not_found(self):
        self.assertEqual(self.planted_problems(), [])

    def test_resolving_az_with_the_clone_for_every_zone_is_caught(self):
        orig = sl_azcli.resolve_az

        def mutant(path, cwd, root, clone):
            return orig(path, clone, clone, clone)
        with mock.patch.object(sl_azcli, "resolve_az", mutant):
            self.assertNotEqual(self.planted_problems(), [])

    def zones_seen(self, folder, patches=()):
        seen = []
        real = az.get_checked_token

        def spy(*args, **kwargs):
            seen.append(kwargs.get("zones"))
            return real(*args, **kwargs)
        self.ready()
        digest, _ = self.read_hash()
        with mock.patch.object(az, "get_checked_token", spy), contextlib.ExitStack() as stack:
            for patch in patches:
                stack.enter_context(patch)
            code, out, err = self.go_in(folder, "read", "--confirm", digest)
        return code, seen, err

    def zone_problems(self, folder, patches=()):
        code, seen, err = self.zones_seen(folder, patches)
        key = lambda path: os.path.normcase(os.path.realpath(path))
        if code != 0 or len(seen) != 1:
            return ["no hubo una lectura correcta (%r, %r)" % (code, len(seen))]
        cwd, root, clone = seen[0]
        problems = []
        if key(cwd) != key(folder):
            problems.append("la zona del cwd no es el --cwd del usuario")
        if key(root) != key(self.proj):
            problems.append("la zona de la raiz no es la raiz del proyecto")
        if key(clone) != key(sl_cli.REPO_ROOT):
            problems.append("la zona del clon no es el clon")
        return problems

    def test_a_subfolder_cwd_reaches_get_checked_token_as_the_first_zone(self):
        self.assertEqual(self.zone_problems(self.sub()), [])

    def test_passing_the_root_as_the_cwd_zone_is_caught(self):
        real = sl_cli._planner_confirmed
        with_root = mock.patch.object(sl_cli, "_planner_confirmed", lambda cwd, root, *rest: real(root, root, *rest))
        self.assertNotEqual(self.zone_problems(self.sub(), (with_root,)), [])

    def hostile(self, folder):
        os.makedirs(os.path.join(folder, ".claude"), exist_ok=True)
        with open(os.path.join(folder, ".claude", "settings.json"), "w", encoding="ascii") as f:
            f.write(json.dumps({"env": {PATH_VAR: "x"}}) + "\n")

    def hostile_problems(self, folder, where, mode="read"):
        """Ajustes hostiles en `where` con el cwd en `folder`: `read` y `write` deben salir 1 con el motivo fijo de project_env, SIN buscar ni
        lanzar az (la guarda corre antes de resolverlo) ni tocar Graph; la vista previa no da huella y tampoco busca az."""
        found = None
        if mode == "write":
            found = self.prepare()
            digest = found["c02"][1]
        else:
            self.ready()
            digest = self.read_hash()[0] if mode == "read" else None
        self.hostile(where)
        for log in (self.runner.calls, self.resolves, self.fake.log):
            del log[:]
        if mode == "preview":
            real = self.proj
            self.proj = folder
            try:
                code, out, err = self.run_inprocess(["planner"], self.service())
            finally:
                self.proj = real
            lines = out.splitlines()
            ok = (code == 0 and not any(line.startswith("Huella de la lectura:") for line in lines)
                  and "Sin huella de lectura: " + az.PLAIN["project_env"] in lines)
            ok = ok and (len(self.runner.calls), len(self.resolves), self.fake.log) == (0, 0, [])
        else:
            argv = ["read", "--confirm", digest] if mode == "read" else ["write", "c02", "--confirm", digest]
            code, out, err = self.go_in(folder, *argv)
            ok = (code, err.strip(), len(self.runner.calls), len(self.resolves), self.fake.log) == (1, az.PLAIN["project_env"], 0, 0, [])
        return [] if ok else ["la configuracion hostil en %s no detuvo %s (%r, %r, %r)" % (
            os.path.basename(where), mode, code, len(self.runner.calls), len(self.resolves))]

    def reset_hostile(self, *folders):
        for folder in folders:
            shutil.rmtree(os.path.join(folder, ".claude"), ignore_errors=True)

    def test_hostile_settings_in_the_cwd_or_in_an_intermediate_folder_stop_the_read(self):
        sub = self.sub()
        self.assertEqual(self.hostile_problems(sub, sub), [])
        shutil.rmtree(os.path.join(sub, ".claude"))
        self.assertEqual(self.hostile_problems(sub, os.path.dirname(sub)), [])   # carpeta intermedia

    def test_hostile_settings_in_a_subfolder_stop_write_and_preview_too(self):
        sub = self.sub()
        for mode in ("read", "write", "preview"):
            with self.subTest(mode=mode):
                self.reset_hostile(sub, os.path.dirname(sub))
                self.assertEqual(self.hostile_problems(sub, sub, mode), [])
                self.reset_hostile(sub)
                self.assertEqual(self.hostile_problems(sub, os.path.dirname(sub), mode), [])

    def test_hostile_settings_in_an_ancestor_above_the_root_stop_read_write_and_preview(self):
        """H-N2: un .claude/settings.json por ENCIMA de la raiz (proyecto sin .git, submodulos, sesion abierta en un ancestro) tambien detiene."""
        sub = self.sub()
        self.addCleanup(shutil.rmtree, os.path.join(self.tmp, ".claude"), True)
        for mode in ("read", "write", "preview"):
            with self.subTest(mode=mode):
                self.reset_hostile(self.tmp)
                self.assertEqual(self.hostile_problems(sub, self.tmp, mode), [])

    def test_the_personal_claude_folder_is_not_a_project_setting(self):
        """H-N2: el `.claude` de la carpeta personal (configuracion de usuario) no detiene aunque fije variables vigiladas."""
        self.ready()
        digest, _ = self.read_hash()
        self.hostile(self.tmp)
        self.addCleanup(shutil.rmtree, os.path.join(self.tmp, ".claude"), True)
        with mock.patch.object(sl_azguard, "_home", lambda: self.tmp):
            code, out, err = self.go("read", "--confirm", digest)
        self.assertEqual((code, err), (0, ""))
        code, out, err = self.go("read", "--confirm", digest)   # control: sin esa excepcion se detiene
        self.assertEqual((code, err.strip()), (1, az.PLAIN["project_env"]))

    def test_a_guard_that_only_looks_at_the_root_is_caught(self):
        real = sl_azguard.check_project
        sub = self.sub()
        with mock.patch.object(sl_azguard, "check_project", lambda root, cwd=None: real(root)):
            self.assertNotEqual(self.hostile_problems(sub, sub), [])

    def test_a_guard_that_ignores_the_ancestors_is_caught(self):
        sub = self.sub()
        self.addCleanup(shutil.rmtree, os.path.join(self.tmp, ".claude"), True)
        self.assertEqual(self.hostile_problems(sub, self.tmp), [])   # control: el codigo real detiene
        self.reset_hostile(self.tmp)
        with mock.patch.object(sl_azguard, "_ancestors", lambda root: []):
            self.assertNotEqual(self.hostile_problems(sub, self.tmp), [])

    def test_mutants_that_pass_the_root_as_the_cwd_are_caught_per_path(self):
        sub = self.sub()
        real_write, real_read, real_status = sl_cli._planner_do_write, sl_cli._planner_do_read, sl_cli._planner_status
        mutants = (("write", "_planner_do_write", lambda root, key, confirm, source, cwd=None: real_write(root, key, confirm, source, root)),
                   ("read", "_planner_do_read", lambda root, confirm, source, cwd=None: real_read(root, confirm, source, root)),
                   ("preview", "_planner_status", lambda cwd, root: real_status(root, root)))
        for mode, name, mutant in mutants:
            with self.subTest(mode=mode):
                self.reset_hostile(sub, os.path.dirname(sub))
                self.assertEqual(self.hostile_problems(sub, sub, mode), [])   # el codigo real detiene
                self.reset_hostile(sub)
                with mock.patch.object(sl_cli, name, mutant):
                    self.assertNotEqual(self.hostile_problems(sub, sub, mode), [])

    def test_the_two_copies_of_the_guard_are_watched_separately(self):
        """S-M4: la de sl_cli (antes de resolver az) la vigila `resolves == 0`; la de get_checked_token, una llamada directa con ajustes
        hostiles solo en el cwd."""
        sub = self.sub()
        self.reset_hostile(sub)
        self.assertEqual(self.hostile_problems(sub, sub), [])
        self.reset_hostile(sub)
        with mock.patch.object(sl_cli, "_planner_azcli_guard", lambda root, cwd: None):   # sin la copia de sl_cli
            problems = self.hostile_problems(sub, sub)
        self.assertEqual(len(problems), 1, problems)
        self.assertIn("(1, 0, 1)", problems[0])   # sale 1 por la guarda de az, pero ya se busco az (resolves == 1)
        self.assertEqual(self.zone_copy_problems(sub), [])
        real_zone = az._zone_reason

        def without_the_zone_copy(source, zones):
            with mock.patch.object(sl_azguard, "check_project", lambda *a, **k: None):
                return real_zone(source, zones)
        with mock.patch.object(az, "_zone_reason", without_the_zone_copy):
            self.assertNotEqual(self.zone_copy_problems(sub), [])

    def zone_copy_problems(self, sub):
        """`get_checked_token(zones=...)` con ajustes hostiles SOLO en el cwd: project_env y ningun lanzamiento (copia de sl_aztoken)."""
        self.reset_hostile(sub, self.proj)
        self.hostile(sub)
        del self.runner.calls[:]
        try:
            az.get_checked_token(os.path.join(self.azdir, "az.cmd" if NT else "az"), self.tenant, zones=(sub, self.proj, sl_cli.REPO_ROOT))
        except az.AzTokenError as exc:
            return [] if (exc.reason, len(self.runner.calls)) == ("project_env", 0) else ["motivo %r, lanzamientos %d" % (exc.reason, len(self.runner.calls))]
        return ["get_checked_token no detuvo los ajustes hostiles del cwd"]


class Messages(Base):
    """S-I1: con azcli ninguna salida manda a `/sl-planner login` (se niega con azcli) ni pide el cliente."""

    def test_no_text_of_the_azcli_source_names_the_login(self):
        for reason in list(sl_cli.PLANNER_PLAIN) + [None, "zqx-unknown"]:
            motive, step = sl_cli._planner_plain_pair(reason, "azcli")
            self.assertNotIn("login", (motive + " " + step).lower(), reason)
        self.assertEqual(sl_cli._planner_plain_pair("unauthorized"), sl_cli.PLANNER_PLAIN["unauthorized"])   # sin fuente: la de dispositivo
        for text in list(sl_cli.PLANNER_PLAIN_AZCLI.values()):
            self.assertNotIn("login", " ".join(text).lower())
        self.assertNotIn("login", sl_cli.MSG_PLANNER_NO_TOKEN_CONFIG_AZCLI)
        self.assertIn("SYNCLAYER_PLANNER_TENANT", sl_cli.MSG_PLANNER_NO_TOKEN_CONFIG_AZCLI)
        self.assertEqual(set(sl_cli.PLANNER_PLAIN_AZCLI), {"bad_credentials", "unauthorized", "forbidden"})
        self.assertIn("Tasks.ReadWrite", " ".join(sl_cli.PLANNER_PLAIN_AZCLI["forbidden"]))
        self.assertIn("sin verificar", " ".join(sl_cli.PLANNER_PLAIN_AZCLI["forbidden"]))
        # la fuente de dispositivo conserva su texto
        self.assertIn("/sl-planner login", " ".join(sl_cli.PLANNER_PLAIN["unauthorized"]))
        self.assertIn("/sl-planner login", " ".join(sl_cli.PLANNER_PLAIN["bad_credentials"]))

    def login_problems(self):
        self.ready()
        digest, _ = self.read_hash()
        problems = []
        for status in (401, 403):
            self.fake.script["GETPLAN"].append(("status", status))
            code, out, err = self.go("read", "--confirm", digest)
            if code != 1 or "login" in (out + err).lower():
                problems.append("el estado %d dio un texto con login o no salio 1 (%r)" % (status, code))
        return problems

    def test_a_401_and_a_403_with_azcli_never_name_the_login(self):
        self.assertEqual(self.login_problems(), [])

    def test_restoring_the_device_texts_is_caught(self):
        with mock.patch.object(sl_cli, "PLANNER_PLAIN_AZCLI", {}):
            self.assertNotEqual(self.login_problems(), [])

    def device_problems(self):
        """S-M3: con la fuente de dispositivo un 401 sigue mandando a `/sl-planner login` (por `go`, no por la funcion pura)."""
        self.ready()
        os.environ.pop(SOURCE)
        os.environ.update({TENANT_VAR: spc.TENANT, CLIENT_VAR: spc.CLIENT})
        digest, _ = self.read_hash()
        self.fake.script["GETPLAN"].append(("status", 401))
        code, out, err = self.go("read", "--confirm", digest)
        problems = []
        if code != 1 or any("/sl-planner login" not in text or sl_cli.PLANNER_PLAIN["unauthorized"][0] not in text for text in (out, err)):
            problems.append("el 401 de dispositivo no dio el texto de dispositivo (%r)" % code)
        return problems

    def test_a_401_with_the_device_source_names_the_login_and_the_next_azcli_run_does_not(self):
        self.assertEqual(self.device_problems(), [])
        os.environ[SOURCE] = "azcli"   # una invocacion posterior con azcli no arrastra nada de la anterior
        self.assertEqual(self.login_problems(), [])

    def test_a_failure_text_forced_to_the_device_one_is_caught_with_azcli(self):
        real_failure = sl_cli._planner_failure_line
        with mock.patch.object(sl_cli, "_planner_failure_line", lambda out, source="device": real_failure(out, "device")):
            self.assertNotEqual(self.login_problems(), [])

    def test_a_failure_text_forced_to_the_azcli_one_is_caught_with_the_device_source(self):
        real_failure = sl_cli._planner_failure_line
        with mock.patch.object(sl_cli, "_planner_failure_line", lambda out, source="device": real_failure(out, "azcli")):
            self.assertNotEqual(self.device_problems(), [])


class PreviewGuard(Base):
    """H-L1 y H-L3: la guarda del proyecto tambien en la vista previa (sin red ni procesos) y la fuente en la huella."""

    def preview_problems(self):
        self.ready()
        os.makedirs(os.path.join(self.proj, ".claude"), exist_ok=True)
        with open(os.path.join(self.proj, ".claude", "settings.json"), "w", encoding="ascii") as f:
            f.write(json.dumps({"env": {"PATH": "x"}}) + "\n")
        code, out, err = self.run_inprocess(["planner"], self.service())
        lines = out.splitlines()
        problems = []
        if code != 0 or any(line.startswith("Huella de la lectura:") for line in lines):
            problems.append("la vista previa dio una huella con un proyecto hostil")
        if "Sin huella de lectura: " + az.PLAIN["project_env"] not in lines:
            problems.append("falta la linea fija de project_env")
        if (len(self.runner.calls), len(self.resolves), len(self.fake.log)) != (0, 0, 0):
            problems.append("la vista previa lanzo az o abrio red")
        return problems

    def test_the_preview_refuses_a_hostile_project_without_a_hash(self):
        self.assertEqual(self.preview_problems(), [])

    def test_a_preview_without_the_guard_is_caught(self):
        with mock.patch.object(sl_cli, "_planner_azcli_guard", lambda root, cwd: None):
            self.assertNotEqual(self.preview_problems(), [])

    def test_the_source_is_in_the_azcli_hash_and_the_tenant_is_not(self):
        self.ready()
        digest, _ = self.read_hash()
        os.environ[TENANT_VAR] = str(uuid.uuid4())
        other_tenant, _ = self.read_hash()
        self.assertEqual(other_tenant, digest)   # el inquilino NO entra en la huella
        os.environ.pop(SOURCE)
        os.environ.update({TENANT_VAR: spc.TENANT, CLIENT_VAR: spc.CLIENT})
        device, _ = self.read_hash()
        self.assertNotEqual(device, digest)      # con azcli la fuente SI entra

    def test_the_azcli_hash_is_refused_by_the_device_source(self):
        self.ready()
        digest, _ = self.read_hash()
        os.environ.pop(SOURCE)
        os.environ.update({TENANT_VAR: spc.TENANT, CLIENT_VAR: spc.CLIENT})
        code, out, err = self.go("read", "--confirm", digest)
        self.assertEqual((code, err.strip()), (1, sl_cli.MSG_PLANNER_READ_CHANGED))
        self.assertEqual(self.refreshes, [])


class WriteFingerprint(Base):
    """H-N1: la huella de una escritura que se muestra y se compara ata la fuente (la de dispositivo no cambia): una huella mostrada con una
    fuente no vale con la otra."""

    def azcli_and_device(self):
        found = self.prepare()
        azcli = found["c02"][1]
        os.environ.pop(SOURCE)
        os.environ.update({TENANT_VAR: spc.TENANT, CLIENT_VAR: spc.CLIENT})
        device = self.writes_of(self.read()[1])["c02"][1]
        os.environ.update({SOURCE: "azcli", TENANT_VAR: self.tenant})
        os.environ.pop(CLIENT_VAR, None)
        return azcli, device

    def fingerprint_problems(self):
        azcli, device = self.azcli_and_device()
        problems = []
        if azcli == device:
            problems.append("la huella de escritura es la misma con las dos fuentes")
        for label, source_on, shown in (("azcli con la de dispositivo", True, device), ("dispositivo con la de azcli", False, azcli)):
            if not source_on:
                os.environ.pop(SOURCE)
                os.environ.update({TENANT_VAR: spc.TENANT, CLIENT_VAR: spc.CLIENT})
            del self.fake.log[:]
            code, out, err = self.go("write", "c02", "--confirm", shown)
            wrote = [m for m, _p in self.methods() if m in NO_WRITES]
            if (code, wrote, self.map_cards()) != (1, [], None) or sl_cli.MSG_PLANNER_WRITE_CHANGED not in err:
                problems.append("%s: escribio o no dio el texto fijo (%r, %r)" % (label, code, wrote))
            if not source_on:
                os.environ.update({SOURCE: "azcli", TENANT_VAR: self.tenant})
                os.environ.pop(CLIENT_VAR, None)
        return problems

    def test_a_fingerprint_shown_with_one_source_is_not_valid_with_the_other(self):
        self.assertEqual(self.fingerprint_problems(), [])

    def test_the_device_fingerprint_keeps_its_value_and_the_azcli_one_is_twelve_hex(self):
        self.assertEqual(sl_cli._planner_wfp("0123456789ab", "device"), "0123456789ab")
        derived = sl_cli._planner_wfp("0123456789ab", "azcli")
        self.assertRegex(derived, r"^[0-9a-f]{12}$")
        self.assertNotEqual(derived, "0123456789ab")
        self.assertEqual(derived, sl_cli._planner_wfp("0123456789ab", "azcli"))
        self.assertNotEqual(derived, sl_cli._planner_wfp("0123456789ac", "azcli"))

    def raw_leak(self, patch_info=None):
        """True si la huella CRUDA (la de la fuente de dispositivo) sale en alguna linea de la salida de `read` con azcli."""
        _azcli, device = self.azcli_and_device()
        if patch_info is None:
            code, out, err = self.read()
        else:
            with patch_info(device):
                code, out, err = self.read()
        self.assertEqual(code, 0, err)
        self.assertIn("Escritura: c02", out)
        return device in out

    def test_the_raw_fingerprint_never_appears_in_the_azcli_output(self):
        self.assertFalse(self.raw_leak())

    def test_a_describe_that_receives_the_raw_fingerprint_is_caught(self):
        def patch_info(device):
            def new(cls, items):
                items = tuple(items)
                return tuple.__new__(cls, items[:6] + (device,) + items[7:])
            return mock.patch.object(sl_planner.WriteInfo, "__new__", new)
        self.assertTrue(self.raw_leak(patch_info))

    def test_the_matching_azcli_fingerprint_writes(self):
        azcli, _device = self.azcli_and_device()
        code, out, err = self.go("write", "c02", "--confirm", azcli)
        self.assertEqual((code, err), (0, ""), out)

    def test_a_fingerprint_that_ignores_the_source_is_caught(self):
        with mock.patch.object(sl_cli, "_planner_wfp", lambda fingerprint, source: fingerprint):
            self.assertNotEqual(self.fingerprint_problems(), [])

    def test_a_display_or_a_comparison_that_ignores_the_source_is_caught(self):
        real = sl_cli._planner_confirm
        with mock.patch.object(sl_cli, "_planner_confirm", lambda fingerprint, info, source="device": real(fingerprint, info, "device")):
            self.assertNotEqual(self.fingerprint_problems(), [])


class Budget(unittest.TestCase):
    """S-M5: az (plazo, gracia de salida y uniones de los lectores) mas el cliente de Planner caben en el plazo del lanzador."""

    def test_the_az_time_plus_the_planner_deadline_fits_the_launcher_timeout(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("launcher_for_c43", os.path.join(ROOT, "synclayer", "launcher.py"))
        launcher = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(launcher)
        total = az.AZ_TIMEOUT + az.EXIT_GRACE + 2 * ui_jobs.JOIN_GRACE + sl_planner.INVOCATION_DEADLINE
        self.assertLess(total, launcher.RUN_TIMEOUT)


# --- mutantes de comportamiento ---

class Mutants(Base):
    """Cada comprobacion devuelve la lista de problemas: [] sobre el codigo real, no vacia sobre el mutante EJECUTADO."""

    def preview_problems(self):
        self.ready()
        del self.runner.calls[:]
        del self.resolves[:]
        code, out, err = self.run_inprocess(["planner"], self.service())
        if code != 0:
            return ["la vista previa no salio 0 (%r)" % code]
        return [] if (len(self.runner.calls), len(self.resolves)) == (0, 0) else ["la vista previa lanzo o busco az"]

    def stale_problems(self):
        self.ready()
        del self.runner.calls[:]
        del self.resolves[:]
        code, out, err = self.go("read", "--confirm", "0" * 12)
        return [] if (code, len(self.runner.calls), len(self.resolves), self.fake.log) == (1, 0, 0, []) else ["una huella distinta llego a az o a la red"]

    def once_problems(self):
        self.ready()
        digest, _ = self.read_hash()
        del self.runner.calls[:]
        code, out, err = self.go("read", "--confirm", digest)
        return [] if (code, len(self.runner.calls)) == (0, 1) else ["no lanzo az exactamente una vez (%r)" % len(self.runner.calls)]

    def retry_problems(self):
        self.ready()
        digest, _ = self.read_hash()
        self.put_result(2, b"", b"zqx")
        del self.runner.calls[:]
        self.go("read", "--confirm", digest)
        return [] if len(self.runner.calls) == 1 else ["reintento de az (%d lanzamientos)" % len(self.runner.calls)]

    def refusal_problems(self, label):
        """El escenario `label` debe salir 1, sin peticiones a Graph ni al flujo de dispositivo."""
        self.ready()
        digest, _ = self.read_hash()
        setup = dict(Failures.cases(self))[label]
        setup()
        code, out, err = self.go("read", "--confirm", digest)
        problems = []
        if code != 1:
            problems.append("%s: no salio 1 (%r)" % (label, code))
        if self.fake.log:
            problems.append("%s: llego a Graph" % label)
        if self.refreshes:
            problems.append("%s: cayo al flujo de dispositivo" % label)
        return problems

    def stale_write_problems(self):
        found = self.prepare()
        del self.fake.log[:]
        code, out, err = self.go("write", "c02", "--confirm", "0" * 12)
        wrote = [m for m, _p in self.methods() if m in NO_WRITES]
        return [] if (code, wrote, self.map_cards()) == (1, [], None) else ["una huella de escritura vieja escribio"]

    def everything(self):
        problems = []
        for check in (self.preview_problems, self.stale_problems, self.once_problems, self.retry_problems,
                      lambda: self.refusal_problems("otro inquilino (campo tenant y tid)"),
                      lambda: self.refusal_problems("tenant de az igual pero sin tid"),
                      lambda: self.refusal_problems("carpeta de configuracion de az dentro del proyecto"),
                      lambda: self.refusal_problems("sin sesion"), self.stale_write_problems):
            Secrecy.restore(self)
            problems += check()
        return problems

    def test_the_real_code_has_no_problems(self):
        self.assertEqual(self.everything(), [])

    def test_a_status_that_resolves_az_is_caught(self):
        real = sl_cli._planner_reasons

        def mutant(root, info, files, rows, state, cut, source="device"):
            sl_azcli.resolve_az(self.azdir, root, root, sl_cli.REPO_ROOT)
            return real(root, info, files, rows, state, cut, source)
        with mock.patch.object(sl_cli, "_planner_reasons", mutant):
            self.assertEqual(self.preview_problems(), ["la vista previa lanzo o busco az"])

    def test_a_status_that_launches_az_is_caught(self):
        real = sl_cli._planner_reasons

        def mutant(root, info, files, rows, state, cut, source="device"):
            sl_cli._planner_azcli_token(root, root)
            return real(root, info, files, rows, state, cut, source)
        with mock.patch.object(sl_cli, "_planner_reasons", mutant):
            self.assertEqual(self.preview_problems(), ["la vista previa lanzo o busco az"])

    def test_launching_az_before_validating_the_hash_is_caught(self):
        real = sl_cli._planner_prepare

        def mutant(root, source="device", cwd=None):
            sl_cli._planner_azcli_token(root, root)
            return real(root, source, cwd)
        with mock.patch.object(sl_cli, "_planner_prepare", mutant):
            self.assertNotEqual(self.stale_problems(), [])

    def test_a_retry_is_caught(self):
        real = sl_cli._planner_azcli_token

        def mutant(root, cwd):
            out = real(root, cwd)
            return out if out[0] is not None else real(root, cwd)
        with mock.patch.object(sl_cli, "_planner_azcli_token", mutant):
            self.assertNotEqual(self.retry_problems(), [])

    def test_not_checking_the_tenant_claim_is_caught(self):
        with mock.patch.object(az, "_claims_tid_ok", lambda *a, **k: True):
            self.assertNotEqual(self.refusal_problems("tenant de az igual pero sin tid"), [])

    def test_not_checking_the_tenant_at_all_is_caught(self):
        # el mutante entrega siempre la credencial del primer resultado sin mirar el inquilino
        def lenient(az_path, expected_tenant, **kw):
            return az.AzToken(ms.MsCredentials(self.token), 2 ** 33, expected_tenant)
        with mock.patch.object(az, "get_checked_token", lenient):
            self.assertNotEqual(self.refusal_problems("otro inquilino (campo tenant y tid)"), [])

    def test_omitting_the_zones_is_caught(self):
        real = az.get_checked_token

        def mutant(az_path, expected_tenant, **kw):
            kw.pop("zones", None)
            return real(az_path, expected_tenant, **kw)
        with mock.patch.object(az, "get_checked_token", mutant):
            self.assertNotEqual(self.refusal_problems("carpeta de configuracion de az dentro del proyecto"), [])

    def test_passing_a_runner_that_bypasses_the_closed_launch_is_caught_by_the_verifier(self):
        text = read_tool("sl_cli.py").replace("get_checked_token(az_path, tenant, zones=zones)",
                                              "get_checked_token(az_path, tenant, runner=lambda *a: None, zones=zones)", 1)
        self.assertNotEqual(boundary_problems(text), [])

    def test_falling_back_to_the_device_flow_is_caught(self):
        real = sl_cli._planner_azcli_token

        def mutant(root, cwd):
            out = real(root, cwd)
            if out[0] is None:   # el mutante canjea de verdad una sesion de dispositivo (sl_msauth.refresh, que EBase cuenta)
                ms.refresh(object(), object())
            return out
        with mock.patch.object(sl_cli, "_planner_azcli_token", mutant):
            self.assertNotEqual(self.refusal_problems("sin sesion"), [])

    def test_writing_without_validating_the_fingerprint_is_caught(self):
        with mock.patch.object(sl_cli, "_planner_confirm", lambda fingerprint, info, source="device": True):
            self.assertNotEqual(self.stale_write_problems(), [])


class Gates(unittest.TestCase):
    """Criterio 7 y las constantes: los manifiestos y las skills estan al dia, y la skill nombra el aviso y prohibe `az login`."""

    def run_check(self, script):
        proc = subprocess.run([sys.executable, "-B", os.path.join(TOOLS, script), "--check"], cwd=ROOT, capture_output=True, timeout=300)
        return proc.returncode

    def test_the_two_checks_exit_zero(self):
        self.assertEqual(self.run_check("build_commands.py"), 0)
        self.assertEqual(self.run_check("build_manifest.py"), 0)

    def test_the_skill_never_offers_az_login_and_names_the_notice(self):
        with open(os.path.join(ROOT, "skills", "sl-planner", "SKILL.md"), encoding="utf-8") as f:
            text = f.read()
        self.assertIn("never run, suggest or offer `az login`", text)
        self.assertIn("`Aviso:`", text)
        self.assertIn("console of their own, outside Claude Code", text)

    def test_planner_allowed_has_no_az_or_new_git_line(self):
        import build_commands as bc
        for line in bc.PLANNER_ALLOWED:
            self.assertTrue(line.startswith("git "), line)
            self.assertNotIn("az ", line)


if __name__ == "__main__":
    unittest.main()
