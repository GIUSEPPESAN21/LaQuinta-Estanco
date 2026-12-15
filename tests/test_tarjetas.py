"""Tarjetas y listas que reemplazan las tablas: HTML seguro, cifras exactas y flujos de pantalla."""
from __future__ import annotations

from streamlit.testing.v1 import AppTest

from core.money import format_cop
from views import tarjetas as tj
from views.tarjetas import Fila, Tarjeta, html_fila, html_tarjeta

from .test_ui import _PLANTILLA


def test_escapa_html_y_signo_pesos():
    h = html_tarjeta(Tarjeta("<b>Ron</b> & Co", "Botella", datos=[("Precio", "$ 52.000")]))
    assert "<b>Ron</b>" not in h
    assert "&lt;b&gt;Ron&lt;/b&gt; &amp; Co" in h
    assert "$" not in h and "&#36; 52.000" in h


def test_tarjeta_tiene_cifra_etiquetas_y_datos():
    h = html_tarjeta(Tarjeta("Aguardiente", "Licores · LQ-0001", etiquetas=[("Agotado", tj.tono("Agotado"))],
                             cifra=("en stock", 0), datos=[("Costo", format_cop(31000))], nota="Código LQ-0001"))
    assert 'class="lq-et lq-et-peligro"' in h
    assert '<div class="lq-tj-cifra"><b>0</b><span>en stock</span></div>' in h
    assert "<dt>Costo</dt>" in h and format_cop(31000).replace("$", "&#36;") in h
    assert "lq-tj-nota" in h
    assert "\n" not in h  # en una sola línea: Streamlit no lo vuelve bloque de código


def test_tonos_de_estado():
    assert tj.tono("OK") == tj.OK
    assert tj.tono("Se agota pronto") == tj.AVISO
    assert tj.tono("Vende a pérdida") == tj.PELIGRO
    assert tj.tono("algo raro") == tj.NEUTRO
    assert 'lq-et-neutro' in html_fila(Fila("x", etiqueta=("y", "color-inventado")))


def test_fila_y_ayudas():
    h = html_fila(Fila("Ron", "2 und.", "$ 10.000", "utilidad $ 3.000"))
    assert h.startswith('<div class="lq-fl">') and "lq-fl-val" in h
    assert "lq-fl-val" not in html_fila(Fila("Solo nombre"))
    assert tj.fecha_corta("2026-12-13") == "13/12/2026"
    assert tj.fecha_corta("") == "" and tj.fecha_corta("ayer") == "ayer"
    assert tj.decimal1(2.25) in ("2,2", "2,3") and tj.decimal1("x") == "x"
    assert tj.unidades(1, "día", "días") == "1 día" and tj.unidades(3, "día", "días") == "3 días"


def test_tarjeta_pedido_usa_los_mismos_pesos():
    r = {"sku": "LQ-1", "nombre": "Cerveza", "categoria": "Cervezas", "stock": 0, "stock_minimo": 6,
         "venta_diaria": 3.5, "pedir_unidades": 30, "pedir_paquetes": 5, "costo_estimado": 75000}
    t = tj.tarjeta_pedido(r, lambda v: format_cop(int(v)))
    assert t.cifra == ("pedir", "30 und.")
    assert ("Costo aprox.", format_cop(75000)) in t.datos
    assert t.etiquetas == [("Agotado", tj.PELIGRO)]


def _app(modulo: str, rol: str = "admin") -> AppTest:
    at = AppTest.from_string(_PLANTILLA.format(modulo=modulo).replace(
        "en_la_nube=False)", f"en_la_nube=False, rol='{rol}')"), default_timeout=90)
    at.run()
    assert not at.exception, at.exception
    return at


def _html(at: AppTest) -> str:
    return "".join(m.value for m in at.markdown)


def test_ninguna_pantalla_usa_tablas():
    for modulo in ("inicio", "inventario", "ventas", "caja", "reportes", "centro", "usuarios"):
        at = _app(modulo, "maestro" if modulo == "usuarios" else "admin")
        assert not at.dataframe, modulo
        assert not at.get("arrow_data_frame"), modulo


def test_existencias_en_tarjetas_con_ver_mas():
    at = _app("inventario")
    assert "lq-rejilla" in _html(at)
    ver = next(b for b in at.button if b.label.startswith("Ver 12 más"))
    antes = _html(at).count('class="lq-tj"')
    ver.click().run()
    assert not at.exception, at.exception
    assert _html(at).count('class="lq-tj"') > antes


def test_ventas_en_cajas_y_detalle():
    at = _app("ventas")
    assert any(b.label == "Ver" for b in at.button)
    assert "V-" in _html(at)


def test_toma_de_inventario_con_cajas():
    at = _app("inventario")
    at.session_state["inv_tab"] = "Conteo"
    at.run()
    casilla = next(n for n in at.number_input if n.label == "Contado")
    sku = casilla.key.removeprefix("toma_")
    casilla.set_value(casilla.value + 2).run()
    assert not at.exception, at.exception
    assert at.session_state["toma_contados"] == {sku: casilla.value}
    assert any(b.label.startswith("Guardar 1 ajustes") for b in at.button)
    assert "Sobran 2" in _html(at)


def test_anular_desde_el_detalle_de_la_venta():
    at = _app("ventas")
    ver = next(b for b in at.button if b.label == "Ver")
    vid = int(ver.key.removeprefix("ver_venta_"))
    ver.click().run()
    assert not at.exception, at.exception
    motivo = next(t for t in at.text_input if t.label == "Motivo")
    motivo.input("se registró dos veces")
    next(b for b in at.button if b.label == "Anular").click().run()
    assert not at.exception, at.exception
    ventas = at.session_state["store"].tabla("ventas")
    assert ventas.loc[ventas["id"] == vid, "estado"].iloc[0] == "anulada"
