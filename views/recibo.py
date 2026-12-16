"""Botones del recibo: enviar la imagen PNG por WhatsApp (gratis, desde el navegador).

La imagen se dibuja en ``core.recibo_png`` y el botón se arma en ``core.compartir``:
en el celular abre la hoja de compartir (se elige WhatsApp y el chat); en el computador
copia la imagen y abre el chat del cliente para pegarla con Ctrl+V. Descargar queda de respaldo.
"""
from __future__ import annotations

import pandas as pd
import streamlit as st

from core.compartir import html_boton
from core.recibo_png import generar_png, nombre_archivo
from core.ventas import enlace_whatsapp, recibo_texto


def png_recibo(venta: dict, items: pd.DataFrame, cfg: dict[str, str]) -> bytes:
    """El PNG de la venta, guardado en la sesión para no redibujarlo en cada recarga."""
    clave = f"_recibo_png_{int(venta['id'])}_{venta.get('estado', '')}"
    if clave not in st.session_state:
        st.session_state[clave] = generar_png(venta, items, cfg)
    return st.session_state[clave]


def botones_recibo(venta: dict, items: pd.DataFrame, cfg: dict[str, str], telefono: str = "",
                   *, clave: str = "") -> None:
    """Enviar el recibo en imagen por WhatsApp; descargarlo queda de respaldo."""
    png = png_recibo(venta, items, cfg)
    texto = recibo_texto(venta, items, cfg)
    st.html(
        html_boton(png, nombre_archivo(venta), texto, enlace_whatsapp(texto, telefono),
                   f"{clave}-{int(venta['id'])}"),
        unsafe_allow_javascript=True,
    )
    st.download_button(
        "Descargar imagen",
        png,
        nombre_archivo(venta),
        mime="image/png",
        icon=":material/download:",
        width="stretch",
        key=f"png_{clave}_{int(venta['id'])}",
        on_click="ignore",
    )
    st.caption("En el celular: toque Enviar, elija WhatsApp y el chat. En el computador: se copia la imagen "
               "y se abre el chat del cliente; pegue con Ctrl+V.")
