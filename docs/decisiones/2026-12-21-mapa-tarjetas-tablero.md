# Decisión: mapa entre tarjetas del repositorio y del tablero (tarjeta c03, FR-07 y FR-08)

Fecha: 2026-12-21. Estado: decidido por el propietario 2026-12-21.

## Contexto

FR-07 pide que una sincronización repetida actualice la misma tarjeta del tablero en lugar de duplicarla. Para eso hace falta un mapa de clave de tarjeta del repositorio (`cNN`) a id de tarjeta del tablero. FR-08 pide que la vista previa diga «sin cambios» cuando el tablero ya refleja el repositorio, sin preguntar ni escribir.

El repositorio es público, así que el mapa no puede guardar secretos. La decisión 2026-12-19 (`2026-12-19-medio-escritura-trello.md`, puntos 6 y 8) deja dos hechos de partida: no hay clave de idempotencia documentada en la API, y la correspondencia se guarda en el repositorio con un GET antes de escribir. Ambos puntos son inferencias, no verificadas.

## Opciones consideradas

- **Archivo versionado `docs/product/board-map.json` (elegida).** Compartido por todos los clones, visible en la revisión de cambios y sin tocar el esquema de `product.json`.
- **Archivo local en `.synclayer/`.** Descartada: no se comparte, y otro clon sin el archivo crearía tarjetas duplicadas.
- **Campo nuevo en `product.json`.** Descartada: cambia el esquema, y un clon antiguo rechazaría el archivo con `bad_keys` (todas las órdenes de producto fallarían).

## Formato

```
{"schema": 1, "cards": {"cNN": "<id de tarjeta del tablero>"}}
```

- `schema` es el entero 1. `cards` es un objeto: clave de tarjeta válida (`sl_product.valid_key`) a id del tablero.
- Un id del tablero son EXACTAMENTE 24 caracteres hexadecimales en minúscula. Cualquier otra forma (una credencial, un token, una URL) se rechaza, así que nada con aspecto de secreto entra al mapa.
- Ninguna otra clave está permitida. Claves repetidas, `NaN`, `Infinity`, retornos de carro y caracteres no ASCII (el BOM incluido) se rechazan al leer.

Serialización canónica (`tools/sl_boardmap.py`, `serialize_map`): tarjetas ordenadas por número de clave, una entrada por línea, LF, ASCII y un salto final. Tope de 64 KiB de texto y de 1000 entradas. El serializador valida antes de escribir: nunca produce algo que el lector rechace.

Lo que el mapa nunca guarda: credenciales, tokens, URLs ni títulos.

## Consecuencias

- El repositorio público muestra los ids de tarjeta del tablero. Es una consecuencia aceptada.
- Sólo la rama de integración escribe el archivo. Una rama de tarjeta `card/<ID>` no debe tocar `docs/product`, como cualquier otro archivo de esa carpeta.
- La tarjeta c03 NO hace E/S del archivo ni cambia la lista cerrada de rutas de `sl_product.area_rel_kind`: eso lo añade la tarjeta c05. Hoy el módulo es puro y sólo define, valida y serializa el formato. RESUELTO por c05: la E/S de `docs/product/board-map.json` y su alta en `sl_product.area_rel_kind` ya están hechas (el módulo `sl_boardmap` sigue puro).

## Idempotencia: reglas de `plan_sync`

`plan_sync(rows, mapping, board)` compara las filas de la vista previa (`sl_board.preview_rows`) con el mapa y con lo que el tablero ya tiene:

- Clave que no está en el mapa: acción `create` con la fila completa de la lista blanca.
- Clave en el mapa y tarjeta del tablero distinta en algún campo: acción `update` sólo con los campos que difieren.
- Sin diferencias: ninguna acción. Con ninguna acción y ningún problema el resultado es `unchanged`, y `describe` imprime la frase exacta `sin cambios` (más los avisos, si hay).
- Falla cerrado. Un problema bloquea y deja las acciones vacías: nada se escribe. Problemas: `missing_board_card` (la clave está en el mapa pero su id no está en el tablero: nunca se recrea en silencio, para no duplicar), `duplicate_id` (dos claves con el mismo id), `bad_board_card` (tarjeta del tablero con forma fuera de la lista blanca) y `map_full` (las creaciones superarían las 1000 entradas).
- Una clave del mapa que ya no está en el repositorio (huérfana) es sólo un aviso: se informa y nunca se borra.
- Las tarjetas del tablero que no están en el mapa se ignoran en su contenido, aunque tengan mala forma; pero un id del tablero con forma no válida (no son 24 hexadecimales en minúscula) hace que todo el plan dé `bad_input`.

## Puntos abiertos para c04 y c05

Los dos primeros los resolvió c04 (plan `docs/plans/2026-12-21-c04-escritura-trello.md`, simulado: sin probar contra un Trello real); el resto queda para las tarjetas siguientes.

- RESUELTO por c04: emparejar una tarjeta ya creada tras un timeout o un 5xx del POST, cuando todavía no hay entrada en el mapa. La clave viaja en Trello como marcador (`synclayer-card: cNN`, primera línea de `desc`) y `board_view` (en `tools/sl_boardmap.py`, `plan_sync` no cambia) empareja las claves sin entrada leyendo siempre la lista antes de crear; el POST perdido no se repite.
- RESUELTO por c04: guardar el mapa tras cada creación y no al final del lote. `sync_step` hace como mucho una escritura por invocación y llama a la función `persist` tras confirmar y antes de la escritura (los emparejados) y tras crear (la tarjeta nueva), antes de devolver. La E/S del archivo `board-map.json` (RESUELTA por c05: lectura, escritura y alta en `area_rel_kind`) vive en `sl_cli`.
- `map_full` y `missing_board_card` no tienen salida de producto: se resuelven a mano editando el archivo.
- Trello podría normalizar los títulos; entonces la comparación siempre vería una diferencia y «sin cambios» no aparecería nunca. Es posible, no verificado.

Nada de lo anterior se ha comprobado contra un Trello real: las pruebas usan un tablero simulado.
