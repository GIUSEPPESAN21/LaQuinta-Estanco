"""Cuadre de caja del día (corte en hora de Bogotá)."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime

import pandas as pd

from core import schema, turnos
from core.permisos import CUADRE_CAJA, MANEJAR_TURNO, puede, requerir
from core.storage import Store, Transaccion
from core.textos import limpiar
from core.timeutil import BOGOTA, local_date, now_utc, to_iso_utc


class CajaError(ValueError):
    """El cierre de caja no se puede registrar."""


@dataclass
class ResumenDia:
    fecha_local: str
    num_ventas: int
    total: int
    por_medio: dict[str, int]
    anuladas: int
    salidas: int = 0

    @property
    def efectivo(self) -> int:
        return self.por_medio.get("Efectivo", 0)

    @property
    def otros_medios(self) -> int:
        return self.total - self.efectivo

    def esperado(self, base_inicial: int) -> int:
        """Lo que debe haber en el cajón: base + ventas en efectivo − salidas."""
        return base_inicial + self.efectivo - self.salidas


def resumen_dia(ventas: pd.DataFrame, dia: date, salidas: pd.DataFrame | None = None) -> ResumenDia:
    f = dia.isoformat()
    total_salidas = 0 if salidas is None else int(salidas.loc[salidas["fecha_local"] == f, "valor"].sum())
    del_dia = ventas[ventas["fecha_local"] == f]
    activas = del_dia[del_dia["estado"] == "activa"]
    por_medio = {m: int(activas.loc[activas["medio_pago"] == m, "total"].sum()) for m in schema.MEDIOS_PAGO}
    return ResumenDia(
        fecha_local=f,
        num_ventas=len(activas),
        total=int(activas["total"].sum()),
        por_medio=por_medio,
        anuladas=int((del_dia["estado"] == "anulada").sum()),
        salidas=total_salidas,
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
        _exigir_abierta(tx, dia.isoformat())
        t = turnos.turno_abierto(tx.tabla(schema.TURNOS))
        if t is not None and str(t["fecha_local"]) <= dia.isoformat():
            raise CajaError(f"El turno de {t['nombre'] or t['usuario']} sigue abierto. Ciérrelo antes de "
                            "cerrar la caja del día.")
        r = resumen_dia(tx.tabla(schema.VENTAS), dia, tx.tabla(schema.SALIDAS_CAJA))
        esperado = r.esperado(base_inicial)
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
            "salidas_efectivo": r.salidas,
        }
        tx.agregar(schema.CIERRES_CAJA, [fila])
    return fila


def caja_cerrada(cierres: pd.DataFrame, fecha_local: str) -> bool:
    return bool((cierres["fecha_local"] == fecha_local).any())


def _exigir_abierta(tx: Transaccion, fecha_local: str) -> None:
    if caja_cerrada(tx.tabla(schema.CIERRES_CAJA), fecha_local):
        raise CajaError(f"La caja del {fecha_local} ya se cerró.")


# ------------------------------------------------------------- salidas
def registrar_salida(store: Store, valor: int, concepto: str, nota: str = "",
                     ahora: datetime | None = None, *, rol: str, usuario: str = "") -> dict:
    """Plata que sale del cajón (proveedor, hielo, retiro). Solo en el día de hoy y con la caja abierta.

    El administrador la anota siempre; el vendedor, solo con su turno abierto. Queda en el turno abierto.
    """
    if not puede(rol, CUADRE_CAJA):
        requerir(rol, MANEJAR_TURNO)
    ahora = ahora or now_utc()
    if isinstance(valor, bool) or not isinstance(valor, int) or valor <= 0:
        raise CajaError("El valor de la salida debe ser un entero en pesos mayor que cero.")
    if concepto not in schema.CONCEPTOS_SALIDA:
        raise CajaError(f"Concepto no válido: {concepto}")
    nota = limpiar(nota)
    if concepto == "Otro" and not nota:
        raise CajaError("Escriba en qué se gastó.")
    hoy = local_date(ahora).isoformat()
    with store.transaction(f"Salida de caja {valor}") as tx:
        _exigir_abierta(tx, hoy)
        turno_id = turnos.turno_para_salida(tx, rol, usuario)
        fila = {
            "id": tx.siguiente_id(schema.SALIDAS_CAJA),
            "fecha_utc": to_iso_utc(ahora),
            "fecha_local": hoy,
            "hora_local": ahora.astimezone(BOGOTA).strftime("%H:%M"),
            "concepto": concepto,
            "valor": valor,
            "nota": nota,
            "usuario": limpiar(usuario, 60),
            "turno_id": turno_id,
        }
        tx.agregar(schema.SALIDAS_CAJA, [fila])
    return fila


def borrar_salida(store: Store, salida_id: int, *, rol: str, usuario: str = "") -> None:
    """Corrige una salida mal escrita, mientras la caja de ese día y su turno sigan abiertos.

    El vendedor solo borra las salidas de su propio turno abierto.
    """
    admin = puede(rol, CUADRE_CAJA)
    if not admin:
        requerir(rol, MANEJAR_TURNO)
    with store.transaction(f"Borra salida {salida_id}") as tx:
        salidas = tx.tabla(schema.SALIDAS_CAJA)
        fila = salidas[salidas["id"] == salida_id]
        if fila.empty:
            raise CajaError(f"No existe la salida {salida_id}.")
        _exigir_abierta(tx, str(fila.iloc[0]["fecha_local"]))
        turno_id = int(fila.iloc[0]["turno_id"])
        turnos.exigir_turno_abierto(tx, turno_id, "esta salida")
        if not admin:
            propio = turnos.turno_de(tx.tabla(schema.TURNOS), usuario)
            if propio is None or int(propio["id"]) != turno_id:
                raise CajaError("Solo puede borrar las salidas de su propio turno abierto.")
        tx.reemplazar(schema.SALIDAS_CAJA, salidas[salidas["id"] != salida_id])
