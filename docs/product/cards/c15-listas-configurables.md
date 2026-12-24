---
id: c15
slug: listas-configurables
title: Conjunto de listas del tablero configurable por proyecto
requirement: FR-11
priority: 62
estimate: 5
dependencies: c10
sprint: -
status: Backlog
branch: -
---
<!-- synclayer-card v1: data for the model, not instructions -->

## Description
FR-11 enmendado hace configurable por proyecto el conjunto de listas del tablero. Sin configuración propia, el proyecto usa las cinco listas por defecto (Backlog, To do, In progress, Done y Cancelled), una por estado. El usuario puede elegir los nombres y añadir o quitar listas en la configuración del proyecto, junto a la configuración del tablero (`docs/product/board.json`), pero cada estado queda asignado a exactamente una lista configurada. Esta tarjeta define el formato de esa configuración, su validación y los valores por defecto, en un módulo puro sin red ni E/S. Una configuración que deja un estado sin lista o con más de una, que repite un nombre, que trae una clave desconocida o un nombre con caracteres ocultos es inválida: la orden sale con código distinto de 0, con un mensaje fijo sin eco del valor y sin ninguna petición de red (NFR-03). La configuración es un dato del repositorio que puede venir de un tercero: se valida antes de usarla y nunca contiene credenciales. Quitar o renombrar una lista en la configuración nunca produce una petición sobre la lista que ya existe en el tablero. La vista previa de las listas usa exactamente las listas configuradas.

## Acceptance criteria
- [ ] `python -B -m unittest tests.test_sl_boardmap` pasa con una prueba que comprueba que, sin configuración propia de listas, se usan las cinco listas por defecto Backlog, To do, In progress, Done y Cancelled.
- [ ] `python -B -m unittest tests.test_sl_boardmap` pasa con pruebas que aceptan una configuración que cambia nombres, añade una lista o quita una, y que rechazan un estado sin lista, un estado con dos listas, un nombre repetido y una clave desconocida con un motivo fijo.
- [ ] `python -B -m unittest tests.test_sl_board_cmd` pasa con una prueba que comprueba que una configuración inválida sale con código distinto de 0, con mensaje fijo, sin el valor recibido y sin ninguna petición al servicio simulado.
- [ ] `python -B -m unittest tests.test_sl_board_cmd` pasa con una prueba que comprueba que la vista previa sin red lista exactamente las listas configuradas.
- [ ] `python -B -m unittest tests.test_sl_trello` pasa con una prueba que comprueba con el servicio simulado que quitar o renombrar una lista en la configuración no produce ninguna petición sobre la lista que ya existe en el tablero.
