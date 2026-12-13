"""Hoy: qué se vendió, qué hay y qué pedir."""
from __future__ import annotations

from datetime import timedelta

import streamlit as st

from core import analisis, caja, demo, schema
from core.inventario import CLAVE_PRECIOS_EJEMPLO
from core.timeutil import hora_colombiana, local_date, now_utc
from views.contexto import Ctx, con_pesos, cop, ejecutar, inventario, pedido
from views.ui import encabezado, fila_metricas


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

    _avisos_puesta_en_marcha(ctx, productos, hoy)

    ventas = ctx.store.tabla(schema.VENTAS)
    items = ctx.store.tabla(schema.VENTA_ITEMS)

    r = caja.resumen_dia(ventas, hoy)
    v_hoy, i_hoy = analisis.filtrar(ventas, items, hoy, hoy)
    k_hoy = analisis.kpis(v_hoy, i_hoy)
    mismo_dia = hoy - timedelta(days=7)
    v_ant, i_ant = analisis.filtrar(ventas, items, mismo_dia, mismo_dia)
    k_ant = analisis.kpis(v_ant, i_ant)

    c1 = c2 = c3 = fila_metricas("hoy")
    c1.metric("Ventas de hoy", cop(k_hoy.ventas), delta=cop(k_hoy.ventas - k_ant.ventas), delta_arrow="auto",
              border=True)
    c2.metric("Cuántas ventas", k_hoy.num_ventas, delta=k_hoy.num_ventas - k_ant.num_ventas, border=True)
    c3.metric("En efectivo", cop(r.efectivo), border=True)
    st.caption(f"Ticket promedio: **{cop(k_hoy.ticket_promedio)}** · Las flechas comparan con el mismo día de la "
               "semana pasada · «En efectivo» no incluye la base de caja.")

    inv = inventario(ctx)
    pedido_df = pedido(ctx)
    agotados = inv[inv["estado"] == "Agotado"]
    bajos = inv[inv["estado"] == "Bajo mínimo"]

    izq, der = st.columns([1.1, 1])
    with izq:
        st.subheader("Lo más vendido hoy", anchor=False)
        top = analisis.top_productos(i_hoy, 8)
        if top.empty:
            st.info("Todavía no hay ventas hoy. Vaya a **Vender** para registrar la primera.")
        else:
            st.dataframe(
                con_pesos(top[["nombre", "unidades", "ventas"]], "ventas"),
                hide_index=True,
                width="stretch",
                column_config={"nombre": st.column_config.TextColumn("Producto", width="medium"),
                               "unidades": st.column_config.NumberColumn("Und.", width="small"),
                               "ventas": st.column_config.TextColumn("Ventas", width="small")},
            )
        st.subheader("Ventas por medio de pago", anchor=False)
        st.dataframe(
            con_pesos(analisis.por_medio(v_hoy), "ventas"),
            hide_index=True,
            width="stretch",
            column_config={"medio_pago": "Medio de pago", "ventas": "Valor", "num": "Ventas"},
        )
    with der:
        st.subheader("Alertas de inventario", anchor=False)
        a1 = a2 = fila_metricas("alertas")
        a1.metric("Agotados", len(agotados), border=True)
        a2.metric("Bajo el mínimo", len(bajos), border=True)
        if not agotados.empty:
            st.error("Agotados: " + ", ".join(agotados["nombre"] + " · " + agotados["presentacion"]))
        st.subheader("Qué pedir", anchor=False)
        if pedido_df.empty:
            st.success("Todo está por encima del mínimo.")
        else:
            st.dataframe(
                pedido_df[["nombre", "stock", "pedir_unidades"]].head(10),
                hide_index=True,
                width="stretch",
                column_config={
                    "nombre": st.column_config.TextColumn("Producto", width="medium"),
                    "stock": st.column_config.NumberColumn("Hay", width="small"),
                    "pedir_unidades": st.column_config.NumberColumn("Pedir", width="small"),
                },
            )
            st.caption(f"Pedido completo ({len(pedido_df)} productos) en Inventario → Qué pedir.")


def _avisos_puesta_en_marcha(ctx: Ctx, productos, hoy) -> None:
    if ctx.cfg.get(CLAVE_PRECIOS_EJEMPLO) == "si":
        st.warning("Los precios y costos del catálogo todavía son los de ejemplo. Vaya a Inventario → Carga "
                   "masiva, descargue «mis productos actuales», corrija precios, costos y conteo, y súbala.",
                   icon=":material/sell:")
