"""Acceso al programa con una clave de administrador guardada en los secrets.

La suscripción incluye un solo acceso. Los usuarios por rol (vendedor,
administrador) vienen con la licencia de SAVA Stock.
"""
from __future__ import annotations

import hashlib
import hmac

MAX_INTENTOS = 5


def clave_valida(ingresada: str, configurada: str) -> bool:
    """Compara en tiempo constante. Acepta la clave en texto o como `sha256:<hex>`."""
    if not configurada or not ingresada:
        return False
    if configurada.startswith("sha256:"):
        digest = hashlib.sha256(ingresada.encode("utf-8")).hexdigest()
        return hmac.compare_digest(digest, configurada.removeprefix("sha256:").strip().lower())
    return hmac.compare_digest(ingresada.encode("utf-8"), configurada.encode("utf-8"))


def bloqueado(intentos_fallidos: int) -> bool:
    return intentos_fallidos >= MAX_INTENTOS
