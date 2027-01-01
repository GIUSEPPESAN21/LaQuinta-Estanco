"""Acceso al programa: usuarios con perfil (maestro, administrador o vendedor) y clave propia.

Los usuarios vienen de dos lugares:

- Los **secrets** de Streamlit (opcional; lo normal es crear todos desde el programa):

    [USUARIOS.carlos]
    nombre = "Carlos Pérez"
    rol = "admin"            # "admin" o "vendedor"
    clave = "pbkdf2_sha256$600000$<sal>$<hash>"   # generada con tools/crear_usuario.py

- La hoja `usuarios` de la base, donde el administrador o el maestro crean a todos los usuarios
  (maestro, administrador y vendedor) desde la pantalla Usuarios (`core/usuarios.py`). Si un usuario está en los dos lados, valen los secrets.

La clave nunca se guarda en texto: solo su huella PBKDF2-SHA256 con sal propia.
Sin la tabla `USUARIOS`, el programa sigue con la clave única `APP_PASSWORD` de siempre
(perfil administrador), para no dejar por fuera al negocio el día de la actualización.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import threading
import time
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from functools import lru_cache

from core import maestra as clave_maestra
from core.permisos import ADMIN, MAESTRO, ROLES, ROLES_DEL_PROGRAMA

MAX_INTENTOS = 5
BLOQUEO_SEGUNDOS = 15 * 60
ITERACIONES = 600_000  # recomendación OWASP 2023 para PBKDF2-SHA256
PREFIJO = "pbkdf2_sha256"
LARGO_MINIMO_CLAVE = 8
USUARIO_UNICO = "admin"  # usuario implícito del modo de clave única (APP_PASSWORD)


@dataclass(frozen=True)
class Usuario:
    usuario: str
    nombre: str
    rol: str


# --- Claves -------------------------------------------------------------------------------------


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).decode("ascii").rstrip("=")


def _desde_b64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def hash_clave(clave: str, iteraciones: int = ITERACIONES, sal: bytes | None = None) -> str:
    """Huella para guardar en los secrets: `pbkdf2_sha256$<iteraciones>$<sal>$<hash>`."""
    if len(clave) < LARGO_MINIMO_CLAVE:
        raise ValueError(f"La clave debe tener al menos {LARGO_MINIMO_CLAVE} caracteres.")
    sal = sal or secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", clave.encode("utf-8"), sal, iteraciones)
    return f"{PREFIJO}${iteraciones}${_b64(sal)}${_b64(dk)}"


def es_hash(guardada: str) -> bool:
    partes = (guardada or "").split("$")
    return len(partes) == 4 and partes[0] == PREFIJO and partes[1].isdigit()


def verificar_clave(ingresada: str, guardada: str) -> bool:
    """Compara en tiempo constante contra una huella PBKDF2."""
    if not ingresada or not es_hash(guardada):
        return False
    _, iteraciones, sal, esperado = guardada.split("$")
    try:
        dk = hashlib.pbkdf2_hmac("sha256", ingresada.encode("utf-8"), _desde_b64(sal), int(iteraciones))
        return hmac.compare_digest(dk, _desde_b64(esperado))
    except (ValueError, TypeError):
        return False


def clave_valida(ingresada: str, configurada: str) -> bool:
    """Clave única de siempre (`APP_PASSWORD`): huella PBKDF2, `sha256:<hex>` o texto."""
    if not configurada or not ingresada:
        return False
    if es_hash(configurada):
        return verificar_clave(ingresada, configurada)
    if configurada.startswith("sha256:"):
        digest = hashlib.sha256(ingresada.encode("utf-8")).hexdigest()
        return hmac.compare_digest(digest, configurada.removeprefix("sha256:").strip().lower())
    return hmac.compare_digest(ingresada.encode("utf-8"), configurada.encode("utf-8"))


def bloqueado(intentos_fallidos: int) -> bool:
    return intentos_fallidos >= MAX_INTENTOS


# --- Usuarios -----------------------------------------------------------------------------------


@dataclass(frozen=True)
class Directorio:
    """Usuarios válidos leídos de los secrets, con las claves en huella."""

    usuarios: dict[str, tuple[Usuario, str]]
    errores: tuple[str, ...] = ()

    @property
    def activo(self) -> bool:
        """Hay al menos un administrador (o el maestro): se entra con usuario y clave."""
        return any(u.rol in (ADMIN, MAESTRO) for u, _ in self.usuarios.values())


def normalizar_usuario(usuario: str) -> str:
    return (usuario or "").strip().lower()


def cargar_usuarios(tabla: Mapping | None) -> Directorio:
    """Lee la tabla `USUARIOS` de los secrets. Lo inválido se descarta y se informa en `errores`."""
    usuarios: dict[str, tuple[Usuario, str]] = {}
    errores: list[str] = []
    for clave_usuario, datos in (tabla or {}).items():
        usuario = normalizar_usuario(str(clave_usuario))
        if not usuario or not isinstance(datos, Mapping):
            errores.append(f"Usuario «{clave_usuario}»: formato inválido.")
            continue
        rol = str(datos.get("rol", "")).strip().lower()
        huella = str(datos.get("clave", "")).strip()
        nombre = str(datos.get("nombre", "")).strip() or usuario
        if rol not in ROLES:
            errores.append(f"Usuario «{usuario}»: perfil «{rol}» no existe (use maestro, admin o vendedor).")
            continue
        if not es_hash(huella):
            errores.append(f"Usuario «{usuario}»: la clave debe ir como huella (tools/crear_usuario.py), nunca en texto.")
            continue
        if usuario in usuarios:
            errores.append(f"Usuario «{usuario}» repetido.")
            continue
        usuarios[usuario] = (Usuario(usuario=usuario, nombre=nombre, rol=rol), huella)
    d = Directorio(usuarios=usuarios, errores=tuple(errores))
    if usuarios and not d.activo:
        errores.append("No hay ningún usuario con perfil admin o maestro: se mantiene la clave única.")
        d = Directorio(usuarios=usuarios, errores=tuple(errores))
    return d


def combinar(directorio: Directorio, filas: Iterable[Mapping]) -> Directorio:
    """Suma los usuarios activos de la hoja `usuarios` a los de los secrets (que mandan si se repiten).

    Desde la base valen los perfiles maestro, administrador y vendedor con clave en huella: una fila
    editada a mano con un perfil inventado o la clave en texto se ignora.
    """
    usuarios = dict(directorio.usuarios)
    errores = list(directorio.errores)
    for f in filas:
        usuario = normalizar_usuario(str(f.get("usuario", "")))
        if not usuario or not int(f.get("activo") or 0):
            continue
        rol = str(f.get("rol", "")).strip().lower()
        huella = str(f.get("clave", "")).strip()
        if rol not in ROLES_DEL_PROGRAMA or not es_hash(huella):
            errores.append(f"Usuario «{usuario}» de la base: datos inválidos, no puede entrar.")
            continue
        if usuario in usuarios:
            continue
        nombre = str(f.get("nombre", "")).strip() or usuario
        usuarios[usuario] = (Usuario(usuario=usuario, nombre=nombre, rol=rol), huella)
    return Directorio(usuarios=usuarios, errores=tuple(errores))


# Bloqueo por usuario (sobrevive a cerrar la pestaña; dura mientras el servidor esté encendido).
_candado = threading.Lock()
_freno_maestra = clave_maestra.Freno()
_fallos: dict[str, list[float]] = {}
_bloqueado_hasta: dict[str, float] = {}


@lru_cache(maxsize=1)
def _huella_ficticia() -> str:
    return hash_clave(secrets.token_urlsafe(16))


def usuario_bloqueado(usuario: str, ahora: float | None = None) -> bool:
    ahora = time.monotonic() if ahora is None else ahora
    usuario = normalizar_usuario(usuario)
    with _candado:
        hasta = _bloqueado_hasta.get(usuario)
        if hasta is None:
            return False
        if ahora >= hasta:
            _bloqueado_hasta.pop(usuario, None)
            _fallos.pop(usuario, None)
            return False
        return True


def _registrar_fallo(usuario: str, ahora: float) -> None:
    _freno_maestra.fallo()
    with _candado:
        recientes = [t for t in _fallos.get(usuario, []) if ahora - t < BLOQUEO_SEGUNDOS] + [ahora]
        _fallos[usuario] = recientes
        if len(recientes) >= MAX_INTENTOS:
            _bloqueado_hasta[usuario] = ahora + BLOQUEO_SEGUNDOS


def reiniciar_bloqueos() -> None:
    """Solo para pruebas."""
    with _candado:
        _fallos.clear()
        _bloqueado_hasta.clear()
    _freno_maestra.reiniciar()


@dataclass(frozen=True)
class ResultadoAcceso:
    usuario: Usuario | None
    motivo: str = ""

    @property
    def ok(self) -> bool:
        return self.usuario is not None


def abre_maestra(ingresada: str, maestra: str) -> bool:
    """¿Es la clave maestra de SAVA? Deja de abrir un rato si hubo demasiados fallos en el servidor."""
    return _freno_maestra.abierto() and clave_maestra.coincide(ingresada, maestra)


def cuenta_de_soporte(directorio: Directorio) -> Usuario | None:
    """La cuenta con la que entra SAVA: el maestro o, si no hay, el primer administrador."""
    usuarios = [u for u, _ in directorio.usuarios.values()]
    return next((u for rol in (MAESTRO, ADMIN) for u in usuarios if u.rol == rol), None)


def iniciar_sesion(directorio: Directorio, usuario: str, clave: str, ahora: float | None = None) -> ResultadoAcceso:
    """Valida usuario y clave. Mensaje genérico y tiempo parejo: no revela si el usuario existe."""
    ahora = time.monotonic() if ahora is None else ahora
    usuario = normalizar_usuario(usuario)
    if usuario_bloqueado(usuario, ahora):
        _freno_maestra.fallo()  # también cuenta: si no, daría intentos sin fin contra la maestra
        return ResultadoAcceso(None, "Demasiados intentos con este usuario. Espere 15 minutos.")
    registro = directorio.usuarios.get(usuario)
    if registro is None:
        verificar_clave(clave or "x", _huella_ficticia())
        _registrar_fallo(usuario, ahora)
        return ResultadoAcceso(None, "Usuario o clave incorrectos.")
    datos, huella = registro
    if not verificar_clave(clave, huella):
        _registrar_fallo(usuario, ahora)
        return ResultadoAcceso(None, "Usuario o clave incorrectos.")
    with _candado:
        _fallos.pop(usuario, None)
    return ResultadoAcceso(datos)


def entrar_clave_unica(ingresada: str, configurada: str, ahora: float | None = None) -> bool:
    """Clave única con el mismo bloqueo de 15 minutos de los usuarios (cuenta para todas las pestañas)."""
    ahora = time.monotonic() if ahora is None else ahora
    if usuario_bloqueado(USUARIO_UNICO, ahora):
        _freno_maestra.fallo()
        return False
    if not clave_valida(ingresada, configurada):
        _registrar_fallo(USUARIO_UNICO, ahora)
        return False
    with _candado:
        _fallos.pop(USUARIO_UNICO, None)
    return True


def usuario_unico(nombre_negocio: str = "") -> Usuario:
    """Quien entra con la clave única `APP_PASSWORD`: administrador."""
    return Usuario(usuario=USUARIO_UNICO, nombre=nombre_negocio or "Administrador", rol=ADMIN)
