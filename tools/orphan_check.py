#!/usr/bin/env python3
"""orphan_check: avisa de procesos de espera huerfanos (bucle until/while con sleep) y viejos.

Uso: python -I -B tools/orphan_check.py [--min-age MINUTOS] [--show-cmdline]

Se ejecuta desde el clon (no se instala; no tiene la integridad del manifiesto, por eso se
invoca con `-I`) y esta pensado para un hook SessionStart de Claude Code. Imprime por stdout
un aviso por proceso con PID, edad y nombre del ejecutable: NO imprime la linea de comandos
(puede traer secretos). Con --show-cmdline la imprime, truncada a 80 caracteres y sin
caracteres de control, por stderr. NUNCA mata ni toca ningun proceso y sale SIEMPRE con 0
(un hook SessionStart no debe fallar): ante cualquier error o argumento invalido no imprime
nada y devuelve 0.

Es una heuristica de texto: un bucle de espera dentro de un script aparte, o con otra
forma (`read -t`, `inotifywait`), no se ve. Un proceso legitimo con `while` y `sleep`
en su linea de comandos y mas de --min-age minutos tambien se avisa (falso positivo).

Listador de procesos (inyectable en las pruebas): en Windows, Windows PowerShell con
Get-CimInstance Win32_Process, por su ruta fija bajo System32 (SystemRoot validado como en
tools/ui_server.py; si no es valido o el archivo falta, no lista nada). Limite: en Windows
no se filtra por dueno, se miran los procesos de todos los usuarios (por eso solo se
muestran PID, edad y ejecutable). En POSIX, `/bin/ps` o `/usr/bin/ps` (nunca por PATH) con
`-u <uid propio>`; esa rama NO esta verificada en este equipo. Solo biblioteca estandar.
"""
import argparse
import json
import ntpath
import os
import re
import subprocess
import sys

DEFAULT_MIN_AGE = 60.0  # minutos
CMD_SHOW = 80
LIST_TIMEOUT = 30

# Copia de _SYSTEM_ROOT de tools/ui_server.py: forma X:\..., sin .., :, /, %, UNC ni \\?\.
_SYSTEM_ROOT = re.compile(
    r'[A-Za-z]:\\(?:(?!\.\.(?:\\|\Z))[^\\\x00-\x1f\x7f*?<>|":/%]+(?:\\|\Z))*\Z')
_LOOP = re.compile(r"\b(?:until|while)\b", re.I)
_SLEEP = re.compile(r"\b(?:sleep|start-sleep)\b", re.I)
_CTRL = re.compile(r"[\x00-\x1f\x7f]+")

_PS_SCRIPT = (
    "$n = Get-Date; "
    "$r = @(Get-CimInstance Win32_Process | ForEach-Object { "
    "$age = $null; if ($_.CreationDate) { $age = [int](($n - $_.CreationDate).TotalSeconds) }; "
    "[pscustomobject]@{ ProcessId = $_.ProcessId; AgeSeconds = $age; "
    "CommandLine = $_.CommandLine; Name = $_.Name } }); "
    "ConvertTo-Json -Compress -InputObject $r"
)


def parse_etime(text):
    """`[[dd-]hh:]mm:ss` de ps -> segundos, o None si no tiene esa forma."""
    m = re.fullmatch(r"(?:(\d+)-)?(?:(\d+):)?(\d+):(\d+)", text.strip())
    if not m:
        return None
    d, h, mi, s = (int(x) if x else 0 for x in m.groups())
    return d * 86400 + h * 3600 + mi * 60 + s


def powershell_path(environ=None, isfile=None):
    """Ruta fija de Windows PowerShell bajo System32, o None si SystemRoot no es valido o falta."""
    environ = os.environ if environ is None else environ
    isfile = os.path.isfile if isfile is None else isfile
    root = environ.get("SystemRoot")
    if not isinstance(root, str) or not _SYSTEM_ROOT.match(root):
        return None
    exe = ntpath.join(root, "System32", "WindowsPowerShell", "v1.0", "powershell.exe")
    return exe if isfile(exe) else None


def ps_path(isfile=None):
    """`/bin/ps` o, si falta, `/usr/bin/ps`; None si no hay ninguno. Nunca por PATH."""
    isfile = os.path.isfile if isfile is None else isfile
    for cand in ("/bin/ps", "/usr/bin/ps"):
        if isfile(cand):
            return cand
    return None


def list_processes_windows():
    """Lista [{pid, age_seconds, cmdline, name}] con Get-CimInstance; [] si algo falla."""
    exe = powershell_path()
    if exe is None:
        return []
    try:
        r = subprocess.run([exe, "-NoProfile", "-NonInteractive", "-Command", _PS_SCRIPT],
                           capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=LIST_TIMEOUT, stdin=subprocess.DEVNULL)
        if r.returncode != 0:
            return []
        data = json.loads(r.stdout)
    except Exception:
        return []
    if isinstance(data, dict):
        data = [data]
    out = []
    for item in data if isinstance(data, list) else []:
        try:
            out.append({"pid": int(item["ProcessId"]),
                        "age_seconds": float(item["AgeSeconds"]),
                        "cmdline": str(item["CommandLine"]),
                        "name": str(item.get("Name") or "")})
        except Exception:
            continue
    return out


def list_processes_posix():
    """Lista [{pid, age_seconds, cmdline}] con `ps -u <uid>`; [] si algo falla. Sin verificar."""
    exe = ps_path()
    if exe is None or not hasattr(os, "getuid"):
        return []
    try:
        r = subprocess.run([exe, "-u", str(os.getuid()), "-o", "pid=,etime=,args="],
                           capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=LIST_TIMEOUT, stdin=subprocess.DEVNULL)
        if r.returncode != 0:
            return []
        text = r.stdout
    except Exception:
        return []
    out = []
    for line in text.splitlines():
        parts = line.split(None, 2)
        if len(parts) < 3 or not parts[0].isdigit():
            continue
        secs = parse_etime(parts[1])
        if secs is None:
            continue
        out.append({"pid": int(parts[0]), "age_seconds": float(secs), "cmdline": parts[2]})
    return out


def list_processes():
    return list_processes_windows() if os.name == "nt" else list_processes_posix()


def is_wait_loop(cmdline):
    return bool(_LOOP.search(cmdline) and _SLEEP.search(cmdline))


def format_age(seconds):
    minutes = int(seconds // 60)
    if minutes >= 60:
        return "%d h %d min" % (minutes // 60, minutes % 60)
    return "%d min" % minutes


def exe_name(rec_name, cmdline):
    """Nombre del ejecutable: el campo `name` o la primera palabra de la linea, sin ruta, solo ASCII."""
    name = rec_name if isinstance(rec_name, str) and rec_name.strip() else None
    if name is None:
        first = cmdline.lstrip()
        if first[:1] in ("'", '"'):
            first = first[1:].split(first[0], 1)[0]
        else:
            first = first.split(None, 1)[0] if first else ""
        name = first
    name = _CTRL.sub(" ", name.replace("\\", "/").rsplit("/", 1)[-1]).strip()[:40]
    return name.encode("ascii", "backslashreplace").decode("ascii") or "?"


def find_orphans(procs, min_age_minutes, own_pid=None):
    """Devuelve [(pid, age_seconds, cmdline_plano, ejecutable)] de los procesos que parecen huerfanos."""
    found = []
    if not isinstance(procs, (list, tuple)):
        return found
    for p in procs:
        try:
            pid = p["pid"]
            age = p["age_seconds"]
            cmd = p["cmdline"]
            if not (isinstance(pid, int) and isinstance(age, (int, float))
                    and isinstance(cmd, str)):
                continue
            name = p.get("name")
        except Exception:
            continue
        if pid == own_pid or age < min_age_minutes * 60.0 or not is_wait_loop(cmd):
            continue
        found.append((pid, age, _CTRL.sub(" ", cmd), exe_name(name, cmd)))
    return found


class _Quiet(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError("argumentos invalidos")


def _min_age(text):
    v = float(text)
    if not v >= 0 or v == float("inf"):
        raise ValueError("min-age")
    return v


def _run(argv, lister, out, err=None):
    parser = _Quiet(prog="orphan_check", allow_abbrev=False, add_help=True)
    parser.add_argument("--min-age", type=_min_age, default=DEFAULT_MIN_AGE)
    parser.add_argument("--show-cmdline", action="store_true")
    args = parser.parse_args(argv)
    procs = (lister or list_processes)()
    for pid, age, cmd, name in find_orphans(procs, args.min_age, os.getpid()):
        out.write("AVISO: posible proceso de espera huerfano. PID %d, edad %s, ejecutable %s. "
                  "No se mato nada; revisalo y detenlo a mano si sobra.\n"
                  % (pid, format_age(age), name))
        if args.show_cmdline:
            line = "  cmdline: " + cmd[:CMD_SHOW]
            (err or sys.stderr).write(
                line.encode("ascii", "backslashreplace").decode("ascii") + "\n")


def main(argv=None, lister=None, out=None, err=None):
    """Siempre devuelve 0."""
    try:
        _run(sys.argv[1:] if argv is None else argv, lister, out or sys.stdout, err)
    except BaseException:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
