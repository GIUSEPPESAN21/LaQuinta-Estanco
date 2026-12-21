"""Mide cuánto crece el repositorio de datos de un negocio de SAVA Stock, con el código real.

Simula meses de operación y compara el libro único (antes) con el libro partido por mes (ahora).
Uso:  python tools/medir_almacenamiento.py [--meses 6] [--ventas-dia 15] [--guardados-por-venta 1]
No toca la red ni ningún repositorio.
"""
from __future__ import annotations

import argparse
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import auditoria, demo, schema  # noqa: E402
from core.particionado import ArchivosMemoria, BackendParticionado  # noqa: E402
from core.storage import MemoryBackend, Store, escribir_libro  # noqa: E402


def _filas_del_dia(inicio: date, n_ventas: int, base_id: int) -> dict[str, list[dict]]:
    f = inicio.isoformat()
    ventas, items, movs = [], [], []
    for i in range(n_ventas):
        vid = base_id + i
        ventas.append({"id": vid, "fecha_utc": f + "T17:00:00+00:00", "fecha_local": f, "hora_local": "12:00",
                       "subtotal": 95000, "descuento": 0, "total": 95000, "costo_total": 41000,
                       "medio_pago": "Efectivo", "recibido": 100000, "cambio": 5000, "estado": "activa",
                       "motivo_anulacion": "", "nota": "", "vendedor": "ana", "turno_id": 1})
        items.append({"venta_id": vid, "sku": "SB-0001", "nombre": "Aguardiente Antioqueño 750 ml", "modo": "unidad",
                      "cantidad": 1, "unidades": 1, "precio_unitario": 95000, "total_linea": 95000,
                      "costo_linea": 41000})
        movs.append({"id": vid, "fecha_utc": f + "T17:00:00+00:00", "fecha_local": f, "sku": "SB-0001",
                     "tipo": "venta", "cantidad": -1, "costo_unitario": 41000, "referencia": f"V-{vid}", "nota": ""})
    return {"ventas": ventas, "venta_items": items, "movimientos": movs}


def simular(meses: int, ventas_dia: int, guardados_dia: int) -> dict[str, float]:
    """Bytes escritos al repositorio con libro único (antes) y con libro partido por mes (ahora).

    Se simula un guardado por día con todas sus ventas y se multiplica por los guardados reales del día: el
    peso de un guardado depende de lo acumulado, no de cuántas veces se guardó ese día.
    """
    unico = Store(MemoryBackend())
    archivos = ArchivosMemoria()
    partido = Store(BackendParticionado(archivos, "negocios/x"))
    auditoria.registrar_proveedor(lambda: ("ana", "vendedor"))  # cada guardado deja una fila en la bitácora
    for s in (unico, partido):
        demo.cargar_demo(s)
        with s.transaction("limpia") as tx:
            for h in (schema.MOVIMIENTOS, schema.VENTAS, schema.VENTA_ITEMS, schema.CIERRES_CAJA, schema.SALIDAS_CAJA,
                      schema.TURNOS, schema.NOVEDADES, schema.BITACORA):
                tx.reemplazar(h, tx.tabla(h).iloc[0:0])
    bytes_unico = bytes_partido = 0
    vid = 0
    peso_unico = peso_partido = 0
    dia = date(2026, 1, 1)
    fin = date(2026 + meses // 12, meses % 12 + 1, 1)
    while dia < fin:
        filas = _filas_del_dia(dia, ventas_dia, vid + 1)
        vid += ventas_dia
        escrito_antes = sum(b for _, b in archivos.escrituras)
        for s in (unico, partido):
            with s.transaction("ventas del día") as tx:
                for hoja, lista in filas.items():
                    tx.agregar(hoja, lista)
                for _ in range(guardados_dia - 1):  # una fila de bitácora por cada guardado real del día
                    auditoria.anotar(tx, "venta")
        peso_unico = len(escribir_libro({n: unico.tabla(n) for n in schema.SHEET_NAMES}))
        peso_partido = sum(b for _, b in archivos.escrituras) - escrito_antes
        bytes_unico += peso_unico * guardados_dia
        bytes_partido += peso_partido * guardados_dia
        dia += timedelta(days=1)
    dias = (fin - date(2026, 1, 1)).days
    return {"guardados": guardados_dia * dias, "unico_mb": bytes_unico / 1e6, "partido_mb": bytes_partido / 1e6,
            "peso_guardado_unico_kb": peso_unico / 1e3, "peso_guardado_partido_kb": peso_partido / 1e3}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--meses", type=int, default=6)
    ap.add_argument("--ventas-dia", type=int, default=15)
    ap.add_argument("--guardados-dia", type=int, default=0, help="por defecto, uno por venta")
    a = ap.parse_args()
    guardados = a.guardados_dia or a.ventas_dia
    r = simular(a.meses, a.ventas_dia, guardados)
    print(f"{a.meses} meses, {a.ventas_dia} ventas/día, {guardados} guardados/día ({r['guardados']} en total)")
    print(f"  Libro único:        {r['unico_mb']:9.1f} MB escritos al repositorio "
          f"(al final cada guardado pesa {r['peso_guardado_unico_kb']:.0f} KB)")
    print(f"  Libro partido/mes:  {r['partido_mb']:9.1f} MB escritos al repositorio "
          f"(al final cada guardado pesa {r['peso_guardado_partido_kb']:.0f} KB)")
    if r["partido_mb"]:
        print(f"  Ahorro: {r['unico_mb'] / r['partido_mb']:.1f} veces menos")


if __name__ == "__main__":
    main()
