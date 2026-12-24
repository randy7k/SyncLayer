# Plan: tarjeta c18, capa de datos del Dashboard (sólo lectura, sin página)

Fecha: 2026-12-24. Rama: `card/s2-c18-dashboard-datos-proyecto`. Requisitos: FR-13 (y NFR-02, NFR-03, NFR-04, NFR-09); criterio AC-21
del PRD. Fuentes leídas como datos: `docs/product/cards/c18-dashboard-datos-proyecto.md`, `c19-dashboard-pagina-escapada.md`,
`c20-dashboard-refresco-una-accion.md`, `docs/product/PRD.md` (FR-13, NFR-03, NFR-09), `CLAUDE.md` (bullets de c02, c03 y c05),
`tools/sl_cli.py`, `tools/sl_product.py`, `tools/sl_board.py`, `tests/test_sl_sprint.py`, `tests/test_sl_sprint_move.py`,
`tests/test_sl_prd.py`, `tests/test_sl_cli.py` y los planes de c02 y c04. El mapa previo que pasó la sesión principal se contrastó
con el código; lo que no se pudo contrastar va en la sección 9. Este plan NO cambia nada bajo `docs/product/` (un diff de una rama
`card/` que toque esa carpeta es un hallazgo Important y bloquea el paso a done).

## 0. Decisiones que necesita el propietario (antes de empezar T1)

Cada una con la recomendada primero. Detalle y consecuencias en la sección 4.

| Id | Pregunta | Recomendada | Alternativas |
|---|---|---|---|
| D1 | Cómo vive el Dashboard (lo exige la tarjeta; c19 y c20 la siguen) | (a) página estática generada en `.synclayer/` | (b) servida por la UI local (`tools/ui_server.py`); (c) las dos |
| D2 | Tokens medidos, puntos terminados y días usados: `sprint` no los imprime hoy | (a) `sprint` sin argumento gana tres líneas, sólo con sprint abierto | (b) la salida de `sprint` no cambia y esas cifras se atan por comportamiento |
| D3 | Qué son los «días usados» | (a) días completos transcurridos desde `started` (vencido si usados >= tope, igual que la barrera) | (b) día en curso (transcurridos + 1); (c) días naturales UTC |
| D4 | Qué se entrega con `product.json` ausente o inválido | (a) estado marcado, mensaje fijo, línea del tablero, estado del PRD y número de archivos de tarjeta legibles; sin grupos ni cifras | (b) además las tarjetas por su línea espejo `status:` |
| D5 | Mensaje fijo: uno o dos | (a) dos motivos (`absent`, `invalid`), cada uno con su texto fijo; los dos marcan inválido | (b) un solo texto para los dos casos |
| D6 | Registros de sprint (`docs/product/sprints/s<N>.md`) | (a) sólo si el registro existe (presente o ausente), nunca su contenido | (b) no se miran; (c) se entrega la sección Review |
| D7 | Tarjetas canceladas (FR-13 no las nombra) | (a) sólo un recuento aparte, fuera de los cuatro grupos | (b) dentro de «lo que ya se hizo»; (c) no salen |
| D8 | Tarjetas nuevas sin admitir | (a) recuento y lista aparte dentro de «lo que se va a hacer», marcadas `nueva` | (b) sólo el recuento; (c) no salen |
| D9 | PRD ilegible o inválido con `product.json` válido | (a) se entrega todo con el aviso `prd: invalid`; no hay problemas de requisito | (b) se trata como estado inválido entero |
| D10 | Cómo se expone la acción única (es de c20; se anota aquí porque pesa en el tamaño de c20) | (a) lo decide el plan de c20; preferencia: subcomando nuevo `dashboard` con su skill | (b) forma de un subcomando existente, sin skill nueva |

**Decisiones del propietario (2026-12-24).** D1: (a) página estática generada en `.synclayer/` (c19 y c20 la siguen). D2: (a) tres
líneas nuevas en `sprint` (sólo con sprint abierto). D3: días completos transcurridos. D4 a D9: las opciones recomendadas del
plan. D10 sigue abierta (es de c20). Este archivo del plan NO está versionado: debe commitearse junto con la rama
`card/s2-c18-dashboard-datos-proyecto`.

## 1. Objetivo y fuera de alcance

**Objetivo.** Una capa de datos de sólo lectura que arma, sólo desde `docs/product/`, un único diccionario con: los cuatro grupos
(en curso; hecho: tarjetas terminadas, sprints cerrados y releases; por hacer: backlog y siguientes tarjetas; planificado: sprint en
planificación y sus tarjetas), el estado del sprint abierto (tokens medidos y presupuesto, puntos comprometidos y terminados, días
usados y tope, tarjetas por columna, problemas), la línea del tablero (configurado o sin configurar) y la marca de estado inválido.
Dos piezas: un módulo puro `tools/sl_dash.py` y un lector fino dentro de `tools/sl_cli.py` que reutiliza los cálculos existentes.
Sin página, sin subcomando y sin skill (c19 y c20).

Los seis criterios de la tarjeta:

1. Prueba que compara las cifras de la capa con las que imprime `sl_cli` en `sprint`, `sprint next` y `backlog`.
2. Sin sprint abierto dice que no hay sprint en curso y sigue entregando lo hecho, el backlog y lo planificado.
3. Sin `product.json` o con uno inválido no lanza, devuelve el mensaje fijo, marca inválido y no modifica ningún archivo.
4. `board.json` válido da configurado, sin él sin configurar; nunca lee las variables de credenciales ni importa el cliente de Trello.
5. Prueba con hook de eventos del intérprete: no escribe, no abre conexión, no lanza procesos.
6. Este plan registra la decisión entre página generada y UI local con su justificación (sección 3.1 y D1).

**Fuera de alcance.** La página y su escapado (c19). La orden de usuario, la escritura en `.synclayer/`, la skill, el lanzador y la
documentación de usuario del Dashboard (c20). Medir tokens (la cifra es `measured_tokens` tal cual). Leer Trello. Reparar un estado
inválido. Cambiar `product.json`, tarjetas, registros o el esquema. Cambiar `synclayer/launcher.py`, skills o el manifiesto.

## 2. Supuestos

- S1. Sin subcomando nuevo en c18: `sl_cli.COMMANDS` y `launcher.SUBCOMMANDS` siguen en doce, ningún archivo gestionado cambia y
  `python -B tools/build_manifest.py --check` debe salir 0 al final. Las pruebas llaman al lector en proceso.
- S2. El lector recibe la raíz del proyecto ya resuelta (en c20 saldrá de `_resolve_project(args.cwd, target)`); en las pruebas es
  un proyecto temporal. El lector no llama a `_resolve_project`, no lee `--cwd` ni el entorno.
- S3. El reloj es un parámetro (`now`, texto `AAAA-MM-DDTHH:MM:SSZ`); el lector usa `_utc_now()` sólo si no se le pasa. El módulo
  puro nunca lee el reloj.
- S4. Los títulos salen SIN sanear en el diccionario (patrón de `sl_board.preview_rows`): escaparlos es de c19. El diccionario
  nunca lleva descripción, criterios, cuerpo del PRD, rutas absolutas, ni el id de la lista de Trello.
- S5. Como mucho un sprint sin cerrar (`planning` u `open`; lo garantiza `validate_state`): «en curso» y «planificado» no coexisten;
  la prueba del criterio 1 usa dos proyectos de prueba (uno con sprint abierto, otro en planificación), ambos con sprints cerrados
  y releases.
- S6. Con sprint abierto, presupuesto y tope salen del sprint (`live["budget_tokens"]`, `live["cap_days"]`), que es lo que usa la
  barrera de `move doing`; `sprint` imprime los de `config`. Son iguales por construcción (`sl_product._set` y `_start` los copian);
  la prueba de comparación lo comprueba y, si un estado editado a mano los separa, la capa entrega los del sprint.
- S7. Las líneas del archivo citadas (por ejemplo `_sprint_next`, 5408 a 5468) son las del HEAD `8cdcb39`; el implementador las
  localiza por nombre de función, no por número.

## 3. Diseño

### 3.1 Decisión: página generada en `.synclayer/` frente a UI local (criterio 6)

| | A. Página estática generada en `<proyecto>/.synclayer/` | B. Servida por la UI local (`tools/ui_server.py`) |
|---|---|---|
| Refresco con una acción (c20) | Una orden regenera el archivo; el navegador lo recarga | F5 pierde el token (`#t=` se quita de la barra y vive en memoria: la página muestra `no_token`); haría falta un botón propio dentro de la página o cambiar el modelo del token |
| Proceso | Ninguno en marcha; la orden termina | Un servidor vivo que el usuario arranca a mano desde el clon (`python -B tools/ui_server.py`); no se instala ni pasa por el lanzador |
| Red (FR-13, NFR-02) | Ninguna, ni local | Sólo `127.0.0.1` (no cuenta como fuera de la máquina), pero abre un puerto y añade una ruta de API con datos del producto |
| Texto de terceros (c19) | Escapado al generar; página sin ningún script: nada que interpretar | `textContent` y CSP por cabecera (más fuerte), pero con JavaScript y más superficie (ruta nueva en `API_ROUTES`, `app.js`, pruebas estáticas de la Fase 7) |
| Escritura | Un archivo propio en la carpeta ignorada, con la escritura endurecida de `release notes` (`ui_config.write_data_file`, marcador, `.gitignore` `exacto`) | Ninguna |
| Dependencias de código | `sl_cli` llama al módulo puro; sin ciclos | `ui_server` necesitaría los cálculos de `sl_cli`, y `sl_cli` ya importa `ui_server`: ciclo de importación, o mover todos los cálculos fuera de `sl_cli` (rompe las pruebas que mutan su texto, ver 3.3) |
| Proyecto | La raíz que resuelve el lanzador (`--cwd`) | `--project-dir` de la UI es opcional y hoy sólo sirve al reporte de uso; `--target` es la carpeta de configuración |
| Dato viejo | La página puede quedar desfasada: lleva la hora de generación | Siempre al día |
| Tamaño de c19 y c20 | c19: una función pura que devuelve HTML. c20: una orden y una escritura | c19: paneles en `app.js` más pruebas estáticas. c20: ruta, manejador, token y recarga |

**Elegida: A (página generada), sujeta a D1.** Justificación para este proyecto: (1) el refresco con una sola acción es directo con
una orden y choca con el modelo de token de la UI local; (2) la UI local no se instala y exige un proceso vivo, mientras que todo el
flujo de producto ya corre por el lanzador y las skills; (3) evita el ciclo `ui_server` a `sl_cli` y deja intactas las garantías de
la Fase 7 (tabla cerrada de rutas, ningún cuerpo con rutas); (4) menos superficie: sin puerto, sin JavaScript, sin API nueva;
(5) la única escritura reutiliza un patrón ya revisado. Coste aceptado: la página puede estar desfasada (se dice en la página con
la hora de generación) y, abierta como archivo local, no tiene cabeceras de seguridad: toda la defensa es el escapado y la ausencia
de scripts (c19, con revisión de seguridad).

Consecuencias para c19 y c20 (las fijan sus planes; aquí sólo se anotan): c19 es una función pura `datos -> texto HTML`, sin
scripts; como no admite estilos en línea, el estilo va en un segundo archivo generado junto a la página o no hay estilo. c20 escribe
sólo dentro de `.synclayer/` con marcador propio y `_gitignore_state(root) == "exacto"`, igual que `_release_notes_write`.
La opción C (las dos) duplica c19 y c20 y no se recomienda.

### 3.2 Reparto de responsabilidades

- `tools/sl_dash.py` (nuevo, puro; patrón de `tools/sl_board.py`): recibe datos ya en memoria y devuelve el diccionario. Sólo
  importa `datetime` y `sl_product` (lista cerrada de atributos: `STATES`, `valid_key`, `VERSION_RE`,
  `MEASURE_MAX`, `points_done`, `TIMESTAMP_RE`). No importa `os`, `io`, `sys`, `socket`, `http`, `urllib`, `subprocess`, `shutil`, `ctypes`,
  `sl_cli`, `sl_trello`, `sl_boardmap` ni nada de `tests/`. ASCII, sin CR.
- Lector fino en `tools/sl_cli.py`: `_dash_load(root)` (lectura tolerante) y `_dash_collect(root, now=None)` (llama a los cálculos
  existentes y a `sl_dash.build`). No imprime, no escribe, no lanza procesos, no abre red, no importa `sl_trello`.
- `sl_dash` entra en el bloque de carga de `sl_cli` (junto a `sl_product`, `sl_board`, `sl_boardmap`): si falta, todos los
  subcomandos fallan con `MSG_LOAD` (patrón vigente). Las dos listas de módulos de `MainRobustness` de `tests/test_sl_cli.py`
  (hoy `"ui_jobs.py", "ui_server.py", "sl_product.py", "sl_board.py", "sl_boardmap.py"`) suman `sl_dash.py`.

Opciones consideradas para el lector: (i) dentro de `sl_cli` (elegida: los cálculos a reutilizar viven ahí y no se pueden sacar sin
romper pruebas, ver 3.3); (ii) módulo aparte que importa `sl_cli` (arrastra todo `sl_cli`, sin ganancia); (iii) mover los cálculos a
un módulo neutro (lo más limpio, pero rompe los mutantes de texto y los verificadores por nombre: descartada para esta tarjeta).

### 3.3 Reutilización exacta (requisito: no duplicar los cálculos)

Hallazgo que condiciona el diseño: las pruebas mutan el TEXTO de `sl_cli.py` y localizan funciones por nombre. Ejemplos
comprobados: `MoveNextMutants` de `tests/test_sl_sprint_move.py` reemplaza las cadenas
`_sprint_budget_used(state, live) >= live["budget_tokens"]`, `return live["measured_tokens"] or 0`,
`return datetime.datetime.strptime(now, fmt) >= deadline` y la línea
`if all(dep in an["entries"] and an["entries"][dep]["state"] == "done" for dep in an["valid"][key]["dependencies"]):`;
`SPRINT_FUNCS` de `tests/test_sl_sprint.py` enumera las funciones de `sprint` para su verificador estático; `SP_ALLOWED` de
`tests/test_sl_prd.py` es la lista cerrada de atributos de `sl_product` que `sl_cli` puede usar. Por eso ningún cálculo sale de
`sl_cli.py`; lo que se extrae se mueve DENTRO del mismo archivo, con las líneas tal cual.

Se llaman sin tocar: `_backlog_analyze`, `_sprint_live`, `_sprint_budget_used`, `_sprint_cap_expired`, `_sprint_velocity`
(`sl_product.velocity`), `_board_check_read`, `_board_number`, `_utc_now`, y de `sl_product`: `read_area_file`, `list_area`,
`parse_state`, `parse_prd`, `canonical_sha256`, `prd_status`, `parse_card`.

Se extraen (mismo comportamiento y misma salida; cada una con su prueba de regresión):

| Id | Función nueva | De dónde sale | Quién la usa después |
|---|---|---|---|
| E1 | `sl_product.points_done(state, n)` (pura: suma `entry["points"] or 0` de las tarjetas `done` con `sprint == n`) | el bucle de `sl_product._close` | `_close` (asigna `live["points_done"] = points_done(state, live["n"])` antes del bucle de arrastre), `sl_dash` y, con D2 = a, `_sprint_status` |
| E2 | `sl_cli._cards_load(root)` (devuelve `(recs, ignored)`; deja pasar el `ProductError` de `list_area`) | el bloque de tarjetas de `_backlog_load` | `_backlog_load` (captura e imprime como hoy) y `_dash_load` (captura y marca) |
| E3 | `sl_cli._sprint_pick(live, an)` (devuelve `(clave, etiqueta)` con etiqueta `En curso`, `Tarjeta` o `None`) | la selección de `_sprint_next` (de `running = sorted(...)` a `pick, label = min(ready)[2], "Tarjeta"`); la comprobación de bloqueo de la tarjeta en curso se queda en `_sprint_next` | `_sprint_next` y `_dash_collect` |
| E4 | `sl_cli._board_sorted(an, keys=None)` (lista de `(clave, columna)` en el orden columna, prioridad, clave) | la clave de orden de `_board_rows` | `_board_rows` (formatea a partir de ella) y `_dash_collect` |
| E5 | `sl_cli._board_configured(root)` (verdadero si `_board_check_read(root, BOARD_FILE_REL, sl_boardmap.parse_board)[0] == "ok"`) | `_sprint_board_line` | `_sprint_board_line` y `_dash_collect` |

Cálculos nuevos, sin función previa (van en `sl_dash`, puros, y se atan por prueba a lo existente):

- `days_used(started, now)`: según D3. Se ata a `_sprint_cap_expired`: para un corpus de instantes, `days_used >= cap_days` si y
  sólo si `_sprint_cap_expired` es verdadero; texto que no se entiende o desbordamiento dan `None` (como aquella).
- `column_counts(...)`: tarjetas del sprint por columna (`todo`, `doing`, `done`), contadas sobre la salida de E4.

Comprobado antes de planear: ninguna prueba contiene las cadenas `running = sorted`, `ready.append`,
`list_area(root, CARDS_SUB)`, `BOARD_COLUMNS.index`, `rows.sort(key=lambda item`, `done_points` (como mutante) ni
`_sprint_board_line`. El implementador lo vuelve a comprobar con una búsqueda antes de cada extracción y, si una prueba fija el
texto que se mueve, lo dice y la ajusta en el mismo cambio.

### 3.4 Interfaz (exacta)

```python
# tools/sl_dash.py
STATE_STATUSES = ("ok", "absent", "invalid", "internal")
PRD_STATUSES = ("ok", "absent", "invalid")
APPROVAL_STATUSES = ("draft", "approved", "changed")
CARDS_STATUSES = ("ok", "absent", "unreadable")
BOARD_STATUSES = ("configured", "not_configured")
MESSAGES = {"absent": "<texto fijo>", "invalid": "<texto fijo>", "internal": "<texto fijo>"}   # sin datos del archivo
MSG_CARDS_UNREADABLE = "la carpeta de tarjetas no se pudo leer"
MSG_NO_SPRINT = "no hay sprint en curso"
MSG_TOKENS_STALE = "la cifra es la ultima medida guardada y puede estar desfasada"
TOP_KEYS = ("valid", "state_status", "message", "prd", "prd_approval", "board", "generated", "sprint", "doing", "done",
            "upcoming", "planned", "problems", "counts")
SPRINT_KEYS = ("n", "tokens_spent", "measured", "tokens_note", "budget_tokens", "points_committed", "points_done", "days_used",
               "cap_days", "cap_expired", "integration_branch_set", "cards_total", "columns")
PLANNED_KEYS = ("n", "cards", "points_estimated", "cards_total")
CARD_KEYS = ("key", "title", "state", "points", "estimate", "priority", "blocked")
COUNT_KEYS = ("card_files", "cards_status", "admitted", "backlog", "todo", "doing", "done", "cancelled", "new", "blocked",
              "problems", "sprint_message")
FIGURE_KEYS = ("tokens_spent", "measured", "cap_expired", "next", "new", "records")
NEXT_KEYS = ("key", "label", "title", "blocked")

class DashError(ValueError): ...          # reason de lista cerrada, mensaje fijo; solo ante datos con forma inesperada

def valid_instant(text): ...              # solo AAAA-MM-DDTHH:MM:SSZ, ASCII y con relleno (usa sl_product.TIMESTAMP_RE)
def days_used(started, now): ...          # dias completos transcurridos (D3); entero >= 0 o None
def build(state_status, state, prd_status, cards, order, problems, blocked, cancel_blocked, figures, board, now, card_files,
          prd_approval=None, cards_status="ok"): ...
```

- `cards`: clave -> dict de la tarjeta analizada (sólo se toman `title`, `estimate`, `priority`). `order`: salida de E4.
  `problems`: textos fijos de `an["problems"]` (ya sin contenido de archivos). `blocked`: claves con algún problema (el
  «BLOQUEADA» de `backlog`); `cancel_blocked`: claves con un problema de archivo o de divergencia (lo único que detiene a
  `sprint next`). `figures`: `{"tokens_spent", "measured", "cap_expired", "next", "new", "records"}` calculadas por el lector
  con las funciones de 3.3 (`next` es la pareja de E3). `board`: uno de `BOARD_STATUSES`. `card_files`: `len(recs)` de
  `_cards_load` (todo archivo de tarjeta con nombre de forma cerrada, válido o no; los ignorados no cuentan), igual en todos los
  modos y sin analizar nada. `prd_approval`: `None` o `draft|approved|changed` (de `sl_product.prd_status`; sólo con `prd` ok).
  `cards_status`: `ok|absent|unreadable` (la carpeta de tarjetas).
- `build` devuelve un dict con EXACTAMENTE `TOP_KEYS`. `valid` NO significa PRD aprobado, tarjetas legibles ni ausencia de
  problemas: para eso están `prd_approval`, `counts.cards_status` y `problems`. `sprint` es `None` sin sprint abierto y entonces
  `counts.sprint_message` es `MSG_NO_SPRINT` (con sprint abierto es `None`). `sprint` suma `measured` (verdadero si hubo alguna
  medida; falso = «sin medir», un `tokens_spent` 0 no lo dice), `integration_branch_set` y `cards_total` (las tarjetas de
  `product.json` con `sprint == n`, también las de archivo roto). `done` = `{"cards": [...], "sprints": [...], "releases": [...]}`;
  cada sprint cerrado sólo con `n`, `started`, `closed`, `points_committed`, `points_done`, `budget_tokens`, `measured_tokens` y,
  con D6 = a, `record` (bool: sólo significa que existe una entrada con ese nombre, puede ser una carpeta); cada release con
  `version`, `date` y las claves de sus tarjetas (de `state["releases"]`, sin leer `HISTORY.md`). `upcoming` =
  `{"backlog": [...], "next": {key, label, title, blocked} o None, "todo": [...], "new": [...]}`. `planned` = `None` o
  `{"n", "cards", "points_estimated", "cards_total"}`.
- `upcoming["next"]["blocked"]` es verdadero cuando `sprint next` se detiene: la rama de integración no está fijada, o la etiqueta
  es `En curso` y su clave no está entre las tarjetas válidas (`title` es `None`) o está en `cancel_blocked`. Con la rama fijada,
  una `Tarjeta` nunca está bloqueada y una `En curso` con sólo un problema de contenido tampoco. `next` es `None` y significa
  «Sin tarjetas listas» SÓLO con `cards_status == "ok"` y la rama fijada; sin sprint abierto `next` debe ser `None` o `(None, None)`: otra
  cosa es `DashError`.
- Con `state_status` distinto de `ok` (`absent`, `invalid` o `internal`): `valid` es falso, `message` es `MESSAGES[state_status]`,
  `sprint` y `planned` son `None`, los grupos van vacíos y sólo se entregan `prd`, `prd_approval`, `board`, `generated` y los
  `counts` que no dependen del estado (`card_files`, `cards_status`). Con `internal` (fallo de la herramienta, no del archivo)
  ningún campo de `counts`, `prd` ni `board` es fiable. `build` no lanza por un estado ausente o inválido: sólo `DashError` si el
  llamador le pasa datos con forma inesperada, y el lector la convierte en estado `internal`.
- `tokens_spent` es `_sprint_budget_used(state, live)` tal cual; `tokens_note` es siempre `MSG_TOKENS_STALE`.
- `valid_instant` y `days_used` aceptan sólo `AAAA-MM-DDTHH:MM:SSZ` en ASCII y con relleno; un reloj anterior al inicio da 0.
  Diferencia declarada con `_sprint_cap_expired` (que da `None` si inicio más tope desborda la fecha máxima): `days_used` no
  tiene tope y no desborda.

```python
# tools/sl_cli.py
def _dash_load(root): ...                 # nunca lanza por el contenido; devuelve info + estados; no imprime
def _dash_collect(root, now=None): ...    # devuelve el dict de sl_dash.build; no imprime, no escribe
```

### 3.5 Tolerancia (NFR-09)

`_prd_load` y `_backlog_load` devuelven `None` e imprimen por stderr ante un PRD o un `product.json` ilegible o inválido: el
Dashboard no puede usarlos tal cual. `_dash_load` lee con las mismas primitivas de `sl_product` y captura cada `ProductError` por
separado, sin imprimir: PRD (`ok`, `absent`, `invalid`), estado (`ok`, `absent`, `invalid`) y tarjetas (`cards_status`: `ok`,
`absent` o `unreadable` si `_cards_load` falla con `ProductError`; entonces `card_files` es 0). Con el estado `ok` arma el `info`
con la misma forma que `_prd_load` (`prd`, `sha`, `state`, `state_etag`, `status`, `recs`, `ignored`) y llama a
`_backlog_analyze(info)`. Con el PRD `invalid`, `prd` va a `None` y `status` a `None` (D9 = a). Con el estado `absent` o `invalid`
no llama al análisis (con `state` en `None` el análisis daría todas las tarjetas como `nueva`, que no es un dato validado). Con
las tarjetas `unreadable` `_backlog_analyze` SÍ corre (también sobre los archivos faltantes), pero `_dash_collect` descarta los
problemas con clave de tarjeta: los problemas entregados son `MSG_CARDS_UNREADABLE` más los que no llevan clave (los del PRD). Un error no previsto dentro del lector (`_dash_load` y el armado de `_dash_collect`, `DashError`
incluido) se captura por clase amplia y da `internal` (fallo de la herramienta, no del archivo), sin eco del mensaje de la
excepción (NFR-03: sin eco de datos). Un `now` mal formado da `internal` y `generated` con el reloj. Nunca repara, nunca
escribe. Estado de la entrega: T1 a T5 hechas; el lector no tiene subcomando, skill ni archivo gestionado todavía (llegan con
c20).

### 3.6 Tablero

Sólo E5: `configured` si `board.json` se lee y analiza, `not_configured` en cualquier otro caso (ausente, ilegible, inválido): la
misma regla que la línea `Tablero:` de `sprint`. `sl_dash` no importa `sl_boardmap`; el lector no nombra `_board_credentials`,
`_board_engine`, `BOARD_ENV_NAMES` ni `sl_trello`. El id de la lista no sale del lector.

### 3.7 Efectos

- Datos: ninguno; sin migración ni cambio de esquema.
- Interfaz pública: ninguna forma nueva. Con D2 = a, tres líneas nuevas en `sprint` sin argumento (sólo con sprint abierto).
- Rendimiento: una lectura del área más por invocación; lineal en tarjetas.
- Seguridad: sólo lectura de datos del repositorio, posiblemente de terceros; sin secretos, sin red. Los títulos salen sin sanear
  hacia c19, que debe escaparlos.

## 4. Decisiones del propietario (detalle)

**D1. Página generada o UI local.** Ver 3.1. (a) página en `.synclayer/`, recomendada. (b) UI local: siempre al día y con
cabeceras de seguridad, pero proceso vivo, recarga que pierde el token, ciclo de importación y más superficie. (c) las dos:
duplica c19 y c20.

**D2. Cifras que `sprint` no imprime.** El criterio 1 pide comparar con lo que imprime `sl_cli`. Hoy `sprint` imprime presupuesto,
tope, puntos comprometidos y las tarjetas; los puntos terminados sólo salen en la vista previa de `sprint close`, los tokens medidos
sólo en `sprint measure` (que escribe) y los días usados en ningún sitio.
- (a) `sprint` sin argumento gana `Tokens medidos en el sprint: N`, `Puntos terminados: N` y `Dias usados: N` (sólo con sprint
  abierto), calculadas con las mismas funciones que la capa. Recomendada: el criterio se cumple al pie de la letra y el usuario ve
  las mismas cifras en los dos sitios. Consecuencia: cambia la salida de un comando existente; `sprint` pasa a leer el reloj; hay
  que correr las pruebas de `sprint` y de las skills (T4).
- (b) La salida no cambia. La prueba compara lo que sí se imprime y ata el resto por comportamiento: puntos terminados contra la
  vista previa de `sprint close`, tokens contra la línea `Medido:` de `sprint measure` y contra la barrera de `move doing`, días
  contra `_sprint_cap_expired`. Consecuencia: el criterio 1 se cumple por interpretación; T4 desaparece.

**D3. Días usados.** (a) días completos transcurridos, `floor((now - started) / 1 día)`: el sprint vence justo cuando usados es
igual al tope, la misma frontera que `_sprint_cap_expired` (`>=`). Recomendada. (b) día en curso (el anterior más 1): más natural al
leer («día 3 de 5»), pero el vencimiento cae en usados = tope + 1. (c) días naturales UTC: no coincide con la barrera.

**D4. Estado inválido: qué se entrega.** (a) sólo lo que no depende del estado. Recomendada: «sólo lo que pudo validar». (b) añadir
las tarjetas según su línea `status:`: es un espejo sin contrastar con `product.json`; mostraría como cierto algo sin validar.

**D5. Uno o dos mensajes.** (a) dos motivos con texto fijo cada uno (ausente dice que aún no hay estado; inválido dice que no se
pudo validar y que no se repara). Recomendada: el usuario sabe qué hacer. (b) un texto único: más simple, menos útil.

**D6. Registros de sprint.** (a) sólo presencia del archivo `sprints/s<N>.md` por sprint cerrado (un `list_area` más). Recomendada:
la tarjeta nombra los registros como fuente, y su sección Review es texto libre. (b) no mirarlos: las cifras ya están en
`product.json`. (c) entregar Review: más texto de terceros para c19 y un analizador nuevo; fuera del tamaño de la tarjeta.

**D7. Canceladas.** (a) recuento aparte (`counts["cancelled"]`). Recomendada. (b) en «hecho»: confunde terminado con cancelado.
(c) ocultarlas: el total dejaría de cuadrar con `Tarjetas: N admitidas` de `backlog`.

**D8. Nuevas sin admitir.** (a) lista y recuento aparte en «por hacer», marcadas `nueva`: cuadra con las filas `nueva` de
`backlog`. Recomendada. (b) sólo el recuento. (c) ocultarlas.

**D9. PRD inválido con estado válido.** (a) entregar con aviso. Recomendada: NFR-09 habla de estado «incompleto». Consecuencia:
`backlog` y `sprint` salen con 1 en ese caso y no hay salida con la que comparar; los problemas de requisito no se calculan.
(b) tratarlo como inválido entero: más simple, menos útil.

**D10. Exposición de la acción (c20).** Un subcomando nuevo con skill sube conteos (trece subcomandos, catorce comandos,
veintiocho skills, 41 gestionados) y toca las pruebas de documentación de las fases 8, 10, 13A, 13B y c05; una forma de un
subcomando existente no. El criterio de c20 que nombra `build_commands.py --check` sugiere skill nueva. No bloquea c18.

## 5. Tareas

Un solo agente que escribe a la vez; orden T1, T2, T3, T4, T5, (T6 en paralelo con T7), T8, T9. T1 y T3 tocan archivos disjuntos
y podrían ir en paralelo en worktrees separados; no se recomienda (ahorro pequeño). Regla común: cada tarea empieza por sus pruebas
en rojo; nunca se corre la suite completa ni `tests.test_sl_cli` entero (unos 10 minutos): sólo los comandos listados, en serie.

### Fase 1: piezas puras

**T1. `sl_product.points_done` (E1).**
- Objetivo: una sola fuente para los puntos terminados de un sprint.
- Archivos: `tools/sl_product.py`, `tests/test_sl_product.py`, `tests/product_ref.py` (sólo si la referencia independiente calcula
  `points_done`; se actualiza en paralelo).
- Pruebas primero: `points_done` con tarjetas `done` del sprint, de otro sprint, con `points` `None` y sin tarjetas; regresión:
  `next_state(..., "close")` deja el mismo `points_done` que antes sobre el corpus existente; pureza (la función no modifica el
  estado); mutante ejecutado (contar también `doing`) que debe fallar.
- Verificación: `python -B -m unittest tests.test_sl_product`, `python -B -m unittest tests.test_sl_sprint`.
- Aceptación: los dos OK; `serialize_state` de un cierre es byte a byte igual que antes.
- Dependencias: ninguna. Seguridad: no.

**T2. Módulo `tools/sl_dash.py` y sus pruebas.**
- Objetivo: `days_used` y `build` de 3.4, puros.
- Archivos: crear `tools/sl_dash.py` y `tests/test_sl_dash.py` (ASCII, sin nombres de agente). Modificar `tests/test_rename.py`
  (`PARAMETRIZED` suma `test_sl_dash.py`) y `tests/test_ui_static.py` (`NoHiddenChars`: `tools/sl_dash.py` y
  `tests/test_sl_dash.py`).
- Pruebas primero (clases): `Shape` (claves exactas `TOP_KEYS`, `SPRINT_KEYS`, `CARD_KEYS`); `Groups` (en curso, hecho con sprints
  y releases, por hacer, planificado; orden el de `order`); `Sprint` (columnas, puntos, tokens con su nota, tope y presupuesto
  `None`); `NoSprint` (criterio 2 a nivel módulo: `sprint` `None`, `MSG_NO_SPRINT`, los demás grupos presentes); `Invalid`
  (criterio 3 a nivel módulo: `absent` e `invalid` no lanzan, `valid` falso, mensaje exacto, grupos vacíos); `Days` (D3: fronteras,
  texto inválido y desbordamiento dan `None`); `Marker` (un marcador único en descripción, criterios, slug, rama y requisito de las
  tarjetas de entrada no aparece en `repr` de la salida); `Untouched` (los argumentos no cambian: copia profunda antes y después);
  `Errors` (`DashError` con motivo de lista cerrada y mensaje sin datos); `Purity` (criterio 5 a nivel módulo: subproceso
  `python -I -B`, `sys.addaudithook` armado tras importar, `WATCH` con `open`, `os.`, `socket.`, `urllib.`, `http.client.`,
  `subprocess.`, `shutil.`, `ctypes.` e `import`; `events == []`; controles negativos con mutantes que abren un archivo, un socket
  y un proceso); `Static` (verificador AST con mutantes EJECUTADOS: importaciones sólo `datetime` y `sl_product`, atributos de
  `sl_product` de la lista cerrada de 3.2, sin `open`, `exec`, `eval`, `__import__`, `getattr` con texto ni `globals`; y que el
  texto no contiene `sl_trello`, `environ` ni `getenv`).
- Verificación: `python -B -m unittest tests.test_sl_dash`, `python -B -m unittest tests.test_rename`,
  `python -B -m unittest tests.test_ui_static.NoHiddenChars`.
- Aceptación: los tres OK; `tools/sl_dash.py` es ASCII y sin CR; cada mutante hace fallar su verificador por el motivo esperado.
- Dependencias: T1; D3 a D8. Seguridad: no (sin E/S).

### Fase 2: `sl_cli`

**T3. Extracciones sin cambio de comportamiento (E2 a E5).**
- Objetivo: aislar carga de tarjetas, selección de la siguiente tarjeta, orden del tablero y «tablero configurado».
- Archivos: `tools/sl_cli.py`; `tests/test_sl_sprint.py` (`SPRINT_FUNCS` suma `_sprint_pick` y, si aplica, `_board_configured`);
  pruebas nuevas de regresión en `tests/test_sl_sprint_move.py` (E3), `tests/test_sl_backlog.py` (E2, E4) y `tests/test_sl_sprint.py`
  (E5).
- Pasos: antes de mover nada, buscar en `tests/` cada línea que se va a mover; mover las líneas TAL CUAL (los mutantes de
  `MoveNextMutants` deben seguir encontrando su cadena exactamente una vez); `_sprint_next` conserva su comprobación de bloqueo,
  sus mensajes y sus códigos; `_sprint_next` sigue sin nombrar `_sprint_write`, `_sprint_commit`, `write_area_file` ni
  `next_state`.
- Pruebas primero: salida de `backlog`, `sprint` y `sprint next` idéntica antes y después sobre los proyectos de prueba existentes
  (las pruebas actuales ya la fijan; se añaden casos directos de `_sprint_pick`: una `doing`, varias `todo` con prioridades, una
  dependencia sin terminar, una bloqueada, ninguna lista); `_cards_load` deja pasar el error de `list_area` y `_backlog_load`
  imprime lo mismo que hoy.
- Verificación: `python -B -m unittest tests.test_sl_backlog`, `python -B -m unittest tests.test_sl_sprint`,
  `python -B -m unittest tests.test_sl_sprint_move`, `python -B -m unittest tests.test_sl_measure`,
  `python -B -m unittest tests.test_sl_prd`, `python -B -m unittest tests.test_sl_board_cli`,
  `python -B -m unittest tests.test_sl_board_cmd`, `python -B -m unittest tests.test_sl_release`,
  `python -B -m unittest tests.test_sl_cli.ModuleContract tests.test_sl_cli.MainRobustness`.
- Aceptación: todos OK sin relajar ninguna lista cerrada; `git diff` de `tools/sl_cli.py` no cambia ningún texto `MSG_*`.
- Dependencias: ninguna de código (puede ir antes de T2). Seguridad: no.

**T4. Tres líneas en `sprint` sin argumento (sólo con D2 = a; con D2 = b se omite).**
- Objetivo: `Tokens medidos en el sprint: N`, `Puntos terminados: N` y `Dias usados: N` (o un texto fijo si el reloj no se puede
  calcular), sólo con sprint abierto, tras `Puntos comprometidos:`.
- Archivos: `tools/sl_cli.py` (`_sprint_status`; import de `sl_dash` en el bloque de carga; mensajes `MSG_SPRINT_*` nuevos, sin
  imperativos ni la palabra `git`), `tests/test_sl_prd.py` (`SP_ALLOWED` suma `points_done`), `tests/test_sl_cli.py` (las dos
  listas de módulos de `MainRobustness` suman `sl_dash.py`), `tests/test_sl_sprint.py` (pruebas nuevas y ajuste de las que fijen
  la salida exacta).
- Pruebas primero: las tres líneas con sprint abierto y reloj sustituido; ausentes en planificación y sin sprint; `sprint` sigue
  sin escribir (hook existente); frontera de D3.
- Verificación: `python -B -m unittest tests.test_sl_sprint`, `python -B -m unittest tests.test_sl_sprint_move`,
  `python -B -m unittest tests.test_sl_prd`, `python -B -m unittest tests.test_commands`,
  `python -B -m unittest tests.test_sl_launcher`,
  `python -B -m unittest tests.test_sl_cli.ModuleContract tests.test_sl_cli.MainRobustness`,
  `python -B tools/build_commands.py --check`.
- Aceptación: todos OK; las skills generadas no cambian (`--check` sale 0).
- Dependencias: T1, T2, T3; D2, D3. Seguridad: no.

**T5. Lector `_dash_load` y `_dash_collect`, y las pruebas de aceptación.**
- Objetivo: la capa completa de 3.4 a 3.6.
- Archivos: `tools/sl_cli.py` (las dos funciones; si T4 se omitió, también el import de `sl_dash`, `SP_ALLOWED` y
  `MainRobustness` de T4); crear `tests/test_sl_dash_data.py` (en `PARAMETRIZED` y en `NoHiddenChars`).
- Pruebas primero (clases; proyectos temporales con las bases de `tests/test_sl_sprint.py` y `tests/product_ref.py`):
  - `FiguresMatch` (criterio 1): proyecto A (sprint abierto, sprints cerrados, releases, tarjetas en todas las columnas, una con
    problema) y proyecto B (sprint en planificación, sprints cerrados, releases). Se ejecuta `sl_cli` de verdad y se comparan con
    `_dash_collect`: presupuesto y tope (`Presupuesto de tokens:`, `Tope de dias:`), puntos comprometidos, tarjetas por columna
    (contando las filas `| ` de `sprint` por su columna), tarjetas del backlog y nuevas (filas de `backlog`, en el mismo orden),
    siguiente tarjeta (`En curso:` o `Tarjeta:` de `sprint next`, o `Sin tarjetas listas`), problemas (las líneas `Problema:`,
    mismas y en el mismo orden) y, según D2, tokens medidos, puntos terminados y días usados. Control de mutación: una variante
    del lector que cuenta mal una columna o elige otra tarjeta hace fallar la prueba.
  - `NoOpenSprint` (criterio 2): sin sprint y con sprint en planificación; `sprint` es `None`, sale `MSG_NO_SPRINT` y siguen lo
    hecho, el backlog y lo planificado.
  - `InvalidState` (criterio 3): sin `product.json`; con JSON roto; con esquema inválido; con clave repetida; con un enlace si el
    entorno lo permite. No lanza, mensaje fijo exacto, `valid` falso, instantánea del árbol (nombres, tamaños y hashes) igual antes
    y después, nada por stdout ni stderr, y el mensaje no contiene ningún texto del archivo roto (marcador).
  - `Board` (criterio 4): `board.json` válido da `configured`; ausente, ilegible o inválido dan `not_configured`. Con
    `_board_credentials` y `_board_engine` sustituidos por funciones que fallan y `os.environ` sustituido por un mapeo espía, no se
    pide `SYNCLAYER_TRELLO_KEY` ni `SYNCLAYER_TRELLO_TOKEN`; en un subproceso limpio, `sl_trello` no está en `sys.modules` tras
    armar los datos. Verificador estático: `_dash_load` y `_dash_collect` no nombran `sl_trello`, `_board_credentials`,
    `_board_engine` ni `BOARD_ENV_NAMES` (con mutantes ejecutados).
  - `Audited` (criterio 5): subproceso con `sys.addaudithook` armado tras importar `sl_cli`; se arman los datos de los proyectos A
    y B y de uno inválido; ningún evento de escritura (`open` en modo de escritura, `os.rename`, `os.remove`, `os.mkdir`,
    `os.link`), de red (`socket.connect`, `socket.bind`, `socket.getaddrinfo`, `http.client.connect`) ni de proceso
    (`subprocess.Popen`, `os.system`, `os.startfile`). Controles positivos: variantes que escriben un archivo, conectan a un puerto
    local cerrado y lanzan un proceso deben registrarse.
- Verificación: `python -B -m unittest tests.test_sl_dash_data`, `python -B -m unittest tests.test_sl_dash`,
  `python -B -m unittest tests.test_rename`, `python -B -m unittest tests.test_ui_static.NoHiddenChars`,
  `python -B -m unittest tests.test_sl_prd`,
  `python -B -m unittest tests.test_sl_cli.ModuleContract tests.test_sl_cli.MainRobustness`,
  `python -B tools/build_manifest.py --check`.
- Aceptación: todos OK; `git diff --name-only` no lista nada bajo `docs/product`, `synclayer/`, `skills/` ni `rules/`.
- Dependencias: T2, T3 (y T4 con D2 = a); D4, D5, D9. **Seguridad: sí** (entrada no confiable del repositorio que c19 mostrará).

### Fase 3: revisiones, documentación y cierre

**T6. Revisión de código (`salomon`) de T1 a T5.** Sólo lectura; corre `tests.test_sl_dash` y `tests.test_sl_dash_data`. Mira en
particular que nada se duplicó (3.3) y que las extracciones no cambian salida. Aceptación: sin Critical ni Important abiertos.
Dependencias: T5. En paralelo con T7.

**T7. Revisión de seguridad (`hector`) de T2 y T5.** No ejecuta nada. Mira: que ningún camino lleve cuerpo, criterios, rutas, el
id de la lista ni credenciales al diccionario; que el estado inválido no produzca eco; que el lector no pueda escribir ni abrir
red; qué texto de terceros llega sin sanear a c19. Aceptación: sin Critical, High ni Medium abiertos; los Low se corrigen o se
documentan en T8. Dependencias: T5.

**T8. Documentación (`shakespeare`).**
- Archivos: `CLAUDE.md` (bullet «Sprint s2, tarjeta c18» en «Comportamientos no obvios»: módulo puro, lector, extracciones E1 a
  E5, decisión D1, límites y lo no verificado; con D2 = a, las líneas nuevas de `sprint`), `HISTORY.md` (`[Sin publicar]`),
  `README.md` («Estructura» y «Pruebas»: `tools/sl_dash.py`, `tests/test_sl_dash.py`, `tests/test_sl_dash_data.py`; con D2 = a,
  una línea en «Flujo de producto»; el Dashboard de usuario se documenta en c20) y, si el propietario la quiere, una nota
  `docs/decisiones/2026-12-24-dashboard-pagina-generada.md` con D1. `docs/agentes.md` y `rules/agentes.md` NO cambian.
- Verificación: `python -B -m unittest tests.test_phase8_readme`, `tests.test_phase10_docs`, `tests.test_phase13a_docs`,
  `tests.test_phase13b_docs`, `tests.test_c05_docs`, `tests.test_phase6_docs`, `tests.test_levels` (uno a uno) y
  `python -B tools/build_manifest.py --check`.
- Aceptación: todas OK; ninguna promesa ni porcentaje; ningún «verificado» sobre Claude Code real; el avance de `PLAN.md` y del
  README no cambia (trabajo de sprint).
- Dependencias: T6 y T7 cerrados.

**T9. Revisión final (`salomon`) y cierre.** Diff completo de la rama contra la de integración; comprueba que no toca
`docs/product`. Corre, uno a uno, los módulos de T1 a T5 y T8. Aceptación: sin Critical ni Important; los seis criterios con
evidencia (comando y salida). El merge y `move done` van por `/sl-sprint next` (sesión principal). Dependencias: T8.

## 6. Mapa de criterios de la tarjeta

| Criterio | Tarea | Prueba |
|---|---|---|
| 1. Cifras iguales a las de `sprint`, `sprint next` y `backlog` | T5 (y T4 con D2 = a) | `tests.test_sl_dash_data.FiguresMatch` |
| 2. Sin sprint abierto | T2, T5 | `tests.test_sl_dash.NoSprint`, `tests.test_sl_dash_data.NoOpenSprint` |
| 3. Sin `product.json` o inválido | T2, T5 | `tests.test_sl_dash.Invalid`, `tests.test_sl_dash_data.InvalidState` |
| 4. Tablero y Trello | T5 | `tests.test_sl_dash_data.Board`, `tests.test_sl_dash.Static` |
| 5. Hook de eventos | T2, T5 | `tests.test_sl_dash.Purity`, `tests.test_sl_dash_data.Audited` |
| 6. Decisión registrada | este plan | secciones 0 (D1), 3.1 y 4 |

## 7. Riesgos

| Riesgo | Mitigación |
|---|---|
| Una extracción rompe un mutante de texto o un verificador por nombre de `sl_cli` | Mover líneas tal cual dentro del mismo archivo; buscar antes cada cadena en `tests/`; correr los módulos de T3; `SPRINT_FUNCS` al día |
| Se duplica un cálculo «por comodidad» y las cifras se separan | 3.3 fija qué se llama y qué se extrae; `FiguresMatch` con control de mutación; `salomon` lo revisa en T6 |
| D2 = a cambia la salida de `sprint` y rompe pruebas o skills que la leen | Líneas nuevas sólo con sprint abierto y al final del bloque; `tests.test_sl_sprint`, `tests.test_commands`, `tests.test_sl_launcher` en T4; si el coste sube, pasar a D2 = b |
| `sl_dash` en el bloque de carga: si falla al importar, caen todos los subcomandos | Patrón vigente (`sl_board`); `MainRobustness` lo cubre; el módulo no tiene efectos al importar |
| El hook de eventos no ve la escritura o la red y la prueba pasa en falso | Controles positivos ejecutados (archivo, socket local, proceso) |
| El lector con estado inválido calcula con datos sin validar | Sin estado válido no se llama a `_backlog_analyze`; grupos vacíos; D4 |
| Un mensaje de error repite contenido del archivo roto | Mensajes de `sl_dash.MESSAGES` fijos; el lector no usa `str(exc)`; prueba con marcador |
| Títulos hostiles llegan a c19 sin sanear | Declarado en S4 y en T8; c19 lleva revisión de seguridad propia |
| `tests.test_sl_cli` entero tarda unos 10 minutos y da fallos de memoria con carga | Sólo `ModuleContract` y `MainRobustness`, en serie |
| Una rama `card/` toca `docs/product` por error | Las pruebas escriben sólo en proyectos temporales; T9 comprueba el diff |
| La página generada queda desfasada o se versiona (consecuencia de D1 = a) | Es de c19 y c20: hora de generación en la página, `.gitignore` `exacto` antes de escribir |

## 8. Preguntas abiertas

- P1. D1 a D9 (sección 0) antes de T1; D10 antes del plan de c20.
- P2. ¿Se quiere la nota de decisión aparte en `docs/decisiones/` (T8) o basta este plan? El criterio 6 sólo exige el plan.
- P3. Si un estado editado a mano separa presupuesto o tope de `config` y del sprint (S6), ¿se muestra el del sprint (propuesto) o
  se marca como problema?
- P4. ¿La hora de generación (`generated`) va en UTC como el resto de instantes del producto? (Propuesto: sí.)

## 9. Sin verificar (no se documenta como probado)

- V1. Que ninguna prueba fuera de las buscadas fije el texto que mueven E2 a E5: sólo se buscaron seis cadenas; T3 lo repite.
- V2. Que las pruebas de `sprint` y de las skills toleren las tres líneas nuevas de D2 = a: no se ejecutó nada para este plan.
- V3. Los nombres exactos de los ayudantes de las bases de prueba (`opened`, `measure`, `sin_process` y similares) fuera de los
  fragmentos leídos de `tests/test_sl_sprint_move.py`.
- V4. Que `tests/product_ref.py` calcule `points_done` por su cuenta (T1 lo comprueba).
- V5. Que `config` y el sprint abierto coincidan siempre en presupuesto y tope (S6): se dedujo de `_set` y `_start`, no se probó.
- V6. Todo lo de la página (consecuencia de D1): cómo trata un navegador real un archivo local sin cabeceras de seguridad, un
  segundo archivo de estilo junto a la página y un marcador antes del tipo de documento. Es de c19 y c20.
- V7. El modelo de token de la UI local frente a una recarga se tomó de `CLAUDE.md` («T8, página»), no de una ejecución.
- V8. Claude Code real (G1), la rama POSIX, PowerShell 7 y la suite completa. Los enlaces simbólicos reales se saltan sin
  privilegio.

## 10. Revisiones de seguridad programadas

- T5 (entrada no confiable del repositorio que se mostrará en c19) y T2 (forma de lo que sale): `hector` en T7.
- c18 no escribe ni abre red: la revisión es ligera. c19 (texto de terceros en una página) y c20 (escritura de un archivo)
  llevan cada una su propia revisión obligatoria, como dicen sus tarjetas.

## 11. Condiciones para c19 y c20 (de la revisión de seguridad)

Todo lo que sale de `_dash_collect` es dato del repositorio, posiblemente de un tercero, y sin verificar.

**Qué se serializa.**
- Sólo el diccionario que devuelve `_dash_collect`; nunca el resultado de `_dash_load()` (trae el PRD, el estado y las tarjetas
  enteras).
- `valid` no significa PRD aprobado, tarjetas legibles ni ausencia de problemas: se leen `prd_approval`, `counts.cards_status` y
  `problems`.
- `record` sólo significa que existe una entrada con ese nombre (puede ser una carpeta).
- `generated` se muestra en UTC y la página dice que los datos son del repositorio y no están verificados.

**Escapado (c19).**
- Todo texto (títulos, problemas, `message`, etiquetas, versiones, fechas) se escapa por completo para HTML, en contexto de texto
  y de atributo; nunca va en `href`, `src`, `style`, `on*`, `script` ni en un comentario. Sin Markdown.
- Los títulos van dentro de `bdi` o con `dir=auto` y pasan por un `visible_escapes` y un `has_hidden_chars` propios.

**Topes y valores vacíos (c19).**
- Topes de página: problemas hasta 200 más «y N mas»; las últimas N releases y N sprints cerrados; listas de tarjetas acotadas.
- Se muestran los valores `None` de: `sprint`, `planned`, `next`, `points`, `days_used`, `cap_days`, `cap_expired`, `budget_tokens`
  en planificación, `measured_tokens` de sprints cerrados, `prd_approval` y `counts.sprint_message`.
- Con `measured` falso se muestra «sin medir».
- Un `next` con `blocked` verdadero no se presenta como «la siguiente»; con la rama de integración sin fijar se avisa.

**Escritura (c20).**
- Sólo con `ui_config.write_data_file`, con marcador propio y con `_gitignore_state(root) == "exacto"`.
- La raíz sale sólo de `_resolve_project`.
- Ningún contenido va en una URL ni en una línea de comandos; no se regenera en un bucle.

c19 y c20 llevan cada una su propia revisión de seguridad obligatoria.

## 12. Resultado de las revisiones y pendientes de c18

`salomon` y `hector` revisaron las tareas de T1 a T5 (según el encargo de documentación): sin Critical, High ni Important
abiertos. Las revisiones finales T6 y T7 del plan (salomon y hector) se hicieron, con dos rondas cada una; sus informes no se reproducen en este documento. La T9 final de salomon revisó también la documentación de T8. La última tanda de correcciones NO fue re-revisada. Los Minor y Low abiertos quedan como límites declarados
(ver el bullet «Sprint s2, tarjeta c18» de `CLAUDE.md`); el resto del detalle de los reportes no se transcribió aquí.
