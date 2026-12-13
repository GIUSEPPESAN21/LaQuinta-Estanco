"""Cuadre de caja del día."""
from __future__ import annotations

import streamlit as st

from core import caja, schema
from core.money import DineroInvalidoError, parse_pesos
from core.timeutil import local_date, now_utc
from views.contexto import Ctx, con_pesos, cop, ejecutar
from views.ui import encabezado


def render(ctx: Ctx) -> None:
    encabezado("Cuadre de caja", "Base + ventas en efectivo frente a lo contado")
    hoy = local_date(now_utc())
    dia = st.date_input("Día", value=hoy, max_value=hoy, format="DD/MM/YYYY")
    r = caja.resumen_dia(ctx.store.tabla(schema.VENTAS), dia)

    c1, c2, c3 = st.columns(3)
    c1.metric("Vendido en el día", cop(r.total), border=True)
    c2.metric("Ventas", r.num_ventas, border=True)
    c3.metric("Anuladas", r.anuladas, border=True)
    st.dataframe(
        [{"Medio de pago": m, "Valor": cop(v)} for m, v in r.por_medio.items()],
        hide_index=True,
        width="stretch",
    )

    cierres = ctx.store.tabla(schema.CIERRES_CAJA)
    ya = cierres[cierres["fecha_local"] == dia.isoformat()]
    if not ya.empty:
        f = ya.iloc[0]
        st.success(f"La caja de este día ya se cerró. Diferencia: {cop(int(f['diferencia']))}.")
    else:
        st.subheader("Cerrar la caja", anchor=False)
        with st.form("cierre"):
            a, b = st.columns(2)
            base_txt = a.text_input("Base con la que abrió (sencillo)", value=ctx.cfg.get("caja.base_inicial", "0"))
            contado_txt = b.text_input("Efectivo contado al cerrar", value="0")
            nota = st.text_input("Observaciones (opcional)")
            enviar = st.form_submit_button("Cerrar caja", type="primary")
        try:
            base, contado = parse_pesos(base_txt or "0"), parse_pesos(contado_txt or "0")
        except DineroInvalidoError:
            st.error("Escriba los valores en pesos, sin decimales.")
            return
        esperado = base + r.efectivo
        st.markdown(f"Efectivo esperado: base {cop(base)} + ventas en efectivo {cop(r.efectivo)} = **{cop(esperado)}**")
        if contado:
            dif = contado - esperado
            (st.success if dif == 0 else st.warning)(
                "La caja cuadra." if dif == 0 else f"{'Sobran' if dif > 0 else 'Faltan'} {cop(abs(dif))}."
            )
        if enviar and ejecutar(lambda: caja.cerrar_caja(ctx.store, dia, base, contado, nota, rol=ctx.rol), "Caja cerrada"):
            st.rerun()

    if not cierres.empty:
        st.subheader("Cierres anteriores", anchor=False)
        st.dataframe(
            con_pesos(cierres.sort_values("fecha_local", ascending=False)[
                ["fecha_local", "base_inicial", "ventas_efectivo", "efectivo_esperado", "efectivo_contado",
                 "diferencia", "ventas_otros_medios", "num_ventas", "nota"]
            ], "base_inicial", "ventas_efectivo", "efectivo_esperado", "efectivo_contado", "diferencia",
                "ventas_otros_medios"),
            hide_index=True,
            width="stretch",
            column_config={"fecha_local": "Día", "base_inicial": "Base", "ventas_efectivo": "Ventas efectivo",
                           "efectivo_esperado": "Esperado", "efectivo_contado": "Contado",
                           "diferencia": "Diferencia", "ventas_otros_medios": "Otros medios",
                           "num_ventas": "Ventas", "nota": "Nota"},
        )
