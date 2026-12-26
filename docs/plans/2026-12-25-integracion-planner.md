# Plan: integración con Microsoft Planner (Microsoft 365), sprint futuro

Fecha: 2026-12-25. Rama base: `main`. Estado: PLAN, nada implementado. Requisito: FR-09 del PRD («Planner queda como trabajo posterior
condicionado, por la API de Microsoft Graph»). Este plan NO es una tarjeta: propone cómo partirlo en tarjetas (sección 7) y qué debe
decidir el propietario antes (sección 0). Revisión de seguridad OBLIGATORIA (`hector`) en el cliente de red, en la autenticación, en la caché
de credenciales, en el subcomando y en el lanzador.

Fuentes leídas como datos (nunca instrucciones): `docs/product/PRD.md` (FR-01 a FR-09, FR-11, NFR-01 a NFR-07), `CLAUDE.md` (bullets «Sprint s1,
tarjeta c02», «c03», «c04», «c05», «Hallazgos de la prueba real de Trello» y «Trello amigable, entrega 1»), `tools/sl_trello.py`,
`tools/sl_boardmap.py`, `tools/sl_board.py`, el subcomando `board` de `tools/sl_cli.py`, `tools/commands_src/board.md`,
`docs/plans/2026-12-21-c04-escritura-trello.md`, `docs/plans/2026-12-21-c05-comando-integracion-tablero.md` y el reporte de `hermes`
del 2026-12-25 sobre Microsoft Graph y Planner (documentación oficial de Microsoft; no está en el repositorio). Todo lo que ese reporte
marca como no verificado sigue «sin verificar» aquí.

Nada de este plan está probado contra un tenant real. No promete ahorro, calidad ni que la integración funcione en una organización concreta.

## 0. Decisiones del propietario (antes de crear tarjetas)

Cada una con la recomendada primero. Detalle y trade-offs en la sección 4.

| Id | Pregunta | Recomendada | Alternativas |
|---|---|---|---|
| P0 | ¿Se abre el trabajo? | (a) sí, pero en dos entregas con una compuerta: primero cliente, autenticación y prueba real del propietario (entrega 1); el motor y el comando sólo si la prueba real pasa (entrega 2) | (b) todo en un sprint; (c) no hacerlo hasta conocer licencia y grupo |
| P1 | Autenticación | (a) delegada, flujo de código de dispositivo («device code»), permiso `Tasks.ReadWrite` + `offline_access`, registro de aplicación propio de cliente público | (b) permisos de aplicación `Tasks.ReadWrite.All` con secreto o certificado; (c) sin login propio: token de acceso por variable de entorno obtenido con otra herramienta |
| P2 | Dónde vive el refresh token | (a) caché cifrada con DPAPI del usuario (Windows) fuera del repositorio y fuera de `~/.claude`; sin caché en POSIX (sin verificar) | (b) variable de entorno (no se puede renovar al rotar); (c) archivo en claro con permisos restringidos |
| P3 | Quién ejecuta el login | (a) el usuario en su propia consola (orden copiable); el modelo nunca corre `login` | (b) la skill en dos pasos (`login` imprime el código, `login --confirm` sondea) |
| P4 | Reutilizar o paralelo | (a) módulos nuevos (`sl_msauth`, `sl_planner`, `sl_plannermap`) que reutilizan `sl_board.preview_rows` y `sl_boardmap.plan_sync` con un parámetro nuevo opcional para validar ids | (b) generalizar `sl_boardmap` y `sl_trello` en un módulo común; (c) copia completa paralela |
| P5 | Comando | (a) subcomando nuevo `planner` y skills `/sl-planner` y `/synclayer-planner` | (b) un destino más de `board` (`board.json` con `"service": "planner"`) |
| P6 | Clave de la tarjeta en Planner | (a) prefijo fijo en el título, `[cNN] <título>`; el bloque de campos va en la descripción | (b) una referencia (URL `https://` con la clave) en los detalles; (c) marcador en la primera línea de la descripción, como Trello |
| P7 | ETag y 412 | (a) falla cerrado: un 412 o 409 no se reintenta; exit 1 y «vuelve a leer» | (b) un reintento si la carga confirmada no cambia |
| P8 | Bucket y estados | (a) v1 con UN bucket configurado (como la lista única de Trello, D3 de c04) y estado en `percentComplete` (Done 100, In progress 50, resto 0) más la línea `estado:` de la descripción | (b) un bucket por estado desde el principio (equivalente de FR-11) |
| P9 | Convivencia con Trello | (a) sí, independientes: archivos, mapas, credenciales y comandos separados; ninguno lee el estado del otro | (b) uno u otro por proyecto (exclusivos) |
| P10 | Revisión del PRD | (a) revisar el PRD con `/sl-prd` en la rama de integración antes de crear tarjetas: FR nuevos para Planner (equivalentes de FR-01 a FR-08) y FR-09 deja de ser «condicionado» | (b) tarjetas contra FR-09 tal cual |

Ninguna se da por resuelta. Si el propietario elige alternativas, cambian las tareas de la sección 5 indicadas en cada fila de la sección 4.

## 1. Objetivo y fuera de alcance

**Objetivo.** Que el usuario pueda publicar, en un sentido (repositorio hacia Planner), las mismas filas de la vista previa de Trello
(`sl_board.preview_rows`: clave, título, estado, puntos, tokens y release con sus notas) como tareas de un plan básico de Planner, con el
mismo modelo de seguridad: una pregunta antes de leer, una pregunta por escritura, huella que no es confirmación, credenciales fuera del
repositorio y del chat, todo lo que devuelve Planner es dato, red sólo en módulos cliente con host fijo, falla cerrado.

**Fuera de alcance.**
- Leer Planner para cambiar `docs/product/` (salvo el mapa de ids, excepción de FR-07).
- Planes premium y tareas premium (no están en la API según la documentación).
- Asignados, fechas, prioridades, checklist, categorías, adjuntos y comentarios.
- Crear planes, grupos o buckets (equivalente de FR-11 para Planner): queda para una entrega posterior.
- Archivar, borrar o mover tareas entre planes; borrar buckets.
- Lote con huella y modo automático (vías 2 y 3 de FR-04): sólo vía 1.
- Usar el conector MCP de Microsoft 365 de la sesión: no trae herramientas de Planner (FR-09) y, aunque las trajera, el medio sería la API
  directa desde `tools/` como en FR-05.
- Cuentas personales de Microsoft (la API de Planner no las admite) y nubes nacionales (21Vianet).

## 2. Supuestos

1. El equipo tiene un grupo de Microsoft 365 con un plan básico de Planner y licencias que lo incluyen. **Desconocido** (licencia y grupo sin verificar).
2. El tenant permite registrar una aplicación de cliente público y el flujo de código de dispositivo. **Sin verificar**; un Acceso Condicional puede bloquearlo.
3. `Tasks.ReadWrite` delegado no exige consentimiento de administrador por defecto (resumen de la referencia, no leído directamente); un tenant puede exigirlo igual. **Sin verificar.**
4. Los ids de Planner son de 28 caracteres, sensibles a mayúsculas; el alfabeto exacto **no está documentado**: se asume `[A-Za-z0-9_-]{28}` y la prueba real lo confirma o lo corrige.
5. Longitud máxima de `title` y de `description`: **no documentada**; se fija un tope propio conservador (sección 3.4) hasta la prueba real.
6. `GET /planner/buckets/{id}/tasks` pagina con `@odata.nextLink`; la forma exacta del enlace **sin verificar**.
7. Sin cabecera de idempotencia para el POST (no verificado que no exista): un POST de resultado desconocido nunca se repite.
8. Sólo biblioteca estándar de Python 3.12 (NFR-01). MSAL no se usa: sería una dependencia nueva (recomendada por Microsoft, pero NFR-01 exige revisión y justificación).
9. Windows es la plataforma verificable; la rama POSIX queda sin verificar, como en el resto del repositorio.

## 3. Diseño

### 3.1 Módulos y hosts (P4 = a)

Tres módulos nuevos en `tools/`, cada uno con una responsabilidad y, los de red, con UN host fijo:

| Módulo | Red | Host fijo | Contenido |
|---|---|---|---|
| `tools/sl_plannermap.py` | no (puro) | — | `planner.json` (plan y bucket), `planner-map.json` (clave a id), `valid_planner_id`, códec de tarea (título con prefijo y descripción), `planner_view` (emparejado), mapeo de estado a `percentComplete` |
| `tools/sl_msauth.py` | sí | `login.microsoftonline.com` | código de dispositivo, canje y renovación de tokens, `MsCredentials` opaca, caché DPAPI (o módulo aparte `sl_mscache.py` si `hector` lo pide) |
| `tools/sl_planner.py` | sí | `graph.microsoft.com` | transporte HTTPS, `Client`, plantillas de ruta cerradas, ETag, paginación, `preview_step`, `sync_step`, `probe_task` |

Reutilización sin tocar el comportamiento de Trello:
- Filas: `sl_board.preview_rows` sin cambios (mismos campos de FR-01 y FR-02).
- Plan de sincronización: `sl_boardmap.plan_sync(rows, mapping, board, id_ok=valid_trello_id)` gana un parámetro opcional `id_ok`; con el
  valor por defecto, el comportamiento y las pruebas de Trello no cambian (una prueba lo fija byte a byte). `validate_map`, `parse_map` y
  `serialize_map` ganan el mismo parámetro. Si el cambio resulta invasivo, se copia `plan_sync` en `sl_plannermap` (decisión de `salomon` en T1).
- Transporte: el patrón de `HttpsTransport` de `sl_trello` (TLS por defecto con mínimo 1.2, `keylog_filename = None`, `read1` con plazo,
  sin redirecciones, `headers` vaciado en `finally`, errores sin contexto) se REPITE en `sl_planner` y `sl_msauth`, no se importa: cada
  módulo conserva su host fijo en una constante y su `_classify`. Repetir ~150 líneas es preferible a un transporte común con host variable
  (el host fijo es parte del control).
- Nunca `urllib`; nunca proxy (límite declarado, como Trello); `http.client.HTTPSConnection(HOST, 443, ...)` directo.

`sl_cli` importa `sl_msauth` y `sl_planner` SÓLO dentro de dos funciones (`_planner_credentials` y `_planner_engine`), como `sl_trello` en c05.
`status`, `board`, `backlog`, `sprint`, `release` no los cargan (prueba con `sys.modules` y hook de eventos).

### 3.2 Autenticación (P1 = a, P2 = a, P3 = a)

- Registro de aplicación del propietario en Entra ID: cliente público, sin secreto, «Allow public client flows» activado (sin verificar si es
  obligatorio), permisos delegados `Tasks.ReadWrite` y `offline_access`.
- Identificadores no secretos pero de la organización, FUERA del repositorio público: `SYNCLAYER_PLANNER_TENANT` (GUID del tenant, o el
  literal `organizations`) y `SYNCLAYER_PLANNER_CLIENT_ID` (GUID). Forma validada con regex cerrada antes de usarlos en una ruta
  (`/{tenant}/oauth2/v2.0/...`); un valor con otra forma es `bad_config` sin eco.
- Login (`planner login`): lo ejecuta el USUARIO en su consola, nunca el modelo (P3 = a). Paso único y acotado:
  1. `POST https://login.microsoftonline.com/{tenant}/oauth2/v2.0/devicecode` (form, `client_id`, `scope=https://graph.microsoft.com/Tasks.ReadWrite offline_access`).
  2. Imprime `user_code` (validado: ASCII alfanumérico corto) y la URL de verificación SÓLO si coincide con una lista cerrada de URLs de
     Microsoft (`https://microsoft.com/devicelogin` y `https://login.microsoft.com/device`; lista sin verificar, se confirma en la prueba
     real). Una URL distinta: no se imprime y falla cerrado.
  3. Sondea `POST .../token` con `grant_type=urn:ietf:params:oauth:grant-type:device_code` respetando `interval` (mínimo 5 s, máximo 30 s) y un
     tope total `LOGIN_DEADLINE` de 300 s (menor que los 15 min del código y que `RUN_TIMEOUT` del lanzador); `authorization_pending` sigue,
     `slow_down` suma 5 s, `authorization_declined`, `expired_token`, `bad_verification_code` y cualquier otro salen con mensaje fijo.
  4. Guarda SÓLO el refresh token en la caché; el access token vive en memoria y nunca se escribe.
- Uso normal (`read`, `write`, `check`, listados): canjea el refresh token (`grant_type=refresh_token`) por un access token en memoria al inicio
  de la invocación, una vez; si el servicio devuelve un refresh token nuevo, reemplaza la caché (escritura atómica) ANTES de la primera
  petición a Graph. Un fallo del canje (`invalid_grant`, revocado, caducado a los 90 días) da `login_required` con mensaje fijo: «ejecuta el
  login en tu consola».
- El `Authorization: Bearer <token>` sólo lo arma una función (`_bearer_header`); `MsCredentials` es opaca como `Credentials` de Trello
  (`__slots__`, `repr` fijo, sin serializar).
- Ningún token, `device_code` ni refresh token aparece en stdout, stderr, excepciones, archivos del proyecto ni argumentos. El `user_code`
  sí sale (es lo que el usuario teclea), sólo en la consola del usuario porque el modelo no corre `login`.

### 3.3 Caché del refresh token (P2 = a)

- Ruta: `%LOCALAPPDATA%\SyncLayer\planner\token.bin` (fuera del repositorio, fuera de `~/.claude`, carpeta por usuario). La ruta sale de
  `LOCALAPPDATA` validada (absoluta, con unidad, sin UNC, sin `..`), nunca de un argumento ni del cwd.
- Contenido: el refresh token cifrado con `CryptProtectData` (DPAPI, ámbito del usuario actual) vía `ctypes` y una entropía fija propia;
  `ctypes` aislado en dos funciones con verificador AST como `_pin_folders` de `sl_cli`.
- Escritura: temporal `O_EXCL` en la misma carpeta y `os.replace`, sin enlaces ni reanálisis en la cadena, un solo enlace duro; reutilizar el
  patrón de `ui_config.write_data_file` (sin `check` de `.gitignore`, que aquí no aplica).
- Lectura acotada (tope 16 KiB), sin seguir enlaces; un archivo que no descifra es `login_required`.
- `planner logout` (forma del usuario): borra SÓLO ese archivo, con identidad comprobada; no revoca el token en el servicio (declarado).
- POSIX: sin DPAPI; la forma falla cerrado con «no disponible en esta plataforma» (sin verificar alternativa). Alternativa P2 = c documentada
  como opción futura, no implementada.

### 3.4 Códec de la tarea (P6 = a)

- Título: `[cNN] <título de la fila>`. `parse_title` es estricta: corchete, clave válida (`sl_product.valid_key`), corchete, un espacio. El
  título total se recorta a `TITLE_MAX` (propuesto 255 unidades UTF-16, sin verificar el tope real) con marcador visible; recortar cambia la
  huella. El prefijo permite emparejar con UNA lectura de lista (la lista de tareas trae `title`, no la descripción).
- Descripción (`plannerTaskDetails.description`): mismas líneas que `sl_boardmap.render_card` sin la línea del marcador (`estado:`,
  `puntos:`, `tokens:`, `release:`, `notas:`, `---` y notas) más una primera línea `synclayer-card: cNN` como comprobación cruzada. Tope
  `DESCRIPTION_MAX` propuesto 16384 UTF-16 (sin verificar).
- `percentComplete`: Done 100; In progress 50; Backlog, To do 0; Cancelled 100 (libera el cupo de 3000 activas) con `estado: Cancelled` en la
  descripción. Que 50 se vea como «En curso» en la interfaz: **sin verificar**.
- `orderHint`, `priority`, fechas y asignados: nunca se envían.
- Alternativa P6 = b (referencia): exige GET de detalles por tarea para emparejar (N+1 peticiones), la clave de la referencia es una URL con
  caracteres codificados y gasta 1 de las 15 referencias; queda como opción si el propietario no quiere el prefijo visible.

### 3.5 Motor (Planner frente a Trello)

| Operación | Trello | Planner |
|---|---|---|
| Leer | `GET /1/lists/{id}/cards` | `GET /v1.0/planner/buckets/{id}/tasks` siguiendo `@odata.nextLink` (cada enlace validado: mismo host, misma ruta, sólo `$skiptoken`; si no, `bad_response`), tope de páginas `PAGES_MAX` y de tareas `TASKS_SUSPECT` |
| Crear | 1 POST | POST `/v1.0/planner/tasks` (`planId`, `bucketId`, `title`, `percentComplete`) → 201 con id y ETag; `persist(clave, id)` INMEDIATO; GET `/details` (ETag de detalles) y PATCH `/details` con `If-Match` y `description` (`previewType` no se toca) |
| Actualizar | 1 PUT | GET tarea (ETag) + PATCH tarea con `If-Match` (título o `percentComplete`) y/o GET detalles + PATCH detalles; sólo lo que cambió |
| 412/409 | — | falla cerrado (P7 = a): exit 1, «la tarea cambió en Planner; vuelve a leer»; no se reintenta |
| 429 | 3 reintentos fijos | `Retry-After` leído como entero de 1 a 30 s (otro valor o ausente: espera fija 2, 4, 8 s); como mucho 3 reintentos; agotados, `rate_limited` |
| POST perdido | lectura previa empareja por marcador | igual, por prefijo del título en la lista del bucket; nunca se repite el POST en la misma invocación |
| Crear a medias | — | si el PATCH de detalles falla tras persistir: `Guardado:` del mapa, mensaje fijo «creada sin descripción; vuelve a leer y actualiza» (equivalente de C3), exit 1 |

La huella de escritura (dominio `planner-write`, 12 hex) ata plan, bucket, operación, clave, id, la carga exacta (título, porcentaje,
descripción) y los ETag leídos en la vista previa: si el ETag cambió entre la lectura y la escritura, la huella no coincide y no se escribe.
Contadores de peticiones: hasta 4 por escritura confirmada; `MAX_REQUESTS` propuesto 1100 como Trello.

### 3.6 Topes y plazos propuestos (a confirmar en la prueba real)

`CONNECT_READ_TIMEOUT` 15 s, `REQUEST_DEADLINE` 30 s, `INVOCATION_DEADLINE` 300 s, `RESPONSE_MAX` 1 MiB, `LIST_RESPONSE_MAX` 8 MiB por página,
`PAGES_MAX` 20, `TASKS_SUSPECT` 200 por bucket (con creaciones pendientes y más tareas que eso, falla cerrado `bucket_suspect`), `JSON_MAX_DEPTH`
32, `MIN_INTERVAL` 0,25 s, `LOGIN_DEADLINE` 300 s, `TOKEN_RESPONSE_MAX` 64 KiB. Límites del servicio (403 con `MaximumActiveTasksInProject`,
`MaximumTasksInProject`): motivo propio `plan_full` con mensaje fijo, nunca se reintenta.

### 3.7 Archivos del producto

- `docs/product/planner.json`: `{"schema": 1, "plan": "<id 28>", "bucket": "<id 28>"}`; sin tenant ni client id (van por variable).
- `docs/product/planner-map.json`: `{"schema": 1, "cards": {"cNN": "<id 28>"}}`, mismo formato canónico que `board-map.json`.
- Alta de las dos rutas en `sl_product.area_rel_kind` con validación diferida (`sl_plannermap.parse_planner`, `parse_map`).
- Ids de plan y bucket en un repositorio público: identifican recursos de la organización sin dar acceso (igual que el id de lista de Trello).
  Declarado como límite; si el propietario no lo acepta, `planner.json` pasa a `.synclayer/` (cambia T7).

### 3.8 Subcomando y skill (P5 = a)

Formas de `sl_cli planner` (calcadas de `board`):
- `planner` sin argumento: sin red; `Alcance:`, `Plan:`, `Mapa:`, `Credenciales de Planner: definidas|ausentes|caducadas?` (sólo mira que la
  caché exista y descifre; sin red), vista previa y `Huella de la lectura:` o `Sin huella de lectura: ...`.
- `planner init PLAN BUCKET [--confirm]`: dos pasos, se niega si `planner.json` existe.
- `planner read --confirm H`: sólo GET; imprime `Resumen:`, problemas, avisos, escrituras con su huella.
- `planner write CLAVE --confirm H`: como mucho UNA escritura confirmada (hasta 4 peticiones).
- `planner login` y `planner logout`: sólo el usuario en su consola; la skill los NOMBRA y nunca los ejecuta (frase fijada por prueba).
- Entrega posterior (tarjeta opcional): `planner plans GRUPO`, `planner buckets PLAN` (listados de sólo lectura con huella) y `planner unmap`.

`--confirm H` con 5 elementos cabe en `MAX_ARGS`; `planner init PLAN BUCKET --confirm H` son 5 (cabe, sin `--show-paths`).

Lanzador (`synclayer/launcher.py`, gestionado): pasa `SYNCLAYER_PLANNER_TENANT`, `SYNCLAYER_PLANNER_CLIENT_ID` y `LOCALAPPDATA` SÓLO al
subcomando `planner`, igual que las variables de Trello a `board`. El alfabeto de valores del lanzador (`[a-z0-9_/-]{1,64}`) NO admite ids de
Planner con mayúsculas: `planner init PLAN BUCKET` necesita ampliar `args_valid` para esa forma (regex cerrada de 28 caracteres sólo en esa
posición) o tomar los ids de otro modo. Cambio de seguridad del lanzador: `hector`.

Skill `/sl-planner` y `/synclayer-planner` (plantilla híbrida `tools/commands_src/planner.md`): misma estructura que `board.md`; pregunta
`No leer el plan` primero antes de leer, `No escribir` primero antes de cada escritura, ninguna recomendada; lista cerrada propia
`PLANNER_ALLOWED` en `tools/build_commands.py` (`git branch --show-current`, `git status --porcelain=v1 --untracked-files=all`,
`git add -- docs/product/planner.json`, `git commit -m "product: planner init" -- docs/product/planner.json`,
`git add -- docs/product/planner-map.json`, `git commit -m "product: planner map <clave>" -- docs/product/planner-map.json`); `GIT_LINES`
sin cambio.

### 3.9 Efectos

- Archivos gestionados que cambiarían: `synclayer/launcher.py`, `rules/agentes.md`, `docs/agentes.md` y las dos skills nuevas
  `skills/(sl|synclayer)-planner/SKILL.md`. Conteos (en `tests/managed_ref.py`): de 39 a 41 gestionados, árbol de 41 a 43, de veintiséis
  a veintiocho skills, de doce a trece subcomandos, de trece a catorce comandos. `install.ps1` (`$AllowedPattern`) y
  `tools/build_manifest.py` (`ALLOWED`) suman `planner`. Regenerar con `python -B tools/build_commands.py` y `python -B tools/build_manifest.py`.
- Sin dependencias nuevas. `ctypes` nuevo en `sl_msauth` (DPAPI).
- Datos: dos archivos nuevos bajo `docs/product/` (sólo en la rama de integración, por el propio comando).
- Interfaces públicas: subcomando nuevo; `plan_sync` con parámetro opcional (compatible).
- Rendimiento: crear cuesta 3 peticiones y actualizar hasta 4, frente a 1 en Trello.

## 4. Decisiones (detalle)

**P1, autenticación.**
- (a) Código de dispositivo delegado: actúa como el usuario (sólo ve sus planes y grupos), sin secreto en la máquina salvo el refresh token,
  `Tasks.ReadWrite` probablemente sin administrador (sin verificar). Contras: un Acceso Condicional puede bloquear el flujo (entonces el
  CLI queda sin login; salida: P1 = b o c); refresh token de 90 días que rota.
- (b) Permisos de aplicación `Tasks.ReadWrite.All`: acceso a TODOS los planes del tenant, siempre con consentimiento de administrador y un
  secreto o certificado de larga vida en la máquina. Desproporcionado para un CLI de un usuario; impacto alto si se filtra. No recomendado.
- (c) Token de acceso por variable (`SYNCLAYER_PLANNER_ACCESS_TOKEN`) obtenido con otra herramienta: cero código de login y nada en disco;
  contras: caduca en ~1 h, depende de una herramienta externa y de que su aplicación tenga `Tasks.ReadWrite` (sin verificar). Útil como
  respaldo si el tenant bloquea el código de dispositivo; puede añadirse luego sin cambiar el motor.
- Si el tenant bloquea el código de dispositivo: T2 no sirve; el propietario elige (c) o habla con el administrador. Por eso la compuerta P0.

**P2, refresh token.** (a) DPAPI: cifrado ligado a la cuenta de Windows, no viaja con el repositorio ni con `~/.claude`, se renueva al rotar.
(b) Variable de entorno: no se puede actualizar al rotar y la heredan todos los procesos de la sesión (M1 de c05, peor aquí por su vida
de 90 días). (c) Archivo en claro: cualquier proceso del usuario lo lee; ACL de Windows sin verificar.

**P3, login.** (a) En la consola del usuario: el modelo nunca ve el `user_code` ni corre un proceso de espera de minutos; la skill sólo lo
nombra. (b) Dos pasos por la skill: el código pasa por el contexto del modelo y el sondeo ocupa una llamada de hasta 300 s; posible pero
más superficie.

**P4, reutilizar.** (a) Reutiliza lo puro y estable (filas, `plan_sync`) y deja el transporte y el códec separados: Trello no cambia de
comportamiento y cada cliente conserva su host fijo. (b) Generalizar: toca código ya revisado y probado contra Trello real; riesgo de
regresión y revisión doble. (c) Copia completa: duplica `plan_sync` y sus pruebas; divergencia futura.

**P5, comando.** (a) `planner` aparte: formas, huellas y mensajes propios, sin tocar `board`. (b) Destino de `board`: menos comandos, pero
`board.json` cambia de esquema, cada forma ramifica por servicio y la skill de `board` (ya verificada en parte en real) cambia.

**P6, clave.** Ver 3.4. El prefijo es visible y editable por cualquier miembro del plan: si alguien lo borra, la tarea mapeada sigue
emparejada por id y la siguiente actualización lo restaura (un sentido); si alguien planta `[cNN]` en otra tarea, es aviso
`duplicate_marker`, como en Trello.

**P7, 412.** (a) Coherente con «parada ante deriva»: lo que se confirmó ya no es lo que se escribiría. (b) Ahorra una pregunta pero escribe
sobre un estado que el usuario no vio.

**P8, bucket.** (a) Mínimo y paralelo a la entrega actual de Trello; el porcentaje da estado visible sin buckets extra. (b) Exige crear
buckets (escritura nueva, revisión propia) y mover tareas; queda para cuando Trello tenga FR-11 (tarjetas c10, c15 a c17) y se pueda
copiar el diseño.

**P9, convivencia.** (a) Sin acoplamiento: un proyecto puede publicar en los dos; cada mapa es independiente. (b) Más simple de explicar
pero obliga a una comprobación cruzada entre comandos.

**P10, PRD.** El PRD vigente dice que Planner no se promete en el ciclo y FR-03 a FR-08 nombran Trello; sin revisión, las tarjetas no tendrían
requisito propio. La revisión la hace la sesión principal con `/sl-prd` en la rama de integración (nunca desde una rama `card/`).

### 4.1 Respuestas del propietario (2026-12-25)

El propietario respondió P0 a P10 con AskUserQuestion. Salvo P3, eligió la opción recomendada de cada una. Las respuestas no
implementan nada: el plan sigue sin ejecutar y las tarjetas c32 a c38 no existen todavía.

| | Decisión |
|---|---|
| **P0** | Dos entregas con una compuerta del propietario en medio (entrega 1: c32 a c34, 21 puntos) |
| **P1** | Código de dispositivo delegado con `Tasks.ReadWrite`; el token de acceso por variable queda como respaldo si el tenant lo bloquea |
| **P2** | Caché cifrada con DPAPI en `%LOCALAPPDATA%`, fuera del repositorio y de `~/.claude`; en POSIX falla cerrado |
| **P3** | **Por la skill en dos pasos** (no la opción recomendada, que era el login en la consola del usuario) |
| **P4** | Módulos nuevos que reutilizan lo puro y estable de Trello; Trello no cambia |
| **P5** | Subcomando `planner` y skill `/sl-planner` aparte; `board` queda intacto |
| **P6** | Prefijo `[cNN]` en el título |
| **P7** | Un 412 o un 409 falla cerrado, sin reintento |
| **P8** | Un solo bucket, con el estado en `percentComplete`; queda pendiente decidir al ejecutar si `Cancelled` va al 100 % |
| **P9** | Trello y Planner conviven de forma independiente |
| **P10** | Revisar el PRD con `/sl-prd` en la rama de integración antes de crear las tarjetas |
| **c38** | Sin la tarjeta opcional por ahora: 39 puntos |

Consecuencias de P3 (para quien ejecute el plan; sin verificar): el `user_code` y la verificación pasan por el contexto del modelo y el
sondeo ocupa una llamada de hasta 300 s, que debe caber en el plazo del lanzador (`RUN_TIMEOUT`, 580 s) con su propio tope; la skill
necesita una forma de dos pasos con su pregunta, sin que el modelo vea nunca el `device_code`, el token de acceso ni el refresh token;
`hector` revisa esa superficie en el cliente de red y en el manejo de credenciales (ya obligatorio en este plan) y las tareas de la
skill y del subcomando se ajustan al ejecutar. Si esa superficie resulta inaceptable, se vuelve a la opción recomendada (login en la
consola del usuario) antes de la entrega 2.

## 5. Tareas

Agentes: por tarea `sindri` (pruebas primero, que fallan) y `salomon` (diff de la tarea; sólo los módulos del área). `hector` OBLIGATORIO
en T2, T3, T4, T6, T8 y T9 (no ejecuta nada). `anubis` en T12. `shakespeare` en T13. `salomon` final sobre el cambio completo en T14.
`heimdall` no hace falta (área mapeada por c02 a c05). Todas tocan registros de pruebas compartidos (`PARAMETRIZED` de `tests/test_rename.py`,
`NoHiddenChars` de `tests/test_ui_static.py`): **secuenciales** en el mismo árbol salvo donde se indica.

Regla común a las pruebas: ninguna abre una conexión real (ni a `graph.microsoft.com` ni a `login.microsoftonline.com`); servicios
simulados `FakeGraph` y `FakeLogin` (como `FakeTrello`); credenciales generadas por corrida, nunca literales; control positivo de «sin red»
con un puerto local cerrado y hook de eventos del intérprete.

Comandos por módulo (nunca la suite completa; `tests.test_sl_cli` sólo por clases):

```
python -B -m unittest tests.test_sl_plannermap tests.test_sl_boardmap
python -B -m unittest tests.test_sl_msauth tests.test_sl_planner tests.test_sl_planner_accept
python -B -m unittest tests.test_sl_planner_cmd tests.test_sl_product
python -B -m unittest tests.test_sl_cli.ModuleContract tests.test_sl_cli.MainRobustness
python -B -m unittest tests.test_sl_launcher tests.test_commands tests.test_manifest
python -B -m unittest tests.test_rename tests.test_ui_static.NoHiddenChars
python -B tools/build_commands.py --check
python -B tools/build_manifest.py --check
```

### Fase 1 (entrega 1): piezas puras, autenticación y cliente

**T1. `sl_plannermap` puro y `id_ok` en `plan_sync`.** Seguridad: no (puro), pero revisa entrada no confiable.
- Archivos: `tools/sl_plannermap.py` (nuevo), `tools/sl_boardmap.py` (parámetro `id_ok` en `plan_sync`, `validate_map`, `parse_map`,
  `serialize_map`), `tests/test_sl_plannermap.py` (nuevo), `tests/test_sl_boardmap.py` (prueba de igualdad con el valor por defecto).
- Pasos: `valid_planner_id` (regex del supuesto 4), `parse_planner`/`serialize_planner`, códec (`render_task`, `parse_title`,
  `parse_description`), mapeo de estado a porcentaje, `planner_view` (emparejado por prefijo, motivos `key_mismatch`, `ambiguous_match`,
  `id_taken`, `bad_task_text`; aviso `duplicate_marker`).
- Pruebas: ida y vuelta; rechazos (no ASCII en ids, longitud, BOM, CR, claves repetidas o desconocidas); recorte de título con marcador;
  `plan_sync` de Trello idéntico (corpus de c03 sin cambios); verificador AST de pureza con mutantes ejecutados; hook de eventos sin E/S.
- Aceptación: módulos OK; `tests.test_sl_boardmap` y `tests.test_sl_trello` sin cambios en sus aserciones; `sl_plannermap` sin imports de red.
- Dependencias: P4, P6, P8. Agentes: `sindri`, `salomon`.

**T2. `sl_msauth`: código de dispositivo y canje.** Seguridad: SÍ (credenciales, red, entrada externa). Puede ir en paralelo con T1 en otro
worktree (archivos disjuntos salvo los registros de pruebas, que se fusionan a mano).
- Archivos: `tools/sl_msauth.py` (nuevo), `tests/test_sl_msauth.py` (nuevo, con `FakeLogin`).
- Pasos: host fijo `LOGIN_HOST = "login.microsoftonline.com"`; plantillas cerradas `/{tenant}/oauth2/v2.0/devicecode` y `/token` (sólo POST,
  form-urlencoded); validación de tenant y client id; `MsCredentials` opaca; sondeo con `interval` acotado y `LOGIN_DEADLINE`; lista cerrada
  de URLs de verificación; `refresh()` devuelve access token en memoria y, si viene, el refresh token nuevo; errores `MsAuthError(reason)` con
  mensaje fijo, lanzados fuera de todo `except`.
- Pruebas: cada error OAuth da su motivo; `slow_down` suma 5 s; plazo total respetado con reloj inyectable; URL de verificación ajena no se
  imprime; ninguna salida, excepción ni `repr` contiene el token, el `device_code` ni el refresh token generados; 3xx no se sigue; respuesta
  mayor que el tope; JSON con claves repetidas.
- Aceptación: módulo OK; verificador AST: un solo `HTTPSConnection` con `LOGIN_HOST`, ningún `urllib`, ningún `os.environ` fuera de una
  función de lectura.
- Dependencias: P1, P3. Agentes: `sindri`, `salomon`, `hector`.

**T3. Caché DPAPI del refresh token.** Seguridad: SÍ (secreto en disco, `ctypes`).
- Archivos: `tools/sl_msauth.py` (o `tools/sl_mscache.py`), `tests/test_sl_msauth.py` (clase `Cache`).
- Pasos: ruta desde `LOCALAPPDATA` validada; `CryptProtectData`/`CryptUnprotectData` vía `ctypes` en dos funciones; escritura atómica sin
  enlaces; lectura acotada; `logout` borra sólo ese archivo con identidad comprobada; POSIX falla cerrado.
- Pruebas: ida y vuelta (sólo Windows; se salta fuera); el archivo no contiene el token en claro; junction en la cadena rechazada; archivo
  corrupto da `login_required`; Ctrl+C simulado no deja temporal; verificador AST de `ctypes` acotado con mutantes.
- Aceptación: módulo OK; ningún otro módulo importa `ctypes` nuevo.
- Dependencias: T2, P2. Agentes: `sindri`, `salomon`, `hector`.

**T4. `sl_planner`: transporte y `Client`.** Seguridad: SÍ (red, credenciales, entrada externa).
- Archivos: `tools/sl_planner.py` (nuevo), `tests/test_sl_planner.py` (nuevo, `FakeGraph`).
- Pasos: host fijo `API_HOST = "graph.microsoft.com"`; `_classify` con plantillas cerradas (`POST /v1.0/planner/tasks`; `GET`/`PATCH
  /v1.0/planner/tasks/{id}`; `GET`/`PATCH /v1.0/planner/tasks/{id}/details`; `GET /v1.0/planner/buckets/{id}/tasks` y sus `nextLink`
  validados); `If-Match` obligatorio en PATCH con ETag de forma `W/"..."` validada; topes de 3.6; 429 con `Retry-After` acotado; 403 de
  límites como `plan_full`; sin redirecciones; `headers` vaciado en `finally`.
- Pruebas: cada plantilla fuera de la lista rechazada antes de enviar; `nextLink` con otro host, otra ruta o parámetros extra rechazado;
  paginación con página vacía; 412, 409, 404, 403 y 5xx con su motivo; `Retry-After` 0, negativo, 9999 y texto; plazo por petición y por
  invocación; ningún token en salida; control positivo de red local.
- Aceptación: módulo OK; verificador AST como T2 (un host, sin `urllib`).
- Dependencias: T2. Agentes: `sindri`, `salomon`, `hector`.

**T5. `tools/planner_live_check.py` (prueba real, la ejecuta el USUARIO).** Seguridad: sí (red real, sólo por el usuario).
- Archivos: `tools/planner_live_check.py` (nuevo), `tests/test_planner_live_check.py` (sólo con transporte simulado),
  `docs/verificacion-planner-real.md` (registro vacío; lo redacta `shakespeare` en T13, aquí sólo el esqueleto de pasos que el script imprime).
- Pasos: pasos S1 a S8 sobre un plan y un bucket DESCARTABLES (`--plan`, `--bucket`, `--this-plan-is-disposable`): login, lectura del
  bucket, crear una tarea `[c901]`, leer detalles, PATCH de detalles, PATCH con ETag viejo (espera 412), títulos y descripciones largos para
  medir topes, forma de `nextLink`, alfabeto de ids. Nunca corre sin las tres opciones; el modelo nunca lo ejecuta.
- Aceptación: módulo de pruebas OK sin red.
- Dependencias: T3, T4. Agentes: `sindri`, `salomon`, `hector` (junto con T4 si se prefiere una sola ronda).

**Compuerta (fuera del conteo, del propietario):** ejecutar la guía de la sección 8 con un tenant real. Si el código de dispositivo está
bloqueado, si `Tasks.ReadWrite` exige administrador sin poder conseguirlo, o si los topes reales contradicen 3.4, se vuelve a P1, P2 o P6
antes de la fase 2.

### Fase 2 (entrega 2): motor, comando, skill y documentación

**T6. Motor `preview_step`, `sync_step` y `probe_task`.** Seguridad: SÍ (escrituras externas, persistencia).
- Archivos: `tools/sl_planner.py`, `tests/test_sl_planner.py` (clases `Engine*`), `tests/test_sl_planner_accept.py` (nuevo: criterios
  equivalentes a AC-02, AC-04, AC-05, AC-06 con `FakeGraph`).
- Pasos: según 3.5: lectura paginada; `WriteInfo` con huella `planner-write` que ata ETags; `confirm` exacto `True`; `persist` tras el POST
  y antes de los detalles; 412 falla cerrado; crear a medias con mensaje propio; POST desconocido nunca se repite; emparejado tras POST
  perdido; `bucket_suspect`.
- Pruebas: sin respuesta afirmativa, cero peticiones de escritura; repetir sin cambios dice `sin cambios`; ETag cambiado entre lectura y
  escritura no escribe; fallo del PATCH de detalles tras persistir; credencial generada ausente de toda salida y de todo archivo del proyecto
  temporal (patrón `C4TreeScan`).
- Aceptación: módulos OK.
- Dependencias: T1, T4, compuerta. Agentes: `sindri`, `salomon`, `hector`.

**T7. Archivos del producto.** Seguridad: sí (ruta nueva de escritura versionada).
- Archivos: `tools/sl_product.py` (`area_rel_kind` con `planner.json` y `planner-map.json`), `tests/test_sl_product.py`.
- Pruebas: exactamente dos rutas más; contenido inválido rechazado antes de tocar el disco; variantes de nombre (`Planner.json`,
  `planner-map.json.bak`) fuera.
- Aceptación: módulos OK. Dependencias: T1. Agentes: `sindri`, `salomon`.

**T8. Subcomando `planner` en `sl_cli`.** Seguridad: SÍ (red, credenciales, escritura de `docs/product`).
- Archivos: `tools/sl_cli.py` (`cmd_planner`, `_planner_credentials`, `_planner_engine`, `_planner_write`, huellas `planner-read`,
  `planner-init` y `planner-write`, `Resumen:` en llano), `tests/test_sl_planner_cmd.py` (nuevo), `tests/test_sl_cli.py` (verificadores:
  imports diferidos sólo en las dos funciones; `_planner_write` única escritura; `os.environ` sólo en `_planner_credentials`).
- Pruebas: como T3 y T4 de c05: salidas exactas sin red; `init` dos pasos; huella vieja sin red; escritura con huella correcta; `login` y
  `logout` no aceptan `--confirm`; `status`, `board`, `backlog`, `sprint` y `release` no cargan los módulos de Microsoft.
- Aceptación: módulos OK; códigos literales siguen siendo 0, 1 y 2.
- Dependencias: T3, T6, T7, P5. Agentes: `sindri`, `salomon`, `hector`.

**T9. Lanzador.** Seguridad: SÍ (archivo gestionado, entorno del hijo, alfabeto de argumentos).
- Archivos: `synclayer/launcher.py` (`SUBCOMMANDS`, `child_env` para `planner`, `args_valid` para ids de 28 caracteres sólo en
  `planner init`), `tests/test_sl_launcher.py`.
- Pruebas: las tres variables sólo llegan a `planner`; las de Trello sólo a `board`; un id de 28 con mayúsculas se acepta sólo en esa
  posición; nada más amplía el alfabeto.
- Aceptación: módulos OK; manifiesto regenerado y `--check` 0.
- Dependencias: T8. Agentes: `sindri`, `salomon`, `hector`.

**T10. Skill `/sl-planner` y lista cerrada.** Seguridad: sí (texto que gobierna escrituras externas y git).
- Archivos: `tools/commands_src/planner.md` (nueva, híbrida), `tools/build_commands.py` (`HYBRID_COMMANDS`, `PLANNER_ALLOWED`),
  `skills/sl-planner/SKILL.md` y `skills/synclayer-planner/SKILL.md` (generadas), `install.ps1` (`$AllowedPattern` y un comentario),
  `tools/build_manifest.py` (`ALLOWED`), `tests/managed_ref.py` (conteos), `tests/test_commands.py` (clase de presencia de frases con
  mutantes ejecutados), `tests/test_install.py` (regex), `install-manifest.json` regenerado.
- Pruebas: preguntas con la opción de no hacer primero y ninguna recomendada; la skill nunca ejecuta `login`/`logout`; las demás skills
  rechazan `PLANNER_ALLOWED`; `GIT_LINES` sigue en 22.
- Aceptación: módulos OK; `build_commands.py --check` y `build_manifest.py --check` con 0.
- Dependencias: T8, T9. Agentes: `sindri`, `salomon`.

**T11. Revisión de seguridad completa (`hector`).** Sobre T2 a T10 juntos: hosts fijos, ausencia de redirecciones, topes, credenciales en
memoria y en disco, entorno del hijo, frases de la skill. Hallazgos Critical, High o Medium los corrige `sindri` y `hector` re-revisa.

**T12. Pruebas ampliadas (`anubis`).** Por módulo: bordes de paginación, ETag, 429, Unicode en títulos (marcas, bidi, U+2028), datos hostiles
de Graph (títulos con `[c01]` falsos, ids con forma inválida, `@odata.etag` ausente). Sólo escribe pruebas.

**T13. Documentación (`shakespeare`).** `README.md` (secciones «Integración con Planner» y «Límites de la integración con Planner», «Comandos»,
«Estructura», «Pruebas»), `CLAUDE.md` (comandos y bullet de comportamientos no obvios), `HISTORY.md` (`[Sin publicar]`), `docs/agentes.md` y
`rules/agentes.md` (catorce comandos; gestionados y transformados: sin nombres de rol), `docs/decisiones/AAAA-MM-DD-integracion-planner.md`
(P1 a P10 resueltas), `docs/verificacion-planner-real.md` (guía de la sección 8 con registro vacío), y una prueba de documentación
`tests/test_planner_docs.py` (la escribe `sindri` antes, con mutantes). Regenerar el manifiesto.

**T14. Revisión final (`salomon`)** sobre el cambio completo contra `main`; ningún diff bajo `docs/product`.

## 6. Tabla de unidades (como la sección 4.6 de los planes de fase)

| Unidad | Tarea | Frente | Entrega |
|---|---|---|---|
| 1 | T1 `sl_plannermap` y `id_ok` | A, piezas puras | 1 |
| 2 | T2 autenticación | B, autenticación | 1 |
| 3 | T3 caché DPAPI | B, autenticación | 1 |
| 4 | T4 cliente Graph | C, cliente | 1 |
| 5 | T5 prueba real (script) | C, cliente | 1 |
| 6 | T6 motor | D, motor | 2 |
| 7 | T7 archivos del producto | D, motor | 2 |
| 8 | T8 subcomando | E, comando | 2 |
| 9 | T9 lanzador | E, comando | 2 |
| 10 | T10 skill y gestionados | E, comando | 2 |
| 11 | T11 seguridad completa | F, cierre | 2 |
| 12 | T12 pruebas ampliadas | F, cierre | 2 |
| 13 | T13 documentación | F, cierre | 2 |
| 14 | T14 revisión final | F, cierre | 2 |

La compuerta del propietario y la guía de la sección 8 quedan fuera del conteo.

## 7. Propuesta de tarjetas para el backlog (NO creadas)

Siguiente clave libre según el directorio de tarjetas: `c32`. Requisitos: los FR nuevos que salgan de P10 (provisionalmente FR-09). Escala de
puntos de las tarjetas existentes.

| Clave propuesta | Slug propuesto | Contenido | Tareas | Puntos | Depende de |
|---|---|---|---|---|---|
| c32 | planner-codec-mapa | módulo puro, códec, mapa y `id_ok` | T1, T7 | 5 | — |
| c33 | planner-autenticacion | código de dispositivo, canje y caché DPAPI | T2, T3 | 8 | — |
| c34 | planner-cliente-graph | transporte, `Client` y script de prueba real | T4, T5 | 8 | c33 |
| c35 | planner-motor-escritura | `preview_step`, `sync_step`, emparejado, ETag | T6 | 8 | c32, c34 |
| c36 | planner-comando | subcomando `planner` y lanzador | T8, T9 | 5 | c35 |
| c37 | planner-skill-documentacion | skill, gestionados, documentación y guía | T10, T13 | 5 | c36 |
| c38 (opcional) | planner-configuracion-guiada | listados de planes y buckets, propuesta por nombre, `unmap` | — | 5 | c36 |

T11, T12 y T14 viajan dentro de las tarjetas (revisión por tarjeta) y en el cierre del sprint. **Total: 39 puntos sin c38; 44 con c38.**
c32 y c33 pueden ir en paralelo (archivos disjuntos). La entrega 1 (c32 a c34, 21 puntos) cabe sola en un sprint y termina en la compuerta.

## 8. Verificaciones del propietario con un tenant real (guía aparte, fuera del conteo)

Se redactan en `docs/verificacion-planner-real.md` (T13) con registro vacío. Todas sin verificar hoy:

- VP1: registrar la aplicación en Entra ID (cliente público, sin secreto, «Allow public client flows»), permisos `Tasks.ReadWrite` y
  `offline_access`; anotar si hizo falta consentimiento de administrador.
- VP2: el flujo de código de dispositivo funciona en el tenant (no lo bloquea un Acceso Condicional); URL de verificación real.
- VP3: el usuario es miembro del grupo y la licencia incluye Planner básico; un plan y un bucket descartables.
- VP4: longitudes máximas reales de `title` y `description` (recorte, error o aceptación) y alfabeto de los ids.
- VP5: ida y vuelta de la descripción (saltos de línea, Unicode, normalización); si `percentComplete` 50 se muestra como en curso.
- VP6: ETag y 412 reales; forma real de `@odata.nextLink`; si la lista del bucket incluye tareas completadas.
- VP7: 429 real y `Retry-After` (puede no reproducirse); 404 de una tarea borrada; visibilidad inmediata de una tarea recién creada.
- VP8: renovación del refresh token, caducidad y revocación; la caché DPAPI tras cerrar sesión de Windows.
- VP9: la skill en Claude Code real (preguntas, que nunca ejecuta `login`), G1.

## 9. Riesgos

| Riesgo | Mitigación |
|---|---|
| El conector MCP de Microsoft 365 no sirve (sin herramientas de Planner) | API directa desde `tools/` (P1 a P10); no depende del conector |
| Licencia, grupo y plan del equipo desconocidos | compuerta P0 y VP3 antes de la entrega 2 |
| El tenant bloquea el código de dispositivo o exige administrador | P1 = c como respaldo; compuerta antes de construir el motor |
| Refresh token de 90 días robado del disco | DPAPI por usuario, fuera del repositorio y de `~/.claude`; `logout`; documentar revocación en el portal |
| Variables y caché heredadas por toda orden de la sesión (M1 de c05) | sólo tenant y client id van por variable (no son secretos); el token va cifrado |
| Topes reales de título y descripción distintos de los propuestos | VP4; falla cerrado ante un 400 en lugar de recortar a ciegas |
| `nextLink` como vector para enviar el token a otro host | validación estricta de host y ruta; nunca se sigue un enlace sin pasar `_classify` |
| `Retry-After` hostil (espera enorme) | entero de 1 a 30 s; si no, espera fija; tope de reintentos |
| Miembros del plan plantan `[cNN]` o editan títulos | aviso `duplicate_marker`; nada se persiste sin escritura confirmada; un sentido restaura el título |
| Ids de plan y bucket en el repositorio público | identifican sin dar acceso; si no se acepta, `planner.json` en `.synclayer/` |
| Duplicar el transporte de Trello diverge con el tiempo | verificadores AST equivalentes en ambos módulos; `hector` compara |
| Límite de 3000 tareas activas o 9000 por plan | Done y Cancelled al 100 %; 403 como `plan_full` con mensaje fijo |
| Coste de peticiones (3 a 4 por escritura) y throttling sin límites publicados | `MIN_INTERVAL`, `MAX_REQUESTS`, `INVOCATION_DEADLINE` |
| Ampliar el alfabeto del lanzador abre otras formas | ampliación cerrada sólo a `planner init`, con prueba y `hector` |
| Rama POSIX sin DPAPI | falla cerrado; sin verificar |

## 10. Preguntas abiertas

1. P0 a P10 (sección 0): ninguna resuelta.
2. ¿Qué grupo, plan y licencia usaría el equipo? (desconocido; condiciona la compuerta).
3. ¿El tenant permite el código de dispositivo y `Tasks.ReadWrite` sin administrador? (sin verificar).
4. ¿Se acepta que los ids de plan y bucket queden en un repositorio público?
5. ¿Se quiere el respaldo P1 = c (token por variable) en la entrega 1 o sólo si VP2 falla?
6. ¿La revisión del PRD (P10) la hace la sesión principal antes de crear las tarjetas c32 a c38?

## 11. Sin verificar (no se documenta como probado)

Todo el contenido de la API citado en este plan sale de la documentación oficial leída por `hermes`, no de peticiones reales. Sin verificar:
longitudes de `title` y `description`, alfabeto de ids, forma de `nextLink`, `Retry-After` en Planner, 404 concreto, necesidad de «Allow
public client flows», fila exacta de `Tasks.ReadWrite` en la referencia de permisos, URLs de verificación del código de dispositivo,
presentación de `percentComplete` 50, comportamiento de DPAPI tras cambios de cuenta, el efecto en Claude Code real (G1), la rama POSIX y
PowerShell 7.

## 12. Revisiones de seguridad programadas

`hector` en T2 (autenticación), T3 (caché y `ctypes`), T4 (cliente de red), T5 (script de prueba real), T6 (escrituras externas), T8
(subcomando, entorno, escritura de `docs/product`), T9 (lanzador gestionado) y T11 (conjunto). Motivos: peticiones salientes, credenciales,
secreto en disco, entrada externa, deserialización JSON, archivo gestionado y escrituras externas.
