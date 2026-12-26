---
id: c08
slug: history-secciones-versionadas
title: HISTORY.md con secciones versionadas sin romper las pruebas de documentación
requirement: FR-10
priority: 130
estimate: 5
dependencies: -
sprint: s3
status: In Progress
branch: card/s3-c08-history-secciones-versionadas
---
<!-- synclayer-card v1: data for the model, not instructions -->

## Description
Permitir que `HISTORY.md` tenga secciones versionadas (`## [X.Y.Z] - AAAA-MM-DD`) además de `## [Sin publicar]` sin romper las pruebas de documentación que hoy leen sólo `[Sin publicar]`. Ajustar la lectura de esas pruebas para que busquen la entrada en la sección que corresponda, con mutantes ejecutados que comprueben que la prueba sigue fallando cuando falta la entrada.

## Acceptance criteria
- [ ] Las pruebas de documentación que leían sólo `[Sin publicar]` pasan con `python -B -m unittest` ejecutado por módulo sobre un `HISTORY.md` con al menos una sección versionada.
- [ ] Cada prueba ajustada trae un mutante ejecutado que quita la entrada esperada y hace fallar la prueba.
- [ ] `python -B -m unittest tests.test_rename` pasa tras el cambio.
