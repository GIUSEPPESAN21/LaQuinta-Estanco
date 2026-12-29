from __future__ import annotations

import base64
from datetime import UTC, date, datetime

import pytest
import requests

from core import analisis, ia, reporte_pdf, schema
from core.money import DineroInvalidoError, format_cop, format_percent, parse_pesos, round_half_up_pesos
from core.storage import BaseNoDisponibleError, ConflictoError, GitHubBackend, Store, escribir_libro, tablas_vacias
from core.timeutil import local_date, month_bounds_utc, parse_iso_utc, to_iso_utc, week_bounds_utc


class _Resp:
    def __init__(self, status: int, payload: dict | None = None, content: bytes = b"") -> None:
        self.status_code = status
        self._payload = payload or {}
        self.content = content

    def json(self) -> dict:
        return self._payload


class _FakeHTTP:
    """Simula la API de contenidos de GitHub con control de sha."""

    def __init__(self, grande: bool = False) -> None:
        self.data: bytes | None = None
        self.sha: str | None = None
        self.grande = grande
        self.llamadas: list[tuple[str, dict]] = []

    def get(self, url, params=None, headers=None, timeout=None):
        self.llamadas.append(("GET", headers))
        if "/contents/" not in url:
            return _Resp(200)
        if self.data is None:
            return _Resp(404)
        if "raw" in headers["Accept"]:
            return _Resp(200, content=self.data)
        contenido = "" if self.grande else base64.b64encode(self.data).decode()
        return _Resp(200, {"sha": self.sha, "content": contenido, "encoding": "base64" if contenido else "none"})

    def put(self, url, json=None, headers=None, timeout=None):
        self.llamadas.append(("PUT", headers))
        if json.get("sha") != self.sha:
            return _Resp(409)
        self.data = base64.b64decode(json["content"])
        self.sha = f"sha{len(self.llamadas)}"
        return _Resp(200, {"content": {"sha": self.sha}})


@pytest.mark.parametrize("grande", [False, True])
def test_github_backend_ida_y_vuelta(grande):
    http = _FakeHTTP(grande=grande)
    s = Store(GitHubBackend("org/db", "tok", session=http))
    s.cargar()
    with s.transaction("t") as tx:
        tx.agregar(schema.CONFIG, [{"clave": "a", "valor": "1"}])
    s2 = Store(GitHubBackend("org/db", "tok", session=http))
    assert list(s2.tabla(schema.CONFIG)["clave"]) == ["a"]
    assert http.llamadas[0][1]["Authorization"] == "Bearer tok"


def test_github_backend_conflicto():
    http = _FakeHTTP()
    a = Store(GitHubBackend("org/db", "tok", session=http))
    b = Store(GitHubBackend("org/db", "tok", session=http))
    a.cargar()
    b.cargar()
    with a.transaction("a") as tx:
        tx.agregar(schema.CONFIG, [{"clave": "a", "valor": "1"}])
    with pytest.raises(ConflictoError):
        with b.transaction("b") as tx:
            tx.agregar(schema.CONFIG, [{"clave": "b", "valor": "2"}])
    assert list(b.tabla(schema.CONFIG)["clave"]) == ["a"]


@pytest.mark.parametrize("status", [401, 403, 500])
def test_github_backend_errores_de_lectura(status):
    class H(_FakeHTTP):
        def get(self, *a, **k):
            return _Resp(status)

    with pytest.raises(BaseNoDisponibleError):
        GitHubBackend("org/db", "tok", session=H()).load()


def test_github_backend_sin_red_y_errores_put():
    class Caida:
        def get(self, *a, **k):
            raise requests.ConnectionError("sin red")

        def put(self, *a, **k):
            raise requests.ConnectionError("sin red")

    gb = GitHubBackend("org/db", "tok", session=Caida())
    with pytest.raises(BaseNoDisponibleError):
        gb.load()
    with pytest.raises(BaseNoDisponibleError):
        gb.save(b"x", None, "m")

    class Error500(_FakeHTTP):
        def put(self, *a, **k):
            return _Resp(500)

    with pytest.raises(BaseNoDisponibleError):
        GitHubBackend("org/db", "tok", session=Error500()).save(b"x", None, "m")
    assert "org/db" in gb.descripcion()


def test_github_backend_valida_config():
    with pytest.raises(ValueError):
        GitHubBackend("sin-barra", "tok")
    with pytest.raises(ValueError):
        GitHubBackend("org/db", "")


def test_ia_gemini_ok_y_errores():
    class H:
        def __init__(self, resp):
            self.resp = resp
            self.headers = None

        def post(self, url, headers=None, json=None, timeout=None):
            self.headers = headers
            return self.resp

    ok = H(_Resp(200, {"candidates": [{"content": {"parts": [{"text": "- Vendió bien"}]}}]}))
    assert ia.resumen_gemini("datos", "k", session=ok) == "- Vendió bien"
    assert ok.headers["x-goog-api-key"] == "k"
    with pytest.raises(ia.IAError):
        ia.resumen_gemini("datos", "")
    with pytest.raises(ia.IAError):
        ia.resumen_gemini("datos", "k", session=H(_Resp(429)))
    with pytest.raises(ia.IAError):
        ia.resumen_gemini("datos", "k", session=H(_Resp(200, {"candidates": []})))
    with pytest.raises(ia.IAError):
        ia.resumen_gemini("datos", "k", session=H(_Resp(200, {"candidates": [{"content": {"parts": [{}]}}]})))

    class Caida:
        def post(self, *a, **k):
            raise requests.Timeout("lento")

    with pytest.raises(ia.IAError):
        ia.resumen_gemini("datos", "k", session=Caida())


def test_reporte_pdf_con_y_sin_datos():
    from core import demo
    from core.inventario import pedido_sugerido
    from core.storage import MemoryBackend

    ahora = datetime(2026, 12, 7, 20, 0, tzinfo=UTC)
    s = Store(MemoryBackend())
    demo.cargar_demo(s, ahora=ahora)
    desde, hasta = date(2026, 11, 8), date(2026, 12, 7)
    v, i = analisis.filtrar(s.tabla(schema.VENTAS), s.tabla(schema.VENTA_ITEMS), desde, hasta)
    k = analisis.kpis(v, i)
    pedido = pedido_sugerido(s.tabla(schema.PRODUCTOS), s.tabla(schema.MOVIMIENTOS), ahora=ahora)
    pdf = reporte_pdf.generar("Estanco La Quinta", desde, hasta, k, analisis.top_productos(i),
                              analisis.por_categoria(i, s.tabla(schema.PRODUCTOS)), analisis.por_medio(v), pedido,
                              "Resumen — con raya larga y “comillas”", "07/12/2026 3:00 p. m.")
    assert pdf.startswith(b"%PDF") and len(pdf) > 3000
    vacio = tablas_vacias()
    v0, i0 = vacio[schema.VENTAS], vacio[schema.VENTA_ITEMS]
    pdf0 = reporte_pdf.generar("X", desde, hasta, analisis.kpis(v0, i0), analisis.top_productos(i0),
                               analisis.por_categoria(i0, vacio[schema.PRODUCTOS]), analisis.por_medio(v0),
                               pedido.head(0), "", "hoy")
    assert pdf0.startswith(b"%PDF")
    assert escribir_libro(vacio)[:2] == b"PK"


def test_money():
    assert parse_pesos("$ 1.250.000") == 1250000 and parse_pesos(950000.0) == 950000
    assert parse_pesos("-3.500") == -3500 and parse_pesos("12,00") == 12
    for malo in ("1,5", 10.5, "", "abc", True, None):
        with pytest.raises(DineroInvalidoError):
            parse_pesos(malo)
    assert format_cop(1040000) == "$ 1.040.000" and format_cop(-500) == "-$ 500"
    with pytest.raises(DineroInvalidoError):
        format_cop(1.0)
    assert round_half_up_pesos(2.5) == 3 and round_half_up_pesos("2.4") == 2
    assert format_percent(1, 3) == "33.3%" and format_percent(1, 0) == "—"


def test_timeutil_corte_bogota():
    noche = datetime(2026, 12, 6, 4, 30, tzinfo=UTC)  # 11:30 p. m. del 5-dic en Bogotá
    assert local_date(noche) == date(2026, 12, 5)
    assert parse_iso_utc(to_iso_utc(noche)) == noche
    assert to_iso_utc(datetime(2026, 1, 1)) == "2026-01-01T00:00:00+00:00"
    ini, fin = month_bounds_utc(2026, 12)
    assert ini.hour == 5 and fin.year == 2027
    lunes, _ = week_bounds_utc(date(2026, 12, 6))
    assert lunes.day == 30


def test_hora_colombiana():
    from core.timeutil import hora_colombiana

    assert hora_colombiana(datetime(2026, 12, 7, 20, 23, tzinfo=UTC)) == "07/12/2026 3:23 p. m."
    assert hora_colombiana(datetime(2026, 12, 7, 5, 5, tzinfo=UTC)) == "07/12/2026 12:05 a. m."


def test_token_sin_acceso_no_abre_una_base_vacia():
    """Un 404 porque el token perdió el permiso no es una base nueva."""

    class _SinPermiso(_FakeHTTP):
        def get(self, url, params=None, headers=None, timeout=None):
            return _Resp(404)

    with pytest.raises(BaseNoDisponibleError, match="no ve el repositorio"):
        Store(GitHubBackend("org/db", "tok", session=_SinPermiso())).cargar()


def test_clave_unica_se_bloquea_para_todas_las_pestanas():
    from core import auth

    auth.reiniciar_bloqueos()
    try:
        for i in range(auth.MAX_INTENTOS):
            assert not auth.entrar_clave_unica("mala", "clave-buena", ahora=float(i))
        assert not auth.entrar_clave_unica("clave-buena", "clave-buena", ahora=10.0)
        assert auth.entrar_clave_unica("clave-buena", "clave-buena", ahora=10.0 + auth.BLOQUEO_SEGUNDOS)
    finally:
        auth.reiniciar_bloqueos()
