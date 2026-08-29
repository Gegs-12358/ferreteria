# FERREMAS

Plataforma de e-commerce para una distribuidora de ferretería y construcción, desarrollada como proyecto académico con arquitectura de microservicios. Cada servicio tiene su propia responsabilidad, tecnología y base de datos.

## Arquitectura

| Servicio | Puerto | Tecnología | Responsabilidad |
|---|---|---|---|
| `auth` | 8084 | Spring Boot + Spring Security | Autenticación y autorización mediante JWT |
| `productos` | 8085 | Spring Boot | Gestión del catálogo de productos (CRUD completo con imágenes) |
| `pedidos_ms` | 8001 | Django + Django REST Framework | Gestión de pedidos de clientes y entre sucursales |
| `pagos` | 8000 | Django + Django REST Framework | Procesamiento de pagos (Stripe y transferencia bancaria) |
| `fronted` | 8080 | Django | Interfaz web que consume los microservicios anteriores |

## Funcionalidades principales

- **Autenticación segura** con tokens JWT y sistema de roles (ADMIN, VENDEDOR, BODEGUERO, CONTADOR, CLIENTE).
- **CRUD completo de productos** (crear, leer, actualizar, eliminar y búsqueda), con carga de imágenes.
- **Flujo completo de pedidos** con estados diferenciados por rol:
  - CLIENTE: compra y ve sus pedidos.
  - VENDEDOR: aprueba, rechaza y despacha pedidos.
  - BODEGUERO: prepara y entrega pedidos a vendedor.
  - CONTADOR: confirma pagos por transferencia y registra entregas.
- **Dos métodos de pago:**
  - Tarjeta de débito/crédito via Stripe Checkout.
  - Transferencia bancaria (con confirmación manual por el Contador).
- **Conversión de moneda en tiempo real** (CLP/USD) via API del Banco Central de Chile.
- **CRUD de usuarios** con gestión de roles desde panel de administración.
- **Descuento automático de stock** al realizar una compra.

## Flujo de estados de un pedido

```
pagado → aprobado (Vendedor) → preparacion (Bodeguero) → entregado_a_vendedor (Bodeguero)
→ despachado (Vendedor) → entregado (Contador)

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

## Cómo correr el proyecto localmente (Windows / PowerShell)

### 1. Configurar variables de entorno

**auth:**
```powershell
$env:JAVA_HOME="C:\Program Files\Eclipse Adoptium\jdk-17.0.20.8-hotspot"
$env:PATH="$env:JAVA_HOME\bin;$env:PATH"
$env:DB_USER="postgres"
$env:DB_PASSWORD="tu_password_postgresql"
cd auth
.\mvnw.cmd spring-boot:run
```

**productos:**
```powershell
$env:JAVA_HOME="C:\Program Files\Eclipse Adoptium\jdk-17.0.20.8-hotspot"
$env:PATH="$env:JAVA_HOME\bin;$env:PATH"
$env:DB_USER="root"
$env:DB_PASSWORD="tu_password_mysql"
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
```

**pedidos_ms/pedidos_ms/.env:**
```
PEDIDOS_DB_NAME=pedidosdb
PEDIDOS_DB_USER=pedidosuser
PEDIDOS_DB_PASSWORD=tu_password
PEDIDOS_DB_HOST=localhost
PEDIDOS_DB_PORT=5432
DJANGO_SECRET_KEY=cualquier-texto-largo
```

### 3. Instalar dependencias y migrar

```powershell
# pagos
cd pagos && & ".\venv\Scripts\Activate.ps1"
pip install django djangorestframework psycopg2-binary django-cors-headers stripe python-dotenv
python manage.py migrate && python manage.py runserver

# pedidos_ms
cd pedidos_ms && & ".\venv\Scripts\Activate.ps1"
pip install django djangorestframework psycopg2-binary python-dotenv
python manage.py migrate && python manage.py runserver 8001

# fronted
cd fronted && & ".\venv\Scripts\Activate.ps1"
pip install django requests stripe python-dotenv django-widget-tweaks
python manage.py migrate && python manage.py runserver 8080
```

### 4. Crear roles iniciales en PostgreSQL

```sql
INSERT INTO roles (nombre) VALUES ('CLIENTE');
INSERT INTO roles (nombre) VALUES ('ADMIN');
INSERT INTO roles (nombre) VALUES ('VENDEDOR');
INSERT INTO roles (nombre) VALUES ('BODEGUERO');
INSERT INTO roles (nombre) VALUES ('CONTADOR');
```

## Stack técnico

Spring Boot · Spring Security · JWT · Django · Django REST Framework · Stripe API · API Banco Central de Chile · PostgreSQL · MySQL · Git

## Estado del proyecto

Proyecto académico funcional en entorno de desarrollo local. Los cinco servicios se ejecutan y se comunican entre sí. Implementa un flujo completo de e-commerce con roles diferenciados, dos métodos de pago y conversión de divisas en tiempo real.
