# Prueba real de la integración con Trello

Guía para que el propietario compruebe, con un tablero descartable, lo que las pruebas automáticas no pueden comprobar (V1 a V5 de «Límites de la integración con el tablero» del `README.md`). Todas las pruebas del repositorio usan un servicio simulado: nada de esto está verificado contra un Trello real hasta que rellenes el registro del final. No marques nada como verificado en la documentación hasta entonces.

Lo que sigue son pasos para ejecutar tú, a mano. Nada de esta guía se ejecutó.

## Antes de empezar

1. **Reinstala.** Las skills `/sl-board` y `/synclayer-board` y el lanzador nuevo solo llegan a `~/.claude` al reinstalar. Haz primero un `-DryRun` y lee lo que dice:

   ```
   powershell -NoProfile -ExecutionPolicy Bypass -File .\install.ps1 -DryRun
   ```

   Si el ensayo sale bien, instala sin `-DryRun`. Reinicia después las sesiones de Claude Code abiertas.
2. **Trabaja en una copia del proyecto, no en el original.** `board init` y `board write` escriben `docs/product/board.json` y `docs/product/board-map.json` y hacen commits. Haz un clon local temporal (por ejemplo, `git clone c:\NotionGroup\SyncLayer <carpeta-temporal>`), abre Claude Code en esa carpeta y bórrala al terminar. El clon trae las tarjetas c01 a c05 del sprint s1.
3. **Tablero descartable.** Crea en Trello un tablero nuevo solo para esto, con una lista vacía (por ejemplo, «Prueba SyncLayer»). No uses un tablero con datos reales ni compartido con otras personas: lo que envía `/sl-board` (títulos y notas de release) lo ve cualquiera que vea el tablero.
4. **API key y token.** Crea una key desde la administración de Power-Ups de Trello (el token lo autoriza tu usuario). Pide lectura y escritura, y una expiración corta (por ejemplo, 1 día). Los pasos exactos siguen la documentación de Trello y pueden haber cambiado: si difieren, anótalo en el registro.
5. **Variables de entorno, solo en esta consola.** En PowerShell, con tus valores, y abre Claude Code desde esa misma consola:

   ```
   $env:SYNCLAYER_TRELLO_KEY = '<tu-key>'
   $env:SYNCLAYER_TRELLO_TOKEN = '<tu-token>'
   ```

   Nunca los escribas en un archivo del repositorio ni los pegues en el chat. Las hereda toda orden de esa sesión: úsala solo para esta prueba.
6. **Id de la lista.** Son 24 caracteres hexadecimales. Una forma posible es abrir el JSON del tablero en el navegador, con tu sesión de Trello, y copiar el `id` de la lista (si el procedimiento cambia, anótalo). Guárdalo con `/sl-board init <id-de-la-lista>` y contesta la pregunta.

## Qué observar

Para cada prueba, anota en el registro lo que ocurrió de verdad. «Esperado» es lo que dicen el código y el README; si Trello hace otra cosa, eso es el hallazgo.

### V1. Autenticación y errores reales (TLS, 401)

1. Con una key y un token inventados pero con forma válida (8 a 512 caracteres alfanuméricos, por ejemplo `aaaaaaaaaaaa`), corre `/sl-board`, contesta que sí a la pregunta de lectura y mira el resultado.
2. **Esperado:** `board read` sale con código 1 y un mensaje fijo con la razón (por ejemplo, un `status`); no aparece ninguna credencial en la salida; no se crea ni se modifica nada.
3. Anota el estado HTTP real que Trello da para una credencial mala y si el mensaje es comprensible. Después vuelve a poner las credenciales buenas.
4. Si la conexión falla por el certificado (por ejemplo, una red con inspección TLS), anótalo: el cliente verifica el certificado y no usa proxy.

### V2. Ida y vuelta de `name` y `desc`

1. Con las credenciales buenas, corre `/sl-board`, contesta la lectura y la escritura de la primera tarjeta (c01).
2. En Trello, abre la tarjeta creada y compara el título y la descripción con lo que mostró la pregunta (la primera línea de la descripción debe ser `synclayer-card: c01`).
3. Vuelve a correr `/sl-board` (otra lectura).
4. **Esperado:** `sin cambios` para c01. Si Trello cambió el texto (recortes, saltos de línea, markdown, espacios), la lectura propondrá una actualización de c01 cada vez: anota exactamente qué cambió; eso obliga a ajustar el motor.

### V3. Paginación y tarjetas archivadas

1. Escribe las cinco tarjetas (una pregunta y una escritura por cada una). Compara `Tarjetas en la lista: N` de la lectura con las que ves en la lista de Trello.
2. Archiva en Trello una tarjeta ya escrita (por ejemplo, c01). Corre otra lectura.
3. **Esperado:** un `Aviso:` de tarjeta archivada y se salta solo esa clave; el resto sigue. Anota si `Tarjetas en la lista` cuenta o no las archivadas (si la API las devuelve).
4. Opcional: crea a mano en Trello hasta tener 50 tarjetas en la lista. **Esperado:** la lectura sale con código 1 por `list_suspect` y no crea tarjetas nuevas. Anota si la lista devuelve las 50 en una sola respuesta o recortada (paginación).

### V4. Tarjeta borrada y tarjeta plantada

1. Borra en Trello (no archives) una tarjeta mapeada, por ejemplo c05, y corre una lectura. **Esperado (suposición del README):** código 1 y el lote bloqueado, porque el GET por id no da 200. Anota el estado real que devolvió Trello. Para recuperar el tablero, quita la entrada de c05 de `docs/product/board-map.json` a mano en la copia.
2. Crea a mano en Trello una tarjeta cuyo título sea cualquiera y cuya descripción empiece por `synclayer-card: c03`. Corre una lectura. **Esperado:** se empareja o se bloquea con un `Problema:` (clave que no coincide, emparejado ambiguo), nunca se duplica en silencio. Anota qué salió y si la pregunta de escritura mostró el aviso de tarjetas emparejadas.

### V5. Límite de peticiones (429) y visibilidad inmediata

1. Provocar un 429 real es difícil y no hace falta insistir: si durante la prueba aparece `rate_limited` o un mensaje de espera, anota cuándo y con cuántas peticiones.
2. **Visibilidad inmediata:** justo después de una escritura que crea una tarjeta, corre la lectura siguiente. **Esperado:** `sin cambios` para esa clave (la tarjeta nueva aparece enseguida en la lista). Si no aparece y la lectura propone crearla otra vez, anótalo: sería una duplicación posible.

### V6. Estado real de una tarjeta borrada, movida y desconocida

Tres casos a probar a mano. En cada uno anota el estado HTTP real que devuelve Trello al GET por id (no lo supongas) y qué clasificaría `unmap`. No marques nada como verificado hasta tenerlo registrado.

1. **Borrada:** borra en Trello (no archives) una tarjeta mapeada y mira el estado del GET por id.
2. **Movida a un tablero sin acceso:** mueve una tarjeta mapeada a un tablero al que el token no llega y mira el estado. Si es 404 y no 401 o 403, `unmap` la vería como borrada.
3. **Id inexistente:** pon en una copia del mapa un id de 24 hexadecimales que no exista y mira el estado.

### V7. Rutas de lectura nuevas: tableros, listas e información de una lista

Sólo lectura, con un tablero descartable. Anota lo que ocurre de verdad; no lo supongas.

1. **`board boards`:** con `--confirm`, comprueba que el tablero descartable aparece por su id, que el tope de 50 y el aviso de `more` se comportan como dice el README y que los nombres salen escapados en su línea.
2. **`board lists TABLERO`:** comprueba las listas abiertas, el estado HTTP real de un tablero inexistente (el 404 está sin verificar) y la propuesta por nombre con listas llamadas `Backlog`, `Por hacer`, `En curso`, `Hecho` y `Cancelada`.
3. **`board check --confirm`:** comprueba `closed` e `idBoard` de la lista configurada.

### Comprobaciones transversales

- Cada escritura tuvo su propia pregunta con `No escribir` primero y ninguna opción recomendada.
- Ninguna salida, ningún archivo de `docs/product/`, ningún commit (`git log -p`) ni la carpeta del clon contienen la key ni el token. Búscalos con las herramientas de tu editor.
- Los commits fueron solo `product: board init` y `product: board map <clave>`, y tocaron solo `docs/product/`.
- Un Ctrl+C durante una escritura (si quieres probarlo) deja `Guardado: docs/product/board-map.json` y un mensaje; la lectura siguiente empareja por marcador.

## Al terminar

1. **Revoca el token** en Trello y cierra la consola con las variables definidas (o borra las variables de esa sesión).
2. Borra el tablero descartable y la carpeta del clon.
3. Rellena el registro y decide qué pasa con los límites del README: las marcas «sin verificar» se cambian después, a mano y con tu registro delante, no antes.

## Registro

Rellénalo tú; deja vacío lo que no probaste.

| Prueba | Fecha | Qué ocurrió de verdad | Coincide con lo esperado |
|---|---|---|---|
| V1 autenticación, 401, TLS | 2026-12-22 | Con credenciales buenas, `board read` conectó a `api.trello.com` y leyó la lista (TLS verificado, sin proxy). Con credenciales falsas (script automatizado, S1, 2026-12-22): un GET real dio HTTP 401. | Sí |
| V2 `name` y `desc` de ida y vuelta | 2026-12-22 | Creadas c01 a c09; las lecturas siguientes dieron `sin cambios`, así que Trello no alteró el texto de forma que cambie la comparación. No se comparó a mano el texto en la interfaz de Trello. | Sí |
| V3 archivadas y paginación | 2026-12-22 | Archivada c01: `Aviso: c01 esta archivada en Trello: se salta`, exit 0, el resto sigue. `Tarjetas en la lista` NO cuenta las archivadas (9 pasó a 8). Paginación y el límite de 50 sin probar (solo 9 tarjetas). | Sí (archivadas); paginación sin probar |
| V4 tarjeta borrada y tarjeta plantada | 2026-12-22 | Borrada c05 (no archivada): `board read` salió con exit 1 y `no se completo: Trello respondio con un estado no aceptado` (el mensaje no dice el estado HTTP; probablemente 404, sin confirmar). Tras quitar la entrada de c05 del mapa a mano y commitearla, se recreó sin problema. Plantada con `synclayer-card: c03` (c03 ya mapeada): la lectura dio `Tarjetas en la lista: 9`, `sin cambios`, exit 0, sin `Problema:` ni emparejado: se ignora en silencio. No se duplicó nada. El emparejado por marcador de una clave SIN entrada en el mapa no se probó. | Borrada: sí. Plantada: parcial (no se duplica, pero no hay aviso ni `Problema:`) |
| V5 429 y visibilidad inmediata | 2026-12-22 | Sin 429. Cada tarjeta creada apareció en la lectura siguiente (`Tarjetas en la lista` subió de 1 en 1 y la clave dejó de proponerse). | Sí (visibilidad); 429 sin observar |
| V6 estado real de borrada, movida y desconocida | 2026-12-22 | Script automatizado, S8: tras archivar y eliminar la tarjeta de c902 en la interfaz, `probe_card` dio `absent` y el GET por id dio HTTP 404 exacto; c901 dio `present` y c903 archivada dio `archived`. NO se probó una tarjeta movida a un tablero al que el token no llega (el posible falso `absent` sigue sin observar). | Borrada: sí. Movida: sin probar |
| V7 rutas de lectura (`board boards`, `board lists`, `list_info` y propuesta por nombres) | | | |
| Corrida automatizada (`tools/trello_live_check.py`) | 2026-12-22 | S1 a S8 en PASS contra una lista descartable: 401 con credenciales falsas; ida y vuelta de `name` y `desc` sin cambios (S4); actualización de un título (S5); marcador duplicado: aviso `duplicate_marker` y ninguna escritura (S6); archivada: aviso `archived` y solo esa clave se salta (S7); eliminada: `absent` y 404 (S8). S9 (429 y visibilidad bajo carga) no se fuerza. | Sí |
| Sin credenciales en salidas, archivos ni commits | | Ninguna salida de esta prueba mostró la key ni el token. La búsqueda en `docs/product/`, en `git log -p` y en el árbol NO se hizo. | Pendiente |

## Prueba real automatizada

Hay un script que repite estas comprobaciones contra una lista descartable y apunta el resultado. Lo ejecutas tú, en tu consola, con las variables de entorno definidas como en «Antes de empezar» (paso 5). El script se ejecutó una vez contra una lista descartable de un Trello real (2026-12-22, S1 a S8 en PASS, ver el registro); lo que no cubre (más abajo) sigue sin verificar.

```
python -I -B tools/trello_live_check.py --list <id-de-la-lista> --this-list-is-disposable [--confirm-list <el-mismo-id>]
```

Opciones: `--steps S1,S3,...` o `all` (por defecto, S1 a S8 más S10 a S12; con `--non-interactive`, S1 a S5 más S10 a S12); `--non-interactive` omite los semimanuales (con `--steps` explícito salen SKIPPED, y también si no hay entrada, EOF); `--confirm-list <id>` (igual a `--list`) sustituye a la pregunta en la que, antes de la primera escritura, el script te pide reescribir el id de la lista (con `--non-interactive` y pasos que escriben, S3 o S5, es obligatoria; si no coincide, código 2 sin escribir); y `--report <archivo>` (guarda la salida; no sobrescribe un archivo existente y se rechaza una ruta dentro del repositorio, porque lleva ids del tablero, de sus listas y de las tarjetas: guárdalo fuera de cualquier repositorio).

Preparación para S12: en el tablero descartable crea a mano cinco listas llamadas exactamente `Backlog`, `Por hacer`, `En curso`, `Hecho` y `Cancelada`; sin ellas S12 sale SKIPPED. Para repetir solo S12 (o S10 y S11), que son de solo lectura:

```
python -I -B tools/trello_live_check.py --list <id-de-la-lista> --this-list-is-disposable --steps S12
```

Aviso: S10 lee en memoria los nombres de TODOS los tableros abiertos del token (no los imprime). La guarda de lista ajena (se niega si hay tarjetas que no son de la prueba) aplica también a S10 a S12. Si el token ve más tableros o listas que el tope de lectura (50), S10 y S11 salen SKIPPED (inconcluso), no FAIL.

Qué hace, con claves sintéticas `c901` a `c905` y un mapa en memoria (sin lanzador, sin git; de `sl_cli` solo usa dos funciones puras en S12; nunca borra ni archiva):

- Se niega (código 1, sin escribir) si la lista tiene alguna tarjeta que no lleve el marcador de una clave `c9xx`, y repite esa comprobación antes de cada escritura. NO impide escribir en una lista vacía de un tablero real (por eso pide reescribir el id) ni ve las tarjetas archivadas. Usa una lista nueva y vacía en cada corrida: S2 falla y corta la corrida si no está vacía. Antes de leer las credenciales comprueba que `sl_trello` y los módulos que importa salen de la carpeta `tools/` del script.
- **S1** credenciales inventadas: un GET real debe dar un error de estado; anota el estado HTTP real (V1).
- **S2** vista previa de la lista vacía: solo altas.
- **S3** crea `c901` a `c903`, una escritura por invocación, confirmando con la huella de esa vista previa.
- **S4** ida y vuelta (V2): la lectura siguiente debe dar «sin cambios»; si no, imprime solo los nombres de los campos que difieren.
- **S5** cambia el título de `c901`, lo actualiza y vuelve a leer.
- **S6** (semimanual, V4) te pide crear a mano una tarjeta cuya descripción empiece por `synclayer-card: c902`; espera el aviso de marcador duplicado y ninguna escritura sobre `c902`.
- **S7** (semimanual, V3) te pide archivar la tarjeta de `c903`; espera el aviso de archivada y que se salte solo esa clave.
- **S8** (semimanual, V4a y V6) te pide ELIMINAR la tarjeta original de `c902` (en la interfaz de Trello hay que archivarla primero y luego usar «Eliminar»; archivarla sola no vale) y la indica por su título sintético, porque el id de 24 hexadecimales no se ve en la interfaz (el script lo imprime solo como dato). Comprueba con `probe_card` que da «absent» y que el GET por id da el estado HTTP 404, además de `c901` presente y, solo si S7 llegó a preguntar, `c903` archivada.
- **S10** (solo lectura) lee los tableros abiertos del token y comprueba que el tablero de la lista usada aparece por su id. Imprime solo ids y recuentos, ningún nombre.
- **S11** (solo lectura) lee la lista usada (`closed` debe ser falso, `idBoard` debe coincidir con el tablero de S10) y las listas abiertas de ese tablero, entre las que debe estar la lista usada.
- **S12** (solo lectura) pasa los nombres de las listas del tablero a la propuesta por nombres de `sl_cli` (`_board_propose`) y espera que con listas llamadas `Backlog`, `Por hacer`, `En curso`, `Hecho` y `Cancelada` empareje los cinco estados. Si faltan listas o un nombre aparece dos veces, termina en SKIPPED (no falla) y dice qué crear a mano en Trello. No imprime ningún nombre de lista.

Lo que imprime sale de plantillas fijas y de datos del propio script (claves, ids, nombres de campo, estados, nombres de estado del propio script); nunca texto devuelto por Trello ni credenciales. Termina con una tabla PASS, FAIL o SKIPPED por paso y código de salida 0 solo si no hubo FAIL.

Qué NO cubre: el 429 real y la visibilidad inmediata en condiciones de carga (S9, NO PROBADO), la paginación y el límite de 50 tarjetas, las capas de `sl_cli`, el lanzador y la skill `/sl-board`, ni Claude Code real. Las tarjetas creadas siguen en la lista: borra o archiva esa lista descartable (no un tablero que tenga otras listas con datos tuyos) y revoca el token al terminar.
