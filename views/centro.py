"""Centro de inventario: salud, kardex, toma de inventario, precios y pedido.

Solo interfaz: los cálculos y las escrituras viven en `core/centro.py`.
"""
from __future__ import annotations

import io

import pandas as pd
import plotly.express as px
import streamlit as st

from core import centro, schema
from core.inventario import etiqueta, pedido_sugerido
from core.timeutil import local_date, now_utc
from views.contexto import Ctx, con_pesos, cop, ejecutar, inventario
from views.ui import AZUL, encabezado

_CFG = {"displayModeBar": False}
_COLOR_ALERTA = {
    "Agotado": "#B42318", "Se agota pronto": "#E8590C", "Vende a pérdida": "#7A1F2B", "Margen bajo": "#C08A1E",
    "Sobrestock": "#5B6BBF", "Sin ventas": "#8A8A8A", "OK": "#2E7D32",
}


def _excel(df: pd.DataFrame, hoja: str) -> bytes:
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        df.to_excel(xw, sheet_name=hoja, index=False)
    return buf.getvalue()


def render(ctx: Ctx) -> None:
    encabezado("Centro de inventario", "Cuántos días le alcanza cada producto, su historia y los cambios masivos")
    if ctx.store.tabla(schema.PRODUCTOS).empty:
        st.info("Todavía no hay productos. Cárguelos en Inventario → Carga masiva.")
        return
    t = st.tabs([":material/monitor_heart: Salud del inventario", ":material/history: Kardex",
                 ":material/fact_check: Toma de inventario", ":material/sell: Precios por categoría",
                 ":material/local_shipping: Pedido al proveedor"])
    with t[0]:
        _salud(ctx)
    with t[1]:
        _kardex(ctx)
    with t[2]:
        _toma(ctx)
    with t[3]:
        _precios(ctx)
    with t[4]:
        _pedido(ctx)


# ------------------------------------------------------------------ salud
@st.fragment
def _salud(ctx: Ctx) -> None:
    hoy = local_date(now_utc())
    dias = st.segmented_control("Ritmo de venta de los últimos", [15, 30, 60], default=30,
                                format_func=lambda d: f"{d} días", key="centro_dias") or 30
    salud = ctx.store.memo(f"salud_{hoy}_{dias}", lambda: centro.salud_inventario(
        ctx.store.tabla(schema.PRODUCTOS), ctx.store.tabla(schema.MOVIMIENTOS), hoy, dias))
    r = centro.resumen_salud(salud)
    c = st.columns(4)
    c[0].metric("Salud del inventario", f"{r.puntaje} / 100", border=True,
                help="Baja con agotados, productos por agotarse, sobrestock y márgenes bajos.")
    c[1].metric("Plata en bodega (a costo)", cop(r.valor_costo), border=True)
    c[2].metric("Si se vende todo", cop(r.valor_venta), border=True,
                help=f"Ganancia que queda en bodega: {cop(r.utilidad_potencial)}")
    c[3].metric("Le alcanza (mediana)", f"{r.cobertura_mediana} días" if r.cobertura_mediana is not None else "—",
                border=True, help="La mitad de los productos que se venden alcanza para menos días que esto.")
    a = st.columns(4)
    a[0].metric("Agotados", r.agotados, border=True)
    a[1].metric(f"Se agotan en {centro.DIAS_RIESGO} días o menos", r.en_riesgo, border=True)
    a[2].metric("Sobrestock", r.sobrestock, border=True,
                help=f"Más de {centro.DIAS_SOBRESTOCK} días de inventario: {cop(r.valor_sobrestock)} quietos.")
    a[3].metric(f"Margen bajo (< {centro.MARGEN_BAJO_PCT} %) o pérdida", r.margen_bajo, border=True)

    conteo = salud["alerta"].value_counts().reindex(list(centro.ALERTAS), fill_value=0).reset_index()
    conteo.columns = ["alerta", "productos"]
    conteo = conteo[conteo["productos"] > 0]
    fig = px.bar(conteo, x="productos", y="alerta", orientation="h", color="alerta",
                 color_discrete_map=_COLOR_ALERTA, title="Productos por estado", text="productos")
    fig.update_layout(showlegend=False, height=300, margin=dict(l=10, r=10, t=44, b=10), font=dict(size=15),
                      xaxis_title=None, yaxis_title=None)
    fig.update_yaxes(autorange="reversed")
    st.plotly_chart(fig, width="stretch", config=_CFG)

    filtro = st.multiselect("Ver solo", list(centro.ALERTAS), default=[a for a in centro.ALERTAS if a != "OK"],
                            key="centro_filtro")
    vista = salud[salud["alerta"].isin(filtro)] if filtro else salud
    st.dataframe(
        con_pesos(vista, "costo", "precio_venta", "valor_costo", "valor_venta"),
        hide_index=True, width="stretch", height=420,
        column_config={
            "sku": "Código", "nombre": st.column_config.TextColumn("Producto", width="medium"),
            "categoria": "Categoría", "stock": "Hay",
            "venta_diaria": st.column_config.NumberColumn("Vende al día", format="%.1f"),
            "dias_cobertura": st.column_config.NumberColumn("Le alcanza (días)", format="%d"),
            "se_agota": st.column_config.DateColumn("Se agota el", format="DD/MM/YYYY"),
            "costo": "Costo", "precio_venta": "Precio",
            "margen_pct": st.column_config.NumberColumn("Margen", format="%d %%"),
            "valor_costo": "En bodega (costo)", "valor_venta": "En bodega (precio)", "alerta": "Estado",
        },
    )
    st.download_button("Descargar en Excel", lambda: _excel(vista, "salud"), "salud_inventario.xlsx",
                       icon=":material/download:")


# ------------------------------------------------------------------ kardex
@st.fragment
def _kardex(ctx: Ctx) -> None:
    st.caption("La historia completa de un producto: qué entró, qué salió y cuánto quedaba después de cada "
               "movimiento. Sirve para explicar cualquier diferencia de inventario.")
    p = ctx.store.tabla(schema.PRODUCTOS)
    opciones = {f"{etiqueta(r.nombre, r.presentacion)} ({r.sku})": r.sku for r in p.itertuples()}
    elegido = st.selectbox("Producto", list(opciones), index=None, placeholder="Escriba para buscar…",
                           key="centro_kardex")
    if not elegido:
        return
    sku = opciones[elegido]
    k = ctx.store.memo(f"kardex_{sku}", lambda: centro.kardex(ctx.store.tabla(schema.MOVIMIENTOS), sku))
    if k.empty:
        st.info("Este producto todavía no tiene movimientos.")
        return
    c = st.columns(4)
    c[0].metric("Saldo actual", int(k["saldo"].iloc[-1]), border=True)
    c[1].metric("Entradas", int(k["entrada"].sum()), border=True)
    c[2].metric("Salidas", int(k["salida"].sum()), border=True)
    c[3].metric("Movimientos", len(k), border=True)
    serie = k.reset_index().rename(columns={"index": "n"})
    fig = px.line(serie, x="n", y="saldo", markers=True, title="Unidades en bodega después de cada movimiento",
                  color_discrete_sequence=[AZUL], hover_data=["fecha", "movimiento"])
    fig.update_layout(height=280, margin=dict(l=10, r=10, t=44, b=10), xaxis_title="Movimiento", yaxis_title=None)
    st.plotly_chart(fig, width="stretch", config=_CFG)
    st.dataframe(con_pesos(k.iloc[::-1], "costo_unitario", "valor"), hide_index=True, width="stretch", height=360,
                 column_config={"fecha": "Fecha", "movimiento": "Movimiento", "referencia": "Ref.", "nota": "Nota",
                                "entrada": "Entra", "salida": "Sale", "saldo": "Saldo",
                                "costo_unitario": "Costo und.", "valor": "Valor"})
    st.download_button("Descargar kardex en Excel", lambda: _excel(k, "kardex"), f"kardex_{sku}.xlsx",
                       icon=":material/download:")


# ------------------------------------------------------------------ toma de inventario
@st.fragment
def _toma(ctx: Ctx) -> None:
    st.caption("Cuente la bodega por categoría y escriba lo que hay de verdad. El programa muestra las "
               "diferencias en unidades y en pesos, y las guarda todas juntas (o ninguna, si algo falla).")
    inv = inventario(ctx)
    cats = st.multiselect("Categorías a contar", sorted(inv["categoria"].unique()), placeholder="Todas",
                          key="toma_cats")
    vista = inv[inv["categoria"].isin(cats)] if cats else inv
    base = vista[["sku", "nombre", "presentacion", "categoria", "stock"]].assign(contado=vista["stock"])
    editado = st.data_editor(
        base, hide_index=True, width="stretch", height=380, key=f"toma_editor_{'-'.join(cats)}",
        disabled=["sku", "nombre", "presentacion", "categoria", "stock"],
        column_config={"sku": "Código", "nombre": "Producto", "presentacion": "Presentación",
                       "categoria": "Categoría", "stock": "Sistema",
                       "contado": st.column_config.NumberColumn("Contado", min_value=0, step=1, required=True)},
    )
    conteos = {r.sku: int(r.contado) for r in editado.itertuples() if pd.notna(r.contado) and int(r.contado) != int(r.stock)}
    if not conteos:
        st.info("Cambie la columna «Contado» donde lo que hay no coincide con el sistema.")
        return
    plan = centro.planear_conteo(inv, conteos)
    faltan = int(plan.loc[plan["valor_diferencia"] < 0, "valor_diferencia"].sum())
    sobran = int(plan.loc[plan["valor_diferencia"] > 0, "valor_diferencia"].sum())
    c = st.columns(3)
    c[0].metric("Productos con diferencia", len(plan), border=True)
    c[1].metric("Faltante (a costo)", cop(-faltan), border=True)
    c[2].metric("Sobrante (a costo)", cop(sobran), border=True)
    st.dataframe(con_pesos(plan, "valor_diferencia"), hide_index=True, width="stretch",
                 column_config={"sku": "Código", "nombre": "Producto", "sistema": "Sistema", "contado": "Contado",
                                "diferencia": "Diferencia", "valor_diferencia": "Valor"})
    motivo = st.text_input("Motivo", value="Toma de inventario", key="toma_motivo")
    if st.button(f"Guardar {len(plan)} ajustes", type="primary", icon=":material/save:"):
        n = ejecutar(lambda: centro.aplicar_conteo(ctx.store, conteos, motivo, rol=ctx.rol))
        if n:
            st.toast(f"Toma de inventario guardada: {n} productos ajustados")
            st.rerun()


# ------------------------------------------------------------------ precios
@st.fragment
def _precios(ctx: Ctx) -> None:
    st.caption("Suba o baje precios de una o varias categorías en porcentaje (por ejemplo, cuando el proveedor "
               "sube la lista). Revise la vista previa antes de guardar.")
    productos = ctx.store.tabla(schema.PRODUCTOS)
    c1, c2, c3 = st.columns([2, 1, 1])
    cats = c1.multiselect("Categorías", sorted(productos.loc[productos["activo"] == 1, "categoria"].unique()),
                          placeholder="Todas", key="precios_cats")
    pct = c2.text_input("Cambio en %", value="5", key="precios_pct", help="Negativo para bajar: -3")
    redondeo = c3.selectbox("Redondear a", [50, 100, 500, 1000, 1], index=1, key="precios_red",
                            format_func=lambda m: "Sin redondeo" if m == 1 else f"$ {m:,}".replace(",", "."))
    paquete = st.toggle("Cambiar también el precio del paquete", value=True, key="precios_paq")
    plan = ejecutar(lambda: centro.planear_precios(productos, cats, pct, redondeo, paquete))
    if plan is None or plan.empty:
        return
    cambian = plan[plan["precio_nuevo"] != plan["precio_actual"]]
    bajo = plan[plan["margen_nuevo"] < centro.MARGEN_BAJO_PCT]
    c = st.columns(3)
    c[0].metric("Productos que cambian", len(cambian), border=True)
    c[1].metric("Margen promedio antes", f"{round(plan['margen_actual'].mean())} %", border=True)
    c[2].metric("Margen promedio después", f"{round(plan['margen_nuevo'].mean())} %",
                delta=f"{round(plan['margen_nuevo'].mean() - plan['margen_actual'].mean())} puntos", border=True)
    if not bajo.empty:
        st.warning(f"{len(bajo)} productos quedarían con margen menor a {centro.MARGEN_BAJO_PCT} %.")
    st.dataframe(con_pesos(plan, "costo", "precio_actual", "precio_nuevo", "paquete_actual", "paquete_nuevo"),
                 hide_index=True, width="stretch", height=360,
                 column_config={"sku": "Código", "nombre": "Producto", "categoria": "Categoría", "costo": "Costo",
                                "precio_actual": "Precio hoy", "precio_nuevo": "Precio nuevo",
                                "margen_actual": st.column_config.NumberColumn("Margen hoy", format="%d %%"),
                                "margen_nuevo": st.column_config.NumberColumn("Margen nuevo", format="%d %%"),
                                "paquete_actual": "Paquete hoy", "paquete_nuevo": "Paquete nuevo"})
    if st.button(f"Guardar precios nuevos ({len(cambian)})", type="primary", icon=":material/save:",
                 disabled=cambian.empty):
        n = ejecutar(lambda: centro.aplicar_precios(ctx.store, plan, rol=ctx.rol))
        if n:
            st.toast(f"Precios actualizados en {n} productos")
            st.rerun()


# ------------------------------------------------------------------ pedido
@st.fragment
def _pedido(ctx: Ctx) -> None:
    st.caption("Arme el pedido con sus propios días: cuánto historial mirar y para cuántos días quiere tener "
               "mercancía. Copie el texto y envíelo al proveedor por WhatsApp.")
    c1, c2, c3 = st.columns(3)
    historia = c1.select_slider("Mirar ventas de los últimos", [7, 14, 30, 60], value=14,
                                format_func=lambda d: f"{d} días", key="ped_hist")
    cobertura = c2.select_slider("Tener mercancía para", [3, 7, 10, 15, 30], value=7,
                                 format_func=lambda d: f"{d} días", key="ped_cob")
    hoy = local_date(now_utc())
    ped = ctx.store.memo(f"pedido_{hoy}_{historia}_{cobertura}", lambda: pedido_sugerido(
        ctx.store.tabla(schema.PRODUCTOS), ctx.store.tabla(schema.MOVIMIENTOS), dias_historia=historia,
        dias_cobertura=cobertura))
    cats = c3.multiselect("Categorías (proveedor)", sorted(ped["categoria"].unique()), placeholder="Todas",
                          key="ped_cats")
    if cats:
        ped = ped[ped["categoria"].isin(cats)]
    if ped.empty:
        st.success("Con estos días no hace falta pedir nada.")
        return
    st.metric("Costo aproximado del pedido", cop(int(ped["costo_estimado"].sum())), border=True,
              help=f"{len(ped)} productos")
    st.dataframe(con_pesos(ped, "costo_estimado"), hide_index=True, width="stretch", height=300,
                 column_config={"sku": "Código", "nombre": "Producto", "categoria": "Categoría", "stock": "Hay",
                                "stock_minimo": "Mínimo",
                                "venta_diaria": st.column_config.NumberColumn("Vende al día", format="%.1f"),
                                "pedir_unidades": "Pedir (und.)", "pedir_paquetes": "Pedir (paq.)",
                                "costo_estimado": "Costo aprox."})
    proveedor = st.text_input("Nombre del proveedor (opcional)", key="ped_prov")
    texto = centro.texto_pedido(ped, ctx.cfg.get("negocio.nombre", ""), hoy, proveedor)
    st.code(texto, language=None)
    st.caption("Toque el ícono de copiar arriba a la derecha del recuadro y péguelo en el chat del proveedor.")
    st.download_button("Descargar pedido en Excel", lambda: _excel(ped, "pedido"), "pedido_proveedor.xlsx",
                       icon=":material/download:")

