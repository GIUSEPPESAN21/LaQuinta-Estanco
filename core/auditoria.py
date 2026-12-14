"""Bitácora de cambios: quién guardó qué y cuándo, para que el perfil maestro audite.

`core/` no conoce la sesión de Streamlit. `app.py` registra un *proveedor* que dice quién
está usando el programa en esta sesión; cada transacción de `Store` le pregunta y, si hay
alguien, deja una fila en la hoja `bitacora`. Sin proveedor (pruebas, herramientas) no se
anota nada.
"""
from __future__ import annotations

from collections.abc import Callable
from datetime import datetime

from core import schema
from core.timeutil import BOGOTA, now_utc, to_iso_utc

MAX_FILAS = 5000  # se conservan las más recientes para que la base no crezca sin límite

Actor = tuple[str, str]  # (usuario, rol)
_proveedor: Callable[[], Actor | None] | None = None


def registrar_proveedor(fn: Callable[[], Actor | None] | None) -> None:
    global _proveedor
    _proveedor = fn


def actor_actual() -> Actor | None:
    if _proveedor is None:
        return None
    try:
        return _proveedor()
    except Exception:  # noqa: BLE001 - la bitácora nunca debe impedir un guardado
        return None


def anotar(tx, accion: str, ahora: datetime | None = None) -> None:
    """Agrega la fila a la bitácora dentro de la transacción abierta (`tx`)."""
    actor = actor_actual()
    if actor is None:
        return
    ahora = ahora or now_utc()
    local = ahora.astimezone(BOGOTA)
    tx.agregar(schema.BITACORA, [{
        "id": tx.siguiente_id(schema.BITACORA),
        "fecha_utc": to_iso_utc(ahora),
        "fecha_local": local.date().isoformat(),
        "hora_local": local.strftime("%H:%M:%S"),
        "usuario": actor[0],
        "rol": actor[1],
        "accion": str(accion)[:200],
    }])
    bit = tx.tabla(schema.BITACORA)
    if len(bit) > MAX_FILAS:
        tx.reemplazar(schema.BITACORA, bit.iloc[-MAX_FILAS:])
