"""Novedades: el administrador revisa lo que reportan los vendedores y cuánto vendió cada uno."""
from __future__ import annotations

from datetime import timedelta

import streamlit as st

from core import metas, schema, usuarios
from core import novedades as nov
from core.permisos import CONFIGURAR_NEGOCIO, VENDEDOR, puede
from core.timeutil import local_date, now_utc
from views.contexto import Ctx, cop, ejecutar
from views.mis_ventas import NOMBRE_ESTADO, TONO_ESTADO, titulo_aviso
from views.tarjetas import AVISO, INFO, OK, PELIGRO, Fila, Tarjeta, filas, html_tarjeta, registros
from views.ui import encabezado, fila_metricas

_TONO_TIPO = {nov.FALTANTE: AVISO, nov.NOTA: INFO, nov.ANULACION: PELIGRO}


def render(ctx: Ctx) -> None:
    encabezado("Novedades", "Lo que reportan los vendedores y cuánto vendió cada uno")
    hoy = local_date(now_utc())
    novedades = ctx.store.tabla(schema.NOVEDADES)
    pend = nov.pendientes(novedades)

    m1 = m2 = m3 = fila_metricas("novedades")
    m1.metric("Por revisar", len(pend), border=True)
    m2.metric("Anulaciones pedidas", int((pend["tipo"] == nov.ANULACION).sum()), border=True)
    m3.metric("Faltantes avisados", int((pend["tipo"] == nov.FALTANTE).sum()), border=True)

    t1, t2, t3 = st.tabs([f"Por revisar ({len(pend)})", "Ventas por vendedor", "Historial"])
    with t1:
        if pend.empty:
            st.success("No hay avisos pendientes.", icon=":material/task_alt:")
        else:
            with st.container(horizontal=True, gap="small"):
                for n in registros(pend):
                    _tarjeta_pendiente(ctx, n)
    with t2:
        _por_vendedor(ctx, hoy)
    with t3:
        hist = nov.historial(novedades, hoy - timedelta(days=6), hoy)
        st.caption("Últimos 7 días.")
        if hist.empty:
            st.caption("Sin avisos resueltos en estos días.")
        else:
            filas(registros(hist), lambda n: _fila_historial(ctx, n), clave="hist_novedades", por_pagina=20)


def _tarjeta_pendiente(ctx: Ctx, n: dict) -> None:
    nid = int(n["id"])
    datos = [("Quién", n["usuario"]), ("Cuándo", f"{n['fecha_local'][8:10]}/{n['fecha_local'][5:7]} {n['hora_local']}")]
    if n["tipo"] == nov.ANULACION:
        datos += _datos_venta(ctx, int(n["venta_id"]))
    t = Tarjeta(titulo_aviso(ctx, n), f"N-{nid}", etiquetas=[(n["tipo"], _TONO_TIPO.get(n["tipo"], INFO))],
                datos=datos, nota=str(n["texto"]))
    with st.container(border=True, key=f"caja_novedad_{nid}"):
        st.markdown(html_tarjeta(t).replace('class="lq-tj"', 'class="lq-tj lq-tj-plana"', 1),
                    unsafe_allow_html=True)
        if n["tipo"] == nov.ANULACION:
            respuesta = st.text_input("Respuesta para el vendedor (opcional)", key=f"resp_{nid}")
            fila = st.container(horizontal=True, gap="small", wrap=False)
            if fila.button("Anular venta", key=f"aprobar_{nid}", type="primary", width="stretch",
                           icon=":material/undo:"):
                _resolver(ctx, nid, True, respuesta, "Venta anulada y productos devueltos al inventario")
            if fila.button("Rechazar", key=f"rechazar_{nid}", width="stretch"):
                _resolver(ctx, nid, False, respuesta, "Anulación rechazada")
        elif st.button("Marcar como visto", key=f"visto_{nid}", width="stretch", icon=":material/done:"):
            _resolver(ctx, nid, True, "", "Aviso marcado como visto")


def _datos_venta(ctx: Ctx, venta_id: int) -> list[tuple[str, object]]:
    v = ctx.store.tabla(schema.VENTAS)
    fila = v[v["id"] == venta_id]
    if fila.empty:
        return []
    venta = fila.iloc[0]
    return [("Total", cop(venta["total"])), ("Pago", venta["medio_pago"]), ("Hora venta", venta["hora_local"])]


def _resolver(ctx: Ctx, nid: int, aprobar: bool, respuesta: str, exito: str) -> None:
    if ejecutar(lambda: nov.resolver(ctx.store, nid, aprobar, respuesta, rol=ctx.rol, usuario=ctx.usuario) or True,
                exito):
        st.rerun()


def _por_vendedor(ctx: Ctx, hoy) -> None:
    dia = st.date_input("Día", value=hoy, max_value=hoy, format="DD/MM/YYYY", key="dia_vendedores")
    tabla = nov.por_vendedor(ctx.store.tabla(schema.VENTAS), dia)
    cfg = ctx.store.tabla(schema.CONFIG)
    if tabla.empty:
        st.info("No hay ventas ese día.")
    else:
        filas(registros(tabla), lambda r: _fila_vendedor(cfg, r))
        st.caption("Ventas activas (sin anuladas). Las ventas de antes de esta versión salen como «Sin registrar».")
    if puede(ctx.rol, CONFIGURAR_NEGOCIO):
        _form_metas(ctx, cfg)


def _fila_vendedor(cfg, r: dict) -> Fila:
    num = int(r["num"])
    detalle = f"{num} venta{'s' if num != 1 else ''}"
    if int(r["descuentos"]):
        detalle += f" · descuentos {cop(r['descuentos'])}"
    a = metas.avance(cfg, str(r["vendedor"]), int(r["total"]))
    etiqueta = None
    if a.tiene_meta:
        detalle += f" · meta {cop(a.meta)}"
        etiqueta = (f"{a.porcentaje} % de la meta", OK if a.cumplida else AVISO)
    return Fila(str(r["vendedor"]), detalle, cop(r["total"]), etiqueta=etiqueta)


def _form_metas(ctx: Ctx, cfg) -> None:
    gente = usuarios.lista(ctx.store)
    gente = gente[(gente["rol"] == VENDEDOR) & (gente["activo"].astype(int) == 1)]
    with st.expander("Metas diarias de los vendedores", icon=":material/flag:"):
        if gente.empty:
            st.caption("No hay vendedores activos.")
            return
        actuales = metas.metas(cfg)
        with st.form("form_metas", border=False):
            st.caption("Cuánto debería vender cada uno en un día. Déjela en 0 para no ponerle meta.")
            nuevas = {}
            for g in registros(gente):
                u = str(g["usuario"])
                nombre = f"{g['nombre']} ({u})" if g["nombre"] else u
                nuevas[u] = st.number_input(nombre, min_value=0, max_value=metas.MAXIMA, step=10_000,
                                            value=int(actuales.get(u, 0)), key=f"meta_{u}")
            if st.form_submit_button("Guardar metas", type="primary"):
                if ejecutar(lambda: metas.guardar_metas(ctx.store, nuevas, rol=ctx.rol) or True, "Metas guardadas"):
                    st.rerun()


def _fila_historial(ctx: Ctx, n: dict) -> Fila:
    estado = str(n["estado"])
    detalle = f"{n['usuario']} · {n['fecha_local'][8:10]}/{n['fecha_local'][5:7]} {n['hora_local']}"
    if n["texto"]:
        detalle += f" · {n['texto']}"
    if n["resuelto_por"]:
        detalle += f" · revisó {n['resuelto_por']}"
    if n["respuesta"]:
        detalle += f" · {n['respuesta']}"
    return Fila(titulo_aviso(ctx, n), detalle,
                etiqueta=(NOMBRE_ESTADO.get(estado, estado), TONO_ESTADO.get(estado, INFO)))
