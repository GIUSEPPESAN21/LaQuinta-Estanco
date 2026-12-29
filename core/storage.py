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
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import pandas as pd
import requests

from core import auditoria, schema
from core.timeutil import now_utc, to_iso_utc

GITHUB_API = "https://api.github.com"
# (conectar, leer): si GitHub no contesta rápido se reintenta en vez de dejar la pantalla esperando.
_TIMEOUT = (6, 20)
# Fallas pasajeras de la red o de GitHub: se reintenta con espera creciente antes de rendirse.
_REINTENTOS = 3
_ESPERA_BASE = 0.6
_ESTADOS_PASAJEROS = frozenset({429, 500, 502, 503, 504})


def sha_de_git(data: bytes) -> str:
    """Huella que GitHub le da a un archivo (blob de git): sirve para saber si la nube ya tiene estos bytes."""
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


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
        dormir=time.sleep,
    ) -> None:
        if not repo or "/" not in repo:
            raise ValueError("GITHUB_REPO debe tener la forma 'usuario/repositorio'.")
        if not token:
            raise ValueError("Falta GITHUB_TOKEN en los secrets.")
        self.repo = repo
        self.path = path
        self.branch = branch
        self._http = session or requests.Session()
        self._dormir = dormir
        self._headers = {
            "Authorization": f"Bearer {token}",
            "X-GitHub-Api-Version": "2022-11-28",
        }

    def _url(self) -> str:
        return f"{GITHUB_API}/repos/{self.repo}/contents/{self.path}"

    def _pedir(self, metodo: str, url: str | None = None, **kwargs) -> requests.Response:
        """Llamada a GitHub con reintentos ante fallas pasajeras (red caída, 429, 5xx).

        Lo que no es pasajero (404, 401, 409...) vuelve de una vez para que quien llama decida.
        """
        ultimo: Exception | None = None
        for intento in range(_REINTENTOS):
            if intento:
                self._dormir(_ESPERA_BASE * (2 ** (intento - 1)))
            try:
                r = getattr(self._http, metodo.lower())(url or self._url(), timeout=_TIMEOUT, **kwargs)
            except requests.RequestException as exc:
                ultimo = exc
                continue
            if r.status_code in _ESTADOS_PASAJEROS:
                ultimo = BaseNoDisponibleError(f"GitHub respondió {r.status_code}")
                continue
            return r
        raise BaseNoDisponibleError(f"Sin conexión con GitHub: {ultimo}") from ultimo

    def _exigir_repo_visible(self) -> None:
        """GitHub también responde 404 cuando el token ya no ve el repositorio: eso no es una base nueva."""
        r = self._pedir("GET", url=f"{GITHUB_API}/repos/{self.repo}",
                        headers={**self._headers, "Accept": "application/vnd.github+json"})
        if r.status_code != 200:
            raise BaseNoDisponibleError(
                f"El token no ve el repositorio de datos (GitHub respondió {r.status_code}). "
                "Revisa GITHUB_TOKEN y GITHUB_REPO en los secrets."
            )

    def sha_remoto(self) -> str | None:
        """Huella del archivo que hay hoy en la nube (None si no existe)."""
        r = self._pedir("GET", params={"ref": self.branch},
                        headers={**self._headers, "Accept": "application/vnd.github.object+json"})
        if r.status_code == 404:
            self._exigir_repo_visible()
            return None
        if r.status_code != 200:
            raise BaseNoDisponibleError(f"GitHub respondió {r.status_code} al revisar la base.")
        return r.json().get("sha")

    def load(self) -> tuple[bytes | None, str | None]:
        r = self._pedir(
            "GET",
            params={"ref": self.branch},
            headers={**self._headers, "Accept": "application/vnd.github.object+json"},
        )
        if r.status_code == 404:
            self._exigir_repo_visible()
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
        raw = self._pedir(
            "GET",
            params={"ref": self.branch},
            headers={**self._headers, "Accept": "application/vnd.github.raw+json"},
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
        r = self._pedir("PUT", json=body, headers={**self._headers, "Accept": "application/vnd.github+json"})
        if r.status_code in (409, 422):
            # Puede que un intento anterior SÍ haya guardado (se cortó la respuesta, no el guardado):
            # si la nube ya tiene exactamente estos bytes, no hay conflicto y nada se perdió.
            propio = sha_de_git(data)
            try:
                remoto = self.sha_remoto()
            except BaseNoDisponibleError:
                remoto = None
            if remoto == propio:
                return propio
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
    """Copias de trabajo de las tablas dentro de una transacción.

    Solo se copia la tabla que se pide y solo se vuelve a normalizar lo que cambió: una venta
    no recorre las 600 filas de productos ni la bitácora completa al confirmar.
    """

    def __init__(self, tablas: dict[str, pd.DataFrame]) -> None:
        self._base = tablas
        self._copias: dict[str, pd.DataFrame] = {}  # pedidas con tabla(): pueden cambiar en sitio
        self._listas: dict[str, pd.DataFrame] = {}  # ya normalizadas (reemplazar / agregar)

    def tabla(self, nombre: str) -> pd.DataFrame:
        if nombre in self._listas:
            return self._listas[nombre]
        if nombre not in self._copias:
            self._copias[nombre] = self._base[nombre].copy()
        return self._copias[nombre]

    @property
    def tablas(self) -> dict[str, pd.DataFrame]:
        """Todas las tablas como quedarían (vista de lectura; para cambiar use reemplazar o agregar)."""
        return {n: self.tabla(n) if n in self._listas or n in self._copias else df for n, df in self._base.items()}

    def reemplazar(self, nombre: str, df: pd.DataFrame) -> None:
        self._listas[nombre] = _normalizar(nombre, df)
        self._copias.pop(nombre, None)

    def agregar(self, nombre: str, filas: list[dict]) -> None:
        if not filas:
            return
        nuevo = _normalizar(nombre, pd.DataFrame(filas, columns=schema.columnas(nombre)))
        actual = self.tabla(nombre)
        if nombre in self._copias:
            actual = _normalizar(nombre, actual) if not actual.equals(self._base[nombre]) else actual
        base = [actual] if len(actual) else []
        self._listas[nombre] = pd.concat([*base, nuevo], ignore_index=True) if base else nuevo
        self._copias.pop(nombre, None)

    def siguiente_id(self, nombre: str, columna: str = "id") -> int:
        df = self.tabla(nombre)
        return int(df[columna].max()) + 1 if len(df) else 1

    def resultado(self) -> dict[str, pd.DataFrame]:
        """Tablas finales: lo que no cambió se reutiliza tal cual (sin copiar ni normalizar)."""
        final = dict(self._base)
        final.update(self._listas)
        for n, df in self._copias.items():
            if not df.equals(self._base[n]):
                final[n] = _normalizar(n, df)  # cambió en sitio sin reemplazar: se normaliza igual
        return final


@dataclass
class EstadoSync:
    pendiente: bool
    guardando: bool
    error: str | None
    en_conflicto: bool
    ultimo_guardado_utc: str | None


class Store:
    """Tablas en memoria + guardado en el backend.

    Con `guardar_en_segundo_plano=True` (lo que usa la app con GitHub) una
    transacción confirma en memoria al instante y un hilo publica la última
    versión en la nube. Varias ventas seguidas se agrupan en un solo
    guardado. Si la nube falla, se reintenta y la app muestra el aviso; si el
    archivo cambió por fuera (conflicto), no se sobrescribe sin permiso.
    """

    def __init__(self, backend: Backend, guardar_en_segundo_plano: bool = False) -> None:
        self.backend = backend
        self.segundo_plano = guardar_en_segundo_plano
        self._lock = threading.RLock()
        self._tablas: dict[str, pd.DataFrame] | None = None
        self._sha: str | None = None
        self.version = 0
        self._version_guardada = 0
        self._mensajes: list[str] = []
        self._memo: dict[str, tuple[int, object]] = {}
        self._evento = threading.Event()
        self._hilo: threading.Thread | None = None
        self._guardando = False
        self._error: str | None = None
        self._conflicto = False
        self._ultimo_guardado: str | None = None

    # ------------------------------------------------------------- lectura
    def cargar(self) -> None:
        with self._lock:
            data, sha = self.backend.load()
            self._tablas = leer_libro(data)
            self._sha = sha
            self.version += 1
            self._version_guardada = self.version
            self._conflicto = False
            self._error = None

    def _asegurar(self) -> dict[str, pd.DataFrame]:
        if self._tablas is None:
            self.cargar()
        assert self._tablas is not None
        return self._tablas

    def tabla(self, nombre: str) -> pd.DataFrame:
        """Tabla de solo lectura (no modificar en sitio; para cambiar datos use `transaction`)."""
        with self._lock:
            return self._asegurar()[nombre]

    def memo(self, clave: str, calcular):
        """Resultado calculado una sola vez por versión de la base (las pantallas no recalculan)."""
        with self._lock:
            guardado = self._memo.get(clave)
            if guardado and guardado[0] == self.version:
                return guardado[1]
            version = self.version
        valor = calcular()
        with self._lock:
            self._memo[clave] = (version, valor)
        return valor

    @property
    def sha(self) -> str | None:
        return self._sha

    # ------------------------------------------------------------ escritura
    @contextmanager
    def transaction(self, mensaje: str) -> Iterator[Transaccion]:
        with self._lock:
            if self._conflicto:
                raise ConflictoError("La base cambió fuera del programa. Resuélvalo en Ajustes antes de seguir.")
            tx = Transaccion(self._asegurar())
            yield tx
            auditoria.anotar(tx, mensaje)
            nuevas = tx.resultado()
            if self.segundo_plano:
                self._tablas = nuevas
                self.version += 1
                self._mensajes.append(mensaje)
                self._despertar()
                return
            data = escribir_libro(nuevas)
            try:
                nuevo_sha = self.backend.save(data, self._sha, mensaje)
            except ConflictoError:
                self.cargar()
                raise
            self._tablas = nuevas
            self._sha = nuevo_sha
            self.version += 1
            self._version_guardada = self.version

    def _despertar(self) -> None:
        if self._hilo is None or not self._hilo.is_alive():
            self._hilo = threading.Thread(target=self._trabajar, name="guardado-nube", daemon=True)
            self._hilo.start()
        self._evento.set()

    def _trabajar(self) -> None:
        espera = 0.0
        while True:
            self._evento.wait(timeout=espera or None)
            self._evento.clear()
            with self._lock:
                if self._version_guardada >= self.version or self._conflicto:
                    if self._version_guardada >= self.version:
                        espera = 0.0
                    continue
                version = self.version
                tablas = dict(self._tablas or {})
                sha = self._sha
                mensajes = self._mensajes
                self._mensajes = []
                self._guardando = True
            resumen = mensajes[0] if len(mensajes) == 1 else f"{len(mensajes)} cambios: " + "; ".join(mensajes[:5])
            try:
                data = escribir_libro(tablas)
                nuevo_sha = self.backend.save(data, sha, resumen[:200])
            except ConflictoError:
                with self._lock:
                    self._conflicto = True
                    self._guardando = False
                    self._mensajes = mensajes + self._mensajes
                    self._error = "La base en la nube cambió fuera del programa."
                continue
            except Exception as exc:  # noqa: BLE001 - red caída, GitHub caído: se reintenta
                with self._lock:
                    self._guardando = False
                    self._mensajes = mensajes + self._mensajes
                    self._error = f"No se pudo guardar en la nube; se reintenta solo. Detalle: {exc}"
                espera = min(max(espera * 2, 2.0), 60.0)
                continue
            with self._lock:
                self._sha = nuevo_sha
                self._version_guardada = max(self._version_guardada, version)
                self._guardando = False
                self._error = None
                self._ultimo_guardado = to_iso_utc(now_utc())
                espera = 0.0
                if self._version_guardada < self.version:
                    self._evento.set()

    def esperar_guardado(self, timeout: float = 30.0) -> bool:
        """Espera a que la nube tenga la última versión. True si quedó guardado."""
        limite = time.monotonic() + timeout
        while time.monotonic() < limite:
            with self._lock:
                if self._version_guardada >= self.version:
                    return True
                if self._conflicto:
                    return False
            time.sleep(0.02)
        return False

    def estado_sync(self) -> EstadoSync:
        with self._lock:
            return EstadoSync(
                pendiente=self._version_guardada < self.version,
                guardando=self._guardando,
                error=self._error,
                en_conflicto=self._conflicto,
                ultimo_guardado_utc=self._ultimo_guardado,
            )

    def forzar_mi_version(self) -> None:
        """Tras un conflicto: publica la versión de esta app encima de la de la nube."""
        _, sha_remoto = self.backend.load()
        with self._lock:
            self._sha = sha_remoto
            self._conflicto = False
            self._error = None
            if self.segundo_plano:
                self._despertar()
                return
            data = escribir_libro(self._asegurar())
            self._sha = self.backend.save(data, sha_remoto, "Publica la versión de la app tras un conflicto")
            self._version_guardada = self.version

    def exportar(self) -> bytes:
        with self._lock:
            tablas = dict(self._asegurar())
        return escribir_libro(tablas)
