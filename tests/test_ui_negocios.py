"""Varios negocios en la app: enlace desconocido, pantalla «Negocios» y acceso aislado por negocio."""
from __future__ import annotations

from pathlib import Path

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from core import auth, tenants
from core.permisos import ADMIN, MAESTRO

APP = str(Path(__file__).resolve().parent.parent / "app.py")

_PANTALLA = """
import streamlit as st
from core import config
from core.storage import MemoryBackend, Store
from views.contexto import Ctx
from views import negocios

s = Store(MemoryBackend())
negocios.render(Ctx(store=s, cfg=config.leer(s), en_la_nube=False, rol="{rol}", usuario="x"))
"""


@pytest.fixture(autouse=True)
def _limpio():
    st.cache_resource.clear()
    auth.reiniciar_bloqueos()
    yield
    st.cache_resource.clear()
    auth.reiniciar_bloqueos()


def _pantalla(rol: str) -> AppTest:
    at = AppTest.from_string(_PANTALLA.format(rol=rol), default_timeout=90)
    at.run()
    assert not at.exception, at.exception
    return at


def _crear(at: AppTest, nombre: str, slug: str = "", clave: str = "") -> AppTest:
    campos = {t.label: t for t in at.text_input}
    campos["Nombre del negocio"].input(nombre)
    if slug:
        campos["Enlace (opcional)"].input(slug)
    if clave:
        campos["Clave del administrador (opcional, mínimo 8 caracteres)"].input(clave)
    next(b for b in at.button if b.label == "Crear negocio").click()
    at.run()
    assert not at.exception, at.exception
    return at


def test_enlace_desconocido_no_abre_nada():
    at = AppTest.from_file(APP, default_timeout=90)
    at.query_params["n"] = "no-existe"
    at.run()
    assert not at.exception, at.exception
    assert any("Este enlace no es válido" in e.value for e in at.error)
    assert not any(t.label == "Clave" for t in at.text_input)


def test_el_maestro_crea_un_negocio_y_ve_enlace_usuario_y_clave_una_sola_vez():
    at = _crear(_pantalla(MAESTRO), "Estanco Ana", clave="clave-ana-2026")
    texto = " ".join(m.value for m in at.markdown)
    assert "Estanco Ana" in texto and "?n=estanco-ana" in texto
    assert "administrador" in texto and "clave-ana-2026" in texto
    next(b for b in at.button if b.label == "Ya la copié").click()
    at.run()
    assert "clave-ana-2026" not in " ".join(m.value for m in at.markdown)  # no vuelve a mostrarse
    assert "estanco-ana" in " ".join(m.value for m in at.markdown)  # pero el negocio sigue en la lista


def test_un_administrador_no_puede_crear_negocios():
    at = _crear(_pantalla(ADMIN), "Estanco Ana")
    assert any("no tiene permiso" in e.value for e in at.error)
    assert not any("?n=estanco-ana" in m.value for m in at.markdown)


def test_el_mismo_enlace_no_se_repite():
    at = _crear(_pantalla(MAESTRO), "Estanco Ana")
    at = _crear(at, "Otro", slug="estanco-ana")
    assert any("Ya existe" in e.value for e in at.error)


def test_se_avisa_al_llegar_al_maximo_recomendado():
    at = _pantalla(MAESTRO)
    for nombre in ("Uno", "Dos", "Tres"):
        at = _crear(at, nombre)
    assert any("Se recomiendan hasta 3" in w.value for w in at.warning)


def test_cada_negocio_entra_solo_con_sus_usuarios():
    from views import contexto

    hecho = tenants.alta(contexto.directorio_negocios(), contexto.store_de, "Estanco Ana", "ana", rol=MAESTRO,
                         iteraciones=1_000)
    at = AppTest.from_file(APP, default_timeout=90)
    at.query_params["n"] = "ana"
    at.run()
    assert not at.exception, at.exception
    campos = {t.label: t for t in at.text_input}
    assert {"Usuario", "Clave"} <= set(campos)  # nunca la clave única de la app principal

    def entrar(usuario: str, clave: str) -> AppTest:
        c = {t.label: t for t in at.text_input}
        c["Usuario"].input(usuario)
        c["Clave"].input(clave)
        at.button[0].click()
        at.run()
        assert not at.exception, at.exception
        return at

    entrar("admin", "demo1234")  # los usuarios de demostración de la app principal no entran aquí
    assert "autenticado" not in at.session_state or not at.session_state["autenticado"]
    entrar(hecho.usuario, hecho.clave)
    assert at.session_state["usuario"].rol == ADMIN
    assert any("Estanco Ana" in c.value for c in at.sidebar.caption)


def test_la_sesion_de_un_negocio_no_pasa_a_otro():
    from views import contexto

    a = tenants.alta(contexto.directorio_negocios(), contexto.store_de, "Estanco Ana", "ana", rol=MAESTRO,
                     iteraciones=1_000)
    tenants.alta(contexto.directorio_negocios(), contexto.store_de, "Estanco Beto", "beto", rol=MAESTRO,
                 iteraciones=1_000)
    at = AppTest.from_file(APP, default_timeout=90)
    at.query_params["n"] = "ana"
    at.run()
    c = {t.label: t for t in at.text_input}
    c["Usuario"].input(a.usuario)
    c["Clave"].input(a.clave)
    at.button[0].click()
    at.run()
    assert at.session_state["usuario"].rol == ADMIN
    at.query_params["n"] = "beto"  # el mismo navegador abre el enlace de otro negocio
    at.run()
    assert not at.exception, at.exception
    assert "autenticado" not in at.session_state or not at.session_state["autenticado"]
    assert any(t.label == "Clave" for t in at.text_input)  # le pide entrar de nuevo


def _secretos(monkeypatch, **valores: str) -> None:
    from views import contexto

    monkeypatch.setattr(contexto, "_secreto", lambda nombre, defecto="": valores.get(nombre, defecto) or defecto)


def test_el_tope_de_guardados_es_de_30_s_para_negocios_y_ninguno_para_el_principal(monkeypatch):
    from views import contexto

    _secretos(monkeypatch)
    assert contexto.intervalo_guardado(es_negocio=True) == 30.0
    assert contexto.intervalo_guardado(es_negocio=False) == 0.0  # La Quinta sigue guardando cada cambio
    _secretos(monkeypatch, GUARDADO_INTERVALO_S="120")
    assert contexto.intervalo_guardado(True) == 120.0 and contexto.intervalo_guardado(False) == 120.0
    _secretos(monkeypatch, GUARDADO_INTERVALO_S="0")
    assert contexto.intervalo_guardado(True) == 0.0
    _secretos(monkeypatch, GUARDADO_INTERVALO_S="mucho")
    assert contexto.intervalo_guardado(True) == 30.0 and contexto.intervalo_guardado(False) == 0.0


def test_cada_negocio_escribe_en_su_carpeta_y_el_principal_en_su_archivo(monkeypatch):
    from views import contexto

    _secretos(monkeypatch, GITHUB_TOKEN="t", GITHUB_REPO="u/datos")
    vistos = []
    monkeypatch.setattr(contexto, "_store", lambda *args: vistos.append(args) or args)
    contexto.store_de(tenants.Negocio("ana", "Estanco Ana"))
    contexto.store_de(None)
    assert vistos == [("u/datos", "main", "negocios/ana", True), ("u/datos", "main", "ESTANCO_DB.xlsx", False)]
