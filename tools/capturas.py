"""Capturas de pantalla y tiempos de carga del programa en celular y computador.

Uso (con el programa corriendo en modo demostración, sin secrets):
    python tools/capturas.py http://localhost:8501 capturas/despues

Abre cada pantalla en un celular (390 × 844, táctil) y en un computador (1366 × 900),
entra con la clave de demostración, guarda una captura de página completa y escribe
`tiempos.json` con lo que tardó cada paso (en segundos). Lo usa el flujo
`.github/workflows/capturas.yml` en cada PR; no forma parte del programa.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

from playwright.sync_api import Page, sync_playwright
from playwright.sync_api import TimeoutError as PWTimeout

PANTALLAS = ["hoy", "vender", "inventario", "caja", "reportes"]
EQUIPOS = {
    "celular": {"viewport": {"width": 390, "height": 844}, "device_scale_factor": 2, "is_mobile": True,
                "has_touch": True},
    "computador": {"viewport": {"width": 1366, "height": 900}, "device_scale_factor": 1},
}


def _esperar_quieto(page: Page) -> None:
    """Espera a que Streamlit termine de dibujar (sin el aviso de «Running»)."""
    page.wait_for_timeout(400)
    page.wait_for_function(
        "() => !document.querySelector(\"[data-testid='stStatusWidget']\")", timeout=60_000
    )
    page.wait_for_timeout(800)


def _entrar(page: Page, url: str) -> dict[str, float]:
    t0 = time.perf_counter()
    page.goto(url, wait_until="domcontentloaded")
    clave = page.get_by_label("Clave")
    clave.wait_for(timeout=90_000)
    t_login = time.perf_counter() - t0
    clave.fill("demo")
    t1 = time.perf_counter()
    page.get_by_role("button", name="Entrar").click()
    page.locator("[data-testid='stMain'] .lq-cabecera").first.wait_for(timeout=90_000)
    _esperar_quieto(page)
    return {"abrir_hasta_clave": round(t_login, 2), "entrar_hasta_pantalla": round(time.perf_counter() - t1, 2)}


def capturar(base: str, salida: Path) -> dict:
    salida.mkdir(parents=True, exist_ok=True)
    tiempos: dict = {}
    with sync_playwright() as pw:
        navegador = pw.chromium.launch()
        for equipo, opciones in EQUIPOS.items():
            tiempos[equipo] = {}
            for pantalla in PANTALLAS:
                ctx = navegador.new_context(locale="es-CO", timezone_id="America/Bogota", **opciones)
                page = ctx.new_page()
                if pantalla == "hoy":
                    page.goto(base, wait_until="domcontentloaded")
                    page.get_by_label("Clave").wait_for(timeout=90_000)
                    _esperar_quieto(page)
                    page.screenshot(path=str(salida / f"{equipo}-0-clave.png"), full_page=True)
                t = _entrar(page, f"{base.rstrip('/')}/{pantalla}")
                if pantalla == "vender":
                    # Agrega un producto con existencias para ver la cuenta con sus botones.
                    try:
                        boton = page.get_by_role("button", name="+1", disabled=False).first
                        t2 = time.perf_counter()
                        boton.click(timeout=15_000)
                        page.get_by_role("button", name="Cobrar").first.wait_for(timeout=60_000)
                        _esperar_quieto(page)
                        t["agregar_producto"] = round(time.perf_counter() - t2, 2)
                    except PWTimeout:
                        t["agregar_producto"] = None
                tiempos[equipo][pantalla] = t
                page.screenshot(path=str(salida / f"{equipo}-{pantalla}.png"), full_page=True)
                ctx.close()
        navegador.close()
    (salida / "tiempos.json").write_text(json.dumps(tiempos, indent=2, ensure_ascii=False), encoding="utf-8")
    return tiempos


if __name__ == "__main__":
    print(json.dumps(capturar(sys.argv[1], Path(sys.argv[2])), indent=2, ensure_ascii=False))
