"""Pruebas de la documentacion del cierre de la Fase 11 (C1; comprobaciones estaticas, solo biblioteca estandar).

Fijan lo que escribira la documentacion del cierre (C2) de la depuracion del backlog (plan
docs/plans/2026-12-08-fase11-depuracion-backlog.md, seccion del Cierre, D37 a D45 y las notas de T1 a T7): README ("Comandos",
"Nivel por proyecto", "Limites de los comandos", "Limites del instalador", "Instalacion", "Estructura" y "Pruebas"), la guia
docs/agentes.md, CLAUDE.md, HISTORY.md y el backlog. Mientras la documentacion no exista, las pruebas del texto real fallan con un
mensaje que dice que falta. No escriben ningun texto: solo lo exigen.

Cada comprobacion es una funcion que recibe el texto del documento. Para que los verificadores no dependan de lo que escriba C2,
cada objetivo (`TARGETS`) trae un texto de muestra sintetico (`fixture`) que los satisface: las pruebas de mutacion EJECUTAN el
verificador sobre la muestra y sobre sus mutantes (sin cada pieza, con una pieza dicha como probada, con una frase vieja), y esas
pasan hoy. Las pruebas del texto real son las que quedan en rojo hasta C2.

Aqui no se escribe ningun nombre de agente. El archivo es ASCII: los acentos van como `.` dentro de las expresiones regulares o
como `chr(...)`.
"""

import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import names as nm  # noqa: E402,F401  (los nombres de agente salen de aqui; este archivo no escribe ninguno)
import test_phase8_docs as p8  # noqa: E402
import test_phase9_docs as p9  # noqa: E402
import test_phase10_docs as p10  # noqa: E402
from test_phase5_docs import read_text, section  # noqa: E402
from test_phase6_docs import claim_problems, outside_zones, proven_problems  # noqa: E402

README = os.path.join(ROOT, "README.md")
CLAUDE_MD = os.path.join(ROOT, "CLAUDE.md")
HISTORY = os.path.join(ROOT, "HISTORY.md")
GUIDE = os.path.join(ROOT, "docs", "agentes.md")
BACKLOG = os.path.join(ROOT, "docs", "plans", "2026-11-19-backlog-configuracion-y-reportes.md")

NL = chr(10)
I_ACUTE = chr(0xED)
O_ACUTE = chr(0xF3)
T_COMMANDS = "Comandos"
T_PROJECT = "Nivel por proyecto"
T_LIMITS = "L" + I_ACUTE + "mites de los comandos"
T_INSTALLER_LIMITS = "L" + I_ACUTE + "mites del instalador"
T_INSTALL = "Instalaci" + O_ACUTE + "n"
T_STRUCTURE = "Estructura"
T_TESTS = "Pruebas"
T_CLOSE = "Cierre de un cambio"
UNVERIFIED = p9.UNVERIFIED
flat = p9.flat
missing = p9.missing


def drop(text, rx):
    """El texto aplanado sin ninguna coincidencia de `rx` (se repite hasta que no quede ninguna; sin distinguir mayusculas)."""
    text = flat(text)
    for _ in range(12):
        new = re.sub(rx, "ZZ", text, flags=re.I | re.S)
        if new == text:
            break
        text = new
    return text


# --- extraccion de los bloques de cada documento ------------------------------------------------------------------------
def readme_frags(*titles):
    def frags(md):
        out = [section(md, t) for t in titles]
        return [s for s in out if s is not None]
    frags.expected = len(titles)
    return frags


def claude_frags(md):
    """Todas las vinetas `  - Fase 11 ...` de CLAUDE.md con sus lineas de continuacion."""
    return re.findall(r"^  - Fase 11[^\n]*(?:\n(?!  - |- |## )[^\n]*)*", md, re.M)


claude_frags.expected = 1


def history_frags(md):
    """Los cuerpos de las entradas `### Anadido (Fase 11 ...)` de la seccion [Sin publicar]."""
    m = re.search(r"^## \[Sin publicar\]\s*$(.*?)(?=^## |\Z)", md, re.S | re.M)
    if not m:
        return []
    unreleased = m.group(1)
    out = []
    for head in re.finditer(r"^### A.adido \(Fase 11[^)]*\)[^\n]*$", unreleased, re.M):
        rest = unreleased[head.end():]
        nxt = re.search(r"^### ", rest, re.M)
        out.append(head.group(0) + (rest[:nxt.start()] if nxt else rest))
    return out


history_frags.expected = 1


def heading_frags(pattern):
    def frags(md):
        m = re.search(pattern, md, re.M)
        if m is None:
            return []
        rest = md[m.end():]
        nxt = re.search(r"^## ", rest, re.M)
        return [rest[:nxt.start()] if nxt else rest]
    frags.expected = 1
    return frags


def guide_frags(md):
    """La vineta de `/sl-clear` de la guia, hasta la siguiente vineta o seccion."""
    m = re.search(r"^- `/sl-clear.*?(?=\n- |\n## |\Z)", md, re.S | re.M)
    return [m.group(0)] if m else []


guide_frags.expected = 1


# --- higiene ------------------------------------------------------------------------------------------------------------
def hygiene_readme(label, text):
    return p9.common_problems(label, text)


def hygiene_notes(label, text):
    """CLAUDE.md, HISTORY.md: sin G1 dicho como probado, sin la marca perdida, sin rutas personales."""
    problems = [label + ": " + p for p in proven_problems(text)]
    problems += [label + ": " + p for p in claim_problems(text) if "promesas" not in p]
    if p9.PERSONAL.search(text):
        problems.append(label + ": ruta o nombre personal")
    return problems


def hygiene_history(label, text):
    problems = hygiene_notes(label, text)
    if "%" in text:
        problems.append(label + ": lleva el signo de porcentaje (la aritmetica va en fracciones)")
    return problems


def hygiene_guide(label, text):
    """La guia es un archivo gestionado y transformado: sin roles, sin la carpeta de planes por defecto, sin promesas."""
    problems = [label + ": " + p for p in p8.new_text_problems(text)]
    problems += [label + ": " + p for p in claim_problems(text) + proven_problems(text)]
    if p9.PERSONAL.search(text):
        problems.append(label + ": ruta o nombre personal")
    return problems


def hygiene_none(label, text):
    return [label + ": ruta o nombre personal"] if p9.PERSONAL.search(text) else []


# --- tablas de piezas (etiqueta, regex sobre el texto aplanado) -----------------------------------------------------------
# README: "Comandos" y "Nivel por proyecto".
README_CMD_REQUIRED = (
    ("clear show", r"clear show"),
    ("prefijo de cada linea (barra vertical y espacio)", r"prefijo.{0,300}(barra vertical|\|)"),
    ("escapes visibles <U+XXXX>", r"<U\+XXXX>|visible_escapes"),
    ("la linea | sola cuenta como vacia con prefijo", r"l.nea `?\|`? sola|prefijo sin texto"),
    ("cierre `Fin del contenido: N lineas`", r"Fin del contenido"),
    ("la huella sale tras el contenido", r"clear show.{0,900}Huella del borrado"),
    ("tope de 24000 caracteres", r"24[ .,]?000"),
    ("el tope se mide en unidades UTF-16", r"UTF-16"),
    ("tope de escritura de 20 KB", r"20 KB"),
    ("una sola lectura", r"una sola lectura|misma lectura"),
    ("identidad: lstat frente al archivo abierto", r"lstat.{0,300}abiert|abiert.{0,300}lstat"),
    ("resume lee solo con clear show", r"resume.{0,700}s.lo.{0,60}clear show|s.lo.{0,60}clear show.{0,500}resume"),
    ("resume ya no lee por la herramienta de archivo",
     r"resume.{0,500}(ya no|sin).{0,150}herramientas? de archivo|(ya no|sin).{0,150}herramientas? de archivo.{0,500}resume"),
    ("tres lineas del lanzador", r"tres l.neas"),
    ("sin cierre o sin huella no se usa el contenido",
     r"(cierre|huella).{0,400}(no se usa|no usa|no se emplea)|(no se usa|no usa|no se emplea).{0,400}(cierre|huella)"),
    ("status: aviso de versionado y .gitignore (S2)", r"status.{0,800}\.gitignore"),
    ("status no consulta git", r"(no consulta|no llama a|no ejecuta|no usa) `?git`?"),
    ("status: estado valido sin copias (S3)", r"estado (del proyecto )?v.lido.{0,200}sin (ninguna )?copia"),
    ("estado de proyecto: subconjunto de los roles de copia",
     r"estado.{0,400}subconjunto.{0,400}(roles de copia|cinco roles)|subconjunto.{0,300}(roles de copia|cinco roles).{0,400}estado"),
    ("estado de proyecto: esquema 2 o 3", r"esquema 2 o 3"),
    ("estado de proyecto: el esquema 1 se rechaza", r"esquema 1.{0,200}(rechaz|ausente)|(rechaz|ausente).{0,200}esquema 1"),
    ("estado de proyecto: sin repetidos", r"sin repetid|no se repit"),
    ("estado de proyecto: dest es el rol o un alias valido", r"dest.{0,200}(rol|alias)"),
    ("estado invalido: ausente, nunca ACTUALIZAR ni HUERFANO",
     r"ausente.{0,200}(ACTUALIZAR|HUERFANO)|(ACTUALIZAR|HUERFANO).{0,200}ausente"),
)
# Frases de la redaccion anterior que ya son falsas (README, las secciones de comandos y de limites).
README_STALE = (
    (r"dos l.neas de `?/sl-clear", "las dos lineas de /sl-clear (ahora son tres)", "Las dos lineas de /sl-clear llaman al lanzador."),
    (r"dentro del tope de 64 KB", "el tope de 64 KB (el de escritura es 20 KB)", "dentro del tope de 64 KB"),
    (r"lectura que hace el modelo con su herramienta de archivo", "la lectura de resume por la herramienta de archivo",
     "la lectura que hace el modelo con su herramienta de archivo"),
    (r"lee el archivo s.lo\s+si", "resume lee el archivo por su cuenta", "la skill lee el archivo solo si la ruta coincide"),
)
# Ademas, en cualquier sitio del README fuera de la linea de tiempo.
README_FALSE_POINTER = (
    (r"El instalador puede escribir un puntero que el lanzador rechaza", "el puntero que el lanzador rechaza",
     "El instalador puede escribir un puntero que el lanzador rechaza."),
    (r"Hasta que `?install\.ps1`? se alinee", "install.ps1 sin alinear", "Hasta que `install.ps1` se alinee con esos rechazos."),
)

# README: "Limites de los comandos" y "Limites del instalador".
README_LIMITS_REQUIRED = (
    ("el instalador rechaza un origen que el lanzador rechaza",
     r"(origen|puntero|clon).{0,400}lanzador.{0,200}rechaz|rechaz.{0,200}(origen|puntero|clon).{0,200}lanzador"),
    ("Get-SourceProblem", r"Get-SourceProblem"),
    ("Get-SourceDiskProblem", r"Get-SourceDiskProblem"),
    ("exit 1 antes de escribir, tambien con -DryRun", r"exit 1.{0,300}-DryRun|-DryRun.{0,300}exit 1"),
    ("regresion para quien instalaba desde ahi (D37)", r"regresi.n"),
    ("clon bajo una junction", r"junction"),
    ("clon bajo OneDrive", r"OneDrive"),
    ("unidad que no es fija", r"(unidad|disco)s? (que )?no (es |son )?fij"),
    ("D38: Cn y las tablas de .NET", r"\bCn\b.{0,400}\.NET|\.NET.{0,400}\bCn\b"),
    ("T7: las carpetas se fijan con un handle", r"handle.{0,400}fij|fij.{0,400}handle"),
    ("T7: ctypes", r"ctypes"),
    ("T7: CreateFileW", r"CreateFileW"),
    ("T7: sin FILE_SHARE_DELETE", r"FILE_SHARE_DELETE"),
    ("T7: la identidad del archivo y de las carpetas", r"identidad"),
    ("T7: la cadena de ancestros se repite tras fijar",
     r"cadena.{0,400}(repit|vuelve a|otra vez)|(repit|vuelve a|otra vez).{0,400}cadena"),
    ("T7: lo medido en el experimento", r"experimento.{0,500}(handle|carpeta)|medid.{0,300}handle|handle.{0,300}medid"),
    ("T7: la ventana que queda, doble intercambio de un ancestro", r"doble intercambio"),
    ("T7: entre el ultimo lstat y os.unlink", r"(.ltimo|ultimo) `?lstat`?.{0,300}os\.unlink"),
    ("T7: a lo sumo un archivo, no se cierra del todo", r"a lo sumo un archivo|no se cierra del todo"),
    ("T7: opcion C, borrar por handle (backlog)", r"borrar por handle|opci.n C"),
    ("V6 del propietario", r"V6.{0,200}propietario|propietario.{0,200}V6"),
    ("V7 del propietario", r"V7.{0,300}propietario|propietario.{0,300}V7"),
    ("PowerShell 7 sin verificar", r"PowerShell 7"),
    ("rama POSIX", r"POSIX"),
    ("reglas ask", r"`ask`|permissions\.ask"),
    ("G1", r"G1"),
)
# Cada punto debe estar escrito como NO VERIFICADO dentro de su misma vineta. (etiqueta, regex de la vineta)
README_LIMITS_UNVERIFIED = (
    ("tope real de la salida de la herramienta de shell", r"tope.{0,200}(salida|shell)|(salida|shell).{0,200}tope"),
    ("recorte de los espacios finales de la salida", r"espacios finales"),
    ("el modelo trata como contenido solo las lineas con prefijo", r"s.lo las l.neas con (el )?prefijo|solo.{0,40}prefijo"),
    ("rama POSIX y sistemas de archivos sin identidad", r"POSIX.{0,400}identidad|identidad.{0,400}POSIX"),
    ("Cn de .NET frente a Python, solo sobre una muestra", r"muestra"),
    ("doble intercambio de un ancestro (sin ejecutar)", r"doble intercambio"),
)

README_INSTALL_REQUIRED = (
    ("un origen que el lanzador rechaza da exit 1",
     r"exit 1.{0,500}(origen|clon).{0,500}lanzador|(origen|clon).{0,500}lanzador.{0,500}exit 1"),
    ("un clon bajo junction u OneDrive ya no instala", r"junction.{0,300}OneDrive|OneDrive.{0,300}junction"),
)
README_STRUCTURE_REQUIRED = (("test_phase11_docs.py", r"test_phase11_docs\.py"),)
README_TESTS_REQUIRED = (("Fase 11", r"Fase 11"), ("test_phase11_docs.py", r"test_phase11_docs\.py"))

CLAUDE_REQUIRED = (
    ("plan de la fase", r"2026-12-08-fase11-depuracion-backlog"),
    ("rama de la fase", r"feat/depuracion-backlog"),
    ("T1 a T7", r"T1 a T7"),
    ("Get-SourceProblem", r"Get-SourceProblem"),
    ("Get-SourceDiskProblem", r"Get-SourceDiskProblem"),
    ("D37", r"D37"),
    ("la regresion de D37", r"regresi.n"),
    ("D38", r"D38"),
    ("estado de proyecto: subconjunto de los roles de copia",
     r"subconjunto.{0,300}(roles de copia|cinco roles)|(roles de copia|cinco roles).{0,300}subconjunto"),
    ("estado de proyecto: esquema 1 rechazado", r"esquema 1"),
    ("S2 y S3 de status", r"S2.{0,500}S3|S3.{0,500}S2"),
    ("GIT_ROOTS", r"GIT_ROOTS"),
    ("P8", r"P8"),
    ("clear show", r"clear show"),
    ("CLEAR_SHOW_PREFIX", r"CLEAR_SHOW_PREFIX"),
    ("CLEAR_SHOW_MAX_CHARS", r"CLEAR_SHOW_MAX_CHARS"),
    ("tope de 24000", r"24[ .,]?000"),
    ("unidades UTF-16", r"UTF-16"),
    ("cierre Fin del contenido", r"Fin del contenido"),
    ("tope de escritura de 20 KB", r"20 KB"),
    ("identidad: lstat frente al archivo abierto", r"lstat.{0,300}abiert|abiert.{0,300}lstat"),
    ("resume lee solo con clear show", r"resume.{0,500}s.lo.{0,60}clear show|s.lo.{0,60}clear show.{0,500}resume"),
    ("tres lineas del lanzador", r"tres l.neas"),
    ("la linea | sola", r"l.nea `?\|`? sola|prefijo sin texto"),
    ("experimento R23", r"R23"),
    ("_pin_folders", r"_pin_folders"),
    ("kernel32", r"kernel32"),
    ("CreateFileW", r"CreateFileW"),
    ("FILE_SHARE_DELETE", r"FILE_SHARE_DELETE"),
    ("la unica llamada a os.unlink", r"os\.unlink"),
    ("ctypes_problems", r"ctypes_problems"),
    ("la cadena _folder_chain se repite tras fijar",
     r"_folder_chain.{0,500}(repit|otra vez|vuelve)|(repit|otra vez|vuelve).{0,500}_folder_chain"),
    ("la ventana que queda: doble intercambio", r"doble intercambio"),
    ("rama POSIX", r"POSIX"),
    ("pruebas: test_phase11_docs.py", r"test_phase11_docs\.py"),
    ("avance 8 de 8", r"8 de 8"),
    ("V7 del propietario", r"V7"),
    ("PowerShell 7", r"PowerShell 7"),
    ("reglas ask", r"permissions\.ask|`ask`"),
    ("sin verificar", r"sin verificar|NO verificado|no verificado"),
)

HISTORY_REQUIRED = (
    ("las unidades hasta T7", r"T7"),
    ("el cierre", r"cierre"),
    ("el instalador rechaza el origen que el lanzador rechaza", r"(origen|puntero).{0,400}lanzador|lanzador.{0,400}(origen|puntero)"),
    ("exit 1", r"exit 1"),
    ("la regresion", r"regresi.n"),
    ("estado de proyecto", r"estado de proyecto|estado del proyecto"),
    ("status", r"`?status`?"),
    ("clear show", r"clear show"),
    ("resume", r"resume"),
    ("ctypes o handle", r"ctypes|handle"),
    ("la ventana del borrado", r"ventana"),
    ("sin verificar", r"sin verificar|no verificad"),
    ("avance en fracciones: 8 de 8", r"8 de 8"),
)

BACKLOG_PENDING_REQUIRED = (
    ("el plan de la fase", r"2026-12-08-fase11-depuracion-backlog"),
    ("T7 (a): ventana restante, doble intercambio", r"doble intercambio"),
    ("T7 (b): st_ino 0 sin motivo propio", r"st_ino|sin identidad"),
    ("T7 (c): opcion C, borrar por handle", r"borrar por handle|opci.n C"),
    ("T7 (d): POSIX y sistemas de archivos sin identidad", r"POSIX"),
    ("T7 (e): el hook solo ve dlopen y dlsym", r"dlopen"),
    ("V6: espacios finales de la salida", r"espacios finales"),
    ("V7 del propietario", r"V7"),
    ("sin verificar", r"sin verificar|no verificad"),
)
BACKLOG_DONE_REQUIRED = (
    ("el plan de la fase", r"2026-12-08-fase11-depuracion-backlog"),
    ("install.ps1 alineado con el lanzador", r"install\.ps1.{0,400}(lanzador|puntero)"),
    ("D37", r"D37"),
    ("H2: estado de proyecto", r"H2|estado de proyecto"),
    ("S2 y S3 de status", r"S2.{0,300}S3|S3.{0,300}S2"),
    ("P8", r"P8"),
    ("clear show", r"clear show"),
    ("L1: ventana del borrado", r"L1"),
    ("identidad y handle", r"handle"),
)

GUIDE_REQUIRED = (
    ("clear show", r"clear show"),
    ("el contenido llega por el lanzador", r"lanzador.{0,300}contenido|contenido.{0,300}lanzador"),
    ("el prefijo de cada linea", r"prefijo"),
)
GUIDE_STALE = (
    (r"lee el archivo s.lo\s+si", "resume lee el archivo por su cuenta", "lee el archivo solo si la ruta coincide"),
    (r"vista previa que precede a la lectura", "la vista previa que precede a la lectura de resume",
     "la vista previa que precede a la lectura de resume"),
)


# --- objetivos ----------------------------------------------------------------------------------------------------------
class Target:
    def __init__(self, key, label, frags, table, hygiene, stale=(), unverified=(), fixture=""):
        self.key, self.label, self.frags, self.table = key, label, frags, table
        self.hygiene, self.stale, self.unverified, self.fixture = hygiene, stale, unverified, fixture

    def problems(self, md):
        frags = self.frags(md)
        if len(frags) < self.frags.expected:
            return ["%s: falta la seccion o el bloque" % self.label]
        text = NL.join(frags)
        out = missing(self.table, text, self.label + ": ")
        f = flat(text)
        for rx, label, _sample in self.stale:
            if re.search(rx, f):
                out.append("%s: conserva texto viejo: %s" % (self.label, label))
        for label, rx in self.unverified:
            item = bullet_of(text, rx)
            if item is None:
                out.append("%s: falta (sin verificar): %s" % (self.label, label))
            elif not UNVERIFIED.search(item):
                out.append("%s: no dice 'sin verificar': %s" % (self.label, label))
        out += self.hygiene(self.label, text)
        return out

    def piece_message(self, label):
        return "%s: falta: %s" % (self.label, label)

    def mutate(self, md, rx):
        new = md
        for frag in self.frags(md):
            core = frag.strip()
            lead = frag[:frag.index(core)] if core else ""
            trail = frag[len(lead) + len(core):]
            new = new.replace(frag, lead + drop(core, rx) + trail, 1)
        return new


def bullet_of(text, rx):
    """La vineta (linea que empieza por `- `, con sus continuaciones) cuyo texto casa `rx`; None si ninguna."""
    for item in re.split(r"\n(?=- )", text):
        if re.search(rx, flat(item), re.I):
            return item
    return None


def md_of(*parts):
    """Un documento sintetico: pares (titulo, cuerpo) como secciones `## titulo`."""
    return NL.join("## %s%s%s%s" % (t, NL, NL, body) + NL for t, body in parts)


FIX_CMD = """- `clear show` (la forma de `sl_cli clear` que usa `resume`) valida y entrega el contenido en una sola lectura: cada linea del
  archivo sale con el prefijo `| ` (barra vertical y un espacio) y pasada por `visible_escapes` (<U+XXXX>); una linea `|` sola es
  una linea vacia con prefijo. Despues sale la linea de cierre `Fin del contenido: N lineas` y la `Huella del borrado`. El tope es
  de 24000 unidades UTF-16 del texto ya renderizado y el tope de escritura de la skill es de 20 KB. La identidad que dio el `lstat`
  se compara con la del archivo abierto.
- `resume` lee el contenido solo con `clear show`: ya no usa las herramientas de archivo para `sl-handoff.md`. Son tres lineas del
  lanzador (`clear`, `clear show` y `clear --confirm`). Si falta el cierre o la huella, o el recuento no coincide, no se usa el
  contenido.
- `status` avisa, cuando el proyecto tiene configuracion o estado de proyecto, que decidas si versionas las copias y sugiere lineas
  para `.gitignore`; no consulta `git`. Con un estado del proyecto valido pero sin ninguna copia lo dice y no habla de estado ausente.
"""
FIX_PROJECT = """El estado del proyecto se acepta solo si es un subconjunto de los cinco roles de copia: esquema 2 o 3, sin repetidos,
y `dest` es el rol o un alias valido. Un estado de esquema 1 se rechaza. Cualquier otro estado es ausente: nunca ACTUALIZAR ni
HUERFANO.
"""
FIX_LIMITS = """- El instalador rechaza, con exit 1 y antes de escribir nada (tambien con `-DryRun`), un origen que el lanzador rechazaria:
  `Get-SourceProblem` mira el texto de la ruta y `Get-SourceDiskProblem` mira el disco. Regresion: un clon bajo una junction, bajo una
  carpeta de OneDrive con reanalisis o en una unidad que no es fija ya no instala; antes instalaba y solo fallaban los comandos.
- El instalador es mas estricto con la categoria Cn: las tablas de .NET pueden ser mas viejas que las de Python y R4 lo comprueba
  solo sobre una muestra. Sin verificar para todos los puntos de codigo.
- Antes de borrar se fijan las carpetas con un handle abierto con `ctypes` (`CreateFileW` sin `FILE_SHARE_DELETE`); se compara la
  identidad del archivo y de las carpetas, y con las carpetas fijadas se repite la cadena de ancestros. El experimento midio que con
  el handle abierto la carpeta no se renombra ni se cambia por una junction.
- Lo que queda de la ventana: un doble intercambio de un ancestro antes de fijar, y entre el ultimo `lstat` y `os.unlink`, dentro de
  la carpeta fijada, se puede perder a lo sumo un archivo con ese nombre; no se cierra del todo. Sin verificar. La opcion C, borrar por
  handle, queda en el backlog.
- Rama POSIX y sistemas de archivos sin identidad estable (POSIX compara la identidad por ruta): sin verificar.
- El tope real de la salida de la herramienta de shell de Claude Code no esta verificado, y tampoco que recorte los espacios finales
  de la salida ni que el modelo trate como contenido solo las lineas con prefijo: sin verificar (V6 del propietario).
- V7 del propietario: reinstalar desde el clon real y comprobar `install.ps1 -DryRun`. PowerShell 7 sin verificar. Las reglas `ask`
  y G1 siguen sin verificar.
"""
FIX_INSTALL = ("El instalador rechaza con exit 1 un clon cuyo origen el lanzador no acepta: un clon bajo una junction o una carpeta "
               "de OneDrive ya no instala.")
FIX_CLAUDE = """  - Fase 11, T1 a T7 y cierre (plan `docs/plans/2026-12-08-fase11-depuracion-backlog.md`, rama `feat/depuracion-backlog`; 8 de 8):
    `Get-SourceProblem` y `Get-SourceDiskProblem` (D37; regresion para clones bajo junction; D38 el instalador es mas estricto). El
    estado de proyecto de `-Project` es un subconjunto de los cinco roles de copia (el esquema 1 se rechaza).
  - Fase 11, T4 y T5: `status` con S2 y S3 y `GIT_ROOTS` (P8). `clear show` imprime con `CLEAR_SHOW_PREFIX`, cierra con
    `Fin del contenido: N lineas`, tope `CLEAR_SHOW_MAX_CHARS` de 24000 unidades UTF-16 y el tope de escritura de 20 KB; compara la
    identidad del `lstat` con el archivo abierto; la linea `|` sola es una linea vacia con prefijo. `resume` lee solo con `clear show`
    (tres lineas del lanzador).
  - Fase 11, T7: experimento R23, `_pin_folders` con `kernel32` (`CreateFileW` sin `FILE_SHARE_DELETE`), una sola llamada a
    `os.unlink`, `ctypes_problems`; `_folder_chain` se repite tras fijar. Queda un doble intercambio de un ancestro y la rama POSIX.
    Pruebas: `tests/test_phase11_docs.py`. Sin verificar: V7 del propietario, PowerShell 7 y las reglas `permissions.ask`.
"""
FIX_CLOSE = "La Fase 11 (rama `feat/depuracion-backlog`) cierra con la documentacion."
FIX_HISTORY = """### Anadido (Fase 11, T1 a T7 y cierre)

- El instalador rechaza con exit 1 un origen que el lanzador rechaza (regresion para clones bajo junction). Estado de proyecto
  cerrado a los roles de copia. `status` con el aviso de versionado. `clear show` y el nuevo flujo de `resume`. La ventana del
  borrado se reduce con un handle de `ctypes`. Sin verificar: Claude Code real. Avance: 8 de 8.
"""
FIX_BACKLOG = """## Pendientes de la Fase 10 (2026-12-07)

- El instalador ya no escribe un puntero que el lanzador rechaza (cerrada en la Fase 11).

## Pendientes de la Fase 11 (2026-12-08)

Plan `docs/plans/2026-12-08-fase11-depuracion-backlog.md`.

- (a) Doble intercambio de un ancestro. (b) `st_ino` igual a 0 sin motivo propio. (c) Opcion C: borrar por handle. (d) La rama
  POSIX y los sistemas sin identidad. (e) El hook solo ve `dlopen` y `dlsym`. Sin verificar.
- V6: espacios finales de la salida. V7 del propietario.

## Hecha en la Fase 11 (2026-12-08)

Plan `docs/plans/2026-12-08-fase11-depuracion-backlog.md`: `install.ps1` alineado con el lanzador (D37), H2 estado de proyecto, S2 y S3
de `status`, P8, `clear show` y L1 con un handle de carpeta.

## Orden sugerido
"""
FIX_GUIDE = """- `/sl-clear` y `/sl-clear resume`: traspaso de sesion. En `resume` el lanzador entrega el contenido con `clear show`: cada linea
  lleva un prefijo fijo. Que `resume` retome bien tras un `/clear` real no esta verificado.
- `/sl-handoff`: otro comando.
"""

TARGETS = (
    Target("readme_cmd", "README Comandos y Nivel por proyecto", readme_frags(T_COMMANDS, T_PROJECT), README_CMD_REQUIRED,
           hygiene_readme, stale=README_STALE,
           fixture=md_of((T_COMMANDS, FIX_CMD), (T_PROJECT, FIX_PROJECT))),
    Target("readme_limits", "README Limites", readme_frags(T_LIMITS, T_INSTALLER_LIMITS), README_LIMITS_REQUIRED,
           hygiene_notes, stale=README_STALE, unverified=README_LIMITS_UNVERIFIED,
           fixture=md_of((T_LIMITS, FIX_LIMITS), (T_INSTALLER_LIMITS, "- Otro limite.\n"))),
    Target("readme_install", "README Instalacion", readme_frags(T_INSTALL), README_INSTALL_REQUIRED, hygiene_notes,
           fixture=md_of((T_INSTALL, FIX_INSTALL))),
    Target("readme_structure", "README Estructura", readme_frags(T_STRUCTURE), README_STRUCTURE_REQUIRED, hygiene_notes,
           fixture=md_of((T_STRUCTURE, "- `tests/test_phase11_docs.py`: la documentacion de la Fase 11."))),
    Target("readme_tests", "README Pruebas", readme_frags(T_TESTS), README_TESTS_REQUIRED, hygiene_notes,
           fixture=md_of((T_TESTS, "La Fase 11 suma `tests/test_phase11_docs.py`."))),
    Target("claude", "CLAUDE.md Fase 11", claude_frags, CLAUDE_REQUIRED, hygiene_notes, fixture=FIX_CLAUDE),
    Target("history", "HISTORY.md Fase 11", history_frags, HISTORY_REQUIRED, hygiene_history,
           fixture="# Historial" + NL + NL + "## [Sin publicar]" + NL + NL + FIX_HISTORY + NL + "## 2026-11-19" + NL),
    Target("backlog_pending", "backlog Pendientes de la Fase 11", heading_frags(r"^## Pendientes de la Fase 11[^\n]*$"),
           BACKLOG_PENDING_REQUIRED, hygiene_none, fixture=FIX_BACKLOG),
    Target("backlog_done", "backlog Hecha en la Fase 11", heading_frags(r"^## Hecha en la Fase 11[^\n]*$"),
           BACKLOG_DONE_REQUIRED, hygiene_none, fixture=FIX_BACKLOG),
    Target("guide", "guia clear", guide_frags, GUIDE_REQUIRED, hygiene_guide, stale=GUIDE_STALE, fixture=FIX_GUIDE),
)
PATHS = {"readme_cmd": README, "readme_limits": README, "readme_install": README, "readme_structure": README,
         "readme_tests": README, "claude": CLAUDE_MD, "history": HISTORY, "backlog_pending": BACKLOG,
         "backlog_done": BACKLOG, "guide": GUIDE}


# --- comprobaciones globales de cada documento (sobre el archivo entero) ------------------------------------------------
def readme_global_problems(md):
    """La frase falsa del puntero no puede quedar en ningun sitio del README fuera de la linea de tiempo."""
    body = outside_zones(md)
    f = flat(body)
    return ["README: conserva texto viejo: " + label for rx, label, _s in README_FALSE_POINTER if re.search(rx, f)]


def claude_global_problems(md):
    problems = []
    sec = section(md, T_CLOSE)
    if sec is None or "Fase 11" not in sec or "feat/depuracion-backlog" not in sec:
        problems.append("CLAUDE.md: 'Cierre de un cambio' no nombra la Fase 11 y su rama")
    for m in re.finditer(r"como mucho 12", md):
        rest = md[m.end():]
        stop = re.search(r"\n  - |\n- |\n## ", rest)
        if "Fase 11" not in (rest[:stop.start()] if stop else rest):
            problems.append("CLAUDE.md: 'como mucho 12' (estado de proyecto) sigue sin la salvedad de la Fase 11")
    return problems


def backlog_global_problems(md):
    problems = []
    if re.search(r"Pendiente del cierre C2 de la Fase 11", md):
        problems.append("backlog: sigue abierta la entrada del cierre C2 (documentacion de T7 (f))")
    for m in re.finditer(r"puntero que el lanzador rechaza", md):
        start = md.rfind(NL, 0, m.start()) + 1          # la linea de la vineta (cada pendiente va en una linea o en un parrafo)
        end = md.find(NL + NL, m.end())
        context = md[start:end if end >= 0 else len(md)]
        if not re.search(r"cerrad|hecha|Fase 11|resuelt|ya no", context, re.I):
            problems.append("backlog: el pendiente de alinear install.ps1 con el lanzador sigue abierto")
            break
    return problems


def guide_global_problems(md):
    f = flat(md)
    return ["guia: conserva texto viejo: " + label for rx, label, _s in GUIDE_STALE if re.search(rx, f)]


def progress_problems():
    """La fase 11 esta cerrada: 8 de 8 en tests/test_phase9_docs.py (el avance vigente es el de la fase 12, PHASE12_DONE)."""
    k, n = p9.PHASE11_DONE, p9.PHASE11_UNITS
    if (k, n) != (8, 8):
        return ["avance: PHASE11_DONE de tests/test_phase9_docs.py dice %d de %d; la fase 11 esta cerrada (8 de 8)" % (k, n)]
    return []


# --- pruebas ------------------------------------------------------------------------------------------------------------
class RealDocuments(unittest.TestCase):
    """El texto real: en rojo hasta que C2 escriba la documentacion."""

    def test_every_target_is_documented(self):
        for t in TARGETS:
            with self.subTest(target=t.key):
                self.assertEqual(t.problems(read_text(PATHS[t.key])), [])

    def test_the_readme_has_lost_the_false_pointer_sentence(self):
        self.assertEqual(readme_global_problems(read_text(README)), [])

    def test_claude_md_closes_the_phase_and_amends_the_old_state_rule(self):
        self.assertEqual(claude_global_problems(read_text(CLAUDE_MD)), [])

    def test_the_backlog_closes_what_is_done(self):
        self.assertEqual(backlog_global_problems(read_text(BACKLOG)), [])

    def test_the_guide_no_longer_describes_the_old_resume(self):
        self.assertEqual(guide_global_problems(read_text(GUIDE)), [])

    def test_the_progress_reference_is_the_closing_one(self):
        """La fase 11 sigue en 8 de 8 en tests/test_phase9_docs.py; el avance que sube es PHASE12_DONE."""
        self.assertEqual(progress_problems(), [])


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
        mutated = t.fixture.replace("Avance: 8 de 8.", "Avance: 100 %.", 1)
        self.assertNotEqual(mutated, t.fixture)
        self.assertTrue(any("porcentaje" in p for p in t.problems(mutated)))

    def test_the_history_entry_must_be_in_the_unreleased_section(self):
        t = next(x for x in TARGETS if x.key == "history")
        self.assertNotEqual(t.problems(t.fixture.replace("## [Sin publicar]", "## [Otra]", 1)), [])

    def test_the_readme_global_check_catches_the_false_pointer_sentence(self):
        good = md_of((T_INSTALL, FIX_INSTALL))
        self.assertEqual(readme_global_problems(good), [])
        for rx, label, sample in README_FALSE_POINTER:
            with self.subTest(stale=label):
                self.assertNotEqual(readme_global_problems(good + NL + "- " + sample + NL), [])

    def test_the_claude_global_check(self):
        good = FIX_CLAUDE + NL + "## " + T_CLOSE + NL + NL + FIX_CLOSE + NL
        self.assertEqual(claude_global_problems(good), [])
        self.assertNotEqual(claude_global_problems(good.replace("Fase 11", "Fase X")), [])
        old = "  - Fase 9, T1: como mucho 12 entradas." + NL
        self.assertNotEqual(claude_global_problems(old + good), [])
        amended = "  - Fase 9, T1: como mucho 12 entradas (sustituido en la Fase 11)." + NL
        self.assertEqual(claude_global_problems(amended + good), [])

    def test_the_backlog_global_check(self):
        self.assertEqual(backlog_global_problems(FIX_BACKLOG), [])
        open_item = FIX_BACKLOG.replace("ya no escribe un puntero que el lanzador rechaza (cerrada en la Fase 11)",
                                        "puede escribir un puntero que el lanzador rechaza")
        self.assertNotEqual(open_item, FIX_BACKLOG)
        self.assertNotEqual(backlog_global_problems(open_item), [])
        self.assertNotEqual(backlog_global_problems(FIX_BACKLOG + NL + "- **Pendiente del cierre C2 de la Fase 11 (x).**" + NL), [])

    def test_the_guide_global_check(self):
        self.assertEqual(guide_global_problems(FIX_GUIDE), [])
        self.assertNotEqual(guide_global_problems(FIX_GUIDE + NL + "la vista previa que precede a la lectura de resume"), [])

    def test_the_progress_check_reads_the_reference(self):
        self.assertEqual(len(progress_problems()), 0 if (p9.PHASE11_DONE, p9.PHASE11_UNITS) == (8, 8) else 1)

    def test_the_guide_hygiene_rejects_a_role_name_and_the_default_plans_folder(self):
        t = next(x for x in TARGETS if x.key == "guide")
        frag = t.frags(t.fixture)[0]
        for extra in (" " + nm.DEVELOPER, " docs/plans/x"):
            with self.subTest(extra=extra):
                self.assertNotEqual(t.problems(t.fixture.replace(frag, frag + extra, 1)), [])


class Neighbours(unittest.TestCase):
    """Las pruebas de documentacion de la Fase 10 que C1 ajusto porque el cierre las vuelve falsas."""

    def test_the_old_resume_window_is_no_longer_required(self):
        labels = [label for label, _ in p10.LIMITS_REQUIRED]
        self.assertNotIn("ventana entre la vista previa y la lectura de resume", labels)

    def test_the_write_cap_is_the_new_one(self):
        rx = dict((label, rx) for label, rx in p10.SECTION7)
        self.assertNotIn("save dentro de 64 KB en una sesion larga", rx)
        self.assertEqual(rx.get("save dentro del tope de escritura (20 KB)"), r"20 KB")


if __name__ == "__main__":
    unittest.main()
