"""Varios negocios en una misma app de SAVA Stock: una base por negocio, elegida con `?n=<slug>`.

Cada negocio guarda su base en `negocios/<slug>/` del repositorio de datos (catálogo, configuración y usuarios en
`catalogo.xlsx`; lo operativo, un archivo por mes, ver `core.particionado`). El registro de negocios vive en
`negocios/_registro.json` del mismo repositorio. Un negocio solo escribe en su propia carpeta, aunque todos
compartan el token.

Cada negocio tiene SUS usuarios (hoja `usuarios` de su base). De los usuarios de los secrets solo entra el perfil
maestro de SAVA (soporte); los administradores y vendedores de un cliente nunca entran a otro negocio.
Sin Streamlit ni reloj.
"""
from __future__ import annotations

import json
import re
import secrets
from collections.abc import Callable
from dataclasses import asdict, dataclass

from core import auth, config, usuarios
from core.permisos import ADMIN, GESTIONAR_NEGOCIOS, requerir
from core.storage import Backend, ConflictoError, Store

CARPETA = "negocios"
RUTA_REGISTRO = f"{CARPETA}/_registro.json"
MAX_RECOMENDADO = 3  # negocios por repositorio de datos (Basic y Stock)
_ALFABETO = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # sin 0/O, 1/l/I
_SLUG = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,38}[a-z0-9])?$")
_RESERVADOS = {"admin", "negocios", "registro", "sava", "api", "static", "app", "demo"}
USUARIO_ADMIN = "administrador"  # «admin» está reservado para el modo de clave única


class NegocioError(ValueError):
    """Dato inválido o negocio repetido (mensaje listo para mostrar)."""


@dataclass(frozen=True)
class Negocio:
    slug: str
    nombre: str

    @property
    def carpeta(self) -> str:
        """Carpeta del negocio: `catalogo.xlsx` y un archivo por mes en `operacion/`."""
        return f"{CARPETA}/{self.slug}"

    @property
    def ruta(self) -> str:
        """Libro de un solo archivo de versiones anteriores (solo se lee, para no perder datos)."""
        return f"{CARPETA}/{self.slug}.xlsx"


def slugify(texto: str) -> str:
    """«Estanco Doña Ana» -> «estanco-dona-ana»."""
    tabla = str.maketrans("áéíóúüñÁÉÍÓÚÜÑ", "aeiouunAEIOUUN")
    limpio = re.sub(r"[^a-z0-9]+", "-", texto.translate(tabla).lower()).strip("-")
    return limpio[:40].strip("-")


def validar_slug(slug: str) -> str:
    slug = slug.strip().lower()
    if not _SLUG.match(slug):
        raise NegocioError("El enlace debe tener 1 a 40 letras minúsculas, números o guiones (sin espacios).")
    if slug in _RESERVADOS:
        raise NegocioError(f"«{slug}» está reservado. Elija otro nombre para el enlace.")
    return slug


def generar_clave() -> str:
    return "".join(secrets.choice(_ALFABETO) for _ in range(10))


class Directorio:
    """Registro de negocios sobre un `Backend` de bytes (el mismo que guarda los libros de Excel)."""

    def __init__(self, backend: Backend) -> None:
        self._backend = backend
        self._negocios: dict[str, Negocio] = {}
        self._sha: str | None = None
        self.recargar()

    def recargar(self) -> None:
        data, self._sha = self._backend.load()
        crudo = json.loads(data.decode("utf-8")) if data else {}
        self._negocios = {n["slug"]: Negocio(**n) for n in crudo.get("negocios", [])}

    def _guardar(self, mensaje: str) -> None:
        cuerpo = {"version": 1, "negocios": [asdict(n) for n in self._negocios.values()]}
        data = json.dumps(cuerpo, ensure_ascii=False, indent=2).encode("utf-8")
        self._sha = self._backend.save(data, self._sha, mensaje)

    def obtener(self, slug: str) -> Negocio | None:
        slug = (slug or "").strip().lower()
        if slug not in self._negocios:
            self.recargar()  # otro proceso pudo crearlo
        return self._negocios.get(slug)

    def listar(self) -> list[Negocio]:
        return sorted(self._negocios.values(), key=lambda n: n.nombre.lower())

    def preparar(self, nombre: str, slug: str) -> Negocio:
        """Valida nombre y enlace y comprueba que no existan; todavía no registra nada."""
        nombre = " ".join(nombre.split())
        if not nombre or len(nombre) > 60:
            raise NegocioError("Escriba el nombre del negocio (máximo 60 caracteres).")
        slug = validar_slug(slug or slugify(nombre))
        self.recargar()
        if slug in self._negocios:
            raise NegocioError(f"Ya existe un negocio con el enlace «{slug}».")
        return Negocio(slug, nombre)

    def registrar(self, negocio: Negocio) -> None:
        """Agrega el negocio al registro (reintenta si otra persona lo cambió a la vez)."""
        for _ in range(3):
            if negocio.slug in self._negocios:
                raise NegocioError(f"Ya existe un negocio con el enlace «{negocio.slug}».")
            self._negocios[negocio.slug] = negocio
            try:
                self._guardar(f"Crea negocio {negocio.slug}")
                return
            except ConflictoError:
                self.recargar()
        raise NegocioError("Otra persona cambió el registro al mismo tiempo. Intente de nuevo.")


@dataclass(frozen=True)
class Alta:
    negocio: Negocio
    usuario: str
    clave: str  # en texto solo aquí: en la base del negocio queda la huella


def alta(
    directorio: Directorio,
    abrir_base: Callable[[Negocio], Store],
    nombre: str,
    slug: str = "",
    *,
    clave: str | None = None,
    rol: str,
    iteraciones: int = auth.ITERACIONES,
) -> Alta:
    """Crea un negocio nuevo: su base con nombre y administrador, y al final su fila en el registro.

    El registro va al último para que un fallo a medias no deje un negocio que no abre. Solo el perfil
    maestro de SAVA puede hacerlo. `abrir_base` devuelve el `Store` del negocio (en pruebas, uno en memoria).
    """
    requerir(rol, GESTIONAR_NEGOCIOS)
    negocio = directorio.preparar(nombre, slug)
    clave = clave or generar_clave()
    base = abrir_base(negocio)
    config.guardar(base, {"negocio.nombre": negocio.nombre}, rol=rol)
    usuarios.crear_usuario(
        base, USUARIO_ADMIN, "Administrador", ADMIN, clave, clave, rol=rol, creado_por="sava", iteraciones=iteraciones
    )
    base.esperar_guardado()
    directorio.registrar(negocio)
    return Alta(negocio, USUARIO_ADMIN, clave)
