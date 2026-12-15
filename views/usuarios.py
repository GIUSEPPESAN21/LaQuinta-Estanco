"""Usuarios: el administrador o el maestro de SAVA crean los usuarios y revisan la bitácora."""
from __future__ import annotations

import streamlit as st

from core import auth, schema, usuarios
from core.permisos import ADMIN, MAESTRO, ROLES_DEL_PROGRAMA, VENDEDOR, VER_BITACORA, nombre_rol, puede
from views.contexto import Ctx, ejecutar
from views.tarjetas import INFO, NEUTRO, OK, Fila, Tarjeta, fecha_corta, filas, registros, tarjetas
from views.ui import encabezado


def render(ctx: Ctx) -> None:
    encabezado("Usuarios", "Quién entra al programa y con qué perfil")
    if puede(ctx.rol, VER_BITACORA):
        t1, t2 = st.tabs(["Usuarios", "Bitácora"])
        with t1:
            _usuarios(ctx)
        with t2:
            _bitacora(ctx)
    else:
        _usuarios(ctx)


def _usuarios(ctx: Ctx) -> None:
    df = usuarios.lista(ctx.store)
    st.caption("Cada trabajador entra con su propio usuario y clave. **Vendedor** ve Vender, Mi turno y Mis ventas; "
               "**Administrador** y **Maestro SAVA** ven todo el panel. Las claves se guardan cifradas: nadie puede leerlas, "
               "solo cambiarlas.")
    if df.empty:
        st.info("Todavía no hay usuarios creados en el programa.")
    else:
        tarjetas(df.to_dict("records"), _tarjeta_usuario, "usuarios", por_pagina=12)
    if ctx.reservados:
        st.caption("Usuarios de SAVA y de la configuración (no se cambian aquí): "
                   + ", ".join(sorted(ctx.reservados)))
    if not ctx.reservados and not _hay_jefe(df):
        st.warning("Cree primero su propio usuario con perfil **Maestro SAVA** o **Administrador**. Mientras no "
                   "exista, el programa entra con la clave única y los vendedores no pueden entrar. En cuanto lo "
                   "cree, la clave única deja de servir y se entra con usuario y clave.")

    st.subheader("Crear usuario", anchor=False)
    with st.form("form_usuario_nuevo", clear_on_submit=True):
        c1, c2 = st.columns(2)
        nombre = c1.text_input("Nombre de la persona")
        usuario = c2.text_input("Usuario para entrar", placeholder="ej. ana.gomez")
        perfil = st.radio("Perfil", ROLES_DEL_PROGRAMA, format_func=nombre_rol,
                          index=ROLES_DEL_PROGRAMA.index(VENDEDOR), horizontal=True)
        c3, c4 = st.columns(2)
        clave = c3.text_input(f"Clave (mínimo {auth.LARGO_MINIMO_CLAVE} caracteres)", type="password")
        repetida = c4.text_input("Repita la clave", type="password")
        if st.form_submit_button("Crear usuario", type="primary"):
            hecho = ejecutar(lambda: usuarios.crear_usuario(
                ctx.store, usuario, nombre, perfil, clave, repetida, rol=ctx.rol, creado_por=ctx.usuario,
                reservados=ctx.reservados), "Usuario creado. Ya puede entrar con su clave.")
            if hecho:
                st.rerun()

    if df.empty:
        return
    st.subheader("Cambiar un usuario", anchor=False)
    elegido = st.selectbox("Usuario", df["usuario"].tolist(), key="usuario_elegido",
                           format_func=lambda u: f"{u} · {df.set_index('usuario').at[u, 'nombre']}")
    fila = df.set_index("usuario").loc[elegido]
    activo = bool(int(fila["activo"]))
    with st.form("form_clave", clear_on_submit=True):
        c1, c2 = st.columns(2)
        nueva = c1.text_input("Clave nueva", type="password")
        otra = c2.text_input("Repita la clave nueva", type="password")
        if st.form_submit_button("Cambiar clave"):
            ejecutar(lambda: usuarios.cambiar_clave(ctx.store, elegido, nueva, otra, rol=ctx.rol) or True,
                     "Clave cambiada")
    otros = [r for r in ROLES_DEL_PROGRAMA if r != fila["rol"]]
    c0, c1, c2 = st.columns([1.2, 1, 1], vertical_alignment="bottom")
    otro_perfil = c0.selectbox("Nuevo perfil", otros, format_func=nombre_rol, key=f"nuevo_perfil_{elegido}")
    if c1.button("Cambiar perfil", width="stretch", disabled=elegido == ctx.usuario):
        if ejecutar(lambda: usuarios.cambiar_perfil(ctx.store, elegido, otro_perfil, rol=ctx.rol,
                                                    actor=ctx.usuario) or True, "Perfil cambiado"):
            st.rerun()
    etiqueta = "Activar" if not activo else "Desactivar"
    if c2.button(etiqueta, width="stretch", disabled=activo and elegido == ctx.usuario,
                 type="secondary" if activo else "primary"):
        if ejecutar(lambda: usuarios.activar(ctx.store, elegido, not activo, rol=ctx.rol,
                                             actor=ctx.usuario) or True, "Usuario activado" if not activo else "Usuario desactivado"):
            st.rerun()


def _hay_jefe(df) -> bool:
    """Hay un administrador o maestro activo creado en el programa."""
    if df.empty:
        return False
    return bool((df["activo"].astype(int).eq(1) & df["rol"].isin([ADMIN, MAESTRO])).any())


def _bitacora(ctx: Ctx) -> None:
    bit = ctx.store.tabla(schema.BITACORA)
    st.caption("Cada cambio guardado con sesión iniciada: quién, cuándo y qué. Se guardan los últimos 5.000.")
    if bit.empty:
        st.info("Todavía no hay cambios anotados.")
        return
    quien = st.multiselect("Filtrar por usuario", sorted(bit["usuario"].unique()))
    if quien:
        bit = bit[bit["usuario"].isin(quien)]
    vista = bit.sort_values("id", ascending=False).head(500)
    filas(registros(vista), _fila_bitacora, "bitacora", por_pagina=25)


def _fila_bitacora(r: dict) -> Fila:
    return Fila(str(r["accion"]), f"{r['usuario']} · {nombre_rol(r['rol'])}",
                str(r["hora_local"]), fecha_corta(r["fecha_local"]))


def _tarjeta_usuario(r: dict) -> Tarjeta:
    activo = bool(int(r["activo"]))
    return Tarjeta(
        titulo=str(r["nombre"] or r["usuario"]),
        subtitulo=f"Usuario: {r['usuario']}",
        etiquetas=[(nombre_rol(r["rol"]), INFO), ("Activo", OK) if activo else ("Desactivado", NEUTRO)],
    )
