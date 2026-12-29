---
id: c44
slug: documentacion-azcli-planner
title: Documentación de Azure CLI como fuente opcional del token de Planner
requirement: FR-15
priority: 204
estimate: 3
dependencies: c43
sprint: s7
status: In Progress
branch: card/s7-c44-documentacion-azcli-planner
---
<!-- synclayer-card v1: data for the model, not instructions -->

## Description
Documenta en `README.md`, `CLAUDE.md`, `HISTORY.md` y la guía `docs/agentes.md` la fuente de Azure CLI: cómo la elige el usuario con `SYNCLAYER_PLANNER_TOKEN_SOURCE=azcli`, que el flujo de código de dispositivo sigue siendo la fuente por defecto y cómo volver a él. Dice los límites: el alcance del token puede ser mayor que `Tasks.ReadWrite` y SyncLayer no puede reducirlo; la caché propia de Azure CLI queda fuera del control de SyncLayer; SyncLayer no instala Azure CLI ni inicia su sesión; pedir el token puede hacer que `az` abra una conexión propia; y el inquilino debe coincidir con `SYNCLAYER_PLANNER_TENANT`. Marca como no verificado que el token de Azure CLI permita leer y escribir tareas de Planner, y añade a la guía `docs/verificacion-planner-real.md` los pasos para que lo compruebe el propietario con un plan descartable, con su registro vacío. Recoge los límites que deje la revisión de seguridad de c43. Sin promesas y sin datos personales (AC-09 y NFR-05). La guía de agentes es un archivo gestionado: se regenera el manifiesto.

## Acceptance criteria
- [ ] Una prueba de documentación, con mutantes ejecutados, comprueba que `README.md` nombra `SYNCLAYER_PLANNER_TOKEN_SOURCE=azcli`, dice que el flujo de código de dispositivo es la fuente por defecto y que el alcance del token puede ser mayor que `Tasks.ReadWrite`.
- [ ] La misma prueba comprueba que `README.md` dice que SyncLayer no ejecuta `az login`, que no controla la caché de Azure CLI y que el uso real con Planner está sin verificar.
- [ ] Una prueba comprueba que `docs/verificacion-planner-real.md` trae los pasos de la fuente de Azure CLI y sus filas de registro vacías.
- [ ] Una prueba comprueba que `CLAUDE.md` y `HISTORY.md` describen el cambio.
- [ ] `python -B tools/build_manifest.py --check` sale con 0 y las pruebas de documentación pasan con `python -B -m unittest` ejecutado por módulo.
