# FERREMAS — Registro de cambios

Lo que cambió en el proyecto, de lo más reciente a lo más antiguo. Cada punto cita el commit donde se hizo; el detalle está en `git log`.

---

## Enero 2027 — Mantención

* Una prueba de reportes de `pedidos_ms` falló con el año nuevo: fijaba la fecha del pedido y después un `save()` completo volvía a escribir la fecha de creación (hoy). Pasaba en diciembre solo por coincidencia. Ahora guarda únicamente `datos_pago`.
* Dependabot ya no propone saltos de versión mayor de las bases de datos (PostgreSQL 17 → 19, MySQL 8.4 LTS → 26.10 Innovation): cambiar de versión mayor obliga a migrar los datos, y MySQL 26.10 es una versión Innovation, con soporte corto. Las actualizaciones menores de seguridad sí siguen llegando.
* La prueba de Docker no encontraba el enlace de baja del newsletter con Django 6.1: desde Django 6.0 el correo que queda en los logs va en quoted-printable, con las tildes codificadas y los enlaces largos partidos en dos líneas. La prueba ahora lee los logs sin el prefijo de Docker y los decodifica. Funciona igual con Django 5.2 y 6.1; la tienda no cambió.
* Django 6.1.4 en los tres servicios Python (PR #14 de Dependabot), con todas las pruebas en verde.
* Dependabot tampoco propone Spring Boot 4 ni JJWT 0.12+: los dos cambian la API y rompían la compilación (PR #12). Comentar `@dependabot ignore` no sirve en un PR agrupado, por eso la regla va en `dependabot.yml`.

---

## Diciembre 2026 — Lo que faltaba del caso

**Newsletter**. El administrador escribe el mensaje, puede sumar los productos en oferta con stock, revisa la vista previa y confirma a cuántos suscriptores va. Cada suscriptor recibe su propio correo con un enlace firmado para darse de baja; la baja se confirma con un botón. Queda registro de cada envío.

**Historial de precios** (`9e752eb`). `productos` anota cada cambio de precio u oferta con el valor anterior, el nuevo, quién lo hizo y cuándo. El personal lo ve desde Inventario (botón **Precios**) o Bodega. Se mantiene aunque el producto se elimine.

**Reportes de ventas** (`d13c3ab`). Para el administrador y el contador: total vendido, ticket promedio, ventas por mes y por medio de pago, productos más vendidos, pedidos por estado y poco stock, con filtro de fechas y descarga CSV. Solo cuenta como venta lo que ya se pagó. Los servicios pasaron a la hora de Chile.

**Documentación de la API** (`b5a8460`). Swagger en `auth` y `productos` (`/swagger-ui.html`) y colección de Postman en `docs/api/`. Se corrigió un comentario pegado al valor de `jwt.secret` en `productos`.

**Documentación** (este cambio). README con la estructura de Punto Participa, este registro y la guía de instalación en un servidor (`docs/DESPLIEGUE.md`). Webpay y Stripe devuelven al cliente a `SITIO_URL` en vez de a `localhost`.

---

## Diciembre 2026 — Pruebas y cobertura

* Pruebas de la tienda ordenadas en carpetas por tema (`bd7b058`).
* Pruebas nuevas en los cinco servicios y cobertura medida con coverage.py y JaCoCo: todos sobre 97 % (`cc313ff`, `7ee133e`).
* Mínimo de cobertura en GitHub Actions: 95 % en Python y 90 % en Java.
* `scripts/cobertura.sh` mide los cinco servicios con Docker.
* `auth`: un token válido de una cuenta eliminada ya no produce un error 500. `pagos`: se quitó la ruta de prueba `/pagos/test/`.

---

## Diciembre 2026 — Seguridad

* **Límite de intentos** en el login (5 fallos en 15 minutos, por cuenta y por IP), cambio de clave, registro y contacto (`a09aeb3`).
* **Auditoría** de inicios de sesión, cambios de usuarios, productos, pedidos y pagos, solo para el administrador.
* **HTTPS** activable desde el `.env`, cabeceras y cookies seguras, sesión de 8 horas como máximo.
* **Páginas de error propias** (400, 403, 404, 500 y formulario vencido).
* **Recuperar la contraseña** por correo con enlace de un solo uso que vence en 30 minutos (`3e2ae29`), también por el usuario del personal (`9fcd9ac`) y a su correo personal (`b2f67cc`).
* Recargar la página después de una clave mala ya no la reenvía ni suma intentos (`b5f12b2`).

---

## Diciembre 2026 — Webpay y la tienda

* **Webpay Plus** (Transbank) para pagar con débito o crédito, como pide el caso (`ebe1c35`).
* El navegador solo habla con la tienda; el token JWT queda en la sesión del servidor (`89532ac`, `2bc2477`).
* **Administrador inicial con su nombre y RUT** y cambio de contraseña obligatorio (`107b460`); el admin crea al personal con contraseña temporal (`5da07c6`).
* Contacto con un vendedor y stock en bodega para el personal (`2daae4e`).
* Catálogo de ejemplo con fotos y cuentas de prueba por rol (`af15ce6`, `0039cef`).
* Carrito separado por usuario (`c5ed7e7`).
* Webhook de Stripe: registra el pago aunque el cliente cierre la ventana (`6801629`).
* Versiones fijas de las librerías de Python y Dependabot (`9913adb`).
* Arreglo del parpadeo de imágenes en Linux (`6987246`).

---

## Diciembre 2026 — Docker y seguridad de los servicios

* **Docker Compose** levanta los cinco servicios y sus bases con un comando; prueba automática de una compra completa en GitHub Actions (`ac239fa`).
* Los servicios verifican el token firmado, el precio se calcula en el servidor y Stripe confirma el pago antes de marcar el pedido (`42012c6`).
* Drivers de PostgreSQL y MySQL actualizados por avisos de seguridad (`5b3538d`, `3a9de29`).

---

## Julio y agosto 2026 — Microservicios

* Arquitectura de microservicios: `auth`, `productos`, `pedidos_ms`, `pagos` y la tienda (`92559d1`).
* Flujo completo de roles, transferencia bancaria y credenciales fuera del código (`6ca12ff`).

## 2025 — Primera versión

* Primera versión del proyecto (`73a9fba`, `96addc4`).
