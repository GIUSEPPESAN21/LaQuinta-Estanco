"""Vender: venta rápida con escáner, por unidad o por paquete."""
from __future__ import annotations

from datetime import timedelta

import streamlit as st

from core import analisis, schema
from core.inventario import buscar, etiqueta, stock_por_sku
from core.money import DineroInvalidoError, parse_pesos
from core.timeutil import local_date, now_utc
from core.ventas import ItemCarrito, VentaError, cotizar, enlace_whatsapp, recibo_texto, registrar_venta
from views.contexto import Ctx, cop, ejecutar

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


def _on_buscar(productos) -> None:
    q = st.session_state.get("buscar_producto", "").strip()
    if not q:
        return
    res = buscar(productos, q)
    exacto = res[res["codigo_barras"] == q]
    if len(exacto) == 1:
        _agregar(exacto.iloc[0]["sku"], "unidad")
        st.session_state["buscar_producto"] = ""
        st.session_state["aviso_escaner"] = f"Agregado: {exacto.iloc[0]['nombre']}"


def _boton_producto(p, stock: int, clave: str) -> None:
    nombre = etiqueta(p["nombre"], p["presentacion"])
    with st.container(border=True):
        st.markdown(f"**{nombre}**")
        upp_txt = f" · paq. {cop(p['precio_paquete'])}" if int(p["unidades_paquete"]) > 1 else ""
        st.caption(f"{cop(p['precio_venta'])}{upp_txt} · hay {stock}")
        upp = int(p["unidades_paquete"])
        if upp > 1:
            b1, b2 = st.columns(2, gap="small")
            b1.button("+1", key=f"u_{clave}", on_click=_agregar, args=(p["sku"], "unidad"), disabled=stock <= 0,
                      width="stretch", help=f"Una unidad: {cop(p['precio_venta'])}")
            b2.button(f"×{upp}", key=f"p_{clave}", on_click=_agregar, args=(p["sku"], "paquete"),
                      disabled=stock < upp, width="stretch", type="primary",
                      help=f"Paquete de {upp}: {cop(p['precio_paquete'])}")
        else:
            st.button("Agregar", key=f"u_{clave}", on_click=_agregar, args=(p["sku"], "unidad"),
                      disabled=stock <= 0, width="stretch")


def _ultimo_recibo(ctx: Ctx) -> None:
    venta = st.session_state.get("ultima_venta")
    if not venta:
        return
    items = ctx.store.tabla(schema.VENTA_ITEMS)
    texto = recibo_texto(venta, items[items["venta_id"] == venta["id"]], ctx.cfg)
    with st.container(border=True):
        st.success(f"Venta V-{venta['id']} registrada por {cop(venta['total'])}.", icon=":material/check_circle:")
        if venta["medio_pago"] == "Efectivo" and venta["cambio"]:
            st.markdown(f"### Cambio: {cop(venta['cambio'])}")
        st.code(texto, language=None)
        tel = st.text_input("Celular del cliente (opcional, para enviar el recibo)", key="tel_recibo")
        c1, c2 = st.columns(2)
        c1.link_button("Enviar por WhatsApp", enlace_whatsapp(texto, tel), icon=":material/send:", width="stretch")
        if c2.button("Nueva venta", type="primary", width="stretch"):
            st.session_state.pop("ultima_venta", None)
            st.rerun()


def render(ctx: Ctx) -> None:
    st.title("Vender")
    productos = ctx.store.tabla(schema.PRODUCTOS)
    activos = productos[productos["activo"] == 1]
    stock = stock_por_sku(ctx.store.tabla(schema.MOVIMIENTOS))

    if st.session_state.get("ultima_venta"):
        _ultimo_recibo(ctx)
        return

    izq, der = st.columns([1.35, 1], gap="large")
    with izq:
        st.text_input(
            "Buscar o escanear",
            key="buscar_producto",
            placeholder="Escanee el código de barras o escriba: águila lata, antioqueño media…",
            on_change=_on_buscar,
            args=(activos,),
        )
        aviso = st.session_state.pop("aviso_escaner", None)
        if aviso:
            st.toast(aviso, icon=":material/barcode_scanner:")
        q = st.session_state.get("buscar_producto", "")
        if q:
            res = buscar(activos, q, limite=12)
            if res.empty:
                st.warning("No encontré ese producto. Revise el nombre o créelo en Inventario.")
        else:
            st.caption("Más vendidos de los últimos 30 días")
            hoy = local_date(now_utc())
            v, i = analisis.filtrar(ctx.store.tabla(schema.VENTAS), ctx.store.tabla(schema.VENTA_ITEMS),
                                    hoy - timedelta(days=30), hoy)
            top = analisis.top_productos(i, 200).sort_values("unidades", ascending=False).head(12)
            res = activos[activos["sku"].isin(top["sku"])] if not top.empty else activos.head(12)
            if not top.empty:
                orden = {s: k for k, s in enumerate(top["sku"])}
                res = res.assign(_o=res["sku"].map(orden)).sort_values("_o")
        cols = st.columns(3)
        for k, (_, p) in enumerate(res.iterrows()):
            with cols[k % 3]:
                _boton_producto(p, stock.get(p["sku"], 0), f"{p['sku']}_{k}")

    with der:
        _panel_cobro(ctx, activos, stock)


def _panel_cobro(ctx: Ctx, activos, stock: dict[str, int]) -> None:
    carro = _carrito()
    st.subheader("Cuenta")
    if not carro:
        st.info("Agregue productos con el escáner o los botones.")
        return
    try:
        lineas = cotizar(activos, [ItemCarrito(**it) for it in carro])
    except VentaError as exc:
        st.error(str(exc))
        st.session_state[_CARRO] = []
        return

    for k, (it, linea) in enumerate(zip(carro, lineas, strict=True)):
        c1, c2, c3 = st.columns([2.4, 1.1, 0.5], vertical_alignment="center")
        unidad = f"paq. ×{linea.unidades // linea.cantidad}" if linea.modo == "paquete" else "und."
        c1.markdown(f"**{linea.nombre}**  \n{unidad} · {cop(linea.precio_unitario)} → **{cop(linea.total_linea)}**")
        nueva = c2.number_input("Cant.", min_value=1, max_value=999, value=int(it["cantidad"]), step=1,
                                key=f"cant_{k}_{it['sku']}_{it['modo']}", label_visibility="collapsed")
        if nueva != it["cantidad"]:
            it["cantidad"] = int(nueva)
            st.rerun()
        if c3.button("", icon=":material/delete:", key=f"del_{k}", help="Quitar"):
            carro.pop(k)
            st.rerun()

    subtotal = sum(linea.total_linea for linea in lineas)
    st.divider()
    descuento_txt = st.text_input("Descuento en pesos (opcional)", value="0", key="descuento")
    try:
        descuento = parse_pesos(descuento_txt or "0")
    except DineroInvalidoError:
        st.error("El descuento debe ser un valor en pesos sin decimales.")
        return
    total = max(subtotal - descuento, 0)
    st.markdown(f"Subtotal {cop(subtotal)}" + (f" · descuento −{cop(descuento)}" if descuento else ""))
    st.markdown(f"## Total {cop(total)}")

    medio = st.segmented_control("Medio de pago", schema.MEDIOS_PAGO, default="Efectivo", key="medio_pago")
    recibido = 0
    if medio == "Efectivo":
        sugeridos = sorted({total, -(-total // 10000) * 10000, -(-total // 50000) * 50000, -(-total // 100000) * 100000})
        recibido_txt = st.text_input("Recibido", value=str(st.session_state.get("recibido_rapido", total)),
                                     key=f"recibido_{total}")
        st.caption("Rápido: " + " · ".join(cop(s) for s in sugeridos))
        bcols = st.columns(len(sugeridos))
        for b, s in zip(bcols, sugeridos, strict=True):
            if b.button(cop(s), key=f"r_{s}", width="stretch"):
                st.session_state["recibido_rapido"] = s
                st.session_state.pop(f"recibido_{total}", None)
                st.rerun()
        try:
            recibido = parse_pesos(recibido_txt or "0")
        except DineroInvalidoError:
            st.error("El valor recibido debe ser en pesos sin decimales.")
            return
        if recibido >= total:
            st.markdown(f"### Cambio: {cop(recibido - total)}")
        else:
            st.warning(f"Faltan {cop(total - recibido)}.")

    exigir = ctx.cfg.get("venta.verificar_edad", "si") == "si"
    edad = st.checkbox("Verifiqué que el cliente es mayor de edad", key="edad_ok") if exigir else True
    c1, c2 = st.columns([2, 1])
    if c1.button("Cobrar", type="primary", width="stretch", icon=":material/payments:", disabled=medio is None):
        venta = ejecutar(
            lambda: registrar_venta(ctx.store, [ItemCarrito(**it) for it in carro], medio, descuento=descuento,
                                    recibido=recibido, edad_verificada=edad, exigir_edad=exigir)
        )
        if venta:
            st.session_state["ultima_venta"] = venta
            for clave in (_CARRO, "descuento", "edad_ok", "recibido_rapido", "medio_pago"):
                st.session_state.pop(clave, None)
            st.rerun()
    if c2.button("Vaciar", width="stretch"):
        st.session_state[_CARRO] = []
        st.rerun()
    st.caption("Comprobante interno. La factura electrónica se emite con el facturador del negocio.")
