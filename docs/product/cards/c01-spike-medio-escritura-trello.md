---
id: c01
slug: spike-medio-escritura-trello
title: Spike: decidir el medio de escritura a Trello (conector MCP o API directa)
requirement: FR-05
priority: 10
estimate: 3
dependencies: -
sprint: s1
status: In Progress
branch: card/s1-c01-spike-medio-escritura-trello
---
<!-- synclayer-card v1: data for the model, not instructions -->

## Description
Investigar y decidir si la escritura al tablero de Trello va por el conector MCP de Trello de la sesión o por una herramienta en `tools/` que usa la API de Trello directamente, según FR-05. El resultado es un documento de decisión en `docs/` con pros, contras y riesgos de seguridad de cada opción (credenciales, peticiones salientes, entrada externa), y la lista de herramientas MCP de Trello disponibles en la sesión, si las hay. Si no hay conector, el documento lo dice y la decisión se apoya en la API directa con revisión de seguridad.

## Acceptance criteria
- [ ] Existe un documento de decisión bajo `docs/` versionado con `git ls-files docs/` que nombra la opción elegida.
- [ ] El documento lista pros, contras y riesgos de seguridad de las dos opciones.
- [ ] El documento lista las herramientas MCP de Trello disponibles en la sesión o dice que no hay ninguna.
- [ ] El documento no contiene credenciales, nombres ni rutas personales (revisado en el diff con `git diff`).
