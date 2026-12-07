"""Datos del negocio, base de datos, respaldo y modo demostración."""
from __future__ import annotations

import streamlit as st

from core import config, demo
from core.timeutil import BOGOTA, now_utc
from views.contexto import Ctx, ejecutar


def render(ctx: Ctx) -> None:
    st.title("Ajustes")

    st.subheader("Datos del negocio")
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
            if ejecutar(lambda: config.guardar(ctx.store, valores) or True, "Datos guardados"):
                st.rerun()

    st.subheader("Base de datos y respaldo")
    st.markdown(f"Base: **{ctx.store.backend.descripcion()}**")
    if ctx.store.sha:
        st.caption(f"Versión {ctx.store.sha[:7]}")
    c1, c2 = st.columns(2)
    c1.download_button(
        "Descargar respaldo completo (Excel)",
        ctx.store.exportar(),
        f"respaldo_estanco_{now_utc().astimezone(BOGOTA):%Y%m%d_%H%M}.xlsx",
        icon=":material/backup:",
        width="stretch",
    )
    if c2.button("Volver a leer la base", icon=":material/sync:", width="stretch"):
        ctx.store.cargar()
        st.rerun()

    st.subheader("Demostración")
    if ctx.es_demo:
        st.info("La base tiene datos de demostración: precios de ejemplo y 30 días de ventas simuladas.")
    with st.expander("Opciones de demostración"):
        st.markdown("**Cargar datos de demostración** reemplaza TODA la base con el catálogo y ventas simuladas.")
        ok_demo = st.checkbox("Entiendo que se reemplaza toda la base", key="ok_demo")
        if st.button("Cargar datos de demostración", disabled=not ok_demo):
            if ejecutar(lambda: demo.cargar_demo(ctx.store) or True, "Demostración cargada"):
                st.rerun()
        st.divider()
        st.markdown("**Empezar con datos reales** borra ventas, movimientos y cierres de caja. "
                    "Puede conservar el catálogo (queda con stock en cero) o borrarlo también.")
        conservar = st.toggle("Conservar el catálogo de productos", value=True)
        ok_real = st.checkbox("Entiendo que esto borra las ventas y el stock", key="ok_real")
        if st.button("Empezar con datos reales", type="primary", disabled=not ok_real):
            if ejecutar(lambda: demo.empezar_en_limpio(ctx.store, conservar) or True, "Listo para operar"):
                st.rerun()

    st.subheader("Acerca del programa")
    st.markdown(
        "**SAVA Stock** · suscripción, hecho por SAVA Software (Buga, Valle del Cauca).  \n"
        "Incluye: marca del negocio, venta con código de barras, inventario con alertas de stock mínimo, "
        "cuadre de caja, reportes en PDF y resumen con IA.  \n"
        "SAVA no emite factura electrónica DIAN: trabaja junto al facturador del negocio."
    )
