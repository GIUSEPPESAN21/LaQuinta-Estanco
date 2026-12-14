"""Usuarios que el administrador crea desde el programa (hoja `usuarios` de la base).

Cada trabajador entra con su usuario y su clave. La clave se guarda solo como huella
PBKDF2-SHA256 (`core.auth.hash_clave`). El administrador crea, cambia la clave, cambia el
perfil y desactiva; nunca borra, para que la bitácora siga diciendo quién hizo cada cosa.
Se crean aquí todos los perfiles: maestro (SAVA), administrador y vendedor.
"""
from __future__ import annotations

import re
from collections.abc import Iterable
from datetime import datetime

import pandas as pd

from core import auth, schema
from core.permisos import GESTIONAR_USUARIOS, ROLES_DEL_PROGRAMA, nombre_rol, requerir
from core.storage import Store
from core.textos import limpiar
from core.timeutil import now_utc, to_iso_utc

_PATRON = re.compile(r"^[a-z0-9][a-z0-9._-]{2,29}$")


class UsuarioError(ValueError):
    """Dato inválido al crear o cambiar un usuario."""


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
) -> str:
    """Crea un trabajador. `reservados`: usuarios de los secrets, que no se pueden repetir."""
    requerir(rol, GESTIONAR_USUARIOS)
    usuario = auth.normalizar_usuario(usuario)
    if not _PATRON.match(usuario):
        raise UsuarioError("Usuario inválido: de 3 a 30 letras minúsculas, números, punto, guion o guion bajo, "
                           "sin espacios ni tildes (ej. ana.gomez).")
    nombre = limpiar(nombre, 60)
    if not nombre:
        raise UsuarioError("Escriba el nombre de la persona.")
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
