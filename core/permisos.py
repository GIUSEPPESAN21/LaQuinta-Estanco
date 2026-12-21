"""Perfiles de acceso (maestro SAVA, administrador y vendedor) y lo que cada uno puede hacer.

El perfil **maestro** es de SAVA Software y tiene los mismos permisos que el administrador
(incluida la bitácora de cambios para auditar) y, además, crear negocios nuevos (`?n=`). Se crea desde
la pantalla Usuarios, igual que cualquier otro usuario.

El permiso se revalida dentro de cada función de `core/` que cambia datos:
ocultar una pantalla o un botón no es control de acceso.
"""
from __future__ import annotations

MAESTRO = "maestro"
ADMIN = "admin"
VENDEDOR = "vendedor"
ROLES: tuple[str, ...] = (MAESTRO, ADMIN, VENDEDOR)
# Perfiles que se pueden crear desde el programa (todos).
ROLES_DEL_PROGRAMA: tuple[str, ...] = (MAESTRO, ADMIN, VENDEDOR)

# Capacidades: acciones que cambian datos o muestran información del negocio.
VENDER = "vender"
GESTIONAR_INVENTARIO = "gestionar_inventario"
ANULAR_VENTA = "anular_venta"
CUADRE_CAJA = "cuadre_caja"
CONFIGURAR_NEGOCIO = "configurar_negocio"
VER_METRICAS = "ver_metricas"
GESTIONAR_USUARIOS = "gestionar_usuarios"
VER_BITACORA = "ver_bitacora"
# Abrir y cerrar el propio turno de caja y anotar salidas del cajón durante ese turno.
MANEJAR_TURNO = "manejar_turno"
# Crear los negocios que comparten esta app (`?n=`). Solo el maestro de SAVA, nunca el administrador de un cliente.
GESTIONAR_NEGOCIOS = "gestionar_negocios"

_ADMIN = frozenset({
    VENDER, GESTIONAR_INVENTARIO, ANULAR_VENTA, CUADRE_CAJA, CONFIGURAR_NEGOCIO, VER_METRICAS,
    GESTIONAR_USUARIOS, VER_BITACORA, MANEJAR_TURNO,
})

CAPACIDADES: dict[str, frozenset[str]] = {
    MAESTRO: _ADMIN | {GESTIONAR_NEGOCIOS},  # igual al administrador, más crear negocios
    ADMIN: _ADMIN,
    VENDEDOR: frozenset({VENDER, MANEJAR_TURNO}),
}

# Pantallas del menú (url_path) y la capacidad que pide cada una.
PANTALLAS: dict[str, str] = {
    "hoy": VER_METRICAS,
    "vender": VENDER,
    "turno": MANEJAR_TURNO,
    "mis_ventas": VENDER,  # las ventas propias del día y los avisos al administrador
    "inventario": GESTIONAR_INVENTARIO,
    "centro": GESTIONAR_INVENTARIO,
    "ventas": ANULAR_VENTA,
    "novedades": ANULAR_VENTA,  # lo que reportan los vendedores; aprueba o rechaza anulaciones
    "caja": CUADRE_CAJA,
    "reportes": VER_METRICAS,
    "usuarios": GESTIONAR_USUARIOS,
    "ajustes": CONFIGURAR_NEGOCIO,
}
# «Negocios» no está en PANTALLAS a propósito: se agrega aparte en app.py, solo al maestro y solo en la app principal.

_NOMBRES = {MAESTRO: "Maestro SAVA", ADMIN: "Administrador", VENDEDOR: "Vendedor"}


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


# Pantallas que sobran a quien ya ve todas las ventas: «Mis ventas» repite lo que el administrador
# tiene en Ventas y Novedades, así que solo aparece para el vendedor.
_SOLO_SI_NO_PUEDE: dict[str, str] = {"mis_ventas": ANULAR_VENTA}


def pantallas_permitidas(rol: str) -> list[str]:
    """Pantallas del menú que el perfil puede abrir, en el orden del menú."""
    return [p for p, cap in PANTALLAS.items()
            if puede(rol, cap) and not (p in _SOLO_SI_NO_PUEDE and puede(rol, _SOLO_SI_NO_PUEDE[p]))]


def pantalla_inicial(rol: str) -> str:
    """El administrador abre en «Hoy»; el vendedor, directo en «Vender»."""
    return "hoy" if puede(rol, VER_METRICAS) else "vender"
