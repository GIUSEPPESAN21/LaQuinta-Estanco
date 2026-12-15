"""Gestión completa de usuarios: nombre y datos de contacto, ayudas de la pantalla y actividad."""
from __future__ import annotations

import pandas as pd
import pytest

from core import auditoria, auth, schema, usuarios
from core.permisos import ADMIN, MAESTRO, VENDEDOR, PermisoDenegadoError
from core.storage import MemoryBackend, Store, escribir_libro, leer_libro
from core.usuarios import Datos, UsuarioError

from .conftest import AHORA

RAPIDO = 1_000


@pytest.fixture(autouse=True)
def _limpio():
    auth.reiniciar_bloqueos()
    auditoria.registrar_proveedor(None)
    yield
    auth.reiniciar_bloqueos()
    auditoria.registrar_proveedor(None)


def _crear(store, usuario="ana", nombre="Ana Gómez", perfil=VENDEDOR, **kw):
    return usuarios.crear_usuario(store, usuario, nombre, perfil, "ana-2026x", "ana-2026x", rol=ADMIN,
                                  creado_por="dueno", ahora=AHORA, iteraciones=RAPIDO, **kw)


def _fila(store, usuario="ana"):
    df = store.tabla(schema.USUARIOS)
    return df[df["usuario"] == usuario].iloc[0]


def test_crear_con_datos_de_contacto_limpios(store):
    _crear(store, telefono="300 123-4567", documento="1.115.123.456", correo=" Ana.Gomez@Gmail.com ",
           cargo="Cajera de la noche", nota="=SUMA(A1)")
    f = _fila(store)
    assert f["telefono"] == "3001234567"
    assert f["documento"] == "1115123456"
    assert f["correo"] == "ana.gomez@gmail.com"
    assert f["cargo"] == "Cajera de la noche"
    assert f["nota"] == "'=SUMA(A1)"  # nunca se vuelve fórmula en Excel


def test_crear_sin_datos_sigue_igual_que_antes(store):
    _crear(store)
    f = _fila(store)
    assert [f[c] for c in ("telefono", "documento", "correo", "cargo", "nota")] == ["", "", "", "", ""]


@pytest.mark.parametrize("campo, valor, mensaje", [
    ("telefono", "300-abc", "Teléfono inválido"),
    ("telefono", "12345", "Teléfono inválido"),
    ("documento", "11*22", "Documento inválido"),
    ("documento", "12", "Documento inválido"),
    ("correo", "ana@gmail", "Correo inválido"),
    ("correo", "ana gomez@gmail.com", "Correo inválido"),
])
def test_datos_invalidos_no_se_guardan(store, campo, valor, mensaje):
    with pytest.raises(UsuarioError, match=mensaje):
        _crear(store, **{campo: valor})
    assert store.tabla(schema.USUARIOS).empty


def test_telefono_internacional_conserva_el_mas():
    assert Datos("Ana", telefono="+57 (300) 123 4567").validados().telefono == "+573001234567"


def test_editar_nombre_y_datos_devuelve_lo_que_cambio(store):
    _crear(store)
    auditoria.registrar_proveedor(lambda: ("dueno", ADMIN))
    cambios = usuarios.editar_datos(
        store, "ana", Datos("Ana María Gómez", telefono="3109876543", cargo="Cajera"), rol=ADMIN, ahora=AHORA)
    assert cambios == ["nombre", "telefono", "cargo"]
    f = _fila(store)
    assert f["nombre"] == "Ana María Gómez" and f["telefono"] == "3109876543" and f["cargo"] == "Cajera"
    assert f["usuario"] == "ana" and auth.es_hash(f["clave"])  # ni el usuario ni la clave cambian
    assert store.tabla(schema.BITACORA)["accion"].tolist()[-1] == "Datos de ana: nombre, teléfono, cargo"
    # El nombre nuevo es el que se ve al entrar.
    d = auth.combinar(auth.cargar_usuarios({}), store.tabla(schema.USUARIOS).to_dict("records"))
    assert d.usuarios["ana"][0].nombre == "Ana María Gómez"


def test_editar_sin_cambios_no_guarda_nada(store):
    _crear(store, telefono="3001234567")
    version = store.sha
    assert usuarios.editar_datos(store, "ana", Datos("Ana Gómez", telefono="300 123 4567"), rol=ADMIN) == []
    assert store.sha == version


def test_editar_valida_permisos_y_datos(store):
    _crear(store)
    with pytest.raises(PermisoDenegadoError):
        usuarios.editar_datos(store, "ana", Datos("Otra"), rol=VENDEDOR)
    with pytest.raises(UsuarioError, match="nombre"):
        usuarios.editar_datos(store, "ana", Datos("   "), rol=ADMIN)
    with pytest.raises(UsuarioError, match="no existe"):
        usuarios.editar_datos(store, "nadie", Datos("Nadie"), rol=MAESTRO)
    with pytest.raises(UsuarioError, match="Correo"):
        usuarios.editar_datos(store, "ana", Datos("Ana", correo="no-es-correo"), rol=ADMIN)
    assert _fila(store)["nombre"] == "Ana Gómez"


def test_base_vieja_sin_columnas_nuevas_abre_y_guarda():
    """La base del negocio ya tiene usuarios sin teléfono ni correo: debe seguir funcionando igual."""
    vieja = pd.DataFrame([{"usuario": "ana", "nombre": "Ana", "rol": VENDEDOR,
                           "clave": auth.hash_clave("ana-2026x", iteraciones=RAPIDO), "activo": 1,
                           "creado_por": "dueno", "creado_utc": "", "actualizado_utc": ""}])
    tablas = leer_libro(None)
    tablas[schema.USUARIOS] = vieja  # sin las columnas nuevas
    backend = MemoryBackend()
    backend.save(escribir_libro(tablas), None, "base vieja")
    s = Store(backend)
    s.cargar()
    assert Datos.de_fila(s.tabla(schema.USUARIOS).iloc[0]) == Datos("Ana")
    usuarios.editar_datos(s, "ana", Datos("Ana", documento="1115"), rol=ADMIN)
    assert _fila(s)["documento"] == "1115"
    d = auth.combinar(auth.cargar_usuarios({}), s.tabla(schema.USUARIOS).to_dict("records"))
    assert auth.iniciar_sesion(d, "ana", "ana-2026x").ok


def test_documento_con_ceros_a_la_izquierda_sobrevive_a_excel(store):
    _crear(store, documento="0012345")
    otra = leer_libro(escribir_libro({n: store.tabla(n) for n in schema.SHEET_NAMES}))
    assert otra[schema.USUARIOS].iloc[0]["documento"] == "0012345"


@pytest.mark.parametrize("nombre, ocupados, esperado", [
    ("Ana Gómez", [], "ana.gomez"),
    ("  ÁNGELA   peña ", [], "angela.pena"),
    ("Ana María Gómez Ruiz", [], "ana.gomez"),
    ("Ana Gómez", ["ana.gomez"], "ana.gomez2"),
    ("Ana Gómez", ["ana.gomez", "ANA.GOMEZ2"], "ana.gomez3"),
    ("Admin", [], "admin2"),
    ("Jo", [], "jou"),
    ("", [], ""),
    ("!!!", [], ""),
])
def test_sugerir_usuario(nombre, ocupados, esperado):
    assert usuarios.sugerir_usuario(nombre, ocupados) == esperado


def test_sugerencia_siempre_es_un_usuario_valido(store):
    for nombre in ("José Ñañez", "María-José O'Neil", "Li", "Un nombre larguísimo de verdad para probar el corte"):
        u = usuarios.sugerir_usuario(nombre)
        assert usuarios._PATRON.match(u), u


@pytest.mark.parametrize("clave, puntos, texto", [
    ("", 0, "Sin clave"),
    ("abc", 0, "Muy corta"),
    ("12345678", 1, "Muy fácil"),
    ("aaaaaaaaaa", 1, "Muy fácil"),
    ("estanquero", 1, "Débil"),
    ("estanco2026", 2, "Aceptable"),
    ("Estanco2026", 3, "Buena"),
    ("Estanco-La-Quinta-2026", 4, "Muy segura"),
])
def test_fuerza_de_la_clave(clave, puntos, texto):
    f = usuarios.fuerza_clave(clave)
    assert (f.puntos, f.texto) == (puntos, texto)


def test_resumen_y_filtros(store):
    _crear(store, "ana", "Ana Gómez", telefono="3001234567")
    _crear(store, "pedro", "Pedro Peña", perfil=ADMIN, cargo="Dueño")
    _crear(store, "sava", "SAVA Software", perfil=MAESTRO, correo="soporte@sava.co")
    _crear(store, "luis", "Luis Ángel", documento="1115")
    usuarios.activar(store, "luis", False, rol=ADMIN, actor="pedro")
    df = usuarios.lista(store)
    assert usuarios.resumen(df) == {"activos": 3, "desactivados": 1, MAESTRO: 1, ADMIN: 1, VENDEDOR: 1}
    assert usuarios.resumen(df.iloc[0:0])["activos"] == 0

    def nombres(**kw):
        return usuarios.filtrar(df, **kw)["usuario"].tolist()

    assert nombres() == ["ana", "pedro", "sava", "luis"]  # activos primero, luego por nombre
    assert nombres(texto="pena") == ["pedro"]  # sin tildes
    assert nombres(texto="ANGEL") == ["luis"]
    assert nombres(texto="300 123 4567") == ["ana"]  # el teléfono se encuentra aunque se escriba con espacios
    assert nombres(texto="3001234") == ["ana"]
    assert nombres(texto="sava.co") == ["sava"]
    assert nombres(texto="dueño") == ["pedro"]
    assert nombres(perfiles=[VENDEDOR]) == ["ana", "luis"]
    assert nombres(estado="activos") == ["ana", "pedro", "sava"]
    assert nombres(estado="desactivados") == ["luis"]
    assert nombres(texto="nadie") == []


def test_actividad_desde_la_bitacora(store):
    _crear(store)
    assert usuarios.actividad(store.tabla(schema.BITACORA), "ana") == usuarios.Actividad(0)
    auditoria.registrar_proveedor(lambda: ("ana", ADMIN))
    usuarios.editar_datos(store, "ana", Datos("Ana G."), rol=ADMIN)
    usuarios.editar_datos(store, "ana", Datos("Ana Gómez"), rol=ADMIN)
    a = usuarios.actividad(store.tabla(schema.BITACORA), "ana")
    assert a.cambios == 2 and a.ultima_accion == "Datos de ana: nombre" and a.ultima_fecha
    assert usuarios.actividad(store.tabla(schema.BITACORA), "pedro").cambios == 0


@pytest.mark.parametrize("nombre, esperado", [
    ("Ana María Gómez", "AG"), ("sava", "S"), ("", "?"), ("  ", "?"), ("Ñoño Peña", "ÑP")])
def test_iniciales(nombre, esperado):
    assert usuarios.iniciales(nombre) == esperado


def test_fecha_local_de_creacion():
    assert usuarios.fecha_local("2026-12-06T02:00:00+00:00") == "2026-12-05"  # 9 p. m. del sábado en Bogotá
    assert usuarios.fecha_local("") == "" and usuarios.fecha_local(None) == "" and usuarios.fecha_local("x") == ""
