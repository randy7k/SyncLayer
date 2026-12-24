---
id: c13
slug: interruptor-modo-automatico
title: Interruptor del modo automático del tablero
requirement: FR-04
priority: 90
estimate: 5
dependencies: c10
sprint: -
status: Backlog
branch: -
---
<!-- synclayer-card v1: data for the model, not instructions -->

## Description
Tercera vía de confirmación de FR-04, parte del interruptor: sólo el usuario enciende el modo automático, por proyecto, con vigencia de 12 horas y limitado a las listas que confirma al encenderlo. El interruptor va en dos pasos con huella y pregunta propia (la opción de no encender primero, ninguna recomendada) y nunca se enciende en modo automático. El estado del interruptor se guarda fuera de los archivos versionados (por ejemplo en `.synclayer/`, con su `.gitignore` exacto) y caduca solo. Apagarlo es de un paso. `board` sin argumento muestra si está encendido, hasta cuándo y para qué listas, sin abrir red.

## Acceptance criteria
- [ ] Una prueba comprueba que encender el modo exige la huella de la vista previa y no escribe nada con una huella distinta.
- [ ] Una prueba comprueba que el modo caduca a las 12 horas con un reloj inyectado.
- [ ] Una prueba comprueba que el estado del interruptor no se escribe bajo `docs/product` ni en otro archivo versionado.
- [ ] Una prueba comprueba que el estado de un proyecto no vale para otro proyecto.
- [ ] Una prueba de presencia de frases en `tests/test_commands.py` comprueba que la pregunta de encendido trae la opción de no encender primero y ninguna recomendada.
- [ ] `python -B tools/build_commands.py --check` y `python -B tools/build_manifest.py --check` salen con 0.
