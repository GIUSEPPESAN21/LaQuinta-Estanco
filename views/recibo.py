"""Botones del recibo: imagen PNG para WhatsApp y texto por WhatsApp.

La imagen se dibuja en ``core.recibo_png``; aquí solo se ofrece. Un navegador
no puede adjuntar una imagen a un chat de WhatsApp por sí solo: se descarga la
imagen y se adjunta en el chat que abre el botón verde (que ya lleva el resumen).
"""
from __future__ import annotations

import pandas as pd
import streamlit as st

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
    """Descargar el recibo en imagen y abrir WhatsApp con el resumen."""
    st.download_button(
        "Descargar recibo en imagen",
        lambda: png_recibo(venta, items, cfg),
        nombre_archivo(venta),
        mime="image/png",
        type="primary",
        icon=":material/image:",
        width="stretch",
        key=f"png_{clave}_{int(venta['id'])}",
        on_click="ignore",
    )
    st.link_button("Abrir WhatsApp del cliente", enlace_whatsapp(recibo_texto(venta, items, cfg), telefono),
                   icon=":material/send:", width="stretch")
    st.caption("Descargue la imagen y adjúntela en el chat que abre WhatsApp.")
