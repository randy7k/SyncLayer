# Decisión: medio de escritura a Trello (tarjeta c01, FR-05)

Fecha: 2026-12-19. Estado: recomendación, a confirmar por el propietario del producto en la revisión.

## Decisión

**Opción elegida: B, API REST directa desde una herramienta en `tools/`** (sólo biblioteca estándar de Python).

La opción A (conector MCP de Trello de la sesión) queda como alternativa (ver «Opción A como alternativa»).

Motivos:

- Por FR-05: no hay conector MCP de Trello en la sesión, así que la escritura va por la API directa en `tools/`. FR-05 exige además una revisión de seguridad antes de integrar (condición 9).
- Razones de apoyo: B es determinista y se puede probar con pruebas unitarias y servidores simulados.
- B funciona en CI y en hooks, sin sesión de Claude.
- En B no hay modelo en la ruta de escritura: la confirmación previa es código, no texto.
- A depende de la sesión y no ofrece confirmación determinista.

## Herramientas MCP de Trello en esta sesión

**Ninguna.** En esta sesión no hay ningún servidor MCP de Trello conectado y no se expone ninguna herramienta de Trello.

El servidor MCP oficial existe (remoto, sólo OAuth 2.0) pero no está conectado aquí.

## Hechos no confirmados contra la fuente

Según la página citada; no verificado. Se listan aquí y se marcan en el texto con «(ver nota)»:

- Permisos Read/Write/Search del MCP.
- Un espacio de trabajo por conexión y sin borrado permanente.
- La lista de operaciones sobre tarjetas del MCP.
- `DELETE /1/tokens` y el 401 de un token revocado.
- `/1/members/`: 100 por 900 s.
- Los códigos `API_TOKEN_LIMIT_EXCEEDED` y `API_KEY_LIMIT_EXCEEDED`.
- Más de 200 respuestas 429 bloquean el resto de la ventana de 10 s.

## Opción A: conector MCP de la sesión

Datos del servidor oficial (https://support.atlassian.com/trello/docs/connect-trello-to-ai-assistants-with-trello-mcp/):

- Remoto: `https://mcp.trello.com/v1` (distinto del MCP de Rovo).
- Repositorio: https://github.com/atlassian/trello-mcp-server (Apache-2.0, etapa temprana, «actively being developed»).
- Tarjetas: ver, crear, actualizar, mover, archivar, marcar hecha, etiquetas. También tableros, listas, listas de comprobación y búsqueda (ver nota).
- Autenticación: sólo OAuth 2.0, con consentimiento por espacio de trabajo y permisos Read/Write/Search (ver nota). Sin token de API.
- Un espacio de trabajo por conexión. Sin borrado permanente (ver nota).
- Límites de uso y retención de datos: no documentados.
- Comentarios, adjuntos, campos personalizados y multiespacio: el README los lista como planeados y la página de soporte lista algunos como capacidades. Discrepancia, no verificado.

**Pros**

- No hay código propio que mantener (auth, reintentos).
- No hay secretos en el repositorio ni en el entorno del proyecto.
- OAuth con consentimiento por espacio de trabajo.

**Contras**

- No usable en CI ni en hooks.
- La disponibilidad depende de la sesión.
- El conjunto real de herramientas es desconocido y cambia.
- Posiblemente sin campos personalizados ni adjuntos.
- Sin confirmación determinista: la pregunta previa es texto de una skill.
- Sin pruebas deterministas de la escritura.

**Riesgos de seguridad**

- El texto del tablero que devuelven las herramientas entra al contexto del modelo: inyección de instrucciones (inferencia).
- El permiso de escritura cubre cualquier tarjeta del espacio de trabajo, sin confirmación determinista (inferencia).
- No hay límite de alcance por tablero (no verificado).
- Límites de uso y retención desconocidos.

## Opción B: herramienta en `tools/` con la API REST

Datos de autenticación (https://developer.atlassian.com/cloud/trello/guides/rest-api/authorization/):

- Clave de API (ligada a un Power-Up; puede ser pública) más token de usuario (secreto).
- El token se obtiene con `/1/authorize`, con alcance `read`, `write` o `account` y expiración `1hour`, `1day`, `30days` o `never`.
- Las credenciales pueden ir en la query (ejemplos oficiales), en una cabecera de autorización OAuth o en el cuerpo JSON.
- Un token en la URL puede filtrarse en registros de proxy, historiales y trazas de error.
- Revocación: página de aplicaciones del usuario o `DELETE /1/tokens`. Un token revocado devuelve 401 (ver nota).
- Los alcances son sólo `read`, `write` y `account`: no hay alcance por tablero (inferencia).

Límites de uso (https://developer.atlassian.com/cloud/trello/guides/rest-api/rate-limits/):

- 300 peticiones por 10 s por clave y 100 por 10 s por token.
- `/1/members/`: 100 por 900 s (ver nota).
- Respuesta 429 con `API_TOKEN_LIMIT_EXCEEDED` o `API_KEY_LIMIT_EXCEEDED` (ver nota).
- Más de 200 respuestas 429 en una clave bloquean el resto de la ventana de 10 s (ver nota).

**Pros**

- Determinista y se puede probar con pruebas unitarias.
- Usable en CI y hooks.
- Sin modelo en la ruta de escritura.
- Confirmación previa en código.
- Control total del alcance de las peticiones: host y formato.
- Acceso a todos los endpoints, incluidos campos personalizados (guía oficial, no revisada).

**Contras**

- Código propio que mantener: auth, reintentos, correspondencia de tarjetas.
- El usuario debe crear y guardar la clave y el token.
- No hay clave de idempotencia documentada: un reintento ciego de un POST podría duplicar la tarjeta. Alimenta c03 y c04.

**Riesgos de seguridad**

- Manejo de secretos: fuga por el repositorio, el entorno o los registros.
- Registro de URLs con credenciales en la query.
- Peticiones salientes: host mal validado o redirecciones.
- El token tiene alcance de toda la cuenta (`write`), no de un tablero (inferencia).
- Texto del tablero devuelto al modelo (mismo riesgo de inyección que en A si se reenvía sin filtrar).

## Condiciones de seguridad de B

1. Pregunta explícita al usuario antes de cada escritura.
2. Credenciales sólo desde variables de entorno. Nunca en el repositorio. Costo: con sólo biblioteca estándar, leer el almacén de credenciales de Windows exige `ctypes`, que el proyecto restringe; por eso no se usa el almacén.
3. Token en cabecera o cuerpo, nunca en la query de la URL.
4. Expiración corta del token (`1hour` o `1day`).
5. Peticiones salientes sólo al host de la API de Trello, por HTTPS. No se sigue ninguna redirección: un manejador la rechaza y toda respuesta 3xx es error, porque `urllib` copia la cabecera `Authorization` al nuevo host.
6. Reintentos con espera creciente sólo ante 429 (la petición no se procesó). Ante timeout o 5xx en un POST no se reintenta a ciegas: primero un GET para emparejar, porque no hay clave de idempotencia y un reintento podría duplicar la tarjeta. Alimenta c03 y c04.
7. La herramienta no devuelve al modelo texto del tablero más allá del mínimo para emparejar tarjetas (clave y estado).
8. Correspondencia: guardar el id de tarjeta de Trello en el repositorio y hacer GET antes de POST o PUT. Es una inferencia, no verificada.
9. La herramienta pasa una revisión de seguridad (agente `hector`) antes de integrarse, como exige FR-05.

## Opción A como alternativa

Si el conector aparece en la sesión, FR-05 hace de A la regla. Preferir B de todos modos exige cambiar FR-05 en el PRD, decisión del propietario del producto.

Además, reconsiderar A si el MCP oficial madura y expone campos personalizados y adjuntos, con límites de uso documentados y una confirmación por escritura que no dependa del modelo.

## Desconocidos (no verificado)

- Si OAuth 2.0 aplica también a la API REST.
- Idempotencia en otros endpoints.
- El conjunto real de herramientas del MCP y el estado de campos personalizados, adjuntos y comentarios.
- Límites de uso y retención del MCP.
- Servidores MCP de la comunidad: no investigados.
