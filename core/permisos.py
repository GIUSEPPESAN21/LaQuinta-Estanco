"""Perfiles de acceso (administrador y vendedor) y lo que cada uno puede hacer.

El permiso se revalida dentro de cada función de `core/` que cambia datos:
ocultar una pantalla o un botón no es control de acceso.
"""
from __future__ import annotations

ADMIN = "admin"
VENDEDOR = "vendedor"
ROLES: tuple[str, ...] = (ADMIN, VENDEDOR)

# Capacidades: acciones que cambian datos o muestran información del negocio.
VENDER = "vender"
GESTIONAR_INVENTARIO = "gestionar_inventario"
ANULAR_VENTA = "anular_venta"
CUADRE_CAJA = "cuadre_caja"
CONFIGURAR_NEGOCIO = "configurar_negocio"
VER_METRICAS = "ver_metricas"

CAPACIDADES: dict[str, frozenset[str]] = {
    ADMIN: frozenset(
        {VENDER, GESTIONAR_INVENTARIO, ANULAR_VENTA, CUADRE_CAJA, CONFIGURAR_NEGOCIO, VER_METRICAS}
    ),
    VENDEDOR: frozenset({VENDER}),
}

# Pantallas del menú (url_path) y la capacidad que pide cada una.
PANTALLAS: dict[str, str] = {
    "hoy": VER_METRICAS,
    "vender": VENDER,
    "inventario": GESTIONAR_INVENTARIO,
    "ventas": ANULAR_VENTA,
    "caja": CUADRE_CAJA,
    "reportes": VER_METRICAS,
    "ajustes": CONFIGURAR_NEGOCIO,
}

_NOMBRES = {ADMIN: "Administrador", VENDEDOR: "Vendedor"}


class PermisoDenegadoError(ValueError):
    """La acción no está permitida para el perfil que inició sesión."""

    def __init__(self, rol: str, capacidad: str) -> None:
        self.rol = rol
        self.capacidad = capacidad
        super().__init__(f"Su perfil ({nombre_rol(rol)}) no tiene permiso para esta acción. Pídasela al administrador.")


def nombre_rol(rol: str) -> str:
    return _NOMBRES.get(rol, str(rol).capitalize())


def puede(rol: str, capacidad: str) -> bool:
    return capacidad in CAPACIDADES.get(rol, frozenset())


def requerir(rol: str, capacidad: str) -> None:
    """Primera línea de cada función sensible de `core/`. Lanza `PermisoDenegadoError`."""
    if not puede(rol, capacidad):
        raise PermisoDenegadoError(rol, capacidad)


def pantallas_permitidas(rol: str) -> list[str]:
    """Pantallas del menú que el perfil puede abrir, en el orden del menú."""
    return [p for p, cap in PANTALLAS.items() if puede(rol, cap)]


def pantalla_inicial(rol: str) -> str:
    """El administrador abre en «Hoy»; el vendedor, directo en «Vender»."""
    return "hoy" if puede(rol, VER_METRICAS) else "vender"
