"""Turno de caja del vendedor: abrir, vender, salidas, cerrar con conteo y revisión del administrador."""
from __future__ import annotations

from datetime import date, timedelta

import pytest

from core import caja, config, schema, turnos
from core.permisos import PermisoDenegadoError
from core.turnos import TurnoError
from core.ventas import ItemCarrito, VentaError, anular_venta, registrar_venta

from .conftest import AHORA

ANA = {"rol": "vendedor", "usuario": "ana"}
LUIS = {"rol": "vendedor", "usuario": "luis"}
ADMIN = {"rol": "admin", "usuario": "dueno"}


def _vender(store, sku="LQ-0002", medio="Efectivo", ahora=AHORA, **quien):
    quien = quien or ANA
    return registrar_venta(store, [ItemCarrito(sku, "unidad", 1)], medio, edad_verificada=True, ahora=ahora, **quien)


def _obligatorio(store, valor="si"):
    config.guardar(store, {"caja.turno_obligatorio": valor}, rol="admin")


def test_turno_completo_de_un_vendedor(store_con_productos):
    s = store_con_productos
    t = turnos.abrir_turno(s, 100000, ahora=AHORA, nombre="Ana Gómez", **ANA)
    assert (t["estado"], t["fecha_local"], t["hora_apertura"], t["base_inicial"]) == ("abierto", "2026-12-05", "21:00",
                                                                                       100000)
    v1 = _vender(s)  # $52.000 en efectivo
    v2 = _vender(s, "LQ-0001", "Nequi")  # $3.500 por Nequi
    assert (v1["vendedor"], v1["turno_id"], v2["turno_id"]) == ("ana", t["id"], t["id"])
    sal = caja.registrar_salida(s, 12000, "Compra para el local", "Hielo", ahora=AHORA, **ANA)
    assert (sal["turno_id"], sal["usuario"]) == (t["id"], "ana")

    r = turnos.resumen(s.tabla(schema.VENTAS), s.tabla(schema.SALIDAS_CAJA), t)
    assert (r.num_ventas, r.total, r.efectivo, r.otros_medios, r.salidas) == (2, 55500, 52000, 3500, 12000)
    assert r.esperado == 100000 + 52000 - 12000

    # Pasa la medianoche: el turno sigue siendo uno solo.
    cierre = turnos.cerrar_turno(s, t["id"], 139000, "Faltó un billete de mil", ahora=AHORA + timedelta(hours=4),
                                 **ANA)
    assert cierre["estado"] == "cerrado" and cierre["fecha_cierre_local"] == "2026-12-06"
    assert (cierre["efectivo_esperado"], cierre["efectivo_contado"], cierre["diferencia"]) == (140000, 139000, -1000)
    assert (cierre["ventas_total"], cierre["ventas_otros_medios"], cierre["salidas_efectivo"]) == (55500, 3500, 12000)
    guardado = turnos.obtener(s.tabla(schema.TURNOS), t["id"])
    assert guardado["diferencia"] == -1000 and guardado["cerrado_por"] == "ana" and guardado["nota"]
    assert turnos.turno_abierto(s.tabla(schema.TURNOS)) is None
    assert len(turnos.pendientes_de_revisar(s.tabla(schema.TURNOS))) == 1

    # Revisión del administrador.
    with pytest.raises(PermisoDenegadoError):
        turnos.revisar_turno(s, t["id"], ahora=AHORA, **ANA)
    turnos.revisar_turno(s, t["id"], "Se le descuenta", ahora=AHORA, **ADMIN)
    rev = turnos.obtener(s.tabla(schema.TURNOS), t["id"])
    assert rev["revisado_por"] == "dueno" and rev["nota_revision"] == "Se le descuenta"
    assert turnos.pendientes_de_revisar(s.tabla(schema.TURNOS)).empty
    with pytest.raises(TurnoError, match="ya fue revisado"):
        turnos.revisar_turno(s, t["id"], ahora=AHORA, **ADMIN)


def test_un_solo_cajon_un_solo_turno(store_con_productos):
    s = store_con_productos
    t = turnos.abrir_turno(s, 50000, ahora=AHORA, nombre="Ana", **ANA)
    with pytest.raises(TurnoError, match="ya tiene un turno"):
        turnos.abrir_turno(s, 0, ahora=AHORA, **ANA)
    with pytest.raises(TurnoError, match="turno de Ana"):
        turnos.abrir_turno(s, 0, ahora=AHORA, **LUIS)
    # Luis no cierra el turno de Ana; el administrador sí (si ella se fue sin cerrar).
    with pytest.raises(TurnoError, match="propio turno"):
        turnos.cerrar_turno(s, t["id"], 50000, ahora=AHORA, **LUIS)
    cerrado = turnos.cerrar_turno(s, t["id"], 50000, ahora=AHORA, **ADMIN)
    assert cerrado["cerrado_por"] == "dueno" and cerrado["diferencia"] == 0
    with pytest.raises(TurnoError, match="ya estaba cerrado"):
        turnos.cerrar_turno(s, t["id"], 50000, ahora=AHORA, **ADMIN)
    with pytest.raises(TurnoError, match="No existe"):
        turnos.cerrar_turno(s, 99, 0, ahora=AHORA, **ADMIN)
    # Ya cerrado, Luis puede abrir el suyo.
    assert turnos.abrir_turno(s, 0, ahora=AHORA, **LUIS)["id"] == t["id"] + 1


def test_validaciones_de_turno(store_con_productos):
    s = store_con_productos
    for base in (-1, 1.5, True, "100"):
        with pytest.raises(TurnoError, match="entero"):
            turnos.abrir_turno(s, base, ahora=AHORA, **ANA)
    with pytest.raises(TurnoError, match="quién abre"):
        turnos.abrir_turno(s, 0, ahora=AHORA, rol="vendedor", usuario="  ")
    with pytest.raises(PermisoDenegadoError):
        turnos.abrir_turno(s, 0, ahora=AHORA, rol="desconocido", usuario="x")
    t = turnos.abrir_turno(s, 0, ahora=AHORA, **ANA)
    assert t["nombre"] == "ana"  # sin nombre, queda el usuario
    with pytest.raises(TurnoError, match="entero"):
        turnos.cerrar_turno(s, t["id"], -5, ahora=AHORA, **ANA)
    with pytest.raises(TurnoError, match="sigue abierto"):
        turnos.revisar_turno(s, t["id"], ahora=AHORA, **ADMIN)
    assert s.tabla(schema.TURNOS)["estado"].tolist() == ["abierto"]


def test_turno_obligatorio_para_vender(store_con_productos):
    s = store_con_productos
    # Por defecto no es obligatorio: se vende sin turno y la venta queda con turno 0.
    assert _vender(s)["turno_id"] == 0
    _obligatorio(s)
    with pytest.raises(TurnoError, match="Abra su turno"):
        _vender(s)
    assert _vender(s, **ADMIN)["turno_id"] == 0  # el administrador vende igual
    turnos.abrir_turno(s, 0, ahora=AHORA, nombre="Ana", **ANA)
    with pytest.raises(TurnoError, match="turno de Ana"):
        _vender(s, **LUIS)
    assert _vender(s)["turno_id"] == 1
    # Si el administrador vende con el turno de Ana abierto, la plata entra al mismo cajón.
    assert _vender(s, "LQ-0001", **ADMIN)["turno_id"] == 1
    _obligatorio(s, "no")
    assert not turnos.ajuste(s.tabla(schema.CONFIG), "caja.turno_obligatorio")


def test_turno_cerrado_no_cambia(store_con_productos):
    s = store_con_productos
    t = turnos.abrir_turno(s, 0, ahora=AHORA, **ANA)
    v = _vender(s)
    sal = caja.registrar_salida(s, 1000, "Domicilio", ahora=AHORA, **ANA)
    otra = caja.registrar_salida(s, 2000, "Domicilio", ahora=AHORA, **ANA)
    caja.borrar_salida(s, otra["id"], **ANA)  # la corrige mientras el turno sigue abierto
    turnos.cerrar_turno(s, t["id"], 51000, ahora=AHORA, **ANA)
    with pytest.raises(TurnoError, match="ya se cerró"):
        anular_venta(s, v["id"], "Devolución", ahora=AHORA, **{"rol": "admin"})
    with pytest.raises(TurnoError, match="ya se cerró"):
        caja.borrar_salida(s, sal["id"], **ADMIN)
    with pytest.raises(TurnoError, match="turno abierto"):  # sin turno, el vendedor no anota salidas
        caja.registrar_salida(s, 1000, "Domicilio", ahora=AHORA, **ANA)
    assert s.tabla(schema.VENTAS).iloc[0]["estado"] == "activa"


def test_vendedor_solo_borra_salidas_de_su_turno(store_con_productos):
    s = store_con_productos
    sin_turno = caja.registrar_salida(s, 3000, "Domicilio", ahora=AHORA, **ADMIN)
    assert sin_turno["turno_id"] == 0
    turnos.abrir_turno(s, 0, ahora=AHORA, **ANA)
    with pytest.raises(caja.CajaError, match="propio turno"):
        caja.borrar_salida(s, sin_turno["id"], **ANA)
    del_admin = caja.registrar_salida(s, 4000, "Retiro del dueño", ahora=AHORA, **ADMIN)
    assert del_admin["turno_id"] == 1  # el retiro del dueño sale del cajón de Ana
    caja.borrar_salida(s, del_admin["id"], **ADMIN)


def test_cierre_del_dia_espera_el_turno(store_con_productos):
    s = store_con_productos
    t = turnos.abrir_turno(s, 0, ahora=AHORA, nombre="Ana", **ANA)
    with pytest.raises(caja.CajaError, match="Ana sigue abierto"):
        caja.cerrar_caja(s, date(2026, 12, 5), 0, 0, ahora=AHORA, rol="admin")
    # Un turno abierto hoy no impide cerrar un día anterior.
    caja.cerrar_caja(s, date(2026, 12, 4), 0, 0, ahora=AHORA, rol="admin")
    turnos.cerrar_turno(s, t["id"], 0, ahora=AHORA, **ANA)
    caja.cerrar_caja(s, date(2026, 12, 5), 0, 0, ahora=AHORA, rol="admin")


def test_venta_anulada_y_resumen_sin_turno(store_con_productos):
    s = store_con_productos
    t = turnos.abrir_turno(s, 0, ahora=AHORA, **ANA)
    v = _vender(s)
    anular_venta(s, v["id"], "Se equivocó de producto", ahora=AHORA, rol="admin")
    r = turnos.resumen(s.tabla(schema.VENTAS), s.tabla(schema.SALIDAS_CAJA), t)
    assert (r.num_ventas, r.anuladas, r.total) == (0, 1, 0)
    assert len(turnos.ventas_del_turno(s.tabla(schema.VENTAS), t["id"])) == 1
    assert turnos.turno_de(s.tabla(schema.TURNOS), "luis") is None
    assert turnos.turno_de(s.tabla(schema.TURNOS), "ana")["id"] == t["id"]


def test_libro_viejo_sin_turnos():
    """Una base guardada antes de los turnos abre igual: hoja vacía y ventas con turno 0."""
    import io

    import pandas as pd

    from core.storage import leer_libro

    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        for n in schema.SHEET_NAMES:
            if n == schema.TURNOS:
                continue
            cols = [c for c in schema.columnas(n) if c not in ("usuario", "vendedor", "turno_id")]
            filas = [{c: 1 for c in cols}] if n == schema.VENTAS else []
            pd.DataFrame(filas, columns=cols).to_excel(xw, sheet_name=n, index=False)
    tablas = leer_libro(buf.getvalue())
    assert list(tablas[schema.TURNOS].columns) == schema.columnas(schema.TURNOS)
    assert tablas[schema.VENTAS]["turno_id"].tolist() == [0]
    assert tablas[schema.VENTAS]["vendedor"].tolist() == [""]


def test_venta_en_turno_ajeno_sin_obligatorio_queda_en_el_cajon(store_con_productos):
    s = store_con_productos
    turnos.abrir_turno(s, 0, ahora=AHORA, **ANA)
    assert _vender(s, **LUIS)["turno_id"] == 1  # sin turno obligatorio no se bloquea
    with pytest.raises(VentaError):
        registrar_venta(s, [], "Efectivo", edad_verificada=True, ahora=AHORA, **ANA)
