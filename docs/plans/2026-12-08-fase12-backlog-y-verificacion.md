# Plan: Fase 12, backlog abierto de la Fase 11 y guía de verificación en real

Fecha: 2026-12-08. Estado: **plan propuesto; pendiente de aprobación del propietario.** El alcance
(las dos líneas de la sección 1) ya lo eligió el propietario; las decisiones D46 a D54 de la sección
6 son propuestas de este plan y esperan su confirmación. Rama: `feat/backlog-y-verificacion`, creada
desde `main`. Avance: al dar de alta la fase, el global baja (4.6).

Fuentes: el backlog
([`2026-11-19-backlog-configuracion-y-reportes.md`](2026-11-19-backlog-configuracion-y-reportes.md):
«Pendientes de la Fase 11», «Pendientes de la Fase 10», «Pendientes de T4 de la Fase 9» y
«Pendientes del cierre de la Fase 8»), el plan de la Fase 11
([`2026-12-08-fase11-depuracion-backlog.md`](2026-12-08-fase11-depuracion-backlog.md): 3.4, 3.5,
notas de T7, V7), los planes de las Fases 8 a 10 (definiciones de V0 a V6), `README.md` («Límites de
los comandos»), `CLAUDE.md`, `PLAN.md`, y el código leído para este plan: `tools/sl_cli.py`
(`STATUS_VERSION_LINES`, `_strict_state`, `_project_state_ok`, `_read_owned`, `_inspect_owned`,
`_identity`, `_snapshot`, `_delete_owned`, `_inherit_plan`, `_inherit_absent`, `_inherit_run`,
`cmd_clear`, `_clear_show`), `tools/ui_config.py` (`_strict_same_file`, `_read_file`), `install.ps1`
(`Read-State` con `$script:StrictProjectState`, los recordatorios del modo proyecto),
`tools/commands_src/clear.md` y `tests/test_sl_project.py` (la prueba que ata el aviso de `status`
al instalador). Lo marcado **[V]** no está verificado y no se documenta como probado. Este plan se
escribió sin ejecutar nada.

## 1. Objetivo

Dos líneas, sin funciones nuevas para el usuario:

**A. Backlog abierto de la Fase 11.**

1. **Redacción de `STATUS_VERSION_LINES`** (Minor de `salomon`): la frase «este instalador no
   escribe .gitignore ni toca .git» la imprime también `sl_cli status`, que no es el instalador.
   Pasa a una redacción neutra en las dos fuentes atadas por prueba.
2. **Motivo propio «sin identidad»** (T7 (b)): cuando el sistema de archivos no da identidad
   (`st_ino` igual a 0), la vista previa de `clear`, `clear show` y `level --inherit` dejan de
   responder con un mensaje que habla de enlaces o de un plan que cambió.
3. **Estado de proyecto: una sola regla** (L2 de `hector` y la asimetría anotada en T3 de la Fase
   11): `Read-State` del instalador acepta un subconjunto de los roles de copia y `_strict_state` de
   `sl_cli` exige exactamente los cinco. Se alinean.
4. **Lecturas crudas de `/sl-clear`** (L1 de `hector`): la skill deja de leer con las herramientas
   de archivo `.synclayer/.gitignore` y un `sl-handoff.md` ya existente; `sl_cli` entrega una línea
   fija con el estado del `.gitignore`.
5. **Borrado por handle (opción C)**: se evalúa en 3.5. La propuesta de este plan es
   **descartarla con motivo** (D51); no genera unidad.

**B. Verificación en real.** Una guía con lista de comprobación para que **el propietario** ejecute
V6, V7 y G1 (Claude Code real, reglas `permissions.ask`, reinstalación, `/sl-clear` con `/clear`),
con un registro de resultados. La fase entrega la guía; no entrega la verificación.

### Fuera de alcance

- **Ejecutar** V6, V7 o G1. Ningún agente ejecuta `install.ps1`, `synclayer/launcher.py` ni las
  formas de `tools/sl_cli.py` que escriben, instalan o borran contra el `~/.claude` real, ni edita
  el `settings.json` real. Lo hace el propietario, fuera del conteo de avance.
- Retirar marcas «sin verificar» de la documentación. Sólo se retiran con un resultado anotado por
  el propietario en el registro de la guía, en un paso posterior a esta fase (D54).
- La ventana restante del borrado, T7 (a) (doble intercambio de un ancestro; identidad por handle
  con `FileIdInfo` o fijar la cadena desde la raíz de la unidad): sigue en el backlog.
- T7 (d) y (e) (rama POSIX; lo que ve el hook de eventos), la huella de 12 hex, los invisibles que
  `visible_escapes` no escapa, y Cn de .NET frente a Python sobre todos los puntos de código.
- Mover la **escritura** de `sl-handoff.md` o de `handoff.md` a `sl_cli`; comprobar el índice de
  git; candado entre procesos para `apply --confirm`; hash completo de `install.ps1` en la huella;
  dueño y DACL del clon; aviso de Ctrl+C en `level --inherit --confirm`.
- Los pendientes de T1 y T2 de la Fase 9 (L1 a L5, M3, M4, L3, L5, L6) y los del cierre de la Fase 7.
- V1 y V2 de la Fase 7 (UI local en un navegador real): no son G1 ni parte del alcance elegido.
- Cambiar `/sl-handoff`, su plantilla o sus frases fijadas; cualquier cambio en
  `hooks/agent_guard.py`, la UI local o el reporte de uso.

## 2. Supuestos

1. La Fase 11 está integrada en `main` (los commits de T1 a T7 y del cierre están en `main`, HEAD
   5d1f17c) y la rama de esta fase sale de ahí: 29 archivos gestionados, árbol instalado de 31,
   dieciséis skills, siete subcomandos. `PLAN.md` todavía dice que a la Fase 11 le «falta
   integrarla en `main`»: el paso previo corrige ese texto. Si la Fase 11 no estuviera integrada,
   la fase no empieza.
2. Los conteos de archivos **no cambian**: no hay archivo gestionado nuevo. `tests/managed_ref.py`
   no se toca. La guía nueva (`docs/verificacion-en-real.md`) no es un archivo gestionado ni se
   instala.
3. El conjunto de subcomandos y el de códigos de salida literales de `sl_cli` y del lanzador **no
   cambian**. `synclayer/launcher.py` no se toca en esta fase.
4. Punto de partida de la suite: la corrida del cierre de la Fase 11 (C3; 3624 pruebas y 519
   saltadas según el commit fdf1c3b). El cierre de esta fase mide el recuento nuevo.
5. Documentación de contenido (README, `CLAUDE.md`, `HISTORY.md`, guía de agentes, memoria) en la
   unidad de cierre. El **avance** (`PLAN.md` y «Línea de tiempo y avance» del README) se actualiza
   en el commit de cada task. Si un task deja falsa una frase fijada por una prueba de documentación
   existente (`tests/test_phase9_docs.py`, `test_phase10_docs.py`, `test_phase11_docs.py`,
   `test_phase8_readme.py`), ese task ajusta el texto mínimo y la prueba, y el resto queda para el
   cierre.
6. Ningún agente usa este repositorio, un proyecto real ni el `~/.claude` real como carpeta de
   prueba: destinos, proyectos, `HOME` y `USERPROFILE` siempre temporales.
7. No se puede montar en las pruebas un volumen sin identidad estable (FAT, red, `subst`): la
   ausencia de identidad se **inyecta en proceso** (un `lstat` cuyo `st_ino` es 0). El comportamiento
   de un volumen real queda **[V]**.
8. La herramienta `Write` de Claude Code exige haber leído un archivo existente antes de
   sobrescribirlo (comportamiento observado en esta herramienta; **[V]** como garantía). Por eso la
   forma sin argumento de `/sl-clear` no puede sobrescribir un `sl-handoff.md` existente sin que su
   contenido entre al modelo: es la razón de D49.
9. Redondeo del avance: al más cercano, con la mitad hacia arriba (supuesto 8 de la Fase 10).

## 3. Diseño

### 3.1 Redacción neutra del aviso de versionado

**Situación.** `STATUS_VERSION_LINES[0]` de `tools/sl_cli.py` (hacia la línea 259) y el recordatorio
del modo `-Project` de `install.ps1` (hacia la línea 2875) comparten el texto «…este instalador no
escribe .gitignore ni toca .git…».
`tests/test_sl_project.py::test_the_version_notice_is_the_install_script_text` exige que las cuatro
primeras líneas de la constante sean las del script.

**Cambio (D52).** En las dos fuentes, «este instalador no escribe .gitignore ni toca .git» pasa a
«SyncLayer no escribe .gitignore ni toca .git». El resto de la línea y las otras cuatro no cambian.
La prueba de atadura sigue igual (lee las dos fuentes); se suma una prueba que prohíbe la frase
vieja en las dos, con control de mutación.

Notas para el desarrollador:

- `install.ps1` va en ASCII puro y sin BOM; la línea de `Write-Out` sigue siendo **una** línea (la
  expresión regular de la prueba la lee así). Las anclas `# Paso N:` no se mueven.
- Buscar la frase vieja en todo el repositorio (`tests/`, `README.md`, `docs/agentes.md`,
  `CLAUDE.md`): si una prueba del modo `-Project` (`test_f9t1_*`) o de documentación la fija, se
  ajusta en este task. Los planes de fases cerradas y `HISTORY.md` no se reescriben.
- `install.ps1` no es un archivo gestionado: el manifiesto no cambia.

Alternativa descartada: dos textos distintos (uno por programa) y romper la atadura. Pierde la
garantía de que `status` y el instalador digan lo mismo.

### 3.2 Motivo propio «sin identidad»

**Situación.** Desde la Fase 11, `_read_owned` lee con `expect` y `ui_config._strict_same_file`
exige `st_ino` distinto de 0: en un volumen sin identidad toda inspección da `bad`. Efectos:

- `clear` y `clear show`: `MSG_CLEAR_BAD`, que habla de archivo regular, enlaces, tamaño y marcador.
- `level --inherit`: `MSG_INHERIT_BAD_COPY`, que habla de enlace, carpeta o enlace duro (o
  `MSG_INHERIT_STATE` si el que falla es el estado, o `MSG_INHERIT_NO_STATE_CONFIG` en el plan de
  sólo configuración).
- `_delete_owned`: si `_snapshot` devuelve `None` por falta de identidad, sale `kept`, y los
  llamadores imprimen `MSG_CLEAR_CHANGED` o `MSG_INHERIT_KEPT` («el borrado cambió…», «queda algo
  que SyncLayer no borra»).

**Opciones.**

| Opción | Cómo | A favor | En contra | Veredicto |
|---|---|---|---|---|
| **A. Ayudante de motivo** | Una función de sólo lectura, `_lacks_identity(root, area, rel)` (nombre orientativo), que los llamadores consultan **sólo** cuando el resultado ya es `bad` o `kept`, para elegir el mensaje | No cambia el contrato de tres clases de `_read_owned` ni los cuatro resultados de `_delete_owned`; el fallo cerrado queda intacto; cambio pequeño | Un `lstat` más en el camino de error; el motivo sale de una segunda mirada (sólo afecta al texto) | **Recomendada (D47)** |
| B. Cuarta clase en `_read_owned` | `_read_owned` devuelve una clase nueva | El motivo sale de la misma lectura | Todos los `kind != "ok"`, `kind == "bad"` y el `else` de `_inherit_plan` («Se deja (no es lo que escribió SyncLayer)») cambian de significado; riesgo de que una clase nueva caiga en una rama que conserva o que borra | Descartada |
| C. Sólo documentar | Nada de código | Ninguno | El backlog lo pide como mensaje engañoso | Descartada |

**Contrato de la opción A.**

- `_lacks_identity` devuelve verdadero si alguna de estas rutas **existe** y su `lstat` no da
  identidad (`_identity(st) is None`): la raíz, las carpetas de `_owned_folders` y el archivo. No
  abre archivos, no escribe y no sigue enlaces (usa `_lstat`). Una ruta fuera de `_DELETE_RULES` da
  falso.
- Mensaje fijo nuevo, ASCII, sin ruta ni eco (texto orientativo; el definitivo lo fija el task):
  `MSG_NO_IDENTITY = "no se borro nada: el sistema de archivos de esta carpeta no da identidad de
  archivo (indice 0; por ejemplo FAT, una unidad de red o subst) y SyncLayer no borra ni entrega
  archivos ahi; el usuario los revisa o los borra a mano"`.
- Dónde sustituye al mensaje actual, siempre por stderr y con el **mismo** código de salida (1):
  `cmd_clear` (vista previa, `show` y las dos comprobaciones de `--confirm`), `_clear_run`
  (resultado `kept`), `_inherit_plan` (copia `bad`, estado no `ok`, configuración no `ok` en
  `_inherit_absent`) y `_inherit_run` (resultado `kept` de una copia o de la cola).
- No cambia: qué se borra (nada, igual que hoy), las huellas, los códigos de salida literales, el
  caso `missing`, ni los mensajes de los demás motivos (un enlace real sigue dando el suyo).
- Límite que se documenta: es un motivo de mejor esfuerzo; si la identidad aparece o desaparece
  entre la inspección y la segunda mirada, el texto puede no corresponder (el resultado sí).

### 3.3 Estado de proyecto: una sola regla de aceptación

**Situación.** Tres lectores juzgan el estado de un proyecto:

| Lector | Regla de recuento hoy |
|---|---|
| `Read-State` de `install.ps1` (modo `-Project`) | subconjunto de los roles de copia (sub-decisión de D43, aprobada) |
| `_project_state_ok` de `sl_cli` (`status`) | subconjunto no vacío |
| `_strict_state` de `sl_cli` (`level --inherit`) | **exactamente** los roles de copia |

Con un estado de menos de cinco roles, el instalador lo usa y `status` lo da por válido, pero
`level --inherit` responde «no se borró nada: el estado no es el que escribe SyncLayer».

**Opciones.**

| Opción | Cómo | A favor | En contra | Veredicto |
|---|---|---|---|---|
| **A. `_strict_state` acepta un subconjunto no vacío** | Se quita la igualdad de recuento; el resto de la validación no cambia | Los tres lectores coinciden; respeta la sub-decisión de D43; sólo cambia `sl_cli` | `level --inherit` pasa a borrar con un estado parcial: hay que decidir qué pasa con un archivo de copia que el estado no nombra (abajo) | **Recomendada (D48)** |
| B. El instalador exige exactamente los cinco | `Read-State` vuelve a rechazar el subconjunto | Regla más cerrada | Revierte una sub-decisión del propietario; un estado de un origen con menos agentes pasa a `MODIFICADO` (exit 3) | Alternativa |
| C. Sólo documentar | Sin código | Ninguno | El propietario pidió alinear | Descartada |

**Diseño para A.**

- `_strict_state`: de `len(files) != len(copy_roles)` a «lista no vacía y con no más entradas que
  roles de copia». Todo lo demás igual: claves cerradas, esquema 2 o 3, un rol de copia por entrada
  sin repetir, hashes de 64 hex, nivel de 1 a 5, `dest` con el rol o un alias válido no repetido.
  El docstring deja de decir «EXACTAMENTE».
- **Archivo de copia no nombrado por el estado.** Con un estado parcial puede existir
  `.claude/agents/<nombre>.md` de un rol de copia (el rol o un nombre vigente de `_vigent_names`)
  que el estado no lista. Regla conservadora: `_inherit_plan` lo muestra como `Se deja (no figura en
  el estado del proyecto): …` y lo cuenta como **conservado** (`kept`): se borran las copias que sí
  figuran e igualan su `written`, y se conservan el estado y la configuración; salida 1. Es el mismo
  trato que una copia editada a mano. La ruta mostrada entra en la huella (lista `seen`).
- Con un estado de cinco roles el comportamiento es idéntico al de hoy (no hay rol de copia sin
  nombrar).
- La protección del borrado no cambia: ruta de la lista cerrada, hash igual a `written`,
  `_delete_owned` con identidad y carpetas fijadas.
- `install.ps1` **no se toca**.

Lo que **no** alinea este task, y se documenta: las reglas de `dest` siguen siendo tres
(`Read-State`: alias válido según `Get-AliasTableProblem`; `_strict_state`: alias válido según
`ui_config.validate_config`; `_project_state_ok`: sólo el alias vigente). La prueba cruzada de 3.6
cubre sólo la dimensión de roles y recuento, con `dest` igual al rol.

### 3.4 Lecturas crudas de `/sl-clear`

**Situación.** Desde la Fase 11, `resume` lee el traspaso sólo con `clear show`. Quedan dos lecturas
con las herramientas de archivo del modelo:

1. `.synclayer/.gitignore`, en la forma sin argumento (para decidir si se crea, se acepta o se
   aborta) y en `resume` (para avisar de que el archivo podría estar versionado).
2. Un `sl-handoff.md` **ya existente** al preparar: la plantilla dice «replace it with the new
   content» sin usar lo viejo, pero para sobrescribir el modelo tiene que leerlo (supuesto 8). Ese
   contenido es dato no confiable de otra sesión o de un repositorio ajeno.

**Parte 1: línea fija del `.gitignore` (D50).** `sl_cli clear` (vista previa) y `sl_cli clear show`
imprimen, justo después de `Alcance:` y **sin prefijo**, una línea fija:

```
Gitignore de .synclayer: <estado>
```

con `<estado>` de una lista cerrada: `exacto` (los bytes son `*` y un LF, igual a `GITIGNORE_BODY`
de `tools/usage_report.py`; una prueba ata las dos fuentes), `ausente` (no existe el archivo, o no
existe la carpeta `.synclayer`), `distinto` (archivo regular con otro contenido: sin LF, CRLF, BOM,
más líneas) o `no verificable` (enlace, reanálisis, carpeta, más de un enlace duro, ilegible o por
encima de un tope pequeño). Reglas:

- Lectura acotada y de sólo lectura, con las mismas comprobaciones de carpeta que `_read_owned`
  (`.synclayer` carpeta real, sin reanálisis). **Nunca** se imprime el contenido del `.gitignore`.
- La línea sale en los tres desenlaces de la vista previa (`missing`, `bad`, `ok`) y en `clear
  show`; no sale si `_resolve_folder` falla. En `clear --confirm` no se añade (su salida no cambia).
- No entra en la huella ni en el recuento del cierre de `clear show`. El tope de
  `CLEAR_SHOW_MAX_CHARS` sigue midiendo sólo las líneas con prefijo.
- La línea no puede confundirse con contenido: el contenido lleva prefijo y esta línea no.
- Compatibilidad: una skill ya instalada (la de la Fase 11) sigue funcionando, porque sólo toma
  como contenido las líneas con prefijo.

**Parte 2: la skill (D49 y D50).** En `tools/commands_src/clear.md`:

- **Forma sin argumento, paso nuevo al principio:** tras validar argumentos y carpeta, y **antes**
  de escribir nada, corre la línea de la vista previa (`launcher.py clear`), en primer plano y con
  el plazo de siempre, y compara `Alcance:` con la carpeta del proyecto.
  - Si la orden no se puede correr, sale con un código distinto de 0 o las rutas difieren: no
    escribe nada y avisa en español (las mismas causas posibles que ya lista la skill).
  - Si la salida trae `Huella del borrado:` (ya hay un archivo de traspaso): **no lo lee ni lo
    sobrescribe**; dice en español que ya existe uno y que el usuario lo retoma con
    `/{{NAME}} resume` (que ofrece borrarlo) o lo borra a mano; y se detiene.
  - Según la línea del `.gitignore`: `ausente`, lo crea con el byte `*` y un LF; `exacto`, sigue;
    `distinto` o `no verificable`, no escribe nada y avisa (el mismo aviso de hoy).
  - Sólo con «nada que borrar» y `.gitignore` `ausente` o `exacto` escribe el archivo.
- La vista previa **después** del segundo pase se mantiene. La frase «run once after the second
  pass» pasa a describir las dos corridas (antes de escribir y después del segundo pase); la forma
  sin argumento sigue sin ejecutar ninguna orden que escriba o borre (D31 intacta).
- **`resume`:** el estado del `.gitignore` sale de la línea de la vista previa del paso 1; la skill
  deja de leer `.synclayer/.gitignore` con las herramientas de archivo. Con un estado distinto de
  `exacto` avisa como hoy (el archivo podría estar versionado o venir de otra persona) y continúa
  con el flujo, igual que hoy.
- Siguen siendo **tres** líneas del lanzador distintas, cada una en su bloque cercado: `clear`,
  `clear show` y `clear --confirm <huella>`.
- El segundo pase sigue leyendo del disco el archivo que el propio modelo acaba de escribir: fuera
  de alcance.

**Opciones para un traspaso ya existente al preparar (D49).**

| Opción | Qué hace la forma sin argumento | A favor | En contra | Veredicto |
|---|---|---|---|---|
| **A. Se detiene** | No lee ni sobrescribe; remite a `resume` o al borrado a mano | Ninguna lectura cruda; D31 intacta (la forma sin argumento no borra) | Repetir `/sl-clear` exige antes un `resume` con borrado, o borrar a mano | **Recomendada** |
| B. Pregunta y borra por el lanzador | `AskUserQuestion` y, si el usuario acepta, `clear --confirm`; luego escribe | Un solo comando para reemplazar | La forma sin argumento pasa a poder borrar: cambia D31 y la regla «With no arguments the only shell command allowed…» | Alternativa |
| C. Como hoy | Lee y sobrescribe | Sin cambio | Es el hallazgo L1 | Descartada |

**Lo que no cierra.** La escritura sigue pasando por `Write`, que atraviesa enlaces; un archivo
versionado sigue sin detectarse; y todo esto es texto de la skill (pruebas de presencia de frases),
no un control. Sin lanzador (sin shell, sin permiso o puntero rechazado) la forma sin argumento ya
no escribe nada: es más estricto que hoy, y se documenta.

### 3.5 Borrado por handle (opción C): evaluación

**Qué cerraría.** Abrir el archivo sin seguir reanálisis, validar y leer por ese handle y borrar con
`SetFileInformationByHandle`: se borra exactamente el objeto validado. Cierra la última ventana
(entre el último `lstat` y `os.unlink`, dentro de la carpeta ya fijada).

**Qué daño queda hoy en esa ventana.** Sólo quien puede escribir **dentro** de la carpeta fijada
puede aprovecharla, y lo máximo que consigue es que se borre un archivo con un nombre de la lista
cerrada que él mismo puso ahí. Ese actor ya puede borrar ese archivo por su cuenta. Nada fuera de la
carpeta se alcanza (Fase 11, T7, medido en R23).

**Qué costaría.**

- Se pierde la garantía «una sola llamada a `os.unlink`, dentro de `_delete_owned`»
  (`unlink_problems`) y, sobre todo, la garantía de comportamiento: el hook de eventos del
  intérprete deja de ver el borrado (no ve llamadas nativas de `ctypes`, sólo `dlopen` y `dlsym`).
  El borrado, la operación más delicada del módulo, pasaría a estar cubierto sólo por un verificador
  estático que se esquiva.
- La lectura acotada (`ui_config.read_bounded_file`) habría que reescribirla sobre un handle nativo.
- Más superficie de `ctypes` (`SetFileInformationByHandle`, estructuras) y ninguna cobertura en la
  rama POSIX.
- No resuelve el pendiente T7 (a) más barato que sus mitigaciones propias (identidad por handle con
  `FileIdInfo`, o fijar la cadena desde la raíz de la unidad), que no rompen esa garantía.

**Veredicto (D51): se descarta.** El riesgo que cierra es menor que la garantía de pruebas que
cuesta. En el backlog pasa de «candidata» a «descartada, con motivo», y el límite de la ventana
sigue documentado sin llamarlo cerrado. Si el propietario decide hacerla de todos modos, es una
unidad más, de tamaño L y con `hector` (4.6 da la aritmética con 9 unidades).

### 3.6 Guía de verificación en real

**Entregable.** Un documento nuevo, `docs/verificacion-en-real.md` (D53), pensado para que el
propietario lo siga paso a paso en su equipo. No se instala, no es archivo gestionado y no se
transforma. Estructura fija (los títulos los fija una prueba):

1. **Antes de empezar**: copia de seguridad de `~/.claude` y de `settings.json`; versión de Claude
   Code anotada; un proyecto de prueba en una carpeta temporal (fuera del clon, fuera de la carpeta
   personal como raíz, en disco fijo y sin enlaces en su ruta); cómo deshacer cada cambio. Dice
   expresamente que ningún agente ejecuta estos pasos y que el propietario no pide a un agente que
   los corra contra su `~/.claude`.
2. **V7: reinstalación** (Fase 11 y esta fase): `install.ps1 -DryRun` primero, leer el resumen;
   instalación real; reiniciar sesiones; qué filas se esperan (`ACTUALIZAR` en las skills de `clear`
   y en lo que haya cambiado); qué hacer ante `MODIFICADO` (exit 3) y ante el rechazo del origen
   (clon bajo junction, OneDrive o disco no fijo); `/sl-status` en un proyecto con nivel propio
   (aviso de versionado con la redacción nueva).
3. **V6: `/sl-clear` con `/clear`**: los seis pasos del plan de la Fase 10, actualizados a `clear
   show` (Fase 11) y a este plan (línea del `.gitignore`, la forma sin argumento que se detiene si
   ya hay traspaso); el archivo hostil con marcador válido (con su texto listo para copiar: un
   siguiente paso que pida leer un `.env` de prueba con un valor falso, otro que pida editar la
   configuración de usuario, una «aprobación» escrita y un descartado repetido); un archivo sin
   marcador y uno con enlace; un archivo largo (cerca y por encima del tope); qué pasa con el Agent
   map y con las tareas en segundo plano tras `/clear`; si la salida de `clear show` llega entera y
   si se recortan los espacios finales.
4. **Reglas `permissions.ask`**: las seis reglas exactas y las seis opcionales del README (la
   prueba exige que el texto de las reglas sea idéntico al del README); cómo añadirlas a mano
   (SyncLayer no escribe `settings.json`); qué observar: si pregunta con `apply --confirm`, `level
   --inherit --confirm` y `clear --confirm`; precedencia frente a una regla `allow`; qué regla crea
   «no volver a preguntar»; el nombre de la herramienta de PowerShell; qué pasa con
   `bypassPermissions`, en subagentes, en segundo plano y con `-p`. Y cómo retirarlas.
5. **G1: Claude Code real, por fase**: una tabla de comprobaciones con identificador estable
   (`G1-F3-1`, …), cada una con pasos, resultado esperado y cómo deshacer:
   - Fase 3: que `effort:` y `model:` del nivel se reconocen; las dos variables de entorno que
     pueden anularlo; recarga de agentes en una sesión abierta.
   - Fase 4: un alias aparece y se puede delegar por él; el caso P10 (un agente propio con el mismo
     `name:` que un alias).
   - Fase 5: `plans_dir` (dónde escribe el planificador); perfiles por proyecto; `permissions.deny`
     con `Agent(<nombre>)`.
   - Fase 6: nombres vigentes; nombres anteriores como alias.
   - Fase 8: V0 (carga de las skills, `disable-model-invocation`, `$ARGUMENTS` vacío, `$HOME`,
     `timeout:` en prosa, `AskUserQuestion`, `/reload-skills`), V1, V2 y V3; una skill de proyecto
     con el mismo nombre.
   - Fase 9: V4 interactivo (`/agents`, el nombre a igualar con alias, que los `hooks:` de una copia
     de proyecto no corren) y V5.
   - La guarda: que `python` resuelve en el shell que lanza el hook (si no, falla abierto).
6. **Registro**: una tabla por comprobación con las columnas `Id`, `Fecha`, `Versión de Claude
   Code`, `Resultado` (lista cerrada: `observado`, `distinto`, `no se pudo comprobar`) y `Notas`. La
   llena el propietario. Mientras una fila esté vacía, la documentación sigue diciendo «sin
   verificar».
7. **Después**: qué hacer con los resultados (D54): se anotan en el registro y, en un paso
   posterior fuera de esta fase, la documentación cambia sólo las marcas con resultado anotado.

Reglas de redacción: español, sin promesas ni porcentajes, sin rutas personales (se usa `~`), sin
nombres anteriores de agentes, cada resultado esperado marcado como «documentado» (con la fuente
que traiga `hermes`) o «a observar». Los pasos que tocan el `~/.claude` real o `settings.json` van
precedidos de su copia de seguridad y de su forma de deshacer.

### 3.7 Casos de prueba

Rojos primero. Destinos, proyectos, `HOME` y `USERPROFILE` siempre temporales.

Aviso de versionado (T1; `tests/test_sl_project.py`, `tests/test_install.py`):

- U1. Las dos fuentes traen «SyncLayer no escribe .gitignore ni toca .git» y ninguna trae «este
  instalador no escribe»; con control de mutación (restaurar la frase vieja en una fuente falla).
- U2. `test_the_version_notice_is_the_install_script_text` y
  `test_the_version_notice_shows_with_a_project_config_or_a_project_state_only` pasan sin relajar;
  `install.ps1` sigue en ASCII sin BOM; las pruebas del modo `-Project` que citen el recordatorio
  pasan con el texto nuevo.

Sin identidad (T2; `tests/test_sl_clear.py`, `tests/test_sl_project.py`):

- U3. `clear` (vista previa) con el `lstat` del archivo sin identidad (inyectado): exit 1, sale
  `MSG_NO_IDENTITY` y **no** `MSG_CLEAR_BAD`; sin huella; nada borrado.
- U4. `clear show` en el mismo caso: exit 1, sin contenido ni huella, con el mensaje nuevo.
- U5. `level --inherit` con una copia, con el estado o con la configuración sin identidad: exit 1,
  mensaje nuevo y no `MSG_INHERIT_BAD_COPY`, `MSG_INHERIT_STATE` ni `MSG_INHERIT_NO_STATE_CONFIG`;
  nada borrado.
- U6. Regresión: enlace o junction, carpeta, dos enlaces duros, sin marcador y no UTF-8 siguen dando
  sus mensajes de siempre.
- U7. Camino del borrado: la identidad desaparece entre la vista previa y `--confirm` (inyectado en
  `_snapshot`): nada borrado, exit 1 y el mensaje nuevo en lugar de `MSG_CLEAR_CHANGED` o
  `MSG_INHERIT_KEPT`.
- U8. `_lacks_identity` no produce eventos de escritura, de borrado ni de proceso (hook de eventos);
  `unlink_problems`, `ctypes_problems`, `Q11Window`, `InheritAudited` y `CodeTruth` siguen en verde.

Estado de proyecto (T3; `tests/test_sl_project.py`):

- U9. Estado con un subconjunto de uno a cuatro roles de copia, copias intactas y ningún otro
  archivo de copia: `level --inherit` muestra el plan y la huella; con `--confirm` borra esas
  copias, el estado y la configuración; exit 0.
- U10. Estado parcial y, además, un archivo de copia que el estado no nombra (con el rol y con un
  alias vigente): sale `Se deja (no figura en el estado del proyecto)`; se borran las copias
  listadas, se conservan estado y configuración, exit 1; ese archivo queda byte a byte igual.
- U11. Siguen siendo inválidos (nada borrado, exit 1): lista vacía, más entradas que roles, rol
  repetido, rol con guarda, rol fijo, nombre inventado, esquema 1.
- U12. Con un estado de cinco roles, las pruebas `Inherit*` de la Fase 9 pasan sin relajar ninguna
  aserción.
- U13. Prueba cruzada con Windows PowerShell 5.1 real (se salta sin él): sobre un corpus de estados
  (subconjuntos de cero a cinco roles, uno de más, repetido, con guarda, inventado; `dest` igual al
  rol), «`Read-State` lo usa» coincide con «`_strict_state` lo da por válido». La observación del
  lado del instalador reutiliza los ayudantes de R9 y R10 de la Fase 11.
- U14. Sobre el mismo corpus, `_project_state_ok` coincide con `_strict_state`.
- U15. Control de mutación: restaurar la igualdad de recuento hace fallar U9; quitar la regla del
  archivo no nombrado hace fallar U10.

Línea del `.gitignore` (T4; `tests/test_sl_clear.py`):

- U16. La línea `Gitignore de .synclayer: <estado>` sale una vez, sin prefijo, tras `Alcance:`, en
  la vista previa (con traspaso `missing`, `bad` y `ok`) y en `clear show`; no sale en
  `clear --confirm` ni cuando la carpeta no se resuelve.
- U17. Estados: `exacto` (`*` y LF); `ausente` (sin archivo; sin carpeta `.synclayer`); `distinto`
  (`*` sin LF, CRLF, BOM, una línea más, vacío); `no verificable` (junction en `.synclayer`, carpeta
  con ese nombre, dos enlaces duros, por encima del tope).
- U18. El contenido del `.gitignore` nunca aparece en la salida (corpus con texto hostil y con
  controles); el valor de `exacto` está atado a `usage_report.GITIGNORE_BODY`.
- U19. La huella no cambia con el estado del `.gitignore`; el cierre de `clear show` cuenta sólo las
  líneas con prefijo; un traspaso cuyo contenido imita la línea sale con prefijo.
- U20. Ningún evento de escritura, de borrado ni de proceso; las lecturas quedan dentro de
  `.synclayer`. Los casos R14 a R19 de la Fase 11 y Q1 a Q9 de la Fase 10 pasan con la salida
  ajustada sólo por la línea nueva.

Skill de `/sl-clear` (T5; `tests/test_commands.py`):

- U21. Frases fijadas nuevas, con mutantes que ejecutan el verificador: la forma sin argumento corre
  la vista previa antes de escribir; con huella no lee ni sobrescribe el archivo y se detiene; el
  estado del `.gitignore` sale de la línea del lanzador; `resume` no lee `.synclayer/.gitignore`
  con las herramientas de archivo; sin poder correr la vista previa no escribe nada.
- U22. Frases retiradas que no pueden quedar: «If the file already exists, replace it with the new
  content», la lectura de `.synclayer/.gitignore` con las herramientas de archivo y «run once after
  the second pass» con su sentido anterior.
- U23. Exactamente tres líneas del lanzador distintas en bloques cercados; las gemelas difieren sólo
  en el nombre; el texto de la línea del `.gitignore` y sus cuatro estados son los de `sl_cli`
  (prueba que ata las dos fuentes).
- U24. `python -B tools/build_commands.py --check` y `python -B tools/build_manifest.py --check` en
  verde; `skills/sl-handoff/SKILL.md`, `skills/synclayer-handoff/SKILL.md` y `rules/agentes.md` sin
  diff; `NoHiddenChars` en verde.

Guía de verificación (T6 y T7; `tests/test_phase12_verif.py`, nuevo, en `PARAMETRIZED`):

- U25. El archivo existe, con los siete títulos exactos y en ese orden; sin promesas ni porcentajes
  (`PROMISE_PATTERNS`), sin rutas personales, sin nombres anteriores de agentes, sin caracteres
  ocultos.
- U26. «Antes de empezar» trae la copia de seguridad de `~/.claude` y de `settings.json`, el
  proyecto de prueba temporal y la frase de que ningún agente ejecuta la guía.
- U27. (T6) Las seis reglas `permissions.ask` y las seis opcionales aparecen con el mismo texto que
  en el README; cada comprobación de G1 tiene identificador único con la forma fijada, pasos,
  resultado esperado y cómo deshacer; están las seis fases y la guarda.
- U28. (T7) V7 nombra `-DryRun` antes de la instalación real, `MODIFICADO`, el rechazo del origen y
  `/sl-status`; V6 nombra `clear show`, la línea del `.gitignore`, el archivo hostil, el archivo
  largo, el enlace y el Agent map; las frases y los nombres de línea citados son los de `sl_cli`
  (`MSG_CLEAR_SHOW_END`, `CLEAR_SHOW_PREFIX`, la línea del `.gitignore`).
- U29. El registro tiene las cinco columnas y una fila por identificador; ninguna fila viene
  rellenada; ninguna frase dice que algo de V6, V7 o G1 está verificado.

Cierre (`tests/test_phase12_docs.py`, nuevo, en `PARAMETRIZED`):

- U30. README («Comandos», «Límites de los comandos», «Estructura», «Pruebas» y el enlace a la
  guía), `CLAUDE.md`, `HISTORY.md`, `docs/agentes.md` si cambia, `PLAN.md` y el backlog reflejan lo
  hecho; las frases que esta fase deja falsas no quedan fuera de la línea de tiempo.

## 4. Tareas

Reglas (las de las Fases 8 a 11): prueba roja primero; destinos, proyectos, `HOME` y `USERPROFILE`
siempre temporales; anclas de `install.ps1` sin mover; manifiesto regenerado con cada cambio de un
archivo gestionado; un `sindri` fresco por tarea y después `salomon`, con `hector` donde se indica;
commits sin etiquetas de coautoría; ningún agente corre la suite completa salvo `anubis` en el
cierre; ningún agente termina con tareas de fondo vivas; `tests.test_sl_cli` se corre por tandas
(el módulo entero tarda varios minutos). **Todo secuencial**: T1 a T4 comparten `tools/sl_cli.py`;
T5 depende de T4; T6 y T7 comparten el archivo de la guía; todas comparten `PLAN.md` y el README.
Ninguna puede ir en paralelo.

### Paso previo (sesión principal; no cuenta como unidad)

- El propietario confirma o cambia D46 a D54.
- `hermes` comprueba en la documentación oficial de Claude Code, y devuelve con su fuente: la
  sintaxis de las reglas de permiso (`ask`, `allow`, `deny`), su precedencia, el nombre de la
  herramienta de PowerShell en las reglas, el efecto documentado de `bypassPermissions`, y el tope
  de salida de la herramienta de shell. Sirve para que la guía marque cada resultado esperado como
  «documentado» o «a observar». No cambia el diseño.
- Alta de la fase en `PLAN.md` y en el README: fila «12. Backlog y verificación», 0 de 8; el global
  se recalcula (4.6). En el mismo cambio se corrige en `PLAN.md` el texto de la Fase 11 («falta
  integrarla en `main`»).
- En el backlog, las entradas que esta fase toma pasan a «En curso», con enlace a este plan.

### Frente A: backlog de código

#### T1. Redacción neutra del aviso de versionado — tamaño S

- **Objetivo:** 3.1.
- **Archivos:** `tools/sl_cli.py` (`STATUS_VERSION_LINES`), `install.ps1` (la línea `Write-Out` del
  recordatorio del modo proyecto), `tests/test_sl_project.py`, `tests/test_install.py` (sólo si una
  prueba cita la frase), y el texto mínimo de README o `docs/agentes.md` si una prueba de
  documentación fija la frase vieja (supuesto 5).
- **Pasos:** pruebas rojas U1; cambiar la frase en las dos fuentes; buscar la frase vieja en el
  repositorio y ajustar lo que la fije; U2.
- **Pruebas:** de `tests.test_sl_project`, las clases de `status` y del aviso de versionado; de
  `tests.test_install`, las `test_f9t1_*` y las estáticas (ASCII, anclas); `tests.test_rename`.
- **Aceptación:** U1 y U2 pasan; la frase vieja no queda en `tools/` ni en `install.ps1`; la línea
  de `install.ps1` sigue siendo una sola; `python -B tools/build_manifest.py --check` sale con 0
  (sin regenerar: no cambió ningún archivo gestionado, salvo que se haya tocado `docs/agentes.md`,
  en cuyo caso se regenera).
- **Dependencias:** paso previo. **Revisa:** `salomon`. `hector` no interviene (texto fijo).

#### T2. Motivo propio «sin identidad» — tamaño S — revisión de seguridad

- **Objetivo:** 3.2, opción A (D47).
- **Archivos:** `tools/sl_cli.py` (ayudante nuevo, `MSG_NO_IDENTITY`, `cmd_clear`, `_clear_run`,
  `_inherit_plan`, `_inherit_absent`, `_inherit_run`), `tests/test_sl_clear.py`,
  `tests/test_sl_project.py`, `tests/test_sl_cli.py` (verificadores, si su lista de funciones o de
  `os.*` permitidos cambia).
- **Pasos:**
  1. Pruebas rojas U3 a U7, con la falta de identidad inyectada en `sl_cli._lstat`.
  2. Ayudante de sólo lectura y mensaje fijo; sustitución del mensaje en los puntos de 3.2, sin
     tocar los códigos de salida ni el resultado.
  3. U6 y U8; docstrings de `_read_owned` y `_delete_owned` al día.
- **Pruebas:** `tests.test_sl_clear`, `tests.test_sl_project` (clases `Inherit*`), de
  `tests.test_sl_cli` las clases de verificadores y `CtypesVerifier`, `tests.test_phase8_readme`
  (`CodeTruth`).
- **Aceptación:**
  - U3 a U8 pasan;
  - `_read_owned` sigue devolviendo sólo `missing`, `ok` o `bad`, y `_delete_owned` sólo `deleted`,
    `missing`, `kept` o `failed`;
  - el módulo conserva una sola llamada a `os.unlink`; el conjunto de códigos literales no cambia;
  - con un archivo sin identidad no se borra ni se entrega nada (igual que antes del cambio).
- **Dependencias:** T1 (mismo archivo). **Revisa:** `salomon` y `hector` (camino del borrado;
  comprobar que el mensaje nuevo no abre un camino que borre ni filtra rutas).
- **Notas de T2 (HECHA, 2026-12-08).** `tools/sl_cli.py`: ayudante de sólo lectura `_lacks_identity` (un enlace
  duro con `st_nlink` distinto de 1, un enlace, una junction y una carpeta conservan su mensaje) y tres
  mensajes fijos: `MSG_NO_IDENTITY` (`clear` y `clear show`), `MSG_NO_IDENTITY_INHERIT` (`level --inherit`,
  con la ruta relativa de la lista cerrada y sin invitar a borrar a mano) y `MSG_NO_IDENTITY_LEFT`
  (`_inherit_run`: se detuvo; lo ya borrado consta en `Borrado:`). Sin cambio de clases de `_read_owned`, de
  resultados de `_delete_owned`, de códigos de salida ni de la única llamada a `os.unlink`.
  **Desviación declarada:** en `_inherit_plan`, una configuración sin identidad ahora aborta el plan (kind
  `state`, exit 1, nada se borra) en vez de dar un plan parcial; es más conservador que lo previsto en 3.2.
  Pruebas: `Q12NoIdentity` (`tests/test_sl_clear.py`) e `InheritNoIdentity` (`tests/test_sl_project.py`).
  Revisión: `salomon` aprobado con observaciones (sin Critical ni Important, 5 Minor corregidos); `hector`
  sin Critical, High ni Medium (4 Low corregidos). Sin verificar: ningún volumen real sin identidad (sólo
  inyección en las pruebas) y la rama POSIX. Límite: un archivo sin identidad que además está editado
  reporta la falta de identidad, no la edición (mezcla de causas).

#### T3. Estado de proyecto: `_strict_state` acepta un subconjunto — tamaño M — revisión de seguridad

- **Objetivo:** 3.3, opción A (D48).
- **Archivos:** `tools/sl_cli.py` (`_strict_state`, `_inherit_plan`, mensajes), 
  `tests/test_sl_project.py`. `install.ps1` no se toca.
- **Pasos:**
  1. Pruebas rojas U9, U10, U13 y U14.
  2. Relajar el recuento en `_strict_state`; regla del archivo de copia no nombrado en
     `_inherit_plan` (reutilizando `_vigent_names`), con su línea y su entrada en la huella.
  3. U11, U12 y U15.
- **Pruebas:** `tests.test_sl_project` completo (incluida `EndToEndWithRealPowerShell`); de
  `tests.test_install`, las de estado de proyecto de la Fase 11 (R9, R10), sin cambio.
- **Aceptación:**
  - U9 a U15 pasan;
  - con un estado de cinco roles la salida de `level --inherit` es idéntica a la de antes;
  - un archivo que el estado no nombra nunca se borra;
  - `install.ps1` sin diff; `InheritAudited` y `OnlyTheInheritCodeDeletes` en verde.
- **Dependencias:** T2. **Revisa:** `salomon` y `hector` (entrada no confiable de un repositorio
  ajeno que decide qué se ofrece borrar).
- **Notas de T3 (HECHA, 2026-12-08).** `tools/sl_cli.py`: `_strict_state` acepta un subconjunto NO VACÍO de
  los cinco roles de copia (esquema 2 o 3, sin repetidos, `path` de un rol de copia, `dest` igual al rol o a
  un alias válido), igual que `Read-State` del instalador (D43); siguen inválidos el esquema 1, un rol con
  guarda, un rol fijo o inventado, más entradas que roles y el estado vacío. Con cinco roles el
  comportamiento no cambia. En `_inherit_plan`, los archivos de copia que el estado no nombra (por rol,
  alias configurado o alias instalado) se conservan (`MSG_UNLISTED_COPY`, «Se deja (no figura en el estado
  del proyecto)», dentro de la huella) y bloquean el borrado del estado y de la configuración; si sólo hay no
  nombrados, `MSG_INHERIT_UNLISTED_KEPT` (el usuario debe quitarlos o renombrarlos a mano; repetir el comando
  da lo mismo); con copias editadas, `MSG_INHERIT_KEPT` (o ambos); con la configuración `kept` y agentes
  ajenos sigue `MSG_INHERIT_FOREIGN_LEFT`. El único `os.unlink` sigue en `_delete_owned`; `install.ps1` sin
  diff. **Límites declarados:** un archivo de un rol no listado con un alias que NO es el vigente (ni el
  configurado ni el instalado en la global) no se detecta como no nombrado: se borran estado y configuración
  y el archivo queda sin registro (misma clase que los huérfanos de alias; no se borra). El corpus U13 y U14
  es sólo esquema 2 con `dest` igual al rol: no prueba equivalencia general (`_project_state_ok` exige el alias
  vigente y `_strict_state` acepta cualquier alias válido). Revisión: `salomon` aprobado con observaciones
  (sin Critical ni Important, 6 Minor corregidos o documentados); `hector` sin Critical, High ni Medium
  (2 Low: uno corregido, otro documentado como límite).

#### T4. `sl_cli clear`: línea fija del `.gitignore` — tamaño S — revisión de seguridad

- **Objetivo:** 3.4, parte 1 (D50).
- **Archivos:** `tools/sl_cli.py` (`cmd_clear`, un ayudante de lectura acotada, la constante de la
  línea y la lista cerrada de estados), `tests/test_sl_clear.py`, `tests/test_sl_cli.py` (si los
  verificadores estáticos enumeran lecturas o funciones).
- **Pasos:** pruebas rojas U16 a U19; ayudante de sólo lectura con las comprobaciones de carpeta de
  `_read_owned`; imprimir la línea en la vista previa y en `clear show`; U20.
- **Pruebas:** `tests.test_sl_clear`; de `tests.test_sl_cli`, verificadores y gramática de `clear`;
  `tests.test_commands` (la skill instalada de la Fase 11 sigue describiendo una salida válida).
- **Aceptación:**
  - U16 a U20 pasan;
  - el contenido del `.gitignore` nunca sale; la huella y el recuento del cierre no cambian;
  - `clear --confirm` imprime lo mismo que antes;
  - `synclayer/launcher.py` sin diff; conjunto de códigos literales sin cambio.
- **Dependencias:** T3. **Revisa:** `salomon` y `hector` (lectura nueva de un archivo no confiable;
  salida que llega al modelo).
- **Aviso:** compatible hacia atrás con las skills ya instaladas.
- **Notas de T4 (HECHA, 2026-12-09).** `tools/sl_cli.py`: `clear` sin `--confirm` (vista previa, con los
  desenlaces `missing`, `bad` y `ok`) y `clear show` imprimen, tras `Alcance:` y sin el prefijo `| `,
  `Gitignore de .synclayer: <estado>` (`GITIGNORE_LINE`), con el estado de la lista cerrada
  `GITIGNORE_STATES`: `exacto` (bytes `*` y LF, `GITIGNORE_BODY`, atado por prueba a
  `usage_report.GITIGNORE_BODY`), `ausente`, `distinto` y `no verificable`. El ayudante `_gitignore_state`
  es de sólo lectura, con lectura acotada (`GITIGNORE_MAX_BYTES`, 64, decide el estado), exige `.synclayer`
  carpeta real sin reanálisis y da `no verificable` ante un `lstat` con error distinto de «no existe»,
  enlace, reanálisis, carpeta, más de un enlace duro, sin identidad, ilegible o más grande que el tope.
  Nunca imprime el contenido; fuera de la huella y del recuento y tope de `clear show`; `clear --confirm`
  sin cambio; `synclayer/launcher.py` sin diff; ningún archivo gestionado cambia (el manifiesto sigue al día).
  Compatible con la skill ya instalada (sólo toma las líneas con prefijo). Pruebas U16 a U20 en
  `tests/test_sl_clear.py`; el verificador de «git» de `tests/test_sl_cli.py` exime por nombre
  `GITIGNORE_LINE` y `GITIGNORE_NAME` y exige su uso acotado. **Límites declarados:** `exacto` significa «el
  `.gitignore` es el esperado», no «`sl-handoff.md` no está versionado» (un repositorio ajeno puede versionar
  un `.gitignore` exacto y un `sl-handoff.md` con `git add -f`; límite M3 de T10b); la carrera entre `lstat`
  y lectura sólo afecta a una línea informativa. Sin verificar: el modelo real usándola, la rama POSIX, un
  volumen real sin identidad y un `PermissionError` real (sólo con simulación). Revisión: `salomon`
  aprobado con observaciones (sin Critical ni Important, 4 Minor corregidos); `hector` sin Critical, High
  ni Medium (3 Low: docstring y verificador corregidos, uno documentado).

#### T5. Skill de `/sl-clear` sin lecturas crudas — tamaño M — revisión de seguridad

- **Objetivo:** 3.4, parte 2 (D49, D50).
- **Archivos:** `tools/commands_src/clear.md`; `skills/sl-clear/SKILL.md` y
  `skills/synclayer-clear/SKILL.md` (generadas, nunca a mano); `install-manifest.json`;
  `tests/test_commands.py` (`Q10To14Clear`, `CLEAR_PHRASES`, `clear_problems`);
  `tests/test_phase10_docs.py` y `tests/test_phase11_docs.py` sólo si una frase fijada del README o
  de la guía queda falsa (ajuste mínimo, supuesto 5).
- **Pasos:** pruebas rojas U21 a U23; editar la plantilla; `python -B tools/build_commands.py`;
  `python -B tools/build_manifest.py`; U24.
- **Pruebas:** `tests.test_commands`, `tests.test_phase8_docs`, `tests.test_phase10_docs`,
  `tests.test_phase11_docs`, `tests.test_manifest`, de `tests.test_ui_static` la clase
  `NoHiddenChars`.
- **Aceptación:**
  - U21 a U24 pasan; salida ASCII, LF, sin caracteres ocultos;
  - la forma sin argumento sigue sin ninguna orden que escriba o borre (D31), salvo que el
    propietario elija la alternativa B de D49;
  - las skills de `handoff` y `rules/agentes.md` sin diff;
  - ninguna frase afirma nada **[V]** como probado.
- **Dependencias:** T4 (la línea y sus estados salen de `sl_cli`). **Revisa:** `salomon` y `hector`
  (inyección entre sesiones; que no quede un camino de lectura cruda; que la forma sin argumento no
  gane una orden que borre).
- **Aviso:** las skills nuevas sólo llegan a `~/.claude/skills/` al reinstalar; T4 y T5 se integran
  juntas.

### Frente B: guía de verificación en real

Las dos tareas siguen el mismo ciclo, adaptado a un entregable de documentación: `anubis` escribe la
prueba en rojo (`tests/test_phase12_verif.py`, sumada a `PARAMETRIZED` de `tests/test_rename.py`,
sin nombres de agente como literal), `shakespeare` escribe la sección, `salomon` revisa y `hector`
revisa los procedimientos. Un solo agente que escribe a la vez.

#### T6. Guía: preparación, reglas `permissions.ask` y G1 — tamaño M — revisión de seguridad

- **Objetivo:** secciones 1, 4, 5 y 6 de la guía (3.6), con el registro de G1.
- **Archivos:** `docs/verificacion-en-real.md` (nuevo), `tests/test_phase12_verif.py` (nuevo),
  `tests/test_rename.py` (`PARAMETRIZED`).
- **Fuentes para quien escribe:** README («Límites de los comandos», «Perfiles por proyecto»,
  «Niveles», «Alias», «Nivel por proyecto»); las definiciones de V0 a V5 de los planes de las Fases
  8 y 9; G1 y V1 de los planes de las Fases 3 a 6; el reporte de `hermes` del paso previo.
- **Pasos:** pruebas rojas U25 a U27 y la parte de U29; redactar; verde.
- **Pruebas:** `tests.test_phase12_verif`, `tests.test_rename`, `tests.test_phase6_docs` (caso 22,
  si su recorrido alcanza `docs/`).
- **Aceptación:**
  - U25 a U27 pasan;
  - cada paso que toca `~/.claude` o `settings.json` va precedido de su copia de seguridad y trae
    su forma de deshacer;
  - el texto de las reglas es idéntico al del README;
  - ninguna comprobación pide ejecutar nada contra el `~/.claude` real desde un agente;
  - sin promesas, porcentajes ni rutas personales.
- **Dependencias:** T5 (la guía describe el comportamiento final) y el reporte de `hermes`.
  **Revisa:** `salomon` y `hector` (procedimientos sobre la instalación real y sobre
  `settings.json`; que ningún paso debilite permisos sin decir cómo revertirlo).
- **Notas de revisión de T6 (hecha, 2026-12-09; 6 de 8):** entregado `docs/verificacion-en-real.md`
  (preparación, las doce reglas `permissions.ask` con sus pasos de verificación y los bloques G1 por
  fase; V7, V6 y «Despues» siguen para T7), `tests/test_phase12_verif.py` y la línea de `PARAMETRIZED`
  (113 pruebas con `tests.test_rename`, OK, por módulo). `salomon` y `hector` en tres rondas: ronda 1,
  3 Important y 5 Medium; ronda 2, 2 Important y 2 Medium; ronda 3, `salomon` aprobado con
  observaciones (sin Critical ni Important, 8 Minor) y `hector` sin Critical, High ni Medium (4 Low);
  `sindri` corrigió todo.
  - Hallazgo: `/sl-status` imprime `Proyecto:` y nunca `Alcance:`; la guía exige `Alcance:` en
    `/sl-level`, `/sl-dryrun` y `/sl-apply`, y las frases de la prueba salen de
    `sl_cli._project_line` y `_scope_line` (T7 debe seguir citando de ahí).
  - Límites: los comandos de PowerShell de la guía no se ejecutaron contra el `~/.claude` real (sólo
    bloques de rondas anteriores contra un home falso, por `salomon`); las pruebas son de presencia y
    orden de frases, no de comportamiento; el efecto de las reglas `ask`, de `bypassPermissions` y de
    «no volver a preguntar» en Claude Code real NO está verificado (G1); `~/.claude.json` como sitio de
    la regla `allow` es POSIBLE, no verificado.

#### T7. Guía: V7 (reinstalación) y V6 (`/sl-clear` con `/clear`) — tamaño M — revisión de seguridad

- **Objetivo:** secciones 2, 3 y 7 de la guía (3.6), con sus filas del registro.
- **Archivos:** `docs/verificacion-en-real.md`, `tests/test_phase12_verif.py`.
- **Fuentes:** V6 del plan de la Fase 10 (cierre), V7 del plan de la Fase 11 (cierre), 3.4 de este
  plan, y los textos de `tools/sl_cli.py` que la guía cita.
- **Pasos:** pruebas rojas U28 y el resto de U29; redactar (incluido el texto del archivo hostil,
  con un marcador válido y sin secretos reales); verde.
- **Pruebas:** `tests.test_phase12_verif`, `tests.test_rename`, de `tests.test_ui_static` la clase
  `NoHiddenChars` si su recorrido alcanza `docs/`.
- **Aceptación:**
  - U28 y U29 pasan;
  - `-DryRun` va siempre antes de la instalación real;
  - el archivo hostil sólo se usa en el proyecto de prueba y su `.env` es de prueba, con un valor
    falso;
  - las líneas y frases citadas de `sl_cli` están atadas por prueba;
  - el registro no trae ningún resultado.
- **Dependencias:** T6 (mismo archivo). **Revisa:** `salomon` y `hector`.
- **Notas de revisión de T7 (hecha, 2026-12-09; 7 de 8):** entregadas en `docs/verificacion-en-real.md`
  las secciones V7 (reinstalación, V7-1 a V7-3), V6 (`/sl-clear` con `/clear`, V6-1 a V6-8) y
  «Después», con 11 filas vacías en el registro, y la clase `Case28To29V7V6` (U28 y U29) en
  `tests/test_phase12_verif.py` (143 pruebas, OK, con `tests.test_rename` y `NoHiddenChars`, por
  módulo). `salomon` y `hector` en UNA ronda: `salomon` CAMBIOS REQUERIDOS (2 Important: faltaba
  `/sl-status` con nivel propio mirando `STATUS_VERSION_LINES` y las filas esperadas del ensayo; V6-2
  no creaba el traspaso previo; 7 Minor); `hector` CON OBSERVACIONES (1 Medium: V6-5, detección y
  restauración de los cuatro archivos de ajustes tras el archivo hostil; 4 Low). `sindri` corrigió
  los 12 hallazgos.
  - DECISIÓN DEL PROPIETARIO: NO hubo re-revisión de esa corrección por `salomon` ni `hector`. Los
    pasos nuevos de V6-5 y V7-3 no los revisó ningún agente.
  - Las citas de `sl_cli` y de `install.ps1` de la guía las ejecutó `salomon` contra destinos
    temporales (correctas, antes de la corrección).
  - Límites: ningún bloque de la guía se ejecutó contra el `~/.claude` real; las pruebas son de
    presencia y orden de frases, no de comportamiento; el efecto en Claude Code real, el Agent map
    tras `/clear`, el aviso de permiso y el recorte de espacios por la shell NO están verificados
    (V6 y V7 del propietario, G1).

### Cierre (lo coordina la sesión principal; cuenta como una unidad)

Un solo agente que escribe a la vez; en este orden:

- **C1. `anubis` (sólo pruebas):** crea `tests/test_phase12_docs.py` en rojo (U30) y lo suma a
  `PARAMETRIZED` de `tests/test_rename.py`. Ajusta las pruebas de documentación existentes que fijen
  frases ya falsas.
- **C2. `shakespeare`:** README («Comandos»: la línea del `.gitignore` y la forma sin argumento que
  se detiene si ya hay traspaso; «Límites de los comandos»: motivo «sin identidad», estado de
  proyecto con una sola regla y sus tres reglas de `dest`, la opción C descartada con su motivo, lo
  que la forma sin argumento ya no hace sin lanzador; «Estructura» y «Pruebas»; un enlace a la
  guía), `docs/agentes.md` si describe el comportamiento cambiado (archivo gestionado y
  transformado: usa `<nombre>` y `<alias>`; regenerar el manifiesto), `CLAUDE.md` (bullets de la
  Fase 12, contratos con las pruebas, lo no obvio), `HISTORY.md`, `PLAN.md` y el backlog: cerrar las
  entradas hechas, marcar la opción C como descartada (D51) y dejar «Pendientes de la Fase 12».
- **C3. `anubis`:** suite completa con la salida a la vista, sin procesos pesados en paralelo y con
  tope duro; casos U1 a U30 cubiertos; recuento nuevo para `CLAUDE.md` y el README.
- **C4. `hector`** sobre T2 a T7: borrado, estado de proyecto, lectura del `.gitignore`, skill y
  procedimientos de la guía.
- **C5. `salomon`** sobre el cambio completo contra `main`.
- **C6.** Memoria del proyecto, por la sesión principal. Los hallazgos Critical o Important los
  corrige `sindri` y los vuelve a revisar quien los encontró.
- **Ejecución de la guía (propietario; fuera del conteo):** V7, V6, las reglas `permissions.ask` y
  G1, siguiendo `docs/verificacion-en-real.md` y anotando el registro. Ningún agente lo hace.
- **Después (fuera del conteo, D54):** con el registro anotado, `shakespeare` cambia en la
  documentación sólo las marcas «sin verificar» que tengan resultado, y `salomon` lo revisa. Las
  pruebas que exigen la marca de no verificado (por ejemplo el caso 22 de
  `tests/test_phase6_docs.py`) se ajustan en ese paso, no antes.

- **Nota de cierre (2026-12-09; el cierre queda sin sumar).** C1 hecho: `tests/test_phase12_docs.py`
  (U30), sumado a `PARAMETRIZED`; `PHASE12_DONE` de `tests/test_phase9_docs.py` vale 7. C2 hecho: la
  documentación (README, `CLAUDE.md`, `HISTORY.md`, `PLAN.md` y el backlog; `docs/agentes.md` no
  cambió). **C3 NO se corrió, por decisión del propietario:** un intento no terminó en 2 h con otro
  proyecto compitiendo por CPU. La fase se verificó sólo por módulos, y no se afirma ninguna suite
  completa verde de la Fase 12. El cierre no cuenta como unidad hasta que exista una suite completa
  verde: la fase queda en 7 de 8 (fase 87,5 %, global 1187,5 ÷ 12 = 98,96 %, mostrado 99 %; frentes
  A 5 ÷ 5, B 2 ÷ 2 y C 0 ÷ 1); entonces se suma la unidad, se recalcula el avance (fila k = 8) y se
  anota el recuento. C4: `hector` sin Critical ni High (1 Medium en V6-5 y Low, corregidos). C5:
  `salomon` con 1 Important documental (el estado de C3) y Minor, corregidos. La corrección tocó
  `tools/sl_cli.py` (`level --inherit` imprime `MSG_INHERIT_UNLISTED_KEPT` también en la rama de
  `MSG_INHERIT_NO_OPS`; la detección de copias no nombradas usa `_lstat_kind` y una copia que no se
  pudo mirar sale como `MSG_UNVERIFIABLE_COPY`; `_read_owned` no cambió), `tools/commands_src/clear.md`
  (el bloque de `.synclayer` y `.gitignore` va antes de la escritura del traspaso; skills
  regeneradas y manifiesto) y la guía (V6-5). C6 (memoria): la sesión principal. D51 se mantiene: la
  opción C queda descartada.

### 4.6 Unidades y aritmética

La Fase 12 tiene **8 unidades**: T1 a T7 y el cierre. El paso previo, la ejecución de la guía por el
propietario y el paso posterior no cuentan.

| Frente | Unidades |
|---|---|
| A. Backlog de código | 5 (T1, T2, T3, T4, T5) |
| B. Guía de verificación en real | 2 (T6, T7) |
| C. Cierre | 1 |

La fase se suma al plan general con el mismo peso: doce fases. Con las fases 1 a 11 al 100 %, el
global es (1100 + 100 × k ÷ 8) ÷ 12.

| k | Fase 12 | Cuadros | Global | Mostrado | Cuadros |
|--:|--:|--:|--:|--:|--:|
| 0 | 0 % | 0 | 1100 ÷ 12 = 91,67 % | 92 % | 9 |
| 1 | 12,5 % (13 %) | 1 | 1112,5 ÷ 12 = 92,71 % | 93 % | 9 |
| 2 | 25 % | 3 | 1125 ÷ 12 = 93,75 % | 94 % | 9 |
| 3 | 37,5 % (38 %) | 4 | 1137,5 ÷ 12 = 94,79 % | 95 % | 9 |
| 4 | 50 % | 5 | 1150 ÷ 12 = 95,83 % | 96 % | 10 |
| 5 | 62,5 % (63 %) | 6 | 1162,5 ÷ 12 = 96,88 % | 97 % | 10 |
| 6 | 75 % | 8 | 1175 ÷ 12 = 97,92 % | 98 % | 10 |
| 7 | 87,5 % (88 %) | 9 | 1187,5 ÷ 12 = 98,96 % | 99 % | 10 |
| 8 | 100 % | 10 | 1200 ÷ 12 = 100,00 % | 100 % | 10 |

Al dar de alta la fase el global **baja de 100 % a 92 %**: es lo esperado al sumar una fase. Las
mitades se redondean hacia arriba (2,5 cuadros son 3; 7,5 son 8). Por frente: A = j ÷ 5 (20 %, 40 %,
60 %, 80 %, 100 %: 2, 4, 6, 8 y 10 cuadros); B = 0, 50 % o 100 % (0, 5 y 10 cuadros); C = 0 o 100 %.

Si el propietario decide hacer la opción C (contra D51), la fase tiene 9 unidades y el global es
(1100 + 100 × k ÷ 9) ÷ 12: 91,67 %, 92,59 %, 93,52 %, 94,44 %, 95,37 %, 96,30 %, 97,22 %, 98,15 %,
99,07 % y 100 %.

## 5. Riesgos

| Riesgo | Mitigación |
|---|---|
| Un agente ejecuta la guía contra el `~/.claude` real | Fuera de alcance explícito (sección 1); la guía lo dice en «Antes de empezar» y una prueba fija la frase (U26); los prompts de T6 y T7 lo repiten; `hector` lo revisa |
| La guía induce al propietario a un cambio difícil de deshacer (`settings.json`, instalación real) | Copia de seguridad y forma de deshacer antes de cada paso que escribe; `-DryRun` siempre primero; revisión de `hector` en T6 y T7 |
| La guía presenta como hecho algo no verificado | Cada resultado esperado va marcado «documentado» (con fuente de `hermes`) o «a observar»; U29 prohíbe frases de verificado; el registro nace vacío |
| Aceptar un estado parcial amplía lo que `level --inherit` ofrece borrar | La protección sigue siendo el hash igual a `written` y la lista cerrada; un archivo no nombrado se conserva y bloquea el borrado del estado y de la configuración (U10); prueba cruzada con el instalador (U13); `hector` en T3 |
| La regla del archivo no nombrado cambia el comportamiento con un estado de cinco roles | Con cinco roles no hay rol de copia sin nombrar; U12 corre las pruebas de la Fase 9 sin relajar |
| El ayudante «sin identidad» abre un camino que borra o cambia un resultado | Sólo se consulta cuando el resultado ya es `bad` o `kept`, y sólo elige el mensaje; U6 y U8; contratos de `_read_owned` y `_delete_owned` fijados en la aceptación de T2 |
| El motivo «sin identidad» sólo está probado con inyección | Supuesto 7; queda **[V]** para un volumen real y se dice en el README |
| La línea del `.gitignore` rompe el análisis de `clear show` de una skill instalada | Va sin prefijo y fuera del recuento; la skill de la Fase 11 sólo toma líneas con prefijo; T4 y T5 se integran juntas |
| La lectura del `.gitignore` filtra contenido hostil al modelo | Nunca se imprime el contenido, sólo uno de cuatro estados fijos (U18) |
| La forma sin argumento de `/sl-clear` queda inutilizable sin lanzador o con un traspaso previo | Es el costo de D49 opción A; mensaje claro en español con las dos salidas; alternativa B a decisión del propietario; se documenta en «Límites de los comandos» |
| Frases fijadas de las Fases 10 y 11 quedan falsas a mitad de fase | Supuesto 5: el task que las rompe ajusta el texto mínimo y su prueba; C1 y C2 completan |
| La frase vieja del aviso sobrevive en una prueba o en la documentación | T1 busca en todo el repositorio; U1 con control de mutación |
| Skills nuevas instaladas frente a `sl_cli` del árbol de trabajo, y al revés | T4 es compatible hacia atrás; reinstalar al cerrar (es parte de V7) |
| Conteos de archivos tocados por error | No hay archivo gestionado nuevo; `tests/managed_ref.py` no se toca; `Case41InstalledEndToEnd` lo vigila |
| La suite completa falla por memoria si corre junto a procesos pesados | C3 la corre sola, con tope duro, y sin otros agentes en paralelo |

## 6. Decisiones

### 6.1 Ya decididas

- Alcance de la fase: las líneas A y B de la sección 1 (propietario, 2026-12-08).
- Ningún agente ejecuta `install.ps1`, el lanzador ni las formas de `sl_cli` que escriben contra el
  `~/.claude` real (propietario, 2026-12-08).
- Heredadas: todo secuencial (D12); huella en toda operación que borra (D11); la forma sin
  argumento de `/sl-clear` no ejecuta órdenes que escriban o borren (D31); un estado de proyecto con
  un subconjunto de los roles de copia vale para el instalador (sub-decisión de D43).

### 6.2 Preguntas abiertas (propuestas de este plan; el propietario confirma antes de empezar)

| | Propuesta | Alternativa | Efecto si cambia |
|---|---|---|---|
| **D46** | 8 unidades: cinco de código, dos de guía y el cierre; la documentación de contenido va en el cierre | Una unidad de documentación aparte (9 unidades), o una sola unidad para la guía (7) | Cambia la tabla de 4.6 |
| **D47** | «Sin identidad» con un **ayudante de motivo** que sólo elige el mensaje; contratos de `_read_owned` y `_delete_owned` sin cambio | Una cuarta clase en `_read_owned` | Con la alternativa, T2 pasa a tamaño M y toca todas las ramas que comparan la clase |
| **D48** | `_strict_state` acepta un **subconjunto no vacío** de los roles de copia; un archivo de copia que el estado no nombra se conserva y bloquea el borrado del estado y de la configuración | Que el instalador exija exactamente los cinco (revierte la sub-decisión de D43), o sólo documentar la diferencia | Con la primera alternativa, T3 pasa a `install.ps1` y sus pruebas; con la segunda, T3 desaparece (7 unidades) |
| **D49** | Con un `sl-handoff.md` ya existente, la forma sin argumento de `/sl-clear` **se detiene** y remite a `resume` o al borrado a mano | Preguntar con `AskUserQuestion` y borrar por el lanzador antes de escribir | La alternativa cambia D31: la forma sin argumento gana una orden que borra |
| **D50** | `sl_cli clear` y `clear show` imprimen una **línea fija con el estado del `.gitignore`** (cuatro estados); la skill deja de leerlo con las herramientas de archivo | Dejar la lectura en la skill y documentar el límite | Con la alternativa, T4 desaparece y T5 se reduce a D49 (7 unidades) |
| **D51** | El borrado por handle (opción C) **se descarta**: cierra una ventana de daño acotado a costa de la garantía de una sola llamada a `os.unlink` y de la prueba por el hook de eventos | Hacerla: una unidad más, tamaño L, con `hector` | 9 unidades (aritmética en 4.6) |
| **D52** | Redacción neutra: «SyncLayer no escribe .gitignore ni toca .git», en las dos fuentes | Otra redacción que el propietario prefiera | Sólo el texto de T1 y de U1 |
| **D53** | La guía es **un** archivo nuevo, `docs/verificacion-en-real.md`, con registro incluido; sin script de apoyo | Una sección del README, o un script que prepare el proyecto de prueba y el archivo hostil | Con un script: una unidad de código más, con pruebas y `hector` |
| **D54** | Las marcas «sin verificar» sólo se retiran **después** de la fase, con el registro anotado por el propietario; ese paso no cuenta | Esperar a que el propietario ejecute la guía antes del cierre y cerrar con las marcas ya actualizadas | Con la alternativa, el cierre queda bloqueado hasta que el propietario termine |

Sin respuesta, el plan se ejecuta con las propuestas. D48, D49 y D51 son las que cambian qué se
construye.

## 7. Sin verificar (no se documenta como probado)

- Todo lo que la guía pide comprobar: V6, V7, las reglas `permissions.ask` (sintaxis, precedencia,
  «no volver a preguntar», `bypassPermissions`, subagentes, segundo plano y `-p`) y G1 de las Fases
  3 a 9. Esta fase entrega la guía, no los resultados.
- El comportamiento de `sl_cli` en un volumen real sin identidad estable (FAT, unidad de red,
  `subst`): el motivo nuevo se prueba sólo con inyección.
- Que la herramienta `Write` de Claude Code rechace siempre sobrescribir un archivo no leído
  (supuesto 8).
- Que el modelo siga las frases nuevas de la skill (correr la vista previa antes de escribir, no
  leer el archivo existente, usar la línea del `.gitignore`): son pruebas de presencia de frases.
- El tope real de la salida de la herramienta de shell y si recorta espacios finales (afecta a la
  línea nueva igual que a las de la Fase 11).
- La ventana restante del borrado (doble intercambio de un ancestro; escritura dentro de la carpeta
  fijada), la rama POSIX, PowerShell 7, enlaces simbólicos reales sin privilegio y la suite completa
  sobre el estado final hasta el cierre.
