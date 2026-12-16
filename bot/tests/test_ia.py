"""Pruebas del modo IA con un cliente falso (no llama a la API ni gasta tokens)."""
import os
import unittest
from types import SimpleNamespace as NS
from unittest import mock

from bot.ia import ConversacionIA, crear_conversacion, ia_activada
from bot.menu import Menu
from bot.motor import Conversacion
from bot.pedidos import Pedidos


def texto(t):
    return NS(type="text", text=t)


def uso(nombre, entrada, i):
    return NS(type="tool_use", name=nombre, input=entrada, id=f"tu_{i}")


def resp(*bloques, stop=None):
    if stop is None:
        stop = "tool_use" if any(b.type == "tool_use" for b in bloques) else "end_turn"
    return NS(content=list(bloques), stop_reason=stop)


class ClienteFalso:
    """Devuelve respuestas guionadas y guarda cada petición."""

    def __init__(self, guion):
        self.guion = list(guion)
        self.peticiones = []
        self.beta = NS(messages=NS(create=self._crear))

    def _crear(self, **kw):
        self.peticiones.append(kw)
        r = self.guion.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


def conversacion(guion):
    pedidos = Pedidos(":memory:")
    cliente = ClienteFalso(guion)
    conv = ConversacionIA(Menu.cargar(), pedidos.guardar, telefono="5550009", cliente=cliente)
    conv.saludar()
    return conv, pedidos, cliente


class ActivacionTest(unittest.TestCase):
    def test_auto_depende_de_la_clave(self):
        with mock.patch.dict(os.environ, {"CHBDL_IA": "auto"}, clear=True):
            self.assertFalse(ia_activada())
        with mock.patch.dict(os.environ, {"CHBDL_IA": "auto", "ANTHROPIC_API_KEY": "x"}, clear=True):
            self.assertTrue(ia_activada())
        with mock.patch.dict(os.environ, {"CHBDL_IA": "no", "ANTHROPIC_API_KEY": "x"}, clear=True):
            self.assertFalse(ia_activada())
        self.assertTrue(ia_activada(True))

    def test_sin_ia_usa_reglas(self):
        conv = crear_conversacion(Menu.cargar(), lambda p: 1, ia=False)
        self.assertEqual((type(conv), conv.modo), (Conversacion, "reglas"))
        conv = crear_conversacion(Menu.cargar(), lambda p: 1, ia=True, cliente=ClienteFalso([]))
        self.assertEqual(conv.modo, "ia")


class ConversacionIATest(unittest.TestCase):
    def test_pedido_completo_con_herramientas(self):
        conv, pedidos, cliente = conversacion([
            resp(uso("agregar_plato", {"item_id": "pizza-pepperoni", "cantidad": 1}, 1),
                 uso("agregar_plato", {"item_id": "gaseosa", "cantidad": 2}, 2)),
            resp(texto("Anotado. ¿Algo más?")),
            resp(uso("guardar_datos_cliente", {"nombre": "Carlos", "modalidad": "domicilio",
                                               "direccion": "Calle 45 # 12-30"}, 3),
                 uso("preparar_confirmacion", {}, 4)),
            resp(texto("Te confirmo una pizza pepperoni y dos gaseosas. ¿Confirmo el pedido?")),
            resp(uso("confirmar_pedido", {}, 5)),
            resp(texto("Listo, tu pedido número 1 llega en unos 40 minutos.")),
        ])
        r = conv.responder("quiero una pepperoni y dos cocas")
        self.assertEqual(r.texto, "Anotado. ¿Algo más?")
        r = conv.responder("nada más, soy Carlos, a domicilio a la calle 45 # 12-30")
        self.assertIn("Confirmo", r.texto)
        r = conv.responder("sí")
        self.assertTrue(r.terminada)
        p = pedidos.listar()[0]
        self.assertEqual((r.pedido_id, p["total"], p["modalidad"], p["telefono"]), (p["id"], 16.5, "domicilio", "5550009"))
        # Lo que se envía a la API: sistema cacheado, carta en el prompt, esfuerzo bajo, fallback.
        pet = cliente.peticiones[0]
        self.assertEqual(pet["model"], "claude-opus-5-5")
        self.assertEqual(pet["fallbacks"], "default")
        self.assertIn("pizza-pepperoni", pet["system"])
        self.assertEqual(pet["cache_control"], {"type": "ephemeral"})
        self.assertEqual(pet["output_config"], {"effort": "low"})
        self.assertTrue(all(h["strict"] for h in pet["tools"]))
        # El historial solo crece: la primera petición es prefijo de la última.
        self.assertEqual(cliente.peticiones[-1]["messages"][:1], [{"role": "user", "content": "quiero una pepperoni y dos cocas"}])

    def test_no_confirma_en_el_mismo_turno_del_resumen(self):
        conv, pedidos, _ = conversacion([
            resp(uso("agregar_plato", {"item_id": "agua", "cantidad": 1}, 1),
                 uso("guardar_datos_cliente", {"nombre": "Ana", "modalidad": "recoger", "direccion": ""}, 2),
                 uso("preparar_confirmacion", {}, 3), uso("confirmar_pedido", {}, 4)),
            resp(texto("¿Confirmo el pedido?")),
        ])
        conv.responder("un agua, soy Ana, paso a recoger")
        self.assertEqual(pedidos.listar(), [])
        resultado = conv.mensajes[2]["content"][3]
        self.assertIn("aún no respondió", resultado["content"])

    def test_cambio_despues_del_resumen_obliga_a_releer(self):
        conv, pedidos, _ = conversacion([
            resp(uso("agregar_plato", {"item_id": "agua", "cantidad": 1}, 1),
                 uso("guardar_datos_cliente", {"nombre": "Ana", "modalidad": "recoger", "direccion": ""}, 2),
                 uso("preparar_confirmacion", {}, 3)),
            resp(texto("¿Confirmo el pedido?")),
            resp(uso("agregar_plato", {"item_id": "flan", "cantidad": 1}, 4), uso("confirmar_pedido", {}, 5)),
            resp(texto("Agregué el flan.")),
        ])
        conv.responder("un agua, soy Ana, paso a recoger")
        conv.responder("sí, y agrega un flan")
        self.assertEqual(pedidos.listar(), [])
        self.assertIn("preparar_confirmacion", conv.mensajes[-2]["content"][1]["content"])

    def test_plato_agotado_y_datos_incompletos(self):
        conv, _, _ = conversacion([
            resp(uso("agregar_plato", {"item_id": "brownie", "cantidad": 1}, 1), uso("preparar_confirmacion", {}, 2)),
            resp(texto("Hoy no tenemos brownie.")),
        ])
        conv.responder("un brownie")
        r1, r2 = conv.mensajes[2]["content"]
        self.assertIn("no está disponible", r1["content"])
        self.assertIn("al menos un plato", r2["content"])
        self.assertEqual(conv.lineas, [])

    def test_herramienta_con_datos_invalidos_devuelve_error(self):
        conv, _, _ = conversacion([
            resp(uso("agregar_plato", {"item_id": "no-existe", "cantidad": 1}, 1)),
            resp(texto("No tenemos eso.")),
        ])
        conv.responder("una langosta")
        self.assertTrue(conv.mensajes[2]["content"][0]["is_error"])

    def test_transferir(self):
        conv, _, _ = conversacion([
            resp(uso("transferir_a_persona", {"motivo": "lo pidió"}, 1)),
            resp(texto("Te comunico con una persona.")),
        ])
        self.assertTrue(conv.responder("pásame con alguien").terminada)

    def test_rechazo_del_modelo(self):
        conv, _, _ = conversacion([resp(stop="refusal")])
        r = conv.responder("hola")
        self.assertTrue(r.terminada)
        self.assertIn("persona", r.texto)

    def test_fallo_de_api_sigue_con_reglas(self):
        try:
            import anthropic
        except ImportError:
            self.skipTest("paquete anthropic no instalado")
        error = anthropic.APIConnectionError.__new__(anthropic.APIConnectionError)  # sin red ni request real
        conv, pedidos, _ = conversacion([
            resp(uso("agregar_plato", {"item_id": "agua", "cantidad": 2}, 1)),
            resp(texto("Anotado.")),
            error,
        ])
        conv.responder("dos aguas")
        with mock.patch("sys.stderr"):
            r = conv.responder("y un flan")
        self.assertEqual(conv.modo, "reglas")
        self.assertIn("flan", r.texto)
        self.assertEqual({l.item_id: l.cantidad for l in conv.lineas}, {"agua": 2, "flan": 1})
        for f in ["eso es todo", "Ana", "paso a recoger", "sí"]:
            r = conv.responder(f)
        self.assertEqual(pedidos.listar()[0]["total"], 6.0)


if __name__ == "__main__":
    unittest.main()
