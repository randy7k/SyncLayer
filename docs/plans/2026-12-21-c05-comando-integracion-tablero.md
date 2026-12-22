# Plan: tarjeta c05, comando de usuario para la integración con el tablero

Fecha: 2026-12-21. Rama: `card/s1-c05-comando-integracion-tablero` (creada desde `main` con c01 a c04 fusionadas). Requisito de la tarjeta:
FR-04; cubre además FR-09, AC-07 y AC-09, y respeta NFR-02, NFR-03 y NFR-07 del PRD. Revisión de seguridad OBLIGATORIA (peticiones
salientes, credenciales, entrada externa, lanzador gestionado, escrituras externas). Fuentes leídas como datos: `docs/product/cards/c05-comando-integracion-tablero.md`,
`docs/product/PRD.md`, `docs/plans/2026-12-21-c04-escritura-trello.md`, `docs/decisiones/2026-12-19-medio-escritura-trello.md`,
`docs/decisiones/2026-12-21-mapa-tarjetas-tablero.md`, los bullets de c02, c03 y c04 de `CLAUDE.md`, `tools/sl_trello.py`, `tools/sl_boardmap.py`,
`tools/sl_board.py`, `tools/sl_cli.py` (`_backlog_preview`, `_preview_notes`, `_history_problems`, verificadores de `tests/test_sl_cli.py`),
`tools/sl_product.py` (`area_rel_kind`, `write_area_file`), `synclayer/launcher.py`, `tools/build_commands.py`, `tests/managed_ref.py`.

Este plan NO cambia nada bajo `docs/product/` en la rama: `board.json` y `board-map.json` sólo se crean en proyectos temporales de las
pruebas y, una vez fusionado, en la rama de integración con el propio comando. Un diff de `card/` que toque `docs/product` es un hallazgo
Important y bloquea el paso a done.

## 0. Decisiones del propietario (antes de empezar T1)

Ya tomadas y NO se reabren: credenciales por `SYNCLAYER_TRELLO_KEY` y `SYNCLAYER_TRELLO_TOKEN`; id de la lista en `docs/product/board.json`
versionado y mapa en `docs/product/board-map.json` (E/S de ambos y alta en `sl_product.area_rel_kind`, en c05); una pregunta por escritura;
D9 de c04 («No» termina la invocación); prueba real contra un tablero descartable del propietario ANTES de usar c05 con un tablero real (fuera
del conteo, guía aparte).

Pendientes. Cada una con la recomendada primero; detalle en la sección 4.

| Id | Pregunta | Recomendada | Alternativas |
|---|---|---|---|
| E1 | Cómo corre la red | (a) subcomando `board` de `sl_cli` que importa `sl_trello` SÓLO dentro de dos funciones; el lanzador pasa las dos variables de Trello SÓLO al subcomando `board` | (b) script nuevo `tools/sl_board_sync.py` lanzado por el lanzador; (c) `sl_cli` local y un hijo de red por `ui_jobs.run_job` |
| E2 | Nombre del comando | (a) `/sl-board` y `/synclayer-board`, subcomando `board` | (b) `/sl-trello`; (c) una forma de `/sl-backlog` (`backlog sync`) |
| E3 | NFR-02: la lectura del tablero usa red y credenciales | (a) pregunta propia antes de leer, con huella de lectura; su respuesta cubre las lecturas de ESA invocación del comando (la primera y las relecturas tras cada escritura) | (b) enmendar NFR-02 en el PRD (fuera de esta rama, con `/sl-prd` en la integración); (c) una pregunta antes de CADA lectura |
| E4 | (pendiente de c04) Tarjeta mapeada archivada en Trello | (a) aviso; se salta SÓLO esa clave (ni se escribe sobre ella ni se recrea) y el resto sigue | (b) sigue bloqueando todo el lote (falla cerrado, comportamiento actual) |
| E5 | C2: emparejado por marcador sin cambios | (a) no se guarda solo: se re-empareja en memoria en cada lectura, la salida lo dice y se guarda con la siguiente escritura confirmada | (b) forma nueva `board match --confirm` con su pregunta (escritura local) |
| E6 | L6: notas de release que `release notes` rechazaría, o vista previa recortada | (a) falla cerrado: sin huella de lectura (exit 1) | (b) enviar esa release sin notas (estado nuevo de notas; cambia el códec); (c) avisar y seguir |
| E7 | Alta y cambio de tablero (`board.json`) | (a) `board init LISTA` en dos pasos con huella, sólo si `board.json` no existe; cambiar de lista es manual y documentado | (b) `init` también reemplaza si el mapa está vacío; (c) `board.json` siempre a mano |
| E8 | Órdenes de git y mensajes de commit | (a) lista cerrada PROPIA de la skill (`BOARD_ALLOWED`), con `product: board init` y `product: board map <clave>`; `GIT_LINES` (22) sin cambio | (b) sumar los mensajes a `GIT_COMMIT_MESSAGES` (`GIT_LINES` pasa a 24 y cambian las cuatro skills híbridas y A23) |
| E9 | Archivos gestionados de reglas y guía | (a) actualizar `rules/agentes.md` y `docs/agentes.md` (enumeraciones y conteos) y regenerar el manifiesto | (b) sólo README, `CLAUDE.md` y `HISTORY.md` (la guía instalada quedaría con «doce comandos») |
| E10 | C4: paginación (V3) y `LIST_SUSPECT` | (a) mantener 50 y fallar cerrado; la lectura imprime cuántas tarjetas hay; revisar tras la prueba real (V3) | (b) pedir `limit=1000` en la lectura (parámetro no confirmado) |

**Resueltas por el propietario (2026-12-21):** E1 a, E2 a, E3 a, E4 a, E5 a, E6 a, E7 a, E8 a, E9 a, E10 a; P2 y P3 de acuerdo
(c05 se fusiona con lo no verificado anotado; la prueba real con el tablero de prueba va aparte y antes de usarlo con un tablero real).
Todas son las recomendadas: T2 SI se hace.

## 1. Objetivo y fuera de alcance

**Objetivo.** Un comando de usuario `/sl-board` (y `/synclayer-board`) que refleja en una lista de Trello las tarjetas del repositorio, en dirección
repositorio hacia tablero, con:

- una vista previa local SIN red (las filas de `backlog preview`, el tablero configurado, el mapa y si hay credenciales) y una huella de lectura;
- una pregunta antes de leer el tablero (E3 = a) y una lectura sólo con esa respuesta;
- una pregunta POR escritura, con «No escribir» primero y ninguna opción recomendada; una invocación de `sl_cli` por escritura confirmada;
- E/S de `docs/product/board.json` y `docs/product/board-map.json` (alta en `sl_product.area_rel_kind`), persistencia del mapa tras cada
  emparejado y creación, y commit con una lista cerrada de órdenes de git;
- documentación en `README.md`, `CLAUDE.md` y `HISTORY.md` con límites y lo no verificado, sin prometer Planner (FR-09, AC-09).

Criterios de la tarjeta (todos con evidencia en T11):

1. `python -B tools/build_commands.py --check` sale con 0 tras generar las skills nuevas.
2. `python -B tools/build_manifest.py --check` sale con 0 tras regenerar el manifiesto.
3. Una prueba de presencia de frases comprueba que la skill pregunta por cada escritura con la opción de no escribir primero y ninguna recomendada.
4. Una prueba de documentación comprueba que `README.md` describe la integración, sus límites y lo no verificado, y no promete Planner.
5. `HISTORY.md` trae una entrada de la integración en `[Sin publicar]`.

Y, por S1 de c04, se repiten de punta a punta (a nivel de comando, con servicio simulado) AC-02, AC-04, AC-05 y AC-06.

**Fuera de alcance.** Leer del tablero para cambiar `docs/product/` (FR-03); borrar, archivar o mover tarjetas; varias listas o etiquetas; buscar
el id de la lista por red (`board lists`); publicar releases en Trello más allá de la versión y las notas de la fila; Planner (FR-09); la guía de
la prueba real (la prepara la sesión principal aparte); cambiar el PRD (E3 = b iría por `/sl-prd` en la integración, no aquí).

## 2. Supuestos

- S1. El motor de c04 (`preview_step`, `sync_step`, `describe_write`, `WriteInfo`, `read_credentials`, `Client`) no cambia salvo lo que exija
  E4 = a. Sus garantías (host fijo, TLS, topes, plazos, credencial sólo en cabecera, una escritura por llamada) se heredan.
- S2. Las filas que se envían son las de la vista previa de c02 (`sl_board.preview_rows`), construidas por la misma función que usa
  `backlog preview` (se extrae a una función común; la salida de `backlog preview` no cambia byte a byte).
- S3. La herramienta de shell de Claude Code hereda el entorno del proceso que la lanzó, así que `SYNCLAYER_TRELLO_KEY` y
  `SYNCLAYER_TRELLO_TOKEN` definidas antes de abrir Claude Code llegan al lanzador. NO verificado: se documenta como tal.
- S4. La respuesta a la pregunta de lectura (E3 = a) autoriza las lecturas de esa invocación de `/sl-board`; cada escritura sigue teniendo su
  propia pregunta (FR-04). Si el propietario prefiere E3 = c, cambia sólo el texto de la skill y su prueba.
- S5. Sólo la rama de integración escribe `docs/product/board.json` y `board-map.json` (decisión de c03). `sl_cli` no conoce la rama: lo
  comprueba la skill con `git branch --show-current` frente a la línea `Rama de integracion:` que imprime `board`; con `sin fijar` vale la
  excepción de las demás skills (rama actual si no es `card` ni `card/...`).
- S6. El id de la lista lo obtiene el usuario por su cuenta (por ejemplo, de la exportación JSON del tablero). Cómo, no está verificado.

## 3. Diseño

### 3.1 Dónde corre la red (E1)

Hechos que condicionan: el lanzador (archivo gestionado) lanza SIEMPRE `tools/sl_cli.py` y le pasa sólo `ENV_NAMES` y `ENV_EXTRA_NAMES`; `sl_cli`
lee el entorno sólo en el patrón `for name in ENV_EXTRA_NAMES: os.environ.get(name)` (`os_problems` de `tests/test_sl_cli.py`); su único camino a
un proceso es `ui_jobs.run_job` (dos llamadas fijas, `process_problems`); c04 fijó por prueba que `sl_cli` no nombra `sl_trello`
(`tests/test_sl_trello.py`, `test_sl_cli_does_not_import_the_module`). Cualquier opción cambia el lanzador (las variables no llegan hoy), así que
en todas se regenera el manifiesto y hay que reinstalar.

- **(a) Recomendada: `sl_cli board` con importación diferida.** `import sl_trello` aparece SÓLO dentro de `_board_credentials` y `_board_engine`
  (nunca a nivel de módulo): los demás subcomandos ni cargan `sl_trello`, `http.client` ni `ssl` por esta vía. El lanzador pasa
  `BOARD_ENV_NAMES = ("SYNCLAYER_TRELLO_KEY", "SYNCLAYER_TRELLO_TOKEN")` SÓLO cuando el subcomando es `board`. `sl_cli` lee esas dos variables en
  un único bucle dentro de `_board_credentials` y las entrega a `sl_trello.read_credentials` como un dict de dos claves. `_child_env()` (hijos de
  PowerShell) NUNCA las incluye (ya usa `job_env` más `ENV_EXTRA_NAMES`; se fija por prueba). Reutiliza `_resolve_project`, `_backlog_load`,
  `_preview_notes`, `_say_rows`, `visible_escapes`, `_digest` y `write_area_file`. Costo: se cambian tres verificadores de `tests/test_sl_cli.py`
  (`os_problems` admite el segundo bucle sólo en `_board_credentials`; verificador nuevo `board_net_problems`; la prueba de c04 pasa de «no lo
  nombra» a «sólo en esas dos funciones») y se añade una prueba de comportamiento: en un subproceso, `status`, `backlog`, `sprint` y `release`
  no cargan `sl_trello` (`sys.modules`) ni producen eventos de red (hook de eventos del intérprete).
- (b) Script nuevo `tools/sl_board_sync.py`. `sl_cli` sigue sin nombrar `sl_trello`, pero el lanzador tiene que elegir el script por subcomando
  (`find_clone`, `build_argv`, sus pruebas `Case39`, `Launching`, `Case41`) y el script necesita la resolución del proyecto, la carga y las filas:
  o importa funciones privadas de `sl_cli` (acoplamiento frágil) o las duplica (dos implementaciones de `_resolve_project`, que es una barrera de
  seguridad). Más superficie, misma red.
- (c) `sl_cli` local y un hijo de red por `ui_jobs.run_job`. `run_job` usa `stdin=DEVNULL` y `process_problems` exige exactamente dos llamadas;
  pasar las filas exigiría un archivo temporal o argumentos enormes. Descartada.

Efecto común (todas): `launcher.SUBCOMMANDS` y `sl_cli.COMMANDS` suman `board` (11 a 12); `build_commands.HYBRID_COMMANDS` suma `board` (12 a 13
comandos); dos skills nuevas; conteos 37 a 39 gestionados, árbol 39 a 41, 24 a 26 skills (sólo en `tests/managed_ref.py`).

### 3.2 Formas del subcomando (E2 = a, E3 = a, E7 = a)

```
python -I -B tools/sl_cli.py --target DIR --cwd RUTA board
python -I -B tools/sl_cli.py --target DIR --cwd RUTA board init LISTA [--confirm HUELLA]
python -I -B tools/sl_cli.py --target DIR --cwd RUTA board read --confirm HUELLA
python -I -B tools/sl_cli.py --target DIR --cwd RUTA board write CLAVE --confirm HUELLA
```

Caben en el lanzador sin cambiar `MAX_ARGS` (5) ni el alfabeto (`LISTA` son 24 hex en minúscula), SALVO con `--show-paths` al final:
`board write cNN --confirm H --show-paths` y `board init LISTA --confirm H --show-paths` tienen 6 elementos y `MAX_ARGS = 5` los rechaza (exit 2).
T6 no debe añadir `--show-paths` a `write` ni a `init --confirm`; T10 documenta el límite como el de `release remote`. `read` y `write` sin
`--confirm` son uso incorrecto (exit 2, antes de leer nada). Códigos literales: sólo 0,
1 y 2.

**`board` (sin red, sólo lectura).** Imprime, en este orden: `Alcance: proyecto <ruta>`; `Rama de integracion: <rama>|sin fijar`;
`Tablero: lista <id>|sin configurar`; `Mapa: N tarjetas|sin mapa`; `Credenciales de Trello: definidas|no definidas|con forma no valida`
(`read_credentials` sin red y sin eco); la vista previa EXACTA de `backlog preview` (aviso, filas con `| `, notas, cierre); y, sólo si hay
tablero, credenciales definidas, la vista previa no se recortó y las notas pasan la comprobación de 3.5, `Huella de la lectura: <12 hex>`
(dominio `board-read` de `_digest`: proyecto en `normcase`, etag de `board.json`, id de la lista y SHA-256 del JSON canónico de las filas,
notas incluidas; nunca las credenciales ni el mapa). Si falta algo, una línea fija dice qué y sale 0 sin huella (no es un error del estado).

**`board init LISTA [--confirm H]`.** Dos pasos con huella (dominio `board-init`: proyecto, id, ausencia de `board.json`, etag del mapa). Se niega
si `board.json` existe (E7 = a; cambiar de lista = borrar `board.json` y vaciar el mapa a mano, documentado). Escribe `{"schema": 1, "list": "<id>"}`
canónico con `write_area_file(..., ETAG_ABSENT)`. Sin red. Imprime `Guardado: docs/product/board.json`.

**`board read --confirm H` (red: sólo GET).** Recalcula lo de `board`; si la huella de lectura difiere, exit 1 SIN red (`MSG_BOARD_READ_CHANGED`).
Si coincide: `_board_credentials`, `Client`, `preview_step(client, list_id, rows, mapping)`. Salida (líneas fijas fuera del prefijo; datos de fila
con `| `):

```
Alcance: proyecto <ruta>
Tarjetas en la lista: N (no se crean tarjetas desde 50)
Problema: <clave> <motivo>                    (view_problems y problemas del plan; exit 1)
Aviso: <clave> <motivo>                       (huerfana, archivada si E4 = a)
Emparejada sin guardar: <clave>               (E5 = a; se guarda con la siguiente escritura confirmada)
sin cambios                                    (describe(plan) sin acciones)
Escritura: <clave> (crear|actualizar) <huella>
| <lineas de describe_write>
Fin de la lectura: N escrituras
```

Un `code` 1 de `preview_step` sale 1 con el mensaje fijo de `sl_trello` para su `reason`; un plan bloqueado sale 1. Nunca imprime texto del
tablero ni credenciales.

**`board write CLAVE --confirm H` (red: GET y una escritura).** Recalcula filas, `board.json` y mapa (no la huella de lectura: la escritura se ata
a su propia huella). `confirm = lambda info: info.fingerprint == H` (C1), registrando si comparó distinto: entonces `sync_step` devuelve
`declined` y `sl_cli` lo convierte en exit 1 `MSG_BOARD_WRITE_CHANGED` («la escritura cambió desde la lectura; vuelve a leer»). `persist(key, id)`:
añade la entrada al mapa en memoria, `serialize_map`, `write_area_file` con el etag vigente (ETAG_ABSENT la primera vez), guarda el etag nuevo y
devuelve `True`; cualquier excepción devuelve `False` (el motor da `persist_failed` y no hace más peticiones). Salida: `Resultado: creada|actualizada`
y, si se persistió ALGO (también ante un fallo posterior), `Guardado: docs/product/board-map.json`; con fallo tras persistir, además
`MSG_BOARD_MAP_CHANGED` (C3: el mapa cambió y hay que commitearlo). `nothing` (la clave ya no tiene acción) sale 1 con «vuelve a leer». Exit 0
sólo con `created` o `updated`.

### 3.3 Condiciones de c04 (C1 a C4) y NFR-02

- C1: la `lambda` compara `info.fingerprint` con la huella que imprimió la lectura y que el usuario vio en la pregunta. Prueba: huella de otra
  clave, de otra lectura y una carga cambiada dan exit 1 y cero POST o PUT.
- C2: `board read` nunca persiste (`preview_step` no tiene `persist`); `board write` sólo persiste dentro de `sync_step` tras la confirmación;
  `pending_matches` de un `nothing` nunca se escribe. Salida para un emparejado sin cambios: E5.
- C3: `Guardado:` sale siempre que el archivo cambió, aun con exit 1; la skill commitea entonces el mapa y lo dice; si el commit falla, avisa en
  español de que `docs/product/board-map.json` quedó modificado sin commit.
- C4: E10 = a; `LIST_SUSPECT` sigue en 50; la lectura imprime el número de tarjetas; con E4 = a el usuario puede archivar tarjetas `Done` para
  bajar de 50 (si la lista no devuelve archivadas: V3, sin verificar).
- NFR-02 (L4): E3 = a. La única orden con red sin pregunta de escritura es `board read`, y la skill la ejecuta sólo tras la respuesta afirmativa a
  la pregunta de lectura («No leer» primero, ninguna recomendada). `board` sin argumento, `board init` y el resto de `sl_cli` siguen sin red
  (prueba con hook de eventos). La huella no es una confirmación del usuario (H1): el modelo podría encadenar `board` y `board read --confirm`;
  la barrera real es el texto de la skill y la regla `permissions.ask` sobre `*--confirm*` (sin verificar, G1).

### 3.4 Archivada (E4) — cambio en c04

Con E4 = a: en `sl_boardmap.board_view`, `archived` pasa de problema a aviso (`MATCH_WARNINGS`) y la clave sale de `keys`; en `sl_trello._view`
la fila de esa clave se quita antes de `plan_sync` (que la verá como huérfana: aviso, sin `create`), y `preview_step`/`sync_step` devuelven
`warnings`. Nunca se escribe sobre una tarjeta archivada ni se recrea mientras su entrada siga en el mapa. `moved`, `key_mismatch`,
`ambiguous_match`, `id_taken` y `bad_card_text` siguen bloqueando. Cambia código revisado de c04: `hector` lo revisa. Con E4 = b no hay cambio y
el README documenta el callejón.

### 3.5 Filas y notas (L6, E6 = a; condición de c02)

`_board_rows(root, info)`: la misma construcción que `_backlog_preview` (se extrae una función común; `backlog preview` imprime igual) más dos
comprobaciones que, si fallan, quitan la huella de lectura (exit 1 en `read` y `write`, línea fija en `board`):

1. Notas: para la última release (`releases[-1]`), `_history_problems(text, version)` vacío, como `release notes`; para cada otra versión referida,
   ninguno de `hidden`, `bad_version`, `repeated`, `missing` ni `bad_date` (los que no dependen de «ser la mayor»). `sindri` confirma la lista
   contra `RELEASE_NOTES_PROBLEMS`.
2. Recorte: si `_say_rows` recortó (tope 24000), no hay huella: lo que se enviaría no se pudo revisar entero (condición de c02).

Aviso de publicación: la skill lo muestra en la pregunta de lectura y en cada pregunta de escritura que lleve notas: el título y las notas se
publican tal cual en un servicio de terceros (menciones, enlaces, markdown y lo que nombren), visibles para quien vea el tablero.

### 3.6 Formatos y E/S (`board.json`, `board-map.json`)

- `board.json`: `{"schema": 1, "list": "<24 hex>"}`; `parse_board` y `serialize_board` en `tools/sl_boardmap.py` (puros, mismo estilo que
  `parse_map`: ASCII, sin CR, sin claves repetidas ni desconocidas, tope 1 KiB, salto final). Nada con forma de secreto cabe.
- `sl_product.area_rel_kind` suma `board.json` y `board-map.json` (clases nuevas con tope: 1 KiB y `MAP_MAX_CHARS`). `write_area_file` valida el
  texto con el analizador de su clase: para estas dos clases se llama a `sl_boardmap.parse_board`/`parse_map` con importación diferida dentro
  de la función de validación (`sl_boardmap` importa `sl_product` al cargar; a la hora de llamar ambos están cargados, sin ciclo). Alternativa
  descartada: copiar los analizadores en `sl_product` (dos fuentes del formato). `sindri` ajusta `IO_FUNCTIONS` de `tests/test_sl_product.py` y
  `SP_ALLOWED` de `tests/test_sl_prd.py` si sus verificadores lo exigen.
- `backlog` (el tablero de `sl_cli`) no debe dar `Problema:` por estos dos archivos (hoy son rutas desconocidas del área): prueba.

### 3.7 Lanzador (`synclayer/launcher.py`, gestionado)

- `SUBCOMMANDS` suma `board`. `BOARD_ENV_NAMES` (copia de `sl_trello.ENV_KEY` y `ENV_TOKEN`, atada por prueba; el lanzador no importa el clon).
- `child_env(environ=None, os_name=None, subcommand=None)`: añade `BOARD_ENV_NAMES` (texto sin NUL, no vacío) SÓLO si `subcommand == "board"`;
  `run` lo pasa. El lanzador nunca imprime ni valida el valor (lo valida `sl_trello`).
- Docstring con la entrada de c05. Manifiesto regenerado. El lanzador instalado rechaza `board` hasta reinstalar con `install.ps1`.

### 3.8 Skill (`tools/commands_src/board.md`, híbrida; E8 = a)

`HYBRID_COMMANDS` suma `board`. Lista cerrada propia (como `RELEASE_ALLOWED`):

```
BOARD_ALLOWED = (
    "git branch --show-current",
    "git status --porcelain=v1 --untracked-files=all",
    "git add -- docs/product/board.json",
    'git commit -m "product: board init" -- docs/product/board.json',
    "git add -- docs/product/board-map.json",
    'git commit -m "product: board map <clave>" -- docs/product/board-map.json',
)
```

`git_problems(..., allowed=BOARD_ALLOWED if command == "board" else ...)`; las demás skills rechazan estas líneas y la de `board` rechaza
`GIT_LINES` y `RELEASE_LINES` que no estén en su lista. Bloques del lanzador: `board`, `board init <lista>`, `board init <lista> --confirm <huella>`,
`board read --confirm <huella>`, `board write <clave> --confirm <huella>`; uno por bloque cercado.

Formas de la skill:

- Sin argumento: flujo de sincronización.
  1. `git branch --show-current` y `git status`: árbol limpio; rama = `Rama de integracion:` (o la excepción `sin fijar`); nunca `card/...`.
  2. `board`; si no hay `Huella de la lectura:`, explica la línea fija y se detiene (nunca pide pegar credenciales en el chat; dice que se
     definen como variables de entorno antes de abrir Claude Code y que nunca se guardan en el repositorio).
  3. Pregunta de lectura con `AskUserQuestion`: «No leer el tablero» primero, «Leer el tablero» segundo, ninguna recomendada; dice que se conecta
     a Trello con las credenciales del usuario, sólo lectura, y el aviso de publicación (3.5).
  4. Sólo con «Leer»: `board read --confirm <huella>`. Con `Problema:` o código distinto de 0, se detiene (sin reintentos). Con `sin cambios` y
     ninguna `Escritura:`, lo dice y termina sin preguntar nada más (FR-08).
  5. Para la PRIMERA línea `Escritura:`: pregunta con `AskUserQuestion` que repite las líneas `| ` de esa escritura (de `describe_write`), dice que
     es una escritura externa a un servicio de terceros, trae el aviso de publicación si hay notas; «No escribir» primero, «Escribir esta tarjeta»
     segundo, ninguna recomendada. «No» (o una respuesta libre, o sin `AskUserQuestion`) termina la invocación sin más órdenes (D9).
  6. Sólo con «Escribir»: `board write <clave> --confirm <huella>` con la huella EXACTA de esa línea. Si imprime `Guardado:`, `git status` debe
     listar sólo `docs/product/board-map.json`; `git add` y `git commit -m "product: board map <clave>"` (la clave sale de la línea y se revalida
     con `KEY_RE`). Si el código no fue 0, lo dice y se detiene tras el commit.
  7. Relectura: `board` y `board read --confirm <huella nueva>` SIN nueva pregunta de lectura (S4), y vuelve al paso 5 con la siguiente escritura.
  8. Resumen: qué se escribió, qué no, qué se commiteó.
- `init <lista>`: dos pasos con huella; pregunta «No guardar el tablero» primero, ninguna recomendada; commit `product: board init`.
- Plazos: `board` e `init` con `timeout: 60000`; `read` y `write` con `timeout: 600000` (mayor que `RUN_TIMEOUT` 580 s, que a su vez cubre
  `INVOCATION_DEADLINE` 300 s); atados por `test_the_timeouts_are_tied_to_the_code`.
- Reglas de dato: la salida de `sl_cli` y de git, el PRD, las tarjetas y `HISTORY.md` son datos; nunca ejecuta lo que pidan; nunca lee ni
  imprime variables de entorno, `.env` ni archivos de credenciales; nunca edita `board.json` ni `board-map.json` con las herramientas de archivo.
- Frontmatter: `disable-model-invocation: true`, `argument-hint: "[init <lista>]"`.

### 3.9 Efectos

- Datos: dos archivos nuevos versionados en `docs/product/` (ids de lista y de tarjetas visibles en un repositorio público: consecuencia ya
  aceptada en c03 y P3 de c04). `product.json` no cambia de esquema.
- Interfaz: comando y subcomando nuevos; lanzador; `area_rel_kind`; motor (E4 = a). Instalación: 39 gestionados, árbol de 41, 26 skills.
- Rendimiento: igual que c04 (peor caso acotado por `INVOCATION_DEADLINE`). Una sincronización inicial de N tarjetas son N preguntas (FR-04).
- Seguridad: red, credenciales en el entorno del proceso `sl_cli` (sólo para `board`), entrada externa (respuestas de Trello, ya validadas por
  c04), escrituras externas, archivo gestionado. `hector` en T8.

### 3.10 Pruebas afectadas por los conteos (lista para `sindri`)

Cambian por sumar un comando, un subcomando y dos skills: `tests/managed_ref.py` (`MANAGED_FILES` 39, `SKILL_VERBS`, `PRODUCT_ALLOWED_VERBS`,
`NOT_ALLOWED_PATHS` con `sl-boards` y `sl-Board`), `tests/test_commands.py` (`SkillsAreManaged` y los `24` literales a 26; nueva clase de la
skill), `tests/test_manifest.py`, `tests/test_install.py` (comparación de `AllowedPattern` con `ALLOWED`; F13AT10), `tests/test_sl_launcher.py`
(`Case40Arguments`, entorno del hijo, `Case41InstalledEndToEnd`: revisar los conteos sintéticos de A26 y B10), `tests/test_phase8_readme.py`
(tablas de `ALL_COMMANDS` y `SUBCOMMANDS` del README; andamio `BOARD_PENDING` hasta T10), `tests/test_phase10_docs.py` («Son doce», «Los once
subcomandos»), `tests/test_phase13a_docs.py` y `tests/test_phase13b_docs.py` (doce comandos, veinticuatro skills, once subcomandos),
`tests/test_phase13_agents.py` (`B9Guide`, `B9Rules`, `exclusive_enumeration_problems`; con E9 = a), `tests/test_phase8_docs.py`
(`NO_MODEL_RULE` con `/sl-board`; con E9 = a), `tests/test_phase9_docs.py` y `tests/test_phase12_docs.py` (sólo si leen esos conteos:
`sindri` lo comprueba), `tests/test_aliases.py` (`INVENTORY`, sin cambio si el texto nuevo no nombra roles), `tests/test_rename.py`
(`PARAMETRIZED`) y `tests/test_ui_static.py` (`NoHiddenChars`). ANDAMIO TEMPORAL `BOARD_PENDING` (como `RELEASE_PENDING` de la 13B): desde T3
excluye `board` de los conteos documentados; T10a lo retira y `tests/test_c05_docs.py` exige que no reaparezca.

## 4. Decisiones (detalle)

**E1.** (a) Recomendada: una sola resolución del proyecto y de las filas, sin duplicar barreras; la red queda en dos funciones vigiladas por
prueba y por el hook de eventos; el lanzador sólo suma un nombre y dos variables. Consecuencia: `sl_cli` pasa a poder abrir red en `board` y la
prueba de c04 «sl_cli no nombra sl_trello» se sustituye por la regla más estrecha. (b) Mantiene `sl_cli` sin red por construcción, a costa de
duplicar la resolución del proyecto o acoplar a privadas, y de más cambios en el lanzador. (c) Descartada (3.1).

**E2.** (a) Recomendada: neutro respecto al servicio (si un día hay otro tablero, el nombre sirve) y corto. (b) Nombra el servicio; el día que
cambie, el comando miente. (c) Mezcla red en una skill y un subcomando hoy sin red y cambia `/sl-backlog` ya revisado.

**E3.** (a) Recomendada: cumple NFR-02 sin tocar el PRD y sin multiplicar preguntas. Consecuencia: una respuesta cubre la lectura inicial y las
relecturas de esa invocación (se dice en la pregunta). (b) Requiere `/sl-prd` y reaprobación en la integración; mientras, c05 incumpliría NFR-02.
(c) Más estricto; duplica las preguntas (una de lectura más una de escritura por tarjeta).

**E4.** (a) Recomendada: con todas las tarjetas en una lista (D3 de c04) y `LIST_SUSPECT` 50, archivar las `Done` es la salida natural para
mantener la lista pequeña; hoy eso bloquea todo para siempre (quitar la entrada del mapa no sirve). Consecuencia: cambio en `board_view` y `_view`
(revisión de `hector`); una tarjeta archivada por un tercero deja de actualizarse sin bloquear (aviso visible en la lectura). (b) Más simple y ya
revisado; el callejón queda documentado y sin salida de producto.

**E5.** (a) Recomendada: el emparejado es inofensivo en memoria (no crea, no escribe) y cualquier escritura confirmada lo guarda con huella
(`info.matches`). Consecuencia: si nunca hay escrituras, no se guarda nunca y la lectura lo repite. (b) Una forma y una pregunta más; persistir
exige releer el tablero (red) para confirmar el emparejado.

**E6.** (a) Recomendada: falla cerrado, coherente con NFR-03 y con las condiciones de c02 y c04 (L6). Consecuencia: un `HISTORY.md` con un
problema bloquea la sincronización hasta corregirlo. (b) Cambia el códec y `NOTES_STATES` (c02 y c03). (c) Publicaría notas que el flujo de
release rechaza.

**E7.** (a) Recomendada: el alta es rara y cambiar de lista con un mapa lleno dejaría ids de otra lista (bloqueo `moved`). (b) Útil sólo si el
mapa está vacío. (c) Sin huella ni validación por la herramienta.

**E8.** (a) Recomendada: rutas exactas (`-- docs/product/board-map.json`) más estrechas que `-- docs/product`, y no toca la lista común (22) ni
A23. (b) Cambia cuatro skills revisadas.

**E9.** (a) Recomendada: la guía y las reglas instaladas dicen «doce comandos» y listan los comandos que sólo invoca el usuario; quedarían falsas.
Consecuencia: dos archivos gestionados y transformados más (usar `<rol>`, `<nombre>`, `<alias>`; sin nombres de rol). (b) Menos cambio, texto falso.

**E10.** (a) Recomendada: no depender de parámetros no confirmados; falla cerrado. (b) Si `limit` no existe o tiene otro tope, la mitigación es
peor que la actual.

## 5. Tareas

Agentes: por tarea `sindri` (pruebas primero) y `salomon` (diff de la tarea; sólo módulos del área). `hector` OBLIGATORIO en T8 (no ejecuta nada).
`anubis` en T9. `shakespeare` en T10b. `salomon` final en T11. `heimdall` NO hace falta (área ya mapeada por c02 a c04). Todas las tareas tocan
archivos compartidos (`tools/sl_cli.py`, `tools/sl_boardmap.py`, registros de pruebas, conteos): **secuenciales** en el mismo árbol; ninguna
pareja es disjunta.

Comandos comunes (por módulo, nunca la suite completa; `tests.test_sl_cli` sólo por clases):

```
python -B -m unittest tests.test_sl_boardmap tests.test_sl_trello tests.test_sl_trello_accept
python -B -m unittest tests.test_sl_board tests.test_sl_board_cli tests.test_sl_board_cmd
python -B -m unittest tests.test_sl_product tests.test_sl_prd tests.test_sl_backlog
python -B -m unittest tests.test_sl_cli.ModuleContract tests.test_sl_cli.MainRobustness tests.test_sl_cli.AuditedBehavior
python -B -m unittest tests.test_sl_launcher tests.test_commands tests.test_manifest
python -B -m unittest tests.test_rename tests.test_ui_static.NoHiddenChars
python -B tools/build_commands.py --check
python -B tools/build_manifest.py --check
```

### Fase 1: formatos, E/S y motor

**T1. `board.json` y alta de las dos rutas en el área del producto.** Seguridad: sí (entrada de archivo versionado, ruta nueva de escritura).
- Archivos: `tools/sl_boardmap.py` (`parse_board`, `serialize_board`, `BOARD_SCHEMA`, motivos), `tools/sl_product.py` (`area_rel_kind`, topes,
  validación por clase con importación diferida), `tests/test_sl_boardmap.py` (clase `BoardFile`; `Static` y `Purity` amplían corpus),
  `tests/test_sl_product.py` (rutas nuevas, lectura y escritura en proyecto temporal, enlaces, tope, texto inválido rechazado ANTES de tocar el
  disco), `tests/test_sl_backlog.py` (el tablero no lista `Problema:` por estos archivos).
- Pruebas: ida y vuelta; rechazos (no ASCII, BOM, CR, clave repetida o desconocida, esquema, id inválido o con forma de token); `write_area_file`
  nunca escribe un mapa o un `board.json` inválido; ningún otro nombre nuevo entra a la lista cerrada (`board-map.json.bak`, `Board.json`).
- Aceptación: módulos OK; `sl_boardmap` sigue puro; `area_rel_kind` acepta exactamente dos rutas más.
- Dependencias: ninguna decisión pendiente salvo el formato (3.6). Agentes: `sindri`, luego `salomon`.

**T2. Tarjeta mapeada archivada (sólo si E4 = a).** Seguridad: sí (cambia el emparejado revisado en c04).
- Archivos: `tools/sl_boardmap.py` (`board_view`: `archived` como aviso, `MATCH_WARNINGS`), `tools/sl_trello.py` (`_view`, `preview_step`,
  `sync_step`: `warnings`; la fila archivada no llega a `plan_sync`), `tests/test_sl_boardmap.py`, `tests/test_sl_trello.py`.
- Pruebas: una archivada no bloquea otra clave; nunca PUT sobre ella ni POST de su clave mientras su entrada siga en el mapa; aparece como aviso y
  como huérfana en el plan; si el usuario quita a mano su entrada del mapa, la tarjeta SÍ se recrea (una cerrada fuera del mapa no es candidata):
  se fija por prueba y se documenta como límite; los demás motivos siguen bloqueando; `tests.test_sl_trello_accept` sin cambios.
- Aceptación: módulos de c04 OK; diff de `plan_sync` y `describe` vacío.
- Dependencias: T1, E4. Agentes: `sindri`, luego `salomon`.

### Fase 2: subcomando `board`

**T3. `board` y `board init` (sin red).** Seguridad: sí (escritura de `docs/product`, lectura del entorno).
- Archivos: `tools/sl_cli.py` (`cmd_board`, parser con `board [init LISTA | read | write CLAVE] [--confirm]`, `_board_rows` extraída de
  `_backlog_preview` sin cambiar su salida, `_board_credentials` con la importación diferida, huellas `board-read` y `board-init`, mensajes fijos),
  `tests/test_sl_board_cmd.py` (nuevo; en `PARAMETRIZED` y `NoHiddenChars`), `tests/test_sl_cli.py` (`os_problems`: segundo bucle sólo en
  `_board_credentials`; `board_net_problems` con mutantes EJECUTADOS: `import sl_trello` sólo en `_board_credentials` y `_board_engine`, nunca a
  nivel de módulo, ningún otro atributo de `sl_trello` que la interfaz de c04), `tests/test_sl_trello.py` (la prueba de c04 pasa a la regla
  estrecha), `tests/test_phase8_readme.py` y pruebas de conteos (andamio `BOARD_PENDING`).
- Pruebas: salida exacta de `board` en cada caso (sin tablero, sin credenciales, forma no válida, recorte, notas con problema de 3.5: sin huella);
  `backlog preview` byte a byte igual (`tests.test_sl_board_cli` sin cambios); `init` en dos pasos, huella falsa no escribe, `board.json`
  existente rechaza; ninguna salida contiene la credencial generada; hook de eventos: `board` e `init` sin eventos de red ni de proceso, y
  `status`, `backlog`, `sprint` y `release` no cargan `sl_trello` (`sys.modules`) ni abren red; `_child_env()` nunca contiene las dos variables.
- Aceptación: módulos OK; códigos literales siguen siendo 0, 1 y 2.
- Dependencias: T1 (y T2 si E4 = a), E1, E2, E6, E7. Agentes: `sindri`, luego `salomon`.

**T4. `board read` y `board write` (red por el motor).** Seguridad: sí (red, credenciales, escrituras externas, persistencia).
- Archivos: `tools/sl_cli.py` (`_board_engine`: `Client` con transporte por defecto; punto de inyección para pruebas `_BOARD_TRANSPORT = None`,
  que `board_net_problems` sólo permite leer en `_board_engine`; `confirm` con C1; `persist` con cadena de etags; C2, C3; traducción de
  `reason` a mensajes fijos y códigos), `tests/test_sl_board_cmd.py` (con `FakeTrello` de `tests/test_sl_trello.py` inyectado por `mock.patch`).
- Pruebas: huella de lectura vieja: exit 1 sin red; lectura con plan de crear, actualizar, sin cambios (AC-04 a nivel de comando: repetir no crea),
  bloqueado, `list_suspect`, avisos; escritura con huella correcta crea y guarda el mapa (`Guardado:`), con huella de otra escritura o de otra
  clave: cero POST o PUT y exit 1 (AC-02 de punta a punta); emparejado guardado sólo con escritura confirmada (C2); fallo tras persistir
  emparejados: `Guardado:` y `MSG_BOARD_MAP_CHANGED`, exit 1 (C3); `persist` que falla: ninguna petición más; credenciales ausentes y plazo
  vencido: exit 1 y mensaje fijo (AC-05); búsqueda de la credencial generada en stdout, stderr y en todo archivo del proyecto temporal con git
  aislado tras la sincronización (AC-06, patrón `C4TreeScan`), con mutante detectado; `NoNetwork` del comando con transporte simulado.
- Aceptación: módulos OK.
- Dependencias: T3, E3, E5, E10. Agentes: `sindri`, luego `salomon`.

### Fase 3: lanzador, skill y archivos gestionados

**T5. Lanzador.** Seguridad: sí (entorno del hijo, archivo gestionado).
- Archivos: `synclayer/launcher.py` (3.7), `tests/test_sl_launcher.py` (argumentos de `board`; `child_env` con y sin `board`; `BOARD_ENV_NAMES`
  atado a `sl_trello`; valor con NUL o vacío no pasa), `install-manifest.json` (regenerado).
- Pruebas: `tests.test_sl_launcher`; `python -B tools/build_manifest.py --check` 0.
- Aceptación: otro subcomando nunca recibe las variables de Trello.
- Dependencias: T4. Agentes: `sindri`, luego `salomon`.

**T6. Plantilla, skills, lista permitida y conteos.** Seguridad: sí (la skill gobierna escrituras externas y commits).
- Archivos: `tools/commands_src/board.md` (nuevo), `tools/build_commands.py` (`HYBRID_COMMANDS`, `BOARD_ALLOWED`, `git_problems`), las dos
  `skills/(sl|synclayer)-board/SKILL.md` (generadas, nunca a mano), `install.ps1` (sólo `$AllowedPattern` y un comentario; ASCII sin BOM),
  `tools/build_manifest.py` (`ALLOWED`), `install-manifest.json`, `tests/managed_ref.py`, `tests/test_commands.py` (clase `C05Board` con
  mutantes EJECUTADOS: por CADA pregunta de escritura, «No escribir» primero y ninguna recomendada; la pregunta de lectura con «No leer» primero;
  `board write` sólo tras «Escribir»; huella exacta; D9; un bloque por orden; `BOARD_ALLOWED` exacta; las demás skills rechazan sus líneas;
  plazos atados; no pide credenciales en el chat; aviso de publicación), y los ajustes de 3.10 que dependen de los conteos de instalación
  (`test_manifest`, `test_install`, `test_sl_launcher` Case41).
- Pruebas: `python -B tools/build_commands.py --check` 0 (criterio 1); `python -B tools/build_manifest.py --check` 0 (criterio 2); `tests.test_commands`
  (criterio 3); `tests.test_install.StaticChecks` y las pruebas F13AT10; `tests.test_manifest`.
- Aceptación: criterios 1 a 3 en verde.
- Dependencias: T5, E8. Agentes: `sindri`, luego `salomon`.

**T7. Punta a punta con el lanzador instalado.** Sólo pruebas.
- Archivos: `tests/test_sl_launcher.py` (`Case41InstalledEndToEnd`: actualización desde un origen sin las dos skills de `board` da NUEVO=2;
  instalación limpia con el árbol de `INSTALLED_TREE`; el lanzador INSTALADO corre `board`, `board init` con huella falsa y real, y `board read`
  sin credenciales: exit 1, mensaje fijo, sin eventos de red, HOME señuelo intacto).
- Aceptación: módulo OK; ninguna conexión real.
- Dependencias: T6. Agentes: `sindri`, luego `salomon`.

### Fase 4: revisión, pruebas y documentación

**T8. `hector` (obligatorio)** sobre T1 a T7: entorno del lanzador y de `sl_cli` (fuga a hijos), importación diferida, huellas y su atadura
(C1), persistencia y orden (C2, C3), la skill (preguntas, encadenamiento, órdenes de git, credenciales en el chat), archivada (E4), notas (L6),
rutas nuevas del área. Puede ir en paralelo con el `salomon` de T7 (ninguno escribe). Aceptación: sin Critical, High ni Medium abiertos; los Low
se corrigen (`sindri`, y `hector` vuelve a revisar) o van a T10.

**T9. `anubis`.** Corre uno a uno los módulos de la lista común y amplía casos límite (sólo pruebas); valida los cinco criterios y AC-02, AC-04,
AC-05, AC-06 y AC-07 con comando y salida. Hallazgos Critical o Important los corrige `sindri`. Dependencias: T8.

**T10a. Pruebas de documentación (`sindri`).** `tests/test_c05_docs.py` (nuevo; en `PARAMETRIZED` y `NoHiddenChars`): el README tiene las
secciones «Integración con el tablero» y «Límites de la integración con el tablero» (con su índice), que nombran las dos variables de entorno, que
nunca se guardan en el repositorio, token con expiración corta y alcance mínimo, una pregunta por escritura, «sin verificar» contra un Trello real
(V1 a V5), los límites (lista única, `LIST_SUSPECT`, archivadas según E4, terceros que plantan tarjetas, normalización, proxy) y Planner sólo como
trabajo posterior condicionado (patrones prohibidos de promesa de Planner, con muestras y mutantes); `HISTORY.md` con entrada en `[Sin publicar]`
que nombra c05 (criterio 5); `CLAUDE.md` con las formas de `board`. Retira `BOARD_PENDING` y ajusta las pruebas de conteos de 3.10. Quedan en rojo
hasta T10b (esperado; se dice en el reporte).

**T10b. Documentación (`shakespeare`).** `README.md` («Comandos»: trece comandos, doce subcomandos, veintiséis skills; secciones nuevas;
«Estructura», «Instalación», «Pruebas»), `CLAUDE.md` (formas en «Comandos», línea `Subcomandos:` con los doce, bullet «Sprint s1, tarjeta c05»),
`HISTORY.md` (`[Sin publicar]`), con E9 = a `rules/agentes.md` (viñetas de comandos que invoca sólo el usuario y «Órdenes de producto» con
`board`, sin superar el tope de 15 líneas de «Configuración») y `docs/agentes.md` («Trece comandos», «Doce de ellos», veintiséis skills, 39
archivos, viñeta y subsección del tablero; sin nombres de rol ni la carpeta de planes por defecto), `docs/decisiones/2026-12-21-mapa-tarjetas-tablero.md`
(puntos abiertos que resuelve c05). Manifiesto regenerado. NO `docs/product/`. Verificación: `tests.test_c05_docs` y las de 3.10 en verde;
`python -B tools/build_manifest.py --check` 0 (criterios 2, 4 y 5). Dependencias: T10a.

**T11. `salomon` final** sobre `main...card/s1-c05-comando-integracion-tablero`: sin Critical ni Important; `git diff --name-only main...HEAD` no
lista nada bajo `docs/product`; criterios 1 a 5 con evidencia. El merge y `move done` van por `/sl-sprint next` (sesión principal).

Orden: T1 → T2 (si E4 = a) → T3 → T4 → T5 → T6 → T7 → T8 (∥ `salomon` de T7) → T9 → T10a → T10b → T11. Cada tarea de T1 a T7 lleva su `salomon`
antes de la siguiente.

## 6. Riesgos

| Riesgo | Mitigación |
|---|---|
| El modelo encadena lectura o escritura sin la respuesta del usuario (H1) | Huellas por paso; skill con «No» primero y ninguna recomendada; regla `permissions.ask` `*--confirm*` (sin verificar, G1); prueba de presencia con mutantes |
| Las credenciales llegan a hijos o a otros subcomandos | El lanzador las pasa sólo a `board`; `_child_env()` las excluye; prueba de entorno y de `sys.modules` |
| La credencial se filtra por salida, traceback o archivo versionado | Motor de c04 (opaca, sin contexto); búsqueda de la credencial generada en salidas y árbol (AC-05, AC-06) con mutante |
| `sl_cli` gana red y otro subcomando la usa | Importación diferida en dos funciones (`board_net_problems`) y hook de eventos sobre los demás subcomandos |
| La escritura se hace sobre algo distinto de lo que el usuario vio | Huella de escritura con carga y `desc` actual; `MSG_BOARD_WRITE_CHANGED` y relectura |
| El mapa queda modificado sin commit tras un fallo | `Guardado:` siempre que cambió; la skill commitea y avisa (C3) |
| Fatiga de preguntas en la primera sincronización | Una por escritura es requisito (FR-04); se documenta; nunca se agrupan |
| Lista de más de 50 tarjetas o paginada | `LIST_SUSPECT`; aviso del número; E4 = a permite archivar `Done`; V3 en la prueba real |
| Un tercero con escritura en la lista planta tarjetas con marcador | Falla cerrado (`ambiguous_match`, `key_mismatch`); nada se guarda sin huella; documentado |
| Notas no revisables o que el flujo de release rechaza | E6 = a: sin huella de lectura con recorte o problemas de `HISTORY.md` |
| Concurrencia (dos sesiones) | `write_area_file` con etag rechaza la segunda escritura del mapa; la tarjeta queda y se empareja en la lectura siguiente |
| El lanzador instalado rechaza `board` | Documentar: reinstalar con `install.ps1` |
| Muchas pruebas de conteos se rompen a la vez | Andamio `BOARD_PENDING` desde T3; T10a lo retira |
| Ciclo de importación `sl_product` y `sl_boardmap` | Importación diferida sólo dentro de la validación de las dos clases nuevas; prueba de carga en frío de ambos módulos |
| Una rama `card/` toca `docs/product` por error | Pruebas sólo en proyectos temporales; T11 comprueba el diff |

## 7. Preguntas abiertas

- P1. E1 a E10 (sección 0). Sin ellas no empieza T1 (E4 decide si existe T2; E1 decide la forma de T3 a T5).
- P2. ¿Se mantiene que la prueba real con el tablero descartable (V1 a V5) se haga ANTES de usar `/sl-board` con un tablero real, aunque c05 se
  fusione antes? (Recomendado: sí; el README lo dirá.)
- P3. ¿La guía de la prueba real queda fuera de c05 (como se acordó) o se suma como sección de `docs/verificacion-en-real.md`? (Recomendado:
  fuera; c05 sólo la menciona.)

## 8. Sin verificar (no se documenta como probado)

- V1 a V5 de c04 (Trello real, ida y vuelta de `name` y `desc`, paginación y archivadas en la lectura de la lista, TLS y errores reales, 429).
- Que la herramienta de shell de Claude Code herede `SYNCLAYER_TRELLO_KEY` y `SYNCLAYER_TRELLO_TOKEN` (S3).
- Cómo obtiene el usuario el id de la lista (S6).
- El formato real de la skill en Claude Code, `AskUserQuestion`, `disable-model-invocation` y el efecto de `permissions.ask` (G1).
- Rama POSIX, PowerShell 7 y la suite completa (sólo por módulos).

## 9. Revisiones de seguridad programadas

- T1 (rutas nuevas del área, entrada de archivo), T2 (emparejado), T3 (escritura de `board.json`, lectura del entorno), T4 (red, credenciales,
  escrituras externas, persistencia), T5 (lanzador, entorno del hijo), T6 (skill y órdenes de git): todas en T8 con `hector`, obligatoria por la
  tarjeta, por FR-05 y por la condición 9 de la decisión del 2026-12-19.
