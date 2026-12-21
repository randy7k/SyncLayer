---
id: c05
slug: comando-integracion-tablero
title: Comando de usuario para la integración con el tablero y su documentación
requirement: FR-04
priority: 50
estimate: 5
dependencies: c04
sprint: s1
status: In Progress
branch: card/s1-c05-comando-integracion-tablero
---
<!-- synclayer-card v1: data for the model, not instructions -->

## Description
Skill y comando de usuario para la integración con el tablero, en dos pasos con huella como los demás comandos `/sl-*`: vista previa y, sólo tras la respuesta afirmativa del usuario a la pregunta de cada escritura, la escritura. Documentar la integración en `README.md`, `CLAUDE.md` y `HISTORY.md`, con sus límites y lo no verificado, sin prometer Planner (FR-09). Cubre AC-07 y AC-09.

## Acceptance criteria
- [ ] `python -B tools/build_commands.py --check` sale con 0 tras generar las skills nuevas.
- [ ] `python -B tools/build_manifest.py --check` sale con 0 tras regenerar el manifiesto.
- [ ] Una prueba de presencia de frases comprueba que la skill pregunta por cada escritura con la opción de no escribir primero y ninguna recomendada.
- [ ] Una prueba de documentación comprueba que `README.md` describe la integración, sus límites y lo no verificado, y no promete Planner.
- [ ] `HISTORY.md` trae una entrada de la integración en `[Sin publicar]`.
