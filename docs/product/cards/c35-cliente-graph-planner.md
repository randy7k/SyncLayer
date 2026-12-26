---
id: c35
slug: cliente-graph-planner
title: Cliente de Microsoft Graph para tareas de Planner con falla cerrado
requirement: FR-09
priority: 186
estimate: 8
dependencies: c32, c33
sprint: s5
status: In Progress
branch: card/s5-c35-cliente-graph-planner
---
<!-- synclayer-card v1: data for the model, not instructions -->

## Description
Entrega 1 de Planner. Cliente en `tools/` que usa la API de Microsoft Graph directamente, sólo con biblioteca estándar (FR-09, d; NFR-01), para leer las tareas del bucket configurado y crear o actualizar una tarea, sólo en dirección repositorio hacia Planner y sólo con las cargas del códec de c32 (FR-09, a y b). Host fijo, TLS verificado, sin redirecciones, plantillas de ruta cerradas, plazo y tope de tamaño de respuesta por petición (NFR-06). Las actualizaciones usan el ETag de la tarea; ante un conflicto de ETag (HTTP 412 o 409) o un 401 falla cerrado sin reintentar: no escribe nada más, sale con código distinto de 0 y un mensaje fijo sin eco de datos (FR-16, e; NFR-03). Motor de un paso por escritura que exige una confirmación con huella de esa escritura (FR-16, f): sin ella no hay petición de escritura. Nunca escribe en `docs/product/` salvo el mapa tarjeta-tarea, y sólo identificadores. Es independiente de Trello: no importa ni lee la configuración de Trello (FR-09, c). Las pruebas simulan el servicio, sin red ni credenciales reales (NFR-07). Requiere revisión de seguridad obligatoria (peticiones salientes, tokens y entrada externa).

## Acceptance criteria
- [ ] Una prueba con servicio simulado comprueba que, ante una respuesta HTTP 412, 409 o 401, el cliente no hace ninguna escritura más, sale con código distinto de 0 y da un mensaje fijo sin eco de datos, para cada uno de los tres códigos.
- [ ] Una prueba comprueba que sin confirmación con la huella de la escritura no hay ninguna petición de escritura al servicio simulado.
- [ ] Una prueba comprueba que un texto marcado en el título de una tarea del plan simulado no aparece en ningún archivo de `docs/product/` y que el mapa sólo cambia con identificadores.
- [ ] Una prueba comprueba que cada petición lleva plazo y tope de tamaño de respuesta y que el cliente no importa el módulo de Trello.
- [ ] Una prueba con un hook de eventos del intérprete comprueba que las pruebas no abren conexiones fuera de la máquina.
- [ ] Las pruebas del módulo pasan con `python -B -m unittest` ejecutado por módulo, sin red.
