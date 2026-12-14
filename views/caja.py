"""Cuadre de caja del día."""
from __future__ import annotations

import streamlit as st

from core import caja, schema
from core.money import DineroInvalidoError, parse_pesos
from core.timeutil import local_date, now_utc
from views.contexto import Ctx, cop, ejecutar
from views.tarjetas import INFO, OK, PELIGRO, Fila, Tarjeta, fecha_corta, filas, registros, tarjetas
from views.ui import encabezado, fila_metricas


def render(ctx: Ctx) -> None:
    encabezado("Cuadre de caja", "Base + ventas en efectivo frente a lo contado")
    hoy = local_date(now_utc())
    dia = st.date_input("Día", value=hoy, max_value=hoy, format="DD/MM/YYYY")
    salidas = ctx.store.tabla(schema.SALIDAS_CAJA)
    r = caja.resumen_dia(ctx.store.tabla(schema.VENTAS), dia, salidas)

    c1 = c2 = c3 = c4 = fila_metricas("caja")
    c1.metric("Vendido en el día", cop(r.total), border=True)
    c2.metric("Ventas", r.num_ventas, border=True)
    c3.metric("Anuladas", r.anuladas, border=True)
    c4.metric("Salidas de efectivo", cop(r.salidas), border=True)
    filas(list(r.por_medio.items()), lambda mv: Fila(str(mv[0]).capitalize(), valor=cop(mv[1])))

    cierres = ctx.store.tabla(schema.CIERRES_CAJA)
    ya = cierres[cierres["fecha_local"] == dia.isoformat()]
    _salidas(ctx, salidas, dia, abierta=ya.empty and dia == hoy)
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
        esperado = r.esperado(base)
        menos = f" − salidas {cop(r.salidas)}" if r.salidas else ""
        st.markdown(f"Efectivo esperado: base {cop(base)} + ventas en efectivo {cop(r.efectivo)}{menos} = "
                    f"**{cop(esperado)}**")
        if contado:
            dif = contado - esperado
            (st.success if dif == 0 else st.warning)(
                "La caja cuadra." if dif == 0 else f"{'Sobran' if dif > 0 else 'Faltan'} {cop(abs(dif))}."
            )
        if enviar and ejecutar(lambda: caja.cerrar_caja(ctx.store, dia, base, contado, nota, rol=ctx.rol), "Caja cerrada"):
            st.rerun()

    if not cierres.empty:
        st.subheader("Cierres anteriores", anchor=False)
        tarjetas(registros(cierres.sort_values("fecha_local", ascending=False)), _tarjeta_cierre, "cierres",
                 por_pagina=6)


def _tarjeta_cierre(f) -> Tarjeta:
    dif = int(f["diferencia"])
    estado = ("Cuadra", OK) if dif == 0 else ((f"Sobran {cop(dif)}", INFO) if dif > 0 else (f"Faltan {cop(-dif)}", PELIGRO))
    n = int(f["num_ventas"])
    return Tarjeta(
        titulo=fecha_corta(f["fecha_local"]),
        subtitulo=f"{n} venta" if n == 1 else f"{n} ventas",
        cifra=("contado", cop(f["efectivo_contado"])),
        etiquetas=[estado],
        datos=[("Base", cop(f["base_inicial"])), ("Ventas en efectivo", cop(f["ventas_efectivo"])),
               ("Salidas", cop(f["salidas_efectivo"])), ("Esperado", cop(f["efectivo_esperado"])),
               ("Otros medios", cop(f["ventas_otros_medios"])), ("Diferencia", cop(dif))],
        nota=str(f.get("nota") or ""),
    )


def _salidas(ctx: Ctx, salidas, dia, abierta: bool) -> None:
    del_dia = salidas[salidas["fecha_local"] == dia.isoformat()]
    st.subheader("Salidas de efectivo", anchor=False)
    if abierta:
        st.caption("Plata que sale del cajón: pago a un proveedor, hielo, un domicilio o un retiro del dueño. "
                   "Se resta del efectivo esperado.")
        with st.form("salida", clear_on_submit=True):
            a, b = st.columns([1, 1.4])
            valor_txt = a.text_input("Valor", placeholder="Ej. 45000")
            concepto = b.selectbox("Concepto", schema.CONCEPTOS_SALIDA)
            nota = st.text_input("Detalle (obligatorio si es «Otro»)")
            if st.form_submit_button("Registrar salida", icon=":material/remove_circle:"):
                try:
                    valor = parse_pesos(valor_txt or "0")
                except DineroInvalidoError:
                    st.error("Escriba el valor en pesos, sin decimales.")
                else:
                    if ejecutar(lambda: caja.registrar_salida(ctx.store, valor, concepto, nota, rol=ctx.rol), "Salida registrada"):
                        st.rerun()
    if del_dia.empty:
        if not abierta:
            st.caption("No hubo salidas ese día.")
        return
    filas(registros(del_dia), lambda x: Fila(x["concepto"], " · ".join(t for t in (str(x["hora_local"]),
                                                                       str(x.get("nota") or "")) if t),
                                             cop(x["valor"])))
    if abierta:
        opciones = {f"{r['hora_local']} · {r['concepto']} · {cop(int(r['valor']))}": int(r["id"])
                    for _, r in del_dia.iterrows()}
        c1, c2 = st.columns([2, 1], vertical_alignment="bottom")
        elegida = c1.selectbox("Corregir una salida mal escrita", list(opciones), index=None,
                               placeholder="Elija la salida a borrar")
        if c2.button("Borrar salida", disabled=elegida is None, width="stretch"):
            if ejecutar(lambda: caja.borrar_salida(ctx.store, opciones[elegida], rol=ctx.rol) or True, "Salida borrada"):
                st.rerun()
