"""Sesión que sobrevive a recargar: ficha firmada con vencimiento a las 12 horas."""
from __future__ import annotations

import json

from core import sesion
from core.auth import hash_clave

SECRETO = sesion.secreto_desde("token-de-prueba", "clave")
HUELLA = hash_clave("clave-1234", iteraciones=1_000)
T0 = 1_765_000_000


def _ficha(**cambios) -> sesion.Ficha:
    f = sesion.nueva("camila", "vendedor", HUELLA, T0)
    return sesion.Ficha(**{**f.__dict__, **cambios})


def test_firmar_y_leer_devuelve_la_misma_ficha():
    f = _ficha()
    assert sesion.leer(sesion.firmar(f, SECRETO), SECRETO) == f


def test_la_ficha_no_lleva_la_clave():
    token = sesion.firmar(_ficha(), SECRETO)
    cuerpo = sesion._desde_b64(token.split(".")[0]).decode()
    assert "clave-1234" not in cuerpo and HUELLA not in cuerpo
    assert set(json.loads(cuerpo)) == {"usuario", "rol", "huella", "inicio", "nonce", "clave_unica"}


def test_ficha_editada_o_con_otro_secreto_no_sirve():
    token = sesion.firmar(_ficha(), SECRETO)
    cuerpo, firma = token.split(".")
    datos = json.loads(sesion._desde_b64(cuerpo))
    datos["rol"] = "admin"
    falsa = sesion._b64(json.dumps(datos).encode()) + "." + firma
    assert sesion.leer(falsa, SECRETO) is None
    assert sesion.leer(token, sesion.secreto_desde("otro")) is None


def test_fichas_vacias_o_dañadas_no_sirven():
    for token in (None, "", "sin-punto", "a.b.c", "x" * 2000, "@@@.###"):
        assert sesion.leer(token, SECRETO) is None


def test_cada_entrada_tiene_su_propio_nonce():
    assert sesion.nueva("a", "admin", HUELLA, T0).nonce != sesion.nueva("a", "admin", HUELLA, T0).nonce


def test_cambio_de_clave_cambia_la_huella():
    otra = hash_clave("clave-nueva", iteraciones=1_000)
    assert sesion.huella_clave(HUELLA) != sesion.huella_clave(otra)
    assert _ficha().huella == sesion.huella_clave(HUELLA)


def test_estado_vigente_dentro_de_las_12_horas():
    assert sesion.estado(T0, T0, T0) == sesion.VIGENTE
    assert sesion.estado(T0, T0 + 6 * 3600, T0 + 6 * 3600 + 59 * 60) == sesion.VIGENTE


def test_mas_de_12_horas_sin_uso_cierra():
    assert sesion.estado(T0, T0, T0 + 12 * 3600 + 1) == sesion.CERRADA


def test_uso_seguido_a_las_12_horas_avisa_y_luego_cierra():
    ahora = T0 + 12 * 3600
    assert sesion.estado(T0, ahora - 60, ahora) == sesion.AVISO
    assert sesion.estado(T0, ahora + 29 * 60, ahora + 29 * 60) == sesion.AVISO
    assert sesion.estado(T0, ahora + 30 * 60, ahora + 30 * 60) == sesion.CERRADA


def test_ficha_del_futuro_no_sirve():
    assert sesion.estado(T0 + 3600, T0, T0) == sesion.CERRADA


def test_cookie_dura_hasta_las_12_horas():
    f = _ficha()
    assert sesion.segundos_restantes(f, T0) == 12 * 3600
    assert sesion.segundos_restantes(f, T0 + 12 * 3600 + 5) == 0


def test_salir_anula_la_ficha_aunque_el_navegador_la_guarde():
    anuladas = sesion.Anuladas()
    f, otra = _ficha(), _ficha(nonce="otro")
    assert not anuladas.anulada(f, T0)
    anuladas.anular(f)
    assert anuladas.anulada(f, T0 + 60)
    assert not anuladas.anulada(otra, T0 + 60)
    assert not anuladas.anulada(f, T0 + sesion.DURACION + sesion.GRACIA + 60)  # ya vencida: se olvida


def test_scripts_de_cookie():
    guardar = sesion.script_guardar("abc.def", 25200)
    assert "lq_sesion=" in guardar and "max-age=25200" in guardar and '"abc.def"' in guardar
    assert "SameSite=Lax" in guardar and "Secure" in guardar
    assert "max-age=0" in sesion.script_borrar()


def test_secreto_depende_de_los_secrets():
    assert sesion.secreto_desde("a", "b") == sesion.secreto_desde("a", "b")
    assert sesion.secreto_desde("a", "b") != sesion.secreto_desde("a", "c")


def _validar(token, anuladas=None, guardada=HUELLA, ahora=T0 + 60):
    return sesion.validar(token, SECRETO, anuladas or sesion.Anuladas(), lambda f: guardada, ahora)


def test_validar_retoma_la_sesion_al_recargar():
    f = _ficha()
    assert _validar(sesion.firmar(f, SECRETO)) == (f, False)


def test_validar_rechaza_clave_cambiada_usuario_quitado_y_salir():
    f = _ficha()
    token = sesion.firmar(f, SECRETO)
    assert _validar(token, guardada=hash_clave("otra-clave", iteraciones=1_000)) == (None, False)
    assert _validar(token, guardada=None) == (None, False)
    anuladas = sesion.Anuladas()
    anuladas.anular(f)
    assert _validar(token, anuladas=anuladas) == (None, False)
    assert _validar("basura") == (None, False)


def test_validar_avisa_cuando_vencio_por_las_12_horas():
    token = sesion.firmar(_ficha(), SECRETO)
    assert _validar(token, ahora=T0 + 12 * 3600) == (None, True)
