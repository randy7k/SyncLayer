---
id: c16
slug: crear-listas-faltantes
title: Motor para crear en Trello las listas configuradas que faltan
requirement: FR-11
priority: 64
estimate: 8
dependencies: c15
sprint: -
status: Backlog
branch: -
---
<!-- synclayer-card v1: data for the model, not instructions -->

## Description
SyncLayer crea en el tablero sólo las listas configuradas que faltan (FR-11). Primero una lectura confirmada de las listas del tablero dice cuáles faltan, comparando con las listas configuradas (c15); esa lectura sólo hace GET y es una lectura confirmada por el usuario (NFR-02). Después cada lista que falta se crea con una escritura propia, con su propia huella (vía 1 de FR-04): como mucho una petición de crear lista por invocación, y sólo si la confirmación devuelve verdadero para la huella de esa lista. Nunca crea una lista que ya existe ni una lista que no está en la configuración, y nunca archiva, desarchiva, borra ni renombra una lista. La plantilla de la petición de crear lista se suma a la lista cerrada del cliente de `tools/sl_trello.py`, con los mismos topes, plazos y falla cerrado que hoy (NFR-03, NFR-06). Una respuesta inesperada o un plazo vencido no se reintenta y no escribe nada más. Crear una lista es una escritura nueva a Trello: esta tarjeta necesita revisión de seguridad antes de integrarse.

## Acceptance criteria
- [ ] `python -B -m unittest tests.test_sl_trello` pasa con una prueba que comprueba con un tablero simulado al que le faltan algunas listas configuradas que sólo se proponen las que faltan.
- [ ] `python -B -m unittest tests.test_sl_trello` pasa con una prueba que comprueba que cada creación hace exactamente una petición de crear lista y sólo tras una confirmación afirmativa con la huella de esa lista.
- [ ] `python -B -m unittest tests.test_sl_trello` pasa con pruebas que comprueban que sin confirmación afirmativa, o con una huella distinta, no hay ninguna petición de escritura.
- [ ] `python -B -m unittest tests.test_sl_trello` pasa con una prueba que comprueba que, con todas las listas configuradas presentes, no se propone ni se crea ninguna.
- [ ] `python -B -m unittest tests.test_sl_trello` pasa con una prueba que comprueba que ninguna petición archiva, desarchiva, borra o renombra una lista ni crea una lista fuera de la configuración.
- [ ] `python -B -m unittest tests.test_sl_trello_accept` pasa con una prueba que comprueba que la lectura de listas y la creación no usan la red real ni muestran la credencial de prueba en ninguna salida.
