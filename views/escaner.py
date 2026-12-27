"""Escáner de códigos de barras con la cámara del celular (solo interfaz).

Componente propio (`views/escaner_web/`) que lee el código EN el celular con @zxing/library (Apache-2.0)
o con el lector que ya trae el navegador. La imagen nunca sale del teléfono: solo llega el texto del código.
Si la cámara no abre, siguen sirviendo el lector USB y escribir el código.
"""
from __future__ import annotations

from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

from core import escaneo

_CARPETA = Path(__file__).resolve().parent / "escaner_web"
_componente = components.declare_component("escaner_la_quinta", path=str(_CARPETA))

# Colores de La Quinta (todo blanco, texto gris oscuro, azul de SAVA).
_PALETA = escaneo.paleta_css({
    "primario": "#1D4ED8",
    "oscuro": "#1F2937",
    "suave": "#FFFFFF",
    "fondo": "#FFFFFF",
    "tinta": "#1F2937",
    "linea": "#E5E7EB",
})


def escaner(clave: str, texto_boton: str = "📷 Escanear con la cámara") -> str:
    """Muestra el escáner y devuelve un código NUEVO una sola vez ("" si no hay lectura nueva)."""
    valor = _componente(paleta=_PALETA, texto_boton=texto_boton, key=f"cam_{clave}", default=None)
    leido = escaneo.leer_valor(valor)
    if leido is None:
        return ""
    codigo, lectura = leido
    marca = f"_escaner_visto_{clave}"
    if not escaneo.es_nueva(lectura, st.session_state.get(marca)):
        return ""
    st.session_state[marca] = lectura
    return codigo


def camara(clave: str, texto_boton: str = "📷 Escanear con la cámara",
           etiqueta: str = "Usar la cámara del celular") -> str:
    """Interruptor «Usar la cámara del celular» + escáner. Devuelve un código nuevo o "".

    Va FUERA de los formularios (un componente dentro de `st.form` no avisa hasta enviar) y ANTES del
    campo que se quiere llenar, para poder escribir el código leído en ese campo.
    """
    if not st.toggle(etiqueta, key=f"usar_cam_{clave}", help="Lee el código con la cámara de atrás del celular. "
                     "En el computador siguen sirviendo el lector USB y escribir el código."):
        return ""
    return escaner(clave, texto_boton)
