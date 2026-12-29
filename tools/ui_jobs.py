"""Procesos de la UI local de SyncLayer (Fase 7, T3): listas de argumentos y ejecucion acotada.

Dos constructores puros arman la lista de argumentos de los dos procesos que la UI lanza: el ensayo de
install.ps1 (siempre con -DryRun, un elemento fijo: no hay parametro para quitarlo y -Force y -BackupDir no existen
aqui) y el reporte de uso (siempre con --stdout, nunca --show-paths). Lo unico que llega a una lista es: kind y lang
(listas cerradas, comparacion exacta), since y until (AAAA-MM-DD validado con regex y date.fromisoformat), all (bool
exacto) y rutas absolutas que no empiezan por "-". Un valor invalido lanza ValueError con un mensaje fijo de lista
cerrada: nunca lleva el valor ni rutas.

run_job lanza la lista con subprocess.Popen (shell=False, stdin=DEVNULL, sin cadenas de comando), lee cada flujo con
un tope de bytes (lectura acotada por fragmentos) y un plazo total. Al vencer el plazo, pasarse del tope o terminar
mata el proceso y todos sus descendientes: en Windows con un Job Object (KILL_ON_JOB_CLOSE; si no se puede crear o
asignar, falla cerrado: mata el proceso y lanza JobError, sin respaldo con taskkill); en POSIX con killpg sobre la
sesion nueva (rama POSIX sin verificar en este equipo). El primer elemento de la lista debe ser un ejecutable por
ruta absoluta (en Windows, un .exe). Solo biblioteca estandar. El codigo es ASCII.
"""

import collections
import datetime
import os
import re
import subprocess
import sys
import threading
import time

KINDS = ("project", "global")
LANGS = ("es", "en")
DRYRUN_TIMEOUT = 120
REPORT_TIMEOUT = 900
MAX_STREAM_BYTES = 16 * 1024 * 1024
MAX_TIMEOUT = 7 * 24 * 3600

_DATE_RE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}\Z")
_CHUNK = 65536
_POLL = 0.02
_JOIN_GRACE = 5.0

# Motivos de lista cerrada y su mensaje fijo (sin rutas ni valores).
ARG_MESSAGES = {
    "path": "ruta invalida: debe ser una ruta absoluta que no empiece por -",
    "kind": "tipo de reporte invalido",
    "lang": "idioma invalido",
    "date": "fecha invalida",
    "all": "valor invalido para all",
    "window": "ventana invalida: --all excluye las fechas",
    "project_dir": "carpeta de proyecto invalida para este tipo de reporte",
}
JOB_MESSAGES = {
    "argv": "lista de argumentos invalida",
    "timeout": "plazo invalido",
    "max_bytes": "tope de salida invalido",
    "cwd": "carpeta de trabajo invalida",
    "env": "entorno invalido",
    "spawn": "no se pudo lanzar el proceso",
    "job": "no se pudo contener el proceso",
}


class JobArgError(ValueError):
    """Argumento invalido de un constructor: mensaje fijo, sin valor."""

    def __init__(self, reason):
        self.reason = reason
        ValueError.__init__(self, ARG_MESSAGES[reason])


class JobError(ValueError):
    """Fallo de run_job (argumentos o lanzamiento): mensaje fijo, sin valor."""

    def __init__(self, reason):
        self.reason = reason
        ValueError.__init__(self, JOB_MESSAGES[reason])


JobResult = collections.namedtuple("JobResult", ("code", "stdout", "stderr", "timed_out", "truncated"))


def _check_path(value):
    ok = (type(value) is str and value != "" and all(ord(c) >= 32 for c in value)
          and not value.startswith("-") and os.path.isabs(value))
    if ok and os.name == "nt":
        ok = os.path.splitdrive(value)[0] != ""
    if not ok:
        raise JobArgError("path")
    return value


def _check_date(value):
    ok = type(value) is str and _DATE_RE.match(value) is not None
    if ok:
        try:
            datetime.date.fromisoformat(value)
        except ValueError:
            ok = False
    if not ok:
        raise JobArgError("date")
    return value


def build_dryrun_argv(powershell, script, target):
    """Lista del ensayo de install.ps1. -DryRun es fijo y ultimo."""
    return [_check_path(powershell), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
            "-File", _check_path(script), "-Target", _check_path(target), "-DryRun"]


def build_report_argv(python, script, kind, claude_dir, project_dir, lang, since, until, all_time):
    """Lista del reporte de uso (project o global) con --stdout."""
    python = _check_path(python)
    script = _check_path(script)
    if type(kind) is not str or kind not in KINDS:
        raise JobArgError("kind")
    claude_dir = _check_path(claude_dir)
    if kind == "project":
        project_dir = _check_path(project_dir) if project_dir is not None else None
        if project_dir is None:
            raise JobArgError("project_dir")
    elif project_dir is not None:
        raise JobArgError("project_dir")
    if type(lang) is not str or lang not in LANGS:
        raise JobArgError("lang")
    if all_time is not True and all_time is not False:
        raise JobArgError("all")
    if since is not None:
        _check_date(since)
    if until is not None:
        _check_date(until)
    if all_time and (since is not None or until is not None):
        raise JobArgError("window")
    # -I: modo aislado (ni PYTHONPATH ni sitio de usuario ni la carpeta del script en sys.path); -B: sin bytecode.
    argv = [python, "-I", "-B", script, kind, "--claude-dir", claude_dir]
    if kind == "project":
        argv += ["--project-dir", project_dir]
    argv += ["--stdout", "--lang", lang]
    if since is not None:
        argv += ["--since", since]
    if until is not None:
        argv += ["--until", until]
    if all_time:
        argv.append("--all")
    return argv


def _check_run_args(argv, timeout, max_bytes, env, cwd):
    if (type(argv) is not list or not argv
            or any(type(a) is not str or a == "" or "\x00" in a for a in argv)):
        raise JobError("argv")
    exe = argv[0]
    if not os.path.isabs(exe) or (os.name == "nt" and (os.path.splitdrive(exe)[0] == ""
                                                       or not exe.lower().endswith(".exe"))):
        raise JobError("argv")
    if type(timeout) not in (int, float) or not 0 < timeout <= MAX_TIMEOUT:
        raise JobError("timeout")
    if type(max_bytes) is not int or max_bytes <= 0:
        raise JobError("max_bytes")
    if cwd is not None and (type(cwd) is not str or not os.path.isabs(cwd) or not os.path.isdir(cwd)):
        raise JobError("cwd")
    if env is not None and (type(env) is not dict
                            or any(type(k) is not str or type(v) is not str for k, v in env.items())):
        raise JobError("env")


def _kill_tree(proc, job=None):
    """Mata el proceso y sus descendientes (Job Object en Windows, killpg en POSIX). Los errores se ignoran: el
    proceso puede haber terminado ya."""
    if job is not None and job.handle is not None:
        job.terminate()
    elif os.name != "nt":
        try:
            import signal
            os.killpg(proc.pid, signal.SIGKILL)
        except (OSError, ImportError, AttributeError):
            pass
    try:
        proc.kill()
    except OSError:
        pass


class _WinJob(object):
    """Job Object de Windows con KILL_ON_JOB_CLOSE: terminarlo o cerrarlo mata al proceso y a todos sus
    descendientes, aunque el proceso raiz ya haya salido. Si no se puede crear, `handle` queda en None y assign
    devuelve False: run_job falla cerrado (no hay otro mecanismo)."""

    def __init__(self):
        self.handle = None
        self.ctypes = None
        try:
            import ctypes
            from ctypes import wintypes
            self.ctypes = ctypes
            kernel = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel.CreateJobObjectW.restype = wintypes.HANDLE
            kernel.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
            kernel.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p,
                                                       wintypes.DWORD]
            kernel.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
            kernel.TerminateJobObject.argtypes = [wintypes.HANDLE, wintypes.UINT]
            kernel.CloseHandle.argtypes = [wintypes.HANDLE]
            self.kernel = kernel

            class Basic(ctypes.Structure):
                _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                            ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                            ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                            ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD),
                            ("SchedulingClass", wintypes.DWORD)]

            class IoCounters(ctypes.Structure):
                _fields_ = [(n, ctypes.c_uint64) for n in ("a", "b", "c", "d", "e", "f")]

            class Extended(ctypes.Structure):
                _fields_ = [("Basic", Basic), ("Io", IoCounters), ("ProcessMemoryLimit", ctypes.c_size_t),
                            ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t),
                            ("PeakJobMemoryUsed", ctypes.c_size_t)]

            handle = kernel.CreateJobObjectW(None, None)
            if handle:
                info = Extended()
                info.Basic.LimitFlags = 0x2000   # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
                if kernel.SetInformationJobObject(handle, 9, ctypes.byref(info), ctypes.sizeof(info)):
                    self.handle = handle
                else:
                    kernel.CloseHandle(handle)
        except (ImportError, OSError, AttributeError, ValueError):
            self.handle = None

    def assign(self, proc):
        if self.handle is None:
            return False
        try:
            return bool(self.kernel.AssignProcessToJobObject(self.handle, int(proc._handle)))
        except (OSError, AttributeError, ValueError, TypeError):
            return False

    def terminate(self):
        if self.handle is not None:
            self.kernel.TerminateJobObject(self.handle, 1)

    def close(self):
        if self.handle is not None:
            self.kernel.CloseHandle(self.handle)
            self.handle = None


class _Reader(threading.Thread):
    """Lee un flujo por fragmentos hasta el EOF o hasta pasar el tope (guarda a lo mas `limit` bytes)."""

    def __init__(self, stream, limit, overflow):
        threading.Thread.__init__(self, daemon=True)
        self.stream = stream
        self.limit = limit
        self.overflow = overflow
        self.parts = []
        self.size = 0

    def run(self):
        try:
            while True:
                chunk = self.stream.read(_CHUNK)
                if not chunk:
                    return
                room = self.limit - self.size
                if len(chunk) > room:
                    if room > 0:
                        self.parts.append(chunk[:room])
                        self.size += room
                    self.overflow.set()
                    return
                self.parts.append(chunk)
                self.size += len(chunk)
        except (OSError, ValueError):
            return

    def text(self):
        return b"".join(self.parts).decode("utf-8", "replace")


# API publica minima para otros modulos que lanzan procesos con las mismas garantias (c40: sl_aztoken). Alias:
# el comportamiento es el de los nombres con guion bajo; una prueba fija estos nombres.
WinJob = _WinJob
Reader = _Reader
kill_tree = _kill_tree
POLL = _POLL
JOIN_GRACE = _JOIN_GRACE


def run_job(argv, timeout, max_bytes, env=None, cwd=None):
    """Lanza argv sin shell y devuelve JobResult. `timeout` en segundos (plazo total) y `max_bytes` por flujo."""
    _check_run_args(argv, timeout, max_bytes, env, cwd)
    flags = 0
    if os.name == "nt":
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    failed = False
    try:
        proc = subprocess.Popen(argv, shell=False, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, env=env, cwd=cwd, bufsize=0, creationflags=flags,
                                start_new_session=(os.name != "nt"))
    except (OSError, ValueError, subprocess.SubprocessError):
        failed = True
    if failed:
        raise JobError("spawn")
    job = None
    readers = []
    overflow = threading.Event()
    timed_out = False
    try:
        if os.name == "nt":
            job = _WinJob()
            if not job.assign(proc):
                raise JobError("job")
        readers = [_Reader(proc.stdout, max_bytes, overflow), _Reader(proc.stderr, max_bytes, overflow)]
        for reader in readers:
            reader.start()
        deadline = time.monotonic() + timeout
        while True:
            if overflow.is_set():
                break
            if time.monotonic() >= deadline:
                timed_out = True
                break
            if proc.poll() is not None and not any(r.is_alive() for r in readers):
                break
            time.sleep(_POLL)
    except BaseException:
        _kill_tree(proc, job)
        raise
    finally:
        # Siempre se mata el arbol (tambien tras una salida normal: no quedan descendientes).
        _kill_tree(proc, job)
        try:
            proc.wait(timeout=_JOIN_GRACE)
        except subprocess.TimeoutExpired:
            pass
        for reader in readers:
            if reader.ident is not None:
                reader.join(_JOIN_GRACE)
        for stream in (proc.stdout, proc.stderr):
            try:
                stream.close()
            except (OSError, ValueError):
                pass
        if job is not None:
            job.close()
    return JobResult(proc.returncode, readers[0].text(), readers[1].text(), timed_out, overflow.is_set())
