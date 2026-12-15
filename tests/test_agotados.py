"""Resumen de agotados para la pantalla Hoy (cuántos, por categoría y cuáles se venden)."""
from __future__ import annotations

from datetime import timedelta

from core import schema
from core.inventario import (
    ProductoNuevo,
    ajustar_stock,
    crear_producto,
    resumen_agotados,
    tabla_inventario,
)
from core.ventas import ItemCarrito, registrar_venta

from .conftest import AHORA


def _resumen(store, ahora=AHORA, **kw):
    inv = tabla_inventario(store.tabla(schema.PRODUCTOS), store.tabla(schema.MOVIMIENTOS))
    return resumen_agotados(inv, store.tabla(schema.MOVIMIENTOS), ahora=ahora, **kw)


def test_sin_agotados(store_con_productos):
    r = _resumen(store_con_productos)
    assert (r.total, r.activos, r.por_categoria, r.urgentes) == (0, 2, [], [])
    assert not r.parece_sin_contar


def test_agotado_que_se_vende_va_primero_y_por_categoria(store_con_productos):
    s = store_con_productos
    # El aguardiente se vende hasta quedar en 0: es urgente.
    registrar_venta(s, [ItemCarrito("LQ-0002", "unidad", 5)], "Efectivo", edad_verificada=True,
                    ahora=AHORA, rol="admin")
    # Un producto nuevo sin stock y sin ventas: agotado, pero no urgente (sin categoría queda en «Otros»).
    crear_producto(s, ProductoNuevo(nombre="Hielo", categoria="", presentacion="Bolsa", precio_venta=3000, costo=1500),
                   ahora=AHORA, rol="admin")
    r = _resumen(s)
    assert r.total == 2 and r.activos == 3
    assert r.por_categoria == [("Aguardiente", 1), ("Otros", 1)]
    assert len(r.urgentes) == 1 and r.urgentes[0][1] == 5 and "Aguardiente" in r.urgentes[0][0]
    assert r.parece_sin_contar  # 2 de 3 en cero: seguramente falta contar


def test_ventas_viejas_no_cuentan_como_urgentes(store_con_productos):
    s = store_con_productos
    registrar_venta(s, [ItemCarrito("LQ-0002", "unidad", 5)], "Efectivo", edad_verificada=True,
                    ahora=AHORA, rol="admin")
    r = _resumen(s, ahora=AHORA + timedelta(days=45), dias=30)
    assert r.total == 1 and r.urgentes == [] and r.dias == 30


def test_ajuste_a_cero_sin_ventas_no_es_urgente(store_con_productos):
    s = store_con_productos
    ajustar_stock(s, "LQ-0001", 0, "Conteo", ahora=AHORA, rol="admin")
    r = _resumen(s)
    assert r.total == 1 and r.por_categoria == [("Cerveza", 1)] and r.urgentes == []


def test_categorias_de_la_que_mas_tiene_a_la_que_menos_y_limite(store):
    for i in range(3):
        crear_producto(store, ProductoNuevo(nombre=f"Ron {i}", categoria="Ron", presentacion="750", precio_venta=1,
                                            costo=1), ahora=AHORA, rol="admin")
    crear_producto(store, ProductoNuevo(nombre="Vino", categoria="Vino", presentacion="750", precio_venta=1, costo=1),
                   ahora=AHORA, rol="admin")
    r = _resumen(store, limite=1)
    assert r.por_categoria == [("Ron", 3), ("Vino", 1)]
