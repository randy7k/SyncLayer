---
id: c19
slug: dashboard-pagina-escapada
title: Página del Dashboard con salida escapada y sin recursos externos
requirement: FR-13
priority: 104
estimate: 5
dependencies: c18
sprint: s2
status: In Progress
branch: card/s2-c19-dashboard-pagina-escapada
---
<!-- synclayer-card v1: data for the model, not instructions -->

## Description
Presentación del Dashboard a partir de los datos de c18, en la forma que decidió su plan (página generada o servida por la UI local). Muestra los cuatro grupos, el estado del sprint en curso, el aviso de estado inválido, el aviso de que los tokens gastados pueden estar desfasados y la línea del tablero (configurado o sin configurar). Los títulos y textos de las tarjetas pueden venir de un tercero: son datos, se muestran escapados y nunca se interpretan (marcado HTML, caracteres de control y bidi). La página no lleva scripts en línea, estilos en línea ni recursos externos; si la sirve la UI local sigue sus reglas (sólo `127.0.0.1`, cabeceras de seguridad, salida con `textContent`). La función que produce la página es pura: no escribe, no abre red y no lanza procesos. No ofrece ninguna acción de edición (mover, añadir, quitar o cancelar tarjetas, abrir o cerrar sprints). Muestra texto de terceros: necesita revisión de seguridad antes de integrarse.

## Acceptance criteria
- [ ] Una prueba comprueba que una tarjeta de prueba cuyo título lleva marcado HTML, caracteres de control y caracteres bidi sale escapada en la página y no como marcado.
- [ ] Una prueba estática comprueba que la página no lleva scripts ni estilos en línea, atributos de evento ni URLs externas, y que el código de la página no importa módulos de procesos.
- [ ] Una prueba comprueba que la página trae los cuatro grupos, el estado del sprint en curso y, con un estado inválido, el mensaje fijo en lugar de las cifras que no se pudieron validar.
- [ ] Una prueba comprueba que la página no contiene formularios ni controles que cambien el estado del producto.
- [ ] `python -B -m unittest tests.test_ui_static` pasa (los archivos nuevos siguen ASCII y sin caracteres ocultos).
