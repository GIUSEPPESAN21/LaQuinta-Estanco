"""Ventas del vendedor en el día y las novedades que le deja al administrador.

Las novedades van en una sola hoja (`novedades`) y son de tres clases:

- **Faltante**: un producto se está acabando o ya no está en el estante.
- **Nota**: algo para el administrador o para el siguiente turno (se acabó el hielo, un cliente encargó…).
- **Anulación**: el vendedor no puede anular ventas. Pide la anulación de una venta suya con el motivo y
  el administrador la aprueba (la venta se anula de verdad y el stock vuelve) o la rechaza.

El administrador las revisa en «Novedades»: marca como vistas las notas y los faltantes, y aprueba o
rechaza las anulaciones. Todo queda con quién lo pidió, quién lo resolvió y cuándo.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

import pandas as pd

from core import schema
from core.permisos import ANULAR_VENTA, VENDEDOR, VENDER, requerir
from core.storage import Store
from core.textos import limpiar
from core.timeutil import BOGOTA, local_date, now_utc, to_iso_utc
from core.ventas import anular_venta

FALTANTE = "Faltante"
NOTA = "Nota"
ANULACION = "Anulación"
TIPOS: tuple[str, ...] = (FALTANTE, NOTA, ANULACION)

PENDIENTE = "pendiente"
RESUELTA = "resuelta"
RECHAZADA = "rechazada"

LARGO_TEXTO = 300


class NovedadError(ValueError):
    """La novedad no se puede registrar o resolver (mensaje listo para mostrar)."""


@dataclass
class ResumenVendedor:
    num_ventas: int = 0
    total: int = 0
    descuentos: int = 0
    anuladas: int = 0
    por_medio: dict[str, int] = field(default_factory=dict)

    @property
    def efectivo(self) -> int:
        return self.por_medio.get("Efectivo", 0)


# ------------------------------------------------------------------ ventas del vendedor
def ventas_del_vendedor(ventas: pd.DataFrame, usuario: str, dia: date) -> pd.DataFrame:
    """Ventas (activas y anuladas) que `usuario` registró el día `dia` (hora de Bogotá), la última primero."""
    if not usuario:
        return ventas.iloc[0:0]
    v = ventas[(ventas["fecha_local"] == dia.isoformat()) & (ventas["vendedor"] == usuario)]
    return v.sort_values("id", ascending=False)


def resumen_vendedor(ventas: pd.DataFrame, usuario: str, dia: date) -> ResumenVendedor:
    v = ventas_del_vendedor(ventas, usuario, dia)
    activas = v[v["estado"] == "activa"]
    return ResumenVendedor(
        num_ventas=len(activas),
        total=int(activas["total"].sum()),
        descuentos=int(activas["descuento"].sum()),
        anuladas=int((v["estado"] == "anulada").sum()),
        por_medio={str(k): int(x) for k, x in activas.groupby("medio_pago")["total"].sum().items()},
    )


def por_vendedor(ventas: pd.DataFrame, dia: date) -> pd.DataFrame:
    """Ventas activas del día por vendedor: vendedor, num, total, descuentos (de mayor a menor total).

    Las ventas de antes de que existiera la columna (sin vendedor) salen como «Sin registrar».
    """
    v = ventas[(ventas["fecha_local"] == dia.isoformat()) & (ventas["estado"] == "activa")]
    if v.empty:
        return pd.DataFrame(columns=["vendedor", "num", "total", "descuentos"])
    v = v.assign(vendedor=v["vendedor"].replace("", "Sin registrar"))
    out = v.groupby("vendedor").agg(num=("id", "count"), total=("total", "sum"), descuentos=("descuento", "sum"))
    out = out.reset_index().sort_values(["total", "vendedor"], ascending=[False, True])
    return out.astype({"num": "int64", "total": "int64", "descuentos": "int64"}).reset_index(drop=True)


# ------------------------------------------------------------------ novedades
def pendientes(novedades: pd.DataFrame) -> pd.DataFrame:
    """Novedades que esperan al administrador, la más antigua primero."""
    return novedades[novedades["estado"] == PENDIENTE].sort_values("id")


def anulacion_pedida(novedades: pd.DataFrame, venta_id: int) -> bool:
    p = pendientes(novedades)
    return bool(((p["tipo"] == ANULACION) & (p["venta_id"] == int(venta_id))).any())


def del_usuario(novedades: pd.DataFrame, usuario: str, desde: date) -> pd.DataFrame:
    """Lo que `usuario` reportó desde `desde`, más todo lo suyo que siga pendiente. La más nueva primero."""
    n = novedades[novedades["usuario"] == usuario]
    n = n[(n["fecha_local"] >= desde.isoformat()) | (n["estado"] == PENDIENTE)]
    return n.sort_values("id", ascending=False)


def notas_del_equipo(novedades: pd.DataFrame, hoy: date, dias: int = 1) -> pd.DataFrame:
    """Notas de hoy y de los `dias` anteriores, para el que recibe el turno. La más nueva primero."""
    desde = (hoy - timedelta(days=dias)).isoformat()
    n = novedades[(novedades["tipo"] == NOTA) & (novedades["fecha_local"] >= desde)]
    return n.sort_values("id", ascending=False)


def historial(novedades: pd.DataFrame, desde: date, hasta: date) -> pd.DataFrame:
    """Novedades ya resueltas o rechazadas en el rango de fechas en que se reportaron, la más nueva primero."""
    n = novedades[(novedades["estado"] != PENDIENTE)
                  & (novedades["fecha_local"] >= desde.isoformat())
                  & (novedades["fecha_local"] <= hasta.isoformat())]
    return n.sort_values("id", ascending=False)


def reportar(
    store: Store,
    tipo: str,
    texto: str = "",
    *,
    sku: str = "",
    venta_id: int = 0,
    rol: str,
    usuario: str,
    ahora: datetime | None = None,
) -> dict:
    """Deja una novedad para el administrador. Devuelve la fila guardada."""
    requerir(rol, VENDER)
    ahora = ahora or now_utc()
    texto = limpiar(texto, LARGO_TEXTO)
    usuario = limpiar(usuario, 60)
    if tipo not in TIPOS:
        raise NovedadError(f"Tipo de aviso inválido: {tipo}")
    if not usuario:
        raise NovedadError("Entre con su usuario para dejar avisos.")
    if isinstance(venta_id, bool) or not isinstance(venta_id, int) or venta_id < 0:
        raise NovedadError("Número de venta inválido.")
    if tipo == NOTA and not texto:
        raise NovedadError("Escriba la nota.")
    if tipo == ANULACION and not texto:
        raise NovedadError("Escriba por qué hay que anular la venta.")

    with store.transaction(f"Aviso del vendedor: {tipo}") as tx:
        if tipo == FALTANTE:
            productos = tx.tabla(schema.PRODUCTOS)
            if not sku or not (productos["sku"] == sku).any():
                raise NovedadError("Elija el producto que se está acabando.")
            venta_id = 0
        elif tipo == ANULACION:
            sku = ""
            _validar_anulacion(tx.tabla(schema.VENTAS), tx.tabla(schema.NOVEDADES), venta_id, rol, usuario)
        else:
            sku, venta_id = "", 0
        local = ahora.astimezone(BOGOTA)
        fila = {
            "id": tx.siguiente_id(schema.NOVEDADES),
            "fecha_utc": to_iso_utc(ahora),
            "fecha_local": local_date(ahora).isoformat(),
            "hora_local": local.strftime("%H:%M"),
            "usuario": usuario,
            "tipo": tipo,
            "sku": sku,
            "venta_id": venta_id,
            "texto": texto,
            "estado": PENDIENTE,
            "resuelto_por": "",
            "resuelto_utc": "",
            "respuesta": "",
        }
        tx.agregar(schema.NOVEDADES, [fila])
    return fila


def _validar_anulacion(ventas: pd.DataFrame, novedades: pd.DataFrame, venta_id: int, rol: str, usuario: str) -> None:
    fila = ventas[ventas["id"] == venta_id]
    if fila.empty:
        raise NovedadError(f"No existe la venta V-{venta_id}.")
    venta = fila.iloc[0]
    if venta["estado"] != "activa":
        raise NovedadError(f"La venta V-{venta_id} ya está anulada.")
    if rol == VENDEDOR and venta["vendedor"] != usuario:
        raise NovedadError(f"La venta V-{venta_id} la registró otra persona: solo puede pedir anular las suyas.")
    if anulacion_pedida(novedades, venta_id):
        raise NovedadError(f"Ya se pidió anular la venta V-{venta_id}. Espere al administrador.")


def resolver(
    store: Store,
    novedad_id: int,
    aprobar: bool,
    respuesta: str = "",
    *,
    rol: str,
    usuario: str,
    ahora: datetime | None = None,
) -> None:
    """El administrador cierra una novedad.

    - Anulación aprobada: anula la venta (devuelve el stock) y deja la novedad como resuelta.
    - Anulación rechazada: la venta no cambia; la respuesta le explica al vendedor por qué.
    - Faltante o nota: `aprobar=True` la marca como vista; `False` la descarta.
    """
    requerir(rol, ANULAR_VENTA)
    ahora = ahora or now_utc()
    respuesta = limpiar(respuesta, LARGO_TEXTO)
    novedad = _pendiente(store.tabla(schema.NOVEDADES), novedad_id)

    if novedad["tipo"] == ANULACION and aprobar:
        venta_id = int(novedad["venta_id"])
        ventas = store.tabla(schema.VENTAS)
        estado = ventas.loc[ventas["id"] == venta_id, "estado"]
        if not estado.empty and estado.iloc[0] == "activa":
            motivo = f"{novedad['texto']} (pedida por {novedad['usuario']})"
            # Transacción propia de ventas: si la caja de ese día ya se cerró, falla aquí y la novedad
            # sigue pendiente para que el administrador la rechace con una explicación.
            anular_venta(store, venta_id, motivo, ahora=ahora, rol=rol)

    with store.transaction(f"Resuelve aviso N-{novedad_id}") as tx:
        tabla = tx.tabla(schema.NOVEDADES)
        _pendiente(tabla, novedad_id)
        idx = tabla.index[tabla["id"] == novedad_id][0]
        tabla.at[idx, "estado"] = RESUELTA if aprobar else RECHAZADA
        tabla.at[idx, "resuelto_por"] = limpiar(usuario, 60)
        tabla.at[idx, "resuelto_utc"] = to_iso_utc(ahora)
        tabla.at[idx, "respuesta"] = respuesta
        tx.reemplazar(schema.NOVEDADES, tabla)


def _pendiente(novedades: pd.DataFrame, novedad_id: int) -> pd.Series:
    fila = novedades[novedades["id"] == novedad_id]
    if fila.empty:
        raise NovedadError(f"No existe el aviso N-{novedad_id}.")
    if fila.iloc[0]["estado"] != PENDIENTE:
        raise NovedadError(f"El aviso N-{novedad_id} ya se resolvió.")
    return fila.iloc[0]
