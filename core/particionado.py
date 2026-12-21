"""Base partida por mes: el historial queda quieto y cada guardado reescribe solo lo que cambió.

El libro de un negocio vive en varios archivos del repositorio de datos:

    negocios/<slug>/catalogo.xlsx            productos, config y usuarios (cambian poco)
    negocios/<slug>/operacion/AAAA-MM.xlsx   movimientos, ventas, items, cierres, salidas, turnos, bitácora y
                                             novedades de ese mes

`Store` sigue viendo UN libro completo en memoria (reportes, stock y comparaciones con meses anteriores no
cambian). Solo cambia lo que se guarda: un guardado compara cada archivo contra lo último publicado y escribe
únicamente los que cambiaron, casi siempre el mes en curso. Así el peso de cada guardado deja de crecer con los
años y el repositorio crece en proporción al mes, no al historial.

Cada archivo se escribe con el `sha` que se leyó (bloqueo optimista): si alguien lo cambió por fuera, no se
sobrescribe. Sin Streamlit.
"""
from __future__ import annotations

import hashlib
import threading
from typing import Protocol

import pandas as pd
import requests

from core import schema
from core.storage import (
    GITHUB_API,
    BaseNoDisponibleError,
    ConflictoError,
    GitHubBackend,
    escribir_libro,
    leer_libro,
)

HOJAS_CATALOGO = (schema.PRODUCTOS, schema.CONFIG, schema.USUARIOS)
HOJAS_OPERACION = (
    schema.MOVIMIENTOS,
    schema.VENTAS,
    schema.VENTA_ITEMS,
    schema.CIERRES_CAJA,
    schema.SALIDAS_CAJA,
    schema.TURNOS,
    schema.BITACORA,
    schema.NOVEDADES,
)
SIN_FECHA = "0000-00"
_TIMEOUT = 25


class Archivos(Protocol):
    """Lo mínimo que necesita la base partida de un repositorio de datos."""

    def listar(self, carpeta: str) -> dict[str, str]:
        """ruta -> sha de cada archivo directamente dentro de la carpeta."""

    def leer(self, ruta: str) -> tuple[bytes | None, str | None]: ...

    def escribir(self, ruta: str, data: bytes, sha: str | None, mensaje: str) -> str: ...

    def borrar(self, ruta: str, sha: str, mensaje: str) -> None: ...


class ArchivosMemoria:
    """Repositorio en memoria para pruebas y modo demo. Cuenta guardados y bytes para medir."""

    def __init__(self) -> None:
        self.datos: dict[str, tuple[bytes, int]] = {}
        self.escrituras: list[tuple[str, int]] = []  # (ruta, bytes) de cada guardado o borrado
        self._lock = threading.Lock()

    def listar(self, carpeta: str) -> dict[str, str]:
        pref = carpeta.rstrip("/") + "/"
        with self._lock:
            return {r: str(v) for r, (_, v) in self.datos.items() if r.startswith(pref) and "/" not in r[len(pref):]}

    def leer(self, ruta: str) -> tuple[bytes | None, str | None]:
        with self._lock:
            if ruta not in self.datos:
                return None, None
            data, version = self.datos[ruta]
            return data, str(version)

    def escribir(self, ruta: str, data: bytes, sha: str | None, mensaje: str) -> str:
        with self._lock:
            actual = self.datos.get(ruta)
            if actual is not None and str(actual[1]) != sha:
                raise ConflictoError(f"{ruta} cambió desde la última lectura.")
            if actual is None and sha:
                raise ConflictoError(f"{ruta} ya no existe.")
            version = (actual[1] if actual else 0) + 1
            self.datos[ruta] = (data, version)
            self.escrituras.append((ruta, len(data)))
            return str(version)

    def borrar(self, ruta: str, sha: str, mensaje: str) -> None:
        with self._lock:
            actual = self.datos.get(ruta)
            if actual is None:
                return
            if str(actual[1]) != sha:
                raise ConflictoError(f"{ruta} cambió desde la última lectura.")
            del self.datos[ruta]
            self.escrituras.append((ruta, 0))


class ArchivosGitHub:
    """Archivos de un repositorio privado vía la API de contenidos (un guardado = un commit)."""

    def __init__(self, repo: str, token: str, rama: str = "main", session: requests.Session | None = None) -> None:
        self._repo, self._token, self._rama = repo, token, rama
        self._http = session or requests.Session()
        self._por_ruta: dict[str, GitHubBackend] = {}
        self._lock = threading.Lock()
        self._cabeceras = {"Authorization": f"Bearer {token}", "X-GitHub-Api-Version": "2022-11-28"}

    def _archivo(self, ruta: str) -> GitHubBackend:
        with self._lock:
            if ruta not in self._por_ruta:
                self._por_ruta[ruta] = GitHubBackend(self._repo, self._token, ruta, self._rama, self._http)
            return self._por_ruta[ruta]

    def listar(self, carpeta: str) -> dict[str, str]:
        try:
            r = self._http.get(
                f"{GITHUB_API}/repos/{self._repo}/contents/{carpeta.strip('/')}",
                params={"ref": self._rama},
                headers={**self._cabeceras, "Accept": "application/vnd.github+json"},
                timeout=_TIMEOUT,
            )
        except requests.RequestException as exc:
            raise BaseNoDisponibleError(f"Sin conexión con GitHub: {exc}") from exc
        if r.status_code == 404:
            return {}
        if r.status_code in (401, 403):
            raise BaseNoDisponibleError("GitHub rechazó el token (401/403). Revise GITHUB_TOKEN y sus permisos.")
        if r.status_code != 200:
            raise BaseNoDisponibleError(f"GitHub respondió {r.status_code} al listar {carpeta}.")
        return {e["path"]: e["sha"] for e in r.json() if e.get("type") == "file"}

    def leer(self, ruta: str) -> tuple[bytes | None, str | None]:
        return self._archivo(ruta).load()

    def escribir(self, ruta: str, data: bytes, sha: str | None, mensaje: str) -> str:
        return self._archivo(ruta).save(data, sha, mensaje)

    def borrar(self, ruta: str, sha: str, mensaje: str) -> None:
        try:
            r = self._http.delete(
                f"{GITHUB_API}/repos/{self._repo}/contents/{ruta}",
                json={"message": mensaje, "sha": sha, "branch": self._rama},
                headers={**self._cabeceras, "Accept": "application/vnd.github+json"},
                timeout=_TIMEOUT,
            )
        except requests.RequestException as exc:
            raise BaseNoDisponibleError(f"Sin conexión con GitHub: {exc}") from exc
        if r.status_code in (409, 422):
            raise ConflictoError(f"{ruta} cambió en la nube desde la última lectura.")
        if r.status_code == 404:
            return
        if r.status_code != 200:
            raise BaseNoDisponibleError(f"GitHub respondió {r.status_code} al borrar {ruta}.")


# ------------------------------------------------------------------ partición
def _mes(fecha_local: pd.Series) -> pd.Series:
    mes = fecha_local.astype(str).str[:7]
    return mes.where(mes.str.fullmatch(r"\d{4}-\d{2}"), SIN_FECHA)


def particionar(tablas: dict[str, pd.DataFrame]) -> dict[str, dict[str, pd.DataFrame]]:
    """Reparte el libro: {'catalogo': hojas, '2026-12': hojas, ...}. Los meses sin filas no aparecen."""
    ventas = tablas[schema.VENTAS]
    mes_de_venta = dict(zip(ventas["id"], _mes(ventas["fecha_local"]), strict=True))
    meses: dict[str, dict[str, pd.DataFrame]] = {}
    for hoja in HOJAS_OPERACION:
        df = tablas[hoja]
        if df.empty:
            continue
        if hoja == schema.VENTA_ITEMS:
            clave = df["venta_id"].map(mes_de_venta).fillna(SIN_FECHA)
        else:
            clave = _mes(df["fecha_local"])
        for mes, trozo in df.groupby(clave.to_numpy(), sort=True):
            meses.setdefault(str(mes), {})[hoja] = trozo.reset_index(drop=True)
    salida: dict[str, dict[str, pd.DataFrame]] = {"catalogo": {h: tablas[h] for h in HOJAS_CATALOGO}}
    for mes in sorted(meses):
        salida[mes] = meses[mes]
    return salida


def _completo(parte: dict[str, pd.DataFrame]) -> dict[str, pd.DataFrame]:
    return {h: parte.get(h, pd.DataFrame(columns=schema.columnas(h))) for h in schema.SHEET_NAMES}


def _vacia(parte: dict[str, pd.DataFrame]) -> bool:
    return all(df.empty for df in parte.values())


def huella(parte: dict[str, pd.DataFrame]) -> str:
    """Resumen del contenido (no de los bytes: el .xlsx lleva fechas y nunca sale igual dos veces)."""
    h = hashlib.sha256()
    for hoja in schema.SHEET_NAMES:
        df = parte.get(hoja)
        h.update(hoja.encode())
        if df is None or df.empty:
            continue
        h.update("|".join(map(str, df.columns)).encode())
        h.update(pd.util.hash_pandas_object(df.astype(str), index=False).to_numpy().tobytes())
    return h.hexdigest()


# -------------------------------------------------------------------- backend
class BackendParticionado:
    """`Backend` de `Store` que guarda el libro partido por mes (ver el docstring del módulo)."""

    def __init__(self, archivos: Archivos, carpeta: str, legado: str | None = None) -> None:
        self._archivos = archivos
        self.carpeta = carpeta.strip("/")
        self._legado = legado  # libro de un solo archivo de versiones anteriores, solo se lee
        self._estado: dict[str, tuple[str | None, str]] = {}  # ruta -> (sha en la nube, huella publicada)
        self._lock = threading.RLock()

    def _ruta(self, parte: str) -> str:
        return f"{self.carpeta}/catalogo.xlsx" if parte == "catalogo" else f"{self.carpeta}/operacion/{parte}.xlsx"

    def _parte(self, ruta: str) -> str:
        return "catalogo" if ruta.endswith("/catalogo.xlsx") else ruta.rsplit("/", 1)[1].removesuffix(".xlsx")

    def _rutas_en_nube(self) -> dict[str, str]:
        rutas = dict(self._archivos.listar(f"{self.carpeta}/operacion"))
        rutas.update({r: s for r, s in self._archivos.listar(self.carpeta).items() if r.endswith("/catalogo.xlsx")})
        return rutas

    def load(self) -> tuple[bytes | None, str | None]:
        with self._lock:
            rutas = self._rutas_en_nube()
            self._estado = {}
            if not rutas:
                return self._cargar_legado()
            tablas = {h: [] for h in schema.SHEET_NAMES}
            for ruta in sorted(rutas):
                data, sha = self._archivos.leer(ruta)
                if data is None:
                    continue
                libro = leer_libro(data)
                parte = self._recortar(libro, self._parte(ruta))
                self._estado[ruta] = (sha, huella(parte))
                for hoja, df in parte.items():
                    if not df.empty:
                        tablas[hoja].append(df)
            unidas = {
                h: pd.concat(trozos, ignore_index=True) if trozos else pd.DataFrame(columns=schema.columnas(h))
                for h, trozos in tablas.items()
            }
            return escribir_libro(unidas), self._token()

    @staticmethod
    def _recortar(libro: dict[str, pd.DataFrame], parte: str) -> dict[str, pd.DataFrame]:
        hojas = HOJAS_CATALOGO if parte == "catalogo" else HOJAS_OPERACION
        return {h: libro[h] for h in hojas}

    def _cargar_legado(self) -> tuple[bytes | None, str | None]:
        """Negocio creado con el formato anterior (un solo .xlsx): se lee y el primer guardado lo reparte."""
        if not self._legado:
            return None, None
        data, _ = self._archivos.leer(self._legado)
        return data, self._token() if data else None

    def _token(self) -> str:
        crudo = "|".join(f"{r}:{s}" for r, (s, _) in sorted(self._estado.items()))
        return "p-" + hashlib.sha1(crudo.encode()).hexdigest()[:16]

    def save(self, data: bytes, sha: str | None, mensaje: str) -> str:
        """Publica solo los archivos cuyo contenido cambió. El `sha` recibido es solo una marca: cada archivo
        lleva el suyo. Si algo falla a medias, lo ya publicado no se repite en el reintento."""
        with self._lock:
            partes = particionar(leer_libro(data))
            destino = {self._ruta(p): d for p, d in partes.items() if not _vacia(d)}
            for ruta in sorted(destino):
                parte = destino[ruta]
                nueva = huella(parte)
                sha_nube, publicada = self._estado.get(ruta, (None, ""))
                if nueva == publicada:
                    continue
                nuevo_sha = self._archivos.escribir(ruta, escribir_libro(_completo(parte)), sha_nube, mensaje)
                self._estado[ruta] = (nuevo_sha, nueva)
            for ruta in sorted(set(self._estado) - set(destino)):  # meses que quedaron sin filas
                sha_nube, _ = self._estado[ruta]
                if sha_nube:
                    self._archivos.borrar(ruta, sha_nube, mensaje)
                del self._estado[ruta]
            return self._token()

    def descripcion(self) -> str:
        return f"{self.carpeta}/ (catálogo + un archivo por mes)"
