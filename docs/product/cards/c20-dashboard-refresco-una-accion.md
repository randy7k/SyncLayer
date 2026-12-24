---
id: c20
slug: dashboard-refresco-una-accion
title: Acción única del usuario para generar y refrescar el Dashboard
requirement: FR-13
priority: 106
estimate: 5
dependencies: c18, c19
sprint: s2
status: In Progress
branch: card/s2-c20-dashboard-refresco-una-accion
---
<!-- synclayer-card v1: data for the model, not instructions -->

## Description
Expone el Dashboard al usuario con una sola acción: una única orden que genera la página o, si el plan de c18 eligió la UI local, una única recarga de la página. Tras cambiar el estado de una tarjeta, esa acción muestra el estado nuevo sin ningún otro paso. Si genera una página, la única ruta que escribe está dentro de la carpeta ignorada `.synclayer/` del proyecto, con la misma escritura endurecida que ya usa `release notes` (destino propio con marcador, sin enlaces, temporal y reemplazo); con el `.gitignore` de `.synclayer/` ausente o distinto del esperado no escribe nada y lo dice con un mensaje fijo. Nunca escribe, borra ni renombra nada bajo `docs/product/` ni en un archivo versionado, no cambia `product.json` ni las tarjetas, no abre ninguna conexión hacia fuera de la máquina y no lanza procesos. Con un estado del producto inválido no falla (NFR-09). Documenta en el README el Dashboard, cómo refrescarlo, sus límites y lo no verificado. Escribe un archivo y muestra entrada externa: necesita revisión de seguridad antes de integrarse.

## Acceptance criteria
- [ ] Una prueba comprueba que, tras cambiar el estado de una tarjeta en un proyecto de prueba, una única orden (o una única petición de la página, si la sirve la UI local) muestra el estado nuevo sin ningún otro paso.
- [ ] Una prueba con un hook de eventos del intérprete comprueba que generar o refrescar el Dashboard no abre ninguna conexión hacia fuera de la máquina, no lanza ningún proceso y sólo escribe dentro de `.synclayer/`.
- [ ] Una prueba compara los hashes de `docs/product/` antes y después y comprueba con git real, en un repositorio temporal, que `git status` no muestra rutas nuevas ni modificadas.
- [ ] Una prueba comprueba que con el `.gitignore` de `.synclayer/` ausente o distinto no se escribe ninguna página y sale el mensaje fijo.
- [ ] Una prueba comprueba que con `product.json` ausente o inválido la acción no falla y muestra el estado como inválido.
- [ ] `python -B tools/build_commands.py --check` y `python -B tools/build_manifest.py --check` salen con 0.
