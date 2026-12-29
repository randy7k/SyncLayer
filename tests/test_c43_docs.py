"""Prueba de la nota de decision de la fuente de Azure CLI (c43, criterio 6; comprobaciones estaticas, solo biblioteca estandar).

Fija que docs/decisiones/2026-12-29-fuente-azure-cli-planner.md EXISTE y registra la revision de seguridad del recorrido completo de c38 a c43:
las frases de `PHRASES` (sin distinguir mayuscula inicial ni espacios), y que no lleva GUID, rutas personales ni correos. Cada exigencia tiene
una muestra sintetica (`SAMPLE`) y mutantes EJECUTADOS: quitar cada frase o agregar un GUID, una ruta o un correo hace fallar el verificador.

Son pruebas de PRESENCIA de frases: no impiden anadir texto que las contradiga. Aqui no se escribe ningun nombre de agente. El archivo es
ASCII: las tildes de la nota se comparan quitando acentos.
"""

import os
import re
import unicodedata
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
NOTE = os.path.join(ROOT, "docs", "decisiones", "2026-12-29-fuente-azure-cli-planner.md")

PHRASES = (
    "revision de seguridad de la fuente de azure cli",
    "recorrido completo de c38 a c43",
    "sin hallazgos critical ni high abiertos",
    "la fuente se elige con synclayer_planner_token_source=azcli",
    "comprobacion de coherencia, no de autenticidad",
    "sin verificar",
)
GUID_RE = re.compile(r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b")
PATH_RE = re.compile(r"(?i)(?:\b[a-z]:[\\/]|/users/|/home/|\\users\\)")
MAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")

SAMPLE = ("# Nota\n\nRevision de seguridad de la fuente de Azure CLI: el recorrido completo de c38 a c43.\n"
          "Resultado: sin hallazgos Critical ni High abiertos.\n"
          "La fuente se elige con SYNCLAYER_PLANNER_TOKEN_SOURCE=azcli.\n"
          "Es una comprobacion de coherencia, no de autenticidad.\nTodo sigue sin verificar.\n")


def plain(text):
    """Minusculas, sin acentos y con los blancos normalizados."""
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c))
    return " ".join(text.lower().split())


def problems(text):
    """Lista de problemas del texto de la nota (vacia = cumple)."""
    out = []
    if type(text) is not str:
        return ["no es texto"]
    flat = plain(text)
    for phrase in PHRASES:
        if phrase not in flat:
            out.append("falta: " + phrase)
    if GUID_RE.search(text):
        out.append("lleva un GUID")
    if PATH_RE.search(text):
        out.append("lleva una ruta personal")
    if MAIL_RE.search(text):
        out.append("lleva un correo")
    return out


class Verifier(unittest.TestCase):
    def test_the_sample_satisfies_it(self):
        self.assertEqual(problems(SAMPLE), [])

    def test_removing_each_phrase_fails(self):
        raw = {"revision de seguridad de la fuente de azure cli": "Revision de seguridad de la fuente de Azure CLI",
               "recorrido completo de c38 a c43": "recorrido completo de c38 a c43",
               "sin hallazgos critical ni high abiertos": "sin hallazgos Critical ni High abiertos",
               "la fuente se elige con synclayer_planner_token_source=azcli": "La fuente se elige con SYNCLAYER_PLANNER_TOKEN_SOURCE=azcli",
               "comprobacion de coherencia, no de autenticidad": "comprobacion de coherencia, no de autenticidad",
               "sin verificar": "sin verificar"}
        self.assertEqual(set(raw), set(PHRASES))
        for phrase, text in raw.items():
            with self.subTest(phrase=phrase):
                self.assertIn(text, SAMPLE)
                mutant = SAMPLE.replace(text, "x")
                self.assertIn("falta: " + phrase, problems(mutant))

    def test_the_first_letter_case_and_the_accents_do_not_matter(self):
        text = SAMPLE.replace("una comprobacion", "Una comprobaci\u00f3n").replace("Es una", "La comprobaci\u00f3n es una")
        self.assertEqual(problems(text), [])
        self.assertEqual(problems(SAMPLE.replace("coherencia", "Coherencia")), [])

    def test_hygiene_mutants_fail(self):
        guid = "-".join(("0123abcd", "0123", "4567", "89ab", "0123456789ab"))
        for label, extra, needle in (("guid", guid, "GUID"), ("drive path", "C:" + chr(92) + "datos", "ruta"),
                                     ("unix path", "/home/alguien", "ruta"), ("users path", "/Users/alguien", "ruta"),
                                     ("mail", "alguien" + chr(64) + "ejemplo.org", "correo")):
            with self.subTest(label=label):
                self.assertTrue(any(needle in p for p in problems(SAMPLE + extra + "\n")), label)

    def test_a_non_text_input_fails(self):
        self.assertTrue(problems(None))
        self.assertTrue(problems(b"x"))


class RealNote(unittest.TestCase):
    def test_the_note_exists_and_satisfies_it(self):
        self.assertTrue(os.path.isfile(NOTE), "falta docs/decisiones/2026-12-29-fuente-azure-cli-planner.md")
        with open(NOTE, "rb") as f:
            text = f.read().decode("utf-8")
        self.assertEqual(problems(text), [])


if __name__ == "__main__":
    unittest.main()
