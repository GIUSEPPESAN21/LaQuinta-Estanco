"""Bloque de marca de SAVA Software: logo grande, nombre, lema, enlace y botones de WhatsApp e Instagram.

Va en el pie de cada pantalla y al final de la barra lateral. Es solo HTML y CSS (sin lógica
de negocio ni Streamlit) para poder probarlo; los datos salen de `core/sava.py`.
Igual en todos los programas de SAVA: si cambia aquí, se cambia en los demás.
"""
from __future__ import annotations

import base64
from html import escape

from core import sava

MENSAJE_WA = "Hola SAVA, vi su programa y quiero información para mi negocio. Mi negocio y ciudad: "

# Íconos como imagen: Streamlit no deja pasar <svg> suelto dentro de st.html.
_SVG_WA = (
    "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24'><path fill='white' d='M12 2a10 10 0 0 0-8.6 "
    "15.1L2 22l5-1.3A10 10 0 1 0 12 2zm0 18.2a8.2 8.2 0 0 1-4.2-1.1l-.3-.2-3 .8.8-2.9-.2-.3A8.2 8.2 0 1 1 12 "
    "20.2z'/><path fill='white' d='M16.5 14.1c-.2-.1-1.5-.7-1.7-.8-.2-.1-.4-.1-.6.1l-.8 1c-.1.2-.3.2-.5.1a6.7 "
    "6.7 0 0 1-3.3-2.9c-.2-.4.2-.4.7-1.3.1-.2 0-.3 0-.4l-.8-1.8c-.2-.5-.4-.4-.6-.4h-.5a1 1 0 0 0-.7.3 3 3 0 0 "
    "0-.9 2.2 5.2 5.2 0 0 0 1.1 2.8 11.9 11.9 0 0 0 4.6 4c1.7.7 2.4.8 3.2.7.5-.1 1.5-.6 1.8-1.2.2-.6.2-1.1.1-1.2z'/></svg>"
)
_SVG_IG = (
    "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24'><rect x='3' y='3' width='18' height='18' rx='5.5' "
    "fill='none' stroke='white' stroke-width='2'/><circle cx='12' cy='12' r='4.2' fill='none' stroke='white' "
    "stroke-width='2'/><circle cx='17.4' cy='6.6' r='1.3' fill='white'/></svg>"
)


def _icono(svg: str) -> str:
    return ("<img alt='' width='18' height='18' src='data:image/svg+xml;base64,"
            + base64.b64encode(svg.encode()).decode("ascii") + "'>")


# Prefijo propio `.svm-` para no chocar con el CSS de cada programa. Tarjeta oscura (kit de marca de SAVA).
CSS = """
<style>
.svm { box-sizing: border-box; background: #0F172A; color: #E2E8F0; border-radius: 16px;
  font-family: Poppins, Inter, system-ui, sans-serif; line-height: 1.35; }
.svm * { box-sizing: border-box; }
.svm-pie { margin: 2.6rem auto 0; max-width: 900px; padding: 1.25rem 1.5rem; display: flex; align-items: center;
  justify-content: center; gap: 1.4rem; box-shadow: 0 6px 20px rgba(15, 23, 42, .18); }
.svm-pie .svm-logo { height: 72px; width: auto; flex: none; }
.svm-texto { display: flex; flex-direction: column; gap: .3rem; min-width: 0; }
.svm-nombre { font-weight: 700; font-size: 1.3rem; color: #FFFFFF; letter-spacing: .01em; }
.svm-lema { font-size: .98rem; color: #CBD5E1; }
.svm-lema b { color: #34D399; font-weight: 600; }
.svm-web { font-size: .9rem; color: #7DD3FC !important; text-decoration: none; font-weight: 600; width: fit-content; }
.svm-web:hover { text-decoration: underline; }
.svm-botones { display: flex; flex-wrap: wrap; gap: .55rem; margin-top: .45rem; }
.svm-btn { display: inline-flex; align-items: center; justify-content: center; gap: .45rem; padding: .55rem 1rem;
  border-radius: 999px; color: #FFFFFF !important; font-weight: 700; font-size: .93rem; text-decoration: none;
  white-space: nowrap; transition: filter .15s; }
.svm-btn:hover { filter: brightness(1.08); }
.svm-wa { background: #1FA855; }
.svm-ig { background: linear-gradient(45deg, #F58529, #DD2A7B 55%, #8134AF); }
.svm-lateral { margin-top: .6rem; padding: 1rem .9rem; text-align: center; }
.svm-lateral .svm-logo { width: 78%; max-width: 190px; height: auto; display: block; margin: 0 auto .5rem; }
.svm-lateral .svm-texto { align-items: center; }
.svm-lateral .svm-nombre { font-size: 1.08rem; }
.svm-lateral .svm-lema { font-size: .82rem; }
.svm-lateral .svm-web { font-size: .8rem; }
.svm-lateral .svm-botones { justify-content: center; gap: .4rem; }
.svm-lateral .svm-btn { flex: 1 1 0; padding: .5rem .6rem; font-size: .85rem; }
.svm-derechos { margin-top: .55rem; font-size: .75rem; color: #94A3B8; }
@media (max-width: 640px) {
  .svm-pie { flex-direction: column; text-align: center; padding: 1.1rem 1rem; gap: .8rem; }
  .svm-pie .svm-logo { height: 60px; }
  .svm-pie .svm-texto { align-items: center; }
  .svm-pie .svm-botones { justify-content: center; }
  .svm-nombre { font-size: 1.15rem; }
}
</style>
"""


def _botones(mensaje_wa: str) -> str:
    wa = escape(sava.enlace_whatsapp(mensaje_wa))
    ig = escape(sava.INSTAGRAM)
    return (
        "<div class='svm-botones'>"
        f"<a class='svm-btn svm-wa' href='{wa}' target='_blank' rel='noopener noreferrer'>{_icono(_SVG_WA)}WhatsApp</a>"
        f"<a class='svm-btn svm-ig' href='{ig}' target='_blank' rel='noopener noreferrer'>{_icono(_SVG_IG)}Instagram</a>"
        "</div>"
    )


def _lema() -> str:
    """El lema con «SAVA» resaltado en verde (etiqueta verde del kit de marca)."""
    lema = escape(sava.LEMA)
    return lema.replace("SAVA", "<b>SAVA</b>", 1)


def bloque_html(logo_uri: str, lateral: bool = False, mensaje_wa: str = MENSAJE_WA, derechos: bool = False) -> str:
    """Tarjeta de marca de SAVA. `logo_uri`: logo blanco como data-URI. `lateral`: versión de la barra lateral."""
    web = escape(sava.WEB)
    texto_web = escape(sava.WEB.removeprefix("https://").removeprefix("http://").rstrip("/"))
    pie = f"<div class='svm-derechos'>{escape(sava.DERECHOS)}</div>" if derechos else ""
    logo = f"<img class='svm-logo' src='{escape(logo_uri)}' alt='Logo de SAVA Software'>" if logo_uri else ""
    clase = "svm svm-lateral" if lateral else "svm svm-pie"
    return (
        f"<div class='{clase}'>{logo}<div class='svm-texto'>"
        f"<div class='svm-nombre'>{escape(sava.EMPRESA)}</div>"
        f"<div class='svm-lema'>{_lema()}</div>"
        f"<a class='svm-web' href='{web}' target='_blank' rel='noopener noreferrer'>{texto_web}</a>"
        f"{_botones(mensaje_wa)}{pie}</div></div>"
    )
