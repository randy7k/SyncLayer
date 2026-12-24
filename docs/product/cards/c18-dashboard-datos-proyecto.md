---
id: c18
slug: dashboard-datos-proyecto
title: Datos del Dashboard leídos sólo de los archivos del producto
requirement: FR-13
priority: 102
estimate: 8
dependencies: -
sprint: s2
status: In Progress
branch: card/s2-c18-dashboard-datos-proyecto
---
<!-- synclayer-card v1: data for the model, not instructions -->

## Description
Capa de datos del Dashboard, de sólo lectura y sin página todavía. Arma, sólo desde `docs/product/` (`product.json`, tarjetas y registros de sprint), los cuatro grupos: lo que se está haciendo (tarjetas en curso), lo que ya se hizo (tarjetas terminadas, sprints cerrados y releases), lo que se va a hacer (backlog y siguientes tarjetas) y lo planificado (sprint en planificación y sus tarjetas comprometidas). Arma además el estado del sprint en curso: tokens gastados frente al presupuesto, puntos comprometidos frente a terminados, días usados frente al tope, tarjetas por columna y los problemas que hoy lista el lanzador. Reutiliza los mismos cálculos que `sprint`, `sprint next` y `backlog`, sin duplicarlos, para que las cifras coincidan. Los tokens gastados son los de `measured_tokens`; no mide por su cuenta y dice que la cifra puede estar desfasada. Las releases salen de `releases` de `product.json`. Sobre el tablero de Trello sólo dice si `docs/product/board.json` es válido (configurado o sin configurar), sin leer el tablero, sin leer las variables de credenciales y sin importar el cliente de Trello. Tolera un estado inválido o incompleto (NFR-09): sin `product.json` o con uno inválido lo dice con un mensaje fijo, marca el estado como inválido, entrega sólo lo que pudo validar y nunca lo repara. No escribe nada, no abre red y no lanza procesos. El plan de esta tarjeta decide y justifica cómo vive el Dashboard (página generada en `.synclayer/` o servida por la UI local); las tarjetas c19 y c20 siguen esa decisión.

## Acceptance criteria
- [ ] Una prueba compara, sobre proyectos de prueba con un sprint abierto, uno en planificación, sprints cerrados y releases, las cifras de la capa de datos (tokens gastados y presupuesto, puntos comprometidos y terminados, días usados y tope, tarjetas por columna, tarjetas del backlog, siguiente tarjeta y problemas) con las que imprime `sl_cli` en `sprint`, `sprint next` y `backlog`.
- [ ] Una prueba comprueba que sin sprint abierto la capa dice que no hay sprint en curso y sigue entregando lo hecho, el backlog y lo planificado.
- [ ] Una prueba comprueba que sin `product.json`, o con uno inválido, la capa no lanza, devuelve el mensaje fijo, marca el estado como inválido y no modifica ningún archivo.
- [ ] Una prueba comprueba que con `docs/product/board.json` válido la capa dice configurado, sin él dice sin configurar, y que en ningún caso lee las variables de credenciales de Trello ni importa el cliente de Trello.
- [ ] Una prueba con un hook de eventos del intérprete comprueba que armar los datos no escribe ningún archivo, no abre ninguna conexión y no lanza ningún proceso.
- [ ] El plan de la tarjeta, bajo la carpeta de planes del proyecto, registra la decisión entre página generada y UI local con su justificación.
