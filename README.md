# FERREMAS

[![Pruebas](https://github.com/Gegs-12358/ferreteria/actions/workflows/pruebas.yml/badge.svg)](https://github.com/Gegs-12358/ferreteria/actions/workflows/pruebas.yml)

Tienda en línea para una distribuidora de productos de ferretería y construcción, hecha con microservicios. Proyecto del caso FERREMAS de la asignatura Integración de Plataformas (Duoc UC).

---

## 1. Descripción del proyecto

FERREMAS vende herramientas, materiales de construcción y equipos de seguridad. El caso pide llevar la venta a internet e integrar el sistema con plataformas externas: pago con Webpay, conversión de moneda con los valores del Banco Central y una API de productos documentada.

La solución separa el sistema en cinco servicios, cada uno con su tecnología y su base de datos, que se comunican con tokens JWT firmados:

* Catálogo con 25 categorías, búsqueda, ofertas y productos destacados.
* Carrito con precios en pesos, dólares, euros o yuanes.
* Pago con **Webpay Plus**, transferencia bancaria o tarjeta internacional (Stripe).
* Flujo del pedido por rol: pago, aprobación, preparación en bodega, despacho y entrega.
* Inventario con imágenes, historial de precios y alerta de poco stock.
* Pedidos entre sucursales.
* Reportes de ventas y newsletter con las ofertas.
* Usuarios y roles, auditoría y recuperación de contraseña por correo.

### Perfiles

| Rol | Qué puede hacer |
| --- | --- |
| **Cliente** | Se registra, compra, paga y sigue sus pedidos. Puede suscribirse al newsletter. |
| **Vendedor** | Aprueba o rechaza pedidos, los despacha, responde las consultas de los clientes y consulta el stock. |
| **Bodeguero** | Prepara los pedidos, los entrega al vendedor, mantiene el inventario y registra pedidos entre sucursales. |
| **Contador** | Confirma los pagos por transferencia, registra las entregas y ve los reportes de ventas. |
| **Administrador** | Todo lo anterior, más usuarios, newsletter y auditoría. |

El administrador inicial se crea con su nombre y su RUT, como pide el caso: entra como `nombre.apellido` con el RUT de contraseña y debe cambiarla antes de usar el sistema.

---

## 2. Estado del proyecto

Funciona de punta a punta con Docker en un equipo local: los cinco servicios se levantan con un comando y una prueba automática recorre una compra completa (sección 10). **No está publicado en un servidor.**

* Pruebas automáticas: 222, con cobertura sobre 97 % en los cinco servicios.
* Pagos: Webpay funciona en el ambiente de integración de Transbank; para cobrar de verdad hacen falta las credenciales de un comercio.
* Moneda: los valores vienen de mindicador.cl, que publica los del Banco Central. Conectar directamente la API oficial del Banco Central queda pendiente (necesita una cuenta en si3.bcentral.cl).
* Instalación en un servidor con HTTPS: [`docs/DESPLIEGUE.md`](docs/DESPLIEGUE.md).
* Historial de cambios: [`docs/CAMBIOS.md`](docs/CAMBIOS.md).

---

## 3. Pantallas

| Pantalla | Para qué sirve | Roles |
| --- | --- | --- |
| **Inicio y catálogo** | Ofertas, destacados y las 25 categorías, con búsqueda. | Todos, sin cuenta |
| **Carrito y pago** | Cantidades, total en la moneda elegida y pago con Webpay, transferencia o tarjeta. Al pagar muestra la boleta. | Cliente |
| **Mis compras** | Pedidos del cliente con su estado. | Cliente |
| **Pedidos** | Los pedidos que le toca atender a cada rol, con sus botones (aprobar, preparar, despachar, confirmar pago, registrar entrega). | Vendedor, Bodeguero, Contador |
| **Pedidos entre sucursales** | Registrar y ver traspasos de productos entre sucursales. | Bodeguero (registra), Vendedor |
| **Inventario** | Crear, editar y eliminar productos con imagen, oferta y destacado. Botón **Precios** con el historial de cada producto. | Administrador, Bodeguero |
| **Bodega** | Stock de cada producto con búsqueda y alerta de poco stock. El precio abre el historial de precios. | Vendedor, Bodeguero, Administrador |
| **Historial de precios** | Cada cambio de precio u oferta: antes, después, variación, quién y cuándo. | Personal |
| **Contacto y mensajes** | El cliente deja una consulta; los vendedores la ven y la marcan como respondida. | Todos / Vendedor, Administrador |
| **Reportes** | Ventas, ticket promedio, ventas por mes y medio de pago, más vendidos, pedidos por estado y poco stock, con fechas y descarga CSV. | Administrador, Contador |
| **Newsletter** | Mensaje con vista previa, lista opcional de ofertas, confirmación y registro de envíos. | Administrador |
| **Usuarios** | Crear personal con contraseña temporal, editar, cambiar el rol, correo personal y eliminar. | Administrador |
| **Auditoría** | Quién hizo qué y desde qué IP, con filtros. | Administrador |
| **Cuenta** | Registro, inicio de sesión, cambio de contraseña y "¿Olvidaste tu contraseña?". | Todos |

---

## 4. Tecnologías

| Capa | Tecnología |
| --- | --- |
| Servicios en Java | Java 17, Spring Boot 3.5, Spring Security, JPA, springdoc-openapi (Swagger) |
| Servicios en Python | Python 3.12, Django 5, Django REST Framework, Gunicorn, WhiteNoise |
| Bases de datos | PostgreSQL 17 (auth, pedidos, pagos), MySQL 8.4 (productos), SQLite (tienda) |
| Pagos | Webpay Plus REST (Transbank), Stripe Checkout y webhooks |
| Integraciones | mindicador.cl (valores del Banco Central), correo SMTP |
| Pantallas | HTML, Bootstrap 5, JavaScript |
| Infraestructura | Docker Compose, GitHub Actions, Dependabot |
| Pruebas | JUnit 5, MockMvc, JaCoCo, unittest de Django, coverage.py |

---

## 5. Cómo ejecutar el proyecto localmente

Necesitas Docker con Docker Compose.

```bash
cp .env.example .env    # y completa las claves
docker compose up --build
```

La tienda queda en http://localhost:8080. Al arrancar se crean los roles y el administrador inicial: con `ADMIN_NOMBRE="Juan Pérez"` y `ADMIN_RUT=12.345.678-5`, entra como `juan.perez` con su RUT de contraseña y la tienda le exige cambiarla antes de seguir. Sin `STRIPE_SECRET_KEY` funciona todo menos el pago con tarjeta.

### 5.1 Datos de ejemplo

Para ver la tienda con contenido, carga el catálogo de ejemplo (24 productos con foto, de distintas categorías, algunos en oferta y otros destacados en el inicio):

```bash
set -a; . ./.env; set +a
python3 scripts/datos_demo.py                 # solo el catálogo
python3 scripts/datos_demo.py --con-usuarios  # además, una cuenta por rol para probar
```

Con `--con-usuarios` crea `vendedor@ferremas.cl`, `bodeguero@ferremas.cl`, `contador@ferremas.cl` y `cliente@ferremas.cl` con una clave temporal al azar que se muestra en pantalla. Cada uno debe cambiarla en su primer inicio de sesión.

`scripts/prueba_docker.py` recorre una compra completa contra los servicios levantados y al terminar borra lo que creó. GitHub Actions lo corre en cada cambio. Con `--limpiar-anteriores` borra los datos de prueba que hayan quedado de corridas antiguas.

### 5.2 Pago con Webpay (Transbank)

Funciona sin configurar nada: si `WEBPAY_*` está vacío, `pagos` usa el ambiente de integración de Transbank con sus credenciales públicas de prueba. En el carrito elige **Webpay** y paga con los datos de prueba de Transbank:

| Dato | Valor |
|---|---|
| Tarjeta Visa | `4051 8856 0044 6623`, CVV `123`, cualquier fecha futura |
| Autenticación del banco | RUT `11.111.111-1`, clave `123` |

El pedido queda pagado solo si Transbank responde `AUTHORIZED` con código `0` y la orden y el monto coinciden con el pedido. Si el cliente cancela, se le acaba el tiempo o el banco rechaza, el pedido se anula. Para producción se cambian `WEBPAY_URL`, `WEBPAY_CODIGO_COMERCIO` y `WEBPAY_LLAVE_SECRETA` por los del comercio.

### 5.3 Pago con tarjeta y webhook de Stripe (opcional)

1. En el panel de Stripe, en modo de prueba, copia la clave secreta (`sk_test_...`) a `STRIPE_SECRET_KEY` en `.env`.
2. Obtén la firma del webhook y cópiala a `STRIPE_WEBHOOK_SECRET`:
   ```bash
   docker compose run --rm stripe listen --print-secret
   ```
3. Levanta todo junto con el reenviador de avisos:
   ```bash
   docker compose --profile stripe up -d
   ```
4. Paga con la tarjeta de prueba `4242 4242 4242 4242`. `docker compose logs stripe` muestra cada aviso con la respuesta de `pagos`.

### 5.4 Comandos útiles

```bash
docker compose ps                                        # estado de los servicios
docker compose logs -f fronted                           # registros de la tienda
docker compose logs fronted | grep restablecer | tail -1 # último enlace para recuperar la contraseña (sin SMTP)
docker compose exec fronted python manage.py shell -c "from django.core.cache import cache; cache.clear()"  # desbloquear el login
python3 scripts/prueba_docker.py --limpiar-anteriores    # borrar datos de pruebas antiguas
./scripts/cobertura.sh                                   # pruebas y cobertura de los cinco servicios
docker compose down                                      # detener (los datos quedan en los volúmenes)
```

### 5.5 Sin Docker (Windows / PowerShell)

Requisitos: Java 17, Python 3.11 o superior, PostgreSQL 17, MySQL 8 y Git.

#### 0. Crear la clave compartida

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Usa el mismo resultado como `JWT_SECRET` en los cinco servicios y no lo subas al repositorio.

#### 1. Configurar variables de entorno

**auth:**
```powershell
$env:JAVA_HOME="C:\Program Files\Eclipse Adoptium\jdk-17.0.20.8-hotspot"
$env:PATH="$env:JAVA_HOME\bin;$env:PATH"
$env:DB_USER="postgres"
$env:DB_PASSWORD="tu_password_postgresql"
$env:JWT_SECRET="la-clave-del-paso-0"
$env:ADMIN_EMAIL="admin@ferremas.cl"     # opcional: crea el primer administrador
$env:ADMIN_PASSWORD="una-clave-larga"
cd auth
.\mvnw.cmd spring-boot:run
```

**productos:**
```powershell
$env:JAVA_HOME="C:\Program Files\Eclipse Adoptium\jdk-17.0.20.8-hotspot"
$env:PATH="$env:JAVA_HOME\bin;$env:PATH"
$env:DB_USER="root"
$env:DB_PASSWORD="tu_password_mysql"
$env:JWT_SECRET="la-clave-del-paso-0"
cd productos
.\mvnw.cmd spring-boot:run
```

#### 2. Crear los archivos `.env` para los servicios Django

**pagos/pagos/.env:**
```
STRIPE_SECRET_KEY=sk_test_tu_clave_aqui
PAGOS_DB_NAME=pagosbd
PAGOS_DB_USER=pagos_
PAGOS_DB_PASSWORD=tu_password
PAGOS_DB_HOST=localhost
PAGOS_DB_PORT=5432
DJANGO_SECRET_KEY=cualquier-texto-largo
JWT_SECRET=la-clave-del-paso-0
DJANGO_DEBUG=True
```

**pedidos_ms/pedidos_ms/.env:**
```
PEDIDOS_DB_NAME=pedidosdb
PEDIDOS_DB_USER=pedidosuser
PEDIDOS_DB_PASSWORD=tu_password
PEDIDOS_DB_HOST=localhost
PEDIDOS_DB_PORT=5432
DJANGO_SECRET_KEY=cualquier-texto-largo
JWT_SECRET=la-clave-del-paso-0
DJANGO_DEBUG=True
```

**fronted/ferremas_project/.env:**
```
DJANGO_SECRET_KEY=cualquier-texto-largo
JWT_SECRET=la-clave-del-paso-0
DJANGO_DEBUG=True
```

#### 3. Instalar dependencias y migrar

```powershell
# pagos
cd pagos && & ".\venv\Scripts\Activate.ps1"
pip install -r requirements.txt
python manage.py migrate && python manage.py runserver

# pedidos_ms
cd pedidos_ms && & ".\venv\Scripts\Activate.ps1"
pip install -r requirements.txt
python manage.py migrate && python manage.py runserver 8001

# fronted
cd fronted && & ".\venv\Scripts\Activate.ps1"
pip install -r requirements.txt
python manage.py migrate && python manage.py runserver 8080
```

#### 4. Roles y primer administrador

`auth` crea los roles al arrancar. Con `ADMIN_NOMBRE` y `ADMIN_RUT` crea el administrador inicial (usuario `nombre.apellido`, contraseña = RUT, con cambio obligatorio en el primer inicio de sesión). `ADMIN_EMAIL` y `ADMIN_PASSWORD` crean un administrador con correo, pensado para pruebas automáticas.

---

## 6. Arquitectura de la solución

```text
                         ┌──────────────────────────┐
     Navegador  ───────▶ │  fronted (tienda) :8080  │  Django · sesión con el token JWT
                         └────┬────────┬────────┬───┘
                              │        │        │
             ┌────────────────┘        │        └───────────────┐
             ▼                         ▼                        ▼
   ┌───────────────────┐   ┌─────────────────────┐   ┌────────────────────┐
   │  auth :8084       │   │  productos :8085    │   │  pedidos_ms        │
   │  Spring Boot      │   │  Spring Boot        │◀──│  Django REST       │
   │  usuarios, JWT    │   │  catálogo, stock,   │   │  pedidos, estados, │
   │  PostgreSQL       │   │  historial precios  │   │  reportes          │
   └───────────────────┘   │  MySQL              │   │  PostgreSQL        │
                           └─────────────────────┘   └─────────▲──────────┘
                                                               │
                                                     ┌─────────┴──────────┐
                     Transbank · Stripe  ◀────────── │  pagos             │
                                                     │  Django REST       │
                                                     │  Webpay, Stripe    │
                                                     │  PostgreSQL        │
                                                     └────────────────────┘
```

* El navegador solo habla con la tienda. La tienda guarda el token en la sesión del servidor y lo agrega al llamar a los demás servicios.
* `auth` firma los tokens; los otros cuatro servicios verifican la firma con la misma clave (`JWT_SECRET`) y deciden los permisos según el rol.
* Entre servicios se usa un token de rol `SERVICIO` de un minuto (por ejemplo, `pedidos_ms` descuenta stock en `productos` y `pagos` marca pedidos como pagados).

| Servicio | Puerto | Base de datos |
| --- | --- | --- |
| `fronted` | 8080 | SQLite |
| `auth` | 8084 | PostgreSQL `ferremas_auth` |
| `productos` | 8085 | MySQL `productosdb` |
| `pedidos_ms` | interno | PostgreSQL `pedidosdb` |
| `pagos` | interno | PostgreSQL `pagosbd` |

### Flujo de estados de un pedido

```
pago_en_proceso (Webpay o Stripe) → pagado (Transbank o Stripe confirman el pago)
                                   → cancelado (pago rechazado, cancelado por el cliente o vencido)
pendiente_pago (transferencia)     → aprobado (el Contador confirma el pago)

pagado → aprobado (Vendedor) → preparacion (Bodeguero) → entregado_a_vendedor (Bodeguero)
       → despachado (Vendedor) → entregado (Contador)
```

El stock se descuenta una sola vez, al confirmarse el pago.

---

## 7. Estructura del repositorio

```text
ferreteria/
├── auth/                 Usuarios, roles, login y JWT (Spring Boot)
├── productos/            Catálogo, stock e historial de precios (Spring Boot)
├── pedidos_ms/           Pedidos, estados y reportes (Django REST)
├── pagos/                Webpay, Stripe y su webhook (Django REST)
├── fronted/              Tienda: pantallas y puente hacia los servicios (Django)
│   └── ferremas_app/tests/   Pruebas de la tienda, una carpeta por tema
├── docker/               Dockerfiles y script que crea las bases
├── docs/
│   ├── api/              Colección de Postman
│   ├── CAMBIOS.md        Historial de cambios
│   └── DESPLIEGUE.md     Instalación en un servidor con HTTPS
├── scripts/
│   ├── prueba_docker.py  Recorre una compra completa contra los servicios levantados
│   ├── datos_demo.py     Catálogo de ejemplo y una cuenta por rol
│   └── cobertura.sh      Pruebas y cobertura de los cinco servicios
├── docker-compose.yml
└── .env.example          Variables de configuración, comentadas
```

---

## 8. Seguridad

- `auth` firma un token JWT con el correo y el rol. `productos`, `pedidos_ms`, `pagos` y `fronted` verifican esa firma antes de aceptar a un usuario.
- El catálogo es público. Crear, editar o eliminar productos exige rol ADMIN o BODEGUERO.
- Cada cliente ve solo sus pedidos. Los cambios de estado respetan el rol y el orden del flujo.
- El navegador envía solo el id y la cantidad de cada producto. El precio, el descuento y el total se calculan en `pedidos_ms`.
- Un pedido con tarjeta queda como `pagado` solo después de que `pagos` lo confirma con Stripe y el monto coincide. Stripe además avisa por webhook firmado, así el pago se registra aunque el cliente cierre la ventana antes de volver. Si el cobro vence o no se puede iniciar, el pedido se cancela.
- El navegador solo habla con la tienda (`fronted`). El token JWT queda en la sesión del servidor y nunca llega al navegador; la tienda lo agrega al reenviar cada solicitud a `auth` o `productos` (`/api/productos/`, `/api/usuarios/`).
- Ninguna clave está en el código: los servicios no arrancan si falta `JWT_SECRET`.
- El registro valida el correo, exige una contraseña de 8 caracteres o más y no permite correos repetidos.
- **Límite de intentos.** Tras 5 contraseñas malas en 15 minutos, el login se bloquea por cuenta y por IP (sirve contra quien prueba muchas claves en una cuenta y contra quien prueba una clave en muchas cuentas). Cambiar la contraseña tiene el mismo límite; registrarse, 10 por hora; el formulario de contacto, 5 por hora.
- **Auditoría.** Cada inicio de sesión (bueno, fallido o bloqueado), cierre, registro, cambio de clave, alta/edición/baja de usuarios y productos, cambio de estado de pedido, pago Webpay y mensaje respondido queda con fecha, usuario, rol e IP. El administrador lo revisa en **Auditoría**, con filtros. Las contraseñas nunca se guardan ahí.
- **Sesión.** Cookie `HttpOnly` y `SameSite=Lax`, de 8 horas como máximo (`SESION_HORAS`). Las páginas no se pueden meter en un iframe ajeno (`X-Frame-Options: DENY`).
- **HTTPS.** Se enciende desde el `.env` sin tocar código (`SECURE_SSL_REDIRECT`, cookies seguras, HSTS, `USAR_PROXY_HTTPS` detrás de Nginx o Caddy). Ver el bloque comentado en `.env.example`.
- **Recuperar la contraseña.** En el login, "¿Olvidaste tu contraseña?" envía un enlace por correo que sirve una sola vez y vence en 30 minutos. La respuesta es la misma exista o no la cuenta, así nadie puede averiguar qué correos están registrados. En la base solo queda el hash del enlace, y solo la tienda (con un token de servicio) puede pedirlo a `auth`. Máximo 5 pedidos por hora por correo y por IP. El personal puede tener un **correo personal** (lo pone el admin, o `ADMIN_CORREO_PERSONAL` para el administrador inicial): el enlace llega ahí aunque inicie sesión con `juan.perez`. Sin SMTP en el `.env`, el correo aparece en `docker compose logs fronted`.
- **Newsletter.** Cada suscriptor recibe su propio correo (nadie ve las direcciones de los demás) con un enlace firmado para darse de baja; la baja se confirma con un botón y solo la tienda, con su token de servicio, puede pedirla a `auth`.
- **Páginas de error propias** (400, 403, 404, 500 y formulario vencido), sin mostrar detalles internos.

---

## 9. Documentación de la API

Con los contenedores levantados, cada servicio de Java publica su documentación interactiva (Swagger / OpenAPI). Ahí se ve cada ruta, qué recibe, qué responde y qué rol exige, y se puede probar desde el navegador:

| Servicio | Documentación | Especificación OpenAPI |
| --- | --- | --- |
| `productos` | http://localhost:8085/swagger-ui.html | http://localhost:8085/v3/api-docs |
| `auth` | http://localhost:8084/swagger-ui.html | http://localhost:8084/v3/api-docs |

Para probar lo protegido (crear, editar o eliminar), haz login en `POST /api/auth/login` de `auth`, copia el `token` y pégalo en el botón **Authorize** de la página de productos.

También hay una colección de **Postman** en [`docs/api/FERREMAS.postman_collection.json`](docs/api/FERREMAS.postman_collection.json): impórtala, corre "Iniciar sesión" con una cuenta ADMIN o BODEGUERO y el token queda guardado para el resto de las solicitudes.

---

## 10. Pruebas automatizadas

Hay **222 pruebas automáticas**. Usan bases temporales y servicios simulados, así que no tocan los datos del sistema ni cobran nada de verdad. GitHub Actions las corre en cada cambio, y además levanta todo con Docker y recorre una compra completa (`scripts/prueba_docker.py`): pago con Webpay, flujo de estados, inventario, reportes, historial de precios, newsletter y recuperación de contraseña.

| Servicio | Pruebas | Cobertura de líneas | Cómo correrlas |
| --- | ---: | ---: | --- |
| `fronted` (tienda) | 107 | 99,6 % | `python manage.py test` |
| `pedidos_ms` | 22 | 100 % | `python manage.py test` |
| `pagos` | 34 | 100 % | `python manage.py test` |
| `auth` | 37 | 97,1 % | `mvn test` |
| `productos` | 22 | 97,3 % | `mvn test` |

Cobertura medida el 18/12/2026 con `coverage.py` (Python) y JaCoCo (Java), sin contar migraciones ni la configuración. Cada servicio tiene un mínimo: 95 % en los de Python (`.coveragerc`) y 90 % en los de Java (JaCoCo, en el `pom.xml`). Si un cambio deja código sin probar y la cobertura baja de ese mínimo, GitHub Actions falla. El resumen de cada corrida muestra el porcentaje de los cinco servicios.

Para medirla en tu equipo, con los contenedores levantados:

```bash
./scripts/cobertura.sh
```

La primera vez demora unos minutos porque Maven descarga sus librerías.

Las pruebas de la tienda están en `fronted/ferremas_app/tests/`, en una carpeta por tema. Para correr solo un tema o un archivo:

```bash
docker compose exec fronted python manage.py test ferremas_app.tests.cuentas
docker compose exec fronted python manage.py test ferremas_app.tests.cuentas.tests_recuperar_clave
```

| Carpeta | Qué se verifica | Archivos |
| --- | --- | --- |
| `cuentas` | Inicio de sesión (el rol sale del token firmado y el token nunca llega al navegador), registro, cambio obligatorio de la clave inicial, recuperar la contraseña por correo (enlace de un solo uso, misma respuesta exista o no la cuenta, correo personal del personal) y bloqueo tras 5 intentos fallidos por cuenta y por IP. | `tests_sesion`, `tests_registro`, `tests_cambio_clave`, `tests_recuperar_clave`, `tests_limite_intentos` |
| `compras` | Checkout sin precios del navegador, boleta, pedidos entre sucursales, Webpay (pago aprobado, rechazado, anulado), qué pedidos ve cada rol, cada cambio de estado que pide el personal y los reportes de ventas (montos, CSV, poco stock). | `tests_pedidos`, `tests_webpay`, `tests_estados`, `tests_reportes` |
| `inventario` | El puente hacia productos y usuarios: catálogo público, permisos por rol, imágenes, servicio caído o token vencido. Historial de precios. | `tests_puente`, `tests_historial_precios` |
| `atencion` | Formulario de contacto, mensajes para vendedores, stock en bodega, menú según el rol y newsletter (vista previa, confirmación, un correo por suscriptor, baja con enlace firmado). | `tests_contacto_y_bodega`, `tests_newsletter` |
| `seguridad` | Auditoría sin contraseñas y solo para el admin, cabeceras y cookies seguras, HTTPS desde el `.env`, DEBUG apagado, páginas de error propias. | `tests_auditoria`, `tests_configuracion` |
| `tienda` | Cada categoría del catálogo y las páginas públicas; páginas del personal según el rol. | `tests_paginas` |
| `sistema` | Qué ve el usuario cuando un servicio no responde, y entradas raras que no deben romper nada. | `tests_servicios_caidos` |

Muchas pruebas recorren una tabla de casos (todas las categorías, todos los roles, todos los cambios de estado). Cada caso se revisa por separado con `subTest`, y si uno falla el informe dice cuál.

Lo que las pruebas automáticas no cubren: el JavaScript de las pantallas (carrito, conversión de moneda) se revisa a mano en el navegador.

---

## 11. Licencia

Copyright (C) 2026 Gabriel Eduardo González Soto. Todos los derechos reservados.

Este repositorio es público para que se pueda revisar, pero no tiene una licencia de uso: no se puede copiar, modificar ni distribuir el código sin autorización.
