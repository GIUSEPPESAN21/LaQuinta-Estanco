"""Capa de datos: libro de Excel en un repositorio privado de GitHub.

- `GitHubBackend` lee y escribe `ESTANCO_DB.xlsx` con la API de contenidos
  de GitHub. El token vive solo en `st.secrets` (nunca en el código).
- Cada escritura va con el `sha` de la versión que se leyó. Si alguien
  guardó otra versión en el medio, GitHub responde 409/422 y la app NO
  sobrescribe: recarga y pide repetir la operación (`ConflictoError`).
- `Store.transaction()` es atómica: trabaja sobre copias de las tablas y
  solo reemplaza los datos en memoria cuando la nube confirmó el guardado.
  Si algo falla a mitad de camino, no queda nada a medias.
- `LocalBackend` (archivo en disco) y `MemoryBackend` sirven para pruebas,
  desarrollo y el modo demo sin conexión.
"""
from __future__ import annotations

import base64
import hashlib
import io
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Protocol

import pandas as pd
import requests

from core import schema

GITHUB_API = "https://api.github.com"
_TIMEOUT = 25


class ConflictoError(Exception):
    """Otra sesión guardó cambios primero; hay que repetir la operación."""


class BaseNoDisponibleError(Exception):
    """No se pudo leer ni escribir la base de datos."""


class Backend(Protocol):
    def load(self) -> tuple[bytes | None, str | None]: ...

    def save(self, data: bytes, sha: str | None, mensaje: str) -> str: ...

    def descripcion(self) -> str: ...


# ----------------------------------------------------------------- backends
class MemoryBackend:
    def __init__(self) -> None:
        self.data: bytes | None = None
        self.sha: str | None = None
        self.guardados = 0

    def load(self) -> tuple[bytes | None, str | None]:
        return self.data, self.sha

    def save(self, data: bytes, sha: str | None, mensaje: str) -> str:
        if sha != self.sha:
            raise ConflictoError("La base cambió desde la última lectura.")
        self.data = data
        self.sha = hashlib.sha1(data).hexdigest()
        self.guardados += 1
        return self.sha

    def descripcion(self) -> str:
        return "Memoria (modo demo sin conexión)"


class LocalBackend:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)

    def load(self) -> tuple[bytes | None, str | None]:
        if not self.path.exists():
            return None, None
        data = self.path.read_bytes()
        return data, hashlib.sha1(data).hexdigest()

    def save(self, data: bytes, sha: str | None, mensaje: str) -> str:
        actual, actual_sha = self.load()
        if actual_sha != sha:
            raise ConflictoError("La base cambió desde la última lectura.")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_bytes(data)
        tmp.replace(self.path)
        return hashlib.sha1(data).hexdigest()

    def descripcion(self) -> str:
        return f"Archivo local ({self.path.name})"


class GitHubBackend:
    """Libro de Excel en un repositorio privado, vía la API de contenidos."""

    def __init__(
        self,
        repo: str,
        token: str,
        path: str = "ESTANCO_DB.xlsx",
        branch: str = "main",
        session: requests.Session | None = None,
    ) -> None:
        if not repo or "/" not in repo:
            raise ValueError("GITHUB_REPO debe tener la forma 'usuario/repositorio'.")
        if not token:
            raise ValueError("Falta GITHUB_TOKEN en los secrets.")
        self.repo = repo
        self.path = path
        self.branch = branch
        self._http = session or requests.Session()
        self._headers = {
            "Authorization": f"Bearer {token}",
            "X-GitHub-Api-Version": "2022-11-28",
        }

    def _url(self) -> str:
        return f"{GITHUB_API}/repos/{self.repo}/contents/{self.path}"

    def load(self) -> tuple[bytes | None, str | None]:
        try:
            r = self._http.get(
                self._url(),
                params={"ref": self.branch},
                headers={**self._headers, "Accept": "application/vnd.github.object+json"},
                timeout=_TIMEOUT,
            )
        except requests.RequestException as exc:
            raise BaseNoDisponibleError(f"Sin conexión con GitHub: {exc}") from exc
        if r.status_code == 404:
            return None, None
        if r.status_code in (401, 403):
            raise BaseNoDisponibleError(
                "GitHub rechazó el token (401/403). Revisa GITHUB_TOKEN y sus permisos en los secrets."
            )
        if r.status_code != 200:
            raise BaseNoDisponibleError(f"GitHub respondió {r.status_code} al leer la base.")
        meta = r.json()
        sha = meta["sha"]
        contenido = meta.get("content") or ""
        if contenido and meta.get("encoding") == "base64":
            return base64.b64decode(contenido), sha
        # Archivos de más de 1 MB: la API no trae el contenido, se pide en crudo.
        raw = self._http.get(
            self._url(),
            params={"ref": self.branch},
            headers={**self._headers, "Accept": "application/vnd.github.raw+json"},
            timeout=_TIMEOUT,
        )
        if raw.status_code != 200:
            raise BaseNoDisponibleError(f"GitHub respondió {raw.status_code} al descargar la base.")
        return raw.content, sha

    def save(self, data: bytes, sha: str | None, mensaje: str) -> str:
        body = {
            "message": mensaje,
            "content": base64.b64encode(data).decode("ascii"),
            "branch": self.branch,
        }
        if sha:
            body["sha"] = sha
        try:
            r = self._http.put(
                self._url(),
                json=body,
                headers={**self._headers, "Accept": "application/vnd.github+json"},
                timeout=_TIMEOUT,
            )
        except requests.RequestException as exc:
            raise BaseNoDisponibleError(f"Sin conexión con GitHub: {exc}") from exc
        if r.status_code in (409, 422):
            raise ConflictoError("La base cambió en la nube desde la última lectura.")
        if r.status_code not in (200, 201):
            raise BaseNoDisponibleError(f"GitHub respondió {r.status_code} al guardar la base.")
        return r.json()["content"]["sha"]

    def descripcion(self) -> str:
        return f"GitHub privado ({self.repo})"


# ------------------------------------------------------------ (de)serializar
def tablas_vacias() -> dict[str, pd.DataFrame]:
    return {n: _normalizar(n, pd.DataFrame(columns=schema.columnas(n))) for n in schema.SHEET_NAMES}


def _normalizar(nombre: str, df: pd.DataFrame) -> pd.DataFrame:
    cols = schema.columnas(nombre)
    df = df.copy()
    for c in cols:
        if c not in df.columns:
            df[c] = None
    df = df[cols]
    enteras = schema.COLUMNAS_ENTERAS[nombre]
    for c in cols:
        if c in enteras:
            df[c] = pd.to_numeric(df[c], errors="coerce").fillna(0).round().astype("int64")
        else:
            df[c] = df[c].astype(object).where(df[c].notna(), "").map(str).astype(object)
    return df.reset_index(drop=True)


def leer_libro(data: bytes | None) -> dict[str, pd.DataFrame]:
    if not data:
        return tablas_vacias()
    hojas = pd.read_excel(io.BytesIO(data), sheet_name=None, dtype=object, engine="openpyxl")
    tablas = {}
    for n in schema.SHEET_NAMES:
        tablas[n] = _normalizar(n, hojas.get(n, pd.DataFrame(columns=schema.columnas(n))))
    return tablas


def escribir_libro(tablas: dict[str, pd.DataFrame]) -> bytes:
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        for n in schema.SHEET_NAMES:
            _normalizar(n, tablas[n]).to_excel(xw, sheet_name=n, index=False)
    return buf.getvalue()


# ------------------------------------------------------------------- store
class Transaccion:
    """Copias de trabajo de las tablas dentro de una transacción."""

    def __init__(self, tablas: dict[str, pd.DataFrame]) -> None:
        self.tablas = {n: df.copy() for n, df in tablas.items()}

    def tabla(self, nombre: str) -> pd.DataFrame:
        return self.tablas[nombre]

    def reemplazar(self, nombre: str, df: pd.DataFrame) -> None:
        self.tablas[nombre] = _normalizar(nombre, df)

    def agregar(self, nombre: str, filas: list[dict]) -> None:
        if not filas:
            return
        nuevo = pd.DataFrame(filas, columns=schema.columnas(nombre))
        actual = self.tablas[nombre]
        base = [actual] if len(actual) else []
        self.tablas[nombre] = _normalizar(nombre, pd.concat([*base, nuevo], ignore_index=True))

    def siguiente_id(self, nombre: str, columna: str = "id") -> int:
        df = self.tablas[nombre]
        return int(df[columna].max()) + 1 if len(df) else 1


class Store:
    def __init__(self, backend: Backend) -> None:
        self.backend = backend
        self._lock = threading.RLock()
        self._tablas: dict[str, pd.DataFrame] | None = None
        self._sha: str | None = None

    def cargar(self) -> None:
        with self._lock:
            data, sha = self.backend.load()
            self._tablas = leer_libro(data)
            self._sha = sha

    def _asegurar(self) -> dict[str, pd.DataFrame]:
        if self._tablas is None:
            self.cargar()
        assert self._tablas is not None
        return self._tablas

    def tabla(self, nombre: str) -> pd.DataFrame:
        with self._lock:
            return self._asegurar()[nombre].copy()

    @property
    def sha(self) -> str | None:
        return self._sha

    @contextmanager
    def transaction(self, mensaje: str) -> Iterator[Transaccion]:
        with self._lock:
            tx = Transaccion(self._asegurar())
            yield tx
            data = escribir_libro(tx.tablas)
            try:
                nuevo_sha = self.backend.save(data, self._sha, mensaje)
            except ConflictoError:
                self.cargar()
                raise
            self._tablas = {n: _normalizar(n, df) for n, df in tx.tablas.items()}
            self._sha = nuevo_sha

    def exportar(self) -> bytes:
        with self._lock:
            return escribir_libro(self._asegurar())
