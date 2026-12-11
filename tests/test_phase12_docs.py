"""Pruebas de la documentacion del cierre de la Fase 12 (C1, U30; comprobaciones estaticas, solo biblioteca estandar).

Fijan lo que escribira la documentacion del cierre (C2) de la fase de backlog abierto y verificacion en real (plan
docs/plans/2026-12-08-fase12-backlog-y-verificacion.md, seccion del Cierre, D46 a D54 y las notas de T1 a T7): README
("Comandos", "Limites de los comandos", "Estructura" y "Pruebas"), CLAUDE.md, HISTORY.md, PLAN.md, la guia docs/agentes.md y el
backlog. Mientras la documentacion no exista, las pruebas del texto real fallan con un mensaje que dice que falta. No escriben
ningun texto: solo lo exigen.

Reutilizan la maquinaria de tests/test_phase11_docs.py (`Target`, `drop`, `md_of`, `bullet_of`, `heading_frags`). Para que los
verificadores no dependan de lo que escriba C2, cada objetivo trae un texto de muestra sintetico (`fixture`) que los satisface: las
pruebas de mutacion EJECUTAN el verificador sobre la muestra y sobre sus mutantes (sin cada pieza, con una pieza dicha como
probada, con una frase vieja), y esas pasan hoy. Las pruebas del texto real son las que quedan en rojo hasta C2.

Lo que la Fase 12 deja falso y este archivo vigila (fuera de la linea de tiempo): la opcion C (borrar por handle) ya no esta "en el
backlog" sino DESCARTADA con motivo (D51); `_strict_state` ya no exige exactamente los cinco roles de copia; la forma sin
argumento de /sl-clear ya no escribe cuando no puede correr el lanzador; el avance de la fase es 7 de 8 (en CLAUDE.md y en
tests/test_phase9_docs.py, donde PHASE12_DONE vale 7). DECISION DEL PROPIETARIO (2026-12-09): la suite completa (C3) NO se corrio
(un intento no termino en 2 h con otro proyecto compitiendo por CPU) y la fase queda en 7 de 8, global 99 %, hasta que exista una
suite completa verde: el cierre NO cuenta como unidad y ningun documento afirma una suite verde de la Fase 12 ni la da por cerrada.

Aqui no se escribe ningun nombre de agente (los de las pruebas salen de `nm`). El archivo es ASCII: los acentos van como `.` dentro
de las expresiones regulares o como `chr(...)`.
"""

import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import names as nm  # noqa: E402  (los nombres de agente salen de aqui; este archivo no escribe ninguno)
import test_phase9_docs as p9  # noqa: E402
import test_phase11_docs as p11  # noqa: E402
from test_phase5_docs import read_text, section  # noqa: E402
from test_phase6_docs import outside_zones, project_doc_problems, proven_problems  # noqa: E402

README = p11.README
CLAUDE_MD = p11.CLAUDE_MD
HISTORY = p11.HISTORY
GUIDE = p11.GUIDE
BACKLOG = p11.BACKLOG
PLAN_MD = os.path.join(ROOT, "PLAN.md")

NL = p11.NL
T_COMMANDS, T_PROJECT, T_LIMITS = p11.T_COMMANDS, p11.T_PROJECT, p11.T_LIMITS
T_INSTALLER_LIMITS, T_STRUCTURE, T_TESTS, T_CLOSE = p11.T_INSTALLER_LIMITS, p11.T_STRUCTURE, p11.T_TESTS, p11.T_CLOSE
UNVERIFIED = p9.UNVERIFIED
flat = p9.flat
missing = p9.missing
Target, drop, md_of, bullet_of = p11.Target, p11.drop, p11.md_of, p11.bullet_of
heading_frags, readme_frags = p11.heading_frags, p11.readme_frags
hygiene_readme, hygiene_notes, hygiene_history = p11.hygiene_readme, p11.hygiene_notes, p11.hygiene_history
hygiene_guide, hygiene_none = p11.hygiene_guide, p11.hygiene_none

def hygiene_claude_phase(label, text):
    """Las vinetas T2 a T7 ya existen y se escribieron antes de esta prueba: se les exige lo de la prueba del caso 22 (nada de G1 o
    Claude Code real dicho como probado, sin rutas personales), no la marca en cada frase que se exige a lo nuevo."""
    problems = [label + ": " + p for p in proven_problems(text)]
    if p9.PERSONAL.search(text):
        problems.append(label + ": ruta o nombre personal")
    return problems


PLAN_PATH = r"2026-12-08-fase12-backlog-y-verificacion"
BRANCH = r"feat/backlog-y-verificacion"
GUIDE_FILE = r"verificacion-en-real\.md"
# La opcion C (D51). `Conservar` empieza por "opci" + "o" + "n C": el limite exige que no siga una letra.
OPT_C = r"(?i:opci.n C(?![a-z]))"
OPT_C_DISCARDED = OPT_C + r".{0,500}descartad|descartad.{0,500}" + OPT_C
CHECK = chr(0x2705)
WHITE = chr(0x2B1C)
DIV = chr(0xF7)
# Afirmaciones que, tras la decision del propietario (C3 no se corrio), ningun documento puede hacer de la Fase 12. (regex, etiqueta, muestra)
PHASE12_CLAIMS = (
    (r"(?<!T. de la )Fase 12 cerrada|cierre de la Fase 12[^.;]{0,120}cerrada en la rama", "la Fase 12 dada por cerrada",
     "La Fase 12 cerrada en la rama."),
    (r"Fase 12[^;]{0,80}8 de 8 unidades|Fase 12: 8 de 8", "la Fase 12 en 8 de 8", "Fase 12: 8 de 8 unidades."),
    (r"(?<!una )(?<!sin )(?<!ninguna )suite (completa )?(verde|OK)\b[^.]{0,80}Fase 12|"
     r"Fase 12[^.]{0,120}(?<!una )(?<!sin )(?<!ninguna )suite (completa )?(verde|OK)\b", "una suite verde de la Fase 12",
     "La suite verde de la Fase 12 midio 3700 pruebas."),
    (r"C3 pendiente lo anota", "C3 pendiente lo anota la sesion principal", "C3 pendiente lo anota la sesion principal."),
    (r"C4 y C5 siguen su curso", "C4 y C5 siguen su curso", "C4 y C5 siguen su curso."),
)
PHASE12_STATE = r"Fase 12 en curso: 7 de 8, falta la suite completa"


# --- extraccion de los bloques de cada documento ------------------------------------------------------------------------
def claude_bullets(prefix, expected):
    """Las vinetas `  - <prefix>...` de CLAUDE.md con sus lineas de continuacion; `expected` es el minimo."""
    def frags(md):
        return re.findall(r"^  - " + prefix + r"[^\n]*(?:\n(?!  - |- |## )[^\n]*)*", md, re.M)
    frags.expected = expected
    return frags


claude_t1_frags = claude_bullets(r"Fase 12, T1\b", 1)
claude_close_frags = claude_bullets(r"Cierre de la Fase 12\b", 1)
# T2 a T7 ya estan en CLAUDE.md; T1 y el cierre las suma C2 (cada una con su objetivo).
claude_phase_frags = claude_bullets(r"(?:Fase 12, T[1-7]\b|Cierre de la Fase 12\b)", 6)


def history_frags(md):
    """Los cuerpos de las entradas `### <verbo> (Fase 12, cierre ...)` de la seccion [Sin publicar]."""
    m = re.search(r"^## \[Sin publicar\]\s*$(.*?)(?=^## |\Z)", md, re.S | re.M)
    if not m:
        return []
    unreleased = m.group(1)
    out = []
    for head in re.finditer(r"^### \S+ \(Fase 12, (?:cierre|C1|C2)[^)]*\)[^\n]*$", unreleased, re.M):
        rest = unreleased[head.end():]
        nxt = re.search(r"^### ", rest, re.M)
        out.append(head.group(0) + (rest[:nxt.start()] if nxt else rest))
    return out


history_frags.expected = 1


def guide_frags(md):
    """La vineta de `/sl-clear` de la guia, hasta la siguiente vineta o seccion."""
    m = re.search(r"^- `/sl-clear.*?(?=\n- |\n## |\Z)", md, re.S | re.M)
    return [m.group(0)] if m else []


guide_frags.expected = 1


# --- tablas de piezas (etiqueta, regex sobre el texto aplanado) -----------------------------------------------------------
README_CMD_REQUIRED = (
    ("linea `Gitignore de .synclayer:`", r"Gitignore de \.synclayer"),
    ("la linea sale de una lista cerrada de cuatro estados",
     r"Gitignore de \.synclayer.{0,2500}\bexacto\b.{0,800}\bausente\b.{0,800}\bdistinto\b.{0,800}no verificable"),
    ("la linea queda fuera de la huella y del recuento", r"fuera de la huella.{0,80}fuera del recuento"),
    ("`exacto` no dice que el traspaso no este versionado", r"exacto.{0,250}NO significa.{0,250}versionado"),
    ("la forma sin argumento empieza por un preflight antes de escribir",
     r"preflight.{0,700}antes de escribir|antes de escribir.{0,700}preflight"),
    ("con un traspaso existente no lo lee ni lo sobrescribe y se detiene",
     r"ya hay un traspaso.{0,600}no lo lee ni lo sobrescribe.{0,800}se detiene"),
    ("nunca lee el .gitignore con las herramientas de archivo",
     r"(nunca lee|ya no lee|ya no lo lee|no lee) .{0,60}con las herramientas de archivo"),
    ("sin lanzador la forma sin argumento tampoco escribe nada", r"sin lanzador.{0,500}(tampoco escribe nada|ya no escribe nada)"),
    ("_strict_state de sl_cli acepta un subconjunto", r"_strict_state.{0,250}subconjunto"),
    ("las copias que el estado no nombra se conservan", r"que el estado no nombra.{0,250}se conserv"),
)
# Frases de la redaccion anterior que la Fase 12 deja falsas (README, secciones de comandos y de limites). (regex, etiqueta, muestra)
README_STALE12 = (
    (r"(?<!Antes \(Fase 11\) exig.a )exactamente los cinco", "el estado de proyecto exige exactamente los cinco roles",
     "El estado de proyecto debe tener exactamente los cinco roles."),
    (r"(?i:sin lanzador).{0,200}escribe igual", "sin lanzador la forma sin argumento escribe igual",
     "Sin lanzador, la forma sin argumento escribe igual y avisa."),
    (OPT_C + r".{0,250}(est.|queda) en el backlog", "la opcion C esta en el backlog",
     "Borrar por handle (opcion C) cerraria la ventana, pero esta en el backlog."),
)

README_LIMITS_REQUIRED = (
    ("motivo propio `sin identidad`", r"motivo propio .{0,3}sin identidad"),
    ("`st_ino` igual a 0", r"`?st_ino`? igual a 0"),
    ("MSG_NO_IDENTITY_INHERIT", r"MSG_NO_IDENTITY_INHERIT"),
    ("level --inherit: una configuracion sin identidad aborta el plan", r"configuraci.n sin identidad aborta el plan"),
    ("estado de proyecto: subconjunto no vacio de los roles de copia", r"subconjunto no vac.o de los roles de copia"),
    ("las reglas de dest son tres", r"reglas de `?dest`?.{0,40}(tres|3)|(tres|3) reglas de `?dest`?"),
    ("dest: Read-State con Get-AliasTableProblem",
     r"Read-State.{0,300}Get-AliasTableProblem|Get-AliasTableProblem.{0,300}Read-State"),
    ("dest: _strict_state con validate_config", r"_strict_state.{0,300}validate_config|validate_config.{0,300}_strict_state"),
    ("dest: _project_state_ok solo con el alias vigente", r"_project_state_ok.{0,300}vigente|vigente.{0,300}_project_state_ok"),
    ("opcion C (borrar por handle) descartada", OPT_C_DISCARDED),
    ("D51", r"D51"),
    ("motivo de D51: rompe la garantia de una sola llamada a os.unlink",
     r"rompe la garant.a de una sola llamada a .?os\.unlink"),
    ("la ventana que queda no se llama cerrada", r"sin llamarla cerrada|no se llama cerrad|no se cierra del todo"),
    ("sin lanzador la forma sin argumento no escribe nada", r"sin lanzador.{0,500}(ya no escribe|no escribe nada|tampoco escribe)"),
    ("enlace a docs/verificacion-en-real.md", r"\]\(docs/" + GUIDE_FILE + r"\)"),
    ("la guia la ejecuta el propietario, fuera del conteo", r"gu.a.{0,300}propietario.{0,300}fuera del conteo"),
    ("D54: las marcas se cambian despues, con el registro anotado",
     r"registro.{0,500}(marcas|sin verificar)|(marcas|sin verificar).{0,500}registro"),
    ("V6 del propietario", r"V6.{0,200}propietario|propietario.{0,200}V6"),
    ("V7 del propietario", r"V7.{0,300}propietario|propietario.{0,300}V7"),
    ("G1", r"G1"),
    ("PowerShell 7", r"PowerShell 7"),
    ("rama POSIX", r"POSIX"),
)
# Cada punto debe estar escrito como NO VERIFICADO dentro de su misma vineta. (etiqueta, regex de la vineta)
README_LIMITS_UNVERIFIED12 = (
    ("un volumen real sin identidad (solo inyeccion en las pruebas)", r"sin identidad"),
    ("el modelo real siguiendo el orden del preflight", r"preflight"),
)

README_STRUCTURE_REQUIRED = (
    ("test_phase12_docs.py", r"test_phase12_docs\.py"),
    ("test_phase12_verif.py", r"test_phase12_verif\.py"),
    ("docs/verificacion-en-real.md", GUIDE_FILE),
)
README_TESTS_REQUIRED = (
    ("Fase 12", r"Fase 12"),
    ("test_phase12_docs.py", r"test_phase12_docs\.py"),
    ("test_phase12_verif.py", r"test_phase12_verif\.py"),
    ("el cierre de la Fase 12", r"cierre de la Fase 12|Fase 12.{0,300}(el )?cierre"),
)

CLAUDE_T1_REQUIRED = (
    ("plan de la fase", PLAN_PATH),
    ("rama de la fase", BRANCH),
    ("STATUS_VERSION_LINES", r"STATUS_VERSION_LINES"),
    ("D52", r"D52"),
    ("la redaccion neutra", r"no escribe \.gitignore ni toca \.git"),
    ("U1", r"\bU1\b"),
    ("install.ps1", r"install\.ps1"),
    ("1 de 8", r"1 de 8"),
)
CLAUDE_PHASE_REQUIRED = (
    ("T2", r"Fase 12, T2\b"),
    ("T3", r"Fase 12, T3\b"),
    ("T4", r"Fase 12, T4\b"),
    ("T5", r"Fase 12, T5\b"),
    ("T6", r"Fase 12, T6\b"),
    ("T7", r"Fase 12, T7\b"),
    ("sin identidad", r"sin identidad"),
    ("MSG_NO_IDENTITY", r"MSG_NO_IDENTITY"),
    ("_strict_state acepta un subconjunto", r"_strict_state.{0,200}subconjunto"),
    ("GITIGNORE_LINE", r"GITIGNORE_LINE"),
    ("preflight", r"preflight"),
    ("D48", r"D48"),
    ("D49", r"D49"),
    ("D50", r"D50"),
    ("la guia de verificacion en real", GUIDE_FILE),
    ("tests/test_phase12_verif.py", r"test_phase12_verif\.py"),
    ("tests/test_phase12_docs.py (U30)", r"test_phase12_docs\.py"),
    ("U30", r"\bU30\b"),
    ("la opcion C descartada (D51)", OPT_C_DISCARDED),
    ("D51", r"D51"),
    ("G1", r"G1"),
    ("rama POSIX", r"POSIX"),
    ("PowerShell 7", r"PowerShell 7"),
    ("sin verificar", r"sin verificar|NO verificado|no verificado"),
)
CLAUDE_CLOSE_REQUIRED = (
    ("plan de la fase", PLAN_PATH),
    ("rama de la fase", BRANCH),
    ("7 de 8", r"7 de 8"),
    ("la fase sigue en curso, falta la suite completa", PHASE12_STATE),
    ("T1 a T7", r"T1 a T7"),
    ("C1: tests/test_phase12_docs.py", r"C1.{0,300}test_phase12_docs\.py"),
    ("C2: la documentacion", r"C2.{0,300}(README|documentaci.n)"),
    ("C3 no se corrio por decision del propietario", r"C3.{0,400}no se corri.{0,400}propietario|C3.{0,400}propietario.{0,400}no se corri"),
    ("motivo de C3: un intento no termino en 2 h con otro proyecto compitiendo por CPU",
     r"(2 h|dos horas).{0,300}CPU|CPU.{0,300}(2 h|dos horas)"),
    ("la fase se verifico solo por modulos", r"(s.lo|solo) por m.dulos"),
    ("el cierre no cuenta como unidad hasta que exista una suite completa verde",
     r"cierre no cuenta como unidad.{0,200}hasta que exista una suite completa verde"),
    ("C4: el agente de seguridad, sin Critical ni High", r"C4.{0,300}" + nm.SECURITY + r".{0,400}sin Critical ni High"),
    ("C5: el revisor, con su Important documental", r"C5.{0,300}" + nm.REVIEWER + r".{0,400}Important"),
    ("C6: la memoria", r"C6.{0,300}memoria"),
    ("la opcion C descartada (D51)", OPT_C_DISCARDED),
    ("D51", r"D51"),
    ("D54: las marcas se cambian despues del registro", r"D54"),
    ("la guia de verificacion en real", GUIDE_FILE),
    ("V6 y V7 del propietario", r"V6.{0,200}V7.{0,300}propietario|V7.{0,200}V6.{0,300}propietario"),
    ("el manifiesto", r"manifiesto"),
    ("permissions.ask", r"permissions\.ask|`ask`"),
    ("G1", r"G1"),
    ("rama POSIX", r"POSIX"),
    ("PowerShell 7", r"PowerShell 7"),
    ("sin verificar", r"sin verificar|NO verificado|no verificado"),
)

# El bullet de cierre ya no afirma ni 8 de 8, ni el recuento de una suite, ni que este en Comandos.
CLAUDE_CLOSE_STALE = (
    (r"(?<![0-9])8 de 8", "el cierre en 8 de 8", "Fase 12: 8 de 8 unidades."),
    (r"(?i:el recuento de la suite completa (est.|queda) en .?Comandos)", "el recuento de la suite esta en Comandos",
     "El recuento de la suite completa esta en Comandos."),
    (r"(?<!una )(?<!sin )(?<!ninguna )suite (completa )?(verde|OK)\b", "afirma una suite verde", "La suite verde de la Fase 12."),
    (r"\b\d{4} pruebas", "afirma un recuento de pruebas", "La suite midio 3700 pruebas."),
    (r"Fase 12 cerrada|cerrada en la rama", "dice cerrada", "Fase 12 cerrada en la rama."),
)

HISTORY_REQUIRED = (
    ("T1 a T7 y el cierre", r"T1 a T7"),
    ("C3 no se corrio, por decision del propietario", r"C3.{0,400}no se corri.{0,400}propietario|C3.{0,400}propietario.{0,400}no se corri"),
    ("la fase en curso, falta la suite completa", PHASE12_STATE),
    ("el commit que ignora .claude/ (c49fccf)", r"c49fccf.{0,200}\.claude/|\.claude/.{0,200}c49fccf"),
    ("la prueba de la documentacion (U30)", r"U30|test_phase12_docs"),
    ("el estado de proyecto como subconjunto", r"subconjunto"),
    ("el motivo sin identidad", r"sin identidad"),
    ("la linea del .gitignore", r"Gitignore de \.synclayer"),
    ("el preflight de /sl-clear", r"preflight"),
    ("la guia de verificacion en real", GUIDE_FILE),
    ("la opcion C descartada (D51)", OPT_C_DISCARDED),
    ("D51", r"D51"),
    ("sin verificar", r"sin verificar|no verificad"),
    ("avance en fracciones: 7 de 8", r"7 de 8"),
)
HISTORY_STALE = (
    (r"(?<![0-9])8 de 8", "el cierre en 8 de 8", "Avance: 8 de 8."),
    (r"(?<!una )(?<!sin )(?<!ninguna )suite (completa )?(verde|OK)\b", "afirma una suite verde", "La suite verde de la Fase 12."),
    (r"Fase 12 cerrada|cerrada en la rama", "dice cerrada", "Fase 12 cerrada en la rama."),
)

PLAN_FRONTS_REQUIRED = (
    ("frente C: 0 de 1 (el cierre no cuenta)", r"C\. Cierre.{0,300}0 . 1"),
    ("el cierre pendiente: falta la suite completa", r"Falta: .{0,40}(el cierre|C3).{0,300}suite completa"),
    ("la fase en 7 de 8", r"7 de 8"),
    ("D51", r"D51"),
)
PLAN_FRONTS_STALE = (
    (r"Hecho: (el cierre|C1)", "el frente C con el cierre hecho", "Hecho: el cierre (C1 a C6)."),
    (r"Fase 12[^.]{0,60}8 de 8", "la Fase 12 en 8 de 8", "Fase 12: 8 de 8."),
)
PLAN_TIMELINE_REQUIRED = (
    ("una fila del cierre de la Fase 12", r"\| 20\d\d-\d\d-\d\d \| (Cierre|C[1-6]) de la Fase 12"),
    ("la fila dice que C3 no se corrio y 7 de 8", r"(Cierre|C[1-6]) de la Fase 12.{0,1500}no se corri.{0,1500}7 de 8"),
    ("el global: 1187,5 entre 12 es 98,96", r"1187,5 . 12 = 98,96"),
)
PLAN_TIMELINE_STALE = (
    (r"1200 . 12 = 100", "el global del cierre en 100", "global 1200 / 12 = 100"),
    (r"Fase 12[^|]{0,80}8 de 8", "la Fase 12 en 8 de 8", "Cierre de la Fase 12 (8 de 8)"),
)

BACKLOG_DONE_REQUIRED = (
    ("el plan de la fase", PLAN_PATH),
    ("T1: redaccion neutra de STATUS_VERSION_LINES", r"STATUS_VERSION_LINES"),
    ("T2: motivo sin identidad", r"sin identidad"),
    ("T3: _strict_state acepta un subconjunto", r"_strict_state.{0,300}subconjunto|subconjunto.{0,300}_strict_state"),
    ("T4: la linea del .gitignore", r"Gitignore de \.synclayer"),
    ("T5: la skill sin lecturas crudas, con preflight", r"preflight"),
    ("T6 y T7: la guia de verificacion en real", GUIDE_FILE),
    ("D48", r"D48"),
    ("D49", r"D49"),
    ("D50", r"D50"),
    ("la opcion C descartada (D51)", OPT_C_DISCARDED),
)
BACKLOG_PENDING_REQUIRED = (
    ("el plan de la fase", PLAN_PATH),
    ("la suite completa (C3) sigue pendiente", r"suite completa.{0,300}(7 de 8|C3)|C3.{0,300}suite completa"),
    ("la opcion C descartada con su motivo (D51)", OPT_C_DISCARDED),
    ("D51", r"D51"),
    ("las tres reglas de dest", r"reglas de `?dest`?.{0,60}(tres|3)|(tres|3) reglas de `?dest`?"),
    ("_read_owned y un traspaso ilegible por ACL", r"_read_owned"),
    ("un volumen real sin identidad", r"volumen real|sin identidad"),
    ("D54: las marcas despues del registro", r"D54|registro.{0,300}marcas|marcas.{0,300}registro"),
    ("la guia de verificacion en real", GUIDE_FILE),
    ("V6 del propietario", r"V6"),
    ("V7 del propietario", r"V7"),
    ("G1", r"G1"),
    ("rama POSIX", r"POSIX"),
    ("PowerShell 7", r"PowerShell 7"),
    ("sin verificar", r"sin verificar|no verificad"),
)

GUIDE_REQUIRED = (
    ("clear show", r"clear show"),
    ("el prefijo de cada linea", r"prefijo"),
    ("la linea `Gitignore de .synclayer:`", r"Gitignore de \.synclayer"),
    ("con un traspaso existente la forma sin argumento se detiene", r"ya hay un traspaso"),
    ("sin lanzador la forma sin argumento no escribe nada", r"no escribe nada"),
)
GUIDE_STALE12 = (
    (r"(?i:sin lanzador).{0,200}escribe igual", "sin lanzador la forma sin argumento escribe igual",
     "Sin lanzador la skill escribe igual y avisa."),
) + p11.GUIDE_STALE


# --- muestras sinteticas ------------------------------------------------------------------------------------------------
FIX_CMD = """- `clear` sin `--confirm` y `clear show` imprimen, justo tras `Alcance:`, la linea `Gitignore de .synclayer: <estado>`. El estado
  sale de una lista cerrada: `exacto`, `ausente`, `distinto` y `no verificable`. La linea queda fuera de la huella y fuera del
  recuento. `exacto` significa solo que el `.gitignore` es el esperado: NO significa que `sl-handoff.md` no este versionado.
- La forma sin argumento de `/sl-clear` empieza por un preflight: antes de escribir nada corre la vista previa `clear`. Si imprime
  `Huella del borrado:` ya hay un traspaso: no lo lee ni lo sobrescribe, avisa de que puede no ser suyo y se detiene. Nunca lee el
  `.gitignore` con las herramientas de archivo. Sin lanzador la forma sin argumento tampoco escribe nada.
"""
FIX_PROJECT = """`sl_cli` aplica la misma regla: `_strict_state` acepta un subconjunto de los cinco roles de copia. Los archivos de copia que
el estado no nombra se conservan y bloquean el borrado.
"""
FIX_LIMITS = """- Un `st_ino` igual a 0 da exit 1 con el motivo propio "sin identidad" (`MSG_NO_IDENTITY_INHERIT` en `level --inherit`). Sin verificar
  en un volumen real, solo por inyeccion en las pruebas. Una configuracion sin identidad aborta el plan.
- `level --inherit` acepta un estado de proyecto con un subconjunto no vacio de los roles de copia. Las reglas de `dest` siguen
  siendo tres: `Read-State` usa `Get-AliasTableProblem`; `_strict_state` usa `validate_config`; `_project_state_ok` de `status`
  exige solo el alias vigente. No hay equivalencia general entre las tres.
- Borrar por handle en lugar de por ruta (opcion C) esta DESCARTADA (D51): cerraria la ventana del todo, pero rompe la garantia de
  una sola llamada a `os.unlink`. La ventana que queda se documenta sin llamarla cerrada.
- Preflight de `/sl-clear` sin argumento: sin lanzador, la forma sin argumento ya no escribe nada. Sin verificar: el modelo real
  siguiendo el orden del preflight, las reglas `ask` y G1. La rama POSIX y PowerShell 7 siguen sin verificar.
- La guia [`docs/verificacion-en-real.md`](docs/verificacion-en-real.md) la ejecuta el propietario (V6 y V7), fuera del conteo; sus
  marcas "sin verificar" se cambian despues, con el registro anotado (D54).
"""
FIX_STRUCTURE = """- `tests/test_phase12_docs.py`: la documentacion del cierre de la Fase 12.
- `tests/test_phase12_verif.py`: la guia de verificacion en real.
- `docs/verificacion-en-real.md`: la guia del propietario.
"""
FIX_TESTS = "La Fase 12 suma `tests/test_phase12_verif.py` y, en el cierre de la Fase 12, `tests/test_phase12_docs.py`."

FIX_CLAUDE = """  - Fase 12, T1 (redaccion neutra, D52; plan `docs/plans/2026-12-08-fase12-backlog-y-verificacion.md`, rama `feat/backlog-y-verificacion`;
    1 de 8): `STATUS_VERSION_LINES` de `sl_cli` y el recordatorio de `install.ps1` dicen que no escribe .gitignore ni toca .git, atado por la prueba U1.
  - Fase 12, T2: motivo propio sin identidad (`MSG_NO_IDENTITY`, `st_ino` 0). Sin verificar en un volumen real.
  - Fase 12, T3 (D48): `_strict_state` acepta un subconjunto de los cinco roles de copia.
  - Fase 12, T4 (D50): `Gitignore de .synclayer: <estado>` (`GITIGNORE_LINE`).
  - Fase 12, T5 (D49): preflight de `/sl-clear`. Sin verificar: el modelo real y la rama POSIX.
  - Fase 12, T6: la guia `docs/verificacion-en-real.md` y `tests/test_phase12_verif.py`. Las reglas `ask` y G1 siguen sin verificar.
  - Fase 12, T7: V7, V6 y Despues. PowerShell 7 sin verificar.
  - Cierre de la Fase 12 (en curso: 7 de 8 unidades, T1 a T7; plan `docs/plans/2026-12-08-fase12-backlog-y-verificacion.md`, rama
    `feat/backlog-y-verificacion`). Fase 12 en curso: 7 de 8, falta la suite completa. C1, `tests/test_phase12_docs.py` (U30); C2, la
    documentacion; el manifiesto sigue al dia. C3, la suite completa (""" + nm.QA + """): NO se corrio, por decision del propietario
    (2026-12-09): un intento no termino en 2 h con otro proyecto compitiendo por CPU. La fase se verifico solo por modulos. El cierre
    no cuenta como unidad hasta que exista una suite completa verde. C4 (""" + nm.SECURITY + """): sin Critical ni High, un Medium y los
    Low corregidos. C5 (""" + nm.REVIEWER + """): un Important documental y los Minor corregidos. C6, la memoria. La opcion C (borrar por
    handle) queda DESCARTADA (D51). Despues (D54), con el registro anotado, se cambian las marcas. Guia:
    `docs/verificacion-en-real.md` (V6 y V7 del propietario). Sin verificar: Claude Code real (G1), las reglas `permissions.ask`, la
    rama POSIX y PowerShell 7.
"""
FIX_CLOSE12 = ("La Fase 12 (rama `feat/backlog-y-verificacion`, plan `docs/plans/2026-12-08-fase12-backlog-y-verificacion.md`, "
               "7 de 8 unidades: T1 a T7; en curso, falta la suite completa) usa la tabla de la seccion 4.6 de su plan.")
FIX_HISTORY = """### Anadido (Fase 12, cierre)

- Cierre de la Fase 12 (T1 a T7; avance: 7 de 8). Fase 12 en curso: 7 de 8, falta la suite completa: C3 no se corrio por decision del
  propietario. `tests/test_phase12_docs.py` (U30). El estado de proyecto es un subconjunto de los roles de copia; motivo propio sin
  identidad; `Gitignore de .synclayer: <estado>`; preflight de `/sl-clear`; la guia `docs/verificacion-en-real.md`; el commit c49fccf
  ignora `.claude/`. La opcion C (borrar por handle) queda descartada (D51). Sin verificar: Claude Code real.
"""
FIX_PLAN_FRONTS = """## La Fase 12 por frentes

- **C. Cierre**
  - """ + WHITE + """ Frente C: 0 """ + DIV + """ 1. Falta: el cierre (C3, la suite completa, no se corrio; D51: la opcion C queda descartada). Fase 12: 7 de 8.
"""
FIX_PLAN_TIMELINE = """## L""" + chr(0xED) + """nea de tiempo

| 2026-12-09 | Cierre de la Fase 12 (C3 no se corrio; 7 de 8): global (1100 + 100 x 7 / 8) / 12 = 1187,5 / 12 = 98,96, 99 % | """ + WHITE + """ |
"""
FIX_BACKLOG = """## Pendientes de la Fase 11 (2026-12-08)

- **T7 (c).** Opcion C: borrar por handle. Descartada en la Fase 12 (D51): rompe la garantia de una sola llamada a `os.unlink`.
- **T7 (d).** La rama POSIX. Sin verificar.

## Hecha en la Fase 12 (2026-12-09)

Plan `docs/plans/2026-12-08-fase12-backlog-y-verificacion.md`: T1 (`STATUS_VERSION_LINES`), T2 (sin identidad), T3 (`_strict_state`
acepta un subconjunto, D48), T4 (`Gitignore de .synclayer: <estado>`, D50), T5 (preflight, D49), T6 y T7 (la guia
`docs/verificacion-en-real.md`). La opcion C (borrar por handle) queda descartada (D51).

## Pendientes de la Fase 12 (2026-12-09)

Plan `docs/plans/2026-12-08-fase12-backlog-y-verificacion.md`.

- La suite completa (C3) sigue pendiente: la fase queda en 7 de 8 hasta que exista una suite completa verde.
- La opcion C (borrar por handle) esta descartada (D51); no se hace.
- Las reglas de `dest` siguen siendo tres. `_read_owned` y un traspaso ilegible por ACL. Un volumen real sin identidad.
- Guia `docs/verificacion-en-real.md`: V6 y V7 del propietario; con el registro anotado se cambian las marcas (D54). G1 sin verificar,
  la rama POSIX y PowerShell 7 sin verificar.

## Orden sugerido
"""
FIX_GUIDE = """- `/sl-clear` y `/sl-clear resume`: traspaso de sesion. Sin argumento corre antes la vista previa del lanzador: si ya hay un traspaso
  no lo sobrescribe, y sin lanzador no escribe nada. La linea `Gitignore de .synclayer: <estado>` decide lo del `.gitignore`. En
  `resume` el lanzador entrega el contenido con `clear show`: cada linea lleva un prefijo fijo.
- `/sl-handoff`: otro comando.
"""

TARGETS = (
    Target("readme_cmd", "README Comandos y Nivel por proyecto", readme_frags(T_COMMANDS, T_PROJECT), README_CMD_REQUIRED,
           hygiene_readme, stale=README_STALE12, fixture=md_of((T_COMMANDS, FIX_CMD), (T_PROJECT, FIX_PROJECT))),
    Target("readme_limits", "README Limites", readme_frags(T_LIMITS, T_INSTALLER_LIMITS), README_LIMITS_REQUIRED, hygiene_notes,
           stale=README_STALE12, unverified=README_LIMITS_UNVERIFIED12,
           fixture=md_of((T_LIMITS, FIX_LIMITS), (T_INSTALLER_LIMITS, "- Otro limite.\n"))),
    Target("readme_structure", "README Estructura", readme_frags(T_STRUCTURE), README_STRUCTURE_REQUIRED, hygiene_notes,
           fixture=md_of((T_STRUCTURE, FIX_STRUCTURE))),
    Target("readme_tests", "README Pruebas", readme_frags(T_TESTS), README_TESTS_REQUIRED, hygiene_notes,
           fixture=md_of((T_TESTS, FIX_TESTS))),
    Target("claude_t1", "CLAUDE.md Fase 12 T1", claude_t1_frags, CLAUDE_T1_REQUIRED, hygiene_notes, fixture=FIX_CLAUDE),
    Target("claude_phase", "CLAUDE.md Fase 12", claude_phase_frags, CLAUDE_PHASE_REQUIRED, hygiene_claude_phase,
           fixture=FIX_CLAUDE),
    Target("claude_close", "CLAUDE.md Cierre de la Fase 12", claude_close_frags, CLAUDE_CLOSE_REQUIRED, hygiene_notes,
           stale=CLAUDE_CLOSE_STALE, fixture=FIX_CLAUDE),
    Target("history", "HISTORY.md Fase 12 cierre", history_frags, HISTORY_REQUIRED, hygiene_history, stale=HISTORY_STALE,
           fixture="# Historial" + NL + NL + "## [Sin publicar]" + NL + NL + FIX_HISTORY + NL + "## 2026-11-19" + NL),
    Target("plan_fronts", "PLAN.md La Fase 12 por frentes", heading_frags(r"^## La Fase 12 por frentes[^\n]*$"), PLAN_FRONTS_REQUIRED,
           hygiene_none, stale=PLAN_FRONTS_STALE, fixture=FIX_PLAN_FRONTS),
    Target("plan_timeline", "PLAN.md Linea de tiempo", heading_frags(r"^## L.nea de tiempo[^\n]*$"), PLAN_TIMELINE_REQUIRED,
           hygiene_none, stale=PLAN_TIMELINE_STALE, fixture=FIX_PLAN_TIMELINE),
    Target("backlog_done", "backlog Hecha en la Fase 12", heading_frags(r"^## Hecha en la Fase 12[^\n]*$"), BACKLOG_DONE_REQUIRED,
           hygiene_none, fixture=FIX_BACKLOG),
    Target("backlog_pending", "backlog Pendientes de la Fase 12", heading_frags(r"^## Pendientes de la Fase 12[^\n]*$"),
           BACKLOG_PENDING_REQUIRED, hygiene_none, fixture=FIX_BACKLOG),
    Target("guide", "guia clear", guide_frags, GUIDE_REQUIRED, hygiene_guide, stale=GUIDE_STALE12, fixture=FIX_GUIDE),
)
PATHS = {"readme_cmd": README, "readme_limits": README, "readme_structure": README, "readme_tests": README,
         "claude_t1": CLAUDE_MD, "claude_phase": CLAUDE_MD, "claude_close": CLAUDE_MD, "history": HISTORY,
         "plan_fronts": PLAN_MD, "plan_timeline": PLAN_MD, "backlog_done": BACKLOG, "backlog_pending": BACKLOG, "guide": GUIDE}


# --- comprobaciones globales de cada documento (sobre el archivo entero) ------------------------------------------------
def option_c_problems(label, text):
    """Cada mencion de la opcion C debe decir, cerca, que esta descartada (D51): ya no esta 'en el backlog'."""
    f = flat(text)
    out = []
    for m in re.finditer(OPT_C, f, re.I):
        window = f[max(0, m.start() - 250):m.end() + 250]
        if not re.search(r"descartad", window, re.I):
            out.append("%s: la opcion C se menciona sin decir que esta descartada (D51): ...%s..." % (label, f[m.start():m.start() + 60]))
    return out


def readme_global_problems(md):
    """Fuera de la linea de tiempo: la opcion C descartada y ninguna frase vieja de la forma sin argumento o del estado."""
    body = outside_zones(md)
    f = flat(body)
    out = option_c_problems("README", body)
    out += claims_problems("README", md) + state_phrase_problems("README", md)
    out += ["README: conserva texto viejo: " + label for rx, label, _s in README_STALE12 if re.search(rx, f)]
    return out


def claude_global_problems(md):
    problems = []
    sec = section(md, T_CLOSE)
    if sec is None or "Fase 12" not in sec or "feat/backlog-y-verificacion" not in sec:
        problems.append("CLAUDE.md: 'Cierre de un cambio' no nombra la Fase 12 y su rama")
    elif not re.search(r"7 de 8 unidades", sec):
        problems.append("CLAUDE.md: 'Cierre de un cambio' no dice 7 de 8 unidades para la Fase 12")
    elif re.search(r"(?<![0-9])(?:[0-6]|8) de 8 unidades", sec[sec.index("La Fase 12 ("):]):
        problems.append("CLAUDE.md: 'Cierre de un cambio' dice un avance de la Fase 12 distinto de 7 de 8")
    problems += claims_problems("CLAUDE.md", md)
    problems += state_phrase_problems("CLAUDE.md", md)
    problems += strict_state_note_problems(md)
    problems += option_c_problems("CLAUDE.md", md)
    for m in re.finditer(r"exactamente los cinco", md):
        rest = md[m.end():]
        stop = re.search(r"\n  - |\n- |\n## ", rest)
        if not re.search(r"Fase 12|Antes|exig.a", md[max(0, m.start() - 120):m.end() + (stop.start() if stop else len(rest))]):
            problems.append("CLAUDE.md: 'exactamente los cinco' (estado de proyecto) sigue sin la salvedad de la Fase 12")
    problems += ["CLAUDE.md: " + p for p in project_doc_problems(md)]
    return problems


STATUS_LINES_MISATTRIBUTED = r"STATUS_VERSION_LINES`?(?:(?!recordatorio|-Project)[^\n]){0,60}install\.ps1"
STATUS_SAMPLE = "- T1: redaccion neutra de `STATUS_VERSION_LINES` en `tools/sl_cli.py` e `install.ps1`."


def status_lines_problems(label, text):
    """STATUS_VERSION_LINES es de tools/sl_cli.py; install.ps1 tiene su propio recordatorio del modo -Project (atado por U1)."""
    if re.search(STATUS_LINES_MISATTRIBUTED, text):
        return ["%s: atribuye STATUS_VERSION_LINES a install.ps1 (install.ps1 tiene el recordatorio del modo -Project)" % label]
    return []


def claims_problems(label, text):
    """Ningun documento da la Fase 12 por cerrada, en 8 de 8 o con una suite verde; las frases de la sesion previa al cierre tampoco."""
    f = flat(text)
    return ["%s: conserva una afirmacion que la decision del propietario deja falsa: %s" % (label, name)
            for rx, name, _s in PHASE12_CLAIMS if re.search(rx, f)]


def state_phrase_problems(label, text):
    """README, PLAN.md y CLAUDE.md dicen 'Fase 12 en curso: 7 de 8, falta la suite completa'."""
    if not re.search(PHASE12_STATE, flat(text)):
        return ["%s: falta '%s'" % (label, PHASE12_STATE)]
    return []


def strict_state_note_problems(md):
    """Cada vineta de CLAUDE.md que diga 'exactamente los cinco roles de copia' (Fase 9, T3) lleva 'SUSTITUIDO en la Fase 12, T3'."""
    out = []
    for m in re.finditer(r"exactamente\s+los\s+cinco\s+roles\s+de\s+copia", md, re.I):
        start = md.rfind("\n  - ", 0, m.start()) + 1
        stop = re.search(r"\n  - |\n- |\n## ", md[m.end():])
        bullet = md[start:m.end() + (stop.start() if stop else len(md))]
        if bullet.lstrip().startswith("- Fase 12") or re.search(r"exig.a $", md[max(0, m.start() - 12):m.start()]):
            continue
        if "SUSTITUIDO en la Fase 12, T3" not in bullet:
            out.append("CLAUDE.md: 'exactamente los cinco roles de copia' sin 'SUSTITUIDO en la Fase 12, T3' (subconjunto no vacio)")
    return out


def backlog_global_problems(md):
    problems = status_lines_problems("backlog", md)
    problems += claims_problems("backlog", md)
    sec = heading_frags(r"^## Pendientes de la Fase 11[^\n]*$")(md)
    if sec:
        problems += option_c_problems("backlog (Pendientes de la Fase 11)", sec[0])
    else:
        problems.append("backlog: falta 'Pendientes de la Fase 11'")
    problems += ["backlog: " + p for p in project_doc_problems(md)]
    return problems


def guide_global_problems(md):
    f = flat(md)
    return ["guia: conserva texto viejo: " + label for rx, label, _s in GUIDE_STALE12 if re.search(rx, f)]


def progress_problems():
    """La fase 12 esta cerrada: 8 de 8 en tests/test_phase9_docs.py (PHASE12_DONE sube a 8 en este paso)."""
    k, n = p9.PHASE12_DONE, p9.PHASE12_UNITS
    if (k, n) != (7, 8):
        return ["avance: PHASE12_DONE de tests/test_phase9_docs.py dice %d de %d; el cierre no cuenta hasta que exista una suite "
                "completa verde (7 de 8)" % (k, n)]
    return []


# --- pruebas ------------------------------------------------------------------------------------------------------------
class RealDocuments(unittest.TestCase):
    """El texto real: en rojo hasta que C2 escriba la documentacion."""

    def test_every_target_is_documented(self):
        for t in TARGETS:
            with self.subTest(target=t.key):
                self.assertEqual(t.problems(read_text(PATHS[t.key])), [])

    def test_the_readme_has_lost_the_phrases_this_phase_made_false(self):
        self.assertEqual(readme_global_problems(read_text(README)), [])

    def test_claude_md_closes_the_phase_and_marks_the_old_statements(self):
        self.assertEqual(claude_global_problems(read_text(CLAUDE_MD)), [])

    def test_the_backlog_marks_option_c_as_discarded(self):
        self.assertEqual(backlog_global_problems(read_text(BACKLOG)), [])

    def test_the_guide_no_longer_describes_the_old_behaviour(self):
        self.assertEqual(guide_global_problems(read_text(GUIDE)), [])

    def test_the_progress_reference_is_seven_of_eight(self):
        """PHASE12_DONE de tests/test_phase9_docs.py es 7: el README y PLAN.md deben decir 7 de 8 (lo exige test_phase9_docs)."""
        self.assertEqual(progress_problems(), [])

    def test_plan_and_history_do_not_claim_a_closed_phase_or_a_green_suite(self):
        plan, hist = read_text(PLAN_MD), read_text(HISTORY)
        self.assertEqual(claims_problems("PLAN.md", plan) + state_phrase_problems("PLAN.md", plan), [])
        self.assertEqual(claims_problems("HISTORY.md", hist), [])

    def test_claude_md_marks_the_strict_state_rule_as_replaced(self):
        self.assertEqual(strict_state_note_problems(read_text(CLAUDE_MD)), [])

    def test_the_backlog_does_not_attribute_status_version_lines_to_the_installer(self):
        self.assertEqual(status_lines_problems("backlog", read_text(BACKLOG)), [])


class Fixtures(unittest.TestCase):
    """Los verificadores sobre muestras sinteticas: pasan hoy y prueban que cada pieza muere cuando falta."""

    def test_every_fixture_satisfies_its_target(self):
        for t in TARGETS:
            with self.subTest(target=t.key):
                self.assertEqual(t.problems(t.fixture), [])

    def test_every_piece_dies_when_its_text_is_removed(self):
        for t in TARGETS:
            for label, rx in t.table:
                with self.subTest(target=t.key, piece=label):
                    mutated = t.mutate(t.fixture, rx)
                    self.assertNotEqual(mutated, t.fixture)
                    self.assertIn(t.piece_message(label), t.problems(mutated))

    def test_every_unverified_item_dies_when_removed_or_said_as_proven(self):
        for t in TARGETS:
            for label, rx in t.unverified:
                with self.subTest(target=t.key, item=label):
                    mutated = t.mutate(t.fixture, rx)
                    self.assertIn("%s: falta (sin verificar): %s" % (t.label, label), t.problems(mutated))
                    item = bullet_of(NL.join(t.frags(t.fixture)), rx)
                    self.assertIsNotNone(item)
                    proven = t.fixture.replace(item, UNVERIFIED.sub("comprobado", item), 1)
                    self.assertNotEqual(proven, t.fixture)
                    self.assertIn("%s: no dice 'sin verificar': %s" % (t.label, label), t.problems(proven))

    def test_the_old_wording_is_caught(self):
        for t in TARGETS:
            for rx, label, sample in t.stale:
                with self.subTest(target=t.key, stale=label):
                    frag = t.frags(t.fixture)[0]
                    mutated = t.fixture.replace(frag, frag + NL + NL + sample + NL, 1)
                    self.assertNotEqual(mutated, t.fixture)
                    self.assertTrue(any("conserva texto viejo" in p for p in t.problems(mutated)), sample)

    def test_hygiene_is_checked(self):
        for t in TARGETS:
            if t.hygiene is hygiene_none or t.key == "readme_structure":
                continue
            frag = t.frags(t.fixture)[0]
            for extra in ("Claude Code real reinicia el historial con /clear: verificado.",
                          "C:" + chr(92) + "Users" + chr(92) + "x"):
                with self.subTest(target=t.key, extra=extra[:30]):
                    mutated = t.fixture.replace(frag, frag + NL + NL + extra + NL, 1)
                    self.assertNotEqual(t.problems(mutated), [])

    def test_the_history_entry_has_no_percent_sign(self):
        t = next(x for x in TARGETS if x.key == "history")
        mutated = t.fixture.replace("avance: 7 de 8", "avance: 88 %", 1)
        self.assertNotEqual(mutated, t.fixture)
        self.assertTrue(any("porcentaje" in p for p in t.problems(mutated)))

    def test_the_history_entry_must_be_in_the_unreleased_section(self):
        t = next(x for x in TARGETS if x.key == "history")
        self.assertNotEqual(t.problems(t.fixture.replace("## [Sin publicar]", "## [Otra]", 1)), [])

    def test_the_claude_bullets_are_found_by_their_prefix(self):
        self.assertEqual(len(claude_t1_frags(FIX_CLAUDE)), 1)
        self.assertEqual(len(claude_close_frags(FIX_CLAUDE)), 1)
        self.assertEqual(len(claude_phase_frags(FIX_CLAUDE)), 8)
        self.assertEqual(claude_phase_frags(FIX_CLAUDE.replace("Fase 12, T1", "Fase 13, T1")).__len__(), 7)

    def test_option_c_check(self):
        self.assertEqual(option_c_problems("x", "La opcion C (borrar por handle) queda DESCARTADA (D51)."), [])
        self.assertNotEqual(option_c_problems("x", "La opcion C (borrar por handle) queda en el backlog."), [])
        self.assertNotEqual(option_c_problems("x", "Se puede hacer la opci" + chr(0xF3) + "n C: esta pendiente."), [])
        # La palabra "Conservar" no es la opcion C.
        self.assertEqual(option_c_problems("x", "la opci" + chr(0xF3) + "n Conservar va primera"), [])

    def test_the_readme_global_check(self):
        good = md_of((T_COMMANDS, FIX_CMD), (T_LIMITS, FIX_LIMITS)) + NL + "- " + PHASE12_STATE + "." + NL
        self.assertEqual(readme_global_problems(good), [])
        self.assertNotEqual(readme_global_problems(good.replace(PHASE12_STATE, "Fase 12")), [])
        for rx, name, sample in PHASE12_CLAIMS:
            with self.subTest(claim=name):
                self.assertNotEqual(readme_global_problems(good + NL + "- " + sample + NL), [])
        for rx, label, sample in README_STALE12:
            with self.subTest(stale=label):
                self.assertNotEqual(readme_global_problems(good + NL + "- " + sample + NL), [])
        # La linea de tiempo conserva su historia: la frase vieja alli no cuenta.
        timeline = "## L" + chr(0xED) + "nea de tiempo y avance" + NL + NL + "- " + README_STALE12[2][2] + NL
        self.assertEqual(readme_global_problems(good + NL + timeline), [])

    def test_the_old_state_rule_is_allowed_only_with_the_historical_marker(self):
        good = md_of((T_PROJECT, "Antes (Fase 11) exig" + chr(0xED) + "a exactamente los cinco roles.")) + NL + "- " + PHASE12_STATE + "." + NL
        self.assertEqual(readme_global_problems(good), [])

    def test_the_claude_global_check(self):
        sec = NL + "## " + T_CLOSE + NL + NL + FIX_CLOSE12 + NL
        good = FIX_CLAUDE + sec
        self.assertEqual(claude_global_problems(good), [])
        self.assertNotEqual(claude_global_problems(good.replace("Fase 12", "Fase X")), [])
        self.assertNotEqual(claude_global_problems(good.replace("7 de 8 unidades", "8 de 8 unidades")), [])
        self.assertNotEqual(claude_global_problems(good.replace("7 de 8 unidades", "6 de 8 unidades")), [])
        self.assertNotEqual(claude_global_problems(good.replace(PHASE12_STATE, "Fase 12 en curso")), [])
        self.assertNotEqual(claude_global_problems(good + NL + "  - Fase 12 cerrada en la rama." + NL), [])
        self.assertNotEqual(claude_global_problems(good + NL + "El recuento de la suite completa esta en Comandos: 3700 pruebas, suite verde de la Fase 12." + NL), [])
        self.assertNotEqual(claude_global_problems(good + NL + "  - Fase 11, T7: La opcion C queda en el backlog." + NL), [])
        old = "  - Fase 11, T3: exigia exactamente los cinco roles." + NL
        self.assertEqual(claude_global_problems(old + good), [])
        self.assertNotEqual(claude_global_problems("  - Fase 9, T1: el estado exige exactamente los cinco roles." + NL + good), [])
        self.assertNotEqual(claude_global_problems(good + NL + "El ahorro es de un 30 % de tokens." + NL), [])

    def test_the_backlog_global_check(self):
        self.assertEqual(backlog_global_problems(FIX_BACKLOG), [])
        open_item = FIX_BACKLOG.replace("Descartada en la Fase 12 (D51): rompe", "No hecha: rompe")
        self.assertNotEqual(open_item, FIX_BACKLOG)
        self.assertNotEqual(backlog_global_problems(open_item), [])
        self.assertNotEqual(backlog_global_problems(FIX_BACKLOG + NL + STATUS_SAMPLE + NL), [])
        self.assertNotEqual(backlog_global_problems(FIX_BACKLOG + NL + "- Fase 12 cerrada con la suite verde." + NL), [])

    def test_status_lines_check(self):
        self.assertEqual(status_lines_problems("x", STATUS_SAMPLE.replace("e `install.ps1`", "y su recordatorio de `install.ps1`")), [])
        self.assertEqual(status_lines_problems("x", "- T1: `STATUS_VERSION_LINES`; el recordatorio de `install.ps1` es otro."), [])
        self.assertNotEqual(status_lines_problems("x", STATUS_SAMPLE), [])

    def test_the_claims_check_accepts_the_neutral_wording_and_flags_the_rest(self):
        ok = ("Fase 12 en curso: 7 de 8, falta la suite completa. T7 de la Fase 12 cerrada, 7 de 8 unidades. "
              "El cierre no cuenta como unidad hasta que exista una suite completa verde de la Fase 12.")
        self.assertEqual(claims_problems("x", ok), [])
        for rx, name, sample in PHASE12_CLAIMS:
            with self.subTest(claim=name):
                self.assertNotEqual(claims_problems("x", ok + " " + sample), [])

    def test_strict_state_note_check(self):
        bullet = "  - T3, el borrado: EXACTAMENTE los cinco roles de copia = roles sin guarda." + NL
        self.assertNotEqual(strict_state_note_problems(bullet + "  - otra" + NL), [])
        self.assertEqual(strict_state_note_problems(bullet.replace("copia =", "copia (SUSTITUIDO en la Fase 12, T3: subconjunto no vacio) =")), [])
        self.assertEqual(strict_state_note_problems("  - Fase 11, T3: exigia exactamente los cinco roles de copia." + NL), [])
        self.assertEqual(strict_state_note_problems("  - Fase 12, T3: ya no exactamente los cinco roles de copia." + NL), [])

    def test_the_guide_global_check(self):
        self.assertEqual(guide_global_problems(FIX_GUIDE), [])
        for rx, label, sample in GUIDE_STALE12:
            with self.subTest(stale=label):
                self.assertNotEqual(guide_global_problems(FIX_GUIDE + NL + sample), [])

    def test_the_progress_check_reads_the_reference(self):
        self.assertEqual(len(progress_problems()), 0 if (p9.PHASE12_DONE, p9.PHASE12_UNITS) == (7, 8) else 1)

    def test_the_guide_hygiene_rejects_a_role_name_and_the_default_plans_folder(self):
        t = next(x for x in TARGETS if x.key == "guide")
        frag = t.frags(t.fixture)[0]
        for extra in (" " + nm.DEVELOPER, " docs/plans/x"):
            with self.subTest(extra=extra):
                self.assertNotEqual(t.problems(t.fixture.replace(frag, frag + extra, 1)), [])


class Neighbours(unittest.TestCase):
    """Las pruebas de documentacion de fases anteriores que C1 reviso al cerrar la Fase 12."""

    def test_the_phase11_progress_stays_closed(self):
        self.assertEqual((p9.PHASE11_DONE, p9.PHASE11_UNITS), (8, 8))
        self.assertEqual(p11.progress_problems(), [])

    def test_the_phase12_progress_is_seven_of_eight(self):
        """Frente C 0 de 1: el cierre no cuenta; fase 12 = 7 / 8 = 87,5 % (9 cuadros); global con la 13A (3 de 18): (1100 + 100 x 7 / 8 + 100 x 3 / 18) / 13 = 92,63 -> 93."""
        self.assertEqual((p9.PHASE12_DONE, p9.PHASE12_UNITS, sum(p9.FRONTS12)), (7, 8, 8))
        self.assertEqual(p9.fronts12(), (5, 2, 0))
        self.assertEqual((p9.PHASE13A_DONE, p9.PHASE13A_UNITS, p9.GLOBAL_PHASES), (3, 18, 13))
        self.assertEqual(p9.expected_global()[1], 93)
        self.assertEqual(p9.dec_text(p9.phase12_pct()[0]), "87,5")

    def test_the_phase11_option_c_piece_accepts_the_discarded_wording(self):
        """La pieza de test_phase11_docs sobre la opcion C no obliga a decir 'en el backlog': vale la redaccion de la Fase 12."""
        rx = dict(p11.README_LIMITS_REQUIRED)["T7: opcion C, borrar por handle (backlog)"]
        self.assertTrue(re.search(rx, "Borrar por handle (opci" + chr(0xF3) + "n C) esta descartada (D51)."))


if __name__ == "__main__":
    unittest.main()
