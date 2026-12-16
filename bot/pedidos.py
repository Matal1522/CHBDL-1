"""Guarda los pedidos en SQLite (archivo local, fuera del repo)."""
from __future__ import annotations

import json
import os
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path

DB_POR_DEFECTO = Path(__file__).resolve().parent / "data" / "pedidos.db"

ESQUEMA = """
CREATE TABLE IF NOT EXISTS pedidos (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  creado TEXT NOT NULL,
  cliente TEXT NOT NULL,
  telefono TEXT NOT NULL DEFAULT '',
  modalidad TEXT NOT NULL CHECK (modalidad IN ('recoger', 'domicilio')),
  direccion TEXT NOT NULL DEFAULT '',
  lineas TEXT NOT NULL,
  total REAL NOT NULL,
  estado TEXT NOT NULL DEFAULT 'nuevo',
  transcripcion TEXT NOT NULL DEFAULT '[]'
);
"""


class Pedidos:
    def __init__(self, ruta: Path | str | None = None):
        self.ruta = str(ruta or os.environ.get("CHBDL_DB") or DB_POR_DEFECTO)
        if self.ruta != ":memory:":
            Path(self.ruta).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._con = sqlite3.connect(self.ruta, check_same_thread=False)
        self._con.row_factory = sqlite3.Row
        self._con.executescript(ESQUEMA)

    def guardar(self, pedido: dict) -> int:
        with self._lock, self._con:
            cur = self._con.execute(
                "INSERT INTO pedidos (creado, cliente, telefono, modalidad, direccion, lineas, total, transcripcion)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (datetime.now(timezone.utc).isoformat(timespec="seconds"), pedido["cliente"], pedido.get("telefono", ""),
                 pedido["modalidad"], pedido.get("direccion", ""), json.dumps(pedido["lineas"], ensure_ascii=False),
                 pedido["total"], json.dumps(pedido.get("transcripcion", []), ensure_ascii=False)))
            return int(cur.lastrowid)

    def listar(self, limite: int = 100) -> list[dict]:
        with self._lock:
            filas = self._con.execute("SELECT * FROM pedidos ORDER BY id DESC LIMIT ?", (limite,)).fetchall()
        return [self._a_dict(f) for f in filas]

    @staticmethod
    def _a_dict(fila: sqlite3.Row) -> dict:
        d = dict(fila)
        d["lineas"] = json.loads(d["lineas"])
        d["transcripcion"] = json.loads(d["transcripcion"])
        return d

    def cerrar(self) -> None:
        self._con.close()
