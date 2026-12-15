"""Datos del negocio y preferencias, guardados en la hoja `config`."""
from __future__ import annotations

from core import schema
from core.permisos import CONFIGURAR_NEGOCIO, requerir
from core.storage import Store
from core.textos import limpiar

DEFAULTS: dict[str, str] = {
    "negocio.nombre": "Estanco La Quinta",
    "negocio.ciudad": "Buga, Valle del Cauca",
    "negocio.direccion": "Cra. 8 # 5-07",
    "negocio.whatsapp": "",
    "negocio.nit": "",
    "recibo.mensaje": "¡Gracias por su compra! El exceso de alcohol es perjudicial para la salud.",
    "venta.verificar_edad": "si",
    "caja.base_inicial": "100000",
    # "si": el vendedor no puede vender sin abrir su turno de caja.
    "caja.turno_obligatorio": "no",
    # "si": el vendedor cuenta el efectivo sin ver cuánto debería haber (lo ve al cerrar).
    "caja.conteo_ciego": "si",
}

ETIQUETAS: dict[str, str] = {
    "negocio.nombre": "Nombre del negocio",
    "negocio.ciudad": "Ciudad",
    "negocio.direccion": "Dirección",
    "negocio.whatsapp": "WhatsApp del negocio (con 57)",
    "negocio.nit": "NIT o cédula (opcional)",
    "recibo.mensaje": "Mensaje al pie del recibo",
}


def leer(store: Store) -> dict[str, str]:
    cfg = dict(DEFAULTS)
    df = store.tabla(schema.CONFIG)
    for _, fila in df.iterrows():
        cfg[str(fila["clave"])] = str(fila["valor"])
    return cfg


def guardar(store: Store, cambios: dict[str, str], *, rol: str) -> None:
    requerir(rol, CONFIGURAR_NEGOCIO)
    with store.transaction("Actualiza datos del negocio") as tx:
        df = tx.tabla(schema.CONFIG)
        actual = {str(r["clave"]): str(r["valor"]) for _, r in df.iterrows()}
        for clave, valor in cambios.items():
            if clave not in DEFAULTS:
                raise ValueError(f"Clave de configuración desconocida: {clave}")
            actual[clave] = limpiar(valor, 300)
        tx.reemplazar(schema.CONFIG, _a_df(actual))


def _a_df(d: dict[str, str]):
    import pandas as pd

    return pd.DataFrame([{"clave": k, "valor": v} for k, v in sorted(d.items())])
