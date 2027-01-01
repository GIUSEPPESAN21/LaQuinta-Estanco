"""Datos y reglas de SAVA que Joseph cambió en dic-2026: que no vuelvan los de antes."""
from __future__ import annotations

from dataclasses import astuple
from pathlib import Path

from core import sava

RAIZ = Path(__file__).resolve().parent.parent


def test_redes_vigentes():
    redes = dict(sava.REDES)
    assert redes["TikTok"] == "https://www.tiktok.com/@sava_soft"
    assert redes["YouTube"] == "https://www.youtube.com/@savasoftware"


def test_nfc_es_pagina_con_pago_y_se_llama_chip():
    nfc = next(s for s in sava.SERVICIOS if s.nombre == "SAVA NFC")
    assert "Bre-B" in str(astuple(nfc))
    textos = f"{sava.SERVICIOS} {sava.PLANES} {sava.COMPARATIVO}".lower()
    assert "reseña" not in textos and "etiquetas sava nfc" not in textos


def test_basic_tambien_lleva_color_y_logo():
    fila = next(f for f in sava.COMPARATIVO if "logo" in f[0].lower())
    assert fila[1:] == ("si", "si", "si")
    assert "suma su marca" not in (RAIZ / "views" / "sava_info.py").read_text(encoding="utf-8")
