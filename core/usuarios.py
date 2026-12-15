"""Usuarios que el administrador crea desde el programa (hoja `usuarios` de la base).

Cada trabajador entra con su usuario y su clave. La clave se guarda solo como huella
PBKDF2-SHA256 (`core.auth.hash_clave`). El administrador crea, cambia la clave, cambia el
perfil, edita el nombre y los datos de contacto, y desactiva; nunca borra, para que la bitácora
siga diciendo quién hizo cada cosa. El usuario para entrar no cambia por la misma razón.
Se crean aquí todos los perfiles: maestro (SAVA), administrador y vendedor.

También hay ayudas puras para la pantalla: sugerir el usuario a partir del nombre, medir qué tan
segura es una clave, resumir y filtrar la lista, y la actividad de cada persona en la bitácora.
"""
from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass, fields
from datetime import datetime

import pandas as pd

from core import auth, schema
from core.permisos import ADMIN, GESTIONAR_USUARIOS, MAESTRO, ROLES_DEL_PROGRAMA, VENDEDOR, nombre_rol, requerir
from core.storage import Store
from core.textos import limpiar
from core.timeutil import local_date, now_utc, parse_iso_utc, to_iso_utc

_PATRON = re.compile(r"^[a-z0-9][a-z0-9._-]{2,29}$")


class UsuarioError(ValueError):
    """Dato inválido al crear o cambiar un usuario."""


_CORREO = re.compile(r"^[a-z0-9._%+-]+@[a-z0-9-]+(\.[a-z0-9-]+)*\.[a-z]{2,}$")
# Nombre de cada dato en pantalla (para avisar qué cambió).
ETIQUETAS = {"nombre": "nombre", "telefono": "teléfono", "documento": "documento", "correo": "correo",
             "cargo": "cargo", "nota": "nota"}


@dataclass(frozen=True)
class Datos:
    """Nombre y datos de contacto de una persona. Solo el nombre es obligatorio."""

    nombre: str
    telefono: str = ""
    documento: str = ""
    correo: str = ""
    cargo: str = ""
    nota: str = ""

    def validados(self) -> Datos:
        """Copia limpia y validada; lanza `UsuarioError` con un mensaje para la persona."""
        nombre = limpiar(self.nombre, 60)
        if not nombre:
            raise UsuarioError("Escriba el nombre de la persona.")
        return Datos(
            nombre=nombre,
            telefono=_telefono(self.telefono),
            documento=_documento(self.documento),
            correo=_correo(self.correo),
            cargo=limpiar(self.cargo, 40),
            nota=limpiar(self.nota, 200),
        )

    @classmethod
    def de_fila(cls, fila) -> Datos:
        return cls(**{f.name: str(fila.get(f.name, "") or "") for f in fields(cls)})


def _telefono(texto: str) -> str:
    """Celular o fijo: solo dígitos (con + delante si es internacional). «300 123 4567» → «3001234567»."""
    t = (texto or "").strip()
    if not t:
        return ""
    mas = t.startswith("+")
    digitos = re.sub(r"[\s().-]", "", t.removeprefix("+"))
    if not digitos.isdigit() or not 7 <= len(digitos) <= 15:
        raise UsuarioError("Teléfono inválido: escriba solo números, por ejemplo 300 123 4567.")
    return ("+" if mas else "") + digitos


def _documento(texto: str) -> str:
    """Cédula u otro documento: sin puntos ni espacios. «1.115.123.456» → «1115123456»."""
    d = re.sub(r"[\s.,-]", "", (texto or "").strip()).upper()
    if not d:
        return ""
    if not d.isalnum() or not 4 <= len(d) <= 15:
        raise UsuarioError("Documento inválido: escriba el número sin puntos, por ejemplo 1115123456.")
    return d


def _correo(texto: str) -> str:
    c = (texto or "").strip().lower()
    if not c:
        return ""
    if len(c) > 80 or not _CORREO.match(c):
        raise UsuarioError("Correo inválido: revise que sea como nombre@gmail.com.")
    return c


def lista(store: Store) -> pd.DataFrame:
    return store.tabla(schema.USUARIOS)


def _validar_clave(clave: str, repetida: str) -> None:
    if clave != repetida:
        raise UsuarioError("Las dos claves no coinciden.")
    if len(clave) < auth.LARGO_MINIMO_CLAVE:
        raise UsuarioError(f"La clave debe tener al menos {auth.LARGO_MINIMO_CLAVE} caracteres.")


def _validar_perfil(perfil: str) -> str:
    perfil = (perfil or "").strip().lower()
    if perfil not in ROLES_DEL_PROGRAMA:
        raise UsuarioError(f"Perfil no permitido: {nombre_rol(perfil)}. Use Maestro SAVA, Administrador o Vendedor.")
    return perfil


def _fila(df: pd.DataFrame, usuario: str) -> int:
    idx = df.index[df["usuario"] == usuario]
    if len(idx) == 0:
        raise UsuarioError(f"El usuario «{usuario}» no existe en el programa.")
    return int(idx[0])


def crear_usuario(
    store: Store,
    usuario: str,
    nombre: str,
    perfil: str,
    clave: str,
    repetida: str,
    *,
    rol: str,
    creado_por: str,
    reservados: Iterable[str] = (),
    ahora: datetime | None = None,
    iteraciones: int = auth.ITERACIONES,
    telefono: str = "",
    documento: str = "",
    correo: str = "",
    cargo: str = "",
    nota: str = "",
) -> str:
    """Crea un trabajador. `reservados`: usuarios de los secrets, que no se pueden repetir."""
    requerir(rol, GESTIONAR_USUARIOS)
    usuario = auth.normalizar_usuario(usuario)
    if not _PATRON.match(usuario):
        raise UsuarioError("Usuario inválido: de 3 a 30 letras minúsculas, números, punto, guion o guion bajo, "
                           "sin espacios ni tildes (ej. ana.gomez).")
    datos = Datos(nombre, telefono, documento, correo, cargo, nota).validados()
    nombre = datos.nombre
    perfil = _validar_perfil(perfil)
    _validar_clave(clave, repetida)
    if usuario in {auth.normalizar_usuario(r) for r in reservados} or usuario == auth.USUARIO_UNICO:
        raise UsuarioError(f"El usuario «{usuario}» ya está reservado. Elija otro.")
    huella = auth.hash_clave(clave, iteraciones=iteraciones)
    sello = to_iso_utc(ahora or now_utc())
    with store.transaction(f"Usuario nuevo {usuario} ({nombre_rol(perfil)})") as tx:
        df = tx.tabla(schema.USUARIOS)
        if (df["usuario"] == usuario).any():
            raise UsuarioError(f"El usuario «{usuario}» ya existe. Si está desactivado, actívelo.")
        tx.agregar(schema.USUARIOS, [{
            "usuario": usuario, "nombre": nombre, "rol": perfil, "clave": huella, "activo": 1,
            "creado_por": auth.normalizar_usuario(creado_por), "creado_utc": sello, "actualizado_utc": sello,
            "telefono": datos.telefono, "documento": datos.documento, "correo": datos.correo,
            "cargo": datos.cargo, "nota": datos.nota,
        }])
    return usuario


def cambiar_clave(
    store: Store, usuario: str, clave: str, repetida: str, *, rol: str,
    ahora: datetime | None = None, iteraciones: int = auth.ITERACIONES,
) -> None:
    requerir(rol, GESTIONAR_USUARIOS)
    _validar_clave(clave, repetida)
    huella = auth.hash_clave(clave, iteraciones=iteraciones)
    with store.transaction(f"Clave nueva para {usuario}") as tx:
        df = tx.tabla(schema.USUARIOS)
        i = _fila(df, usuario)
        df.at[i, "clave"] = huella
        df.at[i, "actualizado_utc"] = to_iso_utc(ahora or now_utc())
        tx.reemplazar(schema.USUARIOS, df)


def cambiar_perfil(store: Store, usuario: str, perfil: str, *, rol: str, actor: str,
                   ahora: datetime | None = None) -> None:
    requerir(rol, GESTIONAR_USUARIOS)
    perfil = _validar_perfil(perfil)
    if auth.normalizar_usuario(actor) == usuario:
        raise UsuarioError("No puede cambiar su propio perfil.")
    with store.transaction(f"Perfil de {usuario}: {nombre_rol(perfil)}") as tx:
        df = tx.tabla(schema.USUARIOS)
        i = _fila(df, usuario)
        df.at[i, "rol"] = perfil
        df.at[i, "actualizado_utc"] = to_iso_utc(ahora or now_utc())
        tx.reemplazar(schema.USUARIOS, df)


def activar(store: Store, usuario: str, activo: bool, *, rol: str, actor: str,
            ahora: datetime | None = None) -> None:
    """Desactivar quita el acceso de inmediato (la sesión abierta se cierra). No se borra nada."""
    requerir(rol, GESTIONAR_USUARIOS)
    if not activo and auth.normalizar_usuario(actor) == usuario:
        raise UsuarioError("No puede desactivar su propio usuario.")
    with store.transaction(f"{'Activar' if activo else 'Desactivar'} usuario {usuario}") as tx:
        df = tx.tabla(schema.USUARIOS)
        i = _fila(df, usuario)
        df.at[i, "activo"] = 1 if activo else 0
        df.at[i, "actualizado_utc"] = to_iso_utc(ahora or now_utc())
        tx.reemplazar(schema.USUARIOS, df)


def editar_datos(store: Store, usuario: str, datos: Datos, *, rol: str,
                 ahora: datetime | None = None) -> list[str]:
    """Cambia el nombre y los datos de contacto. Devuelve qué cambió (vacío = nada que guardar).

    Cada persona puede tener sus datos al día; el usuario para entrar y la clave no se tocan aquí.
    """
    requerir(rol, GESTIONAR_USUARIOS)
    nuevos = datos.validados()
    df = store.tabla(schema.USUARIOS)
    antes = Datos.de_fila(df.loc[_fila(df, usuario)])
    cambios = [f.name for f in fields(Datos) if getattr(antes, f.name) != getattr(nuevos, f.name)]
    if not cambios:
        return []
    detalle = ", ".join(ETIQUETAS[c] for c in cambios)
    with store.transaction(f"Datos de {usuario}: {detalle}") as tx:
        df = tx.tabla(schema.USUARIOS)
        i = _fila(df, usuario)
        for c in cambios:
            df.at[i, c] = getattr(nuevos, c)
        df.at[i, "actualizado_utc"] = to_iso_utc(ahora or now_utc())
        tx.reemplazar(schema.USUARIOS, df)
    return cambios


# --------------------------------------------------------------------- ayudas para la pantalla
def sugerir_usuario(nombre: str, ocupados: Iterable[str] = ()) -> str:
    """Usuario para entrar a partir del nombre: «Ana María Gómez» → «ana.gomez» (o «ana.gomez2» si ya existe)."""
    sin_tildes = unicodedata.normalize("NFKD", nombre or "").encode("ascii", "ignore").decode("ascii")
    partes = [p for p in re.sub(r"[^a-z0-9 ]", " ", sin_tildes.lower()).split() if p]
    if not partes:
        return ""
    base = partes[0] if len(partes) == 1 else f"{partes[0]}.{partes[-1] if len(partes) < 4 else partes[-2]}"
    base = base[:27]
    if len(base) < 3:
        base = (base + "usr")[:3]
    ocupados = {auth.normalizar_usuario(o) for o in ocupados} | {auth.USUARIO_UNICO}
    candidato, n = base, 2
    while candidato in ocupados:
        candidato, n = f"{base}{n}", n + 1
    return candidato


_COMUNES = {"12345678", "123456789", "1234567890", "password", "contraseña", "qwerty123", "estanco123",
            "laquinta", "00000000", "11111111", "abcd1234"}


@dataclass(frozen=True)
class Fuerza:
    puntos: int  # 0 a 4
    texto: str
    tono: str  # tono de etiqueta: peligro, aviso, info u ok
    consejo: str = ""


def fuerza_clave(clave: str) -> Fuerza:
    """Qué tan difícil de adivinar es una clave (solo para orientar; la regla dura es el largo mínimo)."""
    if not clave:
        return Fuerza(0, "Sin clave", "neutro", f"Mínimo {auth.LARGO_MINIMO_CLAVE} caracteres.")
    if len(clave) < auth.LARGO_MINIMO_CLAVE:
        faltan = auth.LARGO_MINIMO_CLAVE - len(clave)
        return Fuerza(0, "Muy corta", "peligro", f"Le faltan {faltan} caracteres.")
    if clave.lower() in _COMUNES or len(set(clave)) <= 2:
        return Fuerza(1, "Muy fácil", "peligro", "Es de las primeras que alguien probaría.")
    tipos = sum([any(c.islower() for c in clave), any(c.isupper() for c in clave),
                 any(c.isdigit() for c in clave), any(not c.isalnum() for c in clave)])
    puntos = 1 + (tipos >= 2) + (tipos >= 3 or len(clave) >= 14) + (len(clave) >= 12 and tipos >= 2)
    puntos = min(puntos, 4)
    if puntos <= 1:
        return Fuerza(1, "Débil", "aviso", "Mezcle letras con números o use una frase más larga.")
    if puntos == 2:
        return Fuerza(2, "Aceptable", "info", "Más larga (12 o más) la hace más segura.")
    if puntos == 3:
        return Fuerza(3, "Buena", "ok")
    return Fuerza(4, "Muy segura", "ok")


def resumen(df: pd.DataFrame) -> dict[str, int]:
    """Cuántos usuarios hay, por estado y por perfil (los perfiles cuentan solo los activos)."""
    if df.empty:
        return {"activos": 0, "desactivados": 0, MAESTRO: 0, ADMIN: 0, VENDEDOR: 0}
    activo = df["activo"].astype(int).eq(1)
    r = {"activos": int(activo.sum()), "desactivados": int((~activo).sum())}
    for perfil in (MAESTRO, ADMIN, VENDEDOR):
        r[perfil] = int((activo & df["rol"].eq(perfil)).sum())
    return r


def _sin_tildes(texto: str) -> str:
    return unicodedata.normalize("NFKD", texto or "").encode("ascii", "ignore").decode("ascii").lower()


def filtrar(df: pd.DataFrame, texto: str = "", perfiles: Iterable[str] = (), estado: str = "todos") -> pd.DataFrame:
    """Busca por nombre, usuario, teléfono, documento, correo o cargo (sin importar tildes ni mayúsculas).

    `estado`: «activos», «desactivados» o «todos». Activos primero; luego por nombre.
    """
    out = df
    if estado == "activos":
        out = out[out["activo"].astype(int).eq(1)]
    elif estado == "desactivados":
        out = out[out["activo"].astype(int).eq(0)]
    perfiles = list(perfiles)
    if perfiles:
        out = out[out["rol"].isin(perfiles)]
    palabras = _sin_tildes(texto).split()
    if palabras:
        columnas = [c for c in ("nombre", "usuario", "telefono", "documento", "correo", "cargo") if c in out.columns]
        pajar = out[columnas].astype(str).agg(" ".join, axis=1).map(_sin_tildes)
        out = out[pajar.map(lambda h: all(p in h for p in palabras))]
    if out.empty:
        return out
    orden = out.assign(_a=-out["activo"].astype(int), _n=out["nombre"].map(_sin_tildes))
    return orden.sort_values(["_a", "_n", "usuario"]).drop(columns=["_a", "_n"])


@dataclass(frozen=True)
class Actividad:
    cambios: int
    ultima_fecha: str = ""  # «2026-12-15» (fecha de Bogotá)
    ultima_hora: str = ""
    ultima_accion: str = ""


def actividad(bitacora: pd.DataFrame, usuario: str) -> Actividad:
    """Cuántos cambios ha guardado la persona y cuál fue el último (según la bitácora)."""
    if bitacora.empty:
        return Actividad(0)
    suyas = bitacora[bitacora["usuario"] == usuario]
    if suyas.empty:
        return Actividad(0)
    ultima = suyas.sort_values("id").iloc[-1]
    return Actividad(len(suyas), str(ultima["fecha_local"]), str(ultima["hora_local"]), str(ultima["accion"]))


def iniciales(nombre: str) -> str:
    """«Ana María Gómez» → «AG»; «sava» → «S»."""
    partes = [p for p in (nombre or "").replace("'", "").split() if p[:1].isalnum()]
    if not partes:
        return "?"
    letras = partes[0][0] + (partes[-1][0] if len(partes) > 1 else "")
    return letras.upper()


def fecha_local(iso: object) -> str:
    """«2026-12-16T02:00:00+00:00» → «2026-12-15» (día de Bogotá). Vacío si no es una fecha."""
    try:
        return local_date(parse_iso_utc(str(iso or ""))).isoformat()
    except (TypeError, ValueError):
        return ""
