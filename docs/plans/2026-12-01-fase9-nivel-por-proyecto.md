# Plan: Fase 9, nivel de SyncLayer por proyecto

Fecha: 2026-12-01 (enmendado el 2026-12-04). Estado: **diseño decidido por el propietario
(2026-12-01; D13 a D18 del plan de la Fase 8; D21, 2026-12-04). V4 corrida parcialmente por la
sesión principal el 2026-12-04 (modo no interactivo, CLI 2.1.310; sección 8): el reemplazo
funciona y los `hooks:` de una copia de proyecto no se ejecutan, de ahí D21 (no se copia `anubis`).**
Rama: `feat/nivel-por-proyecto`, creada desde `main` (ab8d65d) tras cerrar e integrar la Fase 8
(D1). Avance: 0 de 5 unidades.

Fuentes: pedido del propietario (2026-12-01), el plan de la Fase 8
([`2026-12-01-fase8-comandos-sl.md`](2026-12-01-fase8-comandos-sl.md): comandos, lanzador,
`tools/sl_cli.py`, gramática reservada, decisiones D1 a D19), `README.md` («Perfiles por proyecto»,
«Niveles»), `CLAUDE.md` del repositorio y `install.ps1` (`ConvertTo-LevelBytes`, `Read-State`,
Pasos 3 a 9). Este plan se separó del de la Fase 8 por la decisión D19. Lo marcado **[V]** lo
comprueba el propietario y no se documenta como probado.

## 1. Objetivo

Un proyecto puede tener su propio nivel de SyncLayer (por ejemplo 5 con la global en 3). Un
proyecto sin configuración propia no tiene copias y usa la global de forma automática, también
cuando la global cambia. Un proyecto con nivel propio es una instantánea: un cambio de la global no
lo toca. Sólo `level` es por proyecto (D13). El nivel propio alcanza a cinco agentes; `anubis`
(con guarda) siempre usa el nivel global (D21).

Dentro de alcance: modo `-Project` de `install.ps1`; alcance de proyecto en `tools/sl_cli.py`
(retira `MSG_PROJECT_PHASE9`); plantillas y skills con alcance; documentación. Fuera: alias y
`plans_dir` por proyecto; escribir `.gitignore` o tocar `.git`; `-Force` y `-BackupDir` desde un
comando; alcance de proyecto en la UI local; reglas por proyecto.

## 2. Supuestos

1. La Fase 8 está cerrada e integrada en `main` e instalada: existen `tools/sl_cli.py` con la
   gramática reservada, el lanzador (que ya pasa `--cwd`), las catorce skills, el puntero, los 27
   archivos gestionados y `tests/managed_ref.py`.
2. Documentado por Claude Code (README, «Perfiles por proyecto»): un
   `<proyecto>/.claude/agents/<nombre>.md` con el mismo `name:` reemplaza al global sólo en ese
   proyecto; prioridad gestionado, `--agents`, proyecto, usuario, plugin. Toda la fase se apoya en
   esto. **Observado el 2026-12-04 en modo no interactivo (`claude -p`, CLI 2.1.310), sin
   verificar en una sesión interactiva** (registro en la sección 8):
   - (a) una copia de proyecto con otro `model:` reemplaza al agente global: `modelUsage` de la
     sesión sólo trae el modelo de la copia; el control sin copia trae también el global;
   - (b) la lista de agentes de la sesión trae cada agente una sola vez (sin duplicados);
   - (c) desde una subcarpeta del proyecto la copia sigue ganando (el descubrimiento sube hasta la
     raíz);
   - (d) un worktree con las copias versionadas las usa;
   - (e) **los `hooks:` del frontmatter de una copia de proyecto NO se ejecutan**: la copia de un
     agente con guarda `tests-only` creó un archivo fuera de `tests/` sin bloqueo, mientras el
     agente global (control) lo bloquea; un hook de `.claude/settings.json` del proyecto sí
     dispara en el mismo modo (no es un problema de confianza del espacio de trabajo). De ahí D21.

   **[V] No probado:**
   - `/agents` interactivo (listado y cuál gana);
   - que, con alias, el nombre que hay que igualar sea el alias;
   - que las sesiones abiertas necesiten reinicio para ver una copia nueva (se asume que sí);
   - un worktree sin copias versionadas;
   - el descubrimiento desde otras carpetas que una subcarpeta o un worktree con copias
     versionadas (raíz git frente a carpeta de arranque);
   - que (e) se mantenga en otras versiones de la CLI: la prueba P5 fija el criterio por
     frontmatter, no por comportamiento.
3. El directorio de trabajo del shell de la sesión puede no ser la carpeta donde arrancó la sesión
   (un `cd` previo lo mueve). Por eso todo comando de proyecto muestra la ruta que resolvió.
4. Ningún agente usa este repositorio ni un proyecto real como `-Project` o `--cwd`: siempre
   carpetas temporales.

**V4 (compuerta de la fase; corrida parcialmente, 2026-12-04):** la sesión principal ejecutó las
pruebas (a) a (e) arriba en modo no interactivo (sección 8). El reemplazo funciona (a a d) y los
`hooks:` no (e): la consecuencia es D21, y la fase puede empezar. **V4 interactivo queda como
confirmación opcional del propietario, no como compuerta:** en un proyecto de prueba, copiar a mano
un agente de `~/.claude/agents/` a `<proyecto>/.claude/agents/` cambiando sólo `model:`; reiniciar
la sesión; mirar `/agents` (¿uno o dos?, ¿cuál gana?), delegar y comprobar el modelo usado; repetir
desde una subcarpeta y desde un worktree sin copias versionadas.

## 3. Diseño

### 3.1 Qué se configura por proyecto

| Opción | A favor | En contra | Veredicto |
|---|---|---|---|
| **Sólo `level`** | Es lo pedido. Sólo afecta a los agentes de `$LevelAgents` sin bloque `hooks:`: cinco copias como mucho. Los tres fijos y `anubis` (los cuatro con guarda) no se copian nunca | — | **Decidida (D13, D21)** |
| También `anubis` | Un proyecto podría subir o bajar también el nivel de `anubis` | La copia de proyecto no dispara los `hooks:` (V4 e): `anubis` perdería su guarda en silencio | Descartada (D21) |
| También `aliases` | — | El alias es el nombre con el que la sesión delega y el que usan `rules/agentes.md` y `docs/agentes.md`, que son globales: un alias distinto en un proyecto dejaría las reglas nombrando a un agente que allí no existe, y el agente global seguiría visible con el otro nombre | Descartada |
| También `plans_dir` | La carpeta de planes es, por naturaleza, cosa del proyecto | El literal vive también en las reglas y en la guía, globales: la copia de `atlas` diría una carpeta y las reglas otra. Exigiría reglas por proyecto | Descartada; candidata al backlog |

### 3.2 Cómo se materializa (D18)

`install.ps1` gana un modo proyecto, `-Project <carpeta>`, que reutiliza toda la cadena ya probada
(verificación del origen, alias, planes, `ConvertTo-LevelBytes`, clasificación, respaldo,
`Write-Atomic`, estado). Se descartó reimplementar el renderizado en Python: la referencia vive en
`tests/` y `tools/` no puede importarla.

Contrato (`install.ps1 -Target <global> -Project <carpeta> [-DryRun]`):

- **Raíz de escritura** = `<carpeta>\.claude`. Todo lo que el modo escribe, lee como destino,
  respalda y verifica está ahí. En `-Target` sólo **lee** `synclayer-config.json`. Sin `-Project`,
  el instalador se comporta byte a byte como antes.
- **Qué se copia (D16, modificada por D21).** Sólo las entradas `agents/<rol>.md` del manifiesto
  con el rol en `$LevelAgents` **y cuyo origen no lleva bloque `hooks:`**: cinco archivos
  (`atlas`, `sindri`, `shakespeare`, `hermes`, `heimdall`), siempre los cinco. `anubis`,
  `salomon`, `hector` y `sherlock` nunca se copian (`salomon`, `hector` y `sherlock` ya no estaban
  en `$LevelAgents`; `anubis` sí, y se excluye por llevar guarda). Ni el hook, ni las reglas, ni
  la guía, ni las skills, ni el lanzador, ni el puntero. El conjunto se calcula del frontmatter
  del origen (P5): si un agente de la lista gana `hooks:`, queda excluido o la prueba falla. Una
  copia de `anubis` puesta a mano por el usuario es un archivo propio: no está en el subconjunto,
  SyncLayer no la mira ni la toca.
- **Nivel.** Sale de `<carpeta>\.claude\synclayer-config.json`, obligatorio en este modo, con la
  misma lectura defensiva que la global y **una sola clave permitida, `level`**; `aliases` o
  `plans_dir` ahí dan exit 1 con un motivo fijo («solo se configuran en la global»). Sin archivo:
  exit 1 («el proyecto no tiene nivel propio»). Con nivel 5 no se llama al renderizado.
- **Alias y carpeta de planes.** Los de la **global**, tal como estén al aplicar: la copia se
  escribe en `agents/<alias>.md` con `name: <alias>`, igual que el global, para que lo reemplace y
  no lo duplique (que el nombre a igualar sea el alias es **[V]**). Vale para las cinco copias. El
  nivel de la global se ignora en este modo.
- **Sin `hooks:` en las copias.** Ninguna de las cinco copias lleva bloque `hooks:` (P5 lo fija en
  los cinco niveles, con y sin alias). Motivo (V4 e): una copia de proyecto no dispara los
  `hooks:` de su frontmatter. El nivel de `anubis` en un proyecto es siempre el global.
- **Estado.** `<carpeta>\.claude\synclayer-manifest.json`, con el formato de siempre (esquema 2, o
  3 si hay alias) y cinco entradas. `Read-State` y la clasificación se usan sin cambios, con la
  lista de rutas del subconjunto. Un archivo propio del usuario en `<carpeta>\.claude\agents\` con
  el nombre de una copia no está en el estado: sale `MODIFICADO`, exit 3, y no se toca.
- **Catálogo por nivel.** No aplica: no se copian textos. Límite: en un proyecto con nivel propio
  el catálogo de las reglas sigue mostrando el modelo del nivel global (la fila de `anubis` del
  catálogo es siempre la global, también correcta para el proyecto); la frase bajo la tabla se
  amplía para decirlo y `status` es la referencia.
- **Respaldo.** Junto a `-Target` (`<Target>-backup-<fecha>`), nunca dentro del proyecto.
- **Salida.** `Destino:` muestra la raíz de escritura; línea nueva `Proyecto: nivel N
  (synclayer-config.json del proyecto)`; `Alias:` y `Planes:` como siempre; filas y `Resumen:` de
  las cinco; línea fija: `anubis` usa el nivel global (no se copia al proyecto). Tras escribir, un
  recordatorio fijo: reiniciar las sesiones de ese proyecto y decidir si esos archivos se
  versionan (con las líneas de `.gitignore` sugeridas, D15).
- **Validación de `-Project`** (exit 1 antes de leer nada más, también con `-DryRun`): debe
  existir y ser una carpeta; ni ella ni `.claude` ni `.claude\agents` pueden ser puntos de
  reanálisis; no puede ser la raíz de una unidad ni una ruta UNC; su `.claude` no puede ser
  `-Target` (la carpeta personal no es un proyecto) y no puede estar dentro de `-Target` ni
  contenerlo. El instalador crea `.claude\agents` si falta; no crea `-Project`.
- El puntero no se escribe en este modo.

### 3.3 Herencia e instantánea

| Situación | Qué hay en el proyecto | Qué rige | Si cambia la global |
|---|---|---|---|
| Sin nivel propio | Nada de SyncLayer | Los agentes de `~/.claude` | El proyecto la sigue sin hacer nada |
| Con nivel propio aplicado | Configuración, estado y cinco copias | Las copias (cinco agentes); `anubis` sigue siendo el global | No lo toca. `anubis` sigue siempre a la global. Si cambian el repositorio, los alias o la carpeta de planes, las copias quedan **atrasadas**: `status` lo dice y `/sl-apply` las pone al día |
| Con nivel propio escrito y sin aplicar | Sólo la configuración | Los agentes de `~/.claude` | `status` dice «pendiente de aplicar (proyecto): si» |

Si los alias de la global cambian después de la instantánea, las copias conservan el nombre viejo y
dejan de reemplazar al global: en ese proyecto habría dos agentes para un rol. Sale como «copias
con un nombre que ya no es el global» y el ensayo lo muestra como huérfano por cambio de nombre.

### 3.4 `status` con dos alcances

```
Proyecto: <ruta> | no determinado (<motivo fijo>)
Nivel de SyncLayer efectivo aqui: N (origen: proyecto | global)
Nivel de SyncLayer global configurado: N (...)
Nivel de SyncLayer global instalado: M | desconocido | mezclado
Nivel de SyncLayer del proyecto configurado: N | no tiene (hereda la global)
Nivel de SyncLayer del proyecto instalado: M | sin copias | desconocido
Copias del proyecto: K de 5 al dia | atrasadas | modificadas a mano | con un nombre que ya no es el global | no se pudo determinar
Agente con guarda (anubis): nivel global N (no se copia al proyecto)
(alias, carpeta de planes y agentes instalados, como en la Fase 8)
Pendiente de aplicar (global): si | no | no se pudo determinar
Pendiente de aplicar (proyecto): si | no | no aplica | no se pudo determinar
Glosario: (...)
```

«Efectivo aquí» = el nivel **instalado** del proyecto si hay estado de proyecto válido con copias;
si no, el instalado global. Lo configurado y no aplicado nunca cuenta como efectivo. Vale para los
cinco agentes copiados; `anubis` siempre rige con el nivel global, que es lo que dice su línea. Las
líneas de copias y de pendiente salen del ensayo de cada alcance (`ACTUALIZAR` = atrasadas;
`MODIFICADO` = modificadas a mano). La línea «Nivel por proyecto: Fase 9, no disponible» desaparece.

### 3.5 Volver a heredar (`level --inherit`)

Es la única operación de SyncLayer que **borra**, y por eso no vive en `install.ps1` sino en
`tools/sl_cli.py`, en dos pasos con huella (D11):

1. `level --inherit`: imprime `Alcance: proyecto <ruta>`, la lista de lo que borraría y de lo que
   no, y la huella. No toca nada.
2. `level --inherit --confirm <huella>`: recalcula y ejecuta.

Reglas del borrado:

- El estado del proyecto se lee con un lector **estricto**: esquema 2 o 3, claves cerradas,
  exactamente rutas `agents/<rol>.md` de los cinco roles, `dest` con la forma del alias. Estado
  ausente o inválido: no se borra nada; mensaje fijo que explica qué archivos revisar a mano.
- Se borra una copia sólo si es un archivo regular, con un solo enlace duro, no es enlace ni
  junction (ni lo son sus carpetas) y su hash canónico es **igual a `written`**. Una copia editada
  a mano se deja y se nombra; cualquier otro archivo de `.claude\agents\` ni se mira.
- Después, y sólo si todas las copias del estado se borraron o ya no existían: se borra el estado
  y, si es válida y su única clave es `level`, la configuración del proyecto. Si quedó alguna copia
  editada, el estado y la configuración se conservan y el código es 1.
- No se borra ninguna carpeta. Las rutas salen de unir la raíz validada con nombres de la lista
  cerrada; `dest` nunca se usa sin revalidarlo. Repetir es seguro.

### 3.6 Cuál es «el proyecto actual»

`sl_cli` lo resuelve a partir de `--cwd`, sin llamar a git:

1. Sube desde `--cwd` hasta la primera carpeta que contenga `.git` (carpeta o archivo: un worktree
   y un submódulo tienen un archivo). Esa es la raíz.
2. Si no hay ninguna, la raíz es `--cwd`.
3. La raíz pasa por la misma validación que `-Project` y, además: no puede ser la carpeta personal
   ni estar dentro de `-Target`; se resuelve a su forma absoluta sin seguir enlaces.

| Riesgo | Qué hace el plan |
|---|---|
| `cwd` dentro de `~/.claude` o en la carpeta personal | Rechazado: «no hay proyecto aqui; usa --global» |
| Subcarpeta de un repositorio | Se usa la raíz git, no la subcarpeta (observado en modo no interactivo que desde una subcarpeta la copia de la raíz gana: V4 c) |
| Carpeta sin git | Se usa tal cual; la línea `Alcance:` la muestra antes de escribir |
| Worktrees | Cada worktree es un proyecto distinto. Observado que un worktree con las copias versionadas las usa (V4 d); un worktree sin copias versionadas es **[V]** |
| Repositorio anidado o submódulo | Gana el más interno. Se documenta |
| Rutas con espacios, comillas o no ASCII | Viajan como un elemento de la lista de argumentos, nunca por un shell |
| El shell de la sesión hizo `cd` a otro sitio | No se puede detectar. La skill prohíbe cambiar de directorio y toda escritura muestra `Alcance:`; `apply` e `--inherit` piden confirmación con la ruta a la vista |
| Claude Code busca `.claude/agents` en otra carpeta que la raíz git | **[V]** más allá de la subcarpeta y del worktree con copias versionadas (V4 c y d). Si no coincide, se corrige la regla antes de publicar |

### 3.7 Alcance de cada comando (D14, D17)

| Comando | Sin opción | `--global` | `--inherit` |
|---|---|---|---|
| `status` | Muestra los dos alcances | — | — |
| `level` (mostrar) | Efectivo, origen y los dos configurados | — | — |
| `level N` | **Proyecto actual**; nunca cae a la global en silencio: sin proyecto resoluble, exit 1 | Global | — |
| `level --inherit` | — | — | Quita el nivel propio del proyecto |
| `alias`, `plans` | Global (única opción) | — | — |
| `dryrun`, `apply` | Proyecto si el proyecto actual tiene configuración propia; si no, global | Global | — |

Toda salida empieza con `Alcance: proyecto <ruta>` o `Alcance: global` (la ruta del proyecto es la
única ruta que se imprime sin `--show-paths`: el usuario debe ver dónde se escribe). `level -` en
el alcance de proyecto se rechaza y remite a `--inherit`. La huella de un `apply` de proyecto
incluye su ruta, el `etag` y el hash del estado del proyecto y el `etag` de la configuración
global. Lista de argumentos de proyecto: la de `build_apply_argv` más `"-Project", <ruta>` al final.

### 3.8 Versionado (D15)

Los archivos que aparecen en el proyecto no contienen rutas ni datos personales (un alias sí lo
eligió el usuario). SyncLayer **no escribe `.gitignore` ni toca `.git`** y **avisa**: tras aplicar
y en `status`, un texto fijo con las tres líneas que el usuario puede añadir a su `.gitignore` y la
frase «decide si los versionas». No se llama a git.

### 3.9 Dos fuentes para el mismo agente

Mitigado: la copia lleva siempre el mismo `name:` que el agente global; sólo se copian los cinco
agentes cuyo frontmatter depende del nivel y no lleva `hooks:`; `status` avisa cuando una copia
tiene un nombre que ya no es el global. Observado en modo no interactivo (CLI 2.1.310) que la copia
reemplaza al global y que la lista de agentes de la sesión trae cada uno una sola vez (V4 a y b).
**No** mitigable desde SyncLayer: cómo lista Claude Code los agentes ni qué elige la delegación si
ambos quedaran activos; `/agents` interactivo y el nombre a igualar con alias son **[V]**, y son
condición (V4 interactivo, opcional, y V5) para documentar la función como verificada.

### 3.10 Amenazas propias de la fase (las revisa `hector`)

| Amenaza | Defensa |
|---|---|
| Escribir en un proyecto ajeno o equivocado desde un chat | El proyecto sale sólo del directorio de trabajo, nunca de un argumento; validación del destino; `Alcance:` con la ruta antes de toda escritura; huella que incluye la ruta; un archivo que no es de SyncLayer sale `MODIFICADO` y no se toca |
| Un repositorio clonado trae configuración o estado de SyncLayer preparados | La configuración del proyecto sólo admite `level` de 1 a 5; el estado nunca dirige una escritura; para borrar, lector estricto e igualdad con `written`: sólo se puede borrar un archivo de `.claude/agents/` con nombre de forma válida cuyo hash declaró el propio estado, y tras confirmar con la lista a la vista |
| Enlaces o junctions en el proyecto | Rechazo en el instalador y en `sl_cli` |
| La carpeta personal o `~/.claude` tratadas como proyecto | Rechazo explícito |
| Las copias se versionan sin querer en un repositorio público o ajeno | Aviso fijo; sin rutas en esos archivos |
| Un agente con guarda pierde la guarda al copiarse al proyecto (V4 e) | No se copia ningún agente con `hooks:` (D21); P5 lo fija por frontmatter |

### 3.11 Casos de prueba

Modo proyecto del instalador (T1):

- P1. Sin `-Project`, la salida y los bytes son idénticos a los de antes de la tarea en los
  escenarios de regresión existentes (`F4T6_GOLDEN` sin cambio).
- P2. Global en nivel 3 instalada y proyecto en nivel 5: cinco copias y el estado; cada copia es
  igual a lo que la global escribiría en nivel 5; el `~/.claude` temporal queda idéntico (hash de
  cada archivo), sin puntero nuevo. Y al revés (global 5, proyecto 1). `anubis`, los tres agentes
  fijos, el hook, los textos y las skills no aparecen. Conteos en `tests/managed_ref.py`
  (`PROJECT_COPIES = 5`, `PROJECT_TREE = 7`).
- P3. `-Project` inválido: inexistente, archivo, raíz de unidad, UNC, junction o enlace en la
  carpeta, en `.claude` o en `.claude\agents`, la carpeta personal, dentro de `-Target`: exit 1 sin
  escribir, también con `-DryRun`.
- P4. Configuración del proyecto: ausente, `{}`, con `aliases` o `plans_dir`, nivel fuera de rango,
  ilegible, enlace: exit 1 con motivo fijo y sin eco.
- P5. Ninguna de las cinco copias contiene `hooks:` en los cinco niveles, con y sin alias; `anubis`
  no se copia. El conjunto copiado se calcula del frontmatter del origen (los agentes de
  `$LevelAgents` sin bloque `hooks:`) y debe coincidir con los cinco esperados: si un agente de la
  lista gana `hooks:`, la prueba falla o queda excluido.
- P6. Con nueve alias y carpeta de planes en la global: las cinco copias van a `agents/<alias>.md`
  con `name: <alias>`, llevan la carpeta y el estado del proyecto es de esquema 3.
- P7. Clasificación en el proyecto: reaplicar = cinco `IGUAL` y nada escrito; cambiar el nivel del
  proyecto = `ACTUALIZAR` sólo donde cambia la celda; cambiar el origen = `ACTUALIZAR`; editar una
  copia a mano o tener un agente propio con ese nombre = `MODIFICADO`, exit 3, nada escrito; estado
  ilegible = nunca `ACTUALIZAR`; cambiar los alias de la global = huérfano por cambio de nombre;
  cambiar el **nivel** de la global y reaplicar el proyecto = cinco `IGUAL`. El respaldo queda junto
  a `-Target`.

`sl_cli`, alcance de proyecto (T2, T3):

- P8. Resolución del proyecto: raíz git desde una subcarpeta; `.git` como archivo (worktree); sin
  git; ruta con espacios, comilla simple y no ASCII; dentro de `-Target`, la carpeta personal, raíz
  de unidad, enlace: rechazo con motivo fijo. Sin llamar a git (prueba estática).
- P9. `level 5` escribe `<proyecto>/.claude/synclayer-config.json` con sólo `level`, crea `.claude`
  si falta y no toca la global; `level 5 --global` hace lo contrario. Sin proyecto resoluble,
  `level 5` sale con 1 y no escribe en la global. El caso 48 de la Fase 8 se sustituye por éste y
  `MSG_PROJECT_PHASE9` deja de existir (prueba).
- P10. `status` con: proyecto sin nivel propio (origen `global`); nivel propio sin aplicar; aplicado
  (origen `proyecto`); global cambiada después (el efectivo del proyecto no cambia); origen
  cambiado después (atrasadas); alias de la global cambiados después (nombre viejo); copia editada.
  En todos, la línea `Agente con guarda (anubis): nivel global N (no se copia al proyecto)` con el
  nivel global instalado.
- P11. `dryrun` y `apply` sin opción usan el proyecto si tiene configuración propia y la global si
  no; `--global` fuerza la global; primera línea `Alcance:`; la lista de proyecto termina en
  `-Project <ruta>`. La huella cambia con la ruta, la configuración o el estado del proyecto y con
  la configuración global.
- P12. `level --inherit` sin `--confirm`: no borra y lista. Con huella correcta: borra las cinco
  copias intactas, el estado y la configuración; no borra carpetas ni ningún otro archivo. Con una
  copia editada: la deja, conserva estado y configuración, exit 1. Con estado ausente, inválido,
  con una ruta fuera de los cinco roles, con `dest` que sale de `agents/`, con una copia que es
  enlace o tiene dos enlaces duros: no borra nada.
- P13. Tras `--inherit`, `status` da origen `global`; repetir `--inherit` no hace nada y sale con 0.
- P14. De punta a punta en carpetas temporales, con PowerShell real: global en 3, `level 5`, `apply`
  y su confirmación en un proyecto con un `.git` vacío (cinco copias; `anubis` sigue en el nivel
  global); `status`; cambiar la global a 1 y aplicar; el proyecto sigue en 5 (salvo `anubis`, que
  sigue a la global); `--inherit` con confirmación; `status` da 1.
- P15. Estático con mutación: el único código que borra archivos es la función de heredar de
  `tools/sl_cli.py`; `install.ps1` sigue sin borrar.

Skills y documentación (T4):

- P16. Plantillas regeneradas: alcances, `--global`, `--inherit`, `Alcance:`, prohibición de
  cambiar de directorio; se retira la instrucción de «Fase 9, no disponible». README («Nivel por
  proyecto» con tabla de certezas, «Comandos», «Límites»), `CLAUDE.md`, `HISTORY.md`,
  `rules/agentes.md` y `docs/agentes.md` (rutas del proyecto, frase del catálogo): nada [V] como
  probado; lo observado en modo no interactivo se dice como tal; vocabulario e inventarios en
  verde.

## 4. Tareas

Mismas reglas que la Fase 8: prueba roja primero; destinos, proyectos, `HOME` y `USERPROFILE`
siempre temporales; anclas de `install.ps1` sin mover; manifiesto regenerado con cada cambio de un
archivo gestionado; un `sindri` fresco por tarea y después `salomon`, con `hector` donde se indica;
`PLAN.md` y la línea de tiempo del README en el commit de cada cierre; commits sin etiquetas de
coautoría; todo secuencial (D12).

### Paso previo (sesión principal; no cuenta como unidad)

- Fase 8 cerrada e integrada en `main`; rama `feat/nivel-por-proyecto` creada desde `main`
  (ab8d65d) (D1). Hecho.
- V4 corrida parcialmente por la sesión principal (2026-12-04, modo no interactivo, sección 8),
  con la decisión D21. V4 interactivo: opcional del propietario.
- `PLAN.md` y README: fila «9. Nivel por proyecto», 0 de 5; el global se recalcula (4.6). Lo hará la
  sesión principal en el mismo commit.

#### T1. Modo proyecto de `install.ps1` — tamaño L — revisión de seguridad

- **Objetivo:** contrato de 3.2.
- **Archivos:** `install.ps1`, `tests/test_install.py`, `tests/managed_ref.py`;
  `tests/levels_ref.py` si hace falta.
- **Pasos:** pruebas rojas de P1 a P7. Primero, en verde y sin cambio de comportamiento, separar
  «raíz de escritura» de `-Target` en los Pasos 3 a 9 (P1 como red). Después el parámetro, su
  validación, la configuración del proyecto, el subconjunto del manifiesto (cinco archivos, el
  criterio de 3.2) y la salida.
- **Pruebas:** P1 a P7; `tests/test_install.py` completo.
- **Aceptación:** sin `-Project` nada cambia (golden intacto); con `-Project` no se escribe ni se
  respalda nada dentro de `-Target`; ninguna copia lleva `hooks:`; `anubis` no se copia; el script
  sigue sin borrar.
- **Dependencias:** paso previo. **Revisa:** `salomon` y `hector` (escritura en una carpeta ajena,
  validación de rutas, enlaces, configuración no confiable de un repositorio).

#### T2. `sl_cli`: proyecto actual, nivel del proyecto y `status` con origen — tamaño M — revisión de seguridad

- **Objetivo:** 3.6, `level N` de proyecto, `level` y `status` con efectivo y origen.
- **Archivos:** `tools/sl_cli.py`, crear `tests/test_sl_project.py`, `tests/test_sl_cli.py` (caso
  48 de la Fase 8), `tests/test_rename.py`.
- **Pruebas:** P8, P9 y la parte de P10 que no necesita ensayo.
- **Aceptación:** el proyecto nunca sale de un argumento del usuario; `level N` nunca escribe en la
  global sin `--global`; sin llamar a git; toda escritura imprime `Alcance:`.
- **Dependencias:** T1. **Revisa:** `salomon` y `hector` (rutas, escritura en un proyecto).

#### T3. `sl_cli`: ensayo y aplicar del proyecto, y volver a heredar — tamaño L — revisión de seguridad

- **Objetivo:** 3.5 y 3.7: alcance por defecto de `dryrun` y `apply`, huella de proyecto, líneas de
  `status` que dependen del ensayo (copias K de 5 y la línea de `anubis`) y `level --inherit`.
- **Archivos:** `tools/sl_cli.py`, `tests/test_sl_project.py`.
- **Pruebas:** P10 (completo) a P15.
- **Aceptación:** el borrado sólo alcanza copias con hash igual a `written` bajo la raíz validada;
  ninguna carpeta se borra; no hay instalación ni borrado sin huella vigente.
- **Dependencias:** T2. **Revisa:** `salomon` y `hector` (borrado guiado por un estado no
  confiable, ejecución de procesos).

#### T4. Skills con alcance y documentación — tamaño M — revisión de seguridad (las skills)

- **Objetivo:** plantillas y skills con alcance; documentación al día. La prueba y el generador,
  `sindri`; los textos, `shakespeare`.
- **Archivos:** `tools/commands_src/*.md`, `skills/**/SKILL.md`, `rules/agentes.md`,
  `docs/agentes.md`, `install-manifest.json`, `tests/test_commands.py`, `tests/test_aliases.py`
  (`INVENTORY`), crear `tests/test_phase9_docs.py`; `README.md`, `CLAUDE.md`, `HISTORY.md`,
  `PLAN.md`, backlog.
- **Pruebas:** P16; `build_commands.py --check` y `build_manifest.py --check`.
- **Aceptación:** P16 pasa; ningún texto promete que la copia de proyecto funciona en Claude Code
  sin la marca de no verificado (lo observado se dice como observado en modo no interactivo);
  nombres vigentes y sin tilde.
- **Dependencias:** T3. **Revisa:** `salomon` y `hector`.

#### Cierre (lo coordina la sesión principal; cuenta como una unidad)

- **C1. `anubis`:** suite completa con la salida a la vista; P1 a P16 cubiertos.
- **C2. `hector`** sobre T1 a T4: destino del proyecto, configuración y estado de un repositorio
  hostil, borrado al heredar, que el proyecto no salga de un argumento, que ninguna copia lleve
  `hooks:`.
- **C3. `salomon`** sobre el cambio completo.
- **C4.** Memoria del proyecto actualizada por la sesión principal.
- **V5 (propietario; fuera del conteo):** en un proyecto de prueba, `/sl-level 5`, `/sl-apply`,
  reiniciar la sesión, `/agents` y una delegación (modelo usado); cambiar la global y comprobar que
  el proyecto no cambia (salvo `anubis`, que sigue a la global); `/sl-level --inherit` y comprobar
  que vuelve a seguirla y que no queda ningún archivo de SyncLayer en el proyecto.

### 4.6 Unidades y aritmética

La Fase 9 tiene **5 unidades**: T1 a T4 y el cierre. El paso previo, V4 y V5 no cuentan.

| Frente | Unidades |
|---|---|
| A. Instalador | 1 (T1) |
| B. Comandos | 2 (T2, T3) |
| C. Skills, documentación y cierre | 2 (T4, cierre) |

| k | Fase 9 | Cuadros |
|--:|--:|--:|
| 0 | 0 % | 0 |
| 1 | 20 % | 2 |
| 2 | 40 % | 4 |
| 3 | 60 % | 6 |
| 4 | 80 % | 8 |
| 5 | 100 % | 10 |

La Fase 8 está cerrada e integrada al 100 %: con las fases 1 a 8 al 100 % y nueve fases de igual
peso, el global es (800 + 100 × k ÷ 5) ÷ 9: 88,89 % con k = 0, mostrado 89 % (9 cuadros). Si la
Fase 8 dejara de estar al 100 %, se usa su valor real.

## 5. Riesgos

| Riesgo | Mitigación |
|---|---|
| La copia de proyecto no reemplaza al global o se lista duplicada | Observado en modo no interactivo que reemplaza y no duplica (V4 a y b); `/agents` interactivo y el nombre con alias siguen **[V]**; nada se documenta como verificado |
| La copia de proyecto no dispara los `hooks:` del agente (V4 e) | D21: no se copia ningún agente con `hooks:`; prueba P5 por frontmatter; `anubis` conserva su guarda global |
| El modo proyecto altera la instalación global | Primer paso en verde con P1 como red; golden intacto |
| Se escribe en el proyecto equivocado (subcarpeta, `cd` previo, worktree) | Raíz git; `Alcance:` con la ruta; huella que incluye la ruta; rechazo de la carpeta personal y de `~/.claude` |
| Se pisa un agente propio del usuario en el proyecto | No está en el estado: `MODIFICADO`, exit 3, sin `-Force` |
| El borrado al heredar elimina algo que no es de SyncLayer | Lector estricto, igualdad con `written`, nombres de lista cerrada, sin carpetas, dos pasos; P12 y P15 |
| Un repositorio clonado trae configuración o estado preparados | Una sola clave válida; el estado nunca dirige escrituras; el borrado exige confirmación |
| Las copias se versionan sin querer | Aviso fijo con las líneas de `.gitignore`; SyncLayer no toca git |
| Instantánea atrasada o con alias viejos: dos agentes para un rol | Línea propia en `status`; el ensayo lo muestra; se documenta cómo ponerla al día |
| El catálogo de las reglas muestra el nivel global en un proyecto con nivel propio | Frase bajo la tabla; `status` es la referencia; límite documentado |
| El usuario espera que el nivel del proyecto cambie también a `anubis` | Línea fija en la salida del instalador y en `status`; documentado como límite |

## 6. Decisiones

Decididas por el propietario (2026-12-01; texto completo en la sección 6.1 del plan de la Fase 8):
D1 (rama tras la Fase 8), D11 (huella también en `--inherit`), D12 (todo secuencial), D13 (sólo
`level`), D14 (alcance por defecto de `level N`: el proyecto), D15 (no tocar git; avisar), D16
(copias de los agentes de `$LevelAgents`; eran seis y D21 las deja en cinco), D17 (alcance por
defecto de `dryrun` y `apply`), D18 (modo `-Project`), D19 (fase aparte, 5 unidades).

**D21 (propietario, 2026-12-04; modifica D16):** el nivel por proyecto copia sólo cinco agentes:
`atlas`, `sindri`, `shakespeare`, `hermes` y `heimdall` (los de `$LevelAgents` sin `anubis`).
`anubis` no se copia nunca: sigue siendo el global, con su guarda, y usa el nivel global aunque el
proyecto tenga nivel propio. Motivo: V4 (e) midió que los `hooks:` de una copia de proyecto no se
ejecutan, así que una copia de un agente con guarda perdería la guarda en silencio. Criterio
general: se copian los agentes de `$LevelAgents` cuyo origen no lleva bloque `hooks:`; una prueba
(P5) lo calcula del frontmatter, de modo que si un agente de la lista gana `hooks:` queda excluido o
la prueba falla.

Abierto: nada. V4 interactivo es una confirmación opcional del propietario, no una compuerta.

## 7. Sin verificar (no se documenta como probado)

- Observado en modo no interactivo (`claude -p`, CLI 2.1.310), no en una sesión interactiva:
  reemplazo por la copia de proyecto, ausencia de duplicados en la lista de la sesión, descubrimiento
  desde una subcarpeta, worktree con copias versionadas y que los `hooks:` de la copia no se
  ejecutan (V4 a a e; sección 8).
- `/agents` interactivo (listado y cuál gana).
- Que, con alias, el nombre a igualar sea el alias.
- Que las sesiones abiertas necesiten reinicio para ver una copia nueva.
- Un worktree sin copias versionadas.
- La carpeta de descubrimiento más allá de una subcarpeta y de un worktree con copias versionadas
  (raíz git frente a carpeta de arranque).
- La consistencia de (e) en otras versiones de la CLI: puede cambiar; la prueba P5 fija el
  criterio por frontmatter, no por comportamiento.
- El tamaño real de separar la raíz de escritura de `-Target` en `install.ps1`: estimado por
  lectura, no medido.
- pwsh 7, la rama POSIX y cualquier sistema que no sea Windows con PowerShell 5.1.

## 8. Registro de V4 (2026-12-04)

Método: sesiones reales de `claude -p --output-format stream-json` (CLI 2.1.310) en un proyecto
temporal con repositorio git propio, con control (misma prueba sin la copia de proyecto). Se leyó
`modelUsage` de la sesión (modelos realmente usados), la lista de agentes de la sesión y, para la
guarda, si el agente lograba crear un archivo fuera de `tests/`. Corrida por la sesión principal;
el propietario aún no la ha repetido en una sesión interactiva.

| Prueba | Resultado | Control |
|---|---|---|
| (a) Copia `<proyecto>/.claude/agents/sindri.md` con `model: haiku` frente al global con `model: sonnet` | `modelUsage` sólo trae haiku: la copia reemplaza al global | Sin copia: `modelUsage` trae también sonnet |
| (b) Lista de agentes de la sesión con `sindri` y `anubis` copiados | Cada uno aparece una sola vez, sin duplicados | — |
| (c) Misma prueba desde una subcarpeta del proyecto | La copia sigue ganando: el descubrimiento sube hasta la raíz | — |
| (d) Worktree con las copias versionadas | Las usa | Un worktree sin copias versionadas no se probó |
| (e) Copia de `anubis` con `hooks:` (guarda `tests-only`) pidiéndole crear `hola.py` fuera de `tests/` | Lo crea sin bloqueo: los `hooks:` del frontmatter de la copia no se ejecutan | El `anubis` global bloquea el mismo intento con el mensaje de `agent_guard`; un hook de `.claude/settings.json` del proyecto sí dispara en el mismo modo (no es confianza del espacio de trabajo) |
| (f) `/agents` interactivo; nombre a igualar con alias; reinicio de sesiones abiertas | No probado | — |

Advertencia: es evidencia de modo no interactivo con la CLI 2.1.310, no de la interfaz interactiva
ni de otras versiones. No se documenta como verificado.

## 9. Notas de T4 (2026-12-07)

- T4 sí tocó `rules/agentes.md` (archivo gestionado y transformado al instalar), por la ronda 2 de revisión: las viñetas del nivel y de la consulta dicen que un proyecto puede tener su
  `<proyecto>/.claude/synclayer-config.json` y mandan usar `/sl-status`, que muestra el origen. La sección sigue en 15 líneas no vacías; el manifiesto se regeneró y `tests/test_phase8_docs.py`
  fija las frases nuevas (`PROJECT_PHRASES`) con control de mutación (`tests/test_phase9_docs.py`, `RulesAskTheProjectLevel`). `docs/agentes.md` también cambió (alcance de proyecto y `--inherit`).
