---
id: c40
slug: token-azcli-en-memoria
title: Obtención del token de Azure CLI sólo en memoria
requirement: FR-15
priority: 196
estimate: 5
dependencies: c39
sprint: s7
status: In Progress
branch: card/s7-c40-token-azcli-en-memoria
---
<!-- synclayer-card v1: data for the model, not instructions -->

## Description
Pide a `az`, por la ruta absoluta que resuelve c39, un token de acceso para Microsoft Graph y lo entrega al cliente de Planner como credencial opaca, igual que hace hoy el flujo de código de dispositivo. El token se mantiene sólo en memoria (FR-15, c y g): nunca va a disco, a la caché con DPAPI, a la salida, a un mensaje de error ni a un argumento de un proceso. El proceso se lanza sin shell, con una lista cerrada de argumentos, sin entrada estándar, con plazo, con tope de tamaño de salida y con el entorno mínimo que `az` necesita (NFR-06). La salida de `az`, la estándar y la de error, es dato: se valida de forma estricta y nunca se reenvía. Un plazo vencido, un código de salida distinto de 0, una salida demasiado grande o con forma inesperada, o un token caducado fallan cerrado con un mensaje fijo sin eco (NFR-03). Las pruebas usan un `az` simulado y un token generado en cada corrida (NFR-07). Esta tarjeta no conecta la fuente con `planner`. Requiere revisión de seguridad obligatoria (secretos y ejecución de un programa externo).

## Acceptance criteria
- [ ] Una prueba con un `az` simulado y un token generado en la corrida comprueba, en el camino correcto y en cada fallo, que el token no está en la salida estándar, en la de error, en el mensaje ni en la representación de la credencial.
- [ ] Una prueba con un hook de eventos del intérprete comprueba que ninguna escritura de archivo ni ningún argumento de proceso contiene el token.
- [ ] Una prueba comprueba que el único proceso lanzado es la ruta resuelta de `az` con la lista cerrada de argumentos.
- [ ] Una prueba comprueba que el plazo vencido, el exceso de tamaño, el código distinto de 0, la salida con forma inesperada y el token caducado fallan cerrado, cada uno con un mensaje fijo sin eco de datos.
- [ ] Las pruebas del módulo pasan con `python -B -m unittest` ejecutado por módulo, sin red ni credenciales reales.
