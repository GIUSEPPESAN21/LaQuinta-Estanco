"""Exporta un negocio de SAVA Stock a UN solo Excel (libro completo, todos los meses).

Sirve para entregar el programa al cliente (mes 6), para sacar una copia de seguridad o para migrar a otra base.
Uso:
    GITHUB_TOKEN=... python tools/exportar_negocio.py --repo dueño/datos --negocio perfumes-demo --salida libro.xlsx
Solo lee: no escribe nada en el repositorio de datos.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.particionado import Archivos, ArchivosGitHub, BackendParticionado  # noqa: E402
from core.tenants import CARPETA, validar_slug  # noqa: E402


def exportar(archivos: Archivos, slug: str) -> bytes:
    """El libro completo del negocio (catálogo + todos los meses) como un único .xlsx."""
    slug = validar_slug(slug)
    data, _ = BackendParticionado(archivos, f"{CARPETA}/{slug}", legado=f"{CARPETA}/{slug}.xlsx").load()
    if data is None:
        raise SystemExit(f"El negocio «{slug}» no tiene datos en ese repositorio.")
    return data


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repo", required=True, help="repositorio de datos, dueño/nombre")
    ap.add_argument("--negocio", required=True, help="enlace del negocio (el valor de ?n=)")
    ap.add_argument("--rama", default="main")
    ap.add_argument("--salida", required=True, help="archivo .xlsx de salida")
    a = ap.parse_args()
    token = os.environ.get("GITHUB_TOKEN", "")
    if not token:
        raise SystemExit("Falta la variable de entorno GITHUB_TOKEN.")
    libro = exportar(ArchivosGitHub(a.repo, token, a.rama), a.negocio)
    Path(a.salida).write_bytes(libro)
    print(f"Listo: {a.salida} ({len(libro) / 1e3:.0f} KB)")


if __name__ == "__main__":
    main()
