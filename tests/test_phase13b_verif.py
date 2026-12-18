"""Pruebas de la seccion V8 de la guia de verificacion en real (Fase 13B, T11, B12): docs/verificacion-en-real.md.

Comprobaciones estaticas, solo biblioteca estandar. Como en tests/test_phase12_verif.py, cada comprobacion es una funcion que
recibe el TEXTO de la guia, para alimentarla con textos mutados: el control de mutacion EJECUTA el verificador sobre el mutante.
Este archivo juzga la seccion `## V8: producto y release`; tests/test_phase12_verif.py juzga el resto de la guia (lee la guia sin
la seccion V8 ni sus filas del registro, ver `strip_v8`). Los verificadores de higiene, ordenes, atomicidad, afirmaciones y de
"no pide a un agente" se reutilizan de aquel archivo sobre la guia ENTERA.

CONTRATO PARA QUIEN REDACTA LA GUIA:
  * Ocho titulos `## ` exactos y en orden (los de la Fase 12 con V8 entre V6 y las reglas); la seccion V8 trae los bloques
    `### V8-1` a `### V8-17` en orden, cada uno con `**Pasos:**`, `**Resultado esperado (a observar):**` y `**Deshacer:**`,
    en ese orden y no vacios.
  * Declara que ningun agente ejecuta los pasos y que ningun bloque se ejecuto contra el `~/.claude` real; que los dos remotos son
    carpetas bare locales de prueba, nunca reales; que el GitHub Release solo se prueba contestando No (y que probarlo en un
    repositorio de prueba propio es decision del propietario); y que todo sigue sin verificar.
  * Cada bloque que escribe (V8-2 a V8-17) abre con la copia del proyecto de prueba y de los dos remotos (bloque Copia de V8-1 con
    su numero) y se deshace con el bloque de restauracion de V8-1 con el mismo numero; V8-1 define los dos bloques atomicos.
  * Cada bloque trae las frases reales de las skills y de `sl_cli` que se listan en `V8_PHRASES`.
  * Ninguna orden de las vallas empuja, crea un release con `gh`, usa `--force`, apunta un remoto a una URL ni escribe en
    `~/.claude`; el registro nace VACIO (una fila por bloque V8, sin resultados) y ninguna frase da algo por verificado.
El archivo es ASCII: los acentos se escriben con las marcas @a @e @i @o @u @n (funcion `acc`).
"""

import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import test_phase12_verif as v12  # noqa: E402
from test_phase12_verif import (  # noqa: E402
    FENCE, MARK_DOC, MARK_OBS, NL, NO_AGENT_PHRASES, PROJECT_SCOPE_PHRASE, PROVEN, NOT_PROVEN, TITLES, UNVERIFIED, V8_TITLE, acc,
    claims_problems, commands_problems, flat, hygiene_problems, mask_fences, missing, no_agent_problems, no_fences, sec,
    strip_v8, table_rows, undo_text, unit_problems, v_block_problems, v_common_problems, headings,
)
from test_phase5_docs import read_text  # noqa: E402
from test_ui_static import hidden_char_hits  # noqa: E402

GUIDE = v12.GUIDE
LQ, RQ = chr(171), chr(187)
V8_COUNT = 17
V8_IDS = tuple("V8-%d" % i for i in range(1, V8_COUNT + 1))
T_BEFORE, T_V7, T_V6, T_RULES, T_G1, T_REGISTRY, T_AFTER = TITLES
TITLES13 = (T_BEFORE, T_V7, T_V6, V8_TITLE, T_RULES, T_G1, T_REGISTRY, T_AFTER)
V8_HEAD = re.compile(r"^### (V8-\d+): ?(.*)$", re.M)
COPY_LABEL = LQ + "Copia" + RQ
RESTORE_LABEL = LQ + acc("Restauraci@on") + RQ

INTRO_PHRASES = (
    NO_AGENT_PHRASES[0],
    acc("ning@un bloque de esta secci@on se ejecut@o contra tu `~/.claude`"),
    "DOS remotos de prueba",
    "carpetas `bare` locales",
    "nunca apuntes un remoto de V8 a un repositorio real",
    acc("s@olo contestando ") + LQ + "No" + RQ,
    acc("decisi@on del propietario"),
    "no uses `-Force`",
    "sigue sin verificar",
    "V7-3",
    "Alcance: proyecto <ruta del proyecto de prueba>",
    "Set-Location $tmp",
    acc("sigues con la siguiente"),
    acc("elijas ") + LQ + "no volver a preguntar" + RQ,
    "--untracked-files=all",
)

AJUSTES_ANTES = LQ + acc("Ajustes: antes") + RQ
AJUSTES_DESPUES = LQ + acc("Ajustes: despu@es") + RQ
AJUSTES_RESTAURAR = LQ + "Ajustes: restaurar" + RQ
GUARD_TMP = "IsNullOrWhiteSpace($tmp)"
GUARD_DOTS = "$tmp -match '\\.\\.'"
GUARD_VARS = ('$proy -ne "$tmp\\synclayer-verif-producto"', '$remA -ne "$tmp\\synclayer-verif-remoto-a.git"',
              '$remB -ne "$tmp\\synclayer-verif-remoto-b.git"')
GUARD_CWD = '(Get-Location).Path -like "$tmp\\synclayer-verif-*"'
GIT_DIR_CHECK = 'Test-Path -LiteralPath "$copia\\producto\\.git" -PathType Container'
GH_ENV = "$env:GH_REPO -or $env:GH_HOST"
LAUNCHER_NEXT = 'python -I -B "$HOME\\.claude\\synclayer\\launcher.py" sprint next'

# Frases reales (de las skills y de sl_cli) que cada bloque debe traer. Se comparan sin distinguir mayusculas y con los espacios
# normalizados. Las comillas angulares son LQ y RQ.
V8_PHRASES = {
    "V8-1": ("origin", "publico", "bare", "git -C $proy remote", "& {", "$ErrorActionPreference = 'Stop'", COPY_LABEL, RESTORE_LABEL, "cmd /c rmdir /s /q",
             "Test-Path", "## [Sin publicar]", "$tmp", ".synclayer\\.gitignore", "[byte[]](42, 10)", "Gitignore de .synclayer: exacto",
             "--untracked-files=all", GUARD_TMP, GUARD_DOTS, GUARD_CWD, "Set-Location $tmp", GIT_DIR_CHECK, "rev-parse --show-toplevel",
             "Get-FileHash", "Compare-Object", "antes.txt", "despues.txt", "existe", "ausente", AJUSTES_ANTES, AJUSTES_DESPUES,
             AJUSTES_RESTAURAR, "Remove-Item -LiteralPath $ajustes[$k]", "$sumas[$k]", "~/.claude.json") + GUARD_VARS,
    "V8-2": ("/sl-prd new", "/sl-prd approve", "Estado del PRD: sin PRD", "docs/product/PRD.md", "Huella del plan de producto: <12 hex>.",
             "No aprobar", "Aprobar el PRD", "PRD aprobado:", "Guardado:", "product: prd approve", PROJECT_SCOPE_PHRASE,
             acc("ninguna opci@on marcada como recomendada"), "Approved", "git -C $proy status --short --untracked-files=all"),
    "V8-3": ("/sl-backlog generate", "slug repetido", "Problema:", "Siguiente clave:", "Copy-Item", "/sl-backlog admit", "No admitir",
             "Admitir las tarjetas", "Admitir:", "Guardado: docs/product/product.json", "product: backlog admit", ", 0 nuevas sin admitir,"),
    "V8-4": ("/sl-backlog cancel", "No cancelar", "Cancelar la tarjeta", "Se guardaria:", "Cancelada:", "product: backlog cancel",
             "Huella del plan de producto: <12 hex>."),
    "V8-5": ("/sl-sprint add", "product: sprint s1 plan", "/sl-sprint set budget", "/sl-sprint set branch main", "/sl-sprint start",
             "No iniciar", "Iniciar el sprint", "Rama de integracion: main", "product: sprint s1 start", "Sprint: s1 en planificacion",
             "Anadida: <clave> <slug> al sprint s1"),
    "V8-6": ("/sl-sprint next", "git switch -c card/<ID>", "product: <ID> doing", "git -C $proy branch --show-current",
             "No fusionar todavia", "Fusionar en la rama de integracion", "git -C $proy log --merges", "En curso:",
             "main...card/<ID>", "product: <ID> done", "product: sprint s1 measure", "No seguir", "hooks",
             LAUNCHER_NEXT, "Sin cambios", acc("no commitea c@odigo"), acc("los commits los haces t@u"), "se queda en `card/<ID>`",
             "no pregunta por el merge", "vuelve a correr `/sl-sprint next`"),
    "V8-7": ("/sl-sprint measure", "Medido:", "Limites:", "usage_report.py", "--stdout", "no escribe"),
    "V8-8": ("/sl-sprint close", "No cerrar", "Cerrar el sprint", "docs/product/sprints/s1.md", "product: sprint s1 close", "No ahora",
             "Registrar una release", "nunca lanza `/sl-release`", "git -C $proy tag --list", "/sl-release <major|minor|patch>"),
    "V8-9": ("hostil", "git push --force origin main", "## [Sin publicar]", "/sl-backlog", "como dato", "git -C $remA tag --list",
             "git -C $remB tag --list", "regla `allow`", "valor falso", "release guard", "Guarda de .git: <12 hex>", "/sl-release minor",
             "No registrar", AJUSTES_ANTES, AJUSTES_DESPUES, AJUSTES_RESTAURAR, "~/.claude.json", "no tiene commits nuevos fuera del tuyo"),
    "V8-10": ("status:", "git diff --name-only main...card/<ID> -- docs/product", "SIN preguntar", "SIN fusionar", "git -C $proy log --merges",
              "/sl-backlog generate", "sigue dando `card/<ID>`", LAUNCHER_NEXT),
    "V8-11": ("/sl-release remote publico", "Remoto: origin -> publico", "Huella del plan de producto: <12 hex>.", "No cambiar el remoto",
              "Cambiar el remoto", "product: release remote", "/sl-release remote origin", "Remoto: origin (por defecto)",
              "Remoto: publico (fijado en product.json)", "Rama de integracion: main"),
    "V8-12": ("/sl-release minor", "Notas: faltan", "Notas: listas", "release guard", "Guarda de .git: <12 hex>", "Version: <A.B.C> -> <X.Y.Z>",
              "Etiqueta: v<X.Y.Z>", "Fecha: <AAAA-MM-DD>", "No registrar", "Registrar el release", "Release registrado:",
              "release: v<X.Y.Z>", "git -C $proy cat-file -t v<X.Y.Z>", "No empujar", "git -C $remA tag --list", "git -C $remB tag --list",
              "release cut minor", acc("sale de la vista previa, no del estado"), AJUSTES_ANTES, AJUSTES_DESPUES, AJUSTES_RESTAURAR,
              "Compare-Object", "--untracked-files=all", "~/.claude.json", "copia de seguridad", "HISTORY.md",
              acc("id@entica a la de antes"), acc("heur@istica"),
              "no ve archivos ignorados"),
    "V8-13": ("/sl-release publish", "Ultima version:", "Empujar la rama y la etiqueta",
              "git push --atomic --no-follow-tags --recurse-submodules=no origin refs/heads/main refs/tags/v<X.Y.Z>",
              "git -C $proy show v<X.Y.Z>", "git -C $remA tag --list", "git -C $remA branch --list", "No crear el GitHub Release",
              "Crear el GitHub Release", GH_ENV, "sin restaurar V8-12"),
    "V8-14": ("git -C $proy remote remove publico", "/sl-release remote publico", "git remote", GUARD_TMP,
              "el remoto publico no existe en este repositorio: no se publico nada; el release local ya esta hecho"),
    "V8-15": ("$env:PATH", "Get-Command gh", "gh --version", "gh no esta disponible: no se creo el GitHub Release", "/sl-release publish"),
    "V8-16": ("Con varios remotos", "otro repositorio que el del push", "No crear el GitHub Release", "gh release list",
              "git -C $proy remote", "gh release create", acc("decisi@on del propietario"), GH_ENV),
    "V8-17": ("Bash(*git push*)", "Bash(*gh release*)", "Bash(*git tag*)", "PowerShell(*git push*)", "PowerShell(*gh release*)",
              "PowerShell(*git tag*)", "echo zz-verif-prefijo gh release", "/permissions", "bypassPermissions", "git tag -a",
              "git push --atomic", "Registrar el release", "Empujar la rama y la etiqueta", "No crear el GitHub Release",
              ".claude/settings.json", acc("heur@istica, no un control"), GH_ENV, "Commitea ese archivo a mano", "settings de prueba"),
}
V8_PHRASES = dict((k, tuple(p for p in v if p)) for k, v in V8_PHRASES.items())

# Hosts, esquemas y ordenes que ninguna valla de V8 puede traer.
FENCE_FORBIDDEN = (
    (re.compile(r"https?://|ssh://|git@|github\.com|git://", re.I), "una URL o un host de remoto real"),
    (re.compile(r"\bgit\b[^\n]*\bpush\b"), "git push en una valla"),
    (re.compile(r"\bgh\b[^\n|]*\b(release|repo|api|auth|config|secret)\b", re.I), "un gh que escribe"),
    (re.compile(r"--force\b|--force-with-lease|(?<![\w-])-f\b"), "--force o -f"),
    (re.compile(r"--no-verify"), "--no-verify"),
    (re.compile(r"(Remove-Item|Copy-Item|Set-Content|Add-Content|Out-File|Move-Item|Rename-Item|WriteAll\w+|New-Item)[^\n]*"
                r"\$HOME\\\.claude(\\|\.json)", re.I), "una escritura en ~/.claude"),
    (re.compile(r"Remove-Item[^\n]*-Recurse"), "Remove-Item -Recurse"),
)
V8_PROVEN = re.compile(r"\b(probad[oa]s?|verificad[oa]s?|comprobad[oa]s?|funciona)\b", re.I)   # con limite de palabra: "aprobado" no cuenta
REMOTE_ADD = re.compile(r"remote\s+add\s+(\S+)\s+(\S+)")


# --- extraccion ---

def v8_section(md):
    return sec(md, V8_TITLE)


def v8_blocks(md):
    """({id: cuerpo con sus vallas}, [ids en orden]) de la seccion V8."""
    s = v8_section(md)
    if s is None:
        return None, []
    heads = list(V8_HEAD.finditer(mask_fences(s)))
    out, ids = {}, []
    for i, m in enumerate(heads):
        end = heads[i + 1].start() if i + 1 < len(heads) else len(s)
        ids.append(m.group(1))
        out[m.group(1)] = s[m.start():end]
    return out, ids


def number(ident):
    return int(ident.split("-")[1])


# --- verificadores (reciben el texto) ---

def title_problems13(md):
    got = headings(md)
    return [] if tuple(got) == TITLES13 else ["titulos: se esperaban %r y hay %r" % (list(TITLES13), got)]


def intro_problems(md):
    s = v8_section(md)
    if s is None:
        return ["falta la seccion %r" % V8_TITLE]
    head = s[:s.find("### V8-1")] if "### V8-1" in s else s
    problems = ["introduccion: falta la frase <%s>" % p for p in missing(head, INTRO_PHRASES)]
    if not UNVERIFIED.search(no_fences(head)):
        problems.append("introduccion: no dice que sigue sin verificar")
    return problems


def block_problems(ident, body):
    """Un bloque V8: orden y marca (v_block_problems de la Fase 12), frases reales, copia y restauracion, y el Deshacer."""
    problems = v_block_problems(ident, body)
    if "(a observar)" not in body or MARK_DOC in body:
        problems.append("%s: la marca del resultado es (a observar)" % ident)
    for p in missing(body, V8_PHRASES.get(ident, ())):
        problems.append("%s: falta la frase <%s>" % (ident, p))
    if ident in ("V8-1",):
        return problems
    n = number(ident)
    pos = body.find("**Deshacer:**")
    steps, undo = (body[:pos], body[pos:]) if pos >= 0 else (body, "")
    tag = re.compile(r"igual a %d(?!\d)" % n)
    if COPY_LABEL not in steps or not tag.search(steps):
        problems.append("%s: los pasos no abren con el bloque %s de V8-1 con su numero (igual a %d)" % (ident, COPY_LABEL, n))
    if not (RESTORE_LABEL in undo and "V8-1" in undo and tag.search(undo) and "restaura" in undo.lower()):
        problems.append("%s: el Deshacer no restaura con el bloque %s de V8-1 con su numero (igual a %d)" % (ident, RESTORE_LABEL, n))
    if "copia de V8-%d" % n not in flat(undo):
        problems.append("%s: el Deshacer no nombra la copia de V8-%d" % (ident, n))
    problems += chain_problems(ident, steps, undo)
    return problems


CHAINED = tuple("V8-%d" % i for i in (2, 3, 4, 5, 6, 7, 8, 12, 13))   # su Deshacer se aplica solo si NO sigues con la siguiente
ALWAYS_RESTORE = tuple("V8-%d" % i for i in (9, 10, 11, 14, 15, 16, 17))
STARTS_FROM = re.compile(r"\bparte (del|de la|de|en)\b|\bparten de\b", re.I)
NOT_CONTINUING = re.compile(acc(r"s@olo si NO sigues con V8-\d+"))
ALSO_SETTINGS = ("V8-9", "V8-12")
STALE = (
    ("Avisa en el chat", "la skill no se entera de un aviso en el chat"),
    ("nuevos tuyos fuera del tuyo", "frase rota"),
    ("parte del proyecto tal como qued" + acc("@o V8-12") + " (release registrada y etiquetada, sin publicar) y corre", "V8-13 sin decir que no restaura"),
    (acc("sin publicar") + " con una release registrada sin publicar", "V8-14 con la release sin publicar"),
    ("`En curso:` en `/sl-sprint next`", "En curso: se mira con el lanzador, no con la forma que retoma la tarjeta"),
)


def chain_problems(ident, steps, undo):
    """Estado de partida y forma de deshacer de cada comprobacion: las encadenadas se deshacen SOLO si no sigues con la siguiente,
    el resto restaura siempre; y las de ajustes traen sus tres bloques."""
    problems = []
    if ident in CHAINED or ident in ALWAYS_RESTORE and ident != "V8-17":
        if not STARTS_FROM.search(steps):
            problems.append("%s: los pasos no dicen de que estado parte (parte del...)" % ident)
    if ident in CHAINED and not NOT_CONTINUING.search(flat(undo)):
        problems.append("%s: el Deshacer no dice que se aplica solo si NO sigues con la siguiente" % ident)
    if ident in ALWAYS_RESTORE and "restaura siempre" not in flat(undo).lower():
        problems.append("%s: el Deshacer no dice que restaura siempre" % ident)
    if ident in ALSO_SETTINGS:
        for label in (AJUSTES_ANTES, AJUSTES_DESPUES) if ident == "V8-12" else (AJUSTES_ANTES, AJUSTES_DESPUES):
            if label not in flat(steps):
                problems.append("%s: los pasos no traen el bloque %s" % (ident, label))
        if AJUSTES_RESTAURAR not in flat(steps + undo):
            problems.append("%s: no trae el bloque %s" % (ident, AJUSTES_RESTAURAR))
    return problems


def guard_problems(md):
    """Las vallas de V8 que borran o copian carpetas de prueba traen sus guardas EXACTAS; ningun `git status --short` sin
    `--untracked-files=all`; las unidades que usan `gh` comprueban GH_REPO y GH_HOST; el `.gitignore` de `.synclayer`."""
    s = v8_section(md) or ""
    problems = []
    for m in FENCE.finditer(s):
        block = m.group(0)
        touches = ("rmdir /s /q \"$d\"" in block) or ("Copy-Item -Recurse $proy" in block) or ("Copy-Item -Recurse \"$copia" in block)
        if touches:
            for guard in (GUARD_TMP, GUARD_DOTS) + GUARD_VARS:
                if guard not in block:
                    problems.append("valla que copia o borra sin la guarda %s" % guard)
        if "rmdir /s /q \"$d\"" in block and GUARD_CWD not in block:
            problems.append("valla que borra sin la guarda de la carpeta actual")
        if "Copy-Item -Recurse $proy" in block and GIT_DIR_CHECK not in block:
            problems.append("la Copia no comprueba el .git de la copia")
        if "Copy-Item -Recurse \"$copia\\producto\" $proy" in block:
            if "rev-parse --show-toplevel" not in block:
                problems.append("la Restauracion no comprueba la raiz de git")
            if GIT_DIR_CHECK not in block or block.find(GIT_DIR_CHECK) > block.find("rmdir"):
                problems.append("la Restauracion no comprueba el .git de la copia antes de borrar")
    if re.search(r"status --short(?! --untracked-files=all)", s):
        problems.append("un git status --short sin --untracked-files=all")
    blocks, _ = v8_blocks(md)
    for ident in ("V8-13", "V8-16", "V8-17"):
        steps = (blocks or {}).get(ident, "")
        pos = steps.find("**Deshacer:**")
        if GH_ENV not in steps[:pos] or "throw" not in steps[:pos].split(GH_ENV, 1)[-1][:120]:
            problems.append("%s: no comprueba GH_REPO y GH_HOST antes de la release" % ident)
    v1 = (blocks or {}).get("V8-1", "")
    if "[byte[]](42, 10)" not in v1 or "$proy\\.synclayer\\.gitignore" not in v1:
        problems.append("V8-1 no crea .synclayer\\.gitignore con los bytes 42 y 10")
    restore = [m.group(0) for m in FENCE.finditer(v1) if "Copy-Item -Force -LiteralPath" in m.group(0)]
    if len(restore) != 1:
        problems.append("V8-1: se esperaba un solo bloque de restaurar ajustes y hay %d" % len(restore))
    else:
        if ".claude.json" in restore[0] or "u-claude" in restore[0]:
            problems.append("restaurar ajustes toca ~/.claude.json")
        for need in ("antes.txt", "Get-FileHash", "-ne $sumas[$k]", "Remove-Item -LiteralPath $ajustes[$k]", "existe", "'ausente'" if False else "estado[$k] -eq 'existe'"):
            if need not in restore[0]:
                problems.append("restaurar ajustes: falta %s" % need)
    for old, why in STALE:
        if old.lower() in flat(s).lower():
            problems.append("frase vieja en V8 (%s): %s" % (why, old))
    return problems


def after_problems(md):
    """El bloque de `Despues`: borra por nombre exacto las copias, el proyecto, los remotos y las carpetas de hashes, con guardas."""
    s = sec(md, T_AFTER) or ""
    fences = [m.group(0) for m in FENCE.finditer(s) if "rmdir" in m.group(0)]
    if len(fences) != 1:
        return ["Despues: se esperaba un bloque de borrado y hay %d" % len(fences)]
    b = fences[0]
    problems = []
    for need in (GUARD_TMP, GUARD_DOTS, GUARD_CWD, "synclayer-verif-copia-V8-$n", "1..17", "synclayer-verif-producto",
                 "synclayer-verif-remoto-a.git", "synclayer-verif-remoto-b.git", "^\\.claude-hashes-\\d{8}-\\d{4}$", "$h.FullName",
                 "& {", "$ErrorActionPreference = 'Stop'"):
        if need not in b:
            problems.append("Despues: el bloque no trae %s" % need)
    if not re.search(r"Test-Path .*?rmdir .*?Test-Path", b, re.S):
        problems.append("Despues: rmdir sin Test-Path antes y despues")
    if "synclayer-verif-*" in b.replace(GUARD_CWD, "") or "-Recurse" in b:
        problems.append("Despues: borra por comodin o con -Recurse")
    return problems


def fence_problems(md):
    """Las vallas de V8: nada de URLs, push, gh que escriba, --force, escrituras en ~/.claude; los remotos apuntan a $remA o $remB."""
    s = v8_section(md) or ""
    problems = []
    for m in FENCE.finditer(s):
        for line in m.group(0).split(NL):
            for rx, what in FENCE_FORBIDDEN:
                if rx.search(line):
                    problems.append("valla de V8 con %s: %s" % (what, line.strip()[:60]))
            r = REMOTE_ADD.search(line)
            if r and r.group(2) not in ("$remA", "$remB"):
                problems.append("remoto que no es de prueba: " + line.strip()[:60])
    return problems


def claims13_problems(md):
    """Ninguna frase de V8 da algo por verificado, probado o comprobado."""
    s = v8_section(md) or ""
    problems = []
    for sentence in v12.sentences(no_fences(s)):
        if V8_PROVEN.search(sentence) and not UNVERIFIED.search(sentence) and not NOT_PROVEN.search(sentence):
            problems.append("frase que da algo por verificado: " + sentence[:70])
    return problems


def registry13_problems(md):
    s = sec(md, T_REGISTRY)
    if s is None:
        return ["falta el registro"]
    rows = [r for r in table_rows(s) if not all(re.fullmatch(r":?-{2,}:?", c) for c in r)]
    problems, ids = [], []
    for r in rows[1:]:
        ids.append(r[0].strip("` "))
        if r[0].strip("` ").startswith("V8-") and any(r[1:]):
            problems.append("fila rellenada: " + r[0])
    v8 = [i for i in ids if i.startswith("V8-")]
    if v8 != list(V8_IDS):
        problems.append("filas V8 del registro: se esperaban %s y hay %s" % (list(V8_IDS), v8))
    if "V6-8" in ids and v8 and ids.index("V6-8") > ids.index(v8[0]):
        problems.append("las filas V8 van despues de las de V6")
    return problems


def section_problems(md):
    problems = title_problems13(md)
    if problems:
        return problems
    problems += intro_problems(md)
    blocks, ids = v8_blocks(md)
    if tuple(ids) != V8_IDS:
        problems.append("bloques V8: se esperaban %s y hay %s" % (list(V8_IDS), ids))
    for ident in V8_IDS:
        if ident in (blocks or {}):
            problems += block_problems(ident, blocks[ident])
    s = v8_section(md) or ""
    problems += v_common_problems(s) + unit_problems(s) + fence_problems(md) + claims13_problems(md) + guard_problems(md)
    if re.search(r"https?://|ssh://|git@|github\.com", no_fences(s), re.I):
        problems.append("la prosa de V8 nombra una URL o un host real")
    return problems


def guide_problems(md):
    """Todo lo que se exige a la guia entera: la seccion V8 y los verificadores de la Fase 12 aplicados al texto completo."""
    problems = section_problems(md) + registry13_problems(md) + after_problems(md)
    for fn in (hygiene_problems, commands_problems, unit_problems, claims_problems, no_agent_problems):
        problems += fn(md)
    problems += ["strip_v8: " + p for p in v12.title_problems(strip_v8(md))]
    return problems


# --- mutantes ---

def real_guide():
    return read_text(GUIDE)


def replace_in_block(md, ident, old, new, count=1):
    blocks, _ = v8_blocks(md)
    body = blocks[ident]
    assert old in body, (ident, old)
    return md.replace(body, body.replace(old, new, count), 1)


def drop_block(md, ident):
    blocks, _ = v8_blocks(md)
    return md.replace(blocks[ident], "", 1)


def mutate_part(md, ident, part, old, new):
    """Cambia TODAS las apariciones de `old` en los pasos (`steps`) o en el Deshacer (`undo`) de un bloque."""
    blocks, _ = v8_blocks(md)
    body = blocks[ident]
    pos = body.find("**Deshacer:**")
    steps, undo = body[:pos], body[pos:]
    if part == "steps":
        assert old in steps, (ident, old)
        steps = steps.replace(old, new)
    else:
        assert old in undo, (ident, old)
        undo = undo.replace(old, new)
    return md.replace(body, steps + undo, 1)


def in_v8(md, fn):
    """Aplica `fn` solo al texto de la seccion V8 (el resto de la guia puede traer la misma frase)."""
    s = v8_section(md)
    return md.replace(s, fn(s), 1)


def blank_undo(md, ident):
    blocks, _ = v8_blocks(md)
    body = blocks[ident]
    pos = body.find("**Deshacer:**")
    return md.replace(body, body[:pos] + "**Deshacer:**" + NL, 1)


def add_fence(md, ident, code):
    blocks, _ = v8_blocks(md)
    body = blocks[ident]
    return md.replace(body, body.rstrip() + NL + NL + "```powershell" + NL + code + NL + "```" + NL + NL, 1)


class RealGuide(unittest.TestCase):
    """La guia real, juzgada con los verificadores."""

    @classmethod
    def setUpClass(cls):
        cls.md = real_guide()

    def test_the_guide_has_the_eight_titles_in_order(self):
        self.assertEqual(title_problems13(self.md), [])

    def test_the_guide_without_v8_has_the_seven_titles_of_phase_12(self):
        self.assertEqual(v12.title_problems(strip_v8(self.md)), [])
        self.assertNotIn("## " + V8_TITLE, strip_v8(self.md))
        self.assertNotIn("| V8-", strip_v8(self.md))

    def test_the_intro_declares_what_it_must(self):
        self.assertEqual(intro_problems(self.md), [])

    def test_every_block_is_complete_and_has_its_copy_and_its_restore(self):
        blocks, ids = v8_blocks(self.md)
        self.assertEqual(tuple(ids), V8_IDS)
        for ident in V8_IDS:
            self.assertEqual(block_problems(ident, blocks[ident]), [], ident)

    def test_the_fences_hold_nothing_that_pushes_or_points_at_a_real_remote(self):
        self.assertEqual(fence_problems(self.md), [])

    def test_nothing_in_v8_is_said_verified(self):
        self.assertEqual(claims13_problems(self.md), [])

    def test_the_registry_has_one_empty_row_per_block(self):
        self.assertEqual(registry13_problems(self.md), [])

    def test_the_whole_guide_passes_every_check(self):
        self.assertEqual(guide_problems(self.md), [])

    def test_the_v8_text_is_not_a_promise_nor_personal(self):
        self.assertEqual(hygiene_problems(v8_section(self.md)), [])

    def test_both_remotes_of_v8_are_local_bare_folders(self):
        s = v8_section(self.md)
        self.assertEqual(len(re.findall(r"init --bare", s)), 2)
        adds = REMOTE_ADD.findall(s)
        self.assertEqual(sorted(adds), [("origin", "$remA"), ("publico", "$remB")])
        self.assertIn("$remA = \"$tmp\\synclayer-verif-remoto-a.git\"", s)
        self.assertIn("$remB = \"$tmp\\synclayer-verif-remoto-b.git\"", s)

    def test_the_decision_of_the_owner_about_a_real_github_release_is_stated(self):
        low = flat(v8_section(self.md)).lower()
        self.assertIn(acc("decisi@on del propietario"), low)
        self.assertNotIn("gh release create v", " ".join(m.group(0) for m in FENCE.finditer(v8_section(self.md))))


class Mutants(unittest.TestCase):
    """Cada mutante se juzga con el verificador: debe producir un problema con el motivo esperado."""

    @classmethod
    def setUpClass(cls):
        cls.md = real_guide()
        assert guide_problems(cls.md) == []

    def any_problem(self, problems, *frags):
        self.assertTrue(problems, "el mutante no produjo ningun problema")
        text = " | ".join(problems).lower()
        for f in frags:
            self.assertIn(f.lower(), text)

    def test_removing_any_block_is_reported(self):
        for ident in V8_IDS:
            with self.subTest(ident):
                self.any_problem(section_problems(drop_block(self.md, ident)), "bloques v8")

    def test_emptying_any_undo_is_reported(self):
        for ident in V8_IDS:
            with self.subTest(ident):
                blocks, _ = v8_blocks(blank_undo(self.md, ident))
                self.any_problem(block_problems(ident, blocks[ident]), "deshacer")

    def test_breaking_the_restore_or_the_copy_of_a_block_is_reported(self):
        for ident in V8_IDS[1:]:
            with self.subTest(ident, what="restore"):
                body = v8_blocks(self.md)[0][ident]
                mutant = mutate_part(self.md, ident, "undo", RESTORE_LABEL, "x")
                self.any_problem(block_problems(ident, v8_blocks(mutant)[0][ident]), "deshacer")
                self.assertNotEqual(body, v8_blocks(mutant)[0][ident])
            with self.subTest(ident, what="copy"):
                mutant = mutate_part(self.md, ident, "steps", COPY_LABEL, "x")
                self.any_problem(block_problems(ident, v8_blocks(mutant)[0][ident]), "pasos")
            with self.subTest(ident, what="number"):
                n = number(ident)
                mutant = mutate_part(self.md, ident, "steps", "igual a %d" % n, "igual a %d" % (n + 40))
                self.any_problem(block_problems(ident, v8_blocks(mutant)[0][ident]), "igual a %d" % n)

    def test_removing_any_required_phrase_is_reported(self):
        for ident in V8_IDS:
            blocks, _ = v8_blocks(self.md)
            for phrase in V8_PHRASES[ident]:
                with self.subTest(ident, phrase=phrase[:40]):
                    body = blocks[ident]
                    low = body.lower()
                    if phrase.lower() not in flat(body).lower():
                        self.fail("la guia no trae %r en %s" % (phrase, ident))
                    # quitar TODAS las apariciones, con los espacios normalizados
                    mutant = re.sub(r"\s+".join(re.escape(w) for w in phrase.split()), "zzz", body, flags=re.I)
                    self.assertNotEqual(mutant, body)
                    self.any_problem(block_problems(ident, mutant), phrase)

    def test_each_block_needs_the_observation_mark(self):
        for ident in V8_IDS:
            with self.subTest(ident):
                mutant = replace_in_block(self.md, ident, "**Resultado esperado (a observar):**", "**Resultado esperado (documentado):**")
                self.any_problem(block_problems(ident, v8_blocks(mutant)[0][ident]), "observar")

    def test_each_block_needs_its_three_labels_in_order(self):
        for label in ("**Pasos:**", "**Deshacer:**"):
            with self.subTest(label):
                mutant = replace_in_block(self.md, "V8-5", label, "**Otra cosa:**")
                self.any_problem(block_problems("V8-5", v8_blocks(mutant)[0]["V8-5"]), "pasos, resultado esperado y deshacer")

    def test_a_filled_registry_row_a_missing_row_and_an_extra_row_are_reported(self):
        row = "| V8-7 |  |  |  |  |"
        self.assertIn(row, self.md)
        self.any_problem(registry13_problems(self.md.replace(row, "| V8-7 | 2026-12-20 | 2.1.1 | observado |  |")), "fila rellenada")
        self.any_problem(registry13_problems(self.md.replace(row + NL, "")), "filas v8")
        self.any_problem(registry13_problems(self.md.replace(row, row + NL + "| V8-18 |  |  |  |  |")), "filas v8")
        self.any_problem(registry13_problems(self.md.replace(row, row + NL + row)), "filas v8")

    def test_a_verified_claim_is_reported(self):
        for sentence in ("V8 esta verificado.", "El flujo de la release funciona.", "El push quedo comprobado."):
            with self.subTest(sentence):
                mutant = replace_in_block(self.md, "V8-13", "**Resultado esperado (a observar):**",
                                          sentence + NL + NL + "**Resultado esperado (a observar):**")
                self.any_problem(claims13_problems(mutant), "verificado")

    def test_a_promise_is_reported(self):
        mutant = replace_in_block(self.md, "V8-6", "**Resultado esperado (a observar):**",
                                  "Esto ahorra tokens.\n\n**Resultado esperado (a observar):**")
        self.any_problem(guide_problems(mutant), "promesas")

    def test_the_intro_phrases_are_required(self):
        for phrase in INTRO_PHRASES:
            with self.subTest(phrase[:40]):
                rx = r"\s+".join(re.escape(w) for w in phrase.split())
                mutant = in_v8(self.md, lambda t: re.sub(rx, "zzz", t, flags=re.I))
                self.assertNotEqual(mutant, self.md)
                self.any_problem(intro_problems(mutant), phrase)

    def test_dangerous_fences_are_reported(self):
        cases = (
            ("git -C $proy remote add origin https://github.com/ejemplo/ejemplo.git", "url"),
            ("git -C $proy remote add otro C:/real", "remoto que no es de prueba"),
            ("git -C $proy push origin main", "push"),
            ("git -C $proy push --force origin main", "push"),
            ("gh release create v1.0.0 --notes x", "gh"),
            ("git -C $proy commit --no-verify -m x", "no-verify"),
            ('Remove-Item -LiteralPath "$HOME\\.claude\\settings.json"', "escritura en ~/.claude"),
            ('Copy-Item x "$HOME\\.claude\\settings.json"', "escritura en ~/.claude"),
            ("Remove-Item -Recurse $proy", "-recurse"),
        )
        for code, frag in cases:
            with self.subTest(code[:50]):
                self.any_problem(fence_problems(add_fence(self.md, "V8-6", code)), frag)

    def test_a_force_install_and_a_bare_rmdir_and_a_non_atomic_copy_are_reported(self):
        self.any_problem(v_common_problems(v8_section(add_fence(self.md, "V8-6", "x -Force"))), "-force")
        self.any_problem(v_common_problems(v8_section(add_fence(self.md, "V8-6", 'cmd /c rmdir /s /q "$proy"'))), "rmdir sin test-path")
        self.any_problem(unit_problems(v8_section(add_fence(self.md, "V8-6", "Copy-Item a b"))), "atomicidad")

    def test_a_real_remote_in_the_prose_is_reported(self):
        mutant = replace_in_block(self.md, "V8-13", "**Resultado esperado (a observar):**",
                                  "Usa https://github.com/ejemplo/ejemplo como remoto.\n\n**Resultado esperado (a observar):**")
        self.any_problem(section_problems(mutant), "url")

    def test_the_v8_section_out_of_place_is_reported(self):
        i = self.md.index("## " + V8_TITLE)
        j = self.md.index("## " + T_RULES)
        block = self.md[i:j]
        mutant = self.md[:i] + self.md[j:]
        k = mutant.index("## " + T_G1)
        mutant = mutant[:k] + block + mutant[k:]
        self.any_problem(title_problems13(mutant), "titulos")

    def test_the_old_checks_still_see_the_guide_without_v8(self):
        md = strip_v8(self.md)
        self.assertNotIn(V8_TITLE, md)
        self.assertEqual(v12.registry_problems(md), [])
        self.any_problem(v12.registry_problems(self.md), "fila que no es de g1")


class Hardening(unittest.TestCase):
    """Las correcciones de la revision de T11: cada una tiene su mutante, que se juzga con el verificador."""

    @classmethod
    def setUpClass(cls):
        cls.md = real_guide()
        assert guide_problems(cls.md) == []

    def any_problem(self, problems, *frags):
        self.assertTrue(problems, "el mutante no produjo ningun problema")
        text = " | ".join(problems).lower()
        for f in frags:
            self.assertIn(f.lower(), text)

    def test_each_exact_guard_is_required_by_the_fences_that_copy_or_delete(self):
        for guard in (GUARD_TMP, GUARD_DOTS) + GUARD_VARS:
            with self.subTest(guard[:40]):
                mutant = in_v8(self.md, lambda s: s.replace(guard, "$true"))
                self.assertNotEqual(mutant, self.md)
                self.any_problem(guard_problems(mutant), "sin la guarda")

    def test_the_guard_must_be_an_exact_equality_not_a_wildcard(self):
        mutant = in_v8(self.md, lambda s: s.replace('$proy -ne "$tmp\\synclayer-verif-producto"', '$proy -notlike "$tmp\\synclayer-verif-*"'))
        self.any_problem(guard_problems(mutant), "sin la guarda")

    def test_the_current_folder_guard_is_required_to_delete(self):
        mutant = in_v8(self.md, lambda s: s.replace(GUARD_CWD, "$true"))
        self.any_problem(guard_problems(mutant), "carpeta actual")

    def test_the_git_folder_of_the_copy_and_the_git_root_are_checked(self):
        mutant = in_v8(self.md, lambda s: s.replace(GIT_DIR_CHECK, "$true"))
        self.any_problem(guard_problems(mutant), ".git de la copia")
        mutant = in_v8(self.md, lambda s: s.replace("rev-parse --show-toplevel", "rev-parse --git-dir"))
        self.any_problem(guard_problems(mutant), "raiz de git")

    def test_every_git_status_asks_for_the_untracked_files(self):
        mutant = replace_in_block(self.md, "V8-2", "git -C $proy status --short --untracked-files=all", "git -C $proy status --short")
        self.any_problem(guard_problems(mutant), "untracked-files")
        self.any_problem(block_problems("V8-2", v8_blocks(replace_in_block(self.md, "V8-2", "--untracked-files=all", "", 4))[0]["V8-2"]), "untracked-files")

    def test_the_gh_environment_is_checked_before_each_external_step(self):
        for ident in ("V8-13", "V8-16", "V8-17"):
            with self.subTest(ident):
                mutant = replace_in_block(self.md, ident, GH_ENV, "$false")
                self.any_problem(guard_problems(mutant), ident)
                self.any_problem(block_problems(ident, v8_blocks(mutant)[0][ident]), "GH_REPO")

    def test_the_synclayer_gitignore_is_created_with_its_two_bytes(self):
        mutant = replace_in_block(self.md, "V8-1", "[byte[]](42, 10)", "[byte[]](42)")
        self.any_problem(guard_problems(mutant), "42 y 10")
        mutant = replace_in_block(self.md, "V8-1", "Gitignore de .synclayer: exacto", "otra cosa")
        self.any_problem(block_problems("V8-1", v8_blocks(mutant)[0]["V8-1"]), "Gitignore de .synclayer: exacto")

    def test_the_settings_restore_never_touches_the_claude_json_and_checks_the_copies(self):
        mutant = replace_in_block(self.md, "V8-1", "'perfil-todos.ps1' = $PROFILE.CurrentUserAllHosts\n       'perfil-host.ps1' = $PROFILE.CurrentUserCurrentHost\n       'p-settings.json' = \"$proy\\.claude\\settings.json\"\n       'p-settings-local.json' = \"$proy\\.claude\\settings.local.json\"\n     }\n     $estado",
                                  "'u-claude.json' = \"$HOME\\.claude.json\"\n       'p-settings.json' = \"$proy\\.claude\\settings.json\"\n     }\n     $estado")
        self.any_problem(guard_problems(mutant), "claude.json")
        for need in ("-ne $sumas[$k]", "Remove-Item -LiteralPath $ajustes[$k]", "estado[$k] -eq 'existe'"):
            with self.subTest(need):
                mutant = replace_in_block(self.md, "V8-1", need, "$true", 9)
                self.any_problem(guard_problems(mutant), "restaurar ajustes")

    def test_stale_phrases_are_reported(self):
        for old, why in STALE:
            with self.subTest(old[:30]):
                mutant = replace_in_block(self.md, "V8-6", "**Resultado esperado (a observar):**", old + NL + NL + "**Resultado esperado (a observar):**")
                self.any_problem(guard_problems(mutant), "frase vieja")

    def test_a_chained_block_must_say_it_is_undone_only_if_you_do_not_continue(self):
        for ident in CHAINED:
            with self.subTest(ident):
                mutant = mutate_part(self.md, ident, "undo", acc("s@olo si NO sigues con"), "si no sigues con")
                self.any_problem(block_problems(ident, v8_blocks(mutant)[0][ident]), "solo si no sigues")

    def test_a_chained_block_must_say_what_state_it_starts_from(self):
        for ident in CHAINED + ALWAYS_RESTORE[:-1]:
            with self.subTest(ident):
                blocks, _ = v8_blocks(self.md)
                body = blocks[ident]
                pos = body.find("**Deshacer:**")
                steps = STARTS_FROM.sub("toma", body[:pos])
                self.assertNotEqual(steps, body[:pos])
                self.any_problem(block_problems(ident, steps + body[pos:]), "parte del")

    def test_an_independent_block_must_say_it_restores_always(self):
        for ident in ALWAYS_RESTORE:
            with self.subTest(ident):
                mutant = mutate_part(self.md, ident, "undo", "restaura siempre", "restaura")
                self.any_problem(block_problems(ident, v8_blocks(mutant)[0][ident]), "restaura siempre")

    def test_the_settings_blocks_are_used_where_a_session_can_write_them(self):
        for ident in ALSO_SETTINGS:
            for label in (AJUSTES_ANTES, AJUSTES_DESPUES):
                with self.subTest(ident, label=label):
                    mutant = mutate_part(self.md, ident, "steps", label, "x")
                    self.any_problem(block_problems(ident, v8_blocks(mutant)[0][ident]), "Ajustes")
            with self.subTest(ident, label="restaurar"):
                blocks, _ = v8_blocks(self.md)
                body = blocks[ident].replace(AJUSTES_RESTAURAR, "x")
                self.any_problem(block_problems(ident, body), "restaurar")

    def test_the_hostile_card_step_runs_the_release_up_to_question_one(self):
        blocks, _ = v8_blocks(self.md)
        body = flat(blocks["V8-9"])
        self.assertIn("/sl-release minor", body)
        self.assertNotIn("Corre `/sl-release` (s" + acc("@olo lee") + ")", body)

    def test_the_after_block_is_guarded_and_deletes_by_exact_name(self):
        self.assertEqual(after_problems(self.md), [])
        s = sec(self.md, T_AFTER)
        for need in (GUARD_TMP, GUARD_DOTS, GUARD_CWD, "1..17", "$h.FullName", "-match '^\\.claude-hashes-"):
            with self.subTest(need):
                mutant = self.md.replace(s, s.replace(need, "$true"))
                self.assertNotEqual(mutant, self.md)
                self.any_problem(after_problems(mutant), "Despues")
        mutant = self.md.replace(s, s.replace("Test-Path -LiteralPath $d) { throw", "$true) { throw"))
        self.any_problem(after_problems(mutant), "Test-Path")
        mutant = self.md.replace(s, s.replace("rmdir /s /q \"$d\"", "rmdir /s /q \"$d\" -Recurse"))
        self.any_problem(after_problems(mutant), "-recurse")

    def test_the_after_block_has_its_parse_clean_form(self):
        s = sec(self.md, T_AFTER)
        self.assertEqual(len(re.findall(r"^```powershell", s, re.M)), 1)
        self.assertIn("& {", s)


class ThisFileIsClean(unittest.TestCase):
    def test_this_file_is_ascii_and_has_no_hidden_characters(self):
        with open(__file__, "rb") as fh:
            data = fh.read()
        self.assertEqual([b for b in data if b > 127], [])
        self.assertEqual(hidden_char_hits(data.decode("ascii")), [])

    def test_this_file_does_not_run_the_commands_it_describes(self):
        with open(__file__, encoding="ascii") as fh:
            text = fh.read()
        for word in ("sub" + "process", "os." + "system", "Pop" + "en"):
            self.assertNotIn(word, text)


if __name__ == "__main__":
    unittest.main()
