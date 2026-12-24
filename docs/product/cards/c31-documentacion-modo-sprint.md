---
id: c31
slug: documentacion-modo-sprint
title: Documentación y límites del modo automático del sprint
requirement: FR-12
priority: 172
estimate: 3
dependencies: c29, c30
sprint: -
status: Backlog
branch: -
---
<!-- synclayer-card v1: data for the model, not instructions -->

## Description
Documenta el modo automático del sprint en el README, en `CLAUDE.md`, en `HISTORY.md` y en la guía `docs/agentes.md`: cómo se enciende y se apaga, la duración y el tope de 24 horas, dónde vive el estado, qué formas van sin pregunta, la cota de `set budget` y `set days`, el commit del trabajo en `card/<ID>`, la marca en los mensajes de commit y qué acciones siguen con su propia pregunta. Dice sus límites sin promesas: la restricción de qué ejecuta el asistente es texto de la skill y permiso de la herramienta, no un sandbox; un reloj adelantado o atrasado puede acortar o alargar el modo; cada commit ejecuta los hooks del repositorio; el modo no vale para Trello ni para la release; y lo no verificado en Claude Code real. Nombra los dos modos automáticos por separado y nunca los mezcla. `docs/agentes.md` es un archivo gestionado y transformado al instalar: no nombra roles y se regenera el manifiesto. Añade a la guía de verificación en real los pasos que el propietario ejecuta para este modo.

## Acceptance criteria
- [ ] Una prueba de documentación comprueba por presencia de frases, con mutantes ejecutados, que el README trae la sección del modo automático del sprint con el tope de 24 horas, la lista de formas sin pregunta, las acciones que siguen con pregunta y la frase de que no es un sandbox.
- [ ] Una prueba de documentación comprueba que la sección no trae promesas ni porcentajes de ahorro y que marca como sin verificar el efecto en Claude Code real.
- [ ] Una prueba comprueba que la documentación dice que encender el modo automático del sprint no enciende el del tablero.
- [ ] `python -B -m unittest tests.test_aliases` pasa y `python -B tools/build_manifest.py --check` sale con 0.
