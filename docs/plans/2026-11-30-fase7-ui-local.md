# Plan: Fase 7, UI local (usar SyncLayer sin escribir comandos)

Fecha: 2026-11-30. Estado: **aprobado por el propietario (2026-11-30)** con las respuestas de la
sección 6. Rama: `feat/ui-local`. Avance: 11 de 11 unidades, fase cerrada en la rama el 2026-12-01 (la fase figura
en `PLAN.md` y en el README; el paso previo está hecho).

Fuentes: pedido del propietario (2026-11-30), `CLAUDE.md` del repositorio (convenciones, pruebas
primero, ASCII, EOL, nombres en `tests/names.py`), `README.md` («Instalación», «Niveles», «Alias»,
«Carpeta de planes», «Reporte de uso» y sus límites), `PLAN.md` (formato de avance),
[`2026-11-24-fase5-configuraciones-dinamicas.md`](2026-11-24-fase5-configuraciones-dinamicas.md)
(formato de plan), código leído: `install.ps1` (parámetros y listas cerradas),
`tools/usage_report.py` (CLI, escritura atómica, rechazo de enlaces), `tests/aliases_ref.py`,
`tests/plans_ref.py`, `tests/levels_ref.py`, `tests/test_install.py` (cómo se lanza PowerShell con
`HOME` temporal) y `tests/test_rename.py` (`PARAMETRIZED`, prohibición de `.svg` en las pruebas).

No hubo informe de `heimdall` para esta fase. La función «Install as app» fue investigada por `hermes`
y descartada (ver el backlog, `docs/plans/2026-11-19-backlog-configuracion-y-reportes.md`): este plan
**no la asume**; 3.9 queda como registro del punto de integración que se había previsto (P13, I1).

## 1. Objetivo

Una página local, servida en `127.0.0.1` por un script de Python (sólo biblioteca estándar,
`http.server`), que permite hacer desde el navegador tres cosas que hoy exigen la línea de comandos:

- **(a) Editar `synclayer-config.json`** (`level`, `aliases`, `plans_dir`) de una carpeta `-Target`,
  con validación antes de guardar.
- **(b) Ver el plan de instalación:** la salida de `install.ps1 -DryRun` contra esa carpeta `-Target`.
- **(c) Generar y ver el reporte de uso:** `tools/usage_report.py project|global`, con `--lang es|en`.

Por defecto no toca el `~/.claude` real: sin argumentos trabaja sobre una carpeta temporal de ensayo.

### 1.1 Alcance validado y recortes

El alcance pedido se acepta con estos recortes (cada uno reduce superficie de ataque o de
mantenimiento; los que son decisión de producto están en la sección 6):

| Pedido | Qué entra | Recorte y motivo |
|---|---|---|
| (a) Editar la configuración | Formulario con nivel, nueve alias y carpeta de planes; validación en Python y guardado atómico en `<Target>/synclayer-config.json` | La UI no edita ningún otro archivo. El `-Target` se fija al lanzar el servidor; **el navegador nunca envía rutas** |
| (b) `-DryRun` | Botón que ejecuta `install.ps1 -Target <fijado> -DryRun` y muestra stdout, stderr y código de salida | **Sólo `-DryRun`.** La instalación real, `-Force` y `-BackupDir` quedan fuera (P2). Sólo `powershell.exe` 5.1, el único entorno verificado |
| (c) Reporte de uso | `project` y `global`, `--lang`, ventana (`--since`, `--until`, `--all`), mostrado en la página | **Siempre con `--stdout`:** la UI no escribe `usage-report.md` ni `synclayer-usage.md` (P4). `--claude-dir` y `--project-dir` se fijan al lanzar; sin `--claude-dir` explícito el panel queda deshabilitado (P5). Sin `inspect` ni `--transcripts-dir` |
| Página HTML | Un HTML, un JS y un CSS propios, sin dependencias | Sin framework, sin CDN, sin Markdown renderizado: el reporte se muestra como texto preformateado (P8). Sólo español (P9) |

### 1.2 Dentro de alcance

- Código nuevo, todo en `tools/` (no se instala en `~/.claude`): `tools/ui_config.py`,
  `tools/ui_jobs.py`, `tools/ui_server.py` y `tools/ui_static/` (`index.html`, `app.js`, `app.css`).
- Pruebas nuevas: `tests/test_ui_config.py`, `tests/test_ui_jobs.py`, `tests/test_ui_server.py`,
  `tests/test_ui_api.py`, `tests/test_ui_static.py`, `tests/test_phase7_docs.py`. Único archivo de
  pruebas existente que se toca: `tests/test_rename.py` (lista `PARAMETRIZED`).
- Documentación: `README.md`, `CLAUDE.md`, `HISTORY.md`, `PLAN.md`, backlog.

### 1.3 Fuera de alcance

- Cambiar `install.ps1`, `tools/usage_report.py`, `tools/build_manifest.py`, `install-manifest.json`,
  `agents/`, `rules/agentes.md`, `hooks/agent_guard.py`, `docs/agentes.md` (P12) o `assets/`. Siguen
  siendo nueve agentes y doce archivos gestionados; el manifiesto no se regenera en esta fase.
- Instalación real desde la UI, `-Force`, respaldos, borrar huérfanos.
- Escribir reportes en disco desde la UI; `inspect`; `--transcripts-dir`; `--show-paths`.
- Que el navegador elija rutas (ni `-Target`, ni `--claude-dir`, ni `--project-dir`).
- Escuchar en otra interfaz que no sea `127.0.0.1`, HTTPS, usuarios, sesiones persistentes, cookies.
- Empaquetado (ejecutable, instalador), icono de escritorio, service worker, manifiesto web.
- Editar agentes, reglas o `settings.json`. Cualquier cosa sobre el ajuste `language` de Claude Code.
- pwsh 7 (no verificado en el equipo de pruebas).
- La tarea pendiente de `Get-Prop` (P11 de la Fase 4): sigue aparte.

## 2. Supuestos

Los marcados **[V]** los comprueba el propietario (V1, V2) y no se documentan como probados.

1. Python 3.12 con `-B`, sólo biblioteca estándar, `unittest`. Windows PowerShell 5.1 para (b).
2. Las fases 1 a 6 están cerradas y en `main` (HEAD `20bd3cc`). La suite: 1945 pruebas, 386 saltadas.
3. `install.ps1` acepta `-Target`, `-BackupDir`, `-DryRun`, `-Force`. Con `-DryRun` no crea `-Target`
   ni escribe nada, y sale con 0, 1, 2 o 3. Lee `<Target>/synclayer-config.json` una sola vez.
4. `tools/usage_report.py` con `--stdout` no escribe ningún archivo y no comprueba que `<claude-dir>`
   o `<project-dir>` sean escribibles. `--lang` es lista cerrada (`es`, `en`); las fechas pasan por
   `_date_arg`.
5. Los roles son los `agents/<nombre>.md` de `install-manifest.json` y coinciden con `$AliasRoles` de
   `install.ps1` y con `ROLES` de `tests/names.py` (T1 lo fija con una prueba).
6. Las referencias `tests/aliases_ref.py` (`validate_table`) y `tests/plans_ref.py`
   (`validate_plans_dir`) ya están atadas al instalador por las Fases 4 y 5: sirven de oráculo para el
   validador nuevo. El código de `tools/` no puede importar nada de `tests/`.
7. `tests/test_rename.py` prohíbe la cadena `.svg` en cualquier prueba que no sea
   `test_brand_agents.py` y escanea los archivos de `PARAMETRIZED` en busca de nombres de agente
   literales. Las pruebas nuevas respetan las dos cosas.
8. Ningún agente lanza el servidor, el instalador ni el reporte contra el `~/.claude` real: `-Target`,
   `HOME`, `USERPROFILE` y `--claude-dir` siempre temporales. Los prompts de `sindri`, `anubis`,
   `salomon` y `hector` lo dicen de forma explícita.
9. **[V]** El comportamiento en un navegador real (Edge, Chrome, Firefox): cabeceras `Origin` y
   `Sec-Fetch-Site`, CSP, lectura del fragmento. La suite prueba el servidor con `http.client`; no
   ejecuta JavaScript.
10. **[V]** Que el cortafuegos de Windows no pregunte al escuchar sólo en `127.0.0.1`.
11. La salida de PowerShell 5.1 se decodifica como UTF-8 con reemplazo. Los mensajes del instalador
    son ASCII; una ruta con caracteres no ASCII puede verse mal (límite documentado).

## 3. Diseño

### 3.1 Tecnología: opciones y descartes

| Opción | A favor | En contra | Veredicto |
|---|---|---|---|
| **A. Página local con `http.server`** | Sólo biblioteca estándar; se ejecuta desde el clon como el resto de `tools/`; el servidor se prueba con `unittest` y `http.client`; deja abierta una integración web posterior | Abre un puerto local: exige token, control de `Host` y `Origin`, CSP. El JavaScript no tiene pruebas de ejecución | **Elegida** (es lo pedido) |
| B. Ventana con `tkinter` | Biblioteca estándar; sin puerto, sin CSRF ni DNS rebinding | `tkinter` es opcional en algunas instalaciones de Python; pruebas de interfaz sin pantalla frágiles; tablas del reporte pobres; no encaja con una integración web. Es una alternativa real: ver P1 | Descartada por defecto |
| C. HTML estático abierto como archivo, sin servidor | Sin puerto | No puede ejecutar `-DryRun` ni el reporte, ni escribir la configuración: cubre sólo media función (a) | Descartada |
| Electron | Ventana propia | Node y Chromium (cientos de MB), cadena de suministro de npm en un repositorio público, rompe «sólo biblioteca estándar», exige build, firma y actualizaciones | Descartada |
| App empaquetada (PyInstaller o similar) | Doble clic | Dependencia de build nueva; binario sin firmar (SmartScreen); binarios en un repositorio público o un canal de distribución que no existe; la herramienta necesita igualmente el clon (`install.ps1`, manifiesto, agentes) | Descartada |
| PWA | «Instalable» desde el navegador | Exige service worker, manifiesto web y origen estable: choca con el puerto efímero, el token por sesión y `Cache-Control: no-store`; una PWA instalada apuntaría a un servidor que no está corriendo; la caché sin conexión no aporta nada a datos locales vivos | Descartada (ver 3.9) |

### 3.2 Piezas y responsabilidades

Tres módulos pequeños en lugar de uno: responsabilidades disjuntas, pruebas por separado y archivos
disjuntos entre T1 a T3.

| Archivo | Responsabilidad | E/S |
|---|---|---|
| `tools/ui_config.py` | Modelo y validación pura de la configuración; lectura y escritura atómica de `<Target>/synclayer-config.json`; política de la carpeta `-Target` | Sólo ese archivo y su temporal |
| `tools/ui_jobs.py` | Construcción pura de las dos listas de argumentos y ejecución acotada de procesos | `subprocess` sin shell |
| `tools/ui_server.py` | Servidor HTTP, controles de seguridad, tabla de rutas, API JSON, archivos estáticos de lista cerrada, CLI de arranque | Socket en `127.0.0.1` |
| `tools/ui_static/index.html`, `app.js`, `app.css` | La página. Sin dependencias, sin recursos externos | Ninguna |

Convenciones: código ASCII (los textos con tilde van como escapes `\u00xx` en `app.js`, igual que en
`tools/usage_report.py`); mensajes de consola en español sin acentos; ningún nombre de agente como
literal (los roles salen del manifiesto en ejecución).

Arranque:

```
python -B tools/ui_server.py [--target DIR] [--allow-user-dir] [--claude-dir DIR] [--project-dir DIR]
                             [--port N] [--open] [--show-paths]
```

| Parámetro | Por defecto | Efecto |
|---|---|---|
| `--target` | Carpeta temporal nueva (`tempfile.mkdtemp`, prefijo `synclayer-ui-`) | Carpeta cuya configuración se edita y contra la que corre `-DryRun`. Debe existir, ser carpeta y no ser enlace ni raíz de unidad. El servidor no la crea |
| `--allow-user-dir` | apagado | Sin él, un `--target` que resuelve a `~/.claude` da exit 1 (P3) |
| `--claude-dir` | ninguno (panel de reporte deshabilitado) | Carpeta que lee el reporte. Sólo lectura (`--stdout`) |
| `--project-dir` | ninguno (sólo reporte global) | Proyecto del reporte `project` |
| `--port` | 0 (efímero, lo elige el sistema) | Puerto fijo de 1024 a 65535 (P6) |
| `--open` | apagado | Abre la URL con `webbrowser` (P7) |
| `--show-paths` | apagado | Permite rutas en los mensajes de consola |

No existe `--host`. Códigos de salida: 0 al cerrar, 1 entorno (carpeta ausente, enlace, `~/.claude`
sin permiso, puerto ocupado, error no previsto con sólo el nombre de la clase), 2 uso incorrecto, 130
con Ctrl+C. Al arrancar imprime una vez la URL `http://127.0.0.1:<puerto>/#t=<token>` y el tipo de
destino (`temporal`, `indicado` o `carpeta de usuario`). Al cerrar, la carpeta temporal se borra sólo
si lo único que contiene es lo que creó esa sesión.

### 3.3 Modelo de amenazas

| Atacante | Dentro del modelo | Defensa |
|---|---|---|
| Página web abierta en el navegador del usuario (CSRF, lectura cruzada) | Sí | Token en cabecera (sin cookies), control de `Origin` y `Sec-Fetch-Site`, sin cabeceras CORS, CSP |
| DNS rebinding (un dominio que pasa a resolver a `127.0.0.1`) | Sí | `Host` de lista cerrada |
| Otro equipo de la red | Sí | Escucha sólo en `127.0.0.1` |
| Otro usuario local del mismo equipo | Sí | Token de sesión; puerto sin reutilización |
| Entrada del formulario (valores hostiles) | Sí | Validación cerrada; los valores nunca llegan a una línea de comandos ni forman rutas |
| Proceso del mismo usuario, extensión del navegador, malware local | No | Quien corre como el usuario ya puede editar los archivos a mano |

### 3.4 Controles del servidor (contrato; `hector` los revisa)

Orden de comprobación en cada petición; la primera que falla responde y **nada posterior se
ejecuta**:

| # | Control | Regla | Respuesta |
|---|---|---|---|
| S1 | Escucha | `('127.0.0.1', puerto)` fijo en el código; `allow_reuse_address = False` (en Windows `SO_REUSEADDR` permite que otro proceso tome el puerto) y, en Windows, `SO_EXCLUSIVEADDRUSE` | No arranca |
| S2 | `Host` | Exactamente `127.0.0.1:<puerto>`, comparación ordinal; ausente o repetido se rechaza. `localhost` se rechaza (enmienda de T4: resuelve primero a `::1` y el servidor sólo escucha IPv4) | 403 |
| S3 | Ruta y método | Tabla cerrada de rutas exactas (3.5). Cualquier cadena de consulta (`?`) se rechaza. Sólo `GET` y `POST`; ninguna ruta del disco se deriva de la URL | 404, 405 |
| S4 | `Origin` (sólo `/api/`) | Si viene, debe ser `http://127.0.0.1:<puerto>` (`localhost` no, enmienda de T4); `null` se rechaza. En `POST` es obligatorio. Si viene `Sec-Fetch-Site`, debe ser `same-origin` | 403 |
| S5 | Token (sólo `/api/`) | Cabecera `X-SyncLayer-Token` igual al token de la sesión (`secrets.token_urlsafe(32)`, uno por proceso), comparada con `hmac.compare_digest`. Nunca se acepta por URL, cuerpo ni cookie | 401 |
| S6 | Cuerpo (`POST`) | `Content-Type` exactamente `application/json`; `Content-Length` obligatorio, entero, de 0 a 65 536; sin `Transfer-Encoding`; JSON estricto, objeto, claves de lista cerrada por ruta, sin claves repetidas | 400, 411, 413, 415 |
| S7 | Cabeceras de toda respuesta, también de error | `Content-Security-Policy: default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Cache-Control: no-store`, `Cross-Origin-Resource-Policy: same-origin`, `Cross-Origin-Opener-Policy: same-origin`. Ninguna `Access-Control-*`. `Server` sin versión de Python | |
| S8 | Errores | Cuerpo JSON con código de lista cerrada. Un error no previsto da 500 con sólo el nombre de la clase: sin traceback, rutas ni valores recibidos | 500 |
| S9 | Registro | `log_message` no imprime cabeceras ni cuerpos; el token sólo sale en la URL de arranque | |
| S10 | Trabajos | Un solo proceso hijo a la vez (candado); con otro en curso, 409 | 409 |

Token: la página lo lee de `location.hash` y lo guarda sólo en memoria; no usa `localStorage`,
`sessionStorage` ni cookies (una prueba estática lo vigila). Sin autoridad ambiental no hay CSRF que
montar: una página ajena no conoce el token y no puede añadir la cabecera sin un preflight que el
servidor nunca aprueba. El fragmento no viaja al servidor ni en `Referer`. Los tres archivos estáticos
se sirven sin token (no contienen datos) pero con S2, S3 y S7.

Alternativa descartada: cookie `HttpOnly; SameSite=Strict` con URL de arranque de un solo uso. Añade
estado y una ruta más para lo mismo.

### 3.5 Rutas

| Método y ruta | Cuerpo (claves cerradas) | Qué hace | Task |
|---|---|---|---|
| `GET /` | | `index.html` | T4 |
| `GET /app.js`, `GET /app.css` | | Archivo estático de lista cerrada, bytes leídos al arrancar | T4 |
| `GET /api/state` | | Tipo y ruta del destino, roles (del manifiesto), valores por defecto, qué paneles están disponibles y por qué no | T6 |
| `GET /api/config` | | Estado del archivo (`ausente`, `valido`, `invalido` con motivo fijo), valores y `etag` | T6 |
| `POST /api/config/validate` | `level`, `aliases`, `plans_dir` | Valida sin escribir | T6 |
| `POST /api/config/save` | `level`, `aliases`, `plans_dir`, `etag`, `replace_invalid` | Valida y escribe | T6 |
| `POST /api/dryrun` | (objeto vacío) | Ejecuta `-DryRun` y devuelve código, stdout y stderr | T7 |
| `POST /api/report` | `kind`, `lang`, `since`, `until`, `all` | Ejecuta el reporte con `--stdout` y devuelve código, texto y stderr | T7 |

Ninguna ruta acepta una ruta de disco: una clave como `target`, `path` o `claude_dir` en el cuerpo es
una clave desconocida (400).

**Enmienda 3.5/3.6 (T6, 2026-11-30): forma exacta de las respuestas.** El destino es siempre `server.config.target`;
ningún cuerpo trae una ruta. Ninguna respuesta repite un valor recibido. `app.js` (T9) no debe depender del estado HTTP
solo: lee también el campo `error`.

| Ruta | Éxito (200) | Fallos |
|---|---|---|
| `GET /api/state` | `{ok, target: {kind, path}, roles, defaults: {level, plans_dir}, panels: {dryrun, report_global, report_project}}`; cada panel `{enabled, reason}` con `reason` solo `str` o `null`; `kind` es `temporary`, `given` o `user_dir`; `path` es SIEMPRE la ruta del destino (decisión del propietario, 2026-11-30: `--show-paths` solo gobierna la consola); nunca el token ni las rutas de `--claude-dir` o `--project-dir` | 500 `config_manifest` si el manifiesto no se lee |
| `GET /api/config` | `{ok, status, data, reason, problems, etag}` (`status` `ausente`, `valido` o `invalido`; `data` es `null` si es `invalido`) | errores de `ConfigError` (abajo), sin `problems` |
| `POST /api/config/validate` | `{ok: true, problems: []}` | validación fallida: 400 `invalid_config` con `problems` `[[campo, motivo], ...]`; 500 `config_manifest` |
| `POST /api/config/save` | `{ok: true, etag}` | 400 `bad_request` (`etag` ausente, no texto o con sustitutos; `replace_invalid` que no sea `bool` exacto); 400 `invalid_config` con `problems`; errores de `ConfigError` (abajo) |

Errores de `ConfigError` (`CONFIG_ERROR_CODES`, por clave, sin texto ni rutas ni `problems`): 409 `conflict`
(`etag` viejo), 409 `invalid_file` (archivo inválido sin `replace_invalid`), 409 `config_changed`, `config_link`,
`config_hardlink`, `config_not_file` y `config_target`; 500 `config_unreadable`, `config_tmp_create`, `config_write`,
`config_replace` y `config_manifest`; 400 `config_serialize` y `config_bad_argument`. Una clave de ruta (`target`,
`path`, `claude_dir`, `project_dir`, `backup_dir`) en cualquier cuerpo es 400 `bad_request` (S6). Los enteros se
validan con `type(x) is int`; no pasan `NaN`, `1e999` ni cadenas con sustitutos. Los guardados corren bajo
`save_lock`: dos guardados simultáneos con el mismo `etag` dan un 200 y un 409. `validate` y `save` releen el manifiesto
en cada llamada.

### 3.6 Configuración: validación, lectura y escritura

**Quién manda.** La autoridad es `install.ps1`. El validador de Python es una ayuda para dar el error
antes de guardar; la página lo dice y ofrece el `-DryRun` como comprobación definitiva.

| Opción | A favor | En contra |
|---|---|---|
| A. Validar sólo con `install.ps1 -DryRun` | Sin duplicar reglas | Uno a tres segundos por validación, exige PowerShell, el error llega como texto libre |
| **B. Validador en Python atado por pruebas, más `-DryRun` como autoridad** | Respuesta inmediata por campo; patrón ya usado (`ALLOWED` de `tools/build_manifest.py` frente a `$AllowedPattern`) | Una tercera copia de las reglas: se ata con pruebas a `install.ps1` y a las referencias |
| C. Importar `tests/aliases_ref.py` desde `tools/` | Cero código nuevo | Código de producción que depende de `tests/` |

Se elige **B**. Reglas (las del README, «Niveles», «Alias» V1 a V8 y «Carpeta de planes» L1 a L5):

- `level`: entero de 1 a 5 (`type(x) is int`; `true`, `"3"` y `3.0` no valen). Ausente = 5.
- `aliases`: objeto de rol a cadena. Claves sólo de la lista de roles del manifiesto. Cada valor cumple
  V1 a V8; la tabla entera se valida de una vez.
- `plans_dir`: cadena que cumple L1 a L5. Ausente o `docs/plans` = sin carpeta efectiva.
- Constantes duplicadas en `tools/ui_config.py` y atadas por prueba a `install.ps1`:
  `ALIAS_PATTERN`, `RESERVED_ALIASES`, `YAML_WORDS`, `DEVICE_NAMES`, `PLANS_DIR_DEFAULT`,
  `PLANS_DIR_PATTERN`, `PLANS_DIR_MAX_LENGTH`, `CONFIG_MAX_BYTES` (65 536). Los roles **no** se
  duplican: se leen de `install-manifest.json`.
- Un problema se devuelve como `(campo, motivo)`: `campo` es `level`, `plans_dir` o `aliases.<rol>`;
  `motivo` es un código de lista cerrada. **Nunca el valor.** Los textos viven en `app.js`.
  _Implementado en T1 (2026-11-30):_ el módulo devuelve además los campos `config` (motivos `not_object` y
  `unknown_key`) y `aliases` (motivos `not_object` y `unknown_role`), y el motivo `type_marker`: `install.ps1`
  rechaza `__type` en cualquier parte del archivo, así que un alias o una carpeta que lo contenga es inválido.

Firmas (exactas, para que T6 no dependa de detalles de T1 y T2):

```python
def validate_config(data, roles, manifest_paths) -> list   # [(campo, motivo)], vacia = valida
def serialize_config(data) -> bytes                        # ASCII, LF, salto final, orden level/aliases/plans_dir
def read_config(target) -> ConfigRead                      # .status ('ausente'|'valido'|'invalido'), .data, .reason, .etag
def write_config(target, data, etag, replace_invalid=False) -> str   # etag nuevo; lanza ConfigConflict o ConfigError
def check_target(path, allow_user_dir=False) -> str        # ruta absoluta; lanza TargetError (motivo fijo)
```

**Lectura** (la del instalador, más estricta): una sola lectura con tope de 65 536 bytes, UTF-8
estricto (con o sin BOM), JSON estricto de Python, raíz objeto, claves de lista cerrada, claves
repetidas rechazadas (`object_pairs_hook`), `__type` rechazada, carpeta o enlace con ese nombre
rechazados. Diferencia documentada: PowerShell 5.1 acepta sintaxis laxa (comillas simples, `+3`) que
la UI muestra como `invalido`.

**Escritura** (mismo patrón que `_write_atomic` de `tools/usage_report.py`, sin importarlo): nombre de
destino fijo `synclayer-config.json`; temporal de nombre aleatorio en la misma carpeta con
`O_CREAT|O_EXCL`; `lstat` de la carpeta y del destino antes de `os.replace`; se rechaza un destino que
sea enlace, junction, carpeta o tenga más de un enlace duro; si algo falla se borra el temporal y el
archivo queda como estaba. La UI nunca borra la configuración.

**Concurrencia y pérdida de datos.** `etag` = SHA-256 de los bytes leídos (o `ausente`). Guardar con un
`etag` que ya no coincide da 409 y no escribe: una edición a mano hecha entre la carga y el guardado
no se pisa. Un archivo `invalido` sólo se sobrescribe con `replace_invalid: true` (la página pide
confirmación). Sin copia de respaldo (P10).

**Política del destino** (`check_target`): existe, es carpeta, no es enlace ni junction, no es raíz de
unidad; si resuelve (`os.path.realpath` y `os.path.samefile`) a `~/.claude` y no hay
`--allow-user-dir`, error. Con `--allow-user-dir` la página muestra un aviso fijo y visible de que
edita la carpeta de usuario.

Cambio de documentación que esto obliga: el README dice hoy que la configuración «la escribes tú a
mano». Pasa a «a mano o con la UI local»; el instalador sigue sin crearla, editarla ni respaldarla.

### 3.7 Procesos: `-DryRun` y reporte

Listas de argumentos, construidas por funciones puras; `subprocess` con `shell=False`,
`stdin=DEVNULL`, sin ninguna cadena de comando:

```
[<powershell.exe absoluto>, '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass',
 '-File', <repo>/install.ps1, '-Target', <target fijado>, '-DryRun']

[<python elegido por _job_python>, '-I', '-B', <repo>/tools/usage_report.py, 'project'|'global',
 '--claude-dir', <fijado>, ['--project-dir', <fijado>], '--stdout', '--lang', 'es'|'en',
 ['--since', AAAA-MM-DD], ['--until', AAAA-MM-DD] | ['--all']]
```

```python
def build_dryrun_argv(powershell, script, target) -> list
def build_report_argv(python, script, kind, claude_dir, project_dir, lang, since, until, all_time) -> list
def run_job(argv, timeout, max_bytes, env=None, cwd=None) -> JobResult   # .code, .stdout, .stderr, .timed_out, .truncated
```

- `-DryRun` es un elemento fijo de la lista: no hay parámetro para quitarlo, y `-Force` y `-BackupDir`
  no existen en el constructor. Una prueba lo fija.
- Lo único que viene del navegador y llega a una lista de argumentos: `kind` (lista cerrada), `lang`
  (lista cerrada), `since` y `until` (regex `AAAA-MM-DD` más `date.fromisoformat`) y `all` (booleano).
  Los valores de la configuración **nunca** llegan a una lista de argumentos: van a un archivo JSON.
- Las tres rutas (`target`, `claude_dir`, `project_dir`) se hacen absolutas al arrancar: no pueden
  empezar por `-`.
- Por qué subproceso y no importar `usage_report`: aísla memoria y tiempo (un `global --all` real
  tardó unos tres minutos), se puede matar y no comparte estado con el servidor.
- Topes: `-DryRun` 120 s; reporte 900 s; salida de hasta 16 MiB por flujo (en la respuesta, 512 K
  caracteres por flujo, con `cut`). Al vencer se mata el proceso y se responde 504 `job_timeout`. La
  petición es síncrona (sin cola ni sondeo: una sola persona, un trabajo a la vez) y espera
  `join(plazo + JOB_MARGIN)` con `JOB_MARGIN` = 20 s: 120 + 20 s el ensayo y 900 + 20 s el reporte. Si
  el hilo no vuelve, 504 `job_hung`.
- Candado abandonado (enmienda de T7): si el hilo de un trabajo no volvió, el candado queda tomado y
  NO se recupera por tiempo; se libera solo cuando ese hilo termina. Mientras viva, las peticiones dan
  409 `job_hung_busy` (el criterio de aceptación de T7, «nunca dos procesos hijos a la vez», manda).
  Si queda colgado, se reinicia el servidor.
- Python del reporte (enmienda de T7): `_job_python` da `sys.executable` y, dentro de un venv,
  `sys._base_executable` solo si es absoluto, existe y (en Windows) es `.exe`. El argv lleva `-I -B`.
- `powershell.exe` NO se resuelve con `shutil.which`: se usa la ruta fija de `resolve_powershell` (T5);
  si falta, el panel de `-DryRun` queda deshabilitado con su motivo. Las pruebas inyectan el entorno
  (`HOME` y `USERPROFILE` temporales) y el ejecutor por parámetro de la fábrica del servidor, nunca
  por HTTP.
- Entorno y cwd de los hijos (enmienda de T7): entorno mínimo (`JOB_ENV_NAMES` más un `PATH` armado
  con carpetas del sistema; sin `PYTHONPATH`, `PYTHONHOME`, `PSModulePath` ni `BROWSER`) y cwd = raíz
  del repo.

Estados HTTP de T7 (códigos de `ERROR_CODES`; ninguno repite un valor recibido ni una ruta):

| Estado | Código | Cuándo |
|--:|---|---|
| 200 | (`ok`, `code`, `stdout`, `stderr`, `cut`) | El proceso terminó; `code` va tal cual |
| 400 | `bad_request` | Cuerpo de `/api/dryrun` distinto de `{}` |
| 400 | `bad_kind`, `bad_lang`, `bad_date`, `bad_all`, `bad_window` | Parámetro inválido del reporte; no se lanza ningún proceso |
| 409 | `panel_disabled` (con `reason` fijo o `null`) | Panel deshabilitado o falta una ruta de arranque |
| 409 | `invalid_claude_dir`, `invalid_project_dir`, `invalid_path` | Carpeta fija inválida (UNC, `\\?\`, control, enlace, junction, inexistente); también el destino del ensayo |
| 409 | `busy` | Hay otro hijo en curso |
| 409 | `job_hung_busy` | El candado lo tiene un hilo abandonado que sigue vivo |
| 502 | `output_truncated` | La salida pasó el tope de 16 MiB por flujo |
| 504 | `job_timeout` | `run_job` venció el plazo y mató el proceso |
| 504 | `job_hung` | El hilo no volvió dentro de plazo + `JOB_MARGIN` |
| 500 | `job_failed` | Fallo de lanzamiento, excepción o resultado de tipo inesperado |

`timed_out` y `truncated` se miran antes de `code`.

### 3.8 La página

- Tres paneles: Configuración, Ensayo (`-DryRun`), Reporte de uso. Cabecera con el tipo y la ruta del
  destino.
- Toda salida (plan del instalador, reporte, errores) se inserta con `textContent` dentro de `<pre>`.
  El reporte puede traer texto elegido por un modelo (nombres de skill): nunca se interpreta como
  HTML ni como Markdown.
- Prohibido en `index.html` y `app.js` (prueba estática): `innerHTML`, `outerHTML`,
  `insertAdjacentHTML`, `document.write`, `eval`, `new Function`, `localStorage`, `sessionStorage`,
  `document.cookie`, script o estilo en línea, atributos `on...=` y `style=`, y cualquier URL externa.
- El selector de nivel no reproduce la tabla del README (evita una cuarta copia): remite a «Niveles»
  y el `-DryRun` muestra las líneas `Ajuste:`.
- Plazos de la página (T9): 150 s para el ensayo y 930 s para el reporte (`LIMITS` de `app.js`), es decir, la
  espera del servidor (120 + 20 s y 900 + 20 s) más 10 s, con `AbortController`. La desigualdad estricta es lo que
  deja que el 504 `job_hung` del servidor llegue antes que el aborto de la página (`page_timeout`); con plazos
  iguales ganaba siempre `page_timeout` (medido).
- Salida de los procesos (T9): además de `textContent`, `fillPre` escapa con la forma ASCII `<U+XXXX>` los controles
  bidi (U+202A a U+202E, U+2066 a U+2069, U+200E, U+200F, U+061C), NUL y los C0 y C1 salvo salto de línea, retorno y
  tabulador.
- Un ensayo hecho antes de guardar la configuración se marca «anterior al guardado» (no se borra); Validar, Guardar y
  Confirmar quedan deshabilitados mientras corre un trabajo.
- Ningún texto promete ahorro, calidad ni costo (`promise_hits`).
- Sin recursos de marca en esta fase (P11). Las pruebas no pueden nombrar `.svg`.

### 3.9 Punto de integración con «Install as app» (descartada; registro)

Resultado (2026-11-30): el propietario descartó la función (I1 cerrada; detalle en el backlog). Se
conserva la tabla como registro de lo que el diseño deja preparado si alguna vez se reabre:

| Si la función exige | Estado en este plan | Qué habría que hacer |
|---|---|---|
| Una URL local estable | `--port` fijo ya existe | Fijar un puerto por defecto (P6) |
| Manifiesto web o service worker | Fuera de alcance (3.1, PWA) | Reabrir el descarte: choca con el token por sesión y `no-store` |
| Un comando de arranque | `python -B tools/ui_server.py` es el único punto de entrada | Un lanzador (P7) |
| Empaquetar agentes, reglas y hooks | No es asunto de la UI: es una alternativa a `install.ps1` | Evaluación aparte del backlog |

Compuerta **I1** (no cuenta como unidad): cerrada, descartada. Ninguna tarea de T1 a T10 depende de ella.

### 3.10 Estrategia de pruebas

- Primero la prueba que falla. `unittest`, Python con `-B`.
- El servidor se prueba en proceso: `ThreadingHTTPServer` en el puerto 0 dentro de `setUpClass`,
  peticiones con `http.client`, ejecutor falso inyectado. Sólo un puñado de pruebas lanza procesos
  reales (casos 17 a 19 y 33), con `-Target`, `HOME` y `--claude-dir` temporales; las de PowerShell se
  saltan sin `powershell.exe`, como en `tests/test_install.py`.
- Los datos del reporte salen de `tests/usage_synth.py`.
- Las pruebas que manejan roles importan `names as nm` y se suman a `PARAMETRIZED` de
  `tests/test_rename.py` en la misma task que las crea: `test_ui_config.py`, `test_ui_api.py`,
  `test_ui_static.py`.
- El JavaScript no se ejecuta en la suite (no hay motor en la biblioteca estándar): pruebas estáticas
  más la lista manual V1 del propietario.
- La suite completa tarda de 43 a 70 minutos y no se corre en paralelo con procesos pesados: cada task
  corre sus módulos; la suite completa, en el cierre.

| # | Caso | Se comprueba | Task |
|---|---|---|---|
| 1 | Constantes atadas | Las ocho constantes de 3.6 son iguales a las de `install.ps1` (leídas con `levels_ref.read_ps_list` y `plans_ref.script_constants`); roles del manifiesto = `nm.ROLES` = `$AliasRoles` | T1 |
| 2 | `level` | 1 a 5 válidos; `"3"`, `3.0`, `True`, 0, 6, -1 y `None` inválidos; ausente = 5 | T1 |
| 3 | `aliases` frente a la referencia | Sobre un corpus con un caso que pasa y otro que falla por cada regla V1 a V8, el veredicto es el de `aliases_ref.validate_table` | T1 |
| 4 | `plans_dir` frente a la referencia | Con el corpus del caso 4 de la Fase 5, el veredicto es el de `plans_ref.validate_plans_dir` | T1 |
| 5 | Sin eco | Ningún problema devuelto contiene el valor; los motivos son de lista cerrada; el campo nombra el rol | T1 |
| 6 | Forma | Raíz que no es objeto, clave desconocida, `aliases` que no es objeto, valor que no es cadena | T1 |
| 7 | Serialización | ASCII, LF y salto final, orden de claves fijo, ida y vuelta estable | T1 |
| 8 | Lectura defensiva | Ausente; válido; con BOM; más de 65 536 bytes; UTF-8 inválido; JSON roto; claves repetidas; `__type`; carpeta con ese nombre. Motivo fijo, sin contenido | T2 |
| 9 | Escritura atómica | Bytes exactos; ningún temporal queda; con fallo inyectado antes de `os.replace` el archivo queda como estaba | T2 |
| 10 | Enlaces | Destino o carpeta que es enlace o junction, y destino con dos enlaces duros: rechazo, nada escrito (se salta si no se pueden crear) | T2 |
| 11 | Conflicto | `etag` viejo: `ConfigConflict`, archivo intacto; archivo inválido sin `replace_invalid`: rechazo | T2 |
| 12 | Política del destino | Inexistente, archivo, raíz de unidad, enlace: error. `~/.claude` simulado con `HOME` temporal: error sin `--allow-user-dir`, aceptado con él | T2 |
| 13 | Nada fuera del destino | Instantánea de la carpeta padre antes y después de guardar: sólo cambia `synclayer-config.json` | T2 |
| 14 | Lista de `-DryRun` | Igual a la de 3.7 elemento a elemento; contiene `-DryRun`; nunca `-Force` ni `-BackupDir`; el constructor no tiene parámetro para cambiarlo | T3 |
| 15 | Lista del reporte | Toda combinación válida; siempre `--stdout`, nunca `--show-paths`; `kind`, `lang` o fecha inválidos: `ValueError` de mensaje fijo, sin eco | T3 |
| 16 | Ejecutor | Código de salida, tope de tiempo (el proceso muere), tope de salida, decodificación con reemplazo. Estática con `ast`: en `tools/ui_*.py` no hay `shell=True`, `os.system`, `os.popen` ni una cadena como comando | T3 |
| 17 | `-DryRun` real | Con origen y destino temporales: exit 0, filas `NUEVO`, nada escrito (instantánea) | T3 |
| 18 | `-DryRun` real con configuración | Inválida: exit 1 y su mensaje en stderr. Nivel 3, un alias y carpeta: líneas `Nivel:`, `Alias:` y `Planes:` | T3 |
| 19 | Reporte real | Con transcripciones sintéticas: mismos bytes que la CLI directa, en `es` y en `en`; nada escrito en `--claude-dir` ni en `--project-dir` | T3 |
| 20 | Escucha | La dirección del servidor es `127.0.0.1`; no existe `--host`; estática: ni `0.0.0.0` ni `''` como dirección; `allow_reuse_address` es falso | T4 |
| 21 | `Host` | `127.0.0.1:<puerto>` pasa (enmienda de T4: ya no hay «los dos válidos»); `localhost:<puerto>`, otro nombre, otro puerto, sin puerto, mayúsculas, ausente y repetido: 403 | T4 |
| 22 | `Origin` | `http://127.0.0.1:<puerto>` pasa; `http://localhost:<puerto>` (enmienda de T4), otro origen, `null`, `POST` sin `Origin` y `Sec-Fetch-Site: cross-site`: 403 | T4 |
| 23 | Token | Ausente, erróneo, prefijo correcto, en la URL o en el cuerpo: 401 (o 404 por la consulta); el token no aparece en ninguna respuesta ni en el registro; estática: se compara con `hmac.compare_digest` | T4 |
| 24 | Métodos | `PUT`, `DELETE`, `PATCH`, `OPTIONS` y `HEAD`: 405, sin cabeceras CORS | T4 |
| 25 | Cuerpo | Sin `Content-Length`, mayor que el tope, otro `Content-Type`, `Transfer-Encoding`, JSON roto, raíz lista, clave repetida: 4xx y el manejador no se llama | T4 |
| 26 | Cabeceras | Las de S7 en respuestas 200, 4xx y 500; ninguna `Access-Control-*`; `Server` sin versión | T4 |
| 27 | Rutas | Desconocida, con `..`, con `%2e%2e`, con `//`, con consulta, `/static/x`: 404; ninguna abre un archivo | T4 |
| 28 | Errores y orden | Excepción en un manejador: 500 con cuerpo fijo. Una petición que falla S2, S4 o S5 nunca llega al ejecutor (espía) | T4 |
| 29 | CLI | Valores por defecto; `--port` fuera de rango: exit 2; destino inexistente o `~/.claude` sin permiso: exit 1; sin `--target` crea la carpeta temporal y la borra al cerrar; la consola no imprime rutas sin `--show-paths` e imprime la URL con el token una vez | T5 |
| 30 | Paneles disponibles | Sin `powershell.exe`: `-DryRun` deshabilitado con motivo. Sin `--claude-dir`: reporte deshabilitado. Sin `--project-dir`: sólo global | T5 |
| 31 | `GET /api/state` | Claves de lista cerrada; roles del manifiesto; no contiene el token | T6 |
| 32 | Configuración por API | Cargar, validar y guardar; errores por campo sin eco; 409 con `etag` viejo; archivo inválido exige `replace_invalid` | T6 |
| 33 | Lo que guarda la UI lo acepta el instalador | Matriz (nivel 3; dos alias; carpeta; todo junto; valores por defecto): guardar por API y `-DryRun` real con exit 0 y las líneas esperadas | T6 |
| 34 | `POST /api/dryrun` | Código, stdout y stderr del ejecutor; cuerpo distinto de `{}`: 400; ocupado: 409 `busy`; candado abandonado: 409 `job_hung_busy`; tope de tiempo: 504 `job_timeout` o `job_hung`; salida pasada del tope: 502; deshabilitado: 409 `panel_disabled` con motivo | T7 |
| 35 | `POST /api/report` | Parámetros de lista cerrada; inválidos: 400 sin ejecutar (`bad_kind`, `bad_lang`, `bad_date`, `bad_all`, `bad_window`); `project` sin `--project-dir`: 409 `panel_disabled`; carpetas inválidas: 409; resultado y códigos 0, 1, 2 y 3 tal cual | T7 |
| 36 | Ninguna ruta acepta rutas de disco | `target`, `path`, `claude_dir`, `project_dir` o `backup_dir` en cualquier cuerpo: 400 | T6, T7 |
| 37 | Estáticos | Los tres archivos son ASCII y se sirven byte a byte con su tipo; la lista es cerrada | T8 |
| 38 | Construcciones prohibidas | La lista de 3.8 no aparece en `index.html` ni en `app.js`; control de mutación sobre una copia en memoria | T8, T9 |
| 39 | Sin nombres de agente | Ningún nombre vigente ni anterior (`nm.ROLES`, `nm.LEGACY`) en `tools/ui_*.py` ni en `tools/ui_static/` | T8 |
| 40 | Rutas coherentes | Toda ruta `/api/...` de `app.js` está en la tabla del servidor y al revés | T9 |
| 41 | Sin promesas | Los textos de `app.js` e `index.html` pasan `promise_hits` | T8, T9 |
| 42 | README | Sección «UI local»: arranque, parámetros, sólo `127.0.0.1`, token, sólo `-DryRun`, carpeta temporal por defecto, `--allow-user-dir`, límites; «Estructura» y «Pruebas» al día; la frase «a mano» corregida | T10 |
| 43 | `CLAUDE.md` e `HISTORY.md` | Comandos, arquitectura, contrato con las pruebas y no obvios; entrada en `[Sin publicar]`; sin nombres anteriores fuera de zona ni promesas (casos 22 y 23 de la Fase 6 siguen verdes) | T10 |
| 44 | Lo que no cambia | `python -B tools/build_manifest.py --check` sale con 0; doce archivos gestionados | T10 |

## 4. Tareas

Reglas para todas:

- Primero la prueba que falla, después la implementación. Python con `-B`.
- Ningún agente lanza `tools/ui_server.py`, `install.ps1` ni `tools/usage_report.py` contra el
  `~/.claude` real: `--target`, `HOME`, `USERPROFILE` y `--claude-dir` siempre temporales.
- Código de `tools/ui_*.py` y de `tools/ui_static/` en ASCII; sin nombres de agente literales; nada
  personal (ni nombres ni rutas internas: usa `~`). Las pruebas que leen texto normalizan CRLF a LF.
- No se toca `install.ps1`, `tools/usage_report.py`, el manifiesto ni ningún archivo gestionado. Si
  una task cree necesitarlo, se detiene y lo informa.
- Ciclo por task: un `sindri` fresco y después `salomon`. Donde se indica, también `hector`.
- Al cerrar cada task, el mismo commit actualiza `PLAN.md` y la sección «Línea de tiempo y avance»
  del README con la aritmética de 4.6. Commits sin etiquetas de coautoría.

**Orden y paralelismo.** T1 y T2 comparten `tools/ui_config.py`: secuenciales. T3 toca archivos
disjuntos (`tools/ui_jobs.py`, `tests/test_ui_jobs.py`) y podría ir en paralelo con T1 y T2, cada
`sindri` en su worktree. T8 (estáticos) sólo necesita el contrato de 3.5 y podría adelantarse. Aun
así se recomienda **todo secuencial**: cada cierre edita `PLAN.md` y `README.md`, varias tasks tocan
`tests/test_rename.py`, y dos corridas de pruebas a la vez agotan la memoria del equipo.

Tamaños: S (hasta medio día de `sindri`), M (uno o dos archivos con lógica nueva), L (lógica nueva
con una matriz de pruebas amplia).

### Paso previo (sesión principal; no cuenta como unidad)

Al aprobar el plan: `PLAN.md` y el README suman la fila «7. UI local», 0 de 11, y la tabla «La Fase 7
por frentes»; el avance global baja de 100 % a 86 % (es lo esperado); la fila «Ahora» pasa a la
Fase 7. Este plan pasa a «aprobado» con las respuestas a la sección 6, y el backlog lo enlaza.
**Hecho el 2026-11-30.**

### Fase A: núcleo sin red

#### T1. Modelo y validación de la configuración — tamaño M — revisión de seguridad — HECHA (2026-11-30)

_Hecha: `tools/ui_config.py` y `tests/test_ui_config.py`; el corpus de `plans_dir` pasó a `tests/plans_ref.py`;
`test_ui_config.py` sumado a `PARAMETRIZED` (12 archivos). Revisada por `salomon` y `hector` sin Critical ni
Important. Las notas de esa revisión están en T2, T6 y T7._

- **Objetivo:** `validate_config` y `serialize_config` de 3.6, puras, atadas al instalador.
- **Archivos:** crear `tools/ui_config.py`, `tests/test_ui_config.py`; modificar
  `tests/test_rename.py` (sumar `test_ui_config.py` a `PARAMETRIZED`).
- **Pasos:** pruebas rojas de los casos 1 a 7. Constantes duplicadas con un comentario que nombra su
  origen en `install.ps1`. Lector de roles y rutas desde `install-manifest.json`. Validación de
  `level`, de la tabla de alias (V1 a V8) y de `plans_dir` (L1 a L5), con problemas `(campo, motivo)`.
  Serialización canónica.
- **Pruebas:** casos 1 a 7; `tests/test_rename.py` verde.
- **Aceptación:** los casos pasan; cambiar una constante en `tools/ui_config.py` sin cambiarla en
  `install.ps1` hace fallar el caso 1; ningún problema contiene un valor recibido; el módulo no
  importa nada de `tests/` ni hace E/S salvo leer el manifiesto; sin `re.I`.
- **Dependencias:** aprobación del plan.
- **Revisa:** `salomon` y `hector` (entrada de usuario).

#### T2. Lectura, escritura y política del destino — tamaño M — revisión de seguridad — HECHA (2026-11-30)

_Hecha: `tools/ui_config.py` (`read_config`, `write_config`, `check_target`, `ConfigRead`, `ConfigError`,
`ConfigConflict`, `TargetError`) y `tests/test_ui_config.py`; el corpus de `tests/plans_ref.py` pasó a tuplas y
`tests/test_plans.py` cambió una línea. Revisada por `salomon` y `hector` sin Critical ni Important. Siete pruebas se
saltan en Windows (6 de enlaces simbólicos, 1 del modo `0600` POSIX); la rama POSIX no está verificada (G1). Notas de
la revisión, abajo._

- **Objetivo:** `read_config`, `write_config` y `check_target` de 3.6.
- **Archivos:** modificar `tools/ui_config.py`, `tests/test_ui_config.py`.
- **Pasos:** pruebas rojas de los casos 8 a 13. Lectura única con tope; escritura con temporal
  exclusivo, `lstat` repetido y `os.replace`; `etag`; `replace_invalid`; `check_target` con la regla
  de `~/.claude`.
- **Pruebas:** casos 8 a 13.
- **Aceptación:** los casos pasan; el único nombre de archivo que el módulo abre para escribir es el
  temporal de su carpeta; ningún camino de error deja un temporal ni cambia el archivo; ningún mensaje
  contiene contenido del archivo ni rutas; el módulo nunca borra la configuración.
- **Dependencias:** T1.
- **Revisa:** `salomon` y `hector` (escritura en disco, validación de rutas, enlaces).
- **Nota de revisión de T1:** `read_config` debe rechazar claves repetidas con `object_pairs_hook` y buscar
  `__type` en el texto crudo, resolviendo los escapes `\uXXXX` antes de buscar. Caso que lo motiva:
  `{"plans_dir":"a__type","plans_dir":"planes"}` es válido en Python (gana la última clave) e inválido para el
  instalador. Además, no serializar excepciones ni su `__context__` hacia HTTP ni registros, y envolver
  `read_manifest` (ver T7).
- **Notas de revisión de T2 (para T6 y T10):**
  - T6 debe usar siempre la ruta que devolvió `check_target` al arrancar (una constante del proceso), nunca una
    ruta recibida en una petición, y llevar una prueba que ate el servidor a esa ruta.
  - T6 serializa los guardados con un `threading.Lock` (la comprobación del `etag` y `os.replace` no son atómicas
    entre sí).
  - T6 decodifica el cuerpo con `json.loads(..., parse_constant=...)`, como ya hace `read_config`.
  - T10 documenta que `CLAUDE_CONFIG_DIR` no se considera en `check_target`.
  - Minor abiertos: una ruta de más de 32 767 caracteres hace escapar `ValueError` en `read_config` y en
    `_folder_state` (solo si no pasó por `check_target`); `os.path.isabs` de Python 3.12 acepta `\Users\...`, que
    depende de la unidad; falta una prueba propia de `link` y `not_file` en `_STRUCTURAL` y del orden
    guarda-`etag`.
  - Límites aceptados: el `etag` de un archivo de más de 64 KiB que conserve tamaño y `mtime_ns` no cambia; ventana
    residual entre `_recheck` y `os.replace`; en Windows, ventana de Ctrl+C entre `os.open` y la asignación del
    descriptor; temporal abandonado si la carpeta cambia durante la operación; un reparse point que no sea enlace
    simbólico ni junction cuenta como enlace.

#### T3. Listas de argumentos y ejecución de procesos — tamaño M — revisión de seguridad — HECHA (2026-11-30)

_Hecha: `tools/ui_jobs.py` (`build_dryrun_argv`, `build_report_argv`, `run_job`, `JobResult`, `JobArgError`,
`JobError`) y `tests/test_ui_jobs.py` (casos 14 a 19); `test_ui_jobs.py` se sumó a `PARAMETRIZED` de
`tests/test_rename.py` (13 archivos). Revisada por `salomon` y `hector` sin Critical ni Important. Los casos de
PowerShell corren con Windows PowerShell 5.1 y se saltan si falta `powershell.exe`; la rama POSIX (`killpg`) no está
verificada (G1). Notas de la revisión, abajo._

- **Objetivo:** `build_dryrun_argv`, `build_report_argv` y `run_job` de 3.7.
- **Archivos:** crear `tools/ui_jobs.py`, `tests/test_ui_jobs.py`.
- **Pasos:** pruebas rojas de los casos 14 a 16; después los reales 17 a 19 (los de PowerShell copian
  `install.ps1` a un origen temporal, como `tests/test_install.py`).
- **Pruebas:** casos 14 a 19.
- **Aceptación:** los casos pasan; `-DryRun` no se puede omitir por ningún parámetro; ningún valor que
  no sea de lista cerrada o una fecha validada llega a una lista de argumentos; sin shell; un proceso
  que excede el tope muere y no queda huérfano; las instantáneas de los casos 17 y 19 muestran cero
  escrituras.
- **Dependencias:** aprobación del plan (independiente de T1 y T2).
- **Revisa:** `salomon` y `hector` (ejecución de procesos).
- **Notas de revisión de T3 (para T4, T5, T7 y T10):**
  - T4: no debe depender de que `run_job` vuelva dentro del plazo (`stream.close` puede bloquear si un nieto creado
    antes de la asignación al Job conserva la tubería). A `run_job` solo le pasa la salida de los constructores:
    `run_job` acepta cualquier `.exe` absoluto.
  - T5: usa la ruta fija `%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe` y no `shutil.which` (puede
    buscar primero en el `cwd`).
  - T7: mira `timed_out` y `truncated` ANTES de interpretar `code` (el proceso matado deja `code` 1, igual que un
    exit 1 legítimo; `code` puede ser `None`) y decide si pasa un entorno mínimo (con `env=None` se hereda
    `PYTHONPATH` y `PSModulePath`).
  - Minor abiertos: `proc.wait` no espera tras `TerminateJobObject` (asíncrono, unos 0,3 s; esperar sobre el
    handle); `killpg` con un pid reutilizado en POSIX (posible, sin verificar); falta una prueba de `C:relativa` en
    los constructores; el `except BaseException` es redundante con el `finally`; el verificador estático de
    `shell=True` es esquivable (`args=` por keyword, alias por asignación, `import *`): endurecerlo antes de T4.
  - Límites aceptados: carrera `Popen` a `AssignProcessToJobObject` de 0,35 a 0,62 ms medida por `hector` (un nieto
    puede quedar fuera del Job; la biblioteca estándar no ofrece `CREATE_SUSPENDED`); el instante del cierre; rama
    POSIX y PowerShell 7 sin verificar; `AssignProcessToJobObject` con un proceso ya dentro de otro Job sin
    verificar.

### Fase B: servidor

#### T4. Servidor y controles de seguridad — tamaño L — revisión de seguridad — HECHA (2026-11-30)

_Hecha: `tools/ui_server.py` (`make_server(config, runner=None, max_connections=16, request_deadline=10.0)`,
`ServerConfig`, `UIServer`, `UIHandler`), `tools/ui_static/` (tres marcadores ASCII) y `tests/test_ui_server.py`
(casos 20 a 28); `test_ui_server.py` se sumó a `PARAMETRIZED` de `tests/test_rename.py` (14 archivos). Revisada por
`salomon` y `hector` sin Critical ni Important. Enmienda del contrato: S2 y S4 aceptan sólo `127.0.0.1` y
`localhost` se rechaza (resuelve primero a `::1` y el servidor sólo escucha IPv4); los casos 21 y 22 de 3.10 se
ajustaron. Navegador real y cortafuegos sin verificar (G1/V del propietario). Notas de la revisión, abajo._

- **Objetivo:** el servidor con los controles S1 a S9 y la tabla de rutas, con manejadores de API
  todavía de relleno y los tres estáticos servidos desde la lista cerrada.
- **Archivos:** crear `tools/ui_server.py`, `tests/test_ui_server.py`, y `tools/ui_static/index.html`,
  `app.js` y `app.css` mínimos (un marcador de posición ASCII cada uno).
- **Pasos:** pruebas rojas de los casos 20 a 28. Fábrica `make_server(config, runner=None)` que
  devuelve el servidor sin arrancarlo (las pruebas la usan con el puerto 0); manejador basado en
  `BaseHTTPRequestHandler` (nunca `SimpleHTTPRequestHandler`); orden de comprobación de 3.4.
- **Pruebas:** casos 20 a 28.
- **Aceptación:** los casos pasan; ninguna ruta del disco se forma con datos de la petición; toda
  respuesta lleva las cabeceras de S7; el token no aparece en ninguna respuesta ni registro; una
  petición sin token válido no ejecuta ningún manejador.
- **Dependencias:** ninguna de código (usa relleno); va después de T3 por orden.
- **Revisa:** `salomon` y `hector` (autenticación, CSRF, DNS rebinding).
- **Notas de revisión de T4 (para T5, T6, T7 y T10):**
  - T5: abre e imprime siempre `http://127.0.0.1:<puerto>/` (con una prueba que lo fije; `localhost` no sirve de
    Host ni de Origin) y exige un puerto de 1024 a 65535 (`ServerConfig` acepta de 0 a 65535 para las pruebas).
  - T6: valida `type(x) is int` (no `bool`) y cadenas sin sustitutos (`surrogates`): `1e999` y `"\ud800"` pasan el
    analizador de T4 (que rechaza `NaN`, `Infinity` y claves repetidas); no debe serializar `NaN` (la salida usa
    `allow_nan=False` y un manejador que lo devuelva da 500).
  - T7: ejecuta el trabajo en un hilo con `join(timeout)` y responde 504 si no vuelve. `job_lock` se retiene mientras
    corre la función: si `run_job` no vuelve, todo `/api/dryrun` y `/api/report` da 409. Mira `timed_out` y
    `truncated` antes de `code`.
  - T10 (contrato y límites): `SO_EXCLUSIVEADDRUSE` sin prueba propia que falle (defensa en profundidad sobre
    `allow_reuse_address`); 503 de mejor esfuerzo en Windows (RST); DoS local residual por reconexión; memoria por
    cabeceras acotada sólo por el tope estándar; navegador real y cortafuegos sin verificar; rama POSIX sin verificar.
  - Minor abiertos: tope propio de bytes de cabecera (16 KiB); aceptar sólo `HTTP/1.0` y `HTTP/1.1` exactos
    (`HTTP/0.09` y `HTTP/00.9` pasan); 503 con `HTTP/1.0` y vaciado sin bloquear; vigilancia de los estáticos con
    `sys.addaudithook`; código duplicado (`_content_length`, cabeceras); rama de dos palabras redundante en
    `parse_request`; el conteo de hilos de la prueba de `Limits` puede ser frágil; endurecer el verificador estático de
    `shell=True` de `tests/test_ui_jobs.py` (`args=` por keyword, alias por asignación, `import *`; pendiente de T3).

#### T5. Arranque por línea de comandos — tamaño S — revisión de seguridad — HECHA (2026-11-30)

_Hecha: `main`, `build_parser`, `resolve_powershell`, `_panels`, `_cleanup_temp`, `_open_url`, `_start_url` y `_say` en
`tools/ui_server.py`, y los casos 29 y 30 en `tests/test_ui_server.py`. Revisada por `salomon` y `hector` sin Critical ni
Important. Límites: Ctrl+C real y `os.startfile` o navegador real sin verificar (G1/V del propietario); rama POSIX sin
verificar. `run_job` todavía no se importa en `ui_server.py`. Notas de la revisión, abajo._

- **Objetivo:** la CLI de 3.2: parámetros, carpeta temporal, política de `~/.claude`, mensajes,
  códigos de salida y paneles disponibles.
- **Archivos:** modificar `tools/ui_server.py`, `tests/test_ui_server.py`.
- **Pasos:** pruebas rojas de los casos 29 y 30. `main(argv)` con `argparse` (`allow_abbrev=False`,
  `type=` propios con mensaje fijo, como `_lang_arg`); `check_target`; `webbrowser` sólo con `--open`;
  limpieza de la carpeta temporal; Ctrl+C = 130.
- **Pruebas:** casos 29 y 30.
- **Aceptación:** los casos pasan; no existe forma de escuchar fuera de `127.0.0.1`; sin
  `--allow-user-dir`, un `--target` que resuelve a la carpeta de usuario da exit 1 antes de abrir el
  puerto; la consola no imprime rutas sin `--show-paths`.
- **Dependencias:** T2, T4.
- **Revisa:** `salomon` y `hector`.
- **Notas de revisión de T5 (para T6, T7 y T10):**
  - T7: `--claude-dir` y `--project-dir` no se validan al arrancar: `_dir_arg` solo exige texto no vacío, sin NUL y sin
    `-` inicial, y hace la ruta absoluta; aceptan una ruta que no existe y una ruta UNC, que provoca autenticación SMB
    saliente. T7 debe validarlas (existencia, carpeta, no UNC, sin `-` inicial) antes de pasarlas a
    `tools/usage_report.py`.
  - T6 y T7: `ServerConfig` lleva `powershell` (ruta fija o `None`) y `panels`
    (`{"dryrun" | "report_global" | "report_project": {"enabled", "reason"}}`, motivo fijo o `None`); los manejadores
    los leen de `server.config`.
  - T6: `daemon_threads = True`, así que un guardado o un trabajo en curso muere al cerrar el servidor y puede dejar un
    temporal `.synclayer-config.json.<hex>.tmp` en `--target`. T6 debe vivir con ello y documentarlo.
  - T7: la prueba estática de `tests/test_ui_jobs.py` que fija que `ui_server` no importa `run_job` debe ajustarse al
    importarlo. El verificador estático de `shell=True` de T3 sigue sin endurecer.
  - T10 (contrato y límites): `--open` solo abre en Windows; fuera de él avisa (la URL con el token quedaría en la línea
    de comandos del navegador). Subcarpeta o carpeta padre de `~/.claude` se aceptan como `--target` sin
    `--allow-user-dir` (decisión de T2); `CLAUDE_CONFIG_DIR` no se considera. `stdout` o `stderr` en `None` (`pythonw`)
    lanza `AttributeError`. Un proceso matado deja la carpeta temporal. El respaldo de `_say` sin `.buffer` escapa los
    bytes UTF-8 como `\xNN`. Ctrl+C real, `os.startfile` o navegador real y rama POSIX sin verificar.

#### T6. API de configuración — tamaño M — revisión de seguridad — HECHA (2026-11-30)

_Hecha: `_api_state`, `_api_config`, `_api_validate`, `_api_save`, `_save`, `CONFIG_ERROR_CODES` y `ServerConfig` (sin
`show_paths`, con `target_kind`) en `tools/ui_server.py`; `tests/test_ui_api.py` (casos 31 a 33 y 36; 63 o más pruebas) y
`PARAMETRIZED` de `tests/test_rename.py` con 15 archivos. Con `test_ui_server`, `test_rename`, `test_ui_jobs` y
`test_ui_config`: 482 pruebas, 7 saltadas. Revisada por `salomon` y `hector` sin Critical ni Important (`hector` solo en
revisión estática en esta ronda; la parte dinámica se cubrió con pruebas de concurrencia real y peticiones hostiles). El
caso 33 corre en Windows PowerShell 5.1 y se salta sin `powershell.exe`. Forma exacta de las respuestas: enmienda de
3.5 y 3.6. Notas de la revisión, abajo._

- **Objetivo:** `GET /api/state`, `GET /api/config`, `POST /api/config/validate` y
  `POST /api/config/save`.
- **Archivos:** modificar `tools/ui_server.py`; crear `tests/test_ui_api.py`; modificar
  `tests/test_rename.py` (`PARAMETRIZED`).
- **Pasos:** pruebas rojas de los casos 31 a 33 y 36. Cuerpos de claves cerradas; respuestas
  `{"ok": ..., "error": <código>, "problems": [[campo, motivo], ...]}`.
- **Pruebas:** casos 31 a 33 y 36.
- **Aceptación:** los casos pasan; ninguna respuesta repite un valor inválido; lo guardado por la UI
  pasa un `-DryRun` real (caso 33); un guardado fallido no cambia el archivo.
- **Dependencias:** T1, T2, T4.
- **Revisa:** `salomon` y `hector`.
- **Nota de revisión de T1 (`serialize_config`):** quitar o hacer privados los parámetros `roles` y
  `manifest_paths` (con listas vacías se saltan V6, V8 y L5). Exigir `type(data) is dict` y copiar una sola vez.
  Pasar siempre al validador los dos datos leídos de `read_manifest` al arrancar. Decodificar el cuerpo con
  `json.loads(..., parse_constant=...)` que rechace `NaN` e `Infinity`.
- **Notas de revisión de T6 (para T7, T8, T9 y T10):**
  - T7: el caso 36 manda `{clave: ruta}` a `/api/report` sin `kind` ni `lang`. Cuando T7 rechace con 400 un `kind`
    ausente, esa prueba ya no podrá fallar: mandar `kind` y `lang` válidos junto a la clave de ruta.
  - T7: ajustar la prueba estática de `tests/test_ui_jobs.py` que fija que `ui_server` no importa `run_job`, al
    importarlo. Validar `--claude-dir` y `--project-dir` (existencia, carpeta, no UNC, sin `-` inicial). Ejecutar el
    trabajo en un hilo con `join(timeout)` y responder 504. Mirar `timed_out` y `truncated` antes de `code`.
  - T9: leer el estado HTTP y el campo `error` (un 400 `invalid_config` trae `problems`) y mostrar la ruta del destino
    que viene en `/api/state`.
  - T10: documentar los límites de T6. (1) `daemon_threads` puede dejar `.synclayer-config.json.<hex>.tmp` en `--target`
    si el servidor se cierra durante un guardado. (2) Queda una ventana entre la recarga del manifiesto en `_save` y la
    lectura de `write_config`: si el manifiesto cambia justo ahí, el guardado puede dar 400 `config_serialize` sin
    `problems`. (3) Los análisis estáticos con `ast` de `tests/test_ui_api.py` son defensa en profundidad y se
    esquivan (`**body`, una copia del cuerpo con otro nombre, `getattr`). (4) Incidente de proceso: un archivo de pruebas
    sin versionar se perdió y se reescribió; lección: versionar al cerrar cada ronda.

#### T7. API de ensayo y de reporte — tamaño M — revisión de seguridad — HECHA (2026-11-30)

- **Objetivo:** `POST /api/dryrun` y `POST /api/report`, con candado y topes.
- **Archivos:** modificar `tools/ui_server.py`, `tests/test_ui_api.py`.
- **Pasos:** pruebas rojas de los casos 34 a 36, con ejecutor falso; una prueba de punta a punta por
  ruta con proceso real.
- **Pruebas:** casos 34 a 36.
- **Aceptación:** los casos pasan; nunca hay dos procesos hijos a la vez; un parámetro inválido no
  lanza ningún proceso; la salida se devuelve como texto dentro de JSON, sin interpretar.
- **Dependencias:** T3, T5, T6.
- **Revisa:** `salomon` y `hector`.
- **Nota de revisión de T1:** no serializar excepciones ni su `__context__` hacia HTTP ni registros; envolver
  `read_manifest` (puede lanzar `OSError`, `ValueError` o `UnicodeError`) y devolver un error de código fijo.
- **Resultado:** `tools/ui_server.py` (`_api_dryrun`, `_api_report`, `_start_job`, `_job_acquire`, `run_exclusive`,
  `_job_env`, `_job_python`, `_dir_problem`, `_job_response`), cambio en `tools/ui_jobs.py` (`build_report_argv` con
  `-I -B`), `tests/test_ui_api.py` (125 pruebas) y `tests/test_ui_jobs_dynamic.py` (nuevo, en `PARAMETRIZED`, que pasa a 16
  archivos). Suite acotada: 554 pruebas, 7 saltadas. Revisada por `salomon` en dos rondas sin Critical ni Important.
- **Notas de revisión de T7 (para T8, T9 y T10):**
  - T9: traducir `job_hung_busy` a «reinicia el servidor»; traducir `panel_disabled` (mostrando su `reason` fijo o
    `null`) y los códigos nuevos (`invalid_claude_dir`, `invalid_project_dir`, `invalid_path`, `bad_*`, `job_timeout`,
    `job_hung`, `output_truncated`, `job_failed`). Mostrar `stdout` y `stderr` como texto (`textContent`, nunca
    `innerHTML`): la salida de los procesos viaja tal cual y puede traer rutas. Avisar si `cut` es verdadero.
  - T10: documentar los límites. (1) Un nieto fuera del Job (carrera `Popen` a asignación de 0,35 a 0,62 ms; con el Job
    real el control murió en 1,5 s; con la asignación parcheada el hilo quedó bloqueado en la cola de `run_job`
    mientras vivió el nieto: medido ≥17 s y hasta 110 s) deja al servidor sin trabajos hasta que muera (409
    `job_hung_busy`); decisión de diseño: fallar cerrado, sin recuperación por tiempo (se quitó `ABANDON_LIMIT`).
    (2) `_dir_problem` solo mira el último componente (una junction intermedia a UNC no se detecta) y hay TOCTOU
    entre validar y usar (rutas de la CLI del propio usuario, fuera del modelo 3.3). (3) Pico de memoria por trabajo
    acotado, con búferes de hasta 32 MiB en bytes antes de recortar (medido: 16 MiB reales, pico de 84,1 MiB de working
    set y 75,0 MiB privados, límite de la prueba 400 MiB). (4) Rama POSIX (`killpg`, `start_new_session`), venv real,
    PowerShell 7 y estampida contra el tope de 16 conexiones sin verificar (G1). (5) `PATHEXT` hostil llega al hijo
    (contrato vigente; se endurece quitándolo de `JOB_ENV_NAMES`). (6) PowerShell añade por sí solo `PSModulePath`,
    `PSExecutionPolicyPreference` y `.CPL` a `PATHEXT`.
  - Proceso: `hector` no pudo ejecutar nada en sus dos revisiones (su contrato es de solo lectura), así que la parte
    dinámica (entorno, socket, salida grande, 30 POST simultáneos, candado abandonado) se hizo con `anubis` y pruebas
    reales. Medido: 30 POST simultáneos dieron 1 respuesta 200 y 29 respuestas 409, máximo 1 hijo vivo y ningún socket
    heredado.

### Fase C: página

#### T8. Página base y panel de configuración — tamaño M — HECHA (2026-12-01)

- **Objetivo:** la página real: lectura del token, envoltura de `fetch`, cabecera con el destino y
  formulario de configuración (cargar, validar, guardar, conflicto, archivo inválido).
- **Archivos:** modificar `tools/ui_static/index.html`, `app.js`, `app.css`; crear
  `tests/test_ui_static.py`; modificar `tests/test_rename.py` (`PARAMETRIZED`).
- **Pasos:** pruebas rojas de los casos 37 a 39 y 41. Catálogo de textos y de motivos en `app.js` con
  escapes `\u00xx`; los campos de alias se generan a partir de los roles de `/api/state`.
- **Pruebas:** casos 37 a 39 y 41.
- **Aceptación:** los casos pasan; ningún recurso externo; ninguna construcción prohibida; la página
  funciona con la CSP de S7 (comprobación manual del `sindri` en un navegador contra un destino
  temporal, anotada en su reporte; la definitiva es V1).
- **Dependencias:** T6.
- **Revisa:** `salomon`; `hector` sobre `app.js` (manejo del token e inserción en el DOM).
- **Resultado:** `tools/ui_static/index.html`, `app.js` y `app.css` reales; `tests/test_ui_static.py` (nuevo, 44
  pruebas, casos 37, 38, 39 y 41; estáticas, sin motor de JavaScript) y `tests/test_rename.py` (`PARAMETRIZED` pasa a 17
  archivos con `test_ui_static.py`). Suite acotada: 395 pruebas con `test_ui_server`, `test_ui_api` y `test_rename`, OK.
  Revisada por `salomon` en dos rondas sin Critical ni Important y por `hector` solo en estático (su contrato no le
  permite ejecutar). `salomon` y `sindri` comprobaron la página en Edge headless con servidores propios en siete
  escenarios (mejor esfuerzo; no es una prueba de la suite).
- **Notas de revisión de T8 (para T9 y T10):**
  - T9 (alcance ampliado con los Minor abiertos de `salomon`), pruebas: (i) la prueba del estado estructural no
    vigila el cálculo de `blocked` (anclar con la regex `blocked = status === "invalido" && (`); vigilar la guarda
    `generation` (exigir `generation += 1` antes de `var mine = generation` y `if (mine === generation)` en
    `.finally(`); el patrón de ids con el rol debe ser `\broles?\b|info\.roles`; anclar el bucle de foco ascendente y
    las llamadas a `describe(field, true)` y al empuje de `field.hint`; resolver `\u{73}` y las entidades HTML
    `&#115;` en `index.html` antes de buscar nombres; heurística del token más estricta (`encodeURIComponent(token)`,
    `[token].join`, `replaceState` dentro de una cadena); patrones prohibidos `setAttribute("formaction")`,
    `xlink:href` y `el["onclick"]=`.
  - T9, `app.js`: tras bloquear el guardado o tras guardar con éxito el foco se pierde (moverlo a `#status`, que
    tiene `tabindex=-1`) y `file-state` debe decir `file_blocked`; `problemLabel` muestra «level» y «plans_dir» en
    vez de «Nivel de esfuerzo» y «Carpeta de planes»; `config_hardlink` y `config_target` también son permanentes
    (marcar `blocked`); con el token ausente Recargar queda habilitado.
  - T9, además: paneles de ensayo y de reporte según el plan; traducir `job_hung_busy` («reinicia el servidor»);
    `panel_disabled` con su `reason`; mostrar `cut`; avisar de que `--all` puede tardar minutos; salida con
    `textContent`; caso 40.
  - T10: documentar los límites: sin pruebas de ejecución de JavaScript en la suite (la comprobación en Edge headless
    con CDP y node fue manual y de mejor esfuerzo, no es una prueba); clics reales, lector de pantalla y otros
    navegadores sin verificar (V1); la URL con `#t=` queda en el historial global del navegador antes de que corra el
    script (dentro del perfil del mismo usuario, fuera del modelo 3.3); recargar la página pierde el token (mensaje
    `no_token`). Lista de pasos manuales de V1 del propietario: (1) arrancar `python -B tools/ui_server.py --target
    <carpeta temporal vacía>` y abrir la URL en Edge o Chrome; (2) la barra queda sin `#t=...` y la cabecera muestra
    el tipo y la ruta; (3) con todo vacío, Validar y Guardar crea `{}`; (4) nivel 3, `plans_dir` `docs/x` y un alias:
    guardar; luego un `plans_dir` inválido (`A/b`): el error sale junto al campo; (5) cambiar un byte del archivo a
    mano y guardar sin recargar: «el archivo cambió, recarga»; (6) con un archivo `{no json`: recargar, Guardar pide
    confirmación; Cancelar no cambia nada y Reemplazar guarda; (7) con `--allow-user-dir` y un destino de usuario, el
    aviso es visible; tema oscuro y ventana estrecha; consola sin errores de CSP; (8) teclado (Tab, foco visible) y
    lector de pantalla; (9) F5 pierde el token y muestra el mensaje claro. El índice del README debe sumar la sección
    «UI local» cuando T10 la cree.
  - Proceso: `hector` solo hizo revisión estática en T6, T7 y T8 (su contrato no le permite ejecutar); la parte
    dinámica se cubrió con pruebas reales (`anubis` en T7; `salomon` y `sindri` en Edge headless en T8).

#### T9. Paneles de ensayo y de reporte — tamaño S — HECHA (2026-12-01)

- **Objetivo:** botones y salida de `-DryRun` (código de salida con su significado, stdout y stderr)
  y del reporte (tipo, idioma, ventana), con los estados deshabilitado, ocupado y tiempo agotado.
- **Archivos:** modificar `tools/ui_static/index.html`, `app.js`, `app.css`,
  `tests/test_ui_static.py`.
- **Pasos:** pruebas rojas del caso 40; ampliar 38 y 41.
- **Pruebas:** casos 38, 40 y 41.
- **Aceptación:** los casos pasan; toda salida entra con `textContent`; con `--all` la página avisa de
  que puede tardar minutos.
- **Dependencias:** T7, T8.
- **Revisa:** `salomon`.
- **Resultado:** `tools/ui_static/index.html`, `app.js` y `app.css` con los paneles de Ensayo (`POST /api/dryrun`,
  cuerpo `{}`) y de Reporte (`kind`, `lang`, `since`, `until`, `all`), y `tests/test_ui_static.py` ampliado (85
  pruebas; casos 38, 40 y 41). Suite acotada: 436 pruebas con `test_ui_server`, `test_ui_api` y `test_rename`, OK.
  Revisada por `salomon` en tres rondas sin Critical ni Important; `hector` solo en estático. `salomon` y `sindri`
  comprobaron la página con clics reales en Edge headless (CDP desde node), incluidos un ensayo real y un reporte real
  contra carpetas temporales (Edge aguantó un reporte de 315 s). Cambios frente al plan: plazos de la página 150 y 930
  s (3.8); escape de caracteres de control en la salida; ensayo marcado «anterior al guardado» tras guardar; el
  panel de proyecto solo existe si el servidor lo habilita; «todo el historial» excluye las fechas y avisa de que puede
  tardar minutos; `since` mayor que `until` se rechaza en la página. Los Minor de T8 se cerraron aquí.
- **Notas de revisión de T9 (para T10 y el cierre):**
  - T10 documenta los límites: Firefox corta una respuesta a los 300 s por defecto (sin verificar; Edge sí aguantó un
    reporte de 315 s); lectores de pantalla reales, otros navegadores, el plazo en vivo de 150 y 930 s, la rama de
    enlace simbólico de Configuración (no se pudo crear sin privilegio), el ensayo con PowerShell real y el reporte
    real contra datos reales (V1 del propietario) sin verificar.
  - Pasos V1 nuevos para los paneles: (1) clic real en Ensayo contra un destino temporal: código 0 o 3 según el
    destino y el foco vuelve al botón; (2) lector de pantalla: «Ejecutando...», «Terminado.» y el aviso de «todo el
    historial»; (3) reporte global, de proyecto, en inglés y con fechas, con un `--claude-dir` real; (4) ventana
    estrecha y tema oscuro; (5) arrancar sin `--claude-dir` y sin PowerShell: botones apagados con su motivo; (6) dos
    pestañas: la segunda ve «hay otro trabajo en curso»; (7) servidor colgado: «reinicia el servidor».
  - Hallazgo de proceso: `hector` solo hizo revisión estática en T6, T7, T8 y T9 (su contrato no le permite
    ejecutar); la parte dinámica la cubrieron `anubis` (T7) y `salomon` y `sindri` en Edge headless (T8, T9).
  - Hallazgo de proceso: los scripts que reescriben archivos con `open(..., 'w')` convierten LF en CRLF en Windows y
    la herramienta Write convierte los `\u00xx` de `app.js`: tras cada edición, verificar ASCII y ausencia de `\r`.
  - Hallazgo de proceso: el primer pase de pruebas de T9 dejó unas diez mutaciones que pasaban la suite y controles
    tautológicos; los verificadores anclados ejecutan ahora el verificador sobre el mutante.
  - Backlog aparte (no es de la Fase 7): cuatro líneas con caracteres bidi o de control literales en archivos de fases
    anteriores: `hooks/agent_guard.py` línea 55 (U+0001 y U+001F en un comentario; es un archivo gestionado, así que
    cambiarlo exige regenerar el manifiesto con `python -B tools/build_manifest.py`), `tests/test_install.py` línea
    3454 (U+202E) y `tests/test_usage_report.py` líneas 7106 y 7109 (U+202E). Pasarlos a escapes ASCII en una tarea
    aparte y extender `NoHiddenChars` a todo `tests/` y `hooks/` cuando se corrijan. Anotado en el backlog.

### Fase D: documentación y cierre

#### T10. Documentación — tamaño M — HECHA (2026-12-01)

- **Objetivo:** documentación al día. La prueba la escribe `sindri`; los textos, `shakespeare`.
- **Archivos:** crear `tests/test_phase7_docs.py`; modificar `README.md`, `CLAUDE.md`, `HISTORY.md`,
  `PLAN.md`, `docs/plans/2026-11-19-backlog-configuracion-y-reportes.md`.
- **Pasos:** prueba roja (casos 42 a 44). README: sección «UI local» (qué hace y qué no, arranque,
  tabla de parámetros, modelo de amenazas en lenguaje llano) y «Límites de la UI local» (sin pruebas
  de JavaScript; `http.server` no es un servidor endurecido; diferencias entre el validador y
  PowerShell 5.1; salida con caracteres no ASCII; el token queda en el historial del navegador y muere
  con el proceso; navegador real y cortafuegos sin verificar); «Estructura», «Pruebas» (conteos de la
  salida real) y la frase de la configuración «a mano». `CLAUDE.md`: comandos, arquitectura, contrato
  con las pruebas (constantes atadas, tabla de rutas, `PARAMETRIZED`, prohibición de `.svg`), no
  obvios (el destino se fija al arrancar; `-DryRun` fijo; `--stdout` fijo; el orden S1 a S10).
  `HISTORY.md`, `[Sin publicar]`. Nombres vigentes, sin tilde; sin porcentajes ni promesas en las
  secciones nuevas.
- **Pruebas:** casos 42 a 44; `tests/test_phase6_docs.py`, `tests/test_phase5_docs.py` y
  `tests/test_levels.py` verdes.
- **Aceptación:** los casos pasan; nada marcado [V] se documenta como probado; `git diff main --stat`
  no muestra cambios en `install.ps1`, `tools/usage_report.py`, `install-manifest.json`, `agents/`,
  `rules/`, `hooks/`, `docs/agentes.md` ni `assets/`.
- **Dependencias:** T9.
- **Revisa:** `salomon`.
- **Resultado:** `README.md` con «UI local» y «Límites de la UI local», índice, «Estructura» y «Pruebas»; `CLAUDE.md` con
  comandos, contrato con las pruebas y el conteo; `HISTORY.md`, `PLAN.md` y el backlog. `tests/test_phase7_docs.py` (casos
  42 a 44; 14 pruebas) y el ajuste de `PARAMETRIZED` en `tests/test_rename.py` (18 archivos). Sin cambios en `tools/`,
  `install.ps1`, el manifiesto ni los archivos gestionados. Revisada por `salomon`.

#### Cierre — HECHO (2026-12-01) (lo coordina la sesión principal; cuenta como una unidad)

- **C1. `anubis`:** suite completa con la salida a la vista; los 44 casos de 3.10 cubiertos.
- **C2. `hector`:** T1 a T9. Focos: escucha sólo en `127.0.0.1` y puerto sin reutilización; orden y
  completitud de S2 a S6; que ninguna petición sin token ejecute nada; DNS rebinding; que ningún valor
  del navegador forme una ruta o llegue a una línea de comandos fuera de las listas cerradas; que
  `-DryRun` no se pueda quitar; escritura sólo de `synclayer-config.json` dentro del destino (enlaces,
  junctions, carrera residual); fuga de valores, rutas o del token en respuestas, errores y registro;
  inserción en el DOM; CSP; la regla de `~/.claude`.
- **C3. `salomon`** sobre el cambio completo.
- **C4.** Memoria del proyecto actualizada por la sesión principal.
- **V1 (propietario; fuera del conteo):** lista manual en un navegador real contra un destino
  temporal: cargar, validar con un error, guardar, conflicto, `-DryRun`, reporte en `es` y `en`, y una
  petición desde otra pestaña de otro origen que debe fallar.
- **V2 (propietario; fuera del conteo):** uso con `--allow-user-dir` sobre su `~/.claude` y un reporte
  con su `--claude-dir` real.
- **I1 (fuera del conteo):** «Install as app» descartada (2026-11-30); sin trabajo pendiente (3.9).
- **Resultado del cierre (2026-12-01):**
  - C1: suite completa final sobre HEAD cffd2e6, 2540 pruebas, OK, 393 saltadas, 49 min 3 s, sin errores ni fallos (incluye
    las 14 de `tests/test_phase7_docs.py`). El error intermitente de una corrida anterior de 864 pruebas no reapareció en
    dos suites completas.
  - C2: `hector` (solo estático; su contrato no le permite ejecutar) sobre T1 a T9: sin Critical ni Important y cuatro
    Minor (M1 `visibleEscapes` de `app.js` no escapa U+200B a U+200D, U+2060 a U+2064, U+FEFF ni U+00AD; M2 `_job_env` arma
    `PATH` con `SystemRoot` sin validar; M3 un alias UNC de `~/.claude` podría esquivar `--allow-user-dir` en
    `check_target`, sin confirmar; M4 con `--target` en una carpeta compartida con otros usuarios locales las ventanas
    TOCTOU dejan de ser inofensivas).
  - C3: `salomon` sobre el cambio completo contra `main`: aprobado con observaciones, sin Critical ni Important y con los
    archivos protegidos sin diff. Observaciones Minor al backlog.
  - C4: memoria del proyecto a cargo de la sesión principal.
  - Decisión del propietario (2026-12-01): el cierre es solo documentación y backlog; los Minor de código no se corrigen
    ahora y van al backlog.

### 4.6 Unidades y aritmética de la línea de tiempo

La Fase 7 tiene **11 unidades**: T1 a T10 y el cierre. El paso previo, V1, V2 e I1 no cuentan.

| Frente | Unidades |
|---|---|
| A. Núcleo sin red | 3 (T1, T2, T3) |
| B. Servidor | 4 (T4, T5, T6, T7) |
| C. Página | 2 (T8, T9) |
| D. Documentación y cierre | 2 (T10, cierre) |

Con k unidades cerradas: Fase 7 = k ÷ 11. Proyecto completo = (600 + 100 × k ÷ 11) ÷ 7, con las
fases 1 a 6 al 100 %. Un cuadro = 10 %, redondeando al más cercano (la mitad exacta, hacia arriba).

| k | Fase 7 | Mostrado | Cuadros | Global | Mostrado | Cuadros |
|--:|--:|--:|--:|--:|--:|--:|
| 0 | 0 % | 0 % | 0 | 85,71 % | 86 % | 9 |
| 1 | 9,09 % | 9 % | 1 | 87,01 % | 87 % | 9 |
| 2 | 18,18 % | 18 % | 2 | 88,31 % | 88 % | 9 |
| 3 | 27,27 % | 27 % | 3 | 89,61 % | 90 % | 9 |
| 4 | 36,36 % | 36 % | 4 | 90,91 % | 91 % | 9 |
| 5 | 45,45 % | 45 % | 5 | 92,21 % | 92 % | 9 |
| 6 | 54,55 % | 55 % | 5 | 93,51 % | 94 % | 9 |
| 7 | 63,64 % | 64 % | 6 | 94,81 % | 95 % | 9 |
| 8 | 72,73 % | 73 % | 7 | 96,10 % | 96 % | 10 |
| 9 | 81,82 % | 82 % | 8 | 97,40 % | 97 % | 10 |
| 10 | 90,91 % | 91 % | 9 | 98,70 % | 99 % | 10 |
| 11 | 100 % | 100 % | 10 | 100 % | 100 % | 10 |

Por frente: 3 unidades (0, 33, 67, 100 %: 0, 3, 7, 10 cuadros); 4 unidades (0, 25, 50, 75, 100 %: 0,
3, 5, 8, 10); 2 unidades (0, 50, 100 %: 0, 5, 10). Con k de 8 a 10 el global muestra diez cuadros sin
estar al 100 %: manda el porcentaje escrito. Si una respuesta de la sección 6 añade tareas (P2, P8,
P9, P13), las unidades cambian y se recalcula con la misma fórmula.

## 5. Riesgos

| Riesgo | Mitigación |
|---|---|
| Una página web ajena ejecuta acciones contra el servidor local (CSRF) | Token en cabecera sin cookies, `Origin` obligatorio en `POST`, `Sec-Fetch-Site`, sin CORS; casos 22 a 25; foco de `hector` |
| DNS rebinding | `Host` de lista cerrada; caso 21 |
| El servidor queda expuesto a la red | Dirección fija en el código, sin `--host`; caso 20 |
| Otro proceso toma el puerto (Windows, `SO_REUSEADDR`) | `allow_reuse_address = False` y uso exclusivo; caso 20 |
| Inyección de comandos | Sin shell, listas de argumentos fijas, sólo valores de lista cerrada y fechas validadas; casos 14 a 16 |
| La UI instala o sobrescribe algo de verdad | `-DryRun` fijo en el constructor, sin `-Force`; `--stdout` fijo; casos 14, 15, 17 y 19 |
| La UI escribe fuera del destino | Nombre de archivo fijo, rechazo de enlaces, temporal en la misma carpeta, destino fijado al arrancar; casos 9, 10 y 13 |
| Se edita el `~/.claude` real sin querer | Carpeta temporal por defecto; rechazo sin `--allow-user-dir`; aviso visible en la página; caso 12 |
| El validador de Python y el instalador divergen | Constantes atadas a `install.ps1`, veredictos comparados con las referencias, caso 33 de punta a punta; la página dice que manda el `-DryRun` |
| Se pisa una configuración editada a mano | `etag` y 409; `replace_invalid` explícito; caso 11 |
| XSS con texto del reporte o del instalador | `textContent`, CSP sin `unsafe-inline`, construcciones prohibidas; caso 38 |
| El JavaScript no tiene pruebas de ejecución | Lógica en el servidor; `app.js` mínimo; pruebas estáticas; V1 manual. Se documenta como límite |
| `http.server` no está pensado para producción | Sólo `127.0.0.1`, una persona, topes de cuerpo y de tiempo; se documenta |
| Fuga de datos privados (rutas, reporte global, token) | Todo `/api/` exige token; `no-store`; sin registro de cuerpos; la consola sin rutas salvo `--show-paths`; casos 23, 26 y 29 |
| Un reporte largo bloquea la página | Servidor con hilos, candado de un trabajo, tope de 900 s, aviso con `--all` |
| Un nombre de agente literal se cuela en el código o en las pruebas nuevas | Roles desde el manifiesto; `PARAMETRIZED`; caso 39 |
| Una prueba nueva nombra `.svg` y rompe `tests/test_rename.py` | Sin recursos de marca en la fase; aviso en las reglas y en `CLAUDE.md` |
| La suite se alarga o agota la memoria | Ejecutor falso en casi todo; pocas pruebas con procesos reales; tasks secuenciales |
| «Install as app» exige algo incompatible (origen estable, service worker) | Punto de integración aislado en 3.9; ninguna task depende de él |
| El propietario espera instalar desde la UI | Recorte explícito en 1.1 y pregunta P2 antes de empezar |
| Un agente corre el servidor contra el `~/.claude` real | Regla en todos los prompts; valores por defecto seguros; `HOME` temporal en las pruebas |

## 6. Preguntas abiertas

Cada una tiene un valor por defecto, que es lo que el plan implementa si no hay respuesta.

**Respuestas del propietario (2026-11-30).** P1: `http.server`. P2: sólo `-DryRun`. P3: `~/.claude`
real sólo con `--allow-user-dir`. P5: `--claude-dir` obligatorio (sin él, el panel de reporte queda
deshabilitado). P8: texto preformateado. Las demás (P4, P6, P7, P9 a P12, P14, P15) quedan con su valor
por defecto. P13: «Install as app» descartada (I1), sin trabajo en esta fase. Las unidades no cambian:
11.

- **P1. Tecnología.** Por defecto: página local con `http.server` (lo pedido). Alternativa: ventana
  `tkinter`, sin puerto ni amenazas web, pero con peores pruebas y sin camino a una integración web.
- **P2. Instalación real desde la UI.** Por defecto: no; sólo `-DryRun`. Alternativa: una fase
  posterior con confirmación explícita, respaldo visible y `-Force` aparte (más tareas con revisión
  de seguridad).
- **P3. `~/.claude` real como destino.** Por defecto: rechazado salvo `--allow-user-dir`, con aviso en
  la página. Alternativa: prohibido del todo en esta fase.
- **P4. Reporte de uso.** Por defecto: sólo en pantalla (`--stdout`), sin escribir archivos.
  Alternativa: permitir también escribir en los destinos fijos de la herramienta.
- **P5. Carpeta que lee el reporte.** Por defecto: hay que pasar `--claude-dir`; sin él, el panel
  queda deshabilitado. Alternativa: leer `~/.claude` por defecto (sólo lectura).
- **P6. Puerto.** Por defecto: efímero. Alternativa: un puerto fijo por defecto (URL estable,
  posible choque con otro programa).
- **P7. Arranque.** Por defecto: `python -B tools/ui_server.py`, y el navegador sólo se abre con
  `--open`. Alternativas: abrirlo siempre; añadir un lanzador `.cmd` de doble clic en la raíz.
- **P8. Cómo se ve el reporte.** Por defecto: texto preformateado. Alternativa: un renderizador
  propio de tablas y títulos (una unidad más, con revisión de `hector`).
- **P9. Idioma de la UI.** Por defecto: sólo español (el reporte sí puede salir en inglés).
  Alternativa: español e inglés (una unidad más).
- **P10. Respaldo de la configuración al guardar.** Por defecto: sin respaldo; protegen el `etag` y la
  confirmación para un archivo inválido. Alternativa: copia `synclayer-config.json.bak` en el destino
  (un archivo más que el instalador no conoce).
- **P11. Marca en la página.** Por defecto: sin recursos de marca. Alternativa: favicon PNG y colores
  de `docs/brand/`.
- **P12. `docs/agentes.md`.** Por defecto: no se toca (archivo gestionado; el manifiesto no cambia).
  Alternativa: una línea que mencione la UI, con manifiesto regenerado.
- **P13. «Install as app».** Descartada (2026-11-30; ver 3.9 y el backlog): `hermes` informó qué es y el
  propietario la descartó. Nada se construyó para ella en esta fase.
- **P14. Pruebas del JavaScript.** Por defecto: estáticas más la lista manual V1. Alternativa: un
  motor de JavaScript como dependencia de pruebas (rompe «sólo biblioteca estándar»; no se recomienda).
- **P15. Paralelismo.** Por defecto: todo secuencial. Alternativa: T3 en paralelo con T1 y T2, en su
  propio worktree.
