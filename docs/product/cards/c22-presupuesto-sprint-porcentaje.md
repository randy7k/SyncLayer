---
id: c22
slug: presupuesto-sprint-porcentaje
title: Presupuesto del sprint como porcentaje de la referencia semanal
requirement: FR-14
priority: 152
estimate: 5
dependencies: c21
sprint: -
status: Backlog
branch: -
---
<!-- synclayer-card v1: data for the model, not instructions -->

## Description
`sprint set budget` acepta además un porcentaje (la sintaxis exacta la fija el plan) y calcula tokens = porcentaje × referencia semanal × días del sprint ÷ 7, con el redondeo que fije el plan. `product.json` guarda sólo la cifra en tokens, como hoy; el porcentaje queda en la configuración del usuario, por proyecto, para que la referencia no se pueda deducir del repositorio, y nunca aparece en un mensaje de commit. Siempre que una salida muestra el porcentaje muestra al lado el equivalente en tokens. Dar el presupuesto directamente en tokens sigue siendo válido, se comporta igual que hoy y no exige referencia. Sin referencia semanal, o sin tope de días en el sprint, la forma en porcentaje se niega con un mensaje fijo, sale con código distinto de 0 y no escribe nada. Un cambio posterior de la referencia o de los días no cambia solo el presupuesto ya guardado, y la salida lo dice. No abre ninguna conexión. Actualiza la skill de `/sl-sprint` y documenta la forma y sus límites en el README.

## Acceptance criteria
- [ ] Una prueba comprueba, con una referencia de prueba y un sprint con tope de días, que fijar un porcentaje guarda en `product.json` un presupuesto igual a porcentaje × referencia × días ÷ 7 con el redondeo del plan.
- [ ] Una prueba comprueba que toda salida que muestra el porcentaje muestra al lado el equivalente en tokens.
- [ ] Una prueba comprueba que fijar el presupuesto en tokens produce la misma salida y el mismo `product.json` que antes del cambio, sin referencia.
- [ ] Una prueba comprueba que sin referencia semanal, o sin tope de días, la forma en porcentaje sale con código distinto de 0, con mensaje fijo y sin escribir.
- [ ] Una prueba con git real en un repositorio temporal comprueba que, tras fijar un presupuesto en porcentaje, `git status` sólo muestra `docs/product/product.json` y que ni ese archivo ni el mensaje de commit contienen la referencia ni el porcentaje.
- [ ] `python -B -m unittest tests.test_commands` pasa y `python -B tools/build_commands.py --check` y `python -B tools/build_manifest.py --check` salen con 0.
