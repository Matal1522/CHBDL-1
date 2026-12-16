"""Motor de conversación del bot de pedidos por teléfono.

No depende del canal: recibe texto y devuelve texto. Hoy lo usan la consola y
la página de simulación; una llamada real solo cambia el transporte (voz a
texto antes y texto a voz después). Las reglas son deterministas, sin modelo
de IA, para poder probarlo sin claves ni costo.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Callable, Optional

from .menu import Menu, normalizar, raiz

NUMEROS = {"un": 1, "una": 1, "uno": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6,
           "siete": 7, "ocho": 8, "nueve": 9, "diez": 10, "par": 2}
MAX_CANTIDAD = 20

SI = {"si", "claro", "correcto", "confirmo", "dale", "ok", "okay", "perfecto", "exacto", "va", "vale", "listo", "afirmativo", "eso"}
NO = {"no", "nop", "negativo"}
FIN_PEDIDO = ["eso es todo", "es todo", "nada mas", "seria todo", "eso seria", "solo eso", "ya esta", "terminar",
              "eso nomas", "nada", "listo", "ya"]
VER_MENU = ["menu", "carta", "que tienen", "que tienes", "que venden", "que hay", "opciones", "que me recomiendas"]
TOTAL = ["cuanto", "total", "resumen", "que llevo", "que tengo", "como va"]
QUITAR = ["quita", "quitar", "quitale", "quitame", "elimina", "eliminar", "borra", "borrar", "saca", "sacar", "ya no quiero", "mejor no", "no quiero", "no me pongas",
          "no me traigas", "sin la", "sin el", "sin las", "sin los"]
CANCELAR = ["cancela", "cancelar", "cancelalo", "olvidalo"]
CAMBIO = ["cambialo por", "cambiala por", "cambia", "en vez", "en lugar"]
PREGUNTA = ["cuanto cuesta", "cuanto vale", "cuanto sale", "cuanto es", "precio", "tienen", "tienes", "hay", "venden"]
PEDIR = ["quiero", "quisiera", "dame", "deme", "ponme", "me da", "me das", "agrega", "agregame", "anade", "trae", "traeme", "manda", "pido", "pedir"]
HUMANO = ["persona", "humano", "encargado", "operador", "asesor", "gerente", "alguien real"]
RECOGER = ["recoger", "recojo", "paso", "pasar", "llevar", "retiro", "retirar", "local", "voy por", "busco"]
DOMICILIO = ["domicilio", "envio", "enviar", "envien", "manden", "mandar", "delivery", "a mi casa", "a casa", "traigan", "entrega"]


def _contiene(texto: str, frases: list[str]) -> bool:
    return any(re.search(rf"\b{re.escape(f)}\b", texto) for f in frases)


@dataclass
class Linea:
    item_id: str
    cantidad: int


@dataclass
class Respuesta:
    texto: str
    terminada: bool = False
    pedido_id: Optional[int] = None


@dataclass
class Conversacion:
    menu: Menu
    guardar_pedido: Callable[[dict], int]
    telefono: str = ""
    estado: str = "pidiendo"  # pidiendo → nombre → modalidad → direccion → confirmar → terminada
    lineas: list[Linea] = field(default_factory=list)
    nombre: str = ""
    modalidad: str = ""
    direccion: str = ""
    aclarar: Optional[dict] = None  # {"cantidad": n, "opciones": [item_id, ...]}
    sin_entender: int = 0
    ofrecido: Optional[list[str]] = None  # platos por los que preguntó el precio
    ultimo: Optional[str] = None  # último plato anotado
    transcripcion: list[tuple[str, str]] = field(default_factory=list)
    modo = "reglas"  # "ia" en ConversacionIA

    # ---- API pública -------------------------------------------------------
    def saludar(self) -> Respuesta:
        r = Respuesta(self.saludar_texto())
        self.transcripcion.append(("bot", r.texto))
        return r

    def saludar_texto(self) -> str:
        return (f"Hola, gracias por llamar a {self.menu.restaurante}. Soy el asistente de pedidos. "
                "¿Qué te gustaría pedir? Si quieres, te leo el menú.")

    def responder(self, texto: str) -> Respuesta:
        self.transcripcion.append(("cliente", texto))
        if self.estado == "terminada":
            r = Respuesta("La llamada ya terminó. Gracias.", terminada=True)
        else:
            r = self._responder(normalizar(texto), texto.strip())
        self.transcripcion.append(("bot", r.texto))
        return r

    def total(self) -> float:
        return sum(self.menu.item(l.item_id).precio * l.cantidad for l in self.lineas)

    # ---- lógica ------------------------------------------------------------
    def _responder(self, t: str, original: str) -> Respuesta:
        if not t:
            return Respuesta("Perdona, no te escuché. ¿Me lo repites?")
        # En nombre y dirección cualquier palabra puede ser parte del dato ("Pedro Persona").
        if self.estado not in ("nombre", "direccion") and _contiene(t, HUMANO):
            self.estado = "terminada"
            return Respuesta("Claro, te comunico con una persona del restaurante. Un momento, por favor.", terminada=True)
        menciona_plato = any(h[2] == "item" for h in self.menu.buscar(raiz(t)))
        if _contiene(t, CANCELAR) and not menciona_plato and not _contiene(t, FIN_PEDIDO):
            self.estado = "terminada"
            return Respuesta("Listo, cancelé el pedido. Gracias por llamar, que tengas buen día.", terminada=True)
        manejador = getattr(self, f"_estado_{self.estado}")
        return manejador(t, original)

    def _estado_pidiendo(self, t: str, original: str) -> Respuesta:
        palabras = t.split()
        tokens = raiz(t)
        hallados = self.menu.buscar(tokens)
        items = [h for h in hallados if h[2] == "item"]

        # Respuesta a "¿te lo anoto?" tras una pregunta de precio.
        if self.ofrecido and not hallados and palabras and palabras[0] in SI:
            ofrecido, self.ofrecido = self.ofrecido, None
            return self._agregar([(i, 1) for i in ofrecido])
        self.ofrecido = None

        if self.aclarar and not hallados and set(palabras) & NO:
            self.aclarar = None
            return Respuesta("De acuerdo. ¿Qué más te gustaría?")
        if self.aclarar:
            elegido = [h for h in items if h[3] in self.aclarar["opciones"]]
            if elegido:
                cant_defecto = self.aclarar["cantidad"]
                self.aclarar = None
                pedidos = [(h[3], self._cantidad(palabras, h[0]) or (cant_defecto if h is elegido[0] else 1))
                           for h in items]
                return self._agregar(pedidos)
            if not hallados:
                return Respuesta("¿Cuál de estas prefieres? " + self._lista(self.aclarar["opciones"]))
            self.aclarar = None

        if items and _contiene(t, PREGUNTA) and not _contiene(t, PEDIR) \
                and not any(self._cantidad(palabras, h[0]) for h in items):
            return self._informar([h[3] for h in items])

        if items and (_contiene(t, QUITAR) or _contiene(t, CANCELAR) or _contiene(t, CAMBIO)
                      or (palabras[0] in NO and self.lineas and "mejor" in palabras)):
            return self._cambiar(palabras, items)

        pedidos, categorias = [], []
        for ini, _fin, tipo, destino in hallados:
            if tipo == "item":
                pedidos.append((destino, self._cantidad(palabras, ini) or 1))
            else:
                categorias.append((destino, self._cantidad(palabras, ini)))
        if pedidos or categorias:
            respuesta = self._agregar(pedidos) if pedidos else None
            if categorias:
                cat_id, cant = categorias[0]
                opciones = [i.id for i in self.menu.de_categoria(cat_id) if self.menu.esta_disponible(i.id)]
                self.aclarar = {"cantidad": cant or 1, "opciones": opciones}
                nombre = self.menu.categoria(cat_id).nombre.lower()
                pregunta = f"De {nombre} tenemos: {self._lista(opciones, precios=True)}. ¿Cuál quieres?"
                return Respuesta(f"{respuesta.texto.removesuffix(' ¿Algo más?')} {pregunta}" if respuesta else pregunta)
            return respuesta

        if _contiene(t, VER_MENU):
            return Respuesta(self._leer_menu())
        if _contiene(t, TOTAL):
            if not self.lineas:
                return Respuesta("Todavía no has pedido nada. ¿Qué te gustaría?")
            return Respuesta(f"Llevas {self._resumen()}. ¿Algo más?")
        if _contiene(t, FIN_PEDIDO) or (set(palabras) & NO and self.lineas):
            if not self.lineas:
                return Respuesta("Aún no tienes nada en el pedido. ¿Qué te gustaría pedir?")
            if self.nombre and self.modalidad:  # ya había datos: volvió a cambiar desde la confirmación
                self.estado = "confirmar"
                return Respuesta(self._confirmacion())
            self.estado = "nombre"
            return Respuesta(f"Perfecto. Llevas {self._resumen()}. ¿A nombre de quién dejo el pedido?")
        return self._no_entendi()

    def _estado_nombre(self, t: str, original: str) -> Respuesta:
        nombre = re.sub(r"(?i)^\s*(me llamo|mi nombre es|soy|a nombre de|es para|para)\s+", "", original)
        nombre = re.sub(r"[^\wáéíóúñü' -]", "", nombre, flags=re.IGNORECASE).strip()
        if not nombre or len(nombre) > 60:
            return Respuesta("¿Me dices tu nombre, por favor?")
        self.nombre = " ".join(p.capitalize() for p in nombre.split())
        self.estado = "modalidad"
        return Respuesta(f"Gracias, {self.nombre}. ¿Lo pasas a recoger o te lo enviamos a domicilio?")

    def _estado_modalidad(self, t: str, original: str) -> Respuesta:
        if _contiene(t, DOMICILIO):
            self.modalidad = "domicilio"
            self.estado = "direccion"
            return Respuesta("¿A qué dirección te lo enviamos?")
        if _contiene(t, RECOGER):
            self.modalidad = "recoger"
            self.estado = "confirmar"
            return Respuesta(self._confirmacion())
        return Respuesta("Perdona, ¿lo pasas a recoger o lo enviamos a domicilio?")

    def _estado_direccion(self, t: str, original: str) -> Respuesta:
        if len(t) < 6 or not re.search(r"\d", t):
            return Respuesta("Necesito la dirección completa, con calle y número. ¿Me la repites?")
        self.direccion = original[:200]
        self.estado = "confirmar"
        return Respuesta(self._confirmacion())

    def _estado_confirmar(self, t: str, original: str) -> Respuesta:
        palabras = t.split()
        quiere_cambiar = (any(h[2] == "item" for h in self.menu.buscar(raiz(t))) or _contiene(t, QUITAR)
                          or _contiene(t, CAMBIO) or _contiene(t, ["pero", "agrega", "agregale", "anade", "cambia"]))
        if quiere_cambiar:
            self.estado = "pidiendo"
            r = self._estado_pidiendo(t, original)
            if self.estado == "pidiendo" and self.lineas:
                return Respuesta(r.texto.removesuffix(" ¿Algo más?") + " ¿Algo más, o confirmo así?")
            return r
        si = (palabras[0] in SI or t.startswith("no hay problema")) and "pero" not in palabras
        if si:
            pedido_id = self.guardar_pedido(self.pedido())
            self.estado = "terminada"
            minutos = self.menu.tiempo_domicilio if self.modalidad == "domicilio" else self.menu.tiempo_recoger
            cuando = f"llega en unos {minutos} minutos" if self.modalidad == "domicilio" else f"estará listo en unos {minutos} minutos"
            return Respuesta(f"¡Listo! Tu pedido número {pedido_id} {cuando}. Gracias por llamar, {self.nombre}.",
                             terminada=True, pedido_id=pedido_id)
        if palabras[0] in NO:
            self.estado = "pidiendo"
            return Respuesta("Sin problema. ¿Qué quieres cambiar? Puedes agregar o quitar platos.")
        return Respuesta("¿Confirmo el pedido? Responde sí o no.")

    # ---- ayudas ------------------------------------------------------------
    def _cantidad(self, palabras: list[str], ini: int) -> Optional[int]:
        """Busca un número justo antes del plato ("dos hamburguesas", "2 de papas")."""
        for j in range(ini - 1, max(ini - 4, -1), -1):
            p = palabras[j]
            if p.isdigit():
                return max(1, min(int(p), MAX_CANTIDAD))
            if p in NUMEROS:
                return NUMEROS[p]
            if p not in {"de", "la", "las", "el", "los", "orden", "ordenes", "porcion", "porciones"}:
                break
        return None

    def _agregar(self, pedidos: list[tuple[str, int]]) -> Respuesta:
        agregados, agotados = [], []
        for item_id, cant in pedidos:
            if not self.menu.esta_disponible(item_id):
                agotados.append(self.menu.item(item_id).nombre)
                continue
            linea = next((l for l in self.lineas if l.item_id == item_id), None)
            if linea:
                linea.cantidad = min(linea.cantidad + cant, MAX_CANTIDAD)
            else:
                self.lineas.append(Linea(item_id, cant))
            agregados.append(self.menu.item(item_id).con_cantidad(cant))
            self.ultimo = item_id
        self.sin_entender = 0
        partes = []
        if agregados:
            partes.append(f"Anotado: {self._unir(agregados)}.")
        if agotados:
            partes.append(f"Lo siento, hoy no tenemos {self._unir([a[:1].lower() + a[1:] for a in agotados])}.")
        partes.append("¿Algo más?")
        return Respuesta(" ".join(partes))

    def _informar(self, ids: list[str]) -> Respuesta:
        partes, disponibles = [], []
        for i in dict.fromkeys(ids):
            it = self.menu.item(i)
            if self.menu.esta_disponible(i):
                partes.append(f"{it.nombre} cuesta {self.menu.precio(it.precio)}")
                disponibles.append(i)
            else:
                partes.append(f"hoy no tenemos {it.nombre[:1].lower()}{it.nombre[1:]}")
        texto = ". ".join(p[:1].upper() + p[1:] for p in partes) + "."
        if disponibles:
            self.ofrecido = disponibles
            return Respuesta(f"{texto} ¿Te lo anoto?")
        return Respuesta(f"{texto} ¿Algo más?")

    def _cambiar(self, palabras: list[str], items) -> Respuesta:
        """Quita lo que se nombra antes de "mejor"/"por" y agrega lo que viene después."""
        corte = next((i for i, p in enumerate(palabras) if p in {"mejor", "por", "cambialo", "cambiala", "cambia"}), None)
        antes = [h for h in items if corte is None or h[0] < corte]
        despues = [h for h in items if corte is not None and h[0] > corte]
        en_pedido = {l.item_id for l in self.lineas}
        quitar = [h for h in antes if h[3] in en_pedido]
        if not quitar and palabras[0] in NO and self.ultimo and self.ultimo in en_pedido and (despues or antes):
            # "no, mejor una pepperoni": reemplaza lo último que se anotó.
            linea = next(l for l in self.lineas if l.item_id == self.ultimo)
            self.lineas.remove(linea)
            quitados = [self.menu.item(linea.item_id).con_cantidad(linea.cantidad)]
            agregar = despues or antes
        else:
            quitados = self._quitar_lineas(palabras, quitar)
            agregar = despues
        partes = []
        if quitados:
            partes.append(f"Quité {self._unir(quitados)}.")
        elif not agregar:
            return Respuesta("Eso no estaba en tu pedido. ¿Algo más?")
        if agregar:
            partes.append(self._agregar([(h[3], self._cantidad(palabras, h[0]) or 1) for h in agregar]).texto
                          .removesuffix(" ¿Algo más?"))
        partes.append(f"Ahora llevas {self._resumen()}." if self.lineas else "Tu pedido quedó vacío.")
        return Respuesta(" ".join(partes) + " ¿Algo más?")

    def _quitar_lineas(self, palabras: list[str], hallados) -> list[str]:
        quitados = []
        for ini, _fin, _tipo, destino in hallados:
            linea = next((l for l in self.lineas if l.item_id == destino), None)
            if not linea:
                continue
            cant = self._cantidad(palabras, ini)
            if cant and cant < linea.cantidad:
                linea.cantidad -= cant
            else:
                cant = linea.cantidad
                self.lineas.remove(linea)
            quitados.append(self.menu.item(destino).con_cantidad(cant))
        return quitados

    def _no_entendi(self) -> Respuesta:
        self.sin_entender += 1
        if self.sin_entender >= 3:
            self.estado = "terminada"
            return Respuesta("Disculpa, no logro entenderte. Te comunico con una persona del restaurante.", terminada=True)
        return Respuesta("Perdona, no entendí. Puedes decirme un plato, por ejemplo \"dos hamburguesas clásicas\", "
                         "o pedirme que te lea el menú.")

    def _leer_menu(self) -> str:
        partes = []
        for c in self.menu.categorias:
            ids = [i.id for i in self.menu.de_categoria(c.id) if self.menu.esta_disponible(i.id)]
            if ids:
                partes.append(f"{c.nombre}: {self._lista(ids, precios=True)}")
        return "Este es nuestro menú. " + ". ".join(partes) + ". ¿Qué te gustaría?"

    def _lista(self, ids: list[str], precios: bool = False) -> str:
        nombres = [f"{self.menu.item(i).nombre} a {self.menu.precio(self.menu.item(i).precio)}" if precios
                   else self.menu.item(i).nombre for i in ids]
        return self._unir(nombres, "o" if not precios else "y")

    @staticmethod
    def _unir(partes: list[str], conj: str = "y") -> str:
        return partes[0] if len(partes) == 1 else ", ".join(partes[:-1]) + f" {conj} " + partes[-1]

    def _resumen(self) -> str:
        cosas = [self.menu.item(l.item_id).con_cantidad(l.cantidad) for l in self.lineas]
        return f"{self._unir(cosas)}, en total {self.menu.precio(self.total())}"

    def _confirmacion(self) -> str:
        entrega = f"a domicilio en {self.direccion}" if self.modalidad == "domicilio" else "para recoger"
        return f"Te confirmo: {self._resumen()}, a nombre de {self.nombre}, {entrega}. ¿Confirmo el pedido?"

    def pedido(self) -> dict:
        return {
            "cliente": self.nombre,
            "telefono": self.telefono,
            "modalidad": self.modalidad,
            "direccion": self.direccion,
            "lineas": [{"item_id": l.item_id, "nombre": self.menu.item(l.item_id).nombre, "cantidad": l.cantidad,
                        "precio_unitario": self.menu.item(l.item_id).precio} for l in self.lineas],
            "total": round(self.total(), 2),
            "transcripcion": [{"quien": q, "texto": x} for q, x in self.transcripcion],
        }
