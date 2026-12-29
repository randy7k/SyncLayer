---
id: c42
slug: error-sin-sesion-azcli
title: Error fijo sin sesión de Azure CLI y sin iniciar ninguna sesión
requirement: FR-15
priority: 200
estimate: 2
dependencies: c40
sprint: s7
status: In Progress
branch: card/s7-c42-error-sin-sesion-azcli
---
<!-- synclayer-card v1: data for the model, not instructions -->

## Description
Sin una sesión de Azure CLI, o con una sesión caducada que `az` no puede renovar sin intervención del usuario, el resultado es un mensaje fijo propio que dice que falta la sesión y que la inicia el usuario por su cuenta (FR-15, j). SyncLayer nunca ejecuta `az login` en nombre del usuario, nunca cae al flujo de código de dispositivo y nunca reintenta. El motivo se distingue del resto de los fallos de `az` sin reenviar ni citar su salida; si no se puede distinguir con seguridad, se usa el mensaje fijo de fallo general de c40. El proceso se lanza de forma que `az` no pueda pedir datos ni abrir un inicio de sesión interactivo.

## Acceptance criteria
- [ ] Una prueba con un `az` simulado sin sesión comprueba que el error es el mensaje fijo de sesión ausente, sin ningún texto de la salida de `az`.
- [ ] Una prueba con un hook de eventos del intérprete comprueba que nunca se lanza `az login`, que `az` se lanza una sola vez y que no se inicia el flujo de código de dispositivo.
- [ ] Una prueba comprueba que un fallo de `az` no reconocido da el mensaje fijo de fallo general y no el de sesión ausente.
- [ ] Las pruebas del módulo pasan con `python -B -m unittest` ejecutado por módulo, sin red.
