# Instalación en un servidor

Guía para publicar FERREMAS en un servidor Linux con Docker y HTTPS. Para probarlo en un equipo local basta la sección 5 del [README](../README.md).

Todo corre con Docker Compose. Delante va **Caddy**, que obtiene y renueva solo el certificado HTTPS y le pasa las visitas a la tienda. Desde internet solo se ve la tienda: `auth` y `productos` escuchan únicamente en `127.0.0.1`, y `pedidos_ms` y `pagos` ni siquiera tienen puerto hacia afuera.

---

## 1. Lo que se necesita

| Qué | Detalle |
| --- | --- |
| Servidor | Linux (por ejemplo, Ubuntu 24.04) con 2 GB de RAM o más: son siete contenedores, dos de ellos con Java. |
| Dominio | Un nombre que apunte a la IP del servidor, por ejemplo `ferremas.ejemplo.cl`. |
| Puertos abiertos | 80 y 443 (los usa Caddy). Ningún otro. |
| Docker | Docker Engine con el plugin Compose: `docker compose version` debe responder. |
| Correo | Una cuenta SMTP para recuperar contraseñas y enviar el newsletter (por ejemplo, Gmail con contraseña de aplicación). |
| Webpay | Para cobrar de verdad: código de comercio y llave secreta de producción que entrega Transbank. Sin ellos, Webpay sigue en el ambiente de integración (no cobra). |

---

## 2. El código

```bash
git clone https://github.com/Gegs-12358/ferreteria.git
cd ferreteria
cp .env.example .env
chmod 600 .env
```

---

## 3. El archivo `.env`

Genera claves nuevas para el servidor; no reutilices las de desarrollo:

```bash
python3 -c "import secrets; print(secrets.token_urlsafe(48))"   # una vez para JWT_SECRET
python3 -c "import secrets; print(secrets.token_urlsafe(48))"   # otra para DJANGO_SECRET_KEY
python3 -c "import secrets; print(secrets.token_urlsafe(24))"   # otra para DB_PASSWORD
```

Completa el `.env` así (cambia `ferremas.ejemplo.cl` por tu dominio):

```bash
JWT_SECRET=...
DJANGO_SECRET_KEY=...
DB_PASSWORD=...

# Administrador inicial: entra como juan.perez con su RUT y debe cambiar la clave al entrar
ADMIN_NOMBRE="Juan Pérez"
ADMIN_RUT=12.345.678-5
ADMIN_CORREO_PERSONAL=juan.perez@gmail.com
# En producción no se usan ADMIN_EMAIL ni ADMIN_PASSWORD (son para las pruebas automáticas)
ADMIN_EMAIL=
ADMIN_PASSWORD=

# Dirección pública: enlaces de los correos y regreso desde Webpay y Stripe
SITIO_URL=https://ferremas.ejemplo.cl

# HTTPS detrás de Caddy
DJANGO_ALLOWED_HOSTS=ferremas.ejemplo.cl
CSRF_TRUSTED_ORIGINS=https://ferremas.ejemplo.cl
SECURE_SSL_REDIRECT=True
SESSION_COOKIE_SECURE=True
CSRF_COOKIE_SECURE=True
SECURE_HSTS_SECONDS=31536000
USAR_PROXY_HTTPS=True

# Correo
EMAIL_HOST=smtp.gmail.com
EMAIL_PORT=587
EMAIL_HOST_USER=ventas.ferremas@gmail.com
EMAIL_HOST_PASSWORD=...
EMAIL_REMITENTE="FERREMAS <ventas.ferremas@gmail.com>"

# Webpay de producción (déjalo vacío para seguir en el ambiente de integración)
WEBPAY_URL=https://webpay3g.transbank.cl
WEBPAY_CODIGO_COMERCIO=...
WEBPAY_LLAVE_SECRETA=...
```

Notas:

* Los valores con espacios van entre comillas, porque el `.env` también se carga en la terminal con `set -a; . ./.env; set +a`.
* `USAR_PROXY_HTTPS=True` hace que la tienda tome la IP real del visitante desde Caddy. Sin eso, el límite de intentos del login bloquearía a todos a la vez, porque todas las visitas parecerían venir del proxy.
* Con `SECURE_HSTS_SECONDS` el navegador recuerda por un año que el sitio solo funciona con HTTPS. Actívalo cuando HTTPS ya funcione bien.

---

## 4. Levantar el sistema

```bash
docker compose up -d --build --wait
docker compose ps
```

La primera vez demora varios minutos, porque Maven descarga las librerías de los servicios de Java. `--wait` termina cuando los siete contenedores están sanos. Al arrancar, cada servicio crea sus tablas, y `auth` crea los roles y el administrador inicial.

---

## 5. HTTPS con Caddy

Instala Caddy (https://caddyserver.com/docs/install) y deja `/etc/caddy/Caddyfile` así:

```
ferremas.ejemplo.cl {
    encode gzip
    reverse_proxy 127.0.0.1:8080
}
```

```bash
sudo systemctl reload caddy
```

Caddy pide el certificado a Let's Encrypt la primera vez y lo renueva solo. También agrega las cabeceras `X-Forwarded-For` y `X-Forwarded-Proto` que la tienda usa con `USAR_PROXY_HTTPS=True`.

---

## 6. Comprobar

| Prueba | Resultado esperado |
| --- | --- |
| Abrir `http://ferremas.ejemplo.cl` | Redirige a `https://` |
| Entrar como `juan.perez` con el RUT | Pide cambiar la contraseña antes de seguir |
| "¿Olvidaste tu contraseña?" con `juan.perez` | Llega el correo a `ADMIN_CORREO_PERSONAL`, con un enlace `https://ferremas.ejemplo.cl/restablecer/...` |
| Comprar con Webpay | Transbank devuelve al cliente a `https://ferremas.ejemplo.cl/webpay/retorno/` |
| `curl -I https://ferremas.ejemplo.cl` | Incluye `strict-transport-security` y `x-frame-options: DENY` |
| Desde otro equipo: `curl http://IP-del-servidor:8084` | No responde (auth no está expuesto) |

La prueba automática completa (`scripts/prueba_docker.py`) crea y borra usuarios y productos de prueba; úsala en un servidor de prueba, no en el que tiene datos reales.

---

## 7. Respaldos

Los datos viven en los volúmenes de Docker `postgres`, `mysql` y `fronted`. Un respaldo diario con fecha:

```bash
mkdir -p ~/respaldos && cd ~/ferreteria && set -a && . ./.env && set +a
fecha=$(date +%F)
docker compose exec -T postgres pg_dumpall -U postgres | gzip > ~/respaldos/postgres-$fecha.sql.gz
docker compose exec -T -e MYSQL_PWD="$DB_PASSWORD" mysql mysqldump -uroot --all-databases | gzip > ~/respaldos/mysql-$fecha.sql.gz
docker compose cp fronted:/datos ~/respaldos/tienda-$fecha
```

Para hacerlo todos los días a las 3:00, guarda esas líneas en `~/respaldo-ferremas.sh` y agrega a `crontab -e`:

```
0 3 * * * bash ~/respaldo-ferremas.sh && find ~/respaldos -mtime +30 -delete
```

Guarda una copia de los respaldos fuera del servidor.

---

## 8. Actualizar

```bash
cd ~/ferreteria
git pull
docker compose up -d --build --wait
```

Las migraciones de la base se aplican solas al arrancar. Antes de actualizar, haz un respaldo (sección 7).

---

## 9. Antes de abrir la tienda al público

* Claves nuevas en el `.env` del servidor, distintas de las de desarrollo.
* Webpay con las credenciales de producción y una compra real de monto bajo para probar.
* Correo SMTP de una cuenta de la empresa; desde cuentas personales algunos correos caen en spam.
* Respaldos automáticos funcionando y probados (restaurar uno en un servidor de prueba).
* Si no se va a usar Stripe, deja `STRIPE_SECRET_KEY` vacío: quien elija tarjeta internacional verá un aviso para pagar con Webpay o transferencia.
