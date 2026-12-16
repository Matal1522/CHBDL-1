"""Servidor web del simulador: página de "llamada" por texto y lista de pedidos.

Solo biblioteca estándar. Escucha en 127.0.0.1 por defecto: es una
herramienta de prueba local, sin autenticación.
"""
from __future__ import annotations

import json
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .menu import Menu
from .ia import crear_conversacion
from .motor import Conversacion
from .pedidos import Pedidos

STATIC = Path(__file__).resolve().parent / "static"
PAGINAS = {"/": "llamada.html", "/pedidos": "pedidos.html"}
TIPOS = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8"}
MAX_CUERPO = 4 * 1024
MAX_TEXTO = 500
MAX_LLAMADAS = 200
CADUCA_S = 30 * 60
CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self'; "
       "base-uri 'none'; frame-ancestors 'none'; form-action 'none'")


class App:
    def __init__(self, menu: Menu, pedidos: Pedidos, ia: bool | None = None, cliente_ia=None):
        self.menu, self.pedidos = menu, pedidos
        self.ia, self.cliente_ia = ia, cliente_ia
        self.llamadas: dict[str, tuple[float, Conversacion, threading.Lock]] = {}
        self.lock = threading.Lock()

    def nueva_llamada(self, telefono: str = "") -> tuple[str, str, str]:
        conv: Conversacion = crear_conversacion(self.menu, self.pedidos.guardar, telefono=telefono[:30],
                                                ia=self.ia, cliente=self.cliente_ia)
        lid = secrets.token_urlsafe(12)
        with self.lock:
            self._limpiar()
            self.llamadas[lid] = (time.time(), conv, threading.Lock())
        return lid, conv.saludar().texto, conv.modo

    def mensaje(self, lid: str, texto: str):
        with self.lock:
            entrada = self.llamadas.get(lid)
            if not entrada:
                return None
            _, conv, candado = entrada
            self.llamadas[lid] = (time.time(), conv, candado)
        with candado:  # una frase a la vez por llamada: evita pedidos duplicados
            r = conv.responder(texto[:MAX_TEXTO])
            return {"texto": r.texto, "terminada": r.terminada, "pedido_id": r.pedido_id, "estado": conv.estado,
                    "modo": conv.modo}

    def _limpiar(self) -> None:
        ahora = time.time()
        for k in [k for k, (t, c, _) in self.llamadas.items() if ahora - t > CADUCA_S or c.estado == "terminada"]:
            del self.llamadas[k]
        while len(self.llamadas) >= MAX_LLAMADAS:
            del self.llamadas[min(self.llamadas, key=lambda k: self.llamadas[k][0])]


def crear_handler(app: App):
    class Handler(BaseHTTPRequestHandler):
        server_version = "chbdl-simulador"
        timeout = 10  # un cliente lento no deja hilos colgados

        def _host_valido(self) -> bool:
            """Solo localhost: frena el DNS rebinding hacia /api/pedidos."""
            host = (self.headers.get("Host") or "").rsplit(":", 1)[0].strip("[]").lower()
            return host in {"127.0.0.1", "localhost", "::1"}

        def log_message(self, fmt, *args):  # sin datos del cliente en consola
            pass

        def _enviar(self, status: int, cuerpo: bytes, tipo: str) -> None:
            self.send_response(status)
            self.send_header("Content-Type", tipo)
            self.send_header("Content-Length", str(len(cuerpo)))
            self.send_header("Content-Security-Policy", CSP)
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(cuerpo)

        def _json(self, status: int, datos) -> None:
            self._enviar(status, json.dumps(datos, ensure_ascii=False).encode(), "application/json; charset=utf-8")

        def _problema(self, status: int, titulo: str, detalle: str = "") -> None:
            cuerpo = json.dumps({"type": "about:blank", "title": titulo, "status": status, "detail": detalle},
                                ensure_ascii=False).encode()
            self._enviar(status, cuerpo, "application/problem+json; charset=utf-8")

        def _leer_json(self):
            try:
                largo = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                largo = -1
            if largo < 0 or largo > MAX_CUERPO:
                return None
            if "application/json" not in (self.headers.get("Content-Type") or ""):
                return None
            try:
                datos = json.loads(self.rfile.read(largo) or b"{}")
            except (ValueError, UnicodeDecodeError):
                return None
            return datos if isinstance(datos, dict) else None

        def do_GET(self):
            if not self._host_valido():
                return self._problema(421, "Host no permitido", "El simulador solo atiende en localhost.")
            ruta = self.path.split("?", 1)[0]
            if ruta in PAGINAS:
                return self._enviar(200, (STATIC / PAGINAS[ruta]).read_bytes(), TIPOS[".html"])
            if ruta.startswith("/static/"):
                nombre = ruta.removeprefix("/static/")
                archivo = STATIC / nombre
                if "/" not in nombre and archivo.suffix in TIPOS and archivo.is_file():
                    return self._enviar(200, archivo.read_bytes(), TIPOS[archivo.suffix])
            if ruta == "/api/menu":
                return self._json(200, app.menu.a_dict())
            if ruta == "/api/pedidos":
                return self._json(200, {"pedidos": app.pedidos.listar()})
            return self._problema(404, "No encontrado")

        def do_POST(self):
            if not self._host_valido():
                return self._problema(421, "Host no permitido", "El simulador solo atiende en localhost.")
            ruta = self.path.split("?", 1)[0]
            datos = self._leer_json()
            if datos is None:
                return self._problema(400, "Solicitud inválida", "Se espera JSON pequeño con Content-Type application/json.")
            if ruta == "/api/llamadas":
                lid, saludo, modo = app.nueva_llamada(str(datos.get("telefono", "")))
                return self._json(201, {"llamada_id": lid, "texto": saludo, "terminada": False, "modo": modo})
            partes = ruta.strip("/").split("/")
            if len(partes) == 4 and partes[:2] == ["api", "llamadas"] and partes[3] == "mensajes":
                texto = datos.get("texto")
                if not isinstance(texto, str):
                    return self._problema(422, "Falta el texto", "Envía {\"texto\": \"...\"}.")
                r = app.mensaje(partes[2], texto)
                if r is None:
                    return self._problema(404, "Llamada no encontrada", "La llamada terminó o caducó; inicia otra.")
                return self._json(200, r)
            return self._problema(404, "No encontrado")

    return Handler


def servir(host: str = "127.0.0.1", puerto: int = 8000, db: str | None = None,
           ia: bool | None = None) -> ThreadingHTTPServer:
    app = App(Menu.cargar(), Pedidos(db), ia=ia)
    return ThreadingHTTPServer((host, puerto), crear_handler(app))
