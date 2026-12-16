"""Botón «Enviar imagen por WhatsApp»: el recibo PNG sale como imagen, gratis y sin servicios externos.

Un enlace de WhatsApp (wa.me) solo lleva texto. Para mandar la imagen se usa el propio navegador:

- Celular: la hoja de compartir del teléfono (Web Share API). Se toca WhatsApp, se elige el chat y
  la imagen sale con el resumen como texto.
- Computador: la imagen se copia al portapapeles y se abre el chat del cliente en WhatsApp Web;
  se pega con Ctrl+V.
- Si el navegador no permite ninguna de las dos: se descarga la imagen y se abre el chat.

Aquí solo se arma el HTML (sin Streamlit), para probarlo; la vista lo muestra con ``st.html``.
"""
from __future__ import annotations

import base64
import json
import re

TEXTO_BOTON = "Enviar imagen por WhatsApp"


def _js(valor: str) -> str:
    """Texto como literal de JavaScript, seguro dentro de <script>."""
    return json.dumps(valor, ensure_ascii=False).replace("</", "<\\/").replace("<!--", "<\\!--")


def _id_seguro(clave: str) -> str:
    return re.sub(r"[^a-z0-9_-]", "", clave.lower())[:60] or "recibo"


def html_boton(png: bytes, nombre_archivo: str, texto: str, enlace_chat: str, clave: str) -> str:
    """HTML + JS del botón que envía el PNG a WhatsApp (celular: compartir; computador: copiar y pegar)."""
    ident = f"lq-wa-{_id_seguro(clave)}"
    datos = base64.b64encode(png).decode("ascii")
    return f"""<div class="lq-compartir">
<button type="button" id="{ident}" class="lq-boton-wa">{TEXTO_BOTON}</button>
<div id="{ident}-msg" class="lq-compartir-msg" role="status"></div>
</div>
<script>
(() => {{
  const btn = document.getElementById({_js(ident)});
  if (!btn || btn.dataset.listo) return;
  btn.dataset.listo = "1";
  const nombre = {_js(nombre_archivo)};
  const texto = {_js(texto)};
  const chat = {_js(enlace_chat)};
  const bin = atob({_js(datos)});
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
  const imagen = new Blob([bytes], {{type: "image/png"}});
  const archivo = new File([imagen], nombre, {{type: "image/png"}});
  const aviso = (t) => {{ const m = document.getElementById({_js(ident + "-msg")}); if (m) m.textContent = t; }};
  const tactil = window.matchMedia("(pointer: coarse)").matches;
  const puedeCompartir = () => !!(navigator.canShare && navigator.canShare({{files: [archivo]}}));
  const compartir = async () => {{
    try {{ await navigator.share({{files: [archivo], text: texto}}); aviso("Imagen compartida."); return true; }}
    catch (e) {{ if (e && e.name === "AbortError") {{ aviso(""); return true; }} return false; }}
  }};
  const copiar = async () => {{
    if (!(navigator.clipboard && window.ClipboardItem)) return false;
    try {{ await navigator.clipboard.write([new ClipboardItem({{"image/png": imagen}})]); }}
    catch (e) {{ return false; }}
    window.open(chat, "_blank", "noopener");
    aviso("Imagen copiada. En el chat de WhatsApp que se abrió, pegue con Ctrl+V y envíe.");
    return true;
  }};
  const descargar = () => {{
    const a = document.createElement("a");
    a.href = URL.createObjectURL(imagen); a.download = nombre;
    document.body.appendChild(a); a.click(); a.remove();
    window.open(chat, "_blank", "noopener");
    aviso("Se descargó la imagen. Adjúntela en el chat de WhatsApp que se abrió.");
  }};
  btn.addEventListener("click", async () => {{
    if (tactil && puedeCompartir() && await compartir()) return;
    if (!tactil && await copiar()) return;
    if (puedeCompartir() && await compartir()) return;
    descargar();
  }});
}})();
</script>"""
