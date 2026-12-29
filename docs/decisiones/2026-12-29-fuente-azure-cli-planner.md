# Decisión: Azure CLI como fuente del token de Planner (tarjetas c38 a c43, FR-15)

Fecha: 2026-12-29. Estado: registro de la revisión de seguridad del recorrido completo. Referencias: FR-15 del PRD enmendado (`docs/product/PRD.md`) y tarjetas c38 a c43 del sprint s7 (`docs/product/cards/`).

## Contexto

La integración con Planner (nota `2026-12-27-integracion-planner.md`) obtiene la sesión por el flujo de código de dispositivo con una caché cifrada. Algunos inquilinos bloquean ese flujo o el usuario ya tiene sesión de Azure CLI. FR-15 se enmendó para admitir Azure CLI como fuente del token. Esta nota registra la Revision de seguridad de la fuente de Azure CLI: el recorrido completo de c38 a c43. Nada se ha comprobado contra un Azure CLI, un Graph o un Claude Code reales.

## Decisión

Azure CLI es una fuente OPCIONAL y explícita. Convive con el flujo de código de dispositivo y no lo reemplaza: la fuente se elige con SYNCLAYER_PLANNER_TOKEN_SOURCE=azcli; sin esa variable, nada cambia.

- El token vive sólo en memoria: no se escribe en la caché ni en disco.
- `az` se resuelve a una ruta absoluta fuera del cwd, del proyecto y del clon (c39).
- Se lanza sin shell propio, con entorno mínimo y la carpeta del sistema obtenida por `GetSystemDirectoryW` (c40, y el endurecimiento A1 de c43).
- El inquilino de la sesión y el claim `tid` se comprueban sobre el mismo token antes de entregarlo (c41). Es una comprobacion de coherencia, no de autenticidad: ver límites.
- Sin sesión de Azure CLI el error es fijo; nunca se ejecuta `az login` ni se abre un flujo de código de dispositivo (c42).
- Cableado en `planner read` y `planner write` (c43): aviso fijo de que el alcance del token puede ser mayor que `Tasks.ReadWrite`, guarda de los `settings` del proyecto y de sus ancestros, y huella que incluye la fuente.

## Revisión

`hector` revisó el recorrido completo en varias rondas; `salomon` revisó cada tarjeta y el cambio de c43. Resultado final: sin hallazgos Critical ni High abiertos, y ningún Medium abierto. Quedan Low y los límites aceptados de abajo.

## Límites aceptados (todos sin verificar donde corresponde)

- La guarda de `settings` es heurística: no ve configuración de usuario o gestionada, hooks ni variables ya cargadas. Que Claude Code aplique el bloque `env` de un `settings` versionado está sin verificar.
- `planner write` lanza `az` y hace GET antes de comparar su huella. La barrera es la pregunta de la skill; la huella no es una confirmación del usuario.
- La comprobación de inquilino es una comprobacion de coherencia, no de autenticidad: el tenant, el `tid` y el token salen del mismo JSON de `az`; otra cuenta del mismo inquilino pasa.
- El token de `az` puede tener más alcance que `Tasks.ReadWrite` o no traer ese permiso (un 403 es posible).
- Otros procesos del mismo usuario, la herramienta de shell del modelo incluida, pueden pedir el token a `az` directamente.
- Hay ventanas entre comprobar y usar: resolución de `az`, `settings` y asignación al Job Object.
- Un perfil en UNC se acepta. `AZURE_CONFIG_DIR` y los proxies no se pasan a `az`.
- El token queda en objetos inmutables de Python hasta que lo recoja el recolector.
- Sin verificar: Azure CLI real, la forma de su salida, el claim `tid`, los marcadores de «sin sesión», los prompts con stdin cerrado, Graph, Claude Code real y la rama POSIX.

## Mitigaciones opcionales

- Reglas `permissions.ask` sobre `*az login*` y `*get-access-token*`: heurística esquivable, sin verificar.
- El usuario inicia la sesión de `az` en una consola propia, fuera de Claude Code.

## Consecuencias

- La documentación de usuario de esta fuente es la tarjeta c44.
- Las skills y reglas nuevas sólo llegan a `~/.claude` al reinstalar con `install.ps1`.
