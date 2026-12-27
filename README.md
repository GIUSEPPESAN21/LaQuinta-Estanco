# Estanco La Quinta · SAVA Stock

Programa de inventario y ventas para **Estanco La Quinta** (Cra. 8 # 5-07,
Buga, Valle del Cauca), hecho por **SAVA Software** con el plan
**SAVA Stock · suscripción**.

> SAVA no emite factura electrónica DIAN. El programa trabaja junto al
> facturador que use el negocio; el recibo que genera es un comprobante interno.

## Qué hace

| Pantalla | Para qué sirve |
|---|---|
| **Hoy** | Ventas del día frente al mismo día de la semana pasada, efectivo, alertas de stock y qué pedir. |
| **Vender** | Venta rápida con lector de código de barras o búsqueda, por unidad o por paquete (six-pack, canasta), descuento, efectivo con cambio, Nequi, Daviplata, transferencia o datáfono, confirmación de mayoría de edad y recibo en imagen para WhatsApp. |
| **Inventario** | Existencias con estado (OK, bajo mínimo, agotado), pedido sugerido, entradas de mercancía con costo promedio, ajustes por conteo, crear y editar productos, y carga masiva desde Excel con el catálogo base de un estanco. |
| **Ventas** | Historial por fechas y medio de pago, detalle, reenvío del recibo y anulación con motivo (devuelve el stock). |
| **Cuadre de caja** | Cierre diario: base + ventas en efectivo frente a lo contado, con historial. |
| **Reportes e IA** | Indicadores, ventas por día, por hora, por categoría y por producto, resumen automático o con IA (Gemini) e informe en PDF. |
| **Ajustes** | Datos del negocio, respaldo en Excel, modo demostración y paso a datos reales. |

La licencia de SAVA Stock agrega usuarios por rol; la suscripción tiene un solo acceso.

## Arquitectura

```
app.py          # solo enrutado, acceso y menú
views/          # una pantalla por archivo (solo interfaz)
core/           # lógica de negocio pura y probada, sin Streamlit
  storage.py    # libro ESTANCO_DB.xlsx en un repo privado de GitHub (API de contenidos, control por sha)
  schema.py     # hojas y columnas de la base
  inventario.py # productos, stock = Σ movimientos, entradas, ajustes, pedido sugerido
  ventas.py     # venta por unidad o paquete, anulación, recibo
  recibo_png.py # recibo de venta en imagen PNG para WhatsApp
  compartir.py  # botón que envía la imagen a WhatsApp (hoja de compartir / copiar y pegar)
  sesion.py     # sesión que sobrevive a recargar, con vencimiento a las 12 horas
  caja.py       # cuadre de caja diario
  analisis.py   # indicadores y resumen local
  ia.py         # resumen con Gemini (opcional)
  reporte_pdf.py
  catalogo.py   # catálogo base del estanco y carga masiva
  demo.py       # datos de demostración (ficticios)
  money.py / timeutil.py  # pesos enteros y hora de Bogotá
data/catalogo_estanco_base.csv  # 78 productos típicos con precios DE EJEMPLO
```

Reglas: dinero en `int` COP; cortes de día en `America/Bogota`; toda escritura
en `store.transaction()`; el stock es la suma de movimientos y nunca queda
negativo; el texto libre se limpia antes de ir a Excel.

## Desarrollo

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
streamlit run app.py          # sin secrets: modo demo, usuario "admin" o "vendedor", clave "demo1234"
ruff check . && pytest -q --cov=core
```

Despliegue y token: ver [DEPLOY.md](DEPLOY.md). Uso diario: ver [MANUAL_USUARIO.md](MANUAL_USUARIO.md).
