"""Mis ventas del vendedor y las novedades que revisa el administrador."""
from __future__ import annotations

from datetime import timedelta

import pytest
from streamlit.testing.v1 import AppTest

from core import caja, schema, turnos
from core import novedades as nov
from core.inventario import stock_por_sku
from core.permisos import ADMIN, VENDEDOR, PermisoDenegadoError
from core.timeutil import local_date
from core.ventas import ItemCarrito, registrar_venta

from .conftest import AHORA

HOY = local_date(AHORA)  # sábado 5-dic-2026 en Bogotá


def _vender(store, usuario="ana", cantidad=1, medio="Efectivo", ahora=AHORA, rol=VENDEDOR):
    return registrar_venta(store, [ItemCarrito(sku="LQ-0001", modo="unidad", cantidad=cantidad)], medio,
                           edad_verificada=True, ahora=ahora, rol=rol, usuario=usuario)


# ------------------------------------------------------------------ quién vendió
def test_la_venta_guarda_quien_vendio(store_con_productos):
    s = store_con_productos
    v = _vender(s, usuario="ana")
    assert v["vendedor"] == "ana"
    assert s.tabla(schema.VENTAS).iloc[-1]["vendedor"] == "ana"
    # Sin usuario (pruebas, herramientas, ventas viejas) queda vacío, no falla.
    v2 = registrar_venta(s, [ItemCarrito(sku="LQ-0001", modo="unidad", cantidad=1)], "Nequi",
                         edad_verificada=True, ahora=AHORA, rol=ADMIN)
    assert v2["vendedor"] == ""


def test_resumen_del_vendedor_solo_cuenta_lo_suyo_y_del_dia(store_con_productos):
    s = store_con_productos
    _vender(s, "ana", 2)  # 7.000 efectivo
    _vender(s, "ana", 1, medio="Nequi")  # 3.500
    _vender(s, "luis", 3)  # de otro vendedor
    _vender(s, "ana", 1, ahora=AHORA - timedelta(days=1))  # de ayer
    r = nov.resumen_vendedor(s.tabla(schema.VENTAS), "ana", HOY)
    assert (r.num_ventas, r.total, r.efectivo, r.anuladas) == (2, 10_500, 7_000, 0)
    assert r.por_medio == {"Efectivo": 7_000, "Nequi": 3_500}
    assert isinstance(r.total, int)
    v = nov.ventas_del_vendedor(s.tabla(schema.VENTAS), "ana", HOY)
    assert list(v["id"]) == sorted(v["id"], reverse=True)  # la última primero
    assert nov.ventas_del_vendedor(s.tabla(schema.VENTAS), "", HOY).empty
    assert nov.resumen_vendedor(s.tabla(schema.VENTAS), "nadie", HOY).total == 0


def test_por_vendedor_para_el_administrador(store_con_productos):
    s = store_con_productos
    _vender(s, "ana", 1)
    _vender(s, "luis", 3)
    _vender(s, "luis", 1)
    registrar_venta(s, [ItemCarrito(sku="LQ-0001", modo="unidad", cantidad=1)], "Efectivo",
                    edad_verificada=True, ahora=AHORA, rol=ADMIN)  # venta sin vendedor registrado
    t = nov.por_vendedor(s.tabla(schema.VENTAS), HOY)
    # De mayor a menor total; en empate, por nombre ("S" mayúscula va antes que "a").
    assert list(t["vendedor"]) == ["luis", "Sin registrar", "ana"]
    fila = t[t["vendedor"] == "luis"].iloc[0]
    assert (int(fila["num"]), int(fila["total"])) == (2, 14_000)
    assert nov.por_vendedor(s.tabla(schema.VENTAS), HOY - timedelta(days=3)).empty


# ------------------------------------------------------------------ avisos
def test_avisar_faltante_y_nota(store_con_productos):
    s = store_con_productos
    f = nov.reportar(s, nov.FALTANTE, "quedan 2 en la nevera", sku="LQ-0001", rol=VENDEDOR, usuario="ana",
                       ahora=AHORA)
    n = nov.reportar(s, nov.NOTA, "=se acabó el hielo", venta_id=7, sku="LQ-0002", rol=VENDEDOR, usuario="ana",
                       ahora=AHORA)
    assert f["estado"] == nov.PENDIENTE and f["venta_id"] == 0
    assert n["texto"].startswith("'")  # el texto libre no se vuelve fórmula en Excel
    assert (n["sku"], n["venta_id"]) == ("", 0)  # una nota no lleva producto ni venta
    tabla = s.tabla(schema.NOVEDADES)
    assert list(tabla["id"]) == [1, 2]
    assert len(nov.pendientes(tabla)) == 2
    assert len(nov.del_usuario(tabla, "ana", HOY)) == 2
    assert nov.del_usuario(tabla, "luis", HOY).empty
    assert list(nov.notas_del_equipo(tabla, HOY)["id"]) == [2]
    assert list(nov.notas_del_equipo(tabla, HOY + timedelta(days=1))["id"]) == [2]  # sigue visible al otro día
    assert nov.notas_del_equipo(tabla, HOY + timedelta(days=2)).empty


@pytest.mark.parametrize(
    ("tipo", "kw", "mensaje"),
    [
        ("Otro", {}, "inválido"),
        (nov.NOTA, {}, "Escriba la nota"),
        (nov.FALTANTE, {}, "Elija el producto"),
        (nov.FALTANTE, {"sku": "NO-EXISTE"}, "Elija el producto"),
        (nov.ANULACION, {"venta_id": 1}, "por qué"),
        (nov.NOTA, {"venta_id": -1, "texto": "x"}, "inválido"),
    ],
)
def test_avisos_invalidos(store_con_productos, tipo, kw, mensaje):
    texto = kw.pop("texto", "")
    with pytest.raises(nov.NovedadError, match=mensaje):
        nov.reportar(store_con_productos, tipo, texto, rol=VENDEDOR, usuario="ana", **kw)
    assert store_con_productos.tabla(schema.NOVEDADES).empty


def test_aviso_pide_usuario_y_perfil(store_con_productos):
    with pytest.raises(nov.NovedadError, match="usuario"):
        nov.reportar(store_con_productos, nov.NOTA, "hola", rol=VENDEDOR, usuario="  ")
    with pytest.raises(PermisoDenegadoError):
        nov.reportar(store_con_productos, nov.NOTA, "hola", rol="desconocido", usuario="x")


# ------------------------------------------------------------------ anulaciones
def test_vendedor_pide_anular_y_el_admin_aprueba(store_con_productos):
    s = store_con_productos
    antes = stock_por_sku(s.tabla(schema.MOVIMIENTOS))["LQ-0001"]
    v = _vender(s, "ana", 2)
    n = nov.reportar(s, nov.ANULACION, "el cliente cambió de cerveza", venta_id=v["id"], rol=VENDEDOR,
                       usuario="ana", ahora=AHORA)
    assert nov.anulacion_pedida(s.tabla(schema.NOVEDADES), v["id"])
    with pytest.raises(nov.NovedadError, match="Ya se pidió"):
        nov.reportar(s, nov.ANULACION, "otra vez", venta_id=v["id"], rol=VENDEDOR, usuario="ana")
    # El vendedor no puede resolver su propio pedido.
    with pytest.raises(PermisoDenegadoError):
        nov.resolver(s, n["id"], True, rol=VENDEDOR, usuario="ana")

    nov.resolver(s, n["id"], True, "listo", rol=ADMIN, usuario="jefe", ahora=AHORA)
    venta = s.tabla(schema.VENTAS).set_index("id").loc[v["id"]]
    assert venta["estado"] == "anulada"
    assert "pedida por ana" in venta["motivo_anulacion"]
    assert stock_por_sku(s.tabla(schema.MOVIMIENTOS))["LQ-0001"] == antes  # el stock volvió
    fila = s.tabla(schema.NOVEDADES).iloc[0]
    assert (fila["estado"], fila["resuelto_por"], fila["respuesta"]) == (nov.RESUELTA, "jefe", "listo")
    assert fila["resuelto_utc"]
    assert not nov.anulacion_pedida(s.tabla(schema.NOVEDADES), v["id"])
    with pytest.raises(nov.NovedadError, match="ya se resolvió"):
        nov.resolver(s, n["id"], True, rol=ADMIN, usuario="jefe")
    with pytest.raises(nov.NovedadError, match="ya está anulada"):
        nov.reportar(s, nov.ANULACION, "x", venta_id=v["id"], rol=VENDEDOR, usuario="ana")
    assert nov.resumen_vendedor(s.tabla(schema.VENTAS), "ana", HOY).anuladas == 1


def test_admin_rechaza_y_la_venta_no_cambia(store_con_productos):
    s = store_con_productos
    v = _vender(s, "ana")
    n = nov.reportar(s, nov.ANULACION, "me equivoqué", venta_id=v["id"], rol=VENDEDOR, usuario="ana", ahora=AHORA)
    nov.resolver(s, n["id"], False, "la venta está bien", rol=ADMIN, usuario="jefe")
    assert s.tabla(schema.VENTAS).iloc[-1]["estado"] == "activa"
    assert s.tabla(schema.NOVEDADES).iloc[0]["estado"] == nov.RECHAZADA
    assert len(nov.historial(s.tabla(schema.NOVEDADES), HOY - timedelta(days=6), HOY + timedelta(days=1))) == 1


def test_solo_pide_anular_sus_ventas(store_con_productos):
    s = store_con_productos
    v = _vender(s, "luis")
    with pytest.raises(nov.NovedadError, match="otra persona"):
        nov.reportar(s, nov.ANULACION, "x", venta_id=v["id"], rol=VENDEDOR, usuario="ana")
    with pytest.raises(nov.NovedadError, match="No existe"):
        nov.reportar(s, nov.ANULACION, "x", venta_id=999, rol=VENDEDOR, usuario="ana")
    # El administrador sí puede dejar el pedido sobre cualquier venta.
    nov.reportar(s, nov.ANULACION, "revisar", venta_id=v["id"], rol=ADMIN, usuario="jefe")


def test_caja_cerrada_deja_el_pedido_pendiente(store_con_productos):
    s = store_con_productos
    v = _vender(s, "ana")
    n = nov.reportar(s, nov.ANULACION, "se cobró dos veces", venta_id=v["id"], rol=VENDEDOR, usuario="ana")
    caja.cerrar_caja(s, HOY, base_inicial=0, efectivo_contado=3_500, ahora=AHORA, rol=ADMIN)
    with pytest.raises(ValueError, match="ya se cerró"):
        nov.resolver(s, n["id"], True, rol=ADMIN, usuario="jefe", ahora=AHORA)
    assert s.tabla(schema.NOVEDADES).iloc[0]["estado"] == nov.PENDIENTE  # el admin la puede rechazar
    nov.resolver(s, n["id"], False, "la caja ya se cerró", rol=ADMIN, usuario="jefe")


def test_turno_cerrado_deja_el_pedido_pendiente(store_con_productos):
    s = store_con_productos
    t = turnos.abrir_turno(s, 50_000, AHORA, rol=VENDEDOR, usuario="ana")
    v = _vender(s, "ana")
    assert v["turno_id"] == t["id"]
    n = nov.reportar(s, nov.ANULACION, "se cobró dos veces", venta_id=v["id"], rol=VENDEDOR, usuario="ana")
    turnos.cerrar_turno(s, t["id"], 50_000 + v["total"], ahora=AHORA + timedelta(hours=1), rol=VENDEDOR,
                        usuario="ana")
    with pytest.raises(ValueError, match="ya se cerró"):
        nov.resolver(s, n["id"], True, rol=ADMIN, usuario="jefe", ahora=AHORA)
    assert s.tabla(schema.NOVEDADES).iloc[0]["estado"] == nov.PENDIENTE
    assert s.tabla(schema.VENTAS).iloc[0]["estado"] == "activa"


def test_aprobar_si_la_venta_ya_se_anulo_por_otro_lado(store_con_productos):
    from core.ventas import anular_venta

    s = store_con_productos
    v = _vender(s, "ana")
    n = nov.reportar(s, nov.ANULACION, "duplicada", venta_id=v["id"], rol=VENDEDOR, usuario="ana")
    anular_venta(s, v["id"], "la anuló el admin en Ventas", ahora=AHORA, rol=ADMIN)
    nov.resolver(s, n["id"], True, rol=ADMIN, usuario="jefe")  # no falla ni anula dos veces
    assert s.tabla(schema.NOVEDADES).iloc[0]["estado"] == nov.RESUELTA


def test_resolver_aviso_inexistente_y_marcar_visto(store_con_productos):
    s = store_con_productos
    with pytest.raises(nov.NovedadError, match="No existe"):
        nov.resolver(s, 5, True, rol=ADMIN, usuario="jefe")
    n = nov.reportar(s, nov.FALTANTE, sku="LQ-0002", rol=VENDEDOR, usuario="ana")
    nov.resolver(s, n["id"], True, rol=ADMIN, usuario="jefe")
    assert nov.pendientes(s.tabla(schema.NOVEDADES)).empty


# ------------------------------------------------------------------ pantallas
_PANTALLA = """
import streamlit as st
from core import config
from core import novedades as nucleo
from core.inventario import ProductoNuevo, crear_producto
from core.storage import MemoryBackend, Store
from core.ventas import ItemCarrito, registrar_venta
from views.contexto import Ctx
from views import {modulo}

if "store" not in st.session_state:
    s = Store(MemoryBackend())
    s.cargar()
    crear_producto(s, ProductoNuevo(nombre="Águila", categoria="Cerveza", presentacion="Lata", precio_venta=3500,
                                    costo=2400, stock_minimo=6, stock_inicial=30), rol="admin")
    v = registrar_venta(s, [ItemCarrito(sku="LQ-0001", modo="unidad", cantidad=2)], "Efectivo",
                        edad_verificada=True, rol="vendedor", usuario="ana")
    nucleo.reportar(s, nucleo.ANULACION, "cliente devolvió", venta_id=v["id"], rol="vendedor", usuario="ana")
    nucleo.reportar(s, nucleo.NOTA, "se acabó el hielo", rol="vendedor", usuario="ana")
    nucleo.reportar(s, nucleo.FALTANTE, sku="LQ-0001", rol="vendedor", usuario="ana")
    st.session_state["store"] = s
s = st.session_state["store"]
{modulo}.render(Ctx(store=s, cfg=config.leer(s), en_la_nube=False, rol="{rol}", usuario="{usuario}"))
"""


def test_pantalla_mis_ventas_del_vendedor():
    at = AppTest.from_string(_PANTALLA.format(modulo="mis_ventas", rol="vendedor", usuario="ana"), default_timeout=90)
    at.run()
    assert not at.exception, at.exception
    assert [m.value for m in at.metric] == ["$ 7.000", "1", "$ 7.000"]
    assert any("Mis avisos (3)" in t.label for t in at.tabs)


def test_pantalla_novedades_del_admin_aprueba():
    at = AppTest.from_string(_PANTALLA.format(modulo="novedades", rol="admin", usuario="jefe"), default_timeout=90)
    at.run()
    assert not at.exception, at.exception
    assert at.metric[0].value == "3"
    at.button(key="aprobar_1").click()
    at.run()
    assert not at.exception, at.exception
    assert at.metric[0].value == "2"
    at.button(key="visto_2").click()
    at.run()
    assert at.metric[0].value == "1"


def test_base_vieja_sin_columna_vendedor_ni_hoja_novedades():
    """Una base guardada antes de 0.14.0 (sin `vendedor` ni `novedades`) abre y sigue funcionando."""
    import io

    import pandas as pd

    from core.storage import MemoryBackend, Store, escribir_libro, leer_libro

    viejas = leer_libro(None)
    viejas[schema.VENTAS] = pd.DataFrame([{"id": 1, "fecha_local": HOY.isoformat(), "total": 3500,
                                           "descuento": 0, "medio_pago": "Efectivo", "estado": "activa"}])
    data = escribir_libro(viejas)
    # Quita la columna y la hoja nuevas, como estaría el Excel real de antes.
    hojas = pd.read_excel(io.BytesIO(data), sheet_name=None, dtype=object, engine="openpyxl")
    hojas[schema.VENTAS] = hojas[schema.VENTAS].drop(columns=["vendedor"])
    hojas.pop(schema.NOVEDADES)
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as w:
        for nombre, df in hojas.items():
            df.to_excel(w, sheet_name=nombre, index=False)
    backend = MemoryBackend()
    backend.data, backend.sha = buf.getvalue(), "viejo"
    s = Store(backend)
    s.cargar()
    ventas = s.tabla(schema.VENTAS)
    assert ventas.iloc[0]["vendedor"] == ""
    assert s.tabla(schema.NOVEDADES).empty
    assert list(nov.por_vendedor(ventas, HOY)["vendedor"]) == ["Sin registrar"]
    nov.reportar(s, nov.NOTA, "primera nota", rol=VENDEDOR, usuario="ana")  # se guarda con la hoja nueva
    assert len(leer_libro(backend.data)[schema.NOVEDADES]) == 1
