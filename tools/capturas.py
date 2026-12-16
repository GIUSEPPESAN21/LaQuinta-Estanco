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

PANTALLAS = {"hoy": "Hoy", "vender": "Vender", "turno": "Mi turno", "inventario": "Inventario", "ventas": "Ventas",
             "caja": "Cuadre de caja", "reportes": "Reportes", "centro": "Centro de inventario"}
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
    usuario = page.get_by_label("Usuario")
    if usuario.count():  # acceso por perfiles (desde 0.4.0): usuario de demostración
        usuario.fill("admin")
        clave.fill("demo1234")
    else:  # acceso de una sola clave (versiones anteriores)
        clave.fill("demo")
    t1 = time.perf_counter()
    page.get_by_role("button", name="Entrar").click()
    page.locator("[data-testid='stMain'] .lq-cabecera").first.wait_for(timeout=90_000)
    t_dentro = time.perf_counter() - t1
    _esperar_quieto(page)
    return {"abrir_hasta_clave": round(t_login, 2), "entrar_hasta_pantalla": round(t_dentro, 2)}


def _ir_a(page: Page, titulo: str, celular: bool) -> float:
    """Abre una pantalla desde el menú lateral, como lo haría una persona."""
    if celular:
        page.locator("[data-testid='stExpandSidebarButton'], [data-testid='stSidebarCollapsedControl'] button").first.click()
    t0 = time.perf_counter()
    page.locator("[data-testid='stSidebarNav'] a", has_text=titulo).first.click()
    page.locator("[data-testid='stMain'] .lq-cabecera h1", has_text=titulo).first.wait_for(timeout=60_000)
    t = time.perf_counter() - t0
    _esperar_quieto(page)
    if celular:
        cerrar = page.locator("[data-testid='stSidebarCollapseButton'] button")
        if cerrar.count() and cerrar.first.is_visible():
            cerrar.first.click()
            page.wait_for_timeout(500)
    return round(t, 2)


def _foto(page: Page, ruta: Path, ancho: int) -> None:
    """Captura de toda la pantalla: Streamlit desplaza por dentro, así que se agranda la ventana."""
    alto = page.evaluate(
        "() => Math.max(...[...document.querySelectorAll(\"[data-testid='stMain'], [data-testid='stMainBlockContainer']\")]"
        ".map(e => e.scrollHeight), window.innerHeight)"
    )
    page.set_viewport_size({"width": ancho, "height": min(int(alto) + 40, 5000)})
    page.wait_for_timeout(700)
    page.screenshot(path=str(ruta))


def _cobrar(page: Page, foto: Path, ancho: int) -> dict:
    """Cobra la cuenta (efectivo) y toma la foto del recibo con sus botones."""
    _foto(page, foto.with_name(foto.name.replace("-vender-recibo", "-vender")), ancho)
    try:
        edad = page.get_by_text("Verifiqué que el cliente es")
        if edad.count():
            edad.first.click()
            _esperar_quieto(page)
        t0 = time.perf_counter()
        page.get_by_role("button", name="Cobrar").first.click(timeout=15_000)
        page.get_by_text("registrada por").first.wait_for(timeout=60_000)
        t = round(time.perf_counter() - t0, 2)
        _esperar_quieto(page)
        boton = page.locator(".lq-boton-wa").count() > 0
        _foto(page, foto, ancho)
        return {"cobrar": t, "boton_enviar_imagen": boton}
    except PWTimeout:
        return {"cobrar": None, "boton_enviar_imagen": False}


def _recargar(page: Page) -> dict:
    """Recarga la página: ¿sigue adentro sin volver a escribir la clave?"""
    t0 = time.perf_counter()
    page.reload(wait_until="domcontentloaded")
    page.locator("[data-testid='stMain'] .lq-cabecera, input[type='password']").first.wait_for(timeout=90_000)
    _esperar_quieto(page)
    adentro = page.locator("input[type='password']").count() == 0
    return {"sigue_adentro": adentro, "segundos": round(time.perf_counter() - t0, 2)}


def capturar(base: str, salida: Path) -> dict:
    salida.mkdir(parents=True, exist_ok=True)
    tiempos: dict = {}
    with sync_playwright() as pw:
        navegador = pw.chromium.launch()
        for equipo, opciones in EQUIPOS.items():
            celular = equipo == "celular"
            ancho, alto = opciones["viewport"]["width"], opciones["viewport"]["height"]
            ctx = navegador.new_context(locale="es-CO", timezone_id="America/Bogota", **opciones)
            page = ctx.new_page()
            page.goto(base, wait_until="domcontentloaded")
            page.get_by_label("Clave").wait_for(timeout=90_000)
            _esperar_quieto(page)
            page.screenshot(path=str(salida / f"{equipo}-0-clave.png"))
            t = _entrar(page, base)
            tiempos[equipo] = {"entrada": t}
            for pantalla, titulo in PANTALLAS.items():
                page.set_viewport_size({"width": ancho, "height": alto})
                tp = {"abrir_pantalla": _ir_a(page, titulo, celular)}
                if pantalla == "vender":
                    # Agrega un producto con existencias para ver la cuenta con sus botones.
                    try:
                        t2 = time.perf_counter()
                        page.get_by_role("button", name="+1", disabled=False).first.click(timeout=15_000)
                        page.get_by_role("button", name="Cobrar").first.wait_for(timeout=60_000)
                        tp["agregar_producto"] = round(time.perf_counter() - t2, 2)
                        _esperar_quieto(page)
                    except PWTimeout:
                        tp["agregar_producto"] = None
                    tp.update(_cobrar(page, salida / f"{equipo}-vender-recibo.png", ancho))
                tiempos[equipo][pantalla] = tp
                if pantalla != "vender":
                    _foto(page, salida / f"{equipo}-{pantalla}.png", ancho)
            page.set_viewport_size({"width": ancho, "height": alto})
            tiempos[equipo]["recargar"] = _recargar(page)
            ctx.close()
        navegador.close()
    (salida / "tiempos.json").write_text(json.dumps(tiempos, indent=2, ensure_ascii=False), encoding="utf-8")
    return tiempos


if __name__ == "__main__":
    print(json.dumps(capturar(sys.argv[1], Path(sys.argv[2])), indent=2, ensure_ascii=False))
