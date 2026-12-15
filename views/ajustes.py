"""Datos del negocio, base de datos, respaldo y modo demostración."""
from __future__ import annotations

import streamlit as st

from core import config, demo
from core.timeutil import BOGOTA, now_utc
from views.contexto import Ctx, ejecutar
from views.ui import encabezado, sello_sava


def render(ctx: Ctx) -> None:
    encabezado("Ajustes", "Datos del negocio y respaldo" if not ctx.es_demo else "Datos del negocio, respaldo y demostración")

    st.subheader("Datos del negocio", anchor=False)
    with st.form("negocio"):
        valores = {}
        for clave, etiqueta in config.ETIQUETAS.items():
            valores[clave] = st.text_input(etiqueta, value=ctx.cfg.get(clave, ""))
        c1, c2 = st.columns(2)
        valores["caja.base_inicial"] = c1.text_input("Base de caja habitual (pesos)",
                                                     value=ctx.cfg.get("caja.base_inicial", "0"))
        edad = c2.toggle("Pedir confirmación de mayoría de edad en cada venta",
                         value=ctx.cfg.get("venta.verificar_edad", "si") == "si")
        valores["venta.verificar_edad"] = "si" if edad else "no"
        if st.form_submit_button("Guardar", type="primary"):
            if ejecutar(lambda: config.guardar(ctx.store, valores, rol=ctx.rol) or True, "Datos guardados"):
                st.rerun()

    st.subheader("Base de datos y respaldo", anchor=False)
    st.markdown(f"Base: **{ctx.store.backend.descripcion()}**")
    estado = ctx.store.estado_sync()
    if estado.en_conflicto:
        st.error("El archivo de la base cambió en la nube por fuera del programa (alguien lo editó a mano). "
                 "Los cambios hechos aquí NO se han publicado. Descargue el respaldo y elija qué hacer.")
        if st.button("Publicar la versión del programa encima de la de la nube", type="primary"):
            if ejecutar(lambda: ctx.store.forzar_mi_version() or True, "Versión publicada"):
                st.rerun()
    elif estado.error:
        st.warning(estado.error)
    if ctx.store.sha:
        st.caption(f"Versión {ctx.store.sha[:7]}")
    c1, c2 = st.columns(2)
    c1.download_button(
        "Descargar respaldo completo (Excel)",
        ctx.store.exportar,
        f"respaldo_estanco_{now_utc().astimezone(BOGOTA):%Y%m%d_%H%M}.xlsx",
        icon=":material/backup:",
        width="stretch",
    )
    if c2.button("Volver a leer la base", icon=":material/sync:", width="stretch",
                 disabled=estado.pendiente, help="Disponible cuando todo esté guardado en la nube."):
        ctx.store.cargar()
        st.rerun()

    if ctx.es_demo:
        _demostracion(ctx)
    else:
        st.caption("Programa en operación con datos reales: las opciones de demostración están desactivadas.")

    _acerca()


def _demostracion(ctx: Ctx) -> None:
    """Solo mientras la base está en modo demostración: con datos reales no hay botón que la borre."""
    st.subheader("Demostración", anchor=False)
    st.info("La base tiene datos de demostración: precios de ejemplo y 30 días de ventas simuladas.")
    with st.expander("Opciones de demostración"):
        st.markdown("**Cargar datos de demostración** reemplaza TODA la base con el catálogo y ventas simuladas.")
        ok_demo = st.checkbox("Entiendo que se reemplaza toda la base", key="ok_demo")
        if st.button("Cargar datos de demostración", disabled=not ok_demo):
            if ejecutar(lambda: demo.cargar_demo(ctx.store) or True, "Demostración cargada"):
                st.rerun()
        st.divider()
        st.markdown("**Empezar con datos reales** borra ventas, movimientos y cierres de caja. "
                    "Puede conservar el catálogo (queda con stock en cero, sin los códigos de barras de "
                    "ejemplo y marcado para revisar precios) o borrarlo también. Después vaya a "
                    "Inventario → Carga masiva → «Descargar mis productos actuales».")
        conservar = st.toggle("Conservar el catálogo de productos", value=True)
        ok_real = st.checkbox("Entiendo que esto borra las ventas y el stock", key="ok_real")
        if st.button("Empezar con datos reales", type="primary", disabled=not ok_real):
            if ejecutar(lambda: demo.empezar_en_limpio(ctx.store, conservar) or True, "Listo para operar"):
                st.rerun()


def _acerca() -> None:
    st.subheader("Acerca del programa", anchor=False)
    with st.container(border=True):
        izq, der = st.columns([1, 2.2], vertical_alignment="center")
        with izq:
            sello_sava(fondo_oscuro=False)
        der.markdown(
            "**SAVA Stock** · suscripción.  \n"
            "Incluye: marca del negocio, venta con código de barras, inventario con alertas de stock mínimo, "
            "cuadre de caja, reportes en PDF y resumen con IA. Soporte y mejoras con SAVA Care.  \n"
            "SAVA no emite factura electrónica DIAN: trabaja junto al facturador del negocio."
        )
