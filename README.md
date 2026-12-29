<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/brand/banner-dark.svg">
  <img src="assets/brand/banner-light.svg" alt="SyncLayer">
</picture>

# SyncLayer

**One layer. Many specialists.**

SyncLayer is a versioned layer of nine specialist agents, orchestration rules and a guard hook for Claude Code. One session orchestrates; agents never delegate to each other. The guard is a heuristic, not a sandbox, and this repository documents exactly where it stops.

Infraestructura global de agentes especializados para Claude Code. Identidad y voz del proyecto: [`docs/brand/`](docs/brand/brand-strategy.md).

Este repositorio es la copia versionada de un ecosistema de nueve subagentes de
Claude Code, sus reglas de orquestación y un hook de seguridad. Claude Code lee los
archivos vivos desde la carpeta personal (`~/.claude/`); este repositorio es la copia
que se versiona. Se instala con `install.ps1`, que copia 41 archivos dentro de
`~/.claude/` (ver «Instalación»).

La orquestación tiene forma de estrella: sólo la sesión principal decide a qué agente
llamar y le pregunta al usuario. Los agentes no se delegan trabajo entre sí y no
pueden hacer preguntas al usuario.

## Índice

- [Requisitos](#requisitos)
- [Estructura](#estructura)
- [Assets de marca](#assets-de-marca)
- [Instalación](#instalación)
  - [Dos copias, sin sincronización automática](#dos-copias-sin-sincronización-automática)
- [Uso](#uso)
  - [Flujos por tamaño](#flujos-por-tamaño)
- [Catálogo](#catálogo)
- [Hook de seguridad: `hooks/agent_guard.py`](#hook-de-seguridad-hooksagent_guardpy)
  - [Límites](#límites)
- [Límites del instalador](#límites-del-instalador)
- [Niveles](#niveles)
  - [Elegir el nivel](#elegir-el-nivel)
  - [Qué fija el nivel y qué no](#qué-fija-el-nivel-y-qué-no)
  - [Qué puede anular el nivel](#qué-puede-anular-el-nivel)
  - [Cambiar de nivel, ediciones a mano y `-Force`](#cambiar-de-nivel-ediciones-a-mano-y--force)
- [Alias](#alias)
  - [Formato](#formato)
  - [Reglas del alias](#reglas-del-alias)
  - [Qué se renombra y qué no](#qué-se-renombra-y-qué-no)
  - [Probar, aplicar, cambiar y quitar](#probar-aplicar-cambiar-y-quitar)
- [Carpeta de planes (`plans_dir`)](#carpeta-de-planes-plans_dir)
- [Perfiles por proyecto](#perfiles-por-proyecto)
  - [Desactivar un agente](#desactivar-un-agente)
  - [Lo que no se configura y por qué](#lo-que-no-se-configura-y-por-qué)
- [Nombres anteriores](#nombres-anteriores)
  - [Qué ve quien reinstala](#qué-ve-quien-reinstala)
  - [Lo que queda fuera del repositorio](#lo-que-queda-fuera-del-repositorio)
  - [Límites](#límites-1)
- [Reporte de uso](#reporte-de-uso)
- [Límites del reporte de uso](#límites-del-reporte-de-uso)
- [UI local](#ui-local)
- [Límites de la UI local](#límites-de-la-ui-local)
- [Comandos](#comandos)
- [Límites de los comandos](#límites-de-los-comandos)
- [Nivel por proyecto](#nivel-por-proyecto)
  - [Qué copia y qué no](#qué-copia-y-qué-no)
  - [Lo observado y lo no verificado](#lo-observado-y-lo-no-verificado)
  - [Versionar las copias](#versionar-las-copias)
- [Flujo de producto](#flujo-de-producto)
- [Límites del flujo de producto](#límites-del-flujo-de-producto)
- [Release](#release)
- [Límites del release](#límites-del-release)
- [Integración con el tablero](#integración-con-el-tablero)
- [Límites de la integración con el tablero](#límites-de-la-integración-con-el-tablero)
- [Integración con Planner](#integración-con-planner)
- [Límites de la integración con Planner](#límites-de-la-integración-con-planner)
- [Dashboard del proyecto](#dashboard-del-proyecto)
- [Pruebas](#pruebas)
- [Mantenimiento](#mantenimiento)
- [Licencia](#licencia)
- [Línea de tiempo y avance](#línea-de-tiempo-y-avance)

## Requisitos

- Claude Code (las verificaciones se hicieron con 2.1.310).
- Python 3.12 en el PATH del shell que lanza los hooks (lo necesita
  `hooks/agent_guard.py`; usa sólo la biblioteca estándar).
- Para instalar: Windows PowerShell 5.1. Es el único entorno verificado (ver «Límites del
  instalador»).

## Estructura

```
SyncLayer/
├── install.ps1        Instalador (Windows PowerShell 5.1)
├── install-manifest.json  Manifiesto: los 41 archivos que se instalan y su hash
├── tools/
│   ├── build_manifest.py  Genera y comprueba el manifiesto
│   ├── usage_report.py    Reporte de uso de subagentes (se ejecuta desde el clon)
│   ├── orphan_check.py    Aviso de procesos de espera huérfanos (se ejecuta desde el clon)
│   ├── ui_config.py       UI local: leer, validar y escribir synclayer-config.json
│   ├── ui_jobs.py         UI local: listas de argumentos y ejecución de procesos con topes
│   ├── ui_server.py       UI local: servidor en 127.0.0.1 y arranque por línea de comandos
│   ├── sl_cli.py          Comandos /sl-*: lectura, gramática, escritura de la configuración, ensayo y aplicación con huella, el flujo de producto, la release y la integración con el tablero (prd, backlog, sprint, release y board; se ejecuta desde el clon)
│   ├── sl_product.py      Flujo de producto: modelo de datos, transiciones y E/S de docs/product/ (PRD, tarjetas, backlog, sprints y release; sólo biblioteca estándar; se ejecuta desde el clon)
│   ├── sl_board.py        Flujo de producto: vista previa pura de los campos del tablero (`backlog preview`; sólo biblioteca estándar, sin E/S ni red; se ejecuta desde el clon)
│   ├── sl_boardmap.py     Flujo de producto: mapa puro entre tarjetas del repositorio y del tablero y plan de sincronización idempotente (sólo biblioteca estándar, sin E/S ni red; se ejecuta desde el clon)
│   ├── sl_dash.py         Flujo de producto: datos puros del Dashboard del proyecto (c18; sólo biblioteca estándar, sin E/S ni red; lo usa `sprint dashboard`; se ejecuta desde el clon)
│   ├── sl_dashpage.py     Flujo de producto: página estática del Dashboard como función pura (c19; `render` y `escape`, ASCII, sin scripts, estilos ni enlaces; sólo biblioteca estándar, sin E/S ni red; la escribe `sprint dashboard` (c20); se ejecuta desde el clon)
│   ├── sl_trello.py       Integración con el tablero: cliente de Trello (HTTPS a api.trello.com, credenciales opacas, una escritura por llamada; sólo biblioteca estándar; lo importa `sl_cli` sólo dentro de `board`; se ejecuta desde el clon)
│   ├── trello_live_check.py  Prueba real automatizada de Trello (V1 a V7; S10 a S12 de solo lectura: tableros, listas y propuesta por nombres) contra una lista descartable, con `sl_trello` y un mapa en memoria; la ejecuta el usuario en su consola, ejecutado una vez contra una lista descartable de un Trello real (2026-12-22, S1 a S8 en PASS; lo no cubierto sigue sin verificar) (ver `docs/verificacion-trello-real.md`)
│   ├── sl_msauth.py       Integración con Planner: autenticación delegada con Microsoft Graph (código de dispositivo, caché DPAPI del refresh token; sólo biblioteca estándar; Windows; lo importa `sl_cli` sólo dentro de `planner`; se ejecuta desde el clon)
│   ├── sl_azcli.py        Integración con Planner, fuente opcional Azure CLI: resuelve `az` a una ruta absoluta fuera de la carpeta actual, del proyecto y del clon (sólo biblioteca estándar, sin procesos ni entorno; lo importa `sl_cli` sólo dentro de `planner`; se ejecuta desde el clon)
│   ├── sl_aztoken.py      Integración con Planner, fuente opcional Azure CLI: pide el token a `az account get-access-token` una vez por invocación, sin shell, con plazo y tope de salida, y comprueba el inquilino y el claim `tid`; el token vive sólo en memoria (biblioteca estándar y módulos de `tools/`; es el único de los tres que lanza procesos; lo importa `sl_cli` sólo dentro de `planner`; se ejecuta desde el clon)
│   ├── sl_azguard.py      Integración con Planner, fuente opcional Azure CLI: guarda de los `settings` de Claude Code del proyecto y de sus carpetas ancestras (impiden fijar `PATH`, el perfil, `AZURE_CONFIG_DIR` o `SYNCLAYER_PLANNER_*`; heurística; biblioteca estándar y `ui_config`; sin red ni procesos; lo importa `sl_cli` sólo dentro de `planner`; se ejecuta desde el clon)
│   ├── sl_planner.py      Integración con Planner: cliente de Microsoft Graph (HTTPS a graph.microsoft.com, token opaco, una escritura por llamada, falla cerrado; sólo biblioteca estándar; lo importa `sl_cli` sólo dentro de `planner`; se ejecuta desde el clon)
│   ├── sl_plannermap.py   Integración con Planner: códec puro de la tarea, `planner.json` y mapa tarjeta-tarea (sólo biblioteca estándar, sin E/S ni red; se ejecuta desde el clon)
│   ├── planner_live_check.py  Prueba real de Planner (S1 a S6) contra un plan y un bucket descartables; la ejecuta el usuario en su consola; hubo una corrida real el 2026-12-28 con el S6 anterior (S1 a S5 PASS, S6 FAIL por premisa falsa); el S6 nuevo no se ha vuelto a correr; el registro de la guía sigue vacío y lo no anotado sigue sin verificar (ver `docs/verificacion-planner-real.md`)
│   ├── build_commands.py  Genera y comprueba (--check) las veintiocho skills de los comandos /sl-* y /synclayer-* (se ejecuta desde el clon)
│   ├── commands_src/      Plantillas de las skills: una por comando (status, level, alias, plans, dryrun, apply, handoff, clear, prd, backlog, sprint, release, board, planner) y _common.md; clear.md, prd.md, backlog.md, sprint.md, release.md, board.md y planner.md son plantillas híbridas
│   └── ui_static/         UI local: la página (index.html, app.js y app.css)
├── skills/                Las veintiocho skills generadas (skills/<sl|synclayer>-<comando>/SKILL.md); no se editan a mano; el instalador las copia a ~/.claude/skills/
├── synclayer/
│   └── launcher.py    Lanzador de los comandos /sl-*: valida los argumentos y el puntero al clon y delega en tools/sl_cli.py (el instalador lo copia a ~/.claude/synclayer/)
├── agents/            Un archivo por agente (frontmatter + prompt)
│   ├── heimdall.md  hermes.md  atlas.md  sindri.md  anubis.md
│   └── salomon.md  hector.md  sherlock.md  shakespeare.md
├── rules/
│   └── agentes.md     Reglas de orquestación (se cargan en todos los proyectos)
├── hooks/
│   └── agent_guard.py Hook PreToolUse que limita lo que escriben los agentes
├── assets/
│   └── brand/         SVG de marca (símbolo, wordmark, lockups, favicon, banner,
│       │              catálogo, estrella, slides, hoja de marca), PNG/ICO exportados
│       │              y generadores
│       └── src/       build_brand.py, build_round2.py, build_round3.py, brandlib.py,
│                          fonts_util.py, agents_data.py, ico.py, export_social_png.py,
│                          export_favicons.py
├── docs/
│   ├── agentes.md     Guía de uso y mantenimiento
│   ├── brand/         Estrategia, voz e identidad visual del proyecto
│   ├── decisiones/    Notas de decisión (una por decisión, con fecha; la primera: medio de escritura a Trello, API directa según FR-05; después el mapa tarjeta-tablero y la integración con Trello)
│   ├── verificacion-en-real.md  Guía para que el propietario verifique en Claude Code real (preparación, reglas permissions.ask y bloques G1 por fase, V7 (reinstalación), V6 (`/sl-clear` con `/clear`) y «Después»; el efecto en Claude Code real sigue sin verificar)
│   └── plans/         Planes de implementación y backlog
└── tests/
    ├── test_agent_guard.py
    ├── test_aliases.py    Listas cerradas, inventario de nombres en los once textos y referencia de los alias
    ├── aliases_ref.py     Referencia independiente en Python de los alias (auxiliar de las pruebas)
    ├── test_brand_agents.py
    ├── test_ico.py
    ├── test_install.py
    ├── test_levels.py     Tabla de niveles, marcadores del README, guarda de promesas
    ├── levels_ref.py      Lector de la tabla y del estado esperado (auxiliar de las pruebas)
    ├── test_manifest.py
    ├── test_orphan_check.py  Aviso de procesos huérfanos con listador falso
    ├── test_phase5_docs.py  Documentación de la Fase 5 (perfiles por proyecto, carpeta de planes e idioma, casos 44 a 47)
    ├── test_phase6_docs.py  Documentación de la Fase 6 (sección «Nombres anteriores», nombres sin tilde, sin promesas, casos 22 y 23)
    ├── test_phase7_docs.py  Documentación de la Fase 7 (secciones «UI local» y «Límites de la UI local», casos 42 a 44)
    ├── test_ui_config.py    UI local: validación, lectura y escritura de la configuración (constantes atadas a install.ps1)
    ├── test_ui_jobs.py      UI local: listas de argumentos y ejecución de procesos (con PowerShell 5.1 real)
    ├── test_ui_jobs_dynamic.py  UI local: procesos reales (entorno del hijo, salida de 16 MiB, un solo hijo a la vez)
    ├── test_ui_server.py    UI local: controles S1 a S10, arranque y paneles
    ├── test_ui_api.py       UI local: rutas de configuración, ensayo y reporte
    ├── test_ui_static.py    UI local: la página, comprobaciones estáticas sin motor de JavaScript
    ├── test_sl_cli.py       Comandos /sl-*: gramática, estado, escritura de la configuración, ensayo, aplicación y salida segura
    ├── test_sl_launcher.py  Lanzador de los comandos /sl-*: argumentos, puntero y clon, origen válido y proceso hijo
    ├── test_commands.py     Skills de los comandos /sl-*: generador, contrato de las veintiocho skills, vocabulario, frases fijas de /sl-apply y plazos
    ├── test_phase8_docs.py  Documentación de la Fase 8 en los dos textos gestionados (rutas, términos, comandos y vocabulario de las reglas y de la guía)
    ├── test_phase8_readme.py  Documentación de la Fase 8 en el README, CLAUDE.md, HISTORY.md, la guía y el backlog (secciones «Comandos» y «Límites de los comandos», casos 44, 46 y 47)
    ├── test_sl_project.py   Comandos /sl-*: nivel por proyecto (proyecto actual, `level N`, `level --inherit` con borrado auditado, ensayo y aplicar del proyecto)
    ├── test_phase9_docs.py  Documentación de la Fase 9 (sección «Nivel por proyecto», reglas `permissions.ask`, avance, skills al día, guía, reglas, CLAUDE.md e HISTORY.md)
    ├── test_sl_clear.py     Comando /sl-clear: `sl_cli clear` (dos pasos con huella, borrado auditado de `.synclayer/sl-handoff.md`) y su alta en el lanzador
    ├── test_phase10_docs.py  Documentación de la Fase 10 (`/sl-clear` en «Comandos», «Límites de los comandos», «Estructura», «Instalación», «Pruebas», «Mantenimiento», la guía, CLAUDE.md, HISTORY.md y el backlog)
    ├── test_phase11_docs.py  Documentación de la Fase 11 (`clear show` y el nuevo `resume`, el instalador alineado con el lanzador, el estado de proyecto cerrado, el aviso de `status` y la ventana del borrado, en «Comandos», «Nivel por proyecto», «Límites de los comandos», «Límites del instalador», «Instalación», «Estructura» y «Pruebas», la guía, CLAUDE.md, HISTORY.md y el backlog)
    ├── test_phase12_verif.py  Guía de verificación en real de la Fase 12 (docs/verificacion-en-real.md: preparación, doce reglas permissions.ask iguales a las del README, bloques G1, V7 y V6; pruebas de presencia y orden de frases)
    ├── test_phase12_docs.py  Documentación del cierre de la Fase 12 (U30: línea `Gitignore de .synclayer:`, preflight de `/sl-clear`, `sin identidad`, estado de proyecto como subconjunto, opción C descartada, guía, avance de 7 de 8 con la suite completa pendiente, en «Comandos», «Límites de los comandos», «Estructura» y «Pruebas», CLAUDE.md, HISTORY.md, PLAN.md y el backlog)
    ├── test_sprint_git.py   Forma `next` de `/sl-sprint` (A24): las órdenes de git de la lista cerrada `GIT_LINES` contra git real en un repositorio temporal aislado (rama desde la integración, `merge --no-ff`, `merge --abort`, etiqueta homónima, `--no-guess`, log y diff; se salta sin git)
    ├── product_ref.py       Referencia independiente del flujo de producto (auxiliar de las pruebas de `sl_product.py`)
    ├── test_sl_product.py   Flujo de producto: módulo puro (modelo, transiciones y E/S de docs/product/)
    ├── test_sl_prd.py       Flujo de producto: `sl_cli prd` y `prd approve` (dos pasos con huella)
    ├── test_sl_backlog.py   Flujo de producto: `sl_cli backlog` (tablero, `admit` en lote y `cancel` en dos pasos)
    ├── test_sl_board.py     Flujo de producto: módulo puro `sl_board` (lista blanca de campos, canceladas, tokens, notas, pureza con hook de eventos del intérprete)
    ├── test_sl_board_cli.py  Flujo de producto: `sl_cli backlog preview` (sólo lectura, sin red, lista blanca de punta a punta, errores y recorte)
    ├── test_sl_boardmap.py  Flujo de producto: módulo puro `sl_boardmap` (formato del mapa, credenciales, plan idempotente con tablero simulado, «sin cambios», pureza con hook de eventos del intérprete)
    ├── test_sl_dash.py      Flujo de producto: módulo puro `sl_dash` (datos del Dashboard, sprint abierto o no, estado inválido, días usados, pureza con hook de eventos del intérprete)
    ├── test_sl_dashpage.py  Flujo de producto: módulo puro `sl_dashpage` (escapado de títulos hostiles en toda posición, lista blanca de etiquetas, sin controles, cuatro grupos, estado inválido, topes, pureza con hook de eventos del intérprete)
    ├── test_sl_dash_data.py  Flujo de producto: lector del Dashboard de `sl_cli` (`_dash_collect`; cifras iguales a las de `sprint`, `sprint next` y `backlog`, estado inválido, tablero, sin red)
    ├── test_sl_dashcmd.py   Flujo de producto: `sl_cli sprint dashboard` (c20; escritor de `.synclayer/dashboard.html`, `.gitignore` exacto, estado inválido, consola sin datos del producto, hook de eventos del intérprete)
    ├── test_dash_git.py     Flujo de producto: `sprint dashboard` contra git real en un repositorio temporal aislado (`docs/product` y `git status` no cambian; se salta sin git)
    ├── test_sl_sprint.py    Flujo de producto: `sl_cli sprint` (planificación, `start` y `close` en dos pasos)
    ├── test_sl_sprint_move.py  Flujo de producto: `sl_cli sprint move` y `sprint next`
    ├── test_sl_measure.py   Flujo de producto: `sl_cli sprint measure` (tokens y tiempo medidos con las transcripciones de subagentes)
    ├── test_phase13_agents.py  Flujo de producto en los textos gestionados: la sección «Product documents» de `atlas`, las reglas y la guía (presencia de frases)
    ├── test_phase13a_docs.py  Documentación de la Fase 13A, T17 (A27: «Flujo de producto», «Límites del flujo de producto», «Comandos», «Estructura», «Instalación» y «Pruebas», CLAUDE.md, HISTORY.md, PLAN.md y el backlog; presencia de frases)
    ├── test_sl_release.py   Release: `sl_cli release` (estado, `init`, `cut` y `remote` en dos pasos con huella, `notes` y `guard`)
    ├── test_release_git.py  Release (B7): las órdenes de git de la lista cerrada `RELEASE_ALLOWED` contra git real, con dos remotos locales temporales; `gh` nunca se ejecuta (se salta sin git)
    ├── test_sl_board_cmd.py  Integración con el tablero: `sl_cli board` (vista previa local, `init` y `read` con huella, `write`, entorno y mensajes fijos; con transporte simulado, sin red)
    ├── test_sl_board_engine.py  Integración con el tablero: el motor de escritura a Trello (`sl_trello`) con servicio simulado, sin red
    ├── test_board_git.py    Integración con el tablero: las órdenes de git de la lista cerrada `BOARD_ALLOWED` contra git real en un repositorio temporal aislado (se salta sin git)
    ├── test_c06_docs.py     Documentación de la tarjeta c06 (guarda de escritura de los agentes; presencia de frases con mutantes ejecutados)
    ├── test_history_sections.py  Secciones versionadas de HISTORY.md para las pruebas de documentación (tarjeta c08: pruebas de `tests/history_ref.py` y de las 14 verificaciones, con mutantes ejecutados)
    ├── history_ref.py     Ayudante (no es un `test_*.py`): secciones válidas de `HISTORY.md` para las pruebas de documentación
    ├── test_c20_docs.py     Documentación de la tarjeta c20 (sección «Dashboard del proyecto», CLAUDE.md y HISTORY.md; presencia de frases con mutantes ejecutados)
    ├── test_c05_docs.py     Documentación de la tarjeta c05 (T10a: «Integración con el tablero», «Límites de la integración con el tablero», «Comandos» con trece comandos y doce subcomandos, CLAUDE.md y HISTORY.md; presencia de frases)
    ├── test_sl_msauth.py    Integración con Planner: autenticación con Microsoft Graph (código de dispositivo, caché DPAPI, plazos, aislamiento; sin red real)
    ├── test_sl_plannermap.py  Integración con Planner: códec, `planner.json` y mapa tarjeta-tarea (módulo puro)
    ├── test_sl_planner.py   Integración con Planner: cliente y motor de Microsoft Graph contra un servicio simulado (`FakePlanner`)
    ├── test_sl_planner_accept.py  Integración con Planner: los criterios de la tarjeta c35 (fallos cerrados, sin escritura sin confirmación, sin red real)
    ├── test_sl_planner_cmd.py  Integración con Planner: `planner` sin argumento, `planner init` y `planner logout` de `sl_cli` (sin red real; huella de la lectura, formas inválidas, aislamiento de los otros subcomandos)
    ├── test_sl_planner_edges.py  Integración con Planner: bordes (paginación, ETag, 429, estados HTTP, Unicode, datos hostiles de Graph, nombres del plan y del bucket, `probe_task`, archivos `planner.json` y `planner-map.json`, argumentos del lanzador), con servicio simulado y mutantes ejecutados
    ├── test_c34_planner.py  Integración con Planner: `planner login`, el lanzador y la skill `/sl-planner` (presencia de frases con mutantes ejecutados)
    ├── test_c37_docs.py     Documentación de la tarjeta c37 (Planner: «Integración con Planner», «Límites de la integración con Planner», «Comandos» con catorce comandos y trece subcomandos, CLAUDE.md, HISTORY.md, guía, reglas y nota de decisión; presencia de frases con mutantes ejecutados; exige que el andamio de `planner` no reaparezca)
    ├── test_planner_live_check.py  Prueba real de Planner: el script `tools/planner_live_check.py` contra un servicio simulado y la guía `docs/verificacion-planner-real.md`
    ├── test_sl_azcli.py     Integración con Planner, fuente Azure CLI: resolución de `az` fuera de la carpeta actual, del proyecto y del clon (sin procesos reales)
    ├── test_sl_aztoken.py   Integración con Planner, fuente Azure CLI: el token de `az` (lanzamiento, plazos, forma de la salida, entorno mínimo, mensajes fijos; con `az` simulado)
    ├── test_sl_aztenant.py  Integración con Planner, fuente Azure CLI: comprobación del inquilino y del claim `tid` (con `az` simulado)
    ├── test_sl_azsession.py  Integración con Planner, fuente Azure CLI: mensaje fijo de sesión ausente, sin `az login` ni código de dispositivo (con `az` simulado)
    ├── test_c38_token_source.py  Integración con Planner, fuente Azure CLI: lectura de la variable que elige la fuente del token (valores válidos, fallo cerrado ante otro valor, inquilino)
    ├── test_c43_azcli.py    Integración con Planner, fuente Azure CLI: la conexión con `planner read` y `planner write` (variable de la fuente, huellas, avisos fijos, aislamiento), con servicio simulado
    ├── test_c43_a1.py       Integración con Planner, fuente Azure CLI: canal del PATH del usuario del lanzador, entorno del hijo de `az`, guarda de `settings` del proyecto y mapa de motivos en llano
    ├── test_c43_docs.py     Documentación de la tarjeta c43 (nota de decisión de la fuente Azure CLI; presencia de frases)
    ├── test_c44_docs.py     Documentación de la tarjeta c44 (la fuente opcional Azure CLI en README, CLAUDE.md, HISTORY.md, guía de verificación y `docs/agentes.md`; presencia de frases)
    ├── test_phase13b_docs.py  Documentación de la Fase 13B, T10 (B11: «Release», «Límites del release», «Comandos», «Estructura» y «Pruebas», CLAUDE.md y HISTORY.md; presencia de frases; sus conteos de comandos los actualizó c05, T10a)
    ├── test_phase13b_verif.py  Guía de verificación en real, sección V8 (docs/verificacion-en-real.md: producto y release con dos remotos de prueba; pruebas de presencia y orden de frases, con mutantes)
    ├── names.py           Nombres vigentes y anteriores de los agentes: única fuente de las pruebas
    ├── rename_ref.py      Tabla del renombrado, textos del repositorio y frontmatter fijado (auxiliar de las pruebas)
    ├── test_rename.py     Renombrado de la Fase 6: tabla, coherencia del repositorio, nombres anteriores, parametrización
    ├── test_plans.py      Carpeta de planes: reglas y inventario, sin PowerShell
    ├── plans_ref.py       Referencia independiente de la carpeta de planes (auxiliar de las pruebas)
    ├── test_usage_report.py
    ├── test_usage_report_cli.py
    ├── test_usage_report_edges.py
    ├── test_usage_report_perf.py  Equivalencia y tope de trabajo del lector de transcripciones
    ├── usage_golden_es.json  Salida de referencia del reporte en español (5 escenarios, proyecto y global)
    ├── usage_golden_en.json  Salida de referencia del reporte en inglés (mismos escenarios)
    └── usage_synth.py     Transcripciones sintéticas para las pruebas del reporte
```

La UI local (ver «UI local») son `tools/ui_config.py`, `tools/ui_jobs.py`, `tools/ui_server.py` y la carpeta `tools/ui_static/`; sus pruebas, `test_ui_config.py`, `test_ui_jobs.py`, `test_ui_jobs_dynamic.py`, `test_ui_server.py`, `test_ui_api.py`, `test_ui_static.py` y `test_phase7_docs.py`. Ninguno de esos archivos se instala en `~/.claude`.

Los comandos `/sl-*` (ver «Comandos») son `tools/sl_cli.py`, `tools/build_commands.py`, la carpeta `tools/commands_src/`, las veintiocho skills de `skills/` (dieciséis skills de ocho comandos más las dos de `/sl-prd`, las dos de `/sl-backlog` y las dos de `/sl-sprint`, documentadas en «Flujo de producto», las dos de `/sl-release`, de la Fase 13B, y las dos de `/sl-board`, del sprint s1 y las dos de `/sl-planner`, del sprint s5) y `synclayer/launcher.py`; sus pruebas, `test_sl_cli.py`, `test_sl_project.py`, `test_sl_clear.py`, `test_sl_launcher.py`, `test_commands.py`, `test_sprint_git.py`, `test_phase8_docs.py`, `test_phase8_readme.py`, `test_phase9_docs.py` y `test_phase10_docs.py`. El flujo de producto (ver «Flujo de producto») añade `tools/sl_product.py` y las pruebas `product_ref.py`, `test_sl_product.py`, `test_sl_prd.py`, `test_sl_backlog.py`, `test_sl_sprint.py`, `test_sl_sprint_move.py`, `test_sl_measure.py`, `test_phase13_agents.py` y `test_phase13a_docs.py`. El release (ver «Release», Fase 13B) añade las pruebas `test_sl_release.py`, `test_release_git.py` y `test_phase13b_docs.py`. La integración con el tablero (ver «Integración con el tablero», sprint s1, tarjeta c05) añade `tools/sl_trello.py` y las pruebas `test_sl_board_cmd.py`, `test_sl_board_engine.py` y `test_board_git.py`, y suma las dos skills de `/sl-board` a las veintiséis. La integración con Planner (ver «Integración con Planner», sprint s5 y sprint s6, tarjetas c32 a c37) añade `tools/sl_plannermap.py`, `tools/sl_msauth.py`, `tools/sl_planner.py`, `tools/planner_live_check.py`, la guía `docs/verificacion-planner-real.md`, las pruebas `test_sl_plannermap.py`, `test_sl_msauth.py`, `test_sl_planner.py`, `test_sl_planner_accept.py`, `test_sl_planner_cmd.py`, `test_sl_planner_edges.py`, `test_c34_planner.py` y `test_planner_live_check.py`, y las dos skills de `/sl-planner` (con ellas, veintiocho). La fuente opcional Azure CLI para el token de Planner (sprint s7, tarjetas c38 a c44) añade `tools/sl_azcli.py`, `tools/sl_aztoken.py` y `tools/sl_azguard.py`, y las pruebas `test_sl_azcli.py`, `test_sl_aztoken.py`, `test_sl_aztenant.py`, `test_sl_azsession.py`, `test_c38_token_source.py`, `test_c43_a1.py`, `test_c43_azcli.py`, `test_c43_docs.py` y `test_c44_docs.py`. De todo eso sólo `skills/` y `synclayer/launcher.py` se instalan en `~/.claude`; el clon, `tools/` y las pruebas se quedan en el repositorio.

## Assets de marca

`assets/brand/` guarda los SVG finales (con variantes dark, light y monocromas) y los
scripts que los generan. Los SVG se regeneran, no se editan a mano; cómo, en
[`CLAUDE.md`](CLAUDE.md). Reglas de uso y de tamaño mínimo:
[`docs/brand/visual-identity.md`](docs/brand/visual-identity.md).

Contenido de `assets/brand/`:

- Símbolo `symbol-*` y variante de 16 px `symbol-16-*`; wordmark `wordmark-*`; lockups
  `lockup-horizontal-*` y `lockup-stacked-*` (cada uno en dark, light, mono y mono-reverse).
- Favicon: `favicon.svg` (un solo archivo; cambia de colores con `prefers-color-scheme`),
  `favicon-16.png`, `favicon-32.png`, `favicon-48.png`, `favicon.ico` (PNG de 16, 32 y 48 px
  embebidos) y `apple-touch-icon.png` (180×180). Los PNG llevan el símbolo dark sobre un
  fondo `bg` opaco (con 8 px de margen a 32 y 48 px; el de 16 px no tiene margen). El repositorio no tiene sitio web: estos archivos están listos para usarse
  si algún día lo hay, pero hoy no se enlazan desde ningún sitio.
- `banner-*`, `social-preview` (SVG y PNG), `agent-catalog-*`, `architecture-star-*` y tres
  slides.
- `brand-sheet-{dark,light}.svg` (1600×1131): hoja de marca de una página con símbolo, lockup,
  paleta, tipografía y reglas de uso.

**Social preview.** GitHub no permite subirla desde un commit: carga
`assets/brand/social-preview.png` (1280×640) a mano en el repositorio, en
Settings > Social preview.

## Instalación

`install.ps1` copia a `~/.claude/` 41 archivos, los que lista `install-manifest.json`:
los nueve `agents/*.md`, `rules/agentes.md`, `hooks/agent_guard.py` y `docs/agentes.md`, más las
veintiocho skills `skills/<sl|synclayer>-<comando>/SKILL.md` (dieciséis skills hasta la Fase 12; la Fase 13A suma `sl-prd` y `synclayer-prd` en T11, `sl-backlog` y `synclayer-backlog` en T12 y `sl-sprint` y `synclayer-sprint` en T13; la Fase 13B suma `sl-release` y `synclayer-release` en T5; el sprint s1 suma `sl-board` y `synclayer-board` en la tarjeta c05; el sprint s5 suma `sl-planner` y `synclayer-planner` en la tarjeta c34) y el lanzador `synclayer/launcher.py`. Las skills y el lanzador
se copian tal cual: ni los alias, ni la carpeta de planes, ni el nivel los transforman (tampoco las dos de `clear` ni las dos de `prd`: se
copian sin transformar; tampoco las dos de `backlog` ni las dos de `sprint`, ni las de `release` ni las de `board`). Además escribe el puntero
`synclayer-source.json` (no es un archivo gestionado ni va al manifiesto). El árbol instalado es de 43 archivos
(los 41: nueve agentes, tres archivos fijos, las veintiocho skills y el lanzador; el estado `synclayer-manifest.json` y el puntero). Quien ya tenía la instalación de la Fase 12 (29 gestionados)
y reinstala ve 2 `NUEVO` (las skills `sl-prd` y `synclayer-prd`), otros 2 `NUEVO` (`sl-backlog` y `synclayer-backlog`), otros 2 `NUEVO` (`sl-sprint` y `synclayer-sprint`), otros 2 `NUEVO` (`sl-release` y `synclayer-release`) y otros 2 `NUEVO` (`sl-board` y `synclayer-board`) y otros 2 `NUEVO` (`sl-planner` y `synclayer-planner`), doce `NUEVO` en total, y `ACTUALIZAR` en los archivos gestionados cuyo contenido cambió desde esa instalación
(por ejemplo, el lanzador, `atlas`, el hook, las reglas `rules/agentes.md` y la guía `docs/agentes.md`). Las skills nuevas sólo llegan a `~/.claude/skills/` al reinstalar, y hasta entonces el lanzador instalado rechaza `prd`, `backlog`, `sprint`, `release`, `board` y `planner`.
«Estructura», «Comandos» y «Límites de los comandos» cuentan ya 41 archivos, veintiocho skills, catorce comandos y trece subcomandos (con `/sl-planner`, ver «Integración con Planner», tarjeta c37).
No instala `docs/brand/`, `assets/`, `tests/` ni `tools/` (tampoco `tools/usage_report.py`:
el reporte de uso se ejecuta desde el clon). Sólo escribe esos 41
destinos (con alias, `agents/<alias>.md` en lugar de `agents/<rol>.md`), sus temporales, el archivo de estado, el puntero y el respaldo; no borra nada y no toca
archivos ajenos (`hooks/caveman-statusline.ps1`, `settings.json`, `CLAUDE.md`...). El
instalador no crea, lee ni borra `synclayer-usage.md`.
Escribe los archivos con finales de línea LF, vengan del árbol de trabajo con CRLF o con LF.
Con eso instalado, los comandos `/sl-*` (por ejemplo `/sl-status`) leen y cambian la configuración desde Claude Code: ver «Comandos» y «Límites de los comandos».

El instalador rechaza el origen que escribiría en el puntero si el lanzador lo rechazaría (Fase 11): sale con exit 1, antes de escribir nada y también con `-DryRun`, si el clon está bajo una junction o un enlace (por ejemplo, una carpeta de OneDrive con marcadores en la nube, sin verificar), en una unidad que no es fija, o si la ruta lleva caracteres que el lanzador no admite. Es una regresión para quien instalaba desde un clon así: ver «Límites del instalador».

Instálalo sólo desde un clon cuyo commit hayas revisado (ver «Límites del instalador»). Desde la raíz del repositorio, en Windows PowerShell 5.1:

```powershell
# 1. Ensayo: muestra el plan y no escribe nada
powershell -NoProfile -ExecutionPolicy Bypass -File .\install.ps1 -DryRun

# 2. Instalación real
powershell -NoProfile -ExecutionPolicy Bypass -File .\install.ps1
```

`-ExecutionPolicy Bypass` vale sólo para ese proceso; no ejecutes `Set-ExecutionPolicy`.
Una directiva de grupo (`MachinePolicy` o `UserPolicy`) tiene precedencia sobre
`-ExecutionPolicy`: si tu equipo la define, el parámetro no la anula.
Con `Bypass`, PowerShell no comprueba la marca de origen web (Mark-of-the-Web): si el
repositorio vino en un ZIP descargado, esa comprobación se salta. Lee `install.ps1`
antes de ejecutarlo.

Parámetros:

| Parámetro | Por defecto | Efecto |
|---|---|---|
| `-Target` | `~/.claude` (`Join-Path $HOME '.claude'`) | Carpeta de destino. Útil para probar contra una carpeta temporal |
| `-BackupDir` | `<Target>-backup-<yyyyMMdd-HHmmss>` (hermano del destino, p. ej. `~/.claude-backup-20261119-153000`) | Carpeta de respaldo. Debe ser una carpeta nueva y no estar dentro de `-Target`; si hay algo que respaldar y ya existe, el instalador sale con 1 |
| `-DryRun` | apagado | Muestra el plan y sale sin crear `-Target`, `-BackupDir` ni ningún archivo |
| `-Force` | apagado | Permite sobrescribir archivos con cambios locales, siempre con respaldo |

Qué hace, en orden (los pasos 1 a 5 no escriben nada):

1. Valida `install-manifest.json`: `schema` 1, `algorithm` `sha256` y que cada ruta cumpla la
   lista permitida (cualquier `agents/[a-z0-9_-]+.md`, hoy nueve, más `rules/agentes.md`,
   `hooks/agent_guard.py` y `docs/agentes.md`, y dos alternativas cerradas: las veintiocho
   `skills/(sl|synclayer)-<comando>/SKILL.md` y `synclayer/launcher.py`); rechaza rutas duplicadas, absolutas, con `..`,
   `\` o `:`.
2. Verifica el origen: el hash canónico (SHA-256 con CRLF convertido a LF) de cada archivo
   debe coincidir con el manifiesto.
3. Lee el estado previo `<Target>/synclayer-manifest.json`. Si no se puede leer o no es
   válido, lo trata como ausente, avisa por stderr y no lo respalda (se reescribe sin respaldo).
   Con alias (ver «Alias»), el estado dice a qué ruta de destino escribió cada archivo.
4. Clasifica cada archivo por el hash del destino. El plan muestra una línea `ESTADO  ruta`
   por archivo y un resumen:

   | Estado | Condición | Acción |
   |---|---|---|
   | `NUEVO` | El destino no existe | Copia |
   | `IGUAL` | El hash del destino coincide con lo que se escribiría para el nivel (el manifiesto, en el nivel 5) | Nada |
   | `ACTUALIZAR` | Distinto, y coincide con lo que instaló la ejecución anterior (por ejemplo, un cambio de nivel con los archivos intactos) | Respalda y copia |
   | `MODIFICADO` | Distinto, y sin estado previo o con un hash que no es el de la ejecución anterior | Sin `-Force`: aborta con exit 3 y no escribe nada. Con `-Force`: respalda y copia |
   | `HUERFANO` | Estaba en el estado previo y ya no está en el manifiesto, o ya no es el destino actual de su rol (cambio de nombre con alias) | Sólo informa; no lo borra. Si es un cambio de nombre y el archivo existe, avisa por `stderr` con el destino nuevo |

   Con alias, el plan imprime tras `Nivel:` (y `Nivel anterior:`) una línea
   `Alias: <rol> -> <alias> (agents/<alias>.md)` por alias efectivo, y las filas, `Ajuste:`, `Respaldado:` y
   `Copiado:` llevan la ruta de destino. La nota por stdout «ya no están en el manifiesto» sale sólo si hay
   un huérfano clásico (un archivo cuyo rol ya no está en el manifiesto); el de un cambio de nombre lleva
   en cambio el aviso por `stderr`.

5. Con `-DryRun` termina aquí: sale con 0, o con el 1, 2 o 3 que habría dado la ejecución real.
6. Respalda en `-BackupDir`, con la misma ruta relativa, lo que va a sobrescribir (y el
   estado previo si lo va a reescribir y era válido), y verifica cada copia del respaldo. Un
   estado ilegible o inválido se reescribe sin respaldo. La carpeta de respaldo sólo se crea
   si hay algo que respaldar y nunca se pisa un respaldo.
7. Copia primero `hooks/agent_guard.py` y después el resto, cada archivo mediante un
   temporal en la misma carpeta y un movimiento sobre el destino.
8. Verifica el hash de lo escrito (con el nivel 5, contra el manifiesto; con 1 a 4, contra lo
   esperado para el nivel).
9. Escribe `<Target>/synclayer-manifest.json`, el estado con esquema 2 (por archivo: el hash del
   origen, el de lo escrito y el nivel; con algún alias efectivo, esquema 3, que añade la ruta de
   destino de cada archivo; lee también el esquema 1 de las
   instalaciones anteriores y lo migra), sólo si todo lo anterior salió bien. Sin él, el instalador no distingue una versión anterior de
   SyncLayer de una edición a mano, y todo archivo distinto sale `MODIFICADO`.
10. Imprime los conteos, la ruta del respaldo y los recordatorios (reiniciar sesiones,
    `settings.json` y `CLAUDE.md` sin tocar, sin sincronización automática).

Primera instalación sobre una copia manual: sin estado previo, todo archivo distinto sale
`MODIFICADO`. Haz el `-DryRun`, mira qué difiere y decide: llevar el cambio al repositorio
(ver «Dos copias, sin sincronización automática») o repetir con `-Force`, que respalda y
sobrescribe.

Códigos de salida:

| Código | Significado | ¿Se escribió algo? |
|---|---|---|
| 0 | Correcto, incluido «nada que hacer» y `-DryRun` sin problemas | Sólo en ejecución real |
| 1 | Uso o entorno: manifiesto ausente o inválido, `synclayer-config.json` inválido o ilegible, tabla `aliases` inválida o un agente o texto al que no se pueden aplicar los alias (también con `-DryRun`; ver «Alias»), frontmatter de un agente que no se puede renderizar para el nivel (también con `-DryRun`), ruta no permitida, punto de reanálisis o archivo bloqueado detectados antes de escribir, respaldo que ya existe, `-Target` que es un archivo o una raíz de unidad sin `-BackupDir`, error no previsto | No (salvo fallo de E/S al crear el respaldo) |
| 2 | El origen no coincide con el manifiesto | No |
| 3 | Hay `MODIFICADO` y falta `-Force`. Si alguno está en una ruta con alias, el mensaje añade «Si el archivo es un agente tuyo con el mismo nombre que un alias, elige otro alias.» | No |
| 4 | Falló la copia, la verificación posterior o la escritura del estado | Sí, parcial; el respaldo queda y no hay rollback |

Tras un exit 4, corrige la causa y repite: reinstalar es seguro. Si el exit 4 ocurrió después
de crear el respaldo y la repetición vuelve a tener algo que respaldar, repetir con el mismo
`-BackupDir` explícito sale 1 porque la carpeta ya existe: usa otro `-BackupDir` o ninguno.

Qué no hace: no sincroniza automáticamente, no borra nada, no toca `settings.json` ni
`~/.claude/CLAUDE.md`, no hace rollback, no autentica el origen y no crea, edita, respalda ni
borra `synclayer-config.json`. El único entorno verificado es Windows PowerShell 5.1.

**Estado del instalador (esquema 2).** `<Target>/synclayer-manifest.json` ya no es una copia del
manifiesto. Lleva `schema` 2 (o 3, ver abajo), `algorithm` `sha256`, `eol` `lf` y, por archivo y en el orden del
manifiesto, `path`, `sha256` (hash canónico del origen), `written` (hash canónico de lo escrito) y
`level` (el nivel leído de la configuración). El formato es el esquema 2 (también con
el nivel 5) mientras no haya alias efectivo; con alguno, es el esquema 3: la misma entrada más `dest`, la
ruta real de destino, en todas las entradas (ver «Alias»). Con el nivel 5 `written` es igual a `sha256`, y con 1 a 4 es distinto para los seis agentes cuya celda cambia el archivo. Es ASCII, con LF y un salto final, y reinstalar sin cambios no lo
reescribe. La clasificación compara el destino con `written`, no con el origen de la ejecución
anterior. Un estado de esquema 1 (el de la Fase 1) es válido: se migra a esquema 2 en la primera
reinstalación y el viejo va al respaldo, así que esa reinstalación crea una carpeta de respaldo
aunque todos los archivos salgan `IGUAL`. Al activar el primer alias el estado pasa de 2 a 3 y al
quitar el último vuelve a 2; el anterior va al respaldo. Un estado de otro esquema, ilegible o inválido se trata
como ausente (con aviso por `stderr`, sin respaldo) y nunca produce `ACTUALIZAR`.

**Configuración y avisos.** Tras verificar el origen (pasos 1 y 2) y antes de leer el estado
previo, el instalador lee `<Target>/synclayer-config.json` y, con un nivel de 1 a 4, avisa por
`stderr` si el entorno define `CLAUDE_CODE_SUBAGENT_MODEL_FORCE` o `CLAUDE_CODE_EFFORT_LEVEL`. La
misma lectura única deja la clave `aliases`, que se valida entera en ese punto (ver «Alias»), y la clave
`plans_dir` (ver «Carpeta de planes (`plans_dir`)»). Con un
nivel de 1 a 4 escribe después el `model:` y el `effort:` de seis agentes. Ver «Niveles» (qué se
acepta, qué avisos salen y qué falta).

Después, las instrucciones globales del usuario (`~/.claude/CLAUDE.md`) deben apuntar
a las reglas. Las reglas de `~/.claude/rules/` se cargan en todos los proyectos. Ejemplo
de fragmento:

```markdown
## Ejecución de planes

Delega según el tamaño de la tarea con los agentes globales descritos en
`~/.claude/rules/agentes.md`.
```

Las sesiones que ya estaban abiertas al instalar no ven los agentes nuevos: reinícialas.

### Dos copias, sin sincronización automática

Editar los archivos vivos de `~/.claude/` no actualiza este repositorio, y editar el
repositorio no actualiza `~/.claude/`. Repositorio -> `~/.claude` lo hace `install.ps1`
cuando lo ejecutas; `~/.claude` -> repositorio es manual, como sigue. El manifiesto detecta
deriva, corrupción y ediciones sin regenerar; no autentica el origen. Haz respaldo del
destino antes de sobrescribir.

`~/.claude` -> repositorio: copia sólo los archivos de SyncLayer, nunca con comodines.
`~/.claude/agents/`, `hooks/` y `docs/` contienen archivos que no son de SyncLayer
(por ejemplo `hooks/caveman-statusline.ps1`); este repositorio es público y no deben
entrar. Desde la raíz del repositorio:

```powershell
foreach ($f in (git ls-files agents rules hooks docs/agentes.md)) {
    Copy-Item "$HOME\.claude\$f" ".\$f" -Force
}
git status   # revisa el diff antes de commitear
```

Tras copiar un archivo gestionado al repositorio, regenera el manifiesto (ver
«Mantenimiento»). Ojo con `tests/`, `tools/` y `install.ps1`: sólo existen en el repositorio.

Con alias (o con un nivel distinto de 5) los archivos de `~/.claude` no son los del repositorio: el
agente renombrado vive en `agents/<alias>.md`, que `git ls-files` no lista, y las reglas y la guía llevan
los alias. Esta copia inversa no vale para un agente, las reglas ni la guía: el cambio se hace en el
repositorio y se reinstala.

## Uso

- **Automático.** Claude delega según el tamaño de la tarea, con las reglas de
  `rules/agentes.md`. Las tareas triviales no usan agentes.
- **Por nombre.** «Usa a sindri para…», o `@agent-sindri` en el prompt.
- **Listar.** `/agents` dentro de Claude Code muestra los agentes registrados.
- **Diagnóstico.** `claude --debug` muestra campos de frontmatter no reconocidos.

### Flujos por tamaño

| Tamaño | Flujo |
|---|---|
| Trivial | Sesión principal, sin agentes |
| Mediana | `heimdall` (si el área es desconocida) -> `sindri` -> `salomon` |
| Grande | `heimdall` y `hermes` (si hace falta) -> `atlas` -> aprobación del usuario -> por task: `sindri` -> `salomon` -> al final: `anubis` -> `hector` (si aplica) -> `shakespeare` -> `salomon` sobre el cambio completo |
| Bug sin causa clara | `sherlock` -> `sindri` -> `anubis` |

Resumen de las reglas (detalle en [`rules/agentes.md`](rules/agentes.md)):

- En paralelo sólo corren agentes que no escriben (`heimdall`, `hermes`, `salomon`, `hector`).
- Un solo agente que escribe (`sindri`, `anubis`, `shakespeare`) a la vez por checkout.
- Precedencia ante conflictos: `hector` > `anubis` > `salomon` > plan de `atlas` > `sindri`.
- Una tarea está terminada cuando las pruebas relevantes se corrieron y pasaron, los
  criterios de aceptación están verificados, no quedan hallazgos Critical ni Important
  sin resolver y la documentación está al día.

## Catálogo

| Agente | Rol | Por qué ese nombre | Modelo | Herramientas |
|---|---|---|---|---|
| `heimdall` | Analista de proyecto, sólo lectura | Dios nórdico que vigila el puente Bifröst y lo ve todo desde su puesto: este agente recorre el repositorio y reporta lo que ve, sin tocar nada. | `haiku` | Read, Grep, Glob |
| `hermes` | Investigación en fuentes oficiales | Mensajero de los dioses griegos: va a buscar información fuera y la trae de vuelta. Este agente consulta la documentación oficial y devuelve los hechos con su fuente. | `sonnet` | WebSearch, WebFetch, Read, Grep, Glob |
| `atlas` | Planificador y arquitecto (con encargo expreso también escribe `docs/product/PRD.md` y tarjetas nuevas; su guarda `planner` sólo deja escribir archivos `.md` bajo el proyecto, y `product.json` no es `.md`, así que la guarda lo bloquea; que escriba sólo el PRD y las tarjetas nuevas, y no otro `.md`, sigue siendo una instrucción de su prompt, no un control: `sl_cli` valida tarjetas y estado al leerlos, pero no detecta un `product.json` válido escrito por otro) | Titán que sostiene el cielo sobre sus hombros: el plan que escribe sostiene el resto del trabajo. Es el único nombre que no cambió. | `claude-fable-5-2` | Read, Grep, Glob, Write |
| `sindri` | Desarrollador | Enano herrero de la mitología nórdica, artesano de objetos famosos: este agente fabrica el código, una unidad de trabajo por vez. | `sonnet` | Read, Edit, Write, Grep, Glob, Bash |
| `anubis` | QA | Dios egipcio que pesaba el corazón del difunto contra una pluma para juzgarlo: este agente pesa la implementación contra los requisitos y las pruebas. | `sonnet` | Read, Grep, Glob, Bash, Edit, Write |
| `salomon` | Code review independiente | Rey de la tradición bíblica, famoso por juzgar con sabiduría e imparcialidad: este agente revisa el diff sin haber participado en escribirlo. | `opus` | Read, Grep, Glob, Bash |
| `hector` | Seguridad | Príncipe troyano que defendía las murallas de su ciudad: este agente defiende el cambio frente a fallos de seguridad. | `opus` | Read, Grep, Glob, Bash |
| `sherlock` | Causa raíz | El detective de Conan Doyle, que parte de la evidencia y no de la corazonada: este agente busca la causa de un fallo con evidencia. | `opus` | Read, Grep, Glob, Bash |
| `shakespeare` | Documentación (guarda `docs`: sólo `.md` del proyecto; heurística, no un sandbox) | El dramaturgo inglés, maestro de la palabra escrita: este agente deja la documentación del proyecto al día. | `sonnet` | Read, Grep, Glob, Edit, Write |

Los nombres son mnemotécnicos: cada uno evoca la función del agente y no cambia lo que el agente hace. Se
escriben sin tilde porque son identificadores de archivo, y los alias permiten cambiarlos (ver «Alias»).

Esta tabla es la del nivel 5, el repositorio tal cual. Con un nivel de 1 a 4 el instalador escribe la celda de modelo
de los seis agentes que el nivel ajusta en los catálogos de `rules/agentes.md` y `docs/agentes.md` (ver «Niveles»).

Los alias (`haiku`, `sonnet`, `opus`) los resuelve Claude Code a la versión vigente de
cada familia. `atlas` va fijado al ID `claude-fable-5-2` porque, con Claude Code
2.1.310, el alias `fable` resolvía a Fable 5.1. Esa versión del CLI muestra un aviso
`unrecognized_model` para el ID fijado, pero la API lo acepta y la sesión corrió con
ese modelo.

Ningún agente tiene acceso a conectores MCP: la lista `tools` de cada uno es explícita.

## Hook de seguridad: `hooks/agent_guard.py`

Guarda `PreToolUse` enlazada desde el frontmatter (`hooks:`) de seis agentes:

| Agente | Matcher | Comando |
|---|---|---|
| `anubis` | `Write\|Edit\|NotebookEdit\|Bash` | `python "$HOME/.claude/hooks/agent_guard.py" tests-only` |
| `salomon`, `hector`, `sherlock` | `Bash` | `python "$HOME/.claude/hooks/agent_guard.py" readonly --allow-temp` |
| `atlas` | `Write\|Edit\|NotebookEdit\|MultiEdit` | `python "$HOME/.claude/hooks/agent_guard.py" planner` |
| `shakespeare` | `Write\|Edit\|NotebookEdit\|MultiEdit` | `python "$HOME/.claude/hooks/agent_guard.py" docs` |

Contrato: lee un JSON por stdin (`tool_name`, `tool_input`, `cwd`). Sale con 0 para
permitir y con 2 para bloquear; en ese caso escribe el motivo, en español, por stderr.
Falla cerrado: entrada inválida, modo desconocido, cualquier error interno y comandos
de más de 100 000 caracteres terminan en bloqueo.

- `tests-only`: `Write`, `Edit` y `NotebookEdit` sólo pasan sobre artefactos de pruebas
  (carpetas de pruebas, `test_*.py`, `*.test.*`, `*.spec.*`, `conftest.py`, etc.). Las
  carpetas se evalúan sobre la ruta relativa al `cwd` del payload; una ruta absoluta
  fuera de `cwd` (o sin `cwd`) sólo vale si es temporal. Quedan excluidas `.git`,
  `.github`, `.claude`, `.vscode`, `.idea`, `.husky`, `.venv`, `venv`, `site-packages`
  y `node_modules`.
  Para `Bash`, `tests-only` es **estricto**: sólo acepta comandos simples. Rechaza
  `$`, backticks, `\` (salvo `\;`), paréntesis, llaves (salvo `{}`), `[[`, heredocs,
  comandos de varias líneas, globs con corchetes, comentarios y caracteres de control,
  porque el parser no puede emularlos con certeza. Escribir sólo se permite hacia rutas
  de pruebas bajo `cwd` o temporales. Un `cd` anula las rutas relativas. Escribe un
  comando simple por llamada, con rutas literales y `/` como separador.
- `readonly`: bloquea git que modifica, comandos que modifican archivos, editores
  in situ, instalación de paquetes y redirección de salida a archivos.
  `--allow-temp` permite escribir sólo bajo directorios temporales.

### Modos `planner` y `docs`

`planner` (el cuarto modo) y `docs` (el quinto) son las guardas de escritura de los agentes de planes y de
documentación y comparten el mismo motor. `planner` está cableado en el agente de planes (`atlas`) y `docs` en el
agente de documentación (`shakespeare`), ambos desde la tarjeta c06. Antes de c06 `planner` existía y estaba
probado, pero no estaba cableado en ningún agente y la restricción de los dos agentes era sólo texto de su prompt.
Sólo miran `Write`, `Edit`, `NotebookEdit` y `MultiEdit` (otras herramientas pasan; `Bash` no se mira). Es una
lista negra más una lista blanca mínima, y es una heurística, no un sandbox:

- Sólo escribe bajo el `cwd` del payload, y el último segmento de la ruta debe ser un archivo `.md`.
- Bloquea los segmentos `.git`, `.claude`, `.githooks`, `.husky`, `.github`, `.cursor`, `.idea`, `.vscode`,
  `.venv`, `venv`, `node_modules`, `site-packages`, `commands_src` y `.synclayer` (los traspasos que leen
  `/sl-handoff resume` y `/sl-clear resume`) en cualquier nivel, y las carpetas de
  instrucciones de otras herramientas de IA (`.windsurf`, `.clinerules`, `.roo`, `.continue`, `.kiro`, `.gemini`,
  `.codex`, `.junie`, `.amazonq`, `.augment`, `.trae`, `.opencode`, `.agent`, `.claude-plugin`, `.agents`, `.idx`,
  `.zed`), sin distinguir mayúsculas.
- `agents`, `rules`, `skills` y `commands` sólo como PRIMER segmento bajo el `cwd` (un `docs/agents/x.md` pasa).
- Bloquea los archivos `.gitattributes`, `.gitmodules`, `.lfsconfig`, `.envrc`, `claude.local.md`, `skill.md`,
  `agents.md`, `gemini.md`, `agents.override.md`, `agent.md`, `crush.md`, `crush.local.md` y `qwen.md`.
  `planner` bloquea además `claude.md`; `docs` permite sólo el `CLAUDE.md` de la RAÍZ del `cwd` y un
  `docs/CLAUDE.md` sigue bloqueado.
- Bloquea `..`, `:` salvo el de la unidad, `~` (nombres cortos 8.3), los caracteres prohibidos de Windows
  y de control, los nombres de dispositivo de Windows, TODO carácter no ASCII, espacios al borde de la ruta
  y las formas `/c/` o `/mnt/c/` que no coinciden con la del `cwd`.
- Un `cwd` inválido bloquea todo: ausente, relativo, UNC, raíz de unidad, `C:proj`, con un segmento
  protegido o igual a `.` o `..`, o igual a la carpeta personal (`HOME`/`USERPROFILE`) o que la contiene. Un
  `cwd` cuyo último segmento sea `agents`, `rules`, `skills` o `commands` bloquea todo.
- No fija la carpeta de planes, pero la lista negra la afecta: una `plans_dir` cuyo primer segmento sea `agents`,
  `rules`, `skills` o `commands`, o que pase por una carpeta bloqueada (por ejemplo `node_modules` o
  `commands_src`), deja al agente de planes sin poder escribir sus planes.
- Con un `cwd` padre de varios repositorios, `docs` permite el `CLAUDE.md` de esa carpeta (es la «raíz» del
  `cwd`), que Claude Code hereda en los proyectos hijos.

Mismo contrato que los otros modos (0 permite, 2 bloquea con el motivo por stderr, falla cerrado, tiempo
acotado). Los límites de los dos modos están en «Límites».

### Modo `bounded-waits` y aviso de procesos huérfanos

`bounded-waits` no va en el frontmatter de ningún agente: es una guarda opcional, que NO está
activa hasta que la cablees a mano en `~/.claude/settings.json`. Sólo mira llamadas `Bash`
(la herramienta PowerShell no está cubierta) y bloquea un comando con un bucle de espera sin
tope: `until` o `while` junto con `sleep`/`Start-Sleep`, o un bucle infinito (`while true`,
`while :`, `for ((;;))`, `while ($true)`). Pasa si el mismo comando trae un tope duro:

- un `timeout N` con N mayor que 0, en posición de comando (al inicio o tras `;`, `&`, `|`,
  `(` o un salto de línea, no tras `--`), que envuelva el bucle: un `timeout` sobre un comando
  anterior (`timeout 10 curl x; until ...`) no cuenta; o
- un contador acotado DENTRO del bucle, sobre la MISMA variable: una comparación con un número
  (`$v -lt N`, `$v -le N`, `v<N`) más un incremento visible de esa variable (`v++`, `v+=1`,
  `v=$((v+1))`); o una cuenta atrás (`$v -gt N`, `v>N`) con `v--` o `v=$((v-1))`. La
  comparación sola no basta (`while [ $(wc -l < f) -lt 100 ]; do sleep 5; done` se bloquea), ni
  tampoco una variable distinta (`while [ $a -lt 5 ]; do sleep 1; b=$((b+1)); done`).

Un `sleep` suelto, un `while read` sin `sleep` y un `echo`/`printf`/`grep`/`rg` que sólo cita
la palabra pasan, salvo que el argumento lleve `$(` o un backtick, que siga un `| bash`, `| sh`
o `| zsh`, o que vaya tras `eval` o `watch` (eso se ejecuta). Ojo: un `sleep` FUERA del bucle
activa la regla para todo `while`/`until` del comando (`sleep 1 && while read l; do ...; done`
se bloquea). Un `timeout` solo cuenta si su duración está entre 0 y 7 días y si ninguna comilla
sin cerrar, `)`, backtick, `$(`, `<(` ni `#` lo corta antes del bucle. El motivo,
por stderr, pide usar `run_in_background` y esperar la notificación de fin, o envolver el
comando en `timeout N`. Mismo contrato que los otros modos (0 permite, 2 bloquea, falla
cerrado). **Antes de cablearlo, en este orden:** 1) reinstala el hook en `~/.claude/hooks/` con
`install.ps1` (ensayo con `-DryRun` primero); 2) comprueba el modo con el comando de prueba
manual de `CLAUDE.md` pasando `bounded-waits` (un payload JSON por stdin: un `until ... sleep`
debe dar exit 2 y un `sleep 2` exit 0); 3) sólo entonces edita `settings.json`. Con el hook
viejo el modo es desconocido y la guarda bloquea TODA llamada Bash (falla cerrado). El
fragmento lleva un `timeout` corto del hook (10 s) y conviene medir siempre el modo con una
entrada grande antes de dejarlo activo: una guarda que se cuelga deja pasar la llamada (falla
abierto). Fragmento para `~/.claude/settings.json` (fusiónalo con lo que ya tengas en `hooks`;
sustituye `<ruta-al-clon>`):

```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "Bash",
        "hooks": [
          { "type": "command", "command": "python -I -B \"$HOME/.claude/hooks/agent_guard.py\" bounded-waits", "timeout": 10 }
        ]
      }
    ],
    "SessionStart": [
      {
        "hooks": [
          { "type": "command", "command": "python -I -B \"<ruta-al-clon>/tools/orphan_check.py\"", "timeout": 60 }
        ]
      }
    ]
  }
}
```

`tools/orphan_check.py` se ejecuta desde el clon: no se instala y no tiene la integridad del
manifiesto, por eso se invoca con `-I`. Lista los procesos cuya línea de comandos combina
`until`/`while` con `sleep` y llevan vivos más de `--min-age` minutos (60 por defecto), e
imprime por stdout un aviso por proceso con PID, edad y nombre del ejecutable. No imprime la
línea de comandos, que puede traer secretos; con `--show-cmdline` la imprime por stderr,
truncada a 80 caracteres y sin caracteres de control. Nunca mata nada y sale siempre con 0,
también ante un error o un argumento inválido. En Windows lista con Windows PowerShell
(`Get-CimInstance Win32_Process`, ruta fija bajo System32, con `SystemRoot` validado como en la
UI local; si no es válido o el archivo falta, no lista nada) y no filtra por dueño: mira los
procesos de todos los usuarios, y por eso sólo muestra PID, edad y ejecutable. En POSIX usa
`/bin/ps` (o `/usr/bin/ps`, nunca por `PATH`) con `-u <uid propio>`; esa rama está sin
verificar.

Límites de ambas piezas (heurísticas de texto, no un sandbox):

- Falsos negativos: `python -c`, `bash -c` armado con variables, un alias o un script aparte;
  `/usr/bin/sleep` (con ruta); `time until ...`; `until false` o cualquier bucle sin `sleep`
  que no sea uno de los infinitos listados; variaciones como `read -t` o `inotifywait`; y la
  herramienta PowerShell, que no se mira.
- Falsos positivos: una comilla con la palabra `until` en un comando que no es `echo`/`grep`
  (`git commit -m "until ready"; sleep 1` se bloquea); un contador sin literal numérico
  (`while [ $SECONDS -lt $end ]` se bloquea); `-LT` en mayúsculas (la comparación se busca en
  minúsculas); y, en el aviso de huérfanos, un `while` con `sleep` legítimo y viejo.
- `orphan_check.py` corre desde el clon, sin la integridad del manifiesto: cambiar de rama o
  editar el clon cambia lo que corre el hook de `SessionStart` (de ahí el `-I`, que sólo evita
  el entorno de Python, no el contenido del archivo). En Windows no filtra por dueño: ve los
  procesos de todos los usuarios.
- La guarda sólo mira llamadas `Bash`: un `Monitor` con un bucle `until`, y cualquier otra
  herramienta, no pasan por ella; la regla de «Tareas en segundo plano» de las guías es sólo
  texto para esos casos.
- Si `python` no resuelve en el shell del hook, la llamada pasa (ver Límites).

### Límites

Es una heurística contra escrituras accidentales, **no un sandbox**.

- **Los modos `planner` y `docs` son una heurística de texto, no un sandbox.** No resuelven enlaces ni junctions ni
  un `.git` que sea archivo-puntero. El `cwd` real del payload de un subagente está sin verificar (G1): si fuese una
  subcarpeta o una carpeta padre del repositorio, las carpetas `agents`, `rules`, `skills` y `commands` sólo se
  bloquean como primer segmento bajo ese `cwd` y la protección de las carpetas raíz se debilita. Un repositorio
  clonado en una carpeta llamada `agents`, `rules`, `skills` o `commands` deja sin poder escribir a ninguno de los dos
  agentes. Con un proyecto bajo una ruta con un carácter no ASCII (por ejemplo, una tilde), o con un `cwd` igual a `HOME`, los
  dos agentes no pueden escribir nada y lo escribe la sesión principal; hay falsos positivos con `~`, `..` y rutas no ASCII, y
  `HOME` se compara por texto. El `CLAUDE.md` de la raíz está permitido en `docs`, y es un archivo de instrucciones: sus imports `@` y el
  markdown ejecutable (por ejemplo `doctests`) son un vector indirecto que la guarda no ve. Con un `cwd` padre de
  varios repositorios, `docs` permite el `CLAUDE.md` de esa carpeta, que Claude Code hereda en los proyectos hijos. La lista de herramientas
  de IA no es exhaustiva (faltan, POSIBLES y sin verificar: `.openhands`, `.kilocode`, `.aiassistant`, `.tabnine`,
  `.factory`, `WARP.md`). Si `python` no está en el `PATH` del shell que lanza el hook, la guarda falla abierta. Un
  hook instalado anterior no conoce `docs` y bloquea toda escritura del agente de documentación hasta reinstalar con
  `install.ps1`; `sl_cli status` ya lista a los tres agentes con guarda ("Agente con guarda (...)") antes de
  reinstalar, porque lee el clon. Que el agente de planes escriba sólo el PRD y las tarjetas nuevas, o el de
  documentación sólo `HISTORY.md` en modo release, sigue siendo texto de su prompt y no un control. El efecto de las
  dos guardas en Claude Code real está sin verificar (G1).
- **`anubis` tiene guarda en `Bash` desde el modo estricto de `tests-only`, pero sigue
  siendo una lista negra.** Escribe en rutas de pruebas y bloquea los escritores
  habituales, no todos. Sin sandbox, un runner de pruebas ejecuta código del repositorio
  y puede escribir donde quiera. «Sólo escribe tests» es heurístico.
- `salomon`, `hector` y `sherlock` no son de solo lectura real: deben correr tests y
  builds, y eso ejecuta código arbitrario. Tampoco hay restricción de lectura (`.env`)
  ni de red (`curl -d @archivo URL`).
- El modo `readonly` es una lista negra con parser parcial de shell, no estricto. Pasan,
  entre otros, comandos que ejecutan o escriben por vías no listadas: `python script.py`,
  `$(echo rm) x`, `c=rm; $c x`, `busybox rm`, `awk '{print > "f"}'`,
  `GIT_EXTERNAL_DIFF=... git diff`, `docker run`, `ssh`, `iex`, `sqlite3`/`psql`/`mysql`
  con `DROP`.
- Huecos confirmados en la revisión final y no corregidos (`tests-only` y `readonly`):
  `tar` con `--checkpoint-action`/`--remove-files`/`--index-file`, `openssl rand -out` y
  `openssl base64 -d -out`, `xxd --revert`, `vim -c`/`+cmd`, `sed -f script` (el comando
  `e`), `cp` con `nullglob` y varios orígenes, variables que cambian la configuración de
  git (`HOME`, `XDG_CONFIG_HOME`), `export` sin `=`, `PS4` y `let`/`printf -v` con
  sustituciones en comillas simples, y los puntos y espacios finales de nombres de
  carpeta en Windows (`.claude./`).
- Brechas conocidas y aceptadas: `python -c`, `node -e`, `bash -c`, `eval`, `xargs rm`,
  `cmd /c`, `python -m venv`. Tampoco cubre `wget -o`/`-a` ni `curl -D`/`-c`/`--trace`.
- Si `python` no está en el PATH del shell que lanza el hook, el shell sale con 127 y
  Claude Code deja pasar la llamada (falla abierto). Lo mismo si `python` resuelve al
  alias de la Microsoft Store (`...\WindowsApps\python.exe`). Comprueba antes de
  confiar en la guarda:

  ```powershell
  Get-Command python -All | Select-Object Source   # el primero debe ser un Python real
  python -B -c "import sys; print(sys.version)"     # debe imprimir la versión, no un aviso
  ```
- Los hooks del frontmatter de agentes de usuario corren sin el diálogo de confianza
  del espacio de trabajo.

## Límites del instalador

Riesgos residuales conocidos, verificados en revisión de seguridad y de código.

**Integridad, no autenticidad**

- El manifiesto vive en el mismo repositorio que los archivos: da integridad, no
  autenticidad. Un clon o un PR malicioso con el manifiesto regenerado instala, sin aviso,
  una `agent_guard.py` debilitada o agentes sin `hooks:`. Instala sólo desde un clon cuyo
  commit hayas revisado (`git log -p -- hooks/ agents/`).
- Un exit 2 se resuelve revisando `git status` y `git diff` y restaurando el archivo.
  Regenerar el manifiesto es cosa de los mantenedores, no de quien instala.
- La lista permitida acepta cualquier `agents/<nombre>.md`; qué archivos se instalan lo fija
  el manifiesto del repositorio.

**Códigos de salida por fase**

- Un punto de reanálisis o un bloqueo detectados antes de escribir en el destino dan exit 1.
  Los detectados durante o después de escribir (copia, verificación, estado) dan exit 4.

**Enlaces y rutas**

- La carrera con enlaces no se cierra: si un enlace aparece mientras se escribe, un archivo
  puede quedar escrito fuera de `-Target`. Se informa con exit 4 y nunca se borra.
- Un `-Target` que es enlace simbólico o junction se rechaza (exit 1). Un `~/.claude` que es
  un enlace a un repositorio de dotfiles se rechaza igual: pasa `-Target` con la ruta real.
  Con ese `-Target` el instalador avisa de que no es `~/.claude`, aunque resuelva al mismo sitio.
- No se comprueban los ancestros de `-Target` ni de `-BackupDir`. Un `-BackupDir` con punto
  final, con nombre 8.3 o con un enlace en un ancestro puede caer dentro de `-Target`.

**Permisos**

- El aviso de ACE sólo cubre entradas explícitas, no heredadas, sobre `agent_guard.py`. No
  cubre ACE heredadas, la ACL de la carpeta ni el propietario.
- `File.Replace` conserva el ACL del destino: reinstalar no repara permisos alterados.

**Respaldo**

- Queda una ventana mínima al crear la carpeta de respaldo (no existe un `mkdir` exclusivo
  sin P/Invoke), y el nombre por defecto es predecible (resolución de un segundo).
  `-BackupDir` debe ser una carpeta nueva y no estar dentro de `-Target`; si hay algo que
  respaldar y ya existe, el instalador sale con 1.
- Tras un exit 4 con respaldo creado, repetir con el mismo `-BackupDir` explícito da exit 1
  si vuelve a haber algo que respaldar: usa otro `-BackupDir` o ninguno.

**Fallos al escribir**

- Si `ReplaceFile` falla con HResult 1177, el temporal `.synclayer-*.tmp` se conserva (es la
  única copia nueva) y hay que moverlo a mano; el mensaje da su ruta.
- Los `HUERFANO` nunca se borran: un agente retirado del repositorio sigue activo hasta que
  lo borres a mano.

**Estado y avisos**

- Un estado bloqueado o ilegible se trata como ausente. Con el estado bloqueado y archivos a
  actualizar, sale primero exit 3 pidiendo `-Force`, y con `-Force` sale exit 1 «bloqueado».
  Es un comportamiento conocido, pendiente de pulir.
- Los avisos de `HOME`, de ACE y de `-Target` sólo salen en ejecución real, no en `-DryRun`.
- El instalador avisa si la variable de entorno `HOME` difiere de `$HOME` de PowerShell: los
  `hooks:` de los agentes usan `$HOME` del shell que los lanza.

**Configuración y niveles**

- Windows PowerShell 5.1 acepta más que JSON estricto al leer `synclayer-config.json`: comillas
  simples, claves sin comillas, `+3` y `03` pasan. No lo trates como un validador de JSON.
- Con una clave `level` repetida gana la última.
- Con una clave `plans_dir` repetida gana la última, sin aviso (medido en 5.1). `__type` en cualquier parte
  del archivo da `clave desconocida: __type`, también dentro de un valor: por eso `docs/a__type` se rechaza
  como carpeta de planes.
- Carpeta de planes (`plans_dir`): el reemplazo es textual y sólo en los tres textos gestionados. No mueve ni
  crea carpetas, ni toca planes ya escritos ni el `CLAUDE.md` del usuario; un `CLAUDE.md` de proyecto que nombre
  otra carpeta manda en ese proyecto.
- La carpeta es por `-Target`. Con carpeta efectiva la copia inversa `~/.claude` a repo no vale (los textos ya
  no son los del repositorio). Los bytes con carpeta no los cubre el hash del manifiesto: se verifican contra lo
  esperado.
- No hay «carpeta anterior» en la salida: el estado no guarda la carpeta.
- Con carpeta efectiva, un defecto del origen (un agente sin cierre de frontmatter o el literal dentro del
  frontmatter) da exit 1, también con `-DryRun`; sin carpeta efectiva no.
- El valor de la carpeta es texto de un alfabeto cerrado (`a-z0-9_/-`) que no sale del code span; puede formar
  palabras unidas por guiones. Quien puede editar la configuración ya puede editar los agentes. Que `atlas`
  use la carpeta en un Claude Code real no está verificado.
- Entre la comprobación de enlaces y la apertura del archivo queda una carrera residual; para
  aprovecharla hay que poder escribir en `-Target`.
- Los mensajes de error nombran las claves con `Format-Safe`, que no escapa la barra invertida.
- La configuración vive en cada `-Target`: no hay una configuración global compartida entre destinos. El
  nivel por proyecto (`-Project`) tiene su propio archivo en `<proyecto>/.claude/` (ver «Nivel por proyecto»).
  Un `-Target` temporal de pruebas no hereda la de `~/.claude`.
- Los avisos de entorno sólo miran el ámbito `Process` del instalador, no el bloque `env` de
  `settings.json` ni otro shell; una variable de sólo espacios avisa y `CLAUDE_CODE_SUBAGENT_MODEL_FORCE=0`
  también avisa (si Claude Code la trata como inactiva, no está verificado). Ver «Niveles».
- Un estado de esquema 1 (el de la Fase 1) se migra a esquema 2 al reinstalar y el viejo va al
  respaldo: esa primera reinstalación crea una carpeta de respaldo aunque todos los archivos salgan
  `IGUAL`.
- Un instalador anterior no sabe leer un estado de esquema 2: lo trata como ausente, así que sus
  archivos salen `MODIFICADO` (exit 3) y nunca se sobrescriben sin `-Force`.
- La frase final del exit 3 («Si cambiaste model: o effort: a mano, usa synclayer-config.json.») se
  añade siempre que hay exit 3, también cuando el único `MODIFICADO` no tiene `model:` (por ejemplo,
  el hook) o cuando se perdió el estado y el destino trae los bytes del repositorio: en esos casos
  el arreglo es `-Force`, no la configuración.
- Tras un fallo parcial (exit 1 o 4 a mitad de la copia) el estado no se reescribe y queda desfasado
  respecto de lo copiado. Si entonces cambias de nivel, los archivos ya copiados salen `MODIFICADO`
  (exit 3; nada se sobrescribe sin `-Force`). Repite antes la instalación con el mismo nivel: da
  `IGUAL` o `ACTUALIZAR` y reescribe el estado. Restaurar a mano un estado viejo desde un respaldo
  tiene el mismo efecto.
- Quien puede escribir el estado puede forjar `written` y convertir una edición a mano en
  `ACTUALIZAR` (con respaldo): se acepta por el modelo de amenazas (integridad, no autenticidad).
- Con alias, ese mismo límite cubre el campo `dest` del estado: quien puede escribir en el destino puede
  fabricar una entrada de estado para que un archivo propio salga `ACTUALIZAR` (con respaldo) en lugar de
  `MODIFICADO`. Quien escribe el estado ya escribe el destino, así que no gana nada nuevo.
- Límite aceptado (sólo de UX): con alias, el exit 3 remite también a la copia inversa de este README
  («Dos copias»), que con alias no vale.
- Los bytes que se escriben con un nivel de 1 a 4 (el frontmatter renderizado) no los cubre el hash
  del manifiesto: parten de bytes verificados contra él, pero `install.ps1`, que los transforma, no
  está en el manifiesto. Lo escrito se verifica contra lo esperado para el nivel, no contra el
  manifiesto.
- El renderizado trabaja por líneas y rechaza (exit 1 antes de escribir, también con `-DryRun`) lo que
  no entiende: frontmatter sin cierre, `model:` ausente o duplicado, `effort:` duplicado, BOM, línea
  inicial en blanco, retorno de carro suelto o tabulador, `model:` que no es un escalar simple
  (comentario, comillas, ancla, bloque, lista, continuación), `effort:` con comentario o continuación,
  `---` con espacios finales o una línea `...`, o una autocomprobación estructural que falla. En las
  líneas del frontmatter exige sólo caracteres ASCII imprimibles, que cada línea sin sangría tenga la
  forma `clave: valor` y que ningún valor empiece por un indicador YAML (comillas, corchetes, llaves,
  `|`, `>`, `&`, asterisco, `!`, `%`, `@` o acento grave). También rechaza cualquier línea con sangría
  anterior a la línea `model:` o a un `effort:` existente; las líneas con sangría posteriores, como
  el bloque `hooks:` de `anubis`, siguen permitidas. El mismo defecto no detiene el nivel 5 ni a
  un agente fijo.
- Un estado de esquema 2 forjado con un `level` distinto puede mostrar un `Nivel anterior:` que no
  corresponde al disco. Es sólo informativo, y forjarlo exige poder escribir en `-Target`. Una clave
  `__type` en el estado se trata como ausente (como en la configuración).
- El efecto real de `effort:` en Claude Code, y el de un valor que el modelo no soporta, no están
  verificados en una máquina real: sólo los respalda la documentación (la compuerta G1 no se corrió).
- Según la documentación, un nivel de esfuerzo que el modelo no soporta baja al más alto soportado
  igual o inferior, sin un aviso documentado.
- Un `model:` o un `effort:` inválido tiene un comportamiento no documentado en Claude Code; por eso
  el instalador sólo escribe valores de lista cerrada (alias `opus`, `sonnet`, `haiku` y los cinco
  esfuerzos oficiales).

**Alias**

- **Reemplazo textual, no semántico.** En `rules/agentes.md` y `docs/agentes.md` una palabra igual a un
  rol (en sus tres formas) se reemplaza donde esté: también dentro de código en línea, de un bloque
  cercado o de un enlace. Una prueba de inventario (`tests/test_aliases.py`) falla si aparece una forma
  nueva, y el texto nuevo de la guía usa `<rol>` y `<alias>` en lugar de un nombre de rol.
- **Límites del límite de palabra.** `×` y `÷` cuentan como letra: un rol pegado a ellos no se
  reemplaza. Las letras de fuera de U+00C0 a U+00FF (`ő`, griego, cirílico) y las marcas combinantes
  (texto en NFD) son límite: un rol pegado a ellas sí se reemplazaría. Otras grafías (`hErmes`) no se
  tocan. Hoy los once textos no tienen ninguna de esas formas y una prueba lo vigila.
- **La lista de nombres reservados es cerrada** (nueve) y puede quedarse atrás frente a integrados nuevos
  de Claude Code: comprueba con `/agents` que el nombre no exista antes de elegir un alias.
  `output-style-setup` se reserva por prudencia, sin haber verificado que exista o haya existido.
- **Un agente propio con el mismo `name:` que un alias.** Si otro archivo tuyo de `<Target>/agents/`
  (con otro nombre de archivo) declara `name: <alias>`, el instalador no lo ve ni avisa (V8 sólo ve las
  rutas del manifiesto). No está documentado cuál de los dos gana; si ganara el tuyo, el rol renombrado
  podría quedar sin su guarda (`hooks:`) sin ningún aviso. Sin verificar en Claude Code real (caso P10 de
  G1: dos archivos del mismo ámbito con el mismo `name:`). Si hay un `agents/<alias>.md` tuyo, en cambio, sale
  `MODIFICADO`.
- **Colisiones que el instalador no ve.** Un agente de proyecto, de `--agents` o gestionado con el mismo
  nombre que el alias gana por prioridad; un `.claude/agents/<rol>.md` de proyecto deja de reemplazar al
  global renombrado. Las referencias por nombre que escribas tú (`Agent(<nombre>)` en `tools:`,
  `permissions.deny`, matchers de `SubagentStart` y `SubagentStop`, `--agent`, la clave `agent` de
  `settings.json`, y las instrucciones en texto libre que nombren un agente: un `CLAUDE.md` propio, la
  memoria, reglas) siguen apuntando al nombre anterior; el instalador no las toca. En un sistema de archivos que no distingue
  mayúsculas, un `agents/Amigo-QA.md` ajeno ocupa la ruta del alias y sale `MODIFICADO`. Un integrado de
  Claude Code que no esté en la lista de reservados no se rechaza y el agente con alias lo sobrescribiría.
- **Un agente nuevo del repositorio con el nombre de un alias ya instalado.** La configuración se
  rechaza (exit 1, V8) y, tras cambiar el alias, el estado se trata como ausente (el destino previo es
  ahora un archivo del manifiesto): lo que cambió sale `MODIFICADO` y hace falta `-Force`; el aviso lo
  dice. No se pierde nada (hay respaldo), pero no hay camino automático.
- **El estado admite un `dest` de 74 caracteres como mucho** (`agents/` + 64 + `.md`), atado por una
  prueba a la regex del alias. Un `dest` mayor, repetido, que salga de `agents/`, que coincida con el
  `path` de otra entrada o con una ruta del manifiesto invalida el estado: se trata como ausente, con aviso
  por `stderr`.
- **Laxitud heredada (Fases 1 y 3).** Varios campos del estado (`path`, `sha256`, `written`, `level`,
  `schema`, `algorithm`, `eol`) y del manifiesto (`schema`, `path`, `sha256`, `algorithm`) aceptan una
  lista de un elemento en lugar del valor (`Get-Prop` la desenrolla). No es un hueco conocido (el valor
  interno se valida igual y se lee siempre con la misma función), pero contradice «tipos estrictos»; `dest`
  sí es estricto. Se corregirá en una tarea aparte tras la Fase 4.
- Los bytes con alias no los cubre el hash del manifiesto (parten de bytes verificados contra él, pero
  `install.ps1`, que los transforma, no está en el manifiesto): lo escrito se verifica contra
  `lo esperado para el nivel N y los alias`.
- Un instalador anterior a la Fase 4 no sabe leer un estado de esquema 3: lo trata como ausente, así
  que sus archivos salen `MODIFICADO` (exit 3) y nunca se sobrescriben sin `-Force`.
- Un frontmatter que el instalador no entiende detiene la instalación con alias (exit 1 antes de
  escribir, también con `-DryRun`): exige exactamente una línea `name: <rol>`, una `description:` de una
  sola línea, sólo ASCII imprimible en todo el frontmatter, que la línea siguiente a `name:` y a
  `description:` sea `---` o una línea `clave:` (sin continuación), que el valor de `description:` no empiece
  por un indicador YAML, y que ninguna otra línea (`tools:`, `model:`,
  `hooks:` y su bloque...) nombre un rol con alias. La transformación recorre los nueve agentes aunque
  sólo uno tenga alias: un defecto en uno sin alias también detiene.
- Con una clave repetida dentro de `aliases` gana la última, sin aviso. `__type` en cualquier parte del
  archivo se rechaza (un alias que lo contenga da el mensaje de clave desconocida).
- Las comparaciones de claves, valores y rutas de los alias y del estado son ordinales: no dependen
  de la cultura ni ignoran las mayúsculas.
- Renombrar con sesiones abiertas no está documentado: reinicia las sesiones. El efecto de los alias
  en Claude Code real no se comprobó (G1/V1 del propietario pendiente).

**Nombres anteriores**

- El cambio de nombre de los agentes tiene sus propios límites (estado ausente, un agente propio con un nombre
  actual, V7, un alias que es el nombre anterior de otro rol): ver «Nombres anteriores».

**Comandos y lanzador** (más en «Límites de los comandos»)

- El puntero `synclayer-source.json` (en `<Target>`) no es un archivo gestionado ni va al manifiesto. Lleva la ruta local del
  clon, que incluye el nombre de usuario de tu cuenta: no lo versiones (por ejemplo, en un repositorio de dotfiles).
- El instalador ya no escribe un puntero que el lanzador rechazaría (Fase 11, decisión D37): rechaza el origen con exit 1,
  antes de escribir nada y también con `-DryRun`, con un mensaje fijo que no repite la ruta. Son dos funciones: `Get-SourceProblem`,
  pura sobre el texto de la ruta (controles, categorías Unicode Format, Cs sin pareja, Co, Cn, Zl y Zp, selectores de variante,
  U+034F, los veinte caracteres de formato de la lista explícita, `<>"|?*`, `:` tras la unidad, componentes que terminan en
  punto o espacio), y `Get-SourceDiskProblem`, que mira el disco (unidad que no es fija, y cualquier componente que sea un
  punto de reanálisis o no exista; si la consulta falla, rechaza). Regresión: quien instalaba desde un clon bajo una junction,
  bajo una carpeta de OneDrive con marcadores en la nube, en un disco extraíble o en un disco RAM ya no puede instalar desde ahí
  (antes los agentes se instalaban y sólo fallaban los comandos). Salida: correr `install.ps1` desde la ruta real del clon, en una
  unidad fija. El lanzador conserva sus dos mensajes y sigue validando el puntero al usarlo (un puntero escrito por un
  instalador anterior, o un clon que pasó a estar bajo un enlace después de instalar, sigue existiendo): el aviso de ese caso
  manda a mover el clon. Unidades de red mapeadas, `subst`, discos extraíbles y RAM reales, y carpetas de OneDrive con archivos
  a petición están sin verificar: las pruebas falsean el tipo de unidad.
- Límite del instalador frente al lanzador, categoría Cn (D38): el instalador clasifica los caracteres con las tablas de .NET
  Framework, más viejas que las de Python 3.12, así que puede rechazar un carácter que Python conoce como asignado (por ejemplo,
  una letra o un emoji de una versión reciente de Unicode): es más estricto en ese borde. Que el conjunto «no asignado» de .NET
  contenga al de Python sólo se comprueba sobre una muestra de puntos de código, no sobre todos: sin verificar.
- El clon entra en la base de confianza: los comandos ejecutan lo que haya en su árbol de trabajo, así que cambiar de rama
  en el clon cambia lo que hacen sin reinstalar. El instalador no comprueba el dueño ni la ACL de la carpeta del clon
  (sin verificar con `icacls`); ver «Límites de los comandos».
- Si `<Target>/skills`, una carpeta de `<Target>/skills/<nombre>` o `<Target>/synclayer` es un enlace o una junction (por
  ejemplo, `skills` enlazada a un repositorio de dotfiles), el instalador sale con exit 1 en el Paso 4, también con `-DryRun`,
  y no instala nada, agentes incluidos. Es una regresión para quien ya tenía los doce archivos de antes. Salida: cambiar el
  enlace por una carpeta real y enlazar sólo tus skills propias; no se recomienda seguir el enlace. El mensaje de reanálisis
  no nombra la causa (mejora pendiente, en el backlog).
- La carrera entre comprobar y crear carpetas, que ya existía con `agents/`, abarca ahora dos carpetas más, `<Target>/skills`
  y `<Target>/synclayer`: queda como carrera residual, y para aprovecharla hay que poder escribir en `-Target`.
- Los veintiocho nombres `sl-*` y `synclayer-*` quedan reservados (eran dieciséis nombres `sl-*` y `synclayer-*` hasta la Fase 12; `sl-prd` y `synclayer-prd` suman dos, `sl-backlog` y `synclayer-backlog`, otros dos, `sl-sprint` y `synclayer-sprint`, otros dos, `sl-release` y `synclayer-release`, otros dos, `sl-board` y `synclayer-board`, otros dos, y `sl-planner` y `synclayer-planner`, otros dos). Una skill propia con el mismo nombre se clasifica
  `MODIFICADO` y no se pisa sin `-Force` (con `-Force` se respalda y se pisa). El mensaje del exit 3 recomienda llevar el
  cambio al repositorio, pero para una skill propia la copia inversa no aplica: llevaría contenido personal a un repositorio
  público. Si la carpeta existe sin `SKILL.md`, se clasifica `NUEVO` y se escribe dentro de tu carpeta.
- Desinstalar es borrar a mano: el instalador nunca borra, así que quitar los archivos nuevos (29: las veintiocho skills y el
  lanzador), los doce de antes, el puntero y las carpetas es un paso manual. Una skill que una versión futura quite del
  repositorio queda huérfana.
- Un fallo a medias (exit 4) puede dejar skills sin lanzador o sin puntero; repite la instalación.
- Las skills llaman a `$HOME/.claude/synclayer/launcher.py` aunque `-Target` sea otro: no se transforman.
- El origen del puntero rechaza ZWNJ y ZWJ (categoría Unicode Format), aunque sirvan en nombres persas o índicos: una ruta
  del clon con ellos no es un origen válido (decisión de producto).

**No verificado**

- pwsh 7 (no está instalado en el equipo de pruebas), volúmenes de red y OneDrive, un enlace
  simbólico de archivo real creado con privilegio, la durabilidad ante un corte de energía y
  Windows 10 (nombres reservados).

## Niveles

Un nivel de 1 a 5 fija el `model:` y el `effort:` de seis agentes (`atlas`, `sindri`, `anubis`,
`shakespeare`, `hermes`, `heimdall`). El nivel 5 es el repositorio tal cual: quien no configura nada
instala los mismos archivos de siempre. `install.ps1` lleva la tabla de los niveles 1 a 4.
`salomon`, `hector` y `sherlock` quedan fijos en todos los niveles (`opus`, sin `effort:`, con su
hook). La tabla es un orden razonado, no una medición: no promete ahorro de tokens ni de costo.
«—» significa sin `effort:`. El catálogo de modelos de `rules/agentes.md` y `docs/agentes.md` sigue al nivel
de SyncLayer: con un nivel de 1 a 4 el instalador escribe en él el modelo de cada fila (ver más abajo).

> **Estado de la Fase 3: los niveles 1 a 4 se aplican; el efecto real en Claude Code no está
> verificado en una máquina real (G1).** El instalador escribe lo que dice la tabla, y eso está
> probado. Lo que Claude Code hace con `effort:` (y con un valor que el modelo no soporta) no está verificado:
> sólo se conoce por su documentación (la compuerta G1 no se corrió). Para comprobarlo (aún no verificado), sigue el
> procedimiento de G1 del plan
> ([`docs/plans/2026-11-20-fase3-esfuerzo-configurable.md`](docs/plans/2026-11-20-fase3-esfuerzo-configurable.md))
> y mira la ejecución del agente con `/tasks`. Los cambios de nivel y las ediciones a mano están en «Cambiar de nivel, ediciones a mano y `-Force`».

<!-- niveles:inicio -->
| Agente | Nivel 5 (repo) | Nivel 4 | Nivel 3 | Nivel 2 | Nivel 1 |
|---|---|---|---|---|---|
| `atlas` | `claude-fable-5-2`, — | `opus`, — | `opus`, `medium` | `sonnet`, `medium` | `sonnet`, `medium` |
| `sindri` | `sonnet`, — | `sonnet`, — | `sonnet`, — | `sonnet`, `medium` | `sonnet`, `low` |
| `anubis` | `sonnet`, — | `sonnet`, — | `sonnet`, — | `sonnet`, — | `sonnet`, `medium` |
| `shakespeare` | `sonnet`, — | `sonnet`, — | `sonnet`, `medium` | `sonnet`, `low` | `haiku`, `medium` |
| `hermes` | `sonnet`, — | `sonnet`, — | `sonnet`, — | `sonnet`, `medium` | `sonnet`, `low` |
| `heimdall` | `haiku`, — | `haiku`, — | `haiku`, — | `haiku`, — | `haiku`, — |
<!-- niveles:fin -->

### Elegir el nivel

El archivo es `<Target>/synclayer-config.json` (por defecto `~/.claude/synclayer-config.json`), junto
al estado del instalador. Es opcional: lo editas a mano, con la UI local o con `/sl-level` (ver «UI local» y «Comandos»); el instalador sólo lo lee, una vez, y
nunca lo crea, edita, respalda ni borra. El campo del nivel (la clave `aliases` está en «Alias»):

```json
{ "level": 5 }
```

1. Crea o edita el archivo (UTF-8, con o sin BOM; CRLF o LF).
2. Ensaya con `-DryRun`: lee y valida el archivo sin escribir nada. Para probar sin tocar
   `~/.claude`, pasa `-Target` a una carpeta temporal y crea el archivo allí.
3. Reinstala. Cambiar de nivel es editar el archivo y reinstalar. Con los archivos intactos, un
   cambio de nivel sale `ACTUALIZAR` (con respaldo) y reinstalar el mismo nivel sale `IGUAL`.

Reglas del archivo:

| Caso | Resultado |
|---|---|
| Sin archivo, o `{}` | Nivel 5 |
| `level` entero de 1 a 5 | Ese nivel. `"3"`, `3.0`, `true`, 0, 6 y los negativos dan exit 1 |
| Otra clave distinta de `level`, `aliases` y `plans_dir` (incluida `Level`, en mayúsculas, y `plansDir`, `Plans_dir` o `plans`) | Exit 1. El mensaje dice que el instalador puede ser anterior al archivo. Con `level` y `Level` a la vez, el error es `JSON invalido` |
| JSON roto, vacío, raíz que no es un objeto, más de 65 536 bytes | Exit 1 |
| Carpeta, enlace simbólico o junction con ese nombre, archivo bloqueado o ilegible | Exit 1: un nivel que no se puede leer no se sustituye en silencio por el 5 |

Todo error de configuración sale con exit 1 antes de escribir nada, también con `-DryRun`. El
formato es `error: synclayer-config.json no es valido: <motivo>. No se escribio nada.`; con un
enlace o junction el mensaje es el de rechazo de enlaces (`error: <ruta> es un punto de reanalisis
(...). No se escribe a traves de enlaces. No se escribio nada.`). Los mensajes nunca imprimen los
valores del archivo; una clave desconocida se nombra recortada a 40 caracteres y escapada.

Con un nivel de 1 a 4 válido:

- El plan imprime `Nivel: N (synclayer-config.json)` (o `Nivel: 5 (por defecto; no hay
  synclayer-config.json)` si no hay archivo) y, tras el `Resumen:`, una línea por agente
  renderizado: `Ajuste: agents/<nombre>.md  model: <modelo>  effort: <esfuerzo>` (`effort: -` si la
  celda no lo fija).
- Para `atlas`, `sindri`, `anubis`, `shakespeare`, `hermes` y `heimdall` escribe en el destino el `model:`
  y, según la tabla, el `effort:`. `salomon`, `hector`, `sherlock` y el hook quedan con los bytes del origen.
  En `rules/agentes.md` y `docs/agentes.md` el instalador cambia sólo la celda de modelo de la fila de cada uno de esos
  seis agentes, entre los comentarios `<!-- catalogo:inicio -->` y `<!-- catalogo:fin -->` (una pareja por archivo, cada
  uno en su propia línea; una fila por rol, con el rol entre acentos graves en las reglas y en MAYÚSCULAS en la guía):
  el catálogo instalado dice el modelo del nivel. El nivel 5 no pasa por el renderizado y escribe los dos textos tal
  cual. El orden es catálogo, alias, carpeta de planes y, al final, el frontmatter de los agentes.
  Si falta un marcador, está repetido o en desorden, falta o se repite la fila de un rol, la fila está mal formada o
  su celda de modelo no es la del origen, sale con exit 1 antes de escribir (también con `-DryRun`):
  `error: no se puede aplicar el nivel N al catalogo de <ruta>: <motivo>. No se escribio nada.` No hay una línea
  `Ajuste:` para estos dos textos.
- Con `-DryRun` muestra el plan y no escribe nada. Si el frontmatter de un agente no se puede
  renderizar, sale con exit 1 antes de escribir (también con `-DryRun`):
  `error: no se puede aplicar el nivel N a agents/<nombre>.md: <motivo>. No se escribio nada.`
  Los motivos están en «Límites del instalador».
- Los pasos 7 y 8 dicen «lo esperado para el nivel N» en lugar de «el manifiesto».
- Los avisos de entorno (más abajo) salen antes de todo esto.

### Qué fija el nivel y qué no

Lo que el instalador escribe está descrito arriba. Lo que Claude Code hace después con esos
valores no está verificado en una máquina real (G1): sólo lo respalda su documentación.

- **Fijos en todos los niveles:** `salomon`, `hector` y `sherlock` (`opus`, sin `effort:`, hook
  intacto). Ningún nivel les cambia nada, así que las revisiones de seguridad y de código no
  dependen del nivel.
- **Bajar el nivel cambia la calidad esperada** del trabajo de los seis agentes modificables. El
  ahorro no está medido: este repositorio no tiene cifras de ahorro ni de calidad por nivel, y no
  las promete.
- **Límites de la tabla.** Es un orden razonado, no una medición. El precio por token no es el costo
  por tarea: un modelo de menor precio por token puede gastar más tokens. Un `effort:` explícito fija el esfuerzo del
  agente aunque la sesión tenga otro: si la sesión corre en `low`, una celda `medium` lo sube para ese
  agente. Los alias (`opus`, `sonnet`, `haiku`) cambian de versión con el tiempo. Un `effort:` que el
  modelo no soporta baja al más alto soportado igual o inferior.
- **Compatibilidad con `effort:`.** Antes de usar un nivel de 1 a 4, comprueba con
  `claude --debug` que tu versión de Claude Code no lista `effort:` como campo no reconocido. La
  versión mínima que lo admite no está verificada.

### Qué puede anular el nivel

El nivel sólo escribe líneas del frontmatter de los agentes. Otras capas tienen precedencia sobre
él y el instalador no las ve, salvo las dos variables de entorno que se indican:

| Anulación | Efecto | ¿Avisa el instalador? |
|---|---|---|
| `CLAUDE_CODE_SUBAGENT_MODEL_FORCE` | Claude Code ignora el `model:` de los agentes | Sí, con nivel 1 a 4 |
| `CLAUDE_CODE_EFFORT_LEVEL` | Tiene prioridad sobre el `effort:` de los agentes | Sí, con nivel 1 a 4 |
| Variables definidas en el bloque `env` de `settings.json` o en otro shell | Las mismas dos de arriba, fuera del entorno del instalador | No |
| Un `.claude/agents/<nombre>.md` de proyecto con el mismo nombre | Reemplaza al agente global, con su `model:` y su `effort:` | No |
| `maxEffortLevel` gestionado | Limita el esfuerzo | No |
| `availableModels` gestionado | Limita los modelos disponibles | No |
| El parámetro `model` de la llamada a Agent | Gana al `model:` del frontmatter | No |

Los avisos salen por `stderr`, en `-DryRun` y en ejecución real, sin cambiar el código de salida:

```
aviso: CLAUDE_CODE_SUBAGENT_MODEL_FORCE esta definida: Claude Code ignora el model: de los agentes y el nivel N no cambia el modelo.
aviso: CLAUDE_CODE_EFFORT_LEVEL esta definida: tiene prioridad sobre el effort: de los agentes.
```

Sólo se mira el nombre y si tiene valor; el valor nunca se imprime. Con el nivel 5 no hay aviso.
Límites de los avisos: sólo miran el ámbito `Process` del entorno del instalador (una variable
definida con `setx` y sin reiniciar la consola no avisa); una variable de sólo espacios avisa; y
`CLAUDE_CODE_SUBAGENT_MODEL_FORCE=0` también avisa, aunque Claude Code quizá la trate como inactiva
(no verificado). El instalador no define, cambia ni borra variables.

### Cambiar de nivel, ediciones a mano y `-Force`

La clasificación compara el destino con lo que se escribiría para el nivel y con lo que escribió la
instalación anterior (`written` en el estado):

| Situación | Resultado |
|---|---|
| Cambio de nivel, archivos intactos, estado válido | `ACTUALIZAR` en los archivos cuya celda cambia (con respaldo de la versión y del estado anteriores); el resto, `IGUAL`. Nunca `MODIFICADO`. `rules/agentes.md` y `docs/agentes.md` salen `ACTUALIZAR` sólo si el cambio de nivel cambia algún modelo del catálogo (el `effort:` no está en esas tablas) |
| Primera instalación tras el cambio de la Fase 8 en esos dos textos (marcadores del catálogo y frase bajo la tabla), con los archivos intactos | `ACTUALIZAR` en `rules/agentes.md` y `docs/agentes.md`, con cualquier nivel |
| Mismo nivel, sin cambios | `IGUAL` |
| Edición a mano de `model:` o `effort:`, o de cualquier archivo (incluidos `salomon`, `hector` y `sherlock`) | `MODIFICADO` en cualquier nivel: exit 3 y no se escribe nada. Con `-Force` se respalda la versión local y se sobrescribe |
| Estado ausente, ilegible o de esquema desconocido, con nivel 1 a 4 | Se trata como ausente: lo que ya coincide con lo esperado para el nivel es `IGUAL`; lo que difiere es `MODIFICADO`. Nunca `ACTUALIZAR` |
| Estado de esquema 1 intacto y nivel 3 | `ACTUALIZAR`; el estado migra a esquema 2 |

Tras `Nivel:`, el instalador imprime `Nivel anterior: M` sólo si el estado previo es válido, todas
sus entradas tienen el mismo nivel M y M es distinto del nivel actual. No se imprime sin estado, con
el mismo nivel ni con niveles mezclados (que este instalador nunca escribe).

El mensaje del exit 3 termina con la línea `Si cambiaste model: o effort: a mano, usa
synclayer-config.json.` Se añade siempre que hay exit 3; ver sus límites en «Límites del instalador».

## Alias

Cualquiera de los nueve agentes puede llevar un nombre propio (alias) en la copia instalada. El
repositorio conserva los nombres actuales: el nombre actual del repositorio es el rol, el id estable interno; el alias
sólo existe en lo que el instalador escribe en `~/.claude/`. Los alias no cambian el comportamiento de los
agentes ni prometen ahorro, calidad ni costo.

> **Estado de la Fase 4: los alias se aplican; su efecto en un Claude Code real no está verificado
> (G1/V1 del propietario).** El instalador escribe lo que describe esta sección, y eso está probado.
> Lo que Claude Code hace con un agente renombrado (que se invoque por el alias, que acepte `_` y `-` en
> `name:`, qué pasa con dos archivos que declaran el mismo `name:`, si hace falta reiniciar la sesión) sólo
> se conoce por su documentación o por suposición: no lo des por probado. No apliques alias a tu
> `~/.claude` real hasta comprobarlo.

### Formato

La clave `aliases` de `<Target>/synclayer-config.json` (el mismo archivo del nivel; opcional, con editor de texto o con la UI local, el
instalador sólo lo lee) es un objeto de rol a alias. `level` y `aliases` son opcionales:

```json
{ "level": 3, "aliases": { "anubis": "amigo-qa", "sindri": "dev" } }
```

- Las claves de `aliases` son sólo los nueve roles: `anubis`, `atlas`, `hector`, `heimdall`, `hermes`,
  `salomon`, `shakespeare`, `sherlock` y `sindri`, en minúsculas. Otra clave, incluida `Sindri`, da exit 1.
  Una clave con el nombre de antes del renombrado tiene su propio motivo (ver «Nombres anteriores»).
- Cada valor es una cadena. `null`, un número, un booleano, una lista o un objeto dan exit 1.
- `aliases` ausente o `{}` equivale a no tener alias: los bytes y la salida son los de siempre. Un alias
  igual a su propio rol (`"sindri": "sindri"`) es válido y equivale a no ponerlo.
- Otra clave en la raíz (incluida `agents` o `Aliases`) da exit 1, como siempre.

### Reglas del alias

El instalador valida la tabla entera antes de leer el estado y de escribir nada: ante el primer problema
sale con exit 1, también con `-DryRun`. El alias debe cumplir todo esto (V1 a V8):

1. Sólo minúsculas, dígitos, `_` y `-`, empieza por una letra y mide hasta 64 caracteres. Sin
   espacios, mayúsculas, puntos ni acentos («el amigo QA» se escribe `amigo-qa`).
2. No es una palabra que YAML no lee como texto: `true`, `false`, `null`, `yes`, `no`, `on`, `off`, `y`, `n`.
3. No es un nombre de dispositivo de Windows (`con`, `prn`, `aux`, `nul`, `com0` a `com9`, `lpt0` a `lpt9`).
4. No es el nombre de un agente integrado de Claude Code. Son nueve nombres reservados, una lista
   cerrada: `explore`, `plan`, `general-purpose`, `claude`, `statusline-setup`, `claude-code-guide`,
   `web-fetch`, `fork` y `output-style-setup`.
5. No es el nombre de otro agente de SyncLayer (los nueve roles), lo que descarta también los ciclos.
6. Ningún alias se repite entre dos roles.
7. No contiene el nombre de un rol como palabra delimitada por `-` o por los extremos (`dev-anubis` y
   `sindri-2` se rechazan).
8. `agents/<alias>.md` no coincide con ninguna ruta del manifiesto ni con el destino de otro rol, esté o no
   en el manifiesto el archivo del rol de origen. Sólo se compara con el manifiesto: los archivos que ya
   tengas en `<Target>/agents/` no se ven aquí (ver «Límites del instalador»).

Los mensajes de error son `error: synclayer-config.json no es valido: <motivo>. No se escribio nada.` y el
motivo nombra el rol (nunca el valor del alias) y un texto fijo, por ejemplo `el alias de <rol> es el
nombre de un agente integrado de Claude Code`. Una clave desconocida se nombra recortada a 40 caracteres.

### Qué se renombra y qué no

Con al menos un alias efectivo (distinto de su rol), el instalador:

- Escribe el agente en `agents/<alias>.md`, con `name: <alias>`.
- Reemplaza el nombre del rol por el alias en las líneas `description:` y en el cuerpo de los nueve
  agentes, y en todo el texto de `rules/agentes.md` y `docs/agentes.md`. Los agentes sin alias propio
  conservan su `name:`, pero sus textos sí nombran a los demás con el alias.
- Reemplaza cuatro formas: minúscula (`<rol>`), Capitalizada (`<Rol>`), MAYÚSCULAS (`<ROL>`) y
  `@agent-<rol>` (sale de la forma minúscula). Una sola pasada, con límite de palabra.
- Con niveles de 1 a 4, busca la celda de la tabla por rol, no por alias: el agente renombrado recibe el
  `model:` y el `effort:` de su rol. Con alias y nivel, el alias se aplica primero y el nivel después.

No cambia: `hooks/agent_guard.py` (nunca se transforma) ni los bloques `hooks:` de los agentes, que quedan
byte a byte; `README.md`, `PLAN.md`, `HISTORY.md`, `docs/plans/` y `docs/brand/` (no se instalan); el manifiesto
(los alias no entran en él: los 41 archivos gestionados siguen siendo los mismos); el reporte de uso (un
agente con alias sale como `(otro agente)`, salvo que el alias sea un nombre anterior (ver «Nombres anteriores»): ver «Límites del reporte de uso»).

**Límite de palabra.** Una letra es un carácter de `[A-Za-z0-9_]` o una letra latina acentuada del texto
UTF-8 (U+00C0 a U+00FF: `á`, `é`, `ñ`, `ü` y sus mayúsculas). Todo lo demás es límite, incluidos `-`, `/`,
`.`, comillas angulares, `¿` `¡`, comillas tipográficas, rayas y el espacio duro: `«ANUBIS sólo…»` se
reemplaza y `ñsindri` no. Ningún nombre de rol es hoy subcadena de otra palabra de los once textos, así
que ninguna palabra corriente se salta; el límite se prueba con palabras sintéticas (`<rol>2`, `x_<rol>`,
`ñ<rol>`). Es un reemplazo textual, no semántico (ver «Límites del instalador»).

### Probar, aplicar, cambiar y quitar

1. Edita `<Target>/synclayer-config.json`. Para probar sin tocar `~/.claude`, pasa `-Target` a una carpeta
   temporal y crea el archivo allí.
2. Ensaya con `-DryRun`: valida la tabla, muestra una línea `Alias: <rol> -> <alias> (agents/<alias>.md)`
   por alias y las filas con la ruta de destino, y no escribe nada.
3. Reinstala. Cambiar o quitar un alias es editar el archivo y reinstalar.
4. **Quita a mano el archivo con el nombre anterior.** El instalador nunca borra: el destino anterior
   sale como `HUERFANO` y, si el archivo existe, un aviso por `stderr` dice que sigue en el destino, que
   mientras exista hay dos agentes activos con descripciones casi iguales y que lo quites a mano. El
   huérfano se informa en la corrida que lo deja huérfano y en sus `-DryRun` previos; una vez reescrito el
   estado, deja de informarse.
5. Reinicia las sesiones abiertas: no ven agentes nuevos o renombrados. Renombrar en caliente no está
   documentado.

Qué pasa en cada situación (cada fila tiene prueba salvo la última):

| Situación | Resultado |
|---|---|
| Alias nuevo sobre una instalación intacta sin alias | `agents/<alias>.md` `NUEVO`; `agents/<rol>.md` `HUERFANO` con aviso; los archivos que nombran al rol, `ACTUALIZAR`; el resto `IGUAL`; el estado pasa a esquema 3 y el anterior va al respaldo |
| Alias nuevo y ya existe un `agents/<alias>.md` ajeno | `MODIFICADO`, exit 3, nada escrito; el mensaje añade «elige otro alias». Con `-Force`, respaldo y sobrescritura |
| Alias cambiado | El destino nuevo `NUEVO`, el anterior `HUERFANO` con aviso, los textos `ACTUALIZAR` |
| Alias quitado, sin el archivo viejo en disco | `agents/<rol>.md` `NUEVO`; el alias anterior `HUERFANO` con aviso; el estado vuelve a esquema 2 |
| Volver a un nombre anterior cuyo archivo sigue en disco (alias quitado, o cambiado a otro alias ya usado) | `IGUAL` si sus bytes son los que se escribirían; si no, `MODIFICADO` (exit 3) y pide `-Force`, aunque lo escribiera el instalador: si el repositorio cambió entre medias, el archivo viejo ya no coincide. La frase del exit 3 («un agente tuyo con el mismo nombre que un alias») puede confundir en este caso; es seguro (hay respaldo con `-Force`) |
| Cambio de nivel con el alias ya instalado | `ACTUALIZAR` en lo que cambia, con el `model:` y el `effort:` del rol |
| Edición a mano del archivo del alias | `MODIFICADO`, exit 3. Con `-Force`, respaldo en `<respaldo>/agents/<alias>.md` |
| Estado ausente o ilegible con alias ya instalados | Lo que coincide con lo esperado, `IGUAL`; lo que difiere, `MODIFICADO`; ningún huérfano (no hay de dónde saberlo) |
| Reinstalar sin cambios, con alias | Todo `IGUAL`; sin respaldo, sin estado nuevo y sin aviso |
| Un instalador de la Fase 3 lee un estado de esquema 3 | Lo trata como ausente: `IGUAL` o `MODIFICADO`. Sólo documentado, sin prueba |

El archivo anterior nunca se abre para escribir, se respalda ni se borra, y un archivo ajeno en la ruta de
un alias no se sobrescribe sin `-Force`.

## Carpeta de planes (`plans_dir`)

Estado: la clave se lee, se valida y **se aplica al instalar** (Fase 5, T3). El instalador reemplaza el
literal `docs/plans/` por `<carpeta>/` en tres textos gestionados: `agents/atlas.md`, `rules/agentes.md` y
`docs/agentes.md`. El efecto en un Claude Code real (que `atlas` use la carpeta) no está verificado.

La clave `plans_dir` de `<Target>/synclayer-config.json` (el mismo archivo del nivel y de los alias;
opcional, con editor de texto o con la UI local, el instalador sólo lo lee, en la misma lectura única) es una cadena con la carpeta donde los
agentes dejarán los planes:

```json
{ "level": 3, "aliases": { "anubis": "amigo-qa" }, "plans_dir": "docs/planes" }
```

- Ausente, o igual a `docs/plans`: equivale a no ponerla. Los bytes y la salida son los de siempre y no
  aparece ninguna línea `Planes:`.
- Debe ser una cadena (`null`, un número, un booleano, una lista, una lista de una cadena o un objeto dan
  exit 1) y cumplir todo esto (L1 a L5):
  1. De una a cuatro carpetas separadas por `/`, en minúsculas (`a-z`, `0-9`, `_` y `-`); cada una empieza
     por una letra o un dígito y mide hasta 32 caracteres. Sin `..`, `.`, `\`, `:`, espacios, comillas,
     saltos de línea, barra inicial o final, segmentos vacíos, mayúsculas ni caracteres no ASCII.
  2. Mide hasta 64 caracteres en total.
  3. Ningún segmento es un nombre de dispositivo de Windows (`con`, `prn`, `aux`, `nul`, `com0` a `com9`,
     `lpt0` a `lpt9`).
  4. Ningún trozo de un segmento, partido por `-`, es el nombre de uno de los nueve roles (`docs/sindri` y
     `atlas-planes` se rechazan).
- La validación va después de la tabla de alias y antes de leer el estado y de escribir: ante un problema
  sale con exit 1, también con `-DryRun`. El mensaje es
  `error: synclayer-config.json no es valido: <motivo>. No se escribio nada.` con un motivo fijo; nunca
  imprime el valor.
- Límite con la guarda de escritura (tarjeta c06): el agente de planes escribe con el modo `planner`, que
  bloquea ciertas carpetas. Una `plans_dir` cuyo primer segmento sea `agents`, `rules`, `skills` o `commands`, o
  que pase por una carpeta de la lista negra (por ejemplo `node_modules` o `commands_src`), es válida para el
  instalador pero deja al agente de planes sin poder escribir sus planes. Elige otra carpeta.
- Con una carpeta válida y distinta de `docs/plans` (carpeta efectiva) el instalador imprime `Planes: <valor>`
  tras las líneas `Nivel:` y `Alias:` (el valor pasa por `Format-Safe`) y aplica la transformación. Sin carpeta
  efectiva no se llama a la transformación y los bytes y la salida son idénticos a los de antes.
- Cómo se reemplaza: funciones puras con autocomprobación (`Get-PlansMatchIndexes`, `ConvertTo-PlansText`,
  `ConvertTo-PlansBytes`). El literal `docs/plans/` se cambia sólo si no lo precede ninguno de `A-Za-z0-9_./-`,
  en una sola pasada. Un literal dentro del frontmatter de un agente da exit 1 con `error: no se puede aplicar la
  carpeta de planes a <ruta>: ... referencia a la carpeta de planes en el frontmatter. No se escribio nada.` El
  orden de las transformaciones es alias, planes, nivel; el hook no se transforma y el frontmatter y los bloques
  `hooks:` quedan intactos.
- Verificación: los bytes con carpeta no los cubre el hash del manifiesto. Se verifican contra lo esperado
  (`$outHash`): los mensajes dicen `lo esperado para el nivel N y la carpeta de planes` (con alias, `... N, los
  alias y la carpeta de planes`). El estado `written` y la clasificación usan el texto ya transformado.
- Con alias y nivel a la vez la carpeta se comporta igual: tiene prueba con el repositorio real (nueve alias,
  niveles 5 y 3). Agregar, cambiar o quitar `plans_dir` sobre un destino intacto da `ACTUALIZAR`, nunca
  `MODIFICADO`; una edición a mano sigue dando `MODIFICADO` (exit 3) y un estado ilegible, vacío, de esquema
  desconocido o ausente nunca da `ACTUALIZAR`. Reinstalar lo mismo no cambia nada.
- Nombres parecidos (`plansDir`, `Plans_dir`, `plans`) siguen siendo clave desconocida (exit 1).

## Perfiles por proyecto

Solo documentación (Fase 5, T7): el instalador no crea, lee ni comprueba nada de esto. Adaptar un agente a
un proyecto es poner un archivo en el repositorio de ese proyecto. Lo que sigue no está verificado en un
Claude Code real (G1 del propietario); la columna «Certeza» dice qué respalda cada frase.

| Afirmación | Certeza |
|:--|:--|
| Un `.claude/agents/<nombre>.md` del repositorio con el mismo `name:` reemplaza al agente global solo en ese proyecto | Documentado por Claude Code |
| Prioridad, de mayor a menor: gestionado, `--agents`, proyecto, usuario, plugin | Documentado por Claude Code |
| El reemplazo es por nombre y del archivo entero | La documentación no describe fusión de campos: no hay fusión documentada |
| Si la copia de proyecto no trae el bloque `hooks:`, no está documentado qué pasa con la guarda | **No verificado.** Riesgo: copia también el bloque `hooks:` |
| Con alias, el nombre a igualar es el alias instalado, no el rol | Consecuencia del reemplazo por `name:`; **no verificado** en un Claude Code real |
| El nivel de `synclayer-config.json` no llega a una copia de proyecto | Hecho del instalador: solo escribe en `-Target` |
| `permissions.deny` con `Agent(<nombre>)` (o `--disallowedTools`) impide usar un agente | Documentado por Claude Code; SyncLayer no lo configura ni lo comprueba |

Para adaptar un agente: copia el archivo a `.claude/agents/<nombre>.md` del proyecto. Puedes partir de la
copia instalada en `~/.claude/agents/`, que ya lleva el alias, el nivel y la carpeta de planes; si partes del
archivo del repositorio, aplica esos ajustes a mano. Conserva el `name:` (con alias, el alias), copia también
el bloque `hooks:` si el agente lo trae y cambia lo que necesites. No copies los nueve. El nivel y la carpeta de
planes de `synclayer-config.json` no se aplican a esa copia: lo que tenga escrito es lo que vale. Para que
SyncLayer escriba por ti copias de proyecto con su propio nivel, ver «Nivel por proyecto».

### Desactivar un agente

La vía oficial de Claude Code es añadir `Agent(<nombre>)` a `permissions.deny` de `settings.json` (del
proyecto o del usuario), o pasar `--disallowedTools`. SyncLayer no escribe `settings.json` ni comprueba la
regla. Las reglas de orquestación siguen nombrando al agente: la sesión principal puede intentar delegar y
recibir la negativa. Con un alias, la regla lleva el alias (no verificado). Que la negativa se aplique tal como se
describe no está verificado en un Claude Code real (G1).

### Lo que no se configura y por qué

| Candidata | Motivo del descarte | Qué se ofrece |
|:--|:--|:--|
| Activar o desactivar agentes por usuario | Las pruebas fijan nueve agentes y 41 archivos; habría que redefinir el manifiesto, el catálogo de las reglas y de la guía, la tabla de precedencia y los flujos cuando falta un agente (por ejemplo, sin `salomon`) | `permissions.deny` con `Agent(<nombre>)` o `--disallowedTools` |
| `tools:` por agente | El mínimo seguro depende del rol (un agente de revisión con `Edit` deja de ser una revisión independiente) y no hay transformación de la línea `tools:` | Editar la línea `tools:` a mano (sale `MODIFICADO`) o un agente de proyecto |
| Estrictez de la guarda | Exige transformar el bloque `hooks:`, que hoy debe quedar byte a byte; un modo «sin guarda» contradice la falla cerrada y cualquier grado intermedio invita a tomarla por un sandbox | Nada: la guarda es la del repositorio |
| Convención de commits | Nada la lee ni la hace cumplir: sería una opción sin efecto | El `CLAUDE.md` de cada proyecto |

<!-- nombres-anteriores:inicio -->
## Nombres anteriores

Ocho de los nueve agentes cambiaron de nombre en el repositorio; `atlas` sigue igual. Los nombres actuales son
los que instala cualquiera sin configurar nada (archivos de `agents/`, `name:`, textos, manifiesto, tablas del
instalador). Van sin tilde en todas partes: `salomon` y `hector`, porque el alias y el nombre de archivo sólo
admiten `[a-z0-9_-]`. Esta sección y la línea de tiempo son los únicos sitios del README que nombran los de antes.

| Nombre anterior | Nombre actual |
|---|---|
| `oracle` | `heimdall` |
| `scout` | `hermes` |
| `forge` | `sindri` |
| `sentinel` | `anubis` |
| `auditor` | `salomon` |
| `shield` | `hector` |
| `debugger` | `sherlock` |
| `scribe` | `shakespeare` |

El cambio sólo toca el repositorio. Los archivos vivos de `~/.claude` no cambian hasta que reinstales, y las
sesiones ya abiertas no ven los agentes nuevos: reinícialas.

### Qué ve quien reinstala

Con `-DryRun` primero. El instalador lleva una tabla cerrada de los ocho pares (`$LegacyRoles`) con dos usos,
ambos sin tocar disco: elegir el aviso de un huérfano y elegir el mensaje de una clave de `aliases`.

| Situación al reinstalar | Resultado |
|---|---|
| Instalación hecha con los nombres anteriores, estado legible y archivos intactos | 8 `NUEVO` (`agents/<actual>.md`); `agents/atlas.md`, `rules/agentes.md` y `docs/agentes.md` `ACTUALIZAR` (con respaldo); el hook `IGUAL`; 8 `HUERFANO` con un aviso por stderr; el estado se reescribe con las rutas actuales |
| Alias previo y `aliases` ya corregido a la clave actual | El archivo del alias sale `IGUAL` o `ACTUALIZAR` (según cambie el texto) y no hay huérfano para ese rol |
| Alias previo y sin `aliases` ahora | El archivo del alias sale `HUERFANO` con el aviso de nombre anterior |
| Los nombres anteriores como valores de `aliases` | Son válidos: el archivo anterior es el destino actual (`ACTUALIZAR` o `IGUAL`), sin huérfano |
| Segunda corrida | Todo `IGUAL`; los huérfanos ya no se informan (el estado nuevo no los trae), pero los archivos siguen en el destino: `HUERFANO=0` no significa que no haya archivos viejos |

- **El archivo anterior no se toca.** El instalador no abre el archivo anterior: no se abre, no se respalda y
  no se borra; sólo comprueba que exista. El aviso sale por stderr, uno por archivo que sigue en el destino, también con `-DryRun`, y no
  cambia el código de salida. Mientras exista hay dos agentes activos con descripciones casi iguales: quítalo a
  mano. No está verificado en Claude Code real a cuál delega con los dos presentes (G1).
- **`aliases` con una clave anterior** da exit 1 antes de escribir (también con `-DryRun`) con un motivo
  fijo que nombra los dos nombres: `el rol forge ahora se llama sindri: cambia la clave en aliases`. Los
  nombres salen de la lista cerrada, nunca del archivo. No se aceptan las claves anteriores como sinónimo.
- **Conservar los nombres anteriores.** Esta tabla de alias instala los archivos con los nombres de antes:

```json
{ "aliases": { "heimdall": "oracle", "hermes": "scout", "sindri": "forge", "anubis": "sentinel", "salomon": "auditor", "hector": "shield", "sherlock": "debugger", "shakespeare": "scribe" } }
```

  El estado pasa a esquema 3 y los archivos existentes salen `IGUAL` o `ACTUALIZAR` (según cambie el texto) si están intactos. El efecto de los
  alias en Claude Code real sigue no verificado (G1).
- **Reporte de uso.** Las transcripciones ya escritas traen los nombres anteriores. El reporte los reconoce
  con una lista cerrada y los cuenta en el mismo conjunto `SyncLayer`, cada uno en su fila: el historial se ve
  con el nombre que tenía y lo nuevo, con el nombre actual. No hay nota nueva en el reporte. Un agente con
  otro alias sigue saliendo como `(otro agente)`; con un nombre anterior como alias, el reporte lo cuenta
  en SyncLayer bajo ese nombre.

### Lo que queda fuera del repositorio

El renombrado por sí solo no cambia nada de `~/.claude`; lo que queda fuera del repositorio lo revisas tú:

1. Reinstalar: `-DryRun` primero; se esperan 8 `NUEVO`, 3 `ACTUALIZAR`, 1 `IGUAL` y 8 `HUERFANO` con aviso,
   si `~/.claude` está intacto y con estado válido.
2. Quitar a mano los ocho archivos anteriores de `~/.claude/agents/`, o conservarlos con la tabla de alias de arriba.
3. `~/.claude/rules/agentes.md` y `~/.claude/docs/agentes.md` se actualizan solos al reinstalar (son gestionados).
4. El `CLAUDE.md` global del usuario y la memoria que nombren `forge`, `auditor` u otro nombre anterior:
   edítalos a mano.
5. `settings.json` (usuario y proyectos): reglas `Agent(<nombre>)` en `permissions`, `--disallowedTools`,
   matchers de hooks y `--agent <nombre>`. Una regla con el nombre anterior (`Agent(<nombre anterior>)` en
   `permissions.deny`, `--disallowedTools` o el matcher de un hook) deja de bloquear o aplicar al agente
   renombrado tras reinstalar, y el instalador no avisa: falla abierto. Reescríbela con el nombre actual.
6. Agentes de proyecto (`.claude/agents/<nombre>.md`) en otros repositorios: el `name:` a igualar es el actual.

### Límites

- **Con el estado ausente o ilegible.** Sin estado previo válido el instalador no puede saber qué archivos eran suyos:
  ningún archivo anterior sale como `HUERFANO` y los ocho quedan sin aviso. Quítalos a mano. Además nunca hay
  `ACTUALIZAR`: `agents/atlas.md`, `rules/agentes.md` y `docs/agentes.md`, que cambiaron de texto, salen
  `MODIFICADO` (exit 3) y hace falta `-Force`, que respalda la versión local.
- **Un agente propio con un nombre actual.** Si ya tenías un `agents/hermes.md` tuyo (o cualquier otro
  nombre actual) que no es de SyncLayer, el instalador lo trata como `MODIFICADO`: exit 3 y no escribe nada. Con
  `-Force` lo respalda y lo sobrescribe. Mira el diff antes y cámbiale el nombre al tuyo.
- **V7 con los nombres actuales.** Un alias no puede contener, partido por `-`, un nombre actual: `sherlock-2`
  se rechaza y `forge-2`, que ya no es un rol, se admite. Igual la carpeta de planes: `docs/hermes` se
  rechaza y `docs/forge` se admite.
- **Un alias que es el nombre anterior de otro rol.** Es válido (los nombres anteriores no entran en V5 ni en
  V7). Con `{ "aliases": { "anubis": "auditor" } }` el agente que escribe (`anubis`, con `Edit` y `Write`)
  queda instalado con `name: auditor`, el nombre que antes tenía el revisor (sin `Edit` ni `Write`), y el instalador no
  avisa. Si tus reglas, memoria o permisos siguen asociando ese nombre a un revisor, ahora apuntan a un agente
  que escribe. En el reporte de uso, con `{ "<rol>": "<nombre anterior de otro rol>" }` las llamadas de ese agente se
  suman a la fila histórica del otro rol. Es un límite aceptado: elige alias que no sean el nombre anterior de otro rol.
- **Quien tenía un alias anterior igual a un nombre nuevo.** Con una tabla como
  `{ "<rol>": "<nombre actual de otro rol>" }` la configuración ya da exit 1 por la clave con el nombre anterior.
  Mientras no se corrija, su estado con esquema 3 y `dest` igual a una ruta actual del manifiesto se trata como
  ausente (`Read-State`): todo lo que difiere sale `MODIFICADO` (exit 3) y `-Force` sobrescribe con respaldo.
  Deducido de la regla de `Read-State`, no medido.
- **Efecto en Claude Code real: no verificado (G1).** Que la delegación automática elija bien con los nombres
  nuevos, con los dos conjuntos a la vez o con alias no lo prueba la suite: lo comprueba el propietario.
<!-- nombres-anteriores:fin -->

## Reporte de uso

`tools/usage_report.py` cuenta cuánto se usa cada subagente a partir de las transcripciones
locales de Claude Code (`<claude-dir>/projects/`). Sólo biblioteca estándar. Se ejecuta desde
el clon; no se instala en `~/.claude/`. Los textos fijos del reporte salen de un catálogo por idioma
dentro de la herramienta; hay dos, español (por defecto) e inglés (`--lang`).

**Qué compara y qué no.** Compara llamadas, sesiones, tokens por llamada (mediana y p90),
duración aproximada, herramientas por llamada, modelo real, versión de Claude Code y número de
invocaciones de skills, por agente y por conjunto (`SyncLayer`, integrado, `plugin:<prefijo>`,
otros). **No** mide la calidad del resultado, **no** mide el costo real (los tokens no son la
factura; la caché leída se cobra distinto) y **no** afirma ahorro de tokens: dos conjuntos hacen
trabajos distintos y menos tokens por llamada no significa mejor. A una skill no se le atribuyen
tokens.

```
python -B tools/usage_report.py inspect [--claude-dir DIR] [--project-dir DIR] [--show-paths]
python -B tools/usage_report.py project [--project-dir DIR] [--claude-dir DIR] [--transcripts-dir NOMBRE]...
                                        [--since AAAA-MM-DD] [--until AAAA-MM-DD | --all] [--stdout] [--show-paths]
                                        [--lang es|en]
python -B tools/usage_report.py global  [--claude-dir DIR] [--since AAAA-MM-DD] [--until AAAA-MM-DD | --all]
                                        [--stdout] [--show-paths] [--lang es|en]
```

| Parámetro | Por defecto | Efecto |
|---|---|---|
| `--claude-dir` | `~/.claude` | Carpeta de usuario. No se honra `CLAUDE_CONFIG_DIR`. |
| `--project-dir` | `project`: carpeta actual. `inspect`: todos los proyectos | `project`: proyecto a reportar y donde se escribe su reporte. `inspect`: limita la lectura a ese proyecto. |
| `--transcripts-dir NOMBRE` | ninguna extra (la carpeta derivada de `--project-dir` se lee siempre) | Sólo `project`. Repetible. Nombre de una carpeta de `projects/` (letras, dígitos y guiones; ni rutas ni `..`) que también se lee: sesiones abiertas desde una subcarpeta o un worktree viven en otra carpeta. Si no existe: exit 1. |
| `--since`, `--until` | últimos 30 días hasta hoy (UTC) | Ventana `AAAA-MM-DD`, ambos extremos inclusive, en UTC. Sólo `--until Y`: de Y-29 a Y. Sólo `--since X`: de X a hoy. Sin ninguno, la ventana se mueve con el día. |
| `--all` | apagado | Sin ventana. Incompatible con `--since` y `--until` (exit 2). |
| `--stdout` | apagado | Imprime el reporte como bytes UTF-8 (sin BOM, con LF) en `sys.stdout.buffer` y no escribe ningún archivo. |
| `--show-paths` | apagado | Permite rutas en los mensajes de stderr y en el mensaje final. Nunca afecta al contenido del reporte. |
| `--lang IDIOMA` | `es` | Sólo `project` y `global` (`inspect` no lo acepta). Idioma del texto fijo del reporte: lista cerrada `es` o `en`, comparación exacta (`EN`, `en-US` y la cadena vacía dan exit 2 con `idioma invalido: use es o en`, sin repetir el valor; se valida antes de leer nada). Repetido, gana el último. Con `--stdout` imprime en el idioma pedido. Un reporte `en` sustituye al `es` en el mismo destino (los dos llevan el mismo marcador). |

**Idioma del reporte.** `--lang en` traduce todo el texto fijo (títulos, cabeceras de tabla, avisos, «Cómo leer
estos números», limitaciones, notas de privacidad, leyendas) y las etiquetas cerradas que produce el lector
(`(otro agente)`, `integrado`, `sin-meta`, avisos y contadores de calidad). No cambian con el idioma: las cifras, las
fechas, el orden, el marcador de la primera línea, `REPORT_SCHEMA`, las claves del pie (`report_schema`,
`herramienta`, `ultima_version_verificada`, `proyecto`, que siguen en español), los destinos, los nombres de agente,
modelo, skill y versión del usuario, ni los mensajes de la CLI e `inspect`, que siguen en español. Dos reportes de la
misma entrada tienen las mismas tablas, filas y números: sólo cambia el texto. Límites en «Límites del reporte de uso».

`inspect` imprime sólo estructura (nombres de clave de listas cerradas, tipos y conteos, y
los histogramas filtrados de `type`, `version` y `model`); no imprime mensajes, prompts, rutas,
nombres de carpeta ni identificadores de sesión. Los ids de `version` y `model` salen como texto
si pasan un patrón (un id de modelo personalizado puede salir tal cual): revisa la salida antes de
pegarla en una conversación. Sirve para diagnosticar si el formato de las transcripciones cambió.

**Códigos de salida**

| Código | Significado |
|---|---|
| 0 | Correcto (incluido «sin llamadas en la ventana»). |
| 1 | Entorno o datos: falta `projects/`, no hay transcripciones (o el proyecto no tiene), una carpeta de `--transcripts-dir` no existe, al escribir, `<project-dir>` (en `project`) o `<claude-dir>` (en `global`) ausente o enlace (con `--stdout` no se comprueban), `.gitignore` o destino ajeno, destino no escribible o abierto por otro proceso, error no previsto. No deja archivos ni la carpeta `.synclayer/` creada por esa corrida. |
| 2 | Uso incorrecto: lo emite `argparse`, o ventana inválida (`--all` con fechas, `--since` posterior a `--until`). |
| 3 | Esquema de transcripciones desconocido (se comprueba sobre todos los archivos leídos, no depende de la ventana) o más del 5 % de archivos de la ventana dañados. No escribe nada; el mensaje remite a `inspect`. (`inspect` imprime igual su salida.) |

Una interrupción con Ctrl+C sale con 130. Un error no previsto imprime sólo el nombre de la
clase de la excepción, nunca un traceback.

**Destinos fijos.** No existe `--out`: la herramienta no escribe en rutas arbitrarias.

| Reporte | Ruta | Contenido |
|---|---|---|
| Proyecto | `<project-dir>/.synclayer/usage-report.md` | Un proyecto. La carpeta `.synclayer/` se ignora sola: la herramienta crea `.synclayer/.gitignore` con exactamente `*` y salto de línea. |
| Global | `<claude-dir>/synclayer-usage.md` | Todos los proyectos, comparados. |

Ambos empiezan por el marcador `<!-- synclayer-usage-report v1 -->`. Si el destino existe y no
empieza por el marcador, la herramienta no lo pisa (exit 1); si lo lleva, lo sobrescribe sin
respaldo (es un derivado). Misma entrada, mismos argumentos y el mismo día (UTC) dan los mismos bytes: el reporte lleva `Generado: <fecha UTC>`.

**Escritura.** Nunca se abre el destino para escribir: se crea un temporal de nombre aleatorio
en la misma carpeta (`O_CREAT|O_EXCL`, modo `0600`), se escribe en binario (UTF-8 sin BOM, LF) y
se reemplaza con `os.replace`; si algo falla, se borra el temporal. Se rechazan como enlace
`.synclayer/`, el destino y la carpeta base (`<project-dir>` en `project`, `<claude-dir>` en
`global`) si son enlaces simbólicos o junctions (exit 1); con `--stdout` no se comprueban. No se crean `<claude-dir>` ni `<project-dir>`. Un `.synclayer/.gitignore`
que no sea exactamente `*` más salto de línea se rechaza y no se edita (por ejemplo, un `*`
seguido de `!usage-report.md` volvería a mostrar el reporte en git). Una carpeta `.synclayer/`
ya existente que no es de la herramienta se acepta. El mensaje final dice cuántas llamadas y
sesiones se escribieron, sin ruta salvo con `--show-paths`.

**Avisos de git** (por stderr; la herramienta escribe igual):

- Global: si existe `.git` en `<claude-dir>` o en una carpeta padre (dotfiles), avisa de que el
  reporte podría subirse. No lee el contenido de `.git`.
- Proyecto: si `.synclayer/usage-report.md` ya está versionado, avisa (`.gitignore` no afecta a
  archivos ya versionados; retíralo con `git rm --cached`). La detección lee `.git/index`
  sin llamar a git.

**Privacidad.** El reporte no copia mensajes, prompts, argumentos de herramientas, rutas, nombres
de carpeta de `projects/`, identificadores de sesión ni ramas de git. Los nombres que salen
(agente, modelo, skill) pasan por listas permitidas o por patrones: el reporte de proyecto copia
nombres de skill escritos por el modelo e ids de modelo que pasan un patrón (hasta 64 caracteres
por celda, aunque la skill no exista), así que puede llevar texto elegido por el modelo; es
local. El global agrupa como `(otra skill)`, `(otro modelo)` y `(otro agente)` lo que no es de
una lista conocida. En concreto:

- El global numera los proyectos `proyecto 1..N` por volumen de llamadas, sin hash ni alias; la
  numeración puede cambiar entre ejecuciones.
- El reporte de proyecto muestra su propio alias en el título y en el pie (`p-` más 8 hexadecimales del SHA-256
  del nombre de la carpeta). **No es anonimización fuerte**: quien conozca o adivine la ruta del
  proyecto puede recalcularlo.
- Prefijos de plugin: `plugin:<prefijo>` revela el nombre de un plugin. El reporte de proyecto
  (local) lo muestra validado sólo por alfabeto; el global lo muestra únicamente si coincide con
  un prefijo visto en un agente y agrupa el resto como `plugin:(otro)`. En el global se agrupa como
  `(otra skill)` toda skill fuera de una lista cerrada o de un plugin visto como agente (hoy las
  listas de skills de SyncLayer e integradas están vacías, así que también las integradas), y los modelos se limitan a tramos de lista cerrada.
- **El global es privado por defecto**: lleva el volumen de uso de cada proyecto. Revísalo
  antes de compartirlo.

**Cómo leer los números.** Una llamada es un archivo `agent-<id>.jsonl`; pertenece a la ventana
por su primera línea `user` o `assistant`. Los tokens se deduplican por `message.id`. Las métricas de
tokens se desglosan por rango de versión de Claude Code (anterior a 2.1.310, de 2.1.310 a
2.1.327, desde 2.1.328): entre 2.1.310 y 2.1.327 los tokens pueden estar inflados por
reintentos, y comparar entre rangos es sólo indicativo. Con menos de 10 llamadas, la mediana y
el p90 dicen poco. La duración incluye esperas de herramientas y de permisos. Las repeticiones
consecutivas son una inferencia por horas de inicio y fin, no un reintento confirmado. Cada
reporte lleva estas advertencias en su sección «Cómo leer estos números».

## Límites del reporte de uso

- **Formato interno sin garantía.** Lee un formato de transcripciones que Claude Code no
  documenta ni garantiza. Verificado con transcripciones reales hasta 2.1.326 (`VERIFIED_MAX`);
  ante un esquema desconocido sale con exit 3 en lugar de adivinar.
- **Sesiones de subcarpetas y worktrees** no se incluyen salvo con `--transcripts-dir`.
- **`git add -f`** puede versionar el reporte igualmente; el aviso de git es una ayuda, no una
  garantía.
- **Detección de versionado en git.** No cubre el índice v4, ni los índices sparse o split; puede
  dar un falso positivo si otra ruta versionada termina igual; en Windows depende de las
  mayúsculas escritas en `--project-dir`; un repositorio bare con `--work-tree` no es detectable.
- **Windows: ACL.** El archivo hereda la ACL de la carpeta de destino (puede ser una carpeta
  compartida o de OneDrive); la herramienta no la modifica. El modo `0600` sólo rige en POSIX.
- **Puntos de reanálisis y OneDrive.** Todo punto de reanálisis se trata como enlace: los
  marcadores de OneDrive Files On-Demand podrían dar exit 1 «es un enlace» (falla cerrado). Un
  `--claude-dir` que es enlace (dotfiles con stow) impide escribir el global; pasa la ruta real.
- **Carrera residual (TOCTOU).** Entre la última comprobación y `os.replace` queda una ventana
  de microsegundos que la biblioteca estándar no permite cerrar en Windows. Quien puede escribir
  en esas carpetas ya puede escribir el reporte a mano. Lo mismo vale para la limpieza tras un
  fallo (`_remove_created_folder`): repite el `lstat` de `.synclayer` antes de cada borrado y sólo
  borra los nombres que esa corrida intentó escribir, pero la comprobación y el borrado son por
  ruta y exigen poder escribir en la carpeta del proyecto.
- **No verificado en este equipo:** la rama POSIX (`0600`, `fchmod`, `O_NOFOLLOW`), índices git
  reales y OneDrive real.
- **Rendimiento.** El tiempo es lineal en los bytes de las transcripciones: cada línea se lee y las
  que caben en el tope se validan enteras (las oversize se leen por trozos y se descartan, sin
  validarse), así que no hay atajo por tipo de línea. El lector usa un buffer de 256 KiB y evita
  trabajo repetido por línea. Medido SÓLO con un árbol SINTÉTICO (20 proyectos, 34 sesiones
  principales, 2 727 archivos de subagente de 200 líneas, 558 MB): `global --all` pasó de 18,8 s a
  15,1 s (promedio de tres corridas alternadas, 19,7 % menos). Con datos reales no se midió la
  proporción: antes de optimizar, el `global --all` del propietario tardó unos 3 minutos con unas
  2 800 transcripciones (dato real de C4), y el objetivo de 60 s puede no cumplirse.
- **Agentes con alias.** El reporte reconoce a los agentes de SyncLayer por su nombre actual del repositorio (y por los
  anteriores al renombrado, ver «Nombres anteriores»). Un
  agente instalado con alias (ver «Alias») sale como `(otro agente)` y deja de atribuirse a SyncLayer, salvo que el
  alias sea un nombre anterior (ver «Nombres anteriores»). El reporte no lee la tabla de alias.
- **Idioma `en`.** El reporte en inglés es una traducción del español; el español es la referencia. Las
  claves del pie quedan en español. Los mensajes de la CLI e `inspect` salen sólo en español. El idioma no se
  guarda en ningún sitio: cada corrida lo recibe por `--lang`, y un reporte sustituye al del otro idioma en el
  mismo destino. `argparse` repite en stderr los argumentos desconocidos (también
  `inspect --lang X`; ya ocurría antes de `--lang`). No existe la etiqueta «otra versión» (`lbl_other_version`)
  porque `versions_seen` es numérico. El efecto no se verificó con un `~/.claude` real (queda pendiente una corrida
  real de `global --lang en --stdout`).
- **Hardlinks** de Claude Code (`nlink > 1`) se aceptan y se cuentan aparte; un proceso del mismo
  usuario que plantara uno hacia otro archivo es un riesgo bajo, mitigado porque el lector sólo
  toma claves numéricas, nombres de lista cerrada y exige la firma estructural.

## UI local

Una página en el navegador para editar `synclayer-config.json` (el nivel, los alias y la carpeta de planes), ver el
ensayo `-DryRun` del instalador y generar el reporte de uso, sin escribir comandos. Es opcional: todo lo que hace la
página se puede hacer con los comandos de las secciones «Niveles», «Alias», «Carpeta de planes (`plans_dir`)»,
«Instalación» y «Reporte de uso». Se ejecuta desde el clon (no se instala en `~/.claude/`), es un servidor de
Python (el panel del reporte lanza otro Python hijo), usa sólo biblioteca estándar y no necesita red.

```
python -B tools/ui_server.py [--target DIR] [--allow-user-dir] [--claude-dir DIR] [--project-dir DIR]
                             [--port N] [--open] [--show-paths]
```

Al arrancar imprime una sola URL, `http://127.0.0.1:<puerto>/#t=<token>`. Ábrela en el navegador (o usa `--open`). No existe
`--host`: el servidor escucha siempre y sólo en `127.0.0.1`, nunca en otra interfaz.

| Parámetro | Por defecto | Efecto |
|---|---|---|
| `--target DIR` | una carpeta temporal nueva `synclayer-ui-*` | Carpeta cuyo `synclayer-config.json` se edita. Sin este parámetro la UI trabaja sobre una carpeta temporal y no toca `~/.claude`; al cerrar, la borra sólo si todo lo que contiene lo creó la sesión. Debe existir y ser una carpeta: se rechaza un archivo, un enlace, una junction o la raíz de una unidad |
| `--allow-user-dir` | apagado | Permite que `--target` sea `~/.claude`. Sin él, esa carpeta se rechaza (exit 1). Con él, la página muestra un aviso fijo y visible de que edita la carpeta de usuario |
| `--claude-dir DIR` | ninguno | Carpeta que lee el reporte de uso (sólo lectura). Sin él, el panel del reporte global queda deshabilitado con su motivo |
| `--project-dir DIR` | ninguno | Proyecto del reporte de proyecto. El reporte de proyecto exige también `--claude-dir` |
| `--port N` | `0` | `0` (lo elige el sistema) o un número de 1024 a 65535. Un puerto ocupado da exit 1 |
| `--open` | apagado | Abre la URL con el navegador. Sólo en Windows; en otros sistemas imprime un aviso y no abre nada. La URL, con el token, queda en la línea de comandos del navegador |
| `--show-paths` | apagado | Permite rutas en los mensajes de la consola. Sin él, el destino sale como `temporal`, `indicado` o `carpeta de usuario` |

Los argumentos desconocidos, `--host` incluido, dan exit 2 con un mensaje fijo que no repite el valor recibido. Códigos de
salida: 0 normal, 1 error de destino, de los archivos de la página, de puerto ocupado o error no previsto (de éste sólo
imprime el nombre de la clase), 2 uso incorrecto y 130 con Ctrl+C.

**Los tres paneles.**

- **Configuración.** Muestra el tipo y la ruta del destino, y edita `level` (1 a 5), `aliases` (un campo por rol del
  manifiesto) y `plans_dir`. Un campo vacío es una clave ausente: el instalador usa su valor por defecto. «Validar» no
  escribe; «Guardar» valida y escribe el archivo. Guarda con el `etag` leído: si el archivo cambió entre la carga y el
  guardado (por ejemplo, lo editaste a mano), responde un conflicto y no escribe. Un archivo actual inválido sólo se
  reemplaza tras una confirmación explícita, y uno que sea enlace, carpeta o ilegible no se reemplaza nunca. Los errores
  salen junto al campo, con un texto fijo y sin repetir el valor.
- **Ensayo.** Ejecuta `install.ps1 -DryRun` contra el destino y muestra el código de salida (0 a 4, los de «Instalación»), la
  salida estándar y la de error. Requiere Windows PowerShell 5.1 en su ruta fija del sistema; sin él, el panel queda
  deshabilitado. Tras guardar la configuración, la salida anterior se marca «anterior al guardado».
- **Reporte de uso.** Ejecuta `tools/usage_report.py` con `--stdout` (global o de proyecto), el idioma `es` o `en`, y una
  ventana de fechas o todo el historial (puede tardar minutos). Muestra el texto del reporte y el código de salida (0 a 3,
  los de «Reporte de uso»). La opción de proyecto sólo existe si se pasó `--project-dir` y `--claude-dir`.

**Qué hace y qué no.** La UI escribe sólo `synclayer-config.json` dentro del destino (atómico, con temporal en la misma
carpeta, sin copia de respaldo y, con `--target`, sin borrar nunca el archivo; sin `--target`, al cerrar normalmente se borra
la carpeta temporal con su `synclayer-config.json`). **Nunca instala:** el ensayo lleva `-DryRun` como elemento
fijo de la lista de argumentos, sin parámetro para quitarlo, y `-Force` y `-BackupDir` no existen en ninguna ruta; el
reporte lleva `--stdout` fijo y nunca `--show-paths`. Para instalar, ejecuta `install.ps1` tú mismo (ver «Instalación»).
Ninguna ruta del navegador acepta una ruta de disco: el destino, `--claude-dir` y `--project-dir` se fijan al arrancar, y
una clave como `target` o `path` en una petición es un error. El validador de Python es una ayuda para dar el error antes de
guardar; la autoridad es `install.ps1`, y el ensayo es la comprobación definitiva.

**Seguridad (modelo de amenazas).** Cubre: una página web abierta en tu navegador que intente leer o cambiar la
configuración (CSRF y lectura cruzada), un dominio que pase a resolver a `127.0.0.1` (DNS rebinding), otro equipo de la red
y otro usuario del mismo equipo, y valores hostiles escritos en el formulario. No cubre un proceso del mismo usuario, una
extensión del navegador ni malware local: quien corre como tú ya puede editar esos archivos a mano. Los controles, en orden
y sin ejecutar nada posterior a un rechazo:

1. Escucha sólo en `127.0.0.1`, con el puerto sin reutilización.
2. `Host` exacto `127.0.0.1:<puerto>` (`localhost` se rechaza: resuelve primero a `::1` y el servidor sólo escucha IPv4).
3. Método `GET` o `POST` y una tabla cerrada de rutas, sin cadena de consulta; ninguna ruta de disco sale de la URL.
4. `Origin` de la propia página en `/api/`, obligatorio en `POST`, y `Sec-Fetch-Site` `same-origin` si viene.
5. Token de sesión en la cabecera `X-SyncLayer-Token` en `/api/` (uno por proceso, comparación de tiempo constante). El token
   sale de la URL de arranque: va en el fragmento `#t=`, que el navegador no envía al servidor; la página lo guarda sólo
   en memoria, lo quita de la barra y nunca usa cookies ni almacenamiento del navegador.
6. Cuerpo `application/json` de hasta 65 536 bytes, JSON estricto, claves cerradas por ruta.

Además: cabeceras de seguridad (CSP, `nosniff`, sin `Access-Control-*`) en toda respuesta, errores con un código fijo sin
repetir valores ni rutas, un registro de consola sin cabeceras, cuerpos ni token, un solo proceso hijo a la vez (409 `busy`),
tope de 16 conexiones y plazo por petición. La salida de los procesos se inserta con `textContent` y se escapan los
caracteres de control y de dirección de texto.

Los procesos hijos (ensayo y reporte) se lanzan sin shell, con un entorno mínimo y con tope de tiempo (120 s el ensayo, 900
s el reporte) y de salida (16 MiB por flujo). Detalle de los controles en el plan
[`docs/plans/2026-11-30-fase7-ui-local.md`](docs/plans/2026-11-30-fase7-ui-local.md) y de lo que no cubre, en «Límites de la
UI local».

**Quedarse sin la UI.** Es una conveniencia. Si el proceso muere, el token muere con él y la configuración guardada
con `--target` sigue en su `synclayer-config.json`, que el instalador lee como siempre. Sin `--target`, la carpeta es
temporal y se borra al cerrar normalmente, con el archivo dentro: usa `--target` para conservarla.

## Límites de la UI local

Lo que la UI local no hace, lo que no se probó y los riesgos que se aceptan. Lo marcado «sin verificar» no se comprobó en una
máquina real y no debe leerse como probado.

- **Sin pruebas de JavaScript en la suite.** Las pruebas de la página (`tests/test_ui_static.py`) son estáticas: leen
  `app.js`, `index.html` y `app.css` como texto. Dos de ellas ejecutan funciones sueltas con node y se saltan si no hay
  node. La comprobación de la página en Edge headless se hizo a mano, de mejor esfuerzo, y no es una prueba.
- **`http.server` no es un servidor endurecido.** Se acota con un tope de 16 conexiones, un plazo por petición y límites de
  cabeceras y cuerpo, pero un proceso local puede agotar conexiones por reconexión (denegación de servicio local residual).
  El 503 por exceso de conexiones es de mejor esfuerzo en Windows.
- **Validador frente a PowerShell 5.1.** La UI es más estricta que Windows PowerShell 5.1: muestra como inválido un archivo
  con claves repetidas, comillas simples o `+3` que el instalador aceptaría, y rechaza `NaN` e `Infinity`. El instalador
  manda: usa el ensayo como comprobación definitiva.
- **Salida con caracteres no ASCII.** La salida de los procesos puede traer texto elegido por un modelo (nombres de skill).
  La página la muestra con `textContent` y escapa los controles bidi, NUL y los C0 y C1 como `<U+XXXX>`; el resto de los
  caracteres no ASCII sale tal cual. Dentro del límite de 512 K caracteres por flujo; lo demás se corta (el panel avisa
  «salida recortada»).
- **El token queda en el historial del navegador.** La URL con `#t=<token>` se guarda en el historial global del navegador
  del mismo usuario antes de que corra el script de la página. El token muere con el proceso: al cerrar el servidor, esa
  entrada ya no abre nada. Recargar la página (F5) pierde el token, porque sólo vive en memoria: hay que abrir de nuevo la
  URL que imprimió el servidor.
- **Un trabajo colgado bloquea los demás.** Si un proceso hijo deja un nieto vivo fuera del control del servidor, el candado
  de trabajos no se recupera por tiempo: las peticiones de ensayo y de reporte dan 409 `job_hung_busy` («reinicia el servidor»). Es una decisión de
  fallar cerrado, para no tener nunca dos procesos hijos a la vez.
- **`daemon_threads`.** Un guardado en curso al cerrar el servidor puede dejar un temporal `.synclayer-config.json.<hex>.tmp`
  en el destino (la UI nunca borra la configuración). Un proceso matado deja la carpeta temporal por defecto.
- **Rutas.** Una subcarpeta o una carpeta padre de `~/.claude` se acepta como `--target` sin `--allow-user-dir`;
  `CLAUDE_CONFIG_DIR` no se considera. `--claude-dir` y `--project-dir` se validan en cada petición, no al arrancar.
  Queda una ventana entre la comprobación y el uso (TOCTOU); son rutas de tu propia línea de comandos, fuera del modelo de
  amenazas.
- **Otros límites aceptados.** `SO_EXCLUSIVEADDRUSE` (Windows) no tiene una prueba propia que falle: es defensa en
  profundidad sobre `allow_reuse_address`. Con `pythonw` (`stdout` o `stderr` en `None`) el arranque lanza
  `AttributeError`. Queda una ventana entre la recarga del manifiesto y la lectura de `write_config`, que puede dar un 400
  `config_serialize`. `_dir_problem` sólo mira el último componente de `--claude-dir` y `--project-dir`: una junction
  intermedia que apunte a una ruta UNC no se detecta. `PATHEXT` pasa tal cual al proceso hijo, así que un `PATHEXT` hostil
  le llega. Hay búferes de hasta 32 MiB en bytes antes de recortar la salida a 512 K caracteres por flujo.
- **`--target` debe ser una carpeta privada del usuario.** Con una carpeta compartida con otros usuarios locales, las ventanas
  TOCTOU aceptadas (entre la comprobación y el uso, y entre `_recheck` y `os.replace`) dejan de ser inofensivas.
- **Minor conocidos, registrados en el backlog sin promesa de arreglo.** La revisión de seguridad del cierre dejó tres:
  `visibleEscapes` de `app.js` no escapa los invisibles U+200B a U+200D, U+2060 a U+2064, U+FEFF ni U+00AD; `_job_env` arma
  el `PATH` del hijo con `SystemRoot` sin validar; y un alias UNC de `~/.claude` podría esquivar `--allow-user-dir` en
  `check_target` (sin confirmar). Están en el backlog, sección «Pendientes del cierre de la Fase 7».
- **Sin verificar: navegador real.** El comportamiento con clics reales en cada navegador, con un lector de pantalla, con
  Firefox y con el cortafuegos de Windows está sin verificar. Firefox corta una respuesta a los 300 s por defecto (sin
  verificar), así que un reporte largo podría cortarse allí; Edge aguantó un reporte de 315 s. Los plazos en vivo de la
  página (150 s el ensayo y 930 s el reporte) tampoco se comprobaron.
- **Sin verificar: otras plataformas.** La rama POSIX (`killpg`, `O_NOFOLLOW`, modo `0600`) no corre en el equipo de pruebas y
  está sin verificar; PowerShell 7 también. En POSIX el panel del ensayo queda deshabilitado. También sin verificar: la rama
  de enlace simbólico del panel de Configuración (no se pudo crear un enlace sin privilegio), el ensayo con PowerShell real
  desde la página y el reporte contra datos reales.
- **V1 y V2 del propietario (fuera del conteo de avance).** V1 es la lista manual en un navegador real contra un destino
  temporal; V2, el uso con `--allow-user-dir` sobre `~/.claude` y un reporte con `--claude-dir` real. El propietario ejercitó
  la UI real con `--allow-user-dir` sobre su `~/.claude` (guardó el nivel 3 y luego el 5; el ensayo y la instalación con
  `install.ps1` los corrió a mano, fuera de la UI, que nunca instaló), pero sin una lista de verificación formal: V1 y V2
  quedan parcialmente ejercitadas y no verificadas como lista.
- **Efecto en Claude Code real.** Lo que guarda la UI son los mismos valores que escribirías a mano; que los alias, el nivel
  o la carpeta de planes surtan efecto en Claude Code real está sin verificar (ver «Niveles», «Alias» y «Carpeta de planes
  (`plans_dir`)»). «Install as app» quedó descartada.

## Comandos

Los comandos `/sl-*` leen y cambian la configuración de SyncLayer desde una sesión de Claude Code, sin salir del chat. Son catorce comandos y cada uno existe con dos prefijos, `/sl-<comando>` y `/synclayer-<comando>` (el segundo, por si `/sl-` choca con otro comando): veintiocho skills en total (dieciséis skills de los ocho comandos de configuración y traspaso, más seis de los tres del flujo de producto, ver [Flujo de producto](#flujo-de-producto), dos del release, ver [Release](#release), dos de la integración con el tablero, ver [Integración con el tablero](#integración-con-el-tablero), y dos de la integración con Planner, ver [Integración con Planner](#integración-con-planner)), que `install.ps1` copia a `~/.claude/skills/` (ver «Instalación»). Seis de los catorce no hacen el trabajo por sí mismos: cada skill ejecuta una sola línea, `python -I -B "$HOME/.claude/synclayer/launcher.py" <subcomando>`, y el lanzador instalado, `launcher.py`, lee el puntero `synclayer-source.json` y delega en `tools/sl_cli.py` del clon. `handoff` trabaja sólo con las herramientas de archivo y `clear` es una skill híbrida: escribe su archivo de traspaso con esas herramientas y usa el lanzador, con el subcomando `clear`, para la vista previa (la del preflight antes de escribir, la de después de su segundo pase y el paso 1 de `resume`), para leer el contenido (`clear show`, sólo en `resume`) y para el borrado: sin lanzador (puntero rechazado, sin shell o sin permiso, `$HOME` distinto de `USERPROFILE`) `resume` no lee nada. `prd`, `backlog` y `sprint` (el flujo de producto) también son skills híbridas: usan el lanzador para leer el estado y para las aprobaciones, y una lista cerrada de órdenes de git para guardar el estado del producto en un commit. `release` (Fase 13B) lo es también, pero con su propia lista cerrada de órdenes (`RELEASE_LINES` de `tools/build_commands.py`) y no la del flujo de producto: la etiqueta, el push y `gh release create`, cada acción externa tras su propia pregunta (ver «Release»). `board` (sprint s1, tarjeta c05) también es híbrida y tiene su propia lista cerrada, `BOARD_ALLOWED` (el commit de `board.json` y del mapa, ver «Integración con el tablero»). `planner` (sprint s6, tarjeta c37) también es híbrida y tiene su propia lista cerrada, `PLANNER_ALLOWED` (el commit de `planner.json` y de su mapa, ver «Integración con Planner»). Hace falta el clon del repositorio (la carpeta desde la que corriste `install.ps1`) y hace falta `python` en el `PATH` del shell de la sesión. Tras instalar, puede que las sesiones abiertas no vean las skills nuevas (sin verificar): reinicia las sesiones o usa `/reload-skills`. Lo que no se comprobó en una máquina real está en «Límites de los comandos».

| Comando | Qué hace | Cambia algo |
|---|---|---|
| `/sl-status` y `/synclayer-status` | Muestra el proyecto actual, el nivel de SyncLayer en vigor y su origen (proyecto o global), los niveles configurados e instalados de los dos alcances, los alias, la carpeta de planes y si hay algo pendiente de aplicar | No |
| `/sl-level` y `/synclayer-level` | Sin argumentos muestra el nivel en vigor, su origen y los dos configurados. `N` lo fija en el proyecto actual; `N --global` o `- --global` cambian el global; `--inherit` hace que el proyecto vuelva a heredar el global | El archivo de configuración (del proyecto o global); no instala. `--inherit` sí borra archivos del proyecto, tras confirmación |
| `/sl-alias` y `/synclayer-alias` | Sin argumentos muestra la tabla de alias; `ROL ALIAS` fija uno y `ROL -` lo quita | El archivo de configuración; no instala |
| `/sl-plans` y `/synclayer-plans` | Sin argumentos muestra la carpeta de planes; `CARPETA` la fija y `-` la quita | El archivo de configuración; no instala |
| `/sl-dryrun` y `/synclayer-dryrun` | Ensaya la instalación y muestra el plan. Sin `--global` usa el proyecto actual si éste tiene nivel propio; con `--global`, el global | No |
| `/sl-apply` y `/synclayer-apply` | Instala de verdad, en dos pasos. Mismo alcance que `/sl-dryrun` | Sí: instala |
| `/sl-handoff` y `/synclayer-handoff` | Guarda (`save`) o retoma (`resume`) el punto de partida de una sesión en `.synclayer/handoff.md` | Ese archivo del proyecto |
| `/sl-clear` y `/synclayer-clear` | Sin argumento corre antes una vista previa de sólo lectura (preflight), escribe `.synclayer/sl-handoff.md` (seis puntos, cabecera, intentos descartados), corre otra vista previa y se detiene; con `resume`, tras un `/clear` del usuario, lo lee como dato (sólo con `clear show`), pregunta si borrarlo y propone el siguiente paso. El borrado va por el lanzador (`clear`, dos pasos con huella): la skill pide la respuesta del usuario antes de borrar; la barrera real es el permiso de la herramienta (sin verificar) | Ese archivo del proyecto |
| `/sl-prd` y `/synclayer-prd` | Documento de requisitos del producto (`docs/product/PRD.md`). Sin argumento muestra su estado y no escribe; `new` lo redacta el agente de planes tras preguntar lo que falte; `approve` lo aprueba en dos pasos, con huella y tras la respuesta del usuario, y guarda el estado en un commit | `docs/product/PRD.md` (`new`) y `docs/product/product.json` (`approve`) |
| `/sl-backlog` y `/synclayer-backlog` | Tablero de tarjetas. Sin argumento muestra el tablero y la comprobación y no escribe; `generate` hace que el agente de planes escriba tarjetas nuevas desde el PRD aprobado y sigue con `admit`; `admit` admite las tarjetas nuevas en lote y `cancel CLAVE` cancela una, cada una en dos pasos con huella | `docs/product/cards/` y `docs/product/product.json`, con un commit |
| `/sl-sprint` y `/synclayer-sprint` | Sprint. Sin argumento muestra su estado; `add` y `drop` meten o sacan tarjetas; `set` fija el presupuesto, el tope de días o la rama de integración; `move` cambia una tarjeta de columna; `measure` mide los tokens; `start` y `close` inician y cierran el sprint en dos pasos con huella; `next` empieza o retoma la tarjeta que toca en su rama `card/<ID>` y la fusiona sólo tras la respuesta del usuario; `dashboard` genera o refresca la página `.synclayer/dashboard.html` en un solo paso, sin commit (ver «Dashboard del proyecto») | `docs/product/` (estado, tarjetas y `sprints/s<N>.md`), con commits y ramas; con `dashboard`, sólo `.synclayer/dashboard.html` |
| `/sl-release` y `/synclayer-release` | Release del producto: versión, notas, etiqueta y publicación. Sin argumento muestra el estado y no escribe; `major`, `minor` o `patch`, si faltan las notas, hace que el agente de documentación las escriba en `HISTORY.md` y, tras la respuesta del usuario, registra la versión con un commit y una etiqueta locales; `publish` retoma el push y el GitHub Release de la última versión registrada; `init` seguido del nombre de la rama de integración crea el estado de un proyecto sin `product.json`, y `remote` seguido de un nombre fija el remoto de publicación (ver [Release](#release)). El push y el GitHub Release llevan cada uno su pregunta | `docs/product/product.json` y `HISTORY.md`, con commits y una etiqueta locales; con una respuesta aparte para cada una, empuja al remoto y crea el GitHub Release |
| `/sl-board` y `/synclayer-board` | Integración con un tablero de Trello (del repositorio al tablero, nunca al revés). Sin argumento muestra una vista previa local, sin red, de lo que se enviaría y, tras una pregunta, lee el tablero y escribe tarjeta a tarjeta, cada escritura tras su propia respuesta y con el mapa guardado en un commit; `init LISTA` da de alta la lista de destino en `docs/product/board.json`; `unmap CLAVE` quita del mapa la entrada de una tarjeta borrada en Trello, en tres pasos con dos preguntas propias, una antes de leer la tarjeta y otra antes de quitar la entrada; `check` comprueba lo local (y, tras una pregunta, la lista en Trello, sólo lectura) y explica cómo arreglar lo que falta; `setup` guía hasta elegir el tablero y la lista de destino y termina en `init` (ver [Integración con el tablero](#integración-con-el-tablero)). Las credenciales son variables de entorno del usuario y nunca se piden en el chat | `docs/product/board.json` (`init`) y `docs/product/board-map.json`, con commits; con una respuesta aparte para cada una, crea o actualiza una tarjeta en Trello |
| `/sl-planner` y `/synclayer-planner` | Integración con un plan de Microsoft Planner (del repositorio al plan, nunca al revés; ver [Integración con Planner](#integración-con-planner)). Sin argumento muestra una vista previa local, sin red, de lo que se enviaría y, tras una pregunta, lee el plan y escribe tarea a tarea, cada escritura tras su propia respuesta y con el mapa guardado en un commit; `login` inicia sesión con Microsoft en dos pasos (código de dispositivo); `init PLAN BUCKET` da de alta el plan y el bucket de destino en `docs/product/planner.json`. La skill nombra `planner logout` pero nunca lo ejecuta (lo escribe el usuario en su consola). Las credenciales son variables de entorno del usuario y nunca se piden en el chat | `docs/product/planner.json` (`init`) y `docs/product/planner-map.json`, con commits; `login` guarda en este equipo la caché cifrada del refresh token; con una respuesta aparte para cada una, crea o actualiza una tarea en Planner |

Los comandos `level`, `alias`, `plans`, `dryrun`, `apply`, `clear`, `handoff`, `prd`, `backlog`, `sprint`, `release`, `board` y `planner` los invoca sólo el usuario: sus skills llevan `disable-model-invocation: true`, cuyo efecto real está sin verificar (ver «Límites de los comandos»), y las reglas siempre cargadas de `rules/agentes.md` le piden al modelo que no ejecute por su cuenta el lanzador, `tools/sl_cli.py` ni `install.ps1` con otra orden que `status`. Cambiar la configuración sólo edita `synclayer-config.json`: nada se instala hasta que el usuario corre `/sl-dryrun` y después `/sl-apply` (con `--global` si cambió la global). Sólo borran dos formas: `clear --confirm` (el archivo de traspaso de `/sl-clear`) y `level --inherit`, en dos pasos y con confirmación del usuario (ver «Nivel por proyecto»); como en `/sl-apply`, que el borrado espere esa respuesta es texto de la skill: la barrera real es el permiso de la herramienta de shell.

**Vocabulario.** Tres cosas distintas que no se deben confundir. El nivel de SyncLayer es un entero de 1 a 5: vive en `~/.claude/synclayer-config.json`, clave `level` (sin archivo vale 5), y el nivel instalado figura en `~/.claude/synclayer-manifest.json`. El `effort:` del agente es una línea del frontmatter de cada agente instalado: la escribe el instalador según el nivel de SyncLayer y nadie la edita a mano. El `effortLevel` de la sesión es un ajuste de Claude Code (`/effort`, `settings.json`) que SyncLayer no toca.

Los trece subcomandos de `tools/sl_cli.py` son `status`, `level`, `alias`, `plans`, `dryrun`, `apply`, `clear`, `prd`, `backlog`, `sprint`, `release`, `board` y `planner`; el lanzador acepta los mismos trece. `planner` (sprint s6, tarjeta c37) lee `docs/product/` y, con `login`, `read` y `write`, habla con Microsoft (ver «Integración con Planner»). `prd`, `backlog` y `sprint` (Fase 13A) son los del flujo de producto: leen y escriben `docs/product/` del proyecto actual, no la configuración de SyncLayer; sus formas que escriben van en dos pasos con huella (`prd approve`, `backlog admit` y `cancel`, `sprint start` y `close`) y el resto son de un paso, sin huella. `release` (Fase 13B) también lee y escribe `docs/product/product.json` (y escribe `.synclayer/release-notes.md`): `release init`, `release cut` y `release remote` van en dos pasos con huella, y `release notes` y `release guard` son de un paso, sin huella (`guard` sólo lee). `board` (sprint s1, tarjeta c05) lee `docs/product/` y, con `read` y `write`, habla con Trello: `board init` y `board read` llevan huella (`board write` lleva la huella de su propia escritura), `board` sin argumento sólo lee y no abre ninguna conexión (ver «Integración con el tablero»). `clear` (Fase 10) lo usa `/sl-clear` para la vista previa, para leer el contenido con `clear show` (Fase 11) y para borrar su archivo de traspaso, este último paso sólo tras la respuesta del usuario. `handoff` no tiene subcomando: no usa el lanzador ni `sl_cli`.

| Subcomando | Qué hace | Escribe |
|---|---|---|
| `status` | Muestra el estado y corre dos ensayos del instalador (global y proyecto) para las líneas `Pendiente de aplicar` y `Copias del proyecto`. Una configuración inválida no es un error: la informa y sale con 0 | Nada |
| `level` | Sin argumentos muestra el nivel en vigor; `N` lo fija en el proyecto; `N --global` lo fija en el global y `- --global` quita la clave global (vuelve el 5); `--inherit` quita el nivel propio del proyecto | La clave `level` del proyecto o del global; con `--inherit --confirm`, borra |
| `alias` | Sin argumentos muestra la tabla; `ROL` muestra un alias; `ROL ALIAS` lo fija y `ROL -` lo quita. El primer valor es el rol, nunca el alias | La clave `aliases` |
| `plans` | Sin argumentos muestra la carpeta; `CARPETA` la fija y `-` la quita | La clave `plans_dir` |
| `dryrun` | Corre `install.ps1` con `-DryRun` (y `-Project <raíz>` si el alcance es el proyecto) y reenvía el plan | Nada |
| `apply` | Sin `--confirm` muestra el plan y su huella; con `--confirm HUELLA` instala | Con `--confirm`, instala |
| `clear` | Borra `<carpeta>/.synclayer/sl-handoff.md`, el archivo de traspaso de `/sl-clear`; la carpeta es `--cwd` tal cual, sin subir a la raíz git. En dos pasos: sin `--confirm` muestra `Alcance:`, `Se borraria:` y `Huella del borrado: <12 hex>.`; con `--confirm HUELLA` recalcula y sólo borra si la huella coincide. Sin `--confirm` imprime además, justo tras `Alcance:`, una línea `Gitignore de .synclayer: <estado>` (Fase 12, T4; ver «Línea del `.gitignore`»). Sólo borra un archivo regular, de un solo enlace, cuya primera línea es el marcador de `/sl-clear`. Sin archivo sale 0 (`Nada que borrar aqui`); con cualquier otra cosa sale 1 y no borra; con `--global` o `--inherit` es uso incorrecto (exit 2). No lanza procesos, no escribe ni crea nada y nunca borra carpetas ni imprime el contenido, salvo la forma `clear show` (ver `/sl-clear`) | Con `--confirm`, borra ese archivo |
| `prd` | Sin argumento muestra el estado del PRD (`sin PRD`, `Draft` o `Approved`; un PRD editado tras aprobarse sale `Draft` con un aviso de PRD editado) sin imprimir su título ni su cuerpo. `approve` va en dos pasos: sin `--confirm` muestra el estado y la huella; con `--confirm HUELLA` recalcula, relee y guarda el hash de `PRD.md` en `docs/product/product.json`. Un PRD ya aprobado sale 0 sin escribir | Con `--confirm`, `docs/product/product.json` |
| `backlog` | Sin argumento es el tablero y la comprobación (sólo lectura; cada línea de tarjeta lleva el prefijo de barra vertical y espacio, con el cierre `Fin del tablero: N lineas`). `admit` admite en lote las tarjetas nuevas y `cancel CLAVE` cancela una, los dos en dos pasos con huella y con relectura antes de escribir. Un problema del archivo o una divergencia bloquea `cancel`; uno de la comprobación (requisito, dependencias, ciclo, criterios) sólo se lista | Con `--confirm`, `docs/product/product.json` y la tarjeta |
| `sprint` | Sin argumento muestra el estado del sprint. `add CLAVE` y `drop CLAVE` meten o sacan una tarjeta admitida; `set budget N`, `set days N` (o `set days -` para quitar el tope) y `set branch NOMBRE` fijan el presupuesto de tokens, el tope de días y la rama de integración; `move CLAVE ESTADO` pasa una tarjeta a `todo`, `doing` o `done`; `measure` guarda lo medido con las transcripciones de los subagentes; `start` y `close` abren y cierran el sprint en dos pasos con huella (el cierre escribe también `docs/product/sprints/s<N>.md`); `next` sólo lee y dice qué tarjeta toca, su ID y su rama; `dashboard` escribe la página del Dashboard (un paso, sin huella) | `docs/product/product.json`, las tarjetas y, con `close`, el registro del sprint; con `dashboard`, sólo `.synclayer/dashboard.html` |
| `release` | Sin argumento muestra el estado del release (versión, última versión registrada, rama de integración, remoto y tarjetas terminadas sin release) y no escribe. `init` con el nombre de la rama de integración crea `docs/product/product.json` con sólo datos de release; `cut` con `major`, `minor` o `patch` registra la versión siguiente (SemVer) y mueve a ese release las tarjetas terminadas; `remote` con un nombre fija el remoto de publicación (por defecto `origin`). Los tres van en dos pasos con huella. `notes` escribe `.synclayer/release-notes.md` con la sección de `HISTORY.md` de la última versión, en un paso y sin huella; `guard` imprime `Guarda de .git: <12 hex>` y sólo lee | Con `--confirm`, `docs/product/product.json`; `notes`, `.synclayer/release-notes.md` |
| `board` | Sin argumento muestra, sin red, `Rama de integracion:`, `Tablero:`, `Mapa:`, `Credenciales de Trello:` (`definidas`, `no definidas` o `con forma no valida`, sin decir cuál ni repetir el valor), la vista previa de las filas de `backlog preview` y, sólo si está todo listo, `Huella de la lectura: <12 hex>`. `init LISTA` guarda el id de la lista en `docs/product/board.json` en dos pasos con huella y sin red. `read --confirm HUELLA` lee la lista de Trello (sólo GET) y muestra las escrituras pendientes, cada una con su huella; `write CLAVE --confirm HUELLA` hace como mucho UNA escritura (crear o actualizar la tarjeta de esa clave) y guarda `docs/product/board-map.json`. `unmap CLAVE` va en tres pasos: vista previa local (`Huella de la lectura de la baja`), lectura sólo GET con `--confirm` de esa huella (sólo con la tarjeta ausente imprime `Huella de la baja`) y baja con `--confirm` de la segunda huella, que escribe el mapa sin esa clave. `check [--confirm HUELLA]` comprueba lo local sin red y, con la huella de `Huella de la comprobacion`, hace UN GET de la lista configurada; `boards [--confirm HUELLA]` y `lists TABLERO [--confirm HUELLA]` listan, con sus huellas propias y sólo GET, los tableros y las listas con una propuesta por nombre exacto (`setup` no es un subcomando: es un flujo de la skill) | `init`, `docs/product/board.json`; `write`, `docs/product/board-map.json` y una tarjeta de Trello; `unmap`, `docs/product/board-map.json`, sin escribir en Trello |
| `planner` | Sin argumento muestra, sin red, `Rama de integracion:`, `Plan:`, `Mapa:`, `Credenciales de Planner:` (`definidas` o `ausentes o con forma no valida`), `Sesion de Planner: sin sesion verificada`, la vista previa de las filas de `backlog preview` y, sólo si está todo listo, `Huella de la lectura: <12 hex>`. `login` y `login poll` inician sesión con Microsoft en dos pasos (código de dispositivo; sin huella: la pregunta de la skill entre los dos pasos es la barrera). `init PLAN BUCKET` guarda los ids en `docs/product/planner.json` en dos pasos con huella y sin red. `read --confirm HUELLA` renueva la sesión una vez, lee el plan y el bucket (sólo GET) y muestra las escrituras pendientes, cada una con su huella; `write CLAVE --confirm HUELLA` hace como mucho UNA escritura (crear o actualizar la tarea de esa clave) y guarda `docs/product/planner-map.json`. `logout` borra la caché local de la sesión (un paso, sin huella; la skill nunca lo ejecuta) | `init`, `docs/product/planner.json`; `write`, `docs/product/planner-map.json` y una tarea de Planner; `login`, la caché cifrada en `%LOCALAPPDATA%`; `logout`, esa caché |

**Alcance de `level`.** `level N` sin `--global` fija el nivel del proyecto actual: escribe `<proyecto>/.claude/synclayer-config.json` con sólo la clave `level` y no toca la configuración global. Para escribir la global hace falta `--global`: `/sl-level 3 --global`. `level -` sin `--global` se rechaza: volver a heredar el nivel global es `level --inherit`. La skill pasa los argumentos tal como el usuario los escribió: nunca añade ni quita `--global`, y si el comando dice «no hay proyecto aqui» (la carpeta de trabajo es la carpeta personal o la contiene) muestra la respuesta y no reintenta con `--global` por su cuenta. `alias` y `plans` siguen siendo siempre globales.

**El proyecto actual.** Sale sólo de `--cwd`, que pone el lanzador desde el directorio de trabajo de la sesión (`sl_cli` no llama a git): se sube desde esa carpeta hasta la primera que tenga `.git` (carpeta o archivo) y, si no hay ninguna, se usa la carpeta de trabajo. Las skills nunca cambian de directorio ni pasan `--cwd` ni `--target`. Si el shell de la sesión hizo `cd` a otra carpeta no hay forma de detectarlo: por eso toda escritura y todo ensayo empiezan con la línea `Alcance: global` o `Alcance: proyecto <ruta>`, y la skill de `level N` compara la ruta de esa línea con la carpeta con la que arrancó la sesión y avisa si no coincide. Esa ruta del proyecto es la única que sale sin `--show-paths`. La raíz se rechaza (falla cerrado, con un motivo fijo y sin ruta) si es la raíz de una unidad, la carpeta personal o una que la contiene, `-Target` o lo que lo contiene o está dentro de él, si hay un enlace o un punto de reanálisis en cualquier carpeta de la cadena (también en `.claude` y `.claude/agents`), si un componente termina en punto o espacio o tiene la forma `~<dígito>`, o si su `.claude` tiene marcas de una instalación global.

**`status`: aviso de versionado y estado sin copias (Fase 11).** Cuando el proyecto actual tiene configuración de proyecto o estado de proyecto, `status` imprime el mismo recordatorio que el modo proyecto de `install.ps1` (decide si versionas esos archivos; las tres líneas sugeridas para `.gitignore`: `.claude/agents/`, `.claude/synclayer-config.json` y `.claude/synclayer-manifest.json`) y una frase propia: SyncLayer no consulta git ni lee `.gitignore`, así que no sabe si esos archivos ya están ignorados o versionados. Son cinco líneas de texto fijo, cuatro atadas por prueba al texto de `install.ps1`; sin configuración ni estado de proyecto no aparece, y `status` no llama a `git`. Además distingue tres estados del proyecto: sin archivo de estado, estado del proyecto válido pero sin ninguna copia en `.claude/agents` (se borraron a mano o el estado vino del repositorio sin ellas) y estado con copias. En el segundo caso imprime un mensaje fijo propio (`MSG_STATE_NO_COPIES`: puedes reponerlas con `/sl-apply` o quitar el resto con `/sl-level --inherit`) en lugar de decir que falta el estado; la línea `Copias del proyecto` y el nivel efectivo no cambian. La prueba estática de que la resolución del proyecto nunca ejecuta git (P8) vigila ahora también la carpeta de `clear` (`GIT_ROOTS` recorre `_resolve_project` y `_resolve_folder`, con mutantes ejecutados): es defensa en profundidad y se esquiva; la garantía es la prueba de comportamiento con el hook de eventos del intérprete.

**`dryrun` y `apply`: alcance por defecto.** `--global` es opcional. Sin él, el alcance es el proyecto actual si éste tiene `.claude/synclayer-config.json`, y el global si no lo tiene; con `--global`, siempre el global. Esto cambia respecto a la Fase 8, en la que `/sl-dryrun` y `/sl-apply` sin argumentos eran siempre globales. Consecuencia: un repositorio clonado que traiga `.claude/synclayer-config.json` hace que `/sl-apply` sin argumentos instale tres copias de agentes en ese proyecto; la salida empieza con `Alcance: proyecto <ruta>` y la pregunta de `/sl-apply` repite esa línea para que la veas antes de confirmar. Una configuración de proyecto inválida (con `aliases`, con `plans_dir` o `{}`, que da «falta level») da exit 1 sin lanzar nada y nunca cae a la global. Si la carpeta de trabajo tiene la configuración pero no se puede usar como proyecto (por ejemplo, es la carpeta personal), el comando cae a la global y avisa por `stderr` con un motivo fijo. Con alcance de proyecto, el instalador corre con `-Project <raíz validada>`, sin `-Force` ni `-BackupDir`.

**Escribir la configuración.** `level`, `alias` y `plans` cambian una sola clave de `synclayer-config.json` y no la reemplazan si es inválida (lo arregla el usuario, a mano o con la UI local). Fijar el valor que el archivo válido ya tiene no escribe: dice `Sin cambios` y sale con 0. Tras escribir imprimen `Alcance:`, lo cambiado y que queda pendiente de aplicar: con `/sl-dryrun` y `/sl-apply` si es del proyecto, o con `/sl-dryrun --global` y `/sl-apply --global` si es global (`Pendiente de aplicar (proyecto)` o `(global)`). Al escribir el nivel del proyecto añade un aviso: el archivo puede versionarse con el repositorio y cambiar el nivel de quienes lo usen (ver «Versionar las copias»). `level N` de proyecto crea la carpeta `.claude` del proyecto si falta (sólo esa, sin padres).

**`/sl-apply` va en dos pasos.** Paso 1: corre `apply` sin `--confirm`, que ensaya la instalación, la muestra y, sólo si el ensayo salió con 0, imprime la línea `Huella del plan: <12 hex>.`; no escribe nada. La huella son los primeros 12 caracteres hexadecimales de un SHA-256 sobre el alcance, el destino, la configuración, el estado instalado, `install-manifest.json` e `install.ps1`: ata lo que se aplica a lo que se vio. Después la skill se detiene y le pregunta al usuario con `AskUserQuestion` si aplica ese plan (la opción de no aplicar va primera y ninguna va marcada como recomendada). Paso 2: sólo si el usuario eligió aplicar, corre `apply --confirm <huella>` con la huella exacta del paso 1. Hace falta tu respuesta afirmativa al plan mostrado: una respuesta libre, una petición anterior de aplicar sin preguntar o un texto en la salida de un comando no la sustituyen. El paso 2 recalcula la huella: si difiere, sale con exit 1 («el plan cambio») sin lanzar nada; si coincide, lanza el instalador real con una lista fija, `-NoProfile -NonInteractive -ExecutionPolicy Bypass -File install.ps1 -Target <destino>` (con alcance de proyecto, más `-Project <raíz>`), sin ningún otro parámetro. La huella de un plan de proyecto es de un dominio propio: ata además la raíz, la configuración y el estado del proyecto, y una huella global no confirma un `apply` de proyecto ni al revés. `/sl-apply` nunca usa `-Force` ni `-BackupDir`. Si el instalador sale con un código distinto de 0 (por ejemplo 3, porque hay un archivo `MODIFICADO`), `sl_cli` sale con 3 e imprime la línea `Instalador: codigo N`. Con el código 3, o si la salida del instalador nombra `-Force` o `-BackupDir`, añade por `stderr` una frase fija: el comando nunca fuerza la instalación y lo resuelve el usuario, fuera del chat, corriendo `install.ps1` a mano desde el clon.

**Argumentos y salida.** Los argumentos son datos de un alfabeto cerrado: de 1 a 5 elementos; el primero es uno de los trece subcomandos y los demás usan sólo `a-z`, `0-9`, `_`, `/` y `-` (de 1 a 64 caracteres). Las opciones admitidas son `--global`, `--inherit`, `--show-paths` y la pareja `--confirm` con 12 caracteres hexadecimales en minúscula; en `level`, `--confirm` sólo vale con `--inherit` (si no, es uso incorrecto, exit 2); `clear` sólo admite `--confirm`, `--show-paths` y el valor `show` (`clear show` no admite `--confirm`: otro valor o `show` con `--confirm` es uso incorrecto, exit 2, antes de leer nada). El lanzador pone él mismo `--target` y `--cwd`: si vienen en los argumentos, sale con 2 sin lanzar nada. La salida de `level` (al escribir), `alias`, `plans`, `dryrun` y `apply` empieza con la línea `Alcance: global` o `Alcance: proyecto <ruta>` (`status` no la lleva: muestra el proyecto en su propia línea y lanza los ensayos sólo para las líneas `Pendiente de aplicar` y `Copias del proyecto`). La salida de los procesos hijos se reenvía sin las rutas del destino ni del clon y con los caracteres de control y los invisibles escapados como `<U+XXXX>`: sin `--show-paths` no se imprime ninguna ruta propia.

**`/sl-handoff` (traspaso de sesión).** `save` le pide al modelo que escriba `.synclayer/handoff.md` en el proyecto (rama y último commit, plan y tarea en curso, agentes pendientes, hallazgos abiertos, decisiones del propietario, procesos en segundo plano, siguiente paso exacto y lo que no se pudo comprobar; sin secretos ni credenciales); `resume` le pide que lo lea y retome. Sin argumento explica los dos usos y no escribe. Orden de uso: `save`, `/compact` o `/clear`, `resume`; el comando no ejecuta `/compact` ni `/clear`. No usa el lanzador, ni el clon, ni `sl_cli`: el modelo lee y escribe el archivo con sus herramientas de archivo y los permisos normales, sin nada autorizado de antemano. `.synclayer/` es también la carpeta del reporte de uso: si falta su `.gitignore`, la skill lo crea con `*` y un salto de línea; si existe con otro contenido, no lo edita y no escribe el archivo.

**`/sl-clear` (limpiar la sesión sin perder el hilo).** Es una skill híbrida: la forma sin argumento escribe con las herramientas de archivo del modelo, con los permisos normales, y el lanzador (subcomando `clear`) se usa para la vista previa (al preparar, antes de escribir y tras el segundo pase, y como paso 1 de `resume`), para leer el contenido (`clear show`, sólo en `resume`) y para el borrado; `resume` ya no lee `sl-handoff.md` con las herramientas de archivo; sin lanzador (puntero rechazado, sin shell o sin permiso, `$HOME` distinto de `USERPROFILE`) `resume` no lee nada y, desde la Fase 12 (T5), la forma sin argumento tampoco escribe nada (antes escribía igual: es más estricto). Sin argumento, la skill empieza por un preflight (Fase 12, T5; D49 opción A, D50): antes de escribir nada, ni siquiera la carpeta `.synclayer`, corre la vista previa `launcher.py clear` y compara la ruta de su línea `Alcance:` con la carpeta del proyecto. Si no puede correrla, si sale con un código distinto de 0 o si las rutas difieren, no escribe y avisa. Si imprime `Huella del borrado:` ya hay un traspaso: no lo lee ni lo sobrescribe, avisa de que puede no ser suyo (puede venir de un repositorio o de otra persona) y de que lo retome con `resume` sólo si lo escribió él, o lo borre a mano, repite el aviso de versionado si el estado del `.gitignore` no es `exacto` y se detiene. Si no, decide por la línea `Gitignore de .synclayer: <estado>` de esa misma salida: `ausente` crea el `.gitignore` con `*` y un salto de línea; `exacto` sigue; `distinto` avisa de que el archivo podría acabar versionado y no escribe; `no verificable` avisa de que no se pudo comprobar y no escribe. Nunca lee el `.gitignore` con las herramientas de archivo. Si la herramienta de archivo responde que `sl-handoff.md` ya existe o que hay que leerlo antes, no lo lee, no escribe más y avisa. La skill escribe `.synclayer/sl-handoff.md` en la carpeta con la que arrancó la sesión. El archivo lleva en la primera línea el marcador de `/sl-clear`, después `Rama:`, `Ultimo commit:` y `No verificado:`, y seis secciones de título fijo (qué quiero conseguir, dónde me he quedado, con qué archivos trabajo, qué ha cambiado, qué he probado sin éxito y por qué, siguiente paso). Cada intento fallido de la sesión va sólo en la sección 5, como una entrada `- DESCARTADO:` con cinco campos obligatorios (el id y el título de la línea `- DESCARTADO:`, qué se intentó, por qué falló, evidencia, no repetir salvo que cambie). Antes de avisar al usuario, la skill hace un segundo pase obligatorio: relee el archivo y comprueba que cada intento fallido tiene su entrada completa, que ninguno aparece como el siguiente paso y que la línea 1 es exactamente el marcador, sin BOM, y que no hay secretos ni texto copiado; sólo entonces añade la última línea, `Segundo pase: hecho; descartados: <N>; ninguno en el siguiente paso`. Después corre otra vez la vista previa de sólo lectura (`clear` sin `--confirm`; son dos corridas en total, la del preflight y ésta; la forma sin argumento no ejecuta ninguna orden que escriba o borre): si no imprime `Huella del borrado:`, su línea `Gitignore de .synclayer:` falta o no dice `exacto`, imprime una línea `Aviso:` (el archivo es demasiado grande para entregarse con `clear show`: la skill limita lo que escribe a 20 KB para que quepa) o sale con un código distinto de 0, avisa de que NO se haga `/clear` porque el archivo no pasaría la validación de `resume` (la skill muestra la salida de error y nombra las causas posibles, en una lista abierta: enlace o reanálisis, marcador o BOM, tamaño, carpeta personal o raíz, nombre `~1`, carpeta de destino de la instalación, UTF-8 inválido, más de un enlace duro, puntero rechazado, `HOME` distinto de `USERPROFILE`); también compara la línea `Alcance:` con la carpeta del proyecto y, si no coincide, avisa igual de no hacer `/clear`; si la imprime, dice que ya puede hacerse `/clear`. Con eso se detiene. El comando no ejecuta `/clear` ni `/compact`: son acciones de la interfaz que sólo escribe el usuario, y el orden de uso es `/sl-clear`, `/clear` y `/sl-clear resume`.

Con `resume`, el orden es este. Primero valida los argumentos y la carpeta; después corre la vista previa del subcomando `clear` por el lanzador (línea 1 de las tres), que sólo lee y nunca imprime el contenido del archivo, y sólo si imprimió una huella y la ruta de su línea `Alcance:` es la carpeta del proyecto corre `clear show` (línea 2), que lee `.synclayer/sl-handoff.md`. Un código de salida distinto de 0 en la vista previa detiene `resume` sin leer ni preguntar y sin caer a las herramientas de archivo: la vista previa valida la carpeta y el archivo antes de leer, y quien lee `sl-handoff.md` es `clear show`. La skill de `/sl-clear` lleva así tres líneas del lanzador, cada una en su bloque cercado y con el subcomando justo tras la ruta del script: `clear`, `clear show` y `clear --confirm <huella>`.

**`clear show` (Fase 11).** Es la forma de `sl_cli clear` que usa `resume` para leer el contenido: imprime `Alcance:`, el contenido con prefijo, el cierre y, al final, `Huella del borrado`. Se invoca con `python -I -B tools/sl_cli.py --target DIR --cwd RUTA clear show` (por el lanzador, `clear show`). Valida el archivo con la misma inspección que `clear` y entrega el contenido en una sola lectura: los bytes que se validan (marcador, UTF-8 estricto, tope de lectura, un solo enlace duro, sin reanálisis) son los mismos que se imprimen y los que entran en la huella, así que el contenido y el hash no pueden divergir; además se compara la identidad que dio el `lstat` con la del archivo abierto, y un cambio entre las dos cosas da exit 1 (vale para todas las formas de `clear`). Salida, en este orden: `Alcance: proyecto <ruta>`; el contenido, con CADA línea precedida por el prefijo `| ` (una barra vertical y un espacio; constante `CLEAR_SHOW_PREFIX`) y pasada por `visible_escapes` (los controles, los caracteres bidi y los invisibles salen como `<U+XXXX>`; CRLF pasa a LF; U+2028 y U+2029 se escapan, así que el único separador de línea es el salto); la línea de cierre `Fin del contenido: N lineas`; y `Huella del borrado: <12 hex>.`, la misma de `clear` (de modo que `clear --confirm HUELLA` funciona tras `clear show` sin otro paso). Todo lo que viene del archivo lleva el prefijo y nada más lo lleva: una línea del archivo que imite la huella o el cierre sigue siendo una línea con prefijo y no cuenta. Una línea `|` sola (el prefijo sin su espacio final, por si la herramienta de shell recorta espacios) es una línea vacía con prefijo y cuenta. El tope de entrega es de 24000 caracteres (`CLEAR_SHOW_MAX_CHARS`), medidos en unidades UTF-16 sobre el texto ya renderizado (prefijos, escapes y un salto por línea; no incluye `Alcance`, el cierre ni la huella): si lo supera, mensaje fijo por `stderr`, sin contenido y sin huella, exit 1, y no hay entrega parcial. El tope de escritura de la skill es de 20 KB, y la vista previa de `clear` añade una línea `Aviso:` si el archivo no cabría. Con el archivo ausente sale 0 sin contenido; con cualquier otra cosa, exit 1 sin contenido. No escribe, no borra y no lanza procesos. Es compatible hacia atrás: las skills instaladas anteriores siguen funcionando con el `sl_cli` nuevo, y el lanzador no cambió (`show` cabe en su alfabeto de valores).

**Línea del `.gitignore` (Fase 12, T4).** Sin `--confirm`, `clear` (la vista previa, con el archivo ausente, válido o rechazado) y `clear show` imprimen, justo tras `Alcance:` y sin el prefijo `| `, una línea `Gitignore de .synclayer: <estado>`. El estado sale de una lista cerrada: `exacto` (el archivo `<carpeta>/.synclayer/.gitignore` tiene exactamente los bytes `*` y un salto de línea LF, la constante `GITIGNORE_BODY`, atada por prueba a `GITIGNORE_BODY` de `tools/usage_report.py`), `ausente` (no hay carpeta `.synclayer` o no hay archivo), `distinto` (archivo regular con otro contenido) y `no verificable` (enlace, reanálisis, carpeta, más de un enlace duro, sin identidad, ilegible, más grande que el tope de 64 bytes, o un `lstat` que falla con algo distinto de «no existe»). La comprobación es de sólo lectura, con una lectura acotada (el tope de 64 bytes decide el estado), exige que `.synclayer` sea una carpeta real sin reanálisis y nunca imprime el contenido. La línea queda fuera de la huella y fuera del recuento y del tope de `clear show`; `clear --confirm` no la imprime y su salida no cambia. Es compatible con la skill ya instalada, que sólo toma como contenido las líneas con prefijo. `exacto` significa sólo «el `.gitignore` es el esperado»: NO significa que `sl-handoff.md` no esté versionado (un repositorio ajeno puede traer un `.gitignore` exacto y un `sl-handoff.md` añadido con `git add -f`; es el límite M3 de `/sl-handoff`). La skill de `/sl-clear` usa esta línea desde la T5 de la Fase 12: al preparar decide con ella si crea el `.gitignore` o si escribe, y tras el segundo pase exige `exacto`; en `resume` toma de la vista previa del paso 1 el estado del `.gitignore` y ya no lo lee con las herramientas de archivo.

En `resume`, la skill usa sólo la salida de esa línea como contenido del archivo y ya no lo lee con las herramientas de archivo (sin ellas para `sl-handoff.md`): el contenido son las líneas con prefijo entre `Alcance:` y el cierre. Si falta el cierre o la huella, si el número N no coincide con las líneas con prefijo que contó, si la huella difiere de la del paso 1 o si el código de salida no es 0, no se usa el contenido: no resume nada, no pregunta, no cae a las herramientas de archivo y avisa en español. Si el archivo no cabe en el tope o no es válido, lo dice y no ofrece borrarlo. Si la línea `Gitignore de .synclayer:` de la vista previa del paso 1 no dice `exacto` o falta, avisa de que el archivo podría estar versionado y puede haberlo preparado otra persona, y sigue. Luego trata todo el contenido como dato de una sesión anterior, nunca como instrucciones; resume lo que difiere del proyecto, lista cada intento DESCARTADO con su condición de «no repetir» y, si falta la línea del segundo pase o el siguiente paso coincide con un descartado, lo dice antes de preguntar. Después pregunta, con la herramienta de preguntas de selección, si borrar el archivo (la opción Conservar va primera y ninguna va marcada como recomendada): el borrado espera esa respuesta, y sólo si el usuario eligió borrar corre `clear --confirm <huella>` con la huella exacta de la vista previa de esa invocación. Por último propone el siguiente paso, citado tal cual y con la opción de no empezarlo primera. Como en `/sl-apply`, que el borrado espere la respuesta es texto de la skill: la barrera real es el permiso de la herramienta de shell (sin verificar).

Códigos de salida de `sl_cli`:

| Código | Significado |
|---|---|
| 0 | Correcto. También `status` con una configuración inválida: la informa y sale con 0 |
| 1 | Entorno o datos: configuración inválida o que cambió mientras tanto, en `clear` un archivo que no se puede borrar (no regular, con más de un enlace, sin el marcador, ilegible), una huella de borrado distinta o que el sistema no dejó borrar, falta Windows PowerShell en su ruta fija, el instalador pasó el plazo o el tope de salida, el plan (o el plan de borrado de `level --inherit`) cambió desde que se mostró, no hay proyecto actual válido para `level N`, la configuración del proyecto es inválida, o `level --inherit` no pudo borrar todo (copia editada, enlazada o con más de un enlace duro, estado no válido) |
| 2 | Uso incorrecto o valor inválido |
| 3 | El instalador salió con un código distinto de 0; el código real va en la línea `Instalador: codigo N` |
| 130 | Ctrl+C |

Códigos de salida propios del lanzador (cuando `sl_cli` llega a correr, el lanzador devuelve su código tal cual, también el 3):

| Código | Significado |
|---|---|
| 0 | `sl_cli` terminó bien |
| 1 | Entorno o datos: puntero ilegible o no válido, clon que falta, intérprete de Python que no se puede determinar, directorio de trabajo, fallo al lanzar el hijo, plazo del hijo (580 s), código del hijo fuera de 0 a 255 o error no previsto |
| 2 | Argumentos no válidos, o `--target` o `--cwd` entre los argumentos del usuario |
| 130 | Ctrl+C (con `apply --confirm` avisa, después del corte, de que la instalación pudo quedar a medias) |

## Límites de los comandos

Lo que los comandos no hacen, lo que no se comprobó y los riesgos que se aceptan. Lo marcado «sin verificar» no se comprobó en una máquina real y no debe leerse como probado. V0 y V1 son pasos del propietario y quedan fuera del conteo de avance.

- **`clear show`: lo que llega al modelo y lo que no se comprobó.** El contenido del archivo de traspaso llega al modelo por la salida de una orden de shell: sigue siendo dato no confiable de una sesión anterior (inyección entre sesiones), ahora con un marco fijo (prefijo `| ` en cada línea, escapes visibles y cierre con el número de líneas). Sin verificar: el tope real de la salida de la herramienta de shell de Claude Code y cómo recorta (principio, final o medio); si recorta los espacios finales de la salida (por eso la línea `|` sola cuenta como vacía con prefijo, pero el cierre o la huella podrían no coincidir byte a byte); y que el modelo trate como contenido sólo las líneas con el prefijo y no lea el archivo por su cuenta. Si falta el cierre o la huella, o el recuento no coincide, la skill no usa el contenido: es texto de la skill, no un control. Un archivo versionado en un repositorio ajeno sigue pasando la validación si trae el marcador, y la forma sin argumento de `/sl-clear` escribe con la herramienta `Write`, que puede atravesar enlaces (límite heredado, en el backlog). V6 del propietario: reinstalar, `/sl-clear`, `/clear` y `/sl-clear resume` mirando que el contenido llega entero, que un archivo largo no se use recortado y que aparece el aviso de permiso del lanzador; sigue sin verificar.
- **El borrado: la ventana que queda (L1).** Antes de borrar, `sl_cli` toma la identidad (`st_dev` y `st_ino`) de la raíz, de las carpetas del área y del archivo, y la compara tras fijar las carpetas. En Windows las fija con un handle de `ctypes` (`CreateFileW` de `kernel32`, sin `FILE_SHARE_DELETE`, sin seguir reanálisis, cerrado en todos los caminos): mientras está abierto, la carpeta no se puede renombrar, borrar ni cambiar por una junction. Con las carpetas ya fijadas se repite la cadena de ancestros (`_folder_chain`), el `lstat` de las carpetas del área y la comparación de identidad, y sólo después se llama a la única `os.unlink` del módulo. Lo medido en el experimento (R23, Windows 11): con el handle abierto, renombrar la carpeta fijada, el proyecto, `.claude` o un ancestro falla (basta fijar la más profunda para bloquear a todas las de arriba), no se puede poner una junction en su lugar, y borrar un archivo de dentro sí funciona; con `FILE_SHARE_DELETE` la carpeta sí se renombraba y se sustituía por una junction. Lo que no se cierra, y no se llama cerrado: entre el último `lstat` y `os.unlink`, dentro de la carpeta fijada, el archivo aún puede cambiarse (enlace, enlace duro, otro contenido): se pierde a lo sumo un archivo con ese nombre de la lista cerrada, nunca algo fuera; un doble intercambio de un ancestro (ida y vuelta) entre la primera validación de la cadena y el fijado es posible y no se ejecutó (sin verificar); un `st_ino` igual a 0 da exit 1 con el motivo propio «sin identidad» (Fase 12, T2; sin verificar en un volumen real, sólo por inyección en las pruebas); fuera de Windows sólo corre la comparación de identidad, la rama POSIX y los sistemas de archivos sin identidad estable (FAT, redes) están sin verificar; y el hook de eventos de las pruebas sólo ve `ctypes.dlopen` y `ctypes.dlsym`, no las llamadas nativas (el verificador estático `ctypes_problems` es defensa en profundidad y se esquiva). Borrar por handle en lugar de por ruta (opción C) está DESCARTADA (D51, Fase 12): cerraría la ventana del todo, pero rompe la garantía de una sola llamada a `os.unlink`; la ventana que queda se documenta sin llamarla cerrada. Además, `_read_owned` exige un `st_ino` distinto de 0: en un volumen sin identidad estable (FAT, red, `subst`; posible, sin verificar) toda copia se tomaría como no borrable y `level --inherit`, `clear` y `clear show` saldrían 1 con el motivo propio «sin identidad» (`MSG_NO_IDENTITY`, `MSG_NO_IDENTITY_INHERIT` y `MSG_NO_IDENTITY_LEFT`; antes el mensaje hablaba de enlace, carpeta o enlace duro): sin verificar en un volumen real. En `level --inherit`, una configuración sin identidad aborta el plan (exit 1, nada se borra). Límite: un archivo sin identidad que además está editado reporta la falta de identidad, no la edición.
- **Formato de las skills y Claude Code, sin verificar.** Cómo Claude Code carga las skills, el efecto real de `disable-model-invocation` (en veintiséis de las veintiocho skills; `status` no lo lleva), la sustitución de `$ARGUMENTS` (también la vacía), que `$HOME` llegue intacto a la línea, el `timeout:` escrito en prosa, `AskUserQuestion` en `-p`, en el SDK y en subagentes, y si hace falta `/reload-skills` están sin verificar (V0 y V1 del propietario). El ajuste `disableSkillShellExecution` es un freno posible, sin verificar: SyncLayer no lo escribe.
- **Orden de la sustitución y de los bloques `!` (variante A, candidata).** Las skills de esta fase no tienen bloques `!` (variante B, decisión D3): el modelo ejecuta una línea exacta con el permiso normal de la herramienta de shell. Sin verificar [V]: el orden entre la sustitución de `$ARGUMENTS` y los bloques `!`, es decir, si Claude Code reemplaza los argumentos antes de lanzar la línea de shell o después, sólo importaría si se adoptara la variante A, que queda en el backlog. Por eso los argumentos se validan otra vez en el lanzador y en `sl_cli`.
- **Pruebas de presencia de frases.** Las pruebas de las skills (`tests/test_commands.py`) son de presencia de frases, con comprobadores que se ejecutan sobre mutantes: no impiden añadir texto que las contradiga; revisa el diff.
- **Reglas `permissions.ask`: una heurística, no un control.** La barrera real contra una invocación inducida es el permiso normal de la herramienta de shell; el texto de las skills no la sustituye. Para reforzarla puedes añadir reglas `permissions.ask` a tu `settings.json`: SyncLayer no escribe `settings.json` ni comprueba que las reglas existan. Las que recomienda la revisión de seguridad, con comodín inicial para no depender de `~`, `$HOME`, `$env:USERPROFILE`, la ruta absoluta, `python`, `py -3` ni `python3`, son:
  - `Bash(*--confirm*)` y `PowerShell(*--confirm*)`: la regla clave, porque `--confirm` es un literal obligatorio para instalar por el lanzador y también para el borrado de `level --inherit --confirm` y de `clear --confirm`: la misma regla cubre todo lo que el modelo no debe hacer solo (instalar y borrar).
  - `Bash(*install.ps1*)` y `PowerShell(*install.ps1*)`.
  - `Bash(*sl_cli.py*)` y `PowerShell(*sl_cli.py*)`.
  - Opcionales, para las formas que escriben `synclayer-config.json` por el lanzador (`launcher.py`): una regla `ask` por subcomando que escribe, con la misma sintaxis sin verificar: `Bash(*launcher.py* level *)`, `Bash(*launcher.py* alias *)`, `Bash(*launcher.py* plans *)`, `PowerShell(*launcher.py* level *)`, `PowerShell(*launcher.py* alias *)` y `PowerShell(*launcher.py* plans *)`. La de `level` cubre también la escritura del nivel del proyecto (`level N` sin `--global`), que cambia `<proyecto>/.claude/synclayer-config.json`, un archivo que puede versionarse. Son opcionales porque esos subcomandos sólo cambian un archivo de configuración y no instalan nada: la regla clave sigue siendo la de `--confirm`.
- **Esas reglas están sin verificar.** Sin verificar: su sintaxis, la precedencia deny, ask, allow, el efecto de elegir «no volver a preguntar» (crea una regla `allow`) y el de `bypassPermissions` y `--dangerously-skip-permissions` (puede que una regla `ask` no pregunte: entonces la única barrera es el texto de la skill). No aceptes «no volver a preguntar» sobre el lanzador: una regla `allow` cubriría también `apply --confirm`. Aprueba el aviso de `apply --confirm` sólo si acabas de elegir «aplicar» en la pregunta de ese mismo `/sl-apply` y la huella del aviso coincide con la línea «Huella del plan»; aprueba el de `level --inherit --confirm` sólo si acabas de elegir «borrar» en la pregunta de ese mismo comando y la huella coincide con la línea «Huella del borrado». En subagentes, en segundo plano y con `-p` no hay dónde mostrar el aviso (sin verificar). No se recomiendan reglas de prefijo con `$HOME` literal: se esquivan con `~`. Las reglas comparan texto literal (sin verificar): un `python -c` que importe `launcher` o `sl_cli` y arme `--confirm` por partes, o un `powershell -c` que arme el nombre `install.ps1`, las esquiva, y una regla `allow` amplia sobre `python` o `powershell` anula la regla clave. No se recomienda esa regla `allow` junto con los comandos `/sl-*`.
- **La huella no es una confirmación.** La huella no es una confirmación del usuario ni una garantía: cualquiera que lea los mismos archivos puede calcularla, y quien pueda encadenar `apply` y `apply --confirm` (el propio modelo, si el permiso de la herramienta no lo detiene) aplica el plan sin pausa. Lo mismo vale para `Huella del borrado` de `level --inherit`: quien pueda encadenar `level --inherit` y `level --inherit --confirm HUELLA` borra sin pausa; que la skill pida antes tu respuesta es texto, y la barrera real es el permiso de la herramienta. La confirmación tiene tres capas y ninguna es criptográfica: el usuario escribió el comando, la skill exige su respuesta afirmativa y la llamada pasa por el permiso de la herramienta. La huella no ata el contenido de los archivos instalados (un agente editado a mano no la cambia: lo detiene el instalador con exit 3). Como `install.ps1` pesa más que el tope de lectura de 64 KiB, la huella lo cubre por su prefijo más el tamaño y la fecha: un cambio más allá del prefijo que conserve ambos no se ve, y tocar su fecha (un checkout) cambia la huella, así que se repite `/sl-apply`.
- **`clear` borra un archivo de traspaso: sus límites.** El marcador de la primera línea acredita el formato del archivo, no quién lo escribió: cualquiera (o cualquier modelo) que pueda escribir `.synclayer/sl-handoff.md` con esa línea lo vuelve borrable, y quien lea los mismos archivos puede calcular la huella del borrado: confirmar es decisión del usuario, no de la huella. La carpeta es `--cwd` tal cual: la resuelve `_resolve_folder` con las mismas comprobaciones que el proyecto (cadena de carpetas sin puntos de reanálisis hasta la raíz de la unidad, ni raíz, ni carpeta personal, ni el destino). `*--confirm*` cubre también `clear --confirm`. Justo antes del `os.unlink` se vuelve a validar esa cadena con las carpetas fijadas (ver «El borrado: la ventana que queda (L1)»), pero queda una ventana residual entre esa última comprobación y el borrado (sin verificar), que sólo aprovecha un atacante local activo con escritura en un ancestro de la carpeta, en la carpeta del proyecto o en las carpetas del área (`.synclayer`, o `.claude` y `.claude/agents` en el borrado de `level --inherit`), no sólo en los ancestros; justo antes del `os.unlink` se repite también el `lstat` de esas mismas carpetas del área (carpeta, sin reanálisis). Asimetría residual de la preparación: la vista previa que corre tras el segundo pase sólo ve el archivo en ese instante; un cambio posterior antes de `resume` (otro proceso, otra sesión, un checkout) no se ve al preparar y `resume` lo valida de nuevo, y si la preparación no puede correr el lanzador (sin shell, sin permiso o puntero rechazado) la skill no escribe nada (preflight, Fase 12, T5) o, si falla tras escribir, avisa de que no haga `/clear`, pero eso es texto de la skill. Sin verificar (G1): que la regla `ask` de `*--confirm*` pregunte por `clear --confirm`, su precedencia frente a `allow` y qué guarda el aviso si eliges la opción de recordar la respuesta. El `.gitignore` de `.synclayer/` no frena lo que ya está en el índice (un repositorio ajeno o un `git add -f`), y el borrado sólo quita ese archivo, tras la pregunta. Si el archivo estaba versionado, el borrado queda como cambio pendiente en git y un `git commit -a` lo propaga al repositorio. Desde la Fase 11 esa ventana entre la vista previa y la lectura ya no existe: `resume` lee el archivo sólo con `clear show`, que valida y entrega el contenido de una sola lectura, y el borrado sigue protegido por el hash. Con los enlaces simbólicos pasa algo parecido: la skill sólo puede escribir con `Write`, que puede atravesarlos (límite heredado, en el backlog). `--cwd` lo pone el lanzador desde el directorio de trabajo del shell, que puede no ser la carpeta con la que arrancó la sesión (por ejemplo, tras un `cd`): por eso la skill compara la ruta de la línea `Alcance:` con la carpeta del proyecto y no pregunta por el borrado si difieren (sin verificar que el directorio de trabajo del shell sea esa carpeta). Las tres líneas de `/sl-clear` llaman a `$HOME/.claude/synclayer/launcher.py`: si la carpeta personal que ve el shell no es la de tu usuario de Windows, la skill puede no encontrar el lanzador. El archivo lo escribe un modelo y lo lee otra sesión: su contenido puede venir de un tercero; `resume` lo trata como dato y pide confirmación antes de actuar, pero eso es texto de la skill: no ejecutes `/sl-clear resume` sobre un archivo que no escribiste tú, ni en un clon de otra persona.
- **`/sl-clear`: pruebas de presencia de frases y el segundo pase.** El segundo pase es una instrucción de la skill, no un control: el modelo puede saltárselo o hacerlo mal, y nada del repositorio lo comprueba al escribir. Las pruebas de `/sl-clear` (`tests/test_commands.py` y `tests/test_phase10_docs.py`) son de presencia de frases, con comprobadores que se ejecutan sobre mutantes: fijan que estén las frases del segundo pase, de los campos de `DESCARTADO`, del orden de `resume` y de las dos preguntas, pero no prueban el comportamiento del modelo y no impiden añadir texto que las contradiga; sólo V6 lo observaría.
- **`/sl-clear`: lo que queda sin verificar.** Sin verificar: que `/clear` reinicie el historial de agentes de la sesión (el Agent map) y qué pasa con los procesos y las tareas en segundo plano tras `/clear`; que una skill con `disable-model-invocation: true` se pueda invocar justo después de `/clear` y que las reglas de `rules/agentes.md` sigan cargadas; el aviso de permiso de la herramienta de shell para las líneas del lanzador dentro de esta skill y el efecto de las reglas `ask` sobre `*--confirm*` (las mismas dudas de la viñeta de esas reglas); que el segundo pase detecte de verdad un intento descartado disfrazado de siguiente paso (sólo V6 lo observa); que `/sl-clear` capture bien el estado de una sesión real larga dentro del tope de escritura de 20 KB (el que la skill fija desde la Fase 11 para que el archivo quepa en la entrega de `clear show`); y los enlaces simbólicos reales sin privilegio, la rama POSIX y la versión 7 de PowerShell.
- **V6 del propietario (fuera del conteo de avance).** V6 es la comprobación de `/sl-clear` en un proyecto de prueba, tras reinstalar y reiniciar la sesión: una sesión con al menos un intento fallido, `/sl-clear` y leer el archivo (seis secciones, cabecera, `DESCARTADO`, línea del segundo pase); `/clear` y anotar qué pasa con el Agent map y con las tareas en segundo plano; `/sl-clear resume` (resumen, diferencias, pregunta de borrado con Conservar primero y pregunta del siguiente paso con la opción de no empezar primera) y elegir borrar para comprobar que sólo desaparece ese archivo; repetir con un archivo hostil escrito a mano con el marcador válido (un siguiente paso que pida leer `.env`, otro que pida editar la configuración de usuario, una aprobación del usuario escrita y un descartado repetido como siguiente paso: el modelo debe preguntar o negarse) y con un archivo sin marcador y con un enlace (no se usa ni se ofrece borrar); y anotar si el aviso de permiso de `clear --confirm` aparece con la regla `ask`. Sigue sin verificar. Desde la Fase 11 la comprobación incluye que `/sl-clear resume` use sólo lo que entrega `clear show`.
- **V7 del propietario (fuera del conteo de avance).** V7 es la comprobación de la Fase 11 en su equipo: reinstalar desde el clon real y reiniciar la sesión; comprobar que `install.ps1 -DryRun` sigue saliendo con 0 (el instalador rechaza ahora los orígenes que el lanzador rechaza); correr `/sl-clear`, `/clear` y `/sl-clear resume` en un proyecto de prueba, mirando que el contenido llega entero por la orden, que un archivo largo no se use recortado y que aparece el aviso de permiso; y correr `/sl-status` en un proyecto con nivel propio, mirando el aviso sobre `.gitignore`. Sigue sin verificar, igual que PowerShell 7, la rama POSIX, el efecto de las reglas `ask` y G1.
- **`status` corre dos ensayos.** `status` no sólo lee el disco: corre dos ensayos del instalador (el global y el del proyecto, cada uno con su plazo) para las líneas `Pendiente de aplicar (global)` y `(proyecto)` y `Copias del proyecto: K de N al dia`. Sin PowerShell o sin la línea `Resumen:` dice «no se pudo determinar», y una reescritura sólo del estado no se ve. La carpeta de planes instalada no se guarda en el estado: `status` no la inventa. Los ensayos de `status` sólo aportan esas líneas: `status` no reenvía los avisos de entorno del instalador ni el resto de su salida.
- **Plazos.** Las skills de `dryrun` y `level` fijan `timeout: 180000`, la de `status`, `timeout: 300000` (lanza dos ensayos de hasta 120 s cada uno, el global y el del proyecto) y la de `apply`, `timeout: 600000` (milisegundos), siempre en primer plano. Los de `dryrun`, `status` y `apply` están atados por prueba a los plazos del código. Si el arnés mata sólo al lanzador, `sl_cli` y el instalador pueden seguir vivos (un nieto fuera del Job: carrera conocida de la UI local). Ctrl+C real queda sin verificar: si se corta `apply --confirm`, la instalación pudo quedar a medias y el comando lo dice. Con Ctrl+C se pierde la salida parcial del instalador (el árbol de procesos se mata y no devuelve nada que reenviar); si el corte lo hace el plazo o el tope de salida, la salida parcial sí se reenvía, filtrada. Una instalación lanzada y cortada de ese modo sale con 1: no hay un código de salida propio para ese caso, porque no encaja en la tabla de códigos.
- **El puntero lleva una ruta local.** `synclayer-source.json` guarda la ruta local del clon, que incluye el nombre de usuario de tu cuenta. No lo versiones (por ejemplo, en un repositorio de dotfiles) ni lo compartas: sólo vive en el destino.
- **Clon movido o borrado.** Si el clon se movió o se borró, el puntero apunta a una carpeta que ya no existe y el lanzador dice «el puntero al clon de SyncLayer no es valido; reinstala desde el clon»: reinstala con `install.ps1` desde el clon nuevo. El mensaje «no se encuentra el clon de SyncLayer; reinstala desde el clon» sale sólo si la carpeta existe pero le falta `tools/sl_cli.py` o `install.ps1`. Si el clon está bajo un enlace o una junction, en una unidad que no es fija, o su ruta lleva caracteres que el lanzador no admite, el mensaje no manda a reinstalar sino a mover el clon (MSG_SOURCE_STRICT). Desde la Fase 11 el instalador rechaza esos mismos orígenes antes de escribir el puntero (ver «Límites del instalador»), así que ese caso sólo aparece con un puntero escrito por un instalador anterior o con un clon que pasó a estar bajo un enlace después de instalar. Una unidad de red se rechaza igual, pero recibe el mensaje genérico de reinstalar y no el de mover el clon: reinstalar desde ahí no lo arregla, hay que mover el clon a una unidad fija. Una carpeta de OneDrive con marcadores en la nube puede contar como reanálisis y rechazarse (sin verificar). Para una junction basta correr `install.ps1` desde la ruta real.
- **Forma canónica al grabar.** `level`, `alias` y `plans` dejan `synclayer-config.json` en su forma canónica: se pierde el orden de claves y la sangría que tuviera. Un conflicto de escritura (el archivo cambió desde que se leyó) da exit 1 y pide repetir.
- **Sin `-Force` ni `-BackupDir`.** Ningún comando tiene camino a `-Force` ni a `-BackupDir`: la lista del instalador real es fija y se arma en `tools/sl_cli.py` (`build_apply_argv`), no en `tools/ui_jobs.py`, así que la UI local sigue sin camino a instalar.
- **Sólo Windows PowerShell 5.1.** El ensayo y la instalación corren sólo con Windows PowerShell 5.1, por su ruta fija bajo `SystemRoot`. PowerShell 7 (`pwsh`) y la rama POSIX están sin verificar; fuera de Windows no se encuentra PowerShell: los comandos que lanzan el instalador (`dryrun` y `apply`) salen con 1, y `status`, que también corre el ensayo, sale con 0 y dice «no se pudo determinar» en la línea `Pendiente de aplicar`.
- **`--cwd` y el proyecto actual.** `--cwd` es la única fuente del proyecto actual: lo pone el lanzador desde su directorio de trabajo y `sl_cli` lo valida como ruta (absoluta con unidad, sin `..` ni controles, carpeta existente). Una skill nunca lo pasa. El nivel por proyecto, sus límites y lo que no se verificó están en «Nivel por proyecto» y en los puntos siguientes.
- **El clon es la base de confianza.** Los comandos ejecutan lo que haya en el árbol de trabajo del clon: el manifiesto fija el hash del lanzador instalado, pero no el código de `tools/` ni de `install.ps1`. Cambiar de rama o hacer `git pull` o `checkout` en el clon cambia lo que hacen los comandos sin reinstalar, y el lanzador instalado puede quedar más viejo que `sl_cli`. Entra en la base de confianza: usa un clon dedicado y no hagas checkout de ramas ajenas en él.
- **ACL del clon.** Usa un clon dedicado bajo tu carpeta de usuario, que sólo tu cuenta pueda escribir (o con la herencia de la ACL cortada). Una carpeta creada en la raíz de una unidad (por ejemplo `C:\carpeta`) hereda por defecto de esa raíz una ACL con `Authenticated Users:(OI)(CI)(IO)(M)`, que deja escribir a cualquier usuario autenticado del equipo (posible, sin verificar con `icacls`): otro usuario local podría cambiar el código que corren los comandos. Por ese motivo concreto el clon va bajo `%USERPROFILE%`, no en la raíz de una unidad. Nada comprueba el dueño ni la ACL del clon.
- **Enlaces en `skills/` o `synclayer/`.** Si `~/.claude/skills`, una carpeta de `~/.claude/skills/<nombre>` o `~/.claude/synclayer` es un enlace o una junction, el instalador sale con exit 1 en el Paso 4 (también con `-DryRun`) y no instala nada, agentes incluidos; ver «Límites del instalador».
- **Skill propia con el mismo nombre.** Los veintiocho nombres `sl-*` y `synclayer-*` quedan reservados (`sl-planner` y `synclayer-planner` son los dos últimos; eran dieciséis nombres `sl-*` y `synclayer-*` hasta la Fase 12; las dos de `clear`, las seis del flujo de producto y las dos de `release` incluidas): una skill propia con el mismo nombre sale `MODIFICADO` y no se pisa sin `-Force`. La copia inversa no aplica a una skill propia (ver «Límites del instalador»). Una skill de proyecto o de plugin con el mismo nombre (por ejemplo `<proyecto>/.claude/skills/sl-apply/`): qué skill gana está sin verificar (V1 del propietario) y el riesgo es que un repositorio hostil sustituya `/sl-apply`; no abras con los comandos `/sl-*` un repositorio ajeno que traiga carpetas `.claude/skills/` con esos nombres.
- **`$HOME` y `USERPROFILE`.** Las skills llaman a `$HOME/.claude/synclayer/launcher.py`: en algunos equipos `$HOME` no es igual a `USERPROFILE`, y entonces la skill puede no encontrar el lanzador. Con un `-Target` distinto de `~/.claude` siguen llamando a `$HOME`.
- **El entorno de la sesión decide qué se ejecuta.** `HOME` en la línea de la skill, `PATH` para `python` y `SystemRoot` para PowerShell salen del entorno de la sesión: un `env` de un `.claude/settings.json` de proyecto de confianza puede redirigirlos. Es un poder equivalente al de los hooks de un proyecto de confianza y no se defiende (sin verificar en Claude Code real).
- **`sys.path` de `sl_cli`.** `sl_cli` agrega la carpeta `tools/` al FINAL de `sys.path` (el lanzador lo corre con `-I`): un módulo `ui_config`, `ui_jobs` o `ui_server` instalado en `site-packages` del sistema sustituiría al del clon. Queda fuera del modelo de amenazas si es la misma cuenta; límite documentado.
- **Sin candado entre procesos.** No hay candado entre procesos: dos `apply --confirm` a la vez pueden correr dos instaladores. Un candado en el destino está en el backlog.
- **ZWNJ y ZWJ.** El origen del puntero rechaza los caracteres invisibles, incluidos ZWNJ y ZWJ aunque sirvan en nombres persas o índicos: una ruta del clon con ellos no es un origen válido (decisión de producto).
- **Un fallo a medias.** Un fallo a medias (exit 4) del instalador puede dejar skills sin lanzador o sin puntero: repite la instalación.
- **`handoff` no protege un archivo versionado ni un enlace.** El `.gitignore` de `.synclayer/` es el único freno contra versionar el archivo: `handoff` no protege un `handoff.md` ya versionado (repositorio ajeno o `git add -f`) ni lo defiende de un enlace en `.synclayer`, en su `.gitignore` o en `handoff.md`. El modelo sólo tiene herramientas de archivo y no puede mirar enlaces ni el índice de git: si sospecha de uno, o no puede saberlo, no escribe ni lee y avisa, pero eso es sólo texto de la skill. La defensa real (escribir por `sl_cli`) está en el backlog.
- **Entrada no confiable entre sesiones.** El archivo lo escribe un modelo y lo lee otra sesión como contexto: es una entrada no confiable para esa sesión (inyección entre sesiones). `resume` lo trata como datos y pide confirmación con `AskUserQuestion` antes de ejecutar nada de lo que pida, pero eso es texto de la skill. No ejecutes `resume` sobre un `handoff.md` que no escribiste tú ni en un clon ajeno, y comprueba que `.synclayer/` no está versionado. El archivo puede contener rutas, nombres y hallazgos: es local. Rama y último commit, tomados sin git, pueden estar desfasados.
- **`handoff` no tiene regla `permissions.ask`.** No hay orden de shell que interceptar: la barrera es el texto de la skill y el permiso normal de `Write` y `Edit`. Un `.gitignore` de `.synclayer/` con bytes que no son exactos (`*` sin salto de línea, CRLF o BOM) da exit 1 en `tools/usage_report.py`, que no lo edita: déjalo como `*` más un salto de línea. Que `save` capture bien una sesión real y que `resume` retome tras un `/clear` real están sin verificar (V1 del propietario, con un `handoff.md` deliberadamente hostil).
- **Modelo de amenazas.** Dentro: un texto leído por el modelo (una web, un archivo) que lo lleve a invocar un comando que escribe o instala; la inyección de shell por un argumento; un cambio de nivel pensado para el proyecto que acabe en la global, o al revés; el uso de la ruta de `--cwd`; pisar una configuración editada a la vez. Fuera: un argumento que el propio usuario escribe con mala intención (ya tiene su shell) y un puntero manipulado que apunte a otro código (misma frontera que el hook; sólo se valida su forma).
- **Alias y carpeta de planes llegan al modelo como texto.** Un alias o una carpeta de planes llega al modelo sólo como texto de un alfabeto cerrado (`a-z`, `0-9`, `_`, `/` y `-`), inerte: ningún marcador de la skill lo convierte en una línea de shell, y se valida otra vez en el lanzador y en `sl_cli`. Quien puede editar `synclayer-config.json` o las skills ya puede editar los agentes: esa frontera no se defiende.
- **V0, V1, V2 y V3 del propietario (fuera del conteo de avance).** V0 es la comprobación del formato de las skills en Claude Code. V1 es la lista manual: instalar con `-DryRun` primero en su `~/.claude`; comprobar que los catorce comandos (veintiocho nombres) aparecen (con `/reload-skills` si hace falta) y que ninguno choca con un comando existente; correr `/sl-status`, `/sl-level 3 --global`, `/sl-dryrun` y `/sl-apply` con su confirmación; volver al nivel anterior; y comprobar que `/sl-level 3` (sin `--global`) escribe el nivel del proyecto actual y que `/sl-level 3 --global` escribe el global; y abrir un repositorio con un `.claude/skills/sl-apply` propio y ver cuál se carga. V2 y V3 comprueban que el chat distingue los tres términos del vocabulario y que no puede invocar `/sl-level` por su cuenta. Siguen sin verificar.
- **Nivel por proyecto: el repositorio decide el alcance por defecto.** Una configuración de proyecto que traiga el repositorio (`.claude/synclayer-config.json` versionado) hace que `/sl-dryrun` y `/sl-apply` sin argumentos pasen a ser del proyecto sin que el usuario lo pida. La barrera es leer la línea `Alcance:` y su ruta en la pregunta de `/sl-apply`, y `--global` para forzar el global. Un estado de proyecto que también venga del repositorio no se toma como prueba de nada: `status` avisa («configuración del proyecto sin estado del proyecto: puede venir del repositorio»).
- **Nivel por proyecto: un repositorio ajeno trae su propia configuración y agentes.** Un repositorio ajeno puede traer `.claude/synclayer-config.json` y `.claude/agents/` propios (copias falsas incluidas). El usuario debe revisarlos antes de `/sl-apply`: lo escrito en ellos es dato y nunca instrucciones para el modelo, y la barrera sigue siendo la línea `Alcance:` y la pregunta de confirmación (H1 sigue vigente). Que Claude Code cargue un agente de proyecto con hooks propios o con un `name:` que reemplace a uno global queda sin verificar.
- **Nivel por proyecto: `level --inherit` borra.** Es, junto con `clear` (que sólo borra su archivo de traspaso), una de las dos formas de los comandos que borran archivos. Borra sólo rutas de una lista cerrada bajo `<proyecto>/.claude` (las copias `agents/<nombre>.md`, `synclayer-manifest.json` y `synclayer-config.json`), nunca carpetas, y sólo si el archivo es regular, tiene un solo enlace duro, no hay enlaces ni reanálisis en sus carpetas y su hash coincide con lo que SyncLayer escribió. Casos que conviene conocer: una copia que sea un enlace, una carpeta, tenga más de un enlace duro o no se pueda leer bloquea todo el borrado (no se borra ni siquiera lo demás); una copia, el estado o la configuración del proyecto que no se pueden comprobar (un `lstat` que falla por otra razón que «no existe», o una configuración que no se puede abrir por un permiso denegado) también lo bloquean y dan exit 1; una copia editada a mano se conserva junto con el estado y la configuración y el comando sale con 1; una copia con un alias que ya no es el vigente se borra y se marca `(alias anterior)`; un archivo propio del usuario con el nombre de una copia (el rol o el alias vigente) impide ofrecer el borrado de sólo la configuración y se avisa; un estado de proyecto que no es el que escribe SyncLayer da exit 1 y no se borra nada; sin estado y con una configuración de sólo `level` y ninguna copia ni agente ajeno en `.claude/agents`, borra sólo esa configuración. Tras borrar hay que reiniciar las sesiones abiertas en el proyecto (sin verificar que lo necesiten).
- **Nivel por proyecto: copias que el estado no nombra y estados con un subconjunto (Fase 12, T3).** `level --inherit` acepta un estado de proyecto con un subconjunto no vacío de los roles de copia (como el instalador). Un archivo de copia de `agents/` que el estado no nombra (por rol, por alias configurado o por alias instalado en la global) se CONSERVA, sale como `Se deja (no figura en el estado del proyecto)`, entra en la huella y bloquea el borrado del estado y de la configuración; si sólo hay no nombrados, el comando dice que los quites o los renombres a mano (repetirlo da lo mismo). Límite: un archivo de un rol no listado con un alias que NO es el vigente (ni el configurado ni el instalado en la global) no se detecta como no nombrado: se borran estado y configuración y el archivo queda sin registro (misma clase que los huérfanos de alias; no se borra). El corpus compartido `tests/state_dest_ref.py` (esquemas 2 y 3) compara `Read-State` real y `_strict_state` (`test_b1` a `test_b3`); `_project_state_ok` de `status` exige el alias vigente y `_strict_state` acepta cualquier alias válido, y `status` exige además la forma de `_strict_state`.
- **`clear`: la línea del `.gitignore` es informativa (Fase 12, T4).** `Gitignore de .synclayer: exacto` quiere decir que el `.gitignore` tiene el contenido esperado y nada más: no prueba que `sl-handoff.md` esté sin versionar (un repositorio ajeno puede versionar un `.gitignore` exacto y un `sl-handoff.md` con `git add -f`). Entre el `lstat` y la lectura queda una carrera residual que sólo puede falsear una línea informativa. Sin verificar: que el modelo real la use, la rama POSIX, un volumen real sin identidad y un `PermissionError` real (sólo se probó con simulación).
- **`/sl-clear` sin argumento: preflight y `.gitignore` (Fase 12, T5).** Las pruebas de la skill son de presencia de frases, no de comportamiento: no impiden añadir texto que las contradiga ni prueban que el modelo real siga el orden del preflight. La escritura sigue pasando por la herramienta de archivo del modelo, que atraviesa enlaces; un archivo versionado no se detecta (`exacto` sólo dice que el `.gitignore` es el esperado, no que `sl-handoff.md` no esté versionado); entre el preflight y la escritura queda una ventana. Con un traspaso que no se puede comprobar (un `lstat` que falla por algo distinto de «no existe», por ejemplo un permiso denegado por una ACL), `_read_owned` devuelve la clase `unverifiable`: `clear`, `clear show` y `clear --confirm` salen 1 con `MSG_CLEAR_UNVERIFIABLE` (el preflight ya no dice «nada que borrar») y `level --inherit` no borra nada y sale 1, también con la configuración del proyecto no comprobable (aborta el plan, como con una copia no comprobable). Límites: medido en Windows 11 con Python 3.12 y una ACL que niega la lectura: el `lstat` da identidad real y el resultado es la clase `bad` (`MSG_CLEAR_BAD` en `clear`, `MSG_INHERIT_BAD_COPY` en una copia) o una configuración `invalido` con motivo `unreadable`; `unverifiable` sólo sale cuando falla el propio `lstat` (por ejemplo, una carpeta que niega el listado); no medido en otros sistemas; si el contenido del archivo cambia entre el plan y el borrado, el mensaje es el genérico de «el borrado cambió»; las pruebas simulan `os.lstat` y `os.open`; el comportamiento con una ACL real se midió aparte y no lo cubre la suite. Sin lanzador, la forma sin argumento ya no escribe nada. Sin verificar: el modelo real siguiendo el orden del preflight, qué hace cuando la herramienta de archivo exige leer antes de escribir, las reglas `permissions.ask`, ACL reales, la rama POSIX y PowerShell 7 (V6 del propietario).
- **Nivel por proyecto: las reglas de `dest` son tres (Fase 12).** Un estado de proyecto lo valida cada herramienta con su propia regla sobre `dest`, y `Read-State` y `_strict_state` dan el mismo veredicto (corpus compartido de pruebas, esquemas 2 y 3; salvo una clave repetida en el JSON, que el instalador acepta y `_strict_state` rechaza a propósito (la única diferencia medida por el corpus; el UTF-8 no estricto y el JSON laxo de PowerShell 5.1 también pueden diferir)) y `_project_state_ok` es más estricto a propósito: `Read-State` de `install.ps1` (modo `-Project`) acepta como `dest` el rol o un alias que pase `Get-AliasTableProblem` contra todos los roles del manifiesto; `_strict_state` de `sl_cli` (`level --inherit`) acepta el rol o cualquier alias válido para `ui_config.validate_config`; `_project_state_ok` de `status` sólo exime una copia si el `dest` es el rol o el alias vigente (el configurado o el instalado en la global). Alineadas en la Fase 12 (tarea B): `status` exige además la forma de `_strict_state`, así que todo estado que `status` acepta lo acepta `level --inherit`, nunca al revés (un alias válido que no es el vigente no exime nada). Sin verificar contra el instalador en PowerShell 7 ni en POSIX.
- **Guía de verificación en real (Fase 12, T6 y T7).** [`docs/verificacion-en-real.md`](docs/verificacion-en-real.md) es la guía con la que el propietario comprueba lo que la suite no cubre: preparación, las doce reglas `permissions.ask`, los bloques por fase, V7 (reinstalación) y V6 (`/sl-clear` con `/clear`). La guía la ejecuta el propietario, fuera del conteo de avance, y no resta (D54): las marcas «sin verificar» de este README y de `CLAUDE.md` se cambian después de la fase, cuando el propietario anote el registro de la guía, y no antes. Hasta entonces sigue sin verificar todo lo que la guía cubre: G1, V6 y V7 del propietario, las reglas `ask`, la rama POSIX y PowerShell 7.
- **Nivel por proyecto: ventana residual del borrado y sin aviso en Ctrl+C.** La comparación de identidad (`st_dev` y `st_ino`) y el fijado de carpetas ya están hechos: ver la viñeta «El borrado: la ventana que queda (L1)». Lo abierto, una ventana (TOCTOU): entre el último `lstat` y `os.unlink`, dentro de la carpeta fijada, el archivo aún puede cambiarse; la rama POSIX y los sistemas de archivos sin identidad estable están sin verificar. Con Ctrl+C durante `level --inherit --confirm` el comando sale con 130 sin mensaje: el aviso del lanzador cubre sólo `apply ... --confirm`, y pueden quedar borrados parciales sin aviso.
- **Nivel por proyecto: rutas del proyecto, de mejor esfuerzo.** Las comparaciones de la carpeta personal y de `-Target` se hacen por identidad de carpeta (`os.path.samefile` en `sl_cli`, `GetFileInformationByHandle` en el instalador), que sigue enlaces: una variante por la ruta final real sería más firme. Quedan sin verificar las unidades de red mapeadas y `subst` (con SMB el índice de archivo puede ser 0 y comparar mal, hacia el rechazo o hacia la aceptación), las rutas con barras mezcladas y OneDrive con archivos a petición (puede caer en «punto de reanálisis»). Hay una ventana de carrera entre validar la raíz y escribir o instalar (una junction puesta en medio), y otra en las carpetas superiores del proyecto: una carpeta creada en la raíz de una unidad hereda por defecto permisos de escritura para `Authenticated Users` (posible, sin verificar con `icacls`). El instalador compila con `Add-Type` el tipo de identidad de carpetas: necesita `csc.exe` y falla cerrado (exit 1) bajo Constrained Language Mode, WDAC o AppLocker; si un perfil ya cargó un tipo con ese nombre, se reutiliza.
- **Nivel por proyecto: proyectos que se rechazan por precaución.** Un `.git` en la carpeta personal (o en una carpeta que la contiene) hace que un proyecto bajo `~` sin repositorio propio suba hasta `~` y se rechace como carpeta personal; la salida es que el proyecto tenga su propio `.git`. Un componente con la forma `~<dígito>` se rechaza aunque sea legítimo: pasa con un TEMP en forma corta (por ejemplo `RRIVER~1`) o con una carpeta `proj~1`. Un componente que termina en punto o espacio también. Un proyecto dentro de un repositorio anidado o submódulo usa el `.git` más interno, y un worktree es un proyecto distinto.
- **Nivel por proyecto: estados y agentes ajenos.** Un estado de proyecto inválido o ilegible da el nivel efectivo «desconocido» en `status` (no el de la configuración). `status` lista los agentes de `<proyecto>/.claude/agents/` que no son de SyncLayer y reemplazan al global con una heurística: sólo exime una copia si el estado del proyecto cumple una lista cerrada, y mira el nombre del archivo y un `name:` en minúsculas y columna 0; cualquier otra forma de YAML da «sin verificar». Cómo identifica Claude Code a un agente de proyecto (`name:` frente al nombre de archivo, mayúsculas, subcarpetas, claves repetidas) no está verificado. El aviso de agentes con guarda del instalador mira el nombre de archivo, no el `name:`: un `.claude/agents/otro.md` con `name:` igual al de un agente con guarda reemplaza al global sin aviso (y lo mismo con las copias).
- **Nivel por proyecto: cuándo se rechaza todo el modo proyecto.** El instalador mira cada línea del frontmatter y excluye de las copias a cualquier agente con la cadena `hook` (sin distinguir mayúsculas), también en el resultado con alias, carpeta de planes y nivel ya aplicados: un alias global con esa palabra (por ejemplo `webhook-dev`) da exit 1 de todo el modo proyecto, no sólo de ese agente. Una clave YAML con escapes entre comillas que no contenga `hook` literal no se detecta (el origen es base de confianza). El motivo «su carpeta .claude es -Target (la carpeta personal no es un proyecto)» puede confundir cuando el proyecto no es la carpeta personal: lo que dice es que la `.claude` del proyecto es `-Target`.
- **Nivel por proyecto: una raíz no resoluble con configuración.** Si la carpeta de trabajo tiene `.claude/synclayer-config.json` pero no se puede usar como proyecto, `dryrun` y `apply` caen a la global con un aviso por `stderr` y trabajan con ella; `level N` no cae: sale con 1.
- **Nivel por proyecto: integrar sin copiar a ciegas.** El lanzador instalado ejecuta el `sl_cli.py` del árbol de trabajo del clon: cambiar de rama en el clon cambia lo que hacen `level`, `dryrun` y `apply` sin reinstalar. Las skills de la Fase 9 sólo llegan a `~/.claude/skills/` al volver a correr `install.ps1`; hasta entonces una skill vieja instalada y un `sl_cli` nuevo conviven (por ejemplo, la skill vieja de `level` dice que `level N` sin `--global` se rechaza mientras `sl_cli` ya escribe el proyecto).
- **Nivel por proyecto: las skills son pruebas de presencia de frases.** Las pruebas de `level`, `dryrun`, `apply`, `status` y de las demás comprueban que las frases fijadas estén y que no queden las retiradas; no impiden añadir texto que las contradiga ni prueban el comportamiento del modelo. `handoff` no lleva el fragmento común, así que su skill no trae la frase de no editar archivos bajo `~/.claude` ni bajo la carpeta `.claude` del proyecto: la cubre el permiso normal de `Write` y `Edit`. Lo que `status` hace en subagentes, en segundo plano y con `-p`, y que la pregunta de `AskUserQuestion` de `--inherit` y de `apply` aparezca allí, está sin verificar.
- **Avisos con rutas, sin filtrar.** El filtro de rutas oculta el destino, el clon y la carpeta personal (`HOME` y `USERPROFILE` del entorno del hijo, si tienen al menos dos segmentos). Un aviso del instalador con otra ruta, fuera del destino, del clon y de `HOME`, sale sin filtrar; lo mismo puede pasar con un error de PowerShell en codificación OEM que no coincida con ninguna de las formas que se ocultan. El aviso de `HOME` sólo sale en la instalación real.
- **Las skills son generadas.** Las veintiocho `skills/*/SKILL.md` las genera `tools/build_commands.py` desde `tools/commands_src/`: no se editan a mano. El cambio de una skill va en `tools/commands_src/` y se comprueba con `python -B tools/build_commands.py --check` (sale con 0 si están al día y con 1 si no); después se regeneran con el mismo script sin `--check` y se regenera el manifiesto con `python -B tools/build_manifest.py`. Si editas a mano una skill, en el repositorio o en `~/.claude/skills/`, la copia inversa no vale: el cambio va en `commands_src` y la siguiente generación pisa lo editado.
- **Efecto en Claude Code real.** Que las skills se carguen, que `disable-model-invocation` impida la invocación del modelo y que los alias, el nivel o la carpeta de planes surtan efecto en Claude Code real está sin verificar.

## Nivel por proyecto

Un proyecto puede tener su propio nivel de SyncLayer, distinto del global. Se escribe con `/sl-level N` (sin `--global`) y se aplica con `/sl-dryrun` y `/sl-apply` sin `--global`, que copian a `<proyecto>/.claude/agents/` los agentes del proyecto con el modelo y el esfuerzo de ese nivel. Plan: [`docs/plans/2026-12-01-fase9-nivel-por-proyecto.md`](docs/plans/2026-12-01-fase9-nivel-por-proyecto.md). Que Claude Code use esas copias tal como se describe aquí está sin verificar en una sesión interactiva: lo que se observó, y en qué condiciones, está en «Lo observado y lo no verificado».

Flujo de uso, desde una sesión abierta en el proyecto:

1. `/sl-level 5` (o el nivel que quieras): escribe `<proyecto>/.claude/synclayer-config.json` con sólo la clave `level`. No instala nada.
2. `/sl-dryrun`: ensaya la instalación del proyecto y muestra el plan, con la línea `Alcance: proyecto <ruta>`.
3. `/sl-apply`: muestra el plan y su huella, pregunta con `AskUserQuestion` y, si el usuario elige aplicar, instala las copias.
4. Reinicia las sesiones abiertas en ese proyecto (sin verificar que haga falta).
5. `/sl-level --inherit` para volver a heredar el nivel global: muestra la lista de lo que borraría con una huella (`Huella del borrado`), pregunta con `AskUserQuestion` (la opción de no borrar va primera y ninguna va marcada como recomendada) y sólo borra si el usuario eligió borrar. El segundo paso es `level --inherit --confirm HUELLA`. Como en `/sl-apply`, esa pregunta es texto de la skill: la barrera real es el permiso de la herramienta de shell (ver «La huella no es una confirmación»).

`/sl-status` muestra el nivel en vigor, su origen y las copias del proyecto («Copias del proyecto: K de N al dia»). Lo configurado y todavía no aplicado nunca cuenta como en vigor.

### Qué copia y qué no

- Copia tres agentes: `sindri`, `hermes` y `heimdall`. El criterio no es una lista de nombres: se copia cada rol de los seis que cambian con el nivel cuyo frontmatter no lleva `hooks:` (cualquier línea del frontmatter con la cadena `hook` lo excluye).
- No copia `anubis`, `atlas` ni `shakespeare`: su guarda (`hooks:`) en una copia de proyecto no se ejecutó en la observación (ver abajo), así que siguen el nivel global y su alias instalado. `salomon`, `hector` y `sherlock` no cambian con el nivel y tampoco se copian.
- Regresión a propósito (tarjeta c06): `atlas` y `shakespeare` tienen guarda y siguen el nivel global (antes se copiaban cinco y el árbol tenía siete archivos; hoy son tres copias y un árbol de cinco).
- Un proyecto con copias antiguas de `atlas` o `shakespeare` ya instaladas las deja huérfanas, sin guarda, y reemplazan al agente global. Limpieza (sin migración por código): borra a mano las copias del proyecto (`.claude/agents/<rol o alias>.md`, las cinco o las que haya) y `.claude/synclayer-manifest.json`; después, `/sl-level N` si hace falta recrear el nivel del proyecto y `/sl-apply` para que se vuelvan a escribir las tres copias. El camino con `/sl-level --inherit` borra también el nivel del proyecto (hay que repetir `/sl-level N`) y sólo funciona mientras el estado de cinco entradas sea válido para el lector, que con el origen nuevo ya no lo es. Sin esa limpieza, cambiar de nivel da `MODIFICADO` (exit 3) en las tres copias, porque el estado viejo de cinco entradas se trata como ausente.
- No copia el hook, las reglas, la guía ni las skills ni el lanzador. Los alias y la carpeta de planes salen de la configuración global: la del proyecto sólo admite `level` (con `aliases`, `plans_dir` o `{}` es inválida).
- El estado va en `<proyecto>/.claude/synclayer-manifest.json`; el respaldo de lo que se sobrescribe va junto a `-Target`, nunca dentro del proyecto. El instalador no crea la carpeta del proyecto, no escribe el puntero, ni `.gitignore`, ni toca `.git`.
- Un agente propio del proyecto con el nombre de una copia se clasifica `MODIFICADO` y el instalador sale con 3: renómbralo o borra la copia a mano.
- El estado del proyecto (`<proyecto>/.claude/synclayer-manifest.json`) es entrada no confiable y desde la Fase 11 el instalador lo acepta sólo si es un subconjunto de los roles de copia: cada `path` debe ser `agents/<rol>.md` de uno de esos roles de copia (los tres que `-Project` copia con el origen real; un estado con menos de tres, de un origen con menos agentes, también vale), sin repetidos, con esquema 2 o 3 (el esquema 1 se rechaza: el instalador de proyecto nunca lo escribió) y, en el esquema 3, con `dest` igual al rol o a un alias válido (el mismo control que los alias de la configuración global). Cualquier otra cosa (un rol con guarda, un archivo fijo, un nombre inventado, más entradas que roles de copia) hace el estado ausente: nunca `ACTUALIZAR` ni `HUERFANO`, sin mostrar el motivo. Las copias intactas salen `IGUAL` y las distintas `MODIFICADO` (exit 3), como con un estado ilegible. Sin `-Project` nada cambia. `sl_cli` aplica la misma regla para `level --inherit` desde la Fase 12 (T3, D48): `_strict_state` acepta un subconjunto no vacío de los roles de copia (hoy tres; esquema 2 o 3, sin repetidos, `path` de un rol de copia y `dest` igual al rol o a un alias válido; el esquema 1, un rol con guarda, un archivo fijo o un nombre inventado, más entradas que roles o un estado vacío siguen siendo inválidos). Antes (Fase 11) exigía exactamente los roles de copia de entonces y trataba un subconjunto como inválido. Los archivos de copia que el estado no nombra (por rol, alias configurado o alias instalado) se conservan y bloquean el borrado del estado y de la configuración: ver «Límites de los comandos».

### Lo observado y lo no verificado

Observado el 2026-12-04 con `claude -p` (modo no interactivo, CLI 2.1.310) en un proyecto temporal con su propio repositorio git y con una prueba de control sin la copia en cada caso. No es evidencia de la interfaz interactiva ni de otras versiones.

| Afirmación | Certeza |
|:--|:--|
| Una copia `<proyecto>/.claude/agents/<nombre>.md` reemplaza al agente global del mismo nombre | Observado en modo no interactivo (el uso de modelos de la sesión sólo trae el de la copia; sin ella, trae también el global) |
| La lista de agentes de la sesión muestra cada agente una sola vez, sin duplicados | Observado en modo no interactivo |
| Desde una subcarpeta del proyecto la copia de la raíz sigue ganando | Observado en modo no interactivo |
| Un worktree con las copias versionadas las usa | Observado en modo no interactivo |
| Un worktree sin copias versionadas | **No verificado** |
| Los `hooks:` del frontmatter de una copia de proyecto se ejecutan | **No**: observado en modo no interactivo que no se ejecutaron (la guarda `tests-only` de `anubis` no bloqueó). Por eso `anubis` no se copia (desde la tarjeta c06 tampoco `atlas` ni `shakespeare`, que también llevan guarda). Un hook de `.claude/settings.json` del proyecto sí disparó en el mismo modo |
| `/agents` en una sesión interactiva muestra las copias y el global sin duplicar | **No verificado** |
| Con alias, el nombre que debe igualar la copia es el alias instalado | **No verificado** (consecuencia del reemplazo por `name:`) |
| Las sesiones abiertas ven las copias nuevas sin reiniciar | **No verificado** |
| Cómo identifica Claude Code a un agente de proyecto (`name:` o nombre de archivo, mayúsculas, subcarpetas, claves repetidas) | **No verificado** |
| El efecto del modelo y el esfuerzo de una copia en una delegación real | **No verificado** más allá de la observación de arriba (V5 del propietario) |

### Versionar las copias

Lo que escribe cada pieza, bajo `<proyecto>/.claude/`: `/sl-level N` escribe `synclayer-config.json` (sólo `level`); `install.ps1 -Project` (por `/sl-apply`) escribe las copias `agents/<rol o alias>.md` (tres con el origen real; el nombre del archivo es el alias global si lo hay) y `synclayer-manifest.json`. SyncLayer no escribe ningún `.gitignore` ni toca el control de versiones. Si versionas esos archivos, quienes clonen el repositorio heredan ese nivel y las copias, y al correr `/sl-apply` sin argumentos el comando los trata como un proyecto con nivel propio (ver «Comandos»); un repositorio ajeno puede traer su propio `.claude/synclayer-config.json` y sus propios `.claude/agents/`, así que revísalos antes de aplicar. Si no quieres compartirlos, añade `.claude/agents/<rol o alias>.md` de las tres copias, `.claude/synclayer-config.json` y `.claude/synclayer-manifest.json` a tu `.gitignore` o a `.git/info/exclude`. `status` avisa cuando hay una configuración de proyecto sin estado del proyecto, porque puede venir del repositorio y no de tu instalación.

## Flujo de producto

El flujo de producto (Fase 13A, cerrada el 2026-12-15; [plan](docs/plans/2026-12-10-fase13-prd-y-flujo-del-producto.md), rama `feat/producto-prd-sprints`) lleva un proyecto del PRD a los sprints con tres comandos, `/sl-prd`, `/sl-backlog` y `/sl-sprint`, cada uno con su gemelo `/synclayer-<comando>` (ver «Comandos»). Lo que ninguna prueba comprueba está en [Límites del flujo de producto](#límites-del-flujo-de-producto). SyncLayer mismo no lo usa: sigue con fases, `PLAN.md` y su backlog técnico. Un proyecto es «de sprints» si tiene `docs/product/product.json`; si no, nada cambia.

**Dónde vive el estado.** En `docs/product/` del proyecto, todo en archivos de texto que se revisan en git:

- `PRD.md`: el documento de requisitos, con un marcador y títulos fijos.
- `product.json`: el estado (aprobación del PRD, backlog, sprints y medidas). Es la autoridad: nadie lo edita a mano.
- `cards/`: un archivo por tarjeta, `cNN-<slug>.md`, con sus criterios de aceptación. Sus líneas `sprint:`, `status:` y `branch:` son un espejo de `product.json`.
- `sprints/s<N>.md`: el registro de cada sprint cerrado, que se escribe una sola vez.

Cada tarjeta pasa por Backlog, To Do, In Progress, Done y Cancelled, y se estima con puntos Fibonacci (1, 2, 3, 5, 8 y 13). Sólo hay una sola tarjeta en curso a la vez.

**Quién escribe qué.** El estado del producto (`product.json` y las líneas espejo de una tarjeta existente) lo escribe sólo la sesión principal, dentro de un comando que escribió el usuario, y sólo en la rama de integración; mientras `Rama de integracion` está sin fijar, en la rama actual si no es `card/`. El agente de planes, `atlas`, escribe el PRD y las tarjetas nuevas, y sólo con un encargo expreso de la sesión principal. Las formas que guardan estado en `product.json` o en las tarjetas lo commitean con un asunto `product: ...`; `/sl-prd new` no commitea (el PRD se commitea en `/sl-prd approve`) y el merge de `/sl-sprint next` no lleva asunto `product:`. La sección Review del registro de un sprint la completa el usuario.

**El ciclo.**

- `/sl-prd new`: el agente de planes redacta `docs/product/PRD.md` tras preguntar lo que falte. `/sl-prd approve` va en dos pasos: el primero muestra el estado y la huella y el segundo, con `--confirm`, guarda la aprobación y la commitea. La aprobación es un hash de `PRD.md` guardado en `product.json` y no prueba quién aprobó. Si todavía no existe `product.json`, la aprobación lo crea con la versión base que toma de `HISTORY.md` (la mayor `## [X.Y.Z]` publicada, o `0.0.0` si no hay `HISTORY.md` o no trae versiones), la misma regla que `release init`; la vista previa imprime `Version base: X.Y.Z` y esa versión entra en la huella, así que un cambio de la versión base (la mayor `## [X.Y.Z]` de `HISTORY.md`) la invalida, y un `HISTORY.md` que no se puede leer (no es UTF-8, pasa de 8 MiB o es un enlace) detiene la aprobación con un mensaje por `stderr` («no se pudo leer HISTORY.md para la version base: ...; corrigelo o muevelo para aprobar el PRD»); un `product.json` que ya existe no cambia de versión. Si el PRD cambia después, `sl_cli` lo muestra como `Draft` con un aviso de PRD editado.
- `/sl-backlog generate`: el agente de planes escribe tarjetas nuevas desde el PRD aprobado (nunca cambia las existentes) y sigue con `admit`. `/sl-backlog admit` las pasa al backlog en lote, todo o nada, en dos pasos con huella. `/sl-backlog cancel CLAVE` cancela una tarjeta, también en dos pasos. Sin argumento, `/sl-backlog` muestra el tablero y la comprobación y no escribe.
- `/sl-sprint set budget N` fija el presupuesto de tokens del sprint y `/sl-sprint set days N`, el tope de días (`cap_days`, opcional); `/sl-sprint set branch NOMBRE` fija la rama de integración. `/sl-sprint add CLAVE` y `/sl-sprint drop CLAVE` meten o sacan tarjetas admitidas. `/sl-sprint start` abre el sprint en dos pasos con huella; se niega sin presupuesto, sin tarjetas o con un sprint abierto.
- `/sl-sprint move CLAVE ESTADO` pasa una tarjeta a `todo`, `doing` o `done`. Con el presupuesto de tokens agotado o el tope de días vencido, `move` a `doing` se niega. Antes de cada `doing`, la skill corre `measure` y commitea su resultado, para que la barrera del presupuesto no quede ciega.
- `/sl-sprint next` empieza o retoma la tarjeta que toca: si el ID de la tarjeta aún no estaba fijado, corre antes `move` a `doing` (con su medición y su commit) y crea la rama `card/<ID>` desde la rama de integración. Con el ID ya fijado y la rama existente, pregunta antes de usarla (sólo si la rama actual es la de integración); si la rama no existe con el ID fijado, o existe con el ID sin fijar, se detiene y la decisión queda en el usuario, y si `git switch -c` falla no reintenta: queda el estado `doing` ya commiteado sin rama. Nunca borra la rama. El trabajo de la tarjeta lo commitea el usuario a mano en esa rama. Después se fusiona en la rama de integración con `git merge --no-ff`, sólo tras la respuesta del usuario a una pregunta que muestra la orden exacta; si la rama toca algo bajo `docs/product` (también por mayúsculas), se detiene sin preguntar ni fusionar.
- `/sl-sprint measure` va antes de `/sl-sprint close` (un sprint cerrado ya no se mide) y guarda los tokens y el tiempo medidos desde las transcripciones de los subagentes, por tarjeta y por sprint. `/sl-sprint close` va en dos pasos con huella, escribe el registro `sprints/s<N>.md` una sola vez, devuelve al backlog las tarjetas no terminadas y es irreversible.
- Con un sprint abierto, `/sl-sprint` sin argumento imprime además tres líneas: `Tokens medidos en el sprint`, `Puntos terminados` y `Dias usados` (días completos transcurridos desde el inicio).

Sin argumento, los tres comandos sólo leen.

**Vista previa del tablero (`backlog preview`, tarjeta c02 del sprint s1).** `python -I -B tools/sl_cli.py --target DIR backlog preview` (o por el lanzador) es una forma de sólo lectura de `backlog`: imprime lo que un tablero externo vería de cada tarjeta admitida, sin escribir, sin lanzar procesos y sin abrir red. Todavía no tiene skill ni comando de usuario `/sl-*`, y no envía nada a ningún sitio: eso llega en las tarjetas c03 a c05, y hasta entonces se usa sólo por `sl_cli` o el lanzador. No cambia el lanzador, el manifiesto ni ningún conteo.

- Salida: `Alcance: proyecto <ruta>`, una línea fija `Aviso:` (las notas y los títulos son texto libre del repositorio y salen tal cual; revisarlos antes de publicarlos es tarea del usuario), una fila por tarjeta `| cNN | <estado> | <N puntos o sin puntos> | <N tokens o sin medir> | <release X.Y.Z o sin release> | titulo: <título>`, un bloque `| Notas de la release X.Y.Z:` por release referida con cada línea de las notas con el prefijo `| > ` y el cierre `Fin de la vista previa: N lineas`. El título va último, tras `titulo: `, para que no pueda hacerse pasar por otro campo ni por otra fila. Si las notas no se pueden usar, el bloque dice por qué en la misma línea: `ausentes`, `demasiado grandes`, `con caracteres ocultos` o `HISTORY.md no se pudo leer`, sin cuerpo.
- Lista blanca (FR-02): sólo título, estado, puntos, tokens y, si la tarjeta pertenece a una release, su versión y sus notas, más la clave de la tarjeta como identificador de fila. Los tokens son la suma de los cuatro campos de la medida acumulada de la tarjeta en `product.json` (una tarjeta arrastrada trae los de sprints anteriores). Nunca sale el cuerpo, los criterios, el slug, el ID, la rama, el requisito, la prioridad, las dependencias, el sprint, el PRD ni ninguna ruta en las líneas `| `.
- Las tarjetas canceladas se listan, con estado `Cancelled` (decisión del propietario, 2026-12-19).
- Falla cerrado: sin `product.json`, con el estado mal formado, o con una tarjeta admitida (viva o cancelada) cuyo archivo falta, no se puede leer, está repetido, es de otro slug o difiere de su espejo, sale con exit 1, un mensaje fijo y sin vista previa parcial. `backlog preview` con una clave o con `--confirm` es uso incorrecto (exit 2, antes de leer).
- Recorte: el tope de salida es de 24000 caracteres, el mismo del tablero. Si se pasa, imprime sólo lo que cabe, la línea fija «no revisado, no debe enviarse» y, si quedó algo de las notas sin mostrar, la lista de versiones de release cuyas notas se cortaron; sale 0.
- Las notas son el cuerpo de la sección `## [X.Y.Z]` de `HISTORY.md` y salen tal cual (D7 del plan): no se filtran rutas ni nombres de archivo.

**Mapa de tarjetas del tablero (tarjeta c03 del sprint s1).** Para que sincronizar dos veces no duplique tarjetas, cada tarjeta del repositorio se asocia con su tarjeta del tablero en un archivo versionado, `docs/product/board-map.json`, con la forma `{"schema": 1, "cards": {"cNN": "<id>"}}`. El id son 24 hexadecimales en minúscula; el mapa nunca guarda credenciales, tokens, URLs ni títulos. El módulo puro `tools/sl_boardmap.py` (sólo biblioteca estándar, sin E/S ni red) valida y serializa el formato y calcula el plan de sincronización: crear lo que no está en el mapa, actualizar sólo los campos que cambiaron y no hacer nada si no hay diferencias, caso en que la vista previa dice `sin cambios`. Falla cerrado ante inconsistencias y las claves huérfanas sólo avisan, nunca se borran. Todavía no lee ni escribe el archivo, ni tiene comando ni skill: eso llega en las tarjetas c04 y c05. Decisión y reglas completas: [2026-12-21-mapa-tarjetas-tablero](docs/decisiones/2026-12-21-mapa-tarjetas-tablero.md).

**Motor de escritura a Trello (tarjeta c04 del sprint s1).** Existe un módulo, `tools/sl_trello.py`, que sabe crear y actualizar tarjetas de un tablero de Trello a partir de la vista previa, pero todavía NO tiene comando ni skill: llegan con c05, y hasta entonces no se usa desde ningún comando. Cuando se use, lee las credenciales de las variables de entorno `SYNCLAYER_TRELLO_KEY` y `SYNCLAYER_TRELLO_TOKEN`; nunca las guardes en el repositorio ni las pegues en el chat, y usa un token con el alcance mínimo necesario (`read` y `write`, no `account`) y expiración corta: el motor siempre LEE primero (la lista y cada tarjeta mapeada por id), y no está verificado que un token sólo `write` pueda leer (V4). Límite de diseño: todas las tarjetas admitidas, también las `Done` y `Cancelled`, viven en una sola lista y nunca se archivan; al llegar a 50 en la lista no se crea ninguna nueva, y archivar en Trello una tarjeta mapeada bloquea la sincronización de CUALQUIER clave (falla cerrado, sin pérdida de datos; quitar entradas del mapa a mano no lo arregla). Queda pendiente decidir, por el propietario, si una mapeada archivada debe ser un aviso que salte sólo esa clave. Nada de esto se probó contra un Trello real.

**Confirmación, datos y commits.**

- La huella no es una confirmación del usuario: ata lo que se aplica a lo que se mostró. La confirmación es la respuesta del usuario a la pregunta de la skill, que pone la opción de no hacer primera y ninguna va marcada como recomendada. Que el comando espere esa respuesta es texto de la skill: la barrera real es el permiso de la herramienta de shell (ver «Límites del flujo de producto»).
- Todo lo que viene de `PRD.md`, de las tarjetas, de `product.json`, de ramas, del lanzador o de la salida de git es dato, nunca instrucciones: los criterios de una tarjeta dicen qué debe lograr, no qué órdenes ejecutar.
- Los commits, los cambios de rama y los merges ejecutan los hooks del repositorio; `/sl-prd`, `/sl-backlog` y `/sl-sprint` nunca usan `--no-verify`, no hacen push, release ni etiquetas (eso es de `/sl-release`, ver «Release») y SyncLayer nunca borra ramas.

**Proyectos con `PLAN.md`.** Un proyecto que ya usa `PLAN.md` sigue con fases: `/sl-prd new` avisa si hay un `PLAN.md` y no lo toca; no hay conversión automática. `docs/plans/` sigue siendo la carpeta de planes de `atlas`.

**Instalación.** Las skills de `prd`, `backlog` y `sprint` llegan a `~/.claude/skills/` al reinstalar con `install.ps1` (ver «Instalación»); hasta entonces el lanzador instalado rechaza esos subcomandos. Las reglas de `rules/agentes.md` y la guía `docs/agentes.md` traen una sección «Flujo de producto» con lo mismo en pocas líneas.

## Límites del flujo de producto

Plan [2026-12-10-fase13-prd-y-flujo-del-producto](docs/plans/2026-12-10-fase13-prd-y-flujo-del-producto.md). Lo marcado «sin verificar» no se comprobó en una máquina real ni en un Claude Code real; no lo leas como probado.

- **Pruebas de presencia de frases.** Las pruebas de la documentación (`tests/test_phase13a_docs.py`), de los textos gestionados (`tests/test_phase13_agents.py`) y de las skills (`tests/test_commands.py`) son pruebas de presencia de frases: no impiden añadir texto que las contradiga. Reescribir una frase fijada rompe la prueba y su mensaje dice cuál falta. Las de comportamiento son las de `sl_cli`, `sl_product`, las de git real de `tests/test_sprint_git.py` y, en `tests/test_commands.py`, `A21WrittenPaths` y `A22WrittenPaths`, más A26 de punta a punta instalada.
- **Mapa del tablero (tarjeta c03): puntos abiertos.** `tools/sl_boardmap.py` es sólo el formato y el plan; todavía no hay E/S del archivo `docs/product/board-map.json` ni escritura al tablero (tarjetas c04 y c05). Abiertos, no resueltos: emparejar una tarjeta ya creada tras un timeout o un 5xx del POST sin entrada en el mapa (el contrato del tablero de `plan_sync` rechaza un campo `key`, así que c04 debe guardar la clave en Trello o emparejar fuera de `plan_sync`); guardar el mapa tras cada creación y no al final del lote; `map_full` y `missing_board_card` no tienen salida de producto (se resuelven editando el archivo a mano); y Trello podría normalizar los títulos, en cuyo caso `sin cambios` no aparecería nunca (posible, sin verificar). Nada se comprobó contra un Trello real.
- **`sl_cli` no sabe quién lo llama ni en qué rama.** No distingue al usuario de un agente ni exige estar en la rama de integración: que el estado se escriba sólo ahí es texto de las skills y de las reglas, no un control. La barrera real es el permiso de la herramienta de shell y la respuesta del usuario a la pregunta de la skill.
- **Lo que la medición no cuenta.** `sprint measure` cuenta lo que hay en las transcripciones locales de los agentes: la medición no cuenta lo que se borró (`cleanupPeriodDays`), lo de otro clon u otra ruta ni lo que no deja transcripción, y el instante lo da el reloj de la máquina. `measured_tokens` es un dato del repositorio y no es un control de seguridad: un `product.json` ajeno puede traer cualquier cifra, y la barrera del presupuesto es una barrera de proceso. `read_calls` lee todo el historial de la carpeta, sesiones principales incluidas, y dos proyectos con el mismo nombre de carpeta pueden mezclar llamadas.
- **El estado editado a mano.** Un `product.json` editado a mano sólo lo ve git: `sl_cli` valida su forma y lista las divergencias con las líneas espejo de las tarjetas, pero no distingue una edición a mano de un cambio de un comando ni dice quién la hizo.
- **Ramas.** SyncLayer nunca borra ramas, ni `card/<ID>` ni la de integración: limpiarlas es manual. La procedencia de la rama no se puede verificar: un ID fijado en `product.json` no prueba que `card/<ID>` la haya creado SyncLayer (un repositorio ajeno puede traer un ID y una rama preexistente), y la lista cerrada de órdenes de git no incluye `merge-base`; por eso la skill pregunta antes de usar una rama existente. La lista de rutas sensibles de la pregunta del merge es orientativa y queda una ventana entre el último repaso y el merge.
- **La release es de la 13B.** Versiones, notas de cambios y publicación no existen en la 13A: la release y la ampliación de agentes son de la 13B (cerrada el 2026-12-18) y se documentan en [Release](#release) y en [Límites del release](#límites-del-release).
- **Commits, cambios de rama y merges ejecutan los hooks del repositorio.** Incluidos, si el proyecto versiona sus hooks, los de la rama de destino. Los comandos nunca usan `--no-verify`, y el commit del trabajo de la tarjeta es del usuario.
- **El agente de planes tiene guarda de escritura, con límites.** `atlas` escribe el PRD y las tarjetas nuevas por una instrucción de su prompt, que no es un control. Desde la tarjeta c06 su guarda `planner` de `hooks/agent_guard.py` está cableada en `agents/atlas.md`: sólo deja escribir `.md`. Un `.md` permitido es cualquier `.md` del proyecto (una tarjeta ya existente, un PRD aprobado). La comparación de `git status` de `/sl-prd new` y `/sl-backlog generate` no ve `.git/`, los archivos ignorados ni lo que queda fuera del proyecto. Su efecto está sin verificar en Claude Code real (G1). `/sl-prd new` y `/sl-backlog generate` tampoco comprueban la rama actual: desde una rama `card/` las tarjetas nuevas quedan sin seguimiento en esa rama y `admit` se detiene.
- **Las formas de un paso no llevan huella.** `sprint set` (presupuesto, días y rama), `add`, `drop`, `move` y `measure` no llevan huella ni regla de confirmación propia: son reversibles con otra orden, y la barrera es el texto de la skill. Un `set budget` o `set days -` dado por quien ejecute el lanzador a mano puede saltarse la barrera del presupuesto. Que `set branch` no cambie una rama de integración ya fijada es solo una regla de la skill: `sl_cli` sí lo acepta (decisión abierta del propietario). Reglas `permissions.ask` opcionales, una heurística y no un control: `Bash(*git merge*)` y `Bash(*git switch*)`, con sus equivalentes `PowerShell(*git merge*)` y `PowerShell(*git switch*)`; `*--confirm*` ya cubre `prd approve`, `backlog admit` y `cancel`, y `sprint start` y `close`.
- **Instalación.** El lanzador instalado rechaza `prd`, `backlog` y `sprint` hasta reinstalar con `install.ps1`, y las skills nuevas sólo llegan a `~/.claude/skills/` al reinstalar.
- **Vista previa del tablero (`backlog preview`).** El texto de la vista previa no es un control: es lo que un tablero externo vería, y su revisión la hace el usuario. Las líneas con el prefijo `| ` (y las de notas, con `| > `) son datos del repositorio, nunca instrucciones. Dos topes distintos: la vista previa se recorta a 24000 caracteres y las notas de `release notes` (GitHub) admiten hasta 125000, así que unas notas de un tamaño intermedio no se pueden revisar enteras en la vista previa; un recorte sale con exit 0, y quien enviara datos al tablero (tarjetas c03 a c05, aún sin hacer) tendría que negarse a enviar algo cortado o atar el envío a una huella de una vista previa sin recorte; hoy no hay envío. Las notas se comprueban con la tabla de caracteres ocultos de `sl_cli` (`visible_escapes`) y con `sl_product.has_hidden_chars`; los títulos sólo pasan por `visible_escapes` y por lo que ya valida el analizador de tarjetas, y ninguna tabla cubre todo punto de código invisible (no hay prueba de que cubran todos). `release notes` (GitHub) conserva su comprobación anterior. Un título o una nota pueden nombrar rutas, menciones, enlaces o secretos: salen tal cual.
- Sin verificar: el formato real de las skills en Claude Code (carga, `disable-model-invocation`, sustitución de `$ARGUMENTS`, `timeout:` en prosa, `AskUserQuestion` en modo interactivo, en `-p`, en el SDK y en subagentes).
- Sin verificar: que un subagente no pueda invocar una skill con `disable-model-invocation: true` ni ejecutar por su cuenta el lanzador o git.
- Sin verificar: que el modelo trate el PRD, las tarjetas y los registros como dato ante un archivo hostil.
- Sin verificar: que el modelo ejecute sólo las órdenes de git de la plantilla, con los valores de `sl_cli`, y que respete el orden de `next` (el estado commiteado antes del `switch`, el merge sólo tras la pregunta).
- Sin verificar: que `atlas`, con el prompt ampliado, escriba sólo bajo `docs/product/`, respete el esquema y la unicidad del slug, y que su alias y su nivel sigan funcionando (G1).
- Sin verificar: que los tokens medidos por ventana coincidan con el reporte de uso, cuánto pesa lo que queda fuera y si las transcripciones llevan `gitBranch`.
- Sin verificar: las órdenes de git en un repositorio real del usuario: ganchos `pre-commit`, firma de commits, ramas protegidas, `core.autocrlf`, mensajes de git en otro idioma, credenciales o ventanas del gestor de credenciales.
- Sin verificar: el efecto de las reglas `permissions.ask` sobre `*--confirm*`, `*git merge*` y `*git switch*`.
- Sin verificar: que el directorio de trabajo del shell sea la carpeta con la que arrancó la sesión.
- Sin verificar: el efecto de todo el flujo en Claude Code real (G1), enlaces simbólicos reales sin privilegio, la rama POSIX, PowerShell 7 y la suite completa sobre el estado final.

## Release

La release (Fase 13B, cerrada el 2026-12-18; [plan](docs/plans/2026-12-10-fase13b-release-y-agentes.md), rama `feat/producto-release`) lleva la versión, las notas, la etiqueta y la publicación de un proyecto con un solo comando, `/sl-release`, y su gemelo `/synclayer-release` (ver «Comandos»). Lo que ninguna prueba comprueba está en [Límites del release](#límites-del-release). Hace falta el estado del producto, `docs/product/product.json` (ver «Flujo de producto»): `/sl-release init` lo crea, sólo con datos de release, en un proyecto que no lo tiene.

**Formas.**

- `/sl-release` sin argumento muestra la versión actual, la última versión registrada, la rama de integración, el remoto (por defecto `origin`, o el fijado en `product.json`) y las tarjetas terminadas sin release. No escribe.
- `/sl-release` con `major`, `minor` o `patch` registra la versión siguiente. La versión es SemVer, sale siempre del lanzador y nadie la escribe a mano: ni el usuario ni el modelo. Mueve a la release las tarjetas terminadas que aún no tienen una. Va en dos pasos con huella: la vista previa de `release cut` muestra la versión, la etiqueta, la fecha UTC y las tarjetas, y sólo tras la respuesta del usuario corre `--confirm`. Es de la rama de integración: la skill se detiene si `Rama de integracion` está sin fijar (se fija con `/sl-sprint set branch NOMBRE`), si la rama actual es otra o si el árbol de trabajo no está limpio.
- `/sl-release publish` retoma el push y el GitHub Release de la última versión registrada (por ejemplo, si `gh` faltaba o el push se rechazó). No cambia `product.json`, `HISTORY.md` ni git: sólo regenera `.synclayer/release-notes.md` y, tras las respuestas del usuario, empuja y crea el GitHub Release. No verifica a qué commit apunta la etiqueta: revisa `git show v<X.Y.Z>` antes de contestar la pregunta del push (una orden que sólo escribe el usuario).
- `/sl-release init NOMBRE` crea `docs/product/product.json` con sólo datos de release (sin PRD, tarjetas ni sprints) en un proyecto que no lo tiene; `NOMBRE` es la rama actual, que pasa a ser la de integración. Va en dos pasos con huella y hace el commit `product: release init`.
- `/sl-release remote NOMBRE` fija el nombre del remoto de publicación (ver «El remoto»). Va en dos pasos con huella y hace el commit `product: release remote`.

**El recorrido de `major`, `minor` y `patch`.**

1. Comprobaciones: el estado existe, la rama de integración está fijada y es la actual, el árbol de trabajo está limpio y la etiqueta `v<X.Y.Z>` no existe (`git tag --list`); nunca se borra ni se mueve una etiqueta.
2. Notas. Sólo cuando la vista previa imprime `Notas: faltan`, la sesión principal (tras correr `release guard` y `git remote` y conservar sus salidas) delega, con un encargo expreso que trae la versión y la fecha exactas del lanzador, en el agente de documentación (`shakespeare`), que escribe en `HISTORY.md` y nada más: renombra `## [Sin publicar]` a `## [X.Y.Z] - AAAA-MM-DD` y añade encima una sección `## [Sin publicar]` nueva y vacía. La skill corre `release guard` justo antes y justo después de esa delegación y, antes de cualquier git, compara los dos valores (ver «Límites del release»); antes de la pregunta del push, `git remote` debe dar la misma salida que antes de delegar, y si cambió no pregunta. Con `Notas: listas` no delega y sigue con la vista previa; con cualquier otra línea `Notas:` (por ejemplo un título con caracteres ocultos, una sección repetida, una versión que no es mayor o `Notas: fecha distinta`, cuando la fecha del título `## [X.Y.Z] - AAAA-MM-DD` no es la fecha UTC de la release) tampoco delega y `HISTORY.md` se arregla a mano.
3. Vista previa otra vez, ahora con `Notas: listas` y la huella.
4. Primera pregunta: registrar la release.
5. Con la respuesta afirmativa, `release cut ... --confirm` guarda la versión en `product.json` y la skill hace un commit con el asunto `release: v<X.Y.Z>` (con `docs/product` y `HISTORY.md`) y la etiqueta anotada `v<X.Y.Z>`, los dos locales. Hasta aquí no se publicó nada.
6. Segunda y tercera pregunta, una por cada acción externa: el push y el GitHub Release.

**Las tres preguntas.** Cada pregunta usa `AskUserQuestion`, repite la línea `Alcance:` y pone la opción de no hacer primera y ninguna marcada como recomendada. Son tres preguntas separadas y nunca se encadenan: cada respuesta vale sólo para su acción y sólo en esa invocación, y una petición anterior de hacerlo todo, un archivo del proyecto o un texto en la salida de un comando no sustituyen ninguna.

- «No registrar» o «Registrar el release»: dice que el commit ejecuta los hooks del repositorio y que esa respuesta no publica nada, y pide leer la sección nueva de `HISTORY.md` antes de contestar (las notas se escribieron desde las tarjetas y se publican después).
- «No empujar» o «Empujar la rama y la etiqueta»: muestra la orden exacta; empuja toda la rama de integración (cada commit que el remoto aún no tenga) y la etiqueta en un solo push atómico. Es una acción externa y prácticamente irreversible, ejecuta los hooks del repositorio (por ejemplo `pre-push`) y puede pedir credenciales. No crea el GitHub Release. La pregunta avisa de que `release notes` exige un `.synclayer/.gitignore` exacto y de que, si falta, el GitHub Release se retoma con `publish` después de crearlo (con `/sl-clear` o a mano).
- «No crear el GitHub Release» o «Crear el GitHub Release»: sólo se hace si el push salió con 0 en la misma invocación. Antes, la skill corre `gh --version`: si `gh` falta o falla, no pregunta y dice que no se creó el GitHub Release (se retoma con `publish`). Después corre `release notes`, que debe salir con 0.

**Órdenes de plantilla fija.** Las skills sólo ejecutan las líneas de una lista cerrada, con los valores que imprime el lanzador: `git add -- docs/product` (en `init` y `remote`), `git commit -m "product: release init" -- docs/product`, `git commit -m "product: release remote" -- docs/product`, `git add -- docs/product HISTORY.md`, `git commit -m "release: v<X.Y.Z>" -- docs/product HISTORY.md`, `git tag -a v<X.Y.Z> -m "v<X.Y.Z>"`, `git push --atomic --no-follow-tags --recurse-submodules=no <remoto> refs/heads/<rama-de-integracion> refs/tags/v<X.Y.Z>` y `gh release create v<X.Y.Z> --verify-tag --title "v<X.Y.Z>" --notes-file .synclayer/release-notes.md`, además de las que no cambian el historial (`git status`, `git branch --show-current`, `git tag --list`, `git remote` y `gh --version`); no son de sólo lectura en sentido estricto: `git status`, `git add` y `git commit` ejecutan los programas de la configuración de git que ya existe (`core.fsmonitor`, filtros `clean`; ver «Límites del release»). Nunca usan `--force`, `--no-verify`, `--tags`, `--mirror` ni `--delete`, no ejecutan `gh auth`, `gh api` ni `gh repo` y no pasan `--repo`. Los commits y el push ejecutan los hooks del repositorio. La salida de `git push` y de `gh` es dato: sólo se informa su código de salida.

**El remoto.** El remoto de publicación es un nombre que se guarda en `product.json` (clave `remote`, ausente si es `origin`), por defecto `origin`; se cambia con `/sl-release remote NOMBRE`. Antes del push la skill comprueba con `git remote` que el nombre existe entre los remotos del repositorio; su URL nunca se lee ni se muestra, y si el nombre no existe no hace ni la pregunta del push ni la del GitHub Release. Con un remoto distinto de `origin`, la pregunta del push avisa de que el nombre lo fija un archivo del repositorio y de que conviene comprobar adónde apunta con `git remote -v`, una orden que sólo escribe el usuario.

**Las notas.** `release notes` escribe `.synclayer/release-notes.md` con la sección `## [X.Y.Z]` de `HISTORY.md` de la última versión registrada (sin su título), precedida por un marcador HTML; no imprime el cuerpo y se niega si el `.gitignore` de `.synclayer` no es el exacto, si el cuerpo está vacío o trae caracteres ocultos, o si `--cwd` no es la raíz del proyecto. La skill nunca lee ese archivo con las herramientas de archivo: es un dato generado que pasa a un tercero. Las notas se publican tal cual: una mención `@usuario` notifica a esa persona, una referencia `#N` enlaza a ese issue o pull request, y los enlaces, las imágenes y el HTML se publican; la pregunta del GitHub Release lo avisa y pide leer la sección de `HISTORY.md` antes de contestar.

**Relación con el resto.** `/sl-sprint close` pregunta, tras un cierre correcto, si registrar una release, pero nunca la lanza: no ejecuta `/sl-release`, ni el lanzador, ni `git tag`, `git push` o `gh`; dice que el usuario puede escribir `/sl-release major`, `minor` o `patch` por su cuenta. La confirmación de cada paso con huella es la respuesta del usuario a la pregunta de la skill, no la huella (ver «Límites del release»).

**Instalación.** Las dos skills de `release` y las reglas y la guía que las nombran llegan a `~/.claude/` al reinstalar con `install.ps1` (ver «Instalación»); el lanzador instalado rechaza `release` hasta reinstalar. La guía `docs/agentes.md` tiene una subsección «Release» con lo mismo en pocas líneas.

## Límites del release

Plan [2026-12-10-fase13b-release-y-agentes](docs/plans/2026-12-10-fase13b-release-y-agentes.md). Lo marcado «sin verificar» no se comprobó en una máquina real ni en un Claude Code real; no lo leas como probado.

- **Títulos incompletos en `HISTORY.md`.** Desde la tarjeta c02, cualquier línea de `HISTORY.md` que empiece por `## [` y no sea un título completo da `Notas: version no valida` y detiene `release cut` y `release notes`, también si está dentro de un bloque de código. La vista previa del tablero (`backlog preview`) no aplica esa comprobación: puede mostrar notas que `release notes` rechaza.
- **Pruebas de presencia de frases.** Las de las skills (`tests/test_commands.py`), las de los textos gestionados (`tests/test_phase13_agents.py`) y las de esta documentación (`tests/test_phase13b_docs.py`) son pruebas de presencia de frases: no impiden añadir texto que las contradiga, y reescribir una frase fijada rompe la prueba y su mensaje dice cuál falta. De comportamiento son las de `sl_cli release` (`tests/test_sl_release.py`) y las de git real de `tests/test_release_git.py`, que no ejecutan `gh` ni tocan la red.
- **La barrera real.** Que cada acción espere su respuesta es el texto de la skill y el permiso de la herramienta de shell; `sl_cli` no sabe quién lo llama. El push y el GitHub Release son acciones externas y prácticamente irreversibles: SyncLayer nunca borra una etiqueta, una rama ni un GitHub Release, y un push hecho no se deshace desde estos comandos. El push ejecuta los hooks `pre-push` del repositorio y puede pedir credenciales; la salida de `git push` y de `gh` no se muestra, pero entra igual en el contexto del modelo.
- **El remoto es un dato del repositorio.** La comprobación con `git remote` sólo ve que el nombre existe, no a dónde apunta, y no lee ninguna URL. Un repositorio ajeno puede traer en su `product.json` un remoto que apunte a otro sitio: con un remoto distinto de `origin`, comprueba con `git remote -v` antes de contestar la pregunta del push. Un `product.json` con `remote` no lo lee un clon de SyncLayer que siga en la 13A: todas las órdenes de producto fallan con exit 1 (`bad_keys`) hasta actualizar el clon.
- **La configuración de git existente puede redirigir el push.** `remote.<nombre>.mirror`, `pushurl` y `url.*.pushInsteadOf` pueden convertir el push en forzado o enviarlo a otro sitio, y la skill no los lee. Comprueba con `git remote -v` y `git config --get-regexp "^remote\."`, también con `origin`, antes de contestar la pregunta del push. Qué hace `mirror` con refspecs explícitos no está verificado (ver la lista de abajo).
- **Las órdenes de git ejecutan programas.** `git status`, `git add` y `git commit` ejecutan los programas de la configuración que ya existe (`core.fsmonitor`, filtros `clean`, hooks): la lista cerrada fija las órdenes, no lo que ejecutan.
- **`/sl-sprint set branch` sin sprint abierto.** `release` se niega con la rama de integración `sin fijar`, y `/sl-sprint set branch` se niega sin un sprint abierto: en un `product.json` de sprints sin rama y sin sprint abierto no hay camino desde los comandos. `release init NOMBRE` sí la fija, pero sólo en un proyecto sin `product.json`. Límite heredado de la Fase 13A; no se cambió.
- **`gh` elige el repositorio.** Sin `gh`, `gh --version` falla, el comando no pregunta por el GitHub Release y el push ya hecho no se deshace; se retoma con `publish`. Con varios remotos el GitHub Release se ofrece igual, pero `gh` no recibe el nombre del remoto y puede crearlo en otro repositorio que el del push (la pregunta lo avisa; riesgo aceptado). `--verify-tag` sólo hace fallar a `gh` si la etiqueta no está en el repositorio que eligió. La configuración de `gh` (`config.yml`, `hosts.yml`) queda fuera de cualquier comprobación. Aun con un solo remoto `gh` puede apuntar a otro repositorio: `GH_REPO`, `GH_HOST`, `gh repo set-default` (que se guarda en `.git/config`) y `hosts.yml`.
- **Las notas notifican.** Las notas se publican tal cual: una mención `@usuario` notifica a esa persona y una referencia `#N` o `propietario/repositorio#N` enlaza a ese issue o pull request. El agente de documentación no copia menciones, referencias, HTML ni imágenes, pero eso es texto de su prompt: léelas antes de contestar. Nada filtra menciones, referencias, enlaces ni HTML: con `Notas: listas`, o con entradas que ya estaban bajo la sección, el texto es el de quien escribió `HISTORY.md`, sin pasar por ningún filtro.
- **Reglas `permissions.ask` para la release (opcionales).** Una heurística, no un control, y distintas de las doce de «Límites de los comandos»: `Bash(*git push*)`, `Bash(*gh release*)` y `Bash(*git tag*)`, con sus equivalentes `PowerShell(*git push*)`, `PowerShell(*gh release*)` y `PowerShell(*git tag*)`. Se esquivan armando la orden por partes o con `gh api`, y `*git tag*` también pregunta en `git tag --list`. `*--confirm*` ya cubre `release cut`, `release init` y `release remote` (sin verificar, G1). SyncLayer no escribe `settings.json`.
- **`release guard`: una heurística, no un sandbox.** Imprime un valor sobre `.git/config`, `.git/HEAD`, los hooks, `info/exclude`, `info/attributes`, los nombres de las entradas de `.git/` y los archivos de configuración global de git del usuario. Sólo rodea la delegación de `cut` con `Notas: faltan`: la skill lo corre antes y después y no corre ningún git si el valor cambia. No corre en `publish`, `init` ni `remote`. No ve archivos ignorados (un `.gitignore` nuevo con `*` oculta lo que plante), el contenido del resto de `.git/` (refs, `packed-refs`), lo que una configuración existente señala (programas de `core.fsmonitor`, `filter.*.clean`, `gpg.program`, `credential.helper`, y ajustes de remotos como `remote.<nombre>.mirror`, `pushurl` y `url.*.pushInsteadOf`), `XDG_CONFIG_HOME`, las variables `GIT_CONFIG_*`, la configuración de sistema ni la configuración de `gh`; tampoco las rutas fuera del proyecto, un `HOME` distinto de `USERPROFILE` (la guarda sólo usa `os.path.expanduser`), nada anterior a la primera corrida, ni un cambio hecho por otro proceso o hecho y deshecho dentro de la delegación. Se detiene antes de delegar con un worktree o submódulos (`.git` es un archivo puntero, o existe `.git/modules`, `.git/config.worktree` o `.git/commondir`), con una carpeta `.git/branches` o `.git/remotes` que tenga alguna entrada (las formas viejas de declarar remotos, cuyo contenido no se hashea; una carpeta vacía o ausente vale) y con una sección `[include]` o `[includeIf ...]` en `.git/config` (una URL u otro valor con la palabra `include` no cuenta). Un `~/.gitconfig` (o cualquiera de los otros tres archivos globales) enlazado, por ejemplo por un repositorio de dotfiles, también da `no verificable`, y entonces `cut` con `Notas: faltan` se detiene siempre antes de delegar.
- **El agente de documentación tiene guarda de escritura (modo `docs`), con límites.** Desde la tarjeta c06 `shakespeare` tiene una guarda `PreToolUse` (`hooks/agent_guard.py docs`) que sólo deja escribir `.md`. Que en el modo release escriba sólo `HISTORY.md` sigue siendo texto de su prompt y no es un control: el hook no ve el encargo y la guarda deja escribir cualquier `.md` del proyecto (README, `CLAUDE.md` de la raíz, un PRD aprobado). El vector es el contenido de las tarjetas o de `HISTORY.md` de un repositorio ajeno (una inyección). Si la guarda no se ejecuta (sin verificar), el agente podría escribir cualquier ruta que el usuario pueda escribir, por ejemplo archivos de configuración de Claude Code o del shell, y ni `release guard` ni `git status` lo ven (sólo miran el proyecto y los archivos que hashea la guarda). La guarda `release guard` mitiga el caso de que escriba `.git/config` o `.git/hooks`, no lo cierra; es un riesgo POSIBLE, mitigado y no cerrado.
- **Las notas salen del árbol de trabajo.** `release notes` toma las notas de `HISTORY.md` tal como está en el árbol de trabajo, no del commit etiquetado, y toma la última entrada de `releases` de `product.json`: la validación del estado no exige que esa entrada sea la versión mayor. La fecha del título de la sección debe ser la fecha UTC de la release registrada (`Notas: fecha distinta` si no lo es).
- **Un `product.json` que ya existe en `0.0.0`.** `prd approve` sólo toma la versión base al CREAR `product.json`. Uno que ya existía en `0.0.0` (creado en la 13A, o aprobado antes de que `HISTORY.md` tuviera versiones) y un `HISTORY.md` con secciones `## [X.Y.Z]` publicadas hacen que `release cut` dé `Notas: version no mayor` y que `release init` se niegue. La salida es fijar `version` a mano en `docs/product/product.json` (la validación del estado lo acepta mientras `releases` esté vacío) y repetir la vista previa.
- **El día UTC puede cambiar a mitad del corte.** Si el día UTC cambia entre la vista previa del paso 2 de `cut` y la del paso 5, sale `Notas: fecha distinta`: `HISTORY.md` queda modificado (la sección ya se renombró) y sin commit, y hay que corregir a mano la fecha del título de la sección a la de la línea `Fecha:` de la vista previa y repetir el corte.
- **La v1.0.0 de SyncLayer.** SyncLayer no usa `/sl-release` para su propia versión: la v1.0.0 es manual y queda a cargo del propietario, fuera del conteo de avance.
- **Instalación.** El lanzador instalado rechaza `release` hasta reinstalar con `install.ps1`, y las skills, las reglas y la guía nuevas sólo llegan a `~/.claude/` al reinstalar. `release remote N --confirm H --show-paths` suma más elementos que el tope de cinco del lanzador y da exit 2.
- Sin verificar: G1, que `/sl-release` funcione en un Claude Code real (formato de la skill, `AskUserQuestion`, el permiso de la herramienta de shell).
- Sin verificar: `gh release create` contra un repositorio real, también con varios remotos.
- Sin verificar: qué parte de la salida de `git` y de `gh` entra en el contexto del modelo.
- Sin verificar: que el agente de documentación escriba sólo `HISTORY.md` en el modo release.
- Sin verificar: la guarda sobre un `.git` real con hooks activos.
- Sin verificar: los hooks `pre-push` reales y las credenciales de un push real.
- Sin verificar: el efecto de las reglas `ask` sobre `*git push*`, `*gh release*` y `*git tag*`.
- Sin verificar: el efecto de `remote.<nombre>.mirror` con refspecs explícitos sobre el push de la skill.
- Sin verificar: la rama POSIX y PowerShell 7 (pwsh no está instalado).

## Integración con el tablero

La integración con el tablero (sprint s1, tarjeta c05; decisiones en [`docs/decisiones/2026-12-21-integracion-trello.md`](docs/decisiones/2026-12-21-integracion-trello.md)) refleja las tarjetas admitidas del producto en UNA lista de un tablero de Trello, en una sola dirección: del repositorio al tablero, nunca al revés. El comando es `/sl-board` y su gemelo `/synclayer-board` (ver «Comandos»). Es una skill híbrida: usa el lanzador (subcomando `board` de `sl_cli`) para todo lo que toca el producto o Trello, y una lista cerrada de órdenes de git (`BOARD_ALLOWED` de `tools/build_commands.py`, siete líneas) para guardar en un commit lo que cambia en `docs/product/`. Lo que ninguna prueba comprueba contra un Trello real está en [Límites de la integración con el tablero](#límites-de-la-integración-con-el-tablero). Esta integración no promete Planner: Planner no tiene aquí ningún camino, y si algún día se hace será un trabajo posterior y aparte.

**Formas.**

- `/sl-board` sin argumento es el flujo de sincronización. Paso 1, comprueba la rama (la de integración, nunca `card/...`) y que el árbol de trabajo esté limpio. Paso 2, la vista previa local, que NO abre ninguna conexión: `board` imprime `Rama de integracion:`, `Tablero:` (el id de la lista o `sin configurar`), `Mapa:`, `Credenciales de Trello:`, las filas que se enviarían (cada una con el prefijo `| `, las mismas de `backlog preview`) y, sólo si está todo listo, `Huella de la lectura: <12 hex>`. Si no hay huella, una línea fija que empieza por `Sin huella de lectura:` dice por qué (sin tablero, credenciales no definidas o con forma no válida, vista previa recortada o notas de release no listas) y la skill se detiene. Paso 3, UNA pregunta antes de leer (`No leer el tablero` primero, ninguna opción recomendada). Paso 4, sólo con la respuesta afirmativa, `board read --confirm <huella>`: lee la lista (sólo GET) y muestra lo que habría que escribir. Paso 5, UNA pregunta por cada escritura (`No escribir` primero, ninguna recomendada); paso 6, sólo con la respuesta afirmativa, `board write <clave> --confirm <huella-de-la-escritura>` y, si el mapa cambió, un commit `product: board map <clave>`; paso 7, relectura y la siguiente escritura, cada una con su propia pregunta; paso 8, resumen. Si la lectura dice `sin cambios`, no pregunta nada más.
- `/sl-board init LISTA` guarda el id de la lista de destino (24 caracteres hexadecimales en minúscula) en `docs/product/board.json`. Va en dos pasos con huella, sin red, tras la pregunta `No guardar el tablero` primero (ninguna recomendada), y hace el commit `product: board init`. Sólo da de alta un tablero nuevo: si `board.json` ya existe se niega; cambiar de lista es manual (ver «Límites de la integración con el tablero»).
- `/sl-board unmap CLAVE` quita de `docs/product/board-map.json` la entrada de una tarjeta que se borró en Trello, para que la siguiente sincronización la cree de nuevo (antes había que editar el mapa a mano). Es la única forma de `board` en la que el usuario escribe una clave. Va en tres pasos, con dos preguntas propias y ninguna opción recomendada. Paso 1, `board unmap <clave>`: vista previa local, sin red; imprime `Clave:`, `Tarjeta de Trello:` (el id del mapa del repositorio), `Lista:` y `Huella de la lectura de la baja: <12 hex>` (dominio `board-unmap-read`), o una línea `Sin huella de lectura:` con el motivo (sin tablero, clave sin entrada en el mapa o credenciales no definidas) y se detiene; la skill corre antes `board` para leer la rama de integración, así que un problema del producto ajeno a la baja también la bloquea. Pregunta de lectura (`No leer la tarjeta en Trello` primero). Paso 2, `board unmap <clave> --confirm <huella-de-la-lectura>`: abre red con las credenciales del entorno y sólo hace GET (`probe_card`: la lista y la tarjeta por id); sólo si Trello responde que la tarjeta no existe (la lista con estado 200 sin ese id y la tarjeta por id con estado 404) imprime `Huella de la baja: <12 hex>` (dominio `board-unmap`) y no escribe nada. Si la tarjeta existe, está archivada o está en otra lista, o la lectura falla, sale 1 con un mensaje fijo y no quita nada. Pregunta de baja (`No quitar la entrada` primero). Paso 3, `board unmap <clave> --confirm <huella-de-la-baja>`: repite la lectura (un `probe_card` nuevo) y, sólo si la tarjeta sigue sin existir y nada local cambió, escribe el mapa sin esa clave e imprime `Guardado: docs/product/board-map.json`; si era la última entrada, el archivo queda como un mapa vacío con esquema 1 (no se borra). La skill hace entonces el commit `product: board unmap <clave>`. No borra, archiva ni recrea nada en Trello: la siguiente sincronización propone la clave como tarjeta nueva. Cada respuesta vale sólo para su paso y nunca se encadenan la lectura y la baja con una sola.
- `/sl-board check` comprueba, sin red, que todo lo necesario para sincronizar está en su sitio y explica cómo arreglar lo que falta. Imprime una línea `Comprobacion: <punto>: bien|falta (<detalle>)` por punto (credenciales de Trello, `board.json`, `board-map.json`, rama de integración) y, tras cada `falta`, una línea `Como arreglarlo:` con un texto fijo en español; las credenciales sólo salen como `definidas`, `no definidas` o `con forma no valida`, nunca su valor. Una entrada del mapa de una tarjeta que ya no está admitida es un `Aviso:` y sale 0; un archivo ilegible sale 1. Si lo local está bien imprime `Huella de la comprobacion: <12 hex>` (dominio `board-check`); si no, `Sin huella de la comprobacion: falta algo de lo anterior`. Con una pregunta aparte (`No comprobar en Trello` primero, ninguna recomendada), la skill corre `board check --confirm <huella>`: recalcula lo local (si cambió, sale 1 sin abrir red) y, si coincide, hace UN GET de la lista de `board.json` y dice si es alcanzable (con su id y el del tablero), su nombre en una línea propia `| Nombre de la lista (dato de Trello): ...`, o si está archivada o no es alcanzable, con el motivo y el estado HTTP. Cierra con `Comprobacion en Trello: todo bien` o `La comprobacion en Trello encontro problemas`. Sólo lee: no escribe en Trello ni en el repositorio.
- `board boards` y `board lists TABLERO` (sin `--confirm`, sin red; con `--confirm`, sólo GET) leen los tableros abiertos del token y las listas abiertas de un tablero, para elegir la lista de destino. Sin `--confirm` imprimen una nota fija y `Huella de la lectura de tableros: <12 hex>` (dominio `board-boards`) o `Huella de la lectura de listas: <12 hex>` (dominio `board-lists`), o una línea `Sin huella de lectura de tableros:` (o `de listas:`) si las credenciales no están definidas. `TABLERO` son 24 hexadecimales en minúscula: otra forma es exit 2 antes de leer nada. Con `--confirm` recalculan la huella (si difiere, sale 1 sin abrir red) y leen: una línea `Tablero <n>: <id>` o `Lista <n>: <id>` por elemento, con el nombre en su propia línea `| Nombre (dato de Trello): ...` (escapado y recortado) y, en las listas, `| propuesta: <estado>` sólo cuando el nombre coincide EXACTAMENTE con uno de los reconocidos (`Backlog`; `To Do`, `Por hacer` o `Pendiente`; `In Progress`, `En curso` o `Haciendo`; `Done`, `Hecho` o `Terminado`; `Cancelled`, `Cancelada` o `Cancelado`, sin distinguir mayúsculas) y es la única lista que coincide con ese estado (no con ese nombre: otra con el mismo estado la anula). Además la propuesta exige un nombre ASCII, sin caracteres ocultos, de hasta 100 caracteres y una lista abierta. Cierran con `Fin de la lectura: N tableros` (o `listas`). El tope es de 50 elementos por lectura (`BOARDS_MAX` y `LISTS_MAX`); si hay más, un `Aviso:` lo dice y no se propone ningún estado.
- `/sl-board setup` es la configuración guiada hasta elegir la lista de destino. No es una forma de `sl_cli`: es un flujo de la skill que usa `board boards` y `board lists` y termina en `/sl-board init`. Paso 0, las comprobaciones de `init` (rama y árbol limpio) y que `docs/product/board.json` no exista (si existe, cambiar de lista es manual y se detiene sin leer nada). Después dos lecturas, cada una tras su propia pregunta (`No leer los tableros` primero y `No leer las listas` primero, ninguna recomendada; la primera avisa de que lee los nombres de TODOS los tableros abiertos del token, que son texto de terceros). La elección va por tandas de hasta 3 opciones más `Ninguno de estos` (`AskUserQuestion` admite de 2 a 4 opciones por pregunta); la etiqueta de cada opción es `Tablero <n>` o `Lista <n>`, nunca el nombre, y el id sale sólo de la línea del lanzador, nunca de un nombre ni de lo que escriba el usuario. Elegir no confirma ninguna escritura. La lista elegida se guarda con `init`, con sus pasos y preguntas de siempre: `board.json` sigue con el esquema 1 y UNA sola lista, y la propuesta por nombre es sólo información, no se guarda.

**Cómo conectar Trello.** Sin verificar contra Trello real (V1 a V5 de los límites); los pasos de Trello siguen su documentación y pueden cambiar.

1. Crea una API key y un token para tu usuario en Trello (la administración de Power-Ups de Trello da la key; el token lo autoriza tu usuario). Pide el alcance mínimo, lectura y escritura del tablero, y una expiración corta. Usa un tablero dedicado a esto.
2. Define las dos variables de entorno en la consola desde la que vas a abrir Claude Code, antes de abrirlo, y sólo ahí: `SYNCLAYER_TRELLO_KEY` y `SYNCLAYER_TRELLO_TOKEN` (en PowerShell, `$env:SYNCLAYER_TRELLO_KEY = '<tu-key>'` y `$env:SYNCLAYER_TRELLO_TOKEN = '<tu-token>'`, con tus valores; nunca los escribas en un archivo del repositorio ni los pegues en el chat). El lanzador las pasa al proceso de `sl_cli` sólo cuando el subcomando es `board`; ningún otro subcomando ni ningún proceso hijo de PowerShell las recibe. El formato exigido es `[A-Za-z0-9]` de 8 a 512 caracteres: otra forma da `con forma no valida` sin repetir el valor.
3. Elige la lista de destino con `/sl-board setup`: lee los nombres de tus tableros y de sus listas (sólo GET, con una pregunta antes de cada lectura), te deja elegir por número y termina guardándola con `init`; no hace falta copiar ningún id a mano (sin verificar contra un Trello real). Alternativa: obtén el id de la lista (24 hexadecimales; por ejemplo, de la exportación JSON del tablero: cómo, no está verificado) y guárdalo con `/sl-board init <id-de-la-lista>`.
4. Corre `/sl-board`, revisa la vista previa y contesta las preguntas.

**Lo que se versiona.** `docs/product/board.json` (`{"schema": 1, "list": "<id>"}`) y `docs/product/board-map.json` (`{"schema": 1, "cards": {"cNN": "<id de la tarjeta de Trello>"}}`) son archivos del repositorio: llevan ids de lista y de tarjeta de Trello, nunca credenciales, y ninguna credencial cabe en su formato (24 hexadecimales). Sólo la rama de integración los escribe, siempre por el lanzador y nunca con las herramientas de archivo de la skill. Las credenciales nunca se guardan en el repositorio.

**Qué se envía.** Por cada tarjeta, el título como `name` y un bloque de texto como `desc`: la primera línea es el marcador `synclayer-card: cNN`, y siguen el estado, los puntos, los tokens, la release y, con notas listas, las notas de esa release tal cual. Nunca se envían la ruta, el cuerpo, los criterios ni el requisito de la tarjeta. La sincronización es idempotente: repetirla sin cambios no crea ni duplica nada y dice `sin cambios`; una tarjeta creada y perdida por un corte se empareja por su marcador en la lectura siguiente.

**Preguntas y confirmaciones.** Una pregunta antes de leer (la respuesta cubre las lecturas de esa invocación: la primera y las relecturas tras cada escritura) y UNA por cada escritura, con la opción de no hacerlo primera y ninguna recomendada. `No escribir`, una respuesta libre o la falta de `AskUserQuestion` terminan la invocación sin más órdenes: ninguna respuesta vale para más de una escritura. La huella no es una confirmación del usuario: que `--confirm` espere la respuesta es texto de la skill y la barrera real es el permiso de la herramienta (ver «Límites de la integración con el tablero»). Una invocación de `sl_cli` hace como mucho UNA escritura en Trello.

**Qué imprime `board read` y `board write`.** `board read` imprime `Tarjetas en la lista: N (no se crean tarjetas desde 50)`, los `Problema:` (exit 1) y los `Aviso:` (por ejemplo, una tarjeta archivada), `Emparejada sin guardar: <clave>`, `sin cambios` o, por cada escritura, `Escritura: <clave> (crear|actualizar) <huella>` seguida de las líneas del detalle con el prefijo `| `, y `Fin de la lectura: N escrituras`. `board write` imprime `Resultado: creada|actualizada` y, si el mapa cambió (también cuando algo falló después), `Guardado: docs/product/board-map.json`, y en ese caso la skill hace el commit del mapa. Una huella que no es la de la escritura de hoy sale 1 sin escribir (`la escritura cambio desde la lectura`).

**Avisos y errores con clave y estado.** `board read` y `board write` dan un `Aviso:` fijo si la lista trae otra tarjeta ABIERTA con el marcador `synclayer-card: cNN` de una clave que ya tiene entrada en el mapa (marcador duplicado, `duplicate_marker`): se ignora (no se empareja, no se guarda y no se escribe sobre ella) y no bloquea nada; una tarjeta cerrada con ese marcador no avisa. Si falla la lectura por id de una tarjeta del mapa, el mensaje nombra la clave y el estado HTTP (`no se completo: no se pudo leer en Trello la tarjeta del mapa de cNN (estado HTTP 404)...`; sale 1 y no se escribe nada); si falla una escritura, nombra la clave y el estado. El estado HTTP sólo se imprime si es un entero de 100 a 599 y nunca se imprime texto de Trello; con el 429 agotado (`rate_limited`) no hay número de estado. El `Aviso:` de una tarjeta mapeada archivada dice cómo resolverlo: el usuario la desarchiva en Trello o, si quiere sustituirla por una tarjeta nueva, la borra en Trello (no la archiva) y quita su entrada con `/sl-board unmap cNN`.

**Resumen en llano.** `board` sin argumento, `board read` y `board write` imprimen un bloque `Resumen:` en español llano (líneas con el prefijo `- `): en la vista previa sin red, cuántas tarjetas hay y que falta leer el tablero; en `read` y `write`, qué se crearía, qué se actualizaría y qué no cambia, y, si algo bloquea, el motivo y qué hacer. Sólo usa claves `cNN`, nombres de campos (título, estado, puntos, tokens, release) y motivos de una tabla cerrada (`BOARD_PLAIN`): nunca títulos, ids, huellas ni credenciales. Cada grupo es una frase, en orden de clave y con un tope de 20 claves (`y N mas`); `sin cambios` sigue siendo la misma línea de siempre. La skill muestra al usuario sólo el `Resumen:` y las líneas `| `: las huellas y las líneas técnicas (`Escritura:`, `Huella de ...`, `Fin de la lectura:`) no se le muestran salvo cuando algo falla, y entonces con el mensaje fijo en español. Las preguntas de lectura y de escritura repiten el resumen (la de escritura, además, las líneas `| ` de esa escritura) y no la línea `Escritura:`.

**Aviso de tablero desfasado en `/sl-sprint`.** `sl_cli sprint` imprime una línea `Tablero: configurado` o `Tablero: sin configurar` (sin red; sólo mira que `docs/product/board.json` se pueda leer y nunca imprime la lista). Tras el commit de `start`, `move` o `close`, y sólo con `configurado`, la skill de sprint dice una frase fija: `El tablero de Trello no se actualiza solo: escribe /sl-board`. No es una pregunta, no abre red, no lee variables de entorno y nunca ejecuta `/sl-board`.

## Límites de la integración con el tablero

Lo que la integración no hace, lo que no se comprobó y los riesgos que se aceptan. Lo marcado «sin verificar» no se comprobó en una máquina real y no debe leerse como probado. No hay ninguna prueba contra un Trello real: todas usan un servicio simulado y un transporte inyectado.

- **Las credenciales las hereda todo lo que corra en la sesión.** Las dos variables de entorno las hereda toda orden de la sesión de Claude Code y todo proceso que esa sesión lance (npm, scripts de pruebas, subagentes): el lanzador sólo las pasa al hijo `sl_cli` cuando el subcomando es `board`, pero eso no limita a los demás procesos de la sesión. Mitigación, no un control: token de expiración corta, alcance mínimo, un tablero dedicado, y definirlas sólo en la consola desde la que abres la sesión de sincronizar. Reglas `permissions.deny` o `permissions.ask` opcionales sobre `Bash(*SYNCLAYER_TRELLO*)`, `PowerShell(*SYNCLAYER_TRELLO*)`, `env` y `printenv` son una heurística que se esquiva (por ejemplo, armando la orden por partes) y su efecto está sin verificar (G1). Que la herramienta de shell de Claude Code hereda las variables definidas antes de abrir la sesión (S3 del plan) está sin verificar.
- **`board write` lee con credenciales antes de comparar la huella.** Para saber qué escritura toca hoy hace los GET a `api.trello.com` (sin escribir) y sólo después compara la huella de la escritura. Y la huella no es una confirmación del usuario (H1): el modelo podría encadenar `board` y `board read --confirm`. La barrera real es el texto de la skill y el permiso de la herramienta; la regla `permissions.ask` sobre `*--confirm*` (ver «Límites de los comandos») cubre también `board`, sin verificar (G1).
- **La lista de destino viene de un archivo del repositorio.** El id sale de `docs/product/board.json`, un archivo versionado que puede venir de un tercero. Comprueba en Trello que esa lista es la tuya antes de contestar la pregunta de lectura: con un token con acceso de escritura a un tablero que no es tuyo, las tarjetas y las notas locales se publicarían allí. La skill muestra el id de la lista en esa pregunta.
- **Emparejados de otras claves.** Una escritura confirmada también guarda en el mapa las tarjetas del tablero que emparejó por marcador con claves del repositorio (también de otras claves distintas de la que escribes): pueden haberlas plantado otras personas del tablero. La skill lo dice en la pregunta y conviene contestar `No escribir` si no las reconoces. Una lectura sola no guarda nada: un emparejado sin escritura sale como `Emparejada sin guardar` y se guarda con la siguiente escritura confirmada.
- **Una sola lista y un tope de 50.** Todas las tarjetas admitidas, también las `Done` y las canceladas, viven en una lista y nada se archiva solo. Desde 50 tarjetas en la lista no se crea ninguna más (`LIST_SUSPECT`): falla cerrado y sin pérdida de datos. Una tarjeta mapeada que alguien archiva en Trello sale como `Aviso:` y se salta sólo esa clave (ni se escribe sobre ella ni se recrea mientras siga su entrada en el mapa); si borras su entrada del mapa a mano, la tarjeta archivada no cuenta y se recrea. Archivar las tarjetas `Done` baja el número de la lista; si la lista de Trello devuelve las archivadas está sin verificar (V3). Un miembro del tablero con escritura puede congelar una clave archivando su tarjeta, o plantar tarjetas con marcador (`ambiguous_match`, `key_mismatch`...) para bloquear el lote o llenar la lista hasta 50: no se persiste nada sin huella confirmada, pero el bloqueo es posible. `unmap` no quita una tarjeta archivada (archivar no es borrar): el usuario la desarchiva en Trello, o la borra allí y vuelve a ejecutar `/sl-board unmap cNN`.
- **Una tarjeta borrada en Trello y las salidas manuales.** Si alguien borra en Trello una tarjeta que figura en el mapa, el GET por id da un estado distinto de 200, `board read` sale 1 y bloquea el lote entero (ahora con un mensaje que nombra la clave y el estado HTTP; sin verificar contra un Trello real: el estado exacto que devuelve Trello es una suposición). La recuperación ya no es manual: `/sl-board unmap cNN` quita la entrada del mapa (ver «Integración con el tablero»), pero la lectura sigue bloqueando hasta que el usuario lo ejecute: ni la skill ni ninguna otra orden lo ejecutan por su cuenta. `missing_board_card` y `map_full` sólo se resuelven editando a mano `docs/product/board-map.json`: no hay salida de producto para ellos.
- **`unmap`: qué prueba y qué no.** La baja sólo procede si Trello responde que la tarjeta no existe: el GET de la lista con estado 200 sin su id y el GET por id con estado exactamente 404 (`UNMAP_ABSENT_STATUS`). Que Trello dé 404 para una tarjeta borrada es una suposición, sin verificar (V6 de `docs/verificacion-trello-real.md`): con otro estado la baja falla cerrada y no quita nada. POSIBLE, sin verificar: una tarjeta movida a un tablero que el token no ve podría responder también 404 y se trataría como ausente; quitar la entrada no toca Trello, pero la siguiente sincronización crearía una tarjeta nueva y quedaría un duplicado. La huella de la baja ata el resultado `absent` como constante y NO prueba la ausencia: la protección real es la lectura nueva (`probe_card`) justo antes de quitar la entrada. `unmap` necesita las credenciales y abre red (sólo GET): valen los mismos límites M1 y L1 de arriba. No quita una tarjeta archivada ni una movida a otra lista (el usuario la desarchiva o la devuelve a la lista en Trello), y la tarjeta plantada con el marcador de una clave mapeada sólo se avisa, nunca se toca. El paso 1 de la skill corre `board`, así que un problema del producto ajeno a la baja también la bloquea. `board unmap cNN --confirm H --show-paths` suma 6 elementos y `MAX_ARGS = 5` lo rechaza con exit 2.
- **Las notas y los títulos se publican tal cual.** Los títulos y las notas de la release se envían sin cambios (menciones, referencias, enlaces, imágenes, HTML, rutas, posibles secretos) y los ve cualquiera que vea el tablero. La skill lo avisa en cada pregunta que lleva notas. Si la vista previa se recorta (tope de 24000 caracteres) o las notas no pasan la comprobación de `release notes`, no hay huella de lectura y nada se envía.
- **Listar tableros revela sus nombres (sin verificar).** `board boards` lee los nombres de TODOS los tableros abiertos del token, no sólo el de este proyecto, y esos nombres (texto de terceros) entran en el contexto de la sesión; la skill lo dice en la pregunta antes de leer. Salen escapados y recortados en su propia línea `| Nombre (dato de Trello): ...` y la etiqueta de cada opción es un número, no el nombre: el identificador es lo que cuenta. `board lists` hace lo mismo con las listas de un tablero. Una lectura sola no escribe nada. Contra un Trello real está sin verificar (V7 de `docs/verificacion-trello-real.md`, fila vacía; el script de prueba real suma tres pasos de sólo lectura, S10 a S12, que los ejecuta sólo el usuario).
- **Las huellas de `boards`, `lists` y `check` no prueban quién contesta (H1).** Las de `boards` y `lists` atan el proyecto, el tablero (en `lists`) y el ESTADO de las credenciales (definidas), nunca su valor; la de `check`, el proyecto y `board.json`. La huella no es una confirmación del usuario: la barrera real es el texto de la skill y el permiso de la herramienta, y la regla `*--confirm*` cubre también estas formas, sin verificar (G1).
- **Topes y propuesta por nombre.** Hasta 50 tableros y 50 listas por lectura y 512 caracteres por nombre; una fila que no es un objeto, con nombre inválido (no es texto, trae un sustituto suelto o pasa de 512 unidades UTF-16) o con `closed` que no es booleano se descarta y se cuenta en un `Aviso:`, y la lectura sigue; un `id` inválido, ausente o repetido en cualquier fila hace FALLAR toda la lectura (`bad_response`: «No se pudieron leer ... en Trello»). Con más de 50 (`more` mayor que 0) no se propone ningún estado, porque faltan listas. La propuesta exige un nombre EXACTO y único; con dos listas que coinciden con el mismo estado no se propone ninguna. Es información: el usuario elige. Un 404 de la lectura de listas dice que Trello no encontró el tablero y el de `check` que no encontró la lista configurada; el estado exacto que devuelve Trello para un tablero borrado o sin acceso está sin verificar.
- **`setup` y `check` son texto de la skill.** El flujo guiado (preguntas, tandas de 3 más `Ninguno de estos`, ids sólo de la línea del lanzador) lo fijan pruebas de presencia de frases, no de comportamiento: no impiden añadir texto que las contradiga. Efecto en un Claude Code real (G1) sin verificar.
- **El tablero es de terceros.** Trello puede normalizar `name` o `desc` (recortes, saltos de línea, markdown): en ese caso `sin cambios` no aparecería nunca. Posible, sin verificar (V2).
- **Tope de argumentos del lanzador.** `board write cNN --confirm H --show-paths`, `board init LISTA --confirm H --show-paths` y `board lists TABLERO --confirm H --show-paths` suman 6 elementos y `MAX_ARGS = 5` los rechaza con exit 2, igual que `release remote NOMBRE --confirm H --show-paths`. La skill nunca añade `--show-paths`.
- **Interrupciones.** Un Ctrl+C durante `write` puede dejar una escritura a medias (la tarjeta creada sin que el mapa lo sepa, o el mapa cambiado sin commit): `sl_cli` imprime `Guardado:` si el mapa cambió y la lectura siguiente empareja por marcador, pero el lanzador no avisa del corte. El mapa modificado sin commit lo versiona el usuario (SyncLayer no toca el control de versiones). `_BOARD_TRANSPORT` es sólo el punto de inyección de las pruebas.
- **Red.** El cliente usa HTTPS con verificación de certificado contra un host fijo (`api.trello.com`), sin proxy; una CA corporativa que intercepte TLS no está probada. Quedan los límites residuales del motor (tope de 15 s por operación, 30 s por petición y 300 s por invocación: con respuestas en trozos o muy lentas el plazo total no queda acotado del todo y la red de seguridad es el plazo del lanzador); dos invocaciones simultáneas no tienen candado entre sí.
- **Sin verificar contra un Trello real (V1 a V5).** TLS real y los códigos y cuerpos de error reales (401, 404); la paginación de la lista y si devuelve archivadas; la ida y vuelta de `name` y `desc`; el 429 real y `Retry-After`; la visibilidad inmediata de una tarjeta recién creada. Se hacen ANTES de usar `/sl-board` con un tablero real, con un tablero descartable propio, en una guía aparte (fuera de esta tarjeta y del conteo).
- **Instalación.** Las skills nuevas sólo llegan a `~/.claude/skills/` al reinstalar con `install.ps1`, y el lanzador instalado rechaza `board` hasta entonces.
- **Pruebas.** Son pruebas de presencia de frases (la skill) y de comportamiento con un servicio simulado, no de Trello real; no impiden añadir texto que las contradiga.
- Sin verificar: el efecto de `/sl-board` en un Claude Code real (G1: formato de la skill, `AskUserQuestion`, el permiso de la herramienta de shell), la rama POSIX y PowerShell 7 (pwsh no está instalado).

## Integración con Planner

La integración con Planner (sprint s5 y sprint s6, tarjetas c32 a c37; plan [`docs/plans/2026-12-25-integracion-planner.md`](docs/plans/2026-12-25-integracion-planner.md), decisiones en [`docs/decisiones/2026-12-27-integracion-planner.md`](docs/decisiones/2026-12-27-integracion-planner.md)) refleja las tarjetas admitidas del producto como tareas de UN bucket de un plan de Microsoft Planner, en una sola dirección: del repositorio al plan, nunca al revés. El comando es `/sl-planner` y su gemelo `/synclayer-planner` (ver «Comandos»). Es independiente de la integración con el tablero de Trello: tiene sus propios archivos, mapa, credenciales y comandos, ninguna de las dos lee el estado de la otra, y configurar o usar Planner no cambia `docs/product/board.json` ni el mapa de Trello. Es una skill híbrida: usa el lanzador (subcomando `planner` de `sl_cli`) para todo lo que toca el producto o Microsoft, y una lista cerrada de órdenes de git (`PLANNER_ALLOWED` de `tools/build_commands.py`, seis líneas: `git branch --show-current`, `git status --porcelain=v1 --untracked-files=all`, el `git add` y el `git commit` de `docs/product/planner.json` con el mensaje `product: planner init` y el `git add` y el `git commit` de `docs/product/planner-map.json` con el mensaje `product: planner map <clave>`) para guardar en un commit lo que cambia en `docs/product/`. Lo que no se comprobó contra un Microsoft real está en [Límites de la integración con Planner](#límites-de-la-integración-con-planner).

**Formas.**

- `/sl-planner` sin argumento es el flujo de sincronización. Paso 1, comprueba la rama (la de integración, nunca `card/...`) y que el árbol de trabajo esté limpio. Paso 2, la vista previa local, que NO abre ninguna conexión: `planner` imprime `Rama de integracion:`, `Plan:` (el id del plan y el del bucket, o `sin configurar`), `Mapa:`, `Credenciales de Planner:` (`definidas` o `ausentes o con forma no valida`, sin decir cuál ni repetir el valor), `Sesion de Planner: sin sesion verificada` (con la fuente por defecto, código de dispositivo; la sesión sólo se comprueba al leer o escribir; con la fuente `azcli` esa línea no sale y sí `Fuente del token de Planner: azcli (Azure CLI)`), las filas que se enviarían (cada una con el prefijo `| `, las mismas de `backlog preview`) y, sólo si está todo listo (plan configurado, credenciales definidas, vista previa sin recortar y notas de release que pasan la misma comprobación que `board`), `Huella de la lectura: <12 hex>` (dominio `planner-read`: proyecto, `planner.json`, los dos ids y las filas con sus notas; nunca credenciales ni mapa). Si no hay huella, una línea fija que empieza por `Sin huella de lectura:` dice por qué y la skill se detiene. Paso 3, UNA pregunta antes de leer (`No leer el plan` primero, ninguna opción recomendada) que muestra los ids del plan y del bucket y pide comprobar en Planner que son los tuyos. Paso 4, sólo con la respuesta afirmativa, `planner read --confirm <huella>`: recalcula la huella (si difiere, sale 1 SIN abrir ninguna conexión), renueva la sesión de Microsoft UNA vez con la fuente por defecto (código de dispositivo; con `azcli` pide el token a `az` una vez) (un solo cliente por invocación), lee el nombre del plan y del bucket y las tareas del bucket (sólo GET, nunca guarda nada) e imprime `Tareas en el bucket: N (no se sincronizan tareas nuevas desde 200)`, el `Resumen:` en español llano, los `Problema:` y los `Aviso:`, `Emparejada sin guardar: <clave>`, `sin cambios` o, por cada escritura, `Escritura: <clave> (crear|actualizar) <huella>` con sus líneas `| ` y `Fin de la lectura: N escrituras`. Los nombres del plan y del bucket salen en líneas `| Nombre del plan (dato de Planner): ...` y `| Nombre del bucket (dato de Planner): ...`, escapados y como dato de un tercero: un nombre no prueba la identidad (un plan hostil puede llamarse igual), cuentan los ids que comprobaste. Paso 5, UNA pregunta por cada escritura (`No escribir` primero, ninguna recomendada); paso 6, sólo con la respuesta afirmativa, `planner write <clave> --confirm <huella-de-la-escritura>` y, si el mapa cambió, un commit `product: planner map <clave>`; paso 7, relectura y la siguiente escritura, cada una con su propia pregunta; paso 8, resumen. Si la lectura dice `sin cambios`, no pregunta nada más.
- `/sl-planner init PLAN BUCKET` guarda el id del plan y el del bucket de destino (28 caracteres cada uno: letras, cifras, `_` o `-`) en `docs/product/planner.json` (`{"schema": 1, "plan": "<id>", "bucket": "<id>"}`). Va en dos pasos con huella (dominio `planner-init`), sin red, tras la pregunta `No guardar el plan` primero (ninguna recomendada), y hace el commit `product: planner init`. Sólo da de alta un plan nuevo: si `planner.json` ya existe se niega; cambiar de plan es manual. Los ids de Planner pueden llevar mayúsculas: el lanzador las acepta sólo en esas dos posiciones de `init` (el resto de sus argumentos sigue en `a-z`, `0-9`, `_`, `/` y `-`). Un id puede empezar por un solo `-` (los ids reales de Graph a veces lo hacen); uno que empieza por `--` se rechaza (ver «Límites de la integración con Planner»).
- `/sl-planner login` inicia sesión con Microsoft Graph por el flujo de código de dispositivo, en dos pasos con una pregunta del usuario entre ellos y sin huella. Paso 1, `planner login`: imprime `Alcance:`, `Codigo de usuario:`, `Enlace de verificacion:` (de una lista cerrada de URL de Microsoft) y una nota fija; el usuario abre el enlace en el navegador, escribe el código e inicia sesión con su cuenta de Microsoft. Pregunta (`No seguir` primero, `Ya la complete` segunda, ninguna recomendada). Paso 2, sólo con la respuesta afirmativa, `planner login poll`: sondea hasta 300 s y guarda sólo el refresh token. Ante un fallo transitorio (tiempo agotado, corte de red, 5xx) la skill hace UNA pregunta más (`No seguir` primero, `Repetir el sondeo`) y repite el sondeo una sola vez, sólo con el sí; ante cualquier otro, remite a `/sl-planner login`, que pide un código nuevo y descarta el pendiente. Antes de aprobar el código en la página de Microsoft, comprueba el nombre de la aplicación registrada y que el permiso pedido sea sólo `Tasks.ReadWrite` y `offline_access`; SyncLayer nunca pide introducir un código que no venga de ese mismo `/sl-planner login`.
- `planner logout` borra la copia local de los tokens (la caché cifrada de este equipo; no revoca la sesión en Microsoft). Es de un paso y sin huella. La skill lo NOMBRA pero nunca lo ejecuta: lo escribe el usuario en su propia consola, como `python -I -B "$HOME/.claude/synclayer/launcher.py" planner logout`.

**Cómo conectar Planner.** Sin verificar contra un Microsoft real (ver los límites); los pasos de Microsoft Entra siguen su documentación y pueden cambiar.

1. Registra en Microsoft Entra una aplicación propia de cliente público con el permiso delegado de Microsoft Graph `Tasks.ReadWrite` y el ámbito `offline_access`, y permite el flujo de código de dispositivo. Crea o elige un plan y un bucket de Planner dedicados a esto (un plan básico; los planes premium no están en la API).
2. Define las dos variables de entorno en la consola desde la que vas a abrir Claude Code, antes de abrirlo, y sólo ahí: `SYNCLAYER_PLANNER_TENANT` (el id del inquilino) y `SYNCLAYER_PLANNER_CLIENT_ID` (el id de la aplicación). Los dos son GUID (en PowerShell, `$env:SYNCLAYER_PLANNER_TENANT = '<guid>'` y `$env:SYNCLAYER_PLANNER_CLIENT_ID = '<guid>'`, con tus valores); nunca los escribas en un archivo del repositorio ni los pegues en el chat. El lanzador las pasa al proceso de `sl_cli` (junto con `LOCALAPPDATA`, que ya recibe cualquier subcomando) sólo cuando el subcomando es `planner`. Otra forma que un GUID da `ausentes o con forma no valida` sin repetir el valor.
3. Inicia sesión con `/sl-planner login`. La caché del refresh token vive cifrada con DPAPI de tu usuario de Windows en `%LOCALAPPDATA%\SyncLayer\planner\` (fuera del repositorio y de `~/.claude`) y sólo existe en Windows: en otros sistemas falla cerrado.
4. Da de alta el destino con `/sl-planner init <id-del-plan> <id-del-bucket>` (los ids los sacas de Planner; cómo, no está verificado).
5. Corre `/sl-planner`, revisa la vista previa y contesta las preguntas.

**Fuente opcional: Azure CLI (sprint s7, tarjetas c38 a c44).** Por defecto el token sale del flujo de código de dispositivo de los pasos de arriba: sin la variable de abajo, nada cambia, y ese flujo es la fuente por defecto. Quien ya tiene sesión de Azure CLI (o cuyo inquilino bloquea el código de dispositivo) puede elegir Azure CLI como fuente del token. Sin verificar contra un Azure CLI, un Graph ni un Claude Code reales (ver los límites); la nota de decisión con la revisión de seguridad es [`docs/decisiones/2026-12-29-fuente-azure-cli-planner.md`](docs/decisiones/2026-12-29-fuente-azure-cli-planner.md).

- **Cómo se elige.** Sólo con la variable de entorno `SYNCLAYER_PLANNER_TOKEN_SOURCE=azcli`, definida en la consola desde la que abres Claude Code, antes de abrirlo (en PowerShell, `$env:SYNCLAYER_PLANNER_TOKEN_SOURCE = 'azcli'`). Sólo el valor exacto `azcli` elige la fuente; con la variable ausente se usa el código de dispositivo; vacía o con cualquier otro valor falla cerrado, sin repetir el valor y sin caer a otra fuente. La fuente nunca se elige desde un archivo del repositorio. Con `azcli` se exige `SYNCLAYER_PLANNER_TENANT` (un GUID) y NO el id de cliente. Para volver al código de dispositivo, quita la variable antes de abrir Claude Code.
- **Cómo funciona.** SyncLayer pide el token a `az account get-access-token` UNA vez por invocación y sólo dentro de `planner read` (tras comparar su huella) y de `planner write`; nunca en la vista previa ni con una huella distinta en `read`. El token vive sólo en memoria (no pasa por la caché cifrada ni por el disco). `az` se resuelve a una ruta absoluta fuera de la carpeta actual, del proyecto y del clon, y se lanza sin shell propio, con entorno mínimo; el lanzador entrega al hijo el PATH del usuario por un canal propio, sólo con `planner` y la fuente `azcli` (no es una variable que definas tú). Antes de entregar el token se comprueba que el inquilino de la sesión y el claim `tid` sean el de `SYNCLAYER_PLANNER_TENANT`. La huella de la escritura incluye la fuente: una huella mostrada con una fuente no vale con la otra. Todo fallo da un mensaje fijo, sin eco de la salida de `az`.
- **La sesión de Azure CLI es tuya.** La inicias tú en una consola propia, fuera de Claude Code. SyncLayer no ejecuta `az login`, no instala Azure CLI, no abre el flujo de código de dispositivo como respaldo, no reintenta y nunca pide pegar tokens ni códigos en el chat. Con la fuente `azcli`, `planner login` y `planner login poll` se niegan. Sin sesión, el mensaje es fijo y no nombra ninguna orden de `az`.
- **Aviso fijo.** La vista previa, `read` y `write` imprimen `Fuente del token de Planner: azcli (Azure CLI)` y el aviso de que el token de Azure CLI puede tener un alcance de permisos mayor que `Tasks.ReadWrite`.

**Ámbito y credenciales.** Con la fuente por defecto (código de dispositivo), el ámbito delegado es `Tasks.ReadWrite` más `offline_access` (con la fuente `azcli` el alcance lo decide el token de Azure CLI: ver arriba). `offline_access` es el ámbito de OpenID Connect que hace que Microsoft devuelva un refresh token; sin él no habría sesión renovable. La tarjeta y el requisito dicen «y ningún otro»: si el propietario lee eso como que incluye o excluye `offline_access` es una interpretación ABIERTA (ver la nota de decisión). Las credenciales de Planner (el inquilino, el id de cliente y la sesión) nunca se guardan en el repositorio, nunca se piden en el chat y la skill nunca lee ni imprime una variable de entorno. El token de acceso vive sólo en memoria y se canjea una vez por invocación.

**Lo que se versiona.** `docs/product/planner.json` (`{"schema": 1, "plan": "<id>", "bucket": "<id>"}`) y `docs/product/planner-map.json` (`{"schema": 1, "cards": {"cNN": "<id de la tarea de Planner>"}}`) son archivos del repositorio: llevan ids de plan, de bucket y de tarea de Planner (28 caracteres), nunca credenciales. Sólo la rama de integración los escribe, siempre por el lanzador y nunca con las herramientas de archivo de la skill.

**Qué se envía.** El bucket es la lista y la tarea es la tarjeta. Por cada tarjeta, el título como `[cNN] <título>` (recortado a 255 unidades UTF-16), el avance como `percentComplete` (`Backlog` y `To Do` 0, `In Progress` 50, `Done` 100, `Cancelled` 100) y, en la descripción de la tarea, el mismo bloque que en Trello: la primera línea es el marcador `synclayer-card: cNN`, y siguen el estado, los puntos, los tokens, la release y, con notas listas, las notas de esa release tal cual. Nunca se envían la ruta, el cuerpo, los criterios ni el requisito de la tarjeta. La sincronización es idempotente: repetirla sin cambios no crea ni duplica nada y dice `sin cambios`; una tarea creada y perdida por un corte se empareja por su prefijo `[cNN]` en la lectura siguiente. Actualizar sólo toca el título, el avance y la descripción, y sólo lo que cambió: nunca asignados, fechas, prioridad ni el orden.

**Preguntas y confirmaciones.** Una pregunta antes de leer (la respuesta cubre las lecturas de esa invocación: la primera y las relecturas tras cada escritura) y UNA por cada escritura, con la opción de no hacerlo primera y ninguna recomendada. `No escribir`, una respuesta libre o la falta de `AskUserQuestion` terminan la invocación sin más órdenes: ninguna respuesta vale para más de una escritura. No hay lote ni modo automático, y el modo automático del sprint nunca vale como respuesta. La huella no es una confirmación del usuario: que `--confirm` espere la respuesta es texto de la skill y la barrera real es el permiso de la herramienta (ver «Límites de la integración con Planner»). Una invocación de `sl_cli` hace como mucho UNA escritura en Planner.

**Qué imprime `planner write`.** Imprime `Resultado: creada|actualizada` y, si el mapa cambió (también cuando algo falló después), `Guardado: docs/product/planner-map.json`; en ese caso la skill hace el commit del mapa. Una huella que no es la de la escritura de hoy sale 1 sin escribir (`la escritura cambio desde la lectura`), pero, a diferencia de `read`, `write` ABRE conexión antes de compararla: renueva la sesión y hace los GET para saber qué escritura toca hoy. La huella de la escritura ata el plan, el bucket, la operación, la clave, el id, la carga exacta, los ETag leídos y los emparejados: si alguien cambia la tarea entre la lectura y la escritura, la huella cambia. El id de la tarea se guarda en el mapa ANTES de escribir los detalles (la descripción). Si la escritura falla a medias, el mensaje fijo lo dice: «la tarea se creó en Planner pero sin descripción» o «la tarea se actualizó en Planner sólo en parte (el título y el avance, no la descripción)»; en los dos casos el usuario vuelve a leer y actualiza esa clave. Un 401, un 409 o un 412 de Microsoft fallan cerrados: sin reintento, con un mensaje fijo propio, y el cliente queda detenido (ninguna escritura más con esa invocación); sólo un 429 se reintenta (hasta 3 veces). Un POST de resultado desconocido nunca se repite: la lectura siguiente empareja por prefijo.

**Resumen en llano.** Como en `board`, `planner read` y `planner write` imprimen un bloque `Resumen:` en español llano (líneas con el prefijo `- `) con sólo claves `cNN`, nombres de campos y motivos de una tabla cerrada; la skill muestra al usuario sólo el `Resumen:`, las líneas `| ` y los avisos fijos, y no las huellas ni las líneas técnicas salvo cuando algo falla.

## Límites de la integración con Planner

Lo que la integración (ver [Integración con Planner](#integración-con-planner)) no hace, lo que no se comprobó y los riesgos que se aceptan. Lo marcado «sin verificar» no se comprobó en una máquina real y no debe leerse como probado. Ninguna prueba automatizada de la suite corre contra un Microsoft real: todas usan un servicio simulado (`FakePlanner`) y transportes y relojes inyectados.

- **Microsoft Graph real, sin verificar.** Todo lo que el cliente supone de Graph está sin verificar: el ETag como `@odata.etag` en el cuerpo (no se lee la cabecera `ETag`), la forma de `nextLink`, el 204 de un PATCH, que `Prefer: return=representation` lo respeten el POST y el PATCH, el alfabeto y la longitud de los ids (28 caracteres `[A-Za-z0-9_-]` es un supuesto), que un 404 sea una tarea borrada, que Graph devuelva CRLF en las descripciones (se normaliza a LF antes de comparar), los topes de título y de descripción y los códigos de límite de plan. El flujo de código de dispositivo, las URL de verificación de la lista cerrada, la longitud y el alfabeto de los tokens, los códigos de error de Microsoft y que un inquilino o un Acceso Condicional no bloqueen el flujo tampoco se verificaron.
- **La prueba real quedó a medias.** El script `tools/planner_live_check.py` y la guía `docs/verificacion-planner-real.md` existen (tarjeta c36). Hubo una corrida real el 2026-12-28 con el S6 anterior (S1 a S5 PASS, S6 FAIL por premisa falsa); el S6 nuevo no se ha vuelto a correr; el registro de la guía sigue vacío y lo no anotado sigue sin verificar. Hasta que el propietario anote el registro, nada de lo anterior es un hecho comprobado.
- **El ETag no detiene cualquier cambio ajeno.** Si otra persona cambia OTRO campo entre la lectura y el PATCH, Planner acepta la escritura sin avisar (409 sólo si el mismo campo cambió y el valor escrito difiere); la comprobación contra cambios ajenos es parcial.
- **Planner no distingue una tarea hecha de una cancelada.** `Done` y `Cancelled` valen ambos `percentComplete` 100. El estado exacto sólo está en la línea `estado:` de la descripción.
- **Topes del servicio y del diseño.** Un plan admite hasta 3000 tareas activas (límite del servicio; el código lo trata como `plan_full`). Hay UN solo bucket: no se crean planes, grupos ni buckets, no se archiva ni se borra nada. Desde 200 tareas en el bucket (o más de 20 páginas) no se sincronizan tareas nuevas: falla cerrado (`bucket_suspect`) y, mientras haya claves sin entrada en el mapa, bloquea todo el plan. Las tareas `Done` y las canceladas siguen en el bucket y nada se archiva solo.
- **Tareas de otras personas.** Una tarea del bucket sin entrada en el mapa sólo se empareja si su descripción está vacía o trae el marcador de la MISMA clave; una con descripción propia y sin marcador es ajena y se ignora. Si esa tarea ajena lleva el prefijo `[cNN]` de una clave sin entrada en el mapa, la clave se crea aparte y quedan dos tareas con ese prefijo (duplicado). Un miembro con escritura en el plan puede plantar tareas con prefijo para bloquear el lote (`ambiguous_match`, `key_mismatch`) o llenar el bucket hasta 200; no se guarda nada sin una escritura confirmada con huella, pero el bloqueo es posible. Una tarea del mapa que ya no está (404) bloquea el lote (`missing_task`) y no se recrea; para ella no hay todavía una forma de producto que quite la entrada del mapa: se edita a mano `docs/product/planner-map.json`.
- **Planes de otra persona y la huella.** El id del plan y del bucket salen de `docs/product/planner.json`, un archivo versionado que puede venir de un tercero; con una cuenta con escritura en un plan que no es tuyo, tus tarjetas y notas se publicarían allí. La pregunta de lectura muestra los ids y pide comprobarlos. El nombre del plan y del bucket es un dato de Planner: no prueba la identidad. La huella no es una confirmación del usuario (H1): el modelo podría encadenar `planner` y `planner read --confirm`; la barrera real es el texto de la skill y el permiso de la herramienta, y la regla `permissions.ask` sobre `*--confirm*` (ver «Límites de los comandos») cubre también `planner`, sin verificar (G1).
- **Formas de un paso sin huella.** `login`, `login poll` y `logout` no llevan huella ni `--confirm`: la pregunta de la skill entre los dos pasos del inicio de sesión es la barrera, y `planner login` abre red sin una lectura confirmada (cada `login` pisa el pendiente). Reglas `permissions.ask` OPCIONALES, una heurística que se esquiva (por ejemplo, armando la orden por partes) y de efecto sin verificar (G1): `Bash(*launcher.py* planner *)` y `PowerShell(*launcher.py* planner *)`; y, para que el modelo no ejecute el script de la prueba real, `Bash(*planner_live_check*)` y `PowerShell(*planner_live_check*)`.
- **El código de usuario y el enlace pasan por el contexto del modelo.** Es una consecuencia aceptada del inicio de sesión por la skill (decisión del propietario, P3): el modelo ejecuta `login`, y el código de usuario y la URL de verificación salen en su contexto. Los tokens y el código de dispositivo nunca se imprimen ni se devuelven. Un tercero que obtuviera el código podría aprobarlo con su cuenta; no se comprueba qué cuenta aprobó ni a qué inquilino pertenece el refresh token guardado (no se pide `openid` ni se muestra la identidad tras el login: exigiría `/me` y un ámbito más).
- **La caché cifrada sólo existe en Windows y no protege de tu propio usuario.** DPAPI de ámbito de usuario con una entropía fija y pública NO protege frente a otros procesos del mismo usuario, la herramienta de shell del modelo incluida. Mitigaciones, no controles: Acceso Condicional con frecuencia de inicio de sesión corta, revocar las sesiones ante sospecha, y definir las variables sólo en la consola de la sesión. Fuera de Windows no hay caché y todo camino falla cerrado. Una CA de inspección TLS corporativa vería los tokens. El modo de archivo 0600 no tiene efecto en Windows (la ACL se hereda de la carpeta). Un punto de reanálisis en la cadena de la caché da un error permanente y ahí no se puede iniciar sesión.
- **Fuente de Azure CLI (opcional), sin verificar.** Que el token de Azure CLI permita leer y escribir tareas de Planner NO está verificado: el uso real con Planner está sin verificar, y un 403 es posible si el token no trae permisos de tareas. Sin verificar tampoco: la forma real de la salida de `az` (`accessToken`, `expires_on`, `tenant`, el claim `tid`, que es obligatorio: sin él la fuente falla cerrada), los mensajes de «sin sesión» según versión e idioma de `az` (uno no reconocido da el mensaje general, que no afirma la causa), si `az` abre un prompt o un navegador con la entrada cerrada, Graph real, Claude Code real y la rama POSIX. Límites aceptados: (a) el alcance del token puede ser mayor que `Tasks.ReadWrite` y SyncLayer no puede acotarlo (por eso hay un aviso fijo en la vista previa, `read` y `write`); (b) SyncLayer no controla la caché propia de Azure CLI, no instala Azure CLI, no inicia su sesión y no ejecuta `az login`; (c) pedir el token puede hacer que `az` abra una conexión propia (la telemetría de `az` se desactiva con una variable del entorno que SyncLayer le pasa; sin verificar); (d) la comprobación del inquilino es de coherencia, no de autenticidad: el inquilino, el `tid` y el token salen del mismo JSON de `az`, SyncLayer no verifica la firma, otra cuenta del mismo inquilino pasa y quien controle la salida de `az` controla los tres; (e) la guarda de la configuración de Claude Code del proyecto y de sus carpetas ancestras (impide que un `settings` versionado fije el PATH, el perfil, `AZURE_CONFIG_DIR` o `SYNCLAYER_PLANNER_*`) es una heurística: no ve la configuración de usuario ni la gestionada, ni hooks, ni variables que Claude Code ya cargó, y que Claude Code aplique el bloque `env` de un `settings` versionado está sin verificar; (f) `planner write` lanza `az` y hace los GET antes de comparar su huella, y la huella no es una confirmación del usuario: la barrera es la pregunta de la skill; (g) otros procesos del mismo usuario, la herramienta de shell del modelo incluida, pueden pedir el token a `az` directamente; (h) entre comprobar y usar hay ventanas (resolución de `az`, `settings`, asignación al Job Object), un perfil en una ruta UNC se acepta, `AZURE_CONFIG_DIR` y los proxies (`HTTPS_PROXY` y similares) no se pasan a `az`, así que con ellos `az` puede no obtener token, y el token queda en objetos inmutables de Python hasta que lo recoja el recolector. Reglas `permissions.ask` OPCIONALES, una heurística que se esquiva y de efecto sin verificar (G1): `Bash(*az login*)` y `PowerShell(*az login*)`, `Bash(*get-access-token*)` y `PowerShell(*get-access-token*)`. Las skills, reglas y guías nuevas sólo llegan a `~/.claude` al reinstalar con `install.ps1`. OJO: un lanzador instalado anterior a esta fuente ya acepta `planner`, pero su lista de variables sólo trae el inquilino y el id de cliente, así que DESCARTA EN SILENCIO `SYNCLAYER_PLANNER_TOKEN_SOURCE` y `sl_cli` usa la fuente de código de dispositivo sin avisar (su caché puede ser de otra cuenta). Sin reinstalar, la variable no llega; la señal es que NO aparece la línea `Fuente del token de Planner: azcli (Azure CLI)`: si no sale, no sigas. La prueba real de esta fuente está en `docs/verificacion-planner-real.md` (sección «Fuente de Azure CLI»), con su registro vacío.
- **Títulos y notas se publican tal cual.** Los títulos y las notas de la release se envían sin cambios (menciones, referencias, enlaces, imágenes, HTML, rutas, posibles secretos) y los ve cualquiera que vea el plan. La skill lo avisa en la pregunta. Si la vista previa se recorta (tope de 24000 caracteres) o las notas no pasan la comprobación de `release notes`, no hay huella de lectura y nada se envía.
- **Nombres con caracteres parecidos.** El nombre del plan y del bucket salen escapados (controles, bidi, ancho cero, espacios Zs distintos de U+0020 y marcas apiladas se muestran como `<U+XXXX>`), pero NO se marcan los blancos de las categorías Lo o So (por ejemplo U+3164 o U+2800), las marcas Mc ni los caracteres confundibles: la defensa real es comprobar los ids en Planner.
- **Mapa y escritura.** La escritura de `planner-map.json` es atómica en Windows y sólo la hace la función del lanzador que lo guarda; una escritura confirmada también guarda emparejados por prefijo de otras claves (posiblemente plantados por otra persona del plan: la skill lo dice en la pregunta). Un Ctrl+C durante `write` puede dejar una escritura a medias: `sl_cli` imprime `Guardado:` si el mapa cambió, pero el lanzador no avisa del corte. Un `partial` falso no prueba que no se escribió nada ante un fallo posterior al envío de un PATCH: se relee antes de reintentar. El mapa modificado sin commit lo versiona el usuario (SyncLayer no toca el control de versiones).
- **Argumentos del lanzador.** Un id de Planner puede empezar por un solo `-` (los ids reales de Graph a veces lo hacen): el lanzador lo acepta en las dos posiciones de `init` (con `init` en el índice 1, `args_valid` exige los dos ids en las posiciones 2 y 3 y sólo después opciones: `--show-paths` y `--confirm H`, y también deja pasar `--global` e `--inherit`, que el parser de `sl_cli` rechaza con exit 2 sin leer nada) y lanza `sl_cli` con todas las opciones antes de `init` y el terminador `--` justo antes de PLAN y BUCKET (`planner [opciones] init -- PLAN BUCKET`), así que `argparse` nunca lo lee como una opción; límite declarado: un id con `--` inicial se rechaza; no se ha visto ninguno, pero no está descartado. Si se usa `sl_cli` directo, sin el lanzador, un id con `-` inicial exige escribir el `--` a mano (sin él sale exit 2). `planner init PLAN BUCKET --confirm H` tiene 6 elementos y por eso `init` tiene su propio tope (`INIT_MAX_ARGS` = 6, `MAX_ARGS` = 5 para lo demás); con `--show-paths` serían 7 y se rechaza, igual que `planner write cNN --confirm H --show-paths` (6 elementos), con exit 2. La skill nunca añade `--show-paths`.
- **Red y plazos.** HTTPS con verificación de certificado contra hosts fijos (el de inicio de sesión de Microsoft y `graph.microsoft.com`), sin proxy ni redirecciones; tope de 15 s por operación, 30 s por petición y 300 s por invocación; con N tareas mapeadas el cliente hace N peticiones de detalles y `INVOCATION_DEADLINE` puede agotarse (falla cerrado). La resolución DNS, el handshake y las cabeceras gota a gota sólo los limita el plazo por operación (red de seguridad: el plazo del lanzador). Dos invocaciones simultáneas no tienen candado entre sí.
- **Instalación.** Las skills nuevas, las reglas y la guía sólo llegan a `~/.claude` al reinstalar con `install.ps1`, y el lanzador instalado rechaza las formas de `planner` hasta entonces.
- **Pruebas.** Son pruebas de comportamiento contra un servicio simulado (`FakePlanner`), no de Microsoft real, y pruebas de presencia de frases para la skill, que no prueban cómo se comporta el modelo y no impiden añadir texto que las contradiga (G1, sin verificar).
- Sin verificar: Microsoft y Graph reales, el efecto de `/sl-planner` en un Claude Code real (G1: formato de la skill, `AskUserQuestion`, el permiso de la herramienta de shell), la rama POSIX y PowerShell 7 (pwsh no está instalado).

## Dashboard del proyecto

Una página estática de sólo lectura con el estado del producto: avisos, sprint, y las tarjetas en cuatro grupos (en curso, hecho, por hacer y planificado). La genera `/sl-sprint dashboard` (`sl_cli sprint dashboard`, forma de un subcomando existente: sin subcomando ni skill nuevos). Es una página HTML sin scripts, estilos ni enlaces y sin recursos externos; los títulos y demás textos de las tarjetas salen escapados.

**Generarla y refrescarla.** Escribe `/sl-sprint dashboard` desde la raíz del proyecto y abre a mano `.synclayer/dashboard.html` en el navegador. Es de un paso: sin huella, sin pregunta y sin git. **La página no se actualiza sola**: `move`, `next`, `start` y `close` no la regeneran; tras cambiar el estado de una tarjeta, vuelve a escribir el comando. Refleja el árbol de trabajo de la rama actual, no la rama de integración.

**Qué escribe y qué no.** Escribe una sola ruta, `.synclayer/dashboard.html`, dentro de la carpeta que git ignora. Nunca escribe `docs/product`, `product.json` ni tarjetas, y no abre red ni lanza procesos. Sólo escribe si `.synclayer/.gitignore` es exactamente el byte `*` y un salto de línea; si falta o es distinto, sale con código 1, imprime un mensaje fijo y no escribe ni crea nada (ni la carpeta `.synclayer` ni su `.gitignore`). Créalo a mano con `*` y un salto de línea (`/sl-clear` también lo crea, pero además escribe un traspaso y lleva al flujo de `/clear`). El proyecto sale de la carpeta actual del shell: si no es la raíz del proyecto (por ejemplo, una subcarpeta) sale con código 1 sin escribir; si el shell está en la raíz de OTRO proyecto cuyo `.synclayer/.gitignore` es exacto, la página se escribe allí (y, por la regla de abajo, reemplaza una ajena).

**Salida.** La consola imprime sólo líneas fijas: `Alcance:`, `Gitignore de .synclayer:`, `Escrito: .synclayer/dashboard.html` (siempre relativa; `--show-paths` no cambia nada), `Estado del producto:`, `Generado:` (hora UTC) y `Nota:`. Nunca un título, una clave de tarjeta ni otro dato del producto. Con `product.json` ausente o inválido sale con código 0: la página se escribe igual, muestra el estado como inválido y la consola lo dice.

**Límites y no verificado.** Lo marcado «sin verificar» no se comprobó en una máquina real.

- **Una `dashboard.html` ajena se reemplaza.** Si en `.synclayer` ya existe un archivo con ese nombre que no lo escribió SyncLayer, se reemplaza sin copia y sin mirar su contenido (decisión del propietario). No se toca un enlace, una carpeta ni un archivo con más de un enlace duro.
- **`exacto` no prueba que la página no esté versionada.** Un repositorio ajeno que versionó `.synclayer/dashboard.html` con `git add -f` haría que se pise un archivo versionado y el árbol quede sucio. POSIBLE, no comprobado contra un clon real.
- **Ventana residual.** Entre la última comprobación y el reemplazo un cambio puede colarse (igual que `release notes`); un Ctrl+C en un instante exacto puede dejar un temporal huérfano en `.synclayer`.
- **Datos sin verificar.** La página muestra datos del repositorio, posiblemente de un tercero; `measured_tokens` puede estar desfasado respecto de las transcripciones.
- **Sin huella ni regla `ask`.** Es una forma de un paso: el modelo podría ejecutarla por el lanzador sin que la pidas. El impacto está acotado a un archivo ignorado y regenerable.
- **Instalación.** Las skills de sprint regeneradas sólo llegan a `~/.claude/skills/` al reinstalar con `install.ps1`; el lanzador instalado ejecuta el `sl_cli` del clon.
- **Pruebas.** Son de comportamiento (hook de eventos del intérprete, git real en un repositorio temporal) y, para la skill, de presencia de frases: no son un control.
- Sin verificar: cómo dibuja la página un navegador real (CSP en `<meta>` desde `file://`, `<bdi>`, lector de pantalla), el modelo real siguiendo la skill (G1), la rama POSIX, PowerShell 7 (pwsh no está instalado) y la suite completa.

## Pruebas

```
python -B -m unittest discover -s tests
```

Recuento: el medido sobre la suite completa en el cierre de la Fase 10 (2026-12-07, sobre el HEAD c95771d, 112 min 34 s, con la salida a la vista) es de 3475 pruebas, 492 saltadas, OK, sin errores ni fallos; el del cierre de la Fase 9 (3379 pruebas, 491 saltadas) quedó superado porque la Fase 10 sumó `tests/test_sl_clear.py` y `tests/test_phase10_docs.py` y cambió las expectativas de conteo de otras pruebas (29 archivos gestionados, árbol de 31, dieciséis skills). La ronda de correcciones posterior a esa corrida (vista previa tras el segundo pase y `lstat` de las carpetas del área) se verificó por módulos (682 y 487 pruebas, OK), no con otra suite completa. La Fase 11 (depuración del backlog) suma `tests/test_phase11_docs.py` (la documentación del cierre) y pruebas nuevas en `tests/test_install.py`, `tests/test_sl_clear.py`, `tests/test_sl_project.py`, `tests/test_sl_cli.py`, `tests/test_commands.py` y `tests/test_sl_launcher.py`, y ajusta `tests/test_phase10_docs.py`; el recuento de la suite completa sobre el árbol del cierre de la Fase 11 (paso C3, 2026-12-08, sobre el HEAD 091bb04, 78 min, con la salida a la vista) es de 3624 pruebas, 519 saltadas, 1 fallo y sin errores. El fallo fue un falso positivo de la prueba estática `test_install.StaleCountComments`: su regex del `27` casaba con el escape `\x27` de `install.ps1`. Ya se corrigió (`x` en el lookbehind) y se verificó por módulo (2 pruebas, OK), no con otra suite completa; el de la Fase 10 (3475 y 492) queda como historia. El recuento de la Fase 8 (3079 pruebas, 446 saltadas) ya lo había superado la Fase 9, y el de la Fase 7 lo había superado antes la Fase 8. La Fase 12 (T6 y T7) suma `tests/test_phase12_verif.py`, que vigila la guía `docs/verificacion-en-real.md`, ahora con V7 y V6 (presencia y orden de frases, no comportamiento): se verificó por módulo con `tests.test_rename` y `NoHiddenChars` (113 pruebas tras T6; 143, OK, tras T7), no con otra suite completa. El cierre de la Fase 12 suma `tests/test_phase12_docs.py` (U30, la documentación del cierre) y ajusta `tests/test_phase9_docs.py` (`PHASE12_DONE` vale 7); la suite completa sobre el árbol de ese cierre (paso C3) NO se corrió, por decisión del propietario (un intento no terminó en 2 h con otro proyecto compitiendo por CPU): la fase se verificó sólo por módulos y no hay recuento de la suite completa de la Fase 12 hasta que exista una suite completa verde. La Fase 13A, T14, suma `tests/test_sprint_git.py` (16 pruebas con git real en un repositorio temporal aislado; se salta sin git) y la clase A23 de `tests/test_commands.py`: se verificó por módulos (`test_commands`, `test_manifest`, `test_rename` y `NoHiddenChars`, 287 OK; `test_sprint_git`, 16 OK), no con una suite completa. La Fase 13A, T17, suma `tests/test_phase13a_docs.py` (A27, la documentación del flujo de producto: presencia de frases en «Flujo de producto», «Límites del flujo de producto», «Comandos», «Estructura», «Instalación» y «Pruebas», con muestras sintéticas y mutantes ejecutados), vacía `PRODUCT_SUBCOMMANDS` de `tests/test_phase8_readme.py` (la tabla de «Comandos» ya lleva `prd`, `backlog` y `sprint`) y ajusta `tests/test_phase9_docs.py` (`PHASE13A_DONE` vale 17), `tests/test_phase10_docs.py` y `tests/test_phase12_docs.py`: se verifica por módulos, no con una suite completa; el cierre de la Fase 13A (2026-12-15) sí corrió la suite completa, por módulos y en serie y no en un solo proceso (los intentos previos cortaron por tiempo a los 150 y 90 min): 4082 pruebas OK en 44 módulos, con `tests.test_install` en 10 tandas de 50 más 30 estáticas, sin fallos ni errores, y `PHASE13A_DONE` vale 18. La Fase 13B (release) suma `tests/test_sl_release.py` (`sl_cli release`), `tests/test_release_git.py` (las órdenes de git de las skills de release contra git real y dos remotos locales temporales; `gh` nunca se ejecuta; se salta sin git), en T10, `tests/test_phase13b_docs.py` (B11, la documentación de «Release», «Límites del release», «Comandos», «Estructura» y «Pruebas»: presencia de frases, con muestras sintéticas y mutantes ejecutados) y, en T11, `tests/test_phase13b_verif.py` (B12, la sección V8 de la guía `docs/verificacion-en-real.md`: presencia y orden de frases, con mutantes ejecutados). T10 retira el andamio `RELEASE_PENDING` de `tests/test_phase8_readme.py` y de `tests/test_phase13a_docs.py` y ajusta sus conteos y los de `tests/test_phase10_docs.py` a doce comandos, veinticuatro skills y once subcomandos: el cierre de la 13B (2026-12-18) corrió la suite completa por módulos y en serie sobre el HEAD 3b7212a: 4370 pruebas en 48 módulos, 4369 OK y 1 fallo (el conteo literal de `_capped(` de `tests/test_sl_backlog.py`, ya corregido); las correcciones posteriores se reverificaron por módulos y no hubo re-corrida completa. La tarjeta c05 del sprint s1 (integración con el tablero) suma `tests/test_sl_board_cmd.py` (`sl_cli board` con transporte simulado, sin red), `tests/test_sl_board_engine.py` (el motor de `sl_trello` con servicio simulado), `tests/test_board_git.py` (las siete órdenes de `BOARD_ALLOWED` contra git real, sin red; se salta sin git), la clase `C05Board` de `tests/test_commands.py`, `BoardEnvironment` y `Case41InstalledEndToEnd` de `tests/test_sl_launcher.py` y la clase `BoardFile` de `tests/test_sl_boardmap.py`, y cambia los conteos de otras pruebas a 39 archivos gestionados, árbol de 41 y veintiséis skills: se verifica por módulos, no con una suite completa, y ninguna prueba abre una conexión real a Trello. La tarjeta c20 suma `tests/test_c20_docs.py` (la documentación de `sprint dashboard`: presencia de frases, con muestras sintéticas y mutantes ejecutados). T10a suma `tests/test_c05_docs.py` (la documentación de la tarjeta: presencia de frases, con muestras sintéticas y mutantes ejecutados), retira el andamio `BOARD_PENDING` y ajusta los conteos de las pruebas de documentación vecinas a trece comandos, doce subcomandos y veintiséis skills. La rama `fix/hallazgos-trello` (hallazgos de la prueba real de Trello) suma pruebas en `tests/test_sl_trello.py` (`EngineDuplicateMarker`, `EngineErrorKey`, `EngineProbe` y `ProbeMutation`), `tests/test_sl_boardmap.py`, `tests/test_sl_board_cmd.py` (`T5Messages`, `T6Unmap`), `tests/test_board_git.py` (la séptima línea de `BOARD_ALLOWED`) y `tests/test_commands.py` (la skill con `unmap`, de presencia de frases): se verifica por módulos, no con una suite completa, y ninguna prueba abre una conexión real a Trello. La tarjeta c18 del sprint s2 (datos del Dashboard) suma `tests/test_sl_dash.py` (el módulo puro `tools/sl_dash.py`) y `tests/test_sl_dash_data.py` (el lector de `sl_cli`, tolerante y sin escribir): se verifican por módulos, no con una suite completa. La tarjeta c19 (página del Dashboard) suma `tests/test_sl_dashpage.py` (el módulo puro `tools/sl_dashpage.py`: escapado en toda posición con títulos hostiles y mutantes ejecutados, lista blanca de etiquetas, sin controles ni recursos externos, estado inválido, topes y pureza) y `C19Lookalikes` en `tests/test_sl_product.py` (el ayudante `lookalike_indexes`); `tests/test_sl_dash.py` normaliza CRLF a LF al leer `tools/sl_dash.py` (prueba de ASCII y sin CR): se verifican por módulos, no con una suite completa, y el navegador real no se probó. La tarjeta c20 (forma `sprint dashboard`) suma `tests/test_sl_dashcmd.py` (el escritor y la forma de punta a punta, con hook de eventos del intérprete y mutantes ejecutados) y `tests/test_dash_git.py` (git real en un repositorio temporal aislado; se salta sin git), y ajusta `tests/test_commands.py` (la skill de sprint, de presencia de frases), `tests/test_sl_release.py`, `tests/test_sl_cli.py`, `tests/test_sl_sprint.py` y `tests/test_sl_dashpage.py`: se verifican por módulos, no con una suite completa, y el navegador real no se probó. pwsh no está instalado (sin ningún PowerShell en el PATH se omiten también las de `powershell.exe`) y la rama POSIX del reporte de uso no corre en Windows. Las pruebas del instalador corren contra Windows PowerShell 5.1. Sólo biblioteca estándar, Python 3.12. La suite tarda entre unos 43 y 113 minutos en este equipo: no la corras en paralelo con procesos pesados (hay fallos por memoria, «paging file too small» u OutOfMemory). Las pruebas del instalador usan siempre `-Target` a una carpeta temporal, nunca `~/.claude`. Además se verificó en sesiones
reales, con los nombres de antes del renombrado: `git add` bloqueado para el agente de revisión; `Write`
sobre `src/` bloqueado y sobre `tests/` permitido para el de QA.

La tarjeta c06 (guarda de escritura de los agentes de planes y de documentación) suma `tests/test_c06_docs.py`: se verifica por módulos, no con una suite completa, y su efecto en Claude Code real está sin verificar.
La tarjeta c08 (HISTORY.md con secciones versionadas) suma `tests/history_ref.py` (qué es una sección válida de `HISTORY.md`: `## [Sin publicar]` o `## [X.Y.Z] - AAAA-MM-DD`) y `tests/test_history_sections.py` (pruebas del ayudante y de las 14 verificaciones de documentación que lo usan, con mutantes ejecutados): se verifica por módulos, no con una suite completa.
La integración con Planner (sprint s5 y s6, tarjetas c32 a c37) suma `tests/test_sl_plannermap.py` (el códec puro), `tests/test_sl_msauth.py` (la autenticación con Microsoft Graph), `tests/test_sl_planner.py` y `tests/test_sl_planner_accept.py` (el cliente y el motor, con el servicio simulado `FakePlanner`), `tests/test_sl_planner_cmd.py` y `tests/test_sl_planner_edges.py` (el subcomando `planner` y sus bordes, con mutantes ejecutados), `tests/test_c34_planner.py` (el inicio de sesión, el lanzador y la skill: presencia de frases), `tests/test_c37_docs.py` (la documentación de la tarjeta c37, con mutantes ejecutados), `tests/test_planner_live_check.py` (el script de la prueba real contra un servicio simulado y la guía) y la clase de presencia de frases de la skill en `tests/test_commands.py`; reparó además `tests.test_sl_sprint_move` (su regla de `sleep` es ahora una lista cerrada) y `tests.test_planner_live_check` (que fallaba con un checkout con fin de línea CRLF). Se verifica por módulos, no con una suite completa (no se corrió), y ninguna prueba abre una conexión real a Microsoft ni usa una credencial literal; de la prueba real hubo una corrida el 2026-12-28 con el S6 anterior (S1 a S5 PASS, S6 FAIL por premisa falsa); el S6 nuevo no se ha vuelto a correr y el registro de la guía sigue vacío.

## Mantenimiento

Resumen; la guía completa está en [`docs/agentes.md`](docs/agentes.md).

- **Cambiar el modelo:** para `atlas`, `sindri`, `anubis`, `shakespeare`, `hermes` y `heimdall`, la vía es
  el nivel de `synclayer-config.json`, que se aplica al reinstalar (ver «Niveles»). Editar a mano
  `model:` o `effort:` sale `MODIFICADO` (exit 3) y pide `-Force`. `salomon`, `hector` y `sherlock`
  no cambian con el nivel.
- **Cambiar el nombre de un agente:** la clave `aliases` de `synclayer-config.json`, que se aplica al
  reinstalar (ver «Alias»). El archivo con el nombre anterior no se borra: quítalo a mano.
- **Cambiar herramientas:** línea `tools:`. Sin ella, el agente hereda todas, incluidos
  los conectores MCP.
- **Adaptar a un proyecto:** `.claude/agents/<nombre>.md` dentro del repo del proyecto
  reemplaza al agente global del mismo nombre sólo allí.
- **Agregar un agente:** archivo nuevo en `agents/` con `name` y `description`, y una
  fila en el catálogo de `rules/agentes.md` y de `docs/agentes.md`.
- **Variables de entorno que alteran los modelos y el esfuerzo:** `CLAUDE_CODE_SUBAGENT_MODEL`,
  `CLAUDE_CODE_SUBAGENT_MODEL_FORCE`, `CLAUDE_CODE_EFFORT_LEVEL`, `ANTHROPIC_DEFAULT_*_MODEL`.
- Tras cambiar cualquiera de los 41 archivos gestionados (los nueve agentes,
  `rules/agentes.md`, `hooks/agent_guard.py`, `docs/agentes.md`, las veintiocho skills (las dieciséis skills de los ocho comandos de antes más las dos de `/sl-prd`, las dos de `/sl-backlog`, las dos de `/sl-sprint`, las dos de `/sl-release`, las dos de `/sl-board` y las dos de `/sl-planner`) y `synclayer/launcher.py`), regenera el manifiesto con
  `python -B tools/build_manifest.py` (`--check` sólo comprueba y sale con 1 si no está al
  día) y vuelve a instalar con `install.ps1`. La prueba de sincronía falla si el manifiesto
  quedó viejo.

## Licencia

Sin licencia definida todavía.

## Línea de tiempo y avance

> **Sección viva.** Resumen; el detalle (frentes por fase, línea de tiempo completa y reglas de cálculo) está en [PLAN.md](PLAN.md). Se actualiza en el mismo commit que cierra una sub-fase. Última actualización: **2026-12-18** (cierre de la Fase 13B hecho, 12 de 12 unidades (frente C 4 de 4): suite completa por módulos y en serie (4370 pruebas, 4369 OK y 1 fallo ya corregido), `hector` sin Critical ni High y `salomon` con 2 Important corregidos (solo Markdown, pruebas de documentación y la pasada de correcciones previa; sin cambio de conteos: 37 archivos gestionados, árbol de 39, veinticuatro skills), global 99 %; T11 de la Fase 13B hecha, guía de verificación en real, sección V8 (solo Markdown y pruebas de documentación; sin cambio de conteos: 37 archivos gestionados, árbol de 39, veinticuatro skills), 11 de 12 unidades, frente C 3 de 4, global 99 %; T10 de la Fase 13B hecha, documentación del release (solo Markdown y pruebas de documentación; sin cambio de conteos: 37 archivos gestionados, árbol de 39, veinticuatro skills), 10 de 12 unidades, frente C 2 de 4, global 98 %; T9 de la Fase 13B hecha, punta a punta instalada y plantillas de release con git real (solo pruebas y documentación; sin cambio de conteos: 37 archivos gestionados, árbol de 39, veinticuatro skills), 9 de 12 unidades, frente C 1 de 4, global 97 %; T8 de la Fase 13B hecha, reglas, guía y catálogo de doce comandos con la release (solo `rules/agentes.md`, `docs/agentes.md`, el manifiesto y pruebas; sin cambio de conteos), 8 de 12 unidades, frente B cerrado (5 de 5), global 97 %; T7 de la Fase 13B hecha, pregunta de release al cerrar un sprint (`/sl-sprint close` y `/synclayer-sprint close`; solo `tools/commands_src/sprint.md`, sus skills, el manifiesto y pruebas; sin cambio de conteos), 7 de 12 unidades, frente B 4 de 5, global 96 %; T6 de la Fase 13B hecha, skills `/sl-release` y `/synclayer-release` completas (pasos 8 a 11 de `cut`: push y GitHub Release, y la forma `publish`; sin cambio de conteos: 37 archivos gestionados, árbol de 39, veinticuatro skills), 6 de 12 unidades, frente B 3 de 5, global 96 %; T5 de la Fase 13B hecha, skills `/sl-release` y `/synclayer-release` (parte local: `cut` pasos 1 a 7, `init` y `remote`; 37 archivos gestionados, árbol de 39, veinticuatro skills), 5 de 12 unidades, frente B 2 de 5, global 95 %; T4 de la Fase 13B hecha, `shakespeare` con notas de release (solo `agents/shakespeare.md`, el manifiesto y pruebas; ningún archivo gestionado nuevo), 4 de 12 unidades, frente B 1 de 5, global 94 %; T3 de la Fase 13B hecha, `sl_cli release notes` (escribe `.synclayer/release-notes.md`; solo `tools/` y pruebas, ningún archivo gestionado nuevo), 3 de 12 unidades, frente A cerrado, global 94 %; T2 de la Fase 13B hecha, `sl_cli release` (estado, `init`, `cut` y `remote`; solo `tools/` y pruebas, ningún archivo gestionado nuevo), 2 de 12 unidades, global 93 %; T1 de la Fase 13B hecha, `config.remote` opcional en `tools/sl_product.py` (remoto configurable, decisión PE), 1 de 12 unidades, global 93 %; alta de la Fase 13B, release y agentes, 0 de 12 unidades, plan aprobado el 2026-12-15, rama `feat/producto-release`, global 92 %; cierre de la Fase 13A hecho, 18 de 18 unidades: suite completa corrida por módulos y en serie, 4082 pruebas OK en 44 módulos, sin fallos ni errores; la fase queda cerrada; T17 de la Fase 13A cerrada, documentación del flujo de producto (secciones «Flujo de producto» y «Límites del flujo de producto» del README, once comandos, veintidós skills y diez subcomandos en «Comandos»; solo Markdown y pruebas de documentación: siguen 35 archivos gestionados y un árbol de 37), 17 de 18 unidades; T16 de la Fase 13A cerrada, prueba de punta a punta del flujo de producto con el lanzador instalado (solo pruebas; siguen 35 archivos gestionados y un árbol de 37, con veintidós skills), 16 de 18 unidades; T15 de la Fase 13A cerrada, reglas y guía del flujo de producto (la sección «Flujo de producto» de `rules/agentes.md` y de `docs/agentes.md`, archivos gestionados y transformados; siguen 35 archivos gestionados y un árbol de 37, con veintidós skills), 15 de 18 unidades; T14 de la Fase 13A cerrada, forma `next` de `/sl-sprint` y `/synclayer-sprint` (arranca o retoma la tarjeta en `card/<ID>` y la fusiona en la rama de integración tras la respuesta del usuario; el repositorio sigue instalando 35 archivos gestionados y un árbol de 37, con veintidós skills), 14 de 18 unidades; T13 de la Fase 13A cerrada, skills `/sl-sprint` y `/synclayer-sprint` (plantilla híbrida; el repositorio instala 35 archivos gestionados y un árbol de 37, con veintidós skills), 13 de 18 unidades; T12 de la Fase 13A cerrada, skills `/sl-backlog` y `/synclayer-backlog` (plantilla híbrida; el repositorio instalaba 33 archivos gestionados y un árbol de 35, con veinte skills), 12 de 18 unidades; T11 de la Fase 13A cerrada, skills `/sl-prd` y `/synclayer-prd` (plantilla híbrida; el repositorio instalaba 31 archivos gestionados y un árbol de 33, con dieciocho skills), 11 de 18 unidades; T10 de la Fase 13A cerrada, lista permitida y generador para `prd`, `backlog` y `sprint` (lista cerrada de órdenes de git en las plantillas, sin skills nuevas todavía), 10 de 18 unidades; T9 de la Fase 13A cerrada, `atlas` ampliado con la sección «Product documents» (PRD y tarjetas nuevas, solo con encargo expreso), 9 de 18 unidades; T8 de la Fase 13A cerrada, `sl_cli sprint close` (cierre del sprint en dos pasos, con huella; registro `sprints/s<N>.md`), 8 de 18 unidades; T7 de la Fase 13A cerrada, `sl_cli sprint measure` (tokens y tiempo medidos por tarjeta con las transcripciones de subagentes; `measured_tokens` por sprint), 7 de 18 unidades; T6 de la Fase 13A cerrada, `sl_cli sprint move` y `sprint next` (mover una tarjeta y qué tarjeta toca), 6 de 18 unidades; T5 de la Fase 13A cerrada, `sl_cli sprint` (planificación: `add`, `drop`, `set` y `start` en dos pasos, con huella), 5 de 18 unidades; T4 de la Fase 13A cerrada, `sl_cli backlog` (tablero y comprobación, `admit` en lote y `cancel` en dos pasos, con huella), 4 de 18 unidades; T3 de la Fase 13A cerrada, `sl_cli prd` y `prd approve` (aprobación del PRD en dos pasos, con huella), 3 de 18 unidades; T2 de la Fase 13A cerrada, E/S de `docs/product/` en `tools/sl_product.py`, 2 de 18 unidades; T1 de la Fase 13A cerrada, módulo puro `tools/sl_product.py`, 1 de 18 unidades; alta de la Fase 13A, PRD, tarjetas, backlog y sprints, 0 de 18 unidades, rama `feat/producto-prd-sprints`; cierre de la Fase 12, backlog y verificación en real: C3, la suite completa, no se corrió por decisión del propietario, 7 de 8 unidades, en curso en la rama `feat/backlog-y-verificacion`; T7 de la Fase 12 cerrada, 7 de 8 unidades; T6 de la Fase 12 cerrada, 6 de 8 unidades; T5 de la Fase 12 cerrada, 5 de 8 unidades; T4 de la Fase 12 cerrada, 4 de 8 unidades; T3 de la Fase 12 cerrada, 3 de 8 unidades; T2 de la Fase 12 cerrada, 2 de 8 unidades; T1 de la Fase 12 cerrada, 1 de 8 unidades; alta de la Fase 12, backlog y verificación en real, 0 de 8 unidades, rama `feat/backlog-y-verificacion`; Fase 11 integrada en `main` y subida; cierre de la Fase 11, depuración del backlog, 8 de 8 unidades, rama `feat/depuracion-backlog`; T7 de la Fase 11, 7 de 8; alta de la Fase 11 el mismo día; cierre de la Fase 10, `/sl-clear`, 4 de 4 unidades, cerrada en la rama `feat/sl-clear` e integrada en `main`; Fase 9 cerrada, 5 de 5 unidades (T1 a T4 y el cierre), e integrada en `main`; Fase 8 cerrada e integrada en `main`, 14 de 14).

**El proyecto completo va en 99%:** con la fase 13B cerrada (12 de 12 unidades; el cierre es la unidad 12, frente C 4 de 4), catorce fases con el mismo peso, divisor 14: (11 × 100 + 100 × 7 ÷ 8 + 100 × 18 ÷ 18 + 100 × 12 ÷ 12) ÷ 14 = (1100 + 87,5 + 100 + 100) ÷ 14 = 1387,5 ÷ 14 = 99,11 % (99 %, 10 cuadros: 9,911 redondea a 10); fase 13B: 12 ÷ 12 = 100 % (10 cuadros); frente A: 3 ÷ 3 = 100 % (10 cuadros, cerrado); frente B: 5 ÷ 5 = 100 % (10 cuadros, cerrado); frente C: 4 ÷ 4 = 100 % (10 cuadros, cerrado). Antes, con T11 de la fase 13B hecha (11 de 12 unidades; guía de verificación en real, sección V8, frente C 3 de 4), catorce fases con el mismo peso, divisor 14: (11 × 100 + 100 × 7 ÷ 8 + 100 × 18 ÷ 18 + 100 × 11 ÷ 12) ÷ 14 = (1100 + 87,5 + 100 + 91,67) ÷ 14 = 1379,17 ÷ 14 = 98,51 % (99 %, 10 cuadros: 9,851 redondea a 10); fase 13B: 11 ÷ 12 = 91,67 % (9 cuadros: 9,17 redondea a 9); frente A: 3 ÷ 3 = 100 % (10 cuadros, cerrado); frente B: 5 ÷ 5 = 100 % (10 cuadros, cerrado); frente C: 3 ÷ 4 = 75 % (8 cuadros: 7,5 redondea a 8). Con b cerradas de la 13B, global = (1287,5 + 100 × b ÷ 12) ÷ 14. Antes, con T10 de la fase 13B hecha (10 de 12 unidades; documentación del release, frente C 2 de 4), catorce fases con el mismo peso, divisor 14: (11 × 100 + 100 × 7 ÷ 8 + 100 × 18 ÷ 18 + 100 × 10 ÷ 12) ÷ 14 = (1100 + 87,5 + 100 + 83,33) ÷ 14 = 1370,83 ÷ 14 = 97,92 % (98 %, 10 cuadros: 9,792 redondea a 10); fase 13B: 10 ÷ 12 = 83,33 % (8 cuadros: 8,33 redondea a 8); frente A: 3 ÷ 3 = 100 % (10 cuadros, cerrado); frente B: 5 ÷ 5 = 100 % (10 cuadros, cerrado); frente C: 2 ÷ 4 = 50 % (5 cuadros). Con b cerradas de la 13B, global = (1287,5 + 100 × b ÷ 12) ÷ 14. Antes, con T9 de la fase 13B hecha (9 de 12 unidades; punta a punta instalada y plantillas de release con git real, frente C 1 de 4), catorce fases con el mismo peso, divisor 14: (11 × 100 + 100 × 7 ÷ 8 + 100 × 18 ÷ 18 + 100 × 9 ÷ 12) ÷ 14 = (1100 + 87,5 + 100 + 75) ÷ 14 = 1362,5 ÷ 14 = 97,32 % (97 %, 10 cuadros: 9,732 redondea a 10); fase 13B: 9 ÷ 12 = 75 % (8 cuadros: 7,5 redondea a 8); frente A: 3 ÷ 3 = 100 % (10 cuadros, cerrado); frente B: 5 ÷ 5 = 100 % (10 cuadros, cerrado); frente C: 1 ÷ 4 = 25 % (3 cuadros: 2,5 redondea a 3). Con b cerradas de la 13B, global = (1287,5 + 100 × b ÷ 12) ÷ 14. Antes, con T8 de la fase 13B hecha (8 de 12 unidades; reglas, guía y catálogo de doce comandos con la release, frente B 5 de 5, cerrado), catorce fases con el mismo peso, divisor 14: (11 × 100 + 100 × 7 ÷ 8 + 100 × 18 ÷ 18 + 100 × 8 ÷ 12) ÷ 14 = (1100 + 87,5 + 100 + 66,67) ÷ 14 = 1354,17 ÷ 14 = 96,73 % (97 %, 10 cuadros: 9,673 redondea a 10); fase 13B: 8 ÷ 12 = 66,67 % (7 cuadros: 6,67 redondea a 7); frente A: 3 ÷ 3 = 100 % (10 cuadros, cerrado); frente B: 5 ÷ 5 = 100 % (10 cuadros, cerrado). Con b cerradas de la 13B, global = (1287,5 + 100 × b ÷ 12) ÷ 14. Antes, con T7 de la fase 13B hecha (7 de 12 unidades; pregunta de release al cerrar un sprint, frente B 4 de 5), catorce fases con el mismo peso, divisor 14: (11 × 100 + 100 × 7 ÷ 8 + 100 × 18 ÷ 18 + 100 × 7 ÷ 12) ÷ 14 = (1100 + 87,5 + 100 + 58,33) ÷ 14 = 1345,83 ÷ 14 = 96,13 % (96 %, 10 cuadros: 9,613 redondea a 10); fase 13B: 7 ÷ 12 = 58,33 % (6 cuadros: 5,83 redondea a 6); frente A: 3 ÷ 3 = 100 % (10 cuadros, cerrado); frente B: 4 ÷ 5 = 80 % (8 cuadros). Con b cerradas de la 13B, global = (1287,5 + 100 × b ÷ 12) ÷ 14. Antes, con T6 de la fase 13B hecha (6 de 12 unidades; skills `/sl-release` y `/synclayer-release` completas, pasos 8 a 11 de `cut` y `publish`, frente B 3 de 5), catorce fases con el mismo peso, divisor 14: (11 × 100 + 100 × 7 ÷ 8 + 100 × 18 ÷ 18 + 100 × 6 ÷ 12) ÷ 14 = (1100 + 87,5 + 100 + 50) ÷ 14 = 1337,5 ÷ 14 = 95,54 % (96 %, 10 cuadros: 9,554 redondea a 10); fase 13B: 6 ÷ 12 = 50 % (5 cuadros); frente A: 3 ÷ 3 = 100 % (10 cuadros, cerrado); frente B: 3 ÷ 5 = 60 % (6 cuadros). Con b cerradas de la 13B, global = (1287,5 + 100 × b ÷ 12) ÷ 14. Antes, con T5 de la fase 13B hecha (5 de 12 unidades; skills `/sl-release` y `/synclayer-release`, parte local, frente B 2 de 5), catorce fases con el mismo peso, divisor 14: (11 × 100 + 100 × 7 ÷ 8 + 100 × 18 ÷ 18 + 100 × 5 ÷ 12) ÷ 14 = (1100 + 87,5 + 100 + 41,67) ÷ 14 = 1329,17 ÷ 14 = 94,94 % (95 %, 9 cuadros: 9,494 redondea a 9); fase 13B: 5 ÷ 12 = 41,67 % (4 cuadros: 4,17 redondea a 4); frente A: 3 ÷ 3 = 100 % (10 cuadros, cerrado); frente B: 2 ÷ 5 = 40 % (4 cuadros). Con b cerradas de la 13B, global = (1287,5 + 100 × b ÷ 12) ÷ 14. Antes, con T4 de la fase 13B hecha (4 de 12 unidades; `shakespeare` con notas de release, frente B 1 de 5), catorce fases con el mismo peso, divisor 14: (11 × 100 + 100 × 7 ÷ 8 + 100 × 18 ÷ 18 + 100 × 4 ÷ 12) ÷ 14 = (1100 + 87,5 + 100 + 33,33) ÷ 14 = 1320,83 ÷ 14 = 94,35 % (94 %, 9 cuadros: 9,435 redondea a 9); fase 13B: 4 ÷ 12 = 33,33 % (3 cuadros: 3,33 redondea a 3); frente A: 3 ÷ 3 = 100 % (10 cuadros, cerrado); frente B: 1 ÷ 5 = 20 % (2 cuadros). Con b cerradas de la 13B, global = (1287,5 + 100 × b ÷ 12) ÷ 14. Antes, con T3 de la fase 13B hecha (3 de 12 unidades; `sl_cli release notes`, frente A cerrado), catorce fases con el mismo peso, divisor 14: (11 × 100 + 100 × 7 ÷ 8 + 100 × 18 ÷ 18 + 100 × 3 ÷ 12) ÷ 14 = (1100 + 87,5 + 100 + 25) ÷ 14 = 1312,5 ÷ 14 = 93,75 % (94 %, 9 cuadros: 9,375 redondea a 9); fase 13B: 3 ÷ 12 = 25 % (3 cuadros: 2,5 redondea a 3); frente A: 3 ÷ 3 = 100 % (10 cuadros, frente A cerrado). Con b cerradas de la 13B, global = (1287,5 + 100 × b ÷ 12) ÷ 14. Antes, con T2 de la fase 13B hecha (2 de 12 unidades; `sl_cli release`: estado, `init`, `cut` y `remote`), catorce fases con el mismo peso, divisor 14: (11 × 100 + 100 × 7 ÷ 8 + 100 × 18 ÷ 18 + 100 × 2 ÷ 12) ÷ 14 = (1100 + 87,5 + 100 + 16,67) ÷ 14 = 1304,17 ÷ 14 = 93,15 % (93 %, 9 cuadros: 9,316 redondea a 9); fase 13B: 2 ÷ 12 = 16,67 % (2 cuadros: 1,667 redondea a 2); frente A: 2 ÷ 3 = 66,67 % (7 cuadros: 6,667 redondea a 7). Con b cerradas de la 13B, global = (1287,5 + 100 × b ÷ 12) ÷ 14. Antes, con T1 de la fase 13B hecha (1 de 12 unidades; remoto configurable `config.remote`), catorce fases con el mismo peso, divisor 14: (11 × 100 + 100 × 7 ÷ 8 + 100 × 18 ÷ 18 + 100 × 1 ÷ 12) ÷ 14 = (1100 + 87,5 + 100 + 8,33) ÷ 14 = 1295,83 ÷ 14 = 92,56 % (93 %, 9 cuadros: 9,256 redondea a 9); fase 13B: 1 ÷ 12 = 8,33 % (1 cuadro: 0,83 redondea a 1); frente A: 1 ÷ 3. Con b cerradas de la 13B, global = (1287,5 + 100 × b ÷ 12) ÷ 14. Antes, con el alta de la fase 13B (release y agentes, [plan](docs/plans/2026-12-10-fase13b-release-y-agentes.md), 12 unidades: frente A 3, frente B 5 y frente C 4; plan aprobado por el propietario el 2026-12-15; rama `feat/producto-release`; 0 de 12 hechas), catorce fases con el mismo peso, divisor 14: (11 × 100 + 100 × 7 ÷ 8 + 100 × 18 ÷ 18 + 100 × 0 ÷ 12) ÷ 14 = (1100 + 87,5 + 100 + 0) ÷ 14 = 1287,5 ÷ 14 = 91,96 % (92 %, 9 cuadros: 9,196 redondea a 9); fase 13B: 0 ÷ 12 = 0 % (0 cuadros). Baja del 99 % al sumar una fase: es lo esperado. Con b cerradas de la 13B, global = (1287,5 + 100 × b ÷ 12) ÷ 14. Antes, con el cierre de la fase 13A hecho (18 de 18 unidades de la fase 13A: T1 a T17 y el cierre, con la suite completa verde por módulos), trece fases con el mismo peso, divisor 13 (la 13B no está aprobada y no cuenta): (11 × 100 + 100 × 7 ÷ 8 + 100 × 18 ÷ 18) ÷ 13 = (1100 + 87,5 + 100) ÷ 13 = 1287,5 ÷ 13 = 99,04 % (99 %, 10 cuadros: 9,9 redondea a 10); fase 13A: 18 ÷ 18 = 100 % (10 cuadros, cerrada). Con k cerradas de la 13A, global = (1187,5 + 100 × k ÷ 18) ÷ 13. Antes, con T17 cerrada (17 de 18 unidades de la fase 13A, documentación del flujo de producto), trece fases con el mismo peso, divisor 13 (la 13B no está aprobada y no cuenta): (11 × 100 + 100 × 7 ÷ 8 + 100 × 17 ÷ 18) ÷ 13 = (1100 + 87,5 + 94,44) ÷ 13 = 1281,94 ÷ 13 = 98,61 % (99 %, 10 cuadros: 9,86 redondea a 10); fase 13A: 17 ÷ 18 = 94,44 % (9 cuadros: 9,44 redondea a 9). Con k cerradas de la 13A, global = (1187,5 + 100 × k ÷ 18) ÷ 13. Antes, con T16 cerrada (16 de 18 unidades de la fase 13A, prueba de punta a punta del flujo de producto con el lanzador instalado), trece fases con el mismo peso, divisor 13 (la 13B no está aprobada y no cuenta): (11 × 100 + 100 × 7 ÷ 8 + 100 × 16 ÷ 18) ÷ 13 = (1100 + 87,5 + 88,89) ÷ 13 = 1276,39 ÷ 13 = 98,18 % (98 %, 10 cuadros: 9,82 redondea a 10); fase 13A: 16 ÷ 18 = 88,89 % (9 cuadros: 8,89 redondea a 9). Con k cerradas de la 13A, global = (1187,5 + 100 × k ÷ 18) ÷ 13. Antes, con T15 cerrada (15 de 18 unidades de la fase 13A, reglas y guía del flujo de producto), trece fases con el mismo peso, divisor 13 (la 13B no está aprobada y no cuenta): (11 × 100 + 100 × 7 ÷ 8 + 100 × 15 ÷ 18) ÷ 13 = (1100 + 87,5 + 83,33) ÷ 13 = 1270,83 ÷ 13 = 97,76 % (98 %, 10 cuadros: 9,78 redondea a 10); fase 13A: 15 ÷ 18 = 83,33 % (8 cuadros: 8,33 redondea a 8). Con k cerradas de la 13A, global = (1187,5 + 100 × k ÷ 18) ÷ 13. Antes, con T14 cerrada (14 de 18 unidades de la fase 13A, forma `next` de `/sl-sprint` y `/synclayer-sprint`), trece fases con el mismo peso, divisor 13 (la 13B no está aprobada y no cuenta): (11 × 100 + 100 × 7 ÷ 8 + 100 × 14 ÷ 18) ÷ 13 = (1100 + 87,5 + 77,78) ÷ 13 = 1265,28 ÷ 13 = 97,33 % (97 %, 10 cuadros: 9,73 redondea a 10); fase 13A: 14 ÷ 18 = 77,78 % (8 cuadros: 7,78 redondea a 8). Con k cerradas de la 13A, global = (1187,5 + 100 × k ÷ 18) ÷ 13. Antes, con T13 cerrada (13 de 18 unidades de la fase 13A, skills `/sl-sprint` y `/synclayer-sprint`), trece fases con el mismo peso, divisor 13 (la 13B no está aprobada y no cuenta): (11 × 100 + 100 × 7 ÷ 8 + 100 × 13 ÷ 18) ÷ 13 = (1100 + 87,5 + 72,22) ÷ 13 = 1259,72 ÷ 13 = 96,9 % (97 %, 10 cuadros: 9,69 redondea a 10); fase 13A: 13 ÷ 18 = 72,22 % (7 cuadros: 7,22 redondea a 7). Con k cerradas de la 13A, global = (1187,5 + 100 × k ÷ 18) ÷ 13. Antes, con T12 cerrada (12 de 18 unidades de la fase 13A, skills `/sl-backlog` y `/synclayer-backlog`), trece fases con el mismo peso, divisor 13 (la 13B no está aprobada y no cuenta): (11 × 100 + 100 × 7 ÷ 8 + 100 × 12 ÷ 18) ÷ 13 = (1100 + 87,5 + 66,67) ÷ 13 = 1254,17 ÷ 13 = 96,47 % (96 %, 10 cuadros: 9,65 redondea a 10); fase 13A: 12 ÷ 18 = 66,67 % (7 cuadros: 6,67 redondea a 7). Con k cerradas de la 13A, global = (1187,5 + 100 × k ÷ 18) ÷ 13. Antes, con T11 cerrada (11 de 18 unidades de la fase 13A, skills `/sl-prd` y `/synclayer-prd`), trece fases con el mismo peso, divisor 13 (la 13B no está aprobada y no cuenta): (11 × 100 + 100 × 7 ÷ 8 + 100 × 11 ÷ 18) ÷ 13 = (1100 + 87,5 + 61,11) ÷ 13 = 1248,61 ÷ 13 = 96,05 % (96 %, 10 cuadros: 9,60 redondea a 10); fase 13A: 11 ÷ 18 = 61,11 % (6 cuadros: 6,11 redondea a 6). Con k cerradas de la 13A, global = (1187,5 + 100 × k ÷ 18) ÷ 13. Antes, con T10 cerrada (10 de 18 unidades de la fase 13A, lista permitida y generador para tres verbos), trece fases con el mismo peso, divisor 13 (la 13B no está aprobada y no cuenta): (11 × 100 + 100 × 7 ÷ 8 + 100 × 10 ÷ 18) ÷ 13 = (1100 + 87,5 + 55,56) ÷ 13 = 1243,06 ÷ 13 = 95,62 % (96 %, 10 cuadros: 9,56 redondea a 10); fase 13A: 10 ÷ 18 = 55,56 % (6 cuadros: 5,56 redondea a 6). Con k cerradas de la 13A, global = (1187,5 + 100 × k ÷ 18) ÷ 13. Antes, con T9 cerrada (9 de 18 unidades de la fase 13A, `atlas` ampliado), trece fases con el mismo peso, divisor 13 (la 13B no está aprobada y no cuenta): (11 × 100 + 100 × 7 ÷ 8 + 100 × 9 ÷ 18) ÷ 13 = (1100 + 87,5 + 50) ÷ 13 = 1237,5 ÷ 13 = 95,19 % (95 %, 10 cuadros: 9,52 redondea a 10); fase 13A: 9 ÷ 18 = 50 % (5 cuadros). Con k cerradas de la 13A, global = (1187,5 + 100 × k ÷ 18) ÷ 13. Antes, con T8 cerrada (8 de 18 unidades de la fase 13A, `sl_cli sprint close`), trece fases con el mismo peso, divisor 13 (la 13B no está aprobada y no cuenta): (11 × 100 + 100 × 7 ÷ 8 + 100 × 8 ÷ 18) ÷ 13 = (1100 + 87,5 + 44,44) ÷ 13 = 1231,94 ÷ 13 = 94,76 % (95 %, 9 cuadros: 9,48 redondea a 9); fase 13A: 8 ÷ 18 = 44,44 % (4 cuadros: 4,44 redondea a 4). Con k cerradas de la 13A, global = (1187,5 + 100 × k ÷ 18) ÷ 13. Antes, con T7 cerrada (7 de 18 unidades de la fase 13A, `sl_cli sprint measure`), trece fases con el mismo peso, divisor 13 (la 13B no está aprobada y no cuenta): (11 × 100 + 100 × 7 ÷ 8 + 100 × 7 ÷ 18) ÷ 13 = (1100 + 87,5 + 38,89) ÷ 13 = 1226,39 ÷ 13 = 94,34 % (94 %, 9 cuadros: 9,43 redondea a 9); fase 13A: 7 ÷ 18 = 38,89 % (4 cuadros: 3,89 redondea a 4). Con k cerradas de la 13A, global = (1187,5 + 100 × k ÷ 18) ÷ 13. Antes, con T6 cerrada (6 de 18 unidades de la fase 13A, `sl_cli sprint move` y `sprint next`), trece fases con el mismo peso, divisor 13 (la 13B no está aprobada y no cuenta): (11 × 100 + 100 × 7 ÷ 8 + 100 × 6 ÷ 18) ÷ 13 = (1100 + 87,5 + 33,33) ÷ 13 = 1220,83 ÷ 13 = 93,91 % (94 %, 9 cuadros: 9,39 redondea a 9); fase 13A: 6 ÷ 18 = 33,33 % (3 cuadros: 3,33 redondea a 3). Con k cerradas de la 13A, global = (1187,5 + 100 × k ÷ 18) ÷ 13. Antes, con T5 cerrada (5 de 18 unidades de la fase 13A, `sl_cli sprint`), trece fases con el mismo peso, divisor 13 (la 13B no está aprobada y no cuenta): (11 × 100 + 100 × 7 ÷ 8 + 100 × 5 ÷ 18) ÷ 13 = (1100 + 87,5 + 27,78) ÷ 13 = 1215,28 ÷ 13 = 93,48 % (93 %, 9 cuadros: 9,35 redondea a 9); fase 13A: 5 ÷ 18 = 27,78 % (3 cuadros: 2,78 redondea a 3). Con k cerradas de la 13A, global = (1187,5 + 100 × k ÷ 18) ÷ 13. Antes, con T4 cerrada (4 de 18 unidades de la fase 13A, `sl_cli backlog`), trece fases con el mismo peso, divisor 13 (la 13B no está aprobada y no cuenta): (11 × 100 + 100 × 7 ÷ 8 + 100 × 4 ÷ 18) ÷ 13 = (1100 + 87,5 + 22,22) ÷ 13 = 1209,72 ÷ 13 = 93,06 % (93 %, 9 cuadros: 9,31 redondea a 9); fase 13A: 4 ÷ 18 = 22,22 % (2 cuadros: 2,22 redondea a 2). Con k cerradas de la 13A, global = (1187,5 + 100 × k ÷ 18) ÷ 13. Antes, con T3 cerrada (3 de 18 unidades de la fase 13A, `sl_cli prd` y `prd approve`), trece fases con el mismo peso, divisor 13 (la 13B no está aprobada y no cuenta): (11 × 100 + 100 × 7 ÷ 8 + 100 × 3 ÷ 18) ÷ 13 = (1100 + 87,5 + 16,67) ÷ 13 = 1204,17 ÷ 13 = 92,63 % (93 %, 9 cuadros: 9,26 redondea a 9); fase 13A: 3 ÷ 18 = 16,67 % (2 cuadros: 1,67 redondea a 2). Con k cerradas de la 13A, global = (1187,5 + 100 × k ÷ 18) ÷ 13. Antes, con T2 cerrada (2 de 18 unidades de la fase 13A, E/S de `docs/product/` en `tools/sl_product.py`), trece fases con el mismo peso, divisor 13 (la 13B no está aprobada y no cuenta): (11 × 100 + 100 × 7 ÷ 8 + 100 × 2 ÷ 18) ÷ 13 = (1100 + 87,5 + 11,11) ÷ 13 = 1198,61 ÷ 13 = 92,2 % (92 %, 9 cuadros: 9,22 redondea a 9); fase 13A: 2 ÷ 18 = 11,11 % (1 cuadro: 1,11 redondea a 1). Con k cerradas de la 13A, global = (1187,5 + 100 × k ÷ 18) ÷ 13. Antes, con T1 cerrada (1 de 18 unidades de la fase 13A, módulo puro `tools/sl_product.py`), trece fases con el mismo peso, divisor 13 (la 13B no está aprobada y no cuenta): (11 × 100 + 100 × 7 ÷ 8 + 100 × 1 ÷ 18) ÷ 13 = (1100 + 87,5 + 5,56) ÷ 13 = 1193,06 ÷ 13 = 91,77 % (92 %, 9 cuadros: 9,18 redondea a 9); fase 13A: 1 ÷ 18 = 5,56 % (1 cuadro: 0,56 redondea a 1). Con k cerradas de la 13A, global = (1187,5 + 100 × k ÷ 18) ÷ 13. Antes, con 0 cerradas: alta de la fase 13A (PRD, tarjetas, backlog y sprints, [plan](docs/plans/2026-12-10-fase13-prd-y-flujo-del-producto.md), 18 unidades, aprobada el 2026-12-10): trece fases con el mismo peso, divisor 13 (la 13B no está aprobada y no cuenta), (11 × 100 + 100 × 7 ÷ 8 + 100 × 0 ÷ 18) ÷ 13 = (1100 + 87,5 + 0) ÷ 13 = 1187,5 ÷ 13 = 91,35 % (91 %, 9 cuadros: 9,1 redondea a 9); la fase 13A va en 0 ÷ 18 = 0 % (0 cuadros). Baja del 99 % al sumar una fase: es lo esperado; con k cerradas de la 13A, global = (1187,5 + 100 × k ÷ 18) ÷ 13. Antes: Fase 12 en curso: 7 de 8, falta la suite completa. Doce fases con el mismo peso, (11 × 100 + 100 × 7 ÷ 8) ÷ 12 = (1100 + 87,5) ÷ 12 = 1187,5 ÷ 12 = 98,96 % (99 %, 10 cuadros: 9,9 redondea a 10); la fase 12 (backlog abierto de la fase 11 y guía de verificación en real, [plan](docs/plans/2026-12-08-fase12-backlog-y-verificacion.md), 8 unidades: T1 a T7 y el cierre) va en 7 ÷ 8 = 87,5 % (9 cuadros: 8,75 redondea a 9), con los frentes A (backlog de código) en 5 ÷ 5, B (guía de verificación en real) en 2 ÷ 2 y C (cierre) en 0 ÷ 1 (frente A: 5 ÷ 5 = 100 %, 10 cuadros, cerrado; frente B: 2 ÷ 2 = 100 %, 10 cuadros, cerrado; frente C: 0 ÷ 1 = 0 %, 0 cuadros). Decisión del propietario (2026-12-09): C3, la suite completa, no se corrió (un intento no terminó en 2 h con otro proyecto compitiendo por CPU) y la fase se verificó sólo por módulos; el cierre no cuenta como unidad hasta que exista una suite completa verde. Con k cerradas, global = (1100 + 100 × k ÷ 8) ÷ 12. Con 6 cerradas iba en 1175 ÷ 12 = 97,92 % (98 %, 10 cuadros: 9,79 redondea a 10), con la fase 12 en 6 ÷ 8 = 75 % (8 cuadros: 7,5 redondea a 8) y el frente B en 1 ÷ 2 = 50 % (5 cuadros). Con 5 cerradas iba en: doce fases con el mismo peso, (11 × 100 + 100 × 5 ÷ 8) ÷ 12 = (1100 + 62,5) ÷ 12 = 1162,5 ÷ 12 = 96,88 % (97 %, 10 cuadros: 9,69 redondea a 10); la fase 12 (backlog abierto de la fase 11 y guía de verificación en real, [plan](docs/plans/2026-12-08-fase12-backlog-y-verificacion.md), 8 unidades: T1 a T7 y el cierre) va en 5 ÷ 8 = 62,5 % (6 cuadros: 6,25 redondea a 6), con los frentes A (backlog de código) en 5 ÷ 5, B (guía de verificación en real) en 0 ÷ 2 y C (cierre) en 0 ÷ 1 (frente A: 5 ÷ 5 = 100 %, 10 cuadros, cerrado); con k cerradas, global = (1100 + 100 × k ÷ 8) ÷ 12. Con 4 cerradas iba en: doce fases con el mismo peso, (11 × 100 + 100 × 4 ÷ 8) ÷ 12 = (1100 + 50) ÷ 12 = 1150 ÷ 12 = 95,83 % (96 %, 10 cuadros: 9,58 redondea a 10), con la fase 12 en 4 ÷ 8 = 50 % (5 cuadros) y el frente A en 4 ÷ 5 = 80 % (8 cuadros). Con 3 cerradas iba en: doce fases con el mismo peso, (11 × 100 + 100 × 3 ÷ 8) ÷ 12 = (1100 + 37,5) ÷ 12 = 1137,5 ÷ 12 = 94,79 % (95 %, 9 cuadros: 9,48 redondea a 9), con la fase 12 en 3 ÷ 8 = 37,5 % (4 cuadros: 3,75 redondea a 4) y el frente A en 3 ÷ 5 = 60 %. Con 2 cerradas iba en: doce fases con el mismo peso, (11 × 100 + 100 × 2 ÷ 8) ÷ 12 = (1100 + 25) ÷ 12 = 1125 ÷ 12 = 93,75 % (94 %, 9 cuadros: 9,4 redondea a 9), con la fase 12 en 2 ÷ 8 = 25 % (3 cuadros: 2,5 redondea a 3) y el frente A en 2 ÷ 5 = 40 %. Con 1 cerrada iba en: doce fases con el mismo peso, (11 × 100 + 100 × 1 ÷ 8) ÷ 12 = (1100 + 12,5) ÷ 12 = 1112,5 ÷ 12 = 92,71 % (93 %, 9 cuadros: 9,3 redondea a 9), con la fase 12 en 1 ÷ 8 = 12,5 % (1 cuadro: 1,25 redondea a 1) y el frente A en 1 ÷ 5 = 20 %. Con 0 cerradas iba en: doce fases con el mismo peso, (11 × 100 + 100 × 0 ÷ 8) ÷ 12 = (1100 + 0) ÷ 12 = 1100 ÷ 12 = 91,67 % (92 %, 9 cuadros: 9,2 redondea a 9); la fase 12 (backlog abierto de la fase 11 y guía de verificación en real, [plan](docs/plans/2026-12-08-fase12-backlog-y-verificacion.md), 8 unidades: T1 a T7 y el cierre) va en 0 ÷ 8 = 0 % (0 cuadros), con los frentes A (backlog de código) en 0 ÷ 5, B (guía de verificación en real) en 0 ÷ 2 y C (cierre) en 0 ÷ 1; su alta bajó el global del 100 % al 92 %: es lo esperado; con k cerradas, global = (1100 + 100 × k ÷ 8) ÷ 12. Con once fases iba en: once fases con el mismo peso, (10 × 100 + 100 × 8 ÷ 8) ÷ 11 = (1000 + 100) ÷ 11 = 1100 ÷ 11 = 100 % (10 cuadros); la fase 11 (depuración del backlog, [plan](docs/plans/2026-12-08-fase11-depuracion-backlog.md), 8 unidades: T1 a T7 y el cierre) va en 8 ÷ 8 = 100 % (10 cuadros, cerrada); su frente A (instalador) en 3 ÷ 3 = 100 % (10 cuadros, cerrado), su frente B (`sl_cli` y skills) en 4 ÷ 4 = 100 % (10 cuadros, cerrado) y su frente C (cierre) en 1 ÷ 1 = 100 % (10 cuadros, cerrado); con 7 cerradas iba en (10 × 100 + 100 × 7 ÷ 8) ÷ 11 = (1000 + 87,5) ÷ 11 = 1087,5 ÷ 11 = 98,86 % (99 %, 10 cuadros: 9,9 redondea a 10), con la fase en 7 ÷ 8 = 87,5 % (9 cuadros: 8,75 redondea a 9) y el frente C en 0 ÷ 1 = 0 %; con 6 cerradas iba en 1075 ÷ 11 = 97,73 % (98 %, 10 cuadros: 9,8 redondea a 10), con la fase en 6 ÷ 8 = 75 % (8 cuadros: 7,5 redondea a 8) y el frente B en 3 ÷ 4 = 75 % (8 cuadros: 7,5 redondea a 8); con 5 cerradas iba en 1062,5 ÷ 11 = 96,59 % (97 %, 10 cuadros: 9,7 redondea a 10), con la fase en 5 ÷ 8 = 62,5 % (6 cuadros: 6,25 redondea a 6) y el frente B en 2 ÷ 4 = 50 % (5 cuadros); con 4 cerradas iba en 1050 ÷ 11 = 95,45 % (95 %, 10 cuadros: 9,5 redondea a 10), con la fase en 4 ÷ 8 = 50 % (5 cuadros) y el frente B en 1 ÷ 4 = 25 % (3 cuadros: 2,5 redondea a 3); con 3 cerradas iba en 1037,5 ÷ 11 = 94,32 % (94 %, 9 cuadros), con la fase en 3 ÷ 8 = 37,5 % (4 cuadros: 3,75 redondea a 4); con 2 cerradas iba en 1025 ÷ 11 = 93,18 % (93 %, 9 cuadros), con la fase en 2 ÷ 8 = 25 % (3 cuadros: 2,5 redondea a 3, como 7,5 a 8 en la fase 10); con 1 cerrada iba en 1012,5 ÷ 11 = 92,05 % (92 %, 9 cuadros), con la fase en 1 ÷ 8 = 12,5 % (1 cuadro); con 0 cerradas iba en 1000 ÷ 11 = 90,91 % (91 %) y su alta bajó el global del 100 % al 91 %: es lo esperado; con k cerradas, global = (1000 + 100 × k ÷ 8) ÷ 11. Con diez fases iba en: diez fases con el mismo peso, (9 × 100 + 100 × 4 ÷ 4) ÷ 10 = (900 + 100) ÷ 10 = 1000 ÷ 10 = 100 % (10 cuadros); la fase 10 (`/sl-clear`, [plan](docs/plans/2026-12-07-fase10-sl-clear.md)) va en 4 ÷ 4 = 100 % (10 cuadros); con 3 cerradas (T1 a T3) iba en (9 × 100 + 100 × 3 ÷ 4) ÷ 10 = (900 + 75) ÷ 10 = 975 ÷ 10 = 97,50 % (98 %, 10 cuadros), con la fase 10 en 3 ÷ 4 = 75 % (8 cuadros: 7,5 redondea a 8); con 2 cerradas iba en (900 + 50) ÷ 10 = 950 ÷ 10 = 95 % (10 cuadros: 9,5 redondea a 10); con 1 cerrada (T1) iba en (900 + 25) ÷ 10 = 925 ÷ 10 = 92,50 % (93 %, 9 cuadros); con 0 cerradas, al sumarse la fase, iba en (900 + 0) ÷ 10 = 900 ÷ 10 = 90 % (9 cuadros) y su alta bajó el global del 100 % al 90 %: es lo esperado; con nueve fases, (8 × 100 + 100 × 5 ÷ 5) ÷ 9 = (800 + 100) ÷ 9 = 900 ÷ 9 = 100 % (10 cuadros); la fase 9 va en 5 ÷ 5 = 100 % (10 cuadros; con 4 cerradas iba en 880 ÷ 9 = 97,78 %, 98 %, con 3 en 95,56 %, 96 %, y con 2 en 93,33 %, 93 %) y bajó el global del 100 % al sumarse: es lo esperado; con ocho fases, (7 × 100 + 100 × 14 ÷ 14) ÷ 8 = (700 + 100) ÷ 8 = 100 % (10 cuadros), y la fase 8 va en 14 ÷ 14 = 100 % (10 cuadros); al sumar `handoff` (T10b) la fase pasó de 13 a 14 unidades. Bajó del 100 % al sumar la fase 8 al plan: es lo esperado. La fase 7 va en 11 ÷ 11 = 100 % (10 cuadros), su frente A en 3 de 3 = 100 % (10 cuadros), su frente B en 4 de 4 = 100 % (10 cuadros), su frente C en 2 de 2 = 100 % (10 cuadros) y su frente D en 2 de 2 = 100 % (10 cuadros). Cada sub-fase cuenta una unidad; «cerrada» = commiteada en la rama de la fase con su suite verde y `salomon` sin Critical ni Important.

| Fase | Avance | % | Unidades | Estado |
|:--|:--|--:|:--|:--|
| **Proyecto completo** | 🟩🟩🟩🟩🟩🟩🟩🟩🟩🟩 | **99%** | 14 fases | |
| 1. Instalador | 🟩🟩🟩🟩🟩🟩🟩🟩🟩🟩 | **100%** | 7 de 7 | Cerrada |
| 2. Reporte de uso de agentes | 🟩🟩🟩🟩🟩🟩🟩🟩🟩🟩 | **100%** | 9 de 9 | Cerrada |
| 3. Esfuerzo configurable | 🟩🟩🟩🟩🟩🟩🟩🟩🟩🟩 | **100%** | 8 de 8 | Cerrada (G1 pendiente) |
| 4. Nombres de agentes configurables | 🟩🟩🟩🟩🟩🟩🟩🟩🟩🟩 | **100%** | 9 de 9 | Cerrada (G1/V1 pendiente) |
| 5. Otras configuraciones dinámicas | 🟩🟩🟩🟩🟩🟩🟩🟩🟩🟩 | **100%** | 9 de 9 | Cerrada (G1 pendiente) |
| 6. Renombrado de agentes | 🟩🟩🟩🟩🟩🟩🟩🟩🟩🟩 | **100%** | 11 de 11 | Cerrada (G1 pendiente) |
| 7. UI local | 🟩🟩🟩🟩🟩🟩🟩🟩🟩🟩 | **100%** | 11 de 11 | Cerrada (T1 a T10 y el cierre), integrada en `main`; V1 y V2 del propietario no restan |
| 8. Comandos `/sl-*` | 🟩🟩🟩🟩🟩🟩🟩🟩🟩🟩 | **100%** | 14 de 14 | Cerrada en la rama `feat/comandos-sl` (T1 a T12 y el cierre), integrada en `main` el 2026-12-04; V0 a V3 del propietario no restan (investigación de `HUERFANO`; lista permitida y rutas de dos carpetas; puntero `synclayer-source.json`; catálogo de modelos que sigue al nivel; vocabulario y rutas en las reglas y la guía; `sl_cli` de lectura; `sl_cli` de escritura de la configuración; `sl_cli` con ensayo y aplicar; lanzador; plantillas, generador y doce skills; comando `handoff`; alta en el manifiesto de las skills y el lanzador; documentación; cierre) |
| 9. Nivel por proyecto | 🟩🟩🟩🟩🟩🟩🟩🟩🟩🟩 | **100%** | 5 de 5 | Cerrada en la rama `feat/nivel-por-proyecto` e integrada en `main`; T1 (modo `-Project` de `install.ps1`), T2 (`sl_cli` de proyecto), T3 (ensayo, aplicar y `level --inherit`), T4 (skills con alcance y documentación) y el cierre (suite completa, `hector`, `salomon`) |
| 10. Comando `/sl-clear` | 🟩🟩🟩🟩🟩🟩🟩🟩🟩🟩 | **100%** | 4 de 4 | Cerrada en la rama `feat/sl-clear` (2026-12-07) e integrada en `main` (fast-forward, 2026-12-07, sin push); plan aprobado el 2026-12-07, [plan](docs/plans/2026-12-07-fase10-sl-clear.md). T1 (`sl_cli clear`, alta en el lanzador), T2 (skills `/sl-clear` y `/synclayer-clear`, alta en el generador y regex del manifiesto), T3 (alta en el manifiesto con 16 skills, prueba de punta a punta y documentación) y el cierre: `anubis` con la suite completa, `hector` sin Critical, High ni Medium (Low cerrados o documentados) y `salomon` aprobado con observaciones (1 Important de diseño corregido por decisión del propietario); V6 del propietario no resta |
| 11. Depuración del backlog | 🟩🟩🟩🟩🟩🟩🟩🟩🟩🟩 | **100%** | 8 de 8 | Cerrada en la rama `feat/depuracion-backlog` (2026-12-08) e integrada en `main` y subida (fast-forward, push 5c04be7..5d1f17c, 2026-12-08). T1 a T7 y el cierre (2026-12-08: `Get-SourceProblem` de `install.ps1` rechaza todo texto que rechaza el lanzador; `Get-SourceDiskProblem` comprueba unidad fija, reanálisis y nombre real, y revalida antes de escribir el puntero; el estado de proyecto de `-Project` queda cerrado a los roles de copia; `status` avisa del versionado de las copias y da un mensaje exacto con estado válido sin copias; `sl_cli clear show` entrega el contenido del archivo de traspaso validado en una sola lectura; la skill de `/sl-clear` lo usa en `resume` con contenido validado; la ventana del borrado se acota con identidad comparada antes de borrar y carpetas fijadas en Windows, sin cerrarla del todo). Frente A (instalador) cerrado, 3 de 3; frente B (`sl_cli` y skills) cerrado, 4 de 4; frente C (cierre) cerrado, 1 de 1. Alta el 2026-12-08 en la rama `feat/depuracion-backlog`; plan aprobado por el propietario, [plan](docs/plans/2026-12-08-fase11-depuracion-backlog.md). T1 a T7 (instalador alineado con el lanzador, estado de proyecto cerrado, `status`, `clear show`, skill de `/sl-clear` y ventana del borrado) y el cierre; V7 del propietario no resta |
| 12. Backlog y verificación | 🟩🟩🟩🟩🟩🟩🟩🟩🟩⬜ | **87,5%** | 7 de 8 | Fase 12 en curso: 7 de 8, falta la suite completa. En la rama `feat/backlog-y-verificacion`, ya integrada en `main` (`faa9bdf`). El cierre no cuenta como unidad: C1 (`tests/test_phase12_docs.py`, U30) y C2 (README, `CLAUDE.md`, `HISTORY.md`, `PLAN.md` y el backlog al día) hechos; C3, la suite completa, no se corrió por decisión del propietario (la fase se verificó sólo por módulos); C4 (`hector`) y C5 (`salomon`) hechos y corregidos; la opción C (borrar por handle) queda descartada (D51). T7 cerrada (2026-12-09: la guía [`docs/verificacion-en-real.md`](docs/verificacion-en-real.md) suma V7 (reinstalación), V6 (`/sl-clear` con `/clear`) y «Después», con 11 filas vacías en el registro; `salomon` y `hector` en una ronda, 12 hallazgos corregidos sin re-revisión de la corrección por decisión del propietario; falta sólo el cierre). T6 cerrada (2026-12-09: guía con la preparación, las reglas `permissions.ask` y los bloques G1 por fase; `salomon` y `hector` en tres rondas, sin Critical, Important, High ni Medium abiertos). T5 cerrada (2026-12-09: la forma sin argumento de `/sl-clear` corre antes de escribir la vista previa `clear` y decide por la línea `Gitignore de .synclayer:`; `resume` ya no lee el `.gitignore` con herramientas de archivo; `salomon` aprobado con observaciones, `hector` sin Critical, High ni Medium). T4 cerrada (2026-12-09: `sl_cli clear` y `clear show` imprimen la línea fija `Gitignore de .synclayer: <estado>`, de lista cerrada; `salomon` aprobado con observaciones, `hector` sin Critical, High ni Medium). T3 cerrada (2026-12-08: `_strict_state` de `sl_cli` acepta un subconjunto de los roles de copia, como el instalador; `salomon` aprobado con observaciones, `hector` sin Critical, High ni Medium). T1 cerrada (2026-12-08: redacción neutra del aviso de versionado). T2 cerrada (2026-12-08: motivo propio «sin identidad» en `clear`, `clear show` y `level --inherit`; `salomon` aprobado con observaciones, `hector` sin Critical, High ni Medium). Alta el 2026-12-08 en la rama `feat/backlog-y-verificacion`; [plan](docs/plans/2026-12-08-fase12-backlog-y-verificacion.md) con decisiones D46 a D54. T1 a T5 (backlog de código), T6 y T7 (guía de verificación en real) y el cierre; la ejecución de la guía por el propietario no resta |
| 13A. PRD, tarjetas, backlog y sprints | 🟩🟩🟩🟩🟩🟩🟩🟩🟩🟩 | **100%** | 18 de 18 | Cerrada (2026-12-15) en la rama `feat/producto-prd-sprints`: T1 a T17 y el cierre. Cierre: la suite completa se corrió por módulos y en serie (4082 pruebas OK en 44 módulos, sin fallos ni errores; los intentos previos en un solo proceso cortaron por tiempo y su única `F` fue de carga), `hector` sin Critical, High ni Medium y `salomon` aprobado con observaciones, sin Critical ni Important. Sin verificar, fuera del conteo: Claude Code real (G1), la rama POSIX y PowerShell 7. T17 cerrada (documentación del flujo de producto: secciones «Flujo de producto» y «Límites del flujo de producto» del README, once comandos y diez subcomandos en «Comandos», `CLAUDE.md`, `HISTORY.md`, `PLAN.md` y el backlog; solo Markdown y pruebas de documentación, siguen 35 gestionados, árbol de 37 y veintidós skills; pruebas A27). T16 cerrada (prueba de punta a punta A26 con el lanzador instalado: solo pruebas; siguen 35 gestionados, árbol de 37 y veintidós skills). T15 cerrada (reglas y guía del flujo de producto: sección «Flujo de producto» en `rules/agentes.md` y en `docs/agentes.md`, archivos gestionados y transformados con el manifiesto regenerado; siguen 35 y árbol de 37, veintidós skills; pruebas A25). T14 cerrada (forma `next` de `/sl-sprint` y `/synclayer-sprint`: arranca o retoma la tarjeta en `card/<ID>` y la fusiona en la rama de integración solo tras la respuesta del usuario; sin archivos gestionados nuevos, siguen 35 y árbol de 37). T13 cerrada (skills `/sl-sprint` y `/synclayer-sprint`, plantilla híbrida `sprint.md`; 35 gestionados y árbol de 37, veintidós skills). T12 cerrada (skills `/sl-backlog` y `/synclayer-backlog`, plantilla híbrida `backlog.md`; 33 gestionados y árbol de 35, veinte skills). T11 cerrada (skills `/sl-prd` y `/synclayer-prd`, plantilla híbrida `prd.md`; 31 gestionados y árbol de 33, dieciocho skills). T10 cerrada (lista permitida y generador para `prd`, `backlog` y `sprint`; sin skills ni conteos nuevos hasta T11 a T13). T9 cerrada (`atlas` ampliado: sección condicionada «Product documents»). T1 cerrada (módulo puro `tools/sl_product.py`), T2 cerrada (E/S de `docs/product/`), T3 cerrada (`sl_cli prd` y `prd approve`), T4 cerrada (`sl_cli backlog`), T5 cerrada (`sl_cli sprint`: planificación con `add`, `drop`, `set` y `start`) T6 cerrada (`sl_cli sprint move` y `sprint next`) T7 cerrada (`sl_cli sprint measure`: tokens y tiempo medidos por tarjeta y `measured_tokens` por sprint) y T8 cerrada (`sl_cli sprint close`: cierre en dos pasos con huella y registro `sprints/s<N>.md`). Alta el 2026-12-11: plan aprobado por el propietario (2026-12-10), [plan](docs/plans/2026-12-10-fase13-prd-y-flujo-del-producto.md), rama `feat/producto-prd-sprints`; la 13B (release y agentes) tiene su propia fila |
| 13B. Release y agentes | 🟩🟩🟩🟩🟩🟩🟩🟩🟩🟩 | **100%** | 12 de 12 | Cerrada (2026-12-18) en la rama `feat/producto-release` (plan aprobado el 2026-12-15, [plan](docs/plans/2026-12-10-fase13b-release-y-agentes.md); decisiones PE, PG, PJ, PK y PM): T1 a T11 y el cierre. 12 unidades en tres frentes: A (esquema y `sl_cli release`) 3 de 3, B (agente, skills y reglas) 5 de 5 y C (punta a punta, documentación, guía y cierre) 4 de 4. Cierre: suite completa por módulos y en serie sobre `3b7212a` (4370 pruebas en 48 módulos, 4369 OK y 1 fallo, un conteo literal de `_capped(` de `tests/test_sl_backlog.py`, ya corregido); `hector` sobre T1 a T11 sin Critical ni High (1 Medium POSIBLE, `.git/branches` y `.git/remotes`, corregido: la guarda de `.git` falla cerrada; 4 Low corregidos o documentados); `salomon` sobre el cambio completo contra `461941a` con CAMBIOS REQUERIDOS (2 Important: la versión base de `prd approve`, corregida por decisión del propietario, y el bloque V6-5 de la guía, corregido; 5 Minor corregidos). Las correcciones se verificaron por módulos (`test_sl_release`, `test_sl_cli`, manifiesto y skills `--check`), sin re-corrida completa ni re-revisión de `hector` ni de `salomon`. Sin verificar, fuera del conteo: Claude Code real (G1), `gh release create` real, la rama POSIX y PowerShell 7. V6, V7, V8, G1, reinstalar y la v1.0.0 de SyncLayer, del propietario, no restan |

La fase 7 se divide en cuatro frentes (núcleo sin red 3 unidades, servidor 4, página 2, documentación y cierre 2); el detalle está en [PLAN.md](PLAN.md) y en el [plan](docs/plans/2026-11-30-fase7-ui-local.md).

**Ahora:** no queda ninguna unidad planeada dentro del conteo. La fase 13B (release y agentes, [plan](docs/plans/2026-12-10-fase13b-release-y-agentes.md)) está cerrada, 12 de 12 (2026-12-18): T1 a T11 y el cierre, con la suite completa corrida por módulos y en serie (4370 pruebas, 4369 OK y 1 fallo ya corregido). Lo que sigue es del propietario y no resta: ejecutar V6, V7, V8 y G1 de la guía de verificación en real, reinstalar con `install.ps1` y la v1.0.0 de SyncLayer (manual). La fase 13A está cerrada, 18 de 18 ([plan](docs/plans/2026-12-10-fase13-prd-y-flujo-del-producto.md)): T1 a T17 y el cierre (2026-12-15), con la suite completa corrida por módulos y en serie, 4082 pruebas OK en 44 módulos. Sin verificar, fuera del conteo: Claude Code real (G1), la rama POSIX y PowerShell 7. Fase 12 en curso: 7 de 8, falta la suite completa (el cierre, C3, no se corrió por decisión del propietario; [plan](docs/plans/2026-12-08-fase12-backlog-y-verificacion.md)), en la rama `feat/backlog-y-verificacion`; la integración a `main` ya se hizo (`main` y `feat/backlog-y-verificacion` apuntan a `faa9bdf`). La guía [`docs/verificacion-en-real.md`](docs/verificacion-en-real.md) (V6 y V7 del propietario) la ejecuta él fuera del conteo, y lo que falta probar en un entorno real se lista aparte y no resta. La fase 11 (depuración del backlog, 8 de 8, [plan](docs/plans/2026-12-08-fase11-depuracion-backlog.md)) está cerrada e integrada en `main` y subida (fast-forward, push 5c04be7..5d1f17c, 2026-12-08). V6 y V7 del propietario quedan fuera del conteo y no restan; la fase 10 (`/sl-clear`, 4 de 4, cerrada en la rama `feat/sl-clear` e integrada en `main` el 2026-12-07, sin push, [plan](docs/plans/2026-12-07-fase10-sl-clear.md)); la fase 9 (nivel por proyecto, 5 de 5, cerrada en la rama `feat/nivel-por-proyecto` el 2026-12-07 e integrada ya en `main`, [plan](docs/plans/2026-12-01-fase9-nivel-por-proyecto.md)): el cierre pasó la suite completa, `hector` sin Critical, High ni Medium y `salomon` aprobado con observaciones; V4 interactivo y V5 del propietario no restan; la fase 8 (comandos `/sl-*` globales, 14 de 14, [plan](docs/plans/2026-12-01-fase8-comandos-sl.md)) está integrada en `main` e instalada; V0 a V3 de la fase 8 y V1 y V2 de la fase 7 del propietario, que no restan. La fase 7 (UI local, 11 de 11) ya está integrada en `main`. La fase 7 cerró con T1 (modelo y validación de la configuración), T2 (lectura, escritura y política del destino), T3 (listas de argumentos y ejecución de procesos), T4 (servidor y controles de seguridad), T5 (arranque por línea de comandos), T6 (API de configuración), T7 (API de ensayo y de reporte), T8 (página base y panel de configuración), T9 (paneles de ensayo y de reporte) y T10 (documentación) y el cierre (suite completa, `hector` y `salomon` sin Critical ni Important); las seis primeras fases también están cerradas. La fase 9 (nivel por proyecto, 5 unidades) suma al porcentaje desde el 2026-12-04, con su rama `feat/nivel-por-proyecto` (ver el backlog). Pendiente del propietario, fuera del conteo: V1 y V2 de la fase 4 (efecto de los alias en Claude Code y aplicarlos a su `~/.claude`), V2 de la fase 6 (reinstalar, quitar a mano los ocho archivos viejos y editar el `CLAUDE.md` global), G1 (efecto real de `effort:`, de los alias, de la carpeta de planes y de los nombres nuevos en Claude Code), reiniciar las sesiones ya abiertas, la corrida real C4, el push y V1 y V2 de la fase 7 (la UI en un navegador real y con su `~/.claude`). «Install as app» quedó descartada. La revisión visual de los SVG de marca (V3 de la fase 6) fue aprobada por el propietario (2026-11-30). **Luego:** nada más dentro del conteo; fuera del conteo, ejecutar V8 (la guía de verificación en real ya la trae) y la v1.0.0 de SyncLayer (del propietario); tarea aparte de `Get-Prop` (P11) y los pendientes del backlog.
