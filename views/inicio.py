"""Hoy: qué se vendió, qué hay y qué pedir."""
from __future__ import annotations

from datetime import timedelta

import streamlit as st

from core import analisis, caja, demo, schema
from core.inventario import CLAVE_PRECIOS_EJEMPLO, ResumenAgotados, resumen_agotados
from core.timeutil import hora_colombiana, local_date, now_utc
from views.contexto import Ctx, cop, ejecutar, inventario, pedido
from views.tarjetas import NEUTRO, PELIGRO, Fila, decimal1, filas, html_etiquetas, registros
from views.ui import encabezado, fila_metricas

# Categorías que se ven como etiqueta en el aviso de agotados; el resto se resume en «y N más».
_MAX_CATEGORIAS = 8


def render(ctx: Ctx) -> None:
    ahora = now_utc()
    hoy = local_date(ahora)
    encabezado("Hoy", f"{hora_colombiana(ahora)} · hora de Colombia",
               "Datos de demostración" if ctx.es_demo else ctx.cfg.get("negocio.ciudad", ""))

    productos = ctx.store.tabla(schema.PRODUCTOS)
    if productos.empty:
        st.info("La base está vacía. Puede cargar la demostración para mostrar el programa, o cargar el "
                "inventario real en Inventario → Carga masiva.")
        if st.button("Cargar datos de demostración", type="primary"):
            if ejecutar(lambda: demo.cargar_demo(ctx.store) or True, "Demostración cargada"):
                st.rerun()
        return

    _avisos_puesta_en_marcha(ctx)

    d = ctx.store.memo(f"hoy_{hoy}", lambda: _cifras_del_dia(ctx, hoy))
    k_hoy, k_ant = d["k_hoy"], d["k_ant"]

    c1 = c2 = c3 = fila_metricas("hoy")
    c1.metric("Ventas de hoy", cop(k_hoy.ventas), delta=cop(k_hoy.ventas - k_ant.ventas), delta_arrow="auto",
              border=True)
    c2.metric("Cuántas ventas", k_hoy.num_ventas, delta=k_hoy.num_ventas - k_ant.num_ventas, border=True)
    c3.metric("En efectivo", cop(d["efectivo"]), border=True)
    st.caption(f"Ticket promedio: **{cop(k_hoy.ticket_promedio)}** · Las flechas comparan con el mismo día de la "
               "semana pasada · «En efectivo» no incluye la base de caja.")

    izq, der = st.columns([1.1, 1], gap="large")
    with izq:
        _ventas_de_hoy(d)
    with der:
        _inventario(ctx, hoy.isoformat())


def _cifras_del_dia(ctx: Ctx, hoy) -> dict:
    """Lo que la pantalla calcula sobre las ventas, una sola vez por versión de la base."""
    ventas = ctx.store.tabla(schema.VENTAS)
    items = ctx.store.tabla(schema.VENTA_ITEMS)
    v_hoy, i_hoy = analisis.filtrar(ventas, items, hoy, hoy)
    mismo_dia = hoy - timedelta(days=7)
    v_ant, i_ant = analisis.filtrar(ventas, items, mismo_dia, mismo_dia)
    return {
        "k_hoy": analisis.kpis(v_hoy, i_hoy),
        "k_ant": analisis.kpis(v_ant, i_ant),
        "efectivo": caja.resumen_dia(ventas, hoy).efectivo,
        "top": analisis.top_productos(i_hoy, 8),
        "medios": analisis.por_medio(v_hoy),
    }


def _ventas_de_hoy(d: dict) -> None:
    st.subheader("Lo más vendido hoy", anchor=False)
    if d["top"].empty:
        st.info("Todavía no hay ventas hoy. Vaya a **Vender** para registrar la primera.", icon=":material/info:")
        return
    filas(registros(d["top"]), lambda r: Fila(r["nombre"], f"{int(r['unidades'])} und.", cop(r["ventas"])))
    if not d["medios"].empty:
        st.subheader("Ventas por medio de pago", anchor=False)
        filas(registros(d["medios"]), lambda r: Fila(str(r["medio_pago"]).capitalize(), _n_ventas(r["num"]),
                                                     cop(r["ventas"])))


def _inventario(ctx: Ctx, hoy: str) -> None:
    st.subheader("Inventario", anchor=False)
    inv = inventario(ctx)
    ag: ResumenAgotados = ctx.store.memo(
        f"agotados_{hoy}", lambda: resumen_agotados(inv, ctx.store.tabla(schema.MOVIMIENTOS)))
    a1 = a2 = fila_metricas("alertas")
    a1.metric("Agotados", ag.total, border=True, help="Productos activos que el programa tiene en 0 unidades.")
    a2.metric("Bajo el mínimo", int((inv["estado"] == "Bajo mínimo").sum()), border=True)

    if ag.total:
        _aviso_agotados(ctx, ag)
    else:
        st.success("No hay productos agotados.", icon=":material/check_circle:")

    ped = pedido(ctx)
    st.subheader("Qué pedir primero", anchor=False)
    if ped.empty:
        st.caption("Con las ventas de los últimos 14 días y los mínimos de cada producto, no hace falta pedir nada "
                   "todavía.")
        return
    primero = ped.sort_values(["venta_diaria", "pedir_unidades"], ascending=False).head(6)
    filas(registros(primero), lambda r: Fila(
        r["nombre"], f"Hay {int(r['stock'])} · vende {decimal1(r['venta_diaria'])} al día",
        f"Pedir {int(r['pedir_unidades'])}"))
    _ir(ctx, "centro", f"Armar el pedido completo ({len(ped)})", ":material/local_shipping:",
        {"centro_tab": "Pedido al proveedor"})


def _aviso_agotados(ctx: Ctx, ag: ResumenAgotados) -> None:
    """Cuántos hay y en qué categorías, en un recuadro corto (no la lista de todos los nombres)."""
    cats = ag.por_categoria[:_MAX_CATEGORIAS]
    chips = html_etiquetas([(f"{c} · {n}", PELIGRO) for c, n in cats])
    resto = len(ag.por_categoria) - len(cats)
    if resto:
        chips += html_etiquetas([(f"y {resto} categorías más", NEUTRO)])
    st.html(
        '<div class="lq-aviso">'
        f'<div class="lq-aviso-tit"><b>{ag.total}</b> productos en cero '
        f'<span>de {ag.activos} activos · por categoría</span></div>'
        f'<div class="lq-tj-ets">{chips}</div></div>'
    )
    if ag.urgentes:
        st.markdown(f"**Se venden y no hay** · últimos {ag.dias} días")
        filas(ag.urgentes, lambda u: Fila(u[0], valor=f"{u[1]} und.", valor_detalle="vendidas"))
    if ag.parece_sin_contar:
        st.caption(f"Son {ag.total} de {ag.activos}: lo más probable es que esos productos todavía no "
                   "se hayan contado. Cuente por categoría en **Inventario → Conteo** y el número baja solo.")
    c1, c2 = st.columns(2)
    with c1:
        _ir(ctx, "inventario", "Ver agotados", ":material/inventory_2:",
            {"inv_tab": "Existencias", "exist_estados": ["Agotado"]})
    with c2:
        _ir(ctx, "inventario", "Contar productos", ":material/fact_check:", {"inv_tab": "Conteo"})


def _ir(ctx: Ctx, pantalla: str, texto: str, icono: str, estado: dict | None = None) -> None:
    """Botón que abre otra pantalla ya en la pestaña y con el filtro que hacen falta."""
    pagina = ctx.paginas.get(pantalla)
    if pagina is None:  # el perfil no tiene esa pantalla (o la vista se prueba suelta)
        return
    if st.button(texto, icon=icono, width="stretch", key=f"ir_{pantalla}_{icono}"):
        st.session_state.update(estado or {})
        st.switch_page(pagina)


def _n_ventas(n) -> str:
    n = int(n)
    return f"{n} venta" if n == 1 else f"{n} ventas"


def _avisos_puesta_en_marcha(ctx: Ctx) -> None:
    if ctx.cfg.get(CLAVE_PRECIOS_EJEMPLO) == "si":
        st.warning("Los precios y costos del catálogo todavía son los de ejemplo. Vaya a Inventario → Carga "
                   "masiva, descargue «mis productos actuales», corrija precios, costos y conteo, y súbala.",
                   icon=":material/sell:")
