"""Información oficial de SAVA Software y enlaces de soporte por WhatsApp.

Fuente única de los datos de la empresa que muestra el programa (página
«Acerca de SAVA», barra lateral y pie de cada pantalla). Copia de `core/sava.py`
de SAVA Stock, que toma los datos del sitio oficial y del perfil público del
fundador. Si cambian allá, se cambian aquí.

Regla de SAVA (dic-2026): no se publican precios. La cotización se envía
por WhatsApp.
"""
from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import quote

EMPRESA = "SAVA Software"
PRODUCTO = "SAVA Stock"
LEMA = "Software + IA para pymes"
TITULAR = "Tu negocio, bajo control."
DESCRIPCION = (
    "Creamos programas de inventario, ventas y analítica con inteligencia artificial para pequeñas y "
    "medianas empresas del Valle del Cauca. Lo instalamos en tu local, capacitamos a tu equipo y te "
    "respondemos por WhatsApp cuando lo necesites."
)
ZONA = "Buga · Tuluá · Cali"
SEDE = "Buga, Valle del Cauca, Colombia"
FIRMA = "Software e IA para pymes · Inventarios · Ventas · Procesos"
DERECHOS = "© 2026 SAVA Software · Buga, Valle del Cauca, Colombia"

CEO_NOMBRE = "Joseph Javier Sánchez Acuña"
CEO_CARGO = "Fundador y CEO"
CEO_PERFIL = (
    "Estudiante de Ingeniería Industrial e investigador en la Universidad de los Andes y UNIMINUTO. "
    "Investiga inteligencia artificial aplicada a operaciones, inventarios y cadena de suministro, "
    "y la lleva a los negocios de la región con SAVA."
)

CORREO = "sava_software@hotmail.com"
HORARIO_SOPORTE = "lunes a domingo, de 11:00 a. m. a 10:00 p. m."  # contrato de Estanco La Quinta

WHATSAPP = "573222074527"
TELEFONO = "+57 322 207 4527"
TELEFONO_TEL = "+573222074527"
WEB = "https://savasoftware.streamlit.app"
INSTAGRAM_USUARIO = "savasoftware"
INSTAGRAM = "https://www.instagram.com/savasoftware"
INSTAGRAM_DM = "https://ig.me/m/savasoftware"
TIKTOK_USUARIO = "sava_soft"
TIKTOK = "https://www.tiktok.com/@sava_soft"
LINKEDIN = "https://www.linkedin.com/company/savasoftware/"
YOUTUBE = "https://www.youtube.com/@Giuseppe_san"
GITHUB = "https://github.com/GIUSEPPESAN21"

REDES: list[tuple[str, str]] = [
    ("WhatsApp", f"https://wa.me/{WHATSAPP}"),
    ("Instagram", INSTAGRAM),
    ("TikTok", TIKTOK),
    ("LinkedIn", LINKEDIN),
    ("YouTube", YOUTUBE),
    ("Sitio web", WEB),
]


@dataclass(frozen=True)
class Servicio:
    nombre: str
    etiqueta: str
    linea: str
    incluye: tuple[str, ...]
    mensaje: str


SERVICIOS: tuple[Servicio, ...] = (
    Servicio(
        "SAVA Stock", "Inventario y ventas con tu marca",
        "Sabes qué tienes, qué vendiste y qué debes pedir, cada día.",
        ("Vende escaneando o buscando el producto", "Te avisa antes de que algo se agote",
         "Ventas por tienda, Instagram y WhatsApp", "Cuadre de caja y reportes del mes"),
        "Hola SAVA, quiero saber cómo funciona SAVA Stock para mi negocio. Mi negocio y ciudad: ",
    ),
    Servicio(
        "SAVA NFC", "Más seguidores y reseñas",
        "Tus clientes acercan el celular y llegan a tus redes o a dejarte una reseña.",
        ("Una placa para tu mostrador o tus mesas", "Abre tu Instagram, WhatsApp o reseñas de Google",
         "Funciona sin apps: solo acercar el celular", "La programamos con tu enlace"),
        "Hola SAVA, quiero saber cómo funcionan las etiquetas SAVA NFC para mi negocio. Mi negocio y ciudad: ",
    ),
    Servicio(
        "SAVA Setup", "Instalación y capacitación",
        "Vamos a tu local, dejamos todo funcionando y enseñamos a tu equipo.",
        ("Configuramos tus computadores y celulares", "Cargamos tu inventario inicial",
         "Capacitamos a tu equipo con ejercicios reales", "Te dejamos el manual de uso"),
        "Hola SAVA, quiero saber cómo funciona la instalación SAVA Setup. Mi negocio y ciudad: ",
    ),
    Servicio(
        "SAVA Care", "Soporte y mejoras",
        "Tu programa siempre funcionando, con alguien que te responde.",
        ("Soporte directo por WhatsApp", "Copias de seguridad de tu información",
         "Corrección de fallas", "Mejoras al programa cada mes"),
        "Hola SAVA, quiero saber cómo funciona el soporte SAVA Care. Mi negocio y ciudad: ",
    ),
)


@dataclass(frozen=True)
class Plan:
    nombre: str
    etiqueta: str
    para_quien: str
    forma_pago: str
    incluye: tuple[str, ...]


# Los tres planes de SAVA, de menor a mayor. Sin precios: la cotización va por WhatsApp.
PLANES: tuple[Plan, ...] = (
    Plan(
        "SAVA Basic", "Lo esencial",
        "Negocios pequeños que quieren dejar el cuaderno y ordenar inventario y ventas hoy mismo.",
        "Suscripción con SAVA Care por 6 meses",
        ("Programa estándar, igual para todos", "Vender con lector de código de barras",
         "Inventario con alertas y pedido sugerido", "Cuadre de caja e informe en PDF", "Un acceso con clave"),
    ),
    Plan(
        "SAVA Stock", "El más elegido",
        "Negocios de hasta 10 personas que quieren su marca y entender sus números.",
        "Suscripción en 1 o 2 pagos, con SAVA Care por 6 meses",
        ("Todo lo de Basic, con su logo y colores", "Centro de inventario: cuántos días le alcanza cada producto",
         "Kardex, toma de inventario y precios por categoría", "Resumen del negocio con IA",
         "Comparativo, análisis A-B-C y productos quietos", "Pedido al proveedor listo para WhatsApp",
         "Catálogo, campos y flujos a la medida", "Ventas en Excel, producto por producto"),
    ),
    Plan(
        "SAVA Stock Licencia", "Todo incluido",
        "Empresas de más de 10 personas, con bodega, mostrador y varios usuarios.",
        "Licencia de uso permanente, en hasta 3 cuotas",
        ("Todo lo de Stock, de uso permanente", "Usuarios por rol con clave propia y trazabilidad",
         "Devoluciones, cambios y cierre de mes archivado", "Etiquetas de precio con código de barras",
         "Instalación y capacitación de hasta 10 personas", "12 meses de SAVA Care y refuerzo a los 30 días",
         "Informe de procesos de ingeniería industrial", "2 etiquetas SAVA NFC"),
    ),
)

# Comparación de los planes: (qué incluye, Basic, Stock, Licencia). "si" / "no" o un texto corto.
COMPARATIVO: tuple[tuple[str, str, str, str], ...] = (
    ("Vender, inventario, cuadre de caja e historial", "si", "si", "si"),
    ("Lector de código de barras y alertas de stock", "si", "si", "si"),
    ("Informe en PDF y pedido sugerido", "si", "si", "si"),
    ("Marca propia del negocio (logo y colores)", "no", "si", "si"),
    ("Catálogo, campos y flujos a la medida", "no", "si", "si"),
    ("Resumen del negocio con IA", "no", "si", "si"),
    ("Comparativo contra el periodo anterior", "no", "si", "si"),
    ("Productos quietos (plata parada en bodega)", "no", "si", "si"),
    ("Ventas en Excel, producto por producto", "no", "si", "si"),
    ("Centro de inventario: días que alcanza cada producto y fecha en que se agota", "no", "si", "si"),
    ("Kardex por producto (historia con saldo)", "no", "si", "si"),
    ("Toma de inventario completa en un solo paso", "no", "si", "si"),
    ("Cambio de precios por categoría con vista previa", "no", "si", "si"),
    ("Pedido al proveedor listo para WhatsApp", "no", "si", "si"),
    ("Usuarios por rol con clave propia y trazabilidad", "no", "no", "si"),
    ("Devoluciones y cambios de productos", "no", "no", "si"),
    ("Etiquetas de precio con código de barras", "no", "no", "si"),
    ("Cierre de mes con archivo histórico", "no", "no", "si"),
    ("Uso permanente del programa", "no", "no", "si"),
    ("Instalación y capacitación (SAVA Setup)", "Aparte", "Aparte", "Incluida"),
    ("Soporte y mejoras (SAVA Care)", "6 meses", "6 meses", "12 meses"),
    ("Refuerzo de capacitación a los 30 días", "no", "no", "si"),
    ("Informe de procesos de ingeniería industrial", "no", "no", "si"),
    ("Etiquetas SAVA NFC", "Aparte", "Aparte", "2 incluidas"),
    ("Tamaño del equipo", "Pequeño", "Hasta 10 personas", "Más de 10 personas"),
)



def ventajas(de: int = 0, a: int = 1) -> list[str]:
    """Funciones que el plan `a` tiene y el plan `de` no (0 Basic, 1 Stock, 2 Licencia), en el orden del comparativo."""
    return [f[0] for f in COMPARATIVO if f[1 + a] == "si" and f[1 + de] == "no"]


def _incluido(valor: str) -> bool:
    return valor == "si" or valor.lower().startswith(("incluid", "2 incluid"))


def nivel_plan(indice: int) -> tuple[int, int]:
    """(funciones y servicios incluidos, total comparado) del plan `indice` (0 Basic, 1 Stock, 2 Licencia).

    Solo cuenta las filas que se tienen o no se tienen; SAVA Care y el tamaño del equipo los traen todos.
    """
    filas = [f for f in COMPARATIVO if any(_incluido(v) or v in ("no", "Aparte") for v in f[1:])]
    return sum(_incluido(f[1 + indice]) for f in filas), len(filas)


NOTA_DIAN = "SAVA trabaja junto a tu facturador electrónico (Alegra, Siigo u otro); no emite factura ante la DIAN."


def enlace_whatsapp(mensaje: str = "") -> str:
    """Enlace directo al WhatsApp de SAVA con el mensaje ya escrito."""
    texto = " ".join(str(mensaje).split())
    return f"https://wa.me/{WHATSAPP}" + (f"?text={quote(texto)}" if texto else "")


def mensaje_soporte(negocio: str = "", pantalla: str = "", detalle: str = "") -> str:
    """Mensaje para reportar una falla: dice qué programa, qué negocio y dónde pasó."""
    partes = [f"Hola SAVA, necesito soporte con {PRODUCTO}."]
    if negocio:
        partes.append(f"Negocio: {negocio}.")
    if pantalla:
        partes.append(f"Pantalla: {pantalla}.")
    if detalle:
        partes.append(f"Qué pasó: {str(detalle)[:300]}")
    else:
        partes.append("Qué pasó: ")
    return " ".join(partes)


def enlace_soporte(negocio: str = "", pantalla: str = "", detalle: str = "") -> str:
    return enlace_whatsapp(mensaje_soporte(negocio, pantalla, detalle))


def enlace_cotizacion(plan: str = "SAVA Basic") -> str:
    return enlace_whatsapp(f"Hola SAVA, vi la demo de {PRODUCTO} y quiero cotizar {plan} para mi negocio. "
                           "Mi negocio y ciudad: ")


def pie_promocional() -> str:
    """Línea corta de promoción para el final de cada pantalla."""
    return (f"Programa hecho por {EMPRESA}: software e IA para pymes en {ZONA}. "
            "Inventario, ventas, etiquetas NFC para reseñas y seguidores, instalación y soporte.")


def enlace_diagnostico() -> str:
    return enlace_whatsapp("Hola SAVA, quiero mi diagnóstico gratis de 30 min. Mi negocio y ciudad: ")
