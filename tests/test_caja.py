"""Caja: salidas de efectivo y días cerrados."""
from __future__ import annotations

from datetime import date, timedelta

import pytest

from core import caja, schema
from core.ventas import ItemCarrito, VentaError, anular_venta, registrar_venta

from .conftest import AHORA

DIA = date(2026, 12, 5)  # AHORA es el sábado 5-dic a las 9:00 p. m. en Bogotá


def _venta_efectivo(store, sku="LQ-0002"):
    return registrar_venta(store, [ItemCarrito(sku, "unidad", 1)], "Efectivo", edad_verificada=True, ahora=AHORA,
                           rol="vendedor")


def test_salidas_restan_del_esperado(store_con_productos):
    s = store_con_productos
    _venta_efectivo(s)  # $52.000 en efectivo
    a = caja.registrar_salida(s, 30000, "Pago a proveedor", "Hielo y vasos", ahora=AHORA, rol="admin")
    caja.registrar_salida(s, 5000, "Domicilio", ahora=AHORA, rol="admin")
    assert a["fecha_local"] == "2026-12-05" and a["hora_local"] == "21:00"
    r = caja.resumen_dia(s.tabla(schema.VENTAS), DIA, s.tabla(schema.SALIDAS_CAJA))
    assert r.salidas == 35000 and r.esperado(100000) == 100000 + 52000 - 35000
    fila = caja.cerrar_caja(s, DIA, 100000, 117000, ahora=AHORA, rol="admin")
    assert fila["efectivo_esperado"] == 117000 and fila["diferencia"] == 0 and fila["salidas_efectivo"] == 35000


def test_salida_validaciones(store_con_productos):
    s = store_con_productos
    for valor in (0, -1, 1.5, True):
        with pytest.raises(caja.CajaError, match="mayor que cero"):
            caja.registrar_salida(s, valor, "Domicilio", ahora=AHORA, rol="admin")
    with pytest.raises(caja.CajaError, match="Concepto"):
        caja.registrar_salida(s, 1000, "Cerveza para mí", ahora=AHORA, rol="admin")
    with pytest.raises(caja.CajaError, match="en qué se gastó"):
        caja.registrar_salida(s, 1000, "Otro", "  ", ahora=AHORA, rol="admin")
    assert s.tabla(schema.SALIDAS_CAJA).empty
    from core.permisos import PermisoDenegadoError
    from core.turnos import TurnoError

    with pytest.raises(TurnoError, match="turno abierto"):  # el vendedor solo con su turno abierto
        caja.registrar_salida(s, 1000, "Domicilio", ahora=AHORA, rol="vendedor", usuario="ana")
    with pytest.raises(PermisoDenegadoError):
        caja.registrar_salida(s, 1000, "Domicilio", ahora=AHORA, rol="desconocido")


def test_dia_cerrado_bloquea_salidas_y_borrado(store_con_productos):
    s = store_con_productos
    sal = caja.registrar_salida(s, 2000, "Compra para el local", ahora=AHORA, rol="admin")
    otra = caja.registrar_salida(s, 3000, "Domicilio", ahora=AHORA, rol="admin")
    caja.borrar_salida(s, otra["id"], rol="admin")
    assert s.tabla(schema.SALIDAS_CAJA)["id"].tolist() == [sal["id"]]
    caja.cerrar_caja(s, DIA, 0, 0, ahora=AHORA, rol="admin")
    with pytest.raises(caja.CajaError, match="ya se cerró"):
        caja.registrar_salida(s, 1000, "Domicilio", ahora=AHORA, rol="admin")
    with pytest.raises(caja.CajaError, match="ya se cerró"):
        caja.borrar_salida(s, sal["id"], rol="admin")
    with pytest.raises(caja.CajaError, match="No existe"):
        caja.borrar_salida(s, 99, rol="admin")
    # Al día siguiente la caja nueva está abierta.
    caja.registrar_salida(s, 1000, "Domicilio", ahora=AHORA + timedelta(days=1), rol="admin")


def test_no_se_anula_venta_de_dia_cerrado(store_con_productos):
    s = store_con_productos
    v = _venta_efectivo(s)
    caja.cerrar_caja(s, DIA, 0, 52000, ahora=AHORA, rol="admin")
    with pytest.raises(VentaError, match="ya se cerró"):
        anular_venta(s, v["id"], "Devolución", ahora=AHORA, rol="admin")
    assert s.tabla(schema.VENTAS).iloc[0]["estado"] == "activa"


def test_libro_viejo_sin_hoja_de_salidas():
    """Una base guardada antes de este cambio (sin hoja de salidas ni columna nueva) abre igual."""
    import io

    import pandas as pd

    from core.storage import leer_libro

    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        for n in schema.SHEET_NAMES:
            if n == schema.SALIDAS_CAJA:
                continue
            cols = [c for c in schema.columnas(n) if c != "salidas_efectivo"]
            pd.DataFrame(columns=cols).to_excel(xw, sheet_name=n, index=False)
    tablas = leer_libro(buf.getvalue())
    assert list(tablas[schema.SALIDAS_CAJA].columns) == schema.columnas(schema.SALIDAS_CAJA)
    assert "salidas_efectivo" in tablas[schema.CIERRES_CAJA].columns
