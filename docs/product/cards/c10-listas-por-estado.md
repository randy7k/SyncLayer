---
id: c10
slug: listas-por-estado
title: Configuración del tablero con una lista por estado
requirement: FR-11
priority: 60
estimate: 5
dependencies: -
sprint: -
status: Backlog
branch: -
---
<!-- synclayer-card v1: data for the model, not instructions -->

## Description
Hoy `docs/product/board.json` guarda una sola lista y todas las tarjetas viven en ella. FR-11 pide una lista por estado (Backlog, Todo, Doing, Done y Cancelled, con Done y Cancelled como listas propias). Esta tarjeta amplía el formato de `board.json` para guardar el id de la lista de cada estado, con una versión nueva del esquema y lectura compatible del esquema 1, y adapta `board init`, `board check` y la forma `setup` de la skill para fijar y comprobar las cinco listas. SyncLayer nunca crea, archiva, desarchiva ni borra listas del tablero: el usuario las crea en Trello y SyncLayer sólo guarda sus ids. Sin red salvo las lecturas confirmadas que ya existen (NFR-02).

## Acceptance criteria
- [ ] `python -B -m unittest tests.test_sl_boardmap` pasa con pruebas nuevas que leen y validan el esquema nuevo de `board.json` y rechazan un estado sin lista, una lista repetida y una clave desconocida.
- [ ] `python -B -m unittest tests.test_sl_boardmap` pasa con una prueba que comprueba que un `board.json` de esquema 1 se sigue leyendo.
- [ ] `python -B -m unittest tests.test_sl_board_cmd` pasa con pruebas de `board init` y `board check` sobre las cinco listas, sin abrir red en las formas sin `--confirm`.
- [ ] Una prueba de `tests/test_sl_trello.py` comprueba con el servicio simulado que ninguna petición crea, archiva, desarchiva ni borra una lista.
- [ ] `python -B tools/build_commands.py --check` y `python -B tools/build_manifest.py --check` salen con 0.
