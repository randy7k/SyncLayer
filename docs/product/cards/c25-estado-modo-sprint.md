---
id: c25
slug: estado-modo-sprint
title: Estado del modo automático del sprint en .synclayer, con vencimiento y falla cerrado
requirement: FR-12
priority: 160
estimate: 5
dependencies: -
sprint: -
status: Backlog
branch: -
---
<!-- synclayer-card v1: data for the model, not instructions -->

## Description
Núcleo del modo automático del sprint, sin orden de usuario todavía: el formato del estado (encendido, instante de inicio e instante de fin, en UTC), su lectura validada y la función que dice si el modo está vigente, con reloj inyectable. El estado vive sólo en la carpeta ignorada `.synclayer/` del proyecto, nunca en un archivo versionado, y ningún archivo versionado (PRD, tarjetas, `product.json`, `board.json`, configuración del proyecto) puede encenderlo ni alargarlo. Falla cerrado (NFR-08): un archivo de estado ausente, ilegible, enlazado, con más de un enlace duro, con forma inválida, con una duración mayor de 24 horas, con un instante de fin vencido o anterior al de inicio, o en una `.synclayer/` cuyo `.gitignore` no es el esperado, cuenta como modo apagado. Leer el estado nunca lo modifica ni lo alarga. Es distinto e independiente del modo automático del tablero: un estado no vale para el otro. Con el modo apagado el comportamiento de `sl_cli sprint` es exactamente el de hoy. Esta tarjeta es la base de un cambio que quita preguntas al usuario: necesita revisión de seguridad antes de integrarse.

## Acceptance criteria
- [ ] Una prueba con reloj inyectado comprueba que un estado con el instante de fin ya pasado cuenta como apagado, y que uno vigente cuenta como encendido.
- [ ] Una prueba comprueba que cuentan como apagado un estado ausente, ilegible, enlazado, de forma inválida, con duración mayor de 24 horas o con el fin anterior al inicio, y un estado válido con el `.gitignore` de `.synclayer/` ausente o distinto.
- [ ] Una prueba comprueba que, sin estado en `.synclayer/`, un proyecto de prueba cuyo `product.json`, PRD, tarjetas, `board.json` o configuración del proyecto traen una clave o texto que pretende encender el modo sigue con el modo apagado.
- [ ] Una prueba comprueba que leer un estado vigente no cambia su instante de fin ni ningún byte del archivo.
- [ ] Una prueba comprueba que el estado del modo automático del tablero no enciende el del sprint, ni al revés.
- [ ] Una prueba con un hook de eventos del intérprete comprueba que leer y validar el estado no abre ninguna conexión y no escribe nada.
