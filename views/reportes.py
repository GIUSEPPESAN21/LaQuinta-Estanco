"""Reportes, gráficos, resumen con IA e informe en PDF."""
from __future__ import annotations

from datetime import date, timedelta

import plotly.express as px
import streamlit as st

from core import analisis, ia, reporte_pdf, schema
from core.timeutil import hora_colombiana, local_date, now_utc
from views.contexto import Ctx, cop, pedido, secreto
from views.tarjetas import Fila, filas, registros
from views.ui import encabezado, fila_metricas

_AZUL = "#1D4ED8"
_CFG = {"displayModeBar": False}


def _rango(hoy: date) -> tuple[date, date] | None:
    opciones = ["Hoy", "Últimos 7 días", "Este mes", "Últimos 30 días", "Personalizado"]
    elegido = st.segmented_control("Periodo", opciones, default="Últimos 7 días")
    if elegido == "Hoy":
        return hoy, hoy
    if elegido == "Este mes":
        return hoy.replace(day=1), hoy
    if elegido == "Últimos 30 días":
        return hoy - timedelta(days=29), hoy
    if elegido == "Personalizado":
        r = st.date_input("Fechas", value=(hoy - timedelta(days=13), hoy), max_value=hoy, format="DD/MM/YYYY")
        return tuple(r) if isinstance(r, tuple) and len(r) == 2 else None
    return hoy - timedelta(days=6), hoy


def _barras(df, x, y, titulo, horizontal=False):
    fig = px.bar(df, x=y if horizontal else x, y=x if horizontal else y, orientation="h" if horizontal else "v",
                 title=titulo, color_discrete_sequence=[_AZUL])
    fig.update_layout(margin=dict(l=10, r=10, t=44, b=10), height=360, font=dict(size=15), xaxis_title=None, yaxis_title=None,
                      separators=",.")
    eje = fig.update_xaxes if horizontal else fig.update_yaxes
    eje(tickprefix="$ ", tickformat=",d")
    fig.update_traces(hovertemplate="%{y}: $ %{x:,d}<extra></extra>" if horizontal
                      else "%{x}: $ %{y:,d}<extra></extra>")
    if horizontal:
        fig.update_yaxes(autorange="reversed")
    return fig


def render(ctx: Ctx) -> None:
    if secreto("GEMINI_API_KEY"):
        encabezado("Reportes e IA", "Cómo va el negocio, en números y en palabras")
    else:
        encabezado("Reportes", "Cómo va el negocio: ventas, utilidad, horas fuertes y productos estrella")
    ahora = now_utc()
    hoy = local_date(ahora)
    rango = _rango(hoy)
    if not rango:
        st.info("Elija la fecha final.")
        return
    desde, hasta = rango
    productos = ctx.store.tabla(schema.PRODUCTOS)

    def calcular():
        v, i = analisis.filtrar(ctx.store.tabla(schema.VENTAS), ctx.store.tabla(schema.VENTA_ITEMS), desde, hasta)
        horas = analisis.por_hora(v)
        dias = analisis.por_dia(v)
        return {
            "k": analisis.kpis(v, i),
            "dias": dias.assign(fecha_local=dias["fecha_local"].map(lambda f: f"{f[8:10]}/{f[5:7]}")),
            "horas": horas,
            "cats": analisis.por_categoria(i, productos),
            "top": analisis.top_productos(i, 10),
            "medios": analisis.por_medio(v),
        }

    r = ctx.store.memo(f"reporte_{desde}_{hasta}", calcular)
    k = r["k"]
    c = [fila_metricas("reportes")] * 4
    c[0].metric("Ventas", cop(k.ventas), delta=f"{k.num_ventas} ventas · {k.unidades} unidades", delta_color="off",
                delta_arrow="off", border=True)
    c[1].metric("Utilidad bruta", cop(k.utilidad_bruta), delta=f"margen {k.margen}", delta_color="off",
                delta_arrow="off", border=True)
    c[2].metric("Ticket promedio", cop(k.ticket_promedio), border=True)
    c[3].metric("Descuentos dados", cop(k.descuentos), border=True)

    if k.num_ventas == 0:
        st.info("No hay ventas en este periodo.")
        return

    dias, horas, cats, top, medios = r["dias"], r["horas"], r["cats"], r["top"], r["medios"]
    g1, g2 = st.columns(2)
    if len(dias) > 1:
        g1.plotly_chart(_barras(dias, "fecha_local", "ventas", "Ventas por día"), width="stretch", config=_CFG)
    else:
        g1.plotly_chart(_barras(medios, "medio_pago", "ventas", "Ventas por medio de pago"), width="stretch", config=_CFG)
    horas_txt = horas.assign(hora=horas["hora"].map(lambda h: f"{h:02d}:00"))
    g2.plotly_chart(_barras(horas_txt, "hora", "ventas", "¿A qué hora se vende más?"), width="stretch", config=_CFG)
    g3, g4 = st.columns(2)
    g3.plotly_chart(_barras(cats, "categoria", "ventas", "Ventas por categoría", horizontal=True), width="stretch", config=_CFG)
    g4.plotly_chart(_barras(top, "nombre", "ventas", "Productos más vendidos", horizontal=True), width="stretch", config=_CFG)

    st.subheader("Productos más vendidos", anchor=False)
    filas([(k + 1, x) for k, x in enumerate(registros(top))],
          lambda kx: Fila(f"{kx[0]}. {kx[1]['nombre']}", f"{int(kx[1]['unidades'])} und. · código {kx[1]['sku']}",
                          cop(kx[1]["ventas"]), f"utilidad {cop(kx[1]['utilidad'])}"))

    ped = pedido(ctx)
    resumen = analisis.resumen_local(k, top, horas, ped, desde, hasta)

    st.subheader("Resumen del periodo", anchor=False)
    clave_ia = secreto("GEMINI_API_KEY")
    clave_cache = f"ia_{desde}_{hasta}_{k.ventas}_{k.num_ventas}"
    # Sin clave de IA el botón no aparece: un botón apagado solo confunde.
    if clave_ia and st.button("Generar resumen con IA", icon=":material/auto_awesome:"):
        datos = analisis.datos_para_ia(k, top, horas, cats, ped)
        try:
            with st.spinner("La IA está leyendo sus números…"):
                st.session_state[clave_cache] = ia.resumen_gemini(
                    datos, clave_ia, secreto("GEMINI_MODEL", ia.MODELO_POR_DEFECTO)
                )
        except ia.IAError as exc:
            st.warning(f"No se pudo usar la IA ({exc}). Le muestro el resumen automático.")
    texto_ia = st.session_state.get(clave_cache)
    with st.container(border=True):
        if texto_ia:
            st.caption("Resumen generado con IA a partir de sus cifras")
            st.markdown(texto_ia)
        else:
            st.markdown(resumen)

    texto_final = texto_ia or resumen
    negocio = ctx.cfg.get("negocio.nombre", "Estanco")
    st.download_button(
        "Descargar informe en PDF",
        lambda: reporte_pdf.generar(negocio, desde, hasta, k, top, cats, medios, ped, texto_final,
                                    hora_colombiana(ahora)),
        f"informe_{desde}_{hasta}.pdf",
        mime="application/pdf",
        type="primary",
        icon=":material/picture_as_pdf:",
    )
