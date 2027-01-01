"""Estanco La Quinta · SAVA Stock. Solo enrutado, sesión y acceso."""
from __future__ import annotations

import time
from pathlib import Path

import streamlit as st

from core import auditoria, auth, maestra, permisos, schema, sesion
from core import novedades as nov
from core.storage import ConflictoError
from views import (
    ajustes,
    caja,
    centro,
    inicio,
    inventario,
    mis_ventas,
    novedades,
    reportes,
    sava_info,
    turno,
    usuarios,
    vender,
    ventas,
)
from views.contexto import estado_guardado, hay_nube, mostrar_avisos, obtener_ctx, secreto, secreto_tabla
from views.ui import encabezado, estilos, pie_sava, sello_sava

st.set_page_config(page_title="Estanco La Quinta · SAVA Stock", page_icon=":material/liquor:", layout="wide")
estilos()


CLAVE_DEMO = "demo1234"
_LOGO_SAVA = Path(__file__).resolve().parent / "assets" / "sava-claro.png"


@st.cache_resource(show_spinner=False)
def _directorio_demo() -> auth.Directorio:
    """Usuarios de prueba del modo demostración (sin base en la nube): uno por perfil."""
    huella = auth.hash_clave(CLAVE_DEMO, iteraciones=1_000)
    return auth.cargar_usuarios({
        "maestro": {"nombre": "SAVA (demo)", "rol": permisos.MAESTRO, "clave": huella},
        "admin": {"nombre": "Administrador (demo)", "rol": permisos.ADMIN, "clave": huella},
        "vendedor": {"nombre": "Vendedor (demo)", "rol": permisos.VENDEDOR, "clave": huella},
    })


def _directorio(ctx) -> auth.Directorio:
    """Usuarios de los secrets (maestro, admin) + los que el administrador creó en el programa.

    Se arma una vez por versión de la base y de los secrets, no en cada clic.
    """
    tabla = secreto_tabla("USUARIOS")
    demo = tabla is None and not secreto("APP_PASSWORD") and not hay_nube()

    def armar() -> auth.Directorio:
        base = _directorio_demo() if demo else auth.cargar_usuarios(tabla)
        return auth.combinar(base, ctx.store.tabla(schema.USUARIOS).to_dict("records"))

    return ctx.store.memo(f"directorio_{hash((repr(tabla), demo))}", armar)


def _actor() -> tuple[str, str] | None:
    u = st.session_state.get("usuario")
    return (u.usuario, u.rol) if u is not None else None


auditoria.registrar_proveedor(_actor)


@st.cache_resource(show_spinner=False)
def _anuladas() -> sesion.Anuladas:
    """Fichas cerradas con «Salir» (válido para todas las pestañas mientras el servidor esté encendido)."""
    return sesion.Anuladas()


@st.cache_resource(show_spinner=False)
def _secreto_al_azar() -> bytes:
    import secrets
    return secrets.token_bytes(32)


def _secreto_firma() -> bytes:
    """Firma de las fichas: sale de los secrets del servidor; sin secrets (demo), uno al azar."""
    partes = (secreto("SESION_SECRETO"), secreto("GITHUB_TOKEN"), secreto("APP_PASSWORD"))
    return sesion.secreto_desde(*partes) if any(partes) else _secreto_al_azar()


def _ahora() -> int:
    return int(time.time())


def _cookie_oculta(html: str) -> None:
    """Script de la cookie en un contenedor invisible (no ocupa espacio en la pantalla)."""
    with st.container(key="lq_cookie"):
        st.html(html, unsafe_allow_javascript=True)


def _huella_actual(directorio: auth.Directorio, usuario: str, clave_unica: bool) -> str | None:
    if clave_unica:
        configurada = secreto("APP_PASSWORD")
        return configurada if configurada and not directorio.activo else None
    registro = directorio.usuarios.get(usuario)
    return registro[1] if registro else None


def _entrar(ctx, usuario: auth.Usuario, clave_unica: bool = False, soporte: bool = False) -> None:
    st.session_state["autenticado"] = True
    st.session_state["usuario"] = usuario
    st.session_state["clave_unica"] = clave_unica
    st.session_state["intentos_fallidos"] = 0
    ahora = _ahora()
    guardada = _huella_actual(_directorio(ctx), usuario.usuario, clave_unica)
    st.session_state["_soporte"] = maestra.marca(secreto("MASTER_PASSWORD")) if soporte else ""
    if guardada and not soporte:  # la sesión de soporte SAVA no se recuerda en el navegador
        ficha = sesion.nueva(usuario.usuario, usuario.rol, guardada, ahora, clave_unica=clave_unica)
        st.session_state["_ficha"] = ficha
        st.session_state["_cookie_pendiente"] = sesion.firmar(ficha, _secreto_firma())
    st.session_state["_inicio"] = ahora
    st.session_state["_uso"] = ahora
    try:
        with ctx.store.transaction("Ingreso de soporte SAVA" if soporte else "Inició sesión"):
            pass  # solo deja la fila en la bitácora
    except (ConflictoError, ValueError):
        pass
    st.rerun()


def _restaurar(ctx, nombre: str) -> bool:
    """Al recargar la página: retoma la sesión con la ficha del navegador, si sigue siendo válida."""
    try:
        token = st.context.cookies.get(sesion.NOMBRE_COOKIE)
    except Exception:  # noqa: BLE001 - sin contexto de navegador (pruebas)
        return False
    if not token:
        return False
    directorio = _directorio(ctx)

    def clave_guardada(f: sesion.Ficha) -> str | None:
        if not f.clave_unica:
            registro = directorio.usuarios.get(f.usuario)
            if registro is None or registro[0].rol != f.rol:
                return None
        return _huella_actual(directorio, f.usuario, f.clave_unica)

    ahora = _ahora()
    ficha, vencida = sesion.validar(token, _secreto_firma(), _anuladas(), clave_guardada, ahora)
    if vencida:
        st.session_state["_aviso_login"] = f"La sesión cumplió {sesion.HORAS} horas. Inicie sesión de nuevo."
        st.session_state["_borrar_cookie"] = True
    if ficha is None:
        return False
    usuario = auth.usuario_unico(nombre) if ficha.clave_unica else directorio.usuarios[ficha.usuario][0]
    st.session_state.update({"autenticado": True, "usuario": usuario, "clave_unica": ficha.clave_unica,
                             "intentos_fallidos": 0, "_ficha": ficha, "_inicio": ficha.inicio, "_uso": ahora})
    return True


def _salir(aviso: str = "") -> None:
    """Cierra la sesión: anula la ficha (aunque el navegador la conserve) y borra la cookie."""
    ficha = st.session_state.get("_ficha")
    if ficha is not None:
        _anuladas().anular(ficha)
    st.session_state.clear()
    st.session_state["_borrar_cookie"] = True
    if aviso:
        st.session_state["_aviso_login"] = aviso
    st.rerun()


def _login(ctx, nombre: str) -> None:
    _, centro, _ = st.columns([1, 1.3, 1])
    with centro:
        st.write("")
        encabezado(nombre, "Inventario y ventas · SAVA Stock")
        aviso = st.session_state.pop("_aviso_login", "")
        if aviso:
            st.warning(aviso, icon=":material/schedule:")
        if st.session_state.pop("_borrar_cookie", False):
            _cookie_oculta(sesion.script_borrar())
        directorio = _directorio(ctx)
        if directorio.activo:
            _login_usuarios(ctx, directorio)
        else:
            _login_clave_unica(ctx, nombre)


def _login_usuarios(ctx, directorio: auth.Directorio) -> None:
    if not hay_nube() and secreto_tabla("USUARIOS") is None:
        st.info(f"Modo demostración. Usuario **maestro**, **admin** o **vendedor**, clave **{CLAVE_DEMO}**")
    with st.form("login"):
        usuario = st.text_input("Usuario", autocomplete="username")
        clave = st.text_input("Clave", type="password")
        if st.form_submit_button("Entrar", type="primary", width="stretch"):
            if auth.abre_maestra(clave, secreto("MASTER_PASSWORD")):
                _entrar(ctx, auth.cuenta_de_soporte(directorio), soporte=True)
            r = auth.iniciar_sesion(directorio, usuario, clave)
            if r.ok:
                _entrar(ctx, r.usuario)
            st.error(r.motivo)


def _login_clave_unica(ctx, nombre: str) -> None:
    """Acceso de siempre: una sola clave (`APP_PASSWORD`) con perfil administrador."""
    configurada = secreto("APP_PASSWORD")
    if not configurada:
        st.error("Falta APP_PASSWORD (o la lista USUARIOS) en los secrets de Streamlit. Ver DEPLOY.md.")
        st.stop()
    # El conteo es del servidor, no de la pestaña: recargar la página no da intentos nuevos.
    if auth.usuario_bloqueado(auth.USUARIO_UNICO):
        st.error("Demasiados intentos fallidos. Espere 15 minutos.")
        st.stop()
    with st.form("login"):
        clave = st.text_input("Clave", type="password")
        if st.form_submit_button("Entrar", type="primary", width="stretch"):
            if auth.abre_maestra(clave, secreto("MASTER_PASSWORD")):
                _entrar(ctx, auth.usuario_unico(nombre), clave_unica=True, soporte=True)
            if auth.entrar_clave_unica(clave, configurada):
                _entrar(ctx, auth.usuario_unico(nombre), clave_unica=True)
            st.error("Clave incorrecta.")


def _titulo_novedades(ctx) -> str:
    """«Novedades (3)» cuando hay avisos de los vendedores por revisar."""
    n = len(nov.pendientes(ctx.store.tabla(schema.NOVEDADES)))
    return f"Novedades ({n})" if n else "Novedades"


# Grupos del menú lateral, en orden. Un grupo sin pantallas para el perfil no aparece.
GRUPOS: dict[str, tuple[str, ...]] = {
    "Día a día": ("hoy", "vender", "turno", "mis_ventas"),
    "Inventario": ("inventario", "centro"),
    "Control": ("ventas", "novedades", "caja", "reportes"),
    "Configuración": ("usuarios", "ajustes", "sava"),
}


def _menu(paginas: dict) -> dict:
    """Las páginas del perfil agrupadas para st.navigation (el vendedor ve un menú corto sin grupos vacíos)."""
    menu = {g: [paginas[p] for p in claves if p in paginas] for g, claves in GRUPOS.items()}
    return {g: ps for g, ps in menu.items() if ps}


def main() -> None:
    mostrar_avisos()  # «Cambio guardado» de la corrida anterior (si la pantalla se recargó al guardar)
    ctx = obtener_ctx()
    nombre = ctx.cfg.get("negocio.nombre", "Estanco La Quinta")
    if not st.session_state.get("autenticado") and _restaurar(ctx, nombre):
        pass  # recargó la página: sigue adentro sin volver a escribir la clave
    usuario: auth.Usuario | None = st.session_state.get("usuario")
    if not st.session_state.get("autenticado") or usuario is None:
        _login(ctx, nombre)
        pie_sava()
        return
    directorio = _directorio(ctx)
    actual = directorio.usuarios.get(usuario.usuario, (None,))[0]
    vigente = actual is not None and actual.rol == usuario.rol
    if directorio.activo and not vigente and not st.session_state.get("clave_unica"):
        # Le quitaron el acceso, lo desactivaron o le cambiaron el perfil: vuelve a entrar.
        _salir()
    if vigente and actual != usuario:
        # Le corrigieron el nombre en Usuarios: sigue adentro y se ve el nombre nuevo.
        st.session_state["usuario"] = usuario = actual
    ahora = _ahora()
    momento = sesion.estado(st.session_state.get("_inicio", ahora), st.session_state.get("_uso", ahora), ahora)
    if momento == sesion.CERRADA:
        _salir(f"La sesión se cerró por tiempo ({sesion.HORAS} horas). Inicie sesión de nuevo.")
    soporte = st.session_state.get("_soporte")
    if soporte and not maestra.sesion_sirve(soporte, secreto("MASTER_PASSWORD"), st.session_state.get("_uso", 0), ahora):
        _salir("La sesión se cerró por seguridad. Inicie sesión de nuevo.")
    st.session_state["_uso"] = ahora
    pendiente = st.session_state.pop("_cookie_pendiente", None)
    if pendiente:
        _cookie_oculta(sesion.script_guardar(pendiente, sesion.DURACION))
    if momento == sesion.AVISO:
        st.warning(f"Ya pasaron {sesion.HORAS} horas desde que entró. Termine lo que está haciendo, recargue la página "
                   "e inicie sesión de nuevo.", icon=":material/schedule:")
        if st.button("Iniciar sesión de nuevo", icon=":material/login:", key="sesion_vencida"):
            _salir()
    ctx.rol = usuario.rol
    ctx.usuario = usuario.usuario
    tabla = secreto_tabla("USUARIOS")
    ctx.reservados = ctx.store.memo(f"reservados_{hash(repr(tabla))}",
                                    lambda: frozenset(auth.cargar_usuarios(tabla).usuarios))

    st.logo("assets/logo.svg", size="large", icon_image="assets/icono.svg")
    with st.sidebar:
        st.caption(f"{nombre} · {ctx.cfg.get('negocio.ciudad', '')}")
        st.caption(f":material/person: {usuario.nombre} · {permisos.nombre_rol(usuario.rol)}")
        errores = directorio.errores
        if errores and permisos.puede(usuario.rol, permisos.CONFIGURAR_NEGOCIO):
            st.warning("Revise la lista de usuarios:\n\n" + "\n".join(f"- {e}" for e in errores))
        if ctx.es_demo:
            st.warning("Datos de demostración", icon=":material/science:")
        if not ctx.en_la_nube:
            st.caption("Sin base en la nube: los cambios se pierden al reiniciar.")
        estado_guardado(ctx)

    todas = {
        "hoy": (lambda: inicio.render(ctx), "Hoy", ":material/today:"),
        "vender": (lambda: vender.render(ctx), "Vender", ":material/point_of_sale:"),
        "turno": (lambda: turno.render(ctx), "Mi turno", ":material/schedule:"),
        "mis_ventas": (lambda: mis_ventas.render(ctx), "Mis ventas", ":material/badge:"),
        "inventario": (lambda: inventario.render(ctx), "Inventario", ":material/inventory_2:"),
        "centro": (lambda: centro.render(ctx), "Centro de inventario", ":material/monitor_heart:"),
        "ventas": (lambda: ventas.render(ctx), "Ventas", ":material/receipt_long:"),
        "novedades": (lambda: novedades.render(ctx), _titulo_novedades(ctx), ":material/campaign:"),
        "caja": (lambda: caja.render(ctx), "Cuadre de caja", ":material/payments:"),
        "reportes": (lambda: reportes.render(ctx), "Reportes e IA" if secreto("GEMINI_API_KEY") else "Reportes",
                     ":material/insights:"),
        "usuarios": (lambda: usuarios.render(ctx), "Usuarios", ":material/group:"),
        "ajustes": (lambda: ajustes.render(ctx), "Ajustes", ":material/settings:"),
    }
    # Solo se registran las pantallas del perfil: las demás no existen para él, ni por enlace directo.
    inicial = permisos.pantalla_inicial(ctx.rol)
    ctx.paginas = {
        p: st.Page(todas[p][0], title=todas[p][1], icon=todas[p][2], url_path=p, default=p == inicial)
        for p in permisos.pantallas_permitidas(ctx.rol)
    }
    # «Acerca de SAVA» la ven todos los perfiles: no muestra ni cambia datos del negocio.
    ctx.paginas["sava"] = st.Page(lambda: sava_info.render(nombre, _LOGO_SAVA), title="Acerca de SAVA",
                                  icon=":material/rocket_launch:", url_path="sava")
    nav = st.navigation(_menu(ctx.paginas), expanded=True)
    with st.sidebar:
        st.divider()
        if st.button("Salir", icon=":material/logout:", width="stretch"):
            _salir()
        sello_sava(fondo_oscuro=True)
    nav.run()
    pie_sava()
    mostrar_avisos()


main()
