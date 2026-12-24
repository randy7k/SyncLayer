---
id: c27
slug: cota-set-modo-sprint
title: Cota de set budget y set days dentro del modo automático del sprint
requirement: FR-12
priority: 164
estimate: 3
dependencies: c25
sprint: -
status: Backlog
branch: -
---
<!-- synclayer-card v1: data for the model, not instructions -->

## Description
`set budget` y `set days` pueden subir lo que protege la barrera de presupuesto y de tope de días de `move doing`; por eso, dentro del modo automático del sprint, sus cambios están acotados. El plan de esta tarjeta define la cota (valores y cómo se mide) y `sl_cli` ofrece una comprobación de sólo lectura que dice si un cambio propuesto cae dentro o fuera de ella, a partir del estado vigente del sprint. Fuera de la cota el cambio vuelve a necesitar su propia pregunta y no se escribe nada sin ella. La barrera de `move doing` no cambia: sigue negándose con el presupuesto vigente agotado o el tope de días vigente vencido. Con el modo apagado `set` se comporta exactamente como hoy. Toca una barrera de proceso: necesita revisión de seguridad antes de integrarse.

## Acceptance criteria
- [ ] Una prueba comprueba, con los valores de la cota del plan, que un cambio de `set budget` o `set days` dentro de la cota se clasifica como permitido y uno fuera de la cota como no permitido.
- [ ] Una prueba comprueba que la comprobación de la cota no escribe `product.json` ni ningún otro archivo.
- [ ] Una prueba comprueba que, con el modo encendido, `move doing` sigue negándose con el presupuesto vigente agotado o el tope de días vigente vencido.
- [ ] Una prueba comprueba que con el modo apagado la salida y los archivos escritos de `sprint set` son idénticos a los de antes del cambio.
- [ ] El plan de la tarjeta, bajo la carpeta de planes del proyecto, define la cota con sus valores.
