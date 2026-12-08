# Plan: Fase 11, depuración del backlog (puntero estricto, contenido validado, menores de la Fase 9, ventana del borrado)

Fecha: 2026-12-08. Estado: **plan propuesto; pendiente de aprobación del propietario.** El alcance
(las cuatro líneas de la sección 1) ya lo aprobó el propietario; las decisiones D37 a D45 de la
sección 6 son propuestas de este plan y esperan su confirmación. Rama: `feat/depuracion-backlog`,
creada desde `main`. Avance: al dar de alta la fase, el global baja (4.6).

Fuentes: el backlog
([`2026-11-19-backlog-configuracion-y-reportes.md`](2026-11-19-backlog-configuracion-y-reportes.md):
«Pendientes del cierre de la Fase 8», «Pendientes de T1 a T4 de la Fase 9», «Pendientes del cierre de
la Fase 9» y «Pendientes de la Fase 10»), el plan de la Fase 10
([`2026-12-07-fase10-sl-clear.md`](2026-12-07-fase10-sl-clear.md)), el plan de la Fase 9
([`2026-12-01-fase9-nivel-por-proyecto.md`](2026-12-01-fase9-nivel-por-proyecto.md): 3.8, D15),
`CLAUDE.md` del repositorio, `PLAN.md`, y el código leído para este plan: `install.ps1`
(`Get-SourceProblem`, `ConvertTo-SourceBytes`, `Read-State` con `$script:StrictProjectState`, los
recordatorios del modo proyecto), `synclayer/launcher.py` (`_text_reason`, `_drive_problem`,
`_walk_problem`, `resolve_source`, `read_source`), `tools/sl_cli.py` (`_folder_chain`,
`_owned_folders`, `_inspect_owned`, `_delete_owned`, `cmd_clear`, `_project_installed`,
`_project_notes`, `cmd_status`), `tools/commands_src/clear.md`, `tests/managed_ref.py`,
`tests/test_sl_launcher.py` (`SourceDefinition`) y `tests/test_sl_project.py` (`StaticGuarantees`).
Lo marcado **[V]** no está verificado y no se documenta como probado. Este plan se escribió sin
ejecutar nada: toda afirmación sobre el comportamiento de Windows que no salga del código leído va
marcada como hipótesis a medir.

## 1. Objetivo

Cerrar cuatro líneas del backlog, sin funciones nuevas para el usuario:

1. **Puntero estricto.** `install.ps1` deja de escribir un `synclayer-source.json` que
   `synclayer/launcher.py` rechaza: el instalador pasa a rechazar, antes de escribir nada, todo
   origen que el lanzador rechazaría.
2. **Contenido validado.** `/sl-clear resume` deja de leer `.synclayer/sl-handoff.md` con la
   herramienta de archivo del modelo: `sl_cli` entrega el contenido que validó, en la misma lectura
   de la que sale la huella del borrado.
3. **Menores de la Fase 9.** S2 (`status` muestra el aviso de D15 sobre `.gitignore`), S3
   (`MSG_NO_STATE` inexacto), H2 (estado estricto de proyecto cerrado a los cinco roles de copia) y
   P8 (prueba estática de que la resolución de carpetas no llama a git).
4. **Ventana residual del borrado (L1).** Reducir o cerrar la ventana entre la última validación y
   `os.unlink` en `_delete_owned`, con una evaluación honesta de lo que se puede en Windows con sólo
   biblioteca estándar (3.5).

### Fuera de alcance

- Mover la **escritura** de `handoff` o de `/sl-clear` a `sl_cli` (el `Write` a través de un enlace
  al preparar sigue siendo un límite de texto; backlog).
- Comprobar el índice de git (`git ls-files`) para un `sl-handoff.md` versionado.
- Candado entre procesos para `apply --confirm`; hash completo de `install.ps1` en la huella; dueño
  y DACL del clon; aviso de Ctrl+C en `level --inherit --confirm`.
- L1 a L5 y M3, M4 de T1 de la Fase 9 (identidad por `GetFinalPathNameByHandleW` en `install.ps1`,
  `Add-Type` bajo Constrained Language Mode, etc.) y L3, L5, L6 de T2 de la Fase 9.
- Cambiar `/sl-handoff`, su plantilla o sus frases fijadas.
- Cualquier cambio de la UI local, del reporte de uso o de `hooks/agent_guard.py`.
- La rama POSIX: no se añade comportamiento nuevo verificado fuera de Windows (3.5).

## 2. Supuestos

1. La Fase 10 está integrada en `main` y la rama `feat/depuracion-backlog` sale de ahí: 29 archivos
   gestionados, árbol instalado de 31, dieciséis skills, siete subcomandos en `sl_cli.COMMANDS` y en
   `launcher.SUBCOMMANDS`. Si no es así, la fase no empieza.
2. Los conteos de archivos **no cambian** en esta fase: no hay archivo gestionado nuevo.
   `tests/managed_ref.py` no se toca.
3. El conjunto de subcomandos **no cambia** si el propietario acepta D40 (forma `clear show`): las
   tablas de subcomandos del README y `CodeTruth` de `tests/test_phase8_readme.py` siguen como
   están. Con la alternativa (subcomando nuevo) sí cambian; se dice en 3.2.
4. La documentación de contenido (README, `CLAUDE.md`, `HISTORY.md`, memoria) va en la unidad de
   cierre, por instrucción del encargo. El **avance** (`PLAN.md` y la sección «Línea de tiempo y
   avance» del README) sí se actualiza en el commit de cada task, como manda `CLAUDE.md`. Si un task
   rompe una prueba de documentación existente, ese task ajusta el texto mínimo para dejarla en
   verde y el resto queda para el cierre.
5. La herramienta de shell de Claude Code recorta la salida larga de una orden. El tope real (se
   cree que ronda los 30 000 caracteres por defecto) es **[V]**: el paso previo pide a `hermes`
   comprobarlo en la documentación oficial; el diseño de 3.2 no depende del número exacto porque
   detecta el recorte.
6. Ningún agente usa este repositorio, un proyecto real ni el `~/.claude` real como carpeta de
   prueba: destinos, proyectos, `HOME` y `USERPROFILE` siempre temporales.
7. Las tablas Unicode de .NET Framework que usa Windows PowerShell 5.1 son más viejas que las de
   Python 3.12 (hecho ya medido en T9 de la Fase 8: veinte Cf que el instalador no reconoce). Se
   asume que el conjunto «no asignado» de .NET **contiene** al de Python; una prueba lo comprueba
   sobre un corpus (3.1) y, si resulta falso, T1 se detiene y lo informa.
8. Redondeo del avance: al más cercano, con la mitad hacia arriba (supuesto 8 de la Fase 10).

## 3. Diseño

### 3.1 Línea 1: `install.ps1` alineado con el lanzador

**Situación.** `Get-SourceProblem` rechaza: ruta sin unidad con letra y barra invertida, controles
C0, DEL y C1, categoría Unicode `Format` (según las tablas de .NET), componentes que terminan en
punto o espacio, y unidad de red (si la consulta falla, **no** rechaza). El lanzador rechaza además
(`_text_reason`, `_drive_problem`, `_walk_problem`): categorías Cs, Co, Cn, Zl y Zp; selectores de
variante, U+034F, U+180B a U+180D y U+180F; los veinte Cf de `_STRICT_CF`; `<>"|?*`; `:` después de
la unidad; toda unidad que no sea fija (y la consulta que falla); y cualquier componente que sea
enlace o punto de reanálisis, antes y después de `realpath`.

**Opciones.**

| Opción | Qué hace el instalador ante un origen que el lanzador rechazaría | A favor | En contra | Veredicto |
|---|---|---|---|---|
| **R1. Rechazar** | Exit 1 antes de escribir nada, también con `-DryRun`, con mensaje fijo que dice qué hacer | Una sola definición de origen válido; nunca queda un puntero inservible; es el patrón que ya usa `Get-SourceProblem` | Regresión: quien instalaba desde un clon bajo una junction, una carpeta de OneDrive con reanálisis, un disco extraíble o un disco RAM (los agentes funcionaban; sólo fallaban los comandos) ya no puede instalar desde ahí | **Recomendada (D37)** |
| R2. Instalar sin puntero | Instala los 29 archivos, no escribe el puntero y avisa por stderr | No rompe instalaciones que hoy funcionan | Deja skills instaladas sin lanzador utilizable; un puntero anterior quedaría apuntando a otro clon; más ramas y más pruebas | Alternativa |
| R3. Sólo avisar | Escribe el puntero igual y avisa | Cambio mínimo | No alinea nada: el puntero sigue siendo rechazado | Descartada |

**Diseño para R1.** Dos funciones, las dos antes de `# Canales de salida` (contrato de las pruebas
estáticas) y con motivo fijo, sin eco de la ruta:

- `Get-SourceProblem` sigue siendo **función pura del texto** y autocontenida (el arnés de
  `tests/test_sl_launcher.py` la extrae sola, desde `function Get-SourceProblem(` hasta el primer
  `\n}\n`; no puede depender de otra función ni de variables del script). Suma los rechazos de
  texto del lanzador. Objetivo verificable: **todo texto que `launcher._text_reason` rechaza, lo
  rechaza `Get-SourceProblem`**; y el corpus `SOURCE_GOOD` sigue aceptado.
- `Get-SourceDiskProblem` (nombre orientativo): tipo de unidad (sólo `Fixed`; cualquier otro tipo y
  la consulta que falla se rechazan: falla cerrado) y recorrido de cada componente de la ruta, desde
  la raíz de la unidad, rechazando el que sea punto de reanálisis o no exista. Se llama justo
  después de `Get-SourceProblem`, antes de mirar `-Target`. El tipo de unidad debe poder falsearse
  **sólo** desde las pruebas (con `patch_script`), nunca por un parámetro del script.

Trampas que el desarrollador debe conocer:

- .NET itera por unidad UTF-16. Un carácter fuera del plano básico (por ejemplo U+1F600, que está en
  `SOURCE_GOOD`) son dos unidades: mirar la categoría de la mitad baja suelta da `Surrogate`. El
  rechazo de Cs debe aplicarse sólo a sustitutos **sin pareja**, y los selectores de variante
  U+E0100 a U+E01EF se comparan por punto de código, no por unidad.
- Cn sale de las tablas de .NET, más viejas: el instalador rechazará caracteres que Python sí
  conoce como asignados (por ejemplo, emoji o letras de versiones recientes de Unicode). Es más
  estricto que el lanzador en ese borde. Queda como límite documentado (D38). Los veinte Cf de
  `_STRICT_CF` se listan además de forma explícita, para no depender de cómo los clasifique .NET.
- El mensaje del exit 1 dice la salida: ejecutar `install.ps1` desde la ruta real del clon (el
  destino de la junction), en un disco fijo, sin los caracteres no admitidos. ASCII, sin acentos.
- `install.ps1` va en ASCII puro: los puntos de código se escriben como números.
- `ConvertTo-SourceBytes`, el marcador `# Origen:` y las anclas `# Paso N:` no se tocan.

**El lanzador.** Sólo cambia su docstring (retirar «PENDIENTE sin tarea asignada» y decir que el
instalador rechaza ya lo mismo) y, si procede, comentarios. Se conservan los dos grupos de mensaje
(`MSG_SOURCE` y `MSG_SOURCE_STRICT`): un puntero escrito por un instalador anterior, o un clon que
pasó a estar bajo un enlace después de instalar, siguen existiendo, y «mueve el clon y reinstala»
sigue siendo el consejo correcto. Es un archivo gestionado: se regenera el manifiesto y quien
reinstala verá `ACTUALIZAR` en el lanzador.

**Pruebas que cambian.** `SourceDefinition.test_the_message_groups_match_what_the_installer_accepts`
afirma hoy que lo «estricto» el instalador lo **acepta** y que acepta exactamente veinte Cf: falla a
propósito al alinear. Se reemplaza por la afirmación nueva (caso R3 de 3.6). 
`test_it_agrees_with_get_source_problem_and_is_stricter` se revisa: la igualdad exacta sobre el
corpus de T3 se mantiene; «el lanzador es más estricto» pasa a «el instalador rechaza todo lo que
el lanzador rechaza».

### 3.2 Línea 2: `sl_cli` entrega el contenido validado

**Situación.** En `resume`, la vista previa (`launcher.py clear`) valida carpeta y archivo y ata la
huella; después el modelo lee el archivo con su herramienta, que sigue enlaces y no está atada a la
huella. Entre las dos cosas el archivo puede cambiar.

**Opciones.**

| Opción | Cómo | A favor | En contra | Veredicto |
|---|---|---|---|---|
| **A. Forma `clear show`** (valor posicional) | `sl_cli clear show` valida con `_inspect_owned` y, de **la misma lectura**, imprime el contenido y la huella | El lanzador no cambia: `show` ya cabe en su alfabeto de valores (`[a-z0-9_/-]{1,64}`); el conjunto de subcomandos no cambia (tablas del README y `CodeTruth` intactas); el lanzador ya instalado lo admite | `clear x` deja de ser siempre exit 2: `show` es el único valor admitido (caso Q8 de la Fase 10 se ajusta); la skill pasa de dos a tres líneas de invocación | **Recomendada (D40)** |
| B. Opción `--show` | Bandera nueva | Gramática más clásica | Cambia `OPTION_FLAGS` del lanzador (archivo gestionado, lógica nueva); hasta reinstalar, el lanzador instalado la rechaza | Alternativa |
| C. Subcomando nuevo (`read`) | Octavo subcomando | Separa leer de borrar | Cambia `sl_cli.COMMANDS`, `launcher.SUBCOMMANDS`, las tablas de subcomandos del README, `SUBCOMMANDS` de `tests/test_phase8_readme.py` y la prueba que ata ambos conjuntos | Descartada |
| D. La vista previa imprime siempre el contenido | Sin forma nueva | Menos piezas | Al preparar, la vista previa volcaría el archivo recién escrito; rompe el contrato «nunca imprime el contenido» de las formas que sólo validan o borran | Descartada |

**Contrato de `clear show` (opción A).**

```
python -I -B tools/sl_cli.py --target DIR --cwd RUTA clear show
```

- Misma carpeta (`_resolve_folder`) y misma inspección que `clear`. **Una sola lectura**: los bytes
  que se validan (marcador, UTF-8 estricto, tope, un solo enlace duro, sin reanálisis) son los que
  se imprimen y los que entran en la huella. El hash y el contenido no pueden divergir.
- Endurecimiento de esa lectura: comparar la identidad del archivo abierto (`fstat`) con la del
  `lstat` previo, como hace `read_source` del lanzador, para que un cambio entre `lstat` y la
  apertura dé `bad`. Aplica a todas las formas de `clear`.
- Salida, en este orden: `Alcance: proyecto <ruta>`; el contenido, **cada línea con un prefijo fijo**
  (propuesto: barra vertical y un espacio) y pasada por `visible_escapes` (controles, bidi y
  caracteres invisibles salen como `<U+XXXX>`; CRLF se normaliza a LF); una línea de cierre fija con
  el número de líneas entregadas; y `Huella del borrado: <12 hex>` con el mismo texto de
  `MSG_CLEAR_TOKEN`. Ninguna línea del archivo puede hacerse pasar por una línea de `sl_cli`: todo
  lo que viene del archivo lleva el prefijo y nada más lo lleva.
- La huella es la del dominio `clear`, la misma que imprime `clear`: `clear --confirm HUELLA`
  funciona tras `clear show` sin otro paso.
- **Tope de entrega** (D41): se mide sobre el texto ya renderizado (con prefijos y escapes), no
  sobre los bytes del archivo. Si lo supera: mensaje fijo, sin contenido, **sin huella** y exit 1.
  `clear` (la vista previa sin contenido) añade en ese caso una línea fija de aviso, para que la
  forma de preparar lo detecte antes de `/clear`.
- `missing`: mensaje fijo, exit 0, sin contenido. `bad`: mensaje fijo, exit 1, sin contenido.
- `clear show --confirm ...`, `clear show x`, `clear otro`: exit 2 antes de leer nada.
- No escribe, no borra y no lanza procesos. Los códigos de salida literales del módulo no cambian.
- Las formas `clear` y `clear --confirm HUELLA` siguen sin imprimir contenido.

**Skill (`tools/commands_src/clear.md`).**

- `resume`, paso 1: la línea pasa a ser `python -I -B "$HOME/.claude/synclayer/launcher.py" clear show`.
  Sustituye a la vista previa y a la lectura: el paso 2 («the reading») ya no usa las herramientas
  de archivo para `sl-handoff.md`. El contenido son sólo las líneas con el prefijo.
- Si falta la línea de cierre, falta la huella, el número de líneas no coincide o el código de
  salida no es 0: no se usa el contenido, no se pregunta nada, no se cae a las herramientas de
  archivo y se avisa en español (igual que hoy ante un fallo del paso 1).
- La comparación de `Alcance:` con la carpeta del proyecto, la comprobación de `.gitignore`, el
  tratamiento como dato, el resumen, los descartados, las dos preguntas y el borrado con
  `--confirm` no cambian.
- Preparar (sin argumento): sigue usando `clear` (sin contenido) tras el segundo pase; el tope de
  escritura del archivo baja al que D41 fije, y la línea de aviso de `clear` por tamaño se trata
  como fallo («no escribas `/clear`»).
- Tres líneas de invocación, cada una en su bloque cercado, con el subcomando justo tras la ruta del
  script: `clear`, `clear show` y `clear --confirm <huella>`.
- La segunda pasada de preparar sigue leyendo el archivo con la herramienta de archivo (lo acaba de
  escribir el propio modelo): fuera de alcance.

**Efecto en la superficie.** Con A: `sl_cli.COMMANDS` y `launcher.SUBCOMMANDS` no cambian;
`synclayer/launcher.py` no cambia por esta línea; cambian la plantilla, las dos skills generadas y
por tanto el manifiesto (quien reinstala ve `ACTUALIZAR` en las dos skills de `clear`). En el
README cambian la descripción de `/sl-clear` y de las formas de `clear`, y los límites; **no** las
tablas de subcomandos ni las de códigos de salida. `rules/agentes.md` no se toca (sigue en el tope
de 15 líneas).

**Lo que no cierra.** El modelo recibe el contenido por la salida de una orden de shell: sigue
siendo dato no confiable (inyección entre sesiones), ahora con marco fijo. Un archivo versionado en
un repositorio ajeno sigue pasando la validación si tiene el marcador. El `Write` al preparar sigue
atravesando enlaces.

### 3.3 Línea 3a: `status` (S2 y S3) y P8

- **S2.** `status` imprime el aviso de D15 cuando el proyecto actual tiene configuración de proyecto
  o estado de proyecto (D42): la frase «decide si versionas…» y las líneas sugeridas para
  `.gitignore`, con el **mismo texto** que los recordatorios del modo proyecto de `install.ps1`
  (una prueba ata las dos fuentes), más la frase de que SyncLayer no consulta git. Texto fijo; no se
  llama a git ni se lee `.gitignore`. Sin configuración ni estado de proyecto no aparece.
- **S3.** `_project_installed` devuelve hoy el estado `ausente` tanto sin archivo de estado como con
  un estado válido cuyas copias no existen; `_project_notes` imprime entonces `MSG_NO_STATE`, que es
  falso en el segundo caso. Se distingue un tercer valor (estado válido sin copias) con su mensaje
  fijo propio. Hay que revisar **todos** los usos de `installed[1] == "ausente"` (`cmd_status`,
  `_effective_line`, `_project_notes`, y lo que use `_inherit_*`) para que el resto de la salida no
  cambie: la línea de `Copias del proyecto` y el nivel efectivo quedan como están.
- **P8.** `StaticGuarantees.test_the_project_resolution_never_runs_git` ya existe, con `ast` y
  mutantes ejecutados, y cubre lo alcanzable desde `_resolve_project`. Hueco: `_resolve_folder` (la
  carpeta de `clear`) no es raíz del recorrido. Cierre propuesto: el verificador recorre las dos
  raíces y suma un mutante sobre `_resolve_folder`; sin cambio de código de producción. Con eso P8
  se da por cerrado en el backlog, dicho como lo que es: defensa en profundidad que se esquiva; la
  garantía sigue siendo la prueba de comportamiento con el hook de eventos del intérprete.

### 3.4 Línea 3b: H2, estado estricto de proyecto cerrado a los cinco roles de copia

Hoy `Read-State`, con `$script:StrictProjectState`, acepta hasta 12 entradas con cualquier
`agents/<nombre>.md`. El instalador ya calcula, antes de leer el estado, los roles de copia (los de
`$LevelAgents` cuyo frontmatter no lleva `hook`). Cambio: en modo proyecto, cada `path` del estado
debe ser `agents/<rol>.md` de uno de esos roles, sin repetidos y como mucho tantos como roles de
copia; cualquier otra cosa es **estado ausente** (nunca `ACTUALIZAR`, nunca `HUERFANO`), con el
motivo fijo de siempre, que el llamador no muestra. `dest` sigue con sus reglas (rol o alias).
Queda igual que la regla de `_strict_state` de `sl_cli`. Sin `-Project` nada cambia.

Efecto visible: un estado de proyecto con una entrada de un rol que no es de copia (por ejemplo, de
un origen futuro con otro conjunto) se trata como ausente; las copias intactas salen `IGUAL` y las
distintas `MODIFICADO` (exit 3), que es el comportamiento que ya existe para un estado ilegible.

### 3.5 Línea 4: ventana residual del borrado (L1), evaluación

**Dónde está la ventana.** `_delete_owned` inspecciona (`_inspect_owned`: carpetas del área, `lstat`
del archivo, lectura y hash), vuelve a validar la cadena (`_folder_chain`) y las carpetas del área,
y llama a `os.unlink(path)` con una **ruta**. Entre el último `lstat` y el `unlink`, quien pueda
escribir en un ancestro, en la carpeta del proyecto o en las carpetas del área puede cambiar lo que
esa ruta resuelve.

**Qué daño cabe en esa ventana.**

| Cambio en la ventana | Qué borra `os.unlink` | Daño |
|---|---|---|
| El archivo pasa a ser un enlace simbólico | El enlace, no su destino | Ninguno fuera |
| El archivo pasa a ser un enlace duro a un archivo de fuera | Ese nombre; el otro nombre queda | Ninguno fuera |
| El archivo se cambia por otro contenido | Un archivo con ese nombre de lista cerrada, sin el hash esperado | Acotado: se pierde un archivo que puso el atacante |
| **Una carpeta de la cadena o del área pasa a ser una junction** | El archivo del mismo nombre relativo **en otra carpeta** | **El único caso con daño real**: por ejemplo `agents/<rol>.md` de otra carpeta `.claude` |

**Qué se puede hacer en Windows con sólo biblioteca estándar.** Python 3.12 en Windows no tiene
`dir_fd` para `os.unlink` ni abre carpetas con `os.open`. Quedan estas vías:

| Opción | Qué hace | Efecto sobre la ventana | Costo |
|---|---|---|---|
| A. Comparar identidad | `_inspect_owned` guarda la identidad (`st_dev`, `st_ino`) del archivo y de cada carpeta; `_delete_owned` la compara en su último `lstat` | **Reduce**: detecta cualquier cambio hasta el último `lstat`; la ventana entre ese `lstat` y `os.unlink` sigue | Bajo. Sin dependencias nuevas |
| **B. Fijar las carpetas con un handle y luego `os.unlink`** | Con `ctypes` (biblioteca estándar): abrir cada carpeta del área, y la del proyecto, con `CreateFileW` sin seguir reanálisis y **sin compartir borrado**, comprobar por el handle que es carpeta, que no es reanálisis y que su identidad es la inspeccionada; con los handles abiertos, repetir el `lstat` del archivo y llamar a `os.unlink`; cerrar | **Cierra el caso con daño** (la redirección por carpeta) **si se confirma la hipótesis**: mientras el handle está abierto sin compartir borrado, la carpeta no puede renombrarse, borrarse ni cambiarse por una junction. Lo que le pase al archivo dentro de la carpeta fijada cae en las tres primeras filas de la tabla de daño | Medio. `ctypes` entra en `sl_cli` (hoy no lo importa directamente): lista cerrada de funciones en los verificadores estáticos; eventos nuevos en las pruebas del hook del intérprete; rama POSIX sin tocar |
| C. Borrar por handle | Abrir el **archivo** sin seguir reanálisis, validar y leer por ese handle y borrar con `SetFileInformationByHandle` | **Cierra del todo**: se borra el objeto que se validó | Alto. Rompe el contrato «una sola llamada a `os.unlink`», `unlink_problems` y la garantía por el hook de eventos (el borrado ya no sale como evento de `os`); reescribe la lectura acotada |
| D. No hacer nada | Límite documentado | Ninguno | Ninguno |

**Respuesta honesta.** La ventana **no puede cerrarse del todo** sin la opción C, y C cuesta la
garantía de pruebas que hoy sostiene el borrado. Con B se puede cerrar la parte que hace daño, pero
**sólo si** se confirma en este equipo que un handle de carpeta abierto sin compartir borrado
impide renombrarla y sustituirla, y qué pasa con sus ancestros: es una hipótesis, no un hecho de
este plan. Con A la ventana sólo se reduce. En POSIX no se promete nada: la rama no corre aquí.

**Propuesta (D44).** A siempre (barata, sin dependencias) y B **condicionada a un experimento**
que es el primer paso de T7: pruebas de caracterización, en carpetas temporales, que midan (1) si
con el handle abierto falla renombrar la carpeta del área, la del proyecto y un ancestro; (2) si
`os.unlink` de un archivo de dentro sigue funcionando; (3) si se puede crear una junction con ese
nombre mientras tanto. Si (1) falla para la carpeta fijada o (2) falla, B se descarta, T7 entrega
sólo A y el límite queda documentado con lo medido. Si (1) se cumple para la carpeta fijada pero no
para los ancestros, se fijan todas las carpetas de la cadena que el proceso pueda abrir y se
documenta cuáles no. C queda como candidata de backlog. Si el propietario prefiere no pagar el
costo de B, la alternativa es «sólo A» (misma unidad, más pequeña) o D (la fase pierde una unidad).

### 3.6 Casos de prueba

Instalador, origen (T1 y T2; rojos primero en `tests/test_install.py`):

- R1. Un origen con cada clase de carácter estricto (U+2028, U+2029, uso privado, no asignado,
  sustituto suelto, selector de variante, U+034F, los veinte de `_STRICT_CF`, `<>"|?*`, `:` tras la
  unidad): exit 1 en `-DryRun` y en real, mensaje fijo sin la ruta, nada escrito. Donde el sistema
  de archivos no permita crear la carpeta, el caso va por la función extraída.
- R2. `SOURCE_GOOD` (incluido el carácter fuera del plano básico) sigue aceptado; los casos 9 a 14
  de T3 de la Fase 8 (`test_f8t3_*`) pasan sin relajar aserciones.
- R3. Sustituye a `test_the_message_groups_match_what_the_installer_accepts`: sobre el corpus
  (`SOURCE_GOOD`, `SOURCE_BAD`, `INSTALLER_CF_TEXTS`, `STRICT_ONLY_TEXTS` y todos los Cf de
  `unicodedata`), si `launcher._text_reason` no es `None`, `Get-SourceProblem` dice `PROBLEM`; y
  ningún Cf queda aceptado por el instalador. Con control de mutación: quitar un rechazo de la
  función hace fallar la prueba.
- R4. Supuesto 7: sobre una muestra de puntos de código que Python clasifica como Cn (límites de
  bloque incluidos), el instalador rechaza todos.
- R5. Clon alcanzado por una **junction real**: ejecutar `install.ps1` por la ruta de la junction da
  exit 1 en los dos modos, sin escribir nada en el destino; por la ruta real, instala.
- R6. Tipo de unidad falseado con `patch_script` (extraíble, CD, disco RAM, desconocido, consulta
  que lanza): exit 1; `Fixed`: sigue.
- R7. Estáticas: las funciones nuevas están antes de `# Canales de salida`; `# Origen:` sigue en una
  línea; `install.ps1` sigue en ASCII sin BOM; `F4T6_GOLDEN` sin cambio.
- R8. De punta a punta (`Case41InstalledEndToEnd`): sigue `NUEVO=29`, árbol de 31; el lanzador
  instalado sigue corriendo `status` y `clear`.

Instalador, estado de proyecto (T3):

- R9. Estado de proyecto con una entrada de un rol que no es de copia (el rol con guarda, un rol
  fijo, un nombre inventado), con seis entradas, o con un rol repetido: se trata como ausente; nunca
  `ACTUALIZAR` ni `HUERFANO`; el motivo no se muestra. Los 44 `test_f9t1_*` pasan sin relajar.
- R10. Estado válido de cinco roles, con y sin alias: comportamiento idéntico al de antes (salida
  comparada).

`status` y P8 (T4):

- R11. S2: con configuración o estado de proyecto, `status` imprime las líneas del aviso, iguales a
  las de `install.ps1` (prueba que lee las dos fuentes); sin ellos, no aparecen; no hay evento de
  proceso nuevo ni lectura de `.gitignore` (hook de eventos).
- R12. S3: estado válido con las copias borradas a mano: sale el mensaje nuevo y **no**
  `MSG_NO_STATE`; sin archivo de estado y con configuración: sale `MSG_NO_STATE` como hoy; el resto
  de las líneas de `status` no cambia en los dos casos.
- R13. P8: el verificador de git cubre `_resolve_project` y `_resolve_folder`; un mutante en cada
  raíz y en un ayudante común falla.

`clear show` (T5; en `tests/test_sl_clear.py`):

- R14. Archivo válido: imprime `Alcance:`, las líneas con prefijo, el cierre con el número de líneas
  y la huella; la huella es **igual** a la de `clear` sobre el mismo archivo; el archivo queda byte
  a byte igual; ningún evento de escritura, borrado ni proceso.
- R15. `clear show` y después `clear --confirm` con esa huella: borra. Editar el archivo entre los
  dos pasos: exit 1, nada borrado.
- R16. Contenido hostil: una línea que imita `Huella del borrado:`, otra que imita el cierre, bidi,
  NUL, CR sueltos: toda línea del archivo sale con prefijo y escapada; fuera del prefijo sólo hay
  líneas de `sl_cli`.
- R17. `bad` (sin marcador, no UTF-8, dos enlaces duros, junction en `.synclayer`, carpeta con ese
  nombre) y `missing`: sin contenido; códigos 1 y 0. Texto renderizado por encima del tope: exit 1,
  sin contenido y sin huella; `clear` imprime la línea de aviso de tamaño.
- R18. Gramática: `clear show --confirm <hex>`, `clear show x`, `clear otro`, `clear show --global`:
  exit 2 antes de leer. `CodeTruth` sigue pasando. El lanzador acepta `["clear", "show"]` sin
  cambios en su código (`git diff` vacío en `synclayer/launcher.py` por esta tarea).
- R19. La identidad del archivo abierto se compara con la del `lstat` previo (prueba con el archivo
  sustituido entre las dos llamadas, inyectando la sustitución).

Skill (T6; en `tests/test_commands.py`):

- R20. Exactamente tres líneas de invocación en bloques cercados (`clear`, `clear show`,
  `clear --confirm <huella>`), ninguna otra orden; las gemelas difieren sólo en el nombre.
- R21. Frases fijadas nuevas, con mutantes que ejecutan el verificador: el contenido son sólo las
  líneas con el prefijo; `resume` no lee `sl-handoff.md` con las herramientas de archivo; sin cierre
  o sin huella no se usa; sin caída a las herramientas de archivo; el tope de escritura nuevo. La
  frase retirada («…which only reads and never prints the content of the file») no puede quedar.
- R22. El prefijo y la línea de cierre de la skill son los que imprime `sl_cli` (prueba que ata las
  dos fuentes, como la del marcador). `Case50To52Handoff` y `skills/sl-handoff/SKILL.md` sin cambio.
  `build_commands.py --check` y `build_manifest.py --check` en verde.

Borrado (T7; en `tests/test_sl_clear.py` y `tests/test_sl_project.py`):

- R23. Caracterización (sólo Windows; se salta fuera): las tres mediciones de 3.5, con su resultado
  escrito en el mensaje de la prueba.
- R24. Opción A: sustituir el archivo, la carpeta del área o la del proyecto por otro objeto con
  otra identidad entre la inspección y el borrado (inyectado): `kept`, nada borrado.
- R25. Opción B, si se adopta: con la carpeta del área cambiada por una junction en el punto
  inyectado, no se borra nada en el destino de la junction; los handles se cierran siempre (también
  ante una excepción); si no se puede fijar la carpeta, no se borra (falla cerrado).
- R26. Regresión: `InheritAudited`, `OnlyTheInheritCodeDeletes`, los casos Q1 a Q9 de la Fase 10 y
  `unlink_problems` siguen en verde; el módulo conserva una sola llamada a `os.unlink`. Si entra
  `ctypes`: verificador estático con lista cerrada de funciones y mutantes, y los eventos nuevos
  admitidos en las pruebas del hook son sólo esos.

## 4. Tareas

Reglas (las de las Fases 8 a 10): prueba roja primero; destinos, proyectos, `HOME` y `USERPROFILE`
siempre temporales; anclas de `install.ps1` sin mover; manifiesto regenerado con cada cambio de un
archivo gestionado; un `sindri` fresco por tarea y después `salomon`, con `hector` donde se indica;
commits sin etiquetas de coautoría; ningún agente corre la suite completa salvo `anubis` en el
cierre; ningún agente termina con tareas de fondo vivas. **Todo secuencial**: T1, T2 y T3 comparten
`install.ps1` y `tests/test_install.py`; T4, T5 y T7 comparten `tools/sl_cli.py`; todas comparten
`PLAN.md`. Ninguna puede ir en paralelo.

### Paso previo (sesión principal; no cuenta como unidad)

- El propietario confirma o cambia D37 a D45.
- `hermes` comprueba en la documentación oficial el tope de salida de la herramienta de shell de
  Claude Code (supuesto 5) y devuelve el número y la fuente; con eso se fija D41.
- Alta de la fase en `PLAN.md` y en el README: fila «11. Depuración del backlog», 0 de 8; el global
  se recalcula (4.6).
- En el backlog, las entradas que esta fase toma pasan a «En curso», con enlace a este plan.

### Fase A: instalador

#### T1. Origen del puntero: rechazos de texto — tamaño M — revisión de seguridad

- **Objetivo:** `Get-SourceProblem` rechaza todo texto que `launcher._text_reason` rechaza (3.1).
- **Archivos:** `install.ps1` (sólo `Get-SourceProblem` y su comentario), `tests/test_install.py`,
  `tests/test_sl_launcher.py` (`SourceDefinition`: R3 sustituye a
  `test_the_message_groups_match_what_the_installer_accepts`; ajuste de
  `test_it_agrees_with_get_source_problem_and_is_stricter` y de las listas del corpus si cambian de
  significado).
- **Pasos:**
  1. Pruebas rojas R1 (parte de texto), R2, R3, R4 y la parte de R7.
  2. Ampliar la función, autocontenida, con las trampas de 3.1 (sustitutos con pareja, puntos de
     código fuera del plano básico, lista explícita de los veinte Cf).
  3. Mensaje fijo ampliado, ASCII, sin la ruta.
- **Pruebas:** de `tests.test_install`, las clases y pruebas de origen y puntero (`test_f8t3_*` y
  las nuevas) y las estáticas; `tests.test_sl_launcher`; `tests.test_rename`.
- **Aceptación:**
  - R1 (texto), R2, R3 y R4 pasan;
  - ningún Cf del corpus completo queda aceptado por el instalador;
  - `synclayer/launcher.py` sin cambios en esta tarea;
  - `install.ps1` ASCII sin BOM; anclas sin mover.
- **Dependencias:** paso previo. **Revisa:** `salomon` y `hector` (entrada no confiable: la ruta del
  origen; definición única de origen válido).

#### T2. Origen del puntero: unidad fija y reanálisis; docstring del lanzador — tamaño M — revisión de seguridad

- **Objetivo:** el instalador rechaza un clon en una unidad que no es fija o con un componente que
  es punto de reanálisis (3.1), y el lanzador deja de declarar el pendiente.
- **Archivos:** `install.ps1` (función de disco nueva antes de `# Canales de salida`, su llamada
  tras `Get-SourceProblem`, y el comentario del bloque), `tests/test_install.py`,
  `synclayer/launcher.py` (sólo docstring y comentarios), `install-manifest.json` (regenerado),
  `tests/test_sl_launcher.py` (si alguna prueba cita el texto del docstring).
- **Pasos:**
  1. Pruebas rojas R5, R6 y el resto de R7.
  2. Función de disco con el tipo de unidad falseable sólo por `patch_script`; falla cerrado.
  3. Docstring del lanzador; `python -B tools/build_manifest.py`.
  4. Correr R8.
- **Pruebas:** de `tests.test_install`, las de origen, puntero, modo `-DryRun` y las estáticas;
  `tests.test_sl_launcher` (incluida `Case41InstalledEndToEnd`); `tests.test_manifest`.
- **Aceptación:**
  - R5 y R6 pasan en los dos modos, sin escritura en el destino;
  - la lógica del lanzador no cambia (el diff de `synclayer/launcher.py` es sólo texto de
    documentación; `StaticGuarantees` del lanzador en verde);
  - `python -B tools/build_manifest.py --check` sale con 0;
  - `Case41InstalledEndToEnd` en verde con los conteos de `tests/managed_ref.py` sin tocar.
- **Dependencias:** T1. **Revisa:** `salomon` y `hector` (instalador de punteros, rutas, enlaces).
- **Aviso:** si la carpeta temporal del equipo está bajo un punto de reanálisis, las pruebas del
  instalador que copian el origen a esa carpeta fallarían con exit 1: las pruebas afectadas deben
  saltarse con motivo explícito en ese caso, como ya hace `test_the_resolved_real_clone_is_accepted`.

#### T3. H2: estado de proyecto cerrado a los roles de copia — tamaño S — revisión de seguridad

- **Objetivo:** 3.4.
- **Archivos:** `install.ps1` (`Read-State`, rama `$script:StrictProjectState`, y el paso del
  conjunto de roles de copia), `tests/test_install.py`.
- **Pasos:** pruebas rojas R9 y R10; cambio mínimo en la rama estricta; comentario al día.
- **Pruebas:** de `tests.test_install`, las `test_f9t1_*` y las nuevas; `tests.test_sl_project`
  (clase `EndToEndWithRealPowerShell`).
- **Aceptación:** R9 y R10 pasan; sin `-Project` la salida es idéntica (las pruebas de regresión
  byte a byte existentes en verde); el motivo del rechazo no se imprime.
- **Dependencias:** T2 (mismo archivo). **Revisa:** `salomon` y `hector` (entrada no confiable de un
  repositorio ajeno).

### Fase B: `sl_cli` y skills

#### T4. `status`: S2 y S3; cierre de P8 — tamaño S

- **Objetivo:** 3.3.
- **Archivos:** `tools/sl_cli.py` (`_project_installed`, `_project_notes`, `cmd_status`, mensajes),
  `tests/test_sl_project.py` (incluido el verificador de git y sus mutantes), `tests/test_sl_cli.py`
  si alguna expectativa de `status` cambia.
- **Pasos:** pruebas rojas R11, R12 y R13; mensaje nuevo y tercer valor de estado, revisando todos
  los usos de `"ausente"`; líneas de S2 con texto atado a `install.ps1`; ampliar el verificador.
- **Pruebas:** `tests.test_sl_project`, `tests.test_sl_cli`, `tests.test_commands` (frases de la
  skill `status`, por si alguna cita la salida), `tests.test_rename`.
- **Aceptación:** R11 a R13 pasan; `status` sigue saliendo con 0; ningún evento de proceso nuevo; la
  ruta del proyecto sigue siendo la única ruta que sale sin `--show-paths`.
- **Dependencias:** T3. **Revisa:** `salomon`. `hector` no interviene (texto fijo, sin entrada nueva).

#### T5. `sl_cli clear show` — tamaño M — revisión de seguridad

- **Objetivo:** el contrato de 3.2.
- **Archivos:** `tools/sl_cli.py` (`build_parser`, `cmd_clear`, `_inspect_owned` o un ayudante que
  comparta su única lectura, mensajes y constantes del prefijo, del cierre y del tope),
  `tests/test_sl_clear.py`, `tests/test_sl_cli.py` (gramática, verificadores),
  `tests/test_sl_launcher.py` (el lanzador acepta `["clear", "show"]`).
- **Pasos:**
  1. Pruebas rojas R14 a R19.
  2. En verde y sin cambio de comportamiento: hacer que la inspección entregue los bytes leídos a
     quien los pida, sin una segunda lectura. Las pruebas de las Fases 9 y 10 son la red.
  3. Forma `show`, renderizado con prefijo y `visible_escapes`, cierre, tope sobre lo renderizado,
     aviso de tamaño en `clear`.
  4. Comparación de identidad entre `lstat` y el archivo abierto.
- **Pruebas:** `tests.test_sl_clear`, `tests.test_sl_cli`, `tests.test_sl_project`,
  `tests.test_sl_launcher`, `tests.test_phase8_readme` (`CodeTruth`).
- **Aceptación:**
  - el contenido impreso y la huella salen de la misma lectura (R14, R15);
  - ninguna línea del archivo sale sin prefijo ni sin escapar (R16);
  - `clear` y `clear --confirm` siguen sin imprimir contenido;
  - `synclayer/launcher.py` sin diff; conjunto de códigos literales sin cambio;
  - `clear show` no escribe, no borra y no lanza procesos (hook de eventos).
- **Dependencias:** T4 y D40, D41. **Revisa:** `salomon` y `hector` (entrada no confiable que llega
  al modelo, inyección por la salida, rutas, lectura acotada).
- **Aviso:** es compatible hacia atrás: las skills instaladas siguen funcionando con el `sl_cli`
  nuevo del árbol de trabajo.

#### T6. Plantilla y skills de `/sl-clear` con contenido validado — tamaño M — revisión de seguridad

- **Objetivo:** la skill de 3.2.
- **Archivos:** `tools/commands_src/clear.md`; `skills/sl-clear/SKILL.md` y
  `skills/synclayer-clear/SKILL.md` (generadas, nunca a mano); `install-manifest.json`;
  `tests/test_commands.py` (`Q10To14Clear`, `CLEAR_PHRASES`, `clear_problems`, el conteo de líneas
  de invocación de las skills híbridas); `tools/build_commands.py` sólo si su regla de plantilla
  híbrida cuenta líneas; `tests/test_phase10_docs.py` y `tests/test_phase8_readme.py` sólo si una
  frase fijada del README o de la guía queda falsa (ajuste mínimo, supuesto 4).
- **Pasos:** pruebas rojas R20 a R22; editar la plantilla; `python -B tools/build_commands.py`;
  `python -B tools/build_manifest.py`.
- **Pruebas:** `tests.test_commands`, `tests.test_phase8_docs`, `tests.test_phase10_docs`,
  `tests.test_manifest`, `tests.test_ui_static` (`NoHiddenChars`); `build_commands.py --check`.
- **Aceptación:**
  - R20 a R22 pasan; salida ASCII, LF, sin caracteres ocultos;
  - `skills/sl-handoff/SKILL.md` y `skills/synclayer-handoff/SKILL.md` sin diff;
  - `rules/agentes.md` sin diff (sigue en 15 líneas no vacías);
  - ninguna frase afirma nada **[V]** como probado.
- **Dependencias:** T5 (prefijo, cierre y tope salen de `sl_cli`). **Revisa:** `salomon` y `hector`
  (inyección entre sesiones, confirmación del borrado, que no quede un camino de lectura por las
  herramientas de archivo).
- **Aviso:** las skills nuevas sólo llegan a `~/.claude/skills/` al reinstalar; T5 y T6 se integran
  juntas.
- **Notas de T6 (hecha, 2026-12-08).**
  - Desviación: `resume` mantiene la vista previa `clear` como paso 1 y añade `clear show` como
    paso 2, en lugar de sustituirla. La vista previa sigue dando `Alcance:` y la huella; `clear show`
    entrega el contenido validado.
  - El `Aviso:` de tamaño tras el segundo pase lo pide la sección 3.2.
  - La línea `|` sola (prefijo sin texto) cuenta como línea vacía con prefijo.
  - Revisión: `salomon` aprobado con observaciones, sin Critical ni Important; `hector` sin
    Critical, High ni Medium (2 Low corregidos).

#### T7. Ventana del borrado (L1) — tamaño M — revisión de seguridad

- **Objetivo:** 3.5 según D44: experimento, opción A y, si el experimento lo permite, opción B.
- **Archivos:** `tools/sl_cli.py` (`_inspect_owned`, `_delete_owned`, `_owned_folders`, y un
  ayudante de fijado si entra B), `tests/test_sl_clear.py`, `tests/test_sl_project.py`,
  `tests/test_sl_cli.py` (`unlink_problems`, `os_problems`, `import_problems` y sus mutantes si
  entra `ctypes`).
- **Pasos:**
  1. Pruebas de caracterización R23 y **alto**: `sindri` reporta lo medido; la sesión principal
     decide con el propietario, por `AskUserQuestion`, si B sigue (sólo si el resultado no es el
     esperado en 3.5; si lo es, sigue sin preguntar).
  2. Pruebas rojas R24; identidad en la inspección y comparación antes de borrar.
  3. Si B sigue: pruebas rojas R25; fijado con lista cerrada de funciones de `ctypes`; cierre de
     handles en todos los caminos; falla cerrado.
  4. R26; docstring de `_delete_owned` con el límite que quede, redactado con lo medido.
- **Pruebas:** `tests.test_sl_clear`, `tests.test_sl_project`, `tests.test_sl_cli`.
- **Aceptación:**
  - una sola llamada a `os.unlink` en el módulo, dentro de `_delete_owned` (R26);
  - un cambio de identidad del archivo o de una carpeta antes del último `lstat` no borra nada (R24);
  - si entra B: R25 pasa y ningún handle queda abierto;
  - `level --inherit` y `clear` se comportan igual en los casos sin ataque (pruebas de las Fases 9 y
    10 sin relajar);
  - el docstring y el reporte dicen qué parte de la ventana queda, sin llamarla cerrada si no lo
    está.
- **Dependencias:** T5 (misma función de inspección). **Revisa:** `salomon` y `hector` (borrado,
  rutas, enlaces, llamadas nativas).
- **Notas de T7 (hechas por `sindri`, 2026-12-08, sin commitear):**
  - Experimento R23 (Windows 11, `ctypes` + `CreateFileW` con `FILE_LIST_DIRECTORY`, compartir `READ|WRITE` sin
    `DELETE`, `BACKUP_SEMANTICS|OPEN_REPARSE_POINT`; script en el scratchpad, no versionado): **resultado el esperado**.
    Con el handle abierto: (1) renombrar la carpeta fijada falla (winerror 32); renombrar proyecto, `.claude` y un
    ancestro también falla (winerror 32 si se fija toda la cadena; winerror 5 si sólo se fija la más profunda, es
    decir, basta fijar la última para bloquear a todos los ancestros); (2) `os.unlink` de un archivo de dentro
    funciona; (3) con la carpeta sin poder moverse no se puede poner una junction en su lugar (`rmdir` también falla).
    Control con `FILE_SHARE_DELETE`: la carpeta fijada sí se renombra, se sustituye por una junction y el archivo
    desaparece de su ruta. Tras cerrar el handle todo vuelve a ser posible.
  - Implementado: A (identidad `st_dev`/`st_ino` de la raíz, de las carpetas de `_owned_folders` y del archivo, tomada
    ANTES de inspeccionar y comparada tras fijar; sin identidad, falla cerrado) y B (`_pin_folders`/`_unpin`, `ctypes`
    sólo en `_kernel32`, `_pin_folders` y `_unpin`; fija la raíz y las carpetas del área; si no puede fijar, `failed` y
    no se borra; handles cerrados en `finally`). Fuera de Windows sólo A. `import ctypes` sale de `PROCESS_IMPORTS`;
    lo vigila `ctypes_problems` (lista cerrada, con mutantes ejecutados). Pruebas: `Q11Window` y `Q11Characterization`
    en `tests/test_sl_clear.py`, `CtypesVerifier` en `tests/test_sl_cli.py`.
  - Límite que queda (para el docstring y el README): entre el último `lstat` y `os.unlink`, dentro de la carpeta
    fijada, el archivo aún puede cambiarse (enlace, enlace duro, otro contenido): se pierde a lo sumo un archivo con ese
    nombre de la lista cerrada, nunca algo fuera. No se cierra del todo (opción C, backlog). Rama POSIX sin verificar.
  - Corrección tras la revisión (`salomon` Important y `hector` Medium, mismo hallazgo): la cadena de ancestros se
    validaba ANTES del fijado y no se repetía; un ancestro cambiado por una junction entre las dos dejaba pasar el
    `unlink` por la junction. Ahora, con las carpetas fijadas y dentro del `try`, `_delete_owned` repite `_folder_chain`,
    el `lstat` de `_owned_folders` y la comparación de identidad antes del `unlink`. Queda ABIERTO, y así lo dicen los
    docstrings: la rama POSIX y los sistemas de archivos sin identidad (sin verificar), un doble intercambio de un
    ancestro, ida y vuelta, entre la primera cadena y el fijado, y la escritura dentro de la carpeta fijada entre el
    último `lstat` y `os.unlink`. Además: `_kernel32` carga una sola vez (caché) y solo la llaman `_pin_folders` y
    `_unpin`; `_pin_folders` cierra lo abierto si algo lanza a mitad; `ctypes_problems` prohíbe llamar a `_kernel32`
    fuera de esas dos funciones; el hook de eventos vigila `ctypes.dlopen` y `ctypes.dlsym` (R26).
  - Revisión (2026-12-08): `salomon` ronda 1 CAMBIOS REQUERIDOS (1 Important, el ancestro cambiado por una junction
    entre la validación y el fijado, y R26), corregidos; ronda 2 aprobado con observaciones. `hector` ronda 1: 1 Medium
    corregido (el mismo hallazgo) y 4 Low; ronda 2 sin Critical, High ni Medium. Lo que queda abierto está en el
    backlog, «Pendientes de la Fase 10», entradas de T7 (a) a (f).
  - Cierre de T7 (2026-12-08): 7 de 8; fase 11 = 7 ÷ 8 = 87,5 %; global = (1000 + 100 × 7 ÷ 8) ÷ 11 = 1087,5 ÷ 11 =
    98,86 % (99 %); coincide con la fila k = 7 de la sección 4.6.

### Cierre (lo coordina la sesión principal; cuenta como una unidad)

Un solo agente que escribe a la vez; en este orden:

- **C1. `anubis` (sólo pruebas):** crea `tests/test_phase11_docs.py` en rojo (README: «Comandos»,
  «Límites de los comandos», «Límites del instalador», «Instalación», «Nivel por proyecto» y
  «Pruebas»; `docs/agentes.md` si nombra las formas de `/sl-clear`; `CLAUDE.md`; `HISTORY.md`;
  backlog) y lo suma a `PARAMETRIZED` de `tests/test_rename.py` (sin nombres de agente como
  literal). Ajusta las pruebas de documentación existentes que fijen frases ya falsas.
- **C2. `shakespeare`:** README (el instalador rechaza ya los orígenes que el lanzador rechaza, con
  la regresión para clones bajo junction, OneDrive o disco no fijo; `clear show` y el nuevo flujo de
  `resume`; el aviso de `status`; el estado de proyecto cerrado; lo que queda de la ventana del
  borrado, con lo medido), `docs/agentes.md` si hace falta (archivo gestionado y transformado: usa
  `<nombre>` y `<alias>`; regenerar el manifiesto), `CLAUDE.md` (comandos, contratos con las
  pruebas, lo no obvio), `HISTORY.md`, `PLAN.md` y el backlog: cerrar las entradas hechas y dejar
  «Pendientes de la Fase 11» con lo que quede.
- **C3. `anubis`:** suite completa con la salida a la vista, sin procesos pesados en paralelo y con
  tope duro; casos R1 a R26 cubiertos; recuento nuevo para `CLAUDE.md` y el README.
- **C4. `hector`** sobre T1 a T3 y T5 a T7: origen del puntero, estado de proyecto, contenido que
  llega al modelo, borrado.
- **C5. `salomon`** sobre el cambio completo contra `main`.
- **C6.** Memoria del proyecto, por la sesión principal. Los hallazgos Critical o Important los
  corrige `sindri` y los vuelve a revisar quien los encontró.
- **V7 (propietario; fuera del conteo):** reinstalar desde el clon real y reiniciar la sesión;
  comprobar que `install.ps1 -DryRun` sigue saliendo con 0 en su equipo; `/sl-clear`, `/clear` y
  `/sl-clear resume` en un proyecto de prueba, mirando que el contenido llega entero por la orden,
  que un archivo largo no se use recortado y que el aviso de permiso aparece; `/sl-status` en un
  proyecto con nivel propio, mirando el aviso de `.gitignore`.

### 4.6 Unidades y aritmética

La Fase 11 tiene **8 unidades**: T1 a T7 y el cierre. El paso previo y V7 no cuentan.

| Frente | Unidades |
|---|---|
| A. Instalador | 3 (T1, T2, T3) |
| B. `sl_cli` y skills | 4 (T4, T5, T6, T7) |
| C. Cierre | 1 |

La fase se suma al plan general con el mismo peso: once fases. Con las fases 1 a 10 al 100 %, el
global es (1000 + 100 × k ÷ 8) ÷ 11.

| k | Fase 11 | Cuadros | Global | Mostrado | Cuadros |
|--:|--:|--:|--:|--:|--:|
| 0 | 0 % | 0 | 1000 ÷ 11 = 90,91 % | 91 % | 9 |
| 1 | 12,5 % (13 %) | 1 | 1012,5 ÷ 11 = 92,05 % | 92 % | 9 |
| 2 | 25 % | 3 | 1025 ÷ 11 = 93,18 % | 93 % | 9 |
| 3 | 37,5 % (38 %) | 4 | 1037,5 ÷ 11 = 94,32 % | 94 % | 9 |
| 4 | 50 % | 5 | 1050 ÷ 11 = 95,45 % | 95 % | 10 |
| 5 | 62,5 % (63 %) | 6 | 1062,5 ÷ 11 = 96,59 % | 97 % | 10 |
| 6 | 75 % | 8 | 1075 ÷ 11 = 97,73 % | 98 % | 10 |
| 7 | 87,5 % (88 %) | 9 | 1087,5 ÷ 11 = 98,86 % | 99 % | 10 |
| 8 | 100 % | 10 | 1100 ÷ 11 = 100,00 % | 100 % | 10 |

Al dar de alta la fase el global **baja de 100 % a 91 %**: es lo esperado al sumar una fase. Las
mitades se redondean hacia arriba (2,5 cuadros son 3; 7,5 son 8). Si el propietario elige D en D44
(no tocar el borrado), la fase tiene 7 unidades y el global es (1000 + 100 × k ÷ 7) ÷ 11: 90,91 %,
92,21 %, 93,51 %, 94,81 %, 96,10 %, 97,40 %, 98,70 % y 100 %.

## 5. Riesgos

| Riesgo | Mitigación |
|---|---|
| Regresión de instalación: un clon bajo junction, OneDrive con reanálisis o disco no fijo deja de instalar (antes instalaba y sólo fallaban los comandos) | D37 lo decide el propietario; mensaje fijo con la salida; se documenta en «Límites del instalador»; V7 lo comprueba en su equipo antes de integrar |
| El instalador rechaza caracteres que Python conoce y .NET no (Cn por tablas viejas) | Límite documentado (D38); el sentido que importa (nunca escribir un puntero que el lanzador rechaza) queda cubierto por R3 y R4 |
| Sustitutos y puntos de código fuera del plano básico mal tratados en PowerShell | Trampa descrita en 3.1; `SOURCE_GOOD` con U+1F600 y R2 |
| Las pruebas del instalador fallan en un equipo con la carpeta temporal bajo reanálisis | Salto con motivo explícito (aviso de T2); se anota como límite |
| El arnés que extrae `Get-SourceProblem` se rompe si la función deja de ser autocontenida | Regla de diseño de 3.1; `tests.test_sl_launcher` en las pruebas de T1 |
| La herramienta de shell recorta el contenido y el modelo usa un traspaso incompleto | Tope sobre lo renderizado, línea de cierre con el número de líneas, y la skill no usa nada sin cierre y huella; aviso de tamaño al preparar; tope real comprobado por `hermes` (**[V]** hasta entonces) |
| El contenido imita líneas de `sl_cli` (huella falsa, cierre falso, instrucciones) | Prefijo fijo en toda línea del archivo y `visible_escapes`; R16; la huella válida es sólo la de una línea sin prefijo |
| Generalizar la lectura de `_inspect_owned` rompe `level --inherit` o `clear` | Paso en verde sin cambio de comportamiento, con las pruebas de las Fases 9 y 10 como red, sin relajar aserciones |
| La skill conserva un camino de lectura por las herramientas de archivo | Frase fijada y frase retirada con mutantes (R21); revisión de `hector`; límite inherente: son pruebas de presencia de frases |
| La hipótesis del handle de carpeta no se cumple | Experimento antes de escribir código (R23); con resultado adverso T7 entrega sólo la opción A y el límite se documenta con lo medido |
| `ctypes` en `sl_cli` debilita los verificadores y las pruebas del hook de eventos | Lista cerrada de funciones con mutantes; eventos admitidos sólo los de esas funciones; una sola llamada a `os.unlink` intacta |
| Handles sin cerrar dejan carpetas bloqueadas en el proyecto del usuario | Cierre en todos los caminos, con prueba (R25); falla cerrado si no se puede fijar |
| Cambiar el valor `ausente` de `_project_installed` altera otras líneas de `status` o el plan de `--inherit` | Revisión de todos los usos; R12 compara el resto de la salida |
| Skills nuevas instaladas frente a `sl_cli` del árbol de trabajo, y al revés | T5 es compatible hacia atrás; T5 y T6 se integran juntas; reinstalar al cerrar |
| Documentación al cierre: una prueba de documentación existente queda roja a mitad de fase | Supuesto 4: el task que la rompe ajusta el texto mínimo; C1 y C2 completan |
| Conteos de archivos tocados por error | No hay archivo gestionado nuevo; `tests/managed_ref.py` no se toca; `Case41InstalledEndToEnd` lo vigila |

## 6. Decisiones

### 6.1 Ya decididas

- Alcance de la fase: las cuatro líneas de la sección 1 (propietario, 2026-12-08).
- Heredadas: todo secuencial (D12); huella en toda operación que borra (D11); el archivo de
  traspaso se lee como dato y el borrado espera la respuesta del usuario (D25, D26).

### 6.2 Preguntas abiertas (propuestas de este plan; el propietario confirma antes de empezar)

| | Propuesta | Alternativa | Efecto si cambia |
|---|---|---|---|
| **D37** | El instalador **rechaza** (exit 1, también con `-DryRun`) un origen que el lanzador rechazaría (R1 de 3.1) | R2: instalar sin escribir el puntero y avisar | Con R2, T2 crece (rama sin puntero, puntero anterior, avisos) y las skills pueden quedar instaladas sin lanzador utilizable |
| **D38** | Se acepta que el instalador sea **más estricto** que el lanzador con caracteres que .NET no conoce (Cn por tablas viejas) | Listas explícitas de rangos en lugar de la categoría | Con la alternativa, más datos duplicados entre `install.ps1` y el lanzador y una prueba que los ate |
| **D39** | El lanzador conserva los dos mensajes (`MSG_SOURCE`, `MSG_SOURCE_STRICT`); sólo cambia su docstring | Unificar en un mensaje | Cambia lógica de un archivo gestionado y sus pruebas |
| **D40** | El contenido validado sale por la forma **`clear show`** (valor posicional; lanzador y conjunto de subcomandos sin cambio) | `--show` (cambia `OPTION_FLAGS` del lanzador) o un subcomando nuevo (cambia las tablas de subcomandos del README y `CodeTruth`) | Con un subcomando nuevo: lanzador, manifiesto, README y `tests/test_phase8_readme.py` |
| **D41** | Tope de entrega medido sobre el texto renderizado; valor propuesto 24 000 caracteres, a fijar con lo que `hermes` encuentre; el tope de escritura de la skill baja a un valor coherente (propuesto 20 KB) y `clear` avisa si el archivo no cabría | Mantener 64 KB y confiar sólo en la detección de recorte | Con la alternativa, un traspaso largo se escribe, pasa la vista previa y luego `resume` no puede usarlo |
| **D42** | `status` muestra el aviso de D15 **sólo** cuando el proyecto tiene configuración o estado de proyecto, con el texto de `install.ps1` | Mostrarlo siempre que haya proyecto, o sólo una línea que remita al README | Sólo texto y la condición de R11 |
| **D43** | H2: un estado de proyecto que no sea exactamente de roles de copia es **ausente** | Aceptarlo ignorando las entradas de más | Con la alternativa, más ramas en `Read-State` y un estado «parcialmente válido» |
| **D44** | L1: opción **A siempre y B condicionada al experimento** de T7; C al backlog | Sólo A; o D (no tocar y documentar: la fase queda en 7 unidades) | Tamaño de T7; con D cambia la tabla de 4.6 |
| **D45** | 8 unidades, con la documentación en el cierre (C1 a C6) | Una T8 de documentación aparte: 9 unidades | Cambia la tabla de 4.6 |

Sin respuesta, el plan se ejecuta con las propuestas. D37, D40 y D44 son las que cambian qué se
construye.

## 7. Sin verificar (no se documenta como probado)

- El tope real de salida de la herramienta de shell de Claude Code y cómo recorta (principio, final
  o medio).
- Que un handle de carpeta abierto sin compartir borrado impida renombrarla, borrarla o cambiarla
  por una junction, y qué pasa con sus ancestros (lo mide T7).
- Que el conjunto «no asignado» de .NET Framework contenga al de Python 3.12 (lo comprueba R4 sobre
  una muestra, no sobre todos los puntos de código).
- El efecto en Claude Code real de la skill nueva: que el modelo trate como contenido sólo las
  líneas con prefijo, que no lea el archivo por su cuenta, el aviso de permiso de `clear show` y el
  efecto de las reglas `permissions.ask`.
- Unidades de red mapeadas, `subst`, discos extraíbles y discos RAM reales (las pruebas falsean el
  tipo de unidad); carpetas de OneDrive con Files On-Demand reales.
- Enlaces simbólicos reales sin privilegio (pruebas saltadas), la rama POSIX, PowerShell 7 y la
  suite completa sobre el estado final hasta el cierre.
