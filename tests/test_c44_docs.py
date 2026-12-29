"""Prueba de la documentacion de la fuente de Azure CLI (c44; comprobaciones estaticas, solo biblioteca estandar).

Fija, por archivo, las frases de README.md, docs/verificacion-planner-real.md, CLAUDE.md, HISTORY.md y docs/agentes.md (sin distinguir
mayusculas, acentos ni blancos), que el registro de la guia siga VACIO y que no haya promesas, GUID, rutas personales ni correos en el
texto nuevo (README: el bloque de la fuente y la vineta de sus limites). Cada exigencia tiene muestra sintetica y mutantes EJECUTADOS. Son
pruebas de PRESENCIA: no impiden anadir texto que las contradiga. Aqui no se escribe ningun nombre de agente. El archivo es ASCII.
"""

import os
import re
import sys
import unicodedata
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import history_ref  # noqa: E402
import test_levels  # noqa: E402

FILES = {"readme": "README.md", "guide": os.path.join("docs", "verificacion-planner-real.md"), "claude": "CLAUDE.md",
         "history": "HISTORY.md", "agents": os.path.join("docs", "agentes.md")}

PHRASES = {
    "readme": ("fuente opcional: azure cli",
               "synclayer_planner_token_source=azcli",
               "ese flujo es la fuente por defecto",
               "alcance de permisos mayor que `tasks.readwrite`",
               "synclayer no ejecuta `az login`",
               "synclayer no controla la cache propia de azure cli",
               "el uso real con planner esta sin verificar",
               "fuente del token de planner: azcli (azure cli)",
               "descarta en silencio `synclayer_planner_token_source`"),
    "guide": ("## fuente de azure cli",
              "synclayer_planner_token_source",
              "#### a1. vista previa", "#### a2. leer", "#### a3. una escritura confirmada", "#### a4. fallos cerrados",
              "#### a5. volver al codigo de dispositivo",
              "### registro (fuente de azure cli)",
              "sin verificar hasta que rellenes el registro",
              "descarta en silencio `synclayer_planner_token_source`",
              "fuente del token de planner: azcli (azure cli)",
              "no sigas"),
    "claude": ("sprint s7, tarjetas c38 a c44", "synclayer_planner_token_source", "azcli",
               "ausente = codigo de dispositivo (fuente por defecto", "synclayer_planner_tenant", "no el id de cliente",
               "`planner login` y `login poll` se niegan", "sin verificar"),
    "history": ("sprint s7, tarjetas c38 a c44", "azure cli", "synclayer_planner_token_source=azcli",
                "el flujo de codigo de dispositivo sigue siendo la fuente por defecto"),
    "agents": ("fuente opcional del token: azure cli", "synclayer_planner_token_source=azcli",
               "esta sin verificar"),
}
GUID_RE = re.compile(r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b")
PATH_RE = re.compile(r"(?i)(?:\b[a-z]:[\\/]|/users/|/home/|\\users\\)")
MAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
REGISTER_HEAD = "### Registro (fuente de Azure CLI)"
LIMITS_BULLET = "- **Fuente de Azure CLI (opcional), sin verificar.**"


def plain(text):
    """Minusculas, sin acentos y con los blancos normalizados."""
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c))
    return " ".join(text.lower().split())


def read(rel):
    with open(os.path.join(ROOT, rel), "rb") as f:
        return f.read().decode("utf-8").replace("\r\n", "\n")


def readme_region(text):
    """El bloque de la fuente de la seccion de la integracion MAS la vineta de la seccion de sus limites."""
    i = text.find("**Fuente opcional: Azure CLI")
    if i < 0:
        return ""
    m = re.search(r"\n#", text[i:])
    block = text[i:i + m.start()] if m else text[i:]
    j = text.find(LIMITS_BULLET)
    if j < 0:
        return ""
    m = re.search(r"\n- \*\*|\n#", text[j + 3:])
    return block + "\n" + (text[j:j + 3 + m.start()] if m else text[j:])


def guide_region(text):
    i = text.find("## Fuente de Azure CLI")
    return text[i:] if i >= 0 else ""


def new_text(key, text):
    """El texto nuevo de cada archivo, para las comprobaciones de higiene."""
    if key == "readme":
        return readme_region(text)
    if key == "guide":
        return guide_region(text)
    if key == "history":
        return history_ref.section_with(text, r"Sprint s7, tarjetas c38 a c44") or ""
    if key == "claude":
        i = text.find("Sprint s7, tarjetas c38 a c44")
        return text[i:text.find("\n", i)] if i >= 0 else ""
    return text


def problems(key, text):
    out = []
    if type(text) is not str:
        return ["no es texto"]
    flat = plain(text)
    for phrase in PHRASES[key]:
        if phrase not in flat:
            out.append("falta: " + phrase)
    return out


def hygiene(key, text):
    out = []
    region = new_text(key, text)
    if key in ("readme", "guide", "history", "claude") and not region:
        out.append("no hay texto nuevo")
    flat = region
    if test_levels.promise_hits(flat):
        out.append("promesa")
    if GUID_RE.search(region):
        out.append("lleva un GUID")
    if PATH_RE.search(region):
        out.append("lleva una ruta personal")
    if MAIL_RE.search(region):
        out.append("lleva un correo")
    return out


def register_problems(text):
    """El registro de la guia: 10 filas con las celdas de resultado VACIAS."""
    out = []
    i = text.find(REGISTER_HEAD)
    if i < 0:
        return ["falta el registro"]
    rows = [r for r in text[i:].splitlines() if r.startswith("|")][2:]
    if len(rows) != 10:
        out.append("filas: %d" % len(rows))
    for r in rows:
        cells = [c.strip() for c in r.strip().strip("|").split("|")]
        if len(cells) != 4 or any(cells[1:]):
            out.append("fila con resultados: " + cells[0])
    return out


SAMPLES = {
    "readme": "x\n**Fuente opcional: Azure CLI (s7).** Ese flujo es la fuente por defecto. SYNCLAYER_PLANNER_TOKEN_SOURCE=azcli. "
              "El token puede tener un alcance de permisos mayor que `Tasks.ReadWrite`. SyncLayer no ejecuta `az login`. "
              "SyncLayer no controla la cache propia de Azure CLI. El uso real con Planner esta sin verificar. "
              "Sin la linea Fuente del token de Planner: azcli (Azure CLI) el lanzador descarta en silencio `SYNCLAYER_PLANNER_TOKEN_SOURCE`.\n\n"
              "## Otra\n- **Fuente de Azure CLI (opcional), sin verificar.** texto\n- **Otro.** x\n",
    "guide": "## Fuente de Azure CLI\nSYNCLAYER_PLANNER_TOKEN_SOURCE\nSin verificar hasta que rellenes el registro.\n#### A1. Vista previa\n#### A2. Leer\n"
             "#### A3. Una escritura confirmada\n#### A4. Fallos cerrados\n#### A5. Volver al codigo de dispositivo\n"
             "Un lanzador anterior descarta en silencio `SYNCLAYER_PLANNER_TOKEN_SOURCE`: Fuente del token de Planner: azcli (Azure CLI); si no, no sigas.\n"
             "### Registro (fuente de Azure CLI)\n| a | b | c | d |\n|---|---|---|---|\n" + "".join("| f%d | | | |\n" % n for n in range(10)),
    "claude": "Sprint s7, tarjetas c38 a c44: SYNCLAYER_PLANNER_TOKEN_SOURCE azcli: ausente = codigo de dispositivo (fuente por defecto), "
              "SYNCLAYER_PLANNER_TENANT y NO el id de cliente; `planner login` y `login poll` se niegan; SIN VERIFICAR.\n",
    "history": "## [Sin publicar]\n\n### x\n\nSprint s7, tarjetas c38 a c44. Azure CLI con SYNCLAYER_PLANNER_TOKEN_SOURCE=azcli; "
               "el flujo de codigo de dispositivo sigue siendo la fuente por defecto.\n",
    "agents": "Fuente opcional del token: Azure CLI. SYNCLAYER_PLANNER_TOKEN_SOURCE=azcli. Esta sin verificar.\n",
}

REMOVE = {"readme": ("Fuente opcional: Azure CLI", "SYNCLAYER_PLANNER_TOKEN_SOURCE=azcli", "Ese flujo es la fuente por defecto",
                     "alcance de permisos mayor que `Tasks.ReadWrite`", "SyncLayer no ejecuta `az login`",
                     "SyncLayer no controla la cache propia de Azure CLI", "El uso real con Planner esta sin verificar",
                     "Fuente del token de Planner: azcli (Azure CLI)", "descarta en silencio `SYNCLAYER_PLANNER_TOKEN_SOURCE`"),
          "guide": ("## Fuente de Azure CLI", "SYNCLAYER_PLANNER_TOKEN_SOURCE", "#### A1. Vista previa", "#### A2. Leer",
                    "#### A3. Una escritura confirmada", "#### A4. Fallos cerrados", "#### A5. Volver al codigo de dispositivo",
                    "### Registro (fuente de Azure CLI)", "Sin verificar hasta que rellenes el registro",
                    "descarta en silencio `SYNCLAYER_PLANNER_TOKEN_SOURCE`", "Fuente del token de Planner: azcli (Azure CLI)",
                    "no sigas"),
          "claude": ("Sprint s7, tarjetas c38 a c44", "SYNCLAYER_PLANNER_TOKEN_SOURCE", "azcli",
                     "ausente = codigo de dispositivo (fuente por defecto", "SYNCLAYER_PLANNER_TENANT", "NO el id de cliente",
                     "`planner login` y `login poll` se niegan", "SIN VERIFICAR"),
          "history": ("Sprint s7, tarjetas c38 a c44", "Azure CLI", "SYNCLAYER_PLANNER_TOKEN_SOURCE=azcli",
                      "el flujo de codigo de dispositivo sigue siendo la fuente por defecto"),
          "agents": ("Fuente opcional del token: Azure CLI", "SYNCLAYER_PLANNER_TOKEN_SOURCE=azcli", "Esta sin verificar")}


class Verifier(unittest.TestCase):
    def test_the_samples_satisfy_it(self):
        for key, text in SAMPLES.items():
            with self.subTest(key=key):
                self.assertEqual(problems(key, text), [])
                self.assertEqual(hygiene(key, text), [])
        self.assertEqual(register_problems(SAMPLES["guide"]), [])

    def test_removing_each_phrase_fails(self):
        for key, items in REMOVE.items():
            self.assertEqual(len(items), len(PHRASES[key]), key)
            for text in items:
                with self.subTest(key=key, phrase=text):
                    self.assertIn(text, SAMPLES[key])
                    mutant = SAMPLES[key].replace(text, "x")
                    self.assertTrue(problems(key, mutant), "el mutante pasa")

    def test_hygiene_mutants_fail(self):
        guid = "-".join(("0123abcd", "0123", "4567", "89ab", "0123456789ab"))
        for key in ("readme", "guide", "history", "claude"):
            for label, extra in (("guid", guid), ("path", "C:" + chr(92) + "datos"), ("unix", "/home/alguien"),
                                 ("mail", "alguien" + chr(64) + "ejemplo.org"), ("promise", "ahorra tokens")):
                with self.subTest(key=key, label=label):
                    text = SAMPLES[key] + "\n" + extra + "\n"
                    if key == "readme":
                        text = SAMPLES[key].replace("\n\n## Otra", " " + extra + "\n\n## Otra")
                        bullet = SAMPLES[key].replace("texto\n", "texto " + extra + "\n")
                        self.assertNotEqual(bullet, SAMPLES[key])
                        self.assertTrue(hygiene(key, bullet), label + " en la vineta de limites")
                    if key == "claude":
                        text = SAMPLES[key].replace("\n", " " + extra + "\n", 1)
                    self.assertTrue(hygiene(key, text), label)

    def test_register_mutants_fail(self):
        base = SAMPLES["guide"]
        self.assertTrue(register_problems(base.replace("| f3 | | | |", "| f3 | 2026 | ok | si |")))
        self.assertTrue(register_problems(base.replace("| f9 | | | |\n", "")))
        self.assertTrue(register_problems("x"))


class RealFiles(unittest.TestCase):
    def test_each_real_file(self):
        for key, rel in FILES.items():
            with self.subTest(file=rel):
                text = read(rel)
                self.assertEqual(problems(key, text), [])
                self.assertEqual(hygiene(key, text), [])

    def test_the_real_register_is_empty(self):
        self.assertEqual(register_problems(read(FILES["guide"])), [])

    def test_agents_paragraph_has_no_role_names_nor_default_plans_folder(self):
        import names as nm
        flat = read(FILES["agents"])
        region = flat[flat.find("Fuente opcional del token"):]
        region = region[:region.find("\n\n")]
        self.assertTrue(region)
        for role in nm.ROLES:
            self.assertIsNone(re.search(r"(?i)\b%s\b" % re.escape(role), region), "nombre de rol en el parrafo")
        self.assertNotIn("docs/plans", region)

    def test_history_entry_is_in_a_valid_section(self):
        self.assertIsNotNone(history_ref.section_with(read("HISTORY.md"), r"Sprint s7, tarjetas c38 a c44"))


if __name__ == "__main__":
    unittest.main()
