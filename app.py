"""Estanco La Quinta · SAVA Stock. Solo enrutado, sesión y acceso."""
from __future__ import annotations

import streamlit as st

from core import auth
from views import ajustes, caja, inicio, inventario, reportes, vender, ventas
from views.contexto import estado_guardado, hay_nube, obtener_ctx, secreto

st.set_page_config(page_title="Estanco La Quinta · SAVA Stock", page_icon=":material/liquor:", layout="wide")
# Menos espacio vacío arriba: más contenido a la vista (solo selectores data-testid estables).
st.html("<style>[data-testid='stMainBlockContainer']{padding-top:2.2rem;padding-bottom:2rem}</style>")


def _login(nombre: str) -> None:
    _, centro, _ = st.columns([1, 1.2, 1])
    with centro:
        st.markdown(f"## {nombre}")
        st.caption("Inventario y ventas · SAVA Stock")
        configurada = secreto("APP_PASSWORD")
        if not configurada and not hay_nube():
            configurada = "demo"
            st.info("Modo demostración sin base en la nube. Clave: **demo**")
        if not configurada:
            st.error("Falta APP_PASSWORD en los secrets de Streamlit. Ver DEPLOY.md.")
            st.stop()
        fallidos = st.session_state.get("intentos_fallidos", 0)
        if auth.bloqueado(fallidos):
            st.error("Demasiados intentos fallidos. Cierre esta pestaña y vuelva a intentarlo más tarde.")
            st.stop()
        with st.form("login"):
            clave = st.text_input("Clave", type="password")
            if st.form_submit_button("Entrar", type="primary", width="stretch"):
                if auth.clave_valida(clave, configurada):
                    st.session_state["autenticado"] = True
                    st.session_state["intentos_fallidos"] = 0
                    st.rerun()
                st.session_state["intentos_fallidos"] = fallidos + 1
                st.error("Clave incorrecta.")


def main() -> None:
    ctx = obtener_ctx()
    nombre = ctx.cfg.get("negocio.nombre", "Estanco La Quinta")
    if not st.session_state.get("autenticado"):
        _login(nombre)
        return

    with st.sidebar:
        st.markdown(f"### {nombre}")
        st.caption(ctx.cfg.get("negocio.ciudad", ""))
        if ctx.es_demo:
            st.warning("Datos de demostración", icon=":material/science:")
        if not ctx.en_la_nube:
            st.caption("Sin base en la nube: los cambios se pierden al reiniciar.")
        estado_guardado(ctx)

    paginas = [
        st.Page(lambda: inicio.render(ctx), title="Hoy", icon=":material/today:", url_path="hoy", default=True),
        st.Page(lambda: vender.render(ctx), title="Vender", icon=":material/point_of_sale:", url_path="vender"),
        st.Page(lambda: inventario.render(ctx), title="Inventario", icon=":material/inventory_2:", url_path="inventario"),
        st.Page(lambda: ventas.render(ctx), title="Ventas", icon=":material/receipt_long:", url_path="ventas"),
        st.Page(lambda: caja.render(ctx), title="Cuadre de caja", icon=":material/payments:", url_path="caja"),
        st.Page(lambda: reportes.render(ctx), title="Reportes e IA", icon=":material/insights:", url_path="reportes"),
        st.Page(lambda: ajustes.render(ctx), title="Ajustes", icon=":material/settings:", url_path="ajustes"),
    ]
    nav = st.navigation(paginas)
    with st.sidebar:
        st.divider()
        if st.button("Salir", icon=":material/logout:", width="stretch"):
            st.session_state.clear()
            st.rerun()
        st.caption("SAVA Stock · hecho por SAVA Software")
    nav.run()


main()
