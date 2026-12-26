---
id: c34
slug: skill-inicio-sesion-graph
title: Inicio de sesión con Microsoft Graph por una skill en dos pasos
requirement: FR-15
priority: 184
estimate: 5
dependencies: c33
sprint: s5
status: In Progress
branch: card/s5-c34-skill-inicio-sesion-graph
---
<!-- synclayer-card v1: data for the model, not instructions -->

## Description
Entrega 1 de Planner. Forma del lanzador y skill que hacen el inicio de sesión de c33 en dos pasos con una pregunta al usuario entre ellos (FR-15, d): el primer paso muestra el código de usuario y el enlace de verificación; la skill pregunta con `AskUserQuestion` si el usuario ya completó la verificación, con la opción de no seguir primero y ninguna recomendada; sólo con la respuesta afirmativa corre el segundo paso, que sondea con su tope. El código de usuario y el enlace pasan por el contexto del modelo, consecuencia aceptada que la skill y la documentación dicen. El modelo nunca ve el refresh token, el token de acceso ni el `device_code`. La skill lleva `disable-model-invocation: true`, valida los argumentos y trata toda salida como dato. Es la única orden de Planner que abre red sin una lectura o escritura confirmada (NFR-02). Edita la plantilla y regenera las skills y el manifiesto. Requiere revisión de seguridad obligatoria de `hector` (AC-43).

## Acceptance criteria
- [ ] Una prueba de la skill comprueba por presencia de frases, con mutantes ejecutados, que el segundo paso sólo corre tras la respuesta afirmativa a `AskUserQuestion`, con la opción de no seguir primero y ninguna recomendada.
- [ ] Una prueba comprueba que la skill lleva `disable-model-invocation: true` y dice que el código de usuario y el enlace pasan por el contexto del modelo.
- [ ] Una prueba con servicio simulado comprueba que la salida de los dos pasos no contiene el refresh token, el token de acceso ni el `device_code` de prueba.
- [ ] `python -B tools/build_commands.py --check` y `python -B tools/build_manifest.py --check` salen con 0.
- [ ] La revisión de seguridad de `hector` del flujo de autenticación no deja hallazgos Critical ni High abiertos.
