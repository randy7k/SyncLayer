---
id: c21
slug: referencia-semanal-tokens
title: Referencia semanal de tokens del usuario, fuera del repositorio
requirement: FR-14
priority: 150
estimate: 5
dependencies: -
sprint: -
status: Backlog
branch: -
---
<!-- synclayer-card v1: data for the model, not instructions -->

## Description
Almacén de la referencia semanal de tokens: un solo número por usuario, guardado en la configuración propia del usuario y nunca en un archivo versionado. Incluye la lectura validada (falla cerrado: ausente, ilegible, enlazada o de forma inválida cuenta como sin referencia), la escritura endurecida y la forma con la que el usuario la fija o la quita a mano. Ningún archivo del repositorio (`product.json`, PRD, tarjetas, `board.json`, configuración del proyecto) puede fijarla ni cambiarla: sólo se lee de la configuración del usuario. Siempre que SyncLayer muestra la referencia dice que no puede leer la cuota real del plan del usuario. Fijarla y mostrarla no abren ninguna conexión de red. El plan fija dónde vive exactamente, su formato, sus topes y la sintaxis de la orden. Es un dato del usuario (NFR-05) y entrada externa: necesita revisión de seguridad antes de integrarse.

## Acceptance criteria
- [ ] Una prueba comprueba que, tras fijar la referencia a mano en un repositorio temporal, `git status` no muestra ninguna ruta nueva ni modificada y la referencia no aparece en ningún archivo del proyecto.
- [ ] Una prueba comprueba que un `product.json`, un PRD o una configuración de proyecto con una clave que pretende fijar la referencia no la cambian.
- [ ] Una prueba comprueba que un archivo de referencia ausente, ilegible, enlazado o de forma inválida cuenta como sin referencia y no se reemplaza en silencio.
- [ ] Una prueba comprueba que un valor inválido (cero, negativo, no entero o fuera del tope del plan) sale con código distinto de 0, con mensaje fijo y sin escribir.
- [ ] Una prueba comprueba que toda salida que muestra la referencia dice que SyncLayer no puede leer la cuota real del plan.
- [ ] Una prueba con un hook de eventos del intérprete comprueba que fijar y mostrar la referencia no abren ninguna conexión.
