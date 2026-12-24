---
id: c11
slug: mover-tarjeta-lista-estado
title: Mover cada tarjeta del tablero a la lista de su estado
requirement: FR-11
priority: 70
estimate: 5
dependencies: c10
sprint: -
status: Backlog
branch: -
---
<!-- synclayer-card v1: data for the model, not instructions -->

## Description
Con una lista por estado (c10), la sincronización crea cada tarjeta en la lista de su estado y, cuando el estado cambia en el repositorio, la mueve a la lista nueva (cambio de `idList`). El movimiento es una escritura externa y sigue FR-04: aparece en la vista previa con su huella y necesita la confirmación del usuario. Una tarjeta mapeada que está en una lista que no es ninguna de las configuradas se trata como hoy una tarjeta movida: falla cerrado sin escribir. La lectura del tablero recorre las listas configuradas, con los mismos topes y plazos de hoy (NFR-06). Nunca se archiva una tarjeta ni se toca una lista.

## Acceptance criteria
- [ ] Una prueba de `tests/test_sl_trello.py` comprueba con el servicio simulado que una tarjeta nueva se crea en la lista de su estado.
- [ ] Una prueba de `tests/test_sl_trello.py` comprueba que un cambio de estado produce un movimiento a la lista nueva y que, sin confirmación, no hay ninguna petición de escritura.
- [ ] Una prueba de `tests/test_sl_trello.py` comprueba que una tarjeta mapeada en una lista no configurada bloquea la escritura con un motivo fijo.
- [ ] Una prueba comprueba que ninguna petición envía `closed` ni crea, archiva o borra una lista.
- [ ] Repetir la sincronización simulada sin cambios en el repositorio da `sin cambios` y no mueve ninguna tarjeta (FR-08).
