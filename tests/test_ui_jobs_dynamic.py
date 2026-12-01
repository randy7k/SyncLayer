"""Pruebas DINAMICAS de la capa de ejecucion de procesos de la UI local (Fase 7, T7): hijos reales (python y Windows
PowerShell) lanzados por el servidor real (make_server en 127.0.0.1, puerto 0, hilo propio) a traves de HTTP.

Que se prueba y con que (real = proceso, Job Object y servidor reales; parche = un atributo de la prueba cambiado):
  1. Entorno del hijo (real): al hijo python y al hijo PowerShell solo llegan los nombres de JOB_ENV_NAMES mas PATH y lo
     que el propio arranque de PowerShell anade (PS_OWN_NAMES, fijado con lo observado). PATH es el armado por el
     servidor. El padre lleva (mock.patch.dict os.environ) una clave de API, PYTHONPATH, PYTHONHOME, PSModulePath, un PATH
     hostil, COMSPEC, PSExecutionPolicyPreference=Restricted, BROWSER y el token del servidor: nada de eso llega.
  2. Herencia del socket (real): el hijo prueba socket.socket(fileno=h) para h en range(4, 4096, 4); ninguno da el
     puerto del servidor y un control positivo (un socket que abre el propio hijo) si se encuentra.
  3. Salida grande (real): 1 MiB, 16 MiB exactos y 16 MiB + 1 byte por stdout, 512 K y 512 K + 1 caracteres, caracteres
     astrales y bytes UTF-8 invalidos; siempre JSON ASCII valido. Pico de memoria del proceso del servidor medido con
     GetProcessMemoryInfo (tope 400 MiB).
  4. Concurrencia (real): 30 POST simultaneos a /api/report con un hijo que duerme; un solo 200, nunca mas de un hijo
     vivo; los hilos del servidor vuelven a su base. Tres rondas.
  5. Candado abandonado: con el Job REAL (control) el nieto muere y la respuesta es 504 job_timeout. Para provocar
     job_hung se PARCHEA ui_jobs._WinJob.assign (no asigna el hijo al Job: un nieto fuera del Job conserva la tuberia
     abierta y run_job no vuelve a tiempo); el resto (run_job, hilo, candado, HTTP, procesos) es real. Se comprueba
     504 job_hung, 409 job_hung_busy mientras el hilo vive, que NUNCA se lanza un segundo hijo (archivos de arranque y
     censo de procesos) y que al terminar el hilo el siguiente trabajo corre.
  6. Tras CADA prueba: ningun proceso cuya linea de comandos lleve la marca de la carpeta de la prueba (padre, hijo,
     nieto, PowerShell), ninguna carpeta %TEMP%\\synclayer-* nueva y el repositorio (cwd de los hijos) intacto.

No duplica RealDryRunEndToEnd ni RealReportEndToEnd (tests/test_ui_api.py). Solo biblioteca estandar; todo en carpetas
temporales; HOME, USERPROFILE, HOMEDRIVE y HOMEPATH temporales (nunca el ~/.claude real); sin red externa.
"""

import glob
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import names as nm  # noqa: E402,F401  (los nombres de rol salen de tests/names.py; esta prueba no usa ninguno)
import test_ui_api as tua  # noqa: E402
import test_ui_jobs as tuj  # noqa: E402
import ui_jobs as uj  # noqa: E402
import ui_server as us  # noqa: E402

SYS_ENV = dict(os.environ)   # entorno real, antes de cualquier parche: lo usan los ayudantes (taskkill, censo)
REAL_POWERSHELL = us.resolve_powershell()[0]
IS_NT = os.name == "nt"
MIB = 1024 * 1024
MEMORY_LIMIT = 400 * MIB

# Nombres que Windows PowerShell 5.1 anade por si mismo al proceso (fijados con lo observado en esta maquina).
PS_OWN_NAMES = frozenset(["PSMODULEPATH", "PSEXECUTIONPOLICYPREFERENCE"])
# Nombres que anade el arranque de python (observado: ninguno).
PY_OWN_NAMES = frozenset()

CENSUS_SCRIPT = ("Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -and "
                 "$_.CommandLine.Contains($env:SL_MARK) -and $_.ProcessId -ne $PID } | "
                 "ForEach-Object { [string]$_.ProcessId + '|' + $_.Name }")

# ---------------------------------------------------------------- scripts hijo (se escriben en la carpeta de la prueba)

ENV_PY = """import json, os, sys
json.dump({"env": dict(os.environ), "argv": sys.argv, "exe": sys.executable, "cwd": os.getcwd()}, sys.stdout)
"""

ENV_PS1 = """param([string]$Target, [switch]$DryRun)
Get-ChildItem Env: | Sort-Object Name | ForEach-Object { 'ENV:' + $_.Name + '=' + $_.Value }
'MODE=' + $ExecutionContext.SessionState.LanguageMode
'TARGET=' + $Target
'DRY=' + $DryRun.IsPresent
'ARGS=' + ($args -join ' ')
"""

SOCKET_PY = """import json, os, socket, sys
here = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(here, "mode.json")) as f:
    port = json.load(f)["port"]
ctl = socket.socket()
ctl.bind(("127.0.0.1", 0))
cport = ctl.getsockname()[1]
hits, ctl_hits, probed, errors = [], [], 0, 0
for h in range(4, 4096, 4):
    try:
        s = socket.socket(fileno=h)
    except Exception:
        errors += 1
        continue
    try:
        probed += 1
        try:
            name = s.getsockname()
        except Exception:
            continue
        if len(name) >= 2 and name[1] == port:
            hits.append(h)
        if len(name) >= 2 and name[1] == cport:
            ctl_hits.append(h)
    finally:
        s.detach()
json.dump({"hits": hits, "control": ctl_hits, "probed": probed, "errors": errors}, sys.stdout)
"""

BIG_PY = """import base64, json, os, sys
here = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(here, "mode.json")) as f:
    mode = json.load(f)
out = sys.stdout.buffer if mode.get("stream", "out") == "out" else sys.stderr.buffer
if "raw" in mode:
    out.write(base64.b64decode(mode["raw"]))
else:
    unit = mode.get("unit", "a").encode("utf-8")
    left = mode["count"]
    block = 65536
    while left > 0:
        n = min(left, block)
        out.write(unit * n)
        left -= n
out.flush()
"""

SLEEP_PY = """import json, os, sys, time
here = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(here, "mode.json")) as f:
    mode = json.load(f)
pid = os.getpid()
start = time.time()
live = os.path.join(here, "live", str(pid))
with open(live, "w") as f:
    f.write("x")
with open(os.path.join(here, "runs", str(pid)), "w") as f:
    f.write("%r" % start)
try:
    # el hijo vive hasta que la prueba crea "release" (o 60 s): la duracion no depende del reloj de los clientes
    end = time.time() + 60
    while time.time() < end and not os.path.exists(os.path.join(here, "release")):
        time.sleep(0.02)
finally:
    with open(os.path.join(here, "runs", str(pid)), "w") as f:
        f.write("%r %r" % (start, time.time()))
    os.remove(live)
sys.stdout.write("done")
"""

CHAIN_PY = """import os, subprocess, sys
here = os.path.dirname(os.path.abspath(__file__))
mark = os.path.basename(here)
with open(os.path.join(here, "starts", str(os.getpid())), "w") as f:
    f.write("x")
gc = subprocess.Popen([sys.executable, "-B", "-c", "import time; time.sleep(110)", mark],
                      stdin=subprocess.DEVNULL, stdout=sys.stdout.fileno(), stderr=sys.stderr.fileno())
with open(os.path.join(here, "gc.pid"), "w") as f:
    f.write(str(gc.pid))
sys.stdout.write("parent done")
sys.stdout.flush()
"""

PLAIN_PY = """import os, sys
here = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(here, "starts", str(os.getpid())), "w") as f:
    f.write("x")
sys.stdout.write("plain done")
"""


# ---------------------------------------------------------------- ayudantes


def synclayer_tmp_dirs():
    return set(glob.glob(os.path.join(tempfile.gettempdir(), "synclayer-*")))


def run_helper(argv, env=None, timeout=120):
    return subprocess.run(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          env=SYS_ENV if env is None else env, timeout=timeout)


def census(mark):
    """Procesos (pid|nombre) cuya linea de comandos contiene `mark`. None sin PowerShell (no se puede contar)."""
    if not REAL_POWERSHELL:
        return None
    env = dict(SYS_ENV)
    env["SL_MARK"] = mark
    proc = run_helper([REAL_POWERSHELL, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command",
                       CENSUS_SCRIPT], env=env)
    return [l.strip() for l in proc.stdout.decode("utf-8", "replace").splitlines() if l.strip()]


def kill_pid(pid):
    if IS_NT:
        run_helper(["taskkill", "/F", "/T", "/PID", str(pid)], timeout=30)
    else:
        try:
            os.kill(int(pid), 9)
        except OSError:
            pass


def memory_now():
    """(WorkingSetSize, PeakWorkingSetSize, PagefileUsage, PeakPagefileUsage) del proceso actual, o None fuera de Windows."""
    if not IS_NT:
        return None
    import ctypes
    from ctypes import wintypes

    class Counters(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD), ("PeakWorkingSetSize", ctypes.c_size_t),
                    ("WorkingSetSize", ctypes.c_size_t), ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPagedPoolUsage", ctypes.c_size_t), ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaNonPagedPoolUsage", ctypes.c_size_t), ("PagefileUsage", ctypes.c_size_t),
                    ("PeakPagefileUsage", ctypes.c_size_t)]

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    kernel.K32GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD]
    kernel.K32GetProcessMemoryInfo.restype = wintypes.BOOL
    info = Counters()
    info.cb = ctypes.sizeof(info)
    if not kernel.K32GetProcessMemoryInfo(kernel.GetCurrentProcess(), ctypes.byref(info), info.cb):
        return None
    return info.WorkingSetSize, info.PeakWorkingSetSize, info.PagefileUsage, info.PeakPagefileUsage


class MemorySampler(threading.Thread):
    """Muestrea cada 5 ms el conjunto de trabajo y la memoria confirmada del proceso mientras dura la peticion."""

    def __init__(self):
        threading.Thread.__init__(self, daemon=True)
        self.stop_flag = threading.Event()
        self.max_working = 0
        self.max_private = 0

    def run(self):
        while not self.stop_flag.is_set():
            now = memory_now()
            if now is not None:
                self.max_working = max(self.max_working, now[0])
                self.max_private = max(self.max_private, now[2])
            time.sleep(0.005)

    def finish(self):
        self.stop_flag.set()
        self.join(5)


def say(text):
    sys.__stderr__.write(text + "\n")
    sys.__stderr__.flush()


# ---------------------------------------------------------------- base


class DynCase(tua.JobCase):
    CLIENT_TIMEOUT = 90  # hijos reales: ensanchado como en RealDryRunEndToEnd y RealReportEndToEnd

    def setUp(self):
        self.tmp_before = synclayer_tmp_dirs()
        self.repo_before = tua.repo_snapshot()
        self.addCleanup(self.check_clean)   # registrada primero: corre la ultima
        super().setUp()
        self.base = tempfile.mkdtemp(prefix="synclayer-dyn-")
        self.mark = os.path.basename(self.base)
        self.addCleanup(shutil.rmtree, self.base, True)
        self.addCleanup(self.reap)          # corre antes de borrar la carpeta y despues de parar el servidor
        self.pids = []

    def reap(self):
        for pid in self.pids:
            kill_pid(pid)
        for line in census(self.mark) or []:
            kill_pid(line.split("|")[0])

    def check_clean(self):
        left = census(self.mark)
        if left:
            for line in left:
                kill_pid(line.split("|")[0])
        self.assertEqual(left or [], [], "procesos huerfanos tras la prueba")
        self.assertEqual(synclayer_tmp_dirs() - self.tmp_before, set(), "carpetas %TEMP%\\synclayer-* sin limpiar")
        self.assertEqual(tua.repo_snapshot(), self.repo_before, "el repositorio (cwd de los hijos) cambio")

    # -- servidor y scripts
    def write_script(self, name, text):
        path = os.path.join(self.base, name)
        with open(path, "w", encoding="ascii", newline="\n") as f:
            f.write(text)
        return path

    def set_mode(self, **mode):
        with open(os.path.join(self.base, "mode.json"), "w", encoding="ascii") as f:
            json.dump(mode, f)

    def start_real(self, script=None, powershell=None):
        """Servidor real (runner None: run_job de verdad). El script del reporte es `script` (un .py temporal)."""
        self.claude = os.path.join(self.base, "claude home")
        self.project = os.path.join(self.base, "mi proyecto")
        os.makedirs(self.claude)
        os.makedirs(self.project)
        reason = None if powershell else us.MSG_NO_POWERSHELL
        panels = us._panels(self.claude, self.project, powershell, reason)
        self.start_api(runner=None, panels=panels, claude_dir=self.claude, project_dir=self.project,
                       powershell=powershell)
        self.assertIsNone(self.server.runner)
        self.assertEqual(self.server.server_address[0], "127.0.0.1")
        if script is not None:
            self.server.scripts["report"] = script
        self.threads_base = threading.active_count()

    def post_raw(self, path, body):
        status, _, data = self.post(path, body)
        return status, data

    def report_raw(self, **extra):
        body = {"kind": "global", "lang": "es"}
        body.update(extra)
        status, data = self.post_raw("/api/report", body)
        data.decode("ascii")  # ASCII siempre
        return status, json.loads(data.decode("ascii")), data

    def wait_for(self, cond, seconds=30.0):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if cond():
                return True
            time.sleep(0.02)
        return cond()

    def count_files(self, *parts):
        folder = os.path.join(self.base, *parts)
        return len(os.listdir(folder)) if os.path.isdir(folder) else 0


# ---------------------------------------------------------------- 1. entorno del hijo


class ChildEnvironment(DynCase):
    HOSTILE_NAMES = ("ANTHROPIC_API_KEY", "PYTHONPATH", "PYTHONHOME", "COMSPEC", "BROWSER", "SYNCLAYER_UI_TOKEN")

    def hostile_env(self):
        hostile_dir = os.path.join(self.base, "hostile-bin")
        os.makedirs(hostile_dir, exist_ok=True)
        env = {"ANTHROPIC_API_KEY": "dummy-key-Zq9", "PYTHONPATH": hostile_dir, "PYTHONHOME": hostile_dir,
               "PSModulePath": hostile_dir, "PATH": hostile_dir + os.pathsep + "C:\\hostile-path-q7",
               "PATHEXT": ".COM;.EXE;.BAT;.CMD;.HOSTILEEXT", "COMSPEC": os.path.join(hostile_dir, "cmd.exe"),
               "PSExecutionPolicyPreference": "Restricted", "BROWSER": os.path.join(hostile_dir, "browser.exe"),
               "SYNCLAYER_UI_TOKEN": self.server.token, "LANG": "es_ES.UTF-8", "LC_ALL": "C", "TMPDIR": self.base}
        return hostile_dir, env

    def expected(self, parent):
        """(nombres esperados en mayusculas, valores esperados) segun JOB_ENV_NAMES y lo que el padre tenia."""
        names, values = set(), {}
        for name in us.JOB_ENV_NAMES:
            value = parent.get(name.upper())
            if type(value) is str and value != "":
                names.add(name.upper())
                values[name.upper()] = value
        return names, values

    def assert_clean_child(self, got, parent_snapshot, hostile_dir, own):
        names, values = self.expected(parent_snapshot)
        root = parent_snapshot["SYSTEMROOT"]
        want_path = root + "\\System32;" + root
        got_upper = dict((k.upper(), v) for k, v in got.items())
        self.assertEqual(set(got_upper), names | {"PATH"} | set(own), sorted(got_upper))
        self.assertEqual(got_upper["PATH"], want_path)
        for name, value in values.items():
            if own and name == "PATHEXT":
                # Windows PowerShell 5.1 anade ".CPL" al final de PATHEXT al arrancar (observado)
                self.assertIn(got_upper[name], (value, value + ";.CPL"), name)
            else:
                self.assertEqual(got_upper[name], value, name)
        blob = json.dumps(got_upper)
        for secret in ("dummy-key-Zq9", hostile_dir, "hostile-path-q7", self.server.token):
            self.assertNotIn(secret, blob.replace("\\\\", "\\"))
        for name in self.HOSTILE_NAMES:
            self.assertNotIn(name, got_upper)

    def test_the_python_child_only_gets_the_closed_list_and_the_built_path(self):
        script = self.write_script("env_child.py", ENV_PY)
        self.start_real(script)
        hostile_dir, patch = self.hostile_env()
        with mock.patch.dict(os.environ, patch):
            parent = dict((k.upper(), v) for k, v in os.environ.items())
            status, obj, data = self.report_raw()
        self.assertEqual((status, obj["ok"], obj["code"]), (200, True, 0), obj)
        report = json.loads(obj["stdout"])
        self.assert_clean_child(report["env"], parent, hostile_dir, PY_OWN_NAMES)
        # el token y la clave no estan ni en el entorno ni en el argv ni en lo que el hijo imprimio
        for secret in (self.server.token, "dummy-key-Zq9"):
            self.assertNotIn(secret, obj["stdout"] + obj["stderr"])
            self.assertFalse([a for a in report["argv"] if secret in a])
        argv = report["argv"]
        self.assertEqual(argv[0], script)
        self.assertEqual(os.path.normcase(report["cwd"]), os.path.normcase(us.REPO_ROOT))
        # PATHEXT esta en la lista cerrada: llega tal cual (contrato de JOB_ENV_NAMES), no hostil por otro camino
        self.assertEqual(dict((k.upper(), v) for k, v in report["env"].items())["PATHEXT"], patch["PATHEXT"])
        say("ENV python: nombres que llegaron = %s" % sorted(k.upper() for k in report["env"]))

    @unittest.skipUnless(REAL_POWERSHELL, "no hay Windows PowerShell en su ruta fija")
    def test_the_powershell_child_only_gets_the_closed_list_and_the_built_path(self):
        script = self.write_script("env_child.ps1", ENV_PS1)
        self.start_real(None, REAL_POWERSHELL)
        self.server.scripts["install"] = script
        hostile_dir, patch = self.hostile_env()
        with mock.patch.dict(os.environ, patch):
            parent = dict((k.upper(), v) for k, v in os.environ.items())
            status, data = self.post_raw("/api/dryrun", {})
        obj = json.loads(data.decode("ascii"))
        self.assertEqual((status, obj["ok"], obj["code"]), (200, True, 0), obj)
        lines = obj["stdout"].splitlines()
        got = {}
        for line in lines:
            if line.startswith("ENV:"):
                name, _, value = line[4:].partition("=")
                got[name] = value
        self.assertIn("MODE=FullLanguage", lines)
        self.assertIn("TARGET=" + self.target, lines)
        self.assertIn("DRY=True", lines)
        # el unico entorno que PowerShell pone solo; el valor hostil de la politica no llega: PowerShell fija el suyo
        got_upper = dict((k.upper(), v) for k, v in got.items())
        self.assertEqual(got_upper.get("PSEXECUTIONPOLICYPREFERENCE"), "Bypass")
        self.assertNotEqual(got_upper.get("PSMODULEPATH"), hostile_dir)
        self.assertNotIn(hostile_dir, got_upper.get("PSMODULEPATH", ""))
        self.assert_clean_child(got, parent, hostile_dir, PS_OWN_NAMES)
        for secret in (self.server.token, "dummy-key-Zq9"):
            self.assertNotIn(secret, obj["stdout"] + obj["stderr"])
        say("ENV powershell: nombres que llegaron = %s" % sorted(k.upper() for k in got))
        self.assertEqual(os.listdir(self.target), [])


# ---------------------------------------------------------------- 2. herencia del socket


class SocketInheritance(DynCase):
    def test_the_child_cannot_reach_the_listening_socket_of_the_server(self):
        script = self.write_script("socket_child.py", SOCKET_PY)
        self.start_real(script)
        self.set_mode(port=self.port)
        status, obj, _ = self.report_raw()
        self.assertEqual((status, obj["ok"], obj["code"]), (200, True, 0), obj)
        result = json.loads(obj["stdout"])
        # control positivo: la sonda SI ve un socket (el que abre el propio hijo)
        self.assertGreaterEqual(len(result["control"]), 1, result)
        self.assertEqual(result["hits"], [], result)
        say("SOCKET: sondeados con exito %d, errores %d, control %s, hits del puerto del servidor %s" % (
            result["probed"], result["errors"], result["control"], result["hits"]))


# ---------------------------------------------------------------- 3. salida grande


class BigOutput(DynCase):
    def setUp(self):
        super().setUp()
        self.start_real(self.write_script("big_child.py", BIG_PY))
        self.cap = self.server.text_cap

    def run_mode(self, **mode):
        self.set_mode(**mode)
        return self.report_raw()

    def assert_ascii_json(self, data):
        text = data.decode("ascii")
        json.loads(text)
        self.assertLessEqual(len(data), 13 * self.cap + 4096, "respuesta desmedida: %d bytes" % len(data))

    def test_sizes_around_the_text_cap_and_the_stream_cap(self):
        self.assertEqual(self.cap, 512 * 1024)
        # cap +- 1 caracter por stdout
        for count, cut in ((self.cap - 1, False), (self.cap, False), (self.cap + 1, True)):
            with self.subTest(count=count):
                status, obj, data = self.run_mode(count=count)
                self.assertEqual((status, obj["ok"], obj["code"], obj["cut"]), (200, True, 0, cut))
                self.assertEqual(len(obj["stdout"]), min(count, self.cap))
                self.assertEqual(obj["stdout"], "a" * min(count, self.cap))
                self.assert_ascii_json(data)
        # el mismo tope por stderr
        status, obj, data = self.run_mode(count=self.cap + 1, stream="err")
        self.assertEqual((status, obj["cut"], len(obj["stderr"]), obj["stdout"]), (200, True, self.cap, ""))
        self.assert_ascii_json(data)
        # 1 MiB
        status, obj, data = self.run_mode(count=MIB)
        self.assertEqual((status, obj["ok"], obj["cut"], len(obj["stdout"])), (200, True, True, self.cap))
        self.assert_ascii_json(data)
        self.assertFalse(self.server.job_lock.locked())

    def test_astral_characters_and_invalid_utf8_always_give_valid_ascii_json(self):
        emoji = "\U0001F600"
        # 300000 caracteres astrales (1,2 MB de UTF-8): bajo el tope de texto; el JSON los escapa como pares sustitutos
        status, obj, data = self.run_mode(count=300000, unit=emoji)
        self.assertEqual((status, obj["ok"], obj["cut"], obj["stdout"] == emoji * 300000), (200, True, False, True))
        self.assert_ascii_json(data)
        # 600000: por encima del tope; el recorte cae en un limite de caracter (nunca parte un par)
        status, obj, data = self.run_mode(count=600000, unit=emoji)
        self.assertEqual((status, obj["cut"], len(obj["stdout"])), (200, True, self.cap))
        self.assertEqual(obj["stdout"], emoji * self.cap)
        self.assert_ascii_json(data)
        # bytes invalidos: se sustituyen, nunca excepcion
        import base64
        raw = (b"ok\xff\xfe\x80\xc3\x28\xed\xa0\x80\xf0\x9f\x98" + b"\x00\x1f\x7f\xe2\x80\xa8\xf0\x9f\x98\x80end"
               + bytes(range(128, 256)))
        status, obj, data = self.run_mode(raw=base64.b64encode(raw).decode("ascii"))
        self.assertEqual((status, obj["ok"], obj["cut"]), (200, True, False))
        self.assertEqual(obj["stdout"], raw.decode("utf-8", "replace"))
        self.assert_ascii_json(data)
        # solo bytes invalidos por stderr
        status, obj, data = self.run_mode(raw=base64.b64encode(b"\xff" * 1000).decode("ascii"), stream="err")
        self.assertEqual((status, obj["stderr"]), (200, "\ufffd" * 1000))
        self.assert_ascii_json(data)
        # sin salida
        status, obj, data = self.run_mode(count=0)
        self.assertEqual((status, obj["stdout"], obj["stderr"], obj["cut"]), (200, "", "", False))

    def test_16_mib_exact_is_200_and_one_byte_more_is_502_and_the_memory_peak_stays_low(self):
        limit = uj.MAX_STREAM_BYTES
        self.assertEqual(limit, 16 * MIB)
        self.assertEqual(us.MAX_STREAM_BYTES, limit)
        before = memory_now()
        sampler = MemorySampler()
        sampler.start()
        try:
            status, obj, data = self.run_mode(count=limit)
            exact = (status, obj.get("ok"), obj.get("cut"), len(obj.get("stdout", "")), len(data))
            status2, obj2, data2 = self.run_mode(count=limit + 1)
        finally:
            sampler.finish()
        after = memory_now()
        self.assertEqual(exact[:4], (200, True, True, self.cap))
        self.assertLessEqual(exact[4], 13 * self.cap + 4096)
        self.assertEqual((status2, obj2), (502, {"ok": False, "error": "output_truncated"}))
        self.assertFalse(self.server.job_lock.locked())
        if before is not None:
            say("MEMORIA: antes WS=%.1f MiB priv=%.1f MiB; muestreo max WS=%.1f MiB priv=%.1f MiB; "
                "despues peakWS=%.1f MiB peakpriv=%.1f MiB; respuesta de 16 MiB = %d bytes" % (
                    before[0] / MIB, before[2] / MIB, sampler.max_working / MIB, sampler.max_private / MIB,
                    after[1] / MIB, after[3] / MIB, exact[4]))
            self.assertLess(sampler.max_working, MEMORY_LIMIT)
            self.assertLess(sampler.max_private, MEMORY_LIMIT)
            self.assertLess(after[1], MEMORY_LIMIT)


# ---------------------------------------------------------------- 4. concurrencia


class Concurrency(DynCase):
    ROUNDS = 3
    CLIENTS = 30

    def one_round(self, number):
        for sub in ("runs", "live"):
            folder = os.path.join(self.base, sub)
            shutil.rmtree(folder, True)
            os.makedirs(folder)
        if os.path.exists(os.path.join(self.base, "release")):
            os.remove(os.path.join(self.base, "release"))
        barrier = threading.Barrier(self.CLIENTS)
        results, errors = [], []
        live_peak = [0]
        stop = threading.Event()

        def watch():
            live = os.path.join(self.base, "live")
            while not stop.is_set():
                try:
                    live_peak[0] = max(live_peak[0], len(os.listdir(live)))
                except OSError:
                    pass
                time.sleep(0.002)

        def client():
            try:
                barrier.wait(30)
                status, data = self.post_raw("/api/report", {"kind": "global", "lang": "es"})
                results.append((status, json.loads(data.decode("ascii"))))
            except BaseException as exc:
                errors.append(type(exc).__name__ + ":" + str(exc)[:80])

        watcher = threading.Thread(target=watch, daemon=True)
        watcher.start()
        threads = [threading.Thread(target=client) for _ in range(self.CLIENTS)]
        for t in threads:
            t.start()
        # el ganador sigue vivo hasta que todos los demas hayan recibido su respuesta; despues se le libera
        self.wait_for(lambda: len(results) + len(errors) >= self.CLIENTS - 1, 60)
        with open(os.path.join(self.base, "release"), "w") as f:
            f.write("x")
        for t in threads:
            t.join(120)
        stop.set()
        watcher.join(5)
        self.assertEqual(errors, [], "ronda %d" % number)
        statuses = sorted(s for s, _ in results)
        self.assertEqual(len(results), self.CLIENTS)
        oks = [o for s, o in results if s == 200]
        self.assertEqual(len(oks), 1, "ronda %d: %r" % (number, statuses))
        self.assertEqual(oks[0]["stdout"], "done")
        for status, obj in results:
            if status != 200:
                self.assertIn(status, (409, 503), statuses)
                self.assertEqual(obj, {"ok": False, "error": "busy"})
        # un solo hijo lanzado y nunca mas de uno vivo
        runs = os.listdir(os.path.join(self.base, "runs"))
        self.assertEqual(len(runs), 1, "ronda %d: hijos lanzados %r" % (number, runs))
        self.assertLessEqual(live_peak[0], 1)
        self.assertEqual(os.listdir(os.path.join(self.base, "live")), [])
        self.assertTrue(self.wait_for(lambda: threading.active_count() <= self.threads_base, 15),
                        "hilos: %d > base %d" % (threading.active_count(), self.threads_base))
        self.assertFalse(self.server.job_lock.locked())
        return statuses.count(409), statuses.count(503), live_peak[0]

    def test_thirty_simultaneous_reports_run_exactly_one_child(self):
        self.start_real(self.write_script("sleep_child.py", SLEEP_PY))
        self.set_mode(sleep="hasta release")
        for number in range(1, self.ROUNDS + 1):
            n409, n503, peak = self.one_round(number)
            say("CONCURRENCIA ronda %d: 1x200, %dx409, %dx503, hijos vivos a la vez (max) = %d, hilos %d (base %d)" % (
                number, n409, n503, peak, threading.active_count(), self.threads_base))


# ---------------------------------------------------------------- 5. candado abandonado


class AbandonedLock(DynCase):
    def setUp(self):
        super().setUp()
        for sub in ("starts",):
            os.makedirs(os.path.join(self.base, sub))
        self.chain = self.write_script("chain_child.py", CHAIN_PY)
        self.plain = self.write_script("plain_child.py", PLAIN_PY)

    def gc_pid(self):
        path = os.path.join(self.base, "gc.pid")
        self.assertTrue(self.wait_for(lambda: os.path.exists(path) and os.path.getsize(path) > 0, 20))
        with open(path) as f:
            pid = int(f.read())
        self.pids.append(pid)
        return pid

    def starts(self):
        return self.count_files("starts")

    def test_with_the_real_job_the_grandchild_dies_and_the_answer_is_job_timeout(self):
        # CONTROL (Job real, sin parches): el nieto hereda la salida y duerme 110 s; el plazo vence y TerminateJobObject
        # lo mata: run_job vuelve, la respuesta es 504 job_timeout y el candado queda libre.
        self.start_real(self.chain)
        self.server.job_limits = {"dryrun": (1.5, 40.0), "report": (1.5, 40.0)}
        t0 = time.monotonic()
        status, obj, _ = self.report_raw()
        elapsed = time.monotonic() - t0
        self.assertEqual((status, obj), (504, {"ok": False, "error": "job_timeout"}))
        gc = self.gc_pid()
        self.assertTrue(tuj.wait_dead(gc, 10), "el nieto sigue vivo: el Job no lo mato")
        self.assertFalse(self.server.job_lock.locked())
        self.assertIsNone(self.server.job_abandoned)
        self.assertEqual(self.starts(), 1)
        self.server.scripts["report"] = self.plain
        self.assertEqual(self.report_raw()[0], 200)
        say("CANDADO control (Job real): 504 job_timeout en %.1f s, nieto %d muerto, candado libre" % (elapsed, gc))

    def test_a_grandchild_outside_the_job_abandons_the_lock_until_the_thread_ends(self):
        self.start_real(self.chain, REAL_POWERSHELL)
        self.server.job_limits = {"dryrun": (1.0, 2.0), "report": (1.0, 2.0)}
        patcher = mock.patch.object(uj._WinJob, "assign", lambda job, proc: True)  # PARCHE: el hijo no entra al Job
        patcher.start()
        self.addCleanup(patcher.stop)
        t0 = time.monotonic()
        status, obj, _ = self.report_raw()
        t_hung = time.monotonic() - t0
        # (a) 504 job_hung antes de que run_job vuelva
        self.assertEqual((status, obj), (504, {"ok": False, "error": "job_hung"}))
        self.assertLess(t_hung, 10)
        gc = self.gc_pid()
        thread = self.server.job_abandoned
        self.assertIsNotNone(thread)
        self.assertTrue(thread.is_alive())
        self.assertTrue(self.server.job_lock.locked())
        self.assertTrue(tuj.pid_alive(gc), "el nieto debia seguir vivo (fuera del Job)")
        self.assertEqual(self.starts(), 1)
        # que el nieto ejecuta de verdad fuera del Job: el censo lo ve vivo (un solo proceso con la marca)
        listing = census(self.mark)
        if listing is not None:
            self.assertEqual(len(listing), 1, listing)
        # a partir de aqui, cualquier trabajo que corra lanzaria el script simple (que tambien deja un archivo de arranque)
        self.server.scripts["report"] = self.plain
        if REAL_POWERSHELL:
            self.server.scripts["install"] = self.plain  # nunca debe ejecutarse: powershell no lo entenderia como -File
        busy = 0
        t_end = None
        deadline = time.monotonic() + 14
        while time.monotonic() < deadline:
            if not thread.is_alive():
                break
            # (b) 409 job_hung_busy mientras el hilo vive; (c) ningun segundo hijo
            alive_before = thread.is_alive()
            status, obj, _ = self.report_raw()
            if alive_before and thread.is_alive():
                self.assertEqual((status, obj), (409, {"ok": False, "error": "job_hung_busy"}))
                busy += 1
                if REAL_POWERSHELL:
                    s2, d2 = self.post_raw("/api/dryrun", {})
                    self.assertEqual((s2, json.loads(d2.decode("ascii"))), (409, {"ok": False, "error": "job_hung_busy"}))
                self.assertEqual(self.starts(), 1, "se lanzo un segundo hijo con el hilo abandonado vivo")
                self.assertTrue(self.server.job_lock.locked())
            time.sleep(0.5)
        self.assertGreaterEqual(busy, 3, "pocas comprobaciones con el hilo vivo")
        still_alive = thread.is_alive()
        if still_alive:
            # run_job sigue bloqueado por el nieto (cierre de la tuberia): el candado no se recupera por tiempo
            self.assertEqual(self.starts(), 1)
            kill_pid(gc)
            self.assertTrue(tuj.wait_dead(gc, 15))
        thread.join(60)
        self.assertFalse(thread.is_alive(), "el hilo abandonado no termino")
        t_end = time.monotonic() - t0
        # (d) con el hilo terminado el siguiente trabajo corre (y el candado se recupera)
        patcher.stop()
        status, obj, _ = self.report_raw()
        self.assertEqual((status, obj["ok"], obj["stdout"]), (200, True, "plain done"), obj)
        self.assertEqual(self.starts(), 2)
        self.assertIsNone(self.server.job_abandoned)
        self.assertFalse(self.server.job_lock.locked())
        say("CANDADO abandonado (Job parcheado): 504 job_hung a los %.1f s, %d peticiones 409 job_hung_busy con el hilo vivo, "
            "hilo %s tras %.1f s (el nieto %s), arranques de hijo antes de que el hilo terminara = 1, despues = 2" % (
                t_hung, busy, "bloqueado hasta matar al nieto" if still_alive else "termino solo", t_end,
                "se mato a mano" if still_alive else "seguia vivo al terminar el hilo"))


if __name__ == "__main__":
    unittest.main()
