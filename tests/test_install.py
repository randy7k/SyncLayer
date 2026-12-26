"""Pruebas de install.ps1 (T3: validacion, plan y -DryRun; T4: respaldo, copia, verificacion y estado;
T5: cambios locales, -Force, estado ilegible y puntos de reanalisis).

Lanzan el script con subprocess (sin shell, con timeout) sobre powershell.exe y/o pwsh.
Nunca usan el destino por defecto: todas pasan -Target a una carpeta temporal.

Cobertura de interpretes (decision tomada para el plan, 3.6): pwsh 7 no esta instalado en el
equipo de desarrollo ni se va a instalar. El requisito "una ejecucion sin saltos" se cumple con
Windows PowerShell 5.1. La clase de pwsh queda opcional: se salta con motivo claro cuando no
esta, y la compatibilidad con pwsh 7 es NO VERIFICADA hasta que alguien la corra. En Windows la
falta de powershell.exe es un FALLO (ShellAvailability), no un salto silencioso.
"""

import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import aliases_ref as ar  # noqa: E402
import build_manifest as bm  # noqa: E402
import levels_ref as lr  # noqa: E402
import managed_ref as mr  # noqa: E402
import names as nm  # noqa: E402
import plans_ref as pr  # noqa: E402
import rename_ref as rr  # noqa: E402

SCRIPT = os.path.join(ROOT, "install.ps1")
POWERSHELL = shutil.which("powershell")
PWSH = shutil.which("pwsh")
NO_SHELL = "no hay powershell.exe ni pwsh en el PATH: pruebas de install.ps1 omitidas"
PWSH_SKIP = "pwsh no esta en el PATH: compatibilidad con pwsh 7 NO verificada en este equipo"
TIMEOUT = 120
ENV_FORCE = "CLAUDE_CODE_SUBAGENT_MODEL_FORCE"
ENV_EFFORT = "CLAUDE_CODE_EFFORT_LEVEL"
ENV_OVERRIDE_VARS = (ENV_FORCE, ENV_EFFORT)


def shell_version(exe):
    """Version del interprete, para dejar claro en la salida de la suite que shell corrio."""
    try:
        proc = subprocess.run(
            [exe, "-NoProfile", "-NonInteractive", "-Command", "$PSVersionTable.PSVersion.ToString()"],
            timeout=TIMEOUT, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        return proc.stdout.decode("utf-8", "replace").strip() or "version desconocida"
    except (OSError, subprocess.SubprocessError):
        return "version desconocida"


def personal_tokens():
    """Datos personales a vigilar: usuario del equipo calculado en ejecucion (nunca literal)."""
    names = {os.path.basename(os.path.expanduser("~")),
             os.environ.get("USERNAME"), os.environ.get("USER")}
    return [n.lower() for n in names if n and len(n) > 2] + ["c:\\users", "/users/", "/home/"]

SAMPLE = {
    "agents/alfa.md": b"agente alfa\nlinea 2\n",
    "agents/beta.md": b"agente beta\n",
    "rules/agentes.md": b"reglas\n",
    "hooks/agent_guard.py": b"print('guard')\n",
    "docs/agentes.md": b"guia\n",
}
# SAMPLE para los niveles 1 a 4 (Fase 8, T4): los dos textos exigen el catalogo (marcadores y una fila por cada uno de los seis roles).
# SAMPLE no cambia: F4T6_GOLDEN (nivel 5) se calculo con sus bytes.
SAMPLE_LEVELS = dict(SAMPLE)
SAMPLE_LEVELS["rules/agentes.md"] = SAMPLE["rules/agentes.md"] + lr.catalog_fixture("rules").encode("ascii")
SAMPLE_LEVELS["docs/agentes.md"] = SAMPLE["docs/agentes.md"] + lr.catalog_fixture("guide").encode("ascii")

LINE = re.compile(r"^(NUEVO|IGUAL|ACTUALIZAR|MODIFICADO|HUERFANO) +(\S.*)$")


def agent_md(name, model, before=(), after=()):
    """Agente de prueba con frontmatter minimo. `before` y `after` son lineas extra del frontmatter antes y
    despues de `model:` (model=None: sin esa linea). El cuerpo trae una linea `model:` en la columna 0."""
    lines = ["---", "name: " + name, "description: agente de prueba " + name, "tools: Read, Grep"] + list(before)
    if model is not None:
        lines.append("model: " + model)
    lines += list(after) + ["color: blue", "---", "Cuerpo de " + name + ".", "model: linea del cuerpo, no se toca", ""]
    return "\n".join(lines).encode("latin-1")


# Bloque hooks: del agente de pruebas (nm.QA), con un model: indentado dentro (no cuenta como la linea model: del
# frontmatter).
QA_HOOKS = ["hooks:", "  PreToolUse:", '    - matcher: "Write|Edit"', "      hooks:", "        - type: command",
            '          command: "python guard.py"', "          model: dentro-de-hooks"]

# Fixture de los niveles (Fase 3, T4): los seis agentes modificables, los tres agentes fijos y las tres
# rutas fijas, con el model: del repositorio (nivel 5).
LEVEL_SAMPLE = {
    f"agents/{nm.PLANNER}.md": agent_md(nm.PLANNER, "claude-fable-5-2"),
    f"agents/{nm.DEVELOPER}.md": agent_md(nm.DEVELOPER, "sonnet"),
    f"agents/{nm.QA}.md": agent_md(nm.QA, "sonnet", after=QA_HOOKS),
    f"agents/{nm.WRITER}.md": agent_md(nm.WRITER, "sonnet"),
    f"agents/{nm.RESEARCHER}.md": agent_md(nm.RESEARCHER, "sonnet"),
    f"agents/{nm.ANALYST}.md": agent_md(nm.ANALYST, "haiku"),
    f"agents/{nm.REVIEWER}.md": agent_md(nm.REVIEWER, "opus"),
    f"agents/{nm.SECURITY}.md": agent_md(nm.SECURITY, "opus"),
    f"agents/{nm.DEBUGGER}.md": agent_md(nm.DEBUGGER, "opus"),
    # Fase 8, T4: con el nivel 1 a 4 los dos textos exigen el catalogo con marcadores y una fila por cada uno de los seis roles.
    "rules/agentes.md": b"reglas\n" + lr.catalog_fixture("rules").encode("ascii"),
    "hooks/agent_guard.py": b"print('guard')\n",
    "docs/agentes.md": b"guia\n" + lr.catalog_fixture("guide").encode("ascii"),
}
# Rutas que ningun nivel toca: los tres agentes fijos y el hook (desde la Fase 8, T4 las reglas y la guia cambian con el nivel).
LEVEL_FIXED = [rel for rel in LEVEL_SAMPLE
               if not (rel.startswith("agents/") and rel.split("/")[1][:-3] in lr.read_ps_list("LevelAgents"))
               and rel not in lr.CATALOG_KINDS]


def alias_agent(role, description, body, after=()):
    """Agente de ALIAS_SAMPLE: frontmatter de una linea por clave (con `after` tras model:), cuerpo en UTF-8."""
    lines = (["---", "name: " + role, "description: " + description, "tools: Read, Grep", "model: sonnet"]
             + list(after) + ["color: blue", "---", body])
    return "\n".join(lines).encode("utf-8")


# Fixture de los alias (Fase 4, T5): cuatro de los nueve agentes (el de pruebas, con hooks:), las reglas y la guia (UTF-8, con
# "escribe", "describe", @agent-<desarrollador>, `<Desarrollador> (Sonnet):`, una tabla en mayusculas, roles entre las comillas angulares,
# tras la apertura de interrogacion y pegados a una letra acentuada, y un bloque cercado sin roles), el hook (que nombra
# roles y no se transforma) y un agente que no es de los nueve (tampoco se transforma). Los bytes altos son UTF-8 valido.
ALIAS_SAMPLE = {
    f"agents/{nm.PLANNER}.md": alias_agent(nm.PLANNER, f"Plans the work and hands it to {nm.DEVELOPER.upper()}.",
                                   f"Eres {nm.PLANNER.upper()}. Pide a {nm.DEVELOPER} que implemente y a {nm.QA.upper()} que pruebe.\n"),
    f"agents/{nm.DEVELOPER}.md": alias_agent(
        nm.DEVELOPER, f"Implements one unit of the {nm.PLANNER.upper()} plan.",
        f"Eres {nm.DEVELOPER.upper()}. Usa `{nm.DEVELOPER}`, {nm.DEVELOPER.capitalize()} (Sonnet): tarea, @agent-{nm.DEVELOPER}, agents/{nm.DEVELOPER}.md y ~/.claude/agents/{nm.DEVELOPER}.md.\n"
        f"«{nm.DEVELOPER.upper()}» y ¿{nm.DEVELOPER}? y {nm.DEVELOPER.capitalize()}é.\n"),
    f"agents/{nm.WRITER}.md": alias_agent(
        nm.WRITER, "Writes the docs.",
        f"Eres {nm.WRITER.upper()}. Quien escribe, describe, reescribe o sobrescribe; escriben. Describe. {nm.WRITER}.\n"),
    f"agents/{nm.QA}.md": alias_agent(
        nm.QA, "Runs the tests.",
        f"Eres {nm.QA.upper()}. «{nm.QA.upper()} sólo escribe tests». {nm.QA.capitalize()}é y ñ{nm.DEVELOPER} no cambian.\n",
        after=QA_HOOKS),
    "agents/alfa.md": f"agente alfa que nombra a {nm.DEVELOPER} y a {nm.QA.upper()}\n".encode("utf-8"),
    "rules/agentes.md": (
        f"# Reglas\n\n| Agente | Uso |\n|---|---|\n| {nm.DEVELOPER.upper()} | implementar |\n| {nm.QA.upper()} | pruebas |\n"
        f"| {nm.PLANNER.upper()} | planes |\n| {nm.WRITER.upper()} | docs |\n\n"
        f"`{nm.DEVELOPER}`, `{nm.QA}`, `{nm.PLANNER}` y `{nm.WRITER}`. {nm.DEVELOPER.capitalize()} (Sonnet): corregir. @agent-{nm.DEVELOPER} y @agent-{nm.WRITER}. "
        f"agents/{nm.DEVELOPER}.md.\n"
        f"«{nm.QA.upper()} sólo escribe tests». ¿{nm.WRITER} escribe o describe? {nm.QA.capitalize()}é, ñ{nm.DEVELOPER}, "
        f"é{nm.WRITER.upper()} y {nm.WRITER.upper()}Á no cambian. Sobrescribe y reescribe: igual.\n\n"
        "```text\nbloque cercado sin roles\n```\n").encode("utf-8") + lr.catalog_fixture("rules").encode("ascii"),
    "docs/agentes.md": (
        f"# Guia\n\nCada agente tiene un rol: {nm.DEVELOPER.upper()} implementa, {nm.QA.upper()} prueba y {nm.PLANNER.upper()} planifica.\n"
        f"«{nm.QA.upper()} sólo escribe tests» y «{nm.DEVELOPER.upper()}, {nm.WRITER.upper()} y {nm.PLANNER.upper()}… {nm.DEVELOPER} — {nm.QA}.\n"
        f"Describe lo que escribe `{nm.WRITER}` ({nm.DEVELOPER.capitalize()} (Sonnet)).\n").encode("utf-8") + lr.catalog_fixture("guide").encode("ascii"),
    "hooks/agent_guard.py": (b"# " + nm.DEVELOPER.encode() + b" " + nm.QA.encode() + b" " + nm.WRITER.upper().encode() + b" " + nm.PLANNER.upper().encode() + b" no se transforman\nprint('guard')\n"),
}
ALIAS_ONE = {nm.QA: "amigo-qa"}
ALIAS_FOUR = {nm.PLANNER: "mapa", nm.DEVELOPER: "dev", nm.WRITER: "redactor", nm.QA: "amigo-qa"}

# Fixture de la carpeta de planes (Fase 5, T3; no cambia los bytes de ALIAS_SAMPLE): los mismos archivos, con el literal
# `docs/plans/` en el cuerpo del planificador, en las reglas y en la guia (con coincidencias que no deben casar: mydocs/plans/,
# x/docs/plans/, .docs/plans/ y docs/plans sin barra final; y una pegada a una comilla angular, que si casa) y en el hook
# (que no se transforma).
PLANS_SAMPLE = dict(ALIAS_SAMPLE)
PLANS_SAMPLE[f"agents/{nm.PLANNER}.md"] = alias_agent(
    nm.PLANNER, f"Plans the work and hands it to {nm.DEVELOPER.upper()}.",
    "docs/plans/inicio.md va al inicio de la linea.\n"
    f"Eres {nm.PLANNER.upper()}. Guarda el plan en `docs/plans/AAAA-MM-DD-<tema>.md` y pide a {nm.DEVELOPER} que lo implemente.\n"
    "No toques mydocs/plans/x.md ni x/docs/plans/y.md ni .docs/plans/z.md; docs/plans sin barra tampoco. (docs/plans/z.md)\n"
    "Tampoco DOCS/PLANS/a.md ni Docs/plans/b.md ni _docs/plans/c.md ni -docs/plans/d.md; docs/plans//e.md si cambia.\n")
PLANS_SAMPLE["rules/agentes.md"] = ALIAS_SAMPLE["rules/agentes.md"] + (
    f"El plan de `{nm.PLANNER}` vive en `docs/plans/AAAA-MM-DD-<tema>.md`; «docs/plans/x.md» también. mydocs/plans/ no.\n"
).encode("utf-8")
PLANS_SAMPLE["docs/agentes.md"] = ALIAS_SAMPLE["docs/agentes.md"] + (
    "Los planes van en docs/plans/ (ver [plan](otro/docs/plans/x.md)). Ningún x/docs/plans/ cambia.\n"
).encode("utf-8")
PLANS_SAMPLE[f"agents/{nm.DEVELOPER}.md"] = ALIAS_SAMPLE[f"agents/{nm.DEVELOPER}.md"] + b"Lee el plan en docs/plans/ antes de empezar.\n"
PLANS_SAMPLE["agents/alfa.md"] = f"agente alfa que nombra a {nm.DEVELOPER} y a {nm.QA.upper()}; docs/plans/ no se transforma\n".encode("utf-8")
PLANS_SAMPLE["hooks/agent_guard.py"] = (b"# " + nm.DEVELOPER.encode() + b" " + nm.QA.encode() + b" " + nm.WRITER.upper().encode() + b" " + nm.PLANNER.upper().encode() + b" y docs/plans/ no se transforman\nprint('guard')\n")
PLANS_DIR = "docs/planes"


def alias_lines(table):
    """Las lineas `Alias:` de la salida del instalador para `table` (rol -> alias): una por alias, en el orden de
    $AliasRoles, que es el de names.ROLES."""
    return [f"Alias: {role} -> {table[role]} (agents/{table[role]}.md)" for role in nm.ROLES if role in table]


def alias_expected(files, table, level=5):
    """{ruta del rol: (ruta de destino, bytes esperados)} segun la referencia independiente (aliases_ref) y, con el
    nivel 1 a 4, la celda del ROL de la tabla de install.ps1."""
    out = {}
    for rel, data in files.items():
        m = re.match(r"^agents/([a-z0-9_-]+)\.md$", rel)
        canon = data.replace(b"\r\n", b"\n")
        if m and m.group(1) in ar.roles():
            canon = ar.transform_agent(data, m.group(1), table)
        elif rel in ("rules/agentes.md", "docs/agentes.md"):
            # Fase 8, T4: primero el catalogo por nivel (la fila se localiza por rol), despues los alias.
            if level != 5:
                data = lr.render_catalog_expected(data, lr.CATALOG_KINDS[rel], level)
            canon = ar.transform_doc(data, table)
        if level != 5 and m and m.group(1) in lr.read_ps_list("LevelAgents"):
            model, effort = lr.read_script_table()[(level, m.group(1))]
            canon = lr.render_expected(canon, model, effort)
        out[rel] = (ar.dest_for(rel, table), canon)
    return out


def level_expected(files, level):
    """{ruta: bytes esperados en el destino} segun la referencia de Python (render_expected) y la tabla de
    install.ps1: los seis agentes modificables se renderizan en los niveles 1 a 4; el resto, y todo en el
    nivel 5, son los bytes canonicos (CRLF a LF) del origen."""
    table = lr.read_script_table()
    agents = lr.read_ps_list("LevelAgents")
    out = {}
    for rel, data in files.items():
        canon = data.replace(b"\r\n", b"\n")
        m = re.match(r"^agents/([a-z0-9_-]+)\.md$", rel)
        if level != 5 and m and m.group(1) in agents:
            model, effort = table[(level, m.group(1))]
            canon = lr.render_expected(canon, model, effort)
        elif level != 5 and rel in lr.CATALOG_KINDS:
            # Fase 8, T4: con el nivel 1 a 4 los dos textos llevan la celda de modelo del nivel.
            canon = lr.render_catalog_expected(canon, lr.CATALOG_KINDS[rel], level)
        out[rel] = canon
    return out


def level_hashes(files, level):
    return {rel: bm.canonical_sha256(data) for rel, data in level_expected(files, level).items()}


def split_front(data):
    """(lineas del frontmatter sin los separadores, lineas desde el cierre) de un agente en LF."""
    lines = data.decode("ascii").split("\n")
    close = lines.index("---", 1)
    return lines[1:close], lines[close:]


def write(base, rel, data):
    path = os.path.join(base, *rel.split("/"))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)
    return path


def read(base, rel):
    with open(os.path.join(base, *rel.split("/")), "rb") as f:
        return f.read()


def manifest_for(src, paths=None):
    """Manifiesto generado por Python (build_manifest + render) para los archivos de src."""
    paths = sorted(SAMPLE) if paths is None else paths
    return bm.render(bm.build_manifest(src, paths))


def rename(d, old, new):
    return {(new if k == old else k): v for k, v in d.items()}


def snapshot(base):
    """Todos los archivos y carpetas bajo base con bytes y mtime (ns)."""
    snap = {}
    for dirpath, dirnames, filenames in os.walk(base):
        for name in dirnames:
            snap[os.path.relpath(os.path.join(dirpath, name), base)] = "dir"
        for name in filenames:
            p = os.path.join(dirpath, name)
            with open(p, "rb") as f:
                snap[os.path.relpath(p, base)] = (f.read(), os.stat(p).st_mtime_ns)
    return snap


class StaticChecks(unittest.TestCase):
    """Comprobaciones sobre el texto de install.ps1; no necesitan PowerShell."""

    def setUp(self):
        with open(SCRIPT, "rb") as f:
            self.raw = f.read()

    def test_script_is_pure_ascii(self):
        # Windows PowerShell 5.1 lee como ANSI un script sin BOM: nada fuera de ASCII (BOM incluido).
        bad = [i for i, b in enumerate(self.raw) if b > 0x7F]
        self.assertEqual(bad, [], "install.ps1 tiene bytes no ASCII en las posiciones " + str(bad[:5]))

    def test_no_forbidden_constructs(self):
        text = self.raw.decode("ascii")
        self.assertNotIn("&&", text)
        self.assertNotIn("??", text)
        self.assertNotRegex(text, r"(?i)invoke-expression|\biex\b")
        self.assertNotIn("*", text, "ninguna ruta se construye con comodines")
        for personal in personal_tokens():
            self.assertNotIn(personal, text.lower())

    def test_f8t3_origin_marker_is_one_line_and_not_a_step(self):
        # Contrato con patch_script: una sola linea que empieza por "# Origen:" y no tiene la forma "# Paso N:".
        text = self.raw.decode("ascii").replace(chr(13) + chr(10), chr(10))
        marks = [l for l in text.split(chr(10)) if l.strip().startswith("# Origen:")]
        self.assertEqual(len(marks), 1, marks)
        self.assertFalse(re.match(r"\s*# Paso \d+:", marks[0]))
        self.assertEqual(text.count("function ConvertTo-SourceBytes("), 1)
        # los demas marcadores siguen una sola vez
        for anchor in ("# Alias:", "# Planes:", "# Nivel:", "# Configuracion:", "function ConvertTo-AliasBytes", "function ConvertTo-PlansBytes"):
            self.assertEqual(len([l for l in text.split(chr(10)) if l.strip().startswith(anchor)]), 1, anchor)

    def test_f8t4_catalog_function_comes_before_the_alias_block_and_its_call_before_the_alias_loop(self):
        text = self.raw.decode("ascii").replace(chr(13) + chr(10), chr(10))
        self.assertEqual(text.count("function ConvertTo-LevelCatalogBytes("), 1)
        self.assertEqual(len(lr.read_ps_list("CatalogOrigin")), 6)
        call = text.index("ConvertTo-LevelCatalogBytes $canonSrc[$rel]")
        alias_loop = text.index("$aliasBytes = @{}")
        self.assertLess(text.index("# Alias: fin del bloque"), call)
        self.assertLess(call, alias_loop)
        self.assertLess(alias_loop, text.index("# Planes:"))
        self.assertLess(text.index("# Planes:"), text.index("# Nivel:"))

    def test_script_never_sets_or_removes_environment_variables(self):
        # T6: el instalador solo lee el entorno (GetEnvironmentVariable); nunca define, cambia ni borra.
        text = self.raw.decode("ascii").replace(chr(13) + chr(10), chr(10))
        self.assertNotRegex(text, r"(?i)SetEnvironmentVariable|\bsetx\b|\benv:|\[Environment\]::Set")
        # el detector mismo: una linea de escritura de entorno se detecta
        self.assertRegex("[System.Environment]::SetEnvironmentVariable('X', 'y')", r"(?i)SetEnvironmentVariable")
        self.assertRegex("$env:X = 'y'", r"(?i)\benv:")

    def test_real_agents_pass_the_structural_rules_of_the_renderer(self):
        # Los nueve agents/*.md del repositorio no quedan rechazados por la referencia (misma forma que el instalador)
        # en ninguna celda de la tabla: las reglas de falla cerrada no rompen a los agentes reales.
        names = nm.ROLES
        self.assertEqual(sorted(os.listdir(os.path.join(ROOT, "agents"))), sorted(n + ".md" for n in names))
        for name in names:
            data = read(ROOT, "agents/%s.md" % name)
            for model in ("opus", "sonnet", "haiku"):
                for effort in ("-", "low", "medium"):
                    with self.subTest(agent=name, model=model, effort=effort):
                        lr.render_expected(data, model, effort)

    def test_alias_lists_are_closed_data_in_the_script(self):
        # Fase 4, T1 (caso 1 y 2): $AliasRoles son los nombres de agents/*.md; las otras dos listas son datos
        # cerrados en minuscula. Aun sin uso: la instalacion no cambia. Con CRLF se normaliza dentro de read_ps_list.
        names = sorted(f[:-3] for f in os.listdir(os.path.join(ROOT, "agents")) if f.endswith(".md"))
        self.assertEqual(len(names), 9)
        self.assertEqual(lr.read_ps_list("AliasRoles"), names)
        reserved = lr.read_ps_list("ReservedAliases")
        self.assertEqual(reserved, ["explore", "plan", "general-purpose", "claude", "statusline-setup",
                                    "claude-code-guide", "web-fetch", "fork", "output-style-setup"])
        words = lr.read_ps_list("YamlWords")
        self.assertEqual(words, ["true", "false", "null", "yes", "no", "on", "off", "y", "n"])
        for values in (names, reserved, words):
            self.assertEqual(values, [v.lower() for v in values])
            self.assertEqual(len(values), len(set(values)))

    def test_t2_alias_anchor_and_validator_are_defined_once(self):
        # Fase 4, T2: `# Alias:` es ancla de patch_script (T4 inyecta tras ella) y no tiene la forma `# Paso N:`;
        # la validacion de la tabla es una funcion unica. T5 retiro la guarda temporal de T2.
        text = self.raw.decode("ascii").replace(chr(13) + chr(10), chr(10))
        lines = [l.strip() for l in text.split("\n")]
        self.assertEqual(len([l for l in lines if l.startswith("# Alias:")]), 1)
        self.assertEqual(len(re.findall(r"^function Get-AliasTableProblem\b", text, re.M)), 1)
        self.assertEqual(text.count("los alias aun no se pueden aplicar en esta version"), 0)
        self.assertEqual(len([l for l in lines if re.match(r"# Paso \d+:", l)]), 10)

    def test_t2_the_config_is_read_once_through_the_known_anchor(self):
        # Lectura unica: el ancla de patch_script (`$level = [int](Read-LevelConfig $configPath)`) sigue siendo la
        # unica llamada de lectura; los alias salen de esa misma lectura y el archivo no se abre otra vez.
        text = self.raw.decode("ascii").replace(chr(13) + chr(10), chr(10))
        self.assertEqual(text.count("Read-LevelConfig $configPath"), 1)
        self.assertEqual(text.count("$level = [int](Read-LevelConfig $configPath)"), 1)
        body = text[text.index("function Read-LevelConfig"):text.index("function Find-AliasPair")]
        self.assertEqual(len(re.findall(r"\[System\.IO\.File\]::(Open|Read|OpenRead)\w*\(", body)), 1)
        # Todo uso de $configPath en el script: asignacion, comprobacion de carpeta, de existencia y la unica lectura.
        uses = [l.strip() for l in text.split("\n") if "$configPath" in l]
        self.assertEqual(uses, ["$configPath = Join-Path $TargetFull $ConfigName",
                                "if ([System.IO.Directory]::Exists($configPath)) {",
                                "if ([System.IO.File]::Exists($configPath)) {",
                                "$level = [int](Read-LevelConfig $configPath)"])
        # Get-AliasTableProblem y Get-AliasEffective no tocan el disco
        pure = text[text.index("function Find-AliasPair"):text.index("# Bytes del estado con esquema 2")]
        self.assertNotRegex(pure, r"\[System\.IO\.|Get-Content|Set-Content|Out-File")

    def test_allowed_pattern_matches_generator(self):
        # Con core.autocrlf git deja install.ps1 en CRLF al hacer checkout o merge: el ancla `$`
        # de la regex no tolera el retorno de carro (CR), asi que se normaliza antes de buscar.
        text = self.raw.decode("ascii").replace(chr(13) + chr(10), chr(10))
        m = re.search(r"^\$AllowedPattern = '(.*)'$", text, re.M)
        self.assertIsNotNone(m, "no se encontro $AllowedPattern en install.ps1")
        ps_pattern = m.group(1)
        self.assertTrue(ps_pattern.endswith(r"\z"))
        self.assertNotIn(r"\Z", ps_pattern)
        # Python usa \Z para lo que .NET llama \z; el resto debe ser identico.
        self.assertEqual(ps_pattern[:-2] + r"\Z", bm.ALLOWED.pattern)

    def test_f8t2_case1_allowed_pattern_accepts_the_new_paths_and_rejects_look_alikes(self):
        # Fase 8, T2: la expresion de install.ps1 (con \\z de .NET traducido a \\Z de Python) acepta las rutas nuevas y
        # rechaza las parecidas; es la misma que ALLOWED (test_allowed_pattern_matches_generator lo vigila).
        text = self.raw.decode("ascii").replace(chr(13) + chr(10), chr(10))
        m = re.search(r"^\$AllowedPattern = '(.*)'$", text, re.M)
        self.assertIsNotNone(m)
        ps = re.compile(m.group(1)[:-2] + chr(92) + "Z")
        for p in mr.NEW_PATHS:
            self.assertTrue(ps.match(p), p)
            self.assertTrue(bm.ALLOWED.match(p), p)
        for p in mr.NOT_ALLOWED_PATHS:
            self.assertIsNone(ps.match(p), repr(p))
            self.assertIsNone(bm.ALLOWED.match(p), repr(p))

    def test_f13at10_allowed_pattern_accepts_the_three_product_verbs(self):
        # Fase 13A, T10, A18: install.ps1 acepta las seis rutas nuevas (prd, backlog, sprint con los dos prefijos) y no las
        # variantes; los conteos de managed_ref no cambian hasta T11 a T13.
        text = self.raw.decode("ascii").replace(chr(13) + chr(10), chr(10))
        m = re.search(r"^\$AllowedPattern = '(.*)'$", text, re.M)
        self.assertIsNotNone(m)
        self.assertIn("handoff|clear|prd|backlog|sprint|release|board|planner)", m.group(1))
        ps = re.compile(m.group(1)[:-2] + chr(92) + "Z")
        self.assertEqual(len(mr.PRODUCT_ALLOWED_PATHS), 12)
        for p in mr.PRODUCT_ALLOWED_PATHS:
            self.assertTrue(ps.match(p), p)
            self.assertTrue(bm.ALLOWED.match(p), p)
        for p in mr.NOT_ALLOWED_PATHS:
            self.assertIsNone(ps.match(p), repr(p))

    def test_f4t3_dest_max_length_is_derived_from_the_alias_rule(self):
        # El tope de dest (74) = "agents/" + alias de hasta 64 (letra inicial + {0,63}) + ".md". Se deriva de la regex
        # del alias de install.ps1 y se compara con el literal del instalador y con la referencia: si cambian por
        # separado, falla.
        text = self.raw.decode("ascii").replace(chr(13) + chr(10), chr(10))
        m = re.search(r"IsMatch\(\$value, '\^\[a-z\]\[a-z0-9_-\]\{0,(\d+)\}" + re.escape(chr(92)) + "z'", text)
        self.assertIsNotNone(m, "no se encontro la regex del alias en install.ps1")
        longest = 1 + int(m.group(1))
        self.assertEqual(longest, 64)
        expected = len("agents/") + longest + len(".md")
        self.assertEqual(expected, 74)
        lits = re.findall(r"\$d\.Length -gt (\d+) -and", text)
        self.assertEqual(lits, [str(expected)])
        self.assertEqual(ar.DEST_MAX, expected)
        ref = re.search(r"\{0,(\d+)\}", ar._ALIAS_RE.pattern)
        self.assertEqual(1 + int(ref.group(1)), longest)

    def test_f4t3_dest_max_length_literal_in_both_checks_matches_the_alias_rule(self):
        # Read-State y Get-DestRelProblem llevan cada uno su literal del tope: los dos deben existir, ser iguales entre
        # si y al tope derivado de la regla del alias (la prueba anterior sólo ve el de Read-State, por el `-and`).
        text = self.raw.decode("ascii").replace(chr(13) + chr(10), chr(10))
        m = re.search(r"IsMatch\(\$value, '\^\[a-z\]\[a-z0-9_-\]\{0,(\d+)\}" + re.escape(chr(92)) + "z'", text)
        self.assertIsNotNone(m, "no se encontro la regla del alias en install.ps1")
        expected = len("agents/") + 1 + int(m.group(1)) + len(".md")
        read_state = re.search(r"^function Read-State\(.*?^\}$", text, re.M | re.S)
        dest_rel = re.search(r"^function Get-DestRelProblem\(.*?^\}$", text, re.M | re.S)
        self.assertIsNotNone(read_state)
        self.assertIsNotNone(dest_rel)
        in_state = re.findall(r"\$d\.Length -gt (\d+)\b", read_state.group(0))
        in_dest = re.findall(r"\$d\.Length -gt (\d+)\b", dest_rel.group(0))
        self.assertEqual(in_state, [str(expected)])
        self.assertEqual(in_dest, [str(expected)])
        self.assertEqual(in_state, in_dest)

    def test_f4t3_read_state_requires_the_manifest_paths_and_dicts_are_ordinal(self):
        # Sin valor por defecto: un llamador que olvide $ManifestPaths no desactiva la regla en silencio.
        text = self.raw.decode("ascii").replace(chr(13) + chr(10), chr(10))
        self.assertEqual(re.findall(r"^function Read-State\((.*)\) \{$", text, re.M), [r"[string]$FilePath, $ManifestPaths"])
        # F11 T3: se pasa el manifiesto COMPLETO (en modo proyecto $manifest.Order es solo el subconjunto de copias)
        self.assertEqual(text.count("Read-State $statePath $fullManifestOrder"), 1)
        self.assertEqual(len(re.findall(r"Read-State \$", text)), 1)
        ordinal = "New-Object 'System.Collections.Generic.Dictionary[string,string]' ([System.StringComparer]::Ordinal)"
        self.assertIn("$dests = " + ordinal, text)
        self.assertIn("$prevByDest = " + ordinal, text)
        self.assertNotRegex(text, r"\$(dests|prevByDest) = @\{\}")

    def test_f4t4_dest_rel_starts_as_identity_then_alias_reassigns_and_anchors_hold(self):
        # T4/T5: $destRel arranca como identidad (una asignacion) y el alias la reasigna (otra) en el bloque `# Alias:`,
        # a partir de la tabla efectiva (nunca del estado ni del entorno). Las anclas de patch_script de 3.3 siguen una
        # sola vez y en su sitio.
        text = self.raw.decode("ascii").replace(chr(13) + chr(10), chr(10))
        self.assertEqual(text.count("foreach ($rel in $manifest.Order) { $destRel[$rel] = $rel }"), 1)
        # T5: dos asignaciones, la identidad (arriba) y la del alias (solo si el archivo del rol esta en el manifiesto).
        self.assertEqual(len(re.findall(r"\$destRel\[[^\]]*\]\s*=", text)), 2)
        self.assertEqual(len(re.findall(r"^\s*\$destRel = ", text, re.M)), 1)
        self.assertEqual(text.count("Write-Atomic $dest $outBytes[$rel] $existing"), 1)
        self.assertEqual(text.count("Write-Atomic $statePath $stateBytes $stateExists"), 1)
        self.assertEqual(len(re.findall(r"^function Get-DestRelProblem\b", text, re.M)), 1)
        self.assertEqual(text.count("ConvertTo-StateBytes $manifest $outHash $level $destRel"), 1)
        self.assertEqual(text.count("$destProblem = Get-DestRelProblem $destRel $manifest.Order"), 1)
        lines = [l.strip() for l in text.split("\n")]
        anchor = next(i for i, l in enumerate(lines) if l.startswith("# Alias:"))
        check = lines.index("$destProblem = Get-DestRelProblem $destRel $manifest.Order")
        build = lines.index("foreach ($rel in $manifest.Order) { $destRel[$rel] = $rel }")
        self.assertLess(build, anchor)
        self.assertLess(anchor, check)

    def test_f4t4_steps_4_to_9_never_use_the_role_path_on_disk(self):
        # En los pasos 4 a 9 el rol ($rel) no se usa como ruta del disco: se lee, escribe, respalda y verifica la ruta
        # de destino. (El rol sirve para outBytes y outHash.)
        text = self.raw.decode("ascii").replace(chr(13) + chr(10), chr(10))
        body = text[text.index("# Paso 4: clasificar."):text.index("# Paso 10: mensaje final.")]
        self.assertEqual(re.findall(r"ConvertTo-LocalPath \$(?:TargetFull|BackupFull) \$rel\b", body), [])
        self.assertEqual(re.findall(r"Find-Reparse \$(?:TargetFull|BackupFull) \$rel\b", body), [])
        self.assertEqual(re.findall(r"\$written\.Add\(\$rel\)", body), [])
        self.assertEqual(re.findall(r"Path = \$prevDest", body), [])
        self.assertIn("$prevByDest.ContainsKey($destPath)", body)
        self.assertIn("$outHash[$roleByDest[$destPath]]", body)
        self.assertIn("Write-Atomic $dest $outBytes[$rel] $existing", body)

    def test_f4t5_static_functions_pattern_and_the_removed_guard(self):
        text = self.raw.decode("ascii").replace(chr(13) + chr(10), chr(10))
        for name in ("ConvertTo-AliasText", "ConvertTo-AliasBytes"):
            self.assertEqual(len(re.findall(r"^function " + name + r"\b", text, re.M)), 1, name)
        # la expresion de 3.5, tal cual (E1): dos lookbehind de ancho fijo y dos lookahead, sin IgnoreCase
        bs = chr(92)
        self.assertIn("'(?<![A-Za-z0-9_])(?<!" + bs + "u00c3[" + bs + "u0080-" + bs + "u00bf])(?:'", text)
        self.assertIn("')(?![A-Za-z0-9_])(?!" + bs + "u00c3[" + bs + "u0080-" + bs + "u00bf])'", text)
        body = text[text.index("function ConvertTo-AliasText"):text.index("try {\n    $Source = $PSScriptRoot")]
        self.assertNotIn("IgnoreCase", body)
        self.assertNotIn("[regex]::Replace", body)
        self.assertEqual(text.count("$aliasResult = $latin1.GetBytes("), 1)
        self.assertEqual(len(re.findall(r"^\s*\$result = \$latin1\.GetBytes\(", text, re.M)), 1)
        self.assertNotIn("aun no se pueden aplicar", text)
        lines = [l.strip() for l in text.split("\n")]
        alias_at = next(i for i, l in enumerate(lines) if l.startswith("# Alias:"))
        nivel_at = next(i for i, l in enumerate(lines) if l.startswith("# Nivel:"))
        self.assertLess(alias_at, nivel_at)
        self.assertEqual(len([l for l in lines if l.startswith("# Alias:")]), 1)
        self.assertEqual(len([l for l in lines if re.match(r"# Paso \d+:", l)]), 10)
        # el bloque Nivel parte de los bytes con alias y busca la celda por rol
        nivel = text[text.index("    # Nivel:"):text.index("    # Paso 3:")]
        self.assertIn("ConvertTo-LevelBytes $aliasBytes[$rel]", nivel)
        self.assertIn("Get-LevelCell $level $agentMatch.Groups[1].Value", nivel)

    def test_f5t2_plans_dir_is_read_once_validated_after_the_alias_table_and_never_used_as_a_path(self):
        text = self.raw.decode("ascii").replace(chr(13) + chr(10), chr(10))
        # una sola funcion de validacion y una sola lectura de la clave (dentro de la lectura unica de la configuracion)
        self.assertEqual(len(re.findall(r"^function Get-PlansDirProblem\b", text, re.M)), 1)
        self.assertEqual(text.count("Get-PropRaw $m 'plans_dir'"), 1)
        read_body = text[text.index("function Read-LevelConfig"):text.index("function Find-AliasPair")]
        self.assertIn("Get-PropRaw $m 'plans_dir'", read_body)
        self.assertEqual(len(re.findall(r"\[System\.IO\.File\]::(Open|Read|OpenRead)\w*\(", read_body)), 1)
        # la validacion de la carpeta va despues de la de la tabla de alias, y las dos antes del estado y de escribir
        self.assertLess(text.index("$aliasProblem = Get-AliasTableProblem"), text.index("$plansProblem = Get-PlansDirProblem"))
        self.assertLess(text.index("$plansProblem = Get-PlansDirProblem"), text.index("# Paso 3:"))
        # pura: sin E/S ni rutas
        body = text[text.index("function Get-PlansDirProblem"):text.index("# Bytes del estado con esquema 2")]
        self.assertNotRegex(body, r"\[System\.IO\.|Get-Content|Set-Content|Out-File|Join-Path|Test-Path|Write-Out|Write-Err")
        self.assertIn("$PlansDirMaxLength", body)
        self.assertIn("$PlansDirPattern", body)
        self.assertIn("$AllowedPattern", body)
        self.assertIn("$AliasRoles", body)
        self.assertNotIn("IgnoreCase", body)
        # los motivos del script son los de la referencia
        for message in (pr.MSG_TYPE, pr.MSG_SHAPE, pr.MSG_DEVICE, pr.MSG_ROLE):
            self.assertIn("'" + message + "'", text)
        # el valor es texto: ninguna linea que lo toque lo usa para construir o abrir una ruta ni lo mete en un error
        touching = [l.strip() for l in text.split("\n") if "ConfigPlansPair" in l or "plansEffective" in l]
        self.assertTrue(touching)
        for line in touching:
            self.assertNotRegex(line, r"Join-Path|ConvertTo-LocalPath|Find-Reparse|\[System\.IO\.|Get-Content|Set-Content",
                                line)
        stops = [l.strip() for l in text.split("\n") if "Stop-Install" in l and "plans" in l.lower()]
        for line in stops:
            self.assertNotIn("ConfigPlansPair", line)
            self.assertNotIn("plansEffective", line)
        self.assertEqual([l for l in text.split("\n") if l.strip().startswith("Write-Out ('Planes: '")],
                         ["        Write-Out ('Planes: ' + (Format-Safe $plansEffective))"])
        # anclas intactas: una sola `# Alias:`, diez `# Paso N:`, la lectura de siempre y ningun marcador nuevo `# Paso`
        lines = [l.strip() for l in text.split("\n")]
        self.assertEqual(len([l for l in lines if l.startswith("# Alias:")]), 1)
        self.assertEqual(len([l for l in lines if l.startswith("# Configuracion:")]), 1)
        self.assertEqual(len([l for l in lines if l.startswith("# Nivel:")]), 1)
        self.assertEqual(len([l for l in lines if re.match(r"# Paso \d+:", l)]), 10)
        self.assertEqual(len([l for l in lines if l.startswith("# Paso")]), 10)
        self.assertEqual(text.count("$level = [int](Read-LevelConfig $configPath)"), 1)

    def test_f5t3_static_the_temporary_guard_is_gone_and_the_planes_line_is_escaped(self):
        # T3 retira la guarda temporal de T2: ni su texto ni ningun Stop-Install dentro del bloque que imprime `Planes:`.
        text = self.raw.decode("ascii").replace(chr(13) + chr(10), chr(10))
        self.assertNotIn("aun no se puede aplicar", text)
        self.assertNotIn("AUN NO SE APLICA", text)
        block = ("    if ($null -ne $plansEffective) {\n        Write-Out ('Planes: ' + (Format-Safe $plansEffective))\n"
                 "    }\n")
        self.assertEqual(text.count(block), 1)
        self.assertLess(text.index(block), text.index("# Paso 6:"))
        self.assertGreater(text.index(block), text.index("# Paso 5:"))

    def test_f5t3_static_function_block_order_and_anchors(self):
        text = self.raw.decode("ascii").replace(chr(13) + chr(10), chr(10))
        lines = [l.strip() for l in text.split("\n")]
        # anclas: una sola `# Planes:`, una sola `# Alias:`, una sola funcion, diez `# Paso N:`
        self.assertEqual(len([l for l in lines if l.startswith("# Planes:")]), 1)
        self.assertEqual(len([l for l in lines if l.startswith("# Alias:")]), 1)
        self.assertEqual(len([l for l in lines if l.startswith("# Nivel:")]), 1)
        self.assertEqual(len([l for l in lines if l.startswith("# Configuracion:")]), 1)
        self.assertEqual(len([l for l in lines if re.match(r"# Paso \d+:", l)]), 10)
        self.assertEqual(len([l for l in lines if l.startswith("# Paso")]), 10)
        self.assertEqual(len(re.findall(r"^function ConvertTo-PlansBytes\b", text, re.M)), 1)
        self.assertEqual(len([l for l in text.split("\n") if l.strip().startswith("function ConvertTo-PlansBytes")]), 1)
        self.assertEqual(len([l for l in lines if l.startswith("$plansResult = $latin1.GetBytes(")]), 1)
        # orden: alias, planes, nivel, y el bloque de planes va despues del bucle de $aliasBytes y antes de `# Nivel:`
        alias_at = text.index("    # Alias:")
        planes_at = text.index("    # Planes:")
        nivel_at = text.index("    # Nivel:")
        self.assertLess(alias_at, planes_at)
        self.assertLess(planes_at, nivel_at)
        self.assertLess(text.index("        $aliasBytes[$rel] = $bytesAlias\n"), planes_at)
        self.assertLess(text.index("    $aliasBytes = @{}"), planes_at)
        # una sola llamada a la funcion, dentro del bloque y solo con carpeta efectiva
        block = text[planes_at:nivel_at]
        self.assertEqual(text.count("ConvertTo-PlansBytes $aliasBytes[$rel]"), 1)
        self.assertEqual(block.count("ConvertTo-PlansBytes $aliasBytes[$rel] "), 1)
        self.assertIn("if ($null -ne $plansEffective) {", block)
        self.assertLess(block.index("if ($null -ne $plansEffective) {"), block.index("ConvertTo-PlansBytes $aliasBytes[$rel]"))
        self.assertIn("$aliasBytes[$rel] = ConvertTo-PlansBytes", block)
        self.assertNotRegex(block, r"Join-Path|ConvertTo-LocalPath|Find-Reparse|\[System\.IO\.|Get-Content|Set-Content")
        # el bloque Nivel no se toco: parte de $aliasBytes y busca la celda por rol
        nivel = text[nivel_at:text.index("    # Paso 3:")]
        self.assertIn("ConvertTo-LevelBytes $aliasBytes[$rel]", nivel)
        self.assertIn("Get-LevelCell $level $agentMatch.Groups[1].Value", nivel)
        # funcion pura: sin E/S ni rutas ni IgnoreCase; usa la expresion de limite izquierdo (la misma que la referencia)
        body = text[text.index("function ConvertTo-PlansBytes"):text.index("try {\n    $Source = $PSScriptRoot")]
        self.assertNotRegex(body, r"\[System\.IO\.|Get-Content|Set-Content|Out-File|Join-Path|Test-Path|Write-Out|Write-Err")
        self.assertNotIn("IgnoreCase", body)
        self.assertNotIn("(?i)", body)
        self.assertIn("(?<![A-Za-z0-9_./-])docs/plans/", text)
        # los motivos de error de transformacion son fijos: nunca el valor de la carpeta
        stops = [l for l in text.split("\n") if "Stop-Install" in l and "carpeta de planes" in l]
        self.assertEqual(len(stops), 1, stops)
        self.assertIn("error: no se puede aplicar la carpeta de planes a ", stops[0])
        self.assertNotIn("plansEffective", stops[0])
        self.assertNotIn("ConfigPlansPair", stops[0])

    def test_f5t3_static_verify_texts(self):
        text = self.raw.decode("ascii").replace(chr(13) + chr(10), chr(10))
        for piece in ("' y la carpeta de planes'", "', los alias y la carpeta de planes'"):
            self.assertEqual(text.count(piece), 1, piece)

    def test_f5t2_the_config_documentation_in_the_script_lists_the_three_keys(self):
        text = self.raw.decode("ascii").replace(chr(13) + chr(10), chr(10))
        head = text[:text.index(".PARAMETER Target")]
        for key in ("level", "aliases", "plans_dir"):
            self.assertIn(key, head)
        self.assertIn("tres campos", head)
        self.assertNotIn("dos campos", head)
        reader = text[text.index("# Lee y valida <Target>/synclayer-config.json"):text.index("function Read-LevelConfig")]
        self.assertIn("plans_dir", reader)
        self.assertIn("ConfigPlansPair", reader)
        self.assertIn("level, aliases y plans_dir", text)

    def test_f9t1_project_parameter_and_a_single_write_root(self):
        text = self.raw.decode("ascii").replace("\r\n", "\n")
        self.assertIn("[string]$Project = ''", text)
        self.assertEqual(text.count("$WriteRoot = $TargetFull\n"), 1)
        self.assertEqual(text.count("$WriteRoot = Join-Path $ProjectFull '.claude'"), 1)
        # el modo proyecto no borra nada: el script sigue sin comandos de borrado (solo el temporal propio de Write-Atomic)
        self.assertNotRegex(text, r"(?i)Remove-Item|rmdir|Directory\]::Delete")
        self.assertEqual(text.count("::Delete("), 1)

    def test_f9t1_after_step_3_target_full_is_only_used_for_the_pointer_and_the_final_warnings(self):
        text = self.raw.decode("ascii").replace("\r\n", "\n")
        tail = text[text.index("    # Paso 3:"):]
        allowed = ("SourceName", "sourcePath", "$defaultTarget", "Esta instalacion escribio en", "$hookDest")
        for line in tail.split("\n"):
            if "$TargetFull" in line:
                self.assertTrue(any(k in line for k in allowed), line)

    def test_f9t1_project_help_states_no_copy_count_and_names_no_agent(self):
        # la ayuda de -Project no fija cuantas copias hace ni nombra un agente: depende de los agentes con hooks: del origen
        text = self.raw.decode("ascii").replace("\r\n", "\n")
        start = text.index(".PARAMETER Project")
        help_text = text[start:text.index("#>", start)]
        low = help_text.lower()
        for word in ("cinco", "tres", "cuatro", "seis", "five", "three"):
            self.assertIsNone(re.search(r"\b%s\b" % word, low), word)
        for role in nm.ROLES:
            self.assertNotIn(role, low, role)
        self.assertIn("con guarda no se copian", help_text)

    def test_f9t1_managed_ref_project_counts(self):
        self.assertEqual(mr.PROJECT_COPIES, 3)
        self.assertEqual(mr.PROJECT_TREE, 5)
        self.assertEqual(mr.PROJECT_TREE, mr.PROJECT_COPIES + 2)


class InstallCases:
    """Casos de install.ps1. Cada subclase fija self.exe (un interprete)."""

    exe = None
    label = ""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        sys.stderr.write("\n[install.ps1] %s: %s (version %s)\n"
                         % (cls.label, cls.exe, shell_version(cls.exe)))

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="sync layer ", ignore_cleanup_errors=True)
        self.addCleanup(self._tmp.cleanup)
        self.tmp = self._tmp.name
        self.src = os.path.join(self.tmp, "origen")
        self.home = os.path.join(self.tmp, "home")
        self.target = os.path.join(self.tmp, "destino")
        self.outside = os.path.join(self.tmp, "fuera")
        os.makedirs(self.src)
        os.makedirs(self.home)
        shutil.copyfile(SCRIPT, os.path.join(self.src, "install.ps1"))

    # --- auxiliares ---

    def make_source(self, files=None, crlf=False):
        files = SAMPLE if files is None else files
        for rel, data in files.items():
            if crlf:
                data = data.replace(b"\n", b"\r\n")
            write(self.src, rel, data)
        with open(os.path.join(self.src, "install-manifest.json"), "wb") as f:
            f.write(manifest_for(self.src, sorted(files)).encode("ascii"))

    def run_install(self, *args, target=True, env_extra=None):
        cmd = [self.exe, "-NoProfile", "-NonInteractive"]
        if os.name == "nt":
            cmd += ["-ExecutionPolicy", "Bypass"]
        cmd += ["-File", os.path.join(self.src, "install.ps1")]
        if target:
            cmd += ["-Target", self.target]
        cmd += list(args)
        env = dict(os.environ)
        # Las dos variables que anulan model: y effort: (avisos de T6) no se heredan: la suite puede correr
        # dentro de una sesion que las defina. Una prueba que las necesite las pasa en env_extra.
        for name in ENV_OVERRIDE_VARS:
            env.pop(name, None)
        drive, tail = os.path.splitdrive(self.home)
        env.update({"USERPROFILE": self.home, "HOME": self.home,
                    "HOMEDRIVE": drive, "HOMEPATH": tail or self.home})
        if env_extra:
            env.update(env_extra)
        proc = subprocess.run(cmd, cwd=self.tmp, env=env, timeout=TIMEOUT,
                              stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        return (proc.returncode, proc.stdout.decode("utf-8", "replace"),
                proc.stderr.decode("utf-8", "replace"))

    def states(self, out):
        result = {}
        for line in out.splitlines():
            m = LINE.match(line.rstrip())
            if m:
                result[m.group(2)] = m.group(1)
        return result

    def write_state(self, files, schema=2, written=None, level=5, dests=None):
        """Estado previo en el destino, el de una instalacion anterior con esos archivos. schema=1: copia
        del manifiesto (instalador de la Fase 1); schema=2: el estado nuevo, con `written` (por defecto el
        hash del origen) y `level`; schema=3 (Fase 4): ademas `dest` por entrada, de `dests` {ruta: destino}
        (por defecto la propia ruta), con la referencia aliases_ref.state_for3."""
        old = os.path.join(self.tmp, "viejo")
        for rel, data in files.items():
            write(old, rel, data)
        manifest = manifest_for(old, sorted(files))
        if schema == 1:
            data = manifest.encode("ascii")
        elif schema == 3:
            data = ar.state_for3(manifest, written, level, dests)
        else:
            data = lr.state_for(manifest, written, level)
        write(self.target, "synclayer-manifest.json", data)

    def assert_state(self, level=5, out_hashes=None):
        """El estado del destino es, byte a byte, el que genera la referencia de Python para el origen."""
        self.assertEqual(read(self.target, "synclayer-manifest.json"),
                         lr.state_for(read(self.src, "install-manifest.json"), out_hashes, level))

    def assert_nothing_written_outside_target_and_backup(self):
        self.assertEqual(sorted(os.listdir(self.tmp)),
                         sorted(n for n in ("origen", "home", "destino") if os.path.exists(os.path.join(self.tmp, n))))

    # --- casos ---

    def test_case1_dryrun_on_populated_target_writes_nothing(self):
        self.make_source()
        for rel, data in SAMPLE.items():
            write(self.target, rel, data)
        write(self.target, "settings.json", b"{}")
        write(self.target, "agents/ajeno.md", b"ajeno")
        before = snapshot(self.target)
        parent_before = sorted(os.listdir(self.tmp))
        code, out, err = self.run_install("-DryRun")
        self.assertEqual(code, 0, out + err)
        self.assertEqual(snapshot(self.target), before)
        self.assertEqual(sorted(os.listdir(self.tmp)), parent_before)
        st = self.states(out)
        self.assertEqual(set(st.values()), {"IGUAL"})
        self.assertEqual(set(st), set(SAMPLE))
        self.assertIn("Resumen:", out)
        self.assert_quiet_when_nothing_written(out)

    def test_case2_dryrun_missing_target_all_new(self):
        self.make_source()
        code, out, err = self.run_install("-DryRun")
        self.assertEqual(code, 0, out + err)
        self.assertEqual(self.states(out), {rel: "NUEVO" for rel in SAMPLE})
        self.assertFalse(os.path.exists(self.target))
        self.assert_nothing_written_outside_target_and_backup()

    def test_case6_altered_source_hash_exit2(self):
        self.make_source()
        write(self.src, "agents/beta.md", b"alterado despues del manifiesto\n")
        write(self.target, "agents/alfa.md", b"previo")
        before = snapshot(self.target)
        code, out, err = self.run_install("-DryRun")
        self.assertEqual(code, 2, out + err)
        self.assertIn("agents/beta.md", err)
        self.assertEqual(snapshot(self.target), before)
        # primero revisar y restaurar; regenerar solo para un mantenedor con un cambio intencional
        self.assertIn("git diff", err)
        self.assertIn("vuelve a clonar", err)
        self.assertIn("mantenedor", err)
        self.assertLess(err.index("git diff"), err.index("build_manifest"))
        self.assertLess(err.index("mantenedor"), err.index("build_manifest"))

    def test_case6_missing_source_file_exit2(self):
        self.make_source()
        os.remove(os.path.join(self.src, "agents", "beta.md"))
        code, out, err = self.run_install("-DryRun")
        self.assertEqual(code, 2, out + err)
        self.assertIn("agents/beta.md", err)
        self.assertFalse(os.path.exists(self.target))

    def test_case8_paths_with_spaces_dryrun(self):
        self.make_source()
        self.assertIn(" ", self.target)
        backup = os.path.join(self.tmp, "mi respaldo")
        code, out, err = self.run_install("-DryRun", "-BackupDir", backup)
        self.assertEqual(code, 0, out + err)
        self.assertIn(self.target, out)
        self.assertFalse(os.path.exists(backup))
        self.assertFalse(os.path.exists(self.target))

    def test_case9_local_change_without_force_exit3_dryrun(self):
        self.make_source()
        old = dict(SAMPLE)
        old["agents/alfa.md"] = b"version anterior\n"
        self.write_state(old)
        write(self.target, "agents/alfa.md", b"version anterior\n")      # ACTUALIZAR
        write(self.target, "agents/beta.md", b"editado a mano\n")        # MODIFICADO
        before = snapshot(self.target)
        code, out, err = self.run_install("-DryRun")
        self.assertEqual(code, 3, out + err)
        st = self.states(out)
        self.assertEqual(st["agents/alfa.md"], "ACTUALIZAR")
        self.assertEqual(st["agents/beta.md"], "MODIFICADO")
        self.assertIn("agents/beta.md", err)
        self.assertIn("-Force", err)
        self.assertEqual(snapshot(self.target), before)

    def test_case9_force_dryrun_exit0(self):
        self.make_source()
        write(self.target, "agents/beta.md", b"editado a mano\n")
        code, out, err = self.run_install("-DryRun", "-Force")
        self.assertEqual(code, 0, out + err)
        self.assertEqual(self.states(out)["agents/beta.md"], "MODIFICADO")

    def test_case11_existing_without_state_is_modified(self):
        self.make_source()
        write(self.target, "agents/alfa.md", b"distinto\n")
        code, out, err = self.run_install("-DryRun")
        self.assertEqual(code, 3, out + err)
        self.assertEqual(self.states(out)["agents/alfa.md"], "MODIFICADO")
        self.assertEqual(self.states(out)["agents/beta.md"], "NUEVO")

    def test_case12_existing_without_state_identical_is_igual(self):
        self.make_source()
        write(self.target, "agents/alfa.md", SAMPLE["agents/alfa.md"])
        code, out, err = self.run_install("-DryRun")
        self.assertEqual(code, 0, out + err)
        self.assertEqual(self.states(out)["agents/alfa.md"], "IGUAL")

    def test_unreadable_state_treated_as_absent_with_warning(self):
        self.make_source()
        write(self.target, "synclayer-manifest.json", b"{no es json")
        write(self.target, "agents/alfa.md", b"distinto\n")
        code, out, err = self.run_install("-DryRun")
        self.assertEqual(code, 3, out + err)
        self.assertEqual(self.states(out)["agents/alfa.md"], "MODIFICADO")
        self.assertIn("aviso", err)

    def test_case13_crlf_source_against_python_manifest(self):
        # Cruza las dos implementaciones del hash: origen en CRLF, manifiesto generado por Python.
        self.make_source(crlf=True)
        self.assertIn(b"\r\n", read(self.src, "agents/alfa.md"))
        code, out, err = self.run_install("-DryRun")
        self.assertEqual(code, 0, out + err)
        self.assertEqual(set(self.states(out).values()), {"NUEVO"})

    def test_case13_crlf_destination_same_content_is_igual(self):
        self.make_source()
        for rel, data in SAMPLE.items():
            write(self.target, rel, data.replace(b"\n", b"\r\n"))
        code, out, err = self.run_install("-DryRun")
        self.assertEqual(code, 0, out + err)
        self.assertEqual(set(self.states(out).values()), {"IGUAL"})

    def test_case13_lone_cr_in_destination_is_not_igual(self):
        self.make_source()
        write(self.target, "agents/beta.md", b"agente beta\r")
        code, out, err = self.run_install("-DryRun")
        self.assertEqual(code, 3, out + err)
        self.assertEqual(self.states(out)["agents/beta.md"], "MODIFICADO")

    def test_case14_manifest_paths_outside_allowed_list(self):
        self.make_source()
        base = json.loads(read(self.src, "install-manifest.json"))
        good = base["files"][0]["sha256"]
        bad_paths = [
            "../x", "docs/brand/a.md", "C:/x", "settings.json", "/agents/a.md",
            "agents\\a.md", "agents/a.md\n", "agents/A.md", "agents/sub/x.md",
            "agents/a.txt", "hooks/otro.ps1", "agents/..md", "agents/a.md:x",
            "//srv/share/a.md", "\\\\srv\\share\\a.md",
            "agents/a‐b.md", "agents/K.md", "agents/ａ.md",
        ] + ["agents/" + n + ".md" for n in
             ("con", "prn", "aux", "nul", "com0", "com1", "com9", "lpt0", "lpt1", "lpt9")]
        for bad in bad_paths:
            with self.subTest(path=bad):
                m = dict(base)
                m["files"] = base["files"] + [{"path": bad, "sha256": good}]
                write(self.src, "install-manifest.json", json.dumps(m).encode("ascii"))
                code, out, err = self.run_install("-DryRun")
                self.assertEqual(code, 1, out + err)
                self.assertFalse(os.path.exists(self.target))
                self.assertEqual(self.states(out), {})

    def test_case14_trailing_newline_path_rejected_even_if_file_exists(self):
        # \z y no $: en .NET $ y \Z aceptan un salto de linea final.
        self.make_source({"agents/a.md": b"x\n"})
        m = json.loads(read(self.src, "install-manifest.json"))
        m["files"][0]["path"] = "agents/a.md\n"
        write(self.src, "install-manifest.json", json.dumps(m).encode("ascii"))
        code, out, err = self.run_install("-DryRun")
        self.assertEqual(code, 1, out + err)
        self.assertIn("agents/a.md", err)

    def test_case14_duplicate_path_rejected(self):
        self.make_source()
        m = json.loads(read(self.src, "install-manifest.json"))
        m["files"].append(dict(m["files"][0]))
        write(self.src, "install-manifest.json", json.dumps(m).encode("ascii"))
        code, out, err = self.run_install("-DryRun")
        self.assertEqual(code, 1, out + err)
        self.assertIn("duplicada", err)

    def test_case15_manifest_missing_or_invalid(self):
        self.make_source()
        good = json.loads(read(self.src, "install-manifest.json"))
        sha = good["files"][0]["sha256"]
        variants = {
            "json invalido": b"{no es json",
            "vacio": b"",
            "schema 2": json.dumps(dict(good, schema=2)).encode(),
            "schema texto": json.dumps(dict(good, schema="1")).encode(),
            "schema true": json.dumps(dict(good, schema=True)).encode(),
            "algorithm md5": json.dumps(dict(good, algorithm="md5")).encode(),
            "sin files": json.dumps({"schema": 1, "algorithm": "sha256"}).encode(),
            "files vacio": json.dumps(dict(good, files=[])).encode(),
            "sha corto": json.dumps(dict(good, files=[{"path": "agents/alfa.md", "sha256": "abc"}])).encode(),
            "sha mayusculas": json.dumps(dict(good, files=[{"path": "agents/alfa.md", "sha256": sha.upper()}])).encode(),
            "sin path": json.dumps(dict(good, files=[{"sha256": sha}])).encode(),
            "files objeto": json.dumps(dict(good, files=good["files"][0])).encode(),
            "files texto": json.dumps(dict(good, files="agents/alfa.md")).encode(),
            "files null": json.dumps(dict(good, files=None)).encode(),
            "files [null]": json.dumps(dict(good, files=[None])).encode(),
            "files [texto]": json.dumps(dict(good, files=["agents/alfa.md"])).encode(),
            "clave Schema": json.dumps(rename(good, "schema", "Schema")).encode(),
            "clave Files": json.dumps(rename(good, "files", "Files")).encode(),
            "clave Algorithm": json.dumps(rename(good, "algorithm", "Algorithm")).encode(),
            "clave PATH": json.dumps(dict(good, files=[{"PATH": "agents/alfa.md", "sha256": sha}])).encode(),
            "clave SHA256": json.dumps(dict(good, files=[{"path": "agents/alfa.md", "SHA256": sha}])).encode(),
            "algorithm SHA256": json.dumps(dict(good, algorithm="SHA256")).encode(),
        }
        for name, content in variants.items():
            with self.subTest(case=name):
                write(self.src, "install-manifest.json", content)
                code, out, err = self.run_install("-DryRun")
                self.assertEqual(code, 1, out + err)
                self.assertFalse(os.path.exists(self.target))
        os.remove(os.path.join(self.src, "install-manifest.json"))
        with self.subTest(case="ausente"):
            code, out, err = self.run_install("-DryRun")
            self.assertEqual(code, 1, out + err)
            self.assertIn("install-manifest.json", err)

    def test_case16_orphan_reported_and_kept(self):
        self.make_source()
        old = dict(SAMPLE)
        old["agents/viejo.md"] = b"de una version anterior\n"
        self.write_state(old)
        for rel, data in old.items():
            write(self.target, rel, data)
        before = snapshot(self.target)
        code, out, err = self.run_install("-DryRun")
        self.assertEqual(code, 0, out + err)
        self.assertEqual(self.states(out)["agents/viejo.md"], "HUERFANO")
        self.assertEqual(snapshot(self.target), before)
        self.assertTrue(os.path.exists(os.path.join(self.target, "agents", "viejo.md")))

    def test_empty_target_rejected(self):
        self.make_source()
        code, out, err = self.run_install("-DryRun", "-Target", "", target=False)
        self.assertEqual(code, 1, out + err)
        self.assertIn("-Target no puede estar vacio", err)

    # --- validacion del destino: -DryRun y la real dan el mismo codigo ---

    def assert_same_exit(self, expected, *args, expect_err=None, with_backup=False, **kw):
        """-DryRun y la real dan el mismo codigo. La variante con -BackupDir (2 lanzamientos mas) es
        opcional: las validaciones del destino no dependen del respaldo."""
        respaldo = os.path.join(self.tmp, "respaldo")
        variants = [[], ["-BackupDir", respaldo]] if with_backup else [[]]
        for extra in variants:
            for mode in (["-DryRun"], []):
                with self.subTest(mode=mode, extra=extra):
                    code, out, err = self.run_install(*(mode + extra + list(args)), **kw)
                    self.assertEqual(code, expected, out + err)
                    if expect_err:
                        self.assertIn(expect_err, err)
        self.assertFalse(os.path.exists(respaldo))

    def test_target_that_is_a_file_exit1(self):
        self.make_source()
        write(self.tmp, "destino", b"soy un archivo")
        self.assert_same_exit(1)
        self.assertEqual(read(self.tmp, "destino"), b"soy un archivo")

    def test_intermediate_folder_that_is_a_file_exit1(self):
        self.make_source()
        write(self.target, "agents", b"soy un archivo")
        self.assert_same_exit(1, expect_err="agents")

    def test_target_below_a_file_exit1(self):
        self.make_source()
        write(self.tmp, "destino", b"soy un archivo")
        self.target = os.path.join(self.target, "sub")
        self.assert_same_exit(1)

    def test_destination_that_is_a_folder_exit1(self):
        self.make_source()
        os.makedirs(os.path.join(self.target, "agents", "alfa.md"))
        self.assert_same_exit(1, expect_err="es una carpeta")

    @unittest.skipUnless(os.name == "nt", "los proveedores del registro solo existen en Windows")
    def test_non_filesystem_provider_exit1(self):
        self.make_source()
        self.target = "HKCU:\\Software\\SyncLayerPruebaInexistente"
        self.assert_same_exit(1)

    def test_default_backup_is_absolute_sibling_of_target(self):
        self.make_source()
        self.preinstall()
        self.update_source("agents/alfa.md", b"alfa nueva\n")
        code, out, err = self.run_install("-DryRun")
        self.assertEqual(code, 0, out + err)
        m = re.search(r"^Respaldo: (.*)$", out, re.M)
        self.assertIsNotNone(m, out)
        backup = m.group(1).strip()
        self.assertTrue(os.path.isabs(backup), backup)
        self.assertRegex(backup, re.escape(self.target) + r"-backup-\d{8}-\d{6}$")

    def test_relative_backup_dir_is_resolved_to_absolute(self):
        self.make_source()
        self.preinstall()
        self.update_source("agents/alfa.md", b"alfa nueva\n")
        code, out, err = self.run_install("-DryRun", "-BackupDir", "rel respaldo")
        self.assertEqual(code, 0, out + err)
        self.assertIn("Respaldo: " + os.path.join(self.tmp, "rel respaldo"), out)
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "rel respaldo")))

    @unittest.skipUnless(os.name == "nt", "raiz de unidad de Windows")
    def test_drive_root_target_needs_explicit_backup_dir(self):
        self.make_source()
        root = os.path.splitdrive(self.tmp)[0] + "\\"
        code, out, err = self.run_install("-DryRun", "-Target", root, target=False)
        self.assertEqual(code, 1, out + err)
        self.assertIn("-BackupDir", err)
        self.assertNotIn("Respaldo:", out)

    # --- canal de salida: plan y nota de HUERFANO por stdout; avisos y errores por stderr ---

    def test_orphan_note_is_stdout_and_not_a_warning(self):
        self.make_source()
        old = dict(SAMPLE)
        old["agents/viejo.md"] = b"de una version anterior\n"
        self.write_state(old)
        code, out, err = self.run_install("-DryRun")
        self.assertEqual(code, 0, out + err)
        self.assertIn("nota:", out)
        self.assertNotIn("aviso", out)
        self.assertEqual(err, "")

    # --- mensajes: solo ASCII imprimible y sin texto interno de PowerShell ---

    def test_non_ascii_manifest_paths_are_escaped_in_errors(self):
        self.make_source()
        base = json.loads(read(self.src, "install-manifest.json"))
        good = base["files"][0]["sha256"]
        for bad, esc in (("agents/a‐b.md", "\\u2010"), ("agents/K.md", "\\u212a")):
            with self.subTest(path=bad):
                m = dict(base, files=base["files"] + [{"path": bad, "sha256": good}])
                write(self.src, "install-manifest.json", json.dumps(m).encode("ascii"))
                code, out, err = self.run_install("-DryRun")
                self.assertEqual(code, 1, out + err)
                self.assertIn(esc, err.lower())
                self.assertTrue(err.isascii(), repr(err))
                self.assertNotIn(bad, err)

    def test_non_ascii_target_is_escaped_in_error(self):
        self.make_source()
        self.target = os.path.join(self.tmp, "dest‐inoK")
        write(self.target, "agents", b"soy un archivo")
        code, out, err = self.run_install("-DryRun")
        self.assertEqual(code, 1, out + err)
        self.assertIn("\\u2010", err)
        self.assertIn("\\u212a", err.lower())
        self.assertTrue(err.isascii(), repr(err))

    def test_broken_json_message_has_no_powershell_internals_or_manifest_text(self):
        self.make_source()
        raw = read(self.src, "install-manifest.json")
        write(self.src, "install-manifest.json", raw[: len(raw) // 2])
        code, out, err = self.run_install("-DryRun")
        self.assertEqual(code, 1, out + err)
        self.assertIn("install-manifest.json", err)
        for leak in ("ConvertFrom-Json", "Exception", "agents/", "sha256", "At line", "Cannot"):
            self.assertNotIn(leak, err)

    def test_files_null_entry_message(self):
        self.make_source()
        m = json.loads(read(self.src, "install-manifest.json"))
        m["files"] = [None]
        write(self.src, "install-manifest.json", json.dumps(m).encode("ascii"))
        code, out, err = self.run_install("-DryRun")
        self.assertEqual(code, 1, out + err)
        self.assertIn("una entrada de files no tiene path de texto", err)

    # --- mutaciones que antes no rompian ninguna prueba ---

    def test_bom_in_source_file_is_hashed_as_is(self):
        files = dict(SAMPLE)
        files["agents/alfa.md"] = b"\xef\xbb\xbfagente alfa\n"
        self.make_source(files)
        code, out, err = self.run_install("-DryRun")
        self.assertEqual(code, 0, out + err)
        self.assertEqual(self.states(out)["agents/alfa.md"], "NUEVO")

    def test_lone_cr_in_source_is_kept_and_crlf_is_folded(self):
        files = dict(SAMPLE)
        files["agents/alfa.md"] = b"a\rb\r\nc\r"
        self.make_source(files)
        code, out, err = self.run_install("-DryRun")
        self.assertEqual(code, 0, out + err)
        self.assertEqual(self.states(out)["agents/alfa.md"], "NUEVO")

    def test_state_without_the_path_and_different_destination_is_modified(self):
        self.make_source()
        self.write_state({"agents/beta.md": SAMPLE["agents/beta.md"]})
        write(self.target, "agents/alfa.md", b"otra cosa\n")
        code, out, err = self.run_install("-DryRun")
        self.assertEqual(code, 3, out + err)
        self.assertEqual(self.states(out)["agents/alfa.md"], "MODIFICADO")

    def test_state_hash_differs_from_destination_is_modified(self):
        self.make_source()
        old = dict(SAMPLE)
        old["agents/alfa.md"] = b"version anterior\n"
        self.write_state(old)
        write(self.target, "agents/alfa.md", b"editado sobre otra version\n")
        code, out, err = self.run_install("-DryRun")
        self.assertEqual(code, 3, out + err)
        self.assertEqual(self.states(out)["agents/alfa.md"], "MODIFICADO")

    def test_real_repo_files_as_source_dryrun(self):
        # Copia el instalador, el manifiesto y todos los archivos gestionados reales a un origen temporal.
        raw = read(ROOT, "install-manifest.json")
        write(self.src, "install-manifest.json", raw)
        for entry in json.loads(raw)["files"]:
            write(self.src, entry["path"], read(ROOT, entry["path"]))
        code, out, err = self.run_install("-DryRun")
        self.assertEqual(code, 0, out + err)
        st = self.states(out)
        self.assertEqual(len(st), mr.MANAGED_FILES)
        self.assertEqual(set(st.values()), {"NUEVO"})
        self.assertFalse(any(p.startswith(("docs/brand", "tests", "tools")) for p in st))
        self.assertFalse(os.path.exists(self.target))

    # --- T4: copia real ---

    def preinstall(self):
        """Deja el destino como lo deja una instalacion limpia (los archivos canonicos y el estado), sin
        lanzar PowerShell: solo para pruebas que necesitan ese punto de partida y no prueban la instalacion.
        El estado es el de esquema 2 que deja el instalador: asi estas pruebas no ganan un respaldo por migracion."""
        for rel, data in SAMPLE.items():
            write(self.target, rel, data)
        write(self.target, "synclayer-manifest.json", lr.state_for(read(self.src, "install-manifest.json")))
        # Desde la Fase 8 (T3) una instalacion limpia deja tambien el puntero: sin el, reinstalar lo escribiria.
        write(self.target, "synclayer-source.json", self.f8t3_expected())

    def install_ok(self, *args):
        code, out, err = self.run_install(*args)
        self.assertEqual(code, 0, out + err)
        return out, err

    def leftover_temps(self):
        found = []
        for dirpath, _dirs, files in os.walk(self.target):
            found += [os.path.join(dirpath, f) for f in files if f.endswith(".tmp")]
        return found

    def patch_script(self, after_line, code, before=False):
        """Inserta codigo PowerShell en la COPIA del script de prueba, tras la linea que empieza igual
        (o justo antes de ella con before=True)."""
        path = os.path.join(self.src, "install.ps1")
        with open(path, "rb") as f:
            lines = f.read().decode("ascii").split("\n")
        idx = [i for i, l in enumerate(lines) if l.strip().startswith(after_line)]
        self.assertEqual(len(idx), 1, after_line)
        lines.insert(idx[0] if before else idx[0] + 1, code)
        with open(path, "wb") as f:
            f.write("\n".join(lines).encode("ascii"))

    def update_source(self, rel, data):
        files = dict(SAMPLE)
        files[rel] = data
        self.make_source(files)
        return files

    def test_case3_clean_install_in_empty_target(self):
        self.make_source()
        backup = os.path.join(self.tmp, "respaldo")
        out, err = self.install_ok("-BackupDir", backup)
        for rel, data in SAMPLE.items():
            self.assertEqual(read(self.target, rel), data)
        self.assert_state(5)
        self.assertFalse(os.path.exists(backup))
        self.assertEqual(self.leftover_temps(), [])
        self.assertEqual(sorted(os.listdir(self.tmp)), ["destino", "home", "origen"])

    def test_case3_missing_intermediate_folders_are_created(self):
        self.make_source()
        write(self.target, "settings.json", b"{}")
        self.install_ok()
        self.assertEqual(read(self.target, "docs/agentes.md"), SAMPLE["docs/agentes.md"])
        self.assertEqual(read(self.target, "settings.json"), b"{}")

    def test_hook_is_copied_first_and_final_message(self):
        self.make_source()
        out, err = self.install_ok()
        copied = [l.split(": ", 1)[1].strip() for l in out.splitlines() if l.startswith("Copiado: ")]
        self.assertEqual(copied[0], "hooks/agent_guard.py")
        self.assertEqual(sorted(copied), sorted(SAMPLE))
        self.assertIn("reinicia las sesiones de Claude Code", out)
        self.assertIn("no hay sincronizacion automatica", out)
        self.assertIn("settings.json", out)
        self.assertNotIn("sincronizado", out.lower())

    def test_hook_first_also_on_update(self):
        self.make_source()
        self.preinstall()
        files = dict(SAMPLE)
        files["agents/alfa.md"] = b"alfa 2\n"
        files["hooks/agent_guard.py"] = b"print('guard 2')\n"
        self.make_source(files)
        out, err = self.install_ok("-BackupDir", os.path.join(self.tmp, "respaldo"))
        copied = [l.split(": ", 1)[1].strip() for l in out.splitlines() if l.startswith("Copiado: ")]
        self.assertEqual(copied, ["hooks/agent_guard.py", "agents/alfa.md"])

    def test_case4_update_creates_verifiable_backup(self):
        self.make_source()
        self.preinstall()
        old_state = read(self.target, "synclayer-manifest.json")
        self.update_source("agents/alfa.md", b"alfa nueva\n")
        backup = os.path.join(self.tmp, "mi respaldo")
        out, err = self.install_ok("-BackupDir", backup)
        self.assertEqual(read(self.target, "agents/alfa.md"), b"alfa nueva\n")
        self.assertEqual(read(backup, "agents/alfa.md"), SAMPLE["agents/alfa.md"])
        self.assertEqual(read(backup, "synclayer-manifest.json"), old_state)
        # solo lo que cambia: beta, reglas, hook y docs no se respaldan
        saved = sorted(os.path.relpath(os.path.join(d, f), backup).replace("\\", "/")
                       for d, _s, fs in os.walk(backup) for f in fs)
        self.assertEqual(saved, ["agents/alfa.md", "synclayer-manifest.json"])
        self.assertEqual(self.states(out)["agents/alfa.md"], "ACTUALIZAR")
        self.assert_state(5)
        self.assertIn(backup, out)
        self.assertEqual(self.leftover_temps(), [])

    def test_case4_default_backup_dir_is_created_next_to_target(self):
        self.make_source()
        self.preinstall()
        self.update_source("agents/alfa.md", b"alfa nueva\n")
        self.install_ok()
        backups = [n for n in os.listdir(self.tmp) if n.startswith("destino-backup-")]
        self.assertEqual(len(backups), 1, os.listdir(self.tmp))
        self.assertEqual(read(os.path.join(self.tmp, backups[0]), "agents/alfa.md"),
                         SAMPLE["agents/alfa.md"])

    def test_case5_foreign_files_untouched(self):
        self.make_source()
        foreign = {"hooks/otro-statusline.ps1": b"ajeno", "agents/ajeno.md": b"ajeno md",
                   "settings.json": b"{}", "CLAUDE.md": b"mio"}
        for rel, data in foreign.items():
            write(self.target, rel, data)
        before = {rel: os.stat(os.path.join(self.target, *rel.split("/"))).st_mtime_ns for rel in foreign}
        self.install_ok()
        self.update_source("agents/alfa.md", b"alfa nueva\n")
        backup = os.path.join(self.tmp, "respaldo")
        self.install_ok("-BackupDir", backup)
        for rel, data in foreign.items():
            p = os.path.join(self.target, *rel.split("/"))
            self.assertEqual(read(self.target, rel), data)
            self.assertEqual(os.stat(p).st_mtime_ns, before[rel])
            self.assertFalse(os.path.exists(os.path.join(backup, *rel.split("/"))))

    def assert_quiet_when_nothing_written(self, out):
        for text in ("Respaldo", "Verificado", "Recordatorio", "reinicia"):
            self.assertNotIn(text, out)

    def test_case7_rerun_is_idempotent(self):
        self.make_source()
        self.install_ok()
        snap = snapshot(self.target)
        listing = sorted(os.listdir(self.tmp))
        out, err = self.install_ok()
        self.assertEqual(set(self.states(out).values()), {"IGUAL"})
        self.assertEqual(snapshot(self.target), snap)
        self.assertEqual(sorted(os.listdir(self.tmp)), listing)
        self.assertIn("escritos=0", out)
        self.assert_quiet_when_nothing_written(out)

    def test_case8_paths_with_spaces_real_run(self):
        self.make_source()
        self.assertIn(" ", self.target)
        self.install_ok("-BackupDir", os.path.join(self.tmp, "mi respaldo"))
        self.assertEqual(read(self.target, "agents/alfa.md"), SAMPLE["agents/alfa.md"])

    def test_case12_identical_without_state_writes_only_state(self):
        self.make_source()
        for rel, data in SAMPLE.items():
            write(self.target, rel, data)
        before = {rel: os.stat(os.path.join(self.target, *rel.split("/"))).st_mtime_ns for rel in SAMPLE}
        out, err = self.install_ok()
        self.assertEqual(set(self.states(out).values()), {"IGUAL"})
        self.assert_state(5)
        for rel in SAMPLE:
            self.assertEqual(os.stat(os.path.join(self.target, *rel.split("/"))).st_mtime_ns, before[rel])
        self.assertEqual(sorted(os.listdir(self.tmp)), ["destino", "home", "origen"])
        self.assert_quiet_when_nothing_written(out)

    def test_case13_crlf_source_writes_lf_bytes(self):
        self.make_source(crlf=True)
        self.assertIn(b"\r\n", read(self.src, "agents/alfa.md"))
        self.install_ok()
        for rel, data in SAMPLE.items():
            self.assertEqual(read(self.target, rel), data)
            self.assertNotIn(b"\r", read(self.target, rel))

    def test_case13_crlf_destination_is_igual_and_not_rewritten(self):
        self.make_source()
        for rel, data in SAMPLE.items():
            write(self.target, rel, data.replace(b"\n", b"\r\n"))
        self.install_ok()
        self.assertIn(b"\r\n", read(self.target, "agents/alfa.md"))

    def test_case17_existing_backup_is_not_overwritten_exit1(self):
        self.make_source()
        self.preinstall()
        self.update_source("agents/alfa.md", b"alfa nueva\n")
        backup = os.path.join(self.tmp, "respaldo")
        write(backup, "agents/alfa.md", b"respaldo anterior")
        before_t, before_b = snapshot(self.target), snapshot(backup)
        for mode in (["-DryRun"], []):
            with self.subTest(mode=mode):
                code, out, err = self.run_install(*(mode + ["-BackupDir", backup]))
                self.assertEqual(code, 1, out + err)
                self.assertIn("ya existe el respaldo", err)
                self.assertIn("-BackupDir", err)
                self.assertEqual(snapshot(backup), before_b)
                self.assertEqual(snapshot(self.target), before_t)

    def test_backup_dir_that_is_a_file_exit1_in_both_modes(self):
        self.make_source()
        self.preinstall()
        self.update_source("agents/alfa.md", b"alfa nueva\n")
        backup = os.path.join(self.tmp, "respaldo")
        write(self.tmp, "respaldo", b"soy un archivo")
        before = snapshot(self.target)
        for mode in (["-DryRun"], []):
            with self.subTest(mode=mode):
                code, out, err = self.run_install(*(mode + ["-BackupDir", backup]))
                self.assertEqual(code, 1, out + err)
                self.assertEqual(snapshot(self.target), before)

    def test_case18_real_repo_as_source_real_run(self):
        raw = read(ROOT, "install-manifest.json")
        write(self.src, "install-manifest.json", raw)
        for entry in json.loads(raw)["files"]:
            write(self.src, entry["path"], read(ROOT, entry["path"]))
        self.install_ok()
        got = sorted(os.path.relpath(os.path.join(d, f), self.target).replace("\\", "/")
                     for d, _s, fs in os.walk(self.target) for f in fs)
        want = sorted([e["path"] for e in json.loads(raw)["files"]] + ["synclayer-manifest.json", "synclayer-source.json"])
        self.assertEqual(got, want)
        self.assertEqual(len(want), mr.INSTALLED_TREE)
        self.assertFalse(os.path.exists(os.path.join(self.target, "docs", "brand")))
        self.assertFalse(os.path.exists(os.path.join(self.target, "tests")))
        for entry in json.loads(raw)["files"]:
            self.assertEqual(bm.canonical_sha256(read(self.target, entry["path"])), entry["sha256"])
        self.assert_state(5)
        state = json.loads(read(self.target, "synclayer-manifest.json"))
        self.assertEqual(state["schema"], 2)
        self.assertEqual({f["level"] for f in state["files"]}, {5})
        self.assertTrue(all(f["written"] == f["sha256"] for f in state["files"]))

    def test_real_run_altered_source_exit2_writes_nothing(self):
        self.make_source()
        write(self.src, "agents/beta.md", b"alterado\n")
        code, out, err = self.run_install("-BackupDir", os.path.join(self.tmp, "respaldo"))
        self.assertEqual(code, 2, out + err)
        self.assertIn("agents/beta.md", err)
        self.assertEqual(sorted(os.listdir(self.tmp)), ["home", "origen"])

    def test_real_run_modified_without_force_exit3_writes_nothing(self):
        self.make_source()
        self.preinstall()
        self.update_source("agents/alfa.md", b"alfa nueva\n")
        write(self.target, "agents/beta.md", b"editado a mano\n")
        before = snapshot(self.target)
        backup = os.path.join(self.tmp, "respaldo")
        code, out, err = self.run_install("-BackupDir", backup)
        self.assertEqual(code, 3, out + err)
        self.assertEqual(snapshot(self.target), before)
        self.assertFalse(os.path.exists(backup))

    def test_written_bytes_are_the_verified_ones_not_a_reread(self):
        # Tras verificar el origen se cambia el archivo en disco; el destino debe tener lo verificado.
        self.make_source()
        evil = os.path.join(self.src, "agents", "alfa.md").replace("'", "''")
        self.patch_script("# Paso 3:", "[System.IO.File]::WriteAllBytes('%s', [byte[]]@(88,88))" % evil)
        self.install_ok()
        self.assertEqual(read(self.src, "agents/alfa.md"), b"XX")
        self.assertEqual(read(self.target, "agents/alfa.md"), SAMPLE["agents/alfa.md"])

    def test_verification_detects_corrupted_file_exit4(self):
        self.make_source()
        victim = os.path.join(self.target, "rules", "agentes.md").replace("'", "''")
        self.patch_script("# Paso 8:", "[System.IO.File]::WriteAllBytes('%s', [byte[]]@(65))" % victim)
        code, out, err = self.run_install()
        self.assertEqual(code, 4, out + err)
        self.assertIn("la verificacion posterior fallo", err)
        self.assertIn("rules/agentes.md", err)
        self.assertIn("Escrito hasta ahora", err)
        self.assertFalse(os.path.exists(os.path.join(self.target, "synclayer-manifest.json")))
        self.assertEqual(self.leftover_temps(), [])

    def make_readonly(self, rel):
        path = os.path.join(self.target, *rel.split("/"))
        os.chmod(path, stat.S_IREAD)
        self.addCleanup(os.chmod, path, stat.S_IWRITE | stat.S_IREAD)

    def inject_readonly_at_step7(self, rel):
        """Simula un destino que se vuelve de solo lectura DESPUES de clasificar (fallo solo al escribir)."""
        path = os.path.join(self.target, *rel.split("/"))
        self.addCleanup(lambda: os.path.exists(path) and os.chmod(path, stat.S_IWRITE | stat.S_IREAD))
        self.patch_script("# Paso 7:", "[System.IO.File]::SetAttributes('%s', [System.IO.FileAttributes]::ReadOnly)"
                          % path.replace("'", "''"))

    @unittest.skipUnless(os.name == "nt", "el atributo de solo lectura bloquea el reemplazo solo en Windows")
    def test_copy_failure_mid_run_exit4_keeps_backup_and_hook_intact(self):
        self.make_source()
        self.preinstall()
        files = dict(SAMPLE)
        files["agents/alfa.md"] = b"alfa 2\n"
        files["agents/beta.md"] = b"beta 2\n"
        files["hooks/agent_guard.py"] = b"print('guard 2')\n"
        self.make_source(files)
        self.inject_readonly_at_step7("agents/beta.md")   # bloquea el reemplazo de beta
        backup = os.path.join(self.tmp, "respaldo")
        old_state = read(self.target, "synclayer-manifest.json")
        code, out, err = self.run_install("-BackupDir", backup)
        self.assertEqual(code, 4, out + err)
        self.assertNotIn("\\u000d", err)
        self.assertIn("agents/beta.md", err)
        self.assertIn(backup, err)
        # el hook va primero y quedo completo y verificado
        self.assertEqual(read(self.target, "hooks/agent_guard.py"), files["hooks/agent_guard.py"])
        self.assertIn("hooks/agent_guard.py", err.split("Escrito hasta ahora")[1])
        # lo que no se pudo escribir conserva su version anterior; el respaldo la tiene
        self.assertEqual(read(self.target, "agents/beta.md"), SAMPLE["agents/beta.md"])
        self.assertEqual(read(backup, "agents/beta.md"), SAMPLE["agents/beta.md"])
        self.assertEqual(read(backup, "hooks/agent_guard.py"), SAMPLE["hooks/agent_guard.py"])
        # el estado viejo sigue y no queda ningun temporal
        self.assertEqual(read(self.target, "synclayer-manifest.json"), old_state)
        self.assertEqual(self.leftover_temps(), [])
        # cada archivo del destino es la version vieja o la nueva, nunca una intermedia
        for rel, data in files.items():
            self.assertIn(read(self.target, rel), (data, SAMPLE.get(rel)))

    @unittest.skipUnless(os.name == "nt", "el atributo de solo lectura bloquea el reemplazo solo en Windows")
    def test_hook_copy_failure_writes_no_agent(self):
        self.make_source()
        self.preinstall()
        files = dict(SAMPLE)
        files["agents/alfa.md"] = b"alfa 2\n"
        files["hooks/agent_guard.py"] = b"print('guard 2')\n"
        self.make_source(files)
        self.inject_readonly_at_step7("hooks/agent_guard.py")
        code, out, err = self.run_install("-BackupDir", os.path.join(self.tmp, "respaldo"))
        self.assertEqual(code, 4, out + err)
        self.assertIn("No se escribio ningun archivo del destino", err)
        self.assertEqual(read(self.target, "hooks/agent_guard.py"), SAMPLE["hooks/agent_guard.py"])
        self.assertEqual(read(self.target, "agents/alfa.md"), SAMPLE["agents/alfa.md"])
        self.assertEqual(self.leftover_temps(), [])

    def test_force_overwrites_modified_with_backup(self):
        self.make_source()
        write(self.target, "agents/beta.md", b"editado a mano\n")
        backup = os.path.join(self.tmp, "respaldo")
        self.install_ok("-Force", "-BackupDir", backup)
        self.assertEqual(read(backup, "agents/beta.md"), b"editado a mano\n")
        self.assertEqual(read(self.target, "agents/beta.md"), SAMPLE["agents/beta.md"])

    def test_orphan_is_kept_after_real_install(self):
        self.make_source()
        old = dict(SAMPLE)
        old["agents/viejo.md"] = b"de una version anterior\n"
        self.write_state(old)
        for rel, data in old.items():
            write(self.target, rel, data)
        out, err = self.install_ok("-BackupDir", os.path.join(self.tmp, "respaldo"))
        self.assertEqual(self.states(out)["agents/viejo.md"], "HUERFANO")
        self.assertEqual(read(self.target, "agents/viejo.md"), b"de una version anterior\n")

    # --- Fase 3, T2: estado con esquema 2 (hash del origen, written y level) y migracion del esquema 1 ---

    STATE = "synclayer-manifest.json"

    def sha(self, data):
        return bm.canonical_sha256(data)

    def test_t2_case6_state_bytes_are_the_python_serialization(self):
        # Caso 6: los bytes del estado de PowerShell son los de json.dumps(indent=2) de Python.
        self.make_source()
        self.install_ok()
        raw = read(self.target, self.STATE)
        self.assertEqual(raw, lr.state_for(read(self.src, "install-manifest.json"), None, 5))
        self.assertTrue(raw.isascii())
        self.assertNotIn(b"\r", raw)
        self.assertTrue(raw.endswith(b"}\n"))
        self.assertFalse(raw.endswith(b"\n\n"))
        self.assertFalse(raw.startswith(b"\xef\xbb\xbf"))
        # independiente de state_for: releer el JSON y volver a serializarlo da los mismos bytes
        data = json.loads(raw)
        self.assertEqual((json.dumps(data, indent=2, ensure_ascii=True) + "\n").encode("ascii"), raw)
        self.assertEqual(list(data), ["schema", "algorithm", "eol", "files"])
        self.assertEqual(data["schema"], 2)
        self.assertEqual([list(f) for f in data["files"]], [["path", "sha256", "written", "level"]] * len(SAMPLE))
        self.assertEqual([f["path"] for f in data["files"]], sorted(SAMPLE))
        for f in data["files"]:
            self.assertEqual(f["written"], f["sha256"])
            self.assertEqual(f["level"], 5)
            self.assertIs(type(f["level"]), int)

    def test_t2_case6_state_with_crlf_source_is_still_lf(self):
        self.make_source(crlf=True)
        self.install_ok()
        self.assert_state(5)
        self.assertNotIn(b"\r", read(self.target, self.STATE))

    def test_t2_case7_schema1_state_intact_destination_is_igual_and_migrates(self):
        # Caso 7: estado de la Fase 1 con el destino intacto: todo IGUAL; el estado migra y el viejo va al respaldo.
        self.make_source()
        for rel, data in SAMPLE.items():
            write(self.target, rel, data)
        self.write_state(SAMPLE, schema=1)
        old_state = read(self.target, self.STATE)
        self.assertEqual(json.loads(old_state)["schema"], 1)
        before_dry = snapshot(self.target)
        listing_dry = sorted(os.listdir(self.tmp))
        code, out, err = self.run_install("-DryRun")
        self.assertEqual(code, 0, out + err)
        self.assertEqual(set(self.states(out).values()), {"IGUAL"})
        self.assertIn("Respaldo:", out)
        self.assertEqual(snapshot(self.target), before_dry)
        self.assertEqual(sorted(os.listdir(self.tmp)), listing_dry)
        self.assertEqual(read(self.target, self.STATE), old_state)
        backup = os.path.join(self.tmp, "respaldo")
        out, err = self.install_ok("-BackupDir", backup)
        self.assertEqual(set(self.states(out).values()), {"IGUAL"})
        self.assertIn("escritos=0", out)
        self.assertNotIn("Se trata como ausente", err)
        self.assert_state(5)
        self.assertEqual(read(backup, self.STATE), old_state)
        saved = sorted(os.path.relpath(os.path.join(d, f), backup).replace("\\", "/")
                       for d, _s, fs in os.walk(backup) for f in fs)
        self.assertEqual(saved, [self.STATE])
        for rel, data in SAMPLE.items():
            self.assertEqual(read(self.target, rel), data)
        # segunda corrida: ya es esquema 2, sin escrituras ni respaldo, solo IGUAL
        after = snapshot(self.target)
        backup2 = os.path.join(self.tmp, "respaldo2")
        out, err = self.install_ok("-BackupDir", backup2)
        self.assertEqual(set(self.states(out).values()), {"IGUAL"})
        self.assertEqual(snapshot(self.target), after)
        self.assertFalse(os.path.exists(backup2))
        self.assertNotIn("Estado:", out)
        self.assert_quiet_when_nothing_written(out)

    def test_t2_case8_schema1_state_with_changed_source_is_actualizar(self):
        # Caso 8: el destino coincide con el estado viejo y el origen cambio: ACTUALIZAR, como antes.
        self.make_source()
        for rel, data in SAMPLE.items():
            write(self.target, rel, data)
        self.write_state(SAMPLE, schema=1)
        old_state = read(self.target, self.STATE)
        self.update_source("agents/alfa.md", b"alfa nueva\n")
        backup = os.path.join(self.tmp, "respaldo")
        out, err = self.install_ok("-BackupDir", backup)
        st = self.states(out)
        self.assertEqual(st["agents/alfa.md"], "ACTUALIZAR")
        self.assertEqual({v for k, v in st.items() if k != "agents/alfa.md"}, {"IGUAL"})
        self.assertEqual(read(self.target, "agents/alfa.md"), b"alfa nueva\n")
        self.assertEqual(read(backup, "agents/alfa.md"), SAMPLE["agents/alfa.md"])
        self.assertEqual(read(backup, self.STATE), old_state)
        self.assert_state(5)

    def valid_old_state(self):
        """Escribe en el destino el estado esquema 2 de una instalacion anterior con alfa vieja y lo devuelve como dict."""
        old = dict(SAMPLE)
        old["agents/alfa.md"] = b"alfa vieja\n"
        self.write_state(old)
        return json.loads(read(self.target, self.STATE))

    def dump_state(self, data):
        if isinstance(data, (bytes, bytearray)):
            raw = bytes(data)
        else:
            raw = (json.dumps(data, indent=2, ensure_ascii=True) + "\n").encode("ascii")
        write(self.target, self.STATE, raw)
        return raw

    def test_t2_case9_invalid_schema2_state_is_absent_and_never_actualizar(self):
        # Caso 9: un estado esquema 2 invalido se trata como ausente: con la edicion o la version vieja en el
        # destino sale MODIFICADO (nunca ACTUALIZAR), con aviso por stderr, y el estado no se respalda ni toca.
        self.update_source("agents/alfa.md", b"alfa nueva\n")
        old = dict(SAMPLE)
        old["agents/alfa.md"] = b"alfa vieja\n"

        def entry(d, rel="agents/alfa.md"):
            return next(f for f in d["files"] if f["path"] == rel)

        def top(key, value):
            def mut(d):
                d[key] = value
            return mut

        def field(key, value):
            def mut(d):
                entry(d)[key] = value
            return mut

        def drop(key):
            def mut(d):
                del entry(d)[key]
            return mut

        def extra_top(d):
            d["extra"] = 1

        def extra_entry(d):
            entry(d)["extra"] = 1

        def unicode_key(d):
            d["claveé"] = 1

        def bad_path(d):
            entry(d)["path"] = "settings.json"

        def dup_path(d):
            d["files"].append(dict(entry(d)))

        def empty_files(d):
            d["files"] = []

        def upper_written(d):
            entry(d)["written"] = entry(d)["written"].upper()

        def rename_key(owner, old_key, new_key):
            def mut(d):
                target = d if owner == "top" else entry(d)
                items = list(target.items())
                target.clear()
                for k, v in items:
                    target[new_key if k == old_key else k] = v
            return mut

        variants = {
            "clave eol con NUL": rename_key("top", "eol", "eol\u0000"),
            "clave written con NUL": rename_key("entry", "written", "written\u0000"),
            "clave level con NUL": rename_key("entry", "level", "level\u0000"),
            "clave schema con NUL": rename_key("top", "schema", "schema\u0000"),
            "algorithm con guion blando": top("algorithm", "sha\u00ad256"),
            "algorithm con NUL": top("algorithm", "sha256\u0000"),
            "eol con NUL": top("eol", "lf\u0000"),
            "eol con guion blando": top("eol", "l\u00adf"),
            "level 6": field("level", 6),
            "written de 65 caracteres": field("written", "a" * 65),
            "written no hexadecimal": field("written", "z" * 64),
            "written en mayusculas": upper_written,
            "written corto": field("written", "abc"),
            "written numero": field("written", 5),
            "written null": field("written", None),
            "sin written": drop("written"),
            "level 9": field("level", 9),
            "level 0": field("level", 0),
            "level texto": field("level", "5"),
            "level decimal": field("level", 5.0),
            "level booleano": field("level", True),
            "level null": field("level", None),
            "sin level": drop("level"),
            "schema 3": top("schema", 3),
            "schema 0": top("schema", 0),
            "schema texto": top("schema", "2"),
            "schema decimal": top("schema", 2.0),
            "algorithm md5": top("algorithm", "md5"),
            "eol crlf": top("eol", "crlf"),
            "clave de mas en la raiz": extra_top,
            "clave de mas en una entrada": extra_entry,
            "clave no ASCII": unicode_key,
            "ruta fuera de la lista": bad_path,
            "ruta duplicada": dup_path,
            "files vacio": empty_files,
        }
        for name, mutate in variants.items():
            with self.subTest(case=name):
                shutil.rmtree(self.target, ignore_errors=True)
                for rel, data in old.items():
                    write(self.target, rel, data)
                data = self.valid_old_state()
                mutate(data)
                raw = self.dump_state(data)
                before = snapshot(self.target)
                code, out, err = self.run_install("-DryRun")
                self.assertEqual(code, 3, out + err)
                self.assertEqual(self.states(out)["agents/alfa.md"], "MODIFICADO")
                self.assertNotIn("ACTUALIZAR", set(self.states(out).values()))
                self.assert_clean_unreadable_warning(err)
                self.assertEqual(snapshot(self.target), before)
                self.assertEqual(read(self.target, self.STATE), raw)
                if name == "clave no ASCII":
                    self.assertIn("\\u00e9", err)

    def test_t2_case9_control_valid_schema2_state_gives_actualizar(self):
        # Control de la prueba anterior: sin el campo invalido, el mismo estado da ACTUALIZAR.
        self.make_source()
        self.update_source("agents/alfa.md", b"alfa nueva\n")
        old = dict(SAMPLE)
        old["agents/alfa.md"] = b"alfa vieja\n"
        for rel, data in old.items():
            write(self.target, rel, data)
        self.write_state(old)
        code, out, err = self.run_install("-DryRun")
        self.assertEqual(code, 0, out + err)
        self.assertEqual(self.states(out)["agents/alfa.md"], "ACTUALIZAR")
        self.assertEqual(err, "")

    def test_t2_case9_oversized_state_is_absent(self):
        self.make_source()
        self.update_source("agents/alfa.md", b"alfa nueva\n")
        old = dict(SAMPLE)
        old["agents/alfa.md"] = b"alfa vieja\n"
        for rel, data in old.items():
            write(self.target, rel, data)
        self.write_state(old)
        raw = read(self.target, self.STATE) + b" " * 1100000
        write(self.target, self.STATE, raw)
        code, out, err = self.run_install("-DryRun")
        self.assertEqual(code, 3, out + err)
        self.assertEqual(self.states(out)["agents/alfa.md"], "MODIFICADO")
        self.assert_clean_unreadable_warning(err)

    def test_t2_case9_state_size_limit_is_exact(self):
        # 1048576 bytes validos se leen (ACTUALIZAR); un byte mas, estado ausente (MODIFICADO).
        self.update_source("agents/alfa.md", b"alfa nueva" + bytes([10]))
        old = dict(SAMPLE)
        old["agents/alfa.md"] = b"alfa vieja" + bytes([10])
        for extra, expected, code_expected in ((0, "ACTUALIZAR", 0), (1, "MODIFICADO", 3)):
            with self.subTest(extra=extra):
                shutil.rmtree(self.target, ignore_errors=True)
                for rel, data in old.items():
                    write(self.target, rel, data)
                self.write_state(old)
                raw = read(self.target, self.STATE)
                raw += b" " * (1048576 + extra - len(raw))
                self.assertEqual(len(raw), 1048576 + extra)
                write(self.target, self.STATE, raw)
                code, out, err = self.run_install("-DryRun")
                self.assertEqual(code, code_expected, out + err)
                self.assertEqual(self.states(out)["agents/alfa.md"], expected)

    def test_t2_install_manifest_algorithm_is_compared_ordinally(self):
        # Read-Manifest: algorithm con guion blando o NUL no es sha256.
        self.make_source()
        good = json.loads(read(self.src, "install-manifest.json"))
        for name, value in (("guion blando", "sha\u00ad256"), ("NUL", "sha256\u0000")):
            with self.subTest(case=name):
                write(self.src, "install-manifest.json", json.dumps(dict(good, algorithm=value)).encode("ascii"))
                code, out, err = self.run_install("-DryRun")
                self.assertEqual(code, 1, out + err)
                self.assertIn("algorithm debe ser sha256", err)
                self.assertFalse(os.path.exists(self.target))

    def test_t2_case9_invalid_state_real_run_is_replaced_without_backup(self):
        # No se respalda un estado no reconocido; con -Force el estado se reescribe en esquema 2.
        for name, mutate in (("schema 3", lambda d: d.update(schema=3)),
                             ("written invalido", lambda d: d["files"][0].update(written="XYZ"))):
            with self.subTest(case=name):
                shutil.rmtree(self.target, ignore_errors=True)
                self.make_source()
                for rel, data in SAMPLE.items():
                    write(self.target, rel, data)
                data = self.valid_old_state()
                write(self.target, "agents/alfa.md", SAMPLE["agents/alfa.md"])
                mutate(data)
                self.dump_state(data)
                backup = os.path.join(self.tmp, "respaldo")
                code, out, err = self.run_install("-Force", "-BackupDir", backup)
                self.assertEqual(code, 0, out + err)
                self.assertEqual(set(self.states(out).values()), {"IGUAL"})
                self.assert_clean_unreadable_warning(err)
                self.assert_state(5)
                self.assertFalse(os.path.exists(backup))

    def test_t2_case10_orphan_with_schema2_state_is_reported_and_kept(self):
        # Caso 10: una ruta del estado esquema 2 que ya no esta en el manifiesto es HUERFANO: se informa y no se borra.
        self.make_source()
        old = dict(SAMPLE)
        old["agents/viejo.md"] = b"de una version anterior\n"
        self.write_state(old)
        for rel, data in old.items():
            write(self.target, rel, data)
        before = snapshot(self.target)
        code, out, err = self.run_install("-DryRun")
        self.assertEqual(code, 0, out + err)
        self.assertEqual(self.states(out)["agents/viejo.md"], "HUERFANO")
        self.assertEqual(snapshot(self.target), before)
        out, err = self.install_ok("-BackupDir", os.path.join(self.tmp, "respaldo"))
        self.assertEqual(self.states(out)["agents/viejo.md"], "HUERFANO")
        self.assertIn("nota:", out)
        self.assertEqual(read(self.target, "agents/viejo.md"), b"de una version anterior\n")
        self.assert_state(5)
        self.assertNotIn("viejo", read(self.target, self.STATE).decode("ascii"))

    def test_t2_case11_rerun_leaves_state_untouched_and_makes_no_backup(self):
        # Caso 11: reejecucion idempotente: el estado no se reescribe (bytes y mtime) y no hay respaldo.
        self.make_source()
        self.install_ok()
        state_path = os.path.join(self.target, self.STATE)
        raw, mtime = read(self.target, self.STATE), os.stat(state_path).st_mtime_ns
        listing = sorted(os.listdir(self.tmp))
        for _ in range(2):
            out, err = self.install_ok()
            self.assertEqual(set(self.states(out).values()), {"IGUAL"})
            self.assertNotIn("Estado:", out)
            self.assertEqual(read(self.target, self.STATE), raw)
            self.assertEqual(os.stat(state_path).st_mtime_ns, mtime)
            self.assertEqual(sorted(os.listdir(self.tmp)), listing)
            self.assertNotIn("Se trata como ausente", err)

    def test_t2_written_is_what_classifies_not_the_source_hash(self):
        # El destino se compara con `written` de la instalacion previa. Con written distinto de sha256:
        # destino = written -> ACTUALIZAR; destino = sha256 viejo (no written) -> MODIFICADO.
        self.make_source()
        written_bytes = b"alfa como la dejo la instalacion\n"
        other = b"alfa de otro origen\n"
        for label, dest_bytes, state_src, expected in (
                ("destino = written", written_bytes, SAMPLE["agents/alfa.md"], "ACTUALIZAR"),
                ("destino = hash del origen previo", other, other, "MODIFICADO")):
            with self.subTest(case=label):
                shutil.rmtree(self.target, ignore_errors=True)
                for rel, data in SAMPLE.items():
                    write(self.target, rel, data)
                write(self.target, "agents/alfa.md", dest_bytes)
                # el origen cambio: el destino ya no coincide con el origen de hoy
                old = dict(SAMPLE)
                old["agents/alfa.md"] = state_src
                self.write_state(old, written={"agents/alfa.md": self.sha(written_bytes)})
                code, out, err = self.run_install("-DryRun", "-Force")
                self.assertEqual(code, 0, out + err)
                self.assertEqual(self.states(out)["agents/alfa.md"], expected)

    def test_t2_actualizar_with_written_overwrites_with_backup_and_records_state(self):
        self.make_source()
        written_bytes = b"alfa como la dejo la instalacion\n"
        for rel, data in SAMPLE.items():
            write(self.target, rel, data)
        write(self.target, "agents/alfa.md", written_bytes)
        self.write_state(SAMPLE, written={"agents/alfa.md": self.sha(written_bytes)})
        backup = os.path.join(self.tmp, "respaldo")
        out, err = self.install_ok("-BackupDir", backup)
        self.assertEqual(self.states(out)["agents/alfa.md"], "ACTUALIZAR")
        self.assertEqual(read(backup, "agents/alfa.md"), written_bytes)
        self.assertEqual(read(self.target, "agents/alfa.md"), SAMPLE["agents/alfa.md"])
        self.assert_state(5)

    def test_t2_manual_edit_is_modified_exit3_never_actualizar(self):
        # Edicion a mano del destino con un estado esquema 2 valido: MODIFICADO y exit 3 sin -Force,
        # con o sin cambio de origen; nada se escribe.
        for changed_source in (False, True):
            with self.subTest(changed_source=changed_source):
                shutil.rmtree(self.target, ignore_errors=True)
                self.make_source()
                self.preinstall()
                if changed_source:
                    self.update_source("agents/alfa.md", b"alfa nueva\n")
                write(self.target, "agents/alfa.md", b"editado a mano\n")
                before = snapshot(self.target)
                for mode in (["-DryRun"], []):
                    code, out, err = self.run_install(*(mode + ["-BackupDir", os.path.join(self.tmp, "respaldo")]))
                    self.assertEqual(code, 3, out + err)
                    self.assertEqual(self.states(out)["agents/alfa.md"], "MODIFICADO")
                    self.assertNotIn("ACTUALIZAR", set(self.states(out).values()))
                    self.assertEqual(snapshot(self.target), before)
                    self.assertFalse(os.path.exists(os.path.join(self.tmp, "respaldo")))

    def test_t2_schema1_state_with_manual_edit_is_modified(self):
        self.make_source()
        for rel, data in SAMPLE.items():
            write(self.target, rel, data)
        self.write_state(SAMPLE, schema=1)
        write(self.target, "agents/beta.md", b"editado a mano\n")
        code, out, err = self.run_install("-DryRun")
        self.assertEqual(code, 3, out + err)
        self.assertEqual(self.states(out)["agents/beta.md"], "MODIFICADO")

    def test_t2_state_never_prints_unsafe_text_from_a_hostile_state(self):
        # El estado es entrada no confiable: una ruta o clave hostil no llega cruda a stdout ni a stderr.
        self.make_source()
        for rel, data in SAMPLE.items():
            write(self.target, rel, data)
        data = self.valid_old_state()
        write(self.target, "agents/alfa.md", SAMPLE["agents/alfa.md"])
        data["files"][0]["path"] = "agents/a‐b.md"
        self.dump_state(data)
        code, out, err = self.run_install("-DryRun")
        self.assertEqual(code, 0, out + err)
        self.assertTrue(err.isascii() and out.isascii(), repr(out + err))
        self.assertIn("\\u2010", err)
        self.assertNotIn("a‐b", out + err)

    # --- T5: cambios locales y -Force ---

    def test_t5_mixed_modified_and_update_without_force_writes_neither(self):
        self.make_source()
        self.preinstall()
        files = dict(SAMPLE)
        files["agents/alfa.md"] = b"alfa 2\n"          # ACTUALIZAR
        files["agents/beta.md"] = b"beta 2\n"          # el destino se edita a mano: MODIFICADO
        self.make_source(files)
        write(self.target, "agents/beta.md", b"editado a mano\n")
        before = snapshot(self.target)
        backup = os.path.join(self.tmp, "respaldo")
        code, out, err = self.run_install("-BackupDir", backup)
        self.assertEqual(code, 3, out + err)
        self.assertEqual(self.states(out)["agents/alfa.md"], "ACTUALIZAR")
        self.assertEqual(self.states(out)["agents/beta.md"], "MODIFICADO")
        self.assertIn("agents/beta.md", err)
        self.assertEqual(snapshot(self.target), before)
        self.assertFalse(os.path.exists(backup))
        self.assertEqual(self.leftover_temps(), [])

    def test_t5_force_backs_up_local_version_and_overwrites(self):
        self.make_source()
        self.preinstall()
        files = dict(SAMPLE)
        files["agents/alfa.md"] = b"alfa 2\n"
        self.make_source(files)
        write(self.target, "agents/beta.md", b"editado a mano\r\ncon CR\r\n")
        backup = os.path.join(self.tmp, "respaldo")
        out, err = self.install_ok("-Force", "-BackupDir", backup)
        self.assertEqual(self.states(out)["agents/beta.md"], "MODIFICADO")
        # la version local queda tal cual en el respaldo (bytes originales)
        self.assertEqual(read(backup, "agents/beta.md"), b"editado a mano\r\ncon CR\r\n")
        for rel, data in files.items():
            self.assertEqual(read(self.target, rel), data)
        self.assert_state(5)
        self.assertIn("Recordatorio", out)
        self.assertEqual(self.leftover_temps(), [])

    def test_t5_case11_real_run_existing_without_state_modified_exit3(self):
        self.make_source()
        write(self.target, "agents/alfa.md", b"distinto\n")
        before = snapshot(self.target)
        backup = os.path.join(self.tmp, "respaldo")
        code, out, err = self.run_install("-BackupDir", backup)
        self.assertEqual(code, 3, out + err)
        self.assertEqual(snapshot(self.target), before)
        self.assertFalse(os.path.exists(backup))

    def test_t5_case16_orphan_real_run_kept_and_reported(self):
        self.make_source()
        old = dict(SAMPLE)
        old["agents/viejo.md"] = b"de una version anterior\n"
        self.write_state(old)
        for rel, data in old.items():
            write(self.target, rel, data)
        out, err = self.install_ok("-BackupDir", os.path.join(self.tmp, "respaldo"))
        self.assertEqual(self.states(out)["agents/viejo.md"], "HUERFANO")
        self.assertEqual(read(self.target, "agents/viejo.md"), b"de una version anterior\n")
        self.assert_state(5)

    # --- T5: estado previo ilegible: tratado como ausente, sin hash ni respaldo, con aviso por stderr ---

    def assert_clean_unreadable_warning(self, err):
        self.assertIn("aviso", err)
        self.assertIn("Se trata como ausente", err)
        self.assertNotIn("Exception", err)
        self.assertNotIn("At line", err)
        self.assertTrue(err.isascii(), repr(err))
        self.assertNotIn("\\u000d", err)

    def test_t5_corrupt_state_all_equal_real_run_replaces_state_no_backup(self):
        for extra in ([], ["-Force"]):
            with self.subTest(extra=extra):
                shutil.rmtree(self.target, ignore_errors=True)
                self.make_source()
                for rel, data in SAMPLE.items():
                    write(self.target, rel, data)
                write(self.target, "synclayer-manifest.json", b"{no es json")
                backup = os.path.join(self.tmp, "respaldo")
                code, out, err = self.run_install(*(extra + ["-BackupDir", backup]))
                self.assertEqual(code, 0, out + err)
                self.assert_clean_unreadable_warning(err)
                self.assert_state(5)
                self.assertFalse(os.path.exists(backup))      # un estado invalido no se respalda
                self.assertNotIn("Respaldo", out)

    def test_t5_corrupt_state_with_modified_needs_force_and_state_not_in_backup(self):
        self.make_source()
        write(self.target, "synclayer-manifest.json", b"{no es json")
        write(self.target, "agents/alfa.md", b"editado\n")
        backup = os.path.join(self.tmp, "respaldo")
        code, out, err = self.run_install("-BackupDir", backup)
        self.assertEqual(code, 3, out + err)
        self.assert_clean_unreadable_warning(err)
        self.assertEqual(read(self.target, "synclayer-manifest.json"), b"{no es json")
        out, err = self.install_ok("-Force", "-BackupDir", backup)
        self.assertEqual(read(backup, "agents/alfa.md"), b"editado\n")
        self.assertFalse(os.path.exists(os.path.join(backup, "synclayer-manifest.json")))

    def lock_file(self, path, access, share):
        """Abre el archivo con acceso/uso compartido dados (Win32) y lo mantiene abierto hasta el final de la prueba."""
        import ctypes
        from ctypes import wintypes
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.CreateFileW.restype = wintypes.HANDLE
        k32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
                                    wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
        k32.CloseHandle.argtypes = [wintypes.HANDLE]
        handle = k32.CreateFileW(path, access, share, None, 3, 0x80, None)
        if handle in (None, ctypes.c_void_p(-1).value):
            self.skipTest("no se pudo abrir %s con el bloqueo pedido" % path)
        self.addCleanup(k32.CloseHandle, handle)

    GENERIC_READ = 0x80000000
    GENERIC_WRITE = 0x40000000

    @unittest.skipUnless(os.name == "nt", "el bloqueo con FileShare 0 es de Windows")
    def test_t5_locked_state_exit1_before_writing_in_both_modes(self):
        # Un estado bloqueado se ve antes de escribir: se trata como ilegible (aviso) y, como hay que
        # reescribirlo, exit 1 en -DryRun y en la real, sin tocar nada. El exit 4 queda para fallos al escribir.
        self.make_source()
        for rel, data in SAMPLE.items():
            write(self.target, rel, data)
        state = write(self.target, "synclayer-manifest.json", read(self.src, "install-manifest.json"))
        self.lock_file(state, self.GENERIC_READ | self.GENERIC_WRITE, 0)
        backup = os.path.join(self.tmp, "respaldo")
        for extra in ([], ["-DryRun"], ["-Force"]):
            with self.subTest(extra=extra):
                code, out, err = self.run_install(*(extra + ["-BackupDir", backup]))
                self.assertEqual(code, 1, out + err)
                self.assert_clean_unreadable_warning(err)
                self.assertIn("bloqueado", err)
                self.assertIn("synclayer-manifest.json", err)
                self.assertIn("No se escribio nada", err)
                self.assertNotIn("Copiado", out)
                self.assertEqual(self.leftover_temps(), [])
                self.assertFalse(os.path.exists(backup))

    @unittest.skipUnless(os.name == "nt", "el bloqueo con FileShare 0 es de Windows")
    def test_t5_destination_file_open_without_sharing_exit1_with_context(self):
        # No se puede ni leer para clasificar: mensaje con contexto, no texto crudo de .NET.
        self.make_source()
        self.preinstall()
        self.update_source("agents/alfa.md", b"alfa 2\n")
        self.lock_file(os.path.join(self.target, "agents", "alfa.md"), self.GENERIC_READ, 0)
        for mode in (["-DryRun"], []):
            with self.subTest(mode=mode):
                code, out, err = self.run_install(*mode)
                self.assertEqual(code, 1, out + err)
                self.assertIn("no se pudo leer el destino", err)
                self.assertIn("No se escribio nada en el destino", err)
                self.assertTrue(err.isascii(), repr(err))
                self.assertNotIn("Exception", err)
        self.assertEqual(self.leftover_temps(), [])

    @unittest.skipUnless(os.name == "nt", "el bloqueo de uso compartido es de Windows")
    def test_t5_destination_file_readable_but_not_writable_by_sharing_exit1_in_both_modes(self):
        # Se puede leer (clasifica) pero otro proceso lo tiene abierto sin permitir escritura: se detecta
        # antes de escribir, exit 1 en ambos modos (no exit 4 a mitad de la copia).
        self.make_source()
        self.preinstall()
        self.update_source("agents/alfa.md", b"alfa 2\n")
        self.lock_file(os.path.join(self.target, "agents", "alfa.md"), self.GENERIC_READ, 1)
        before = snapshot(self.target)
        for mode in (["-DryRun"], []):
            with self.subTest(mode=mode):
                code, out, err = self.run_install(*mode)
                self.assertEqual(code, 1, out + err)
                self.assertIn("bloqueado", err)
                self.assertIn("alfa.md", err)
                self.assertEqual(snapshot(self.target), before)
                self.assertNotIn("Copiado", out)

    @unittest.skipUnless(os.name == "nt", "icacls es de Windows")
    def test_t5_destination_file_with_deny_write_acl_exit1_in_both_modes(self):
        self.make_source()
        self.preinstall()
        self.update_source("agents/alfa.md", b"alfa 2\n")
        path = os.path.join(self.target, "agents", "alfa.md")
        deny = subprocess.run(["icacls", path, "/deny", "*S-1-1-0:(WD,AD)"], stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if deny.returncode != 0:
            self.skipTest("icacls no pudo negar la escritura")
        self.addCleanup(subprocess.run, ["icacls", path, "/remove:d", "*S-1-1-0"],
                        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        for mode in (["-DryRun"], []):
            with self.subTest(mode=mode):
                code, out, err = self.run_install(*mode)
                self.assertEqual(code, 1, out + err)
                self.assertIn("no se puede escribir", err)
                self.assertNotIn("Copiado", out)
        self.assertEqual(read(self.target, "agents/alfa.md"), SAMPLE["agents/alfa.md"])

    def test_t5_backup_read_failure_has_context(self):
        # ReadAllBytes del original al respaldar falla (otro proceso lo abre sin compartir tras clasificar).
        self.make_source()
        self.preinstall()
        self.update_source("agents/alfa.md", b"alfa 2\n")
        victim = os.path.join(self.target, "agents", "alfa.md").replace("'", "''")
        self.patch_script("# Paso 6:", "$lockfs = [System.IO.File]::Open('%s', 'Open', 'Read', 'None')" % victim)
        code, out, err = self.run_install("-BackupDir", os.path.join(self.tmp, "respaldo"))
        self.assertEqual(code, 1, out + err)
        self.assertIn("para respaldarlo", err)
        self.assertIn("No se escribio nada en el destino", err)
        self.assertTrue(err.isascii(), repr(err))
        self.assertNotIn("Exception", err)
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "respaldo")))

    # --- T5: minor de T4 ---

    def test_t5_state_that_is_a_folder_exit1_in_both_modes(self):
        self.make_source()
        os.makedirs(os.path.join(self.target, "synclayer-manifest.json"))
        self.assert_same_exit(1, expect_err="synclayer-manifest.json")

    def test_t5_readonly_destination_exit1_in_both_modes(self):
        self.make_source()
        self.preinstall()
        self.update_source("agents/alfa.md", b"alfa 2\n")
        self.make_readonly("agents/alfa.md")
        before = snapshot(self.target)
        backup = os.path.join(self.tmp, "respaldo")
        for mode in (["-DryRun"], []):
            with self.subTest(mode=mode):
                code, out, err = self.run_install(*(mode + ["-BackupDir", backup]))
                self.assertEqual(code, 1, out + err)
                self.assertIn("solo lectura", err)
                self.assertIn("alfa.md", err)
                self.assertEqual(snapshot(self.target), before)
                self.assertFalse(os.path.exists(backup))

    def test_t5_readonly_destination_with_force_exit1(self):
        self.make_source()
        write(self.target, "agents/alfa.md", b"editado\n")
        self.make_readonly("agents/alfa.md")
        for mode in (["-DryRun"], []):
            with self.subTest(mode=mode):
                code, out, err = self.run_install(*(mode + ["-Force"]))
                self.assertEqual(code, 1, out + err)
                self.assertIn("solo lectura", err)
        self.assertEqual(read(self.target, "agents/alfa.md"), b"editado\n")

    def test_t5_readonly_state_exit1_in_both_modes(self):
        self.make_source()
        self.preinstall()
        self.update_source("agents/alfa.md", b"alfa 2\n")
        self.make_readonly("synclayer-manifest.json")
        before = snapshot(self.target)
        for mode in (["-DryRun"], []):
            with self.subTest(mode=mode):
                code, out, err = self.run_install(*mode)
                self.assertEqual(code, 1, out + err)
                self.assertIn("solo lectura", err)
                self.assertEqual(snapshot(self.target), before)

    def test_t5_readonly_file_that_is_igual_is_not_a_problem(self):
        self.make_source()
        self.preinstall()
        self.make_readonly("agents/alfa.md")
        code, out, err = self.run_install()
        self.assertEqual(code, 0, out + err)

    def test_t5_temp_with_colliding_name_is_not_deleted(self):
        # Si CreateNew falla porque el nombre ya existia, ese archivo no es nuestro: no se borra.
        self.make_source()
        path = os.path.join(self.src, "install.ps1")
        with open(path, "rb") as f:
            text = f.read().decode("ascii")
        self.assertEqual(text.count("[guid]::NewGuid().ToString('N')"), 1)
        with open(path, "wb") as f:
            f.write(text.replace("[guid]::NewGuid().ToString('N')", "'fijo'").encode("ascii"))
        foreign = write(self.target, "hooks/.synclayer-fijo.tmp", b"ajeno")
        code, out, err = self.run_install()
        self.assertEqual(code, 4, out + err)
        self.assertTrue(os.path.exists(foreign))
        self.assertEqual(read(self.target, "hooks/.synclayer-fijo.tmp"), b"ajeno")
        self.assertNotIn("\\u000d", err)

    def test_t5_error_message_with_trailing_crlf_is_trimmed_before_escaping(self):
        # Los mensajes de .NET pueden terminar en CRLF; no deben salir como \u000d\u000a.
        self.make_source()
        self.patch_script("# Paso 7:", "throw ('causa de prueba' + [char]13 + [char]10)")
        code, out, err = self.run_install()
        self.assertEqual(code, 1, out + err)
        self.assertEqual(err.strip(), "error: causa de prueba")
        self.assertNotIn("\\u000d", err)
        self.assertNotIn("\\u000a", err)

    def test_t5_update_replaces_the_file_instead_of_rewriting_in_place(self):
        # Atomicidad: un enlace duro al hook conserva el contenido viejo (Replace crea un archivo nuevo;
        # WriteAllBytes sobre el destino cambiaria tambien el enlace).
        self.make_source()
        self.preinstall()
        hook = os.path.join(self.target, "hooks", "agent_guard.py")
        link = os.path.join(self.tmp, "enlace duro")
        try:
            os.link(hook, link)
        except (OSError, NotImplementedError, AttributeError) as e:
            self.skipTest("no se pudo crear un enlace duro: %s" % e)
        files = dict(SAMPLE)
        files["hooks/agent_guard.py"] = b"print('guard 2')\n"
        self.make_source(files)
        self.install_ok("-BackupDir", os.path.join(self.tmp, "respaldo"))
        self.assertEqual(read(self.target, "hooks/agent_guard.py"), b"print('guard 2')\n")
        with open(link, "rb") as f:
            self.assertEqual(f.read(), SAMPLE["hooks/agent_guard.py"])

    def test_t5_target_notice_goes_to_stderr_in_a_real_run(self):
        self.make_source()
        out, err = self.install_ok()
        self.assertIn("aviso: -Target no es", err)
        self.assertNotIn("aviso", out)

    def test_t5_hash_check_before_backup_covers_all_items_before_the_first_backup(self):
        self.make_source()
        self.preinstall()
        files = dict(SAMPLE)
        files["hooks/agent_guard.py"] = b"print('guard 2')\n"     # primer respaldo: el hook
        files["agents/beta.md"] = b"beta 2\n"                      # segundo respaldo: beta
        self.make_source(files)
        victim = os.path.join(self.target, "agents", "beta.md").replace("'", "''")
        self.patch_script("# Paso 6:", "[System.IO.File]::WriteAllBytes('%s', [byte[]]@(66,66))" % victim)
        backup = os.path.join(self.tmp, "respaldo")
        code, out, err = self.run_install("-BackupDir", backup)
        self.assertEqual(code, 1, out + err)
        self.assertIn("cambio en el destino durante la ejecucion", err)
        self.assertFalse(os.path.exists(backup), "no debe quedar ningun respaldo parcial")
        self.assertEqual(read(self.target, "hooks/agent_guard.py"), SAMPLE["hooks/agent_guard.py"])

    def test_t5_hash_check_before_replace_detects_change_after_classification(self):
        self.make_source()
        self.preinstall()
        self.update_source("agents/alfa.md", b"alfa 2\n")
        victim = os.path.join(self.target, "agents", "alfa.md").replace("'", "''")
        self.patch_script("# Paso 7:", "[System.IO.File]::WriteAllBytes('%s', [byte[]]@(90,90))" % victim)
        code, out, err = self.run_install("-BackupDir", os.path.join(self.tmp, "respaldo"))
        self.assertEqual(code, 4, out + err)
        self.assertIn("el archivo cambio en el destino despues de clasificarlo", err)
        self.assertEqual(read(self.target, "agents/alfa.md"), b"ZZ")

    def test_t5_backup_name_collision_mentions_backupdir_without_raw_dotnet_text(self):
        self.make_source()
        self.preinstall()
        files = dict(SAMPLE)
        files["hooks/agent_guard.py"] = b"print('guard 2')\n"
        self.make_source(files)
        backup = os.path.join(self.tmp, "respaldo")
        mine = os.path.join(backup, "hooks", "agent_guard.py").replace("'", "''")
        self.patch_script("# Carpeta de respaldo ya comprobada",
                          "[void][System.IO.Directory]::CreateDirectory('%s'); [System.IO.File]::WriteAllBytes('%s', [byte[]]@(80))"
                          % (os.path.dirname(mine), mine))
        code, out, err = self.run_install("-BackupDir", backup)
        self.assertEqual(code, 1, out + err)
        self.assertIn("-BackupDir", err)
        self.assertTrue(err.isascii(), repr(err))
        self.assertNotIn("\\u000d", err)
        self.assertEqual(read(backup, "hooks/agent_guard.py"), b"P")
        self.assertEqual(read(self.target, "hooks/agent_guard.py"), SAMPLE["hooks/agent_guard.py"])

    # --- T5: puntos de reanalisis ---

    def make_link_dir(self, link, target):
        """Junction real (Windows) o enlace simbolico de carpeta; salta con motivo si no se puede."""
        os.makedirs(target, exist_ok=True)
        if os.name == "nt":
            try:
                import _winapi
                _winapi.CreateJunction(target, link)
                return
            except (ImportError, AttributeError, OSError) as e:
                self.skipTest("no se pudo crear una junction en el temporal: %s" % e)
        try:
            os.symlink(target, link, target_is_directory=True)
        except (OSError, NotImplementedError) as e:
            self.skipTest("no se pudo crear un enlace simbolico: %s" % e)

    def make_tagged_reparse_file(self, path):
        """Archivo con punto de reanalisis de etiqueta propia (FSCTL_SET_REPARSE_POINT, tag 0x80001234 + GUID).
        No requiere privilegio, a diferencia del enlace simbolico de archivo. Windows solamente.
        Se usa un tag con el bit alto (Microsoft) y sin asignar: en este equipo 0x1234 da ERROR_INVALID_REPARSE_DATA (4392)."""
        import ctypes
        import struct
        from ctypes import wintypes
        os.makedirs(os.path.dirname(path), exist_ok=True)
        open(path, "wb").close()
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.CreateFileW.restype = wintypes.HANDLE
        k32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
                                    wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
        k32.DeviceIoControl.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPCVOID, wintypes.DWORD,
                                        wintypes.LPVOID, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD),
                                        wintypes.LPVOID]
        k32.CloseHandle.argtypes = [wintypes.HANDLE]
        handle = k32.CreateFileW(path, 0x40000000, 0, None, 3, 0x00200000, None)
        if handle in (None, ctypes.c_void_p(-1).value):
            os.remove(path)
            self.skipTest("no se pudo abrir el archivo para fijar el punto de reanalisis")
        guid = bytes(range(1, 17))
        buf = struct.pack("<IHH", 0x80001234, len(guid), 0) + guid
        returned = wintypes.DWORD(0)
        ok = k32.DeviceIoControl(handle, 0x000900A4, buf, len(buf), None, 0, ctypes.byref(returned), None)
        k32.CloseHandle(handle)
        if not ok:
            os.remove(path)
            self.skipTest("FSCTL_SET_REPARSE_POINT fallo (error %d)" % ctypes.get_last_error())

        def cleanup():
            try:
                os.remove(path)
            except OSError:
                pass
        self.addCleanup(cleanup)

    def make_link_file(self, link, target):
        """Enlace simbolico de archivo; sin privilegio (WinError 1314), reanalisis de etiqueta propia en Windows."""
        try:
            os.symlink(target, link)
        except (OSError, NotImplementedError) as e:
            if os.name == "nt":
                self.make_tagged_reparse_file(link)
                return
            self.skipTest("no se pudo crear un enlace simbolico de archivo (sin privilegio?): %s" % e)

    def assert_reparse_rejected(self, *extra, expect_in_err=None, outside_before=None, modes=None):
        for mode in (modes or (["-DryRun"], [])):
            with self.subTest(mode=mode):
                code, out, err = self.run_install(*(mode + list(extra)))
                self.assertEqual(code, 1, out + err)
                self.assertIn("punto de reanalisis", err)
                self.assertTrue(err.isascii(), repr(err))
                if expect_in_err:
                    self.assertIn(expect_in_err, err)
                self.assertNotIn("Copiado", out)
                self.assertNotIn("Respaldado", out)
        if outside_before is not None:
            self.assertEqual(snapshot(self.outside), outside_before)

    def test_t5_reparse_point_in_intermediate_folder_exit1_in_both_modes(self):
        self.make_source()
        for folder in ("agents", "rules", "hooks", "docs"):
            with self.subTest(folder=folder):
                os.makedirs(self.target, exist_ok=True)
                link = os.path.join(self.target, folder)
                self.make_link_dir(link, self.outside)
                try:
                    before = snapshot(self.outside)
                    # la real solo con hooks (el caso medido): la clasificacion es el mismo codigo en ambos modos
                    modes = (["-DryRun"], []) if folder == "hooks" else (["-DryRun"],)
                    self.assert_reparse_rejected(expect_in_err=folder, outside_before=before, modes=modes)
                    self.assertEqual(os.listdir(self.outside), [])
                finally:
                    os.rmdir(link)

    def test_t5_reparse_point_in_populated_folder_does_not_write_outside(self):
        # El escenario medido: hooks es una junction a una carpeta externa que ya existe.
        self.make_source()
        write(self.outside, "ajeno.txt", b"ajeno")
        link = os.path.join(self.target, "hooks")
        os.makedirs(self.target)
        self.make_link_dir(link, self.outside)
        self.addCleanup(lambda: os.path.isdir(link) and os.rmdir(link))
        before = snapshot(self.outside)
        self.assert_reparse_rejected(outside_before=before)
        self.assertFalse(os.path.exists(os.path.join(self.outside, "agent_guard.py")))

    def test_t5_target_that_is_a_reparse_point_exit1(self):
        self.make_source()
        real = os.path.join(self.tmp, "real")
        self.make_link_dir(self.target, real)
        self.addCleanup(lambda: os.path.isdir(self.target) and os.rmdir(self.target))
        self.assert_reparse_rejected()
        self.assertEqual(os.listdir(real), [])

    def test_t5_destination_file_that_is_a_symlink_exit1(self):
        self.make_source()
        victim = write(self.outside, "victima.md", b"no tocar")
        os.makedirs(os.path.join(self.target, "agents"))
        self.make_link_file(os.path.join(self.target, "agents", "alfa.md"), victim)
        before = snapshot(self.outside)
        self.assert_reparse_rejected(expect_in_err="alfa.md", outside_before=before)
        self.assert_reparse_rejected("-Force", expect_in_err="alfa.md", outside_before=before, modes=(["-DryRun"],))
        self.assertEqual(read(self.outside, "victima.md"), b"no tocar")

    def test_t5_destination_file_path_that_is_a_reparse_point_exit1(self):
        # Ultimo componente de la ruta (el archivo de destino): con una junction en su lugar tambien se rechaza
        # (los symlink de archivo no se pueden crear sin privilegio en todos los equipos).
        self.make_source()
        os.makedirs(os.path.join(self.target, "agents"))
        link = os.path.join(self.target, "agents", "alfa.md")
        self.make_link_dir(link, self.outside)
        self.addCleanup(lambda: os.path.isdir(link) and os.rmdir(link))
        self.assert_reparse_rejected(expect_in_err="alfa.md", outside_before=snapshot(self.outside))
        self.assertEqual(os.listdir(self.outside), [])

    def test_t5_dangling_symlink_destination_exit1(self):
        self.make_source()
        os.makedirs(os.path.join(self.target, "agents"))
        self.make_link_file(os.path.join(self.target, "agents", "alfa.md"), os.path.join(self.outside, "no existe.md"))
        self.assert_reparse_rejected(expect_in_err="alfa.md")
        self.assertFalse(os.path.exists(self.outside))

    def test_t5_state_file_that_is_a_symlink_exit1(self):
        self.make_source()
        victim = write(self.outside, "estado.json", b"no tocar")
        os.makedirs(self.target)
        self.make_link_file(os.path.join(self.target, "synclayer-manifest.json"), victim)
        self.assert_reparse_rejected(expect_in_err="synclayer-manifest.json")
        self.assertEqual(read(self.outside, "estado.json"), b"no tocar")

    def test_t5_backup_dir_that_is_a_reparse_point_exit1(self):
        self.make_source()
        self.preinstall()
        self.update_source("agents/alfa.md", b"alfa 2\n")
        backup = os.path.join(self.tmp, "respaldo")
        self.make_link_dir(backup, self.outside)
        self.addCleanup(lambda: os.path.isdir(backup) and os.rmdir(backup))
        before_t = snapshot(self.target)
        self.assert_reparse_rejected("-BackupDir", backup, outside_before=snapshot(self.outside))
        self.assertEqual(os.listdir(self.outside), [])
        self.assertEqual(snapshot(self.target), before_t)

    def test_t5_backup_subfolder_that_is_a_reparse_point_exit1(self):
        self.make_source()
        self.preinstall()
        self.update_source("agents/alfa.md", b"alfa 2\n")
        backup = os.path.join(self.tmp, "respaldo")
        os.makedirs(backup)
        link = os.path.join(backup, "agents")
        self.make_link_dir(link, self.outside)
        self.addCleanup(lambda: os.path.isdir(link) and os.rmdir(link))
        before_t = snapshot(self.target)
        self.assert_reparse_rejected("-BackupDir", backup, outside_before=snapshot(self.outside))
        self.assertEqual(snapshot(self.target), before_t)

    @unittest.skipUnless(os.name == "nt", "New-Item -ItemType Junction solo en Windows")
    def test_t5_backup_reparse_check_is_repeated_right_before_writing(self):
        # TOCTOU: tras clasificar, la carpeta de respaldo pasa a ser un enlace.
        self.make_source()
        self.preinstall()
        self.update_source("agents/alfa.md", b"alfa 2\n")
        os.makedirs(self.outside)
        backup = os.path.join(self.tmp, "respaldo")
        link = os.path.join(backup, "agents")
        self.patch_script("# Paso 6:",
                          "[void][System.IO.Directory]::CreateDirectory('%s'); New-Item -ItemType Junction -Path '%s' -Value '%s' | Out-Null"
                          % (backup.replace("'", "''"), link.replace("'", "''"), self.outside.replace("'", "''")))
        self.addCleanup(lambda: os.path.isdir(link) and os.rmdir(link))
        code, out, err = self.run_install("-BackupDir", backup)
        self.assertEqual(code, 1, out + err)
        self.assertIn("punto de reanalisis", err)
        self.assertEqual(os.listdir(self.outside), [])
        self.assertEqual(read(self.target, "agents/alfa.md"), SAMPLE["agents/alfa.md"])

    @unittest.skipUnless(os.name == "nt", "New-Item -ItemType Junction solo en Windows")
    def test_t5_destination_reparse_check_is_repeated_right_before_writing(self):
        # TOCTOU: tras clasificar (todo NUEVO) y respaldar, hooks pasa a ser una junction a una carpeta externa.
        self.make_source()
        os.makedirs(self.outside)
        link = os.path.join(self.target, "hooks")
        self.patch_script("# Paso 7:",
                          "[void][System.IO.Directory]::CreateDirectory('%s'); New-Item -ItemType Junction -Path '%s' -Value '%s' | Out-Null"
                          % (self.target.replace("'", "''"), link.replace("'", "''"), self.outside.replace("'", "''")))
        self.addCleanup(lambda: os.path.isdir(link) and os.rmdir(link))
        code, out, err = self.run_install()
        self.assertEqual(code, 4, out + err)
        self.assertIn("punto de reanalisis", err)
        self.assertEqual(os.listdir(self.outside), [])
        self.assertFalse(os.path.exists(os.path.join(self.target, "synclayer-manifest.json")))
        self.assertNotIn("Copiado: hooks/agent_guard.py", out)

    # --- T5, ronda de correcciones ---

    def test_t5_force_with_reparse_folder_exit1_in_both_modes(self):
        self.make_source()
        link = os.path.join(self.target, "agents")
        os.makedirs(self.target)
        self.make_link_dir(link, self.outside)
        self.addCleanup(lambda: os.path.isdir(link) and os.rmdir(link))
        self.assert_reparse_rejected("-Force", expect_in_err="agents", outside_before=snapshot(self.outside))
        self.assertEqual(os.listdir(self.outside), [])

    def test_t5_state_that_is_a_reparse_point_exit1_with_reparse_message(self):
        # Un estado que es junction se rechaza como reanalisis, no como "es una carpeta".
        self.make_source()
        link = os.path.join(self.target, "synclayer-manifest.json")
        os.makedirs(self.target)
        self.make_link_dir(link, self.outside)
        self.addCleanup(lambda: os.path.isdir(link) and os.rmdir(link))
        self.assert_reparse_rejected(expect_in_err="synclayer-manifest.json", outside_before=snapshot(self.outside))
        self.assertEqual(os.listdir(self.outside), [])

    # --- Fase 3, T3: synclayer-config.json (lectura y validacion del nivel; entrada no confiable) ---

    CONFIG = "synclayer-config.json"

    def write_config(self, data):
        return write(self.target, self.CONFIG, data)

    def tree(self, base):
        """Contenido (solo bytes) de todos los archivos bajo base, por ruta relativa."""
        result = {}
        for dirpath, _dirs, files in os.walk(base):
            for name in files:
                p = os.path.join(dirpath, name)
                with open(p, "rb") as f:
                    result[os.path.relpath(p, base)] = f.read()
        return result

    def assert_config_rejected(self, data, motivo, modes=None, expect_out_nivel=False):
        """Configuracion invalida: exit 1 en -DryRun y real, mensaje con el motivo, nada escrito ni respaldado."""
        self.make_source()
        self.write_config(data)
        before = snapshot(self.target)
        listing = sorted(os.listdir(self.tmp))
        for mode in (modes or (["-DryRun"], [])):
            with self.subTest(mode=mode):
                code, out, err = self.run_install(*mode)
                self.assertEqual(code, 1, out + err)
                self.assertIn("error: synclayer-config.json no es valido: ", err)
                self.assertIn(motivo, err)
                self.assertIn("No se escribio nada", err)
                self.assertTrue(err.isascii(), repr(err))
                self.assertFalse(any(ord(c) < 0x20 and c not in "\r\n" for c in err), repr(err))
                self.assertNotIn("Exception", err)
                self.assertNotIn("ConvertFrom-Json", err)
                self.assertNotIn("Copiado", out)
                self.assertNotIn("Nivel:", out)
                self.assertEqual(snapshot(self.target), before)
                self.assertEqual(sorted(os.listdir(self.tmp)), listing)

    def test_t3_case12_no_config_installs_level5_and_says_default(self):
        self.make_source()
        out, err = self.install_ok()
        self.assertIn("Nivel: 5 (por defecto; no hay synclayer-config.json)", out.splitlines())
        for rel, data in SAMPLE.items():
            self.assertEqual(read(self.target, rel), data)
        self.assert_state(5)
        self.assertFalse(os.path.exists(os.path.join(self.target, self.CONFIG)))

    def test_t3_case12_level_line_comes_after_destino_and_before_the_plan(self):
        self.make_source()
        code, out, err = self.run_install("-DryRun")
        self.assertEqual(code, 0, out + err)
        lines = out.splitlines()
        self.assertTrue(lines[0].startswith("Destino: "), lines)
        self.assertEqual(lines[1], "Nivel: 5 (por defecto; no hay synclayer-config.json)")
        self.assertFalse(os.path.exists(self.target))

    def test_t3_case13_level5_config_gives_same_destination_and_state_as_no_config(self):
        self.make_source()
        self.install_ok()
        reference = self.tree(self.target)
        shutil.rmtree(self.target)
        self.write_config(b'{"level": 5}')
        out, err = self.install_ok()
        self.assertIn("Nivel: 5 (synclayer-config.json)", out.splitlines())
        got = self.tree(self.target)
        self.assertEqual(got.pop(self.CONFIG), b'{"level": 5}')
        self.assertEqual(got, reference)
        self.assert_state(5)

    def test_t3_case14_invalid_configurations_exit1_in_both_modes_and_write_nothing(self):
        invalid_level = "level debe ser un entero de 1 a 5"
        variants = [
            ("json roto", b'{no es json', "JSON invalido"),
            ("vacio", b"", "JSON invalido"),
            ("solo blancos", b" \r\n\t ", "JSON invalido"),
            ("basura al final", b'{"level": 5} x', "JSON invalido"),
            ("dos objetos", b'{"level": 5}{"level": 5}', "JSON invalido"),
            ("lista vacia", b"[]", "debe ser un objeto"),
            ("lista de numeros", b"[1, 2]", "debe ser un objeto"),
            ("lista de un objeto valido", b'[{"level": 5}]', "debe ser un objeto"),
            ("numero", b"5", "debe ser un objeto"),
            ("cadena", b'"5"', "debe ser un objeto"),
            ("null", b"null", "debe ser un objeto"),
            ("true", b"true", "debe ser un objeto"),
            ("level texto", b'{"level": "3"}', invalid_level),
            ("level texto 5", b'{"level": "5"}', invalid_level),
            ("level decimal", b'{"level": 3.0}', invalid_level),
            ("level decimal 5.0", b'{"level": 5.0}', invalid_level),
            ("level decimal 2.5", b'{"level": 2.5}', invalid_level),
            ("level true", b'{"level": true}', invalid_level),
            ("level false", b'{"level": false}', invalid_level),
            ("level null", b'{"level": null}', invalid_level),
            ("level cero", b'{"level": 0}', invalid_level),
            ("level seis", b'{"level": 6}', invalid_level),
            ("level negativo", b'{"level": -1}', invalid_level),
            ("level enorme", b'{"level": 99999999999}', invalid_level),
            ("level enorme de 30 cifras", b'{"level": 999999999999999999999999999999}', invalid_level),
            ("level exponente", b'{"level": 5e0}', invalid_level),
            ("level lista", b'{"level": [5]}', invalid_level),
            ("level objeto", b'{"level": {"level": 5}}', invalid_level),
            ("level cadena vacia", b'{"level": ""}', invalid_level),
            ("clave Level", b'{"Level": 3}', "clave desconocida: Level"),
            ("clave Level con level", b'{"level": 5, "Level": 5}', "JSON invalido"),
            ("clave agents", b'{"level": 5, "agents": {}}', "clave desconocida: agents"),
            ("clave nivel", b'{"nivel": 2}', "clave desconocida: nivel"),
            ("clave vacia (5.1 la rechaza como JSON)", b'{"": 1}', "JSON invalido"),
            ("clave con espacio", b'{"level ": 5}', "clave desconocida: level "),
            ("clave con guion blando", '{"level\u00ad": 5}'.encode("utf-8"), "clave desconocida: level\\u00ad"),
            ("level 5 con clave extra", b'{"level": 5, "extra": 1}', "clave desconocida: extra"),
            # ConvertFrom-Json de 5.1 descarta __type en silencio: el instalador debe rechazarlo antes.
            ("__type solo", b'{"__type":"x"}', "clave desconocida: __type"),
            ("level con __type", b'{"level":5,"__type":"System.String"}', "clave desconocida: __type"),
            ("__type antes de level 3", b'{"__type":"x","level":3}', "clave desconocida: __type"),
            ("__type escapado entero", b'{"\\u005f\\u005ftype":"x"}', "clave desconocida: __type"),
            ("__type con un guion escapado", b'{"level":5,"_\\u005Ftype":"x"}', "clave desconocida: __type"),
            ("__type con letra escapada", b'{"level":5,"__t\\u0079pe":"x"}', "clave desconocida: __type"),
            ("__type como valor", b'{"level":5,"x":"__type"}', "clave desconocida: __type"),
            ("__TYPE (5.1 lo conserva)", b'{"level":5,"__TYPE":"x"}', "clave desconocida: __TYPE"),
            ("a__type (se rechaza por contener __type)", b'{"level":5,"a__type":"x"}', "clave desconocida: __type"),
        ]
        for name, data, motivo in variants:
            with self.subTest(case=name):
                self.assert_config_rejected(data, motivo)
                shutil.rmtree(self.target)

    def test_t3_case14_type_key_does_not_affect_legitimate_configurations(self):
        # Control: level y los guiones bajos de otras formas no se ven afectados por el rechazo de __type.
        for data in (b'{"level": 5}', b'{"level": 5 }', b'{"l\\u0065vel": 5}', b'{}'):
            with self.subTest(data=data):
                self.make_source()
                self.write_config(data)
                out, err = self.install_ok("-DryRun")
                self.assertIn("Nivel: 5 (synclayer-config.json)", out.splitlines())
                shutil.rmtree(self.target)

    def test_t3_case14_encodings_other_than_utf8_are_rejected(self):
        text = '{"level": 5}'
        variants = [
            ("utf-16 con BOM", text.encode("utf-16")),
            ("utf-16 sin BOM", text.encode("utf-16-le")),
            ("utf-16 big endian", text.encode("utf-16-be")),
            ("utf-32", text.encode("utf-32")),
            ("latin-1 en una clave", b'{"level": 5, "\xe9": 1}'),
            ("byte suelto invalido", b'{"level": 5}\xff'),
            ("doble BOM utf-8", b'\xef\xbb\xbf\xef\xbb\xbf{"level": 5}'),
            ("NUL final", b'{"level": 5}\x00'),
        ]
        for name, data in variants:
            with self.subTest(case=name):
                self.assert_config_rejected(data, "JSON invalido")
                shutil.rmtree(self.target)

    def test_t3_case14_size_limit_is_checked_on_what_is_read(self):
        head = b'{"level": 5}'
        limit = 65536
        # exactamente el tope es valido; un byte mas, no; uno enorme, tampoco (sin interpretarlo).
        self.make_source()
        self.write_config(head + b" " * (limit - len(head)))
        self.assertEqual(os.path.getsize(os.path.join(self.target, self.CONFIG)), limit)
        out, err = self.install_ok("-DryRun")
        self.assertIn("Nivel: 5 (synclayer-config.json)", out)
        shutil.rmtree(self.target)
        for name, size in (("tope mas uno", limit + 1), ("tres megas", 3 * 1024 * 1024)):
            with self.subTest(case=name):
                self.assert_config_rejected(head + b" " * (size - len(head)), "supera 65536 bytes")
                shutil.rmtree(self.target)

    def test_t3_case14_deeply_nested_json_is_a_clean_error(self):
        data = b'{"a": ' + b"[" * 20000 + b"]" * 20000 + b"}"
        self.assert_config_rejected(data, "JSON invalido")

    def test_t3_case15_bom_crlf_and_empty_object_are_valid(self):
        variants = [
            ("BOM y CRLF", b'\xef\xbb\xbf{\r\n  "level": 5\r\n}\r\n', 5),
            ("solo LF", b'{\n  "level": 5\n}\n', 5),
            ("BOM sin saltos", b'\xef\xbb\xbf{"level":5}', 5),
            ("objeto vacio", b"{}", 5),
            ("objeto vacio con blancos y BOM", b"\xef\xbb\xbf \r\n{ }\r\n", 5),
            ("level 5 con tabuladores", b'\t{\t"level"\t:\t5\t}\t', 5),
        ]
        for name, data, level in variants:
            with self.subTest(case=name):
                self.make_source()
                self.write_config(data)
                out, err = self.install_ok()
                self.assertIn("Nivel: %d (synclayer-config.json)" % level, out.splitlines())
                self.assert_state(level)
                for rel, content in SAMPLE.items():
                    self.assertEqual(read(self.target, rel), content)
                self.assertEqual(read(self.target, self.CONFIG), data)
                shutil.rmtree(self.target)

    def test_t3_case15_dryrun_with_valid_config_writes_nothing(self):
        self.make_source()
        self.write_config(b'{"level": 5}')
        before = snapshot(self.target)
        listing = sorted(os.listdir(self.tmp))
        code, out, err = self.run_install("-DryRun")
        self.assertEqual(code, 0, out + err)
        self.assertIn("Nivel: 5 (synclayer-config.json)", out.splitlines())
        self.assertEqual(self.states(out), {rel: "NUEVO" for rel in SAMPLE})
        self.assertEqual(snapshot(self.target), before)
        self.assertEqual(sorted(os.listdir(self.tmp)), listing)

    def test_t3_case16_config_that_is_a_folder_exit1_not_absent(self):
        self.make_source()
        os.makedirs(os.path.join(self.target, self.CONFIG, "dentro"))
        before = snapshot(self.target)
        for mode in (["-DryRun"], []):
            with self.subTest(mode=mode):
                code, out, err = self.run_install(*mode)
                self.assertEqual(code, 1, out + err)
                self.assertIn("synclayer-config.json no es valido: es una carpeta", err)
                self.assertIn("No se escribio nada", err)
                self.assertNotIn("Nivel:", out)
                self.assertEqual(snapshot(self.target), before)

    def test_t3_case16_config_that_is_a_junction_exit1_and_target_unchanged(self):
        self.make_source()
        write(self.outside, "level.json", b'{"level": 5}')
        os.makedirs(self.target)
        link = os.path.join(self.target, self.CONFIG)
        self.make_link_dir(link, self.outside)
        self.addCleanup(lambda: os.path.isdir(link) and os.rmdir(link))
        before = snapshot(self.outside)
        self.assert_reparse_rejected(expect_in_err=self.CONFIG, outside_before=before)
        self.assertEqual([n for n in os.listdir(self.target)], [self.CONFIG])

    def test_t3_case16_config_that_is_a_file_link_exit1_and_victim_untouched(self):
        self.make_source()
        victim = write(self.outside, "victima.json", b'{"level": 5}')
        os.makedirs(self.target)
        self.make_link_file(os.path.join(self.target, self.CONFIG), victim)
        before = snapshot(self.outside)
        self.assert_reparse_rejected(expect_in_err=self.CONFIG, outside_before=before)
        self.assertEqual(read(self.outside, "victima.json"), b'{"level": 5}')
        self.assertEqual(os.listdir(self.target), [self.CONFIG])

    def test_t3_case16_dangling_config_link_is_rejected_not_absent(self):
        self.make_source()
        os.makedirs(self.target)
        missing = os.path.join(self.tmp, "no existe")
        link = os.path.join(self.target, self.CONFIG)
        os.makedirs(missing)
        self.make_link_dir(link, missing)
        self.addCleanup(lambda: os.path.isdir(link) and os.rmdir(link))
        os.rmdir(missing)
        self.assert_reparse_rejected(expect_in_err=self.CONFIG)

    def test_t3_case16_target_that_is_a_reparse_point_with_config_inside_exit1(self):
        self.make_source()
        real = os.path.join(self.tmp, "real")
        write(real, self.CONFIG, b'{"level": 5}')
        self.make_link_dir(self.target, real)
        self.addCleanup(lambda: os.path.isdir(self.target) and os.rmdir(self.target))
        self.assert_reparse_rejected()
        self.assertEqual(os.listdir(real), [self.CONFIG])

    @unittest.skipUnless(os.name == "nt", "el bloqueo con FileShare 0 es de Windows")
    def test_t3_case16_locked_config_exit1_not_absent(self):
        self.make_source()
        path = self.write_config(b'{"level": 5}')
        self.lock_file(path, self.GENERIC_READ, 0)
        listing = sorted(os.listdir(self.tmp))
        for mode in (["-DryRun"], []):
            with self.subTest(mode=mode):
                code, out, err = self.run_install(*mode)
                self.assertEqual(code, 1, out + err)
                self.assertIn("synclayer-config.json no es valido: no se pudo abrir el archivo", err)
                self.assertIn("No se escribio nada", err)
                self.assertTrue(err.isascii(), repr(err))
                self.assertNotIn("Nivel:", out)
                self.assertEqual(os.listdir(self.target), [self.CONFIG])
                self.assertEqual(sorted(os.listdir(self.tmp)), listing)

    @unittest.skipUnless(os.name == "nt", "New-Item -ItemType Junction solo en Windows")
    def test_t3_config_turned_into_a_junction_after_reading_is_rejected(self):
        # La segunda comprobacion de reanalisis (tras leer): el archivo valido se sustituye, justo despues
        # de leerlo, por una junction. Sin esa comprobacion la instalacion terminaria en exit 0.
        self.make_source()
        os.makedirs(self.outside)
        path = self.write_config(b'{"level": 5}')
        self.patch_script("$level = [int](Read-LevelConfig $configPath)",
                          "[System.IO.File]::Delete('%s'); New-Item -ItemType Junction -Path '%s' -Value '%s' | Out-Null"
                          % (path.replace("'", "''"), path.replace("'", "''"), self.outside.replace("'", "''")))
        self.addCleanup(lambda: os.path.isdir(path) and os.rmdir(path))
        for mode in (["-DryRun"], []):
            with self.subTest(mode=mode):
                if not os.path.isdir(path):
                    self.write_config(b'{"level": 5}')
                code, out, err = self.run_install(*mode)
                self.assertEqual(code, 1, out + err)
                self.assertIn("punto de reanalisis", err)
                self.assertIn("No se escribio nada", err)
                self.assertNotIn("Copiado", out)
                self.assertNotIn("Nivel:", out)
                self.assertEqual(os.listdir(self.outside), [])
                self.assertEqual(os.listdir(self.target), [self.CONFIG])
                os.rmdir(path)

    def test_t3_case17_duplicate_level_key_last_one_wins_in_windows_powershell_5_1(self):
        # Comportamiento medido de ConvertFrom-Json de 5.1: sin error, gana la ultima clave. Se fija aqui;
        # el estado final depende del valor que gana.
        self.make_source(SAMPLE_LEVELS)
        self.write_config(b'{"level": 3, "level": 5}')
        out, err = self.install_ok("-DryRun")
        self.assertIn("Nivel: 5 (synclayer-config.json)", out.splitlines())
        self.write_config(b'{"level": 5, "level": 3}')
        out, err = self.install_ok("-DryRun")
        self.assertIn("Nivel: 3 (synclayer-config.json)", out.splitlines())

    def test_t3_case18_config_is_never_touched_backed_up_or_listed(self):
        self.make_source()
        data = b'\xef\xbb\xbf{"level": 5}\r\n'
        path = self.write_config(data)
        old = os.stat(path).st_mtime_ns - 5_000_000_000
        os.utime(path, ns=(old, old))
        before = snapshot(self.target)[self.CONFIG]
        self.install_ok()
        self.assertEqual(snapshot(self.target)[self.CONFIG], before)
        # una instalacion con respaldo y -Force: el config ni se respalda ni se sobrescribe
        write(self.target, "agents/alfa.md", b"editado a mano\n")
        backup = os.path.join(self.tmp, "respaldo")
        out, err = self.install_ok("-Force", "-BackupDir", backup)
        self.assertIn("Respaldado: agents/alfa.md", out)
        self.assertEqual(snapshot(self.target)[self.CONFIG], before)
        self.assertEqual(sorted(self.tree(backup)), [os.path.join("agents", "alfa.md")])
        self.assertNotIn("HUERFANO", self.states(out).values())
        self.assertNotIn(self.CONFIG, self.states(out))
        # y una tercera, idempotente, tampoco lo toca
        out, err = self.install_ok()
        self.assertEqual(snapshot(self.target)[self.CONFIG], before)

    def test_t3_case19_messages_escape_keys_and_never_echo_values_or_internal_text(self):
        secret = "SECRETO-DEL-ARCHIVO"
        variants = [
            ("clave con NUL, ESC y no ASCII",
             b'{"a\\u0000b\\u001b[31m\\u00e9\\u202e": 1}',
             "clave desconocida: a\\u0000b\\u001b[31m\\u00e9\\u202e"),
            ("clave con CR, LF y tabulador", b'{"a\\r\\n\\tb": 1}', "clave desconocida: a\\u000d\\u000a\\u0009b"),
            ("clave con barra invertida", b'{"a\\\\u0041": 1}', "clave desconocida: a\\u0041"),
            ("clave de 60000 caracteres", b'{"' + b"k" * 60000 + b'": 1}', "clave desconocida: " + "k" * 40 + "..."),
            ("valor de level con control y secreto",
             ('{"level": "%s\\u001b[31m\\u0000"}' % secret).encode("ascii"), "level debe ser un entero de 1 a 5"),
            ("valor de otra clave con secreto", ('{"clave": "%s"}' % secret).encode("ascii"), "clave desconocida: clave"),
            ("json roto con secreto", ('{"%s": ' % secret).encode("ascii"), "JSON invalido"),
        ]
        for name, data, motivo in variants:
            with self.subTest(case=name):
                self.make_source()
                self.write_config(data)
                code, out, err = self.run_install("-DryRun")
                self.assertEqual(code, 1, out + err)
                self.assertIn(motivo, err)
                self.assertTrue(err.isascii(), repr(err))
                self.assertFalse(any(ord(c) < 0x20 and c not in "\r\n" for c in err + out), repr(err))
                self.assertNotIn("ConvertFrom-Json", err)
                self.assertNotIn("Exception", err)
                self.assertNotIn("System.", err)
                self.assertLess(len(err), 600)
                if "SECRETO" in data.decode("ascii", "replace"):
                    self.assertNotIn(secret, err + out)
                shutil.rmtree(self.target)

    # --- Fase 3, T4: renderizado y aplicacion de los niveles 1 a 4 (casos 20 a 30 del plan) ---

    def make_level_source(self, files=None, crlf=False):
        files = dict(LEVEL_SAMPLE) if files is None else files
        self.make_source(files, crlf=crlf)
        return files

    def set_level(self, level):
        self.write_config(('{"level": %d}' % level).encode("ascii"))

    def assert_level_installed(self, files, level):
        """Cada archivo del destino es lo que da la referencia de Python (render_expected) y el estado
        guarda written = hash de lo escrito y level = nivel."""
        for rel, data in level_expected(files, level).items():
            self.assertEqual(read(self.target, rel), data, rel)
        self.assert_state(level, level_hashes(files, level))

    def real_repo_source(self):
        raw = read(ROOT, "install-manifest.json")
        write(self.src, "install-manifest.json", raw)
        files = {}
        for entry in json.loads(raw)["files"]:
            files[entry["path"]] = read(ROOT, entry["path"])
            write(self.src, entry["path"], files[entry["path"]])
        return files

    def test_t4_case20_clean_install_levels_1_to_4(self):
        spots = {1: (nm.PLANNER, b"model: sonnet\neffort: medium\n"), 3: (nm.PLANNER, b"model: opus\neffort: medium\n"),
                 4: (nm.PLANNER, b"model: opus\n")}
        for level in (1, 2, 3, 4):
            with self.subTest(level=level):
                files = self.make_level_source()
                self.set_level(level)
                self.install_ok()
                self.assert_level_installed(files, level)
                for rel in LEVEL_FIXED:
                    self.assertEqual(read(self.target, rel), files[rel], rel)
                if level in spots:
                    agent, lines = spots[level]
                    self.assertIn(lines, read(self.target, "agents/%s.md" % agent))
                state = json.loads(read(self.target, "synclayer-manifest.json"))
                self.assertEqual({f["level"] for f in state["files"]}, {level})
                for f in state["files"]:
                    self.assertEqual(f["written"], bm.canonical_sha256(read(self.target, f["path"])))
                    self.assertEqual(f["sha256"], bm.canonical_sha256(files[f["path"]]))
                self.assertEqual(self.leftover_temps(), [])
                shutil.rmtree(self.target)

    def test_t4_case21_only_model_and_effort_lines_change(self):
        hooks_block = "\n".join(QA_HOOKS).encode("ascii") + b"\n"
        for level in (1, 2, 3, 4):
            with self.subTest(level=level):
                files = self.make_level_source()
                self.set_level(level)
                self.install_ok()
                for rel, data in files.items():
                    got = read(self.target, rel)
                    self.assertNotIn(b"\r", got, rel)
                    self.assertTrue(got.endswith(b"\n"), rel)
                    if not rel.startswith("agents/"):
                        continue
                    front_in, rest_in = split_front(data)
                    front_out, rest_out = split_front(got)
                    keep = lambda lines: [l for l in lines if not l.startswith(("model:", "effort:"))]
                    self.assertEqual(keep(front_out), keep(front_in), rel)
                    self.assertEqual(rest_out, rest_in, rel)
                    self.assertIn(len(front_out) - len(front_in), (0, 1), rel)
                    self.assertEqual(got.count(b"\nmodel: linea del cuerpo, no se toca\n"), 1, rel)
                self.assertIn(hooks_block, read(self.target, f"agents/{nm.QA}.md"))
                shutil.rmtree(self.target)

    def test_t4_case22_crlf_source_gives_the_same_result_as_lf(self):
        for level in (2, 3):
            with self.subTest(level=level):
                files = self.make_level_source(crlf=True)
                self.assertIn(b"\r\n", read(self.src, f"agents/{nm.PLANNER}.md"))
                self.set_level(level)
                self.install_ok()
                self.assert_level_installed(files, level)
                for rel in files:
                    self.assertNotIn(b"\r", read(self.target, rel), rel)
                shutil.rmtree(self.target)

    def test_t4_case23_existing_effort_is_replaced_or_kept(self):
        files = dict(LEVEL_SAMPLE)
        files[f"agents/{nm.PLANNER}.md"] = agent_md(nm.PLANNER, "claude-fable-5-2", before=["effort: max"])
        files[f"agents/{nm.DEVELOPER}.md"] = agent_md(nm.DEVELOPER, "sonnet", after=["effort: xhigh"])
        files[f"agents/{nm.RESEARCHER}.md"] = agent_md(nm.RESEARCHER, "sonnet", before=["effort: low"])
        for level in (2, 3):
            with self.subTest(level=level):
                self.make_level_source(files)
                self.set_level(level)
                self.install_ok()
                self.assert_level_installed(files, level)
                table = lr.read_script_table()
                for agent in (nm.PLANNER, nm.DEVELOPER, nm.RESEARCHER):
                    front, _rest = split_front(read(self.target, "agents/%s.md" % agent))
                    efforts = [l for l in front if l.startswith("effort:")]
                    self.assertEqual(len(efforts), 1, agent)
                    effort = table[(level, agent)][1]
                    if effort != "-":
                        self.assertEqual(efforts, ["effort: " + effort], agent)
                    else:
                        self.assertEqual(efforts, [{nm.DEVELOPER: "effort: xhigh", nm.RESEARCHER: "effort: low"}[agent]], agent)
                # en su sitio: la linea del planificador sigue antes de model:
                front, _rest = split_front(read(self.target, f"agents/{nm.PLANNER}.md"))
                self.assertLess([l.split(":")[0] for l in front].index("effort"), [l.split(":")[0] for l in front].index("model"))
                shutil.rmtree(self.target)

    DEFECTS = [
        ("sin model:", agent_md(nm.PLANNER, None), "debe haber exactamente una linea model:"),
        ("model: duplicado", agent_md(nm.PLANNER, "claude-fable-5-2", after=["model: opus"]),
         "debe haber exactamente una linea model:"),
        ("effort: duplicado", agent_md(nm.PLANNER, "claude-fable-5-2", before=["effort: low", "effort: high"]),
         "hay mas de una linea effort:"),
        ("sin cierre", agent_md(nm.PLANNER, "claude-fable-5-2").replace(b"\n---\n", b"\n", 1), "frontmatter sin cierre"),
        ("primera linea en blanco", b"\n" + agent_md(nm.PLANNER, "claude-fable-5-2"), "la primera linea no es ---"),
        ("BOM", b"\xef\xbb\xbf" + agent_md(nm.PLANNER, "claude-fable-5-2"), "la primera linea no es ---"),
        # Renderizado estructural (revisor y seguridad): un origen manipulado que pasa el Paso 2 no puede dejar YAML distinto.
        ("CR suelto tras model:", agent_md(nm.PLANNER, "sonnet\rhooks:", after=["  PreToolUse: x"]), "retorno de carro"),
        ("CR suelto antes de model:", agent_md(nm.PLANNER, "claude-fable-5-2", before=["color: green\rmodel: opus"]),
         "retorno de carro"),
        ("CR suelto antes de effort:", agent_md(nm.PLANNER, "claude-fable-5-2", before=["color: green\reffort: max"]),
         "retorno de carro"),
        ("tabulador", agent_md(nm.PLANNER, "claude-fable-5-2", before=["extra:\tvalor"]), "tabulador"),
        ("model: bloque literal", agent_md(nm.PLANNER, "|", after=["  claude-fable-5-2"]), "indicador YAML"),
        ("model: bloque plegado", agent_md(nm.PLANNER, ">", after=["  claude-fable-5-2"]), "indicador YAML"),
        ("model: lista", agent_md(nm.PLANNER, None, after=["model:", "  - x"]), "linea model: del origen"),
        ("model: ancla", agent_md(nm.PLANNER, "&m sonnet"), "indicador YAML"),
        ("model: comentario", agent_md(nm.PLANNER, "sonnet # nota"), "linea model: del origen"),
        ("model: comilla sin cerrar", agent_md(nm.PLANNER, "'sonnet"), "indicador YAML"),
        ("effort: comentario", agent_md(nm.PLANNER, "claude-fable-5-2", before=["effort: max # c"]), "linea effort: del origen"),
        ("model: continuacion", agent_md(nm.PLANNER, "sonnet", after=["  mas"]), "continuacion"),
        ("effort: continuacion", agent_md(nm.PLANNER, "claude-fable-5-2", before=["effort: max", "  mas"]), "continuacion"),
        ("segundo hooks:", agent_md(nm.PLANNER, "claude-fable-5-2", after=["hooks:", "  a: b", "hooks:", "  c: d"]),
         "autocomprobacion"),
        ("--- con espacio final", agent_md(nm.PLANNER, "claude-fable-5-2", before=["--- "]), "forma clave"),
        ("linea ...", agent_md(nm.PLANNER, "claude-fable-5-2", before=["..."]), "forma clave"),
        # Regla comun (seguridad y revisor): ASCII imprimible, lineas de primer nivel con forma `clave:` y valores sin indicador.
        ("NEL (U+0085) entre dos claves", agent_md(nm.PLANNER, "claude-fable-5-2", before=["color: green\x85model: opus"]),
         "retorno de carro"),
        ("U+2028 en una linea", agent_md(nm.PLANNER, "claude-fable-5-2", before=["color: green\xe2\x80\xa8x: y"]),
         "retorno de carro"),
        ("--- seguido de NBSP", agent_md(nm.PLANNER, "claude-fable-5-2", before=["---\xc2\xa0"]), "retorno de carro"),
        ("--- seguido de U+2028", agent_md(nm.PLANNER, "claude-fable-5-2", before=["---\xe2\x80\xa8"]), "retorno de carro"),
        ("... seguido de NBSP", agent_md(nm.PLANNER, "claude-fable-5-2", before=["...\xc2\xa0"]), "retorno de carro"),
        ("BOM interior delante de hooks: x", agent_md(nm.PLANNER, "claude-fable-5-2", before=["\xef\xbb\xbfhooks: x"]),
         "retorno de carro"),
        ("hooks : x", agent_md(nm.PLANNER, "claude-fable-5-2", before=["hooks : x"]), "forma clave"),
        ('"hooks": x', agent_md(nm.PLANNER, "claude-fable-5-2", before=['"hooks": x']), "forma clave"),
        ("? hooks / : x", agent_md(nm.PLANNER, "claude-fable-5-2", before=["? hooks", ": x"]), "forma clave"),
        ("{hooks: none}", agent_md(nm.PLANNER, "claude-fable-5-2", before=["{hooks: none}"]), "forma clave"),
        ("model : opus", agent_md(nm.PLANNER, "claude-fable-5-2", before=["model : opus"]), "forma clave"),
        ("lista de flujo abierta con model: dentro", agent_md(nm.PLANNER, "sonnet", before=["flow: [Read, Write,"],
                                                              after=["Grep]"]), "forma clave"),
        ("lista de flujo abierta con la continuacion sangrada", agent_md(nm.PLANNER, "sonnet", before=["flow: [Read, Write,"],
                                                                         after=["  Grep]"]), "indicador YAML"),
        ("comillas abiertas de otra clave", agent_md(nm.PLANNER, "sonnet", before=['zz: "a'], after=['b: c"']),
         "indicador YAML"),
        ("valor con corchete", agent_md(nm.PLANNER, "claude-fable-5-2", before=["k: [a]"]), "indicador YAML"),
        ("valor con llave", agent_md(nm.PLANNER, "claude-fable-5-2", before=["k: {a: b}"]), "indicador YAML"),
        ("valor con ancla de alias", agent_md(nm.PLANNER, "claude-fable-5-2", before=["k: *a"]), "indicador YAML"),
        ("valor con etiqueta", agent_md(nm.PLANNER, "claude-fable-5-2", before=["k: !tag x"]), "indicador YAML"),
        ("valor con porcentaje", agent_md(nm.PLANNER, "claude-fable-5-2", before=["k: %x"]), "indicador YAML"),
        ("valor con arroba", agent_md(nm.PLANNER, "claude-fable-5-2", before=["k: @x"]), "indicador YAML"),
        ("valor con acento grave", agent_md(nm.PLANNER, "claude-fable-5-2", before=["k: `x"]), "indicador YAML"),
        ("valor con comilla doble", agent_md(nm.PLANNER, "claude-fable-5-2", before=['k: "x']), "indicador YAML"),
        # Hueco envolvente (seguridad y revisor): una linea con sangria antes de model: o de effort: podria ser la
        # continuacion de un valor abierto que model: cierra. Se rechaza cualquier sangria hasta la mayor de las dos.
        ("comilla abierta que model: envuelve", agent_md(nm.PLANNER, "sonnet", before=["xq:", '  "abc'], after=['q: r"']),
         "con sangria antes de"),
        ("corchete abierto que model: envuelve", agent_md(nm.PLANNER, "sonnet", before=["xf:", "  [a,"], after=["b: ]"]),
         "con sangria antes de"),
        ("llave abierta que model: envuelve", agent_md(nm.PLANNER, "sonnet", before=["xf:", "  {a: 1,"], after=["b: c}"]),
         "con sangria antes de"),
        ("lista de flujo en hooks: antes de model:", agent_md(nm.PLANNER, "sonnet", before=["hooks:", "  PreToolUse: [ {a: 1},"],
                                                             after=["b: 2 ]"]), "con sangria antes de"),
        ("hooks: con hijos antes de model:", agent_md(nm.PLANNER, "sonnet", before=["hooks:", "  PreToolUse:", "    - x"]),
         "con sangria antes de"),
        ("sangria entre model: y effort:", agent_md(nm.PLANNER, "sonnet", after=["hooks:", "  a: b", "effort: max"]),
         "con sangria antes de"),
    ]

    def test_t4_the_reference_renderer_rejects_the_same_defects(self):
        # render_expected (referencia independiente, Python) tiene las mismas reglas: no comparte el punto ciego.
        for name, data, _motivo in self.DEFECTS:
            for effort in ("-", "medium"):
                with self.subTest(case=name, effort=effort):
                    with self.assertRaises(ValueError):
                        lr.render_expected(data, "sonnet", effort)

    def test_t4_case24_defective_frontmatter_exit1_in_both_modes_and_writes_nothing(self):
        for name, data, motivo in self.DEFECTS:
            for level in (3, 1):
                with self.subTest(case=name, level=level):
                    files = dict(LEVEL_SAMPLE)
                    files[f"agents/{nm.PLANNER}.md"] = data
                    self.make_level_source(files)
                    self.set_level(level)
                    before = snapshot(self.target)
                    listing = sorted(os.listdir(self.tmp))
                    for mode in (["-DryRun"], []):
                        code, out, err = self.run_install(*mode)
                        self.assertEqual(code, 1, out + err)
                        self.assertIn(f"error: no se puede aplicar el nivel %d a agents/{nm.PLANNER}.md: " % level, err)
                        self.assertIn(motivo, err)
                        self.assertIn(". No se escribio nada.", err)
                        self.assertTrue(err.isascii(), repr(err))
                        self.assertNotIn("Copiado", out)
                        self.assertEqual(snapshot(self.target), before)
                        self.assertEqual(sorted(os.listdir(self.tmp)), listing)
                    shutil.rmtree(self.target)

    def test_t4_case24_a_defect_only_matters_where_the_agent_is_rendered(self):
        # Nivel 5 no renderiza; el revisor no es modificable: el mismo defecto no detiene la instalacion.
        for name, data, _motivo in self.DEFECTS:
            with self.subTest(case=name, level=5):
                files = dict(LEVEL_SAMPLE)
                files[f"agents/{nm.PLANNER}.md"] = data
                self.make_level_source(files)
                self.install_ok()
                self.assertEqual(read(self.target, f"agents/{nm.PLANNER}.md"), data.replace(b"\r\n", b"\n"))
                shutil.rmtree(self.target)
            with self.subTest(case=name, fixed_agent_at_level=3):
                files = dict(LEVEL_SAMPLE)
                files[f"agents/{nm.REVIEWER}.md"] = data
                self.make_level_source(files)
                self.set_level(3)
                self.install_ok()
                self.assertEqual(read(self.target, f"agents/{nm.REVIEWER}.md"), data)
                shutil.rmtree(self.target)

    def test_t4_case25_indented_model_and_body_model_are_not_touched(self):
        files = dict(LEVEL_SAMPLE)
        # Las lineas con sangria van DESPUES de model: (antes se rechazan: hueco envolvente).
        files[f"agents/{nm.PLANNER}.md"] = agent_md(nm.PLANNER, "claude-fable-5-2",
                                            after=["meta:", "  model: indentado-despues", "  effort: indentado-despues"])
        self.make_level_source(files)
        self.set_level(3)
        self.install_ok()
        self.assert_level_installed(files, 3)
        got = read(self.target, f"agents/{nm.PLANNER}.md")
        self.assertIn(b"\nmodel: opus\neffort: medium\nmeta:\n  model: indentado-despues\n  effort: indentado-despues\ncolor: blue\n", got)
        self.assertIn(b"\nmodel: linea del cuerpo, no se toca\n", got)
        self.assertEqual(got.count(b"effort: medium"), 1)

    def test_t4_case26_cell_equal_to_the_source_keeps_the_bytes_and_is_igual(self):
        files = self.make_level_source()
        self.install_ok()
        self.set_level(4)
        backup = os.path.join(self.tmp, "respaldo")
        out, err = self.install_ok("-BackupDir", backup)
        states = self.states(out)
        expected = level_expected(files, 4)
        for rel, data in files.items():
            self.assertEqual(states[rel], "IGUAL" if expected[rel] == data else "ACTUALIZAR", rel)
        self.assertEqual(states[f"agents/{nm.DEVELOPER}.md"], "IGUAL")
        self.assertEqual(states[f"agents/{nm.PLANNER}.md"], "ACTUALIZAR")
        self.assertEqual(read(self.target, f"agents/{nm.DEVELOPER}.md"), files[f"agents/{nm.DEVELOPER}.md"])
        self.assert_level_installed(files, 4)
        self.assertEqual(sorted(self.tree(backup)),
                         sorted([os.path.join(*r.split("/")) for r in files if expected[r] != files[r]] + ["synclayer-manifest.json"]))

    def test_t4_levels_down_and_up_with_intact_files_are_actualizar_with_backup(self):
        files = self.make_level_source()
        self.install_ok()
        previous = 5
        for step, level in enumerate((3, 1, 5, 2)):
            with self.subTest(step=step, level=level):
                self.set_level(level)
                backup = os.path.join(self.tmp, "respaldo%d" % step)
                old = level_expected(files, previous)
                new = level_expected(files, level)
                out, err = self.install_ok("-BackupDir", backup)
                states = self.states(out)
                changed = [rel for rel in files if old[rel] != new[rel]]
                self.assertTrue(changed)
                for rel in files:
                    self.assertEqual(states[rel], "ACTUALIZAR" if rel in changed else "IGUAL", rel)
                self.assert_level_installed(files, level)
                saved = self.tree(backup)
                self.assertEqual(sorted(saved), sorted([os.path.join(*r.split("/")) for r in changed] + ["synclayer-manifest.json"]))
                for rel in changed:
                    self.assertEqual(saved[os.path.join(*rel.split("/"))], old[rel], rel)
                previous = level

    def test_t4_back_to_level_5_restores_the_repository_bytes(self):
        files = self.make_level_source()
        self.set_level(1)
        self.install_ok()
        self.assertNotEqual(read(self.target, f"agents/{nm.PLANNER}.md"), files[f"agents/{nm.PLANNER}.md"])
        self.set_level(5)
        out, err = self.install_ok()
        for rel, data in files.items():
            self.assertEqual(read(self.target, rel), data, rel)
        self.assert_state(5)

    def test_t4_reinstalling_the_same_level_is_igual_and_writes_nothing(self):
        for level in (1, 3, 4):
            with self.subTest(level=level):
                self.make_level_source()
                self.set_level(level)
                self.install_ok()
                snap = snapshot(self.target)
                listing = sorted(os.listdir(self.tmp))
                out, err = self.install_ok()
                self.assertEqual(set(self.states(out).values()), {"IGUAL"})
                self.assertEqual(snapshot(self.target), snap)
                self.assertEqual(sorted(os.listdir(self.tmp)), listing)
                self.assertIn("escritos=0", out)
                self.assertNotIn("Respaldo", out)
                shutil.rmtree(self.target)

    def test_t4_case27_modifiable_agent_missing_from_the_manifest_is_not_an_error(self):
        files = {rel: data for rel, data in LEVEL_SAMPLE.items() if rel not in (f"agents/{nm.ANALYST}.md", f"agents/{nm.RESEARCHER}.md")}
        self.make_level_source(files)
        self.set_level(2)
        out, err = self.install_ok()
        self.assertNotIn(nm.ANALYST, out)
        self.assertNotIn(nm.RESEARCHER, out)
        self.assertEqual(len([l for l in out.splitlines() if l.startswith("Ajuste:")]), 4)
        self.assert_level_installed(files, 2)
        self.assertFalse(os.path.exists(os.path.join(self.target, "agents", f"{nm.ANALYST}.md")))

    def test_t4_case28_dryrun_level_3_prints_nivel_and_ajuste_lines_and_writes_nothing(self):
        self.make_level_source()
        self.set_level(3)
        before = snapshot(self.target)
        listing = sorted(os.listdir(self.tmp))
        code, out, err = self.run_install("-DryRun")
        self.assertEqual(code, 0, out + err)
        lines = out.splitlines()
        self.assertIn("Nivel: 3 (synclayer-config.json)", lines)
        table = lr.read_script_table()
        want = ["Ajuste: agents/%s.md  model: %s  effort: %s" % ((a,) + table[(3, a)])
                for a in sorted(lr.read_ps_list("LevelAgents"))]
        got = [l for l in lines if l.startswith("Ajuste:")]
        self.assertEqual(got, want)
        self.assertIn(f"Ajuste: agents/{nm.PLANNER}.md  model: opus  effort: medium", got)
        self.assertIn(f"Ajuste: agents/{nm.QA}.md  model: sonnet  effort: -", got)
        self.assertGreater(lines.index(got[0]), [i for i, l in enumerate(lines) if l.startswith("Resumen:")][0])
        self.assertEqual(self.states(out), {rel: "NUEVO" for rel in LEVEL_SAMPLE})
        self.assertEqual(snapshot(self.target), before)
        self.assertEqual(sorted(os.listdir(self.tmp)), listing)

    def test_t4_case29_real_repo_as_source_levels_1_to_4(self):
        agents = lr.read_ps_list("LevelAgents")
        for level in (1, 2, 3, 4):
            with self.subTest(level=level):
                files = self.real_repo_source()
                self.set_level(level)
                self.install_ok()
                got = sorted(os.path.relpath(os.path.join(d, f), self.target).replace("\\", "/")
                             for d, _s, fs in os.walk(self.target) for f in fs)
                self.assertEqual(got, sorted(list(files) + ["synclayer-manifest.json", "synclayer-source.json", self.CONFIG]))
                self.assertEqual(len(files), mr.MANAGED_FILES)
                manifest = {e["path"]: e["sha256"] for e in json.loads(read(ROOT, "install-manifest.json"))["files"]}
                modifiable = ["agents/%s.md" % a for a in agents]
                self.assertEqual(len([r for r in files if r in modifiable]), 6)
                for rel in files:
                    if rel in modifiable:
                        name = rel.split("/")[1][:-3]
                        model, effort = lr.read_script_table()[(level, name)]
                        self.assertEqual(read(self.target, rel), lr.render_expected(files[rel].replace(b"\r\n", b"\n"), model, effort), rel)
                    elif rel in lr.CATALOG_KINDS:
                        # Fase 8, T4: las reglas y la guia llevan la celda de modelo del nivel (ya no coinciden con el manifiesto)
                        self.assertEqual(read(self.target, rel), lr.render_catalog_expected(files[rel], lr.CATALOG_KINDS[rel], level), rel)
                        self.assertNotEqual(bm.canonical_sha256(read(self.target, rel)), manifest[rel], rel)
                    else:
                        self.assertEqual(bm.canonical_sha256(read(self.target, rel)), manifest[rel], rel)
                self.assert_level_installed(files, level)
                self.assertIn(b"hooks:", read(self.target, f"agents/{nm.QA}.md"))
                self.assertFalse(os.path.exists(os.path.join(self.target, "docs", "brand")))
                shutil.rmtree(self.target)

    def test_t4_case30_post_verification_catches_an_altered_file_at_level_3(self):
        self.make_level_source()
        self.set_level(3)
        planner_path = os.path.join(self.target, "agents", f"{nm.PLANNER}.md").replace("'", "''")
        self.patch_script("# Paso 8:", "[System.IO.File]::AppendAllText('%s', 'x')" % planner_path)
        code, out, err = self.run_install()
        self.assertEqual(code, 4, out + err)
        self.assertIn("la verificacion posterior fallo", err)
        self.assertIn(f"agents/{nm.PLANNER}.md", err)
        self.assertFalse(os.path.exists(os.path.join(self.target, "synclayer-manifest.json")))

    def test_t4_the_renderer_runs_only_for_the_six_agents_and_never_at_level_5(self):
        marker = "[Console]::Out.WriteLine('RENDER-LLAMADO ' + $Model + ' ' + $Effort)"
        for config, calls in ((None, 0), (b'{"level": 5}', 0), (b"{}", 0), (b'{"level": 3}', 6)):
            with self.subTest(config=config):
                self.make_level_source()
                self.patch_script("function ConvertTo-LevelBytes", marker)
                if config is not None:
                    self.write_config(config)
                for mode in (["-DryRun"], []):
                    code, out, err = self.run_install(*mode)
                    self.assertEqual(code, 0, out + err)
                    self.assertEqual(len([l for l in out.splitlines() if l.startswith("RENDER-LLAMADO")]), calls)
                    self.assertEqual(len([l for l in out.splitlines() if l.startswith("Ajuste:")]), calls)
                shutil.copyfile(SCRIPT, os.path.join(self.src, "install.ps1"))
                shutil.rmtree(self.target, ignore_errors=True)

    def test_t4_level_5_writes_the_source_bytes_and_prints_no_ajuste(self):
        files = self.make_level_source()
        out, err = self.install_ok()
        for rel, data in files.items():
            self.assertEqual(read(self.target, rel), data, rel)
        self.assertNotIn("Ajuste:", out)
        self.assert_state(5)

    def test_t4_a_value_outside_the_closed_lists_is_never_rendered(self):
        # La funcion se invoca directamente con celdas fuera de las listas cerradas: exit 1 antes de escribir.
        self.make_level_source()
        path = os.path.join(self.src, "install.ps1")
        with open(path, "rb") as f:
            text = f.read().decode("ascii")
        call = "$cell = Get-LevelCell $level $agentMatch.Groups[1].Value"
        self.assertEqual(text.count(call), 1)
        for bad in ("@{ Model = 'opus-9'; Effort = '-' }", "@{ Model = 'opus'; Effort = 'extreme' }",
                    "@{ Model = 'Opus'; Effort = '-' }", "@{ Model = 'opus'; Effort = '' }"):
            with self.subTest(cell=bad):
                with open(path, "wb") as f:
                    f.write(text.replace(call, "$cell = " + bad).encode("ascii"))
                self.set_level(3)
                code, out, err = self.run_install("-DryRun")
                self.assertEqual(code, 1, out + err)
                self.assertIn("fuera de la lista cerrada", err)
                self.assertIn(". No se escribio nada.", err)
                shutil.rmtree(self.target)

    def test_t4_self_check_catches_a_corrupted_result_with_coverage(self):
        # Se estropea $result justo despues de construirlo (hooks: pasa a hookz:): la autocomprobacion debe
        # detenerlo con exit 1 en ambos modos y sin escribir nada.
        self.make_level_source()
        self.set_level(3)
        self.patch_script("$result = $latin1.GetBytes(",
                          "$result = $latin1.GetBytes($latin1.GetString($result).Replace('hooks:', 'hookz:'))")
        before = snapshot(self.target)
        for mode in (["-DryRun"], []):
            with self.subTest(mode=mode):
                code, out, err = self.run_install(*mode)
                self.assertEqual(code, 1, out + err)
                self.assertIn("autocomprobacion", err)
                self.assertIn(". No se escribio nada.", err)
                self.assertNotIn("Copiado", out)
                self.assertEqual(snapshot(self.target), before)

    def test_t4_case25_variants(self):
        base = "claude-fable-5-2"
        ok = [
            ("sin salto final", agent_md(nm.PLANNER, base).rstrip(b"\n")),
            ("--- y model: en el cuerpo", agent_md(nm.PLANNER, base) + b"---\nmodel: otro\neffort: low\nmas texto\n"),
            ("Model: en mayusculas", agent_md(nm.PLANNER, base, before=["Model: no-tocar"])),
            ("effort: max antes de model:", agent_md(nm.PLANNER, base, before=["effort: max"])),
        ]
        rejected = [
            ("model: con comentario", agent_md(nm.PLANNER, "x # nota")),
            ("effort: con comentario antes de model:", agent_md(nm.PLANNER, base, before=["effort: max # c"])),
            ("CR suelto", agent_md(nm.PLANNER, base, before=["color: green\rx: y"])),
        ]
        for name, data in ok:
            with self.subTest(case=name):
                files = dict(LEVEL_SAMPLE)
                files[f"agents/{nm.PLANNER}.md"] = data
                self.make_level_source(files)
                self.set_level(3)
                self.install_ok()
                self.assert_level_installed(files, 3)
                got = read(self.target, f"agents/{nm.PLANNER}.md")
                if name.startswith("Model:"):
                    self.assertIn(b"\nModel: no-tocar\n", got)
                if name.startswith("---"):
                    self.assertIn(b"\n---\nmodel: otro\neffort: low\nmas texto\n", got)
                if name == "sin salto final":
                    self.assertFalse(got.endswith(b"\n"))
                shutil.rmtree(self.target)
        for name, data in rejected:
            with self.subTest(case=name):
                files = dict(LEVEL_SAMPLE)
                files[f"agents/{nm.PLANNER}.md"] = data
                self.make_level_source(files)
                self.set_level(3)
                before = snapshot(self.target)
                for mode in (["-DryRun"], []):
                    code, out, err = self.run_install(*mode)
                    self.assertEqual(code, 1, out + err)
                    self.assertIn(f"agents/{nm.PLANNER}.md", err)
                    self.assertEqual(snapshot(self.target), before)
                shutil.rmtree(self.target)

    def test_t4_level_5_output_is_the_same_as_before_the_levels(self):
        # Quien no configura nada ve la misma salida que antes de T4 (literal fijado a partir del commit 2f25a64).
        self.make_source()
        out, err = self.install_ok()
        lines = out.splitlines()
        self.assertTrue(lines[0].startswith("Destino: "), lines[0])
        self.assertEqual(lines[1:], [
            "Nivel: 5 (por defecto; no hay synclayer-config.json)",
            "NUEVO       agents/alfa.md",
            "NUEVO       agents/beta.md",
            "NUEVO       docs/agentes.md",
            "NUEVO       hooks/agent_guard.py",
            "NUEVO       rules/agentes.md",
            "Resumen: NUEVO=5 IGUAL=0 ACTUALIZAR=0 MODIFICADO=0 HUERFANO=0",
            "Copiado: hooks/agent_guard.py",
            "Copiado: agents/alfa.md",
            "Copiado: agents/beta.md",
            "Copiado: docs/agentes.md",
            "Copiado: rules/agentes.md",
            "Verificado: 5 archivo(s) escritos coinciden con el manifiesto.",
            "Estado: synclayer-manifest.json actualizado.",
            "Origen: synclayer-source.json actualizado.",  # Fase 8, T3: unica linea nueva
            "Instalacion terminada: escritos=5 IGUAL=0.",
            "Recordatorio: reinicia las sesiones de Claude Code abiertas; no ven agentes nuevos o modificados.",
            "Recordatorio: este instalador no toca settings.json ni CLAUDE.md; ~/.claude/CLAUDE.md debe apuntar a ~/.claude/rules/agentes.md.",
            "Recordatorio: no hay sincronizacion automatica; repite la instalacion cuando cambien los archivos del repositorio.",
        ])

    def test_t4_verification_messages_name_what_they_compare_with(self):
        for level, what in ((5, "el manifiesto"), (3, "lo esperado para el nivel 3"), (1, "lo esperado para el nivel 1")):
            with self.subTest(level=level):
                self.make_level_source()
                if level != 5:
                    self.set_level(level)
                out, err = self.install_ok()
                self.assertIn("Verificado: %d archivo(s) escritos coinciden con %s." % (len(LEVEL_SAMPLE), what), out.splitlines())
                shutil.rmtree(self.target)
                # Paso 7: los bytes escritos no son los esperados (inyectado antes de la escritura): exit 4.
                self.make_level_source()
                if level != 5:
                    self.set_level(level)
                self.patch_script("Write-Atomic $dest $outBytes[$rel] $existing", "$outBytes[$rel] = [byte[]]@(88)",
                                  before=True)
                code, out, err = self.run_install()
                self.assertEqual(code, 4, out + err)
                self.assertIn("el hash del archivo escrito no coincide con %s" % what, err)
                shutil.rmtree(self.target)
                shutil.copyfile(SCRIPT, os.path.join(self.src, "install.ps1"))

    # --- Fase 3, T2 (pendientes): Read-State con lectura unica y claves cerradas en el esquema 1 ---

    def test_t2_read_state_reads_once_with_a_cap_on_what_was_read(self):
        # Prueba estatica: la funcion no mide con FileInfo ni lee con ReadAllBytes; abre una vez (FileShare.Read) y
        # lee como maximo el tope mas uno, como Read-LevelConfig. El limite exacto lo fija la prueba de 1048576 bytes.
        with open(SCRIPT, "rb") as f:
            text = f.read().decode("ascii").replace(chr(13) + chr(10), chr(10))
        body = text.split("function Read-State(", 1)[1].split(chr(10) + "}" + chr(10), 1)[0]
        self.assertNotIn("FileInfo", body)
        self.assertNotIn("ReadAllBytes", body)
        self.assertIn("[System.IO.FileShare]::Read", body)
        self.assertIn("$StateMaxBytes + 1", body)

    def test_t2_schema1_state_with_unknown_keys_is_absent_and_never_actualizar(self):
        old = dict(SAMPLE)
        old["agents/alfa.md"] = b"version anterior\n"
        cases = [("control sin clave extra", None, 0), ("clave extra en la raiz", "root", 3),
                 ("clave extra en una entrada", "entry", 3)]
        for name, where, expected_code in cases:
            with self.subTest(case=name):
                self.make_source()
                oldsrc = os.path.join(self.tmp, "viejo")
                for rel, data in old.items():
                    write(oldsrc, rel, data)
                state = json.loads(manifest_for(oldsrc, sorted(old)))
                if where == "root":
                    state["extra"] = 1
                elif where == "entry":
                    state["files"][0]["extra"] = 1
                write(self.target, "synclayer-manifest.json", (json.dumps(state, indent=2) + "\n").encode("ascii"))
                for rel, data in old.items():
                    write(self.target, rel, data)
                code, out, err = self.run_install("-DryRun")
                self.assertEqual(code, expected_code, out + err)
                if where is None:
                    self.assertEqual(self.states(out)["agents/alfa.md"], "ACTUALIZAR")
                else:
                    self.assertEqual(self.states(out)["agents/alfa.md"], "MODIFICADO")
                    self.assertNotIn("ACTUALIZAR", self.states(out).values())
                    self.assertIn("clave desconocida", err)
                    self.assertIn("Se trata como ausente", err)
                shutil.rmtree(self.target)
                shutil.rmtree(oldsrc)

    # --- T6: avisos de variables de entorno (casos 38 y 39 del plan) ---

    WARN_FORCE = ("aviso: CLAUDE_CODE_SUBAGENT_MODEL_FORCE esta definida: Claude Code ignora el model: de los "
                  "agentes y el nivel %d no cambia el modelo.")
    WARN_EFFORT = "aviso: CLAUDE_CODE_EFFORT_LEVEL esta definida: tiene prioridad sobre el effort: de los agentes."

    def env_warnings(self, err):
        return [l for l in err.splitlines() if "CLAUDE_CODE_" in l]

    def test_t6_case38_warnings_for_each_variable_with_level_1_to_4(self):
        # Nivel 3: las cuatro combinaciones en los dos modos. Niveles 1, 2 y 4: solo «ambas» en -DryRun
        # (la condicion es la misma para todo nivel 1 a 4; el nivel va en el texto del aviso de FORCE).
        secret = "SECRETO-12345"
        both = {ENV_FORCE: secret, ENV_EFFORT: secret}
        combos = [
            ("solo FORCE", {ENV_FORCE: secret}, [self.WARN_FORCE]),
            ("solo EFFORT", {ENV_EFFORT: secret}, [self.WARN_EFFORT]),
            ("ambas", both, [self.WARN_FORCE, self.WARN_EFFORT]),
            ("ninguna", {}, []),
        ]
        cases = [(3, name, env, expected, mode) for name, env, expected in combos for mode in (["-DryRun"], [])]
        cases += [(level, "ambas", both, [self.WARN_FORCE, self.WARN_EFFORT], ["-DryRun"]) for level in (1, 2, 4)]
        for level, name, env, expected, mode in cases:
            with self.subTest(level=level, combo=name, mode=mode):
                self.make_source(SAMPLE_LEVELS)
                self.write_config(('{"level": %d}' % level).encode("ascii"))
                code, out, err = self.run_install(*mode, env_extra=env)
                self.assertEqual(code, 0, out + err)
                self.assertEqual(self.env_warnings(err), [w % level if "%d" in w else w for w in expected])
                self.assertNotIn(secret, out + err)
                self.assertEqual(self.states(out), {rel: "NUEVO" for rel in SAMPLE})
                if mode:
                    self.assertFalse(os.path.exists(os.path.join(self.target, "agents")))
                shutil.rmtree(self.target)

    def test_t6_case38_warning_does_not_change_exit_code_or_output(self):
        # Con y sin las variables: mismo codigo, mismo stdout, mismo resultado en disco.
        for mode in (["-DryRun"], []):
            with self.subTest(mode=mode):
                results = []
                for env in ({}, {ENV_FORCE: "1", ENV_EFFORT: "high"}):
                    self.make_source(SAMPLE_LEVELS)
                    self.write_config(b'{"level": 3}')
                    code, out, err = self.run_install(*mode, env_extra=env)
                    results.append((code, out, self.tree(self.target)))
                    shutil.rmtree(self.target)
                self.assertEqual(results[0], results[1])

    def test_t6_case38_warnings_come_before_the_dryrun_exit(self):
        # Los avisos salen por stderr en -DryRun (que termina con exit 0) y no cambian el codigo.
        self.make_source(SAMPLE_LEVELS)
        self.write_config(b'{"level": 2}')
        code, out, err = self.run_install("-DryRun", env_extra={ENV_FORCE: "x", ENV_EFFORT: "y"})
        self.assertEqual(code, 0, out + err)
        lines = err.splitlines()
        self.assertIn(self.WARN_FORCE % 2, lines)
        self.assertIn(self.WARN_EFFORT, lines)
        self.assertIn("Modo: -DryRun (no se escribe nada)", out.splitlines())

    def test_t6_case38_value_is_never_printed_and_control_characters_do_not_break(self):
        secret = "SECRETO-12345"
        values = [
            secret,
            "\x1b[31m" + secret + "\x07\x08",
            secret + "\r\n" + secret + "\tfin",
            "é‮" + secret,
            secret * 2000,
        ]
        for i, value in enumerate(values):
            for mode in (["-DryRun"], []):
                with self.subTest(case=i, mode=mode):
                    self.make_source(SAMPLE_LEVELS)
                    self.write_config(b'{"level": 4}')
                    code, out, err = self.run_install(*mode, env_extra={ENV_FORCE: value, ENV_EFFORT: value})
                    self.assertEqual(code, 0, out + err)
                    self.assertEqual(self.env_warnings(err), [self.WARN_FORCE % 4, self.WARN_EFFORT])
                    self.assertNotIn("SECRETO", out + err)
                    self.assertNotIn("\x1b", out + err)
                    self.assertTrue(err.isascii(), repr(err))
                    shutil.rmtree(self.target)

    def test_t6_case38_the_installer_reads_the_override_variables_unchanged(self):
        # Dentro del proceso del instalador, justo antes de salir, las variables siguen como llegaron.
        # (Que el instalador no las defina ni las borre lo exige la prueba estatica de StaticChecks.)
        self.make_source(SAMPLE_LEVELS)
        self.patch_script("# Paso 10:", (
            "[Console]::Out.WriteLine('ENVCHK F=' + [System.Environment]::GetEnvironmentVariable('%s') + "
            "' E=' + [System.Environment]::GetEnvironmentVariable('%s'))" % ENV_OVERRIDE_VARS))
        self.write_config(b'{"level": 3}')
        code, out, err = self.run_install(env_extra={ENV_FORCE: "valorF", ENV_EFFORT: "valorE"})
        self.assertEqual(code, 0, out + err)
        self.assertIn("ENVCHK F=valorF E=valorE", out.splitlines())

    def test_t6_run_install_strips_inherited_override_variables(self):
        # run_install no hereda las variables aunque la sesion que corre la suite las defina.
        self.make_source(SAMPLE_LEVELS)
        self.write_config(b'{"level": 3}')
        saved = {n: os.environ.get(n) for n in ENV_OVERRIDE_VARS}
        try:
            for n in ENV_OVERRIDE_VARS:
                os.environ[n] = "HEREDADO-SECRETO"
            code, out, err = self.run_install("-DryRun")
        finally:
            for n, v in saved.items():
                if v is None:
                    os.environ.pop(n, None)
                else:
                    os.environ[n] = v
        self.assertEqual(code, 0, out + err)
        self.assertEqual(self.env_warnings(err), [])
        self.assertNotIn("HEREDADO", out + err)

    def test_t6_case39_no_warning_with_level_5(self):
        env = {ENV_FORCE: "SECRETO-12345", ENV_EFFORT: "SECRETO-12345"}
        for mode in (["-DryRun"], []):
            for config in (None, b'{"level": 5}', b"{}"):
                with self.subTest(mode=mode, config=config):
                    self.make_source(SAMPLE_LEVELS)
                    if config is not None:
                        self.write_config(config)
                    clean = self.run_install(*mode)
                    code0, out0, err0 = clean
                    snap0 = self.tree(self.target)
                    shutil.rmtree(self.target, ignore_errors=True)
                    if config is not None:
                        self.write_config(config)
                    code, out, err = self.run_install(*mode, env_extra=env)
                    self.assertEqual((code, out, err), clean)
                    self.assertEqual(code, 0, out + err)
                    self.assertEqual(self.env_warnings(err), [])
                    self.assertEqual(self.tree(self.target), snap0)
                    shutil.rmtree(self.target, ignore_errors=True)

    def test_t6_case39_absent_or_empty_string_variable_with_level_3_gives_no_warning(self):
        # Una variable "" pasada desde Python llega al instalador como ausente ($null en PS 5.1): esta
        # prueba fija «ausente / cadena vacia: sin aviso». La otra variable, con valor, si avisa.
        self.make_source(SAMPLE_LEVELS)
        self.write_config(b'{"level": 3}')
        code, out, err = self.run_install("-DryRun", env_extra={ENV_FORCE: "", ENV_EFFORT: ""})
        self.assertEqual(code, 0, out + err)
        self.assertEqual(self.env_warnings(err), [])
        code, out, err = self.run_install("-DryRun", env_extra={ENV_FORCE: "", ENV_EFFORT: "high"})
        self.assertEqual(code, 0, out + err)
        self.assertEqual(self.env_warnings(err), [self.WARN_EFFORT])

    def test_t6_whitespace_only_variable_with_level_3_does_warn(self):
        # Decision fijada: «existe y no esta vacia» (3.8). Solo espacios no es vacia: avisa (T7 lo documenta).
        self.make_source(SAMPLE_LEVELS)
        self.write_config(b'{"level": 3}')
        code, out, err = self.run_install("-DryRun", env_extra={ENV_FORCE: "   ", ENV_EFFORT: "   "})
        self.assertEqual(code, 0, out + err)
        self.assertEqual(self.env_warnings(err), [self.WARN_FORCE % 3, self.WARN_EFFORT])

    def test_t3_config_validation_runs_before_any_write_even_with_a_valid_state(self):
        # Instalacion previa y configuracion invalida despues: nada cambia (ni el estado ni los archivos).
        self.make_source()
        self.install_ok()
        self.update_source("agents/alfa.md", b"alfa nueva\n")
        self.write_config(b'{"level": "x"}')
        before = snapshot(self.target)
        listing = sorted(os.listdir(self.tmp))
        for mode in (["-DryRun"], []):
            code, out, err = self.run_install(*mode)
            self.assertEqual(code, 1, out + err)
            self.assertEqual(snapshot(self.target), before)
            self.assertEqual(sorted(os.listdir(self.tmp)), listing)

    def test_backup_dir_inside_target_exit1_in_both_modes(self):
        self.make_source()
        for name, backup in (("subcarpeta", os.path.join(self.target, "agents", "old")),
                             ("el propio destino", self.target)):
            for mode in (["-DryRun"], []):
                with self.subTest(case=name, mode=mode):
                    code, out, err = self.run_install(*(mode + ["-BackupDir", backup]))
                    self.assertEqual(code, 1, out + err)
                    self.assertIn("dentro de -Target", err)
        self.assertFalse(os.path.exists(self.target))

    def test_backup_dir_sibling_with_same_prefix_is_not_inside_target(self):
        self.make_source()
        code, out, err = self.run_install("-DryRun", "-BackupDir", self.target + "-x")
        self.assertEqual(code, 0, out + err)

    def test_existing_empty_backup_dir_exit1_in_both_modes(self):
        # Un respaldo va en una carpeta nueva: una existente (aunque vacia) se rechaza.
        self.make_source()
        self.preinstall()
        self.update_source("agents/alfa.md", b"alfa 2\n")
        backup = os.path.join(self.tmp, "respaldo")
        os.makedirs(backup)
        before = snapshot(self.target)
        for mode in (["-DryRun"], []):
            with self.subTest(mode=mode):
                code, out, err = self.run_install(*(mode + ["-BackupDir", backup]))
                self.assertEqual(code, 1, out + err)
                self.assertIn("ya existe el respaldo", err)
                self.assertEqual(os.listdir(backup), [])
                self.assertEqual(snapshot(self.target), before)

    def test_home_env_differs_from_powershell_home_warns_which_copy_runs(self):
        self.make_source()
        other = os.path.join(self.tmp, "otro home")
        code, out, err = self.run_install(env_extra={"HOME": other})
        self.assertEqual(code, 0, out + err)
        self.assertIn("aviso: la variable de entorno HOME", err)
        self.assertIn(other, err)
        self.assertIn(self.home, err)
        self.assertIn(other + "/.claude/hooks/agent_guard.py", err)
        self.assertIn(self.home + "/.claude/hooks/agent_guard.py", err)
        self.assertNotIn("aviso", out)

    def test_home_env_equal_to_powershell_home_does_not_warn(self):
        self.make_source()
        out, err = self.install_ok()
        self.assertNotIn("difiere", err)

    @unittest.skipUnless(os.name == "nt", "icacls es de Windows")
    def test_hook_with_explicit_write_ace_for_other_account_warns(self):
        self.make_source()
        self.preinstall()
        hook = os.path.join(self.target, "hooks", "agent_guard.py")
        grant = subprocess.run(["icacls", hook, "/grant", "*S-1-1-0:(W)"], stdin=subprocess.DEVNULL,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if grant.returncode != 0:
            self.skipTest("icacls no pudo conceder la escritura")
        self.addCleanup(subprocess.run, ["icacls", hook, "/remove:g", "*S-1-1-0"],
                        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        out, err = self.install_ok()
        self.assertIn("permisos de escritura explicitos", err)
        self.assertIn("S-1-1-0", err)
        self.assertNotIn("S-1-5-18", err)

    def test_hook_without_foreign_write_ace_does_not_warn(self):
        self.make_source()
        out, err = self.install_ok()
        self.assertNotIn("permisos de escritura", err)

    def test_replace_failure_1177_keeps_the_only_new_copy_and_reports_its_path(self):
        # ERROR_UNABLE_TO_MOVE_REPLACEMENT_2 inyectado en lugar de File.Replace: el temporal no se borra.
        self.make_source()
        self.preinstall()
        self.update_source("agents/alfa.md", b"alfa nueva\n")
        path = os.path.join(self.src, "install.ps1")
        with open(path, "rb") as f:
            text = f.read().decode("ascii")
        call = "[System.IO.File]::Replace($tmp, $Dest, [NullString]::Value)"
        self.assertEqual(text.count(call), 1)
        with open(path, "wb") as f:
            f.write(text.replace(call, "throw (New-Object System.IO.IOException('prueba', -2147023719))").encode("ascii"))
        code, out, err = self.run_install("-BackupDir", os.path.join(self.tmp, "respaldo"))
        self.assertEqual(code, 4, out + err)
        temps = self.leftover_temps()
        self.assertEqual(len(temps), 1, err)
        self.assertIn(os.path.basename(temps[0]), err)
        self.assertIn("no se borra", err)
        with open(temps[0], "rb") as f:
            self.assertEqual(f.read(), b"alfa nueva\n")

    def test_replace_failure_other_code_still_deletes_own_temp(self):
        self.make_source()
        self.preinstall()
        self.update_source("agents/alfa.md", b"alfa nueva\n")
        path = os.path.join(self.src, "install.ps1")
        with open(path, "rb") as f:
            text = f.read().decode("ascii")
        call = "[System.IO.File]::Replace($tmp, $Dest, [NullString]::Value)"
        with open(path, "wb") as f:
            f.write(text.replace(call, "throw (New-Object System.IO.IOException('prueba', -2147024864))").encode("ascii"))
        code, out, err = self.run_install("-BackupDir", os.path.join(self.tmp, "respaldo"))
        self.assertEqual(code, 4, out + err)
        self.assertEqual(self.leftover_temps(), [])
        self.assertNotIn("no se borra", err)

    @unittest.skipUnless(os.name == "nt", "New-Item -ItemType Junction solo en Windows")
    def test_junction_injected_just_before_writing_is_detected_after_exit4(self):
        # La carrera no se cierra (el archivo llega a la carpeta externa), pero ya no termina en exit 0.
        self.make_source()
        os.makedirs(self.outside)
        link = os.path.join(self.target, "hooks")
        self.patch_script("Write-Atomic $dest $outBytes[$rel] $existing",
                          "[void][System.IO.Directory]::CreateDirectory('%s'); New-Item -ItemType Junction -Path '%s' -Value '%s' | Out-Null"
                          % (self.target.replace("'", "''"), link.replace("'", "''"), self.outside.replace("'", "''")),
                          before=True)
        self.addCleanup(lambda: os.path.isdir(link) and os.rmdir(link))
        code, out, err = self.run_install()
        self.assertEqual(code, 4, out + err)
        self.assertIn("punto de reanalisis", err)
        self.assertIn("Aparecio mientras se escribia", err)
        self.assertIn("fallo la copia de hooks/agent_guard.py", err)
        self.assertEqual(os.listdir(self.outside), ["agent_guard.py"])
        self.assertNotIn("Copiado: hooks/agent_guard.py", out)
        self.assertFalse(os.path.exists(os.path.join(self.target, "synclayer-manifest.json")))

    @unittest.skipUnless(os.name == "nt", "New-Item -ItemType Junction solo en Windows")
    def test_junction_injected_at_verification_is_exit4_with_reparse_message(self):
        self.make_source()
        os.makedirs(self.outside)
        hooks = os.path.join(self.target, "hooks")
        self.patch_script("# Paso 8:",
                          "[System.IO.Directory]::Move('%s', '%s'); New-Item -ItemType Junction -Path '%s' -Value '%s' | Out-Null"
                          % (hooks.replace("'", "''"), (hooks + ".real").replace("'", "''"),
                             hooks.replace("'", "''"), self.outside.replace("'", "''")))
        self.addCleanup(lambda: os.path.isdir(hooks) and os.rmdir(hooks))
        code, out, err = self.run_install()
        self.assertEqual(code, 4, out + err)
        self.assertIn("la verificacion posterior fallo", err)
        self.assertIn("punto de reanalisis", err)
        self.assertEqual(os.listdir(self.outside), [])
        self.assertFalse(os.path.exists(os.path.join(self.target, "synclayer-manifest.json")))

    @unittest.skipUnless(os.name == "nt", "New-Item -ItemType Junction solo en Windows")
    def test_junction_at_state_path_injected_at_step9_exit4_nothing_outside(self):
        self.make_source()
        os.makedirs(self.outside)
        link = os.path.join(self.target, "synclayer-manifest.json")
        self.patch_script("# Paso 9:", "New-Item -ItemType Junction -Path '%s' -Value '%s' | Out-Null"
                          % (link.replace("'", "''"), self.outside.replace("'", "''")))
        self.addCleanup(lambda: os.path.isdir(link) and os.rmdir(link))
        code, out, err = self.run_install()
        self.assertEqual(code, 4, out + err)
        self.assertIn("no se pudo escribir synclayer-manifest.json", err)
        self.assertIn("punto de reanalisis", err)
        self.assertEqual(os.listdir(self.outside), [])

    @unittest.skipUnless(os.name == "nt", "New-Item -ItemType Junction solo en Windows")
    def test_target_turned_into_junction_during_state_write_is_exit4(self):
        # Repeticion tras escribir el estado: -Target pasa a ser un enlace justo antes de Write-Atomic.
        self.make_source()
        real = self.target + ".real"
        self.patch_script("Write-Atomic $statePath $stateBytes $stateExists",
                          "[System.IO.Directory]::Move('%s', '%s'); New-Item -ItemType Junction -Path '%s' -Value '%s' | Out-Null"
                          % (self.target.replace("'", "''"), real.replace("'", "''"),
                             self.target.replace("'", "''"), real.replace("'", "''")),
                          before=True)
        self.addCleanup(lambda: os.path.isdir(self.target) and os.rmdir(self.target))
        code, out, err = self.run_install()
        self.assertEqual(code, 4, out + err)
        self.assertIn("Aparecio mientras se escribia", err)
        self.assertTrue(os.path.exists(os.path.join(real, "synclayer-manifest.json")))

    # --- Fase 3, T5: cambios de nivel, ediciones a mano y -Force (casos 31 a 37 y la tabla de situaciones de 3.5) ---
    #
    # Mapa de la tabla «Cómo quedan las situaciones que importan» (3.5) a sus pruebas:
    #   Sin configuracion, destino de la Fase 1 ........ test_t5_situation_phase1_target_without_config_is_igual_and_migrates
    #   Nivel 5 a 3 / 3 a 5 ............................ test_t5_case31_level_changes_are_actualizar_with_backup_and_the_previous_level
    #   Edicion a mano de model: tras instalar ......... test_t5_case32_manual_edit_is_modified_exit3_writes_nothing_and_force_backs_up
    #   Edicion a mano de un agente fijo ............... (la misma, con el revisor, seguridad y el depurador)
    #   Edicion a mano y luego cambio de nivel ......... test_t5_case32_manual_edit_then_level_change_is_modified_for_that_file_only
    #   Cambio de nivel y del origen a la vez .......... test_t5_case34_level_change_and_source_change_together_are_actualizar
    #   Estado schema 1, destino intacto, nivel 3 ...... test_t5_case33_schema1_state_with_intact_destination_at_level_3_is_actualizar
    #   Sin estado, destino del repositorio, nivel 3 ... test_t5_case35_unreadable_absent_or_unknown_state_is_treated_as_absent
    #   Estado ilegible, destino ya en el nivel ........ (la misma)
    #   Estado de otro nivel, archivos ya en el nuevo .. test_t5_state_of_another_level_with_files_already_at_the_new_level_is_igual
    #   HUERFANO con cambio de nivel ................... test_t5_orphan_is_reported_and_kept_on_a_level_change

    PHRASE = "Si cambiaste model: o effort: a mano, usa synclayer-config.json."

    def t5_first_install(self, level):
        files = self.make_level_source()
        if level != 5:
            self.set_level(level)
        self.install_ok()
        return files

    def t5_world(self):
        return snapshot(self.target), sorted(os.listdir(self.tmp))

    def t5_changed(self, files, old_level, new_level):
        old = level_expected(files, old_level)
        new = level_expected(files, new_level)
        return [rel for rel in files if old[rel] != new[rel]]

    def t5_prev_lines(self, out):
        return [l for l in out.splitlines() if l.startswith("Nivel anterior:")]

    def t5_assert_previous_level(self, out, previous):
        """Una sola linea `Nivel anterior: M`, justo despues de la linea `Nivel:`."""
        lines = out.splitlines()
        idx = [n for n, l in enumerate(lines) if l.startswith("Nivel: ")]
        self.assertEqual(len(idx), 1, out)
        self.assertEqual(lines[idx[0] + 1], "Nivel anterior: %d" % previous, out)
        self.assertEqual(self.t5_prev_lines(out), ["Nivel anterior: %d" % previous])

    def t5_path(self, rel):
        return os.path.join(*rel.split("/"))

    def test_t5_case31_level_changes_are_actualizar_with_backup_and_the_previous_level(self):
        files = self.t5_first_install(5)
        previous = 5
        for step, level in enumerate((3, 1, 3, 5)):
            # `previous` avanza antes de las aserciones; si el paso falla, se resincroniza el destino con -Force
            # para que los pasos siguientes no fallen en cascada por un punto de partida equivocado.
            prior, previous = previous, level
            ok = False
            with self.subTest(step=step, previous=prior, level=level):
                self.set_level(level)
                backup = os.path.join(self.tmp, "respaldo%d" % step)
                old = level_expected(files, prior)
                changed = self.t5_changed(files, prior, level)
                self.assertTrue(changed)
                old_state = read(self.target, self.STATE)
                wanted = {rel: ("ACTUALIZAR" if rel in changed else "IGUAL") for rel in files}
                before = self.t5_world()
                code, out, err = self.run_install("-DryRun", "-BackupDir", backup)
                self.assertEqual(code, 0, out + err)
                self.t5_assert_previous_level(out, prior)
                self.assertEqual(self.states(out), wanted)
                self.assertIn("Respaldo: ", out)
                self.assertEqual(self.t5_world(), before)
                self.assertFalse(os.path.exists(backup))
                out, err = self.install_ok("-BackupDir", backup)
                self.t5_assert_previous_level(out, prior)
                self.assertEqual(self.states(out), wanted)
                self.assert_level_installed(files, level)
                saved = self.tree(backup)
                self.assertEqual(sorted(saved), sorted([self.t5_path(r) for r in changed] + [self.STATE]))
                for rel in changed:
                    self.assertEqual(saved[self.t5_path(rel)], old[rel], rel)
                self.assertEqual(saved[self.STATE], old_state)
                ok = True
            if not ok:
                self.run_install("-Force", "-BackupDir", os.path.join(self.tmp, "resync%d" % step))
        for rel, data in files.items():
            self.assertEqual(read(self.target, rel), data, rel)

    def test_t5_the_previous_level_line_appears_only_when_a_valid_state_has_another_level(self):
        self.make_level_source()
        self.set_level(3)
        code, out, err = self.run_install("-DryRun")
        self.assertEqual(code, 0, out + err)
        self.assertEqual(self.t5_prev_lines(out), [], "sin estado")
        self.install_ok()
        code, out, err = self.run_install("-DryRun")
        self.assertEqual(self.t5_prev_lines(out), [], "mismo nivel")
        out, err = self.install_ok()
        self.assertEqual(self.t5_prev_lines(out), [], "mismo nivel, ejecucion real")
        self.set_level(4)
        code, out, err = self.run_install("-DryRun")
        self.t5_assert_previous_level(out, 3)
        # un estado con niveles mezclados (no lo escribe este instalador) no dice un nivel anterior
        state = json.loads(read(self.target, self.STATE))
        state["files"][0]["level"] = 2
        write(self.target, self.STATE, (json.dumps(state, indent=2) + "\n").encode("ascii"))
        code, out, err = self.run_install("-DryRun")
        self.assertEqual(code, 0, out + err)
        self.assertEqual(self.t5_prev_lines(out), [], "niveles mezclados")

    def test_t5_situation_phase1_target_without_config_is_igual_and_migrates(self):
        files = self.make_level_source()
        for rel, data in files.items():
            write(self.target, rel, data)
        self.write_state(files, schema=1)
        old_state = read(self.target, self.STATE)
        backup = os.path.join(self.tmp, "respaldo")
        for mode in (["-DryRun"], []):
            code, out, err = self.run_install(*mode, "-BackupDir", backup)
            self.assertEqual(code, 0, out + err)
            self.assertEqual(set(self.states(out).values()), {"IGUAL"})
            self.assertEqual(self.t5_prev_lines(out), [], "el esquema 1 es el nivel 5: no hay nivel anterior")
            self.assertIn("Nivel: 5 (por defecto", out)
        self.assert_level_installed(files, 5)
        self.assertEqual(self.tree(backup), {self.STATE: old_state})

    def test_t5_case32_manual_edit_is_modified_exit3_writes_nothing_and_force_backs_up(self):
        combos = [(5, f"agents/{nm.PLANNER}.md"), (5, f"agents/{nm.REVIEWER}.md"), (3, f"agents/{nm.PLANNER}.md"), (3, f"agents/{nm.REVIEWER}.md"),
                  (3, f"agents/{nm.SECURITY}.md"), (3, f"agents/{nm.DEBUGGER}.md"), (3, f"agents/{nm.DEVELOPER}.md"),
                  (1, f"agents/{nm.PLANNER}.md"), (1, f"agents/{nm.REVIEWER}.md")]
        for n, (level, rel) in enumerate(combos):
            with self.subTest(level=level, rel=rel):
                shutil.rmtree(self.target, ignore_errors=True)
                files = self.t5_first_install(5)
                if level != 5:
                    # la edicion llega despues de un cambio de nivel, no de una instalacion limpia
                    self.set_level(level)
                    self.install_ok()
                expected = level_expected(files, level)
                edited = read(self.target, rel).replace(b"\nmodel: ", b"\nmodel: manual-", 1)
                self.assertNotEqual(edited, expected[rel])
                write(self.target, rel, edited)
                before = self.t5_world()
                for mode in (["-DryRun"], []):
                    code, out, err = self.run_install(*mode)
                    self.assertEqual(code, 3, out + err)
                    self.assertEqual(self.states(out), {r: ("MODIFICADO" if r == rel else "IGUAL") for r in files})
                    self.assertIn(self.PHRASE, err)
                    self.assertEqual(self.t5_world(), before)
                backup = os.path.join(self.tmp, "respaldo%d" % n)
                self.install_ok("-Force", "-BackupDir", backup)
                self.assertEqual(self.tree(backup), {self.t5_path(rel): edited})
                self.assertEqual(read(self.target, rel), expected[rel])
                self.assert_level_installed(files, level)
                shutil.rmtree(self.target)

    def test_t5_case32_manual_edit_then_level_change_is_modified_for_that_file_only(self):
        files = self.t5_first_install(3)
        rel = f"agents/{nm.PLANNER}.md"
        old = level_expected(files, 3)
        edited = read(self.target, rel).replace(b"\nmodel: ", b"\nmodel: manual-", 1)
        write(self.target, rel, edited)
        old_state = read(self.target, self.STATE)
        self.set_level(1)
        changed = self.t5_changed(files, 3, 1)
        self.assertIn(rel, changed)
        self.assertGreater(len(changed), 1)
        wanted = {r: ("MODIFICADO" if r == rel else ("ACTUALIZAR" if r in changed else "IGUAL")) for r in files}
        before = self.t5_world()
        for mode in (["-DryRun"], []):
            code, out, err = self.run_install(*mode)
            self.assertEqual(code, 3, out + err)
            self.assertEqual(self.states(out), wanted)
            self.assertIn(self.PHRASE, err)
            self.assertEqual(self.t5_world(), before, "ni los ACTUALIZAR se escriben si hay un MODIFICADO")
        backup = os.path.join(self.tmp, "respaldo")
        self.install_ok("-Force", "-BackupDir", backup)
        saved = self.tree(backup)
        self.assertEqual(sorted(saved), sorted([self.t5_path(r) for r in changed] + [self.STATE]))
        self.assertEqual(saved[self.t5_path(rel)], edited)
        for r in changed:
            if r != rel:
                self.assertEqual(saved[self.t5_path(r)], old[r], r)
        self.assertEqual(saved[self.STATE], old_state)
        self.assert_level_installed(files, 1)

    def test_t5_case33_schema1_state_with_intact_destination_at_level_3_is_actualizar(self):
        files = self.make_level_source()
        for rel, data in files.items():
            write(self.target, rel, data)
        self.write_state(files, schema=1)
        self.set_level(3)
        old_state = read(self.target, self.STATE)
        self.assertEqual(json.loads(old_state)["schema"], 1)
        changed = self.t5_changed(files, 5, 3)
        self.assertTrue(changed)
        wanted = {rel: ("ACTUALIZAR" if rel in changed else "IGUAL") for rel in files}
        backup = os.path.join(self.tmp, "respaldo")
        before = self.t5_world()
        code, out, err = self.run_install("-DryRun", "-BackupDir", backup)
        self.assertEqual(code, 0, out + err)
        self.assertEqual(self.states(out), wanted)
        self.t5_assert_previous_level(out, 5)
        self.assertEqual(self.t5_world(), before)
        out, err = self.install_ok("-BackupDir", backup)
        self.assertEqual(self.states(out), wanted)
        self.assertEqual(json.loads(read(self.target, self.STATE))["schema"], 2)
        self.assert_level_installed(files, 3)
        saved = self.tree(backup)
        self.assertEqual(sorted(saved), sorted([self.t5_path(r) for r in changed] + [self.STATE]))
        for rel in changed:
            self.assertEqual(saved[self.t5_path(rel)], files[rel], rel)
        self.assertEqual(saved[self.STATE], old_state)

    def test_t5_case34_level_change_and_source_change_together_are_actualizar(self):
        files = self.t5_first_install(5)
        new = dict(files)
        new[f"agents/{nm.PLANNER}.md"] = agent_md(nm.PLANNER, "claude-fable-5-2", before=["version: 2"])
        new[f"agents/{nm.DEVELOPER}.md"] = agent_md(nm.DEVELOPER, "sonnet", before=["version: 2"])
        new[f"agents/{nm.REVIEWER}.md"] = agent_md(nm.REVIEWER, "opus", before=["version: 2"])
        new["rules/agentes.md"] = b"reglas 2\n" + lr.catalog_fixture("rules").encode("ascii")
        self.make_level_source(new)
        self.set_level(3)
        old = level_expected(files, 5)
        want = level_expected(new, 3)
        changed = [rel for rel in new if old[rel] != want[rel]]
        for rel in (f"agents/{nm.PLANNER}.md", f"agents/{nm.DEVELOPER}.md", f"agents/{nm.REVIEWER}.md", "rules/agentes.md", f"agents/{nm.WRITER}.md"):
            self.assertIn(rel, changed)
        backup = os.path.join(self.tmp, "respaldo")
        wanted = {rel: ("ACTUALIZAR" if rel in changed else "IGUAL") for rel in new}
        before = self.t5_world()
        code, out, err = self.run_install("-DryRun", "-BackupDir", backup)
        self.assertEqual(code, 0, out + err)
        self.assertEqual(self.states(out), wanted)
        self.t5_assert_previous_level(out, 5)
        self.assertEqual(self.t5_world(), before)
        self.assertFalse(os.path.exists(backup))
        out, err = self.install_ok("-BackupDir", backup)
        self.assertEqual(self.states(out), wanted)
        self.t5_assert_previous_level(out, 5)
        self.assert_level_installed(new, 3)
        self.assertIn(b"version: 2", read(self.target, f"agents/{nm.DEVELOPER}.md"))
        saved = self.tree(backup)
        self.assertEqual(sorted(saved), sorted([self.t5_path(r) for r in changed] + [self.STATE]))
        for rel in changed:
            self.assertEqual(saved[self.t5_path(rel)], old[rel], rel)

    def t5_bad_state(self, kind):
        """Escribe en el destino un estado que el instalador no puede usar (o ninguno)."""
        if kind == "absent":
            return
        if kind == "ilegible":
            data = b"{ esto no es json"
        elif kind == "schema3":
            data = b'{"schema": 3, "algorithm": "sha256", "eol": "lf", "files": []}'
        else:
            state = json.loads(lr.state_for(read(self.src, "install-manifest.json")))
            state["files"][0]["written"] = "no-es-hexadecimal"
            data = (json.dumps(state, indent=2) + "\n").encode("ascii")
        write(self.target, self.STATE, data)

    def test_t5_case35_unreadable_absent_or_unknown_state_is_treated_as_absent(self):
        variants = [("absent", 3), ("absent", 1), ("ilegible", 3), ("ilegible", 1), ("schema3", 3), ("written", 3)]
        for n, (kind, level) in enumerate(variants):
            with self.subTest(state=kind, level=level):
                shutil.rmtree(self.target, ignore_errors=True)
                files = self.make_level_source()
                self.set_level(level)
                # (a) el destino ya esta en el nivel pedido: IGUAL, el estado se reescribe y no se respalda
                for rel, data in level_expected(files, level).items():
                    write(self.target, rel, data)
                self.t5_bad_state(kind)
                backup = os.path.join(self.tmp, "respaldo-a%d" % n)
                out, err = self.install_ok("-BackupDir", backup)
                self.assertEqual(set(self.states(out).values()), {"IGUAL"})
                self.assertIn("escritos=0", out)
                self.assertEqual(self.t5_prev_lines(out), [])
                self.assertEqual("Se trata como ausente" in err, kind != "absent", err)
                self.assertFalse(os.path.exists(backup))
                self.assert_level_installed(files, level)
                shutil.rmtree(self.target)
                # (b) el destino tiene los bytes del repositorio: lo que difiere del esperado es MODIFICADO,
                # nunca ACTUALIZAR (sin estado valido no se reconoce ningun archivo como propio)
                self.set_level(level)
                for rel, data in level_expected(files, 5).items():
                    write(self.target, rel, data)
                self.t5_bad_state(kind)
                changed = self.t5_changed(files, 5, level)
                self.assertTrue(changed)
                wanted = {rel: ("MODIFICADO" if rel in changed else "IGUAL") for rel in files}
                before = self.t5_world()
                for mode in (["-DryRun"], []):
                    code, out, err = self.run_install(*mode)
                    self.assertEqual(code, 3, out + err)
                    self.assertEqual(self.states(out), wanted)
                    self.assertNotIn("ACTUALIZAR ", out)
                    self.assertIn(self.PHRASE, err)
                    self.assertEqual(self.t5_prev_lines(out), [])
                    self.assertEqual(self.t5_world(), before)
                backup = os.path.join(self.tmp, "respaldo-b%d" % n)
                self.install_ok("-Force", "-BackupDir", backup)
                saved = self.tree(backup)
                self.assertEqual(sorted(saved), sorted(self.t5_path(r) for r in changed), "un estado invalido no se respalda")
                for rel in changed:
                    self.assertEqual(saved[self.t5_path(rel)], files[rel], rel)
                self.assert_level_installed(files, level)
                shutil.rmtree(self.target)

    def test_t5_state_of_another_level_with_files_already_at_the_new_level_is_igual(self):
        files = self.make_level_source()
        for rel, data in level_expected(files, 3).items():
            write(self.target, rel, data)
        old_state = lr.state_for(read(self.src, "install-manifest.json"), None, 5)
        write(self.target, self.STATE, old_state)
        self.set_level(3)
        backup = os.path.join(self.tmp, "respaldo")
        out, err = self.install_ok("-BackupDir", backup)
        self.assertEqual(set(self.states(out).values()), {"IGUAL"})
        self.assertIn("escritos=0", out)
        self.t5_assert_previous_level(out, 5)
        self.assert_level_installed(files, 3)
        self.assertEqual(self.tree(backup), {self.STATE: old_state})

    def test_t5_orphan_is_reported_and_kept_on_a_level_change(self):
        files = self.make_level_source()
        old = dict(files)
        old["agents/viejo.md"] = b"de una version anterior\n"
        for rel, data in old.items():
            write(self.target, rel, data)
        self.write_state(old)
        self.set_level(3)
        changed = self.t5_changed(files, 5, 3)
        code, out, err = self.run_install("-DryRun", "-BackupDir", os.path.join(self.tmp, "respaldo-dry"))
        self.assertEqual(code, 0, out + err)
        out, err = self.install_ok("-BackupDir", os.path.join(self.tmp, "respaldo"))
        wanted = {rel: ("ACTUALIZAR" if rel in changed else "IGUAL") for rel in files}
        wanted["agents/viejo.md"] = "HUERFANO"
        self.assertEqual(self.states(out), wanted)
        self.t5_assert_previous_level(out, 5)
        self.assertEqual(read(self.target, "agents/viejo.md"), b"de una version anterior\n")

    def test_t5_case36_hook_goes_first_in_a_level_change_that_also_updates_the_hook(self):
        files = self.t5_first_install(5)
        new = dict(files)
        new["hooks/agent_guard.py"] = b"print('guard 2')\n"
        self.make_level_source(new)
        self.set_level(3)
        backup = os.path.join(self.tmp, "respaldo")
        out, err = self.install_ok("-BackupDir", backup)
        copied = [l[len("Copiado: "):] for l in out.splitlines() if l.startswith("Copiado: ")]
        saved = [l[len("Respaldado: "):] for l in out.splitlines() if l.startswith("Respaldado: ")]
        self.assertEqual(copied[0], "hooks/agent_guard.py", out)
        self.assertEqual(saved[0], "hooks/agent_guard.py", out)
        self.assertIn(f"agents/{nm.PLANNER}.md", copied[1:])
        self.assertEqual(sorted(copied), sorted(r for r in new if level_expected(files, 5)[r] != level_expected(new, 3)[r]))
        self.assert_level_installed(new, 3)

    def test_t5_case37_destination_in_crlf_with_the_content_of_the_level_is_igual_and_not_rewritten(self):
        files = self.t5_first_install(3)
        for rel, data in level_expected(files, 3).items():
            write(self.target, rel, data.replace(b"\n", b"\r\n"))
        snap = snapshot(self.target)
        listing = sorted(os.listdir(self.tmp))
        out, err = self.install_ok()
        self.assertEqual(set(self.states(out).values()), {"IGUAL"})
        self.assertIn("escritos=0", out)
        self.assertEqual(snapshot(self.target), snap)
        self.assertEqual(sorted(os.listdir(self.tmp)), listing)
        # con un estado que dice otro nivel: los archivos que ya coinciden en CRLF siguen siendo IGUAL
        write(self.target, self.STATE, lr.state_for(read(self.src, "install-manifest.json"), None, 5))
        for rel in (f"agents/{nm.PLANNER}.md", f"agents/{nm.WRITER}.md"):
            write(self.target, rel, level_expected(files, 3)[rel].replace(b"\n", b"\r\n"))
        backup = os.path.join(self.tmp, "respaldo")
        out, err = self.install_ok("-BackupDir", backup)
        self.assertEqual(set(self.states(out).values()), {"IGUAL"})
        self.assertEqual(read(self.target, f"agents/{nm.PLANNER}.md"), level_expected(files, 3)[f"agents/{nm.PLANNER}.md"].replace(b"\n", b"\r\n"))
        self.assert_state(3, level_hashes(files, 3))
        self.assertEqual(sorted(self.tree(backup)), [self.STATE])


    # --- Cierre de la Fase 3 (agente de pruebas): huecos de borde no cubiertos por los casos 1 a 40 ---

    def test_g1_removing_the_config_after_level_3_returns_to_the_repository_bytes(self):
        # Nivel por defecto (sin archivo) sobre un estado de nivel 3: es el nivel 5, no «el mismo nivel».
        files = self.t5_first_install(3)
        os.remove(os.path.join(self.target, self.CONFIG))
        changed = self.t5_changed(files, 3, 5)
        self.assertTrue(changed)
        wanted = {rel: ("ACTUALIZAR" if rel in changed else "IGUAL") for rel in files}
        code, out, err = self.run_install("-DryRun", "-BackupDir", os.path.join(self.tmp, "respaldo-dry"))
        self.assertEqual(code, 0, out + err)
        self.assertIn("Nivel: 5 (por defecto", out)
        self.t5_assert_previous_level(out, 3)
        self.assertEqual(self.states(out), wanted)
        out, err = self.install_ok("-BackupDir", os.path.join(self.tmp, "respaldo"))
        self.assertEqual(self.states(out), wanted)
        self.assert_level_installed(files, 5)
        for rel, data in files.items():
            self.assertEqual(read(self.target, rel), data, rel)

    def test_g2_level_3_with_a_readonly_destination_exit1_in_both_modes_writes_nothing(self):
        files = self.t5_first_install(5)
        self.set_level(3)
        self.make_readonly(f"agents/{nm.PLANNER}.md")
        before = snapshot(self.target)
        backup = os.path.join(self.tmp, "respaldo")
        for mode in (["-DryRun"], []):
            with self.subTest(mode=mode):
                code, out, err = self.run_install(*(mode + ["-BackupDir", backup]))
                self.assertEqual(code, 1, out + err)
                self.assertIn("solo lectura", err)
                self.assertIn(f"{nm.PLANNER}.md", err)
                self.assertEqual(snapshot(self.target), before)
                self.assertFalse(os.path.exists(backup))
        self.assertEqual(read(self.target, f"agents/{nm.PLANNER}.md"), files[f"agents/{nm.PLANNER}.md"])

    def test_g3_a_manifest_without_the_fixed_agents_installs_at_level_3(self):
        files = {rel: data for rel, data in LEVEL_SAMPLE.items()
                 if rel not in [f"agents/{role}.md" for role in nm.FIXED]}
        self.make_level_source(files)
        self.set_level(3)
        code, out, err = self.run_install("-DryRun")
        self.assertEqual(code, 0, out + err)
        self.assertEqual(len([l for l in out.splitlines() if l.startswith("Ajuste:")]), 6)
        self.install_ok()
        self.assert_level_installed(files, 3)
        for name in nm.FIXED:
            self.assertFalse(os.path.exists(os.path.join(self.target, "agents", name + ".md")))

    def test_g4_reinstall_after_exit4_at_level_3_needs_force_for_the_corrupted_file_only(self):
        files = self.make_level_source()
        self.set_level(3)
        planner_path = os.path.join(self.target, "agents", f"{nm.PLANNER}.md").replace("'", "''")
        self.patch_script("# Paso 8:", "[System.IO.File]::AppendAllText('%s', 'x')" % planner_path)
        code, out, err = self.run_install()
        self.assertEqual(code, 4, out + err)
        self.assertFalse(os.path.exists(os.path.join(self.target, self.STATE)))
        shutil.copyfile(SCRIPT, os.path.join(self.src, "install.ps1"))
        # sin estado, lo que difiere de lo esperado es MODIFICADO (regla vigente): solo el planificador
        code, out, err = self.run_install()
        self.assertEqual(code, 3, out + err)
        self.assertEqual(self.states(out), {r: ("MODIFICADO" if r == f"agents/{nm.PLANNER}.md" else "IGUAL") for r in files})
        backup = os.path.join(self.tmp, "respaldo")
        self.install_ok("-Force", "-BackupDir", backup)
        self.assertEqual(sorted(self.tree(backup)), [os.path.join("agents", f"{nm.PLANNER}.md")])
        self.assert_level_installed(files, 3)

    def test_g5_environment_warnings_and_exit_3_come_together_without_the_value(self):
        files = self.t5_first_install(3)
        edited = read(self.target, f"agents/{nm.PLANNER}.md").replace(b"\nmodel: ", b"\nmodel: manual-", 1)
        write(self.target, f"agents/{nm.PLANNER}.md", edited)
        secret = "SECRETO-98765"
        for mode in (["-DryRun"], []):
            with self.subTest(mode=mode):
                code, out, err = self.run_install(*mode, env_extra={ENV_FORCE: secret, ENV_EFFORT: secret})
                self.assertEqual(code, 3, out + err)
                self.assertEqual(len(self.env_warnings(err)), 2, err)
                self.assertIn(self.PHRASE, err)
                self.assertNotIn(secret, out + err)
                self.assertEqual(read(self.target, f"agents/{nm.PLANNER}.md"), edited)

    def test_g6_dryrun_with_every_state_at_once_at_level_3(self):
        files = self.make_level_source()
        old = dict(files)
        old["agents/viejo.md"] = b"de una version anterior\n"
        for rel, data in old.items():
            write(self.target, rel, data)
        self.write_state(old)
        os.remove(os.path.join(self.target, "agents", f"{nm.WRITER}.md"))
        write(self.target, f"agents/{nm.DEVELOPER}.md", b"editado a mano\n")
        self.set_level(3)
        changed = self.t5_changed(files, 5, 3)
        self.assertIn(f"agents/{nm.PLANNER}.md", changed)
        self.assertIn(f"agents/{nm.WRITER}.md", changed)
        self.assertNotIn(f"agents/{nm.DEVELOPER}.md", changed)
        wanted = {rel: ("ACTUALIZAR" if rel in changed else "IGUAL") for rel in files}
        wanted[f"agents/{nm.WRITER}.md"] = "NUEVO"
        wanted[f"agents/{nm.DEVELOPER}.md"] = "MODIFICADO"
        wanted["agents/viejo.md"] = "HUERFANO"
        counts = {k: list(wanted.values()).count(k) for k in ("NUEVO", "IGUAL", "ACTUALIZAR", "MODIFICADO", "HUERFANO")}
        before = self.t5_world()
        code, out, err = self.run_install("-DryRun", "-BackupDir", os.path.join(self.tmp, "respaldo"))
        self.assertEqual(code, 3, out + err)
        self.assertEqual(self.states(out), wanted)
        self.assertIn("Resumen: NUEVO=%(NUEVO)d IGUAL=%(IGUAL)d ACTUALIZAR=%(ACTUALIZAR)d MODIFICADO=%(MODIFICADO)d "
                      "HUERFANO=%(HUERFANO)d" % counts, out)
        self.assertEqual(len([l for l in out.splitlines() if l.startswith("Ajuste:")]), 6)
        self.t5_assert_previous_level(out, 5)
        self.assertEqual(self.t5_world(), before)

    # --- Cierre de la Fase 3: salida acotada, hueco envolvente y __type en el estado ---

    def test_t6c_hostile_state_with_huge_key_or_path_gives_bounded_stderr(self):
        # Entrada no confiable: una clave o una ruta de cientos de miles de caracteres no debe volcarse entera a stderr.
        self.make_source()
        for rel, data in SAMPLE.items():
            write(self.target, rel, data)

        def base():
            return json.loads(lr.state_for(read(self.src, "install-manifest.json")))

        def key():
            s = base()
            s["files"][0]["k" * 450000] = 1
            return s

        def path_not_allowed():
            s = base()
            s["files"][0]["path"] = "agents/" + "A" * 450000 + ".md"
            return s

        def path_with_dots():
            s = base()
            s["files"][0]["path"] = "x" * 450000 + ".."
            return s

        for name, build in (("clave desconocida en una entrada", key), ("ruta fuera de la lista", path_not_allowed),
                            ("ruta con ..", path_with_dots)):
            with self.subTest(case=name):
                raw = self.dump_state(build())
                self.assertGreater(len(raw), 400000)
                self.assertLess(len(raw), 1048576)
                code, out, err = self.run_install("-DryRun")
                self.assertEqual(code, 0, out + err)
                self.assertIn("Se trata como ausente", err)
                self.assertLess(len(err.encode("utf-8")), 1000, len(err))
        # el mismo tope en el manifiesto del origen
        for name, bad in (("ruta fuera de la lista", "agents/" + "A" * 450000 + ".md"), ("ruta con ..", "x" * 450000 + "..")):
            with self.subTest(case="manifiesto: " + name):
                m = json.loads(read(self.src, "install-manifest.json"))
                m["files"][0]["path"] = bad
                write(self.src, "install-manifest.json", json.dumps(m).encode("ascii"))
                code, out, err = self.run_install("-DryRun")
                self.assertEqual(code, 1, out + err)
                self.assertLess(len(err.encode("utf-8")), 1000, len(err))

    def test_t6c_valid_hooks_block_after_model_is_still_rendered(self):
        hooks = ["hooks:", "  PreToolUse:", '    - matcher: "Write"', "      hooks: [a, b]"]
        for level in (3, 1):
            with self.subTest(level=level):
                files = dict(LEVEL_SAMPLE)
                files[f"agents/{nm.PLANNER}.md"] = agent_md(nm.PLANNER, "claude-fable-5-2", after=hooks)
                self.make_level_source(files)
                self.set_level(level)
                self.install_ok()
                self.assert_level_installed(files, level)
                got = read(self.target, f"agents/{nm.PLANNER}.md")
                self.assertIn(("\n".join(hooks) + "\n").encode("ascii"), got)
                shutil.rmtree(self.target)

    def test_t6c_type_key_in_a_state_makes_it_absent_never_actualizar(self):
        # ConvertFrom-Json de 5.1 descarta __type antes de la lista cerrada de claves: se rechaza en el texto (como en la
        # configuracion). Control: el mismo estado sin __type da ACTUALIZAR; con __type, MODIFICADO (estado ausente).
        self.update_source("agents/alfa.md", b"alfa nueva\n")
        old = dict(SAMPLE)
        old["agents/alfa.md"] = b"alfa vieja\n"
        for rel, data in old.items():
            write(self.target, rel, data)
        self.write_state(old)
        clean = read(self.target, self.STATE).decode("ascii")
        code, out, err = self.run_install("-DryRun")
        self.assertEqual(self.states(out)["agents/alfa.md"], "ACTUALIZAR", out + err)
        variants = [
            ("raiz", clean.replace("{\n", '{\n  "__type": "x",\n', 1)),
            ("raiz escrito con escapes", clean.replace("{\n", '{\n  "\\u005f\\u005ftype": "x",\n', 1)),
            ("raiz con una letra escapada", clean.replace("{\n", '{\n  "__t\\u0079pe": "x",\n', 1)),
            ("en una entrada", clean.replace('"path": "agents/alfa.md",', '"__type": "x", "path": "agents/alfa.md",', 1)),
        ]
        schema1 = json.loads(read(self.src, "install-manifest.json"))
        variants.append(("esquema 1", json.dumps(dict(schema1, __type="x"), indent=2)))
        for name, text in variants:
            with self.subTest(case=name):
                self.assertNotEqual(text, clean)
                write(self.target, self.STATE, text.encode("ascii"))
                code, out, err = self.run_install("-DryRun")
                self.assertEqual(code, 3, out + err)
                self.assertEqual(self.states(out)["agents/alfa.md"], "MODIFICADO")
                self.assertNotIn("ACTUALIZAR ", out)
                self.assertIn("Se trata como ausente", err)
                self.assertIn("__type", err)

    # --- Fase 4, T2: clave aliases de synclayer-config.json (lectura, validacion V1 a V8 y lineas Alias:; casos 9 a
    # 19 del plan). T5 retiro la guarda temporal de T2: una tabla efectiva valida ya se aplica de punta a punta. ---

    CONFIG_ERR = "error: synclayer-config.json no es valido: "
    ALIAS_NINE = {nm.PLANNER: "mapa", nm.REVIEWER: "revisor", nm.DEBUGGER: "cazador", nm.DEVELOPER: "dev", nm.ANALYST: "guia",
                  nm.RESEARCHER: "explorador", nm.WRITER: "redactor", nm.QA: "amigo-qa", nm.SECURITY: "guardia"}

    def alias_config(self, aliases, level=None):
        obj = {}
        if level is not None:
            obj["level"] = level
        obj["aliases"] = aliases
        return json.dumps(obj).encode("ascii")

    def assert_quiet_failure(self, code, out, err, before, listing):
        """Nada escrito ni respaldado: ni el destino ni la carpeta temporal cambian."""
        self.assertEqual(code, 1, out + err)
        self.assertNotIn("Copiado", out)
        self.assertEqual(snapshot(self.target), before)
        self.assertEqual(sorted(os.listdir(self.tmp)), listing)
        self.assertTrue(err.isascii(), repr(err))
        self.assertFalse(any(ord(c) < 0x20 and c not in "\r\n" for c in err + out), repr(err + out))

    def alias_transform_error(self, files, aliases):
        """La referencia independiente (aliases_ref) aplicada a los archivos del manifiesto: el primer archivo cuya
        transformacion falla (ValueError) o None."""
        for rel in sorted(files):
            m = re.match(r"^agents/([a-z0-9_-]+)\.md$", rel)
            try:
                if m and m.group(1) in ar.roles():
                    ar.transform_agent(files[rel], m.group(1), aliases)
                elif rel in ("rules/agentes.md", "docs/agentes.md"):
                    ar.transform_doc(files[rel], aliases)
            except ValueError:
                return rel
        return None

    def assert_alias_verdict(self, aliases, files=None, modes=(["-DryRun"],), raw=None):
        """El veredicto del instalador es el de la referencia independiente (aliases_ref): el mismo motivo si la tabla
        es invalida; si es valida y la tabla efectiva no esta vacia, exit 0 (o exit 1 con el error de transformacion
        si la referencia tambien falla); si esta vacia, exit 0 sin linea Alias:. Nunca se escribe nada en los casos
        de error."""
        files = SAMPLE if files is None else files
        self.make_source(files)
        self.write_config(self.alias_config(aliases) if raw is None else raw)
        expected = ar.validate_table(aliases, manifest_paths=sorted(files))
        effective = isinstance(aliases, dict) and bool(ar.effective(aliases))
        failing = self.alias_transform_error(files, aliases) if expected is None and effective else None
        before = snapshot(self.target)
        listing = sorted(os.listdir(self.tmp))
        for mode in modes:
            with self.subTest(aliases=repr(aliases)[:80], mode=mode):
                code, out, err = self.run_install(*mode)
                if expected is None and failing is None:
                    self.assertEqual(code, 0, out + err)
                    self.assertEqual("Alias:" in out, effective)
                    if "-DryRun" in mode:
                        self.assertEqual(snapshot(self.target), before)
                    else:
                        shutil.rmtree(self.target)
                        self.write_config(self.alias_config(aliases) if raw is None else raw)
                        before = snapshot(self.target)
                    continue
                self.assert_quiet_failure(code, out, err, before, listing)
                if expected is None:
                    self.assertTrue(err.startswith("error: no se pueden aplicar los alias a " + failing + ": "), err)
                    self.assertTrue(err.strip().endswith(". No se escribio nada."), err)
                else:
                    self.assertEqual(err.strip(), self.CONFIG_ERR + expected + ". No se escribio nada.")

    def test_t2_case9_no_aliases_or_empty_or_own_role_is_identical_to_today(self):
        # Casos 9 y 15: sin `aliases`, con `{}` y con cada alias igual a su propio rol (tabla efectiva vacia)
        # dan stdout, stderr, destino y estado identicos byte a byte; ninguna linea Alias:.
        own = json.dumps({"level": 5, "aliases": {r: r for r in ar.roles()}}).encode("ascii")
        for mode in (["-DryRun"], []):
            results = {}
            for name, cfg in (("base", b'{"level": 5}'), ("vacio", b'{"level": 5, "aliases": {}}'),
                              ("propio", (b'{"level": 5, "aliases": {"' + nm.DEVELOPER.encode() + b'": "' + nm.DEVELOPER.encode() + b'"}}')), ("nueve propios", own)):
                with self.subTest(case=name, mode=mode):
                    self.make_source()
                    self.write_config(cfg)
                    code, out, err = self.run_install(*mode)
                    self.assertEqual(code, 0, out + err)
                    self.assertNotIn("Alias:", out)
                    tree = self.tree(self.target)
                    tree.pop(self.CONFIG)
                    results[name] = (code, out, err, tree)
                    shutil.rmtree(self.target)
            for name, got in results.items():
                with self.subTest(compare=name, mode=mode):
                    self.assertEqual(got, results["base"])

    def test_t2_case9_without_config_equals_empty_aliases_except_the_level_origin(self):
        self.make_source()
        code, out0, err0 = self.run_install("-DryRun")
        self.assertEqual(code, 0, out0 + err0)
        self.write_config(b'{"aliases": {}}')
        code, out1, err1 = self.run_install("-DryRun")
        self.assertEqual(code, 0, out1 + err1)
        self.assertEqual(err0, err1)
        self.assertEqual(out0.replace("(por defecto; no hay synclayer-config.json)", "(synclayer-config.json)"), out1)
        self.assertNotIn("Alias:", out1)

    def test_t2_case10_aliases_of_an_invalid_type_exit1_in_both_modes(self):
        variants = [("null", b"null"), ("lista vacia", b"[]"), ("lista de un objeto", (b'[{"' + nm.DEVELOPER.encode() + b'": "dev"}]')),
                    ("cadena", b'"dev"'), ("numero", b"3"), ("true", b"true"), ("false", b"false"),
                    ("lista de listas", b"[[]]")]
        for name, value in variants:
            with self.subTest(case=name):
                self.assert_config_rejected(b'{"aliases": ' + value + b"}", "aliases debe ser un objeto")
                shutil.rmtree(self.target)

    def test_t2_case11_unknown_alias_key_exit1_and_the_key_is_escaped(self):
        for key in ("qa", nm.DEVELOPER.capitalize(), nm.DEVELOPER.upper(), f"{nm.DEVELOPER} ", "agents", nm.DEVELOPER[:-1]):
            with self.subTest(key=key):
                self.assert_config_rejected(json.dumps({"aliases": {key: "dev"}}).encode("ascii"),
                                            "rol desconocido en aliases: " + key)
                shutil.rmtree(self.target)
        # una clave vacia la rechaza ConvertFrom-Json de 5.1 antes que el instalador
        self.assert_config_rejected(b'{"aliases": {"": "dev"}}', "JSON invalido")
        shutil.rmtree(self.target)
        self.assert_config_rejected(json.dumps({"aliases": {"a\u0000b\u001b[31mé": "dev"}}).encode("ascii"),
                                    "rol desconocido en aliases: a\\u0000b\\u001b[31m\\u00e9")
        shutil.rmtree(self.target)
        self.assert_config_rejected(json.dumps({"aliases": {"k" * 60000: "dev"}}).encode("ascii"),
                                    "rol desconocido en aliases: " + "k" * 40 + "...")

    def test_t2_case12_invalid_values_name_the_role_and_match_the_reference(self):
        bad = ["", "Dev", "DEV", "a b", "a:b", "a.b", "a/b", "a\\b", "-dev", "1dev", "123", "1e3", "0x1f", "_dev",
               "a" * 65, "dév", "dev\n", "dev\nhooks: x", "dev#x", "'dev'", "dev\u0000", "\u00ad", "dev ",
               "de\u0301v"]
        for value in bad:
            self.assertIsNotNone(ar.validate_table({nm.DEVELOPER: value}), repr(value))
            self.assert_alias_verdict({nm.DEVELOPER: value})
        for value in (None, 3, 3.5, True, False, ["dev"], {"a": "b"}, [], {}):
            self.assertIn("debe ser texto", ar.validate_table({nm.DEVELOPER: value}))
            self.assert_alias_verdict({nm.DEVELOPER: value})

    def test_t2_case12_both_modes_for_a_representative_set(self):
        for value in ("Dev", None, "a" * 65, ["dev"]):
            self.assert_alias_verdict({nm.WRITER: value}, modes=(["-DryRun"], []))

    def test_t2_case13_reserved_names_yaml_words_and_windows_names(self):
        words = (ar.reserved() + ["Explore", "PLAN", "General-Purpose"] + ar.yaml_words() +
                 ["con", "prn", "aux", "nul", "com0", "com1", "com9", "lpt0", "lpt1", "lpt9"])
        self.assertIn("fork", ar.reserved())
        self.assertIn("output-style-setup", ar.reserved())
        for value in words:
            self.assertIsNotNone(ar.validate_table({nm.DEVELOPER: value}), value)
            self.assert_alias_verdict({nm.DEVELOPER: value})
        # El motivo exacto de cada familia (V1, V2, V3, V4).
        for value, motivo in (("true", "es una palabra reservada de YAML"), ("null", "es una palabra reservada de YAML"),
                              ("con", "es un nombre reservado de Windows"), ("nul", "es un nombre reservado de Windows"),
                              ("com1", "es un nombre reservado de Windows"),
                              ("fork", "es el nombre de un agente integrado de Claude Code"),
                              ("output-style-setup", "es el nombre de un agente integrado de Claude Code"),
                              ("explore", "es el nombre de un agente integrado de Claude Code"),
                              ("Explore", "solo admite a-z, 0-9, _ y -"), ("PLAN", "solo admite a-z, 0-9, _ y -")):
            with self.subTest(value=value):
                self.assert_config_rejected(self.alias_config({nm.DEVELOPER: value}),
                                            f"el alias de {nm.DEVELOPER} " + motivo, modes=(["-DryRun"],))
                shutil.rmtree(self.target)

    def test_t2_case14_table_rules_v5_v6_v7_v8_and_cycles(self):
        two_cycle = {nm.DEVELOPER: nm.WRITER, nm.WRITER: nm.DEVELOPER}
        three_cycle = {nm.DEVELOPER: nm.WRITER, nm.WRITER: nm.QA, nm.QA: nm.DEVELOPER}
        tables = [
            {nm.DEVELOPER: nm.WRITER}, two_cycle, three_cycle, {nm.PLANNER: nm.SECURITY},
            {nm.DEVELOPER: "dev", nm.WRITER: "dev"}, {nm.DEVELOPER: "dev", nm.ANALYST: "x", nm.WRITER: "dev"},
            {nm.ANALYST: f"dev-{nm.QA}"}, {nm.ANALYST: f"{nm.DEVELOPER}-2"}, {nm.ANALYST: f"{nm.QA}-dev"}, {nm.ANALYST: f"a-{nm.DEVELOPER}-b"},
            {nm.DEVELOPER: f"{nm.DEVELOPER}-2"}, {nm.DEVELOPER: f"x-{nm.WRITER}"},
            {nm.DEVELOPER: nm.DEVELOPER, nm.WRITER: nm.DEVELOPER},
        ]
        for table in tables:
            self.assertIsNotNone(ar.validate_table(table), table)
            self.assert_alias_verdict(table)
        # El primer problema sigue el orden de $AliasRoles (alfabetico, el de nm.ROLES): se calcula, no se copia.
        first = lambda table: min(table, key=nm.ROLES.index)
        same_alias = " y ".join(sorted((nm.DEVELOPER, nm.WRITER), key=nm.ROLES.index))
        for table, motivo in ((two_cycle, f"el alias de {first(two_cycle)} es el nombre de otro agente de SyncLayer"),
                              (three_cycle, f"el alias de {first(three_cycle)} es el nombre de otro agente de SyncLayer"),
                              ({nm.DEVELOPER: "dev", nm.WRITER: "dev"}, f"{same_alias} tienen el mismo alias"),
                              ({nm.ANALYST: f"{nm.DEVELOPER}-2"}, f"el alias de {nm.ANALYST} contiene el nombre de un agente de SyncLayer")):
            with self.subTest(table=table):
                self.assert_config_rejected(self.alias_config(table), motivo, modes=(["-DryRun"], []))
                shutil.rmtree(self.target)
        # V8: un manifiesto con un agente que ya ocupa la ruta del alias.
        files = dict(SAMPLE)
        files[f"agents/{nm.DEVELOPER}.md"] = (b"agente " + nm.DEVELOPER.encode() + b"\n")
        files["agents/dev.md"] = b"agente dev\n"
        self.assertIn("coincide con otro archivo del manifiesto", ar.validate_table({nm.DEVELOPER: "dev"}, sorted(files)))
        self.assert_alias_verdict({nm.DEVELOPER: "dev"}, files=files)
        self.assert_alias_verdict({nm.DEVELOPER: "dev2"}, files=files)
        self.assert_alias_verdict({nm.DEVELOPER: nm.DEVELOPER}, files=files)

    def test_t2_v8_covers_roles_whose_file_is_not_in_the_manifest(self):
        # E2: SAMPLE trae agents/alfa.md y no trae el archivo del desarrollador: el alias alfa nombra el archivo de otro agente.
        self.assertIn("coincide con otro archivo del manifiesto", ar.validate_table({nm.DEVELOPER: "alfa"}, sorted(SAMPLE)))
        self.assert_alias_verdict({nm.DEVELOPER: "alfa"}, modes=(["-DryRun"], []))
        self.assert_alias_verdict({nm.DEVELOPER: "alfa", nm.WRITER: "redactor"})
        self.assert_alias_verdict({nm.DEVELOPER: "gamma"})  # no coincide con ninguna ruta: pasa la validacion y se instala
        files = dict(SAMPLE)
        files[f"agents/{nm.DEVELOPER}.md"] = (b"agente " + nm.DEVELOPER.encode() + b"\n")
        self.assert_alias_verdict({nm.DEVELOPER: "alfa"}, files=files)
        self.assert_alias_verdict({nm.DEVELOPER: "gamma"}, files=files)

    def test_t2_reserved_output_style_setup_is_v4_in_both_modes(self):
        self.assertIn("agente integrado", ar.validate_table({nm.DEVELOPER: "output-style-setup"}))
        self.assert_alias_verdict({nm.DEVELOPER: "output-style-setup"}, modes=(["-DryRun"], []))

    def test_t2_second_read_of_the_config_is_detected_by_behaviour(self):
        # Lectura unica: tras la lectura se reescribe la configuracion; el resultado (exit y lineas Alias:) debe
        # reflejar la PRIMERA lectura. Una segunda lectura en cualquier punto posterior lo cambiaria.
        self.make_source()
        path = self.write_config(self.alias_config({nm.DEVELOPER: "dev"}))
        for later, why in ((f'{{"aliases": {{"{nm.DEVELOPER}": "Dev"}}}}', "tabla invalida"), ('{"aliases": {}}', "tabla vacia"),
                           (f'{{"aliases": {{"{nm.WRITER}": "redactor"}}}}', "otra tabla")):
            with self.subTest(later=why):
                self.make_source()
                shutil.copyfile(SCRIPT, os.path.join(self.src, "install.ps1"))
                self.patch_script("$level = [int](Read-LevelConfig $configPath)",
                                  "[System.IO.File]::WriteAllText('%s', '%s')" % (path.replace("'", "''"), later))
                self.write_config(self.alias_config({nm.DEVELOPER: "dev"}))
                code, out, err = self.run_install("-DryRun")
                self.assertEqual(code, 0, out + err)
                self.assertEqual([l for l in out.splitlines() if l.startswith("Alias:")],
                                 [f"Alias: {nm.DEVELOPER} -> dev (agents/dev.md)"])
                self.assertEqual(err.strip(), "")

    def test_t2_valid_tables_pass_v1_to_v8_and_install(self):
        # Pasan V1 a V8 (y de ahi se aplican): las dos mitades del veredicto de cada regla.
        valid = [{nm.DEVELOPER: "dev"}, {nm.QA: "amigo-qa", nm.DEVELOPER: "dev"}, dict(self.ALIAS_NINE),
                 {nm.DEVELOPER: "a" * 64}, {nm.DEVELOPER: f"{nm.DEVELOPER}_2"}, {nm.DEVELOPER: f"{nm.DEVELOPER}ry"}, {nm.DEVELOPER: f"{nm.QA}s"},
                 {nm.DEVELOPER: "com10"}, {nm.DEVELOPER: "lpt10"}, {nm.DEVELOPER: "yes-no"}, {nm.DEVELOPER: "x1"}, {nm.DEVELOPER: "y2"},
                 {nm.DEVELOPER: "explorer"}, {nm.DEVELOPER: nm.DEVELOPER, nm.WRITER: "dev"}, {nm.DEVELOPER: "conx"}, {nm.DEVELOPER: "nulo"}]
        for table in valid:
            self.assertIsNone(ar.validate_table(table, manifest_paths=sorted(SAMPLE)), table)
            self.assert_alias_verdict(table)
        # Tabla efectiva vacia: exit 0.
        for table in ({}, {nm.DEVELOPER: nm.DEVELOPER}, {r: r for r in ar.roles()}):
            self.assert_alias_verdict(table)

    def test_t2_case17_unknown_root_keys_still_exit1_with_aliases_present(self):
        for data, motivo in ((b'{"aliases": {}, "agents": {}}', "clave desconocida: agents"),
                             (b'{"Aliases": {}}', "clave desconocida: Aliases"),
                             (b'{"level": 3, "aliases": {}, "names": {}}', "clave desconocida: names"),
                             (b'{"alias": {}}', "clave desconocida: alias")):
            with self.subTest(data=data):
                self.assert_config_rejected(data, motivo)
                shutil.rmtree(self.target)

    def test_t2_level_and_empty_aliases_together_keep_working(self):
        self.make_source(SAMPLE_LEVELS)
        self.write_config(b'{"level": 3, "aliases": {}}')
        out, err = self.install_ok("-DryRun")
        self.assertIn("Nivel: 3 (synclayer-config.json)", out.splitlines())
        self.assertNotIn("Alias:", out)

    def test_t2_case18_level_and_alias_lines_come_in_order_before_the_plan(self):
        files = dict(SAMPLE_LEVELS)
        files[f"agents/{nm.QA}.md"] = agent_md(nm.QA, "sonnet")
        self.make_source(files)
        self.write_config(self.alias_config({nm.QA: "amigo-qa", nm.DEVELOPER: "dev"}, level=3))
        for mode in (["-DryRun"], []):
            with self.subTest(mode=mode):
                code, out, err = self.run_install(*mode)
                self.assertEqual(code, 0, out + err)
                lines = out.splitlines()
                self.assertTrue(lines[0].startswith("Destino: "), lines)
                self.assertEqual(lines[1:4], ["Nivel: 3 (synclayer-config.json)"]
                                 + alias_lines({nm.QA: "amigo-qa", nm.DEVELOPER: "dev"}))
                self.assertTrue(lines[4].startswith(("Respaldo: ", "Modo: ")) or LINE.match(lines[4]), lines)
                self.assertNotIn("error", err)
                if "-DryRun" in mode:
                    self.assertEqual(os.listdir(self.target), [self.CONFIG])
        # `Alias:` no se confunde con una fila del plan (la expresion LINE de las pruebas)
        self.assertIsNone(LINE.match(f"Alias: {nm.DEVELOPER} -> dev (agents/dev.md)"))

    def test_t2_alias_lines_follow_the_previous_level_line(self):
        self.make_source(SAMPLE_LEVELS)
        self.install_ok()
        self.write_config(self.alias_config({nm.WRITER: "redactor"}, level=2))
        code, out, err = self.run_install("-DryRun")
        self.assertEqual(code, 0, out + err)
        lines = out.splitlines()
        self.assertEqual(lines[1:4], ["Nivel: 2 (synclayer-config.json)", "Nivel anterior: 5",
                                      f"Alias: {nm.WRITER} -> redactor (agents/redactor.md)"])

    def test_t2_case19_invalid_table_writes_and_backs_up_nothing_with_a_valid_state(self):
        self.make_source()
        self.install_ok()
        self.update_source("agents/alfa.md", b"alfa nueva\n")
        self.write_config(self.alias_config({nm.DEVELOPER: nm.WRITER}))
        before = snapshot(self.target)
        listing = sorted(os.listdir(self.tmp))
        for mode in (["-DryRun"], []):
            with self.subTest(mode=mode):
                code, out, err = self.run_install(*mode)
                self.assert_quiet_failure(code, out, err, before, listing)
                self.assertIn(self.CONFIG_ERR + f"el alias de {nm.DEVELOPER} es el nombre de otro agente de SyncLayer", err)
                self.assertNotIn("Respaldo", out)
                self.assertFalse([n for n in os.listdir(self.tmp) if "backup" in n])

    def test_t2_invalid_alias_values_never_leak_into_stdout_or_stderr(self):
        secret = "SECRETO-ALIAS-123"
        values = [secret, secret.lower() + "\u001b[31m", "dev\u0000" + secret, secret + "\n" + secret,
                  secret + "!", "x" * 60000 + secret, "\u202e" + secret, "'" + secret + "'", secret + "-" * 70]
        for value in values:
            with self.subTest(value=value[:25]):
                self.make_source()
                self.write_config(self.alias_config({nm.QA: value}))
                for mode in (["-DryRun"], []) if value == secret else (["-DryRun"],):
                    code, out, err = self.run_install(*mode)
                    self.assertEqual(code, 1, out + err)
                    self.assertIn(self.CONFIG_ERR + f"el alias de {nm.QA} ", err)
                    for needle in (secret, secret.lower(), "SECRETO", "secreto", "x" * 40):
                        self.assertNotIn(needle, out + err)
                    self.assertTrue(err.isascii(), repr(err))
                    self.assertFalse(any(ord(c) < 0x20 and c not in "\r\n" for c in err + out), repr(err))
                    self.assertLess(len(err), 400)
                shutil.rmtree(self.target)
        # un valor inocente tampoco aparece en la salida de error de una tabla invalida por otra causa
        self.make_source()
        self.write_config(self.alias_config({nm.DEVELOPER: "inocente", nm.WRITER: "Mal"}))
        code, out, err = self.run_install("-DryRun")
        self.assertEqual(code, 1, out + err)
        self.assertNotIn("inocente", out + err)
        self.assertNotIn("Mal", err.replace(f"el alias de {nm.WRITER}", ""))

    def test_t2_case16_type_key_inside_aliases_is_rejected(self):
        for data in ((b'{"aliases": {"' + nm.DEVELOPER.encode() + b'": "x__type"}}'), b'{"aliases": {"__type": "x"}}',
                     (b'{"aliases": {"' + nm.DEVELOPER.encode() + b'": "dev", "__type": "System.String"}}'),
                     (b'{"aliases": {"' + nm.DEVELOPER.encode() + b'": "x\\u005f\\u005ftype"}}'), b'{"aliases": {"__t\\u0079pe": "x"}}'):
            with self.subTest(data=data):
                self.assert_config_rejected(data, "clave desconocida: __type")
                shutil.rmtree(self.target)

    def test_t2_case16_repeated_keys_in_windows_powershell_5_1_last_one_wins(self):
        # Comportamiento medido de ConvertFrom-Json de 5.1 (como con level, caso 17 de la Fase 3): sin error;
        # la ultima aparicion gana, tambien dentro de aliases y para la propia clave aliases.
        self.make_source()
        for data, expect in (((b'{"aliases": {"' + nm.DEVELOPER.encode() + b'": "dev", "' + nm.DEVELOPER.encode() + b'": "otro"}}'), f"Alias: {nm.DEVELOPER} -> otro (agents/otro.md)"),
                             ((b'{"aliases": {"' + nm.DEVELOPER.encode() + b'": "otro", "' + nm.DEVELOPER.encode() + b'": "dev"}}'), f"Alias: {nm.DEVELOPER} -> dev (agents/dev.md)"),
                             ((b'{"aliases": {"' + nm.DEVELOPER.encode() + b'": "dev"}, "aliases": {"' + nm.WRITER.encode() + b'": "redactor"}}'),
                              f"Alias: {nm.WRITER} -> redactor (agents/redactor.md)")):
            with self.subTest(data=data):
                self.write_config(data)
                code, out, err = self.run_install("-DryRun")
                self.assertEqual(code, 0, out + err)
                self.assertEqual([l for l in out.splitlines() if l.startswith("Alias:")], [expect])
                self.assertEqual(err.strip(), "")
        self.write_config((b'{"aliases": {"' + nm.DEVELOPER.encode() + b'": "dev"}, "aliases": {}}'))
        code, out, err = self.run_install("-DryRun")
        self.assertEqual(code, 0, out + err)
        self.assertNotIn("Alias:", out)
        # una clave repetida con el ultimo valor valido (y el primero invalido) gana el ultimo
        self.write_config((b'{"aliases": {"' + nm.DEVELOPER.encode() + b'": "Dev", "' + nm.DEVELOPER.encode() + b'": "dev"}}'))
        code, out, err = self.run_install("-DryRun")
        self.assertEqual(code, 0, out + err)
        self.assertEqual([l for l in out.splitlines() if l.startswith("Alias:")], [f"Alias: {nm.DEVELOPER} -> dev (agents/dev.md)"])

    def test_t2_config_size_limit_with_aliases(self):
        head = b'{"aliases": {}}'
        limit = 65536
        self.make_source()
        self.write_config(head + b" " * (limit - len(head)))
        self.assertEqual(os.path.getsize(os.path.join(self.target, self.CONFIG)), limit)
        out, err = self.install_ok("-DryRun")
        self.assertIn("Nivel: 5 (synclayer-config.json)", out)
        shutil.rmtree(self.target)
        self.assert_config_rejected(head + b" " * (limit + 1 - len(head)), "supera 65536 bytes")
        shutil.rmtree(self.target)
        # una tabla valida de tope exacto se lee y se aplica, no choca con el limite de tamano
        full = self.alias_config({nm.DEVELOPER: "dev"})
        self.write_config(full + b" " * (limit - len(full)))
        code, out, err = self.run_install("-DryRun")
        self.assertEqual(code, 0, out + err)
        self.assertIn(f"Alias: {nm.DEVELOPER} -> dev (agents/dev.md)", out.splitlines())

    def test_t2_config_is_never_opened_for_writing_with_aliases(self):
        # La configuracion no se escribe, respalda ni lista ni con una tabla valida (se instala sin tocarla) ni invalida.
        self.make_source()
        for table in ({nm.DEVELOPER: "dev"}, {nm.DEVELOPER: "Dev"}, {}):
            with self.subTest(table=table):
                path = self.write_config(self.alias_config(table))
                old = os.stat(path).st_mtime_ns - 5_000_000_000
                os.utime(path, ns=(old, old))
                before = snapshot(self.target)[self.CONFIG]
                for mode in (["-DryRun"], []):
                    self.run_install(*mode)
                    self.assertEqual(snapshot(self.target)[self.CONFIG], before)
                shutil.rmtree(self.target)

    # --- Fase 4, T3: estado con esquema 3 (lectura, prevByDest y huerfanos generalizados) ---
    # Estas pruebas (escritas antes de T5) usan estados de esquema 3 escritos a mano (write_state con dests) y sin alias
    # en la configuracion: el destino actual de cada rol es su ruta. Con alias, el instalador escribe el esquema 3 (T5).

    F4_OLD_ALFA = b"alfa vieja\n"
    F4_NEW_ALFA = b"alfa nueva\n"

    def f4_old(self):
        old = dict(SAMPLE)
        old["agents/alfa.md"] = self.F4_OLD_ALFA
        return old

    def f4_target(self, files):
        """Destino limpio con esos archivos en disco."""
        shutil.rmtree(self.target, ignore_errors=True)
        for rel, data in files.items():
            write(self.target, rel, data)

    def f4_state3(self, files=None, dests=None, written=None, level=5):
        """Escribe un estado esquema 3 valido (alfa vieja por defecto) y lo devuelve como dict."""
        self.write_state(files or self.f4_old(), schema=3, written=written, level=level, dests=dests)
        return json.loads(read(self.target, self.STATE))

    def f4_entry(self, data, rel="agents/alfa.md"):
        return next(f for f in data["files"] if f["path"] == rel)

    def f4_tree(self, base):
        """{ruta relativa: bytes} de los archivos bajo base."""
        found = {}
        for dirpath, _dirs, names in os.walk(base):
            for name in names:
                full = os.path.join(dirpath, name)
                with open(full, "rb") as f:
                    found[os.path.relpath(full, base).replace(os.sep, "/")] = f.read()
        return found

    def test_f4t3_case20_schema3_state_without_aliases_old_dest_is_orphan_and_state_goes_back_to_schema2(self):
        # Caso 20: estado esquema 3 (alfa estuvo en agents/viejo-alfa.md), sin alias en la configuracion: el rol sale
        # IGUAL o NUEVO, la ruta dest vieja HUERFANO (informada, intacta), y el estado se reescribe en esquema 2.
        self.make_source()
        for present, expected in ((True, "IGUAL"), (False, "NUEVO")):
            with self.subTest(alfa_on_disk=present):
                files = dict(SAMPLE)
                disk = dict(files)
                disk["agents/viejo-alfa.md"] = b"nombre anterior\n"
                if not present:
                    del disk["agents/alfa.md"]
                self.f4_target(disk)
                self.write_state(files, schema=3, dests={"agents/alfa.md": "agents/viejo-alfa.md"})
                prev_state = read(self.target, self.STATE)
                self.assertIn(b'"schema": 3', prev_state)
                before = snapshot(self.target)
                code, out, err = self.run_install("-DryRun")
                self.assertEqual(code, 0, out + err)
                st = self.states(out)
                self.assertEqual(st["agents/alfa.md"], expected)
                self.assertEqual(st["agents/viejo-alfa.md"], "HUERFANO")
                self.assertEqual(sorted(k for k, v in st.items() if v == "HUERFANO"), ["agents/viejo-alfa.md"])
                # igual que la referencia independiente (huerfanos y prevByDest)
                prev = json.loads(prev_state)
                self.assertEqual(ar.state3_orphans(prev, sorted(SAMPLE)), ["agents/viejo-alfa.md"])
                self.assertNotIn("agents/alfa.md", ar.prev_by_dest(prev))
                self.assertIn("HUERFANO=1", out)
                # T7: ahora si se afirma lo que T3 dejo abierto. El huerfano es por cambio de nombre (el rol alfa sigue en
                # el manifiesto): sin la nota de stdout y con el aviso de stderr (el archivo existe).
                self.assertNotIn("ya no estan en el manifiesto", out)
                self.assertNotIn("nota:", out)
                self.assertEqual([l for l in err.splitlines() if "es el nombre anterior de" in l],
                                 [self.f4t7_aviso("agents/viejo-alfa.md", "agents/alfa.md")])
                # Contrato de T3: clasificacion, HUERFANO informado y archivo intacto.
                self.assertEqual(snapshot(self.target), before)
                backup = os.path.join(self.tmp, "respaldo")
                shutil.rmtree(backup, ignore_errors=True)
                orphan_before = os.stat(os.path.join(self.target, "agents", "viejo-alfa.md")).st_mtime_ns
                out, err = self.install_ok("-BackupDir", backup)
                self.assertEqual(self.states(out)["agents/viejo-alfa.md"], "HUERFANO")
                self.assertEqual(read(self.target, "agents/viejo-alfa.md"), b"nombre anterior\n")
                self.assertEqual(os.stat(os.path.join(self.target, "agents", "viejo-alfa.md")).st_mtime_ns, orphan_before)
                self.assertEqual(read(self.target, "agents/alfa.md"), SAMPLE["agents/alfa.md"])
                # esquema 2 (no se escribe el 3), sin el huerfano, y el estado previo va al respaldo
                self.assert_state(5)
                self.assertNotIn(b'"dest"', read(self.target, self.STATE))
                self.assertNotIn(b"viejo-alfa", read(self.target, self.STATE))
                self.assertEqual(self.f4_tree(backup), {self.STATE: prev_state})

    def test_f4t3_case20_schema3_with_dest_equal_to_path_behaves_like_schema2(self):
        # Esquema 3 valido con dest = ruta del rol: misma clasificacion, salida y destino que el esquema 2.
        old = self.f4_old()
        scenarios = {
            "ACTUALIZAR y huerfano": (dict(old, **{"agents/viejo.md": b"anterior\n"}), True, 0),
            "intacto": (old, False, 0),
            "MODIFICADO": (dict(old, **{"agents/beta.md": b"editado a mano\n"}), False, 3),
        }
        for name, (disk, alfa_new, expected_code) in scenarios.items():
            with self.subTest(case=name):
                results = {}
                for schema in (2, 3):
                    self.update_source("agents/alfa.md", self.F4_NEW_ALFA if alfa_new else self.F4_OLD_ALFA)
                    self.f4_target(disk)
                    state_files = dict(old)
                    if "agents/viejo.md" in disk:
                        state_files["agents/viejo.md"] = disk["agents/viejo.md"]
                    self.write_state(state_files, schema=schema)
                    backup = os.path.join(self.tmp, "respaldo")
                    shutil.rmtree(backup, ignore_errors=True)
                    code, out, err = self.run_install("-BackupDir", backup, "-Force" if expected_code == 3 else "-DryRun")
                    # Se compara la clasificacion (no el manejo del estado: un esquema 3 distinto del que se escribiria
                    # se reescribe y se respalda; un esquema 2 igual, no).
                    summary = [l for l in out.splitlines() if l.startswith("Resumen:")]
                    results[schema] = (code, self.states(out), summary, err,
                                       {k: v for k, v in self.f4_tree(self.target).items() if k != self.STATE},
                                       sorted(k for k in self.f4_tree(backup) if k != self.STATE)
                                       if os.path.isdir(backup) else None)
                self.assertEqual(results[2], results[3])
                self.assertEqual(results[2][0], 0, str(results[2]))

    def test_f4t3_case21_invalid_schema3_state_is_absent_never_actualizar_never_huerfano(self):
        # Caso 21: un estado esquema 3 invalido se trata como ausente: con la version vieja en el destino sale
        # MODIFICADO (exit 3), nunca ACTUALIZAR ni HUERFANO; aviso limpio por stderr; ni se respalda ni se toca.
        self.update_source("agents/alfa.md", self.F4_NEW_ALFA)
        alfa = "agents/alfa.md"

        def dest(value):
            def mut(d):
                self.f4_entry(d)["dest"] = value
            return mut

        def drop_dest(d):
            del self.f4_entry(d)["dest"]

        def dest_of(rel, value):
            def mut(d):
                self.f4_entry(d, rel)["dest"] = value
            return mut

        def dup_dest(d):
            self.f4_entry(d)["dest"] = "agents/x.md"
            self.f4_entry(d, "agents/beta.md")["dest"] = "agents/x.md"

        def other_entry_path(d):
            self.f4_entry(d)["dest"] = "agents/beta.md"
            self.f4_entry(d, "agents/beta.md")["dest"] = "agents/beta2.md"

        def other_entry_path_not_in_manifest(d):
            # El "otro path" (agents/viejo.md) no esta en el manifiesto: solo la regla "dest igual al path de otra
            # entrada" lo atrapa, no la de las rutas del manifiesto.
            d["files"].append({"path": "agents/viejo.md", "sha256": self.f4_entry(d)["sha256"],
                               "written": self.f4_entry(d)["written"], "level": 5, "dest": "agents/viejo2.md"})
            self.f4_entry(d)["dest"] = "agents/viejo.md"

        def other_role_without_entry(d):
            d["files"] = [f for f in d["files"] if f["path"] != "agents/beta.md"]
            self.f4_entry(d)["dest"] = "agents/beta.md"

        def top(key, value):
            def mut(d):
                d[key] = value
            return mut

        def field(key, value):
            def mut(d):
                self.f4_entry(d)[key] = value
            return mut

        def rename_key(owner, old_key, new_key):
            def mut(d):
                target = d if owner == "top" else self.f4_entry(d)
                items = list(target.items())
                target.clear()
                for k, v in items:
                    target[new_key if k == old_key else k] = v
            return mut

        def schema1_with_dest(d):
            d.clear()
            d.update({"schema": 1, "algorithm": "sha256", "files": [
                {"path": f["path"], "sha256": f["sha256"], "dest": f["dest"]} for f in
                json.loads(read(self.target, self.STATE))["files"]]})

        variants = {
            "sin dest": drop_dest,
            "dest null": dest(None),
            "dest numero": dest(5),
            "dest booleano": dest(True),
            "dest lista": dest(["agents/x.md"]),
            "dest objeto": dest({"a": 1}),
            "dest vacio": dest(""),
            "dest settings.json": dest("settings.json"),
            "dest con ..": dest("agents/../x.md"),
            "dest con barra invertida": dest("agents\\x.md"),
            "dest con dos puntos": dest("agents/x:y.md"),
            "dest absoluto": dest("/agents/x.md"),
            "dest con mayusculas": dest("agents/Amigo.md"),
            "dest con salto final": dest("agents/amigo.md\n"),
            "dest reservado de Windows": dest("agents/con.md"),
            "dest con otra extension": dest("agents/amigo.txt"),
            "dest en subcarpeta": dest("agents/sub/x.md"),
            "dest de 75 caracteres": dest("agents/" + "a" * 65 + ".md"),
            "dest no ASCII": dest("agents/\u00e9.md"),
            "dest con NUL": dest("agents/a\u0000b.md"),
            "dest con guion blando": dest("agents/a\u00adb.md"),
            "dest de otra carpeta fija": dest("rules/agentes.md"),
            "dest repetido entre entradas": dup_dest,
            "dest igual al path de otra entrada": other_entry_path,
            "dest igual al path de otra entrada que no esta en el manifiesto": other_entry_path_not_in_manifest,
            "dest igual a la ruta de otro rol del manifiesto sin entrada": other_role_without_entry,
            "dest distinto en la regla fija": dest_of("rules/agentes.md", "agents/otro.md"),
            "dest distinto en el hook": dest_of("hooks/agent_guard.py", "agents/otro.md"),
            "dest distinto en la guia": dest_of("docs/agentes.md", "docs/otra.md"),
            "clave de mas en una entrada": field("extra", 1),
            "clave de mas en la raiz": top("extra", 1),
            "clave Dest con otra capitalizacion": rename_key("entry", "dest", "Dest"),
            "clave dest con NUL": rename_key("entry", "dest", "dest\u0000"),
            "clave __type": top("__type", "x"),
            "level 6": field("level", 6),
            "sin level": lambda d: self.f4_entry(d).pop("level"),
            "written invalido": field("written", "XYZ"),
            "eol crlf": top("eol", "crlf"),
            "algorithm md5": top("algorithm", "md5"),
            "schema 4": top("schema", 4),
            "schema 0": top("schema", 0),
            "schema texto": top("schema", "3"),
            "schema decimal": top("schema", 3.0),
            "schema 2 con la clave dest": top("schema", 2),
            "schema 1 con la clave dest": schema1_with_dest,
            "files vacio": top("files", []),
        }
        # Control: sin mutar, el mismo estado clasifica ACTUALIZAR (las variantes fallan por su campo).
        self.f4_target(self.f4_old())
        control = self.f4_state3()
        self.assertIsNone(ar.state3_problem(control, sorted(SAMPLE)))
        code, out, err = self.run_install("-DryRun")
        self.assertEqual(code, 0, out + err)
        self.assertEqual(self.states(out)[alfa], "ACTUALIZAR")
        for name, mutate in variants.items():
            with self.subTest(case=name):
                self.f4_target(self.f4_old())
                data = self.f4_state3()
                mutate(data)
                # La referencia independiente tambien lo rechaza (o no es un esquema 3).
                self.assertIsNotNone(ar.state3_problem(data, sorted(SAMPLE)))
                raw = self.dump_state(data)
                before = snapshot(self.target)
                code, out, err = self.run_install("-DryRun")
                self.assertEqual(code, 3, out + err)
                st = self.states(out)
                self.assertEqual(st[alfa], "MODIFICADO")
                self.assertNotIn("ACTUALIZAR", set(st.values()))
                self.assertNotIn("HUERFANO", set(st.values()))
                self.assertIn("HUERFANO=0", out)
                self.assertNotIn("nota:", out)
                self.assert_clean_unreadable_warning(err)
                self.assertEqual(snapshot(self.target), before)
                self.assertEqual(read(self.target, self.STATE), raw)

    def test_f4t3_case21_invalid_schema3_state_real_run_replaces_it_without_backup(self):
        # Un esquema 3 invalido no se respalda: con -Force se reescribe en esquema 2 y solo se respalda lo sobrescrito.
        self.update_source("agents/alfa.md", self.F4_NEW_ALFA)
        self.f4_target(self.f4_old())
        data = self.f4_state3(dests={"agents/alfa.md": "agents/viejo-alfa.md"})
        del self.f4_entry(data)["dest"]
        self.dump_state(data)
        backup = os.path.join(self.tmp, "respaldo")
        code, out, err = self.run_install("-Force", "-BackupDir", backup)
        self.assertEqual(code, 0, out + err)
        self.assertEqual(self.states(out)["agents/alfa.md"], "MODIFICADO")
        self.assertNotIn("HUERFANO", set(self.states(out).values()))
        self.assert_clean_unreadable_warning(err)
        self.assert_state(5)
        self.assertEqual(self.f4_tree(backup), {"agents/alfa.md": self.F4_OLD_ALFA})

    def test_f4t3_case21_state_size_limit_is_exact_for_schema3(self):
        # 1048576 bytes validos se leen (ACTUALIZAR); un byte mas, estado ausente (MODIFICADO).
        self.update_source("agents/alfa.md", self.F4_NEW_ALFA)
        for extra, expected, expected_code in ((0, "ACTUALIZAR", 0), (1, "MODIFICADO", 3)):
            with self.subTest(extra=extra):
                self.f4_target(self.f4_old())
                self.f4_state3()
                raw = read(self.target, self.STATE)
                raw += b" " * (1048576 + extra - len(raw))
                write(self.target, self.STATE, raw)
                code, out, err = self.run_install("-DryRun")
                self.assertEqual(code, expected_code, out + err)
                self.assertEqual(self.states(out)["agents/alfa.md"], expected)

    def test_f4t3_case22_schema2_with_dest_key_and_schema4_are_absent(self):
        # Caso 22: esquema 2 con la clave dest (desconocida en ese esquema) y schema 4: ausentes, con aviso.
        self.update_source("agents/alfa.md", self.F4_NEW_ALFA)
        for name, mutate in (("esquema 2 con dest", lambda d: d.update(schema=2)),
                             ("esquema 4", lambda d: d.update(schema=4))):
            with self.subTest(case=name):
                self.f4_target(self.f4_old())
                data = self.f4_state3(dests={"agents/alfa.md": "agents/viejo-alfa.md"})
                mutate(data)
                self.dump_state(data)
                code, out, err = self.run_install("-DryRun")
                self.assertEqual(code, 3, out + err)
                self.assertEqual(self.states(out)["agents/alfa.md"], "MODIFICADO")
                self.assertNotIn("HUERFANO", set(self.states(out).values()))
                self.assert_clean_unreadable_warning(err)

    def test_f4t3_case23_prev_by_dest_actualizar_when_state_says_we_wrote_these_bytes_in_this_path(self):
        # Caso 23: estado 3 con dest = ruta actual y written = hash del destino: ACTUALIZAR, con respaldo del destino.
        self.update_source("agents/alfa.md", self.F4_NEW_ALFA)
        self.f4_target(self.f4_old())
        self.f4_state3()
        code, out, err = self.run_install("-DryRun")
        self.assertEqual(code, 0, out + err)
        self.assertEqual(self.states(out)["agents/alfa.md"], "ACTUALIZAR")
        self.assertEqual(err, "")
        backup = os.path.join(self.tmp, "respaldo")
        self.install_ok("-BackupDir", backup)
        self.assertEqual(read(self.target, "agents/alfa.md"), self.F4_NEW_ALFA)
        self.assertEqual(self.f4_tree(backup)["agents/alfa.md"], self.F4_OLD_ALFA)
        self.assert_state(5)

    def test_f4t3_case23_prev_by_dest_written_of_another_path_is_modified(self):
        # written de otra ruta (el hash de beta): el estado no afirma esos bytes para esta ruta: MODIFICADO.
        self.update_source("agents/alfa.md", self.F4_NEW_ALFA)
        self.f4_target(self.f4_old())
        self.f4_state3(written={"agents/alfa.md": self.sha(SAMPLE["agents/beta.md"])})
        code, out, err = self.run_install("-DryRun")
        self.assertEqual(code, 3, out + err)
        self.assertEqual(self.states(out)["agents/alfa.md"], "MODIFICADO")
        self.assertNotIn("ACTUALIZAR", set(self.states(out).values()))

    def test_f4t3_case23_prev_by_dest_role_with_a_previous_alias_is_not_actualizar_in_its_own_path(self):
        # El estado dice que el rol estuvo en agents/amigo.md: en agents/alfa.md (hoy su destino) no hay nada
        # escrito por nosotros. Con la version vieja da MODIFICADO aunque written coincida con ese hash (clasificar
        # contra el hash del rol daria ACTUALIZAR). El archivo viejo es HUERFANO, informado y sin tocar.
        self.update_source("agents/alfa.md", self.F4_NEW_ALFA)
        disk = dict(self.f4_old())
        disk["agents/amigo.md"] = b"nombre anterior\n"
        self.f4_target(disk)
        self.f4_state3(dests={"agents/alfa.md": "agents/amigo.md"})
        before = snapshot(self.target)
        code, out, err = self.run_install("-DryRun")
        self.assertEqual(code, 3, out + err)
        st = self.states(out)
        self.assertEqual(st["agents/alfa.md"], "MODIFICADO")
        self.assertEqual(st["agents/amigo.md"], "HUERFANO")
        self.assertNotIn("ACTUALIZAR", set(st.values()))
        self.assertEqual(snapshot(self.target), before)
        backup = os.path.join(self.tmp, "respaldo")
        out, err = self.install_ok("-Force", "-BackupDir", backup)
        self.assertEqual(self.states(out)["agents/amigo.md"], "HUERFANO")
        self.assertEqual(read(self.target, "agents/amigo.md"), b"nombre anterior\n")
        self.assertEqual(read(self.target, "agents/alfa.md"), self.F4_NEW_ALFA)
        self.assertEqual(sorted(self.f4_tree(backup)), ["agents/alfa.md", self.STATE])
        self.assertEqual(self.f4_tree(backup)["agents/alfa.md"], self.F4_OLD_ALFA)
        self.assert_state(5)

    def test_f4t3_case23_orphan_by_dest_is_reported_even_if_the_file_is_gone(self):
        # El huerfano se informa aunque el archivo ya no exista (como hoy) y nunca se crea ni se borra nada.
        self.make_source()
        disk = dict(SAMPLE)
        self.f4_target(disk)
        self.write_state(dict(SAMPLE), schema=3, dests={"agents/alfa.md": "agents/amigo.md"})
        out, err = self.install_ok("-DryRun")
        self.assertEqual(self.states(out)["agents/amigo.md"], "HUERFANO")
        self.assertEqual(self.states(out)["agents/alfa.md"], "IGUAL")
        self.assertFalse(os.path.exists(os.path.join(self.target, "agents", "amigo.md")))

    def test_f4t3_case23_reassignment_in_the_state_gives_one_orphan_per_old_dest(self):
        # Dos roles con alias previos: cada destino previo que ya no es destino actual es un HUERFANO.
        self.make_source()
        self.f4_target(dict(SAMPLE))
        self.write_state(dict(SAMPLE), schema=3, dests={"agents/alfa.md": "agents/uno.md", "agents/beta.md": "agents/dos.md"})
        out, err = self.install_ok("-DryRun")
        st = self.states(out)
        self.assertEqual(sorted(k for k, v in st.items() if v == "HUERFANO"), ["agents/dos.md", "agents/uno.md"])
        self.assertIn("HUERFANO=2", out)

    def test_f4t3_case24_schema1_and_2_states_classify_as_before_and_keep_the_previous_level(self):
        # Caso 24: con estados de esquema 1 y 2 (y el 3 con dest = ruta) la clasificacion es la de hoy y
        # `Nivel anterior:` se calcula igual.
        self.update_source("agents/alfa.md", self.F4_NEW_ALFA)
        old = dict(self.f4_old())
        old["agents/viejo.md"] = b"anterior\n"
        for schema, level in ((1, 5), (2, 5), (3, 5), (2, 3), (3, 3)):
            with self.subTest(schema=schema, level=level):
                self.f4_target(old)
                self.write_state(old, schema=schema, level=level)
                code, out, err = self.run_install("-DryRun")
                self.assertEqual(code, 0, out + err)
                self.assertEqual(self.states(out), {
                    "agents/alfa.md": "ACTUALIZAR", "agents/beta.md": "IGUAL", "rules/agentes.md": "IGUAL",
                    "hooks/agent_guard.py": "IGUAL", "docs/agentes.md": "IGUAL", "agents/viejo.md": "HUERFANO"})
                self.assertIn("Resumen: NUEVO=0 IGUAL=4 ACTUALIZAR=1 MODIFICADO=0 HUERFANO=1", out)
                self.assertIn("nota: los HUERFANO", out)
                self.assertEqual(err, "")
                if level == 3:
                    self.assertIn("Nivel anterior: 3", out.splitlines())
                else:
                    self.assertNotIn("Nivel anterior", out)

    def test_f4t3_case25_hostile_dest_gives_bounded_escaped_stderr(self):
        # Caso 25: un dest enorme o no ASCII no llega crudo ni entero a stdout ni a stderr.
        self.update_source("agents/alfa.md", self.F4_NEW_ALFA)
        variants = {
            "enorme": ("agents/" + "a" * 200000 + ".md", None),
            "no ASCII": ("agents/\u00e9\u202e\u0301\u00ad.md", ("\\u00e9", "\\u202e", "\\u0301", "\\u00ad")),
            "enorme no ASCII": ("agents/" + "\u00e9" * 50000 + ".md", ("\\u00e9",)),
        }
        for name, (value, escapes) in variants.items():
            with self.subTest(case=name):
                self.f4_target(self.f4_old())
                data = self.f4_state3()
                self.f4_entry(data)["dest"] = value
                self.dump_state(data)
                code, out, err = self.run_install("-DryRun")
                self.assertEqual(code, 3, out + err)
                self.assertTrue(out.isascii() and err.isascii(), repr(out + err)[:300])
                self.assertLess(len(out) + len(err), 4000)
                self.assertNotIn("a" * 60, out + err)
                self.assertNotIn("HUERFANO", set(self.states(out).values()))
                self.assert_clean_unreadable_warning(err)
                for esc in escapes or ():
                    self.assertIn(esc, err)

    def test_f4t3_dest_of_74_characters_is_valid(self):
        # Limite exacto: agents/ + alias de 64 + .md = 74 caracteres es un dest valido (el de 75 se rechaza en el caso 21).
        self.update_source("agents/alfa.md", self.F4_NEW_ALFA)
        long_dest = "agents/" + "a" * 64 + ".md"
        self.f4_target(self.f4_old())
        self.f4_state3(dests={"agents/alfa.md": long_dest})
        code, out, err = self.run_install("-DryRun")
        self.assertEqual(code, 3, out + err)
        self.assertEqual(self.states(out)[long_dest], "HUERFANO")
        self.assertNotIn("aviso", err)

    def test_f4t3_dest_outside_agents_is_checked_on_its_own(self):
        # El chequeo "dest fuera de agents/" aislado: sin docs/agentes.md en el manifiesto ni en el estado, un agente
        # con dest docs/agentes.md no choca con ninguna otra regla (ni path de otra entrada, ni ruta del manifiesto).
        files = {k: v for k, v in SAMPLE.items() if k != "docs/agentes.md"}
        self.make_source(dict(files, **{"agents/alfa.md": self.F4_NEW_ALFA}))
        old = dict(files, **{"agents/alfa.md": self.F4_OLD_ALFA})
        for dest, valid in (("docs/agentes.md", False), ("agents/otro.md", True)):
            with self.subTest(dest=dest):
                self.f4_target(old)
                data = self.f4_state3(files=old)
                self.f4_entry(data)["dest"] = dest
                self.assertEqual(ar.state3_problem(data, sorted(files)) is None, valid)
                self.dump_state(data)
                code, out, err = self.run_install("-DryRun")
                self.assertEqual(code, 3, out + err)
                st = self.states(out)
                self.assertEqual(st["agents/alfa.md"], "MODIFICADO")
                if valid:
                    self.assertEqual(st["agents/otro.md"], "HUERFANO")  # control: el estado es valido
                    self.assertNotIn("aviso", err)
                else:
                    self.assertNotIn("HUERFANO", set(st.values()))
                    self.assert_clean_unreadable_warning(err)
                    self.assertNotIn("HUERFANO=1", out)

    def f4_big_state(self, schema, n=2000, clash=False):
        files = []
        for i in range(n):
            h = "%064x" % (i + 1)
            entry = {"path": "agents/p%d.md" % i, "sha256": h, "written": h, "level": 5}
            if schema == 3:
                entry["dest"] = "agents/q%d.md" % i
            files.append(entry)
        if clash:
            files[0]["dest"] = "agents/p%d.md" % (n - 1)
        return {"schema": schema, "algorithm": "sha256", "eol": "lf", "files": files}

    def test_f4t3_schema3_validation_is_not_quadratic(self):
        # 2000 entradas con dest distinto: tiempo del instalador relativo al esquema 2 equivalente (no depende de la
        # maquina) y misma decision. Una busqueda por lista en la regla "dest igual al path de otra entrada" tardaba minutos.
        self.make_source()
        self.f4_target(dict(SAMPLE))
        timings = {}
        for name, state in (("2", self.f4_big_state(2)), ("3", self.f4_big_state(3)),
                            ("3 con choque", self.f4_big_state(3, clash=True))):
            with self.subTest(state=name):
                self.dump_state(state)
                start = time.perf_counter()
                code, out, err = self.run_install("-DryRun")
                timings[name] = time.perf_counter() - start
                self.assertEqual(code, 0, (out + err)[:500])
                if name == "3 con choque":
                    self.assertIn("HUERFANO=0", out)
                    self.assertIn("dest igual al path de otra entrada", err)
                else:
                    self.assertIn("HUERFANO=2000", out)
                    self.assertEqual(err, "")
        self.assertLessEqual(timings["3"], 3 * timings["2"] + 2, timings)
        self.assertLessEqual(timings["3 con choque"], 3 * timings["2"] + 2, timings)

    def test_f4t3_huge_values_give_short_stderr_in_state_and_manifest(self):
        # Toda ruta del estado o del manifiesto puede medir cientos de miles de caracteres y casar con la lista
        # permitida: los mensajes la recortan. Estado ausente: todo IGUAL, exit 0, solo el aviso en stderr.
        self.make_source()
        huge = "agents/" + "a" * 450000 + ".md"
        h = "%064x" % 7

        def entry(**kw):
            base = {"path": huge, "sha256": h, "written": h, "level": 5}
            base.update(kw)
            return base

        cases = {
            "esquema 2, written invalido": (2, [entry(written="zz")]),
            "esquema 2, level invalido": (2, [entry(level=9)]),
            "esquema 2, sha256 invalido": (2, [entry(sha256="zz")]),
            "esquema 2, ruta duplicada": (2, [entry(), entry()]),
            "esquema 3, written invalido": (3, [entry(written="zz", dest="agents/x.md")]),
            "esquema 3, level invalido": (3, [entry(level=9, dest="agents/x.md")]),
            "esquema 3, sin dest": (3, [entry()]),
            "esquema 3, dest no texto": (3, [entry(dest=5)]),
            "esquema 3, dest fuera de agents": (3, [entry(dest="rules/agentes.md")]),
            "esquema 3, dest demasiado largo": (3, [entry(dest="agents/" + "b" * 400000 + ".md")]),
        }
        for name, (schema, files) in cases.items():
            with self.subTest(case=name):
                self.f4_target(dict(SAMPLE))
                self.dump_state({"schema": schema, "algorithm": "sha256", "eol": "lf", "files": files})
                code, out, err = self.run_install("-DryRun")
                self.assertEqual(code, 0, (out + err)[:500])
                self.assertLess(len(err.encode("utf-8")), 1000, len(err))
                self.assert_clean_unreadable_warning(err)
        good = json.loads(read(self.src, "install-manifest.json"))
        for name, files in (("sha256 invalido", [{"path": huge, "sha256": "zz"}]),
                            ("ruta duplicada", [{"path": huge, "sha256": h}, {"path": huge, "sha256": h}])):
            with self.subTest(case="manifiesto, " + name):
                write(self.src, "install-manifest.json", json.dumps(dict(good, files=files)).encode("ascii"))
                code, out, err = self.run_install("-DryRun")
                self.assertEqual(code, 1, (out + err)[:500])
                self.assertLess(len(err.encode("utf-8")), 1000, len(err))

    @staticmethod
    def d5_reason(dest):
        short = dest[:40] + "..." if len(dest) > 40 else dest
        return ("el destino " + short + f" de agents/{nm.QA}.md es ahora un archivo del manifiesto; si el "
                "repositorio anadio un agente con el nombre de tu alias, elige otro alias y repite con -Force")

    def test_f4t3_case59_dest_equal_to_a_manifest_path_is_absent_with_the_d5_warning(self):
        for alias in ('tester', 'a' * 50):
            with self.subTest(alias=alias):
                self.f4_case59(alias)

    def f4_case59(self, alias):
        dest = 'agents/' + alias + '.md'
        # Caso 59 (E3, S14): el estado dice que el agente de pruebas pasa a tester y el repositorio ahora trae agents/tester.md: el estado se
        # trata como ausente con el aviso de D5; lo que cambio sale MODIFICADO (exit 3, nada escrito); con -Force
        # respaldo (sin el estado invalido) y sobrescritura; ni ACTUALIZAR ni HUERFANO. Control: sin tester en el
        # manifiesto el mismo estado es valido y agents/tester.md sale HUERFANO, sin aviso.
        old = dict(SAMPLE, **{f"agents/{nm.QA}.md": (nm.QA.encode() + b" viejo\n")})
        new_source = dict(old, **{f"agents/{nm.QA}.md": (nm.QA.encode() + b" nuevo\n"), dest: b"agente del repositorio\n"})
        edited = (nm.QA.encode() + b" editado a mano\n")

        def prepare(source):
            self.make_source(source)
            self.f4_target(dict(old, **{f"agents/{nm.QA}.md": edited}))
            data = self.f4_state3(files=old, dests={f"agents/{nm.QA}.md": dest})
            self.dump_state(data)
            return data

        state = prepare(new_source)
        self.assertIsNotNone(ar.state3_problem(state, sorted(new_source)))
        raw = read(self.target, self.STATE)
        before = snapshot(self.target)
        for mode in (["-DryRun"], []):
            with self.subTest(mode=mode):
                code, out, err = self.run_install(*mode)
                self.assertEqual(code, 3, out + err)
                st = self.states(out)
                self.assertEqual(st[f"agents/{nm.QA}.md"], "MODIFICADO")
                self.assertEqual(st[dest], "NUEVO")
                self.assertNotIn("ACTUALIZAR", set(st.values()))
                self.assertNotIn("HUERFANO", set(st.values()))
                self.assertIn("aviso:", err)
                self.assertIn("no se pudo leer o no es valido (" + self.d5_reason(dest) + "). Se trata como ausente: no se respalda.", err)
                self.assertTrue(err.isascii())
                self.assertEqual(snapshot(self.target), before)
                self.assertEqual(read(self.target, self.STATE), raw)
        backup = os.path.join(self.tmp, "respaldo")
        code, out, err = self.run_install("-Force", "-BackupDir", backup)
        self.assertEqual(code, 0, out + err)
        self.assertIn(self.d5_reason(dest), err)
        self.assertEqual(self.f4_tree(backup), {f"agents/{nm.QA}.md": edited})
        self.assertEqual(read(self.target, f"agents/{nm.QA}.md"), (nm.QA.encode() + b" nuevo\n"))
        self.assertEqual(read(self.target, dest), b"agente del repositorio\n")
        self.assert_state(5)
        # Control: el manifiesto no trae agents/tester.md.
        shutil.rmtree(backup, ignore_errors=True)
        control_source = dict(new_source)
        del control_source[dest]
        state = prepare(control_source)
        self.assertIsNone(ar.state3_problem(state, sorted(control_source)))
        code, out, err = self.run_install("-DryRun")
        self.assertEqual(code, 3, out + err)
        st = self.states(out)
        self.assertEqual(st[f"agents/{nm.QA}.md"], "MODIFICADO")
        self.assertEqual(st[dest], "HUERFANO")
        self.assertNotIn("aviso", err)

    def test_f4t3_read_state_without_manifest_paths_fails_clearly(self):
        # Llamar a Read-State sin la lista del manifiesto (o con $null) lanza un error claro, no desactiva la regla.
        self.make_source()
        self.f4_target(dict(SAMPLE))
        self.write_state(dict(SAMPLE), schema=3)
        self.patch_script("$prevLevel = $null",
                          "try { [void](Read-State $statePath $null) } catch { Write-Err ('PROBE ' + $_.Exception.Message) }")
        code, out, err = self.run_install("-DryRun")
        self.assertEqual(code, 0, out + err)
        self.assertIn("PROBE falta la lista de rutas del manifiesto (ManifestPaths)", err)

    def test_f4t3_read_manifest_still_requires_schema_1(self):
        # install-manifest.json sigue siendo esquema 1: un manifiesto con schema 3 (y dest) no es valido.
        self.make_source()
        good = json.loads(read(self.src, "install-manifest.json"))
        for schema in (2, 3):
            with self.subTest(schema=schema):
                bad = dict(good, schema=schema)
                bad["files"] = [dict(f, dest=f["path"]) for f in good["files"]]
                write(self.src, "install-manifest.json", json.dumps(bad).encode("ascii"))
                code, out, err = self.run_install("-DryRun")
                self.assertEqual(code, 1, out + err)
                self.assertIn("schema debe ser 1", err)
                self.assertFalse(os.path.exists(self.target))

    def test_f4t3_dest_never_leads_to_a_write_or_delete(self):
        # Un estado forjado con un dest valido solo puede dar un HUERFANO informado: ni se borra, ni se respalda, ni
        # se escribe en esa ruta (bytes y mtime intactos tras una instalacion real con -Force).
        self.make_source()
        disk = dict(SAMPLE)
        disk["agents/ajeno.md"] = b"archivo del usuario\n"
        self.f4_target(disk)
        self.write_state(dict(SAMPLE), schema=3, dests={"agents/alfa.md": "agents/ajeno.md"})
        before = snapshot(self.target)["agents\\ajeno.md" if os.name == "nt" else "agents/ajeno.md"]
        backup = os.path.join(self.tmp, "respaldo")
        out, err = self.install_ok("-Force", "-BackupDir", backup)
        self.assertEqual(self.states(out)["agents/ajeno.md"], "HUERFANO")
        after = snapshot(self.target)["agents\\ajeno.md" if os.name == "nt" else "agents/ajeno.md"]
        self.assertEqual(after, before)
        self.assertNotIn("agents/ajeno.md", self.f4_tree(backup))
        self.assertEqual(self.leftover_temps(), [])

    # --- Fase 4, T4: destRel (ruta de destino) separada del rol en los pasos 4 a 9 ---
    # Estas pruebas inyectan, tras el ancla `# Alias:`, un destRel que no es la identidad (sin alias configurados en
    # produccion destRel es la identidad; con alias lo calcula T5 antes del ancla). El mapa viaja en la variable de
    # entorno F4_DESTS ("rol=destino;rol=destino"): el mismo script (parcheado una vez) sirve para varias corridas con
    # destinos distintos, y las ayudas existentes (assert_reparse_rejected, ...) lo heredan sin cambios.

    F4T4_INJECT = ("foreach ($f4pair in ([string]$env:F4_DESTS).Split([char]59)) { if ($f4pair.Length -gt 0) "
                   "{ $f4kv = $f4pair.Split([char]61); $destRel[$f4kv[0]] = $f4kv[1] } }")
    F4T4_ALFA = "agents/alfa.md"
    F4T4_BETA = "agents/beta.md"
    F4T4_TESTER = "agents/tester.md"
    F4T4_DEV = "agents/dev.md"

    def f4t4_prepare(self, files=None):
        self.make_source(files)
        self.patch_script("# Alias:", self.F4T4_INJECT)

    def f4t4_set(self, mapping):
        """Fija el destRel inyectado para las corridas siguientes ({} = identidad)."""
        self.addCleanup(os.environ.pop, "F4_DESTS", None)
        os.environ["F4_DESTS"] = ";".join("%s=%s" % kv for kv in mapping.items())

    def f4t4_manifest(self):
        return read(self.src, "install-manifest.json")

    def f4t4_copied(self, out):
        return [l.split(": ", 1)[1].strip() for l in out.splitlines() if l.startswith("Copiado: ")]

    def f4t4_role_path_absent(self):
        self.assertFalse(os.path.exists(os.path.join(self.target, "agents", "alfa.md")))

    def test_f4t4_case26_clean_install_writes_only_in_the_dest_path(self):
        # Caso 26: el archivo del rol alfa se escribe SOLO en agents/tester.md; Copiado: y la fila llevan esa ruta; el
        # estado es el de la referencia (esquema 3 con dest en todas las entradas).
        self.f4t4_prepare()
        self.f4t4_set({self.F4T4_ALFA: self.F4T4_TESTER})
        backup = os.path.join(self.tmp, "respaldo")
        out, err = self.install_ok("-BackupDir", backup)
        self.assertEqual(read(self.target, self.F4T4_TESTER), SAMPLE[self.F4T4_ALFA])
        self.f4t4_role_path_absent()
        copied = self.f4t4_copied(out)
        self.assertIn(self.F4T4_TESTER, copied)
        self.assertNotIn(self.F4T4_ALFA, copied)
        self.assertEqual(len(copied), 5)
        st = self.states(out)
        self.assertEqual(st[self.F4T4_TESTER], "NUEVO")
        self.assertNotIn(self.F4T4_ALFA, st)
        self.assertEqual(len(st), 5)
        self.assertEqual(set(st.values()), {"NUEVO"})
        self.assertIn("Verificado: 5 archivo(s)", out)
        self.assertEqual(read(self.target, self.STATE),
                         ar.state_for3(self.f4t4_manifest(), None, 5, {self.F4T4_ALFA: self.F4T4_TESTER}))
        self.assertIn(b'"schema": 3', read(self.target, self.STATE))
        self.assertFalse(os.path.exists(backup))
        self.assertEqual(self.leftover_temps(), [])
        self.assertNotIn("no se pudo leer o no es valido", err)
        self.assert_nothing_written_outside_target_and_backup()

    def test_f4t4_case26_dryrun_shows_the_dest_path_and_writes_nothing(self):
        self.f4t4_prepare()
        self.f4t4_set({self.F4T4_ALFA: self.F4T4_TESTER})
        code, out, err = self.run_install("-DryRun")
        self.assertEqual(code, 0, out + err)
        st = self.states(out)
        self.assertEqual(st[self.F4T4_TESTER], "NUEVO")
        self.assertNotIn(self.F4T4_ALFA, st)
        self.assertIn("NUEVO=5", out)
        self.assertFalse(os.path.exists(self.target))
        self.assert_nothing_written_outside_target_and_backup()

    def test_f4t4_case27_actualizar_backs_up_the_dest_path(self):
        # Caso 27 (a): destino con alias intacto segun el estado: ACTUALIZAR, respaldo en <respaldo>/<ruta de destino>.
        self.f4t4_prepare()
        self.f4t4_set({self.F4T4_ALFA: self.F4T4_TESTER})
        self.install_ok()
        prev_state = read(self.target, self.STATE)
        new = dict(SAMPLE)
        new[self.F4T4_ALFA] = b"alfa 2\n"
        self.make_source(new)
        backup = os.path.join(self.tmp, "respaldo")
        code, out, err = self.run_install("-DryRun", "-BackupDir", backup)
        self.assertEqual(code, 0, out + err)
        st = self.states(out)
        self.assertEqual(st[self.F4T4_TESTER], "ACTUALIZAR")
        self.assertEqual(sorted(k for k, v in st.items() if v == "ACTUALIZAR"), [self.F4T4_TESTER])
        self.assertIn("Respaldo: ", out)
        self.assertFalse(os.path.exists(backup))
        out, err = self.install_ok("-BackupDir", backup)
        self.assertEqual(read(backup, self.F4T4_TESTER), SAMPLE[self.F4T4_ALFA])
        self.assertFalse(os.path.exists(os.path.join(backup, "agents", "alfa.md")))
        self.assertIn("Respaldado: " + self.F4T4_TESTER, out)
        self.assertEqual(read(self.target, self.F4T4_TESTER), b"alfa 2\n")
        self.f4t4_role_path_absent()
        # el estado cambio (alfa tiene otro written): el anterior va al respaldo
        self.assertEqual(read(backup, self.STATE), prev_state)
        self.assertEqual(read(self.target, self.STATE),
                         ar.state_for3(self.f4t4_manifest(), None, 5, {self.F4T4_ALFA: self.F4T4_TESTER}))
        self.assertEqual(self.f4_tree(backup).keys(), {self.F4T4_TESTER, self.STATE})

    def test_f4t4_case27_hand_edited_dest_is_modificado_and_force_backs_it_up(self):
        # Caso 27 (b): edicion a mano del archivo con alias: MODIFICADO (exit 3, nada escrito); con -Force, respaldo
        # de la ruta de destino y sobrescritura.
        self.f4t4_prepare()
        self.f4t4_set({self.F4T4_ALFA: self.F4T4_TESTER})
        self.install_ok()
        write(self.target, self.F4T4_TESTER, b"editado a mano\n")
        before = snapshot(self.target)
        backup = os.path.join(self.tmp, "respaldo")
        code, out, err = self.run_install("-BackupDir", backup)
        self.assertEqual(code, 3, out + err)
        self.assertEqual(self.states(out)[self.F4T4_TESTER], "MODIFICADO")
        self.assertIn(self.F4T4_TESTER, err)
        self.assertNotIn(self.F4T4_ALFA, err)
        self.assertEqual(snapshot(self.target), before)
        self.assertFalse(os.path.exists(backup))
        out, err = self.install_ok("-Force", "-BackupDir", backup)
        self.assertEqual(read(backup, self.F4T4_TESTER), b"editado a mano\n")
        self.assertFalse(os.path.exists(os.path.join(backup, "agents", "alfa.md")))
        self.assertEqual(read(self.target, self.F4T4_TESTER), SAMPLE[self.F4T4_ALFA])
        self.f4t4_role_path_absent()
        # el segundo estado no cambia (written igual): solo el archivo editado va al respaldo
        self.assertEqual(self.f4_tree(backup), {self.F4T4_TESTER: b"editado a mano\n"})

    def test_f4t4_case27_file_in_the_role_path_is_an_orphan_and_is_never_touched(self):
        # El archivo previo en la ruta del rol queda HUERFANO informado: sin tocar (bytes y mtime), sin respaldar,
        # tambien con -Force. Una vez reescrito el estado deja de informarse.
        self.f4t4_prepare()
        self.f4t4_set({})
        self.install_ok()
        role_file = os.path.join(self.target, "agents", "alfa.md")
        old = os.stat(role_file).st_mtime_ns - 5_000_000_000
        os.utime(role_file, ns=(old, old))
        prev_state = read(self.target, self.STATE)
        before = snapshot(self.target)["agents\\alfa.md" if os.name == "nt" else "agents/alfa.md"]
        self.f4t4_set({self.F4T4_ALFA: self.F4T4_TESTER})
        code, out, err = self.run_install("-DryRun")
        self.assertEqual(code, 0, out + err)
        st = self.states(out)
        self.assertEqual(st[self.F4T4_TESTER], "NUEVO")
        self.assertEqual(st[self.F4T4_ALFA], "HUERFANO")
        self.assertEqual(sorted(k for k, v in st.items() if v == "HUERFANO"), [self.F4T4_ALFA])
        self.assertIn("HUERFANO=1", out)
        backup = os.path.join(self.tmp, "respaldo")
        out, err = self.install_ok("-Force", "-BackupDir", backup)
        self.assertEqual(self.states(out)[self.F4T4_ALFA], "HUERFANO")
        after = snapshot(self.target)["agents\\alfa.md" if os.name == "nt" else "agents/alfa.md"]
        self.assertEqual(after, before)
        self.assertEqual(read(self.target, self.F4T4_TESTER), SAMPLE[self.F4T4_ALFA])
        self.assertEqual(self.f4_tree(backup), {self.STATE: prev_state})
        self.assertEqual(read(self.target, self.STATE),
                         ar.state_for3(self.f4t4_manifest(), None, 5, {self.F4T4_ALFA: self.F4T4_TESTER}))
        out, err = self.install_ok()
        self.assertEqual(set(self.states(out).values()), {"IGUAL"})
        self.assertNotIn(self.F4T4_ALFA, self.states(out))

    def test_f4t4_role_path_is_never_inspected_when_it_has_another_destination(self):
        # Ni el reanalisis, ni la carpeta, ni el bloqueo de la ruta del rol importan: no se mira. Una junction en
        # agents/alfa.md no impide instalar alfa en agents/tester.md.
        self.f4t4_prepare()
        self.f4t4_set({self.F4T4_ALFA: self.F4T4_TESTER})
        os.makedirs(os.path.join(self.target, "agents"))
        link = os.path.join(self.target, "agents", "alfa.md")
        self.make_link_dir(link, self.outside)
        self.addCleanup(lambda: os.path.isdir(link) and os.rmdir(link))
        out, err = self.install_ok()
        self.assertEqual(read(self.target, self.F4T4_TESTER), SAMPLE[self.F4T4_ALFA])
        self.assertEqual(os.listdir(self.outside), [])

    def test_f4t4_case28_verification_names_the_dest_path_exit4(self):
        # Caso 28: archivo alterado en el Paso 8: exit 4 y el mensaje nombra la ruta de destino (no la del rol).
        self.f4t4_prepare()
        self.f4t4_set({self.F4T4_ALFA: self.F4T4_TESTER})
        victim = os.path.join(self.target, "agents", "tester.md").replace("'", "''")
        self.patch_script("# Paso 8:", "[System.IO.File]::WriteAllBytes('%s', [byte[]]@(65))" % victim)
        code, out, err = self.run_install()
        self.assertEqual(code, 4, out + err)
        self.assertIn("la verificacion posterior fallo", err)
        failed = err.split("la verificacion posterior fallo", 1)[1]
        self.assertIn(self.F4T4_TESTER, failed.splitlines()[1])
        self.assertNotIn(self.F4T4_ALFA, err)
        self.assertFalse(os.path.exists(os.path.join(self.target, self.STATE)))
        self.f4t4_role_path_absent()

    @unittest.skipUnless(os.name == "nt", "el atributo de solo lectura bloquea el reemplazo solo en Windows")
    def test_f4t4_copy_failure_names_the_dest_path_exit4(self):
        self.f4t4_prepare()
        self.f4t4_set({self.F4T4_ALFA: self.F4T4_TESTER})
        self.install_ok()
        new = dict(SAMPLE)
        new[self.F4T4_ALFA] = b"alfa 2\n"
        self.make_source(new)
        self.inject_readonly_at_step7(self.F4T4_TESTER)
        code, out, err = self.run_install()
        self.assertEqual(code, 4, out + err)
        self.assertIn("fallo la copia de " + self.F4T4_TESTER, err)
        self.assertNotIn(self.F4T4_ALFA, err)

    def test_f4t4_case29_reparse_point_in_the_dest_path_exit1_in_both_modes(self):
        self.f4t4_prepare()
        self.f4t4_set({self.F4T4_ALFA: self.F4T4_TESTER})
        os.makedirs(os.path.join(self.target, "agents"))
        link = os.path.join(self.target, "agents", "tester.md")
        self.make_link_dir(link, self.outside)
        self.addCleanup(lambda: os.path.isdir(link) and os.rmdir(link))
        self.assert_reparse_rejected(expect_in_err="tester.md", outside_before=snapshot(self.outside))
        self.assert_reparse_rejected("-Force", expect_in_err="tester.md", outside_before=snapshot(self.outside))
        self.assertEqual(os.listdir(self.outside), [])

    def test_f4t4_case29_folder_in_the_dest_path_exit1_in_both_modes(self):
        self.f4t4_prepare()
        self.f4t4_set({self.F4T4_ALFA: self.F4T4_TESTER})
        os.makedirs(os.path.join(self.target, "agents", "tester.md"))
        before = snapshot(self.target)
        for mode in (["-DryRun"], [], ["-Force"]):
            with self.subTest(mode=mode):
                code, out, err = self.run_install(*mode)
                self.assertEqual(code, 1, out + err)
                self.assertIn("es una carpeta, no un archivo", err)
                self.assertIn("tester.md", err)
                self.assertNotIn("Copiado", out)
                self.assertEqual(snapshot(self.target), before)

    def test_f4t4_case29_file_where_a_folder_is_needed_exit1_in_both_modes(self):
        # Una de las carpetas intermedias de la ruta de destino es un archivo (agents/ en este caso).
        self.f4t4_prepare()
        self.f4t4_set({self.F4T4_ALFA: self.F4T4_TESTER})
        write(self.target, "agents", b"soy un archivo")
        for mode in (["-DryRun"], []):
            with self.subTest(mode=mode):
                code, out, err = self.run_install(*mode)
                self.assertEqual(code, 1, out + err)
                self.assertIn("es un archivo y deberia ser una carpeta", err)
                self.assertNotIn("Copiado", out)

    def test_f4t4_case29_read_only_dest_exit1_in_both_modes(self):
        self.f4t4_prepare()
        self.f4t4_set({self.F4T4_ALFA: self.F4T4_TESTER})
        self.install_ok()
        new = dict(SAMPLE)
        new[self.F4T4_ALFA] = b"alfa 2\n"
        self.make_source(new)
        self.make_readonly(self.F4T4_TESTER)
        before = snapshot(self.target)
        for mode in (["-DryRun"], []):
            with self.subTest(mode=mode):
                code, out, err = self.run_install(*mode)
                self.assertEqual(code, 1, out + err)
                self.assertIn("solo lectura", err)
                self.assertIn("tester.md", err)
                self.assertNotIn("Copiado", out)
                self.assertEqual(snapshot(self.target), before)

    @unittest.skipUnless(os.name == "nt", "el bloqueo de uso compartido es de Windows")
    def test_f4t4_case29_locked_dest_exit1_in_both_modes(self):
        self.f4t4_prepare()
        self.f4t4_set({self.F4T4_ALFA: self.F4T4_TESTER})
        self.install_ok()
        new = dict(SAMPLE)
        new[self.F4T4_ALFA] = b"alfa 2\n"
        self.make_source(new)
        self.lock_file(os.path.join(self.target, "agents", "tester.md"), self.GENERIC_READ, 1)
        before = snapshot(self.target)
        for mode in (["-DryRun"], []):
            with self.subTest(mode=mode):
                code, out, err = self.run_install(*mode)
                self.assertEqual(code, 1, out + err)
                self.assertIn("bloqueado", err)
                self.assertIn("tester.md", err)
                self.assertNotIn("Copiado", out)
                self.assertEqual(snapshot(self.target), before)

    def test_f4t4_case30_hook_goes_first_with_a_non_identity_dest(self):
        # Caso 30: el hook (rol fijo, Path) va primero aunque el agente con otro destino sea el primero del manifiesto.
        self.f4t4_prepare()
        self.f4t4_set({self.F4T4_ALFA: self.F4T4_TESTER})
        out, err = self.install_ok()
        copied = self.f4t4_copied(out)
        self.assertEqual(copied[0], "hooks/agent_guard.py")
        self.assertIn(self.F4T4_TESTER, copied)
        # tambien cuando el hook ya existe y se actualiza
        new = dict(SAMPLE)
        new["hooks/agent_guard.py"] = b"print('guard 2')\n"
        new[self.F4T4_ALFA] = b"alfa 2\n"
        self.make_source(new)
        out, err = self.install_ok()
        copied = self.f4t4_copied(out)
        self.assertEqual(copied[0], "hooks/agent_guard.py")
        self.assertEqual(sorted(copied), sorted(["hooks/agent_guard.py", self.F4T4_TESTER]))

    def test_f4t4_case31_second_run_is_all_igual_and_does_not_rewrite_the_state(self):
        # Caso 31: el estado esquema 3 que escribio T4 se relee como valido: segunda corrida todo IGUAL, ni estado, ni
        # respaldo, ni aviso.
        self.f4t4_prepare()
        self.f4t4_set({self.F4T4_ALFA: self.F4T4_TESTER, self.F4T4_BETA: self.F4T4_DEV})
        self.install_ok()
        before = snapshot(self.target)
        backup = os.path.join(self.tmp, "respaldo")
        code, out, err = self.run_install("-DryRun", "-BackupDir", backup)
        self.assertEqual(code, 0, out + err)
        self.assertEqual(set(self.states(out).values()), {"IGUAL"})
        self.assertNotIn("Respaldo:", out)
        out, err = self.install_ok("-BackupDir", backup)
        self.assertEqual(set(self.states(out).values()), {"IGUAL"})
        self.assertEqual(len(self.states(out)), 5)
        self.assertIn("escritos=0 IGUAL=5", out)
        self.assertNotIn("Estado:", out)
        self.assertNotIn("Copiado", out)
        self.assertNotIn("Respaldado", out)
        self.assertNotIn("no se pudo leer o no es valido", err)
        self.assertEqual(snapshot(self.target), before)
        self.assertFalse(os.path.exists(backup))

    def test_f4t4_changing_the_alias_leaves_one_orphan_per_old_dest(self):
        self.f4t4_prepare()
        self.f4t4_set({self.F4T4_ALFA: self.F4T4_TESTER})
        self.install_ok()
        prev_state = read(self.target, self.STATE)
        tester_before = snapshot(self.target)["agents\\tester.md" if os.name == "nt" else "agents/tester.md"]
        self.f4t4_set({self.F4T4_ALFA: self.F4T4_DEV})
        backup = os.path.join(self.tmp, "respaldo")
        out, err = self.install_ok("-BackupDir", backup)
        st = self.states(out)
        self.assertEqual(st[self.F4T4_DEV], "NUEVO")
        self.assertEqual(st[self.F4T4_TESTER], "HUERFANO")
        self.assertEqual(sorted(k for k, v in st.items() if v == "HUERFANO"), [self.F4T4_TESTER])
        self.assertEqual(read(self.target, self.F4T4_DEV), SAMPLE[self.F4T4_ALFA])
        self.f4t4_role_path_absent()
        after = snapshot(self.target)["agents\\tester.md" if os.name == "nt" else "agents/tester.md"]
        self.assertEqual(after, tester_before)
        self.assertEqual(read(self.target, self.STATE),
                         ar.state_for3(self.f4t4_manifest(), None, 5, {self.F4T4_ALFA: self.F4T4_DEV}))
        self.assertEqual(self.f4_tree(backup), {self.STATE: prev_state})

    def test_f4t4_swapping_two_dests_classifies_each_path_against_its_own_state_entry(self):
        # alfa: tester a dev; beta: dev a tester. Cada ruta de destino lleva los bytes del OTRO rol: intactas segun
        # prevByDest (ruta a written), asi que son ACTUALIZAR (no MODIFICADO) y los dos viejos van al respaldo.
        self.f4t4_prepare()
        self.f4t4_set({self.F4T4_ALFA: self.F4T4_TESTER, self.F4T4_BETA: self.F4T4_DEV})
        self.install_ok()
        self.assertNotEqual(SAMPLE[self.F4T4_ALFA], SAMPLE[self.F4T4_BETA])
        self.f4t4_set({self.F4T4_ALFA: self.F4T4_DEV, self.F4T4_BETA: self.F4T4_TESTER})
        backup = os.path.join(self.tmp, "respaldo")
        out, err = self.install_ok("-BackupDir", backup)
        st = self.states(out)
        self.assertEqual(st[self.F4T4_DEV], "ACTUALIZAR")
        self.assertEqual(st[self.F4T4_TESTER], "ACTUALIZAR")
        self.assertEqual(sorted(k for k, v in st.items() if v == "HUERFANO"), [])
        self.assertEqual(read(self.target, self.F4T4_DEV), SAMPLE[self.F4T4_ALFA])
        self.assertEqual(read(self.target, self.F4T4_TESTER), SAMPLE[self.F4T4_BETA])
        self.assertEqual(read(backup, self.F4T4_DEV), SAMPLE[self.F4T4_BETA])
        self.assertEqual(read(backup, self.F4T4_TESTER), SAMPLE[self.F4T4_ALFA])

    def test_f4t4_removing_the_alias_orphans_the_alias_file_and_goes_back_to_schema2(self):
        # Primero sin alias, luego con alias (el archivo del rol queda), luego sin alias otra vez: el del rol sale IGUAL
        # (sus bytes son los que se escribirian), el del alias HUERFANO, y el estado vuelve a esquema 2.
        self.f4t4_prepare()
        self.f4t4_set({})
        self.install_ok()
        self.assert_state(5)
        self.f4t4_set({self.F4T4_ALFA: self.F4T4_TESTER})
        self.install_ok()
        self.assertIn(b'"schema": 3', read(self.target, self.STATE))
        self.f4t4_set({})
        out, err = self.install_ok()
        st = self.states(out)
        self.assertEqual(st[self.F4T4_ALFA], "IGUAL")
        self.assertEqual(st[self.F4T4_TESTER], "HUERFANO")
        self.assertEqual(read(self.target, self.F4T4_TESTER), SAMPLE[self.F4T4_ALFA])
        self.assert_state(5)
        self.assertNotIn(b'"dest"', read(self.target, self.STATE))
        # sin el archivo viejo del rol en disco: NUEVO
        os.remove(os.path.join(self.target, "agents", "alfa.md"))
        self.f4t4_set({self.F4T4_ALFA: self.F4T4_DEV})
        self.install_ok()
        os.remove(os.path.join(self.target, "agents", "tester.md"))
        self.f4t4_set({})
        out, err = self.install_ok()
        st = self.states(out)
        self.assertEqual(st[self.F4T4_ALFA], "NUEVO")
        self.assertEqual(st[self.F4T4_DEV], "HUERFANO")
        self.assert_state(5)

    def test_f4t4_identity_keeps_schema2_without_dest(self):
        # Con la identidad (tambien dicha de forma explicita) el estado es el esquema 2 de siempre.
        self.f4t4_prepare()
        self.f4t4_set({self.F4T4_ALFA: self.F4T4_ALFA, "hooks/agent_guard.py": "hooks/agent_guard.py"})
        self.install_ok()
        self.assert_state(5)
        self.assertNotIn(b'"dest"', read(self.target, self.STATE))
        self.assertIn(b'"schema": 2', read(self.target, self.STATE))

    def test_f4t4_level_cell_is_looked_up_by_role_not_by_dest_path(self):
        # Con un destRel no identidad, la celda de la tabla de niveles sigue buscandose por ROL: el archivo trae el
        # model: y el effort: del rol y la linea Ajuste: lleva la ruta de destino.
        mapping = {f"agents/{nm.PLANNER}.md": "agents/dev.md", f"agents/{nm.WRITER}.md": "agents/qa.md"}
        self.f4t4_prepare(LEVEL_SAMPLE)
        self.f4t4_set(mapping)
        write(self.target, self.CONFIG, b'{"level": 3}')
        out, err = self.install_ok()
        expected = level_expected(LEVEL_SAMPLE, 3)
        self.assertNotEqual(expected[f"agents/{nm.PLANNER}.md"], LEVEL_SAMPLE[f"agents/{nm.PLANNER}.md"])
        self.assertEqual(read(self.target, "agents/dev.md"), expected[f"agents/{nm.PLANNER}.md"])
        self.assertEqual(read(self.target, "agents/qa.md"), expected[f"agents/{nm.WRITER}.md"])
        self.assertFalse(os.path.exists(os.path.join(self.target, "agents", f"{nm.PLANNER}.md")))
        self.assertFalse(os.path.exists(os.path.join(self.target, "agents", f"{nm.WRITER}.md")))
        table = lr.read_script_table()
        for role, dest in ((nm.PLANNER, "dev"), (nm.WRITER, "qa")):
            model, effort = table[(3, role)]
            self.assertIn("Ajuste: agents/%s.md  model: %s  effort: %s" % (dest, model, effort), out.splitlines())
            self.assertNotIn("Ajuste: agents/%s.md" % role, out)
        self.assertEqual(read(self.target, self.STATE),
                         ar.state_for3(self.f4t4_manifest(), level_hashes(LEVEL_SAMPLE, 3), 3, mapping))
        # reinstalar igual: todo IGUAL
        out, err = self.install_ok()
        self.assertEqual(set(self.states(out).values()), {"IGUAL"})

    def test_f4t4_level_change_with_an_alias_updates_the_dest_file(self):
        mapping = {f"agents/{nm.PLANNER}.md": "agents/dev.md"}
        self.f4t4_prepare(LEVEL_SAMPLE)
        self.f4t4_set(mapping)
        write(self.target, self.CONFIG, b'{"level": 3}')
        self.install_ok()
        e3 = level_expected(LEVEL_SAMPLE, 3)[f"agents/{nm.PLANNER}.md"]
        e4 = level_expected(LEVEL_SAMPLE, 4)[f"agents/{nm.PLANNER}.md"]
        self.assertNotEqual(e3, e4)
        write(self.target, self.CONFIG, b'{"level": 4}')
        backup = os.path.join(self.tmp, "respaldo")
        out, err = self.install_ok("-BackupDir", backup)
        self.assertEqual(self.states(out)["agents/dev.md"], "ACTUALIZAR")
        self.assertIn("Nivel anterior: 3", out)
        self.assertEqual(read(self.target, "agents/dev.md"), e4)
        self.assertEqual(read(backup, "agents/dev.md"), e3)
        self.assertEqual(read(self.target, self.STATE),
                         ar.state_for3(self.f4t4_manifest(), level_hashes(LEVEL_SAMPLE, 4), 4, mapping))

    def test_f4t4_dest_of_75_chars_is_rejected_before_writing_in_both_modes(self):
        # Tope en el limite: agents/ + 64 + .md = 74 vale; 75 es demasiado larga.
        long75 = "agents/" + "a" * 65 + ".md"
        self.assertEqual(len(long75), 75)
        self.f4t4_prepare()
        self.f4t4_set({self.F4T4_ALFA: long75})
        for mode in (["-DryRun"], []):
            code, out, err = self.run_install(*mode)
            self.assertEqual(code, 1, out + err)
            self.assertIn("error: la ruta de destino de ", err)
            self.assertIn("es demasiado larga", err)
            self.assertIn("No se escribio nada", err)
            self.assertNotIn(long75, out + err)
            self.assertFalse(os.path.exists(self.target))
            self.assertNotIn("Copiado", out)
        self.assert_nothing_written_outside_target_and_backup()

    def test_f4t4_dest_of_exactly_74_chars_is_accepted(self):
        ok74 = "agents/" + "a" * 64 + ".md"
        self.assertEqual(len(ok74), 74)
        self.f4t4_prepare()
        self.f4t4_set({self.F4T4_ALFA: ok74})
        code, out, err = self.run_install("-DryRun")
        self.assertEqual(code, 0, out + err)
        self.assertFalse(os.path.exists(self.target))
        out, err = self.install_ok()
        self.assertEqual(read(self.target, ok74), SAMPLE[self.F4T4_ALFA])
        self.f4t4_role_path_absent()

    def test_f4t4_dest_equal_to_a_manifest_path_without_repeats_is_rejected_by_manifest_check(self):
        # Sin repetidos (alfa -> beta.md, beta -> dev.md): sólo la comprobacion contra el manifiesto puede rechazarlo.
        self.f4t4_prepare()
        self.f4t4_set({self.F4T4_ALFA: self.F4T4_BETA, self.F4T4_BETA: self.F4T4_DEV})
        for mode in (["-DryRun"], []):
            code, out, err = self.run_install(*mode)
            self.assertEqual(code, 1, out + err)
            self.assertIn("error: la ruta de destino de ", err)
            self.assertIn("coincide con un archivo del manifiesto", err)
            self.assertNotIn("repite", err)
            self.assertIn("No se escribio nada", err)
            self.assertFalse(os.path.exists(self.target))
            self.assertNotIn("Copiado", out)
        self.assert_nothing_written_outside_target_and_backup()

    def test_f4t4_invalid_dest_table_is_exit1_before_writing_in_both_modes(self):
        # Defensa en profundidad: ninguna ruta de destino que no cumpla las reglas del estado (D1 a D7) llega a un
        # destino de escritura, venga de donde venga. El mensaje nombra el rol y nunca la ruta.
        alfa, beta = self.F4T4_ALFA, self.F4T4_BETA
        cases = {
            "con ..": {alfa: "agents/../x.md"},
            "mayusculas": {alfa: "agents/Tester.md"},
            "reservado de Windows": {alfa: "agents/con.md"},
            "barra inicial": {alfa: "/agents/x.md"},
            "dos puntos": {alfa: "agents/x:y.md"},
            "sale de agents/": {alfa: "rules/agentes.md"},
            "ruta de otro archivo del manifiesto": {alfa: "agents/beta.md"},
            "archivo fijo cambiado": {"hooks/agent_guard.py": "agents/x.md"},
            "demasiado larga": {alfa: "agents/" + "a" * 72 + ".md"},
            "repetida": {alfa: "agents/x.md", beta: "agents/x.md"},
        }
        for name, mapping in cases.items():
            with self.subTest(case=name):
                shutil.rmtree(self.src, ignore_errors=True)
                os.makedirs(self.src)
                shutil.copyfile(SCRIPT, os.path.join(self.src, "install.ps1"))
                self.f4t4_prepare()
                self.f4t4_set(mapping)
                shutil.rmtree(self.target, ignore_errors=True)
                for mode in (["-DryRun"], []):
                    code, out, err = self.run_install(*mode)
                    self.assertEqual(code, 1, out + err)
                    self.assertIn("error: la ruta de destino de ", err)
                    self.assertIn("No se escribio nada", err)
                    for bad in mapping.values():
                        self.assertNotIn(bad, out + err)
                    self.assertFalse(os.path.exists(self.target))
                    self.assertNotIn("Copiado", out)
                self.assert_nothing_written_outside_target_and_backup()

    # --- Fase 4, T5: transformacion de textos y activacion de los alias (casos 32 a 40 y 56 del plan) ---

    F4T5_MSG = "error: no se pueden aplicar los alias a "

    def f4t5_source(self, files=None, crlf=False):
        files = ALIAS_SAMPLE if files is None else files
        self.make_source(files, crlf=crlf)
        return files

    def f4t5_config(self, aliases, level=None):
        return self.write_config(self.alias_config(aliases, level=level))

    def assert_alias_installed(self, files, level, aliases):
        """Cada archivo del destino es, byte a byte, el de la referencia; ningun agents/<rol>.md con alias queda; el
        estado es el de la referencia (esquema 3 si algun destino difiere del rol, si no el esquema 2)."""
        expected = alias_expected(files, aliases, level)
        hashes, dests = {}, {}
        for rel, (dest, data) in expected.items():
            self.assertEqual(read(self.target, dest), data, rel)
            hashes[rel] = bm.canonical_sha256(data)
            dests[rel] = dest
            if dest != rel:
                self.assertFalse(os.path.exists(os.path.join(self.target, *rel.split("/"))), rel)
        manifest = read(self.src, "install-manifest.json")
        if any(d != r for r, d in dests.items()):
            want = ar.state_for3(manifest, hashes, level, dests)
        else:
            want = lr.state_for(manifest, hashes, level)
        self.assertEqual(read(self.target, self.STATE), want)

    def test_f4t5_case32_clean_install_with_one_alias_matches_the_reference(self):
        files = self.f4t5_source()
        self.f4t5_config(ALIAS_ONE)
        out, err = self.install_ok()
        # el unico aviso es el de siempre de un -Target distinto de ~/.claude
        self.assertEqual(err.strip().count("aviso:"), 1, err)
        self.assertNotIn("error", err)
        self.assert_alias_installed(files, 5, ALIAS_ONE)
        self.assertFalse(os.path.exists(os.path.join(self.target, "agents", f"{nm.QA}.md")))
        self.assertIn(b"\nname: amigo-qa\n", read(self.target, "agents/amigo-qa.md"))
        self.assertIn(b'"schema": 3', read(self.target, self.STATE))
        self.assertIn(b'"dest": "agents/amigo-qa.md"', read(self.target, self.STATE))
        self.assertIn(f"Alias: {nm.QA} -> amigo-qa (agents/amigo-qa.md)", out.splitlines())
        copied = self.f4t4_copied(out)
        self.assertEqual(copied[0], "hooks/agent_guard.py")
        self.assertIn("agents/amigo-qa.md", copied)
        self.assertNotIn(f"agents/{nm.QA}.md", copied)
        self.assertEqual(self.states(out)["agents/amigo-qa.md"], "NUEVO")
        self.assertNotIn(f"agents/{nm.QA}.md", self.states(out))
        self.assertEqual(self.leftover_temps(), [])

    def test_f4t5_case32_four_aliases_dryrun_and_idempotence(self):
        files = self.f4t5_source()
        self.f4t5_config(ALIAS_FOUR)
        code, out, err = self.run_install("-DryRun")
        self.assertEqual(code, 0, out + err)
        self.assertEqual([l for l in out.splitlines() if l.startswith("Alias:")],
                         alias_lines(ALIAS_FOUR))
        st = self.states(out)
        for dest in ("agents/mapa.md", "agents/dev.md", "agents/redactor.md", "agents/amigo-qa.md"):
            self.assertEqual(st[dest], "NUEVO")
        for role in (nm.PLANNER, nm.DEVELOPER, nm.WRITER, nm.QA):
            self.assertNotIn("agents/%s.md" % role, st)
        self.assertEqual(os.listdir(self.target), [self.CONFIG])
        self.install_ok()
        self.assert_alias_installed(files, 5, ALIAS_FOUR)
        # segunda corrida: todo IGUAL, estado intacto
        state_before = snapshot(self.target)[self.STATE]
        out, err = self.install_ok()
        self.assertEqual(set(self.states(out).values()), {"IGUAL"})
        self.assertEqual(snapshot(self.target)[self.STATE], state_before)

    def test_f4t5_case32_an_alias_for_a_role_outside_the_manifest_only_changes_the_texts(self):
        # Alias para un rol sin archivo en el manifiesto: se aplica a los textos y no hay archivo que renombrar.
        files = {k: v for k, v in ALIAS_SAMPLE.items() if k != f"agents/{nm.QA}.md"}
        self.f4t5_source(files)
        self.f4t5_config(ALIAS_ONE)
        self.install_ok()
        self.assert_alias_installed(files, 5, ALIAS_ONE)
        self.assertNotIn("agents/amigo-qa.md", self.f4_tree(self.target))
        self.assertIn(b"AMIGO-QA", read(self.target, "docs/agentes.md"))

    def test_f4t5_case33_only_name_description_and_body_change_and_hooks_is_untouched(self):
        files = self.f4t5_source()
        self.f4t5_config(ALIAS_FOUR)
        self.install_ok()
        for role in (nm.PLANNER, nm.DEVELOPER, nm.WRITER, nm.QA):
            src = files["agents/%s.md" % role].decode("utf-8").split("\n")
            dst = read(self.target, "agents/%s.md" % ALIAS_FOUR[role])
            self.assertNotIn(b"\r", dst)
            self.assertTrue(dst.endswith(b"\n"))
            out = dst.decode("utf-8").split("\n")
            self.assertEqual(len(out), len(src))
            close = src.index("---", 1)
            self.assertEqual(out.index("---", 1), close)
            for i, (a, b) in enumerate(zip(src, out)):
                if a != b:
                    self.assertTrue(i > close or a.startswith(("name:", "description:")), (role, i, a, b))
            self.assertEqual(out[1:close].count("name: " + ALIAS_FOUR[role]), 1)
        # el bloque hooks: del agente de pruebas, byte a byte (con el model: de dentro incluido)
        src = files[f"agents/{nm.QA}.md"]
        dst = read(self.target, "agents/amigo-qa.md")
        block = ("\n".join(QA_HOOKS) + "\n").encode("ascii")
        self.assertIn(block, src)
        self.assertIn(block, dst)
        # las lineas de tools:, model: y color: del frontmatter, intactas
        for role in (nm.PLANNER, nm.DEVELOPER, nm.WRITER, nm.QA):
            dst = read(self.target, "agents/%s.md" % ALIAS_FOUR[role])
            for line in (b"tools: Read, Grep\n", b"model: sonnet\n", b"color: blue\n"):
                self.assertIn(line, dst)

    def test_f4t5_case34_four_forms_and_word_boundary_in_literal_text(self):
        # Los bytes se comparan con la referencia y ademas con cadenas literales (no solo con la referencia).
        files = self.f4t5_source()
        table = {nm.DEVELOPER: "dev", nm.WRITER: "redactor"}
        self.f4t5_config(table)
        self.install_ok()
        self.assert_alias_installed(files, 5, table)
        rules = read(self.target, "rules/agentes.md").decode("utf-8")
        for needle in ("`dev`", "Dev (Sonnet): corregir", "| DEV | implementar |", "@agent-dev", "@agent-redactor",
                       "agents/dev.md", "`redactor`", "| REDACTOR | docs |"):
            self.assertIn(needle, rules)
        left = rules.replace(f"{nm.QA.capitalize()}é, ñ{nm.DEVELOPER}, é{nm.WRITER.upper()} y {nm.WRITER.upper()}Á", "")
        for needle in (nm.DEVELOPER, nm.DEVELOPER.capitalize(), nm.DEVELOPER.upper(), f"agents/{nm.DEVELOPER}.md", f"`{nm.WRITER}`", f"{nm.WRITER.upper()} |", f"@agent-{nm.WRITER}"):
            self.assertNotIn(needle, left)
        # con el escritor aliado, las palabras que lo contienen no se tocan
        redactor = read(self.target, "agents/redactor.md").decode("utf-8")
        self.assertIn("Quien escribe, describe, reescribe o sobrescribe; escriben. Describe. redactor.", redactor)
        self.assertIn("Sobrescribe y reescribe: igual.", rules)
        for broken in ("esredactor", "deredactor", "redactorn", "reredactor", "sobreredactor"):
            self.assertNotIn(broken, rules + redactor)
        # el agente desarrollador: ruta de destino, forma Capitalizada y MAYUSCULAS
        body = read(self.target, "agents/dev.md").decode("utf-8")
        self.assertIn("Usa `dev`, Dev (Sonnet): tarea, @agent-dev, agents/dev.md y ~/.claude/agents/dev.md.", body)
        self.assertIn("Eres DEV.", body)

    def test_f4t5_case35_cross_references_and_files_that_name_no_aliased_role(self):
        files = self.f4t5_source()
        self.f4t5_config({nm.WRITER: "redactor"})
        self.install_ok()
        self.assert_alias_installed(files, 5, {nm.WRITER: "redactor"})
        # el planificador, el desarrollador y el agente de pruebas no nombran al escritor: bytes del origen; name: intacto
        for role in (nm.PLANNER, nm.DEVELOPER, nm.QA):
            self.assertEqual(read(self.target, "agents/%s.md" % role), files["agents/%s.md" % role], role)
        self.assertIn(b"\nname: redactor\n", read(self.target, "agents/redactor.md"))
        # referencia cruzada: el desarrollador sin alias propio, el planificador con alias
        shutil.rmtree(self.target)
        self.f4t5_config({nm.PLANNER: "mapa"})
        self.install_ok()
        self.assert_alias_installed(files, 5, {nm.PLANNER: "mapa"})
        developer = read(self.target, f"agents/{nm.DEVELOPER}.md").decode("utf-8")
        self.assertIn(f"\nname: {nm.DEVELOPER}\n", developer)
        self.assertIn("description: Implements one unit of the MAPA plan.\n", developer)
        self.assertIn(f"Eres {nm.DEVELOPER.upper()}.", developer)
        self.assertEqual(read(self.target, f"agents/{nm.WRITER}.md"), files[f"agents/{nm.WRITER}.md"])
        # un archivo que no nombra ningun rol con alias sale IGUAL en la segunda corrida
        out, err = self.install_ok()
        self.assertEqual(set(self.states(out).values()), {"IGUAL"})

    def f4t5_defects(self):
        """Variantes defectuosas del agente desarrollador (con alias en el desarrollador y en el agente de pruebas)."""
        text = ALIAS_SAMPLE[f"agents/{nm.DEVELOPER}.md"].decode("utf-8")
        return {
            "sin name": text.replace(f"name: {nm.DEVELOPER}\n", ""),
            "name duplicado": text.replace(f"name: {nm.DEVELOPER}\n", f"name: {nm.DEVELOPER}\nname: {nm.DEVELOPER}\n"),
            "name con otro valor": text.replace(f"name: {nm.DEVELOPER}\n", "name: otro\n"),
            "description multilinea": text.replace(f"description: Implements one unit of the {nm.PLANNER.upper()} plan.\n",
                                                   f"description: Implements one unit\n  of the {nm.PLANNER.upper()} plan.\n"),
            "sin description": text.replace(f"description: Implements one unit of the {nm.PLANNER.upper()} plan.\n", ""),
            "description duplicada": text.replace("tools:", "description: otra\ntools:"),
            "rol en tools": text.replace("tools: Read, Grep", f"tools: Agent({nm.QA}), Read"),
            "rol en hooks": text.replace("tools: Read, Grep", f"tools: Read\nhooks:\n  x: {nm.QA}"),
            "sin cierre": text.replace("color: blue\n---\n", "color: blue\n"),
            "continuacion tras name": text.replace(f"name: {nm.DEVELOPER}\n", f"name: {nm.DEVELOPER}\n  extra\n"),
            "color con CR oculto": text.replace("color: blue\n", "color: orange\rhooks: x\n"),
            "tools fuera de ASCII": text.replace("tools: Read, Grep", "tools: Read, Grép"),
        }

    def test_f4t5_case36_defective_frontmatter_exit1_in_both_modes_and_nothing_is_written(self):
        table = {nm.DEVELOPER: "dev", nm.QA: "amigo-qa"}
        for label, text in self.f4t5_defects().items():
            with self.subTest(defect=label):
                files = dict(ALIAS_SAMPLE)
                files[f"agents/{nm.DEVELOPER}.md"] = text.encode("utf-8")
                self.assertIsNotNone(self.alias_transform_error(files, table), label)
                self.f4t5_source(files)
                self.f4t5_config(table)
                before = snapshot(self.target)
                listing = sorted(os.listdir(self.tmp))
                for mode in (["-DryRun"], []):
                    code, out, err = self.run_install(*mode)
                    self.assert_quiet_failure(code, out, err, before, listing)
                    self.assertTrue(err.startswith(self.F4T5_MSG + f"agents/{nm.DEVELOPER}.md: "), err)
                    self.assertTrue(err.strip().endswith(". No se escribio nada."), err)
                    self.assertNotIn("amigo-qa", err)
                    if label in ("rol en tools", "rol en hooks"):
                        self.assertIn("referencia a un rol en una linea del frontmatter", err)
                shutil.rmtree(self.target)

    def test_f4t5_case36_a_defect_in_a_file_without_its_own_alias_also_stops(self):
        # Con tabla efectiva no vacia los nueve agentes pasan por la transformacion: un defecto en uno sin alias propio
        # tambien detiene la instalacion (el mensaje nombra su ruta).
        files = dict(ALIAS_SAMPLE)
        files[f"agents/{nm.PLANNER}.md"] = files[f"agents/{nm.PLANNER}.md"].replace((b"name: " + nm.PLANNER.encode() + b"\n"), b"")
        self.f4t5_source(files)
        self.f4t5_config(ALIAS_ONE)
        for mode in (["-DryRun"], []):
            code, out, err = self.run_install(*mode)
            self.assertEqual(code, 1, out + err)
            self.assertTrue(err.startswith(self.F4T5_MSG + f"agents/{nm.PLANNER}.md: "), err)
            self.assertEqual(os.listdir(self.target), [self.CONFIG])

    def test_f4t5_case36_agent_without_body_and_without_final_lf_installs_with_aliases(self):
        # Archivo que termina en el cierre --- sin LF final: no hay lineas tras el cierre, el cuerpo no se transforma.
        files = dict(ALIAS_SAMPLE)
        files[f"agents/{nm.PLANNER}.md"] = (b"---\nname: " + nm.PLANNER.encode() + b"\ndescription: Plans.\nmodel: opus\n---")
        self.assertIsNone(self.alias_transform_error(files, ALIAS_ONE))
        self.f4t5_source(files)
        self.f4t5_config(ALIAS_ONE)
        for mode in (["-DryRun"], []):
            code, out, err = self.run_install(*mode)
            self.assertEqual(code, 0, out + err)
        self.assert_alias_installed(files, 5, ALIAS_ONE)
        self.assertEqual(read(self.target, f"agents/{nm.PLANNER}.md"), files[f"agents/{nm.PLANNER}.md"])

    def test_f4t5_case36_the_two_texts_have_no_frontmatter_rules(self):
        # rules/agentes.md y docs/agentes.md no tienen frontmatter: cualquier texto vale.
        files = dict(ALIAS_SAMPLE)
        files["rules/agentes.md"] = (b"sin encabezado, " + nm.DEVELOPER.encode() + b" y " + nm.QA.upper().encode() + b"\n")
        self.f4t5_source(files)
        self.f4t5_config(ALIAS_ONE)
        self.install_ok()
        self.assert_alias_installed(files, 5, ALIAS_ONE)

    def test_f4t5_case37_a_defect_only_matters_with_aliases(self):
        for label, text in self.f4t5_defects().items():
            with self.subTest(defect=label):
                files = dict(ALIAS_SAMPLE)
                files[f"agents/{nm.DEVELOPER}.md"] = text.encode("utf-8")
                for cfg in (None, b"{}", b'{"aliases": {}}', (b'{"aliases": {"' + nm.DEVELOPER.encode() + b'": "' + nm.DEVELOPER.encode() + b'", "' + nm.QA.encode() + b'": "' + nm.QA.encode() + b'"}}')):
                    self.f4t5_source(files)
                    if cfg is not None:
                        self.write_config(cfg)
                    out, err = self.install_ok()
                    self.assertNotIn("error", err)
                    self.assertNotIn("autocomprobacion", err)
                    for rel, data in files.items():
                        self.assertEqual(read(self.target, rel), data, rel)
                    self.assertNotIn("Alias:", out)
                    shutil.rmtree(self.target)

    def test_f4t5_case38_the_transformation_only_runs_with_a_non_empty_effective_table(self):
        marker = "[Console]::Out.WriteLine('ALIAS-LLAMADO ' + $Kind + ' ' + $Role)"
        self.f4t5_source()
        self.patch_script("function ConvertTo-AliasBytes", marker)
        for config, calls in ((None, 0), (b'{"level": 5}', 0), (b"{}", 0), (b'{"aliases": {}}', 0),
                              ((b'{"aliases": {"' + nm.DEVELOPER.encode() + b'": "' + nm.DEVELOPER.encode() + b'"}}'), 0), (b'{"level": 3, "aliases": {}}', 0),
                              (self.alias_config(ALIAS_ONE), 6), (self.alias_config(ALIAS_FOUR, level=3), 6)):
            with self.subTest(config=config):
                shutil.rmtree(self.target, ignore_errors=True)
                if config is not None:
                    self.write_config(config)
                for mode in (["-DryRun"], []):
                    code, out, err = self.run_install(*mode)
                    self.assertEqual(code, 0, out + err)
                    called = [l for l in out.splitlines() if l.startswith("ALIAS-LLAMADO")]
                    self.assertEqual(len(called), calls)
                    if calls:
                        self.assertEqual(sorted(l.split()[1] for l in called), ["agent"] * 4 + ["text"] * 2)

    def test_f4t5_case39_self_check_catches_a_corrupted_result_in_both_modes(self):
        # $aliasResult se estropea justo despues de construirlo: la autocomprobacion detiene la instalacion con exit 1
        # y sin escribir nada. Cada variante toca algo distinto (cuerpo, name:, hooks:, numero de lineas, residuo...).
        variants = {
            "ultimo caracter": "$aliasResult[$aliasResult.Length - 2] = 88",
            "name": "$aliasResult = $latin1.GetBytes($latin1.GetString($aliasResult).Replace('name: amigo-qa', 'name: amigo-qb'))",
            "hooks": "$aliasResult = $latin1.GetBytes($latin1.GetString($aliasResult).Replace('hooks:', 'hookz:'))",
            "lineas": "$aliasResult = $latin1.GetBytes($latin1.GetString($aliasResult).Replace('Eres', 'x' + [char]10 + 'Eres'))",
            "residuo": f"$aliasResult = $latin1.GetBytes($latin1.GetString($aliasResult).Replace('AMIGO-QA', '{nm.QA.upper()}'))",
            "description": "$aliasResult = $latin1.GetBytes($latin1.GetString($aliasResult).Replace('description: Runs', 'description:' + [char]10 + '  Runs'))",
        }
        for label, code_line in variants.items():
            with self.subTest(variant=label):
                self.f4t5_source()
                self.patch_script("$aliasResult = $latin1.GetBytes(", code_line)
                self.f4t5_config(ALIAS_ONE)
                before = snapshot(self.target)
                listing = sorted(os.listdir(self.tmp))
                for mode in (["-DryRun"], []):
                    code, out, err = self.run_install(*mode)
                    self.assert_quiet_failure(code, out, err, before, listing)
                    self.assertIn("autocomprobacion", err)
                    self.assertTrue(err.startswith(self.F4T5_MSG), err)
                    self.assertTrue(err.strip().endswith(". No se escribio nada."), err)
                shutil.rmtree(self.target)
                shutil.copyfile(SCRIPT, os.path.join(self.src, "install.ps1"))

    def test_f4t5_case39_self_check_also_covers_the_two_texts(self):
        # Solo archivos de texto (sin frontmatter): el recorrido en paralelo los pilla igual.
        files = {k: v for k, v in ALIAS_SAMPLE.items() if k.startswith(("rules", "docs", "hooks"))}
        self.f4t5_source(files)
        self.patch_script("$aliasResult = $latin1.GetBytes(", "$aliasResult[$aliasResult.Length - 2] = 88")
        self.f4t5_config(ALIAS_ONE)
        before = snapshot(self.target)
        listing = sorted(os.listdir(self.tmp))
        code, out, err = self.run_install("-DryRun")
        self.assert_quiet_failure(code, out, err, before, listing)
        self.assertIn("autocomprobacion", err)
        self.assertTrue(err.startswith(self.F4T5_MSG), err)

    def test_f4t5_case40_crlf_and_high_bytes_give_the_same_result_as_lf(self):
        results = {}
        for crlf in (False, True):
            shutil.rmtree(self.target, ignore_errors=True)
            files = self.f4t5_source(crlf=crlf)
            self.f4t5_config(ALIAS_FOUR)
            self.install_ok()
            results[crlf] = self.f4_tree(self.target)
            self.assert_alias_installed(files, 5, ALIAS_FOUR)
        self.assertEqual(results[False], results[True])
        for rel, data in results[True].items():
            self.assertNotIn(b"\r", data, rel)
            data.decode("utf-8")
        # los bytes altos se conservan: la comilla angular y la letra acentuada siguen en su sitio
        rules = results[True]["rules/agentes.md"]
        self.assertIn("«AMIGO-QA sólo escribe tests»".encode("utf-8"), rules)
        self.assertEqual(rules.count("é".encode("utf-8")), ALIAS_SAMPLE["rules/agentes.md"].count("é".encode("utf-8")))

    def test_f4t5_case56_boundary_with_high_bytes_in_the_installer(self):
        files = self.f4t5_source()
        self.f4t5_config(ALIAS_ONE)
        self.install_ok()
        self.assert_alias_installed(files, 5, ALIAS_ONE)
        for rel in ("rules/agentes.md", "docs/agentes.md", "agents/amigo-qa.md"):
            text = read(self.target, rel).decode("utf-8")
            self.assertIn("«AMIGO-QA sólo escribe tests»", text, rel)
            self.assertNotIn(f"«{nm.QA.upper()}", text, rel)
        for rel in ("rules/agentes.md", "agents/amigo-qa.md"):
            text = read(self.target, rel).decode("utf-8")
            # pegado a una letra acentuada no se reemplaza (antes y despues)
            self.assertIn(f"{nm.QA.capitalize()}é", text, rel)
            self.assertIn(f"ñ{nm.DEVELOPER}", text, rel)
        self.assertIn(f"é{nm.WRITER.upper()} y {nm.WRITER.upper()}Á", read(self.target, "rules/agentes.md").decode("utf-8"))
        # tras la apertura de interrogacion y entre raya y espacio, si se reemplaza
        shutil.rmtree(self.target)
        self.f4t5_config({nm.WRITER: "redactor", nm.DEVELOPER: "dev"})
        self.install_ok()
        rules = read(self.target, "rules/agentes.md").decode("utf-8")
        self.assertIn("¿redactor escribe o describe?", rules)
        docs = read(self.target, "docs/agentes.md").decode("utf-8")
        self.assertIn(f"«DEV, REDACTOR y {nm.PLANNER.upper()}… dev — {nm.QA}.", docs)
        # con el desarrollador y el escritor aliados, pegados a una letra acentuada (antes y despues) siguen intactos
        self.assertIn(f"{nm.QA.capitalize()}é, ñ{nm.DEVELOPER}, é{nm.WRITER.upper()} y {nm.WRITER.upper()}Á no cambian.", rules)
        for broken in ("ñdev", "éREDACTOR", "REDACTORÁ"):
            self.assertNotIn(broken, rules)

    def test_f4t5_the_hook_and_other_files_are_never_transformed(self):
        files = self.f4t5_source()
        self.f4t5_config(ALIAS_FOUR)
        self.install_ok()
        self.assertEqual(read(self.target, "hooks/agent_guard.py"), files["hooks/agent_guard.py"])
        self.assertEqual(read(self.target, "agents/alfa.md"), files["agents/alfa.md"])
        state = json.loads(read(self.target, self.STATE))
        by_path = {f["path"]: f for f in state["files"]}
        self.assertEqual(by_path["hooks/agent_guard.py"]["written"], by_path["hooks/agent_guard.py"]["sha256"])
        self.assertEqual(by_path["agents/alfa.md"]["written"], by_path["agents/alfa.md"]["sha256"])
        self.assertEqual(by_path["hooks/agent_guard.py"]["dest"], "hooks/agent_guard.py")
        self.assertNotEqual(by_path["docs/agentes.md"]["written"], by_path["docs/agentes.md"]["sha256"])
        # ningun archivo nuevo fuera de los once esperados (los diez de antes y el puntero de la Fase 8)
        self.assertEqual(sorted(self.f4_tree(self.target)), sorted(
            ["agents/mapa.md", "agents/dev.md", "agents/redactor.md", "agents/amigo-qa.md", "agents/alfa.md",
             "rules/agentes.md", "docs/agentes.md", "hooks/agent_guard.py", self.STATE, self.CONFIG,
             "synclayer-source.json"]))

    def test_f4t5_alias_and_level_use_the_cell_of_the_role_not_the_destination(self):
        files = self.f4t5_source()
        table = {nm.PLANNER: "mapa", nm.QA: "amigo-qa"}
        self.f4t5_config(table, level=3)
        out, err = self.install_ok()
        self.assert_alias_installed(files, 3, table)
        mapa = read(self.target, "agents/mapa.md").decode("utf-8")
        self.assertIn("\nmodel: opus\n", mapa)
        self.assertIn("\neffort: medium\n", mapa)
        self.assertIn("\nname: mapa\n", mapa)
        lines = out.splitlines()
        self.assertIn("Ajuste: agents/mapa.md  model: opus  effort: medium", lines)
        self.assertIn("Ajuste: agents/amigo-qa.md  model: sonnet  effort: -", lines)
        self.assertEqual(len([l for l in lines if l.startswith("Ajuste:")]), 4)
        # el hooks: del agente de pruebas sigue intacto con nivel y alias
        self.assertIn(("\n".join(QA_HOOKS) + "\n").encode("ascii"), read(self.target, "agents/amigo-qa.md"))

    # --- Fase 4, T6: alias con niveles, repositorio real y -DryRun (casos 41 a 46 del plan) ---

    F4T6_MODELS = {nm.PLANNER: "claude-fable-5-2", nm.DEVELOPER: "sonnet", nm.QA: "sonnet", nm.WRITER: "sonnet",
                   nm.RESEARCHER: "sonnet", nm.ANALYST: "haiku", nm.REVIEWER: "opus", nm.SECURITY: "opus", nm.DEBUGGER: "opus"}
    F4T6_HOOKED = (nm.QA, nm.REVIEWER, nm.SECURITY, nm.DEBUGGER)   # los cuatro del muestreo sintetico
    F4T6_HOOKED_REAL = tuple(nm.GUARDED)   # los seis agentes del repositorio real que llevan el bloque hooks:

    def f4t6_nine_sample(self):
        """Los nueve agentes (frontmatter de una linea por clave, los cuatro con guarda con su bloque hooks:, cuerpo con
        referencias cruzadas a otros roles), las reglas, la guia y el hook, como los de ALIAS_SAMPLE."""
        files = {}
        for role, model in self.F4T6_MODELS.items():
            lines = ["---", "name: " + role, "description: Rol " + role.upper() + f" que avisa a {nm.DEVELOPER.upper()} y a {nm.SECURITY.upper()}.",
                     "tools: Read, Grep", "model: " + model]
            if role in self.F4T6_HOOKED:
                lines += QA_HOOKS
            lines += ["color: blue", "---",
                      "Eres " + role.upper() + f". Habla con `{nm.DEVELOPER}`, {nm.QA.capitalize()} y @agent-{nm.PLANNER}; «" + role.upper() +
                      f" sólo escribe tests». {nm.WRITER} describe y escribe.\n"]
            files["agents/%s.md" % role] = "\n".join(lines).encode("utf-8")
        for rel in ("rules/agentes.md", "docs/agentes.md", "hooks/agent_guard.py"):
            files[rel] = ALIAS_SAMPLE[rel]
        return files

    def f4t6_cell(self, level, role):
        return lr.read_script_table()[(level, role)]

    def f4t6_close_shift(self, level, role, src_lines, close):
        """Desplazamiento esperado del cierre del frontmatter: +1 si la celda del nivel pone effort: y el origen no lo trae,
        -1 si la celda lo quita y el origen lo trae; 0 en el nivel 5 y para los roles fuera de LEVEL_ROLES."""
        if level == 5 or role not in nm.LEVEL_ROLES:   # el nivel 5 es el repositorio: sin filas, nada cambia
            return 0
        has = any(src_lines[i].startswith("effort:") for i in range(1, close))
        wants = self.f4t6_cell(level, role)[1] != lr.NO_EFFORT
        return int(wants) - int(has)

    def f4t6_prepare(self, files, table, level):
        """Origen nuevo con `files`, destino vacio y la configuracion de `table` y `level`."""
        self.f4t5_source(files)
        shutil.rmtree(self.target, ignore_errors=True)
        self.f4t5_config(table, level=level)

    def test_f4t6_case41_alias_and_level_together_levels_1_to_4(self):
        files = self.f4t6_nine_sample()
        table = dict(self.ALIAS_NINE)
        level_agents = lr.read_ps_list("LevelAgents")
        for level in (1, 2, 3, 4):
            with self.subTest(level=level):
                self.f4t6_prepare(files, table, level)
                out, err = self.install_ok()
                self.assert_alias_installed(files, level, table)
                lines = out.splitlines()
                for role in ar.roles():
                    dest = "agents/%s.md" % table[role]
                    data = read(self.target, dest)
                    self.assertFalse(os.path.exists(os.path.join(self.target, "agents", role + ".md")), role)
                    text = data.decode("utf-8")
                    front = text.split("\n---\n")[0]
                    if role in level_agents:
                        # la celda es la del ROL, no la del alias: model: y effort: del frontmatter, una vez cada uno
                        model, effort = self.f4t6_cell(level, role)
                        self.assertEqual(front.count("\nmodel: %s\n" % model), 1, (level, role))
                        if effort != "-":
                            self.assertEqual(front.count("\neffort: %s\n" % effort), 1, (level, role))
                        else:
                            self.assertNotIn("\neffort:", front)
                        self.assertIn("Ajuste: %s  model: %s  effort: %s" % (dest, model, effort), lines)
                    else:
                        # revisor, seguridad y depurador: modelo y hooks: del origen con cualquier alias
                        self.assertNotIn("Ajuste: " + dest, "\n".join(lines))
                        self.assertIn("\nmodel: %s\n" % self.F4T6_MODELS[role], text)
                        self.assertNotIn("\neffort:", front)
                    if role in self.F4T6_HOOKED:
                        self.assertIn(("\n".join(QA_HOOKS) + "\n").encode("ascii"), data, role)
                    self.assertIn("\nname: %s\n" % table[role], text)
                ajustes = [l for l in lines if l.startswith("Ajuste:")]
                self.assertEqual(len(ajustes), len(level_agents))
                for role in ar.roles():
                    self.assertFalse([l for l in ajustes if l.startswith("Ajuste: agents/%s.md " % role)], role)
                self.assertIn("Verificado: %d archivo(s) escritos coinciden con lo esperado para el nivel %d y los alias."
                              % (len(files), level), lines)
                self.assertEqual(read(self.target, "hooks/agent_guard.py"), files["hooks/agent_guard.py"])

    def test_f4t6_case41_alias_then_level_equals_level_then_alias(self):
        # Los dos ordenes de la referencia dan los mismos bytes, y son los que escribe el instalador.
        files = self.f4t6_nine_sample()
        table = dict(self.ALIAS_NINE)
        for level in (1, 4):
            with self.subTest(level=level):
                self.f4t6_prepare(files, table, level)
                self.install_ok()
                for role in lr.read_ps_list("LevelAgents"):
                    model, effort = self.f4t6_cell(level, role)
                    other = ar.transform_agent(lr.render_expected(files["agents/%s.md" % role], model, effort), role, table)
                    self.assertEqual(read(self.target, "agents/%s.md" % table[role]), other, (level, role))
                    self.assertEqual(alias_expected(files, table, level)["agents/%s.md" % role][1], other, (level, role))

    def test_f4t6_case41_a_level_change_with_aliases_keeps_the_role_cell(self):
        files = self.f4t6_nine_sample()
        table = dict(self.ALIAS_NINE)
        self.f4t6_prepare(files, table, 2)
        self.install_ok()
        self.f4t5_config(table, level=4)
        out, err = self.install_ok()
        self.assertIn("Nivel anterior: 2", out.splitlines())
        self.assert_alias_installed(files, 4, table)
        model, effort = self.f4t6_cell(4, nm.DEVELOPER)
        self.assertIn("\nmodel: %s\n" % model, read(self.target, "agents/dev.md").decode("utf-8"))

    def f4t6_repo_files(self):
        manifest = json.loads(read(ROOT, "install-manifest.json"))
        return {f["path"]: read(ROOT, f["path"]) for f in manifest["files"]}

    def test_f4t6_case42_real_repository_nine_aliases_levels_5_and_3(self):
        files = self.f4t6_repo_files()
        self.assertEqual(len(files), mr.MANAGED_FILES)
        table = dict(self.ALIAS_NINE)
        texts = ["agents/%s.md" % r for r in ar.roles()] + ["rules/agentes.md", "docs/agentes.md"]
        for level in (5, 3):
            with self.subTest(level=level):
                self.f4t6_prepare(files, table, level)
                # el manifiesto del repositorio, no uno regenerado: el hook se verifica contra su hash
                shutil.copyfile(os.path.join(ROOT, "install-manifest.json"), os.path.join(self.src, "install-manifest.json"))
                manifest = json.loads(read(self.src, "install-manifest.json"))
                hook_sha = {f["path"]: f["sha256"] for f in manifest["files"]}["hooks/agent_guard.py"]
                out, err = self.install_ok()
                self.assertNotIn("error", err)
                self.assert_alias_installed(files, level, table)
                tree = self.f4_tree(self.target)
                tree.pop(self.CONFIG)
                self.assertEqual(len(tree), mr.INSTALLED_TREE, sorted(tree))
                self.assertEqual(sorted(p for p in tree if p.startswith("agents/")),
                                 sorted("agents/%s.md" % a for a in table.values()))
                for role in ar.roles():
                    self.assertNotIn("agents/%s.md" % role, tree)
                # el hook: bytes y hash del manifiesto, sin transformar
                self.assertEqual(bm.canonical_sha256(tree["hooks/agent_guard.py"]), hook_sha)
                self.assertEqual(tree["hooks/agent_guard.py"], files["hooks/agent_guard.py"].replace(b"\r\n", b"\n"))
                # sin residuo: ningun nombre de rol en los once textos instalados salvo las subcadenas conocidas. Busqueda
                # simple, sin la regla de limite de palabra de la implementacion; tambien entre « y » (la guia)
                for rel in texts:
                    text = tree[ar.dest_for(rel, table)].decode("utf-8")
                    for role in ar.roles():
                        # assertFalse y no assertNotIn: si falla, no imprime el texto entero dos veces
                        self.assertFalse(role in text.lower(), (rel, role))
                    # los roles entre comillas angulares son subcadenas del texto completo: el bucle de arriba ya los cubre
                # revisor, seguridad y depurador: frontmatter igual salvo name: y description:
                for role in (nm.REVIEWER, nm.SECURITY, nm.DEBUGGER):
                    src = files["agents/%s.md" % role].decode("utf-8").replace("\r\n", "\n").split("\n")
                    dst = tree["agents/%s.md" % table[role]].decode("utf-8").split("\n")
                    close = src.index("---", 1)
                    self.assertEqual(dst.index("---", 1), close)
                    for i in range(1, close):
                        if not src[i].startswith(("name:", "description:")):
                            self.assertEqual(dst[i], src[i], (role, i))
                self.assertIn("Verificado: %d archivo(s) escritos coinciden con lo esperado para el nivel %d y los alias."
                              % (mr.MANAGED_FILES, level), out.splitlines())

    def test_f4t6_case43_dryrun_with_aliases_lists_aliases_and_dest_rows_and_writes_nothing(self):
        files = self.f4t6_nine_sample()
        table = dict(self.ALIAS_NINE)
        self.f4t6_prepare(files, table, 3)
        before = snapshot(self.target)
        listing = sorted(os.listdir(self.tmp))
        code, out, err = self.run_install("-DryRun")
        self.assertEqual(code, 0, out + err)
        self.assertEqual(snapshot(self.target), before)
        self.assertEqual(sorted(os.listdir(self.tmp)), listing)
        self.assertEqual(os.listdir(self.target), [self.CONFIG])
        lines = out.splitlines()
        self.assertEqual([l for l in lines if l.startswith("Alias:")],
                         ["Alias: %s -> %s (agents/%s.md)" % (r, table[r], table[r]) for r in ar.roles()])
        st = self.states(out)
        for role in ar.roles():
            self.assertEqual(st["agents/%s.md" % table[role]], "NUEVO")
            self.assertNotIn("agents/%s.md" % role, st)
        # origen sintetico de los nueve agentes y tres fijos: no es el repositorio, no lleva skills ni lanzador
        self.assertEqual(len(st), len(files))
        self.assertIn("Resumen: NUEVO=%d IGUAL=0 ACTUALIZAR=0 MODIFICADO=0 HUERFANO=0" % len(files), lines)
        ajustes = [l for l in lines if l.startswith("Ajuste:")]
        self.assertEqual(len(ajustes), 6)
        for role in lr.read_ps_list("LevelAgents"):
            model, effort = self.f4t6_cell(3, role)
            self.assertIn("Ajuste: agents/%s.md  model: %s  effort: %s" % (table[role], model, effort), ajustes)
        self.assertNotIn("Copiado", out)
        self.assertNotIn("Verificado", out)
        # lo que muestra el simulacro es lo que despues hace la real: mismas lineas hasta el primer Copiado
        code2, out2, err2 = self.run_install()
        self.assertEqual(code2, 0, out2 + err2)
        plan = lambda text: [l for l in text.split("\nCopiado:", 1)[0].splitlines() if not l.startswith("Modo:")]
        self.assertEqual(plan(out), plan(out2))
        self.assert_alias_installed(files, 3, table)

    def test_f4t6_case44_verification_messages(self):
        files = self.f4t6_nine_sample()
        table = dict(self.ALIAS_NINE)
        cases = ((5, table, "lo esperado para el nivel 5 y los alias"),
                 (3, table, "lo esperado para el nivel 3 y los alias"),
                 (1, table, "lo esperado para el nivel 1 y los alias"),
                 # tabla efectiva vacia (alias igual al rol, o sin alias): los textos de hoy
                 (5, {nm.DEVELOPER: nm.DEVELOPER}, "el manifiesto"), (3, {nm.DEVELOPER: nm.DEVELOPER}, "lo esperado para el nivel 3"),
                 (5, {}, "el manifiesto"))
        for level, aliases, what in cases:
            with self.subTest(level=level, aliases=len(aliases), what=what):
                self.f4t6_prepare(files, aliases, level)
                out, err = self.install_ok()
                self.assertIn("Verificado: %d archivo(s) escritos coinciden con %s." % (len(files), what), out.splitlines())
                # Paso 7: bytes distintos de los esperados: exit 4 y el mismo texto
                self.f4t6_prepare(files, aliases, level)
                try:
                    self.patch_script("Write-Atomic $dest $outBytes[$rel] $existing", "$outBytes[$rel] = [byte[]]@(88)",
                                      before=True)
                    code, out, err = self.run_install()
                    self.assertEqual(code, 4, out + err)
                    self.assertIn("el hash del archivo escrito no coincide con %s\n" % what, err.replace("\r\n", "\n") + "\n")
                finally:
                    # restaura la copia aunque falle una asercion: sin esto las demas iteraciones fallan en cascada
                    shutil.copyfile(SCRIPT, os.path.join(self.src, "install.ps1"))

    def test_f4t6_case45_post_verification_with_aliases_exit4(self):
        files = self.f4t6_nine_sample()
        table = dict(self.ALIAS_NINE)
        self.f4t6_prepare(files, table, 3)
        victim = os.path.join(self.target, "agents", "amigo-qa.md").replace("'", "''")
        self.patch_script("# Paso 8:", "[System.IO.File]::AppendAllText('%s', 'x')" % victim)
        code, out, err = self.run_install()
        self.assertEqual(code, 4, out + err)
        self.assertIn("la verificacion posterior fallo", err)
        failed = [l.strip() for l in err.split("la verificacion posterior fallo:", 1)[1].splitlines() if l.strip()]
        self.assertEqual(failed[:1], ["agents/amigo-qa.md"])
        self.assertNotIn(f"agents/{nm.QA}.md", err)
        self.assertFalse(os.path.exists(os.path.join(self.target, self.STATE)))
        self.assertNotIn("Verificado", out)

    def test_f4t6_ajuste_names_the_dest_path_and_never_the_role_path(self):
        self.f4t6_prepare(self.f4t6_nine_sample(), {nm.DEVELOPER: "dev", nm.RESEARCHER: "explorador"}, 1)
        out, err = self.install_ok()
        lines = out.splitlines()
        model, effort = self.f4t6_cell(1, nm.DEVELOPER)
        self.assertIn("Ajuste: agents/dev.md  model: %s  effort: %s" % (model, effort), lines)
        model, effort = self.f4t6_cell(1, nm.RESEARCHER)
        self.assertIn("Ajuste: agents/explorador.md  model: %s  effort: %s" % (model, effort), lines)
        self.assertFalse([l for l in lines if l.startswith((f"Ajuste: agents/{nm.DEVELOPER}.md", f"Ajuste: agents/{nm.RESEARCHER}.md"))])
        self.assertEqual(len([l for l in lines if l.startswith("Ajuste:")]), 6)

    # Caso 46: salida sin alias, nivel 5, identica a la de antes de la fase. El golden se calculo con el install.ps1 de
    # antes de la Fase 4 (commit 9c33300) y estas mismas ayudas: por paso, codigo de salida, hash de stdout, hash de
    # stderr (con las rutas reemplazadas por <T>, <B>, <H> y <TMP>) y hash del arbol del destino y del respaldo.
    # No es plantilla: el escenario (SAMPLE, nivel 5, sin alias) no contiene ningun rol; lo garantiza el caso 46.
    # Fase 8, T3: unico cambio del golden: el hash de stdout del paso "limpia" (era 67a9f7511ccbfd75), que gana la linea
    # "Origen: synclayer-source.json actualizado." del puntero. El hash del arbol no incluye el puntero (ver tree_digest).
    F4T6_GOLDEN = [
        ["simulacro", 0, "ce93ef3e3bb35424", "e3b0c44298fc1c14", "-", "-"],
        ["limpia", 0, "3dd00e21f941538f", "82b819d5c8b38503", "96eefc2b8f061bbe", "-"],
        ["repetida", 0, "953cf9224ec3bfac", "82b819d5c8b38503", "96eefc2b8f061bbe", "-"],
        ["modificado", 3, "55405763bec5d625", "b1556d3d3801c3ea", "a2cc21adae4f6a35", "-"],
        ["force", 0, "e45f06b6d68001b3", "82b819d5c8b38503", "96eefc2b8f061bbe", "60032c9b6c675ac3"],
        ["actualizar", 0, "3a3cce7654540f01", "82b819d5c8b38503", "00c9444b1dc4cb89", "7753155e2dae7724"],
        ["huerfano", 0, "148f83662d074178", "82b819d5c8b38503", "9511547705801bfe", "111a091266d0050c"],
        ["estado ilegible", 0, "30b266aec73c859e", "2b5b1a2f96879e6c", "9511547705801bfe", "-"],
        ["nivel 5 explicito", 0, "bc2370e30947d44a", "82b819d5c8b38503", "b113db7993f07848", "-"],
        ["origen con CRLF", 0, "bc2370e30947d44a", "82b819d5c8b38503", "b113db7993f07848", "-"],
    ]

    def f4t6_regression_steps(self):
        backups = []

        def norm(text):
            return f4t6_normalize_paths(
                text, [(b, "<B>") for b in backups] + [(self.target, "<T>"), (self.home, "<H>"), (self.tmp, "<TMP>")])

        def digest(text):
            return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]

        def tree_digest(base):
            if not os.path.isdir(base):
                return "-"
            tree = {rel: hashlib.sha256(data).hexdigest()[:16] for rel, data in self.f4_tree(base).items()}
            # Fase 8, T3: el puntero synclayer-source.json lleva la ruta del origen (una carpeta temporal distinta en cada
            # corrida): no entra en el hash del arbol, que asi sigue siendo el de antes de la fase. Se comprueba aparte que
            # esta y que es el esperado (caso 9); su linea nueva Origen: si cambia el hash de stdout del paso "limpia".
            if base == self.target:
                if tree:
                    self.assertEqual(self.f4_tree(base).get("synclayer-source.json"), self.f8t3_expected())
                tree.pop("synclayer-source.json", None)
            return digest(json.dumps(tree, sort_keys=True))

        steps, raw = [], []

        def run(label, *args):
            backup = os.path.join(self.tmp, "respaldo%d" % len(backups))
            backups.append(backup)
            code, out, err = self.run_install("-BackupDir", backup, *args)
            raw.append((label, norm(out), norm(err)))
            steps.append([label, code, digest(norm(out)), digest(norm(err)), tree_digest(self.target), tree_digest(backup)])

        files = dict(SAMPLE)
        self.make_source(files)
        run("simulacro", "-DryRun")
        run("limpia")
        run("repetida")
        write(self.target, "agents/alfa.md", b"editado a mano\n")
        run("modificado")
        run("force", "-Force")
        files["agents/beta.md"] = b"agente beta 2\n"
        self.make_source(files)
        run("actualizar")
        files.pop("agents/beta.md")
        self.make_source(files)
        run("huerfano")
        write(self.target, "synclayer-manifest.json", b"no es json")
        run("estado ilegible")
        self.write_config(b'{"level": 5}')
        run("nivel 5 explicito")
        self.make_source(files, crlf=True)
        run("origen con CRLF")
        return steps, raw

    def test_f4t6_case46_level5_without_aliases_is_identical_to_before_the_phase(self):
        steps, raw = self.f4t6_regression_steps()
        message = "\n".join("--- %s\n%s%s" % item for item in raw)
        self.assertEqual(steps, self.F4T6_GOLDEN, message)
        # el golden no depende de los nombres porque la salida no trae ningun rol (salvo palabras espanolas)
        for _label, out, err in raw:
            text = (out + err).lower()
            self.assertEqual([r for r in nm.ROLES if r in text], [], _label)
        # el golden no es trivial: cubre el simulacro, un exit 3, un respaldo, una actualizacion y un huerfano
        self.assertEqual([s[1] for s in steps], [0, 0, 0, 3, 0, 0, 0, 0, 0, 0])
        text = "\n".join(out for _label, out, _err in raw)
        for needle in ("HUERFANO", "MODIFICADO", "ACTUALIZAR", "Respaldo", "Nivel: 5"):
            self.assertIn(needle, text)
        self.assertNotIn("Alias:", text)
        self.assertNotIn("y los alias", text)

    # --- Fase 8, T3: puntero synclayer-source.json (casos 9 a 14 del plan) ---

    SOURCE_POINTER = "synclayer-source.json"

    def f8t3_expected(self, source=None):
        """Los bytes del puntero segun 3.4: lo que da json.dumps de Python, sin escribir ninguna ruta literal."""
        source = self.src if source is None else source
        return (json.dumps({"schema": 1, "source": source}, indent=2, ensure_ascii=True) + "\n").encode("ascii")

    def f8t3_other_source(self, name):
        """Un segundo origen completo (install.ps1 y el mismo SAMPLE) en otra carpeta; deja self.src apuntando a el."""
        other = os.path.join(self.tmp, name)
        os.makedirs(other)
        shutil.copyfile(SCRIPT, os.path.join(other, "install.ps1"))
        self.src = other
        self.make_source()
        return other

    def test_f8t3_case9_real_install_writes_the_exact_pointer(self):
        self.make_source()
        out, err = self.install_ok()
        data = read(self.target, self.SOURCE_POINTER)
        self.assertEqual(data, self.f8t3_expected())
        self.assertTrue(data.endswith(b"\n"))
        self.assertNotIn(b"\r", data)
        data.decode("ascii")
        parsed = json.loads(data)
        self.assertEqual(list(parsed), ["schema", "source"])
        self.assertEqual(parsed["schema"], 1)
        # la carpeta de install.ps1, comparada con la del repositorio de la prueba (nunca con un nombre escrito a mano)
        self.assertEqual(os.path.normcase(os.path.realpath(parsed["source"])), os.path.normcase(os.path.realpath(self.src)))
        self.assertTrue(os.path.isfile(os.path.join(parsed["source"], "install.ps1")))
        self.assertIn("Origen: synclayer-source.json actualizado.", out.splitlines())
        # no es un archivo gestionado: ni sale en la tabla de estados ni en el estado
        self.assertNotIn(self.SOURCE_POINTER.encode("ascii"), read(self.target, self.STATE))
        self.assertEqual(self.leftover_temps(), [])
        self.assertEqual(len(self.f4_tree(self.target)), len(SAMPLE) + mr.STATE_FILES)

    def test_f8t3_case10_dryrun_neither_creates_nor_mentions_the_pointer(self):
        self.make_source()
        code, out, err = self.run_install("-DryRun")
        self.assertEqual(code, 0, out + err)
        self.assertFalse(os.path.exists(self.target))
        self.assertNotIn("synclayer-source", out + err)
        self.assertNotIn("Origen:", out + err)
        # sobre una instalacion sin puntero (de antes de la fase) tampoco: el arbol queda identico
        self.preinstall()
        os.remove(os.path.join(self.target, self.SOURCE_POINTER))
        before = snapshot(self.target)
        code, out, err = self.run_install("-DryRun")
        self.assertEqual(code, 0, out + err)
        self.assertEqual(snapshot(self.target), before)
        self.assertNotIn("synclayer-source", out + err)
        self.assertNotIn("Origen:", out + err)

    def test_f8t3_case11_same_origin_does_not_rewrite_and_another_origin_does(self):
        self.make_source()
        self.install_ok()
        before = snapshot(self.target)
        out, err = self.install_ok()
        self.assertEqual(snapshot(self.target), before)
        self.assertNotIn("Origen:", out + err)
        self.assertNotIn("synclayer-source", out + err)
        first = self.src
        other = self.f8t3_other_source("otro origen")
        self.assertNotEqual(first, other)
        out, err = self.install_ok()
        self.assertEqual(read(self.target, self.SOURCE_POINTER), self.f8t3_expected(other))
        self.assertIn("Origen: synclayer-source.json actualizado.", out.splitlines())
        # todo lo demas intacto: los doce archivos del ejemplo siguen IGUAL
        self.assertEqual(set(self.states(out).values()), {"IGUAL"})
        self.assertEqual(self.leftover_temps(), [])
        # y reinstalar de nuevo desde el segundo origen ya no escribe
        before = snapshot(self.target)
        out, err = self.install_ok()
        self.assertEqual(snapshot(self.target), before)
        self.assertNotIn("Origen:", out + err)

    def test_f8t3_case11_missing_pointer_is_written_when_everything_else_is_equal(self):
        self.make_source()
        self.install_ok()
        os.remove(os.path.join(self.target, self.SOURCE_POINTER))
        out, err = self.install_ok()
        self.assertEqual(read(self.target, self.SOURCE_POINTER), self.f8t3_expected())
        self.assertIn("Origen: synclayer-source.json actualizado.", out.splitlines())
        self.assertEqual(set(self.states(out).values()), {"IGUAL"})

    def test_f8t3_case11_corrupt_pointer_is_replaced(self):
        self.make_source()
        self.install_ok()
        write(self.target, self.SOURCE_POINTER, b"no es json")
        out, err = self.install_ok()
        self.assertEqual(read(self.target, self.SOURCE_POINTER), self.f8t3_expected())
        self.assertIn("Origen: synclayer-source.json actualizado.", out.splitlines())

    def test_f8t3_case12_folder_with_that_name_exit1_writes_nothing_in_both_modes(self):
        self.make_source()
        folder = os.path.join(self.target, self.SOURCE_POINTER)
        os.makedirs(folder)
        before = snapshot(self.target)
        for args in ((), ("-DryRun",)):
            with self.subTest(args=args):
                code, out, err = self.run_install(*args)
                self.assertEqual(code, 1, out + err)
                self.assertIn("synclayer-source.json", err)
                self.assertIn("carpeta", err)
                err.encode("ascii")
                self.assertEqual(snapshot(self.target), before)
                self.assertEqual(sorted(os.listdir(self.target)), [self.SOURCE_POINTER])

    def test_f8t3_case12_junction_with_that_name_exit1_writes_nothing_in_both_modes(self):
        self.make_source()
        os.makedirs(self.target)
        link = os.path.join(self.target, self.SOURCE_POINTER)
        outside = os.path.join(self.tmp, "fuera")
        self.make_link_dir(link, outside)
        self.addCleanup(lambda: os.path.isdir(link) and os.rmdir(link))
        for args in ((), ("-DryRun",)):
            with self.subTest(args=args):
                code, out, err = self.run_install(*args)
                self.assertEqual(code, 1, out + err)
                self.assertIn("punto de reanalisis", err)
                err.encode("ascii")
                self.assertEqual(sorted(os.listdir(self.target)), [self.SOURCE_POINTER])
                self.assertEqual(os.listdir(outside), [])

    def test_f8t3_case13_source_path_with_non_ascii_spaces_and_single_quotes(self):
        self.make_source()
        # i con acento, enie, u con acento, un ideograma, espacios y una comilla simple; las barras invertidas ya las trae la ruta de Windows
        name = "or" + chr(0xed) + "gen " + chr(0xf1) + "and" + chr(0xfa) + " o'brien " + chr(0x4e2d)
        other = self.f8t3_other_source(name)
        out, err = self.install_ok()
        data = read(self.target, self.SOURCE_POINTER)
        data.decode("ascii")
        self.assertEqual(data, self.f8t3_expected(other))
        self.assertEqual(json.loads(data)["source"], other)
        self.assertIn("\\" + "u00ed", data.decode("ascii"))
        self.assertIn("\\" + "u4e2d", data.decode("ascii"))
        if os.name == "nt":
            self.assertIn("\\\\", data.decode("ascii"))
        self.assertIn("o'brien", data.decode("ascii"))
        # reinstalar desde ese mismo origen no escribe
        before = snapshot(self.target)
        out, err = self.install_ok()
        self.assertEqual(snapshot(self.target), before)
        self.assertNotIn("Origen:", out + err)

    def test_f8t3_case14_failure_writing_the_pointer_is_exit4_and_state_was_written(self):
        self.make_source()
        self.patch_script("Write-Atomic $sourcePath $sourceBytes $sourceExists", "throw 'fallo inyectado'", before=True)
        code, out, err = self.run_install()
        self.assertEqual(code, 4, out + err)
        self.assertIn("error: no se pudo escribir synclayer-source.json: fallo inyectado", err)
        self.assertIn("atributos y permisos de synclayer-source.json", " ".join(err.split()))
        self.assertIn("no funcionaran", err)
        err.encode("ascii")
        # el estado y los archivos si quedaron; el puntero no
        self.assert_state(5)
        for rel, data in SAMPLE.items():
            self.assertEqual(read(self.target, rel), data)
        self.assertFalse(os.path.exists(os.path.join(self.target, self.SOURCE_POINTER)))
        self.assertNotIn("Origen:", out)
        self.assertEqual(self.leftover_temps(), [])

    def test_f8t3_the_pointer_never_goes_into_the_manifest_or_the_state(self):
        self.make_source()
        self.assertNotIn(b"synclayer-source", read(self.src, "install-manifest.json"))
        self.install_ok()
        self.assert_state(5)

    # --- Fase 8, T3 (revision): solo lectura, lectura exacta, origen no local, autocomprobacion, carrera y funcion aislada ---

    def f8t3_with_pointer(self, data):
        """Instala, deja el puntero con `data` y lo marca de solo lectura; el cleanup le quita la marca."""
        self.make_source()
        self.install_ok()
        path = os.path.join(self.target, self.SOURCE_POINTER)
        with open(path, "wb") as f:
            f.write(data)
        os.chmod(path, stat.S_IREAD)
        self.addCleanup(lambda: os.path.exists(path) and os.chmod(path, stat.S_IWRITE | stat.S_IREAD))
        return path

    def test_f8t3_a_read_only_pointer_with_other_content_is_exit1_and_writes_nothing_in_both_modes(self):
        self.f8t3_with_pointer(b"otro contenido\n")
        before = snapshot(self.target)
        for args in ((), ("-DryRun",)):
            with self.subTest(args=args):
                code, out, err = self.run_install(*args)
                self.assertEqual(code, 1, out + err)
                self.assertIn("synclayer-source.json", err)
                self.assertIn("solo lectura", err)
                err.encode("ascii")
                self.assertEqual(snapshot(self.target), before)
                self.assertNotIn("Origen:", out)

    def test_f8t3_a_read_only_pointer_that_is_already_correct_is_not_a_problem(self):
        path = self.f8t3_with_pointer(self.f8t3_expected())
        before = snapshot(self.target)
        for args in ((), ("-DryRun",)):
            with self.subTest(args=args):
                code, out, err = self.run_install(*args)
                self.assertEqual(code, 0, out + err)
                self.assertEqual(snapshot(self.target), before)
                self.assertNotIn("Origen:", out)
        self.assertTrue(os.path.exists(path))

    def test_f8t3_a_exit4_message_says_to_check_attributes_and_does_not_promise_that_repeating_fixes_it(self):
        self.make_source()
        self.patch_script("Write-Atomic $sourcePath $sourceBytes $sourceExists", "throw 'fallo inyectado'", before=True)
        code, out, err = self.run_install()
        self.assertEqual(code, 4, out + err)
        text = " ".join(err.split())
        self.assertIn("atributos y permisos de synclayer-source.json", text)
        self.assertIn("En esta corrida", text)
        self.assertNotIn("estaba IGUAL", text)
        self.assertNotIn("es segura", text)
        self.assertNotIn("hasta repetir la instalacion", text)

    def test_f8t3_b_a_long_pointer_over_4096_bytes_is_not_rewritten_on_every_run(self):
        self.make_source()
        # el script de la copia cree que vive en una carpeta de ~800 letras no ASCII: el puntero pesa mas de 4096 bytes
        self.patch_script("$sourceBytes = ConvertTo-SourceBytes $Source", "$Source = $Source + '\\' + (([string][char]233) * 800)",
                          before=True)
        # $Source es ficticio: la segunda comprobacion del origen (antes de escribir el puntero) se desactiva en la copia
        self.patch_script(self.F11T2_RECHECK_LINE, "$sourceRecheck = $null\nfunction Get-SourceDiskProblem([string]$Path) { return $null }")
        out, err = self.install_ok()
        data = read(self.target, self.SOURCE_POINTER)
        self.assertGreater(len(data), 4096)
        self.assertEqual(data, self.f8t3_expected(self.src + "\\" + chr(233) * 800))
        before = snapshot(self.target)
        out, err = self.install_ok()
        self.assertEqual(snapshot(self.target), before)
        self.assertNotIn("Origen:", out + err)

    def test_f8t3_b_same_length_with_other_content_and_other_length_are_rewritten(self):
        self.make_source()
        self.install_ok()
        path = os.path.join(self.target, self.SOURCE_POINTER)
        good = self.f8t3_expected()
        for label, data in (("misma longitud", b"x" * len(good)), ("mas corto", good[:-1]), ("mas largo", good + b" "),
                            ("enorme", b"y" * 200000), ("vacio", b"")):
            with self.subTest(label=label):
                with open(path, "wb") as f:
                    f.write(data)
                out, err = self.install_ok()
                self.assertEqual(read(self.target, self.SOURCE_POINTER), good)
                self.assertIn("Origen: synclayer-source.json actualizado.", out.splitlines())

    def test_f8t3_c_origin_that_is_unc_device_or_has_control_characters_is_exit1_in_both_modes(self):
        self.make_source()
        bs = chr(92)
        cases = (("unc", "'" + bs + bs + "srv" + bs + "share'"),
                 ("dispositivo", "'" + bs + bs + "?" + bs + "C:" + bs + "x'"),
                 ("control", "$Source + [string][char]7"),
                 ("del", "$Source + [string][char]127"),
                 ("salto", "$Source + [string][char]10"),
                 ("barras mixtas", "'" + bs + "/srv'"),
                 ("dos barras", "'//srv/share'"),
                 ("unc de dispositivo", "'" + bs + bs + "?" + bs + "UNC" + bs + "srv" + bs + "share'"),
                 ("c1", "$Source + [string][char]0x85"),
                 ("bidi", "$Source + [string][char]0x202E"),
                 ("componente con punto final", "$Source + '" + bs + "x.'"),
                 ("componente con espacio final", "$Source + '" + bs + "x '"))
        for label, expr in cases:
            with self.subTest(label=label):
                self.patch_script("$Source = $PSScriptRoot", "$Source = " + expr)
                for args in ((), ("-DryRun",)):
                    code, out, err = self.run_install(*args)
                    self.assertEqual(code, 1, out + err)
                    self.assertIn("no es una ruta local valida", err)
                    self.assertNotIn("srv", err)
                    self.assertNotIn(self.src, err)
                    self.assertFalse(os.path.exists(self.target))
                shutil.copyfile(SCRIPT, os.path.join(self.src, "install.ps1"))

    def test_f8t3_d_a_broken_self_check_is_exit1_and_writes_nothing(self):
        self.make_source()
        # tras armar el valor escapado se le agrega una letra: la decodificacion ya no devuelve la ruta
        self.patch_script("$escaped = $esc.ToString()", "$escaped = $escaped + 'x'")
        for args in ((), ("-DryRun",)):
            with self.subTest(args=args):
                code, out, err = self.run_install(*args)
                self.assertEqual(code, 1, out + err)
                self.assertIn("autocomprobacion", err)
                self.assertFalse(os.path.exists(self.target))

    @unittest.skipUnless(os.name == "nt", "New-Item -ItemType Junction solo en Windows")
    def test_f8t3_d_link_appearing_after_writing_the_pointer_is_exit4_and_nothing_goes_outside(self):
        self.make_source()
        os.makedirs(self.outside)
        link = os.path.join(self.target, self.SOURCE_POINTER).replace("'", "''")
        self.patch_script("Write-Atomic $sourcePath $sourceBytes $sourceExists",
                          "Remove-Item -LiteralPath '%s' -Force; New-Item -ItemType Junction -Path '%s' -Value '%s' | Out-Null"
                          % (link, link, self.outside.replace("'", "''")))
        real = os.path.join(self.target, self.SOURCE_POINTER)
        self.addCleanup(lambda: os.path.isdir(real) and os.rmdir(real))
        code, out, err = self.run_install()
        self.assertEqual(code, 4, out + err)
        self.assertIn("Aparecio mientras se escribia", err)
        self.assertIn("no se pudo escribir synclayer-source.json", err)
        self.assertIn("El puntero pudo haberse escrito", " ".join(err.split()))
        self.assertEqual(os.listdir(self.outside), [])

    def f8t3_function_text(self):
        with open(SCRIPT, "rb") as f:
            text = f.read().decode("ascii").replace("\r\n", "\n")
        start = text.index("function ConvertTo-SourceBytes(")
        return text[start:text.index("\n}\n", start) + 3]

    def test_f8t3_d_the_pure_function_matches_json_dumps_for_awkward_paths(self):
        bs = chr(92)
        cases = ["C:" + bs + "Users" + bs + "a b" + bs + "o'k", 'a"b', "back" + bs + bs + "slash", "".join(chr(i) for i in range(0, 32)),
                 chr(127), chr(0x1F600), chr(0xD800), "x" + chr(0x2028) + "y" + chr(0x2029), bs + bs + "srv" + bs + "share",
                 "caf" + chr(0xE9) + " " + chr(0x4E2D), "/home/a b/c", "C:" + bs, chr(0xDC00) + chr(0xD800), "a" * 5000]
        lines = []
        for s in cases:
            raw = s.encode("utf-16-le", "surrogatepass")
            lines.append(",".join("%04x" % (raw[i] | raw[i + 1] << 8) for i in range(0, len(raw), 2)))
        lines.append("-")  # la ruta vacia
        cases.append(None)
        harness = ("$ErrorActionPreference = 'Stop'\n" + self.f8t3_function_text() +
                   "foreach ($line in [System.IO.File]::ReadAllLines($args[0])) {\n"
                   "    try {\n"
                   "        $s = ''\n"
                   "        if ($line -ne '-') {\n"
                   "            $sb = New-Object System.Text.StringBuilder\n"
                   "            foreach ($h in $line.Split(',')) { [void]$sb.Append([char][System.Convert]::ToInt32($h, 16)) }\n"
                   "            $s = $sb.ToString()\n"
                   "        }\n"
                   "        $b = ConvertTo-SourceBytes $s\n"
                   "        [System.Console]::Out.WriteLine([System.Convert]::ToBase64String($b))\n"
                   "    }\n"
                   "    catch { [System.Console]::Out.WriteLine('THROW') }\n"
                   "}\n")
        script = os.path.join(self.tmp, "fn.ps1")
        data = os.path.join(self.tmp, "casos.txt")
        with open(script, "wb") as f:
            f.write(harness.encode("ascii"))
        with open(data, "wb") as f:
            f.write("\n".join(lines).encode("ascii") + b"\n")
        cmd = [self.exe, "-NoProfile", "-NonInteractive"]
        if os.name == "nt":
            cmd += ["-ExecutionPolicy", "Bypass"]
        proc = subprocess.run(cmd + ["-File", script, data], cwd=self.tmp, timeout=TIMEOUT, stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual(proc.returncode, 0, proc.stderr.decode("utf-8", "replace"))
        got = proc.stdout.decode("ascii").split()
        self.assertEqual(len(got), len(cases), got)
        for s, line in zip(cases, got):
            with self.subTest(case=None if s is None else ascii(s)[:40]):
                if s is None:
                    self.assertEqual(line, "THROW")
                    continue
                want = (json.dumps({"schema": 1, "source": s}, indent=2, ensure_ascii=True) + "\n").encode("ascii")
                import base64
                self.assertEqual(base64.b64decode(line), want)

    # --- Fase 8, T3 (segunda revision): puntero bloqueado, mensaje del exit 4, comilla, respaldo y origen valido ---

    @unittest.skipUnless(os.name == "nt", "el bloqueo con FileShare 0 es de Windows")
    def test_f8t3_blocked_pointer_with_other_content_is_exit1_and_writes_nothing_in_both_modes(self):
        self.make_source()
        self.install_ok()
        path = write(self.target, self.SOURCE_POINTER, b"otro contenido\n")

        def stats():
            # os.stat si funciona con el archivo bloqueado; snapshot() lo abriria y fallaria
            found = {}
            for dirpath, dirs, names in os.walk(self.target):
                for name in dirs + names:
                    full = os.path.join(dirpath, name)
                    st = os.stat(full)
                    found[os.path.relpath(full, self.target)] = (st.st_size, st.st_mtime_ns)
            return found

        before = stats()
        self.lock_file(path, self.GENERIC_READ | self.GENERIC_WRITE, 0)
        for args in ((), ("-DryRun",)):
            with self.subTest(args=args):
                code, out, err = self.run_install(*args)
                self.assertEqual(code, 1, out + err)
                self.assertIn("bloqueado", err)
                self.assertIn("synclayer-source.json", err)
                self.assertIn("No se escribio nada", err)
                self.assertNotIn("Origen:", out)
                self.assertEqual(stats(), before)
                self.assertEqual(self.leftover_temps(), [])

    def test_f8t3_exit4_message_with_everything_equal_says_nothing_was_written_and_state_was_up_to_date(self):
        self.make_source()
        self.install_ok()
        os.remove(os.path.join(self.target, self.SOURCE_POINTER))
        self.patch_script("Write-Atomic $sourcePath $sourceBytes $sourceExists", "throw 'fallo inyectado'", before=True)
        code, out, err = self.run_install()
        self.assertEqual(code, 4, out + err)
        text = " ".join(err.split())
        self.assertIn("no se escribio ningun archivo del destino", text)
        self.assertIn("ya estaba al dia", text)
        self.assertIn("El puntero no se escribio.", text)
        self.assertNotIn("estaba IGUAL", text)

    def test_f8t3_exit4_message_after_a_fresh_install_counts_the_files_and_the_state(self):
        self.make_source()
        self.patch_script("Write-Atomic $sourcePath $sourceBytes $sourceExists", "throw 'fallo inyectado'", before=True)
        code, out, err = self.run_install()
        self.assertEqual(code, 4, out + err)
        text = " ".join(err.split())
        self.assertIn("se escribieron %d archivo(s) del destino" % len(SAMPLE), text)
        self.assertIn("synclayer-manifest.json se actualizo", text)
        self.assertIn("El puntero no se escribio.", text)

    def test_f8t3_exit4_message_when_the_written_pointer_does_not_match_says_it_may_have_been_written(self):
        self.make_source()
        path = os.path.join(self.target, self.SOURCE_POINTER).replace("'", "''")
        self.patch_script("Write-Atomic $sourcePath $sourceBytes $sourceExists", "[System.IO.File]::WriteAllText('%s', 'x')" % path)
        code, out, err = self.run_install()
        self.assertEqual(code, 4, out + err)
        text = " ".join(err.split())
        self.assertIn("el puntero escrito no coincide", text)
        self.assertIn("El puntero pudo haberse escrito", text)
        self.assertNotIn("El puntero no se escribio.", text)

    def test_f8t3_self_check_rejects_a_quote_that_the_encoder_did_not_escape(self):
        self.make_source()
        bs = chr(92)
        # la ruta del puntero lleva una comilla y el codificador (mutado) no la escapa: sin la comprobacion nueva pasaba en silencio
        self.patch_script("$sourceBytes = ConvertTo-SourceBytes $Source", "$Source = $Source + '" + bs + "a" + chr(34) + "b'", before=True)
        self.patch_script("if ($code -eq 34)", "if ($code -eq 34) { [void]$esc.Append([char]34); continue }", before=True)
        for args in ((), ("-DryRun",)):
            with self.subTest(args=args):
                code, out, err = self.run_install(*args)
                self.assertEqual(code, 1, out + err)
                self.assertIn("autocomprobacion", err)
                self.assertIn("comilla sin escapar", err)
                self.assertFalse(os.path.exists(self.target))

    def test_f8t3_pointer_never_goes_into_the_backup_when_an_updated_file_is_backed_up(self):
        self.make_source()
        self.install_ok()
        write(self.target, self.SOURCE_POINTER, b"puntero viejo\n")
        self.update_source("agents/beta.md", b"beta 2\n")
        backup = os.path.join(self.tmp, "respaldo")
        out, err = self.install_ok("-BackupDir", backup)
        self.assertEqual(self.states(out)["agents/beta.md"], "ACTUALIZAR")
        self.assertTrue(os.path.exists(os.path.join(backup, "agents", "beta.md")))
        self.assertFalse(os.path.exists(os.path.join(backup, self.SOURCE_POINTER)))
        self.assertNotIn("synclayer-source", "\n".join(self.f4_tree(backup)))
        self.assertEqual(read(self.target, self.SOURCE_POINTER), self.f8t3_expected())
        self.assertIn("Origen: synclayer-source.json actualizado.", out.splitlines())

    def test_f8t3_pointer_never_goes_into_the_backup_with_force(self):
        self.make_source()
        self.install_ok()
        write(self.target, self.SOURCE_POINTER, b"puntero viejo\n")
        write(self.target, "agents/alfa.md", b"editado a mano\n")
        backup = os.path.join(self.tmp, "respaldo")
        out, err = self.install_ok("-Force", "-BackupDir", backup)
        self.assertEqual(read(backup, "agents/alfa.md"), b"editado a mano\n")
        self.assertFalse(os.path.exists(os.path.join(backup, self.SOURCE_POINTER)))
        self.assertEqual(read(self.target, self.SOURCE_POINTER), self.f8t3_expected())

    def test_f8t3_the_source_validity_function_matches_the_single_definition(self):
        bs = chr(92)
        good = ["C:" + bs + "Users" + bs + "a b" + bs + "o'k", "D:" + bs + "x", "C:" + bs, "z:" + bs + "a" + bs + "b" + bs]
        bad = ["", "-", "//srv/share", bs + bs + "srv" + bs + "share", bs + bs + "?" + bs + "UNC" + bs + "srv" + bs + "share",
               bs + "/srv", bs + bs + "?" + bs + "C:" + bs + "x", "C:", "C:/x", "x" + bs + "y",
               "C:" + bs + "x" + chr(0x85), "C:" + bs + "x" + chr(0x80), "C:" + bs + "x" + chr(0x9F), "C:" + bs + "x" + chr(0x202E),
               "C:" + bs + "x" + chr(0x200B), "C:" + bs + "x" + chr(0xAD), "C:" + bs + "x" + chr(0x2066),
               "C:" + bs + "x." + bs + "y", "C:" + bs + "x " + bs + "y", "C:" + bs + "x.", "C:" + bs + "x ",
               "C:" + bs + "a" + chr(1), "C:" + bs + "a" + chr(0), "C:" + bs + "a" + chr(127), "C:" + bs + "a" + chr(10)]
        lines = []
        for s in good + bad:
            if s in ("", "-"):
                lines.append("-")
                continue
            raw = s.encode("utf-16-le", "surrogatepass")
            lines.append(",".join("%04x" % (raw[i] | raw[i + 1] << 8) for i in range(0, len(raw), 2)))
        with open(SCRIPT, "rb") as f:
            text = f.read().decode("ascii").replace("\r\n", "\n")
        start = text.index("function Get-SourceProblem(")
        fn = text[start:text.index("\n}\n", start) + 3]
        harness = ("$ErrorActionPreference = 'Stop'\n" + fn +
                   "foreach ($line in [System.IO.File]::ReadAllLines($args[0])) {\n"
                   "    $s = ''\n"
                   "    if ($line -ne '-') {\n"
                   "        $sb = New-Object System.Text.StringBuilder\n"
                   "        foreach ($h in $line.Split(',')) { [void]$sb.Append([char][System.Convert]::ToInt32($h, 16)) }\n"
                   "        $s = $sb.ToString()\n"
                   "    }\n"
                   "    $p = Get-SourceProblem $s\n"
                   "    if ($null -eq $p) { [System.Console]::Out.WriteLine('OK') }\n"
                   "    elseif ($p.Contains($s) -and $s.Length -gt 2) { [System.Console]::Out.WriteLine('LEAK') }\n"
                   "    else { [System.Console]::Out.WriteLine('PROBLEM') }\n"
                   "}\n")
        script = os.path.join(self.tmp, "src.ps1")
        data = os.path.join(self.tmp, "origenes.txt")
        with open(script, "wb") as f:
            f.write(harness.encode("ascii"))
        with open(data, "wb") as f:
            f.write("\n".join(lines).encode("ascii") + b"\n")
        cmd = [self.exe, "-NoProfile", "-NonInteractive"]
        if os.name == "nt":
            cmd += ["-ExecutionPolicy", "Bypass"]
        proc = subprocess.run(cmd + ["-File", script, data], cwd=self.tmp, timeout=TIMEOUT, stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual(proc.returncode, 0, proc.stderr.decode("utf-8", "replace"))
        got = proc.stdout.decode("ascii").split()
        self.assertEqual(got, ["OK"] * len(good) + ["PROBLEM"] * len(bad))

    # --- Fase 11, T1: Get-SourceProblem rechaza todo texto que rechaza _text_reason del lanzador (R1 a R4, parte de R7) ---

    F11_PREFIX = "C:" + chr(92) + "x"
    F11_STRICT_CF = [0x890, 0x891, 0x8E2, 0x110CD] + list(range(0x13430, 0x13440))

    def f11t1_function_text(self):
        with open(SCRIPT, "rb") as f:
            text = f.read().decode("ascii").replace("\r\n", "\n")
        start = text.index("function Get-SourceProblem(")
        return text[start:text.index("\n}\n", start) + 3]

    def f11t1_verdicts(self, texts, fn=None):
        """Veredicto de Get-SourceProblem (o de la version `fn`) por texto: 'OK', 'PROBLEM' o 'LEAK' (el mensaje trae la ruta)."""
        lines = []
        for s in texts:
            raw = s.encode("utf-16-le", "surrogatepass")
            lines.append(",".join("%04x" % (raw[i] | raw[i + 1] << 8) for i in range(0, len(raw), 2)))
        # Set-StrictMode: una variable no definida (p. ej. de nivel de script del archivo) falla en lugar de pasar en silencio
        harness = ("$ErrorActionPreference = 'Stop'\nSet-StrictMode -Version Latest\n" + (fn or self.f11t1_function_text()) +
                   "foreach ($line in [System.IO.File]::ReadAllLines($args[0])) {\n"
                   "    $sb = New-Object System.Text.StringBuilder\n"
                   "    foreach ($h in $line.Split(',')) { [void]$sb.Append([char][System.Convert]::ToInt32($h, 16)) }\n"
                   "    $s = $sb.ToString()\n"
                   "    $p = Get-SourceProblem $s\n"
                   "    if ($null -eq $p) { [System.Console]::Out.WriteLine('OK') }\n"
                   "    elseif ($p.Contains($s) -and $s.Length -gt 3) { [System.Console]::Out.WriteLine('LEAK') }\n"
                   "    else { [System.Console]::Out.WriteLine('PROBLEM') }\n"
                   "}\n")
        script = os.path.join(self.tmp, "src11.ps1")
        data = os.path.join(self.tmp, "origenes11.txt")
        with open(script, "wb") as f:
            f.write(harness.encode("ascii"))
        with open(data, "wb") as f:
            f.write("\n".join(lines).encode("ascii") + b"\n")
        cmd = [self.exe, "-NoProfile", "-NonInteractive"]
        if os.name == "nt":
            cmd += ["-ExecutionPolicy", "Bypass"]
        proc = subprocess.run(cmd + ["-File", script, data], cwd=self.tmp, timeout=TIMEOUT, stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual(proc.returncode, 0, proc.stderr.decode("utf-8", "replace"))
        got = proc.stdout.decode("ascii").split()
        self.assertEqual(len(got), len(texts))
        return got

    def f11t1_strict_texts(self):
        p = self.F11_PREFIX
        chars = [0x2028, 0x2029, 0xE000, 0xF0000, 0x10FFFD, 0x0378, 0x0380, 0xFDD0, 0xFFFE, 0x10FFFF, 0xFE00, 0xFE0F,
                 0xE0100, 0xE01EF, 0x034F, 0x180B, 0x180C, 0x180D, 0x180F] + self.F11_STRICT_CF
        texts = [p + chr(c) for c in chars]
        texts += [p + chr(0xD800), p + chr(0xDC00), p + chr(0xD800) + "x", "C:" + chr(92) + chr(0xDFFF) + "x",
                  p + chr(0xDC00) + chr(0xD800), p + chr(0x1F600) + chr(0xD800), p + chr(0xD800) + chr(0x1F600)]
        texts += [p + c for c in '<>"|?*'] + [p + ":s", "C:" + chr(92) + "a" + chr(92) + "b:c"]
        return texts

    @unittest.skipUnless(os.name == "nt", "Get-SourceProblem es de rutas de Windows")
    def test_f11t1_r1_every_strict_text_class_is_rejected_with_a_fixed_message(self):
        texts = self.f11t1_strict_texts()
        got = self.f11t1_verdicts(texts)
        for s, verdict in zip(texts, got):
            with self.subTest(text=ascii(s)):
                self.assertEqual(verdict, "PROBLEM")

    @unittest.skipUnless(os.name == "nt", "Get-SourceProblem es de rutas de Windows")
    def test_f11t1_r1_through_the_script_it_is_exit1_in_both_modes_and_writes_nothing(self):
        self.make_source()
        cases = (("u2028", "$Source + [string][char]0x2028"),
                 ("uso privado", "$Source + [string][char]0xE000"),
                 ("uso privado fuera del BMP", "$Source + '' + [char]::ConvertFromUtf32(0xF0000)"),
                 ("no asignado", "$Source + [string][char]0x0378"),
                 ("sustituto suelto", "$Source + [string][char]0xD800"),
                 ("selector de variante", "$Source + [string][char]0xFE0F"),
                 ("u034f", "$Source + [string][char]0x034F"),
                 ("cf de la lista cerrada", "$Source + [string][char]0x890"),
                 ("cf fuera del BMP", "$Source + [char]::ConvertFromUtf32(0x110CD)"),
                 ("cf 1343f", "$Source + [char]::ConvertFromUtf32(0x1343F)"),
                 ("asterisco", "$Source + '*'"),
                 ("dos puntos", "$Source + ':s'"))
        for label, expr in cases:
            with self.subTest(label=label):
                try:
                    self.patch_script("$Source = $PSScriptRoot", "$Source = " + expr)
                    for args in ((), ("-DryRun",)):
                        code, out, err = self.run_install(*args)
                        self.assertEqual(code, 1, out + err)
                        self.assertIn("no es una ruta local valida", err)
                        self.assertIn("ruta real del clon", err)
                        self.assertNotIn(self.src, err)
                        self.assertFalse(os.path.exists(self.target))
                finally:
                    shutil.copyfile(SCRIPT, os.path.join(self.src, "install.ps1"))

    @unittest.skipUnless(os.name == "nt", "Get-SourceProblem es de rutas de Windows")
    def test_f11t1_r2_valid_paths_including_non_bmp_characters_are_still_accepted(self):
        bs = chr(92)
        good = ["C:" + bs + "Users" + bs + "a b" + bs + "o'k", "D:" + bs + "x", "C:" + bs, "z:" + bs + "a" + bs + "b" + bs,
                "C:" + bs + "caf" + chr(0xE9) + bs + chr(0x4E2D), "C:" + bs + "x" + chr(0x1F600),
                "C:" + bs + chr(0x1F600) + chr(0x1F600) + bs + "y", "C:" + bs + "a" + chr(0x1F600) + "b" + chr(0x1F600)]
        got = self.f11t1_verdicts(good)
        self.assertEqual(got, ["OK"] * len(good))

    @unittest.skipUnless(os.name == "nt", "Get-SourceProblem es de rutas de Windows")
    def test_f11t1_r2_a_valid_pair_does_not_hide_a_lone_surrogate_next_to_it(self):
        p = "C:" + chr(92)
        texts = [p + chr(0x1F600) + chr(0xD800), p + chr(0xDC00) + chr(0x1F600), p + chr(0xD83D) + chr(0xD83D) + chr(0xDE00),
                 p + chr(0x1F600) + chr(0xDE00)]
        self.assertEqual(self.f11t1_verdicts(texts), ["PROBLEM"] * len(texts))

    @unittest.skipUnless(os.name == "nt", "Get-SourceProblem es de rutas de Windows")
    def test_f11t1_r4_python_unassigned_code_points_are_rejected(self):
        import unicodedata
        runs = []
        start = None
        for c in range(0x110000):
            is_cn = unicodedata.category(chr(c)) == "Cn" and not 0xD800 <= c <= 0xDFFF
            if is_cn and start is None:
                start = c
            elif not is_cn and start is not None:
                runs.append((start, c - 1))
                start = None
        if start is not None:
            runs.append((start, 0x10FFFF))
        self.assertGreater(len(runs), 100)
        points = sorted({c for a, b in runs for c in (a, b, (a + b) // 2)})
        texts = ["C:" + chr(92) + "x" + chr(c) for c in points]
        got = self.f11t1_verdicts(texts)
        bad = [hex(c) for c, v in zip(points, got) if v != "PROBLEM"]
        self.assertEqual(bad, [])

    @unittest.skipUnless(os.name == "nt", "Get-SourceProblem es de rutas de Windows")
    def test_f11t1_each_text_rule_is_needed_mutation_control(self):
        fn = self.f11t1_function_text()
        texts = self.f11t1_strict_texts()
        # La lista explicita $strictCf es redundante con .NET (OtherNotAssigned / Format) a proposito: por eso se
        # prueba junto con 'cf' y 'no asignado' en el subtest de categorias solapadas.
        rules = {"cf": "$cat -eq [System.Globalization.UnicodeCategory]::Format",
                 "lista cf": "$strictCf -contains $cp",
                 "sustituto": "$cat -eq [System.Globalization.UnicodeCategory]::Surrogate",
                 "uso privado": "$cat -eq [System.Globalization.UnicodeCategory]::PrivateUse",
                 "no asignado": "$cat -eq [System.Globalization.UnicodeCategory]::OtherNotAssigned",
                 "separadores": "$cat -eq [System.Globalization.UnicodeCategory]::LineSeparator",
                 "u034f": "$cp -eq 0x34F",
                 "selectores": "($cp -ge 0xFE00 -and $cp -le 0xFE0F)",
                 "caracteres de nombre": "$badChars -contains $cp",
                 "dos puntos": "$cp -eq 58"}
        for label, cond in rules.items():
            if label in ("cf", "lista cf", "no asignado"):
                continue  # estas tres se solapan entre si: se prueban juntas abajo
            with self.subTest(rule=label):
                self.assertEqual(fn.count(cond), 1, cond)
                got = self.f11t1_verdicts(texts, fn.replace(cond, "$false"))
                self.assertIn("OK", got, "quitar la regla '%s' no cambia ningun veredicto" % label)
        with self.subTest(rule="categorias solapadas"):
            mutant = fn
            for label in ("cf", "lista cf", "no asignado"):
                self.assertEqual(fn.count(rules[label]), 1)
                mutant = mutant.replace(rules[label], "$false")
            self.assertIn("OK", self.f11t1_verdicts(self.f11t1_strict_texts(), mutant))

    def test_f11t1_r7_the_function_keeps_its_place_and_is_self_contained(self):
        with open(SCRIPT, "rb") as f:
            raw = f.read()
        self.assertTrue(raw.isascii())
        self.assertFalse(raw.startswith(b"\xef\xbb\xbf"))
        text = raw.decode("ascii").replace("\r\n", "\n")
        fn = self.f11t1_function_text()
        # la funcion ya vivia despues de "# Canales de salida" (junto a ConvertTo-SourceBytes): no se mueve
        self.assertLess(text.index("function Get-SourceProblem("), text.index("function ConvertTo-SourceBytes("))
        self.assertEqual(len(re.findall(r"^[ ]*# Origen:", text, re.M)), 1)
        self.assertNotIn("$script:", fn)
        others = set(re.findall(r"^function ([A-Za-z]+-[A-Za-z]+)", text, re.M)) - {"Get-SourceProblem"}
        for name in others:
            self.assertNotIn(name, fn)

    # --- Fase 11, T2: Get-SourceDiskProblem: unidad fija, sin reanalisis y nombres cortos 8.3 (R5 a R7) ---

    F11T2_DRIVE_LINE = "$driveType = "

    @staticmethod
    def f11t2_has_reparse(path):
        """True si algun componente de `path` (de la raiz hacia abajo) es un punto de reanalisis."""
        drive, rest = os.path.splitdrive(path)
        current = drive + os.sep
        for part in [p for p in rest.split(os.sep) if p]:
            current = os.path.join(current, part)
            if os.lstat(current).st_file_attributes & 0x400:
                return True
        return False

    def f11t2_skip_if_tmp_is_reparse(self):
        if os.name != "nt":
            self.skipTest("Get-SourceDiskProblem es de rutas de Windows")
        if self.f11t2_has_reparse(self.tmp):
            self.skipTest("la carpeta temporal del equipo esta bajo un punto de reanalisis: el instalador rechaza el origen")

    def f11t2_junction(self, link, target):
        proc = subprocess.run(["cmd", "/c", "mklink", "/J", link, target], stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=TIMEOUT)
        if proc.returncode != 0 or not os.path.isdir(link):
            self.skipTest("no se pudo crear la junction (mklink /J)")

    # Frase que SOLO esta en el mensaje de Get-SourceDiskProblem (no en el de Get-SourceProblem): asi una prueba de disco
    # falla si el rechazo lo dio la funcion de texto en lugar de la de disco.
    F11T2_DISK_ONLY = "ninguna carpeta de su ruta puede ser un enlace"

    def f11t2_assert_refused(self, args=((), ("-DryRun",))):
        for a in args:
            code, out, err = self.run_install(*a)
            self.assertEqual(code, 1, out + err)
            self.assertIn(self.F11T2_DISK_ONLY, err)
            self.assertIn("ruta real del clon", err)
            self.assertNotIn(self.src, err)
            self.assertNotIn(self.tmp, err + out)
            self.assertFalse(os.path.exists(self.target))

    def test_f11t2_r5_a_junction_to_the_clone_is_refused_in_both_modes_and_the_real_path_installs(self):
        self.f11t2_skip_if_tmp_is_reparse()
        self.make_source()
        real = self.src
        link = os.path.join(self.tmp, "enlace")
        self.f11t2_junction(link, real)
        try:
            self.src = link
            self.f11t2_assert_refused()
        finally:
            self.src = real
        self.install_ok()
        self.assertTrue(os.path.exists(os.path.join(self.target, "synclayer-source.json")))

    def test_f11t2_r5_a_junction_in_the_middle_of_the_path_is_refused(self):
        self.f11t2_skip_if_tmp_is_reparse()
        self.make_source()
        real = self.src
        link = os.path.join(self.tmp, "enlace")
        self.f11t2_junction(link, self.tmp)
        try:
            self.src = os.path.join(link, "origen")
            self.f11t2_assert_refused()
        finally:
            self.src = real

    def test_f11t2_r6_a_drive_that_is_not_fixed_or_whose_query_fails_is_refused(self):
        self.f11t2_skip_if_tmp_is_reparse()
        self.make_source()
        for label in ("Removable", "CDRom", "Ram", "Unknown", "NoRootDirectory", "Network"):
            with self.subTest(drive=label):
                try:
                    self.patch_script(self.F11T2_DRIVE_LINE, "$driveType = [System.IO.DriveType]::" + label)
                    self.f11t2_assert_refused()
                finally:
                    shutil.copyfile(SCRIPT, os.path.join(self.src, "install.ps1"))
        with self.subTest(drive="la consulta lanza"):
            try:
                self.patch_script(self.F11T2_DRIVE_LINE, "throw 'sin respuesta'")
                self.f11t2_assert_refused()
            finally:
                shutil.copyfile(SCRIPT, os.path.join(self.src, "install.ps1"))
        with self.subTest(drive="la consulta devuelve nada"):
            try:
                self.patch_script(self.F11T2_DRIVE_LINE, "$driveType = $null")
                self.f11t2_assert_refused()
            finally:
                shutil.copyfile(SCRIPT, os.path.join(self.src, "install.ps1"))

    def test_f11t2_r6_a_fixed_drive_goes_on(self):
        # Control positivo: el parche fija Fixed, que es el valor real del disco de las pruebas; sirve para comprobar que
        # el parche por si solo no rompe el script. Que Fixed es lo que deja pasar lo prueba el caso siguiente (con
        # los demas tipos de unidad el mismo parche da exit 1).
        self.f11t2_skip_if_tmp_is_reparse()
        self.make_source()
        self.patch_script(self.F11T2_DRIVE_LINE, "$driveType = [System.IO.DriveType]::Fixed")
        code, out, err = self.run_install("-DryRun")
        self.assertEqual(code, 0, out + err)
        self.assertFalse(os.path.exists(self.target))
        self.install_ok()

    def test_f11t2_r6_the_drive_type_decides_the_verdict(self):
        self.f11t2_skip_if_tmp_is_reparse()
        self.make_source()
        # el mismo parche con un tipo no fijo rechaza; el real (Fixed) deja pasar: el veredicto sale de $driveType
        self.assertEqual(self.f11t2_disk_verdict(self.src), "OK")
        self.assertEqual(self.f11t2_disk_verdict(
            self.src, ("$driveType = (New-Object System.IO.DriveInfo $Path.Substring(0, 3)).DriveType",
                       "$driveType = [System.IO.DriveType]::Removable")), "PROBLEM")

    def f11t2_short_clone(self, long_name):
        """Copia el origen a una carpeta `long_name` y devuelve su ruta 8.3, o salta si el volumen no la da."""
        import ctypes
        long_dir = os.path.join(self.tmp, long_name)
        shutil.copytree(self.src, long_dir)
        buf = ctypes.create_unicode_buffer(1024)
        n = ctypes.windll.kernel32.GetShortPathNameW(long_dir, buf, 1024)
        short = buf.value if 0 < n < 1024 else ""
        if not short or short.lower() == long_dir.lower() or "~" not in os.path.basename(short):
            self.skipTest("el volumen no genera nombres cortos 8.3")
        return short

    def test_f11t1_regression_short_name_whose_long_name_has_a_forbidden_character_is_refused(self):
        # Regresion de T1, no prueba de Get-SourceDiskProblem: Windows PowerShell 5.1 ya expande el nombre 8.3 en
        # $PSScriptRoot al lanzar con -File, asi que quien rechaza aqui es Get-SourceProblem (texto) y el mensaje NO es
        # el de disco. La funcion de disco con un 8.3 se prueba aparte, sin pasar por $PSScriptRoot.
        self.f11t2_skip_if_tmp_is_reparse()
        self.make_source()
        real = self.src
        self.src = self.f11t2_short_clone("clon_largo_" + chr(0xE000) + "_x")
        try:
            for a in ((), ("-DryRun",)):
                code, out, err = self.run_install(*a)
                self.assertEqual(code, 1, out + err)
                self.assertNotIn(self.F11T2_DISK_ONLY, err)
                self.assertNotIn(self.src, err)
                self.assertFalse(os.path.exists(self.target))
        finally:
            self.src = real

    def f11t2_disk_verdict(self, path, mutate=None):
        """Llama a Get-SourceDiskProblem (con Get-SourceProblem) sobre `path` tal cual, sin pasar por $PSScriptRoot
        (Windows PowerShell 5.1 ya expande los nombres cortos en -File: aqui se prueba la funcion)."""
        with open(SCRIPT, "rb") as f:
            text = f.read().decode("ascii").replace("\r\n", "\n")
        parts = []
        for name in ("Get-SourceDiskProblem", "Get-SourceProblem"):
            start = text.index("function %s(" % name)
            parts.append(text[start:text.index("\n}\n", start) + 3])
        code = "\n".join(parts)
        if mutate:
            self.assertIn(mutate[0], code)
            code = code.replace(*mutate)
        harness = ("$ErrorActionPreference = 'Stop'\nSet-StrictMode -Version Latest\n" + code +
                   "$p = Get-SourceDiskProblem $args[0]\n"
                   "if ($null -eq $p) { [System.Console]::Out.WriteLine('OK') } else { [System.Console]::Out.WriteLine('PROBLEM') }\n")
        script = os.path.join(self.tmp, "disk11.ps1")
        with open(script, "wb") as f:
            f.write(harness.encode("ascii"))
        cmd = [self.exe, "-NoProfile", "-NonInteractive"]
        if os.name == "nt":
            cmd += ["-ExecutionPolicy", "Bypass"]
        proc = subprocess.run(cmd + ["-File", script, path], cwd=self.tmp, timeout=TIMEOUT, stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual(proc.returncode, 0, proc.stderr.decode("utf-8", "replace"))
        return proc.stdout.decode("ascii").strip()

    def test_f11t2_the_function_resolves_a_short_name_and_judges_its_long_name(self):
        self.f11t2_skip_if_tmp_is_reparse()
        bad = self.f11t2_short_clone("clon_largo_" + chr(0xE000) + "_x")
        good = self.f11t2_short_clone("clon_largo_valido")
        self.assertEqual(self.f11t2_disk_verdict(good), "OK")
        self.assertEqual(self.f11t2_disk_verdict(bad), "PROBLEM")
        # control de mutacion: sin volver a pasar el nombre largo por Get-SourceProblem, el nombre corto se cuela
        self.assertEqual(self.f11t2_disk_verdict(bad, ("return (Get-SourceProblem $current)", "return $null")), "OK")
        # una carpeta que no existe se rechaza
        self.assertEqual(self.f11t2_disk_verdict(os.path.join(self.tmp, "no existe")), "PROBLEM")

    def test_f11t2_short_name_whose_long_name_is_fine_is_accepted(self):
        self.f11t2_skip_if_tmp_is_reparse()
        self.make_source()
        real = self.src
        self.src = self.f11t2_short_clone("clon_largo_valido")
        try:
            code, out, err = self.run_install("-DryRun")
            self.assertEqual(code, 0, out + err)
        finally:
            self.src = real

    def test_f11t2_a_trailing_character_that_dotnet_trims_does_not_reach_a_sibling_folder(self):
        # GetFileSystemInfos usa el componente como PATRON y .NET Framework le recorta los caracteres finales (NBSP, espacio,
        # controles): "clon<NBSP>" inspeccionaria la carpeta hermana "clon". La funcion debe rechazarlo.
        self.f11t2_skip_if_tmp_is_reparse()
        sibling = os.path.join(self.tmp, "hermana")
        os.mkdir(sibling)
        self.assertEqual(self.f11t2_disk_verdict(sibling), "OK")
        for tail in (chr(0xA0), " ", chr(0x85), chr(9), chr(0xA0) + " "):
            with self.subTest(tail=hex(ord(tail[0])), n=len(tail)):
                self.assertEqual(self.f11t2_disk_verdict(sibling + tail), "PROBLEM")
        # el nombre devuelto debe ser el pedido (ordinal sin mayusculas): sin esa igualdad se cuela
        self.assertEqual(self.f11t2_disk_verdict(os.path.join(self.tmp, "HERMANA")), "OK")
        # control de mutacion: sin la igualdad de nombre, la hermana se cuela
        mutant = ("if (-not ($sameName -or $short83)) { return $fixed }", "")
        self.assertEqual(self.f11t2_disk_verdict(sibling + chr(0xA0), mutant), "OK")
        # un nombre corto 8.3 real con un caracter recortable al final tampoco se cuela por la excepcion 8.3
        short = self.f11t2_short_clone("clon_largo_valido")
        self.assertEqual(self.f11t2_disk_verdict(short), "OK")
        self.assertEqual(self.f11t2_disk_verdict(short + chr(0xA0)), "PROBLEM")

    def test_f11t2_b_the_drive_root_is_inspected(self):
        # La raiz X:\ tambien se mira (el lanzador hace lstat de ella). No se puede crear de forma fiable una raiz con
        # reanalisis en el equipo de pruebas: el atributo de la raiz se falsea en la funcion con control de mutacion.
        self.f11t2_skip_if_tmp_is_reparse()
        self.make_source()
        line = "$rootAttr = [int][System.IO.File]::GetAttributes($Path.Substring(0, 3))"
        self.assertEqual(self.f11t2_disk_verdict(self.src), "OK")
        self.assertEqual(self.f11t2_disk_verdict(self.src, (line, "$rootAttr = 1024")), "PROBLEM")
        self.assertEqual(self.f11t2_disk_verdict(self.src, (line, "$rootAttr = 16")), "OK")
        self.assertEqual(self.f11t2_disk_verdict(self.src, (line, "throw 'sin acceso'")), "PROBLEM")

    F11T2_RECHECK_LINE = "$sourceRecheck = Get-SourceProblem $Source"

    def test_f11t2_c_the_source_is_checked_again_before_the_pointer_is_written(self):
        self.f11t2_skip_if_tmp_is_reparse()
        self.make_source()
        pointer = os.path.join(self.target, "synclayer-source.json")
        for label, code in (("texto", "$sourceRecheck = 'x'"),
                            ("disco", "function Get-SourceDiskProblem([string]$Path) { return 'x' }")):
            with self.subTest(second_check=label):
                try:
                    self.patch_script(self.F11T2_RECHECK_LINE, code)
                    run, out, err = self.run_install()
                    self.assertEqual(run, 4, out + err)
                    self.assertIn("synclayer-source.json", err)
                    self.assertIn("El puntero no se escribio.", err)
                    self.assertIn("dejo de ser valido", err)
                    self.assertFalse(os.path.exists(pointer))
                    self.assertNotIn(self.src, err)
                finally:
                    shutil.copyfile(SCRIPT, os.path.join(self.src, "install.ps1"))
                    shutil.rmtree(self.target, ignore_errors=True)
        # sin falsear nada, la segunda comprobacion pasa y el puntero se escribe
        self.install_ok()
        self.assertTrue(os.path.exists(pointer))

    def test_f11t2_r7_the_function_is_before_the_output_channels_and_called_after_get_source_problem(self):
        with open(SCRIPT, "rb") as f:
            raw = f.read()
        self.assertTrue(raw.isascii())
        self.assertFalse(raw.startswith(b"\xef\xbb\xbf"))
        text = raw.decode("ascii").replace("\r\n", "\n")
        self.assertEqual(text.count("function Get-SourceDiskProblem("), 1)
        self.assertLess(text.index("function Get-SourceDiskProblem("), text.index("# Canales de salida"))
        self.assertEqual(len(re.findall(r"^[ ]*# Origen:", text, re.M)), 1)
        call = text.index("Get-SourceDiskProblem $Source")
        self.assertLess(text.index("Get-SourceProblem $Source"), call)
        self.assertLess(call, text.index("[string]::IsNullOrWhiteSpace($Target)"))
        self.assertEqual(len(re.findall(r"^\s*\$driveType = ", text, re.M)), 1)
        # el tipo de unidad no se puede cambiar desde fuera del script: ni parametro ni variable de entorno
        start = text.index("function Get-SourceDiskProblem(")
        fn = text[start:text.index("\n}\n", start) + 3]
        self.assertNotIn("$env:", fn)
        self.assertNotIn("$script:", fn)

    # --- Fase 4, T7: cambios de alias, ediciones a mano, -Force y huerfanos (casos 47 a 53 del plan) ---

    F4T7_NOTE = "ya no estan en el manifiesto"
    F4T7_MODEL_HINT = "Si cambiaste model: o effort: a mano, usa synclayer-config.json."
    F4T7_ALIAS_HINT = "Si el archivo es un agente tuyo con el mismo nombre que un alias, elige otro alias."

    def f4t7_aviso(self, old, new):
        return ("aviso: %s es el nombre anterior de %s y sigue en el destino: no se borra. Mientras exista hay dos "
                "agentes activos con descripciones casi iguales y la delegacion puede elegir cualquiera. Quitalo a "
                "mano si ya no lo usas." % (old, new))

    def f4t7_avisos(self, err):
        return [l for l in err.splitlines() if "es el nombre anterior de" in l]

    def f4t7_config(self, aliases=None, level=None):
        obj = {}
        if level is not None:
            obj["level"] = level
        if aliases is not None:
            obj["aliases"] = aliases
        self.write_config(json.dumps(obj).encode("ascii"))

    def f4t7_start(self, aliases=None, level=None, files=None):
        """Origen de ALIAS_SAMPLE e instalacion real con esa configuracion."""
        files = self.f4t5_source(files)
        self.f4t7_config(aliases, level)
        self.install_ok()
        return files

    def f4t7_file(self, rel):
        """(bytes, mtime en ns) de un archivo del destino."""
        p = os.path.join(self.target, *rel.split("/"))
        with open(p, "rb") as f:
            data = f.read()
        return data, os.stat(p).st_mtime_ns

    def f4t7_changed(self, files, old_table, new_table, level=5, old_level=None):
        """Destinos que no cambian de ruta y cuyos bytes cambian de una tabla a otra, segun la referencia."""
        old = alias_expected(files, old_table, level if old_level is None else old_level)
        new = alias_expected(files, new_table, level)
        return {new[r][0] for r in files if old[r][0] == new[r][0] and old[r][1] != new[r][1]}

    def f4t7_by_state(self, out, state):
        return sorted(k for k, v in self.states(out).items() if v == state)

    def f4t7_assert_installed(self, files, level, aliases):
        """Como assert_alias_installed, sin exigir que falte agents/<rol>.md: en T7 el archivo anterior queda en disco
        (huerfano) y se comprueba aparte. Cada destino = referencia; estado = referencia (esquema 3 o 2)."""
        expected = alias_expected(files, aliases, level)
        hashes, dests = {}, {}
        for rel, (dest, data) in expected.items():
            self.assertEqual(read(self.target, dest), data, rel)
            hashes[rel] = bm.canonical_sha256(data)
            dests[rel] = dest
        manifest = read(self.src, "install-manifest.json")
        if any(d != r for r, d in dests.items()):
            want = ar.state_for3(manifest, hashes, level, dests)
        else:
            want = lr.state_for(manifest, hashes, level)
        self.assertEqual(read(self.target, self.STATE), want)

    def f4t7_assert_one_rename_orphan(self, out, err, old, new, exists=True):
        """Un solo huerfano, por cambio de nombre: sin la nota de stdout y con el aviso de stderr si el archivo existe."""
        self.assertEqual(self.f4t7_by_state(out, "HUERFANO"), [old], out)
        self.assertIn("HUERFANO=1", out)
        self.assertNotIn(self.F4T7_NOTE, out)
        self.assertNotIn("nota:", out)
        self.assertEqual(self.f4t7_avisos(err), [self.f4t7_aviso(old, new)] if exists else [], err)

    def test_f4t7_case47_s1_new_alias_over_an_intact_install_without_aliases(self):
        files = self.f4t7_start()
        old_tree = self.f4_tree(self.target)
        old_qa = self.f4t7_file(f"agents/{nm.QA}.md")
        prev_state = read(self.target, self.STATE)
        self.assertIn(b'"schema": 2', prev_state)
        self.f4t7_config(ALIAS_ONE)
        changed = self.f4t7_changed(files, {}, ALIAS_ONE)
        self.assertTrue({f"agents/{nm.PLANNER}.md", "rules/agentes.md", "docs/agentes.md"} <= changed, changed)
        before = snapshot(self.target)
        backup = os.path.join(self.tmp, "respaldo")
        for dry in (True, False):
            with self.subTest(dry_run=dry):
                if dry:
                    code, out, err = self.run_install("-DryRun")
                    self.assertEqual(code, 0, out + err)
                    self.assertEqual(snapshot(self.target), before)
                    self.assertFalse(os.path.exists(backup))
                else:
                    out, err = self.install_ok("-BackupDir", backup)
                st = self.states(out)
                self.assertEqual(st["agents/amigo-qa.md"], "NUEVO")
                self.assertEqual(st[f"agents/{nm.QA}.md"], "HUERFANO")
                self.assertEqual(self.f4t7_by_state(out, "ACTUALIZAR"), sorted(changed))
                self.assertEqual(self.f4t7_by_state(out, "NUEVO"), ["agents/amigo-qa.md"])
                self.assertFalse(self.f4t7_by_state(out, "MODIFICADO"))
                self.f4t7_assert_one_rename_orphan(out, err, f"agents/{nm.QA}.md", "agents/amigo-qa.md")
        # corrida real: el archivo anterior intacto (bytes y mtime), estado a esquema 3, el anterior al respaldo
        self.assertEqual(self.f4t7_file(f"agents/{nm.QA}.md"), old_qa)
        self.f4t7_assert_installed(files, 5, ALIAS_ONE)
        self.assertIn(b'"schema": 3', read(self.target, self.STATE))
        tree = self.f4_tree(backup)
        self.assertEqual(set(tree), set(changed) | {self.STATE})
        for rel in changed:
            self.assertEqual(tree[rel], old_tree[rel], rel)
        self.assertEqual(tree[self.STATE], prev_state)

    def test_f4t7_case47_s2_new_alias_over_a_foreign_file_is_modificado_and_force_backs_it_up(self):
        files = self.f4t7_start()
        self.f4t7_config(ALIAS_ONE)
        write(self.target, "agents/amigo-qa.md", b"agente ajeno del usuario\n")
        old_qa = self.f4t7_file(f"agents/{nm.QA}.md")
        before = snapshot(self.target)
        for flags in ([], ["-DryRun"]):
            with self.subTest(flags=flags):
                code, out, err = self.run_install(*flags)
                self.assertEqual(code, 3, out + err)
                self.assertEqual(snapshot(self.target), before)
                self.assertEqual(self.f4t7_by_state(out, "MODIFICADO"), ["agents/amigo-qa.md"])
                self.assertNotIn("Copiado", out)
                self.assertIn(self.F4T7_ALIAS_HINT, err)
                self.assertTrue(err.rstrip().endswith(self.F4T7_MODEL_HINT), err)
        backup = os.path.join(self.tmp, "respaldo")
        out, err = self.install_ok("-Force", "-BackupDir", backup)
        self.assertEqual(self.f4t7_by_state(out, "MODIFICADO"), ["agents/amigo-qa.md"])
        self.assertEqual(read(backup, "agents/amigo-qa.md"), b"agente ajeno del usuario\n")
        self.f4t7_assert_installed(files, 5, ALIAS_ONE)
        self.assertEqual(self.f4t7_file(f"agents/{nm.QA}.md"), old_qa)
        self.assertNotIn(f"agents/{nm.QA}.md", self.f4_tree(backup))

    def test_f4t7_case47_s3_changed_alias_orphans_the_previous_alias_file_only(self):
        # Se parte de S1: instalacion sin alias y luego ALIAS_ONE; el archivo del agente de pruebas queda en disco.
        files = self.f4t7_start()
        self.f4t7_config(ALIAS_ONE)
        self.install_ok()
        old_qa = self.f4t7_file(f"agents/{nm.QA}.md")
        old_amigo = self.f4t7_file("agents/amigo-qa.md")
        prev_state = read(self.target, self.STATE)
        table = {nm.QA: "tester"}
        self.f4t7_config(table)
        changed = self.f4t7_changed(files, ALIAS_ONE, table)
        self.assertTrue({f"agents/{nm.PLANNER}.md", "rules/agentes.md", "docs/agentes.md"} <= changed, changed)
        backup = os.path.join(self.tmp, "respaldo")
        out, err = self.install_ok("-BackupDir", backup)
        st = self.states(out)
        self.assertEqual(st["agents/tester.md"], "NUEVO")
        self.assertEqual(self.f4t7_by_state(out, "ACTUALIZAR"), sorted(changed))
        self.assertNotIn(f"agents/{nm.QA}.md", st)
        self.f4t7_assert_one_rename_orphan(out, err, "agents/amigo-qa.md", "agents/tester.md")
        # el archivo del rol (de la instalacion sin alias) sigue en disco, no es destino ni destino previo: ni fila
        # HUERFANO ni aviso
        self.assertEqual(self.f4t7_file(f"agents/{nm.QA}.md"), old_qa)
        self.assertNotIn(f"agents/{nm.QA}.md", self.f4t7_by_state(out, "HUERFANO"))
        self.assertFalse([l for l in err.splitlines() if f"agents/{nm.QA}.md" in l], err)
        self.assertEqual(self.f4t7_file("agents/amigo-qa.md"), old_amigo)
        self.f4t7_assert_installed(files, 5, table)
        tree = self.f4_tree(backup)
        self.assertEqual(set(tree), set(changed) | {self.STATE})
        self.assertEqual(tree[self.STATE], prev_state)

    def test_f4t7_case47_s4_removed_alias_without_the_old_role_file_is_nuevo_and_state_goes_back_to_schema2(self):
        files = self.f4t7_start(ALIAS_ONE)
        self.assertFalse(os.path.exists(os.path.join(self.target, "agents", f"{nm.QA}.md")))
        old_amigo = self.f4t7_file("agents/amigo-qa.md")
        prev_state = read(self.target, self.STATE)
        self.assertIn(b'"schema": 3', prev_state)
        self.f4t7_config(None)
        backup = os.path.join(self.tmp, "respaldo")
        out, err = self.install_ok("-BackupDir", backup)
        st = self.states(out)
        self.assertEqual(st[f"agents/{nm.QA}.md"], "NUEVO")
        self.f4t7_assert_one_rename_orphan(out, err, "agents/amigo-qa.md", f"agents/{nm.QA}.md")
        self.assertEqual(self.f4t7_file("agents/amigo-qa.md"), old_amigo)
        self.f4t7_assert_installed(files, 5, {})
        self.assertNotIn(b'"dest"', read(self.target, self.STATE))
        self.assertEqual(self.f4_tree(backup)[self.STATE], prev_state)
        self.assertNotIn("agents/amigo-qa.md", self.f4_tree(backup))

    def test_f4t7_case47_s5_removed_alias_with_the_old_role_file_on_disk(self):
        # (a) los bytes son los que se escribirian: IGUAL. (b) distintos: no esta en prevByDest, MODIFICADO y exit 3.
        for edited in (False, True):
            with self.subTest(edited=edited):
                shutil.rmtree(self.target, ignore_errors=True)
                files = self.f4t7_start()
                self.f4t7_config(ALIAS_ONE)
                self.install_ok()
                if edited:
                    with open(os.path.join(self.target, "agents", f"{nm.QA}.md"), "ab") as f:
                        f.write(b"editado a mano\n")
                self.f4t7_config(None)
                old_amigo = self.f4t7_file("agents/amigo-qa.md")
                before = snapshot(self.target)
                code, out, err = self.run_install()
                if not edited:
                    self.assertEqual(code, 0, out + err)
                    self.assertEqual(self.states(out)[f"agents/{nm.QA}.md"], "IGUAL")
                    self.f4t7_assert_one_rename_orphan(out, err, "agents/amigo-qa.md", f"agents/{nm.QA}.md")
                    self.f4t7_assert_installed(files, 5, {})
                else:
                    self.assertEqual(code, 3, out + err)
                    self.assertEqual(self.states(out)[f"agents/{nm.QA}.md"], "MODIFICADO")
                    self.assertEqual(snapshot(self.target), before)
                    self.assertNotIn(self.F4T7_ALIAS_HINT, err)
                    self.assertTrue(err.rstrip().endswith(self.F4T7_MODEL_HINT), err)
                self.assertEqual(self.f4t7_file("agents/amigo-qa.md"), old_amigo)

    def test_f4t7_case48_s6_level_change_with_the_alias_already_installed(self):
        files = self.f4t7_start(ALIAS_ONE)
        e5 = alias_expected(files, ALIAS_ONE, 5)[f"agents/{nm.QA}.md"][1]
        e1 = alias_expected(files, ALIAS_ONE, 1)[f"agents/{nm.QA}.md"][1]
        self.assertNotEqual(e5, e1)
        self.f4t7_config(ALIAS_ONE, level=1)
        backup = os.path.join(self.tmp, "respaldo")
        out, err = self.install_ok("-BackupDir", backup)
        st = self.states(out)
        self.assertEqual(st["agents/amigo-qa.md"], "ACTUALIZAR")
        self.assertFalse(self.f4t7_by_state(out, "MODIFICADO"))
        self.assertFalse(self.f4t7_by_state(out, "HUERFANO"))
        self.assertIn("HUERFANO=0", out)
        self.assertEqual(self.f4t7_avisos(err), [])
        self.assertIn("Nivel anterior: 5", out)
        model, effort = lr.read_script_table()[(1, nm.QA)]
        self.assertIn("Ajuste: agents/amigo-qa.md  model: %s  effort: %s" % (model, effort), out.splitlines())
        self.assertEqual(read(self.target, "agents/amigo-qa.md"), e1)
        self.assertEqual(read(backup, "agents/amigo-qa.md"), e5)
        self.f4t7_assert_installed(files, 1, ALIAS_ONE)

    def test_f4t7_case48_s7_new_alias_and_level_change_at_once(self):
        files = self.f4t7_start()
        old_tree = self.f4_tree(self.target)
        old_qa = self.f4t7_file(f"agents/{nm.QA}.md")
        prev_state = read(self.target, self.STATE)
        self.assertIn(b'"schema": 2', prev_state)
        self.f4t7_config(ALIAS_ONE, level=1)
        changed = self.f4t7_changed(files, {}, ALIAS_ONE, level=1, old_level=5)
        self.assertTrue({f"agents/{nm.PLANNER}.md", "rules/agentes.md", "docs/agentes.md"} <= changed, changed)
        backup = os.path.join(self.tmp, "respaldo")
        out, err = self.install_ok("-BackupDir", backup)
        st = self.states(out)
        self.assertEqual(st["agents/amigo-qa.md"], "NUEVO")
        self.assertEqual(self.f4t7_by_state(out, "ACTUALIZAR"), sorted(changed))
        self.assertFalse(self.f4t7_by_state(out, "MODIFICADO"))
        self.f4t7_assert_one_rename_orphan(out, err, f"agents/{nm.QA}.md", "agents/amigo-qa.md")
        self.assertIn("Nivel anterior: 5", out)
        model, effort = lr.read_script_table()[(1, nm.QA)]
        self.assertIn("Ajuste: agents/amigo-qa.md  model: %s  effort: %s" % (model, effort), out.splitlines())
        self.assertEqual(read(self.target, "agents/amigo-qa.md"), alias_expected(files, ALIAS_ONE, 1)[f"agents/{nm.QA}.md"][1])
        self.assertEqual(self.f4t7_file(f"agents/{nm.QA}.md"), old_qa)
        self.f4t7_assert_installed(files, 1, ALIAS_ONE)
        self.assertIn(b'"schema": 3', read(self.target, self.STATE))
        tree = self.f4_tree(backup)
        self.assertEqual(set(tree), set(changed) | {self.STATE})
        for rel in changed:
            self.assertEqual(tree[rel], old_tree[rel], rel)
        self.assertEqual(tree[self.STATE], prev_state)

    def test_f4t7_case49_s8_hand_edit_of_the_alias_file_is_modificado_and_force_backs_it_up(self):
        files = self.f4t7_start(ALIAS_ONE)
        path = os.path.join(self.target, "agents", "amigo-qa.md")
        with open(path, "ab") as f:
            f.write(b"editado a mano\n")
        edited = read(self.target, "agents/amigo-qa.md")
        before = snapshot(self.target)
        for flags in ([], ["-DryRun"]):
            with self.subTest(flags=flags):
                code, out, err = self.run_install(*flags)
                self.assertEqual(code, 3, out + err)
                self.assertEqual(snapshot(self.target), before)
                self.assertEqual(self.f4t7_by_state(out, "MODIFICADO"), ["agents/amigo-qa.md"])
                self.assertIn(self.F4T7_ALIAS_HINT, err)
        backup = os.path.join(self.tmp, "respaldo")
        out, err = self.install_ok("-Force", "-BackupDir", backup)
        self.assertEqual(read(backup, "agents/amigo-qa.md"), edited)
        self.f4t7_assert_installed(files, 5, ALIAS_ONE)
        self.assertEqual(set(self.f4_tree(backup)), {"agents/amigo-qa.md"})

    def test_f4t7_case49_s9_reassignment_between_two_roles(self):
        files = self.f4t7_start(ALIAS_ONE)
        old_amigo = self.f4t7_file("agents/amigo-qa.md")
        old_developer = self.f4t7_file(f"agents/{nm.DEVELOPER}.md")
        table = {nm.QA: "tester", nm.DEVELOPER: "amigo-qa"}
        self.f4t7_config(table)
        backup = os.path.join(self.tmp, "respaldo")
        out, err = self.install_ok("-BackupDir", backup)
        st = self.states(out)
        self.assertEqual(st["agents/amigo-qa.md"], "ACTUALIZAR")
        self.assertEqual(st["agents/tester.md"], "NUEVO")
        self.assertFalse(self.f4t7_by_state(out, "MODIFICADO"))
        self.f4t7_assert_one_rename_orphan(out, err, f"agents/{nm.DEVELOPER}.md", "agents/amigo-qa.md")
        self.assertEqual(self.f4t7_file(f"agents/{nm.DEVELOPER}.md"), old_developer)
        self.assertEqual(read(backup, "agents/amigo-qa.md"), old_amigo[0])
        self.assertNotIn(f"agents/{nm.DEVELOPER}.md", self.f4_tree(backup))
        self.f4t7_assert_installed(files, 5, table)

    def test_f4t7_case49_s10_missing_or_unreadable_state_with_aliases_already_installed(self):
        for variant in ("ausente", "ilegible"):
            for edited in (False, True):
                with self.subTest(state=variant, edited=edited):
                    shutil.rmtree(self.target, ignore_errors=True)
                    files = self.f4t7_start()
                    self.f4t7_config(ALIAS_ONE)
                    self.install_ok()
                    if edited:
                        with open(os.path.join(self.target, "agents", "amigo-qa.md"), "ab") as f:
                            f.write(b"editado a mano\n")
                    state = os.path.join(self.target, self.STATE)
                    if variant == "ausente":
                        os.remove(state)
                    else:
                        with open(state, "wb") as f:
                            f.write(b"{no es json")
                    old_qa = self.f4t7_file(f"agents/{nm.QA}.md")
                    code, out, err = self.run_install()
                    if edited:
                        self.assertEqual(code, 3, out + err)
                        self.assertEqual(self.f4t7_by_state(out, "MODIFICADO"), ["agents/amigo-qa.md"])
                    else:
                        self.assertEqual(code, 0, out + err)
                        self.assertEqual(set(self.states(out).values()), {"IGUAL"})
                    self.assertFalse(self.f4t7_by_state(out, "HUERFANO"))
                    self.assertNotIn(self.F4T7_NOTE, out)
                    self.assertEqual(self.f4t7_avisos(err), [])
                    self.assertEqual(self.f4t7_file(f"agents/{nm.QA}.md"), old_qa)

    def test_f4t7_case49_s11_state_of_schema_1_or_2_and_a_new_alias_behaves_like_s1(self):
        for schema in (1, 2):
            with self.subTest(schema=schema):
                shutil.rmtree(self.target, ignore_errors=True)
                files = self.f4t5_source()
                for rel, data in files.items():
                    write(self.target, rel, data)
                self.write_state(files, schema=schema)
                self.f4t7_config(ALIAS_ONE)
                changed = self.f4t7_changed(files, {}, ALIAS_ONE)
                out, err = self.install_ok()
                st = self.states(out)
                self.assertEqual(st["agents/amigo-qa.md"], "NUEVO")
                self.assertEqual(self.f4t7_by_state(out, "ACTUALIZAR"), sorted(changed))
                self.assertFalse(self.f4t7_by_state(out, "MODIFICADO"))
                self.f4t7_assert_one_rename_orphan(out, err, f"agents/{nm.QA}.md", "agents/amigo-qa.md")
                self.f4t7_assert_installed(files, 5, ALIAS_ONE)
                self.assertEqual(read(self.target, f"agents/{nm.QA}.md"), files[f"agents/{nm.QA}.md"])

    def test_f4t7_case49_s12_reinstalling_the_same_aliases_changes_nothing(self):
        files = self.f4t7_start()
        self.f4t7_config(ALIAS_FOUR)
        self.install_ok()
        before = snapshot(self.target)
        listing = sorted(os.listdir(self.tmp))
        for flags in (["-DryRun"], []):
            with self.subTest(flags=flags):
                code, out, err = self.run_install(*flags)
                self.assertEqual(code, 0, out + err)
                self.assertFalse(self.f4t7_by_state(out, "HUERFANO"))
                self.assertEqual(set(self.states(out).values()), {"IGUAL"})
                self.assertNotIn("Respaldo:", out)
                self.assertNotIn("Copiado", out)
                self.assertEqual(self.f4t7_avisos(err), [])
                self.assertNotIn("nota:", out)
                self.assertEqual(snapshot(self.target), before)
                self.assertEqual(sorted(os.listdir(self.tmp)), listing)
        self.f4t7_assert_installed(files, 5, ALIAS_FOUR)

    def test_f4t7_case50_rename_orphan_warns_only_if_the_file_exists_and_is_never_touched(self):
        for exists in (True, False):
            for dry in (True, False):
                with self.subTest(file_exists=exists, dry_run=dry):
                    shutil.rmtree(self.target, ignore_errors=True)
                    shutil.rmtree(os.path.join(self.tmp, "respaldo"), ignore_errors=True)
                    self.f4t7_start()
                    if not exists:
                        os.remove(os.path.join(self.target, "agents", f"{nm.QA}.md"))
                    old = self.f4t7_file(f"agents/{nm.QA}.md") if exists else None
                    self.f4t7_config(ALIAS_ONE)
                    backup = os.path.join(self.tmp, "respaldo")
                    flags = ["-DryRun"] if dry else []
                    code, out, err = self.run_install(*flags, "-BackupDir", backup)
                    self.assertEqual(code, 0, out + err)
                    self.f4t7_assert_one_rename_orphan(out, err, f"agents/{nm.QA}.md", "agents/amigo-qa.md", exists=exists)
                    if exists:
                        self.assertEqual(self.f4t7_file(f"agents/{nm.QA}.md"), old)
                    else:
                        self.assertFalse(os.path.exists(os.path.join(self.target, "agents", f"{nm.QA}.md")))
                    if not dry:
                        self.assertNotIn(f"agents/{nm.QA}.md", self.f4_tree(backup))
                    else:
                        self.assertFalse(os.path.exists(backup))

    def test_f4t7_case50_one_warning_per_file(self):
        # Dos huerfanos por cambio de nombre a la vez (el agente de pruebas y el desarrollador pasan a alias): un aviso por archivo.
        self.f4t7_start()
        self.f4t7_config({nm.QA: "amigo-qa", nm.DEVELOPER: "dev"})
        code, out, err = self.run_install("-DryRun")
        self.assertEqual(code, 0, out + err)
        self.assertEqual(sorted(self.f4t7_avisos(err)),
                         sorted([self.f4t7_aviso(f"agents/{nm.QA}.md", "agents/amigo-qa.md"),
                                 self.f4t7_aviso(f"agents/{nm.DEVELOPER}.md", "agents/dev.md")]))
        self.assertIn("HUERFANO=2", out)
        self.assertNotIn(self.F4T7_NOTE, out)

    def test_f4t7_case51_classic_orphan_keeps_the_note_and_has_no_warning(self):
        # Sin alias: nota por stdout, ningun aviso de cambio de nombre (la prueba existente fija el resto).
        self.make_source()
        old = dict(SAMPLE)
        old["agents/viejo.md"] = b"de una version anterior\n"
        self.write_state(old)
        code, out, err = self.run_install("-DryRun")
        self.assertEqual(code, 0, out + err)
        self.assertIn("nota: los HUERFANO los instalo una version anterior y ya no estan en el manifiesto. No se borran.",
                      out.splitlines())
        self.assertEqual(self.f4t7_avisos(err), [])
        self.assertEqual(err, "")

    def test_f4t7_case51_mixed_classic_and_rename_orphans_print_the_note_and_the_warning(self):
        files = self.f4t7_start()
        extra = dict(files)
        extra["agents/viejo.md"] = b"de una version anterior\n"
        self.write_state(extra)
        write(self.target, "agents/viejo.md", b"de una version anterior\n")
        self.f4t7_config(ALIAS_ONE)
        for flags in (["-DryRun"], []):
            with self.subTest(flags=flags):
                code, out, err = self.run_install(*flags)
                self.assertEqual(code, 0, out + err)
                self.assertEqual(self.f4t7_by_state(out, "HUERFANO"), sorted([f"agents/{nm.QA}.md", "agents/viejo.md"]))
                self.assertIn("HUERFANO=2", out)
                self.assertEqual(out.count("nota: los HUERFANO los instalo una version anterior"), 1)
                self.assertEqual(self.f4t7_avisos(err), [self.f4t7_aviso(f"agents/{nm.QA}.md", "agents/amigo-qa.md")])
                self.assertEqual(read(self.target, "agents/viejo.md"), b"de una version anterior\n")
                if not flags:
                    # el huerfano clasico tampoco se toco; el estado ya no los lista
                    self.assertNotIn(b"viejo", read(self.target, self.STATE))

    def test_f4t7_case51_classic_orphan_with_aliases_configured_and_unchanged(self):
        # Alias ya instalados y sin cambios, mas un huerfano clasico en el estado: nota, sin aviso de cambio de nombre.
        files = self.f4t7_start(ALIAS_ONE)
        extra = dict(files)
        extra["agents/viejo.md"] = b"de una version anterior\n"
        write(self.target, "agents/viejo.md", b"de una version anterior\n")
        self.write_state(extra, schema=3, dests={f"agents/{nm.QA}.md": "agents/amigo-qa.md"})
        code, out, err = self.run_install("-DryRun")
        self.assertEqual(code, 0, out + err)
        self.assertEqual(self.f4t7_by_state(out, "HUERFANO"), ["agents/viejo.md"])
        self.assertIn("nota: los HUERFANO los instalo una version anterior", out)
        self.assertEqual(self.f4t7_avisos(err), [])

    def test_f4t7_case52_exit3_adds_the_alias_phrase_only_when_a_modificado_is_in_an_alias_path(self):
        end = self.F4T7_MODEL_HINT
        files = self.f4t7_start(ALIAS_ONE)
        # (a) MODIFICADO en la ruta de un alias: frase de alias y, al final de todo, la del model:
        with open(os.path.join(self.target, "agents", "amigo-qa.md"), "ab") as f:
            f.write(b"editado a mano\n")
        code, out, err = self.run_install()
        self.assertEqual(code, 3, out + err)
        self.assertEqual(err.count(self.F4T7_ALIAS_HINT), 1, err)
        self.assertEqual(err.count(end), 1, err)
        self.assertTrue(err.rstrip().endswith(end), err)
        self.assertLess(err.index(self.F4T7_ALIAS_HINT), err.index(end))
        # (b) MODIFICADO solo en un archivo sin alias (el desarrollador no tiene alias), con alias configurados: sin la frase
        shutil.rmtree(self.target, ignore_errors=True)
        self.f4t7_start(ALIAS_ONE)
        with open(os.path.join(self.target, "agents", f"{nm.DEVELOPER}.md"), "ab") as f:
            f.write(b"editado a mano\n")
        code, out, err = self.run_install()
        self.assertEqual(code, 3, out + err)
        self.assertEqual(self.f4t7_by_state(out, "MODIFICADO"), [f"agents/{nm.DEVELOPER}.md"])
        self.assertNotIn(self.F4T7_ALIAS_HINT, err)
        self.assertTrue(err.rstrip().endswith(end), err)
        # (c) los dos a la vez: una sola vez cada frase
        with open(os.path.join(self.target, "agents", "amigo-qa.md"), "ab") as f:
            f.write(b"editado a mano\n")
        code, out, err = self.run_install()
        self.assertEqual(code, 3, out + err)
        self.assertEqual(self.f4t7_by_state(out, "MODIFICADO"), sorted(["agents/amigo-qa.md", f"agents/{nm.DEVELOPER}.md"]))
        self.assertEqual(err.count(self.F4T7_ALIAS_HINT), 1, err)
        self.assertTrue(err.rstrip().endswith(end), err)
        # (d) sin alias: el mensaje es el de hoy
        shutil.rmtree(self.target, ignore_errors=True)
        self.f4t7_start()
        with open(os.path.join(self.target, "agents", f"{nm.DEVELOPER}.md"), "ab") as f:
            f.write(b"editado a mano\n")
        code, out, err = self.run_install()
        self.assertEqual(code, 3, out + err)
        self.assertNotIn(self.F4T7_ALIAS_HINT, err)
        self.assertTrue(err.rstrip().endswith(end), err)

    def test_f4t7_case53_the_configuration_is_never_touched_nor_backed_up(self):
        files = self.f4t7_start()
        self.f4t7_config(ALIAS_ONE)
        config = os.path.join(self.target, self.CONFIG)
        raw = read(self.target, self.CONFIG)
        mtime = os.stat(config).st_mtime_ns
        backup = os.path.join(self.tmp, "respaldo")
        steps = (["-DryRun"], ["-BackupDir", backup], ["-Force", "-BackupDir", backup])
        for flags in steps:
            with self.subTest(flags=flags):
                code, out, err = self.run_install(*flags)
                self.assertEqual(code, 0, out + err)
                self.assertEqual(read(self.target, self.CONFIG), raw)
                self.assertEqual(os.stat(config).st_mtime_ns, mtime)
        self.assertTrue(os.path.isdir(backup))
        self.assertNotIn(self.CONFIG, self.f4_tree(backup))
        # con un cambio de alias y -Force, otro respaldo: la configuracion tampoco entra
        self.f4t7_config({nm.QA: "tester"})
        raw = read(self.target, self.CONFIG)
        mtime = os.stat(config).st_mtime_ns
        backup2 = os.path.join(self.tmp, "respaldo2")
        self.install_ok("-Force", "-BackupDir", backup2)
        self.assertEqual(read(self.target, self.CONFIG), raw)
        self.assertEqual(os.stat(config).st_mtime_ns, mtime)
        self.assertNotIn(self.CONFIG, self.f4_tree(backup2))
        self.assertTrue(self.f4_tree(backup2))

    # --- Fase 6, T5: nombres anteriores de los agentes (casos 9 a 14 del plan) ---
    # Los pares se inyectan con patch_script tras la linea de $LegacyRoles (el ancla es esa linea: una sola definicion por
    # linea, que empieza por $LegacyRoles). Nombres de fantasia como nombre anterior; el nombre actual es un rol real
    # (nm.*), porque la tabla exige que todo nombre nuevo este en $AliasRoles.

    F6T5_OLD = "zeta-uno"
    F6T5_OLD2 = "zeta-dos"
    F6T5_PREV = b"de una version anterior\n"
    F6T5_CLASSIC = "agents/viejo.md"

    def f6t5_legacy(self, *pairs):
        items = ", ".join("'%s'" % p for p in pairs)
        self.patch_script("$LegacyRoles", "$LegacyRoles = @(%s)" % items)

    def f6t5_old_install(self, old_rel, schema=2, dest=None, with_files=True, classic=False):
        """Estado previo con un agente de un nombre anterior (y su archivo en disco). Con with_files, sobre una
        instalacion real sin alias del origen ALIAS_SAMPLE."""
        if with_files:
            files = self.f4t7_start()
        else:
            files = self.f4t5_source()
        extra = dict(files) if with_files else {}
        extra[old_rel] = self.F6T5_PREV
        if classic:
            extra[self.F6T5_CLASSIC] = self.F6T5_PREV
            write(self.target, self.F6T5_CLASSIC, self.F6T5_PREV)
        dests = {old_rel: dest} if dest else None
        self.write_state(extra, schema=schema, dests=dests)
        write(self.target, dest or old_rel, self.F6T5_PREV)
        return files

    def test_f6t5_static_legacy_roles_is_one_line_and_mirrors_names(self):
        text = lr.script_text()
        self.assertEqual(len(re.findall(r"^\$LegacyRoles\b", text, re.M)), 1)
        self.assertEqual(lr.read_ps_list("LegacyRoles"), ["%s|%s" % (o, n) for o, n in nm.LEGACY.items()])
        self.assertEqual(len(re.findall(r"^function Get-LegacyTableProblem\b", text, re.M)), 1)
        self.assertEqual(lr.read_ps_list("LegacyRoles", text.replace("\n", "\r\n")), lr.read_ps_list("LegacyRoles"))
        # la tabla se evalua al arrancar, antes de leer el manifiesto
        self.assertIn("$legacyProblem = Get-LegacyTableProblem", text)
        self.assertLess(text.index("$legacyProblem = Get-LegacyTableProblem"), text.index("# Paso 1:"))

    def test_f6t5_case9_empty_table_changes_nothing(self):
        # Con la tabla vacia (inyectada a proposito: no depende de la lista real) un archivo con un nombre anterior es un
        # huerfano clasico (nota, sin aviso) y una clave de aliases con ese nombre es una clave desconocida.
        self.f6t5_old_install(f"agents/{self.F6T5_OLD}.md")
        self.patch_script("$LegacyRoles", "$LegacyRoles = @()")
        self.f4t7_config(None)
        code, out, err = self.run_install("-DryRun")
        self.assertEqual(code, 0, out + err)
        self.assertIn("nota: los HUERFANO los instalo una version anterior", out)
        self.assertEqual(self.f4t7_avisos(err), [])
        self.f4t7_config({self.F6T5_OLD: "dev"})
        code, out, err = self.run_install("-DryRun")
        self.assertEqual(code, 1, out + err)
        self.assertIn("rol desconocido en aliases: " + self.F6T5_OLD, err)
        self.assertNotIn("ahora se llama", err)

    def test_f6t5_case10_invalid_legacy_table_exit1_in_both_modes_and_writes_nothing(self):
        d, q = nm.DEVELOPER, nm.QA
        fmt = "nombre con formato invalido"
        bad = {
            "sin barra": (["zeta-uno"], "fila mal formada"),
            "tres partes": (["zeta-uno|%s|x" % d], "fila mal formada"),
            "viejo con mayuscula": (["Zeta-uno|%s" % d], fmt),
            "viejo vacio": (["|%s" % d], fmt),
            "viejo con espacio": (["zeta uno|%s" % d], fmt),
            "viejo empieza por digito": (["1zeta|%s" % d], fmt),
            "viejo de 65 caracteres": (["z" * 65 + "|" + d], fmt),
            "nuevo con mayuscula": (["zeta-uno|" + d.capitalize()], fmt),
            "nuevo vacio": (["zeta-uno|"], fmt),
            "viejos repetidos": (["zeta-uno|" + d, "zeta-uno|" + q], "nombre anterior repetido"),
            "viejo es un rol vigente": (["%s|%s" % (d, q)], "un nombre anterior es un agente vigente"),
            "viejo igual al nuevo": (["%s|%s" % (d, d)], "un nombre anterior es un agente vigente"),
            "nuevo fuera de AliasRoles": (["zeta-uno|zeta-dos"], "un nombre nuevo no es un agente vigente"),
        }
        for label, (pairs, reason) in bad.items():
            with self.subTest(table=label):
                shutil.rmtree(self.src, ignore_errors=True)
                shutil.rmtree(self.target, ignore_errors=True)
                os.makedirs(self.src)
                shutil.copyfile(SCRIPT, os.path.join(self.src, "install.ps1"))
                self.make_source()
                self.f6t5_legacy(*pairs)
                write(self.target, "settings.json", b"{}")
                before = snapshot(self.target)
                listing = sorted(os.listdir(self.tmp))
                for mode in (["-DryRun"], []):
                    code, out, err = self.run_install(*mode)
                    self.assertEqual(code, 1, out + err)
                    self.assertIn("error: la tabla de nombres anteriores de install.ps1 no es valida: %s. "
                                  "No se escribio nada." % reason, err)
                    self.assertIn("No se escribio nada", err)
                    self.assertTrue(err.isascii(), repr(err))
                    self.assertNotIn("Copiado", out)
                    self.assertEqual(snapshot(self.target), before)
                    self.assertEqual(sorted(os.listdir(self.tmp)), listing)

    def test_f6t5_case10_a_valid_table_is_accepted(self):
        self.make_source()
        # incluye el borde aceptado: un nombre anterior de 64 caracteres (el limite de la regex)
        self.f6t5_legacy("%s|%s" % (self.F6T5_OLD, nm.DEVELOPER), "%s|%s" % (self.F6T5_OLD2, nm.QA),
                         "z" * 64 + "|" + nm.PLANNER)
        code, out, err = self.run_install("-DryRun")
        self.assertEqual(code, 0, out + err)

    def test_f6t5_case11_legacy_orphan_warns_only_if_the_file_exists_and_is_never_touched(self):
        old_rel = f"agents/{self.F6T5_OLD}.md"
        new_rel = f"agents/{nm.DEVELOPER}.md"
        self.f4t5_source()
        self.f6t5_legacy("%s|%s" % (self.F6T5_OLD, nm.DEVELOPER))
        for exists in (True, False):
            for dry in (True, False):
                with self.subTest(file_exists=exists, dry_run=dry):
                    shutil.rmtree(self.target, ignore_errors=True)
                    shutil.rmtree(os.path.join(self.tmp, "respaldo"), ignore_errors=True)
                    self.f6t5_old_install(old_rel)
                    if not exists:
                        os.remove(os.path.join(self.target, "agents", f"{self.F6T5_OLD}.md"))
                    old = self.f4t7_file(old_rel) if exists else None
                    backup = os.path.join(self.tmp, "respaldo")
                    flags = ["-DryRun"] if dry else []
                    code, out, err = self.run_install(*flags, "-BackupDir", backup)
                    self.assertEqual(code, 0, out + err)
                    self.f4t7_assert_one_rename_orphan(out, err, old_rel, new_rel, exists=exists)
                    self.assertTrue(err.isascii(), repr(err))
                    if exists:
                        self.assertEqual(self.f4t7_file(old_rel), old)
                    else:
                        self.assertFalse(os.path.exists(os.path.join(self.target, "agents", f"{self.F6T5_OLD}.md")))
                    if dry:
                        self.assertFalse(os.path.exists(backup))
                    else:
                        self.assertNotIn(old_rel, self.f4_tree(backup))
                        self.assertNotIn(self.F6T5_OLD.encode(), read(self.target, self.STATE))

    def test_f6t5_case11_two_legacy_orphans_one_warning_each_and_the_exit_code_is_the_same(self):
        self.f4t5_source()
        self.f6t5_legacy("%s|%s" % (self.F6T5_OLD, nm.DEVELOPER), "%s|%s" % (self.F6T5_OLD2, nm.QA))
        files = self.f4t7_start()
        extra = dict(files)
        extra[f"agents/{self.F6T5_OLD}.md"] = self.F6T5_PREV
        extra[f"agents/{self.F6T5_OLD2}.md"] = self.F6T5_PREV
        self.write_state(extra)
        write(self.target, f"agents/{self.F6T5_OLD}.md", self.F6T5_PREV)
        write(self.target, f"agents/{self.F6T5_OLD2}.md", self.F6T5_PREV)
        code, out, err = self.run_install("-DryRun")
        self.assertEqual(code, 0, out + err)
        self.assertIn("HUERFANO=2", out)
        self.assertNotIn(self.F4T7_NOTE, out)
        self.assertEqual(sorted(self.f4t7_avisos(err)),
                         sorted([self.f4t7_aviso(f"agents/{self.F6T5_OLD}.md", f"agents/{nm.DEVELOPER}.md"),
                                 self.f4t7_aviso(f"agents/{self.F6T5_OLD2}.md", f"agents/{nm.QA}.md")]))

    def test_f6t5_case11_mixed_legacy_and_classic_orphans_print_the_note_and_the_warning(self):
        self.f4t5_source()
        self.f6t5_legacy("%s|%s" % (self.F6T5_OLD, nm.DEVELOPER))
        self.f6t5_old_install(f"agents/{self.F6T5_OLD}.md", classic=True)
        for flags in (["-DryRun"], []):
            with self.subTest(flags=flags):
                code, out, err = self.run_install(*flags)
                self.assertEqual(code, 0, out + err)
                self.assertEqual(self.f4t7_by_state(out, "HUERFANO"),
                                 sorted([f"agents/{self.F6T5_OLD}.md", self.F6T5_CLASSIC]))
                self.assertEqual(out.count("nota: los HUERFANO los instalo una version anterior"), 1)
                self.assertEqual(self.f4t7_avisos(err),
                                 [self.f4t7_aviso(f"agents/{self.F6T5_OLD}.md", f"agents/{nm.DEVELOPER}.md")])
                self.assertEqual(read(self.target, self.F6T5_CLASSIC), self.F6T5_PREV)
                self.assertEqual(read(self.target, f"agents/{self.F6T5_OLD}.md"), self.F6T5_PREV)

    def test_f6t5_case11_a_legacy_name_that_is_not_in_the_table_stays_a_classic_orphan(self):
        self.f4t5_source()
        self.f6t5_legacy("%s|%s" % (self.F6T5_OLD, nm.DEVELOPER))
        self.f6t5_old_install(f"agents/{self.F6T5_OLD2}.md")
        code, out, err = self.run_install("-DryRun")
        self.assertEqual(code, 0, out + err)
        self.assertIn("nota: los HUERFANO los instalo una version anterior", out)
        self.assertEqual(self.f4t7_avisos(err), [])

    def test_f6t5_case12_legacy_orphan_with_a_schema3_state(self):
        # El estado previo es de esquema 3: la entrada del nombre anterior tenia el alias dev (dest agents/dev.md).
        old_rel, dest = f"agents/{self.F6T5_OLD}.md", "agents/dev.md"
        self.f4t5_source()
        self.f6t5_legacy("%s|%s" % (self.F6T5_OLD, nm.DEVELOPER))
        # a) sin aliases ahora: agents/dev.md es el nombre anterior de agents/<nuevo>.md
        for exists in (True, False):
            with self.subTest(case="sin aliases", file_exists=exists):
                shutil.rmtree(self.target, ignore_errors=True)
                self.f6t5_old_install(old_rel, schema=3, dest=dest, with_files=False)
                if not exists:
                    os.remove(os.path.join(self.target, "agents", "dev.md"))
                code, out, err = self.run_install("-DryRun")
                self.assertEqual(code, 0, out + err)
                self.f4t7_assert_one_rename_orphan(out, err, dest, f"agents/{nm.DEVELOPER}.md", exists=exists)
        # b) aliases ya corregido (<nuevo> a dev): agents/dev.md es el destino actual, sin huerfano
        shutil.rmtree(self.target, ignore_errors=True)
        self.f6t5_old_install(old_rel, schema=3, dest=dest, with_files=False)
        self.f4t7_config({nm.DEVELOPER: "dev"})
        for flags in (["-DryRun"], []):
            with self.subTest(case="alias corregido", flags=flags):
                code, out, err = self.run_install(*flags)
                self.assertEqual(code, 0, out + err)
                self.assertEqual(self.f4t7_by_state(out, "HUERFANO"), [])
                self.assertIn(dest, self.f4t7_by_state(out, "ACTUALIZAR"))
                self.assertEqual(self.f4t7_avisos(err), [])
                self.assertNotIn(self.F4T7_NOTE, out)
                if flags:
                    self.assertEqual(read(self.target, dest), self.F6T5_PREV)

    def assert_legacy_key_rejected(self, aliases, old, new):
        self.f4t5_source()
        self.f6t5_legacy("%s|%s" % (old, new))
        self.f4t7_config(aliases)
        before = snapshot(self.target)
        listing = sorted(os.listdir(self.tmp))
        for mode in (["-DryRun"], []):
            with self.subTest(mode=mode):
                code, out, err = self.run_install(*mode)
                self.assertEqual(code, 1, out + err)
                self.assertIn("error: synclayer-config.json no es valido: el rol %s ahora se llama %s: "
                              "cambia la clave en aliases. No se escribio nada." % (old, new), err)
                self.assertNotIn("rol desconocido", err)
                self.assertNotIn("Copiado", out)
                self.assertEqual(snapshot(self.target), before)
                self.assertEqual(sorted(os.listdir(self.tmp)), listing)
        return err

    def test_f6t5_case13_old_key_in_aliases_exit1_with_both_names_and_never_the_value(self):
        value = "secreto-qa"
        err = self.assert_legacy_key_rejected({self.F6T5_OLD: value}, self.F6T5_OLD, nm.DEVELOPER)
        self.assertNotIn(value, err)
        # misma respuesta que la referencia independiente
        self.assertEqual(ar.validate_table({self.F6T5_OLD: value}, legacy_table={self.F6T5_OLD: nm.DEVELOPER}),
                         "el rol %s ahora se llama %s: cambia la clave en aliases" % (self.F6T5_OLD, nm.DEVELOPER))

    def test_f6t5_case13_the_old_key_is_reported_even_with_a_valid_new_key_before_and_a_bad_value(self):
        # El valor invalido esta en OTRA clave (nm.QA) y la clave vieja trae un valor valido: el recorrido de claves va
        # antes de V1 a V4, asi que gana la clave vieja, y nunca se acepta como sinonimo de la nueva.
        err = self.assert_legacy_key_rejected({nm.QA: "Mal", self.F6T5_OLD: "dev"}, self.F6T5_OLD, nm.DEVELOPER)
        self.assertNotIn("Mal", err)

    def test_f6t5_case13_an_unknown_key_keeps_the_old_message(self):
        self.f4t5_source()
        self.f6t5_legacy("%s|%s" % (self.F6T5_OLD, nm.DEVELOPER))
        self.f4t7_config({self.F6T5_OLD2: "dev"})
        code, out, err = self.run_install("-DryRun")
        self.assertEqual(code, 1, out + err)
        self.assertIn("rol desconocido en aliases: " + self.F6T5_OLD2, err)
        self.assertNotIn("ahora se llama", err)

    def test_f6t5_case14_an_old_name_as_alias_value_is_valid_and_its_destination_is_not_an_orphan(self):
        self.f4t5_source()
        self.f6t5_legacy("%s|%s" % (self.F6T5_OLD, nm.DEVELOPER))
        self.f4t7_config({nm.DEVELOPER: self.F6T5_OLD})
        for flags in (["-DryRun"], []):
            with self.subTest(flags=flags):
                code, out, err = self.run_install(*flags)
                self.assertEqual(code, 0, out + err)
                self.assertIn("Alias:", out)
        # reinstalar lo mismo: todo IGUAL, ningun huerfano ni aviso
        code, out, err = self.run_install()
        self.assertEqual(code, 0, out + err)
        self.assertEqual(self.f4t7_by_state(out, "HUERFANO"), [])
        self.assertEqual(self.f4t7_avisos(err), [])
        self.assertEqual(set(self.states(out).values()), {"IGUAL"})
        self.assertTrue(os.path.exists(os.path.join(self.target, "agents", f"{self.F6T5_OLD}.md")))

    def test_f6t5_case14_conserving_the_old_name_over_an_install_made_with_it(self):
        # La instalacion previa dejo agents/<viejo>.md con estado esquema 2; el usuario configura <nuevo> -> <viejo>:
        # ese destino es el actual (ACTUALIZAR, no huerfano) y no sale aviso.
        old_rel = f"agents/{self.F6T5_OLD}.md"
        self.f4t5_source()
        self.f6t5_legacy("%s|%s" % (self.F6T5_OLD, nm.DEVELOPER))
        self.f6t5_old_install(old_rel, with_files=False)
        self.f4t7_config({nm.DEVELOPER: self.F6T5_OLD})
        for flags in (["-DryRun"], []):
            with self.subTest(flags=flags):
                code, out, err = self.run_install(*flags)
                self.assertEqual(code, 0, out + err)
                self.assertEqual(self.f4t7_by_state(out, "HUERFANO"), [])
                self.assertIn(old_rel, self.f4t7_by_state(out, "ACTUALIZAR"))
                self.assertEqual(self.f4t7_avisos(err), [])
                self.assertNotIn(self.F4T7_NOTE, out)

    # --- Fase 4, cierre C1: bordes entre alias, nivel, estado esquema 3, -Force y configuracion invalida ---

    def test_f4c1_invalid_level_with_valid_aliases_exit1_in_both_modes_and_no_alias_line(self):
        for level in (0, 6, "3", None):
            with self.subTest(level=level):
                data = json.dumps({"level": level, "aliases": ALIAS_ONE}).encode("ascii")
                self.assert_config_rejected(data, "level debe ser un entero de 1 a 5")
                shutil.rmtree(self.target)

    def test_f4c1_invalid_alias_table_with_force_writes_and_backs_up_nothing(self):
        self.f4t7_start(ALIAS_ONE)
        path = os.path.join(self.target, "agents", "amigo-qa.md")
        with open(path, "ab") as f:
            f.write(b"editado a mano\n")
        self.f4t7_config({nm.QA: "Mal"}, level=2)
        before = snapshot(self.target)
        listing = sorted(os.listdir(self.tmp))
        backup = os.path.join(self.tmp, "respaldo")
        for flags in (["-Force", "-BackupDir", backup], ["-Force", "-DryRun", "-BackupDir", backup]):
            with self.subTest(flags=flags):
                code, out, err = self.run_install(*flags)
                self.assert_quiet_failure(code, out, err, before, listing)
                self.assertIn(self.CONFIG_ERR + f"el alias de {nm.QA} ", err)
                self.assertNotIn("Alias:", out)
                self.assertFalse(os.path.exists(backup))

    def test_f4c1_schema3_state_with_mixed_levels_prints_no_previous_level(self):
        # Contrato de T5: `Nivel anterior:` solo si TODAS las entradas del estado previo tienen el mismo nivel.
        self.f4t7_start(ALIAS_ONE, level=3)
        state_path = os.path.join(self.target, self.STATE)
        data = json.loads(read(self.target, self.STATE))
        self.assertEqual(data["schema"], 3)
        self.assertEqual({e["level"] for e in data["files"]}, {3})
        self.f4t7_config(ALIAS_ONE, level=1)
        out, err = self.install_ok("-DryRun")
        self.assertIn("Nivel anterior: 3", out.splitlines())  # control: nivel uniforme
        data["files"][0]["level"] = 2
        with open(state_path, "wb") as f:
            f.write((json.dumps(data, indent=2) + "\n").encode("ascii"))
        for flags in (["-DryRun"], []):
            with self.subTest(flags=flags):
                code, out, err = self.run_install(*flags)
                self.assertNotEqual(code, 1, out + err)
                self.assertIn("Nivel: 1 (synclayer-config.json)", out.splitlines())
                self.assertNotIn("Nivel anterior", out)

    def test_f4c1_schema3_state_with_a_foreign_valid_dest_keeps_the_real_alias_file_igual(self):
        # Estado esquema 3 valido pero manipulado: dest apunta a otra ruta. El archivo de alias real, intacto y con los
        # bytes que se escribirian, es IGUAL; la ruta falsa es HUERFANO y nunca se toca (no existe, no hay aviso).
        files = self.f4t7_start(ALIAS_ONE)
        state_path = os.path.join(self.target, self.STATE)
        data = json.loads(read(self.target, self.STATE))
        moved = [e for e in data["files"] if e["path"] == f"agents/{nm.QA}.md"]
        self.assertEqual(len(moved), 1)
        self.assertEqual(moved[0]["dest"], "agents/amigo-qa.md")
        moved[0]["dest"] = "agents/otro.md"
        with open(state_path, "wb") as f:
            f.write((json.dumps(data, indent=2) + "\n").encode("ascii"))
        before = snapshot(self.target)
        out, err = self.install_ok("-DryRun")
        st = self.states(out)
        self.assertEqual(st["agents/amigo-qa.md"], "IGUAL")
        self.assertEqual(self.f4t7_by_state(out, "HUERFANO"), ["agents/otro.md"])
        self.assertEqual(self.f4t7_avisos(err), [])
        self.assertFalse(self.f4t7_by_state(out, "MODIFICADO"))
        self.assertEqual(snapshot(self.target), before)
        self.assertFalse(os.path.exists(os.path.join(self.target, "agents", "otro.md")))

    # --- Fase 5, T2: clave plans_dir de synclayer-config.json (lectura unica, validacion L1 a L5 y linea Planes:; casos
    # 10 a 17 del plan). T3 retiro la guarda temporal de T2: una carpeta efectiva valida ya se aplica (casos 18 a 24, mas
    # abajo). El valor de plans_dir es entrada no confiable: nunca sale en un mensaje. ---

    F5_BAD_SET = ["a/b/c/d/e", "..", ".", "docs/../x", "/docs", "docs/", "docs//x", "Docs", "docs/Plans", "docs/plans.v2",
                  "docs plans", "a" * 32 + "/" + "b" * 32, "a" * (32 + 1), "nul", "docs/com1", "docs/lpt0", f"docs/{nm.DEVELOPER}",
                  f"{nm.PLANNER}-planes", f"docs/x-{nm.SECURITY}-y", "", "a\nb", "docs/`x`", "d\u00f3cs", "docs\\x", "docs:x",
                  "docs/plans\n", "docs/'x'", "-docs", "_docs", "docs/-x", "docs/a b", "docs/<x>", "docs/a|b", "docs/#x",
                  "\u202edocs", "x" * 65, "docs/plans/../..", "~/docs", "c:/docs"]
    F5_GOOD_SET = ["planes", "docs/planes", "a/b/c/d", f"{nm.DEVELOPER}_x", f"{nm.DEVELOPER}s", "docs/plans-v2", "x" * 32, "a1/b2_c/d-e",
                   "docs/x/y", "com10", "docs/lpt10", "nulo", "docs/plans2"]

    def f5_config(self, plans_dir, level=None, aliases=None):
        obj = {}
        if level is not None:
            obj["level"] = level
        if aliases is not None:
            obj["aliases"] = aliases
        obj["plans_dir"] = plans_dir
        return json.dumps(obj).encode("ascii")

    def f5_prepare(self, config):
        self.make_source()
        self.write_config(config)
        return snapshot(self.target), sorted(os.listdir(self.tmp))

    def f5_expect_valid(self, value, level=None):
        """Valor valido y efectivo: exit 0 en -DryRun (sin escribir nada) y real, con una sola linea Planes:."""
        before, listing = self.f5_prepare(self.f5_config(value, level=level))
        for mode in (["-DryRun"], []):
            with self.subTest(plans_dir=value[:40], mode=mode):
                code, out, err = self.run_install(*mode)
                self.assertEqual(code, 0, out + err)
                self.assertNotIn("error", err)
                self.assertIn("Planes: " + value, out.splitlines())
                self.assertEqual(len([l for l in out.splitlines() if l.startswith("Planes:")]), 1)
                if mode:
                    self.assertEqual(snapshot(self.target), before)
                    self.assertEqual(sorted(os.listdir(self.tmp)), listing)

    def f5_expect_invalid(self, value, modes=(["-DryRun"],)):
        expected = pr.validate_plans_dir(value)
        self.assertIsNotNone(expected, repr(value))
        before, listing = self.f5_prepare(self.f5_config(value))
        for mode in modes:
            with self.subTest(plans_dir=repr(value)[:40], mode=mode):
                code, out, err = self.run_install(*mode)
                self.assert_quiet_failure(code, out, err, before, listing)
                self.assertEqual(err.strip(), self.CONFIG_ERR + expected + ". No se escribio nada.")
                self.assertNotIn("Planes:", out)
                self.assertNotIn("Nivel:", out)

    def test_f5t2_case10_without_plans_dir_or_with_the_default_is_identical(self):
        # Caso 10: sin la clave y con "plans_dir": "docs/plans" dan stdout, stderr, destino y estado identicos byte a
        # byte; ninguna linea Planes: (la carpeta por defecto no es una carpeta efectiva).
        configs = (("base", b'{"level": 3}'), ("explicita", b'{"level": 3, "plans_dir": "docs/plans"}'),
                   ("sin nivel", b'{"plans_dir": "docs/plans"}'))
        for mode in (["-DryRun"], []):
            results = {}
            for name, cfg in configs:
                with self.subTest(case=name, mode=mode):
                    self.make_source(SAMPLE_LEVELS)
                    self.write_config(cfg)
                    code, out, err = self.run_install(*mode)
                    self.assertEqual(code, 0, out + err)
                    self.assertNotIn("Planes:", out)
                    tree = self.tree(self.target)
                    tree.pop(self.CONFIG)
                    results[name] = (code, out, err, tree)
                    shutil.rmtree(self.target)
            self.assertEqual(results["explicita"], results["base"])
            self.assertEqual(results["sin nivel"][0], 0)
        # con alias y nivel a la vez
        for mode in (["-DryRun"], []):
            results = []
            for cfg in ((b'{"level": 2, "aliases": {"' + nm.DEVELOPER.encode() + b'": "dev"}}'),
                        (b'{"level": 2, "aliases": {"' + nm.DEVELOPER.encode() + b'": "dev"}, "plans_dir": "docs/plans"}')):
                self.make_source(SAMPLE_LEVELS)
                self.write_config(cfg)
                code, out, err = self.run_install(*mode)
                self.assertEqual(code, 0, out + err)
                tree = self.tree(self.target)
                tree.pop(self.CONFIG)
                results.append((code, out, err, tree))
                shutil.rmtree(self.target)
            self.assertEqual(results[0], results[1])
            self.assertNotIn("Planes:", results[1][1])

    def test_f5t2_case11_plans_dir_of_an_invalid_type_exit1_in_both_modes(self):
        variants = [("null", b"null"), ("entero", b"3"), ("cero", b"0"), ("decimal", b"1.5"), ("true", b"true"),
                    ("false", b"false"), ("lista vacia", b"[]"), ("lista", b'["docs", "planes"]'),
                    ("lista de una cadena", b'["docs/planes"]'), ("lista de listas", b"[[]]"), ("objeto", b'{"a": "b"}'),
                    ("objeto vacio", b"{}")]
        for name, value in variants:
            with self.subTest(case=name):
                self.assert_config_rejected(b'{"plans_dir": ' + value + b"}", "plans_dir debe ser texto")
                shutil.rmtree(self.target)
        before, listing = self.f5_prepare(b'{"plans_dir": ["docs/planes"]}')
        code, out, err = self.run_install()
        self.assert_quiet_failure(code, out, err, before, listing)
        self.assertEqual(err.strip(), self.CONFIG_ERR + pr.MSG_TYPE + ". No se escribio nada.")

    def test_f5t2_case12_invalid_values_match_the_reference_and_never_write(self):
        for value in self.F5_BAD_SET:
            self.f5_expect_invalid(value)
            shutil.rmtree(self.target)

    def test_f5t2_case12_invalid_values_exit1_in_the_real_mode_too(self):
        for value in ("Docs", f"docs/{nm.DEVELOPER}", "nul", "", "a\nb", "docs/`x`", "d\u00f3cs", "a/b/c/d/e"):
            self.f5_expect_invalid(value, modes=([],))
            shutil.rmtree(self.target)

    def test_f5t2_case12_each_reason_is_reported_with_its_fixed_text(self):
        for value, motivo in (("Docs", pr.MSG_SHAPE), ("a/b/c/d/e", pr.MSG_SHAPE), ("x" * 65, pr.MSG_SHAPE),
                              ("a" * 32 + "/" + "b" * 32, pr.MSG_SHAPE), ("nul", pr.MSG_DEVICE),
                              ("docs/com1", pr.MSG_DEVICE), (f"docs/{nm.DEVELOPER}", pr.MSG_ROLE), (f"{nm.PLANNER}-planes", pr.MSG_ROLE)):
            with self.subTest(value=value[:20]):
                self.assert_config_rejected(self.f5_config(value), motivo, modes=(["-DryRun"],))
                shutil.rmtree(self.target)
        self.assertEqual(pr.MSG_TYPE, "plans_dir debe ser texto")

    def test_f5t2_case12_valid_values_match_the_reference(self):
        for value in self.F5_GOOD_SET:
            self.assertIsNone(pr.validate_plans_dir(value), value)
            self.f5_expect_valid(value)
            shutil.rmtree(self.target)

    def test_f5t2_case12_a_hostile_value_never_reaches_stdout_or_stderr(self):
        values = ["SECRETO-PLANES-123", "secreto-planes!", f"secreto/{nm.DEVELOPER}", "secreto/nul", "secreto/a/b/c/d",
                  "secreto\nsecreto", "secreto`x`", "SECRETO" + "x" * 60000, "secreto\u001b[31m", "\u202esecreto",
                  "secreto/" + "y" * 40, "secreto:x", "secreto\\x"]
        for value in values:
            with self.subTest(value=value[:25]):
                before, listing = self.f5_prepare(self.f5_config(value))
                code, out, err = self.run_install("-DryRun")
                self.assert_quiet_failure(code, out, err, before, listing)
                self.assertIn(self.CONFIG_ERR + "plans_dir ", err)
                for needle in ("secreto", "SECRETO", "y" * 20, "x" * 40):
                    self.assertNotIn(needle, out + err)
                self.assertLess(len(err), 500)
                shutil.rmtree(self.target)

    def test_f5t2_case13_similar_keys_are_still_unknown_keys(self):
        for key in ("plansDir", "Plans_dir", "plans", "PLANS_DIR", "plans_dir ", "plans-dir", "planes_dir"):
            with self.subTest(key=key):
                self.assert_config_rejected(json.dumps({key: "docs/planes"}).encode("ascii"),
                                            "clave desconocida: " + key + " (el instalador puede ser anterior al archivo)")
                shutil.rmtree(self.target)
        # la clave correcta junto a una parecida: sigue siendo desconocida la parecida
        self.assert_config_rejected(b'{"plans_dir": "docs/planes", "plansDir": "x"}', "clave desconocida: plansDir")

    def test_f5t2_case14_plans_dir_level_and_aliases_lines_come_in_order(self):
        files = dict(SAMPLE_LEVELS)
        files[f"agents/{nm.QA}.md"] = agent_md(nm.QA, "sonnet")
        self.make_source(files)
        self.write_config(self.f5_config("docs/planes", level=3, aliases={nm.QA: "amigo-qa", nm.DEVELOPER: "dev"}))
        for mode in (["-DryRun"], []):
            with self.subTest(mode=mode):
                code, out, err = self.run_install(*mode)
                self.assertEqual(code, 0, out + err)
                self.assertNotIn("error", err)
                lines = out.splitlines()
                self.assertTrue(lines[0].startswith("Destino: "), lines)
                self.assertEqual(lines[1:5], ["Nivel: 3 (synclayer-config.json)"]
                                 + alias_lines({nm.QA: "amigo-qa", nm.DEVELOPER: "dev"}) + ["Planes: docs/planes"])
                self.assertEqual(len([l for l in lines if l.startswith("Planes:")]), 1)
        # `Planes:` no se confunde con una fila del plan (la expresion LINE de las pruebas)
        self.assertIsNone(LINE.match("Planes: docs/planes"))
        self.assertIsNone(LINE.match("Planes: docs/plans"))

    def test_f5t2_case14_the_planes_line_follows_the_previous_level_line(self):
        self.make_source(SAMPLE_LEVELS)
        self.install_ok()
        self.write_config(self.f5_config("docs/planes", level=2))
        code, out, err = self.run_install("-DryRun")
        self.assertEqual(code, 0, out + err)
        self.assertEqual(out.splitlines()[1:4], ["Nivel: 2 (synclayer-config.json)", "Nivel anterior: 5",
                                                 "Planes: docs/planes"])

    def test_f5t2_case15_an_invalid_plans_dir_writes_and_backs_up_nothing_with_a_valid_state(self):
        self.make_source()
        self.install_ok()
        self.update_source("agents/alfa.md", b"alfa nueva\n")
        write(self.target, "agents/beta.md", b"editado a mano\n")
        self.write_config(self.f5_config(f"Docs/{nm.DEVELOPER.capitalize()}"))
        before = snapshot(self.target)
        listing = sorted(os.listdir(self.tmp))
        for mode in (["-DryRun"], [], ["-Force"]):
            with self.subTest(mode=mode):
                code, out, err = self.run_install(*mode)
                self.assert_quiet_failure(code, out, err, before, listing)
                self.assertEqual(err.strip(), self.CONFIG_ERR + pr.MSG_SHAPE + ". No se escribio nada.")
                self.assertNotIn("Respaldo", out)
                self.assertFalse([n for n in os.listdir(self.tmp) if "backup" in n or "respaldo" in n])

    def test_f5t2_case15_alias_and_plans_errors_at_once_give_a_single_error_the_alias_one(self):
        cfg = json.dumps({"aliases": {nm.DEVELOPER: "Dev"}, "plans_dir": f"Docs/{nm.DEVELOPER.capitalize()}"}).encode("ascii")
        before, listing = self.f5_prepare(cfg)
        for mode in (["-DryRun"], []):
            code, out, err = self.run_install(*mode)
            self.assert_quiet_failure(code, out, err, before, listing)
            self.assertEqual(err.strip(), self.CONFIG_ERR + f"el alias de {nm.DEVELOPER} solo admite a-z, 0-9, _ y -, empieza por "
                                          "letra y tiene hasta 64 caracteres. No se escribio nada.")
            self.assertEqual(len([l for l in err.splitlines() if l.strip()]), 1, err)
            self.assertNotIn("plans_dir", err)
        # alias valido y carpeta invalida: el error es el de la carpeta y no sale ninguna linea Alias:
        cfg = json.dumps({"aliases": {nm.DEVELOPER: "dev"}, "plans_dir": "Docs"}).encode("ascii")
        self.write_config(cfg)
        before = snapshot(self.target)
        code, out, err = self.run_install("-DryRun")
        self.assert_quiet_failure(code, out, err, before, listing)
        self.assertEqual(err.strip(), self.CONFIG_ERR + pr.MSG_SHAPE + ". No se escribio nada.")
        self.assertNotIn("Alias:", out)
        # alias invalido y carpeta valida y efectiva: el error es el del alias, no la guarda
        cfg = json.dumps({"aliases": {nm.DEVELOPER: "Dev"}, "plans_dir": "docs/planes"}).encode("ascii")
        self.write_config(cfg)
        before = snapshot(self.target)
        code, out, err = self.run_install("-DryRun")
        self.assert_quiet_failure(code, out, err, before, listing)
        self.assertIn(f"el alias de {nm.DEVELOPER}", err)
        self.assertNotIn("carpeta de planes", err)

    def test_f5t2_case16_a_repeated_plans_dir_key_in_windows_powershell_5_1_last_one_wins(self):
        # Comportamiento medido de ConvertFrom-Json de 5.1 (como con level y aliases): sin error; gana la ultima
        # aparicion. Un valor invalido anterior queda descartado; uno invalido posterior manda.
        for data, expect in ((b'{"plans_dir": "docs/uno", "plans_dir": "docs/dos"}', "Planes: docs/dos"),
                             (b'{"plans_dir": "docs/dos", "plans_dir": "docs/uno"}', "Planes: docs/uno"),
                             (b'{"plans_dir": "Docs", "plans_dir": "docs/uno"}', "Planes: docs/uno"),
                             (b'{"plans_dir": 3, "plans_dir": "docs/uno"}', "Planes: docs/uno")):
            with self.subTest(data=data):
                self.make_source()
                self.write_config(data)
                code, out, err = self.run_install("-DryRun")
                self.assertEqual(code, 0, out + err)
                self.assertNotIn("error", err)
                self.assertEqual([l for l in out.splitlines() if l.startswith("Planes:")], [expect])
                shutil.rmtree(self.target)
        # ultimo valido igual a docs/plans: sin carpeta efectiva
        self.make_source()
        self.write_config(b'{"plans_dir": "docs/uno", "plans_dir": "docs/plans"}')
        code, out, err = self.run_install("-DryRun")
        self.assertEqual(code, 0, out + err)
        self.assertNotIn("Planes:", out)
        # ultimo invalido: manda
        self.write_config(b'{"plans_dir": "docs/uno", "plans_dir": "Docs"}')
        code, out, err = self.run_install("-DryRun")
        self.assertEqual(code, 1, out + err)
        self.assertEqual(err.strip(), self.CONFIG_ERR + pr.MSG_SHAPE + ". No se escribio nada.")

    def test_f5t2_case16_the_type_key_is_rejected_anywhere_even_in_a_value_that_would_be_valid(self):
        # 5.1 descarta __type en silencio: el instalador lo rechaza antes. "a__type" pasaria L2, pero contiene __type:
        # limite documentado (la clave desconocida nombra __type, nunca el valor).
        for data in (b'{"plans_dir": {"__type": "x"}}', b'{"__type": "x", "plans_dir": "docs/planes"}',
                     b'{"plans_dir": "docs/a__type"}', b'{"plans_dir": "docs/a\\u005f\\u005ftype"}',
                     b'{"plans_dir": "docs/planes", "__t\\u0079pe": "x"}'):
            with self.subTest(data=data):
                self.assert_config_rejected(data, "clave desconocida: __type")
                shutil.rmtree(self.target)
        self.assertIsNone(pr.validate_plans_dir("docs/a__type"))

    def test_f5t2_second_read_of_the_config_is_detected_by_behaviour(self):
        # Lectura unica: tras la lectura se reescribe la configuracion; el resultado debe reflejar la PRIMERA lectura.
        path = None
        for later, why in (('{"plans_dir": "Docs"}', "invalida"), ('{}', "sin clave"), ('{"plans_dir": "docs/otra"}', "otra"),
                           ('{"plans_dir": "docs/plans"}', "la de por defecto")):
            with self.subTest(later=why):
                self.make_source()
                shutil.copyfile(SCRIPT, os.path.join(self.src, "install.ps1"))
                path = self.write_config(self.f5_config("docs/planes"))
                self.patch_script("$level = [int](Read-LevelConfig $configPath)",
                                  "[System.IO.File]::WriteAllText('%s', '%s')" % (path.replace("'", "''"), later))
                self.write_config(self.f5_config("docs/planes"))
                code, out, err = self.run_install("-DryRun")
                self.assertEqual(code, 0, out + err)
                self.assertEqual([l for l in out.splitlines() if l.startswith("Planes:")], ["Planes: docs/planes"])
                self.assertNotIn("error", err)
                shutil.rmtree(self.target)

    def test_f5t2_case17_the_config_is_never_written_backed_up_or_listed(self):
        # Bytes y mtime de synclayer-config.json iguales tras -DryRun, instalacion y -Force, con carpeta por defecto,
        # efectiva (aplicada desde T3) e invalida; no aparece en el respaldo. T4 repetira el caso con mas escenarios.
        for value in ("docs/plans", "docs/planes", "Docs"):
            with self.subTest(plans_dir=value):
                self.make_source()
                self.install_ok()
                write(self.target, "agents/alfa.md", b"editado a mano\n")
                path = self.write_config(self.f5_config(value))
                old = os.stat(path).st_mtime_ns - 5_000_000_000
                os.utime(path, ns=(old, old))
                before = snapshot(self.target)[self.CONFIG]
                backup = os.path.join(self.tmp, "respaldo-f5")
                for mode in (["-DryRun"], ["-BackupDir", backup], ["-Force", "-BackupDir", backup]):
                    self.run_install(*mode)
                    self.assertEqual(snapshot(self.target)[self.CONFIG], before)
                found = []
                for dirpath, _dirs, files in os.walk(backup):
                    found += [f for f in files if f == self.CONFIG]
                self.assertEqual(found, [])
                shutil.rmtree(self.target)
                shutil.rmtree(backup, ignore_errors=True)

    def test_f5t2_config_size_limit_with_plans_dir(self):
        head = b'{"plans_dir": "docs/plans"}'
        limit = 65536
        self.make_source()
        self.write_config(head + b" " * (limit - len(head)))
        out, err = self.install_ok("-DryRun")
        self.assertNotIn("Planes:", out)
        shutil.rmtree(self.target)
        self.assert_config_rejected(head + b" " * (limit + 1 - len(head)), "supera 65536 bytes")

    # --- Fase 5, T3: transformacion de textos y activacion de la carpeta de planes (casos 18 a 24 del plan) ---

    F5T3_MSG = "error: no se puede aplicar la carpeta de planes a "
    F5T3_THREE = (f"agents/{nm.PLANNER}.md", "rules/agentes.md", "docs/agentes.md")
    # los tres textos del repositorio real mas el desarrollador, que PLANS_SAMPLE tambien hace nombrar la carpeta
    F5T3_FOUR = F5T3_THREE + (f"agents/{nm.DEVELOPER}.md",)
    F5T3_RX = re.compile(rb"(?<![A-Za-z0-9_./-])docs/plans/")

    def f5t3_source(self, files=None, crlf=False):
        files = PLANS_SAMPLE if files is None else files
        self.make_source(files, crlf=crlf)
        return files

    def f5t3_config(self, plans=None, level=None, aliases=None):
        obj = {}
        if level is not None:
            obj["level"] = level
        if aliases is not None:
            obj["aliases"] = aliases
        if plans is not None:
            obj["plans_dir"] = plans
        return self.write_config(json.dumps(obj).encode("ascii"))

    def assert_plans_installed(self, files, plans_dir, level=5, aliases=None):
        """Cada archivo del destino es, byte a byte, el de la referencia (plans_ref.expected_bytes: alias, carpeta y
        nivel); el estado es el de la referencia (esquema 3 si algun destino difiere del rol, si no el esquema 2) y
        `written` es el hash de lo escrito."""
        table = {} if aliases is None else aliases
        hashes, dests = {}, {}
        for rel, data in files.items():
            want = pr.expected_bytes(rel, data, level, table, plans_dir)
            dest = ar.dest_for(rel, table)
            self.assertEqual(read(self.target, dest), want, rel)
            hashes[rel] = bm.canonical_sha256(want)
            dests[rel] = dest
        manifest = read(self.src, "install-manifest.json")
        if any(d != r for r, d in dests.items()):
            want_state = ar.state_for3(manifest, hashes, level, dests)
        else:
            want_state = lr.state_for(manifest, hashes, level)
        self.assertEqual(read(self.target, self.STATE), want_state)

    def test_f5t3_case18_clean_install_with_a_folder_matches_the_reference(self):
        for value in (PLANS_DIR, "planes", "a/b/c/d", "docs/plans-v2", "x" * 32, "x/docs/plans", "docs/plans2"):
            with self.subTest(plans_dir=value[:20]):
                shutil.rmtree(self.target, ignore_errors=True)
                files = self.f5t3_source()
                self.f5t3_config(value)
                out, err = self.install_ok()
                self.assertEqual(err.strip().count("aviso:"), 1, err)
                self.assertNotIn("error", err)
                self.assert_plans_installed(files, value)
                self.assertIn("Planes: " + value, out.splitlines())
                self.assertIn(b'"schema": 2', read(self.target, self.STATE))
                self.assertNotIn(b'"dest"', read(self.target, self.STATE))
                for rel in self.F5T3_THREE:
                    data = read(self.target, rel)
                    self.assertIsNone(self.F5T3_RX.search(data), rel)
                    self.assertIn(value.encode("ascii") + b"/", data, rel)
                planner = read(self.target, f"agents/{nm.PLANNER}.md")
                for kept in (b"mydocs/plans/x.md", b"x/docs/plans/y.md", b".docs/plans/z.md", b"docs/plans sin barra"):
                    self.assertIn(kept, planner)
                self.assertIn(("`%s/AAAA-MM-DD-<tema>.md`" % value).encode("ascii"), planner)
                self.assertIn(("(%s/z.md)" % value).encode("ascii"), planner)
                self.assertIn(("«%s/x.md»" % value).encode("utf-8"), read(self.target, "rules/agentes.md"))
                self.assertEqual(self.leftover_temps(), [])

    def test_f5t3_case19_only_the_lines_with_the_literal_change_and_the_hook_keeps_its_hash(self):
        files = self.f5t3_source()
        self.f5t3_config(PLANS_DIR)
        self.install_ok()
        changed = {}
        for rel, data in files.items():
            src = data.replace(b"\r\n", b"\n").split(b"\n")
            got = read(self.target, rel).split(b"\n")
            self.assertEqual(len(src), len(got), rel)
            changed[rel] = 0
            for a, b in zip(src, got):
                if a != b:
                    changed[rel] += 1
                    self.assertIsNotNone(self.F5T3_RX.search(a), (rel, a))
                    self.assertEqual(b, self.F5T3_RX.sub(PLANS_DIR.encode("ascii") + b"/", a), rel)
            if rel.startswith("agents/") and rel != "agents/alfa.md":
                # frontmatter (hasta el cierre, incluido) byte a byte, con el bloque hooks: del agente de pruebas
                close = src.index(b"---", 1)
                self.assertEqual(got[:close + 1], src[:close + 1], rel)
        self.assertEqual({k: v for k, v in changed.items() if v},
                         {f"agents/{nm.PLANNER}.md": 4, f"agents/{nm.DEVELOPER}.md": 1, "rules/agentes.md": 1, "docs/agentes.md": 1})
        self.assertEqual(read(self.target, "agents/alfa.md"), files["agents/alfa.md"])
        self.assertEqual(read(self.target, "hooks/agent_guard.py"), files["hooks/agent_guard.py"])
        state = json.loads(read(self.target, self.STATE))
        by_path = {f["path"]: f for f in state["files"]}
        self.assertEqual(by_path["hooks/agent_guard.py"]["written"], by_path["hooks/agent_guard.py"]["sha256"])
        self.assertEqual(by_path["agents/alfa.md"]["written"], by_path["agents/alfa.md"]["sha256"])
        self.assertEqual(by_path[f"agents/{nm.QA}.md"]["written"], by_path[f"agents/{nm.QA}.md"]["sha256"])
        for rel in self.F5T3_THREE + (f"agents/{nm.DEVELOPER}.md",):
            self.assertNotEqual(by_path[rel]["written"], by_path[rel]["sha256"], rel)
            self.assertEqual(by_path[rel]["written"], bm.canonical_sha256(read(self.target, rel)), rel)

    def test_f5t3_case20_the_transformation_only_runs_with_an_effective_folder(self):
        marker = "[Console]::Out.WriteLine('PLANES-LLAMADO ' + $Kind)"
        self.f5t3_source()
        self.patch_script("function ConvertTo-PlansBytes", marker)
        configs = ((None, 0), (b"{}", 0), (b'{"level": 3}', 0), (b'{"plans_dir": "docs/plans"}', 0),
                   (b'{"level": 3, "plans_dir": "docs/plans"}', 0), (self.alias_config(ALIAS_FOUR), 0),
                   ((b'{"aliases": {"' + nm.DEVELOPER.encode() + b'": "' + nm.DEVELOPER.encode() + b'"}, "plans_dir": "docs/plans"}'), 0),
                   (self.f5_config(PLANS_DIR), 6), (self.f5_config("planes", level=3), 6),
                   (self.f5_config(PLANS_DIR, aliases=ALIAS_FOUR), 6),
                   (self.f5_config(PLANS_DIR, level=2, aliases={nm.DEVELOPER: nm.DEVELOPER}), 6))
        for config, calls in configs:
            with self.subTest(config=config):
                shutil.rmtree(self.target, ignore_errors=True)
                if config is not None:
                    self.write_config(config)
                for mode in (["-DryRun"], []):
                    code, out, err = self.run_install(*mode)
                    self.assertEqual(code, 0, out + err)
                    called = [l for l in out.splitlines() if l.startswith("PLANES-LLAMADO")]
                    self.assertEqual(len(called), calls)
                    if calls:
                        self.assertEqual(sorted(l.split()[1] for l in called), ["agent"] * 4 + ["text"] * 2)

    def f5t3_defects(self):
        """Variantes defectuosas del agente planificador y del de pruebas: ruta del archivo y texto."""
        planner = PLANS_SAMPLE[f"agents/{nm.PLANNER}.md"].decode("utf-8")
        qa = PLANS_SAMPLE[f"agents/{nm.QA}.md"].decode("utf-8")
        return {
            "literal en description": (f"agents/{nm.PLANNER}.md", planner.replace(
                f"description: Plans the work and hands it to {nm.DEVELOPER.upper()}.", "description: Guarda en docs/plans/ y entrega")),
            "literal en tools": (f"agents/{nm.PLANNER}.md", planner.replace("tools: Read, Grep", "tools: Read, docs/plans/x")),
            "literal en hooks": (f"agents/{nm.QA}.md", qa.replace('"python guard.py"', '"python docs/plans/g.py"')),
            "sin cierre": (f"agents/{nm.PLANNER}.md", planner.replace("color: blue\n---\n", "color: blue\n")),
            "primera linea no es ---": (f"agents/{nm.PLANNER}.md", planner[4:]),
            "sin frontmatter": (f"agents/{nm.PLANNER}.md", f"Eres {nm.PLANNER} y usas docs/plans/\n"),
        }

    def test_f5t3_case21_defective_origin_with_an_effective_folder_exit1_in_both_modes(self):
        for label, (rel, text) in self.f5t3_defects().items():
            with self.subTest(defect=label):
                files = dict(PLANS_SAMPLE)
                files[rel] = text.encode("utf-8")
                with self.assertRaises(ValueError):
                    pr.transform_agent(files[rel], PLANS_DIR)
                self.f5t3_source(files)
                self.f5t3_config(PLANS_DIR)
                before = snapshot(self.target)
                listing = sorted(os.listdir(self.tmp))
                for mode in (["-DryRun"], []):
                    code, out, err = self.run_install(*mode)
                    self.assert_quiet_failure(code, out, err, before, listing)
                    self.assertTrue(err.startswith(self.F5T3_MSG + rel + ": "), err)
                    self.assertTrue(err.strip().endswith(". No se escribio nada."), err)
                    self.assertNotIn(PLANS_DIR, err)
                    if label.startswith("literal en"):
                        # el motivo es el propio (no solo la autocomprobacion): no se reescribe description:, tools: ni hooks:
                        self.assertIn(": referencia a la carpeta de planes en el frontmatter. No se escribio nada.", err)
                shutil.rmtree(self.target)
                # control: el mismo origen instala sin plans_dir, y con la carpeta por defecto
                for cfg in (None, b"{}", b'{"plans_dir": "docs/plans"}'):
                    self.f5t3_source(files)
                    if cfg is not None:
                        self.write_config(cfg)
                    out, err = self.install_ok()
                    self.assertNotIn("error", err)
                    for r, data in files.items():
                        self.assertEqual(read(self.target, r), data.replace(b"\r\n", b"\n"), r)
                    shutil.rmtree(self.target)

    def test_f5t3_case21_a_defect_in_a_file_that_does_not_name_the_folder_also_stops(self):
        # Con carpeta efectiva los nueve agentes pasan por la transformacion: un agente sin cierre aunque no nombre la
        # carpeta detiene la instalacion y el mensaje nombra su ruta.
        files = dict(PLANS_SAMPLE)
        files[f"agents/{nm.WRITER}.md"] = files[f"agents/{nm.WRITER}.md"].replace(b"color: blue\n---\n", b"color: blue\n")
        self.f5t3_source(files)
        self.f5t3_config(PLANS_DIR)
        for mode in (["-DryRun"], []):
            code, out, err = self.run_install(*mode)
            self.assertEqual(code, 1, out + err)
            self.assertTrue(err.startswith(self.F5T3_MSG + f"agents/{nm.WRITER}.md: "), err)
            self.assertEqual(os.listdir(self.target), [self.CONFIG])

    def test_f5t3_case22_self_check_catches_a_corrupted_result_in_both_modes(self):
        variants = {
            "ultimo caracter": "$plansResult[$plansResult.Length - 2] = 88",
            "carpeta": "$plansResult = $latin1.GetBytes($latin1.GetString($plansResult).Replace('docs/planes/', 'docs/planex/'))",
            "hooks": "$plansResult = $latin1.GetBytes($latin1.GetString($plansResult).Replace('hooks:', 'hookz:'))",
            "lineas": "$plansResult = $latin1.GetBytes($latin1.GetString($plansResult).Replace('Guarda', 'x' + [char]10 + 'Guarda'))",
            "frontmatter": f"$plansResult = $latin1.GetBytes($latin1.GetString($plansResult).Replace('name: {nm.DEVELOPER}', 'name: {nm.DEVELOPER[:-1]}x'))",
            "description": "$plansResult = $latin1.GetBytes($latin1.GetString($plansResult).Replace('description: Runs', 'description: Rans'))",
            "texto extra": f"$plansResult = $latin1.GetBytes($latin1.GetString($plansResult).Replace('Eres {nm.PLANNER.upper()}', 'Eres {nm.PLANNER.upper()}!'))",
            "carpeta de mas": f"$plansResult = $latin1.GetBytes($latin1.GetString($plansResult).Replace('Eres {nm.PLANNER.upper()}', 'Eres docs/planes/ {nm.PLANNER.upper()}'))",
        }
        for label, code_line in variants.items():
            with self.subTest(variant=label):
                self.f5t3_source()
                self.patch_script("$plansResult = $latin1.GetBytes(", code_line)
                self.f5t3_config(PLANS_DIR)
                before = snapshot(self.target)
                listing = sorted(os.listdir(self.tmp))
                for mode in (["-DryRun"], []):
                    code, out, err = self.run_install(*mode)
                    self.assert_quiet_failure(code, out, err, before, listing)
                    self.assertIn("autocomprobacion", err)
                    self.assertTrue(err.startswith(self.F5T3_MSG), err)
                    self.assertTrue(err.strip().endswith(". No se escribio nada."), err)
                shutil.rmtree(self.target)
                shutil.copyfile(SCRIPT, os.path.join(self.src, "install.ps1"))

    def test_f5t3_case22_self_check_also_covers_the_texts_without_frontmatter(self):
        files = {k: v for k, v in PLANS_SAMPLE.items() if k.startswith(("rules", "docs", "hooks"))}
        self.f5t3_source(files)
        self.patch_script("$plansResult = $latin1.GetBytes(", "$plansResult[$plansResult.Length - 2] = 88")
        self.f5t3_config(PLANS_DIR)
        before = snapshot(self.target)
        listing = sorted(os.listdir(self.tmp))
        code, out, err = self.run_install("-DryRun")
        self.assert_quiet_failure(code, out, err, before, listing)
        self.assertIn("autocomprobacion", err)
        self.assertTrue(err.startswith(self.F5T3_MSG), err)

    def test_f5t3_function_rejects_an_invalid_folder_by_itself_without_echoing_it(self):
        # Defensa en profundidad: aunque la validacion de la configuracion fallara, la funcion pura vuelve a validar. Se
        # simula inyectando un valor invalido tras la lectura de la configuracion.
        for bad in (f"Docs/{nm.DEVELOPER.capitalize()}", "docs/../x", "a/b/c/d/e", "docs plans"):
            with self.subTest(bad=bad):
                self.f5t3_source()
                self.patch_script("$aliasEffective = Get-AliasEffective $script:ConfigAliasPairs",
                                  "$plansEffective = '%s'" % bad)
                self.f5t3_config(PLANS_DIR)
                before = snapshot(self.target)
                listing = sorted(os.listdir(self.tmp))
                for mode in (["-DryRun"], []):
                    code, out, err = self.run_install(*mode)
                    self.assert_quiet_failure(code, out, err, before, listing)
                    self.assertTrue(err.startswith(self.F5T3_MSG), err)
                    self.assertIn(": la carpeta de planes no es valida. No se escribio nada.", err)
                    self.assertNotIn(bad, out + err)
                shutil.rmtree(self.target)
                shutil.copyfile(SCRIPT, os.path.join(self.src, "install.ps1"))

    def test_f5t3_case23_crlf_and_high_bytes_give_the_same_result_as_lf(self):
        results = {}
        for crlf in (False, True):
            shutil.rmtree(self.target, ignore_errors=True)
            files = self.f5t3_source(crlf=crlf)
            self.f5t3_config(PLANS_DIR, aliases=ALIAS_FOUR)
            self.install_ok()
            results[crlf] = self.f4_tree(self.target)
            self.assert_plans_installed(files, PLANS_DIR, aliases=ALIAS_FOUR)
        self.assertEqual(results[False], results[True])
        for rel, data in results[True].items():
            self.assertNotIn(b"\r", data, rel)
            data.decode("utf-8")
        rules = results[True]["rules/agentes.md"].decode("utf-8")
        self.assertIn("«%s/x.md»" % PLANS_DIR, rules)
        self.assertEqual(rules.count("é"), PLANS_SAMPLE["rules/agentes.md"].decode("utf-8").count("é"))

    def test_f5t3_case24_verification_texts_and_exit4_with_the_right_text(self):
        files = self.f4t6_nine_sample()
        table = dict(self.ALIAS_NINE)
        rows = ((5, {}, PLANS_DIR, "lo esperado para el nivel 5 y la carpeta de planes"),
                (3, {}, PLANS_DIR, "lo esperado para el nivel 3 y la carpeta de planes"),
                (3, table, PLANS_DIR, "lo esperado para el nivel 3, los alias y la carpeta de planes"),
                (5, table, PLANS_DIR, "lo esperado para el nivel 5, los alias y la carpeta de planes"),
                (5, table, None, "lo esperado para el nivel 5 y los alias"),
                # sin carpeta efectiva (ausente o la de por defecto): los textos de hoy
                (5, {}, "docs/plans", "el manifiesto"), (3, {nm.DEVELOPER: nm.DEVELOPER}, "docs/plans", "lo esperado para el nivel 3"),
                (5, {}, None, "el manifiesto"))
        for level, aliases, plans, what in rows:
            with self.subTest(level=level, aliases=len(aliases), plans=plans, what=what):
                for step in ("ok", "paso7"):
                    shutil.rmtree(self.target, ignore_errors=True)
                    self.f5t3_source(files)
                    self.f5t3_config(plans, level=level, aliases=aliases)
                    try:
                        if step == "paso7":
                            self.patch_script("Write-Atomic $dest $outBytes[$rel] $existing", "$outBytes[$rel] = [byte[]]@(88)",
                                              before=True)
                            code, out, err = self.run_install()
                            self.assertEqual(code, 4, out + err)
                            self.assertIn("el hash del archivo escrito no coincide con %s\n" % what,
                                          err.replace("\r\n", "\n") + "\n")
                        else:
                            out, err = self.install_ok()
                            self.assertIn("Verificado: %d archivo(s) escritos coinciden con %s." % (len(files), what), out.splitlines())
                    finally:
                        shutil.copyfile(SCRIPT, os.path.join(self.src, "install.ps1"))

    def test_f5t3_case24_post_verification_with_a_folder_exit4(self):
        self.f5t3_source()
        victim = os.path.join(self.target, "agents", f"{nm.PLANNER}.md").replace("'", "''")
        self.patch_script("# Paso 8:", "[System.IO.File]::AppendAllText('%s', 'x')" % victim)
        self.f5t3_config(PLANS_DIR)
        code, out, err = self.run_install()
        self.assertEqual(code, 4, out + err)
        self.assertIn("la verificacion posterior fallo", err)
        failed = [l.strip() for l in err.split("la verificacion posterior fallo:", 1)[1].splitlines() if l.strip()]
        self.assertEqual(failed[:1], [f"agents/{nm.PLANNER}.md"])
        self.assertFalse(os.path.exists(os.path.join(self.target, self.STATE)))
        self.assertNotIn("Verificado", out)

    def test_f5t3_folder_alias_and_level_together_match_the_reference(self):
        for level in (1, 2, 3, 4, 5):
            with self.subTest(level=level):
                shutil.rmtree(self.target, ignore_errors=True)
                files = self.f5t3_source()
                self.f5t3_config(PLANS_DIR, level=level, aliases=ALIAS_FOUR)
                out, err = self.install_ok()
                self.assert_plans_installed(files, PLANS_DIR, level=level, aliases=ALIAS_FOUR)
                planner = read(self.target, "agents/mapa.md").decode("utf-8")
                self.assertIn("\nname: mapa\n", planner)
                self.assertIn("`%s/AAAA-MM-DD-<tema>.md`" % PLANS_DIR, planner)
                self.assertFalse(os.path.exists(os.path.join(self.target, "agents", f"{nm.PLANNER}.md")))
                lines = out.splitlines()
                self.assertEqual(lines[2:7], alias_lines(ALIAS_FOUR) + ["Planes: " + PLANS_DIR])
                self.assertIn("Verificado: 8 archivo(s) escritos coinciden con lo esperado para el nivel %d, los alias y la "
                              "carpeta de planes." % level, lines)

    def test_f5t3_real_repository_nine_aliases_level_3_and_a_folder(self):
        files = self.f4t6_repo_files()
        table = dict(self.ALIAS_NINE)
        self.f5t3_source(files)
        shutil.copyfile(os.path.join(ROOT, "install-manifest.json"), os.path.join(self.src, "install-manifest.json"))
        self.f5t3_config(PLANS_DIR, level=3, aliases=table)
        out, err = self.install_ok()
        self.assertNotIn("error", err)
        self.assert_plans_installed(files, PLANS_DIR, level=3, aliases=table)
        tree = self.f4_tree(self.target)
        tree.pop(self.CONFIG)
        self.assertEqual(len(tree), mr.INSTALLED_TREE, sorted(tree))
        manifest = json.loads(read(self.src, "install-manifest.json"))
        hook_sha = {f["path"]: f["sha256"] for f in manifest["files"]}["hooks/agent_guard.py"]
        self.assertEqual(bm.canonical_sha256(tree["hooks/agent_guard.py"]), hook_sha)
        hits = 0
        for rel, data in tree.items():
            self.assertIsNone(self.F5T3_RX.search(data), rel)
            hits += data.count((PLANS_DIR + "/").encode("ascii"))
        self.assertEqual(hits, 3)
        for rel in self.F5T3_THREE:
            dest = ar.dest_for(rel, table)
            self.assertEqual(tree[dest].count((PLANS_DIR + "/").encode("ascii")), 1, rel)
        for role in self.F4T6_HOOKED_REAL:
            src = files["agents/%s.md" % role].decode("utf-8").replace("\r\n", "\n").split("\n")
            dst = tree["agents/%s.md" % table[role]].decode("utf-8").split("\n")
            close = src.index("---", 1)
            dclose = dst.index("---", 1)
            self.assertEqual(dclose, close + self.f4t6_close_shift(3, role, src, close), role)
            hooks = [i for i in range(1, close) if src[i].startswith("hooks:")]
            dhooks = [i for i in range(1, dclose) if dst[i].startswith("hooks:")]
            self.assertTrue(hooks, role)
            self.assertEqual(dst[dhooks[0]:dclose], src[hooks[0]:close], role)
        self.assertIn("Verificado: %d archivo(s) escritos coinciden con lo esperado para el nivel 3, los alias y la "
                      "carpeta de planes." % mr.MANAGED_FILES, out.splitlines())

    def test_f5t3_dryrun_with_a_folder_lists_the_line_and_writes_nothing(self):
        files = self.f5t3_source()
        self.f5t3_config(PLANS_DIR)
        before = snapshot(self.target)
        listing = sorted(os.listdir(self.tmp))
        code, out, err = self.run_install("-DryRun")
        self.assertEqual(code, 0, out + err)
        self.assertEqual(snapshot(self.target), before)
        self.assertEqual(sorted(os.listdir(self.tmp)), listing)
        lines = out.splitlines()
        self.assertEqual([l for l in lines if l.startswith("Planes:")], ["Planes: " + PLANS_DIR])
        self.assertIn("Resumen: NUEVO=%d IGUAL=0 ACTUALIZAR=0 MODIFICADO=0 HUERFANO=0" % len(files), lines)
        self.assertNotIn("Copiado", out)
        self.assertNotIn("Verificado", out)
        code2, out2, err2 = self.run_install()
        self.assertEqual(code2, 0, out2 + err2)
        plan = lambda text: [l for l in text.split("\nCopiado:", 1)[0].splitlines() if not l.startswith("Modo:")]
        self.assertEqual(plan(out), plan(out2))

    def test_f5t3_classification_folder_added_changed_and_removed(self):
        files = self.f5t3_source()
        self.install_ok()
        others = sorted(set(files) - set(self.F5T3_FOUR))
        # K1: carpeta nueva sobre una instalacion intacta
        self.f5t3_config(PLANS_DIR)
        code, out, err = self.run_install("-DryRun")
        self.assertEqual(code, 0, out + err)
        rows = self.states(out)
        self.assertEqual({r: rows[r] for r in self.F5T3_FOUR}, {r: "ACTUALIZAR" for r in self.F5T3_FOUR})
        self.assertEqual({r: rows[r] for r in others}, {r: "IGUAL" for r in others})
        self.assertIn("Resumen: NUEVO=0 IGUAL=%d ACTUALIZAR=4 MODIFICADO=0 HUERFANO=0" % len(others), out.splitlines())
        old_state = read(self.target, self.STATE)
        backup = os.path.join(self.tmp, "respaldo-k1")
        out, err = self.install_ok("-BackupDir", backup)
        self.assertEqual({r: self.states(out)[r] for r in self.F5T3_FOUR}, {r: "ACTUALIZAR" for r in self.F5T3_FOUR})
        for rel in self.F5T3_FOUR:
            self.assertEqual(read(backup, rel), files[rel].replace(b"\r\n", b"\n"), rel)
        self.assertEqual(read(backup, self.STATE), old_state)
        self.assert_plans_installed(files, PLANS_DIR)
        # K6: reinstalar igual no cambia nada
        before = snapshot(self.target)
        again = os.path.join(self.tmp, "respaldo-k6")
        out, err = self.install_ok("-BackupDir", again)
        self.assertEqual(set(self.states(out).values()), {"IGUAL"})
        self.assertEqual(snapshot(self.target), before)
        self.assertFalse(os.path.exists(again))
        # K2: otra carpeta
        self.f5t3_config("planes")
        backup = os.path.join(self.tmp, "respaldo-k2")
        out, err = self.install_ok("-BackupDir", backup)
        self.assertEqual({r: self.states(out)[r] for r in self.F5T3_FOUR}, {r: "ACTUALIZAR" for r in self.F5T3_FOUR})
        self.assertIn("HUERFANO=0", out)
        self.assert_plans_installed(files, "planes")
        # K3: carpeta quitada y puesta a la de por defecto: vuelve a los bytes del origen
        for cfg in (b"{}", b'{"plans_dir": "docs/plans"}'):
            self.f5t3_config("planes")
            self.install_ok()
            self.write_config(cfg)
            backup = os.path.join(self.tmp, "respaldo-k3-%d" % len(cfg))
            out, err = self.install_ok("-BackupDir", backup)
            self.assertEqual({r: self.states(out)[r] for r in self.F5T3_FOUR}, {r: "ACTUALIZAR" for r in self.F5T3_FOUR})
            self.assertNotIn("Planes:", out)
            self.assert_plans_installed(files, None)
            for rel, data in files.items():
                self.assertEqual(read(self.target, rel), data.replace(b"\r\n", b"\n"), rel)

    def test_f5t3_classification_hand_edit_and_missing_state(self):
        files = self.f5t3_source()
        self.f5t3_config(PLANS_DIR)
        self.install_ok()
        # K4: edicion a mano de uno de los tres: MODIFICADO, exit 3; con -Force, respaldo y sobrescritura
        write(self.target, "docs/agentes.md", b"editado a mano\n")
        for mode in (["-DryRun"], []):
            code, out, err = self.run_install(*mode)
            self.assertEqual(code, 3, out + err)
            self.assertEqual(self.states(out)["docs/agentes.md"], "MODIFICADO")
        self.assertEqual(read(self.target, "docs/agentes.md"), b"editado a mano\n")
        backup = os.path.join(self.tmp, "respaldo-k4")
        out, err = self.install_ok("-Force", "-BackupDir", backup)
        self.assertEqual(read(backup, "docs/agentes.md"), b"editado a mano\n")
        self.assert_plans_installed(files, PLANS_DIR)
        # K5: sin estado, con la carpeta ya instalada: IGUAL con los bytes esperados, nunca ACTUALIZAR
        os.remove(os.path.join(self.target, self.STATE))
        out, err = self.install_ok()
        self.assertEqual(set(self.states(out).values()), {"IGUAL"})
        self.assert_plans_installed(files, PLANS_DIR)
        os.remove(os.path.join(self.target, self.STATE))
        write(self.target, "rules/agentes.md", files["rules/agentes.md"])
        code, out, err = self.run_install("-DryRun")
        self.assertEqual(code, 3, out + err)
        self.assertEqual(self.states(out)["rules/agentes.md"], "MODIFICADO")
        self.assertNotIn("ACTUALIZAR", set(self.states(out).values()))

    def test_f5t3_an_alias_change_with_a_folder_reports_the_orphan(self):
        files = self.f5t3_source()
        self.f5t3_config(PLANS_DIR, aliases=ALIAS_ONE)
        self.install_ok()
        self.f5t3_config(PLANS_DIR, aliases={nm.WRITER: "redactor"})
        code, out, err = self.run_install("-DryRun")
        self.assertEqual(code, 0, out + err)
        rows = self.states(out)
        self.assertEqual(rows["agents/amigo-qa.md"], "HUERFANO")
        self.assertEqual(rows[f"agents/{nm.QA}.md"], "NUEVO")
        self.assertEqual(rows["agents/redactor.md"], "NUEVO")
        self.assertNotIn("MODIFICADO", rows.values())
        out, err = self.install_ok()
        self.assert_plans_installed(files, PLANS_DIR, aliases={nm.WRITER: "redactor"})
        self.assertTrue(os.path.exists(os.path.join(self.target, "agents", "amigo-qa.md")))

    # --- Fase 5, T4: carpeta con alias y niveles, repositorio real y cambios (casos 17 y 25 a 29 del plan) ---
    #
    # Lo que T3 ya cubria (no se repite aqui), por prueba:
    #   caso 25 (bytes = referencia, niveles 1 a 5, name: con el alias, texto de verificacion) ... test_f5t3_folder_alias_and_level_together_match_the_reference
    #   caso 26 (13 archivos, once textos = referencia, hook con su hash, hooks: intactos, tres literales) ... test_f5t3_real_repository_nine_aliases_level_3_and_a_folder
    #   caso 27 (Planes: y nada escrito, sobre destino vacio) ... test_f5t3_dryrun_with_a_folder_lists_the_line_and_writes_nothing
    #   caso 28 (K1 a K3 con PLANS_SAMPLE sin alias ni nivel) ... test_f5t3_classification_folder_added_changed_and_removed
    #   caso 29 (K4 con -Force, K5 sin estado, K6 reinstalar igual, sin alias) ... test_f5t3_classification_hand_edit_and_missing_state
    #   caso 17 con la carpeta sola ... test_f5t2_case17_the_config_is_never_written_backed_up_or_listed
    # Aqui se anade lo que faltaba: model:/effort:/Ajuste: de la celda del ROL con carpeta y alias; ausencia de residuo de
    # roles y conmutacion de ordenes con el repositorio real en los niveles 5 y 3; -DryRun sobre una instalacion existente;
    # K1 a K3 con alias y nivel (estado esquema 3, `written`, respaldo, sin huerfanos) y con el repositorio real; K4 con las
    # frases del exit 3; K5 con estado ilegible; K6 con alias; huerfanos por quitar los alias con carpeta; el caso 17 con
    # alias, nivel y carpeta.

    def f5t4_repo(self):
        """Repositorio real (todos los archivos gestionados) como origen, con el manifiesto del repositorio."""
        files = self.f4t6_repo_files()
        self.f5t3_source(files)
        shutil.copyfile(os.path.join(ROOT, "install-manifest.json"), os.path.join(self.src, "install-manifest.json"))
        return files

    def f5t4_state_by_path(self):
        return {f["path"]: f for f in json.loads(read(self.target, self.STATE))["files"]}

    def f5t4_split(self, files, table):
        """(destinos de los cuatro archivos que nombran la carpeta, destinos de los demas) en PLANS_SAMPLE."""
        dests = {rel: ar.dest_for(rel, table) for rel in files}
        four = tuple(dests[r] for r in self.F5T3_FOUR)
        return four, sorted(set(dests.values()) - set(four))

    def test_f5t4_case25_role_cell_model_effort_and_ajuste_with_a_folder_and_aliases(self):
        table = ALIAS_FOUR
        for level in (1, 2, 3, 4, 5):
            with self.subTest(level=level):
                shutil.rmtree(self.target, ignore_errors=True)
                files = self.f5t3_source()
                self.f5t3_config(PLANS_DIR, level=level, aliases=table)
                out, err = self.install_ok()
                self.assert_plans_installed(files, PLANS_DIR, level=level, aliases=table)
                ajustes = [l for l in out.splitlines() if l.startswith("Ajuste:")]
                for role, alias in table.items():
                    front = read(self.target, "agents/%s.md" % alias).decode("utf-8").split("\n---\n")[0]
                    self.assertEqual(front.count("\nname: %s\n" % alias), 1, role)
                    self.assertNotIn("\nname: %s\n" % role, front)
                    self.assertFalse(os.path.exists(os.path.join(self.target, "agents", role + ".md")), role)
                    self.assertFalse([l for l in ajustes if l.startswith("Ajuste: agents/%s.md " % role)], role)
                    if level == 5:
                        self.assertEqual(front.count("\nmodel: sonnet\n"), 1, role)
                        self.assertNotIn("\neffort:", front)
                        continue
                    # la celda es la del ROL, no la del alias, y Ajuste: lleva la ruta de destino
                    model, effort = self.f4t6_cell(level, role)
                    self.assertEqual(front.count("\nmodel: %s\n" % model), 1, (level, role))
                    if effort != "-":
                        self.assertEqual(front.count("\neffort: %s\n" % effort), 1, (level, role))
                    else:
                        self.assertNotIn("\neffort:", front)
                    self.assertIn("Ajuste: agents/%s.md  model: %s  effort: %s" % (alias, model, effort), ajustes)
                self.assertEqual(len(ajustes), 0 if level == 5 else len(table))
                # el hook y el agente fuera de los nueve no se tocan; el hooks: del agente de pruebas (alias amigo-qa) queda intacto
                self.assertEqual(read(self.target, "agents/alfa.md"), files["agents/alfa.md"])
                self.assertIn(("\n".join(QA_HOOKS) + "\n").encode("ascii"), read(self.target, "agents/amigo-qa.md"))

    def test_f5t4_case26_real_repository_no_role_residue_and_every_order_levels_5_and_3(self):
        files = self.f4t6_repo_files()
        # la conmutacion de ordenes solo vale mientras el inventario de formas <segmento>/plans/ pase (3.1.4)
        self.assertEqual(pr.segment_problems(files), [])
        table = dict(self.ALIAS_NINE)
        texts = ["agents/%s.md" % r for r in ar.roles()] + ["rules/agentes.md", "docs/agentes.md"]
        orders = [("alias", "plans", "level"), ("plans", "alias", "level"), ("level", "alias", "plans"),
                  ("alias", "level", "plans"), ("plans", "level", "alias"), ("level", "plans", "alias")]
        for level, folder in ((5, "a/b/c/d"), (3, PLANS_DIR)):
            with self.subTest(level=level, folder=folder):
                shutil.rmtree(self.target, ignore_errors=True)
                self.f5t4_repo()
                self.f5t3_config(folder, level=level, aliases=table)
                out, err = self.install_ok()
                self.assertNotIn("error", err)
                self.assert_plans_installed(files, folder, level=level, aliases=table)
                tree = self.f4_tree(self.target)
                tree.pop(self.CONFIG)
                self.assertEqual(len(tree), mr.INSTALLED_TREE, sorted(tree))
                for rel, data in files.items():
                    dest = ar.dest_for(rel, table)
                    for order in orders:
                        self.assertEqual(tree[dest], pr.expected_bytes(rel, data, level, table, folder, order=order),
                                         (rel, order))
                hits = 0
                for rel, data in tree.items():
                    self.assertIsNone(self.F5T3_RX.search(data), rel)
                    hits += data.count((folder + "/").encode("ascii"))
                self.assertEqual(hits, 3)
                # ningun nombre de rol en los once textos salvo las subcadenas conocidas
                for rel in texts:
                    text = tree[ar.dest_for(rel, table)].decode("utf-8")
                    for role in ar.roles():
                        self.assertFalse(role in text.lower(), (rel, role))
                # los seis agentes con guarda: bloque hooks: intacto; los que el nivel no toca (revisor, seguridad y depurador): frontmatter igual salvo
                # name: y description:
                for role in self.F4T6_HOOKED_REAL:
                    src = files["agents/%s.md" % role].decode("utf-8").replace("\r\n", "\n").split("\n")
                    dst = tree["agents/%s.md" % table[role]].decode("utf-8").split("\n")
                    close = src.index("---", 1)
                    dclose = dst.index("---", 1)
                    self.assertEqual(dclose, close + self.f4t6_close_shift(level, role, src, close), (role, level))
                    hooks = [i for i in range(1, close) if src[i].startswith("hooks:")]
                    dhooks = [i for i in range(1, dclose) if dst[i].startswith("hooks:")]
                    self.assertTrue(hooks, role)
                    # con nivel 3 el agente por nivel puede ganar o perder la linea effort: (el cierre del frontmatter se mueve): el bloque
                    # hooks: va hasta el cierre y debe quedar igual byte a byte
                    self.assertEqual(dst[dhooks[0]:dclose], src[hooks[0]:close], role)
                    if role not in nm.LEVEL_ROLES:
                        for i in range(1, close):
                            if not src[i].startswith(("name:", "description:")):
                                self.assertEqual(dst[i], src[i], (role, i))
                self.assertEqual(tree["hooks/agent_guard.py"], files["hooks/agent_guard.py"].replace(b"\r\n", b"\n"))

    def test_f5t4_case27_dryrun_over_an_installation_lists_the_line_and_the_updates_and_writes_nothing(self):
        files = self.f5t3_source()
        self.f5t3_config(None, level=3, aliases=ALIAS_FOUR)
        self.install_ok()
        self.f5t3_config(PLANS_DIR, level=3, aliases=ALIAS_FOUR)
        four, others = self.f5t4_split(files, ALIAS_FOUR)
        before = snapshot(self.target)
        listing = sorted(os.listdir(self.tmp))
        code, out, err = self.run_install("-DryRun")
        self.assertEqual(code, 0, out + err)
        self.assertEqual(snapshot(self.target), before)
        self.assertEqual(sorted(os.listdir(self.tmp)), listing)
        lines = out.splitlines()
        self.assertEqual([l for l in lines if l.startswith("Planes:")], ["Planes: " + PLANS_DIR])
        last_alias = max(i for i, l in enumerate(lines) if l.startswith("Alias:"))
        self.assertEqual(lines[last_alias + 1], "Planes: " + PLANS_DIR)
        rows = self.states(out)
        self.assertEqual({d: rows[d] for d in four}, {d: "ACTUALIZAR" for d in four})
        self.assertEqual({d: rows[d] for d in others}, {d: "IGUAL" for d in others})
        self.assertIn("Resumen: NUEVO=0 IGUAL=%d ACTUALIZAR=4 MODIFICADO=0 HUERFANO=0" % len(others), lines)
        self.assertNotIn("Copiado", out)
        self.assertNotIn("Verificado", out)
        # lo que muestra el simulacro es lo que despues hace la real
        code2, out2, err2 = self.run_install()
        self.assertEqual(code2, 0, out2 + err2)
        # el plan: hasta la linea Resumen:, sin Modo: ni la carpeta de respaldo (lleva una marca de tiempo)
        plan = lambda text: [l for l in text.split("\nResumen:", 1)[0].splitlines()
                             if not l.startswith(("Modo:", "Respaldo:"))]
        self.assertEqual(plan(out), plan(out2))
        self.assertIn("Respaldado: agents/mapa.md", out2)
        self.assert_plans_installed(files, PLANS_DIR, level=3, aliases=ALIAS_FOUR)

    def test_f5t4_case28_k1_to_k3_with_aliases_and_level(self):
        files = self.f5t3_source()
        table, level = ALIAS_FOUR, 3
        four, others = self.f5t4_split(files, table)
        self.f5t3_config(None, level=level, aliases=table)
        self.install_ok()
        steps = ((PLANS_DIR, "K1"), ("planes", "K2"), (None, "K3"), ("x/y", "K1"), ("docs/plans", "K3 por defecto"),
                 (PLANS_DIR, "K1"))
        for n, (folder, label) in enumerate(steps):
            with self.subTest(step=n, kind=label, folder=folder):
                self.f5t3_config(folder, level=level, aliases=table)
                old = {d: read(self.target, d) for d in four}
                old_state = read(self.target, self.STATE)
                old_by_path = self.f5t4_state_by_path()
                code, out, err = self.run_install("-DryRun")
                self.assertEqual(code, 0, out + err)
                rows = self.states(out)
                self.assertEqual({d: rows[d] for d in four}, {d: "ACTUALIZAR" for d in four})
                self.assertEqual({d: rows[d] for d in others}, {d: "IGUAL" for d in others})
                self.assertIn("MODIFICADO=0 HUERFANO=0", out)
                backup = os.path.join(self.tmp, "respaldo-f5t4-%d" % n)
                out, err = self.install_ok("-BackupDir", backup)
                self.assertEqual({d: self.states(out)[d] for d in four}, {d: "ACTUALIZAR" for d in four})
                self.assertEqual(self.f4t7_avisos(err), [])
                for d in four:
                    self.assertEqual(read(backup, d), old[d], d)
                self.assertEqual(read(backup, self.STATE), old_state)
                for d in others:
                    self.assertFalse(os.path.exists(os.path.join(backup, *d.split("/"))), d)
                self.assert_plans_installed(files, folder, level=level, aliases=table)
                self.assertIn(b'"schema": 3', read(self.target, self.STATE))
                # written: cambia en los cuatro (rol), igual en los demas
                by_path = self.f5t4_state_by_path()
                for rel in files:
                    changed = rel in self.F5T3_FOUR
                    self.assertEqual(by_path[rel]["written"] != old_by_path[rel]["written"], changed, rel)
                    self.assertEqual(by_path[rel]["sha256"], old_by_path[rel]["sha256"], rel)

    def test_f5t4_case28_real_repository_folder_added_changed_and_removed(self):
        files = self.f5t4_repo()
        table = dict(self.ALIAS_NINE)
        three = tuple(ar.dest_for(r, table) for r in self.F5T3_THREE)
        others = sorted(set(ar.dest_for(r, table) for r in files) - set(three))
        self.f5t3_config(None, level=3, aliases=table)
        self.install_ok()
        for n, folder in enumerate((PLANS_DIR, "planes", None)):
            with self.subTest(folder=folder):
                self.f5t3_config(folder, level=3, aliases=table)
                old = {d: read(self.target, d) for d in three}
                backup = os.path.join(self.tmp, "respaldo-real-%d" % n)
                out, err = self.install_ok("-BackupDir", backup)
                rows = self.states(out)
                self.assertEqual({d: rows[d] for d in three}, {d: "ACTUALIZAR" for d in three})
                self.assertEqual({d: rows[d] for d in others}, {d: "IGUAL" for d in others})
                # Fase 8, T11: los otros nueve de antes mas 14 skills y el lanzador, que no se transforman (siempre IGUAL)
                self.assertEqual(len(others), mr.MANAGED_FILES - len(three))
                self.assertIn("Resumen: NUEVO=0 IGUAL=%d ACTUALIZAR=3 MODIFICADO=0 HUERFANO=0" % len(others), out.splitlines())
                for d in three:
                    self.assertEqual(read(backup, d), old[d], d)
                self.assert_plans_installed(files, folder, level=3, aliases=table)

    def test_f5t4_case29_k4_hand_edit_exit3_phrases_and_force(self):
        for aliased, rel in ((False, "docs/agentes.md"), (False, f"agents/{nm.PLANNER}.md"), (True, f"agents/{nm.PLANNER}.md"),
                             (True, "rules/agentes.md")):
            with self.subTest(aliased=aliased, rel=rel):
                shutil.rmtree(self.target, ignore_errors=True)
                table = ALIAS_FOUR if aliased else {}
                files = self.f5t3_source()
                self.f5t3_config(PLANS_DIR, level=3, aliases=table if aliased else None)
                self.install_ok()
                dest = ar.dest_for(rel, table)
                write(self.target, dest, b"editado a mano\n")
                before = snapshot(self.target)
                listing = sorted(os.listdir(self.tmp))
                for mode in (["-DryRun"], []):
                    code, out, err = self.run_install(*mode)
                    self.assertEqual(code, 3, out + err)
                    rows = self.states(out)
                    self.assertEqual([d for d, s in rows.items() if s == "MODIFICADO"], [dest])
                    self.assertNotIn("ACTUALIZAR", rows.values())
                    text = err.replace("\r\n", "\n")
                    self.assertIn("(MODIFICADO):\n  %s\nNo se escribio nada." % dest, text)
                    # la frase del alias solo si el destino difiere del rol; la de model:/effort: siempre y al final
                    self.assertEqual(self.F4T7_ALIAS_HINT in text, dest != rel)
                    self.assertTrue(text.strip().endswith(self.F4T7_MODEL_HINT), text)
                    if dest != rel:
                        self.assertLess(text.index(self.F4T7_ALIAS_HINT), text.index(self.F4T7_MODEL_HINT))
                    self.assertEqual(snapshot(self.target), before)
                    self.assertEqual(sorted(os.listdir(self.tmp)), listing)
                backup = os.path.join(self.tmp, "respaldo-f5t4-k4-%d-%s" % (aliased, rel.replace("/", "-")))
                out, err = self.install_ok("-Force", "-BackupDir", backup)
                self.assertEqual(read(backup, dest), b"editado a mano\n")
                self.assertEqual(self.states(out)[dest], "MODIFICADO")
                self.assert_plans_installed(files, PLANS_DIR, level=3, aliases=table)

    def test_f5t4_case29_k5_unreadable_or_unknown_state_is_never_actualizar(self):
        table = ALIAS_FOUR
        bad_states = (("ilegible", b"{no es json"), ("vacio", b""), ("esquema desconocido", b'{"schema": 99, "files": []}'),
                      ("ausente", None))
        for label, state in bad_states:
            with self.subTest(state=label):
                shutil.rmtree(self.target, ignore_errors=True)
                files = self.f5t3_source()
                self.f5t3_config(PLANS_DIR, level=3, aliases=table)
                self.install_ok()
                state_path = os.path.join(self.target, self.STATE)
                if state is None:
                    os.remove(state_path)
                else:
                    write(self.target, self.STATE, state)
                # con los bytes esperados: IGUAL en todo, y el estado se vuelve a escribir
                code, out, err = self.run_install("-DryRun")
                self.assertEqual(code, 0, out + err)
                self.assertEqual(set(self.states(out).values()), {"IGUAL"})
                out, err = self.install_ok()
                self.assertEqual(set(self.states(out).values()), {"IGUAL"})
                self.assert_plans_installed(files, PLANS_DIR, level=3, aliases=table)
                # con bytes distintos (los de la carpeta anterior): MODIFICADO, nunca ACTUALIZAR
                os.remove(state_path) if state is None else write(self.target, self.STATE, state)
                write(self.target, "rules/agentes.md",
                      pr.expected_bytes("rules/agentes.md", files["rules/agentes.md"], 3, table, None))
                code, out, err = self.run_install("-DryRun")
                self.assertEqual(code, 3, out + err)
                rows = self.states(out)
                self.assertEqual(rows["rules/agentes.md"], "MODIFICADO")
                self.assertNotIn("ACTUALIZAR", rows.values())
                self.assertTrue(err.replace("\r\n", "\n").strip().endswith(self.F4T7_MODEL_HINT), err)
                out, err = self.install_ok("-Force", "-BackupDir", os.path.join(self.tmp, "respaldo-f5t4-k5-" + label.replace(" ", "-")))
                self.assert_plans_installed(files, PLANS_DIR, level=3, aliases=table)

    def test_f5t4_case29_k6_reinstalling_the_same_changes_nothing_with_aliases_level_and_folder(self):
        files = self.f5t3_source()
        table = ALIAS_FOUR
        self.f5t3_config(PLANS_DIR, level=3, aliases=table)
        first, err = self.install_ok()
        # misma configuracion sin plans_dir, en otro destino: la salida de referencia
        with_folder = self.target
        bare = os.path.join(self.tmp, "destino-sin-planes")
        self.target = bare
        self.f5t3_config(None, level=3, aliases=table)
        self.install_ok()
        self.target = with_folder
        before = snapshot(self.target)
        listing = sorted(os.listdir(self.tmp))
        quiet = lambda text, target: [l.replace(target, "<destino>") for l in text.splitlines()
                                      if not l.startswith(("Planes:", "Respaldo:"))]
        for mode in (["-DryRun"], [], ["-BackupDir", os.path.join(self.tmp, "respaldo-f5t4-k6")]):
            code, out, err = self.run_install(*mode)
            self.assertEqual(code, 0, out + err)
            self.target = bare
            code_bare, out_bare, err_bare = self.run_install(*mode)
            self.target = with_folder
            self.assertEqual(code_bare, 0, out_bare + err_bare)
            self.assertEqual(quiet(out, with_folder), quiet(out_bare, bare))
            self.assertEqual(set(self.states(out).values()), {"IGUAL"})
            self.assertEqual([l for l in out.splitlines() if l.startswith("Planes:")], ["Planes: " + PLANS_DIR])
            self.assertIn("Resumen: NUEVO=0 IGUAL=%d ACTUALIZAR=0 MODIFICADO=0 HUERFANO=0" % len(files), out.splitlines())
            self.assertNotIn("Copiado", out)
            self.assertEqual(self.f4t7_avisos(err), [])
            self.assertEqual(snapshot(self.target), before)
            self.assertEqual(sorted(os.listdir(self.tmp)), listing)

    def test_f5t4_alias_removed_with_a_folder_keeps_the_orphans_and_goes_back_to_schema_2(self):
        files = self.f5t3_source()
        table = ALIAS_FOUR
        self.f5t3_config(PLANS_DIR, level=3, aliases=table)
        self.install_ok()
        old = {}
        for alias in table.values():
            path = os.path.join(self.target, "agents", alias + ".md")
            stamp = os.stat(path).st_mtime_ns - 5_000_000_000
            os.utime(path, ns=(stamp, stamp))
            old[alias] = (read(self.target, "agents/%s.md" % alias), stamp)
        self.f5t3_config(PLANS_DIR, level=3)
        before = snapshot(self.target)
        code, out, err = self.run_install("-DryRun")
        self.assertEqual(code, 0, out + err)
        rows = self.states(out)
        for role, alias in table.items():
            self.assertEqual(rows["agents/%s.md" % alias], "HUERFANO", alias)
            self.assertEqual(rows["agents/%s.md" % role], "NUEVO", role)
        self.assertEqual(rows["rules/agentes.md"], "ACTUALIZAR")
        self.assertEqual(rows["docs/agentes.md"], "ACTUALIZAR")
        self.assertNotIn("MODIFICADO", rows.values())
        self.assertIn("Resumen: NUEVO=4 IGUAL=2 ACTUALIZAR=2 MODIFICADO=0 HUERFANO=4", out.splitlines())
        self.assertEqual(sorted(self.f4t7_avisos(err)),
                         sorted(self.f4t7_aviso("agents/%s.md" % a, "agents/%s.md" % r) for r, a in table.items()))
        self.assertEqual(snapshot(self.target), before)
        out, err = self.install_ok("-BackupDir", os.path.join(self.tmp, "respaldo-f5t4-orf"))
        self.assert_plans_installed(files, PLANS_DIR, level=3)
        self.assertNotIn(b'"dest"', read(self.target, self.STATE))
        self.assertIn(b'"schema": 2', read(self.target, self.STATE))
        for alias, (data, stamp) in old.items():
            path = os.path.join(self.target, "agents", alias + ".md")
            self.assertEqual(read(self.target, "agents/%s.md" % alias), data, alias)
            self.assertEqual(os.stat(path).st_mtime_ns, stamp, alias)
            self.assertNotIn("agents/%s.md" % alias, self.f5t4_state_by_path())

    def test_f5t4_case17_config_with_aliases_level_and_folder_is_never_touched(self):
        self.f5t3_source()
        path = self.f5t3_config(PLANS_DIR, level=3, aliases=ALIAS_FOUR)
        old = os.stat(path).st_mtime_ns - 5_000_000_000
        os.utime(path, ns=(old, old))
        before = snapshot(self.target)[self.CONFIG]
        self.install_ok()
        self.assertEqual(snapshot(self.target)[self.CONFIG], before)
        write(self.target, "agents/mapa.md", b"editado a mano\n")
        backup = os.path.join(self.tmp, "respaldo-f5t4-c17")
        for mode, code in ((["-DryRun"], 3), (["-BackupDir", backup], 3), (["-Force", "-BackupDir", backup], 0)):
            got, out, err = self.run_install(*mode)
            self.assertEqual(got, code, out + err)
            self.assertEqual(snapshot(self.target)[self.CONFIG], before)
        found = []
        for dirpath, _dirs, names in os.walk(backup):
            found += [n for n in names if n == self.CONFIG]
        self.assertEqual(found, [])
        self.assertEqual(read(backup, "agents/mapa.md"), b"editado a mano\n")
        self.assertEqual([n for n in os.listdir(self.target) if n.startswith(self.CONFIG) and n != self.CONFIG], [])

    # --- Fase 6, T7: el repositorio real con los nombres nuevos (casos 19 y 20 del plan) ---
    # Los casos de nueve alias con los niveles 5 y 3 (19) los cubren, ya con los nombres nuevos, test_f4t6_case42 y
    # test_f5t4_case26. Aqui: instalacion limpia, actualizacion desde una instalacion vieja simulada (tabla de 3.3, fila 1),
    # la tabla de nombres anteriores como alias y la clave vieja real (20).

    def f6t7_old_tree(self):
        """Instalacion vieja simulada: los once textos con los nombres anteriores (la tabla del renombrado al reves sobre los
        textos del repositorio, que la transformacion de alias invierte byte a byte) y el hook; {ruta anterior: bytes LF}."""
        inverse = {new: old for old, new in rr.RENAME.items()}
        files = {}
        for rel, data in rr.repo_texts().items():
            m = re.fullmatch(r"agents/([a-z0-9_-]+)\.md", rel)
            if m:
                role = m.group(1)
                files["agents/%s.md" % inverse.get(role, role)] = ar.transform_agent(data, role, inverse)
            else:
                files[rel] = ar.transform_doc(data, inverse)
        files["hooks/agent_guard.py"] = read(ROOT, "hooks/agent_guard.py").replace(b"\r\n", b"\n")
        return files

    def f6t7_install_old(self):
        """Origen real y destino con la instalacion vieja simulada (archivos y estado esquema 2); devuelve los archivos viejos."""
        self.f5t4_repo()
        old = self.f6t7_old_tree()
        for rel, data in old.items():
            write(self.target, rel, data)
        self.write_state(old)
        return old

    def test_f6t7_case19_clean_install_of_the_real_repository(self):
        files = self.f5t4_repo()
        out, err = self.install_ok()
        self.assertEqual(self.f4t7_by_state(out, "NUEVO"), sorted(files))
        self.assertEqual(len(files), mr.MANAGED_FILES)
        self.assertFalse([k for k, v in self.states(out).items() if v != "NUEVO"])
        self.assertEqual(self.f4t7_avisos(err), [])
        for rel, data in rr.repo_texts().items():
            self.assertEqual(read(self.target, rel), data, rel)
        self.assertEqual(sorted(os.listdir(os.path.join(self.target, "agents"))), ["%s.md" % r for r in nm.ROLES])
        for old in rr.RENAME:
            self.assertFalse(os.path.exists(os.path.join(self.target, "agents", old + ".md")), old)
        manifest = {f["path"]: f["sha256"] for f in json.loads(read(ROOT, "install-manifest.json").decode("utf-8"))["files"]}
        self.assertEqual(bm.canonical_sha256(read(self.target, "hooks/agent_guard.py")), manifest["hooks/agent_guard.py"])
        self.assertIn("Verificado: %d archivo(s) escritos coinciden con el manifiesto." % mr.MANAGED_FILES, out.splitlines())
        self.assert_state()

    def test_f6t7_case19_update_over_a_simulated_old_installation(self):
        self.f6t7_install_old()
        olds = sorted("agents/%s.md" % o for o in rr.RENAME)
        news = sorted("agents/%s.md" % n for n in rr.RENAME.values())
        changed = sorted(["agents/%s.md" % nm.PLANNER, "rules/agentes.md", "docs/agentes.md"])
        before = {rel: self.f4t7_file(rel) for rel in olds}
        old_tree = self.f4_tree(self.target)
        backup = os.path.join(self.tmp, "respaldo")
        for dry in (True, False):
            with self.subTest(dry_run=dry):
                if dry:
                    code, out, err = self.run_install("-DryRun")
                    self.assertEqual(code, 0, out + err)
                    self.assertEqual(self.f4_tree(self.target), old_tree)
                    self.assertFalse(os.path.exists(backup))
                else:
                    out, err = self.install_ok("-BackupDir", backup)
                # Fase 8, T11: las 14 skills y el lanzador tambien son NUEVO (la instalacion simulada es de los doce de antes)
                self.assertEqual(self.f4t7_by_state(out, "NUEVO"), sorted(news + list(mr.NEW_PATHS)))
                self.assertEqual(self.f4t7_by_state(out, "ACTUALIZAR"), changed)
                self.assertEqual(self.f4t7_by_state(out, "IGUAL"), ["hooks/agent_guard.py"])
                self.assertEqual(self.f4t7_by_state(out, "HUERFANO"), olds)
                self.assertEqual(self.f4t7_by_state(out, "MODIFICADO"), [])
                self.assertIn("HUERFANO=8", out)
                self.assertNotIn(self.F4T7_NOTE, out)
                self.assertNotIn("nota:", out)
                self.assertEqual(sorted(self.f4t7_avisos(err)),
                                 sorted(self.f4t7_aviso("agents/%s.md" % o, "agents/%s.md" % n)
                                        for o, n in rr.RENAME.items()))
                self.assertTrue(err.isascii(), repr(err))
        # corrida real: los ocho archivos anteriores intactos (bytes y mtime), los nuevos = repositorio, el estado
        # con las rutas nuevas (esquema 2) y el anterior en el respaldo junto con lo que se sobrescribio
        for rel in olds:
            self.assertEqual(self.f4t7_file(rel), before[rel], rel)
        for rel, data in rr.repo_texts().items():
            self.assertEqual(read(self.target, rel), data, rel)
        self.assert_state()
        self.assertIn(b'"schema": 2', read(self.target, self.STATE))
        tree = self.f4_tree(backup)
        self.assertEqual(set(tree), set(changed) | {self.STATE})
        for rel in changed:
            self.assertEqual(tree[rel], old_tree[rel], rel)

    def test_f6t7_case19_a_second_run_after_the_update_is_all_igual_and_the_orphans_are_not_listed_again(self):
        self.f6t7_install_old()
        self.install_ok("-BackupDir", os.path.join(self.tmp, "respaldo"))
        out, err = self.install_ok("-BackupDir", os.path.join(self.tmp, "respaldo2"))
        self.assertEqual(set(self.states(out).values()), {"IGUAL"})
        self.assertEqual(self.f4t7_avisos(err), [])
        self.assertEqual(self.f4t7_by_state(out, "HUERFANO"), [])
        self.assertIn("HUERFANO=0", out)

    def test_f6t7_case19_the_old_names_as_aliases_keep_the_old_installation(self):
        old = self.f6t7_install_old()
        table = {new: o for o, new in rr.RENAME.items()}
        self.write_config(json.dumps({"aliases": table}).encode("ascii"))
        olds = sorted("agents/%s.md" % o for o in rr.RENAME)
        before = {rel: self.f4t7_file(rel) for rel in old}
        out, err = self.install_ok("-BackupDir", os.path.join(self.tmp, "respaldo"))
        # el destino de cada rol es el archivo viejo: no hay huerfanos ni avisos y todo lo intacto sale IGUAL
        self.assertEqual(self.f4t7_by_state(out, "HUERFANO"), [])
        self.assertEqual(self.f4t7_by_state(out, "MODIFICADO"), [])
        # Fase 8, T11: solo las 14 skills y el lanzador son NUEVO (la instalacion simulada es de los doce de antes)
        self.assertEqual(self.f4t7_by_state(out, "NUEVO"), sorted(mr.NEW_PATHS))
        # con las dos tablas inversas una a otra, lo que se escribiria es lo que ya hay: los doce salen IGUAL
        self.assertEqual({v for k, v in self.states(out).items() if k not in mr.NEW_PATHS}, {"IGUAL"})
        self.assertEqual(len(self.states(out)), mr.MANAGED_FILES)
        self.assertEqual(self.f4t7_avisos(err), [])
        self.assertEqual(len([l for l in out.splitlines() if l.startswith("Alias:")]), 8)
        for rel in old:
            self.assertEqual(self.f4t7_file(rel)[0], before[rel][0], rel)
        for o in olds:
            self.assertTrue(os.path.exists(os.path.join(self.target, *o.split("/"))), o)
        for n in rr.RENAME.values():
            self.assertFalse(os.path.exists(os.path.join(self.target, "agents", n + ".md")), n)
        self.assertIn(b'"schema": 3', read(self.target, self.STATE))

    def test_f6t7_case20_an_old_key_in_aliases_is_rejected_with_both_names_and_never_the_value(self):
        self.f5t4_repo()
        value = "secreto-qa"
        first = sorted(rr.RENAME)[0]
        for old, new in sorted(rr.RENAME.items()):
            self.write_config(json.dumps({"aliases": {old: value}}).encode("ascii"))
            before = snapshot(self.target)
            listing = sorted(os.listdir(self.tmp))
            for mode in (["-DryRun"], []) if old == first else (["-DryRun"],):
                with self.subTest(old=old, mode=mode):
                    code, out, err = self.run_install(*mode)
                    self.assertEqual(code, 1, out + err)
                    self.assertIn("error: synclayer-config.json no es valido: el rol %s ahora se llama %s: "
                                  "cambia la clave en aliases. No se escribio nada." % (old, new), err)
                    self.assertNotIn(value, err + out)
                    self.assertNotIn("rol desconocido", err)
                    self.assertNotIn("Copiado", out)
                    self.assertEqual(snapshot(self.target), before)
                    self.assertEqual(sorted(os.listdir(self.tmp)), listing)

    # --- Fase 8, T2: lista permitida ampliada y rutas de dos carpetas (skills/<nombre>/SKILL.md) ---
    # El repositorio aun no instala estas rutas: el origen es sintetico (SAMPLE mas dos skills y el lanzador).

    F8_SKILL = mr.SKILL_PATHS[0]
    F8_SKILL2 = mr.SKILL_PATHS[-1]
    F8_LAUNCHER = mr.LAUNCHER_PATH

    def f8t2_files(self, skill=b"skill uno\n"):
        files = dict(SAMPLE)
        files[self.F8_SKILL] = skill
        files[self.F8_SKILL2] = b"skill dos\n"
        files[self.F8_LAUNCHER] = b"print('lanzador')\n"
        return files

    def test_f8t2_case1_dotnet_regex_of_the_script_accepts_new_paths_and_rejects_look_alikes(self):
        # La expresion se evalua con .NET (no solo traducida a Python): \\z no acepta el salto de linea final.
        with open(SCRIPT, "rb") as f:
            text = f.read().decode("ascii").replace(chr(13) + chr(10), chr(10))
        pattern = re.search(r"^\$AllowedPattern = '(.*)'$", text, re.M).group(1)

        def lit(path):
            return "'" + path.replace(chr(10), "' + [char]10 + '") + "'"

        paths = list(mr.NEW_PATHS) + list(mr.NOT_ALLOWED_PATHS)
        script = "$p = '%s'; " % pattern + "; ".join("if ([regex]::IsMatch(%s, $p)) { 'Y' } else { 'N' }" % lit(x) for x in paths)
        cmd = [self.exe, "-NoProfile", "-NonInteractive", "-Command", script]
        proc = subprocess.run(cmd, cwd=self.tmp, timeout=TIMEOUT, stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual(proc.returncode, 0, proc.stderr.decode("utf-8", "replace"))
        got = proc.stdout.decode("ascii").split()
        self.assertEqual(got, ["Y"] * len(mr.NEW_PATHS) + ["N"] * len(mr.NOT_ALLOWED_PATHS))

    def test_f8t2_case2_two_folder_paths_are_installed_backed_up_and_verified(self):
        files = self.f8t2_files()
        self.make_source(files)
        code, out, err = self.run_install("-DryRun")
        self.assertEqual(code, 0, out + err)
        self.assertEqual(self.states(out), {rel: "NUEVO" for rel in files})
        self.assertFalse(os.path.exists(self.target))
        out, err = self.install_ok()
        for rel, data in files.items():
            self.assertEqual(read(self.target, rel), data, rel)
        self.assertIn("Verificado: %d archivo(s) escritos coinciden con el manifiesto." % len(files), out.splitlines())
        self.assertIn("Resumen: NUEVO=%d IGUAL=0 ACTUALIZAR=0 MODIFICADO=0 HUERFANO=0" % len(files), out.splitlines())
        self.assertEqual(self.leftover_temps(), [])
        self.assert_state(5)
        # reinstalar lo mismo: todo IGUAL, no se escribe nada
        before = snapshot(self.target)
        out, err = self.install_ok()
        self.assertEqual(set(self.states(out).values()), {"IGUAL"})
        self.assertEqual(snapshot(self.target), before)
        # una skill cambia en el origen: ACTUALIZAR, la version vieja va al respaldo con su ruta de dos carpetas
        new = self.f8t2_files(skill=b"skill uno, version dos\n")
        self.make_source(new)
        backup = os.path.join(self.tmp, "respaldo")
        out, err = self.install_ok("-BackupDir", backup)
        self.assertEqual(self.states(out)[self.F8_SKILL], "ACTUALIZAR")
        self.assertEqual(self.states(out)[self.F8_SKILL2], "IGUAL")
        self.assertEqual(read(backup, self.F8_SKILL), b"skill uno\n")
        self.assertEqual(read(self.target, self.F8_SKILL), b"skill uno, version dos\n")
        saved = self.f4_tree(backup)
        saved.pop(self.STATE)   # el estado cambia con la skill: tambien se respalda
        self.assertEqual(saved, {self.F8_SKILL: b"skill uno\n"})
        # solo se verifica lo escrito: la skill
        self.assertIn("Verificado: 1 archivo(s) escritos coinciden con el manifiesto.", out.splitlines())
        self.assert_state(5)

    def test_f8t2_case2_a_file_where_a_folder_should_be_exit1_and_nothing_written(self):
        files = self.f8t2_files()
        self.make_source(files)
        first, second = self.F8_SKILL.split("/")[:2]
        for label, blocker in (("primer nivel", first), ("segundo nivel", first + "/" + second)):
            for mode in (["-DryRun"], []):
                with self.subTest(blocker=label, mode=mode):
                    shutil.rmtree(self.target, ignore_errors=True)
                    write(self.target, blocker, b"soy un archivo")
                    before = snapshot(self.target)
                    code, out, err = self.run_install(*mode)
                    self.assertEqual(code, 1, out + err)
                    self.assertTrue(err.isascii(), repr(err))
                    self.assertIn(os.path.join(*blocker.split("/")), err)
                    self.assertIn("es un archivo y deberia ser una carpeta", err)
                    self.assertNotIn("Copiado", out)
                    self.assertEqual(snapshot(self.target), before)
                    self.assertFalse(os.path.exists(os.path.join(self.target, "synclayer-manifest.json")))
                    self.assertFalse(os.path.exists(os.path.join(self.target, "agents")))

    def test_f8t2_case2_reparse_point_in_an_intermediate_folder_exit1_and_nothing_outside(self):
        files = self.f8t2_files()
        self.make_source(files)
        first, second = self.F8_SKILL.split("/")[:2]
        for label, folder in (("primer nivel", first), ("segundo nivel", first + "/" + second)):
            with self.subTest(folder=label):
                shutil.rmtree(self.target, ignore_errors=True)
                shutil.rmtree(self.outside, ignore_errors=True)
                os.makedirs(self.target)
                if "/" in folder:
                    os.makedirs(os.path.join(self.target, first))
                link = os.path.join(self.target, *folder.split("/"))
                self.make_link_dir(link, self.outside)
                try:
                    before = snapshot(self.outside)
                    self.assert_reparse_rejected(expect_in_err=second if "/" in folder else first,
                                                 outside_before=before)
                    self.assertEqual(os.listdir(self.outside), [])
                    self.assertFalse(os.path.exists(os.path.join(self.target, "synclayer-manifest.json")))
                finally:
                    os.rmdir(link)

    def test_f8t2_case2_reparse_point_in_the_backup_of_a_two_folder_path_exit1(self):
        files = self.f8t2_files()
        self.make_source(files)
        self.install_ok()
        self.make_source(self.f8t2_files(skill=b"skill uno, version dos\n"))
        backup = os.path.join(self.tmp, "respaldo")
        first, second = self.F8_SKILL.split("/")[:2]
        os.makedirs(os.path.join(backup, first))
        link = os.path.join(backup, first, second)
        self.make_link_dir(link, self.outside)
        self.addCleanup(lambda: os.path.isdir(link) and os.rmdir(link))
        before_t = snapshot(self.target)
        self.assert_reparse_rejected("-BackupDir", backup, outside_before=snapshot(self.outside))
        self.assertEqual(os.listdir(self.outside), [])
        self.assertEqual(snapshot(self.target), before_t)

    def test_f8t2_case3_schema3_state_with_a_skill_whose_dest_differs_is_absent_never_actualizar(self):
        old_files = self.f8t2_files(skill=b"skill vieja\n")
        new_files = self.f8t2_files(skill=b"skill nueva\n")
        self.make_source(new_files)
        other = mr.SKILL_PATHS[1]
        self.assertNotIn(other, new_files)
        control = None
        for name, dests in (("control: dest igual al path", None), ("dest distinto en la skill", {self.F8_SKILL: other}),
                            ("dest distinto en el lanzador", {self.F8_LAUNCHER: mr.SKILL_PATHS[2]})):
            with self.subTest(case=name):
                shutil.rmtree(self.target, ignore_errors=True)
                for rel, data in old_files.items():
                    write(self.target, rel, data)
                self.write_state(old_files, schema=3, dests=dests)
                before = snapshot(self.target)
                code, out, err = self.run_install("-DryRun")
                st = self.states(out)
                if dests is None:
                    control = st
                    self.assertEqual(code, 0, out + err)
                    self.assertEqual(st[self.F8_SKILL], "ACTUALIZAR")
                    continue
                self.assertEqual(code, 3, out + err)
                self.assertEqual(st[self.F8_SKILL], "MODIFICADO")
                self.assertNotIn("ACTUALIZAR", set(st.values()))
                self.assertNotIn("HUERFANO", set(st.values()))
                self.assert_clean_unreadable_warning(err)
                self.assertEqual(snapshot(self.target), before)
        self.assertIsNotNone(control)

    # --- Fase 8, T11 (caso 8, revision): las skills y el lanzador ignoran alias, nivel y carpeta de planes ---
    # Con el repositorio real la igualdad con el origen no puede fallar (ningun archivo nuevo trae un rol, `docs/plans/` ni
    # `model:`). Aqui el origen es SINTETICO y los trae a proposito.

    def f8t11_files(self):
        files = dict(PLANS_SAMPLE)
        files[self.F8_SKILL] = (
            f"---\nname: sl-status\nmodel: opus\neffort: high\n---\n"
            f"Pide a {nm.DEVELOPER} y a {nm.QA.upper()} ({nm.PLANNER.capitalize()}); `{nm.WRITER}`.\n"
            "Planes en docs/plans/x.md\nmodel: opus\neffort: high\n").encode("ascii")
        files[self.F8_LAUNCHER] = (
            f"# {nm.DEVELOPER} {nm.PLANNER.upper()} docs/plans/x\nprint('lanzador')\nmodel: opus\n").encode("ascii")
        return files

    def test_f8t11_case8_synthetic_skill_and_launcher_ignore_aliases_level_and_plans_folder(self):
        files = self.f8t11_files()
        self.f5t3_source(files)
        self.f5t3_config(PLANS_DIR, level=3, aliases=ALIAS_FOUR)
        out, err = self.install_ok()
        new = (self.F8_SKILL, self.F8_LAUNCHER)
        for rel in new:
            self.assertEqual(read(self.target, rel), files[rel], rel)
        by_path = self.f5t4_state_by_path()
        for rel in new:
            self.assertEqual(by_path[rel]["dest"], rel)
            self.assertEqual(by_path[rel]["level"], 3)
            self.assertEqual(by_path[rel]["sha256"], by_path[rel]["written"])
        # control: los archivos que si se transforman cambiaron (alias, carpeta y nivel se aplicaron de verdad)
        self.assertTrue(os.path.isfile(os.path.join(self.target, "agents", ALIAS_FOUR[nm.PLANNER] + ".md")))
        self.assertIn(PLANS_DIR.encode("ascii") + b"/", read(self.target, "rules/agentes.md"))
        self.assertNotEqual(by_path["agents/%s.md" % nm.PLANNER]["sha256"], by_path["agents/%s.md" % nm.PLANNER]["written"])

    def test_f8t11_case8_mutation_a_script_that_transforms_skills_is_caught(self):
        # Control de mutacion: se parchea la COPIA del instalador para que pase las skills y el lanzador por el bloque de
        # alias y por el de planes; la igualdad con el origen del caso anterior debe romperse.
        files = self.f8t11_files()
        self.f5t3_source(files)
        self.patch_script(
            "$aliasBytes[$rel] = $bytesAlias",
            "        if ($rel -like 'skills/*' -or $rel -like 'synclayer/*') { "
            "$aliasBytes[$rel] = ConvertTo-AliasBytes $catalogBytes[$rel] 'text' '' $aliasForms }")
        self.patch_script(
            "$plansKind = $null",
            "            if ($rel -like 'skills/*' -or $rel -like 'synclayer/*') { $plansKind = 'text' }")
        self.f5t3_config(PLANS_DIR, level=3, aliases=ALIAS_FOUR)
        out, err = self.install_ok()
        for rel in (self.F8_SKILL, self.F8_LAUNCHER):
            self.assertNotEqual(read(self.target, rel), files[rel], rel)

    # --- Fase 8, T4: el catalogo sigue al nivel (casos 15 a 20 del plan; 3.8) ---

    F8T4_TEXTS = ("rules/agentes.md", "docs/agentes.md")

    def f8t4_rows(self, data, rel):
        """{primer campo de la fila: modelo sin acentos graves} de la tabla entre los marcadores de un texto instalado."""
        text = data.decode("utf-8")
        body = text.split(lr.CATALOG_BEGIN, 1)[1].split(lr.CATALOG_END, 1)[0]
        rows = {}
        for line in body.split("\n"):
            if line.startswith("|"):
                parts = line.split("|")
                rows[parts[1].strip().strip("`")] = parts[3].strip().strip("`")
        return rows

    def f8t4_install_real(self, level, aliases=None, plans=None):
        files = self.f5t4_repo()
        self.f5t3_config(plans, level=level, aliases=aliases)
        out, err = self.install_ok()
        return files, out, err

    def f8t4_model_of(self, rel):
        front = read(self.target, rel).decode("utf-8").split("\n---\n")[0]
        found = [l for l in front.split("\n") if l.startswith("model: ")]
        self.assertEqual(len(found), 1, rel)
        return found[0][len("model: "):]

    def test_f8t4_case15_level_5_leaves_the_texts_as_the_source_and_never_calls_the_function(self):
        files = self.f5t4_repo()
        self.patch_script("# Alias:", "function ConvertTo-LevelCatalogBytes { throw 'no debe llamarse' }")
        self.f5t3_config(None, level=5)
        out, err = self.install_ok()
        for rel in self.F8T4_TEXTS:
            self.assertEqual(read(self.target, rel), files[rel].replace(b"\r\n", b"\n"), rel)
        self.assertFalse([l for l in out.splitlines() if l.startswith("Ajuste:")])
        # sin configuracion tampoco (nivel 5 por defecto)
        shutil.rmtree(self.target)
        self.install_ok()
        for rel in self.F8T4_TEXTS:
            self.assertEqual(read(self.target, rel), files[rel].replace(b"\r\n", b"\n"), rel)

    def test_f8t4_case15_levels_1_to_4_call_the_function_once_per_text_and_only_for_them(self):
        self.f5t4_repo()
        self.patch_script("# Alias:", "function ConvertTo-LevelCatalogBytes { param($Bytes, $Kind, $Level)"
                          + " [Console]::Error.WriteLine('llamada-catalogo ' + $Kind + ' ' + $Level); return $Bytes }")
        for level in (1, 2, 3, 4):
            with self.subTest(level=level):
                shutil.rmtree(self.target, ignore_errors=True)
                self.f5t3_config(None, level=level)
                out, err = self.install_ok()
                calls = [l for l in err.splitlines() if l.startswith("llamada-catalogo ")]
                self.assertEqual(sorted(calls), sorted(["llamada-catalogo rules %d" % level, "llamada-catalogo guide %d" % level]))

    def test_f8t4_case16_real_repository_every_catalog_cell_matches_the_installed_agent_levels_1_to_4(self):
        table = lr.read_script_table()
        origin = lr.origin_models()
        for level in (1, 2, 3, 4):
            with self.subTest(level=level):
                shutil.rmtree(self.target, ignore_errors=True)
                files, out, err = self.f8t4_install_real(level)
                self.assertNotIn("error", err)
                installed = {}
                for role in nm.ROLES:
                    installed[role] = self.f8t4_model_of("agents/%s.md" % role)
                for role in lr.read_ps_list("LevelAgents"):
                    self.assertEqual(installed[role], table[(level, role)][0], role)
                for rel in self.F8T4_TEXTS:
                    rows = self.f8t4_rows(read(self.target, rel), rel)
                    for role in nm.ROLES:
                        key = role if rel.startswith("rules") else role.upper()
                        self.assertEqual(rows[key], installed[role], (rel, role))
                    # los tres agentes fijos conservan el modelo del origen en el catalogo
                    for role in (nm.REVIEWER, nm.SECURITY, nm.DEBUGGER):
                        self.assertEqual(installed[role], "opus")
                lines = out.splitlines()
                self.assertFalse([l for l in lines if l.startswith("Ajuste:") and "agentes.md" in l])
                self.assertIn("Verificado: %d archivo(s) escritos coinciden con lo esperado para el nivel %d."
                              % (mr.MANAGED_FILES, level), lines)
        self.assertEqual(origin[nm.PLANNER], "claude-fable-5-2")

    def test_f8t4_case17_nine_aliases_level_3_the_row_carries_the_alias_and_the_model_of_the_level(self):
        table = dict(self.ALIAS_NINE)
        files, out, err = self.f8t4_install_real(3, aliases=table)
        self.assertNotIn("error", err)
        for rel in self.F8T4_TEXTS:
            rows = self.f8t4_rows(read(self.target, rel), rel)
            self.assertEqual(len([k for k in rows if k not in ("Agente", "---")]), len(nm.ROLES), rel)
            for role in nm.ROLES:
                key = table[role] if rel.startswith("rules") else table[role].upper()
                self.assertIn(key, rows, (rel, role))
                self.assertEqual(rows[key], self.f8t4_model_of("agents/%s.md" % table[role]), (rel, role))
        self.assertEqual(self.f8t4_rows(read(self.target, "rules/agentes.md"), "rules/agentes.md")[table[nm.PLANNER]], "opus")

    def f8t4_mutations(self):
        """(etiqueta, ruta, funcion texto -> texto, motivo fijo) sobre LEVEL_SAMPLE."""
        dev_rules = "| `%s` |" % nm.DEVELOPER
        dev_guide = "| %s |" % nm.DEVELOPER.upper()
        out = []
        for rel, kind in (("rules/agentes.md", "rules"), ("docs/agentes.md", "guide")):
            row_start = dev_rules if kind == "rules" else dev_guide

            def row_of(text, row_start=row_start):
                return [l for l in text.split("\n") if l.startswith(row_start)][0]

            out += [
                ("sin marcador de inicio", rel, lambda t: t.replace(lr.CATALOG_BEGIN + "\n", ""), "marcadores del catalogo ausentes o repetidos"),
                ("sin marcador de fin", rel, lambda t: t.replace(lr.CATALOG_END + "\n", ""), "marcadores del catalogo ausentes o repetidos"),
                ("marcador de inicio repetido", rel, lambda t: t + lr.CATALOG_BEGIN + "\n", "marcadores del catalogo ausentes o repetidos"),
                ("marcador de fin repetido", rel, lambda t: t + lr.CATALOG_END + "\n", "marcadores del catalogo ausentes o repetidos"),
                ("marcadores al reves", rel, lambda t: t.replace(lr.CATALOG_BEGIN, "@@").replace(lr.CATALOG_END, lr.CATALOG_BEGIN).replace("@@", lr.CATALOG_END),
                 "marcadores del catalogo en desorden"),
                ("fila ausente", rel, lambda t, r=row_of: t.replace(r(t) + "\n", ""), "fila del catalogo ausente o repetida"),
                ("fila repetida", rel, lambda t, r=row_of: t.replace(r(t) + "\n", r(t) + "\n" + r(t) + "\n"), "fila del catalogo ausente o repetida"),
                ("fila con el nombre en otra forma", rel,
                 lambda t, rs=row_start, k=kind: t.replace(rs, "| %s |" % (nm.DEVELOPER.upper() if k == "rules" else nm.DEVELOPER)),
                 "fila del catalogo ausente o repetida"),
                ("fila con un campo de mas", rel, lambda t, r=row_of: t.replace(r(t), r(t) + " x |"), "fila del catalogo mal formada"),
                ("fila con un campo de menos", rel, lambda t, r=row_of: t.replace(r(t), "|".join(r(t).split("|")[:-2]) + "|"), "fila del catalogo mal formada"),
                ("celda que no es el modelo del origen", rel,
                 lambda t, r=row_of: t.replace(r(t), r(t).replace("sonnet", "opus")), "la celda de modelo no es la del origen"),
                ("marcador con espacio final", rel, lambda t: t.replace(lr.CATALOG_BEGIN + "\n", lr.CATALOG_BEGIN + " \n"),
                 "marcadores del catalogo ausentes o repetidos"),
                ("celda vacia", rel,
                 lambda t, r=row_of: t.replace(r(t), "|".join(r(t).split("|")[:3] + ["  "] + r(t).split("|")[4:])), "la celda de modelo no es la del origen"),
            ]
        return out

    def test_f8t4_case18_a_broken_catalog_is_exit_1_before_writing_in_both_modes(self):
        for label, rel, mutate, motive in self.f8t4_mutations():
            with self.subTest(case=label, rel=rel):
                shutil.rmtree(self.target, ignore_errors=True)
                files = dict(LEVEL_SAMPLE)
                files[rel] = mutate(files[rel].decode("ascii")).encode("ascii")
                self.assertNotEqual(files[rel], LEVEL_SAMPLE[rel])
                self.make_level_source(files)
                self.set_level(3)
                before = snapshot(self.target)
                want = "error: no se puede aplicar el nivel 3 al catalogo de %s: %s. No se escribio nada." % (rel, motive)
                for extra in ((), ("-DryRun",)):
                    code, out, err = self.run_install(*extra)
                    self.assertEqual(code, 1, (extra, out, err))
                    self.assertIn(want, err.splitlines(), (extra, err))
                    self.assertEqual(snapshot(self.target), before, extra)
                self.assertEqual(self.leftover_temps(), [])
                # con el nivel 5 la funcion no se llama: el mismo origen se instala
                self.set_level(5)
                self.install_ok()
                self.assertEqual(read(self.target, rel), files[rel], label)

    def test_f8t4_case19_level_change_with_intact_files_is_actualizar_only_when_a_model_changes(self):
        files = self.f5t4_repo()
        table = lr.read_script_table()
        agents = lr.read_ps_list("LevelAgents")

        def changes(a, b):
            return any(table.get((a, r), (lr.origin_models()[r],))[0] != table.get((b, r), (lr.origin_models()[r],))[0] for r in agents)

        steps = [3, 4, 2, 1, 5, 5, 4]
        prev = None
        for level in steps:
            self.f5t3_config(None, level=level)
            out, err = self.install_ok()
            st = self.states(out)
            self.assertNotIn("MODIFICADO", st.values(), (prev, level))
            for rel in self.F8T4_TEXTS:
                if prev is None:
                    want = "NUEVO"
                elif prev == level or not changes(prev, level):
                    want = "IGUAL"
                else:
                    want = "ACTUALIZAR"
                self.assertEqual(st[rel], want, (prev, level, rel))
            # lo escrito es la referencia
            for rel in self.F8T4_TEXTS:
                self.assertEqual(read(self.target, rel), pr.expected_bytes(rel, files[rel], level), (level, rel))
            prev = level
        # la regla se ejerce: el 3 al 4 no cambia ningun modelo y el 4 al 2 si
        self.assertFalse(changes(3, 4))
        self.assertTrue(changes(4, 2))

    def test_f8t4_case19_dryrun_reports_the_same_and_writes_nothing(self):
        self.f5t4_repo()
        self.f5t3_config(None, level=4)
        self.install_ok()
        self.f5t3_config(None, level=2)
        before = snapshot(self.target)
        code, out, err = self.run_install("-DryRun")
        self.assertEqual(code, 0, out + err)
        st = self.states(out)
        for rel in self.F8T4_TEXTS:
            self.assertEqual(st[rel], "ACTUALIZAR", rel)
        self.assertNotIn("MODIFICADO", st.values())
        self.assertEqual(snapshot(self.target), before)

    def test_f8t4_case19_hand_edit_of_the_table_is_modificado(self):
        for rel in self.F8T4_TEXTS:
            with self.subTest(rel=rel):
                shutil.rmtree(self.target, ignore_errors=True)
                self.f8t4_install_real(3)
                data = read(self.target, rel)
                edited = data.replace(b"| opus |" if rel.startswith("rules") else b"| `opus` |", b"| haiku |" if rel.startswith("rules") else b"| `haiku` |", 1)
                self.assertNotEqual(edited, data)
                write(self.target, rel, edited)
                self.f5t3_config(None, level=2)
                for extra in (("-DryRun",), ()):
                    code, out, err = self.run_install(*extra)
                    self.assertEqual(code, 3, (extra, out, err))
                    self.assertEqual(self.states(out)[rel], "MODIFICADO")
                self.assertEqual(read(self.target, rel), edited)

    def test_f8t4_case20_the_reference_matches_the_installer_levels_1_to_4_with_and_without_aliases_and_folder(self):
        for level in (1, 2, 3, 4):
            for aliases in (None, dict(self.ALIAS_NINE)):
                for folder in (None, PLANS_DIR):
                    with self.subTest(level=level, aliases=bool(aliases), folder=folder):
                        shutil.rmtree(self.target, ignore_errors=True)
                        files, out, err = self.f8t4_install_real(level, aliases=aliases, plans=folder)
                        self.assertNotIn("error", err)
                        self.assert_plans_installed(files, folder, level=level, aliases=aliases)

    def test_f8t4_case20_every_valid_order_of_the_four_steps_gives_the_installed_bytes(self):
        import itertools
        import math
        table = dict(self.ALIAS_NINE)
        files, out, err = self.f8t4_install_real(3, aliases=table, plans=PLANS_DIR)
        tree = self.f4_tree(self.target)
        orders = [o for o in itertools.permutations(("catalog", "alias", "plans", "level"))
                  if o.index("catalog") < o.index("alias")]
        self.assertEqual(len(orders), math.factorial(4) // 2)
        for rel in self.F8T4_TEXTS:
            want = tree[ar.dest_for(rel, table)]
            for order in orders:
                self.assertEqual(pr.expected_bytes(rel, files[rel], 3, table, PLANS_DIR, order=order), want, (rel, order))
        # el catalogo despues de los alias no localiza la fila por rol: la referencia lo rechaza
        with self.assertRaises(ValueError):
            pr.expected_bytes("rules/agentes.md", files["rules/agentes.md"], 3, table, PLANS_DIR,
                              order=("alias", "catalog", "plans", "level"))

    # --- Fase 9, T1: modo proyecto (-Project; casos P1 a P7 del plan docs/plans/2026-12-01-fase9-nivel-por-proyecto.md) ---
    # D21: el modo proyecto copia solo los agentes de LevelAgents cuyo origen no lleva un bloque hooks: (tres con el origen real: los seis con guarda no se copian). Todo en carpetas
    # temporales (HOME y USERPROFILE tambien: run_install); nunca este repositorio ni un ~/.claude real como proyecto o destino.

    F9T1_CONFIG = "synclayer-config.json"

    def f9t1_roles(self):
        """Los roles que el modo proyecto debe copiar, calculados de agents/*.md del repositorio sin pasar por el instalador: los de
        LevelAgents sin la palabra hook (sin distinguir mayusculas) en ninguna linea del frontmatter. Referencia independiente: no repite
        la logica del script (que usa IndexOf ordinal), y la lista esperada de roles se fija aparte en las pruebas."""
        found = []
        for role in lr.read_ps_list("LevelAgents"):
            if not any("hook" in line.lower() for line in lr.repo_frontmatter(role)):
                found.append(role)
        return found

    def f9t1_guard_line(self, names=None):
        # los roles con guarda entre los modificables por nivel, en el orden del manifiesto (alfabetico), que es el que imprime el instalador
        names = sorted(r for r in nm.LEVEL_ROLES if r in nm.GUARDED) if names is None else names
        return ("Agente con guarda (%s): usa el nivel global (no se copia al proyecto: los hooks: de una copia de proyecto no se ejecutan)."
                % ", ".join(names))

    def f9t1_project(self, level=5, name="proyecto uno", config=None):
        """Carpeta de proyecto existente con su .claude/synclayer-config.json ({"level": level} por defecto; config=False: sin archivo;
        bytes o dict: ese contenido)."""
        project = os.path.join(self.tmp, name)
        os.makedirs(project, exist_ok=True)
        if config is False:
            return project
        if config is None:
            config = {"level": level}
        data = config if isinstance(config, bytes) else json.dumps(config).encode("ascii")
        write(os.path.join(project, ".claude"), self.F9T1_CONFIG, data)
        return project

    def f9t1_real(self, global_level=None, aliases=None, plans=None):
        """Repositorio real como origen; la configuracion de la GLOBAL solo si se pide algo."""
        files = self.f5t4_repo()
        if global_level is not None or aliases is not None or plans is not None:
            self.f5t3_config(plans, level=global_level, aliases=aliases)
        return files

    def f9t1_synthetic(self, files=None):
        files = dict(LEVEL_SAMPLE) if files is None else files
        self.make_source(files)
        return files

    def f9t1_state_bytes(self, files, roles, hashes, level, table):
        """El estado esperado del proyecto segun las referencias independientes (levels_ref y aliases_ref)."""
        manifest = json.loads(read(self.src, "install-manifest.json"))
        wanted = {"agents/%s.md" % r for r in roles}
        sub = {"files": [e for e in manifest["files"] if e["path"] in wanted]}
        if ar.effective(table):
            return ar.state_for3(sub, hashes, level, {rel: ar.dest_for(rel, table) for rel in wanted})
        return lr.state_for(sub, hashes, level)

    def f9t1_check_copies(self, files, project, level, roles, table=None, plans=None):
        """El arbol del proyecto es exactamente la configuracion, el estado y las copias esperadas, byte a byte, y ninguna copia lleva hooks:."""
        table = {} if table is None else table
        tree = self.f4_tree(project)
        want_paths = [".claude/" + ar.dest_for("agents/%s.md" % r, table) for r in roles]
        want_paths += [".claude/" + self.F9T1_CONFIG, ".claude/synclayer-manifest.json"]
        self.assertEqual(sorted(tree), sorted(want_paths))
        self.assertEqual(len(tree), len(roles) + 2)
        hashes = {}
        for role in roles:
            rel = "agents/%s.md" % role
            want = pr.expected_bytes(rel, files[rel], level, table, plans)
            self.assertEqual(tree[".claude/" + ar.dest_for(rel, table)], want, rel)
            front = want.decode("utf-8").split("\n---\n")[0]
            self.assertNotIn("hook", front.lower(), rel)
            hashes[rel] = bm.canonical_sha256(want)
        self.assertEqual(tree[".claude/synclayer-manifest.json"], self.f9t1_state_bytes(files, roles, hashes, level, table))

    # P1: sin -Project nada cambia (la red es F4T6_GOLDEN y los casos de regresion; aqui, el contrato estatico).

    def test_f9t1_p2_global_3_project_5_and_global_5_project_1_copy_only_the_five_agents(self):
        roles = self.f9t1_roles()
        self.assertEqual(sorted(roles), sorted([nm.DEVELOPER, nm.RESEARCHER, nm.ANALYST]))
        self.assertEqual(len(roles), mr.PROJECT_COPIES)
        for glevel, plevel in ((3, 5), (5, 1)):
            with self.subTest(global_level=glevel, project_level=plevel):
                shutil.rmtree(self.target, ignore_errors=True)
                files = self.f9t1_real(global_level=glevel)
                self.install_ok()
                before = self.f4_tree(self.target)
                project = self.f9t1_project(plevel, name="proyecto %d" % plevel)
                tmp_before = sorted(os.listdir(self.tmp))
                out, err = self.install_ok("-Project", project)
                # el destino queda byte a byte igual (sin puntero ni estado nuevos) y no aparece ningun respaldo ni carpeta nueva
                self.assertEqual(self.f4_tree(self.target), before)
                self.assertEqual(sorted(os.listdir(self.tmp)), tmp_before)
                self.f9t1_check_copies(files, project, plevel, roles)
                # el agente con guarda, el hook, los textos y las skills no aparecen en el proyecto
                tree = self.f4_tree(project)
                for rel in tree:
                    self.assertFalse(rel.startswith((".claude/rules", ".claude/hooks", ".claude/docs", ".claude/skills", ".claude/synclayer/")), rel)
                    for guarded in nm.GUARDED:
                        self.assertNotEqual(rel, ".claude/agents/%s.md" % guarded)
                    self.assertNotIn("synclayer-source", rel)
                lines = out.splitlines()
                self.assertIn("Destino: " + os.path.join(project, ".claude"), lines)
                self.assertIn("Proyecto: nivel %d (synclayer-config.json del proyecto)" % plevel, lines)
                self.assertFalse([l for l in lines if l.startswith("Nivel:") or l.startswith("Origen:")])
                self.assertIn(self.f9t1_guard_line(), lines)
                self.assertEqual(self.states(out), {"agents/%s.md" % r: "NUEVO" for r in roles})
                self.assertIn("Resumen: NUEVO=%d IGUAL=0 ACTUALIZAR=0 MODIFICADO=0 HUERFANO=0" % mr.PROJECT_COPIES, lines)
                self.assertEqual(len([l for l in lines if l.startswith("Ajuste:")]), 0 if plevel == 5 else mr.PROJECT_COPIES)
                self.assertEqual(self.leftover_temps(), [])
                self.assertEqual([p for dirpath, _d, names in os.walk(project) for p in names if p.endswith(".tmp")], [])

    def test_f9t1_p2_level_5_never_calls_the_renderer(self):
        files = self.f9t1_real()
        self.patch_script("# Alias:", "function ConvertTo-LevelBytes { throw 'no debe llamarse' }")
        project = self.f9t1_project(5)
        self.install_ok("-Project", project)
        self.f9t1_check_copies(files, project, 5, self.f9t1_roles())

    def test_f9t1_p2_levels_1_to_4_use_the_project_cell(self):
        files = self.f9t1_real()
        roles = self.f9t1_roles()
        for level in (1, 2, 3, 4):
            with self.subTest(level=level):
                project = self.f9t1_project(level, name="proyecto n%d" % level)
                out, err = self.install_ok("-Project", project)
                self.f9t1_check_copies(files, project, level, roles)
                ajustes = [l for l in out.splitlines() if l.startswith("Ajuste:")]
                for role in roles:
                    model, effort = self.f4t6_cell(level, role)
                    self.assertIn("Ajuste: agents/%s.md  model: %s  effort: %s" % (role, model, effort), ajustes)
                self.assertEqual(len(ajustes), mr.PROJECT_COPIES)

    # P3: -Project invalido

    def f9t1_expect_rejected(self, project, target=None, extra=(), expect=None):
        for mode in ((), ("-DryRun",)):
            with self.subTest(project=os.path.basename(project), mode=mode):
                before = self.f9t1_snapshot()
                args = ["-Project", project] + list(extra) + list(mode)
                if target is None:
                    code, out, err = self.run_install(*args)
                else:
                    code, out, err = self.run_install("-Target", target, *args, target=False)
                self.assertEqual(code, 1, out + err)
                self.assertIn(expect or "-Project no es valido", err)
                err.encode("ascii")
                self.assertEqual(self.f9t1_snapshot(), before)

    def f9t1_snapshot(self):
        """Todo lo que hay bajo la carpeta temporal salvo HOME (PowerShell escribe ahi su cache de modulos)."""
        return {k: v for k, v in snapshot(self.tmp).items() if k != "home" and not k.startswith("home" + os.sep)}

    def test_f9t1_p3_invalid_project_exit1_without_writing_in_both_modes(self):
        self.f9t1_synthetic()
        os.makedirs(self.target)
        self.f9t1_expect_rejected(os.path.join(self.tmp, "no existe"), expect="la carpeta no existe")
        self.f9t1_expect_rejected(write(self.tmp, "archivo.txt", b"x"), expect="es un archivo")
        unc = os.sep * 2 + "sync-layer-no-existe" + os.sep + "recurso" + os.sep + "p"
        self.f9t1_expect_rejected(unc, expect="UNC")
        if os.name == "nt":
            self.f9t1_expect_rejected(os.path.splitdrive(self.tmp)[0] + os.sep, expect="raiz de una unidad")
        # la carpeta personal (HOME y USERPROFILE temporales de la prueba)
        self.f9t1_expect_rejected(self.home, expect="carpeta personal")
        # dentro de -Target
        inside = os.path.join(self.target, "proy")
        os.makedirs(inside)
        self.f9t1_expect_rejected(inside, expect="esta dentro de -Target")
        # su .claude es -Target, esta dentro de -Target o lo contiene
        proj = self.f9t1_project(5, name="proyecto dos")
        self.f9t1_expect_rejected(proj, target=os.path.join(proj, ".claude"), expect="es -Target")
        sub = os.path.join(proj, ".claude", "sub")
        self.f9t1_expect_rejected(proj, target=sub, expect="contiene a -Target")
        parent = os.path.join(self.tmp, "padre")
        nested = os.path.join(parent, "hijo")
        os.makedirs(nested)
        self.f9t1_expect_rejected(nested, target=parent, expect="esta dentro de -Target")
        # vacio
        for mode in ((), ("-DryRun",)):
            code, out, err = self.run_install("-Project", "   ", *mode)
            self.assertEqual(code, 1, out + err)
            self.assertIn("-Project no puede estar vacio", err)

    def test_f9t1_p3_links_in_the_project_its_dot_claude_or_its_agents_folder_exit1_in_both_modes(self):
        self.f9t1_synthetic()
        os.makedirs(self.target)
        # el propio proyecto
        real = os.path.join(self.tmp, "proyecto real")
        os.makedirs(real)
        link = os.path.join(self.tmp, "proyecto enlace")
        self.make_link_dir(link, real)
        self.addCleanup(lambda: os.path.isdir(link) and os.rmdir(link))
        self.f9t1_expect_rejected(link, expect="punto de reanalisis")
        # su .claude
        proj = os.path.join(self.tmp, "proyecto tres")
        os.makedirs(proj)
        outside = os.path.join(self.tmp, "fuera uno")
        claude = os.path.join(proj, ".claude")
        self.make_link_dir(claude, outside)
        self.addCleanup(lambda: os.path.isdir(claude) and os.rmdir(claude))
        self.f9t1_expect_rejected(proj, expect=".claude es un punto de reanalisis")
        self.assertEqual(os.listdir(outside), [])
        # su .claude/agents
        proj2 = os.path.join(self.tmp, "proyecto cuatro")
        os.makedirs(os.path.join(proj2, ".claude"))
        outside2 = os.path.join(self.tmp, "fuera dos")
        agents = os.path.join(proj2, ".claude", "agents")
        self.make_link_dir(agents, outside2)
        self.addCleanup(lambda: os.path.isdir(agents) and os.rmdir(agents))
        write(os.path.join(proj2, ".claude"), self.F9T1_CONFIG, b'{"level": 5}')
        self.f9t1_expect_rejected(proj2, expect=".claude/agents es un punto de reanalisis")
        self.assertEqual(os.listdir(outside2), [])

    def test_f9t1_p3_the_backup_dir_cannot_be_inside_the_project_and_the_project_is_not_created(self):
        self.f9t1_synthetic()
        project = self.f9t1_project(5)
        before = snapshot(project)
        code, out, err = self.run_install("-Project", project, "-BackupDir", os.path.join(project, "respaldo"))
        self.assertEqual(code, 1, out + err)
        self.assertIn("-BackupDir no puede estar dentro del proyecto", err)
        self.assertEqual(snapshot(project), before)
        self.assertFalse(os.path.exists(self.target))

    def test_f9t1_p3_the_backup_dir_junction_to_the_project_is_rejected_by_identity(self):
        self.f9t1_windows()
        self.f9t1_synthetic()
        project = self.f9t1_project(5)
        link = os.path.join(self.f9t1_links_root(), "respaldo enlace")
        self.f9t1_junction(link, project)
        before = snapshot(project)
        for mode in ((), ("-DryRun",)):
            with self.subTest(mode=mode):
                code, out, err = self.run_install("-Project", project, "-BackupDir", os.path.join(link, "sub"), *mode)
                self.assertEqual(code, 1, out + err)
                self.assertIn("-BackupDir no puede estar dentro del proyecto", err)
                self.assertEqual(snapshot(project), before)
                self.assertFalse(os.path.exists(self.target))

    # P4: configuracion del proyecto

    def test_f9t1_p4_project_config_problems_exit1_with_a_fixed_reason_and_no_echo_in_both_modes(self):
        self.f9t1_synthetic()
        marker = "zzmarker"
        cases = [
            ("falta el archivo", False, "el proyecto no tiene nivel propio"),
            ("vacio {}", b"{}", "falta level"),
            ("aliases", {"level": 3, "aliases": {nm.DEVELOPER: marker}}, "solo se configuran en la global"),
            ("aliases vacio", b'{"level": 3, "aliases": {}}', "solo se configuran en la global"),
            ("plans_dir", {"level": 3, "plans_dir": marker}, "solo se configuran en la global"),
            ("clave desconocida", {"level": 3, marker: 1}, "solo admite level"),
            ("nivel 0", b'{"level": 0}', "level debe ser un entero de 1 a 5"),
            ("nivel 6", b'{"level": 6}', "level debe ser un entero de 1 a 5"),
            ("nivel texto", b'{"level": "3"}', "level debe ser un entero de 1 a 5"),
            ("nivel decimal", b'{"level": 3.5}', "level debe ser un entero de 1 a 5"),
            ("nivel bool", b'{"level": true}', "level debe ser un entero de 1 a 5"),
            ("nivel null", b'{"level": null}', "level debe ser un entero de 1 a 5"),
            ("archivo vacio", b"", "archivo vacio"),
            ("lista", b"[1]", "debe ser un objeto"),
            ("no es json", b"{no es json " + marker.encode("ascii"), "JSON invalido"),
            ("no es utf8", b"\xff\xfe{" + marker.encode("ascii"), "no es UTF-8"),
            ("demasiado grande", b'{"level": 3, "x": "' + b"a" * 70000 + b'"}', "supera"),
            ("__type", b'{"level": 3, "__type": "' + marker.encode("ascii") + b'"}', "__type"),
        ]
        for label, config, reason in cases:
            project = self.f9t1_project(5, name="proyecto cfg", config=config)
            for mode in ((), ("-DryRun",)):
                with self.subTest(case=label, mode=mode):
                    before = snapshot(project)
                    code, out, err = self.run_install("-Project", project, *mode)
                    self.assertEqual(code, 1, out + err)
                    self.assertIn(reason, err)
                    self.assertNotIn(marker, out + err)
                    err.encode("ascii")
                    self.assertEqual(snapshot(project), before)
                    self.assertFalse(os.path.exists(self.target))
            shutil.rmtree(project)
        # sin .claude en el proyecto, y la configuracion como carpeta
        project = self.f9t1_project(5, name="proyecto sin claude", config=False)
        code, out, err = self.run_install("-Project", project)
        self.assertEqual(code, 1, out + err)
        self.assertIn("el proyecto no tiene nivel propio", err)
        self.assertEqual(os.listdir(project), [])
        project = self.f9t1_project(5, name="proyecto carpeta", config=False)
        os.makedirs(os.path.join(project, ".claude", self.F9T1_CONFIG))
        code, out, err = self.run_install("-Project", project)
        self.assertEqual(code, 1, out + err)
        self.assertIn("es una carpeta", err)

    def test_f9t1_p4_a_link_as_the_project_config_exit1_in_both_modes(self):
        self.f9t1_synthetic()
        project = self.f9t1_project(5, name="proyecto enlace cfg", config=False)
        outside = os.path.join(self.tmp, "fuera cfg")
        link = os.path.join(project, ".claude", self.F9T1_CONFIG)
        os.makedirs(os.path.dirname(link))
        self.make_link_dir(link, outside)
        self.addCleanup(lambda: os.path.isdir(link) and os.rmdir(link))
        for mode in ((), ("-DryRun",)):
            with self.subTest(mode=mode):
                code, out, err = self.run_install("-Project", project, *mode)
                self.assertEqual(code, 1, out + err)
                self.assertIn("punto de reanalisis", err)
                self.assertEqual(os.listdir(outside), [])
                self.assertEqual(sorted(os.listdir(os.path.join(project, ".claude"))), [self.F9T1_CONFIG])

    def test_f9t1_p4_the_global_config_is_still_read_and_an_invalid_global_config_stops_the_project_mode(self):
        self.f9t1_synthetic()
        project = self.f9t1_project(5)
        self.write_config(b'{"level": 9}')
        code, out, err = self.run_install("-Project", project)
        self.assertEqual(code, 1, out + err)
        self.assertIn("level debe ser un entero de 1 a 5", err)
        self.assertEqual(sorted(self.f4_tree(project)), [".claude/" + self.F9T1_CONFIG])

    # P5: ninguna copia lleva hooks:; el conjunto se calcula del frontmatter

    def test_f9t1_p5_the_copied_set_is_computed_from_the_real_agents_frontmatter(self):
        roles = self.f9t1_roles()
        self.assertEqual(sorted(roles), sorted([nm.DEVELOPER, nm.RESEARCHER, nm.ANALYST]))
        for guarded in (nm.QA, nm.PLANNER, nm.WRITER):
            self.assertNotIn(guarded, roles)
        self.assertEqual(len(roles), mr.PROJECT_COPIES)
        # los agentes excluidos son, justamente, los de LevelAgents con bloque hooks: (los que names.GUARDED nombra)
        excluded = [r for r in lr.read_ps_list("LevelAgents") if r not in roles]
        self.assertEqual(sorted(excluded), sorted(r for r in nm.LEVEL_ROLES if r in nm.GUARDED))
        for guarded in excluded:
            self.assertTrue([l for l in lr.repo_frontmatter(guarded) if l.startswith("hooks:")], guarded)
        self.assertEqual(mr.PROJECT_TREE, mr.PROJECT_COPIES + 2)

    def test_f9t1_p5_no_copy_carries_hooks_at_the_five_levels_with_and_without_aliases(self):
        roles = self.f9t1_roles()
        for aliases in (None, dict(self.ALIAS_NINE)):
            for level in (1, 2, 3, 4, 5):
                with self.subTest(level=level, aliases=bool(aliases)):
                    shutil.rmtree(self.target, ignore_errors=True)
                    files = self.f9t1_real(aliases=aliases)
                    project = self.f9t1_project(level, name="proyecto h%d%s" % (level, "a" if aliases else "s"))
                    self.install_ok("-Project", project)
                    table = aliases or {}
                    self.f9t1_check_copies(files, project, level, roles, table)
                    self.assertFalse(os.path.exists(os.path.join(project, ".claude", "agents", nm.QA + ".md")))
                    if aliases:
                        self.assertFalse(os.path.exists(os.path.join(project, ".claude", "agents", aliases[nm.QA] + ".md")))

    def test_f9t1_p5_the_set_comes_from_the_origin_frontmatter_not_from_a_fixed_list_of_names(self):
        # el desarrollador gana un bloque hooks: y el agente de pruebas lo pierde: el conjunto copiado cambia
        files = dict(LEVEL_SAMPLE)
        files["agents/%s.md" % nm.DEVELOPER] = agent_md(nm.DEVELOPER, "sonnet", after=QA_HOOKS)
        files["agents/%s.md" % nm.QA] = agent_md(nm.QA, "sonnet")
        self.f9t1_synthetic(files)
        project = self.f9t1_project(5)
        out, err = self.install_ok("-Project", project)
        want = {"agents/%s.md" % r for r in (nm.PLANNER, nm.WRITER, nm.RESEARCHER, nm.ANALYST, nm.QA)}
        self.assertEqual(set(self.states(out)), want)
        self.assertEqual(sorted(self.f4_tree(project)),
                         sorted([".claude/" + r for r in want] + [".claude/" + self.F9T1_CONFIG, ".claude/synclayer-manifest.json"]))

    def test_f9t1_p5_a_frontmatter_that_cannot_be_understood_is_exit1_before_writing(self):
        files = dict(LEVEL_SAMPLE)
        files["agents/%s.md" % nm.PLANNER] = b"sin frontmatter\n"
        self.f9t1_synthetic(files)
        project = self.f9t1_project(5)
        before = snapshot(project)
        for mode in ((), ("-DryRun",)):
            code, out, err = self.run_install("-Project", project, *mode)
            self.assertEqual(code, 1, out + err)
            self.assertIn("no se puede leer el frontmatter de agents/%s.md" % nm.PLANNER, err)
            self.assertEqual(snapshot(project), before)

    # P6: alias y carpeta de planes de la global

    def test_f9t1_p6_nine_aliases_and_a_plans_folder_in_the_global_go_to_the_five_copies(self):
        roles = self.f9t1_roles()
        table = dict(self.ALIAS_NINE)
        files = self.f9t1_real(global_level=1, aliases=table, plans=PLANS_DIR)
        project = self.f9t1_project(3)
        out, err = self.install_ok("-Project", project)
        self.f9t1_check_copies(files, project, 3, roles, table, PLANS_DIR)
        state = json.loads(read(os.path.join(project, ".claude"), "synclayer-manifest.json"))
        self.assertEqual(state["schema"], 3)
        self.assertEqual(len(state["files"]), mr.PROJECT_COPIES)
        for entry in state["files"]:
            self.assertEqual(entry["dest"], ar.dest_for(entry["path"], table))
            self.assertEqual(entry["level"], 3)
        for role in roles:
            front = read(os.path.join(project, ".claude"), "agents/%s.md" % table[role]).decode("utf-8").split("\n---\n")[0]
            self.assertEqual(front.count("\nname: %s\n" % table[role]), 1, role)
            self.assertNotIn("\nname: %s\n" % role, front)
            self.assertFalse(os.path.exists(os.path.join(project, ".claude", "agents", role + ".md")), role)
        # los agentes de planes y de documentacion llevan guarda: no se copian, ni con su rol ni con su alias
        for guarded in (nm.PLANNER, nm.WRITER):
            for name in (guarded, table[guarded]):
                self.assertFalse(os.path.exists(os.path.join(project, ".claude", "agents", name + ".md")), name)
        lines = out.splitlines()
        for line in alias_lines(table):
            self.assertIn(line, lines)
        self.assertIn("Planes: " + PLANS_DIR, lines)
        # el nivel 1 de la global no cuenta: el proyecto esta en 3 (Ajuste: lleva la ruta de destino y la celda del ROL)
        model, effort = self.f4t6_cell(3, nm.DEVELOPER)
        self.assertIn("Ajuste: agents/%s.md  model: %s  effort: %s" % (table[nm.DEVELOPER], model, effort), lines)
        self.assertIn("lo esperado para el nivel 3, los alias y la carpeta de planes", out)

    # P6b: la carpeta de planes se aplica al cuerpo de una copia (fixture sintetico: ninguna copia real trae docs/plans/)

    F9T1_PLANS_BODY = b"Planes en `docs/plans/AAAA-MM-DD-<tema>.md`.\n"

    def f9t1_plans_files(self):
        files = dict(LEVEL_SAMPLE)
        rel = "agents/%s.md" % nm.DEVELOPER
        files[rel] = files[rel] + self.F9T1_PLANS_BODY
        return files, rel

    def test_f9t1_p6b_the_plans_folder_is_applied_to_the_body_of_a_project_copy(self):
        files, rel = self.f9t1_plans_files()
        self.f9t1_synthetic(files)
        self.f5t3_config(PLANS_DIR, level=1)
        project = self.f9t1_project(5)
        out, err = self.install_ok("-Project", project)
        body = read(os.path.join(project, ".claude"), rel).decode("utf-8")
        self.assertIn(PLANS_DIR + "/AAAA-MM-DD-<tema>.md", body)
        self.assertNotIn("docs/plans/", body)
        self.assertIn("Planes: " + PLANS_DIR, out.splitlines())
        self.f9t1_check_copies(files, project, 5, self.f9t1_roles_synthetic(), plans=PLANS_DIR)

    def test_f9t1_p6b_mutant_without_the_planes_block_makes_the_case_fail(self):
        files, rel = self.f9t1_plans_files()
        self.f9t1_synthetic(files)
        # mutante: sin carpeta efectiva el bloque # Planes: no transforma nada
        self.patch_script("# Planes:", "$plansEffective = $null")
        self.f5t3_config(PLANS_DIR, level=1)
        project = self.f9t1_project(5)
        out, err = self.install_ok("-Project", project)
        body = read(os.path.join(project, ".claude"), rel).decode("utf-8")
        self.assertNotIn(PLANS_DIR + "/AAAA-MM-DD-<tema>.md", body)
        self.assertIn("docs/plans/", body)

    # P7: clasificacion y respaldo

    def f9t1_roles_synthetic(self):
        return [nm.PLANNER, nm.DEVELOPER, nm.WRITER, nm.RESEARCHER, nm.ANALYST]

    def test_f9t1_p7_reapplying_is_five_igual_and_writes_nothing(self):
        self.f9t1_synthetic()
        project = self.f9t1_project(3)
        self.install_ok("-Project", project)
        before = snapshot(project)
        parent = sorted(os.listdir(self.tmp))
        out, err = self.install_ok("-Project", project)
        self.assertEqual(set(self.states(out).values()), {"IGUAL"})
        self.assertEqual(len(self.states(out)), len(self.f9t1_roles_synthetic()))
        self.assertIn("Instalacion terminada: escritos=0 IGUAL=%d." % len(self.f9t1_roles_synthetic()), out.splitlines())
        self.assertNotIn("Recordatorio", out)
        self.assertEqual(snapshot(project), before)
        self.assertEqual(sorted(os.listdir(self.tmp)), parent)
        self.assertFalse(os.path.exists(self.target))

    def test_f9t1_p7_changing_the_project_level_updates_only_where_the_cell_changes_and_backs_up_next_to_target(self):
        files = self.f9t1_synthetic()
        roles = self.f9t1_roles_synthetic()
        project = self.f9t1_project(3)
        self.install_ok("-Project", project)
        write(os.path.join(project, ".claude"), self.F9T1_CONFIG, b'{"level": 4}')
        out, err = self.install_ok("-Project", project)
        st = self.states(out)
        changed = [r for r in roles if self.f4t6_cell(3, r) != self.f4t6_cell(4, r)]
        self.assertTrue(changed and len(changed) < len(roles))
        for r in roles:
            self.assertEqual(st["agents/%s.md" % r], "ACTUALIZAR" if r in changed else "IGUAL", r)
        self.assertIn("Nivel anterior: 3", out.splitlines())
        backups = [n for n in os.listdir(self.tmp) if n.startswith(os.path.basename(self.target) + "-backup-")]
        self.assertEqual(len(backups), 1)
        saved = self.f4_tree(os.path.join(self.tmp, backups[0]))
        self.assertEqual(sorted(saved), sorted(["agents/%s.md" % r for r in changed] + ["synclayer-manifest.json"]))
        self.assertFalse([p for p in os.listdir(os.path.join(project, ".claude")) if "backup" in p])
        self.assertFalse(os.path.exists(self.target))
        self.f9t1_check_copies(files, project, 4, roles)

    def test_f9t1_p7_a_new_origin_updates_the_copy(self):
        files = self.f9t1_synthetic()
        roles = self.f9t1_roles_synthetic()
        project = self.f9t1_project(5)
        self.install_ok("-Project", project)
        files["agents/%s.md" % nm.PLANNER] = agent_md(nm.PLANNER, "claude-fable-5-2") + b"Una linea mas.\n"
        self.f9t1_synthetic(files)
        out, err = self.install_ok("-Project", project, "-BackupDir", os.path.join(self.tmp, "respaldo"))
        st = self.states(out)
        self.assertEqual(st["agents/%s.md" % nm.PLANNER], "ACTUALIZAR")
        self.assertEqual(sorted(v for v in st.values()), ["ACTUALIZAR"] + ["IGUAL"] * 4)
        self.f9t1_check_copies(files, project, 5, roles)

    def test_f9t1_p7_an_edited_copy_or_an_own_agent_with_that_name_is_modificado_exit3_and_untouched(self):
        files = self.f9t1_synthetic()
        roles = self.f9t1_roles_synthetic()
        rel = "agents/%s.md" % nm.DEVELOPER
        # editar una copia a mano
        project = self.f9t1_project(3, name="proyecto editado")
        self.install_ok("-Project", project)
        write(os.path.join(project, ".claude"), rel, b"editado a mano\n")
        before = snapshot(project)
        for mode in ((), ("-DryRun",)):
            code, out, err = self.run_install("-Project", project, *mode)
            self.assertEqual(code, 3, out + err)
            self.assertEqual(self.states(out)[rel], "MODIFICADO")
            self.assertIn(rel, err)
            self.assertEqual(snapshot(project), before)
        # un agente propio con el nombre de una copia, sin estado
        own = self.f9t1_project(5, name="proyecto propio")
        write(os.path.join(own, ".claude"), rel, b"mi agente\n")
        before = snapshot(own)
        for mode in ((), ("-DryRun",)):
            code, out, err = self.run_install("-Project", own, *mode)
            self.assertEqual(code, 3, out + err)
            self.assertEqual(self.states(out)[rel], "MODIFICADO")
            self.assertEqual(snapshot(own), before)
        # con -Force se sobrescribe con respaldo junto a -Target, nunca dentro del proyecto
        out, err = self.install_ok("-Project", own, "-Force")
        self.f9t1_check_copies(files, own, 5, roles)
        backups = [n for n in os.listdir(self.tmp) if n.startswith(os.path.basename(self.target) + "-backup-")]
        self.assertEqual(len(backups), 1)
        self.assertEqual(read(os.path.join(self.tmp, backups[0]), rel), b"mi agente\n")

    def test_f9t1_p7_an_unreadable_project_state_never_gives_actualizar(self):
        self.f9t1_synthetic()
        roles = self.f9t1_roles_synthetic()
        project = self.f9t1_project(3)
        self.install_ok("-Project", project)
        write(os.path.join(project, ".claude"), "synclayer-manifest.json", b"{no es json")
        write(os.path.join(project, ".claude"), self.F9T1_CONFIG, b'{"level": 4}')
        code, out, err = self.run_install("-Project", project, "-DryRun")
        self.assertEqual(code, 3, out + err)
        self.assertNotIn("ACTUALIZAR", set(self.states(out).values()))
        self.assertIn("no se pudo leer o no es valido", err)
        self.assertIn("MODIFICADO", set(self.states(out).values()))

    def test_f9t1_p7_changing_the_global_aliases_leaves_the_old_copy_as_a_renamed_orphan(self):
        table = dict(self.ALIAS_NINE)
        self.f9t1_real(aliases=table)
        project = self.f9t1_project(5)
        self.install_ok("-Project", project)
        new = dict(table)
        new[nm.DEVELOPER] = "otro-dev"
        self.f5t3_config(None, aliases=new)
        out, err = self.install_ok("-Project", project)
        st = self.states(out)
        self.assertEqual(st["agents/%s.md" % table[nm.DEVELOPER]], "HUERFANO")
        self.assertEqual(st["agents/otro-dev.md"], "NUEVO")
        self.assertIn("agents/%s.md es el nombre anterior de agents/otro-dev.md" % table[nm.DEVELOPER], err)
        # nunca se borra: la copia vieja sigue ahi
        self.assertTrue(os.path.isfile(os.path.join(project, ".claude", "agents", table[nm.DEVELOPER] + ".md")))
        tree = self.f4_tree(project)
        self.assertIn(".claude/agents/otro-dev.md", tree)

    def test_f9t1_p7_changing_the_global_level_and_reapplying_the_project_is_five_igual(self):
        files = self.f9t1_real(global_level=3)
        roles = self.f9t1_roles()
        self.install_ok()
        project = self.f9t1_project(5)
        self.install_ok("-Project", project)
        before = snapshot(project)
        for glevel in (1, 5):
            self.f5t3_config(None, level=glevel)
            out, err = self.install_ok("-Project", project)
            self.assertEqual(set(self.states(out).values()), {"IGUAL"})
            self.assertEqual(len(self.states(out)), mr.PROJECT_COPIES)
            self.assertEqual(snapshot(project), before)
        self.f9t1_check_copies(files, project, 5, roles)

    # DryRun, recordatorio y salida

    def test_f9t1_dryrun_writes_nothing_and_prints_no_reminder_and_the_real_run_prints_it(self):
        self.f9t1_synthetic()
        project = self.f9t1_project(3)
        before = snapshot(project)
        parent = sorted(os.listdir(self.tmp))
        code, out, err = self.run_install("-Project", project, "-DryRun")
        self.assertEqual(code, 0, out + err)
        self.assertEqual(snapshot(project), before)
        self.assertEqual(sorted(os.listdir(self.tmp)), parent)
        self.assertEqual(set(self.states(out).values()), {"NUEVO"})
        self.assertIn("Modo: -DryRun (no se escribe nada)", out)
        self.assertNotIn("Recordatorio", out)
        self.assertFalse(os.path.exists(os.path.join(project, ".claude", "agents")))
        out, err = self.install_ok("-Project", project)
        lines = out.splitlines()
        self.assertIn("Recordatorio: reinicia las sesiones de Claude Code abiertas en este proyecto; no ven agentes nuevos o modificados.", lines)
        for gitignore in ("  .claude/agents/", "  .claude/synclayer-config.json", "  .claude/synclayer-manifest.json"):
            self.assertIn(gitignore, lines)
        self.assertTrue([l for l in lines if "decide si versionas" in l and ".gitignore" in l])
        self.assertFalse([l for l in lines if "settings.json" in l or "CLAUDE.md" in l])
        # el instalador no toca git ni .gitignore
        self.assertFalse(os.path.exists(os.path.join(project, ".gitignore")))
        self.assertFalse(os.path.exists(os.path.join(project, ".git")))
        self.assertIn("Instalacion terminada: escritos=5 IGUAL=0.", lines)
        for stream in (out, err):
            self.assertNotIn("aviso: -Target no es", stream)
            self.assertNotIn("hooks/agent_guard.py", stream)

    def test_f9t1_nothing_is_written_or_backed_up_inside_target_even_with_force_and_a_populated_target(self):
        self.f9t1_synthetic()
        for rel, data in LEVEL_SAMPLE.items():
            write(self.target, rel, data)
        write(self.target, "agents/ajeno.md", b"ajeno")
        write(self.target, self.F9T1_CONFIG, b'{"level": 2}')
        before = snapshot(self.target)
        project = self.f9t1_project(4)
        write(os.path.join(project, ".claude"), "agents/%s.md" % nm.PLANNER, b"mio\n")
        self.install_ok("-Project", project, "-Force")
        self.assertEqual(snapshot(self.target), before)


    # --- Fase 9, T1, correcciones de la revision: carpetas por identidad, TOCTOU del proyecto, hooks conservador, estado no confiable,
    # tope de tamano, avisos de agentes con guarda y texto del exit 3 en modo proyecto. Solo carpetas temporales (las junctions, en otra
    # carpeta temporal: una junction a la temporal dentro de ella haria un bucle al recorrerla).

    def f9t1_script_text(self):
        with open(SCRIPT, "rb") as f:
            return f.read().decode("ascii").replace("\r\n", "\n")

    def f9t1_windows(self):
        if os.name != "nt":
            self.skipTest("las junctions y los nombres cortos 8.3 son de Windows")

    def f9t1_links_root(self):
        root = tempfile.mkdtemp(prefix="sl-enlaces ")
        self.addCleanup(shutil.rmtree, root, True)
        return root

    def f9t1_junction(self, link, target):
        """Junction de Windows; se quita ANTES de borrar la carpeta que la contiene (rmdir de una junction no entra en ella)."""
        self.make_link_dir(link, target)
        self.addCleanup(lambda: os.path.isdir(link) and os.rmdir(link))

    def f9t1_neutralize(self, old, new):
        """Cambia UNA linea de la copia del script de prueba (para comprobar que la capa de identidad atrapa por si sola lo que las
        reglas de texto ya atrapaban)."""
        path = os.path.join(self.src, "install.ps1")
        with open(path, "rb") as f:
            content = f.read().decode("ascii")
        self.assertEqual(content.count(old), 1, old)
        with open(path, "wb") as f:
            f.write(content.replace(old, new).encode("ascii"))

    def f9t1_short_path(self, path):
        import ctypes
        buf = ctypes.create_unicode_buffer(1024)
        n = ctypes.windll.kernel32.GetShortPathNameW(path, buf, 1024)
        return buf.value if n else None

    RULE_DOT = "        if ($part.Length -gt 0 -and ($part.EndsWith('.', $ord) -or $part.EndsWith(' ', $ord))) {"
    RULE_SHORT = "        if ([regex]::IsMatch($part, '~[0-9]')) { return 'un componente de la ruta tiene forma de nombre corto (~digito)' }"
    RULE_ANCESTORS = "        if (Test-IsReparse $walk) {"

    def test_f9t1_p3_identity_a_trailing_dot_or_space_in_a_component_is_rejected(self):
        self.f9t1_windows()
        self.f9t1_synthetic()
        os.makedirs(self.target)
        self.f9t1_expect_rejected(self.home + ".", expect="termina en punto o espacio")
        self.f9t1_expect_rejected(self.home + " ")
        proj = self.f9t1_project(5, name="proyecto punto")
        self.f9t1_expect_rejected(proj + ".", expect="termina en punto o espacio")

    def test_f9t1_p3_identity_a_short_8_3_name_is_rejected(self):
        self.f9t1_windows()
        self.f9t1_synthetic()
        os.makedirs(self.target)
        # simulado (siempre): la regla de forma actua antes de comprobar que la carpeta exista, asi que no depende del volumen
        self.f9t1_expect_rejected(os.path.join(self.tmp, "PROYEC~1"), expect="nombre corto")
        # real: solo si el volumen genera nombres cortos (aqui si; en uno sin 8.3 la forma corta es igual a la larga y solo corre lo anterior)
        short = self.f9t1_short_path(self.home)
        if short and short.lower() != self.home.lower():
            self.f9t1_expect_rejected(short, expect="nombre corto")
            proj = self.f9t1_project(5, name="proyecto con nombre largo para el corto")
            self.f9t1_expect_rejected(self.f9t1_short_path(proj), expect="nombre corto")

    def test_f9t1_p3_identity_a_junction_in_a_parent_folder_is_rejected_even_when_it_leads_to_the_personal_folder(self):
        self.f9t1_windows()
        self.f9t1_synthetic()
        os.makedirs(self.target)
        link = os.path.join(self.f9t1_links_root(), "Documents and Settings")
        self.f9t1_junction(link, self.tmp)
        # el perfil visto a traves de la junction (la forma de C:\Documents and Settings\<usuario>)
        self.f9t1_expect_rejected(os.path.join(link, "home"), expect="carpetas superiores")
        # y un proyecto corriente alcanzado por esa junction
        proj = self.f9t1_project(5, name="proyecto por junction")
        self.f9t1_expect_rejected(os.path.join(link, os.path.basename(proj)), expect="carpetas superiores")

    def test_f9t1_p3_identity_alone_catches_the_personal_folder_by_dot_short_name_or_parent_junction(self):
        # Sin las reglas de forma ni la de carpetas superiores, solo la comparacion por IDENTIDAD con HOME y USERPROFILE: debe rechazar igual.
        self.f9t1_windows()
        self.f9t1_synthetic()
        os.makedirs(self.target)
        self.f9t1_neutralize(self.RULE_DOT, "        if ($false) {")
        self.f9t1_neutralize(self.RULE_SHORT, "        if ($false) { return 'x' }")
        self.f9t1_neutralize(self.RULE_ANCESTORS, "        if ($false) {")
        self.f9t1_expect_rejected(self.home + ".", expect="carpeta personal")
        short = self.f9t1_short_path(self.home)
        if short and short.lower() != self.home.lower():
            self.f9t1_expect_rejected(short, expect="carpeta personal")
        link = os.path.join(self.f9t1_links_root(), "Documents and Settings")
        self.f9t1_junction(link, self.tmp)
        self.f9t1_expect_rejected(os.path.join(link, "home"), expect="carpeta personal")

    def test_f9t1_p3_a_project_that_contains_the_personal_folder_or_target_is_rejected_with_its_own_reasons(self):
        self.f9t1_synthetic()
        # contiene a HOME y a -Target (la temporal de la prueba los tiene dentro)
        self.f9t1_expect_rejected(self.tmp, expect="contiene la carpeta personal")
        # contiene a -Target pero no a HOME: motivo propio, no el del respaldo
        parent = os.path.join(self.tmp, "padre dos")
        os.makedirs(parent)
        inner = os.path.join(parent, "destino dos")
        for mode in ((), ("-DryRun",)):
            code, out, err = self.run_install("-Target", inner, "-Project", parent, *mode, target=False)
            self.assertEqual(code, 1, out + err)
            self.assertIn("el proyecto contiene a -Target", err)
            self.assertNotIn("BackupDir", err)
            self.assertFalse(os.path.exists(inner))
        if os.name == "nt":
            # lo mismo por identidad: -Target alcanzado por una junction que lleva al proyecto
            link = os.path.join(self.f9t1_links_root(), "enlace")
            self.f9t1_junction(link, parent)
            self.f9t1_expect_rejected(parent, target=os.path.join(link, "otro"), expect="el proyecto contiene a -Target")
            # y -Target dentro de .claude por una junction que lleva a .claude
            proj = self.f9t1_project(5, name="proyecto con junction al claude")
            link2 = os.path.join(self.f9t1_links_root(), "enlace claude")
            self.f9t1_junction(link2, os.path.join(proj, ".claude"))
            self.f9t1_expect_rejected(proj, target=os.path.join(link2, "sub"), expect="su carpeta .claude contiene a -Target")
            self.f9t1_expect_rejected(proj, target=link2, expect="es -Target")

    def test_f9t1_p3_a_project_inside_a_target_reached_by_a_junction_is_rejected_by_identity(self):
        self.f9t1_windows()
        self.f9t1_synthetic()
        root = os.path.join(self.f9t1_links_root(), "equis")
        project = os.path.join(root, "destino tres", "proyecto dentro")
        os.makedirs(os.path.join(project, ".claude"))
        write(os.path.join(project, ".claude"), self.F9T1_CONFIG, b'{"level": 5}')
        link = os.path.join(self.f9t1_links_root(), "enlace destino")
        self.f9t1_junction(link, root)
        self.f9t1_expect_rejected(project, target=os.path.join(link, "destino tres"), expect="esta dentro de -Target")

    def test_f9t1_p3_a_dot_claude_with_marks_of_a_global_install_is_rejected(self):
        self.f9t1_synthetic()
        for mark in ("synclayer-source.json", "hooks/agent_guard.py", "rules/agentes.md"):
            project = self.f9t1_project(5, name="proyecto marca " + mark.replace("/", "-"))
            write(os.path.join(project, ".claude"), mark, b"x")
            self.f9t1_expect_rejected(project, expect="instalacion global")
        # un .claude con sus propios archivos que no son marcas no se rechaza por esto
        project = self.f9t1_project(5, name="proyecto sin marcas")
        write(os.path.join(project, ".claude"), "settings.json", b"{}")
        write(os.path.join(project, ".claude"), "hooks/otro.py", b"x")
        self.install_ok("-Project", project, "-DryRun")

    def test_f9t1_toctou_the_reparse_checks_start_at_the_project_folder_not_at_dot_claude(self):
        text = self.f9t1_script_text()
        self.assertNotIn("Find-Reparse $WriteRoot", text)
        self.assertEqual(text.count("$ReparseRoot = $ProjectFull\n"), 1)
        self.assertEqual(text.count("$ReparsePre = '.claude/'\n"), 1)

    def test_f9t1_toctou_replacing_the_project_by_a_junction_after_validating_fails_closed_without_writing_through_it(self):
        self.f9t1_windows()
        self.f9t1_synthetic()
        project = self.f9t1_project(5, name="proyecto cambiado")
        real = project + " real"
        self.addCleanup(lambda: os.path.isjunction(project) and os.rmdir(project))
        # entre validar y escribir (antes del Paso 7) la carpeta del proyecto pasa a ser una junction a otra carpeta
        self.patch_script("# Paso 6:", "[System.IO.Directory]::Move($ProjectFull, ($ProjectFull + ' real'))\n"
                          "cmd /c mklink /J $ProjectFull ($ProjectFull + ' real') | Out-Null")
        code, out, err = self.run_install("-Project", project)
        self.assertTrue(os.path.isjunction(project), "la prueba no logro poner la junction: " + out + err)
        self.assertEqual(code, 4, out + err)
        self.assertIn("punto de reanalisis", err)
        # nada se escribio a traves de la junction: la carpeta real conserva solo su configuracion
        self.assertEqual(sorted(self.f4_tree(real)), [".claude/" + self.F9T1_CONFIG])
        self.assertFalse(os.path.exists(os.path.join(real, ".claude", "agents")))

    def test_f9t1_p5_conservative_hooks_criterion_any_frontmatter_line_with_the_word_hook_excludes_the_agent(self):
        variants = ["hooks\t:", "Hooks:", '"hooks":', "'hooks' :", "  hooks:", "\thooks:", "HOOKS :", "x-hook: algo", "hooks :  # comentario",
                    "hooks:\t"]
        expected = {"agents/%s.md" % r for r in (nm.PLANNER, nm.WRITER, nm.RESEARCHER, nm.ANALYST, nm.QA)}
        count = 0
        for crlf in (False, True):
            for line in variants:
                count += 1
                with self.subTest(line=line, crlf=crlf):
                    files = dict(LEVEL_SAMPLE)
                    files["agents/%s.md" % nm.DEVELOPER] = agent_md(nm.DEVELOPER, "sonnet", after=[line])
                    files["agents/%s.md" % nm.QA] = agent_md(nm.QA, "sonnet")
                    self.make_source(files, crlf=crlf)
                    project = self.f9t1_project(5, name="proyecto hook %d" % count)
                    out, err = self.install_ok("-Project", project)
                    self.assertEqual(set(self.states(out)), expected)
                    self.assertFalse(os.path.exists(os.path.join(project, ".claude", "agents", nm.DEVELOPER + ".md")))
                    self.assertIn(self.f9t1_guard_line([nm.DEVELOPER]), out.splitlines())

    def test_f9t1_p5_an_agent_without_hook_in_its_frontmatter_is_not_excluded_even_with_the_word_in_the_body(self):
        files = dict(LEVEL_SAMPLE)
        files["agents/%s.md" % nm.DEVELOPER] = agent_md(nm.DEVELOPER, "sonnet") + b"hooks: esto es el cuerpo, no el frontmatter\n"
        self.f9t1_synthetic(files)
        project = self.f9t1_project(5)
        out, err = self.install_ok("-Project", project)
        self.assertEqual(self.states(out)["agents/%s.md" % nm.DEVELOPER], "NUEVO")
        self.assertEqual(len(self.states(out)), len(self.f9t1_roles_synthetic()))

    def test_f9t1_p5_the_output_bytes_of_every_copy_are_checked_for_hook_before_writing(self):
        # el origen no lleva hook, pero un alias con esa palabra la mete en name: de la copia: exit 1 antes de escribir, en los dos modos
        self.f9t1_synthetic()
        self.f5t3_config(None, aliases={nm.PLANNER: "mi-hook"})
        project = self.f9t1_project(5)
        before = snapshot(project)
        for mode in ((), ("-DryRun",)):
            code, out, err = self.run_install("-Project", project, *mode)
            self.assertEqual(code, 1, out + err)
            self.assertIn("lleva hook en su frontmatter", err)
            self.assertEqual(snapshot(project), before)

    def test_f9t1_p4_an_untrusted_project_state_is_treated_as_absent_with_a_fixed_reason_and_no_echo(self):
        self.f9t1_synthetic()
        marker = "zzmarker"
        project = self.f9t1_project(3)
        self.install_ok("-Project", project)
        claude = os.path.join(project, ".claude")
        base = json.loads(read(claude, "synclayer-manifest.json"))
        entry = dict(base["files"][0])

        def with_entries(paths):
            data = json.loads(json.dumps(base))
            for path in paths:
                extra = dict(entry)
                extra["path"] = path
                data["files"].append(extra)
            return data

        reason = "no se pudo leer o no es valido (motivo no mostrado en modo proyecto)"
        cases = [
            ("fuera de agents", with_entries(["rules/agentes.md"])),
            ("mas de doce", with_entries(["agents/a%02d.md" % i for i in range(8)])),
            ("ruta de mas de 74", with_entries(["agents/" + "a" * 70 + ".md"])),
            ("ruta con marcador", with_entries(["agents/../" + marker])),
            ("ruta fuera de la lista con marcador", with_entries(["otra/" + marker + ".md"])),
        ]
        for label, data in cases:
            with self.subTest(case=label):
                write(claude, "synclayer-manifest.json", (json.dumps(data, indent=2) + "\n").encode("ascii"))
                before = snapshot(project)
                code, out, err = self.run_install("-Project", project, "-DryRun")
                self.assertEqual(code, 0, out + err)
                self.assertIn(reason, err)
                self.assertNotIn(marker, out + err)
                self.assertNotIn("ACTUALIZAR", set(self.states(out).values()))
                self.assertEqual(snapshot(project), before)
        # F11 T3 (H2): doce entradas con nombres arbitrarios ya no son un estado valido: solo vale un rol de copia (ver test_f11t3_*)
        write(claude, "synclayer-manifest.json", (json.dumps(with_entries(["agents/a%02d.md" % i for i in range(7)]), indent=2) + "\n").encode("ascii"))
        code, out, err = self.run_install("-Project", project, "-DryRun")
        self.assertEqual(code, 0, out + err)
        self.assertIn(reason, err)
        self.assertNotIn("HUERFANO", set(self.states(out).values()))

    def f11t3_state_case(self, mutate, aliases=None):
        """Instala el proyecto con el repositorio real, deja que `mutate(data)` cambie el estado y devuelve (project, code, out, err) de un -DryRun."""
        self.f9t1_real(aliases=aliases)
        project = self.f9t1_project(3)
        self.install_ok("-Project", project)
        claude = os.path.join(project, ".claude")
        data = json.loads(read(claude, "synclayer-manifest.json"))
        mutate(data)
        write(claude, "synclayer-manifest.json", (json.dumps(data, indent=2) + "\n").encode("ascii"))
        before = snapshot(project)
        code, out, err = self.run_install("-Project", project, "-DryRun")
        self.assertEqual(snapshot(project), before)
        return project, code, out, err

    F11T3_REASON = "no se pudo leer o no es valido (motivo no mostrado en modo proyecto)"

    def f11t3_entry(self, data, role=nm.DEVELOPER):
        """La entrada del estado por `path` (la del rol con alias vigente en estos casos), no por posicion: el orden es el del manifiesto."""
        found = [e for e in data["files"] if e["path"] == "agents/%s.md" % role]
        self.assertEqual(len(found), 1, role)
        return found[0]

    def test_f11t3_r9_a_project_state_with_an_entry_that_is_not_a_copy_role_is_absent(self):
        marker = "zzmarker"
        guarded = "agents/%s.md" % nm.QA
        cases = [
            ("rol con guarda en lugar de uno de copia", lambda d: d["files"][0].update(path=guarded)),
            ("rol con guarda de mas", lambda d: d["files"].append(dict(d["files"][0], path=guarded))),
            ("seis entradas", lambda d: d["files"].append(dict(d["files"][0], path="agents/otro.md"))),
            ("nombre inventado con marcador", lambda d: d["files"][0].update(path="agents/" + marker + ".md")),
            ("rol fijo (fuera de LevelAgents)", lambda d: d["files"][0].update(path="agents/%s.md" % nm.REVIEWER)),
            ("rol fijo de mas", lambda d: d["files"].append(dict(d["files"][0], path="agents/%s.md" % nm.REVIEWER))),
        ]
        for label, mutate in cases:
            with self.subTest(case=label):
                shutil.rmtree(self.target, ignore_errors=True)
                project, code, out, err = self.f11t3_state_case(mutate)
                self.assertEqual(code, 0, out + err)
                self.assertIn(self.F11T3_REASON, err)
                self.assertNotIn(marker, out + err)
                self.assertNotIn("ACTUALIZAR", set(self.states(out).values()))
                self.assertNotIn("HUERFANO", set(self.states(out).values()))

    def test_f11t3_r9_a_repeated_role_is_absent_too(self):
        """Cobertura, no prueba del codigo de T3: un path repetido ya lo rechaza Get-ManifestEntries antes de la regla del subconjunto."""
        project, code, out, err = self.f11t3_state_case(lambda d: d["files"].append(dict(d["files"][0])))
        self.assertEqual(code, 0, out + err)
        self.assertIn(self.F11T3_REASON, err)

    def test_f11t3_r9_with_aliases_a_not_copy_entry_is_absent_too(self):
        guarded = "agents/%s.md" % nm.QA
        project, code, out, err = self.f11t3_state_case(lambda d: self.f11t3_entry(d).update(path=guarded, dest="agents/" + "zz" + ".md"),
                                                        aliases={nm.DEVELOPER: "mapa"})
        self.assertEqual(code, 0, out + err)
        self.assertIn(self.F11T3_REASON, err)

    def test_f11t3_r9_a_dest_that_is_not_a_valid_alias_makes_the_state_absent(self):
        """L1 de la revision de seguridad: con el subconjunto de copias, un dest de esquema 3 que es otro rol del origen o un nombre que ningun alias puede llevar no debe aceptarse."""
        marker = "zzmarker"
        cases = [
            ("dest = rol con guarda", "agents/%s.md" % nm.QA),
            ("dest = rol fijo", "agents/%s.md" % nm.REVIEWER),
            ("dest = nombre reservado de Claude Code", "agents/explore.md"),
            ("dest = palabra YAML", "agents/true.md"),
            ("dest = dispositivo de Windows", "agents/nul.md"),
            ("dest con el nombre de un rol dentro", "agents/mi-%s.md" % nm.QA),
            ("dest con mayusculas y marcador", "agents/" + marker + "X.md"),
        ]
        for label, dest in cases:
            with self.subTest(case=label):
                shutil.rmtree(self.target, ignore_errors=True)
                project, code, out, err = self.f11t3_state_case(lambda d: self.f11t3_entry(d).update(dest=dest), aliases={nm.DEVELOPER: "mapa"})
                self.assertEqual(code, 0, out + err)
                self.assertIn(self.F11T3_REASON, err)
                self.assertNotIn(marker, out + err)
                self.assertNotIn("HUERFANO", set(self.states(out).values()))
                self.assertNotIn("ACTUALIZAR", set(self.states(out).values()))

    def test_f11t3_r9_a_valid_alias_of_the_state_is_tolerated_even_if_it_is_not_the_current_one(self):
        """Tolerancia mantenida (igual que el estado global): un dest que es un alias valido, aunque ya no sea el vigente, no invalida el estado."""
        project, code, out, err = self.f11t3_state_case(lambda d: self.f11t3_entry(d).update(dest="agents/forja.md"), aliases={nm.DEVELOPER: "mapa"})
        self.assertEqual(code, 0, out + err)
        self.assertNotIn(self.F11T3_REASON, err)

    def test_f11t3_b_a_schema_1_project_state_is_absent(self):
        """B: el instalador de proyecto nunca escribe el esquema 1; en la rama estricta se rechaza (motivo fijo, sin eco)."""
        def to_schema_1(d):
            d["schema"] = 1
            d.pop("eol", None)
            d["files"] = [{"path": f["path"], "sha256": f["sha256"]} for f in d["files"]]
        project, code, out, err = self.f11t3_state_case(to_schema_1)
        self.assertEqual(code, 0, out + err)
        self.assertIn(self.F11T3_REASON, err)
        self.assertNotIn("HUERFANO", set(self.states(out).values()))
        self.assertNotIn("ACTUALIZAR", set(self.states(out).values()))

    def test_f11t3_r10_a_valid_state_of_the_five_copy_roles_behaves_as_before_with_and_without_alias(self):
        """Regresion (no prueba del codigo nuevo): un estado intacto de las cinco copias sigue dando todo IGUAL, con y sin alias."""
        for aliases in (None, {nm.RESEARCHER: "mapa", nm.DEVELOPER: "forja"}):
            with self.subTest(aliases=bool(aliases)):
                shutil.rmtree(self.target, ignore_errors=True)
                project, code, out, err = self.f11t3_state_case(lambda d: None, aliases=aliases)
                self.assertEqual(code, 0, out + err)
                self.assertNotIn(self.F11T3_REASON, err)
                self.assertEqual(set(self.states(out).values()), {"IGUAL"})
                self.assertEqual(len(self.states(out)), mr.PROJECT_COPIES)

    def test_f11t3_a_subset_of_the_copy_roles_is_still_a_valid_state(self):
        # decision: un subconjunto valido (p. ej. de un origen anterior con menos agentes) no es "ausente"; solo lo es lo que NO es un rol de copia
        project, code, out, err = self.f11t3_state_case(lambda d: d["files"].pop())
        self.assertEqual(code, 0, out + err)
        self.assertNotIn(self.F11T3_REASON, err)
        self.assertNotIn(self.F11T3_REASON, out)
        # las filas siguen siendo las copias del origen; la que no tiene entrada en el estado esta intacta en disco: IGUAL
        self.assertEqual(len(self.states(out)), mr.PROJECT_COPIES)
        self.assertEqual(set(self.states(out).values()), {"IGUAL"})

    def test_f9t1_p4_the_project_state_schema_3_with_a_dest_outside_agents_is_absent_too(self):
        table = {nm.DEVELOPER: "forja"}   # un rol que SI se copia: el esquema 3 solo aparece con un alias efectivo en una copia
        self.f9t1_real(aliases=table)
        project = self.f9t1_project(3)
        self.install_ok("-Project", project)
        claude = os.path.join(project, ".claude")
        data = json.loads(read(claude, "synclayer-manifest.json"))
        self.assertEqual(data["schema"], 3)
        self.assertEqual(self.f11t3_entry(data)["dest"], "agents/forja.md")
        self.f11t3_entry(data)["dest"] = "agents/" + "b" * 70 + ".md"
        write(claude, "synclayer-manifest.json", (json.dumps(data, indent=2) + "\n").encode("ascii"))
        code, out, err = self.run_install("-Project", project, "-DryRun")
        self.assertEqual(code, 0, out + err)
        self.assertIn("motivo no mostrado en modo proyecto", err)

    def test_f9t1_p5_a_destination_over_one_mib_is_exit1_without_reading_it(self):
        self.f9t1_synthetic()
        project = self.f9t1_project(5)
        self.install_ok("-Project", project)
        rel = "agents/%s.md" % nm.DEVELOPER
        write(os.path.join(project, ".claude"), rel, b"x" * 1048577)
        before = snapshot(project)
        for mode in ((), ("-DryRun",), ("-Force",)):
            code, out, err = self.run_install("-Project", project, *mode)
            self.assertEqual(code, 1, out + err)
            self.assertIn("destino demasiado grande", err)
            self.assertEqual(snapshot(project), before)
        # justo en el tope se lee y se clasifica: es una copia editada (MODIFICADO), no un error de tamano
        write(os.path.join(project, ".claude"), rel, b"x" * 1048576)
        code, out, err = self.run_install("-Project", project, "-DryRun")
        self.assertEqual(code, 3, out + err)
        self.assertEqual(self.states(out)[rel], "MODIFICADO")

    def test_f9t1_p5_an_own_agent_with_the_name_of_a_guarded_role_or_its_alias_only_warns(self):
        table = dict(self.ALIAS_NINE)
        for aliases in (None, table):
            with self.subTest(aliases=bool(aliases)):
                shutil.rmtree(self.target, ignore_errors=True)
                self.f9t1_real(aliases=aliases)
                project = self.f9t1_project(5, name="proyecto guarda %s" % bool(aliases))
                guarded = sorted(nm.GUARDED)
                names = [(aliases or {}).get(r, r) for r in guarded]
                for name in names:
                    write(os.path.join(project, ".claude"), "agents/%s.md" % name, b"mi agente propio\n")
                write(os.path.join(project, ".claude"), "agents/ajeno.md", b"otro\n")
                before = snapshot(project)
                code, out, err = self.run_install("-Project", project, "-DryRun")
                self.assertEqual(code, 0, out + err)
                for name in names:
                    self.assertIn("aviso: agents/%s.md: agente con guarda en el proyecto: sus hooks: no se ejecutan y reemplaza al global; "
                                  "SyncLayer no lo toca." % name, err)
                self.assertNotIn("agents/ajeno.md", err)
                self.assertEqual(snapshot(project), before)
                # tambien con la corrida real: sin cambiar el exit code, y el agente propio queda como estaba
                self.install_ok("-Project", project)
                for name in names:
                    self.assertEqual(read(os.path.join(project, ".claude"), "agents/%s.md" % name), b"mi agente propio\n")

    def test_f9t1_p5_the_guarded_roles_come_from_the_origin_frontmatter_not_from_a_fixed_list(self):
        files = dict(LEVEL_SAMPLE)
        files["agents/%s.md" % nm.DEVELOPER] = agent_md(nm.DEVELOPER, "sonnet", after=QA_HOOKS)
        files["agents/%s.md" % nm.QA] = agent_md(nm.QA, "sonnet")
        files["agents/%s.md" % nm.REVIEWER] = agent_md(nm.REVIEWER, "opus")
        self.f9t1_synthetic(files)
        project = self.f9t1_project(5)
        for role in (nm.DEVELOPER, nm.QA, nm.REVIEWER, nm.SECURITY):
            write(os.path.join(project, ".claude"), "agents/%s.md" % role, b"mio\n")
        code, out, err = self.run_install("-Project", project, "-DryRun")
        self.assertEqual(code, 3, out + err)
        self.assertIn("aviso: agents/%s.md: agente con guarda" % nm.DEVELOPER, err)
        self.assertNotIn("aviso: agents/%s.md: agente con guarda" % nm.QA, err)
        self.assertNotIn("aviso: agents/%s.md: agente con guarda" % nm.REVIEWER, err)
        self.assertIn(self.f9t1_guard_line([nm.DEVELOPER]), out.splitlines())

    def test_f9t1_p6_the_guard_line_is_derived_from_the_excluded_roles_and_uses_the_alias(self):
        table = dict(self.ALIAS_NINE)
        self.f9t1_real(aliases=table)
        project = self.f9t1_project(5)
        out, err = self.install_ok("-Project", project, "-DryRun")
        self.assertIn(self.f9t1_guard_line([table[r] for r in sorted(r for r in nm.LEVEL_ROLES if r in nm.GUARDED)]), out.splitlines())
        self.assertNotIn("(%s)" % nm.QA, out)

    def test_f9t1_p7_the_exit3_text_in_project_mode_has_its_own_wording(self):
        self.f9t1_synthetic()
        project = self.f9t1_project(3)
        self.install_ok("-Project", project)
        rel = "agents/%s.md" % nm.DEVELOPER
        write(os.path.join(project, ".claude"), rel, b"editado a mano\n")
        code, out, err = self.run_install("-Project", project, "-DryRun")
        self.assertEqual(code, 3, out + err)
        self.assertIn("no es una copia de SyncLayer: renombra el tuyo o borra la copia a mano", err)
        self.assertIn("el instalador no lo pisa sin -Force", err)
        for stale in ("copia inversa", "synclayer-config.json", "model: o effort:", "alias"):
            self.assertNotIn(stale, err)
        # sin -Project el texto de siempre no cambia
        self.assertIn("regla de copia inversa del README", self.f9t1_script_text())


def f4t6_normalize_paths(text, pairs):
    """Reemplaza cada ruta por su etiqueta, tal cual y en la forma escapada por Format-Safe de install.ps1 (todo lo
    que no es ASCII imprimible sale como \\uXXXX en minusculas, por unidad UTF-16). Con rutas ASCII las dos formas
    coinciden."""
    for path, label in pairs:
        units = path.encode("utf-16-le")
        escaped = "".join(
            chr(c) if 0x20 <= c <= 0x7E else "\\u%04x" % c
            for c in (int.from_bytes(units[i:i + 2], "little") for i in range(0, len(units), 2)))
        text = text.replace(path, label)
        if escaped != path:
            text = text.replace(escaped, label)
    return text


class F4T6NormalizeCases(unittest.TestCase):
    def test_f4t6_normalize_paths_ascii_unchanged_and_escaped_non_ascii_replaced(self):
        ascii_path = "C:\\Temp\\abc"
        self.assertEqual(f4t6_normalize_paths("Destino: %s fin" % ascii_path, [(ascii_path, "<T>")]), "Destino: <T> fin")
        path = "C:\\Users\\Jos\u00e9 \U0001F600\\tmp"
        escaped = "C:\\Users\\Jos\\u00e9 \\ud83d\\ude00\\tmp"
        self.assertNotEqual(path, escaped)
        text = "Destino: %s\nraw: %s\notro: %s-x" % (escaped, path, escaped)
        self.assertEqual(f4t6_normalize_paths(text, [(path, "<TMP>")]), "Destino: <TMP>\nraw: <TMP>\notro: <TMP>-x")


def _make_class(label, exe, reason):
    cls = type("Install" + label, (InstallCases, unittest.TestCase), {"exe": exe, "label": label})
    return unittest.skipIf(exe is None, reason)(cls)


class ShellAvailability(unittest.TestCase):
    @unittest.skipUnless(os.name == "nt", "en Windows powershell.exe es obligatorio")
    def test_windows_powershell_exists_on_windows(self):
        # Sin esto, un equipo Windows sin powershell.exe saltaria todas las pruebas en silencio.
        self.assertIsNotNone(POWERSHELL, "powershell.exe no esta en el PATH: no se probo install.ps1")


_none = not (POWERSHELL or PWSH)
InstallWindowsPowerShell = _make_class(
    "WindowsPowerShell", POWERSHELL, NO_SHELL if _none else "powershell no esta en el PATH")
InstallPwsh = _make_class(
    "Pwsh", PWSH, NO_SHELL if _none else PWSH_SKIP)

class StaleCountComments(unittest.TestCase):
    """Cierre de la Fase 10: los comentarios y el .SYNOPSIS de install.ps1 y los comentarios de tools/build_manifest.py no
    conservan conteos viejos (27 archivos, catorce o 14 skills, doce nombres). Estatica: lee los dos archivos como texto."""

    STALE = (
        (r"(?<![\d.,x])27(?![\d.,])", "27"),
        (r"\bcatorce\b", "catorce"),
        (r"\b14 skills\b", "14 skills"),
        (r"\bdoce\b", "doce"),
        (r"(?<![\d.,x])29(?![\d.,])", "29"),
        (r"\bdieci[sc]eis\b", "dieciseis"),
        (r"(?<![\d.,x])37 archivos", "37 archivos"),
        (r"\bveinticuatro\b", "veinticuatro"),
    )

    @staticmethod
    def problems(text):
        return [label for rx, label in StaleCountComments.STALE if re.search(rx, text, re.I)]

    def test_install_ps1_and_build_manifest_carry_no_old_counts(self):
        for rel in ("install.ps1", os.path.join("tools", "build_manifest.py")):
            with self.subTest(file=rel):
                with open(os.path.join(ROOT, rel), "rb") as f:
                    text = f.read().decode("ascii").replace("\r\n", "\n")
                self.assertEqual(self.problems(text), [], rel)

    def test_the_scan_catches_mutants_and_skips_current_numbers(self):
        for src in ("# hoy se instalan 27 archivos", "# las catorce skills", "las 14 skills y el lanzador", "lista cerrada de doce",
                    "# hoy 29 archivos", "las dieciseis skills", "# hoy 37 archivos", "las veinticuatro skills"):
            with self.subTest(mutant=src):
                self.assertNotEqual(self.problems(src), [])
        for src in ("# hoy se instalan %d archivos" % mr.MANAGED_FILES, "chr(127) y 270 y 1.27 y 290", "las veintidos skills"):
            with self.subTest(clean=src):
                self.assertEqual(self.problems(src), [])


if __name__ == "__main__":
    unittest.main()
