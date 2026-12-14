"""Centro de inventario: salud, kardex, toma de inventario, precios por categoría y pedido."""
from datetime import date, timedelta

import pandas as pd
import pytest

from core import centro, schema
from core.inventario import InventarioError, ProductoNuevo, crear_producto, registrar_entrada, tabla_inventario
from core.ventas import ItemCarrito, registrar_venta
from tests.conftest import AHORA

HOY = date(2026, 12, 5)  # fecha local de AHORA en Bogotá


def _movs(filas):
    cols = ["id", "fecha_utc", "fecha_local", "sku", "tipo", "cantidad", "costo_unitario", "referencia", "nota"]
    return pd.DataFrame([dict(zip(cols, f, strict=True)) for f in filas], columns=cols)


def _prods(filas):
    base = {"codigo_barras": "", "presentacion": "", "stock_minimo": 0, "unidades_paquete": 1, "precio_paquete": 0,
            "activo": 1, "creado_utc": ""}
    return pd.DataFrame([{**base, **f} for f in filas])


# ------------------------------------------------------------------ salud
def test_venta_diaria_resta_anulaciones_y_respeta_ventana():
    m = _movs([
        (1, "t", "2026-12-05", "A", "venta", -6, 100, "", ""),
        (2, "t", "2026-12-04", "A", "anulacion", 1, 100, "", ""),
        (3, "t", "2026-10-01", "A", "venta", -50, 100, "", ""),  # fuera de la ventana
        (4, "t", "2026-12-05", "B", "entrada", 10, 100, "", ""),
    ])
    vd = centro.venta_diaria(m, HOY, dias=5)
    assert vd == {"A": 1.0}
    assert centro.venta_diaria(m.head(0), HOY) == {}
    assert centro.venta_diaria(m, HOY, dias=0) == {}


def test_salud_cobertura_fecha_y_alertas():
    p = _prods([
        {"sku": "A", "nombre": "Agua", "categoria": "X", "precio_venta": 1000, "costo": 600},       # se agota pronto
        {"sku": "B", "nombre": "Bon", "categoria": "X", "precio_venta": 1000, "costo": 600},        # sobrestock
        {"sku": "C", "nombre": "Cola", "categoria": "Y", "precio_venta": 1000, "costo": 950},       # margen bajo
        {"sku": "D", "nombre": "Dulce", "categoria": "Y", "precio_venta": 1000, "costo": 1200},     # a pérdida
        {"sku": "E", "nombre": "Empanada", "categoria": "Y", "precio_venta": 1000, "costo": 500},   # agotado
        {"sku": "F", "nombre": "Fósforos", "categoria": "Y", "precio_venta": 1000, "costo": 500},   # sin ventas
        {"sku": "G", "nombre": "Galleta", "categoria": "Y", "precio_venta": 1000, "costo": 500},    # ok
        {"sku": "Z", "nombre": "Viejo", "categoria": "Y", "precio_venta": 1000, "costo": 500, "activo": 0},
    ])
    m = _movs([
        (1, "t", "2026-11-01", "A", "inicial", 40, 600, "", ""),
        (2, "t", "2026-12-01", "A", "venta", -30, 600, "", ""),   # 30 und en 30 días: 1 und/día, quedan 10
        (3, "t", "2026-11-01", "B", "inicial", 500, 600, "", ""),
        (4, "t", "2026-12-01", "B", "venta", -3, 600, "", ""),
        (5, "t", "2026-11-01", "C", "inicial", 10, 950, "", ""),
        (6, "t", "2026-12-01", "C", "venta", -3, 950, "", ""),
        (7, "t", "2026-11-01", "D", "inicial", 10, 1200, "", ""),
        (8, "t", "2026-12-01", "D", "venta", -3, 1200, "", ""),
        (9, "t", "2026-11-01", "F", "inicial", 5, 500, "", ""),
        (10, "t", "2026-11-01", "G", "inicial", 30, 500, "", ""),
        (11, "t", "2026-12-01", "G", "venta", -15, 500, "", ""),
    ])
    s = centro.salud_inventario(p, m, HOY, dias_historia=30).set_index("sku")
    assert "Z" not in s.index
    assert s.loc["A", "venta_diaria"] == 1.0
    assert s.loc["A", "dias_cobertura"] == 10 and s.loc["A", "alerta"] == "OK"
    assert s.loc["A", "se_agota"] == (HOY + timedelta(days=10)).isoformat()
    assert s.loc["B", "alerta"] == "Sobrestock"
    assert s.loc["C", "alerta"] == "Margen bajo"
    assert s.loc["D", "alerta"] == "Vende a pérdida"
    assert s.loc["E", "alerta"] == "Agotado" and s.loc["E", "dias_cobertura"] == 0
    assert s.loc["F", "alerta"] == "Sin ventas" and pd.isna(s.loc["F", "dias_cobertura"]) and s.loc["F", "se_agota"] == ""
    assert s.loc["G", "alerta"] == "OK"
    assert s.loc["A", "valor_costo"] == 6000 and s.loc["A", "valor_venta"] == 10000
    # Las alertas graves van primero.
    orden = centro.salud_inventario(p, m, HOY)["alerta"].tolist()
    assert orden[0] == "Agotado" and orden[-1] == "OK"

    r = centro.resumen_salud(centro.salud_inventario(p, m, HOY))
    assert r.productos == 7 and r.agotados == 1 and r.sobrestock == 1 and r.margen_bajo == 2
    assert r.valor_costo == sum(int(v) for v in s["valor_costo"])
    assert r.utilidad_potencial == r.valor_venta - r.valor_costo
    assert r.valor_sobrestock == 497 * 600
    assert isinstance(r.valor_costo, int) and 0 <= r.puntaje <= 100


def test_se_agota_pronto_con_poca_cobertura():
    p = _prods([{"sku": "A", "nombre": "Agua", "categoria": "X", "precio_venta": 1000, "costo": 600}])
    m = _movs([(1, "t", "2026-11-01", "A", "inicial", 33, 600, "", ""),
               (2, "t", "2026-12-01", "A", "venta", -30, 600, "", "")])
    s = centro.salud_inventario(p, m, HOY)
    assert s.loc[0, "dias_cobertura"] == 3 and s.loc[0, "alerta"] == "Se agota pronto"


def test_salud_vacia_y_resumen_vacio():
    p = _prods([{"sku": "A", "nombre": "Agua", "categoria": "X", "precio_venta": 1000, "costo": 600}]).head(0)
    s = centro.salud_inventario(p, _movs([]), HOY)
    assert s.empty
    r = centro.resumen_salud(s)
    assert r.productos == 0 and r.puntaje == 0 and r.cobertura_mediana is None


# ------------------------------------------------------------------ kardex
def test_kardex_saldo_corrido(store_con_productos):
    s = store_con_productos
    registrar_entrada(s, "LQ-0001", 12, 2500, "Factura 77", ahora=AHORA + timedelta(minutes=1), rol="admin")
    registrar_venta(s, [ItemCarrito("LQ-0001", "paquete", 1)], "Efectivo", recibido=20000, edad_verificada=True,
                    ahora=AHORA + timedelta(minutes=2), rol="admin")
    k = centro.kardex(s.tabla(schema.MOVIMIENTOS), "LQ-0001")
    assert k["movimiento"].tolist() == ["Stock inicial", "Entrada de mercancía", "Venta"]
    assert k["entrada"].tolist() == [30, 12, 0]
    assert k["salida"].tolist() == [0, 0, 6]
    assert k["saldo"].tolist() == [30, 42, 36]
    assert int(k["saldo"].iloc[-1]) == int(tabla_inventario(s.tabla(schema.PRODUCTOS),
                                                            s.tabla(schema.MOVIMIENTOS)).set_index("sku").loc["LQ-0001",
                                                                                                             "stock"])
    assert k["valor"].iloc[1] == 12 * 2500
    assert centro.kardex(s.tabla(schema.MOVIMIENTOS), "NO-EXISTE").empty


# ------------------------------------------------------------------ toma de inventario
def test_toma_de_inventario_en_una_transaccion(store_con_productos):
    s = store_con_productos
    inv = tabla_inventario(s.tabla(schema.PRODUCTOS), s.tabla(schema.MOVIMIENTOS))
    plan = centro.planear_conteo(inv, {"LQ-0001": 28, "LQ-0002": 5})
    assert plan["sku"].tolist() == ["LQ-0001"]  # LQ-0002 cuadra: no aparece
    assert plan.loc[0, "diferencia"] == -2 and plan.loc[0, "valor_diferencia"] == -2 * 2400
    n = centro.aplicar_conteo(s, {"LQ-0001": 28, "LQ-0002": 7}, "Conteo de fin de mes", ahora=AHORA, rol="admin")
    assert n == 2
    movs = s.tabla(schema.MOVIMIENTOS)
    ajustes = movs[movs["tipo"] == "ajuste"]
    assert len(ajustes) == 2 and set(ajustes["referencia"]) == {"TOMA"}
    stock = tabla_inventario(s.tabla(schema.PRODUCTOS), movs).set_index("sku")["stock"]
    assert stock["LQ-0001"] == 28 and stock["LQ-0002"] == 7


def test_toma_de_inventario_rechaza_y_no_deja_nada_a_medias(store_con_productos):
    s = store_con_productos
    antes = len(s.tabla(schema.MOVIMIENTOS))
    with pytest.raises(InventarioError, match="motivo"):
        centro.aplicar_conteo(s, {"LQ-0001": 1}, "  ", rol="admin")
    with pytest.raises(InventarioError, match="No hay productos"):
        centro.aplicar_conteo(s, {}, "Conteo", rol="admin")
    with pytest.raises(InventarioError, match="No existe"):
        centro.aplicar_conteo(s, {"LQ-0001": 1, "XX-9": 3}, "Conteo", rol="admin")
    with pytest.raises(InventarioError, match="entero"):
        centro.aplicar_conteo(s, {"LQ-0001": -1}, "Conteo", rol="admin")
    with pytest.raises(InventarioError, match="igual al sistema"):
        centro.aplicar_conteo(s, {"LQ-0001": 30, "LQ-0002": 5}, "Conteo", rol="admin")
    assert len(s.tabla(schema.MOVIMIENTOS)) == antes


# ------------------------------------------------------------------ precios
def test_planear_precios_redondeo_y_margen(store_con_productos):
    prods = store_con_productos.tabla(schema.PRODUCTOS)
    plan = centro.planear_precios(prods, ["Cerveza"], "7", redondeo=100)
    assert plan["sku"].tolist() == ["LQ-0001"]
    r = plan.iloc[0]
    assert r["precio_actual"] == 3500 and r["precio_nuevo"] == 3700  # 3745 -> 3700
    assert r["paquete_actual"] == 20000 and r["paquete_nuevo"] == 21400
    assert r["margen_actual"] == 31 and r["margen_nuevo"] == 35
    sin_paq = centro.planear_precios(prods, None, "-3,5", redondeo=50, incluir_paquete=False)
    assert len(sin_paq) == 2
    assert sin_paq.set_index("sku").loc["LQ-0001", "paquete_nuevo"] == 20000
    assert sin_paq.set_index("sku").loc["LQ-0002", "precio_nuevo"] == 50200  # 50180 -> 50200
    assert centro.planear_precios(prods, None, 0, redondeo=1)["precio_nuevo"].tolist() == [3500, 52000]
    for malo in ("abc", "-95", "400", "nan"):
        with pytest.raises(InventarioError):
            centro.planear_precios(prods, None, malo)
    with pytest.raises(InventarioError, match="redondeo"):
        centro.planear_precios(prods, None, 5, redondeo=30)


def test_aplicar_precios_una_transaccion(store_con_productos):
    s = store_con_productos
    plan = centro.planear_precios(s.tabla(schema.PRODUCTOS), None, 10, redondeo=500)
    assert centro.aplicar_precios(s, plan, rol="admin") == 2
    p = s.tabla(schema.PRODUCTOS).set_index("sku")
    assert p.loc["LQ-0001", "precio_venta"] == 4000 and p.loc["LQ-0001", "precio_paquete"] == 22000
    assert p.loc["LQ-0002", "precio_venta"] == 57000
    # La misma vista previa ya no aplica: los precios cambiaron.
    with pytest.raises(InventarioError, match="cambió"):
        centro.aplicar_precios(s, plan, rol="admin")
    with pytest.raises(InventarioError, match="iguales"):
        centro.aplicar_precios(s, centro.planear_precios(s.tabla(schema.PRODUCTOS), None, 0, redondeo=1), rol="admin")


def test_aplicar_precios_producto_inexistente(store_con_productos):
    s = store_con_productos
    plan = centro.planear_precios(s.tabla(schema.PRODUCTOS), None, 10)
    plan.loc[0, "sku"] = "XX-1"
    antes = s.tabla(schema.PRODUCTOS).copy()
    with pytest.raises(InventarioError, match="No existe"):
        centro.aplicar_precios(s, plan, rol="admin")
    pd.testing.assert_frame_equal(s.tabla(schema.PRODUCTOS), antes)


# ------------------------------------------------------------------ pedido
def test_texto_pedido():
    ped = pd.DataFrame([
        {"nombre": "Águila · Lata 330 ml", "pedir_unidades": 10, "pedir_paquetes": 2, "costo_estimado": 24000},
        {"nombre": "Ron · Botella", "pedir_unidades": 3, "pedir_paquetes": 0, "costo_estimado": 90000},
    ])
    t = centro.texto_pedido(ped, "Estanco La Quinta", HOY, proveedor="Distribuidora")
    assert t.startswith("Hola Distribuidora,")
    assert "05/12/2026" in t and "• 10 und. de Águila · Lata 330 ml (2 paq.)" in t and "• 3 und. de Ron · Botella" in t
    assert "$ 114.000" in t
    assert centro.texto_pedido(ped, "", HOY).startswith("Hola,\neste es el pedido de mi negocio")


def test_crear_producto_para_cobertura_de_datos_reales(store):
    """La salud se calcula sobre la base real del programa, no solo sobre tablas de prueba."""
    crear_producto(store, ProductoNuevo("Hielo", "Hielo", "Bolsa 2 kg", 3000, 1500, stock_inicial=4), ahora=AHORA, rol="admin")
    s = centro.salud_inventario(store.tabla(schema.PRODUCTOS), store.tabla(schema.MOVIMIENTOS), HOY)
    assert s.loc[0, "alerta"] == "Sin ventas" and s.loc[0, "valor_costo"] == 6000


def test_vendedor_no_hace_toma_ni_cambia_precios(store_con_productos):
    from core.permisos import PermisoDenegadoError

    s = store_con_productos
    with pytest.raises(PermisoDenegadoError):
        centro.aplicar_conteo(s, {"LQ-0001": 1}, "Conteo", rol="vendedor")
    plan = centro.planear_precios(s.tabla(schema.PRODUCTOS), None, 10)
    with pytest.raises(PermisoDenegadoError):
        centro.aplicar_precios(s, plan, rol="vendedor")
