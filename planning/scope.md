---
type: Scope
title: Alcance
description: Qué entra, qué no entra y qué queda para el futuro en el bot de pedidos por teléfono.
tags: [proyecto, bot]
status: draft
generated: { by: claude-code/web, at: 2026-12-16T03:50:00Z }
---

# Alcance

## Milestone 1: prototipo simulado (aprobado por el humano el 2026-12-16)

Entra:

- FU-1: carta de ejemplo y reconocimiento de platos en texto (`bot/menu.json`, `bot/menu.py`).
- DU-1: llamada simulada de punta a punta: saludo, menú, pedido con cantidades, aclaración por categoría, platos agotados, quitar, total, nombre, recoger o domicilio, confirmación (`bot/motor.py`, consola).
- DU-2: pedidos guardados y visibles en una lista web, con la conversación (`bot/pedidos.py`, `bot/servidor.py`, `bot/static/`).

No entra: telefonía real, modelo de IA, pagos, notas por plato, autenticación, inventario real.

## Milestone 2: modo IA (pedido por el humano el 2026-12-16)

- DU-3: Claude lleva la conversación con herramientas validadas; sin clave o si la API falla, sigue el motor de reglas (`bot/ia.py`).

## Futuro

- Conectar un proveedor de telefonía (requiere credenciales del humano).
- Interfaz de inventario (hilo aparte): sustituir la función de disponibilidad de `Menu`.
