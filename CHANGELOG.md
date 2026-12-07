# Cambios

## 0.3.0 · 2026-12-07
- Diseño de marca: contenido centrado (ancho máximo 1240 px), letra base de 19 px, franja negra con borde dorado
  en cada pantalla y logo provisional «Estanco La Quinta» en la barra lateral.
- Sello pequeño de SAVA Software (logo y datos de contacto) al final de la barra lateral y en Ajustes.
- Vender: las tarjetas se acomodan solas al ancho (2 por fila en portátil, 3 en monitor grande) y ya no se
  cortan los botones +1 / ×6 / ×30.
- Hoy: tres indicadores grandes que no se cortan en portátil; el ticket promedio pasa a la nota de abajo.
- Sin íconos de Streamlit arriba a la derecha (menú, compartir, GitHub, estrella). El botón para volver a abrir
  la barra lateral se mantiene.

## 0.2.0 · 2026-12-07
- Más rápido: cada venta se confirma al instante y la nube se actualiza en segundo plano (varias ventas seguidas
  se agrupan en un solo guardado, con reintento si se cae internet y sin sobrescribir si el archivo cambió por fuera).
- Cálculos de pantalla guardados por versión de la base; la pantalla Vender se redibuja sola sin recargar la app;
  PDF y Excel se generan solo al pulsar descargar.
- Letra más grande, tarjetas de producto más claras, botones − / + en la cuenta, medio de pago y billetes en un toque.
- Indicador en la barra lateral: «Todo guardado en la nube» / «Guardando…» / «Sin conexión».

## 0.1.0 · 2026-12-07
- Demo inicial de SAVA Stock para Estanco La Quinta: venta por unidad y paquete con lector de código de barras,
  inventario con alertas y pedido sugerido, cuadre de caja, reportes con PDF y resumen con IA, catálogo base de
  78 productos y datos de demostración.
- Base de datos en repositorio privado de GitHub con token en los secrets.
