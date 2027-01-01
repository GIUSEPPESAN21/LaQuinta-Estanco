"""«Acerca de SAVA»: quiénes somos, servicios, los tres planes y contacto (solo interfaz).

Traída de «Conozca SAVA» de SAVA Stock: el plan resaltado es el que tiene el negocio (`sava.PRODUCTO`). Todo es HTML/CSS estático con clases propias `.sv-*` (sin selectores internos de Streamlit).
"""
from __future__ import annotations

import base64
from html import escape
from pathlib import Path

import streamlit as st

from core import sava

_TINTA = "#0F172A"
_GRIS = "#475569"
_LINEA = "#E2E8F0"
_AZUL_SAVA = "#1D4ED8"
_VERDE_WA = "#25D366"


def _logo(ruta: Path) -> str:
    tipo = "image/svg+xml" if ruta.suffix == ".svg" else "image/png"
    return f"data:{tipo};base64,{base64.b64encode(ruta.read_bytes()).decode('ascii')}"


def _css(acento: str) -> str:
    return f"""<style>
.sv {{ color: {_TINTA}; }}
.sv h2 {{ font-size: 1.45rem; font-weight: 800; margin: 2.2rem 0 .35rem 0; text-align: center; color: {_TINTA}; }}
.sv .sv-intro {{ text-align: center; color: {_GRIS}; margin: 0 auto 1.1rem auto; max-width: 760px; }}
.sv-hero {{ background: radial-gradient(640px 320px at 100% 0, rgba(29,78,216,.62), transparent 70%),
  linear-gradient(160deg, #0D1117, #1E232B); color: #FFF;
  border-radius: 22px; padding: 2rem 2.2rem; text-align: center; box-shadow: 0 12px 32px rgba(13,17,23,.26); }}
.sv-hero img {{ height: 84px; width: auto; max-width: 100%; object-fit: contain; }}
.sv-hero h1 {{ color: #FFF; font-size: 2.1rem; font-weight: 800; margin: .9rem 0 .35rem 0; line-height: 1.15; }}
.sv-hero h1 span {{ color: #22C55E; }}
.sv-hero p {{ color: #E2E8F0; max-width: 780px; margin: .3rem auto; font-size: 1.05rem; }}
.sv-hero .sv-lema {{ color: #CBD5E1; font-size: .95rem; margin-top: .8rem; }}
.sv-botones {{ display: flex; gap: .8rem; justify-content: center; flex-wrap: wrap; margin-top: 1.2rem; }}
.sv-btn {{ display: inline-flex; align-items: center; gap: .45rem; border-radius: 999px; padding: .6rem 1.2rem;
  font-weight: 700; text-decoration: none !important; font-size: .98rem; }}
.sv-btn.wa {{ background: {_VERDE_WA}; color: #FFF !important; box-shadow: 0 6px 18px rgba(37,211,102,.35); }}
.sv-btn.claro {{ background: rgba(255,255,255,.12); color: #FFF !important; border: 1px solid rgba(255,255,255,.4); }}
.sv-btn.borde {{ background: #FFF; color: {_AZUL_SAVA} !important; border: 1.5px solid {_AZUL_SAVA}; }}
.sv-btn.lleno {{ background: {_AZUL_SAVA}; color: #FFF !important; }}
.sv-grid3 {{ display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 1rem; align-items: stretch; }}
.sv-grid2 {{ display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 1rem; align-items: stretch; }}
.sv-grid4 {{ display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 1rem; align-items: stretch; }}
@media (max-width: 900px) {{ .sv-grid3, .sv-grid2, .sv-grid4 {{ grid-template-columns: 1fr; }} }}
.sv-card {{ background: #FFF; border: 1px solid {_LINEA}; border-radius: 18px; padding: 1.3rem 1.3rem 1.1rem;
  display: flex; flex-direction: column; box-shadow: 0 1px 3px rgba(15,23,42,.06); position: relative; }}
.sv-card .sv-etq {{ color: {_AZUL_SAVA}; font-weight: 700; font-size: .8rem; text-transform: uppercase;
  letter-spacing: .06em; }}
.sv-card h3 {{ margin: .2rem 0 .3rem 0; font-size: 1.3rem; font-weight: 800; color: {_TINTA}; }}
.sv-card p {{ color: {_GRIS}; margin: .2rem 0 .6rem 0; }}
.sv-card ul {{ margin: .2rem 0 .8rem 0; padding-left: 1.15rem; flex: 1; }}
.sv-card li {{ margin: .22rem 0; }}
.sv-nivel {{ margin: .1rem 0 .7rem 0; }}
.sv-nivel .sv-barra {{ height: 10px; border-radius: 999px; background: {_LINEA}; overflow: hidden; }}
.sv-nivel .sv-barra span {{ display: block; height: 100%; border-radius: 999px; background: {acento}; }}
.sv-nivel small {{ display: block; color: {_GRIS}; font-size: .85rem; margin-top: .3rem; }}
.sv-card .sv-pago {{ color: {_GRIS}; font-size: .88rem; border-top: 1px dashed {_LINEA}; padding-top: .6rem;
  margin-bottom: .8rem; }}
.sv-card .sv-btn {{ justify-content: center; }}
.sv-card.sv-actual {{ border: 2px solid {acento}; box-shadow: 0 10px 28px rgba(15,23,42,.12); }}
.sv-card.sv-actual .sv-sello {{ position: absolute; top: -12px; left: 50%; transform: translateX(-50%);
  background: {acento}; color: #FFF; border-radius: 999px; padding: .2rem .9rem; font-size: .8rem;
  font-weight: 700; white-space: nowrap; }}
.sv-tabla {{ width: 100%; border-collapse: separate; border-spacing: 0; background: #FFF; border: 1px solid {_LINEA};
  border-radius: 16px; overflow: hidden; font-size: .97rem; }}
.sv-tabla th {{ background: {_TINTA}; color: #FFF; padding: .75rem .6rem; text-align: center; font-weight: 700; }}
.sv-tabla th:first-child, .sv-tabla td:first-child {{ text-align: left; padding-left: 1rem; }}
.sv-tabla td {{ padding: .6rem; border-top: 1px solid {_LINEA}; text-align: center; color: {_TINTA}; }}
.sv-tabla tr:nth-child(even) td {{ background: #F8FAFC; }}
.sv-tabla .sv-col {{ background: rgba(29,78,216,.07) !important; font-weight: 600; }}
.sv-tabla th.sv-col {{ background: {acento} !important; color: #FFF; font-weight: 800; }}
.sv-si {{ color: #16A34A; font-weight: 800; }}
.sv-no {{ color: #94A3B8; }}
.sv-ceo {{ display: flex; gap: 1.1rem; align-items: center; }}
.sv-avatar {{ width: 78px; height: 78px; flex: 0 0 78px; border-radius: 50%; display: flex; align-items: center;
  justify-content: center; background: linear-gradient(135deg, {_TINTA}, {_AZUL_SAVA}); color: #FFF;
  font-size: 1.7rem; font-weight: 800; }}
.sv-datos {{ line-height: 1.85; }}
.sv-datos a {{ color: {_AZUL_SAVA}; font-weight: 600; text-decoration: none; }}
.sv-nota {{ text-align: center; color: {_GRIS}; font-size: .9rem; margin-top: 1.4rem; }}
</style>"""


def _a(texto: str, url: str, clase: str) -> str:
    return (f"<a class='sv-btn {clase}' href='{escape(url)}' target='_blank' rel='noopener noreferrer'>"
            f"{escape(texto)}</a>")


def _celda(valor: str) -> str:
    if valor == "si":
        return "<span class='sv-si'>✓</span>"
    if valor == "no":
        return "<span class='sv-no'>—</span>"
    return escape(valor)


_LEMA_TITULAR = escape(sava.LEMA).replace("Para Hacerlo Crecer", "<span>Para Hacerlo Crecer</span>")


def render(negocio: str, logo_sava: Path, acento: str = _AZUL_SAVA) -> None:
    """Pinta la página completa. `logo_sava`: logo de SAVA para fondo oscuro."""
    actual = sava.PRODUCTO
    partes = [_css(acento), "<div class='sv'>"]

    partes.append(
        "<div class='sv-hero'>"
        f"<img src='{_logo(logo_sava)}' alt='SAVA Software'>"
        f"<h1>{_LEMA_TITULAR}</h1>"
        f"<p>{escape(sava.DESCRIPCION)}</p>"
        f"<div class='sv-lema'>{escape(sava.ZONA)}</div>"
        "<div class='sv-botones'>"
        + _a("Escribir a SAVA por WhatsApp", sava.enlace_soporte(negocio, "Acerca de SAVA"), "wa")
        + _a("Conocer más de SAVA", sava.WEB, "claro")
        + "</div></div>"
    )

    partes.append("<h2>Tres planes, según el tamaño de su negocio</h2>"
                  f"<div class='sv-intro'>Su negocio tiene <b>{escape(actual)}</b>. <b>Basic</b> trae lo esencial, "
                  "<b>Stock</b> suma el análisis del negocio y lo que se hace a la medida, y la <b>Licencia</b> lo incluye todo. "
                  "Si su negocio crece, pasa al siguiente plan sin perder la información.</div>")
    tarjetas = []
    for indice, plan in enumerate(sava.PLANES):
        es = plan.nombre == actual
        lis = "".join(f"<li>{escape(i)}</li>" for i in plan.incluye)
        tiene, total = sava.nivel_plan(indice)
        nivel = (f"<div class='sv-nivel'><div class='sv-barra'><span style='width:{round(tiene * 100 / total)}%'>"
                 f"</span></div><small>{tiene} de {total} funciones y servicios</small></div>")
        tarjetas.append(
            f"<div class='sv-card{' sv-actual' if es else ''}'>"
            + ("<div class='sv-sello'>Su plan</div>" if es else "")
            + f"<div class='sv-etq'>{escape(plan.etiqueta)}</div><h3>{escape(plan.nombre)}</h3>{nivel}"
            f"<p>{escape(plan.para_quien)}</p><ul>{lis}</ul>"
            f"<div class='sv-pago'>{escape(plan.forma_pago)}</div>"
            + (_a("Pedir soporte", sava.enlace_soporte(negocio, "Acerca de SAVA"), "lleno") if es
               else _a(f"Cotizar {plan.nombre}", sava.enlace_cotizacion(plan.nombre), "borde"))
            + "</div>"
        )
    partes.append("<div class='sv-grid3'>" + "".join(tarjetas) + "</div>")

    nombres = [p.nombre for p in sava.PLANES]
    cabecera = "".join(f"<th class='{'sv-col' if n == actual else ''}'>{escape(n)}</th>" for n in nombres)
    filas = []
    for fila in sava.COMPARATIVO:
        celdas = "".join(
            f"<td class='{'sv-col' if n == actual else ''}'>{_celda(v)}</td>"
            for n, v in zip(nombres, fila[1:], strict=True)
        )
        filas.append(f"<tr><td>{escape(fila[0])}</td>{celdas}</tr>")
    partes.append("<h2>Compare los planes</h2>"
                  "<div class='sv-intro'>Precios y formas de pago, por WhatsApp: le enviamos la cotización.</div>"
                  f"<table class='sv-tabla'><tr><th>Qué incluye</th>{cabecera}</tr>{''.join(filas)}</table>")

    servicios = "".join(
        f"<div class='sv-card'><div class='sv-etq'>{escape(s.etiqueta)}</div><h3>{escape(s.nombre)}</h3>"
        f"<p>{escape(s.linea)}</p><ul>{''.join(f'<li>{escape(i)}</li>' for i in s.incluye)}</ul>"
        + _a(f"Preguntar por {s.nombre}", sava.enlace_whatsapp(s.mensaje), "borde") + "</div>"
        for s in sava.SERVICIOS
    )
    partes.append("<h2>Servicios</h2><div class='sv-intro'>Se suman a cualquier plan.</div>"
                  f"<div class='sv-grid4'>{servicios}</div>")

    iniciales = "".join(p[0] for p in sava.CEO_NOMBRE.split()[::2])[:2]
    partes.append(
        "<h2>Quiénes somos</h2><div class='sv-grid2'>"
        "<div class='sv-card'><div class='sv-ceo'>"
        f"<div class='sv-avatar'>{escape(iniciales)}</div>"
        f"<div><div class='sv-etq'>{escape(sava.CEO_CARGO)}</div><h3>{escape(sava.CEO_NOMBRE)}</h3></div></div>"
        f"<p style='margin-top:.8rem'>{escape(sava.CEO_PERFIL)}</p>"
        "<div class='sv-botones' style='justify-content:flex-start;margin-top:auto'>"
        + _a("LinkedIn", sava.LINKEDIN, "borde") + _a("YouTube", sava.YOUTUBE, "borde")
        + _a("TikTok", sava.TIKTOK, "borde") + "</div></div>"
        "<div class='sv-card'><div class='sv-etq'>Soporte y contacto</div><h3>Le respondemos por WhatsApp</h3>"
        "<div class='sv-datos'>"
        f"<b>Horario de soporte:</b> {escape(sava.HORARIO_SOPORTE)}<br>"
        f"<b>WhatsApp y teléfono:</b> <a href='https://wa.me/{sava.WHATSAPP}' target='_blank' "
        f"rel='noopener noreferrer'>{escape(sava.TELEFONO)}</a><br>"
        f"<b>Instagram:</b> <a href='{escape(sava.INSTAGRAM)}' target='_blank' rel='noopener noreferrer'>"
        f"@{escape(sava.INSTAGRAM_USUARIO)}</a><br>"
        f"<b>Sitio web:</b> <a href='{escape(sava.WEB)}' target='_blank' rel='noopener noreferrer'>"
        f"{escape(sava.WEB.removeprefix('https://'))}</a><br>"
        f"<b>Dónde estamos:</b> {escape(sava.SEDE)} · atendemos {escape(sava.ZONA)}</div>"
        "<div class='sv-botones' style='justify-content:flex-start;margin-top:auto'>"
        + _a("Escribir a soporte", sava.enlace_soporte(negocio, "Acerca de SAVA"), "wa") + "</div></div>"
        "</div>"
    )
    partes.append(f"<div class='sv-nota'>{escape(sava.NOTA_DIAN)}<br>{escape(sava.DERECHOS)}. "
                  "Todos los derechos reservados.</div></div>")
    st.html("".join(partes))
