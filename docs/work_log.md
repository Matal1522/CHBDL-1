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

## 2026-12-16 · M1 revisión independiente y correcciones

- Revisor con contexto limpio: 4 hallazgos altos, 4 medios y 2 bajos, sin XSS. Corregidos los 10 en `bot/motor.py`, `bot/servidor.py` y `bot/static/pedidos.js`. Cada uno tiene su prueba: "no quiero nada más" ya no cancela, las negaciones quitan, "sí, pero…" no confirma, las preguntas de precio no anotan, la aclaración admite varios platos, las sustituciones funcionan, hay un lock por llamada, Host solo localhost con timeout de socket y la lista de pedidos conserva el foco.
- Verificado: 29 pruebas OK; guiones OK; navegador headless sin errores de consola.
- Riesgo residual: el servidor rechaza un Host distinto de localhost, así que con `--host 0.0.0.0` no se puede usar desde otra máquina (es intencional).

## 2026-12-16 · DU-3 modo IA (Claude con herramientas)

- Producido: `bot/ia.py` (conversación con Claude Opus 5.5 y 9 herramientas validadas contra la carta), selección de modo en consola y servidor (`--ia`/`--sin-ia`, `CHBDL_IA`), `bot/requirements.txt`, `bot/tests/test_ia.py` (10 pruebas con cliente falso), README con pasos para Windows.
- Verificado: 39 pruebas OK; con el SDK real contra un servidor local se comprobó cómo se serializa la petición (beta de fallback, `fallbacks: "default"`, esfuerzo bajo y bloques de thinking devueltos sin cambios); navegador headless en modo reglas sin regresión.
- No verificado: una llamada real a la API de Claude (en esta sesión no hay clave del humano); el costo por llamada es una estimación.
- Riesgos residuales: latencia de voz en llamadas reales (el esfuerzo bajo está pensado para eso, pero no se ha medido); el modelo podría no seguir el guion; la confirmación está protegida en el servidor (resumen leído en un turno anterior y sin cambios después).
