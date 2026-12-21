---
id: c03
slug: correspondencia-tarjetas-tablero
title: Correspondencia entre tarjetas del repositorio y del tablero, e idempotencia
requirement: FR-07
priority: 30
estimate: 3
dependencies: c02
sprint: s1
status: In Progress
branch: card/s1-c03-correspondencia-tarjetas-tablero
---
<!-- synclayer-card v1: data for the model, not instructions -->

## Description
Decidir y documentar dónde se guarda el mapa entre cada tarjeta del repositorio y su tarjeta en el tablero, de forma que una sincronización repetida actualice la misma tarjeta en lugar de duplicarla (FR-07). El mapa no guarda secretos y respeta que el repositorio es público. La vista previa compara el estado del repositorio con lo ya reflejado y dice «sin cambios» cuando no hay nada que escribir, sin preguntar ni escribir (FR-08, AC-04).

## Acceptance criteria
- [ ] La ubicación y el formato del mapa están documentados en `README.md` o en el documento de decisión de `docs/`.
- [ ] Una prueba con un tablero simulado comprueba que repetir la sincronización sin cambios no crea ni duplica tarjetas.
- [ ] Una prueba comprueba que la vista previa dice «sin cambios» cuando el tablero simulado ya refleja el repositorio.
- [ ] Una prueba comprueba que el mapa no contiene la credencial de prueba.
