"""Estructura de la base de datos del estanco.

La base es un libro de Excel (`ESTANCO_DB.xlsx`) con una hoja por tabla.
Vive en un repositorio privado de GitHub y la app la lee y la escribe con
la API de contenidos usando el token guardado en `st.secrets`.

Reglas de diseño:
- El stock NO se guarda como número suelto: es la suma de `movimientos`.
  Cada entrada, venta, anulación o ajuste deja una fila. Así el stock
  siempre se puede auditar y nunca "se descuadra" sin explicación.
- El dinero se guarda en pesos enteros (int).
- Las fechas se guardan en ISO-8601 UTC con offset y, para los cortes,
  la fecha local de Bogotá (`fecha_local`).
"""
from __future__ import annotations

PRODUCTOS = "productos"
MOVIMIENTOS = "movimientos"
VENTAS = "ventas"
VENTA_ITEMS = "venta_items"
CIERRES_CAJA = "cierres_caja"
SALIDAS_CAJA = "salidas_caja"
CONFIG = "config"
USUARIOS = "usuarios"
BITACORA = "bitacora"
TURNOS = "turnos"
NOVEDADES = "novedades"

COLUMNAS: dict[str, list[str]] = {
    PRODUCTOS: [
        "sku",
        "codigo_barras",
        "nombre",
        "categoria",
        "presentacion",
        "precio_venta",
        "costo",
        "stock_minimo",
        "unidades_paquete",
        "precio_paquete",
        "activo",
        "creado_utc",
    ],
    MOVIMIENTOS: [
        "id",
        "fecha_utc",
        "fecha_local",
        "sku",
        "tipo",
        "cantidad",
        "costo_unitario",
        "referencia",
        "nota",
    ],
    VENTAS: [
        "id",
        "fecha_utc",
        "fecha_local",
        "hora_local",
        "subtotal",
        "descuento",
        "total",
        "costo_total",
        "medio_pago",
        "recibido",
        "cambio",
        "estado",
        "motivo_anulacion",
        "nota",
        # Quién vendió (usuario) y en qué turno de caja (0 = sin turno, p. ej. ventas anteriores a los turnos).
        "vendedor",
        "turno_id",
    ],
    VENTA_ITEMS: [
        "venta_id",
        "sku",
        "nombre",
        "modo",
        "cantidad",
        "unidades",
        "precio_unitario",
        "total_linea",
        "costo_linea",
    ],
    CIERRES_CAJA: [
        "id",
        "fecha_local",
        "cerrado_utc",
        "base_inicial",
        "ventas_efectivo",
        "efectivo_esperado",
        "efectivo_contado",
        "diferencia",
        "ventas_otros_medios",
        "num_ventas",
        "nota",
        "salidas_efectivo",
    ],
    # Plata que sale del cajón durante el día (proveedor, hielo, domicilio, retiro del dueño).
    SALIDAS_CAJA: ["id", "fecha_utc", "fecha_local", "hora_local", "concepto", "valor", "nota", "usuario", "turno_id"],
    # Turno de caja de un vendedor: abre con la base, cierra con el conteo; el administrador lo revisa.
    # Un solo cajón: solo puede haber un turno abierto a la vez.
    TURNOS: [
        "id",
        "usuario",
        "nombre",
        "estado",  # abierto | cerrado
        "abierto_utc",
        "fecha_local",
        "hora_apertura",
        "base_inicial",
        "cerrado_utc",
        "fecha_cierre_local",
        "hora_cierre",
        "cerrado_por",
        "num_ventas",
        "anuladas",
        "ventas_total",
        "ventas_efectivo",
        "ventas_otros_medios",
        "salidas_efectivo",
        "efectivo_esperado",
        "efectivo_contado",
        "diferencia",
        "nota",
        "revisado_por",
        "revisado_utc",
        "nota_revision",
    ],
    # Usuarios creados desde el programa. `clave` es solo la huella PBKDF2, nunca la clave.
    USUARIOS: ["usuario", "nombre", "rol", "clave", "activo", "creado_por", "creado_utc", "actualizado_utc",
               # Datos de contacto de la persona (opcionales): se editan en Usuarios → Editar.
               "telefono", "documento", "correo", "cargo", "nota"],
    # Quién cambió qué: una fila por cada guardado hecho con sesión iniciada.
    BITACORA: ["id", "fecha_utc", "fecha_local", "hora_local", "usuario", "rol", "accion"],
    # Lo que el vendedor le deja al administrador: faltantes, notas del turno y anulaciones pedidas.
    NOVEDADES: [
        "id", "fecha_utc", "fecha_local", "hora_local", "usuario", "tipo", "sku", "venta_id", "texto",
        "estado", "resuelto_por", "resuelto_utc", "respuesta",
    ],
    CONFIG: ["clave", "valor"],
}

SHEET_NAMES: list[str] = list(COLUMNAS)

# Columnas que siempre son enteros (pesos o unidades).
COLUMNAS_ENTERAS: dict[str, set[str]] = {
    PRODUCTOS: {"precio_venta", "costo", "stock_minimo", "unidades_paquete", "precio_paquete", "activo"},
    MOVIMIENTOS: {"id", "cantidad", "costo_unitario"},
    VENTAS: {"id", "subtotal", "descuento", "total", "costo_total", "recibido", "cambio", "turno_id"},
    VENTA_ITEMS: {"venta_id", "cantidad", "unidades", "precio_unitario", "total_linea", "costo_linea"},
    CIERRES_CAJA: {
        "id",
        "base_inicial",
        "ventas_efectivo",
        "efectivo_esperado",
        "efectivo_contado",
        "diferencia",
        "ventas_otros_medios",
        "num_ventas",
        "salidas_efectivo",
    },
    SALIDAS_CAJA: {"id", "valor", "turno_id"},
    TURNOS: {
        "id",
        "base_inicial",
        "num_ventas",
        "anuladas",
        "ventas_total",
        "ventas_efectivo",
        "ventas_otros_medios",
        "salidas_efectivo",
        "efectivo_esperado",
        "efectivo_contado",
        "diferencia",
    },
    USUARIOS: {"activo"},
    BITACORA: {"id"},
    NOVEDADES: {"id", "venta_id"},
    CONFIG: set(),
}

TIPOS_MOVIMIENTO = ("inicial", "entrada", "venta", "anulacion", "ajuste")

CONCEPTOS_SALIDA = ("Pago a proveedor", "Compra para el local", "Domicilio", "Retiro del dueño", "Otro")

MEDIOS_PAGO = ("Efectivo", "Nequi", "Daviplata", "Transferencia", "Datáfono")

CATEGORIAS = (
    "Aguardiente",
    "Ron",
    "Whisky",
    "Vodka",
    "Tequila",
    "Vino",
    "Cerveza",
    "Gaseosa y agua",
    "Energizante",
    "Cigarrillos",
    "Pasabocas",
    "Hielo",
    "Otros",
)


def columnas(nombre: str) -> list[str]:
    return list(COLUMNAS[nombre])
