"""Turnos de caja: cómo recibe y cómo entrega el cajón cada vendedor.

- El vendedor **abre** su turno con la base (el sencillo con que recibe el cajón).
- Cada venta y cada salida de efectivo que se hace con el turno abierto queda marcada
  con ese turno (`turno_id`) y con quien la hizo (`usuario`). Así un turno que pasa de la
  medianoche no se parte en dos días.
- Al **cerrar**, el vendedor escribe el efectivo que contó. El programa guarda la foto del
  turno: base, ventas por medio de pago, salidas, efectivo esperado, contado y diferencia.
  Un turno cerrado no cambia más: no se le pueden anular ventas ni borrar salidas.
- El administrador **revisa** cada turno cerrado y puede dejar una nota. También puede
  cerrar un turno que el vendedor dejó abierto.

Hay un solo cajón, así que solo puede haber un turno abierto a la vez.
Este módulo no importa `core.caja` ni `core.ventas` (ellos lo usan a él).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

import pandas as pd

from core import config, schema
from core.permisos import CUADRE_CAJA, MANEJAR_TURNO, puede, requerir
from core.storage import Store, Transaccion
from core.textos import limpiar
from core.timeutil import BOGOTA, local_date, now_utc, to_iso_utc

ABIERTO = "abierto"
CERRADO = "cerrado"


class TurnoError(ValueError):
    """La operación del turno no se puede hacer (mensaje listo para mostrar)."""


@dataclass
class ResumenTurno:
    turno_id: int
    base_inicial: int
    num_ventas: int
    anuladas: int
    total: int
    por_medio: dict[str, int]
    salidas: int

    @property
    def efectivo(self) -> int:
        return self.por_medio.get("Efectivo", 0)

    @property
    def otros_medios(self) -> int:
        return self.total - self.efectivo

    @property
    def esperado(self) -> int:
        """Lo que debe haber en el cajón: base + ventas en efectivo − salidas."""
        return self.base_inicial + self.efectivo - self.salidas


# ------------------------------------------------------------------ lectura
def turno_abierto(turnos: pd.DataFrame) -> dict | None:
    """El turno abierto del cajón (hay uno o ninguno)."""
    abiertos = turnos[turnos["estado"] == ABIERTO]
    return None if abiertos.empty else abiertos.iloc[-1].to_dict()


def turno_de(turnos: pd.DataFrame, usuario: str) -> dict | None:
    """El turno abierto de ese usuario, si el que está abierto es suyo."""
    t = turno_abierto(turnos)
    return t if t is not None and str(t["usuario"]) == str(usuario) else None


def obtener(turnos: pd.DataFrame, turno_id: int) -> dict:
    fila = turnos[turnos["id"] == turno_id]
    if fila.empty:
        raise TurnoError(f"No existe el turno {turno_id}.")
    return fila.iloc[0].to_dict()


def ventas_del_turno(ventas: pd.DataFrame, turno_id: int) -> pd.DataFrame:
    return ventas[ventas["turno_id"] == turno_id]


def resumen(ventas: pd.DataFrame, salidas: pd.DataFrame, turno: dict) -> ResumenTurno:
    tid = int(turno["id"])
    del_turno = ventas_del_turno(ventas, tid)
    activas = del_turno[del_turno["estado"] == "activa"]
    por_medio = {m: int(activas.loc[activas["medio_pago"] == m, "total"].sum()) for m in schema.MEDIOS_PAGO}
    return ResumenTurno(
        turno_id=tid,
        base_inicial=int(turno["base_inicial"]),
        num_ventas=len(activas),
        anuladas=int((del_turno["estado"] == "anulada").sum()),
        total=int(activas["total"].sum()),
        por_medio=por_medio,
        salidas=int(salidas.loc[salidas["turno_id"] == tid, "valor"].sum()),
    )


def pendientes_de_revisar(turnos: pd.DataFrame) -> pd.DataFrame:
    return turnos[(turnos["estado"] == CERRADO) & (turnos["revisado_por"] == "")]


# ------------------------------------------- reglas que usan ventas y caja
def ajuste(cfg: pd.DataFrame, clave: str) -> bool:
    """Lee un ajuste «si/no» de la hoja config (con su valor por defecto)."""
    fila = cfg[cfg["clave"] == clave]
    valor = str(fila.iloc[-1]["valor"]) if not fila.empty else config.DEFAULTS[clave]
    return valor.strip().lower() == "si"


def turno_para_venta(tx: Transaccion, rol: str, usuario: str) -> int:
    """Turno al que se anota una venta (0 si no hay). Lo llama `core.ventas` dentro de su transacción.

    Con el ajuste `caja.turno_obligatorio`, quien no administra solo vende con su propio turno abierto.
    """
    t = turno_abierto(tx.tabla(schema.TURNOS))
    if ajuste(tx.tabla(schema.CONFIG), "caja.turno_obligatorio") and not puede(rol, CUADRE_CAJA):
        if t is None:
            raise TurnoError("Abra su turno de caja antes de vender (menú «Mi turno»).")
        if str(t["usuario"]) != str(usuario):
            raise TurnoError(f"La caja está en el turno de {t['nombre'] or t['usuario']}. "
                             "Pídale que cierre su turno para abrir el suyo.")
    return 0 if t is None else int(t["id"])


def turno_para_salida(tx: Transaccion, rol: str, usuario: str) -> int:
    """Turno al que se anota una salida de efectivo. El administrador puede anotarla sin turno."""
    if puede(rol, CUADRE_CAJA):
        t = turno_abierto(tx.tabla(schema.TURNOS))
        return 0 if t is None else int(t["id"])
    requerir(rol, MANEJAR_TURNO)
    t = turno_de(tx.tabla(schema.TURNOS), usuario)
    if t is None:
        raise TurnoError("Solo puede anotar salidas de efectivo con su turno abierto.")
    return int(t["id"])


def exigir_turno_abierto(tx: Transaccion, turno_id: int, que: str) -> None:
    """Las ventas y salidas de un turno cerrado ya no cambian."""
    if not turno_id:
        return
    turnos = tx.tabla(schema.TURNOS)
    fila = turnos[turnos["id"] == turno_id]
    if not fila.empty and fila.iloc[0]["estado"] == CERRADO:
        raise TurnoError(f"El turno {turno_id} ya se cerró y {que} no se puede cambiar. Si devolvió plata, "
                         "regístrela como salida de efectivo del turno de hoy.")


# --------------------------------------------------------------- escritura
def abrir_turno(store: Store, base_inicial: int, ahora: datetime | None = None, *, rol: str,
                usuario: str, nombre: str = "") -> dict:
    requerir(rol, MANEJAR_TURNO)
    ahora = ahora or now_utc()
    usuario = limpiar(usuario, 60)
    if not usuario:
        raise TurnoError("No se sabe quién abre el turno. Vuelva a entrar al programa.")
    if isinstance(base_inicial, bool) or not isinstance(base_inicial, int) or base_inicial < 0:
        raise TurnoError("La base debe ser un entero en pesos, cero o mayor.")
    with store.transaction(f"Abre turno de caja de {usuario}") as tx:
        t = turno_abierto(tx.tabla(schema.TURNOS))
        if t is not None:
            if str(t["usuario"]) == usuario:
                raise TurnoError("Usted ya tiene un turno abierto.")
            raise TurnoError(f"La caja está en el turno de {t['nombre'] or t['usuario']} desde las "
                             f"{t['hora_apertura']}. Debe cerrarse antes de abrir otro.")
        fila = {c: "" for c in schema.columnas(schema.TURNOS)}
        fila.update({
            "id": tx.siguiente_id(schema.TURNOS),
            "usuario": usuario,
            "nombre": limpiar(nombre, 80) or usuario,
            "estado": ABIERTO,
            "abierto_utc": to_iso_utc(ahora),
            "fecha_local": local_date(ahora).isoformat(),
            "hora_apertura": ahora.astimezone(BOGOTA).strftime("%H:%M"),
            "base_inicial": base_inicial,
        })
        for c in schema.COLUMNAS_ENTERAS[schema.TURNOS]:
            fila[c] = fila[c] if fila[c] != "" else 0
        tx.agregar(schema.TURNOS, [fila])
    return fila


def cerrar_turno(store: Store, turno_id: int, efectivo_contado: int, nota: str = "",
                 ahora: datetime | None = None, *, rol: str, usuario: str) -> dict:
    """Cierra el turno con el conteo del cajón. El vendedor cierra el suyo; el administrador, cualquiera."""
    requerir(rol, MANEJAR_TURNO)
    ahora = ahora or now_utc()
    if isinstance(efectivo_contado, bool) or not isinstance(efectivo_contado, int) or efectivo_contado < 0:
        raise TurnoError("El efectivo contado debe ser un entero en pesos, cero o mayor.")
    with store.transaction(f"Cierra turno de caja {turno_id}") as tx:
        turnos = tx.tabla(schema.TURNOS)
        t = obtener(turnos, turno_id)
        if t["estado"] != ABIERTO:
            raise TurnoError(f"El turno {turno_id} ya estaba cerrado.")
        if str(t["usuario"]) != str(usuario) and not puede(rol, CUADRE_CAJA):
            raise TurnoError("Solo puede cerrar su propio turno.")
        r = resumen(tx.tabla(schema.VENTAS), tx.tabla(schema.SALIDAS_CAJA), t)
        local = ahora.astimezone(BOGOTA)
        cambios = {
            "estado": CERRADO,
            "cerrado_utc": to_iso_utc(ahora),
            "fecha_cierre_local": local.date().isoformat(),
            "hora_cierre": local.strftime("%H:%M"),
            "cerrado_por": str(usuario),
            "num_ventas": r.num_ventas,
            "anuladas": r.anuladas,
            "ventas_total": r.total,
            "ventas_efectivo": r.efectivo,
            "ventas_otros_medios": r.otros_medios,
            "salidas_efectivo": r.salidas,
            "efectivo_esperado": r.esperado,
            "efectivo_contado": efectivo_contado,
            "diferencia": efectivo_contado - r.esperado,
            "nota": limpiar(nota),
        }
        idx = turnos.index[turnos["id"] == turno_id][0]
        for c, v in cambios.items():
            turnos.at[idx, c] = v
        tx.reemplazar(schema.TURNOS, turnos)
        t.update(cambios)
    return t


def revisar_turno(store: Store, turno_id: int, nota: str = "", ahora: datetime | None = None, *,
                  rol: str, usuario: str) -> None:
    """El administrador da el turno por revisado (con una nota si hubo diferencia)."""
    requerir(rol, CUADRE_CAJA)
    ahora = ahora or now_utc()
    with store.transaction(f"Revisa turno de caja {turno_id}") as tx:
        turnos = tx.tabla(schema.TURNOS)
        t = obtener(turnos, turno_id)
        if t["estado"] != CERRADO:
            raise TurnoError("El turno sigue abierto: ciérrelo antes de revisarlo.")
        if t["revisado_por"]:
            raise TurnoError(f"El turno {turno_id} ya fue revisado por {t['revisado_por']}.")
        idx = turnos.index[turnos["id"] == turno_id][0]
        turnos.at[idx, "revisado_por"] = str(usuario) or "administrador"
        turnos.at[idx, "revisado_utc"] = to_iso_utc(ahora)
        turnos.at[idx, "nota_revision"] = limpiar(nota)
        tx.reemplazar(schema.TURNOS, turnos)
