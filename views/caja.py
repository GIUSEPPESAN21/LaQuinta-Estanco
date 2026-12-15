"""Cuadre de caja: turnos de los vendedores (revisión) y cierre del día."""
from __future__ import annotations

import streamlit as st

from core import caja, config, schema, turnos
from core.money import DineroInvalidoError, parse_pesos
from core.timeutil import local_date, now_utc
from views.contexto import Ctx, cop, ejecutar
from views.tarjetas import (
    INFO,
    OK,
    PELIGRO,
    Fila,
    Tarjeta,
    fecha_corta,
    filas,
    html_tarjetas,
    registros,
    tarjetas,
)
from views.turno import estado_diferencia, tarjeta_turno
from views.ui import encabezado, fila_metricas


def render(ctx: Ctx) -> None:
    encabezado("Cuadre de caja", "Turnos de los vendedores y cierre del día")
    pendientes = len(turnos.pendientes_de_revisar(ctx.store.tabla(schema.TURNOS)))
    t_turnos, t_dia = st.tabs([f"Turnos ({pendientes} por revisar)" if pendientes else "Turnos", "Cierre del día"])
    with t_turnos:
        _turnos(ctx)
    with t_dia:
        _cierre_dia(ctx)


def _cierre_dia(ctx: Ctx) -> None:
    st.caption("Base + ventas en efectivo − salidas frente a lo contado, por día calendario.")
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
                    if ejecutar(lambda: caja.registrar_salida(ctx.store, valor, concepto, nota, rol=ctx.rol,
                                                              usuario=ctx.usuario), "Salida registrada"):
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
            if ejecutar(lambda: caja.borrar_salida(ctx.store, opciones[elegida], rol=ctx.rol, usuario=ctx.usuario)
                        or True, "Salida borrada"):
                st.rerun()


# ------------------------------------------------------------------ turnos
def _ajustes_turno(ctx: Ctx) -> None:
    cfg = ctx.store.tabla(schema.CONFIG)
    actuales = {
        "caja.turno_obligatorio": turnos.ajuste(cfg, "caja.turno_obligatorio"),
        "caja.conteo_ciego": turnos.ajuste(cfg, "caja.conteo_ciego"),
    }
    with st.expander("Reglas del turno", icon=":material/tune:"):
        pedir = st.toggle("El vendedor debe abrir su turno antes de vender",
                          value=actuales["caja.turno_obligatorio"])
        ciego = st.toggle("Conteo a ciegas: el vendedor no ve el efectivo esperado hasta que cierra",
                          value=actuales["caja.conteo_ciego"])
        nuevos = {"caja.turno_obligatorio": pedir, "caja.conteo_ciego": ciego}
        cambios = {k: "si" if v else "no" for k, v in nuevos.items() if v != actuales[k]}
        if cambios and ejecutar(lambda: config.guardar(ctx.store, cambios, rol=ctx.rol) or True, "Regla guardada"):
            st.rerun()


def _turnos(ctx: Ctx) -> None:
    _ajustes_turno(ctx)
    tabla = ctx.store.tabla(schema.TURNOS)
    ventas = ctx.store.tabla(schema.VENTAS)
    salidas = ctx.store.tabla(schema.SALIDAS_CAJA)
    abierto = turnos.turno_abierto(tabla)
    if abierto is None:
        st.caption("No hay ningún turno abierto ahora.")
    else:
        _turno_abierto(ctx, abierto, ventas, salidas)
    if tabla.empty:
        st.info("Todavía no hay turnos. El vendedor abre el suyo en «Mi turno» con la base del cajón y lo cierra "
                "con el conteo; aquí aparece cada cierre para revisarlo.", icon=":material/info:")
        return
    cerrados = tabla[tabla["estado"] == turnos.CERRADO].sort_values("id", ascending=False)
    if cerrados.empty:
        return
    _revisar(ctx, cerrados, ventas, salidas)
    st.subheader("Turnos cerrados", anchor=False)
    tarjetas(registros(cerrados), tarjeta_turno, "turnos", por_pagina=6)


def _turno_abierto(ctx: Ctx, t: dict, ventas, salidas) -> None:
    r = turnos.resumen(ventas, salidas, t)
    st.subheader(f"Turno abierto: {t['nombre'] or t['usuario']}", anchor=False)
    st.caption(f"Desde las {t['hora_apertura']} del {fecha_corta(t['fecha_local'])} · base {cop(t['base_inicial'])}")
    c1 = c2 = c3 = c4 = fila_metricas("turno_abierto")
    c1.metric("Ventas", r.num_ventas, border=True)
    c2.metric("Vendido", cop(r.total), border=True)
    c3.metric("Salidas", cop(r.salidas), border=True)
    c4.metric("Efectivo esperado", cop(r.esperado), border=True)
    with st.expander("Cerrar este turno (si el vendedor se fue sin cerrarlo)"):
        with st.form("cerrar_turno_admin"):
            contado_txt = st.text_input("Efectivo contado en el cajón", placeholder="Ej. 245000")
            nota = st.text_input("Observaciones", value="Cerrado por el administrador")
            enviar = st.form_submit_button("Cerrar turno", type="primary")
        if enviar:
            try:
                contado = parse_pesos(contado_txt or "")
            except DineroInvalidoError:
                st.error("Escriba el efectivo en pesos, sin decimales.")
                return
            if ejecutar(lambda: turnos.cerrar_turno(ctx.store, int(t["id"]), contado, nota, rol=ctx.rol,
                                                    usuario=ctx.usuario), "Turno cerrado"):
                st.rerun()


def _revisar(ctx: Ctx, cerrados, ventas, salidas) -> None:
    st.subheader("Revisar un turno", anchor=False)
    opciones = {}
    for _, t in cerrados.iterrows():
        marca = "por revisar" if not t["revisado_por"] else "revisado"
        texto, _ = estado_diferencia(int(t["diferencia"]))
        opciones[f"Turno {int(t['id'])} · {t['nombre'] or t['usuario']} · {fecha_corta(t['fecha_local'])} "
                 f"{t['hora_apertura']} · {texto} · {marca}"] = int(t["id"])
    elegido = st.selectbox("Turno", list(opciones), index=0, key="turno_a_revisar")
    t = turnos.obtener(cerrados, opciones[elegido])
    st.markdown(html_tarjetas([tarjeta_turno(t)]), unsafe_allow_html=True)
    del_turno = turnos.ventas_del_turno(ventas, int(t["id"])).sort_values("id", ascending=False)
    sal = salidas[salidas["turno_id"] == int(t["id"])]
    por_medio = turnos.resumen(ventas, salidas, t).por_medio
    filas([(m, v) for m, v in por_medio.items() if v], lambda mv: Fila(str(mv[0]), valor=cop(mv[1])))
    with st.expander(f"Ventas del turno ({len(del_turno)})"):
        if del_turno.empty:
            st.caption("No hubo ventas en este turno.")
        filas(registros(del_turno), lambda v: Fila(
            f"V-{int(v['id'])} · {v['hora_local']}", " · ".join(x for x in (str(v["medio_pago"]),
                                                                        str(v.get("vendedor") or "")) if x),
            cop(v["total"]), etiqueta=None if v["estado"] == "activa" else ("anulada", PELIGRO)),
            clave=f"ventas_turno_{int(t['id'])}", por_pagina=15)
    if not sal.empty:
        with st.expander(f"Salidas de efectivo ({len(sal)})"):
            filas(registros(sal), lambda x: Fila(x["concepto"], " · ".join(
                v for v in (str(x["hora_local"]), str(x.get("nota") or ""), str(x.get("usuario") or "")) if v),
                cop(x["valor"])))
    if t["revisado_por"]:
        return
    with st.form(f"revisar_{int(t['id'])}"):
        nota = st.text_input("Nota de la revisión (opcional)", placeholder="Ej. el faltante se le descuenta")
        if st.form_submit_button("Marcar como revisado", type="primary", icon=":material/fact_check:"):
            if ejecutar(lambda: turnos.revisar_turno(ctx.store, int(t["id"]), nota, rol=ctx.rol,
                                                     usuario=ctx.usuario) or True, "Turno revisado"):
                st.rerun()

