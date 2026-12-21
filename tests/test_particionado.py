"""Base partida por mes: mismo libro en memoria, pero cada guardado escribe solo lo que cambió."""
import threading
import time
from datetime import UTC, datetime

import pandas as pd
import pytest

from core import demo, schema
from core.particionado import (
    SIN_FECHA,
    ArchivosGitHub,
    ArchivosMemoria,
    BackendParticionado,
    huella,
    particionar,
)
from core.storage import BaseNoDisponibleError, ConflictoError, MemoryBackend, Store

AHORA = datetime(2026, 12, 7, 20, 0, tzinfo=UTC)  # el demo abarca noviembre y diciembre
CARPETA = "negocios/ana"


def _store(archivos: ArchivosMemoria, **kw) -> Store:
    return Store(BackendParticionado(archivos, CARPETA, legado=f"{CARPETA}.xlsx"), **kw)


def _con_demo() -> tuple[ArchivosMemoria, Store]:
    archivos = ArchivosMemoria()
    s = _store(archivos)
    demo.cargar_demo(s, ahora=AHORA)
    return archivos, s


def _ordenadas(s: Store) -> dict[str, pd.DataFrame]:
    return {n: s.tabla(n).astype(str).sort_values(list(s.tabla(n).columns)).reset_index(drop=True)
            for n in schema.SHEET_NAMES}


def test_particionar_reparte_por_mes_y_los_items_siguen_a_su_venta():
    _, s = _con_demo()
    partes = particionar({n: s.tabla(n) for n in schema.SHEET_NAMES})
    assert list(partes) == ["catalogo", "2026-11", "2026-12"]
    for mes in ("2026-11", "2026-12"):
        ventas = partes[mes][schema.VENTAS]
        assert ventas["fecha_local"].str[:7].eq(mes).all()
        assert set(partes[mes][schema.VENTA_ITEMS]["venta_id"]) <= set(ventas["id"])
    assert set(partes["catalogo"]) == {schema.PRODUCTOS, schema.CONFIG, schema.USUARIOS}
    assert sum(len(p[schema.VENTAS]) for m, p in partes.items() if m != "catalogo") == len(s.tabla(schema.VENTAS))


def test_fechas_raras_van_a_un_archivo_aparte_sin_perder_filas():
    t = {n: pd.DataFrame(columns=schema.columnas(n)) for n in schema.SHEET_NAMES}
    t[schema.CIERRES_CAJA] = pd.DataFrame([{**dict.fromkeys(schema.columnas(schema.CIERRES_CAJA), ""), "id": 1,
                                            "fecha_local": "ayer"}])
    assert list(particionar(t)) == ["catalogo", SIN_FECHA]


def test_ida_y_vuelta_conserva_todo():
    archivos, s = _con_demo()
    assert sorted(archivos.datos) == [f"{CARPETA}/catalogo.xlsx", f"{CARPETA}/operacion/2026-11.xlsx",
                                      f"{CARPETA}/operacion/2026-12.xlsx"]
    otra = _store(archivos)
    otra.cargar()
    for nombre, df in _ordenadas(s).items():
        pd.testing.assert_frame_equal(df, _ordenadas(otra)[nombre], obj=nombre)


def _movimiento(s: Store, mensaje: str, fecha_local: str, id_: int) -> None:
    with s.transaction(mensaje) as tx:
        tx.agregar(schema.MOVIMIENTOS, [{"id": id_, "fecha_utc": fecha_local + "T15:00:00+00:00",
                                         "fecha_local": fecha_local, "sku": "SB-0001", "tipo": "entrada",
                                         "cantidad": 1, "costo_unitario": 100, "referencia": "", "nota": ""}])


def test_un_guardado_solo_reescribe_el_mes_que_cambio():
    archivos, s = _con_demo()
    antes = len(archivos.escrituras)
    _movimiento(s, "entrada", "2026-12-08", 99999)
    assert [r for r, _ in archivos.escrituras[antes:]] == [f"{CARPETA}/operacion/2026-12.xlsx"]
    # corregir algo del mes viejo (por ejemplo anular una venta) solo toca ese mes
    antes = len(archivos.escrituras)
    _movimiento(s, "ajuste viejo", "2026-11-20", 99998)
    assert [r for r, _ in archivos.escrituras[antes:]] == [f"{CARPETA}/operacion/2026-11.xlsx"]


def test_sin_cambios_no_hay_escrituras():
    archivos, s = _con_demo()
    antes = len(archivos.escrituras)
    s.backend.save(s.exportar(), s.sha, "nada nuevo")
    assert len(archivos.escrituras) == antes


def _mes_cargado(s: Store, mes: int, filas: int = 800) -> None:
    with s.transaction(f"mes {mes}") as tx:
        tx.agregar(schema.MOVIMIENTOS, [
            {"id": mes * 10_000 + i, "fecha_utc": f"2026-{mes:02d}-10T15:00:00+00:00", "fecha_local": f"2026-{mes:02d}-10",
             "sku": f"SB-{i % 50:04d}", "tipo": "venta", "cantidad": -1, "costo_unitario": 1000 + i,
             "referencia": f"V-{mes}-{i}", "nota": "venta del mostrador"} for i in range(filas)])


def test_el_peso_de_cada_guardado_no_crece_con_el_historial():
    """Seis meses de historial: guardar una venta escribe un mes, no los seis."""
    archivos = ArchivosMemoria()
    s = _store(archivos)
    for mes in range(1, 7):
        _mes_cargado(s, mes)
    una_venta_antes = len(archivos.escrituras)
    _movimiento(s, "venta de hoy", "2026-06-12", 50000)
    escrito = sum(b for _, b in archivos.escrituras[una_venta_antes:])
    historia = len(s.exportar())  # lo que escribiría un libro único en cada guardado
    assert len(archivos.escrituras) - una_venta_antes == 1
    assert escrito < historia / 4  # un solo mes frente a seis meses de historial


def test_borrar_todo_borra_los_archivos_y_no_resucita_filas():
    archivos, s = _con_demo()
    with s.transaction("empezar de cero") as tx:
        for n in schema.SHEET_NAMES:
            tx.reemplazar(n, pd.DataFrame(columns=schema.columnas(n)))
    assert archivos.datos == {}
    otra = _store(archivos)
    otra.cargar()
    assert otra.tabla(schema.VENTAS).empty and otra.tabla(schema.PRODUCTOS).empty


def test_regenerar_la_demo_quita_los_meses_que_ya_no_existen():
    archivos, s = _con_demo()
    demo.cargar_demo(s, ahora=datetime(2027, 3, 7, 20, 0, tzinfo=UTC), )
    meses = sorted(r.rsplit("/", 1)[1] for r in archivos.datos if "/operacion/" in r)
    assert meses == ["2027-02.xlsx", "2027-03.xlsx"]
    otra = _store(archivos)
    otra.cargar()
    assert otra.tabla(schema.VENTAS)["fecha_local"].str[:7].isin(["2027-02", "2027-03"]).all()


def test_conflicto_si_alguien_cambia_un_archivo_por_fuera():
    archivos, s = _con_demo()
    ruta = f"{CARPETA}/operacion/2026-12.xlsx"
    data, sha = archivos.leer(ruta)
    archivos.escribir(ruta, data, sha, "edición externa")
    with pytest.raises(ConflictoError):
        _movimiento(s, "mi venta", "2026-12-09", 77777)
    # el programa recarga y la operación puede repetirse
    _movimiento(s, "mi venta", "2026-12-09", 77777)
    assert 77777 in s.tabla(schema.MOVIMIENTOS)["id"].tolist()


def test_forzar_mi_version_tras_un_conflicto():
    archivos, s = _con_demo()
    ruta = f"{CARPETA}/operacion/2026-12.xlsx"
    data, sha = archivos.leer(ruta)
    archivos.escribir(ruta, data, sha, "edición externa")
    s.forzar_mi_version()
    otra = _store(archivos)
    otra.cargar()
    assert len(otra.tabla(schema.VENTAS)) == len(s.tabla(schema.VENTAS))


class _FallaEnLaSegundaEscritura(ArchivosMemoria):
    def __init__(self) -> None:
        super().__init__()
        self.fallar_en: int | None = None

    def escribir(self, ruta, data, sha, mensaje):
        if self.fallar_en is not None and len(self.escrituras) >= self.fallar_en:
            self.fallar_en = None
            raise BaseNoDisponibleError("red caída")
        return super().escribir(ruta, data, sha, mensaje)


def test_si_se_corta_a_medias_el_reintento_no_repite_lo_ya_publicado():
    archivos = _FallaEnLaSegundaEscritura()
    s = _store(archivos, guardar_en_segundo_plano=True)
    demo.cargar_demo(s, ahora=AHORA)
    assert s.esperar_guardado(timeout=10)
    hechas = len(archivos.escrituras)
    archivos.fallar_en = hechas + 1  # la red se cae justo después de publicar el catálogo
    with s.transaction("dos cambios") as tx:
        tx.tablas[schema.CONFIG].loc[0, "valor"] = "otro nombre"
        tx.agregar(schema.MOVIMIENTOS, [{"id": 5, "fecha_utc": "2026-12-09T15:00:00+00:00",
                                          "fecha_local": "2026-12-09", "sku": "SB-0001", "tipo": "entrada",
                                          "cantidad": 1, "costo_unitario": 1, "referencia": "", "nota": ""}])
    assert s.esperar_guardado(timeout=15)  # el hilo reintenta solo
    nuevas = [r for r, _ in archivos.escrituras[hechas:]]
    assert sorted(nuevas) == [f"{CARPETA}/catalogo.xlsx", f"{CARPETA}/operacion/2026-12.xlsx"]  # cada uno una vez


def test_libro_de_un_solo_archivo_se_lee_y_el_primer_guardado_lo_reparte():
    _, origen = _con_demo()
    archivos = ArchivosMemoria()
    archivos.escribir(f"{CARPETA}.xlsx", origen.exportar(), None, "formato anterior")
    s = _store(archivos)
    s.cargar()
    assert len(s.tabla(schema.VENTAS)) == len(origen.tabla(schema.VENTAS))
    _movimiento(s, "primer guardado", "2026-12-08", 424242)
    assert f"{CARPETA}/operacion/2026-12.xlsx" in archivos.datos
    otra = _store(archivos)
    otra.cargar()
    assert 424242 in otra.tabla(schema.MOVIMIENTOS)["id"].tolist()


def test_negocio_nuevo_arranca_vacio_y_la_huella_es_estable():
    s = _store(ArchivosMemoria())
    s.cargar()
    assert s.tabla(schema.PRODUCTOS).empty
    t = {n: s.tabla(n) for n in schema.SHEET_NAMES}
    assert huella(t) == huella({n: d.copy() for n, d in t.items()})
    assert "catálogo" in s.backend.descripcion()


def test_archivos_memoria_ramas_de_error():
    a = ArchivosMemoria()
    assert a.leer("x") == (None, None) and a.listar("c") == {}
    with pytest.raises(ConflictoError):
        a.escribir("c/x", b"1", "7", "no existe pero trae sha")
    sha = a.escribir("c/x", b"1", None, "crea")
    with pytest.raises(ConflictoError):
        a.escribir("c/x", b"2", "otra", "sha viejo")
    with pytest.raises(ConflictoError):
        a.borrar("c/x", "otra", "sha viejo")
    a.borrar("c/inexistente", "1", "nada")
    a.borrar("c/x", sha, "ok")
    assert a.datos == {}


# ----------------------------------------------------------- GitHub (simulado)
class _Resp:
    def __init__(self, codigo: int, cuerpo=None) -> None:
        self.status_code, self._cuerpo = codigo, cuerpo

    def json(self):
        return self._cuerpo


class _Sesion:
    def __init__(self, resp: _Resp | Exception) -> None:
        self.resp, self.llamadas = resp, []

    def _responder(self, metodo, url, **kw):
        self.llamadas.append((metodo, url, kw))
        if isinstance(self.resp, Exception):
            raise self.resp
        return self.resp

    def get(self, url, **kw):
        return self._responder("GET", url, **kw)

    def delete(self, url, **kw):
        return self._responder("DELETE", url, **kw)


def _gh(resp) -> tuple[ArchivosGitHub, _Sesion]:
    ses = _Sesion(resp)
    return ArchivosGitHub("u/datos", "tok", "main", session=ses), ses


def test_github_listar():
    gh, ses = _gh(_Resp(200, [{"type": "file", "path": "negocios/ana/catalogo.xlsx", "sha": "a1"},
                               {"type": "dir", "path": "negocios/ana/operacion", "sha": "d"}]))
    assert gh.listar("negocios/ana/") == {"negocios/ana/catalogo.xlsx": "a1"}
    assert ses.llamadas[0][1].endswith("/repos/u/datos/contents/negocios/ana")
    assert _gh(_Resp(404))[0].listar("x") == {}
    for codigo in (401, 403, 500):
        with pytest.raises(BaseNoDisponibleError):
            _gh(_Resp(codigo))[0].listar("x")
    import requests

    with pytest.raises(BaseNoDisponibleError):
        _gh(requests.ConnectionError("sin red"))[0].listar("x")


def test_github_borrar():
    gh, ses = _gh(_Resp(200))
    gh.borrar("negocios/ana/operacion/2026-11.xlsx", "sha1", "limpia")
    _, url, kw = ses.llamadas[0]
    assert url.endswith("/contents/negocios/ana/operacion/2026-11.xlsx")
    assert kw["json"] == {"message": "limpia", "sha": "sha1", "branch": "main"}
    _gh(_Resp(404))[0].borrar("x", "s", "m")  # ya no estaba: no es un error
    for codigo in (409, 422):
        with pytest.raises(ConflictoError):
            _gh(_Resp(codigo))[0].borrar("x", "s", "m")
    with pytest.raises(BaseNoDisponibleError):
        _gh(_Resp(500))[0].borrar("x", "s", "m")
    import requests

    with pytest.raises(BaseNoDisponibleError):
        _gh(requests.ConnectionError("sin red"))[0].borrar("x", "s", "m")


# ---------------------------------------------------------- tope de guardados
class _Contador(MemoryBackend):
    def __init__(self) -> None:
        super().__init__()
        self.horas: list[float] = []

    def save(self, data, sha, mensaje):
        self.horas.append(time.monotonic())
        return super().save(data, sha, mensaje)


def _anotar(s: Store, i: int) -> None:
    _movimiento(s, f"cambio {i}", "2026-12-08", i)


def test_el_tope_agrupa_las_rafagas_y_el_primero_sale_al_instante():
    b = _Contador()
    s = Store(b, guardar_en_segundo_plano=True, intervalo_minimo=1.5)
    t0 = time.monotonic()
    for i in range(1, 9):
        _anotar(s, i)
        time.sleep(0.02)
    time.sleep(0.15)
    assert len(b.horas) == 1 and b.horas[0] - t0 < 0.5  # la primera venta se guarda sin esperar
    assert s.esperar_guardado(timeout=3)
    assert len(b.horas) == 2  # las otras siete salieron juntas, al cumplirse el intervalo
    assert len(Store(b).tabla(schema.MOVIMIENTOS)) == 8


def test_salir_no_espera_el_intervalo():
    b = _Contador()
    s = Store(b, guardar_en_segundo_plano=True, intervalo_minimo=30)
    _anotar(s, 1)
    time.sleep(0.1)
    _anotar(s, 2)  # queda esperando 30 s...
    t0 = time.monotonic()
    assert s.esperar_guardado(timeout=5)  # ...pero «Salir» lo publica de inmediato
    assert time.monotonic() - t0 < 2 and len(b.horas) == 2
    assert not s._apurar.is_set()


def test_sin_intervalo_se_comporta_como_antes():
    b = _Contador()
    s = Store(b, guardar_en_segundo_plano=True)
    for i in range(1, 4):
        _anotar(s, i)
    assert s.esperar_guardado(timeout=3) and len(Store(b).tabla(schema.MOVIMIENTOS)) == 3


def test_hilos_a_la_vez_no_corrompen_el_estado():
    archivos = ArchivosMemoria()
    s = _store(archivos)

    def trabajar(base: int) -> None:
        for i in range(5):
            _movimiento(s, "x", "2026-12-08", base + i)

    hilos = [threading.Thread(target=trabajar, args=(100 * k,)) for k in range(1, 4)]
    [h.start() for h in hilos]
    [h.join() for h in hilos]
    otra = _store(archivos)
    otra.cargar()
    assert len(otra.tabla(schema.MOVIMIENTOS)) == 15


def test_exportar_un_negocio_a_un_solo_libro_con_todos_los_meses():
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
    from exportar_negocio import exportar

    from core.storage import leer_libro

    archivos = ArchivosMemoria()
    s = Store(BackendParticionado(archivos, "negocios/ana"))
    demo.cargar_demo(s, ahora=AHORA)
    libro = leer_libro(exportar(archivos, "ana"))
    assert len(libro[schema.VENTAS]) == len(s.tabla(schema.VENTAS)) > 0
    assert len(libro[schema.PRODUCTOS]) == len(s.tabla(schema.PRODUCTOS))
    with pytest.raises(SystemExit, match="no tiene datos"):
        exportar(ArchivosMemoria(), "otro")


def test_las_hojas_propias_de_stock_van_cada_una_a_su_sitio():
    """Usuarios al catálogo; turnos, salidas, bitácora y novedades al mes de su fecha local."""
    archivos = ArchivosMemoria()
    s = _store(archivos)
    with s.transaction("hojas de Stock") as tx:
        tx.agregar(schema.USUARIOS, [{"usuario": "ana", "nombre": "Ana", "rol": "vendedor",
                                      "clave": "pbkdf2_sha256$x", "activo": 1}])
        tx.agregar(schema.SALIDAS_CAJA, [{"id": 1, "fecha_local": "2026-11-20", "concepto": "Hielo", "valor": 5000}])
        tx.agregar(schema.TURNOS, [{"id": 1, "usuario": "ana", "estado": "cerrado", "fecha_local": "2026-11-20"}])
        tx.agregar(schema.BITACORA, [{"id": 1, "fecha_local": "2026-12-02", "usuario": "ana", "accion": "x"}])
        tx.agregar(schema.NOVEDADES, [{"id": 1, "fecha_local": "2026-12-03", "usuario": "ana", "tipo": "nota"}])
    partes = particionar({n: s.tabla(n) for n in schema.SHEET_NAMES})
    assert len(partes["catalogo"][schema.USUARIOS]) == 1
    assert set(partes["2026-11"]) == {schema.SALIDAS_CAJA, schema.TURNOS}
    assert set(partes["2026-12"]) == {schema.BITACORA, schema.NOVEDADES}
    otra = _store(archivos)
    otra.cargar()
    for nombre, df in _ordenadas(s).items():
        pd.testing.assert_frame_equal(df, _ordenadas(otra)[nombre], check_dtype=False)
