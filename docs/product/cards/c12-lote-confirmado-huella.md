---
id: c12
slug: lote-confirmado-huella
title: Escritura en lote confirmada con una huella del lote exacto
requirement: FR-04
priority: 80
estimate: 8
dependencies: c11
sprint: -
status: Backlog
branch: -
---
<!-- synclayer-card v1: data for the model, not instructions -->

## Description
Segunda vía de confirmación de FR-04: el usuario responde a una sola pregunta sobre un lote exacto de escrituras. La huella del lote ata cada carga (operación, clave, id, lista y campos) de como máximo 20 escrituras (`BATCH_MAX`). Antes de cada escritura se recalcula la carga; ante cualquier deriva entre lo mostrado y lo que se escribiría, el lote se detiene sin escribir más y lo dice con un mensaje fijo. La pregunta del lote tiene la opción de no escribir primero, una opción `Una a una` que vuelve a la pregunta por escritura, y ninguna opción recomendada. El mapa se guarda tras cada escritura, no al final del lote.

## Acceptance criteria
- [ ] Una prueba con el servicio simulado comprueba que un lote confirmado escribe exactamente las N escrituras de su huella.
- [ ] Una prueba comprueba que una deriva en cualquier carga del lote detiene el lote antes de esa escritura y sale con código distinto de 0.
- [ ] Una prueba comprueba que un lote de más de 20 escrituras no se ofrece como lote.
- [ ] Una prueba comprueba que, sin respuesta afirmativa, no hay ninguna petición de escritura.
- [ ] Una prueba de presencia de frases en `tests/test_commands.py` comprueba que la pregunta del lote trae la opción de no escribir primero, la opción `Una a una` y ninguna recomendada.
- [ ] `python -B tools/build_commands.py --check` y `python -B tools/build_manifest.py --check` salen con 0.
