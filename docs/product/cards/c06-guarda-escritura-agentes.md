---
id: c06
slug: guarda-escritura-agentes
title: Guarda de escritura real para los agentes de documentación y de planes
requirement: FR-10
priority: 110
estimate: 8
dependencies: -
sprint: s3
status: In Progress
branch: card/s3-c06-guarda-escritura-agentes
---
<!-- synclayer-card v1: data for the model, not instructions -->

## Description
Sustituir la restricción por texto del prompt por una guarda `PreToolUse` real en los agentes de documentación y de planes: cablear el modo `planner` de `hooks/agent_guard.py` o un modo nuevo restringido a `HISTORY.md` para el agente de documentación. Documentar en `CLAUDE.md` el efecto dominó: D21 y `Test-FrontmatterHasHooks` sacan al agente con guarda de las copias de proyecto (`PROJECT_COPIES` y `PROJECT_TREE` en `tests/managed_ref.py`), cambian los conteos de agentes con guarda, `assets/brand/src/agents_data.py`, los SVG y la frase de que la restricción es sólo texto del prompt. Requiere revisión de seguridad.

## Acceptance criteria
- [ ] Todo cambio en `hooks/agent_guard.py` empieza con una prueba que falla en `tests/test_agent_guard.py` y termina en verde.
- [ ] `python -B -m unittest tests.test_brand_agents` pasa con los datos de agentes actualizados.
- [ ] `python -B tools/build_manifest.py --check` sale con 0 tras regenerar el manifiesto.
- [ ] Las pruebas de `tests/test_install.py` del modo `-Project` pasan con los conteos nuevos de `tests/managed_ref.py`.
- [ ] `CLAUDE.md` documenta el efecto dominó y retira la frase de que la guarda `planner` no está cableada.
