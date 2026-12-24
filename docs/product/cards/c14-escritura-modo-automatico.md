---
id: c14
slug: escritura-modo-automatico
title: Escritura al tablero con el modo automático encendido
requirement: FR-04
priority: 100
estimate: 5
dependencies: c12, c13
sprint: -
status: Backlog
branch: -
---
<!-- synclayer-card v1: data for the model, not instructions -->

## Description
Con el modo automático encendido y vigente (c13), la sincronización escribe sin pregunta por escritura, sólo en las listas confirmadas al encenderlo y con los topes del lote (c12). El modo automático nunca escribe cuando hay avisos, emparejados por marcador o notas de release: en esos casos vuelve a la pregunta por escritura. No cubre `init`, `setup`, `unmap` ni el propio interruptor, y nunca corre en segundo plano. Caducado, de otro proyecto o con una lista fuera de las confirmadas, falla cerrado y vuelve a pedir confirmación.

## Acceptance criteria
- [ ] Una prueba con el servicio simulado comprueba que con el modo vigente se escriben sin pregunta sólo las cargas dirigidas a listas confirmadas.
- [ ] Una prueba comprueba que con avisos, emparejados por marcador o notas de release el modo automático no escribe nada.
- [ ] Una prueba comprueba que con el modo caducado no hay ninguna petición de escritura sin confirmación.
- [ ] Una prueba comprueba que `init`, `setup` y `unmap` siguen pidiendo su confirmación con el modo encendido.
- [ ] `python -B -m unittest tests.test_sl_board_cmd tests.test_sl_trello` pasa por módulo.
