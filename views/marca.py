"""Tarjeta de SAVA Software: logo oficial, nombre, lema, WhatsApp e Instagram, con los colores del programa.

Va en el pie de cada pantalla y al final de la barra lateral. Es solo HTML y CSS (sin lógica
de negocio ni Streamlit) para poder probarlo; los datos salen de `core/sava.py`.
Pedido de Joseph (1-ene-2027): la tarjeta es una parte más del programa y no hace ruido. Fondo, borde, letra y botones
salen de la paleta del negocio (`--sb-*`, o `colores`); de SAVA queda el logo completo, en negro sobre fondo claro
y en blanco sobre fondo oscuro. Mismo diseño de las páginas de pago (`sava-web/tools/tarjeta_sava.py`) y
de los demás programas de SAVA: si cambia aquí, se cambia en los demás.
"""
from __future__ import annotations

import base64
import re
from html import escape
from pathlib import Path

from core import sava

MENSAJE_WA = "Hola SAVA, vi su programa y quiero información para mi negocio. Mi negocio y ciudad: "

_LOGO = Path(__file__).resolve().parent.parent / "assets" / "sava-logo-tarjeta.png"
_HEX = re.compile(r"^#[0-9A-Fa-f]{6}\Z")
_COLORES = ("fondo", "linea", "tinta", "gris", "acento", "boton")

# Íconos como máscara: toman el color de la letra del botón (Streamlit no deja pasar <svg> suelto dentro de st.html).
_TRAZO = "fill='none' stroke='#000' stroke-width='2.2' stroke-linecap='round' stroke-linejoin='round'"
_SVG_WA = (
    f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' {_TRAZO}>"
    "<path d='M3 21l1.7-5A8.5 8.5 0 1 1 8 19.3L3 21z'/><path d='M9 10c0 3 2 5 5 5l1.3-1.3-2-1-1 .8c-1-.4-1.8-1.2-2.2-2.2"
    "l.8-1-1-2L9 10z'/></svg>"
)
_SVG_IG = (
    f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' {_TRAZO}>"
    "<rect x='3' y='3' width='18' height='18' rx='5'/><circle cx='12' cy='12' r='4'/>"
    "<circle cx='17.5' cy='6.5' r='1' fill='#000'/></svg>"
)


def _icono(svg: str) -> str:
    return f"url(data:image/svg+xml;base64,{base64.b64encode(svg.encode()).decode('ascii')})"


def _logo() -> str:
    """El logo oficial en blanco como imagen de CSS; sin el archivo, la tarjeta sale sin él y no se cae."""
    if not _LOGO.is_file():
        return "none"
    return f"url(data:image/png;base64,{base64.b64encode(_LOGO.read_bytes()).decode('ascii')})"


# Prefijo propio `.svm-` para no chocar con el CSS de cada programa.
CSS = """
<style>
.svm { --sv-fondo: #FFFFFF; --sv-linea: var(--sb-linea, #D5DCE6); --sv-tinta: var(--sb-tinta, #1F2937);
  --sv-gris: var(--sb-gris, #475569); --sv-acento: var(--sb-primario, #1D4ED8); --sv-boton: var(--sb-primario, #1D4ED8);
  --sv-logo: brightness(0); box-sizing: border-box; border-radius: 16px; border: 1px solid var(--sv-linea);
  background: var(--sv-fondo); color: var(--sv-tinta); font-family: inherit; line-height: 1.35; }
.svm-oscura { --sv-fondo: rgba(255, 255, 255, .05); --sv-linea: rgba(255, 255, 255, .16); --sv-tinta: #FFFFFF;
  --sv-gris: var(--sb-sobre-oscuro, #E2E8F0); --sv-acento: var(--sb-suave, #E2E8F0); --sv-logo: none; }
.svm * { box-sizing: border-box; }
.svm-pie { margin: 2.6rem auto 0; max-width: 900px; padding: 1.2rem 1.4rem; display: flex; align-items: center;
  justify-content: space-between; gap: 1.6rem; }
.svm-id { display: flex; align-items: center; gap: 1.1rem; min-width: 0; }
.svm-logo { flex: none; width: 138px; height: 46px; filter: var(--sv-logo);
  background: LOGO_SAVA left center / contain no-repeat; }
.svm-texto { display: flex; flex-direction: column; gap: .15rem; min-width: 0; padding-left: 1.1rem;
  border-left: 1px solid var(--sv-linea); }
.svm-por { font-size: .7rem; font-weight: 700; letter-spacing: .12em; text-transform: uppercase; color: var(--sv-acento); }
.svm-nombre { font-size: 1.2rem; font-weight: 700; line-height: 1.15; }
.svm-lema { font-size: .92rem; font-weight: 500; color: var(--sv-gris); margin-top: .2rem; }
.svm-web { font-size: .86rem; font-weight: 500; color: var(--sv-gris) !important; text-decoration: none !important;
  width: fit-content; }
.svm-web:hover { color: var(--sv-tinta) !important; text-decoration: underline !important; }
.svm-botones { flex: none; display: grid; grid-template-columns: 1fr; gap: .55rem; width: 210px; }
.svm-btn { display: flex; align-items: center; justify-content: center; gap: .55rem; min-height: 46px; padding: .35rem .6rem;
  border-radius: 12px; border: 1.5px solid var(--sv-boton); font-size: .9rem; font-weight: 700; line-height: 1.2; text-decoration: none !important;
  white-space: nowrap; }
.svm-btn:hover { filter: brightness(.94); }
.svm-btn:focus-visible { outline: 3px solid var(--sv-acento); outline-offset: 2px; }
.svm-btn small { display: block; font-size: .72rem; font-weight: 600; }
.svm-ico { flex: none; width: 20px; height: 20px; background: currentColor; }
.svm-wa .svm-ico { -webkit-mask: ICONO_WA center / contain no-repeat; mask: ICONO_WA center / contain no-repeat; }
.svm-ig .svm-ico { -webkit-mask: ICONO_IG center / contain no-repeat; mask: ICONO_IG center / contain no-repeat; }
.svm-wa { background: var(--sv-boton); color: #FFFFFF !important; }
.svm-ig { background: transparent; color: var(--sv-acento) !important; }
.svm-oscura .svm-ig { border-color: var(--sv-linea); color: #FFFFFF !important; }
.svm-derechos { margin-top: .8rem; font-size: .75rem; color: var(--sv-gris); }
.svm-lateral { margin-top: .6rem; padding: 1rem .9rem .9rem; }
.svm-lateral .svm-id { flex-wrap: wrap; gap: .8rem; }
.svm-lateral .svm-logo { width: 118px; height: 39px; }
.svm-lateral .svm-texto { padding-left: 0; border-left: 0; width: 100%; }
.svm-lateral .svm-nombre { font-size: 1.08rem; }
.svm-lateral .svm-por { font-size: .66rem; }
.svm-lateral .svm-lema { font-size: .86rem; margin-top: .8rem; }
.svm-lateral .svm-web { font-size: .78rem; }
.svm-lateral .svm-botones { width: 100%; margin-top: .8rem; }
.svm-lateral .svm-btn { min-height: 46px; font-size: .88rem; }
@media (max-width: 760px) {
  .svm-pie { flex-direction: column; align-items: stretch; max-width: 420px; padding: 1.1rem 1rem 1rem; gap: 1rem; }
  .svm-pie .svm-id { align-items: flex-start; gap: .9rem; }
  .svm-pie .svm-id { flex-direction: column; }
  .svm-pie .svm-texto { padding-left: 0; border-left: 0; }
  .svm-pie .svm-nombre { font-size: 1.15rem; }
  .svm-pie .svm-botones { width: 100%; grid-template-columns: repeat(auto-fit, minmax(138px, 1fr)); }
  .svm-pie .svm-btn { font-size: .82rem; padding: .4rem .2rem; gap: .35rem; }
  .svm-pie .svm-ico { width: 19px; height: 19px; }
}
</style>
""".replace("LOGO_SAVA", _logo()).replace("ICONO_WA", _icono(_SVG_WA)).replace("ICONO_IG", _icono(_SVG_IG))


def _botones(mensaje_wa: str) -> str:
    wa = escape(sava.enlace_whatsapp(mensaje_wa))
    ig = escape(sava.INSTAGRAM)
    return (
        "<div class='svm-botones'>"
        f"<a class='svm-btn svm-wa' href='{wa}' target='_blank' rel='noopener noreferrer'><i class='svm-ico'></i>"
        f"<span><small>WhatsApp</small>Da clic aquí</span></a>"
        f"<a class='svm-btn svm-ig' href='{ig}' target='_blank' rel='noopener noreferrer'><i class='svm-ico'></i>"
        f"<span><small>Instagram</small>Da clic aquí</span></a>"
        "</div>"
    )


def _estilo(colores: dict[str, str] | None) -> str:
    """Colores propios (`fondo`, `linea`, `tinta`, `gris`, `acento`, `boton`) como variables; lo que no sea #RRGGBB se ignora."""
    partes = [f"--sv-{k}:{v}" for k, v in (colores or {}).items() if k in _COLORES and _HEX.match(v)]
    return f" style='{';'.join(partes)}'" if partes else ""


def bloque_html(lateral: bool = False, mensaje_wa: str = MENSAJE_WA, derechos: bool = False, oscuro: bool = False,
                colores: dict[str, str] | None = None) -> str:
    """Tarjeta de marca de SAVA. `lateral`: versión angosta. `oscuro`: va sobre un fondo oscuro (logo en blanco).
    `colores`: los del programa, si no usa las variables `--sb-*`."""
    web = escape(sava.WEB)
    texto_web = escape(sava.WEB.removeprefix("https://").removeprefix("http://").rstrip("/"))
    pie = f"<div class='svm-derechos'>{escape(sava.DERECHOS)}</div>" if derechos else ""
    estilo = _estilo(colores)
    tono = " svm-oscura" if oscuro else ""
    nombre = f"<span class='svm-por'>Hecho por</span><span class='svm-nombre'>{escape(sava.EMPRESA)}</span>"
    lema = (f"<div class='svm-lema'>{escape(sava.LEMA)}</div>"
            f"<a class='svm-web' href='{web}' target='_blank' rel='noopener noreferrer'>{texto_web}</a>")
    logo = "<div class='svm-logo' role='img' aria-label='Logo de SAVA'></div>"
    if lateral:
        return (f"<div class='svm svm-lateral{tono}'{estilo}><div class='svm-id'>{logo}<div class='svm-texto'>{nombre}</div></div>"
                f"{lema}{_botones(mensaje_wa)}{pie}</div>")
    return (f"<div class='svm svm-pie{tono}'{estilo}><div class='svm-id'>{logo}<div class='svm-texto'>{nombre}{lema}{pie}</div></div>"
            f"{_botones(mensaje_wa)}</div>")
