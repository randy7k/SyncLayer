# Plan: tarjeta c04, escritura a Trello (motor con transporte inyectable)

Fecha: 2026-12-21. Rama: `card/s1-c04-escritura-trello`. Requisitos: FR-03, FR-04, FR-06 (y NFR-03, NFR-06, NFR-07); criterios
AC-02, AC-05 y AC-06 del PRD. Revisión de seguridad obligatoria (peticiones salientes, secretos, entrada externa).
Fuentes leídas como datos: `docs/product/cards/c04-escritura-trello.md`, `docs/product/PRD.md`,
`docs/decisiones/2026-12-19-medio-escritura-trello.md` (opción B y sus 9 condiciones), `docs/decisiones/2026-12-21-mapa-tarjetas-tablero.md`,
`tools/sl_board.py`, `tools/sl_boardmap.py`, `tests/test_sl_boardmap.py`, `tests/test_sl_board_cli.py`, `synclayer/launcher.py`
(`ENV_NAMES`), `CLAUDE.md` («Comandos», «Convenciones» y los bullets de c02 y c03), el plan de c02 y los hallazgos de `heimdall` y `hermes`
que pasó la sesión principal. Este plan NO cambia nada bajo `docs/product/` (un diff de una rama `card/` que toque esa carpeta es un
hallazgo Important y bloquea el paso a done).

## 0. Decisiones del propietario (antes de empezar T1)

Cada una con opciones y la recomendada primero. Detalle y consecuencias en la sección 4.

| Id | Pregunta | Recomendada | Alternativas |
|---|---|---|---|
| D1 | Nombres de las variables de entorno de las credenciales | (a) `SYNCLAYER_TRELLO_KEY` y `SYNCLAYER_TRELLO_TOKEN` | (b) `TRELLO_API_KEY` y `TRELLO_TOKEN`; (c) una sola variable `SYNCLAYER_TRELLO` con `clave:token` |
| D2 | De dónde sale el id de la lista destino (no es secreto) | (a) archivo versionado que añade c05 (`docs/product/board.json`); c04 sólo recibe `list_id` como parámetro | (b) variable de entorno `SYNCLAYER_TRELLO_LIST`; (c) clave nueva en `board-map.json` (esquema 2) |
| D3 | Qué campo de Trello lleva cada campo de la vista previa | (a) `name` = título; `desc` = bloque fijo con marcador, estado, puntos, tokens, release y notas; una sola lista | (b) además mover entre listas según el estado (`idList` por estado); (c) etiquetas para el estado |
| D4 | Notas de release en `desc` (tope documentado 16384) | (a) se incluyen; si un `desc` pasa el tope, se bloquea TODO el lote antes de la primera petición | (b) se recortan; (c) no se envían (sólo la versión) y `plan_sync` deja de comparar las notas |
| D5 | Recuperación tras un POST con resultado desconocido (timeout, 5xx, conexión cortada) | (a) parar la invocación; toda invocación con creaciones lee antes la lista y empareja por marcador | (b) tras el fallo, un GET inmediato y seguir si empareja; (c) sin recuperación, a mano |
| D6 | Dónde va el marcador con la clave `cNN` | (a) primera línea de `desc` | (b) prefijo en `name` (`[c04] título`) |
| D7 | Cómo entra la comprobación de clave al contrato de tablero de c03 | (a) `plan_sync` NO cambia; función pura nueva `board_view` en `sl_boardmap` | (b) `plan_sync` acepta un `key` opcional en las tarjetas del tablero y lo compara |
| D8 | Plazos, topes y ritmo | (a) los valores de 3.6 | (b) otros valores que fije el propietario |
| D9 | Respuesta «No» a una escritura | (a) esa escritura no se hace y la invocación termina sin más peticiones | (b) se salta y se pregunta la siguiente en la misma invocación |
| D10 | Prueba con servidor local (loopback) | (a) no: conexión simulada en proceso, sin sockets | (b) añadir una clase con un servidor en `127.0.0.1` |

**Resueltas por el propietario (2026-12-21):** D1 a, D2 a, D3 a, D4 a, D5 a, D9 a (`declined`, código 0), D10 a (conexión simulada en
proceso; sin servidor loopback). D6 a, D7 a, D8 a, P1 sí y P3 sí quedan por defecto (recomendadas, sin objeción). P4 cambia: el
propietario abre un tablero de Trello de prueba y se hace una prueba real (V1 a V5) ANTES de c05, con una guía corta que prepara
la sesión principal; las credenciales viajan sólo por las variables de D1, nunca en el repositorio ni en el chat. Las pruebas
automáticas de c04 siguen siendo simuladas y sin red.

## 1. Objetivo y fuera de alcance

**Objetivo.** Un módulo nuevo `tools/sl_trello.py` con el MOTOR de escritura repositorio hacia tablero:

- lector de credenciales sólo desde un mapeo de entorno que recibe como parámetro (D1);
- cliente HTTPS con transporte inyectable, host fijo `api.trello.com`, TLS verificado, sin redirecciones, plazo por petición, tope de
  respuesta, sólo 200 aceptado, JSON estricto, ritmo por debajo de los límites y reintento sólo ante 429;
- lectura del tablero, emparejado por marcador (D5, D6), plan (`sl_boardmap.plan_sync`) y UNA escritura por llamada, sólo tras la
  respuesta afirmativa de una función de confirmación inyectada (sin esa respuesta no hay ninguna petición de escritura);
- persistencia del mapa delegada en una función inyectada, llamada tras CADA creación correcta, antes de cualquier otra petición.

Más una extensión pura de `tools/sl_boardmap.py` (códec de la tarjeta de Trello y `board_view`). Los seis criterios de la tarjeta:

1. Con servicio simulado: sin respuesta afirmativa no se hace ninguna petición.
2. Con credenciales ausentes, respuesta inesperada o plazo vencido: código distinto de 0, mensaje fijo, sin escribir más.
3. Ninguna salida contiene la credencial de prueba.
4. La credencial de prueba no está en el árbol versionado tras una sincronización simulada.
5. Cada petición lleva plazo y tope de tamaño de respuesta.
6. Las pruebas del módulo pasan con `python -B -m unittest` por módulo, sin red.

**Fuera de alcance (c05).** El comando de usuario, la skill y su pregunta con `AskUserQuestion`, la E/S de
`docs/product/board-map.json` (y de `board.json` si D2 = a), el alta en `sl_product.area_rel_kind`, el paso de las variables de entorno por
el lanzador, la documentación de usuario. Leer del tablero para cambiar `docs/product/` (prohibido por FR-03). Borrar o archivar tarjetas.
Publicar releases.

## 2. Supuestos

- S1. «La orden» de los criterios 2 y 3 se interpreta en c04 como la función de entrada del motor (`sync_step`), que devuelve un resultado
  con `code` (0 o 1) y un mensaje fijo; el comando de c05 sale con ese código. c05 repite estas pruebas de punta a punta. Ver P1.
- S2. Las filas son la salida de `sl_board.preview_rows` y son la única fuente de lo que se envía (FR-03): el motor no recibe ni lee
  tarjetas, `product.json` ni `HISTORY.md`.
- S3. Un id de Trello válido es el de c03: 24 hexadecimales en minúscula (`sl_boardmap.valid_trello_id`). Sólo es un ejemplo de la
  documentación, no una regla: si Trello devolviera otra forma, el motor falla cerrado (seguro, nunca escribe a ciegas). Se aplica también
  al `list_id`.
- S4. Todo lo marcado «no confirmado» por `hermes` se trata como DESCONOCIDO: parámetros `fields`, `limit` y paginación de
  `GET /1/lists/{id}/cards`, forma de los errores salvo 429, `Retry-After`, normalización de `name` y `desc`, redirecciones, tamaños.
- S5. La confirmación de cada escritura la hace el usuario fuera del proceso (skill de c05). En c04 es una función inyectada
  `confirm(info) -> bool`; sólo el `True` exacto (`type(x) is bool`) cuenta como afirmativa.
- S6. `sl_cli` no importa `sl_trello` en esta tarjeta (sus guardas estáticas de proceso y red sólo miran `tools/sl_cli.py`; una prueba lo
  fija como en c03). Cómo lo ejecuta c05 queda para c05 (ver 3.9).

## 3. Diseño

### 3.1 Reparto

| Pieza | Archivo | Pura | Qué hace |
|---|---|---|---|
| Códec de tarjeta | `tools/sl_boardmap.py` | sí | fila de la vista previa a `{"name", "desc"}` y vuelta |
| `board_view` | `tools/sl_boardmap.py` | sí | tarjetas leídas de Trello + mapa -> tablero para `plan_sync`, emparejados y problemas |
| `plan_sync`, `describe` | `tools/sl_boardmap.py` | sí | SIN CAMBIOS (D7 = a) |
| Credenciales, cliente, motor | `tools/sl_trello.py` (nuevo) | no | red, plazos, topes, confirmación, persistencia delegada |

Opciones para el lugar del códec y `board_view`: (A) en `sl_boardmap` (pureza ya verificada por su clase `Purity`, mismo dueño del
formato de c03) o (B) en `sl_trello` (todo lo de Trello junto, pero mezclado con red: la pureza no se verifica por módulo).
Elegida: **A**.

### 3.2 Correspondencia de campos (D3 = a, D4 = a, D6 = a)

Sólo campos de Trello confirmados: `name`, `desc` (máx. 16384), `idList`, `closed`. Nada de etiquetas, fechas, posiciones ni campos
personalizados (no confirmados o no pedidos).

- `name` = `title` de la fila, tal cual.
- `desc` = este bloque exacto (LF, sin espacios finales; cada línea fija en ASCII; las notas, tal cual). La columna derecha explica la
  línea y no forma parte del texto:

```
synclayer-card: c04
estado: In Progress
puntos: 5                      | "puntos: sin puntos"
tokens: 12345                  | "tokens: sin medir"
release: 1.1.0                 | "release: sin release"
notas: ok                      | sólo con release; valor de sl_board.NOTES_STATES
---                            | sólo con notas: ok
<notas tal cual>               | sólo con notas: ok
```

- `render_card(row) -> {"name": str, "desc": str}`: valida la fila (forma de `sl_board.FIELDS`, `_row_ok`) y lanza
  `MapError("desc_too_big")` si `len(desc) > DESC_MAX` (16384) o `MapError("bad_input")`.
- `parse_card(name, desc) -> (key, fields)`: inversa ESTRICTA. `fields` tiene exactamente `BOARD_FIELDS`. Un `desc` que no empieza por
  `synclayer-card: ` devuelve `None` (tarjeta ajena). Un `desc` con marcador pero con cualquier otra desviación (línea de más o de menos,
  valor fuera de lista, entero con signo o ceros a la izquierda, CR, versión inválida, estado de notas incoherente) lanza
  `MapError("bad_card_text")`. Propiedad exigida por prueba: `parse_card(**render_card(row)) == (row["key"], fila sin key)` para todo el
  corpus, y `render_card` nunca produce algo que `parse_card` rechace.
- Lo que el códec nunca pone: rutas, ID `s1-cNN-<slug>`, rama, cuerpo, criterios, requisito (FR-02 de c02 sigue valiendo).

### 3.3 `board_view` y el emparejado (D5 = a, D7 = a): cambios en `tools/sl_boardmap.py`

```python
MATCH_REASONS = ("key_mismatch", "ambiguous_match", "id_taken", "bad_card_text", "archived")

def board_view(mapping, cards):
    """mapping: dict validado (parse_map). cards: lista de {"id", "name", "desc", "closed"} ya con tipos exactos (los da
    sl_trello tras validar la respuesta). Devuelve {"board": {id: dict con BOARD_FIELDS}, "matches": {clave: id},
    "problems": [(motivo de MATCH_REASONS, clave)]}. Pura; MapError("bad_input") ante forma inesperada."""
```

Reglas (todas fallan cerrado: un problema bloquea toda escritura de la invocación):

- Tarjeta sin marcador: se ignora su contenido (como en c03). Su id debe seguir siendo válido o `bad_input`.
- Tarjeta con marcador `cNN` cuyo id está en el mapa con OTRA clave: `key_mismatch` (nadie puede redirigir una clave a otra tarjeta).
- Tarjeta con marcador cuyo id está en el mapa con su clave: entra en `board` (sin `key`) salvo `closed` verdadero (`archived`: no se
  escribe sobre una tarjeta archivada; si su id falta del tablero, `plan_sync` dará `missing_board_card`).
- Clave SIN entrada en el mapa y exactamente una tarjeta abierta con su marcador cuyo id no está en el mapa: `matches[clave] = id`
  (recuperación tras un POST perdido o un corte entre el POST y la persistencia). Dos o más: `ambiguous_match`. Su id ya en el mapa con
  otra clave: `id_taken`.
- Marcador con texto inválido en una tarjeta que importa (mapeada o candidata): `bad_card_text`.

Después `plan_sync(rows, mapping ∪ matches, board)` sin cambios. `plan_sync` NO cambia y el caso de `tests/test_sl_boardmap.py` (línea
433, `dict(good, key="c01")` es `bad_board_card`) sigue igual: la clave nunca entra al tablero de `plan_sync`.

Opción descartada (D7 = b): dejar que `plan_sync` acepte `key`. Cambia un contrato revisado y fusionado, y sus pruebas; además el
emparejado (claves sin mapa) no cabe en `plan_sync`, que sólo mira claves mapeadas.

Pruebas que cambian en `tests/test_sl_boardmap.py`: sólo se AÑADEN clases (`Codec`, `BoardView`); `Static` y `Purity` amplían su corpus a
las funciones nuevas; la lista de importaciones permitidas sigue (`json`, `sl_board`, `sl_product`).

### 3.4 Lectura del tablero (sólo GET; no lleva pregunta: no es una escritura)

- Siempre una lectura de la lista destino: `GET /1/lists/{list_id}/cards` SIN parámetros (sus `fields`, `limit` y paginación no están
  confirmados: no se depende de ellos). Tope de respuesta `LIST_RESPONSE_MAX`. Se exige un array JSON de objetos con `id` (válido),
  `name` (str), `desc` (str) y `closed` (bool); cualquier otra forma: `bad_response`.
- Para cada clave mapeada (con fila) cuyo id NO vino en la lista (otra lista, lista truncada, archivada):
  `GET /1/cards/{id}?fields=name,desc,closed` (confirmado). Un no-200 (también un posible 404 no documentado) falla cerrado: el plan no
  se calcula.
- Si la lista estuviera truncada por una paginación desconocida, el riesgo es SÓLO para el emparejado de claves sin mapa (una tarjeta
  creada y no vista se crearía de nuevo: duplicado visible, nunca pérdida de datos). Mitigación: con `len(lista) >= LIST_SUSPECT` (D8:
  50, un tamaño de página habitual) y alguna creación pendiente, falla cerrado `list_suspect` y no crea. Verificar en real (V3).

### 3.5 Escritura (una por llamada) y confirmación

- Crear: `POST /1/cards` con cuerpo JSON EXACTO `{"idList": list_id, "name": ..., "desc": ...}` (de `render_card`).
- Actualizar: `PUT /1/cards/{id}` con `{"name": ...}` si cambió `title` y `{"desc": ...}` (re-renderizado entero desde la fila) si cambió
  cualquier otro campo. Nunca `closed`, `idList` ni otro campo.
- Respuestas aceptadas: SÓLO 200 (único documentado). 3xx: `redirect` (nunca se sigue). 429: espera y reintento (3.6). Otro: `status`.
- POST con 200: el cuerpo debe ser un objeto con `id` válido; si no, `create_unknown` (pudo crearse). PUT con 200: `id` igual al pedido.
- POST con resultado desconocido (plazo vencido, 5xx, conexión cortada tras enviar, respuesta demasiado grande o no JSON):
  `create_unknown`, se PARA (D5 = a). Nunca se repite un POST salvo tras 429. La invocación siguiente lee la lista antes de crear
  (3.4) y empareja por marcador (3.3).
- Confirmación: antes de CADA petición de escritura el motor llama `confirm(info)`. `info` es un `WriteInfo` inmutable con `op`, `key`,
  `id` (o `None`), `list_id`, `fields` (los de la fila que se envían, por nombre de la lista blanca), `desc_chars` y `fingerprint`
  (12 hex, SHA-256 de JSON canónico con dominio `trello-write`: `list_id`, `op`, `key`, `id`, la carga exacta y el `desc` actual de la
  tarjeta del tablero si es un update). Sin `True` exacto: CERO peticiones de escritura (D9 = a: la invocación termina con
  `declined`, código 0). Un `confirm` que lanza: `confirm_failed`, código 1, sin petición.
- Lo que la pregunta de c05 debe mostrar (salida fija `describe_write(info) -> [líneas]`, sólo datos de la fila, nunca del tablero):
  operación (crear o actualizar), clave, lista destino (id), cada campo que cambia con su valor de la vista previa (título, estado,
  puntos, tokens, versión y estado de notas, y el número de líneas y caracteres de las notas, no su texto), la huella, que es una
  escritura externa a un servicio de terceros y que «No» no escribe nada.

### 3.6 Cliente y límites (D8 = a)

| Constante | Valor | Motivo |
|---|---|---|
| `API_HOST` | `api.trello.com` | fijo en el código; ningún argumento lo cambia |
| `CONNECT_READ_TIMEOUT` | 15 s | plazo por operación bloqueante (`http.client` lo aplica a conectar y a cada lectura) |
| `REQUEST_DEADLINE` | 30 s | plazo total por petición, medido con reloj monotónico inyectable en el bucle de lectura (contra el goteo) |
| `RESPONSE_MAX` | 1 MiB | tope de una tarjeta o de un error |
| `LIST_RESPONSE_MAX` | 8 MiB | tope de la lectura de la lista |
| `JSON_MAX_DEPTH` | 32 | profundidad máxima; se comprueba sobre el texto ANTES de `json.loads` |
| `MIN_INTERVAL` | 0,25 s | como mucho 40 peticiones por 10 s, bajo los 100 por token y 300 por clave |
| `RETRY_429` | 3 reintentos, esperas 2, 4 y 8 s | sólo 429 (`Retry-After` no documentado: no se lee) |
| `MAX_REQUESTS` | 1100 por invocación | 1 lista + hasta 1000 GET de tarjetas + 1 escritura + reintentos; al pasarlo, `budget` |
| `LIST_SUSPECT` | 50 | 3.4 |
| `DESC_MAX` | 16384 | documentado |

- Transporte real `HttpsTransport(connection_factory=None)`: por defecto
  `http.client.HTTPSConnection(API_HOST, 443, timeout=CONNECT_READ_TIMEOUT, context=_tls_context())`, con
  `_tls_context()` = `ssl.create_default_context()` y `minimum_version = TLSVersion.TLSv1_2`. Sin proxy (HTTPSConnection no lee las
  variables de proxy): límite declarado. Nunca `urllib` (copia cabeceras al seguir redirecciones).
- Interfaz del transporte (la usa el motor y la imita el servicio simulado):

```python
def send(method, path, body, headers, timeout, max_bytes, deadline) -> (status:int, body:bytes)
```

  `path` sale SÓLO de tres plantillas con ids ya validados: `/1/cards`, `/1/cards/{id}`, `/1/lists/{id}/cards` (más el `?fields=...` fijo).
  Lee en trozos de 64 KiB; `Content-Length` mayor que `max_bytes` o más bytes que `max_bytes` cierran la conexión y dan `too_big`;
  pasar `deadline` da `timeout`.
- Cabeceras: `Authorization: OAuth oauth_consumer_key="KEY", oauth_token="TOKEN"` (forma confirmada), `Content-Type: application/json`,
  `Accept: application/json`, `User-Agent: SyncLayer` (sin datos personales). Credenciales NUNCA en la URL, la query ni el cuerpo
  (en el cuerpo no está confirmado y además viajaría en registros). La cabecera la arma una sola función (`_auth_header`), justo al enviar.
- JSON estricto: UTF-8 estricto, sin claves repetidas, sin `NaN`/`Infinity`, profundidad acotada, tipos exactos.

### 3.7 Credenciales y mensajes (FR-06)

```python
ENV_KEY = "SYNCLAYER_TRELLO_KEY"; ENV_TOKEN = "SYNCLAYER_TRELLO_TOKEN"   # D1 = a

class Credentials:          # __slots__; __repr__ y __str__ = "Credentials(<oculto>)"; __reduce__ lanza; sin __eq__ por valor
def read_credentials(environ) -> Credentials   # environ: Mapping; sl_trello NO importa os
```

- Ausentes o vacías: `TrelloError("no_credentials")` ANTES de crear ningún transporte. Forma: `[A-Za-z0-9]{8,512}` (evita inyección de
  cabeceras: sin CR, LF, comillas ni espacios); otra forma: `bad_credentials`, sin decir cuál ni repetir el valor.
- `TrelloError(reason)`: `reason` de la lista cerrada `REASONS` (`no_credentials`, `bad_credentials`, `bad_list_id`, `timeout`,
  `connection`, `tls`, `redirect`, `status`, `rate_limited`, `too_big`, `bad_json`, `bad_response`, `budget`, `create_unknown`,
  `persist_failed`, `confirm_failed`, `blocked`, `list_suspect`, `desc_too_big`); mensaje FIJO en español sin datos; se lanza fuera de
  todo `except` (sin `__context__` ni `__cause__` con texto del socket, de TLS o del JSON).
- El motor no imprime nada (ni `print` ni `logging`): devuelve estructuras. El texto que viene del tablero nunca sale del motor salvo
  como campos ya validados para comparar (condición 7 de la decisión).

### 3.8 Interfaz del motor (exacta) y persistencia tras cada creación

```python
def preview_step(client, list_id, rows, mapping) -> dict
    # Sólo GET. {"plan": resultado de plan_sync, "matches": {clave: id}, "view_problems": [...],
    #  "writes": [WriteInfo por acción, en orden de clave], "blocked": bool}. Ninguna escritura, ninguna llamada a persist.

def sync_step(client, list_id, rows, mapping, key, confirm, persist) -> dict
    # 1. Lee (3.4) y arma board_view; problemas -> {"code": 1, "reason": "blocked"} sin escribir.
    # 2. Por cada emparejado: persist(clave, id); si lanza o no devuelve True exacto -> persist_failed, se para.
    # 3. plan_sync con mapping ∪ matches; bloqueado -> blocked.
    # 4. Toma la acción de `key` (si no hay: {"code": 0, "status": "nothing"}).
    # 5. confirm(info) (3.5); sin True exacto -> {"code": 0, "status": "declined"} y CERO peticiones de escritura.
    # 6. Una petición de escritura. Create con 200 e id válido -> persist(key, id) ANTES de devolver; fallo -> persist_failed (code 1).
    # Devuelve {"code", "status" | "reason", "key", "op", "id"}; nunca credenciales, nunca texto del tablero.
```

- `persist` es de c05: escribe `board-map.json` con `serialize_map` y devuelve `True`. Si falla, el motor no hace NINGUNA petición más
  (hueco b de c03). Como cada invocación hace como mucho una escritura, persistir tras cada creación es natural; el `persist` dentro de
  `sync_step` garantiza el orden incluso si c05 encadenara llamadas.
- Si el proceso muere entre el 200 del POST y `persist`, la tarjeta existe sin mapa: la invocación siguiente la empareja por marcador
  (3.3). Es el mismo camino que el POST perdido (hueco a de c03).

### 3.9 Lo que consume c05 (interfaz y avisos)

- Funciones: `read_credentials`, `Client(credentials, transport=None, clock=..., sleep=...)`, `preview_step`, `sync_step`,
  `describe_write`, `WriteInfo`, `TrelloError`, `REASONS` y sus mensajes; de `sl_boardmap`: `parse_map`, `serialize_map`, `render_card`.
- Flujo esperado: vista previa (`preview_step`) que muestra el plan y una huella por escritura; UNA pregunta por escritura en la skill;
  una invocación por escritura confirmada con `confirm = lambda info: info.fingerprint == huella_confirmada`.
- AVISO para c05: el lanzador pasa al hijo SÓLO `ENV_NAMES` (`synclayer/launcher.py`, línea 105, copia atada de `JOB_ENV_NAMES` de
  `tools/ui_server.py`): las variables de D1 no llegan hoy a `sl_cli`. Además `sl_cli` sólo lee dos nombres de entorno (lista blanca de
  sus pruebas) y prohíbe imports de red. c05 decide cómo (archivo gestionado y manifiesto si toca el lanzador).
- AC-03 (la vista previa de c02 no abre red) no cambia: `backlog preview` sigue sin red; la lectura del tablero es de c05.

### 3.10 Efectos

- Datos: ningún esquema cambia (`board-map.json` sigue en el esquema 1; `product.json` no se toca).
- Interfaz pública: módulo nuevo interno; ningún subcomando, skill, lanzador ni archivo gestionado (manifiesto sin cambio).
- Rendimiento: lectura lineal; el peor caso (1000 tarjetas fuera de la lista) son unos 250 s por el ritmo, bajo `RUN_TIMEOUT` (580 s).
- Seguridad: peticiones salientes, secretos y entrada externa: `hector` revisa el conjunto en T7.

## 4. Decisiones del propietario (detalle)

**D1. Variables de las credenciales.** (a) `SYNCLAYER_TRELLO_KEY` y `SYNCLAYER_TRELLO_TOKEN`. **Recomendada**: el prefijo evita que
otra herramienta con `TRELLO_*` en el entorno las use sin querer, y deja claro de quién son. (b) `TRELLO_API_KEY`/`TRELLO_TOKEN`.
Consecuencia: reutiliza credenciales de otras herramientas, quizá con más alcance o expiración larga. (c) Una variable combinada.
Consecuencia: un separador que validar; sin ventaja.

**D2. Origen del id de la lista.** (a) Archivo versionado `docs/product/board.json` en c05 (no es secreto, y el mapa sólo tiene sentido
para un tablero: compartirlo evita que otro clon cree duplicados en otra lista). **Recomendada**. c04 no cambia: recibe `list_id`. (b)
Variable de entorno. Consecuencia: cada clon puede apuntar a otra lista con el mismo mapa (fallará cerrado con `missing_board_card`
o creará en otra lista). (c) Clave en `board-map.json`. Consecuencia: esquema 2; rompe lo decidido en c03.

**D3. Campos de Trello.** (a) `name` y `desc`, una lista. **Recomendada**: sólo campos confirmados; una sola lista que leer. (b)
Mover entre listas por estado. Consecuencia: siete ids de lista, más lecturas y la escritura «mover» (otra pregunta por FR-04). (c)
Etiquetas. Consecuencia: no confirmadas por `hermes`; fuera.

**D4. Notas en `desc`.** (a) Incluir; si un `desc` pasa 16384, nada se escribe en todo el lote (NFR-03). **Recomendada**. Consecuencia:
una release con notas muy largas bloquea la sincronización de sus tarjetas hasta acortar las notas. (b) Recortar. Consecuencia: el
tablero nunca coincide con la fila y «sin cambios» no aparece nunca. (c) No enviarlas. Consecuencia: cambiar `plan_sync` para ignorar
las notas (contrato de c03).

**D5. POST perdido.** (a) Parar y emparejar en la invocación siguiente, leyendo SIEMPRE la lista antes de crear. **Recomendada**: un
solo camino cubre también un corte entre el POST y la persistencia; no reintenta nada a ciegas. (b) GET inmediato y seguir.
Consecuencia: más código; la tarjeta puede aún no ser visible (consistencia desconocida). (c) Manual. Consecuencia: duplicados.

**D6. Marcador.** (a) Primera línea de `desc`. **Recomendada**: el título del tablero queda igual al del repositorio. (b) Prefijo en
`name`. Consecuencia: el título visible cambia y el códec debe quitarlo.

**D7. Contrato de c03.** (a) `plan_sync` sin cambios + `board_view` nueva. **Recomendada** (3.3). (b) `key` opcional en `plan_sync`.
Consecuencia: cambia un contrato ya revisado y una prueba existente (línea 433), y aun así el emparejado de claves sin mapa necesita
otra función.

**D8. Valores de 3.6.** (a) Los de la tabla. **Recomendada**: márgenes amplios bajo los límites documentados y plazos que caben en
`RUN_TIMEOUT` del lanzador. (b) Otros.

**D9. «No» a una escritura.** (a) La invocación termina (código 0, `declined`). **Recomendada**: una respuesta vale sólo para su
escritura (FR-04) y nada se encadena. (b) Seguir con la siguiente en la misma invocación. Consecuencia: el motor tendría que preguntar
varias veces en un proceso, y la pregunta real vive en la skill (c05).

**D10. Servidor loopback.** (a) No. **Recomendada**: todo lo nuestro (bucle de lectura, topes, plazo total, 3xx, status, JSON) se prueba
con una conexión simulada en proceso, sin sockets, con reloj inyectado. Lo que hace `http.client` (TLS, verificación de nombre, no
seguir redirecciones) es de la biblioteca estándar y se fija por prueba estática y por `ssl.create_default_context()` con
`check_hostname` y `CERT_REQUIRED`. (b) Añadir una clase con servidor en `127.0.0.1` (sin TLS). Consecuencia: abre sockets locales
(roza NFR-07) y no prueba TLS igual.

## 5. Tareas

Agentes: por tarea `sindri` (implementa, pruebas primero) y `salomon` (revisa el diff de la tarea, corre sólo los módulos del área).
`hector` OBLIGATORIO sobre el módulo tras T6 (T7). `anubis` tras T7 (T7b: corre y amplía pruebas, valida los seis criterios).
`shakespeare` en T8. `salomon` final en T9. Todas las tareas registran archivos de prueba o tocan `tests/test_rename.py` o
`tests/test_ui_static.py`, así que son **secuenciales** en el mismo árbol. Excepción posible: T3 sólo toca archivos nuevos más los dos
registros; podría ir en paralelo con T1 y T2 en otro worktree, pero el beneficio es pequeño: se recomienda secuencial.

Comandos comunes (siempre por módulo, nunca la suite completa; `tests.test_sl_cli` sólo por clase):

```
python -B -m unittest tests.test_sl_boardmap
python -B -m unittest tests.test_sl_trello
python -B -m unittest tests.test_sl_trello_accept
python -B -m unittest tests.test_rename
python -B -m unittest tests.test_ui_static.NoHiddenChars
python -B -m unittest tests.test_sl_cli.ModuleContract tests.test_sl_cli.MainRobustness
python -B -m unittest tests.test_sl_board tests.test_sl_board_cli
python -B tools/build_manifest.py --check
```

### Fase 1: extensión pura de `sl_boardmap`

**T1. Códec de la tarjeta de Trello.**
- Objetivo: `render_card`, `parse_card`, `DESC_MAX` y los motivos `desc_too_big` y `bad_card_text` (3.2).
- Archivos: `tools/sl_boardmap.py`, `tests/test_sl_boardmap.py` (clase nueva `Codec`; ampliar `Static` y `Purity`).
- Pruebas: ida y vuelta sobre un corpus (con y sin release, cada `notes_state`, `None` en puntos y tokens, notas con líneas que imitan
  el bloque, `---` y `synclayer-card:` dentro de las notas, Unicode en título y notas); `parse_card` rechaza cada desviación (línea de
  más, de menos, orden, `+5`, `05`, `-1`, CR, versión mala, `notas: ok` sin `---`, estado desconocido); sin marcador devuelve `None`;
  `desc` de 16385 da `desc_too_big`; marcador en cuerpo, criterios y slug de la tarjeta no aparece en `render_card` (las filas no lo
  traen; se comprueba con `preview_rows` sobre una tarjeta marcada); mensajes sin datos.
- Verificación: `python -B -m unittest tests.test_sl_boardmap`.
- Aceptación: OK; mutantes de `Static` y `Purity` fallan por su motivo; el archivo sigue ASCII.
- Dependencias: D3, D4, D6. Seguridad: no por sí sola (la ve `hector` en T7). Agentes: `sindri`, luego `salomon`.

**T2. `board_view` (emparejado por marcador).**
- Objetivo: 3.3, con `MATCH_REASONS`. `plan_sync` y `describe` sin cambios (diff de esas funciones vacío).
- Archivos: `tools/sl_boardmap.py`, `tests/test_sl_boardmap.py` (clase `BoardView`).
- Pruebas: mapeada correcta; `key_mismatch`; `archived`; sin mapa y una candidata (match); dos candidatas (`ambiguous_match`); candidata
  con id ya mapeado (`id_taken`); marcador inválido en mapeada y en candidata (`bad_card_text`); tarjeta ajena mal formada ignorada; id
  inválido (`bad_input`); `plan_sync(rows, mapping ∪ matches, board)` no crea la clave emparejada (no duplica) y da `sin cambios` si
  coincide; el caso existente de `key` en el tablero sigue dando `bad_board_card`.
- Verificación: `python -B -m unittest tests.test_sl_boardmap`.
- Aceptación: OK; ninguna prueba existente cambia.
- Dependencias: T1, D5, D7. Agentes: `sindri`, luego `salomon`.

### Fase 2: módulo `sl_trello`

**T3. Credenciales, errores y verificador estático.**
- Objetivo: 3.7 y el esqueleto del módulo (constantes de 3.6, `REASONS`, mensajes fijos).
- Archivos: crear `tools/sl_trello.py` (ASCII, sólo biblioteca estándar, docstrings en español sin acentos) y `tests/test_sl_trello.py`
  (ASCII, sin nombres de agente); `tests/test_rename.py` (`PARAMETRIZED`: `test_sl_trello.py` y `test_sl_trello_accept.py`);
  `tests/test_ui_static.py` (`NoHiddenChars`: `tools/sl_trello.py` y los dos archivos de prueba).
- Pruebas: ausente, vacía, sólo espacios, con CR/LF, comillas o espacio interior; `repr`, `str`, `format`, `pickle` y `copy` no
  revelan nada; `TrelloError` con `__context__` y `__cause__` en `None` y mensaje de la lista; credencial de prueba GENERADA en cada
  corrida (`secrets.token_hex`, prefijos distintos), nunca un literal. `Static` (AST con mutantes EJECUTADOS): imports sólo de
  `http.client`, `ssl`, `json`, `hashlib`, `time`, `re`, `sl_boardmap`, `sl_board`, `sl_product`; sin `os`, `urllib`, `socket`
  directo, `print`, `logging`, `subprocess`, `eval`, `exec`, `__import__`, `getattr` con texto; `HTTPSConnection` sólo con el literal
  `API_HOST`; sin `_create_unverified_context`, `check_hostname`, `verify_mode` ni `set_tunnel`; la palabra `Authorization` sólo en
  `_auth_header`. `sl_cli` no importa `sl_trello` (prueba).
- Verificación: `python -B -m unittest tests.test_sl_trello`, `tests.test_rename`, `tests.test_ui_static.NoHiddenChars`.
- Aceptación: todo OK.
- Dependencias: D1. **Seguridad: sí** (secretos). Agentes: `sindri`, luego `salomon`.

**T4. Cliente y transporte.**
- Objetivo: 3.6: `HttpsTransport`, `Client.request` con ritmo, 429 con espera acotada, `MAX_REQUESTS`, plazo total, tope, sólo 200,
  3xx `redirect`, JSON estricto con profundidad.
- Archivos: `tools/sl_trello.py`, `tests/test_sl_trello.py`.
- Pruebas con una CONEXIÓN SIMULADA en proceso (fábrica inyectada; sin sockets) y reloj y `sleep` inyectados: cada petición recibe
  `timeout` y `max_bytes` positivos y no mayores que las constantes (criterio 5, nivel transporte); `Content-Length` grande; cuerpo sin
  longitud que pasa el tope; goteo que pasa `REQUEST_DEADLINE`; `socket.timeout`, `ssl.SSLError`, `ConnectionResetError` y
  `http.client.HTTPException` dan su motivo; 301/302/307 dan `redirect` sin segunda petición; 201, 204, 404, 500 dan `status`; 429 tres
  veces y luego 200 (esperas 2, 4, 8 en el reloj falso); cuatro 429 dan `rate_limited`; `MAX_REQUESTS` alcanzado da `budget`; intervalo
  mínimo entre peticiones; JSON con clave repetida, `NaN`, no UTF-8 o profundidad 33 da `bad_json`; la URL nunca contiene la credencial
  y la cabecera tiene la forma confirmada; `_tls_context()` con `check_hostname` verdadero, `CERT_REQUIRED` y mínimo TLS 1.2; la fábrica
  por defecto apunta a `api.trello.com:443` (se inspecciona el objeto sin conectar).
- Verificación: `python -B -m unittest tests.test_sl_trello`.
- Aceptación: OK; ninguna prueba abre un socket (lo comprueba `NoNetwork` en T6).
- Dependencias: T3, D8, D10. **Seguridad: sí** (peticiones salientes). Agentes: `sindri`, luego `salomon`.

**T5. Motor: lectura, plan, confirmación, escritura y persistencia.**
- Objetivo: 3.4, 3.5 y 3.8 (`preview_step`, `sync_step`, `describe_write`, `WriteInfo`).
- Archivos: `tools/sl_trello.py`, `tests/test_sl_trello.py` (servicio simulado `FakeTrello`: transporte en proceso con estado de lista y
  tarjetas, registro de cada petición con método, ruta, cuerpo, nombres de cabecera, `timeout` y `max_bytes`, y fallos programables).
- Pruebas: crear (cuerpo exacto de tres claves; ningún otro campo); actualizar sólo `name`, sólo `desc`, ambos; `confirm` que devuelve
  `False`, `None`, `1`, `"si"` o lanza: CERO peticiones de escritura; huella distinta si cambia un campo, la lista o el `desc` actual;
  `persist` llamado con `(clave, id)` tras el 200 y antes de devolver; `persist` que falla o devuelve no-`True`: ninguna petición más;
  POST con timeout, 500, respuesta cortada, id inválido: `create_unknown` y la invocación siguiente empareja por marcador sin crear otra;
  tarjeta creada y proceso «muerto» antes de `persist`: emparejada después; `list_suspect`; `desc_too_big` antes de cualquier petición;
  `bad_list_id`; texto del tablero hostil (instrucciones, U+202E escrito como escape) nunca en el resultado; sólo se envían campos de la
  lista blanca (marcador en cuerpo, criterios, slug, rama y requisito de la tarjeta de origen ausente de todos los cuerpos enviados).
- Verificación: `python -B -m unittest tests.test_sl_trello`.
- Aceptación: OK.
- Dependencias: T2, T4, D2, D5, D9. **Seguridad: sí**. Agentes: `sindri`, luego `salomon`.

**T6. Pruebas de aceptación de la tarjeta.**
- Objetivo: una prueba por criterio, en un archivo propio que se lee como evidencia.
- Archivos: crear `tests/test_sl_trello_accept.py` (ya registrado en T3).
- Pruebas:
  - `C1NoAnswerNoRequest`: `FakeTrello`; para cada acción del plan, `confirm` no afirmativo: el registro no tiene ningún POST ni PUT; y
    sin credenciales, ninguna petición de ningún tipo.
  - `C2FailClosed`: credenciales ausentes, respuesta inesperada (status, JSON roto, forma rara) y plazo vencido: `code` 1, `reason` de
    la lista, mensaje igual a la constante, y el registro de peticiones no crece tras el fallo; `persist` no se llama.
  - `C3NoSecretInOutput`: credencial generada; se recorren stdout y stderr capturados, resultados (`repr`), `WriteInfo`,
    `describe_write`, mensajes y `repr` de cada `TrelloError`, `traceback.format_exception` de cada error, y las rutas y cuerpos
    registrados por el servicio simulado: la credencial sólo aparece en la cabecera `Authorization` registrada. Mutante ejecutado: un
    motor parcheado que pone el token en la query hace fallar la prueba.
  - `C4TreeScan`: sincronización simulada en un proyecto temporal con git aislado (patrón de `tests/test_sprint_git.py`) cuyo `persist`
    escribe `docs/product/board-map.json` con `serialize_map`; después se busca la credencial generada (bytes crudos, minúsculas y
    porcentaje-codificada) en cada archivo de `git ls-files` del proyecto temporal y del repositorio real, y en todo archivo del
    proyecto temporal: no aparece. Mutante: un `persist` que escribe el token en un archivo del proyecto temporal es detectado. La
    credencial es aleatoria por corrida, así que los literales de prueba de `tests/test_sl_boardmap.py` no interfieren.
  - `C5Limits`: cada petición registrada lleva `timeout` y `max_bytes` > 0 y <= constantes; una respuesta sobre el tope y un goteo
    fallan cerrado.
  - `NoNetwork` (criterio 6): subproceso `python -I -B` con hook de eventos del intérprete (`socket.__new__`, `socket.connect`,
    `socket.getaddrinfo`, `http.client.connect`; patrón `NET_WATCH` de `tests/test_sl_board_cli.py`) que corre una sincronización
    simulada completa: `events == []`. Control: el transporte real con una fábrica dirigida a `127.0.0.1` a un puerto cerrado produce
    `socket.connect` (demuestra que el hook ve la red).
- Verificación: `python -B -m unittest tests.test_sl_trello_accept`, más `tests.test_sl_trello`, `tests.test_sl_boardmap`,
  `tests.test_rename`, `tests.test_ui_static.NoHiddenChars`, `tests.test_sl_cli.ModuleContract tests.test_sl_cli.MainRobustness`,
  `tests.test_sl_board tests.test_sl_board_cli` y `python -B tools/build_manifest.py --check` (debe salir 0).
- Aceptación: todo OK, con los seis criterios ligados a su clase en el docstring del archivo.
- Dependencias: T5. **Seguridad: sí**. Agentes: `sindri`, luego `salomon`.

### Fase 3: revisiones, pruebas y documentación

**T7. Revisión de seguridad (`hector`), obligatoria.** Sobre el diff de `tools/sl_trello.py`, `tools/sl_boardmap.py` y sus pruebas:
host fijo y TLS, redirecciones, credenciales (URL, excepciones, `repr`, tracebacks), inyección de cabeceras, topes y plazos, JSON hostil,
texto del tablero como dato, emparejado por marcador (suplantación por una tarjeta ajena con el marcador), reintentos y duplicados.
`hector` no ejecuta nada. Puede ir en paralelo con el `salomon` de T6 (ninguno escribe), nunca mientras `sindri` o `anubis` escriben.
Aceptación: sin Critical, High ni Medium abiertos; los Low se corrigen (`sindri`, y `hector` vuelve a revisar) o se documentan en T8.

**T7b. Pruebas (`anubis`).** Corre uno a uno los módulos de la lista de comandos comunes y amplía casos límite si faltan (sólo
pruebas); valida cada uno de los seis criterios con comando y salida. Aceptación: todo OK; hallazgos Critical o Important corregidos
por `sindri` y re-verificados. Dependencias: T7.

**T8. Documentación (`shakespeare`).**
- Archivos: `CLAUDE.md` (un bullet «Sprint s1, tarjeta c04» en «Comportamientos no obvios»: contrato de `sl_trello`, constantes,
  interfaz para c05, aviso de `ENV_NAMES`, límites y lo no verificado), `HISTORY.md` (`[Sin publicar]`), `README.md` (una línea en
  «Flujo de producto»: motor sin comando hasta c05; variables de entorno de D1; nunca guardarlas en el repositorio; token con expiración
  corta, condición 4), `docs/decisiones/2026-12-21-mapa-tarjetas-tablero.md` («Puntos abiertos»: los dos primeros, resueltos por c04,
  con referencia a este plan). NO: `docs/product/`, `docs/agentes.md`, `rules/agentes.md` (gestionados; no hace falta).
- Pruebas: `python -B -m unittest tests.test_phase8_readme tests.test_phase10_docs tests.test_phase13a_docs tests.test_phase13b_docs`,
  `python -B -m unittest tests.test_phase9_docs tests.test_phase12_docs tests.test_phase6_docs tests.test_levels`;
  `python -B tools/build_manifest.py --check` sale 0.
- Aceptación: todo OK; sin promesas ni «verificado» sobre Trello real.
- Dependencias: T7, T7b.

**T9. Revisión final (`salomon`) sobre `main...card/s1-c04-escritura-trello`.** Corre sólo los módulos del área. Aceptación: sin
Critical ni Important; `git diff --name-only main...HEAD` no lista nada bajo `docs/product`, `skills/`, `synclayer/` ni
`tools/sl_cli.py`; seis criterios con evidencia (comando y salida). El merge y `move done` van por `/sl-sprint next` (sesión principal).

Orden: T1 → T2 → T3 → T4 → T5 → T6 → T7 (∥ `salomon` de T6) → T7b → T8 → T9. Cada tarea de T1 a T6 lleva su `salomon` antes de la
siguiente.

## 6. Riesgos

| Riesgo | Mitigación |
|---|---|
| Un POST perdido o un corte duplica la tarjeta | Marcador en `desc`, lectura de la lista antes de crear, nunca reintentar un POST salvo 429, `ambiguous_match` falla cerrado |
| La lista viene paginada o truncada (no confirmado) y no se ve una tarjeta ya creada | `LIST_SUSPECT` bloquea creaciones con listas grandes; GET por id (confirmado) para las mapeadas; V3 en real |
| Una tarjeta ajena con el marcador suplanta a una clave | Sólo la lista configurada; `key_mismatch`, `id_taken`, `ambiguous_match`; la huella ata el `desc` actual; `hector` |
| Trello altera `name` o `desc` (espacios, saltos, markdown) y nunca hay «sin cambios», o el `desc` deja de parsear y bloquea todo | Códec estricto que falla cerrado; V2 en real; si pasa, tarjeta nueva para normalizar |
| La credencial se filtra por URL, excepción, `repr` o traceback | Sólo cabecera; `Credentials` opaco; errores sin contexto; `C3`, mutante con token en la query; verificador estático |
| Inyección de cabeceras con una credencial con CR/LF | Validación `[A-Za-z0-9]{8,512}` antes de armar la cabecera |
| Redirección que reenvía la cabecera | `http.client` no sigue; 3xx = error; `urllib` prohibido por el verificador |
| Respuesta enorme o goteo | Tope por lectura y plazo total con reloj monotónico |
| JSON hostil profundo (RecursionError) | Profundidad comprobada sobre el texto antes de `json.loads` |
| Proxy corporativo: sin soporte | Límite declarado en README y CLAUDE.md |
| El token tiene alcance de cuenta | Documentar alcance mínimo `write` y expiración `1hour` o `1day` (condición 4); no se puede imponer desde el código |
| Las variables de entorno no llegan por el lanzador | Aviso explícito para c05 (3.9) |
| `tests.test_sl_cli` es lento | Sólo por clases (`ModuleContract`, `MainRobustness`) |
| Pruebas de presencia que pasan en falso | Mutantes EJECUTADOS en `Static`, `C3`, `C4` y control positivo del hook de red |
| Una rama `card/` toca `docs/product` por error (p. ej. un `board-map.json` de prueba) | Las pruebas escriben sólo en proyectos temporales; T9 comprueba el diff |

## 7. Preguntas abiertas

- P1. S1: ¿basta con que el motor devuelva `code` 1 y mensaje fijo para los criterios 2 y 3, y c05 los repite de punta a punta?
  (Recomendado: sí.)
- P2. D1 a D10 (sección 0).
- P3. ¿Se aceptan los ids de lista y de tarjeta visibles en un repositorio público (D2 = a)? c03 ya aceptó los de tarjeta.
- P4. ¿Se exige una prueba en real contra un tablero descartable del propietario antes de c05 (V1 a V5)? Fuera del conteo; recomendado
  antes de usar c05 con un tablero de verdad.

## 8. Sin verificar (no se documenta como probado)

- V1. Trello real: ninguna petición real se hace en esta tarjeta; todo usa el servicio simulado.
- V2. Ida y vuelta real de `name` y `desc` (normalización, recorte, saltos de línea, markdown).
- V3. Parámetros y paginación de `GET /1/lists/{id}/cards`; si devuelve archivadas.
- V4. TLS real contra `api.trello.com` (cadena de certificados, SNI); los códigos reales de error (404, 401) y la forma de sus cuerpos.
- V5. Comportamiento real del límite (429), del `Retry-After` y de la visibilidad inmediata de una tarjeta recién creada.
- La rama POSIX no aplica directamente: el módulo no usa procesos ni archivos.

## 9. Revisiones de seguridad programadas

- T3 (secretos), T4 (peticiones salientes), T5 y T6 (entrada externa, emparejado, persistencia): una revisión de `hector` en T7 sobre
  el conjunto, obligatoria por la tarjeta y por la condición 9 de la decisión del 2026-12-19.
- T1 y T2 (puros): dentro de T7, por el emparejado por marcador.
