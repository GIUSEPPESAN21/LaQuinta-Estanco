"""Mi turno: el vendedor abre la caja con la base, anota salidas y la cierra con el conteo."""
from __future__ import annotations

import streamlit as st

from core import caja, schema, turnos
from core.money import DineroInvalidoError, parse_pesos
from views.contexto import Ctx, cop, ejecutar
from views.tarjetas import AVISO, INFO, NEUTRO, OK, PELIGRO, Fila, Tarjeta, fecha_corta, filas, registros, tarjetas
from views.ui import encabezado, fila_metricas

_CERRADO = "turno_recien_cerrado"


def _nombre_sesion(ctx: Ctx) -> str:
    u = st.session_state.get("usuario")
    return getattr(u, "nombre", "") or ctx.usuario


def estado_diferencia(dif: int) -> tuple[str, str]:
    if dif == 0:
        return "Cuadra", OK
    return (f"Sobran {cop(dif)}", INFO) if dif > 0 else (f"Faltan {cop(-dif)}", PELIGRO)


def tarjeta_turno(t: dict) -> Tarjeta:
    """Un turno cerrado (o abierto) para la lista del administrador y del vendedor."""
    abierto = t["estado"] == turnos.ABIERTO
    hasta = "" if abierto else f" a {fecha_corta(t['fecha_cierre_local'])} {t['hora_cierre']}"
    etiquetas: list[tuple[str, str]] = []
    if abierto:
        etiquetas.append(("Abierto", AVISO))
    else:
        etiquetas.append(estado_diferencia(int(t["diferencia"])))
        etiquetas.append((f"Revisado por {t['revisado_por']}", NEUTRO) if t["revisado_por"] else ("Por revisar", AVISO))
    n = int(t["num_ventas"])
    datos = [("Base", cop(t["base_inicial"]))]
    if not abierto:
        datos += [("Ventas en efectivo", cop(t["ventas_efectivo"])), ("Salidas", cop(t["salidas_efectivo"])),
                  ("Esperado", cop(t["efectivo_esperado"])), ("Otros medios", cop(t["ventas_otros_medios"])),
                  ("Diferencia", cop(t["diferencia"]))]
    notas = [str(t.get("nota") or "")]
    if t.get("nota_revision"):
        notas.append(f"Revisión: {t['nota_revision']}")
    return Tarjeta(
        titulo=f"{t['nombre'] or t['usuario']} · turno {int(t['id'])}",
        subtitulo=f"{fecha_corta(t['fecha_local'])} {t['hora_apertura']}{hasta}"
                  + ("" if abierto else f" · {n} venta" + ("" if n == 1 else "s")),
        cifra=None if abierto else ("contado", cop(t["efectivo_contado"])),
        etiquetas=etiquetas,
        datos=datos,
        nota=" · ".join(x for x in notas if x),
    )


def render(ctx: Ctx) -> None:
    encabezado("Mi turno", "Abra la caja con la base y entréguela con el conteo")
    tabla = ctx.store.tabla(schema.TURNOS)
    propio = turnos.turno_de(tabla, ctx.usuario)
    recien = st.session_state.get(_CERRADO)
    if recien:
        _resultado(ctx, recien)
    if propio is None:
        _abrir(ctx, turnos.turno_abierto(tabla))
    else:
        _abierto(ctx, propio)
    mios = tabla[(tabla["usuario"] == ctx.usuario) & (tabla["estado"] == turnos.CERRADO)]
    if not mios.empty:
        st.subheader("Mis turnos anteriores", anchor=False)
        tarjetas(registros(mios.sort_values("id", ascending=False)), tarjeta_turno, "mis_turnos", por_pagina=4)


def _resultado(ctx: Ctx, t: dict) -> None:
    texto, tono = estado_diferencia(int(t["diferencia"]))
    msg = (f"Turno cerrado. Contó {cop(t['efectivo_contado'])} y debían ser {cop(t['efectivo_esperado'])}: "
           f"{texto.lower()}.")
    (st.success if tono == OK else st.warning)(msg, icon=":material/task_alt:")
    if st.button("Listo", key="ok_turno_cerrado"):
        st.session_state.pop(_CERRADO, None)
        st.rerun()


def _abrir(ctx: Ctx, otro: dict | None) -> None:
    if otro is not None:
        st.info(f"La caja está en el turno de **{otro['nombre'] or otro['usuario']}** desde las "
                f"{otro['hora_apertura']} del {fecha_corta(otro['fecha_local'])}. Cuando lo cierre, podrá abrir "
                "el suyo.", icon=":material/lock_clock:")
        return
    st.subheader("Abrir turno", anchor=False)
    st.caption("Cuente el sencillo con que recibe el cajón antes de empezar a vender.")
    with st.form("abrir_turno"):
        base_txt = st.text_input("Base con la que recibe el cajón", value=ctx.cfg.get("caja.base_inicial", "0"))
        enviar = st.form_submit_button("Abrir turno", type="primary", icon=":material/lock_open:")
    if enviar:
        try:
            base = parse_pesos(base_txt or "0")
        except DineroInvalidoError:
            st.error("Escriba la base en pesos, sin decimales.")
            return
        if ejecutar(lambda: turnos.abrir_turno(ctx.store, base, rol=ctx.rol, usuario=ctx.usuario,
                                               nombre=_nombre_sesion(ctx)), "Turno abierto"):
            st.session_state.pop(_CERRADO, None)
            st.rerun()


def _abierto(ctx: Ctx, t: dict) -> None:
    ciego = turnos.ajuste(ctx.store.tabla(schema.CONFIG), "caja.conteo_ciego")
    r = turnos.resumen(ctx.store.tabla(schema.VENTAS), ctx.store.tabla(schema.SALIDAS_CAJA), t)
    st.success(f"Turno abierto desde las {t['hora_apertura']} del {fecha_corta(t['fecha_local'])} con base "
               f"{cop(t['base_inicial'])}.", icon=":material/lock_open:")
    c1 = c2 = c3 = fila_metricas("turno")
    c1.metric("Ventas del turno", r.num_ventas, border=True)
    c2.metric("Salidas de efectivo", cop(r.salidas), border=True)
    if not ciego:
        c3.metric("Efectivo esperado", cop(r.esperado), border=True)
    otros = [(m, v) for m, v in r.por_medio.items() if m != "Efectivo" and v]
    if otros:
        st.caption("Pagos que no son en efectivo (revíselos en el celular o el datáfono):")
        filas(otros, lambda mv: Fila(str(mv[0]), valor=cop(mv[1])))
    if r.anuladas:
        st.caption(f"Ventas anuladas en el turno: {r.anuladas}")

    _salidas(ctx, t)

    st.subheader("Cerrar mi turno", anchor=False)
    st.caption("Cuente todo el efectivo del cajón, incluida la base." + (
        " El programa le dirá si cuadra después de cerrar." if ciego else ""))
    with st.form("cerrar_turno"):
        contado_txt = st.text_input("Efectivo que contó en el cajón", placeholder="Ej. 245000")
        nota = st.text_input("Observaciones (opcional)", placeholder="Ej. un billete roto, vuelto pendiente…")
        enviar = st.form_submit_button("Cerrar turno", type="primary", icon=":material/lock:")
    if enviar:
        if not (contado_txt or "").strip():
            st.error("Escriba cuánto efectivo contó.")
            return
        try:
            contado = parse_pesos(contado_txt)
        except DineroInvalidoError:
            st.error("Escriba el efectivo en pesos, sin decimales.")
            return
        fila = ejecutar(lambda: turnos.cerrar_turno(ctx.store, int(t["id"]), contado, nota, rol=ctx.rol,
                                                    usuario=ctx.usuario), "Turno cerrado")
        if fila:
            st.session_state[_CERRADO] = fila
            st.rerun()


def _salidas(ctx: Ctx, t: dict) -> None:
    salidas = ctx.store.tabla(schema.SALIDAS_CAJA)
    del_turno = salidas[salidas["turno_id"] == int(t["id"])]
    st.subheader("Salidas de efectivo", anchor=False)
    st.caption("Plata que sale del cajón durante su turno: pago a un proveedor, hielo, un domicilio o un retiro "
               "del dueño.")
    with st.form("salida_turno", clear_on_submit=True):
        a, b = st.columns([1, 1.4])
        valor_txt = a.text_input("Valor de la salida", placeholder="Ej. 45000")
        concepto = b.selectbox("Concepto", schema.CONCEPTOS_SALIDA)
        nota = st.text_input("Detalle (obligatorio si es «Otro»)")
        if st.form_submit_button("Anotar salida", icon=":material/remove_circle:"):
            try:
                valor = parse_pesos(valor_txt or "0")
            except DineroInvalidoError:
                st.error("Escriba el valor en pesos, sin decimales.")
            else:
                if ejecutar(lambda: caja.registrar_salida(ctx.store, valor, concepto, nota, rol=ctx.rol,
                                                          usuario=ctx.usuario), "Salida anotada"):
                    st.rerun()
    if del_turno.empty:
        return
    filas(registros(del_turno), lambda x: Fila(x["concepto"], " · ".join(
        v for v in (str(x["hora_local"]), str(x.get("nota") or ""), str(x.get("usuario") or "")) if v),
        cop(x["valor"])))
    opciones = {f"{r['hora_local']} · {r['concepto']} · {cop(int(r['valor']))}": int(r["id"])
                for _, r in del_turno.iterrows()}
    c1, c2 = st.columns([2, 1], vertical_alignment="bottom")
    elegida = c1.selectbox("Corregir una salida mal escrita", list(opciones), index=None,
                           placeholder="Elija la salida a borrar", key="borrar_salida_turno")
    if c2.button("Borrar salida", disabled=elegida is None, width="stretch", key="btn_borrar_salida_turno"):
        if ejecutar(lambda: caja.borrar_salida(ctx.store, opciones[elegida], rol=ctx.rol, usuario=ctx.usuario)
                    or True, "Salida borrada"):
            st.rerun()
