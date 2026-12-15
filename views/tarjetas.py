"""Tarjetas y listas en lugar de tablas.

El HTML se arma con funciones puras (fáciles de probar) y se pinta con un solo `st.markdown` por bloque,
así una lista de 12 tarjetas es un solo elemento en pantalla y no pesa en el celular.
Todo texto que viene de la base se escapa; el signo $ se escribe como entidad para que Streamlit no lo
confunda con una fórmula.
"""
from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from html import escape

import streamlit as st

# Tonos de las etiquetas de estado.
OK, AVISO, PELIGRO, INFO, NEUTRO = "ok", "aviso", "peligro", "info", "neutro"
TONOS = (OK, AVISO, PELIGRO, INFO, NEUTRO)

# Estados que ya usa el programa → color de su etiqueta.
TONO_ESTADO = {
    "OK": OK,
    "Bajo mínimo": AVISO,
    "Agotado": PELIGRO,
    "Se agota pronto": AVISO,
    "Vende a pérdida": PELIGRO,
    "Margen bajo": AVISO,
    "Sobrestock": INFO,
    "Sin ventas": NEUTRO,
    "activa": OK,
    "anulada": PELIGRO,
}


def tono(estado: str) -> str:
    return TONO_ESTADO.get(estado, NEUTRO)


def _t(texto: object) -> str:
    """Texto seguro para HTML dentro de st.markdown."""
    return escape("" if texto is None else str(texto)).replace("$", "&#36;").replace("\n", " ")


@dataclass
class Tarjeta:
    titulo: str
    subtitulo: str = ""
    etiquetas: list[tuple[str, str]] = field(default_factory=list)  # (texto, tono)
    datos: list[tuple[str, object]] = field(default_factory=list)  # (nombre, valor)
    cifra: tuple[str, object] | None = None  # dato principal, grande arriba a la derecha
    nota: str = ""


@dataclass
class Fila:
    titulo: str
    detalle: str = ""
    valor: object = ""
    valor_detalle: str = ""
    etiqueta: tuple[str, str] | None = None


def _etiqueta(texto: str, tono_: str) -> str:
    tono_ = tono_ if tono_ in TONOS else NEUTRO
    return f'<span class="lq-et lq-et-{tono_}">{_t(texto)}</span>'


def html_etiquetas(etiquetas: Sequence[tuple[str, str]]) -> str:
    """Varias etiquetas (texto, tono) seguidas, ya escapadas."""
    return "".join(_etiqueta(x, y) for x, y in etiquetas)


def html_tarjeta(t: Tarjeta) -> str:
    cab = f'<div class="lq-tj-tit">{_t(t.titulo)}</div>'
    if t.subtitulo:
        cab += f'<div class="lq-tj-sub">{_t(t.subtitulo)}</div>'
    cifra = ""
    if t.cifra is not None:
        cifra = (f'<div class="lq-tj-cifra"><b>{_t(t.cifra[1])}</b>'
                 f'<span>{_t(t.cifra[0])}</span></div>')
    ets = html_etiquetas(t.etiquetas)
    ets = f'<div class="lq-tj-ets">{ets}</div>' if ets else ""
    datos = "".join(f"<div><dt>{_t(k)}</dt><dd>{_t(v)}</dd></div>" for k, v in t.datos)
    datos = f'<dl class="lq-tj-datos">{datos}</dl>' if datos else ""
    nota = f'<div class="lq-tj-nota">{_t(t.nota)}</div>' if t.nota else ""
    return (f'<div class="lq-tj"><div class="lq-tj-cab"><div>{cab}</div>{cifra}</div>'
            f"{ets}{datos}{nota}</div>")


def html_tarjetas(tarjetas: Sequence[Tarjeta]) -> str:
    return '<div class="lq-rejilla">' + "".join(html_tarjeta(t) for t in tarjetas) + "</div>"


def html_fila(f: Fila) -> str:
    izq = f'<div class="lq-fl-tit">{_t(f.titulo)}</div>'
    if f.detalle:
        izq += f'<div class="lq-fl-det">{_t(f.detalle)}</div>'
    der = f'<div class="lq-fl-val">{_t(f.valor)}</div>' if f.valor != "" else ""
    if f.valor_detalle:
        der += f'<div class="lq-fl-det">{_t(f.valor_detalle)}</div>'
    if f.etiqueta:
        der = _etiqueta(*f.etiqueta) + der
    return f'<div class="lq-fl"><div class="lq-fl-izq">{izq}</div><div class="lq-fl-der">{der}</div></div>'


def html_filas(filas: Sequence[Fila]) -> str:
    return '<div class="lq-lista">' + "".join(html_fila(f) for f in filas) + "</div>"


# ------------------------------------------------------------------ en pantalla
def _visibles(clave: str, total: int, por_pagina: int) -> int:
    k = f"vermas_{clave}"
    return min(total, st.session_state.get(k, por_pagina))


def _boton_ver_mas(clave: str, mostrados: int, total: int, por_pagina: int) -> None:
    if mostrados >= total:
        return
    k = f"vermas_{clave}"
    faltan = total - mostrados
    if st.button(f"Ver {min(faltan, por_pagina)} más (quedan {faltan})", key=f"btn_{k}",
                 icon=":material/expand_more:", width="stretch"):
        st.session_state[k] = mostrados + por_pagina
        st.rerun()


def tarjetas(items: Sequence, armar: Callable[[object], Tarjeta], clave: str, por_pagina: int = 12) -> None:
    """Rejilla de tarjetas con «Ver más». `armar` convierte cada elemento en una Tarjeta (solo los visibles)."""
    total = len(items)
    if total == 0:
        return
    n = _visibles(clave, total, por_pagina)
    st.markdown(html_tarjetas([armar(x) for x in items[:n]]), unsafe_allow_html=True)
    if total > por_pagina:
        st.caption(f"Mostrando {n} de {total}")
    _boton_ver_mas(clave, n, total, por_pagina)


def filas(items: Sequence, armar: Callable[[object], Fila], clave: str = "", por_pagina: int = 0) -> None:
    """Lista de renglones (nombre a la izquierda, valor a la derecha). Con `por_pagina` agrega «Ver más»."""
    total = len(items)
    if total == 0:
        return
    n = _visibles(clave, total, por_pagina) if por_pagina else total
    st.markdown(html_filas([armar(x) for x in items[:n]]), unsafe_allow_html=True)
    if por_pagina:
        if total > por_pagina:
            st.caption(f"Mostrando {n} de {total}")
        _boton_ver_mas(clave, n, total, por_pagina)


def fecha_corta(iso: object) -> str:
    """«2026-12-13» → «13/12/2026». Si no es una fecha, devuelve el texto tal cual."""
    t = "" if iso is None else str(iso)
    partes = t[:10].split("-")
    if len(partes) == 3 and all(p.isdigit() for p in partes):
        return f"{partes[2]}/{partes[1]}/{partes[0]}" + t[10:]
    return t


def registros(df) -> list[dict]:
    """Filas de un DataFrame como diccionarios (para pasarlas a `tarjetas` o `filas`)."""
    return df.to_dict("records")


def decimal1(x: object) -> str:
    """Un decimal con coma: 2.25 → «2,3» (como se escribe en Colombia)."""
    try:
        return f"{float(x):.1f}".replace(".", ",")
    except (TypeError, ValueError):
        return str(x)


def unidades(n: object, singular: str = "und.", plural: str = "und.") -> str:
    n = int(n)
    return f"{n} {singular if n == 1 else plural}"


# --------------------------------------------- tarjetas que se repiten en varias pantallas
def tarjeta_pedido(r: dict, cop: Callable[[object], str]) -> Tarjeta:
    """Un producto del pedido sugerido (Centro de inventario → Pedido al proveedor)."""
    stock, minimo = int(r["stock"]), int(r["stock_minimo"])
    ets = [("Agotado", PELIGRO)] if stock <= 0 else ([("Bajo mínimo", AVISO)] if stock <= minimo else [])
    paq = int(r.get("pedir_paquetes") or 0)
    return Tarjeta(
        titulo=r["nombre"],
        subtitulo=f"{r['categoria']} · {r['sku']}",
        cifra=("pedir", f"{int(r['pedir_unidades'])} und."),
        etiquetas=ets,
        datos=[("Hay", stock), ("Mínimo", minimo), ("Venta diaria", decimal1(r["venta_diaria"])),
               ("Paquetes", paq if paq else "—"), ("Costo aprox.", cop(r["costo_estimado"]))],
    )
