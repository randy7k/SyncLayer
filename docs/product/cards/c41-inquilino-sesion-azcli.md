---
id: c41
slug: inquilino-sesion-azcli
title: Comprobación del inquilino de la sesión de Azure CLI
requirement: FR-15
priority: 198
estimate: 3
dependencies: c40
sprint: s7
status: In Progress
branch: card/s7-c41-inquilino-sesion-azcli
---
<!-- synclayer-card v1: data for the model, not instructions -->

## Description
Antes de entregar la credencial de Azure CLI, el inquilino de la sesión debe ser igual al de `SYNCLAYER_PLANNER_TENANT` (FR-15, i). La comparación es entre identificadores GUID completos, sin distinguir mayúsculas. Si el inquilino difiere, falta, tiene otra forma o no se puede comprobar, o si la variable no está definida o no es válida, falla cerrado con un mensaje fijo sin eco de ninguno de los dos valores y no se entrega ninguna credencial, de modo que no hay ninguna petición a Microsoft Graph. La comprobación se hace sobre el mismo token que se va a usar, no sobre una consulta aparte que pudiera responder por otra sesión. Requiere revisión de seguridad obligatoria (autenticación).

## Acceptance criteria
- [ ] Una prueba comprueba que con el inquilino igual al de `SYNCLAYER_PLANNER_TENANT`, también si sólo cambian las mayúsculas, se entrega la credencial.
- [ ] Una prueba comprueba que con un inquilino distinto no se entrega ninguna credencial y el error es un mensaje fijo que no contiene ninguno de los dos inquilinos.
- [ ] Una prueba comprueba el mismo fallo cerrado cuando el inquilino falta, tiene forma inválida o no se puede comprobar, y cuando la variable está ausente o es inválida.
- [ ] Una prueba con un mutante ejecutado comprueba que quitar la comparación del inquilino hace fallar las pruebas.
- [ ] Las pruebas del módulo pasan con `python -B -m unittest` ejecutado por módulo, sin red.
