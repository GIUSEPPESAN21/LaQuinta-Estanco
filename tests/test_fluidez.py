"""Conexión robusta con la nube, avisos «Cambio guardado» y lectura del escáner con cámara."""
from __future__ import annotations

import base64

import pytest
import requests

from core import avisos, escaneo, schema
from core.storage import BaseNoDisponibleError, ConflictoError, GitHubBackend, Store, sha_de_git


class _Resp:
    def __init__(self, status: int, payload: dict | None = None, content: bytes = b"") -> None:
        self.status_code = status
        self._payload = payload or {}
        self.content = content

    def json(self) -> dict:
        return self._payload


class _GitHub:
    """API de contenidos de GitHub con sha de git real y fallas programables."""

    def __init__(self) -> None:
        self.data: bytes | None = None
        self.sha: str | None = None
        self.fallas_get: list = []
        self.fallas_put: list = []
        self.guardar_aunque_falle = False  # GitHub guardó pero la respuesta se perdió en la red
        self.puts = 0

    def get(self, url, params=None, headers=None, timeout=None):
        if "/contents/" not in url:  # consulta del repositorio
            return _Resp(200)
        if self.fallas_get:
            falla = self.fallas_get.pop(0)
            if isinstance(falla, Exception):
                raise falla
            return _Resp(falla)
        if self.data is None:
            return _Resp(404)
        if "raw" in headers["Accept"]:
            return _Resp(200, content=self.data)
        return _Resp(200, {"sha": self.sha, "content": base64.b64encode(self.data).decode(), "encoding": "base64"})

    def put(self, url, json=None, headers=None, timeout=None):
        self.puts += 1
        if json.get("sha") != self.sha:
            return _Resp(409)
        if self.fallas_put:
            falla = self.fallas_put.pop(0)
            if self.guardar_aunque_falle:
                self._guardar(json)
            if isinstance(falla, Exception):
                raise falla
            return _Resp(falla)
        self._guardar(json)
        return _Resp(200, {"content": {"sha": self.sha}})

    def _guardar(self, json) -> None:
        self.data = base64.b64decode(json["content"])
        self.sha = sha_de_git(self.data)


def _backend(http: _GitHub, esperas: list | None = None) -> GitHubBackend:
    return GitHubBackend("org/db", "tok", session=http, dormir=(esperas.append if esperas is not None else lambda s: None))


def test_sha_de_git_es_el_de_github():
    # Huella conocida de git para el contenido "hola\n" (git hash-object).
    assert sha_de_git(b"hola\n") == "5c1b14949828006ed75a3e8858957f86a2f7e2eb"


def test_lectura_reintenta_fallas_pasajeras():
    http = _GitHub()
    http.data, http.sha = b"x", sha_de_git(b"x")
    http.fallas_get = [requests.ConnectionError("sin red"), 503]
    esperas: list = []
    assert _backend(http, esperas).load() == (b"x", http.sha)
    assert esperas == [0.6, 1.2]  # espera creciente


def test_lectura_se_rinde_tras_tres_intentos():
    http = _GitHub()
    http.fallas_get = [502, 502, 502]
    with pytest.raises(BaseNoDisponibleError):
        _backend(http).load()


def test_lectura_no_reintenta_lo_que_no_es_pasajero():
    http = _GitHub()
    http.fallas_get = [401]
    with pytest.raises(BaseNoDisponibleError, match="token"):
        _backend(http).load()
    assert http.fallas_get == []


def test_guardado_cortado_que_si_llego_no_es_conflicto():
    """La red se cae justo después de que GitHub guardó: al reintentar no hay conflicto ni se pierde nada."""
    http = _GitHub()
    http.fallas_put = [requests.Timeout("se cortó")]
    http.guardar_aunque_falle = True
    gb = _backend(http)
    sha = gb.save(b"venta 1", None, "venta")
    assert sha == sha_de_git(b"venta 1") == http.sha
    assert http.data == b"venta 1"


def test_conflicto_real_se_sigue_detectando():
    http = _GitHub()
    http.data, http.sha = b"otra version", sha_de_git(b"otra version")
    with pytest.raises(ConflictoError):
        _backend(http).save(b"mi version", "sha-viejo", "m")
    assert http.data == b"otra version"  # no se sobrescribió


def test_store_en_segundo_plano_sobrevive_a_un_corte():
    http = _GitHub()
    http.fallas_put = [requests.Timeout("se cortó")]
    http.guardar_aunque_falle = True
    s = Store(_backend(http), guardar_en_segundo_plano=True)
    s.cargar()
    with s.transaction("venta") as tx:
        tx.agregar(schema.CONFIG, [{"clave": "a", "valor": "1"}])
    assert s.esperar_guardado(timeout=5)
    assert not s.estado_sync().en_conflicto
    with s.transaction("otra") as tx:  # se puede seguir vendiendo
        tx.agregar(schema.CONFIG, [{"clave": "b", "valor": "2"}])
    assert s.esperar_guardado(timeout=5)
    s2 = Store(_backend(http))
    assert list(s2.tabla(schema.CONFIG)["clave"]) == ["a", "b"]


@pytest.mark.parametrize(("resultado", "cambio"), [
    (None, False), (False, False), (0, False), ([], False), ("", False), ({}, False),
    (True, True), (3, True), (["nombre"], True), ("LQ-001", True), ({"id": 1}, True), (object(), True),
])
def test_hubo_cambio(resultado, cambio):
    assert avisos.hubo_cambio(resultado) is cambio


def test_texto_guardado():
    assert avisos.texto_guardado() == "Cambio guardado"
    assert avisos.texto_guardado("  ") == "Cambio guardado"
    assert avisos.texto_guardado("cambio guardado") == "Cambio guardado"
    assert avisos.texto_guardado("Venta V-3") == "Cambio guardado · Venta V-3"


def test_estado_y_avisos_de_la_nube():
    assert avisos.estado_nube(False, None, False) == avisos.OK
    assert avisos.estado_nube(True, None, False) == avisos.PENDIENTE
    assert avisos.estado_nube(True, "red", False) == avisos.SIN_RED
    assert avisos.estado_nube(True, "red", True) == avisos.CONFLICTO
    assert avisos.aviso_por_cambio(None, avisos.SIN_RED) is None  # al abrir no se avisa
    assert avisos.aviso_por_cambio(avisos.OK, avisos.PENDIENTE) is None  # guardado normal: sin ruido
    assert avisos.aviso_por_cambio(avisos.PENDIENTE, avisos.OK) is None
    assert "Sin internet" in avisos.aviso_por_cambio(avisos.OK, avisos.SIN_RED)
    assert "Volvió internet" in avisos.aviso_por_cambio(avisos.SIN_RED, avisos.OK)
    assert avisos.aviso_por_cambio(avisos.SIN_RED, avisos.SIN_RED) is None


@pytest.mark.parametrize(("valor", "esperado"), [
    ({"codigo": "7702004003508", "lectura": "abc-1"}, ("7702004003508", "abc-1")),
    ({"codigo": " 7702 0040 ", "lectura": "x"}, ("77020040", "x")),
    ({"codigo": "20000123", "lectura": "x"}, ("20000123", "x")),
    ({"codigo": "", "lectura": "x"}, None),
    ({"codigo": "123", "lectura": ""}, None),
    ({"codigo": "<script>", "lectura": "x"}, None),
    ({"codigo": "=1+1", "lectura": "x"}, None),
    ("7702004003508", None),
    (None, None),
])
def test_leer_valor_del_escaner(valor, esperado):
    assert escaneo.leer_valor(valor) == esperado


def test_lectura_nueva_y_largo_maximo():
    assert escaneo.es_nueva("a-1", None)
    assert not escaneo.es_nueva("a-1", "a-1")
    assert not escaneo.es_nueva("", None)
    largo = escaneo.leer_valor({"codigo": "9" * 100, "lectura": "x"})
    assert largo is not None and len(largo[0]) == escaneo.MAX_CODIGO


def test_paleta_del_escaner_solo_acepta_colores():
    assert escaneo.paleta_css({"primario": "#1D4ED8", "fondo": "#FFFFFF"}) == \
        ":root{--sb-primario:#1D4ED8;--sb-fondo:#FFFFFF;}"
    with pytest.raises(ValueError):
        escaneo.paleta_css({"primario": "red;}body{display:none"})
    with pytest.raises(ValueError):
        escaneo.paleta_css({"Mal-Nombre": "#FFFFFF"})
