"""Historial de ventas, detalle, recibo y anulación."""
from __future__ import annotations

from datetime import timedelta

import streamlit as st

from core import schema
from core.timeutil import local_date, now_utc
from core.ventas import anular_venta, enlace_whatsapp, recibo_texto
from views.contexto import Ctx, con_pesos, cop, ejecutar
from views.ui import encabezado, fila_metricas


def render(ctx: Ctx) -> None:
    encabezado("Ventas", "Historial, recibos y anulaciones")
    hoy = local_date(now_utc())
    c1, c2, c3 = st.columns([1.2, 1, 1])
    rango = c1.date_input("Fechas", value=(hoy - timedelta(days=6), hoy), max_value=hoy, format="DD/MM/YYYY")
    if not isinstance(rango, tuple) or len(rango) != 2:
        st.info("Elija la fecha final.")
        return
    desde, hasta = rango
    medios = c2.multiselect("Medio de pago", schema.MEDIOS_PAGO, placeholder="Todos")
    estado = c3.segmented_control("Estado", ["Activas", "Anuladas", "Todas"], default="Activas")

    ventas = ctx.store.tabla(schema.VENTAS)
    v = ventas[(ventas["fecha_local"] >= desde.isoformat()) & (ventas["fecha_local"] <= hasta.isoformat())]
    if medios:
        v = v[v["medio_pago"].isin(medios)]
    if estado == "Activas":
        v = v[v["estado"] == "activa"]
    elif estado == "Anuladas":
        v = v[v["estado"] == "anulada"]
    v = v.sort_values("id", ascending=False)

    activas = v[v["estado"] == "activa"]
    m1 = m2 = m3 = fila_metricas("ventas")
    m1.metric("Total", cop(int(activas["total"].sum())), border=True)
    m2.metric("Ventas", len(activas), border=True)
    m3.metric("Descuentos", cop(int(activas["descuento"].sum())), border=True)

    cols = ["id", "fecha_local", "hora_local", "total", "descuento", "medio_pago", "estado"]
    sel = st.dataframe(
        con_pesos(v[cols], "total", "descuento"),
        hide_index=True,
        width="stretch",
        height=380,
        on_select="rerun",
        selection_mode="single-row",
        column_config={
            "id": st.column_config.NumberColumn("N.º", format="V-%d"),
            "fecha_local": "Fecha",
            "hora_local": "Hora",
            "total": "Total",
            "descuento": "Descuento",
            "medio_pago": "Medio de pago",
            "estado": "Estado",
        },
    )
    filas = sel.selection.rows if sel else []
    if not filas:
        st.caption("Toque una venta para ver el detalle, reenviar el recibo o anularla.")
        return
    venta = v.iloc[filas[0]].to_dict()
    items = ctx.store.tabla(schema.VENTA_ITEMS)
    items = items[items["venta_id"] == venta["id"]]
    st.subheader(f"Venta V-{venta['id']}", anchor=False)
    d1, d2 = st.columns([1.3, 1])
    with d1:
        st.dataframe(
            con_pesos(items[["nombre", "modo", "cantidad", "unidades", "precio_unitario", "total_linea"]],
                      "precio_unitario", "total_linea"),
            hide_index=True,
            width="stretch",
            column_config={"nombre": "Producto", "modo": "Por", "cantidad": "Cant.", "unidades": "Unidades",
                           "precio_unitario": "Precio", "total_linea": "Total"},
        )
        texto = recibo_texto(venta, items, ctx.cfg)
        st.link_button("Reenviar recibo por WhatsApp", enlace_whatsapp(texto), icon=":material/send:")
    with d2:
        if venta["estado"] == "anulada":
            st.error(f"Anulada. Motivo: {venta['motivo_anulacion']}")
            return
        with st.form(f"anular_{venta['id']}"):
            st.markdown("**Anular venta** (devuelve los productos al inventario)")
            motivo = st.text_input("Motivo", placeholder="Ej.: se registró dos veces")
            if st.form_submit_button("Anular", type="primary"):
                if ejecutar(lambda: anular_venta(ctx.store, int(venta["id"]), motivo, rol=ctx.rol) or True, "Venta anulada"):
                    st.rerun()
