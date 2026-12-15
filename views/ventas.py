"""Historial de ventas, detalle, recibo y anulación."""
from __future__ import annotations

from datetime import timedelta

import streamlit as st

from core import schema
from core.timeutil import local_date, now_utc
from core.ventas import anular_venta, enlace_whatsapp, recibo_texto
from views.contexto import Ctx, cop, ejecutar
from views.tarjetas import AVISO, INFO, NEUTRO, PELIGRO, Fila, Tarjeta, fecha_corta, filas, html_tarjeta, registros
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

    if v.empty:
        st.info("No hay ventas con esos filtros.")
        return
    st.caption("Toque «Ver» en una venta para ver el detalle, reenviar el recibo o anularla.")
    _lista(ctx, registros(v))


_POR_PAGINA = 12


def _lista(ctx: Ctx, ventas: list[dict]) -> None:
    clave = "vermas_ventas"
    n = min(len(ventas), st.session_state.get(clave, _POR_PAGINA))
    with st.container(horizontal=True, gap="small"):
        for venta in ventas[:n]:
            with st.container(border=True, key=f"caja_venta_{int(venta['id'])}"):
                st.markdown(html_venta(venta), unsafe_allow_html=True)
                if st.button("Ver", key=f"ver_venta_{int(venta['id'])}", icon=":material/receipt_long:",
                             width="stretch"):
                    _detalle(ctx, venta)
    if len(ventas) > _POR_PAGINA:
        st.caption(f"Mostrando {n} de {len(ventas)}")
    if n < len(ventas):
        faltan = len(ventas) - n
        if st.button(f"Ver {min(faltan, _POR_PAGINA)} más (quedan {faltan})", icon=":material/expand_more:",
                     width="stretch", key="btn_vermas_ventas"):
            st.session_state[clave] = n + _POR_PAGINA
            st.rerun()


def html_venta(venta: dict) -> str:
    """Encabezado de la tarjeta de una venta: número, fecha, total y etiquetas."""
    ets = [(str(venta["medio_pago"]).capitalize(), INFO)]
    if venta["estado"] == "anulada":
        ets.append(("Anulada", PELIGRO))
    if int(venta["descuento"]):
        ets.append((f"Descuento {cop(venta['descuento'])}", AVISO))
    if venta.get("vendedor"):
        ets.append((str(venta["vendedor"]), NEUTRO))
    t = Tarjeta(f"V-{int(venta['id'])}", f"{fecha_corta(venta['fecha_local'])} · {venta['hora_local']}",
                etiquetas=ets, cifra=("total", cop(venta["total"])))
    return html_tarjeta(t).replace('class="lq-tj"', 'class="lq-tj lq-tj-plana"', 1)


@st.dialog("Detalle de la venta", width="medium")
def _detalle(ctx: Ctx, venta: dict) -> None:
    items = ctx.store.tabla(schema.VENTA_ITEMS)
    items = items[items["venta_id"] == venta["id"]]
    st.markdown(html_venta(venta), unsafe_allow_html=True)
    filas(registros(items), _fila_item)
    texto = recibo_texto(venta, items, ctx.cfg)
    st.link_button("Reenviar recibo por WhatsApp", enlace_whatsapp(texto), icon=":material/send:", width="stretch")
    if venta["estado"] == "anulada":
        st.error(f"Anulada. Motivo: {venta['motivo_anulacion']}")
        return
    with st.form(f"anular_{venta['id']}"):
        st.markdown("**Anular venta** (devuelve los productos al inventario)")
        motivo = st.text_input("Motivo", placeholder="Ej.: se registró dos veces")
        if st.form_submit_button("Anular", type="primary"):
            if ejecutar(lambda: anular_venta(ctx.store, int(venta["id"]), motivo, rol=ctx.rol) or True, "Venta anulada"):
                st.rerun()


def _fila_item(i: dict) -> Fila:
    cant, und = int(i["cantidad"]), int(i["unidades"])
    por = f"{cant} paq. · {und} und." if i["modo"] == "paquete" else f"{und} und."
    return Fila(i["nombre"], f"{por} · {cop(i['precio_unitario'])} c/u", cop(i["total_linea"]))
