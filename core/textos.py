"""Saneamiento de texto libre antes de guardarlo en Excel."""
from __future__ import annotations

_PELIGROSOS = ("=", "+", "-", "@", "\t", "\r")


def limpiar(texto: object, max_len: int = 200) -> str:
    """Quita espacios sobrantes, recorta y evita que el texto se vuelva fórmula.

    Un texto que empieza por "=", "+", "-" o "@" se guarda con un apóstrofo
    delante, así Excel lo muestra tal cual y nunca lo ejecuta.
    """
    if texto is None:
        return ""
    limpio = " ".join(str(texto).split())[:max_len]
    if limpio.startswith(_PELIGROSOS):
        limpio = "'" + limpio
    return limpio
