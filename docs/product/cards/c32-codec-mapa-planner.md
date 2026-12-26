---
id: c32
slug: codec-mapa-planner
title: Códec de tareas de Planner y mapa tarjeta-tarea
requirement: FR-16
priority: 180
estimate: 5
dependencies: -
sprint: s5
status: In Progress
branch: card/s5-c32-codec-mapa-planner
---
<!-- synclayer-card v1: data for the model, not instructions -->

## Description
Entrega 1 de Planner (FR-09, e). Módulo puro, sólo biblioteca estándar, sin E/S, red, procesos ni entorno, que convierte una fila de la vista previa (FR-01) en la carga de una tarea de Planner y valida el mapa tarjeta-tarea. El título de la tarea empieza por el prefijo `[cNN]` con la clave de la tarjeta; el avance se expresa con `percentComplete`; una tarjeta cancelada sale como completada (`percentComplete` 100) y conserva el prefijo. Sólo salen los campos de la vista previa y ningún otro dato de la tarjeta (FR-02). El mapa tarjeta-tarea es un archivo versionado bajo `docs/product/`, separado del mapa del tablero de Trello, con formato exacto: por clave de tarjeta, sólo el identificador de su tarea de Planner, nunca credenciales ni texto de Planner; el analizador falla cerrado ante cualquier desviación con un mensaje fijo sin eco de datos. Incluye el emparejado por prefijo `[cNN]` y por mapa para que una sincronización repetida actualice la misma tarea en lugar de duplicarla, y la idempotencia: sin diferencias no hay acciones (FR-09, f). Todas las tareas van a un solo bucket del plan. Respeta los límites de Planner de la sección 7 del PRD.

## Acceptance criteria
- [ ] Una prueba comprueba que la carga de una tarea lleva el prefijo `[cNN]` en el título y sólo los campos de la vista previa, con una tarjeta cuyo cuerpo y criterios llevan texto marcado que no aparece en la carga.
- [ ] Una prueba comprueba que una tarjeta cancelada sale con `percentComplete` 100 y conserva el prefijo `[cNN]`.
- [ ] Una prueba comprueba que el analizador del mapa rechaza claves desconocidas, identificadores mal formados, texto de Planner y claves repetidas con un mensaje fijo sin eco del valor.
- [ ] Una prueba con un plan simulado comprueba que repetir la sincronización sin cambios no propone crear ni actualizar ninguna tarea y dice que no hay cambios.
- [ ] Una prueba con un hook de eventos del intérprete comprueba que el módulo no abre archivos, red ni procesos.
- [ ] Las pruebas del módulo pasan con `python -B -m unittest` ejecutado por módulo, sin red.
