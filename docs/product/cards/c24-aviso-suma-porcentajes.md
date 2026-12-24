---
id: c24
slug: aviso-suma-porcentajes
title: Aviso cuando los porcentajes conocidos de los proyectos suman más de 100 %
requirement: FR-14
priority: 156
estimate: 3
dependencies: c22
sprint: -
status: Backlog
branch: -
---
<!-- synclayer-card v1: data for the model, not instructions -->

## Description
El usuario reparte la misma referencia semanal entre varios proyectos. SyncLayer suma los porcentajes que conoce de ese usuario en esa máquina (los que guardó c22 en la configuración del usuario) y, cuando suman más de 100 %, la salida trae un aviso fijo con la suma. Es sólo un aviso: no bloquea, no cambia el código de salida y no impide fijar el presupuesto. Con 100 % o menos no hay aviso. El aviso no imprime rutas ni nombres de otros proyectos y dice que SyncLayer no ve los porcentajes de otros clones ni de otras máquinas. No abre ninguna conexión. Documenta el aviso y su límite en el README.

## Acceptance criteria
- [ ] Una prueba comprueba que con porcentajes conocidos de varios proyectos de prueba que suman más de 100 % la salida trae el aviso fijo con la suma y la orden sale con código 0.
- [ ] Una prueba comprueba que con una suma de 100 % o menos no hay aviso.
- [ ] Una prueba comprueba que el aviso no contiene rutas ni nombres de los otros proyectos.
- [ ] Una prueba comprueba que el aviso no impide que el presupuesto en porcentaje se guarde en `product.json`.
