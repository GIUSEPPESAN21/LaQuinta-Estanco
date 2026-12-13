from __future__ import annotations

from datetime import UTC, datetime

import pytest

from core.inventario import ProductoNuevo, crear_producto
from core.storage import MemoryBackend, Store

# Sábado 5-dic-2026, 9:00 p. m. en Bogotá = domingo 6-dic 02:00 UTC.
AHORA = datetime(2026, 12, 6, 2, 0, tzinfo=UTC)


@pytest.fixture
def store() -> Store:
    s = Store(MemoryBackend())
    s.cargar()
    return s


@pytest.fixture
def store_con_productos(store: Store) -> Store:
    crear_producto(
        store,
        ProductoNuevo(
            nombre="Águila",
            categoria="Cerveza",
            presentacion="Lata 330 ml",
            precio_venta=3500,
            costo=2400,
            stock_minimo=12,
            codigo_barras="2000000000017",
            unidades_paquete=6,
            precio_paquete=20000,
            stock_inicial=30,
        ),
        ahora=AHORA, rol="admin"
    )
    crear_producto(
        store,
        ProductoNuevo(
            nombre="Aguardiente Blanco del Valle",
            categoria="Aguardiente",
            presentacion="Botella 750 ml",
            precio_venta=52000,
            costo=38500,
            stock_minimo=4,
            stock_inicial=5,
        ),
        ahora=AHORA, rol="admin"
    )
    return store
