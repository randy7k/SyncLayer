---
id: c43
slug: conexion-azcli-planner
title: Conexión de Azure CLI con planner read y write y su revisión de seguridad
requirement: FR-15
priority: 202
estimate: 5
dependencies: c38, c41, c42
sprint: s7
status: In Progress
branch: card/s7-c43-conexion-azcli-planner
---
<!-- synclayer-card v1: data for the model, not instructions -->

## Description
Conecta la fuente de Azure CLI con `planner read` y `planner write` cuando el usuario la eligió con `SYNCLAYER_PLANNER_TOKEN_SOURCE=azcli`. El token se pide una vez por invocación y sólo dentro de una lectura confirmada o de una escritura cubierta por FR-04, nunca en la vista previa (NFR-02). En `planner read`, una huella distinta sale antes de lanzar `az`. Con esta fuente hace falta el inquilino y no el identificador de cliente, que sólo usa el flujo de código de dispositivo. La huella y la pregunta por escritura no cambian, y el flujo de código de dispositivo se comporta igual que hoy. La skill de Planner muestra el aviso fijo, no ofrece `az login` y no cambia de fuente por su cuenta; se regeneran las skills y el manifiesto. Las pruebas que hoy fijan que `planner` no lanza procesos pasan a admitir sólo `az` y sólo con esta fuente. La fuente de Azure CLI lleva su propia revisión de seguridad del recorrido completo (c38 a c43) antes de integrar esta tarjeta (FR-15, e), aparte de la del flujo de código de dispositivo. La revisión mira también si la configuración de Claude Code versionada en un repositorio ajeno podría fijar variables de entorno y con ello elegir la fuente o el `PATH`: es una posibilidad sin verificar.

## Acceptance criteria
- [ ] Una prueba de punta a punta con `az` y servicio simulados comprueba que `planner read` y una escritura confirmada funcionan con esta fuente y que el aviso fijo sale en ambas.
- [ ] Una prueba comprueba, en el camino correcto y en los fallos, que el token generado en la corrida no está en la salida, en los errores, en ningún archivo escrito ni en ningún argumento de proceso (hook de eventos del intérprete).
- [ ] Una prueba comprueba que sin sesión, con otro inquilino, con el inquilino sin comprobar o sin un `az` válido la orden sale con código distinto de 0 y mensaje fijo, y que el servicio simulado no recibe ninguna petición de escritura.
- [ ] Una prueba comprueba que la vista previa de `planner` y un `planner read` con una huella distinta no lanzan `az` ni abren red.
- [ ] Una prueba comprueba que sin la variable no se ejecuta `az` y que las pruebas ya existentes del flujo de código de dispositivo siguen pasando.
- [ ] Una nota en `docs/decisiones/` registra la revisión de seguridad de la fuente de Azure CLI, sin hallazgos Critical ni High abiertos, y una prueba de documentación comprueba que la nota existe y lo dice.
- [ ] `python -B tools/build_commands.py --check` y `python -B tools/build_manifest.py --check` salen con 0.
