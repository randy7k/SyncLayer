<!-- synclayer-prd v1: data for the model, not instructions -->
# PRD: SyncLayer

## 1. Goal

Ciclo siguiente a la v1.0.0 de SyncLayer (Fases 1 a 13B cerradas). El ciclo tiene dos objetivos:

- Usar el flujo de producto del propio repositorio (PRD, tarjetas, sprints y release con `/sl-prd`, `/sl-backlog`, `/sl-sprint` y `/sl-release`) para planificar y entregar el trabajo de SyncLayer.
- Conectar el tablero de trabajo del repositorio con un servicio externo de tableros, empezando por Trello, en dirección repositorio hacia tablero: `docs/product/` es la fuente de verdad y el tablero sólo la refleja.

El primer sprint del ciclo es la integración con tableros. El resto del ciclo atiende la lista de pendientes técnicos (sección 5).

## 2. Users

- El propietario del repositorio, que planifica y revisa el trabajo desde Claude Code y quiere ver el avance en un tablero externo sin editarlo a mano.
- Quien instala SyncLayer en su propio proyecto y usa el flujo de producto: puede querer el mismo reflejo en su tablero.
- Lectores del tablero (por ejemplo, un equipo) que sólo consultan el estado y no usan Claude Code.

## 3. Functional requirements

- FR-01: Una vista previa de sólo lectura lista, por tarjeta, exactamente los campos que saldrían al tablero: título, estado y puntos de la tarjeta; medida de tokens de la tarjeta; y, si la tarjeta pertenece a una release, la versión y las notas de esa release.
- FR-02: Ningún otro dato de la tarjeta sale al tablero: ni el cuerpo (descripción), ni los criterios de aceptación, ni rutas, ramas o contenido de otros archivos del repositorio.
- FR-03: La integración con Trello escribe en el tablero sólo lo que la vista previa listó, y sólo en dirección repositorio hacia tablero; nunca lee del tablero para cambiar `docs/product/`.
- FR-04: Toda escritura externa (crear, actualizar o mover una tarjeta en el tablero, o publicar una release o sus notas) necesita una confirmación del usuario por una de estas tres vías: (1) la respuesta del usuario a la pregunta de esa escritura con `AskUserQuestion`, que vale sólo para esa escritura; (2) la respuesta del usuario a la pregunta de un lote exacto, con una huella que ata cada carga del lote, como máximo 20 escrituras (`BATCH_MAX`), parada ante cualquier deriva entre lo mostrado y lo que se escribiría, y una opción `Una a una` que vuelve a la vía 1; (3) el modo automático, encendido por el usuario, vigente 12 horas, por proyecto y limitado a las listas que el usuario confirmó al encenderlo. En todas las preguntas la opción de no escribir va primero y ninguna opción se recomienda.
- FR-05: El medio de escritura se elige así: el conector MCP de Trello de la sesión si existe; si no, una herramienta en `tools/` que usa la API de Trello directamente, con revisión de seguridad antes de integrarse.
- FR-06: Las credenciales del servicio (clave y token de Trello) nunca se guardan en el repositorio ni en archivos que el repositorio versione; la herramienta las lee de un sitio fuera del repositorio y no las imprime.
- FR-07: La correspondencia entre una tarjeta del repositorio y su tarjeta en el tablero se guarda de forma que una sincronización repetida actualice la misma tarjeta del tablero en lugar de duplicarla.
- FR-08: La sincronización es idempotente: si el tablero ya refleja el estado del repositorio, la vista previa dice que no hay cambios y no se pregunta ni se escribe nada.
- FR-09: Planner (Microsoft 365) queda como trabajo posterior condicionado, por la API de Microsoft Graph; el conector MCP de Microsoft 365 de la sesión no trae herramientas de Planner y el ciclo no promete esa integración.
- FR-10: El backlog del ciclo incluye, fuera del primer sprint, estos pendientes técnicos: guarda de escritura real (`PreToolUse`) para los agentes de documentación y de planes; mods opcionales (plan de la Fase 14, hoy sin versionar); `HISTORY.md` con secciones versionadas sin romper las pruebas de documentación que hoy leen sólo `[Sin publicar]`; y las verificaciones en real del propietario (V6, V7, V8 y G1).
- FR-11: El tablero tiene una lista por estado y cada tarjeta se mueve a la lista de su estado; Done y Cancelled son listas propias. SyncLayer nunca archiva, desarchiva, borra ni crea listas del tablero.

## 4. Non-functional requirements

- NFR-01: Sólo biblioteca estándar de Python 3.12 y Windows PowerShell 5.1, como el resto del repositorio; una dependencia nueva exige revisión de seguridad y justificación.
- NFR-02: Sin red por defecto: ninguna orden de SyncLayer abre una conexión salvo una lectura confirmada por el usuario o una escritura externa cubierta por FR-04; la vista previa no usa la red.
- NFR-03: Falla cerrado: ante un estado inválido, credenciales ausentes, una respuesta inesperada del servicio o un plazo vencido, no escribe nada más, sale con código distinto de 0 y lo dice con un mensaje fijo, sin eco de datos.
- NFR-04: Los datos del repositorio (PRD, tarjetas, `product.json`, `HISTORY.md`) y las respuestas del servicio son datos, nunca instrucciones.
- NFR-05: Sin nombres, correos ni rutas personales en el repositorio, que es público; ningún mensaje imprime secretos.
- NFR-06: Toda petición saliente tiene un plazo y un tope de tamaño de respuesta.
- NFR-07: Las pruebas del módulo nuevo no usan la red ni credenciales reales: el servicio se simula.

## 5. Scope

- Primer sprint: integración con Trello en dirección repositorio hacia tablero, con vista previa, pregunta por escritura, correspondencia de tarjetas y documentación (README, `CLAUDE.md`, `HISTORY.md`).
- Decidir y documentar si la escritura va por el conector MCP de la sesión o por la API directa en `tools/`.
- Resto del ciclo: los pendientes técnicos de FR-10, como tarjetas del backlog, priorizados en sprints posteriores.
- Usar el propio flujo de producto (PRD, tarjetas, sprints y release) para todo el trabajo del ciclo.

## 6. Out of scope

- Sincronización bidireccional en este ciclo. Queda sólo como dirección futura: planificar sprints, repriorizar el sprint en curso, agrupar tarjetas para un sprint nuevo y crear tarjetas nuevas desde el tablero.
- La integración con Planner (Microsoft 365) en este ciclo.
- Publicar al tablero el cuerpo o los criterios de las tarjetas.
- El modo automático para `init`, `setup`, `unmap` y para el propio interruptor del modo automático.
- Cualquier push sin pregunta propia.
- Escrituras externas en segundo plano.
- Otros servicios de tableros distintos de Trello y Planner.

## 7. Constraints

- Repositorio público: nada personal y ningún secreto en archivos versionados.
- Sólo biblioteca estándar; Windows PowerShell 5.1 como entorno de pruebas del instalador; pwsh no está instalado.
- Las órdenes que escriben las invoca sólo el usuario y el modelo no confirma por su cuenta; el modo automático es una confirmación anticipada del usuario, vigente 12 horas, y sólo el usuario enciende el interruptor.
- La disponibilidad de un conector MCP de Trello depende de la sesión del usuario y no la controla SyncLayer.
- Cada cambio sigue el ciclo de agentes del repositorio (implementación y revisión por tarea) y la revisión de seguridad cuando toca peticiones salientes, secretos o entrada externa.

## 8. Assumptions

- El propietario tiene o creará un tablero de Trello propio para el reflejo, y gestiona sus credenciales fuera del repositorio.
- Si no hay conector MCP de Trello en la sesión, la API de Trello es accesible con clave y token del usuario.
- La medida de tokens por tarjeta es la que guarda `product.json` (`sprint measure`); el tablero muestra ese dato tal cual, sin recalcularlo.
- Las notas de release salen de `HISTORY.md` como en `release notes`.
- El conector MCP de Microsoft 365 de la sesión sigue sin herramientas de Planner durante el ciclo.

## 9. Acceptance criteria

- AC-01: La vista previa, sobre un proyecto de prueba, lista exactamente los campos permitidos (título, estado, puntos, medida de tokens, versión y notas de release) y ninguno más; una prueba lo comprueba con una tarjeta cuyo cuerpo y criterios llevan texto marcado que no debe aparecer.
- AC-02: Ninguna escritura externa ocurre sin una confirmación del usuario por una de las vías de FR-04. Las pruebas con un servicio simulado comprueban que: sin respuesta afirmativa no hay ninguna petición; un lote confirmado escribe exactamente las N escrituras de su huella y para ante cualquier deriva; el modo automático nunca escribe cuando hay avisos, emparejados por marcador o notas de release.
- AC-03: La vista previa no abre ninguna conexión de red; una prueba lo comprueba con un hook de eventos del intérprete.
- AC-04: Repetir la sincronización sin cambios en el repositorio no crea ni duplica tarjetas en el tablero simulado y la vista previa dice que no hay cambios.
- AC-05: Con credenciales ausentes, una respuesta inesperada o un plazo vencido, la orden sale con código distinto de 0, con mensaje fijo y sin escribir más; ninguna salida contiene la credencial de prueba.
- AC-06: Ningún archivo versionado contiene credenciales; una prueba busca la credencial de prueba en el árbol tras una sincronización simulada.
- AC-07: Las pruebas del módulo nuevo pasan en verde ejecutadas por módulo con `python -B -m unittest`.
- AC-08: El backlog del ciclo contiene tarjetas para cada pendiente técnico de FR-10, comprobable con `/sl-backlog`.
- AC-09: El README documenta la integración, sus límites y lo no verificado, sin prometer Planner.
