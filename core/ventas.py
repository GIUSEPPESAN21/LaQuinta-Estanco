"""Venta rápida, anulación y recibo.

- Se vende por unidad o por paquete (six-pack, canasta, paca). Un paquete
  descuenta `unidades_paquete` unidades del stock.
- El stock se revalida DENTRO de la transacción: dos cajas no pueden
  vender la última botella dos veces.
- SAVA no emite factura electrónica DIAN: el recibo es un comprobante
  interno y el negocio factura con su facturador habitual.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from urllib.parse import quote

import pandas as pd

from core import schema, turnos
from core.inventario import etiqueta, stock_por_sku
from core.money import format_cop
from core.permisos import ANULAR_VENTA, VENDER, requerir
from core.storage import Store
from core.textos import limpiar
from core.timeutil import BOGOTA, local_date, now_utc, to_iso_utc


class VentaError(ValueError):
    """La venta no se puede registrar (mensaje listo para mostrar)."""


@dataclass(frozen=True)
class ItemCarrito:
    sku: str
    modo: str  # "unidad" | "paquete"
    cantidad: int


@dataclass(frozen=True)
class Linea:
    sku: str
    nombre: str
    modo: str
    cantidad: int
    unidades: int
    precio_unitario: int
    total_linea: int
    costo_linea: int


def cotizar(productos: pd.DataFrame, items: list[ItemCarrito]) -> list[Linea]:
    lineas = []
    for it in items:
        if isinstance(it.cantidad, bool) or not isinstance(it.cantidad, int) or it.cantidad <= 0:
            raise VentaError("Cada cantidad debe ser un entero mayor que cero.")
        fila = productos[productos["sku"] == it.sku]
        if fila.empty:
            raise VentaError(f"El producto {it.sku} ya no existe.")
        p = fila.iloc[0]
        if int(p["activo"]) != 1:
            raise VentaError(f"«{p['nombre']}» está inactivo.")
        if it.modo == "paquete":
            upp = int(p["unidades_paquete"])
            if upp <= 1:
                raise VentaError(f"«{p['nombre']}» no se vende por paquete.")
            precio, unidades = int(p["precio_paquete"]), upp * it.cantidad
        elif it.modo == "unidad":
            precio, unidades = int(p["precio_venta"]), it.cantidad
        else:
            raise VentaError(f"Modo de venta inválido: {it.modo}")
        lineas.append(
            Linea(
                sku=it.sku,
                nombre=etiqueta(str(p["nombre"]), str(p["presentacion"])),
                modo=it.modo,
                cantidad=it.cantidad,
                unidades=unidades,
                precio_unitario=precio,
                total_linea=precio * it.cantidad,
                costo_linea=int(p["costo"]) * unidades,
            )
        )
    return lineas


def faltantes(lineas: list[Linea], stock: dict[str, int]) -> dict[str, tuple[str, int, int]]:
    """Productos de la cuenta que superan el stock del sistema: sku -> (nombre, pide, hay)."""
    pide: dict[str, int] = {}
    for linea in lineas:
        pide[linea.sku] = pide.get(linea.sku, 0) + linea.unidades
    out = {}
    for sku, unidades in pide.items():
        hay = max(stock.get(sku, 0), 0)
        if unidades > hay:
            out[sku] = (next(linea.nombre for linea in lineas if linea.sku == sku), unidades, hay)
    return out


def registrar_venta(
    store: Store,
    items: list[ItemCarrito],
    medio_pago: str,
    descuento: int = 0,
    recibido: int = 0,
    edad_verificada: bool = False,
    exigir_edad: bool = True,
    nota: str = "",
    ahora: datetime | None = None,
    *,
    rol: str,
    usuario: str = "",
) -> dict:
    """Registra la venta y descuenta el stock. Devuelve la fila de la venta.

    Queda anotada con quien vendió (`usuario`) y con el turno de caja abierto (ver `core.turnos`).
    Cada vendedor ve sus ventas del día en «Mis ventas» y el administrador ve cuánto vendió cada uno.
    """
    requerir(rol, VENDER)
    ahora = ahora or now_utc()
    if not items:
        raise VentaError("El carrito está vacío.")
    if medio_pago not in schema.MEDIOS_PAGO:
        raise VentaError(f"Medio de pago inválido: {medio_pago}")
    if exigir_edad and not edad_verificada:
        raise VentaError("Confirme que verificó la mayoría de edad del cliente (Ley 124 de 1994).")
    if isinstance(descuento, bool) or not isinstance(descuento, int) or descuento < 0:
        raise VentaError("El descuento debe ser un valor entero en pesos, cero o mayor.")
    if isinstance(recibido, bool) or not isinstance(recibido, int) or recibido < 0:
        raise VentaError("El valor recibido debe ser un entero en pesos.")

    with store.transaction("Venta") as tx:
        turno_id = turnos.turno_para_venta(tx, rol, usuario)
        productos = tx.tabla(schema.PRODUCTOS)
        lineas = cotizar(productos, items)
        subtotal = sum(linea.total_linea for linea in lineas)
        if descuento > subtotal:
            raise VentaError("El descuento no puede ser mayor que el subtotal.")
        total = subtotal - descuento
        if medio_pago == "Efectivo":
            if recibido == 0:
                recibido = total
            if recibido < total:
                raise VentaError(f"Recibido {format_cop(recibido)} es menor que el total {format_cop(total)}.")
            cambio = recibido - total
        else:
            recibido, cambio = total, 0

        stock = stock_por_sku(tx.tabla(schema.MOVIMIENTOS))
        por_sku: dict[str, int] = {}
        for linea in lineas:
            por_sku[linea.sku] = por_sku.get(linea.sku, 0) + linea.unidades
        for sku, unidades in por_sku.items():
            disponible = stock.get(sku, 0)
            if unidades > disponible:
                nombre = next(linea.nombre for linea in lineas if linea.sku == sku)
                raise VentaError(f"No hay stock suficiente de «{nombre}»: pide {unidades}, hay {disponible}.")

        venta_id = tx.siguiente_id(schema.VENTAS)
        local = ahora.astimezone(BOGOTA)
        venta = {
            "id": venta_id,
            "fecha_utc": to_iso_utc(ahora),
            "fecha_local": local_date(ahora).isoformat(),
            "hora_local": local.strftime("%H:%M"),
            "subtotal": subtotal,
            "descuento": descuento,
            "total": total,
            "costo_total": sum(linea.costo_linea for linea in lineas),
            "medio_pago": medio_pago,
            "recibido": recibido,
            "cambio": cambio,
            "estado": "activa",
            "motivo_anulacion": "",
            "nota": limpiar(nota),
            "vendedor": limpiar(usuario, 60),
            "turno_id": turno_id,
        }
        tx.agregar(schema.VENTAS, [venta])
        tx.agregar(
            schema.VENTA_ITEMS,
            [
                {
                    "venta_id": venta_id,
                    "sku": linea.sku,
                    "nombre": linea.nombre,
                    "modo": linea.modo,
                    "cantidad": linea.cantidad,
                    "unidades": linea.unidades,
                    "precio_unitario": linea.precio_unitario,
                    "total_linea": linea.total_linea,
                    "costo_linea": linea.costo_linea,
                }
                for linea in lineas
            ],
        )
        mov_id = tx.siguiente_id(schema.MOVIMIENTOS)
        movs = []
        for k, (sku, unidades) in enumerate(por_sku.items()):
            costo = int(productos.loc[productos["sku"] == sku, "costo"].iloc[0])
            movs.append(
                {
                    "id": mov_id + k,
                    "fecha_utc": venta["fecha_utc"],
                    "fecha_local": venta["fecha_local"],
                    "sku": sku,
                    "tipo": "venta",
                    "cantidad": -unidades,
                    "costo_unitario": costo,
                    "referencia": f"V-{venta_id}",
                    "nota": "",
                }
            )
        tx.agregar(schema.MOVIMIENTOS, movs)
    return venta


def anular_venta(store: Store, venta_id: int, motivo: str, ahora: datetime | None = None, *, rol: str) -> None:
    """Anula una venta y devuelve sus unidades al stock (deja rastro en movimientos)."""
    requerir(rol, ANULAR_VENTA)
    ahora = ahora or now_utc()
    motivo = limpiar(motivo)
    if not motivo:
        raise VentaError("Escriba el motivo de la anulación.")
    with store.transaction(f"Anula venta V-{venta_id}") as tx:
        ventas = tx.tabla(schema.VENTAS)
        idx = ventas.index[ventas["id"] == venta_id]
        if len(idx) == 0:
            raise VentaError(f"No existe la venta V-{venta_id}.")
        if ventas.at[idx[0], "estado"] == "anulada":
            raise VentaError(f"La venta V-{venta_id} ya estaba anulada.")
        dia = str(ventas.at[idx[0], "fecha_local"])
        cierres = tx.tabla(schema.CIERRES_CAJA)
        if (cierres["fecha_local"] == dia).any():
            # Anularla cambiaría un cuadre ya firmado: la devolución se registra hoy como salida de caja.
            raise VentaError(f"La caja del {dia} ya se cerró. Si devolvió la plata, regístrela como salida de "
                             "caja de hoy y haga un ajuste de inventario por las unidades.")
        turnos.exigir_turno_abierto(tx, int(ventas.at[idx[0], "turno_id"]), f"la venta V-{venta_id}")
        ventas.at[idx[0], "estado"] = "anulada"
        ventas.at[idx[0], "motivo_anulacion"] = motivo
        tx.reemplazar(schema.VENTAS, ventas)
        items = tx.tabla(schema.VENTA_ITEMS)
        items = items[items["venta_id"] == venta_id]
        por_sku = items.groupby("sku")["unidades"].sum().to_dict()
        mov_id = tx.siguiente_id(schema.MOVIMIENTOS)
        tx.agregar(
            schema.MOVIMIENTOS,
            [
                {
                    "id": mov_id + k,
                    "fecha_utc": to_iso_utc(ahora),
                    "fecha_local": local_date(ahora).isoformat(),
                    "sku": sku,
                    "tipo": "anulacion",
                    "cantidad": int(u),
                    "costo_unitario": 0,
                    "referencia": f"V-{venta_id}",
                    "nota": motivo,
                }
                for k, (sku, u) in enumerate(por_sku.items())
            ],
        )


def recibo_texto(venta: dict, lineas: list[Linea] | pd.DataFrame, cfg: dict[str, str]) -> str:
    if isinstance(lineas, pd.DataFrame):
        filas = lineas.to_dict("records")
    else:
        filas = [linea.__dict__ for linea in lineas]
    partes = [cfg.get("negocio.nombre", ""), cfg.get("negocio.ciudad", "")]
    if cfg.get("negocio.direccion"):
        partes.append(cfg["negocio.direccion"])
    f = str(venta["fecha_local"])
    partes += [f"Venta V-{venta['id']} · {f[8:10]}/{f[5:7]}/{f[0:4]} {venta['hora_local']}", "-" * 32]
    for f in filas:
        unidad = "paq." if f["modo"] == "paquete" else "und."
        partes.append(f"{f['cantidad']} {unidad} {f['nombre']}")
        partes.append(f"   {format_cop(int(f['total_linea']))}")
    partes.append("-" * 32)
    if int(venta["descuento"]):
        partes.append(f"Descuento: -{format_cop(int(venta['descuento']))}")
    partes.append(f"TOTAL: {format_cop(int(venta['total']))}")
    partes.append(f"Pago: {venta['medio_pago']}")
    if venta["medio_pago"] == "Efectivo":
        partes.append(f"Recibido: {format_cop(int(venta['recibido']))} · Cambio: {format_cop(int(venta['cambio']))}")
    partes += ["", "Comprobante interno, no es factura electrónica.", cfg.get("recibo.mensaje", "")]
    return "\n".join(p for p in partes if p is not None)


def enlace_whatsapp(texto: str, telefono: str = "") -> str:
    digitos = "".join(ch for ch in str(telefono) if ch.isdigit())
    if digitos and len(digitos) == 10:
        digitos = "57" + digitos
    return f"https://wa.me/{digitos}?text={quote(texto)}"
