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


def test_hoy_resume_los_agotados_sin_lista_roja():
    at = AppTest.from_string(_PLANTILLA.format(modulo="inicio").replace(
        "demo.cargar_demo(s)", "demo.cargar_demo(s); demo.empezar_en_limpio(s, True)"), default_timeout=90)
    at.run()
    assert not at.exception, at.exception
    agotados = next(m for m in at.metric if m.label == "Agotados")
    assert int(agotados.value) > 0
    aviso = " ".join(str(h.proto) for h in at.get("html") if "lq-aviso" in str(h.proto))
    assert f"<b>{agotados.value}</b> productos en cero" in aviso and "lq-et-peligro" in aviso
    assert not any(e.value.startswith("Agotados:") for e in at.error)  # la lista roja de antes
    assert any("Inventario → Conteo" in c.value for c in at.caption)  # casi todo en cero: falta contar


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
    at.session_state["inv_tab"] = "Entrada de mercancía"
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
    from views import centro

    at = AppTest.from_string(_PLANTILLA.format(modulo="centro").replace(
        "en_la_nube=False)", "en_la_nube=False, rol='admin')"), default_timeout=90)
    at.run()
    assert not at.exception, at.exception
    assert [t.label for t in at.tabs] == centro.PESTANAS
    assert any(m.label == "Salud del inventario" for m in at.metric)
    # Pestañas perezosas: cada una se arma solo cuando se abre, y todas abren sin error.
    for pestana in centro.PESTANAS[1:]:
        at.session_state["centro_tab"] = pestana
        at.run()
        assert not at.exception, (pestana, at.exception)
    assert not any(m.label == "Salud del inventario" for m in at.metric)


def test_inventario_abre_todas_las_pestanas_una_a_la_vez():
    from views import inventario

    at = AppTest.from_string(_PLANTILLA.format(modulo="inventario").replace(
        "en_la_nube=False)", "en_la_nube=False, rol='admin')"), default_timeout=90)
    at.run()
    assert [t.label for t in at.tabs] == inventario.PESTANAS
    assert not any(n.label == "Contado" for n in at.number_input)  # Conteo no se arma si no está abierto
    for pestana in inventario.PESTANAS:
        at.session_state["inv_tab"] = pestana
        at.run()
        assert not at.exception, (pestana, at.exception)
    # Productos: crear y editar en una sola pestaña.
    at.session_state["inv_tab"] = "Productos"
    at.run()
    assert at.selectbox(key="sel_editar") is not None
    at.session_state["prod_modo"] = "Crear un producto"
    at.run()
    assert any(b.label == "Crear producto" for b in at.button)


def test_acerca_de_sava_y_pie_en_cada_pantalla():
    from core import sava

    at = AppTest.from_file(APP, default_timeout=90)
    at.run()
    assert any("Todos los derechos reservados" in str(h.proto) for h in at.get("html"))  # pie también en el acceso
    _entrar(at, "vendedor", "demo1234")
    assert not at.exception, at.exception
    pie = [str(h.proto) for h in at.get("html") if "lq-pie" in str(h.proto)]
    assert pie and sava.WHATSAPP in pie[0]
    assert "A Tu Negocio Para Hacerlo Crecer" in pie[0] and "svm-pie" in pie[0]  # tarjeta de marca con el lema
    barra = " ".join(str(h.proto) for h in at.sidebar.get("html"))
    assert "svm-lateral" in barra and sava.WHATSAPP in barra and sava.INSTAGRAM in barra
    assert "Para Hacerlo Crecer" in barra and "savasoftware.streamlit.app" in barra and "2026 SAVA Software" in barra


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
    assert "$" not in sava.pie_promocional() and "SAVA Software" in sava.pie_promocional()  # sin precios
    assert "IA para" not in sava.pie_promocional()  # sin el lema que Joseph no quiere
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


def test_hoy_lleva_al_pedido_del_proveedor():
    at = AppTest.from_file(APP, default_timeout=90)
    at.run()
    _entrar(at, "admin", "demo1234")
    boton = next(b for b in at.button if b.label.startswith("Armar el pedido completo"))
    boton.click().run()
    assert not at.exception, at.exception
    assert at.session_state["centro_tab"] == "Pedido al proveedor"
    assert any(m.label == "Costo aproximado del pedido" for m in at.metric)


def test_existencias_filtra_agotados_desde_hoy():
    at = AppTest.from_string(_PLANTILLA.format(modulo="inventario").replace(
        "demo.cargar_demo(s)", "demo.cargar_demo(s); demo.empezar_en_limpio(s, True)").replace(
        "en_la_nube=False)", "en_la_nube=False, rol='admin')"), default_timeout=90)
    at.session_state["exist_estados"] = ["Agotado"]  # lo que deja el botón «Ver agotados» de Hoy
    at.run()
    assert not at.exception, at.exception
    assert at.multiselect(key="exist_estados").value == ["Agotado"]
    html = "".join(m.value for m in at.markdown)
    assert "lq-et-peligro" in html and "lq-et-ok" not in html



def test_entrar_deja_ficha_de_sesion_y_salir_cierra():
    at = AppTest.from_file(APP, default_timeout=90)
    at.run()
    _entrar(at, "admin", "demo1234")
    ficha = at.session_state["_ficha"]
    assert (ficha.usuario, ficha.rol) == ("admin", "admin")
    next(b for b in at.sidebar.button if b.label == "Salir").click()
    at.run()
    assert not at.exception, at.exception
    assert "usuario" not in at.session_state
    assert [t.label for t in at.text_input] == ["Usuario", "Clave"]


def test_a_las_12_horas_avisa_y_a_las_12_y_media_cierra():
    import time

    at = AppTest.from_file(APP, default_timeout=90)
    at.run()
    _entrar(at, "admin", "demo1234")
    at.session_state["_inicio"] = int(time.time()) - 12 * 3600 - 60
    at.run()
    assert not at.exception, at.exception
    assert any("12 horas" in w.value for w in at.warning)
    assert at.session_state["usuario"].rol == "admin"  # sigue adentro: solo avisa
    at.session_state["_inicio"] = int(time.time()) - 13 * 3600
    at.run()
    assert "usuario" not in at.session_state
    assert any("12 horas" in w.value for w in at.warning)


def test_mas_de_12_horas_sin_uso_cierra_la_sesion():
    import time

    at = AppTest.from_file(APP, default_timeout=90)
    at.run()
    _entrar(at, "admin", "demo1234")
    at.session_state["_uso"] = int(time.time()) - 12 * 3600 - 60
    at.run()
    assert "usuario" not in at.session_state


def test_marca_sava_tarjeta():
    from core import sava
    from views import marca

    assert sava.LEMA == "SAVA Lleva La Tecnología A Tu Negocio Para Hacerlo Crecer"
    pie = marca.bloque_html()
    for texto in ("SAVA Software", "Tecnología A Tu Negocio", "savasoftware.streamlit.app", "WhatsApp", "Instagram"):
        assert texto in pie
    assert f"https://wa.me/{sava.WHATSAPP}?text=" in pie and "https://www.instagram.com/savasoftware" in pie
    assert pie.count("target='_blank'") == 3 and "svm-pie" in pie and "svm-derechos" not in pie
    lateral = marca.bloque_html(lateral=True, derechos=True)
    assert "svm-lateral" in lateral and sava.DERECHOS in lateral
    assert "IA para pymes" not in pie + marca.CSS  # el lema viejo no vuelve


def test_la_frase_vieja_no_vuelve():
    """Pedido de Joseph (1-ene-2027): en todas las pantallas va el lema, y se dice «visita gratis»."""
    from pathlib import Path

    raiz = Path(__file__).resolve().parents[1]
    for carpeta in ("core", "views"):
        for archivo in (raiz / carpeta).glob("*.py"):
            texto = archivo.read_text(encoding="utf-8").lower()
            assert "bajo control" not in texto, archivo.name
            assert "diagnóstico gratis" not in texto and "mi diagnóstico" not in texto, archivo.name


def test_clave_maestra_abre_y_queda_en_la_bitacora():
    from core import auth, schema

    maestra = "maestra-inventada-7"
    usuarios = {"dueno": {"nombre": "Dueño", "rol": "admin", "clave": auth.hash_clave("dueno-2026", iteraciones=1_000)}}
    for secretos in ({"APP_PASSWORD": "clave-del-negocio"}, {"USUARIOS": usuarios}):
        at = AppTest.from_file(APP, default_timeout=90)
        for k, v in {**secretos, "MASTER_PASSWORD": maestra}.items():
            at.secrets[k] = v
        at.run()
        assert not any("maestra" in str(e.value).lower() for e in [*at.markdown, *at.caption, *at.info])
        _entrar(at, "sava", "maestra-inventada-8")
        assert at.error
        _entrar(at, "sava", maestra)
        assert at.session_state["usuario"].rol == "admin"
        assert at.session_state["_soporte"] and "_ficha" not in at.session_state
    from views.contexto import obtener_ctx

    assert "Ingreso de soporte SAVA" in set(obtener_ctx().store.tabla(schema.BITACORA)["accion"])
