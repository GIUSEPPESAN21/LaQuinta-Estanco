"""Mis ventas: lo que vendió el vendedor hoy y los avisos que le deja al administrador."""
from __future__ import annotations

from datetime import timedelta

import streamlit as st

from core import metas, schema
from core import novedades as nov
from core.inventario import etiqueta
from core.timeutil import hora_colombiana, local_date, now_utc
from core.ventas import enlace_whatsapp, recibo_texto
from views.contexto import Ctx, cop, ejecutar, productos_activos
from views.tarjetas import AVISO, INFO, NEUTRO, OK, PELIGRO, Fila, fecha_corta, filas, registros
from views.ui import encabezado, fila_metricas
from views.ventas import html_venta

TONO_ESTADO = {nov.PENDIENTE: AVISO, nov.RESUELTA: OK, nov.RECHAZADA: PELIGRO}
NOMBRE_ESTADO = {nov.PENDIENTE: "Esperando", nov.RESUELTA: "Resuelto", nov.RECHAZADA: "Rechazado"}


def render(ctx: Ctx) -> None:
    ahora = now_utc()
    hoy = local_date(ahora)
    encabezado("Mis ventas", f"{hora_colombiana(ahora)} · lo que vendió hoy y sus avisos")
    if not ctx.usuario:
        st.info("Entre con su propio usuario para ver sus ventas del día y dejar avisos.")
        return

    ventas = ctx.store.tabla(schema.VENTAS)
    novedades = ctx.store.tabla(schema.NOVEDADES)
    r = nov.resumen_vendedor(ventas, ctx.usuario, hoy)
    m1 = m2 = m3 = fila_metricas("mis_ventas")
    m1.metric("Vendí hoy", cop(r.total), border=True)
    m2.metric("Cuántas ventas", r.num_ventas, border=True)
    m3.metric("En efectivo", cop(r.efectivo), border=True)
    otros = [f"{m}: {cop(v)}" for m, v in sorted(r.por_medio.items()) if m != "Efectivo"]
    if otros or r.anuladas:
        partes = otros + ([f"{r.anuladas} anulada(s)"] if r.anuladas else [])
        st.caption(" · ".join(partes))
    _meta(ctx, r.total)

    notas = nov.notas_del_equipo(novedades, hoy)
    if not notas.empty:
        with st.expander(f"Notas del equipo ({len(notas)})", expanded=True, icon=":material/sticky_note_2:"):
            filas(registros(notas.head(10)), _fila_nota)

    mias = nov.del_usuario(novedades, ctx.usuario, hoy)
    t1, t2, t3 = st.tabs(["Mis ventas de hoy", "Avisar al administrador", f"Mis avisos ({len(mias)})"])
    with t1:
        _mis_ventas(ctx, ventas, novedades, hoy)
    with t2:
        _avisar(ctx)
    with t3:
        if mias.empty:
            st.caption("Hoy no ha dejado avisos.")
        else:
            filas(registros(mias), lambda n: _fila_aviso(ctx, n))


def _meta(ctx: Ctx, vendido: int) -> None:
    a = metas.avance(ctx.store.tabla(schema.CONFIG), ctx.usuario, vendido)
    if not a.tiene_meta:
        return
    if a.cumplida:
        texto = f"Meta de hoy {cop(a.meta)}: cumplida ({a.porcentaje} %)."
    else:
        texto = f"Meta de hoy {cop(a.meta)}: va en {a.porcentaje} %, le faltan {cop(a.falta)}."
    st.progress(a.fraccion, text=texto)


def _mis_ventas(ctx: Ctx, ventas, novedades, hoy) -> None:
    v = nov.ventas_del_vendedor(ventas, ctx.usuario, hoy)
    if v.empty:
        st.info("Todavía no ha registrado ventas hoy. Vaya a **Vender**.", icon=":material/point_of_sale:")
        return
    st.caption("Toque «Ver» para reenviar el recibo o pedir que se anule una venta.")
    with st.container(horizontal=True, gap="small"):
        for venta in registros(v.head(30)):
            vid = int(venta["id"])
            with st.container(border=True, key=f"caja_mv_{vid}"):
                st.markdown(html_venta(venta), unsafe_allow_html=True)
                if nov.anulacion_pedida(novedades, vid):
                    st.caption(":orange[Anulación pedida · espera al administrador]")
                if st.button("Ver", key=f"ver_mv_{vid}", icon=":material/receipt_long:", width="stretch"):
                    _detalle(ctx, venta)
    if len(v) > 30:
        st.caption(f"Mostrando las 30 más recientes de {len(v)}.")


@st.dialog("Mi venta", width="medium")
def _detalle(ctx: Ctx, venta: dict) -> None:
    vid = int(venta["id"])
    items = ctx.store.tabla(schema.VENTA_ITEMS)
    items = items[items["venta_id"] == vid]
    st.markdown(html_venta(venta), unsafe_allow_html=True)
    filas(registros(items), lambda i: Fila(i["nombre"], f"{int(i['unidades'])} und.", cop(i["total_linea"])))
    texto = recibo_texto(venta, items, ctx.cfg)
    st.link_button("Reenviar recibo por WhatsApp", enlace_whatsapp(texto), icon=":material/send:", width="stretch")
    if venta["estado"] == "anulada":
        st.error(f"Anulada. Motivo: {venta['motivo_anulacion']}")
        return
    if nov.anulacion_pedida(ctx.store.tabla(schema.NOVEDADES), vid):
        st.info("Ya pidió anular esta venta. El administrador la revisa en «Novedades».")
        return
    with st.form(f"pedir_anulacion_{vid}"):
        st.markdown("**Pedir anulación** · el administrador la aprueba y los productos vuelven al inventario")
        motivo = st.text_input("Motivo", placeholder="Ej.: el cliente cambió de producto, se cobró dos veces")
        if st.form_submit_button("Pedir anulación", type="primary"):
            hecho = ejecutar(lambda: nov.reportar(ctx.store, nov.ANULACION, motivo, venta_id=vid,
                                                     rol=ctx.rol, usuario=ctx.usuario),
                             "Anulación pedida al administrador")
            if hecho:
                st.rerun()


def _avisar(ctx: Ctx) -> None:
    clase = st.segmented_control("¿Qué quiere avisar?", ["Se está acabando un producto", "Nota para el equipo"],
                                 default="Se está acabando un producto", key="mv_clase")
    if clase == "Nota para el equipo":
        with st.form("mv_nota", clear_on_submit=True):
            texto = st.text_area("Nota", max_chars=nov.LARGO_TEXTO, height=90,
                                 placeholder="Ej.: se acabó el hielo · don Pedro encargó 2 Antioqueño para mañana")
            st.caption("La ven el administrador y los vendedores del siguiente nov.")
            if st.form_submit_button("Dejar nota", type="primary"):
                if ejecutar(lambda: nov.reportar(ctx.store, nov.NOTA, texto, rol=ctx.rol, usuario=ctx.usuario),
                            "Nota guardada"):
                    st.rerun()
        return
    if clase is None:
        return
    activos = productos_activos(ctx)
    opciones = {etiqueta(p["nombre"], p["presentacion"]): p["sku"] for p in registros(activos)}
    with st.form("mv_faltante", clear_on_submit=True):
        elegido = st.selectbox("Producto", list(opciones), index=None, placeholder="Escriba para buscar…")
        texto = st.text_input("Detalle (opcional)", placeholder="Ej.: quedan 2 en la nevera · un cliente lo pidió")
        if st.form_submit_button("Avisar", type="primary"):
            if ejecutar(lambda: nov.reportar(ctx.store, nov.FALTANTE, texto, sku=opciones.get(elegido, ""),
                                               rol=ctx.rol, usuario=ctx.usuario),
                        "Aviso enviado al administrador"):
                st.rerun()


def _nombre_producto(ctx: Ctx, sku: str) -> str:
    p = ctx.store.tabla(schema.PRODUCTOS)
    fila = p[p["sku"] == sku]
    return etiqueta(fila.iloc[0]["nombre"], fila.iloc[0]["presentacion"]) if not fila.empty else sku


def titulo_aviso(ctx: Ctx, n: dict) -> str:
    """Texto corto de un aviso, igual en «Mis ventas» y en «Novedades»."""
    if n["tipo"] == nov.FALTANTE:
        return f"Se acaba: {_nombre_producto(ctx, n['sku'])}"
    if n["tipo"] == nov.ANULACION:
        return f"Anular V-{int(n['venta_id'])}"
    return "Nota"


def _cuando(n: dict) -> str:
    hoy = local_date(now_utc())
    dia = str(n["fecha_local"])
    if dia == hoy.isoformat():
        return f"hoy {n['hora_local']}"
    if dia == (hoy - timedelta(days=1)).isoformat():
        return f"ayer {n['hora_local']}"
    return f"{fecha_corta(dia)} {n['hora_local']}"


def _fila_aviso(ctx: Ctx, n: dict) -> Fila:
    detalle = " · ".join(x for x in (_cuando(n), str(n["texto"])) if x)
    if n["respuesta"]:
        detalle += f" · Respuesta: {n['respuesta']}"
    estado = str(n["estado"])
    return Fila(titulo_aviso(ctx, n), detalle,
                etiqueta=(NOMBRE_ESTADO.get(estado, estado), TONO_ESTADO.get(estado, NEUTRO)))


def _fila_nota(n: dict) -> Fila:
    return Fila(str(n["texto"]), f"{n['usuario']} · {_cuando(n)}",
                etiqueta=("Vista", INFO) if n["estado"] != nov.PENDIENTE else None)
