"""Pruebas de la documentacion de la Fase 9, T4 (comprobaciones estaticas, solo biblioteca estandar).

Fijan lo que T4 escribio: la seccion del README "Nivel por proyecto" y sus tres apartados, la tabla de certezas con su
marca de no verificado, la ausencia de la redaccion de la Fase 8 ("Fase 9, no disponible", `level` exige `--global`,
`--cwd` reservado), las seis reglas `permissions.ask` y que `*--confirm*` cubre tambien el borrado de `level --inherit`,
sin porcentajes fuera del avance ni rutas personales, el avance de la fase (5 de 5) coherente entre README y PLAN.md, las
skills al dia, la guia docs/agentes.md y CLAUDE.md e HISTORY.md.

Las comprobaciones son funciones que reciben el texto, para alimentarlas con textos mutados: el control de mutacion
EJECUTA el verificador sobre el mutante. Aqui no se escribe ningun nombre de agente (los de la guia se vigilan con
`new_text_problems` de test_phase8_docs). El archivo es ASCII: los acentos y los emojis se escriben como escapes.
"""

import contextlib
from decimal import Decimal, ROUND_HALF_UP
from fractions import Fraction
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import history_ref  # noqa: E402
import names as nm  # noqa: E402,F401  (los nombres de agente salen de aqui; este archivo no escribe ninguno)
import build_commands  # noqa: E402
import test_phase8_docs as p8  # noqa: E402
from test_phase5_docs import read_text, section  # noqa: E402
from test_phase6_docs import claim_problems, outside_zones, proven_problems, sentences  # noqa: E402
from test_phase8_readme import PHASE9_STALE, EXTRA_VOCAB  # noqa: E402

README = os.path.join(ROOT, "README.md")
PLAN = os.path.join(ROOT, "PLAN.md")
CLAUDE_MD = os.path.join(ROOT, "CLAUDE.md")
HISTORY = os.path.join(ROOT, "HISTORY.md")
GUIDE = os.path.join(ROOT, "docs", "agentes.md")

NL = chr(10)
E = "\u00e9"
TITLE = "Nivel por proyecto"
SUBTITLES = ("Qu" + E + " copia y qu" + E + " no", "Lo observado y lo no verificado", "Versionar las copias")
LIMITS_TITLE = "L\u00edmites de los comandos"
TIMELINE = "L\u00ednea de tiempo y avance"
COMMANDS_TITLE = "Comandos"
UNVERIFIED = re.compile(r"no verificad[oa]s?|sin verificar|no (est\u00e1 )?verificad[oa]", re.I)
PERSONAL = re.compile(r"[A-Za-z]:\\Users\\|/Users/[a-z]|/home/[a-z]", re.I)
# Frases del README que usan la palabra "esfuerzo" en su sentido corriente o como el ajuste del nivel (lista cerrada).
VOCAB_IDIOMS = ("el modelo y el esfuerzo de ese nivel", "el modelo y el esfuerzo de una copia")
GREEN, WHITE, DIV, TIMES = "\U0001F7E9", "\u2B1C", "\u00f7", "\u00d7"

# Unidades cerradas de la Fase 9: 5 de 5 al cerrar la fase (2026-12-07).
PHASE9_DONE = 5
PHASE9_UNITS = 5
# Fase 10 (cerrada, 2026-12-07): 4 de 4 unidades; el global son diez fases con el mismo peso.
PHASE10_DONE = 4
PHASE10_UNITS = 4
# Fase 11 (depuracion del backlog): cerrada, 8 de 8 (2026-12-08).
PHASE11_DONE = 8
PHASE11_UNITS = 8
# Fase 12 (backlog abierto y verificacion en real, alta el 2026-12-08): PHASE12_DONE es el UNICO valor que sube en cada cierre de
# unidad (0 a 8). Los frentes (A 5 unidades, B 2, C 1) y el global salen de el: global = (GLOBAL_DONE + 100 x k / n) / GLOBAL_PHASES,
# con GLOBAL_DONE las once fases cerradas (11 x 100). El texto de once fases queda aceptado como historico (no se mira).
PHASE12_DONE = 7  # el cierre NO cuenta como unidad hasta que exista una suite completa verde (decision del propietario, 2026-12-09)
PHASE12_UNITS = 8
FRONTS12 = (5, 2, 1)
# Fase 13A (PRD, tarjetas, backlog y sprints, alta el 2026-12-11): PHASE13A_DONE es el valor que sube en cada cierre de unidad (0 a 18).
# Global = (GLOBAL_DONE + 100 x PHASE12_DONE / 8 + 100 x PHASE13A_DONE / 18 + 100 x PHASE13B_DONE / 12) / GLOBAL_PHASES.
PHASE13A_DONE = 18  # cerrada el 2026-12-15: la suite completa corrio por modulos y en serie (4082 pruebas OK en 44 modulos)
PHASE13A_UNITS = 18
# Fase 13B (release y agentes, plan aprobado el 2026-12-15, rama feat/producto-release): PHASE13B_DONE sube en cada cierre de unidad (0 a 12).
PHASE13B_DONE = 12  # cerrada el 2026-12-18: suite completa por modulos y en serie (4370 pruebas, 4369 OK y 1 fallo ya corregido)
PHASE13B_UNITS = 12
GLOBAL_PHASES = 14
GLOBAL_DONE = 1100


def expected_global():
    """(global exacto, porcentaje redondeado, cuadros) del avance vigente: (GLOBAL_DONE + 100 x k / n) / GLOBAL_PHASES."""
    glob = Fraction(GLOBAL_DONE) + Fraction(100 * PHASE12_DONE, PHASE12_UNITS) + Fraction(100 * PHASE13A_DONE, PHASE13A_UNITS)
    glob += Fraction(100 * PHASE13B_DONE, PHASE13B_UNITS)
    glob /= GLOBAL_PHASES
    return glob, half_up(glob), half_up(glob / 10)


def half_up(x):
    """Entero mas cercano a la fraccion `x` (la mitad sube), sin coma flotante."""
    return int((Fraction(x) + Fraction(1, 2)) // 1)


def dec_text(x, places=None):
    """`x` (Fraction) como lo escriben los documentos: coma decimal; sin `places`, exacto sin ceros finales; con `places`, redondeado y sin decimales si es entero."""
    d = Decimal(Fraction(x).numerator) / Decimal(Fraction(x).denominator)
    if places is not None:
        if Fraction(x).denominator == 1:
            return "%d" % Fraction(x).numerator
        d = d.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)
    s = format(d, "f")
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return s.replace(".", ",")


def phase11_pct():
    """Porcentaje exacto de la fase 11 (Fraction) y su texto como lo escriben las filas (`12,5`)."""
    p = Fraction(100 * PHASE11_DONE, PHASE11_UNITS)
    return p, dec_text(p)


def phase12_pct():
    """Porcentaje exacto de la fase 12 (Fraction) y su texto como lo escriben las filas (`12,5`)."""
    p = Fraction(100 * PHASE12_DONE, PHASE12_UNITS)
    return p, dec_text(p)


def phase13a_pct():
    """Porcentaje exacto de la fase 13A (Fraction) y su texto como lo escriben las filas."""
    p = Fraction(100 * PHASE13A_DONE, PHASE13A_UNITS)
    return p, dec_text(p, 2)


def phase13b_pct():
    """Porcentaje exacto de la fase 13B (Fraction) y su texto como lo escriben las filas."""
    p = Fraction(100 * PHASE13B_DONE, PHASE13B_UNITS)
    return p, dec_text(p, 2)


def fronts12(k=None):
    """Unidades cerradas por frente de la fase 12 (A, B, C) con k cerradas: A primero, luego B, luego C."""
    k = PHASE12_DONE if k is None else k
    out = []
    for size in FRONTS12:
        done = min(k, size)
        out.append(done)
        k -= done
    return tuple(out)


def drop(text, rx):
    """El texto sin las coincidencias de `rx` (sin distinguir mayusculas)."""
    return re.sub(rx, "ZZ", text, flags=re.I | re.S)


def flat(text):
    return " ".join(text.split())


def missing(table, text, prefix):
    f = flat(text)
    return [prefix + "falta: " + label for label, rx in table if not re.search(rx, f, re.I)]


def common_problems(label, text):
    """Higiene comun: Claude Code real o G1 sin la marca, frases dichas como probadas, promesas y porcentajes, rutas
    personales y la redaccion de la Fase 8."""
    problems = [label + ": " + p for p in claim_problems(text)]
    problems += [label + ": " + p for p in proven_problems(text)]
    problems += [label + ": " + p for p in p8.vocab_problems(text, EXTRA_VOCAB + VOCAB_IDIOMS)]
    problems += [label + ": redaccion de la Fase 8: " + s[:70] for s in sentences(text) if PHASE9_STALE.search(s)]
    if PERSONAL.search(text):
        problems.append(label + ": ruta o nombre personal")
    return problems


# --- README: "Nivel por proyecto" -------------------------------------------------------------------------------------
SECTION_REQUIRED = (
    ("flujo: /sl-level N", r"`/sl-level 5`.{0,200}synclayer-config\.json.{0,60}s.lo la clave `level`"),
    ("flujo: /sl-dryrun con Alcance", r"`/sl-dryrun`.{0,200}`Alcance: proyecto <ruta>`"),
    ("flujo: /sl-apply pregunta", r"`/sl-apply`.{0,200}AskUserQuestion"),
    ("flujo: reiniciar sesiones", r"reinicia las sesiones abiertas.{0,60}sin verificar"),
    ("flujo: --inherit en dos pasos", r"`/sl-level --inherit`.{0,400}Huella del borrado.{0,400}`level --inherit --confirm HUELLA`"),
    ("flujo: --inherit pregunta con la opcion de no borrar primera",
     r"--inherit.{0,500}opci.n de no borrar va primera y ninguna va marcada como recomendada"),
    ("status: copias del proyecto", r"Copias del proyecto: K de N al dia"),
    ("lo configurado no cuenta como en vigor", r"configurado y todav.a no aplicado nunca cuenta como en vigor"),
    ("plan de la fase", r"2026-12-01-fase9-nivel-por-proyecto"),
    ("copia tres agentes", r"Copia tres agentes"),
    ("el criterio es el frontmatter, no una lista de nombres", r"no es una lista de nombres.{0,200}no lleva `hooks:`"),
    ("los agentes con guarda no se copian", r"No copia `[a-z]+`, `[a-z]+` ni `[a-z]+`: su guarda \(`hooks:`\).{0,200}no se ejecut"),
    ("los tres que no cambian con el nivel tampoco", r"no cambian con el nivel y tampoco se copian"),
    ("alias y planes salen de la global", r"alias y la carpeta de planes salen de la configuraci.n global.{0,200}s.lo admite `level`"),
    ("el estado va en el proyecto", r"<proyecto>/\.claude/synclayer-manifest\.json"),
    ("el respaldo va junto a -Target", r"junto a `-Target`, nunca dentro del proyecto"),
    ("un agente propio con el nombre de una copia", r"agente propio del proyecto con el nombre de una copia.{0,80}MODIFICADO.{0,40}exit 3|"
                                                    r"agente propio del proyecto con el nombre de una copia.{0,80}`MODIFICADO`.{0,60}3"),
    ("observado con -p y CLI 2.1.310", r"Observado el 2026-12-04 con `claude -p`.{0,200}CLI 2\.1\.310"),
    ("no es evidencia de la interfaz interactiva", r"No es evidencia de la interfaz interactiva"),
    ("versionar: nadie escribe .gitignore", r"no escribe ning.n `\.gitignore`"),
    ("versionar: quien clone hereda el nivel", r"quienes clonen el repositorio heredan ese nivel"),
    ("versionar: como excluirlas", r"\.git/info/exclude"),
    ("versionar: status avisa", r"`status` avisa cuando hay una configuraci.n de proyecto sin estado del proyecto"),
)

# (etiqueta, regex sobre la columna Afirmacion, regex sobre la columna Certeza)
CERTAINTY_ROWS = (
    ("la copia reemplaza al global", r"copia .{0,60}agents/<nombre>\.md.{0,10} reemplaza al agente global", r"Observado en modo no interactivo"),
    ("sin duplicados", r"muestra cada agente una sola vez", r"Observado en modo no interactivo"),
    ("desde una subcarpeta", r"Desde una subcarpeta", r"Observado en modo no interactivo"),
    ("worktree con copias versionadas", r"worktree con las copias versionadas", r"Observado en modo no interactivo"),
    ("worktree sin copias versionadas", r"worktree sin copias versionadas", r"No verificado"),
    ("hooks de una copia de proyecto", r"hooks:.{0,60}copia de proyecto se ejecutan", r"\*\*No\*\*.{0,80}no se ejecutaron"),
    ("/agents interactivo", r"/agents.{0,40}sesi.n interactiva", r"No verificado"),
    ("con alias, el alias instalado", r"Con alias, el nombre que debe igualar la copia es el alias instalado", r"No verificado"),
    ("sesiones abiertas", r"sesiones abiertas ven las copias nuevas sin reiniciar", r"No verificado"),
    ("como identifica Claude Code a un agente", r"identifica Claude Code a un agente de proyecto", r"No verificado"),
    ("efecto en una delegacion real", r"efecto del modelo y el esfuerzo de una copia", r"No verificado"),
)
CERTAINTY_MARK = re.compile(r"observado en modo no interactivo|no verificado|\*\*no\*\*", re.I)


def section_problems(md):
    """La seccion "Nivel por proyecto": titulo unico, sus tres apartados `###` en orden, las piezas, el indice."""
    problems = []
    if len(re.findall(r"^## " + re.escape(TITLE) + r"\s*$", md, re.M)) != 1:
        return ["falta la seccion unica '## %s'" % TITLE]
    sec = section(md, TITLE)
    heads = re.findall(r"^### (.+?)\s*$", sec, re.M)
    if tuple(heads) != SUBTITLES:
        problems.append("los apartados ### no son %r (hay %r)" % (SUBTITLES, tuple(heads)))
    problems += missing(SECTION_REQUIRED, sec, "Nivel por proyecto: ")
    problems += common_problems("Nivel por proyecto", sec)
    if not UNVERIFIED.search(sec):
        problems.append("Nivel por proyecto: falta la marca 'no verificado'")
    anchors = ("(#nivel-por-proyecto)", "(#qu" + E + "-copia-y-qu" + E + "-no)", "(#lo-observado-y-lo-no-verificado)",
               "(#versionar-las-copias)")
    problems += ["el indice no enlaza " + a for a in anchors if a not in md]
    return problems


def table_rows(sec):
    """[(afirmacion, certeza)] de la tabla de certezas (la que tiene la columna Certeza)."""
    rows = []
    in_table = False
    for line in sec.split(NL):
        s = line.strip()
        if s.startswith("|") and re.search(r"\|\s*Certeza\s*\|", s):
            in_table = True
            continue
        if in_table:
            if not s.startswith("|"):
                break
            if re.fullmatch(r"\|[\s:\-|]+\|", s):
                continue
            cells = [c.strip() for c in s.strip("|").split("|")]
            if len(cells) == 2:
                rows.append((cells[0], cells[1]))
    return rows


def certainty_problems(md):
    sec = section(md, TITLE) or ""
    rows = table_rows(sec)
    if not rows:
        return ["tabla de certezas: no se encuentra (columnas Afirmacion y Certeza)"]
    problems = []
    for claim, cert in rows:
        if not CERTAINTY_MARK.search(cert):
            problems.append("tabla de certezas: fila sin marca de observado ni de no verificado: " + claim[:50])
        if re.search(r"probad[oa]|funciona", cert, re.I) and not re.search(r"no verificad|no se ejecutaron", cert, re.I):
            problems.append("tabla de certezas: certeza dicha como probada: " + claim[:50])
    for label, claim_rx, cert_rx in CERTAINTY_ROWS:
        hit = [(c, k) for c, k in rows if re.search(claim_rx, c, re.I)]
        if len(hit) != 1:
            problems.append("tabla de certezas: falta (o se repite) la fila: " + label)
        elif not re.search(cert_rx, hit[0][1], re.I):
            problems.append("tabla de certezas: la fila '%s' no dice %r" % (label, cert_rx))
    if sum(1 for _, k in rows if re.search(r"no verificado", k, re.I)) < 6:
        problems.append("tabla de certezas: hay menos de seis filas 'No verificado'")
    return problems


def stale_problems(label, text):
    """Ninguna frase de la Fase 8 sobre el nivel por proyecto ("Fase 9, no disponible", level exige --global,
    --cwd reservado)."""
    return [label + ": redaccion de la Fase 8: " + s[:70] for s in sentences(text) if PHASE9_STALE.search(s)]


# --- reglas permissions.ask -------------------------------------------------------------------------------------------
ASK_RULES = ("Bash(*--confirm*)", "PowerShell(*--confirm*)", "Bash(*install.ps1*)", "PowerShell(*install.ps1*)",
             "Bash(*sl_cli.py*)", "PowerShell(*sl_cli.py*)")
OPTIONAL_ASK_RULES = ("Bash(*launcher.py* level *)", "Bash(*launcher.py* alias *)", "Bash(*launcher.py* plans *)",
                      "PowerShell(*launcher.py* level *)", "PowerShell(*launcher.py* alias *)", "PowerShell(*launcher.py* plans *)")


def ask_rules_problems(md):
    sec = section(md, LIMITS_TITLE)
    if sec is None:
        return ["falta la seccion '%s'" % LIMITS_TITLE]
    f = flat(sec)
    problems = ["reglas ask: falta la regla " + r for r in ASK_RULES + OPTIONAL_ASK_RULES if r not in sec]
    # `*--confirm*` cubre el borrado de `level --inherit --confirm`: la misma regla, las dos cosas que el modelo no hace solo
    if not re.search(r"Bash\(\*--confirm\*\).{0,600}level --inherit --confirm.{0,200}instalar y borrar", f):
        problems.append("reglas ask: falta que *--confirm* cubre tambien el borrado de level --inherit")
    if not re.search(r"cubre tambi.n la escritura del nivel del proyecto.{0,80}level N. sin .{0,3}--global", f):
        problems.append("reglas ask: falta que la regla de level cubre el nivel del proyecto")
    if not re.search(r"heur.stica, no un control", f):
        problems.append("reglas ask: falta 'una heuristica, no un control'")
    if not re.search(r"Esas reglas est.n sin verificar.{0,40}Sin verificar: su sintaxis, la precedencia deny, ask, allow", f):
        problems.append("reglas ask: falta que sintaxis y precedencia estan sin verificar")
    if not re.search(r"no volver a preguntar.{0,60}(crea una regla `allow`|una regla `allow`)", f):
        problems.append("reglas ask: falta la advertencia de 'no volver a preguntar'")
    return problems


# --- el avance --------------------------------------------------------------------------------------------------------
def arithmetic_forms():
    """Formas de la aritmetica vigente (k = PHASE12_DONE, j = PHASE13A_DONE, b = PHASE13B_DONE): la general y la completa con comas decimales, calculadas con fracciones."""
    k, n, j, m, b, u = PHASE12_DONE, PHASE12_UNITS, PHASE13A_DONE, PHASE13A_UNITS, PHASE13B_DONE, PHASE13B_UNITS
    share12 = Fraction(100 * k, n)
    share13 = Fraction(100 * j, m)
    share13b = Fraction(100 * b, u)
    total = GLOBAL_DONE + share12 + share13 + share13b
    glob = total / GLOBAL_PHASES
    pct = dec_text(glob, 2)
    # README: (11 x 100 + 100 x k / n + 100 x j / m + 100 x b / u) / 14 = (1100 + c12 + c13 + c13b) / 14 = total / 14 = pct %;
    # PLAN.md: (1100 + 100 x k / n + 100 x j / m + 100 x b / u) / 14 = total / 14 = pct %
    parts = "100 %s %d %s %d + 100 %s %d %s %d + 100 %s %d %s %d" % (TIMES, k, DIV, n, TIMES, j, DIV, m, TIMES, b, DIV, u)
    general = ["(%d %s 100 + %s) %s %d =" % (GLOBAL_DONE // 100, TIMES, parts, DIV, GLOBAL_PHASES),
               "(%d + %s) %s %d =" % (GLOBAL_DONE, parts, DIV, GLOBAL_PHASES)]
    tail = ["(%d + %s + %s + %s) %s %d = %s %s %d = %s %%" % (GLOBAL_DONE, dec_text(share12), dec_text(share13, 2), dec_text(share13b, 2), DIV, GLOBAL_PHASES,
                                                              dec_text(total, 2), DIV, GLOBAL_PHASES, pct),
            "(%d + %s) %s %d = %s %s %d = %s %%" % (GLOBAL_DONE, parts, DIV, GLOBAL_PHASES, dec_text(total, 2), DIV, GLOBAL_PHASES, pct)]
    return general, tail


def progress_problems(md, label, global_row, phase_row, phase10_row, phase11_row, phase12_row, phase13a_row, fronts_rx, phase13b_row):
    """El avance de la fase 9, el de la fase 10 (cerrada, 4 de 4), el de la fase 11 (cerrada), el de la fase 12 (PHASE12_DONE de PHASE12_UNITS, con sus frentes) y el global vigente, con la aritmetica, en README o
    PLAN.md (`md`: el texto de la seccion)."""
    problems = []
    m = re.search(phase_row + r"\s*\|\s*((?:" + GREEN + "|" + WHITE + r")+)\s*\|\s*\*\*(\d+)%\*\*\s*\|\s*(\d+) de (\d+)", md)
    if not m:
        return [label + ": no se encuentra la fila de la fase 9"]
    squares, pct, k, n = m.group(1), int(m.group(2)), int(m.group(3)), int(m.group(4))
    if (k, n) != (PHASE9_DONE, PHASE9_UNITS):
        problems.append("%s: la fase 9 dice %d de %d, se esperaba %d de %d" % (label, k, n, PHASE9_DONE, PHASE9_UNITS))
    if pct != round(100 * k / n):
        problems.append("%s: el porcentaje de la fase 9 (%d) no sale de %d de %d" % (label, pct, k, n))
    if (len(squares), squares.count(GREEN)) != (10, int(pct / 10 + 0.5)):
        problems.append("%s: los cuadros de la fase 9 no son %d de 10" % (label, int(pct / 10 + 0.5)))
    m10 = re.search(phase10_row + r"\s*\|\s*((?:" + GREEN + "|" + WHITE + r")+)\s*\|\s*\*\*(\d+)%\*\*\s*\|\s*(\d+) de (\d+)", md)
    if not m10:
        problems.append(label + ": no se encuentra la fila de la fase 10")
        k10, n10 = PHASE10_DONE, PHASE10_UNITS
    else:
        squares10, pct10, k10, n10 = m10.group(1), int(m10.group(2)), int(m10.group(3)), int(m10.group(4))
        if (k10, n10) != (PHASE10_DONE, PHASE10_UNITS):
            problems.append("%s: la fase 10 dice %d de %d, se esperaba %d de %d" % (label, k10, n10, PHASE10_DONE, PHASE10_UNITS))
        if pct10 != round(100 * k10 / n10):
            problems.append("%s: el porcentaje de la fase 10 (%d) no sale de %d de %d" % (label, pct10, k10, n10))
        if (len(squares10), squares10.count(GREEN)) != (10, int(pct10 / 10 + 0.5)):
            problems.append("%s: los cuadros de la fase 10 no son %d de 10" % (label, int(pct10 / 10 + 0.5)))
    m11 = re.search(phase11_row + r"\s*\|\s*((?:" + GREEN + "|" + WHITE + r")+)\s*\|\s*\*\*(\d+(?:,\d+)?)%\*\*\s*\|\s*(\d+) de (\d+)", md)
    if not m11:
        problems.append(label + ": no se encuentra la fila de la fase 11")
    else:
        squares11, pct11, k11, n11 = m11.group(1), m11.group(2), int(m11.group(3)), int(m11.group(4))
        if (k11, n11) != (PHASE11_DONE, PHASE11_UNITS):
            problems.append("%s: la fase 11 dice %d de %d, se esperaba %d de %d" % (label, k11, n11, PHASE11_DONE, PHASE11_UNITS))
        exact11, text11 = phase11_pct()
        if pct11 != text11:
            problems.append("%s: el porcentaje de la fase 11 (%s) no sale de %d de %d (%s)" % (label, pct11, k11, n11, text11))
        sq11 = half_up(exact11 / 10)
        if (len(squares11), squares11.count(GREEN)) != (10, sq11):
            problems.append("%s: los cuadros de la fase 11 no son %d de 10" % (label, sq11))
    m12 = re.search(phase12_row + r"\s*\|\s*((?:" + GREEN + "|" + WHITE + r")+)\s*\|\s*\*\*(\d+(?:,\d+)?)%\*\*\s*\|\s*(\d+) de (\d+)", md)
    if not m12:
        problems.append(label + ": no se encuentra la fila de la fase 12")
    else:
        squares12, pct12, k12, n12 = m12.group(1), m12.group(2), int(m12.group(3)), int(m12.group(4))
        if (k12, n12) != (PHASE12_DONE, PHASE12_UNITS):
            problems.append("%s: la fase 12 dice %d de %d, se esperaba %d de %d" % (label, k12, n12, PHASE12_DONE, PHASE12_UNITS))
        exact12, text12 = phase12_pct()
        if pct12 != text12:
            problems.append("%s: el porcentaje de la fase 12 (%s) no sale de %d de %d (%s)" % (label, pct12, k12, n12, text12))
        sq12 = half_up(exact12 / 10)
        if (len(squares12), squares12.count(GREEN)) != (10, sq12):
            problems.append("%s: los cuadros de la fase 12 no son %d de 10" % (label, sq12))
    m13 = re.search(phase13a_row + r"\s*\|\s*((?:" + GREEN + "|" + WHITE + r")+)\s*\|\s*\*\*(\d+(?:,\d+)?)%\*\*\s*\|\s*(\d+) de (\d+)", md)
    if not m13:
        problems.append(label + ": no se encuentra la fila de la fase 13A")
    else:
        squares13, pct13, k13, n13 = m13.group(1), m13.group(2), int(m13.group(3)), int(m13.group(4))
        if (k13, n13) != (PHASE13A_DONE, PHASE13A_UNITS):
            problems.append("%s: la fase 13A dice %d de %d, se esperaba %d de %d" % (label, k13, n13, PHASE13A_DONE, PHASE13A_UNITS))
        exact13, text13 = phase13a_pct()
        if pct13 != text13:
            problems.append("%s: el porcentaje de la fase 13A (%s) no sale de %d de %d (%s)" % (label, pct13, k13, n13, text13))
        sq13 = half_up(exact13 / 10)
        if (len(squares13), squares13.count(GREEN)) != (10, sq13):
            problems.append("%s: los cuadros de la fase 13A no son %d de 10" % (label, sq13))
    m13b = re.search(phase13b_row + r"\s*\|\s*((?:" + GREEN + "|" + WHITE + r")+)\s*\|\s*\*\*(\d+(?:,\d+)?)%\*\*\s*\|\s*(\d+) de (\d+)", md)
    if not m13b:
        problems.append(label + ": no se encuentra la fila de la fase 13B")
    else:
        squares13b, pct13b, k13b, n13b = m13b.group(1), m13b.group(2), int(m13b.group(3)), int(m13b.group(4))
        if (k13b, n13b) != (PHASE13B_DONE, PHASE13B_UNITS):
            problems.append("%s: la fase 13B dice %d de %d, se esperaba %d de %d" % (label, k13b, n13b, PHASE13B_DONE, PHASE13B_UNITS))
        exact13b, text13b = phase13b_pct()
        if pct13b != text13b:
            problems.append("%s: el porcentaje de la fase 13B (%s) no sale de %d de %d (%s)" % (label, pct13b, k13b, n13b, text13b))
        sq13b = half_up(exact13b / 10)
        if (len(squares13b), squares13b.count(GREEN)) != (10, sq13b):
            problems.append("%s: los cuadros de la fase 13B no son %d de 10" % (label, sq13b))
    fm = re.search(fronts_rx, md)
    if not fm:
        problems.append(label + ": no se encuentran los frentes de la fase 12")
    elif tuple(int(x) for x in fm.groups()) != fronts12():
        problems.append("%s: los frentes de la fase 12 dicen %s, se esperaba %s" % (label, tuple(int(x) for x in fm.groups()), fronts12()))
    glob, glob_pct, glob_sq = expected_global()
    g = re.search(global_row + r"\s*\|\s*((?:" + GREEN + "|" + WHITE + r")+)\s*\|\s*\*\*(\d+)%\*\*\s*\|\s*(\d+) fases", md)
    if not g:
        problems.append(label + ": no se encuentra la fila del proyecto completo")
    else:
        if int(g.group(2)) != glob_pct:
            problems.append("%s: el global dice %s%%, sale %s%%" % (label, g.group(2), glob_pct))
        if (len(g.group(1)), g.group(1).count(GREEN)) != (10, glob_sq):
            problems.append("%s: los cuadros del global no son %d de 10" % (label, glob_sq))
        if int(g.group(3)) != GLOBAL_PHASES:
            problems.append("%s: el global cuenta %s fases, se esperaban %d" % (label, g.group(3), GLOBAL_PHASES))
    # la aritmetica vigente: la forma general siempre; la forma entera completa cuando k la deja entera
    general, tail = arithmetic_forms()
    if not any(f in md for f in general):
        problems.append("%s: falta la aritmetica %r" % (label, general[0]))
    if not any(f in md for f in tail):
        problems.append("%s: falta la aritmetica %r" % (label, tail[0]))
    return problems, k


README_FRONTS_RX = r"con los frentes A \([^)]*\) en (\d+) " + DIV + r" 5, B \([^)]*\) en (\d+) " + DIV + r" 2 y C \([^)]*\) en (\d+) " + DIV + " 1"
PLAN_FRONTS_RX = r"frentes A (\d+) " + DIV + r" 5, B (\d+) " + DIV + r" 2 y C (\d+) " + DIV + " 1"


def bump_fronts(text, rx):
    """`text` con el primer numero (frente A) de la frase de frentes cambiado a otro valor: sirve para cualquier k, porque parte del texto real."""
    m = re.search(rx, text)
    assert m, "no se encuentra la frase de frentes"
    a = int(m.group(1))
    s, e = m.span(1)
    return text[:s] + str((a + 1) % 10) + text[e:]


def progress_all(readme, plan):
    out = []
    ks = []
    for label, text, grow, prow, p10row, p11row, p12row, p13row, frx, p13brow in (
            ("README", section(readme, TIMELINE) or "", r"\| \*\*Proyecto completo\*\* ", r"\| 9\. Nivel por proyecto ",
             r"\| 10\. Comando [^|]*", r"\| 11\. Depuraci[^|]*", r"\| 12\. Backlog[^|]*", r"\| 13A\. PRD[^|]*",
             README_FRONTS_RX, r"\| 13B\. Release[^|]*"),
            ("PLAN.md", plan, r"\| \*\*Proyecto completo\*\* ", r"\| \*\*9\. Nivel por proyecto\*\* ",
             r"\| \*\*10\. Comando [^|]*", r"\| \*\*11\. Depuraci[^|]*", r"\| \*\*12\. Backlog[^|]*", r"\| \*\*13A\. PRD[^|]*",
             PLAN_FRONTS_RX, r"\| \*\*13B\. Release[^|]*")):
        res = progress_problems(text, label, grow, prow, p10row, p11row, p12row, p13row, frx, p13brow)
        if isinstance(res, tuple):
            out += res[0]
            ks.append(res[1])
        else:
            out += res
    if len(ks) == 2 and ks[0] != ks[1]:
        out.append("README y PLAN.md no dicen lo mismo de la fase 9: %r" % ks)
    return out


# --- skills al dia ----------------------------------------------------------------------------------------------------
def skills_check(root):
    """(codigo de salida, stderr) de `build_commands --check` sobre `root`."""
    err = io.StringIO()
    with contextlib.redirect_stderr(err):
        code = build_commands.main(["--check", "--root", root])
    return code, err.getvalue()


# --- guia, CLAUDE.md e HISTORY.md -------------------------------------------------------------------------------------
GUIDE_REQUIRED = (
    ("level N en el proyecto", r"`/sl-level N`.{0,200}proyecto actual.{0,120}<proyecto>/\.claude/synclayer-config\.json"),
    ("level N --global", r"`/sl-level N --global`.{0,200}global"),
    ("level - --global", r"`/sl-level - --global`.{0,100}vuelve el 5"),
    ("level --inherit en dos pasos", r"`/sl-level --inherit`.{0,300}dos pasos.{0,300}`--confirm <huella>`.{0,200}una de las dos formas que borran"),
    ("la linea Alcance", r"`Alcance: global` o `Alcance: proyecto <ruta>`"),
    ("dryrun: --global opcional", r"`/sl-dryrun`.{0,200}`--global` es opcional.{0,200}proyecto actual si .{0,40}propio"),
    ("apply: mismo alcance", r"`/sl-apply`.{0,60}mismo alcance que `/sl-dryrun`"),
    ("tres agentes en el proyecto", r"tres agentes con el modelo y el esfuerzo de ese nivel|"
                                    r"tres agentes con los ajustes de modelo de ese nivel"),
    ("los agentes con guarda no se copian", r"agentes con guarda no se copian y siguen el nivel global"),
)


def guide_problems(md):
    sec = section(md, COMMANDS_TITLE)
    if sec is None:
        return ["guia: falta el apartado '%s'" % COMMANDS_TITLE]
    problems = missing(GUIDE_REQUIRED, md, "guia: ")
    problems += ["guia: texto viejo: " + p for p in ("Sin `--global` no cambia nada y avisa",) if p in flat(md)]
    problems += ["guia: " + s for s in stale_problems("Comandos", sec)]
    f = flat(md)
    bullet = re.search(r"\*\*Nivel por proyecto \(copias de SyncLayer\)\.\*\*.*?(?=\n- \*\*|\n\*\*|\Z)", md, re.S)
    if not bullet:
        problems.append("guia: falta el apartado 'Nivel por proyecto (copias de SyncLayer)'")
    else:
        b = bullet.group(0)
        if not UNVERIFIED.search(b):
            problems.append("guia: el apartado del nivel por proyecto no lleva la marca de no verificado")
        problems += ["guia: " + p for p in claim_problems(b) + proven_problems(b)]
        problems += ["guia: " + p for p in p8.new_text_problems(b)]
    problems += ["guia: " + p for p in p8.new_text_problems(sec)]
    return problems


CLAUDE_REQUIRED = (
    ("T1 a T4", r"T1 a T4"),
    ("bullet Fase 9, T4", r"Fase 9, T4 \(skills con alcance"),
    ("advertencia viva del lanzador", r"ADVERTENCIA VIVA.{0,300}sl_cli\.py. del .RBOL DE TRABAJO"),
    ("alcance de dryrun y apply", r"alcance por defecto"),
    ("level --inherit", r"level --inherit"),
)


def claude_problems(md):
    problems = missing(CLAUDE_REQUIRED, md, "CLAUDE.md: ")
    m = re.search(r"  - Fase 9, T4 \(skills con alcance.*?(?=\n  - |\n- |\n## |\Z)", md, re.S)
    if not m:
        return problems + ["CLAUDE.md: no se encuentra el bullet 'Fase 9, T4'"]
    block = m.group(0)
    problems += ["CLAUDE.md T4: " + p for p in proven_problems(block)]
    problems += ["CLAUDE.md T4: " + p for p in claim_problems(block) if "promesas" not in p]
    if PERSONAL.search(block):
        problems.append("CLAUDE.md T4: ruta o nombre personal")
    return problems


HISTORY_REQUIRED = (
    ("entrada de T4", r"### A.adido \(Fase 9, T4\)"),
    ("entrada del cierre", r"### A.adido \(Fase 9, cierre\)"),
    ("avance 5 de 5", r"5 de 5 unidades de la Fase 9"),
    ("aritmetica 900", r"900 " + DIV + r" 9"),
)


def history_problems(md):
    # la seccion es la valida (Sin publicar o versionada) que lleva la pieza identificativa (la entrada de T4); las demas piezas
    # se exigen EN ESA seccion. Sin esa seccion todas las piezas faltan (el mensaje de cada una sale igual).
    body = history_ref.section_with(md, HISTORY_REQUIRED[0][1], re.I | re.S) or ""
    return missing(HISTORY_REQUIRED, body, "HISTORY.md: ")


class ReadmeSection(unittest.TestCase):
    def setUp(self):
        self.md = read_text(README)

    def test_the_real_section_is_complete(self):
        self.assertEqual(section_problems(self.md), [])

    def test_every_piece_dies_when_its_text_is_removed(self):
        sec = section(self.md, TITLE)
        for label, rx in SECTION_REQUIRED:
            with self.subTest(piece=label):
                mutated = self.md.replace(sec, drop(flat(sec), rx), 1)
                self.assertNotEqual(mutated, self.md)
                self.assertIn("Nivel por proyecto: falta: " + label, section_problems(mutated))

    def test_the_headings_are_checked(self):
        for old, new in ((("## " + TITLE), "## Otro"), (("### " + SUBTITLES[0]), "### X"), (("### " + SUBTITLES[2]), "### Y")):
            with self.subTest(heading=old):
                self.assertNotEqual(section_problems(self.md.replace(old, new, 1)), [])
        self.assertNotEqual(section_problems(self.md + "\n## " + TITLE + "\n\nx\n"), [])
        swapped = self.md.replace("### " + SUBTITLES[0], "### TMP", 1).replace("### " + SUBTITLES[1], "### " + SUBTITLES[0], 1)\
            .replace("### TMP", "### " + SUBTITLES[1], 1)
        self.assertNotEqual(section_problems(swapped), [])

    def test_the_index_links_each_heading(self):
        for anchor in ("(#nivel-por-proyecto)", "(#qu" + E + "-copia-y-qu" + E + "-no)", "(#versionar-las-copias)",
                       "(#lo-observado-y-lo-no-verificado)"):
            with self.subTest(anchor=anchor):
                self.assertTrue(any("el indice no enlaza" in p for p in section_problems(self.md.replace(anchor, "(#x)"))))

    def test_claims_about_claude_code_real_need_the_unverified_mark(self):
        sec = section(self.md, TITLE)
        for label, extra in (("sin marca", "Claude Code real aplica el nivel de cada copia."),
                             ("G1", "G1 quedo cerrado sin problemas."),
                             ("probado", "El efecto en Claude Code real esta probado y funciona."),
                             ("verificado", "Que la copia reemplaza al global en Claude Code real esta verificado.")):
            with self.subTest(mutation=label):
                mutated = self.md.replace(sec, sec + "\n" + extra + "\n", 1)
                self.assertNotEqual(section_problems(mutated), [])
        # y una frase con la marca pasa
        ok = self.md.replace(sec, sec + "\nClaude Code real aplica el nivel de cada copia: no verificado.\n", 1)
        self.assertEqual(section_problems(ok), [])

    def test_no_promises_percentages_or_personal_paths_outside_the_progress(self):
        sec = section(self.md, TITLE)
        for label, extra in (("promesa", "Ahorra tokens en cada delegacion."), ("porcentaje", "Mejora un 20 %."),
                             ("ruta personal", "C:\\Users\\x\\y"), ("ruta posix", "/home/usuario/proyecto")):
            with self.subTest(mutation=label):
                self.assertNotEqual(section_problems(self.md.replace(sec, sec + "\n" + extra + "\n", 1)), [])
        outside = outside_zones(self.md)
        sec_o = section(outside, TITLE)
        self.assertEqual(claim_problems(sec_o), [])
        self.assertIsNone(PERSONAL.search(outside))

    def test_the_vocabulary_idiom_is_the_only_extra(self):
        sec = section(self.md, TITLE)
        mutated = self.md.replace(sec, sec + "\nEl esfuerzo del agente sube.\n", 1)
        self.assertTrue(any("vocabulario" in p for p in section_problems(mutated)))


class CertaintyTable(unittest.TestCase):
    def setUp(self):
        self.md = read_text(README)

    def test_the_real_table_is_complete(self):
        self.assertEqual(certainty_problems(self.md), [])

    def test_a_row_without_its_mark_fails(self):
        rows = table_rows(section(self.md, TITLE))
        self.assertGreaterEqual(len(rows), len(CERTAINTY_ROWS))
        for claim, cert in rows:
            with self.subTest(row=claim[:40]):
                mutated = self.md.replace("| " + claim + " | " + cert + " |", "| " + claim + " | Verificado |", 1)
                self.assertNotEqual(mutated, self.md)
                self.assertNotEqual(certainty_problems(mutated), [])

    def test_an_unverified_row_said_as_observed_fails(self):
        for label, claim_rx, cert_rx in CERTAINTY_ROWS:
            rows = table_rows(section(self.md, TITLE))
            claim, cert = [(c, k) for c, k in rows if re.search(claim_rx, c, re.I)][0]
            if re.search(r"no verificado", cert, re.I):
                with self.subTest(row=label):
                    mutated = self.md.replace("| " + claim + " | " + cert + " |",
                                              "| " + claim + " | Observado en modo no interactivo |", 1)
                    self.assertNotEqual(mutated, self.md)
                    self.assertTrue(any(label in p for p in certainty_problems(mutated)))

    def test_a_missing_row_fails(self):
        for label, claim_rx, _ in CERTAINTY_ROWS:
            rows = table_rows(section(self.md, TITLE))
            claim, cert = [(c, k) for c, k in rows if re.search(claim_rx, c, re.I)][0]
            with self.subTest(row=label):
                mutated = self.md.replace("| " + claim + " | " + cert + " |" + NL, "", 1)
                self.assertNotEqual(mutated, self.md)
                self.assertTrue(any(label in p for p in certainty_problems(mutated)))

    def test_hooks_of_a_project_copy_are_not_said_to_run(self):
        mutated = re.sub(r"\| \*\*No\*\*: observado[^\n]*\|", "| Si, se ejecutan |", self.md, count=1)
        self.assertNotEqual(mutated, self.md)
        self.assertNotEqual(certainty_problems(mutated), [])

    def test_without_the_table_it_fails(self):
        sec = section(self.md, TITLE)
        mutated = self.md.replace(sec, sec.replace("| Afirmaci\u00f3n | Certeza |", "| A | B |", 1), 1)
        self.assertNotEqual(mutated, self.md)
        self.assertNotEqual(certainty_problems(mutated), [])


class NoPhase8Wording(unittest.TestCase):
    def test_the_readme_has_no_phase_9_not_available(self):
        md = read_text(README)
        self.assertNotIn("Fase 9, no disponible", outside_zones(md))
        self.assertEqual(stale_problems("README", outside_zones(md)), [])

    def test_the_verifier_catches_the_phase_8_phrases(self):
        for bad in ("El nivel por proyecto: Fase 9, no disponible.", "El comando level exige --global para escribir.",
                    "La opcion --cwd se acepta y no se usa: esta reservada.", "Llega en la Fase 9."):
            with self.subTest(text=bad):
                self.assertNotEqual(stale_problems("x", bad), [])
        md = read_text(README)
        self.assertNotEqual(stale_problems("README", outside_zones(md) + "\nEl nivel por proyecto: Fase 9, no disponible.\n"), [])

    def test_the_skills_and_templates_have_no_phase_8_wording(self):
        base = os.path.join(ROOT, "skills")
        files = [os.path.join(base, d, "SKILL.md") for d in sorted(os.listdir(base))]
        src = os.path.join(ROOT, "tools", "commands_src")
        files += [os.path.join(src, f) for f in sorted(os.listdir(src))]
        self.assertGreaterEqual(len(files), 14 + 7)
        for path in files:
            with self.subTest(file=os.path.relpath(path, ROOT)):
                text = read_text(path)
                self.assertNotIn("Fase 9, no disponible", text)
                self.assertEqual(stale_problems("skill", text), [])


class AskRules(unittest.TestCase):
    def setUp(self):
        self.md = read_text(README)

    def test_the_real_text_has_the_six_rules_and_the_inherit_coverage(self):
        self.assertEqual(ask_rules_problems(self.md), [])

    def test_each_rule_dies_when_removed(self):
        sec = section(self.md, LIMITS_TITLE)
        for rule in ASK_RULES + OPTIONAL_ASK_RULES:
            with self.subTest(rule=rule):
                mutated = self.md.replace(sec, sec.replace(rule, "X"), 1)
                self.assertNotEqual(mutated, self.md)
                self.assertIn("reglas ask: falta la regla " + rule, ask_rules_problems(mutated))

    def test_confirm_must_cover_the_inherit_deletion(self):
        sec = section(self.md, LIMITS_TITLE)
        mutated = self.md.replace(sec, sec.replace("el borrado de `level --inherit --confirm`", "otra cosa"), 1)
        self.assertNotEqual(mutated, self.md)
        self.assertTrue(any("cubre tambien el borrado" in p for p in ask_rules_problems(mutated)))

    def test_the_level_rule_must_cover_the_project_level(self):
        sec = section(self.md, LIMITS_TITLE)
        mutated = self.md.replace(sec, sec.replace("(`level N` sin `--global`)", "(otra cosa)"), 1)
        self.assertNotEqual(mutated, self.md)
        self.assertTrue(any("cubre el nivel del proyecto" in p for p in ask_rules_problems(mutated)))

    def test_the_rules_stay_a_heuristic_and_unverified(self):
        sec = section(self.md, LIMITS_TITLE)
        for old, expected in (("una heur\u00edstica, no un control", "heuristica"), ("Esas reglas est\u00e1n sin verificar", "sintaxis"),
                              ("no volver a preguntar", "no volver a preguntar")):
            with self.subTest(piece=old):
                mutated = self.md.replace(sec, sec.replace(old, "otra cosa"), 1)
                self.assertNotEqual(mutated, self.md)
                self.assertTrue(any(expected in p for p in ask_rules_problems(mutated)))


class Progress(unittest.TestCase):
    def setUp(self):
        self.readme = read_text(README)
        self.plan = read_text(PLAN)

    def test_the_real_progress_is_5_of_5_in_both_files(self):
        self.assertEqual(progress_all(self.readme, self.plan), [])

    def test_the_numbers_are_the_ones_of_the_task(self):
        # fase 9: 5 de 5; fase 10: 4 de 4; fase 11: 8 de 8 (10 cuadros cada una); fase 12: PHASE12_DONE de 8; global (1100 + 100 k / 8 + 100 j / 18 + 100 b / 12) / 14
        self.assertEqual((PHASE9_DONE, PHASE9_UNITS), (5, 5))
        self.assertEqual((PHASE10_DONE, PHASE10_UNITS), (4, 4))
        self.assertEqual((PHASE11_DONE, PHASE11_UNITS), (8, 8))
        self.assertEqual((PHASE12_UNITS, GLOBAL_PHASES, GLOBAL_DONE, sum(FRONTS12)), (8, 14, 1100, 8))
        self.assertEqual(PHASE13A_UNITS, 18)
        self.assertEqual(PHASE13B_UNITS, 12)
        self.assertTrue(0 <= PHASE13B_DONE <= PHASE13B_UNITS)
        self.assertTrue(0 <= PHASE13A_DONE <= PHASE13A_UNITS)
        self.assertTrue(0 <= PHASE12_DONE <= PHASE12_UNITS)
        self.assertEqual(sum(fronts12()), PHASE12_DONE)
        glob, pct, squares = expected_global()
        k = PHASE12_DONE
        exact12, pct12 = phase12_pct()
        sq12 = half_up(exact12 / 10)
        for text in (section(self.readme, TIMELINE), self.plan):
            self.assertIn(GREEN * 10 + " | **100%** | 5 de 5", text)
            self.assertIn(GREEN * 10 + " | **100%** | 4 de 4", text)
            self.assertIn(GREEN * squares + WHITE * (10 - squares) + " | **%d%%** | %d fases" % (pct, GLOBAL_PHASES), text)
            self.assertIn(GREEN * 10 + " | **100%** | 8 de 8", text)
            self.assertIn(GREEN * sq12 + WHITE * (10 - sq12) + " | **%s%%** | %d de %d" % (pct12, k, PHASE12_UNITS), text)
            exact13, pct13 = phase13a_pct()
            sq13 = half_up(exact13 / 10)
            self.assertIn(GREEN * sq13 + WHITE * (10 - sq13) + " | **%s%%** | %d de %d" % (pct13, PHASE13A_DONE, PHASE13A_UNITS), text)
            exact13b, pct13b = phase13b_pct()
            sq13b = half_up(exact13b / 10)
            self.assertIn(GREEN * sq13b + WHITE * (10 - sq13b) + " | **%s%%** | %d de %d" % (pct13b, PHASE13B_DONE, PHASE13B_UNITS), text)

    def test_each_mutation_is_caught(self):
        sec = section(self.readme, TIMELINE)
        row = GREEN * 10 + " | **100%** | 5 de 5"
        # formas vigentes (cualquier k de 0 a 8), calculadas; los mutantes parten de ellas
        glob, gpct, gsq = expected_global()
        exact12, pct12 = phase12_pct()
        sq12 = half_up(exact12 / 10)
        general, tail = arithmetic_forms()

        def no_arith(text):
            for form in general + tail:
                text = text.replace(form, "(11 " + TIMES + " 100) " + DIV + " 11 =")
            return text

        g_row = " | **%d%%** | %d fases" % (gpct, GLOBAL_PHASES)
        g_squares = GREEN * gsq + WHITE * (10 - gsq) + g_row
        g_sq_bad = GREEN * (gsq - 1 if gsq > 0 else 1) + WHITE * (10 - (gsq - 1 if gsq > 0 else 1)) + g_row
        g_pct_bad = " | **%d%%** | %d fases" % (gpct - 1 if gpct > 0 else 1, GLOBAL_PHASES)
        g_phases_bad = " | **%d%%** | %d fases" % (gpct, GLOBAL_PHASES - 1)
        f12 = "| **%s%%** | %d de %d" % (pct12, PHASE12_DONE, PHASE12_UNITS)
        k_bad = PHASE12_DONE + 1 if PHASE12_DONE < PHASE12_UNITS else PHASE12_DONE - 1
        f12_bad = "| **%s%%** | %d de %d" % (pct12, k_bad, PHASE12_UNITS)

        def at12(text):
            # solo la fila de la fase 12 (la 11 trae `| **100%** | 8 de 8` antes)
            i = text.index("Backlog y verific")
            return text[:i] + text[i:].replace(f12, f12_bad, 1)

        def at11(text):
            # la fase 11 reabierta (solo su fila: otra fase cerrada puede traer `| **100%** | 8 de 8` antes)
            i = text.index("Depuraci")
            return text[:i] + text[i:].replace(GREEN * 10 + " | **100%** | 8 de 8", GREEN * 9 + WHITE + " | **88%** | 7 de 8", 1)

        def at12_full(text):
            # la fase 12 dada por cerrada: 8 de 8, 100 %, 10 cuadros (con k = 8 ya lo esta: entonces, otro k)
            i = text.index("Backlog y verific")
            return text[:i] + text[i:].replace(f12, f12_bad if PHASE12_DONE == PHASE12_UNITS else "| **100%** | 8 de 8", 1)

        def stale11(text):
            # el estado de once fases: global 100 %, 10 cuadros, 11 fases
            return text.replace(g_squares, GREEN * 10 + " | **100%** | 11 fases", 1)

        def stale12(text):
            # el estado de doce fases (antes del alta de la 13A): global 99 %, 10 cuadros, 12 fases
            return text.replace(g_squares, GREEN * 10 + " | **99%** | 12 fases", 1)

        def stale13(text):
            # el estado de trece fases (antes del alta de la 13B): global 99 %, 10 cuadros, 13 fases
            return text.replace(g_squares, GREEN * 10 + " | **99%** | 13 fases", 1)

        f13b = "| **%s%%** | %d de %d" % (phase13b_pct()[1], PHASE13B_DONE, PHASE13B_UNITS)
        k13b_bad = PHASE13B_DONE + 1 if PHASE13B_DONE < PHASE13B_UNITS else PHASE13B_DONE - 1
        f13b_bad = "| **%s%%** | %d de %d" % (phase13b_pct()[1], k13b_bad, PHASE13B_UNITS)

        def at13b(text):
            i = text.index("Release y agentes")
            return text[:i] + text[i:].replace(f13b, f13b_bad, 1)

        f13 = "| **%s%%** | %d de %d" % (phase13a_pct()[1], PHASE13A_DONE, PHASE13A_UNITS)
        k13_bad = PHASE13A_DONE + 1 if PHASE13A_DONE < PHASE13A_UNITS else PHASE13A_DONE - 1
        f13_bad = "| **%s%%** | %d de %d" % (phase13a_pct()[1], k13_bad, PHASE13A_UNITS)

        def at13(text):
            i = text.index("PRD, tarjetas, backlog")
            return text[:i] + text[i:].replace(f13, f13_bad, 1)

        mutants = {
            "README: 4 de 5": (self.readme.replace(sec, sec.replace(row, GREEN * 10 + " | **100%** | 4 de 5", 1), 1), self.plan),
            "README: 7 cuadros": (self.readme.replace(sec, sec.replace(row, GREEN * 7 + WHITE * 3 + " | **100%** | 5 de 5", 1), 1), self.plan),
            "README: 95 a 99": (self.readme.replace(sec, sec.replace(g_row, g_pct_bad, 1), 1), self.plan),
            "README: global con 9 cuadros": (self.readme.replace(sec, sec.replace(g_squares, g_sq_bad, 1), 1), self.plan),
            "README: fase 10 en 1 de 4": (self.readme.replace(sec, sec.replace(GREEN * 10 + " | **100%** | 4 de 4", GREEN * 3 + WHITE * 7 + " | **25%** | 1 de 4", 1), 1), self.plan),
            "README: fase 10 en 7 cuadros": (self.readme.replace(sec, sec.replace(GREEN * 10 + " | **100%** | 4 de 4", GREEN * 7 + WHITE * 3 + " | **100%** | 4 de 4", 1), 1), self.plan),
            "README: fase 10 en 2 de 4": (self.readme.replace(sec, sec.replace(GREEN * 10 + " | **100%** | 4 de 4", GREEN * 5 + WHITE * 5 + " | **50%** | 2 de 4", 1), 1), self.plan),
            "README: sin fila de la fase 10": (self.readme.replace(sec, sec.replace("| 10. Comando", "| 10. Otra", 1), 1), self.plan),
            "README: sin aritmetica": (self.readme.replace(sec, no_arith(sec)), self.plan),
            "README: global con 10 fases": (self.readme.replace(sec, sec.replace(g_row, g_phases_bad, 1), 1), self.plan),
            "README: fase 12 con otro k": (self.readme.replace(sec, at12(sec), 1), self.plan),
            "README: fase 12 en 8 de 8": (self.readme.replace(sec, at12_full(sec), 1), self.plan),
            "README: texto de once fases (global 100 %, 11 fases)": (self.readme.replace(sec, stale11(sec), 1), self.plan),
            "README: texto de doce fases (global 99 %, 12 fases)": (self.readme.replace(sec, stale12(sec), 1), self.plan),
            "README: texto de trece fases (global 99 %, 13 fases)": (self.readme.replace(sec, stale13(sec), 1), self.plan),
            "README: fase 13B con otro k": (self.readme.replace(sec, at13b(sec), 1), self.plan),
            "README: sin fila de la fase 13B": (self.readme.replace(sec, sec.replace("| 13B. Release", "| 13B. Otra", 1), 1), self.plan),
            "README: fase 13A con otro k": (self.readme.replace(sec, at13(sec), 1), self.plan),
            "README: sin fila de la fase 13A": (self.readme.replace(sec, sec.replace("| 13A. PRD", "| 13A. Otra", 1), 1), self.plan),
            "README: fase 11 reabierta": (self.readme.replace(sec, at11(sec), 1), self.plan),
            "README: sin fila de la fase 12": (self.readme.replace(sec, sec.replace("| 12. Backlog", "| 12. Otra", 1), 1), self.plan),
            "README: frentes de la fase 12 cambiados": (self.readme.replace(sec, bump_fronts(sec, README_FRONTS_RX), 1), self.plan),
            "PLAN: 4 de 5": (self.readme, self.plan.replace("| 5 de 5 (T1 a T4 y el cierre) |", "| 4 de 5 (T1 a T4) |", 1)),
            "PLAN: 80 %": (self.readme, self.plan.replace("**100%** | 5 de 5 (T1", "**80%** | 5 de 5 (T1", 1)),
            "PLAN: global con otro porcentaje": (self.readme, self.plan.replace(g_row, g_pct_bad, 1)),
            "PLAN: fase 10 en 1 de 4": (self.readme, self.plan.replace("**100%** | 4 de 4 (T1", "**25%** | 1 de 4 (T1", 1)),
            "PLAN: fase 10 en 4 cuadros": (self.readme, self.plan.replace(GREEN * 10 + " | **100%** | 4 de 4 (T1", GREEN * 7 + WHITE * 3 + " | **100%** | 4 de 4 (T1", 1)),
            "PLAN: sin fila de la fase 10": (self.readme, self.plan.replace("**10. Comando", "**10. Otra", 1)),
            "PLAN: sin aritmetica": (self.readme, no_arith(self.plan)),
            "PLAN: fase 12 con otro k": (self.readme, at12(self.plan)),
            "PLAN: fase 12 en 8 de 8": (self.readme, at12_full(self.plan)),
            "PLAN: texto de once fases (global 100 %, 11 fases)": (self.readme, stale11(self.plan)),
            "PLAN: texto de doce fases (global 99 %, 12 fases)": (self.readme, stale12(self.plan)),
            "PLAN: texto de trece fases (global 99 %, 13 fases)": (self.readme, stale13(self.plan)),
            "PLAN: fase 13B con otro k": (self.readme, at13b(self.plan)),
            "PLAN: sin fila de la fase 13B": (self.readme, self.plan.replace("**13B. Release", "**13B. Otra", 1)),
            "PLAN: fase 13A con otro k": (self.readme, at13(self.plan)),
            "PLAN: sin fila de la fase 13A": (self.readme, self.plan.replace("**13A. PRD", "**13A. Otra", 1)),
            "PLAN: sin fila de la fase 12": (self.readme, self.plan.replace("**12. Backlog", "**12. Otra", 1)),
            "PLAN: frentes de la fase 12 cambiados": (self.readme, bump_fronts(self.plan, PLAN_FRONTS_RX)),
            "PLAN: sin fila": (self.readme, self.plan.replace("9. Nivel por proyecto", "9. Otra", 1)),
        }
        for label, (readme, plan) in mutants.items():
            with self.subTest(mutation=label):
                self.assertNotEqual((readme, plan), (self.readme, self.plan))
                self.assertNotEqual(progress_all(readme, plan), [])

    def test_readme_and_plan_must_agree(self):
        sec = section(self.readme, TIMELINE)
        # los dos coherentes entre si pero con otro k: el esperado (5) lo detecta
        row = GREEN * 10 + " | **100%** | 5 de 5 |"
        readme4 = self.readme.replace(sec, sec.replace(row, GREEN * 8 + WHITE * 2 + " | **80%** | 4 de 5 |", 1), 1)
        self.assertNotEqual(readme4, self.readme)
        self.assertTrue(any("la fase 9 dice 4 de 5" in p for p in progress_all(readme4, self.plan)))


class SkillsUpToDate(unittest.TestCase):
    def test_the_real_skills_are_up_to_date(self):
        self.assertEqual(skills_check(ROOT)[0], 0)
        run = subprocess.run([sys.executable, "-B", os.path.join(ROOT, "tools", "build_commands.py"), "--check"],
                             cwd=ROOT, capture_output=True, text=True, timeout=120)
        self.assertEqual(run.returncode, 0, run.stderr)

    def _copy(self):
        tmp = tempfile.mkdtemp(prefix="sl-p9-")
        self.addCleanup(shutil.rmtree, tmp, True)
        shutil.copytree(os.path.join(ROOT, "skills"), os.path.join(tmp, "skills"))
        os.makedirs(os.path.join(tmp, "tools"))
        shutil.copytree(os.path.join(ROOT, "tools", "commands_src"), os.path.join(tmp, "tools", "commands_src"))
        return tmp

    def test_a_copy_is_up_to_date(self):
        self.assertEqual(skills_check(self._copy())[0], 0)

    def test_an_edited_skill_is_caught(self):
        tmp = self._copy()
        path = os.path.join(tmp, "skills", "sl-level", "SKILL.md")
        with open(path, "ab") as f:
            f.write(b"\nUna linea editada a mano.\n")
        code, err = skills_check(tmp)
        self.assertEqual(code, 1)
        self.assertIn("sl-level", err)

    def test_an_edited_template_without_regenerating_is_caught(self):
        tmp = self._copy()
        path = os.path.join(tmp, "tools", "commands_src", "dryrun.md")
        with open(path, "ab") as f:
            f.write(b"\nOtra frase.\n")
        code, err = skills_check(tmp)
        self.assertEqual(code, 1)
        self.assertIn("dryrun", err)

    def test_the_skills_carry_the_phase_9_scopes(self):
        level = read_text(os.path.join(ROOT, "skills", "sl-level", "SKILL.md"))
        self.assertIn("--inherit", level)
        self.assertIn("AskUserQuestion", level)
        for name in ("sl-dryrun", "sl-apply"):
            with self.subTest(skill=name):
                self.assertIn("Alcance:", read_text(os.path.join(ROOT, "skills", name, "SKILL.md")))


class GuideCommands(unittest.TestCase):
    def setUp(self):
        self.md = read_text(GUIDE)

    def test_the_real_guide_describes_the_project_scope(self):
        self.assertEqual(guide_problems(self.md), [])

    def test_every_piece_dies_when_removed(self):
        for label, rx in GUIDE_REQUIRED:
            with self.subTest(piece=label):
                self.assertNotEqual(drop(flat(self.md), rx), flat(self.md))
                self.assertIn("guia: falta: " + label, guide_problems(drop(self.md, rx)))

    def test_the_old_text_is_caught(self):
        self.assertTrue(any("texto viejo" in p for p in guide_problems(self.md + "\nSin `--global` no cambia nada y avisa.\n")))

    def test_a_role_name_or_the_default_plans_folder_is_caught(self):
        bullet = "**Nivel por proyecto (copias de SyncLayer).**"
        role = nm.DEVELOPER
        for label, extra in (("rol", " " + role), ("carpeta", " docs/plans/x")):
            with self.subTest(mutation=label):
                self.assertNotEqual(guide_problems(self.md.replace(bullet, bullet + extra, 1)), [])

    def test_the_unverified_mark_is_required_in_the_guide_bullet(self):
        mutated = self.md.replace("no est\u00e1 verificado: se observ\u00f3", "esta probado: se observ\u00f3", 1)
        self.assertNotEqual(mutated, self.md)
        self.assertNotEqual(guide_problems(mutated), [])


class RulesAskTheProjectLevel(unittest.TestCase):
    """S1: rules/agentes.md manda mirar tambien la configuracion del proyecto y usar /sl-status (origen del nivel)."""

    def setUp(self):
        self.md = read_text(p8.RULES)

    def test_the_real_rules_pass(self):
        self.assertEqual(p8.rules_problems(self.md), [])

    def test_each_new_phrase_dies_when_removed(self):
        for phrase in p8.PROJECT_PHRASES + (p8.ASK_PHRASE,):
            with self.subTest(phrase=phrase[:30]):
                mutated = self.md.replace(phrase, "x")
                self.assertNotEqual(mutated, self.md)
                self.assertNotEqual(p8.rules_problems(mutated), [])

    def test_the_old_wording_cannot_return(self):
        self.assertNotIn("lee esos dos", self.md)
        old = self.md.replace(p8.ASK_PHRASE, "usa `/sl-status` o lee esos dos archivos")
        self.assertNotEqual(p8.rules_problems(old), [])


class ClaudeAndHistory(unittest.TestCase):
    def setUp(self):
        self.claude = read_text(CLAUDE_MD)
        self.history = read_text(HISTORY)

    def test_claude_md_has_the_t4_bullet(self):
        self.assertEqual(claude_problems(self.claude), [])

    def test_claude_md_pieces_die_when_removed(self):
        for label, rx in CLAUDE_REQUIRED:
            with self.subTest(piece=label):
                mutated = drop(flat(self.claude), rx)    # una frase puede partirse en dos lineas
                self.assertNotEqual(mutated, flat(self.claude))
                self.assertIn("CLAUDE.md: falta: " + label, claude_problems(mutated))

    def test_claude_md_t4_bullet_claims_need_the_mark(self):
        self.assertEqual(claude_problems(self.claude), [])
        injected = re.sub(r"(  - Fase 9, T4 \(skills con alcance[^\n]*\n)", r"\1    Claude Code real aplica las copias: verificado.\n",
                          self.claude, count=1)
        self.assertNotEqual(injected, self.claude)
        self.assertNotEqual(claude_problems(injected), [])

    def test_history_has_the_t4_entry(self):
        self.assertEqual(history_problems(self.history), [])

    def test_history_pieces_die_when_removed(self):
        for label, rx in HISTORY_REQUIRED:
            with self.subTest(piece=label):
                mutated = drop(self.history, rx)
                self.assertNotEqual(mutated, self.history)
                self.assertIn("HISTORY.md: falta: " + label, history_problems(mutated))
        self.assertNotEqual(history_problems(history_ref.break_headings(self.history)), [])


if __name__ == "__main__":
    unittest.main()
