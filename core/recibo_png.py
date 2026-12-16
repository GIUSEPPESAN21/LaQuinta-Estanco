"""Recibo de venta como imagen PNG, lista para mandar por WhatsApp.

El cliente del estanco pidió el recibo como imagen (no como texto) y con
estructura de comprobante profesional: datos del negocio, número, fecha,
detalle con cantidad, valor unitario y total, forma de pago y pie.

- SAVA no emite factura electrónica DIAN: la imagen lo dice en el pie.
- Dinero siempre en pesos enteros (``format_cop``); nada de ``float``.
- La fecha y la hora son las de la venta (ya en hora de Bogotá); aquí no se
  consulta el reloj.
- Sin Streamlit: la vista solo pide los bytes y los ofrece para descargar.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from io import BytesIO
from pathlib import Path

import pandas as pd
from PIL import Image, ImageDraw, ImageFont

from core.money import format_cop

ANCHO = 900
MARGEN = 56
AZUL = (30, 54, 96)  # azul SAVA #1E3660
AZUL_VIVO = (29, 78, 216)
TINTA = (17, 24, 39)
GRIS = (100, 110, 125)
LINEA = (222, 226, 232)
FONDO_SUAVE = (243, 246, 251)
ROJO = (200, 30, 30)

_FUENTES = Path(__file__).resolve().parent.parent / "static" / "fuentes"
_LOGO_SAVA = Path(__file__).resolve().parent.parent / "assets" / "sava-oscuro.png"


@dataclass(frozen=True)
class LineaRecibo:
    cantidad: int
    unidad: str
    descripcion: str
    unitario: int
    total: int


def _peso(valor: object) -> int:
    """Pesos enteros desde lo que venga de la tabla (int, numpy int, '1200')."""
    return int(str(valor).split(".")[0]) if not isinstance(valor, int) else valor


def lineas_recibo(lineas: list | pd.DataFrame) -> list[LineaRecibo]:
    """Normaliza los ítems de la venta (tabla o lista de ``Linea``) a líneas del recibo."""
    filas = lineas.to_dict("records") if isinstance(lineas, pd.DataFrame) else [x.__dict__ for x in lineas]
    out: list[LineaRecibo] = []
    for f in filas:
        cant = _peso(f["cantidad"])
        total = _peso(f["total_linea"])
        paquete = str(f.get("modo", "unidad")) == "paquete"
        unitario = total // cant if cant else total
        out.append(LineaRecibo(cant, "paq." if paquete else "und.", str(f["nombre"]), unitario, total))
    return out


@lru_cache(maxsize=16)
def _fuente(tipo: str, tam: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """Inter (texto) y Poppins (títulos), las mismas de la app; si faltan, la fuente básica."""
    try:
        if tipo == "titulo":
            return ImageFont.truetype(str(_FUENTES / "poppins-700-latin.woff2"), tam)
        f = ImageFont.truetype(str(_FUENTES / "inter-latin.woff2"), tam)
        f.set_variation_by_name({"normal": "Regular", "medio": "Medium", "negrita": "Bold"}[tipo])
        return f
    except (OSError, KeyError, ValueError):
        return ImageFont.load_default(tam)


def _ancho(d: ImageDraw.ImageDraw, texto: str, fuente) -> int:
    return int(d.textlength(texto, font=fuente))


def _partir(d: ImageDraw.ImageDraw, texto: str, fuente, ancho_max: int) -> list[str]:
    """Parte un texto en renglones que quepan en ``ancho_max`` píxeles."""
    renglones: list[str] = []
    actual = ""
    for palabra in str(texto).split():
        prueba = f"{actual} {palabra}".strip()
        if _ancho(d, prueba, fuente) <= ancho_max or not actual:
            actual = prueba
        else:
            renglones.append(actual)
            actual = palabra
    if actual:
        renglones.append(actual)
    return renglones or [""]


def _fecha(venta: dict) -> str:
    f = str(venta["fecha_local"])
    return f"{f[8:10]}/{f[5:7]}/{f[0:4]} · {venta.get('hora_local', '')}".strip(" ·")


COLORES_PNG = 64


def generar_png(venta: dict, lineas: list | pd.DataFrame, cfg: dict[str, str]) -> bytes:
    """Dibuja el comprobante de la venta y devuelve los bytes del PNG."""
    items = lineas_recibo(lineas)
    # Lienzo alto de sobra; al final se recorta a lo usado.
    alto_max = 1100 + 90 * len(items) + 400
    img = Image.new("RGB", (ANCHO, alto_max), "white")
    d = ImageDraw.Draw(img)
    centro = ANCHO // 2
    util = ANCHO - 2 * MARGEN

    titulo, normal, medio = _fuente("titulo", 44), _fuente("normal", 24), _fuente("medio", 24)
    pequena, pequena_m = _fuente("normal", 20), _fuente("medio", 20)

    # Franja superior de marca.
    d.rectangle([0, 0, ANCHO, 14], fill=AZUL_VIVO)
    y = 54

    # Datos del negocio, centrados.
    nombre = cfg.get("negocio.nombre") or "Mi negocio"
    for r in _partir(d, nombre.upper(), titulo, util):
        d.text((centro, y), r, font=titulo, fill=AZUL, anchor="mt")
        y += 56
    for dato in (
        cfg.get("negocio.direccion", ""),
        cfg.get("negocio.ciudad", ""),
        f"NIT/C.C. {cfg['negocio.nit']}" if cfg.get("negocio.nit") else "",
        f"WhatsApp {cfg['negocio.whatsapp']}" if cfg.get("negocio.whatsapp") else "",
    ):
        if dato:
            d.text((centro, y), dato, font=normal, fill=GRIS, anchor="mt")
            y += 34
    y += 22

    # Cuadro con el tipo de documento y el número.
    caja_alto = 104
    d.rounded_rectangle([MARGEN, y, ANCHO - MARGEN, y + caja_alto], radius=18, fill=FONDO_SUAVE)
    d.text((centro, y + 22), "COMPROBANTE DE VENTA", font=_fuente("negrita", 26), fill=AZUL, anchor="mt")
    d.text((centro, y + 62), f"N.° V-{int(venta['id'])}", font=_fuente("titulo", 30), fill=TINTA, anchor="mt")
    y += caja_alto + 30

    # Datos de la venta en dos columnas.
    datos = [("Fecha y hora", _fecha(venta)), ("Atendió", str(venta.get("vendedor") or "—")),
             ("Forma de pago", str(venta.get("medio_pago") or "—")), ("Artículos", str(sum(i.cantidad for i in items)))]
    col = util // 2
    for k, (etq, val) in enumerate(datos):
        x = MARGEN + (k % 2) * col
        fila_y = y + (k // 2) * 70
        d.text((x, fila_y), etq, font=pequena, fill=GRIS)
        d.text((x, fila_y + 26), val, font=medio, fill=TINTA)
    y += 2 * 70 + 18

    # Encabezado del detalle.
    x_cant, x_desc = MARGEN, MARGEN + 96
    x_total = ANCHO - MARGEN
    x_unit = x_total - 190
    # La descripción se parte antes de la columna del valor unitario (cabe hasta "$ 999.999").
    ancho_desc = x_unit - 150 - x_desc
    d.line([MARGEN, y, ANCHO - MARGEN, y], fill=TINTA, width=2)
    y += 14
    d.text((x_cant, y), "Cant.", font=pequena_m, fill=GRIS)
    d.text((x_desc, y), "Descripción", font=pequena_m, fill=GRIS)
    d.text((x_unit, y), "V. unit.", font=pequena_m, fill=GRIS, anchor="ra")
    d.text((x_total, y), "Total", font=pequena_m, fill=GRIS, anchor="ra")
    y += 36
    d.line([MARGEN, y, ANCHO - MARGEN, y], fill=LINEA, width=2)
    y += 16

    for it in items:
        renglones = _partir(d, it.descripcion, normal, ancho_desc)
        d.text((x_cant, y), f"{it.cantidad} {it.unidad}", font=medio, fill=TINTA)
        for k, r in enumerate(renglones):
            d.text((x_desc, y + k * 32), r, font=normal, fill=TINTA)
        alto_fila = max(1, len(renglones)) * 32
        # Valor unitario y total, alineados a la derecha en el último renglón.
        y_cifras = y + alto_fila - 32
        d.text((x_unit, y_cifras), format_cop(it.unitario), font=normal, fill=GRIS, anchor="ra")
        d.text((x_total, y_cifras), format_cop(it.total), font=medio, fill=TINTA, anchor="ra")
        y += alto_fila + 18
        d.line([MARGEN, y - 9, ANCHO - MARGEN, y - 9], fill=LINEA, width=1)
    y += 8

    # Totales.
    def total_fila(etq: str, val: str, fuente=normal, color=TINTA) -> None:
        nonlocal y
        d.text((x_unit - 150, y), etq, font=fuente, fill=GRIS if color == TINTA else color, anchor="ra")
        d.text((x_total, y), val, font=fuente, fill=color, anchor="ra")
        y += 38

    total_fila("Subtotal", format_cop(_peso(venta.get("subtotal", venta["total"]))))
    if _peso(venta.get("descuento", 0)):
        total_fila("Descuento", "-" + format_cop(_peso(venta["descuento"])))
    y += 6
    d.rounded_rectangle([x_unit - 330, y - 6, ANCHO - MARGEN, y + 62], radius=14, fill=AZUL)
    d.text((x_unit - 150, y + 28), "TOTAL", font=_fuente("negrita", 28), fill="white", anchor="rm")
    d.text((x_total - 18, y + 28), format_cop(_peso(venta["total"])), font=_fuente("titulo", 34),
           fill="white", anchor="rm")
    y += 86
    if str(venta.get("medio_pago")) == "Efectivo" and _peso(venta.get("recibido", 0)):
        total_fila("Recibido", format_cop(_peso(venta["recibido"])))
        total_fila("Cambio", format_cop(_peso(venta.get("cambio", 0))))

    # Pie.
    y += 24
    d.line([MARGEN, y, ANCHO - MARGEN, y], fill=LINEA, width=2)
    y += 26
    mensaje = cfg.get("recibo.mensaje", "")
    for r in _partir(d, mensaje, medio, util):
        if r:
            d.text((centro, y), r, font=medio, fill=TINTA, anchor="mt")
            y += 34
    y += 10
    for r in _partir(d, "Comprobante interno de venta. Documento no válido como factura electrónica.",
                     pequena, util):
        d.text((centro, y), r, font=pequena, fill=GRIS, anchor="mt")
        y += 28
    y += 14
    logo = _logo_sava(46)
    if logo is not None:
        img.paste(logo, (centro - logo.width // 2, y), logo)
        y += logo.height + 8
    d.text((centro, y), "Programa de SAVA Software", font=pequena, fill=GRIS, anchor="mt")
    y += 50

    if str(venta.get("estado")) == "anulada":
        _sello_anulada(img)

    img = img.crop((0, 0, ANCHO, y))
    # Paleta de 64 colores: se ve igual y pesa un tercio (unos 35 KB), así carga y se envía más rápido.
    img = img.quantize(colors=COLORES_PNG, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


@lru_cache(maxsize=4)
def _logo_sava(alto: int) -> Image.Image | None:
    """Logo completo de SAVA (colibrí y letras), a la altura pedida; ``None`` si no está el archivo."""
    try:
        logo = Image.open(_LOGO_SAVA).convert("RGBA")
    except OSError:
        return None
    return logo.resize((round(logo.width * alto / logo.height), alto), Image.LANCZOS)


def _sello_anulada(img: Image.Image) -> None:
    sello = Image.new("RGBA", (620, 150), (0, 0, 0, 0))
    ds = ImageDraw.Draw(sello)
    ds.rounded_rectangle([4, 4, 616, 146], radius=20, outline=ROJO + (200,), width=8)
    ds.text((310, 75), "ANULADA", font=_fuente("titulo", 84), fill=ROJO + (200,), anchor="mm")
    sello = sello.rotate(18, expand=True)
    img.paste(sello, ((ANCHO - sello.width) // 2, 420), sello)


def nombre_archivo(venta: dict) -> str:
    return f"recibo-V-{int(venta['id'])}.png"
