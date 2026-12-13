"""Cuadre de caja del día (corte en hora de Bogotá)."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime

import pandas as pd

from core import schema
from core.permisos import CUADRE_CAJA, requerir
from core.storage import Store
from core.textos import limpiar
from core.timeutil import now_utc, to_iso_utc


class CajaError(ValueError):
    """El cierre de caja no se puede registrar."""


@dataclass
class ResumenDia:
    fecha_local: str
    num_ventas: int
    total: int
    por_medio: dict[str, int]
    anuladas: int

    @property
    def efectivo(self) -> int:
        return self.por_medio.get("Efectivo", 0)

    @property
    def otros_medios(self) -> int:
        return self.total - self.efectivo


def resumen_dia(ventas: pd.DataFrame, dia: date) -> ResumenDia:
    f = dia.isoformat()
    del_dia = ventas[ventas["fecha_local"] == f]
    activas = del_dia[del_dia["estado"] == "activa"]
    por_medio = {m: int(activas.loc[activas["medio_pago"] == m, "total"].sum()) for m in schema.MEDIOS_PAGO}
    return ResumenDia(
        fecha_local=f,
        num_ventas=len(activas),
        total=int(activas["total"].sum()),
        por_medio=por_medio,
        anuladas=int((del_dia["estado"] == "anulada").sum()),
    )


def cerrar_caja(
    store: Store,
    dia: date,
    base_inicial: int,
    efectivo_contado: int,
    nota: str = "",
    ahora: datetime | None = None,
    *,
    rol: str,
) -> dict:
    requerir(rol, CUADRE_CAJA)
    ahora = ahora or now_utc()
    for nombre, v in {"base_inicial": base_inicial, "efectivo_contado": efectivo_contado}.items():
        if isinstance(v, bool) or not isinstance(v, int) or v < 0:
            raise CajaError(f"{nombre} debe ser un entero en pesos, cero o mayor.")
    with store.transaction(f"Cierre de caja {dia.isoformat()}") as tx:
        cierres = tx.tabla(schema.CIERRES_CAJA)
        if (cierres["fecha_local"] == dia.isoformat()).any():
            raise CajaError(f"La caja del {dia.isoformat()} ya se cerró.")
        r = resumen_dia(tx.tabla(schema.VENTAS), dia)
        esperado = base_inicial + r.efectivo
        fila = {
            "id": tx.siguiente_id(schema.CIERRES_CAJA),
            "fecha_local": r.fecha_local,
            "cerrado_utc": to_iso_utc(ahora),
            "base_inicial": base_inicial,
            "ventas_efectivo": r.efectivo,
            "efectivo_esperado": esperado,
            "efectivo_contado": efectivo_contado,
            "diferencia": efectivo_contado - esperado,
            "ventas_otros_medios": r.otros_medios,
            "num_ventas": r.num_ventas,
            "nota": limpiar(nota),
        }
        tx.agregar(schema.CIERRES_CAJA, [fila])
    return fila
