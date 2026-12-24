# Plan: tarjeta c19, página del Dashboard (función pura, salida escapada, sin recursos externos)

Fecha: 2026-12-24. Rama: `card/s2-c19-dashboard-pagina-escapada`. Requisito: FR-13 (y NFR-03, NFR-09). Fuentes leídas como
datos: `docs/product/cards/c19-dashboard-pagina-escapada.md`, `docs/product/cards/c20-dashboard-refresco-una-accion.md`,
`docs/plans/2026-12-24-c18-dashboard-datos.md` (3.1, 3.4, 3.5, 11 y 12), `docs/product/PRD.md` (FR-13, NFR-03, NFR-09),
`tools/sl_dash.py`, `_dash_load` y `_dash_collect` de `tools/sl_cli.py`, `visible_escapes` de `tools/sl_cli.py`,
`has_hidden_chars` de `tools/sl_product.py`, `write_data_file` de `tools/ui_config.py`, `_release_notes_write` de
`tools/sl_cli.py`, `FORBIDDEN` y `NoHiddenChars` de `tests/test_ui_static.py`, `tests/test_sl_dash.py` (`Static`, `Purity`) y
`tests/test_sl_dash_data.py`. Este plan NO cambia nada bajo `docs/product/` (un diff de una rama `card/` que toque esa carpeta
es un hallazgo Important y bloquea el paso a done).

c19 entrega SÓLO una función pura `datos -> bytes de la página` y sus pruebas. Sin subcomando, sin skill, sin archivo
gestionado, sin escritura en disco y sin cambio en `tools/sl_cli.py`: todo eso es de c20.

## 0. Decisiones que necesita el propietario (antes de empezar T1)

Cada una con la recomendada primero. Detalle en la sección 4.

| Id | Pregunta | Recomendada | Alternativas |
|---|---|---|---|
| E1 | Estilo de la página: la tarjeta prohíbe scripts en línea, estilos en línea y recursos externos | (c) sin CSS: sólo HTML semántico (títulos, tablas, listas); un único archivo | (a) segundo archivo `dashboard.css` generado junto a la página; (b) `<style>` en línea con CSP y hash fijo; (d) hoja en una URL `data:` |
| E2 | Codificación de la salida | (a) bytes ASCII puros: todo carácter no ASCII sale como referencia numérica `&#xHHHH;` | (b) UTF-8 con `<meta charset>` |
| E3 | Marcador propio del archivo (lo comprobará c20 antes de reemplazar) | (a) prefijo fijo: tipo de documento en la línea 1 y comentario marcador en la línea 2 | (b) comentario marcador en la línea 1, antes del tipo de documento (como `release-notes.md`) |
| E4 | Datos con forma inesperada en la función | (a) nunca lanza: devuelve la página fija de fallo interno, sin eco | (b) lanza un error de mensaje fijo y c20 decide |
| E5 | Idioma y acentos de los textos fijos | (a) español sin acentos, como toda la salida de `sl_cli` y los mensajes de `sl_dash` | (b) español con acentos (como referencias numéricas) en los rótulos propios; los textos de `sl_dash` y de `sl_cli` seguirían sin acentos |
| E6 | Topes de la página | (a) 200 problemas, 100 tarjetas por lista, 10 sprints cerrados y 10 releases (los últimos), 50 claves por release, 200 caracteres por título; el resto «y N mas» | (b) otros números que indique el propietario |
| E7 | Con estado inválido: qué se ve en los cuatro grupos | (a) los cuatro títulos de grupo siguen y cada uno lleva el texto fijo «no disponible»; arriba, el mensaje fijo de `sl_dash` | (b) sólo el mensaje fijo, sin los títulos de grupo |
| E8 | Nombre sugerido del archivo para c20 | (a) `dashboard.html` (constante `PAGE_FILE`; c20 puede cambiarla en su plan) | (b) sin constante en c19 |

## 1. Objetivo y fuera de alcance

**Objetivo.** Un módulo puro nuevo, `tools/sl_dashpage.py`, con `render(data)`: recibe el diccionario de
`sl_dash.build` (el que devuelve `sl_cli._dash_collect`) y devuelve los bytes de una página HTML estática que muestra los cuatro
grupos, el estado del sprint en curso, el aviso de estado inválido, el aviso de tokens desfasados y la línea del tablero. Todo
texto que viene de los datos sale escapado y nunca se interpreta. La página no lleva scripts, estilos, atributos de evento,
enlaces, formularios ni controles.

Los cinco criterios de la tarjeta:

1. Un título con marcado HTML, caracteres de control y bidi sale escapado y no como marcado.
2. Prueba estática: sin scripts ni estilos en línea, sin atributos de evento, sin URLs externas; el código no importa módulos
   de procesos.
3. La página trae los cuatro grupos, el estado del sprint en curso y, con estado inválido, el mensaje fijo en lugar de las
   cifras.
4. Sin formularios ni controles que cambien el estado del producto.
5. `python -B -m unittest tests.test_ui_static` pasa (archivos nuevos ASCII y sin caracteres ocultos).

**Fuera de alcance (c20).** La orden de usuario, el subcomando, la skill, el lanzador, el manifiesto, la escritura en
`.synclayer/` con `ui_config.write_data_file`, la comprobación del `.gitignore`, el import de `sl_dashpage` en `sl_cli` (y las
listas de `MainRobustness`), y la documentación de usuario del Dashboard. También fuera: cualquier acción de edición, servir la
página por la UI local (D1 de c18 eligió la página generada), y cambiar `sl_dash.py`, `sl_cli.py` o `sl_product.py`.

## 2. Supuestos

- S1. D1 de c18 está decidida: página estática generada en `.synclayer/`. No se reabre.
- S2. La entrada de `render` es SÓLO el diccionario de `_dash_collect` (condición de la sección 11 de c18); nunca el resultado
  de `_dash_load`.
- S3. `tools/sl_cli.py` no cambia en c19: `sl_cli.COMMANDS` sigue en doce, ningún archivo gestionado cambia y
  `python -B tools/build_manifest.py --check` debe salir 0. Las pruebas importan `sl_cli` y `sl_dashpage` por separado.
- S4. Un archivo de tarjeta real no puede traer caracteres ocultos en el título (`sl_product` los rechaza al analizar): la
  prueba con control y bidi se hace sobre el diccionario (una tarjeta de prueba en los datos); la de punta a punta, con un
  archivo de tarjeta real, cubre el marcado HTML. Aun así `render` no confía en esa validación.
- S5. El diccionario no trae nombre del proyecto ni rutas: la página no los muestra.
- S6. `render` no lee el reloj: la hora mostrada es `data["generated"]`.

## 3. Diseño

### 3.1 Módulo: nuevo `tools/sl_dashpage.py` (no dentro de `sl_dash.py`)

| | Nuevo `tools/sl_dashpage.py` (elegida) | Dentro de `tools/sl_dash.py` |
|---|---|---|
| Garantías de c18 | `sl_dash` sigue importando sólo `datetime` y `sl_product`; su verificador (`ALLOWED_IMPORTS`, `ALLOWED_ATTRS`) no se toca | Hay que abrir la lista cerrada de atributos (`has_hidden_chars`) y mezclar datos con presentación |
| Revisión de seguridad | `hector` revisa un archivo que sólo escapa y arma texto | El diff mezcla con código ya revisado |
| Pruebas | Archivo propio `tests/test_sl_dashpage.py` | `tests/test_sl_dash.py` (más de 1000 líneas) crece |
| Coste | Un módulo más que registrar | Ninguno |

`tools/sl_dashpage.py`: ASCII, sin CR, sólo `import sl_dash` e `import sl_product` (sin alias, sin `from`). Lista cerrada de
atributos: de `sl_dash`, `TOP_KEYS`, `SPRINT_KEYS`, `PLANNED_KEYS`, `CARD_KEYS`, `COUNT_KEYS`, `NEXT_KEYS`, `STATE_STATUSES`,
`PRD_STATUSES`, `APPROVAL_STATUSES`, `CARDS_STATUSES`, `BOARD_STATUSES`, `NEXT_LABELS`, `MESSAGES`, `MSG_NO_SPRINT` y
`MSG_TOKENS_STALE`; de `sl_product`, sólo `has_hidden_chars`. No importa `html`, `unicodedata`, `os`, `io`, `sys`, `datetime`,
`socket`, `http`, `urllib`, `subprocess`, `shutil`, `ctypes`, `sl_cli`, `ui_*`, `sl_trello` ni nada de `tests/`. No tiene
efectos al importar.

### 3.2 Interfaz (exacta)

```python
# tools/sl_dashpage.py
PAGE_FILE = "dashboard.html"                 # E8: nombre sugerido para c20 (cumple _DATA_NAME_RE de ui_config)
PAGE_MARKER = "<!-- synclayer-dashboard v1: pagina generada, datos del repositorio sin verificar -->"
PAGE_PREFIX = b"<!DOCTYPE html>\n" + PAGE_MARKER.encode("ascii") + b"\n"   # E3: lo que c20 compara con startswith
PAGE_CSP = "default-src 'none'; base-uri 'none'; form-action 'none'"
SECTION_IDS = ("avisos", "sprint", "en-curso", "hecho", "por-hacer", "planificado")
CAP_PROBLEMS = 200
CAP_CARDS = 100
CAP_SPRINTS = 10
CAP_RELEASES = 10
CAP_RELEASE_KEYS = 50
CAP_TEXT = 200                               # puntos de codigo por texto de datos, antes de escapar
ALLOWED_TAGS = (...)                         # lista cerrada, ver 3.4
TEXTS = {...}                                # catalogo cerrado de textos fijos de la pagina (ASCII)

def escape(text): ...                        # str -> str ASCII, seguro en texto y en valor de atributo
def render(data): ...                        # dict de sl_dash.build -> bytes ASCII; nunca lanza (E4)
```

- `render` devuelve `bytes` ASCII con LF, que empiezan por `PAGE_PREFIX` y terminan en un LF. Bytes y no texto porque
  `ui_config.write_data_file` recibe bytes y porque así ninguna capa posterior elige codificación.
- Determinismo: la misma entrada da los mismos bytes. Sin reloj, sin azar, sin `id()`, sin `repr()`, sin depender del orden de
  inserción de los diccionarios (se recorren las tuplas de claves de `sl_dash` y las listas ya ordenadas), sin configuración
  regional.
- Pura: no modifica `data`, no escribe, no abre red, no lanza procesos, no lee entorno.
- E4 = a: `render` valida la forma (claves exactas `TOP_KEYS`, tipos exactos con `type(x) is ...`) y, ante cualquier
  desviación o excepción no prevista, devuelve la página fija de fallo interno (construida sin tocar `data`, con
  `sl_dash.MESSAGES["internal"]`). Nunca repite un valor recibido ni el texto de una excepción (NFR-03, NFR-09).

### 3.3 Escapado (condición obligatoria de la sección 11 de c18)

Una sola función, `escape(text)`, por la que pasa TODO texto que sale de `data` (títulos, problemas, `message`, versiones,
fechas, instantes, claves, números ya convertidos). Recorre el texto UNA vez, carácter a carácter, en este orden:

1. Carácter oculto (`\n`, `\t`, `\r`, o `sl_product.has_hidden_chars(c)` verdadero: controles, bidi, ancho cero, separadores de
   línea, uso privado, sin asignar, sustitutos y las marcas invisibles de esa tabla, que es más amplia que la de
   `sl_cli.visible_escapes`): sale la forma visible `&lt;U+XXXX&gt;`.
2. `&`, `<`, `>`, `"`, `'`, la comilla invertida y `=`: su referencia numérica.
3. Cualquier otro carácter fuera de ASCII imprimible (0x20 a 0x7E): `&#xHHHH;` (E2 = a).
4. El resto, tal cual.

Reglas de colocación:

- Los datos sólo van en contenido de texto de un elemento. NINGÚN dato va en un atributo, en un comentario, en `<title>` ni en
  el marcador. Todos los valores de atributo son constantes del módulo.
- Todo texto de terceros va dentro de `<bdi>` (aísla la dirección; los caracteres de control bidi ya salieron visibles).
- Antes de escapar se recorta a `CAP_TEXT` puntos de código y se añade el texto fijo de recorte.
- Los valores de enumeraciones (`state_status`, `prd`, `prd_approval`, `board`, `cards_status`, `label`, `state`) NUNCA se
  imprimen: se traducen por una tabla cerrada de `TEXTS`; un valor fuera de la tabla es forma inesperada (página de fallo
  interno).
- Los números se aceptan sólo con `type(x) is int`; `bool`, `float` u otro tipo en un campo numérico es forma inesperada.
- Sin Markdown, sin enlaces automáticos: la página no tiene ningún `href` ni `src`.

### 3.4 Estructura de la página

Cabecera fija: `PAGE_PREFIX`, `<html lang="es">`, `<meta charset="utf-8">`, `<meta http-equiv="Content-Security-Policy"
content=PAGE_CSP>` (segundo elemento de `<head>`, antes de todo lo demás), `<meta name="referrer" content="no-referrer">`,
`<title>` fijo («Dashboard de SyncLayer»). Sin `<meta http-equiv="refresh">`: la página no se recarga sola.

Etiquetas permitidas (`ALLOWED_TAGS`, lista cerrada): `html`, `head`, `meta`, `title`, `body`, `main`, `section`, `h1`, `h2`,
`h3`, `p`, `ul`, `li`, `table`, `caption`, `thead`, `tbody`, `tr`, `th`, `td`, `strong`, `bdi`. Atributos permitidos: `lang`
(en `html`), `charset`, `http-equiv`, `name` y `content` (en `meta`), `id` (en `section`, sólo valores de `SECTION_IDS`) y
`scope` (en `th`). Nada más.

Cuerpo, en este orden (cada bloque es un `<section id=...>` con su `<h2>`):

| Sección | Contenido |
|---|---|
| (encabezado) | `<h1>` fijo; «Generado: AAAA-MM-DD HH:MM:SS UTC» desde `generated`; texto fijo: la página no se actualiza sola y puede estar desfasada; los datos salen de `docs/product` del repositorio, no están verificados y los títulos son texto de terceros |
| `avisos` | Estado del producto (ver 3.5); línea del tablero (`configurado` o `sin configurar`); estado del PRD y de su aprobación; estado de la carpeta de tarjetas; recuentos de `counts` (admitidas, por estado, canceladas, nuevas, con problemas, archivos de tarjeta); lista de `problems` hasta `CAP_PROBLEMS` más «y N mas» |
| `sprint` | Con sprint abierto: número, tokens gastados y presupuesto, SIEMPRE con `tokens_note` (`MSG_TOKENS_STALE`), puntos comprometidos y terminados, días usados y tope, tope vencido, rama de integración fijada o no, total de tarjetas y las tres columnas. Sin sprint abierto: `counts.sprint_message` (`MSG_NO_SPRINT`) |
| `en-curso` | Tarjetas `doing` |
| `hecho` | Tarjetas terminadas; los últimos `CAP_SPRINTS` sprints cerrados (número, inicio, cierre, puntos, presupuesto, tokens medidos, registro); las últimas `CAP_RELEASES` releases (versión, fecha, hasta `CAP_RELEASE_KEYS` claves) |
| `por-hacer` | Siguiente tarjeta (ver 3.5), `todo`, backlog y nuevas sin admitir (marcadas «nueva, sin admitir») |
| `planificado` | Sprint en planificación (número, tarjetas, puntos estimados, total) o texto fijo «no hay sprint en planificacion» |

Cada tarjeta es una fila con clave, título (en `<bdi>`), estado, puntos, estimación, prioridad y «con problemas» si `blocked`.
Toda lista de tarjetas se corta en `CAP_CARDS` con «y N mas».

### 3.5 Qué significa cada valor (condiciones de la sección 11 de c18)

- `valid` falso (`absent`, `invalid`, `internal`): en `avisos`, «Estado del producto: INVALIDO» (o «ausente» o «fallo
  interno») y `message` tal cual llega, escapado. Con E7 = a, las secciones `sprint`, `en-curso`, `hecho`, `por-hacer` y
  `planificado` siguen con su título y llevan sólo el texto fijo «no disponible: el estado no se pudo validar»; ninguna cifra
  ni tabla. Con `internal` tampoco se muestran `counts`, `prd` ni `board` (no son fiables).
- `valid` verdadero NO se presenta como «todo correcto»: el rótulo dice «leido y con forma valida» y, al lado, los avisos que
  correspondan: `prd` distinto de `ok`; `prd_approval` `draft`, `changed` o `None` («sin dato»); `counts.cards_status` distinto
  de `ok`; `counts.problems` mayor que 0; rama de integración sin fijar.
- `next`: con `blocked` verdadero nunca se rotula «la siguiente»; sale «detenida» con su clave y, si la rama de integración no
  está fijada, el aviso fijo. `next` `None` sólo se muestra como «sin tarjetas listas» con `cards_status` `ok` y la rama
  fijada; en otro caso, «no se pudo determinar».
- `measured` falso: «sin medir», nunca «0».
- `record`: «hay una entrada con ese nombre» o «sin registro»; no se afirma que el registro sea válido.
- Valores `None`, cada uno con su texto fijo de `TEXTS`: `points` («sin puntos»), `days_used` y `cap_expired` («no se pudo
  calcular»), `cap_days` («sin tope»), `budget_tokens` («sin presupuesto»), `measured_tokens` de un sprint cerrado («sin
  medir»), `title` de `next` («sin archivo valido»), `started` y `closed` («sin dato»).
- `generated`: se muestra en UTC y con la palabra «UTC»; si no tiene la forma `AAAA-MM-DDTHH:MM:SSZ` es forma inesperada.

### 3.6 Encaje con c20

c20 hará, y c19 NO: `data = _dash_collect(root)`; `body = sl_dashpage.render(data)`; comprobar `_gitignore_state(root) ==
"exacto"` y que el destino no existe o empieza por `sl_dashpage.PAGE_PREFIX` (patrón de `_release_notes_target_ok`); una sola
llamada a `ui_config.write_data_file(folder, sl_dashpage.PAGE_FILE, body, check)`. Con E1 = c es UN archivo y UNA escritura,
igual que `release notes`. `render` nunca lanza (E4 = a), así que con `product.json` ausente o inválido c20 escribe la página
de estado inválido y sale 0 (NFR-09). c20 añade el import en el bloque de carga de `sl_cli` y `sl_dashpage.py` a las dos
listas de `MainRobustness`.

### 3.7 Efectos

- Datos, esquema, interfaz pública, archivos gestionados: ninguno.
- Rendimiento: lineal en el tamaño del diccionario; los topes acotan la página: peor caso medido con títulos de 300 caracteres y todas las listas sobre su tope, unos 3,45 MB con caracteres ocultos (cada uno sale como 15 bytes), 2,1 MB con emoji y 0,4 MB con ASCII; los enteros mostrados se topan en 10^15 (`demasiado grande`).
- Seguridad: la página muestra texto de terceros y se abre como archivo local, sin cabeceras HTTP. La defensa es el
  escapado y la ausencia total de scripts, enlaces y recursos; la CSP en `<meta>` es defensa en profundidad.

## 4. Decisiones del propietario (detalle)

**E1. Estilo.**
- (c) Sin CSS, recomendada. Cumple la tarjeta sin interpretación; un solo archivo y una sola escritura en c20 (la tarjeta c20
  habla de «la única ruta que escribe» y de un «destino propio con marcador», en singular); CSP `default-src 'none'` completa;
  la página no tiene ningún `href` ni `src`, y la prueba estática puede exigirlo. Coste: aspecto del navegador por defecto
  (títulos, tablas y listas legibles, sin diseño). Añadir (a) después es aditivo: una etiqueta y un archivo, sin cambiar los
  datos ni la estructura.
- (a) Segundo archivo `dashboard.css` junto a la página, enlazado con ruta relativa. No es un recurso externo en el sentido de
  la UI local (que ya sirve `app.css` con `style-src 'self'`), pero: c20 escribe dos archivos con dos marcadores y dos
  comprobaciones de destino, sin atomicidad entre ellos; la CSP baja a `style-src 'self'`, y qué significa `'self'` en una
  página abierta como archivo local no está verificado; la página gana un `href`; c19 suma una tarea y `FORBIDDEN_CSS`.
- (b) `<style>` en línea con hash en la CSP: contradice el texto de la tarjeta y su criterio 2. No recomendada.
- (d) URL `data:`: es un estilo en línea con otro nombre, obliga a `style-src data:` y la lista `FORBIDDEN` vigente la
  prohíbe. No recomendada.

**E2. Codificación.** (a) ASCII con referencias numéricas: no depende de que el navegador detecte la codificación de un archivo
local, deja la página entera comprobable byte a byte (ningún byte fuera de LF y de 0x20 a 0x7E) y hace imposible un carácter
oculto literal. Coste: páginas más grandes con títulos no latinos. (b) UTF-8: más compacto, pero los caracteres ocultos que la
tabla no conozca llegarían literales.

**E3. Marcador.** (a) tipo de documento primero y marcador en la línea 2: evita depender de cómo trata un navegador un
comentario antes del tipo de documento (V6 de c18, sin verificar); c20 compara un prefijo fijo más largo. (b) marcador en la
línea 1: igual que `release-notes.md`, pero deja esa duda abierta.

**E4. Forma inesperada.** (a) página fija de fallo interno: c20 no puede fallar por la página (NFR-09) y no hay eco. Coste: un
error de programación de `render` queda oculto tras esa página; lo cubren las pruebas. (b) lanzar: más visible, pero c20
tendría que capturar y fabricar su propia página.

**E5. Idioma.** (a) sin acentos: coherente con `sl_dash.MESSAGES`, `MSG_NO_SPRINT`, `MSG_TOKENS_STALE` y los textos de
problemas de `sl_cli`, que llegan sin acentos y se muestran tal cual. (b) con acentos en los rótulos propios: mejor lectura,
pero la página mezclaría las dos formas.

**E6. Topes.** Los de la sección 11 de c18 (200 problemas, últimas N) con N = 10 y 100 tarjetas por lista. El propietario puede
dar otros números; son constantes.

**E7. Estado inválido.** (a) conserva los cuatro títulos con «no disponible»: el criterio 3 pide los cuatro grupos y el mensaje
fijo «en lugar de las cifras». (b) sólo el mensaje: más corto, pero la página cambia de forma y el criterio queda a
interpretación.

**E8. Nombre del archivo.** (a) constante en c19 para que c20 no toque el módulo puro. (b) lo fija c20.

## 5. Tareas

Un solo agente que escribe a la vez; orden T1, T2, T3, (T4 en paralelo con T5), T6, T7. Regla común: cada tarea empieza por
sus pruebas en rojo; nunca la suite completa ni `tests.test_sl_cli` entero; sólo los comandos listados, uno a uno y en serie.
Tras T1, T2 y T3 revisa `salomon` la tarea; `hector` revisa T1 y T2 juntas en T5 (y de nuevo si T3 cambia el módulo).

### Fase 1: módulo puro

**T1. `escape`, constantes y registro de archivos.**
- Objetivo: el escapado de 3.3 y el esqueleto del módulo.
- Archivos: crear `tools/sl_dashpage.py` y `tests/test_sl_dashpage.py` (ASCII; los caracteres hostiles se escriben como
  escapes `\uXXXX`, nunca literales; sin nombres de agente; la palabra del formato vectorial de imagen se arma por
  concatenación, sin el literal con punto que vigila `tests/test_rename.py`). Modificar `tests/test_rename.py`
  (`PARAMETRIZED` suma `test_sl_dashpage.py`) y `tests/test_ui_static.py` (`NoHiddenChars` suma `tools/sl_dashpage.py` y
  `tests/test_sl_dashpage.py`).
- Pruebas primero (clases):
  - `Escape`: cada carácter de 3.3 punto 2 sale como referencia; todo el rango C0, DEL, C1, U+202A a U+202E, U+2066 a U+2069,
    U+200B a U+200F, U+061C, U+FEFF, U+2028, U+2029, U+00AD, un sustituto suelto, uno de uso privado, `\n`, `\t` y `\r` salen
    como `&lt;U+XXXX&gt;`; no ASCII sale como `&#x...;`; la salida es siempre ASCII imprimible; `html.unescape(escape(t))`
    es igual a `t` con los ocultos en forma visible (ida y vuelta); un texto ya escapado (`&lt;`) no se desescapa; para todo
    carácter `c` del plano básico, `escape(c)` no contiene ningún carácter de la lista prohibida.
  - `EscapeTable`: `escape` marca como oculto todo lo que `sl_cli.visible_escapes` marca y todo lo que
    `sl_product.has_hidden_chars` marca (corpus: los rangos de arriba más las marcas invisibles de las dos tablas).
  - `Static`: verificador AST con mutantes EJECUTADOS, patrón de `dash_problems` de `tests/test_sl_dash.py`: importaciones
    sólo `sl_dash` y `sl_product`, sin alias ni `from`; atributos de la lista cerrada de 3.1; nombres prohibidos (`open`,
    `exec`, `eval`, `compile`, `__import__`, `getattr`, `setattr`, `globals`, `locals`, `vars`, los marcos `gi_frame` y
    `f_builtins` y demás); texto prohibido (`sl_trello`, `environ`, `getenv`, `subprocess`, `socket`). Mutantes: `import
    subprocess`, `import os`, `import socket`, `import html`, `import sl_cli`, `import ui_config`, `from os import path`,
    alias, `sl_product.read_area_file`, `sl_dash.build`, `open(...)`; cada uno debe fallar por su motivo. Además: el módulo
    es ASCII, sin CR ni NUL; `tools/sl_dash.py` no nombra `sl_dashpage` y `tools/sl_cli.py` tampoco (c19 no los toca).
- Verificación: `python -B -m unittest tests.test_sl_dashpage`, `python -B -m unittest tests.test_rename`,
  `python -B -m unittest tests.test_ui_static.NoHiddenChars`.
- Aceptación: los tres OK; cada mutante falla por el motivo esperado.
- Dependencias: E2. **Seguridad: sí** (escapado de texto de terceros).

**T2. `render`: página completa, escapado en todas las posiciones, sin controles.**
- Objetivo: 3.2, 3.4 y 3.5 con estado válido; criterios 1, 2 y 4.
- Archivos: `tools/sl_dashpage.py`, `tests/test_sl_dashpage.py`.
- Ayudantes de prueba (en el archivo de pruebas): `parse(page)` con `html.parser.HTMLParser` de la biblioteca estándar,
  que devuelve la secuencia de (etiqueta, atributos) y los nodos de texto ya decodificados; `corpus()` con diccionarios
  construidos con `sl_dash.build` (sprint abierto con todas las columnas, sprints cerrados y releases; sprint en
  planificación; sin sprint; `absent`; `invalid`; `internal`); `seed(data, payload)` que reemplaza CADA hoja de texto libre
  del diccionario (todos los `title`, cada texto de `problems`, `message`, `version`, `date`, `started`, `closed`) por una
  carga hostil distinta por hoja.
- Pruebas primero (clases):
  - `Hostile` (criterio 1): una tarjeta de prueba con el título `<script>alert(1)</script>`, comilla doble seguida de
    `><img src=x onerror=...>`, `</title>`, `</bdi>`, `<!--`, `-->`, `&lt;`, `&#x3c;`, `javascript:`, comilla simple con
    `onmouseover=`, NUL, ESC, U+202E, U+2066, U+200B, U+FEFF y U+2028. Aserciones: (i) la secuencia de etiquetas y atributos
    de la página con el título hostil es IDÉNTICA a la de la misma entrada con un título inocuo de control; (ii) el nodo de
    texto decodificado es el título con los ocultos en forma `<U+XXXX>`; (iii) ningún byte de la página queda fuera de LF y
    de 0x20 a 0x7E; (iv) el título está dentro de un `bdi`. Lo mismo con `seed` sobre todo el corpus: toda hoja de texto
    aparece sólo como texto.
  - `HostileMutants`: copias del módulo con el texto mutado y EJECUTADAS: `escape` sin `&`, sin `<`, sin comillas, sin la
    rama de ocultos, un sitio que escribe el título sin `escape`, un título fuera de `bdi`, un dato colocado en un atributo.
    Cada mutante debe hacer fallar `Hostile` por una aserción concreta.
  - `StaticPage` (criterio 2): sobre CADA página del corpus (también las sembradas): conjunto de etiquetas contenido en
    `ALLOWED_TAGS`; atributos sólo los de 3.4 y con valores constantes; ninguna etiqueta `script`, `style`, `link`, `base`,
    `iframe`, `object`, `embed`, `img`, ni la vectorial ni `math`; ningún atributo `style` ni que empiece por `on`; ningún
    `href`, `src`, `srcset`, `action`, `formaction`, `background`, `poster`, `data`; el texto crudo no contiene `://`,
    `url(`, `@import`, `javascript:`, `data:` ni `//` tras comilla o `=`; `forbidden_hits` de `tests/test_ui_static.py`
    aplicado a la página da vacío salvo la lista cerrada de entradas que no aplican a HTML sin scripts (se enumeran en la
    prueba, con motivo); la CSP es exactamente `PAGE_CSP`, va en un `meta` y precede a cualquier otro elemento de `head`
    salvo el de `charset`; no hay `meta` de recarga. Control de mutación: páginas con una etiqueta `script`, un `style=`,
    un `onclick=`, un `href` con esquema y un `link` plantados deben detectarse, cada una por su regla.
  - `NoControls` (criterio 4): sobre cada página del corpus: ninguna etiqueta `form`, `input`, `button`, `select`,
    `textarea`, `option`, `label`, `a`, `area`, `details`, `summary`, `dialog`, `menu`, `fieldset`, `output`; ningún
    atributo `contenteditable`, `tabindex`, `draggable`, `accesskey`, `role`, `method`, `type`. Control de mutación: una
    página con cada una de esas etiquetas plantada se detecta. Además, por texto del módulo: `sl_dashpage.py` no contiene
    las cadenas `<form`, `<input`, `<button`, `<a ` ni `href`.
  - `Deterministic`: dos llamadas dan los mismos bytes; un diccionario con las claves insertadas en otro orden da los mismos
    bytes; en dos subprocesos con `PYTHONHASHSEED` distinto el SHA-256 coincide; `render` no modifica su argumento (copia
    profunda antes y después); empieza por `PAGE_PREFIX` y termina en LF.
  - `Purity`: subproceso `python -I -B` con `sys.addaudithook` armado tras importar (patrón `AUDIT_SCRIPT` de
    `tests/test_sl_dash.py`): `render` sobre todo el corpus no produce ningún evento de `open`, `os.`, `socket.`, `urllib.`,
    `http.client.`, `subprocess.`, `shutil.`, `ctypes.` ni `import`; controles positivos con mutantes que abren un archivo,
    un socket y un proceso.
- Verificación: `python -B -m unittest tests.test_sl_dashpage`.
- Aceptación: OK; cada mutante falla por el motivo esperado; la página del corpus más grande respeta el tamaño acotado.
- Dependencias: T1; E1, E3, E5. **Seguridad: sí.**

**T3. Contenido: cuatro grupos, sprint, estado inválido, valores vacíos, topes y punta a punta.**
- Objetivo: 3.5 completa; criterio 3.
- Archivos: `tools/sl_dashpage.py`, `tests/test_sl_dashpage.py`.
- Pruebas primero (clases):
  - `Groups` (criterio 3): las seis secciones de `SECTION_IDS` existen, una vez cada una y en orden, en TODAS las páginas
    del corpus; con sprint abierto, la sección `sprint` trae tokens, presupuesto, puntos, días, tope y las tres columnas con
    los valores del diccionario, y siempre `MSG_TOKENS_STALE`; sin sprint abierto trae `MSG_NO_SPRINT` y las demás secciones
    siguen con sus tarjetas; la línea del tablero dice configurado o sin configurar.
  - `Invalid` (criterio 3): con `absent`, `invalid` e `internal`: el texto de `sl_dash.MESSAGES[...]` aparece exacto; el
    estado se rotula inválido; las cinco secciones de datos llevan sólo el texto fijo de no disponible, sin tablas ni
    listas; con `internal` no salen `counts`, `prd` ni `board`.
  - `EndToEnd` (criterios 1 y 3, con `sl_cli._dash_collect` real sobre un proyecto temporal, bases de
    `tests/test_sl_dash_data.py`): (i) una tarjeta real cuyo título lleva `<b>` y `&` sale escapada; (ii) con un
    `product.json` válido que lleva cifras marcadoras (presupuesto y títulos únicos) y luego roto, la página no contiene
    ninguna de esas cifras ni títulos y sí el mensaje fijo; (iii) las cifras del sprint de la página coinciden con las del
    diccionario.
  - `Meaning`: `valid` verdadero con PRD en `draft`, con `cards_status` `unreadable` y con problemas muestra cada aviso y
    nunca un rótulo de «todo correcto»; `measured` falso muestra «sin medir» y no «0»; `next` bloqueada no se rotula como
    la siguiente; `next` `None` sólo es «sin tarjetas listas» con tarjetas legibles y rama fijada; cada `None` de 3.5 da su
    texto fijo; `record` no afirma validez; la hora lleva «UTC».
  - `Caps`: con más elementos que cada tope sale exactamente el tope y «y N mas» con N correcto (problemas, tarjetas por
    lista, sprints, releases, claves por release); se muestran los ÚLTIMOS sprints y releases; un título más largo que
    `CAP_TEXT` se recorta antes de escapar.
  - `BadShape` (E4): `None`, lista, diccionario vacío, clave de más, clave de menos, enumeración desconocida (con carga
    hostil), `bool` o `float` en un campo numérico, `generated` mal formado, anidamiento profundo: `render` no lanza,
    devuelve la página de fallo interno y ésta no contiene ningún fragmento de la entrada (marcador).
  - `Catalog`: todo texto fijo de `TEXTS` es ASCII, sin marcado, sin imperativos de órdenes de git y sin promesas
    (`PROMISE_PATTERNS` de `tests/test_levels.py`); las tablas de enumeraciones cubren exactamente `STATE_STATUSES`,
    `PRD_STATUSES`, `APPROVAL_STATUSES`, `CARDS_STATUSES`, `BOARD_STATUSES` y `NEXT_LABELS` de `sl_dash`.
- Verificación: `python -B -m unittest tests.test_sl_dashpage`, `python -B -m unittest tests.test_sl_dash`,
  `python -B -m unittest tests.test_sl_dash_data`, `python -B -m unittest tests.test_rename`,
  `python -B -m unittest tests.test_ui_static` (criterio 5, el módulo entero),
  `python -B tools/build_manifest.py --check`, `python -B tools/build_commands.py --check`.
- Aceptación: todos OK y los dos `--check` con 0; `git diff --name-only` contra la rama de integración no lista nada bajo
  `docs/product`, `synclayer/`, `skills/`, `rules/` ni `tools/sl_cli.py`, `tools/sl_dash.py`, `tools/sl_product.py`.
- Dependencias: T2; E4, E6, E7. **Seguridad: sí.**

### Fase 2: revisiones, documentación y cierre

**T4. Revisión de código (`salomon`) de T1 a T3.** Sólo lectura; corre `tests.test_sl_dashpage`. Mira: que las pruebas de
los criterios 2 y 4 fallen de verdad ante los mutantes, que la interfaz de 3.6 sirva a c20 sin tocar el módulo y que no se
duplicó ningún cálculo de `sl_dash`. Aceptación: sin Critical ni Important abiertos. En paralelo con T5.

**T5. Revisión de seguridad (`hector`), obligatoria.** No ejecuta nada. Puntos en la sección 10. Aceptación: sin Critical,
High ni Medium abiertos; los Low se corrigen o se documentan en T6. Si `sindri` cambia `sl_dashpage.py` tras la revisión,
`hector` vuelve a revisar ese diff.

**T6. Documentación (`shakespeare`).**
- Archivos: `CLAUDE.md` (bullet «Sprint s2, tarjeta c19» en «Comportamientos no obvios»: módulo, interfaz, reglas de
  escapado, decisiones E1 a E8, límites y lo no verificado; que no hay comando ni escritura hasta c20), `HISTORY.md`
  (`[Sin publicar]`), `README.md` («Estructura» y «Pruebas»: `tools/sl_dashpage.py` y `tests/test_sl_dashpage.py`; la
  línea de `sl_dash.py` deja de decir «todavía sin página»; el Dashboard de usuario se documenta en c20). `docs/agentes.md`,
  `rules/agentes.md`, `PLAN.md` y el avance del README NO cambian (trabajo de sprint).
- Verificación, uno a uno: `python -B -m unittest tests.test_phase8_readme`, `tests.test_phase10_docs`,
  `tests.test_phase13a_docs`, `tests.test_phase13b_docs`, `tests.test_c05_docs`, `tests.test_phase6_docs`,
  `tests.test_levels`, `tests.test_sl_dash_data` (su prueba `PlanFile` lee el plan de c18) y
  `python -B tools/build_manifest.py --check`.
- Aceptación: todas OK; ninguna promesa ni porcentaje; nada dicho como verificado en un navegador real.
- Dependencias: T4 y T5 cerrados.

**T7. Revisión final (`salomon`) y cierre.** Diff completo de la rama contra la de integración; comprueba que no toca
`docs/product`. Corre, uno a uno, los comandos de T3 y T6. Aceptación: sin Critical ni Important; los cinco criterios con
evidencia (comando y salida). El plan se commitea en la rama junto con el código (lo hace el usuario); el merge y `move
done` van por `/sl-sprint next` (sesión principal).

## 6. Mapa de criterios de la tarjeta

| Criterio | Tarea | Prueba |
|---|---|---|
| 1. Título con HTML, control y bidi sale escapado | T1, T2, T3 | `tests.test_sl_dashpage.Escape`, `Hostile`, `HostileMutants`, `EndToEnd` |
| 2. Sin scripts ni estilos en línea, eventos ni URLs externas; sin módulos de procesos | T1, T2 | `tests.test_sl_dashpage.StaticPage`, `Static`, `Purity` |
| 3. Cuatro grupos, sprint en curso y mensaje fijo con estado inválido | T3 | `tests.test_sl_dashpage.Groups`, `Invalid`, `EndToEnd` |
| 4. Sin formularios ni controles | T2 | `tests.test_sl_dashpage.NoControls` |
| 5. `tests.test_ui_static` pasa | T1, T3 | `python -B -m unittest tests.test_ui_static` (con `NoHiddenChars` ampliada) |

## 7. Riesgos

| Riesgo | Mitigación |
|---|---|
| Un sitio de la página escribe un dato sin `escape` | Una sola función de salida de datos; `seed` siembra todas las hojas; igualdad de estructura con el control; mutantes ejecutados; `hector` |
| Un dato acaba en un atributo o en un comentario | Regla 3.3 (atributos sólo constantes); `StaticPage` compara los valores de atributo con constantes; mutante |
| La tabla de ocultos no cubre un carácter invisible | Se usa la tabla más amplia (`sl_product.has_hidden_chars`) y la salida es ASCII: lo no cubierto sale como referencia numérica, nunca literal; límite declarado |
| Las pruebas de los criterios 2 y 4 pasan en vacío | Lista blanca de etiquetas y atributos (no lista negra) más controles de mutación con páginas plantadas |
| La página de fallo interno (E4) oculta un error de `render` | `BadShape` exige que el corpus válido NUNCA dé esa página; `salomon` lo mira en T4 |
| `valid` se muestra como «todo bien» | 3.5 y la clase `Meaning` |
| El literal vigilado por `tests/test_rename.py` o un carácter oculto literal entra en el archivo de pruebas | Escapes `\uXXXX` y concatenación; `tests.test_rename` y `NoHiddenChars` en T1 |
| `tests.test_ui_static` entero falla por algo ajeno o tarda | Se corre a solas y en serie; si falla una prueba ajena a c19 se reporta, no se relaja |
| c20 necesita algo que la interfaz no da | 3.6 fija `render`, `PAGE_PREFIX` y `PAGE_FILE`; T4 lo revisa contra la tarjeta c20 |
| Una rama `card/` toca `docs/product` | Las pruebas escriben sólo en carpetas temporales; T7 comprueba el diff |

## 8. Preguntas abiertas

- P1. E1 a E8 (sección 0) antes de T1. Si E1 = a, el plan suma una tarea (hoja fija `render_css()`, `FORBIDDEN_CSS`,
  atributo `class`, `link` en la lista blanca) y c20 escribe dos archivos.
- P2. ¿La página debe decir cómo refrescarla (nombrar la orden)? La orden no existe hasta c20; propuesto: c19 no la nombra y
  c20 añade ese texto fijo.
- P3. ¿Se quiere mostrar la sección Review de los registros de sprint? D6 de c18 la dejó fuera; propuesto: no.

## 9. Sin verificar (no se documenta como probado)

- V1. La página en un navegador real: aspecto sin CSS, efecto de la CSP en `<meta>` sobre un archivo local, `<bdi>` con
  títulos de derecha a izquierda, y lectura con lector de pantalla.
- V2. Que el analizador de `html.parser` de las pruebas y el de un navegador coincidan en todos los casos hostiles: la lista
  blanca y la salida ASCII reducen la diferencia, no la prueban.
- V3. Que `has_hidden_chars` cubra todo punto de código invisible (depende de la versión de Unicode del intérprete).
- V4. Cuánto tarda `tests.test_ui_static` entero en esta máquina y que hoy pase completo: no se ejecutó nada para este plan.
- V5. Que ninguna prueba de documentación exija listar cada archivo de `tools/` (T6 lo comprueba).
- V6. Los nombres exactos de las bases de `tests/test_sl_dash_data.py` que reutilizará `EndToEnd` (`Base`, `CARDS`,
  `ENTRIES`): se leyeron sólo sus cabeceras.
- V7. Con E1 = a: el significado de `style-src 'self'` en un archivo local.
- V8. Claude Code real (G1), la rama POSIX, PowerShell 7 y la suite completa.

## 11. Estado y notas de cierre (T6, 2026-12-24)

Estado: módulo, pruebas y revisiones hechos; documentación escrita; sin commitear. Cambió lo previsto en 3.1 y 5: se agregó
`sl_product.lookalike_indexes` (marcas combinantes apilables y espacios Zs que imitan vacío; `has_hidden_chars` no cambia),
por hallazgos de `hector`.

- Hecho: `tools/sl_dashpage.py` (`render`, `escape`, `PAGE_FILE`, `PAGE_PREFIX`), `tests/test_sl_dashpage.py` (119),
  `C19Lookalikes` en `tests/test_sl_product.py`, CRLF normalizado en `tests/test_sl_dash.py`, registros en `PARAMETRIZED` y
  `NoHiddenChars`. Peor caso medido: unos 3,4 MB (títulos de caracteres ocultos), 2,1 MB con emoji, 0,36 MB con ASCII.
- Revisión: `salomon` aprobado con observaciones (Minor cerrados); `hector` sin Critical, High ni Medium (Low L1 a L3 y marca
  en el índice 0 cerrados; Mc, blancos no Zs e imports transitivos documentados). La última corrección (marca en el índice
  0) `hector` la revisó sólo hasta el diseño, no el parche.
- Verificado por módulo: `test_sl_dashpage` 119, `test_sl_dash` 80, `test_sl_dash_data` 57, `test_sl_product` 222 (4 saltadas),
  `test_sl_board` 34, `test_rename` 58, `test_ui_static` entero 85, `ModuleContract` 16 y `MainRobustness` 6 de `test_sl_cli`;
  `build_manifest --check` 0. Sin suite completa.
- Límites que quedan (sin verificar): Mc y blancos no Zs (p. ej. U+1D159) no se marcan; textos legítimos con Mc, dos marcas
  seguidas o vietnamita descompuesto salen como `<U+XXXX>`; ninguna tabla cubre todo punto de código invisible; V1 y V2 de la
  sección 9 siguen abiertas (navegador real, CSP en `<meta>` desde `file://`, `<bdi>`).
- Para c20: escribir sólo los bytes de `render` con `write_data_file`, `.gitignore` `exacto`, comparar `PAGE_PREFIX` antes de
  reemplazar; revisión de `hector` propia. P2 (nombrar la orden de refresco) queda para c20.

## 10. Revisión de seguridad programada (T5, `hector`)

Obligatoria: la página muestra texto de terceros. Puntos a mirar:

1. `escape`: orden de las ramas, que no haya doble escapado ni desescapado, sustitutos sueltos, caracteres fuera del plano
   básico, y que el recorte ocurra antes de escapar (no corta una referencia a la mitad).
2. Que ningún dato llegue a un atributo, a `<title>`, a un comentario ni al marcador; que las enumeraciones nunca se
   impriman.
3. Lista blanca de etiquetas y atributos; ausencia de `href`, `src`, recarga automática y controles.
4. CSP en `<meta>`: qué cubre y qué no (no es una cabecera; `frame-ancestors` y `sandbox` no valen ahí).
5. Página de fallo interno: sin eco de la entrada ni de la excepción.
6. Lo que la página afirma: `valid`, `record`, `next`, «sin medir», hora en UTC y aviso de datos sin verificar (sección 11
   de c18).
7. Tamaño acotado de la salida con entradas grandes.
8. Condiciones que deja para c20: escribir sólo los bytes de `render`, comparar `PAGE_PREFIX` antes de reemplazar,
   `.gitignore` `exacto`, ningún contenido en una URL ni en una línea de comandos, sin regeneración en bucle.

c20 lleva su propia revisión de seguridad (escritura de un archivo).
