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
11. Varios negocios, un solo repositorio de código: `?n=<enlace>` elige el negocio (`core/tenants.py`). Cada negocio escribe
    **solo** bajo `negocios/<enlace>/` del repositorio de datos y tiene sus propios usuarios. Máximo 3 negocios por
    repositorio de datos, y solo si cada uno guarda ≈15 veces al día o menos (Stock pesa más que Basic: ≈60 guardados/día
    llenan 1 GB en ≈3 meses; ver sección 2 y 3 de la guía); más negocios = otro repositorio de datos y otra app con el mismo código. Nunca un repositorio de
    código por cliente.
12. El negocio principal (`ESTANCO_DB.xlsx`, sin `?n=`) es el de un cliente real: no se parte por mes, no se le pone tope de
    guardados por defecto y ningún cambio de multinegocio puede alterar su comportamiento.
13. Un negocio de `?n=` se guarda partido por mes (`core/particionado.py`); el `Store` sigue viendo un libro entero. Nunca leer
    ni escribir esos archivos sin pasar por `BackendParticionado`.
14. Solo el perfil `maestro` crea negocios (`GESTIONAR_NEGOCIOS`, revalidado en `core/tenants.alta`). De los secrets, a un negocio
    de `?n=` solo entra el maestro; la clave única `APP_PASSWORD` nunca.
15. Personalizar a un cliente es **dato** (nombre, ciudad, NIT, mensaje en Ajustes). Cambios de pantallas, campos o marca propia
    de un cliente se hablan antes; no se hacen en una copia del repositorio.

## Cuando Joseph diga… (pasos exactos en `docs/ARQUITECTURA_MULTINEGOCIO.md`)

| Instrucción | Qué hacer |
|---|---|
| «Crea el negocio X» | Pantalla «Negocios» con un usuario maestro. No editar código. Entregar enlace y clave una sola vez. |
| «¿Cuánto espacio/solicitudes llevamos?» | `python tools/medir_almacenamiento.py` y la receta 5 de la guía. |
| «Ya son más de 3 negocios» | Receta 6: segundo repositorio de datos + segundo token, mismo código. |
| «Entrega al cliente (mes 6)» | Receta 8 (`tools/exportar_negocio.py`). |
| «Fusiona el multinegocio a main» | Solo si Joseph lo pide: la rama `feat/multinegocio-particionado` está probada aparte; primero revisar la lista de la sección 6 de la guía. |

