"""Datos de demostración: catálogo base con stock y 30 días de ventas simuladas.

Todo lo que genera este módulo es FICTICIO (precios de ejemplo, ventas
simuladas). Sirve para mostrar el programa funcionando al cliente; antes
de empezar a operar se borra con «Empezar con datos reales».
"""
from __future__ import annotations

import random
from datetime import datetime, timedelta

import pandas as pd

from core import schema
from core.catalogo import costo_estimado, ean13_interno, es_codigo_demo, leer_catalogo_base
from core.inventario import CLAVE_PRECIOS_EJEMPLO, etiqueta
from core.storage import Store, tablas_vacias
from core.timeutil import BOGOTA, UTC, local_date, now_utc, to_iso_utc

# Peso relativo de cada categoría en las ventas de un estanco.
_PESO_CATEGORIA = {
    "Cerveza": 30,
    "Aguardiente": 18,
    "Gaseosa y agua": 12,
    "Hielo": 8,
    "Ron": 7,
    "Energizante": 5,
    "Cigarrillos": 5,
    "Pasabocas": 5,
    "Whisky": 2.5,
    "Otros": 3,
    "Vino": 1.5,
    "Vodka": 1,
    "Tequila": 0.5,
}
# Ventas por hora (10 a. m. a 11 p. m.): el pico es de 6 a 10 p. m.
_PESO_HORA = {10: 1, 11: 1, 12: 2, 13: 2, 14: 2, 15: 2, 16: 3, 17: 4, 18: 6, 19: 8, 20: 9, 21: 8, 22: 6, 23: 3}
# Lunes=0 ... domingo=6: viernes y sábado son los días fuertes.
_VENTAS_DIA = {0: 14, 1: 14, 2: 16, 3: 20, 4: 38, 5: 45, 6: 24}
_MEDIOS = [("Efectivo", 55), ("Nequi", 22), ("Daviplata", 6), ("Transferencia", 7), ("Datáfono", 10)]


def construir(ahora: datetime | None = None, dias: int = 30, semilla: int = 7) -> dict[str, pd.DataFrame]:
    ahora = ahora or now_utc()
    rnd = random.Random(semilla)
    cat = leer_catalogo_base()
    hoy = local_date(ahora)
    inicio_local = datetime(hoy.year, hoy.month, hoy.day, 9, 0, tzinfo=BOGOTA) - timedelta(days=dias)
    creado = to_iso_utc(inicio_local.astimezone(UTC))

    productos, movs, ventas, items = [], [], [], []
    stock: dict[str, int] = {}
    info: dict[str, dict] = {}
    for k, r in enumerate(cat.to_dict("records"), start=1):
        sku = f"LQ-{k:04d}"
        precio = int(r["precio_ejemplo"])
        upp = int(r["unidades_paquete"])
        prod = {
            "sku": sku,
            "codigo_barras": ean13_interno(k),
            "nombre": r["nombre"],
            "categoria": r["categoria"],
            "presentacion": r["presentacion"],
            "precio_venta": precio,
            "costo": costo_estimado(precio, 30 if r["categoria"] == "Cerveza" else 26),
            "stock_minimo": int(r["stock_minimo"]),
            "unidades_paquete": upp,
            "precio_paquete": int(r["precio_paquete_ejemplo"]),
            "activo": 1,
            "creado_utc": creado,
        }
        productos.append(prod)
        info[sku] = prod
        inicial = int(r["stock_minimo"]) * rnd.choice([3, 4, 5]) + rnd.randint(0, 6)
        stock[sku] = inicial
        movs.append(_mov(len(movs) + 1, inicio_local, sku, "inicial", inicial, prod["costo"], "", "Stock inicial (demo)"))

    por_cat: dict[str, list[str]] = {}
    for sku, p in info.items():
        por_cat.setdefault(p["categoria"], []).append(sku)
    cats = list(por_cat)
    pesos_cat = [_PESO_CATEGORIA.get(c, 1) for c in cats]
    horas = list(_PESO_HORA)
    pesos_h = list(_PESO_HORA.values())

    venta_id = 0
    for d in range(dias, -1, -1):
        dia = inicio_local + timedelta(days=dias - d)
        if d == 0:
            limite_hora = ahora.astimezone(BOGOTA).hour
        else:
            limite_hora = 24
        # Reposición los lunes y jueves: lo que esté bajo el mínimo se repone.
        if dia.weekday() in (0, 3) and d > 0:
            t = dia.replace(hour=9, minute=30)
            for sku, p in info.items():
                if stock[sku] <= p["stock_minimo"] * 2:
                    cant = p["stock_minimo"] * 3
                    stock[sku] += cant
                    movs.append(_mov(len(movs) + 1, t, sku, "entrada", cant, p["costo"], "", "Pedido al proveedor (demo)"))
        n = int(_VENTAS_DIA[dia.weekday()] * rnd.uniform(0.8, 1.2))
        momentos = sorted(
            dia.replace(hour=rnd.choices(horas, pesos_h)[0], minute=rnd.randint(0, 59), second=rnd.randint(0, 59))
            for _ in range(n)
        )
        for t in momentos:
            if t.hour >= limite_hora or t.astimezone(UTC) > ahora:
                continue
            lineas = []
            usados: set[str] = set()
            for _ in range(rnd.choices([1, 2, 3, 4], [40, 35, 18, 7])[0]):
                opciones = por_cat[rnd.choices(cats, pesos_cat)[0]]
                # Rotación: los productos con stock mínimo alto son los que más salen.
                sku = rnd.choices(opciones, [info[s]["stock_minimo"] for s in opciones])[0]
                if sku in usados:
                    continue
                p = info[sku]
                if p["unidades_paquete"] > 1 and rnd.random() < 0.35:
                    modo, cant = "paquete", 1
                    unidades, precio = p["unidades_paquete"], p["precio_paquete"]
                else:
                    modo = "unidad"
                    cant = rnd.choice([1, 1, 1, 2, 2, 3, 6]) if p["categoria"] == "Cerveza" else rnd.choice([1, 1, 1, 2])
                    unidades, precio = cant, p["precio_venta"]
                if unidades > stock[sku]:
                    continue
                stock[sku] -= unidades
                usados.add(sku)
                lineas.append((sku, modo, cant, unidades, precio))
            if not lineas:
                continue
            venta_id += 1
            subtotal = sum(c * pr for _, _, c, _, pr in lineas)
            descuento = (subtotal // 20 // 100) * 100 if subtotal >= 150000 and rnd.random() < 0.3 else 0
            total = subtotal - descuento
            medio = rnd.choices([m for m, _ in _MEDIOS], [w for _, w in _MEDIOS])[0]
            recibido = total
            if medio == "Efectivo":
                recibido = -(-total // 10000) * 10000 if rnd.random() < 0.7 else total
            costo_total = sum(info[s]["costo"] * u for s, _, _, u, _ in lineas)
            ventas.append(
                {
                    "id": venta_id,
                    "fecha_utc": to_iso_utc(t.astimezone(UTC)),
                    "fecha_local": t.date().isoformat(),
                    "hora_local": t.strftime("%H:%M"),
                    "subtotal": subtotal,
                    "descuento": descuento,
                    "total": total,
                    "costo_total": costo_total,
                    "medio_pago": medio,
                    "recibido": recibido,
                    "cambio": recibido - total,
                    "estado": "activa",
                    "motivo_anulacion": "",
                    "nota": "",
                }
            )
            for sku, modo, cant, unidades, precio in lineas:
                p = info[sku]
                items.append(
                    {
                        "venta_id": venta_id,
                        "sku": sku,
                        "nombre": etiqueta(p["nombre"], p["presentacion"]),
                        "modo": modo,
                        "cantidad": cant,
                        "unidades": unidades,
                        "precio_unitario": precio,
                        "total_linea": cant * precio,
                        "costo_linea": p["costo"] * unidades,
                    }
                )
                movs.append(_mov(len(movs) + 1, t, sku, "venta", -unidades, p["costo"], f"V-{venta_id}", ""))

    tablas = tablas_vacias()
    tablas[schema.PRODUCTOS] = pd.DataFrame(productos, columns=schema.columnas(schema.PRODUCTOS))
    tablas[schema.MOVIMIENTOS] = pd.DataFrame(movs, columns=schema.columnas(schema.MOVIMIENTOS))
    tablas[schema.VENTAS] = pd.DataFrame(ventas, columns=schema.columnas(schema.VENTAS))
    tablas[schema.VENTA_ITEMS] = pd.DataFrame(items, columns=schema.columnas(schema.VENTA_ITEMS))
    tablas[schema.CONFIG] = pd.DataFrame([{"clave": "demo.activo", "valor": "si"}])
    return tablas


def _mov(i: int, t_local: datetime, sku: str, tipo: str, cant: int, costo: int, ref: str, nota: str) -> dict:
    return {
        "id": i,
        "fecha_utc": to_iso_utc(t_local.astimezone(UTC)),
        "fecha_local": t_local.date().isoformat(),
        "sku": sku,
        "tipo": tipo,
        "cantidad": cant,
        "costo_unitario": costo,
        "referencia": ref,
        "nota": nota,
    }


def cargar_demo(store: Store, ahora: datetime | None = None) -> None:
    """Reemplaza TODA la base por los datos de demostración."""
    nuevas = construir(ahora)
    with store.transaction("Carga datos de demostración") as tx:
        for nombre, df in nuevas.items():
            if nombre in (schema.USUARIOS, schema.BITACORA):
                continue  # los usuarios y la bitácora no son datos de demostración
            if nombre == schema.CONFIG:
                cfg = tx.tabla(schema.CONFIG)
                cfg = cfg[cfg["clave"] != "demo.activo"]
                df = pd.concat([cfg, df], ignore_index=True)
            tx.reemplazar(nombre, df)


def empezar_en_limpio(store: Store, conservar_productos: bool = True) -> None:
    """Borra ventas, movimientos y cierres del demo. Puede conservar el catálogo (con stock en cero)."""
    with store.transaction("Empieza con datos reales") as tx:
        cfg0 = tx.tabla(schema.CONFIG)
        era_demo = bool(((cfg0["clave"] == "demo.activo") & (cfg0["valor"] == "si")).any())
        for nombre in (schema.MOVIMIENTOS, schema.VENTAS, schema.VENTA_ITEMS, schema.CIERRES_CAJA,
                       schema.SALIDAS_CAJA):
            tx.reemplazar(nombre, pd.DataFrame(columns=schema.columnas(nombre)))
        cfg = tx.tabla(schema.CONFIG)
        cfg = cfg[cfg["clave"] != "demo.activo"]
        if conservar_productos:
            # Los códigos de barras de la demo no existen en las botellas: se quitan para escanear los reales.
            productos = tx.tabla(schema.PRODUCTOS)
            productos["codigo_barras"] = ["" if es_codigo_demo(c) else c for c in productos["codigo_barras"]]
            tx.reemplazar(schema.PRODUCTOS, productos)
            if era_demo:
                aviso = pd.DataFrame([{"clave": CLAVE_PRECIOS_EJEMPLO, "valor": "si"}])
                cfg = pd.concat([cfg[cfg["clave"] != CLAVE_PRECIOS_EJEMPLO], aviso], ignore_index=True)
        else:
            tx.reemplazar(schema.PRODUCTOS, pd.DataFrame(columns=schema.columnas(schema.PRODUCTOS)))
            cfg = cfg[cfg["clave"] != CLAVE_PRECIOS_EJEMPLO]
        tx.reemplazar(schema.CONFIG, cfg)
