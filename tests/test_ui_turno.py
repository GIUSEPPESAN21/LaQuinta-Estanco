"""Turno de caja desde la interfaz: el vendedor abre, vende y cierra; el administrador revisa."""
from __future__ import annotations

from streamlit.testing.v1 import AppTest

from .test_ui import _PLANTILLA


def _app(modulo: str, rol: str, usuario: str) -> AppTest:
    codigo = _PLANTILLA.format(modulo=modulo).replace(
        "en_la_nube=False)", f"en_la_nube=False, rol='{rol}', usuario='{usuario}')")
    at = AppTest.from_string(codigo, default_timeout=90)
    at.run()
    assert not at.exception, at.exception
    return at


def _boton(at: AppTest, etiqueta: str):
    return next(b for b in at.button if b.label == etiqueta)


def test_vendedor_abre_y_cierra_su_turno():
    at = _app("turno", "vendedor", "ana")
    assert any(s.value == "Abrir turno" for s in at.subheader)
    _boton(at, "Abrir turno").click().run()
    assert not at.exception, at.exception
    s = at.session_state["store"]
    t = s.tabla("turnos").iloc[0]
    assert (t["usuario"], t["estado"], int(t["base_inicial"])) == ("ana", "abierto", 100000)
    # Conteo a ciegas (por defecto): no ve el efectivo esperado.
    assert not any(m.label == "Efectivo esperado" for m in at.metric)

    next(x for x in at.text_input if x.label == "Valor de la salida").input("5000")
    _boton(at, "Anotar salida").click().run()
    assert not at.exception, at.exception
    assert s.tabla("salidas_caja")["turno_id"].tolist() == [int(t["id"])]

    next(x for x in at.text_input if x.label == "Efectivo que contó en el cajón").input("95000")
    _boton(at, "Cerrar turno").click().run()
    assert not at.exception, at.exception
    cerrado = s.tabla("turnos").iloc[0]
    assert cerrado["estado"] == "cerrado" and int(cerrado["diferencia"]) == 0
    assert any("cuadra" in x.value for x in at.success)


def test_turno_obligatorio_tapa_la_pantalla_de_vender():
    at = _app("vender", "vendedor", "ana")
    s = at.session_state["store"]
    from core import config

    config.guardar(s, {"caja.turno_obligatorio": "si"}, rol="admin")
    at.run()
    assert not at.exception, at.exception
    assert any("Abra su turno" in w.value for w in at.warning)
    assert not any(t.key == "buscar_producto" for t in at.text_input)


def test_admin_revisa_el_turno_cerrado():
    at = _app("caja", "admin", "dueno")
    s = at.session_state["store"]
    from core import turnos

    t = turnos.abrir_turno(s, 50000, rol="vendedor", usuario="ana", nombre="Ana")
    turnos.cerrar_turno(s, int(t["id"]), 48000, "faltaron 2 mil", rol="vendedor", usuario="ana")
    at.run()
    assert not at.exception, at.exception
    assert at.tabs[0].label == "Turnos (1 por revisar)"
    assert any(x.label == "Turno" for x in at.selectbox)
    _boton(at, "Marcar como revisado").click().run()
    assert not at.exception, at.exception
    assert s.tabla("turnos").iloc[0]["revisado_por"] == "dueno"
    assert at.tabs[0].label == "Turnos"
