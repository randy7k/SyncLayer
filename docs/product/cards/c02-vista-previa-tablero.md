---
id: c02
slug: vista-previa-tablero
title: Vista previa sin red de los campos que saldrían al tablero
requirement: FR-01
priority: 20
estimate: 5
dependencies: -
sprint: s1
status: In Progress
branch: card/s1-c02-vista-previa-tablero
---
<!-- synclayer-card v1: data for the model, not instructions -->

## Description
Módulo puro, sin red, que calcula por tarjeta exactamente los campos permitidos para el tablero: título, estado, puntos, medida de tokens y, si la tarjeta pertenece a una release, la versión y las notas de esa release (FR-01). Nunca incluye el cuerpo, los criterios de aceptación, rutas, ramas ni contenido de otros archivos (FR-02). Se expone con un subcomando de sólo lectura en `tools/sl_cli.py` que imprime esa vista previa. Cubre AC-01 y AC-03.

## Acceptance criteria
- [ ] Una prueba con una tarjeta cuyo cuerpo y criterios llevan texto marcado comprueba que la vista previa lista sólo título, estado, puntos, medida de tokens, versión y notas de release, y que el texto marcado no aparece.
- [ ] Una prueba con un hook de eventos del intérprete (`sys.addaudithook`) comprueba que la vista previa no abre ninguna conexión de red.
- [ ] El subcomando nuevo de `tools/sl_cli.py` no produce eventos de escritura en el hook de eventos del intérprete.
- [ ] Las pruebas del módulo pasan con `python -B -m unittest` ejecutado por módulo.
