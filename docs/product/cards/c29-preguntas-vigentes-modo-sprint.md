---
id: c29
slug: preguntas-vigentes-modo-sprint
title: Acciones que siguen con pregunta propia con el modo automático del sprint encendido
requirement: FR-12
priority: 168
estimate: 5
dependencies: c28
sprint: -
status: Backlog
branch: -
---
<!-- synclayer-card v1: data for the model, not instructions -->

## Description
Fija, en la skill de `/sl-sprint` y en `rules/agentes.md`, lo que el modo automático del sprint no cubre. Aun con el modo encendido y vigente, cada una de estas acciones sigue con su propia pregunta con `AskUserQuestion`, la opción de no hacerlo primero y ninguna recomendada: `start`; `close`; el merge de una rama `card/<ID>` en la rama de integración; el uso por `next` de una rama `card/<ID>` que ya existía con un ID fijado en `product.json`; toda acción de una release (etiqueta, push, GitHub Release, `publish`); el cambio de la referencia semanal de tokens; y toda orden que no sea `add`, `drop`, `set`, `move`, `next` o el commit del trabajo de la tarjeta. El modo nunca vale como confirmación de una escritura a Trello, que sigue las tres vías de FR-04, encendidas aparte. La skill de `/sl-release` no lee el estado del modo. Las formas del modo y el commit del trabajo sólo los ejecuta la sesión principal: ningún encargo a un agente incluye ejecutar una forma de `/sl-sprint` ni una orden de git. `rules/agentes.md` es un archivo gestionado y transformado al instalar: no nombra roles y se regenera el manifiesto. Necesita revisión de seguridad antes de integrarse.

## Acceptance criteria
- [ ] `python -B -m unittest tests.test_commands` pasa con una prueba de presencia de frases, con mutantes ejecutados, que comprueba que `start`, `close`, el merge de `card/<ID>`, el uso de una rama `card/<ID>` preexistente con ID fijado, toda acción de release, el cambio de la referencia semanal y toda orden fuera de la lista siguen con su propia pregunta y la opción de no hacerlo primero.
- [ ] Una prueba de presencia de frases con mutantes ejecutados comprueba que la skill dice que el modo automático del sprint nunca vale como confirmación de una escritura a Trello.
- [ ] Una prueba con el servicio simulado comprueba que, con el modo automático del sprint encendido y vigente, el del tablero apagado y sin respuesta afirmativa, no hay ninguna petición de escritura.
- [ ] Una prueba con mutantes ejecutados comprueba que la skill de `/sl-release` no lee el estado del modo automático del sprint.
- [ ] Una prueba de presencia de frases con mutantes ejecutados comprueba que la skill de `/sl-sprint` y `rules/agentes.md` dicen que sólo la sesión principal ejecuta las formas del modo y el commit del trabajo, y que ningún encargo a un agente incluye una forma de `/sl-sprint` ni una orden de git.
- [ ] `python -B -m unittest tests.test_aliases` pasa y `python -B tools/build_commands.py --check` y `python -B tools/build_manifest.py --check` salen con 0.
