from __future__ import annotations

import threading
import time

import pytest

from core import schema
from core.storage import ConflictoError, MemoryBackend, Store


class LentoBackend(MemoryBackend):
    def __init__(self, demora: float = 0.05) -> None:
        super().__init__()
        self.demora = demora
        self.fallar = 0
        self.mensajes: list[str] = []

    def save(self, data, sha, mensaje):
        time.sleep(self.demora)
        if self.fallar:
            self.fallar -= 1
            raise OSError("red caída")
        self.mensajes.append(mensaje)
        return super().save(data, sha, mensaje)


def _agregar(store: Store, k: int) -> None:
    with store.transaction(f"cambio {k}") as tx:
        tx.agregar(schema.CONFIG, [{"clave": f"k{k}", "valor": str(k)}])


def test_confirma_al_instante_y_agrupa_guardados():
    b = LentoBackend(demora=0.5)
    s = Store(b, guardar_en_segundo_plano=True)
    s.cargar()
    inicio = time.perf_counter()
    for k in range(5):
        _agregar(s, k)
    # 5 guardados directos tardarían 2,5 s; el margen cubre las máquinas lentas de GitHub (antes 0,45 s fallaba allí).
    assert time.perf_counter() - inicio < 1.5
    assert len(s.tabla(schema.CONFIG)) == 5
    assert s.estado_sync().pendiente
    assert s.esperar_guardado(5)
    assert b.guardados <= 3  # varios cambios en pocos guardados
    assert len(Store(b).tabla(schema.CONFIG)) == 5
    assert not s.estado_sync().pendiente and s.estado_sync().ultimo_guardado_utc


def test_reintenta_si_la_red_falla():
    b = LentoBackend(demora=0.0)
    b.fallar = 1
    s = Store(b, guardar_en_segundo_plano=True)
    s.cargar()
    _agregar(s, 1)
    # El primer intento falla enseguida; el reintento espera 2 s, así que hay tiempo de ver el error
    # aunque la máquina de pruebas sea lenta (antes se miraba a los 0,1 s y fallaba en GitHub).
    limite = time.perf_counter() + 1.5
    while not s.estado_sync().error and time.perf_counter() < limite:
        time.sleep(0.02)
    assert s.estado_sync().error
    assert s.esperar_guardado(10)
    assert s.estado_sync().error is None


def test_conflicto_bloquea_y_se_resuelve():
    b = LentoBackend(demora=0.0)
    s = Store(b, guardar_en_segundo_plano=True)
    s.cargar()
    otro = Store(b)
    _agregar(otro, 99)  # alguien cambia la nube por fuera
    _agregar(s, 1)
    assert not s.esperar_guardado(2)
    assert s.estado_sync().en_conflicto
    with pytest.raises(ConflictoError):
        _agregar(s, 2)
    s.forzar_mi_version()
    assert s.esperar_guardado(5)
    assert list(Store(b).tabla(schema.CONFIG)["clave"]) == ["k1"]


def test_forzar_en_modo_directo():
    b = MemoryBackend()
    s = Store(b)
    s.cargar()
    _agregar(Store(b), 5)
    with pytest.raises(ConflictoError):
        _agregar(s, 1)
    s.forzar_mi_version()
    assert b.sha == s.sha


def test_memo_por_version():
    s = Store(MemoryBackend())
    llamadas = []
    calc = lambda: llamadas.append(1) or len(llamadas)  # noqa: E731
    assert s.memo("x", calc) == 1 and s.memo("x", calc) == 1
    _agregar(s, 1)
    assert s.memo("x", calc) == 2


def test_ventas_concurrentes_no_sobrevenden():
    from core.inventario import ProductoNuevo, crear_producto, stock_por_sku
    from core.ventas import ItemCarrito, VentaError, registrar_venta

    s = Store(LentoBackend(0.0), guardar_en_segundo_plano=True)
    s.cargar()
    crear_producto(s, ProductoNuevo("Ron", "Ron", "750", 60000, 40000, stock_inicial=5), rol="admin")
    ok, err = [], []

    def vender():
        try:
            registrar_venta(s, [ItemCarrito("LQ-0001", "unidad", 1)], "Nequi", edad_verificada=True, rol="admin")
            ok.append(1)
        except VentaError:
            err.append(1)

    hilos = [threading.Thread(target=vender) for _ in range(12)]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join()
    assert len(ok) == 5 and len(err) == 7
    assert stock_por_sku(s.tabla(schema.MOVIMIENTOS))["LQ-0001"] == 0
    assert s.esperar_guardado(5)
