"""Pantalla Usuarios interactiva, probada con streamlit.testing (sin navegador)."""
from __future__ import annotations

from pathlib import Path

from streamlit.testing.v1 import AppTest

from core import auth, schema

APP = str(Path(__file__).resolve().parent.parent / "app.py")

_PLANTILLA = """
import streamlit as st
from core import config, demo
from core.storage import MemoryBackend, Store
from views.contexto import Ctx
from views import usuarios

if "store" not in st.session_state:
    s = Store(MemoryBackend())
    demo.cargar_demo(s)
    st.session_state["store"] = s
s = st.session_state["store"]
usuarios.render(Ctx(store=s, cfg=config.leer(s), en_la_nube=False, rol='admin', usuario={usuario!r}))
"""


def _pantalla(usuario: str = "dueno") -> AppTest:
    at = AppTest.from_string(_PLANTILLA.format(usuario=usuario), default_timeout=90)
    at.run()
    assert not at.exception, at.exception
    return at


def _ok(at: AppTest) -> AppTest:
    assert not at.exception, at.exception
    return at


def _boton(at: AppTest, etiqueta: str):
    return next(b for b in at.button if b.label == etiqueta)


def _crear(at: AppTest, nombre: str, clave: str = "ana-2026x", perfil: str | None = None, **datos) -> AppTest:
    _ok(_boton(at, "Nuevo usuario").click().run())
    _ok(at.text_input(key="nu_nombre").input(nombre).run())
    if perfil:
        _ok(at.button_group(key="nu_perfil").set_value(perfil).run())
    for campo, valor in datos.items():
        at.text_input(key=f"nu_{campo}").input(valor)
    at.text_input(key="nu_clave").input(clave)
    at.text_input(key="nu_repetida").input(clave)
    return _ok(_boton(at, "Crear usuario").click().run())


def _usuarios(at: AppTest):
    return at.session_state["store"].tabla(schema.USUARIOS)


def test_crear_propone_el_usuario_y_guarda_los_datos():
    at = _pantalla()
    assert any("Cree primero su propio usuario" in w.value for w in at.warning)
    _ok(_boton(at, "Nuevo usuario").click().run())
    _ok(at.text_input(key="nu_nombre").input("Ana Gómez").run())
    assert at.text_input(key="nu_usuario").value == "ana.gomez"  # sugerido a partir del nombre
    at.text_input(key="nu_clave").input("corta")
    _ok(at.text_input(key="nu_repetida").input("corta").run())
    assert any("Muy corta" in str(p.proto) for p in at.get("progress"))
    _crear(at, "Ana Gómez", telefono="300 123 4567", cargo="Cajera")
    df = _usuarios(at)
    assert df["usuario"].tolist() == ["ana.gomez"]
    fila = df.iloc[0]
    assert fila["telefono"] == "3001234567" and fila["cargo"] == "Cajera" and auth.es_hash(fila["clave"])
    assert "usr_nuevo" not in at.session_state  # la ventana se cerró
    assert not any(k.startswith("nu_") for k in at.session_state)  # ni la clave queda en la sesión
    assert [t.label for t in at.tabs][:2] == ["Usuarios", "Bitácora"]


def test_crear_el_maestro_desde_la_clave_unica():
    at = _pantalla("admin")
    _ok(_boton(at, "Nuevo usuario").click().run())
    perfil = at.button_group(key="nu_perfil")
    assert perfil.value == "vendedor"
    _crear(at, "Joseph Sánchez", clave="clave-larga-1", perfil="maestro")
    fila = _usuarios(at).iloc[0]
    assert fila["usuario"] == "joseph.sanchez" and fila["rol"] == "maestro" and fila["creado_por"] == "admin"
    assert not any("Cree primero" in w.value for w in at.warning)


def test_error_al_crear_deja_la_ventana_abierta():
    at = _pantalla()
    _crear(at, "Ana Gómez", correo="no-es-correo")
    assert any("Correo inválido" in e.value for e in at.error)
    assert _usuarios(at).empty and at.session_state["usr_nuevo"]


def test_editar_datos_clave_perfil_y_acceso():
    at = _pantalla()
    _crear(at, "Ana Gómez")
    store = at.session_state["store"]
    huella = _usuarios(at).iloc[0]["clave"]

    # Datos: nombre y teléfono.
    _ok(_boton(at, "Editar").click().run())
    campos = {t.label: t for t in at.text_input}
    campos["Nombre de la persona"].input("Ana María Gómez")
    campos["Teléfono"].input("310 987 6543")
    _ok(_boton(at, "Guardar datos").click().run())
    fila = _usuarios(at).iloc[0]
    assert fila["nombre"] == "Ana María Gómez" and fila["telefono"] == "3109876543"
    assert "usr_editar" not in at.session_state

    # Clave nueva.
    _ok(_boton(at, "Editar").click().run())
    at.text_input(key="ed_clave_ana.gomez").input("Nueva-Clave-2026")
    _ok(at.text_input(key="ed_repetida_ana.gomez").input("Nueva-Clave-2026").run())
    assert any("Muy segura" in str(p.proto) for p in at.get("progress"))
    _ok(_boton(at, "Cambiar clave").click().run())
    assert _usuarios(at).iloc[0]["clave"] != huella
    d = auth.combinar(auth.cargar_usuarios({}), store.tabla(schema.USUARIOS).to_dict("records"))
    assert auth.iniciar_sesion(d, "ana.gomez", "Nueva-Clave-2026").ok

    # Perfil.
    _ok(_boton(at, "Editar").click().run())
    _ok(at.button_group(key="ed_perfil_ana.gomez").set_value("admin").run())
    _ok(_boton(at, "Pasar a Administrador").click().run())
    assert _usuarios(at).iloc[0]["rol"] == "admin"

    # Acceso.
    _ok(_boton(at, "Editar").click().run())
    _ok(_boton(at, "Desactivar").click().run())
    assert _usuarios(at)["activo"].tolist() == [0]


def test_buscar_y_filtrar():
    at = _pantalla()
    _crear(at, "Ana Gómez")
    _crear(at, "Pedro Peña", perfil="admin", cargo="Dueño")
    assert {b.key for b in at.button if (b.key or "").startswith("editar_usuario_")} == {
        "editar_usuario_ana.gomez", "editar_usuario_pedro.pena"}
    _ok(at.text_input(key="usr_buscar").input("pena").run())
    assert {b.key for b in at.button if (b.key or "").startswith("editar_usuario_")} == {"editar_usuario_pedro.pena"}
    _ok(at.text_input(key="usr_buscar").input("nadie").run())
    assert any("Nadie coincide" in i.value for i in at.info)
    _ok(at.text_input(key="usr_buscar").input("").run())
    _ok(at.button_group(key="usr_perfiles").set_value(["vendedor"]).run())
    assert {b.key for b in at.button if (b.key or "").startswith("editar_usuario_")} == {"editar_usuario_ana.gomez"}
    assert [m.value for m in at.metric] == ["2", "1", "1", "0"]


def test_no_se_cambia_su_propio_perfil_ni_acceso():
    at = _pantalla("ana.gomez")
    _crear(at, "Ana Gómez", perfil="admin")
    _ok(_boton(at, "Editar").click().run())
    assert _boton(at, "Desactivar").disabled
    assert at.button_group(key="ed_perfil_ana.gomez").disabled


def test_cambiar_el_nombre_no_saca_a_la_persona_del_programa():
    """El vendedor sigue adentro si el administrador le corrige el nombre; si le cambian el perfil, sale."""
    from core import usuarios
    from core.storage import MemoryBackend, Store

    store = Store(MemoryBackend())
    store.cargar()
    usuarios.crear_usuario(store, "jefe", "Jefe", "admin", "jefe-2026x", "jefe-2026x", rol="admin",
                           creado_por="admin", iteraciones=1_000)
    usuarios.crear_usuario(store, "ana", "Ana", "vendedor", "ana-2026x", "ana-2026x", rol="admin",
                           creado_por="jefe", iteraciones=1_000)
    d = auth.combinar(auth.cargar_usuarios({}), store.tabla(schema.USUARIOS).to_dict("records"))
    sesion = d.usuarios["ana"][0]
    usuarios.editar_datos(store, "ana", usuarios.Datos("Ana Gómez"), rol="admin")
    d = auth.combinar(auth.cargar_usuarios({}), store.tabla(schema.USUARIOS).to_dict("records"))
    actual = d.usuarios["ana"][0]
    assert actual.rol == sesion.rol and actual.nombre == "Ana Gómez"  # misma regla que usa app.py
    usuarios.cambiar_perfil(store, "ana", "admin", rol="admin", actor="jefe")
    d = auth.combinar(auth.cargar_usuarios({}), store.tabla(schema.USUARIOS).to_dict("records"))
    assert d.usuarios["ana"][0].rol != sesion.rol
