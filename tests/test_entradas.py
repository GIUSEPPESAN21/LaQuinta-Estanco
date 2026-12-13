"""Entrada de mercancía con varios productos en una sola factura."""
from __future__ import annotations

import pytest

from core import schema
from core.inventario import InventarioError, LineaEntrada, registrar_entradas, stock_por_sku
from core.permisos import PermisoDenegadoError

from .conftest import AHORA


def test_factura_con_varios_productos(store_con_productos):
    s = store_con_productos
    n = registrar_entradas(
        s,
        [LineaEntrada("LQ-0001", 24, 2600), LineaEntrada("LQ-0002", 5, 40500), LineaEntrada("LQ-0001", 6, 2600)],
        "Factura 123 Distribuidora",
        ahora=AHORA,
        rol="admin",
    )
    assert n == 35
    assert stock_por_sku(s.tabla(schema.MOVIMIENTOS)) == {"LQ-0001": 60, "LQ-0002": 10}
    p = s.tabla(schema.PRODUCTOS).set_index("sku")
    # Águila: (30 × 2.400 + 24 × 2.600) / 54 = 2.488,9 → 2.489; luego (54 × 2.489 + 6 × 2.600) / 60 = 2.500,1 → 2.500
    assert p.at["LQ-0001", "costo"] == 2500
    # Aguardiente: (5 × 38.500 + 5 × 40.500) / 10 = 39.500
    assert p.at["LQ-0002", "costo"] == 39500
    movs = s.tabla(schema.MOVIMIENTOS)
    entradas = movs[movs["tipo"] == "entrada"]
    assert len(entradas) == 3 and (entradas["nota"] == "Factura 123 Distribuidora").all()


def test_factura_todo_o_nada(store_con_productos):
    s = store_con_productos
    antes = len(s.tabla(schema.MOVIMIENTOS))
    with pytest.raises(InventarioError, match="Línea 2"):
        registrar_entradas(s, [LineaEntrada("LQ-0001", 6, 2400), LineaEntrada("LQ-9999", 1, 100)], ahora=AHORA, rol="admin")
    with pytest.raises(InventarioError, match="Línea 2: la cantidad"):
        registrar_entradas(s, [LineaEntrada("LQ-0001", 6, 2400), LineaEntrada("LQ-0002", 0, 100)], ahora=AHORA, rol="admin")
    with pytest.raises(InventarioError, match="Línea 1"):
        registrar_entradas(s, [LineaEntrada("LQ-0001", 6, -1)], ahora=AHORA, rol="admin")
    with pytest.raises(InventarioError, match="no tiene productos"):
        registrar_entradas(s, [], ahora=AHORA, rol="admin")
    assert len(s.tabla(schema.MOVIMIENTOS)) == antes


def test_vendedor_no_registra_entradas(store_con_productos):
    with pytest.raises(PermisoDenegadoError):
        registrar_entradas(store_con_productos, [LineaEntrada("LQ-0001", 6, 2400)], ahora=AHORA, rol="vendedor")
