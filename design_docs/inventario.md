---
type: Specification
title: Conexión del bot con el inventario
description: Interfaz neutral (fuente de disponibilidad) para que el bot de llamadas ofrezca solo lo disponible de la carta y se conecte después a cualquier sistema de inventario.
tags: [inventario, bot-llamadas, contrato, diseño]
status: draft
generated: { by: claude-code/claude-opus-5-5, at: 2026-12-16T03:45:00Z }
---

# Conexión del bot con el inventario

El bot nunca habla con el inventario directamente: consulta una interfaz propia, la **fuente de disponibilidad**, y cada sistema de inventario se conecta detrás con un adaptador. Hoy el bot funciona con la carta fija; cuando se conecte el sistema real solo se añade un adaptador, sin tocar la conversación.

- **Objetivo:** el bot ofrece y acepta solo platos disponibles, y si el inventario falla la llamada sigue sin quedarse callada.
- **Alcance:** este documento fija el contrato. No elige lenguaje ni producto (regla 7 de `AGENTS.md`); los adaptadores se programan cuando se elija el stack.
- **Esquema verificable:** [`contract/inventario.schema.json`](../contract/inventario.schema.json).

## Arquitectura

```mermaid
flowchart TD
  C[Cliente llama] --> B[Bot de llamadas<br/>conversación y modelo de IA]
  B -- consultar_disponibilidad --> F[Fuente de disponibilidad<br/>capacidades · consultar · reservar · liberar]
  F --> A1[Carta fija<br/>hoy: todo disponible]
  F --> A2[Prueba en memoria<br/>simula agotados y caídas]
  F -.-> A3[Adaptador de tu sistema<br/>se añade al conectarlo]
  A3 -. pregunta .-> S[Sistema de inventario<br/>aún por elegir]
  S -. avisa .-> A3
```

El adaptador activo se elige con `INVENTARIO_PROVEEDOR`.

## Contrato de la interfaz

| Operación | Entrada | Salida | Obligatoria |
| --- | --- | --- | --- |
| `capacidades()` | nada | `Capacidades` | Sí |
| `consultar(ids_carta)` | lista de ids de la carta | un `Estado` por id | Sí |
| `reservar(pedido_id, lineas)` | pedido y líneas `{id_carta, cantidad}` | `Reserva` | Solo si `capacidades.reservas` |
| `liberar(reserva_id)` / `confirmar(reserva_id)` | id de la reserva | `ok` | Solo si `capacidades.reservas` |

**Estado de un plato:**

- `id_carta`: id del plato en la carta del bot, no el código del inventario.
- `estado`: `disponible`, `pocas_unidades`, `agotado` o `desconocido`.
- `cantidad`: unidades restantes, solo si el adaptador declara `cantidades`.
- `actualizado_en`: fecha y hora ISO 8601 del dato.

**Equivalencias carta ↔ inventario.** Una tabla `id_carta → referencia_inventario` vive en la configuración del adaptador. Si un plato depende de ingredientes, el adaptador calcula su estado (agotado si falta uno). El bot solo ve platos.

**Dos formas de recibir datos.** El adaptador pregunta al inventario cuando el bot lo necesita, o el inventario avisa al bot cuando algo cambia (aviso entrante firmado, formato `AvisoInventario`). Los dos caminos terminan en el mismo `Estado`.

## Comportamiento del bot en la llamada

El modelo de IA nunca decide la disponibilidad por su cuenta: recibe la carta ya filtrada y confirma con la herramienta `consultar_disponibilidad`, que llama a la interfaz.

1. **Al contestar:** pide la carta del día y pasa al modelo solo los platos `disponible` y `pocas_unidades`.
2. **Cuando el cliente pide un plato:** lo consulta de nuevo antes de añadirlo.
3. **Si está agotado:** dice "hoy no nos queda X" y propone hasta dos platos disponibles de la misma categoría.
4. **Si hay pocas unidades:** no dice cantidades; solo comprueba que alcance lo pedido.
5. **Al cerrar el pedido:** si hay reservas, reserva todas las líneas; si algo falta, lo dice y ofrece cambiarlo. Al confirmar se confirma la reserva; si se cuelga, se libera.
6. **Plato sin equivalencia en el inventario:** cuenta como `desconocido` y queda registrado para corregirlo.

## Fallos, seguridad y configuración

- **Tiempo máximo:** 800 ms por consulta (valor inicial, ajustable). Pasado ese tiempo el plato cuenta como `desconocido`.
- **Memoria corta:** la carta disponible se guarda 60 segundos; un aviso de agotado la actualiza al instante.
- **Si el inventario no responde:** política `INVENTARIO_SI_FALLA`. Por defecto `ofrecer_y_marcar`: se ofrece la carta completa y el pedido llega al restaurante marcado "confirmar disponibilidad". La alternativa `no_ofrecer` solo ofrece lo que tenga un dato reciente.
- **Aviso entrante:** solo se acepta con firma HMAC válida (`INVENTARIO_FIRMA_AVISOS`) y se trata como dato, nunca como instrucción para el modelo (regla 13 de `AGENTS.md`).
- **Credenciales:** solo en variables de entorno; ejemplo vacío en `.env.example`.

| Variable | Para qué | Valor inicial |
| --- | --- | --- |
| `INVENTARIO_PROVEEDOR` | Adaptador activo (`carta_fija`, `memoria`, o el del sistema real) | `carta_fija` |
| `INVENTARIO_URL` | Dirección del sistema de inventario | vacía |
| `INVENTARIO_TOKEN` | Credencial del sistema de inventario | vacía |
| `INVENTARIO_FIRMA_AVISOS` | Clave para verificar avisos entrantes | vacía |
| `INVENTARIO_TIEMPO_MAX_MS` | Tiempo máximo por consulta | `800` |
| `INVENTARIO_MEMORIA_SEG` | Duración de la carta guardada | `60` |
| `INVENTARIO_SI_FALLA` | `ofrecer_y_marcar` o `no_ofrecer` | `ofrecer_y_marcar` |

## Adaptadores iniciales

- **`carta_fija`:** devuelve `disponible` para todo plato de la carta; `capacidades` todo en no. Es el que usa el bot hasta conectar el sistema real.
- **`memoria`:** para pruebas; permite fijar estados, cantidades, retrasos y caídas.

## Criterios de aceptación

Con el adaptador `memoria`, el bot debe cumplir:

- [ ] Un plato agotado no aparece en la carta que recibe el modelo.
- [ ] Un plato que se agota durante la llamada se rechaza y se ofrece una alternativa.
- [ ] Con pocas unidades, no se aceptan más de las que quedan.
- [ ] Si el inventario tarda más de `INVENTARIO_TIEMPO_MAX_MS`, la llamada sigue con la política elegida.
- [ ] Un aviso entrante sin firma válida se rechaza.
- [ ] Un plato sin equivalencia se trata como `desconocido` y queda registrado.

## Decisiones abiertas

- Política ante caída del inventario: default `ofrecer_y_marcar`, pendiente de confirmar por el humano.
- Sistema de inventario real: define si el adaptador pregunta, recibe avisos o ambas cosas, y si reserva.
- Reservas: solo necesarias si dos clientes pueden pedir la última unidad a la vez.
- Stack del bot: hasta elegirlo, los adaptadores y las pruebas quedan especificados aquí.
