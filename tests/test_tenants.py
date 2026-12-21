"""Varios negocios en una app: registro, alta con administrador propio y aislamiento entre negocios."""
from __future__ import annotations

import pytest

from core import auth, config, schema, tenants
from core.permisos import ADMIN, MAESTRO, VENDEDOR, PermisoDenegadoError
from core.storage import ConflictoError, MemoryBackend, Store
from core.tenants import Directorio, Negocio, NegocioError

RAPIDO = 1_000


def _abrir(bases: dict[str, Store]):
    def abrir(negocio: Negocio) -> Store:
        return bases.setdefault(negocio.slug, Store(MemoryBackend()))

    return abrir


def _alta(directorio, bases, nombre="Estanco Ana", slug="", **kw):
    return tenants.alta(directorio, _abrir(bases), nombre, slug, rol=kw.pop("rol", MAESTRO),
                        iteraciones=RAPIDO, **kw)


def test_slugify_y_validacion_del_enlace():
    assert tenants.slugify("Estanco Doña Ana") == "estanco-dona-ana"
    assert tenants.validar_slug(" Ana-2 ") == "ana-2"
    for malo in ("", "con espacio", "-ana", "ana-", "a" * 41, "ñandú"):
        with pytest.raises(NegocioError):
            tenants.validar_slug(malo)
    for reservado in ("admin", "negocios", "sava", "demo"):
        with pytest.raises(NegocioError, match="reservado"):
            tenants.validar_slug(reservado)


def test_la_carpeta_del_negocio_y_su_archivo_anterior():
    n = Negocio("ana", "Estanco Ana")
    assert n.carpeta == "negocios/ana"
    assert n.ruta == "negocios/ana.xlsx"  # solo se lee: libro de un solo archivo de versiones anteriores


def test_registro_guarda_y_otro_proceso_lo_ve():
    backend = MemoryBackend()
    d = Directorio(backend)
    d.registrar(d.preparar("Estanco Ana", ""))
    otro = Directorio(backend)
    assert [n.slug for n in otro.listar()] == ["estanco-ana"]
    assert otro.obtener("ESTANCO-ANA").nombre == "Estanco Ana"
    assert otro.obtener("no-existe") is None


def test_no_se_repite_el_enlace_ni_se_acepta_un_nombre_vacio():
    d = Directorio(MemoryBackend())
    d.registrar(d.preparar("Estanco Ana", "ana"))
    with pytest.raises(NegocioError, match="Ya existe"):
        d.preparar("Otro", "ana")
    for nombre in ("", "   ", "x" * 61):
        with pytest.raises(NegocioError, match="nombre"):
            d.preparar(nombre, "otro")


def test_dos_personas_creando_a_la_vez_no_se_pisan():
    backend = MemoryBackend()
    a, b = Directorio(backend), Directorio(backend)
    a.registrar(a.preparar("Uno", "uno"))
    b.registrar(b.preparar("Dos", "dos"))  # b tenía el registro viejo: reintenta con el nuevo
    assert {n.slug for n in Directorio(backend).listar()} == {"uno", "dos"}


def test_registrar_el_mismo_enlace_dos_veces_falla_y_el_conflicto_se_agota():
    d = Directorio(MemoryBackend())
    n = d.preparar("Ana", "ana")
    d.registrar(n)
    with pytest.raises(NegocioError, match="Ya existe"):
        d.registrar(n)

    class Rebelde(MemoryBackend):
        def save(self, data, sha, mensaje):
            raise ConflictoError("siempre")

    with pytest.raises(NegocioError, match="al mismo tiempo"):
        Directorio(Rebelde()).registrar(Negocio("x", "X"))


def test_alta_crea_la_base_con_nombre_y_un_administrador_que_puede_entrar():
    bases: dict[str, Store] = {}
    d = Directorio(MemoryBackend())
    hecho = _alta(d, bases)
    assert hecho.negocio.slug == "estanco-ana" and hecho.usuario == "administrador" and len(hecho.clave) == 10
    base = bases["estanco-ana"]
    assert config.leer(base)["negocio.nombre"] == "Estanco Ana"
    directorio = auth.combinar(auth.Directorio({}), base.tabla(schema.USUARIOS).to_dict("records"))
    assert auth.iniciar_sesion(directorio, "administrador", hecho.clave).ok
    assert directorio.usuarios["administrador"][0].rol == ADMIN
    assert hecho.clave not in base.tabla(schema.USUARIOS).to_dict("records")[0].values()  # solo la huella
    assert [n.slug for n in d.listar()] == ["estanco-ana"]


def test_alta_con_clave_propia():
    bases: dict[str, Store] = {}
    hecho = _alta(Directorio(MemoryBackend()), bases, clave="clave-propia-1")
    assert hecho.clave == "clave-propia-1"


def test_solo_el_maestro_crea_negocios():
    d = Directorio(MemoryBackend())
    for rol in (ADMIN, VENDEDOR):
        with pytest.raises(PermisoDenegadoError):
            _alta(d, {}, rol=rol)
    assert d.listar() == []


def test_si_falla_a_medias_no_queda_registrado_un_negocio_que_no_abre():
    d = Directorio(MemoryBackend())

    def abrir(negocio):
        raise ValueError("sin conexión")

    with pytest.raises(ValueError, match="sin conexión"):
        tenants.alta(d, abrir, "Ana", rol=MAESTRO, iteraciones=RAPIDO)
    assert d.listar() == []


def test_cada_negocio_tiene_sus_propios_usuarios():
    bases: dict[str, Store] = {}
    d = Directorio(MemoryBackend())
    a = _alta(d, bases, "Estanco Ana")
    b = _alta(d, bases, "Estanco Beto")
    dir_a = auth.combinar(auth.Directorio({}), bases["estanco-ana"].tabla(schema.USUARIOS).to_dict("records"))
    assert auth.iniciar_sesion(dir_a, "administrador", a.clave).ok
    assert not auth.iniciar_sesion(dir_a, "administrador", b.clave).ok  # la clave de Beto no abre Ana
    assert bases["estanco-ana"] is not bases["estanco-beto"]


def test_el_maximo_recomendado_es_tres():
    assert tenants.MAX_RECOMENDADO == 3
