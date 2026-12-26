"""Conteos de los archivos gestionados, en un solo sitio (Fase 8, T2). No es un test_*.py.

Las pruebas que cuentan archivos importan estas constantes en vez de escribir 12 o 13. Son literales a
proposito: derivarlas de install-manifest.json haria la prueba tautologica (el manifiesto cambiaria y
la asercion con el). Al cambiar el conjunto gestionado se cambian aqui, una sola vez.

Valores finales de la Fase 8 (T11): 27 archivos gestionados (nueve agentes, reglas, hook y guia, mas 14 skills y el
lanzador). T3 subio STATE_FILES a 2 (el puntero synclayer-source.json); el arbol instalado era de 29.
Fase 10 (T2, adelantado desde T3): 29 gestionados (16 skills con las dos de clear) y arbol instalado de 31.
Fase 13A (T11): 31 gestionados (18 skills con las dos de prd) y arbol instalado de 33.
Fase 13A (T12): 33 gestionados (20 skills con las dos de backlog) y arbol instalado de 35.
Fase 13A (T13): 35 gestionados (22 skills con las dos de sprint) y arbol instalado de 37 (los conteos finales de la fase).
Fase 13B (T5): 37 gestionados (24 skills con las dos de release) y arbol instalado de 39.
c05 (T6): 39 gestionados (26 skills con las dos de board) y arbol instalado de 41.
c34: 41 gestionados (28 skills con las dos de planner) y arbol instalado de 43.
"""

MANAGED_FILES = 41      # entradas de install-manifest.json: 12 de antes, 28 skills y el lanzador
TRANSFORMED_TEXTS = 11  # nueve agentes, reglas y guia
STATE_FILES = 2         # synclayer-manifest.json y el puntero synclayer-source.json (T3 de la Fase 8)
INSTALLED_TREE = MANAGED_FILES + STATE_FILES   # arbol instalado sin synclayer-config.json

# Fase 9 (T1, D21): el modo proyecto (install.ps1 -Project) copia solo los agentes de los seis modificables por nivel cuyo
# origen no lleva un bloque hooks: (tres: de los seis roles por nivel, los tres con guarda no se copian; quedan los roles por nivel sin hooks:). El arbol de un
# proyecto: configuracion, estado y las copias.
PROJECT_COPIES = 3
PROJECT_TREE = 5        # synclayer-config.json + synclayer-manifest.json + 3 copias

# Rutas nuevas de la Fase 8 que la lista permitida acepta (T2) y que el repositorio instala desde T11:
# dieciseis skills (dos prefijos por ocho comandos, handoff y clear incluidos) y el lanzador. Y rutas parecidas que debe rechazar.
SKILL_PREFIXES = ("sl", "synclayer")
SKILL_VERBS = ("status", "level", "alias", "plans", "dryrun", "apply", "handoff", "clear", "prd", "backlog", "sprint", "release", "board", "planner")
SKILL_PATHS = tuple("skills/%s-%s/SKILL.md" % (pre, verb) for pre in SKILL_PREFIXES for verb in SKILL_VERBS)
LAUNCHER_PATH = "synclayer/launcher.py"
NEW_PATHS = SKILL_PATHS + (LAUNCHER_PATH,)
# Fase 13A, T10: la lista permitida admite ya los tres verbos del producto (PRODUCT_ALLOWED_*). Las skills y los conteos llegan de
# dos en dos: T11 suma `prd` (31 y 33), T12 `backlog` (33 y 35) y T13 `sprint` (SKILL_VERBS, 35 y 37).
PRODUCT_ALLOWED_VERBS = ("prd", "backlog", "sprint", "release", "board", "planner")
PRODUCT_ALLOWED_PATHS = tuple("skills/%s-%s/SKILL.md" % (pre, verb) for pre in SKILL_PREFIXES for verb in PRODUCT_ALLOWED_VERBS)
NOT_ALLOWED_PATHS = (
    "skills/sl-x/SKILL.md",
    "skills/sl-status/skill.md",
    "skills/sl-status/otro.md",
    "skills/sl-status/SKILL.md\n",
    "skills/sl-status/SKILL.md/x",
    "skills/sl-status/x/SKILL.md",
    "skills/SL-status/SKILL.md",
    "skills/sl-statusx/SKILL.md",
    "skills/sl-handoffs/SKILL.md",
    "skills/sl-Handoff/SKILL.md",
    "skills/sl-clears/SKILL.md",
    "skills/sl-Clear/SKILL.md",
    "skills/sl-prds/SKILL.md",
    "skills/sl-Prd/SKILL.md",
    "skills/sl-backlogs/SKILL.md",
    "skills/sl-Backlog/SKILL.md",
    "skills/sl-sprints/SKILL.md",
    "skills/sl-Sprint/SKILL.md",
    "skills/sl-releases/SKILL.md",
    "skills/sl-Release/SKILL.md",
    "skills/synclayer-releases/SKILL.md",
    "skills/sl-boards/SKILL.md",
    "skills/sl-Board/SKILL.md",
    "skills/synclayer-boards/SKILL.md",
    "skills/sl-planners/SKILL.md",
    "skills/sl-Planner/SKILL.md",
    "skills/synclayer-planners/SKILL.md",
    "skills/synclayer-prds/SKILL.md",
    "skills/synclayer-Sprint/SKILL.md",
    "skills/synclayer-/SKILL.md",
    "skills/sl-status/SKILL.md ",
    "skills//SKILL.md",
    "skills/SKILL.md",
    "synclayer/otro.py",
    "synclayer/launcher.py\n",
    "synclayer/launcher.pyc",
    "synclayer/sub/launcher.py",
    "Synclayer/launcher.py",
    # Fase 8, T11 (revision de seguridad): recorridos, separador de Windows, punto final, dos puntos (unidad o flujo de
    # datos alterno NTFS) y una letra cirilica parecida a una latina (todo no ASCII va con chr, nunca literal).
    "skills/sl-handoff/../x",
    "skills" + chr(92) + "sl-status" + chr(92) + "SKILL.md",
    "skills/sl-status/SKILL.md.",
    "synclayer/launcher.py:x",
    "skills/sl-status/SKILL.md::$DATA",
    "skills/" + chr(0x455) + "l-status/SKILL.md",
)
