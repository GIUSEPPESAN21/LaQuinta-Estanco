"""Textos de los avisos «Cambio guardado» (sin Streamlit, con pruebas).

La pantalla muestra un aviso corto cada vez que algo queda guardado: una venta, un ajuste de
inventario, una caja, un usuario. Aquí solo se decide QUÉ decir; `views/contexto.py` lo muestra.
"""
from __future__ import annotations

TITULO = "Cambio guardado"

# Estados del indicador de la nube (barra lateral).
OK = "ok"
PENDIENTE = "pendiente"
SIN_RED = "sin_red"
CONFLICTO = "conflicto"


def hubo_cambio(resultado: object) -> bool:
    """Una operación de `core/` cambió algo si devolvió un valor que no está vacío.

    `None` o `False` = falló o no hizo nada; `0`, `[]`, `{}` o `""` = no había nada distinto que guardar.
    `True` (las acciones `... or True`), un número positivo, una venta o un código = sí guardó.
    """
    if resultado is None or resultado is False:
        return False
    if isinstance(resultado, bool):
        return True
    if isinstance(resultado, int | float):
        return resultado != 0
    if isinstance(resultado, str | list | tuple | dict | set | frozenset):
        return len(resultado) > 0
    return True


def texto_guardado(detalle: str | None = None) -> str:
    """«Cambio guardado» o «Cambio guardado · Venta registrada»."""
    detalle = (detalle or "").strip()
    if not detalle or detalle.lower() == TITULO.lower():
        return TITULO
    return f"{TITULO} · {detalle}"


def estado_nube(pendiente: bool, error: str | None, en_conflicto: bool) -> str:
    if en_conflicto:
        return CONFLICTO
    if error:
        return SIN_RED
    if pendiente:
        return PENDIENTE
    return OK


def aviso_por_cambio(antes: str | None, ahora: str) -> str | None:
    """Aviso cuando la conexión con la nube cambia de estado (None = nada que decir).

    Para no llenar la pantalla en plena venta, solo avisa cuando se cae internet y cuando vuelve.
    """
    if antes == ahora or antes is None:
        return None
    if ahora == SIN_RED:
        return "Sin internet: los cambios quedan guardados aquí y se suben solos cuando vuelva"
    if antes == SIN_RED and ahora == OK:
        return "Volvió internet: todo quedó guardado en la nube"
    return None
