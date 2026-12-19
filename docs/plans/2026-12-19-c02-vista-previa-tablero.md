# Plan: tarjeta c02, vista previa sin red de los campos del tablero

Fecha: 2026-12-19. Rama: `card/s1-c02-vista-previa-tablero`. Requisitos: FR-01, FR-02 (y NFR-02, NFR-03, NFR-04); criterios AC-01 y AC-03 del PRD.
Fuentes leídas como datos: `docs/product/cards/c02-vista-previa-tablero.md`, `docs/product/PRD.md`,
`docs/decisiones/2026-12-19-medio-escritura-trello.md`, `CLAUDE.md`, `tools/sl_cli.py`, `tools/sl_product.py`, `synclayer/launcher.py` y
las pruebas citadas abajo. Este plan no cambia `docs/product/` (ninguna tarea toca esa carpeta: un diff de una rama `card/` que la toque
es un hallazgo Important).

## 1. Objetivo y fuera de alcance

**Objetivo.** Un módulo puro (sin red, sin E/S) que calcula, por tarjeta, sólo estos campos: título, estado, puntos, medida de
tokens y, si la tarjeta pertenece a una release, la versión y las notas de esa release. Una forma nueva de sólo lectura de
`tools/sl_cli.py` imprime esa vista previa. Los cuatro criterios de la tarjeta:

1. Prueba con texto marcado en cuerpo y criterios: la vista previa lista sólo los campos permitidos y el texto marcado no aparece.
2. Prueba con `sys.addaudithook`: la vista previa no abre ninguna conexión de red.
3. Prueba con `sys.addaudithook`: el subcomando nuevo no produce eventos de escritura.
4. Las pruebas del módulo pasan con `python -B -m unittest` por módulo.

**Fuera de alcance.** Escribir en Trello y cualquier petición saliente (c03/c04). Correspondencia de tarjetas (FR-07) e idempotencia
(FR-08). Credenciales. La skill y la documentación de usuario del comando (c05, «comando de usuario ... y su documentación»), salvo lo
que exija la decisión D3. Cambiar `product.json`, tarjetas o `HISTORY.md`.

## 2. Supuestos

- S1. Fuente de verdad: `docs/product/product.json` (estado, puntos, medida, release de cada tarjeta) y el archivo de la tarjeta sólo
  para el título. Se listan las tarjetas que figuran en `state["cards"]` (admitidas), en orden de número de clave. Las tarjetas nuevas
  sin admitir no salen.
- S2. Estado visible = `sl_product.STATUS_OF_STATE[entry["state"]]` (la forma de la línea espejo: `Backlog`, `To Do`, ...), no la línea
  `status:` del archivo.
- S3. La release de una tarjeta es `entry["release"]` (una versión `X.Y.Z` o `None`; ver `sl_product.py`, líneas 691, 838 y 1187).
  Las notas son el cuerpo de `## [X.Y.Z]` de `HISTORY.md`, con la misma regla que `release notes`: `_history_read` y
  `_release_notes_body` de `sl_cli`, tope `RELEASE_NOTES_BODY_MAX`, y rechazo de caracteres ocultos como en `release notes`.
- S4. La clave de la tarjeta (`c02`) se imprime como identificador de fila. No se imprime el ID (`s1-c02-<slug>`), que contiene el slug y
  coincide con el sufijo de la rama (FR-02 prohíbe ramas). Ver D5.
- S5. Falla cerrado (NFR-03): `product.json` ilegible o inválido, o una tarjeta admitida cuyo archivo no se puede leer o no es válido,
  dan exit 1 con mensaje fijo y sin vista previa parcial. Las notas que faltan o no se pueden usar NO detienen: la fila dice el estado de
  las notas (ver 3.3). Lo marca la pregunta abierta P1.
- S6. La línea `Alcance: proyecto <ruta>` (marco de `sl_cli`, como en `backlog` y `release`) va fuera de la vista previa. Los campos del
  tablero son sólo las líneas con el prefijo `| `; ninguna de esas líneas contiene una ruta.

## 3. Diseño

### 3.1 Reparto de responsabilidades

- `sl_cli` lee (con las funciones ya existentes) y valida: `_backlog_load(root)` (PRD, estado y tarjetas; ya descarta descripción y
  criterios con `CARD_BULK`), `_history_read(root)` y `_release_notes_body(text, version)`. Imprime con `_say`, `visible_escapes` y el
  prefijo `| `.
- El módulo nuevo recibe datos ya en memoria y devuelve la lista de filas. No importa `os`, `io`, `socket`, `urllib`, `http`,
  `subprocess`, `shutil`, `ctypes` ni nada de `tests/`. No lee ni escribe nada.

Opciones consideradas para el módulo:

| Opción | Pros | Contras |
|---|---|---|
| A. Funciones nuevas dentro de `tools/sl_product.py` | Sin import nuevo en `sl_cli` | `sl_product` ya tiene una sección de E/S (`read_area_file`, `write_area_file`): «puro» no se puede verificar por módulo |
| B. Módulo nuevo `tools/sl_board.py` que importa constantes de `sl_product` | Pureza verificable por AST y por hook; reutiliza `STATUS_OF_STATE` y `TOKEN_FIELDS` sin copias | El import arrastra `os` al proceso (no es E/S, pero el verificador debe limitar qué atributos de `sl_product` usa) |
| C. Módulo nuevo autocontenido, con copias de las constantes atadas por prueba | Ningún import de proyecto | Duplicación; patrón de `ui_config`, más mantenimiento |

Elegida: **B** (sujeta a D4). Una lista cerrada de atributos de `sl_product` permitidos (`STATUS_OF_STATE`, `TOKEN_FIELDS`,
`valid_key`, `VERSION_RE`) la fija un verificador AST con mutantes ejecutados, como los demás verificadores del repositorio.

### 3.2 Interfaz del módulo (exacta)

```python
# tools/sl_board.py
FIELDS = ("key", "title", "status", "points", "tokens", "release")   # orden fijo de cada fila
RELEASE_FIELDS = ("version", "notes", "notes_state")
NOTES_STATES = ("ok", "absent", "too_big", "hidden_chars", "history_unreadable")

def preview_rows(state, cards, notes):
    """state: dict validado de product.json. cards: clave -> dict de la tarjeta (lo que sea que traiga, p. ej. el de
    parse_card con descripcion y criterios): solo se toma "title". notes: version -> (notes_state, texto o None).
    Devuelve una lista de dicts con EXACTAMENTE las claves de FIELDS (release: None o un dict con EXACTAMENTE
    RELEASE_FIELDS), ordenada por numero de clave. Lanza BoardError(reason) con reason de lista cerrada
    (`missing_card`, `bad_state`) si falta el titulo de una clave del estado. Pura: sin E/S."""
```

- `points`: entero o `None` según D6.
- `tokens`: según D1 (recomendado: `sum(measure[f] for f in TOKEN_FIELDS)` o `None` si `measure` es `None`).
- `notes`: el texto sólo con `notes_state == "ok"`; en otro caso `None`.

### 3.3 Salida de la forma nueva (propuesta; nombre según D2)

```
Alcance: proyecto <ruta>
| c01 | <titulo> | Done | 3 puntos | 12345 tokens | release 1.1.0
| c02 | <titulo> | In Progress | 5 puntos | sin medir | sin release
| Notas de la release 1.1.0:
| <linea de las notas>
| ...
Fin de la vista previa: N lineas
```

- Cada línea con `| ` pasa por `visible_escapes`. Las notas se imprimen una vez por release referida (el módulo las da por tarjeta;
  imprimir una vez evita duplicar texto, la correspondencia por tarjeta queda en la columna `release`).
- Notas no utilizables: `| Notas de la release X.Y.Z: ausentes` (o `demasiado grandes`, `con caracteres ocultos`, `HISTORY.md no se
  pudo leer`), sin cuerpo.
- Cierre `Fin de la vista previa: N lineas` (patrón de `backlog` y `clear show`). Tope de salida: decidir si se recorta como el
  tablero (24000 caracteres); ver P2.
- Nunca imprime: cuerpo, criterios, slug, ID, rama, requisito, prioridad, dependencias, sprint, ni contenido de otros archivos.

### 3.4 Efectos

- Datos: ninguno; no hay migración ni cambio de esquema de `product.json`.
- Interfaz pública: una forma nueva de `sl_cli` (y, según D3, del lanzador).
- Rendimiento: lineal en tarjetas; una lectura de `HISTORY.md` (tope 8 MiB existente).
- Seguridad: la salida es la lista blanca que c03 enviará a un tercero (FR-02). Revisión de `hector` en T4.

## 4. Decisiones del propietario

**D1. Qué es la «medida de tokens».**
- (a) Suma de los cuatro `TOKEN_FIELDS` de `entry["measure"]`, acumulada por tarjeta. **Recomendada**: es lo que guarda `product.json`
  (supuesto del PRD: «tal cual, sin recalcularlo») y lo que ya usan la columna Tokens del registro de cierre
  (`sl_product.py`:1431) y `tokens_per_point` (:1363). Consecuencia: una tarjeta arrastrada trae tokens de sprints previos.
- (b) Sólo `input_tokens + output_tokens`. Consecuencia: cifra distinta del registro de sprint; confunde al comparar.
- (c) Sólo lo medido en el sprint en curso. Consecuencia: `product.json` no guarda tokens por tarjeta y sprint (sólo
  `measured_tokens` del sprint entero); exigiría cambiar el esquema y `measure`: fuera del alcance de c02.

**D2. Nombre de la forma.**
- (a) `backlog preview`. **Recomendada** si D3 = (a): es una forma de un subcomando existente, cabe en el alfabeto del lanzador sin
  cambiarlo y no choca con la palabra «tablero», que ya usa la salida de `backlog` sin argumento.
- (b) `board` como subcomando nuevo. Consecuencia: «board» se traduce como «tablero» y choca con el tablero de `backlog`.
- (c) `preview` como subcomando nuevo. Consecuencia: genérico; no dice de qué es la vista previa.

**D3. Dónde se da de alta.** Hallazgo que pesa: varias pruebas fijan hoy `sl_cli.COMMANDS == launcher.SUBCOMMANDS` con 11 elementos
(`tests/test_phase8_readme.py`:869-871, `tests/test_phase13a_docs.py`:527-534, `tests/test_phase13b_docs.py`:471-483,
`tests/test_phase13_agents.py`:807-824, `tests/test_phase10_docs.py`:354) y además que `build_commands.COMMANDS` = subcomandos más
`handoff` (cada subcomando tiene skill).
- (a) Forma nueva de un subcomando existente (`backlog preview`), sin tocar `COMMANDS` ni el lanzador. **Recomendada**: ningún archivo
  gestionado cambia (no se regenera el manifiesto), ningún conteo cambia, el lanzador instalado ya la acepta (`preview` cabe en
  `[a-z0-9_/-]`), y la skill y la documentación de usuario quedan para c05. Consecuencia: el criterio 3 dice «subcomando nuevo»: se
  interpreta como forma nueva; el propietario debe aceptarlo.
- (b) Subcomando nuevo sólo en `sl_cli`. Consecuencia: rompe las pruebas de arriba (sl_cli y lanzador deben ser iguales). No viable sin
  cambiar esas pruebas a propósito.
- (c) Subcomando nuevo en `sl_cli` y en `launcher.SUBCOMMANDS`. Consecuencia: archivo gestionado (manifiesto regenerado), «doce
  subcomandos» en README, `CLAUDE.md`, `docs/agentes.md` y cinco archivos de pruebas, más una 10.ª llamada a
  `_resolve_project(args.cwd, target)` (`tests/test_sl_project.py` cuenta 9) y, por el invariante de skills, una skill nueva: absorbe c05
  dentro de c02 (de 5 puntos pasa a bastante más).

**D4. Módulo.** (a) `tools/sl_board.py` importando constantes de `sl_product` (opción B de 3.1). **Recomendada**. (b) autocontenido con
copias atadas por prueba. (c) dentro de `sl_product`. Consecuencia de (c): la pureza no se verifica por módulo. El nombre `sl_board`
es interno (no lo ve el usuario); si D2 elige otra palabra, se puede llamar `sl_preview`.

**D5. Identificador de fila.** (a) La clave `c02`. **Recomendada**: c03 la necesita para emparejar (FR-07) y no es ruta ni rama.
(b) Ninguno. Consecuencia: la vista previa no se puede comparar con el tablero en c03/c04. (c) El ID `s1-c02-<slug>`. Consecuencia:
es el sufijo de la rama `card/<ID>`; contradice FR-02.

**D6. «Puntos» de una tarjeta sin sprint.** `product.json` pone `points` a `None` en backlog y al arrastrar o cancelar
(`sl_product.py`:1080, 1123, 1314). (a) `entry["points"]` y «sin puntos» si es `None`. **Recomendada**: una sola fuente (S1).
(b) Caer a `estimate` del archivo. Consecuencia: dos fuentes para un mismo campo; la cifra del tablero cambiaría al entrar en sprint.

**D7. Notas de release tal cual.** FR-01 las permite, pero las entradas de `HISTORY.md` suelen nombrar rutas y archivos (FR-02 prohíbe
«rutas o contenido de otros archivos»). (a) Tal cual, con las comprobaciones de `release notes` (tope y caracteres ocultos).
**Recomendada**: el PRD dice «como en `release notes`» y el GitHub Release ya las publica igual. (b) Recortadas o filtradas.
Consecuencia: inventa una regla de filtrado de rutas frágil. Conviene que el propietario confirme la lectura de FR-01 frente a FR-02.

## 5. Tareas

Todas las tareas tocan `tests/test_rename.py` o `tests/test_ui_static.py` en algún punto: **son secuenciales** (un solo agente que
escribe a la vez). Las rutas son las de D3 = (a), D2 = (a), D4 = (a); si el propietario elige otra cosa, ver la nota de T2.

### Fase 1: módulo puro

**T1. Módulo `tools/sl_board.py` y sus pruebas.**
- Objetivo: `preview_rows` de 3.2, puro.
- Archivos: crear `tools/sl_board.py` (ASCII, sólo biblioteca estándar, docstring en español sin acentos) y `tests/test_sl_board.py`
  (ASCII, sin nombres de agente). Modificar `tests/test_rename.py` (añadir `test_sl_board.py` a `PARAMETRIZED`) y
  `tests/test_ui_static.py` (`NoHiddenChars.files`: `tools/sl_board.py` y `tests/test_sl_board.py`).
- Pasos: escribir primero las pruebas en rojo; implementar; fixtures con `tests/product_ref.py` (`pr.state_dict`, `pr.card_text`) y
  `sl_product.parse_card` para obtener el dict completo de la tarjeta (con descripción y criterios).
- Pruebas (clase y caso):
  - `Fields`: cada fila tiene exactamente `FIELDS`; `release` es `None` o exactamente `RELEASE_FIELDS`; orden por número de clave
    (`c2` < `c10`).
  - `Marker` (criterio 1, nivel módulo): tarjeta con un marcador único (p. ej. `ZQXMARK`) en descripción, criterios, slug, requisito y
    rama; `repr(preview_rows(...))` no contiene el marcador; el título sí sale.
  - `Measure`: `None` da `tokens None`; la suma es la de los cuatro `TOKEN_FIELDS` (según D1); `agent_seconds`, `requests` y `calls`
    no salen.
  - `Release`: tarjeta sin release; con release y notas `ok`; con `notes_state` distinto de `ok` el texto es `None`; versión de una
    release que no está en `notes` da `absent`.
  - `Errors`: título ausente para una clave del estado da `BoardError("missing_card")`; motivo de lista cerrada; el mensaje no repite
    datos.
  - `Purity` (criterio 2, nivel módulo): subproceso `python -I -B` con un `sys.addaudithook` cuyo `WATCH` incluye `open`, `os.`,
    `socket.`, `urllib.`, `http.client.`, `subprocess.`, `shutil.`, `ctypes.`, `import`; se arma DESPUÉS de importar `sl_board` y se
    llama `preview_rows` sobre un corpus; se exige `events == []` (patrón de `tests/test_sl_product.py`:1678-1711).
  - `Static`: verificador AST `board_problems(text)` con mutantes EJECUTADOS: imports sólo de la lista cerrada (`re`, `sl_product`);
    atributos de `sl_product` sólo `STATUS_OF_STATE`, `TOKEN_FIELDS`, `valid_key`, `VERSION_RE`; sin `open`, `exec`, `eval`,
    `__import__`, `getattr` con texto, `globals`. Es defensa en profundidad; la garantía es `Purity`.
- Verificación: `python -B -m unittest tests.test_sl_board`, `python -B -m unittest tests.test_rename`,
  `python -B -m unittest tests.test_ui_static.NoHiddenChars`.
- Criterios de aceptación: los tres comandos salen OK; `tools/sl_board.py` es ASCII; cada mutante de `Static` y de `Purity` (p. ej. un
  `import socket` o un `open(...)` inyectado) hace fallar su verificador por el motivo esperado.
- Dependencias: D1, D4, D5, D6 decididas. Seguridad: no (sin E/S).

### Fase 2: forma de sólo lectura en `sl_cli`

**T2. `sl_cli backlog preview` (nombre según D2).**
- Objetivo: imprimir la vista previa de 3.3 sin escribir, sin procesos y sin red.
- Archivos: modificar `tools/sl_cli.py` (import de `sl_board` dentro del bloque `try` de carga, líneas 192-204, junto a `sl_product`;
  `_backlog_mode_arg` acepta `preview`; validación en `main` (sin clave ni `--confirm` con `preview`: exit 2 antes de leer); rama en
  `cmd_backlog` antes del análisis de admisión; función nueva `_backlog_preview(root, info)` que usa `_release_load` o el estado de
  `_backlog_load`, `_history_read`, `_release_notes_body`, `RELEASE_NOTES_BODY_MAX` y la comprobación de caracteres ocultos de
  `release notes`; mensajes nuevos `MSG_PREVIEW_*` fijos, sin rutas ni eco, sin imperativos que rechace `tests/test_commands.py`).
  Crear `tests/test_sl_board_cli.py` (en `PARAMETRIZED` y en `NoHiddenChars`).
- Pruebas:
  - `MarkerEndToEnd` (criterio 1, AC-01): proyecto temporal (`test_sl_backlog.Base`) con dos tarjetas admitidas; marcadores en
    descripción, criterios, slug, requisito, el PRD, una sección de `HISTORY.md` de otra versión y el nombre de la rama; una tarjeta con
    release y notas. Las líneas `| ` traen sólo clave, título, estado, puntos, tokens, release y notas; ningún marcador aparece en
    stdout ni en stderr; la ruta del proyecto no aparece en ninguna línea `| `.
  - `NoWrite` (criterio 3): `tc.AUDIT_WRAPPER` (eventos de escritura, borrado y proceso de `tests/test_sl_cli.py`:2310-2313) sobre
    `backlog preview`; `events == []` y exit 0; además una instantánea del árbol (`snapshot()`) antes y después es igual.
  - `NoNetwork` (criterio 2, AC-03): el mismo envoltorio con `WATCH` ampliado por sustitución de texto (patrón de
    `tests/test_sl_release.py`:1798) con `socket.__new__`, `socket.connect`, `socket.getaddrinfo`, `socket.bind`, `urllib.Request` y
    `http.client.connect`; `events == []`. Control de mutación: un `sl_cli` parcheado que abre un socket a `127.0.0.1` dentro de la forma
    hace que la prueba falle (demuestra que el hook ve la red).
  - `Errors`: sin `product.json` (exit 1, mensaje fijo); tarjeta admitida sin archivo (exit 1); `HISTORY.md` ausente (exit 0, notas
    `ausentes`); notas con U+202E (exit 0, `con caracteres ocultos`, sin cuerpo); notas sobre el tope (`demasiado grandes`);
    `backlog preview c01` y `backlog preview --confirm <12 hex>` dan exit 2 antes de leer (sin eventos).
  - `Launcher`: `launcher.args_valid(["backlog", "preview"])` es verdadero (sin cambiar el lanzador).
  - Contrato: `tests.test_sl_cli` (`ModuleContract`: `write_problems`, `os_problems`, `process_problems`, `scandir_problems`,
    `unlink_problems`, `ctypes_problems`, `cwd_problems`, `import_problems`) sigue verde sin relajar ninguna lista; `tests.test_sl_project`
    sigue contando 9 llamadas a `_resolve_project(args.cwd, target)`.
- Verificación: `python -B -m unittest tests.test_sl_board_cli`, `python -B -m unittest tests.test_sl_backlog`,
  `python -B -m unittest tests.test_sl_cli` (tarda unos 10 min: por tandas de clases si hace falta),
  `python -B -m unittest tests.test_sl_project`, `python -B -m unittest tests.test_sl_release`,
  `python -B -m unittest tests.test_rename`, `python -B -m unittest tests.test_ui_static.NoHiddenChars`,
  `python -B tools/build_manifest.py --check` (debe salir 0: ningún archivo gestionado cambió).
- Criterios de aceptación: todo lo anterior OK; `git diff --name-only` no lista nada bajo `docs/product`, `synclayer/` ni `skills/`;
  `backlog` sin argumento produce la misma salida que antes (prueba de regresión en `tests/test_sl_backlog.py` existente, sin cambios).
- Dependencias: T1; D2, D3, D7. **Seguridad: sí** (entrada del repositorio que se mostrará a un tercero; FR-02).
- Nota: con D3 = (c), T2 suma `synclayer/launcher.py` (`SUBCOMMANDS`), `python -B tools/build_manifest.py`, una plantilla y dos skills
  (`tools/commands_src/`, `python -B tools/build_commands.py`), `tests/managed_ref.py` y los cinco archivos de pruebas de documentación;
  conviene entonces partirla en T2a (sl_cli) y T2b (lanzador, skill, conteos) y re-estimar la tarjeta.

**T3. Revisión de código por tarea (`salomon`) de T1 y T2.**
- Objetivo: revisión independiente del diff contra el requisito (FR-01, FR-02, criterios 1 a 4), sin la conclusión del implementador.
- Archivos: ninguno (sólo lectura). Corre sólo las pruebas del área: `tests.test_sl_board` y `tests.test_sl_board_cli`.
- Criterio de aceptación: sin Critical ni Important abiertos; si los hay, `sindri` corrige y `salomon` vuelve a revisar.
- Dependencias: T2. Puede ir en paralelo con T4 (ninguno escribe).

**T4. Revisión de seguridad (`hector`).**
- Objetivo: confirmar la lista blanca de campos (FR-02) antes de que c03 envíe datos fuera: que ningún camino lleve cuerpo, criterios,
  slug, ID, rama, ruta o contenido ajeno a las líneas `| `; caracteres ocultos y escapes; notas de `HISTORY.md` (D7) como dato no
  confiable; ausencia de red y de escritura; mensajes sin eco.
- Archivos: ninguno; `hector` no ejecuta nada.
- Criterio de aceptación: sin Critical, High ni Medium abiertos; los Low se corrigen o se documentan como límite en T5.
- Dependencias: T2. En paralelo con T3.

### Fase 3: documentación y cierre

**T5. Documentación del cambio.**
- Objetivo: `README.md`, `CLAUDE.md` y `HISTORY.md` al día (regla del repositorio), sin tocar conteos.
- Archivos: `CLAUDE.md` (sección «Comandos»: la forma `python -I -B tools/sl_cli.py --target DIR backlog preview`; un bullet en
  «Comportamientos no obvios» con el contrato: módulo puro, lista blanca, verificadores y límites); `HISTORY.md` (`[Sin publicar]`);
  `README.md` («Flujo de producto»: una línea de la forma, que es sólo lectura y que la skill llega con c05). `docs/agentes.md` y
  `rules/agentes.md` NO cambian (son gestionados; con D3 = (a) no hace falta).
- Pruebas: ejecutar las de documentación vecinas para detectar frases fijadas rotas: `python -B -m unittest tests.test_phase8_readme`,
  `tests.test_phase10_docs`, `tests.test_phase13a_docs`, `tests.test_phase13b_docs`, `tests.test_phase9_docs`, `tests.test_phase12_docs`,
  `tests.test_phase6_docs` (promesas y nombres), `tests.test_levels` (promesas).
- Criterios de aceptación: todas OK; ninguna promesa de ahorro ni porcentaje fuera de las zonas permitidas; ningún «verificado» sobre
  Claude Code real; `build_manifest.py --check` sale 0.
- Dependencias: T3 y T4 cerrados.

**T6. Revisión final (`salomon` sobre el cambio completo) y cierre de la tarjeta.**
- Objetivo: revisión del diff completo `main...card/s1-c02-vista-previa-tablero`; comprobar que no toca `docs/product`.
- Verificación: los módulos de T1, T2 y T5, uno a uno (nunca la suite completa salvo que se pida).
- Criterio de aceptación: sin Critical ni Important; los cuatro criterios de la tarjeta con evidencia (comando y salida). El merge y
  `move done` van por `/sl-sprint next` (lo hace la sesión principal, no este plan).
- Dependencias: T5.

Orden: T1 → T2 → (T3 ∥ T4) → T5 → T6.

## 6. Riesgos

| Riesgo | Mitigación |
|---|---|
| D3 = (c) rompe 5+ archivos de pruebas y arrastra una skill (alcance de c05) | Recomendar (a); si se elige (c), partir T2 y re-estimar antes de empezar |
| Un campo prohibido se cuela (p. ej. el ID por comodidad, o el slug en el título de una fila) | Lista exacta de claves en el módulo (`FIELDS`), prueba de marcadores en módulo y de punta a punta, revisión de `hector` |
| El hook no ve la red (eventos mal elegidos) y la prueba pasa en falso | Control de mutación que abre un socket real a `127.0.0.1` y exige que el hook lo registre |
| `sl_cli` importa `ui_server` (`http.server`, `socket`) al cargar: un hook armado antes del import registra eventos de import | El `WATCH` de red usa eventos de conexión y creación (`socket.__new__`, `socket.connect`, ...), no `import`; se comprueba que hoy `backlog` sin argumento da `events == []` |
| Las notas de `HISTORY.md` traen rutas o texto hostil que irá a un tercero | D7; `visible_escapes` al imprimir; rechazo de caracteres ocultos como en `release notes`; dato, nunca instrucciones (NFR-04) |
| Pruebas vecinas fijan formas de `backlog` (p. ej. un valor desconocido da exit 2) | Correr `tests.test_sl_backlog` completo en T2; ajustar sólo si una prueba fijaba `preview` como inválido, y decirlo |
| Mensajes nuevos con imperativos rechazados por la prueba de mensajes de `tests/test_commands.py` | Redactar en tercera persona («puede ...»); correr `tests.test_commands` en T2 |
| `tests.test_sl_cli` tarda unos 10 min | Correrlo por clases (`ModuleContract`, `AuditedBehavior`) y en serie, sin otros procesos pesados |
| La skill instalada no conoce la forma hasta c05 y la reinstalación | Declararlo en `CLAUDE.md`; la forma sólo se usa por `sl_cli` o el lanzador mientras tanto |

## 7. Preguntas abiertas

- P1. Una tarjeta admitida cuyo archivo no se lee: ¿exit 1 (S5, recomendado, coherente con NFR-03) o una fila con `sin titulo`?
- P2. ¿Tope y recorte de la salida (24000 caracteres como el tablero de `backlog`) o salida completa? Con notas largas puede crecer.
- P3. ¿Se listan las tarjetas canceladas (estado `Cancelled`)? DECIDIDO por el propietario el 2026-12-19: SÍ, se listan con estado
  `Cancelled`, con los mismos campos de la lista blanca; su archivo se lee y se valida como el de una viva (exit 1 con
  `MSG_PREVIEW_CARD` si falta, está repetido, es de otro slug o su espejo difiere). c03 decidirá si las archiva.
- P4. D1 a D7 (sección 4) antes de empezar T1.

## 8. Revisiones de seguridad programadas

- T2 (entrada del repositorio que saldrá a un tercero, FR-02): revisión de `hector` en T4.
- T1 no la necesita por sí sola (sin E/S), pero `hector` la ve dentro de T4.
