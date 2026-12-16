"""Piezas visuales compartidas (solo interfaz, sin lógica de negocio).

Todo es HTML/CSS estático y liviano: no agrega cálculos ni recargas.
Solo se usan selectores `data-testid` estables de Streamlit.
"""
from __future__ import annotations

from html import escape
from pathlib import Path

import streamlit as st

from core import sava

AZUL = "#1D4ED8"
AZUL_SUAVE = "#EEF3FF"
TEXTO = "#1F2937"
TEXTO_SUAVE = "#475569"
BORDE = "#D5DCE6"

# La barra lateral ahora es blanca: el sello de SAVA va siempre con el logo oscuro.
BARRA_LATERAL_OSCURA = False

# Interfaz blanca: contenido centrado con ancho máximo cómodo de leer, letras fuertes
# y botones bien marcados (azul lleno el principal, borde azul el secundario).
# En celular (≤ 640 px) todo baja de tamaño y se aprovecha mejor el ancho.
CSS = f"""
<style>
[data-testid='stMainBlockContainer'] {{
  max-width: 1240px; margin: 0 auto; padding-top: 1.6rem; padding-bottom: 3rem;
}}
/* Pie de SAVA al final de cada pantalla. */
.st-key-lq_cookie {{ display: none !important; }}
.lq-compartir {{ display: flex; flex-direction: column; align-items: stretch; gap: .35rem; }}
.lq-boton-wa {{ min-height: 2.9rem; width: 100%; border: 0; border-radius: .5rem; cursor: pointer;
  background: #128C4B; color: #FFFFFF; font: inherit; font-weight: 700; font-size: 1rem;
  box-shadow: 0 2px 6px rgba(18, 140, 75, .3); }}
.lq-boton-wa:hover {{ background: #0E7A40; }}
.lq-boton-wa:active {{ transform: translateY(1px); }}
.lq-compartir-msg {{ font-size: .88rem; color: #166534; text-align: center; min-height: 0; }}
.lq-pie {{ margin-top: 2.5rem; padding: .9rem 1rem; border-top: 1px solid {BORDE}; text-align: center;
  color: {TEXTO_SUAVE}; font-size: .88rem; line-height: 1.5; }}
.lq-pie a {{ color: {AZUL}; font-weight: 600; text-decoration: none; white-space: nowrap; }}
.lq-pie .lq-pie-der {{ font-size: .8rem; margin-top: .25rem; opacity: .85; }}
/* Sin íconos de Streamlit arriba a la derecha (menú, compartir, GitHub, estrella, desplegar).
   No se oculta stHeader completo: ahí vive el botón para volver a abrir la barra lateral. */
[data-testid='stToolbarActions'], [data-testid='stToolbarActionButton'], [data-testid='stMainMenu'],
[data-testid='stAppDeployButton'], [data-testid='stDecoration'] {{ display: none !important; }}
[data-testid='stHeader'] {{ background: transparent; }}
[data-testid='stMetric'] {{ background: #FFFFFF; }}
[data-testid='stMetricLabel'] p {{ font-size: 1rem; color: {TEXTO_SUAVE}; font-weight: 600; }}
[data-testid='stMarkdownContainer'] strong {{ color: #111827; }}
/* Botones: altos para tocar fácil y bien visibles sobre el fondo blanco. */
[data-testid='stBaseButton-primary'], [data-testid='stBaseButton-secondary'],
[data-testid='stBaseButton-primaryFormSubmit'], [data-testid='stBaseButton-secondaryFormSubmit'] {{
  min-height: 2.9rem; font-weight: 700;
}}
[data-testid='stBaseButton-primary'], [data-testid='stBaseButton-primaryFormSubmit'] {{
  box-shadow: 0 2px 6px rgba(29, 78, 216, .25);
}}
[data-testid='stBaseButton-secondary']:not(:disabled), [data-testid='stBaseButton-secondaryFormSubmit']:not(:disabled) {{
  border: 1.5px solid {AZUL}; color: {AZUL}; background: #FFFFFF;
}}
[data-testid='stBaseButton-secondary']:not(:disabled):hover {{ background: {AZUL_SUAVE}; }}
[data-testid='stTextInputRootElement'] input {{ font-size: 1.05rem; }}
[data-testid='stSidebarNav'] a span {{ font-size: 1.05rem; font-weight: 600; }}
[data-testid='stSidebarNav'] a[aria-current='page'] {{ background: {AZUL_SUAVE}; }}
[data-testid='stSidebarNav'] a[aria-current='page'] span {{ color: {AZUL}; }}
/* Tarjetas de Vender: rejilla que llena la fila (2 por fila en portátil, 3 en monitor grande). */
[data-testid='stLayoutWrapper']:has(> [class*='st-key-tarjeta_']) {{
  flex: 1 1 210px !important; min-width: 210px; max-width: 360px;
}}
/* Resumen de la cuenta arriba de los productos: solo en celular, donde la cuenta queda abajo. */
.st-key-resumen_cuenta {{ display: none; }}
/* ---------- Todo centrado y con las mismas medidas (1.4.0) ----------
   Filas de indicadores (fila_metricas): rejilla de columnas iguales; si no caben bajan de renglón
   sin estirarse, y todas las cajas de la fila tienen el mismo alto. */
[class*='st-key-metricas_'] {{
  display: grid !important; grid-template-columns: repeat(auto-fit, minmax(10.5rem, 1fr));
  gap: .75rem !important; align-items: stretch !important; width: 100%;
}}
[class*='st-key-metricas_'] > [data-testid='stElementContainer'] {{ width: auto !important; min-width: 0; height: 100%; }}
[class*='st-key-metricas_'] [data-testid='stMetric'] {{ height: 100%; }}
/* Indicadores: todo su contenido centrado y sin cortar el título ni la cifra con «…». */
[data-testid='stMain'] [data-testid='stMetric'] {{
  display: flex; flex-direction: column; justify-content: center; align-items: center; text-align: center;
  padding: .85rem .75rem;
}}
[data-testid='stMain'] [data-testid='stMetric'] > * {{ width: 100%; }}
[data-testid='stMain'] [data-testid='stMetric'] label, [data-testid='stMain'] [data-testid='stMetricLabel'],
[data-testid='stMain'] [data-testid='stMetricValue'], [data-testid='stMain'] [data-testid='stMetricDelta'] {{
  justify-content: center; text-align: center; margin-left: auto; margin-right: auto;
}}
[data-testid='stMain'] [data-testid='stMetricLabel'] *, [data-testid='stMain'] [data-testid='stMetricValue'] * {{
  white-space: normal !important; overflow: visible !important; text-overflow: clip !important;
}}
[data-testid='stMain'] [data-testid='stMetricLabel'] {{ display: flex; justify-content: center; width: 100%; }}
[data-testid='stMain'] [data-testid='stMetricLabel'] > div,
[data-testid='stMain'] [data-testid='stMetricValue'] > div {{ justify-content: center; margin-left: auto; margin-right: auto; }}
[data-testid='stMain'] [data-testid='stMetricLabel'] p {{ text-align: center; }}
/* La cifra se achica según el ancho de su caja (no de la pantalla), así nunca se sale ni se corta. */
[data-testid='stMain'] [data-testid='stMetric'] {{ container-type: inline-size; }}
[data-testid='stMain'] [data-testid='stMetricValue'] {{ font-size: clamp(1.1rem, 11.5cqi, 1.8rem); }}
[data-testid='stMain'] [data-testid='stMetricValue'] * {{ white-space: nowrap !important; }}
/* Títulos de sección, notas cortas y pestañas al centro. */
[data-testid='stMain'] [data-testid='stHeading'] {{ text-align: center; }}
[data-testid='stMain'] [data-testid='stCaptionContainer'] {{ text-align: center; }}
[data-testid='stMain'] [data-testid='stTabs'] [role='tablist'] {{ justify-content: center; }}
/* Botones sueltos (Descargar, Abrir turno, Guardar…) al centro y todos del mismo ancho mínimo.
   Los botones que ya ocupan todo el ancho siguen igual, y los de dentro de una tarjeta no se agrandan. */
[data-testid='stMain'] [data-testid='stVerticalBlock'] > [data-testid='stElementContainer']:has(> [data-testid='stButton'], > [data-testid='stDownloadButton'], > [data-testid='stFormSubmitButton'], > [data-testid='stPopover']) {{
  align-self: center;
}}
[data-testid='stMain'] [data-testid='stVerticalBlock'] > [data-testid='stElementContainer']:not([class*='st-key-tarjeta_'] *, [class*='st-key-caja_'] *) > :is([data-testid='stButton'], [data-testid='stDownloadButton'], [data-testid='stFormSubmitButton']) button {{
  min-width: 16rem;
}}
/* El botón de enviar de un formulario (Abrir turno, Guardar…) también al centro, venga en la envoltura que venga. */
[data-testid='stMain'] [data-testid='stForm'] [data-testid='stElementContainer']:has([data-testid*='FormSubmit']) {{
  align-self: center; margin-left: auto; margin-right: auto;
}}
[data-testid='stMain'] [data-testid='stForm'] [data-testid='stElementContainer']:has([data-testid*='FormSubmit']) button {{
  min-width: 16rem;
}}
/* Selectores de periodo o de modo (botones juntos) al centro cuando van solos, fuera de columnas. */
[data-testid='stMain'] [data-testid='stVerticalBlock'] > [data-testid='stElementContainer']:has(> [data-testid='stButtonGroup']):not([data-testid='stColumn'] *) {{
  align-self: center;
}}
[data-testid='stMain'] [data-testid='stVerticalBlock'] > [data-testid='stElementContainer']:has(> [data-testid='stButtonGroup']):not([data-testid='stColumn'] *) label {{
  justify-content: center; text-align: center;
}}
/* Filas de tarjetas con botones (Vender, ventas, usuarios, novedades, conteo): rejilla de columnas
   iguales y todas las tarjetas de una fila del mismo alto, con los botones abajo alineados. */
[data-testid='stHorizontalBlock']:has(> [data-testid='stLayoutWrapper'] > [class*='st-key-tarjeta_']) {{
  display: grid !important; grid-template-columns: repeat(auto-fill, minmax(210px, 1fr)); align-items: stretch !important;
}}
[data-testid='stHorizontalBlock']:has(> [data-testid='stLayoutWrapper'] > [class*='st-key-caja_']) {{
  display: grid !important; grid-template-columns: repeat(auto-fill, minmax(240px, 1fr)); align-items: stretch !important;
}}
[data-testid='stHorizontalBlock'] > [data-testid='stLayoutWrapper']:has(> [class*='st-key-tarjeta_'], > [class*='st-key-caja_']) {{
  width: auto !important; min-width: 0 !important; max-width: none !important; height: 100%;
}}
[class*='st-key-tarjeta_'], [class*='st-key-caja_'] {{ height: 100%; }}
[class*='st-key-tarjeta_'] > :last-child, [class*='st-key-caja_'] > :last-child {{ margin-top: auto; }}
[class*='st-key-tarjeta_'] [data-testid='stMarkdownContainer'] {{ text-align: center; }}
.lq-cabecera {{
  background: #FFFFFF; color: {TEXTO}; border: 1px solid {BORDE}; border-top: 5px solid {AZUL};
  border-radius: 14px; padding: 1rem 1.4rem; margin: 0 0 1.2rem 0; text-align: center;
  display: flex; flex-direction: column; align-items: center; justify-content: center; gap: .45rem;
  box-shadow: 0 1px 3px rgba(15, 23, 42, .06);
}}
.lq-cabecera h1 {{ color: #111827; font-size: 2rem; margin: 0; padding: 0; line-height: 1.15; }}
.lq-cabecera .lq-sub {{ color: {TEXTO_SUAVE}; font-size: 1rem; margin-top: .25rem; }}
.lq-cabecera .lq-chip {{
  background: {AZUL_SUAVE}; color: {AZUL}; border-radius: 999px; padding: .3rem .9rem;
  font-size: .95rem; font-weight: 600; white-space: nowrap;
}}
/* ---------- Tarjetas y listas (views/tarjetas.py) en lugar de tablas ---------- */
.lq-rejilla {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(255px, 1fr)); gap: .75rem; margin: .2rem 0 .4rem; }}
.lq-tj {{
  background: #FFFFFF; border: 1px solid {BORDE}; border-radius: 14px; padding: .8rem .95rem;
  box-shadow: 0 1px 3px rgba(15, 23, 42, .05); display: flex; flex-direction: column; gap: .45rem; min-width: 0;
}}
.lq-tj-cab {{ display: flex; justify-content: space-between; align-items: flex-start; gap: .6rem; }}
.lq-tj-cab > div:first-child {{ min-width: 0; }}
.lq-tj-tit {{ font-weight: 700; color: #111827; font-size: 1.02rem; line-height: 1.25; overflow-wrap: anywhere; }}
.lq-tj-sub {{ color: {TEXTO_SUAVE}; font-size: .88rem; margin-top: .1rem; }}
.lq-tj-cifra {{ text-align: right; white-space: nowrap; }}
.lq-tj-cifra b {{ display: block; font-size: 1.3rem; color: #111827; line-height: 1.1; }}
.lq-tj-cifra span {{ font-size: .78rem; color: {TEXTO_SUAVE}; }}
.lq-tj-ets {{ display: flex; flex-wrap: wrap; gap: .3rem; }}
.lq-tj-datos {{ display: grid; grid-template-columns: 1fr 1fr; gap: .35rem .8rem; margin: 0; }}
.lq-tj-datos div {{ min-width: 0; }}
.lq-tj-datos dt {{ font-size: .76rem; color: {TEXTO_SUAVE}; font-weight: 600; }}
.lq-tj-datos dd {{ margin: 0; font-size: .95rem; color: {TEXTO}; font-weight: 600; overflow-wrap: anywhere; }}
.lq-tj-nota {{ font-size: .8rem; color: {TEXTO_SUAVE}; border-top: 1px dashed {BORDE}; padding-top: .35rem; overflow-wrap: anywhere; }}
.lq-tj-plana {{ border: 0; box-shadow: none; padding: 0; background: transparent; }}
.lq-us {{ display: flex; gap: .75rem; align-items: flex-start; }}
.lq-us > .lq-tj {{ flex: 1; min-width: 0; }}
.lq-av {{ flex-shrink: 0; width: 2.7rem; height: 2.7rem; border-radius: 999px; display: flex; align-items: center;
  justify-content: center; font-weight: 800; font-size: 1rem; color: #FFFFFF; background: #64748B; }}
.lq-av-maestro {{ background: {AZUL}; }}
.lq-av-admin {{ background: #0F766E; }}
.lq-av-apagado {{ background: #CBD5E1; color: #475569; }}
.lq-et {{ display: inline-block; border-radius: 999px; padding: .12rem .6rem; font-size: .78rem; font-weight: 700; white-space: nowrap; }}
.lq-et-ok {{ background: #DCFCE7; color: #166534; }}
.lq-et-aviso {{ background: #FEF3C7; color: #92400E; }}
.lq-et-peligro {{ background: #FEE2E2; color: #B91C1C; }}
.lq-et-info {{ background: {AZUL_SUAVE}; color: {AZUL}; }}
.lq-et-neutro {{ background: #F1F5F9; color: #475569; }}
.lq-lista {{ background: #FFFFFF; border: 1px solid {BORDE}; border-radius: 14px; overflow: hidden; margin: .2rem 0 .4rem; }}
.lq-fl {{ display: flex; justify-content: space-between; align-items: center; gap: .8rem; padding: .6rem .9rem; }}
.lq-fl + .lq-fl {{ border-top: 1px solid #EEF1F5; }}
.lq-fl-izq {{ min-width: 0; }}
.lq-fl-der {{ text-align: right; display: flex; flex-direction: column; align-items: flex-end; gap: .15rem; flex-shrink: 0; }}
.lq-fl-tit {{ font-weight: 600; color: #111827; overflow-wrap: anywhere; }}
.lq-fl-det {{ font-size: .82rem; color: {TEXTO_SUAVE}; }}
.lq-fl-val {{ font-weight: 700; color: #111827; white-space: nowrap; }}
/* Cifras con dígitos del mismo ancho: los montos quedan alineados en listas y tarjetas. */
[data-testid='stMetricValue'], .lq-fl-val, .lq-tj-cifra b {{ font-variant-numeric: tabular-nums; }}
.lq-cabecera h1, [data-testid='stHeading'] h1 {{ font-family: Poppins, Inter, sans-serif; letter-spacing: -.01em; }}
/* Aviso corto de agotados en Hoy: número grande y etiquetas por categoría, nunca una lista larga en rojo. */
.lq-aviso {{ background: #FFF7F7; border: 1px solid #F8D4D4; border-radius: 14px; padding: .75rem .9rem; margin: .2rem 0 .3rem; }}
.lq-aviso-tit {{ color: #111827; font-weight: 600; margin-bottom: .45rem; }}
.lq-aviso-tit b {{ color: #B91C1C; font-size: 1.35rem; font-variant-numeric: tabular-nums; margin-right: .15rem; }}
.lq-aviso-tit span {{ color: {TEXTO_SUAVE}; font-weight: 500; font-size: .88rem; }}
/* Tarjetas con botones o casillas (ventas, toma de inventario): rejilla que llena la fila. */
[data-testid='stLayoutWrapper']:has(> [class*='st-key-caja_']) {{
  flex: 1 1 240px !important; min-width: 240px; max-width: 420px;
}}
[class*='st-key-caja_'] {{ background: #FFFFFF; }}
[class*='st-key-caja_sel_'] {{ border-color: {AZUL} !important; box-shadow: 0 0 0 2px {AZUL_SUAVE}; }}
/* ---------- Celular ---------- */
@media (max-width: 640px) {{
  html {{ font-size: 15px !important; }}
  [data-testid='stMainBlockContainer'] {{
    padding-left: .8rem !important; padding-right: .8rem !important; padding-top: 3.6rem; padding-bottom: 2rem;
  }}
  [data-testid='stMainBlockContainer'] [data-testid='stVerticalBlock'] {{ gap: .7rem; }}
  [data-testid='stHeading'] h2 {{ font-size: 1.3rem; }}
  [data-testid='stHeading'] h3 {{ font-size: 1.12rem; }}
  [data-testid='stMain'] [data-testid='stMetricValue'] {{ font-size: clamp(1rem, 11.5cqi, 1.4rem); }}
  [class*='st-key-metricas_'] {{ grid-template-columns: repeat(2, minmax(0, 1fr)); gap: .55rem !important; }}
  [data-testid='stMain'] [data-testid='stMetric'] {{ padding: .7rem .5rem; }}
  [data-testid='stMetricLabel'] p {{ font-size: .9rem; }}
  [data-testid='stBaseButton-primary'], [data-testid='stBaseButton-secondary'],
  [data-testid='stBaseButton-primaryFormSubmit'], [data-testid='stBaseButton-secondaryFormSubmit'] {{
    min-height: 2.6rem;
  }}
  [data-testid='stTextInputRootElement'] input {{ font-size: 1rem; }}
  .lq-cabecera {{ padding: .65rem .9rem; margin-bottom: .6rem; border-top-width: 4px; gap: .3rem; }}
  .lq-cabecera h1 {{ font-size: 1.4rem; }}
  .lq-cabecera .lq-sub {{ font-size: .88rem; }}
  .lq-cabecera .lq-chip {{ font-size: .8rem; padding: .15rem .6rem; }}
  .st-key-resumen_cuenta {{
    display: flex; background: {AZUL_SUAVE}; border: 1px solid #C7D5FB; border-radius: 12px; padding: .5rem .8rem;
  }}
  .lq-rejilla {{ grid-template-columns: 1fr; gap: .55rem; }}
  .lq-tj {{ padding: .7rem .8rem; }}
  .lq-fl {{ padding: .55rem .75rem; }}
  [data-testid='stLayoutWrapper']:has(> [class*='st-key-caja_']) {{ flex-basis: 100% !important; min-width: 0; max-width: none; }}
  /* Ventas: dos cajas por fila en celular, para que el historial no sea tan largo. */
  [data-testid='stLayoutWrapper']:has(> [class*='st-key-caja_venta_']) {{ flex: 1 1 calc(50% - .5rem) !important; }}
  [class*='st-key-caja_venta_'] .lq-tj-cab {{ flex-direction: column; gap: .15rem; }}
  [class*='st-key-caja_venta_'] .lq-tj-cifra {{ text-align: left; }}
  [class*='st-key-caja_venta_'] .lq-tj-cifra b {{ font-size: 1.15rem; }}
  /* Tarjetas de Vender: dos por fila, sin desbordar. */
  [data-testid='stLayoutWrapper']:has(> [class*='st-key-tarjeta_']) {{
    flex: 1 1 calc(50% - .5rem) !important; min-width: 0; max-width: none;
  }}
  /* Rejillas en celular: Vender y ventas de a dos tarjetas iguales; el resto, una por fila. */
  [data-testid='stHorizontalBlock']:has(> [data-testid='stLayoutWrapper'] > [class*='st-key-tarjeta_']),
  [data-testid='stHorizontalBlock']:has(> [data-testid='stLayoutWrapper'] > [class*='st-key-caja_venta_']) {{
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }}
  [data-testid='stHorizontalBlock']:has(> [data-testid='stLayoutWrapper'] > [class*='st-key-caja_']):not(:has(> [data-testid='stLayoutWrapper'] > [class*='st-key-caja_venta_'])) {{
    grid-template-columns: minmax(0, 1fr);
  }}
  [data-testid='stMain'] [data-testid='stVerticalBlock'] > [data-testid='stElementContainer']:not([class*='st-key-tarjeta_'] *, [class*='st-key-caja_'] *) > :is([data-testid='stButton'], [data-testid='stDownloadButton'], [data-testid='stFormSubmitButton']) button {{
    min-width: 13rem;
  }}
}}
</style>
"""


def estilos() -> None:
    st.html(CSS)


def fila_metricas(clave: str):
    """Fila de indicadores: en computador van todos en una fila; en celular se acomodan de a dos."""
    return st.container(horizontal=True, gap="small", key=f"metricas_{clave}")


def encabezado(titulo: str, subtitulo: str = "", etiqueta: str = "") -> None:
    """Franja blanca con borde azul: título de la pantalla, subtítulo y una etiqueta opcional."""
    sub = f"<div class='lq-sub'>{escape(subtitulo)}</div>" if subtitulo else ""
    chip = f"<div class='lq-chip'>{escape(etiqueta)}</div>" if etiqueta else ""
    st.html(f"<div class='lq-cabecera'><div><h1>{escape(titulo)}</h1>{sub}</div>{chip}</div>")


_RAIZ = Path(__file__).resolve().parent.parent / "assets"


def sello_sava(fondo_oscuro: bool = True) -> None:
    """Sello corto de SAVA al final de la barra lateral: logo, soporte por WhatsApp y derechos.

    El resto de los datos (correo, sede, redes, web) está en la página «Acerca de SAVA».
    """
    oscuro = fondo_oscuro and BARRA_LATERAL_OSCURA
    logo = _RAIZ / ("sava-claro.png" if oscuro else "sava-oscuro.png")
    st.image(str(logo), width=170)
    st.caption(
        f"Desarrollado por **{sava.EMPRESA}**  \n"
        f":material/call: [WhatsApp {sava.TELEFONO}]({sava.enlace_whatsapp()})  \n"
        f"{sava.DERECHOS}. Todos los derechos reservados."
    )


def pie_sava() -> None:
    """Pie de cada pantalla: una línea de promoción de SAVA con su WhatsApp."""
    st.html(
        "<div class='lq-pie'>"
        f"<span>{escape(sava.pie_promocional())}</span> "
        f"<a href='{escape(sava.enlace_whatsapp('Hola SAVA, vi su programa y quiero información para mi negocio. Mi negocio y ciudad: '))}' "
        f"target='_blank' rel='noopener noreferrer'>Escríbanos al WhatsApp {escape(sava.TELEFONO)}</a>"
        f"<div class='lq-pie-der'>{escape(sava.DERECHOS)}. Todos los derechos reservados.</div>"
        "</div>"
    )

