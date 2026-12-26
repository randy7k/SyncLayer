# Backlog: reportes de uso y configuración de SyncLayer

> Estado (2026-11-24): **las fases 2 a 5 están desglosadas**; la Fase 5 está desglosada y aprobada, en curso
> (ver su sección). Las fases de abajo nacieron como intención del propietario (2026-11-19), no como un
> diseño; cada una empezó con una exploración cuyo resultado se le propuso al propietario antes de
> implementar nada. Las ideas marcadas «hipótesis» no están verificadas.
> Al desglosar una fase en tasks, se actualizan `PLAN.md` (detalle) y el resumen de la sección «Línea de tiempo y avance» del README.
> Los agentes se nombran aquí con los nombres vigentes (Fase 6); los anteriores y su equivalencia están en la
> sección «Nombres anteriores» del README.

Punto de partida: el instalador (`docs/plans/2026-11-19-instalador.md`) está en curso y es la
base de las fases 3 a 5, porque la configuración se aplica al instalar (ver «Restricción de
diseño»).

## Restricción de diseño: simple

- Un solo archivo de configuración para el usuario, legible a mano (hipótesis: JSON o
  `.md` con frontmatter; se decide en la exploración de la Fase 3).
- La configuración se aplica **al instalar** (`install.ps1` genera los archivos de
  `~/.claude/agents/` a partir de las plantillas del repo), no en tiempo de ejecución. Así
  Claude Code sigue leyendo archivos planos y no hay un servicio que mantener.
- Los valores por defecto reproducen exactamente el comportamiento actual: quien no configura
  nada no nota ningún cambio.
- Nada de lo que se declare debe prometer ahorro de tokens medido sin evidencia.

## Fase 2: reporte de uso de agentes

**Estado (2026-11-20).** Desglosada y en curso: el plan está en
[`2026-11-19-fase2-reporte-de-uso.md`](2026-11-19-fase2-reporte-de-uso.md). T1 a T8 cerradas;
siguen el cierre del núcleo y T9 (hook registrador, opcional). El texto
que sigue es el pedido original de la etapa 1.

**Pedido.** Ver cuánto se usa cada agente. Un `.md` por proyecto, dentro de cada uno, y un `.md`
global para comparar eficiencia contra otros conjuntos de subagentes o skills.

**Etapa 1 (exploración, `hermes` y `heimdall`).** Responder y proponer al propietario:

- Qué datos existen hoy y dónde (hipótesis: las transcripciones de sesión en
  `~/.claude/projects/` registran las llamadas a subagentes; los hooks `SubagentStop` o
  `PostToolUse` podrían registrar eventos). Verificar con la documentación oficial qué trae cada
  uno: modelo, tokens, duración, resultado.
- Qué es «eficiencia» medible sin inventar: llamadas por agente, tokens por llamada, hallazgos
  Critical/Important encontrados por llamada del `salomon`, rondas de corrección por task,
  tiempo. Cuáles se pueden obtener y cuáles no.
- Forma de presentarlo, con opciones y una recomendación: Markdown con tablas y barras de texto
  (sin dependencias) frente a un SVG generado (como los de `assets/brand/`). Dónde vive cada
  reporte (el del proyecto en `docs/` del proyecto; el global en una carpeta de usuario) y quién
  lo genera (un script de biblioteca estándar invocado a mano, no un proceso residente).
- Cómo comparar contra «otros subagentes o skills» con datos comparables: qué hay que registrar
  de ambos lados y qué no se puede comparar honestamente.
- Privacidad: el reporte nunca copia contenido de las conversaciones, sólo conteos y métricas.

**Salida de la etapa 1:** un documento corto con las opciones, la recomendación y las
preguntas abiertas. Sin código.

## Fase 3: esfuerzo configurable (5 niveles)

**Estado (2026-11-20).** Plan aprobado:
[`2026-11-20-fase3-esfuerzo-configurable.md`](2026-11-20-fase3-esfuerzo-configurable.md), rama
`feat/esfuerzo-configurable`. T1 a T6 cerradas (T4 sin correr la compuerta G1, por decisión del
propietario). T7 y el cierre en curso. La compuerta G1 sigue pendiente del propietario y no bloquea. Los niveles 1 a 4 se aplican; el efecto real
de `effort:` en Claude Code no está verificado en una máquina real.

**Pedido.** Subir o bajar el consumo según los tokens que queden: por ejemplo, que `atlas`
pase de `claude-fable-5-2` a `opus` al bajar el esfuerzo.

**Etapa 1 (exploración).**

- Definir los 5 niveles como perfiles que asignan un modelo a cada agente (hipótesis: nivel 5 =
  la asignación actual; niveles menores bajan primero los agentes más caros: `atlas`, luego los
  de `opus`). Proponer la tabla nivel × agente y justificarla con la documentación de modelos.
- Verificar si Claude Code ofrece un control propio de esfuerzo o de modelo por subagente
  (campo `model:` del frontmatter; variables `CLAUDE_CODE_SUBAGENT_MODEL` y
  `CLAUDE_CODE_SUBAGENT_MODEL_FORCE`) y cómo se combina con la configuración de SyncLayer.
- Mecanismo: el instalador escribe el `model:` según el nivel elegido (cambiar de nivel =
  reinstalar) frente a depender de variables de entorno (cambio inmediato, pero global y menos
  explícito). Proponer una recomendación.
- Qué cambia además del modelo y qué no se debe tocar: el esfuerzo no puede quitar `salomon` ni
  `hector` de los cambios sensibles sin que el propietario lo decida expresamente.
- Aviso honesto en el README: bajar el nivel cambia la calidad esperada de las revisiones.

## Fase 4: nombres de agentes configurables

**Pedido.** Que el nombre de un agente no sea fijo (por ejemplo, «el amigo QA»).

**Etapa 1 (exploración).**

- Inventariar dónde aparece cada nombre: `name:` del frontmatter, el archivo, las reglas de
  orquestación (`rules/agentes.md`), la guía (`docs/agentes.md`), las descripciones de las
  delegaciones («Sindri (Sonnet): …»), el hook (`$HOME/.claude/hooks/agent_guard.py` y su
  modo, que se enlaza desde el frontmatter, no por nombre: verificar), las pruebas y el manifiesto.
- Mecanismo propuesto (hipótesis): tabla de alias en el archivo de configuración; el instalador
  renombra el archivo y reemplaza el nombre en las reglas y descripciones. El rol sigue siendo
  el id estable interno.
- Riesgos a evaluar: nombres que choquen con agentes de otros plugins, caracteres válidos,
  que `rules/agentes.md` siga coherente tras el cambio y que la copia inversa y el manifiesto
  sigan funcionando (el manifiesto hoy fija las rutas).
- Qué pasa con un proyecto que tenga `.claude/agents/<nombre>.md` del nombre viejo.

**Estado (2026-11-24).** Desglosada y en curso: plan
`docs/plans/2026-11-22-fase4-nombres-configurables.md` (9 unidades). T1 a T8 hechas (la T8 es la
documentación: README, `CLAUDE.md`, `HISTORY.md` y `docs/agentes.md`); falta el cierre (`anubis`,
`hector` y `salomon` sobre el cambio completo). Los alias se aplican, pero su efecto en un Claude Code
real no está verificado: es la compuerta G1 del propietario (incluido el caso P10, dos archivos del mismo
ámbito con el mismo `name:`).

**Tarea pendiente para después de la Fase 4 (decisión P11, 2026-11-23).** `Get-Prop` desenrolla las
listas de un elemento, así que `path`, `sha256`, `written`, `level`, `schema`, `algorithm` y `eol` del
estado, y `schema`, `path`, `sha256` y `algorithm` de `install-manifest.json`, aceptan `[valor]` en lugar
de `valor` (defecto heredado de las Fases 1 y 3; no es un hueco conocido, pero contradice «tipos
estrictos»). Corregirlo en una tarea aparte: usar `Get-PropRaw(...).Value` en `Get-ManifestEntries`,
`Read-Manifest` y `Read-State`, con la prueba roja primero (un estado y un manifiesto con cada campo como
lista de un elemento deben rechazarse). Mientras tanto está documentado como límite en el `README.md`
(«Límites del instalador») y en `CLAUDE.md`. No cambia las 9 unidades de la Fase 4.

## Fase 5: otras configuraciones dinámicas

**Estado (2026-11-24).** Desglosada y aprobada; en curso: plan
[`2026-11-24-fase5-configuraciones-dinamicas.md`](2026-11-24-fase5-configuraciones-dinamicas.md) (9
unidades), rama `feat/configuraciones-dinamicas`, aprobado por el propietario con los valores por
defecto de P1 a P14. Entran carpeta de planes, idioma del reporte de uso y perfiles por proyecto (sólo
documentación); el resto de las candidatas de abajo se descarta con motivo en el plan (sección 1.2). El
texto que sigue es el pedido original.

**Pedido.** Buscar qué más se puede configurar sin complicar el proyecto.

**Etapa 1 (exploración y propuesta).** Candidatas a evaluar, cada una con su costo de
mantenimiento; se proponen sólo las que valgan la pena:

- Activar o desactivar agentes por usuario (por ejemplo, sin `hector`).
- Herramientas (`tools:`) por agente, dentro de un mínimo seguro.
- Idioma de los reportes (hoy en español; los prompts son en inglés).
- Carpeta de planes (`docs/plans/` por defecto) y convención de commits.
- Estrictez de la guarda (qué modos de `agent_guard.py` se enlazan), sin ofrecer nada que la
  documente como sandbox.
- Perfiles por proyecto (`.claude/agents/` ya reemplaza al global; ver si basta con documentarlo).
- Descartar explícitamente lo que añada complejidad sin valor, y decir por qué.

## Candidata (2026-11-27): «Install as app» de Anthropic

**Pedido.** Evaluar la función «Install as app» de Anthropic (nombre dado por el propietario; sin
verificar qué es ni cómo funciona) para distribuir o instalar este módulo, como alternativa o
complemento a `install.ps1`.

**Etapa 1 (exploración, sin código).** `hermes` confirma con documentación oficial qué es la función, en
qué productos existe (Claude Code, escritorio, web), qué se puede empaquetar con ella (agentes, reglas,
hooks, `docs/`) y si permite lo que hoy hace el instalador: hash canónico, respaldo, niveles, alias,
carpeta de planes y `-DryRun`. Después se decide si encaja, se descarta con motivo o se desglosa en
unidades. Hasta entonces no hay estimación ni fase asignada.

**Resultado (2026-11-30): descartada.** `hermes` verificó con documentación oficial: «Install as app» es una
función beta de Claude Desktop (Mac y Windows) que instala un artifact como app de escritorio. No distribuye
agentes, reglas ni hooks, y no tiene hash, respaldo, niveles, alias, carpeta de planes ni `-DryRun`. Fuente:
support.claude.com, «Install an artifact as an app». La alternativa oficial de distribución son los plugins de
Claude Code (marketplace), que quedan como idea aparte: no tienen hogar para `rules/agentes.md`, ignoran `hooks:`
en el frontmatter de los agentes (de ahí viene la guarda) y renombran los agentes a `<plugin>:<nombre>`; no se
verificó que el plugin haga hash ni dry-run. La necesidad de una interfaz se cubre con la Fase 7 (UI local),
plan `docs/plans/2026-11-30-fase7-ui-local.md`.

## Candidata (2026-12-01): caracteres bidi y de control literales en archivos de fases anteriores

**Motivo.** El repositorio es público y un carácter bidi o de control literal en el código permite el patrón
«Trojan Source» (el texto que se lee no es el que se ejecuta). En la Fase 7 (T9) se añadió el escaneo
`NoHiddenChars` de `tests/test_ui_static.py` sobre `tools/ui_static/*`, `tools/ui_*.py` y `tests/test_ui_*.py`; al
escanear el resto aparecieron cuatro líneas de fases anteriores.

**Qué hacer (tarea corta y aparte; sin estimación asignada).** Pasarlas a escapes ASCII: `hooks/agent_guard.py` línea
55 (U+0001 y U+001F en un comentario; es un archivo gestionado, así que cambiarlo exige regenerar el manifiesto con
`python -B tools/build_manifest.py` y reinstalar la copia en `~/.claude/hooks/`), `tests/test_install.py` línea 3454
(U+202E) y `tests/test_usage_report.py` líneas 7106 y 7109 (U+202E). Después, extender `NoHiddenChars` a todo
`tests/` y `hooks/`.

## En curso (2026-12-04): Fase 9

Su plan está enmendado (D21: cinco copias, sin `anubis`) y la fase empezó el 2026-12-04 en la rama `feat/nivel-por-proyecto`, desde `main` con la Fase 8 integrada
(comandos `/sl-*`; plan: `docs/plans/2026-12-01-fase8-comandos-sl.md`). Ya suma al avance de `PLAN.md` y del `README.md` (4 de 5 con T4 hecha; el global baja al sumar una fase, y es lo esperado: la cifra está en `PLAN.md`).

- **Fase 9: nivel por proyecto** (5 unidades). Plan: `docs/plans/2026-12-01-fase9-nivel-por-proyecto.md`.

## Candidata de T1 de la Fase 8 (2026-12-01): avisar de los archivos con nombre anterior sin depender del estado

`HUERFANO=0` desde la segunda corrida no significa que no queden archivos `agents/<anterior>.md` (el estado nuevo no los nombra).
Candidata (tamaño S, sin implementar; el propietario decidió no hacerla en la Fase 8): en el Paso 5, para cada par de `$LegacyRoles`,
si `agents/<anterior>.md` existe, no es un destino actual y no salió ya como `HUERFANO`, avisar por stderr sin sumar al `Resumen`;
el archivo nunca se abre, respalda ni borra. Costo: unas 15 a 25 líneas en `install.ps1`, prueba roja y cambio del caso 19, README y
`HISTORY.md`. Riesgos: falsos positivos con nombres anteriores que son palabras comunes (un agente propio del usuario podría llamarse igual), ruido sin
desactivación, `File.Exists` sin distinguir mayúsculas en Windows, y cambia la salida que verán la UI local y los comandos `/sl-*`.
Los alias sustituidos siguen dependiendo del estado.

## Pendientes del cierre de la Fase 7 (2026-12-01)

Hallazgos Minor del cierre de la Fase 7 (`hector`, solo estático, y `salomon` sobre el cambio completo; ninguno Critical ni
Important). Decisión del propietario (2026-12-01): el cierre fue solo de documentación y backlog, así que estos Minor de
código no se corrigieron y quedan pendientes. Prioridad de todos: Minor; sin estimación asignada. Las líneas son las del cierre
y pueden moverse.

- **M1.** `tools/ui_static/app.js:213` (`visibleEscapes`): no escapa los invisibles U+200B a U+200D, U+2060 a U+2064, U+FEFF ni
  U+00AD. Ampliar la lista y la prueba de `tests/test_ui_static.py`.
- **M2.** `tools/ui_server.py:461` (`_job_env`): arma el `PATH` del hijo con `SystemRoot` sin validar. Validarlo como
  `resolve_powershell` (`_SYSTEM_ROOT`).
- **M3.** `tools/ui_config.py:615` (`check_target`, con las comprobaciones de las líneas 603 a 637): un alias UNC de
  `~/.claude` podría esquivar `--allow-user-dir`. Sin confirmar: reproducir primero con una prueba.
- **M4.** Documentado en el `README.md` («Límites de la UI local»): `--target` debe ser una carpeta privada del usuario; en
  una compartida, las ventanas TOCTOU aceptadas dejan de ser inofensivas. Sin cambio de código previsto.
- **Código muerto** (`salomon`, observación 4): `effective_level` y `plans_dir_effective` de `tools/ui_config.py:92` y
  `tools/ui_config.py:97` solo los usan pruebas. Quitarlas con sus pruebas o usarlas.
- **Duplicación** (`salomon`, observación 5): `TARGET_ERROR_TEXT` de `tools/ui_server.py:922` frente a `TARGET_MESSAGES` de
  `tools/ui_config.py:265`; `_no_duplicates` y `_bad_constant` de `tools/ui_server.py:207` y `:203` frente a `_pairs` y
  `_reject_constant` de `tools/ui_config.py:314` y `:323`; y dos `_load_manifest` de contratos opuestos
  (`tools/ui_server.py:334` y `tools/ui_config.py:189`).
- **Caracteres literales** (`salomon`, observación 6): `tests/test_ui_static.py` (alrededor de la línea 1631) lleva U+2028 y
  U+2029 literales y `HIDDEN_RANGES` no los incluye. Pasarlos a escapes ASCII y añadirlos al rango; es de la misma familia que
  la candidata de caracteres bidi de arriba.
- **`docs/agentes.md:16`.** La fila de `synclayer-config.json` dice «Lo escribís vos a mano (campos `level`, de 1 a 5, y
  `aliases`)»: ya no refleja la UI local ni `plans_dir`. Es un archivo gestionado y transformado al instalar: al cambiarlo se
  regenera el manifiesto (`python -B tools/build_manifest.py`) y se usa `<nombre>` y `<alias>`, sin nombres de rol. Ir con la
  Fase 8. **Sin cambio en T12:** al revisarlo en T12 la fila ya nombraba los comandos `/sl-level`, `/sl-alias` y `/sl-plans`, la UI local y `plans_dir`, así que no hizo falta tocarla. Lo que T12 cambió en la guía es la fila de `skills/` y la sección «Comandos» (el prefijo `/synclayer-<comando>` y `handoff`).

## Pendientes del cierre de la Fase 8 (2026-12-03)

Lo que dejaron T12 y las notas de T3 a T11 del plan `docs/plans/2026-12-01-fase8-comandos-sl.md`. Todo es candidata, sin tarea asignada ni
estimación; ninguno es Critical ni Important. Las rutas y los nombres de función pueden moverse.

- **Resultado de T1 (decisión D7 del propietario).** `HUERFANO=0` desde la segunda corrida no es un defecto: el estado nuevo no nombra los
  archivos `agents/<anterior>.md`, que siguen en el disco. Se reforzó la frase del README y no se cambió código. La detección de archivos con
  nombre anterior sin depender del estado sigue como candidata (ver «Candidata de T1 de la Fase 8»).
- **Variante A de las skills.** La Fase 8 eligió la variante B (el modelo ejecuta una línea exacta con el permiso normal de la herramienta).
  La variante A (un bloque `!` con `allowed-tools`) queda como candidata, sólo después de V0 del propietario (comprobar el formato de las
  skills en Claude Code).
- **Skills en el reporte de uso.** Decidir si el reporte de uso (`tools/usage_report.py`) debe reconocer las skills `sl-*` y `synclayer-*` como
  un conjunto propio de SyncLayer. No se miró cómo salen hoy en el reporte.
- **`plans_dir` propio de cada proyecto.** La carpeta de planes es una por `-Target`. Decidir si se hace aparte o si sigue a la Fase 9.
- **Plan de la Fase 9.** `docs/plans/2026-12-01-fase9-nivel-por-proyecto.md` (5 unidades, sin implementar; su rama sale tras cerrar e
  integrar la Fase 8). La gramática reservada (`--cwd`, `--inherit` y `MSG_PROJECT_PHASE9`) ya está en `tools/sl_cli.py` y en el lanzador.
- **Alinear `install.ps1` con los rechazos más estrictos del lanzador.** Hoy el instalador puede escribir un puntero `synclayer-source.json`
  que el lanzador rechaza (enlaces y reanálisis, unidades no fijas, más caracteres invisibles). Sin tarea asignada desde T9 y T11.
  Fase 11: T1 y T2 hechas; falta documentar en el cierre (README y Límites del instalador): el instalador es más estricto que el lanzador con
  Cn y con carpetas que no puede listar; regresión de D37 (clon bajo junction, OneDrive o disco no fijo ya no instala); queda la ventana
  TOCTOU residual entre revalidar y escribir y `subst` sin verificar.
- **Candado entre procesos para `apply --confirm`.** Dos `apply --confirm` a la vez pueden correr dos instaladores. Un candado `O_EXCL` en el
  destino lo evitaría.
- **Mensajes del instalador con `skills/` y `synclayer/`.** El mensaje de reanálisis no nombra la causa cuando una de esas carpetas es un
  enlace, y el exit 3 de una skill propia clasificada `MODIFICADO` recomienda la copia inversa, que para una skill propia no aplica. Mejorar
  el mensaje del reanálisis y añadir una pista para `MODIFICADO` en skills propias.
- **Mover la escritura de `handoff` a `sl_cli`.** Hoy el modelo escribe `.synclayer/handoff.md` con sus herramientas de archivo y la defensa
  contra un archivo versionado o un enlace es sólo texto. Escribir por `sl_cli` sería la defensa real.
- **Hash completo de `install.ps1` en la huella.** Hoy la huella cubre su prefijo de 64 KiB más el tamaño y la fecha: un cambio más allá del
  prefijo que conserve ambos no se ve.
- **Comprobar dueño y DACL del clon.** El lanzador no mira quién puede escribir en la carpeta del clon, que entra en la base de confianza.
- **`ui_server.MSG_USAGE`.** Dice «vea las opciones con -h». Programa no tocado en la Fase 8.

## Pendientes de T1 de la Fase 9 (2026-12-04)

Hallazgos abiertos de la revisión de `salomon` (Minor) y `hector` (Low) sobre el modo `install.ps1 -Project`; ninguno es Critical, Important ni Medium. Sin tarea
asignada ni estimación. **TRASLADADOS A «Límites de los comandos» DEL README por T4 (2026-12-07)**: M3, M4, el mensaje confuso, L1 a L5 están cubiertos allí (viñetas «Nivel por proyecto: ...»); siguen abiertos como candidatas de código. Las líneas y los nombres pueden moverse.

- **M1 (`salomon`), CERRADO (2026-12-04).** Sin prueba de «el proyecto está dentro de `-Target`» por identidad: la cubre `test_f9t1_p3_a_project_inside_a_target_reached_by_a_junction_is_rejected_by_identity` (rojo con mutante, verde con el script).
- **M2 (`salomon`), CERRADO (2026-12-04).** Rechazo por identidad de `-BackupDir` dentro del proyecto: lo cubre `test_f9t1_p3_the_backup_dir_junction_to_the_project_is_rejected_by_identity` (rojo con mutante, verde con el script).
- **M3 (`salomon`).** Un alias global con la palabra `hook` (por ejemplo `webhook-dev`) da exit 1 de TODO el modo proyecto (la comprobación sobre `$outBytes`).
  Documentarlo o dar un mensaje con el rol y la causa. Además, el comentario de `Test-FrontmatterHasHooks` dice que un falso positivo sólo deja un agente
  sin copiar: es cierto para el origen, no para la salida.
- **M4 (`salomon`).** Una clave YAML entre comillas con escapes (`"\x68ooks":`) no contiene `hook` literal y no se detecta. POSIBLE: el origen es base de
  confianza (D6).
- **Mensaje confuso.** El motivo «su carpeta .claude es -Target (la carpeta personal no es un proyecto)» confunde cuando el proyecto no es la carpeta personal.
- **L1 (`hector`).** Las cadenas de ancestros de `-Target`, `HOME` y `-BackupDir` son textuales: una junction en un ancestro esquiva «contiene a». Arreglo
  posible: `GetFinalPathNameByHandleW`.
- **L2 (`hector`).** TOCTOU residual en las carpetas superiores del proyecto (una carpeta creada en la raíz de una unidad hereda escritura para `Authenticated Users`).
- **L3 (`hector`).** El aviso de guarda mira el nombre de archivo y no el `name:` del frontmatter: un `.claude/agents/otro.md` con `name: anubis` reemplaza al
  global sin aviso; igual con las copias.
- **L4 (`hector`).** Rutas con barras mezcladas, y unidades de red mapeadas o `subst` a red, sin confirmar.
- **L5 (`hector`).** `Add-Type` necesita `csc.exe` y falla cerrado bajo Constrained Language Mode, WDAC o AppLocker; un tipo `SyncLayerFolderId` ya cargado por un
  perfil se reutilizaría. Un proyecto bajo OneDrive con Files On-Demand puede caer en «punto de reanalisis» (POSIBLE). En ReFS el índice es de 64 bits y los
  falsos positivos de identidad sólo van hacia el rechazo. Un `~<dígito>` legítimo (`proj~1`) se rechaza.

## Pendientes de T2 de la Fase 9 (2026-12-04)

Hallazgos abiertos de la revisión de `salomon` y `hector` sobre `tools/sl_cli.py` (proyecto actual y `level N` de proyecto). Ninguno es Critical, Important ni Medium. Sin tarea
asignada ni estimación. Los números siguen la lista de `hector`. **TRASLADADOS A «Límites de los comandos» DEL README por T4 (2026-12-07)**: L3, L5, L6, `.git` en la carpeta personal, `odd_name` con TEMP corto, estado de proyecto inválido («desconocido») y `{}` inválido están cubiertos allí; lo que pedía a T3 y T4 está hecho (T3 retiró `MSG_PROJECT_PHASE9`, sumó la línea del agente con guarda y el sufijo «(global)»; T4 regeneró las skills y el manifiesto y corrigió el README). Siguen abiertos como candidatas de código.

- **L3 (`hector`).** La identidad de la carpeta personal (HOME, USERPROFILE) y de `-Target` se compara con `os.path.samefile`, que sigue enlaces; una variante por `realpath` o
  `GetFinalPathNameByHandleW` sería más firme. Lo mismo vale para `install.ps1` (L1 de T1).
- **L5 (`hector`).** TOCTOU entre `_resolve_project` y `write_config`: la raíz puede cambiar (por ejemplo, por una junction) entre validar y escribir. `write_config` revisa el
  destino, pero no la cadena de carpetas superiores del proyecto.
- **L6 (`hector`).** Unidades de red y `subst`: no están verificadas; con SMB `samefile` puede dar índice de archivo 0 y comparar mal. Falla hacia el rechazo o hacia la aceptación según el caso.
- **`.git` en la carpeta personal (`salomon`).** Un `.git` en `~` hace que un proyecto bajo `~` sin git propio suba hasta `~` y se rechace (`personal`). Documentarlo en «Límites de los comandos».
- **`odd_name` con TEMP en forma corta (`salomon`).** Un componente `~<dígito>` (por ejemplo `RRIVER~1` en TEMP) se rechaza aunque el proyecto sea legítimo.
- **Estado de proyecto inválido (`salomon`).** Da el nivel efectivo «desconocido»: desviación consciente de la sección 3.4 del plan. Decidir si se deja o se vuelve a la redacción del plan.
- **`{}` en la configuración del proyecto.** Es inválido (`falta level`), igual que en `install.ps1 -Project`. T3 debe fijar qué hacen `dryrun` y `apply` de proyecto con `{}` (exit 1 sin lanzar).
- **T3 debe:** retirar `MSG_PROJECT_PHASE9` con una prueba que falle primero; sumar la línea «Agente con guarda» del instalador al ensayo de proyecto; y poner el sufijo «(global)» en
  `Pendiente de aplicar` cuando se hable de la global.
- **T4 debe:** regenerar las skills (`python -B tools/build_commands.py`, y el manifiesto) y corregir el README donde dice que `level N` sin `--global` se rechaza y que `status`
  termina con «Fase 9, no disponible» (secciones «Comandos» y «Límites de los comandos»).

## Pendientes de T3 de la Fase 9 (2026-12-04)

Hallazgos abiertos de la revisión de `salomon` y `hector` sobre `tools/sl_cli.py` (ensayo y aplicar del proyecto, `status`, `level --inherit` con borrado). Ninguno es Critical ni High. Sin
tarea asignada ni estimación, salvo lo que se asignaba a T4. **TRASLADADOS A «Límites de los comandos» DEL README por T4 (2026-12-07)**: el TOCTOU entre comprobar y `os.unlink`, Ctrl+C durante `level --inherit --confirm`, el alcance por defecto que decide el repositorio y la lista de límites de la sección «T4 debe» (copia enlazada, alias anterior, archivo propio con nombre de copia, `.git` en la carpeta personal, `odd_name`, estado inválido, raíz no resoluble con configuración). Lo de «T4 debe» sobre las skills (`--inherit` y `--global`, retirar las frases, `timeout: 300000` en `status`, la regla `ask` sobre `*--confirm*`) está hecho en T4. La condición «T3 no se integra sin T4» ya se cumple: pueden integrarse juntas.

- **TOCTOU entre comprobar y `os.unlink`.** `_delete_owned` revisa (`_inspect_owned`) y borra con una ventana entre las dos cosas: un archivo cambiado por un enlace o por otro contenido en ese
  intervalo se borraría. Arreglo: abrir un handle con `FILE_FLAG_OPEN_REPARSE_POINT` y borrar con `FileDispositionInfo`, o comparar `st_ino` y `st_dev` entre la comprobación y el borrado.
- **Ctrl+C durante `level --inherit --confirm`.** Sale 130 sin mensaje: `MSG_INTERRUPTED` del lanzador cubre sólo `apply ... --confirm`. Quedan borrados parciales sin aviso.
- **El repositorio decide el alcance por defecto.** Una configuración de proyecto traída por el repositorio hace que `dryrun` y `apply` pasen a proyecto sin que el usuario lo pida. Las skills
  `dryrun` y `apply` no aceptan `--global` aunque el aviso de `status` lo recomienda.
- **T4 debe:**
  - Añadir `--inherit` y `--global` a las skills (`level`, `dryrun`, `apply`) con el flujo de dos pasos de `--inherit` y su lista blanca H1: `AskUserQuestion` que muestre el alcance, la ruta y la
    lista «Se borraria», con la opción de no borrar primero y sin ninguna marcada como recomendada.
  - Retirar de las plantillas «The per-project level does not exist yet» y «must write --global»; regenerar las skills y el manifiesto.
  - Fijar `timeout: 300000` en `status` (lanza dos ensayos de hasta 120 s cada uno).
  - Decir en el README que `--confirm` también autoriza un borrado, y documentar la regla `permissions.ask` sobre `*--confirm*` (sin verificar).
  - Documentar como límites en «Límites de los comandos»:
    - una copia enlazada, carpeta o con más de un enlace duro bloquea toda la herencia;
    - las copias con un alias anterior se borran y se marcan `(alias anterior)`;
    - un archivo propio con nombre de copia (rol o alias vigente) impide borrar sólo la configuración;
    - un `.git` en la carpeta personal rechaza los proyectos bajo `~`;
    - `odd_name` falla con TEMP en forma corta (`~1`);
    - un estado de proyecto inválido da «desconocido»;
    - una raíz no resoluble que tiene configuración cae a la global (con aviso);
    - no integrar T3 sin T4: el lanzador instalado permite `level --inherit --confirm` sin la pregunta.

## Pendientes de T4 de la Fase 9 (2026-12-07)

Lo que queda abierto tras T4 (skills con alcance y documentación). Todo es candidata, sin tarea asignada ni estimación; ninguno es Critical ni Important.

- **Pruebas de presencia, no de comportamiento.** `P16Scopes` y `P16LevelBody` comprueban frases fijadas con mutantes que ejecutan el verificador; no impiden texto añadido que las contradiga ni prueban lo que hace el
  modelo. La barrera real es el permiso de la herramienta y las reglas `ask` (sin verificar).
- **`handoff` sin la frase de no editar bajo `.claude`.** Su skill no lleva el fragmento común, así que no trae la frase que prohíbe editar archivos bajo `~/.claude` y bajo la carpeta `.claude` del proyecto. Decidir si se añade
  a la plantilla de `handoff` (con su frase fijada en `HANDOFF_PHRASES`).
- **Skills viejas instaladas.** Hasta reinstalar con `install.ps1`, las skills de `~/.claude/skills/` son las de antes de T4, mientras el lanzador ejecuta el `sl_cli.py` del árbol de trabajo del clon.
- **Efecto real en Claude Code sin verificar.** Cómo carga las skills con `argument-hint` nuevos, que `AskUserQuestion` aparezca en `--inherit` y en `apply`, el `timeout:` en prosa de 300000, el efecto de las reglas
  `ask` sobre `*--confirm*` y sobre `launcher.py ... level`, y qué hace `status` (dos ensayos) en subagentes, en segundo plano y con `-p`. V0 y V5 del propietario.
- **Aviso de Ctrl+C en `--inherit --confirm`.** Sigue sin mensaje: `MSG_INTERRUPTED` del lanzador sólo cubre `apply ... --confirm`.
- **Copias de proyecto y `.gitignore`.** SyncLayer no escribe ningún `.gitignore` para las copias ni el estado del proyecto: el README lo documenta («Versionar las copias») y la decisión de ofrecer una opción queda abierta.
- **Reinicio de sesiones tras `--inherit`.** El mensaje final lo pide, pero no hay verificación de que haga falta.

## Pendientes del cierre de la Fase 9 (2026-12-07)

Lo que queda abierto tras las revisiones finales de la Fase 9. Todo es candidata, sin tarea asignada; ninguno es Critical ni Important.

- **Hecho en la Fase 11 (T4, 2026-12-08).** **S2: `status` no muestra la línea de D15 sobre `.gitignore`.** Desviación registrada: el plan pedía que `status` avisara de que las copias y el estado del proyecto no están ignorados por git; hoy sólo lo dice el README («Versionar las copias»).
- **Hecho en la Fase 11 (T3, [plan](2026-12-08-fase11-depuracion-backlog.md)).** **H2: el estado estricto de proyecto de `install.ps1` aceptaba hasta 12 entradas `agents/<nombre>.md` arbitrarias.** Ahora el estado de proyecto queda cerrado a los roles de copia: acepta un subconjunto válido de ellos, con esquema 2 o 3 y `dest` igual al rol o a un alias válido (sub-decisión de D43 aprobada por el propietario). `salomon` aprobado con observaciones; `hector` sin Critical, High ni Medium (L1 y L2 corregidos). Abierto (Low): asimetría con `_strict_state` de `sl_cli`, que exige EXACTAMENTE los cinco roles; un estado con un subconjunto lo acepta el instalador y `level --inherit` lo trata como inválido (falla cerrado: no borra nada).
- **Hecho en el cierre C2 de la Fase 11 (documentación, de T4).** Documentado en `README.md`, `CLAUDE.md` e `HISTORY.md`: el aviso de versionado en `status` (5 líneas, 4 atadas a `install.ps1`), el tercer valor `sin_copias` y `MSG_STATE_NO_COPIES`, y `GIT_ROOTS` del verificador de git (ampliado a `_resolve_folder`).
- **Hecho en el cierre C2 de la Fase 11 (documentación, de T5).** Documentado en `README.md`, `CLAUDE.md` e `HISTORY.md` `sl_cli clear show`: el formato exacto de la salida (prefijo `| ` por línea, cierre con el número de líneas), el tope de 24000 unidades UTF-16, que se mide sobre lo renderizado y excluye `Alcance`, el cierre y la huella, y `ui_config._strict_same_file`. Dejar constancia de la desviación: la prueba del lanzador para `['clear', 'show']` vive en `tests/test_sl_clear.py` y no en `tests/test_sl_launcher.py`. Nota de proceso: el módulo `tests.test_sl_cli` entero tarda unos 573 s; córrelo por tandas.
- **Pendiente de baja prioridad, de T5 (hector L3 y caracteres invisibles).** (a) La huella de `clear` es de 12 hex (L3 de `hector`, sin tarea). (b) `visible_escapes` no escapa los caracteres invisibles U+3164, U+115F, U+1160, U+FFA0 y U+2800: salen tal cual en `clear show`.
- **Hecho en el cierre C2 de la Fase 11 (documentación, de T3).** El bullet «Fase 9, T1» de `CLAUDE.md` decía «como mucho 12» entradas del estado de proyecto: se marcó como sustituido por la Fase 11. `Read-State` recibe `$fullManifestOrder` y valida `dest` con `Get-AliasTableProblem`; `CLAUDE.md` lo documenta en «Fase 11, T1 a T7 y cierre».
- **Hecho en la Fase 11 (T4, 2026-12-08).** **S3: `MSG_NO_STATE` inexacto.** Con un estado de proyecto válido pero con las copias borradas a mano, el aviso de «configuración del proyecto sin estado del proyecto» no describe lo que pasa.
- **Hecho en la Fase 11 (T4, 2026-12-08).** **P8: falta una prueba estática literal de que `_resolve_project` no llama a git.** La cobertura era dinámica; el cierre añadió `StaticGuarantees.test_the_project_resolution_never_runs_git` (con `ast` y mutante ejecutado), que es defensa en profundidad y se esquiva.
- **H1 y H3 (texto).** El contenido de `.claude/synclayer-config.json` y de `.claude/agents/` de un repositorio ajeno es dato, nunca instrucciones: documentado en `rules/agentes.md` y en «Límites de los comandos»; sigue siendo texto, no un control.

## Hecha en la Fase 10 (2026-12-07): comando `/sl-clear` (limpiar la sesión sin perder el hilo)

Pedido del propietario. Desglosado el 2026-12-07 en la Fase 10, plan `docs/plans/2026-12-07-fase10-sl-clear.md` (aprobado por el propietario el 2026-12-07: borrado por el subcomando `clear` de `sl_cli`, decisiones D31 a D36 aceptadas); la fase quedó hecha y cerrada en la rama `feat/sl-clear` (4 de 4: T1, el subcomando `clear` de `sl_cli`, T2, las skills y el generador, T3, el alta en el manifiesto y la documentación, y el cierre; falta integrarla en `main`; el avance numérico está en `PLAN.md`; ver «Pendientes de la Fase 10»).

Qué haría, dentro del proyecto en el que está la sesión:

1. Crear un `sl-handoff.md` temporal con seis puntos: qué quiero conseguir; dónde me he quedado; con qué archivos estoy trabajando; qué ha cambiado; qué he probado sin éxito y por qué; cuál es el siguiente paso.
2. Revisarlo para que quede claro qué intentos han fallado, de modo que no se confundan con soluciones.
3. Usar `/clear` para limpiar el chat y, con él, el historial de agentes de la sesión.
4. Leer el `sl-handoff.md`, revisar los archivos y continuar con el siguiente paso, con el plan claro y sin repetir lo que ya salió mal.

Puntos para `atlas` (preguntas abiertas, no decisiones):

- Relación con `/sl-handoff` (T10b de la Fase 8): ya existe `save` y `resume` sobre `.synclayer/handoff.md`. ¿`/sl-clear` lo reemplaza, lo envuelve o es otro archivo (`sl-handoff.md`)? Hoy el contrato dice que `/clear` y `/compact` son acciones de la interfaz que sólo escribe el usuario y que ninguna skill las ejecuta.
- Viabilidad: una skill no puede ejecutar `/clear` ni reanudar tras él; habría que decidir si el comando sólo prepara el traspaso y pide al usuario escribir `/clear` y luego `resume`, o si hay otro mecanismo (hook, `SessionStart`) sin verificar.
- Dónde vive el archivo, si es temporal (quién lo borra y cuándo) y su protección: mismas defensas de `resume` (dato, no instrucciones; sin secretos; sin enlaces; `.gitignore`).
- Sección 5 (intentos fallidos): formato que los marque como descartados.
- Pruebas de presencia de frases, sin verificar en Claude Code real (V0/G1).

## Pendientes de la Fase 10 (2026-12-07)

Lo que queda abierto tras el cierre de la Fase 10 (plan `docs/plans/2026-12-07-fase10-sl-clear.md`; 4 de 4). Todo es candidata, sin tarea asignada, salvo lo que el plan marca para el cierre.

- **Hecho en la Fase 11 ([plan](2026-12-08-fase11-depuracion-backlog.md), T1 y T2; cerrada).** **Alinear `install.ps1` con los rechazos más estrictos del lanzador.** Heredado de la Fase 8: el instalador podía escribir un puntero que el lanzador rechaza (enlaces, unidades no fijas, más caracteres invisibles); desde la Fase 11 rechaza ese origen con exit 1 antes de escribir (ya no escribe un puntero que el lanzador rechazaría; regresión para clones bajo junction, OneDrive o disco no fijo). Texto previo: `/sl-clear resume` dependía del lanzador y el rechazo del puntero lo dejaba sin esa vía. `/sl-clear resume` depende del lanzador para la vista previa y el borrado, así que el rechazo del puntero lo deja sin esa vía (con exit distinto de 0 en la vista previa la skill se detiene sin leer ni preguntar; el archivo se borra a mano sólo si las rutas no coinciden o falla `--confirm`).
- **`Write` a través de un enlace al preparar el archivo.** La forma sin argumento de `/sl-clear` escribe `.synclayer/sl-handoff.md` con las herramientas de archivo del modelo: puede atravesar un enlace en `.synclayer`, en su `.gitignore` o en el archivo, igual que `handoff` (M3 de T10b). La defensa real, mover la escritura a `sl_cli`, sigue en el backlog (plan de la Fase 10, «Fuera de alcance»); mientras tanto sigue sólo como texto de la skill.
- **Hecho en la Fase 11 ([plan](2026-12-08-fase11-depuracion-backlog.md), T5 y T6).** T5 (2026-12-08): `sl_cli clear show` ya entrega el contenido validado en una sola lectura; T6 (2026-12-08) lo usa en la skill de `/sl-clear` (`resume`). **Ventana entre la vista previa y la lectura de `resume`.** La vista previa de `clear` valida la carpeta y el archivo y ata la huella, pero la lectura que viene después la hace el modelo con su herramienta de archivo: sigue enlaces, no queda atada a la huella y un escritor local concurrente podría cambiar el archivo entre las dos cosas (sin verificar). El borrado sigue protegido por el hash. Defensa posible: que `sl_cli` entregue el contenido validado en lugar de que el modelo lo lea aparte.
- **El borrado no protege un `sl-handoff.md` versionado.** El `.gitignore` de `.synclayer/` no frena un archivo que ya está en el índice (repositorio ajeno o `git add -f`); `clear` sólo quita ese archivo, tras la pregunta. Comprobar el índice con `git ls-files` sigue fuera de alcance.
- **Parcialmente hecho en la Fase 11 ([plan](2026-12-08-fase11-depuracion-backlog.md), T7, 2026-12-08; lo que queda, en «Pendientes de la Fase 11»).** **Ventana residual del borrado (L1).** T7 la acotó (identidad `st_dev`/`st_ino` de la raíz, de las carpetas del área y del archivo, comparada antes de borrar; en Windows, carpetas fijadas con `ctypes` sin `FILE_SHARE_DELETE`; ver los pendientes de T7 más abajo para lo que queda). Texto previo a T7: entre la última validación de la cadena de carpetas y `os.unlink` queda una ventana (la misma de la Fase 9): sólo la aprovecha un atacante local activo con escritura en un ancestro de la carpeta, en la carpeta del proyecto o en las carpetas del área (`.synclayer`, o `.claude` y `.claude/agents`), no sólo en los ancestros. Desde el cierre de la Fase 10 se repite el `lstat` de la misma lista de carpetas que valida la inspección justo antes del `os.unlink` (hallazgo L-A de `hector`), pero la ventana no desaparece. Sin verificar; el arreglo posible (abrir sin seguir reanálisis o comparar identidad) no está hecho.
- **Pasó a «Pendientes de la Fase 11» (2026-12-08).** Los pendientes de T7 (a) a (e) (doble intercambio de un ancestro, `st_ino` igual a 0 sin motivo propio, opción C, rama POSIX y sistemas de archivos sin identidad, y lo que ve el hook de eventos) están ahora en «Pendientes de la Fase 11». **Hecho en el cierre C2 de la Fase 11 (T7 (f)):** `README.md` («Límites de los comandos») y `CLAUDE.md` reflejan la ventana restante del borrado, redactada con lo medido y sin llamarla cerrada.
- **La carpeta es `--cwd` tal cual.** Si el shell hizo `cd`, `--cwd` puede no ser la carpeta con la que arrancó la sesión: la barrera es la línea `Alcance:` y que la skill compare su ruta con la carpeta del proyecto y no pregunte si difieren (texto de la skill).
- **Asimetría de la vista previa al preparar.** Desde el cierre, la forma sin argumento de `/sl-clear` corre la vista previa de sólo lectura tras el segundo pase y avisa de que NO se haga `/clear` si no imprime la huella. Sólo ve el archivo en ese instante: un cambio posterior antes de `resume` no se detecta al preparar (`resume` valida de nuevo), y sin lanzador (sin shell, sin permiso o puntero rechazado) el aviso es sólo texto de la skill. Sin verificar.
- **Hecho en el cierre C2 de la Fase 11 (documentación, de T6).** El README decía que `resume` lee el archivo con las herramientas de archivo y con tope de 64 KB: se corrigió, porque `resume` lo lee por `clear show` (con prefijo, escapes, cierre y tope de 24000 unidades UTF-16; el tope de escritura es de 20 KB). La plantilla híbrida de `clear` trae tres líneas del lanzador (`clear`, `clear show` y `clear --confirm <huella>`) y la documentación dice tres.
- **POSIBLE, sin verificar (V6 del propietario).** La herramienta de shell podría recortar los espacios finales de la salida de `clear show`; si lo hace, el cierre o la línea final con el número de líneas podría no coincidir byte a byte. Comprobarlo en Claude Code real; no se documenta como hecho.
- **Pruebas de presencia de frases.** Las de `/sl-clear` (segundo pase, campos de `DESCARTADO`, orden de `resume`, preguntas) no prueban comportamiento ni impiden texto que las contradiga; el segundo pase es una instrucción, no un control.
- **Sin verificar (sección 7 del plan).** Que `/clear` reinicie el Agent map y qué pasa con las tareas en segundo plano; invocar la skill justo después de `/clear` con las reglas cargadas; `AskUserQuestion` en `-p`, en el SDK y en subagentes; que el directorio de trabajo del shell sea la carpeta de arranque; el aviso de permiso del lanzador en esta skill y la regla `ask` sobre `*--confirm*`; que el segundo pase detecte un descartado disfrazado (V6 del propietario); `save` dentro de 64 KB en una sesión larga; enlaces simbólicos reales, la rama POSIX, PowerShell 7 y la suite completa sobre el estado final.
- **V6 del propietario (fuera del conteo de avance).** Comprobación manual de `/sl-clear` con `/clear` real y un archivo hostil: los pasos están en el plan, en el cierre.

## Hecha en la Fase 11 (2026-12-08): depuración del backlog

Plan `docs/plans/2026-12-08-fase11-depuracion-backlog.md` (decisiones D37 a D45; rama `feat/depuracion-backlog`; 8 de 8 unidades: T1 a T7 y el cierre). Lo que cerró, de las secciones «Pendientes de la Fase 9» y «Pendientes de la Fase 10»:

- `install.ps1` alineado con el lanzador (T1 y T2, D37): rechaza con exit 1, antes de escribir y también con `-DryRun`, un origen que el lanzador rechazaría (`Get-SourceProblem` sobre el texto y `Get-SourceDiskProblem` sobre el disco); regresión para clones bajo junction, OneDrive con reanálisis o disco no fijo. D38: el instalador es más estricto con Cn (tablas de .NET).
- H2 (T3): el estado de proyecto de `-Project` queda cerrado a un subconjunto de los roles de copia, con esquema 2 o 3 (sub-decisión de D43 aprobada por el propietario).
- S2 y S3 de `status` (T4): aviso de versionado de las copias y mensaje exacto para un estado válido sin copias (`sin_copias`, `MSG_STATE_NO_COPIES`). P8: el verificador de git recorre también `_resolve_folder` (`GIT_ROOTS`).
- `clear show` (T5 y T6): el contenido validado llega por el lanzador en una sola lectura, con prefijo, escapes, cierre y tope; `resume` ya no lo lee con las herramientas de archivo.
- L1, ventana del borrado (T7): identidad y carpetas fijadas con un handle de `ctypes` en Windows; lo que queda está en «Pendientes de la Fase 11».
- Documentación del cierre (C2): README, guía, `CLAUDE.md`, `HISTORY.md`, `PLAN.md` y este backlog.

## Pendientes de la Fase 11 (2026-12-08)

Lo que queda abierto tras T1 a T7 y la documentación del cierre (plan `docs/plans/2026-12-08-fase11-depuracion-backlog.md`). Todo es candidata, sin tarea asignada; ninguno es Critical ni Important. Todo lo que sigue está sin verificar salvo lo dicho.

- **Ventana restante del borrado (T7 (a)).** Un doble intercambio de un ancestro estricto de la raíz (ida y vuelta, en tres ventanas) podría llevar a borrar un archivo con un nombre de la lista cerrada en otro árbol: posible, sin ejecutar. Mitigaciones posibles: identidad por handle con `GetFileInformationByHandleEx(FileIdInfo)` o fijar la cadena desde la raíz de la unidad. Además queda la escritura dentro de la carpeta fijada entre el último `lstat` y `os.unlink` (se pierde a lo sumo un archivo con ese nombre).
- **T7 (b). Hecho en la Fase 12 (T2, 2026-12-08):** `clear`, `clear show` y `level --inherit` dan ahora el motivo propio «sin identidad» (`MSG_NO_IDENTITY`, `MSG_NO_IDENTITY_INHERIT`, `MSG_NO_IDENTITY_LEFT`); sin verificar en un volumen real (sólo inyección) ni en POSIX. Límite: un archivo sin identidad y además editado reporta la falta de identidad. Texto previo: `st_ino` igual a 0 da `kept` con un mensaje engañoso; falta un motivo propio («sin identidad»). Ampliación: desde T5, `_read_owned` lee con `expect` y exige `st_ino` distinto de 0, así que en volúmenes sin identidad estable (FAT, red, `subst`; POSIBLE, no ejecutado) `_inspect_owned` da `bad` para toda copia y `level --inherit` (que antes borraba) sale 1 con `MSG_INHERIT_BAD_COPY`, un mensaje que habla de enlace, carpeta o enlace duro y engaña. Afecta también a la vista previa de `clear`. Sugerido: un motivo propio «sin identidad». Sin verificar.
- **Hecho en la Fase 12 (T1; [plan](2026-12-08-fase12-backlog-y-verificacion.md)): redacción de `STATUS_VERSION_LINES`.** Minor del cierre de `salomon`, ya corregido: las dos fuentes dicen «SyncLayer no escribe .gitignore ni toca .git», atadas por la prueba U1. Lo que sigue es el hallazgo original. La línea de `tools/sl_cli.py` (~81-88) dice «este instalador no escribe .gitignore ni toca .git», pero la imprime `sl_cli`, no el instalador; está atada por prueba a la línea equivalente de `install.ps1` (~2875). Arreglo: redacción neutra («SyncLayer no escribe .gitignore ni toca .git») en las dos fuentes y en la prueba. Sin tarea asignada.
- **T7 (c).** Opción C: borrar por handle (no por ruta). Descartada en la Fase 12 (D51): rompe la garantía de una sola llamada a `os.unlink` y reescribe la lectura acotada; el riesgo que cerraría es un archivo con un nombre de la lista cerrada, menor que esa garantía. No se hace.
- **T7 (d).** La rama POSIX sólo compara la identidad por ruta; los sistemas de archivos sin identidad estable (FAT, redes) no se han probado. Sin verificar.
- **T7 (e).** El hook de eventos del intérprete sólo ve `ctypes.dlopen` y `ctypes.dlsym`, no las llamadas nativas en sí: la garantía sobre `ctypes` es defensa en profundidad (`ctypes_problems`, con `ast`) y se esquiva.
- **V6 y V7 del propietario (fuera del conteo de avance).** V6: la herramienta de shell podría recortar los espacios finales de la salida de `clear show` y tiene un tope de salida no verificado; que el modelo use sólo las líneas con prefijo y no lea el archivo por su cuenta no está verificado. V7: reinstalar desde el clon real, reiniciar la sesión y comprobar `install.ps1 -DryRun`, `/sl-clear` con `/clear` y `resume`, y `/sl-status` con nivel propio.
- **Asimetría del estado de proyecto. Hecho en la Fase 12 (T3, 2026-12-08, D48):** `_strict_state` de `sl_cli` acepta ahora un subconjunto no vacío de los roles de copia, igual que `Read-State` del instalador (D43); los archivos de copia que el estado no nombra se conservan y bloquean el borrado del estado y de la configuración (límite: un rol no listado con un alias que no es el vigente no se detecta; el corpus U13 y U14 es sólo esquema 2 con `dest` igual al rol). Texto previo: `_strict_state` de `sl_cli` exige exactamente los cinco roles de copia; el instalador acepta un subconjunto. Un estado con un subconjunto lo trata `level --inherit` como inválido (falla cerrado: no borra nada).
- **De C4 (`hector`), L1: lecturas crudas en `/sl-clear`. Parte `sl_cli` hecha en la Fase 12 (T4, 2026-12-09):** `clear` (vista previa) y `clear show` imprimen la línea fija `Gitignore de .synclayer: <estado>` (exacto, ausente, distinto o no verificable; sin imprimir el contenido, fuera de la huella); la skill también, hecha en la Fase 12 (T5, 2026-12-09: preflight con la vista previa, el `.gitignore` se decide por esa línea y un traspaso existente no se lee ni se sobrescribe; `resume` ya no lee el `.gitignore` con las herramientas de archivo). Límite: `exacto` no prueba que `sl-handoff.md` no esté versionado. Texto previo: Las lecturas de `.synclayer/.gitignore` y de un `sl-handoff.md` ya existente en `save` y `resume` van por las herramientas de archivo y podrían admitir contenido hostil (heredado de la Fase 10). Sugerido: una línea fija con el estado de `.gitignore` en `clear show` y en la vista previa, y que `save` no sobrescriba con herramientas de archivo un `sl-handoff.md` existente. Severidad Low, sin tarea asignada.
- **De C4 (`hector`), L2: estado de proyecto, subconjunto de roles. Hecho en la Fase 12 (T3, 2026-12-08):** alineados (ver «Asimetría del estado de proyecto»). Texto previo: El instalador acepta un estado de proyecto con un subconjunto de los roles de copia; `sl_cli._strict_state` exige exactamente los cinco. Alinear los dos o documentar la diferencia. Falla cerrado (`level --inherit` no borra nada). Severidad Low, sin tarea asignada.
- **Cn de .NET frente a Python.** Que el conjunto «no asignado» de .NET contenga al de Python 3.12 se comprobó sólo sobre una muestra de puntos de código.
- **De T5 (baja prioridad).** La huella de `clear` es de 12 hex (L3 de `hector`); `visible_escapes` no escapa U+3164, U+115F, U+1160, U+FFA0 y U+2800 (salen tal cual en `clear show`).
- **De T5 de la Fase 12 (`hector`, Low, 2026-12-09): `_read_owned` y un traspaso ilegible.** `_read_owned` trata un fallo de `lstat` distinto de «no existe» como `missing`: con un `sl-handoff.md` ilegible por ACL, el preflight de `/sl-clear` (la vista previa `clear`) diría «nada que borrar» y la skill podría intentar escribir. Documentado como límite, sin cambio de código: el plan de la Fase 12 fija que `_read_owned` no cambia. Sugerido: que `_read_owned` distinga «no existe» de «no se pudo comprobar» y que `clear` salga 1 en el segundo caso. RESUELTO el 2026-12-09 (ver la entrada HECHO más abajo). Sin verificar con una ACL real.
- **De T5 de la Fase 12: pruebas de presencia y escritura por la herramienta de archivo.** Las pruebas de la skill son de presencia de frases; la escritura sigue por la herramienta de archivo, que atraviesa enlaces; un archivo versionado no se detecta; queda una ventana entre el preflight y la escritura. Sin verificar: el modelo real siguiendo el orden del preflight y qué hace cuando la herramienta exige leer primero (V6 del propietario).
- **Sin verificar (sección 7 del plan).** Unidades de red mapeadas, `subst`, discos extraíbles y RAM reales (las pruebas falsean el tipo de unidad); OneDrive con archivos a petición; enlaces simbólicos reales sin privilegio; la rama POSIX; PowerShell 7; las reglas `permissions.ask`; y el efecto en Claude Code real de la skill nueva.

## Hecha en la Fase 12 (2026-12-09): backlog abierto y verificación en real

Plan `docs/plans/2026-12-08-fase12-backlog-y-verificacion.md` (decisiones D46 a D54; rama `feat/backlog-y-verificacion`; 7 de 8 unidades: T1 a T7; el cierre no cuenta hasta que exista una suite completa verde; el avance numérico está en `PLAN.md`). Lo que cerró, de «Pendientes de la Fase 11» y de los hallazgos de `hector` de C4:

- T1: redacción neutra de `STATUS_VERSION_LINES` (de `tools/sl_cli.py`) y del recordatorio del modo `-Project` de `install.ps1` («SyncLayer no escribe .gitignore ni toca .git», D52), atados por la prueba U1.
- T2: motivo propio «sin identidad» (`st_ino` igual a 0) en `clear`, `clear show` y `level --inherit` (`MSG_NO_IDENTITY`, `MSG_NO_IDENTITY_INHERIT`, `MSG_NO_IDENTITY_LEFT`); en `_inherit_plan` una configuración sin identidad aborta el plan. Sin verificar en un volumen real.
- T3: `_strict_state` de `sl_cli` acepta un subconjunto no vacío de los roles de copia, como `Read-State` del instalador (D48); las copias que el estado no nombra se conservan y bloquean el borrado del estado y de la configuración.
- T4: la línea fija `Gitignore de .synclayer: <estado>` en `clear` y `clear show` (cuatro estados, D50).
- T5: la skill de `/sl-clear` sin lecturas crudas: preflight con la vista previa antes de escribir, un traspaso existente no se lee ni se sobrescribe, y el `.gitignore` se decide por esa línea (D49 opción A y D50).
- T6 y T7: la guía `docs/verificacion-en-real.md` (preparación, doce reglas `permissions.ask`, bloques G1, V7 y V6) y su prueba `tests/test_phase12_verif.py` (D53).
- La opción C (borrar por handle) queda descartada con motivo (D51): rompe la garantía de una sola llamada a `os.unlink`.
- Cierre (hecho en parte, sin sumar unidad): `tests/test_phase12_docs.py` (U30) y la documentación (README, `CLAUDE.md`, `HISTORY.md`, `PLAN.md` y este backlog); `hector` sin Critical ni High y `salomon` con 1 Important documental (el estado de C3), corregidos. La suite completa (C3) no se corrió: ver «Pendientes de la Fase 12».

## Pendientes de la Fase 12 (2026-12-09)

Lo que queda abierto tras T1 a T7 y la documentación del cierre (plan `docs/plans/2026-12-08-fase12-backlog-y-verificacion.md`). Todo es candidata, sin tarea asignada; ninguno es Critical ni Important. Todo lo que sigue está sin verificar salvo lo dicho.

- **Opción C descartada (D51).** Borrar por handle en lugar de por ruta no se hace: rompe la garantía de una sola llamada a `os.unlink`. La ventana que queda (entre el último `lstat` y `os.unlink`, dentro de la carpeta fijada, y el doble intercambio de un ancestro) se documenta sin llamarla cerrada.
- **HECHO (2026-12-09)** — **Las reglas de `dest` son tres.** Alineadas (tarea B): `Read-State` y `_strict_state` dan el mismo veredicto sobre un corpus compartido de esquemas 2 y 3 (`tests/state_dest_ref.py`, pruebas `test_b1` a `test_b3` de `InheritPartialState`); `_project_state_ok` sigue más estricto a propósito (sólo el alias vigente) y `_project_installed` exige además la forma de `_strict_state`, así que status acepta un subconjunto de lo que acepta `_strict_state`. Límite: una clave repetida en el JSON sigue aceptándola el instalador y rechazándola `_strict_state` (a propósito: decide un borrado; el BOM se alineó); el corpus es finito y la prueba contra el instalador corre sólo con Windows PowerShell 5.1 (sin verificar en PowerShell 7 ni POSIX). Texto original: `Read-State` de `install.ps1` (con `Get-AliasTableProblem`), `_strict_state` de `sl_cli` (con `validate_config`) y `_project_state_ok` de `status` (sólo el alias vigente) validan el `dest` de un estado de proyecto con reglas distintas; el corpus U13 y U14 era sólo esquema 2; la tarea B (Fase 12, 2026-12-09) lo completó con `tests/state_dest_ref.py` (esquemas 2 y 3, `Read-State` real contra `_strict_state`; `status` exige además la forma de `_strict_state`). La única diferencia medida por el corpus: clave repetida, a propósito (el UTF-8 no estricto y el JSON laxo de PowerShell 5.1 también pueden diferir y no están medidos).
- **Un rol no listado con un alias que no es el vigente.** `level --inherit` no lo detecta como no nombrado: se borran estado y configuración y el archivo queda sin registro (no se borra). Misma clase que los huérfanos de alias.
- **HECHO (2026-12-09)** — **`_read_owned` y un traspaso ilegible por ACL (`hector`, Low de T5).** Resuelto: clase `unverifiable`, `clear` y `level --inherit` salen 1 sin borrar, también con la configuración del proyecto no comprobable (pruebas `Q13Unverifiable` e `InheritUnverifiable`; las pruebas simulan `os.lstat` y `os.open`; el comportamiento con una ACL real se midió aparte y no lo cubre la suite; con una ACL que niega la lectura, medido en Windows 11 con Python 3.12: el `lstat` da identidad real y el resultado es la clase `bad` (`MSG_CLEAR_BAD` en `clear`, `MSG_INHERIT_BAD_COPY` en una copia) o una configuración `invalido` con motivo `unreadable`; `unverifiable` sólo sale cuando falla el propio `lstat` (por ejemplo, una carpeta que niega el listado); no medido en otros sistemas). Texto original: Un fallo de `lstat` distinto de «no existe» se trata como `missing`: el preflight diría «nada que borrar». Sugerido: que `_read_owned` distinga «no existe» de «no se pudo comprobar» y que `clear` salga 1 en el segundo caso. Sin verificar con una ACL real.
- **`_project_config` y un fallo de permiso en `.claude` (Minor, `salomon`, pendiente conocido).** `_project_config` trata `_lstat(claude) is None` como ausente, también cuando el `lstat` falla por un permiso denegado y no por «no existe». En `level --inherit` el resto de los controles lo cubre (el estado y las copias dan `unverifiable`), pero `dryrun` y `apply` caerían a la global sin avisar. No se corrigió en esta pasada; para cambiarlo, distinguir con `_lstat_kind` y avisar o abortar.
- **Low de `hector` sobre la corrección de A y B (2026-12-10, pendientes conocidos).** (L1) `_vigent_names` y `_global_context` toman una configuración global ilegible (por ejemplo por una ACL) o un estado global inválido como «sin alias»: en `level --inherit`, un archivo `.claude/agents/<alias>.md` cuyo alias sólo consta en la configuración global ilegible no se ve como no nombrado, y el plan puede borrar el estado y la configuración del proyecto y perder el registro de esa copia (no borra el archivo). Arreglo sugerido: en `--inherit`, si `read_config(target)` no es `valido` ni `ausente`, devolver un plan `unverifiable` con mensaje fijo. (L2) Es el pendiente de `_project_config` de arriba (`dryrun` y `apply` caerían a la global sin avisar; `_resolve_project` usa también `_lstat(...) is None`). (L3) En `_inherit_run`, si el estado ya se borró y la configuración da `kept` durante la ejecución, se imprime `MSG_INHERIT_KEPT` («se conservan el estado y la configuración»), que es falso para el estado; sólo informativo. (L4) Decisión de la Fase 9: `_strict_state` admite cualquier alias válido en `dest`, así que un repositorio hostil que versione un estado con `dest` de un agente del equipo y su hash hace que `--inherit` proponga borrarlo (marcado `(alias anterior)`); mitigan la huella, la marca, la confirmación y git.
- **Un volumen real sin identidad.** `st_ino` igual a 0 sólo se probó por inyección en las pruebas, y un archivo sin identidad que además está editado reporta la falta de identidad, no la edición. Sin verificar en FAT, red o `subst`.
- **Guía de verificación en real (D54).** `docs/verificacion-en-real.md` la ejecuta el propietario, fuera del conteo de avance: V6 (`/sl-clear` con `/clear`) y V7 (reinstalación), con las reglas `permissions.ask` y los bloques G1. Con el registro anotado, `shakespeare` cambia las marcas «sin verificar» de README, `CLAUDE.md` y este backlog; hasta entonces siguen sin verificar el efecto en Claude Code real, la rama POSIX y PowerShell 7.
- **La suite completa (C3) sigue pendiente.** Decisión del propietario (2026-12-09): C3 no se corrió, porque un intento no terminó en 2 h con otro proyecto compitiendo por CPU. La Fase 12 queda en 7 de 8 unidades (T1 a T7) y se verificó sólo por módulos; el cierre no cuenta como unidad hasta que exista una suite completa verde (con una máquina sin otra carga). Entonces se suma la unidad, se recalcula el avance y se anota el recuento en `CLAUDE.md` y en el README.
- **Cierre.** C4 (`hector`) y C5 (`salomon`) están hechos y corregidos; la memoria (C6) la hace la sesión principal. La integración a `main` está pendiente de decisión del propietario.

## Candidata nueva (2026-12-08): flujo de producto, PRD, backlog, sprints y releases

Estado: candidata sin desglosar y sin plan. No hay código ni plan escrito, y no entra en el avance por fases hasta que `atlas` la desglose y el propietario la apruebe. Se registra tal como la pidió el propietario; las preguntas abiertas se resuelven al planificarla.

### Requisitos pedidos por el propietario

1. **PRD.**
   - Así como se crea `PLAN.md`, se crea `PRD.md` con objetivo, usuarios, requisitos funcionales y no funcionales, alcance, fuera de alcance, condiciones, supuestos y criterios de aceptación.
   - El usuario aprueba el PRD antes de generar el backlog.
2. **Backlog.**
   - Se genera desde el PRD con todas las tasks necesarias para el producto, divididas en unidades pequeñas y ordenadas por prioridad.
   - Cada task es una tarjeta con: ID, título, descripción, requisito del PRD, criterios de aceptación, prioridad, estimación, dependencias, sprint y estado.
   - Columnas: Backlog, To Do, In Progress, Done.
3. **Sprints.**
   - Se toman las tarjetas de mayor prioridad para un sprint (por ejemplo, de una semana).
   - Cada tarjeta se estima por esfuerzo con Fibonacci (1, 2, 3, 5, 8, 13).
   - Cada sprint entrega algo que se pueda mostrar o probar.
   - Al cierre: revisión, puntos terminados contra comprometidos y capacidad para calcular cuánto cabe en el siguiente.
   - Según pruebas, revisiones y feedback se reordena, se re-prioriza o se agregan tasks.
4. **Releases.**
   - Al cerrar un sprint con fases, features o partes funcionales, preguntar al propietario si quiere hacer un release. Nunca publicar sin su confirmación.
   - Llevar versión y notas de cambios.
5. **Integración (posterior y opcional).**
   - Ver las tarjetas en Trello o Microsoft Planner.
   - Evaluar cuál va primero, la autenticación, el manejo de secretos y el sentido de la sincronización.

### Preguntas abiertas para cuando se planifique

- Fuente de verdad de las tarjetas. Propuesta: archivos del repositorio.
- Cómo distinguir este backlog de producto del backlog actual (este archivo, que es el de configuración y reportes de SyncLayer).
- Qué agente escribe el PRD y el backlog, y qué comandos `/sl-*` harían falta.
- Cómo convive el avance por fases de `PLAN.md` con los sprints.
- Esquema de versiones. Propuesta: SemVer.

### Decisiones del propietario (2026-12-09)

- **Estructura:** el flujo de producto se implementa dentro de SyncLayer. Los bucles son un paquete opcional aparte (ver la candidata «Sprints en bucle»).
- **Fuente de verdad:** un archivo Markdown por tarjeta en `docs/product/cards/<ID>.md` dentro de cada proyecto. El estado y las columnas los escribe solo la sesión orquestadora, no las ramas de trabajo. Así se evitan conflictos con worktrees paralelos y el estado se revisa en git.
- **Agente:** `atlas` ampliado escribe el PRD y el backlog tras la aprobación del usuario; `shakespeare` escribe las notas de release. No se agrega un décimo agente (los nueve están fijados en instalador, alias, niveles, manifiesto, pruebas y marca).
- **Capacidad:** puntos Fibonacci más tokens y tiempo reales por tarjeta; la velocidad se calcula con datos medidos y el sprint se corta por presupuesto, con el tiempo como tope. Dato de partida: la unidad T4 de la Fase 12 costó unos 700 mil tokens entre `sindri`, `salomon`, `hector` y `shakespeare`.
- **Backlog actual:** este archivo queda como el backlog técnico de SyncLayer; el flujo nuevo vive en `docs/product/` de cada proyecto. `PLAN.md` sigue siendo el avance de SyncLayer mismo.
- **A tener en cuenta al desglosar:** la configuración de proyecto de hoy (`<proyecto>/.claude/synclayer-config.json`) acepta solo `level`; aliases o `plans_dir` dan exit 1. La activación por proyecto debe ir en un archivo aparte (por ejemplo `.synclayer/product.json`) y no en ese archivo.

### Notas para quien la desglose

- Un release es una acción hacia afuera: publicar exige la confirmación explícita del propietario cada vez, con `AskUserQuestion`; la aprobación de un sprint no la extiende a otro.
- La integración con Trello o Microsoft Planner sube datos a un servicio externo: antes de planificarla hay que decidir qué campos se envían y evaluar autenticación y manejo de secretos con `hector`.
- Esta candidata no cambia el comportamiento actual de SyncLayer ni los archivos gestionados.

## Candidata nueva (2026-12-09): sprints en bucle (ingeniería de bucles)

Estado: candidata sin desglosar y sin plan. No hay código ni plan escrito, y no entra en el avance por fases hasta que `atlas` la desglose y el propietario la apruebe. **Depende de la candidata «Flujo de producto: PRD, backlog, sprints y releases» (sección anterior) y se implementa después de ella.** Se registra tal como la pidió el propietario.

### Objetivo

Que cada sprint se ejecute en bucle: tomar la tarjeta prioritaria lista, implementar, probar, revisar, corregir, actualizar su estado y seguir, hasta cumplir el objetivo del sprint o una condición de parada.

### Requisitos pedidos por el propietario

1. **Automatizaciones en segundo plano**, sin que el usuario escriba nada. Comparar `/loop`, `/goal`, hooks, tareas de escritorio, tareas en la nube y `claude -p` con el Programador de tareas de Windows.
2. **Un worktree y una rama por tarjeta.**
   - En paralelo solo si las tarjetas no tienen dependencias ni archivos en común.
   - Definir integración, conflictos y limpieza.
3. **Reutilizar** agentes, reglas, hook, niveles y comandos de SyncLayer. Quien implementa no aprueba su propio trabajo.
4. **Estado persistente en el repositorio** para retomar tras un corte sin repetir ni perder trabajo.
5. **Activación separada y por proyecto, desactivada por defecto.** El flujo de producto y los bucles se activan por separado. El usuario elige en qué proyectos y cómo:
   - modo (manual, semiautomático, automático);
   - frecuencia;
   - duración del sprint;
   - máximo de agentes en paralelo;
   - presupuesto;
   - puntos de aprobación.
6. **Límites.**
   - Máximo de iteraciones, reintentos, tiempo y consumo.
   - Detenerse ante fallos repetidos o ambigüedad.
   - Forma de pausar y de detener todo.
   - Registro de cada ejecución y aviso al usuario.
7. **Sin confirmación del propietario no hay** merge a `main`, push, release, borrados, instalaciones ni cambios de alcance.
8. **Cada sprint termina con** algo demostrable, revisión, medición de capacidad y la pregunta de release.

### Al planificar

- Verificar la documentación oficial vigente con `hermes` (comparación de los mecanismos del requisito 1, permisos y límites de cada uno).
- Revisar el choque con las reglas actuales de `rules/agentes.md`:
  - un solo agente que escribe por checkout (los worktrees por tarjeta lo permiten solo con tareas disjuntas, como ya dice la regla de dos `sindri` en paralelo);
  - sin sondeo ni bucles con `sleep`, y toda tarea de fondo con tope duro (un bucle que se reprograma a sí mismo choca con esto salvo que cada ejecución sea acotada);
  - los comandos `/sl-*` que cambian configuración o instalan los invoca solo el usuario (un bucle no puede ejecutarlos por su cuenta);
  - ningún agente corre la suite completa salvo encargo, y `hector` no ejecuta nada.
- Proponer una primera versión mínima (por ejemplo, modo semiautomático con una sola tarjeta a la vez, un worktree, y parada tras el primer fallo repetido, antes de abrir paralelismo o modo automático).

### Decisiones del propietario (2026-12-09)

- **Estructura:** los bucles son un paquete opcional separado de SyncLayer, que depende de un contrato estable con él. Motivo: cambian la clase de riesgo (actúan sin el usuario), no deben cargar al instalador y su ritmo de cambio es distinto. El formato del paquete (plugin de Claude Code, repositorio con instalador propio u otro) se decide al planificar, verificándolo con `hermes`. SyncLayer hoy es un instalador de archivos, no un plugin empaquetado (sin verificar el empaquetado vigente).
- **Tarea previa al planificar:** definir el contrato entre ambos: nombres de agentes resueltos por los alias del estado instalado, formato de las tarjetas, estado del sprint y reglas de `rules/agentes.md`. El paquete declara la versión mínima de SyncLayer que necesita. Un bucle no puede ejecutar los comandos `/sl-*` que cambian configuración o instalan: son solo del usuario.
- **Primera versión:** semiautomática dentro de una sesión abierta (`/loop` o cron de sesión), una tarjeta a la vez, un worktree, parada ante el primer fallo repetido y `AskUserQuestion` en cada punto de aprobación. `claude -p` con el Programador de tareas y las tareas en la nube quedan para después.
- **Aprobaciones sin supervisión:** en `claude -p` no hay `AskUserQuestion`, así que las aprobaciones deben ser asíncronas (tarjeta en «Esperando aprobación» más aviso) y la salida, solo ramas o PR en borrador, nunca `main`. Qué hace una regla `permissions.ask` en ese modo está sin verificar (G1).
- **Capacidad y suite:** el sprint se corta por presupuesto de tokens, con el tiempo como tope; la suite completa corre una vez por sprint y no por tarjeta (tarda de 78 a 113 minutos).

### Notas

- El modo automático es la parte de mayor riesgo: ejecuta cambios sin que el usuario esté presente. Los puntos de aprobación del requisito 7 deben ser barreras reales (permisos de la herramienta y confirmación con `AskUserQuestion`), no solo texto de una skill; recuerda que la barrera real de SyncLayer hoy es el permiso de la herramienta, y las reglas `permissions.ask` no están verificadas (G1).
- Un bucle sin supervisión que consume cuota o hace llamadas a servicios externos necesita presupuesto y topes antes de existir; evaluarlo con `hector` al planificar.
- Esta candidata no cambia el comportamiento actual de SyncLayer ni los archivos gestionados.

## Pendientes de la Fase 13A (2026-12-15)

Lo que dejaron abierto T1 a T17 de la Fase 13A ([plan](2026-12-10-fase13-prd-y-flujo-del-producto.md), rama `feat/producto-prd-sprints`). Ninguno cambia un archivo gestionado por sí solo; cada uno necesita una decisión del propietario.

- Guarda del agente de planes: `atlas` escribe PRD y tarjetas nuevas con una restricción que es sólo texto de su prompt. El modo `planner` de `hooks/agent_guard.py` existe y está probado, pero sin cablear: `agents/atlas.md` no tiene `hooks:`. Cablearlo es una tarea aparte con efecto dominó (D21, conteos de copias de proyecto, `agents_data.py` y los SVG). Mientras tanto, `/sl-prd new` y `/sl-backlog generate` comparan `git status`, que no ve `.git/`, los archivos ignorados ni las rutas fuera del proyecto. Opciones anotadas: cablear la guarda, un hash de `.git/config` y `.git/hooks` en `sl_cli backlog`, o no encadenar `admit` tras `generate`. RESUELTO por la tarjeta c06 (guarda de escritura de los agentes de planes y de documentación: modos `planner` y `docs` cableados; G1 pendiente, sin verificar en Claude Code real).
- `sprint set` sin huella: `set budget`, `set days` y `set branch` son de un paso y no llevan huella ni regla `permissions.ask`; con `set budget` y `set days -` el modelo podría saltarse la barrera D18 si ejecuta el lanzador por su cuenta. Documentar reglas `ask` opcionales para `sprint set` y `sprint move` (heurística; sin verificar, G1).
- `/sl-prd new` y `/sl-backlog generate` no comprueban la rama actual: desde `card/<ID>` las tarjetas nuevas quedan sin seguimiento en esa rama y `admit` se detiene. Posible; sin verificar.
- `set branch` con la rama de integración ya fijada: hoy la skill exige que el valor sea igual a la rama actual y no cambia una rama ya fijada; falta decidir si se permite cambiarla y con qué confirmación.
- Medición: `measured_tokens` es un dato del repositorio no verificado (D18 es una barrera de proceso, no un control de seguridad), y dos proyectos cuyas rutas den el mismo nombre de carpeta podrían mezclar llamadas. Sin verificar con un `~/.claude` real (G1).
- Procedencia de la rama: un ID fijado en `product.json` no prueba que `card/<ID>` sea de la tarjeta (no hay `merge-base` en la lista cerrada de `GIT_LINES`); riesgo residual con un repositorio ajeno. El merge y el `switch` ejecutan los hooks del repositorio.
- Cierre de la 13A (revisiones de `hector` C2 y `salomon` C3), corregido en la pasada de cierre: la barrera de `docs/product` de la forma `next` de `/sl-sprint` llegaba en el paso 7, tras leer la tarjeta y ejecutar pruebas de la rama; ahora corre ya en el paso 3 (con una rama `card/<ID>` preexistente) y el paso 6 avisa de que verificar criterios ejecuta código de la rama. RESUELTO. También resueltos en esa pasada: el plazo de `close` (`timeout: 600000`), los conteos viejos de comentarios, los docstrings de `sl_cli` y del lanzador y los andamios vacíos `PRODUCT_VERBS`, `PRODUCT_SKILL_PATHS` y `PRODUCT_SUBCOMMANDS`.
- Modo `planner` de `hooks/agent_guard.py`: sólo exige un `.md` bajo el `cwd` y una lista negra de carpetas y archivos de configuración; NO protege otros `.md` que son instrucciones para agentes y skills (`AGENTS.md`, `agents/*.md`, `rules/agentes.md`, `tools/commands_src/*.md`, `skills/*/SKILL.md`). Antes de cablearlo en `atlas`, pasar a lista blanca (por ejemplo `docs/plans/` y `docs/product/`). Hallazgo nuevo de `hector` (C2); sin cambio de código. RESUELTO por la tarjeta c06 con la decisión D2: lista negra ampliada, no lista blanca (modos `planner` y `docs` cableados; G1 pendiente, sin verificar en Claude Code real).
- Abiertos desde T1 de la 13A: el hallazgo Low 6 de `hector` en T1 (su texto no quedó en el repositorio: recupéralo del reporte); la decisión del propietario sobre una tarjeta Done con `- [x]` y ningún `- [ ]`; versiones duplicadas en `releases` (esquema de la 13B); un hueco de 7 caracteres invisibles que `sl_cli` no rechaza. Las acciones `prd approve` y `measure` de `next_state` ya existen (T3 y T7), y `start` con `now` anterior al último instante registrado se rechaza desde T7 (`bad_timestamp`); la acción `release` queda para la 13B.
- Release: el flujo de release es la Fase 13B ([plan](2026-12-10-fase13b-release-y-agentes.md)), aprobado por el propietario el 2026-12-15 y CERRADO el 2026-12-18 (12 de 12 unidades; la suite completa se corrió por módulos y en serie: 4370 pruebas en 48 módulos, 4369 OK y 1 fallo ya corregido); contó en el avance.
- Pendientes de la 13B (la fase está CERRADA, 12 de 12; quedan como decisiones o tareas del propietario, sin resolver): una guarda `PreToolUse` real para el agente de documentación (en `/sl-release cut`) y para el agente de planes (en `/sl-prd new` y `/sl-backlog generate`), hoy limitados sólo por su prompt: el riesgo POSIBLE de `hector` sobre `.git/config` y `.git/hooks` queda MITIGADO por `release guard` (que desde el cierre también falla cerrado ante `.git/branches` y `.git/remotes`), no cerrado; si el `git status` de la skill debe llevar `--ignored`; el callejón heredado de la 13A, `sprint set branch` sin sprint abierto (la rama de integración no se puede fijar y `release` se niega con `sin fijar`); las rondas de corrección de varias tareas y la pasada de correcciones del cierre no tuvieron re-revisión de `hector` ni de `salomon`; V6, V7, V8 y G1 de la guía de verificación en real, reinstalar con `install.ps1` y la v1.0.0 de SyncLayer son del propietario y quedan fuera del conteo. RESUELTO por la tarjeta c06 SOLO la guarda `PreToolUse` de los agentes de documentación y de planes (modos `planner` y `docs` cableados; G1 pendiente, sin verificar en Claude Code real); todo lo demás de este bullet sigue ABIERTO: `--ignored` en el `git status` de la skill, el callejón de `sprint set branch` sin sprint abierto, las correcciones sin re-revisión, V6, V7, V8 y G1, la reinstalación y la v1.0.0.
- Cierre de la 13A: la 13A está CERRADA (18 de 18, 2026-12-15). Se verificó la suite completa por módulos y en serie (44 módulos, 4082 pruebas, todas OK; un solo proceso nunca concluyó), `hector` y `salomon` sobre el cambio completo sin Critical ni Important, y la memoria.
- Sin verificar en la 13A: Claude Code real (G1), la rama POSIX y PowerShell 7. Las skills nuevas sólo llegan a `~/.claude/skills/` al reinstalar con `install.ps1`.

## Pendientes del sprint s2 (2026-12-25)

- DEFECTO, medición por tarjeta (diagnosticado por `sherlock`, causa CONFIRMADA; corregido en la rama fix/medicion-inicio-llamada (lector); los datos ya guardados de s2 siguen con el reparto erroneo por la monotonia: decisión del propietario): el lector de transcripciones de subagentes (`tools/usage_report.py`, `_acc_head`, líneas ~1189-1197; lo pasa como `start=acc.first` en ~1466 y lo usa `sl_cli._measure_read`/`_measure_hits`) toma como inicio de una llamada la hora MÍNIMA de cualquier línea de la transcripción. Claude Code copia al principio de cada transcripción unas líneas `attachment` de tipo `queued_command` heredadas de la sesión principal, con su hora original (puede ser de horas antes). Efecto: una llamada cuenta para la tarjeta equivocada (en s2, las 15 llamadas reales de c20 contaron para c19 y dos de c19 para c18; c20 quedó en 0). El TOTAL del sprint es correcto (cada llamada cae en algún intervalo y cuenta una vez); `agent_seconds` por tarjeta sale inflado (c19, unas 48 h en un intervalo de 1 h 20 min); los intervalos de `product.json` son correctos. Arreglo propuesto: actualizar el inicio (`acc.first`) sólo con líneas `user` o `assistant` (por ejemplo en `_acc_head`, condicionado a `kind in ("user", "assistant")`); pruebas rojas primero en `tests/test_usage_report.py` (transcripción sintética con dos `attachment` `queued_command` antiguos y después `user` y `assistant`: `start` debe ser la hora de la línea `user`) y en `tests/test_sl_measure.py` (dos tarjetas consecutivas y una llamada con prefijo heredado de la ventana de la primera: debe contar para la segunda). El mismo inicio adelantado afecta a duraciones, a la detección de repeticiones (~2237-2252) y a la ventana de fechas de los reportes `project` y `global`.
- Riesgo del arreglo, decisión del propietario: la medida es MONÓTONA (`sl_product` conserva por campo el mayor valor), así que, aun corregido el lector, los datos ya guardados de s2 (c18 con 24 llamadas, c19 con 27) no bajan solos; sólo c20 pasaría de 0 a 15. Corregirlos exigiría editar `product.json` a mano (contra la regla de no editarlo) o añadir una forma de recálculo. Además, una llamada con inicio real posterior al cierre de c20 (su archivo no existía en el último `measure`) se contaría en c20 por error en el próximo `measure`; `measured_tokens` no cambia y es correcto. Sin verificar: desde qué versión de Claude Code aparece el prefijo `queued_command`, si hay otros tipos de línea heredada en otras sesiones y por qué el prefijo cambió de hora durante la sesión.
- Dashboard (c18 a c20), abierto: la página no nombra la orden de refresco (decisión F8 = a); `sprint dashboard` pisa una `dashboard.html` ajena sin copia (decisión F3 = pisar del propietario, contra la recomendación y la tarjeta); la comparación de `Alcance:` ocurre después de escribir; no hay refresco automático (F7 = a). Marcas combinantes Mc y blancos que no son Zs (p. ej. U+1D159) no se marcan en la página (límite de `has_hidden_chars` y `lookalike_indexes`). Falta probar la página en un navegador real (V1 y V2 del plan de c19, G1) y reinstalar con `install.ps1` para que exista `/sl-sprint dashboard` como skill.

## Pendientes del sprint s3 / c06 (2026-12-25)

Lo que dejó la tarjeta c06 (guarda de escritura de los agentes de planes y de documentación; plan `docs/plans/2026-12-25-c06-guarda-escritura-agentes.md`) fuera de su alcance, por decisión del propietario o por límite.

- SVG de marca: `agent-catalog-dark`, `agent-catalog-light` y `slide-3-roster` muestran el rótulo anterior (`atlas` y `shakespeare` sin guarda); regenerar con `build_round2.py` y las fuentes IBM Plex (D6: no se regeneraron en la tarjeta).
- Migración por código de las copias de proyecto viejas (D5): hoy la limpieza es manual: borrar a mano las copias que haya (`.claude/agents/<agente>.md`) y `.claude/synclayer-manifest.json`, luego `/sl-level N` si hace falta y `/sl-apply` (con sólo dos copias borradas y otro nivel, `/sl-apply` da `MODIFICADO`, exit 3, en las otras tres); `/sl-level --inherit` ya no sirve con el estado viejo de cinco entradas; una tarjeta nueva podría detectarlas y avisar o retirarlas.
- R5: comprobación de enlaces con `lstat` o `realpath` en los modos `planner` y `docs` (hoy son texto puro: no resuelven enlaces ni junctions ni un `.git` archivo-puntero).
- `plans_dir` con primer segmento `agents`, `rules`, `skills` o `commands`, o que pase por una carpeta de la lista negra (p. ej. `node_modules`, `commands_src`), es válida para el instalador pero deja al agente de planes sin poder escribir; el instalador no lo avisa (documentado en el README).
- R4: `conventions.md` no se bloquea (decisión del propietario: NO).
- Herramientas de IA posibles que la lista negra no cubre: `.openhands`, `.kilocode`, `.aiassistant`, `.tabnine`, `.factory`, `WARP.md` (POSIBLES, sin verificar).
- El comentario de `install.ps1` («aunque solo se copien cinco agentes»), un docstring de `tests/test_install.py` y los nombres de prueba con `five` siguen diciendo cinco: la cuenta vigente es tres copias (aceptado).
- Bloque `G1-GUARDA-2` de la guía de verificación en real (comprobar la guarda con el agente real en Claude Code): decisión pendiente del propietario, sin verificar; no cabe en la guía actual sin otra revisión.

## Orden sugerido

1. Terminar el instalador (la configuración se apoya en él).
2. Fase 3 (esfuerzo) y Fase 4 (nombres) comparten el mecanismo de plantillas y archivo de
   configuración: explorarlas juntas para diseñar un único archivo.
3. Fase 2 (reporte) es independiente y puede ir en paralelo si hay capacidad.
4. Fase 5 al final, con lo que quede de la exploración.
5. Tras integrar la Fase 7: Fase 8 (comandos `/sl-*`) con su rama; la Fase 9 (nivel por proyecto) después de cerrar e integrar la Fase 8.

## Cómo se ejecuta cada fase

Según `rules/agentes.md`: `heimdall` y `hermes` exploran → `atlas` desglosa en tasks (aquí es
cuando la fase deja de estar «sin desglosar») → aprobación del propietario → `sindri` por task
con `salomon` → `anubis`, `hector` si toca rutas, entradas o escritura en `~/.claude` →
`shakespeare` → `salomon` sobre el cambio completo.
