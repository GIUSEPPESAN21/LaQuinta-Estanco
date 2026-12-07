"""Informe en PDF de ventas, inventario y pedido sugerido."""
from __future__ import annotations

from datetime import date

import pandas as pd
from fpdf import FPDF

from core.analisis import Kpis
from core.money import format_cop

AZUL = (30, 54, 96)  # azul SAVA #1E3660
GRIS = (90, 90, 90)


def _t(texto: object) -> str:
    """Las fuentes base del PDF usan latin-1: tildes y ñ sí, emojis y rayas largas no."""
    s = str(texto).replace("—", "-").replace("–", "-").replace("•", "-").replace("’", "'")
    return s.encode("latin-1", "replace").decode("latin-1")


class _PDF(FPDF):
    def __init__(self, negocio: str) -> None:
        super().__init__(orientation="P", unit="mm", format="Letter")
        self.negocio = negocio
        self.set_auto_page_break(auto=True, margin=15)

    def header(self) -> None:
        self.set_font("Helvetica", "B", 15)
        self.set_text_color(*AZUL)
        self.cell(0, 8, _t(self.negocio), new_x="LMARGIN", new_y="NEXT")
        self.set_draw_color(*AZUL)
        self.line(self.l_margin, self.get_y(), self.w - self.r_margin, self.get_y())
        self.ln(3)

    def footer(self) -> None:
        self.set_y(-12)
        self.set_font("Helvetica", "", 8)
        self.set_text_color(*GRIS)
        self.cell(0, 5, _t(f"Hecho con SAVA Stock · SAVA Software · página {self.page_no()}"), align="C")


def _titulo(pdf: _PDF, texto: str) -> None:
    pdf.ln(2)
    pdf.set_font("Helvetica", "B", 12)
    pdf.set_text_color(*AZUL)
    pdf.cell(0, 7, _t(texto), new_x="LMARGIN", new_y="NEXT")
    pdf.set_text_color(0, 0, 0)


def _tabla(pdf: _PDF, df: pd.DataFrame, columnas: list[tuple[str, str, int, str]]) -> None:
    """columnas: (campo, encabezado, ancho_mm, tipo) con tipo 'txt' | 'int' | 'cop'."""
    pdf.set_font("Helvetica", "B", 9)
    pdf.set_fill_color(*AZUL)
    pdf.set_text_color(255, 255, 255)
    for _, enc, ancho, tipo in columnas:
        pdf.cell(ancho, 6, _t(enc), border=0, fill=True, align="L" if tipo == "txt" else "R")
    pdf.ln()
    pdf.set_font("Helvetica", "", 9)
    pdf.set_text_color(0, 0, 0)
    if df.empty:
        pdf.cell(0, 6, "Sin datos.", new_x="LMARGIN", new_y="NEXT")
        return
    for k, fila in enumerate(df.itertuples(index=False)):
        pdf.set_fill_color(242, 245, 250) if k % 2 == 0 else pdf.set_fill_color(255, 255, 255)
        for campo, _, ancho, tipo in columnas:
            v = getattr(fila, campo)
            if tipo == "cop":
                txt, al = format_cop(int(v)), "R"
            elif tipo == "int":
                txt, al = f"{int(v):,}".replace(",", "."), "R"
            else:
                txt, al = str(v)[:48], "L"
            pdf.cell(ancho, 6, _t(txt), fill=True, align=al)
        pdf.ln()


def generar(
    negocio: str,
    desde: date,
    hasta: date,
    k: Kpis,
    top: pd.DataFrame,
    cats: pd.DataFrame,
    medios: pd.DataFrame,
    pedido: pd.DataFrame,
    resumen: str,
    generado_local: str,
) -> bytes:
    pdf = _PDF(negocio)
    pdf.add_page()
    pdf.set_font("Helvetica", "", 10)
    pdf.set_text_color(*GRIS)
    pdf.cell(
        0, 6, _t(f"Informe de ventas e inventario · {desde:%d/%m/%Y} a {hasta:%d/%m/%Y} · generado {generado_local}"),
        new_x="LMARGIN", new_y="NEXT",
    )
    pdf.set_text_color(0, 0, 0)

    _titulo(pdf, "Indicadores")
    datos = [
        ("Ventas", format_cop(k.ventas)),
        ("Número de ventas", str(k.num_ventas)),
        ("Ticket promedio", format_cop(k.ticket_promedio)),
        ("Utilidad bruta", f"{format_cop(k.utilidad_bruta)} ({k.margen})"),
        ("Descuentos dados", format_cop(k.descuentos)),
        ("Unidades vendidas", str(k.unidades)),
    ]
    pdf.set_font("Helvetica", "", 10)
    for etiqueta, valor in datos:
        pdf.cell(60, 6, _t(etiqueta))
        pdf.set_font("Helvetica", "B", 10)
        pdf.cell(0, 6, _t(valor), new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("Helvetica", "", 10)

    _titulo(pdf, "Resumen")
    pdf.set_font("Helvetica", "", 10)
    pdf.multi_cell(0, 5, _t(resumen))

    _titulo(pdf, "Productos más vendidos")
    _tabla(pdf, top, [("nombre", "Producto", 95, "txt"), ("unidades", "Unidades", 25, "int"),
                      ("ventas", "Ventas", 35, "cop"), ("utilidad", "Utilidad", 35, "cop")])
    _titulo(pdf, "Ventas por categoría")
    _tabla(pdf, cats, [("categoria", "Categoría", 95, "txt"), ("unidades", "Unidades", 25, "int"),
                       ("ventas", "Ventas", 35, "cop")])
    _titulo(pdf, "Ventas por medio de pago")
    _tabla(pdf, medios, [("medio_pago", "Medio de pago", 95, "txt"), ("num", "Ventas", 25, "int"),
                         ("ventas", "Valor", 35, "cop")])
    _titulo(pdf, "Qué pedir al proveedor")
    _tabla(pdf, pedido, [("nombre", "Producto", 85, "txt"), ("stock", "Stock", 18, "int"),
                         ("stock_minimo", "Mínimo", 18, "int"), ("pedir_unidades", "Pedir", 18, "int"),
                         ("costo_estimado", "Costo aprox.", 40, "cop")])
    pdf.ln(4)
    pdf.set_font("Helvetica", "I", 8)
    pdf.set_text_color(*GRIS)
    pdf.multi_cell(0, 4, _t("Este informe es interno. SAVA no emite factura electrónica DIAN; "
                            "las facturas se emiten con el facturador del negocio."))
    return bytes(pdf.output())
