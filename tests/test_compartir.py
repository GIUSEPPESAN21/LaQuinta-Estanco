"""Botón que envía el recibo PNG a WhatsApp desde el navegador (gratis)."""
from __future__ import annotations

import base64

from core.compartir import TEXTO_BOTON, html_boton

PNG = b"\x89PNG\r\n\x1a\nfalso"


def test_lleva_la_imagen_y_el_boton():
    html = html_boton(PNG, "recibo-V-7.png", "Venta V-7", "https://wa.me/573001234567?text=x", "vender-7")
    assert base64.b64encode(PNG).decode() in html
    assert TEXTO_BOTON in html and 'id="lq-wa-vender-7"' in html
    assert "navigator.share" in html and "ClipboardItem" in html and "download" in html
    assert '"recibo-V-7.png"' in html and "https://wa.me/573001234567?text=x" in html


def test_texto_no_rompe_el_script():
    html = html_boton(PNG, "r.png", 'Cliente </script><script>alert(1)</script> "x"', "https://wa.me/", "k")
    assert html.count("</script>") == 1
    assert "<\\/script>" in html


def test_clave_rara_queda_como_id_seguro():
    html = html_boton(PNG, "r.png", "t", "https://wa.me/", 'Ventas "1"<b>')
    assert 'id="lq-wa-ventas1b"' in html
    assert html_boton(PNG, "r.png", "t", "https://wa.me/", "").count('id="lq-wa-recibo"') == 1
