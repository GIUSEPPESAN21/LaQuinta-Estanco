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


def _entrar(at: AppTest, usuario: str, clave: str) -> AppTest:
    campos = {t.label: t for t in at.text_input}
    if "Usuario" in campos:
        campos["Usuario"].input(usuario)
    campos["Clave"].input(clave)
    at.button[0].click()
    at.run()
    assert not at.exception, at.exception
    return at


def test_login_demo_por_perfil():
    at = AppTest.from_file(APP, default_timeout=90)
    at.run()
    assert not at.exception
    _entrar(at, "admin", "mala")
    assert any("incorrectos" in e.value for e in at.error)
    _entrar(at, "admin", "demo1234")
    assert not any(t.label == "Clave" for t in at.text_input)  # ya no está el formulario de acceso
    assert at.session_state["usuario"].rol == "admin"
    assert any("Administrador" in c.value for c in at.sidebar.caption)


def test_vendedor_abre_directo_en_vender():
    at = AppTest.from_file(APP, default_timeout=90)
    at.run()
    _entrar(at, "vendedor", "demo1234")
    assert at.session_state["usuario"].rol == "vendedor"
    assert any("Vendedor" in c.value for c in at.sidebar.caption)
    # La pantalla que se abre es la de vender (buscador de productos).
    assert any(t.key == "buscar_producto" for t in at.text_input)


def test_clave_unica_de_siempre_sigue_funcionando():
    at = AppTest.from_file(APP, default_timeout=90)
    at.secrets["APP_PASSWORD"] = "clave-del-negocio"
    at.run()
    assert [t.label for t in at.text_input] == ["Clave"]  # sin campo de usuario
    _entrar(at, "", "otra")
    assert any("incorrecta" in e.value for e in at.error)
    _entrar(at, "", "clave-del-negocio")
    assert at.session_state["usuario"].rol == "admin"


@pytest.mark.parametrize("modulo", ["inicio", "vender", "turno", "mis_ventas", "inventario", "ventas", "novedades", "caja",
                                    "reportes", "ajustes"])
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


def test_usuarios_desde_los_secrets():
    from core import auth

    at = AppTest.from_file(APP, default_timeout=90)
    at.secrets["APP_PASSWORD"] = "clave-del-negocio"
    at.secrets["USUARIOS"] = {
        "dueno": {"nombre": "Dueño", "rol": "admin", "clave": auth.hash_clave("dueno-2026", iteraciones=1_000)},
        "ana": {"nombre": "Ana", "rol": "vendedor", "clave": auth.hash_clave("ana-2026x", iteraciones=1_000)},
        "pepe": {"nombre": "Pepe", "rol": "vendedor", "clave": "en-texto"},
    }
    at.run()
    assert [t.label for t in at.text_input] == ["Usuario", "Clave"]
    _entrar(at, "ana", "clave-del-negocio")  # con usuarios, la clave única ya no abre
    assert at.error
    _entrar(at, "ana", "ana-2026x")
    assert at.session_state["usuario"].nombre == "Ana"
    assert not any("pepe" in w.value for w in at.sidebar.warning)  # el vendedor no ve la configuración

    at = AppTest.from_file(APP, default_timeout=90)
    at.secrets["USUARIOS"] = {
        "dueno": {"nombre": "Dueño", "rol": "admin", "clave": auth.hash_clave("dueno-2026", iteraciones=1_000)},
        "pepe": {"nombre": "Pepe", "rol": "vendedor", "clave": "en-texto"},
    }
    at.run()
    _entrar(at, "DUENO", "dueno-2026")
    assert at.session_state["usuario"].rol == "admin"
    assert any("pepe" in w.value for w in at.sidebar.warning)  # el admin sí ve el error de la lista


def test_quitar_usuario_cierra_su_sesion():
    from core import auth

    h = auth.hash_clave("ana-2026x", iteraciones=1_000)
    admin = {"nombre": "Dueño", "rol": "admin", "clave": h}
    at = AppTest.from_file(APP, default_timeout=90)
    at.secrets["USUARIOS"] = {"dueno": admin, "ana": {"nombre": "Ana", "rol": "vendedor", "clave": h}}
    at.run()
    _entrar(at, "ana", "ana-2026x")
    assert at.session_state["usuario"].usuario == "ana"
    at.secrets["USUARIOS"] = {"dueno": admin}
    at.run()
    assert "usuario" not in at.session_state
    assert [t.label for t in at.text_input] == ["Usuario", "Clave"]


def test_codigo_desconocido_se_asigna_desde_vender():
    at = AppTest.from_string(_PLANTILLA.format(modulo="vender").replace("en_la_nube=False)",
                                                                       "en_la_nube=False, rol='admin')"),
                             default_timeout=90)
    at.run()
    at.text_input(key="buscar_producto").input("7702049000016").run()
    assert not at.exception, at.exception
    caja = at.selectbox(key="asignar_7702049000016")
    caja.select(caja.options[0]).run()
    next(b for b in at.button if b.label == "Guardar código y agregar").click().run()
    assert not at.exception, at.exception
    s = at.session_state["store"]
    p = s.tabla("productos")
    sku = p[p["codigo_barras"] == "7702049000016"]["sku"].tolist()
    assert len(sku) == 1
    assert at.session_state["carrito"] == [{"sku": sku[0], "modo": "unidad", "cantidad": 1}]


def test_inicio_avisa_precios_de_ejemplo():
    at = AppTest.from_string(_PLANTILLA.format(modulo="inicio").replace(
        "demo.cargar_demo(s)", "demo.cargar_demo(s); demo.empezar_en_limpio(s, True)"), default_timeout=90)
    at.run()
    assert not at.exception, at.exception
    assert any("precios y costos del catálogo todavía son los de ejemplo" in w.value for w in at.warning)


def test_vendedor_no_registra_codigos_y_stock_cero_no_cobra():
    at = _vista("vender")  # perfil vendedor
    at.text_input(key="buscar_producto").input("7702049000016").run()
    assert not at.exception, at.exception
    assert any("no está registrado" in w.value for w in at.warning)
    assert not any(b.label == "Guardar código y agregar" for b in at.button)
    # Un producto con más unidades en la cuenta que en el sistema no se puede cobrar.
    s = at.session_state["store"]
    from core.inventario import stock_por_sku

    sku, hay = next((k, v) for k, v in stock_por_sku(s.tabla("movimientos")).items() if v > 0)
    at.session_state["carrito"] = [{"sku": sku, "modo": "unidad", "cantidad": hay + 1}]
    at.run()
    assert not at.exception, at.exception
    assert any("No hay stock suficiente" in e.value for e in at.error)
    assert next(b for b in at.button if b.label.startswith("Cobrar")).disabled


def test_salida_de_caja_desde_la_interfaz():
    at = AppTest.from_string(_PLANTILLA.format(modulo="caja").replace("en_la_nube=False)",
                                                                     "en_la_nube=False, rol='admin')"),
                             default_timeout=90)
    at.run()
    valor = next(t for t in at.text_input if t.label == "Valor")
    valor.input("45000")
    next(b for b in at.button if b.label == "Registrar salida").click().run()
    assert not at.exception, at.exception
    s = at.session_state["store"]
    assert s.tabla("salidas_caja")["valor"].tolist() == [45000]
    assert any("Salidas de efectivo" == m.label and "45.000" in m.value for m in at.metric)


def test_entrada_de_varios_productos_desde_la_interfaz():
    at = AppTest.from_string(_PLANTILLA.format(modulo="inventario").replace(
        "en_la_nube=False)", "en_la_nube=False, rol='admin')"), default_timeout=90)
    at.run()
    for k in (0, 1):
        caja = at.selectbox(key="sel_entrada")
        caja.select(caja.options[k]).run()
        assert not at.exception, at.exception
        next(b for b in at.button if b.label == "Agregar a la factura").click().run()
        assert not at.exception, at.exception
    assert len(at.session_state["entrada_lineas"]) == 2
    s = at.session_state["store"]
    antes = len(s.tabla("movimientos"))
    next(b for b in at.button if b.label.startswith("Guardar entrada de 2")).click().run()
    assert not at.exception, at.exception
    assert len(s.tabla("movimientos")) == antes + 2
    assert at.session_state["entrada_lineas"] == []


def test_admin_crea_y_desactiva_un_vendedor_desde_usuarios():
    at = AppTest.from_string(_PLANTILLA.format(modulo="usuarios").replace(
        "en_la_nube=False)", "en_la_nube=False, rol='admin', usuario='dueno')"), default_timeout=90)
    at.run()
    assert not at.exception, at.exception
    assert any("Cree primero su propio usuario" in w.value for w in at.warning)
    campos = {t.label: t for t in at.text_input}
    campos["Nombre de la persona"].input("Ana Gómez")
    campos["Usuario para entrar"].input("ana")
    next(v for k, v in campos.items() if k.startswith("Clave (mínimo")).input("ana-2026x")
    campos["Repita la clave"].input("ana-2026x")
    next(b for b in at.button if b.label == "Crear usuario").click().run()
    assert not at.exception, at.exception
    s = at.session_state["store"]
    assert s.tabla("usuarios")["usuario"].tolist() == ["ana"]
    next(b for b in at.button if b.label == "Desactivar").click().run()
    assert not at.exception, at.exception
    assert s.tabla("usuarios")["activo"].tolist() == [0]
    assert [t.label for t in at.tabs] == ["Usuarios", "Bitácora"]  # igual que el maestro


def test_desde_la_clave_unica_se_crea_el_maestro():
    at = AppTest.from_string(_PLANTILLA.format(modulo="usuarios").replace(
        "en_la_nube=False)", "en_la_nube=False, rol='admin', usuario='admin')"), default_timeout=90)
    at.run()
    assert not at.exception, at.exception
    perfil = next(r for r in at.radio if r.label == "Perfil")
    assert perfil.options == ["Maestro SAVA", "Administrador", "Vendedor"]
    assert perfil.value == "vendedor"
    campos = {t.label: t for t in at.text_input}
    campos["Nombre de la persona"].input("Joseph Sánchez")
    campos["Usuario para entrar"].input("giuseppesan")
    perfil.set_value("maestro")
    next(v for k, v in campos.items() if k.startswith("Clave (mínimo")).input("clave-larga-1")
    campos["Repita la clave"].input("clave-larga-1")
    next(b for b in at.button if b.label == "Crear usuario").click().run()
    assert not at.exception, at.exception
    fila = at.session_state["store"].tabla("usuarios").iloc[0]
    assert fila["usuario"] == "giuseppesan" and fila["rol"] == "maestro" and fila["creado_por"] == "admin"
    assert not any("Cree primero" in w.value for w in at.warning)


def test_maestro_de_los_secrets_entra_y_ve_usuarios():
    from core import auth

    h = auth.hash_clave("sava-2026x", iteraciones=1_000)
    at = AppTest.from_file(APP, default_timeout=90)
    at.secrets["USUARIOS"] = {"sava": {"nombre": "SAVA Software", "rol": "maestro", "clave": h}}
    at.run()
    _entrar(at, "sava", "sava-2026x")
    assert at.session_state["usuario"].rol == "maestro"
    assert any("Maestro SAVA" in c.value for c in at.sidebar.caption)


def test_centro_de_inventario_abre_todas_las_pestanas():
    at = AppTest.from_string(_PLANTILLA.format(modulo="centro").replace(
        "en_la_nube=False)", "en_la_nube=False, rol='admin')"), default_timeout=90)
    at.run()
    assert not at.exception, at.exception
    assert len(at.tabs) == 5
    assert any(m.label == "Salud del inventario" for m in at.metric)


def test_acerca_de_sava_y_pie_en_cada_pantalla():
    from core import sava

    at = AppTest.from_file(APP, default_timeout=90)
    at.run()
    assert any("Todos los derechos reservados" in str(h.proto) for h in at.get("html"))  # pie también en el acceso
    _entrar(at, "vendedor", "demo1234")
    assert not at.exception, at.exception
    pie = [str(h.proto) for h in at.get("html") if "lq-pie" in str(h.proto)]
    assert pie and sava.WHATSAPP in pie[0]
    barra = " ".join(c.value for c in at.sidebar.caption)
    assert sava.TELEFONO in barra and "derechos reservados" in barra and sava.CORREO in barra


def test_pagina_acerca_de_sava():
    from core import sava

    at = AppTest.from_string(
        "from pathlib import Path\nfrom views import sava_info\n"
        f"sava_info.render('Estanco La Quinta', Path({str(Path(APP).parent / 'assets' / 'sava-claro.png')!r}))",
        default_timeout=90)
    at.run()
    assert not at.exception, at.exception
    pagina = " ".join(str(h.proto) for h in at.get("html"))
    assert "Su plan" in pagina and "SAVA NFC" in pagina and sava.CEO_NOMBRE in pagina
    assert "derechos reservados" in pagina and sava.TELEFONO in pagina


def test_sava_datos_oficiales():
    from core import sava

    assert sava.enlace_whatsapp().startswith("https://wa.me/57")
    assert "%20" in sava.enlace_soporte("Estanco La Quinta", "Vender")
    assert "$" not in sava.pie_promocional() and "IA" in sava.pie_promocional()  # sin precios
    assert [s.nombre for s in sava.SERVICIOS] == ["SAVA Stock", "SAVA NFC", "SAVA Setup", "SAVA Care"]


def test_ajustes_sin_botones_de_demo_con_datos_reales():
    at = AppTest.from_string(_PLANTILLA.format(modulo="ajustes").replace(
        "demo.cargar_demo(s)", "demo.cargar_demo(s)\n    demo.empezar_en_limpio(s, True)"), default_timeout=90)
    at.run()
    assert not at.exception, at.exception
    etiquetas = [b.label for b in at.button]
    assert "Cargar datos de demostración" not in etiquetas
    assert "Empezar con datos reales" not in etiquetas
    assert any("Programa en operación" in c.value for c in at.caption)


def test_ajustes_con_demo_muestra_sus_opciones():
    at = _vista("ajustes")
    assert any(b.label == "Empezar con datos reales" for b in at.button)
