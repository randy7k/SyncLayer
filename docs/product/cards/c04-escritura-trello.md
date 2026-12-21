---
id: c04
slug: escritura-trello
title: Escritura a Trello con pregunta por escritura, credenciales fuera del repositorio y falla cerrado
requirement: FR-03
priority: 40
estimate: 8
dependencies: c01, c02, c03
sprint: s1
status: In Progress
branch: card/s1-c04-escritura-trello
---
<!-- synclayer-card v1: data for the model, not instructions -->

## Description
Implementar la escritura al tablero de Trello por el medio decidido en c01, sólo en dirección repositorio hacia tablero y sólo con lo que listó la vista previa (FR-03). Cada escritura externa lleva su propia pregunta al usuario (FR-04). Las credenciales se leen de un sitio fuera del repositorio y nunca se imprimen (FR-06). Cada petición tiene plazo y tope de tamaño de respuesta (NFR-06) y la orden falla cerrado ante credenciales ausentes, respuesta inesperada o plazo vencido (NFR-03). Las pruebas usan un servicio simulado, sin red ni credenciales reales (NFR-07). Cubre AC-02, AC-05 y AC-06. Requiere revisión de seguridad obligatoria (peticiones salientes, secretos y entrada externa).

## Acceptance criteria
- [ ] Una prueba con servicio simulado comprueba que sin respuesta afirmativa del usuario no se hace ninguna petición.
- [ ] Una prueba comprueba que con credenciales ausentes, respuesta inesperada o plazo vencido la orden sale con código distinto de 0 y mensaje fijo, sin escribir más.
- [ ] Una prueba comprueba que ninguna salida contiene la credencial de prueba.
- [ ] Una prueba busca la credencial de prueba en el árbol versionado tras una sincronización simulada y no la encuentra.
- [ ] Una prueba comprueba que cada petición lleva plazo y tope de tamaño de respuesta.
- [ ] Las pruebas del módulo pasan con `python -B -m unittest` ejecutado por módulo, sin red.
