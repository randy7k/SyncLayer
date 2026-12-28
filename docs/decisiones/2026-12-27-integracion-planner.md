# Decisión: integración con Microsoft Planner (tarjetas c32 a c37, FR-09, FR-15 y FR-16)

Fecha: 2026-12-27. Estado: decididas por el propietario las preguntas P0 a P10 del plan (2026-12-25); el aplazamiento de la prueba real, 2026-12-27. Plan: `docs/plans/2026-12-25-integracion-planner.md` (secciones 0, 4 y 4.1).

## Contexto

La integración con Trello (nota `2026-12-21-integracion-trello.md`) refleja las tarjetas admitidas del producto en una lista de un tablero, del repositorio al tablero. Planner no tiene conector en la sesión (FR-09): el medio de escritura es la API directa de Microsoft Graph desde `tools/`, con el mismo modelo de seguridad que Trello (una pregunta antes de leer, una por escritura, huella que no es confirmación, credenciales fuera del repositorio y del chat, todo lo que devuelve el servicio es dato, falla cerrado). Esta nota fija lo decidido. Nada de lo que sigue se ha comprobado contra un Microsoft real: las pruebas usan un servicio simulado (`FakePlanner`) y transportes y relojes inyectados.

## Decisiones del plan (P0 a P10)

El propietario respondió las once con `AskUserQuestion` el 2026-12-25. Salvo P3, eligió la opción recomendada.

- **P0, alcance del trabajo.** Dos entregas con una compuerta del propietario en medio: la entrega 1 (c32 a c36: códec, autenticación, inicio de sesión, cliente y prueba real) y la entrega 2 (c37: comando, skill y documentación), que sólo empieza con su aprobación.
- **P1, autenticación.** Delegada, por código de dispositivo, con el permiso `Tasks.ReadWrite` y un registro de aplicación propio de cliente público. El token de acceso por variable de entorno queda como respaldo si un inquilino bloquea el flujo (no implementado).
- **P2, dónde vive el refresh token.** Caché cifrada con DPAPI del usuario en `%LOCALAPPDATA%`, fuera del repositorio y de `~/.claude`. Fuera de Windows no hay caché y todo camino falla cerrado.
- **P3, quién ejecuta el login: por la skill en dos pasos** (no la opción recomendada, que era el login en la consola del usuario). Consecuencia aceptada: el código de usuario y el enlace de verificación pasan por el contexto del modelo; el sondeo ocupa una llamada de hasta 300 s dentro del plazo del lanzador; los tokens y el código de dispositivo nunca se imprimen ni se devuelven. Detalle en c34: la pregunta entre los dos pasos, una sola repetición del sondeo ante un fallo transitorio, y el aviso de comprobar la aplicación y los permisos antes de aprobar.
- **P4, reutilizar.** Módulos nuevos (`sl_msauth`, `sl_planner` y `sl_plannermap`) que reutilizan lo puro y estable de Trello; Trello no cambia de comportamiento.
- **P5, comando.** Subcomando `planner` y skills `/sl-planner` y `/synclayer-planner` aparte; `board` queda intacto.
- **P6, clave de la tarjeta en Planner.** Prefijo `[cNN]` en el título; el bloque de campos (con el marcador `synclayer-card: cNN`) va en la descripción.
- **P7, ETag y 412.** Un 412 o un 409 falla cerrado, sin reintento, y el cliente queda detenido; el usuario vuelve a leer.
- **P8, bucket y estados.** Un solo bucket y el estado en `percentComplete` más la línea `estado:` de la descripción. Quedaba pendiente decidir al ejecutar si `Cancelled` iba al 100; el código lo fija así: `Backlog` y `To Do` 0, `In Progress` 50, `Done` 100 y `Cancelled` 100. Consecuencia: Planner no distingue una tarea hecha de una cancelada (documentado como límite).
- **P9, convivencia con Trello.** Independientes: archivos (`planner.json` y `planner-map.json` frente a `board.json` y `board-map.json`), mapas, credenciales y comandos separados; ninguno lee el estado del otro. El criterio 3 de la tarjeta c37 pide una prueba de que configurar Planner no cambia `board.json` ni el mapa de Trello; esta nota no verifica que exista.
- **P10, revisión del PRD.** Revisar el PRD con `/sl-prd` en la rama de integración antes de crear las tarjetas. Esta nota no registra el resultado de esa revisión.
- **c38, tarjeta opcional.** Sin ella por ahora.

## Aplazamiento de la prueba real (2026-12-27)

El script `tools/planner_live_check.py` y la guía `docs/verificacion-planner-real.md` (tarjeta c36) existen y NO se han ejecutado. El propietario decidió aplazar la prueba contra un plan descartable de un inquilino real a otro entorno. Consecuencias: la entrega 2 (c37) se documenta y se cierra sin esa prueba, y todo lo que el cliente supone de Graph sigue sin verificar (el ETag como `@odata.etag` en el cuerpo, la forma de `nextLink`, el 204 de un PATCH, el alfabeto y la longitud de los ids, que un 404 sea una tarea borrada, el CRLF en las descripciones, los topes de título y descripción, los códigos de límite de plan, el flujo de código de dispositivo y que un Acceso Condicional no lo bloquee). Hasta que el propietario la ejecute y anote el registro de la guía, nada de eso se da por comprobado.

Nota del 2026-12-28 (la decisión de arriba se conserva como historia): hubo una corrida real el 2026-12-28 con el S6 anterior (S1 a S5 PASS, S6 FAIL por premisa falsa); el S6 nuevo no se ha vuelto a correr; el registro de la guía sigue vacío y lo no anotado sigue sin verificar.

## Interpretación abierta: `offline_access`

El plan fija el ámbito delegado como `Tasks.ReadWrite offline_access` (secciones 3.2 y 0, P1), y así lo pide el código. `offline_access` es el ámbito de OpenID Connect que hace que Microsoft devuelva un refresh token: sin él no habría sesión renovable. El requisito FR-15 y la tarjeta de c33 dicen «Tasks.ReadWrite y ningún otro». Si el propietario lee «ningún otro» como que incluye `offline_access` (es un ámbito de OIDC, no un permiso de Graph) o como que lo excluye es una interpretación ABIERTA: si lo excluye, no hay refresh token y cada sesión exigiría un login nuevo. La nota la deja sin resolver a propósito.

## Consecuencias

- El lanzador (archivo gestionado) cambia: acepta `planner`, pasa el inquilino y el id de cliente (y ya pasa `LOCALAPPDATA`) sólo a ese subcomando, valida los dos ids de `init` con una regex cerrada de 28 caracteres y tiene un tope propio de argumentos para esa forma. El manifiesto se regenera y hay que reinstalar con `install.ps1`; el lanzador instalado rechaza `planner` hasta entonces.
- Conteos: 41 archivos gestionados, árbol instalado de 43, veintiocho skills, trece subcomandos y catorce comandos.
- `sl_cli` pasa a poder abrir red hacia Microsoft, sólo en `planner login`, `login poll`, `read` y `write`; una prueba con el hook de eventos del intérprete comprueba que los demás subcomandos, incluidas la vista previa, `init` y `logout`, no la abren ni cargan los módulos de Microsoft.
- La huella no es una confirmación del usuario (H1): la barrera real es el texto de la skill y el permiso de la herramienta; la regla `permissions.ask` sobre `*--confirm*` cubre `planner read` y `write` y `init` (sin verificar, G1). `login` y `logout` no llevan huella: reglas opcionales sobre `*launcher.py* planner *` (heurística, sin verificar).
- DPAPI de usuario con entropía fija no protege frente a otros procesos del mismo usuario, la herramienta de shell del modelo incluida: es un riesgo aceptado, con mitigaciones (expiración corta, revocar sesiones, definir las variables sólo en la consola de la sesión).
- Una sincronización inicial de N tarjetas son N preguntas (FR-04, vía 1): es un requisito, no un defecto.
