"""Pruebas del bot. Ejecutar desde la raíz: python3 -m unittest discover -s bot/tests -t ."""
import json
import threading
import unittest
import urllib.error
import urllib.request

from bot.menu import Menu, normalizar, singular
from bot.motor import Conversacion
from bot.pedidos import Pedidos
from bot.servidor import App, crear_handler
from http.server import ThreadingHTTPServer


def nueva(disponible=None, telefono=""):
    pedidos = Pedidos(":memory:")
    conv = Conversacion(Menu.cargar(disponible=disponible), pedidos.guardar, telefono=telefono)
    conv.saludar()
    return conv, pedidos


def decir(conv, *frases):
    r = None
    for f in frases:
        r = conv.responder(f)
    return r


class TextoTest(unittest.TestCase):
    def test_normalizar_quita_tildes_y_signos(self):
        self.assertEqual(normalizar("¿Qué TIENEN, señor?"), "que tienen senor")

    def test_singular(self):
        self.assertEqual([singular(p) for p in ["hamburguesas", "flanes", "papas", "bbq", "agua"]],
                         ["hamburguesa", "flan", "papa", "bbq", "agua"])


class ConversacionTest(unittest.TestCase):
    def test_pedido_para_recoger_de_punta_a_punta(self):
        conv, pedidos = nueva(telefono="5550001")
        r = decir(conv, "quiero dos hamburguesas clásicas y una limonada")
        self.assertIn("2 hamburguesas clásicas", r.texto)
        self.assertIn("1 limonada natural", r.texto)
        r = decir(conv, "eso es todo")
        self.assertIn("$19.50", r.texto)
        decir(conv, "me llamo ana pérez", "paso a recoger")
        r = decir(conv, "sí")
        self.assertTrue(r.terminada)
        guardado = pedidos.listar()
        self.assertEqual(len(guardado), 1)
        p = guardado[0]
        self.assertEqual((p["id"], p["cliente"], p["modalidad"], p["total"], p["telefono"]),
                         (r.pedido_id, "Ana Pérez", "recoger", 19.5, "5550001"))
        self.assertEqual(p["transcripcion"][1], {"quien": "cliente", "texto": "quiero dos hamburguesas clásicas y una limonada"})

    def test_pedido_a_domicilio_pide_direccion_valida(self):
        conv, pedidos = nueva()
        decir(conv, "una pizza pepperoni y 2 coca colas", "nada más", "Carlos", "a domicilio")
        r = decir(conv, "por ahí")
        self.assertIn("dirección completa", r.texto)
        r = decir(conv, "Calle 45 # 12-30")
        self.assertIn("a domicilio en Calle 45 # 12-30", r.texto)
        r = decir(conv, "sí")
        self.assertIn("40 minutos", r.texto)
        self.assertEqual(pedidos.listar()[0]["direccion"], "Calle 45 # 12-30")
        self.assertEqual(pedidos.listar()[0]["total"], 16.5)

    def test_categoria_pide_aclaracion(self):
        conv, _ = nueva()
        r = decir(conv, "quiero dos hamburguesas")
        self.assertIn("¿Cuál quieres?", r.texto)
        r = decir(conv, "la vegetariana")
        self.assertIn("2 hamburguesas vegetarianas", r.texto)

    def test_plato_agotado(self):
        conv, _ = nueva()
        r = decir(conv, "un brownie y un flan")
        self.assertIn("no tenemos brownie", r.texto)
        self.assertEqual([l.item_id for l in conv.lineas], ["flan"])

    def test_disponibilidad_externa_reemplaza_al_menu(self):
        conv, _ = nueva(disponible=lambda item_id: item_id != "limonada")
        r = decir(conv, "una limonada")
        self.assertIn("no tenemos limonada", r.texto)
        self.assertNotIn("Limonada", conv.responder("qué tienen").texto)

    def test_quitar_parcial_y_total(self):
        conv, _ = nueva()
        decir(conv, "tres limonadas y unas papas")
        r = decir(conv, "quita una limonada")
        self.assertIn("2 limonadas naturales", r.texto)
        r = decir(conv, "cancela las papas")
        self.assertIn("Quité 1 orden de papas fritas", r.texto)
        self.assertFalse(r.terminada)

    def test_terminar_sin_platos(self):
        conv, _ = nueva()
        r = decir(conv, "eso es todo")
        self.assertIn("Aún no tienes nada", r.texto)
        self.assertEqual(conv.estado, "pidiendo")

    def test_cancelar_llamada_no_guarda(self):
        conv, pedidos = nueva()
        r = decir(conv, "una limonada", "cancela el pedido")
        self.assertTrue(r.terminada)
        self.assertEqual(pedidos.listar(), [])

    def test_no_en_confirmacion_vuelve_a_pedir(self):
        conv, _ = nueva()
        decir(conv, "un agua", "listo", "Luis", "paso por él")
        r = decir(conv, "no")
        self.assertEqual(conv.estado, "pidiendo")
        self.assertIn("cambiar", r.texto)

    def test_tres_frases_incomprensibles_pasan_a_persona(self):
        conv, _ = nueva()
        r = decir(conv, "asdf", "qwerty", "zzz")
        self.assertTrue(r.terminada)
        self.assertIn("persona", r.texto)

    def test_pedir_persona(self):
        conv, _ = nueva()
        self.assertTrue(decir(conv, "quiero hablar con una persona").terminada)

    def test_cantidad_maxima(self):
        conv, _ = nueva()
        decir(conv, "500 aguas")
        self.assertEqual(conv.lineas[0].cantidad, 20)

    def test_texto_vacio(self):
        conv, _ = nueva()
        self.assertIn("no te escuché", decir(conv, "   ").texto)

    # ---- casos de la revisión independiente ----
    def test_no_quiero_nada_mas_cierra_el_pedido(self):
        conv, _ = nueva()
        r = decir(conv, "dos limonadas", "no quiero nada más")
        self.assertFalse(r.terminada)
        self.assertEqual(conv.estado, "nombre")

    def test_negaciones_quitan(self):
        conv, _ = nueva()
        decir(conv, "dos hamburguesas clásicas", "no quiero la hamburguesa clásica")
        self.assertEqual(conv.lineas, [])
        conv, _ = nueva()
        decir(conv, "una pizza margarita y un agua", "sin la pizza margarita")
        self.assertEqual([l.item_id for l in conv.lineas], ["agua"])

    def test_confirmacion_con_cambio_no_guarda(self):
        conv, pedidos = nueva()
        decir(conv, "una pizza pepperoni y una limonada", "listo", "Ana", "paso a recoger")
        r = decir(conv, "sí, pero quita la limonada")
        self.assertEqual(pedidos.listar(), [])
        self.assertIn("confirmo así", r.texto)
        r = decir(conv, "eso es todo")
        self.assertIn("Te confirmo: 1 pizza pepperoni, en total $12.50", r.texto)
        r = decir(conv, "sí")
        self.assertEqual(pedidos.listar()[0]["total"], 12.5)

    def test_confirmacion_no_hay_problema_es_si_y_si_no_es_molestia_agrega(self):
        conv, pedidos = nueva()
        decir(conv, "un agua", "listo", "Ana", "paso a recoger")
        decir(conv, "si no es molestia agrega una gaseosa")
        self.assertEqual(sorted(l.item_id for l in conv.lineas), ["agua", "gaseosa"])
        decir(conv, "nada más")
        self.assertTrue(decir(conv, "no hay problema").terminada)
        self.assertEqual(pedidos.listar()[0]["total"], 3.5)

    def test_pregunta_de_precio_no_anota(self):
        conv, _ = nueva()
        r = decir(conv, "cuánto cuesta la pizza pepperoni")
        self.assertIn("$12.50", r.texto)
        self.assertEqual(conv.lineas, [])
        decir(conv, "sí")
        self.assertEqual([l.item_id for l in conv.lineas], ["pizza-pepperoni"])

    def test_aclaracion_con_varios_platos(self):
        conv, _ = nueva()
        decir(conv, "dos hamburguesas", "una bbq y una clásica")
        self.assertEqual({l.item_id: l.cantidad for l in conv.lineas},
                         {"hamburguesa-bbq": 1, "hamburguesa-clasica": 1})
        conv, _ = nueva()
        decir(conv, "una hamburguesa", "la bbq y dos limonadas")
        self.assertEqual({l.item_id: l.cantidad for l in conv.lineas}, {"hamburguesa-bbq": 1, "limonada": 2})

    def test_sustituciones(self):
        conv, _ = nueva()
        decir(conv, "una limonada", "ya no quiero la limonada, mejor una gaseosa")
        self.assertEqual([l.item_id for l in conv.lineas], ["gaseosa"])
        conv, _ = nueva()
        decir(conv, "una pizza margarita", "no, mejor una pepperoni")
        self.assertEqual([l.item_id for l in conv.lineas], ["pizza-pepperoni"])

    def test_no_al_inicio_sin_mejor_no_reemplaza(self):
        conv, _ = nueva()
        decir(conv, "una pizza margarita", "no sé, también una limonada")
        self.assertEqual(sorted(l.item_id for l in conv.lineas), ["limonada", "pizza-margarita"])

    def test_nombre_con_palabra_de_humano(self):
        conv, _ = nueva()
        r = decir(conv, "un agua", "listo", "Pedro Persona")
        self.assertFalse(r.terminada)
        self.assertEqual(conv.nombre, "Pedro Persona")


class ServidorTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = App(Menu.cargar(), Pedidos(":memory:"), ia=False)
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), crear_handler(cls.app))
        cls.base = f"http://127.0.0.1:{cls.srv.server_address[1]}"
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def pedir(self, ruta, datos=None, tipo="application/json"):
        cuerpo = None if datos is None else (datos if isinstance(datos, bytes) else json.dumps(datos).encode())
        req = urllib.request.Request(self.base + ruta, data=cuerpo, headers={"Content-Type": tipo})
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, r.headers, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.headers, e.read()

    def test_llamada_completa_por_api(self):
        st, _, b = self.pedir("/api/llamadas", {"telefono": "5550002"})
        self.assertEqual(st, 201)
        lid = json.loads(b)["llamada_id"]
        for frase in ["dos aguas", "eso es todo", "Marta", "paso a recoger"]:
            st, _, b = self.pedir(f"/api/llamadas/{lid}/mensajes", {"texto": frase})
            self.assertEqual(st, 200)
        st, _, b = self.pedir(f"/api/llamadas/{lid}/mensajes", {"texto": "sí"})
        r = json.loads(b)
        self.assertTrue(r["terminada"])
        st, _, b = self.pedir("/api/pedidos")
        ids = [p["id"] for p in json.loads(b)["pedidos"]]
        self.assertIn(r["pedido_id"], ids)

    def test_paginas_y_cabeceras(self):
        for ruta in ["/", "/pedidos", "/static/llamada.js", "/static/estilo.css"]:
            st, h, _ = self.pedir(ruta)
            self.assertEqual(st, 200, ruta)
            self.assertIn("default-src 'none'", h["Content-Security-Policy"])

    def test_misma_llamada_en_paralelo_guarda_un_solo_pedido(self):
        st, _, b = self.pedir("/api/llamadas", {})
        lid = json.loads(b)["llamada_id"]
        for frase in ["un flan", "listo", "Eva", "paso a recoger"]:
            self.pedir(f"/api/llamadas/{lid}/mensajes", {"texto": frase})
        antes = len(self.app.pedidos.listar())
        hilos = [threading.Thread(target=self.app.mensaje, args=(lid, "sí")) for _ in range(8)]
        for h in hilos:
            h.start()
        for h in hilos:
            h.join()
        self.assertEqual(len(self.app.pedidos.listar()), antes + 1)

    def test_host_ajeno_rechazado(self):
        req = urllib.request.Request(self.base + "/api/pedidos", headers={"Host": "atacante.example"})
        with self.assertRaises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(req)
        self.assertEqual(e.exception.code, 421)

    def test_errores(self):
        st, h, b = self.pedir("/api/llamadas/no-existe/mensajes", {"texto": "hola"})
        self.assertEqual((st, h["Content-Type"].split(";")[0]), (404, "application/problem+json"))
        st, _, _ = self.pedir("/api/llamadas", b"no es json")
        self.assertEqual(st, 400)
        st, _, _ = self.pedir("/api/llamadas", {"x": 1}, tipo="text/plain")
        self.assertEqual(st, 400)
        st, _, _ = self.pedir("/api/llamadas", {"x": "y" * 5000})
        self.assertEqual(st, 400)
        st, _, _ = self.pedir("/static/../servidor.py")
        self.assertEqual(st, 404)
        st, _, b = self.pedir("/api/llamadas", {})
        lid = json.loads(b)["llamada_id"]
        st, _, _ = self.pedir(f"/api/llamadas/{lid}/mensajes", {"texto": 5})
        self.assertEqual(st, 422)


if __name__ == "__main__":
    unittest.main()
