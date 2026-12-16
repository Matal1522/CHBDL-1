---
type: Guide
title: Bot de pedidos por teléfono — prototipo simulado
description: Cómo probar el bot de pedidos para restaurantes sin teléfono ni claves, y qué falta para una llamada real.
tags: [bot, prototipo, llamadas, pedidos]
status: draft
generated: { by: claude-code/web, at: 2026-12-16T03:50:00Z }
---

# Bot de pedidos por teléfono (prototipo simulado)

Prototipo del bot que atiende llamadas de un restaurante: lee el menú, toma el pedido, pide nombre y modalidad (recoger o domicilio), confirma y guarda el pedido en una lista. La "llamada" es por texto, así que se prueba sin número de teléfono, sin claves y sin costo. Solo necesita Python 3.9 o superior; no instala nada.

## Probarlo

Desde la raíz del repo:

```bash
python3 -m bot servidor            # abre http://127.0.0.1:8000/ (llamada) y /pedidos (lista)
python3 -m bot llamar              # llamada interactiva en la terminal
python3 -m bot simular bot/guiones/recoger.txt     # llamada con guion
python3 -m bot simular bot/guiones/domicilio.txt
python3 -m bot pedidos             # lista de pedidos guardados (añade --json para agentes)
python3 -m unittest discover -s bot/tests -t .     # pruebas
```

En la página de llamada puedes activar "Leer en voz alta" para oír al bot y, en navegadores con reconocimiento de voz, usar el micrófono.

Frases que entiende: "¿qué tienen?", "dos hamburguesas clásicas y una limonada", "una hamburguesa" (pregunta cuál), "quita una limonada", "¿cuánto llevo?", "eso es todo", "a domicilio", "cancela el pedido", "quiero hablar con una persona".

## Piezas

| Archivo | Qué hace |
|---|---|
| `menu.json` | Carta de ejemplo (nombres, precios, alias, disponibilidad). Cámbiala por la tuya. |
| `menu.py` | Carga la carta y reconoce platos en una frase. La disponibilidad se puede sustituir por una función externa (inventario). |
| `motor.py` | Conversación: estados pidiendo → nombre → modalidad → dirección → confirmar. No depende del canal: entra texto, sale texto. |
| `pedidos.py` | Guarda pedidos y su conversación en SQLite (`bot/data/pedidos.db`, fuera de git). |
| `servidor.py` | Página de llamada simulada, página de pedidos y API JSON. Solo escucha en 127.0.0.1. |
| `__main__.py` | Consola: `llamar`, `simular`, `pedidos`, `servidor`. |

## Límites del prototipo

- Entiende por reglas y palabras clave, no con un modelo de IA. Frases muy libres pueden no entenderse; tras tres intentos pasa a "una persona".
- No toma notas por plato ("sin cebolla") ni cobra.
- Sin autenticación: es solo para pruebas locales.

## Para una llamada real

Se cambia el transporte, no el motor: el proveedor de telefonía convierte la voz del cliente en texto, se lo pasa a `Conversacion.responder()` y lee en voz alta la respuesta. Hace falta:

1. Cuenta de telefonía con un número que reciba llamadas (por ejemplo Twilio: Account SID, Auth Token y número).
2. Voz a texto y texto a voz; con Twilio ConversationRelay vienen incluidos.[^cr]
3. Un servidor con URL pública (HTTPS y WebSocket) donde el proveedor envíe la llamada.
4. Opcional: clave de un modelo de IA para entender frases libres.
5. La carta real del restaurante en `menu.json`.

[^cr]: Twilio, "ConversationRelay onboarding", https://www.twilio.com/docs/voice/conversationrelay/onboarding (consultado 2026-12-16).
