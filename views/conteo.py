"""Conteo físico: escribir lo que hay de verdad y ajustar el sistema (uno o muchos productos a la vez).

Antes eran dos pantallas («Ajuste por conteo» en Inventario y «Toma de inventario» en el Centro);
ahora es una sola. Los cálculos y la escritura viven en `core/centro.py`.
"""
from __future__ import annotations

import streamlit as st

from core import centro
from views.contexto import Ctx, con_avisos, cop, ejecutar, inventario
from views.tarjetas import INFO, PELIGRO, Fila, Tarjeta, filas, html_tarjeta, registros
from views.ui import fila_metricas


@st.fragment
@con_avisos
def render(ctx: Ctx) -> None:
    st.caption("Escriba en «Contado» lo que hay de verdad. Sirve igual para un solo producto (una botella rota, "
               "una merma: búsquelo por nombre) que para contar toda una categoría. El programa muestra las "
               "diferencias en unidades y en pesos, y las guarda todas juntas (o ninguna, si algo falla).")
    inv = inventario(ctx)
    contados: dict[str, int] = st.session_state.setdefault(_TOMA, {})
    f1, f2 = st.columns([1.4, 1])
    cats = f1.multiselect("Categorías a contar", sorted(inv["categoria"].unique()), placeholder="Todas",
                          key="toma_cats")
    texto = f2.text_input("Buscar", placeholder="Nombre o código", key="toma_buscar")
    vista = inv[inv["categoria"].isin(cats)] if cats else inv
    if texto:
        t = texto.strip().lower()
        vista = vista[vista["nombre"].str.lower().str.contains(t, regex=False) | (vista["sku"].str.lower() == t)
                      | (vista["codigo_barras"] == texto.strip())]
    _cajas_toma(registros(vista), contados)
    stock_hoy = dict(zip(inv["sku"], inv["stock"].astype(int), strict=True))
    conteos = {sku: n for sku, n in contados.items() if sku in stock_hoy and n != stock_hoy[sku]}
    if not conteos:
        st.info("Escriba en «Contado» lo que hay de verdad donde no coincide con el sistema.")
        return
    plan = centro.planear_conteo(inv, conteos)
    faltan = int(plan.loc[plan["valor_diferencia"] < 0, "valor_diferencia"].sum())
    sobran = int(plan.loc[plan["valor_diferencia"] > 0, "valor_diferencia"].sum())
    c = [fila_metricas("conteo")] * 3
    c[0].metric("Productos con diferencia", len(plan), border=True)
    c[1].metric("Faltante (a costo)", cop(-faltan), border=True)
    c[2].metric("Sobrante (a costo)", cop(sobran), border=True)
    filas(registros(plan), _fila_conteo)
    motivo = st.text_input("Motivo", value="Toma de inventario", key="toma_motivo")
    if st.button(f"Guardar {len(plan)} ajustes", type="primary", icon=":material/save:"):
        n = ejecutar(lambda: centro.aplicar_conteo(ctx.store, conteos, motivo, rol=ctx.rol),
                     lambda n: f"Toma de inventario: {n} productos ajustados")
        if n:
            st.session_state[_TOMA] = {}
            st.rerun()


_TOMA = "toma_contados"
_TOMA_PAGINA = 12


def _anotar(sku: str) -> None:
    st.session_state[_TOMA][sku] = int(st.session_state[f"toma_{sku}"])


def _cajas_toma(productos: list[dict], contados: dict[str, int]) -> None:
    """Una caja por producto con su casilla «Contado». Lo escrito se guarda aunque cambie de página o filtro."""
    if not productos:
        st.info("Ningún producto con esos filtros.")
        return
    n = min(len(productos), st.session_state.get("vermas_toma", _TOMA_PAGINA))
    with st.container(horizontal=True, gap="small"):
        for r in productos[:n]:
            sku, sistema = r["sku"], int(r["stock"])
            contado = contados.get(sku, sistema)
            with st.container(border=True, key=f"caja_toma_{sku}"):
                dif = contado - sistema
                ets = [] if dif == 0 else [(f"{'Sobran' if dif > 0 else 'Faltan'} {abs(dif)}", INFO if dif > 0 else PELIGRO)]
                st.markdown(html_tarjeta(Tarjeta(r["nombre"], f"{r['presentacion']} · {sku}", etiquetas=ets,
                                                 cifra=("sistema", sistema)))
                            .replace('class="lq-tj"', 'class="lq-tj lq-tj-plana"', 1), unsafe_allow_html=True)
                st.number_input("Contado", min_value=0, max_value=100000, step=1, value=contado, key=f"toma_{sku}",
                                on_change=_anotar, args=(sku,))
    st.caption(f"Mostrando {n} de {len(productos)}")
    c1, c2 = st.columns(2)
    if n < len(productos):
        faltan = len(productos) - n
        if c1.button(f"Ver {min(faltan, _TOMA_PAGINA)} más (quedan {faltan})", icon=":material/expand_more:",
                     width="stretch", key="btn_vermas_toma"):
            st.session_state["vermas_toma"] = n + _TOMA_PAGINA
            st.rerun(scope="fragment")
    if contados:
        c2.button("Borrar lo contado", icon=":material/restart_alt:", width="stretch", key="toma_borrar",
                  on_click=_borrar_toma)


def _borrar_toma() -> None:
    contados = st.session_state.get(_TOMA, {})
    for sku in contados:
        st.session_state.pop(f"toma_{sku}", None)
    st.session_state[_TOMA] = {}


def _fila_conteo(r: dict) -> Fila:
    dif = int(r["diferencia"])
    return Fila(r["nombre"], f"Sistema {int(r['sistema'])} · contado {int(r['contado'])}", f"{dif:+d}",
                cop(r["valor_diferencia"]), etiqueta=("Sobran", INFO) if dif > 0 else ("Faltan", PELIGRO))
