"""Conexión con la base y utilidades compartidas por las pantallas (solo interfaz)."""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field

import streamlit as st

from core import config as cfg_mod
from core import demo, schema
from core.inventario import pedido_sugerido, stock_por_sku, tabla_inventario
from core.money import format_cop
from core.permisos import CONFIGURAR_NEGOCIO, VENDEDOR, puede
from core.storage import BaseNoDisponibleError, ConflictoError, GitHubBackend, MemoryBackend, Store
from core.timeutil import local_date, now_utc


@dataclass
class Ctx:
    store: Store
    cfg: dict[str, str]
    en_la_nube: bool
    # Perfil de quien inició sesión. Por defecto el de menos permisos; app.py lo fija tras el acceso.
    rol: str = VENDEDOR
    usuario: str = ""
    # Usuarios de los secrets: no se pueden repetir al crear usuarios desde el programa.
    reservados: frozenset[str] = frozenset()
    # Páginas del menú (clave → st.Page) para que una pantalla lleve a otra con un botón.
    paginas: dict = field(default_factory=dict)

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


def secreto_tabla(nombre: str) -> Mapping | None:
    """Tabla de los secrets (p. ej. `USUARIOS`) como diccionario, o None si no está."""
    try:
        valor = st.secrets.get(nombre)
    except (FileNotFoundError, KeyError, st.errors.StreamlitSecretNotFoundError):
        return None
    if not isinstance(valor, Mapping):
        return None
    return {k: dict(v) if isinstance(v, Mapping) else v for k, v in valor.items()}


def hay_nube() -> bool:
    return bool(_secreto("GITHUB_TOKEN") and _secreto("GITHUB_REPO"))


@st.cache_resource(show_spinner="Abriendo la base de datos…")
def _store(repo: str, rama: str, ruta: str) -> Store:
    if repo:
        backend = GitHubBackend(repo, _secreto("GITHUB_TOKEN"), path=ruta, branch=rama)
        # Las ventas se confirman al instante y la nube se actualiza en segundo plano.
        s = Store(backend, guardar_en_segundo_plano=True)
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
    return ctx.store.memo("activos", lambda: ctx.store.tabla(schema.PRODUCTOS).query("activo == 1"))


def stock(ctx: Ctx) -> dict[str, int]:
    return ctx.store.memo("stock", lambda: stock_por_sku(ctx.store.tabla(schema.MOVIMIENTOS)))


def inventario(ctx: Ctx):
    return ctx.store.memo(
        "inventario",
        lambda: tabla_inventario(ctx.store.tabla(schema.PRODUCTOS), ctx.store.tabla(schema.MOVIMIENTOS)),
    )


def pedido(ctx: Ctx):
    hoy = local_date(now_utc()).isoformat()
    return ctx.store.memo(
        f"pedido_{hoy}",
        lambda: pedido_sugerido(ctx.store.tabla(schema.PRODUCTOS), ctx.store.tabla(schema.MOVIMIENTOS)),
    )


def estado_guardado(ctx: Ctx) -> None:
    """Indicador en la barra lateral: guardado, guardando o con problema."""
    if ctx.en_la_nube:
        _indicador(ctx.store, puede(ctx.rol, CONFIGURAR_NEGOCIO))


@st.fragment(run_every=8)
def _indicador(store: Store, es_admin: bool = True) -> None:
    e = store.estado_sync()
    if e.en_conflicto:
        donde = "Vaya a Ajustes." if es_admin else "Avise al administrador."
        st.error(f"La base cambió fuera del programa. {donde}", icon=":material/sync_problem:")
    elif e.error:
        st.warning("Sin conexión: los cambios se guardan cuando vuelva internet.", icon=":material/cloud_off:")
    elif e.pendiente:
        st.caption(":material/cloud_upload: Guardando en la nube…")
    else:
        st.caption(":material/cloud_done: Todo guardado en la nube")
