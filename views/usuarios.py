"""Usuarios: el administrador o el maestro de SAVA crean, editan y revisan a cada persona.

Pantalla interactiva: resumen arriba, búsqueda y filtros que responden mientras se escribe, una tarjeta por
persona y ventanas encima para crear y editar (datos, clave, perfil y acceso, actividad).
Toda regla vive en `core/usuarios.py`; aquí solo se pinta y se llama.
"""
from __future__ import annotations

from html import escape

import streamlit as st

from core import auth, schema, usuarios
from core.permisos import ADMIN, MAESTRO, ROLES_DEL_PROGRAMA, VENDEDOR, VER_BITACORA, nombre_rol, puede
from views.contexto import Ctx, ejecutar
from views.tarjetas import INFO, NEUTRO, OK, Fila, Tarjeta, fecha_corta, filas, html_tarjeta, registros
from views.ui import encabezado, fila_metricas

_POR_PAGINA = 12
_ESTADOS = {"Todos": "todos", "Activos": "activos", "Desactivados": "desactivados"}
_QUE_VE = {
    MAESTRO: "Igual que el administrador. Es el usuario de SAVA para soporte y auditoría.",
    ADMIN: "Ve todo el panel: inventario, ventas, caja, reportes, usuarios y ajustes.",
    VENDEDOR: "Vender, Mi turno y Mis ventas. No ve costos, reportes ni usuarios.",
}
# Llaves de estado de las ventanas (se limpian al cerrar).
_NUEVO, _EDITAR = "usr_nuevo", "usr_editar"


def render(ctx: Ctx) -> None:
    encabezado("Usuarios", "Quién entra al programa, con qué perfil y sus datos")
    if puede(ctx.rol, VER_BITACORA):
        t1, t2 = st.tabs(["Usuarios", "Bitácora"])
        with t1:
            _usuarios(ctx)
        with t2:
            _bitacora(ctx)
    else:
        _usuarios(ctx)


# ------------------------------------------------------------------------- lista
def _usuarios(ctx: Ctx) -> None:
    df = usuarios.lista(ctx.store)
    r = usuarios.resumen(df)
    m1 = m2 = m3 = m4 = fila_metricas("usuarios")
    m1.metric("Activos", r["activos"], border=True)
    m2.metric("Administración", r[ADMIN] + r[MAESTRO], border=True, help="Administradores y Maestro SAVA activos")
    m3.metric("Vendedores", r[VENDEDOR], border=True)
    m4.metric("Desactivados", r["desactivados"], border=True)

    if not ctx.reservados and not _hay_jefe(df):
        st.warning("Cree primero su propio usuario con perfil **Maestro SAVA** o **Administrador**. Mientras no "
                   "exista, el programa entra con la clave única y los vendedores no pueden entrar. En cuanto lo "
                   "cree, la clave única deja de servir y se entra con usuario y clave.")

    with st.container(horizontal=True, vertical_alignment="bottom", gap="small", key="usr_barra"):
        texto = st.text_input("Buscar", key="usr_buscar", type="search", live=True,
                              placeholder="Nombre, usuario, teléfono, documento o cargo")
        st.button("Nuevo usuario", type="primary", icon=":material/person_add:", key="usr_btn_nuevo",
                  on_click=_abrir_nuevo, width="content")
    with st.container(horizontal=True, gap="medium", key="usr_filtros"):
        perfiles = st.pills("Perfil", ROLES_DEL_PROGRAMA, format_func=nombre_rol, selection_mode="multi",
                            key="usr_perfiles")
        estado = st.segmented_control("Estado", list(_ESTADOS), default="Todos", key="usr_estado")

    if df.empty:
        st.info("Todavía no hay usuarios creados en el programa. Toque **Nuevo usuario** para crear el primero.")
    else:
        vista = usuarios.filtrar(df, texto or "", perfiles or [], _ESTADOS.get(estado or "Todos", "todos"))
        if vista.empty:
            st.info("Nadie coincide con la búsqueda o los filtros.")
        else:
            st.caption("Toque **Editar** en una persona para cambiar su nombre, datos, clave, perfil o acceso. "
                       "Las claves se guardan cifradas: nadie puede leerlas, solo cambiarlas.")
            _tarjetas(ctx, registros(vista))
    if ctx.reservados:
        st.caption("Usuarios de SAVA y de la configuración (no se cambian aquí): "
                   + ", ".join(sorted(ctx.reservados)))

    # Las ventanas se abren con una marca en la sesión, así siguen abiertas mientras se usan.
    if st.session_state.get(_NUEVO):
        _nuevo(ctx, set(df["usuario"]) | set(ctx.reservados))
    elif (elegido := st.session_state.get(_EDITAR)) and elegido in set(df["usuario"]):
        _editar(ctx, elegido)


def _tarjetas(ctx: Ctx, gente: list[dict]) -> None:
    clave = "vermas_usuarios"
    n = min(len(gente), st.session_state.get(clave, _POR_PAGINA))
    bit = ctx.store.tabla(schema.BITACORA)
    with st.container(horizontal=True, gap="small"):
        for r in gente[:n]:
            u = str(r["usuario"])
            with st.container(border=True, key=f"caja_usuario_{u}"):
                st.markdown(html_usuario(r, propio=u == ctx.usuario, actividad=usuarios.actividad(bit, u)),
                            unsafe_allow_html=True)
                st.button("Editar", key=f"editar_usuario_{u}", icon=":material/edit:", width="stretch",
                          on_click=_abrir_editar, args=(u,))
    if len(gente) > _POR_PAGINA:
        st.caption(f"Mostrando {n} de {len(gente)}")
    if n < len(gente):
        faltan = len(gente) - n
        if st.button(f"Ver {min(faltan, _POR_PAGINA)} más (quedan {faltan})", icon=":material/expand_more:",
                     width="stretch", key="btn_vermas_usuarios"):
            st.session_state[clave] = n + _POR_PAGINA
            st.rerun()


def html_usuario(r: dict, *, propio: bool = False, actividad: usuarios.Actividad | None = None) -> str:
    """Tarjeta de una persona: iniciales, nombre, usuario, etiquetas y sus datos de contacto."""
    activo = bool(int(r["activo"]))
    rol = str(r["rol"])
    ets = [(nombre_rol(rol), INFO), ("Activo", OK) if activo else ("Desactivado", NEUTRO)]
    if propio:
        ets.append(("Usted", INFO))
    datos: list[tuple[str, object]] = []
    for campo, etiqueta in (("telefono", "Teléfono"), ("documento", "Documento"), ("correo", "Correo")):
        if str(r.get(campo, "") or ""):
            datos.append((etiqueta, r[campo]))
    if actividad is not None and actividad.cambios:
        datos.append(("Último cambio", f"{fecha_corta(actividad.ultima_fecha)} {actividad.ultima_hora}".strip()))
    sub = f"Usuario: {r['usuario']}"
    if str(r.get("cargo", "") or ""):
        sub += f" · {r['cargo']}"
    t = Tarjeta(titulo=str(r["nombre"] or r["usuario"]), subtitulo=sub, etiquetas=ets, datos=datos)
    tarjeta = html_tarjeta(t).replace('class="lq-tj"', 'class="lq-tj lq-tj-plana"', 1)
    clase = "lq-av-apagado" if not activo else f"lq-av-{rol}"
    avatar = f'<div class="lq-av {clase}">{escape(usuarios.iniciales(str(r["nombre"] or r["usuario"])))}</div>'
    return f'<div class="lq-us">{avatar}{tarjeta}</div>'


def _hay_jefe(df) -> bool:
    """Hay un administrador o maestro activo creado en el programa."""
    if df.empty:
        return False
    return bool((df["activo"].astype(int).eq(1) & df["rol"].isin([ADMIN, MAESTRO])).any())


# ------------------------------------------------------------------- ventanas
def _borrar_escrito() -> None:
    """Lo escrito en las ventanas no se queda en la sesión (y menos las claves)."""
    for k in [k for k in st.session_state if str(k).startswith(("nu_", "ed_"))]:
        del st.session_state[k]


def _abrir_nuevo() -> None:
    _borrar_escrito()
    st.session_state.pop(_EDITAR, None)
    st.session_state[_NUEVO] = True


def _abrir_editar(usuario: str) -> None:
    _borrar_escrito()
    st.session_state.pop(_NUEVO, None)
    st.session_state[_EDITAR] = usuario


def _cerrar() -> None:
    st.session_state.pop(_NUEVO, None)
    st.session_state.pop(_EDITAR, None)
    _borrar_escrito()


def _medidor(clave: str) -> None:
    """Barra de seguridad de la clave, que cambia mientras se escribe."""
    f = usuarios.fuerza_clave(clave)
    st.progress(f.puntos / 4, text=f"Seguridad de la clave: **{f.texto}**")
    if f.consejo:
        st.caption(f.consejo)


def _sugerir(ocupados: frozenset[str]) -> None:
    """Al escribir el nombre, propone el usuario (mientras la persona no lo haya cambiado a mano)."""
    sugerido = usuarios.sugerir_usuario(st.session_state.get("nu_nombre", ""), ocupados)
    escrito = st.session_state.get("nu_usuario", "")
    if not escrito or escrito == st.session_state.get("nu_sugerido", ""):
        st.session_state["nu_usuario"] = sugerido
    st.session_state["nu_sugerido"] = sugerido


@st.dialog("Nuevo usuario", width="medium", icon=":material/person_add:", on_dismiss=_cerrar)
def _nuevo(ctx: Ctx, ocupados: set[str]) -> None:
    ocupados_f = frozenset(auth.normalizar_usuario(o) for o in ocupados)
    c1, c2 = st.columns(2)
    nombre = c1.text_input("Nombre de la persona", key="nu_nombre", live=True, on_change=_sugerir,
                           args=(ocupados_f,), placeholder="ej. Ana Gómez")
    usuario = c2.text_input("Usuario para entrar", key="nu_usuario", placeholder="ej. ana.gomez",
                            help="Se propone solo a partir del nombre; puede cambiarlo. Después no se cambia.")
    if usuario and auth.normalizar_usuario(usuario) in ocupados_f:
        st.caption(f":red[El usuario «{usuario}» ya existe. Pruebe con "
                   f"«{usuarios.sugerir_usuario(nombre or usuario, ocupados_f)}».]")
    perfil = st.segmented_control("Perfil", ROLES_DEL_PROGRAMA, format_func=nombre_rol, default=VENDEDOR,
                                  key="nu_perfil", width="stretch") or VENDEDOR
    st.caption(_QUE_VE[perfil])
    c3, c4 = st.columns(2)
    clave = c3.text_input(f"Clave (mínimo {auth.LARGO_MINIMO_CLAVE} caracteres)", type="password",
                          key="nu_clave", live=True)
    repetida = c4.text_input("Repita la clave", type="password", key="nu_repetida", live=True)
    _medidor(clave)
    if repetida and clave != repetida:
        st.caption(":red[Las dos claves no coinciden.]")
    with st.expander("Datos de contacto (opcional)", icon=":material/contact_phone:"):
        d1, d2 = st.columns(2)
        cargo = d1.text_input("Cargo", key="nu_cargo", placeholder="ej. Cajera de la noche")
        telefono = d2.text_input("Teléfono", key="nu_telefono", type="phone", placeholder="300 123 4567")
        d3, d4 = st.columns(2)
        documento = d3.text_input("Documento", key="nu_documento", placeholder="Cédula, sin puntos")
        correo = d4.text_input("Correo", key="nu_correo", type="email", placeholder="nombre@gmail.com")
    if st.button("Crear usuario", type="primary", icon=":material/check:", width="stretch", key="nu_crear"):
        hecho = ejecutar(lambda: usuarios.crear_usuario(
            ctx.store, usuario, nombre, perfil, clave, repetida, rol=ctx.rol, creado_por=ctx.usuario,
            reservados=ctx.reservados, telefono=telefono, documento=documento, correo=correo, cargo=cargo),
            "Usuario creado. Ya puede entrar con su clave.")
        if hecho:
            _cerrar()
            st.rerun()


@st.dialog("Editar usuario", width="medium", icon=":material/manage_accounts:", on_dismiss=_cerrar)
def _editar(ctx: Ctx, usuario: str) -> None:
    df = usuarios.lista(ctx.store)
    fila = df[df["usuario"] == usuario].iloc[0].to_dict()
    propio = usuario == ctx.usuario
    st.markdown(html_usuario(fila, propio=propio), unsafe_allow_html=True)
    t1, t2, t3, t4 = st.tabs(["Datos", "Clave", "Perfil y acceso", "Actividad"])
    with t1:
        _tab_datos(ctx, fila)
    with t2:
        _tab_clave(ctx, usuario, propio)
    with t3:
        _tab_perfil(ctx, fila, propio)
    with t4:
        _tab_actividad(fila, ctx.store.tabla(schema.BITACORA))


def _tab_datos(ctx: Ctx, fila: dict) -> None:
    u = fila["usuario"]
    actual = usuarios.Datos.de_fila(fila)
    with st.form(f"ed_datos_{u}", border=False):
        c1, c2 = st.columns(2)
        nombre = c1.text_input("Nombre de la persona", value=actual.nombre)
        cargo = c2.text_input("Cargo", value=actual.cargo, placeholder="ej. Cajera de la noche")
        c3, c4 = st.columns(2)
        telefono = c3.text_input("Teléfono", value=actual.telefono, type="phone", placeholder="300 123 4567")
        documento = c4.text_input("Documento", value=actual.documento, placeholder="Cédula, sin puntos")
        correo = st.text_input("Correo", value=actual.correo, type="email", placeholder="nombre@gmail.com")
        nota = st.text_area("Nota", value=actual.nota, height=80, max_chars=200,
                            placeholder="ej. Trabaja de jueves a domingo")
        st.caption(f"El usuario para entrar (**{u}**) no cambia: así la bitácora siempre sabe quién hizo qué.")
        if st.form_submit_button("Guardar datos", type="primary", icon=":material/save:", width="stretch"):
            datos = usuarios.Datos(nombre, telefono, documento, correo, cargo, nota)
            cambios = ejecutar(lambda: usuarios.editar_datos(ctx.store, u, datos, rol=ctx.rol))
            if cambios == []:
                st.info("No había nada distinto que guardar.")
            elif cambios:
                st.toast("Guardado: " + ", ".join(usuarios.ETIQUETAS[c] for c in cambios))
                _cerrar()
                st.rerun()


def _tab_clave(ctx: Ctx, usuario: str, propio: bool) -> None:
    quien = "su clave nueva" if propio else "la clave nueva de esta persona"
    st.caption(f"Escriba {quien}. La anterior deja de servir en cuanto guarde. Nadie puede ver las claves, ni SAVA.")
    c1, c2 = st.columns(2)
    clave = c1.text_input("Clave nueva", type="password", key=f"ed_clave_{usuario}", live=True)
    repetida = c2.text_input("Repita la clave nueva", type="password", key=f"ed_repetida_{usuario}", live=True)
    _medidor(clave)
    if repetida and clave != repetida:
        st.caption(":red[Las dos claves no coinciden.]")
    if st.button("Cambiar clave", type="primary", icon=":material/key:", width="stretch",
                 key=f"ed_btn_clave_{usuario}"):
        if ejecutar(lambda: usuarios.cambiar_clave(ctx.store, usuario, clave, repetida, rol=ctx.rol) or True,
                    "Clave cambiada"):
            _cerrar()
            st.rerun()


def _tab_perfil(ctx: Ctx, fila: dict, propio: bool) -> None:
    u, rol, activo = fila["usuario"], fila["rol"], bool(int(fila["activo"]))
    if propio:
        st.info("Su propio perfil y su acceso no se cambian desde su sesión: pídaselo a otro administrador.")
    nuevo = st.segmented_control("Perfil", ROLES_DEL_PROGRAMA, format_func=nombre_rol, default=rol,
                                 key=f"ed_perfil_{u}", disabled=propio, width="stretch") or rol
    st.caption(_QUE_VE.get(nuevo, ""))
    if st.button(f"Pasar a {nombre_rol(nuevo)}" if nuevo != rol else "Guardar perfil", key=f"ed_btn_perfil_{u}",
                 icon=":material/badge:", width="stretch", disabled=propio or nuevo == rol,
                 type="primary" if nuevo != rol else "secondary"):
        if ejecutar(lambda: usuarios.cambiar_perfil(ctx.store, u, nuevo, rol=ctx.rol, actor=ctx.usuario) or True,
                    f"Perfil cambiado a {nombre_rol(nuevo)}"):
            _cerrar()
            st.rerun()

    st.divider()
    if activo:
        st.markdown("**Acceso:** :green[puede entrar al programa].")
        st.caption("Desactivar le quita la entrada de inmediato (si tiene la sesión abierta, se le cierra). "
                   "No se borra nada y se puede volver a activar.")
        etiqueta, icono, tipo = "Desactivar", ":material/block:", "secondary"
    else:
        st.markdown("**Acceso:** :gray[desactivado, no puede entrar].")
        etiqueta, icono, tipo = "Activar", ":material/check_circle:", "primary"
    if st.button(etiqueta, key=f"ed_btn_acceso_{u}", icon=icono, type=tipo, width="stretch",
                 disabled=propio and activo):
        if ejecutar(lambda: usuarios.activar(ctx.store, u, not activo, rol=ctx.rol, actor=ctx.usuario) or True,
                    "Usuario activado" if not activo else "Usuario desactivado"):
            _cerrar()
            st.rerun()


def _tab_actividad(fila: dict, bit) -> None:
    u = fila["usuario"]
    a = usuarios.actividad(bit, u)
    creado = fecha_corta(usuarios.fecha_local(fila.get("creado_utc"))) or "—"
    filas([
        Fila("Creado por", str(fila.get("creado_por") or "—"), creado),
        Fila("Cambios guardados", "Según la bitácora", a.cambios),
        Fila("Último cambio", a.ultima_accion or "Todavía ninguno",
             f"{fecha_corta(a.ultima_fecha)} {a.ultima_hora}".strip() if a.cambios else "—"),
    ], lambda f: f)
    if a.cambios:
        suyas = bit[bit["usuario"] == u].sort_values("id", ascending=False).head(10)
        st.caption("Sus últimos cambios")
        filas(registros(suyas), _fila_bitacora)


# ---------------------------------------------------------------------- bitácora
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
