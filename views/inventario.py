"""Inventario: existencias, entradas, conteo, productos, códigos de barras y carga masiva."""
from __future__ import annotations

import io

import pandas as pd
import streamlit as st

from core import catalogo, schema
from core.centro import MARGEN_BAJO_PCT
from core.inventario import (
    LineaEntrada,
    ProductoNuevo,
    asignar_codigo,
    cargar_catalogo,
    crear_producto,
    editar_producto,
    etiqueta,
    registrar_entradas,
)
from core.money import DineroInvalidoError, parse_pesos
from views import conteo
from views.contexto import Ctx, cop, ejecutar, inventario, stock
from views.escaner import camara
from views.tarjetas import AVISO, Fila, Tarjeta, filas, registros, tarjetas, tono
from views.tarjetas import filas as lista_filas
from views.ui import encabezado, fila_metricas


def _excel(df: pd.DataFrame, hoja: str) -> bytes:
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        df.to_excel(xw, sheet_name=hoja, index=False)
    return buf.getvalue()


def _pesos(etiqueta_campo: str, valor: int = 0, key: str | None = None) -> int | None:
    txt = st.text_input(etiqueta_campo, value=str(valor), key=key)
    try:
        return parse_pesos(txt or "0")
    except DineroInvalidoError:
        st.error(f"{etiqueta_campo}: escriba pesos sin decimales.")
        return None


def _selector(ctx: Ctx, key: str, solo_activos: bool = True):
    p = ctx.store.tabla(schema.PRODUCTOS)
    if solo_activos:
        p = p[p["activo"] == 1]
    opciones = {f"{etiqueta(r['nombre'], r['presentacion'])} ({r['sku']})": r["sku"] for _, r in p.iterrows()}
    elegido = st.selectbox("Producto", list(opciones), index=None, placeholder="Escriba para buscar…", key=key)
    if not elegido:
        return None
    return p[p["sku"] == opciones[elegido]].iloc[0]


# El pedido vive en Centro de inventario → Pedido al proveedor (con días, categorías y texto para WhatsApp).
PESTANAS = ["Existencias", "Entrada de mercancía", "Conteo", "Productos", "Códigos de barras", "Carga masiva"]


def render(ctx: Ctx) -> None:
    encabezado("Inventario", "Qué hay, qué entra y qué se cuenta")
    # Pestañas perezosas: solo se arma la abierta. Con 621 productos, armar las seis en cada clic era
    # lo que hacía lenta esta pantalla.
    pestanas = st.tabs(PESTANAS, key="inv_tab", on_change="rerun")
    for pestana, pintar in zip(pestanas, (_existencias, _entrada, conteo.render, _productos, _codigos, _carga),
                               strict=True):
        if pestana.open:
            with pestana:
                pintar(ctx)


def _existencias(ctx: Ctx) -> None:
    inv = inventario(ctx)
    c1 = c2 = c3 = c4 = fila_metricas("inventario")
    c1.metric("Productos activos", len(inv), border=True)
    c2.metric("Valor del inventario (a costo)", cop(int(inv["valor_costo"].sum())), border=True)
    c3.metric("Bajo el mínimo", int((inv["estado"] == "Bajo mínimo").sum()), border=True)
    c4.metric("Agotados", int((inv["estado"] == "Agotado").sum()), border=True)
    f1, f2, f3 = st.columns([1, 1, 1.4])
    cats = f1.multiselect("Categoría", sorted(inv["categoria"].unique()), placeholder="Todas")
    estados = f2.multiselect("Estado", ["OK", "Bajo mínimo", "Agotado"], placeholder="Todos", key="exist_estados")
    texto = f3.text_input("Buscar", placeholder="Nombre o código")
    vista = inv
    if cats:
        vista = vista[vista["categoria"].isin(cats)]
    if estados:
        vista = vista[vista["estado"].isin(estados)]
    if texto:
        t = texto.lower()
        vista = vista[vista["nombre"].str.lower().str.contains(t, regex=False) | (vista["codigo_barras"] == texto)
                      | (vista["sku"].str.lower() == t)]
    cols = ["sku", "nombre", "presentacion", "categoria", "stock", "stock_minimo", "estado", "precio_venta",
            "precio_paquete", "costo", "margen_pct", "valor_costo", "codigo_barras"]
    if vista.empty:
        st.info("Ningún producto coincide con la búsqueda.")
    else:
        tarjetas(registros(vista), _tarjeta_producto, "existencias", por_pagina=12)
    st.download_button("Descargar inventario en Excel", lambda: _excel(vista[cols], "inventario"), "inventario.xlsx",
                       icon=":material/download:")


def _tarjeta_producto(r: dict) -> Tarjeta:
    ets = [(r["estado"], tono(r["estado"]))]
    if int(r["precio_venta"]) and int(r["margen_pct"]) < MARGEN_BAJO_PCT:
        ets.append(("Margen bajo", AVISO))
    datos = [("Precio und.", cop(r["precio_venta"]))]
    if int(r["precio_paquete"]):
        datos.append((f"Paquete x{int(r['unidades_paquete'])}", cop(r["precio_paquete"])))
    datos += [("Costo", cop(r["costo"])), ("Margen", f"{int(r['margen_pct'])} %"),
              ("Mínimo", int(r["stock_minimo"])), ("Valor a costo", cop(r["valor_costo"]))]
    codigo = str(r.get("codigo_barras") or "").strip()
    return Tarjeta(
        titulo=r["nombre"],
        subtitulo=" · ".join(x for x in (str(r["presentacion"]), str(r["categoria"])) if x),
        cifra=("en stock", int(r["stock"])),
        etiquetas=ets,
        datos=datos,
        nota=f"Código {r['sku']}" + (f" · barras {codigo}" if codigo else ""),
    )


_LINEAS = "entrada_lineas"


def _entrada(ctx: Ctx) -> None:
    st.caption("Registre la factura del proveedor: agregue cada producto (puede pasarlo por el lector en la "
               "casilla de búsqueda) y al final guarde todo junto. El costo promedio se actualiza solo.")
    productos = ctx.store.tabla(schema.PRODUCTOS)
    activos = productos[productos["activo"] == 1]
    por_sku = activos.set_index("sku")
    opciones = {
        f"{etiqueta(r['nombre'], r['presentacion'])}"
        + (f" · {r['codigo_barras']}" if str(r["codigo_barras"]).strip() else ""): r["sku"]
        for _, r in activos.iterrows()
    }
    lineas: list[dict] = st.session_state.setdefault(_LINEAS, [])

    leido = camara("entrada", "📷 Escanear producto")
    if leido:
        etiqueta_de = {sku: texto for texto, sku in opciones.items()}
        coincide = activos[activos["codigo_barras"].astype(str).str.strip() == leido]
        if len(coincide) == 1 and coincide.iloc[0]["sku"] in etiqueta_de:
            st.session_state["sel_entrada"] = etiqueta_de[coincide.iloc[0]["sku"]]
        else:
            st.warning(f"El código {leido} no está registrado. Asígnelo en la pestaña «Códigos de barras».",
                       icon=":material/barcode_reader:")
    elegido = st.selectbox("Producto", list(opciones), index=None, key="sel_entrada",
                           placeholder="Escriba el nombre o pase el código por el lector…")
    if elegido:
        p = por_sku.loc[opciones[elegido]]
        upp = int(p["unidades_paquete"])
        st.caption(f"Hay {stock(ctx).get(opciones[elegido], 0)} unidades · costo actual {cop(int(p['costo']))} "
                   "por unidad")
        with st.form("form_linea_entrada", clear_on_submit=True):
            c1, c2, c3 = st.columns([1.3, 1, 1.3])
            modo = c1.radio("Llega por", ["Unidades", f"Paquetes de {upp}"] if upp > 1 else ["Unidades"],
                            horizontal=True)
            cant = c2.number_input("Cantidad", min_value=1, max_value=10000, value=1, step=1)
            costo_txt = c3.text_input("Costo por unidad (factura)", value=str(int(p["costo"])))
            if st.form_submit_button("Agregar a la factura", icon=":material/add:"):
                try:
                    costo = parse_pesos(costo_txt)
                except DineroInvalidoError:
                    st.error("El costo debe ser en pesos sin decimales.")
                else:
                    unidades = int(cant) * (upp if modo.startswith("Paquetes") else 1)
                    lineas.append({"sku": opciones[elegido], "unidades": unidades, "costo_unitario": costo})
                    st.session_state.pop("sel_entrada", None)
                    st.rerun()

    if not lineas:
        return
    def _linea(x: dict) -> Fila:
        nombre = (etiqueta(por_sku.at[x["sku"], "nombre"], por_sku.at[x["sku"], "presentacion"])
                  if x["sku"] in por_sku.index else x["sku"])
        return Fila(nombre, f"{x['unidades']} und. × {cop(x['costo_unitario'])}", cop(x["unidades"] * x["costo_unitario"]))

    filas(lineas, _linea)
    total = sum(x["unidades"] * x["costo_unitario"] for x in lineas)
    st.markdown(f"**{len(lineas)}** productos · **{sum(x['unidades'] for x in lineas)}** unidades · "
                f"total de la factura **{cop(total)}**")
    nota = st.text_input("Proveedor o número de factura (opcional)", key="nota_entrada")
    c1, c2, c3 = st.columns([2, 1, 1])
    if c1.button(f"Guardar entrada de {len(lineas)} productos", type="primary", width="stretch"):
        n = ejecutar(lambda: registrar_entradas(ctx.store, [LineaEntrada(**x) for x in lineas], nota,
                                                       rol=ctx.rol),
                     lambda n: f"Entraron {n} unidades")
        if n:
            st.session_state[_LINEAS] = []
            st.rerun()
    if c2.button("Quitar el último", width="stretch"):
        lineas.pop()
        st.rerun()
    if c3.button("Vaciar", width="stretch"):
        st.session_state[_LINEAS] = []
        st.rerun()


def _form_producto(prefijo: str, base: dict | None = None) -> dict | None:
    b = base or {}
    if base is None:  # producto nuevo: el código se puede leer con la cámara (editar se hace en «Códigos»)
        leido = camara(f"{prefijo}_cam", "📷 Leer el código del producto")
        if leido:
            st.session_state[f"{prefijo}_cod"] = leido
    c1, c2 = st.columns(2)
    nombre = c1.text_input("Nombre / marca", value=b.get("nombre", ""), key=f"{prefijo}_nombre",
                           placeholder="Aguardiente Blanco del Valle")
    presentacion = c2.text_input("Presentación", value=b.get("presentacion", ""), key=f"{prefijo}_pres",
                                 placeholder="Botella 750 ml")
    cats = list(schema.CATEGORIAS)
    cat_actual = b.get("categoria", "Otros")
    categoria = c1.selectbox("Categoría", cats, index=cats.index(cat_actual) if cat_actual in cats else len(cats) - 1,
                             key=f"{prefijo}_cat")
    codigo = c2.text_input("Código de barras (escanee o escriba)", value=b.get("codigo_barras", ""),
                           key=f"{prefijo}_cod")
    c3, c4, c5 = st.columns(3)
    with c3:
        precio = _pesos("Precio de venta por unidad", int(b.get("precio_venta", 0)), key=f"{prefijo}_precio")
    with c4:
        costo = _pesos("Costo por unidad", int(b.get("costo", 0)), key=f"{prefijo}_costo")
    minimo = c5.number_input("Stock mínimo", min_value=0, max_value=10000, value=int(b.get("stock_minimo", 0)),
                             key=f"{prefijo}_min")
    c6, c7 = st.columns(2)
    upp = c6.number_input("Unidades por paquete (1 = no se vende por paquete)", min_value=1, max_value=100,
                          value=int(b.get("unidades_paquete", 1)), key=f"{prefijo}_upp",
                          help="Six-pack = 6, canasta = 30, paca = 24…")
    with c7:
        precio_paq = _pesos("Precio del paquete", int(b.get("precio_paquete", 0)), key=f"{prefijo}_ppaq")
    if None in (precio, costo, precio_paq):
        return None
    if precio and costo and costo >= precio:
        st.warning("El costo es igual o mayor que el precio de venta: revise.")
    return {
        "nombre": nombre,
        "presentacion": presentacion,
        "categoria": categoria,
        "codigo_barras": codigo,
        "precio_venta": precio,
        "costo": costo,
        "stock_minimo": int(minimo),
        "unidades_paquete": int(upp),
        "precio_paquete": precio_paq,
    }


def _productos(ctx: Ctx) -> None:
    modo = st.segmented_control("Qué quiere hacer", ["Editar un producto", "Crear un producto"],
                                default="Editar un producto", key="prod_modo", label_visibility="collapsed")
    if modo == "Crear un producto":
        _nuevo(ctx)
    else:
        _editar(ctx)


def _nuevo(ctx: Ctx) -> None:
    datos = _form_producto("nuevo")
    stock_inicial = st.number_input("Stock inicial (unidades)", min_value=0, max_value=100000, value=0)
    if datos is not None and st.button("Crear producto", type="primary"):
        sku = ejecutar(lambda: crear_producto(ctx.store, ProductoNuevo(**datos, stock_inicial=int(stock_inicial)), rol=ctx.rol),
                       "Producto creado")
        if sku:
            st.success(f"Producto creado con código {sku}.")
            for k in list(st.session_state):
                if str(k).startswith("nuevo_"):
                    del st.session_state[k]


def _editar(ctx: Ctx) -> None:
    p = _selector(ctx, "sel_editar", solo_activos=False)
    if p is None:
        st.caption("Elija el producto para cambiar precio, costo, mínimo, código o desactivarlo.")
        return
    datos = _form_producto(f"ed_{p['sku']}", p.to_dict())
    activo = st.toggle("Producto activo (se puede vender)", value=int(p["activo"]) == 1, key=f"act_{p['sku']}")
    if datos is not None and st.button("Guardar cambios", type="primary"):
        datos["activo"] = 1 if activo else 0
        if ejecutar(lambda: editar_producto(ctx.store, p["sku"], datos, rol=ctx.rol) or True, "Producto actualizado"):
            st.rerun()


def _codigos(ctx: Ctx) -> None:
    p = ctx.store.tabla(schema.PRODUCTOS)
    p = p[p["activo"] == 1]
    sin = p[p["codigo_barras"].fillna("").astype(str).str.strip() == ""]
    st.markdown(
        f"**{len(sin)}** de {len(p)} productos todavía no tienen código de barras. Elija el producto, "
        "ponga el cursor en la casilla del código y páselo por el lector (o léalo con la cámara del celular). "
        "También puede hacerlo desde "
        "**Vender**: si el lector lee un código desconocido, el programa le pregunta qué producto es."
    )
    # Primero los que no tienen código, para ir uno tras otro.
    orden = pd.concat([sin, p[~p.index.isin(sin.index)]])
    opciones = {
        f"{etiqueta(r['nombre'], r['presentacion'])}" + ("" if str(r["codigo_barras"]).strip() == ""
                                                         else f" · ya tiene {r['codigo_barras']}"): r["sku"]
        for _, r in orden.iterrows()
    }
    leido = camara("codigos", "📷 Leer código de barras")
    if leido:
        st.session_state["cod_asignar"] = leido
        st.toast(f"Código leído: {leido}. Ahora elija el producto y guarde.", icon=":material/barcode_reader:")
    with st.form("form_codigo", clear_on_submit=True, border=True):
        elegido = st.selectbox("Producto", list(opciones), index=None, placeholder="Escriba para buscar…")
        codigo = st.text_input("Código de barras", placeholder="Pase el producto por el lector o use la cámara",
                               key="cod_asignar")
        if st.form_submit_button("Guardar código", type="primary"):
            if not elegido:
                st.error("Elija el producto.")
            elif ejecutar(lambda: asignar_codigo(ctx.store, opciones[elegido], codigo, rol=ctx.rol) or True, "Código guardado"):
                st.rerun()


def _fila_carga(f: dict) -> Fila:
    contado = f.get("stock_inicial")
    det = " · ".join(x for x in (str(f["presentacion"]), str(f["categoria"]),
                                 f"costo {cop(f['costo'])}",
                                 "stock sin cambio" if contado is None else f"contado {int(contado)}") if x)
    return Fila(f["nombre"], det, cop(f["precio_venta"]))


def _carga(ctx: Ctx) -> None:
    st.markdown(
        "Para poner el inventario real: descargue **sus productos actuales**, corrija precio y costo, "
        "escriba en *stock_inicial* lo que contó en el estante (vacío = no tocar el stock) y súbala aquí. "
        "Los productos que ya existen se actualizan; los nuevos se crean. Lo que no vendan, desactívelo "
        "en Productos."
    )
    productos = ctx.store.tabla(schema.PRODUCTOS)
    c1, c2 = st.columns(2)
    c1.download_button("Descargar mis productos actuales",
                       lambda: _excel(catalogo.plantilla_desde_productos(productos), "productos"),
                       "mis_productos.xlsx", icon=":material/download:", type="primary", width="stretch")
    c2.download_button(f"Descargar catálogo base ({len(catalogo.leer_catalogo_base())} productos)",
                       lambda: _excel(catalogo.plantilla_carga(), "productos"),
                       "plantilla_inventario_estanco.xlsx", icon=":material/download:", width="stretch")
    archivo = st.file_uploader("Subir plantilla llena (.xlsx)", type=["xlsx"])
    if not archivo:
        return
    try:
        df = pd.read_excel(archivo, dtype=object)
    except Exception:  # noqa: BLE001 - archivo del usuario
        st.error("No pude leer el archivo. Verifique que sea la plantilla en formato .xlsx.")
        return
    filas, errores = catalogo.validar_carga(df)
    st.markdown(f"**{len(filas)}** productos listos · **{len(errores)}** con errores.")
    for e in errores[:20]:
        st.warning(e)
    if filas:
        lista_filas(filas[:50], _fila_carga)
        if len(filas) > 50:
            st.caption(f"Se muestran 50 de {len(filas)}; se cargan todos.")
        if st.button(f"Cargar {len(filas)} productos", type="primary"):
            res = ejecutar(lambda: cargar_catalogo(ctx.store, filas, rol=ctx.rol))
            if res:
                st.success(f"Listo: {res.creados} nuevos, {res.actualizados} actualizados, "
                           f"{res.stock_cambiado} con stock contado.")
