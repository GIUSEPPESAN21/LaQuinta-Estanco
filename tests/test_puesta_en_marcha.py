"""Puesta en marcha con datos reales: carga masiva que actualiza, códigos reales y bloqueo con stock en cero."""
from __future__ import annotations

from datetime import UTC, datetime

import pandas as pd
import pytest

from core import catalogo, config, demo, schema
from core.inventario import (
    CLAVE_PRECIOS_EJEMPLO,
    InventarioError,
    asignar_codigo,
    cargar_catalogo,
    stock_por_sku,
)
from core.permisos import PermisoDenegadoError
from core.storage import MemoryBackend, Store
from core.ventas import ItemCarrito, VentaError, faltantes, registrar_venta

from .conftest import AHORA


def _stock(store: Store) -> dict[str, int]:
    return stock_por_sku(store.tabla(schema.MOVIMIENTOS))


def _fila(**cambios) -> dict:
    base = {"categoria": "Ron", "nombre": "Ron Viejo de Caldas", "presentacion": "Botella 750 ml",
            "unidades_paquete": 1, "precio_venta": 62000, "precio_paquete": 0, "costo": 45000,
            "stock_minimo": 6, "stock_inicial": None, "codigo_barras": ""}
    base.update(cambios)
    return base


# ------------------------------------------------------------- carga masiva
def test_carga_actualiza_existentes_y_crea_nuevos(store_con_productos):
    s = store_con_productos
    res = cargar_catalogo(
        s,
        [
            # Existente por nombre (sin tildes ni mayúsculas): cambia precio y costo, stock vacío = no tocar.
            _fila(categoria="Aguardiente", nombre="aguardiente blanco del valle", presentacion="BOTELLA 750 ML",
                  precio_venta=55000, costo=40000, stock_minimo=4),
            # Existente por código: conteo real de 18.
            _fila(categoria="Cerveza", nombre="Águila lata", presentacion="Lata 330 ml", unidades_paquete=6,
                  precio_venta=3800, precio_paquete=21000, costo=2500, stock_minimo=12, stock_inicial=18,
                  codigo_barras="2000000000017"),
            _fila(stock_inicial=7, codigo_barras="7702049000016"),
        ],
        ahora=AHORA,
        rol="admin",
    )
    assert (res.creados, res.actualizados, res.stock_cambiado) == (1, 2, 1)
    p = s.tabla(schema.PRODUCTOS).set_index("sku")
    assert p.at["LQ-0002", "precio_venta"] == 55000 and p.at["LQ-0002", "costo"] == 40000
    assert p.at["LQ-0002", "nombre"] == "Aguardiente Blanco del Valle"  # el nombre no se reescribe
    assert p.at["LQ-0001", "precio_paquete"] == 21000
    assert p.at["LQ-0003", "codigo_barras"] == "7702049000016"
    assert _stock(s) == {"LQ-0001": 18, "LQ-0002": 5, "LQ-0003": 7}
    movs = s.tabla(schema.MOVIMIENTOS)
    ajuste = movs[(movs["sku"] == "LQ-0001") & (movs["tipo"] == "ajuste")]
    assert ajuste["cantidad"].tolist() == [-12]


def test_carga_quita_el_aviso_de_precios_de_ejemplo(store_con_productos):
    with store_con_productos.transaction("marca") as tx:
        cfg = tx.tabla(schema.CONFIG)
        tx.reemplazar(schema.CONFIG, pd.concat([cfg, pd.DataFrame([{"clave": CLAVE_PRECIOS_EJEMPLO,
                                                                    "valor": "si"}])]))
    assert config.leer(store_con_productos)[CLAVE_PRECIOS_EJEMPLO] == "si"
    cargar_catalogo(store_con_productos, [_fila()], ahora=AHORA, rol="admin")
    assert CLAVE_PRECIOS_EJEMPLO not in config.leer(store_con_productos)


def test_carga_reactiva_producto_inactivo(store_con_productos):
    from core.inventario import editar_producto

    editar_producto(store_con_productos, "LQ-0002", {"activo": 0}, rol="admin")
    cargar_catalogo(store_con_productos, [_fila(categoria="Aguardiente", nombre="Aguardiente Blanco del Valle",
                                                presentacion="Botella 750 ml", precio_venta=52000)], ahora=AHORA,
                    rol="admin")
    assert store_con_productos.tabla(schema.PRODUCTOS).set_index("sku").at["LQ-0002", "activo"] == 1


def test_carga_todo_o_nada(store_con_productos):
    s = store_con_productos
    antes = s.tabla(schema.PRODUCTOS).copy()
    with pytest.raises(InventarioError, match="repetido"):
        cargar_catalogo(s, [_fila(), _fila(nombre="RON VIEJO DE CALDAS")], ahora=AHORA, rol="admin")
    with pytest.raises(InventarioError, match=r"Producto 2 \(Aguardiente.*ya es de «Águila"):
        cargar_catalogo(s, [_fila(), _fila(categoria="Aguardiente", nombre="Aguardiente Blanco del Valle",
                                           presentacion="Botella 750 ml", codigo_barras="2000000000017")],
                        ahora=AHORA, rol="admin")
    with pytest.raises(InventarioError, match="paquete"):
        cargar_catalogo(s, [_fila(categoria="Cerveza", nombre="Águila", presentacion="Lata 330 ml",
                                  unidades_paquete=6, precio_paquete=0)], ahora=AHORA, rol="admin")
    with pytest.raises(InventarioError):
        cargar_catalogo(s, [], ahora=AHORA, rol="admin")
    pd.testing.assert_frame_equal(s.tabla(schema.PRODUCTOS), antes)


def test_plantilla_desde_productos_ida_y_vuelta(store_con_productos):
    s = store_con_productos
    pl = catalogo.plantilla_desde_productos(s.tabla(schema.PRODUCTOS))
    assert list(pl.columns) == catalogo.COLUMNAS_CARGA and len(pl) == 2
    # El stock sale vacío para no tocarlo; un código que no es de la demo se conserva.
    assert pl["codigo_barras"].tolist() == ["2000000000017", ""] and (pl["stock_inicial"] == "").all()
    filas, errores = catalogo.validar_carga(pl)
    assert not errores and all(f["stock_inicial"] is None for f in filas)
    res = cargar_catalogo(s, filas, ahora=AHORA, rol="admin")
    assert (res.creados, res.actualizados, res.stock_cambiado) == (0, 2, 0)
    assert _stock(s) == {"LQ-0001": 30, "LQ-0002": 5}


def test_validar_carga_codigos():
    df = pd.DataFrame([_fila(codigo_barras=7702049000016.0, stock_inicial=""),
                       _fila(nombre="Otro", codigo_barras="7.70205E+12")])
    filas, errores = catalogo.validar_carga(df)
    assert filas[0]["codigo_barras"] == "7702049000016" and filas[0]["stock_inicial"] is None
    assert len(errores) == 1 and "notación científica" in errores[0]


def test_plantilla_quita_codigos_de_la_demo(store_con_productos):
    asignar_codigo(store_con_productos, "LQ-0002", catalogo.ean13_interno(2), rol="admin")
    pl = catalogo.plantilla_desde_productos(store_con_productos.tabla(schema.PRODUCTOS))
    assert pl["codigo_barras"].tolist() == ["2000000000017", ""]


def test_es_codigo_demo():
    assert catalogo.es_codigo_demo(catalogo.ean13_interno(7))
    assert not catalogo.es_codigo_demo("7702049000016")
    assert not catalogo.es_codigo_demo("2000000000010")  # dígito de control errado: no es de la demo
    assert not catalogo.es_codigo_demo("")


# ---------------------------------------------------------- códigos reales
def test_asignar_codigo(store_con_productos):
    s = store_con_productos
    asignar_codigo(s, "LQ-0002", " 7702049000016 ", rol="admin")
    assert s.tabla(schema.PRODUCTOS).set_index("sku").at["LQ-0002", "codigo_barras"] == "7702049000016"
    with pytest.raises(InventarioError, match="ya es de"):
        asignar_codigo(s, "LQ-0001", "7702049000016", rol="admin")
    with pytest.raises(InventarioError, match="Escanee"):
        asignar_codigo(s, "LQ-0001", "  ", rol="admin")


# ------------------------------------------------- empezar con datos reales
def test_empezar_en_limpio_desde_demo_marca_precios_y_quita_codigos():
    s = Store(MemoryBackend())
    demo.cargar_demo(s, ahora=datetime(2026, 12, 7, 20, 0, tzinfo=UTC))
    demo.empezar_en_limpio(s, conservar_productos=True)
    p = s.tabla(schema.PRODUCTOS)
    assert not p.empty and (p["codigo_barras"].fillna("") == "").all()
    assert config.leer(s)[CLAVE_PRECIOS_EJEMPLO] == "si"
    assert s.tabla(schema.MOVIMIENTOS).empty
    demo.empezar_en_limpio(s, conservar_productos=False)
    assert s.tabla(schema.PRODUCTOS).empty and CLAVE_PRECIOS_EJEMPLO not in config.leer(s)


def test_empezar_en_limpio_sin_demo_no_marca(store_con_productos):
    demo.empezar_en_limpio(store_con_productos, conservar_productos=True)
    assert CLAVE_PRECIOS_EJEMPLO not in config.leer(store_con_productos)


# ------------------------------------------------------------- permisos
def test_vendedor_no_carga_ni_asigna_codigos(store_con_productos):
    with pytest.raises(PermisoDenegadoError):
        cargar_catalogo(store_con_productos, [_fila()], ahora=AHORA, rol="vendedor")
    with pytest.raises(PermisoDenegadoError):
        asignar_codigo(store_con_productos, "LQ-0002", "7702049000016", rol="vendedor")
    assert len(store_con_productos.tabla(schema.PRODUCTOS)) == 2


# ------------------------------------------------------ stock en cero
def test_venta_con_stock_en_cero_se_bloquea(store_con_productos):
    s = store_con_productos
    registrar_venta(s, [ItemCarrito("LQ-0002", "unidad", 5)], "Nequi", edad_verificada=True, ahora=AHORA,
                    rol="vendedor")
    with pytest.raises(VentaError, match="stock suficiente"):
        registrar_venta(s, [ItemCarrito("LQ-0002", "unidad", 1)], "Nequi", edad_verificada=True, ahora=AHORA,
                        rol="vendedor")
    assert _stock(s)["LQ-0002"] == 0 and len(s.tabla(schema.VENTAS)) == 1


def test_faltantes():
    from core.ventas import Linea

    campos = Linea.__dataclass_fields__
    base = {c: 0 for c in campos}
    lineas = [Linea(**{**base, "sku": "A", "nombre": "Ron", "unidades": 2, "modo": "unidad"}),
              Linea(**{**base, "sku": "A", "nombre": "Ron", "unidades": 6, "modo": "paquete"}),
              Linea(**{**base, "sku": "B", "nombre": "Pola", "unidades": 1, "modo": "unidad"})]
    assert faltantes(lineas, {"A": 5, "B": 1}) == {"A": ("Ron", 8, 5)}
    assert faltantes(lineas, {"A": -3}) == {"A": ("Ron", 8, 0), "B": ("Pola", 1, 0)}
