"""Centro de inventario: manejar la bodega con números (traído de SAVA Stock).

- Salud del inventario: días de cobertura por producto, fecha estimada en que se agota,
  plata en bodega a costo y a precio de venta, sobrestock y productos que dejan poca ganancia.
- Kardex: historia de cada producto con entradas, salidas y saldo después de cada movimiento.
- Toma de inventario: conteo físico de muchos productos a la vez, aplicado en UNA transacción.
- Precios por categoría: subir o bajar precios en porcentaje con redondeo, aplicado en UNA transacción.
- Pedido al proveedor: texto listo para copiar y enviar por WhatsApp (el programa no lo envía).

Reglas: dinero en `int` COP; fechas de corte en Bogotá; el stock sigue siendo Σ movimientos y
cada ajuste deja su fila de movimiento.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

import pandas as pd

from core import schema
from core.inventario import InventarioError, _mov, etiqueta, tabla_inventario
from core.money import format_cop, round_half_up_pesos
from core.permisos import GESTIONAR_INVENTARIO, requerir
from core.storage import Store
from core.textos import limpiar
from core.timeutil import now_utc

# Umbrales de las alertas (días de cobertura y margen).
DIAS_RIESGO = 7
DIAS_SOBRESTOCK = 90
MARGEN_BAJO_PCT = 15

ALERTAS = ("Agotado", "Se agota pronto", "Vende a pérdida", "Margen bajo", "Sobrestock", "Sin ventas", "OK")

TIPOS_LEGIBLES = {
    "inicial": "Stock inicial",
    "entrada": "Entrada de mercancía",
    "venta": "Venta",
    "anulacion": "Venta anulada",
    "ajuste": "Ajuste por conteo",
}


# ------------------------------------------------------------ salud del inventario
def venta_diaria(movimientos: pd.DataFrame, hoy: date, dias: int = 30) -> dict[str, float]:
    """Unidades vendidas por día (ventas menos anulaciones) en los últimos `dias` días, por producto."""
    if movimientos.empty or dias <= 0:
        return {}
    desde = (hoy - timedelta(days=dias - 1)).isoformat()
    m = movimientos[movimientos["tipo"].isin(["venta", "anulacion"]) & (movimientos["fecha_local"] >= desde)
                    & (movimientos["fecha_local"] <= hoy.isoformat())]
    if m.empty:
        return {}
    netas = -m.groupby("sku")["cantidad"].sum()
    return {str(s): max(int(u), 0) / dias for s, u in netas.items() if int(u) > 0}


def _alerta(stock: int, cobertura: int | None, precio: int, costo: int, margen: int, vende: bool) -> str:
    if stock <= 0:
        return "Agotado"
    if vende and cobertura is not None and cobertura <= DIAS_RIESGO:
        return "Se agota pronto"
    if costo > precio:
        return "Vende a pérdida"
    if margen < MARGEN_BAJO_PCT:
        return "Margen bajo"
    if vende and cobertura is not None and cobertura > DIAS_SOBRESTOCK:
        return "Sobrestock"
    if not vende:
        return "Sin ventas"
    return "OK"


def salud_inventario(productos: pd.DataFrame, movimientos: pd.DataFrame, hoy: date,
                     dias_historia: int = 30) -> pd.DataFrame:
    """Una fila por producto activo con cobertura, fecha estimada de agotamiento, valores y alerta."""
    columnas = ["sku", "nombre", "categoria", "stock", "venta_diaria", "dias_cobertura", "se_agota", "costo",
                "precio_venta", "margen_pct", "valor_costo", "valor_venta", "alerta"]
    inv = tabla_inventario(productos, movimientos)
    if inv.empty:
        return pd.DataFrame(columns=columnas)
    diaria = venta_diaria(movimientos, hoy, dias_historia)
    filas = []
    for r in inv.itertuples():
        stock = int(r.stock)
        vd = diaria.get(r.sku, 0.0)
        cobertura = math.floor(stock / vd) if vd > 0 and stock > 0 else (0 if stock <= 0 else None)
        se_agota = (hoy + timedelta(days=cobertura)).isoformat() if vd > 0 and cobertura is not None else ""
        precio, costo = int(r.precio_venta), int(r.costo)
        filas.append({
            "sku": r.sku,
            "nombre": etiqueta(r.nombre, r.presentacion),
            "categoria": r.categoria,
            "stock": stock,
            "venta_diaria": round(vd, 2),
            "dias_cobertura": cobertura,
            "se_agota": se_agota,
            "costo": costo,
            "precio_venta": precio,
            "margen_pct": int(r.margen_pct),
            "valor_costo": max(stock, 0) * costo,
            "valor_venta": max(stock, 0) * precio,
            "alerta": _alerta(stock, cobertura, precio, costo, int(r.margen_pct), vd > 0),
        })
    df = pd.DataFrame(filas, columns=columnas)
    orden = {a: k for k, a in enumerate(ALERTAS)}
    df["_o"] = df["alerta"].map(orden)
    df["_c"] = df["dias_cobertura"].fillna(10**9)
    return df.sort_values(["_o", "_c", "nombre"]).drop(columns=["_o", "_c"]).reset_index(drop=True)


@dataclass
class ResumenSalud:
    productos: int
    valor_costo: int
    valor_venta: int
    utilidad_potencial: int
    agotados: int
    en_riesgo: int
    sobrestock: int
    valor_sobrestock: int
    margen_bajo: int
    cobertura_mediana: int | None

    @property
    def puntaje(self) -> int:
        """Salud de 0 a 100: castiga agotados, riesgo de quiebre, sobrestock y márgenes bajos."""
        if self.productos == 0:
            return 0
        malos = self.agotados * 2 + self.en_riesgo + self.sobrestock + self.margen_bajo
        return max(0, 100 - round(malos * 100 / (self.productos * 2)))


def resumen_salud(salud: pd.DataFrame) -> ResumenSalud:
    if salud.empty:
        return ResumenSalud(0, 0, 0, 0, 0, 0, 0, 0, 0, None)
    vc, vv = int(salud["valor_costo"].sum()), int(salud["valor_venta"].sum())
    sobre = salud[salud["alerta"] == "Sobrestock"]
    coberturas = salud["dias_cobertura"].dropna()
    coberturas = coberturas[(coberturas > 0)]
    return ResumenSalud(
        productos=len(salud),
        valor_costo=vc,
        valor_venta=vv,
        utilidad_potencial=vv - vc,
        agotados=int((salud["alerta"] == "Agotado").sum()),
        en_riesgo=int((salud["alerta"] == "Se agota pronto").sum()),
        sobrestock=len(sobre),
        valor_sobrestock=int(sobre["valor_costo"].sum()),
        margen_bajo=int(salud["alerta"].isin(["Margen bajo", "Vende a pérdida"]).sum()),
        cobertura_mediana=int(coberturas.median()) if len(coberturas) else None,
    )


# ----------------------------------------------------------------------- kardex
def kardex(movimientos: pd.DataFrame, sku: str) -> pd.DataFrame:
    """Movimientos de un producto en orden, con entrada, salida y saldo después de cada uno."""
    columnas = ["fecha", "movimiento", "referencia", "nota", "entrada", "salida", "saldo", "costo_unitario",
                "valor"]
    m = movimientos[movimientos["sku"] == sku]
    if m.empty:
        return pd.DataFrame(columns=columnas)
    m = m.sort_values(["fecha_utc", "id"]).reset_index(drop=True)
    cant = m["cantidad"].astype("int64")
    return pd.DataFrame({
        "fecha": m["fecha_local"],
        "movimiento": m["tipo"].map(lambda t: TIPOS_LEGIBLES.get(t, t)),
        "referencia": m["referencia"],
        "nota": m["nota"],
        "entrada": cant.clip(lower=0),
        "salida": (-cant).clip(lower=0),
        "saldo": cant.cumsum(),
        "costo_unitario": m["costo_unitario"].astype("int64"),
        "valor": (cant * m["costo_unitario"].astype("int64")).astype("int64"),
    })[columnas]


# ---------------------------------------------------------------- toma de inventario
def planear_conteo(inventario: pd.DataFrame, conteos: dict[str, int]) -> pd.DataFrame:
    """Diferencias entre el sistema y lo contado (solo los productos contados con diferencia)."""
    columnas = ["sku", "nombre", "sistema", "contado", "diferencia", "valor_diferencia"]
    filas = []
    por_sku = inventario.set_index("sku")
    for sku, contado in conteos.items():
        if sku not in por_sku.index:
            raise InventarioError(f"No existe el producto {sku}.")
        if isinstance(contado, bool) or not isinstance(contado, int) or contado < 0:
            raise InventarioError(f"El conteo de {sku} debe ser un número entero de 0 o más.")
        r = por_sku.loc[sku]
        dif = contado - int(r["stock"])
        if dif:
            filas.append({"sku": sku, "nombre": etiqueta(r["nombre"], r["presentacion"]), "sistema": int(r["stock"]),
                          "contado": contado, "diferencia": dif, "valor_diferencia": dif * int(r["costo"])})
    return pd.DataFrame(filas, columns=columnas)


def aplicar_conteo(store: Store, conteos: dict[str, int], motivo: str, ahora: datetime | None = None, *,
                   rol: str) -> int:
    """Aplica la toma de inventario en UNA transacción: o quedan todos los ajustes o ninguno.

    Devuelve cuántos productos se ajustaron. El stock del sistema se vuelve a leer dentro de la
    transacción, así una venta hecha mientras se contaba no se pierde.
    """
    requerir(rol, GESTIONAR_INVENTARIO)
    ahora = ahora or now_utc()
    motivo = limpiar(motivo)
    if not motivo:
        raise InventarioError("Escriba el motivo de la toma de inventario (por ejemplo: conteo de fin de mes).")
    if not conteos:
        raise InventarioError("No hay productos contados.")
    with store.transaction(f"Toma de inventario de {len(conteos)} productos") as tx:
        productos = tx.tabla(schema.PRODUCTOS)
        plan = planear_conteo(tabla_inventario(productos, tx.tabla(schema.MOVIMIENTOS), solo_activos=False), conteos)
        if plan.empty:
            raise InventarioError("Lo contado es igual al sistema; no hay nada que ajustar.")
        costos = dict(zip(productos["sku"], productos["costo"], strict=True))
        for r in plan.itertuples():
            tx.agregar(schema.MOVIMIENTOS,
                       [_mov(tx, r.sku, "ajuste", int(r.diferencia), int(costos[r.sku]), "TOMA", motivo, ahora)])
    return len(plan)


# ---------------------------------------------------------------- precios por categoría
def _redondear(valor: Decimal, multiplo: int) -> int:
    if multiplo <= 1:
        return round_half_up_pesos(valor)
    return int((valor / multiplo).to_integral_value(rounding=ROUND_HALF_UP)) * multiplo


def _porcentaje(porcentaje: object) -> Decimal:
    try:
        p = Decimal(str(porcentaje).replace(",", ".").strip())
    except InvalidOperation as exc:
        raise InventarioError("El porcentaje debe ser un número, por ejemplo 5 o -3,5.") from exc
    if not p.is_finite() or p <= -90 or p > 300:
        raise InventarioError("El porcentaje debe estar entre -90 % y 300 %.")
    return p


def planear_precios(productos: pd.DataFrame, categorias: list[str] | None, porcentaje: object,
                    redondeo: int = 100, incluir_paquete: bool = True) -> pd.DataFrame:
    """Vista previa del cambio de precios: actual, nuevo y margen antes y después."""
    columnas = ["sku", "nombre", "categoria", "costo", "precio_actual", "precio_nuevo", "margen_actual",
                "margen_nuevo", "paquete_actual", "paquete_nuevo"]
    if redondeo not in (1, 50, 100, 500, 1000):
        raise InventarioError("El redondeo debe ser a 1, 50, 100, 500 o 1.000 pesos.")
    p = _porcentaje(porcentaje)
    factor = (Decimal(100) + p) / Decimal(100)
    df = productos[productos["activo"] == 1]
    if categorias:
        df = df[df["categoria"].isin(categorias)]
    filas = []
    for r in df.itertuples():
        actual, costo = int(r.precio_venta), int(r.costo)
        nuevo = max(_redondear(Decimal(actual) * factor, redondeo), 1)
        paq = int(r.precio_paquete)
        paq_nuevo = max(_redondear(Decimal(paq) * factor, redondeo), 1) if incluir_paquete and paq > 0 else paq
        filas.append({
            "sku": r.sku, "nombre": etiqueta(r.nombre, r.presentacion), "categoria": r.categoria, "costo": costo,
            "precio_actual": actual, "precio_nuevo": nuevo,
            "margen_actual": round((actual - costo) * 100 / actual) if actual else 0,
            "margen_nuevo": round((nuevo - costo) * 100 / nuevo) if nuevo else 0,
            "paquete_actual": paq, "paquete_nuevo": paq_nuevo,
        })
    return pd.DataFrame(filas, columns=columnas)


def aplicar_precios(store: Store, plan: pd.DataFrame, *, rol: str) -> int:
    """Guarda los precios nuevos de la vista previa en UNA transacción. Devuelve cuántos cambiaron."""
    requerir(rol, GESTIONAR_INVENTARIO)
    cambios = plan[(plan["precio_nuevo"] != plan["precio_actual"]) | (plan["paquete_nuevo"] != plan["paquete_actual"])]
    if cambios.empty:
        raise InventarioError("Los precios nuevos son iguales a los actuales; no hay nada que guardar.")
    if (cambios["precio_nuevo"] <= 0).any():
        raise InventarioError("Ningún precio puede quedar en cero.")
    with store.transaction(f"Cambio de precios de {len(cambios)} productos") as tx:
        productos = tx.tabla(schema.PRODUCTOS)
        for r in cambios.itertuples():
            mask = productos["sku"] == r.sku
            if not mask.any():
                raise InventarioError(f"No existe el producto {r.sku}.")
            # Solo se aplica si el precio no cambió por otro lado desde la vista previa.
            if int(productos.loc[mask, "precio_venta"].iloc[0]) != int(r.precio_actual):
                raise InventarioError(f"El precio de {r.nombre} cambió mientras tanto. Vuelva a calcular.")
            productos.loc[mask, "precio_venta"] = int(r.precio_nuevo)
            productos.loc[mask, "precio_paquete"] = int(r.paquete_nuevo)
        tx.reemplazar(schema.PRODUCTOS, productos)
    return len(cambios)


# ---------------------------------------------------------------- pedido al proveedor
def texto_pedido(pedido: pd.DataFrame, negocio: str, hoy: date, proveedor: str = "") -> str:
    """Pedido listo para copiar y pegar en WhatsApp.

    Siempre dice las unidades que hacen falta (con eso se calcula el total) y, si el producto viene por paquete,
    cuántos paquetes completos hay que comprar para cubrirlas.
    """
    saludo = f"Hola {limpiar(proveedor, 60)}," if limpiar(proveedor, 60) else "Hola,"
    lineas = [saludo, f"este es el pedido de {limpiar(negocio, 80) or 'mi negocio'} del {hoy:%d/%m/%Y}:", ""]
    for r in pedido.itertuples():
        paquetes = f" ({int(r.pedir_paquetes)} paq.)" if int(r.pedir_paquetes) > 0 else ""
        lineas.append(f"• {int(r.pedir_unidades)} und. de {r.nombre}{paquetes}")
    lineas += ["", f"Total aproximado a costo: {format_cop(int(pedido['costo_estimado'].sum()))}.", "Gracias."]
    return "\n".join(lineas)
