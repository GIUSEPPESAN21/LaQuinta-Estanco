"""Meta diaria de ventas de cada vendedor.

El administrador le pone a cada usuario una meta en pesos para el día (0 = sin meta). La meta se guarda
en la hoja `config` con la clave ``meta.diaria.<usuario>``, así no hace falta una hoja nueva.
El avance se mide con las ventas activas del día (hora de Bogotá) que registró ese usuario.
"""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from core import schema
from core.money import parse_pesos
from core.permisos import CONFIGURAR_NEGOCIO, requerir
from core.storage import Store

PREFIJO = "meta.diaria."
MAXIMA = 100_000_000  # $ 100 millones al día: más que eso es un error de digitación


class MetaError(ValueError):
    """La meta no se puede guardar (mensaje listo para mostrar)."""


@dataclass(frozen=True)
class Avance:
    meta: int
    vendido: int

    @property
    def tiene_meta(self) -> bool:
        return self.meta > 0

    @property
    def falta(self) -> int:
        return max(self.meta - self.vendido, 0)

    @property
    def cumplida(self) -> bool:
        return self.tiene_meta and self.vendido >= self.meta

    @property
    def porcentaje(self) -> int:
        """Porcentaje de la meta, redondeado mitad arriba (puede pasar de 100)."""
        if not self.tiene_meta:
            return 0
        return (max(self.vendido, 0) * 200 + self.meta) // (2 * self.meta)

    @property
    def fraccion(self) -> float:
        """Para la barra de avance: entre 0 y 1 (solo se usa al dibujar)."""
        if not self.tiene_meta:
            return 0.0
        return min(max(self.vendido, 0) / self.meta, 1.0)


def metas(cfg: pd.DataFrame) -> dict[str, int]:
    """Metas guardadas en la hoja config: {usuario: pesos}. Ignora valores que no sean pesos válidos."""
    out: dict[str, int] = {}
    for _, fila in cfg.iterrows():
        clave = str(fila["clave"])
        if not clave.startswith(PREFIJO):
            continue
        try:
            valor = parse_pesos(fila["valor"])
        except ValueError:
            continue
        if valor > 0:
            out[clave[len(PREFIJO):]] = valor
    return out


def meta_de(cfg: pd.DataFrame, usuario: str) -> int:
    return metas(cfg).get(str(usuario), 0)


def avance(cfg: pd.DataFrame, usuario: str, vendido: int) -> Avance:
    return Avance(meta=meta_de(cfg, usuario), vendido=int(vendido))


def guardar_metas(store: Store, nuevas: dict[str, object], *, rol: str) -> dict[str, int]:
    """Guarda la meta diaria de uno o varios usuarios (0 o vacío la quita). Devuelve las metas que quedan."""
    requerir(rol, CONFIGURAR_NEGOCIO)
    limpias: dict[str, int] = {}
    for usuario, valor in nuevas.items():
        usuario = str(usuario).strip()
        try:
            pesos = parse_pesos(valor) if str(valor).strip() else 0
        except ValueError as exc:
            raise MetaError(f"La meta de {usuario} debe ser un valor en pesos, sin centavos.") from exc
        if pesos < 0 or pesos > MAXIMA:
            raise MetaError(f"La meta de {usuario} debe estar entre $ 0 y $ 100.000.000.")
        limpias[usuario] = pesos
    if not limpias:
        return metas(store.tabla(schema.CONFIG))

    with store.transaction("Metas diarias de los vendedores") as tx:
        existentes = set(tx.tabla(schema.USUARIOS)["usuario"].astype(str))
        desconocidos = sorted(u for u in limpias if u not in existentes)
        if desconocidos:
            raise MetaError(f"No existe el usuario {', '.join(desconocidos)}.")
        cfg = tx.tabla(schema.CONFIG)
        claves = {PREFIJO + u for u in limpias}
        resto = cfg[~cfg["clave"].astype(str).isin(claves)]
        nuevas_filas = pd.DataFrame([{"clave": PREFIJO + u, "valor": str(v)} for u, v in limpias.items() if v > 0],
                                    columns=["clave", "valor"])
        tabla = pd.concat([resto, nuevas_filas], ignore_index=True).sort_values("clave").reset_index(drop=True)
        tx.reemplazar(schema.CONFIG, tabla)
    return metas(store.tabla(schema.CONFIG))
