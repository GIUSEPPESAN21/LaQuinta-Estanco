"""Pruebas de humo de la interfaz con streamlit.testing (sin navegador)."""
from __future__ import annotations

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parent.parent / "app.py")

_PLANTILLA = """
import streamlit as st
from core import config, demo
from core.storage import MemoryBackend, Store
from views.contexto import Ctx
from views import {modulo}

if "store" not in st.session_state:
    s = Store(MemoryBackend())
    demo.cargar_demo(s)
    st.session_state["store"] = s
s = st.session_state["store"]
{modulo}.render(Ctx(store=s, cfg=config.leer(s), en_la_nube=False))
"""


def _vista(modulo: str) -> AppTest:
    at = AppTest.from_string(_PLANTILLA.format(modulo=modulo), default_timeout=90)
    at.run()
    assert not at.exception, at.exception
    return at


def test_login():
    at = AppTest.from_file(APP, default_timeout=90)
    at.run()
    assert not at.exception
    at.text_input[0].input("mala")
    at.button[0].click()
    at.run()
    assert any("incorrecta" in e.value for e in at.error)
    at.text_input[0].input("demo")
    at.button[0].click()
    at.run()
    assert not at.exception
    assert not any(t.label == "Clave" for t in at.text_input)  # ya no está el formulario de acceso


@pytest.mark.parametrize("modulo", ["inicio", "vender", "inventario", "ventas", "caja", "reportes", "ajustes"])
def test_cada_pantalla_carga(modulo):
    _vista(modulo)


def test_venta_completa_desde_la_interfaz():
    at = _vista("vender")
    # escáner: código de barras exacto agrega 1 unidad al carrito
    at.text_input(key="buscar_producto").input("2000000000015").run()
    assert not at.exception
    assert at.session_state["carrito"] == [{"sku": "LQ-0001", "modo": "unidad", "cantidad": 1}]
    at.checkbox(key="edad_ok").check().run()
    cobrar = next(b for b in at.button if b.label.startswith("Cobrar"))
    cobrar.click().run()
    assert not at.exception, at.exception
    assert at.session_state["ultima_venta"]["total"] == 52000
    assert any("Venta V-" in s.value for s in at.success)
