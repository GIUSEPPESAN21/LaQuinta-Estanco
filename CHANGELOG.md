# Cambios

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
