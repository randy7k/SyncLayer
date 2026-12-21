# Decisión: comando de usuario para la integración con el tablero (tarjeta c05, FR-04, FR-09, AC-07 y AC-09)

Fecha: 2026-12-21. Estado: decidido por el propietario 2026-12-21. Plan: `docs/plans/2026-12-21-c05-comando-integracion-tablero.md`.

## Contexto

La tarjeta c05 une las piezas anteriores en un comando: la vista previa sin red (c02), el mapa tarjeta-tablero (c03) y el motor de escritura a Trello (c04). El comando refleja las tarjetas admitidas del repositorio en una lista de Trello, en una sola dirección (del repositorio al tablero), con una pregunta por escritura (FR-04) y sin prometer Planner (FR-09, AC-09). Respeta NFR-02 (peticiones salientes sólo con la respuesta del usuario), NFR-03 y NFR-07 del PRD. Esta nota fija lo decidido; el medio de escritura (API directa, no un conector) ya lo decidió la nota `2026-12-19-medio-escritura-trello.md`, y el formato del mapa, la nota `2026-12-21-mapa-tarjetas-tablero.md`.

Nada de lo que sigue se ha comprobado contra un Trello real: las pruebas usan un servicio simulado y un transporte inyectado.

## Decisiones previas al plan

- **D1, credenciales.** Las dos variables de entorno del usuario, `SYNCLAYER_TRELLO_KEY` y `SYNCLAYER_TRELLO_TOKEN`. Nunca en el repositorio, nunca en el chat, nunca en un archivo. Sólo las lee `sl_cli` en una función (`_board_credentials`), y las entrega a `sl_trello.read_credentials` como un objeto opaco.
- **D2, destino y mapa.** El id de la lista de destino vive en `docs/product/board.json` (`{"schema": 1, "list": "<24 hexadecimales>"}`) y el mapa en `docs/product/board-map.json`, los dos versionados. Consecuencia aceptada: los ids de lista y de tarjeta de Trello son visibles en un repositorio público; ningún secreto cabe en su formato.
- **D9 de c04, un «No» termina la invocación.** Una respuesta que no sea la afirmativa a la pregunta de una escritura (`No escribir`, una respuesta libre, la falta de `AskUserQuestion`) da código 0 y cero escrituras: `sync_step` devuelve `declined` y la skill se detiene. Ninguna respuesta vale para más de una escritura. En c05, un «No» termina la skill sin invocar `sl_cli`; si un `declined` llegara a `sl_cli` (huella que no coincide) sale exit 1 con `MSG_BOARD_WRITE_CHANGED`: el código 0 de `declined` es de la semántica del motor (c04), no de la CLI.
- **Prueba real.** La prueba contra un tablero descartable del propietario (V1 a V5) se hace ANTES de usar el comando con un tablero real, aparte de esta tarjeta y fuera del conteo.

## Decisiones del plan (E1 a E10)

Todas son la opción recomendada del plan.

- **E1 (cómo corre la red): a.** Subcomando `board` de `sl_cli` que importa `sl_trello` SÓLO dentro de dos funciones (`_board_credentials` y `_board_engine`), nunca a nivel de módulo; los demás subcomandos no cargan el motor ni abren red. El lanzador pasa las dos variables SÓLO cuando el subcomando es `board` (`BOARD_ENV_NAMES`). Los hijos de PowerShell nunca las reciben. Alternativas descartadas: un script aparte (duplica la resolución del proyecto, que es una barrera) y un hijo de red por `run_job` (no hay forma limpia de pasarle las filas).
- **E2 (nombre): a.** `/sl-board` y `/synclayer-board`, subcomando `board`: neutro respecto al servicio.
- **E3 (NFR-02: la lectura usa red y credenciales): a.** Una pregunta propia antes de leer, con huella de lectura. Su respuesta cubre las lecturas de esa invocación (la primera y las relecturas tras cada escritura); cada escritura sigue teniendo su pregunta.
- **E4 (tarjeta mapeada archivada en Trello): a.** Aviso: se salta sólo esa clave (ni se escribe sobre ella ni se recrea mientras siga su entrada en el mapa) y el resto sigue. Cambia `board_view` y `_view` de c04 (`archived` pasa de problema a aviso). Si el usuario borra su entrada del mapa, la tarjeta se recrea.
- **E5 (emparejado por marcador sin cambios): a.** No se guarda solo: se re-empareja en memoria en cada lectura, la salida lo dice (`Emparejada sin guardar`) y se guarda con la siguiente escritura confirmada, con su huella.
- **E6 (notas que `release notes` rechazaría, o vista previa recortada): a.** Falla cerrado: sin huella de lectura y nada se envía. Un `HISTORY.md` con problemas bloquea la sincronización hasta corregirlo.
- **E7 (alta y cambio de tablero): a.** `board init LISTA` en dos pasos con huella, sólo si `board.json` no existe. Cambiar de lista es manual: borrar `board.json` y vaciar el mapa (con un mapa lleno, las tarjetas quedarían en otra lista y darían `moved`).
- **E8 (órdenes de git): a.** Lista cerrada propia de la skill, `BOARD_ALLOWED` (seis líneas: `git branch --show-current`, `git status --porcelain=v1 --untracked-files=all` y el `add` y el `commit` de `board.json` y de `board-map.json`), con los mensajes `product: board init` y `product: board map <clave>`. `GIT_LINES` (22) no cambia.
- **E9 (archivos gestionados de reglas y guía): a.** `rules/agentes.md` y `docs/agentes.md` se actualizan (enumeraciones y conteos) y se regenera el manifiesto; si no, la guía instalada diría «doce comandos».
- **E10 (paginación y `LIST_SUSPECT`): a.** Se mantiene el tope de 50 y se falla cerrado; la lectura imprime cuántas tarjetas hay. Se revisa tras la prueba real (V3). Pedir un `limit` explícito se descartó: es un parámetro no confirmado.

## Consecuencias

- El lanzador (archivo gestionado) cambia: acepta `board` y pasa las dos variables sólo a ese subcomando. El manifiesto se regenera y hay que reinstalar con `install.ps1`; el lanzador instalado rechaza `board` hasta entonces.
- Conteos: 39 archivos gestionados, árbol instalado de 41 y veintiséis skills; doce subcomandos y trece comandos.
- `sl_cli` pasa a poder abrir red, pero sólo en `board read` y `board write`; una prueba con el hook de eventos del intérprete comprueba que `status`, `backlog`, `sprint` y `release` no cargan `sl_trello` ni abren red.
- La huella no es una confirmación del usuario (H1): la barrera real es el texto de la skill y el permiso de la herramienta (la regla `permissions.ask` sobre `*--confirm*` cubre `board`; sin verificar, G1).
- Una sincronización inicial de N tarjetas son N preguntas (FR-04): es un requisito, no un defecto.

## Lo que sigue abierto

- M1 de la revisión de seguridad: las variables las hereda toda orden de la sesión y todo proceso que esta lance. Mitigación documentada (token de expiración corta, alcance mínimo, tablero dedicado, definirlas sólo en la consola de la sesión, reglas `permissions.deny` o `ask` opcionales sobre `SYNCLAYER_TRELLO`, `env` y `printenv`), no un control.
- Callejón de diseño de D3 de c04: todas las tarjetas viven en una lista y desde 50 no se crean más; falla cerrado y sin pérdida de datos.
- V1 a V5 contra un Trello real (TLS y errores reales, paginación y archivadas, ida y vuelta de `name` y `desc`, el 429 real, visibilidad inmediata de una tarjeta nueva): sin verificar.
- Que la herramienta de shell de Claude Code herede las variables definidas antes de abrir la sesión: sin verificar.
- Cómo obtiene el usuario el id de la lista (por ejemplo, de la exportación JSON del tablero): sin verificar.
- Planner (FR-09): fuera de alcance. Si se aborda, será trabajo posterior y condicionado, no una función de esta tarjeta.
