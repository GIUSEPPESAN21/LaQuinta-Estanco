"""Indicadores de ventas e inventario y resumen en palabras."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import pandas as pd

from core.money import format_cop, format_percent


@dataclass
class Kpis:
    ventas: int
    num_ventas: int
    ticket_promedio: int
    utilidad_bruta: int
    descuentos: int
    unidades: int

    @property
    def margen(self) -> str:
        return format_percent(self.utilidad_bruta, self.ventas)


def filtrar(ventas: pd.DataFrame, items: pd.DataFrame, desde: date, hasta: date) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Ventas activas con fecha local entre `desde` y `hasta` (inclusive) y sus ítems."""
    v = ventas[
        (ventas["estado"] == "activa")
        & (ventas["fecha_local"] >= desde.isoformat())
        & (ventas["fecha_local"] <= hasta.isoformat())
    ]
    i = items[items["venta_id"].isin(v["id"])]
    return v, i


def kpis(v: pd.DataFrame, i: pd.DataFrame) -> Kpis:
    total = int(v["total"].sum())
    n = len(v)
    return Kpis(
        ventas=total,
        num_ventas=n,
        ticket_promedio=total // n if n else 0,
        utilidad_bruta=total - int(v["costo_total"].sum()),
        descuentos=int(v["descuento"].sum()),
        unidades=int(i["unidades"].sum()),
    )


def por_dia(v: pd.DataFrame) -> pd.DataFrame:
    return v.groupby("fecha_local", as_index=False).agg(ventas=("total", "sum"), num=("id", "count"))


def por_hora(v: pd.DataFrame) -> pd.DataFrame:
    if v.empty:
        return pd.DataFrame(columns=["hora", "ventas", "num"])
    h = v.assign(hora=v["hora_local"].str[:2].astype(int))
    return h.groupby("hora", as_index=False).agg(ventas=("total", "sum"), num=("id", "count"))


def por_medio(v: pd.DataFrame) -> pd.DataFrame:
    return v.groupby("medio_pago", as_index=False).agg(ventas=("total", "sum"), num=("id", "count"))


def top_productos(i: pd.DataFrame, n: int = 10) -> pd.DataFrame:
    if i.empty:
        return pd.DataFrame(columns=["sku", "nombre", "unidades", "ventas", "utilidad"])
    g = i.groupby(["sku", "nombre"], as_index=False).agg(
        unidades=("unidades", "sum"), ventas=("total_linea", "sum"), costo=("costo_linea", "sum")
    )
    g["utilidad"] = g["ventas"] - g["costo"]
    return g.drop(columns="costo").sort_values("ventas", ascending=False).head(n).reset_index(drop=True)


def por_categoria(i: pd.DataFrame, productos: pd.DataFrame) -> pd.DataFrame:
    if i.empty:
        return pd.DataFrame(columns=["categoria", "ventas", "unidades"])
    m = i.merge(productos[["sku", "categoria"]], on="sku", how="left")
    m["categoria"] = m["categoria"].replace("", "Otros").fillna("Otros")
    return (
        m.groupby("categoria", as_index=False)
        .agg(ventas=("total_linea", "sum"), unidades=("unidades", "sum"))
        .sort_values("ventas", ascending=False)
        .reset_index(drop=True)
    )


def resumen_local(
    k: Kpis,
    top: pd.DataFrame,
    horas: pd.DataFrame,
    pedido: pd.DataFrame,
    desde: date,
    hasta: date,
) -> str:
    """Resumen en palabras sin IA externa: siempre disponible, nunca inventa cifras."""
    if k.num_ventas == 0:
        return f"Entre el {desde:%d/%m} y el {hasta:%d/%m} no hay ventas registradas."
    lineas = [
        f"Entre el {desde:%d/%m} y el {hasta:%d/%m} se vendieron {format_cop(k.ventas)} en {k.num_ventas} ventas "
        f"(ticket promedio {format_cop(k.ticket_promedio)}). La utilidad bruta fue {format_cop(k.utilidad_bruta)}, "
        f"un margen de {k.margen}."
    ]
    if not top.empty:
        t = top.iloc[0]
        lineas.append(f"El producto que más vendió fue {t['nombre']}: {int(t['unidades'])} unidades, "
                      f"{format_cop(int(t['ventas']))}.")
    if not horas.empty:
        h = horas.sort_values("ventas", ascending=False).iloc[0]
        lineas.append(f"La hora más fuerte fue de {int(h['hora']):02d}:00 a {int(h['hora']):02d}:59; "
                      "conviene tener caja con cambio y neveras llenas antes de esa hora.")
    if not pedido.empty:
        agotados = pedido[pedido["stock"] <= 0]
        nombres = ", ".join(pedido["nombre"].head(5))
        lineas.append(f"Hay {len(pedido)} productos para pedir ({len(agotados)} agotados). Los primeros: {nombres}.")
    else:
        lineas.append("Ningún producto está por debajo de su stock mínimo.")
    return " ".join(lineas)


def datos_para_ia(k: Kpis, top: pd.DataFrame, horas: pd.DataFrame, cats: pd.DataFrame, pedido: pd.DataFrame) -> str:
    """Datos agregados (sin datos personales) que se envían al modelo de IA."""
    partes = [
        f"ventas_total_cop={k.ventas}; num_ventas={k.num_ventas}; ticket_promedio_cop={k.ticket_promedio}; "
        f"utilidad_bruta_cop={k.utilidad_bruta}; margen={k.margen}; descuentos_cop={k.descuentos}",
        "top_productos=" + "; ".join(
            f"{r.nombre}: {int(r.unidades)} und, {int(r.ventas)} COP" for r in top.head(8).itertuples()
        ),
        "ventas_por_hora=" + "; ".join(f"{int(r.hora)}h: {int(r.ventas)} COP" for r in horas.itertuples()),
        "ventas_por_categoria=" + "; ".join(f"{r.categoria}: {int(r.ventas)} COP" for r in cats.itertuples()),
        "productos_para_pedir=" + "; ".join(
            f"{r.nombre}: stock {int(r.stock)}, pedir {int(r.pedir_unidades)}" for r in pedido.head(10).itertuples()
        ),
    ]
    return "\n".join(partes)
