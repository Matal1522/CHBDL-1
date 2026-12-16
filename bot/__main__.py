"""Consola del bot. Uso (desde la raíz del repo):

  python3 -m bot llamar [--telefono 5550001]   llamada simulada interactiva
  python3 -m bot simular guion.txt             llamada con un guion (una frase por línea)
  python3 -m bot pedidos [--json]              lista de pedidos guardados
  python3 -m bot servidor [--puerto 8000]      página web de simulación y de pedidos
"""
from __future__ import annotations

import argparse
import json
import sys

from .menu import Menu
from .motor import Conversacion
from .pedidos import Pedidos


def _llamada(frases, telefono: str, db: str | None, eco: bool) -> int:
    pedidos = Pedidos(db)
    conv = Conversacion(Menu.cargar(), pedidos.guardar, telefono=telefono)
    print(f"BOT: {conv.saludar().texto}")
    for frase in frases:
        frase = frase.rstrip("\n")
        if eco:
            print(f"TÚ:  {frase}")
        r = conv.responder(frase)
        print(f"BOT: {r.texto}")
        if r.terminada:
            return 0
    print("(la llamada terminó sin cerrar el pedido)")
    return 1


def _entrada():
    while True:
        try:
            yield input("TÚ:  ")
        except EOFError:
            return


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="python3 -m bot", description="Bot de pedidos por teléfono (simulador)")
    p.add_argument("--db", help="ruta de la base SQLite (por defecto bot/data/pedidos.db o $CHBDL_DB)")
    sub = p.add_subparsers(dest="orden", required=True)
    s = sub.add_parser("llamar", help="llamada simulada interactiva")
    s.add_argument("--telefono", default="")
    s = sub.add_parser("simular", help="llamada con guion")
    s.add_argument("guion")
    s.add_argument("--telefono", default="")
    s = sub.add_parser("pedidos", help="lista los pedidos")
    s.add_argument("--json", action="store_true")
    s = sub.add_parser("servidor", help="página web de simulación")
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--puerto", type=int, default=8000)
    a = p.parse_args(argv)

    if a.orden == "llamar":
        return _llamada(_entrada(), a.telefono, a.db, eco=False)
    if a.orden == "simular":
        with open(a.guion, encoding="utf-8") as f:
            return _llamada([l for l in f if l.strip() and not l.startswith("#")], a.telefono, a.db, eco=True)
    if a.orden == "pedidos":
        lista = Pedidos(a.db).listar()
        if a.json:
            print(json.dumps({"pedidos": lista}, ensure_ascii=False, indent=2))
        elif not lista:
            print("Todavía no hay pedidos.")
        for x in ([] if a.json else lista):
            cosas = ", ".join(f"{l['cantidad']} {l['nombre']}" for l in x["lineas"])
            entrega = f"domicilio: {x['direccion']}" if x["modalidad"] == "domicilio" else "recoger"
            print(f"#{x['id']}  {x['creado']}  {x['cliente']}  ({entrega})  {cosas}  total {x['total']:.2f}")
        return 0
    if a.orden == "servidor":
        from .servidor import servir
        srv = servir(a.host, a.puerto, a.db)
        print(f"Simulador en http://{a.host}:{a.puerto}/  ·  pedidos en http://{a.host}:{a.puerto}/pedidos  (Ctrl+C para salir)")
        try:
            srv.serve_forever()
        except KeyboardInterrupt:
            pass
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
