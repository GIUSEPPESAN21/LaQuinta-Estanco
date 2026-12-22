"""Tarjeta de SAVA Software: colibrí, nombre, lema, WhatsApp e Instagram, con el color del negocio.

Va en el pie de cada pantalla y al final de la barra lateral. Es solo HTML y CSS (sin lógica
de negocio ni Streamlit) para poder probarlo; los datos salen de `core/sava.py`.
El fondo grafito, el colibrí y el azul son de SAVA; la franja, el rótulo y el resplandor toman el color del negocio
(`--sb-suave` de su paleta, o `acento`). Mismo diseño de las páginas de pago (`sava-web/tools/tarjeta_sava.py`) y
de los demás programas de SAVA: si cambia aquí, se cambia en los demás.
"""
from __future__ import annotations

import base64
import re
from html import escape
from pathlib import Path

from core import sava

MENSAJE_WA = "Hola SAVA, vi su programa y quiero información para mi negocio. Mi negocio y ciudad: "

_COLIBRI = Path(__file__).resolve().parent.parent / "assets" / "sava-colibri.png"
_HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")

# Íconos como imagen: Streamlit no deja pasar <svg> suelto dentro de st.html.
_TRAZO = "fill='none' stroke='{}' stroke-width='2.2' stroke-linecap='round' stroke-linejoin='round'"
_SVG_WA = (
    f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' {_TRAZO.format('#06301A')}>"
    "<path d='M3 21l1.7-5A8.5 8.5 0 1 1 8 19.3L3 21z'/><path d='M9 10c0 3 2 5 5 5l1.3-1.3-2-1-1 .8c-1-.4-1.8-1.2-2.2-2.2"
    "l.8-1-1-2L9 10z'/></svg>"
)
_SVG_IG = (
    f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' {_TRAZO.format('#FFFFFF')}>"
    "<rect x='3' y='3' width='18' height='18' rx='5'/><circle cx='12' cy='12' r='4'/>"
    "<circle cx='17.5' cy='6.5' r='1' fill='#FFFFFF'/></svg>"
)


def _icono(svg: str) -> str:
    return ("<img alt='' width='22' height='22' src='data:image/svg+xml;base64,"
            + base64.b64encode(svg.encode()).decode("ascii") + "'>")


def _colibri() -> str:
    """El colibrí blanco como imagen de CSS; sin el archivo, la tarjeta sale sin él y no se cae."""
    if not _COLIBRI.is_file():
        return "none"
    return f"url(data:image/png;base64,{base64.b64encode(_COLIBRI.read_bytes()).decode('ascii')})"


# Prefijo propio `.svm-` para no chocar con el CSS de cada programa.
CSS = """
<style>
.svm { --svc: var(--sb-suave, #22C55E); --svb: COLIBRI; position: relative; isolation: isolate; overflow: hidden;
  box-sizing: border-box; border-radius: 22px; border: 1px solid rgba(148, 163, 184, .28); color: #FFFFFF;
  background: radial-gradient(320px 200px at 100% 0, rgba(29, 78, 216, .62), transparent 72%),
    linear-gradient(160deg, #0D1117, #1E232B);
  box-shadow: 0 14px 34px rgba(13, 17, 23, .26); font-family: Inter, system-ui, sans-serif; line-height: 1.35; }
.svm * { box-sizing: border-box; }
.svm::before { content: ''; position: absolute; left: 0; right: 0; top: 0; height: 5px;
  background: linear-gradient(90deg, var(--svc) 0 45%, #1D4ED8 100%); }
.svm::after { content: ''; position: absolute; z-index: -1; right: -30px; top: -10px; width: 210px; height: 172px;
  background: var(--svb) center / contain no-repeat; opacity: .1; }
.svm-pie { margin: 2.6rem auto 0; max-width: 900px; padding: 1.7rem 1.6rem 1.5rem; display: flex; align-items: center;
  justify-content: space-between; gap: 1.6rem; }
.svm-id { display: flex; align-items: center; gap: 1.1rem; min-width: 0; }
.svm-logo { flex: none; width: 76px; height: 76px; border-radius: 20px;
  background: #1D4ED8 var(--svb) center / 66% no-repeat; box-shadow: 0 0 0 2px #0D1117, 0 0 0 4px var(--svc); }
.svm-texto { display: flex; flex-direction: column; gap: .15rem; min-width: 0; }
.svm-por { font-size: .74rem; font-weight: 800; letter-spacing: .16em; text-transform: uppercase; color: var(--svc); }
.svm-nombre { font-size: 1.6rem; font-weight: 800; letter-spacing: -.01em; line-height: 1.1; color: #FFFFFF; }
.svm-lema { font-size: .98rem; font-weight: 600; color: #E2E8F0; margin-top: .2rem; }
.svm-web { font-size: .86rem; font-weight: 500; color: #CBD5E1 !important; text-decoration: none !important;
  width: fit-content; }
.svm-web:hover { color: #FFFFFF !important; text-decoration: underline !important; }
.svm-botones { flex: none; display: grid; grid-template-columns: 1fr; gap: .55rem; width: 210px; }
.svm-btn { display: flex; align-items: center; justify-content: center; gap: .55rem; min-height: 52px; padding: .4rem .6rem;
  border-radius: 14px; font-size: .92rem; font-weight: 800; line-height: 1.2; text-decoration: none !important;
  white-space: nowrap; transition: transform .15s; }
.svm-btn:hover { transform: translateY(-2px); }
.svm-btn:focus-visible { outline: 3px solid #FFFFFF; outline-offset: 2px; }
.svm-btn small { display: block; font-size: .72rem; font-weight: 700; }
.svm-wa { background: #25D366; color: #06301A !important; }
.svm-ig { background: linear-gradient(120deg, #6D28D9, #BE185D 60%, #C2410C); color: #FFFFFF !important; }
.svm-derechos { margin-top: .8rem; font-size: .75rem; color: #A9B4C6; }
.svm-lateral { margin-top: .6rem; padding: 1.3rem .95rem 1rem; }
.svm-lateral .svm-id { flex-wrap: wrap; gap: .8rem; }
.svm-lateral .svm-logo { width: 54px; height: 54px; border-radius: 15px; }
.svm-lateral .svm-nombre { font-size: 1.2rem; }
.svm-lateral .svm-por { font-size: .66rem; }
.svm-lateral .svm-lema { font-size: .86rem; margin-top: .8rem; }
.svm-lateral .svm-web { font-size: .78rem; }
.svm-lateral .svm-botones { width: 100%; margin-top: .8rem; }
.svm-lateral .svm-btn { min-height: 46px; font-size: .88rem; }
@media (max-width: 760px) {
  .svm-pie { flex-direction: column; align-items: stretch; max-width: 420px; padding: 1.5rem 1rem 1rem; gap: 1rem; }
  .svm-pie .svm-id { align-items: flex-start; gap: .9rem; }
  .svm-pie .svm-logo { width: 64px; height: 64px; }
  .svm-pie .svm-nombre { font-size: 1.35rem; }
  .svm-pie .svm-botones { width: 100%; grid-template-columns: repeat(auto-fit, minmax(138px, 1fr)); }
  .svm-pie .svm-btn { font-size: .82rem; padding: .4rem .2rem; gap: .35rem; }
  .svm-pie .svm-btn img { width: 19px; height: 19px; }
}
@media (prefers-reduced-motion: reduce) { .svm-btn { transition: none; } }
</style>
""".replace("COLIBRI", _colibri())


def _celular() -> str:
    """322 207 4527, como se dicta: sin el indicativo de Colombia."""
    return sava.TELEFONO.removeprefix("+57").strip()


def _botones(mensaje_wa: str) -> str:
    wa = escape(sava.enlace_whatsapp(mensaje_wa))
    ig = escape(sava.INSTAGRAM)
    return (
        "<div class='svm-botones'>"
        f"<a class='svm-btn svm-wa' href='{wa}' target='_blank' rel='noopener noreferrer'>{_icono(_SVG_WA)}"
        f"<span><small>WhatsApp</small>{escape(_celular())}</span></a>"
        f"<a class='svm-btn svm-ig' href='{ig}' target='_blank' rel='noopener noreferrer'>{_icono(_SVG_IG)}"
        f"<span><small>Instagram</small>@{escape(sava.INSTAGRAM_USUARIO)}</span></a>"
        "</div>"
    )


def bloque_html(lateral: bool = False, mensaje_wa: str = MENSAJE_WA, derechos: bool = False, acento: str = "") -> str:
    """Tarjeta de marca de SAVA. `lateral`: versión de la barra lateral. `acento`: #RRGGBB que se lea sobre fondo oscuro."""
    web = escape(sava.WEB)
    texto_web = escape(sava.WEB.removeprefix("https://").removeprefix("http://").rstrip("/"))
    pie = f"<div class='svm-derechos'>{escape(sava.DERECHOS)}</div>" if derechos else ""
    estilo = f" style='--svc:{acento}'" if _HEX.match(acento) else ""
    nombre = f"<span class='svm-por'>Hecho por</span><span class='svm-nombre'>{escape(sava.EMPRESA)}</span>"
    lema = (f"<div class='svm-lema'>{escape(sava.LEMA)}</div>"
            f"<a class='svm-web' href='{web}' target='_blank' rel='noopener noreferrer'>{texto_web}</a>")
    logo = "<div class='svm-logo' role='img' aria-label='Logo de SAVA Software'></div>"
    if lateral:
        return (f"<div class='svm svm-lateral'{estilo}><div class='svm-id'>{logo}<div class='svm-texto'>{nombre}</div></div>"
                f"{lema}{_botones(mensaje_wa)}{pie}</div>")
    return (f"<div class='svm svm-pie'{estilo}><div class='svm-id'>{logo}<div class='svm-texto'>{nombre}{lema}{pie}</div></div>"
            f"{_botones(mensaje_wa)}</div>")
