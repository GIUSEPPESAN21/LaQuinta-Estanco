"""Conexión con la base y utilidades compartidas por las pantallas (solo interfaz)."""
from __future__ import annotations

from dataclasses import dataclass

import streamlit as st

from core import config as cfg_mod
from core import demo, schema
from core.money import format_cop
from core.storage import BaseNoDisponibleError, ConflictoError, GitHubBackend, MemoryBackend, Store


@dataclass
class Ctx:
    store: Store
    cfg: dict[str, str]
    en_la_nube: bool

    @property
    def es_demo(self) -> bool:
        return self.cfg.get("demo.activo") == "si"


def _secreto(nombre: str, defecto: str = "") -> str:
    try:
        return str(st.secrets.get(nombre, defecto) or defecto)
    except (FileNotFoundError, KeyError, st.errors.StreamlitSecretNotFoundError):
        return defecto


def secreto(nombre: str, defecto: str = "") -> str:
    return _secreto(nombre, defecto)


def hay_nube() -> bool:
    return bool(_secreto("GITHUB_TOKEN") and _secreto("GITHUB_REPO"))


@st.cache_resource(show_spinner="Abriendo la base de datos…")
def _store(repo: str, rama: str, ruta: str) -> Store:
    if repo:
        backend = GitHubBackend(repo, _secreto("GITHUB_TOKEN"), path=ruta, branch=rama)
        s = Store(backend)
        s.cargar()
        return s
    # Sin secrets: modo demo en memoria (nada se guarda al reiniciar).
    s = Store(MemoryBackend())
    demo.cargar_demo(s)
    return s


def obtener_ctx() -> Ctx:
    nube = hay_nube()
    store = _store(
        _secreto("GITHUB_REPO") if nube else "",
        _secreto("GITHUB_BRANCH", "main"),
        _secreto("GITHUB_DB_PATH", "ESTANCO_DB.xlsx"),
    )
    return Ctx(store=store, cfg=cfg_mod.leer(store), en_la_nube=nube)


def recargar_base(ctx: Ctx) -> None:
    ctx.store.cargar()


def ejecutar(accion, exito: str | None = None):
    """Corre una operación de `core/` y muestra errores amables. Devuelve el resultado o None."""
    try:
        with st.spinner("Guardando…"):
            r = accion()
    except ConflictoError:
        st.error("Otra persona guardó un cambio al mismo tiempo. Ya actualicé los datos: repita la operación.")
        return None
    except BaseNoDisponibleError as exc:
        st.error(f"No se pudo guardar en la nube. Revise la conexión a internet. Detalle: {exc}")
        return None
    except ValueError as exc:
        st.error(str(exc))
        return None
    if exito:
        st.toast(exito)
    return r


def cop(v: int) -> str:
    return format_cop(int(v))


def con_pesos(df, *columnas: str):
    """Copia para mostrar con los pesos en formato colombiano ($ 1.250.000)."""
    out = df.copy()
    for c in columnas:
        if c in out.columns:
            out[c] = out[c].map(lambda v, c=c: "—" if c == "precio_paquete" and int(v) == 0 else format_cop(int(v)))
    return out


def productos_activos(ctx: Ctx):
    p = ctx.store.tabla(schema.PRODUCTOS)
    return p[p["activo"] == 1]
