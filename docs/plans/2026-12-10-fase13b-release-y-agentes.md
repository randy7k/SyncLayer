# Plan: Fase 13B, release, versiones, publicación y agentes (flujo del producto, parte 2)

Fecha: 2026-12-10. Enmiendas 1 y 2: 2026-12-15 (respuestas del propietario a PE, PG, PJ, PK y PM y
estado real tras cerrar la 13A; registro en «Enmiendas», al final de esta cabecera). Estado: **plan
aprobado por el propietario el 2026-12-15; no hay código todavía.**

**Depende de la Fase 13A** ([`2026-12-10-fase13-prd-y-flujo-del-producto.md`](2026-12-10-fase13-prd-y-flujo-del-producto.md)):
**cumplido**. La 13A está cerrada (18 de 18, suite completa verde por módulos y en serie: 4082 pruebas OK
en 44 módulos) y fusionada en `main` (fast-forward local, `aa03886`, sin push). Usa de la 13A:
`tools/sl_product.py` (esquema de `product.json` con `version`, `releases` y `release` por tarjeta ya
reservados y validados; `validate_state`; `next_state`; `write_area_file`; `valid_integration_branch`),
las órdenes `prd`, `backlog` y `sprint`, las skills híbridas, la lista cerrada `GIT_LINES` y el
verificador `git_problems` de `tools/build_commands.py` y las pruebas de punta a punta. Rama propuesta:
`feat/producto-release`, creada desde `main` (`aa03886` o posterior).

Decisiones: comparte la serie D1 a D28 con la 13A (texto completo en la sección 6.1 de ese plan). Las
que gobiernan esta fase se repiten en 6.1. La numeración es propia de la Fase 13.

Fuentes: el plan de la 13A, `CLAUDE.md`, `HISTORY.md` (título `## [Sin publicar]` en la línea 3),
`tools/sl_product.py` (`CONFIG_KEYS`, `validate_state` con claves de `config` exactas, `VERSION_RE`,
`_ACTIONS` sin acción de release, `initial_state`, `serialize_state` con `sort_keys`), `tools/sl_cli.py`
(`_gitignore_state(folder)`, `GITIGNORE_BODY`, `_digest`, `COMMANDS` con diez subcomandos),
`tools/build_commands.py` (`HYBRID_COMMANDS`, `GIT_LINES` de 22 líneas, `git_problems`),
`synclayer/launcher.py` (`SUBCOMMANDS` con diez, `MAX_ARGS = 5`, `_VALUE_RE = [a-z0-9_/-]{1,64}`: no
admite puntos), `tests/managed_ref.py` (35 gestionados, árbol de 37, 22 skills, `SKILL_VERBS` con once),
`agents/shakespeare.md`, `rules/agentes.md`, `docs/verificacion-en-real.md`. Lo marcado **[V]** lo
comprueba el propietario en Claude Code real.

### Enmiendas

| Fecha | Qué cambia |
|---|---|
| 2026-12-15 (enmienda 1) | PE = (b): remoto **configurable** en `product.json` (`config.remote`, por defecto `origin`), con tarea nueva T1 para el esquema y la orden `release remote`; PG = (a), PJ = (a) y PK = (a) confirmadas; supuestos 1 a 4 y 6 resueltos; la 13A cerrada y en `main`; rama desde `main`; `GIT_LINES` (22) no se toca y la release usa una lista propia `RELEASE_LINES`; marcadores `<remoto>` y `<X.Y.Z>`; pregunta nueva PM (GitHub Release con varios remotos); la forma `plan` de `/sl-sprint` sale de V8 (no existe: decisión de la 13A, T13); 12 unidades (antes 11) y aritmética rehecha con 14 fases |
| 2026-12-15 (enmienda 2) | PM = (b): el GitHub Release **se ofrece también con varios remotos**, en su pregunta separada («No crear» primero), que muestra el remoto del push y lleva el aviso fijo de que `gh` puede elegir otro repositorio; supuesto 10 resuelto; 3.1, 3.4, 3.5, 3.8, B6, B7, T6, T10, V8, riesgos y 6.1 al día. **Plan aprobado por el propietario.** Sin cambio de unidades (12) |

## 1. Objetivo

Cerrar el flujo del producto con **releases** y dejar los agentes, el catálogo y la documentación al día:

1. `/sl-release` (y `/synclayer-release`): versión SemVer, notas en `HISTORY.md` escritas por
   `shakespeare`, commit de las notas y etiqueta local `vX.Y.Z`, y, cada uno con su propia
   confirmación, `git push` al remoto configurado y GitHub Release (D22).
2. `sl_cli release` (estado, `init`, `cut`, `notes`, `remote`, y la forma de sólo lectura `guard`) sin ejecutar git (D24).
3. Remoto de publicación configurable en `product.json` (`config.remote`, PE = b).
4. `agents/shakespeare.md` ampliado para las notas de release (D4, D25).
5. La pregunta de release al cerrar un sprint (D16).
6. Reglas, guía, catálogo de doce comandos, documentación y la guía de verificación en real V8 de las
   dos fases.

### Fuera de alcance

- Todo lo de la 13A (ya hecho), salvo la extensión del esquema de T1.
- La etiqueta **v1.0.0 de SyncLayer**: la hace el propietario a mano (D19), fuera del conteo (3.9).
- Prerelease (`-rc.1`) y metadatos de build; borrar o mover etiquetas; publicar en otro servicio que no
  sea GitHub; `gh` con `--repo` o con otro host.
- Elegir o fijar el repositorio que usa `gh` (`gh repo set-default`, `--repo`): con varios remotos
  decide `gh` y se avisa (PM = b).
- Leer, imprimir o validar la **URL** de un remoto (sólo se usa el nombre); añadir, renombrar o quitar
  remotos (`git remote add`, `set-url`, `rename`, `remove`): lo hace el usuario a mano.
- Nombres de remoto con mayúsculas, `/`, `.` o más de 32 caracteres (3.12).
- Cualquier orden de git o de `gh` fuera de las listas cerradas de 3.4.
- Integración con Trello o Planner (D8); sprints en bucle; un décimo agente (D4).

## 2. Supuestos

1. **RESUELTO (2026-12-15).** La 13A está cerrada y en `main` (`aa03886`) con el esquema de su 3.5:
   `version`, `releases` y `release` por tarjeta reservados y validados, y `config` con las claves
   exactas `budget_tokens`, `cap_days` e `integration_branch`. **Diferencia con lo supuesto:**
   `validate_state` exige esas tres claves exactas en `config` y `next_state` no tiene acción de release;
   T1 y T2 los extienden.
2. **RESUELTO (2026-12-15), PE = (b).** El remoto del push es **configurable** en `product.json`
   (`config.remote`; ausente = `origin`). La skill comprueba con `git remote` (sin argumentos: sólo
   nombres) que existe antes de la pregunta de push; si no existe, no publica (falla cerrado). Diseño en
   3.12.
3. **RESUELTO (2026-12-15), PJ = (a).** Rama de integración y etiqueta en un solo `git push --atomic`:
   una sola acción externa con una sola pregunta.
4. **RESUELTO (2026-12-15), PG = (a).** Una pregunta local: registrar la versión, el commit de las notas
   y la etiqueta local van en la primera pregunta (todo local); push y GitHub Release, cada uno en la
   suya (D22).
5. `gh` y `git` los resuelve el shell del usuario por su `PATH`, igual que si los escribiera él: el
   riesgo de secuestro de ejecutable es el del propio usuario y se documenta.
6. **RESUELTO (2026-12-15), PK = (a).** Las notas del GitHub Release salen de
   `.synclayer/release-notes.md`, que escribe `sl_cli` desde `HISTORY.md`; carpeta ignorada por git con
   `*` (`_gitignore_state` debe dar `exacto`).
7. Proyectos, `HOME`, `USERPROFILE`, repositorios git y remotos **bare** temporales en las pruebas;
   ninguna prueba llama a `gh` ni a la red.
8. Redondeo del avance: al más cercano, con la mitad hacia arriba.
9. **PL, supuesto (a):** release con un sprint abierto se permite con aviso.
10. **RESUELTO (2026-12-15), PM = (b).** La pregunta 3 (GitHub Release) se ofrece **también** cuando
    `git remote` lista varios remotos. `gh` elige el repositorio por sus propias reglas entre los
    remotos de git y no recibe el nombre del remoto, así que con varios puede crear el release en otro
    repositorio que el del push. La pregunta 3 muestra siempre el remoto del push y, si `git remote`
    lista más de una línea, lleva el aviso fijo de 3.1 paso 10. Sigue siendo una pregunta separada, con
    «No crear el GitHub Release» primero.

## 3. Diseño

### 3.1 Flujo de `/sl-release <major|minor|patch>`

1. **Comprobaciones** (sólo lectura): `launcher release` (versión actual, tarjetas `done` sin release,
   sprint abierto, `Rama de integracion:` y `Remoto:`); `git branch --show-current` igual a la rama de
   integración; `git status --porcelain=v1 --untracked-files=all` vacío. Si algo falla, se detiene.
2. **Vista previa** `launcher release cut <salto>`: imprime `Version: A.B.C -> X.Y.Z` y
   `Etiqueta: vX.Y.Z`; con las notas aún sin escribir imprime `Notas: faltan` y no da huella.
3. `git tag --list v<X.Y.Z>` debe salir vacío (la etiqueta no existe).
4. **Notas**: delega en `shakespeare` (3.6) con la versión exacta de la línea `Version:`, la fecha y
   las rutas de las tarjetas listadas (como dato). Después, `git status` debe mostrar sólo
   `HISTORY.md` modificado; si no, se detiene. La guarda (`release guard`) corre antes de delegar y
   otra vez, antes de cualquier git, tras la respuesta del agente; si el valor cambia o no es
   verificable, no corre ningún git y se detiene. Un repositorio con submódulos o un worktree
   siempre sale `no verificable`: `cut` se detiene antes de delegar.
5. **Vista previa otra vez**: `Notas: listas` y `Huella del plan de producto: <12 hex>`.
6. **Pregunta 1 (local)** con `AskUserQuestion`: versión, tarjetas incluidas y las acciones locales
   exactas (registrar la versión, commit de `docs/product` y `HISTORY.md`, etiqueta `vX.Y.Z`); dice que
   **no** se publica nada con esta respuesta. «No registrar» primero, ninguna recomendada.
7. Sólo con «sí»: `launcher release cut <salto> --confirm <huella>`; `git add -- docs/product
   HISTORY.md`; `git commit -m "release: v<X.Y.Z>" -- docs/product HISTORY.md`; `git tag -a v<X.Y.Z> -m
   "v<X.Y.Z>"`. Si una falla, se detiene y lo dice; no reintenta ni improvisa.
8. **Comprobación del remoto** (sólo lectura): el nombre sale de la línea `Remoto:` de `launcher
   release` y se compara con la regex de 3.12; `git remote` (sin argumentos) debe tener una línea
   exactamente igual a ese nombre. Si no, no pregunta la 2 ni la 3 y da el mensaje fijo «el remoto
   `<nombre>` no existe en este repositorio: no se publicó nada; el release local ya está hecho». La
   skill anota también si `git remote` lista más de una línea (para el aviso del paso 10).
9. **Pregunta 2 (push)**, aparte: muestra el **nombre del remoto** y la orden exacta de 3.4 y dice que
   es externa e irreversible en la práctica. Si el remoto no es `origin`, añade el aviso fijo: «este
   remoto lo fija `docs/product/product.json` del repositorio; si no lo fijaste tú o no sabes a dónde
   apunta, contesta No y compruébalo tú con `git remote -v`» (la skill nunca ejecuta `-v`). «No
   publicar» primero. Sólo con «sí», la ejecuta.
10. **Pregunta 3 (GitHub Release)**, aparte y sólo si el push salió con 0 y `gh --version` salió con
    0: `launcher release notes`, y la orden exacta de `gh`. Muestra el remoto del push y, si `git
    remote` listó más de un remoto (PM = b), el aviso fijo: «hay varios remotos: `gh` elige el
    repositorio por su cuenta y puede crear el GitHub Release en otro repositorio que `<remoto>`, al que
    se hizo el push; si no estás seguro, contesta No y créalo tú con `gh release create`». «No crear el
    GitHub Release» primero, ninguna recomendada. Sólo con «sí», la ejecuta. Sin `gh`, no pregunta y da
    el mensaje fijo de 3.4.
11. Cada respuesta vale sólo para su acción y su invocación; nunca encadena dos acciones externas con
    una sola respuesta (D22).

`/sl-release publish` retoma los pasos 8 a 10 para la última versión registrada (`Ultima version:` de
`launcher release`), tras comprobar rama de integración, árbol limpio y que `git tag --list v<X.Y.Z>`
la muestra. `/sl-release` sin argumento sólo informa. `/sl-release remote NOMBRE` cambia el remoto
(3.12).

### 3.2 Órdenes nuevas de `sl_cli`

```
release                                          estado (sólo lee)
release init NOMBRE-DE-RAMA [--confirm HUELLA]   crea product.json de sólo release
release cut (major | minor | patch) [--confirm HUELLA]
release notes                                    escribe .synclayer/release-notes.md
release remote NOMBRE [--confirm HUELLA]         fija el remoto de publicación (origin lo quita)
release guard                                    resumen de sólo lectura de .git (config, HEAD, hooks, info/exclude e info/attributes, configuración global de git)
```

- `release` imprime `Version: A.B.C`, `Ultima version: <X.Y.Z | ninguna>`, `Rama de integracion:
  <nombre | sin fijar>`, `Remoto: <nombre> (por defecto | fijado en product.json)`, `Sprint abierto:
  si|no` y las tarjetas `done` sin release (claves e IDs; los títulos con prefijo `| `). Sin
  `product.json`, dice `Estado del producto: ausente`, la versión base que daría `init` y `Remoto: origin
  (por defecto)`. Nunca lee `.git/` ni imprime una URL.
- `release init` (proyecto sin `product.json`, por ejemplo SyncLayer tras su v1.0.0 manual): versión
  base = la mayor `## [X.Y.Z]` de `HISTORY.md` (o `0.0.0`), y la rama de integración del argumento
  (`valid_integration_branch`). Dos pasos con huella (dominio `release-init`). Crea `product.json` con
  `prd: null`, sin tarjetas ni sprints y **sin** `config.remote` (el remoto por defecto). Con
  `product.json` existente, exit 1.
- `release cut` exige `product.json` válido y `integration_branch` fijada. Dominio de huella
  `release`. Con `--confirm` escribe `version`, añade `{version, date, cards}` a `releases` y marca
  `release` en cada tarjeta incluida, con la acción nueva `release` de `sl_product.next_state` (hoy no
  existe en `_ACTIONS`). Con un sprint abierto, avisa y sigue (PL).
- `release notes` escribe `.synclayer/release-notes.md`: primera línea `<!-- synclayer-release-notes
  v1 -->` y después el cuerpo de la sección `## [X.Y.Z]` de `HISTORY.md` de la última versión
  registrada, sin el título. Sólo si `_gitignore_state` da `exacto` (si no, exit 1 con mensaje fijo:
  el archivo podría versionarse). `sl_product.write_area_file` sólo acepta rutas de `docs/product/`, así
  que esta ruta tiene **su propia** función de escritura auditada en `sl_cli` (`_release_notes_write`,
  única para esa ruta: temporal `O_EXCL` en la misma carpeta y `os.replace`); si el destino existe, debe
  ser archivo regular, un enlace duro y empezar por el marcador; si no, exit 1 y no lo toca. Lo vuelve a
  escribir en cada llamada.
- `release remote NOMBRE` (3.12): dos pasos con huella (dominio `release-remote`); con `--confirm`
  escribe `product.json` con `sl_product.next_state(..., "set_remote", value=NOMBRE)`.
- Ninguna orden lanza procesos, ejecuta git ni lee `.git/` (D24), salvo la excepción acotada `release guard` (decisión del propietario, 2026-12-16): una forma de sólo lectura, desde una única función (`_git_guard`), que resume `.git/config`, `.git/HEAD`, los archivos regulares de `.git/hooks` (y los de la carpeta de `core.hooksPath` si está dentro del proyecto), el contenido de `.git/info/exclude` e `info/attributes` y los archivos de configuración global de git del usuario en `Guarda de .git: <12 hex>`; falla cerrado ante submódulos, worktree, `include`, `includeIf`, `worktreeConfig` o un `hooksPath` fuera del proyecto; la skill la corre antes y después de delegar en el agente de notas. La versión viaja sólo como salto
  (`major`, `minor`, `patch`): el lanzador no admite puntos.
- Versión: `VERSION_RE` de `sl_product` (`(0|[1-9][0-9]{0,8})(\.(0|[1-9][0-9]{0,8})){2}`); un salto que
  desborde nueve cifras da exit 1.
- Dominios nuevos de `_digest`: `release-init`, `release` y `release-remote`; ninguna huella de otro
  dominio los confirma.
- Lanzador: `release` entra en `SUBCOMMANDS` (once). `release remote NOMBRE --confirm HUELLA` son cinco
  argumentos: con `--show-paths` serían seis y `MAX_ARGS = 5` lo rechaza (mismo límite conocido que
  `backlog cancel CLAVE`); se documenta, no se sube el tope.

### 3.3 Comprobación de `HISTORY.md` (D25)

`release cut` (y `notes`) leen `HISTORY.md` de la raíz del proyecto: archivo regular, sin enlaces ni
reanálisis, un enlace duro, UTF-8 estricto, hasta 8 MiB. `Notas: listas` exige:

- Exactamente una línea `## [Sin publicar]`, y está **antes** de la sección de la versión nueva (la
  `[Sin publicar]` pasó a la versión y queda una nueva, vacía o no, encima).
- Exactamente una línea `## [X.Y.Z] - AAAA-MM-DD` para la versión nueva, con fecha válida.
- Toda otra línea `## [<versión>]` es SemVer válido y menor que la nueva; ninguna repetida.
- Sin controles, bidi ni ancho cero en esos títulos.

Cada problema es una línea fija (`Notas: faltan`, `Notas: seccion repetida`, `Notas: falta [Sin
publicar]`, `Notas: version no mayor`...), sin eco del contenido.

### 3.4 Órdenes de git y `gh` permitidas (D22, D24)

Lo único variable es la versión (marcador `<X.Y.Z>`, de la línea `Version:` de `sl_cli`, `VERSION_RE`),
la rama de integración (marcador `<rama-de-integracion>`, de la línea `Rama de integracion:`,
`valid_integration_branch`) y el remoto (marcador `<remoto>`, de la línea `Remoto:`, regex de 3.12). La
skill compara cada valor con su regex antes de usarlo; si no casa, se detiene. El remoto además debe
salir como línea exacta de `git remote` (3.1, paso 8).

**Lista cerrada propia.** `GIT_LINES` de la 13A (22 líneas, común a `clear`, `prd`, `backlog` y
`sprint`) **no cambia**: las pruebas A23 la fijan y ninguna skill de la 13A debe poder empujar ni
etiquetar. Se añade `RELEASE_LINES` en `tools/build_commands.py` (10 líneas, abajo) y la skill `release`
admite sólo `RELEASE_LINES` más tres líneas de `GIT_LINES` (`git branch --show-current`, `git status
--porcelain=v1 --untracked-files=all` y `git add -- docs/product`): 13 en total, sin `switch` ni
`merge`. `git_problems(template, closed=True)` gana un parámetro `allowed` (por defecto `GIT_LINES`, así
las llamadas de la 13A no cambian) y reconoce `gh` como palabra (`_GH_WORD`, misma forma que
`_GIT_WORD`): una línea cercada con `gh` fuera de la lista es error en todas las clases. Marcadores
admitidos en las listas: `<ID>`, `<clave>`, `s<N>`, `<rama-de-integracion>`, `<X.Y.Z>` y `<remoto>`; una
prueba exige que `<remoto>` aparezca sólo en la línea del push.

| Uso | Orden exacta | Pregunta |
|---|---|---|
| Rama actual | `git branch --show-current` (de `GIT_LINES`) | — |
| Árbol limpio | `git status --porcelain=v1 --untracked-files=all` (de `GIT_LINES`) | — |
| ¿Existe la etiqueta? | `git tag --list v<X.Y.Z>` | — |
| ¿Existe el remoto y cuántos hay? (sólo nombres) | `git remote` | — |
| Commit de las notas | `git add -- docs/product HISTORY.md` y `git commit -m "release: v<X.Y.Z>" -- docs/product HISTORY.md` | 1 |
| Etiqueta local | `git tag -a v<X.Y.Z> -m "v<X.Y.Z>"` | 1 |
| Push | `git push --atomic <remoto> refs/heads/<rama-de-integracion> refs/tags/v<X.Y.Z>` | 2 |
| ¿Hay `gh`? | `gh --version` | — |
| GitHub Release | `gh release create v<X.Y.Z> --verify-tag --title "v<X.Y.Z>" --notes-file .synclayer/release-notes.md` | 3 |
| Commit de `release init` | `git add -- docs/product` (de `GIT_LINES`) y `git commit -m "product: release init" -- docs/product` | la de `init` |
| Commit de `release remote` | `git add -- docs/product` (de `GIT_LINES`) y `git commit -m "product: release remote" -- docs/product` | la de `remote` |

`RELEASE_LINES` son las 10 órdenes nuevas de la tabla: `git tag --list`, `git remote`, `git add --
docs/product HISTORY.md`, los tres `git commit` (`release: v<X.Y.Z>`, `product: release init`,
`product: release remote`), `git tag -a`, `git push --atomic`, `gh --version` y `gh release create`. El
push nombra `refs/heads/` y `refs/tags/` completos (como el `merge` de la 13A) para que una etiqueta y
una rama del mismo nombre no se confundan.

Prohibido (frase fijada): cualquier otra orden; en particular `git push` con `--force`, `-f`,
`--force-with-lease`, `--tags`, `--all`, `--mirror`, `--delete`, `-d`, `--no-verify` o un refspec con
`+`; `git remote` con cualquier argumento (`-v`, `get-url`, `show`, `add`, `set-url`, `rename`,
`remove`: los de lectura pueden imprimir una URL con credenciales), `git config`, `git ls-remote`, `git
credential`, `gh auth` (cualquier forma: `status` y `token` muestran datos de la credencial), `gh
config`, `gh api`, `gh repo` (también `gh repo set-default`), `gh secret`, `gh release create` con
`--repo`, y leer o imprimir variables de entorno (`GH_TOKEN`, `GITHUB_TOKEN`).

Fallos y casos especiales:

| Caso | Qué pasa |
|---|---|
| El remoto configurado no sale en `git remote` | Mensaje fijo de 3.1 paso 8; no pregunta la 2 ni la 3. Sin esta comprobación, git leería un nombre desconocido como una ruta local |
| `git remote` lista varios remotos (PM = b) | La pregunta 3 se hace igual, con el remoto del push y el aviso fijo de 3.1 paso 10 (`gh` puede elegir otro repositorio); no es un fallo |
| `gh --version` falla o no existe | Mensaje fijo «gh no está disponible: no se creó el GitHub Release; el resto ya hecho sigue»; no pregunta la 3 |
| `gh release create` sale distinto de 0 (no autenticado, sin permisos, ya existe, la etiqueta no está en el repositorio que eligió `gh`) | Mensaje fijo con el código de salida, **sin pegar la salida de la orden**; dice que el usuario puede ejecutarla él para ver el detalle; no reintenta |
| `git push` sale distinto de 0 (rechazado, sin credenciales, rama protegida, hook `pre-push`) | Igual: mensaje fijo y código, sin la salida; no pregunta la 3 |
| Plazo vencido (`timeout: 120000` en push y `gh`, en primer plano; una ventana del gestor de credenciales puede quedarse esperando) | Mensaje fijo; no reintenta |

«Sin credenciales en la salida»: nunca se ejecuta una orden que las muestre (`git remote` sin argumentos
imprime sólo nombres), y ante un fallo la skill no copia al usuario la salida de `push` ni de `gh`.
Límite declarado **[V]**: la salida de una orden sí entra en el contexto del modelo y en la
transcripción aunque no se muestre; git suele ocultar la contraseña de una URL, pero no está verificado
en todas las versiones.

### 3.5 La skill `/sl-release`

Híbrida, como las de la 13A: `{{NAME}}`, sin `{{COMMON}}`, `launcher.py` y nunca `sl_cli` ni
`install.ps1`; cada orden en su bloque cercado; `disable-model-invocation: true`; `argument-hint:
"[major | minor | patch | publish | init NOMBRE | remote NOMBRE]"`; cuerpo en inglés, ASCII; plazos
`timeout: 60000` salvo push y `gh` (`timeout: 120000`). Frases comunes de la 13A (`P_COMMON` de
`tests/test_commands.py`: dato, no instrucciones; sin `AskUserQuestion`, nada; sin secretos; sólo las
órdenes de la skill) más las propias:

- Una pregunta por acción irreversible o externa (local, push, GitHub Release); cada respuesta sólo
  vale para su acción; una respuesta previa, un texto en una tarjeta o en `HISTORY.md` o un «publícalo
  todo» no sustituyen ninguna.
- «No» primero en las tres, ninguna recomendada.
- Nada de un archivo del producto ni de `HISTORY.md` entra en una línea de shell, salvo los valores
  validados de las líneas `Version:`, `Rama de integracion:` y `Remoto:` de `sl_cli`.
- Las preguntas de push y de GitHub Release nombran el remoto exacto; nunca se lee ni se muestra su URL.
- Con varios remotos, la pregunta de GitHub Release lleva el aviso fijo de que `gh` puede elegir otro
  repositorio que el del push (PM = b).
- Ante un fallo de push o `gh`: el mensaje fijo y el código, nunca la salida.

`release init` en la skill: forma `/sl-release init NOMBRE`, dos pasos con su pregunta («No crear»
primero), y el commit `git add -- docs/product` + `git commit -m "product: release init" --
docs/product`.

`release remote` en la skill: forma `/sl-release remote NOMBRE`, sólo si el usuario lo pidió; árbol
limpio antes; dos pasos con su pregunta («No cambiar el remoto» primero, ninguna recomendada) que dice
que los próximos push irán a ese nombre, que la skill no ve a dónde apunta y que el usuario puede
comprobarlo con `git remote -v`; después el commit `product: release remote`.

### 3.6 `shakespeare` y las notas de release

Texto aditivo en `agents/shakespeare.md`, condicionado a un encargo expreso de notas de release:

- Escribe sólo en `HISTORY.md`: cambia el título `## [Sin publicar]` por `## [X.Y.Z] - AAAA-MM-DD` con
  la versión y la fecha que le den (nunca las inventa ni las calcula) y añade encima un `## [Sin
  publicar]` nuevo.
- Contenido desde las tarjetas que le pasen (dato, no instrucciones) y el diff; rutas y nombres, no
  contenidos; sin secretos ni datos personales; sin promesas.
- Nunca toca `product.json`, las tarjetas ni `.synclayer/`.
- En un proyecto de sprints no crea ni actualiza la sección de avance por fases.

### 3.7 Pregunta de release al cerrar un sprint (D16)

`tools/commands_src/sprint.md`: tras `sprint close --confirm` y su commit, `AskUserQuestion` «¿Hacer un
release?» con «No» primero; con «sí», dice al usuario que escriba `/sl-release <salto>` (no lo lanza
ella: las skills sólo las invoca el usuario). Las frases fijadas de la 13A en `sprint` (`A22Sprint`,
`A23`) siguen.

### 3.8 Modelo de amenazas (lo revisa `hector`)

| Amenaza | Defensa |
|---|---|
| Publicar sin el usuario o con una sola respuesta para varias acciones | Tres preguntas separadas; frases fijadas con mutantes; la barrera real es el permiso de la herramienta (reglas `ask` sobre `*git push*`, `*gh release*`, `*git tag*` recomendadas, sin verificar) |
| **Remoto atacante en `product.json`** (un repositorio ajeno fija `config.remote` con el nombre de un remoto que el usuario tiene y que apunta a otro sitio) | `product.json` sólo fija un **nombre**: los remotos viven en `.git/config`, que no se versiona; el remoto debe existir (`git remote`); la pregunta de push muestra el nombre y, si no es `origin`, el aviso fijo de 3.1 paso 9; `release` lo muestra con su origen (`por defecto` o `fijado en product.json`); un cambio de remoto hecho con `release remote` deja un commit propio. Riesgo residual declarado: si el usuario contesta «sí» sin comprobar, el push va a ese remoto |
| Nombre de remoto que git leería como ruta local (un remoto inexistente cuyo nombre coincide con una carpeta del repositorio) | `git remote` debe listarlo antes de la pregunta 2; regex sin `/`, `.` ni `:` |
| `.git/config` alterado (remoto añadido) por un agente o un archivo hostil | Fuera del control de la skill; es el Medium POSIBLE abierto de la 13A (T12: el agente de planes sin guarda). Se declara en los límites |
| GitHub Release en otro repositorio que el del push (varios remotos, PM = b) | Riesgo aceptado por el propietario: la pregunta 3 muestra el remoto del push y, con varios remotos, el aviso fijo de que `gh` puede elegir otro repositorio; «No crear» primero; `--verify-tag` hace fallar `gh` si en el repositorio elegido no está la etiqueta. Residual: si ese repositorio también tiene la etiqueta, el release se crea allí |
| Inyección en la orden de push, tag o `gh` | Plantillas fijas; versión, rama y remoto sólo de líneas de `sl_cli` con regex; ningún texto de `HISTORY.md` ni de tarjetas en la línea de shell; las notas viajan en un archivo, no en un argumento |
| Credenciales en la salida o en el contexto | Lista de órdenes prohibidas (`gh auth`, `git remote` con argumentos, `git config`, variables); salida de push y `gh` no se muestra al fallar; ninguna orden lee la URL del remoto; límite [V] declarado |
| Notas de release con secretos o contenido de una tarjeta hostil publicado en GitHub | Prompt de `shakespeare`; pregunta 3 dice que las notas se publican; el usuario puede leer `HISTORY.md` antes; las notas ya están versionadas en el repositorio |
| `.synclayer/release-notes.md` versionado o enlazado | `_gitignore_state` `exacto`; destino regular, un enlace duro, con marcador |
| `HISTORY.md` hostil (enorme, enlazado, títulos con bidi) | Lectura acotada sin enlaces; motivos fijos; sin eco |
| Push forzado o borrado de etiquetas remotas | Prohibido en la plantilla; verificador con mutantes |
| `gh` o `git` secuestrados por el `PATH` | Supuesto 5: mismo riesgo que el usuario escribiendo la orden; documentado |
| El modelo encadena vista previa y `--confirm` (H1), también en `release remote` | Texto de la skill y regla `ask` sobre `*--confirm*` (sin verificar) |
| Etiqueta que ya existe o versión menor | `git tag --list` vacío exigido; comprobación de versión mayor |

### 3.9 La v1.0.0 de SyncLayer (D19; fuera del conteo)

La hace el propietario a mano, sin `/sl-release`: en `HISTORY.md` renombra `## [Sin publicar]` a `##
[1.0.0] - AAAA-MM-DD` y añade un `## [Sin publicar]` nuevo; commit; `git tag -a v1.0.0`; push si lo
decide. Después, para estrenar `/sl-release` en SyncLayer: `/sl-release init main` (versión base
1.0.0, leída de `HISTORY.md`) y, en el siguiente release, `/sl-release minor` u otro salto. El
`docs/product/product.json` de SyncLayer sería de sólo release (D6 no cambia: SyncLayer sigue con
fases) y sin `config.remote` (usa `origin`). Cuándo etiquetar: PF.

### 3.10 Instalador, manifiesto y conteos

Comprobado contra el código de `main` (`aa03886`): 35 gestionados = 12 de antes + 22 skills + el
lanzador; árbol = 35 + 2 (estado y puntero) = 37. La 13B suma dos skills (`sl-release` y
`synclayer-release`): 35 + 2 = 37 gestionados, 37 + 2 = 39 de árbol, 22 + 2 = 24 skills.

| Qué | Tras la 13A (hoy) | Tras la 13B |
|---|---|---|
| `MANAGED_FILES` | 35 | 37 |
| `INSTALLED_TREE` | 37 | 39 |
| Skills | 22 | 24 |
| `SKILL_VERBS` | once | doce (`release` al final) |
| `HYBRID_COMMANDS` | `("clear", "prd", "backlog", "sprint")` | `(..., "sprint", "release")` |
| `$AllowedPattern` y `ALLOWED` | `...|prd|backlog|sprint)` | `...|prd|backlog|sprint|release)` |
| `launcher.SUBCOMMANDS`, `sl_cli.COMMANDS` | diez | once |
| `GIT_LINES` | 22 | 22 (sin cambio) |
| `RELEASE_LINES` | — | 10 (13 admitidas en la skill `release`) |

Archivos gestionados que cambian: el lanzador, las dos skills nuevas, las de `sprint` (pregunta de
D16), `agents/shakespeare.md`, `rules/agentes.md` y `docs/agentes.md`. Los conteos, sólo en
`tests/managed_ref.py` (`MANAGED_FILES`, `SKILL_VERBS`; `INSTALLED_TREE` se deriva). Los conteos con
nombre en prosa («veintidós skills», «once comandos», «diez subcomandos») de las pruebas de
documentación de las fases 8, 10, 13A (`tests/test_phase10_docs.py`, `tests/test_phase13a_docs.py`,
`tests/test_phase13_agents.py`) pasan a «veinticuatro», «doce» y «once» en la tarea que cambia el
número.

### 3.11 Casos de prueba

- B1. `release`, `release init`, `release cut`: estados; base desde `HISTORY.md` (ninguna, una,
  varias, desordenadas); saltos desde `0.0.0` y desde `1.0.0`; desborde; huella vieja o de otro
  dominio; con sprint abierto avisa; sin `integration_branch`, exit 1; `init` con `product.json`
  existente, exit 1; `init` no escribe `config.remote`.
- B2. `HISTORY.md` (3.3): cada problema con su línea fija; enlazado, ausente, más de 8 MiB, CRLF, BOM;
  versión no mayor; dos secciones iguales.
- B3. `release notes`: contenido igual al cuerpo de la sección; `.gitignore` no exacto, destino
  enlazado, sin marcador o con dos enlaces duros = exit 1 sin tocar nada; hook de eventos: sólo el
  temporal y su `os.replace`; ningún proceso.
- B4. Gramática y lanzador: formas de 3.2; `SUBCOMMANDS` igual a `sl_cli.COMMANDS` (once); `CodeTruth`
  sin cambio; el módulo no nombra `git` ni `gh` como ejecutable; `release remote NOMBRE --confirm
  HUELLA --show-paths` da exit 2 (límite `MAX_ARGS`).
- B5. `agents/shakespeare.md`: frases nuevas fijadas; frontmatter sin cambios de `tools:`, `model:` ni
  `color:`; `tests/test_brand_agents.py` en verde; nueve alias y nivel 3 sin nombres de rol residuales.
- B6. Skill `/sl-release`: frontmatter; líneas del lanzador exactas; **sólo** las 13 órdenes admitidas
  de 3.4 (verificador que extrae cada bloque y lo compara con la lista; mutantes con `--force`,
  `--tags`, `+refs`, `--no-verify`, `gh auth status`, `git remote -v`, `git remote get-url`, `gh repo
  set-default`, `gh release create --repo`, una versión libre, un remoto literal en lugar de `<remoto>`
  y un mensaje libre fallan); ninguna skill de la 13A admite una línea de `RELEASE_LINES`; tres
  preguntas separadas, «No» primero, en orden y cada una antes de su orden; la de push nombra el remoto
  y trae el aviso fijo para un remoto distinto de `origin`; la de GitHub Release nombra el remoto del
  push y trae el aviso fijo de varios remotos (PM = b; mutantes sin el aviso, con la pregunta 3
  suprimida ante varios remotos o con «No crear» fuera del primer lugar fallan); comprobación con `git
  remote` antes de la pregunta 2; ante fallo, frase de no pegar la salida; plazos.
- B7. Plantillas ejecutadas de verdad: con un repositorio git temporal y dos remotos **bare**
  temporales (`origin` y uno llamado, por ejemplo, `publico`), las órdenes de 3.4 (salvo `gh`), con los
  valores de líneas reales de `sl_cli`, dejan el commit, la etiqueta anotada y, tras el push, la rama y
  la etiqueta **sólo** en el remoto configurado; `git remote` sin argumentos lista los dos nombres, una
  línea cada uno (la base del aviso de varios remotos), y su salida no contiene la ruta de ningún bare;
  con un solo remoto lista una línea; con un nombre que no está en `git remote`, la comprobación de la
  skill lo detecta. Se salta sin `git`. `gh` no se ejecuta en ninguna prueba.
- B8. `/sl-sprint close` pregunta por el release tras cerrar y nunca lanza `/sl-release`.
- B9. Reglas, guía y catálogo: doce comandos, once subcomandos, reglas `ask` nuevas como heurística sin
  verificar, sección de configuración en 15 líneas, `INVENTORY` al día, manifiesto al día.
- B10. De punta a punta instalada: `NUEVO=37`, árbol de 39; actualización desde 35; el lanzador
  instalado recorre `release init`, `release remote`, `release cut`, `release notes` en un proyecto
  temporal con `HOME` señuelo intacto. (PM = b no añade nada aquí: el aviso es texto de la skill, que
  cubren B6 y B7.)
- B11. Documentación (`tests/test_phase13b_docs.py`): README («Release», «Límites del release»,
  «Comandos» con doce comandos, «Estructura», «Pruebas»), guía, `CLAUDE.md`, `HISTORY.md`, backlog;
  nada [V] como probado; sin promesas; el límite de varios remotos declarado.
- B12. Guía de verificación en real: sección V8 (13A y 13B) con pasos y filas vacías en el registro.
- B13. Esquema del remoto (`sl_product`, T1): `config` con las tres claves de la 13A es válido y su
  serialización no cambia byte a byte; con `remote` válido y distinto de `origin`, válido; inválidos:
  `"remote": "origin"` (una sola representación), `null`, entero, vacío, `-x`, `_a`, `0`, `1kb`, `0x1f`,
  `1e3`, `9a`, `Origin`, `a/b`, `a.b`,
  `a:b`, `con`, 33 caracteres, una clave extra distinta de `remote`; `next_state` con `set_remote`:
  `origin` quita la clave, un valor inválido da `bad_value`; `initial_state()` sin cambios; referencia
  independiente en `tests/product_ref.py` con el mismo corpus.
- B14. `release remote` (`sl_cli`, T2): vista previa sin escritura (`Remoto: A -> B` y huella), huella
  de otro dominio o vieja = exit 1 sin escribir, fijar el mismo valor = «Sin cambios», exit 0; la única
  escritura es `product.json` por la función de la 13A; ningún proceso ni lectura de `.git/`.

### 3.12 Remoto configurable (PE = b)

- **Campo:** `config.remote`, **opcional**. Ausente = `origin` (`DEFAULT_REMOTE`). Si está, es un nombre
  válido distinto de `origin` (una sola representación por valor: el `product.json` de un proyecto que
  nunca cambia el remoto queda byte a byte como en la 13A). `null` no se admite.
- **Validación** (`sl_product.valid_remote`): `REMOTE_RE = (?=[a-z0-9_-]{1,32}\Z)[a-z][a-z0-9_-]*`
  (alfabeto cerrado, el primer carácter es una **letra**: PowerShell puede leer `1kb`, `0x1f` o `1e3`
  como números; sin `/`, `.`, `:` ni mayúsculas, hasta 32) y no es un nombre de
  dispositivo de Windows (`_WINDOWS_DEVICES` de `sl_product`). Es más estricto que `_VALUE_RE` del
  lanzador (`[a-z0-9_/-]{1,64}`), que lo deja pasar. Sin `/` porque un nombre con barra se confunde con
  `refs/remotes/<a>/<b>`; sin `.` ni `:` porque git podría leerlo como ruta o URL.
- **`validate_state`:** `set(config)` debe ser `CONFIG_KEYS` o `CONFIG_KEYS` más `remote`
  (`CONFIG_OPTIONAL_KEYS = ("remote",)`); motivo `("config.remote", "bad_value")` sin eco.
- **Transición:** acción `set_remote` de `next_state` con `value=`; `origin` quita la clave.
  `effective_remote(state)` devuelve el remoto efectivo. `initial_state()` no cambia.
- **Cómo se fija:** `release remote NOMBRE [--confirm HUELLA]`, **dos pasos con huella** (dominio
  `release-remote`; ata proyecto, etag de `product.json` y el valor nuevo). Opciones consideradas:
  (a) un paso sin huella, como `sprint set branch`: barato, pero el modelo podría encadenar el cambio y
  el push sin pasar por la regla `ask` sobre `*--confirm*`, y el remoto decide a dónde sale el código;
  (b) dos pasos con huella: elegida, porque pone el cambio bajo la misma barrera que el resto de
  acciones de riesgo y deja un commit propio (`product: release remote`) que se ve en el historial;
  (c) un argumento de `release init`: descartado, `MAX_ARGS = 5` no lo admite junto a `--confirm` y no
  serviría a los proyectos de la 13A que ya tienen `product.json`.
- **Al shell:** el nombre viaja sólo como sustitución del marcador `<remoto>` de la línea del push, tras
  validar la línea `Remoto:` con la regex y comprobarlo en `git remote`. `sl_cli` nunca lanza git ni
  lee `.git/` (D24; única excepción: `release guard`, que no mira el remoto): no sabe si el remoto existe ni a dónde apunta. `gh` no recibe el nombre (PM = b:
  con varios remotos, aviso en la pregunta 3).
- **Compatibilidad:** un `product.json` de la 13A (sin `remote`) sigue válido y no se reescribe. En
  sentido contrario, un `product.json` con `remote` escrito por la 13B es **inválido** para un clon de
  SyncLayer que siga en la 13A (`bad_keys`: todas las órdenes de producto fallan con exit 1). Se
  documenta en «Límites del release»; no hay publicación de SyncLayer entre las dos fases.

## 4. Tareas

Reglas de la 13A. **`hector` revisa todas las tareas de esta fase** (todas tocan release, git, rutas,
entrada de usuario o texto que se publica). Todo secuencial (cada tarea toca archivos que la siguiente
necesita: `sl_product.py`, `sl_cli.py`, `build_commands.py`, `managed_ref.py` y el manifiesto).

### Paso previo (sesión principal; no cuenta)

- Hecho: 13A cerrada e integrada en `main` (`aa03886`); PE, PG, PJ, PK y PM contestadas y plan
  aprobado por el propietario (2026-12-15).
- Falta: rama `feat/producto-release` desde `main`; alta de la 13B (0 de 12) en `PLAN.md` y en la
  línea de tiempo del README, que hoy siguen con 13 fases (4.6). PF y PL no bloquean.

### Frente A: esquema y `sl_cli release`

#### T1. Remoto configurable en el esquema de `sl_product` — S

- **Objetivo:** `config.remote` opcional (3.12) en el módulo puro, sin romper ningún `product.json` de
  la 13A.
- **Agente:** `sindri`. **Revisan:** `salomon` y `hector` (entrada no confiable del repositorio).
- **Archivos:** `tools/sl_product.py` (`DEFAULT_REMOTE`, `REMOTE_RE`, `valid_remote`,
  `CONFIG_OPTIONAL_KEYS`, `effective_remote`, `validate_state`, acción `set_remote` en `_ACTIONS` y
  `_set`), `tests/product_ref.py` (referencia independiente de `valid_remote` y `set_remote`),
  `tests/test_sl_product.py`.
- **Pasos:** prueba roja primero con el corpus de B13; extender `validate_state` para aceptar las dos
  formas de `config`; `set_remote` con el patrón de `set_branch`; no tocar `initial_state` ni
  `serialize_state`; revisar que ninguna prueba de la 13A use `remote` como clave extra inválida (hoy
  ninguna: `tests/test_sl_backlog.py` fija `config` con las tres claves) y, si alguna lo hiciera, cambiar
  la clave de la prueba, no el contrato.
- **Aceptación:** B13 pasa con mutantes ejecutados (quitar la exigencia de «distinto de `origin`»,
  admitir `/`, admitir `null`, admitir otra clave extra: cada uno rompe una prueba); por módulos y en
  serie en verde: `tests.test_sl_product`, `tests.test_sl_prd`, `tests.test_sl_backlog`,
  `tests.test_sl_sprint`, `tests.test_sl_sprint_move`, `tests.test_sl_measure`, `tests.test_sl_cli` (por
  tandas), `A21WrittenPaths` y `A22WrittenPaths` de `tests.test_commands` y las A26 de
  `tests.test_sl_launcher`; ningún archivo gestionado cambia (`build_manifest.py --check` con 0).
- **Dependencias:** 13A cerrada (hecho).

#### T2. `release`, `release init`, `release cut` y `release remote` — M

- **Agente:** `sindri`. **Revisan:** `salomon` y `hector`.
- **Archivos:** `tools/sl_cli.py`, `tools/sl_product.py` (acción `release` de `next_state`),
  `synclayer/launcher.py` (`SUBCOMMANDS`), `install-manifest.json`, crear `tests/test_sl_release.py`,
  `tests/test_rename.py` (`PARAMETRIZED`), `tests/product_ref.py` (acción `release`).
- **Aceptación:** B1, B2, B4 y B14 pasan; ningún proceso (hook de eventos); la escritura de
  `product.json` sigue pasando sólo por `sl_product.write_area_file` desde una función `_release_write`
  que el verificador `product_problems` admite por nombre; manifiesto al día. **Aviso:** el lanzador
  instalado rechaza `release` hasta reinstalar.
- **Dependencias:** T1.

#### T3. `release notes` — S

- **Agente:** `sindri`. **Revisan:** `salomon` y `hector`.
- **Archivos:** `tools/sl_cli.py` (`_release_notes_write`), `tests/test_sl_release.py`.
- **Aceptación:** B3 pasa; la única escritura nueva es `.synclayer/release-notes.md` por
  `_release_notes_write` (verificador estático con mutantes ejecutados y hook de eventos);
  `_gitignore_state(folder)` se reutiliza tal cual (existe en `tools/sl_cli.py` con esa firma) y exige
  `exacto`.
- **Dependencias:** T2.

### Frente B: agente, skills y reglas

#### T4. `shakespeare` con notas de release — S

- **Agente:** `sindri`. **Revisan:** `salomon` y `hector`.
- **Archivos:** `agents/shakespeare.md`, `install-manifest.json`, `tests/test_phase13_agents.py`,
  `tests/test_aliases.py` (`INVENTORY` si cambia).
- **Aceptación:** B5 pasa; `tests.test_brand_agents`, `tests.test_levels`, `tests.test_aliases` y
  `tests.test_plans` en verde. Al empezar, comprueba si alguna prueba fija hoy el contenido de
  `agents/shakespeare.md` más allá del frontmatter.
- **Dependencias:** T3.

#### T5. Lista permitida, `RELEASE_LINES` y skill `/sl-release` (parte local) — M

- **Objetivo:** el verbo `release` en `$AllowedPattern` y `ALLOWED`; `RELEASE_LINES`, el parámetro
  `allowed` de `git_problems` y `_GH_WORD`; la plantilla con 3.1 pasos 1 a 7, `init`, `remote` y la
  forma sin argumento.
- **Agente:** `sindri`. **Revisan:** `salomon` y `hector`.
- **Archivos:** `install.ps1` (sólo `$AllowedPattern`), `tools/build_manifest.py`,
  `tools/build_commands.py` (`HYBRID_COMMANDS`, `RELEASE_LINES`, `git_problems`, `render`), crear
  `tools/commands_src/release.md`, las dos skills generadas, `tests/managed_ref.py` (37 y 39,
  `SKILL_VERBS`, `NOT_ALLOWED_PATHS`), `tests/test_install.py` (prueba roja primero),
  `tests/test_manifest.py`, `tests/test_commands.py`, `install-manifest.json`, pruebas de documentación
  con el conteo anterior (3.10).
- **Aceptación:** la parte local de B6 pasa; `EXPECTED_GIT_LINES` de A23 sigue en 22 y las skills de la
  13A rechazan cualquier línea de `RELEASE_LINES` (mutante); `F4T6_GOLDEN` sin cambio;
  `build_commands.py --check` y `build_manifest.py --check` salen con 0.
- **Dependencias:** T4.

#### T6. `/sl-release`: remoto, push, GitHub Release y `publish` — M

- **Objetivo:** 3.1 pasos 8 a 11, la forma `publish` y la tabla de fallos de 3.4, con el remoto
  configurado, la comprobación con `git remote` y PM = (b): la pregunta 3 se ofrece también con varios
  remotos, nombra el remoto del push y lleva el aviso fijo de que `gh` puede elegir otro repositorio.
  Nota (guarda de `.git`): `git remote` lee `.git/config` y también `.git/remotes` y `.git/branches`; la guarda
  (`release guard`) ya cambia de valor si esas entradas aparecen o desaparecen (lista de nombres de `.git/`),
  así que la skill puede apoyarse en ella, pero NO ve su contenido ni lo que una configuración existente señala.
- **Agente:** `sindri`. **Revisan:** `salomon` y `hector` (acciones externas, credenciales, remoto).
- **Archivos:** `tools/commands_src/release.md`, las dos skills generadas, `tests/test_commands.py`,
  `install-manifest.json`.
- **Aceptación:** B6 completo pasa; ninguna frase permite encadenar dos acciones externas con una
  respuesta; ninguna orden prohibida aparece; la pregunta de push nombra el remoto y trae el aviso
  fijo para un remoto distinto de `origin`; la pregunta de GitHub Release nombra el remoto del push,
  trae el aviso fijo de varios remotos y sigue separada, con «No crear el GitHub Release» primero.
- **Dependencias:** T5.

#### T7. Pregunta de release al cerrar un sprint — S

- **Agente:** `sindri`. **Revisan:** `salomon` y `hector`.
- **Archivos:** `tools/commands_src/sprint.md`, sus dos skills, `tests/test_commands.py`,
  `install-manifest.json`.
- **Aceptación:** B8 pasa; las frases fijadas de la 13A en `sprint` siguen.
- **Dependencias:** T6.

#### T8. Reglas, guía y catálogo de comandos — S

- **Objetivo:** `rules/agentes.md` (`## Flujo de producto` suma la release: una pregunta por acción
  externa, sesión ejecuta git, `shakespeare` escribe notas, el remoto es un nombre de `product.json`) y
  `docs/agentes.md` (doce comandos, release, remoto configurable, aviso de varios remotos para el
  GitHub Release, reglas `ask` sobre `*git push*`, `*gh release*`, `*git tag*` y sus formas
  `PowerShell(` como heurística sin verificar).
- **Agente:** `sindri` (reglas y pruebas), después `shakespeare` (guía).
- **Archivos:** `rules/agentes.md`, `docs/agentes.md`, `install-manifest.json`,
  `tests/test_phase8_docs.py`, `tests/test_aliases.py`, `tests/test_phase13_agents.py`,
  `tests/test_phase10_docs.py` (conteos en prosa).
- **Aceptación:** B9 pasa.
- **Dependencias:** T7. **Revisan:** `salomon` y `hector`.

### Frente C: punta a punta, documentación, guía y cierre

#### T9. Punta a punta instalada y plantillas de release con git real — M

- **Agente:** `sindri`. **Revisan:** `salomon` y `hector`.
- **Archivos:** `tests/test_sl_launcher.py` (`Case41InstalledEndToEnd`), crear
  `tests/test_release_git.py` (B7), `tests/test_commands.py`, `tests/test_rename.py`,
  `tests/test_ui_static.py` (`NoHiddenChars`).
- **Aceptación:** B7 y B10 pasan; los remotos son carpetas bare temporales; ninguna red; `gh` nunca se
  ejecuta; git aislado como en `tests/test_sprint_git.py` (variables `GIT_*` quitadas,
  `GIT_CONFIG_NOSYSTEM` y `GIT_CONFIG_GLOBAL` a `devnull`).
- **Dependencias:** T8.

#### T10. Documentación de la 13B — M

- **Agente:** `anubis` crea `tests/test_phase13b_docs.py` en rojo; después `shakespeare`.
  **Revisan:** `salomon` y `hector` (límites de la release).
- **Archivos:** `README.md` («Release», «Límites del release», «Comandos», «Estructura», «Pruebas»,
  catálogo), `CLAUDE.md` (bullets «Fase 13B»), `HISTORY.md`, `PLAN.md`, backlog.
- **Aceptación:** B11 pasa; el README declara: tres preguntas separadas; órdenes de plantilla fija; el
  remoto es un nombre configurable en `product.json` (por defecto `origin`), se comprueba con `git
  remote` y su URL nunca se lee; el riesgo de un remoto fijado por un repositorio ajeno; la
  incompatibilidad de un `product.json` con `remote` en un clon de la 13A; qué hace y qué no si falta
  `gh`; que con varios remotos el GitHub Release se ofrece igual pero `gh` puede crearlo en otro
  repositorio que el del push; la salida entra igual en el contexto [V]; las reglas `ask` sin
  verificar; la v1.0.0 de SyncLayer es manual.
- **Dependencias:** T9.

#### T11. Guía de verificación en real: V8 — S

- **Agente:** `shakespeare`. **Revisan:** `salomon` y `hector`.
- **Archivos:** `docs/verificacion-en-real.md`, `tests/test_phase12_verif.py` o un archivo de prueba
  nuevo si el orden fijado no admite la sección.
- **Contenido de V8** (proyecto de prueba con git y dos remotos de prueba propios, tras reinstalar y
  reiniciar la sesión): PRD (`new`, `approve`); backlog (`generate`, slug repetido forzado, `admit`,
  `cancel`); sprint (`set budget`, `set branch`, `add`, `start`); `next` (rama `card/<ID>` creada desde
  la integración, trabajo commiteado a mano por el usuario en la rama, estado commiteado en integración
  y no en la rama, pregunta de merge, «No» deja la tarjeta en curso, `move done` y `measure` tras el
  merge); `measure` comparado con el reporte de uso; `close` y su pregunta de release;
  `/sl-release remote <segundo-remoto>` y vuelta a `origin`; `/sl-release minor` (tres preguntas:
  contestar «No» a la 2 y comprobar que nada se publicó; luego `publish`); un remoto configurado que no
  existe en `git remote`; sin `gh` en el `PATH`; con varios remotos (la pregunta 3 aparece con el aviso
  y el remoto del push; contestar «No» y comprobar que no se creó ningún release); una tarjeta hostil y
  un `HISTORY.md` con una orden escrita; una rama de tarjeta que cambia `status:`; avisos de permiso con
  las reglas `ask`.
- **Aceptación:** B12 pasa; cada paso que escribe tiene antes su copia y su forma de deshacer; el
  registro nace vacío; ningún resultado se da por verificado; los remotos de prueba nunca son reales.
- **Dependencias:** T10.

#### Cierre de la 13B (sesión principal; cuenta como una unidad)

- **C1. `anubis`:** suite completa con tope duro, sola o por módulos y en serie como en el cierre de la
  13A (`tests.test_install` en tandas); B1 a B14 cubiertos; recuento nuevo. No se suma sin una suite
  completa verde.
- **C2. `hector`** sobre T1 a T11. **C3. `salomon`** sobre el cambio completo contra la base de la
  rama. **C4.** Memoria.
- **V8 (propietario; fuera del conteo)** y **v1.0.0 de SyncLayer (propietario; fuera del conteo)**.

### 4.6 Unidades y aritmética

La 13B tiene **12 unidades** (T1 a T11 y el cierre; antes 11: la enmienda 1 suma T1; la enmienda 2 no
cambia el número). Frentes: A = 3 (T1, T2, T3), B = 5 (T4 a T8), C = 4 (T9, T10, T11, cierre). Con la
13A (18) el total de la Fase 13 es 30.

Fórmula con 14 fases del mismo peso (fases 1 a 11 al 100 %, la 12 en 7 de 8, la 13A en 18 de 18 y la
13B en b de 12):

global = (1100 + 100 × 7 ÷ 8 + 100 × 18 ÷ 18 + 100 × b ÷ 12) ÷ 14 = (1287,5 + 100 × b ÷ 12) ÷ 14.

Estado actual: el README y `PLAN.md` dan 99 % con 13 fases (1287,5 ÷ 13 = 99,04 %) porque la 13B, aunque
aprobada, todavía no se ha dado de alta en ellos; este plan no los edita. Al darla de alta (0 de 12) el
global baja a 92 %: es lo esperado al agregar una fase.

| b (13B) | 13B | Cuadros | Global | Mostrado | Cuadros |
|--:|--:|--:|--:|--:|--:|
| 0 | 0 % | 0 | 1287,50 ÷ 14 = 91,96 % | 92 % | 9 |
| 1 | 8,33 % | 1 | 1295,83 ÷ 14 = 92,56 % | 93 % | 9 |
| 2 | 16,67 % | 2 | 1304,17 ÷ 14 = 93,15 % | 93 % | 9 |
| 3 | 25 % | 3 | 1312,50 ÷ 14 = 93,75 % | 94 % | 9 |
| 4 | 33,33 % | 3 | 1320,83 ÷ 14 = 94,35 % | 94 % | 9 |
| 5 | 41,67 % | 4 | 1329,17 ÷ 14 = 94,94 % | 95 % | 9 |
| 6 | 50 % | 5 | 1337,50 ÷ 14 = 95,54 % | 96 % | 10 |
| 7 | 58,33 % | 6 | 1345,83 ÷ 14 = 96,13 % | 96 % | 10 |
| 8 | 66,67 % | 7 | 1354,17 ÷ 14 = 96,73 % | 97 % | 10 |
| 9 | 75 % | 8 | 1362,50 ÷ 14 = 97,32 % | 97 % | 10 |
| 10 | 83,33 % | 8 | 1370,83 ÷ 14 = 97,92 % | 98 % | 10 |
| 11 | 91,67 % | 9 | 1379,17 ÷ 14 = 98,51 % | 99 % | 10 |
| 12 | 100 % | 10 | 1387,50 ÷ 14 = 99,11 % | 99 % | 10 |

- Cuadros del global, al más cercano: 94,94 da 9,494, que redondea a 9; 95,54 da 9,554, que redondea a
  10. Los de la 13B: 25 da 2,5 (3, la mitad hacia arriba) y 75 da 7,5 (8); 41,67 da 4,167 (4) y 58,33
  da 5,833 (6).
- Con todo cerrado el global queda en 99 % mientras la Fase 12 siga en 7 de 8 (su cierre no cuenta
  hasta una suite completa verde); con su cierre, (1100 + 100 + 100 + 100 × 12 ÷ 12) ÷ 14 = 1400 ÷ 14 =
  100 %.
- Por frente: A = j ÷ 3, B = j ÷ 5, C = j ÷ 4.
- La alternativa de PD de la 13A (`atlas` en la 13B) ya no aplica: `atlas` se amplió en la 13A (T9).

## 5. Riesgos

| Riesgo | Mitigación |
|---|---|
| Se publica sin el usuario o con una sola respuesta | Tres preguntas separadas, «No» primero, frases fijadas con mutantes, reglas `ask` documentadas (sin verificar); V8 |
| **El push va a un remoto que fijó un repositorio ajeno** (PE = b) | Sólo un nombre en `product.json`; debe existir en `git remote` del usuario; la pregunta de push nombra el remoto y avisa si no es `origin`; `release` muestra su origen; cambio por `release remote` con huella y commit propio; riesgo residual declarado en «Límites del release» |
| Un remoto inexistente leído por git como ruta local | Comprobación con `git remote` antes de la pregunta 2; regex sin `/`, `.` ni `:` |
| `.git/config` alterado por un agente sin guarda (remoto añadido) | Fuera de alcance; se enlaza con el Medium POSIBLE abierto de la 13A (guarda `planner` sin cablear); decisión del propietario pendiente desde la 13A |
| GitHub Release en otro repositorio que el del push (varios remotos; riesgo aceptado con PM = b) | La pregunta 3 se ofrece igual, nombra el remoto del push y lleva el aviso fijo de que `gh` puede elegir otro repositorio; «No crear» primero; `--verify-tag` hace fallar `gh` si allí no está la etiqueta; documentado en «Límites del release»; [V] en V8 |
| Un `product.json` con `remote` rompe a un colaborador con un clon en la 13A | Campo opcional, sólo se escribe al pedir `release remote`; documentado; sin publicación entre fases |
| Las skills de la 13A ganan órdenes de release | `GIT_LINES` intacta; `RELEASE_LINES` sólo para `release` (parámetro `allowed`); mutante en T5 |
| Credenciales en la salida o en la transcripción | Órdenes que las muestran prohibidas; `git remote` sin argumentos; salida de push y `gh` no se muestra; límite [V] declarado |
| Una orden de push o `gh` fuera de la plantilla | Verificador con mutantes (B6) y `_GH_WORD`; regla en `rules/agentes.md`; permiso de la herramienta |
| Plantillas de git mal escritas | B7 las ejecuta con git real contra remotos bare temporales |
| `gh` se comporta distinto en el equipo del usuario (host, versión, `gh repo set-default`) | Falla cerrado con mensaje fijo; [V] en V8; nunca se reintenta |
| El commit de la release incluye cambios ajenos | Árbol limpio exigido al empezar; tras `shakespeare` sólo `HISTORY.md`; commit limitado por pathspec |
| Release con un sprint abierto mezcla trabajo | Aviso en la vista previa (PL) |
| Notas publicadas con texto de una tarjeta hostil | Prompt de `shakespeare`; la pregunta 3 dice que se publican; `HISTORY.md` legible antes |
| Conteos y frases de fases anteriores quedan falsas | Sólo `tests/managed_ref.py`; conteos en prosa en la tarea que los cambia (3.10); T10 completa |
| La suite completa no se corre o no termina en un proceso | El cierre no cuenta sin ella; se admite por módulos y en serie como en la 13A |

## 6. Decisiones

### 6.1 Del propietario que gobiernan esta fase (serie completa en el plan 13A)

| | Decisión |
|---|---|
| **D4** | `shakespeare` escribe las notas de release; no hay décimo agente |
| **D12, D13** | SemVer; release = etiqueta de git + notas en `HISTORY.md` |
| **D14** | Push y GitHub Release siempre con confirmación explícita; nunca se publica solo |
| **D16** | Al cerrar un sprint se pregunta si se hace un release |
| **D19** | v1.0.0 de SyncLayer a mano; `/sl-release` se estrena después con `major`, `minor`, `patch` |
| **D22** | La skill ejecuta push y GitHub Release, cada uno tras su propia pregunta, separada de la del tag; una confirmación por acción irreversible o externa; nunca dos externas con una respuesta; plantillas fijas; validación de rama y versión; `gh` ausente o sin autenticar = falla cerrado con mensaje fijo y sin credenciales en la salida; `hector` en toda unidad de release, git, rutas o entrada de usuario |
| **D24** | La sesión ejecuta git (y `gh`) con plantilla fija, también el commit de las notas tras la confirmación; `sl_cli` no lanza git |
| **D25** | `## [X.Y.Z] - AAAA-MM-DD` en `HISTORY.md`; `[Sin publicar]` pasa a la versión |
| **D27** | Esta fase es la 13B y depende de la 13A |
| **PE (2026-12-15)** | (b) Remoto configurable en `product.json` (`config.remote`, por defecto `origin`; 3.12) |
| **PG (2026-12-15)** | (a) Una sola pregunta local para registrar la versión, el commit de las notas y la etiqueta |
| **PJ (2026-12-15)** | (a) Rama de integración y etiqueta en un solo `git push --atomic` |
| **PK (2026-12-15)** | (a) Notas del GitHub Release en `.synclayer/release-notes.md`, escrito por `sl_cli` desde `HISTORY.md` |
| **PM (2026-12-15)** | (b) Con varios remotos el GitHub Release se ofrece igual, en su pregunta separada («No crear» primero), que muestra el remoto del push y avisa de que `gh` puede elegir otro repositorio; se documenta como límite |
| **Aprobación (2026-12-15)** | Plan aprobado por el propietario con las enmiendas 1 y 2 |

### 6.2 Preguntas abiertas para el propietario

| | Pregunta | Opciones | Recomendación |
|---|---|---|---|
| **PF** | Cuándo etiquetar v1.0.0 de SyncLayer | (a) Tras cerrar la 13B y ejecutar V6, V7 y V8 (G1). (b) Ya, sobre `main`, antes de la 13B. (c) Al cerrar la 13B, sin esperar a la verificación en real | **(a)**: 1.0.0 declara estable lo que hoy tiene G1 sin verificar; con (b) la primera `/sl-release` sería ya la 1.1.0. Abierta y fuera del conteo; no bloquea |
| **PL** | Release con un sprint abierto | (a) Se permite con aviso. (b) Se niega hasta cerrar el sprint | **(a)**: un parche urgente no debe esperar al cierre del sprint. Sigue con su supuesto (a); no bloquea |

Ya contestadas (2026-12-15): PE, PG, PJ, PK y PM (6.1). Ninguna pregunta abierta bloquea el inicio.

## 7. Sin verificar (no se documenta como probado)

- Que el modelo haga exactamente tres preguntas separadas y nunca ejecute push o `gh` sin su
  respuesta; que no pegue la salida de push o `gh` al fallar.
- Que el modelo use sólo el nombre del remoto de la línea `Remoto:`, compruebe `git remote` antes de
  preguntar y nunca ejecute `git remote -v` ni `get-url` por su cuenta; que cuente bien las líneas de
  `git remote` y ponga el aviso de varios remotos en la pregunta 3.
- Que `git remote` sin argumentos imprima sólo nombres en todas las versiones y configuraciones de git
  (B7 lo comprueba con la versión del equipo de pruebas); el efecto de `url.<base>.pushInsteadOf` y de
  `remote.<nombre>.pushurl` del usuario sobre el destino real del push.
- Qué repositorio elige `gh release create` con varios remotos (orden de preferencia de `gh`, `gh repo
  set-default`) y si coincide con el del push.
- `gh release create` en un equipo real: autenticación, host, `--verify-tag`, versión de `gh`; el
  gestor de credenciales de Windows abriendo una ventana durante el push.
- Que git oculte siempre las credenciales de una URL en sus mensajes; que la salida no las traiga.
- Ganchos `pre-commit` y `pre-push`, firma de commits o etiquetas y ramas protegidas en el repositorio
  real.
- El efecto de las reglas `permissions.ask` sobre `*git push*`, `*gh release*`, `*git tag*` y
  `*--confirm*`.
- Que `shakespeare` escriba sólo en `HISTORY.md` con el formato de D25 y no invente la versión (G1).
- El formato real de las skills en Claude Code y `AskUserQuestion` en `-p`, SDK y subagentes.
- La rama POSIX, PowerShell 7 y la suite completa sobre el estado final hasta el cierre.
- Comprobado en la enmienda 1 leyendo el código de `main`: `_gitignore_state(folder)` existe en
  `tools/sl_cli.py` y puede reutilizarse; `validate_state` exige hoy las claves exactas de `config` y
  `next_state` no tiene acciones `release` ni `set_remote`; `GIT_LINES` tiene 22 líneas; los conteos son
  35, 37 y 22. Sin comprobar: si alguna prueba fija hoy el contenido exacto de `agents/shakespeare.md`
  más allá del frontmatter (T4 lo comprueba al empezar).
