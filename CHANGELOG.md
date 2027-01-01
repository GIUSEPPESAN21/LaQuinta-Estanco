# Cambios

## Tarjeta de SAVA integrada al programa · 1-ene-2027
- La tarjeta «Hecho por SAVA Software» toma fondo, borde, letra y botones de la paleta del programa y es más discreta. Ya no
  lleva grafito, verde de WhatsApp ni degradado de Instagram fijos. El logo va en negro sobre claro y en blanco sobre oscuro.

## La sesión se conserva al recargar · 2027-01-01
- En la nube, al recargar la página se volvía a pedir la clave: Streamlit Community Cloud no le pasa la cookie a la app. Ahora
  la lee el navegador (`views/ficha_navegador.py`) y el servidor la valida con la misma firma. «Salir» la sigue anulando.

## Datos de SAVA al día · 2027-01-01
- TikTok (@sava_soft) y YouTube (@savasoftware) llevan a las cuentas vigentes.
- SAVA NFC se presenta como chip con página web y pago Bre-B, sin reseñas de Google.
- Los planes dicen lo mismo en todos los programas: el color y el logo del negocio también vienen en Basic.

## Lema en la portada · 1-ene-2027
- La pantalla de SAVA muestra el lema «SAVA Lleva La Tecnología A Tu Negocio Para Hacerlo Crecer» en
  lugar de la frase anterior. Los botones y mensajes dicen «visita gratis». Una prueba impide que vuelvan los textos viejos.

## Sesión de 12 horas · 2026-12-27
- La sesión ahora dura **12 horas** desde que se entra (antes 7) y se cierra sola con más de 12 horas sin uso.
  Sigue sobreviviendo a recargar la página con la ficha firmada. Pedido de Joseph: que los usuarios no tengan que
  iniciar sesión tan seguido. La duración es una sola constante, `core.sesion.HORAS`, y los avisos la leen de ahí.
  «Salir», el cambio de clave, de perfil o desactivar al usuario siguen cerrando la sesión como antes.

## Fluidez, aviso «Cambio guardado» y escáner con la cámara · 2026-12-27
- **Aviso «Cambio guardado»** cada vez que algo queda guardado: venta, entrada de mercancía, toma de inventario,
  precios, productos, códigos, caja, turnos, usuarios y ajustes. Lleva el detalle («Cambio guardado · Venta V-12
  por $ 18.500»). Se muestra aunque la pantalla se recargue justo al guardar. Si se cae internet aparece «Sin
  internet: los cambios quedan guardados aquí y se suben solos cuando vuelva», y al volver «Volvió internet: todo
  quedó guardado en la nube» (`core/avisos.py`).
- **Conexión con la nube más firme**: cada lectura y guardado en GitHub reintenta solo hasta 3 veces ante fallas
  pasajeras (red caída, 429, 5xx) con espera creciente, y espera como máximo 6 s para conectar. Si un guardado
  llegó a GitHub pero la respuesta se perdió, el programa lo reconoce por la huella del archivo y ya no lo toma
  como «la base cambió fuera del programa» (antes eso bloqueaba las ventas hasta resolverlo en Ajustes). Si al abrir
  no hay red, sale «Reintentar» en vez de un error.
- **Escáner con la cámara del celular** (mismo lector de SAVA Stock, @zxing/library, sin internet y sin enviar
  fotos): en Vender, Entrada de mercancía, Crear un producto y Códigos de barras. En Vender, un código que no está
  registrado abre la pregunta «¿Qué producto es?» para asignarlo (solo administrador), así se van cargando los
  códigos de los 621 productos mientras se vende.
- **Computador**: en Vender la cuenta queda fija a la derecha mientras se buscan productos.

## Colores y tarjeta de SAVA · 2026-12-22
- Tarjeta de SAVA nueva: logo oficial en blanco, nombre, lema y botones de WhatsApp e Instagram, con una franja del color del negocio.

## 1.5.0 · 2026-12-16 · recibo en imagen directo a WhatsApp, sesión que no se cierra y más rapidez
- **Enviar imagen por WhatsApp** (botón verde, gratis, sin servicios externos): en el celular abre la hoja de
  compartir del teléfono; se toca WhatsApp, se elige el chat y la imagen del recibo sale con el resumen. En el
  computador copia la imagen y abre el chat del cliente en WhatsApp Web: se pega con Ctrl+V. Si el navegador
  no permite ninguna de las dos, descarga la imagen y abre el chat. «Descargar imagen» queda de respaldo.
  Está al terminar una venta y en el detalle de Ventas y de Mis ventas (`core/compartir.py`).
- **La sesión ya no se cierra al recargar la página.** Al entrar se guarda en el navegador una ficha firmada
  (no lleva la clave). Se cierra sola con más de 7 horas sin uso. Si la usaron seguido, a las 7 horas aparece
  el aviso «recargue la página e inicie sesión de nuevo» y media hora después se cierra. «Salir» anula la
  ficha, y también deja de servir si al usuario le cambian la clave, el perfil o lo desactivan. Igual para
  administrador y vendedor (`core/sesion.py`).
- **Más rapidez al cobrar**: registrar una venta pasa de 67 ms a 19 ms dentro del programa con dos meses de
  datos (1.200 ventas), porque ya no se copian ni se revisan todas las tablas en cada venta, solo las que
  cambian. Al recargar ya no se escribe «Inició sesión» en la base.
- **Recibo más liviano**: la imagen pesa unos 30 KB en vez de 85–110 KB (paleta de 64 colores, se ve igual) y
  se dibuja en 64 ms en vez de 103 ms; carga y se envía más rápido por datos móviles.

## 1.4.0 · 2026-12-15 · todo centrado, mismas medidas y recibo en imagen
- **Logo de SAVA completo y nítido**: el archivo anterior venía recortado (se cortaban el ala del colibrí y la
  última A). Ahora es el logo original completo en alta resolución, más grande en la barra lateral y en
  «Acerca de SAVA», y también va al pie del recibo en imagen.
- **Sin el lema «Software + IA para pymes»**: se quitó del pie de cada pantalla y de «Acerca de SAVA», sin
  reemplazarlo por otro.
- **Recibo en imagen (PNG) para WhatsApp**, pedido por el cliente: comprobante de venta con el nombre, la
  dirección, la ciudad, el NIT y el WhatsApp del negocio (los que estén en Ajustes), número V-…, fecha y hora,
  quién atendió, forma de pago, detalle con cantidad, valor unitario y total, subtotal, descuento, TOTAL,
  recibido y cambio, y el mensaje del pie, con el logo de SAVA al final. Dice «Documento no válido como factura electrónica» (SAVA no emite
  factura DIAN). Las ventas anuladas salen con sello rojo «ANULADA». Al terminar una venta se ve la imagen y el
  botón **Descargar recibo en imagen**; también en el detalle de Ventas y de Mis ventas. El botón verde abre
  WhatsApp con el resumen; la imagen se adjunta en ese chat (un navegador no puede adjuntarla solo).
  Se dibuja en `core/recibo_png.py` con las mismas letras de la app; no cambia la base.
- **Encabezado de cada pantalla centrado**: título, subtítulo y etiqueta al centro, con la franja azul arriba.
- **Títulos de sección, notas cortas y pestañas al centro** en todas las pantallas (Hoy, Vender, Inventario,
  Centro de inventario, Ventas, Novedades, Cuadre de caja, Reportes, Usuarios, Ajustes).
- **Indicadores iguales**: cada fila de cifras es una rejilla de columnas del mismo ancho y del mismo alto, con
  el título y la cifra centrados. Ya no se cortan con «…» (antes: «Valor del inventario (a…», «$ 38.255…»).
  Centro de inventario (Salud, Kardex, Precios) y Conteo usan la misma fila de indicadores que el resto.
- **Tarjetas con botones** (Vender, Ventas, Mis ventas, Novedades, Usuarios, Conteo): rejilla de columnas
  iguales; todas las tarjetas de una fila miden lo mismo y los botones quedan abajo, alineados. Si la última
  fila queda incompleta, sus tarjetas conservan el mismo ancho que las demás. En Vender el texto de cada
  producto va centrado.
- **Botones sueltos** (Descargar en Excel, Descargar informe en PDF, Abrir turno, Guardar…) al centro y con el
  mismo ancho mínimo. Los selectores de periodo (Reportes, Centro de inventario) también van al centro.
- Solo cambia la presentación (CSS de `views/ui.py`): no cambia ningún cálculo ni la base, y la rapidez de
  1.3.0 se mantiene (no se agregan recargas ni elementos).

## 1.3.0 · 2026-12-15 · programa más limpio, más rápido y con letra nueva
- **Letra nueva**: Inter para todo el texto y Poppins para los títulos, servidas desde el mismo programa
  (`static/fuentes/`, licencia SIL OFL), sin depender de Google. Las cifras usan dígitos del mismo ancho,
  así los montos quedan alineados en listas y tarjetas.
- **Hoy**: el aviso de agotados ya no es una lista larga en rojo. Muestra cuántos productos están en cero de
  cuántos activos, etiquetas por categoría, los que **se venden y no hay** (últimos 30 días) y dos botones:
  **Ver agotados** (abre Existencias ya filtrado) y **Contar productos**. Si casi todo está en cero, explica que
  lo más probable es que falte contarlos. «Qué pedir» pasa a **Qué pedir primero** (los 6 que más se venden) con
  el botón **Armar el pedido completo**, que abre Centro de inventario → Pedido al proveedor.
- **Inventario** pasa de 8 a 6 pestañas: Existencias, Entrada de mercancía, **Conteo**, **Productos**, Códigos
  de barras y Carga masiva.
  - Se quitó «Qué pedir»: repetía **Centro de inventario → Pedido al proveedor**, que además deja elegir los
    días, las categorías y copiar el texto para WhatsApp.
  - **Conteo** une «Ajuste por conteo» (Inventario) y «Toma de inventario» (Centro): sirve para un solo producto
    (botella rota, merma) o para contar una categoría entera, y guarda todo junto.
  - **Productos** une «Nuevo producto» y «Editar producto».
- **Centro de inventario** queda con 4 pestañas: Salud, Kardex, Precios por categoría y Pedido al proveedor.
- **Mis ventas** solo aparece para el vendedor: el administrador ya ve lo mismo en Ventas y Novedades.
- **Reportes**: sin clave de IA configurada no se muestra el botón apagado de «resumen con IA» y el menú dice
  «Reportes».
- **Ajustes**: se quitó el bloque «Acerca del programa», que repetía la página Acerca de SAVA. El sello de SAVA
  en la barra lateral queda corto (logo, WhatsApp y derechos); el resto está en Acerca de SAVA.
- Menú agrupado (Día a día, Inventario, Control, Configuración) y siempre abierto completo.
- **Más rápido**: Inventario y Centro de inventario arman solo la pestaña abierta (con los 621 productos reales,
  Inventario pasó de 67 ms y 78 KB por clic a 10 ms y 8 KB; Centro, de 57 ms y 48 KB a 34 ms y 15 KB). Hoy,
  la lista de usuarios y los cálculos del día se hacen una vez por cambio en la base y no en cada clic; el
  aviso de guardado en la nube revisa cada 8 s en vez de 4.

## 1.2.0 · 2026-12-15 · gestión completa de usuarios
- **Usuarios** es ahora una pantalla interactiva: resumen arriba (activos, administración, vendedores,
  desactivados), búsqueda que responde mientras se escribe y filtros por perfil y estado.
- Cada persona se ve en una tarjeta con sus iniciales, perfil, estado, teléfono, documento, correo y su último
  cambio. **Editar** abre una ventana con *Datos*, *Clave*, *Perfil y acceso* y *Actividad*.
- Ya se puede **corregir el nombre** y guardar **cargo, teléfono, documento, correo y una nota** de cada
  persona. El usuario para entrar no cambia, para que la bitácora siga diciendo quién hizo qué.
- **Nuevo usuario** propone el usuario a partir del nombre (Ana Gómez → `ana.gomez`) y avisa si ya existe.
- Barra de **seguridad de la clave** al crear o cambiar una clave (muy corta, muy fácil, débil, aceptable,
  buena, muy segura). Las claves siguen guardándose solo como huella cifrada.
- Si el administrador le corrige el nombre a alguien que tiene la sesión abierta, esa persona sigue adentro y
  ve su nombre nuevo (antes la sacaba del programa). Cambiar el perfil o desactivar sí la saca, como antes.
- La base guarda cinco columnas nuevas en la hoja `usuarios` (telefono, documento, correo, cargo, nota). Las
  bases que no las tienen abren igual y las agregan solas al guardar.

## 1.1.0 · 2026-12-15 · Metas diarias del vendedor
- **Novedades → Ventas por vendedor → Metas diarias de los vendedores**: el administrador le pone a cada vendedor
  cuánto debería vender en un día (0 = sin meta). Se guardan en la hoja `config` (claves `meta.diaria.<usuario>`),
  sin hoja nueva.
- En **Ventas por vendedor** cada vendedor con meta muestra el porcentaje cumplido (verde si ya la cumplió).
- En **Mis ventas**, el vendedor ve una barra con su meta de hoy, el porcentaje y cuánto le falta.

## 1.0.0 · 2026-12-15 · Lanzamiento en Estanco La Quinta
- Programa en operación con datos reales: con la base fuera del modo demostración, Ajustes ya no muestra
  «Cargar datos de demostración» ni «Empezar con datos reales», así nadie borra la base real por error.
- Reúne el cuadre por turno (0.14.0) y Mis ventas y Novedades (0.15.0).

## 0.15.0 · 2026-12-15 · Mis ventas del vendedor y Novedades
- **Mis ventas** (vendedor y administrador): lo que vendí hoy (total, cuántas, efectivo y otros medios), mis ventas
  del día con el recibo, **pedir anulación** con motivo, **avisar que un producto se acaba** y **notas para el
  equipo**, y el estado de mis avisos con la respuesta del administrador.
- **Novedades** (administrador): avisos por revisar con el número en el menú, aprobar o rechazar anulaciones
  (aprobar anula la venta y devuelve el stock; si la caja de ese día o el turno de la venta ya se cerró, no deja
  y el aviso sigue por revisar con la explicación), ventas por vendedor del día e historial de 7 días.
- Hoja nueva `novedades` en la base; las bases existentes la crean solas al guardar.
- En Ventas, cada venta muestra el usuario que la registró.

## 0.14.0 · 2026-12-15 · turno de caja del vendedor
- Nueva pantalla **Mi turno** (todos los perfiles): el vendedor abre el turno con la base del cajón, anota las
  salidas de efectivo de su turno y lo cierra escribiendo el efectivo que contó. Un turno que pasa de la
  medianoche no se parte en dos días.
- Cada venta y cada salida guardan **quién la hizo** y **en qué turno** (columnas `vendedor` y `turno_id` en ventas, `usuario` y `turno_id` en salidas; las
  ventas anteriores quedan con turno 0).
- Un solo cajón: solo puede haber un turno abierto a la vez. El administrador puede cerrar un turno que quedó
  abierto.
- **Cuadre de caja** tiene dos pestañas: *Turnos* (turno abierto en vivo, turnos cerrados en tarjetas con
  «Cuadra / Sobran / Faltan» y «Por revisar», detalle con las ventas y salidas del turno y botón «Marcar como
  revisado» con nota) y *Cierre del día* (el cuadre de siempre).
- Reglas del turno (Cuadre de caja → Turnos → Reglas del turno): *el vendedor debe abrir su turno antes de
  vender* (apagada por defecto) y *conteo a ciegas* (encendida: el vendedor no ve el efectivo esperado hasta
  que cierra).
- Un turno cerrado no cambia: no se le anulan ventas ni se le borran salidas. El cierre del día espera a que
  se cierre el turno abierto de ese día.

## 0.13.0 · 2026-12-14 · tarjetas en lugar de tablas
- Ninguna pantalla usa ya las tablas de Streamlit. Los productos, el pedido, la salud del inventario, los precios
  y los cierres de caja se ven en **tarjetas** con el dato principal grande y el estado en una etiqueta de color
  (OK, Bajo mínimo, Agotado, Se agota pronto, Margen bajo, Vende a pérdida, Sobrestock, Sin ventas).
- Las listas cortas (lo más vendido, medios de pago, salidas, kardex, bitácora, renglones de la factura) se ven
  como **renglones** con el nombre a la izquierda y el valor a la derecha.
- Las listas largas muestran 12 tarjetas y un botón «Ver más»; Existencias, Salud del inventario y Toma de
  inventario tienen búsqueda por nombre o código.
- Ventas: cada venta es una caja con «Ver»; el detalle, el recibo por WhatsApp y la anulación se abren en una
  ventana encima.
- Toma de inventario: una caja por producto con su casilla «Contado»; lo escrito se guarda aunque cambie de
  página o de categoría, y muestra «Sobran» o «Faltan» en cada caja.
- Las descargas a Excel y todos los valores en pesos siguen iguales.
## 0.12.0 · 2026-12-14 · Acerca de SAVA
- Nueva pantalla **Acerca de SAVA** (todos los perfiles): quiénes somos, servicios (Stock, NFC, Setup, Care),
  los tres planes con el del negocio resaltado, fundador y contacto. Traída de «Conozca SAVA» de SAVA Stock.
- Barra lateral: WhatsApp, correo, sede, redes de SAVA y derechos reservados.
- Pie de SAVA al final de cada pantalla, también en la de acceso, con enlace a WhatsApp.
- Datos de la empresa en un solo lugar: `core/sava.py`.

## 0.11.0 · 2026-12-14 · maestro igual al administrador y creado desde el programa
- El perfil **Maestro SAVA** tiene exactamente los mismos permisos que el administrador.
- El administrador también ve la **Bitácora** (pestaña en Usuarios).
- Todos los usuarios, el maestro incluido, se crean en **Usuarios → Crear usuario**: ya no hace falta correr
  `tools/crear_usuario.py` ni pegar bloques en los secrets.
- *Cambiar un usuario* permite elegir cualquiera de los tres perfiles.

## 0.10.0 · 2026-12-14 · centro de inventario
- Pantalla **Centro de inventario** (administrador y maestro), traída de SAVA Stock:
  - Salud del inventario: cuántos días le alcanza cada producto, cuándo se agota, plata en bodega a costo y a
    precio, sobrestock y productos con margen bajo o a pérdida, con puntaje de 0 a 100.
  - Kardex: la historia de cada producto con entradas, salidas y saldo después de cada movimiento.
  - Toma de inventario: conteo de muchos productos a la vez, guardado todo junto o nada.
  - Precios por categoría: subir o bajar en porcentaje con redondeo, con vista previa del margen.
  - Pedido al proveedor: texto listo para copiar en WhatsApp (el programa no lo envía).

## 0.9.0 · 2026-12-14 · usuarios desde el programa y perfil maestro
- Pantalla **Usuarios** (administrador): crear trabajadores con nombre, usuario, perfil y clave; cambiar
  clave, cambiar perfil, desactivar y activar. Las claves van solo en huella PBKDF2 en la hoja `usuarios`.
- Perfil **Maestro SAVA** (solo desde los secrets): todo lo del administrador más la **Bitácora**, con quién
  cambió qué y cuándo (últimos 5.000 cambios e ingresos).
- El acceso suma los usuarios de los secrets y los del programa; los secrets mandan si se repiten. Una fila
  editada a mano con perfil maestro o clave en texto no deja entrar.
- Cargar la demostración o empezar con datos reales ya no borra usuarios ni bitácora.

## 0.8.0 · 2026-12-13 · interfaz blanca y vista de celular
- Interfaz toda blanca: sin negro ni dorado. Barra lateral blanca, títulos y textos en gris oscuro muy legible y
  botones en azul (#1D4ED8); los secundarios con borde azul. La franja de cada pantalla es blanca con borde azul.
- Celular más cómodo: letra base algo menor (15 px en pantallas pequeñas), menos márgenes, indicadores de dos en dos
  y tarjetas de Vender de dos por fila con sus botones lado a lado. Las pantallas quedan entre una cuarta parte y la mitad más cortas.
- Vender en celular: arriba aparece el total de la cuenta con un enlace «Ir a cobrar» que baja hasta la cuenta.
- Computador: se mantiene el mismo acomodo; solo cambian los colores.

## 0.7.0 · 2026-12-13 · entrada de mercancía por factura
- Entrada de mercancía con varios productos: se arma la factura del proveedor línea por línea (unidades o
  paquetes, costo por unidad, búsqueda por nombre o código de barras) y se guarda toda junta, todo o nada.
  Muestra el total de la factura y permite quitar la última línea o vaciar.

## 0.6.0 · 2026-12-13 · caja completa
- Salidas de efectivo en Cuadre de caja, solo administrador (pago a proveedor, compra para el local, domicilio, retiro del dueño,
  otro con detalle). Se restan del efectivo esperado y quedan en el cierre (columna «Salidas»).
- Con la caja del día cerrada ya no se pueden anular ventas de ese día ni registrar o borrar salidas, para que
  un cuadre firmado no cambie después.
- La base de datos gana la hoja `salidas_caja` y la columna `salidas_efectivo` en los cierres; las bases
  anteriores abren igual.

## 0.5.0 · 2026-12-13 · puesta en marcha con datos reales
- Carga masiva que actualiza: descarga «mis productos actuales», se corrigen precios, costos y conteo en Excel
  y al subirla los productos existentes se actualizan (por código o por nombre + presentación) y los nuevos se
  crean, todo o nada. `stock_inicial` vacío no toca el stock; un número deja un ajuste por la diferencia.
- *Empezar con datos reales* quita los códigos de barras de ejemplo y deja un aviso en Hoy mientras los precios
  sigan siendo los de ejemplo.
- Lector de código de barras: pestaña Inventario → Códigos de barras, y en Vender un código desconocido pregunta
  qué producto es, lo guarda y lo agrega a la cuenta.
- Vender bloquea el cobro cuando la cuenta lleva más unidades de las que hay en el sistema y dice cuál producto
  falta. Solo el administrador registra códigos nuevos; el vendedor ve un aviso.
- DEPLOY.md: orden correcto para pasar de la demo a los datos reales.

## 0.4.0 · 2026-12-13
- Perfiles de acceso: **Administrador** (todo el panel: Hoy, Vender, Inventario, Ventas, Cuadre de caja,
  Reportes e IA, Ajustes) y **Vendedor** (solo Vender; entra directo a la caja).
- Cada persona entra con su usuario y su clave. Las claves se guardan solo como huella PBKDF2-SHA256 con sal
  propia (600.000 vueltas), nunca en texto. Se crean con `tools/crear_usuario.py`.
- El permiso se revisa también por dentro: aunque alguien abra una pantalla por enlace directo, el vendedor no
  puede crear ni editar productos, registrar entradas, ajustar stock, anular ventas, cerrar caja ni cambiar los
  datos del negocio.
- 5 intentos fallidos bloquean ese usuario 15 minutos; el mensaje no dice si el usuario existe.
- La barra lateral muestra quién inició sesión y con qué perfil.
- Compatible con lo de antes: sin la lista `USUARIOS` se sigue entrando con la clave única `APP_PASSWORD`
  (perfil administrador).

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
