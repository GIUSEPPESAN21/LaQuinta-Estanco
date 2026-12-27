# Manual de uso · Estanco La Quinta

## Entrar
Cada persona entra con su usuario y su clave. El **administrador** ve todo el panel. El **vendedor** ve
**Vender**, **Mi turno** y **Mis ventas**: cobra ventas, abre y cierra su turno de caja y deja avisos, pero no cambia precios ni inventario, no anula ventas (las
pide) y no ve reportes. Su nombre y
perfil aparecen en la barra lateral. Después de 5 claves erradas, ese usuario espera 15 minutos. Los usuarios los
crea y los edita el administrador en el menú **Usuarios**.

## Usuarios (administrador)
- Arriba ve cuántos usuarios hay activos, de administración, vendedores y desactivados.
- **Buscar** encuentra a la persona mientras escribe: por nombre, usuario, teléfono, documento o cargo (no
  importan tildes ni mayúsculas). Debajo puede filtrar por **Perfil** y por **Estado**.
- **Nuevo usuario**: escriba el nombre y el programa le propone el usuario para entrar (ej. `ana.gomez`); puede
  cambiarlo. Elija el perfil (Maestro SAVA, Administrador o Vendedor) y escriba la clave dos veces (mínimo 8
  caracteres). La barra de **Seguridad de la clave** le dice si es muy fácil o segura. En *Datos de contacto*
  puede poner cargo, teléfono, documento y correo (opcional).
- Cree primero **su propio** usuario administrador. Después, uno por cada trabajador: así cada venta y cada
  cambio quedan a nombre de quien los hizo. En cuanto exista un administrador o un maestro, la clave única
  deja de servir y todos entran con usuario y clave.
- **Editar** en la tarjeta de una persona abre una ventana con cuatro pestañas:
  - *Datos*: nombre, cargo, teléfono, documento, correo y una nota. El usuario para entrar no cambia, para
    que la bitácora siempre sepa quién hizo qué. Si corrige el nombre de alguien que está adentro, sigue
    adentro y ve su nombre nuevo.
  - *Clave*: clave nueva, dos veces, con la barra de seguridad. La anterior deja de servir al guardar.
  - *Perfil y acceso*: cambiar de perfil, y Desactivar o Activar. Desactivar saca a la persona del programa
    al momento; no se borra nada y se puede volver a activar. Nadie cambia su propio perfil ni se desactiva.
  - *Actividad*: quién lo creó, cuántos cambios ha guardado y sus últimos cambios.
- La pestaña **Bitácora** muestra quién cambió qué y cuándo.
- SAVA tiene su propio usuario con perfil **Maestro SAVA**: puede lo mismo que el administrador y sirve para
  dar soporte y corregir fallas.

## Hoy (administrador)
Ventas del día comparadas con el mismo día de la semana pasada, lo más vendido y, a la derecha, el inventario:
cuántos productos están agotados (por categoría), los que **se venden y no hay**, y **Qué pedir primero**.
Los botones llevan directo a Existencias filtrado en agotados, a Conteo o al pedido completo.

## Vender
1. Escanee el código de barras (se agrega 1 unidad sola) o escriba parte del nombre: «aguila lata», «antioqueño media».
   Si el lector lee un código que el programa no conoce, al administrador le pregunta qué producto es y lo guarda;
   el vendedor ve un aviso para que el administrador lo registre.
2. Use **+1** para una unidad o **×6 / ×30** para vender el paquete completo (six-pack, canasta).
3. Ajuste cantidades en la cuenta, ponga el descuento si aplica y elija el medio de pago.
4. En efectivo, escriba o toque lo que le entregaron: el programa calcula el cambio.
5. Marque que verificó la mayoría de edad y pulse **Cobrar**.
   Si la cuenta lleva más unidades de las que hay en el sistema, no deja cobrar: registre la entrada de
   mercancía o corrija el conteo en Inventario.
6. Toque **Enviar imagen por WhatsApp**. En el celular, elija WhatsApp y el chat del cliente. En el computador se copia la imagen y se abre el chat del cliente (si escribió su celular): pegue con Ctrl+V y envíe. El recibo es interno; la factura electrónica se hace con su facturador.

## Mis ventas (vendedor)
- Arriba: cuánto vendió **usted** hoy, cuántas ventas y cuánto en efectivo. Solo cuenta sus ventas. Si el
  administrador le puso meta, una barra muestra cuánto lleva y cuánto le falta.
- **Mis ventas de hoy**: toque «Ver» para reenviar el recibo o **pedir anulación** con el motivo. La venta no se
  anula hasta que el administrador la apruebe.
- **Avisar al administrador**: «Se está acabando un producto» (elija el producto) o «Nota para el equipo» (se acabó
  el hielo, un cliente encargó…). Las notas las ve también el que recibe el siguiente turno.
- **Mis avisos**: si el administrador ya los vio, aprobó o rechazó, con su respuesta.

## Novedades (administrador)
- **Por revisar**: los avisos de los vendedores. Una anulación pedida se aprueba con «Anular venta» (los productos
  vuelven al inventario) o se rechaza con una respuesta. Faltantes y notas se marcan como vistos.
  El número entre paréntesis en el menú dice cuántos avisos esperan.
- **Ventas por vendedor**: cuánto vendió cada uno el día que elija y qué porcentaje de su meta cumplió. Abajo,
  en «Metas diarias de los vendedores», se pone o se cambia la meta de cada uno (0 = sin meta).
- **Historial**: los avisos ya resueltos de los últimos 7 días, con quién los revisó.

## Inventario
- **Existencias**: qué hay, qué está bajo el mínimo y qué está agotado. Se descarga en Excel.
- **Entrada de mercancía**: agregue cada producto de la factura del proveedor (por unidad o por paquete, con su
  costo; puede buscarlo pasando el código por el lector) y guarde todo junto. Si algo falla, no entra nada.
- **Conteo**: escriba en «Contado» lo que hay de verdad. Sirve para un solo producto (botella rota, merma:
  búsquelo por nombre) o para contar una categoría entera. Muestra la diferencia en unidades y en pesos y guarda
  todos los ajustes juntos, con el motivo.
- **Productos**: crear un producto nuevo o editar uno (precio, costo, mínimo, código, desactivarlo).
- **Códigos de barras**: elija el producto y páselo por el lector para guardar su código real.
- **Carga masiva**: descargue *mis productos actuales*, corrija precios, costos y conteo en Excel y súbala.
  Lo que ya existe se actualiza y lo nuevo se crea. Deje `stock_inicial` vacío para no tocar el stock.

## Centro de inventario (administrador)
- **Salud del inventario**: cuántos días le alcanza cada producto y qué se agota primero. Empiece por los
  que dicen «Agotado» o «Se agota pronto».
- **Kardex**: elija un producto y vea todo lo que entró y salió. Sirve para explicar una diferencia.
- **Precios por categoría**: cuando el proveedor sube la lista, ponga el porcentaje y revise la vista previa.
- **Pedido al proveedor**: elija cuántos días de ventas mirar y para cuántos días quiere mercancía; copie el
  texto y péguelo en el chat del proveedor. En **Hoy**, «Armar el pedido completo» lo abre directo.

## Mi turno (vendedor)
1. Al llegar, cuente el sencillo del cajón y pulse **Abrir turno** con esa base.
2. Venda normal. Si saca plata del cajón (proveedor, hielo, domicilio, retiro del dueño), anótela en
   **Salidas de efectivo** de su turno.
3. Al irse, cuente todo el efectivo del cajón (con la base), escríbalo y pulse **Cerrar turno**. El programa le
   dice si cuadra, sobra o falta.
- Solo hay un turno abierto a la vez: el siguiente vendedor abre el suyo cuando el anterior cerró.
- Si el administrador encendió la regla, no se puede vender sin abrir el turno.

## Cuadre de caja
**Pestaña Turnos** (administrador): el turno abierto en vivo (ventas, salidas y efectivo esperado), cada turno
cerrado con su diferencia, y la revisión: elija el turno, vea sus ventas y salidas y pulse **Marcar como
revisado** (con una nota si hubo faltante). Si un vendedor se fue sin cerrar, ciérrelo desde ahí con el conteo.
En **Reglas del turno** decide si el vendedor debe abrir turno para vender y si cuenta a ciegas.

**Pestaña Cierre del día**:
Al cerrar, escriba la base con la que abrió y el efectivo contado. El programa dice si cuadra, sobra o falta.
- **Salidas de efectivo**: si saca plata del cajón (pago a un proveedor, hielo, un domicilio, retiro del dueño),
  regístrela el mismo día en Cuadre de caja. Se resta del efectivo esperado. Una salida mal escrita se puede borrar
  mientras la caja siga abierta.
- Después de cerrar la caja de un día ya no se pueden anular ventas de ese día ni registrar salidas. Si devuelve
  plata de una venta de un día cerrado, regístrela como salida de hoy y haga un ajuste de inventario.

## Reportes
Elija el periodo y vea ventas, utilidad, horas fuertes y productos estrella. Descargue el informe en PDF.

## Ventas
Busque una venta, reenvíe el recibo o anúlela con el motivo (las unidades vuelven al inventario).

## Acerca de SAVA
- Menú **Acerca de SAVA**: quiénes somos, servicios, planes y cómo escribirnos. Soporte por WhatsApp
  todos los días de 11:00 a. m. a 10:00 p. m.; el número está también al final de la barra lateral.

## Sesión
Si recarga la página, sigue adentro sin volver a escribir la clave. La sesión se cierra sola con más de 12 horas sin uso. Si la usan seguido, a las 12 horas sale un aviso para recargar la página e iniciar sesión de nuevo. Para cerrar antes, toque **Salir**.
