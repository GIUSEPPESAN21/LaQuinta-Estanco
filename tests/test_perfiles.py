"""Perfiles de acceso: administrador (todo el panel) y vendedor (solo vender)."""
from __future__ import annotations

from datetime import date

import pytest

from core import auth, caja, config, permisos, schema
from core.inventario import (
    ProductoNuevo,
    ajustar_stock,
    crear_producto,
    crear_productos_lote,
    editar_producto,
    registrar_entrada,
)
from core.permisos import ADMIN, VENDEDOR, PermisoDenegadoError
from core.ventas import ItemCarrito, anular_venta, registrar_venta

from .conftest import AHORA

RAPIDO = 1_000  # iteraciones bajas solo para que las pruebas corran rápido


@pytest.fixture(autouse=True)
def _sin_bloqueos():
    auth.reiniciar_bloqueos()
    yield
    auth.reiniciar_bloqueos()


def _producto() -> ProductoNuevo:
    return ProductoNuevo(nombre="Club Colombia", categoria="Cerveza", presentacion="Botella 330 ml",
                         precio_venta=4000, costo=2800, stock_minimo=6, stock_inicial=10)


# ------------------------------------------------------------------ permisos
def test_matriz_de_perfiles():
    assert permisos.pantallas_permitidas(ADMIN) == ["hoy", "vender", "turno", "mis_ventas", "inventario", "centro",
                                                    "ventas", "novedades", "caja", "reportes", "usuarios", "ajustes"]
    assert permisos.pantallas_permitidas(VENDEDOR) == ["vender", "turno", "mis_ventas"]
    assert permisos.pantallas_permitidas("desconocido") == []
    assert permisos.pantalla_inicial(ADMIN) == "hoy" and permisos.pantalla_inicial(VENDEDOR) == "vender"
    assert permisos.nombre_rol(ADMIN) == "Administrador" and permisos.nombre_rol(VENDEDOR) == "Vendedor"
    assert permisos.nombre_rol("otro") == "Otro"
    # Toda pantalla pide una capacidad que el administrador tiene.
    assert all(permisos.puede(ADMIN, cap) for cap in permisos.PANTALLAS.values())


def test_requerir_mensaje_amable():
    with pytest.raises(PermisoDenegadoError, match="Vendedor") as exc:
        permisos.requerir(VENDEDOR, permisos.GESTIONAR_INVENTARIO)
    assert isinstance(exc.value, ValueError)  # la interfaz lo muestra como error normal
    assert exc.value.capacidad == permisos.GESTIONAR_INVENTARIO
    permisos.requerir(ADMIN, permisos.GESTIONAR_INVENTARIO)


def test_vendedor_vende_pero_no_toca_lo_demas(store_con_productos):
    s = store_con_productos
    venta = registrar_venta(s, [ItemCarrito(sku="LQ-0001", modo="unidad", cantidad=1)], "Efectivo", edad_verificada=True, ahora=AHORA,
                            rol=VENDEDOR)
    assert venta["total"] == 3500
    antes = {n: s.tabla(n).copy() for n in schema.SHEET_NAMES}
    prohibidas = [
        lambda: crear_producto(s, _producto(), ahora=AHORA, rol=VENDEDOR),
        lambda: crear_productos_lote(s, [_producto()], ahora=AHORA, rol=VENDEDOR),
        lambda: editar_producto(s, "LQ-0001", {"precio_venta": 1}, rol=VENDEDOR),
        lambda: registrar_entrada(s, "LQ-0001", 5, 2400, ahora=AHORA, rol=VENDEDOR),
        lambda: ajustar_stock(s, "LQ-0001", 0, "conteo", ahora=AHORA, rol=VENDEDOR),
        lambda: anular_venta(s, int(venta["id"]), "error", ahora=AHORA, rol=VENDEDOR),
        lambda: caja.cerrar_caja(s, date(2026, 12, 5), 0, 3500, ahora=AHORA, rol=VENDEDOR),
        lambda: config.guardar(s, {"negocio.nombre": "Otro"}, rol=VENDEDOR),
    ]
    for accion in prohibidas:
        with pytest.raises(PermisoDenegadoError):
            accion()
    for n in schema.SHEET_NAMES:  # nada cambió
        assert s.tabla(n).equals(antes[n]), n


def test_rol_desconocido_no_vende(store_con_productos):
    with pytest.raises(PermisoDenegadoError):
        registrar_venta(store_con_productos, [ItemCarrito(sku="LQ-0001", modo="unidad", cantidad=1)], "Efectivo", edad_verificada=True,
                        rol="")


def test_admin_puede_todo(store_con_productos):
    s = store_con_productos
    venta = registrar_venta(s, [ItemCarrito(sku="LQ-0001", modo="unidad", cantidad=1)], "Efectivo", edad_verificada=True, ahora=AHORA, rol=ADMIN)
    anular_venta(s, int(venta["id"]), "prueba", ahora=AHORA, rol=ADMIN)
    assert ajustar_stock(s, "LQ-0001", 29, "rotura", ahora=AHORA, rol=ADMIN) == -1


# ---------------------------------------------------------------------- claves
def test_huella_de_clave():
    h = auth.hash_clave("clave-segura", iteraciones=RAPIDO)
    assert auth.es_hash(h) and h.startswith("pbkdf2_sha256$1000$")
    assert "clave-segura" not in h
    assert auth.verificar_clave("clave-segura", h)
    assert not auth.verificar_clave("clave-segurA", h) and not auth.verificar_clave("", h)
    assert h != auth.hash_clave("clave-segura", iteraciones=RAPIDO)  # sal distinta cada vez
    assert not auth.verificar_clave("clave-segura", "texto-plano")
    assert not auth.verificar_clave("x", "pbkdf2_sha256$10$@@@$@@@")
    with pytest.raises(ValueError, match="8 caracteres"):
        auth.hash_clave("corta")
    # La clave única de siempre también acepta la huella.
    assert auth.clave_valida("clave-segura", h)


def test_iteraciones_por_defecto_robustas():
    assert auth.ITERACIONES >= 600_000


# -------------------------------------------------------------------- usuarios
def _tabla() -> dict:
    h = auth.hash_clave("dueno-2026", iteraciones=RAPIDO)
    v = auth.hash_clave("venta-2026", iteraciones=RAPIDO)
    return {
        "Carlos": {"nombre": "Carlos Pérez", "rol": "admin", "clave": h},
        "ana": {"nombre": "Ana", "rol": "vendedor", "clave": v},
    }


def test_cargar_usuarios_validos():
    d = auth.cargar_usuarios(_tabla())
    assert d.activo and d.errores == ()
    assert set(d.usuarios) == {"carlos", "ana"}  # usuario sin mayúsculas ni espacios
    assert d.usuarios["ana"][0] == auth.Usuario("ana", "Ana", VENDEDOR)


def test_cargar_usuarios_descarta_lo_invalido():
    tabla = _tabla() | {
        "pepe": {"rol": "vendedor", "clave": "texto-plano"},
        "luis": {"rol": "gerente", "clave": _tabla()["ana"]["clave"]},
        " CARLOS ": {"rol": "admin", "clave": _tabla()["ana"]["clave"]},
        "malo": "no es tabla",
    }
    d = auth.cargar_usuarios(tabla)
    assert set(d.usuarios) == {"carlos", "ana"}
    texto = " ".join(d.errores)
    assert "pepe" in texto and "nunca en texto" in texto
    assert "gerente" in texto and "repetido" in texto and "malo" in texto
    assert "texto-plano" not in texto  # el error no repite la clave


def test_sin_administrador_no_activa_usuarios():
    solo_vendedor = {"ana": _tabla()["ana"]}
    d = auth.cargar_usuarios(solo_vendedor)
    assert not d.activo and any("admin" in e for e in d.errores)
    assert not auth.cargar_usuarios(None).activo and auth.cargar_usuarios(None).errores == ()


def test_iniciar_sesion():
    d = auth.cargar_usuarios(_tabla())
    r = auth.iniciar_sesion(d, " Ana ", "venta-2026", ahora=0.0)
    assert r.ok and r.usuario.rol == VENDEDOR
    assert auth.iniciar_sesion(d, "carlos", "dueno-2026", ahora=0.0).usuario.rol == ADMIN
    malo = auth.iniciar_sesion(d, "ana", "dueno-2026", ahora=0.0)
    nadie = auth.iniciar_sesion(d, "nadie", "x", ahora=0.0)
    assert not malo.ok and not nadie.ok
    assert malo.motivo == nadie.motivo == "Usuario o clave incorrectos."  # no revela si el usuario existe


def test_bloqueo_por_usuario_y_desbloqueo():
    d = auth.cargar_usuarios(_tabla())
    for k in range(auth.MAX_INTENTOS):
        assert not auth.iniciar_sesion(d, "ana", "mala", ahora=float(k)).ok
    r = auth.iniciar_sesion(d, "ana", "venta-2026", ahora=10.0)
    assert not r.ok and "15 minutos" in r.motivo
    assert auth.iniciar_sesion(d, "carlos", "dueno-2026", ahora=10.0).ok  # otro usuario no se afecta
    assert auth.iniciar_sesion(d, "ana", "venta-2026", ahora=10.0 + auth.BLOQUEO_SEGUNDOS).ok


def test_intentos_viejos_no_cuentan_y_acierto_reinicia():
    d = auth.cargar_usuarios(_tabla())
    for k in range(auth.MAX_INTENTOS - 1):
        auth.iniciar_sesion(d, "ana", "mala", ahora=float(k))
    assert auth.iniciar_sesion(d, "ana", "venta-2026", ahora=5.0).ok
    for k in range(auth.MAX_INTENTOS - 1):
        auth.iniciar_sesion(d, "ana", "mala", ahora=6.0 + k)
    assert not auth.usuario_bloqueado("ana", ahora=20.0)
    auth.iniciar_sesion(d, "ana", "mala", ahora=6.0 + auth.BLOQUEO_SEGUNDOS + 1)
    assert not auth.usuario_bloqueado("ana", ahora=6.0 + auth.BLOQUEO_SEGUNDOS + 2)


def test_usuario_unico_es_admin():
    u = auth.usuario_unico("Estanco La Quinta")
    assert u.rol == ADMIN and u.nombre == "Estanco La Quinta" and u.usuario == auth.USUARIO_UNICO
    assert auth.usuario_unico().nombre == "Administrador"
