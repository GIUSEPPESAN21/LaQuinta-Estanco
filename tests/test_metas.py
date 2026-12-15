"""Metas diarias de ventas de los vendedores."""
from __future__ import annotations

import pytest
from streamlit.testing.v1 import AppTest

from core import config, metas, schema
from core.permisos import ADMIN, VENDEDOR, PermisoDenegadoError
from core.usuarios import crear_usuario
from core.ventas import ItemCarrito, registrar_venta

from .conftest import AHORA


def _usuario(store, usuario, perfil=VENDEDOR):
    crear_usuario(store, usuario, usuario.capitalize(), perfil, "clave-segura-1", "clave-segura-1", rol=ADMIN,
                  creado_por="jefe", iteraciones=1_000)


def test_avance_redondea_y_no_pasa_de_la_barra():
    a = metas.Avance(meta=200_000, vendido=150_001)
    assert (a.porcentaje, a.falta, a.cumplida) == (75, 49_999, False)
    assert metas.Avance(meta=3, vendido=1).porcentaje == 33
    assert metas.Avance(meta=200, vendido=1).porcentaje == 1  # 0,5 % sube a 1
    lleno = metas.Avance(meta=100_000, vendido=130_000)
    assert (lleno.porcentaje, lleno.falta, lleno.cumplida, lleno.fraccion) == (130, 0, True, 1.0)
    sin = metas.Avance(meta=0, vendido=50_000)
    assert (sin.tiene_meta, sin.porcentaje, sin.fraccion, sin.cumplida) == (False, 0, 0.0, False)


def test_guardar_leer_y_quitar_metas(store):
    _usuario(store, "ana")
    _usuario(store, "luis")
    quedan = metas.guardar_metas(store, {"ana": 300_000, "luis": "$ 250.000"}, rol=ADMIN)
    assert quedan == {"ana": 300_000, "luis": 250_000}
    cfg = store.tabla(schema.CONFIG)
    assert metas.meta_de(cfg, "ana") == 300_000
    assert metas.meta_de(cfg, "nadie") == 0
    # Quitar una meta (0) deja la otra; los demás ajustes del negocio no se tocan.
    config.guardar(store, {"negocio.nombre": "La Quinta"}, rol=ADMIN)
    assert metas.guardar_metas(store, {"luis": 0}, rol=ADMIN) == {"ana": 300_000}
    assert config.leer(store)["negocio.nombre"] == "La Quinta"
    assert metas.guardar_metas(store, {}, rol=ADMIN) == {"ana": 300_000}
    # Guardar los datos del negocio después no borra las metas.
    config.guardar(store, {"negocio.ciudad": "Buga"}, rol=ADMIN)
    assert metas.metas(store.tabla(schema.CONFIG)) == {"ana": 300_000}


def test_metas_invalidas(store):
    _usuario(store, "ana")
    with pytest.raises(PermisoDenegadoError):
        metas.guardar_metas(store, {"ana": 100_000}, rol=VENDEDOR)
    with pytest.raises(metas.MetaError, match="sin centavos"):
        metas.guardar_metas(store, {"ana": 1000.5}, rol=ADMIN)
    with pytest.raises(metas.MetaError, match="entre"):
        metas.guardar_metas(store, {"ana": metas.MAXIMA + 1}, rol=ADMIN)
    with pytest.raises(metas.MetaError, match="entre"):
        metas.guardar_metas(store, {"ana": -1}, rol=ADMIN)
    with pytest.raises(metas.MetaError, match="No existe el usuario pepe"):
        metas.guardar_metas(store, {"pepe": 100_000}, rol=ADMIN)
    assert metas.metas(store.tabla(schema.CONFIG)) == {}


def test_valor_raro_en_la_hoja_se_ignora(store):
    import pandas as pd

    cfg = pd.DataFrame([{"clave": "meta.diaria.ana", "valor": "mucho"},
                        {"clave": "meta.diaria.luis", "valor": "120000"},
                        {"clave": "negocio.nombre", "valor": "La Quinta"}])
    assert metas.metas(cfg) == {"luis": 120_000}


def test_avance_con_ventas_del_dia(store_con_productos):
    s = store_con_productos
    _usuario(s, "ana")
    metas.guardar_metas(s, {"ana": 10_000}, rol=ADMIN)
    v = registrar_venta(s, [ItemCarrito(sku="LQ-0001", modo="unidad", cantidad=2)], "Efectivo",
                        edad_verificada=True, ahora=AHORA, rol=VENDEDOR, usuario="ana")
    a = metas.avance(s.tabla(schema.CONFIG), "ana", v["total"])
    assert (a.meta, a.vendido, a.porcentaje, a.falta) == (10_000, 7_000, 70, 3_000)


_PANTALLA = """
import streamlit as st
from core import config, metas
from core.inventario import ProductoNuevo, crear_producto
from core.storage import MemoryBackend, Store
from core.usuarios import crear_usuario
from core.ventas import ItemCarrito, registrar_venta
from views.contexto import Ctx
from views import {modulo}

if "store" not in st.session_state:
    s = Store(MemoryBackend())
    s.cargar()
    crear_producto(s, ProductoNuevo(nombre="Águila", categoria="Cerveza", presentacion="Lata", precio_venta=3500,
                                    costo=2400, stock_minimo=6, stock_inicial=30), rol="admin")
    crear_usuario(s, "ana", "Ana", "vendedor", "clave-segura-1", "clave-segura-1", rol="admin", creado_por="jefe",
                  iteraciones=1000)
    metas.guardar_metas(s, {{"ana": 10000}}, rol="admin")
    registrar_venta(s, [ItemCarrito(sku="LQ-0001", modo="unidad", cantidad=2)], "Efectivo",
                    edad_verificada=True, rol="vendedor", usuario="ana")
    st.session_state["store"] = s
s = st.session_state["store"]
{modulo}.render(Ctx(store=s, cfg=config.leer(s), en_la_nube=False, rol="{rol}", usuario="{usuario}"))
"""


def test_pantalla_mis_ventas_muestra_la_meta():
    at = AppTest.from_string(_PANTALLA.format(modulo="mis_ventas", rol="vendedor", usuario="ana"), default_timeout=90)
    at.run()
    assert not at.exception, at.exception
    textos = [str(m.proto.text) for m in at.get("progress")]
    assert any("va en 70 %" in t and "$ 3.000" in t for t in textos), textos


def test_pantalla_novedades_guarda_metas():
    at = AppTest.from_string(_PANTALLA.format(modulo="novedades", rol="admin", usuario="jefe"), default_timeout=90)
    at.run()
    assert not at.exception, at.exception
    assert at.number_input(key="meta_ana").value == 10_000
    at.number_input(key="meta_ana").set_value(20_000)
    next(b for b in at.button if b.label == "Guardar metas").click()
    at.run()
    assert not at.exception, at.exception
    s = at.session_state["store"]
    assert metas.metas(s.tabla(schema.CONFIG)) == {"ana": 20_000}
