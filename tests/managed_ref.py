"""Conteos de los archivos gestionados, en un solo sitio (Fase 8, T2). No es un test_*.py.

Las pruebas que cuentan archivos importan estas constantes en vez de escribir 12 o 13. Son literales a
proposito: derivarlas de install-manifest.json haria la prueba tautologica (el manifiesto cambiaria y
la asercion con el). Al cambiar el conjunto gestionado se cambian aqui, una sola vez.

Valores de hoy (12 archivos instalados): nueve agentes, reglas, hook y guia. T3 de la Fase 8 subio
STATE_FILES a 2 (el puntero synclayer-source.json) y T11 sube MANAGED_FILES a 25.
"""

MANAGED_FILES = 12      # entradas de install-manifest.json
TRANSFORMED_TEXTS = 11  # nueve agentes, reglas y guia
STATE_FILES = 2         # synclayer-manifest.json y el puntero synclayer-source.json (T3 de la Fase 8)
INSTALLED_TREE = MANAGED_FILES + STATE_FILES   # arbol instalado sin synclayer-config.json

# Rutas nuevas de la Fase 8 que la lista permitida debe aceptar desde T2 (aun no las instala el repositorio):
# doce skills (dos prefijos por seis verbos) y el lanzador. Y rutas parecidas que debe rechazar.
SKILL_PREFIXES = ("sl", "synclayer")
SKILL_VERBS = ("status", "level", "alias", "plans", "dryrun", "apply")
SKILL_PATHS = tuple("skills/%s-%s/SKILL.md" % (pre, verb) for pre in SKILL_PREFIXES for verb in SKILL_VERBS)
LAUNCHER_PATH = "synclayer/launcher.py"
NEW_PATHS = SKILL_PATHS + (LAUNCHER_PATH,)
NOT_ALLOWED_PATHS = (
    "skills/sl-x/SKILL.md",
    "skills/sl-status/skill.md",
    "skills/sl-status/otro.md",
    "skills/sl-status/SKILL.md\n",
    "skills/sl-status/SKILL.md/x",
    "skills/sl-status/x/SKILL.md",
    "skills/SL-status/SKILL.md",
    "skills/sl-statusx/SKILL.md",
    "skills/synclayer-/SKILL.md",
    "skills/sl-status/SKILL.md ",
    "skills//SKILL.md",
    "skills/SKILL.md",
    "synclayer/otro.py",
    "synclayer/launcher.py\n",
    "synclayer/launcher.pyc",
    "synclayer/sub/launcher.py",
    "Synclayer/launcher.py",
)
