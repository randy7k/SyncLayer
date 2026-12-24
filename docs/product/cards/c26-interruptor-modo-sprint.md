---
id: c26
slug: interruptor-modo-sprint
title: Orden del usuario para encender y apagar el modo automático del sprint
requirement: FR-12
priority: 162
estimate: 5
dependencies: c25
sprint: -
status: Backlog
branch: -
---
<!-- synclayer-card v1: data for the model, not instructions -->

## Description
Interruptor del modo automático del sprint, por proyecto: una orden que escribe el usuario para encenderlo con la duración que elige (tope de 24 horas) y otra para apagarlo. El asistente nunca lo enciende, lo prolonga ni lo vuelve a encender: la skill del interruptor lleva `disable-model-invocation: true` y la orden de encender no figura en ninguna lista de órdenes que otra skill pueda ejecutar sin preguntar. Encender con una duración mayor de 24 horas, cero o negativa sale con código distinto de 0, con mensaje fijo y sin escribir el estado. Prolongar exige que el usuario lo vuelva a encender; al vencer se apaga solo. La única escritura es el archivo de estado de c25 dentro de `.synclayer/`, con escritura endurecida; con el `.gitignore` de esa carpeta ausente o distinto no se enciende. Encender, apagar y vencer no abren ninguna conexión ni escriben fuera de `.synclayer/`. El estado del sprint muestra si el modo está encendido y hasta cuándo. Las skills dicen que encender este modo no enciende el modo automático del tablero. Quita preguntas que hoy protegen al usuario: necesita revisión de seguridad antes de integrarse.

## Acceptance criteria
- [ ] Una prueba comprueba que encender con una duración mayor de 24 horas, cero o negativa sale con código distinto de 0, con mensaje fijo y sin escribir el estado.
- [ ] Una prueba con un hook de eventos del intérprete comprueba que encender y apagar no abren ninguna conexión y sólo escriben dentro de `.synclayer/`.
- [ ] Una prueba comprueba que con el `.gitignore` de `.synclayer/` ausente o distinto el modo no se enciende y no se escribe nada.
- [ ] `python -B -m unittest tests.test_commands` pasa con una prueba que comprueba que la skill del interruptor lleva `disable-model-invocation: true` y que la orden de encender no figura en la lista cerrada de órdenes de la skill de `/sl-sprint`.
- [ ] Una prueba de presencia de frases con mutantes ejecutados comprueba que las skills dicen que sólo el usuario enciende y prolonga el modo.
- [ ] `python -B tools/build_commands.py --check` y `python -B tools/build_manifest.py --check` salen con 0.
