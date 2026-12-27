"""Vender: venta rápida con escáner, por unidad o por paquete.

Toda la pantalla corre dentro de un `st.fragment`: tocar un botón solo
vuelve a dibujar esta pantalla (no el menú ni el resto de la app), y los
cálculos pesados se guardan por versión de la base (`store.memo`).
"""
from __future__ import annotations

from datetime import timedelta

import streamlit as st

from core import analisis, schema, turnos
from core.inventario import asignar_codigo, buscar, etiqueta
from core.money import DineroInvalidoError, parse_pesos
from core.permisos import CUADRE_CAJA, GESTIONAR_INVENTARIO, puede
from core.storage import BaseNoDisponibleError, ConflictoError
from core.timeutil import local_date, now_utc
from core.ventas import (
    ItemCarrito,
    VentaError,
    cotizar,
    faltantes,
    registrar_venta,
)
from views.contexto import Ctx, avisar, con_avisos, cop, ejecutar, productos_activos, stock
from views.escaner import camara
from views.recibo import botones_recibo, png_recibo
from views.ui import encabezado

_CARRO = "carrito"


def _carrito() -> list[dict]:
    return st.session_state.setdefault(_CARRO, [])


def _agregar(sku: str, modo: str, cantidad: int = 1) -> None:
    carro = _carrito()
    for it in carro:
        if it["sku"] == sku and it["modo"] == modo:
            it["cantidad"] += cantidad
            return
    carro.append({"sku": sku, "modo": modo, "cantidad": cantidad})


def _quitar(k: int) -> None:
    carro = _carrito()
    if 0 <= k < len(carro):
        carro.pop(k)


def _cambiar(k: int, delta: int) -> None:
    carro = _carrito()
    if 0 <= k < len(carro):
        carro[k]["cantidad"] = max(1, carro[k]["cantidad"] + delta)


def _vaciar() -> None:
    st.session_state[_CARRO] = []


def _on_buscar(productos) -> None:
    q = st.session_state.get("buscar_producto", "").strip()
    if not q:
        return
    exacto = productos[productos["codigo_barras"] == q]
    if len(exacto) == 1:
        _agregar(exacto.iloc[0]["sku"], "unidad")
        st.session_state["buscar_producto"] = ""
        st.session_state["aviso_escaner"] = f"Agregado: {exacto.iloc[0]['nombre']}"


def _leido_con_camara(productos, codigo: str) -> None:
    """Código leído con la cámara: si es de un producto se agrega; si no, se pregunta qué producto es."""
    exacto = productos[productos["codigo_barras"] == codigo]
    if len(exacto) == 1:
        _agregar(exacto.iloc[0]["sku"], "unidad")
        st.session_state["aviso_escaner"] = f"Agregado: {exacto.iloc[0]['nombre']}"
        return
    st.session_state["codigo_camara"] = codigo
    st.session_state["buscar_producto"] = codigo  # el campo aún no se dibujó en esta corrida


def _parece_codigo(q: str) -> bool:
    return q.isdigit() and len(q) >= 8


def _guardar_codigo(store, sku: str, codigo: str, rol: str) -> None:
    """Callback: corre antes de dibujar la casilla, así se puede limpiar la búsqueda."""
    try:
        asignar_codigo(store, sku, codigo, rol=rol)
    except ConflictoError:
        st.session_state["error_codigo"] = "Otra persona guardó un cambio al mismo tiempo. Repita la operación."
        return
    except BaseNoDisponibleError as exc:
        st.session_state["error_codigo"] = f"No se pudo guardar en la nube. Revise la conexión. Detalle: {exc}"
        return
    except ValueError as exc:  # InventarioError: código repetido o vacío
        st.session_state["error_codigo"] = str(exc)
        return
    _agregar(sku, "unidad")
    st.session_state["buscar_producto"] = ""
    st.session_state.pop("codigo_camara", None)
    avisar(f"Cambio guardado · Código {codigo} guardado y producto agregado")


def _codigo_nuevo(ctx: Ctx, codigo: str, activos) -> None:
    """Código leído que no está registrado: asignarlo a un producto y agregarlo a la cuenta."""
    if not puede(ctx.rol, GESTIONAR_INVENTARIO):
        st.warning(f"El código {codigo} no está registrado. Busque el producto por el nombre y pídale al "
                   "administrador que registre el código.")
        return
    with st.container(border=True):
        st.markdown(f"El código **{codigo}** todavía no está registrado. ¿Qué producto es?")
        opciones = {f"{etiqueta(r['nombre'], r['presentacion'])}": r["sku"] for _, r in activos.iterrows()}
        elegido = st.selectbox("Producto", list(opciones), index=None, placeholder="Escriba para buscar…",
                               key=f"asignar_{codigo}")
        st.button("Guardar código y agregar", type="primary", disabled=elegido is None, key=f"btn_asig_{codigo}",
                  on_click=_guardar_codigo, args=(ctx.store, opciones.get(elegido, ""), codigo, ctx.rol))
        error = st.session_state.pop("error_codigo", None)
        if error:
            st.error(error)


def _mas_vendidos(ctx: Ctx, activos):
    def calc():
        hoy = local_date(now_utc())
        _, i = analisis.filtrar(ctx.store.tabla(schema.VENTAS), ctx.store.tabla(schema.VENTA_ITEMS),
                                hoy - timedelta(days=30), hoy)
        top = analisis.top_productos(i, 500).sort_values("unidades", ascending=False).head(12)
        if top.empty:
            return activos.head(12)
        orden = {s: k for k, s in enumerate(top["sku"])}
        res = activos[activos["sku"].isin(top["sku"])]
        return res.assign(_o=res["sku"].map(orden)).sort_values("_o")

    return ctx.store.memo(f"mas_vendidos_{local_date(now_utc())}", calc)



def _tarjeta(p, disponible: int, clave: str) -> None:
    upp = int(p["unidades_paquete"])
    with st.container(border=True, key=f"tarjeta_{clave}"):
        color = "red" if disponible <= 0 else ("orange" if disponible <= int(p["stock_minimo"]) else "gray")
        lineas = [f"**{p['nombre']}**", f":gray[{p['presentacion']}]", f"Und. **{cop(p['precio_venta'])}**"]
        if upp > 1:
            lineas.append(f"×{upp} **{cop(p['precio_paquete'])}**")
        lineas.append(f":{color}[hay {disponible}]")
        st.markdown("  \n".join(lineas))
        if upp > 1:
            # Fila horizontal (no columnas) para que en celular los dos botones sigan lado a lado.
            fila = st.container(horizontal=True, gap="small", wrap=False)
            fila.button("+1", key=f"u_{clave}", on_click=_agregar, args=(p["sku"], "unidad"),
                      disabled=disponible <= 0, width="stretch", help="Agregar 1 unidad")
            fila.button(f"×{upp}", key=f"p_{clave}", on_click=_agregar, args=(p["sku"], "paquete"),
                      disabled=disponible < upp, width="stretch", type="primary",
                      help=f"Agregar el paquete completo de {upp}")
        else:
            st.button("Agregar", key=f"u_{clave}", on_click=_agregar, args=(p["sku"], "unidad"),
                      disabled=disponible <= 0, width="stretch", type="primary")


def _ultimo_recibo(ctx: Ctx) -> None:
    venta = st.session_state["ultima_venta"]
    items = ctx.store.tabla(schema.VENTA_ITEMS)
    items_venta = items[items["venta_id"] == venta["id"]]
    izq, der = st.columns([1, 1], gap="large")
    with izq:
        st.success(f"Venta V-{venta['id']} registrada por {cop(venta['total'])}.", icon=":material/check_circle:")
        if venta["medio_pago"] == "Efectivo" and venta["cambio"]:
            st.markdown(f"# Cambio: {cop(venta['cambio'])}")
        if st.button("Nueva venta", type="primary", width="stretch", icon=":material/add_shopping_cart:"):
            st.session_state.pop("ultima_venta", None)
            st.rerun(scope="fragment")
        tel = st.text_input("Celular del cliente (opcional, para enviar el recibo)", key="tel_recibo")
        botones_recibo(venta, items_venta, ctx.cfg, tel, clave="vender")
    with der:
        st.image(png_recibo(venta, items_venta, ctx.cfg), width="stretch")


@st.fragment
@con_avisos
def _pantalla(ctx: Ctx) -> None:
    if st.session_state.get("ultima_venta"):
        _ultimo_recibo(ctx)
        return
    activos = productos_activos(ctx)
    disponibles = stock(ctx)
    izq, der = st.columns([1.7, 1], gap="medium")
    with izq:
        leido = camara("vender", "📷 Escanear producto")
        if leido:
            _leido_con_camara(activos, leido)
        st.text_input(
            "Buscar o escanear",
            key="buscar_producto",
            placeholder="Escanee el código o escriba: águila lata, antioqueño media…",
            on_change=_on_buscar,
            args=(activos,),
            icon=":material/barcode_scanner:",
        )
        _resumen_cuenta(activos)
        aviso = st.session_state.pop("aviso_escaner", None)
        if aviso:
            st.toast(aviso, icon=":material/check:")
        q = st.session_state.get("buscar_producto", "")
        if q:
            res = buscar(activos, q, limite=12)
            if res.empty and (_parece_codigo(q.strip()) or q.strip() == st.session_state.get("codigo_camara")):
                _codigo_nuevo(ctx, q.strip(), activos)
            elif res.empty:
                st.warning("No encontré ese producto. Revise el nombre o créelo en Inventario.")
        else:
            st.caption("Más vendidos · toque para agregar")
            res = _mas_vendidos(ctx, activos)
        # Rejilla que se acomoda sola al ancho de la pantalla (ver .st-key-tarjeta_ en views/ui.py).
        with st.container(horizontal=True, gap="small"):
            for k, (_, p) in enumerate(res.iterrows()):
                _tarjeta(p, disponibles.get(p["sku"], 0), f"{p['sku']}_{k}")
    with der:
        with st.container(border=True, key="cuenta_fija"):
            _cuenta(ctx, activos)


def _resumen_cuenta(activos) -> None:
    """En celular la cuenta queda debajo de los productos: este aviso muestra el total y lleva hasta ella."""
    carro = _carrito()
    if not carro:
        return
    try:
        subtotal = sum(linea.total_linea for linea in cotizar(activos, [ItemCarrito(**it) for it in carro]))
    except VentaError:
        return
    unidades = sum(it["cantidad"] for it in carro)
    with st.container(key="resumen_cuenta", horizontal=True, vertical_alignment="center"):
        st.markdown(f"**Cuenta: {cop(subtotal)}** · {unidades} en la cuenta", width="stretch")
        st.markdown("[Ir a cobrar ↓](#cuenta)", text_alignment="right")


def render(ctx: Ctx) -> None:
    encabezado("Vender", "Escanee o toque un producto · unidad o paquete")
    if not _turno_listo(ctx):
        return
    _pantalla(ctx)


def _turno_listo(ctx: Ctx) -> bool:
    """Con la regla «turno obligatorio», el vendedor no ve la pantalla de vender sin su turno abierto."""
    if puede(ctx.rol, CUADRE_CAJA) or not turnos.ajuste(ctx.store.tabla(schema.CONFIG), "caja.turno_obligatorio"):
        return True
    tabla = ctx.store.tabla(schema.TURNOS)
    if turnos.turno_de(tabla, ctx.usuario) is not None:
        return True
    otro = turnos.turno_abierto(tabla)
    if otro is None:
        st.warning("Abra su turno antes de vender: menú **Mi turno**, con la base del cajón.", icon=":material/schedule:")
    else:
        st.warning(f"La caja está en el turno de **{otro['nombre'] or otro['usuario']}**. Cuando lo cierre, abra el "
                   "suyo en **Mi turno**.", icon=":material/lock_clock:")
    return False


def _cuenta(ctx: Ctx, activos) -> None:
    carro = _carrito()
    st.subheader("Cuenta", anchor="cuenta")
    if not carro:
        st.info("Escanee un producto o toque **+1** (unidad) o **×6 / ×30** (paquete) en las tarjetas.", icon=":material/shopping_cart:")
        return
    try:
        lineas = cotizar(activos, [ItemCarrito(**it) for it in carro])
    except VentaError as exc:
        st.error(str(exc))
        st.session_state[_CARRO] = []
        return

    for k, linea in enumerate(lineas):
        unidad = f"paq. ×{linea.unidades // linea.cantidad}" if linea.modo == "paquete" else "und."
        st.markdown(f"**{linea.nombre}**  \n{linea.cantidad} {unidad} × {cop(linea.precio_unitario)}")
        # Fila horizontal: en celular los botones − + y quitar no se apilan uno debajo del otro.
        fila = st.container(horizontal=True, gap="small", wrap=False, vertical_alignment="center")
        fila.button("", icon=":material/remove:", key=f"menos_{k}", on_click=_cambiar, args=(k, -1),
                    disabled=linea.cantidad <= 1, help="Una menos")
        fila.button("", icon=":material/add:", key=f"mas_{k}", on_click=_cambiar, args=(k, 1), help="Una más")
        fila.button("", icon=":material/delete:", key=f"del_{k}", on_click=_quitar, args=(k,), help="Quitar")
        fila.markdown(f"**{cop(linea.total_linea)}**", width="stretch", text_alignment="right")

    faltan = faltantes(lineas, stock(ctx))
    for nombre, pide, hay in faltan.values():
        st.error(f"No hay stock suficiente de «{nombre}»: la cuenta lleva {pide} y el sistema tiene {hay}. "
                 "Baje la cantidad o registre la entrada de mercancía.")

    subtotal = sum(linea.total_linea for linea in lineas)
    st.divider()
    with st.expander("Descuento"):
        st.text_input("Descuento en pesos", value="0", key="descuento")
    try:
        descuento = parse_pesos(st.session_state.get("descuento", "0") or "0")
    except DineroInvalidoError:
        st.error("El descuento debe ser un valor en pesos sin decimales.")
        return
    total = max(subtotal - descuento, 0)
    if descuento:
        st.markdown(f"Subtotal {cop(subtotal)} · descuento −{cop(descuento)}")
    st.markdown(f"## Total {cop(total)}")

    medio = st.pills("Medio de pago", schema.MEDIOS_PAGO, default="Efectivo", key="medio_pago")
    recibido = 0
    if medio == "Efectivo":
        sugeridos = sorted({total, -(-total // 10000) * 10000, -(-total // 50000) * 50000})
        elegido = st.pills("Le entregaron", [cop(s) for s in sugeridos] + ["Otro valor"], key=f"rapido_{total}",
                           default=cop(sugeridos[0]))
        if elegido == "Otro valor":
            try:
                recibido = parse_pesos(st.text_input("Valor recibido", value=str(total), key=f"otro_{total}") or "0")
            except DineroInvalidoError:
                st.error("El valor recibido debe ser en pesos sin decimales.")
                return
        elif elegido:
            recibido = parse_pesos(elegido)
        else:
            recibido = total
        if recibido >= total:
            st.markdown(f"### Cambio: {cop(recibido - total)}")
        else:
            st.warning(f"Faltan {cop(total - recibido)}.")

    exigir = ctx.cfg.get("venta.verificar_edad", "si") == "si"
    edad = st.checkbox("Verifiqué que el cliente es **mayor de edad**", key="edad_ok") if exigir else True
    if st.button("Cobrar " + cop(total), type="primary", width="stretch", icon=":material/payments:",
                 disabled=medio is None or bool(faltan)):
        venta = ejecutar(
            lambda: registrar_venta(ctx.store, [ItemCarrito(**it) for it in carro], medio, descuento=descuento,
                                    recibido=recibido, edad_verificada=edad, exigir_edad=exigir, rol=ctx.rol,
                                    usuario=ctx.usuario),
            lambda v: f"Venta V-{v['id']} por {cop(v['total'])}",
        )
        if venta:
            st.session_state["ultima_venta"] = venta
            for clave in (_CARRO, "descuento", "edad_ok", "medio_pago", "buscar_producto"):
                st.session_state.pop(clave, None)
            st.rerun(scope="fragment")
    st.button("Vaciar cuenta", width="stretch", on_click=_vaciar)
    st.caption("Comprobante interno. La factura electrónica se emite con el facturador del negocio.")
