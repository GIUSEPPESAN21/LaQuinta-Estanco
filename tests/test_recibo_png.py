"""Recibo en imagen PNG para WhatsApp."""
from __future__ import annotations

from io import BytesIO

import pandas as pd
import pytest
from PIL import Image

from core import config
from core.recibo_png import _fuente, generar_png, lineas_recibo, nombre_archivo
from core.ventas import Linea


def _venta(**cambios) -> dict:
    v = dict(id=128, fecha_local="2026-12-15", hora_local="18:42", subtotal=128500, descuento=3500, total=125000,
             medio_pago="Efectivo", recibido=150000, cambio=25000, estado="activa", vendedor="camila")
    v.update(cambios)
    return v


def _items() -> pd.DataFrame:
    return pd.DataFrame([
        {"venta_id": 128, "cantidad": 1, "modo": "paquete", "nombre": "Águila Botella retornable 330 ml (canasta x30)",
         "total_linea": 85000},
        {"venta_id": 128, "cantidad": 2, "modo": "unidad", "nombre": "Aguardiente Blanco del Valle Media 375 ml",
         "total_linea": 29000},
        {"venta_id": 128, "cantidad": 3, "modo": "unidad", "nombre": "Hielo en bolsa 2 kg", "total_linea": 12000},
    ])


def _imagen(png: bytes) -> Image.Image:
    return Image.open(BytesIO(png))


def test_genera_png_valido_y_de_ancho_fijo():
    png = generar_png(_venta(), _items(), dict(config.DEFAULTS))
    assert png[:8] == b"\x89PNG\r\n\x1a\n"
    img = _imagen(png)
    assert img.format == "PNG"
    assert img.width == 900
    assert 900 < img.height < 2000


def test_mas_productos_hacen_el_recibo_mas_largo():
    cfg = dict(config.DEFAULTS)
    corto = _imagen(generar_png(_venta(), _items().head(1), cfg))
    largo = _imagen(generar_png(_venta(), pd.concat([_items()] * 4), cfg))
    assert largo.height > corto.height + 300


def test_lineas_en_pesos_enteros_y_unidad_correcta():
    lineas = lineas_recibo(_items())
    assert [x.unidad for x in lineas] == ["paq.", "und.", "und."]
    assert [x.unitario for x in lineas] == [85000, 14500, 4000]
    assert all(isinstance(x.total, int) and isinstance(x.unitario, int) for x in lineas)


def test_acepta_lineas_del_carrito():
    lineas = [Linea(sku="A", nombre="Poker Lata", modo="unidad", cantidad=2, unidades=2, precio_unitario=3500,
                    total_linea=7000, costo_linea=0)]
    out = lineas_recibo(lineas)
    assert out[0].unitario == 3500 and out[0].total == 7000


def test_venta_anulada_lleva_sello_rojo():
    cfg = dict(config.DEFAULTS)
    activa = _imagen(generar_png(_venta(medio_pago="Nequi"), _items(), cfg)).convert("RGB")
    anulada = _imagen(generar_png(_venta(medio_pago="Nequi", estado="anulada"), _items(), cfg)).convert("RGB")

    def rojos(img: Image.Image) -> int:
        return sum(n for n, (r, g, b) in img.getcolors(maxcolors=1 << 24) if r > 180 and g < 110 and b < 110)

    assert rojos(anulada) > rojos(activa) + 1000


def test_datos_opcionales_del_negocio_no_rompen():
    cfg = dict(config.DEFAULTS, **{"negocio.nit": "900123456-7", "negocio.whatsapp": "573000000000",
                                   "recibo.mensaje": "", "negocio.nombre": ""})
    png = generar_png(_venta(descuento=0, total=128500, medio_pago="Daviplata", vendedor=""), _items(), cfg)
    assert _imagen(png).width == 900


def test_nombre_de_archivo():
    assert nombre_archivo(_venta()) == "recibo-V-128.png"


@pytest.mark.parametrize("tipo", ["titulo", "normal", "medio", "negrita"])
def test_fuentes_de_la_app_cargan(tipo):
    f = _fuente(tipo, 20)
    assert hasattr(f, "getbbox")


def test_logo_completo_de_sava_en_el_recibo():
    from core.recibo_png import _logo_sava

    logo = _logo_sava(46)
    assert logo is not None and logo.height == 46 and logo.width > 120  # colibrí y letras completos


def test_imagen_liviana_para_enviar_rapido():
    png = generar_png(_venta(), _items(), dict(config.DEFAULTS))
    assert len(png) < 60_000
