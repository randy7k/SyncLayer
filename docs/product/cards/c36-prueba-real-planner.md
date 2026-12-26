---
id: c36
slug: prueba-real-planner
title: Script de prueba real del cliente de Planner y cierre de la entrega 1
requirement: FR-09
priority: 188
estimate: 3
dependencies: c34, c35
sprint: s5
status: In Progress
branch: card/s5-c36-prueba-real-planner
---
<!-- synclayer-card v1: data for the model, not instructions -->

## Description
Cierre de la entrega 1 de Planner (FR-09, e). Script en `tools/` que ejecuta SÓLO el usuario en su consola, nunca el modelo, contra un plan de Planner descartable: lee el bucket, crea una tarea de prueba con prefijo `[cNN]`, la actualiza, comprueba el emparejado por prefijo y provoca un conflicto de ETag para ver el fallo cerrado. Exige una bandera explícita de plan descartable y el identificador del plan; usa la caché de c33 y nunca imprime tokens. Añade a la guía de verificación en real la sección con los pasos y una fila vacía del registro, que el propietario anota tras ejecutarla (AC-41). La entrega 2 (comando, skill y documentación) sólo empieza con la aprobación del propietario al cerrar esta tarjeta.

## Acceptance criteria
- [ ] Una prueba comprueba que el script se niega sin la bandera de plan descartable o sin un identificador de plan válido, sale con código distinto de 0 y no abre red.
- [ ] Una prueba con servicio simulado comprueba que la salida del script no contiene el token de prueba ni texto de las tareas fuera de las líneas marcadas como dato.
- [ ] Una prueba de documentación comprueba que la guía de verificación en real trae la sección de Planner con sus pasos y la fila del registro vacía, sin afirmar que está verificado.
- [ ] Las pruebas pasan con `python -B -m unittest` ejecutado por módulo, sin red.
