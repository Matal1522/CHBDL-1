---
type: Work Log
title: Registro de trabajo
description: Registro cronológico por unidad: qué se produjo, qué se verificó, hallazgos y riesgos.
tags: [proyecto, bot]
status: draft
generated: { by: process:abm-migration, at: 2026-09-27T23:31:11Z }
---

# Work log

> Plantilla vacía del espacio de trabajo del ADS. Chronological record per unit: what was produced, what was verified (quality gate applied), findings, and residual risks. Updated after each unit — not later, not in batches.

## 2026-12-16 · M1 prototipo simulado (FU-1, DU-1, DU-2)

- Producido: `bot/` (carta, motor de conversación, guardado SQLite, servidor web con página de llamada y de pedidos, consola, guiones de ejemplo, 18 pruebas).
- Verificado: `python3 -m unittest discover -s bot/tests -t .` → 18 OK; guiones `recoger.txt` y `domicilio.txt` terminan con pedido guardado; navegador headless: llamada completa por la página, pedido #1 visible en /pedidos, sin errores de consola, vista móvil 375 px; estados vacío y de error presentes.
- Riesgos residuales: comprensión por palabras clave (frases libres fallan); sin autenticación (solo 127.0.0.1); el teléfono del cliente se guarda en SQLite local.
