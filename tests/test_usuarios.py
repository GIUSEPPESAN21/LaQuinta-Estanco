"""Usuarios creados desde el programa, perfil maestro de SAVA y bitácora de cambios."""
from __future__ import annotations

import pytest

from core import auditoria, auth, permisos, schema, usuarios
from core.permisos import ADMIN, MAESTRO, VENDEDOR, PermisoDenegadoError
from core.usuarios import UsuarioError

from .conftest import AHORA

RAPIDO = 1_000


@pytest.fixture(autouse=True)
def _limpio():
    auth.reiniciar_bloqueos()
    auditoria.registrar_proveedor(None)
    yield
    auth.reiniciar_bloqueos()
    auditoria.registrar_proveedor(None)


def _crear(store, usuario="ana", perfil=VENDEDOR, clave="ana-2026x", rol=ADMIN, **kw):
    return usuarios.crear_usuario(store, usuario, "Ana Gómez", perfil, clave, clave, rol=rol,
                                  creado_por="dueno", ahora=AHORA, iteraciones=RAPIDO, **kw)


def test_maestro_es_igual_al_administrador():
    assert permisos.CAPACIDADES[MAESTRO] == permisos.CAPACIDADES[ADMIN]
    assert permisos.pantallas_permitidas(MAESTRO) == permisos.pantallas_permitidas(ADMIN)
    assert permisos.puede(ADMIN, permisos.VER_BITACORA) and permisos.puede(MAESTRO, permisos.VER_BITACORA)
    assert not permisos.puede(VENDEDOR, permisos.VER_BITACORA)
    assert permisos.puede(ADMIN, permisos.GESTIONAR_USUARIOS)
    assert not permisos.puede(VENDEDOR, permisos.GESTIONAR_USUARIOS)
    assert "usuarios" in permisos.pantallas_permitidas(ADMIN)
    assert permisos.pantalla_inicial(MAESTRO) == "hoy"
    assert permisos.nombre_rol(MAESTRO) == "Maestro SAVA"


def test_admin_crea_vendedor_con_clave_en_huella(store):
    assert _crear(store, "  Ana.Gomez ") == "ana.gomez"
    fila = store.tabla(schema.USUARIOS).iloc[0]
    assert fila["rol"] == VENDEDOR and int(fila["activo"]) == 1 and fila["creado_por"] == "dueno"
    assert auth.es_hash(fila["clave"]) and "ana-2026x" not in fila["clave"]
    d = auth.combinar(auth.cargar_usuarios({}), store.tabla(schema.USUARIOS).to_dict("records"))
    r = auth.iniciar_sesion(d, "ANA.GOMEZ", "ana-2026x")
    assert r.ok and r.usuario.rol == VENDEDOR and r.usuario.nombre == "Ana Gómez"
    assert not auth.iniciar_sesion(d, "ana.gomez", "otra-clave").ok


def test_validaciones_al_crear(store):
    with pytest.raises(PermisoDenegadoError):
        _crear(store, rol=VENDEDOR)
    with pytest.raises(UsuarioError, match="Perfil no permitido"):
        _crear(store, perfil="dueño")
    with pytest.raises(UsuarioError, match="Usuario inválido"):
        _crear(store, "ana gómez")
    with pytest.raises(UsuarioError, match="al menos 8"):
        _crear(store, clave="corta")
    with pytest.raises(UsuarioError, match="no coinciden"):
        usuarios.crear_usuario(store, "ana", "Ana", VENDEDOR, "ana-2026x", "otra-2026", rol=ADMIN,
                               creado_por="dueno", iteraciones=RAPIDO)
    with pytest.raises(UsuarioError, match="reservado"):
        _crear(store, "sava", reservados={"sava"})
    with pytest.raises(UsuarioError, match="reservado"):
        _crear(store, "admin")
    _crear(store)
    with pytest.raises(UsuarioError, match="ya existe"):
        _crear(store)
    assert len(store.tabla(schema.USUARIOS)) == 1


def test_desactivar_quita_el_acceso_y_cambiar_clave(store):
    _crear(store)
    usuarios.activar(store, "ana", False, rol=ADMIN, actor="dueno")
    d = auth.combinar(auth.cargar_usuarios({}), store.tabla(schema.USUARIOS).to_dict("records"))
    assert "ana" not in d.usuarios
    usuarios.activar(store, "ana", True, rol=ADMIN, actor="dueno")
    usuarios.cambiar_clave(store, "ana", "nueva-2026", "nueva-2026", rol=ADMIN, iteraciones=RAPIDO)
    d = auth.combinar(auth.cargar_usuarios({}), store.tabla(schema.USUARIOS).to_dict("records"))
    assert auth.iniciar_sesion(d, "ana", "nueva-2026").ok
    assert not auth.iniciar_sesion(d, "ana", "ana-2026x").ok
    usuarios.cambiar_perfil(store, "ana", ADMIN, rol=ADMIN, actor="dueno")
    d = auth.combinar(auth.cargar_usuarios({}), store.tabla(schema.USUARIOS).to_dict("records"))
    assert d.usuarios["ana"][0].rol == ADMIN and d.activo
    with pytest.raises(UsuarioError, match="propio"):
        usuarios.activar(store, "ana", False, rol=ADMIN, actor="ana")
    with pytest.raises(UsuarioError, match="propio"):
        usuarios.cambiar_perfil(store, "ana", VENDEDOR, rol=ADMIN, actor="ana")
    with pytest.raises(UsuarioError, match="no existe"):
        usuarios.cambiar_clave(store, "nadie", "nueva-2026", "nueva-2026", rol=ADMIN, iteraciones=RAPIDO)
    with pytest.raises(PermisoDenegadoError):
        usuarios.activar(store, "ana", False, rol=VENDEDOR, actor="pepe")


def test_maestro_se_crea_desde_el_programa_y_cierra_la_clave_unica(store):
    vacio = auth.combinar(auth.cargar_usuarios({}), store.tabla(schema.USUARIOS).to_dict("records"))
    assert not vacio.activo  # sin jefe creado: se entra con la clave única
    assert _crear(store, "giuseppesan", perfil=MAESTRO, rol=ADMIN) == "giuseppesan"
    d = auth.combinar(auth.cargar_usuarios({}), store.tabla(schema.USUARIOS).to_dict("records"))
    assert d.activo and not d.errores  # desde ahora se entra con usuario y clave
    r = auth.iniciar_sesion(d, "GiuseppeSan", "ana-2026x")
    assert r.ok and r.usuario.rol == MAESTRO
    # El maestro maneja usuarios igual que el administrador, sin poder tocarse a sí mismo.
    _crear(store, "ana")
    usuarios.cambiar_perfil(store, "ana", ADMIN, rol=MAESTRO, actor="giuseppesan")
    with pytest.raises(UsuarioError, match="propio perfil"):
        usuarios.cambiar_perfil(store, "giuseppesan", VENDEDOR, rol=MAESTRO, actor="giuseppesan")


def test_secrets_mandan_y_la_base_no_acepta_perfiles_inventados(store):
    h = auth.hash_clave("sava-2026x", iteraciones=RAPIDO)
    secretos = auth.cargar_usuarios({"sava": {"nombre": "SAVA", "rol": MAESTRO, "clave": h}})
    assert secretos.activo and not secretos.errores
    with store.transaction("fila editada a mano") as tx:
        tx.agregar(schema.USUARIOS, [
            {"usuario": "sava", "nombre": "Impostor", "rol": VENDEDOR, "clave": h, "activo": 1},
            {"usuario": "colado", "nombre": "Colado", "rol": "superadmin", "clave": h, "activo": 1},
            {"usuario": "texto", "nombre": "Texto", "rol": VENDEDOR, "clave": "en-texto", "activo": 1},
        ])
    d = auth.combinar(secretos, store.tabla(schema.USUARIOS).to_dict("records"))
    assert d.usuarios["sava"][0].rol == MAESTRO and d.usuarios["sava"][0].nombre == "SAVA"
    assert "colado" not in d.usuarios and "texto" not in d.usuarios
    assert len(d.errores) == 2


def test_bitacora_anota_quien_hizo_cada_cambio(store):
    _crear(store)  # sin sesión (proveedor) no se anota nada
    assert store.tabla(schema.BITACORA).empty
    auditoria.registrar_proveedor(lambda: ("dueno", ADMIN))
    usuarios.activar(store, "ana", False, rol=ADMIN, actor="dueno")
    auditoria.registrar_proveedor(lambda: ("sava", MAESTRO))
    usuarios.activar(store, "ana", True, rol=MAESTRO, actor="sava")
    bit = store.tabla(schema.BITACORA)
    assert bit["usuario"].tolist() == ["dueno", "sava"]
    assert bit["accion"].tolist() == ["Desactivar usuario ana", "Activar usuario ana"]
    assert bit["id"].tolist() == [1, 2]


def test_bitacora_no_crece_sin_limite(store, monkeypatch):
    monkeypatch.setattr(auditoria, "MAX_FILAS", 3)
    auditoria.registrar_proveedor(lambda: ("dueno", ADMIN))
    for i in range(5):
        with store.transaction(f"cambio {i}"):
            pass
    assert store.tabla(schema.BITACORA)["accion"].tolist() == ["cambio 2", "cambio 3", "cambio 4"]


def test_proveedor_que_falla_no_impide_guardar(store):
    def roto():
        raise RuntimeError("sin sesión")

    auditoria.registrar_proveedor(roto)
    _crear(store)
    assert len(store.tabla(schema.USUARIOS)) == 1 and store.tabla(schema.BITACORA).empty


def test_empezar_en_limpio_conserva_usuarios_y_bitacora(store):
    from core import demo

    demo.cargar_demo(store)
    auditoria.registrar_proveedor(lambda: ("dueno", ADMIN))
    _crear(store)
    demo.empezar_en_limpio(store, True)
    assert store.tabla(schema.USUARIOS)["usuario"].tolist() == ["ana"]
    assert len(store.tabla(schema.BITACORA)) >= 2


def test_cargar_demo_no_borra_usuarios(store):
    from core import demo

    _crear(store)
    demo.cargar_demo(store)
    assert store.tabla(schema.USUARIOS)["usuario"].tolist() == ["ana"]


def test_insistir_con_un_usuario_bloqueado_tambien_gasta_el_freno_de_la_maestra():
    from core import auth

    auth.reiniciar_bloqueos()
    maestra = "maestra-inventada-7"
    directorio = auth.Directorio({})
    for _ in range(40):
        assert not auth.iniciar_sesion(directorio, "mismo", "mala").ok
    assert not auth.abre_maestra(maestra, maestra)
    auth.reiniciar_bloqueos()
    for _ in range(40):
        assert not auth.entrar_clave_unica("mala", "clave-del-negocio")
    assert not auth.abre_maestra(maestra, maestra)
    auth.reiniciar_bloqueos()
