"use strict";
(() => {
  const $ = (id) => document.getElementById(id);
  const el = (tag, clase, texto) => {
    const n = document.createElement(tag);
    if (clase) n.className = clase;
    if (texto !== undefined) n.textContent = texto;
    return n;
  };
  let moneda = "$";
  let firma = null;

  function tarjeta(p) {
    const art = el("article", "pedido");
    const cab = el("div", "cabecera");
    cab.append(el("h2", "", `Pedido #${p.id} · ${p.cliente}`),
      el("span", `etiqueta ${p.modalidad}`, p.modalidad === "domicilio" ? "Domicilio" : "Para recoger"));
    art.append(cab);
    const fecha = new Date(p.creado).toLocaleString("es");
    art.append(el("p", "meta", `${fecha}${p.telefono ? " · Tel. " + p.telefono : ""}`));
    if (p.direccion) art.append(el("p", "meta", `Dirección: ${p.direccion}`));
    const ul = el("ul", "lineas");
    for (const l of p.lineas) ul.append(el("li", "", `${l.cantidad} × ${l.nombre} — ${moneda}${(l.cantidad * l.precio_unitario).toFixed(2)}`));
    art.append(ul, el("p", "total", `Total: ${moneda}${p.total.toFixed(2)}`));
    const det = el("details");
    det.append(el("summary", "", "Ver conversación"));
    const ol = el("ol", "chat compacto");
    for (const t of p.transcripcion) {
      const li = el("li", t.quien);
      li.append(el("span", "quien", t.quien === "bot" ? "Bot" : "Cliente"), el("p", "", t.texto));
      ol.append(li);
    }
    det.append(ol);
    art.append(det);
    return art;
  }

  async function cargar() {
    try {
      const r = await fetch("/api/pedidos");
      if (!r.ok) throw new Error(`Error ${r.status}`);
      const { pedidos } = await r.json();
      $("actualizado").textContent = `Última actualización: ${new Date().toLocaleTimeString("es")}.`;
      $("error").hidden = true;
      const nueva = pedidos.map((p) => p.id).join(",");
      if (nueva === firma) return; // sin cambios: no tocar el DOM ni el foco
      firma = nueva;
      const enfocado = document.activeElement && document.activeElement.closest("article")?.dataset.id;
      const abiertos = new Set([...document.querySelectorAll("details[open]")].map((d) => d.closest("article").dataset.id));
      $("lista").replaceChildren(...pedidos.map((p) => {
        const t = tarjeta(p);
        t.dataset.id = p.id;
        if (abiertos.has(String(p.id))) t.querySelector("details").open = true;
        return t;
      }));
      $("vacio").hidden = pedidos.length > 0;
      if (enfocado) document.querySelector(`article[data-id="${CSS.escape(enfocado)}"] summary`)?.focus();
    } catch (e) {
      $("error").textContent = `No se pudieron cargar los pedidos (${e.message}). Revisa que el servidor siga encendido.`;
      $("error").hidden = false;
    }
  }

  fetch("/api/menu").then((r) => r.json()).then((m) => { moneda = m.moneda || "$"; }).catch(() => {}).finally(() => {
    cargar();
    setInterval(cargar, 5000);
  });
})();
