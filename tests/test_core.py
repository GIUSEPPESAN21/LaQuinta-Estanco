from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

import pandas as pd
import pytest

from core import analisis, auth, caja, catalogo, config, schema
from core.inventario import (
    InventarioError,
    ProductoNuevo,
    ajustar_stock,
    buscar,
    crear_producto,
    editar_producto,
    pedido_sugerido,
    registrar_entrada,
    stock_por_sku,
    tabla_inventario,
)
from core.storage import ConflictoError, LocalBackend, MemoryBackend, Store, escribir_libro, leer_libro
from core.textos import limpiar
from core.ventas import ItemCarrito, VentaError, anular_venta, enlace_whatsapp, recibo_texto, registrar_venta

from .conftest import AHORA


def _stock(store: Store) -> dict[str, int]:
    return stock_por_sku(store.tabla(schema.MOVIMIENTOS))


# ----------------------------------------------------------------- storage
def test_libro_ida_y_vuelta_conserva_tipos(store_con_productos):
    data = store_con_productos.exportar()
    tablas = leer_libro(data)
    p = tablas[schema.PRODUCTOS]
    assert list(p.columns) == schema.columnas(schema.PRODUCTOS)
    assert p["precio_venta"].dtype == "int64"
    assert p.loc[p["sku"] == "LQ-0001", "codigo_barras"].iloc[0] == "2000000000017"


def test_transaccion_fallida_no_deja_nada(store_con_productos):
    antes = store_con_productos.tabla(schema.PRODUCTOS)
    with pytest.raises(RuntimeError):
        with store_con_productos.transaction("x") as tx:
            tx.agregar(schema.CONFIG, [{"clave": "a", "valor": "b"}])
            raise RuntimeError("falla")
    assert store_con_productos.tabla(schema.CONFIG).empty
    pd.testing.assert_frame_equal(antes, store_con_productos.tabla(schema.PRODUCTOS))


def test_conflicto_no_sobrescribe(tmp_path):
    ruta = tmp_path / "db.xlsx"
    a, b = Store(LocalBackend(ruta)), Store(LocalBackend(ruta))
    a.cargar()
    b.cargar()
    with a.transaction("a") as tx:
        tx.agregar(schema.CONFIG, [{"clave": "x", "valor": "1"}])
    with pytest.raises(ConflictoError):
        with b.transaction("b") as tx:
            tx.agregar(schema.CONFIG, [{"clave": "y", "valor": "2"}])
    # b recargó la versión de a y ahora sí puede guardar
    with b.transaction("b2") as tx:
        tx.agregar(schema.CONFIG, [{"clave": "y", "valor": "2"}])
    assert set(Store(LocalBackend(ruta)).tabla(schema.CONFIG)["clave"]) == {"x", "y"}


def test_memory_backend_cuenta_guardados():
    m = MemoryBackend()
    s = Store(m)
    with s.transaction("t") as tx:
        tx.agregar(schema.CONFIG, [{"clave": "k", "valor": "v"}])
    assert m.guardados == 1 and s.sha == m.sha


def test_escribir_libro_vacio_y_leer_none():
    tablas = leer_libro(None)
    assert set(tablas) == set(schema.SHEET_NAMES)
    assert leer_libro(escribir_libro(tablas))[schema.VENTAS].empty


# -------------------------------------------------------------------- texto
def test_limpiar_evita_formulas():
    assert limpiar("=HYPERLINK(1)") == "'=HYPERLINK(1)"
    assert limpiar("  hola   mundo ") == "hola mundo"
    assert limpiar(None) == ""


# --------------------------------------------------------------- inventario
def test_crear_producto_y_stock_inicial(store_con_productos):
    assert _stock(store_con_productos) == {"LQ-0001": 30, "LQ-0002": 5}


def test_no_permite_duplicados(store_con_productos):
    with pytest.raises(InventarioError, match="código de barras"):
        crear_producto(store_con_productos, ProductoNuevo("Otra", "Cerveza", "x", 1000, 500, codigo_barras="2000000000017"), rol="admin")
    with pytest.raises(InventarioError, match="Ya existe"):
        crear_producto(store_con_productos, ProductoNuevo("águila", "Cerveza", "Lata 330 ml", 1000, 500), rol="admin")
    # misma marca, otra presentación: sí se permite
    crear_producto(store_con_productos, ProductoNuevo("Águila", "Cerveza", "Botella 330 ml", 3000, 2000), rol="admin")


@pytest.mark.parametrize(
    "kwargs, msg",
    [
        ({"nombre": " "}, "obligatorio"),
        ({"precio_venta": 0}, "mayor que cero"),
        ({"precio_venta": 10.5}, "entero"),
        ({"costo": -1}, "negativo"),
        ({"unidades_paquete": 6, "precio_paquete": 0}, "paquete"),
        ({"unidades_paquete": 0}, "1 o más"),
    ],
)
def test_validaciones_producto(store, kwargs, msg):
    base = dict(nombre="Ron", categoria="Ron", presentacion="750", precio_venta=60000, costo=40000)
    base.update(kwargs)
    with pytest.raises(InventarioError, match=msg):
        crear_producto(store, ProductoNuevo(**base), rol="admin")


def test_editar_producto(store_con_productos):
    editar_producto(store_con_productos, "LQ-0002", {"precio_venta": 54000, "nombre": "Blanco del Valle"}, rol="admin")
    p = store_con_productos.tabla(schema.PRODUCTOS).set_index("sku")
    assert p.loc["LQ-0002", "precio_venta"] == 54000
    with pytest.raises(InventarioError):
        editar_producto(store_con_productos, "LQ-0002", {"stock": 3}, rol="admin")
    with pytest.raises(InventarioError, match="ya es de"):
        editar_producto(store_con_productos, "LQ-0002", {"codigo_barras": "2000000000017"}, rol="admin")
    with pytest.raises(InventarioError, match="No existe"):
        editar_producto(store_con_productos, "LQ-9999", {"precio_venta": 1}, rol="admin")
    with pytest.raises(InventarioError, match="vacío"):
        editar_producto(store_con_productos, "LQ-0002", {"nombre": ""}, rol="admin")
    with pytest.raises(InventarioError, match="mayor que cero"):
        editar_producto(store_con_productos, "LQ-0002", {"precio_venta": 0}, rol="admin")


def test_entrada_actualiza_costo_promedio(store_con_productos):
    # 5 a $38.500 + 5 a $41.500 = promedio $40.000
    registrar_entrada(store_con_productos, "LQ-0002", 5, 41500, "Proveedor", ahora=AHORA, rol="admin")
    p = store_con_productos.tabla(schema.PRODUCTOS).set_index("sku")
    assert p.loc["LQ-0002", "costo"] == 40000
    assert _stock(store_con_productos)["LQ-0002"] == 10
    with pytest.raises(InventarioError):
        registrar_entrada(store_con_productos, "LQ-0002", 0, 1000, rol="admin")


def test_ajuste_de_stock(store_con_productos):
    dif = ajustar_stock(store_con_productos, "LQ-0002", 4, "Botella rota", ahora=AHORA, rol="admin")
    assert dif == -1 and _stock(store_con_productos)["LQ-0002"] == 4
    with pytest.raises(InventarioError, match="motivo"):
        ajustar_stock(store_con_productos, "LQ-0002", 3, " ", rol="admin")
    with pytest.raises(InventarioError, match="igual"):
        ajustar_stock(store_con_productos, "LQ-0002", 4, "conteo", rol="admin")
    with pytest.raises(InventarioError, match="negativo"):
        ajustar_stock(store_con_productos, "LQ-0002", -1, "conteo", rol="admin")


def test_buscar(store_con_productos):
    p = store_con_productos.tabla(schema.PRODUCTOS)
    assert list(buscar(p, "2000000000017")["sku"]) == ["LQ-0001"]
    assert list(buscar(p, "aguila lata")["sku"]) == ["LQ-0001"]
    assert list(buscar(p, "blanco valle")["sku"]) == ["LQ-0002"]
    assert buscar(p, "").empty and buscar(p, "tequila").empty


# ------------------------------------------------------------------- ventas
def test_venta_por_unidad_y_paquete(store_con_productos):
    v = registrar_venta(
        store_con_productos,
        [ItemCarrito("LQ-0001", "paquete", 2), ItemCarrito("LQ-0001", "unidad", 3), ItemCarrito("LQ-0002", "unidad", 1)],
        "Efectivo",
        recibido=150000,
        edad_verificada=True,
        ahora=AHORA, rol="admin"
    )
    # 2 × $20.000 + 3 × $3.500 + $52.000 = $102.500
    assert v["total"] == 102500 and v["cambio"] == 47500
    assert v["fecha_local"] == "2026-12-05" and v["hora_local"] == "21:00"
    assert _stock(store_con_productos) == {"LQ-0001": 30 - 15, "LQ-0002": 4}
    assert v["costo_total"] == 15 * 2400 + 38500


def test_venta_no_sobrevende(store_con_productos):
    with pytest.raises(VentaError, match="stock suficiente"):
        registrar_venta(store_con_productos, [ItemCarrito("LQ-0002", "unidad", 6)], "Nequi", edad_verificada=True, rol="admin")
    with pytest.raises(VentaError, match="stock suficiente"):
        registrar_venta(
            store_con_productos,
            [ItemCarrito("LQ-0001", "paquete", 5), ItemCarrito("LQ-0001", "unidad", 1)],
            "Nequi",
            edad_verificada=True, rol="admin"
        )
    assert store_con_productos.tabla(schema.VENTAS).empty


@pytest.mark.parametrize(
    "kwargs, msg",
    [
        ({"items": []}, "vacío"),
        ({"medio_pago": "Bitcoin"}, "Medio de pago"),
        ({"edad_verificada": False}, "mayoría de edad"),
        ({"descuento": 999999}, "descuento"),
        ({"descuento": -1}, "descuento"),
        ({"medio_pago": "Efectivo", "recibido": 100}, "menor que el total"),
        ({"items": [ItemCarrito("LQ-0002", "paquete", 1)]}, "no se vende por paquete"),
        ({"items": [ItemCarrito("LQ-0002", "unidad", 0)]}, "mayor que cero"),
        ({"items": [ItemCarrito("LQ-0404", "unidad", 1)]}, "ya no existe"),
    ],
)
def test_validaciones_venta(store_con_productos, kwargs, msg):
    base = dict(items=[ItemCarrito("LQ-0002", "unidad", 1)], medio_pago="Nequi", edad_verificada=True)
    base.update(kwargs)
    items = base.pop("items")
    medio = base.pop("medio_pago")
    with pytest.raises(VentaError, match=msg):
        registrar_venta(store_con_productos, items, medio, **base, rol="admin")


def test_medio_digital_no_da_cambio(store_con_productos):
    v = registrar_venta(store_con_productos, [ItemCarrito("LQ-0002", "unidad", 1)], "Nequi",
                        recibido=999999, edad_verificada=True, descuento=2000, rol="admin")
    assert (v["total"], v["recibido"], v["cambio"]) == (50000, 50000, 0)


def test_anular_devuelve_stock(store_con_productos):
    v = registrar_venta(store_con_productos, [ItemCarrito("LQ-0001", "paquete", 1)], "Nequi", edad_verificada=True, rol="admin")
    anular_venta(store_con_productos, v["id"], "Cliente se arrepintió", ahora=AHORA, rol="admin")
    assert _stock(store_con_productos)["LQ-0001"] == 30
    ventas = store_con_productos.tabla(schema.VENTAS)
    assert ventas.iloc[0]["estado"] == "anulada"
    with pytest.raises(VentaError, match="ya estaba"):
        anular_venta(store_con_productos, v["id"], "otra vez", rol="admin")
    with pytest.raises(VentaError, match="motivo"):
        anular_venta(store_con_productos, v["id"], "", rol="admin")
    with pytest.raises(VentaError, match="No existe"):
        anular_venta(store_con_productos, 77, "x", rol="admin")


def test_recibo_y_whatsapp(store_con_productos):
    v = registrar_venta(store_con_productos, [ItemCarrito("LQ-0001", "paquete", 1)], "Efectivo",
                        recibido=50000, edad_verificada=True, descuento=1000, ahora=AHORA, rol="admin")
    items = store_con_productos.tabla(schema.VENTA_ITEMS)
    txt = recibo_texto(v, items, config.leer(store_con_productos))
    assert "TOTAL: $ 19.000" in txt and "Cambio: $ 31.000" in txt and "no es factura electrónica" in txt
    assert "Águila · Lata 330 ml" in txt and "Descuento" in txt
    assert enlace_whatsapp("hola mundo", "315 000 0000").startswith("https://wa.me/573150000000?text=hola%20mundo")


# --------------------------------------------------------------------- caja
def test_cierre_de_caja(store_con_productos):
    registrar_venta(store_con_productos, [ItemCarrito("LQ-0002", "unidad", 1)], "Efectivo",
                    edad_verificada=True, ahora=AHORA, rol="admin")
    registrar_venta(store_con_productos, [ItemCarrito("LQ-0001", "unidad", 2)], "Nequi",
                    edad_verificada=True, ahora=AHORA, rol="admin")
    r = caja.resumen_dia(store_con_productos.tabla(schema.VENTAS), date(2026, 12, 5))
    assert (r.num_ventas, r.total, r.efectivo, r.otros_medios) == (2, 59000, 52000, 7000)
    fila = caja.cerrar_caja(store_con_productos, date(2026, 12, 5), 100000, 151000, ahora=AHORA, rol="admin")
    # esperado = $100.000 + $52.000 = $152.000; contado $151.000 → faltan $1.000
    assert fila["efectivo_esperado"] == 152000 and fila["diferencia"] == -1000
    with pytest.raises(caja.CajaError, match="ya se cerró"):
        caja.cerrar_caja(store_con_productos, date(2026, 12, 5), 0, 0, rol="admin")
    with pytest.raises(caja.CajaError):
        caja.cerrar_caja(store_con_productos, date(2026, 12, 6), -5, 0, rol="admin")


# ----------------------------------------------------------------- análisis
def test_kpis_y_resumen(store_con_productos):
    registrar_venta(store_con_productos, [ItemCarrito("LQ-0002", "unidad", 2)], "Efectivo",
                    edad_verificada=True, ahora=AHORA, rol="admin")
    v, i = analisis.filtrar(store_con_productos.tabla(schema.VENTAS), store_con_productos.tabla(schema.VENTA_ITEMS),
                            date(2026, 12, 1), date(2026, 12, 7))
    k = analisis.kpis(v, i)
    assert (k.ventas, k.num_ventas, k.ticket_promedio, k.utilidad_bruta) == (104000, 1, 104000, 104000 - 77000)
    assert k.margen == "26.0%"
    top = analisis.top_productos(i)
    horas = analisis.por_hora(v)
    cats = analisis.por_categoria(i, store_con_productos.tabla(schema.PRODUCTOS))
    assert cats.iloc[0]["categoria"] == "Aguardiente" and int(horas.iloc[0]["hora"]) == 21
    pedido = pedido_sugerido(store_con_productos.tabla(schema.PRODUCTOS), store_con_productos.tabla(schema.MOVIMIENTOS),
                             ahora=AHORA)
    texto = analisis.resumen_local(k, top, horas, pedido, date(2026, 12, 1), date(2026, 12, 7))
    assert "$ 104.000" in texto and "21:00" in texto
    datos = analisis.datos_para_ia(k, top, horas, cats, pedido)
    assert "ventas_total_cop=104000" in datos
    assert "no hay ventas" in analisis.resumen_local(analisis.kpis(v.head(0), i.head(0)), top.head(0), horas.head(0),
                                                     pedido, date(2026, 1, 1), date(2026, 1, 2))
    assert analisis.por_hora(v.head(0)).empty and analisis.top_productos(i.head(0)).empty
    assert analisis.por_categoria(i.head(0), store_con_productos.tabla(schema.PRODUCTOS)).empty
    assert len(analisis.por_dia(v)) == 1 and len(analisis.por_medio(v)) == 1


def test_pedido_sugerido(store_con_productos):
    registrar_venta(store_con_productos, [ItemCarrito("LQ-0002", "unidad", 3)], "Nequi",
                    edad_verificada=True, ahora=AHORA, rol="admin")
    pedido = pedido_sugerido(store_con_productos.tabla(schema.PRODUCTOS),
                             store_con_productos.tabla(schema.MOVIMIENTOS), ahora=AHORA)
    fila = pedido.set_index("sku").loc["LQ-0002"]
    # stock 2, mínimo 4, venta diaria 3/14 → objetivo 4 + ceil(1.5) = 6 → pedir 4
    assert (fila["stock"], fila["pedir_unidades"]) == (2, 4)
    assert "LQ-0001" not in set(pedido["sku"])


def test_tabla_inventario_estados(store_con_productos):
    ajustar_stock(store_con_productos, "LQ-0002", 0, "conteo", rol="admin")
    inv = tabla_inventario(store_con_productos.tabla(schema.PRODUCTOS), store_con_productos.tabla(schema.MOVIMIENTOS))
    estados = dict(zip(inv["sku"], inv["estado"], strict=True))
    assert estados == {"LQ-0001": "OK", "LQ-0002": "Agotado"}
    assert inv.set_index("sku").loc["LQ-0001", "valor_costo"] == 30 * 2400


# ------------------------------------------------------------- config/auth
def test_config(store):
    assert config.leer(store)["negocio.nombre"] == "Estanco La Quinta"
    config.guardar(store, {"negocio.whatsapp": "573000000000", "negocio.nombre": "=La Quinta"}, rol="admin")
    cfg = config.leer(store)
    assert cfg["negocio.whatsapp"] == "573000000000" and cfg["negocio.nombre"] == "'=La Quinta"
    with pytest.raises(ValueError):
        config.guardar(store, {"otra.cosa": "x"}, rol="admin")


def test_auth():
    assert auth.clave_valida("quinta2026", "quinta2026")
    assert not auth.clave_valida("x", "quinta2026") and not auth.clave_valida("", "")
    h = "sha256:" + __import__("hashlib").sha256(b"secreta").hexdigest()
    assert auth.clave_valida("secreta", h) and not auth.clave_valida("otra", h)
    assert auth.bloqueado(5) and not auth.bloqueado(4)


# ----------------------------------------------------------------- catálogo
def test_catalogo_base_y_ean():
    cat = catalogo.leer_catalogo_base()
    assert len(cat) >= 70 and set(cat["categoria"]) <= set(schema.CATEGORIAS)
    assert not cat.duplicated(["nombre", "presentacion"]).any()
    assert catalogo.ean13_interno(1) == "2000000000015"
    assert catalogo.costo_estimado(52000, 26) == 38500


def test_plantilla_y_validar_carga():
    pl = catalogo.plantilla_carga()
    assert list(pl.columns) == catalogo.COLUMNAS_CARGA
    pl.loc[0, ["precio_venta", "costo", "stock_inicial"]] = [52000, 38000, 10]
    pl.loc[1, "precio_venta"] = 0
    filas, errores = catalogo.validar_carga(pl.head(3))
    assert len(filas) == 1 and filas[0]["precio_venta"] == 52000
    assert len(errores) == 2
    assert catalogo.validar_carga(pd.DataFrame({"x": [1]}))[1]


# --------------------------------------------------------------------- demo
def test_demo_consistente():
    from core import demo

    ahora = datetime(2026, 12, 7, 20, 0, tzinfo=UTC)
    s = Store(MemoryBackend())
    demo.cargar_demo(s, ahora=ahora)
    movs = s.tabla(schema.MOVIMIENTOS)
    assert min(stock_por_sku(movs).values()) >= 0
    ventas, items = s.tabla(schema.VENTAS), s.tabla(schema.VENTA_ITEMS)
    assert len(ventas) > 400
    assert (items.groupby("venta_id")["total_linea"].sum() == ventas.set_index("id")["subtotal"]).all()
    assert (ventas["total"] == ventas["subtotal"] - ventas["descuento"]).all()
    assert ventas["fecha_utc"].max() <= ahora.isoformat()
    vendidas = -movs[movs["tipo"] == "venta"]["cantidad"].sum()
    assert vendidas == items["unidades"].sum()
    assert config.leer(s)["demo.activo"] == "si"
    # cada venta queda con el mismo número de unidades en movimientos
    assert (ventas["fecha_local"] <= (ahora - timedelta(hours=5)).date().isoformat()).all()
    demo.empezar_en_limpio(s)
    assert s.tabla(schema.VENTAS).empty and not s.tabla(schema.PRODUCTOS).empty
    assert "demo.activo" not in config.leer(s)


def test_carga_masiva_todo_o_nada(store):
    from core.inventario import crear_productos_lote

    filas, _ = catalogo.validar_carga(
        pd.DataFrame(
            [
                {"categoria": "Ron", "nombre": "Ron Viejo de Caldas", "presentacion": "750 ml", "unidades_paquete": 1,
                 "precio_venta": 62000, "precio_paquete": 0, "costo": 45000, "stock_minimo": 6, "stock_inicial": 12,
                 "codigo_barras": ""},
                {"categoria": "Cerveza", "nombre": "Poker", "presentacion": "Lata", "unidades_paquete": 6,
                 "precio_venta": 3500, "precio_paquete": 20000, "costo": 2400, "stock_minimo": 24,
                 "stock_inicial": 48, "codigo_barras": "7700000000000.0"},
            ]
        )
    )
    nuevos = [ProductoNuevo(**f) for f in filas]
    assert crear_productos_lote(store, nuevos, rol="admin") == ["LQ-0001", "LQ-0002"]
    assert store.tabla(schema.PRODUCTOS).iloc[1]["codigo_barras"] == "7700000000000"
    assert _stock(store) == {"LQ-0001": 12, "LQ-0002": 48}
    with pytest.raises(InventarioError, match="Producto 2"):
        crear_productos_lote(store, [ProductoNuevo("Nuevo", "Ron", "x", 1000, 1), nuevos[0]], rol="admin")
    assert len(store.tabla(schema.PRODUCTOS)) == 2
    with pytest.raises(InventarioError):
        crear_productos_lote(store, [], rol="admin")
