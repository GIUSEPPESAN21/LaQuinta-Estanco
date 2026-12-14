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
from views.contexto import Ctx, cop, ejecutar, inventario
from views.tarjetas import (
    AVISO,
    INFO,
    NEUTRO,
    OK,
    PELIGRO,
    Fila,
    Tarjeta,
    decimal1,
    fecha_corta,
    filas,
    html_tarjeta,
    registros,
    tarjeta_pedido,
    tarjetas,
    tono,
    unidades,
)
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

    f1, f2 = st.columns([1.6, 1])
    filtro = f1.multiselect("Ver solo", list(centro.ALERTAS), default=[a for a in centro.ALERTAS if a != "OK"],
                            key="centro_filtro")
    texto = f2.text_input("Buscar", placeholder="Nombre o código", key="centro_buscar")
    vista = salud[salud["alerta"].isin(filtro)] if filtro else salud
    if texto:
        t = texto.strip().lower()
        vista = vista[vista["nombre"].str.lower().str.contains(t, regex=False) | (vista["sku"].str.lower() == t)]
    if vista.empty:
        st.info("Ningún producto con esos filtros.")
    else:
        tarjetas(registros(vista), _tarjeta_salud, "salud", por_pagina=12)
    st.download_button("Descargar en Excel", lambda: _excel(vista, "salud"), "salud_inventario.xlsx",
                       icon=":material/download:")


def _tarjeta_salud(r: dict) -> Tarjeta:
    dias = r.get("dias_cobertura")
    dias_txt = "—" if dias is None or pd.isna(dias) else unidades(dias, "día", "días")
    return Tarjeta(
        titulo=r["nombre"],
        subtitulo=f"{r['categoria']} · {r['sku']}",
        cifra=("hay", int(r["stock"])),
        etiquetas=[(r["alerta"], tono(r["alerta"]))],
        datos=[("Vende al día", decimal1(r["venta_diaria"])), ("Le alcanza", dias_txt),
               ("Se agota el", fecha_corta(r["se_agota"]) or "—"), ("Margen", f"{int(r['margen_pct'])} %"),
               ("Costo", cop(r["costo"])), ("Precio", cop(r["precio_venta"])),
               ("En bodega (costo)", cop(r["valor_costo"])), ("En bodega (precio)", cop(r["valor_venta"]))],
    )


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
    filas(registros(k.iloc[::-1]), _fila_kardex, f"kardex_{sku}", por_pagina=20)
    st.download_button("Descargar kardex en Excel", lambda: _excel(k, "kardex"), f"kardex_{sku}.xlsx",
                       icon=":material/download:")


def _fila_kardex(m: dict) -> Fila:
    entra, sale = int(m["entrada"]), int(m["salida"])
    cambio = f"+{entra}" if entra else f"−{sale}"
    extra = " · ".join(str(x) for x in (m.get("referencia"), m.get("nota")) if str(x or "").strip())
    det = fecha_corta(m["fecha"]) + (f" · {extra}" if extra else "") + f" · {cop(m['costo_unitario'])} und."
    return Fila(str(m["movimiento"]), det, cambio, f"queda {int(m['saldo'])} · {cop(m['valor'])}",
                etiqueta=("Entra", OK) if entra else ("Sale", INFO))


# ------------------------------------------------------------------ toma de inventario
@st.fragment
def _toma(ctx: Ctx) -> None:
    st.caption("Cuente la bodega por categoría y escriba lo que hay de verdad. El programa muestra las "
               "diferencias en unidades y en pesos, y las guarda todas juntas (o ninguna, si algo falla).")
    inv = inventario(ctx)
    contados: dict[str, int] = st.session_state.setdefault(_TOMA, {})
    f1, f2 = st.columns([1.4, 1])
    cats = f1.multiselect("Categorías a contar", sorted(inv["categoria"].unique()), placeholder="Todas",
                          key="toma_cats")
    texto = f2.text_input("Buscar", placeholder="Nombre o código", key="toma_buscar")
    vista = inv[inv["categoria"].isin(cats)] if cats else inv
    if texto:
        t = texto.strip().lower()
        vista = vista[vista["nombre"].str.lower().str.contains(t, regex=False) | (vista["sku"].str.lower() == t)
                      | (vista["codigo_barras"] == texto.strip())]
    _cajas_toma(registros(vista), contados)
    stock_hoy = dict(zip(inv["sku"], inv["stock"].astype(int), strict=True))
    conteos = {sku: n for sku, n in contados.items() if sku in stock_hoy and n != stock_hoy[sku]}
    if not conteos:
        st.info("Escriba en «Contado» lo que hay de verdad donde no coincide con el sistema.")
        return
    plan = centro.planear_conteo(inv, conteos)
    faltan = int(plan.loc[plan["valor_diferencia"] < 0, "valor_diferencia"].sum())
    sobran = int(plan.loc[plan["valor_diferencia"] > 0, "valor_diferencia"].sum())
    c = st.columns(3)
    c[0].metric("Productos con diferencia", len(plan), border=True)
    c[1].metric("Faltante (a costo)", cop(-faltan), border=True)
    c[2].metric("Sobrante (a costo)", cop(sobran), border=True)
    filas(registros(plan), _fila_conteo)
    motivo = st.text_input("Motivo", value="Toma de inventario", key="toma_motivo")
    if st.button(f"Guardar {len(plan)} ajustes", type="primary", icon=":material/save:"):
        n = ejecutar(lambda: centro.aplicar_conteo(ctx.store, conteos, motivo, rol=ctx.rol))
        if n:
            st.session_state[_TOMA] = {}
            st.toast(f"Toma de inventario guardada: {n} productos ajustados")
            st.rerun()


_TOMA = "toma_contados"
_TOMA_PAGINA = 12


def _anotar(sku: str) -> None:
    st.session_state[_TOMA][sku] = int(st.session_state[f"toma_{sku}"])


def _cajas_toma(productos: list[dict], contados: dict[str, int]) -> None:
    """Una caja por producto con su casilla «Contado». Lo escrito se guarda aunque cambie de página o filtro."""
    if not productos:
        st.info("Ningún producto con esos filtros.")
        return
    n = min(len(productos), st.session_state.get("vermas_toma", _TOMA_PAGINA))
    with st.container(horizontal=True, gap="small"):
        for r in productos[:n]:
            sku, sistema = r["sku"], int(r["stock"])
            contado = contados.get(sku, sistema)
            with st.container(border=True, key=f"caja_toma_{sku}"):
                dif = contado - sistema
                ets = [] if dif == 0 else [(f"{'Sobran' if dif > 0 else 'Faltan'} {abs(dif)}", INFO if dif > 0 else PELIGRO)]
                st.markdown(html_tarjeta(Tarjeta(r["nombre"], f"{r['presentacion']} · {sku}", etiquetas=ets,
                                                 cifra=("sistema", sistema)))
                            .replace('class="lq-tj"', 'class="lq-tj lq-tj-plana"', 1), unsafe_allow_html=True)
                st.number_input("Contado", min_value=0, max_value=100000, step=1, value=contado, key=f"toma_{sku}",
                                on_change=_anotar, args=(sku,))
    st.caption(f"Mostrando {n} de {len(productos)}")
    c1, c2 = st.columns(2)
    if n < len(productos):
        faltan = len(productos) - n
        if c1.button(f"Ver {min(faltan, _TOMA_PAGINA)} más (quedan {faltan})", icon=":material/expand_more:",
                     width="stretch", key="btn_vermas_toma"):
            st.session_state["vermas_toma"] = n + _TOMA_PAGINA
            st.rerun(scope="fragment")
    if contados:
        c2.button("Borrar lo contado", icon=":material/restart_alt:", width="stretch", key="toma_borrar",
                  on_click=_borrar_toma)


def _borrar_toma() -> None:
    contados = st.session_state.get(_TOMA, {})
    for sku in contados:
        st.session_state.pop(f"toma_{sku}", None)
    st.session_state[_TOMA] = {}


def _fila_conteo(r: dict) -> Fila:
    dif = int(r["diferencia"])
    return Fila(r["nombre"], f"Sistema {int(r['sistema'])} · contado {int(r['contado'])}", f"{dif:+d}",
                cop(r["valor_diferencia"]), etiqueta=("Sobran", INFO) if dif > 0 else ("Faltan", PELIGRO))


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
    tarjetas(registros(plan), _tarjeta_precio, "precios", por_pagina=12)
    if st.button(f"Guardar precios nuevos ({len(cambian)})", type="primary", icon=":material/save:",
                 disabled=cambian.empty):
        n = ejecutar(lambda: centro.aplicar_precios(ctx.store, plan, rol=ctx.rol))
        if n:
            st.toast(f"Precios actualizados en {n} productos")
            st.rerun()


def _tarjeta_precio(r: dict) -> Tarjeta:
    ets = []
    if int(r["precio_nuevo"]) == int(r["precio_actual"]):
        ets.append(("Sin cambio", NEUTRO))
    if int(r["margen_nuevo"]) < centro.MARGEN_BAJO_PCT:
        ets.append(("Margen bajo", AVISO))
    datos = [("Precio hoy", cop(r["precio_actual"])), ("Costo", cop(r["costo"])),
             ("Margen hoy", f"{int(r['margen_actual'])} %"), ("Margen nuevo", f"{int(r['margen_nuevo'])} %")]
    if int(r["paquete_actual"]) or int(r["paquete_nuevo"]):
        datos += [("Paquete hoy", cop(r["paquete_actual"])), ("Paquete nuevo", cop(r["paquete_nuevo"]))]
    return Tarjeta(r["nombre"], f"{r['categoria']} · {r['sku']}", etiquetas=ets,
                   cifra=("precio nuevo", cop(r["precio_nuevo"])), datos=datos)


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
    tarjetas(registros(ped), lambda r: tarjeta_pedido(r, cop), "pedido_centro", por_pagina=12)
    proveedor = st.text_input("Nombre del proveedor (opcional)", key="ped_prov")
    texto = centro.texto_pedido(ped, ctx.cfg.get("negocio.nombre", ""), hoy, proveedor)
    st.code(texto, language=None)
    st.caption("Toque el ícono de copiar arriba a la derecha del recuadro y péguelo en el chat del proveedor.")
    st.download_button("Descargar pedido en Excel", lambda: _excel(ped, "pedido"), "pedido_proveedor.xlsx",
                       icon=":material/download:")

