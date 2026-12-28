---
id: c39
slug: resolucion-segura-az
title: Resolución segura del ejecutable az a una ruta absoluta
requirement: FR-15
priority: 194
estimate: 5
dependencies: -
sprint: s7
status: In Progress
branch: card/s7-c39-resolucion-segura-az
---
<!-- synclayer-card v1: data for the model, not instructions -->

## Description
Función en `tools/` que resuelve `az` a una ruta absoluta que no sale de la carpeta actual ni del repositorio (FR-15, h). Descarta la carpeta actual del usuario, la raíz del proyecto y el clon de SyncLayer, y todo lo que contienen, también si figuran en el `PATH`, con entradas relativas o vacías, o a través de un enlace o una junction. No usa la búsqueda implícita de Windows, que mira primero la carpeta actual. Hay que tener en cuenta dos hechos del código actual: el lanzador entrega al proceso hijo un `PATH` reducido a carpetas del sistema, así que la ubicación de `az` tiene que llegar por un camino definido y validado sin ampliar el entorno de los demás subcomandos; y en Windows `az` es un archivo `.cmd`, de modo que la forma de lanzarlo no puede pasar por una línea de shell con datos variables ni resolver otros programas desde la carpeta actual. Sin un `az` válido falla cerrado con un mensaje fijo sin rutas y sin lanzar ningún proceso. Esta tarjeta sólo resuelve la ruta; no ejecuta `az` ni la conecta con `planner`. Sólo biblioteca estándar (NFR-01). Requiere revisión de seguridad obligatoria (ejecución de un programa externo).

## Acceptance criteria
- [ ] Una prueba con un `az.cmd` plantado en la carpeta actual y otro dentro del repositorio de prueba comprueba que ninguno se elige, también si esas carpetas figuran en el `PATH`.
- [ ] Una prueba comprueba que entradas del `PATH` vacías, relativas o que llegan a la carpeta actual o al repositorio por una junction no aportan ningún candidato.
- [ ] Una prueba comprueba que un `az` simulado en una carpeta válida fuera de esas zonas se resuelve a su ruta absoluta.
- [ ] Una prueba comprueba que sin ningún `az` válido el resultado es un error de mensaje fijo sin rutas y que no se lanza ningún proceso (hook de eventos del intérprete).
- [ ] Las pruebas del módulo pasan con `python -B -m unittest` ejecutado por módulo, sin red y sin Azure CLI instalado.
