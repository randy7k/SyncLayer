---
id: c38
slug: seleccion-fuente-token-planner
title: Selección explícita de la fuente del token de Planner y aviso fijo de Azure CLI
requirement: FR-15
priority: 192
estimate: 3
dependencies: -
sprint: s7
status: In Progress
branch: card/s7-c38-seleccion-fuente-token-planner
---
<!-- synclayer-card v1: data for the model, not instructions -->

## Description
La fuente del token de Microsoft Graph se elige sólo con la variable de entorno `SYNCLAYER_PLANNER_TOKEN_SOURCE` (FR-15, f). Sin la variable se usa el flujo de código de dispositivo, igual que hoy; con `azcli` se elige Azure CLI; cualquier otro valor falla cerrado con un mensaje fijo sin eco del valor y no cae a ninguna fuente (NFR-03 y supuesto de la sección 8 del PRD). Ningún archivo del repositorio puede elegir la fuente. El lanzador pasa la variable al proceso hijo sólo con el subcomando `planner`. Con `azcli`, las formas de `planner` que consultan, leen o escriben muestran el aviso fijo de que el token de Azure CLI puede tener un alcance de permisos mayor que `Tasks.ReadWrite` (FR-15, k); `planner login` sale con un mensaje fijo y no inicia el flujo de código de dispositivo; `planner logout` no cambia. La vista previa sigue sin red y sin lanzar procesos. En esta tarjeta la fuente queda reconocida pero sin conectar: `planner read` y `planner write` con `azcli` salen con código distinto de 0 y un mensaje fijo de fuente no disponible. Cambia el lanzador, que es un archivo gestionado: se regenera el manifiesto. Requiere revisión de seguridad (autenticación y entrada externa).

## Acceptance criteria
- [ ] Una prueba comprueba que sin la variable se usa el flujo de código de dispositivo, el aviso no sale y no se lanza ningún proceso, aunque archivos del repositorio de prueba (`product.json`, `planner.json`, PRD y configuración del proyecto) traigan una clave o un texto que pretenda elegir la fuente.
- [ ] Una prueba comprueba que con `SYNCLAYER_PLANNER_TOKEN_SOURCE=azcli` la salida de `planner` trae el aviso fijo que nombra `Tasks.ReadWrite`, sin abrir red ni lanzar procesos (hook de eventos del intérprete).
- [ ] Una prueba comprueba que un valor no reconocido sale con código distinto de 0 y un mensaje fijo sin eco del valor, sin red ni procesos.
- [ ] Una prueba comprueba que con `azcli` las formas `planner login`, `planner read` y `planner write` salen con código distinto de 0 y mensaje fijo, sin ninguna petición de red.
- [ ] Una prueba del lanzador comprueba que la variable llega al proceso hijo sólo con el subcomando `planner`.
- [ ] `python -B tools/build_manifest.py --check` sale con 0 y las pruebas de los módulos tocados pasan con `python -B -m unittest` ejecutado por módulo.
