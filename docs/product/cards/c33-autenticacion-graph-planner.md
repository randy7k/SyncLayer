---
id: c33
slug: autenticacion-graph-planner
title: Autenticación con Microsoft Graph por código de dispositivo y caché cifrada
requirement: FR-15
priority: 182
estimate: 8
dependencies: -
sprint: s5
status: In Progress
branch: card/s5-c33-autenticacion-graph-planner
---
<!-- synclayer-card v1: data for the model, not instructions -->

## Description
Entrega 1 de Planner. Módulo en `tools/` que implementa el flujo de código de dispositivo delegado de Microsoft Graph con el permiso `Tasks.ReadWrite` y ningún otro (FR-15, a). El refresh token se guarda cifrado con DPAPI fuera del repositorio y fuera de la carpeta de configuración de Claude Code, en la ubicación que fija FR-15; fuera de Windows, sin DPAPI, la autenticación falla cerrado (FR-15, b). Ni el refresh token, ni el token de acceso, ni el `device_code` se escriben nunca en el repositorio, en un archivo versionado, en la salida de una orden ni en el chat (FR-15, c). Dos pasos separables: el primero pide el código y sólo devuelve el código de usuario y el enlace de verificación; el segundo sondea con un tope propio menor que el plazo del lanzador. Cada petición tiene plazo y tope de tamaño de respuesta (NFR-06) y falla cerrado con mensaje fijo sin eco de datos (NFR-03). Sólo biblioteca estándar (NFR-01). Las pruebas simulan el servicio y la protección DPAPI, sin red ni credenciales reales (NFR-07). Requiere revisión de seguridad obligatoria (autenticación, secretos y peticiones salientes).

## Acceptance criteria
- [ ] Una prueba con servicio simulado comprueba que la petición del código pide sólo el permiso `Tasks.ReadWrite`.
- [ ] Una prueba comprueba que ninguna salida, mensaje ni archivo del árbol versionado contiene el refresh token, el token de acceso ni el `device_code` de prueba.
- [ ] Una prueba comprueba que la caché escrita está cifrada (no contiene el refresh token de prueba en claro) y que, sin DPAPI disponible, la autenticación sale con código distinto de 0 y mensaje fijo sin escribir nada.
- [ ] Una prueba con reloj inyectado comprueba que el sondeo del segundo paso se detiene en su tope, menor que `RUN_TIMEOUT` del lanzador, y sale con código distinto de 0.
- [ ] Una prueba comprueba que cada petición lleva plazo y tope de tamaño de respuesta, y que una respuesta inesperada falla cerrado con mensaje fijo.
- [ ] Las pruebas del módulo pasan con `python -B -m unittest` ejecutado por módulo, sin red.
