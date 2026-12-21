"""Negocios: crea los negocios que comparten esta app (solo el perfil maestro de SAVA, en la app principal)."""
from __future__ import annotations

from urllib.parse import urlsplit

import streamlit as st

from core import tenants
from views.contexto import Ctx, directorio_negocios, ejecutar, store_de
from views.ui import encabezado

_NUEVO = "negocio_nuevo"


def _base_url() -> str:
    try:
        partes = urlsplit(str(st.context.url))
        return f"{partes.scheme}://{partes.netloc}"  # sin la ruta de la página (/negocios)
    except Exception:  # noqa: BLE001 - sin URL (pruebas o servidor viejo): se muestra solo el parámetro
        return ""


def enlace(slug: str) -> str:
    return f"{_base_url()}/?n={slug}"


def render(ctx: Ctx) -> None:
    encabezado("Negocios", "Un enlace, una base y un administrador para cada negocio", "Solo SAVA")
    _recien_creado()
    _lista()
    _formulario(ctx)


def _recien_creado() -> None:
    nuevo = st.session_state.get(_NUEVO)
    if not nuevo:
        return
    with st.container(border=True):
        st.success(f"Listo: **{nuevo['nombre']}**", icon=":material/check_circle:")
        st.markdown(f"Enlace: `{enlace(nuevo['slug'])}`")
        st.markdown(f"Usuario: `{nuevo['usuario']}` · Clave: `{nuevo['clave']}`")
        st.caption("La clave se muestra solo ahora: en la base queda cifrada. Cópiela y entréguela al negocio; "
                   "el administrador puede cambiarla en Usuarios.")
        if st.button("Ya la copié", key="negocio_copiada"):
            del st.session_state[_NUEVO]
            st.rerun()


def _lista() -> None:
    negocios = directorio_negocios().listar()
    st.subheader("Negocios creados", anchor=False)
    if not negocios:
        st.caption("Todavía no hay negocios creados.")
        return
    if len(negocios) >= tenants.MAX_RECOMENDADO:
        st.warning(f"Se recomiendan hasta {tenants.MAX_RECOMENDADO} negocios por repositorio de datos. Para otro "
                   "negocio, use un repositorio de datos y una app aparte (mismo código).", icon=":material/dns:")
    for n in negocios:
        st.markdown(f"**{n.nombre}**  \n`{enlace(n.slug)}` · carpeta de datos: `{n.carpeta}/`")


def _formulario(ctx: Ctx) -> None:
    st.subheader("Nuevo negocio", anchor=False)
    with st.form("nuevo_negocio", clear_on_submit=False):
        nombre = st.text_input("Nombre del negocio", max_chars=60)
        slug = st.text_input("Enlace (opcional)", help="Si lo deja vacío se arma con el nombre: estanco-ana.")
        clave = st.text_input("Clave del administrador (opcional, mínimo 8 caracteres)", type="password",
                              help="Si la deja vacía, SAVA genera una.")
        if st.form_submit_button("Crear negocio", type="primary"):
            hecho = ejecutar(lambda: tenants.alta(
                directorio_negocios(), store_de, nombre, slug, clave=clave or None, rol=ctx.rol))
            if hecho:
                st.session_state[_NUEVO] = {"nombre": hecho.negocio.nombre, "slug": hecho.negocio.slug,
                                            "usuario": hecho.usuario, "clave": hecho.clave}
                st.rerun()
