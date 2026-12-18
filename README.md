# FERREMAS

[![Pruebas](https://github.com/Gegs-12358/ferreteria/actions/workflows/pruebas.yml/badge.svg)](https://github.com/Gegs-12358/ferreteria/actions/workflows/pruebas.yml)

Plataforma de e-commerce para una distribuidora de ferretería y construcción, desarrollada como proyecto académico con arquitectura de microservicios. Cada servicio tiene su propia responsabilidad, tecnología y base de datos.

## Arquitectura

| Servicio | Puerto | Tecnología | Responsabilidad |
|---|---|---|---|
| `auth` | 8084 | Spring Boot + Spring Security | Autenticación y autorización mediante JWT |
| `productos` | 8085 | Spring Boot | Gestión del catálogo de productos (CRUD completo con imágenes) |
| `pedidos_ms` | 8001 | Django + Django REST Framework | Gestión de pedidos de clientes y entre sucursales |
| `pagos` | 8000 | Django + Django REST Framework | Procesamiento de pagos con Webpay Plus (Transbank) y Stripe |
| `fronted` | 8080 | Django | Interfaz web que consume los microservicios anteriores |

## Funcionalidades principales

- **Autenticación segura** con tokens JWT y sistema de roles (ADMIN, VENDEDOR, BODEGUERO, CONTADOR, CLIENTE).
- **Administrador inicial con su RUT:** el usuario sale de su nombre, la contraseña inicial es el RUT (validado con su dígito verificador) y debe cambiarla antes de usar el sistema.
- **CRUD completo de productos** (crear, leer, actualizar, eliminar y búsqueda), con carga de imágenes.
- **Flujo completo de pedidos** con estados diferenciados por rol:
  - CLIENTE: compra y ve sus pedidos.
  - VENDEDOR: aprueba, rechaza y despacha pedidos.
  - BODEGUERO: prepara y entrega pedidos a vendedor.
  - CONTADOR: confirma pagos por transferencia y registra entregas.
- **Tres métodos de pago:**
  - **Webpay Plus** (Transbank) para débito y crédito, como pide el caso. Funciona en el ambiente de integración de Transbank.
  - Tarjeta internacional con Stripe Checkout.
  - Transferencia bancaria (con confirmación manual por el Contador).
- **Conversión de moneda en tiempo real** a USD, EUR y CNY, con los valores del Banco Central de Chile publicados por mindicador.cl.
- **CRUD de usuarios** con gestión de roles desde panel de administración.
- **Contacto con un vendedor:** el cliente deja su consulta y los vendedores la ven y la marcan como respondida.
- **Productos en bodega:** vendedores y bodegueros consultan el stock, con búsqueda y alerta de stock bajo.
- **Descuento automático de stock** al realizar una compra.
- **Historial de precios:** cada vez que cambia el precio o la oferta de un producto queda anotado el precio anterior, el nuevo, quién lo cambió y cuándo. El personal lo ve con el botón **Precios** del inventario o haciendo clic en el precio en Bodega.
- **Newsletter:** el administrador escribe el mensaje, puede sumar la lista de productos en oferta, revisa la vista previa, confirma a cuántos suscriptores va y lo envía. Cada correo va por separado y lleva un enlace para darse de baja (con confirmación, para que un antivirus que abre los enlaces no dé de baja a nadie). Queda registro de cada envío.
- **Reportes de ventas** para el administrador y el contador: total vendido, ticket promedio, ventas por mes y por medio de pago, productos más vendidos, pedidos por estado y productos con poco stock, filtrados por fechas y descargables en CSV (Excel). Solo cuenta como venta lo que ya se pagó.

## Flujo de estados de un pedido

```
pagado → aprobado (Vendedor) → preparacion (Bodeguero) → entregado_a_vendedor (Bodeguero)
→ despachado (Vendedor) → entregado (Contador)

pago_en_proceso (Webpay o Stripe) → pagado (Transbank o Stripe confirman el pago)
                                   → cancelado (pago rechazado, cancelado por el cliente o vencido)

pendiente_pago (transferencia) → aprobado (Contador confirma pago) → ... (mismo flujo)
```

## Bases de datos

| Servicio | Motor | Base de datos |
|---|---|---|
| `auth` | PostgreSQL | `ferremas_auth` |
| `productos` | MySQL | `productosdb` |
| `pedidos_ms` | PostgreSQL | `pedidosdb` |
| `pagos` | PostgreSQL | `pagosbd` |
| `fronted` | SQLite | local |

## Requisitos previos

- Java 17 (recomendado: Eclipse Adoptium Temurin 17)
- Python 3.11 o superior
- PostgreSQL 17
- MySQL 8.x o superior
- Git

## Seguridad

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
- **Páginas de error propias** (400, 403, 404, 500 y formulario vencido), sin mostrar detalles internos.

## Documentación de la API

Con los contenedores levantados, cada servicio de Java publica su documentación interactiva (Swagger / OpenAPI). Ahí se ve cada ruta, qué recibe, qué responde y qué rol exige, y se puede probar desde el navegador:

| Servicio | Documentación | Especificación OpenAPI |
| --- | --- | --- |
| `productos` | http://localhost:8085/swagger-ui.html | http://localhost:8085/v3/api-docs |
| `auth` | http://localhost:8084/swagger-ui.html | http://localhost:8084/v3/api-docs |

Para probar lo protegido (crear, editar o eliminar), haz login en `POST /api/auth/login` de `auth`, copia el `token` y pégalo en el botón **Authorize** de la página de productos.

También hay una colección de **Postman** en [`docs/api/FERREMAS.postman_collection.json`](docs/api/FERREMAS.postman_collection.json): impórtala, corre "Iniciar sesión" con una cuenta ADMIN o BODEGUERO y el token queda guardado para el resto de las solicitudes.

## Pruebas

Hay **192 pruebas automáticas**. Usan bases temporales y servicios simulados, así que no tocan los datos del sistema ni cobran nada de verdad. GitHub Actions las corre en cada cambio, y además levanta todo con Docker y recorre una compra completa (`scripts/prueba_docker.py`).

| Servicio | Pruebas | Cobertura de líneas | Cómo correrlas |
| --- | ---: | ---: | --- |
| `fronted` (tienda) | 87 | 99,7 % | `python manage.py test` |
| `pedidos_ms` | 18 | 100 % | `python manage.py test` |
| `pagos` | 34 | 100 % | `python manage.py test` |
| `auth` | 37 | 97,0 % | `mvn test` |
| `productos` | 16 | 96,7 % | `mvn test` |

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
| `compras` | Checkout sin precios del navegador, boleta, pedidos entre sucursales, Webpay (pago aprobado, rechazado, anulado), qué pedidos ve cada rol y cada cambio de estado que pide el personal. | `tests_pedidos`, `tests_webpay`, `tests_estados` |
| `inventario` | El puente hacia productos y usuarios: catálogo público, permisos por rol, imágenes, servicio caído o token vencido. | `tests_puente` |
| `atencion` | Formulario de contacto, mensajes para vendedores, stock en bodega y menú según el rol. | `tests_contacto_y_bodega` |
| `seguridad` | Auditoría sin contraseñas y solo para el admin, cabeceras y cookies seguras, HTTPS desde el `.env`, DEBUG apagado, páginas de error propias. | `tests_auditoria`, `tests_configuracion` |
| `tienda` | Cada categoría del catálogo y las páginas públicas; páginas del personal según el rol. | `tests_paginas` |
| `sistema` | Qué ve el usuario cuando un servicio no responde, y entradas raras que no deben romper nada. | `tests_servicios_caidos` |

Muchas pruebas recorren una tabla de casos (todas las categorías, todos los roles, todos los cambios de estado). Cada caso se revisa por separado con `subTest`, y si uno falla el informe dice cuál.

## Cómo levantarlo con Docker (recomendado)

Necesitas Docker con Docker Compose.

```bash
cp .env.example .env    # y completa las claves
docker compose up --build
```

La tienda queda en http://localhost:8080. Al arrancar se crean los roles y el administrador inicial: con `ADMIN_NOMBRE="Juan Pérez"` y `ADMIN_RUT=12.345.678-5`, entra como `juan.perez` con su RUT de contraseña y la tienda le exige cambiarla antes de seguir. Sin `STRIPE_SECRET_KEY` funciona todo menos el pago con tarjeta.

Para ver la tienda con contenido, carga el catálogo de ejemplo (24 productos con foto, de distintas categorías, algunos en oferta y otros destacados en el inicio):

```bash
set -a; . ./.env; set +a
python3 scripts/datos_demo.py                 # solo el catálogo
python3 scripts/datos_demo.py --con-usuarios  # además, una cuenta por rol para probar
```

Con `--con-usuarios` crea `vendedor@ferremas.cl`, `bodeguero@ferremas.cl`, `contador@ferremas.cl` y `cliente@ferremas.cl` con una clave temporal al azar que se muestra en pantalla. Cada uno debe cambiarla en su primer inicio de sesión.

`scripts/prueba_docker.py` recorre una compra completa contra los servicios levantados y al terminar borra lo que creó. GitHub Actions lo corre en cada cambio. Con `--limpiar-anteriores` borra los datos de prueba que hayan quedado de corridas antiguas.

### Pago con Webpay (Transbank)

Funciona sin configurar nada: si `WEBPAY_*` está vacío, `pagos` usa el ambiente de integración de Transbank con sus credenciales públicas de prueba. En el carrito elige **Webpay** y paga con los datos de prueba de Transbank:

| Dato | Valor |
|---|---|
| Tarjeta Visa | `4051 8856 0044 6623`, CVV `123`, cualquier fecha futura |
| Autenticación del banco | RUT `11.111.111-1`, clave `123` |

El pedido queda pagado solo si Transbank responde `AUTHORIZED` con código `0` y la orden y el monto coinciden con el pedido. Si el cliente cancela, se le acaba el tiempo o el banco rechaza, el pedido se anula. Para producción se cambian `WEBPAY_URL`, `WEBPAY_CODIGO_COMERCIO` y `WEBPAY_LLAVE_SECRETA` por los del comercio.

### Pago con tarjeta y webhook de Stripe (opcional)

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

## Cómo correr el proyecto sin Docker (Windows / PowerShell)

### 0. Crear la clave compartida

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Usa el mismo resultado como `JWT_SECRET` en los cinco servicios y no lo subas al repositorio.

### 1. Configurar variables de entorno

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

### 2. Crear los archivos `.env` para los servicios Django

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

### 3. Instalar dependencias y migrar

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

### 4. Roles y primer administrador

`auth` crea los roles al arrancar. Con `ADMIN_NOMBRE` y `ADMIN_RUT` crea el administrador inicial (usuario `nombre.apellido`, contraseña = RUT, con cambio obligatorio en el primer inicio de sesión). `ADMIN_EMAIL` y `ADMIN_PASSWORD` crean un administrador con correo, pensado para pruebas automáticas.

## Stack técnico

Spring Boot · Spring Security · JWT · Django · Docker Compose · GitHub Actions · Django REST Framework · Webpay Plus (Transbank) · Stripe API · Indicadores del Banco Central (mindicador.cl) · PostgreSQL · MySQL · Git

## Estado del proyecto

Proyecto académico funcional en entorno de desarrollo local. Los cinco servicios se ejecutan y se comunican entre sí. Implementa un flujo completo de e-commerce con roles diferenciados, tres métodos de pago (Webpay, Stripe y transferencia) y conversión de divisas en tiempo real.
