"""Carta del restaurante: carga, búsqueda por texto y disponibilidad.

La disponibilidad sale hoy del campo `disponible` de menu.json. Cuando exista
un sistema de inventario, basta con pasar otra función `disponible(item_id)`
a `Menu` sin tocar el motor de conversación.
"""
from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

MENU_PATH = Path(__file__).resolve().parent / "menu.json"


def normalizar(texto: str) -> str:
    """Minúsculas, sin tildes (la ñ queda como n) ni signos; espacios simples."""
    texto = unicodedata.normalize("NFD", texto.lower())
    texto = "".join(c for c in texto if unicodedata.category(c) != "Mn")
    return " ".join(re.sub(r"[^a-z0-9]+", " ", texto).split())


def singular(palabra: str) -> str:
    """Singular aproximado en español, suficiente para emparejar platos."""
    if len(palabra) > 4 and palabra.endswith("es") and palabra[-3] in "lnrdzj":
        return palabra[:-2]
    if len(palabra) > 3 and palabra.endswith("s"):
        return palabra[:-1]
    return palabra


def raiz(texto: str) -> list[str]:
    return [singular(p) for p in normalizar(texto).split()]


@dataclass
class Item:
    id: str
    nombre: str
    categoria: str
    precio: float
    alias: list[str]
    disponible: bool = True
    plural: str = ""

    def con_cantidad(self, n: int) -> str:
        """"1 hamburguesa clásica", "2 hamburguesas clásicas"."""
        texto = (self.plural or self.nombre) if n > 1 else self.nombre
        return f"{n} {texto[:1].lower()}{texto[1:]}"


@dataclass
class Categoria:
    id: str
    nombre: str
    alias: list[str] = field(default_factory=list)


class Menu:
    def __init__(self, datos: dict, disponible: Optional[Callable[[str], bool]] = None):
        self.restaurante: str = datos.get("restaurante", "el restaurante")
        self.moneda: str = datos.get("moneda", "$")
        self.tiempo_recoger: int = int(datos.get("tiempo_recoger_min", 20))
        self.tiempo_domicilio: int = int(datos.get("tiempo_domicilio_min", 40))
        self.categorias = [Categoria(c["id"], c["nombre"], c.get("alias", [])) for c in datos["categorias"]]
        self.items = [Item(i["id"], i["nombre"], i["categoria"], float(i["precio"]), i.get("alias", []),
                           bool(i.get("disponible", True)), i.get("plural", "")) for i in datos["items"]]
        self._por_id = {i.id: i for i in self.items}
        self._disponible = disponible
        # Patrones: (tokens del alias, tipo, destino). Se prueban de más largo a más corto.
        self._patrones: list[tuple[list[str], str, str]] = []
        for it in self.items:
            for a in {it.nombre, *it.alias}:
                self._patrones.append((raiz(a), "item", it.id))
        for c in self.categorias:
            for a in {c.nombre, c.id, *c.alias}:
                self._patrones.append((raiz(a), "categoria", c.id))
        self._patrones.sort(key=lambda p: -len(p[0]))

    @classmethod
    def cargar(cls, ruta: Path | str = MENU_PATH, disponible: Optional[Callable[[str], bool]] = None) -> "Menu":
        with open(ruta, encoding="utf-8") as f:
            return cls(json.load(f), disponible)

    def item(self, item_id: str) -> Item:
        return self._por_id[item_id]

    def esta_disponible(self, item_id: str) -> bool:
        if self._disponible is not None:
            return bool(self._disponible(item_id))
        return self._por_id[item_id].disponible

    def de_categoria(self, cat_id: str) -> list[Item]:
        return [i for i in self.items if i.categoria == cat_id]

    def categoria(self, cat_id: str) -> Categoria:
        return next(c for c in self.categorias if c.id == cat_id)

    def precio(self, valor: float) -> str:
        return f"{self.moneda}{valor:,.2f}"

    def buscar(self, tokens: list[str]) -> list[tuple[int, int, str, str]]:
        """Encuentra platos y categorías en una lista de tokens ya en singular.

        Devuelve (inicio, fin, tipo, id) sin solapes, en orden de aparición.
        """
        usados = [False] * len(tokens)
        hallados = []
        for patron, tipo, destino in self._patrones:
            n = len(patron)
            if n == 0:
                continue
            for i in range(len(tokens) - n + 1):
                if tokens[i:i + n] == patron and not any(usados[i:i + n]):
                    hallados.append((i, i + n, tipo, destino))
                    for k in range(i, i + n):
                        usados[k] = True
        return sorted(hallados)

    def a_dict(self) -> dict:
        return {
            "restaurante": self.restaurante,
            "moneda": self.moneda,
            "categorias": [
                {"id": c.id, "nombre": c.nombre,
                 "items": [{"id": i.id, "nombre": i.nombre, "precio": i.precio,
                            "disponible": self.esta_disponible(i.id)} for i in self.de_categoria(c.id)]}
                for c in self.categorias
            ],
        }
