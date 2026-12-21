# Despliegue

La app vive en Streamlit Community Cloud y los datos en un repositorio
**privado** de GitHub (`LaQuinta-Database`). La app entra a esa base con un
token que se guarda **solo** en los secrets de Streamlit.

## 1. Repositorio de datos

1. Crear el repositorio privado `GIUSEPPESAN21/LaQuinta-Database` con un README
   (la rama `main` debe existir).
2. No hace falta subir nada más: la app crea `ESTANCO_DB.xlsx` la primera vez
   que se guarda algo (por ejemplo, al cargar la demostración).

## 2. Crear el token

1. GitHub → Settings → Developer settings → Personal access tokens →
   **Fine-grained tokens** → *Generate new token*
   (https://github.com/settings/personal-access-tokens/new).
2. Nombre: `laquinta-streamlit`. Vencimiento: 1 año (anotar la fecha para renovarlo).
3. Resource owner: `GIUSEPPESAN21`.
4. Repository access: **Only select repositories** → `LaQuinta-Database`.
5. Permissions → Repository permissions → **Contents: Read and write**
   (Metadata queda en solo lectura automáticamente).
6. Generar y copiar el token (`github_pat_...`). No se vuelve a mostrar.

El token solo puede leer y escribir ese repositorio de datos: si se filtra,
no da acceso al código ni a otros clientes.

## 3. Crear la app en Streamlit Community Cloud

1. https://share.streamlit.io → **Create app** → *Deploy a public app from GitHub*.
2. Repository: `GIUSEPPESAN21/LaQuinta-Estanco`, Branch: `main`, Main file: `app.py`.
3. App URL: `laquinta-estanco` (queda `https://laquinta-estanco.streamlit.app`).
4. Advanced settings → Python 3.12 → **Secrets**: pegar el contenido de
   `.streamlit/secrets.toml.example` con los valores reales
   (`APP_PASSWORD`, `GITHUB_TOKEN`, `GITHUB_REPO`).
5. Deploy. Entrar con la clave, ir a **Hoy** y pulsar *Cargar datos de demostración*.

Si el repositorio de código es privado, Streamlit pide permiso para leer
repositorios privados la primera vez.

## 4. Antes de operar con datos reales

El orden importa: primero se limpia la demo y después se cargan los datos reales.

1. Descargar el respaldo completo en Ajustes (por si acaso).
2. Ajustes → Opciones de demostración → *Empezar con datos reales* con «Conservar el catálogo»
   encendido. Borra ventas, movimientos y cierres de la demo, deja el stock en cero, quita los
   códigos de barras de ejemplo y marca los precios como «de ejemplo» (aviso en **Hoy**).
3. Inventario → Carga masiva → *Descargar mis productos actuales*. En Excel: corregir precio,
   costo y mínimo, escribir en `stock_inicial` lo contado en el estante y agregar filas para lo
   que falte. Subirla: los productos que ya existen se actualizan y los nuevos se crean. El aviso
   de precios de ejemplo se quita solo.
4. Códigos de barras reales: Inventario → Códigos de barras (elegir producto y pasarlo por el
   lector), o desde **Vender**, que pregunta qué producto es cuando lee un código desconocido.
5. Crear los usuarios del negocio (ver abajo) o, como mínimo, cambiar `APP_PASSWORD` por una clave del negocio.

## Varios negocios en una app (rama `feat/multinegocio-particionado`)

Una misma app puede atender a varios clientes de SAVA Stock. Cada uno se abre con `?n=<enlace>`
(`https://<la-app>.streamlit.app/?n=estanco-ana`) y guarda su base en `negocios/<enlace>/` del repositorio de datos:
`catalogo.xlsx` (productos, configuración y usuarios) y un archivo por mes en `operacion/`. El registro vive en
`negocios/_registro.json`. Sin `?n=` la app es el negocio de siempre (`ESTANCO_DB.xlsx`) y **no cambia nada**.

- **Crear un negocio:** entrar a la app principal con un usuario `maestro` → menú **Negocios** → nombre (y enlace o clave
  opcionales). El programa crea la base con el nombre y un usuario `administrador`, y muestra enlace y clave una sola vez.
  El administrador crea luego a sus vendedores en *Usuarios*. No se toca código ni se crea otro repositorio.
- **Quién entra:** cada negocio solo con sus usuarios. De los secrets entra únicamente el perfil `maestro` (soporte de SAVA);
  la clave única `APP_PASSWORD` y los demás usuarios de los secrets no abren los negocios de `?n=`.
- **Tope de guardados:** `GUARDADO_INTERVALO_S` (opcional). Sin él, los negocios de `?n=` esperan 30 s entre subidas
  (máximo 120 por hora cada uno) y el negocio principal sigue guardando cada cambio. `0` = sin espera.
- **Máximo recomendado:** 3 negocios por repositorio de datos. Para más, otro repositorio de datos y otra app con el mismo código.
- Pasos, cifras y límites: `docs/ARQUITECTURA_MULTINEGOCIO.md`.

## Usuarios y perfiles

| Perfil | Quién | Ve | Puede |
|---|---|---|---|
| `maestro` | SAVA Software | Igual que el administrador | Igual que el administrador (soporte y auditoría) |
| `admin` | Dueño del negocio | Todo el panel, incluidas **Usuarios** y **Bitácora** | Vender, inventario, anular, caja, reportes, ajustes, crear usuarios |
| `vendedor` | Trabajadores | Solo **Vender** | Cobrar ventas |

**Los trabajadores los crea el administrador dentro del programa** (menú *Usuarios*): nombre, usuario,
perfil y clave. La clave se guarda solo como huella PBKDF2 en la hoja `usuarios` de la base; nadie puede
leerla, solo cambiarla. Desactivar a alguien le cierra la sesión de inmediato; nunca se borra, para que la
bitácora siga diciendo quién hizo cada cosa.

**Todos los usuarios se crean dentro del programa**, el maestro de SAVA incluido. No hace falta correr
scripts ni pegar nada en los secrets:

1. Entrar con la clave única (`APP_PASSWORD`).
2. Menú **Usuarios** → *Crear usuario*: nombre, usuario (ej. `giuseppesan`), perfil **Maestro SAVA**,
   clave dos veces → **Crear usuario**.
3. Desde ese momento la clave única deja de servir: se entra con usuario y clave.

Mientras no exista ningún `admin` ni `maestro`, se entra con `APP_PASSWORD` (perfil administrador). Si se
desactivan todos los administradores y maestros, vuelve a valer `APP_PASSWORD` para recuperar el acceso.
La tabla `USUARIOS` de los secrets y `tools/crear_usuario.py` siguen funcionando pero son opcionales; si un
usuario está en los secrets y en el programa, valen los secrets.

La hoja `bitacora` guarda los últimos 5.000 cambios hechos con sesión iniciada (quién, cuándo y qué), y
los ingresos al programa. *Cargar datos de demostración* y *Empezar con datos reales* no borran usuarios
ni bitácora.

## Lo que se ve de Streamlit

El programa oculta con CSS los íconos de arriba a la derecha (menú ⋮, compartir, estrella, GitHub, editar).
Lo que pone la plataforma **fuera** del programa no se puede quitar desde el código:

- La insignia de abajo a la derecha con la foto y el enlace del perfil de quien desplegó la app
  (Community Cloud la muestra a todos los visitantes).
- El botón *Manage app*, que solo ve el dueño cuando entra con su cuenta.

Para que no aparezca el perfil personal hay dos caminos: desplegar desde una cuenta de GitHub/Streamlit de la
empresa, o alojar la app fuera de Community Cloud (con costo mensual).

## Suspensión por inactividad

Community Cloud duerme las apps sin visitas. Para clientes con SAVA Care,
agregar la URL al robot que mantiene activas las apps de SAVA
(`tools/despertar_apps.py` en el repositorio `sava-web`).
