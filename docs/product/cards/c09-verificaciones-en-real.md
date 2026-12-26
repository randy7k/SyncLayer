---
id: c09
slug: verificaciones-en-real
title: Seguimiento de las verificaciones en real del propietario (V6, V7, V8 y G1)
requirement: FR-10
priority: 140
estimate: 2
dependencies: -
sprint: s3
status: In Progress
branch: card/s3-c09-verificaciones-en-real
---
<!-- synclayer-card v1: data for the model, not instructions -->

## Description
Tarjeta de seguimiento de las verificaciones en real que ejecuta el propietario según `docs/verificacion-en-real.md`: V6 (`/sl-clear` con `/clear`), V7 (reinstalación), V8 (producto y release) y G1 (efecto en Claude Code real). Cada verificación queda anotada en el registro de la guía con su resultado. Las marcas «sin verificar» de la documentación sólo se cambian después, con el registro anotado.

## Acceptance criteria
- [ ] El registro de `docs/verificacion-en-real.md` tiene anotadas las filas de V6.
- [ ] El registro de `docs/verificacion-en-real.md` tiene anotadas las filas de V7.
- [ ] El registro de `docs/verificacion-en-real.md` tiene anotadas las filas de V8.
- [ ] El registro de `docs/verificacion-en-real.md` tiene anotado el resultado de G1.
- [ ] `python -B -m unittest tests.test_phase12_verif tests.test_phase13b_verif` pasa tras anotar el registro.
