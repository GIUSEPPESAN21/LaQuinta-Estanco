"""Productos, stock, entradas de mercancía, ajustes y pedido sugerido.

Invariante: `stock(sku) = Σ movimientos.cantidad` y nunca es negativo.
"""
from __future__ import annotations

import math
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timedelta

import pandas as pd

from core import schema
from core.money import round_half_up_pesos
from core.permisos import GESTIONAR_INVENTARIO, requerir
from core.storage import Store, Transaccion
from core.textos import limpiar
from core.timeutil import local_date, now_utc, to_iso_utc


class InventarioError(ValueError):
    """Dato de inventario inválido (mensaje listo para mostrar)."""


@dataclass
class ProductoNuevo:
    nombre: str
    categoria: str
    presentacion: str
    precio_venta: int
    costo: int
    stock_minimo: int = 0
    codigo_barras: str = ""
    unidades_paquete: int = 1
    precio_paquete: int = 0
    stock_inicial: int = 0


# --------------------------------------------------------------- utilidades
def normalizar(texto: str) -> str:
    sin_tildes = unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode()
    return " ".join(sin_tildes.lower().split())


def etiqueta(nombre: str, presentacion: str) -> str:
    """Nombre para mostrar: «Águila · Lata 330 ml»."""
    return f"{nombre} · {presentacion}" if presentacion else str(nombre)


def stock_por_sku(movimientos: pd.DataFrame) -> dict[str, int]:
    if movimientos.empty:
        return {}
    return {str(k): int(v) for k, v in movimientos.groupby("sku")["cantidad"].sum().items()}


def _mov(tx: Transaccion, sku: str, tipo: str, cantidad: int, costo: int, ref: str, nota: str, ahora: datetime) -> dict:
    if tipo not in schema.TIPOS_MOVIMIENTO:
        raise InventarioError(f"Tipo de movimiento inválido: {tipo}")
    return {
        "id": tx.siguiente_id(schema.MOVIMIENTOS),
        "fecha_utc": to_iso_utc(ahora),
        "fecha_local": local_date(ahora).isoformat(),
        "sku": sku,
        "tipo": tipo,
        "cantidad": int(cantidad),
        "costo_unitario": int(costo),
        "referencia": ref,
        "nota": limpiar(nota),
    }


def _validar_enteros(**valores: int) -> None:
    for nombre, v in valores.items():
        if isinstance(v, bool) or not isinstance(v, int):
            raise InventarioError(f"{nombre} debe ser un número entero.")
        if v < 0:
            raise InventarioError(f"{nombre} no puede ser negativo.")


def _siguiente_sku(productos: pd.DataFrame) -> str:
    nums = [int(s[3:]) for s in productos["sku"] if str(s).startswith("LQ-") and str(s)[3:].isdigit()]
    return f"LQ-{(max(nums) + 1 if nums else 1):04d}"


def _producto(productos: pd.DataFrame, sku: str) -> pd.Series:
    fila = productos[productos["sku"] == sku]
    if fila.empty:
        raise InventarioError(f"No existe el producto {sku}.")
    return fila.iloc[0]


# ---------------------------------------------------------------- productos
def crear_producto(store: Store, p: ProductoNuevo, ahora: datetime | None = None, *, rol: str) -> str:
    requerir(rol, GESTIONAR_INVENTARIO)
    ahora = ahora or now_utc()
    with store.transaction(f"Nuevo producto: {limpiar(p.nombre, 60)}") as tx:
        return _agregar_producto(tx, p, ahora)


def crear_productos_lote(
    store: Store, productos: list[ProductoNuevo], ahora: datetime | None = None, *, rol: str
) -> list[str]:
    """Carga masiva en UNA sola transacción: o entran todos o ninguno."""
    requerir(rol, GESTIONAR_INVENTARIO)
    ahora = ahora or now_utc()
    if not productos:
        raise InventarioError("No hay productos para cargar.")
    with store.transaction(f"Carga masiva de {len(productos)} productos") as tx:
        skus = []
        for k, p in enumerate(productos, start=1):
            try:
                skus.append(_agregar_producto(tx, p, ahora))
            except InventarioError as exc:
                raise InventarioError(f"Producto {k} ({p.nombre}): {exc}") from exc
        return skus


def _agregar_producto(tx: Transaccion, p: ProductoNuevo, ahora: datetime) -> str:
    nombre = limpiar(p.nombre, 120)
    if not nombre:
        raise InventarioError("El nombre del producto es obligatorio.")
    _validar_enteros(
        precio_venta=p.precio_venta,
        costo=p.costo,
        stock_minimo=p.stock_minimo,
        precio_paquete=p.precio_paquete,
        stock_inicial=int(p.stock_inicial or 0),
    )
    if p.precio_venta == 0:
        raise InventarioError("El precio de venta debe ser mayor que cero.")
    if not isinstance(p.unidades_paquete, int) or p.unidades_paquete < 1:
        raise InventarioError("Las unidades por paquete deben ser 1 o más.")
    if p.unidades_paquete > 1 and p.precio_paquete <= 0:
        raise InventarioError("Si el producto se vende por paquete, ponga el precio del paquete.")
    codigo = limpiar(p.codigo_barras, 40)
    presentacion = limpiar(p.presentacion, 40)
    productos = tx.tabla(schema.PRODUCTOS)
    if codigo and (productos["codigo_barras"] == codigo).any():
        raise InventarioError(f"El código de barras {codigo} ya está asignado a otro producto.")
    claves = (productos["nombre"] + " " + productos["presentacion"]).map(normalizar)
    if (claves == normalizar(f"{nombre} {presentacion}")).any():
        raise InventarioError(f"Ya existe «{nombre}» en presentación «{presentacion}».")
    sku = _siguiente_sku(productos)
    tx.agregar(
        schema.PRODUCTOS,
        [
            {
                "sku": sku,
                "codigo_barras": codigo,
                "nombre": nombre,
                "categoria": limpiar(p.categoria, 40) or "Otros",
                "presentacion": presentacion,
                "precio_venta": p.precio_venta,
                "costo": p.costo,
                "stock_minimo": p.stock_minimo,
                "unidades_paquete": p.unidades_paquete,
                "precio_paquete": p.precio_paquete if p.unidades_paquete > 1 else 0,
                "activo": 1,
                "creado_utc": to_iso_utc(ahora),
            }
        ],
    )
    if p.stock_inicial > 0:
        tx.agregar(
            schema.MOVIMIENTOS,
            [_mov(tx, sku, "inicial", p.stock_inicial, p.costo, "", "Stock inicial", ahora)],
        )
    return sku


CAMPOS_EDITABLES = {
    "nombre",
    "categoria",
    "presentacion",
    "precio_venta",
    "costo",
    "stock_minimo",
    "codigo_barras",
    "unidades_paquete",
    "precio_paquete",
    "activo",
}


def editar_producto(store: Store, sku: str, cambios: dict, *, rol: str) -> None:
    requerir(rol, GESTIONAR_INVENTARIO)
    desconocidos = set(cambios) - CAMPOS_EDITABLES
    if desconocidos:
        raise InventarioError(f"Campos no editables: {', '.join(sorted(desconocidos))}")
    with store.transaction(f"Edita producto {sku}") as tx:
        productos = tx.tabla(schema.PRODUCTOS)
        idx = productos.index[productos["sku"] == sku]
        if len(idx) == 0:
            raise InventarioError(f"No existe el producto {sku}.")
        i = idx[0]
        for campo, valor in cambios.items():
            if campo in schema.COLUMNAS_ENTERAS[schema.PRODUCTOS]:
                _validar_enteros(**{campo: valor})
            else:
                valor = limpiar(valor, 120)
            if campo == "codigo_barras" and valor:
                otros = productos[(productos["codigo_barras"] == valor) & (productos["sku"] != sku)]
                if not otros.empty:
                    raise InventarioError(f"El código {valor} ya es de «{otros.iloc[0]['nombre']}».")
            if campo == "nombre" and not valor:
                raise InventarioError("El nombre no puede quedar vacío.")
            productos.at[i, campo] = valor
        fila = productos.loc[i]
        if int(fila["precio_venta"]) <= 0:
            raise InventarioError("El precio de venta debe ser mayor que cero.")
        if int(fila["unidades_paquete"]) < 1:
            raise InventarioError("Las unidades por paquete deben ser 1 o más.")
        if int(fila["unidades_paquete"]) > 1 and int(fila["precio_paquete"]) <= 0:
            raise InventarioError("Si el producto se vende por paquete, ponga el precio del paquete.")
        tx.reemplazar(schema.PRODUCTOS, productos)


def asignar_codigo(store: Store, sku: str, codigo: str, *, rol: str) -> None:
    """Asigna el código de barras real (leído con el lector) a un producto."""
    requerir(rol, GESTIONAR_INVENTARIO)
    codigo = limpiar(codigo, 40)
    if not codigo:
        raise InventarioError("Escanee o escriba el código de barras.")
    with store.transaction(f"Código de barras {sku}") as tx:
        productos = tx.tabla(schema.PRODUCTOS)
        _producto(productos, sku)
        otros = productos[(productos["codigo_barras"] == codigo) & (productos["sku"] != sku)]
        if not otros.empty:
            o = otros.iloc[0]
            raise InventarioError(f"El código {codigo} ya es de «{etiqueta(o['nombre'], o['presentacion'])}».")
        productos.loc[productos["sku"] == sku, "codigo_barras"] = codigo
        tx.reemplazar(schema.PRODUCTOS, productos)


@dataclass
class ResultadoCarga:
    creados: int
    actualizados: int
    stock_cambiado: int


_CAMPOS_CARGA = ("categoria", "unidades_paquete", "precio_venta", "precio_paquete", "costo", "stock_minimo")


def cargar_catalogo(store: Store, filas: list[dict], ahora: datetime | None = None, *,
                    rol: str) -> ResultadoCarga:
    """Carga masiva que crea los productos nuevos y ACTUALIZA los que ya existen.

    Un producto existe si coincide el código de barras o, si no, el nombre + presentación
    (sin tildes ni mayúsculas). En los existentes se reemplazan categoría, precios, costo,
    mínimo y paquete; el código solo si la fila trae uno. `stock_inicial` vacío (None) deja
    el stock como está; un número lo deja en ese conteo con un movimiento de ajuste.
    Todo va en UNA transacción: o entra todo o nada.
    """
    requerir(rol, GESTIONAR_INVENTARIO)
    ahora = ahora or now_utc()
    if not filas:
        raise InventarioError("No hay productos para cargar.")
    creados = actualizados = cambiados = 0
    with store.transaction(f"Carga masiva de {len(filas)} productos") as tx:
        vistos: set[str] = set()
        for k, f in enumerate(filas, start=1):
            nombre = limpiar(f.get("nombre", ""), 120)
            presentacion = limpiar(f.get("presentacion", ""), 40)
            clave = normalizar(f"{nombre} {presentacion}")
            if clave in vistos:
                raise InventarioError(f"Producto {k} ({nombre}): está repetido en el archivo.")
            vistos.add(clave)
            try:
                sku = _buscar_existente(tx.tabla(schema.PRODUCTOS), limpiar(f.get("codigo_barras", ""), 40), clave)
                stock_txt = f.get("stock_inicial")
                if sku is None:
                    datos = {c: f[c] for c in ("categoria", "precio_venta", "costo", "stock_minimo", "unidades_paquete",
                                               "precio_paquete")}
                    _agregar_producto(
                        tx,
                        ProductoNuevo(nombre=nombre, presentacion=presentacion,
                                      codigo_barras=f.get("codigo_barras", ""),
                                      stock_inicial=int(stock_txt or 0), **datos),
                        ahora,
                    )
                    creados += 1
                    continue
                _actualizar_desde_carga(tx, sku, f)
                actualizados += 1
                if stock_txt is not None and _fijar_stock(tx, sku, int(stock_txt), ahora):
                    cambiados += 1
            except InventarioError as exc:
                raise InventarioError(f"Producto {k} ({nombre}): {exc}") from exc
        cfg = tx.tabla(schema.CONFIG)
        tx.reemplazar(schema.CONFIG, cfg[cfg["clave"] != CLAVE_PRECIOS_EJEMPLO])
    return ResultadoCarga(creados, actualizados, cambiados)


CLAVE_PRECIOS_EJEMPLO = "catalogo.precios_de_ejemplo"


def _buscar_existente(productos: pd.DataFrame, codigo: str, clave: str) -> str | None:
    claves = (productos["nombre"] + " " + productos["presentacion"]).map(normalizar)
    por_nombre = productos[claves == clave]
    sku_nombre = str(por_nombre.iloc[0]["sku"]) if not por_nombre.empty else None
    if codigo:
        por_codigo = productos[productos["codigo_barras"] == codigo]
        if not por_codigo.empty:
            otro = por_codigo.iloc[0]
            if sku_nombre is not None and sku_nombre != otro["sku"]:
                # Nombre de un producto y código de otro: no se adivina cuál corregir.
                raise InventarioError(f"El código {codigo} ya es de «{etiqueta(otro['nombre'], otro['presentacion'])}».")
            return str(otro["sku"])
    return sku_nombre


def _actualizar_desde_carga(tx: Transaccion, sku: str, f: dict) -> None:
    productos = tx.tabla(schema.PRODUCTOS)
    i = productos.index[productos["sku"] == sku][0]
    _validar_enteros(**{c: f[c] for c in _CAMPOS_CARGA if c != "categoria"})
    if f["precio_venta"] <= 0:
        raise InventarioError("El precio de venta debe ser mayor que cero.")
    if f["unidades_paquete"] < 1:
        raise InventarioError("Las unidades por paquete deben ser 1 o más.")
    if f["unidades_paquete"] > 1 and f["precio_paquete"] <= 0:
        raise InventarioError("Si el producto se vende por paquete, ponga el precio del paquete.")
    codigo = limpiar(f.get("codigo_barras", ""), 40)
    if codigo:
        otros = productos[(productos["codigo_barras"] == codigo) & (productos["sku"] != sku)]
        if not otros.empty:
            raise InventarioError(f"El código {codigo} ya es de «{otros.iloc[0]['nombre']}».")
        productos.at[i, "codigo_barras"] = codigo
    productos.at[i, "categoria"] = limpiar(f["categoria"], 40) or "Otros"
    for c in _CAMPOS_CARGA[1:]:
        productos.at[i, c] = int(f[c])
    if int(f["unidades_paquete"]) == 1:
        productos.at[i, "precio_paquete"] = 0
    productos.at[i, "activo"] = 1
    tx.reemplazar(schema.PRODUCTOS, productos)


def _fijar_stock(tx: Transaccion, sku: str, contado: int, ahora: datetime) -> bool:
    _validar_enteros(stock_inicial=contado)
    movs = tx.tabla(schema.MOVIMIENTOS)
    stock = stock_por_sku(movs).get(sku, 0)
    diferencia = contado - stock
    if diferencia == 0:
        return False
    costo = int(tx.tabla(schema.PRODUCTOS).loc[lambda d: d["sku"] == sku, "costo"].iloc[0])
    tiene_historia = bool((movs["sku"] == sku).any())
    tipo, nota = ("ajuste", "Conteo de la carga masiva") if tiene_historia else ("inicial", "Stock inicial")
    tx.agregar(schema.MOVIMIENTOS, [_mov(tx, sku, tipo, diferencia, costo, "", nota, ahora)])
    return True


# ------------------------------------------------------------ movimientos
@dataclass(frozen=True)
class LineaEntrada:
    sku: str
    unidades: int
    costo_unitario: int


def registrar_entrada(
    store: Store,
    sku: str,
    unidades: int,
    costo_unitario: int,
    nota: str = "",
    ahora: datetime | None = None,
    *,
    rol: str,
) -> None:
    """Entrada de mercancía (compra al proveedor). Actualiza el costo promedio ponderado."""
    registrar_entradas(store, [LineaEntrada(sku, unidades, costo_unitario)], nota, ahora, rol=rol)


def registrar_entradas(
    store: Store,
    lineas: list[LineaEntrada],
    nota: str = "",
    ahora: datetime | None = None,
    *,
    rol: str,
) -> int:
    """Una factura del proveedor con varios productos, en UNA transacción: entra todo o nada.

    Cada línea actualiza el costo promedio ponderado de su producto. Devuelve las unidades que entraron.
    """
    requerir(rol, GESTIONAR_INVENTARIO)
    ahora = ahora or now_utc()
    if not lineas:
        raise InventarioError("La entrada no tiene productos.")
    for k, linea in enumerate(lineas, start=1):
        try:
            _validar_enteros(unidades=linea.unidades, costo_unitario=linea.costo_unitario)
        except InventarioError as exc:
            raise InventarioError(f"Línea {k}: {exc}") from exc
        if linea.unidades == 0:
            raise InventarioError(f"Línea {k}: la cantidad debe ser mayor que cero.")
    nota = limpiar(nota)
    titulo = (f"Entrada de mercancía {lineas[0].sku} +{lineas[0].unidades}" if len(lineas) == 1
              else f"Entrada de mercancía: {len(lineas)} productos")
    with store.transaction(titulo) as tx:
        for k, linea in enumerate(lineas, start=1):
            productos = tx.tabla(schema.PRODUCTOS)
            try:
                prod = _producto(productos, linea.sku)
            except InventarioError as exc:
                raise InventarioError(f"Línea {k}: {exc}") from exc
            stock = max(stock_por_sku(tx.tabla(schema.MOVIMIENTOS)).get(linea.sku, 0), 0)
            total = stock + linea.unidades
            nuevo_costo = round_half_up_pesos((stock * int(prod["costo"]) + linea.unidades * linea.costo_unitario)
                                              / total)
            productos.loc[productos["sku"] == linea.sku, "costo"] = nuevo_costo
            tx.reemplazar(schema.PRODUCTOS, productos)
            tx.agregar(schema.MOVIMIENTOS,
                       [_mov(tx, linea.sku, "entrada", linea.unidades, linea.costo_unitario, "", nota, ahora)])
    return sum(linea.unidades for linea in lineas)


def ajustar_stock(
    store: Store, sku: str, stock_contado: int, motivo: str, ahora: datetime | None = None, *, rol: str
) -> int:
    """Ajuste por conteo físico (rotura, merma, error). Devuelve la diferencia aplicada."""
    requerir(rol, GESTIONAR_INVENTARIO)
    ahora = ahora or now_utc()
    _validar_enteros(stock_contado=stock_contado)
    motivo = limpiar(motivo)
    if not motivo:
        raise InventarioError("Escriba el motivo del ajuste (por ejemplo: botella rota).")
    with store.transaction(f"Ajuste de stock {sku}") as tx:
        prod = _producto(tx.tabla(schema.PRODUCTOS), sku)
        stock = stock_por_sku(tx.tabla(schema.MOVIMIENTOS)).get(sku, 0)
        diferencia = stock_contado - stock
        if diferencia == 0:
            raise InventarioError("El conteo es igual al stock del sistema; no hay nada que ajustar.")
        tx.agregar(
            schema.MOVIMIENTOS,
            [_mov(tx, sku, "ajuste", diferencia, int(prod["costo"]), "", motivo, ahora)],
        )
    return diferencia


# ------------------------------------------------------------------ vistas
def tabla_inventario(productos: pd.DataFrame, movimientos: pd.DataFrame, solo_activos: bool = True) -> pd.DataFrame:
    stock = stock_por_sku(movimientos)
    df = productos.copy()
    if solo_activos:
        df = df[df["activo"] == 1]
    df["stock"] = df["sku"].map(lambda s: stock.get(s, 0)).astype("int64")
    df["valor_costo"] = (df["stock"] * df["costo"]).astype("int64")
    df["margen_pct"] = [
        (int(round((pv - c) * 100 / pv)) if pv else 0) for pv, c in zip(df["precio_venta"], df["costo"], strict=True)
    ]
    df["estado"] = [
        "Agotado" if s <= 0 else ("Bajo mínimo" if s <= m else "OK") for s, m in zip(df["stock"], df["stock_minimo"], strict=True)
    ]
    return df.reset_index(drop=True)


# Con más de esta parte del catálogo en cero, lo más probable es que falte contar, no que esté agotado.
PARTE_AGOTADOS_PARA_CONTAR = 0.25


@dataclass(frozen=True)
class ResumenAgotados:
    """Agotados en pocas líneas: cuántos, en qué categorías y cuáles se están vendiendo (los urgentes)."""

    total: int
    activos: int
    por_categoria: list[tuple[str, int]]  # de la que más tiene a la que menos
    urgentes: list[tuple[str, int]]  # (producto, unidades vendidas en el periodo), los más vendidos primero
    dias: int

    @property
    def parece_sin_contar(self) -> bool:
        return self.activos > 0 and self.total / self.activos > PARTE_AGOTADOS_PARA_CONTAR


def resumen_agotados(
    inv: pd.DataFrame, movimientos: pd.DataFrame, ahora: datetime | None = None, dias: int = 30, limite: int = 6
) -> ResumenAgotados:
    """Resume los productos activos con stock 0 de `tabla_inventario` (para la pantalla Hoy)."""
    agotados = inv[inv["estado"] == "Agotado"]
    cats = agotados["categoria"].fillna("").replace("", "Sin categoría").value_counts()
    por_categoria = sorted(((str(c), int(n)) for c, n in cats.items()), key=lambda x: (-x[1], x[0]))
    desde = (local_date(ahora or now_utc()) - timedelta(days=dias)).isoformat()
    ventas = movimientos[(movimientos["tipo"].isin(["venta", "anulacion"])) & (movimientos["fecha_local"] >= desde)
                         & (movimientos["sku"].isin(agotados["sku"]))]
    vendidas = (-ventas.groupby("sku")["cantidad"].sum()) if not ventas.empty else pd.Series(dtype="int64")
    vendidas = vendidas[vendidas > 0]
    nombres = {r.sku: etiqueta(r.nombre, r.presentacion) for r in agotados.itertuples()}
    urgentes = sorted(((nombres[s], int(n)) for s, n in vendidas.items()), key=lambda x: (-x[1], x[0]))[:limite]
    return ResumenAgotados(total=len(agotados), activos=len(inv), por_categoria=por_categoria, urgentes=urgentes,
                           dias=dias)


def buscar(productos: pd.DataFrame, consulta: str, limite: int = 12) -> pd.DataFrame:
    """Código de barras exacto primero; si no, todas las palabras en nombre/categoría/presentación."""
    q = str(consulta or "").strip()
    activos = productos[productos["activo"] == 1]
    if not q:
        return activos.head(0)
    exacto = activos[(activos["codigo_barras"] == q) | (activos["sku"].str.upper() == q.upper())]
    if not exacto.empty:
        return exacto
    palabras = normalizar(q).split()
    texto = (activos["nombre"] + " " + activos["categoria"] + " " + activos["presentacion"]).map(normalizar)
    mascara = texto.map(lambda t: all(p in t for p in palabras))
    return activos[mascara].head(limite)


def pedido_sugerido(
    productos: pd.DataFrame,
    movimientos: pd.DataFrame,
    ahora: datetime | None = None,
    dias_historia: int = 14,
    dias_cobertura: int = 7,
) -> pd.DataFrame:
    """Qué pedir: objetivo = stock mínimo + venta diaria promedio × días de cobertura."""
    ahora = ahora or now_utc()
    inv = tabla_inventario(productos, movimientos)
    hoy = local_date(ahora)
    desde = (hoy - timedelta(days=dias_historia)).isoformat()
    ventas = movimientos[(movimientos["tipo"].isin(["venta", "anulacion"])) & (movimientos["fecha_local"] >= desde)]
    vendidas = (-ventas.groupby("sku")["cantidad"].sum()).to_dict() if not ventas.empty else {}
    filas = []
    for _, r in inv.iterrows():
        prom = max(vendidas.get(r["sku"], 0), 0) / dias_historia
        objetivo = int(r["stock_minimo"]) + math.ceil(prom * dias_cobertura)
        sugerido = max(objetivo - int(r["stock"]), 0)
        if sugerido > 0 and (int(r["stock"]) <= int(r["stock_minimo"]) or prom > 0):
            paquetes = math.ceil(sugerido / int(r["unidades_paquete"])) if int(r["unidades_paquete"]) > 1 else 0
            filas.append(
                {
                    "sku": r["sku"],
                    "nombre": etiqueta(r["nombre"], r["presentacion"]),
                    "categoria": r["categoria"],
                    "stock": int(r["stock"]),
                    "stock_minimo": int(r["stock_minimo"]),
                    "venta_diaria": round(prom, 1),
                    "pedir_unidades": sugerido,
                    "pedir_paquetes": paquetes,
                    "costo_estimado": sugerido * int(r["costo"]),
                }
            )
    cols = [
        "sku",
        "nombre",
        "categoria",
        "stock",
        "stock_minimo",
        "venta_diaria",
        "pedir_unidades",
        "pedir_paquetes",
        "costo_estimado",
    ]
    df = pd.DataFrame(filas, columns=cols)
    return df.sort_values(["stock", "venta_diaria"], ascending=[True, False]).reset_index(drop=True)
