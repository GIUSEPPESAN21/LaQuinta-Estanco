"""Sesión que sobrevive a recargar la página, con vencimiento a las 12 horas.

Al entrar se guarda en el navegador una *ficha* firmada (cookie). La ficha no lleva la clave: lleva
el usuario, el perfil, una huella corta de la clave guardada y la hora de entrada, firmados con un
secreto del servidor (HMAC-SHA256). Al recargar, la app lee la ficha y deja pasar solo si:

- la firma es correcta (nadie la editó),
- no han pasado 12 horas desde que entró ni 12 horas sin uso,
- no se cerró la sesión con «Salir» (ficha anulada),
- el usuario sigue activo, con el mismo perfil y la misma clave (si le cambian la clave, la ficha
  deja de servir).

Si la usaron seguido y se cumplen las 12 horas, la app avisa que recargue e inicie sesión de nuevo.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import threading
from collections.abc import Callable
from dataclasses import asdict, dataclass

NOMBRE_COOKIE = "lq_sesion"
HORAS = 12  # duración de la sesión; cambiar aquí (p. ej. a 10) cambia todo
DURACION = HORAS * 3600  # segundos: máximo de la sesión y máximo sin uso
GRACIA = 30 * 60  # después del aviso de las 12 horas, se cierra sola a la media hora

VIGENTE = "vigente"
AVISO = "aviso"  # cumplió 12 horas: se pide recargar e iniciar sesión
CERRADA = "cerrada"


@dataclass(frozen=True)
class Ficha:
    usuario: str
    rol: str
    huella: str  # huella corta de la clave guardada: si cambia la clave, la ficha no sirve
    inicio: int  # hora de entrada (segundos UTC)
    nonce: str
    clave_unica: bool = False


def huella_clave(guardada: str) -> str:
    """Huella corta de la clave guardada (ya en hash): sirve para notar un cambio de clave."""
    return hashlib.sha256(f"lq-ficha:{guardada}".encode()).hexdigest()[:16]


def secreto_desde(*partes: str) -> bytes:
    """Secreto de firma sacado de los secrets del servidor (nunca del navegador)."""
    return hashlib.sha256(("lq-sesion\x00" + "\x00".join(partes)).encode()).digest()


def nueva(usuario: str, rol: str, guardada: str, ahora: int, *, clave_unica: bool = False) -> Ficha:
    return Ficha(usuario=usuario, rol=rol, huella=huella_clave(guardada), inicio=int(ahora),
                 nonce=secrets.token_urlsafe(12), clave_unica=clave_unica)


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode("ascii")


def _desde_b64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def firmar(ficha: Ficha, secreto: bytes) -> str:
    cuerpo = _b64(json.dumps(asdict(ficha), separators=(",", ":"), sort_keys=True).encode())
    firma = _b64(hmac.new(secreto, cuerpo.encode(), hashlib.sha256).digest())
    return f"{cuerpo}.{firma}"


def leer(token: str | None, secreto: bytes) -> Ficha | None:
    """La ficha si la firma es válida; None si falta, está dañada o la editaron."""
    if not token or token.count(".") != 1 or len(token) > 1000:
        return None
    cuerpo, firma = token.split(".")
    esperada = _b64(hmac.new(secreto, cuerpo.encode(), hashlib.sha256).digest())
    if not hmac.compare_digest(firma, esperada):
        return None
    try:
        datos = json.loads(_desde_b64(cuerpo))
        return Ficha(usuario=str(datos["usuario"]), rol=str(datos["rol"]), huella=str(datos["huella"]),
                     inicio=int(datos["inicio"]), nonce=str(datos["nonce"]),
                     clave_unica=bool(datos.get("clave_unica", False)))
    except (ValueError, KeyError, TypeError):
        return None


def estado(inicio: int, ultimo_uso: int, ahora: int) -> str:
    """vigente, aviso (cumplió 12 horas: recargar e iniciar sesión) o cerrada."""
    if ahora < inicio - 300:  # reloj imposible: ficha del futuro
        return CERRADA
    if ahora - ultimo_uso > DURACION:
        return CERRADA  # más de 12 horas sin uso
    if ahora - inicio >= DURACION + GRACIA:
        return CERRADA
    if ahora - inicio >= DURACION:
        return AVISO
    return VIGENTE


def segundos_restantes(ficha: Ficha, ahora: int) -> int:
    """Vida que le queda a la cookie en el navegador (hasta cumplir las 12 horas)."""
    return max(0, ficha.inicio + DURACION - int(ahora))


class Anuladas:
    """Fichas cerradas con «Salir»: dejan de servir aunque el navegador aún las tenga."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._hasta: dict[str, int] = {}

    def anular(self, ficha: Ficha) -> None:
        with self._lock:
            self._hasta[ficha.nonce] = ficha.inicio + DURACION + GRACIA

    def anulada(self, ficha: Ficha, ahora: int) -> bool:
        with self._lock:
            self._hasta = {n: h for n, h in self._hasta.items() if h > ahora}
            return ficha.nonce in self._hasta


def validar(token: str | None, secreto: bytes, anuladas: Anuladas,
            clave_guardada: Callable[[Ficha], str | None], ahora: int) -> tuple[Ficha | None, bool]:
    """Ficha válida para retomar la sesión al recargar, y si venció por las 12 horas.

    ``clave_guardada`` devuelve la clave (en huella) que hoy tiene el usuario de la ficha, o None si
    ya no puede entrar (lo quitaron, lo desactivaron o le cambiaron el perfil).
    """
    ficha = leer(token, secreto)
    if ficha is None or anuladas.anulada(ficha, ahora):
        return None, False
    if estado(ficha.inicio, ahora, ahora) != VIGENTE:
        return None, True
    guardada = clave_guardada(ficha)
    if not guardada or not hmac.compare_digest(huella_clave(guardada), ficha.huella):
        return None, False
    return ficha, False


def script_guardar(token: str, max_age: int) -> str:
    """Guarda la ficha en una cookie del navegador (solo la ficha firmada, nunca la clave)."""
    valor = json.dumps(token)
    atributos = f"; path=/; max-age={int(max_age)}; SameSite=Lax"
    return (f"<script>(() => {{ const s = location.protocol === 'https:' ? '; Secure' : ''; "
            f"document.cookie = '{NOMBRE_COOKIE}=' + {valor} + '{atributos}' + s; }})();</script>")


def script_borrar() -> str:
    return (f"<script>document.cookie = '{NOMBRE_COOKIE}=; path=/; max-age=0; SameSite=Lax';</script>")
