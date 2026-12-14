# Reglas de este repositorio (Estanco La Quinta · SAVA Stock)

1. Dinero siempre `int` COP (`core.money`). Nada de `float`.
2. Cortes de día/semana/mes en `America/Bogota` (`core.timeutil`); nunca `datetime.now()` en `core/`.
3. Toda escritura dentro de `Store.transaction()`; si algo falla no queda nada a medias.
4. Stock = Σ `movimientos`; nunca negativo; cada cambio deja una fila de movimiento.
5. Texto libre por `core.textos.limpiar()` antes de guardar.
6. `core/` sin Streamlit, con pruebas (cobertura ≥ 85 %); `views/` solo interfaz; `ruff check .` limpio.
7. Estilo con `.streamlit/config.toml` (todo blanco, texto #1F2937, azul #1D4ED8; sin negro ni dorado) y el CSS mínimo de `views/ui.py`; sin `st.dataframe` ni `st.data_editor`: listas con `views/tarjetas.py` (tarjetas, renglones y etiquetas de color)
   (solo selectores `data-testid` y clases propias `.lq-*`); nunca `.st-emotion-cache-*`.
8. Secretos solo en `st.secrets`; nunca datos reales ni tokens en el repositorio.
9. SAVA no emite factura electrónica DIAN.
10. Rapidez: cálculos de pantalla con `store.memo()` (por versión de la base), pantallas interactivas en `st.fragment`,
    archivos pesados (PDF, Excel) con `download_button(data=callable)`.
