---
id: c23
slug: sugerencia-referencia-historial
title: Sugerencia de la referencia semanal desde el historial medido, con confirmación
requirement: FR-14
priority: 154
estimate: 5
dependencies: c21
sprint: -
status: Backlog
branch: -
---
<!-- synclayer-card v1: data for the model, not instructions -->

## Description
SyncLayer calcula una sugerencia de la referencia semanal a partir del historial medido: las transcripciones de subagentes que ya lee el reporte de uso, con su lector defensivo y sin proceso hijo. La sugerencia es aproximada y queda por debajo del uso real porque no cuenta la sesión principal; la salida lo dice, y dice también que SyncLayer no puede leer la cuota real del plan. Guardarla va en dos pasos con huella: sin confirmación sólo se muestra, y la skill pregunta con `AskUserQuestion` con la opción de no guardarla primero y ninguna recomendada; sólo tras la respuesta afirmativa del usuario se guarda con la escritura de c21. Un historial ausente, dañado o de esquema desconocido sale con código distinto de 0, con mensaje fijo y sin guardar nada. Calcular y guardar no abren ninguna conexión de red. Lee entrada externa y escribe la configuración del usuario: necesita revisión de seguridad antes de integrarse.

## Acceptance criteria
- [ ] Una prueba comprueba que la sugerencia sale del historial medido de un proyecto de prueba y que su salida dice que es aproximada, que no cuenta la sesión principal y que SyncLayer no puede leer la cuota real del plan.
- [ ] Una prueba con un hook de eventos del intérprete comprueba que calcular la sugerencia no abre ninguna conexión, no lanza ningún proceso y no escribe nada sin la confirmación.
- [ ] Una prueba comprueba que sin la huella de la vista previa, o con una huella distinta, la referencia no se guarda.
- [ ] `python -B -m unittest tests.test_commands` pasa con una prueba de presencia de frases, con mutantes ejecutados, que comprueba que la pregunta trae la opción de no guardarla primero y ninguna recomendada.
- [ ] Una prueba comprueba que con el historial ausente o dañado la orden sale con código distinto de 0, con mensaje fijo y sin guardar.
- [ ] Una prueba con git real comprueba que, tras aceptar una sugerencia en un repositorio temporal, `git status` no muestra ninguna ruta nueva ni modificada.
