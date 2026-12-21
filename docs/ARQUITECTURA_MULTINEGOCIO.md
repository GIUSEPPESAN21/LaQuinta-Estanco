# Arquitectura multinegocio de SAVA Stock

**Estado:** rama `feat/multinegocio-particionado`, probada aparte. **No está fusionada a `main`**: `main` es la app de un
cliente real (Estanco La Quinta) y la decisión de fusionar es de Joseph (sección 6).

Manual para Joseph y para cualquier agente que trabaje en este repo. Cuando llegue una instrucción de la lista de recetas
(sección 4), se hace tal cual está escrito. Si no cabe en ninguna receta, se cuenta y se pregunta antes de inventar.

## 1. La idea

| Pieza | Regla |
|---|---|
| Código | **Un solo repositorio** (`LaQuinta-Estanco`). Nunca uno por cliente. |
| Datos | Un repositorio **privado** de datos con **como máximo 3 negocios** (y solo si son de poco movimiento: ver sección 3). Si hay más, otro repositorio de datos, no otro de código. |
| Un negocio | Una carpeta: `negocios/<enlace>/catalogo.xlsx` (productos, configuración y usuarios) + `negocios/<enlace>/operacion/AAAA-MM.xlsx` (movimientos, ventas, ítems, cierres, salidas de caja, turnos, bitácora y novedades de ese mes). |
| Entrada | `https://<app>.streamlit.app/?n=<enlace>`. Sin `?n=` es el negocio principal (`ESTANCO_DB.xlsx`), **igual que siempre**. |
| Registro | `negocios/_registro.json` (enlace y nombre de cada negocio). |
| Usuarios | Cada negocio tiene los suyos (hoja `usuarios` de su base). De los secrets entra a un negocio **solo el perfil `maestro`** (soporte de SAVA). La clave única `APP_PASSWORD` nunca abre un negocio de `?n=`. |
| Token | **Un token por repositorio de datos**, no uno por cliente. Cada negocio solo escribe en su carpeta. |

## 2. Cifras medidas

El `Store` tiene todo el libro en memoria y cada guardado reescribe el archivo completo, así que con un solo Excel el
peso de cada guardado crece con todo el historial. Se midió en Basic con el mismo mecanismo (un guardado por venta,
6 meses, perfumería con 15 ventas al día): 460 MB escritos con un libro único contra 97 MB partido por mes (4,7 veces
menos), y con una tienda general de 30 ventas y 60 guardados al día: 3.528 MB contra 681 MB (5,2 veces menos).

Stock tiene más hojas que Basic y una bitácora que deja una fila por guardado (acotada a 5.000 filas), así que se midió
aparte (`python tools/medir_almacenamiento.py`, código real, sin red):

| Caso (6 meses, simulación con el código real) | Guardados | Libro único | Partido por mes | Ahorro |
|---|---|---|---|---|
| 10 ventas/día, 15 guardados/día | 2.715 | 471 MB (327 KB por guardado al final) | **235 MB** (148 KB) | 2,0 veces |
| 30 ventas/día, 60 guardados/día | 10.860 | 5.066 MB (826 KB) | **2.185 MB** (291 KB) | 2,3 veces |
| 30 ventas/día, 60 guardados/día, solo el primer mes | 1.800 | 197 MB (188 KB) | 207 MB (194 KB) | ninguno |

«MB escritos» es la suma de lo que se sube al repositorio de datos (los `.xlsx` ya vienen comprimidos, así que git casi no
los comprime ni los resume: es una cota razonable del crecimiento, no una medida del repositorio real). Son simulaciones, no
clientes reales. Dos hechos importantes:

- **Stock pesa más que Basic y que Fidelización** (en la simulación de Basic con 15 ventas/día fueron 97 MB en 6 meses; aquí
  con 10 ventas/día, 235 MB). Cada guardado de Stock también reescribe la bitácora (hasta 5.000 filas), los turnos y los
  ítems de venta. No se midió qué parte pesa más; hipótesis: la bitácora.
- **El mes 1 no mejora**: el corte mensual solo ayuda cuando el historial ya es grande. El ahorro real aparece desde el mes 2 o 3.

Límites del lado de GitHub (documentación oficial; revisarlos antes de prometer algo a un cliente):
- API autenticada: 5.000 solicitudes por hora por token.
- Límite secundario: cerca de 500 solicitudes que crean contenido por hora (y 80 por minuto). GitHub no aclara si se cuenta
  por token, por repositorio o por usuario: se deja margen.
- Repositorio: recomendado por debajo de 1 GB, y 5 GB como tope fuerte.

## 3. Presupuesto de capacidad

Con las cifras de la sección 2 (valores por negocio, 6 meses):

| Movimiento del negocio | Crecimiento | Un negocio llega a 1 GB en | Tres negocios en el mismo repositorio llegan a 1 GB en |
|---|---|---|---|
| ~15 guardados/día (10 ventas) | ≈ 39 MB/mes | ≈ 2 años | ≈ 8 meses |
| ~60 guardados/día (30 ventas) | ≈ 364 MB/mes | ≈ 3 meses | **menos de 1 mes** |

**Consecuencia: en Stock, «máximo 3 negocios por repositorio de datos» solo vale para negocios de poco movimiento
(≈15 guardados al día o menos).** Para un negocio de 60 guardados al día: un repositorio de datos para él solo y, antes de
los 3 meses, exportar y limpiar (receta 7) o pasar a Postgres (receta 9). Con la estimación de Joseph de 100 a 150 solicitudes
por hora por negocio, la cuenta es todavía peor: ese ritmo no cabe en GitHub como base de datos. Antes de prometerle Stock a un
cliente de mucho movimiento hay que medir su ritmo real (receta 5).

- **Guardados por hora** por negocio de `?n=` ≤ 3600 / `GUARDADO_INTERVALO_S`. Con 30 s son 120; tres negocios, 360, por debajo
  de los ~500. El primer guardado tras un rato quieto sale de inmediato y los siguientes se agrupan. El negocio principal sigue
  guardando cada cambio (sin tope), salvo que se fije `GUARDADO_INTERVALO_S` en sus secrets.
- **Crecimiento del repositorio** ≈ guardados al día × peso del guardado. El corte mensual hace que el peso dependa del mes en
  curso y no de todos los anteriores; no reduce la cantidad de guardados. Un negocio muy movido sigue escribiendo cientos de MB
  por año: ver el cálculo con las cifras de arriba y la receta 7.
- Riesgo asumido del tope: si la app se cae dentro de una ráfaga, se pierden los últimos segundos aún no subidos (como máximo
  `GUARDADO_INTERVALO_S`). «Salir» y el cierre normal sí suben todo.

## 4. Recetas (pasos exactos)

**1. Crear un negocio.** Entrar a la app principal (sin `?n=`) con un usuario `maestro` → menú **Negocios** → nombre del negocio
(enlace y clave opcionales) → «Crear negocio». Copiar enlace, usuario `administrador` y clave: se muestran una sola vez. El
administrador crea después a sus vendedores en *Usuarios*. No se toca código ni se crea ningún repositorio.
Verifica: abrir `?n=<enlace>` y entrar con ese usuario.

**2. Cambiar la clave del administrador de un negocio.** Entrar a ese negocio con el administrador o con un `maestro` →
*Usuarios* → cambiar clave.

**3. Retirar un negocio.** La pantalla «Negocios» todavía no tiene botón de pausa ni de borrado. Primero receta 8 (copia para el
cliente), luego quitar su entrada de `negocios/_registro.json` en el repositorio de datos y, si Joseph lo decide, borrar la carpeta
`negocios/<enlace>/`. Mientras tanto basta con no entregar el enlace.

**4. Personalizar para un cliente.** Es **dato**: nombre, ciudad, dirección, WhatsApp, NIT y mensaje del recibo, en *Ajustes* del
propio negocio. Lo que no se pueda con esos campos (categorías, medios de pago, pantallas, marca) **no se hace en una copia del
repositorio**: se habla primero (ver «Limitaciones» en la sección 6).

**5. Medir capacidad.**
1. Tamaño del repositorio de datos: `gh api repos/<dueño>/<datos> --jq .size` (KB).
2. Proyección: `python tools/medir_almacenamiento.py --meses 12 --ventas-dia <N> --guardados-dia <M>`.
3. Si el repositorio pasa de 500 MB, o la proyección dice que pasa de 1 GB en menos de 12 meses → receta 7.

**6. Más de 3 negocios.** Crear un segundo repositorio **privado** de datos, un token fine-grained solo sobre ese repositorio
(Contents: read & write) y una **segunda app de Streamlit con el mismo código** cuyos secrets apunten a ese repositorio
(`GITHUB_REPO`, `GITHUB_TOKEN`) y tengan un usuario `maestro`. El código sigue siendo el mismo repo; no hay fork.

**7. Repositorio de datos que crece.** En orden: (a) fijar `GUARDADO_INTERVALO_S` en 120 o más (agrupa más guardados; no se ha
medido cuánto); (b) exportar los meses cerrados con la receta 8 y borrarlos de `operacion/` (los archivos viejos no se vuelven a
escribir, pero siguen ocupando espacio en el historial de git); (c) si aun así pasa de 1 GB, mover ese negocio a otro repositorio
de datos (receta 6) o a Postgres gratuito (receta 9).

**8. Exportar o entregar un negocio (copia de seguridad, mes 6).**
`GITHUB_TOKEN=<token> python tools/exportar_negocio.py --repo <dueño>/<datos> --negocio <enlace> --salida libro.xlsx`.
Solo lee. El libro trae todas las hojas y todos los meses. Para entregarlo: crear el repositorio privado de datos del cliente,
subir `libro.xlsx` como `ESTANCO_DB.xlsx` y apuntar los secrets de su app a ese repositorio (la app sin `?n=` abre ese libro).
SAVA Care cubre 6 meses; después el mantenimiento es por solicitud.

**9. Cuándo pasar a Postgres (Neon gratis).** No antes de necesitarlo. Señales: más de 3 negocios en el mismo repositorio, más de
500 MB, o guardado lento para el cajero. Neon gratis: 100 CU-hora al mes y 1 GB por proyecto (verificar en neon.com/pricing antes
de decidir). Implica un `Backend` nuevo (el `Store` y las pantallas no cambian) y pruebas; es un trabajo aparte.

**10. GitHub responde 403 o 429.** Es el límite secundario. No reintentar en bucle: esperar, subir `GUARDADO_INTERVALO_S` y revisar
si hay más de 3 negocios o un token compartido con otra app.

## 5. Reglas que no se rompen

Ver `CLAUDE.md` (reglas 1 a 15). Las que más importan aquí: el negocio principal no cambia de comportamiento, cada negocio
escribe solo en su carpeta, solo el maestro crea negocios, y nunca se crea un repositorio de código por cliente.

## 6. Antes de fusionar a `main` (decisión de Joseph)

Lo que cambia respecto a `main`, para revisarlo con calma:
- `core/storage.py`: `Store(intervalo_minimo=)`. Con el valor por omisión (0) el comportamiento es el mismo.
- `core/permisos.py`: capacidad nueva `GESTIONAR_NEGOCIOS`, solo del maestro. Un test existente (`test_maestro_es_igual_al_administrador`)
  cambió para decir exactamente eso.
- `app.py`: elige el negocio por `?n=`, no arrastra la sesión de un negocio a otro, «Salir» vuelve al mismo negocio, el logo del
  estanco solo se muestra en la app principal y aparece **Negocios** para el maestro.
- `views/contexto.py`: construye la base partida de los negocios de `?n=` y fija el tope solo para ellos.
- Archivos nuevos: `core/tenants.py`, `core/particionado.py`, `views/negocios.py`, `tools/medir_almacenamiento.py`,
  `tools/exportar_negocio.py`, pruebas y esta guía.

Para fusionar con seguridad: probar primero en una app de Streamlit aparte apuntando a un repositorio de datos de prueba, crear un
negocio, entrar, vender y cerrar caja; recién después fusionar. La app de La Quinta no necesita ningún secreto nuevo.

**Limitaciones conocidas de esta rama:**
- El código sigue siendo el de un estanco: categorías de producto (`schema.CATEGORIAS`), medios de pago y la verificación de edad
  están en el código y valen igual para todos los negocios. Para un cliente de otro rubro hay que moverlas a configuración por
  negocio; **no está hecho**.
- El título de la pestaña del navegador dice «Estanco La Quinta · SAVA Stock» en todos los negocios, y los negocios de `?n=` no
  muestran el logo del estanco (muestran su nombre).
- «Negocios» no tiene pausa ni borrado (receta 3).

## 7. Mapa del código

- `core/tenants.py`: negocio, registro `negocios/_registro.json`, `alta()` (crea base, administrador y registro).
- `core/particionado.py`: `BackendParticionado` (catálogo + un libro por mes, escribe solo lo que cambió), `ArchivosGitHub`, `ArchivosMemoria`.
- `core/storage.py`: `Store` (todo en memoria, transacciones, guardado en segundo plano con `intervalo_minimo`).
- `views/contexto.py`: elige el negocio por `?n=`, arma el `Store` y fija el tope de guardados.
- `views/negocios.py`: pantalla del maestro. `app.py`: enrutado, sesión y acceso.
- `tools/medir_almacenamiento.py`, `tools/exportar_negocio.py`: medir y exportar.
