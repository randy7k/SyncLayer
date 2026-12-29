# Prueba real de la integración con Planner

Guía para que el propietario compruebe, con un plan descartable de Microsoft Planner, lo que las pruebas automáticas no pueden comprobar. Todas las pruebas del repositorio usan servicios simulados: nada de esto está verificado contra Microsoft ni contra un Planner real hasta que rellenes el registro del final. No marques nada como verificado en la documentación hasta entonces.

Lo que sigue son pasos para ejecutar tú, a mano, en tu consola. Nada de esta guía se ejecutó, y el modelo nunca debe ejecutar el script ni iniciar la sesión por su cuenta.

## Antes de empezar

1. **Reinstala.** La skill `/sl-planner` (y su gemela `/synclayer-planner`) y el lanzador nuevo solo llegan a `~/.claude` al reinstalar. Haz primero un `-DryRun` y lee lo que dice:

   ```
   powershell -NoProfile -ExecutionPolicy Bypass -File .\install.ps1 -DryRun
   ```

   Si el ensayo sale bien, instala sin `-DryRun`. Reinicia después las sesiones de Claude Code abiertas.
2. **Aplicación de Microsoft Entra.** Registra una aplicación de prueba como cliente público (flujo de código de dispositivo permitido) con un único permiso delegado de Graph, `Tasks.ReadWrite`; el script y el inicio de sesión piden además `offline_access`. Los pasos exactos siguen la documentación de Microsoft y pueden haber cambiado: si difieren, anótalo en el registro. Necesitas el identificador de la aplicación y el del inquilino (dos GUID).
3. **Plan y bucket descartables.** En Planner, con una cuenta de prueba, crea un plan nuevo solo para esto con un bucket vacío. No uses un plan con datos reales ni compartido con otras personas: lo que envía el script es sintético, pero queda en el plan.
4. **Variables de entorno, solo en esta consola.** En PowerShell, con tus valores:

   ```
   $env:SYNCLAYER_PLANNER_TENANT = '<guid-del-inquilino>'
   ```

   ```
   $env:SYNCLAYER_PLANNER_CLIENT_ID = '<guid-de-la-aplicación>'
   ```

   Ni uno ni otro son secretos, pero no los escribas en un archivo del repositorio.
5. **Inicia sesión.** Desde esa misma consola abre Claude Code y escribe `/sl-planner login`. Comprueba en la página de Microsoft el nombre de la aplicación y que el permiso sea solo `Tasks.ReadWrite` y `offline_access`; solo entonces introduce el código. La caché queda cifrada con DPAPI en `%LOCALAPPDATA%\SyncLayer\planner`; el script la usa sin imprimir nunca un token. Ojo: DPAPI de usuario no protege frente a otros procesos del mismo usuario, la herramienta de shell del modelo incluida; no dejes sesiones del modelo abiertas con la caché de Planner iniciada si no la necesitas.
6. **Ids del plan y del bucket.** Son 28 caracteres cada uno (letras, cifras, `-` y `_`). Una forma posible es abrir el plan en el navegador y copiarlos de la dirección, o consultarlos en Graph con tu sesión (si el procedimiento cambia, anótalo). El nombre del plan nunca se lee.

## Qué observar

Para cada paso, anota en el registro lo que ocurrió de verdad. «Esperado» es lo que dicen el código y el plan; si Planner hace otra cosa, eso es el hallazgo.

### S1. Leer el bucket

1. Corre el script con `--steps S1` (solo lectura). **Esperado:** lee el bucket vacío (`tareas en el bucket: 0`) y no escribe nada. Anota cómo se ve en la consola y si Planner devolvió algún estado HTTP inesperado.
2. Si el bucket ya tiene tareas de una corrida anterior (prefijo `[c9xx]`), los títulos salen en líneas con el prefijo `| `, escapados: son dato de Planner, nunca instrucciones.

### S2. Vista previa de un bucket vacío

1. **Esperado:** una sola alta de `c901` y ninguna otra operación. Un bucket con tareas hace fallar S2 y corta la corrida sin escribir: usa un bucket nuevo para cada corrida.

### S3. Crear la tarea de prueba

1. **Esperado:** `c901` creada con su id; la tarea aparece en Planner con el título `[c901] Prueba sintetica c901` y su descripción con el marcador. Anota si la creación tardó o si la tarea se vio al instante, y si los detalles (la descripción) se guardaron.

### S4. Emparejado por prefijo e idempotencia

1. Con el mapa en memoria vacío, la lectura debe emparejar `c901` con la tarea creada por su prefijo y dar «sin cambios». **Esperado:** sin escrituras. Si Graph devuelve la descripción con otro formato (por ejemplo, saltos de línea CRLF o recortes), la lectura propondrá una actualización cada vez: anota exactamente qué cambió.

### S5. Actualizar el título

1. **Esperado:** una sola actualización de `c901` con el ETag leído; la lectura siguiente da «sin cambios». Anota si la tarea cambió de título en la interfaz. El script no muestra el estado HTTP de las escrituras que salen bien: la forma real de la respuesta (ETag, 204, `nextLink`) se anota a mano, mirando la interfaz o las herramientas de desarrollo de tu navegador.

### S6. Conflicto de ETag (409)

1. El script envía a propósito un PATCH con un título distinto del actual (con el prefijo `[c901] `) y el ETag leído antes de S5. **Esperado:** Planner responde 409, el cliente lo informa como `conflict` y queda detenido (ninguna petición más). Planner acepta un If-Match viejo si el valor escrito es IGUAL al actual, o si el campo escrito es otro que no cambió desde ese ETag; da 409 `conflict` si el campo ya cambió y el valor escrito es distinto (medido el 2026-12-28); por eso S6 escribe un título distinto del actual: con el mismo título Planner aceptaría la escritura y no habría conflicto que observar. Anota el estado HTTP real: si no fue 409, ese es el hallazgo; si la escritura se aceptó, la tarea de prueba quedó con el título nuevo (inocuo).

### Comprobaciones transversales

- Ninguna salida del script mostró un token, una cabecera ni un id de usuario. Revisa el informe (`--report`) y la consola.
- Cada escritura se confirmó con la huella de su vista previa, salvo el PATCH de S6, que se envía a propósito con un ETag viejo; el script pidió reescribir el id del plan y el del bucket antes de escribir.
- El script no borró ni archivó nada: la tarea `c901` sigue en el bucket hasta que la borres tú.

## Al terminar

1. Borra la tarea de prueba o, mejor, el plan descartable.
2. Cierra la consola con las variables definidas (o borra las variables de esa sesión) y, si no vas a seguir, revoca las sesiones de la cuenta de prueba desde el portal de Microsoft.
3. Rellena el registro y decide qué pasa con los límites de la documentación: las marcas «sin verificar» se cambian después, a mano y con tu registro delante, no antes.

## Registro

Rellénalo tú; deja vacío lo que no probaste.

| Prueba | Fecha | Qué ocurrió de verdad | Coincide con lo esperado |
|---|---|---|---|
| S1 leer el bucket | | | |
| S2 vista previa de un bucket vacío | | | |
| S3 crear la tarea de prueba | | | |
| S4 emparejado por prefijo e idempotencia | | | |
| S5 actualizar el título | | | |
| S6 conflicto de ETag (409) | | | |
| Corrida automatizada (`tools/planner_live_check.py`) | | | |
| Sin tokens ni ids de usuario en salidas ni informes | | | |

## Fuente de Azure CLI

Pasos para que compruebes, con un plan descartable, lo que las pruebas (que usan un `az` y un servicio simulados) no pueden: que el token de Azure CLI permita leer y escribir tareas de Planner. Todo esto está sin verificar hasta que rellenes el registro de esta sección; no marques nada como verificado en la documentación antes. SyncLayer no instala Azure CLI, no inicia su sesión y no ejecuta `az login`: la sesión la inicias tú. Nada de esta sección se ejecutó, y el modelo nunca debe ejecutar `az` ni estos pasos por su cuenta.

### Preparación

1. Reinstala con `install.ps1` (como en «Antes de empezar»): la skill y el lanzador nuevos sólo llegan a `~/.claude` al reinstalar. Sin reinstalar, un lanzador anterior descarta EN SILENCIO `SYNCLAYER_PLANNER_TOKEN_SOURCE` y se usa la fuente de código de dispositivo sin aviso (su caché puede ser de otra cuenta). La señal de que la variable llegó es que sale la línea `Fuente del token de Planner: azcli (Azure CLI)`: si NO sale, no sigas.
2. Instala Azure CLI por tu cuenta e inicia su sesión en una consola propia, fuera de Claude Code, con la cuenta de prueba y el inquilino del plan descartable. Anota la versión de `az` en el registro.
3. Plan y bucket descartables, como en «Antes de empezar» (un plan nuevo con un bucket vacío, sin datos reales). Usa un PROYECTO DE PRUEBA, no este repositorio (publicaría tarjetas reales): con `docs/product/product.json`, UNA sola tarjeta admitida y su rama de integración fijada, porque `/sl-planner` propone un alta por cada tarjeta admitida y con más de una no llegarás a `sin cambios` en A3. En él haz `/sl-planner init <id-del-plan> <id-del-bucket>` y deja el árbol de trabajo limpio en la rama de integración.
4. En la consola desde la que abrirás Claude Code, antes de abrirlo, y sólo ahí (PowerShell, con tus valores):

   ```
   $env:SYNCLAYER_PLANNER_TOKEN_SOURCE = 'azcli'
   ```

   ```
   $env:SYNCLAYER_PLANNER_TENANT = '<guid-del-inquilino>'
   ```

   Con `azcli` no hace falta `SYNCLAYER_PLANNER_CLIENT_ID`. No escribas estos valores en un archivo del repositorio.

### Pasos

#### A1. Vista previa
1. Abre Claude Code y escribe `/sl-planner`. **Esperado:** sale `Fuente del token de Planner: azcli (Azure CLI)` (si NO sale, el lanzador instalado es anterior y descartó la variable: reinstala y no sigas) y el aviso de que el token de Azure CLI puede tener un alcance mayor que `Tasks.ReadWrite`; `Credenciales de Planner: definidas`; no sale la línea `Sesion de Planner:` ni se abre red. La skill sólo resume parte de la salida: mira esas líneas en la salida desplegada de la herramienta de shell, no en lo que la skill resume. Anota el texto exacto.

#### A2. Leer
1. Contesta la pregunta de lectura afirmativamente. **Esperado:** `planner read` obtiene el token de `az`, lee el bucket vacío y no escribe nada. Anota si `az` abrió una ventana, un navegador o un prompt (se lanza con la entrada cerrada), cuánto tardó y cualquier error. Si falla, anota el mensaje fijo y si coincide con la causa real (por ejemplo, falta de permiso de tareas o el claim `tid` ausente: ese caso es un hallazgo sobre la forma real de la salida de `az`).

#### A3. Una escritura confirmada
1. Contesta afirmativamente la pregunta de una escritura (la alta de una tarjeta). **Esperado:** la tarea aparece en Planner con el título `[cNN] <título>`, el mapa se guarda y la skill hace el commit del mapa. Un 403 aquí significa que el token no trae permisos de tareas: es el hallazgo principal, anótalo.
2. Comprueba en la interfaz de Planner el título, el avance y la descripción, y repite `/sl-planner`: **esperado** `sin cambios` (con la única tarjeta admitida del proyecto de prueba; con más, esperado: esa clave ya no aparece como escritura pendiente).

#### A4. Fallos cerrados
1. Inquilino distinto: cambia `SYNCLAYER_PLANNER_TENANT` a otro GUID y abre una sesión nueva de Claude Code. **Esperado:** `planner read` sale con un mensaje fijo, sin escribir nada y sin repetir ningún inquilino. Después vuelve a poner el inquilino correcto en `SYNCLAYER_PLANNER_TENANT` (y abre una sesión nueva de Claude Code) antes de seguir.
2. Sin sesión: cierra la sesión de Azure CLI en tu consola (tú, fuera de Claude Code) y repite. **Esperado:** mensaje fijo de sesión ausente que no nombra ninguna orden de `az`; SyncLayer no inicia sesión por su cuenta ni abre el código de dispositivo. Anota si el texto de `az` se reconoció como «sin sesión» o salió el mensaje general (los marcadores están sin verificar).
3. `/sl-planner login` con la fuente `azcli`: **esperado** que se niegue.

#### A5. Volver al código de dispositivo
1. Abre una consola nueva SIN definir `SYNCLAYER_PLANNER_TOKEN_SOURCE` (las variables de `$env:` viven sólo en su proceso, así que una consola nueva no la tiene), o quítala en la misma consola (`Remove-Item Env:SYNCLAYER_PLANNER_TOKEN_SOURCE`). Vuelve a definir `SYNCLAYER_PLANNER_TENANT` con el inquilino correcto, tanto en una consola nueva como en la misma consola si la reutilizas (`$env:SYNCLAYER_PLANNER_TENANT = '<guid-del-inquilino>'`), y abre Claude Code. **Esperado:** la vista previa ya no muestra la fuente `azcli` ni el aviso, y se necesita `SYNCLAYER_PLANNER_CLIENT_ID` y `/sl-planner login`.

### Al terminar
Borra la tarea de prueba o el plan descartable, cierra la sesión de `az` si no la necesitas y cierra la consola con las variables. Las marcas «sin verificar» de la documentación se cambian después, a mano y con tu registro delante.

### Registro (fuente de Azure CLI)

Rellénalo tú; deja vacío lo que no probaste.

| Prueba | Fecha | Qué ocurrió de verdad | Coincide con lo esperado |
|---|---|---|---|
| Versión de Azure CLI | | | |
| A1 vista previa con la fuente azcli | | | |
| A2 leer con el token de Azure CLI | | | |
| A3 una escritura confirmada y comprobada en Planner | | | |
| A4 inquilino distinto | | | |
| A4 sin sesión de Azure CLI | | | |
| A4 `planner login` con la fuente azcli | | | |
| A5 volver al código de dispositivo | | | |
| El token de Azure CLI permite leer y escribir tareas de Planner | | | |
| Forma real de la salida de `az` (`accessToken`, `expires_on`, `tenant`, `tid`) | | | |

## Prueba real automatizada

Hay un script que repite estas comprobaciones contra un plan descartable y apunta el resultado. Lo ejecutas tú, en tu consola, con las variables de entorno y la sesión de Planner como en «Antes de empezar». Hubo una corrida real el 2026-12-28 con el S6 anterior (S1 a S5 PASS, S6 FAIL por premisa falsa); el S6 nuevo no se ha vuelto a correr; el registro de la guía sigue vacío y lo no anotado sigue sin verificar: lo que no cubre (más abajo) y todo lo que informa siguen sin verificar hasta que lo anotes en el registro.

```
python -I -B tools/planner_live_check.py --plan <id-del-plan> --bucket <id-del-bucket> --this-plan-is-disposable [--confirm-plan <el-mismo-id-del-plan> --confirm-bucket <el-mismo-id-del-bucket>]
```

Opciones: `--steps S1,S3,...` o `all` (por defecto, S1 a S6); `--non-interactive` (con pasos que escriben, S3, S5 o S6, exige `--confirm-plan` y `--confirm-bucket`); `--confirm-plan <id>` (igual a `--plan`) y `--confirm-bucket <id>` (igual a `--bucket`) sustituyen a las preguntas en las que, antes de canjear la sesión y de la primera escritura, el script te pide reescribir el id del plan y el del bucket (si no coinciden, código 2 sin escribir; no se comprueba que el bucket pertenezca al plan: eso lo dice Planner); y `--report <archivo>` (guarda la salida; no sobrescribe un archivo existente y se rechaza una ruta dentro del repositorio, porque lleva ids del plan y de la tarea: guárdalo fuera de cualquier repositorio).

Sin `--this-plan-is-disposable`, o sin un `--plan` y un `--bucket` válidos, el script sale con código 2 antes de leer ninguna credencial y sin abrir red. Lo mismo si no corre en modo aislado (`python -I -B`, como arriba) o si una corrida que escribe no tiene una consola interactiva (stdin y stdout): no se escribe desde un proceso que el modelo lance con las entradas redirigidas. Es una barrera de texto y de comprobación del script, no un control: el modelo sigue sin deber ejecutarlo.

Qué hace, con la clave sintética `c901` y un mapa en memoria (sin lanzador, sin git; nunca borra ni archiva):

- Se niega (código 1, sin escribir) si el bucket tiene alguna tarea cuyo título no empiece por `[c9xx] ` o más de una página de tareas, y repite esa comprobación antes de cada escritura. NO impide escribir en un bucket vacío de un plan real (por eso pide reescribir el id del plan). Antes de canjear la sesión comprueba que los módulos del motor salen de la carpeta `tools/` del script, y canjea el refresh token una sola vez.
- **S1** lee el bucket; **S2** comprueba que la vista previa propone una sola alta; **S3** crea `c901` confirmando con la huella de esa vista previa; **S4** empareja por prefijo con el mapa vacío y comprueba «sin cambios»; **S5** cambia el título, lo actualiza y vuelve a leer; **S6** envía un PATCH con otro título y un ETag viejo y espera el fallo cerrado (409).

Lo que imprime sale de plantillas fijas y de datos del propio script (claves, ids, nombres de campo, estados); el único texto de Planner son los títulos de S1, en líneas con el prefijo `| `, escapados y recortados. Nunca imprime tokens, cabeceras ni ids de usuario. Termina con una tabla PASS, FAIL o SKIPPED por paso y código de salida 0 solo si no hubo FAIL.

Qué NO cubre: el 429 real, la paginación de un bucket grande, las capas de `sl_cli`, el lanzador y la skill, ni Claude Code real. La tarea creada sigue en el bucket: borra el plan descartable al terminar.
