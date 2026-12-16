"""Transacciones livianas: solo se copia y normaliza lo que cambió (más rapidez al vender)."""
from __future__ import annotations

from core import schema
from core.storage import MemoryBackend, Store


def _store() -> Store:
    s = Store(MemoryBackend())
    with s.transaction("base") as tx:
        tx.agregar(schema.CONFIG, [{"clave": "a", "valor": "1"}])
        tx.agregar(schema.USUARIOS, [{"usuario": "ana", "nombre": "Ana", "rol": "vendedor", "clave": "x", "activo": 1}])
    return s


def test_tablas_sin_cambios_no_se_copian():
    s = _store()
    antes = {n: s.tabla(n) for n in schema.SHEET_NAMES}
    with s.transaction("lee config") as tx:
        tx.tabla(schema.CONFIG)
        tx.agregar(schema.NOVEDADES, [])
    assert s.tabla(schema.USUARIOS) is antes[schema.USUARIOS]
    assert s.tabla(schema.CONFIG) is antes[schema.CONFIG]  # solo se leyó


def test_cambio_en_sitio_sin_reemplazar_igual_se_guarda():
    s = _store()
    with s.transaction("edita") as tx:
        df = tx.tabla(schema.CONFIG)
        df.loc[df["clave"] == "a", "valor"] = "2"
    assert s.tabla(schema.CONFIG)["valor"].tolist() == ["2"]


def test_agregar_conserva_lo_anterior_y_los_tipos():
    s = _store()
    with s.transaction("suma") as tx:
        df = tx.tabla(schema.CONFIG)
        df.loc[df["clave"] == "a", "valor"] = "3"
        tx.agregar(schema.CONFIG, [{"clave": "b", "valor": 4}])
        assert tx.siguiente_id(schema.BITACORA) >= 1
    cfg = s.tabla(schema.CONFIG)
    assert cfg["clave"].tolist() == ["a", "b"] and cfg["valor"].tolist() == ["3", "4"]
    assert s.tabla(schema.USUARIOS)["activo"].dtype == "int64"


def test_vista_de_tablas_en_la_transaccion():
    s = _store()
    with s.transaction("vista") as tx:
        tx.agregar(schema.CONFIG, [{"clave": "c", "valor": "5"}])
        assert len(tx.tablas[schema.CONFIG]) == 2
        assert set(tx.tablas) == set(schema.SHEET_NAMES)


def test_error_dentro_de_la_transaccion_no_cambia_nada():
    s = _store()
    try:
        with s.transaction("falla") as tx:
            tx.agregar(schema.CONFIG, [{"clave": "z", "valor": "9"}])
            raise ValueError("no")
    except ValueError:
        pass
    assert s.tabla(schema.CONFIG)["clave"].tolist() == ["a"]
