---
id: c30
slug: commit-trabajo-tarjeta
title: Commit del trabajo de la tarjeta por el asistente en card/<ID> dentro del modo
requirement: FR-12
priority: 170
estimate: 8
dependencies: c28
sprint: -
status: Backlog
branch: -
---
<!-- synclayer-card v1: data for the model, not instructions -->

## Description
Dentro del modo automático del sprint, encendido y vigente, la sesión principal commitea el trabajo de la tarjeta en su rama `card/<ID>`; hoy sólo el usuario lo commitea a mano. Reglas: sólo la sesión principal y nunca un subagente; sólo en la rama `card/<ID>` de la tarjeta en curso, comprobada contra la salida de `sprint next` justo antes del commit; nunca en la rama de integración ni en otra rama; nunca con rutas bajo `docs/product` (un cambio ahí detiene el commit, sin distinguir mayúsculas); nunca con push ni con `--no-verify`. Cada commit ejecuta los hooks de git del proyecto y, si un hook falla, el modo para sin reintentar. El mensaje lleva la marca del modo, la acción y la tarjeta, con valores que salen sólo de la salida de `sl_cli` y se revalidan. Las órdenes nuevas entran en la lista cerrada del generador de skills y sólo la skill de `/sl-sprint` las admite. La vigencia del modo se comprueba de nuevo antes del commit. Con el modo apagado, vencido o ilegible el asistente no commitea el trabajo y la skill se comporta como hoy. El merge a la rama de integración sigue con su propia pregunta. El plan fija qué rutas entran en el commit y cómo se muestran. Riesgos a tratar en el plan: el commit ejecuta hooks del repositorio y puede incluir archivos que el usuario no revisó. Este cambio necesita su propia revisión de seguridad antes de integrarse, aparte de la del modo.

## Acceptance criteria
- [ ] Una prueba con git real en un repositorio temporal comprueba que el commit queda en la rama `card/<ID>` de la tarjeta en curso con la marca del modo y la tarjeta en su mensaje.
- [ ] Una prueba con git real comprueba que con la rama actual igual a la de integración, o distinta de la `card/<ID>` de la tarjeta en curso, no se hace ningún commit.
- [ ] Una prueba con git real comprueba que un cambio bajo `docs/product` detiene el commit, también con otras mayúsculas en la ruta.
- [ ] Una prueba con git real comprueba que un hook `pre-commit` que falla detiene el commit del trabajo y no hay reintento.
- [ ] `python -B -m unittest tests.test_commands` pasa con una prueba que comprueba que las órdenes nuevas están en la lista cerrada, que ninguna incluye `git push` ni `--no-verify` y que las demás skills las rechazan.
- [ ] Una prueba de presencia de frases con mutantes ejecutados comprueba que con el modo apagado la skill dice que el usuario commitea el trabajo a mano, como hoy.
- [ ] `python -B tools/build_commands.py --check` y `python -B tools/build_manifest.py --check` salen con 0.
