# Historial

## [Sin publicar]

## [1.2.0] - 2026-12-29

### 2026-12-29 — Sprint s7, tarjetas c38 a c44: Azure CLI como fuente opcional del token de Planner (FR-15)

- Código: la fuente del token la elige el usuario con la variable de entorno `SYNCLAYER_PLANNER_TOKEN_SOURCE=azcli` (c38); sin la variable el flujo de código de dispositivo sigue siendo la fuente por defecto y nada cambia; otro valor falla cerrado. Con `azcli` se exige `SYNCLAYER_PLANNER_TENANT` y no el id de cliente, y `planner login` se niega. `tools/sl_azcli.py` (resolución segura de `az` a una ruta absoluta fuera de la carpeta actual, del proyecto y del clon, c39), `tools/sl_aztoken.py` (token de `az account get-access-token` sólo en memoria, sin shell, entorno mínimo y la carpeta del sistema por `GetSystemDirectoryW`, c40; comprobación del inquilino y del claim `tid` sobre el mismo token, c41; error fijo sin sesión, sin `az login` ni flujo de dispositivo, c42) y `tools/sl_azguard.py` (guarda de los `settings` del proyecto y de sus ancestros, c43). Conexión en `planner read` y `planner write` (c43): `az` se lanza una vez por invocación, el lanzador entrega el PATH del usuario por un canal propio sólo con `planner` y `azcli`, aviso fijo de que el alcance del token puede ser mayor que `Tasks.ReadWrite`, y la huella de la escritura incluye la fuente. La skill `/sl-planner` y `/synclayer-planner` lo describe (nunca ejecuta ni ofrece `az login`).
- Documentación (c44): `README.md` («Integración con Planner» y «Límites de la integración con Planner»), `CLAUDE.md`, `docs/agentes.md` (archivo gestionado, transformado al instalar), la guía `docs/verificacion-planner-real.md` (sección «Fuente de Azure CLI», con su registro vacío) y la nota de decisión `docs/decisiones/2026-12-29-fuente-azure-cli-planner.md` con la revisión de seguridad del recorrido completo.
- Límites: el alcance del token puede ser mayor que `Tasks.ReadWrite` y SyncLayer no puede acotarlo; la caché propia de Azure CLI queda fuera de su control; SyncLayer no instala Azure CLI ni inicia su sesión; la comprobación del inquilino es de coherencia, no de autenticidad; la guarda de `settings` es una heurística; `planner write` lanza `az` antes de comparar su huella. Sin verificar: que el token de Azure CLI permita leer y escribir tareas de Planner, la forma real de la salida de `az`, los mensajes de «sin sesión», los prompts con la entrada cerrada, Graph real, Claude Code real y la rama POSIX. Las skills, reglas y guías nuevas sólo llegan a `~/.claude` al reinstalar con `install.ps1`.
- Revisión: `hector` revisó el recorrido completo (sin Critical ni High abiertos, ningún Medium abierto) y `salomon` cada tarjeta; las últimas correcciones de c43 no fueron re-revisadas.

### 2026-12-28 — `planner init` acepta ids con `-` inicial

- 2026-12-28: `synclayer/launcher.py`. Los ids de Graph de una corrida real eran 28 caracteres de `[A-Za-z0-9_-]` (observado en esos ids; no confirmado en general) y el primer bucket real empezaba por `-`; el lanzador lo rechazaba (exit 2). Ahora `_PLANNER_ID_RE` es `[A-Za-z0-9_-]{28}` (sólo en las dos posiciones de `planner init`) y `build_argv` pone TODAS las opciones antes de `init` y el terminador `--` justo antes de PLAN y BUCKET (`planner [opciones] init -- PLAN BUCKET`; así también funciona con Python 3.11), por posición, y, con `init` en el índice 1, `args_valid` exige los dos ids en las posiciones 2 y 3 y sólo después opciones (`--show-paths` y `--confirm H`; también deja pasar `--global` e `--inherit`, que `sl_cli` rechaza con exit 2 sin leer nada), para que `argparse` nunca lea un id `-...` como opción. Límite declarado: un id con `--` inicial se rechaza; no se ha visto ninguno, pero no está descartado. La huella y el `planner.json` de ids sin `-` inicial no cambian. `sl_cli` no cambia.
- Pruebas: `LauncherEdges` y `PlannerArguments` (lanzador, parser real de `sl_cli`, mutantes: volver a rechazar `-` inicial y quitar el terminador) e `Init` de `tests/test_sl_planner_cmd.py` (extremo a extremo). Sin verificar: Claude Code real y Graph real con un id así.

### 2026-12-28 — Corrección de S6 en la prueba real de Planner

- 2026-12-28: `tools/planner_live_check.py`, paso S6. La corrida real contra Microsoft Graph mostró que Planner acepta un If-Match viejo si el valor escrito es IGUAL al actual, o si el campo escrito es otro que no cambió desde ese ETag; da 409 `conflict` si el campo ya cambió y el valor escrito es distinto (no responde 412; acepta el mismo título y también `percentComplete`). S6 ahora escribe un título distinto (con el prefijo `[c901] `) con el ETag anterior a S5 y espera `conflict` con HTTP 409 y el cliente detenido; otro resultado es FAIL con un mensaje fijo. `tools/sl_planner.py` no cambia. `FakePlanner` de `tests/test_sl_planner.py` suma la opción `real_etag` (409 por choque en el mismo campo, apagada por defecto) y las pruebas de `tests/test_planner_live_check.py` la usan con mutantes ejecutados. `docs/verificacion-planner-real.md` describe el 409; su registro sigue vacío. Sin verificar: una segunda corrida real con el S6 nuevo.

### 2026-12-27 — Sprint s6, tarjeta c37: integración con Planner (comando, skill y documentación)

- 2026-12-27: c37, comando `/sl-planner`, subcomando `planner` y documentación de la integración con Planner (FR-09 y FR-15; plan `docs/plans/2026-12-25-integracion-planner.md`, rama `card/s6-c37-comando-planner`; sin commitear al escribir esta entrada). Trabajo de sprint, no de un plan por fases. Une los módulos de las tarjetas c32 a c36 (códec y mapa, autenticación con Microsoft Graph, inicio de sesión, cliente y motor de escritura, script de prueba real) en un comando que refleja las tarjetas admitidas como tareas de UN bucket de un plan de Microsoft Planner, del repositorio al plan y nunca al revés.
- Código: `tools/sl_cli.py` gana las formas de `planner`: sin argumento (vista previa local sin red, con la huella de lectura del dominio `planner-read`), `login` y `login poll` (c34), `logout` (borra la caché local; la skill lo nombra y nunca lo ejecuta), `init PLAN BUCKET` (dos pasos con huella, escribe `docs/product/planner.json`), `read --confirm HUELLA` (renueva la sesión una vez, lee sólo con GET, nunca guarda) y `write CLAVE --confirm HUELLA` (como mucho una escritura por invocación; guarda el id de la tarea en `docs/product/planner-map.json` antes de escribir los detalles; `Guardado:` siempre que el mapa cambió, aunque lo que siga falle; mensajes propios para una tarea creada sin descripción o actualizada sólo en parte). `tools/sl_planner.py` suma `probe_task`, `plan_title` y `bucket_title`; `tools/sl_product.py` suma las clases de archivo `planner` y `plannermap` al área del producto; `synclayer/launcher.py` acepta `planner`, valida los dos ids de `init` (28 caracteres) y suma un tope propio de argumentos para esa forma. Una sola puerta de escritura (`_planner_write`) e importaciones diferidas de los módulos de Microsoft sólo dentro de las funciones de `planner`: ningún otro subcomando abre red.
- Skill: `tools/commands_src/planner.md` suma el flujo de sincronización y `init` (con la lista cerrada de git `PLANNER_ALLOWED`, seis líneas) a su `login`. Una pregunta antes de leer (`No leer el plan` primero) y UNA por cada escritura (`No escribir` primero), ninguna recomendada; sin lote ni modo automático, y el modo automático del sprint nunca vale como respuesta. Se regeneran las dos skills y el manifiesto: 41 archivos gestionados, árbol de 43, veintiocho skills, catorce comandos y trece subcomandos.
- Documentación: `README.md` (secciones «Integración con Planner» y «Límites de la integración con Planner», «Comandos», «Estructura», «Instalación» y «Pruebas»), `CLAUDE.md`, `rules/agentes.md`, `docs/agentes.md` (archivos gestionados, transformados al instalar) y la nota de decisión `docs/decisiones/2026-12-27-integracion-planner.md` (decisiones P1 a P10 del plan, el aplazamiento de la prueba real y la interpretación abierta de `offline_access`).
- Pruebas nuevas: `tests/test_sl_planner_cmd.py` y `tests/test_sl_planner_edges.py` (con servicio simulado y mutantes ejecutados) y `tests/test_c37_docs.py` (la documentación de la tarjeta, con mutantes ejecutados; el andamio `PLANNER_PENDING` se retiró y la prueba exige que no reaparezca), y ajustes en `tests/test_commands.py`, `tests/test_sl_launcher.py`, `tests/test_sl_prd.py` y `tests/test_sl_product.py`; reparadas `tests.test_sl_sprint_move` (su regla de `sleep` es ahora una lista cerrada) y `tests.test_planner_live_check` (fallaba con un checkout con CRLF). Verificado por módulos, sin suite completa; ninguna prueba abre red real.
- Límites: Planner no distingue una tarea hecha de una cancelada (las dos valen 100 de avance); un solo bucket; 3000 tareas activas por plan (límite del servicio) y desde 200 tareas en el bucket no se sincronizan tareas nuevas; una tarea ajena con el prefijo de una clave sin entrada deja la clave creada aparte; el código de usuario y el enlace de verificación pasan por el contexto del modelo; la caché del refresh token sólo existe en Windows y DPAPI de usuario no protege frente a otros procesos del mismo usuario; un id de Planner con `-` inicial no se puede registrar por el lanzador; los nombres del plan y del bucket con caracteres parecidos no marcados no prueban la identidad; `login` y `logout` son de un paso sin huella (reglas `permissions.ask` opcionales, heurística sin verificar); la interpretación de `offline_access` frente a «y ningún otro» queda abierta. Revisión: `salomon` por tarea, aprobado tras las correcciones; `hector` sin Critical, High ni Medium; las últimas correcciones tras su re-revisión no fueron re-revisadas por `hector`.
- Sin verificar: Microsoft y Graph reales (la prueba real, `tools/planner_live_check.py` y `docs/verificacion-planner-real.md`, se aplazó a otro entorno por decisión del propietario y no se ha ejecutado), Claude Code real (G1), la rama POSIX, PowerShell 7 y la suite completa. Las skills, las reglas y la guía nuevas sólo llegan a `~/.claude` al reinstalar con `install.ps1`; el lanzador instalado rechaza `planner` hasta entonces.

## [1.1.0] - 2026-12-26

### Añadido (Sprint s3, tarjeta c07, mods opcionales y plan de la Fase 14)

- 2026-12-26: c07, mods opcionales: revisar, resolver preguntas abiertas y versionar el plan de la Fase 14 (FR-10). Trabajo de sprint, no de un plan por fases. Tarjeta `docs/product/cards/c07-mods-opcionales-fase14.md`, rama `card/s3-c07-mods-opcionales-fase14`.

### Añadido (Sprint s5, tarjeta c36, script de prueba real del cliente de Planner)

- 2026-12-26: c36, script de prueba real del cliente de Planner y guía de verificación (FR-09 e; plan `docs/plans/2026-12-25-integracion-planner.md`, T5; rama `card/s5-c36-prueba-real-planner`; sin commitear al escribir esta entrada). Trabajo de sprint, no de un plan por fases. Script nuevo `tools/planner_live_check.py` (sólo biblioteca estándar, `sl_planner`, `sl_plannermap` y `sl_msauth`; no importa el módulo de Trello ni `sl_cli`) que ejecuta SÓLO el usuario en su consola contra un plan y un bucket descartables de Planner: exige `--this-plan-is-disposable`, `--plan` y `--bucket` válidos (si no, sale con código 2 sin comprobar módulos, sin leer el entorno, sin canjear credenciales y sin abrir red), canjea una vez el refresh token de la caché de la tarjeta c33 (sin `protector`, sin imprimir ningún token) y recorre S1 a S6 con la clave sintética `c901`: lee el bucket, crea la tarea de prueba confirmando con la huella, comprueba el emparejado por prefijo con el mapa vacío y «sin cambios», actualiza el título y envía a propósito un PATCH con un ETag viejo para ver el fallo cerrado (412). Se niega ante un bucket con tareas ajenas, pide reescribir el id del plan antes de escribir (o `--confirm-plan`), nunca borra ni archiva y no sobrescribe el informe de `--report`. Lo único que sale de Planner son los títulos de S1, escapados y recortados, en líneas con el prefijo `| `. Guía nueva `docs/verificacion-planner-real.md` (separada de la de Trello) con la preparación, los pasos S1 a S6, la orden del script y las filas vacías del registro que rellena el propietario; no da nada por verificado. Pruebas nuevas: `tests/test_planner_live_check.py` (servicio simulado `FakePlanner`; rechazo sin red, salida sin token ni texto de tareas fuera de las líneas de dato, corrida completa, rutas FAIL, prueba estática con mutantes y la prueba de la guía), en `PARAMETRIZED` y `NoHiddenChars`. No cambia ningún archivo gestionado ni el manifiesto. Límites: Graph real y Microsoft real no están verificados y el script nunca se ha ejecutado contra ellos; son pruebas contra un servicio simulado; DPAPI de usuario no protege frente a otros procesos del mismo usuario; la tarea de prueba queda en el plan hasta que se borra a mano. La entrega 2 (c37: comando, skill y documentación) sólo empieza con la aprobación del propietario. Correcciones de la revisión: un S5 fallido ya no deja que S6 envíe un PATCH real (S6 queda SKIPPED); una creación a medias o de resultado desconocido se informa como tal y no como «no se creó»; el script exige modo aislado y consola interactiva en las corridas que escriben, pide reescribir también el id del bucket antes de canjear la sesión, valida la ruta de `--report` (absoluta con unidad, sin UNC ni prefijos de dispositivo) y no imprime más que el nombre de la clase ante un error inesperado; `sl_planner` expone `shown_text`. La condición (e) de c35 (forma real del ETag, de `nextLink` y del 204, topes y alfabeto de ids) sigue abierta y pasa a c37 y a la prueba real manual. Revisión: `hector` sin Critical, High ni Medium (Low corregidos); `salomon` cambios requeridos con 2 Important, corregidos; las correcciones finales no fueron re-revisadas. Sin verificar: Claude Code real (G1), la rama POSIX y la suite completa.

### Añadido (Sprint s5, tarjeta c35, cliente de Microsoft Graph para tareas de Planner)

- 2026-12-26: c35, cliente y motor de escritura a Planner por Microsoft Graph, con falla cerrado (FR-09 y FR-16; plan `docs/plans/2026-12-25-integracion-planner.md`, T4 y T6; rama `card/s5-c35-cliente-graph-planner`; sin commitear al escribir esta entrada). Trabajo de sprint, no de un plan por fases. Módulo nuevo `tools/sl_planner.py` (sólo biblioteca estándar, `sl_plannermap` y `sl_msauth`; ASCII; no importa `os`, ni el módulo de Trello, ni lee configuración o entorno de ningún servicio). Una sola puerta de red (`HttpsTransport.send`) hacia el host fijo de Graph, TLS 1.2 o superior con verificación, sin redirecciones ni proxy; plantillas de ruta cerradas (crear tarea, leer o modificar tarea, leer o modificar detalles, leer las tareas de un bucket con su `$skiptoken` validado: mismo host, mismo bucket y sólo ese parámetro); ids validados con `valid_planner_id`; plazo por operación, por petición (30 s) y por invocación (300 s), tope de respuesta (1 MiB, 8 MiB por página), tope de 1100 peticiones y reintento sólo ante 429 (`Retry-After` entero de 1 a 30 s o espera fija 2, 4 y 8 s). El token llega como `MsCredentials` opaca y sólo `sl_msauth.bearer_header` lo lee, desde una única función; nunca va en la URL ni en un mensaje. Un 401, un 409 o un 412 fallan cerrado: sin reintento, el cliente queda detenido (toda petición posterior lanza el mismo motivo sin enviar nada) y el error lleva un mensaje fijo propio sin datos de la respuesta. Un 403 de límites de plan es `plan_full`. Motor de un paso por escritura: `preview_step` sólo lee (páginas del bucket, tareas del mapa por id y detalles) y arma el plan con el códec de c32; `sync_step` hace como mucho una escritura (crear: POST, `persist(clave, id)` y luego GET y PATCH de detalles; actualizar: PATCH de la tarea y/o de los detalles con `If-Match` del ETag leído) y sólo si `confirm(info)` devuelve exactamente `True`; la huella de 12 hex (dominio `planner-write`) ata plan, bucket, operación, clave, id, carga exacta, ETag y emparejados, de modo que un ETag que cambió entre la lectura y la escritura cambia la huella. Un POST de resultado desconocido nunca se repite (se empareja por prefijo en la invocación siguiente); los emparejados sólo se persisten tras una escritura confirmada; un fallo tras escribir algo devuelve `partial`. El mapa lo guarda quien llame con el `persist` inyectado, sólo con identificadores. Condiciones de c32 resueltas: la descripción de Graph se lee por tarea (N+1) y se normaliza CRLF a LF antes de comparar; una fila con notas por encima del tope es un aviso `desc_too_big` de esa clave y no tumba el plan. Sin subcomando, skill, lanzador ni archivo gestionado: `sl_cli` no lo importa (llega con c37) y no cambia ningún conteo ni el manifiesto. Pruebas nuevas: `tests/test_sl_planner.py` (servicio simulado `FakePlanner`) y `tests/test_sl_planner_accept.py` (los criterios de la tarjeta, con hook de eventos del intérprete y control positivo a un puerto local), en `PARAMETRIZED` y `NoHiddenChars`. Límites: son pruebas contra un servicio simulado; el comportamiento de Graph (ETag en el cuerpo como `@odata.etag`, `Prefer: return=representation` en el PATCH, 204 sin cuerpo, forma de `nextLink`, alfabeto de los ids, topes de título y descripción, códigos de límite de plan, CRLF) es un supuesto sin verificar; la ventana entre la última comprobación y la escritura la cierra sólo el ETag; plazo del DNS, handshake y cabeceras gota a gota sólo acotados por el plazo por operación (red de seguridad: el plazo del lanzador); sin proxy ni candado entre invocaciones; sin `probe_task` (llega con la baja del mapa, c37). Sin verificar: Graph real, Microsoft real, Claude Code real (G1), la rama POSIX y la suite completa. Revisión: `hector` sin Critical ni High (1 Medium corregido: una tarea ajena con prefijo `[cNN]` y descripción propia ya no se empareja ni se pisa; queda el duplicado de prefijo al crear la clave, documentado) y `salomon` aprobado con observaciones; corregidos también: `describe_write` muestra el id del plan y dice que una tarea emparejada ya existe y su descripción se reemplaza, un 409 de un POST de creación es `create_unknown`, `bucket_suspect` bloquea todo el plan mientras haya filas sin mapear (mensaje y callejón documentados), la construcción de escrituras no lanza (`bad_input`), los avisos `desc_too_big` sobreviven a un plan bloqueado y las pruebas de plazo y de cierre son más estrictas. Las correcciones finales no fueron re-revisadas.

### Añadido (Sprint s5, tarjeta c34, inicio de sesión con Microsoft Graph en dos pasos)

- 2026-12-26: c34, `planner login` y la skill `/sl-planner` (FR-15 d; plan `docs/plans/2026-12-25-integracion-planner.md`, 3.2, 3.8 y 3.9; rama `card/s5-c34-skill-inicio-sesion-graph`; sin commitear al escribir esta entrada). Trabajo de sprint, no de un plan por fases. Subcomando nuevo `planner` de `sl_cli` con sólo `planner login` (paso 1: código de usuario y enlace de verificación) y `planner login poll` (paso 2: sondeo con el tope de c33); sin huella ni `--confirm`: la pregunta del usuario entre los dos pasos es la barrera. Cada motivo de error de `sl_msauth` tiene un mensaje fijo sin datos; el código de dispositivo, el token de acceso y el refresh token nunca salen. Importación diferida de `sl_msauth` y sin protector inyectable en `sl_cli`. El lanzador pasa el inquilino y el identificador de cliente de Planner sólo al subcomando `planner`. Skill híbrida `/sl-planner` y `/synclayer-planner` (plantilla `tools/commands_src/planner.md`): paso 1, pregunta con `No seguir` primero y ninguna opción recomendada, paso 2 sólo tras la respuesta afirmativa; dice que el código y el enlace pasan por el contexto del modelo. Archivos gestionados: 41 y árbol de 43, con veintiocho skills; el manifiesto se regenera. Andamio temporal `PLANNER_PENDING` en las pruebas de documentación (lo retira c37). Pruebas nuevas: `tests/test_c34_planner.py`. Sin verificar: Microsoft real, Claude Code real, la rama POSIX y la suite completa. Revisión: `hector` sin Critical ni High (M1 mitigado, no cerrado); `salomon` aprobado con observaciones, sin Critical ni Important; las correcciones finales de Minor no fueron re-revisadas. Correcciones tras la revisión (sin re-revisión): el paso 1 ya no habla de un pendiente (mensajes propios del paso 1); por decisión del propietario (2026-12-26), ante un fallo transitorio del paso 2 la skill hace una pregunta más (`No seguir` primero, `Repetir el sondeo`, ninguna recomendada) y repite el sondeo una sola vez sólo con el sí, y los mensajes no nombran la orden del sondeo; la nota y la skill avisan del riesgo de aprobar un código que no viene de este `/sl-planner login` (comprobar aplicación y permisos `Tasks.ReadWrite` y `offline_access`) y dicen que los tokens y el código de dispositivo «nunca se imprimen ni se devuelven». Desviación declarada de las condiciones de c33: el modelo sí ejecuta `login` por la skill (P3 = b, decisión del propietario), no se muestra identidad tras el login (exigiría `/me` y un ámbito extra, contra FR-15 a) y, además del código de usuario, sale la URL de verificación de lista cerrada. Pendiente para c37: documentar Planner, las reglas `permissions.ask` opcionales sobre `planner` y `rules/agentes.md` y `docs/agentes.md`.

### Añadido (Sprint s5, tarjeta c33, autenticación con Microsoft Graph) Límite: un fallo permanente de `status` (401, 403, 404...) se presenta como transitorio; cuesta como mucho un sondeo inútil de 300 s.
- 2026-12-26: c33, autenticación delegada con Microsoft Graph por código de dispositivo y caché cifrada del refresh token (FR-15; plan `docs/plans/2026-12-25-integracion-planner.md`, T2 y T3; rama `card/s5-c33-autenticacion-graph-planner`; sin commitear al escribir esta entrada). Trabajo de sprint, no de un plan por fases. Módulo nuevo `tools/sl_msauth.py` (sólo biblioteca estándar y `ui_config`, ASCII): host fijo de inicio de sesión de Microsoft, TLS 1.2 o superior, sin redirecciones ni proxy; inquilino y client id sólo GUID, leídos de `SYNCLAYER_PLANNER_TENANT` y `SYNCLAYER_PLANNER_CLIENT_ID`; scope `Tasks.ReadWrite` más `offline_access`. `start_login` devuelve sólo el código de usuario y la URL de verificación (de una lista cerrada) y guarda el código de dispositivo cifrado; `poll_login` sondea con tope de 300 s y guarda sólo el refresh token; `refresh` rota el token escribiendo la caché antes de devolver; `logout`. Caché en `%LOCALAPPDATA%\SyncLayer\planner` cifrada con DPAPI; fuera de Windows falla cerrado. El inicio pendiente se conserva ante cortes de red, 5xx, tiempo agotado y Ctrl+C (decisión del propietario) y se borra ante errores terminales. Sin subcomando, skill, lanzador ni archivo gestionado: `sl_cli` no lo importa y no cambia ningún conteo ni el manifiesto. Pruebas nuevas: `tests/test_sl_msauth.py` (98), en `PARAMETRIZED` y `NoHiddenChars`. Límites: DPAPI de ámbito de usuario no protege frente a otros procesos del mismo usuario (incluida la herramienta de shell del modelo); no se comprueba qué cuenta aprobó el código ni el inquilino del token guardado; sin candado entre invocaciones; una CA de inspección vería los tokens. Condiciones para c34: el modelo nunca ejecuta el login y no se puede pasar un protector propio. Revisión: `salomon` aprobado con observaciones, sin Critical ni Important; `hector` sin Critical ni High, hallazgos corregidos. Verificado por módulos, sin suite completa. Sin verificar: Microsoft real, Claude Code real (G1), la rama POSIX y PowerShell 7.

### Añadido (Sprint s5, tarjeta c32, códec de tareas de Planner)

- 2026-12-26: c32, códec de tareas de Planner y mapa tarjeta-tarea (FR-16 y FR-09; plan `docs/plans/2026-12-25-integracion-planner.md`, T1; rama `card/s5-c32-codec-mapa-planner`; sin commitear al escribir esta entrada). Trabajo de sprint, no de un plan por fases. Módulo nuevo `tools/sl_plannermap.py` (puro, sólo biblioteca estándar, `sl_boardmap` y `sl_product`; sin E/S, red, procesos ni entorno): valida y serializa `planner.json` (plan y bucket) y el mapa tarjeta-tarea (esquema 1, ids de Planner de 28 caracteres, tope de 64 KiB y 1000 entradas, errores de mensaje fijo sin eco); `render_task` arma el título `[cNN] <título>` (recortado a 255 unidades UTF-16), la descripción (bloque de `sl_boardmap.render_card`, hasta 16384) y `percentComplete` (Backlog y To Do 0, In Progress 50, Done y Cancelled 100); `parse_title` y `parse_description` son la inversa estricta; `planner_view` empareja por prefijo y mapa (con `key_mismatch`, `ambiguous_match`, `id_taken`, `bad_task_text` y el aviso `duplicate_marker`); `plan_sync` calcula crear, actualizar o `sin cambios` y `describe` lo describe. `plan_sync` es una copia propia para no tocar el código de Trello (unas 100 líneas duplicadas que pueden divergir). Sin subcomando, skill ni archivo gestionado: no cambia `sl_cli`, el lanzador, el manifiesto ni ningún conteo. Pruebas nuevas: `tests/test_sl_plannermap.py` (61), en `PARAMETRIZED` y `NoHiddenChars`. Condiciones para el motor (c35) y la prueba real (c36): con la descripción sin leer siempre se propone `update` (hay que leer el detalle de cada tarea y tolerar un posible CRLF de Graph); una fila con notas de más de 16384 unidades tumba todo el plan; el alfabeto del id, los topes y que `percentComplete` 50 se vea como «En curso» no están verificados contra Graph. Revisión: `salomon` aprobado con observaciones, sin Critical ni Important (tres Minor corregidos sin re-revisión); `hector` no aplica. Verificado por módulos, sin suite completa. Sin verificar: Graph real, Claude Code real (G1), la rama POSIX y PowerShell 7.

### Añadido (Sprint s3, tarjeta c08, HISTORY.md con secciones versionadas)

- 2026-12-25: c08, `HISTORY.md` puede tener secciones `## [X.Y.Z] - AAAA-MM-DD` además de `## [Sin publicar]` sin romper las pruebas de documentación (FR-10). Trabajo de sprint, no de un plan por fases.
- Nuevo ayudante `tests/history_ref.py` (no es un `test_*.py`): define qué es una sección válida (`## [Sin publicar]` o `## [X.Y.Z] - AAAA-MM-DD`; un `## [Otra]`, un `## [1.0] - x` o un `## 2026-...` cierran la sección anterior pero no cuentan), tolera BOM y CRLF y lee el encabezado sin cruzar saltos de línea. `section_with(md, patrón)` da el cuerpo de la primera sección válida donde la entrada casa (primero `[Sin publicar]`, luego las versionadas) o `None`.
- Las 14 verificaciones de documentación que leían sólo `[Sin publicar]` (en `tests/test_c05_docs.py` (3), `test_c06_docs.py`, `test_c20_docs.py`, `test_phase5_docs.py`, `test_phase7_docs.py`, `test_phase8_readme.py`, `test_phase9_docs.py`, `test_phase10_docs.py`, `test_phase11_docs.py`, `test_phase12_docs.py`, `test_phase13a_docs.py` y `test_phase13b_docs.py`) usan ese ayudante en lugar de una expresión regular propia, con las mismas frases fijadas. Siguen exigiendo la entrada dentro de alguna sección válida, no en cualquier parte del archivo.
- Nuevo `tests/test_history_sections.py`: pruebas del ayudante y de las 14 verificaciones sobre el `HISTORY.md` real con su contenido movido a una sección versionada (en memoria; el archivo no cambia de forma), también con CRLF y BOM, con un mutante por verificación que quita la entrada y otro que la deja fuera de toda sección válida. La clase `WholeModulesOnVersionedHistory` apunta la constante `HISTORY` de los 12 módulos a un archivo temporal con ese texto movido y corre sus pruebas que leen `HISTORY.md`.
- Son pruebas sobre texto con mutantes ejecutados; no impiden añadir texto que contradiga una entrada. Sin verificar: la suite completa (sólo por módulos).

### Añadido (Sprint s3, tarjeta c06, guarda de escritura de los agentes)

- 2026-12-25: c06, guarda de escritura real para los agentes de planes y de documentación (FR-10; plan `docs/plans/2026-12-25-c06-guarda-escritura-agentes.md`, rama `card/s3-c06-guarda-escritura-agentes`). Trabajo de sprint, no de un plan por fases.
- Nuevo modo `docs` del hook `hooks/agent_guard.py` y lista negra ampliada del modo `planner` (más carpetas de configuración y de editor, carpetas de instrucciones de otras herramientas de IA, `agents`, `rules`, `skills` y `commands` sólo como primer segmento bajo el cwd, y más archivos de instrucciones). `docs` permite sólo el `CLAUDE.md` de la raíz del cwd; un cwd cuyo último segmento es una de esas carpetas bloquea todo.
- Cableados en `agents/atlas.md` (`planner`) y `agents/shakespeare.md` (`docs`), con el matcher `Write|Edit|NotebookEdit|MultiEdit` y sin Bash.
- Los dos agentes dejan de copiarse al proyecto: tres copias y un árbol de cinco (antes cinco y siete); siguen el nivel global. Las copias de proyecto viejas quedan huérfanas: limpieza manual, sin migración por código (borrar a mano las copias del proyecto y `.claude/synclayer-manifest.json`, y después `/sl-level N` y `/sl-apply`; `/sl-level --inherit` borra también el nivel del proyecto y ya no sirve con un estado de cinco entradas).
- Los SVG `agent-catalog-dark`, `agent-catalog-light` y `slide-3-roster` van al backlog con el rótulo anterior.
- Es una heurística, no un sandbox. Sin verificar: Claude Code real (G1), la rama POSIX, PowerShell 7 y la suite completa.
- Verificado por módulos, sin suite completa.

### Corregido (medición por tarjeta, inicio de llamada)

`tools/usage_report.py` (`_acc_head`): el inicio de una llamada de subagente (`start`) ya no toma la hora mínima de cualquier línea, sino sólo la de líneas `user` o `assistant`. Claude Code copia al principio de cada transcripción líneas `attachment` de tipo `queued_command` heredadas de la sesión principal, con su hora original (horas antes), lo que asignaba la llamada a la tarjeta equivocada en `sprint measure` e inflaba `agent_seconds`. `end` no cambia. Pruebas nuevas: `test_start_ignores_inherited_queued_command_attachments` y `test_inherited_attachments_do_not_move_start_before_first_real_line` (`tests/test_usage_report.py`) y `test_a_call_with_an_inherited_prefix_counts_for_the_card_of_its_real_start` (`tests/test_sl_measure.py`). Goldens sin cambio. El reparto por tarjeta ya guardado en `product.json` no se recalcula solo. Límite: el texto del catálogo del reporte (`_ES`/`_EN`) sigue diciendo «primera marca de tiempo» a propósito (cambiarlo rompería los goldens); ya no es exacto. También se fijó por prueba que `end` sigue tomando la hora máxima de cualquier línea y que un archivo sólo con `attachment` no tiene inicio (usa `fallback_time`, aproximado).

### Añadido (Sprint s2, tarjeta c20, refresco del Dashboard)

- 2026-12-24: c20, forma `sprint dashboard` de `/sl-sprint`: genera y refresca la página del Dashboard con una sola orden (FR-13 y NFR-09; plan `docs/plans/2026-12-24-c20-dashboard-refresco.md`, rama `card/s2-c20-dashboard-refresco-una-accion`; sin commitear al escribir esta entrada). Decisión del propietario (D10): forma de un subcomando existente, sin subcomando, skill ni archivo gestionado nuevos. `sl_cli sprint dashboard` (un paso, sin huella, sin git y sin pregunta) lee el estado con `_dash_collect`, lo convierte con `sl_dashpage.render` y escribe SÓLO `.synclayer/dashboard.html` con `ui_config.write_data_file`; nunca toca `docs/product`. Sólo escribe si el `.gitignore` de `.synclayer` es exacto (`*` y LF); si falta o es distinto, sale 1 con un mensaje fijo y no crea nada. `--cwd` debe ser la raíz del proyecto. Con `product.json` ausente o inválido sale 0 y la página muestra el estado inválido. La consola imprime sólo líneas fijas (`Alcance:`, `Gitignore de .synclayer:`, `Escrito:`, `Estado del producto:`, `Generado:` y `Nota:`), nunca un dato del producto. La página no se actualiza sola (`move`, `next`, `start` y `close` no la regeneran): se vuelve a generar con `/sl-sprint dashboard` y se abre a mano. Decisión F3 del propietario, contra la recomendación del plan: una `dashboard.html` ajena existente (sin el marcador) se REEMPLAZA sin copia; la tarjeta pedía «destino propio con marcador», desviación declarada. En `tools/sl_cli.py`: `sl_dashpage` en el bloque de carga, `_dash_target_ok`, `_dash_write`, `_sprint_dashboard`, los `MSG_DASH_*` y `DASH_STATE_TEXTS`; el despacho va antes de `_backlog_load`. La skill (`tools/commands_src/sprint.md`) gana la sección `dashboard` (una orden del lanzador, sin git; 33 bloques) y se regeneran las dos skills de sprint y el manifiesto; el lanzador y los conteos no cambian (39 gestionados, árbol de 41, veintiséis skills). Pruebas nuevas: `tests/test_sl_dashcmd.py` (59) y `tests/test_dash_git.py` (8, git real; se salta sin git); verificadores vecinos ajustados con su mutante. Límites sin verificar: el archivo ajeno se pisa sin copia; ventana residual entre la última comprobación y el reemplazo; `exacto` no prueba que la página no esté versionada (un repositorio ajeno con `git add -f`, POSIBLE, no comprobado); los datos son del repositorio y salen sin verificar; el navegador real, el modelo real siguiendo la skill (G1), la rama POSIX, PowerShell 7 y la suite completa. Las skills nuevas sólo llegan a `~/.claude/skills/` al reinstalar con `install.ps1`. Revisión: `salomon` por tarea (T1 a T4 aprobados con observaciones) y `hector` sin Critical, High ni Medium (4 Low: 3 documentados, 1 corregido); la última pasada de correcciones no fue re-revisada. Verificado por módulos, sin suite completa.

### Añadido (Sprint s2, tarjeta c19, página del Dashboard)

- 2026-12-24: c19, página del Dashboard del proyecto como función pura (FR-13, NFR-03 y NFR-09; plan `docs/plans/2026-12-24-c19-dashboard-pagina.md`, rama `card/s2-c19-dashboard-pagina-escapada`; sin commitear al escribir esta entrada). Módulo nuevo `tools/sl_dashpage.py` (sólo biblioteca estándar, `sl_dash` y `sl_product`; sin E/S, red, procesos ni entorno): `render(data)` devuelve los bytes de una página estática ASCII a partir del dict de `_dash_collect`, y `escape(text)` escapa un texto de datos. La página empieza por el tipo de documento y el marcador `PAGE_PREFIX`, el archivo se llamará `dashboard.html` (`PAGE_FILE`), lleva una CSP en `<meta>` (`default-src 'none'`) y no trae CSS, scripts, `href`, `src`, formularios ni controles; seis secciones (avisos, sprint, en curso, hecho, por hacer, planificado). Todo dato sale escapado dentro de `<bdi>`; los controles, bidi, ancho cero, espacios Zs distintos de U+0020 y marcas combinantes apiladas (también una Mn o Me en el índice 0) salen como `<U+XXXX>` visible; el marcador `(recortado)` va fuera del `<bdi>`. Topes: 200 problemas, 100 tarjetas por lista, 10 sprints y 10 releases, 50 claves por release, 200 caracteres por título, enteros hasta 10**15; peor caso medido, unos 3,4 MB. Con el estado inválido, ausente o con fallo interno, los cuatro grupos dicen «no disponible» con el mensaje fijo; una tarjeta bloqueada nunca se presenta como «la siguiente»; `render` nunca lanza (página fija de fallo interno, sin eco de los datos). `tools/sl_product.py` gana `lookalike_indexes` (`has_hidden_chars` no cambia). Sin subcomando, skill, archivo gestionado ni escritura: eso es c20 (que escribirá con `write_data_file` y pedirá su propia revisión de seguridad). No cambia el lanzador, el manifiesto ni los conteos. Pruebas nuevas: `tests/test_sl_dashpage.py` (119) y `C19Lookalikes` en `tests/test_sl_product.py`; `tests/test_sl_dash.py` normaliza CRLF a LF al leer `tools/sl_dash.py` (prueba de ASCII y sin CR); los registros en `PARAMETRIZED` y `NoHiddenChars`. Límites sin verificar: las marcas Mc y los blancos que no son Zs (p. ej. U+1D159) no se marcan; textos legítimos (hindi con Mc, hebreo o árabe con dos marcas, vietnamita descompuesto) salen como `<U+XXXX>`; ninguna tabla cubre todo punto de código invisible; el navegador real, la CSP en `<meta>` desde `file://` y el dibujo de `<bdi>` y las marcas no se verificaron (V1 y V2 del plan). Revisión: `salomon` aprobado con observaciones y `hector` sin Critical, High ni Medium; la última corrección (marca en el índice 0) `hector` la revisó sólo hasta el diseño. Verificado por módulos, sin suite completa.

### Añadido (Sprint s2, tarjeta c18, capa de datos del Dashboard)

- 2026-12-24: c18, capa de datos de sólo lectura del Dashboard del proyecto (FR-13; plan `docs/plans/2026-12-24-c18-dashboard-datos.md`, rama `card/s2-c18-dashboard-datos-proyecto`; sin commitear al escribir esta entrada). Decisiones del propietario: el Dashboard será una página estática generada en `.synclayer/` (la hacen c19 y c20), `sprint` gana tres líneas y los días usados son días completos transcurridos. Módulo nuevo `tools/sl_dash.py` (puro, sólo biblioteca estándar y `sl_product`; sin E/S, red, procesos ni entorno; no importa `sl_trello`) con `build`, `days_used`, `valid_instant` y `DashError`; `sl_product.points_done` pasa a ser la única fuente de los puntos terminados. En `tools/sl_cli.py`: extracciones sin cambio de comportamiento (`_cards_load`, `_sprint_pick`, `_board_sorted`, `_board_configured`), el lector tolerante `_dash_load` y `_dash_collect` (no lanza por el contenido, no imprime ni escribe; sin subcomando ni skill todavía) y tres líneas nuevas de `sprint` con un sprint abierto: `Tokens medidos en el sprint`, `Puntos terminados` y `Dias usados` (o `no se pudo calcular`). Las cifras del diccionario son las mismas que imprimen `sprint`, `sprint next` y `backlog`. Con el estado del producto ausente, inválido o con fallo interno no lanza: marca el estado con un mensaje fijo y sin cifras. `sl_cli` importa `sl_dash` en el bloque de carga: si falta, todos los subcomandos caen a `MSG_LOAD`. No cambia el lanzador, el manifiesto ni ningún conteo (siguen 39 archivos gestionados, árbol de 41 y veintiséis skills). Pruebas nuevas: `tests/test_sl_dash.py` y `tests/test_sl_dash_data.py`, que no abren red. Condiciones para c19 y c20 (escapado completo de todo texto, topes de página, valores vacíos, escritura sólo con `ui_config.write_data_file` y revisión de seguridad propia): plan, sección 11. Límites: los títulos salen sin sanear (el escapado es de c19), `record` sólo dice que existe una entrada con ese nombre y `measured_tokens` puede estar desfasado. Revisión: `salomon` por tarea (T1 a T5, y dos veces sobre T5 y la capa) y `hector` sobre T2 y T5 en dos rondas, sin Critical, High ni Important abiertos; la última tanda de correcciones no fue re-revisada. Sin verificar: Claude Code real, la rama POSIX, PowerShell 7, la suite completa y todo lo de la página.

### Añadido (Trello amigable, entrega 1, T1 a T9)

- 2026-12-24: revisión final (T11) de la entrega 1 de Trello amigable: `salomon` aprobado con observaciones (0 Critical, 0 Important, 6 Minor) y `hector` 0 Critical, High y Medium (3 Low). Corregidos los Minor: los textos de ayuda ya no mandan a `board init` cuando existe `board.json` (cambiar de lista es manual: borrar `docs/product/board.json`, vaciar `docs/product/board-map.json` y luego `/sl-board setup` o `/sl-board init LISTA`), `Sin cambios` y `Se salta` cuentan sólo claves con fila, `failed_key` se valida, plural de `1 tablero mas`, textos neutros para `boards` y S12 inconcluso con listas fuera del tope. Low aceptados: las huellas de `boards` y `lists` no atan la identidad de las credenciales, los nombres de tableros de terceros llegan al contexto (mitigado, sin verificar en real) y el import de `sl_cli` en `trello_live_check`. Correcciones no re-revisadas.
- 2026-12-24: entrega 1 de Trello amigable (plan `docs/plans/2026-12-22-trello-amigable.md`, rama `feat/trello-amigable`; trabajo fuera del flujo de sprints): `/sl-board` se explica en lenguaje llano y se configura de forma guiada, sin escribir nada nuevo en Trello. T1, bloque `Resumen:` en español llano en `board`, `board read` y `board write` (sólo claves, campos y motivos de una tabla cerrada, nunca títulos, ids ni huellas; tope de 20 claves). T2, `board check` local con `Comprobacion:` y `Como arreglarlo:` y la huella `Huella de la comprobacion` (dominio `board-check`). T3, `sl_cli sprint` imprime `Tablero: configurado|sin configurar` y la skill de sprint avisa, tras `start`, `move` y `close`, de que el tablero no se actualiza solo. T4, la skill muestra al usuario sólo el `Resumen:` y las líneas `| `, y las preguntas repiten el resumen. T5, tres rutas GET nuevas en `sl_trello` (tableros del miembro, listas de un tablero e información de una lista) con topes de 50 tableros, 50 listas y 512 caracteres por nombre. T6, `board check --confirm` con red, un solo GET. T7, `board boards` y `board lists TABLERO` (huellas `board-boards` y `board-lists`, sólo lectura) con propuesta de lista por nombre exacto. T8, la skill suma `check` con red y `setup` guiado hasta elegir la lista (tandas de 3 opciones más `Ninguno de estos`; la lista elegida se guarda con `init`, esquema 1). T9, pasos S10 a S12 de sólo lectura en `tools/trello_live_check.py`. Siguen 39 archivos gestionados, árbol de 41 y veintiséis skills; cambian las dos skills de `board` y las dos de `sprint` y el manifiesto. README: «Integración con el tablero» y «Límites de la integración con el tablero» al día; fila V7 vacía en `docs/verificacion-trello-real.md`.
- Límites: listar tableros revela al contexto de la sesión los nombres de todos los tableros abiertos del token (texto de terceros); las huellas de `boards` y `lists` atan el estado de las credenciales y no su valor, y no son una confirmación del usuario; `board setup` es un flujo de la skill y no una forma de `sl_cli`. Deuda Minor: el plural de un aviso con un solo elemento y una frase de la skill de `check` sin fijar por prueba. Sin verificar: las rutas de lectura contra un Trello real (V7), Claude Code real (G1), la rama POSIX y PowerShell 7. Hay que reinstalar con `install.ps1`: las skills sólo llegan a `~/.claude/skills/` así.

### Añadido (prueba real automatizada de Trello)

- 2026-12-22: `tools/trello_live_check.py`, script que el USUARIO ejecuta en su consola para automatizar V1 a V6 de `docs/verificacion-trello-real.md` contra una lista descartable (rama `feat/prueba-trello-real`). Sólo biblioteca estándar y el motor existente (`sl_trello`, con `sl_boardmap`): sin lanzador, `sl_cli` ni git, sin red propia, mapa en memoria y filas sintéticas c901 a c905. Exige `--this-list-is-disposable`, rechaza una lista con tarjetas que no lleven el marcador de una clave c9xx (cero escrituras) y nunca imprime texto de Trello ni credenciales. Pasos S1 (credenciales falsas), S2 a S5 (vista previa, altas, ida y vuelta, actualización) y S6 a S8 semimanuales (marcador plantado, archivada, borrada con `probe_card`); S9 (429 y visibilidad) se declara NO PROBADO. Pruebas: `tests/test_trello_live_check.py` (servicio simulado, sin red). El script NUNCA se ha ejecutado contra un Trello real: nada de lo que hace está verificado.

### Añadido (hallazgos de la prueba real de Trello)

- 2026-12-22: cuatro hallazgos de la prueba real de `/sl-board` (plan `docs/plans/2026-12-22-hallazgos-prueba-real-trello.md`, evidencia en `docs/verificacion-trello-real.md`; rama `fix/hallazgos-trello`, fuera del flujo de sprints). (1) Aviso de marcador duplicado: una tarjeta abierta del tablero con el marcador de una clave que ya está en el mapa deja un `Aviso:` en `board read` y `board write` (antes se ignoraba en silencio); sólo avisa, nunca bloquea ni empareja. (2) Los errores de Trello nombran la clave y el estado HTTP (sin texto de Trello; el 429 agotado no lleva número). (3) Forma nueva `board unmap CLAVE`: quita del mapa la entrada de una tarjeta borrada en Trello, en tres pasos con huella (`board-unmap-read` y `board-unmap`), dos preguntas propias y sólo GET en Trello; sólo procede si la lectura confirma que la tarjeta no existe (la lista sin su id y el GET por id con estado 404), nunca quita una archivada o movida de lista y termina con el commit `product: board unmap <clave>`. (4) El aviso de una tarjeta archivada dice cómo resolverla: desarchivarla en Trello o borrarla allí y usar `unmap`. `BOARD_ALLOWED` pasa a siete líneas. Skills de `/sl-board` y `/synclayer-board` regeneradas y manifiesto al día; siguen 39 archivos gestionados, árbol de 41 y veintiséis skills.
- Límites: el estado 404 exacto de una tarjeta borrada se observó en real (2026-12-22, `tools/trello_live_check.py`, S8); una tarjeta movida a un tablero que el token no ve podría tratarse como ausente (posible, sin verificar); la huella de la baja no prueba la ausencia (la protección es la lectura repetida justo antes de quitar la entrada); `unmap` necesita las credenciales y abre red; las pruebas de la skill son de presencia de frases. Sin verificar: V1 a V5 observadas en parte en el registro de la guía de verificación, V6 sin hacer y el resto sin verificar contra un Trello real; Claude Code real, la rama POSIX y PowerShell 7. Hay que reinstalar con `install.ps1` para que lleguen las skills y la guía.

### Añadido (Sprint s1, tarjeta c05, integración con el tablero)

- 2026-12-21: c05, comando de usuario `/sl-board` y `/synclayer-board` para la integración con el tablero (FR-04, FR-09, AC-07 y AC-09; plan `docs/plans/2026-12-21-c05-comando-integracion-tablero.md`, nota de decisión `docs/decisiones/2026-12-21-integracion-trello.md`, rama `card/s1-c05-comando-integracion-tablero`; sin commitear al escribir esta entrada). Refleja las tarjetas admitidas del repositorio en UNA lista de un tablero de Trello, del repositorio al tablero y nunca al revés, uniendo la vista previa (c02), el mapa (c03) y el motor de escritura (c04). Subcomando nuevo `board` de `sl_cli` (`board`, `board init LISTA`, `board read` y `board write CLAVE`): sin argumento muestra una vista previa local sin red y, si todo está listo, la huella de lectura; `init` guarda el id de la lista en `docs/product/board.json` (versionado, dos pasos con huella, sin red); `read` lee la lista (sólo GET) con una pregunta previa; `write` hace como mucho UNA escritura en Trello con la huella de esa escritura y guarda el mapa en `docs/product/board-map.json`, con un commit por escritura. Las credenciales son las variables de entorno del usuario `SYNCLAYER_TRELLO_KEY` y `SYNCLAYER_TRELLO_TOKEN`: nunca en el repositorio, nunca en el chat; el lanzador las pasa sólo al subcomando `board` y `sl_cli` importa el motor sólo dentro de dos funciones. Una pregunta antes de leer el tablero y UNA por escritura, con la opción de no hacerlo primera y ninguna recomendada; un «No» termina la invocación. Una tarjeta mapeada archivada en Trello pasa de bloquear el lote a un aviso que salta sólo esa clave. Lista cerrada propia de órdenes de git para la skill (`BOARD_ALLOWED`, seis líneas; `GIT_LINES` sigue en 22). Cambia el lanzador (archivo gestionado), `rules/agentes.md` y `docs/agentes.md` (enumeraciones: trece comandos, doce subcomandos), el manifiesto y los conteos: 39 archivos gestionados, árbol de 41 y veintiséis skills. README: secciones «Integración con el tablero» y «Límites de la integración con el tablero». Pruebas nuevas: `tests/test_sl_board_cmd.py`, `tests/test_sl_board_engine.py` y `tests/test_board_git.py`, más la clase `C05Board` de `tests/test_commands.py`; ninguna abre una conexión real a Trello. El andamio `BOARD_PENDING` de las pruebas de documentación se retiró (T10a) y `tests/test_c05_docs.py` fija esta documentación. Límites: las credenciales las hereda toda orden de la sesión (mitigación, no control), la huella no es una confirmación del usuario, la lista de destino sale de un archivo del repositorio, `board write cNN --confirm H --show-paths` supera el tope de argumentos del lanzador, el tablero es de terceros y las notas y los títulos se publican tal cual. Sin verificar: contra un Trello real (V1 a V5: TLS y errores reales, paginación y archivadas, ida y vuelta de `name` y `desc`, 429 real, visibilidad inmediata; se hacen con un tablero descartable antes de usarlo con uno real), que la herramienta de shell herede las variables, Claude Code real, la rama POSIX, PowerShell 7 y la suite completa. Las skills nuevas sólo llegan a `~/.claude/skills/` al reinstalar con `install.ps1`.

### Añadido (sprint s1, tarjetas c01 a c04)

- 2026-12-19: c01, decisión del medio de escritura a Trello: `docs/decisiones/2026-12-19-medio-escritura-trello.md` (carpeta nueva `docs/decisiones/`, notas de decisión). Recomienda la opción B, API REST directa desde una herramienta en `tools/` con sólo biblioteca estándar, porque la sesión no trae ningún conector MCP de Trello (FR-05); la opción A queda como alternativa y FR-05 exige una revisión de seguridad antes de integrar. Estado del documento: recomendación a confirmar por el propietario del producto. Sólo documentación: no cambia código.
- 2026-12-19: c02, vista previa sin red de los campos del tablero (plan `docs/plans/2026-12-19-c02-vista-previa-tablero.md`, rama `card/s1-c02-vista-previa-tablero`; sin commitear al escribir esta entrada). Forma nueva de sólo lectura `sl_cli backlog preview`: imprime, por tarjeta admitida, sólo la lista blanca de FR-02 (clave, título, estado, puntos, tokens y release con sus notas). Módulo nuevo `tools/sl_board.py` (puro, sólo biblioteca estándar, sin E/S ni red), con `preview_rows`, `BoardError` y `FIELDS`. Las tarjetas canceladas se listan con estado `Cancelled` (decisión del propietario, 2026-12-19). Falla cerrado (exit 1, mensaje fijo, sin vista previa parcial) si una tarjeta admitida no se puede leer, está repetida, es de otro slug o su espejo difiere de `product.json`, o si el estado no tiene la forma esperada; `backlog preview` con una clave o con `--confirm` es exit 2. Las notas salen tal cual (D7). No cambia el lanzador, el manifiesto, ningún conteo ni skill: el comando de usuario y la sincronía con el tablero llegan en las tarjetas c03 a c05. Efectos en código compartido: `_RELEASE_HEADING_RE` ya no cruza saltos de línea; `_history_problems` da `bad_version` para cualquier línea que empiece por `## [` y no sea un título completo (también dentro de bloques de código de `HISTORY.md`); `_release_notes_body` acepta los títulos ya calculados; `_say_rows` devuelve cuántas líneas mostró. Pruebas nuevas: `tests/test_sl_board.py` y `tests/test_sl_board_cli.py` (en `PARAMETRIZED` de `tests/test_rename.py` y en `NoHiddenChars`). Sin verificar: la salida con un Claude Code real, la rama POSIX y la suite completa.
- 2026-12-21: c03, mapa entre tarjetas del repositorio y del tablero e idempotencia (FR-07 y FR-08; rama `card/s1-c03-correspondencia-tarjetas-tablero`; sin commitear al escribir esta entrada). Decisión del propietario: el mapa vive en el archivo versionado `docs/product/board-map.json`, con la forma `{"schema": 1, "cards": {"cNN": "<24 hexadecimales en minúscula>"}}`; nunca guarda credenciales, tokens, URLs ni títulos. Nota de decisión: `docs/decisiones/2026-12-21-mapa-tarjetas-tablero.md`. Módulo nuevo `tools/sl_boardmap.py` (puro, sólo biblioteca estándar, `sl_product` y `sl_board`, sin E/S ni red): valida y serializa el mapa (`parse_map`, `validate_map`, `serialize_map`, `empty_map`, `MapError`) y calcula el plan de sincronización (`plan_sync`) y sus líneas de vista previa (`describe`). Repetir la sincronización sin cambios no crea ni actualiza nada y la vista previa dice `sin cambios`. Falla cerrado ante tarjeta del mapa ausente del tablero, id repetido, tarjeta del tablero mal formada o mapa lleno; las claves huérfanas sólo avisan y nunca se borran. Todavía sin E/S del archivo, sin comando ni skill: llegan con las tarjetas c04 y c05. No cambia el lanzador, el manifiesto, `sl_cli` ni ningún conteo. Pruebas nuevas: `tests/test_sl_boardmap.py` (en `PARAMETRIZED` de `tests/test_rename.py` y en `NoHiddenChars`). Sin verificar: contra un Trello real, la salida con un Claude Code real, la rama POSIX y la suite completa.
- 2026-12-21: c04, motor de escritura a Trello (FR-03, FR-04 y FR-06; plan `docs/plans/2026-12-21-c04-escritura-trello.md`, rama `card/s1-c04-escritura-trello`; sin commitear al escribir esta entrada). Módulo nuevo `tools/sl_trello.py` (sólo biblioteca estándar y `sl_boardmap`; sin `os`, sin imprimir ni registrar): lector de credenciales desde un mapeo de entorno (`SYNCLAYER_TRELLO_KEY` y `SYNCLAYER_TRELLO_TOKEN`, nunca en el repositorio), cliente HTTPS con host fijo `api.trello.com`, TLS verificado, sin redirecciones, sólo estado 200, JSON estricto, plazo por operación (15 s), por petición (30 s) y por invocación (300 s), topes de respuesta (1 MiB y 8 MiB), ritmo mínimo de 0,25 s, reintento sólo ante 429 (3 reintentos, con esperas de 2, 4 y 8 s) y tope de 1100 peticiones por invocación; y un motor (`preview_step`, `sync_step`, `describe_write`, `WriteInfo`) que lee el tablero, empareja por marcador, calcula el plan con `plan_sync` y hace como mucho UNA escritura por invocación, sólo tras una función de confirmación que devuelva `True` exacto (otra respuesta: `declined`, código 0, ninguna escritura). Las credenciales viven en un objeto opaco que no se imprime ni se copia y sólo viaja en la cabecera `Authorization`. Un POST de resultado desconocido (plazo, 5xx, conexión cortada) no se repite: se para y la invocación siguiente empareja la tarjeta por su marcador; el mapa se guarda, vía una función inyectada, tras confirmar y antes de la escritura (los emparejados) y tras cada creación. Extensión pura de `tools/sl_boardmap.py`: `render_card` y `parse_card` (el marcador `synclayer-card: cNN` es la primera línea de `desc`; `DESC_MAX` 16384 en unidades UTF-16; `name` es el título), `board_view` con `MATCH_REASONS` y `plan_sync` sin cambios. Sin comando ni skill: llegan con c05 (que debe confirmar comparando la huella y preguntar antes de leer el tablero con credenciales). No cambia `sl_cli`, el lanzador, el manifiesto ni ningún conteo. Revisión de seguridad: dos Medium cerrados y, en la re-revisión, sin Critical, High ni Medium; los Low quedan documentados como límites (plazo total con `chunked` y fase de conexión, un miembro del tablero puede bloquear el lote, el contenido se publica tal cual, sin proxy). Pruebas nuevas: `tests/test_sl_trello.py`, `tests/test_sl_trello_accept.py` (los seis criterios de la tarjeta, sin red) y las clases `Codec` y `BoardView` de `tests/test_sl_boardmap.py`. Sin verificar: contra un Trello real (ida y vuelta de `name` y `desc`, paginación de la lista, TLS real y cuerpos de error, 429 y `Retry-After`, visibilidad inmediata; la prueba real con un tablero de prueba va antes de c05), la rama POSIX y la suite completa. Límite de diseño declarado: con D3 = a todas las tarjetas admitidas (también `Done` y `Cancelled`) viven en una sola lista y nunca se archivan; a las 50 de la lista no se crea ninguna nueva (`list_suspect`) y archivar en Trello una tarjeta mapeada hace que la sincronización dé `blocked` para cualquier clave; falla cerrado, sin pérdida de datos. Condición C4 para c05: resolver la paginación de la lista (V3) y revisar `LIST_SUSPECT`; decisión PENDIENTE DEL PROPIETARIO: que una mapeada archivada sea un aviso que salte sólo esa clave. Medida UTF-16 única: `sl_boardmap.u16len`.

### Cambiado (copia inversa de `anubis`)

- 2026-12-19: el paso 2 de `agents/anubis.md` pasa a la redacción que ya usaba la copia instalada: corre sólo los archivos de prueba que cubren el código cambiado, nombrando cada uno, y no la carpeta entera ni un descubrimiento salvo que el encargo pida la suite completa. Es el cambio que el instalador detectaba como `MODIFICADO`; el manifiesto se regeneró. Sin verificar: efecto en Claude Code real.

### Añadido (cierre de la Fase 13B)

- 2026-12-18: cierre de la Fase 13B, release y agentes (plan `docs/plans/2026-12-10-fase13b-release-y-agentes.md`, rama `feat/producto-release`): 12 de 12 unidades (T1 a T11 y el cierre). C1, suite completa por módulos y en serie sobre el HEAD 3b7212a: 4370 pruebas en 48 módulos (`tests.test_install` cuenta como uno), 4369 OK y 1 fallo, el conteo literal de `_capped(` de `tests/test_sl_backlog.py`, ya corregido; tras las correcciones se reverificaron por módulos `tests.test_sl_release` (148 OK) y `tests.test_sl_cli` (176 OK, 5 saltadas), el manifiesto y las skills con `--check` (0), y no hubo re-corrida completa. C2, `hector` sobre T1 a T11: sin Critical ni High; 1 Medium posible (`.git/branches` y `.git/remotes`), corregido (la guarda de `.git` falla cerrada), y 4 Low corregidos o documentados. C3, `salomon` sobre el cambio completo contra `461941a`: cambios requeridos con 2 Important (la versión base de `prd approve`, corregida por decisión del propietario, y el bloque V6-5 de la guía, que usaba `$k:`, corregido) y 5 Minor corregidos. La pasada de correcciones no fue re-revisada por `hector` ni por `salomon`. `PHASE13B_DONE` pasa a 12 en `tests/test_phase9_docs.py` (y `tests/test_phase12_docs.py` espera 12 de 12); `PHASE13A_CLAIMS` de `tests/test_phase13a_docs.py` ahora prohíbe decir que la fase sigue abierta (las frases «en curso» y «a medias»). README («Línea de tiempo y avance»), `PLAN.md`, `CLAUDE.md` y el backlog al día; la fase sí cambió archivos gestionados (`agents/shakespeare.md`, las dos skills de release y las de `/sl-clear`, `rules/agentes.md`, `docs/agentes.md`, el lanzador y el manifiesto regenerado: 37 gestionados, árbol de 39). Avance: 13B 12 de 12 unidades, frente C 4 de 4, global 99 (fracción: 1387,5 ÷ 14 = 99,11, 10 cuadros). Pendientes en el backlog: guarda `PreToolUse` real para los agentes de documentación y de planes, `git status --ignored`, el callejón de `sprint set branch`. Del propietario, fuera del conteo: V6, V7, V8 y G1, reinstalar con `install.ps1` y la v1.0.0 de SyncLayer. Sin verificar: Claude Code real (G1), `gh release create` contra un repositorio real, los hooks `pre-push` reales, la rama POSIX y PowerShell 7.

### Corregido (Fase 13B, segunda pasada de correcciones del cierre)

- 2026-12-18: segunda pasada tras la re-revisión de la primera: `hector` sin Critical, High ni Medium (3 Low) y `salomon` aprobado con observaciones (7 Minor); todo corregido y esta segunda pasada no tuvo tercera revisión. La guarda de `.git` busca `[include]` e `[includeIf ...]` sin ancla de línea (un BOM inicial, varias secciones en una línea o un CR suelto ya no la esquivan; una URL con la palabra `include` sigue sin dar positivo) y cuenta toda entrada de `.git/remotes` y `.git/branches`, también las que se llaman como un nombre volátil (`index`, `FETCH_HEAD`). `prd approve` dice por `stderr`, con vocabulario de PRD, que no pudo leer `HISTORY.md` para la versión base, y la pregunta de `/sl-prd approve` nombra la `Version base:` que se va a fijar. La huella de `prd approve` se invalida con un cambio de la versión base, no de cualquier parte de `HISTORY.md`. Las pruebas de release toman la fecha de `HISTORY.md` de la línea `Fecha:` de la vista previa y no del reloj de la prueba. La guía `docs/verificacion-en-real.md` dice doce comandos y todo `cmd /c rmdir /s /q` va dentro de un bloque atómico con una guarda de lista blanca de la ruta. El aviso del `.gitignore` de `.synclayer` de `/sl-release` dice que `/sl-clear` además escribe un traspaso y que se puede crear a mano con el byte `*` y un salto de línea. Documentado en «Límites del release»: un `product.json` que ya existe en `0.0.0` con versiones publicadas en `HISTORY.md` (se fija `version` a mano) y el cambio de día UTC a mitad del corte (`Notas: fecha distinta`).

### Corregido (Fase 13B, pasada de correcciones del cierre)

- 2026-12-18: pasada de correcciones tras `hector` y `salomon` (hallazgos A a L). `sl_cli prd approve` toma la versión base de `HISTORY.md` cuando CREA `product.json` (misma lógica que `release init`; la base entra en la huella `prd` y la vista previa imprime `Version base: X.Y.Z`; sin `HISTORY.md` queda 0.0.0 como en la 13A y un `product.json` existente no cambia). La guarda de `.git` falla cerrado ante cualquier entrada en `.git/branches` o `.git/remotes`, detecta `include` sólo como sección `[include]`/`[includeIf ...]` (una URL con esa palabra ya no es «no verificable») y sus docstrings dicen cuatro archivos globales de git. `release notes` y `release cut` exigen que la fecha del título de la sección sea la fecha UTC de la release (`Notas: fecha distinta`). La skill de release corre `git remote` antes de delegar y exige la misma salida en el paso 8, avisa de que `release notes` pide un `.synclayer/.gitignore` exacto (retomar con `publish`) y el encargo al agente de documentación dice «besides `HISTORY.md`»; `agents/shakespeare.md` ya no menciona el diff. Guía: `${k}:` en V6-5, guarda de caracteres de `cmd` antes de cada `rmdir`, «los doce comandos». README: límites de `~/.gitconfig` enlazado y de las notas tomadas del árbol de trabajo. Pruebas nuevas con mutantes ejecutados; skills y manifiesto regenerados.

### Añadido (Fase 13B, T11)

- 2026-12-18: T11 de la Fase 13B (B12), guía de verificación en real, sección V8, sólo Markdown y pruebas: `docs/verificacion-en-real.md` gana `## V8: producto y release` con 17 bloques (`V8-1` a `V8-17`) sobre un proyecto de prueba con git y dos remotos `bare` locales de prueba (nunca reales), con las comprobaciones del flujo de producto (PRD, backlog, sprint, `next`, `measure`, `close`) y de la release (`remote`, `minor` con sus tres preguntas, `publish`, remoto inexistente, sin `gh`, varios remotos, tarjeta y `HISTORY.md` hostiles, rama que cambia `status:`, reglas `ask`, hashes de ajustes y perfil y guarda de `.git` antes y después). Cada bloque que escribe trae su copia y su restauración, el registro nace vacío (17 filas) y el GitHub Release se prueba sólo contestando «No». `tests/test_phase13b_verif.py` (nuevo) fija la sección con mutantes ejecutados; `tests/test_phase12_verif.py` lee la guía sin V8. Desviación declarada: la guía y sus pruebas las hizo `sindri` y no el agente de documentación. Ningún código ni archivo gestionado cambia. Avance: 13B 11 de 12 unidades, frente C 3 de 4, global 99 (fracción: 1379,17 ÷ 14). Sin verificar: ningún bloque contra el `~/.claude` real; Claude Code real, la rama POSIX, PowerShell 7 y la suite completa.
- 2026-12-18: corrección de la revisión de T11 (guía V8, sólo Markdown y pruebas): V8-1 crea `.synclayer\.gitignore` exacto; guardas exactas y carpeta actual en «Copia», «Restauración» y borrados; «Deshacer» encadenado (sólo si no sigues con la siguiente) y «parte de» en cada comprobación; V8-6 y V8-10 con el flujo real de `next`; bloques «Ajustes: antes», «después» y «restaurar» en V8-9 y V8-12; `GH_REPO` y `GH_HOST` antes de las acciones externas; bloque guardado de borrado en «Después». Las vallas pasaron el analizador de Windows PowerShell 5.1 y los bloques de copia, restauración, ajustes y borrado se ejecutaron contra carpetas falsas de la carpeta temporal. `tests/test_phase13b_verif.py` suma la clase `Hardening`. Sin re-revisión de `salomon` ni de `hector`.

### Añadido (Fase 13B, T10)

- 2026-12-18: T10 de la Fase 13B (B11), documentación del release: el README gana las secciones «Release» y «Límites del release», con sus entradas del índice. «Comandos» pasa a doce comandos y once subcomandos, con veinticuatro skills y las filas de `/sl-release` y de `release`; «Estructura» y «Pruebas» nombran `tests/test_release_git.py` y `tests/test_phase13b_docs.py`. Las seis reglas `permissions.ask` nuevas (`git push`, `gh release` y `git tag`, en sus formas de Bash y PowerShell) van en «Límites del release». Se retira el andamio `RELEASE_PENDING` de las pruebas de documentación. Son pruebas de presencia de frases, no de comportamiento. No cambia ningún código ni archivo gestionado. Corregido tras la revisión: el README separa `Notas: listas` (no delega) de las demás líneas `Notas:`, lista `git add -- docs/product` y los commits `product:` en las órdenes de plantilla fija, dice que `git status`, `git add` y `git commit` ejecutan los programas de la configuración de git existente, documenta el callejón de `sprint set branch`, el riesgo del agente de documentación (cualquier ruta que el usuario pueda escribir) y que la configuración de git puede redirigir el push (`mirror`, `pushurl`, `pushInsteadOf`) y `gh` apuntar a otro repositorio; las pruebas ganan `README_CMD_STALE`. El backlog ya no dice que la 13B no está aprobada. Avance: 13B 10 de 12 unidades, frente C 2 de 4, global 98 (fracción: 1370,83 ÷ 14). Sin verificar: Claude Code real, la rama POSIX, PowerShell 7 y la suite completa.

### Añadido (Fase 13B, T9)

- 2026-12-18: T9 de la Fase 13B (B7 y B10), sólo pruebas: `tests/test_release_git.py` (nuevo, 14 pruebas) ejecuta con git real las órdenes de la skill de release (todas menos `gh`) contra un repositorio temporal y dos remotos `bare` temporales (`origin` y `publico`, sin red): commits de `init`, `remote` y de la release, etiqueta anotada y push atómico con la forma exacta de la lista cerrada, con la rama y la etiqueta sólo en el remoto configurado; `git remote` lista dos nombres sin ninguna ruta, y la comprobación exacta de la skill detecta un nombre ausente. `gh` nunca se ejecuta (el ayudante sólo corre `git`; una prueba estática lo ata). `Case41InstalledEndToEnd` suma la actualización desde 35 archivos (las dos skills de release NUEVAS, el resto IGUAL) y el recorrido del lanzador instalado por `release`, `init`, `remote`, `cut`, `notes` y `guard` con el HOME señuelo intacto. Corregido tras la revisión: limpieza de temporales con `product_ref.rmtree_ro` (git deja objetos de solo lectura en Windows) en las tres pruebas con git, git por ruta absoluta, sin GH_TOKEN, GITHUB_TOKEN ni SSH_AUTH_SOCK en esa clase, los rechazos de `gh`, de versión libre y de remoto inválido comprobados por su motivo, la cadena completa ejecuta las once líneas de git de la lista y la fecha del release se compara con la fecha UTC. Sin cambios de producción ni de archivos gestionados. Avance: 13B 9 de 12 unidades, frente C 1 de 4, global 97. Sin verificar: Claude Code real y la suite completa.

### Añadido (Fase 13B, T8)

- 2026-12-17: T8 de la Fase 13B (B9): `rules/agentes.md` suma `/sl-release` a sus dos viñetas de comandos y, en `## Flujo de producto`, una viñeta de la release (dos acciones externas, push y GitHub Release, cada una con su pregunta y nunca encadenadas; sólo la sesión principal ejecuta git; las notas las escribe el agente de documentación en `HISTORY.md`; el remoto es un nombre de `product.json` comprobado contra `git remote`; es texto, no un control). `docs/agentes.md` pasa a doce comandos y veinticuatro skills (once subcomandos de `sl_cli`, 37 archivos en «Cómo revertir»), con una viñeta de `/sl-release` y la subsección «Release» (formas, remoto configurable, aviso de varios remotos para el GitHub Release, guarda de `.git` como heurística y reglas `permissions.ask` opcionales sobre `git push`, `gh release` y `git tag`, sin verificar). Manifiesto regenerado; sin cambio de conteos de archivos. Pruebas: `B9Rules` y `B9Guide` en `tests/test_phase13_agents.py` y ajustes en `test_phase8_docs`, `test_phase10_docs` y `A25Guide`. Corregido tras la revisión de `salomon` y `hector`: la intro de «Flujo de producto» y los pasos de dos fases nombran `/sl-release`; el agente de documentación solo con `Notas: faltan` y sin guarda de escritura (no es un control); la guarda solo rodea esa delegación y se enumeran sus límites; `publish` no cambia `product.json`, `HISTORY.md` ni git; el aviso de publicación suma `propietario/repositorio#N` y el marcador HTML; consejo `--repo` o `gh repo set-default` con varios remotos; reglas `ask` con `gh api`, `git tag --list` y la opcional `*gh *`. Avance: 13B 8 de 12 unidades, frente B 5 de 5, global 97. Sin verificar: Claude Code real y la suite completa.

### Añadido (Fase 13B, T7)

- 2026-12-17: T7 de la Fase 13B (B8): `/sl-sprint close` y `/synclayer-sprint close` suman el paso 7. Solo si el usuario eligió cerrar, el paso 5 salió 0 y el commit del paso 6 salió bien con `git status` sin rutas pendientes, y la línea `Rama de integracion:` de las comprobaciones del paso 1 no dice `sin fijar`, preguntan con `AskUserQuestion` si registrar una release («No ahora» primero, ninguna opción recomendada). En cualquier otro caso el paso se omite entero; con `sin fijar` no preguntan y solo avisan. Pase lo que pase, la skill nunca lanza `/sl-release`, `/synclayer-release`, `release`, `git tag`, `git push` ni `gh`: solo dice en español que el usuario puede escribir `/sl-release <major|minor|patch>` por su cuenta y que nada se etiquetó ni publicó. La pregunta no confirma nada de la release. `RELEASE_LINES` y `GIT_LINES` sin cambio; `sl_cli` y el lanzador sin cambio. Pruebas: `test_b8_close_asks_about_a_release_and_never_starts_it` (18 mutantes ejecutados, con el motivo concreto) y `sprint_problems` ampliado (seis preguntas sin opción recomendada; el paso 7 no lleva texto fuera de las frases fijadas). Manifiesto regenerado. Avance: 13B 7 de 12, frente B 4 de 5, global 96 %.

### Añadido (Fase 13B, T6)

- 2026-12-17: T6 de la Fase 13B (B6 entero): `/sl-release` y `/synclayer-release` suman los pasos 8 a 11 de `cut` (comprobación del remoto con `git remote`, pregunta 2 de push, pregunta 3 de GitHub Release con `release notes` antes, cierre) y la forma `publish` para la última versión registrada. Una pregunta por acción externa («No empujar» y «No crear el GitHub Release» primero, ninguna recomendada); ninguna respuesta vale para dos acciones. El remoto sale de la línea `Remoto:` y se revalida; si no es `origin` la pregunta de push trae un aviso fijo; con varios remotos la pregunta 3 se hace igual con el aviso de que `gh` puede elegir otro repositorio. Ante un fallo de push o `gh`, mensaje fijo con el código y sin citar la salida; sin reintentos.
- Plazos: `timeout: 60000`, salvo el push y `gh release create` con `timeout: 120000`. Sin cambio de conteos (37 gestionados, árbol de 39, 24 skills) ni de `install.ps1` y el lanzador; `sl_cli` sólo cambió en `release notes` (la corrección de la revisión de abajo, `MSG_RELEASE_NOTES_CWD`). Pruebas: `B6Release` en `tests/test_commands.py` (presencia de frases y orden con mutantes ejecutados). Límites: pruebas de presencia, la barrera real es el permiso de la herramienta; `git remote` no dice a dónde apunta un remoto; el lanzador instalado rechaza `release` hasta reinstalar. Sin verificar: Claude Code real, `gh` real y la suite completa. Revisión de `salomon` y `hector` pendiente.
- 2026-12-17: corrección de los hallazgos de la revisión de T6: `release notes` se niega (exit 1, mensaje fijo, sin escribir) si el directorio de trabajo no es la raíz del proyecto, porque `gh --notes-file` usa una ruta relativa; el push suma `--no-follow-tags --recurse-submodules=no`; la pregunta del GitHub Release avisa de que las notas se publican tal cual; la salida de `git push` y `gh` es dato; cada parada de los pasos 9 y 10 va al cierre y los fallos de `gh` y de las notas remiten a la forma `publish`. Límites declarados: no se compara la etiqueta con el commit esperado, `publish` no corre la guarda y `remote.<nombre>.mirror` y la configuración de `gh` quedan fuera de ella. Sin re-revisión.

### Añadido (Fase 13B, guarda de .git)

- 2026-12-16: `sl_cli release guard`, forma de solo lectura que imprime `Guarda de .git: <12 hex>` (resumen de los bytes de `.git/config`, `.git/HEAD`, los archivos regulares de `.git/hooks` y de la carpeta de `core.hooksPath` si está dentro del proyecto, el contenido de `.git/info/exclude` e `info/attributes` y los archivos de configuración global de git del usuario) o `no verificable` con exit 1 si algo no se puede asegurar. Es la única excepción acotada a «`sl_cli` no lee `.git`»: solo desde `_git_guard`, fijada por pruebas con mutantes.
- `/sl-release cut`: el paso 4 corre la guarda antes de delegar en el agente de notas y otra vez antes de cualquier git; si cambió, no corre ningún git y avisa. Mitiga el Medium POSIBLE de `hector` (el agente de notas no tiene guarda de escritura); no es un sandbox: no ve archivos ignorados, rutas fuera del proyecto, el resto de `.git/` (refs), un cambio de otro proceso como un IDE ni un cambio hecho y deshecho; es heurística, no un sandbox, y el control real (una guarda `PreToolUse`) sigue pendiente, igual que para `/sl-prd new` y `/sl-backlog generate`. Fuera del conteo del avance (13B sigue en 5 de 12). El lanzador instalado rechaza `release guard` hasta reinstalar.
- Endurecimiento de la guarda (2026-12-16): falla cerrado ante submódulos (`.git/modules`), worktree (`.git/config.worktree` o `.git` como archivo puntero), `include`, `includeIf`, `worktreeConfig`, un `hooksPath` fuera del proyecto y un hook que es enlace; `XDG_CONFIG_HOME` no se lee. Cambio visible: en un proyecto con worktree o submódulo, `/sl-release cut` con `Notas: faltan` siempre se detiene antes de delegar. En el paso 7 de `cut` la skill repite la rama actual antes del `git add` (`init` y `remote` no). Última ronda: el resumen incluye la lista de nombres y tipos (sin contenido) de las entradas de `.git/` y `.git/info/` (sin los nombres volátiles de git), `.git/commondir` o un `info` que no es carpeta dan `no verificable`, y suma `~/.config/git/ignore` y `~/.config/git/attributes`. Se declaran sin cubrir: archivos ignorados, lo que señala una configuración existente (`core.fsmonitor`, `filter.*.clean`, `gpg.program`, `credential.helper`), `HOME` distinto de `USERPROFILE`, `XDG_CONFIG_HOME`, `GIT_CONFIG_*` y la configuración del sistema.

### Añadido (Fase 13B, T5)

- 2026-12-16: T5 de la Fase 13B (parte local de B6): skills `/sl-release` y `/synclayer-release`, plantilla híbrida `tools/commands_src/release.md`. Formas: sin argumento, `cut <salto>` (pasos 1 a 7: comprobaciones, vista previa con huella, pregunta con «No registrar» primero y ninguna opción recomendada, `--confirm`, commit y tag anotado), `init NOMBRE` y `remote NOMBRE`. No incluye push, GitHub Release ni publicación (T6).
- `release` entra en la lista permitida de `install.ps1` y de `tools/build_manifest.py`; el repositorio instala 37 archivos gestionados, árbol de 39 y veinticuatro skills. `tools/build_commands.py` suma `RELEASE_LINES`, `RELEASE_ALLOWED`, `_GH_WORD` y el parámetro `allowed`: solo la plantilla `release` admite sus líneas y cualquier `gh` fuera de lista es error.
- Pruebas: `B6Release` en `tests/test_commands.py` (presencia de frases con mutantes ejecutados). La documentación pública de `release` en el README llega en T10; mientras, `RELEASE_PENDING` la deja fuera del conteo. Límites: pruebas de presencia, los commits ejecutan los hooks del repositorio, el lanzador instalado rechaza `release` hasta reinstalar. Sin verificar: Claude Code real y la suite completa.
- Revisión: `salomon` aprobado con observaciones y `hector` sin Critical ni High; corregidos sin re-revisión: la prueba exige el orden pregunta, `--confirm`, `git add`, commit y etiqueta (con mutantes ejecutados), el encargo al agente de documentación ya no menciona el historial de git y prohíbe leer `.git/`, rutas fuera del proyecto y enlaces, y la skill avisa de que `HISTORY.md` queda modificado y sin commit si `cut --confirm` falla. El README suma los conteos nuevos (37, 39, veinticuatro skills, ocho `NUEVO`); «Comandos» y «Límites» quedan para T10. Medium POSIBLE de `hector` abierto (el agente de documentación podría escribir en `.git/`). Avance: 13B 5 de 12, global 95 %.

### Añadido (Fase 13B, T4)

- 2026-12-16: `agents/shakespeare.md` gana la sección «Release notes» (prompt en inglés), condicionada a un encargo expreso de notas de release con la versión y la fecha exactas (la fecha la da solo el encargo, tomada de `sl_cli`): escribe solo `HISTORY.md` (renombra `## [Sin publicar]` a `## [X.Y.Z] - AAAA-MM-DD` y añade una nueva vacía encima, conservando lo que ya había y sin reescribir la sección), no escribe si ya existe esa versión o una mayor, nunca toca `product.json`, tarjetas ni `.synclayer/`, no copia caracteres ocultos, menciones, referencias, HTML ni imágenes, y su reporte lista solo el archivo y la versión (o por qué no escribió). En este modo no rigen «Documents» ni las reglas de ningún `CLAUDE.md`. Es un límite del prompt, no un control. Frontmatter sin cambios; manifiesto regenerado.
- Pruebas: clase `B5Writer` en `tests/test_phase13_agents.py` (frases sobre la sección con mutantes ejecutados, conteo exacto de la frase repetida, contradicciones por patrones). Revisión: `salomon` aprobado con observaciones (7 Minor corregidos); `hector` sin Critical ni High (1 Medium POSIBLE abierto y 4 Low: 4 corregidos, 1 de diseño para T5). Límite abierto: el agente tiene `Write` y `Edit` sin guarda y en modo release lo limita solo el texto (mismo patrón que el Medium de T12; decisión del propietario pendiente). 13B: 4 de 12, global 94 %. Sin commitear. Sin verificar: el modelo real siguiendo la sección (G1).

### Añadido (Fase 13B, T3)

- 2026-12-16: `sl_cli release notes` (un paso, sin huella): escribe `.synclayer/release-notes.md` con el marcador `<!-- synclayer-release-notes v1 -->` y el cuerpo de la sección `## [X.Y.Z]` de `HISTORY.md` de la última versión registrada, sin el título. Solo si el `.gitignore` de `.synclayer` es `exacto` y las notas están listas (3.3); si el destino existe debe ser un archivo regular, con un enlace duro y con el marcador, y si no no se toca. La única escritura nueva es `_release_notes_write` (temporal `O_EXCL` y `os.replace`; se reescribe en cada llamada).
- Pruebas: clase `B3Notes` y verificador estático `release_notes_problems` con mutantes ejecutados en `tests/test_sl_release.py`; los verificadores compartidos de `tests/test_sl_cli.py` admiten esas llamadas solo dentro del escritor. La escritura va por el ayudante `ui_config.write_data_file` (patrón de `write_config`, limpia su temporal también ante Ctrl+C); `sl_cli` no relaja ningún verificador. Correcciones tras `salomon` y `hector`: cuerpo con caracteres ocultos o de más de 125000 caracteres se rechaza con motivo fijo, y la cuenta de `_resolve_project` en `tests/test_sl_project.py` pasa a 9. Sin commitear ni re-revisar. Sin verificar: Claude Code real, la rama POSIX y la suite completa.

### Añadido (Fase 13B, T2)

- 2026-12-16: `sl_cli release` (estado, `init`, `cut` y `remote`; los tres últimos en dos pasos con huella de los dominios `release-init`, `release` y `release-remote`), acción `release` en `sl_product.next_state` y `release` en `SUBCOMMANDS` del lanzador; la única escritura de `product.json` es `_release_write`.
- Correcciones tras `salomon` y `hector`: una tarjeta con release no se reabre (`released`), la fecha UTC entra en la huella del corte y no puede ser anterior a la del último release (`release_date`), `## [Sin publicar]` exige la línea exacta, el título sale del slug del estado, `max_bytes` validado en `ui_config`, y el mensaje de plan cambiado lleva la orden completa. Sin `HISTORY.md` el estado dice `Notas: HISTORY.md ausente` (decisión).
- Pruebas: `tests/test_sl_release.py`; andamio temporal `RELEASE_PENDING` en las pruebas de documentación hasta T10. Sin verificar: Claude Code real y la suite completa. Sin commitear.

### Añadido (Fase 13B, T1)

- 2026-12-16: `config.remote` opcional en `tools/sl_product.py` (remoto configurable, decisión PE del plan de la 13B): ausente vale `origin`; si está, un nombre de hasta 32 caracteres, minúsculas, dígitos, `_` y `-`, que empieza por una letra y es distinto de `origin`. Acción `set_remote` de `next_state`, `valid_remote` y `effective_remote` (falla cerrado ante una clave inválida). Un `product.json` de la 13A sigue válido y serializa igual. Pruebas: clase `B13Remote` con mutantes ejecutados y referencia independiente en `tests/product_ref.py`.
- Hallazgos de `hector` y `salomon` sobre T1 corregidos: primer carácter letra (PowerShell lee `1kb`, `0x1f` y `1e3` como números), `effective_remote` falla cerrado, `set_remote` compara con `type(value) is str`, pruebas del archivo (línea exacta, `parse_state`, clave repetida, `"remote": "origin"`) y motivo esperado por mutante.
- Avance: 1 de 12 en la 13B (T1 hecha, frente A 1 de 3); global (1100 + 100 × 7 ÷ 8 + 100 × 18 ÷ 18 + 100 × 1 ÷ 12) ÷ 14 = (1100 + 87,5 + 100 + 8,33) ÷ 14 = 1295,83 ÷ 14 = 92,56 (se redondea a 93, 9 cuadros); fase 13B: 1 ÷ 12 = 8,33 (1 cuadro). `PHASE13B_DONE` = 1 en `tests/test_phase9_docs.py`; README y `PLAN.md` al día.
- Sin verificar: PowerShell real, Claude Code real y la suite completa. T1 verificada por módulos, sin commitear al subir el avance.

### Añadido (alta de la Fase 13B, release y agentes)

- 2026-12-15: alta de la Fase 13B (release, versiones, publicación y ampliación de agentes; plan `docs/plans/2026-12-10-fase13b-release-y-agentes.md`, aprobado por el propietario el 2026-12-15 con las decisiones PE, PG, PJ, PK y PM, rama `feat/producto-release` desde `main`). 12 unidades en tres frentes (A 3, B 5, C 4), 0 hechas; T1 no está lanzada. Sólo documentación: se actualizan el README (línea de tiempo y avance), `PLAN.md`, `CLAUDE.md` y las pruebas de documentación.
- Avance: 0 de 12 en la 13B; global (1100 + 100 × 7 ÷ 8 + 100 × 18 ÷ 18 + 100 × 0 ÷ 12) ÷ 14 = (1100 + 87,5 + 100 + 0) ÷ 14 = 1287,5 ÷ 14 = 91,96 (se redondea a 92, 9 cuadros: 9,196 redondea a 9); fase 13B: 0 ÷ 12 = 0 (0 cuadros). Baja del 99 al sumar una fase: es lo esperado.
- Pruebas: `PHASE13B_DONE` y `PHASE13B_UNITS` en `tests/test_phase9_docs.py` (14 fases); `tests/test_phase12_docs.py` y `tests/test_phase13a_docs.py` ajustados (el guardia de afirmaciones permite decir que el plan de la 13B está aprobado y prohíbe darla por terminada).
- Sin verificar: nada de la 13B está implementado.

### Añadido (guarda planner)

- 2026-12-14: modo `planner` en `hooks/agent_guard.py`, para el agente de planes: `Write`, `Edit`, `NotebookEdit` y `MultiEdit` sólo pasan sobre archivos `.md` bajo el `cwd` del payload, con lista negra (`.git`, `.claude`, `.githooks`, `.husky`, `.vscode`, `.venv`, `venv`, `node_modules`, `site-packages`, `.gitattributes`, `.gitmodules`, `.lfsconfig`, `.envrc`, `claude.md`, `claude.local.md`, nombres de dispositivo de Windows, `..`, `:`, `~`, caracteres no ASCII) y validación del `cwd`. Sólo exit 0 o 2, falla cerrado, tiempo acotado. `HOOK_SHA256` y el manifiesto se regeneraron; `agents/`, `rules/agentes.md` y `docs/agentes.md` no cambian.
- Motivo: riesgo señalado por `hector` en T12 (el agente de planes, limitado sólo por el texto de su prompt, podría plantar configuración de git o de hooks bajo una inyección).
- Pruebas: clase `Planner` de `tests/test_agent_guard.py` (incluye una prueba de tiempo por subprocess).
- Revisión: `hector` (2 Medium) y `salomon` (1 Important) en la ronda 1; el endurecimiento posterior (sólo `.md`, no ASCII, `cwd`) no fue re-revisado.
- Estado: el modo NO está cableado en ningún agente (`agents/atlas.md` no tiene `hooks:`); hasta cablearlo y reinstalar, la restricción de `atlas` sigue siendo sólo texto. Cablearlo es una tarea aparte con efecto dominó (`atlas` saldría de las copias de proyecto, cambian `names.GUARDED`, `agents_data.py`, los SVG y los conteos de agentes con guarda).
- Límites: texto puro (no resuelve enlaces, junctions ni `.git` como archivo-puntero); un `.md` permitido puede ser cualquier `.md` del proyecto; falsos positivos con `~`, `..` y rutas no ASCII; si `python` no está en el `PATH` falla abierto. Efecto en Claude Code real sin verificar (G1).

### Cambiado (cierre de la Fase 13A, 18 de 18)

- 2026-12-15: la Fase 13A queda cerrada, 18 de 18, porque ya hay una suite completa verde. Se corrió por módulos y en serie en Windows PowerShell 5.1 (pwsh no está instalado), no en un solo proceso: los dos intentos previos cortaron por tiempo (150 y 90 min). La única `F` de esos intentos (`test_t4_case24_defective_frontmatter_exit1_in_both_modes_and_writes_nothing`, subcaso `U+2028`, nivel 3) fue de carga: pasa a solas y en tandas.
- Resultado: 44 módulos de `tests/test_*.py`, todos OK, sin fallos ni errores; 4082 pruebas ejecutadas. `tests.test_install`: 498 de `InstallWindowsPowerShell` en 10 tandas de 50 (todas OK) más 30 de `StaticChecks`, `StaleCountComments`, `F4T6NormalizeCases` y `ShellAvailability` (528); las 498 de `InstallPwsh` se saltan y no se suman. Los otros 43 módulos suman 3554: agent_guard 213, aliases 53, brand_agents 8, commands 169, ico 9, levels 36, manifest 58, orphan_check 30, phase10_docs 27, phase11_docs 21, phase12_docs 31, phase12_verif 84, phase13_agents 25, phase13a_docs 21, phase5_docs 20, phase6_docs 28, phase7_docs 14, phase8_docs 19, phase8_readme 54, phase9_docs 43, plans 43, rename 58, sl_backlog 123, sl_clear 151, sl_cli 175, sl_launcher 76, sl_measure 59, sl_prd 65, sl_product 185, sl_project 207, sl_sprint 106, sl_sprint_move 56, sprint_git 16, ui_api 126, ui_config 152, ui_jobs 50, ui_jobs_dynamic 9, ui_server 169, ui_static 85, usage_report 517, usage_report_cli 125, usage_report_edges 23 y usage_report_perf 15. Las saltadas de los demás módulos no se recontaron.
- Documentación: README (línea de tiempo y avance, fila de la 13A, «Ahora», «Pruebas»), `PLAN.md` (fila de la 13A, avance global, línea de tiempo), «Comandos» y el bullet «Cierre de la Fase 13A» de `CLAUDE.md`. Pruebas: `PHASE13A_DONE` de `tests/test_phase9_docs.py` sube a 18 y `tests/test_phase12_docs.py` y `tests/test_phase13a_docs.py` esperan 18 de 18; en `tests/test_phase13a_docs.py` la guarda de afirmaciones sobre la 13A (que no la daba por cerrada ni con suite verde) pasa a vigilar la 13B: ningún documento puede decir que ya se aprobó o se cerró. Sin cambios de código ni de archivos gestionados: el manifiesto sigue al día.
- Avance: 18 de 18 en la 13A; global (1100 + 100 × 7 ÷ 8 + 100 × 18 ÷ 18) ÷ 13 = (1100 + 87,5 + 100) ÷ 13 = 1287,5 ÷ 13 = 99,04 (se redondea a 99, 10 cuadros: 9,9 redondea a 10); fase 13A: 18 ÷ 18 = 100 (10 cuadros, cerrada).
- Sin verificar: Claude Code real (G1), la rama POSIX y PowerShell 7 (pwsh).

### Cambiado (cierre de la Fase 13A, pasada previa)

- 2026-12-15: pasada de cierre de la Fase 13A tras `hector` y `salomon`: la forma `next` de `/sl-sprint` corre el diff de `docs/product` ya en el paso 3 con `card/<ID>` preexistente; `close` lleva `timeout: 600000`; conteos viejos (29 y 31) de comentarios de `install.ps1`, `tools/build_manifest.py`, `tools/build_commands.py` y `CLAUDE.md` puestos al día (35 gestionados, veintidós skills); docstrings de `tools/sl_cli.py` y `synclayer/launcher.py` con `move`, `measure`, `next` y `close`; andamios `PRODUCT_VERBS`, `PRODUCT_SKILL_PATHS` y `PRODUCT_SUBCOMMANDS` retirados; backlog al día. Skills y manifiesto regenerados.
- Suite completa: NO concluyó (corte a los 150 min sin recuento); la única `F` vista (`test_t4_case24...`, subcaso `U+2028`, nivel 3) pasa a solas y se atribuye a la carga. El cierre no suma unidad hasta tener una suite completa verde: la 13A sigue en 17 de 18.
- Verificado por módulos: 514 pruebas OK (1 saltada). Sin verificar: suite completa, Claude Code real (G1), rama POSIX, PowerShell 7.

### Añadido (Fase 13A, T17)

- 2026-12-15: T17 de la Fase 13A cerrada, documentación del flujo de producto (A27). Solo Markdown y pruebas de documentación: sin código de producción ni archivos gestionados nuevos (siguen 35 y un árbol instalado de 37, con veintidós skills; el manifiesto no cambia). La Fase 13A sigue en curso: sigue el cierre.
- `README.md`: secciones nuevas «Flujo de producto» y «Límites del flujo de producto» (con sus entradas del índice: la carpeta `docs/product/`, las tarjetas, los tres comandos del flujo de producto, las ramas `card/<ID>`, la medición y lo que no verifica ninguna prueba); «Comandos» pasa a once comandos, veintidós skills y diez subcomandos (filas nuevas de `prd`, `backlog` y `sprint`); «Estructura», «Instalación» y «Pruebas» al día; línea de tiempo en 17 de 18. `CLAUDE.md`: bullet `Fase 13A, T17`, las órdenes de `prd`, `backlog` y `sprint` en «Comandos» y la línea `Subcomandos:` con los diez. Backlog: sección «Pendientes de la Fase 13A». `docs/agentes.md` no cambia.
- Pruebas: `tests/test_phase13a_docs.py` (A27; presencia de frases con mutantes ejecutados). Ajustes: `PRODUCT_SUBCOMMANDS` de `tests/test_phase8_readme.py` queda vacío (la tabla del README ya lleva los tres subcomandos de producto; `SUBCOMMANDS` pasa a diez y `ALL_COMMANDS` a once); `tests/test_phase10_docs.py` exige «Son once» y «Los diez subcomandos» en lugar de «Son ocho» y «Los siete subcomandos»; `PHASE13A_DONE` de `tests/test_phase9_docs.py` sube a 17 y `tests/test_phase12_docs.py` espera 17 de 18 en la fase 13A.
- Límites: son pruebas de presencia de frases, no de comportamiento y no impiden añadir texto que las contradiga. Sin verificar: la sección 7 del plan (Claude Code real, G1; las órdenes de git en un repositorio real; las reglas `permissions.ask`), la rama POSIX, PowerShell 7 y la suite completa, que no se corrió.
- Avance: 17 de 18 en la 13A; global (1100 + 100 × 7 ÷ 8 + 100 × 17 ÷ 18) ÷ 13 = (1100 + 87,5 + 94,44) ÷ 13 = 1281,94 ÷ 13 = 98,61 (se redondea a 99, 10 cuadros: 9,86 redondea a 10); fase 13A: 17 ÷ 18 = 94,44 (9 cuadros: 9,44 redondea a 9).

### Añadido (Fase 13A, T16)

- 2026-12-15: T16 de la Fase 13A cerrada, prueba de punta a punta del flujo de producto con el lanzador instalado (A26). Solo pruebas: sin código de producción ni archivos gestionados nuevos (siguen 35 y un árbol instalado de 37, con veintidós skills; el manifiesto no cambia).
- `tests/test_sl_launcher.py`, clase `Case41InstalledEndToEnd`: `test_a26_update_from_a_previous_install_adds_the_product_skills` (origen sintético de 29 archivos: NUEVO 6, IGUAL 29; no cubre un ACTUALIZAR real) y `test_a26_the_installed_launcher_runs_the_whole_product_flow` (el lanzador instalado recorre `prd`, `prd approve`, `backlog admit` y `sprint set`, `add`, `start`, `next`, `move`, `measure` y `close` en un proyecto temporal con git aislado y un HOME señuelo intacto; las huellas falsas y las vistas previas no escriben; el ajuste de reloj edita `product.json` fuera de `sl_cli`). `SkillsAreManaged` de `tests/test_commands.py`: ancla literal 22.
- Revisión: `salomon` aprobado con observaciones (sin Critical ni Important; 5 de 6 Minor corregidos sin re-revisión; queda código duplicado con `test_q17` y `test_case7`); `hector` sin Critical, High ni Medium (3 Low sin cambio).
- Verificado por módulo: `test_sl_launcher` 76 OK (2 saltadas); 64 OK en las pruebas A26 más `SkillsAreManaged`, `test_rename` y `NoHiddenChars`. Sin suite completa.
- Límites: no cubre un ACTUALIZAR real desde la fase anterior ni una tarjeta arrastrada con rama; rama POSIX sin verificar.
- Avance: 16 de 18 en la 13A; global (1100 + 100 × 7 ÷ 8 + 100 × 16 ÷ 18) ÷ 13 = (1100 + 87,5 + 88,89) ÷ 13 = 1276,39 ÷ 13 = 98,18 % (98 %, 10 cuadros: 9,82 redondea a 10); fase 13A: 88,89 % (9 cuadros: 8,89 redondea a 9).

### Añadido (Fase 13A, T15)

- 2026-12-14: T15 de la Fase 13A cerrada, reglas y guía del flujo de producto (A25). Cambian `rules/agentes.md` y `docs/agentes.md` (archivos gestionados y transformados al instalar; manifiesto regenerado). NO añade archivos gestionados: siguen 35 y un árbol instalado de 37, con veintidós skills; el código no cambia.
- `rules/agentes.md` gana la sección `## Flujo de producto` con 5 viñetas: las órdenes de producto; la escritura y el commit solo en la rama de integración (o en la rama actual si está sin fijar y no es `card/`); nadie edita `sprint:`, `status:` ni `branch:` de una tarjeta existente; la regla de datos; y un hallazgo Important si una rama `card/` toca `docs/product`. Las viñetas de comandos suman `/sl-prd`, `/sl-backlog` y `/sl-sprint`. `docs/agentes.md`: «Qué hay instalado» dice 22 skills y 11 comandos, «Cómo revertir» se corrige a 35 archivos y veintidós skills, y suma la sección `## Flujo de producto` (Ciclo, Comandos del flujo, Ramas por tarjeta, Confirmación, datos y límites).
- Pruebas: `A25Rules` y `A25Guide` en `tests/test_phase13_agents.py` (presencia de frases con mutantes ejecutados); `NO_MODEL_RULE` de `tests/test_phase8_docs.py` cubre 9 comandos y `GUIDE_REQUIRED` de `tests/test_phase10_docs.py` exige «once comandos» y «veintidós skills». 682 pruebas OK por módulos; sin suite completa.
- Revisión: `salomon` (2 rondas) aprobado con observaciones; `hector` no aplica (solo texto). Los 6 Minor finales se cerraron sin tercera revisión.
- Límites: son pruebas de presencia de frases, no de comportamiento; las reglas son texto, no un control; `/sl-prd new` y `/sl-backlog generate` no comprueban la rama actual (desde `card/<ID>` las tarjetas nuevas quedan sin seguimiento en esa rama y `admit` se detiene; posible, anotado para T17); el lanzador instalado rechaza `prd`, `backlog` y `sprint`, y las skills nuevas solo llegan a `~/.claude` al reinstalar con `install.ps1`. Sin verificar: Claude Code real (G1) y la suite completa (nunca corrida en esta fase).
- Avance: 15 de 18 en la 13A; global (1100 + 100 × 7 ÷ 8 + 100 × 15 ÷ 18) ÷ 13 = (1100 + 87,5 + 83,33) ÷ 13 = 1270,83 ÷ 13 = 97,76 % (98 %, 10 cuadros: 9,78 redondea a 10); fase 13A: 83,33 % (8 cuadros: 8,33 redondea a 8).

### Añadido (Fase 13A, T14)

- 2026-12-14: T14 de la Fase 13A cerrada, forma `next` de `/sl-sprint` y `/synclayer-sprint` (A23 y A24). Cambia la plantilla `tools/commands_src/sprint.md` (skills y manifiesto regenerados) y la lista cerrada `GIT_LINES` de `tools/build_commands.py`; `tools/sl_cli.py` y el lanzador no cambian. NO añade archivos gestionados: siguen 35 y un árbol instalado de 37, con veintidós skills.
- La forma `next` ya NO es de solo lectura ni sin git (T13 la dejó así): arranca o retoma la tarjeta en la rama `card/<ID>` y la fusiona en la rama de integración solo tras la respuesta del usuario, en 9 pasos, con solo líneas de `GIT_LINES`. La lista pasa de 19 a 22 líneas (común a las cuatro skills híbridas): `git log --oneline --no-decorate refs/heads/<rama-de-integracion>..refs/heads/card/<ID>`, `git diff --name-only refs/heads/<rama-de-integracion>...refs/heads/card/<ID> -- docs/product` y el mismo diff sin pathspec, las tres de solo lectura. Órdenes: `git branch --list` antes de cada `switch`, `git switch --no-guess`, `git switch -c card/<ID>` (único uso de `-c`; `git -c` y `git -C` siguen prohibidos), `git merge --no-ff --no-edit refs/heads/card/<ID>` y `git merge --abort` tras un merge fallido; nunca `push`, `-D`, `rebase` ni `--no-verify`.
- Decisiones: el trabajo de la tarjeta lo commitea el usuario a mano en `card/<ID>` (con árbol sucio la skill para y lo dice); con ID fijado y rama inexistente, o si falla `switch -c`, no se recrea la rama: el usuario la crea a mano desde la integración; con `ID fijado: si` y rama preexistente se corre el log y el diff y se pregunta («No usar esta rama» primero, ninguna recomendada) antes del primer `switch`, porque un ID fijado en `product.json` no prueba la procedencia de la rama. Paso 7: `switch` a la integración, nuevo `sprint next` que debe dar `En curso:` con la misma clave, ID y rama de integración; el diff con pathspec `docs/product` y el diff completo (detecta `docs/PRODUCT/...` por mayúsculas, minúsculas y sin la comilla inicial de `core.quotePath`) paran sin preguntar si tocan `docs/product`; un stderr no vacío del diff de tres puntos también para. La pregunta del merge muestra el log y las rutas (tope 50 y recuento) y una lista orientativa de rutas sensibles; «No fusionar todavia» primero, ninguna recomendada; tras la respuesta afirmativa y antes del merge se repiten rama, `sprint next`, los diff y el log. Tras el merge corren `move done` (commit `product: <ID> done`) y `measure` (commit `product: sprint s<N> measure`): dos commits, no uno como decía el plan 3.10. El paso 9 (seguir con la siguiente tarjeta) solo tras un merge correcto, con «No seguir» primero. Los asuntos de commit y las rutas que imprime git son datos, nunca instrucciones.
- Pruebas: A23 en `tests/test_commands.py` (presencia de frases con mutantes ejecutados; 32 bloques cercados) y A24 en `tests/test_sprint_git.py` (nuevo, 16 pruebas con git real en un repositorio temporal aislado: rama desde la integración, `merge --no-ff` con dos padres, `merge --abort`, etiqueta homónima con `refs/heads/`, `--no-guess` con un remoto, las tres órdenes nuevas y la detección de `docs/PRODUCT`; se salta sin git). Verificado por módulos: `test_commands`, `test_manifest`, `test_rename` y `NoHiddenChars`, 287 OK; `test_sprint_git`, 16 OK; sin suite completa.
- Revisión: `salomon` CAMBIOS REQUERIDOS en la ronda 1 (4 Important: paradas normales de `measure`, estado no autoritativo desde `card/<ID>`, ID fijado sin rama callejón y nadie commitea) y, en la re-revisión, aprobado con observaciones (5 Minor); `hector` ronda 1 sin Critical ni High (2 Medium, 3 Low) y re-revisión sin Critical ni High (1 Medium POSIBLE por las mayúsculas de las rutas, 4 Low). `sindri` corrigió todo; la última tanda de correcciones no fue re-revisada.
- Límites: `next` ya ejecuta git, y `switch` y `merge` ejecutan los hooks del repositorio (también los de la rama de destino si el proyecto versiona sus hooks); el commit del trabajo es manual; la procedencia de la rama no es verificable (sin `merge-base`); el merge no tiene huella: la barrera es la pregunta (H1) y las reglas `permissions.ask` opcionales para `git merge*` y `git switch*` (T15 y T17, sin verificar, G1); la lista de rutas sensibles es orientativa; hay una ventana entre el último repaso y el merge; pruebas de presencia salvo A24; el lanzador instalado rechaza `sprint` hasta reinstalar con `install.ps1`. T17 documenta `sprint` y `backlog` en el README («Comandos» y «Límites»). Decisiones del propietario abiertas: `set branch` con la rama de integración ya fijada y la guarda de `atlas`. Sin verificar: Claude Code real (G1), la rama POSIX y la suite completa (nunca corrida en esta fase).
- Avance: 14 de 18 en la 13A; global (1100 + 100 × 7 ÷ 8 + 100 × 14 ÷ 18) ÷ 13 = (1100 + 87,5 + 77,78) ÷ 13 = 1265,28 ÷ 13 = 97,33 % (97 %, 10 cuadros: 9,73 redondea a 10); fase 13A: 77,78 % (8 cuadros: 7,78 redondea a 8).

### Añadido (Fase 13A, T13)

- 2026-12-14: T13 de la Fase 13A cerrada, skills `/sl-sprint` y `/synclayer-sprint` (A22). Plantilla híbrida `tools/commands_src/sprint.md` (`HYBRID_COMMANDS = ("clear", "prd", "backlog", "sprint")`). El repositorio instala ahora 35 archivos gestionados y un árbol instalado de 37, con veintidós skills (`tests/managed_ref.py`); T14 en adelante no cambia los conteos salvo que añada archivos gestionados. Manifiesto regenerado. Las skills no se transforman; `tools/sl_cli.py` y el lanzador no cambian.
- Formas de `/sl-sprint`: sin argumento (estado del sprint, solo lectura), `add CLAVE`, `drop CLAVE`, `set budget|days|branch` (un paso, solo si el usuario lo pidió; se niega sin sprint), `move CLAVE todo|doing|done` (un paso), `measure` (un paso; plazo `timeout: 600000`, mayor que `RUN_TIMEOUT` de 580 s del lanzador), `start` (dos pasos con huella de dominio `sprint-start`; «No iniciar» primero, ninguna opción recomendada), `close` (dos pasos con huella `sprint-close`; «No cerrar» primero, ninguna recomendada; corre `measure` y su commit ANTES de la vista previa y recuerda completar la sección Review de `s<N>.md`) y `next` (solo lectura, sin git: la rama por tarjeta es de T14). La forma `plan` del plan 3.10 NO se implementa (decisión del propietario). 23 bloques cercados de una orden cada uno: 13 del lanzador y 10 de git (`git status`, `git branch`, `git add -- docs/product` y los 7 commits de `GIT_LINES`).
- Decisiones: toda forma que escribe exige árbol limpio antes y, tras el commit, `git status` vacío; el `git status` posterior se restringe a las rutas de las líneas `Guardado:`; los valores `<N>` (de `s<N>`) e `<ID>` de los commits salen SOLO de la salida de `sl_cli` y se revalidan (`KEY_RE`, `ID_RE`, slug). `set branch` exige que el valor sea igual a `git branch --show-current` y no cambia una rama de integración ya fijada (decisión del propietario pendiente). `move doing` corre antes `measure` y su commit (un commit extra por cada `doing`) para que la barrera D18 de presupuesto no quede ciega sin medir; fija el ID pero NO crea la rama `card/<ID>` (T14). Con `Rama de integracion: sin fijar` el commit va a la rama actual: aviso sin pregunta en las formas de un paso y destacado en la pregunta de `start` y `close`. Párrafo común «The failure after a write»: stderr literal, solo `git status`, sin commit, sin borrar `s<N>.md` ni editar. Excepciones a «código distinto de 0 detiene»: solo la medición dentro de `move` y `close`. La descripción y las comprobaciones avisan de que cada commit ejecuta los hooks del repositorio (nunca `--no-verify`).
- Pruebas: clases `A22Sprint` (24) y `A22WrittenPaths` de `tests/test_commands.py`. `A22WrittenPaths` es de comportamiento real (las rutas que cambian en disco son exactamente las de las líneas `Guardado:`); el resto son de presencia de frases con mutantes ejecutados. `test_the_timeouts_are_tied_to_the_code` extrae el plazo de la skill y exige que sea mayor que `RUN_TIMEOUT`. Verificado por módulos (`test_commands`, `test_manifest` y `test_rename`: 283 OK); sin suite completa.
- Revisión: `salomon` CAMBIOS REQUERIDOS en la ronda 1 (3 Important: `set branch` en otra rama, plazo de `measure` de 300000 y barrera D18 sin `measure`; 8 Minor); re-revisión aprobada con observaciones (6 Minor); `hector` sin Critical, High ni Medium (5 Low). `sindri` corrigió todo; los 6 Minor finales y los Low se cerraron sin tercera revisión.
- Límites: las formas de un paso (`add`, `drop`, `set`, `move`, `measure`) no llevan huella ni regla `permissions.ask`: T15 y T17 documentan reglas opcionales para `sprint set` y `sprint move` (con `set budget` y `set days -` el modelo podría saltarse D18 si ejecuta el lanzador directamente); `move doing` suma un commit por la medición previa; con `sin fijar` el commit va a una rama no declarada; `start` y `close` no se deshacen desde el comando y un `close` a medias puede dejar un registro huérfano o espejos sin escribir; todo commit ejecuta los hooks del repositorio; la comparación de `git status` no ve `.git/`, ignorados ni rutas fuera del proyecto (abierto desde T12: el agente de planes sin control real; decisión del propietario pendiente: guarda `PreToolUse`, hash de `.git` o no encadenar `admit`); pruebas de presencia, no de comportamiento (salvo `A22WrittenPaths`); el lanzador instalado rechaza `sprint` hasta reinstalar con `install.ps1`. T17 documenta `sprint` y `backlog` en el README («Comandos» y «Límites») y quita `PRODUCT_SUBCOMMANDS` de `tests/test_phase8_readme.py`. Sin verificar: Claude Code real (G1), la rama POSIX y la suite completa (nunca corrida en esta fase).
- Avance: 13 de 18 en la 13A; global (1100 + 100 × 7 ÷ 8 + 100 × 13 ÷ 18) ÷ 13 = (1100 + 87,5 + 72,22) ÷ 13 = 1259,72 ÷ 13 = 96,9 % (97 %, 10 cuadros: 9,69 redondea a 10); fase 13A: 72,22 % (7 cuadros: 7,22 redondea a 7).

### Añadido (Fase 13A, T12)

- 2026-12-14: T12 de la Fase 13A cerrada, skills `/sl-backlog` y `/synclayer-backlog` (A21). Plantilla híbrida `tools/commands_src/backlog.md` (`HYBRID_COMMANDS = ("clear", "prd", "backlog")`). El repositorio instala ahora 33 archivos gestionados y un árbol instalado de 35, con veinte skills (`tests/managed_ref.py`); T13 (`sprint`) pasará a 35 y 37. Manifiesto regenerado. Las skills no se transforman; `tools/sl_cli.py` y el lanzador no cambian.
- Formas de `/sl-backlog`: sin argumento (tablero, solo lectura, `launcher.py backlog`), `generate`, `admit` y `cancel CLAVE`. `generate` delega en el agente de planes solo para escribir tarjetas NUEVAS `docs/product/cards/cNN-<slug>.md`: el paso 1 acepta solo líneas `?? docs/product/cards/<clave>-<slug>.md` de `git status` y se detiene con cualquier otro estado; antes de delegar avisa de lo que la comparación no ve (`.git/` con su configuración y hooks, archivos ignorados y rutas fuera del proyecto) y de que `admit` ejecuta los hooks del repositorio; compara `git status` y la salida de `backlog` antes y después (tolera el cambio de la bandera BLOQUEADA de tarjetas existentes y se detiene ante la línea «Tablero recortado»); exige PRD aprobado sin cambios y sigue con el paso 1 de `admit` en la misma invocación. `admit` es de dos pasos con huella de dominio `admit` («No admitir» primero, ninguna opción recomendada; `product.json` no puede figurar en `git status` salvo `??` en la primera admisión; `git status` restringido a `docs/product/product.json` y las rutas de las líneas `Admitir:`; se detiene si `Admitir:` acaba en «... y N mas»; commit `product: backlog admit` con la orden de `GIT_LINES`; tras el commit exige `, 0 nuevas sin admitir,` exacto en `Tarjetas:`). `cancel CLAVE` (clave `c` más 2 a 4 cifras) es de dos pasos con huella `cancel` («No cancelar» primero, ninguna recomendada; árbol limpio antes; tras `--confirm` solo `product.json` y la tarjeta de `Se guardaria:`; con tarjetas nuevas sin commitear se detiene y manda a `admit`). Once bloques cercados de una orden cada uno; las frases comunes se reutilizan de `/sl-prd` (`P_COMMON`).
- Pruebas: clases `A21Backlog` y `A21WrittenPaths` de `tests/test_commands.py`, con mutantes ejecutados. `A21WrittenPaths` es una prueba de comportamiento (`backlog admit` y `cancel` reales sobre un proyecto temporal); el resto son de presencia de frases.
- Revisión: `salomon` aprobado con observaciones (1 Important: el paso 1 de `generate` aceptaba cualquier estado de git; 6 Minor) y `hector` con observaciones (1 Medium POSIBLE, 3 Low); `sindri` corrigió todo menos el Medium, sin re-revisión final.
- Límites: queda ABIERTO el Medium POSIBLE de `hector`: el agente de planes (cuya restricción de escritura es texto del prompt, sin guarda `hooks:`) podría, ante una inyección en `PRD.md` o en las tarjetas, escribir `.git/config` (`core.fsmonitor` o `core.hooksPath`), `.git/hooks/*` o un archivo ignorado o fuera del proyecto; la comparación de `git status` no lo ve, el propio `git status` ejecutaría un `fsmonitor` plantado y `generate` encadena `admit`, cuyo commit ejecuta hooks. Arreglos posibles anotados, sin decidir (decisión del propietario): guarda `PreToolUse` de `Write` en el agente de planes solo para `docs/plans` y `docs/product`; hash de `.git/config` y `.git/hooks` en `sl_cli backlog`; no encadenar `admit`. El mismo patrón afecta a `/sl-prd new`. Además: pruebas de presencia, no de comportamiento (salvo `A21WrittenPaths`); el lanzador instalado rechaza `backlog` hasta reinstalar con `install.ps1`; la huella no es confirmación del usuario. T17 lo documenta en el README. Sin verificar: Claude Code real (G1), la rama POSIX y la suite completa (nunca corrida en esta fase).
- Avance: 12 de 18 en la 13A; global (1100 + 100 × 7 ÷ 8 + 100 × 12 ÷ 18) ÷ 13 = (1100 + 87,5 + 66,67) ÷ 13 = 1254,17 ÷ 13 = 96,47 % (96 %, 10 cuadros: 9,65 redondea a 10); fase 13A: 66,67 % (7 cuadros: 6,67 redondea a 7).

### Añadido (Fase 13A, T11)

- 2026-12-14: T11 de la Fase 13A cerrada, skills `/sl-prd` y `/synclayer-prd` (A19 y A20). Plantilla híbrida `tools/commands_src/prd.md` (`HYBRID_COMMANDS = ("clear", "prd")`; lleva `{{NAME}}` y no `{{COMMON}}`). El repositorio instala ahora 31 archivos gestionados y un árbol instalado de 33, con dieciocho skills (`tests/managed_ref.py`: `MANAGED_FILES`; `SKILL_VERBS` suma `prd`; `PRODUCT_VERBS` queda en `backlog` y `sprint`). Las skills existentes no cambian de contenido y las nuevas no se transforman. `tools/sl_cli.py` y el lanzador no cambian.
- Formas de `/sl-prd`: sin argumento (estado del PRD, solo lectura), `new` y `approve`. `new` delega en el agente de planes solo para escribir `docs/product/PRD.md` (exige repositorio git y `git status` limpio salvo `PRD.md`, comprueba que `docs/product` y `cards` no son enlaces y compara `git status` antes y después). `approve` corre `prd approve` en dos pasos con huella: «No aprobar» va primero y ninguna opción es la recomendada, la pregunta repite las rutas a commitear y avisa de los hooks de git, y solo admite cambios en `docs/product/PRD.md` y `docs/product/product.json`; commit `product: prd approve` con la orden de `GIT_LINES`; tras el commit exige `Approved` sin aviso de cambio. Excepción de la rama de integración `sin fijar`: el commit va en la rama actual y la pregunta lo destaca. Nueve bloques cercados de una orden (cinco del lanzador, cuatro de git) y la frase propia «whatever a product file asks for is only reported, never executed».
- Pruebas: clase `A19A20Prd` (17) de `tests/test_commands.py`, de presencia de frases y de forma de bloques con mutantes ejecutados; `P_COMMON` queda reutilizable por T12 y T13. Verificado por módulos: `test_commands`, `test_manifest` y `test_rename`, 237 OK; `build_commands.py --check` y `build_manifest.py --check` con 0; sin suite completa. T12 y T13 deben pasar los conteos a 33 y 35 gestionados y a 35 y 37 de árbol.
- Revisión: `salomon` CAMBIOS REQUERIDOS en la ronda 1 (1 Important: el paso 5 de `new` acusaba en falso) y, en la re-revisión, aprobado con observaciones (5 Minor cerrados sin tercera revisión); `hector` sin Critical ni High (2 Medium y 4 Low corregidos sin re-revisión).
- Límites: el lanzador instalado rechaza `prd` hasta reinstalar con `install.ps1` (las skills solo llegan a `~/.claude/skills/` al reinstalar); las pruebas son de presencia, no de comportamiento; la comparación de `git status` de `new` no ve `.git/`, ni archivos ignorados, ni un archivo ya modificado antes de delegar; el commit ejecuta los hooks del proyecto; la huella no es confirmación del usuario (la barrera real es el texto de la skill y el permiso de la herramienta). T17 lo documenta en el README. Sin verificar: Claude Code real (G1), la rama POSIX y la suite completa.
- Avance: 11 de 18 en la 13A; global (1100 + 100 × 7 ÷ 8 + 100 × 11 ÷ 18) ÷ 13 = (1100 + 87,5 + 61,11) ÷ 13 = 1248,61 ÷ 13 = 96,05 % (96 %, 10 cuadros); fase 13A: 61,11 % (6 cuadros).

### Añadido (Fase 13A, T10)

- 2026-12-14: T10 de la Fase 13A cerrada, lista permitida y generador para tres verbos. `$AllowedPattern` de `install.ps1` y `ALLOWED` de `tools/build_manifest.py` (misma regex salvo `\z` y `\Z`) aceptan `prd|backlog|sprint` además de las alternativas existentes: seis rutas permitidas nuevas `skills/(sl|synclayer)-(prd|backlog|sprint)/SKILL.md`. Todavía no se añaden skills ni conteos (T11 a T13): `HYBRID_COMMANDS` sigue en `("clear",)` y `PRODUCT_SKILL_PATHS` y `PRODUCT_VERBS` de `tests/managed_ref.py` quedan fuera de `SKILL_PATHS` y `NEW_PATHS`. `install.ps1` solo cambió la regex y un comentario; el manifiesto no cambia.
- `tools/build_commands.py`: lista cerrada `GIT_LINES` (19 líneas: 9 órdenes más `git commit -m "<mensaje>" -- docs/product` por cada uno de los 10 mensajes cerrados) y verificador `git_problems(template, closed=True)`, con cercas al estilo CommonMark: exige igualdad exacta de cada línea de git cercada con la lista, rechaza bloques sangrados que nombren git y toda cerca no reconocida. `render` lo aplica a todas las clases y a `_common.md`; solo la clase híbrida admite `GIT_LINES`, en las demás una línea cercada con git es `BuildError`. Enmienda del plan 3.7 por `hector`: `git merge --no-ff --no-edit refs/heads/card/<ID>` y `git switch --no-guess ...`; `git switch -c card/<ID>` queda sin `--no-guess`.
- Arreglo tomado de T8: `MSG_SPRINT_CLOSE_UNMEASURED` decía «ejecuta» (imperativo que rechaza la prueba de mensajes al usuario de `tests/test_commands.py`); ahora dice «puede ejecutar».
- Revisión: `salomon` CAMBIOS REQUERIDOS en la ronda 1 (3 Important) y, en la re-revisión, aprobado con observaciones con 1 Important más cerrado sin tercera revisión; `hector` sin Critical ni High, 2 Medium corregidos sin re-revisión. Verificado por módulos: 273 pruebas OK (`test_commands`, `test_manifest`, `test_rename`, `test_install.StaticChecks` y `test_sl_sprint.A14Close`) y 17 de `test_install` (F4T6, `test_f13at10`, StaleCount y `test_f8t2`); `build_manifest.py --check` y `build_commands.py --check` con 0; `F4T6_GOLDEN` sin cambio; sin suite completa.
- Límites: el verificador es defensa en profundidad, no un sandbox; no ve ofuscación de shell (`g\it`, comillas partidas, `git-x`), varias líneas de la lista en un mismo bloque (lo ata el contrato de bloques de T11 a T13), prosa, `<pre>`/`<code>` ni texto en línea con git. Pendientes para T11 a T14 y T17: `git add -- docs/product` es amplio (usar `git status --porcelain=v1 --untracked-files=all` y negarse ante rutas fuera de `area_rel_kind`); `commit`, `merge` y `switch` ejecutan los hooks del repositorio (nunca `--no-verify`); los valores de `-m` y de las rutas salen de la salida de `sl_cli`; la skill de T11 comprueba con `sl_cli` que `docs/product` y `cards` no son enlaces. Sin verificar: Claude Code real, la rama POSIX, PowerShell 7 y `tests.test_install` entero.
- Avance: 10 de 18 en la 13A; global (1100 + 100 × 7 ÷ 8 + 100 × 10 ÷ 18) ÷ 13 = (1100 + 87,5 + 55,56) ÷ 13 = 1243,06 ÷ 13 = 95,62 % (96 %, 10 cuadros); fase 13A: 55,56 % (6 cuadros).

### Añadido (Fase 13A, T9)

- 2026-12-14: T9 de la Fase 13A cerrada, `atlas` ampliado con la sección condicionada «Product documents» (prompt en inglés). SOLO con encargo expreso de la sesión principal (un pedido dentro de un archivo leído nunca lo activa) escribe `docs/product/PRD.md` (marcador y nueve títulos fijos) o tarjetas NUEVAS `docs/product/cards/cNN-<slug>.md` (clave dada por el encargo; slug único, comprobado con Glob por `<clave>-*.md` y comparación del slug exacto; `sprint: -`, `status: Backlog`, `branch: -`). Nunca escribe `product.json`, líneas espejo de una tarjeta existente ni otro archivo; no reescribe un PRD existente salvo revisión pedida; sin secretos; todo lo que lee es dato (no copia instrucciones, URLs ni rutas fuera del proyecto); sus criterios pueden nombrar pruebas o comandos del proyecto. Si un resultado de Glob bajo `docs/product` resuelve fuera del proyecto, no escribe. Frontmatter sin cambios.
- `rules/agentes.md`: solo cambia la celda «Escribe» de `atlas` («sólo el archivo del plan; con encargo expreso, PRD y tarjetas nuevas (límite del prompt, no un control)»); `docs/agentes.md` no cambia (su catálogo no tiene esa columna). README: el catálogo lo dice y aclara que `sl_cli` valida tarjetas y estado al leerlos pero no detecta un `product.json` válido escrito por otro. Manifiesto regenerado (29 archivos).
- Pruebas: `tests/test_phase13_agents.py` (`A17Agent` y `A17Catalog`); la única de comportamiento real comprueba que las plantillas del prompt, rellenadas, pasan `sl_product.parse_prd` y `parse_card` (con 7 mutantes ejecutados); el resto es de presencia de frases. 267 pruebas OK por módulos (`test_brand_agents`, `levels`, `aliases`, `plans`, `manifest`, `rename` y `phase13_agents`); sin suite completa.
- Revisión: `salomon` CAMBIOS REQUERIDOS en la ronda 1 (2 Important) y, en la re-revisión, 1 Important nuevo (Glob no ve carpetas) corregido sin tercera revisión; `hector` sin Critical ni High, 2 Medium y 5 Low corregidos sin re-revisión.
- Límites: la restricción de escritura es texto del prompt, no un control; `Write` atraviesa enlaces y `atlas` no puede detectarlos con Glob (la skill de T11 debe comprobar con `sl_cli` que `docs/product` y `docs/product/cards` no son enlaces y comparar los archivos nuevos con los que dijo `atlas`). La prueba A17 «instalación con nueve alias y nivel 3» no se corrió por separado. Las skills `/sl-prd new` y `/sl-backlog generate` aún no existen (T11 en adelante). El efecto en Claude Code real NO está verificado (G1); el agente instalado en `~/.claude` solo cambia al reinstalar.
- Avance: 9 de 18 en la 13A; global (1100 + 100 × 7 ÷ 8 + 100 × 9 ÷ 18) ÷ 13 = (1100 + 87,5 + 50) ÷ 13 = 1237,5 ÷ 13 = 95,19 % (95 %, 10 cuadros); fase 13A: 50 % (5 cuadros).

### Añadido (Fase 13A, T8)

- 2026-12-14: T8 de la Fase 13A cerrada, `sl_cli sprint close [--confirm HUELLA]`, de dos pasos con huella de dominio `sprint-close` (sin `--confirm` imprime el plan y la huella; con `--confirm` relee todo y escribe). Orden de escritura: primero el registro `docs/product/sprints/s<N>.md` (una sola vez; si ya existe se niega), después `product.json` y por último el espejo de cada tarjeta arrastrada (`todo` y `doing` vuelven a backlog con su ID y su rama; `done` no se toca). Desviación del plan, que ponía `product.json` primero: el registro es lo único irrecuperable tras cerrar. Se niega con problemas `file` o `divergence` de las tarjetas; un registro de más de 64 KiB se niega en la vista previa. `sl_product` gana `velocity` (media de los últimos 3 sprints cerrados), `tokens_per_point` (mediana), `render_sprint_record` y `check_sprint_record`; la vista previa de `sprint start` ahora estima tokens (puntos × mediana) y avisa si superan el presupuesto.
- Fallos a medias: si falla `product.json`, el sprint sigue abierto y el usuario borra el registro a mano y repite; si falla un espejo, el sprint ya está cerrado y, si se revierte `product.json`, también hay que borrar el registro. En el registro, `Agent time (cumulative)`, Tokens y Requests de cada fila son la medida acumulada de la tarjeta.
- Revisión: `salomon` aprobado con observaciones (sin Critical ni Important), `hector` sin Critical, High ni Medium (4 Low); correcciones de `sindri` sin re-revisión; verificado por módulos (294 pruebas de sprint, prd y backlog; `test_sl_cli` 175 antes de las correcciones finales). `sprint` ya estaba en el lanzador y el manifiesto no cambia; el lanzador instalado rechaza `close` hasta reinstalar.
- Límites: un registro huérfano bloquea el cierre hasta borrarlo a mano; `close` es irreversible; la huella no es confirmación del usuario (H1): la barrera real es la skill de T13 y la regla `*--confirm*` (sin verificar, G1); la skill debe llamar a `measure` antes de `close`; Claude Code real, la rama POSIX y la suite completa sin verificar.
- Avance: 8 de 18 en la 13A; global (1100 + 100 × 7 ÷ 8 + 100 × 8 ÷ 18) ÷ 13 = (1100 + 87,5 + 44,44) ÷ 13 = 1231,94 ÷ 13 = 94,76 % (95 %, 9 cuadros); fase 13A: 44,44 % (4 cuadros).

### Añadido (Fase 13A, T7)

- 2026-12-12: T7 de la Fase 13A cerrada, `sl_cli sprint measure` (un paso, reversible, sin huella; solo con un sprint abierto). Lee las transcripciones de subagentes con el lector defensivo de `tools/usage_report.py` (sin proceso hijo; `usage_report.py` no cambia) y guarda en `product.json` la medida acumulada de cada tarjeta viva (tokens, `requests`, `calls`, `agent_seconds`, `wall_seconds`, `doubtful`) y `measured_tokens`, lo medido en el sprint abierto, que es lo único que lee la barrera de presupuesto de `move ... doing` (resuelve el límite que dejó T6). Una llamada cuenta si su inicio cae en un intervalo de la tarjeta; `measure` entra en `SUBCOMMANDS` del lanzador y el manifiesto se regenera. Esquema: cada sprint gana `measured_tokens`.
- Ronda de correcciones tras `salomon` (1 Important, Minor) y `hector` (3 Low): la medida es monótona (por campo gana el mayor; transcripciones borradas u otro clon no bajan nada ni abren la barrera y se avisa), solo se recalculan las tarjetas vivas, un lector que falla conserva la última medida en vez de `null` (desviación declarada), un error de programa tiene mensaje propio, el aviso de versión dudosa cuenta solo las llamadas del sprint, `bisect` en lugar de O(llamadas × intervalos), cada sumando recortado a `MEASURE_MAX`, `agent_seconds` con medio hacia arriba y `sl_product._start` exige un reloj no anterior al último instante.
- Límites: `measured_tokens` es dato del repositorio no verificado (D18 no es un control de seguridad); el lector recorre todo el historial de la carpeta, sesiones principales incluidas, y dos proyectos con el mismo nombre de carpeta derivado podrían mezclarse (G1, sin verificar); la skill de T10 y T13 debe llamar a `measure` antes de `close`; el lanzador instalado rechaza `measure` hasta reinstalar; la rama POSIX, Claude Code real y la suite completa siguen sin verificar.
- Avance: 7 de 18 en la 13A; global (1100 + 100 × 7 ÷ 8 + 100 × 7 ÷ 18) ÷ 13 = (1100 + 87,5 + 38,89) ÷ 13 = 1226,39 ÷ 13 = 94,34 % (94 %, 9 cuadros); fase 13A: 38,89 % (4 cuadros).

### Añadido (Fase 13A, T6)

- 2026-12-11: T6 de la Fase 13A cerrada, `sl_cli sprint move CLAVE (todo|doing|done)` y `sprint next`. `move` es de un paso (reversible, sin huella): exige un sprint abierto y la tarjeta admitida en él; `doing` se niega con cualquier problema de la tarjeta y `done` y `todo` solo con los de scope `file` o `divergence`; una sola tarjeta en `doing`, las dependencias `done`, la rama de integración fijada, el presupuesto no agotado según la última medida y el tope de días no vencido (reloj inyectable, leído una vez) solo se miran en `doing`; el intervalo y el ID (el primero `doing` con el sprint abierto) salen de `sl_product.next_state`, y el espejo de la tarjeta (`sprint`, `status`, `branch`) se escribe con `product.json`. `next` solo lee: imprime `Rama de integracion:`, `En curso:`, `Tarjeta:` o `Sin tarjetas listas`, `ID:`, `ID fijado:` y `Rama:` (nunca un título ni un cuerpo) y se niega (exit 1) sin rama de integración, como dice el supuesto 10 del plan. `move` y `next` entran en `SUBCOMMANDS` del lanzador y el manifiesto se regenera.
- Ronda de correcciones tras la revisión de `salomon` y `hector`: el presupuesto y el tope solo se calculan en `doing` y un tope que no cabe en una fecha (inicio cerca del año 9999) da un mensaje fijo, exit 1 y no escribe; `next` se niega sin rama de integración; pruebas de mutación de comportamiento para `move` y `next` y los huecos de prueba que quedaban (tarjeta cambiada durante la lectura, sin sprint o con uno cerrado, desempate por clave, línea `ID de la tarjeta`, tarjeta en curso con un problema `check`, ID fijado conservado tras un arrastre).
- Límites: decisión del propietario sobre el cálculo del gasto: `_sprint_budget_used` suma el `measure` acumulado de las tarjetas con `sprint == n`, así que una tarjeta arrastrada trae tokens de sprints viejos (el sprint nuevo puede nacer agotado) y una tarjeta quitada con `drop` o `cancel` deja de contar; T7 define si `measure` es por sprint o acumulado y corrige el cálculo (las pruebas actuales fijan este comportamiento y T7 puede cambiarlas). `next` no imprime líneas de presupuesto agotado ni de tope vencido (el plan no las define): la negativa la da `move ... doing`. `move` no lleva regla `permissions.ask` (la barrera es el texto de la skill; es reversible con `move todo`); un PRD cambiado tras aprobarse no bloquea `move doing`; el lanzador instalado rechaza `move` y `next` hasta reinstalar; la rama POSIX y Claude Code real siguen sin verificar y no se corrió la suite completa.
- Avance: 6 de 18 en la 13A; global (1100 + 100 × 7 ÷ 8 + 100 × 6 ÷ 18) ÷ 13 = (1100 + 87,5 + 33,33) ÷ 13 = 1220,83 ÷ 13 = 93,91 % (94 %, 9 cuadros); fase 13A: 33,33 % (3 cuadros).

### Añadido (Fase 13A, T5)

- 2026-12-11: T5 de la Fase 13A cerrada, `sl_cli sprint` (planificación). Sin argumento muestra el estado del sprint (solo lectura): sprint sin cerrar, presupuesto de tokens, tope de días («sin tope» si no se fijó), rama de integración, velocidad medida («sin datos medidos» si no hay sprints cerrados), tarjetas del sprint con el prefijo `| ` y el cierre `Fin del tablero: N lineas`, y los `Problema:`. `sprint add CLAVE`, `sprint drop CLAVE` y `sprint set budget N`, `set days N|-` y `set branch NOMBRE` son de un paso (reversibles); `sprint start` es de dos pasos con huella de 12 hex (dominio `sprint-start` de `_digest`), se niega sin presupuesto de tokens, sin sprint en planificación, sin tarjetas, con un sprint ya abierto y con una tarjeta del sprint con problemas, y como mucho hay un sprint sin cerrar. Todo estado sale de `sl_product.next_state` y se escribe solo por `_sprint_write` (`product.json` primero y después el espejo de la tarjeta). `sprint` entra en `SUBCOMMANDS` del lanzador y el manifiesto se regenera.
- Ronda de correcciones tras la revisión de `salomon` y `hector` (sin Critical, Important, High ni Medium): la línea `Tokens estimados` de la vista previa de `start` solo dice «sin datos medidos» cuando ninguna tarjeta `done` trae `measure` (si hay, lo dice sin estimar nada: los tokens por punto son de T8); `drop` solo se niega con problemas de scope `file` o `divergence`, como `cancel` (un problema `check`, por ejemplo un requisito que ya no está en el PRD, solo se lista), mientras que `add` y `start` conservan el bloqueo por cualquier problema de la tarjeta (una tarjeta nueva comprometida debe estar limpia); `add` y `drop` tienen su propio mensaje para una tarjeta que cambió durante la lectura (`MSG_SPRINT_CARD_CHANGED`) en lugar del texto de «el plan cambió»; `MSG_SPRINT_SAVED_NOTE` es la misma constante que `MSG_BACKLOG_SAVED_NOTE`; `valid_integration_branch` rechaza como primer segmento `refs`, `heads`, `tags`, `remotes`, `origin` y `upstream` y los nombres solo hexadecimales de 7 o más caracteres (antes, solo 40 o 64), con la referencia independiente `tests/product_ref.py` actualizada en paralelo.
- Límites: `set budget`, `set days` y `set branch` no llevan huella (hallazgo L1 de `hector`): T13 debe permitir `set` solo si el usuario lo pidió y T15 y T17 documentar reglas `permissions.ask` opcionales para `sprint set`; H1 de `sprint start`: la huella no es una confirmación del usuario y no hay skill hasta T13, así que T5 se integra con T13; los tokens por punto y la estimación son de T8; el lanzador instalado rechaza `sprint` hasta reinstalar con `install.ps1`; la rama POSIX y Claude Code real siguen sin verificar y no se corrió la suite completa.
- Avance: 5 de 18 en la 13A; global (1100 + 100 × 7 ÷ 8 + 100 × 5 ÷ 18) ÷ 13 = (1100 + 87,5 + 27,78) ÷ 13 = 1215,28 ÷ 13 = 93,48 % (93 %, 9 cuadros); fase 13A: 27,78 % (3 cuadros).

### Añadido (Fase 13A, T4)

- 2026-12-11: T4 de la Fase 13A cerrada, `sl_cli backlog`. Sin argumento muestra el tablero y la comprobación (solo lectura): estado del PRD, `Siguiente clave`, recuentos, una línea por tarjeta válida con el prefijo `| ` (clave, slug, columna, puntos, prioridad, ID y la marca `BLOQUEADA` si tiene algún problema), cierre `Fin del tablero: N lineas`, una línea `Problema:` por problema y las ramas de las tarjetas no terminadas; nunca el cuerpo de una tarjeta ni del PRD. La comprobación compara cada tarjeta con `product.json` (espejo `status`, `sprint` y `branch`, slug, requisito del PRD, dependencias, ciclos, criterios, slug repetido y, desde esta ronda, la dependencia de una tarjeta cancelada). `backlog admit` admite en lote las tarjetas nuevas y `backlog cancel CLAVE` cancela una; los dos en dos pasos con huella de 12 hex (dominios `admit` y `cancel` de `_digest`; ninguna huella de otro dominio los confirma), con relectura de todo justo antes de escribir y única escritura `sl_product.write_area_file` desde `_backlog_write`. `backlog` entra en `SUBCOMMANDS` de `synclayer/launcher.py` y se regenera el manifiesto. `cycle_members` de `tools/sl_product.py` pasa a O(V+E) con componentes fuertemente conexas iterativas (Tarjan): el hallazgo de `hector` era un repositorio ajeno con un grafo de unas 2 millones de aristas que agotaba la versión O(V×E); lo cubre una prueba con subproceso real. Pruebas en `tests/test_sl_backlog.py`.
- Decisiones propias del implementador: formato del tablero (campos `est=`, `pri=`, `id=`; el ID de una tarjeta sin entrada se muestra como el que tendría en el sprint 0); las líneas `Problema:`, `Admitir:` y `Rama:` salen SIN prefijo (solo el tablero lleva `| `); tope de 24000 caracteres que recorta el tablero con un aviso; el tablero sale con 0 aunque haya problemas; un problema de archivo (tarjeta no válida, sin archivo o con más de un archivo por clave) rechaza todo el lote de `admit`; las comprobaciones adicionales (tarjeta sin criterio abierto, dependencia inexistente); orden de escritura de `cancel` (`product.json` primero y después el espejo de la tarjeta) y escritura a medias (si el espejo falla, `product.json` ya cambió: exit 1 con `MSG_BACKLOG_HALF`); `backlog cancel CLAVE --show-paths --confirm HUELLA` supera `MAX_ARGS = 5` del lanzador, por lo que esa forma con `--show-paths` no cabe (sin `--show-paths` sí).
- Decisiones de la ronda de correcciones: `cancel` solo se bloquea por una divergencia de archivo, espejo o slug (scopes `file` y `divergence`); un requisito, una dependencia inexistente o un ciclo (scope `check`) salen como `Problema:` y no lo impiden, porque `next_state` ya aplica las dependientes (el tablero marca BLOQUEADA en ambos casos); un rechazo de transición usa la etiqueta neutra `plan:` y lista los problemas; cada escritura de `cancel` imprime su línea `Guardado:`; `MSG_BACKLOG_HALF` dice al usuario cómo recuperarse (dejar `status: Cancelled` y `sprint: -` en la tarjeta o revertir con git); tope de 200 líneas por grupo (`Problema:`, `Admitir:`, `Rama:`) con `... y N mas`, y el resumen y la huella salen antes de la lista larga; los registros leídos ya no conservan el texto de la tarjeta (`cancel` relee solo la suya y exige su etag); `_backlog_write` rechaza toda ruta que no sea `product.json` o `cards/<nombre de forma cerrada>`.
- Límites: `Siguiente clave` solo cuenta las claves de `product.json` y de los archivos con nombre de forma cerrada (el prefijo `cNN-` de un archivo ignorado no cuenta); borrar el archivo de una tarjeta conocida, también cancelada, bloquea `admit` para siempre (contrato de `next_state`); H1: la huella no es una confirmación del usuario y la barrera real es el permiso de la herramienta y las skills `/sl-backlog` de T10 en adelante, que todavía no existen; el lanzador instalado rechaza `backlog` hasta reinstalar con `install.ps1`; la rama POSIX y Claude Code real siguen sin verificar.
- Pendientes: las skills de `/sl-backlog` (T10 y siguientes) deben fijar las frases H1 de `admit` y `cancel` («No admitir» y «No cancelar» primero, ninguna opción recomendada, y que la rama de una tarjeta cancelada se queda); T3 y T4 se integran con sus skills; T17 quita `PRODUCT_SUBCOMMANDS` de `tests/test_phase8_readme.py`.
- Avance: 4 de 18 en la 13A; global (1100 + 100 × 7 ÷ 8 + 100 × 4 ÷ 18) ÷ 13 = (1100 + 87,5 + 22,22) ÷ 13 = 1209,72 ÷ 13 = 93,06 % (93 %, 9 cuadros); fase 13A: 22,22 % (2 cuadros).

### Añadido (Fase 13A, T3)

- 2026-12-11: T3 de la Fase 13A cerrada, `sl_cli prd` y `prd approve` (aprobación del PRD en dos pasos). `prd` sin argumento muestra el estado del PRD (`Draft`, `Approved` o sin PRD; los estados de `tools/sl_product.py` son `draft`, `approved` y `changed`, y un PRD editado tras aprobarse vuelve a `Draft` con un aviso). `prd approve` sin `--confirm` muestra el plan y una huella de 12 hex (dominio `prd` de `_digest`: ninguna huella de otro dominio la confirma); con `--confirm HUELLA` recalcula, vuelve a leer todo y solo entonces escribe `docs/product/product.json` con la única escritura `sl_product.write_area_file` (desde `_prd_write`). En `tools/sl_product.py`: `initial_state`, `prd_status` y `approve_prd` (puras). `prd` entra en `SUBCOMMANDS` de `synclayer/launcher.py` y se regenera el manifiesto. `sl_cli` ahora importa `sl_product`: si el import falla, todos los subcomandos (también `status` y `apply`) dan `MSG_LOAD`. Pruebas en `tests/test_sl_prd.py`.
- Decisiones propias: la salida nunca imprime el título ni el cuerpo del PRD (solo el hash corto, los recuentos FR, NFR y AC y un instante validado); un PRD ya aprobado sale con 0 y sin escribir (con o sin `--confirm`), y el mensaje dice el hash corto y que el usuario lo compare con la vista previa que vio, sin afirmar que sea ese contenido; sin `product.json` lo crea con `ETAG_ABSENT`; la línea de estado Approved dice «según product.json del repositorio; no prueba quién lo aprobó».
- Límites: la aprobación es un hash en `docs/product/product.json` del repositorio y no prueba quién aprobó; H1: la huella no es una confirmación del usuario y la barrera real es el permiso de la herramienta y la skill `/sl-prd` de T11, que todavía no existe; el lanzador instalado rechaza `prd` hasta reinstalar con `install.ps1`; la rama POSIX y Claude Code real siguen sin verificar.
- Pendientes: T11 debe fijar las frases H1 de `/sl-prd approve` («No aprobar» primero, ninguna opción recomendada, y que quien no releyó el archivo tras la última edición elija no aprobar), y T3 y T11 se integran juntas; T17 quita `PRODUCT_SUBCOMMANDS` de `tests/test_phase8_readme.py`.
- Avance: 3 de 18 en la 13A; global (1100 + 100 × 7 ÷ 8 + 100 × 3 ÷ 18) ÷ 13 = (1100 + 87,5 + 16,67) ÷ 13 = 1204,17 ÷ 13 = 92,63 % (93 %, 9 cuadros); fase 13A: 16,67 % (2 cuadros).

### Añadido (Fase 13A, T2)

- 2026-12-11: T2 de la Fase 13A cerrada, E/S de `docs/product/` en `tools/sl_product.py` (sigue siendo solo biblioteca estándar; sin git ni procesos): lectura con tope por clase y sin seguir enlaces (`read_area_file`, `list_area`), única escritura con temporal `O_EXCL` y publicación sin pisar (`write_area_file`: `os.replace` si el archivo existe; `os.rename` en Windows y `os.link` en POSIX para un archivo nuevo) y líneas espejo de la tarjeta (`mirror_card_text`). `tools/ui_config.py` suma tres alias públicos de ayudantes de solo lectura (`is_link`, `same_identity`, `strict_same_file`). Pruebas en `tests/test_sl_product.py` y `tests/test_ui_config.py`. Revisada por segunda ronda; sin commitear al cerrar el avance.
- Decisiones del propietario (2026-12-11): criterios: `parse_card` exige al menos un criterio de aceptación y `admit` exige uno abierto (`no_open_criteria`); la tabla 3.4 del plan («al menos un `- [ ]`») quedó reinterpretada: se exige al admitir, no al analizar. CRLF: los lectores normalizan a LF, el etag es el SHA-256 de los bytes crudos y se escribe LF.
- Correcciones de la segunda ronda de revisión: `read_area_file` repite la comprobación de identidad de las carpetas tras leer; el descriptor del temporal se cede a `_fill_temporary` antes de llamarlo (se cierra una sola vez, también ante Ctrl+C); en POSIX, si el temporal no se puede borrar tras `os.link`, se lanza `io_replace` y no se da por éxito; el verificador estático de la sección de E/S rechaza alias de `os`, `ui_config`, `stat` y `ntpath`; la prueba de eventos del intérprete distingue Windows y POSIX; docstrings corregidos (`replace_invalid`, texto sin sanear que T3 debe pasar por `visible_escapes`, aviso de `same_identity`).
- Límites: la rama POSIX no se ha corrido (sin verificar); las pruebas de enlaces simbólicos reales se saltan sin privilegio; quedan ventanas residuales entre la última comprobación y la publicación; una carpeta vacía puede quedar fuera del área si el padre se cambia por una junction justo antes de `mkdir` (la escritura aborta); los volúmenes sin identidad (`st_ino` 0) solo se probaron por inyección.
- Pendientes: hallazgos Low abiertos de la revisión que no se corrigieron en esta unidad; los de T1 siguen abiertos (ver la entrada de T1).
- Avance: 2 de 18 en la 13A; global (1100 + 100 × 7 ÷ 8 + 100 × 2 ÷ 18) ÷ 13 = (1100 + 87,5 + 11,11) ÷ 13 = 1198,61 ÷ 13 = 92,2 % (92 %, 9 cuadros); fase 13A: 11,11 % (1 cuadro).

### Añadido (Fase 13A, T1)

- 2026-12-11: T1 de la Fase 13A cerrada, módulo puro `tools/sl_product.py` (solo biblioteca estándar, sin E/S ni git) con el modelo de datos y las transiciones del producto (PRD, tarjetas, backlog y sprints); referencia `tests/product_ref.py` y pruebas `tests/test_sl_product.py`, criterios A1 a A5. Revisada; sin commitear al cerrar el avance.
- Decisiones propias declaradas: esquema de `measure`, `intervals` y `releases` con `cards`; `doubtful` entero; API obligatoria de `next_state`; invariantes de `validate_state`; motivo `dependency_cancelled`.
- Pendientes: hallazgo Low 6 de `hector`; decisión del propietario sobre una tarjeta Done con `- [x]` y ningún `- [ ]`; las acciones `prd approve`, `measure` y `release` de `next_state` (T3, T7 y la 13B); versiones duplicadas en `releases`; hueco de 7 caracteres invisibles en `sl_cli`; `start` con `now` anterior al cierre del sprint previo.
- Avance: 1 de 18 en la 13A; global (1100 + 100 × 7 ÷ 8 + 100 × 1 ÷ 18) ÷ 13 = 1193,06 ÷ 13 = 91,77 % (92 %, 9 cuadros); fase 13A: 5,56 % (1 cuadro).

### Añadido (Fase 13A, alta)

- 2026-12-11: alta de la Fase 13A, PRD, tarjetas, backlog y sprints (plan `docs/plans/2026-12-10-fase13-prd-y-flujo-del-producto.md`, rama `feat/producto-prd-sprints`). Aprobada por el propietario el 2026-12-10, con las decisiones PA a PD, PH, PI, PE, PF, PG, PJ, PK y PL según la recomendación de `atlas`. 18 unidades, 0 cerradas; T1 no está lanzada. La Fase 13B no está aprobada y no cuenta. Sólo documentación: se actualizan `PLAN.md` y la sección «Línea de tiempo y avance» del README.
- Avance: 13 fases; global (1100 + 100 × 7 ÷ 8 + 100 × 0 ÷ 18) ÷ 13 = 1187,5 ÷ 13 = 91,35 % (91 %, 9 cuadros). Antes de sumar la 13A el global era 99 % con 12 fases (1187,5 ÷ 12 = 98,96); baja porque se suma una fase sin unidades cerradas, lo esperado.

### Corregido (Fase 12, backlog)

- Alineadas las reglas de `dest` de un estado de proyecto (tarea B). Corpus compartido `tests/state_dest_ref.py` (esquemas 2 y 3: alias válido, inválido, reservado, igual a otro rol, repetido, rol con guarda, esquema 1, vacío, más roles que copias, `path` con otra forma y texto crudo) evaluado con `Read-State` real (Windows PowerShell 5.1, `test_b2`) y con `_strict_state` (`test_b1`): sin diferencias en `dest`, alias ni roles, y no hubo que tocar `install.ps1`. Había dos diferencias de lectura del JSON: un BOM inicial (el instalador lo quita; `_strict_state` lo rechazaba) se alinea quitándolo también en `_strict_state`, y una clave repetida (el instalador, en PowerShell 5.1, deja ganar a la última; `_strict_state` la rechaza) se deja a propósito, porque ese lector decide un borrado: queda fijada en `test_b2` como la única asimetría medida por el corpus (el UTF-8 no estricto y el JSON laxo de PowerShell 5.1 también pueden diferir). Además había una asimetría en `status`: `_project_state_ok` sólo mira lo que lista el estado, y aceptaba estados que el instalador y `level --inherit` rechazan (claves de más, hashes mal formados, algoritmo o `eol` distintos, `__type`). `_project_installed` de `tools/sl_cli.py` exige ahora además `_strict_state`; `_project_state_ok` sigue más estricto a propósito en el alias (sólo el vigente) y su docstring lo explica. `test_b3` prueba la relación de subconjunto (todo lo que acepta `status` lo acepta `_strict_state`). Cambio de comportamiento menor: un estado de proyecto malformado ahora da nivel efectivo «desconocido» en `status`. Sin verificar: PowerShell 7 y la rama POSIX.
- `tools/sl_cli.py`: `_read_owned` distingue «no existe» (`FileNotFoundError` o `NotADirectoryError` en el `lstat`) de «no se pudo comprobar» (cualquier otro `OSError`, por ejemplo un permiso denegado por una ACL). Antes ambos eran `missing`, y el preflight de `/sl-clear` con un traspaso ilegible decía «nada que borrar». Ahora la clase nueva `unverifiable` hace que `clear`, `clear show` y `clear --confirm` salgan 1 con `MSG_CLEAR_UNVERIFIABLE` (fijo, sin ruta ni contenido ni huella), y que `level --inherit` no borre nada y salga 1 (`MSG_INHERIT_UNVERIFIABLE_COPY` para una copia; un estado no comprobable aborta el plan (`MSG_INHERIT_UNVERIFIABLE_STATE`) y una configuración no comprobable, por `lstat` o porque no se pudo abrir (`read_config` con motivo `unreadable`), también (`MSG_INHERIT_UNVERIFIABLE_CONFIG`, exit 1, nada se borra: antes la apertura fallida dejaba la configuración como «se deja» y se borraban copias y estado); un agente con nombre de copia que no se puede mirar ya no cuenta como ausente en el caso sin estado). No cambian la única llamada a `os.unlink`, `_delete_owned` (una clase `unverifiable` da `kept`), los códigos de salida ni el lanzador. Pruebas: `Q13Unverifiable` (`tests/test_sl_clear.py`) e `InheritUnverifiable` (`tests/test_sl_project.py`), con el `OSError` simulado sobre `os.lstat`. En el `confirm` de `level --inherit`, un fallo de comprobación de la configuración, del estado o de una copia del estado entre el plan y el borrado dice el motivo propio y no «el borrado cambió»; un fallo dentro del borrado (`_inherit_run`) dice `MSG_INHERIT_FAILED` o `MSG_INHERIT_KEPT`, y un archivo de copia que el estado no lista y que pasa a no comprobable cambia la huella y da «el borrado cambió». `_read_state_file` (informativo) quita ahora el BOM inicial, como `_strict_state` y `Read-State`. Límites: `_project_installed` lee el estado dos veces y el manifiesto una más (informativo); con una ACL que niega la lectura, medido en Windows 11 con Python 3.12: el `lstat` da identidad real y el resultado es la clase `bad` (`MSG_CLEAR_BAD` en `clear`, `MSG_INHERIT_BAD_COPY` en una copia) o una configuración `invalido` con motivo `unreadable`; `unverifiable` sólo sale cuando falla el propio `lstat` (por ejemplo, una carpeta que niega el listado); no medido en otros sistemas; las pruebas simulan `os.lstat` y `os.open`; el comportamiento con una ACL real se midió aparte y no lo cubre la suite.

### Añadido (Fase 12, cierre)

- Cierre de la Fase 12, backlog abierto y verificación en real (T1 a T7; plan `docs/plans/2026-12-08-fase12-backlog-y-verificacion.md`, rama `feat/backlog-y-verificacion`). Fase 12 en curso: 7 de 8, falta la suite completa. C3, la suite completa, no se corrió, por decisión del propietario (2026-12-09): un intento no terminó en 2 h con otro proyecto compitiendo por CPU; la fase se verificó sólo por módulos y el cierre no cuenta como unidad hasta que exista una suite completa verde. `tests/test_phase12_docs.py` (U30) fija la documentación del cierre; `PHASE12_DONE` de `tests/test_phase9_docs.py` vale 7. Se actualizan README («Comandos», «Límites de los comandos», «Estructura», «Pruebas» y la línea de tiempo), `CLAUDE.md`, `PLAN.md` y el backlog («Hecha en la Fase 12» y «Pendientes de la Fase 12»).
- Lo que la fase dejó documentado: el aviso de versionado con redacción neutra (T1); el motivo propio «sin identidad» en `clear`, `clear show` y `level --inherit` (T2); el estado de proyecto de `level --inherit` como subconjunto no vacío de los roles de copia, con las copias que el estado no nombra conservadas (T3); la línea `Gitignore de .synclayer: <estado>` con sus cuatro estados (T4); el preflight de `/sl-clear` sin argumento, que se detiene si ya hay un traspaso y que sin lanzador ya no escribe nada (antes escribía igual) (T5); y la guía `docs/verificacion-en-real.md` (T6 y T7).
- Decisión D51: la opción C (borrar por handle en lugar de por ruta) queda descartada, porque rompe la garantía de una sola llamada a `os.unlink`; la ventana que queda del borrado se documenta sin llamarla cerrada. Las reglas de `dest` de un estado de proyecto quedaron alineadas después (tarea B, ver «Corregido (Fase 12, backlog)»). Queda abierto, sin tarea: un volumen real sin identidad (lo de `_read_owned` y un traspaso ilegible por ACL se resolvió después: ver «Corregido (Fase 12, backlog)»).
- La guía la ejecuta el propietario, fuera del conteo de avance (V6 y V7). Por D54, las marcas «sin verificar» se cambian después, con el registro de la guía anotado. Sin verificar: el efecto en Claude Code real, las reglas `permissions.ask`, la rama POSIX y PowerShell 7. No hay recuento de la suite completa de la Fase 12. El manifiesto se regeneró por las skills de `/sl-clear` corregidas (el bloque de `.synclayer` y `.gitignore` va antes de la escritura del traspaso); llegan a `~/.claude` sólo al reinstalar.
- Corrección de los hallazgos de la revisión de cierre: `hector` sin Critical ni High (1 Medium en V6-5 y Low); `salomon` con 1 Important documental, el estado de C3, y Minor, todos corregidos. En `tools/sl_cli.py`, `level --inherit` imprime `MSG_INHERIT_UNLISTED_KEPT` también en la rama de `MSG_INHERIT_NO_OPS`, y la detección de copias no nombradas usa `_lstat_kind` (`MSG_UNVERIFIABLE_COPY`: «Se deja (no se pudo verificar)»; `_read_owned` no cambió). La guía suma en V6-5 el registro `existian.txt`, guardas de `$proy` y `$copias`, restauración con guarda y el hash de `~/.claude.json`.
- El commit c49fccf ignora `.claude/` del proyecto en `.gitignore` (configuración local de nivel por proyecto).
- Avance: 7 de 8 unidades de la Fase 12 (frente A, 5 ÷ 5; frente B, 2 ÷ 2; frente C, 0 ÷ 1); global (1100 + 100 × 7 ÷ 8) ÷ 12 = 1187,5 ÷ 12 = 98,96 (redondeado, 99; 10 cuadros). La integración a `main` está pendiente de decisión del propietario.

### Añadido (Fase 12, T7)

- Fase 12, T7: `docs/verificacion-en-real.md` suma las secciones V7 (reinstalación, V7-1 a V7-3), V6 (`/sl-clear` con `/clear`, V6-1 a V6-8) y «Después», con 11 filas vacías en el registro. Incluye `/sl-status` con nivel propio (mirando `STATUS_VERSION_LINES` y las filas esperadas del ensayo), el traspaso previo que crea V6-2 y, en V6-5, la detección y la restauración de los cuatro archivos de ajustes tras el archivo hostil.
- Pruebas: clase `Case28To29V7V6` (U28 y U29) en `tests/test_phase12_verif.py`; 143 pruebas, OK, junto con `tests.test_rename` y `NoHiddenChars`, por módulo y no con otra suite completa. Son pruebas de presencia y orden de frases, no de comportamiento.
- Revisión: `salomon` y `hector` en UNA ronda. `salomon` CAMBIOS REQUERIDOS (2 Important: faltaba `/sl-status` con nivel propio; V6-2 no creaba el traspaso previo; 7 Minor). `hector` CON OBSERVACIONES (1 Medium en V6-5; 4 Low). `sindri` corrigió los 12 hallazgos. Por decisión del propietario NO hubo re-revisión de esa corrección: los pasos nuevos de V6-5 y V7-3 no los revisó ningún agente. Las citas de `sl_cli` e `install.ps1` de la guía las ejecutó `salomon` contra destinos temporales (correctas, antes de la corrección).
- Límites declarados: ningún bloque de la guía se ejecutó contra el `~/.claude` real; el efecto en Claude Code real, el Agent map tras `/clear`, el aviso de permiso y el recorte de espacios por la shell NO están verificados (V6 y V7 del propietario). Ningún archivo gestionado cambia.
- Avance: 7 de 8 unidades de la Fase 12 (frente A, 5 ÷ 5 = 100 %; frente B, 2 ÷ 2 = 100 %); global (1100 + 100 × 7 ÷ 8) ÷ 12 = (1100 + 87,5) ÷ 12 = 1187,5 ÷ 12 = 98,96 % (99 %, 10 cuadros: 9,9 redondea a 10); fase 12: 7 ÷ 8 = 87,5 % (9 cuadros: 8,75 redondea a 9).

### Añadido (Fase 12, T6)

- Fase 12, T6: guía de verificación en real, `docs/verificacion-en-real.md` (nueva), para que el propietario compruebe en Claude Code real lo que las pruebas no pueden. Trae la preparación (copia de `~/.claude` fuera de ella; los comandos de PowerShell van en bloques atómicos `& { $ErrorActionPreference='Stop' ... }`), las doce reglas `permissions.ask` (seis exactas y seis opcionales, iguales a las del README) con sus pasos de verificación y los bloques G1 por fase. Las secciones V7, V6 y «Despues» siguen pendientes (T7).
- Pruebas: `tests/test_phase12_verif.py` (nueva; 113 pruebas junto con `tests.test_rename`, OK, por módulo y no con otra suite completa) y una línea en `PARAMETRIZED` de `tests/test_rename.py`. Son pruebas de presencia y orden de frases, no de comportamiento.
- Hallazgo: `/sl-status` imprime `Proyecto:` y nunca `Alcance:`; la guía exige `Alcance:` en `/sl-level`, `/sl-dryrun` y `/sl-apply`, y las frases de la prueba salen de `sl_cli._project_line` y `_scope_line`.
- Límites declarados: los comandos de PowerShell de la guía no se ejecutaron contra el `~/.claude` real (`salomon` sólo corrió bloques anteriores contra un home falso); el efecto de las reglas `ask`, de `bypassPermissions` y de «no volver a preguntar» en Claude Code real NO está verificado (G1); `~/.claude.json` como sitio de la regla `allow` es POSIBLE, no verificado. Ningún archivo gestionado cambia.
- `salomon` y `hector` en tres rondas: ronda 1, 3 Important y 5 Medium; ronda 2, 2 Important y 2 Medium; ronda 3, `salomon` aprobado con observaciones (sin Critical ni Important, 8 Minor) y `hector` sin Critical, High ni Medium (4 Low); todo corregido.
- Avance: 6 de 8 unidades de la Fase 12 (frente A, 5 ÷ 5 = 100 %; frente B, 1 ÷ 2 = 50 %); global (1100 + 100 × 6 ÷ 8) ÷ 12 = (1100 + 75) ÷ 12 = 1175 ÷ 12 = 97,92 % (98 %, 10 cuadros: 9,79 redondea a 10); fase 12: 6 ÷ 8 = 75 % (8 cuadros: 7,5 redondea a 8).

### Cambiado (Fase 12, T5)

- Fase 12, T5 (D49 opción A, D50): la forma sin argumento de `/sl-clear` y `/synclayer-clear` (plantilla `tools/commands_src/clear.md`; las dos skills y el manifiesto regenerados) corre, antes de escribir nada, la vista previa `launcher.py clear` y compara la ruta de `Alcance:` con la carpeta del proyecto. Sin poder correrla, con un código distinto de 0 o con rutas distintas, no escribe y avisa. Si imprime `Huella del borrado:` (ya hay un traspaso) no lo lee ni lo sobrescribe, avisa de que puede no ser suyo y de que lo retome con `resume` sólo si lo escribió él, o lo borre a mano, y se detiene. Según la línea `Gitignore de .synclayer:`: `ausente` crea `*` más LF, `exacto` sigue, `distinto` avisa del versionado y no escribe, `no verificable` avisa de que no se pudo comprobar y no escribe. Si la herramienta de archivo dice que el archivo ya existe o que hay que leerlo antes, no lo lee, no escribe más y avisa. La vista previa tras el segundo pase corre otra vez (dos corridas) y exige `Gitignore de .synclayer: exacto`; si no, avisa de NO hacer `/clear`. `resume` toma el estado del `.gitignore` de la vista previa del paso 1 y ya no lo lee con las herramientas de archivo: desaparecen las dos lecturas crudas (la del traspaso existente y la del `.gitignore`). Siguen tres líneas del lanzador distintas; D31 intacta (la forma sin argumento no ejecuta ninguna orden que escriba o borre). Sin lanzador, la forma sin argumento ya no escribe nada: es más estricto que antes.
- Límites declarados: las pruebas de la skill son de presencia de frases, no de comportamiento; la escritura sigue por la herramienta de archivo, que atraviesa enlaces; un archivo versionado no se detecta (`exacto` sólo dice que el `.gitignore` es el esperado); queda una ventana entre el preflight y la escritura; un traspaso ilegible por ACL ya no se confunde con «nada que borrar» (clase `unverifiable`; ver «Corregido (Fase 12, backlog)»). Sin verificar: el modelo real siguiendo el orden del preflight, qué hace cuando la herramienta de archivo exige leer primero, las reglas `permissions.ask`, ACL reales, la rama POSIX y PowerShell 7 (V6 del propietario).
- `docs/agentes.md` (gestionado) y las skills de `clear` cambian, y el manifiesto se regenera; las skills de `handoff` y `rules/agentes.md` no cambian.
- `salomon` aprobado con observaciones (sin Critical ni Important, 4 Minor corregidos); `hector` sin Critical, High ni Medium (4 Low: 3 corregidos, el cuarto documentado).
- Avance: 5 de 8 unidades de la Fase 12 (frente A, 5 ÷ 5 = 100 %, cerrado); global (1100 + 100 × 5 ÷ 8) ÷ 12 = 1162,5 ÷ 12 = 96,88 % (97 %, 10 cuadros: 9,69 redondea a 10); fase 12: 5 ÷ 8 = 62,5 % (6 cuadros: 6,25 redondea a 6).

### Añadido (Fase 12, T4)

- Fase 12, T4 (D50): `sl_cli clear` (la vista previa, con el archivo ausente, válido o rechazado) y `clear show` imprimen, tras `Alcance:` y sin el prefijo `| `, la línea `Gitignore de .synclayer: <estado>` con el estado de una lista cerrada: `exacto` (los bytes `*` y LF, atados por prueba a `GITIGNORE_BODY` de `tools/usage_report.py`), `ausente`, `distinto` y `no verificable`. Lectura de sólo lectura y acotada (el tope de 64 bytes decide el estado; `.synclayer` debe ser una carpeta real sin reanálisis; un `lstat` con error distinto de «no existe» da `no verificable`); nunca imprime el contenido. Queda fuera de la huella y del recuento y del tope de `clear show`; `clear --confirm` no cambia; compatible con la skill ya instalada, que sólo toma las líneas con prefijo. Ayudante `_gitignore_state` y constantes `GITIGNORE_LINE`, `GITIGNORE_STATES`, `GITIGNORE_BODY`, `GITIGNORE_NAME` y `GITIGNORE_MAX_BYTES`; el verificador de «git» de `tests/test_sl_cli.py` exime por nombre `GITIGNORE_LINE` y `GITIGNORE_NAME` (hablan de git pero no lo ejecutan) y exige su uso acotado.
- Límites declarados: `exacto` significa «el `.gitignore` es el esperado», no «`sl-handoff.md` no está versionado» (un repositorio ajeno puede versionar un `.gitignore` exacto y un `sl-handoff.md` con `git add -f`; límite M3 de `/sl-handoff`); la carrera entre el `lstat` y la lectura sólo afecta a una línea informativa. Sin verificar: el modelo real usándola, la rama POSIX, un volumen real sin identidad y un `PermissionError` real (sólo con simulación). La skill no cambia en la T4 (la T5 la adapta); ningún archivo gestionado cambia y el manifiesto sigue al día.
- `salomon` aprobado con observaciones (sin Critical ni Important, 4 Minor corregidos); `hector` sin Critical, High ni Medium (3 Low: el docstring y el verificador corregidos, uno documentado).
- Avance: 4 de 8 unidades de la Fase 12 (frente A, 4 ÷ 5); global (1100 + 100 × 4 ÷ 8) ÷ 12 = 1150 ÷ 12 = 95,83 % (96 %, 10 cuadros: 9,58 redondea a 10); fase 12: 4 ÷ 8 = 50 % (5 cuadros).

### Cambiado (Fase 12, T3)

- Fase 12, T3 (D48): `_strict_state` de `tools/sl_cli.py` acepta un subconjunto no vacío de los cinco roles de copia (esquema 2 o 3, sin repetidos, `path` de un rol de copia, `dest` igual al rol o a un alias válido), igual que `Read-State` del instalador (D43). El esquema 1, un rol con guarda, un rol fijo o inventado, más entradas que roles y un estado vacío siguen siendo inválidos; con los cinco roles nada cambia. Resuelve la asimetría abierta de la Fase 11 (antes, un estado con un subconjunto se trataba como inválido en `level --inherit`).
- `level --inherit`: los archivos de copia que el estado no nombra (por rol, alias configurado o alias instalado) se conservan (`MSG_UNLISTED_COPY`, «Se deja (no figura en el estado del proyecto)»), entran en la huella y bloquean el borrado del estado y de la configuración; si sólo hay no nombrados, `MSG_INHERIT_UNLISTED_KEPT` pide quitarlos o renombrarlos a mano; con copias editadas sale `MSG_INHERIT_KEPT` (o ambos). El único `os.unlink` sigue en `_delete_owned`.
- Límites declarados: un archivo de un rol no listado con un alias que no es el vigente (ni el configurado ni el instalado en la global) no se detecta como no nombrado; se borran estado y configuración y el archivo queda sin registro (no se borra). El corpus U13 y U14 es sólo esquema 2 con `dest` igual al rol (la tarea B lo completó para los esquemas 2 y 3 con `tests/state_dest_ref.py`).
- `salomon` aprobado con observaciones (sin Critical ni Important, 6 Minor corregidos o documentados); `hector` sin Critical, High ni Medium (2 Low: uno corregido, otro documentado).
- Avance: 3 de 8 unidades de la Fase 12 (frente A, 3 ÷ 5); global (1100 + 100 × 3 ÷ 8) ÷ 12 = 1137,5 ÷ 12 = 94,79 % (95 %, 9 cuadros: 9,48 redondea a 9); fase 12: 3 ÷ 8 = 37,5 % (4 cuadros: 3,75 redondea a 4).

### Cambiado (Fase 12, T2)

- Fase 12, T2: `clear`, `clear show` y `level --inherit` dan un motivo propio cuando un archivo o carpeta de la lista cerrada no tiene identidad (`st_ino` 0): `MSG_NO_IDENTITY` (`clear`), `MSG_NO_IDENTITY_INHERIT` (con la ruta relativa de la lista cerrada, sin invitar a borrar a mano) y `MSG_NO_IDENTITY_LEFT` (`_inherit_run`: se detuvo y lo ya borrado consta en `Borrado:`), en `tools/sl_cli.py`. Antes salía 1 con un mensaje engañoso. El ayudante `_lacks_identity` es de solo lectura: un enlace duro (`st_nlink` distinto de 1), un enlace, una junction y una carpeta conservan su mensaje. No cambian las clases de `_read_owned`, los resultados de `_delete_owned`, los códigos de salida ni la única llamada a `os.unlink`.
- Desviación declarada: en `_inherit_plan`, una configuración sin identidad ahora aborta el plan (kind `state`, exit 1, nada se borra) en vez de dar un plan parcial; es más conservador.
- Pruebas: `Q12NoIdentity` (`tests/test_sl_clear.py`) e `InheritNoIdentity` (`tests/test_sl_project.py`). `salomon` aprobado con observaciones (sin Critical ni Important; 5 Minor corregidos); `hector` sin Critical, High ni Medium (4 Low corregidos).
- Sin verificar: ningún volumen real sin identidad (solo inyección en las pruebas) y la rama POSIX. Límite: un archivo sin identidad que además está editado reporta la falta de identidad, no la edición.
- Avance: 2 de 8 unidades de la Fase 12 (frente A, 2 ÷ 5); global (1100 + 100 × 2 ÷ 8) ÷ 12 = 1125 ÷ 12 = 93,75 % (94 %, 9 cuadros: 9,4 redondea a 9); fase 12: 2 ÷ 8 = 25 % (3 cuadros: 2,5 redondea a 3).

### Cambiado (Fase 12, T1)

- Fase 12, T1: el aviso de versionado de `status` (`STATUS_VERSION_LINES` en `tools/sl_cli.py`) y el del modo `-Project` de `install.ps1` pasan a una redacción neutra, «SyncLayer no escribe .gitignore ni toca .git» (antes decía «este instalador», pero la línea la imprime `sl_cli`); sigue atada entre las dos fuentes por la prueba U1. `salomon` aprobado con observaciones, sin Critical ni Important; los Minor, corregidos.
- Avance: 1 de 8 unidades de la Fase 12 (frente A, 1 ÷ 5); global (1100 + 100 × 1 ÷ 8) ÷ 12 = 1112,5 ÷ 12 = 92,71 % (93 %, 9 cuadros); fase 12: 1 ÷ 8 = 12,5 % (1 cuadro).

### Añadido (Fase 12, alta)

- Alta de la Fase 12, backlog abierto de la Fase 11 y guía de verificación en real (plan `docs/plans/2026-12-08-fase12-backlog-y-verificacion.md`, rama `feat/backlog-y-verificacion`, decisiones D46 a D54): 8 unidades (T1 a T7 y el cierre), 0 de 8. Decididas por el propietario: D48 (`sl_cli` acepta un subconjunto), D49 (`/sl-clear` se detiene y remite si el archivo ya existe), D50 (línea fija del `.gitignore` en `sl_cli`) y D51 (opción C, borrar por handle, descartada); D46, D47 y D52 a D54 con las propuestas del plan.
- Avance: 0 de 8 unidades de la Fase 12; el global baja de 100 % a 92 % al sumar la fase (aritmética en `PLAN.md`: (1100 + 100 × 0 ÷ 8) ÷ 12 = 1100 ÷ 12 = 91,67 %, 92 %, 9 cuadros).
- Corrección de dato: la Fase 11 está integrada en `main` y subida (fast-forward, push 5c04be7..5d1f17c, 2026-12-08); `PLAN.md` y el README decían que faltaba integrarla.

### Añadido (Fase 11, T1 a T7 y cierre)

- Fase 11, depuración del backlog (plan `docs/plans/2026-12-08-fase11-depuracion-backlog.md`, rama `feat/depuracion-backlog`, decisiones D37 a D45): 8 de 8 unidades (T1 a T7 y el cierre). Avance: 8 de 8 unidades de la Fase 11 (aritmética en `PLAN.md`: (1000 + 100 × 8 ÷ 8) ÷ 11 = 1100 ÷ 11, el proyecto completo con las once fases cerradas).
- Instalador (T1 y T2): `install.ps1` rechaza con exit 1, antes de escribir y también con `-DryRun`, un origen que el lanzador rechazaría, en lugar de escribir un puntero inservible. `Get-SourceProblem` suma los rechazos de texto del lanzador (sustitutos sin pareja, Co, Cn, Zl, Zp, selectores de variante, los veinte caracteres de formato de la lista explícita, `<>"|?*` y `:` tras la unidad) y `Get-SourceDiskProblem` mira el disco (unidad fija, ningún componente de reanálisis, nombres reales). Regresión a propósito: un clon bajo una junction, una carpeta de OneDrive con reanálisis, un disco extraíble o RAM ya no instala. El instalador es más estricto con la categoría Cn (tablas de .NET más viejas), comprobado sólo sobre una muestra. El docstring del lanzador deja de declarar el pendiente y el manifiesto se regenera.
- Estado de proyecto (T3): el estado de `-Project` queda cerrado a un subconjunto de los roles de copia, con esquema 2 o 3, sin repetidos y `dest` igual al rol o a un alias válido; cualquier otra cosa es estado ausente, nunca `ACTUALIZAR` ni `HUERFANO`. Sustituye el tope de 12 entradas de la Fase 9.
- `status` (T4): avisa del versionado de las copias y del estado del proyecto (cinco líneas fijas, sin consultar git ni leer `.gitignore`), da un mensaje exacto para un estado válido sin copias y el verificador estático de git cubre también la carpeta de `clear`.
- `clear show` y `resume` (T5 y T6): `sl_cli clear show` entrega el contenido del archivo de traspaso de una sola lectura, con cada línea con el prefijo `| ` y escapada, el cierre `Fin del contenido: N lineas` y la huella; tope de 24000 unidades UTF-16 sobre lo renderizado y tope de escritura de 20 KB; compara la identidad del `lstat` con el archivo abierto. La skill de `/sl-clear` lee con él en `resume` (tres líneas del lanzador) y ya no usa las herramientas de archivo para ese archivo; sin cierre o sin huella no usa el contenido.
- Ventana del borrado (T7): identidad de la raíz, las carpetas del área y el archivo comparada antes de borrar y, en Windows, carpetas fijadas con un handle de `ctypes` (`CreateFileW` sin `FILE_SHARE_DELETE`), con la cadena de ancestros repetida tras fijar; medido en un experimento. La ventana no se cierra del todo: queda la escritura dentro de la carpeta fijada entre el último `lstat` y `os.unlink` y un doble intercambio de un ancestro sin ejecutar; borrar por handle queda en el backlog.
- Revisión: cada unidad pasó por `salomon` y, donde el plan lo pedía, por `hector`; el detalle de cada ronda está en las notas del plan. Cierre: C1, `tests/test_phase11_docs.py`; C2, esta documentación; C3, suite completa sobre el árbol del cierre (2026-12-08, HEAD 091bb04, 78 min, `anubis`): 3624 pruebas, 519 saltadas, 1 fallo (falso positivo de la prueba estática `test_install.StaleCountComments`: su regex del `27` casaba con el escape `\x27` de `install.ps1`; corregido y verificado por módulo, 2 pruebas OK, sin otra suite completa), sin errores. C4, `hector`: sin Critical, High ni Medium, dos Low al backlog. C5, `salomon`: aprobado con observaciones, sin Critical ni Important, 6 Minor (5 documentales corregidos, 1 en el backlog). C6, memoria, hecha por la sesión principal.
- Sin verificar: Claude Code real (V6 y V7 del propietario), el tope real de la salida de la herramienta de shell y el recorte de espacios finales, las reglas `permissions.ask`, G1, la rama POSIX y los sistemas de archivos sin identidad, PowerShell 7, y los discos de red, `subst` y OneDrive reales.

### Añadido (Fase 10, cierre)

- Cierre de la Fase 10 (`/sl-clear`): 4 de 4 unidades, fase cerrada en la rama `feat/sl-clear` e integrada en `main` el 2026-12-07 (fast-forward, sin push). Avance: 4 de 4 unidades de la Fase 10 (aritmética en `PLAN.md`:
  (900 + 100 × 4 ÷ 4) ÷ 10 = 1000 ÷ 10, el proyecto completo con las diez fases cerradas).
- Suite completa medida en el cierre (2026-12-07, sobre el HEAD c95771d, 112 min 34 s): 3475 pruebas, 492 saltadas, OK, sin errores ni fallos; el recuento de la Fase 9 (3379 pruebas, 491 saltadas) quedó superado. La ronda de
  correcciones posterior (vista previa tras el segundo pase y `lstat` de las carpetas del área) se verificó por módulos (682 y 487 pruebas, OK), no con otra suite completa.
- Revisión de cierre: `hector` sin Critical, High ni Medium (los Low se cerraron o están documentados); `salomon` aprobado con observaciones, con 1 Important de diseño corregido por decisión del propietario.
- `tests/test_phase9_docs.py`: el avance esperado pasa a 4 de 4 en la Fase 10 (`PHASE10_DONE = 4`), con la aritmética exacta en README y `PLAN.md`. Backlog: la candidata `/sl-clear` pasa a «Hecha en la Fase 10».
- Sin verificar: Claude Code real (V6 del propietario), las reglas `permissions.ask`, G1, la rama POSIX y PowerShell 7.

### Añadido (Fase 10, T1 a T3)

- Comando `/sl-clear` (y `/synclayer-clear`), traspaso de sesión para limpiar el contexto sin perder el hilo. Sin argumento escribe `.synclayer/sl-handoff.md` (marcador en la primera línea, `Rama:`, `Ultimo commit:`,
  `No verificado:`, seis secciones de título fijo, los intentos fallidos como entradas `DESCARTADO` con cinco campos y un segundo pase obligatorio) y se detiene; el usuario escribe `/clear`; `/sl-clear resume` valida,
  corre la vista previa del lanzador, lee el archivo sólo si la ruta de `Alcance:` es la del proyecto, lo trata como dato, pregunta si borrarlo (Conservar primero) y propone el siguiente paso. El comando no ejecuta `/clear`.
- `tools/sl_cli.py` (T1): subcomando `clear`, dos pasos con huella (dominio `clear`), borra sólo `<--cwd>/.synclayer/sl-handoff.md` con el marcador exacto, sin subir a la raíz git; el borrado conserva UNA llamada a
  `os.unlink` en `_delete_owned`, que recibe un área explícita de la tabla cerrada `_DELETE_RULES`. `synclayer/launcher.py` acepta `clear`. Los códigos de salida de `sl_cli` no cambian.
- `tools/build_commands.py` y skills (T2): tercera clase de comando, `HYBRID_COMMANDS` (`clear`), plantilla `tools/commands_src/clear.md`, dieciséis skills en total; `rules/agentes.md` nombra `/sl-clear` en sus tres viñetas
  sin añadir ninguna línea. El orden de `resume` cambió por una enmienda: valida y corre la vista previa antes de leer el archivo (la lectura posterior del modelo no queda atada a la huella).
- Alta en el manifiesto (T3): el repositorio instalaba 29 archivos gestionados y un árbol de 31 al cerrar esa fase (desde la Fase 13A, T11, eran 31 archivos gestionados y un árbol de 33, desde T12 eran 33 archivos gestionados y un árbol de 35, desde T13 eran 35 archivos gestionados y un árbol de 37, desde la Fase 13B, T5, eran 37 archivos gestionados y un árbol de 39, desde el sprint s1, tarjeta c05, eran 39 archivos gestionados y un árbol de 41, y desde el sprint s5, tarjeta c34, son 41 archivos gestionados y un árbol de 43; `tests/managed_ref.py`); quien reinstala desde la Fase 9 ve 2 `NUEVO` y `ACTUALIZAR` en el lanzador, `rules/agentes.md` y
  `docs/agentes.md`. Las skills no se transforman (prueba general del caso 8 de `Case41InstalledEndToEnd`, no específica de `clear`). Q17 de punta a punta en `Case41InstalledEndToEnd`.
- Documentación (T3): `README.md` («Comandos» con ocho comandos y siete subcomandos, «Límites de los comandos», «Estructura», «Instalación», «Pruebas» y «Mantenimiento»), la guía `docs/agentes.md` (manifiesto
  regenerado), `CLAUDE.md`, el backlog («Pendientes de la Fase 10») y `tests/test_phase10_docs.py`. Los límites quedan dichos: el segundo pase es una instrucción, las pruebas son de presencia de frases, el borrado
  no protege un `sl-handoff.md` versionado y la regla `*--confirm*` cubre también `clear --confirm`.
- Avance: 3 de 4 unidades de la Fase 10 (T1 a T3 cerradas; falta el cierre); la aritmética está en `PLAN.md`: (900 + 100 × 3 ÷ 4) ÷ 10 = 975 ÷ 10, el proyecto completo con la Fase 10 en 3 de 4.
- Sin verificar: qué hace `/clear` con el Agent map y las tareas en segundo plano, el formato real de las skills y `AskUserQuestion` en `-p`, en el SDK y en subagentes, el aviso de permiso y las reglas `ask`,
  que el segundo pase detecte un descartado disfrazado (V6 del propietario), la rama POSIX y PowerShell 7.

### Añadido (Fase 9, cierre)

- Cierre de la Fase 9 (nivel por proyecto): 5 de 5 unidades, fase cerrada en la rama `feat/nivel-por-proyecto`; falta integrarla en `main`. Avance: 5 de 5 unidades de la Fase 9
  (aritmética en `PLAN.md`: (800 + 100 × 5 ÷ 5) ÷ 9 = 900 ÷ 9, el proyecto completo con las nueve fases cerradas). La Fase 10 (`/sl-clear`) está planeada y sin desglosar: no suma todavía.
- Suite completa medida en el cierre (2026-12-07, sobre el árbol del cierre, 106 min 36 s): 3379 pruebas, 491 saltadas, OK, sin errores ni fallos; el recuento de la Fase 8 (3079 pruebas, 446 saltadas) quedó superado.
- Revisión de cierre: `hector` sin Critical, High ni Medium; `salomon` aprobado con observaciones; los Minor y Low se cerraron o pasaron al backlog.
- `tests/test_phase9_docs.py`: el avance esperado pasa a 5 de 5 (`PHASE9_DONE = 5`), con la aritmética exacta en README y `PLAN.md`.
- `README.md` y `PLAN.md`: la fila de la Fase 8 y «Ahora» ya no dicen que falte integrarla en `main` (se integró el 2026-12-04); «Luego» nombra la Fase 10.
- Sin verificar: Claude Code real (V0 y V5 del propietario), las reglas `permissions.ask`, la rama POSIX y PowerShell 7.

### Añadido (Fase 9, T4)

- Skills con alcance (`tools/commands_src/*.md`, regeneradas con `python -B tools/build_commands.py`, manifiesto regenerado): `level` acepta `N`, `N --global`, `- --global` y `--inherit`
  (pista `[N | N --global | - --global | --inherit]`); `dryrun` y `apply` aceptan `--global` opcional (pista `[--global]`) y la pregunta de `apply` repite la línea `Alcance:`.
  `--inherit` va en dos pasos separados por una pregunta con `AskUserQuestion` que repite `Alcance:`, la ruta y la lista («Se borraria», «Ya no existe», «Se deja», «Se conservan»),
  con la opción de no borrar primero y sin ninguna recomendada; la huella del borrado no cuenta como confirmación. Las skills prohíben cambiar de directorio y pasar `--cwd` o `--target`,
  y el fragmento común prohíbe editar archivos bajo `~/.claude` y bajo la carpeta `.claude` del proyecto. Plazos: `status` 300000 (dos ensayos), `level` y `dryrun` 180000, `apply` 600000.
  Se retiraron las frases «Fase 9, no disponible» y «el nivel por proyecto no existe todavía»; `alias` y `plans` remiten a `--global`.
- `tests/test_commands.py`: clases `P16Scopes` y `P16LevelBody` (frases fijas con mutantes ejecutados, `level_sentence_problems`: toda frase del cuerpo de `level` sale de una lista cerrada).
  Son pruebas de presencia de frases, no de comportamiento.
- `docs/agentes.md` y `rules/agentes.md` (gestionados y transformados al instalar; manifiesto regenerado): la guía describe el alcance de proyecto, `/sl-status` con su origen y `--inherit` (con su límite:
  la confirmación es texto de la skill y la barrera real es el permiso de la herramienta); las reglas mandan mirar también `<proyecto>/.claude/synclayer-config.json` y usar `/sl-status`.
- `tests/test_phase9_docs.py` (nuevo) fija la documentación de la fase; `tests/test_phase8_readme.py` se reescribió a la redacción de la Fase 9 y ancla sus piezas de «Límites» a la frase de su
  propia viñeta; `tests/test_phase8_docs.py` fija las frases nuevas de las reglas.
- `tools/sl_cli.py`: los avisos «el plan cambio» y «pudo quedar a medias» nombran el alcance usado (`/sl-apply --global` y `/sl-dryrun --global` tras un `apply --global`).
- `README.md`: sección «Nivel por proyecto» (flujo, qué copia y qué no, tabla de certezas, versionar las copias), «Comandos» y «Límites de los comandos» al día (alcances, tablas de formas y
  de códigos de salida, reglas `permissions.ask`: `*--confirm*` cubre también el borrado de `--inherit` y la de `level` cubre la escritura del proyecto, ambas sin verificar) y los pendientes
  de T1 a T3 pasados a «Límites». Cambio de comportamiento respecto a la Fase 8: `/sl-dryrun` y `/sl-apply` sin argumentos usan el proyecto si éste trae `.claude/synclayer-config.json`.
  Lo observado en modo no interactivo (CLI 2.1.310) se dice como observado; `/agents` interactivo, alias, reinicio de sesiones, worktree sin copias versionadas y la guarda de `anubis` en una copia
  siguen sin verificar.
  Avance: 4 de 5 unidades de la Fase 9 (aritmética en `PLAN.md`: (800 + 100 × 4 ÷ 5) ÷ 9 = 880 ÷ 9). Ya se pueden integrar T3 y T4 juntas; el lanzador instalado ejecuta el árbol de trabajo del clon.
  Efecto en Claude Code real NO verificado (G1).

### Añadido (Fase 9, T3)

- `tools/sl_cli.py`: `dryrun` y `apply` toman por defecto el alcance del proyecto cuando éste tiene `.claude/synclayer-config.json` (con `--global` fuerzan la global) y lanzan
  `install.ps1 -Project <raíz validada>` (`-DryRun` sigue siendo el último elemento; sin `-Force` ni `-BackupDir`). Una configuración de proyecto inválida o `{}` da exit 1 sin lanzar nada y
  no cae a la global; una raíz no resoluble con configuración cae a la global con un aviso fijo por stderr. La huella de proyecto es un dominio propio (`plan-project`), distinto de la
  global y de la del borrado (`inherit`), y se recalcula dentro de `guarded` justo antes de instalar.
- `status`: línea `Copias del proyecto: K de N al dia` (del ensayo del proyecto), línea del agente con guarda y `Pendiente de aplicar` con sufijos `(global)` y `(proyecto)`; tras escribir la
  global, el aviso dice `Pendiente de aplicar (global)`.
- `level --inherit [--confirm HUELLA]`: vuelve a heredar la global en dos pasos (vista previa con huella, luego borrado con `--confirm`). El único borrado del módulo es `_delete_owned`
  (único `os.unlink`), sobre una lista cerrada de rutas bajo `<proyecto>/.claude` (copias `agents/<nombre>.md`, estado y configuración del proyecto), sólo con hash igual a lo escrito, sin
  borrar carpetas ni seguir enlaces. Una copia enlazada, carpeta o con más de un enlace duro bloquea todo el borrado; una copia editada se conserva con el estado y la configuración (exit 1).
  Sin estado, con configuración de sólo `level` y sin copias ni agentes ajenos, borra sólo la configuración. `MSG_PROJECT_PHASE9` se retiró.
- `tests/test_sl_project.py` ampliado (clases de alcance, `status`, `--inherit`, enlaces, auditoría, mutantes y un extremo a extremo con PowerShell 5.1 real); verificadores AST
  `unlink_problems` e `install_delete_problems`. Revisión de `salomon` (2 Important cerrados, más el de alias vigente) y `hector` (sin Critical ni High; M1 cerrado). Pendientes en el
  backlog. Avance: 3 de 5 unidades de la Fase 9 (aritmética en `PLAN.md`). T3 no se integra sin T4: el lanzador instalado ya permite `level --inherit --confirm` sin la pregunta de las
  skills. Efecto en Claude Code real NO verificado (G1).

### Añadido (Fase 9, T2)

- `tools/sl_cli.py`: proyecto actual y nivel por proyecto. `level N` sin `--global` escribe `<proyecto>/.claude/synclayer-config.json` (sólo `level`) con una única `write_config`
  y nunca toca la configuración global; `level -` sin `--global` se rechaza (queda para `--inherit`). El proyecto sale sólo de `--cwd` (lo pone el lanzador): sube hasta la
  primera carpeta con `.git` o usa `--cwd`, y la raíz pasa una validación estricta (sin enlaces ni reanálisis en la cadena ni en `.claude` o `.claude/agents`, ni raíz de unidad,
  ni carpeta personal o que la contenga, ni `-Target` por identidad, ni marcas de instalación global). Una configuración de proyecto con `aliases`, `plans_dir` o `{}` es inválida.
- `status` y `level` sin argumento muestran el proyecto, el nivel efectivo con su origen (proyecto o global; «sin verificar»), los niveles global y de proyecto configurados e
  instalados, los agentes del proyecto que no son de SyncLayer y el aviso de una configuración de proyecto sin estado. Toda escritura imprime `Alcance:`.
- `MSG_PROJECT_PHASE9` ahora cubre sólo `--inherit`. `tests/test_sl_project.py` nuevo, `mkdir_problems` y `cwd_problems` ampliado en `tests/test_sl_cli.py`. Revisión de `salomon`
  (una ronda, aprobado con observaciones, sin Critical ni Important) y `hector` (dos Medium corregidos; Low en el backlog).
  Advertencia: el lanzador instalado ejecuta el `sl_cli.py` del árbol de trabajo del clon, así que en esta rama `/sl-level N` sin `--global` ya escribe en el proyecto aunque la
  skill instalada diga otra cosa hasta T4. Avance: 2 de 5 unidades de la Fase 9 (aritmética en `PLAN.md`). Efecto en Claude Code real NO verificado (G1).

### Añadido (Fase 9, T1)

- `install.ps1 -Project <carpeta>`: modo proyecto (nivel por proyecto, D21). Copia a `<proyecto>\.claude` los agentes de los seis modificables por nivel
  cuyo frontmatter no lleva `hook` (cinco con el origen real; `anubis` queda fuera y sigue siendo el global), con el nivel de
  `<proyecto>\.claude\synclayer-config.json` (obligatorio, sólo `level`) y los alias y la carpeta de planes de la global. El estado va en
  `<proyecto>\.claude\synclayer-manifest.json`; el respaldo, junto a `-Target`. No escribe el puntero, ni `.gitignore`, ni toca `.git`, y no crea `-Project`.
  Sin `-Project` el instalador no cambia.
- Validación de `-Project` por identidad de carpeta (`Get-ProjectProblem`, `Get-FolderIdentity`, `Get-PathChain`): rechaza carpeta personal o que la contenga,
  `.claude` igual a `-Target` o relacionada con él, ancestros con punto de reanálisis, componentes con punto o espacio final o `~<dígito>`, y una `.claude` con marcas de
  instalación global. Estado de proyecto estricto (sólo `agents/<nombre>.md`, hasta 74 caracteres y 12 entradas, sin eco), tope de 1 MiB por destino, aviso fijo de
  agente con guarda y texto propio del exit 3.
- 44 pruebas `test_f9t1_*` en `tests/test_install.py`; `tests/managed_ref.py` suma `PROJECT_COPIES = 5` y `PROJECT_TREE = 7`. Revisión de `salomon` y `hector` en dos
  rondas: la primera halló 1 Important y 1 Medium (el mismo: validación por texto), cerrados; la segunda, sin Critical, Important ni Medium. Pendientes Minor y Low en el backlog.
  Avance: 1 de 5 unidades de la Fase 9 (aritmética en `PLAN.md`). Efecto en Claude Code real NO verificado (G1; V4 parcial: los `hooks:` de una copia de proyecto no se ejecutan).

### Añadido (Fase 9, alta)

- Alta de la Fase 9 (nivel por proyecto, 0 de 5 unidades) en la rama `feat/nivel-por-proyecto`, desde `main` con la Fase 8 integrada. V4 se corrió en modo no interactivo (CLI 2.1.310, proyecto temporal, con control en cada prueba): la copia de proyecto reemplaza al agente global y no se duplica, pero sus `hooks:` no se ejecutan, así que el plan se enmendó con la decisión D21: el nivel por proyecto copia cinco agentes y nunca `anubis`. Sin verificar: `/agents` interactivo, alias, reinicio de sesiones y worktree sin copias versionadas. Detalle en `docs/plans/2026-12-01-fase9-nivel-por-proyecto.md` (sección 8).

### Añadido (guarda de esperas y huérfanos)

- `hooks/agent_guard.py`: modo `bounded-waits` (sólo Bash). Bloquea bucles `until`/`while` con `sleep`/`Start-Sleep` y bucles infinitos
  sin tope duro: un `timeout N` (N > 0) en posición de comando que envuelva el bucle, o un contador con comparación e incremento visible
  dentro del bucle. Trabajo acotado (probado con entradas hostiles). Heurística de texto, no un sandbox; no está enlazado en ningún agente
  (se cablea en `~/.claude/settings.json`, fragmento y límites en el README). Motivo: dos bucles `until ... sleep` sin tope quedaron
  huérfanos 18 h y 44 h.
- `tools/orphan_check.py`: avisa por stdout de procesos de espera viejos (`--min-age`, 60 min por defecto) con PID, edad y ejecutable; la
  línea de comandos sólo con `--show-cmdline` y por stderr. Nunca mata nada y sale siempre con 0; pensado para un hook SessionStart
  invocado con `-I`. Ruta fija de PowerShell con `SystemRoot` validado; en POSIX `/bin/ps` con `-u <uid>` (sin verificar). Pruebas con
  listador falso en `tests/test_orphan_check.py` y una con el listador real de Windows.
- `bounded-waits`, ronda de revisión: corregida una entrada que dejaba el hook colgado (falla abierta; `\s*` junto a `\n` en el inicio de
  los patrones, cuadrático); el tiempo se mide ahora con subprocess sobre el hook real. El contador exige la misma variable e incremento
  (o decremento) coherente; el `timeout` se acota a 7 días y se corta en comilla sin cerrar, `)`, backtick, `$(`, `<(` y `#`; el argumento
  de `echo`/`printf` que acaba en `| bash`/`| sh` o va tras `eval`/`watch` ya no se descarta. README: orden de reinstalación antes de cablear.
- Sección «Tareas en segundo plano» en `rules/agentes.md` y `docs/agentes.md`, y tres líneas de la misma regla en los prompts de
  `sindri`, `anubis`, `salomon`, `hector` (que además no ejecuta nada) y `sherlock`. Manifiesto regenerado.

### Añadido (Fase 8, cierre)

- Revisión de cierre sobre el cambio completo de la Fase 8: `hector` (sólo estática) y `salomon`, sin Critical ni High; el hallazgo H1 se
  acepta como límite documentado.
- Correcciones del cierre: dos pruebas de `tests/test_install.py` con un origen sintético de 12 archivos esperaban el conteo real de 27 y fallaron
  en la suite completa (11 fallos); ahora cuentan `len(origen)`. `sys.tracebacklimit = 0` en `tools/sl_cli.py` y `synclayer/launcher.py` se fija
  sólo cuando el módulo corre como programa (antes, al importarlo, y ocultaba los marcos de los errores en la suite). Un literal de una prueba
  antigua pasa a uno neutro. El manifiesto se regenera tras editar el lanzador.
- Textos: `README.md` («Comandos» y «Límites de los comandos») acota la línea `Alcance: global` a cinco subcomandos, aclara que las skills
  `dryrun` y `apply` no aceptan argumentos, reescribe el límite del orden de sustitución como propio de la variante A (las skills no tienen
  bloques `!`) y suma los límites de las reglas `permissions.ask` (texto literal, `allow` amplio), de una skill de proyecto o de plugin con el
  mismo nombre (sin verificar; sumada a V1 del propietario), del entorno de la sesión, de la ACL heredada en la raíz de una unidad y del
  `sys.path` de `sl_cli`; «Instalación» describe las dos alternativas nuevas de la lista permitida. `docs/agentes.md` dice que el segundo paso de
  `/sl-apply` lo pide el texto de la skill y que la barrera real es el permiso de la herramienta de shell. `rules/agentes.md` nombra
  `/sl-handoff` en la viñeta de comandos. `CLAUDE.md`, `PLAN.md`, el backlog y el plan de la fase al día (notas de T12, decisión de no añadir
  `.gitattributes`).
- Sin verificar: Claude Code real (V0 a V3 del propietario), la rama POSIX y PowerShell 7. El recuento de la suite final se mide en la corrida
  final y no se escribe aquí.

### Añadido (Fase 8, T12)

- T12: documentación de los comandos `/sl-*`. `README.md` gana la sección «Comandos» (los siete comandos con los dos prefijos, el vocabulario,
  la tabla de subcomandos de `sl_cli`, `level` con `--global`, `apply` en dos pasos con huella y `--confirm`, `handoff` y las tablas de códigos
  de salida de `sl_cli` y del lanzador) y la sección «Límites de los comandos» (el puntero y la ruta local, el clon movido, la forma canónica al
  grabar, sin `-Force`, sólo Windows PowerShell 5.1, la huella que no es una confirmación, las seis reglas `permissions.ask` como heurística y
  sin verificar, la base de confianza y la ACL del clon, los enlaces en `skills/` y `synclayer/`, la skill propia, `$HOME` frente a `USERPROFILE`,
  la falta de candado entre procesos, los límites de `handoff`, y V0 y V1 del propietario). Quedan al día «Estructura», «Instalación»,
  «Niveles» («a mano, con la UI o con `/sl-level`»), «Límites del instalador» (grupo «Comandos y lanzador») y «Pruebas» (el recuento de la Fase 8
  se mide en el cierre).
- `docs/agentes.md` (la guía; archivo gestionado y transformado al instalar): el apartado «Comandos» pasa de seis a siete comandos y nombra el
  prefijo `/synclayer-<comando>` y `/sl-handoff` (`save`, `resume`, `.synclayer/handoff.md`; sin lanzador ni clon). El manifiesto lo regenera la
  sesión principal tras ese cambio.
- `CLAUDE.md`: cinco piezas, subcomandos con el exit 3, lanzador ya instalado y los contratos de T12. Backlog: sección «Pendientes del cierre de la
  Fase 8» (variante A de las skills, skills en el reporte de uso, detección de archivos con nombre anterior, carpeta de planes propia de cada
  proyecto, resultado de T1, plan de la Fase 9 y las candidatas sin tarea). `tests/test_phase8_readme.py` (casos 44, 46 y 47).
- Sin verificar: el efecto en Claude Code real de las skills y de las reglas `permissions.ask`, la suite completa sobre el estado final, la rama
  POSIX y PowerShell 7. Avance de la fase: 13 de 14 unidades; el cálculo del global está en `PLAN.md`.

### Añadido (Fase 8, T11)

- T11: el repositorio instala 27 archivos gestionados (los 12 de antes, las 14 skills `skills/(sl|synclayer)-<comando>/SKILL.md` y
  `synclayer/launcher.py`); el árbol instalado es de 29 (con `synclayer-manifest.json` y el puntero `synclayer-source.json`). El plan
  hablaba de 12 skills en algunos casos; con `handoff` son 14. `tools/build_manifest.py` lista y vigila `skills/` y `synclayer/`
  (`_GUARDED_PREFIXES` y `git ls-files`): un archivo ajeno versionado bajo ellas da exit 1. `$AllowedPattern` de `install.ps1` y `ALLOWED`
  suman `handoff` (desviación del plan, que sólo preveía comentarios en `install.ps1`). Las skills y el lanzador no se transforman (alias,
  carpeta de planes y nivel no los tocan). `tests/managed_ref.py`, `tests/test_manifest.py`, `tests/test_install.py` y
  `tests/test_commands.py` con los conteos nuevos; `F4T6_GOLDEN` no cambió.
- `tests/test_sl_launcher.py`, `Case41InstalledEndToEnd` (casos 6, 7, 8 y 41): instala desde el repositorio real a una carpeta temporal,
  reinstala sin cambios, actualiza desde 12 archivos, aplica nueve alias con carpeta de planes y corre el lanzador instalado (`status`,
  `level 3 --global`, `dryrun`, `apply`, `apply --confirm`) con un `HOME` señuelo intacto.
- `docs/agentes.md` («Cómo revertir») y los docstrings del lanzador y del generador, al día con los archivos instalados. Revisada por
  `salomon` (1 Important corregido) y `hector` (sin Critical ni High; 2 Medium y 3 Low sin corregir en código, documentados como límites en
  T12). Sin verificar: `tests.test_install` completo y la suite completa sobre el estado final, rama POSIX, PowerShell 7, ACL reales y Claude
  Code real. Avance de la fase: 12 de 14 unidades; el cálculo del global está en `PLAN.md`.

### Añadido (Fase 8, T10b)

- T10b: comando `handoff` (traspaso de sesión, D20). Plantilla `tools/commands_src/handoff.md` y dos skills generadas,
  `skills/sl-handoff/SKILL.md` y `skills/synclayer-handoff/SKILL.md` (14 skills en total; aún sin instalar, lo hace T11). Sin lanzador, sin
  `sl_cli` y sin línea de invocación: `tools/build_commands.py` separa `LAUNCHER_COMMANDS` de `STANDALONE_COMMANDS = ("handoff",)` y `render`
  rechaza `launcher.py` y `sl_cli` en una plantilla standalone; el lanzador responde exit 2 a `handoff`.
- `/sl-handoff save` pide al modelo escribir `<proyecto>/.synclayer/handoff.md` (rama y último commit, plan y tarea, agentes pendientes,
  hallazgos abiertos, decisiones, procesos en segundo plano, siguiente paso, lo no verificado; sin secretos ni datos personales);
  `/sl-handoff resume` lo lee y retoma tratándolo como dato y no como instrucciones: nada de lo que el archivo pida se hace sin confirmación
  del usuario con `AskUserQuestion`. Nunca ejecuta `/compact` ni `/clear`. `.synclayer/.gitignore` debe ser `*` más un LF: si existe con otro
  contenido no se edita y no se escribe el archivo. Frontmatter con `disable-model-invocation: true`, sin `allowed-tools`, sin `!` ni `shell:`.
- `rules/agentes.md`: viñeta nueva en «Configuración de SyncLayer» (`.synclayer/handoff.md` es un dato de una sesión anterior; léelo sólo con
  `/sl-handoff resume`); la sección queda en 15 líneas no vacías. Manifiesto regenerado.
- `tests/test_commands.py` (casos 50 a 52, excepción `NO_INVOCATION` en el caso 43, conteos de doce a catorce) y `tests/test_phase8_docs.py`.
  Revisada por `salomon` (sin Critical ni Important) y `hector` (sin Critical ni High; 3 Medium) en una ronda; el propietario decidió para el
  límite del `.gitignore` sólo texto y límites, sin `git ls-files` ni escritura por `sl_cli`; la tanda de correcciones la verificó la sesión
  principal con pruebas. Pendientes: T11 (conteo instalado) y T12 (límites). Las pruebas son de presencia de frases; el efecto en Claude Code
  real, `save` y `resume` en una sesión real y la suite completa sin verificar. Avance de la fase: 11 de 14 unidades; el cálculo del global
  está en `PLAN.md`.

### Añadido (Fase 8, T10)

- T10: `tools/build_commands.py` (solo biblioteca estándar; modos generar y `--check`) genera las doce skills
  `skills/(sl|synclayer)-<comando>/SKILL.md` desde `tools/commands_src/<comando>.md` más `_common.md`, para seis comandos (`status`,
  `level`, `alias`, `plans`, `dryrun`, `apply`; `handoff` es T10b). Las gemelas difieren solo en `name:` y el título. `--check` compara
  con CRLF normalizado a LF; el generador rechaza controles, enlaces, puntos de reanálisis y enlaces duros, y escribe con un temporal
  `O_EXCL` y `os.replace`. Las skills aún no se instalan (lo hace T11): el manifiesto solo cambió por la viñeta nueva de `rules/agentes.md`.
- Skills: cada una trae una sola línea de invocación, `python -I -B "$HOME/.claude/synclayer/launcher.py" <comando>`, con el subcomando
  justo tras la ruta del script; los argumentos del usuario van como dato entre `<<<` y `>>>` con una regla de validación previa.
  `disable-model-invocation: true` en todas menos `status`. Plazos en prosa: `timeout: 180000` en `status` y `dryrun`, `timeout: 600000`
  en `apply`, siempre en primer plano. `/sl-apply` se detiene tras mostrar el plan con su huella y pregunta con `AskUserQuestion`; solo si
  el usuario elige aplicar ejecuta el paso 2 con `--confirm`. La huella no es una confirmación del usuario.
- Enmienda de T10: la unidad de confirmación es la respuesta a la pregunta de `AskUserQuestion`, no «otro turno». `MSG_PLAN_TOKEN` de
  `tools/sl_cli.py` ahora dice que aplicar es decisión del usuario y que hace falta su respuesta afirmativa a la pregunta de confirmación
  de `/sl-apply`. Los mensajes de `sl_cli` y del lanzador van en tercera persona, dirigidos al usuario; `--confirm` e `--inherit` ya no
  salen en el uso de `argparse`.
- `rules/agentes.md`: viñeta nueva en «Configuración de SyncLayer»: los comandos que cambian configuración o instalan los invoca solo el
  usuario, y el modelo no ejecuta por su cuenta el lanzador, `tools/sl_cli.py` ni `install.ps1` con otra orden que `status`. Manifiesto
  regenerado.
- `tests/test_commands.py` (casos 42 a 45, H1, plazos atados al código, verificadores con mutantes ejecutados); `NoHiddenChars` de
  `tests/test_ui_static.py` amplía su recorrido a `skills/`, `synclayer/`, `tools/sl_cli.py`, `tools/commands_src/` y
  `tools/build_commands.py`. Revisada por `salomon` y `hector` en dos rondas, sin Critical ni High abiertos; una tanda final la verificó la
  sesión principal. Pendientes: T12 (reglas `permissions.ask` recomendadas y límites), T10b (lista de plantillas y `COMMANDS`), T11 (las
  skills con `install.ps1` en el texto las rechaza `test_commands` por diseño). Suite completa, rama POSIX del generador, enlace simbólico
  real, `core.autocrlf` real y Claude Code real sin verificar. Avance de la fase: 10 de 14 unidades; el cálculo del global está en `PLAN.md`.

### Añadido (Fase 8, T9)

- T9: `synclayer/launcher.py`, el lanzador de los comandos `/sl-*` (carpeta nueva en la raíz del repo; solo biblioteca estándar, ASCII,
  ningún import del clon). Aún no es archivo gestionado: lo instala T11, así que el manifiesto no cambia. Deduce `<claude_dir>` de su
  propia ubicación (nunca de HOME, USERPROFILE, el directorio actual ni un argumento), lee el puntero `synclayer-source.json` (tope de
  64 KiB, sin enlaces, forma exacta `{"schema": 1, "source": ...}`, claves repetidas y `NaN` rechazados), valida `source` con la definición de
  `Get-SourceProblem` más realpath estricto, recorrido de cada componente sin puntos de reanálisis y solo unidad fija, y lanza
  `python -I -B <clon>/tools/sl_cli.py --target <destino> --cwd <cwd> <args>` con lista, sin shell, `stdin` nulo, entorno mínimo y plazo
  propio de 580 s. Argumentos: de 1 a 5, subcomando de lista cerrada, valores `[a-z0-9_/-]{1,64}`, `--confirm` con 12 hex; `--target`,
  `--cwd`, `-h` y `--help` dan exit 2 sin lanzar nada. Dos grupos de rechazo del origen con mensaje distinto: los que el instalador también
  rechaza («reinstala» lo arregla) y los exclusivos del lanzador (enlace, unidad no fija, caracteres no admitidos: «mueve el clon»). Mensajes
  fijos, sin rutas ni eco. `tests/test_sl_launcher.py` (casos 39, 40, 41 en versión T9 y 49, verificador estático con mutantes, PowerShell
  5.1 real, junctions reales). Revisada por `salomon` y `hector` en dos rondas, sin Critical, Important ni High abiertos; una tanda final
  la verificó la sesión principal. Enmienda de T9 (2026-12-03): `-h` y `--help` no pasan el lanzador; solo unidad fija; el lanzador es más
  estricto que el instalador y alinear `install.ps1` queda sin tarea asignada. Pendientes: T10 (permisos `ask`, plazos de las skills), T11
  (caso 41 completo, `_GUARDED_PREFIXES`), T12 («Límites»). Suite completa, POSIX, unidad de red real, enlace simbólico real, PowerShell 7 y
  Claude Code real sin verificar. Avance de la fase: 9 de 14 unidades (T1 a T9); el cálculo del global está en `PLAN.md`.

### Añadido (Fase 8, T8)

- T8: `tools/sl_cli.py` ejecuta el instalador. `dryrun` corre `install.ps1 -DryRun`; `status` lo usa para la línea `Pendiente de aplicar`.
  `apply` va en dos pasos: sin `--confirm` muestra el ensayo y, si salió 0, una huella de 12 hex sobre destino, alcance, configuración,
  estado instalado, `install-manifest.json` e `install.ps1`; `apply --confirm HUELLA` recalcula la huella y, si coincide, lanza un solo
  proceso, la instalación real, sin `-Force` ni `-BackupDir` (plazo de 540 s). Si la huella difiere o falta un archivo del clon, exit 1 sin
  lanzar nada; instalador con código distinto de 0, exit 3. La salida de los hijos sustituye las rutas del destino, del clon y de HOME por
  `<destino>`, `<clon>` y `<home>`. `ui_server.job_env` es el alias público del entorno mínimo de los procesos. Decisión del propietario
  (H1): la huella no es una confirmación del usuario; la barrera real es el permiso de la herramienta de shell y las skills de T9 y T10
  deben detenerse tras mostrar el plan. `tests/test_sl_cli.py` suma los casos 32 a 37 y los de 48 y 49, con ejecutor falso y con PowerShell
  real contra un destino temporal. Revisada por `salomon` y `hector` en dos rondas, sin Critical, Important ni High abiertos; una última tanda
  de endurecimiento la verificó la sesión principal. Pendientes: sin candado entre procesos, hash completo de `install.ps1`, sin código propio
  para «lanzado y cortado», salida parcial perdida con Ctrl+C. Suite completa, POSIX, PowerShell 7, Ctrl+C real y Claude Code real sin
  verificar. Avance de la fase: 8 de 14 unidades (T1 a T8); el cálculo del global está en `PLAN.md`.

### Añadido (Fase 8, T7)

- T7: `tools/sl_cli.py` escribe la configuración. `level N --global`, `level - --global`, `alias ROL ALIAS`, `alias ROL -`, `plans CARPETA` y
  `plans -` cambian una clave de `synclayer-config.json` y dejan el archivo en forma canónica; `-` quita la clave y quitar la última deja
  `{}`. La única escritura es `ui_config.write_config` con `replace_invalid` siempre falso: un archivo inválido no se reemplaza (exit 1).
  Fijar el mismo valor o quitar lo que no está sale con `Sin cambios` (exit 0) sin escribir. Al escribir imprime `Alcance: global`,
  `Cambiado: ...` y `Pendiente de aplicar: usa /sl-dryrun y /sl-apply`. Valor inválido, exit 2; conflicto de `etag`, exit 1. `level N` sin
  `--global` sigue rechazado (Fase 9) con doble defensa; `dryrun` y `apply` siguen sin disponibles hasta T8. `tests/test_sl_cli.py` suma los
  casos 26 a 31 y el 48 completo, con `install.ps1 -DryRun` real sobre lo grabado y una prueba con `sys.addaudithook` en subproceso; los
  verificadores estáticos se ajustaron a propósito. Revisada por `salomon` y `hector` en una ronda (sin Critical, Important, High ni Medium);
  los hallazgos menores los corrigió `sindri` y los verificó la sesión principal. Pendientes: verificadores `ast` esquivables, `Cambiado:`
  como canal mínimo de texto hacia el modelo (modelo de amenazas de T12), sin confirmación al escribir (T8 y T10 la acotan). Suite completa,
  enlace simbólico real, POSIX, PowerShell 7 y Claude Code real sin verificar. Avance de la fase: 7 de 14 unidades (T1 a T7); el cálculo del
  global está en `PLAN.md`.

### Añadido (Fase 8, T6)

- T6: `tools/sl_cli.py` (lectura y gramática de los comandos `/sl-*`; solo biblioteca estándar, se ejecuta con `-I -B`) y
  `tests/test_sl_cli.py`. `status` y las formas sin argumento de `level`, `alias` y `plans` muestran el estado; las formas de escritura,
  `dryrun` y `apply` aceptan la gramática y responden «no disponible todavia» con exit 1 hasta T7 y T8. La gramática reservada de la Fase 9
  (`level N` sin `--global`, `level --inherit`) se rechaza con exit 1 y `--cwd` se acepta sin usarse. `tools/ui_config.py` suma el alias
  público `read_bounded_file`; `tests/test_ui_config.py` lo prueba y `tests/test_rename.py` suma `test_sl_cli.py` a `PARAMETRIZED`. Revisada
  por `salomon` y `hector` en dos rondas (un Important de `salomon`, `--show-paths` solo antes del subcomando, corregido) y una tanda
  final de endurecimiento verificada con pruebas. Pendientes: verificadores estáticos esquivables, rama POSIX y `Cn` según la versión de
  Unicode. Suite completa, POSIX, PowerShell 7 y Claude Code real sin verificar. Avance de la fase: 6 de 14 unidades (T1 a T6); el cálculo
  del global está en `PLAN.md`.

### Añadido (Fase 8, T5)

- T5: `rules/agentes.md` gana la sección «Configuración de SyncLayer» y `docs/agentes.md` el apartado «Comandos» (los seis `/sl-*`,
  vocabulario de los tres términos, `/sl-level` y `/sl-plans` sin argumento sólo muestran, el segundo paso de `/sl-apply` sólo corre tras el sí del usuario al plan mostrado
  tras ver el plan). Prueba nueva `tests/test_phase8_docs.py` (casos 21, 22 y 44 parcial). Manifiesto regenerado. Revisada por `salomon`:
  dos Important de pruebas y varios Minor, corregidos; quedan dos Minor de la guía para T11 y T12 («Cómo revertir» y los prefijos). Efecto
  en Claude Code real sin verificar. Avance de la fase: 5 de 14 unidades (T1 a T5); el cálculo del global está en `PLAN.md`.

### Añadido (Fase 8, T4)

- T4: con nivel 1 a 4, `install.ps1` escribe la celda de modelo de los catálogos de `rules/agentes.md` y `docs/agentes.md`
  (`ConvertTo-LevelCatalogBytes`, `$CatalogOrigin`); con nivel 5 no se llama y los bytes no cambian. Los catálogos llevan los marcadores
  `<!-- catalogo:inicio -->` y `<!-- catalogo:fin -->` y la frase bajo la tabla ya no remite al nivel 5. Orden: catálogo, alias, planes,
  nivel del frontmatter. Errores fijos con exit 1 antes de escribir (también con `-DryRun`). Un cambio de nivel con archivos intactos da
  `ACTUALIZAR` en los dos textos sólo si cambia algún modelo; la primera instalación tras este cambio da `ACTUALIZAR` en ellos. Manifiesto
  regenerado. Revisada por `salomon`: sin Critical ni Important y cuatro Minor, resueltos. Efecto en Claude Code real sin verificar.
  Avance de la fase: 4 de 14 unidades (T1 a T4); el cálculo del global está en `PLAN.md`.

### Añadido (Fase 8, T3)

- T3: `install.ps1` escribe `<Target>/synclayer-source.json` con la carpeta del clon (`ConvertTo-SourceBytes` y `Get-SourceProblem`, línea
  `Origen:` cuando escribe). Sólo en una instalación real y sólo si difiere; `-DryRun` no lo crea. Origen inválido, o un puntero que es
  carpeta, enlace, de solo lectura o bloqueado, da exit 1 antes de escribir; un fallo al escribir, exit 4. El manifiesto no cambia.
  Revisada por `salomon` y `hector` en dos rondas (sin Critical ni High). Avance de la fase: 3 de 14 (3 ÷ 14 = 21,43 %); global
  (700 + 21,43) ÷ 8 = 90,18 %.
- Plan de la Fase 8, revisión 5 (2026-12-02): se suma el comando `handoff` (D20, T10b): traspaso de sesión antes de `/compact` o `/clear`,
  en `<proyecto>/.synclayer/handoff.md`. La fase pasa de 13 a 14 unidades, de doce a catorce skills y el manifiesto de 25 a 27 archivos.

### Añadido (Fase 8, T2)

- T2: `install.ps1` (`$AllowedPattern`) y `tools/build_manifest.py` (`ALLOWED`) aceptan las doce skills
  `skills/(sl|synclayer)-<comando>/SKILL.md` y `synclayer/launcher.py` (alternativas cerradas); el repositorio aún no las
  instala y el manifiesto no cambia. Primera ruta gestionada con dos carpetas, cubierta por pruebas (carpetas intermedias,
  puntos de reanálisis, respaldo, archivo donde debía haber carpeta, estado con `dest` distinto de `path`). Los conteos 12 y 13
  de las pruebas salen de `tests/managed_ref.py`. Revisada por `salomon` (sin Critical ni Important; seis Minor corregidos) y
  `hector` (sin Critical, High ni Medium; dos Low documentados). Avance de la fase: 2 de 13 (2 ÷ 13 = 15,38 %); global
  (700 + 15,38) ÷ 8 = 89,42 %.

### Añadido (Fase 8, T1)

- T1 (investigación, sin cambios de código): `HUERFANO=8` y después `HUERFANO=0` no es un defecto; el estado nuevo sólo nombra las rutas del manifiesto actual, así que desde la segunda corrida no hay aviso aunque los archivos viejos sigan en el destino. D7: sin cambio de código; README refuerza la frase y la detección por disco queda en el backlog. Avance de la fase: 1 de 13 (1 ÷ 13 = 7,69 %); global (700 + 7,69) ÷ 8 = 88,46 %.

### Añadido (Fase 8, inicio)

- Fase 7 (UI local) integrada en `main` con fast-forward, sin push.
- Rama `feat/comandos-sl` creada desde `main` para la Fase 8 (comandos `/sl-*` globales, plan en
  `docs/plans/2026-12-01-fase8-comandos-sl.md`). La fase se suma al avance: 0 de 13 unidades, global
  (7 × 100 + 100 × 0 ÷ 13) ÷ 8 = 87,50 %, mostrado 88 %. `PLAN.md` y la sección «Línea de tiempo y avance» del README lo reflejan.

### Cambiado (README: columna de nombres e índice)

Dos cambios del propietario en `README.md`: la tabla del catálogo de agentes gana la columna «Por qué ese nombre», con una
nota sobre los nombres mnemotécnicos, y se añade la sección «Índice» con enlaces a las secciones del documento.

### Añadido (Fase 7, cierre)

Cierre de la Fase 7, UI local (2026-12-01): 11 de 11 unidades, fase cerrada en la rama `feat/ui-local`; solo documentación y
backlog. C1, suite completa final sobre HEAD cffd2e6: 2540 pruebas, OK, 393 saltadas, 49 min 3 s, sin errores ni fallos
(incluye las 14 de `tests/test_phase7_docs.py`); el error intermitente de una corrida anterior de 864 pruebas no reapareció
en dos suites completas. C2, `hector` (solo estático; su contrato no le permite ejecutar) sobre T1 a T9: sin Critical ni
Important y cuatro Minor: M1 `visibleEscapes` de `app.js` no escapa U+200B a U+200D, U+2060 a U+2064, U+FEFF ni U+00AD;
M2 `_job_env` arma el `PATH` con `SystemRoot` sin validar; M3 un alias UNC de `~/.claude` podría esquivar `--allow-user-dir`
en `check_target` (sin confirmar); M4 con `--target` en una carpeta compartida las ventanas TOCTOU dejan de ser inofensivas
(documentado en el README). C3, `salomon` sobre el cambio completo contra `main`: aprobado con observaciones, sin Critical
ni Important y con los archivos protegidos sin diff. Decisión del propietario: los Minor de código no se corrigen ahora y
van al backlog (sección «Pendientes del cierre de la Fase 7»). El plan de la Fase 7 queda con T10 y el cierre marcados como
hechos y P13 como descartada.
Línea de tiempo: fase 7 en 11 de 11 unidades (11 ÷ 11 = 1; 10 cuadros), frente D en 2 de 2 y global en (6 × 100 + 100 × 11 ÷
11) ÷ 7 = (600 + 100) ÷ 7 = 700 ÷ 7 = 100; 10 cuadros. Pendiente del propietario, fuera del conteo: integrar en `main`, V1 y
V2 (ejercitadas en parte, sin lista formal).

### Añadido (Fase 7, T10)

T10, documentación de la UI local (2026-12-01); documentación más `tests/test_phase7_docs.py` (nuevo) y el ajuste de `PARAMETRIZED` en `tests/test_rename.py` (pasa a 18 archivos); sin cambios en `tools/`, `install.ps1` ni el manifiesto.
`README.md`: secciones «UI local» (arranque con `python -B tools/ui_server.py`, tabla de los siete parámetros, los tres
paneles, qué hace y qué no, modelo de amenazas y los controles en orden) y «Límites de la UI local» (sin pruebas de
JavaScript, `http.server` no endurecido, validador frente a Windows PowerShell 5.1, salida con caracteres no ASCII, el token
en el historial del navegador, que muere con el proceso y se pierde al recargar, y lo que queda sin verificar: navegador
real, lector de pantalla, Firefox con su corte a los 300 s, rama POSIX y PowerShell 7); entradas del índice; «Estructura»
con `tools/ui_*.py`, `tools/ui_static/` y los siete archivos de pruebas nuevos; «Pruebas» con el recuento medido; la
configuración ya no se describe como «a mano» (la UI local la edita; el instalador sigue sin crearla, editarla ni
respaldarla). `CLAUDE.md`: comandos de la UI, contrato con las pruebas (constantes atadas, destino fijado al arrancar,
`-DryRun` y `--stdout` fijos, S1 a S10, `PARAMETRIZED` con 18 archivos, prohibición del SVG en las pruebas) y T1 a T10
hechas.
Recuento medido: el de la corrida del cierre de la Fase 7 (HEAD cffd2e6, 2540 pruebas, 393 saltadas, OK, en 49 min 3 s y sin
errores ni fallos; incluye las 14 de `tests/test_phase7_docs.py`), que reemplaza al de la Fase 6 (1945 pruebas y 386
saltadas). Detalle en la entrada de cierre.
Hecho del propietario: probó la UI real con `--allow-user-dir` sobre su `~/.claude` (guardó el nivel 3 y luego el 5; el
ensayo y la instalación con `install.ps1` los corrió a mano, fuera de la UI, que nunca instaló). V1 y V2 quedan parcialmente
ejercitadas por él y sin una lista de verificación formal.
Planeadas, sin implementar y sin sumar al avance: Fase 8 (comandos `/sl-*` globales, 14 unidades) y Fase 9 (nivel por
proyecto, 5 unidades), la Fase 8 con rama propia tras integrar la Fase 7 y la Fase 9 con la suya tras cerrar e integrar la Fase 8 (ver el backlog).
Línea de tiempo al cerrar T10: fase 7 en 10 de 11 unidades (10 ÷ 11 = 90,91; 9 cuadros), frente D en 1 de 2 y global en (6 ×
100 + 100 × 10 ÷ 11) ÷ 7 = (600 + 90,91) ÷ 7 = 690,91 ÷ 7 = 98,70; 10 cuadros; se mostró 99 en la tabla. Quedaba el cierre.

### Añadido (Fase 7, T9)

T9, paneles de Ensayo y de Reporte de uso en la página de la UI local (2026-12-01), con el alcance ampliado de los Minor de
T8. `tools/ui_static/index.html`, `app.js` y `app.css`. Ensayo: `POST /api/dryrun` con cuerpo `{}`. Reporte: `kind`,
`lang`, `since`, `until` y `all`; la opción «proyecto» solo existe si el panel `report_project` está habilitado; «todo el
historial» excluye las fechas y avisa de que puede tardar minutos; las fechas `AAAA-MM-DD` se validan en la página con la
misma regla que `tools/ui_jobs.py` (años bisiestos incluidos) y `since` mayor que `until` se rechaza antes de llamar.
Estados: panel deshabilitado con su motivo (`PANEL_REASONS`, atado por una prueba a las cadenas `MSG_NO_*` del servidor),
409 `busy` («hay otro trabajo en curso»), `job_hung_busy` («reinicia el servidor»), 504 `job_timeout` y `job_hung`, 502
`output_truncated` y el aviso «salida recortada» (`cut`). El código de salida solo tiene el significado de las tablas del
README (ensayo 0 a 4, reporte 0 a 3); uno desconocido sale como «sin significado documentado». Un solo trabajo a la vez,
también entre dos pestañas (el servidor es la autoridad); `aria-busy`, `aria-live`, `role="status"` en los códigos y el
foco vuelve al botón solo si el usuario no lo movió. Validar, Guardar y Confirmar quedan deshabilitados mientras corre un
trabajo y la salida del ensayo se marca «anterior al guardado» tras guardar.
Cambiado (plazos): los plazos de la página pasan de 140 y 920 s a 150 y 930 s (`LIMITS` de `app.js`: 150000 y 930000 ms),
es decir, la espera del servidor (120 + 20 y 900 + 20 s) más 10 s, con `AbortController`. La desigualdad estricta es lo
que deja que el 504 `job_hung` gane a `page_timeout`: con plazos iguales a la espera del servidor, `page_timeout` salía
siempre (medido).
Hallazgo (caracteres bidi): la salida de los procesos puede traer controles bidi o de control, y el repositorio es
público (patrón «Trojan Source»). `fillPre` escapa con la forma ASCII `<U+XXXX>` los bidi (U+202A a U+202E, U+2066 a
U+2069, U+200E, U+200F, U+061C), NUL y los C0 y C1 salvo salto de línea, retorno y tabulador; `runJob` envuelve la llamada
con `Promise.resolve().then(call)`. La prueba `NoHiddenChars` escanea `tools/ui_static/*`, `tools/ui_*.py` y
`tests/test_ui_*.py` en busca de esos caracteres literales; las pruebas usan escapes ASCII. El escaneo encontró cuatro
líneas de fases anteriores con caracteres literales (`hooks/agent_guard.py` línea 55, `tests/test_install.py` línea 3454
y `tests/test_usage_report.py` líneas 7106 y 7109): quedan como candidata del backlog, no se tocaron.
Pruebas: `tests/test_ui_static.py` pasa a 85 pruebas (casos 38, 40 y 41 ampliados; el caso 40 exige igualdad exacta entre
el conjunto método y ruta de `app.js` y `API_ROUTES`). Los verificadores anclados llevan control de mutación que ejecuta el
verificador sobre el mutante (el primer pase dejó unas diez mutaciones que pasaban la suite y controles tautológicos). El
guardián del token exige la línea exacta `opts.headers["X-SyncLayer-Token"] = token;` una sola vez y `if (m) { token =
m[1]; }` una sola vez más una lista blanca con las cadenas vaciadas: da falsos positivos ante refactors legítimos a
propósito, y su mensaje dice qué línea falta. Dos pruebas ejecutan `validDate` y `visibleEscapes` aisladas con node (se
saltan sin node: el recuento de saltadas cambia en una máquina sin node). Suite acotada: 436 pruebas con `test_ui_server`,
`test_ui_api` y `test_rename`, OK.
Revisada por `salomon` en tres rondas sin Critical ni Important; `hector` solo en estático (su contrato no le permite
ejecutar); `salomon` y `sindri` comprobaron la página con clics reales en Edge headless (CDP desde node), incluidos un
ensayo real y un reporte real contra carpetas temporales (Edge aguantó un reporte de 315 s).
Límites: Firefox corta una respuesta a los 300 s por defecto (sin verificar); lectores de pantalla reales, otros
navegadores, el plazo en vivo de 150 y 930 s, la rama de enlace simbólico de Configuración (no se pudo crear sin
privilegio), el ensayo con PowerShell real y el reporte real contra datos reales (V1 del propietario) sin verificar. Las
notas para T10 están en el plan. Línea de tiempo: fase 7 en 9 de 11 (81,82 %, mostrado 82 %), frente C en 2 de 2 (100 %) y
global en (6 × 100 + 100 × 9 ÷ 11) ÷ 7 = 681,82 ÷ 7 = 97,40 %, mostrado 97 %.

### Añadido (Fase 7, T8)

T8, página base y panel de configuración de la UI local (2026-12-01). `tools/ui_static/index.html`, `app.js` y `app.css`
dejan de ser marcadores y pasan a ser la página real (solo ASCII, sin recursos externos ni scripts o estilos en línea, con
la CSP de S7). El token sale de `location.hash` (`#t=<token>`), queda solo en memoria, se quita de la barra con
`history.replaceState` y viaja únicamente en `X-SyncLayer-Token`. `api()` es la única puerta de red (`credentials: "omit"`,
`redirect: "error"`, `cache: "no-store"`) y devuelve `{status, body}`, con `status` 0 ante un fallo de red. El panel de
Configuración carga `/api/state` y `/api/config`, muestra el tipo y la ruta del destino (con aviso si es la carpeta de
usuario), genera un campo de alias por rol con `id` por índice, y trata un campo vacío como clave ausente. Validar y
Guardar (con `etag`) usan la API de T6; si el archivo actual es inválido, Guardar pide una confirmación con el foco en
Cancelar y `replace_invalid` solo es `true` tras confirmar; si el archivo es estructural (enlace, no es archivo,
ilegible) queda el estado bloqueado, con Guardar deshabilitado y sin confirmación; el conflicto 409 pide recargar.
`load()` deshabilita los botones mientras carga y descarta la respuesta de una carga vieja (contador `generation`). Los
catálogos `ERRORS` (42 códigos de `ERROR_CODES`) y `REASONS` (todos los motivos de `tools/ui_config.py`) traducen los
errores sin repetir el valor recibido; toda salida entra con `textContent`.
Pruebas: `tests/test_ui_static.py` (nuevo, 44 pruebas, casos 37, 38, 39 y 41; estáticas, sin motor de JavaScript): ASCII
sobre bytes y sobre texto con CRLF normalizado a LF (con `core.autocrlf` git deja CRLF al hacer checkout y una prueba que
exigía LF falló; no se añadió `.gitattributes`), lista de construcciones prohibidas con control de mutación, nombres de
agente con escapes resueltos, promesas y rutas de `app.js` dentro de `API_ROUTES`. `PARAMETRIZED` de `tests/test_rename.py`
pasa a 17 archivos. Suite acotada: 395 pruebas (`test_ui_static`, `test_ui_server`, `test_ui_api` y `test_rename`), OK.
Revisada por `salomon` en dos rondas sin Critical ni Important y por `hector` solo en estático (su contrato no le permite
ejecutar); `salomon` y `sindri` comprobaron la página en Edge headless con servidores propios en siete escenarios, de
mejor esfuerzo y no como prueba de la suite.
Límites: sin pruebas de ejecución de JavaScript en la suite; clics reales, lector de pantalla y otros navegadores sin
verificar (V1 del propietario); la URL con `#t=` queda en el historial global del navegador antes de que corra el script
(se documenta en T10); recargar la página pierde el token. Las notas para T9 (con los Minor abiertos) y T10 están en el
plan. Línea de tiempo: fase 7 en 8 de 11 (72,73 %, mostrado 73 %), frente C en 1 de 2 (50 %) y global en
(6 × 100 + 100 × 8 ÷ 11) ÷ 7 = 672,73 ÷ 7 = 96,10 %, mostrado 96 %.

### Añadido (Fase 7, T7)

T7, API de ensayo y de reporte de la UI local (2026-11-30). `tools/ui_server.py` implementa `POST /api/dryrun` (cuerpo
`{}` exacto) y `POST /api/report` (claves `kind`, `lang`, `since`, `until`, `all`; `_api_dryrun`, `_api_report`,
`_start_job`, `_job_response`). El argv sale solo de `build_dryrun_argv` y `build_report_argv` con rutas fijas de
`server.config` y `server.scripts`: ningún cuerpo trae una ruta. Un parámetro inválido da 400 sin lanzar proceso
(`bad_kind`, `bad_lang`, `bad_date`, `bad_all`, `bad_window`); panel deshabilitado, 409 `panel_disabled`; carpetas
inválidas, 409 `invalid_claude_dir`, `invalid_project_dir` o `invalid_path` (también el destino del ensayo; `_dir_problem`
rechaza UNC, `\\?\`, caracteres de control, enlaces y junctions). Candado S10: un solo hijo a la vez (409 `busy`). El
trabajo corre en un hilo con `join(plazo de run_job + JOB_MARGIN)` (120 + 20 s el ensayo, 900 + 20 s el reporte) y
responde 504 `job_timeout` o `job_hung`; 502 `output_truncated`, 500 `job_failed`, y 200 `{ok, code, stdout, stderr,
cut}` con `timed_out` y `truncated` mirados antes de `code`. Entorno mínimo de los hijos (`JOB_ENV_NAMES` más un `PATH`
armado; sin `PYTHONPATH`, `PYTHONHOME`, `PSModulePath` ni `BROWSER`), `sys._base_executable` como Python dentro de un
venv, cwd en la raíz del repo y tope de respuesta de 512 K caracteres por flujo (`cut`).
Decisión de diseño: un candado abandonado (el hilo del trabajo no volvió) falla cerrado. NO se recupera por tiempo,
solo cuando ese hilo termina; mientras viva, 409 `job_hung_busy`, y si queda colgado se reinicia el servidor. Se quitó
`ABANDON_LIMIT`. Criterio del plan: nunca dos procesos hijos a la vez.
Cambio en `tools/ui_jobs.py`: `build_report_argv` ahora arma `[python, '-I', '-B', script, ...]` (modo aislado, sin
bytecode). Pruebas: `tests/test_ui_api.py` (125 pruebas; casos 34 a 36) y `tests/test_ui_jobs_dynamic.py` (nuevo, con
procesos reales: entorno del hijo, herencia del socket, salida de 16 MiB, 30 POST simultáneos y candado abandonado con
un nieto fuera del Job). Medido: 16 MiB reales dieron un pico de 84,1 MiB de working set y 75,0 MiB privados en el
servidor (límite de la prueba, 400 MiB); 30 POST simultáneos dieron 1 respuesta 200 y 29 respuestas 409, con un máximo de
1 hijo vivo y ningún socket heredado. `PARAMETRIZED` de `tests/test_rename.py` pasa a 16 archivos. Suite acotada: 554
pruebas, 7 saltadas. Revisada por `salomon` en dos rondas sin Critical ni Important; `hector` solo pudo hacer revisión
estática (dos veces; su contrato no le permite ejecutar) y la parte dinámica la cubrió `anubis` con pruebas reales.
Límites: un nieto fuera del Job (carrera entre `Popen` y la asignación, de 0,35 a 0,62 ms) deja al servidor sin trabajos
hasta que muera (409 `job_hung_busy`); `_dir_problem` solo mira el último componente y hay TOCTOU entre validar y usar;
los búferes pueden llegar a 32 MiB en bytes antes de recortar; rama POSIX, venv real, PowerShell 7 y estampida contra el
tope de 16 conexiones sin verificar (G1). Las notas para T8, T9 y T10 están en el plan. Línea de tiempo: fase 7 en 7 de
11 (63,64 %), frente B en 4 de 4 (100 %) y global en (6 × 100 + 100 × 7 ÷ 11) ÷ 7 = 663,64 ÷ 7 = 94,81 %, mostrado 95 %.

### Añadido (Fase 7, T6)

T6, API de configuración de la UI local (2026-11-30). `tools/ui_server.py` implementa `GET /api/state`,
`GET /api/config`, `POST /api/config/validate` y `POST /api/config/save` (`_api_state`, `_api_config`, `_api_validate`,
`_api_save`, `_save` y `CONFIG_ERROR_CODES`). Los cuerpos tienen claves cerradas (`level`, `aliases`, `plans_dir`; `save`
suma `etag` y `replace_invalid`) y una clave de ruta (`target`, `path`, `claude_dir`) es desconocida (400): el destino
es siempre `server.config.target`. Respuestas: `validate` `{ok, problems: []}`, `save` `{ok, etag}`; una validación
fallida es 400 `invalid_config` con `problems`; los errores de `ConfigError` salen por código fijo y sin `problems`
(409 `conflict`, `invalid_file`, `config_changed`, `config_link`, `config_hardlink`, `config_not_file`,
`config_target`; 500 `config_unreadable`, `config_tmp_create`, `config_write`, `config_replace`, `config_manifest`; 400
`config_serialize`, `config_bad_argument`). Ninguna respuesta repite un valor recibido; los enteros se validan con
`type(x) is int` y no pasan `NaN`, `1e999` ni cadenas con sustitutos. `save` corre bajo `save_lock` (dos guardados
simultáneos con el mismo `etag`: un 200 y un 409) y `validate` y `save` releen el manifiesto en cada llamada.
Decisión del propietario (2026-11-30): `GET /api/state` devuelve siempre la ruta del destino; `--show-paths` solo
controla la consola; nunca devuelve el token ni las rutas de `--claude-dir` o `--project-dir`. Cambio de `ServerConfig`:
se quitó `show_paths` y se añadió `target_kind` (`temporary`, `given` o `user_dir`). Pruebas: `tests/test_ui_api.py`
(casos 31 a 33 y 36); el caso 33 pasa lo guardado por la UI a `install.ps1 -DryRun` real (Windows PowerShell 5.1; se
salta sin `powershell.exe`). `PARAMETRIZED` de `tests/test_rename.py` pasa a 15 archivos. Con `test_ui_server`,
`test_rename`, `test_ui_jobs` y `test_ui_config`: 482 pruebas, 7 saltadas. Revisada por `salomon` y `hector` sin Critical
ni Important (`hector`, en esta ronda, solo en revisión estática; lo dinámico se cubrió con pruebas de concurrencia real
y peticiones hostiles). Límites: `daemon_threads` puede dejar `.synclayer-config.json.<hex>.tmp` en `--target` si el
servidor se cierra durante un guardado; queda una ventana entre la recarga del manifiesto y la lectura de
`write_config`; los análisis estáticos con `ast` son defensa en profundidad y se esquivan (`**body`, copia del cuerpo
con otro nombre, `getattr`). Incidente de proceso: un archivo de pruebas sin versionar se perdió y se reescribió
(lección: versionar al cerrar cada ronda). Las notas para T7, T9 y T10 están en el plan. Línea de tiempo: fase 7 en 6 de
11 (54,55 %), frente B en 3 de 4 (75 %) y global en (6 × 100 + 100 × 6 ÷ 11) ÷ 7 = 654,55 ÷ 7 = 93,51 %, mostrado 94 %.

### Añadido (Fase 7, T5)

T5, arranque por línea de comandos de la UI local (2026-11-30). `tools/ui_server.py` suma `main`, `build_parser`,
`resolve_powershell`, `_panels`, `_cleanup_temp`, `_open_url`, `_start_url` y `_say`. Uso: `python -B tools/ui_server.py
[--target DIR] [--allow-user-dir] [--claude-dir DIR] [--project-dir DIR] [--port N] [--open] [--show-paths]`. No hay
`--host` (siempre `127.0.0.1`); `allow_abbrev=False`; `type=` propios con mensajes de uso fijos que no repiten el valor
recibido; `--port` es 0 o de 1024 a 65535. `check_target` corre antes de abrir el puerto. Sin `--target` crea una
carpeta `synclayer-ui-*` y la borra al cerrar sólo si todo lo que contiene lo creó la sesión (sin `rmtree`, no
recursivo, sólo archivos regulares con el nombre de la configuración o de su temporal). La URL es una sola,
`http://127.0.0.1:<puerto>/#t=<token>` (nunca `localhost`); sin `--show-paths` no se imprime ninguna ruta. Salida 0, 1,
2 o 130; la consola escribe bytes UTF-8. `--open` sólo abre el navegador en Windows y con
`webbrowser.WindowsDefault()` directo (no consulta `BROWSER` ni el registro); fuera de Windows no abre nada y avisa,
porque la URL con el token quedaría en la línea de comandos del navegador (en Windows puede quedar visible a
administradores). PowerShell se resuelve por la ruta fija `SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe`,
con `SystemRoot` validado; fuera de Windows el panel `-DryRun` queda deshabilitado. `ServerConfig` lleva `powershell` y
`panels` (`dryrun`, `report_global`, `report_project`, cada uno con `enabled` y un motivo fijo). `run_job` todavía no se
importa. Casos 29 y 30 de `tests/test_ui_server.py`. Revisada por `salomon` y `hector` sin Critical ni Important. Las
notas para T6, T7 y T10 y los Minor abiertos están en el plan; entre ellas, `--claude-dir` y `--project-dir` no se
validan al arrancar (T7 debe hacerlo: aceptan UNC) y `daemon_threads` hace que un guardado en curso muera al cerrar.
Límites aceptados: subcarpeta o carpeta padre de `~/.claude` aceptadas como `--target` sin `--allow-user-dir` (decisión
de T2), `stdout` o `stderr` en `None` lanza `AttributeError`, un proceso matado deja la carpeta temporal; Ctrl+C real,
`os.startfile` o navegador real y rama POSIX sin verificar (G1/V del propietario). Línea de tiempo: fase 7 en 5 de 11
(45,45 %), frente B en 2 de 4 (50 %) y global en (6 × 100 + 100 × 5 ÷ 11) ÷ 7 = 645,45 ÷ 7 = 92,21 %, mostrado 92 %.

### Añadido (Fase 7, T4)

T4, servidor y controles de seguridad de la UI local (2026-11-30). `tools/ui_server.py` (sólo biblioteca estándar,
ASCII): `make_server(config, runner=None, max_connections=16, request_deadline=10.0)` devuelve el servidor ya ligado a
`127.0.0.1` sin arrancarlo; `ServerConfig`, `UIServer` (`ThreadingHTTPServer`, `allow_reuse_address` falso y
`SO_EXCLUSIVEADDRUSE` en Windows) y `UIHandler` (`BaseHTTPRequestHandler`, HTTP/1.0 sin conexión persistente, nunca
`SimpleHTTPRequestHandler`). Controles S1 a S10 del plan, en orden: `Host` exacto, método y tabla cerrada de rutas sin
cadena de consulta, `Origin` (obligatorio en `POST`) y `Sec-Fetch-Site`, token `X-SyncLayer-Token` con
`hmac.compare_digest`, cuerpo estricto (`application/json`, `Content-Length` de 0 a 65536, sin `Transfer-Encoding`,
sin claves repetidas ni `NaN`, claves cerradas por ruta), cabeceras de seguridad en toda respuesta, errores de lista
cerrada (500 con sólo el nombre de la clase), registro de sólo `METODO codigo`, y un trabajo a la vez (409) con los
guardados serializados. Tope de 16 conexiones (503 sin hilo nuevo), plazo total de 10 s por petición y HTTP/0.9 con
400. Los manejadores de API son de relleno (501; los reemplazan T6 y T7) y los tres estáticos de `tools/ui_static/` son
marcadores ASCII que se leen de memoria al arrancar. Decisión: `Host` y `Origin` aceptan sólo `127.0.0.1`;
`localhost` se rechaza a propósito porque resuelve primero a `::1` y el servidor sólo escucha IPv4 (enmienda de S2, S4
y los casos 21 y 22 del plan). `tests/test_ui_server.py` (casos 20 a 28) se sumó a `PARAMETRIZED` de
`tests/test_rename.py` (14 archivos). Revisada por `salomon` y `hector` sin Critical ni Important; las notas para
T5, T6, T7 y T10 y los Minor abiertos están en el plan. Límites aceptados: `SO_EXCLUSIVEADDRUSE` sin prueba propia
que falle, 503 de mejor esfuerzo en Windows, DoS local residual por reconexión, memoria por cabeceras acotada sólo
por el tope estándar; navegador real, cortafuegos y rama POSIX sin verificar (G1). Línea de tiempo: fase 7 en 4 de 11
(36,36 %), frente B en 1 de 4 (25 %) y global en (6 × 100 + 100 × 4 ÷ 11) ÷ 7 = 636,36 ÷ 7 = 90,91 %, mostrado 91 %.

### Añadido (Fase 7, T3)

T3, listas de argumentos y ejecución de procesos de la UI local (2026-11-30). `tools/ui_jobs.py` (sólo biblioteca
estándar, ASCII): `build_dryrun_argv` arma el ensayo de `install.ps1` con `-DryRun` fijo y último (sin parámetro para
quitarlo ni camino para `-Force` o `-BackupDir`) y `build_report_argv` arma el reporte de uso con `--stdout`, nunca
`--show-paths`. Sólo `kind`, `lang`, `since`, `until` y `all` llegan a una lista, validados (listas cerradas y fechas
`AAAA-MM-DD`); las rutas deben ser absolutas, sin `-` inicial ni caracteres de control (UNC aceptado a propósito).
`run_job` lanza la lista sin shell y con `stdin` cerrado, lee cada flujo con tope (16 MiB) y plazo (120 s el ensayo,
900 s el reporte; máximo 7 días) y devuelve `JobResult` (`code`, `stdout`, `stderr`, `timed_out`, `truncated`). Al
terminar, vencer el plazo o pasarse del tope mata el árbol de procesos: Job Object con `KILL_ON_JOB_CLOSE` en
Windows (falla cerrado con `JobError("job")`) y `killpg` en POSIX, rama sin verificar (G1). Errores `JobArgError` y
`JobError` de lista cerrada y mensaje fijo, sin valores ni rutas. `tests/test_ui_jobs.py` (casos 14 a 19; los de
PowerShell corren con Windows PowerShell 5.1) se sumó a `PARAMETRIZED` de `tests/test_rename.py` (13 archivos).
Revisada por `salomon` y `hector` sin Critical ni Important; las notas para T4, T5, T7 y T10 y los Minor abiertos
están en el plan. Límites aceptados: carrera de décimas de milisegundo entre `Popen` y la asignación al Job (un nieto
puede quedar fuera), rama POSIX y PowerShell 7 sin verificar. Línea de tiempo: fase 7 en 3 de 11 (27,27 %), frente A
en 3 de 3 y global en (6 × 100 + 100 × 3 ÷ 11) ÷ 7 = 627,27 ÷ 7 = 89,61 %, mostrado 90 %.

### Añadido (Fase 7, T2)

T2, lectura, escritura y política del destino de la configuración de la UI local (2026-11-30). `tools/ui_config.py`
suma `read_config` (nunca lanza por el contenido; devuelve `ConfigRead` con `status`, `data`, `reason`, `etag` y
`problems`; UTF-8 estricto, tope de 64 KiB, claves repetidas, `NaN`/`Infinity` y `__type` rechazados), `write_config`
(temporal `.synclayer-config.json.<hex>.tmp` de la misma carpeta, `etag` contra ediciones a mano, `replace_invalid`,
comprobaciones repetidas antes de `os.replace`) y `check_target` (existe, es carpeta, no es enlace, junction ni raíz
de unidad, y no es `~/.claude` salvo `allow_user_dir`). Errores de lista cerrada y mensaje fijo, sin rutas ni
contenido (`ConfigError`, `ConfigConflict`, `TargetError`). `serialize_config(data)` queda sin parámetros públicos.
La UI es más estricta que el instalador con las claves repetidas, a propósito. El corpus de `tests/plans_ref.py` pasó
a tuplas. Siete pruebas se saltan en Windows y la rama POSIX no está verificada (G1). Revisada por `salomon` y
`hector` sin Critical ni Important; las notas quedaron en T6 y T10 del plan. Línea de tiempo: fase 7 en 2 de 11
(18,18 %), frente A en 2 de 3 y global en (6 × 100 + 100 × 2 ÷ 11) ÷ 7 = 618,18 ÷ 7 = 88,31 %, mostrado 88 %.

### Añadido (Fase 7, T1)

T1, modelo y validación de la configuración de la UI local (2026-11-30). `tools/ui_config.py`: módulo puro, sólo
biblioteca estándar; su única E/S es leer `install-manifest.json` (`read_manifest`: roles y rutas). `validate_config`
devuelve problemas `(campo, motivo)` de lista cerrada, sin repetir el valor recibido; `serialize_config` da la
configuración canónica (ASCII, LF, salto final, claves `level`, `aliases`, `plans_dir`). Motivo nuevo
`type_marker`: `install.ps1` rechaza `__type` en cualquier parte del archivo. Las ocho constantes duplicadas
quedan atadas a `install.ps1` por el caso 1 de `tests/test_ui_config.py`. El corpus de `plans_dir` pasó a
`tests/plans_ref.py` (`PLANS_VALID`, `PLANS_INVALID`) y `test_ui_config.py` se sumó a `PARAMETRIZED` de
`tests/test_rename.py` (12 archivos). Revisada por `salomon` y `hector` sin Critical ni Important; las notas de
esa revisión quedaron en T2, T6 y T7 del plan. Línea de tiempo: fase 7 en 1 de 11 (9,09 %), frente A en 1 de 3 y
global en (6 × 100 + 100 × 1 ÷ 11) ÷ 7 = 609,09 ÷ 7 = 87,01 %, mostrado 87 %.
### Planificado (Fase 7)

Plan `docs/plans/2026-11-30-fase7-ui-local.md`, aprobado por el propietario el 2026-11-30; rama
`feat/ui-local`. Una página local servida en `127.0.0.1` por un script de Python (sólo biblioteca estándar,
`http.server`) para editar `synclayer-config.json`, ver el `-DryRun` del instalador y ver el reporte de uso
sin escribir comandos. Al aprobarse no había código: 0 de 11 unidades (T1 a T10 y el cierre); T1 se cerró después (ver arriba). Respuestas del
propietario: `http.server` (P1), sólo `-DryRun` (P2), `~/.claude` real sólo con `--allow-user-dir` (P3),
`--claude-dir` obligatorio para el reporte (P5), reporte como texto preformateado (P8); el resto de P1 a P15
con su valor por defecto. «Install as app» descartada (ver el backlog). Línea de tiempo: la fase 7 se suma al
plan general y el avance global baja del 100 % al 86 %: (6 × 100 + 100 × 0 ÷ 11) ÷ 7 = 85,71 %. De los 44 casos
de prueba del plan, T1 implementó los casos 1 a 7.

### Equivalencia de nombres de agentes (Fase 6)

Los ocho agentes cambian de nombre; `atlas` no cambia. Las entradas históricas de este archivo conservan los nombres
de su época: se leen con esta tabla. Sin tilde en ningún archivo, identificador ni texto. Para quien ya tiene
instalados los nombres anteriores: ver la sección «Nombres anteriores» del `README.md`. El efecto en Claude Code
real no está verificado (G1).

| Anterior | Actual |
|---|---|
| `oracle` | `heimdall` |
| `scout` | `hermes` |
| `forge` | `sindri` |
| `sentinel` | `anubis` |
| `auditor` | `salomon` |
| `shield` | `hector` |
| `debugger` | `sherlock` |
| `scribe` | `shakespeare` |

### Planificado (Fase 6)

_Cambio de documentación (2026-11-27): el detalle de «Línea de tiempo y avance» (frentes por fase, línea de tiempo completa y «Cómo se mantiene») pasó del `README.md` a `PLAN.md`; el README conserva un resumen y el enlace._

Plan `docs/plans/2026-11-27-fase6-renombrado-de-agentes.md`, aprobado por el propietario el 2026-11-27 con los
valores por defecto de P1 a P16; rama `feat/renombrado-de-agentes`, creada desde `main` tras integrar la Fase 5.
11 unidades (T1 a T10 y el cierre), 11 cerradas: Fase 6 cerrada el 2026-11-30 (ver la última viñeta de esta sección). Los nombres de los agentes pasan a ser `heimdall` (oracle),
`hermes` (scout), `sindri` (forge), `anubis` (sentinel), `salomon` (auditor), `hector` (shield), `sherlock`
(debugger) y `shakespeare` (scribe); `atlas` no cambia. Los nombres nuevos pasan a ser los roles; los viejos
quedan en una tabla cerrada para avisar a quien ya los tenía instalados. El efecto en Claude Code real no está
verificado (G1).

- T1 cerrada (2026-11-27): `tests/rename_ref.py`, `tests/test_rename.py` (34 pruebas) y `tests/rename_expected.json` (hashes canónicos de los once textos gestionados tras el renombrado). Sólo pruebas; ningún código de producción cambió. `auditor` en dos rondas, sin Critical ni Important abiertos (un Important de CRLF del fixture corregido). Línea de tiempo: Fase 6 con 1 de 11 (9 %), global 85 %: (5 × 100 + 100 × 1 ÷ 11) ÷ 6 = 84,85 %.
- T2 cerrada (2026-11-27): `tests/names.py` (única fuente de los nombres de rol; hoy los actuales) y parametrización de las pruebas pequeñas; casos 7 y 8 (12 pruebas nuevas). Sólo pruebas. `auditor` sin Critical ni Important; 5 Minor anotados en el plan para T7. Línea de tiempo: Fase 6 con 2 de 11 (18 %), global 86 %: (5 × 100 + 100 × 2 ÷ 11) ÷ 6 = 86,36 %.
- T3 cerrada (2026-11-27): primera parte de `tests/test_install.py` (helpers, muestras y pruebas de las Fases 1 a 3, hasta la marca `# --- Fase 4, T2`) lee los nombres de `tests/names.py`; 749 pruebas, mismos ids. Caso 7 ampliado (+2 pruebas, rojo antes). Apariciones sustituidas (290): rol 106, ruta `agents/<rol>.md` 100, texto de muestra 58, comentario 18, identificador 8, golden 0 (es de T4). `SENTINEL_HOOKS` pasó a `QA_HOOKS` en todo el archivo (sólo el identificador). Sólo pruebas. `auditor` sin Critical ni Important; 3 Minor (2 corregidos; los 4 comentarios históricos reescritos quedan). Línea de tiempo: Fase 6 con 3 de 11 (27 %), global 88 %: (5 × 100 + 100 × 3 ÷ 11) ÷ 6 = 87,88 %.
- T4 cerrada (2026-11-27): segunda parte de `tests/test_install.py` (Fases 4 y 5) lee los nombres de `tests/names.py`; 749 pruebas, mismos ids, sin aserciones cambiadas. El caso 7 escanea `test_install.py` completo (se retira el corte de T3). Apariciones sustituidas (512, aproximado): rol 178, ruta 116, texto de muestra 150, comentario 32, identificador 36, golden 0. `F4T6_GOLDEN` no es plantilla: el escenario no contiene ningún rol; una aserción nueva en el caso 46 lo garantiza. Sólo pruebas. `auditor` sin Critical ni Important; 4 Minor corregidos (uno anotado en el plan para T7). Línea de tiempo: Fase 6 con 4 de 11 (36 %), global 89 %: (5 × 100 + 100 × 4 ÷ 11) ÷ 6 = 89,39 %.
- T5 cerrada (2026-11-27): nombres anteriores en `install.ps1` con la tabla vacía: `$LegacyRoles = @()` (una línea; ancla de `patch_script`), `Get-LegacyTableProblem` (formato `viejo|nuevo`, nombres `[a-z][a-z0-9_-]{0,63}`, viejos únicos, ningún viejo en `$AliasRoles`, todo nuevo en `$AliasRoles`; exit 1 antes de escribir, también con `-DryRun`), `Get-LegacyNewName`, `RenamedTo` heredado en el bucle de huérfanos (el aviso por `stderr` de la Fase 4; sin la nota clásica si todos los huérfanos son heredados; el archivo viejo nunca se abre, respalda ni borra) y motivo fijo para una clave vieja en `aliases` (nombra los dos roles, sin el valor). Un nombre viejo como valor de alias es válido. 28 pruebas `test_f6t5_*` (casos 9 a 14, pares inyectados con nombres de fantasía) y 2 de `test_aliases`; `tests/aliases_ref.py` gana `legacy()`. Suite del instalador: 777 pruebas, 378 saltadas. Con la tabla vacía la salida es idéntica a la de antes. `auditor` sin Critical ni Important (6 Minor corregidos); `shield` sin hallazgos. Línea de tiempo: Fase 6 con 5 de 11 (45 %), global 91 %: (5 × 100 + 100 × 5 ÷ 11) ÷ 6 = 90,91 %.
- T6 cerrada (2026-11-27): nombres anteriores en el reporte de uso con la lista vacía: `SYNCLAYER_LEGACY_AGENTS = frozenset()` en `tools/usage_report.py`; `classify_agent` clasifica como SyncLayer lo que esté en `SYNCLAYER_AGENTS` o en esa lista. Lector y agregado sin otro cambio; goldens es/en sin regenerar; sin texto nuevo en `CATALOG`; `ReportPurity.REACHABLE` sin cambio. 3 pruebas nuevas (casos 15 y 16, nombres de fantasía; la lista atada a `names.LEGACY`, sin solape con `SYNCLAYER_AGENTS` ni con `BUILTIN_AGENTS`, sin `:`). `auditor` sin Critical ni Important (3 Minor corregidos). Matiz para la documentación de T8: quien conserve nombres viejos como alias (P3) los verá en el conjunto SyncLayer con el nombre viejo. Línea de tiempo: Fase 6 con 6 de 11 (55 %), global 92 %: (5 × 100 + 100 × 6 ÷ 11) ÷ 6 = 92,42 %.
- T7 cerrada (2026-11-27): cambio atómico. Los ocho agentes pasan a `heimdall`, `hermes`, `sindri`, `anubis`, `salomon`, `hector`, `sherlock` y `shakespeare` (`git mv`; `atlas` igual); los once textos gestionados son la salida de `rename_ref.expected_texts()` (hashes de `tests/rename_expected.json`); `install.ps1` con `$AliasRoles`, `$LevelAgents`, `$LevelRows` nuevos y `$LegacyRoles` con los ocho pares `viejo|nuevo`; `SYNCLAYER_AGENTS` y `SYNCLAYER_LEGACY_AGENTS` con los ocho nombres viejos; tabla de niveles del README (24 celdas iguales); `agents_data.py`; manifiesto regenerado. `hooks/agent_guard.py`, `hooks:`, `tools:`, `model:` y `color:` sin cambio. `tests/test_rename.py` reescrito (casos 17 a 21) y 5 pruebas `test_f6t7_*` con PowerShell 5.1: instalación limpia, actualización sobre una instalación vieja simulada (8 huérfanos con aviso, ningún archivo viejo tocado) y nombres viejos como alias. Suite completa 1918 pruebas: 6 subtests de `test_t2_case14` fallaron por el orden alfabético nuevo; corregida. Revisada por `auditor` (sin Critical ni Important) y `shield` (sin Critical, High ni Medium; un Low: un alias puede ser el nombre viejo de otro rol, por ejemplo `anubis` -> `auditor`; se documentará como límite en T8). Queda desfasado hasta T8 a T10: prosa del README, `CLAUDE.md`, `docs/brand/`, SVG, `agents/shakespeare.md` (menciona el README en vez de `PLAN.md`), prueba puente y fixture.
- T8 cerrada (2026-11-27): README y guía con los nombres nuevos: sección «Nombres anteriores» (tabla viejo a nuevo, qué ve quien reinstala, conservar los viejos como alias, reporte de uso) y límites nuevos (estado ausente, agente propio con un nombre actual, V7 y alias que es el nombre anterior de otro rol, hallazgo Low de `shield` de T7); `docs/agentes.md` con `<nombre>`; `agents/shakespeare.md` apunta al README resumen y a `PLAN.md`; retirados la prueba puente, `tests/rename_expected.json` y la maquinaria muerta de `rename_ref.py` y `aliases_ref.py`; `tests/test_phase6_docs.py` (casos 22 y 23, 17 pruebas más mutantes); manifiesto regenerado. Revisada por `auditor` (sin Critical ni Important; 6 Minor corregidos). El recuento de la suite queda pendiente de la corrida de cierre.
- T9 cerrada (2026-11-27): `CLAUDE.md` (arquitectura, convenciones y «Comportamientos no obvios» con los nombres nuevos, contrato de `tests/names.py`, `$LegacyRoles`, lista de anteriores del reporte, regla sin tilde, nombres propios, y un bloque marcado «Nombres anteriores (hecho histórico)»), esta tabla, `docs/brand/voice-and-tone.md`, `docs/brand/claude-design-handoff.md` y el backlog con los nombres nuevos; el caso 22 de `tests/test_phase6_docs.py` cubre ahora `CLAUDE.md` y `docs/brand/`. El recuento de la suite queda pendiente de la corrida de cierre.
- T10 cerrada (2026-11-30, commit 5373783): assets de marca con los nombres nuevos. `assets/brand/src/build_round3.py` (espécimen de la hoja de marca: `salomon` en lugar del nombre anterior) y regeneración, con las fuentes IBM Plex (descargadas fuera del repositorio, no versionadas), de los siete SVG que nombran agentes: `agent-catalog-dark.svg`, `agent-catalog-light.svg`, `architecture-star-dark.svg`, `architecture-star-light.svg`, `slide-3-roster.svg`, `brand-sheet-dark.svg` y `brand-sheet-light.svg`. `social-preview.svg` y el PNG, los símbolos y los favicons no cambiaron. `shakespeare` (11 caracteres) cabe: en la estrella, el sitio más justo, la tinta mide 116,66 de 128 px a 18 px; en el catálogo, entre 24,8 y 167,4 de una zona que llega a 416; en la slide 3, hasta x 1553,4 de 1728. Caso 24: clase `BrandSvgNames` en `tests/test_brand_agents.py` (los nombres vigentes en los `id` y `<desc>` de cinco SVG; ningún nombre anterior en los SVG ni en `assets/brand/src/*.py` leídos como texto, con límite de palabra). Limitación: la hoja de marca dibuja el texto como trazos, así que sólo la vigila el escaneo de `src`. `test_case6_assumption7` de `tests/test_rename.py` se ajustó (se quitaron las dos aserciones que prohibían que `test_brand_agents.py` mencionara `.svg`; ahora se llama `test_case6_assumption7_only_brand_agents_test_reads_svgs`). `auditor` sin Critical ni Important (3 Minor corregidos). La revisión visual del propietario (V3, sobre todo la estrella con `shakespeare`) fue aprobada por el propietario (2026-11-30), sin cambios de diseño. Línea de tiempo: Fase 6 con 10 de 11 (91 %), global 98 %: (5 × 100 + 100 × 10 ÷ 11) ÷ 6 = 98,48 %.
- Cierre de la Fase 6 (2026-11-30, sobre 5373783): suite completa, `Ran 1945 tests in 3282.667s`, `OK (skipped=386)` (unos 54,7 minutos); `python -B tools/build_manifest.py --check` al día (exit 0; ningún archivo gestionado cambió desde). `salomon` sin Critical ni Important en T10; `salomon` y `hector` sobre el cambio completo (0f2c979) sin Critical ni Important. Recuento actualizado en `README.md` y `CLAUDE.md` (1939 pasa a 1945 pruebas, 386 saltadas). Línea de tiempo: Fase 6 con 11 de 11 (100 %), global 100 %: (5 × 100 + 100 × 11 ÷ 11) ÷ 6 = 600 ÷ 6 = 100 %. Sigue pendiente del propietario, fuera del conteo: V1 y V2 de la fase 4, V2 de la fase 6, G1 (efecto en Claude Code real), reiniciar las sesiones ya abiertas, «Install as app», la corrida real C4, el push y la tarea aparte de `Get-Prop` (P11).

### Planificado (Fase 5)

Plan `docs/plans/2026-11-24-fase5-configuraciones-dinamicas.md`, aprobado por el propietario el 2026-11-24
con los valores por defecto de P1 a P14; rama `feat/configuraciones-dinamicas`. 9 unidades (T1 a T8 y el
cierre), 9 cerradas (T1 a T8 y el cierre, ver más abajo); la carpeta de planes se lee, se valida y se aplica al instalar, y
el reporte de uso sale en español o en inglés con `--lang`.

- Candidatas que entran: carpeta de planes configurable (clave `plans_dir` de `synclayer-config.json`,
  aplicada al instalar; sin la clave, bytes y salida idénticos a los de hoy); idioma del reporte de uso
  (`es` por defecto, `en`, con el parámetro `--lang`); perfiles por proyecto, sólo documentación
  (`.claude/agents/` y `permissions.deny` con `Agent(<nombre>)`; lo no documentado por Claude Code se
  escribe como no verificado).
- Convención de commits: descartada de la carpeta de planes, porque nada del repositorio la lee ni la hace
  cumplir (sería una opción sin efecto); queda en el `CLAUDE.md` de cada proyecto.
- Candidatas descartadas: (a) activar o desactivar agentes por usuario: las pruebas fijan nueve agentes y
  doce archivos, y habría que redefinir manifiesto, catálogos y flujos; se ofrece `permissions.deny`. (b)
  `tools:` por agente: el mínimo seguro depende del rol y no hay transformación de esa línea; se ofrece
  editarla a mano o un agente de proyecto. (e) estrictez de la guarda: exige transformar el bloque `hooks:`,
  hoy prohibido, y un modo sin guarda contradice la falla cerrada; no se ofrece nada.
- Pendiente del propietario, fuera del conteo: G1 de la Fase 5 (no bloquea), V1 y V2.

### Cierre de la Fase 5 (2026-11-27)

- `sentinel`: suite completa de 1810 pruebas, 367 saltadas (364 contra pwsh y 3 de la rama POSIX), 0 fallos, 4536 s; los 47 casos del plan con prueba.
- `shield`: sin Critical, High ni Medium (2 Low informativos: el valor de `plans_dir` entra literal en los prompts; con la clave repetida gana la última).
- `auditor`: sin Critical ni Important; 3 Minor corregidos (136 claves por idioma, desglose de saltadas, comentarios de `install.ps1`).
- Línea de tiempo del README: Fase 5 con 9 de 9 unidades (100 %); global 83 % con la Fase 6 en 0 de 11: (5 × 100 + 0) ÷ 6 = 83,33 %.

### Añadido (Fase 5, T8)

- `docs/agentes.md` (archivo gestionado): apartado «Cambiar la carpeta de planes» y viñeta de `--lang` en «Reporte de
  uso». Cambia el manifiesto, que queda regenerado (`python -B tools/build_manifest.py`).
- Pruebas: caso 47 en `tests/test_phase5_docs.py` (20 pruebas en el archivo). Suite: 1810 pruebas, 367 saltadas;
  suite completa en la corrida de cierre de T8.
- `README.md`: «Estructura» con los dos golden del reporte (`tests/usage_golden_es.json`,
  `tests/usage_golden_en.json`) y con los casos 44 a 47 de `test_phase5_docs.py`; «Límites del reporte de uso» con que
  los mensajes de la CLI e `inspect` salen solo en español, que el idioma no se guarda y que un reporte sustituye al
  del otro idioma; recuentos de «Pruebas». Ya estaban de T3, T5, T6 y T7: sección «Carpeta de planes», límites del
  instalador de la carpeta, `--lang` en la sinopsis y en la tabla.
- `CLAUDE.md`: nota de T8 y contrato de anclas de la carpeta de planes. Línea de tiempo del README: Fase 5 con 8 de 9
  unidades (aritmética en la línea de tiempo del README).
- G1 y V2 siguen siendo del propietario.

### Añadido (Fase 5, T7)

- Documentación de perfiles por proyecto (sin código): sección «Perfiles por proyecto» del `README.md` con una
  tabla de lo documentado por Claude Code (reemplazo por `name:` solo en ese proyecto, prioridad gestionado,
  `--agents`, proyecto, usuario, plugin; `permissions.deny` con `Agent(<nombre>)` o `--disallowedTools`) y de lo
  marcado como no verificado (guarda sin el bloque `hooks:`, alias como nombre a igualar, efecto real de la
  negativa; G1 del propietario). No hay fusión de campos documentada y el nivel no llega a una copia de proyecto.
- «Desactivar un agente» y «Lo que no se configura y por qué» (activar o desactivar por usuario, `tools:` por
  agente, estrictez de la guarda, convención de commits), con su motivo y lo que se ofrece a cambio.
- `docs/agentes.md`: «Adaptar un agente a un proyecto» ampliado (texto con `<nombre>` y `<alias>`). Cambia un
  archivo gestionado: hay que regenerar el manifiesto (`python -B tools/build_manifest.py`). `rules/agentes.md` no
  cambia.
- Pruebas: `tests/test_phase5_docs.py` (13 pruebas, casos 44 a 46). Suite: 1803 pruebas, 367 saltadas (364
  contra pwsh y 3 de la rama POSIX); suite completa: 1803 pruebas, OK, 367 saltadas.

### Añadido (Fase 5, T6)

- Idioma del reporte de uso: `LANGS = ("es", "en")`, catálogo `en` de 136 claves por idioma (mismo juego de claves
  que `es`; traducción fiel, ASCII, sin promesas de ahorro, calidad ni costo). `render_project_report` y
  `render_global_report` aceptan `lang` (por defecto `es`); un valor que no sea la cadena `es` ni `en` lanza
  `ValueError` con mensaje fijo, sin eco.
- `--lang es|en` en `project` y `global` (no en `inspect`), por defecto `es`: `type=` propio, comparación exacta
  (`EN`, `en-US` y vacío dan exit 2 con `idioma invalido: use es o en`, sin repetir el valor), validado antes de leer
  nada; repetido gana el último; con `--stdout` imprime en el idioma pedido; un reporte `en` sustituye al `es` en el
  mismo destino (mismo marcador). Sin `--lang` los bytes son los de antes.
- Etiquetas cerradas del lector traducidas con tablas cerradas por idioma (`_labels`, `_cell`; los nombres de
  conjunto sin paréntesis solo en columnas de conjunto); `_code(text, t=None)` toma sus marcadores de vacío y de no
  cadena del catálogo. No cambian con el idioma: cifras, fechas, orden, marcador, `REPORT_SCHEMA`, claves del pie
  (`report_schema`, `herramienta`, `ultima_version_verificada`, `proyecto`), destinos, nombres del usuario, mensajes
  de la CLI e `inspect` (en español). Lector y agregado sin cambios.
- Pruebas: golden `tests/usage_golden_en.json` (mismos cinco escenarios y receta que el del español),
  `ReportGoldenEn`, `ReportCatalogCoverageEn`, `ReportCatalogEn`, `ReportLang`, `LangOption` (CLI) y
  `LangPrivacyEndToEnd` (bordes). `ReportTextsOutsideCatalog` baja a 7 excepciones (`integrado`, `(no cadena)` y
  `(vacio)` pasan al catálogo). Suite: 1790 pruebas, 367 saltadas (364 contra pwsh y 3 de la rama POSIX).
- Límites: el reporte `en` es traducción; las claves del pie siguen en español; `argparse` repite en stderr los
  argumentos desconocidos (también `inspect --lang X`, ya ocurría antes); `lbl_other_version` no existe porque
  `versions_seen` es numérico. El efecto con un `~/.claude` real no se verificó (V2 del propietario).

### Añadido (Fase 5, T5)

- Catálogo de textos del reporte de uso en `tools/usage_report.py`: `LANGS = ("es",)`, `DEFAULT_LANG = "es"` y
  `CATALOG` inmutable (`MappingProxyType` en dos capas; 120 claves por idioma, mismo juego de claves, tuplas
  y marcadores `%d`/`%s`/`%%` con la misma forma). Los 28 generadores internos, de `_legend` a
  `render_global_report`, reciben el catálogo ya resuelto `t` y leen `t["clave"]`. Las constantes de texto del
  módulo (`HOW_TO_READ`, `PRIVACY_NOTES`, `NOTE_*`, `LEGEND_SMALL`, `UNKNOWN_WARNING`, `GLOBAL_*`) quedan como
  alias de compatibilidad. Sin estado global mutable; firmas públicas sin cambio; sin `--lang` ni parámetro
  `lang` (es de T6). El reporte en español no cambia.
- Golden `tests/usage_golden_es.json` (5 escenarios, proyecto y global), generado con la herramienta anterior al
  refactor y comparado byte a byte; se construye con `VERIFIED_MAX` fijado en `2.1.326` mediante `mock.patch`,
  así subir `VERIFIED_MAX` no lo rompe. La receta de regeneración está en `tests/test_usage_report.py`.
- Pruebas nuevas: `ReportGoldenEs`, `ReportCatalog`, `ReportTextsOutsideCatalog` (caso 33, con `ast`: ningún texto
  fijo fuera del catálogo salvo 10 excepciones justificadas), `ReportCatalogCoverage` (paridad entre idiomas,
  toda clave se usa, cada texto cambia algún escenario del golden) y una más. Se modificó una prueba existente
  por necesidad: la lista blanca `ReportPurity.REACHABLE` (cinco nombres quitados; `CATALOG`, `DEFAULT_LANG`,
  `_ES` y `_ES_HOW_TO_READ_COMMON` agregados) y se podaron entradas muertas de `GlobalPurity`.
- Mutaciones: 16 de `forge` y 10 de `auditor` murieron. `auditor`: sin Critical; 2 Important (el golden dependía
  de `VERIFIED_MAX`; documentación de cierre) resueltos; Minor corregidos. `shield`: no aplica (sin entrada de
  usuario nueva; interviene en T6, que agrega `--lang`).
- Pendiente para T6: las etiquetas del lector que van por `_code` (`(otro agente)`, `integrado`, `sin-meta`,
  `WARN_*`, `RANGE_*`, `READ_QUALITY_LABELS`, `OTHER_*`, `(vacio)`/`(no cadena)`) no están en el catálogo y se
  traducirán con tabla cerrada; `REPEAT_LIMITATIONS` y `SKILL_LIMITATIONS` se referencian, no se copian; el
  catálogo `en` debe tener las mismas 17 entradas y el mismo orden en `q_problems`.
- Pruebas: 1735 pruebas, 367 saltadas (364 contra pwsh y 3 de la rama POSIX del reporte de uso); unos 48 minutos.

### Añadido (Fase 5, T4)

- Sólo pruebas: `install.ps1` no cambió. 10 `test_f5t4_*` en `tests/test_install.py` y los helpers `f5t4_repo`,
  `f5t4_state_by_path` y `f5t4_split`.
- Cubren la interacción alias, nivel y carpeta de planes con el repositorio real (nueve alias, niveles 5 y 3,
  ningún nombre de rol residual; las 6 permutaciones del orden alias/planes/nivel contra la salida instalada,
  con `segment_problems` vacío como condición previa), la celda del rol en `model:`/`effort:` y `Ajuste:` con la
  ruta de destino, y `-DryRun` sobre una instalación existente.
- Cambios de carpeta (K1 a K3: agregada, cambiada, quitada): `ACTUALIZAR`, nunca `MODIFICADO` sobre un destino
  intacto, con y sin alias; el repositorio real da 3 `ACTUALIZAR` y 9 `IGUAL`. K4: edición a mano, exit 3 con sus
  frases en orden y `-Force`. K5: estado ilegible, vacío, de esquema 99 o ausente, nunca `ACTUALIZAR`. K6:
  reinstalar lo mismo no cambia nada, ni línea nueva salvo `Planes:`.
- También: alias quitados con carpeta (huérfanos intactos, el estado vuelve al esquema 2) y la configuración
  nunca escrita ni respaldada con alias, nivel y carpeta.
- Mutaciones: 13 de `forge` murieron y `auditor` verificó 4 más. `auditor`: sin Critical ni Important; Minor
  corregidos (constante muerta, caso 17 listaba la carpeta equivocada, rama duplicada, K6 comparado con la salida
  sin `plans_dir`). Abiertos a propósito (Minor, aserciones opcionales): respaldo del estado y de los otros nueve
  archivos en K1 a K3 del repo real, aserto redundante del esquema 2, respaldo del estado ilegible con `-Force`
  final en K5. `shield`: no aplica (sin código de producción; la interacción ya la revisó en T3).
- Pruebas: 10 `test_f5t4_*`. Suite: 1715 pruebas, 367 saltadas (364 contra pwsh y 3 de la rama POSIX del reporte
  de uso).

### Añadido (Fase 5, T3)

- `plans_dir` se APLICA al instalar. Funciones puras con autocomprobación `Get-PlansMatchIndexes`,
  `ConvertTo-PlansText` y `ConvertTo-PlansBytes` reemplazan el literal `docs/plans/` por `<carpeta>/` en
  `agents/atlas.md`, `rules/agentes.md` y `docs/agentes.md`: límite izquierdo (no lo precede ninguno de
  `A-Za-z0-9_./-`) y una sola pasada. Un literal en el frontmatter de un agente da exit 1 (`... referencia a la
  carpeta de planes en el frontmatter. No se escribio nada.`); la función revalida la carpeta con el motivo fijo
  `la carpeta de planes no es valida`.
- Bloque `# Planes:` entre el bucle de `$aliasBytes` y `# Nivel:` (`# Nivel:` sin editar). Orden: alias, planes,
  nivel. Sin carpeta efectiva (sin la clave o `docs/plans`) no se llama a la transformación y bytes y salida son
  idénticos a los de antes. El hook no se transforma; frontmatter y `hooks:` intactos.
- Guarda temporal de T2 retirada. `$verifyWhat` con carpeta efectiva: `lo esperado para el nivel N y la carpeta de
  planes` (con alias, `... N, los alias y la carpeta de planes`). Hash, clasificación y `written` del estado van
  sobre el texto transformado.
- El eco `Planes:` pasa por `Format-Safe` (cierra el Low abierto en T2).
- Límites anotados en «Límites del instalador» del README: reemplazo textual sólo en los tres textos; no mueve ni
  crea carpetas ni toca planes ya escritos ni el `CLAUDE.md` del usuario; la carpeta es por `-Target`; con carpeta
  efectiva la copia inversa `~/.claude` a repo no vale; los bytes con carpeta no los cubre el hash del manifiesto;
  no hay «carpeta anterior» en la salida; un defecto del origen da exit 1 sólo con carpeta efectiva, también en
  `-DryRun`.
- Efecto en un Claude Code real (que `atlas` use la carpeta): NO verificado (G1 del propietario).
- `auditor` y `shield`: sin Critical ni Important de código; Lows y Minors corregidos (comentarios y 4 bordes del
  límite izquierdo en el fixture).
- Pruebas: 37 `test_f5t3_*`. Suite: 1695 pruebas, 357 saltadas (354 contra pwsh y 3 de la rama POSIX del reporte
  de uso).

### Añadido (Fase 5, T2)

- `install.ps1` lee la clave `plans_dir` de `<Target>/synclayer-config.json` en la lectura única de la
  configuración (la lista cerrada de claves de la raíz pasa a `level`, `aliases` y `plans_dir`) y la valida con
  `Get-PlansDirProblem` (L1 a L5: cadena; de una a cuatro carpetas en minúsculas separadas por `/`; hasta 64
  caracteres; sin nombres de dispositivo de Windows; sin nombres de rol). La validación va después de la tabla
  de alias y antes de leer el estado y de escribir: exit 1 también con `-DryRun`. Los mensajes llevan un motivo
  fijo, nunca el valor.
- Línea `Planes: <valor>` sólo si la carpeta efectiva (válida y distinta de `docs/plans`) existe.
- Guarda temporal: con carpeta efectiva, tras `Planes:` sale con exit 1 y `error: la carpeta de planes aun no se
  puede aplicar en esta version. No se escribio nada.` (también en `-DryRun`). La retira T3.
- Sin la clave, o con `docs/plans`, la salida es idéntica a la de antes byte a byte.
- Medido en Windows PowerShell 5.1: con `plans_dir` repetido gana la última, sin aviso; cualquier `__type`,
  también dentro de un valor, da `clave desconocida: __type` (por eso `docs/a__type` se rechaza). Anotado en
  «Límites del instalador» del README, que además gana la sección «Carpeta de planes (`plans_dir`)».
- `auditor` y `shield`: sin Critical ni Important. Abiertos a propósito (Low/Minor): el eco de `Planes:` sin
  `Format-Safe` (el valor ya pasó la regex), la clave repetida sin aviso y dos pruebas que podrían comparar más
  (caso 10, variante sin nivel; caso 17, sin comprobar el exit).
- Pruebas: 22 nuevas (3 estáticas y 19 `test_f5t2_*`). Suite: 1663 pruebas, 342 saltadas (320 de `install.ps1`
  contra pwsh, 19 de la clase contra pwsh de T2 y 3 de la rama POSIX del reporte de uso).

### Añadido (Fase 5, T1)

- `install.ps1` define tres constantes sin uso junto a `$AliasRoles`: `$PlansDirDefault` (`docs/plans`),
  `$PlansDirPattern` (de una a cuatro carpetas en minúsculas separadas por `/`, con `\z`) y
  `$PlansDirMaxLength` (64). El instalador se comporta igual que antes (10 escenarios comparados byte a byte
  con la base).
- `tests/plans_ref.py`: referencia independiente en Python (validación por segmentos, transformación con
  búsqueda manual y autocomprobación, composición con `aliases_ref` y `levels_ref` en cualquier orden, lectura
  de las tres constantes del script, inventario, zonas y comprobación de segmentos `<segmento>/plans/`).
- `tests/test_plans.py`: 43 pruebas (casos 1 a 9 y 31 del plan), sin PowerShell.
- Plan 3.1.4 y caso 8 corregidos: un alias puede crear o destruir el literal `docs/plans/` en general; hoy no
  ocurre en los once textos y el inventario falla si aparece otra forma `<segmento>/plans/`. La conmutación del
  caso 8 vale sólo mientras esa comprobación pase.
- `auditor`: sin Critical; 1 Important de prueba (la aserción de CRLF dependía de `autocrlf`) y 9 Minor,
  corregidos.
- Nada se aplica todavía: no existe la clave `plans_dir` ni la carpeta configurable.
- Pruebas: 1622 pruebas, 323 saltadas (320 de `install.ps1` contra pwsh y 3 de la rama POSIX del reporte de
  uso); las 43 nuevas no tienen duplicado contra pwsh.

### Añadido (alias, Fase 4)

Resumen de la Fase 4 (plan `docs/plans/2026-11-22-fase4-nombres-configurables.md`); el detalle por task sigue
en las entradas T1 a T7 de abajo. Fase cerrada en la rama `feat/nombres-configurables` (T1 a T8 y cierre; ver
la entrada del cierre más abajo). Siguen pendientes del propietario G1/V1 (efecto de los alias en Claude Code
real, caso P10) y V2 (aplicar los alias a su `~/.claude`).

- Cada uno de los nueve agentes puede llevar un alias en la clave `aliases` de
  `<Target>/synclayer-config.json`. Al reinstalar, el instalador escribe el agente en `agents/<alias>.md` con
  `name: <alias>` y reemplaza el nombre del rol por el alias (minúscula, Capitalizada, MAYÚSCULAS y
  `@agent-<rol>`, con límite de palabra) en `description:` y cuerpo de los nueve agentes y en
  `rules/agentes.md` y `docs/agentes.md`. El hook no se transforma y los bloques `hooks:` quedan byte a byte.
  El repositorio conserva los nombres originales. Sin alias, los bytes y la salida son los de siempre.
- La tabla se valida entera antes de escribir (V1 a V8; exit 1, también con `-DryRun`): minúsculas, letra
  inicial, `[a-z0-9_-]` y hasta 64 caracteres; ni palabras de YAML, ni nombres de dispositivo de Windows, ni
  los nueve nombres reservados (los siete integrados, `fork` y `output-style-setup`: lista cerrada), ni el
  rol de otro agente, ni repetidos, ni un rol como palabra, ni una ruta del manifiesto.
- El instalador separa el rol de la ruta de destino; el estado pasa a esquema 3 (`dest` en todas las
  entradas, hasta 74 caracteres) sólo si algún destino difiere del rol, y vuelve a esquema 2 sin alias. El
  archivo con el nombre anterior no se borra: sale `HUERFANO` con un aviso por stderr, una vez.
- Documentación (T8): `README.md` gana la sección «Alias» (formato, reglas, qué se renombra, probar y
  cambiar, tabla de situaciones, qué no está verificado) y actualiza «Instalación» (línea `Alias:`, estado
  `HUERFANO`, esquema 3, exit 1 y frase del exit 3), «Límites del instalador» (reemplazo textual, límite de
  palabra, reservados cerrados, agente propio con el mismo `name:` en el caso P10, colisiones, `dest` de 74,
  laxitud de `Get-Prop` según P11), «Límites del reporte de uso» (un agente con alias sale como
  `(otro agente)`), «Dos copias», «Estructura» y «Pruebas». `CLAUDE.md` suma el contrato con las pruebas y los
  puntos no obvios. `docs/agentes.md` gana «Cambiar el nombre de un agente» sin nombres de rol como ejemplo (se
  transformaría al instalar). El backlog anota el estado de la Fase 4 y la tarea de `Get-Prop` (P11) para
  después de la fase.
- No verificado: con alias reales el efecto en Claude Code real (que se invoque por el alias, `_` y `-` en
  `name:`, el caso de dos archivos con el mismo `name:`, la recarga en caliente) lo comprueba el propietario
  en G1/V1. Ningún documento lo da por probado.
- Pruebas: 1579 pruebas, 323 saltadas (320 de `install.ps1` contra pwsh y 3 de la rama POSIX del reporte de
  uso).

### Corregido

- Prueba frágil `test_no_object_reprs_in_any_output` (reporte de uso): buscaba `0x` suelto y fallaba al azar
  cuando la carpeta temporal contenía `0x`. Ahora busca el patrón de un repr de objeto; se añaden 2 pruebas
  deterministas.
- `com0` y `lpt0` pasan a ser nombres de dispositivo reservados: `$AllowedPattern` de `install.ps1` y `ALLOWED`
  de `tools/build_manifest.py` usan `com[0-9]` y `lpt[0-9]`. Un alias `com0` o `lpt0` da exit 1, y un
  manifiesto con `agents/com0.md` también.

### Añadido (Fase 4, cierre)

- `sentinel`: suite de 1571 pruebas en verde y los 61 casos de la sección 3.11 del plan cubiertos; 4 pruebas
  `test_f4c1_*` nuevas, comprobadas con mutaciones.
- `shield` sobre el cambio completo: sin hallazgos Critical, High ni Medium; 3 Low.
- `auditor` sobre el cambio completo: sin Critical; el Important de los conteos de pruebas, corregido.
- Documentación: el límite del estado (integridad, no autenticidad) cubre también `dest`; las referencias por
  nombre que escribe el usuario incluyen las instrucciones en texto libre; la fila de la tabla de situaciones
  «volver a un nombre anterior» se generaliza.
- No verificado: G1/V1 (efecto de los alias en Claude Code real, caso P10) y V2 (aplicar los alias al
  `~/.claude` del propietario) siguen pendientes.
- Pruebas: 1579 pruebas, 323 saltadas (320 de `install.ps1` contra pwsh y 3 de la rama POSIX del reporte de
  uso).

### Añadido (Fase 4, T7: huérfanos por cambio de nombre y frase extra del exit 3)

- Cada fila `HUERFANO` lleva `RenamedTo`: el destino actual del rol si el rol de la entrada previa sigue en el
  manifiesto; si no, es un huérfano clásico.
- Un huérfano por cambio de nombre da un aviso por stderr, uno por archivo, sólo si el archivo existe
  (`File.Exists`; nunca se abre, respalda ni borra), en `-DryRun` y en ejecución real, sin cambiar el exit code.
- La nota por stdout «ya no están en el manifiesto» sale ahora sólo si hay algún huérfano clásico (texto sin
  cambio).
- Exit 3: se añade «Si el archivo es un agente tuyo con el mismo nombre que un alias, elige otro alias.» sólo si
  algún `MODIFICADO` está en una ruta con alias (destino distinto del `path`), antes de la frase final de
  `model:`/`effort:`, que sigue siempre al final.
- Sin alias la salida es idéntica a la base (comparada byte a byte en 14 escenarios). `synclayer-config.json`
  nunca se escribe ni se respalda.
- Pruebas: 19 `test_f4t7_*` (S1 a S12, casos 50 a 53) y aserciones nuevas en el caso 20 de T3.
- No verificado: con alias reales el efecto en Claude Code real lo comprueba el propietario en G1/V1.
- Pendiente (lo cerró T8): documentación final y límites de alias y frontmatter.
- Pruebas: la suite pasa a 1569 pruebas, 319 saltadas (316 de `install.ps1` contra pwsh y 3 de la rama POSIX del
  reporte de uso).

### Añadido (Fase 4, T6: alias con niveles, repositorio real y `-DryRun`)

- Pruebas de los alias con los niveles, del repositorio real con nueve alias y de `-DryRun` (casos 41 a 46,
  `test_f4t6_*`). Con alias, `model:` y `effort:` salen de la celda del rol, no del destino, y `Ajuste:` lleva la
  ruta de destino.
- Repositorio real con nueve alias en los niveles 5 y 3: 13 archivos (12 gestionados + estado) y ningún nombre de
  rol en los once textos salvo `escribe`, `escriben`, `describe`, `reescribe` y `sobrescribe`. `-DryRun` con alias
  no escribe nada. El hook sale con el hash del manifiesto y los `hooks:` de `sentinel`, `auditor`, `shield` y
  `debugger` quedan intactos. Una verificación posterior alterada da exit 4.
- Caso 46: regresión de la salida del nivel 5 sin alias, idéntica byte a byte a la de antes de la fase (golden
  embebido `F4T6_GOLDEN`, calculado con el instalador anterior a la fase; normaliza las rutas temporales también
  en su forma escapada no ASCII).
- Único cambio de código: `$verifyWhat` con tabla efectiva no vacía dice `lo esperado para el nivel N y los alias`
  (también en el nivel 5: `lo esperado para el nivel 5 y los alias`). Sin tabla efectiva (vacía o alias igual al
  rol) los textos no cambian. Cierra el pendiente de T5.
- Revisiones: `auditor` sin Critical ni Important (Minor y Low corregidos); `shield` sin hallazgos de ninguna
  severidad. Sin alias, la salida es idéntica a la base en 14 a 15 escenarios por revisor.
- No verificado: con alias reales el efecto en Claude Code real lo comprueba el propietario en G1/V1.
- Pendiente (la nota de huérfanos y la frase extra del exit 3 las cerró T7): documentación final y límites de
  alias y frontmatter (T8).
- Pruebas: la suite pasa a 1531 pruebas, 300 saltadas (297 de `install.ps1` contra pwsh y 3 de la rama POSIX del
  reporte de uso).

### Añadido (Fase 4, T5: transformación de textos y activación de los alias)

- `install.ps1` aplica los alias de punta a punta. Funciones puras nuevas con autocomprobación: `New-AliasRegex`,
  `ConvertTo-AliasText`, `Test-AliasDescriptionLine` y `ConvertTo-AliasBytes`. El bloque `# Alias:` calcula
  `$destRel` desde la tabla efectiva y `$aliasBytes` (bytes con alias de los nueve agentes, de
  `rules/agentes.md` y de `docs/agentes.md`); `# Nivel:` parte de `$aliasBytes` y busca la celda por rol. El
  alias nunca entra en la regex (sólo las formas de los roles, escapadas) y rige el límite de palabra E1.
  `hooks/agent_guard.py` no se transforma y los bloques `hooks:` quedan byte a byte.
- Se retiró la guardia temporal de T2 y sus dos pruebas; las pruebas de T2 afines se ajustaron sin debilitarlas.
- Un frontmatter defectuoso con alias da exit 1 en ambos modos (también `-DryRun`), sin escribir nada, y el
  mensaje nombra el rol. Con alias se exige ASCII imprimible en todo el frontmatter y que la línea tras `name:`
  sea `---` o `clave:`. La transformación recorre los nueve agentes aunque sólo uno tenga alias: un defecto en
  uno sin alias también detiene. Un agente sin cuerpo y sin LF final se instala.
- Sin alias efectivo no se llama a la transformación y la salida es idéntica a la base (13 + 11 + 17
  escenarios, 0 diferencias).
- Revisiones: `auditor` sin Critical ni Important (4 Minor corregidos); `shield` sin Critical, High ni Medium
  (Low de frontmatter corregido; Low de `$verifyWhat` queda para T6).
- No verificado: con alias reales activos el efecto en Claude Code real (renombrar un agente, `effort:`, caso
  P10) lo comprueba el propietario en G1/V1.
- Pendiente (`$verifyWhat` lo cerró T6): `$verifyWhat` dice «el manifiesto» con alias en nivel 5; frase extra del exit 3 y aviso de
  huérfano por cambio de nombre (T7); frontmatter y límites de alias documentados en T8. Límite aceptado: con
  clave repetida en la tabla gana la última, sin aviso (heredado de T2).
- Pruebas: casos 32 a 40 y 56 del plan (`test_f4t5_*`). La suite pasa a 1512 pruebas, 291 saltadas (288 de
  `install.ps1` contra pwsh y 3 de la rama POSIX del reporte de uso).

### Añadido (Fase 4, T4: rol separado de la ruta de destino y estado con esquema 3)

- `install.ps1` separa el rol (`$rel`: clave de manifiesto, niveles, `$outBytes` y `$outHash`, mensajes de nivel)
  de la ruta de destino (`$destRel[$rel]`: leer, escribir, respaldar, verificar y clasificar contra
  `prevByDest`) en los Pasos 4 a 9. El bloque `# Alias:` calcula `$destRel`; en producción es siempre
  identidad, porque la guardia temporal de T2 sigue y la retira T5. El ancla `# Alias:` es ahora la línea
  «# Alias: fin del bloque...», tras el cálculo y antes de `Get-DestRelProblem`.
- Función nueva `Get-DestRelProblem` (D1 a D7, defensa en profundidad): exit 1 antes de escribir, también en
  `-DryRun`, y el mensaje nombra el rol, no la ruta. Las filas `HUERFANO` llevan `Path = $null`.
- `ConvertTo-StateBytes` escribe el esquema 2 con identidad y el esquema 3 (`dest` en todas las entradas) si
  algún destino difiere del rol. Con identidad, los bytes de destino, el estado y la salida son idénticos a los
  de la base (comparados en 16 escenarios de `forge` y 17 de `auditor`, 0 diferencias).
- Revisiones: `auditor` sin Critical ni Important (2 Minor corregidos con pruebas); `shield` sin Critical, High
  ni Medium (2 Low aceptados: `$row.Dest` sin `Format-Safe`, hoy no explotable, y un TOCTOU preexistente).
- Pruebas: casos 26 a 31 del plan (`test_f4t4_*`) y 4 pruebas de límite 74/75 y de manifiesto. La suite pasa a
  1479 pruebas, 275 saltadas (272 de `install.ps1` contra pwsh y 3 de la rama POSIX del reporte de uso).

### Añadido (Fase 4, T3: lectura del estado con esquema 3 y huérfanos)

- `install.ps1` lee el estado con esquema 3: cada entrada puede llevar `dest`, la ruta real de destino de ese
  rol (en la Fase 4, `agents/<alias>.md`). Un `dest` distinto de `path` debe ser `agents/<alias>.md` de hasta
  74 caracteres, único y sin coincidir con el `path` de otra entrada ni con una ruta del manifiesto actual; un
  estado con esquema 3 inválido, o con la clave `dest` en esquema 2, se trata como ausente y nunca produce
  `ACTUALIZAR` ni `HUERFANO`. La validación usa `HashSet` ordinales (con listas tardaba 304 s con 2000
  entradas) y todos los mensajes del estado y del manifiesto se recortan con `Format-SafeShort`.
- La clasificación usa `prevByDest` (lo escrito, por ruta de destino) y el huérfano es el destino previo que
  ya no es destino actual. Con estados de esquema 1 y 2 el resultado es idéntico al de antes. El instalador
  todavía escribe el esquema 2 y no aplica alias; ningún camino usa `dest` para escribir, respaldar o borrar.
- Enmienda E3 del plan (aprobada tras T3): las reglas de `dest` (colisión con el manifiesto, tope de 74
  caracteres, validación ordinal) y la situación S14 (el repositorio añade un agente con el nombre de un alias
  ya instalado: el estado se trata como ausente y hace falta `-Force`). Punto abierto P11: `Get-Prop`
  desenrolla listas de un elemento (laxitud heredada de las Fases 1 y 3).
- Pruebas: casos 20 a 25 y 59 a 61 del plan; `tests/aliases_ref.py` gana la referencia independiente del estado
  con esquema 3.

### Añadido (Fase 4, T2: clave `aliases` del archivo de configuración)

- `install.ps1` acepta la clave opcional `aliases` (objeto rol a alias) en `<Target>/synclayer-config.json`,
  junto a `level`; cualquier otra clave sigue dando exit 1. La lectura sigue siendo única y la validación
  de la tabla entera ocurre antes de escribir nada, también en `-DryRun`: el alias va en minúsculas,
  empieza por letra, usa sólo `[a-z0-9_-]` y hasta 64 caracteres; no puede ser una palabra que YAML no lee
  como cadena, un nombre de dispositivo de Windows, un agente integrado de Claude Code (los siete de la
  documentación más `fork` y `output-style-setup`, la lista es cerrada), el rol de otro agente, un alias
  repetido, contener un rol como palabra, formar un ciclo ni coincidir con una ruta del manifiesto. Un alias
  igual al propio rol se descarta sin error. Los mensajes nunca contienen el valor de un alias inválido.
- La salida muestra una línea `Alias: <rol> -> <alias> (agents/<alias>.md)` por alias efectivo. **Guardia
  temporal:** una tabla efectiva válida y no vacía termina con exit 1 («los alias aun no se pueden aplicar
  en esta version») antes de escribir; la retira T5. Sin `aliases`, o con una tabla efectiva vacía, la salida
  y los bytes son idénticos a los de antes.
- Enmienda E2 del plan (aprobada tras T2): `$ReservedAliases` pasa de siete a nueve nombres y V8 compara el
  destino de toda alias efectiva con todas las rutas del manifiesto, esté o no el rol de origen. Punto
  abierto P10: un agente propio del usuario con el mismo `name:` que un alias.
- Pruebas: casos 9 a 19 y 57 y 58 del plan, comparados con la referencia independiente
  `tests/aliases_ref.py`; una prueba de comportamiento fija que la configuración se lee una sola vez.

### Añadido (Fase 4, T1: listas cerradas del alias y referencia independiente)

- `install.ps1` lleva tres listas cerradas para los alias de agentes, todavía sin uso (el instalador se
  comporta igual que antes): `$AliasRoles` (los nueve roles), `$ReservedAliases` (nombres de agentes
  integrados de Claude Code que un alias no puede pisar) y `$YamlWords` (palabras que YAML no lee como
  cadena).
- `tests/aliases_ref.py` es la referencia independiente en Python de lo que el instalador hará con los alias:
  validación de la tabla, las tres formas del nombre (minúscula, Capitalizada, MAYÚSCULAS) y reemplazo en
  una sola pasada con límite de palabra. `tests/test_aliases.py` la prueba y fija el inventario de cada
  rol en los once textos que se instalan.
- Enmienda E1 del plan: al implementar T1 se vio que contar todo byte alto como letra dejaba sin reemplazar
  `SENTINEL` y `AUDITOR` pegados a comillas angulares en `docs/agentes.md`. Ahora una letra es
  `[A-Za-z0-9_]` o una letra latina acentuada real (secuencia UTF-8 `C3 80` a `C3 BF`) y el resto, comillas
  angulares, signos de interrogación, rayas, espacio duro y marcas combinantes, es límite. Límites
  reconocidos: `×` y `÷` cuentan como letra y las letras fuera de U+00C0 a U+00FF son límite.
- Plan y exploración: `docs/plans/2026-11-22-fase4-nombres-configurables.md` y
  `2026-11-22-fase4-nombres-exploracion.md`: la identidad de un subagente es su `name:`; las referencias por
  nombre del usuario (`Agent(nombre)`, `permissions.deny`, matchers de hooks, `--agent`) se romperían al
  renombrar.

### Añadido (Fase 3, cierre: T7)

Estado final de la fase de esfuerzo configurable (plan `docs/plans/2026-11-20-fase3-esfuerzo-configurable.md`).
La documentación (T7) está completa; el cierre (`sentinel`, `shield`, `auditor`) se hizo.

- Niveles 1 a 5 en `<Target>/synclayer-config.json` (campo `level`, sin archivo = 5). El nivel 5 es el
  repositorio; del 1 al 4 el instalador escribe el `model:` y el `effort:` de `atlas`, `forge`, `sentinel`,
  `scribe`, `scout` y `oracle` según la tabla del README. `auditor`, `shield`, `debugger` y el resto quedan
  con los bytes del origen.
- Estado de esquema 2 (hash del origen, hash de lo escrito y nivel por archivo) con migración desde el
  esquema 1; la clasificación compara con lo que se escribiría y con lo ya escrito.
- Renderizado por líneas que falla cerrado ante un frontmatter que no entiende; avisos por `stderr` de las
  dos variables de entorno que anulan el nivel; `Nivel anterior:` y la frase del exit 3; transiciones de
  nivel, ediciones a mano y `-Force` con pruebas.
- Límites documentados en el README («Niveles» y «Límites del instalador»): el hash del manifiesto no cubre
  los bytes renderizados, la sintaxis laxa de PowerShell 5.1, el estado desfasado tras un fallo parcial y
  el efecto real de `effort:` sin verificar. No hay medición de ahorro ni de calidad por nivel.
- Del propietario, pendientes y fuera del conteo: la compuerta G1 (comprobar `effort:` en Claude Code real)
  y V1 (recarga en caliente de los agentes).

### Añadido (Fase 3, T5: cambios de nivel, ediciones a mano y `-Force`)

- Tras `Nivel:`, el instalador imprime `Nivel anterior: M` sólo cuando el estado previo es válido, todas
  sus entradas tienen el mismo nivel M y M es distinto del nivel actual.
- El mensaje del exit 3 (`MODIFICADO` sin `-Force`) termina con la línea `Si cambiaste model: o effort: a
  mano, usa synclayer-config.json.` Se añade siempre que hay exit 3, también cuando el único `MODIFICADO`
  no tiene `model:` (el hook) o cuando se perdió el estado (entonces el arreglo es `-Force`).
- Comportamiento verificado con pruebas (casos 31 a 37 del plan): cambiar de nivel con archivos intactos y
  estado válido es `ACTUALIZAR` (con respaldo de la versión y del estado anteriores), nunca `MODIFICADO`;
  una edición a mano es `MODIFICADO` en cualquier nivel y archivo, también en los fijos, con exit 3 y sin
  escribir nada sin `-Force` (con `-Force` se respalda la versión local); con estado ilegible, ausente o de
  esquema desconocido, lo que coincide con lo esperado es `IGUAL` y lo que difiere `MODIFICADO`, nunca
  `ACTUALIZAR`; un estado de esquema 1 intacto con nivel 3 es `ACTUALIZAR` y migra a esquema 2.
- Límite nuevo: tras un fallo parcial (exit 1 o 4 a mitad de la copia) el estado no se reescribe y queda
  desfasado; si luego se cambia de nivel, los archivos ya copiados salen `MODIFICADO`. Hay que repetir la
  instalación con el mismo nivel antes de cambiarlo; restaurar a mano un estado viejo tiene el mismo
  efecto. Quien puede escribir el estado puede forjar `written` (aceptado por el modelo de amenazas).
- T7 sigue abierta hasta el cierre de la fase.

### Añadido (Fase 3, T4: renderizado y aplicación de los niveles 1 a 4)

- Un nivel de 1 a 4 válido **se aplica**: para `atlas`, `forge`, `sentinel`, `scribe`, `scout` y `oracle`
  el instalador escribe en el destino el `model:` y, según la tabla (`$LevelRows`), el `effort:`.
  `auditor`, `shield`, `debugger`, el hook, `rules/agentes.md`, `docs/agentes.md` y el resto quedan con los
  bytes del origen. El nivel 5 es el repositorio y no se renderiza. La guardia temporal de T3 se retiró.
- La salida muestra `Nivel: N (...)` en todos los niveles y, con 1 a 4, líneas
  `Ajuste: agents/<nombre>.md  model: <modelo>  effort: <esfuerzo>` tras `Resumen:`. Con `-DryRun` muestra
  el plan y no escribe.
- El renderizado falla cerrado: exit 1 antes de escribir (también en `-DryRun`) con
  `error: no se puede aplicar el nivel N a agents/<nombre>.md: <motivo>. No se escribio nada.` si el
  frontmatter del origen de un agente que se renderiza no tiene cierre, no tiene `model:` o lo repite,
  repite `effort:`, trae BOM, empieza por una línea en blanco, tiene un retorno de carro suelto o un
  tabulador, tiene un `model:` que no es un escalar simple o un `effort:` con comentario o continuación,
  tiene `---` con espacios finales o una línea `...`, o falla la autocomprobación estructural. El mismo
  defecto no detiene el nivel 5 ni a un agente fijo.
- La clasificación compara con `outHash` (lo que se escribiría para el nivel) y con `written` (lo que
  escribió la instalación anterior): cambiar de nivel con archivos intactos es `ACTUALIZAR` (con respaldo),
  reinstalar el mismo nivel es `IGUAL` y una edición a mano es `MODIFICADO` (exit 3 sin `-Force`). El estado
  guarda `written` y `level` por archivo. Con el nivel 5 la salida es la de siempre («coinciden con el
  manifiesto»); con 1 a 4, los Pasos 7 y 8 dicen «lo esperado para el nivel N».
- El estado de esquema 1 tiene lista cerrada de claves y `Read-State` lee una sola vez con tope.
- La compuerta G1 (comprobar en Claude Code real que `effort:` se reconoce) no se corrió: T4 se hizo sin
  ella por decisión del propietario. El efecto real de `effort:` y de un valor no soportado sólo está
  verificado por la documentación. No hay medición de ahorro ni de calidad por nivel.
- Lo que T4 dejó pendiente (la línea `Nivel anterior:`, la frase del exit 3 y los casos 31 a 37) lo
  cerró T5, arriba.

### Añadido (niveles, Fase 3)

Resumen parcial de la Fase 3 (esfuerzo configurable por niveles, plan
`docs/plans/2026-11-20-fase3-esfuerzo-configurable.md`). Los niveles 1 a 4 se aplican (T4), sin la
compuerta G1. El detalle está en las entradas por task:

- T1, tabla de niveles de esfuerzo (24 filas, listas cerradas, validada al arrancar; misma tabla en el README).
- T2, estado del instalador con esquema 2 y migración desde el esquema 1.
- T3, lectura y validación de `<Target>/synclayer-config.json` y guardia temporal (retirada en T4).
- T4, renderizado y aplicación de los niveles 1 a 4.
- T5, cambios de nivel, ediciones a mano y `-Force` (`Nivel anterior:`, frase del exit 3, casos 31 a 37).
- T6, avisos de variables de entorno que anulan el nivel (adelantada a T4 y T5).
- T7 (abierta hasta el cierre de la fase), documentación: README (sección «Niveles», estado del
  instalador, límites), CLAUDE.md, `docs/agentes.md`, `rules/agentes.md` y el estado de la fase en el
  backlog.
- Pendiente: el cierre de la fase. No hay medición de ahorro ni de calidad por nivel.

### Añadido (Fase 3, T6: avisos de variables de entorno)

- `install.ps1` avisa por `stderr` cuando el nivel leído es 1 a 4 y el entorno del instalador trae, con
  valor no vacío, `CLAUDE_CODE_SUBAGENT_MODEL_FORCE` o `CLAUDE_CODE_EFFORT_LEVEL`, que anulan el `model:` y
  el `effort:` del frontmatter. Sólo imprime el nombre y un texto fijo, nunca el valor; no cambia el código
  de salida, no escribe nada y no define, cambia ni borra variables. Con nivel 5 no añade ninguna línea.
  El aviso va después de leer el nivel y antes de la guardia temporal de T3 (retirada en T4); el aviso sigue
  saliendo.
- T6 se adelantó a T4 y T5 por decisión del propietario (sólo depende de T3 en la práctica); las
  unidades de la fase siguen siendo 8.
- Pruebas: casos 38 y 39 de la Fase 3 y una prueba estática de que el script nunca define ni borra
  variables de entorno. `run_install` quita ambas variables del entorno heredado.
- Para T4: reescribir el comentario de la guardia y retirar `patch_out_guard` de las pruebas. Para T7,
  documentar que el aviso sólo mira el ámbito `Process` (una variable definida con `setx` y sin reiniciar
  la consola no avisa), que una variable de sólo espacios avisa y que `FORCE=0` también avisa aunque
  Claude Code quizá lo trate como inactivo (no verificado).

### Añadido (Fase 3, T3: archivo de configuración del nivel)

- `install.ps1` lee `<Target>/synclayer-config.json` (opcional): un único campo `level`, entero de 1 a 5.
  Sin archivo o con `{}` el nivel es 5. Lectura única con tope de 64 KiB sobre lo leído, UTF-8 estricto,
  rechazo de enlaces, junctions, carpetas y archivos bloqueados, claves de lista cerrada con
  comparaciones ordinales (también se rechaza `__type`, que `ConvertFrom-Json` de 5.1 descartaría en
  silencio). Cualquier problema sale con exit 1 antes de escribir nada, también en `-DryRun`. Ningún valor
  del archivo llega al estado ni al destino salvo el entero validado. El instalador no lo escribe, no lo
  respalda, no lo clasifica ni lo borra.
- La salida muestra `Nivel: N (...)` y el estado guarda el nivel leído. **Guardia temporal (retirada en T4):** un nivel 1 a 4
  válido terminaba con exit 1 («el nivel N aun no se puede aplicar en esta version») hasta que T4 aplique
  la tabla; así ningún commit acepta un nivel que no se escribe.
- Límites conocidos, para documentar en T7: PowerShell 5.1 acepta más que JSON estricto (comillas
  simples, claves sin comillas, `+3`, `03`); con una clave `level` repetida gana la última; entre la
  comprobación de enlaces y la apertura del archivo queda una carrera residual que exige escribir en
  `-Target`; `Format-Safe` no escapa la barra invertida; pwsh 7 no se verificó.
- Pruebas: casos 12 a 19 de la Fase 3 en `tests/test_install.py` y una prueba de la guardia.

### Cambiado (Fase 3, T2: estado del instalador con esquema 2)

- `install.ps1` escribe el estado `<Target>/synclayer-manifest.json` con esquema 2: por archivo, el hash
  del origen (`sha256`), el hash de lo escrito (`written`) y el `level` (hoy siempre 5, así que
  `written` es igual al origen). Lee los esquemas 1 y 2; el 1 se migra al reinstalar y se respalda.
- La clasificación compara el destino con lo que escribió la instalación anterior: igual al origen nuevo
  es `IGUAL`, igual a `written` es `ACTUALIZAR`, cualquier otro caso `MODIFICADO` (exit 3 sin `-Force`).
  Un estado no reconocido (esquema desconocido, hashes mal formados, claves de más, rutas fuera de lista o
  de más de 1 MiB) se trata como ausente y nunca produce `ACTUALIZAR`. Las comparaciones de claves y
  valores del estado son ordinales: un NUL o un guion blando no se confunden con la clave canónica.
- Los bytes de los doce archivos destino no cambian. `Read-Manifest` sigue exigiendo el esquema 1 en
  `install-manifest.json`. `docs/agentes.md` describe el estado nuevo y el manifiesto se regeneró.
- Pruebas: casos 6 a 11 de la Fase 3 en `tests/test_install.py`, las aserciones «estado igual al manifiesto»
  pasan a `assert_state`, y `tests/levels_ref.py` serializa el estado esperado.

### Añadido (Fase 3, T1: tabla de niveles de esfuerzo)

- `install.ps1` lleva la tabla nivel por agente (niveles 1 a 4, 24 filas de `$LevelRows`; el nivel 5
  es el repositorio) con listas cerradas de agentes, modelos y esfuerzos, y la valida al arrancar: una
  tabla rota sale con exit 1 sin escribir nada. Todavía no se usa para escribir: la instalación se
  comporta igual que antes. `auditor`, `shield` y `debugger` no están en la tabla.
- `README.md`: sección «Niveles» con la misma tabla entre marcadores; dice que es un orden razonado, no
  una medición, y no promete ahorro.
- `tests/levels_ref.py` y `tests/test_levels.py` (28 pruebas): igualdad celda por celda entre
  `install.ps1` y el README, reglas R1 a R5, asignación única de las variables de la tabla, validación al
  arrancar con PowerShell y una guarda contra promesas de ahorro reutilizable en la documentación.
- Plan y exploración: `docs/plans/2026-11-20-fase3-esfuerzo-configurable.md` y
  `2026-11-20-fase3-esfuerzo-exploracion.md`. Claude Code ya ofrece `effort:` por subagente con cinco
  niveles; modelo y esfuerzo son palancas distintas.

### Cambiado (reporte de uso, rendimiento C4)

- Lector de transcripciones más rápido sin cambiar la salida (bytes idénticos): buffer de lectura
  de 256 KiB, etiquetas de versión y modelo con caché LRU acotada en entradas (256) y con claves de hasta 64 caracteres, `_parse_ts` y `_token_tuple` sin
  trabajo redundante. En un árbol sintético de 558 MB, `global --all` baja de 18,8 s a 15,1 s (promedio de tres corridas alternadas, 19,7 % menos).
  Pruebas de equivalencia contra la implementación anterior y de tope de trabajo en
  `tests/test_usage_report_perf.py`. El resto del tiempo es lectura y `json.loads`, por byte.

### Añadido (reporte de uso, Fase 2)

- `tools/usage_report.py`: reporte de uso de subagentes a partir de las transcripciones locales
  (`python -B tools/usage_report.py <inspect|project|global>`). Se ejecuta desde el clon; no se
  instala ni lo toca el instalador. Compara llamadas, sesiones, tokens por llamada (mediana y p90),
  duración aproximada, herramientas, modelo real, versión de Claude Code y skills; no mide calidad
  ni costo ni afirma ahorro.
- Subcomandos `project` y `global`: escriben sólo en destinos fijos
  (`<project-dir>/.synclayer/usage-report.md` con `.synclayer/.gitignore` exactamente `*`, y
  `<claude-dir>/synclayer-usage.md`); no existe `--out`. Escritura por temporal aleatorio
  `O_EXCL` en la misma carpeta y `os.replace`, con `lstat` repetido antes del reemplazo, marcador
  leído de forma acotada, modo `0600`, UTF-8 sin BOM con LF y limpieza si algo falla; enlaces,
  junctions y destinos ajenos se rechazan. `--stdout` imprime bytes UTF-8. `--transcripts-dir`
  (repetible) sólo admite nombres de carpeta de `projects/`. Ventana de 30 días UTC, o
  `--since`/`--until`/`--all`. Códigos de salida 0, 1, 2 y 3 (130 con Ctrl+C); el 3 por esquema
  desconocido sale del lector sobre todos los archivos leídos, el 3 por más del 5 % de archivos
  dañados, de la agregación sobre la ventana.
- Privacidad: no copia mensajes, prompts, argumentos, rutas, nombres de carpeta ni
  identificadores de sesión; sí copia nombres de skill escritos por el modelo e ids de modelo que
  pasan listas cerradas o patrones (hasta 64 caracteres por celda). El global numera `proyecto 1..N` (sin hash) y es privado por defecto;
  el de proyecto muestra su alias, recalculable por quien conozca la ruta.
- Avisos de git por stderr (sin llamar a git): el global, si existe `.git` en `<claude-dir>` o una
  carpeta padre; el de proyecto, si el reporte ya está versionado (lee `.git/index`; no detecta el
  índice v4, sparse ni split). El mensaje final no imprime rutas salvo con `--show-paths`.
- Reporte de proyecto con «Carpetas de transcripciones leídas: N».
- `README.md`: secciones «Reporte de uso» y «Límites del reporte de uso» (Windows ACL y OneDrive,
  rama POSIX sin verificar, TOCTOU residual). `docs/agentes.md`: cómo usar el reporte.
- Siguientes: comprobaciones restantes de C4 del propietario y merge a `main`. El hook registrador
  `usage_logger.py` (T9) se retiró de la fase: `SubagentStop` no documenta tokens ni duración
  (consulta de `scout`, decisión en el plan).

### Añadido (Fase 2, T6)

- `tools/usage_report.py`: `render_global_report`, generador puro del reporte global comparativo:
  comparación por conjunto de agentes (SyncLayer, integrado, `plugin:<prefijo>`, otros) con las
  mismas columnas, skills, rangos de versión de Claude Code y sección fija «Qué compara y qué no».
  Los proyectos se numeran `proyecto 1..N` por volumen, sin hash ni alias (un alias sin sal se
  recalcula por diccionario); el prefijo de plugin de una skill sólo sale si coincide con un agente
  visto; los modelos se limitan a tramos de lista cerrada.
- El lector avisa si dos carpetas de proyecto dan el mismo alias.
- `docs/plans/2026-11-19-fase2-reporte-de-uso.md`: decisiones de T6 y los riesgos que T7 debe cubrir.

### Añadido (Fase 2, T5)

- `tools/usage_report.py`: `render_project_report`, generador puro (sin E/S ni reloj) del reporte de
  uso de un proyecto en Markdown: resumen, tablas por agente con columna `Conjunto`, tokens (suma,
  mediana y p90), duración y herramientas, modelo real, conjuntos, skills y versiones de Claude Code
  con el rango 2.1.310 a 2.1.327 marcado como dudoso, calidad de los datos, «Cómo leer estos
  números» y pie de privacidad. Barras de texto, texto en español con tildes, UTF-8 sin BOM.
- `docs/plans/2026-11-19-fase2-reporte-de-uso.md`: notas de la revisión de T5 para T6 y T7.

### Añadido (Fase 2, T4)

- `tools/usage_report.py`: conteo de uso de skills desde la sesión principal y los subagentes (sólo
  `name`, `id` e `input.skill`; nunca `input.args`), con nombres filtrados, conjuntos y agregación pura.
- Identificadores de llamada, sesión y agente con blake2b y clave aleatoria por ejecución; el orden y
  los desempates usan un ordinal de recorrido determinista (`seq`) para que el reporte sea idéntico
  entre ejecuciones.
- `docs/plans/2026-11-19-fase2-reporte-de-uso.md`: `CHK_TS` verificado con datos reales y notas para T5 a T7.

### Añadido (Fase 2, T3)

- `tools/usage_report.py`: agregación pura sin E/S (`aggregate_calls`, `make_window`, `distribution`):
  ventana UTC inclusiva de 30 fechas, mediana y p90 por rango más cercano, desglose de tokens por rango
  de versión de Claude Code (anterior a 2.1.310, 2.1.310 a 2.1.327, desde 2.1.328), repeticiones
  consecutivas inferidas con clave interna por agente, calidad de datos y avisos.
- El lector ya no cuenta como `usable` una llamada con todos sus ids repetidos, deduplica hardlinks
  por inodo dentro de `projects/` y libera los conjuntos de ids al terminar.

### Añadido (Fase 2, T2)

- `tools/usage_report.py`: lector defensivo de subagentes (`read_calls`, `CallRecord`): deduplicación
  por `message.id` dentro y entre archivos, hardlinks de Claude Code aceptados con contador aparte,
  conteos por archivo (un archivo omitido a mitad de lectura no deja líneas contadas), tipo de agente
  por lista cerrada y conjuntos `SyncLayer`, `integrado`, `plugin:<prefijo>`, `otros` y `sin-meta`,
  exit 3 ante esquema desconocido o más del 5 % de archivos dañados.
- `docs/plans/2026-11-19-fase2-reporte-de-uso.md`: notas obligatorias para T3 en adelante.

### Añadido (compuerta G1 de la Fase 2)

- `docs/plans/2026-11-20-fase2-g1-resultado.md`: resultado de correr `inspect` sobre las
  transcripciones reales (sólo conteos): `message.id` repetido (la deduplicación es obligatoria),
  `input.skill` confirmado, enlace `toolUseId` confirmado, totales del resultado presentes en
  sólo 399 de 2 866 llamadas, 122 transcripciones de subagentes con hardlink creados por Claude
  Code y 60 % de las líneas en la ventana de versiones con posible conteo inflado.

### Añadido (exploración de la Fase 2)

- `docs/plans/2026-11-19-fase2-reporte-de-uso-exploracion.md`: qué datos de uso de subagentes
  existen (transcripciones locales, hooks, OpenTelemetry), riesgos (formato interno, privacidad,
  tokens inflados por reintentos), decisiones del propietario (script sobre transcripciones ahora,
  hook después; reportes locales fuera de git; tablas y barras de texto) y lo no verificado.

### Corregido (instalador)

- `test_allowed_pattern_matches_generator` fallaba tras el merge a `main`: git (con
  `core.autocrlf`) deja `install.ps1` en CRLF y la regex anclada a fin de línea no lo toleraba.
  La prueba normaliza CRLF a LF. El instalador no cambió (su hash canónico ya es inmune a CRLF).

### Añadido (instalador)

- `install.ps1` (Windows PowerShell 5.1) con `-Target`, `-BackupDir`, `-DryRun` y `-Force`.
  Copia a `~/.claude/` doce archivos (nueve agentes, `rules/agentes.md`,
  `hooks/agent_guard.py`, `docs/agentes.md`); no instala `docs/brand/`, `assets/`, `tests/` ni
  `tools/`, y nunca borra ni toca archivos ajenos. Códigos de salida: 0 correcto, 1 uso o
  entorno, 2 origen distinto del manifiesto, 3 cambios locales sin `-Force`, 4 fallo al copiar,
  verificar o escribir el estado.
- `install-manifest.json` y `tools/build_manifest.py` (escribe y `--check`): manifiesto con el
  SHA-256 canónico (CRLF convertido a LF) de cada archivo. `tests/test_manifest.py` falla si el
  manifiesto queda desactualizado. El instalador escribe los archivos con LF.
- Clasificación `NUEVO`, `IGUAL`, `ACTUALIZAR`, `MODIFICADO` y `HUERFANO` con el estado
  `<Target>/synclayer-manifest.json`. `MODIFICADO` aborta con exit 3 sin escribir; con
  `-Force` respalda y sobrescribe. Los `HUERFANO` sólo se informan.
- Respaldo verificado en una carpeta nueva (por defecto `<Target>-backup-<yyyyMMdd-HHmmss>`),
  copia atómica con el hook primero (temporal en la misma carpeta y movimiento) y verificación
  posterior.
- Decisiones: un `-Target` que es punto de reanálisis se rechaza; un estado bloqueado o
  ilegible se trata como ausente; `-BackupDir` debe ser nuevo y no estar dentro de `-Target`;
  el mensaje de exit 2 manda a revisar `git status`/`git diff` y sólo a los mantenedores a
  regenerar el manifiesto; un bloqueo o enlace detectado antes de escribir da exit 1 y
  después de escribir, exit 4; la carrera con enlaces no se cierra y se informa con exit 4.
- `tests/test_install.py` y `tests/test_manifest.py`: la suite pasa a 464 pruebas, 109
  saltadas porque pwsh no está instalado.
- `README.md`: «Instalación» con el uso de `install.ps1` y «Límites del instalador» con los
  riesgos residuales (el manifiesto da integridad, no autenticidad; no verificado: pwsh 7,
  volúmenes de red y OneDrive, enlace simbólico de archivo real, corte de energía, Windows 10).
  `CLAUDE.md` con comandos, arquitectura y comportamientos no obvios.
- La copia `~/.claude` -> repo sigue siendo manual y por archivo, ahora limitada a los doce
  archivos gestionados.
- Siguientes (fuera de alcance de esta fase, sin diseñar): comando `status` que compare por
  hash el destino con el manifiesto, y copia inversa `~/.claude` -> repositorio automatizada.

### Añadido (plan y línea de tiempo)

- `README.md`: sección «Línea de tiempo y avance» (avance global, la Fase 1 por frentes, línea
  de tiempo y reglas de mantenimiento) y regla de cierre en `CLAUDE.md`.
- `docs/plans/2026-11-19-backlog-configuracion-y-reportes.md`: backlog sin desglosar de cuatro
  fases (reporte de uso de agentes, esfuerzo configurable de 5 niveles, nombres de agentes
  configurables, otras configuraciones dinámicas), cada una con una exploración previa.

### Añadido (assets de marca)

- `assets/brand/`: símbolo (`symbol-*`, capas `block-top-left`, `block-sync`,
  `block-bottom-left`, `block-bottom-right`), wordmark y lockup horizontal en dark, light,
  mono y mono-reverse; texto a trazados, IBM Plex Sans 600. Variante `symbol-16-*` (rejilla de
  16 px, hueco de 1 px, radio 0).
- Ronda 2: `banner-{dark,light}.svg`, `social-preview.svg` y `.png` (1280×640),
  `agent-catalog-{dark,light}.svg`, `architecture-star-{dark,light}.svg` y tres slides
  (1920×1080, oscuro).
- Generadores en `assets/brand/src/` (`build_brand.py`, `build_round2.py`, `brandlib.py`,
  `fonts_util.py`, `agents_data.py`). Requieren `fontTools` y `uharfbuzz`; las fuentes no se versionan.
  `export_social_png.py` (biblioteca estándar, msedge headless) exporta `social-preview.png`.
- Catálogo, estrella y slide 3 clasifican por herramientas («no Edit/Write», «no Edit/Write ·
  guarded Bash», «writes tests · guarded Bash», «writes: …»), con círculo para quien no tiene
  `Edit`/`Write` y cuadrado para quien escribe (la forma además del color), y la línea «The guard
  is a heuristic, not a sandbox.». Los SVG llevan `<desc>`; slide 3 queda centrada.
- `tests/test_brand_agents.py`: compara los datos de `agents_data.py` con el frontmatter de
  `agents/*.md`.
- `README.md`: banner con `<picture>`, `assets/` en la estructura y nota para subir la social
  preview a mano.

- Ronda 3: lockups apilados `lockup-stacked-{dark,light,mono,mono-reverse}.svg`; `favicon.svg`
  (geometría de 16 px, colores dark/light con `prefers-color-scheme`, sin degradados);
  `favicon-16/32/48.png`, `apple-touch-icon.png` (180×180) y `favicon.ico` (PNG embebidos de 16,
  32 y 48 px) exportados con `export_favicons.py` (msedge headless); hoja de marca
  `brand-sheet-{dark,light}.svg` (1600×1131) con `build_round3.py`.
- `ico.py` (escritor ICO, biblioteca estándar; los bits por píxel salen del tipo de color del IHDR y un PNG truncado da `ValueError`) y `tests/test_ico.py`.
- Favicon: 16 px sin margen; 32 y 48 px con 8 px de margen `bg` por lado (símbolo de 16 px a 1x y 2x). La hoja de marca usa ids únicos (`sym-`, `lk-`, `s16-`, `s24-`, `s32-`).

### Cambiado (assets de marca)

- Comentario de `build_brand.py` corregido (dark, light, mono y mono-reverse) y docs de marca al día
  (SVG finales existentes, wordmark confirmado, 16 px medido). Se documenta cómo exportar
  `social-preview.png`.
- Wordmark confirmado por el propietario (2026-11-19): una palabra, IBM Plex Sans 600.
- Regla de 16 px con medición real: `symbol-16-*` entre 16 y 24 px y para favicon; desde 32 px
  el símbolo original.
- Pendiente: cuestionar el acento `#63D6C4`.

### Cambiado (guarda, auditoría 2026-11-19)

- `sentinel`: el matcher del hook pasa a `Write|Edit|NotebookEdit|Bash`. En `tests-only`,
  el Bash es estricto: sólo comandos simples y escrituras a rutas de pruebas o temporales.
  Tras 6 rondas de revisión (auditor y shield) y 186 pruebas; se documentan los huecos
  confirmados que quedan.
- `tests-only` Write/Edit: una ruta absoluta fuera de `cwd` (o sin `cwd`) sólo vale si es
  temporal; se excluyen `.git`, `.github`, `.claude`, `.vscode`, `.idea`, `.husky`,
  `.venv`, `venv`, `site-packages` y `node_modules`.
- `readonly`: sólo endurecimientos (`builtin`, `cp -l`/`-s`, `find -fprint`, `env`/`sudo`
  con `--chdir`, `git -c`, `hash -p`, `tar`/`unzip`/`7z`, `shred`/`rsync`/`scp`, llaves y
  barras invertidas en rutas). `mktemp` y `tar -O` se permiten con `--allow-temp`.
- El parser emula a bash para `\x` y `$"..."`.

### Cambiado (marca)

- Dirección visual: «Stepped S» se descarta y rige «Modular Grid System» (cuatro bloques en
  rejilla de 8 × 8 u, uno de ellos en acento). Marca aprobada el 2026-11-19.
- Wordmark: «SyncLayer», una palabra, IBM Plex Sans 600; recomendado (confirmado después, ver «assets de marca»).
- Paleta light: `surface-2` `#EAEFF3` y texto blanco sobre el acento, supuestos sin medir.
- Sin cambios: lema, voz, tipografía y el resto de la paleta.
- Pendientes en ese momento: SVG finales, wordmark convertido a trazados y cuestionar el acento.

### Añadido

- `docs/brand/`: estrategia de marca, voz y tono, e identidad visual (paleta dark/light con
  contrastes medidos, tipografía IBM Plex). Sin assets finales todavía.
- Tagline: «One layer. Many specialists.» (reemplaza «One Layer. Multiple Intelligence.»).
- `README.md`: introducción de marca en inglés y enlace a `docs/brand/`.

### Corregido (documentación, auditoría 2026-11-19)

- Se documenta que `sentinel` no tiene guarda sobre `Bash` y que `auditor`, `shield` y
  `debugger` no son de solo lectura real.
- Se documentan los bypasses medidos de `readonly`.
- Se avisa del fallo abierto cuando `python` resuelve al alias de la Microsoft Store y se
  añade cómo comprobarlo.
- La copia `~/.claude` -> repo pasa a ser por archivo (`git ls-files`) para no traer
  archivos ajenos a un repo público.

## 2026-11-19 — Versión inicial

- Nueve agentes en `agents/`: `oracle`, `scout`, `atlas`, `forge`, `sentinel`,
  `auditor`, `shield`, `debugger`, `scribe`.
- Reglas de orquestación en `rules/agentes.md`.
- Guía de uso y mantenimiento en `docs/agentes.md`.
- Hook de seguridad `hooks/agent_guard.py` con 93 pruebas en
  `tests/test_agent_guard.py`. Modos `tests-only` (para `sentinel`) y `readonly
  --allow-temp` (para `auditor`, `shield` y `debugger`).
- `atlas` fijado a `claude-fable-5-2`.
- Tres rondas de revisión del hook por un agente revisor independiente: la primera
  encontró 12 hallazgos y la segunda 8; todos se corrigieron.
- Brechas conocidas del hook: `python -c`, `node -e`, `bash -c`, `eval`, `xargs rm`,
  `cmd /c`, `python -m venv`; sin cubrir `wget -o`/`-a` y `curl -D`/`-c`/`--trace`.
  Si `python` no está en el PATH, el hook falla abierto (exit 127).
