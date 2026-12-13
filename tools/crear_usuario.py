"""Genera el bloque de un usuario para pegar en los secrets de Streamlit.

Uso (desde la carpeta del programa):

    python tools/crear_usuario.py

Pide usuario, nombre, perfil y clave (la clave no se ve al escribirla) e imprime
el bloque `[USUARIOS.<usuario>]` con la clave en huella, nunca en texto.
"""
from __future__ import annotations

import getpass
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.auth import hash_clave, normalizar_usuario  # noqa: E402
from core.permisos import ROLES  # noqa: E402


def main() -> int:
    usuario = normalizar_usuario(input("Usuario (sin espacios, ej. carlos): "))
    if not usuario or not usuario.replace("_", "").replace("-", "").isalnum():
        print("Usuario inválido: use letras, números, - o _.")
        return 1
    nombre = input("Nombre para mostrar: ").strip() or usuario
    rol = input(f"Perfil ({' / '.join(ROLES)}): ").strip().lower()
    if rol not in ROLES:
        print("Perfil inválido.")
        return 1
    clave = getpass.getpass("Clave (mínimo 8 caracteres): ")
    if clave != getpass.getpass("Repita la clave: "):
        print("Las claves no coinciden.")
        return 1
    try:
        huella = hash_clave(clave)
    except ValueError as exc:
        print(exc)
        return 1
    nombre_toml = nombre.replace("\\", "\\\\").replace('"', '\\"')
    print(f'\n[USUARIOS.{usuario}]\nnombre = "{nombre_toml}"\nrol = "{rol}"\nclave = "{huella}"\n')
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
