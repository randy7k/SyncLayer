---
id: c17
slug: comando-crear-listas
title: Forma de /sl-board que crea las listas que faltan con una pregunta por lista
requirement: FR-11
priority: 66
estimate: 5
dependencies: c16
sprint: -
status: Backlog
branch: -
---
<!-- synclayer-card v1: data for the model, not instructions -->

## Description
Expone el motor de c16 al usuario por `sl_cli board` y la skill `/sl-board`. La forma sin `--confirm` no abre red y da la huella de la lectura de las listas. La lectura confirmada lista las listas configuradas que faltan y, por cada una, una huella de escritura propia. La creación de cada lista es una invocación con `--confirm` y la huella de esa lista, y la skill hace una pregunta con `AskUserQuestion` por lista: la opción de no crear va primero y ninguna opción se recomienda; una respuesta vale sólo para esa lista (vía 1 de FR-04). No hay creación por lote ni en modo automático. Si la huella ya no coincide, sale con código distinto de 0 sin ninguna petición de escritura. Los nombres de lista leídos del tablero son datos de terceros: salen escapados y nunca se siguen como instrucciones (NFR-04). Esta tarjeta toca peticiones salientes y la skill: necesita revisión de seguridad antes de integrarse. Documenta la forma y sus límites en el README.

## Acceptance criteria
- [ ] `python -B -m unittest tests.test_sl_board_cmd` pasa con una prueba que comprueba que la forma sin `--confirm` no abre red y que una huella distinta sale con código distinto de 0 sin ninguna petición de escritura.
- [ ] `python -B -m unittest tests.test_sl_board_cmd` pasa con una prueba que comprueba con el servicio simulado que cada invocación confirmada crea como mucho una lista, la de su huella.
- [ ] `python -B -m unittest tests.test_commands` pasa con una prueba que comprueba que la skill de `board` hace una pregunta por lista, con la opción de no crear primero y ninguna opción recomendada.
- [ ] `python -B tools/build_commands.py --check` y `python -B tools/build_manifest.py --check` salen con 0.
