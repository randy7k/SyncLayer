---
id: c37
slug: comando-planner
title: Comando, skill y documentación de la integración con Planner
requirement: FR-09
priority: 190
estimate: 8
dependencies: c36
sprint: s6
status: In Progress
branch: card/s6-c37-comando-planner
---
<!-- synclayer-card v1: data for the model, not instructions -->

## Description
Entrega 2 de Planner: empieza sólo tras la aprobación del propietario al cerrar la entrega 1 (FR-09, e). Forma del lanzador y skill de usuario para reflejar las tarjetas en Planner: vista previa sin red, lectura confirmada con su pregunta y una pregunta con `AskUserQuestion` por cada escritura (crear o actualizar una tarea), con la opción de no escribir primero y ninguna recomendada (FR-16, f; vía 1 de FR-04). Sin lote ni modo automático del tablero, y el modo automático del sprint nunca vale como confirmación. Configurar o usar Planner no cambia la configuración ni el comportamiento de Trello (FR-09, c). El mapa tarjeta-tarea lo commitea la skill con una lista cerrada de órdenes de git. Documenta la integración en `README.md`, `CLAUDE.md`, `HISTORY.md` y la guía `docs/agentes.md`: sus límites (Planner no distingue una tarea hecha de una cancelada, 3000 tareas activas por plan, un solo bucket, el código de usuario pasa por el contexto del modelo, la caché sólo existe en Windows) y lo no verificado, sin promesas (AC-09). Archivos gestionados nuevos: se regeneran las skills y el manifiesto y se actualizan los conteos. Requiere revisión de seguridad obligatoria (escrituras a un servicio externo).

## Acceptance criteria
- [ ] Una prueba de la skill comprueba por presencia de frases, con mutantes ejecutados, que cada escritura a Planner lleva su propia pregunta con la opción de no escribir primero y ninguna recomendada, y que no ofrece lote ni modo automático.
- [ ] Una prueba con servicio simulado comprueba que con el modo automático del sprint encendido y sin respuesta afirmativa no hay ninguna petición de escritura a Planner.
- [ ] Una prueba comprueba que configurar Planner no cambia `docs/product/board.json` ni el mapa del tablero de Trello.
- [ ] Una prueba de documentación comprueba que `README.md` describe la integración con Planner, dice que Planner no distingue una tarea hecha de una cancelada y marca lo no verificado, sin promesas.
- [ ] `python -B tools/build_commands.py --check` y `python -B tools/build_manifest.py --check` salen con 0.
