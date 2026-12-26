# Plan: Fase 14, mods opcionales que SyncLayer guarda e instala
> **Nota (2026-12-10):** este plan se escribió como «Fase 13» y se renumeró a Fase 14: la Fase 13 es el PRD y el flujo del producto. Las cuentas del avance (sección final) y los supuestos están desfasados y se recalculan al planificar esta fase.


Fecha: 2026-12-09. Estado: **plan propuesto; pendiente de aprobación del propietario.** Las decisiones
D55 a D66 de la sección 6 son propuestas de este plan y esperan su confirmación. Rama propuesta:
`feat/mods-opcionales`, creada desde `main` después de integrar la Fase 12. Avance: al dar de alta la
fase, el global baja (4.6).

Fuentes: el pedido del propietario (2026-12-09), `CLAUDE.md` (arquitectura, convenciones, contratos con
las pruebas), `README.md` («Instalación», «Límites del instalador», «Comandos»), `PLAN.md`, el plan de la
Fase 12 (formato), `install.ps1` (estructura: lista permitida, `Read-Manifest`, `Get-ManifestEntries`,
`Read-State`, `Find-Reparse`, Pasos 1 a 10, `Read-LevelConfig -LevelOnly`), `tools/build_manifest.py`
(`ALLOWED`, `_GUARDED_PREFIXES`, `git ls-files`), `tests/managed_ref.py`, `tools/ui_config.py` (`KEYS`,
`read_manifest`), `tools/ui_server.py` (`API_ROUTES` de `validate` y `save`), y el mod actual
`~/.claude/my-mods/agent-map/` (`.claude-plugin/plugin.json`, `hooks/hooks.json`, `hooks/register.tsx`,
`types/index.d.ts`, `tsconfig.json`; la copia de sesión en `~/.claude/dev-mods/<sesión>/agent-map/` trae
además `.claude-plugin/types/`, generada por el host e ignorada con un `.gitignore` de `*`). Lo marcado
**[V]** no está verificado y no se documenta como probado. Este plan se escribió sin ejecutar nada.

## 1. Objetivo

Que SyncLayer guarde en su repositorio los «mods» de Claude Code del propietario (carpetas de plugin con
`.claude-plugin/plugin.json`, `hooks/hooks.json` y módulos `.tsx`) y los instale **sólo si se piden**:

1. **El mod `agent-map` entra al repositorio** (panel lateral «Agentes»), revisado para que no lleve
   nada personal, con su comando renombrado a la familia de SyncLayer: `/sl-agent-map` y su gemelo
   `/synclayer-agent-map` (como las skills).
2. **El instalador lo instala como archivos gestionados**, con hash en `install-manifest.json`, en
   `~/.claude/synclayer/mods/<nombre>/`. Sin pedirlo, no se instala nada nuevo: una instalación por
   defecto escribe lo mismo que hoy (más lo que sume el frente C).
3. **Opcional en una máquina nueva**: el usuario elige qué mods instalar (clave `mods` de
   `synclayer-config.json`, D57) y el instalador imprime la línea exacta que hay que pegar en la
   configuración de VS Code (`claudeCode.environmentVariables`, variable `CLAUDE_CODE_PLUGIN_DIRS`) para
   que el mod cargue en cada sesión. SyncLayer no escribe esa configuración.
4. **La puerta queda abierta a más mods**: añadir uno es añadir su carpeta, sus rutas a la lista
   permitida y su conteo; el mecanismo no cambia.
5. **Comando `/sl-mods`** (y `/synclayer-mods`) para ver y cambiar la selección desde Claude Code, con el
   mismo flujo que `/sl-level`: se escribe la configuración y se aplica con `/sl-dryrun` y `/sl-apply`
   (D61).

### Fuera de alcance

- Escribir `settings.json` de Claude Code o la configuración de usuario de VS Code desde el instalador,
  `sl_cli` o una skill (regla del proyecto; ya descartado).
- Publicar el mod en una biblioteca de una organización (`PublishPlugin`) o en un marketplace público.
- Un `marketplace.json` en el repositorio e instalación con `/plugin install` (diseño B, 3.1): se
  evalúa y se descarta en esta fase (D55); puede volver como complemento en otra.
- Instalar mods en modo proyecto (`install.ps1 -Project`): los mods son sólo globales.
- Desinstalar: el instalador sigue sin borrar nada (3.7).
- Transformar los mods con alias, carpeta de planes o nivel: se copian tal cual (3.6).
- Que el mod siga los alias (colores y marcas por rol con un alias): D60 lo deja como límite.
- Compilar o comprobar tipos del TypeScript en las pruebas: la suite sigue siendo sólo biblioteca
  estándar de Python; el mod se prueba de forma estática y en real por el propietario (V8).
- Editar la selección de mods desde la página de la UI local (D62): la UI sólo la conserva.
- **Ejecutar** V8 (sección 7). Ningún agente instala contra el `~/.claude` real ni edita la configuración
  real de VS Code.

## 2. Supuestos

1. La Fase 12 (7 de 8: falta la suite completa) está integrada en `main`, y la Fase 13 (PRD y flujo del producto) se cierra antes del alta de esta fase. Punto de partida:
   29 archivos gestionados, árbol instalado de 31, dieciséis skills, siete subcomandos de `sl_cli`. Si no
   lo estuviera, la aritmética de 4.6 cambia (se da la fórmula) y la fase no empieza.
2. **Verificado por el propietario (2026-12-09)** en VS Code: un mod carga en cada sesión nueva si la
   configuración de usuario `claudeCode.environmentVariables` trae
   `{"name": "CLAUDE_CODE_PLUGIN_DIRS", "value": "<ruta absoluta a la carpeta del mod>"}`; el panel se abrió
   solo y su historial persistió por `$.store` (archivo `~/.claude/plugins/store/agent-map_inline-<id>.json`).
   Un mod escrito en `~/.claude/dev-mods/<sesión>/` carga sólo en esa sesión: por eso hace falta una carpeta
   estable más la variable.
3. **No verificado** (V8, sección 7; nunca se documenta como hecho): si `CLAUDE_CODE_PLUGIN_DIRS` acepta
   varias rutas y con qué separador, o una carpeta padre con varios mods; si `/plugin install` desde un
   `marketplace.json` carga un mod así en la extensión de VS Code; dos mods a la vez; la CLI con
   `--plugin-dir`; si dos `$.command.register` en un mismo mod funcionan; si el `<id>` del archivo del
   almacén depende de la ruta o del nombre del plugin.
4. El mod no necesita compilarse en el repositorio: el host lo carga desde el `.tsx`. Los tipos
   (`types/index.d.ts`, `tsconfig.json`) sirven al editor; se versionan igual (son parte del mod tal como
   lo usa el propietario). `.claude-plugin/types/` la genera el host y **no** se versiona.
5. Los mods ejecutan código dentro de Claude Code con los permisos del usuario (leen el entorno, archivos
   de `~/.claude`, la lista de agentes y los mensajes de la sesión). Esa es la superficie que revisa
   `hector` (5 y 3.9).
6. La variable apunta siempre a la **copia instalada** (`~/.claude/synclayer/mods/<nombre>`), nunca al
   clon: un `git pull` no cambia el código cargado hasta reinstalar (a diferencia de `sl_cli`, que corre
   desde el clon).
7. Ningún agente usa este repositorio, un proyecto real ni el `~/.claude` real como carpeta de prueba:
   destinos, `HOME` y `USERPROFILE` siempre temporales.
8. Documentación de contenido en T6 y en el cierre. El **avance** (`PLAN.md` y «Línea de tiempo y avance»
   del README) se actualiza en el commit de cada task. Si un task deja falsa una frase fijada por una
   prueba de documentación existente (`tests/test_phase8_readme.py`, `test_phase9_docs.py`,
   `test_phase10_docs.py`, `test_phase11_docs.py`, `test_phase12_verif.py`...), ese task ajusta el texto
   mínimo y la prueba.
9. Redondeo del avance: al más cercano, con la mitad hacia arriba.

## 3. Diseño

### 3.1 Quién instala: SyncLayer (A) o el sistema de plugins (B)

| | A. El repositorio guarda los mods y `install.ps1` los instala | B. `marketplace.json` en el repositorio y `/plugin install` nativo |
|---|---|---|
| Cómo | `synclayer/mods/<nombre>/` en el repositorio; entradas con hash en `install-manifest.json`; el instalador copia los seleccionados a `~/.claude/synclayer/mods/<nombre>/` | El repositorio publica un catálogo; el usuario añade el marketplace y ejecuta `/plugin install` |
| Pedido 2 («SyncLayer lo guarda y lo instala») | Sí | No: el instalador es Claude Code |
| Integridad | Hash canónico por archivo, clasificación `NUEVO`/`IGUAL`/`ACTUALIZAR`/`MODIFICADO`, respaldo, verificación posterior y estado; el mismo ciclo que el resto | La del sistema de plugins (no la controlamos) |
| Actualizar | `/sl-dryrun` y `/sl-apply` (o `install.ps1`) como el resto | Flujo propio de plugins |
| Carga en VS Code | Verificada con `CLAUDE_CODE_PLUGIN_DIRS` (supuesto 2) | **[V]**: que un mod con `register.tsx` cargue así en la extensión |
| Cambios de código | Instalador, configuración, comandos y pruebas (este plan) | Casi ninguno en el instalador |
| Lo que no resuelve | Escribir la variable: hay que pegarla a mano (3.8) | Depende de un comportamiento sin verificar; dos caminos de instalación paralelos |

**Recomendación (D55): A.** Cumple el pedido tal cual, reutiliza la integridad y el ciclo de actualización
que ya existen y descansa sobre lo único verificado (la variable de entorno). B queda como posible
complemento futuro, condicionado a V8-6.

### 3.2 Dónde viven: misma ruta en el repositorio y en el destino

| Opción | Repositorio | Destino | Veredicto |
|---|---|---|---|
| **a. Identidad de ruta** | `synclayer/mods/<nombre>/...` | `~/.claude/synclayer/mods/<nombre>/...` | **Recomendada (D56)** |
| b. Carpeta raíz `mods/` | `mods/<nombre>/...` | `~/.claude/synclayer/mods/<nombre>/...` | Descartada |

Hoy `path` del manifiesto **es** la ruta de destino (salvo los alias de agentes, que usan `dest` en el
estado). La opción b rompería esa identidad para un caso nuevo: `Read-State`, `$destRel`, la copia inversa
`~/.claude` -> repositorio y varias pruebas suponen `path` igual a destino fuera de `agents/`. La opción a
no necesita traducción: `synclayer/` ya es prefijo vigilado (`_GUARDED_PREFIXES`) y `git ls-files` ya
lista `synclayer`. El lanzador (`synclayer/launcher.py`) no se ve afectado: deduce `<claude_dir>` de su
propia ruta y no mira la subcarpeta `mods/`.

`.claude-plugin/types/` (generada por el host si el propietario carga el mod desde el clon para
desarrollarlo) se ignora en git con una entrada en `.gitignore` del repositorio
(`synclayer/mods/*/.claude-plugin/types/`). En la copia instalada esa carpeta, si el host la crea, no es
gestionada: el instalador no la mira ni la borra (**[V]** si el host la crea ahí, V8-7).

### 3.3 Lista permitida: cerrada por archivo

`$AllowedPattern` (`install.ps1`, con `\z`) y `ALLOWED` (`tools/build_manifest.py`, con `\Z`) siguen siendo
la misma regex (una prueba las compara). Se suma **una alternativa cerrada por mod** con sus rutas exactas
(D58). Para `agent-map`:

```
synclayer/mods/agent-map/(\.claude-plugin/plugin\.json|hooks/hooks\.json|hooks/register\.tsx|types/index\.d\.ts|tsconfig\.json)
```

- Mayúsculas fijas (regla vigente: sin `[A-Za-z]` ni `IgnoreCase`).
- Un archivo nuevo dentro del mod (otro `.tsx`) exige ampliar la alternativa en las dos regex y el conteo:
  es a propósito, como con las skills («decide si se instala»). Un archivo versionado bajo
  `synclayer/mods/` que no casa da exit 1 en `build_manifest.py` (`_GUARDED_PREFIXES` ya incluye
  `synclayer/`).
- `tests/managed_ref.py` suma rutas parecidas que deben rechazarse a `NOT_ALLOWED_PATHS`
  (`synclayer/mods/agent-map/hooks/otro.tsx`, `synclayer/mods/Agent-map/tsconfig.json`,
  `synclayer/mods/agent-map/.claude-plugin/types/tsconfig.json`, `synclayer/mods/x/tsconfig.json`,
  `synclayer/mods/agent-map/tsconfig.json.`, separador `\`, `..`, `:`).
- Alternativa descartada: un patrón genérico por mod (`hooks/[a-z0-9_-]+\.tsx`, etc.). Acepta archivos que
  nadie decidió instalar y obliga a repetir el lookahead de nombres de dispositivo de Windows.

Nombre de mod: se deduce de la ruta (`^synclayer/mods/([a-z][a-z0-9-]{0,31})/`), en `install.ps1`, en
`tools/ui_config.py` y en `tools/sl_cli.py`; no hay una lista de nombres aparte que pueda desincronizarse.

### 3.4 Selección: clave `mods` de la configuración global

**Opciones (D57).**

| Opción | Cómo | A favor | En contra | Veredicto |
|---|---|---|---|---|
| **a. Clave `mods` en `<Target>/synclayer-config.json`** | Lista de nombres; el instalador la lee en la lectura única de la configuración; sin la clave o con `[]` no instala ningún mod | Igual que `level`, `aliases` y `plans_dir`: el instalador es función de repositorio más configuración; `/sl-apply` y la huella ya la cubren (el `etag` de la configuración); quitar un mod es quitarlo de la lista | `tools/ui_config.py`, la UI local y `sl_cli` deben conocer la clave (si no, una configuración con `mods` se vería inválida y `/sl-level N --global` fallaría) | **Recomendada** |
| b. Parámetro `-Mods <nombre>[,<nombre>]` con selección pegajosa en el estado | El estado recuerda lo instalado; sin `-Mods` se actualiza lo que ya estaba | Sólo toca `install.ps1`; un comando para una máquina nueva | El estado (entrada no confiable, «ilegible = ausente») pasa a ser configuración: si se pierde, los mods dejan de actualizarse en silencio; quitar un mod exige otro parámetro; `/sl-apply` no puede seleccionar | Alternativa |
| c. Las dos | `-Mods` además de la clave | Comodidad | Dos fuentes de verdad; reglas de precedencia | Descartada |

**Contrato de la opción a.**

- Forma: `"mods": ["agent-map"]`. Lista JSON de 0 a `ModsMax` (16) nombres, cada uno texto que casa con
  `^[a-z][a-z0-9-]{0,31}\z`, presente entre los mods del manifiesto, sin repetidos, sin `__type`. Un valor
  inválido da exit 1 antes de escribir, también con `-DryRun`, con motivo fijo y sin eco (como `plans_dir`).
- Orden canónico de `serialize_config`: `level`, `aliases`, `plans_dir`, `mods`.
- Sólo global. En modo `-Project`, la configuración del proyecto ya rechaza toda clave salvo `level`
  (`Read-LevelConfig -LevelOnly`; `sl_cli._project_config`): una clave `mods` ahí da exit 1, y se prueba.
  La clave `mods` de la configuración global se acepta y se **ignora** en modo proyecto (ningún mod se
  copia a un proyecto).
- Referencia compartida: `tests/mods_ref.py` con el corpus `MODS_VALID` y `MODS_INVALID` (como
  `plans_ref.py`), que usan `tests/test_install.py` (contra Windows PowerShell 5.1 real) y
  `tests/test_ui_config.py`: los dos lectores deben coincidir.
- Constantes copiadas y atadas por prueba (caso 1 de `tests/test_ui_config.py`): `MODS_MAX` y
  `MOD_NAME_PATTERN` de `ui_config` frente a `$ModsMax` y `$ModNamePattern` de `install.ps1`.

**Flujo en una máquina nueva** (lo documenta T6): clonar; elegir el mod con
`python -I -B tools/sl_cli.py --target <carpeta .claude> mods agent-map` desde el clon, o escribir a mano
`{"mods": ["agent-map"]}`; `install.ps1 -DryRun`; `install.ps1`; pegar la línea que imprime (3.8). Con
SyncLayer ya instalado: `/sl-mods agent-map`, `/sl-dryrun`, `/sl-apply`.

### 3.5 El instalador con mods

Todo en `install.ps1`, con pruebas rojas primero en `tests/test_install.py` (`test_f13t1_*`) sobre un
origen sintético. Las expectativas cuentan `len(origen)`, nunca `mr.MANAGED_FILES`.

- **Paso 1 y Paso 2** validan y verifican **todas** las entradas del manifiesto, también las de mods no
  elegidos: un mod corrupto en el clon da exit 2 aunque no se instale (integridad del origen; se
  documenta).
- **Bloque `# Mods:`** (una sola línea de comentario, ancla nueva de `patch_script`; no empieza por
  `# Paso`), tras `# Planes:` y antes de `# Nivel:` o, si conviene, justo tras la validación de la
  configuración: calcula la lista de trabajo `$workOrder` = entradas base (las que no son de un mod) más
  las de los mods elegidos. Desde el Paso 3, clasificación, plan, respaldo, copia, verificación y estado
  usan `$workOrder`. `Read-State` sigue recibiendo **todas** las rutas del manifiesto (`$ManifestPaths`),
  para que un estado con entradas de mods sea válido.
- **Funciones puras** con autocomprobación, antes de `# Canales de salida` (las pruebas estáticas cortan
  el script ahí): `Get-ModName` (nombre de mod de una ruta o `$null`), `Get-ModsProblem` (validación de
  la clave, motivo fijo), `Get-ModReminder` (texto del recordatorio, 3.8).
- **Salida**: por cada mod elegido, una línea `Mod: <nombre>` tras `Planes:` (no casa con `LINE` de las
  pruebas). Sin mods elegidos la salida es **idéntica byte a byte** a la de antes (golden sobre los
  escenarios de siempre).
- **Sin transformación**: las entradas de mods no pasan por catálogo, alias, carpeta de planes ni nivel
  (`dest` igual a `path`); una prueba sintética con un nombre de rol, `docs/plans/` y `model: opus` dentro
  de `register.tsx` lo fija con control de mutación (como el caso 8 de las skills).
- **Mod quitado de la selección**: las entradas de un estado previo cuyo mod ya no se elige salen como
  `HUERFANO` con una marca propia (`ModOff`), no con la nota «ya no están en el manifiesto». Aviso fijo por
  stdout, uno por mod: `aviso: el mod <nombre> ya no esta seleccionado; sus archivos quedan en
  <ruta>. Para quitarlo, borra esa carpeta a mano y quita su ruta de CLAUDE_CODE_PLUGIN_DIRS.` Nunca se
  abren, respaldan ni borran. El estado nuevo ya no los lista.
- **Exit 3 (`MODIFICADO`) en un archivo de mod**: mismo trato que el resto (sin `-Force` aborta). El texto
  «lleva el cambio al repositorio» sí aplica (el mod vive en el repositorio).
- **Reanálisis y bloqueos**: `Find-Reparse` ya recorre cualquier profundidad (`synclayer/mods/agent-map/
  .claude-plugin/plugin.json` son cinco niveles); `CreateDirectory` ya crea carpetas intermedias. Se prueba
  una junction en `<Target>/synclayer/mods` y en `<Target>/synclayer/mods/agent-map`: exit 1 antes de
  escribir, también con `-DryRun`.
- **Modo proyecto**: ninguna entrada de mod entra en `$workOrder`; prueba explícita.
- `.SYNOPSIS`, comentarios de conteo y `StaleCountComments` al día. ASCII puro, sin BOM, mensajes sin
  acentos.

### 3.6 El mod `agent-map` en el repositorio

Archivos (cinco, copiados **por archivo**, nunca con comodines, desde `~/.claude/my-mods/agent-map/`):
`.claude-plugin/plugin.json`, `hooks/hooks.json`, `hooks/register.tsx`, `types/index.d.ts`,
`tsconfig.json`. No se copia `.claude-plugin/types/`.

Cambios al importarlo:

- **Comando (D59)**: `$.command.register` se llama dos veces, con `sl-agent-map` y
  `synclayer-agent-map`, y hay un manejador `command.run` para cada uno (o uno compartido si la API lo
  admite). La descripción dice que es un mod de SyncLayer. El nombre del plugin en `plugin.json` y la
  clave de estado (`plugin: 'agent-map'` de los `atom` y la interfaz `PluginState` de `types/index.d.ts`)
  **no cambian**: así se intenta conservar el historial del almacén (**[V]**: el `<id>` puede depender de la
  ruta; V8-3).
- **Revisión de datos personales**: hoy el mod no trae nombres, correos ni rutas personales (lee `USERPROFILE`
  o `HOME` en tiempo de ejecución). Una prueba lo fija (rutas del tipo `C:\Users\<x>`, `/Users/`, `/home/`, el
  nombre del usuario actual tomado del entorno en tiempo de prueba, nunca como literal).
- **Nombres de agente**: `register.tsx` trae los nueve nombres vigentes (tabla de colores, escritores y
  agentes con guarda). Es un dato duplicado, como `assets/brand/src/agents_data.py`: una prueba lo ata a
  `tests/names.py` (`ROLES`, `GUARDED`) y al frontmatter de `agents/*.md` (escritores = agentes con `Edit` o
  `Write`). Con alias, el panel no reconoce el rol (sin color ni marca): límite documentado (D60).
- **Caracteres**: el mod usa símbolos no ASCII a propósito (spinner braille, barras, ✓, ✗, ⚠, 🛡, ✎) y
  textos con tilde. Se permite UTF-8 sin BOM (D64); `NoHiddenChars` de `tests/test_ui_static.py` amplía su
  recorrido a `synclayer/mods/` (sin bidi, ancho cero ni controles). El hash canónico trata bytes: no
  cambia nada.
- **Lo que hace el mod** (para `hector`): registra el comando y abre el panel; cada 3 s lee
  `~/.claude/synclayer-config.json`, `~/.claude/synclayer-manifest.json` y
  `<cwd>/.claude/synclayer-config.json` (sólo lectura, tolerante); escucha `tool.call` de `Bash` (guarda en
  memoria los primeros 60 caracteres de los comandos en segundo plano) y `session.append` (busca el fin de
  una tarea con una regex); persiste en `$.store` sólo `hist` (etiqueta, tipo, modelo, tokens y tiempos de
  los agentes, hasta 100 filas). No hace peticiones de red ni escribe archivos.

- **Criterio de «colgado» (cambio del 2026-12-10, hecho en `~/.claude/my-mods/`, aún no importado al
  repositorio; vale para `agent-map` y para `sl-band`)**: la duración de la última corrida ya no decide. Antes
  un agente pasaba a rojo con más de 2,5 veces el p80 de la duración típica de su rol y una tarea grande salía
  colgada sin estarlo. Ahora: rojo sólo por inactividad (silencio de más de 3 veces el silencio típico del rol,
  o `stuck_idle_minutes` si está fijado en `synclayer-mods.json`); la duración total no pone rojo ni amarillo
  salvo que se fije `stuck_minutes`. Señal de vida: tokens nuevos o cambio del `mtime` de
  `<transcriptPath sin .jsonl>/subagents/agent-<id>.jsonl` (`$.fs.stat`; `transcriptAt` en `sl-band`, un bloque
  dentro del ciclo en `agent-map`). Proceso hijo vivo: `loadWork` corre un script de PowerShell (`WORK_PS`) y deja
  la variable `WORK`; con procesos de más de 15 s bajo una shell de la sesión (`bash`, `sh`, `powershell`,
  `pwsh`) el silencio da amarillo y no rojo. `sl-band` lo ejecuta cada 15 s; `agent-map`, en cada ciclo. El
  mensaje de alerta dice «without activity». Consecuencia para M4: el mod ahora usa `$.fs.stat` y lanza un
  proceso (PowerShell), lo que contradice «ninguna de proceso» y «No hace ... ni escribe archivos» de este
  apartado: ajustar el verificador y el texto para `hector` antes de importar. Sólo Windows.

Pruebas estáticas nuevas en `tests/test_mods.py` (en `PARAMETRIZED` de `tests/test_rename.py`: ningún nombre
de agente como literal; usa `names as nm`):

- M1. La carpeta del repositorio tiene exactamente los cinco archivos; `plugin.json` es JSON con claves de
  lista cerrada (`name`, `version`, `description`, `types`) y `name` igual a `agent-map`; `hooks.json`
  lista módulos que existen dentro del mod.
- M2. `register.tsx` registra `sl-agent-map` y `synclayer-agent-map`, maneja `command.run` de los dos y no
  registra el nombre viejo `agent-map` como comando (la clave de estado sí puede llamarse así).
- M3. Sin rutas personales ni el nombre del usuario actual; sin BOM; UTF-8 válido; sin caracteres ocultos.
- M4. Lista de capacidades de la API usadas (`$.fs.read`, `$.env.get`, `$.store.get`, `$.store.set`,
  `$.agent.list`, `$.ui.*`, `$.clock.*`, `$.session.cwd`, `$.command.register`): ninguna de escritura de
  archivos, red ni procesos. Verificador sobre el texto con mutantes ejecutados: defensa en profundidad, se
  esquiva (no es un control).
- M5. Tabla de roles atada a `tests/names.py` y al frontmatter (falla si se añade, quita o renombra un
  agente sin tocar el mod).

### 3.7 Desinstalar

El instalador nunca borra. Quitar un mod: sacarlo de `mods` (`/sl-mods agent-map -`), aplicar (el plan lo
muestra como `HUERFANO` con el aviso de 3.5), borrar a mano `~/.claude/synclayer/mods/<nombre>/` y quitar la
entrada de `CLAUDE_CODE_PLUGIN_DIRS`. Si se borra la carpeta pero el mod sigue elegido, la siguiente
instalación lo reescribe (`NUEVO`). Si se quita la variable pero no la carpeta, el mod no carga. Se
documenta en «Límites del instalador» y en la sección nueva del README.

### 3.8 El recordatorio de la variable de entorno

SyncLayer no escribe la configuración de VS Code. Tras el plan (también con `-DryRun`), si hay algún mod
elegido, el instalador imprime un bloque fijo (`Get-ModReminder`):

```
Para cargar los mods en VS Code, la configuracion de usuario claudeCode.environmentVariables debe incluir:
  {"name": "CLAUDE_CODE_PLUGIN_DIRS", "value": "<ruta instalada, con las barras escapadas para JSON>"}
SyncLayer no escribe esa configuracion. Reinicia las sesiones despues de cambiarla.
```

- La ruta es la de la copia instalada bajo `-Target`, con `\` duplicada (JSON). Pasa por `Format-Safe`.
- Con un solo mod elegido, una ruta. Con más de uno, cada ruta en su línea y la frase fija «con mas de un mod,
  la forma de juntarlos en la variable no esta verificada» hasta que V8-1 la resuelva (entonces una tarea
  posterior fija el separador).
- Si `-Target` no es `~/.claude`, el bloque lo advierte (la ruta igual se imprime).
- Por `/sl-dryrun` y `/sl-apply` la salida llega filtrada por `sl_cli` (la ruta del destino aparece como
  `<destino>` y la carpeta personal como `<home>`, contrato de la Fase 8): el usuario ve la forma, no la ruta
  exacta para pegar. `sl_cli mods` con `--show-paths` y `install.ps1` directo la dan exacta. Se documenta.
- `/sl-status` añade una línea `Mods:` (3.10) que recuerda la variable sin la ruta.

### 3.9 Configuración en la UI local y en `sl_cli`

**`tools/ui_config.py` (T2).** `KEYS` pasa a `("level", "aliases", "plans_dir", "mods")`.
`read_manifest` devuelve además los nombres de mod (sin romper a quien desempaqueta dos valores: función
nueva `read_mod_names` o tercer valor con todos los llamadores ajustados; lo decide el task con `grep`).
`validate_config` valida `mods` con motivos nuevos de lista cerrada (`not_list`, `not_text`, `bad_shape`,
`unknown_mod`, `duplicate_mod`, `too_many`, `type_marker`), campos `mods` y `mods.<i>`, sin eco.
`serialize_config` la escribe en último lugar.

**UI local (D62).** La página no edita `mods`, pero **no puede perderla**: hoy `POST /api/config/save`
admite sólo `level`, `aliases`, `plans_dir`, `etag` y `replace_invalid`, y `write_config` escribe lo que
recibe. Propuesta: `_save` lee la configuración actual con `read_config`, exige que su `etag` sea el del
cuerpo (si no, 409 `conflict`, como hoy) y conserva la clave `mods` de lo leído. `app.js` suma a `REASONS`
los motivos nuevos (contrato: cubre todos los de `ui_config`). Alternativas: que la página reenvíe `mods`
tal cual (cambia `API_ROUTES` y la página) o casillas para elegir mods (una unidad más).

**`sl_cli` (T4).** Subcomando `mods` (global siempre; `--global` se acepta y no cambia nada; sin proyecto):

- `mods`: lista los mods del manifiesto con `seleccionado` o `no seleccionado` e `instalado`, `no instalado`
  o `desconocido` (según las entradas del estado global), y la frase de la variable; con `--show-paths`, la
  línea exacta de 3.8.
- `mods NOMBRE`: lo añade a la selección. `mods NOMBRE -`: lo quita. Una sola `write_config` (la de
  `_commit`), nunca reemplaza un archivo inválido, conserva las demás claves; «Sin cambios» si ya estaba (o
  no estaba). Imprime `Alcance: global`, `Cambiado: mods = [...]` y `Pendiente de aplicar (global): usa
  /sl-dryrun --global y /sl-apply --global`.
- Nombre desconocido o mal formado: exit 2 sin eco. Configuración inválida: exit 1.
- `status`: línea `Mods: <lista>` (o `ninguno`) con lo configurado y lo instalado, sólo si el manifiesto
  trae algún mod.
- El conjunto de códigos de salida literales no cambia (`CodeTruth`).
- `synclayer/launcher.py`: `SUBCOMMANDS` suma `mods` (sus valores caben en el alfabeto `[a-z0-9_/-]`). Es un
  archivo gestionado: se regenera el manifiesto.

**Skills (T5).** `tools/commands_src/mods.md` y las gemelas `skills/sl-mods/SKILL.md` y
`skills/synclayer-mods/SKILL.md`, con `disable-model-invocation: true` (escriben), `argument-hint:
"[NOMBRE | NOMBRE -]"`, el fragmento común, plazo `timeout: 180000`, y el recordatorio de que SyncLayer no
escribe la configuración de VS Code. `SKILL_VERBS` suma `mods`; las dos regex de la lista permitida suman
`mods` a la alternativa de skills. Base: 31 gestionados, árbol por defecto de 33.

### 3.10 Conteos

| Constante (`tests/managed_ref.py`) | Hoy | Tras T3 | Tras T5 | Significado |
|---|--:|--:|--:|---|
| `MANAGED_FILES` | 29 | 29 | 31 | Lo que escribe una instalación **por defecto** (sin mods) |
| `MOD_FILES` (nueva) | | 5 | 5 | Archivos del mod `agent-map` |
| `MANIFEST_FILES` (nueva) | | 34 | 36 | Entradas de `install-manifest.json` (literal; una prueba comprueba que es la suma) |
| `INSTALLED_TREE` | 31 | 31 | 33 | Árbol por defecto (más estado y puntero) |
| `INSTALLED_TREE_WITH_MODS` (nueva) | | 36 | 38 | Árbol con `agent-map` elegido |
| `SKILL_VERBS` | 8 | 8 | 9 | Con `mods` |
| `MOD_PATHS` (nueva) | | 5 rutas | 5 rutas | Rutas exactas del mod |

T3 audita los 46 usos de `MANAGED_FILES` e `INSTALLED_TREE` en `tests/` y los clasifica: «entradas del
manifiesto» pasan a `MANIFEST_FILES`; «instalación por defecto» se quedan. `ManagedCountLiterals`
(`tests/test_manifest.py`) se amplía a las constantes nuevas. Alternativa descartada: cambiar el
significado de `MANAGED_FILES` a «entradas del manifiesto» (rompe en silencio todas las pruebas de punta a
punta que cuentan `NUEVO`).

### 3.11 Interacción con alias, niveles, carpeta de planes y huella

- Alias, carpeta de planes y nivel no tocan los archivos de mods (3.5). `INVENTORY` de
  `tests/test_aliases.py` no cambia (sólo mira reglas y guía). La validación de alias contra rutas del
  manifiesto (`manifest_collision`, V8 de la Fase 4) ya ve las rutas de mods y no colisiona (no están bajo
  `agents/`).
- La huella de `apply` ya ata el `etag` de la configuración y el hash del manifiesto: elegir o quitar un mod
  cambia la huella. No hace falta cambio.
- El reporte de uso no cambia.

### 3.12 Documentación

- README: sección nueva «Mods» (qué es un mod, `agent-map`, cómo elegirlo, la línea de VS Code, qué carga y
  qué lee, cómo quitarlo, lo verificado y lo no verificado con la marca), con su entrada en el índice;
  «Instalación» (conteos, `Mod:`, el recordatorio), «Límites del instalador» (Paso 2 verifica todos los
  mods, desinstalar a mano, código que Claude Code ejecuta, la variable apunta a la copia instalada),
  «Comandos» y «Límites de los comandos» (`/sl-mods`, la ruta filtrada), «Estructura», «Pruebas» y la línea
  de tiempo.
- `docs/agentes.md` (gestionado y transformado: usa `<nombre>` y `<alias>`, sin nombres de rol ni el literal
  de la carpeta de planes por defecto): apartado corto «Mods opcionales» y `/sl-mods` en «Comandos»;
  regenerar el manifiesto. `rules/agentes.md` **no** cambia (su sección de configuración está en el tope de
  15 líneas).
- `docs/verificacion-en-real.md`: sección nueva «V8: mods» con las comprobaciones de 7 y su fila en el
  registro (la prueba `tests/test_phase12_verif.py` se amplía en el mismo cambio).
- `CLAUDE.md` (bullets de la Fase 14, contratos con las pruebas, comandos), `HISTORY.md`, `PLAN.md`, backlog.

## 4. Tareas

Reglas (las de las Fases 8 a 12): prueba roja primero (en `install.ps1`, en `tests/test_install.py`);
destinos, `HOME` y `USERPROFILE` siempre temporales; anclas de `install.ps1` sin mover; manifiesto
regenerado con cada cambio de un archivo gestionado; un `sindri` fresco por tarea y después `salomon`, con
`hector` donde se indica; commits sin etiquetas de coautoría; ningún agente corre la suite completa salvo
`anubis` en el cierre; ningún agente termina con tareas de fondo vivas; `tests.test_install` y
`tests.test_sl_cli` se corren por clases o tandas. **Todo secuencial** (D12 heredada): T1 a T5 comparten
`tests/managed_ref.py` o la lista permitida o `tools/sl_cli.py`; todas comparten `PLAN.md` y el README. En
teoría T2 y T3 tocan archivos casi disjuntos (salvo `tests/test_rename.py` y el avance), pero no se
paralelizan.

### Paso previo (sesión principal; no cuenta como unidad)

- El propietario confirma o cambia D55 a D66.
- `hermes` busca en la documentación oficial de Claude Code y devuelve con fuente: `CLAUDE_CODE_PLUGIN_DIRS`
  (varias rutas, separador, carpeta padre), `--plugin-dir`, la estructura de un plugin con `register.tsx`,
  `$.command.register` (varios comandos por plugin, nombres admitidos, colisión con skills) y el nombre del
  archivo de `$.store`. Lo que no esté documentado queda **[V]**. No cambia el diseño salvo que contradiga
  el supuesto 2.
- Alta de la fase en `PLAN.md` y en el README: fila «13. Mods opcionales», 0 de 7; el global se recalcula
  (4.6). Rama `feat/mods-opcionales` desde `main`.
- El propietario confirma qué copia del mod es la buena (`~/.claude/my-mods/agent-map/`) y que no tiene
  cambios sin guardar en otra.

### Frente A: instalador y configuración

#### T1. `install.ps1`: clave `mods`, lista de trabajo y recordatorio — tamaño L — revisión de seguridad

- **Objetivo:** 3.3 (las dos regex), 3.4 (lectura y validación en el instalador), 3.5, 3.7 (aviso de mod
  quitado), 3.8.
- **Archivos:** `install.ps1`, `tools/build_manifest.py` (`ALLOWED` y su comentario),
  `tests/test_install.py`, `tests/test_manifest.py` (sincronía de las regex), `tests/managed_ref.py` (sólo
  `NOT_ALLOWED_PATHS` y `MOD_PATHS`), `tests/mods_ref.py` (nuevo: corpus y referencia).
- **Pasos:**
  1. Pruebas rojas con un origen sintético que incluye los cinco archivos del mod con contenido falso:
     M-I1 sin la clave, sin cambio byte a byte (golden de los escenarios de siempre); M-I2 `mods` válido
     instala las cinco rutas y escribe el estado con ellas; M-I3 cada caso de `MODS_INVALID` da exit 1 con
     `-DryRun`, sin escribir nada y sin eco; M-I4 mod quitado da `HUERFANO` con el aviso propio, sin tocar el
     archivo; M-I5 no transformación (rol, `docs/plans/`, `model:` dentro del mod quedan iguales); M-I6
     junction en `synclayer/mods` y en la carpeta del mod: exit 1; M-I7 modo `-Project` con `mods` en la
     global: ninguna ruta de mod en el proyecto; `mods` en la configuración del proyecto: exit 1; M-I8
     recordatorio: una ruta escapada para JSON, aviso con `-Target` no personal, frase de más de un mod;
     M-I9 `MODIFICADO` en un archivo de mod: exit 3 y `-Force` respalda; M-I10 la regex de los dos lados
     acepta `MOD_PATHS` y rechaza `NOT_ALLOWED_PATHS`.
  2. Implementar: constantes `$ModsMax` y `$ModNamePattern` junto a `$PlansDirDefault`; `mods` en la lista
     cerrada de claves de la configuración; funciones puras antes de `# Canales de salida`; bloque
     `# Mods:` de una línea; `$workOrder`; aviso y recordatorio.
  3. Verde; comentarios de conteo y `.SYNOPSIS`.
- **Pruebas:** de `tests.test_install`, las clases `test_f13t1_*`, las estáticas (ASCII, anclas,
  `StaleCountComments`), y por muestreo las de alias, planes, niveles y modo proyecto (`test_f4t6_*`,
  `test_f5t4_*`, `test_f9t1_*`); `tests.test_manifest`; `tests.test_rename`.
- **Aceptación:**
  - M-I1 a M-I10 pasan; sin la clave `mods` la salida y los bytes son idénticos a la base;
  - `python -B tools/build_manifest.py --check` sale con 0 (el manifiesto real no cambia: aún no hay mods
    versionados);
  - `install.ps1` ASCII sin BOM; las anclas `# Paso N:`, `# Alias:`, `# Planes:`, `# Origen:` y
    `$LegacyRoles` sin mover;
  - ninguna ruta de escritura nueva fuera de `<Target>/synclayer/mods/<nombre>/`.
- **Dependencias:** paso previo. **Revisa:** `salomon` y `hector` (entrada no confiable nueva, rutas nuevas
  de escritura, código que Claude Code ejecutará).

#### T2. `ui_config`, UI local: la clave `mods` — tamaño M — revisión de seguridad

- **Objetivo:** 3.9, primera y segunda parte.
- **Archivos:** `tools/ui_config.py`, `tools/ui_server.py` (`_save`), `tools/ui_static/app.js` (`REASONS`),
  `tests/test_ui_config.py`, `tests/test_ui_api.py`, `tests/test_ui_static.py`, `tests/mods_ref.py`.
- **Pasos:** pruebas rojas (M-C1 corpus compartido: `validate_config` coincide con `install.ps1`; M-C2
  orden canónico de `serialize_config`; M-C3 constantes atadas al script; M-C4 un guardado de la UI con una
  configuración que trae `mods` la conserva; con `etag` distinto, 409 sin escribir; M-C5 `REASONS` cubre
  los motivos nuevos; M-C6 `level N --global` de `sl_cli` sobre una configuración con `mods` la conserva);
  implementar; verde.
- **Pruebas:** `tests.test_ui_config`, `tests.test_ui_api`, `tests.test_ui_static`, de `tests.test_sl_cli`
  las clases de escritura de la configuración (`level`, `alias`, `plans`).
- **Aceptación:** M-C1 a M-C6 pasan; `app.js` sigue ASCII y sin `\r`; ninguna respuesta repite un valor
  recibido; `API_ROUTES` sin cambio (salvo que el propietario elija la alternativa de D62).
- **Dependencias:** T1 (corpus). **Revisa:** `salomon` y `hector` (entrada de usuario, API local).

### Frente B: el mod

#### T3. `agent-map` en el repositorio y en el manifiesto — tamaño M — revisión de seguridad

- **Objetivo:** 3.2, 3.6, 3.10 (hasta T3).
- **Archivos:** `synclayer/mods/agent-map/` (cinco archivos nuevos), `.gitignore` del repositorio,
  `install-manifest.json` (regenerado), `tests/managed_ref.py` (`MOD_FILES`, `MANIFEST_FILES`,
  `INSTALLED_TREE_WITH_MODS`), `tests/test_mods.py` (nuevo), `tests/test_rename.py` (`PARAMETRIZED`),
  `tests/test_ui_static.py` (`NoHiddenChars`), `tests/test_manifest.py`, las pruebas que usan
  `MANAGED_FILES` o `INSTALLED_TREE` según la auditoría de 3.10, `tests/test_sl_launcher.py`
  (`Case41InstalledEndToEnd`).
- **Pasos:**
  1. Pruebas rojas M1 a M5 y de punta a punta M-E1 (repositorio real sin `mods`: `NUEVO` = `MANAGED_FILES`,
     ningún archivo bajo `synclayer/mods/`), M-E2 (con `{"mods": ["agent-map"]}`: `NUEVO` = `MANAGED_FILES`
     más `MOD_FILES`, árbol `INSTALLED_TREE_WITH_MODS`, bytes iguales al origen canónico), M-E3 (reinstalar:
     todo `IGUAL`, sin escritura), M-E4 (quitar el mod: cinco `HUERFANO` con el aviso, archivos intactos).
  2. Copiar los cinco archivos por archivo; renombrar el comando (D59); revisar datos personales; entrada de
     `.gitignore`; regenerar el manifiesto; auditar y ajustar los usos de los conteos.
  3. Verde.
- **Pruebas:** `tests.test_mods`, `tests.test_manifest`, `tests.test_rename`, de `tests.test_ui_static` la
  clase `NoHiddenChars`, de `tests.test_sl_launcher` la clase `Case41InstalledEndToEnd`, y las clases de
  `tests.test_install` que cuentan archivos.
- **Aceptación:**
  - M1 a M5 y M-E1 a M-E4 pasan; `python -B tools/build_manifest.py --check` sale con 0;
  - `git ls-files synclayer/mods` lista exactamente `MOD_PATHS`;
  - ningún archivo del mod trae rutas personales ni el nombre del usuario; ningún nombre de agente como
    literal en `tests/test_mods.py`;
  - una instalación por defecto del repositorio real escribe lo mismo que antes de la fase.
- **Dependencias:** T1 y T2. **Revisa:** `salomon` y `hector` (cadena de suministro: código que entra al
  conjunto gestionado y que Claude Code ejecuta en cada sesión; lo que lee y persiste el mod).
- **Aviso:** desde aquí el clon trae el mod; sólo llega a `~/.claude` si el propietario lo elige y
  reinstala.

### Frente C: comandos

#### T4. `sl_cli mods`, línea de `status` y lanzador — tamaño M — revisión de seguridad

- **Objetivo:** 3.9, tercera parte.
- **Archivos:** `tools/sl_cli.py`, `synclayer/launcher.py` (`SUBCOMMANDS`), `install-manifest.json`
  (regenerado), `tests/test_sl_cli.py`, `tests/test_sl_launcher.py`, `tests/test_phase8_readme.py` y la
  tabla de subcomandos del README (ajuste mínimo: `CodeTruth` y `SUBCOMMANDS` salen del código).
- **Pasos:** pruebas rojas (M-S1 `mods` sin argumento lista sin escribir ni lanzar procesos; M-S2 `mods
  agent-map` y `mods agent-map -` escriben con una sola `write_config` y conservan las demás claves; «Sin
  cambios» sin escribir; M-S3 nombre desconocido o mal formado: exit 2 sin eco; configuración inválida:
  exit 1; M-S4 `--show-paths` da la línea exacta; sin él, ninguna ruta; M-S5 `status` con y sin mods en el
  manifiesto; M-S6 `AuditedBehavior`: el único evento de escritura es el temporal y su reemplazo; M-S7 el
  lanzador acepta `mods`, `mods agent-map`, `mods agent-map -` y rechaza `--target`); implementar; verde.
- **Pruebas:** de `tests.test_sl_cli` las clases de gramática, escritura, `status` y verificadores; de
  `tests.test_sl_launcher` `Case40Arguments` y `Case41InstalledEndToEnd`; `tests.test_phase8_readme`.
- **Aceptación:** M-S1 a M-S7 pasan; el conjunto de códigos de salida literales no cambia; ningún `os.unlink`
  nuevo; `python -B tools/build_manifest.py --check` sale con 0 tras regenerar.
- **Dependencias:** T3. **Revisa:** `salomon` y `hector` (escritura de la configuración, argumentos del
  lanzador, salida hacia el modelo).

#### T5. Skills `/sl-mods` y `/synclayer-mods` — tamaño M — revisión de seguridad

- **Objetivo:** 3.9, cuarta parte; 3.10 (conteos finales).
- **Archivos:** `tools/commands_src/mods.md` (nuevo), `tools/build_commands.py` (`LAUNCHER_COMMANDS`),
  `skills/sl-mods/SKILL.md` y `skills/synclayer-mods/SKILL.md` (generadas, nunca a mano), `install.ps1` y
  `tools/build_manifest.py` (`mods` en la alternativa de skills de las dos regex, con prueba roja en
  `tests/test_install.py`), `install-manifest.json`, `tests/managed_ref.py` (`SKILL_VERBS`, conteos),
  `tests/test_commands.py`, y el texto mínimo de README o `docs/agentes.md` que fijen las pruebas de
  documentación de las Fases 8 a 10 (tabla de comandos).
- **Pasos:** pruebas rojas (frases fijadas: no escribe la configuración de VS Code, `/sl-dryrun` y
  `/sl-apply` después, plazo, primer plano, argumentos como dato; gemelas que difieren sólo en el nombre);
  plantilla; `python -B tools/build_commands.py`; `python -B tools/build_manifest.py`; verde.
- **Pruebas:** `tests.test_commands`, `tests.test_manifest`, `tests.test_phase8_docs`,
  `tests.test_phase8_readme`, `tests.test_phase10_docs`, de `tests.test_sl_launcher`
  `Case41InstalledEndToEnd`, de `tests.test_install` la sincronía de las regex y las de conteo, de
  `tests.test_ui_static` `NoHiddenChars`.
- **Aceptación:** `build_commands.py --check` y `build_manifest.py --check` salen con 0; 18 skills; 31
  gestionados por defecto, 36 entradas, árbol por defecto de 33 y de 38 con el mod; skills ASCII, LF;
  `rules/agentes.md` sin diff.
- **Dependencias:** T4. **Revisa:** `salomon` y `hector` (texto que gobierna una orden que escribe).
- **Aviso:** las skills nuevas sólo llegan a `~/.claude/skills/` al reinstalar.

### Frente D: documentación y cierre

#### T6. Documentación y guía V8 — tamaño M — revisión de seguridad (procedimientos)

- **Objetivo:** 3.12.
- **Archivos:** `README.md`, `docs/agentes.md` (y manifiesto regenerado), `docs/verificacion-en-real.md`,
  `tests/test_phase13_docs.py` (nuevo, en `PARAMETRIZED`), `tests/test_phase12_verif.py` (sección V8),
  `CLAUDE.md`, `HISTORY.md`, `PLAN.md`, backlog.
- **Pasos:** `anubis` escribe la prueba en rojo (títulos exactos `## Mods` y su ancla en el índice; frases
  exigidas: la variable, «SyncLayer no escribe», la copia instalada, desinstalar a mano, Paso 2 verifica
  todos los mods, la marca de no verificado en cada punto de V8; sin promesas, porcentajes, rutas personales
  ni nombres anteriores; conteos nuevos y ninguno viejo fuera de la línea de tiempo); `shakespeare` redacta;
  verde.
- **Pruebas:** `tests.test_phase13_docs`, `tests.test_phase12_verif`, `tests.test_phase6_docs` (caso 22),
  `tests.test_aliases` (`INVENTORY` sin cambio en `docs/agentes.md` salvo lo previsto), `tests.test_manifest`,
  `tests.test_rename`.
- **Aceptación:** la prueba nueva pasa; ninguna frase dice verificado algo de V8; la guía V8 trae copia de
  seguridad de la configuración de VS Code antes de editarla y cómo deshacer; el registro nace vacío.
- **Dependencias:** T5. **Revisa:** `salomon` y `hector` (procedimientos sobre la configuración real de VS
  Code y la instalación real).

#### Cierre (lo coordina la sesión principal; cuenta como una unidad)

Un solo agente que escribe a la vez; en este orden:

- **C1. `anubis`:** suite completa con la salida a la vista, sola, con tope duro; casos M-I, M-C, M, M-E y
  M-S cubiertos; recuento nuevo para `CLAUDE.md` y el README.
- **C2. `hector`** sobre T1 a T6: instalador, configuración, el mod como cadena de suministro, comandos y
  procedimientos.
- **C3. `salomon`** sobre el cambio completo contra `main`.
- **C4.** `shakespeare` ajusta lo que C1 a C3 dejen pendiente; memoria del proyecto por la sesión principal.
  Los Critical o Important los corrige `sindri` y los vuelve a revisar quien los encontró.
- **V8 (propietario; fuera del conteo):** reinstalar con el mod elegido, cambiar la variable de
  `~/.claude/my-mods/agent-map` a la copia instalada, comprobar los dos comandos y el historial, y anotar el
  registro. Después, borrar a mano la copia vieja de `my-mods` si ya no se usa.

### 4.6 Unidades y aritmética

La Fase 14 tiene **7 unidades**: T1 a T6 y el cierre. El paso previo y V8 no cuentan.

| Frente | Unidades |
|---|---|
| A. Instalador y configuración | 2 (T1, T2) |
| B. El mod | 1 (T3) |
| C. Comandos | 2 (T4, T5) |
| D. Documentación y cierre | 2 (T6, cierre) |

La fase se suma al plan general con el mismo peso: trece fases. Con las fases 1 a 12 al 100 %
(supuesto 1), global = (1200 + 100 × k ÷ 7) ÷ 13.

| k | Fase 14 | Cuadros | Global | Mostrado | Cuadros |
|--:|--:|--:|--:|--:|--:|
| 0 | 0 % | 0 | 1200 ÷ 13 = 92,31 % | 92 % | 9 |
| 1 | 14,29 % (14 %) | 1 | 1214,29 ÷ 13 = 93,41 % | 93 % | 9 |
| 2 | 28,57 % (29 %) | 3 | 1228,57 ÷ 13 = 94,51 % | 95 % | 9 |
| 3 | 42,86 % (43 %) | 4 | 1242,86 ÷ 13 = 95,60 % | 96 % | 10 |
| 4 | 57,14 % (57 %) | 6 | 1257,14 ÷ 13 = 96,70 % | 97 % | 10 |
| 5 | 71,43 % (71 %) | 7 | 1271,43 ÷ 13 = 97,80 % | 98 % | 10 |
| 6 | 85,71 % (86 %) | 9 | 1285,71 ÷ 13 = 98,90 % | 99 % | 10 |
| 7 | 100 % | 10 | 1300 ÷ 13 = 100,00 % | 100 % | 10 |

Al dar de alta la fase el global baja de 100 % a 92 %: es lo esperado al sumar una fase. Por frente:
A, C y D = 0, 50 % o 100 % (0, 5 y 10 cuadros); B = 0 o 100 %.

Si la Fase 12 no estuviera cerrada al dar de alta esta (contra el supuesto 1), global =
(1100 + 100 × k12 ÷ 8 + 100 × k ÷ 7) ÷ 13; con k12 = 6 y k = 0, 1175 ÷ 13 = 90,38 % (90 %).

Si el propietario quita `/sl-mods` (D61), la fase tiene 5 unidades (T1, T2, T3, T6 y el cierre; T4 queda
reducida a la línea `Mods:` de `status` dentro de T3) y global = (1200 + 100 × k ÷ 5) ÷ 13: 92,31 %,
93,85 %, 95,38 %, 96,92 %, 98,46 % y 100 %.

## 5. Riesgos

| Riesgo | Mitigación |
|---|---|
| Un cambio malicioso o erróneo en el repositorio llega al mod y se ejecuta en cada sesión con los permisos del usuario | Opt-in (sin `mods` no se instala); la variable apunta a la copia instalada, no al clon: hace falta reinstalar, y el plan muestra `NUEVO` o `ACTUALIZAR` por archivo; hash por archivo y verificación posterior; `hector` en T1, T3 y C2; el README dice que el manifiesto da integridad, no autenticidad |
| Una instalación por defecto empieza a escribir archivos nuevos | M-I1 y M-E1: sin la clave, bytes y salida idénticos a la base; `MANAGED_FILES` mantiene el significado «por defecto» |
| Una configuración con `mods` rompe `/sl-level --global`, `/sl-alias`, `/sl-plans` o la UI (clave desconocida) | T2 antes de que existan mods en el manifiesto; M-C6; corpus compartido con el instalador |
| La UI local borra `mods` al guardar | `_save` la conserva bajo el mismo `etag` (M-C4) |
| El instalador y `ui_config` aceptan cosas distintas en `mods` | `tests/mods_ref.py` compartido y prueba cruzada con PowerShell real (M-C1) |
| Cambiar `MANAGED_FILES` de significado rompe pruebas en silencio | Constantes nuevas y auditoría explícita de los 46 usos en T3 (3.10) |
| Las dos regex de la lista permitida divergen | Prueba de sincronía existente (`tests/test_manifest.py`) y M-I10 |
| Se versiona por error `.claude-plugin/types/` o una copia con datos personales | `.gitignore`; `build_manifest.py` da exit 1 ante un archivo ajeno bajo `synclayer/`; M1 y M3 |
| El historial del panel se pierde al cambiar de ruta | Se conserva el nombre del plugin (D59); si el `<id>` depende de la ruta, se acepta la pérdida (dato de bajo valor) y se documenta; V8-3 |
| Dos copias del mod cargadas a la vez (la de `my-mods` y la instalada) | El recordatorio y la guía V8 dicen que la variable apunta sólo a la copia instalada; V8-9 |
| La variable no admite varias rutas y un segundo mod no carga | Hoy hay un solo mod; la frase de 3.8 lo marca sin verificar; V8-1 decide antes de sumar un segundo mod |
| El mod no reconoce agentes con alias | Límite documentado (D60); prueba M5 mantiene la tabla al día con los nombres vigentes |
| `register.tsx` deja de cargar con un cambio no probable en la suite (sin TypeScript en las pruebas) | Pruebas estáticas M1 a M5; V8-2 en real antes de dar el mod por bueno; el propietario lo usa hoy tal cual |
| Las rutas del recordatorio llegan filtradas por `/sl-apply` y no se pueden pegar | `sl_cli mods --show-paths` e `install.ps1` directo las dan exactas; documentado en «Límites de los comandos» |
| Un mod corrupto en el clon bloquea la instalación de quien no lo usa (exit 2) | Es la regla de integridad del origen; documentado; el remedio es el mismo que para cualquier archivo del clon |
| Quitar un mod no lo quita del disco | Aviso propio de `HUERFANO`; 3.7 en el README; el instalador nunca borra |
| La suite completa falla por memoria si corre junto a procesos pesados | C1 la corre sola, con tope duro |

## 6. Decisiones

### 6.1 Ya decididas

- Renombrar el comando del mod a la familia SyncLayer, que SyncLayer guarde e instale los mods y que la
  instalación de mods sea opcional (propietario, 2026-12-09).
- El instalador no escribe `settings.json` ni la configuración de VS Code; no se publica en
  `PublishPlugin` en esta fase (propietario).
- Heredadas: todo secuencial (D12); el instalador nunca borra; huella en `apply` (Fase 8).

### 6.2 Preguntas abiertas (propuestas de este plan; el propietario confirma antes de empezar)

| | Propuesta | Alternativa | Efecto si cambia |
|---|---|---|---|
| **D55** | Diseño A: el repositorio guarda los mods e `install.ps1` los instala como archivos gestionados | Diseño B: `marketplace.json` y `/plugin install` | Con B, la fase se reduce a importar el mod y documentar; depende de V8-6 sin verificar |
| **D56** | Repositorio `synclayer/mods/<nombre>/`, igual a la ruta instalada | Raíz `mods/<nombre>/` con traducción de ruta | La alternativa rompe `path` igual a destino y toca `Read-State` y la copia inversa |
| **D57** | Selección por la clave `mods` de `synclayer-config.json` (global) | `-Mods` en `install.ps1` con selección pegajosa en el estado, o las dos | Con `-Mods` solo: T2 se reduce, T4 y T5 desaparecen o cambian; el estado pasa a ser fuente de configuración |
| **D58** | Lista permitida cerrada por archivo (cinco rutas exactas por mod) | Patrón por mod con formas de archivo | Con el patrón, un `.tsx` nuevo entra sin tocar las regex |
| **D59** | Comandos `/sl-agent-map` y `/synclayer-agent-map`; nombre del plugin y clave de estado siguen siendo `agent-map` | Renombrar también el plugin (`sl-agent-map`) | Con la alternativa, el historial del almacén casi seguro se pierde |
| **D60** | Nombres de agente literales en el mod, atados por prueba a `tests/names.py`; con alias, sin color ni marca (límite) | Que el mod lea los alias de la configuración y los invierta | La alternativa cambia el código del mod sin forma de probarlo en la suite |
| **D61** | Incluir `/sl-mods` (`sl_cli mods`, lanzador, dos skills) | Sin comando: sólo la línea `Mods:` en `status` y edición a mano o `sl_cli` desde el clon | 5 unidades en lugar de 7 (4.6) |
| **D62** | La UI local conserva `mods` al guardar, sin editarla | La página reenvía `mods`, o casillas para elegir mods | Con casillas, una unidad más o T2 pasa a L |
| **D63** | El instalador imprime la línea exacta para `claudeCode.environmentVariables` con la ruta instalada, también con `-DryRun`, siempre que haya un mod elegido | Imprimirla sólo cuando algún archivo de mod sale `NUEVO` | Sólo el texto de T1 |
| **D64** | Se permiten caracteres no ASCII en el mod (UTF-8 sin BOM) y se prohíben los invisibles | Exigir ASCII con escapes `\u` en el mod | Con la alternativa, T3 reescribe los símbolos del panel |
| **D65** | 7 unidades: dos de instalador y configuración, una del mod, dos de comandos, documentación y cierre | Documentación dentro del cierre (6 unidades) | Cambia la tabla de 4.6 |
| **D66** | Quitar un mod de la selección lo deja como `HUERFANO` con aviso propio; se borra a mano | Un modo de desinstalación en el instalador | La alternativa rompe la regla «el instalador nunca borra» |

Sin respuesta, el plan se ejecuta con las propuestas. D55, D57, D59 y D61 son las que cambian qué se
construye.

### 6.3 Respuestas del propietario (2026-12-25, tarjeta c07 del sprint s3)

El propietario respondió las doce preguntas abiertas con AskUserQuestion y aceptó la propuesta de cada una.
Después dijo que no le interesa incluir el mod `agent-map` y eligió mantener la fase sin él: se conserva la
infraestructura de mods opcionales y `agent-map` no se incluye. Las filas D59 y D60 quedan sin efecto y D65 se
recalcula al ejecutar (sin la unidad «del mod»); el resto se ejecuta como está escrito.

| | Decisión |
|---|---|
| **D55** | Diseño A: el repositorio guarda los mods e `install.ps1` los instala como archivos gestionados |
| **D56** | Repositorio `synclayer/mods/<nombre>/`, igual a la ruta instalada |
| **D57** | Selección por la clave `mods` de `synclayer-config.json` (global) |
| **D58** | Lista permitida cerrada por archivo (cinco rutas exactas por mod) |
| **D59** | Sin efecto: `agent-map` no se incluye (propietario, 2026-12-25). Propuesta aceptada antes: comandos `/sl-agent-map` y `/synclayer-agent-map` |
| **D60** | Sin efecto: depende del mod `agent-map`, que no se incluye. Propuesta aceptada antes: nombres literales atados por prueba a `tests/names.py` |
| **D61** | Se incluye `/sl-mods` (`sl_cli mods`, lanzador, dos skills): 7 unidades |
| **D62** | La UI local conserva `mods` al guardar, sin editarla |
| **D63** | El instalador imprime la línea exacta para `claudeCode.environmentVariables`, también con `-DryRun`, siempre que haya un mod elegido |
| **D64** | Se permiten caracteres no ASCII en el mod (UTF-8 sin BOM) y se prohíben los invisibles |
| **D65** | Por recalcular: la propuesta era 7 unidades con una «del mod»; sin `agent-map` esa unidad no existe y la tabla de 4.6 se rehace al ejecutar |
| **D66** | Quitar un mod de la selección lo deja como `HUERFANO` con aviso propio; se borra a mano |

Implementar la fase no forma parte de esta tarjeta: sigue pendiente y V8 es del propietario.

## 7. Sin verificar (no se documenta como probado; V8 del propietario, fuera del conteo)

- **V8-1** `CLAUDE_CODE_PLUGIN_DIRS` con varias rutas: si las acepta, con qué separador, o si acepta una
  carpeta padre con varios mods.
- **V8-2** Que el mod cargue desde `~/.claude/synclayer/mods/agent-map` (copia instalada, finales de línea LF)
  y que `/sl-agent-map` y `/synclayer-agent-map` funcionen los dos (dos `$.command.register` en un mod), sin
  chocar con las skills `/sl-*`.
- **V8-3** Si el historial del almacén sobrevive al cambio de ruta (el `<id>` de
  `agent-map_inline-<id>.json`).
- **V8-4** Dos mods a la vez.
- **V8-5** La CLI con `--plugin-dir` y la variable fuera de VS Code.
- **V8-6** `/plugin install` desde un `marketplace.json` en la extensión de VS Code (sólo si se reconsidera
  el diseño B).
- **V8-7** Si el host genera `.claude-plugin/types/` dentro de la copia instalada.
- **V8-8** Qué pasa si la variable apunta a una carpeta que no existe (mod quitado a mano).
- **V8-9** La variable apuntando a la vez a `my-mods` y a la copia instalada (duplicados).
- **V8-10** Que el id de `$.agent.list()` coincida con `agent-<id>.jsonl`; si no, el `stat` falla en silencio y
  queda sólo el criterio de tokens.
- **V8-11** Que `loadWork` encuentre el ancestro `claude` o `node` en una sesión real; si no, devuelve 0.
- **V8-12** La señal de proceso hijo es de toda la sesión, no de un agente concreto, y sólo funciona en
  Windows; servidores MCP colgados de una shell podrían inflar la cuenta (se excluyó `cmd`, sin medir).
- **V8-13** La banda con un agente largo real (por ejemplo `anubis` con un módulo grande o `sindri` con una
  tarea de varios minutos): no debe pasar a rojo mientras haya actividad. Si V8-10 o V8-11 fallan, ajustar
  `transcriptAt` o `WORK_PS`. Requiere reiniciar la sesión (los mods cargan al reiniciar).
- El tipo y la compilación del TypeScript del mod: la suite no los comprueba.
- Las skills nuevas en Claude Code real, las reglas `permissions.ask` sobre `mods`, la rama POSIX,
  PowerShell 7 y la suite completa sobre el estado final hasta el cierre.
