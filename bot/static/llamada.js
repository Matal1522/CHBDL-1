"use strict";
(() => {
  const $ = (id) => document.getElementById(id);
  const chat = $("chat"), texto = $("texto"), enviar = $("enviar"), estado = $("estado"), error = $("error");
  let llamada = null;

  function mostrarError(msg) { error.textContent = msg; error.hidden = !msg; }

  function agregar(quien, contenido) {
    const li = document.createElement("li");
    li.className = quien;
    const etiqueta = document.createElement("span");
    etiqueta.className = "quien";
    etiqueta.textContent = quien === "bot" ? "Bot" : "Tú";
    const p = document.createElement("p");
    p.textContent = contenido;
    li.append(etiqueta, p);
    chat.append(li);
    li.scrollIntoView({ block: "end" });
    if (quien === "bot" && $("voz").checked && "speechSynthesis" in window) {
      const u = new SpeechSynthesisUtterance(contenido);
      u.lang = "es-ES";
      speechSynthesis.speak(u);
    }
  }

  function activa(si) {
    texto.disabled = enviar.disabled = !si;
    $("colgar").disabled = !si;
    $("llamar").disabled = si;
    $("microfono").disabled = !si;
    if (si) texto.focus();
  }

  async function post(url, cuerpo) {
    const r = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(cuerpo) });
    const datos = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(datos.detail || datos.title || `Error ${r.status}`);
    return datos;
  }

  function terminar(motivo) {
    llamada = null;
    activa(false);
    estado.textContent = motivo;
  }

  $("llamar").addEventListener("click", async () => {
    mostrarError("");
    chat.replaceChildren();
    try {
      const r = await post("/api/llamadas", { telefono: $("telefono").value.trim() });
      llamada = r.llamada_id;
      estado.textContent = r.modo === "ia" ? "En llamada · con IA" : "En llamada · sin IA";
      activa(true);
      agregar("bot", r.texto);
    } catch (e) { mostrarError(`No se pudo iniciar la llamada. ${e.message}`); }
  });

  $("colgar").addEventListener("click", () => terminar("Colgaste. El pedido no se guardó."));

  $("form").addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const frase = texto.value.trim();
    if (!frase || !llamada) return;
    texto.value = "";
    agregar("cliente", frase);
    enviar.disabled = true;
    try {
      const r = await post(`/api/llamadas/${encodeURIComponent(llamada)}/mensajes`, { texto: frase });
      agregar("bot", r.texto);
      if (r.terminada) {
        terminar(r.pedido_id ? `Llamada terminada · pedido #${r.pedido_id} guardado` : "Llamada terminada");
      } else { enviar.disabled = false; texto.focus(); }
    } catch (e) {
      mostrarError(e.message);
      enviar.disabled = false;
    }
  });

  // Micrófono: solo si el navegador tiene reconocimiento de voz.
  const Reconocimiento = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (Reconocimiento) {
    const mic = $("microfono");
    mic.hidden = false;
    mic.disabled = true;
    mic.addEventListener("click", () => {
      const rec = new Reconocimiento();
      rec.lang = "es-ES";
      rec.onresult = (e) => { texto.value = e.results[0][0].transcript; $("form").requestSubmit(); };
      rec.onerror = () => mostrarError("No pude escucharte. Revisa el permiso del micrófono o escribe.");
      rec.start();
    });
  }
})();
