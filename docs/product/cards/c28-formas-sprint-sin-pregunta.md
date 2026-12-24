---
id: c28
slug: formas-sprint-sin-pregunta
title: Formas de /sl-sprint que la sesión principal ejecuta sin preguntar con el modo vigente
requirement: FR-12
priority: 166
estimate: 8
dependencies: c26, c27
sprint: -
status: Backlog
branch: -
---
<!-- synclayer-card v1: data for the model, not instructions -->

## Description
Cambia la skill de `/sl-sprint` para que, con el modo automático del sprint encendido y vigente, la sesión principal (nunca un subagente) pueda ejecutar sin que el usuario escriba la orden y sin preguntarle estas formas y sólo estas: `add`, `drop`, `set budget`, `set days`, `set branch`, `move` (`todo`, `doing`, `done`, con la medición y el commit que `move doing` ya hace) y `next` para arrancar o retomar una tarjeta en su rama `card/<ID>`. La vigencia se comprueba de nuevo antes de cada forma y de cada commit (NFR-08), y ejecutar una forma no alarga el modo. `set budget` y `set days` sólo van sin pregunta dentro de la cota de c27. Siguen igual las barreras del flujo: árbol limpio antes de escribir en la rama de integración, parada sin reintentos ante cualquier problema de la tarjeta o código de salida distinto de 0, y la prohibición de tocar `docs/product` desde una rama `card/`. La lista cerrada de órdenes de la skill no gana `git push`, borrado o renombrado de ramas ni `--no-verify`; cada commit ejecuta los hooks de git del proyecto y, si un hook falla, el modo para sin reintentar. Cada commit hecho en el modo lleva en su mensaje la marca del modo y la acción; los de `add`, `drop`, `move` y `next` nombran la tarjeta y los de `set` nombran el ajuste y el cambio hecho. Con el modo apagado, vencido o ilegible, la skill, las salidas, los archivos escritos y los mensajes de commit son exactamente los de hoy. La restricción es texto de la skill y permiso de la herramienta, no un sandbox, y la documentación lo dice. Quita preguntas que hoy protegen al usuario: necesita revisión de seguridad antes de integrarse.

## Acceptance criteria
- [ ] Una prueba compara, sobre un proyecto de prueba sin archivo de estado, la salida de `sl_cli sprint` y de sus formas, los archivos escritos y los mensajes de commit con los de antes del cambio.
- [ ] `python -B -m unittest tests.test_commands` pasa con una prueba que comprueba, sobre la lista cerrada de órdenes de la skill, que ninguna orden ejecutable sin preguntar incluye `git push`, borrar o renombrar ramas ni `--no-verify`.
- [ ] Una prueba con git real en un repositorio temporal comprueba que un hook `pre-commit` que falla detiene el commit de una forma automática.
- [ ] Una prueba con git real comprueba que los commits de `add`, `drop`, `move` y `next` llevan la marca del modo, la acción y la tarjeta, que los de `set` llevan la marca, el ajuste y el cambio y ninguna tarjeta, y que con el modo apagado ningún mensaje lleva la marca.
- [ ] Una prueba comprueba que un cambio de `set` dentro de la cota deja un commit con la marca y el cambio, y que uno fuera de la cota no escribe nada sin su propia pregunta.
- [ ] Una prueba comprueba que ejecutar una forma automática no cambia el instante de fin del estado.
- [ ] Una prueba de presencia de frases con mutantes ejecutados comprueba que la skill repite la comprobación de vigencia antes de cada forma y de cada commit y que para sin reintentar ante un código de salida distinto de 0.
- [ ] `python -B tools/build_commands.py --check` y `python -B tools/build_manifest.py --check` salen con 0.
