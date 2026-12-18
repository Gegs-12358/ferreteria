from django.db import models


class MensajeContacto(models.Model):
    """Consulta que un cliente le deja a los vendedores desde la página de contacto."""
    nombre = models.CharField(max_length=100)
    email = models.EmailField()
    asunto = models.CharField(max_length=120)
    mensaje = models.TextField(max_length=2000)
    creado = models.DateTimeField(auto_now_add=True)
    respondido = models.BooleanField(default=False)
    respondido_por = models.EmailField(blank=True)

    class Meta:
        ordering = ['respondido', '-creado']

    def __str__(self):
        return f'{self.asunto} ({self.email})'


class RegistroAuditoria(models.Model):
    """Quién hizo qué y desde dónde. Lo ve el administrador en /auditoria/."""
    ACCIONES = [
        ('LOGIN_OK', 'Inicio de sesión'),
        ('LOGIN_FALLIDO', 'Inicio de sesión fallido'),
        ('LOGIN_BLOQUEADO', 'Inicio de sesión bloqueado por intentos'),
        ('LOGOUT', 'Cierre de sesión'),
        ('CLAVE_CAMBIADA', 'Cambio de contraseña'),
        ('CLAVE_RECUPERACION', 'Pidió recuperar la contraseña'),
        ('CLAVE_RESTABLECIDA', 'Contraseña restablecida con el enlace del correo'),
        ('CLIENTE_REGISTRADO', 'Registro de cliente'),
        ('USUARIO_CREADO', 'Usuario creado'),
        ('USUARIO_EDITADO', 'Usuario editado'),
        ('USUARIO_ELIMINADO', 'Usuario eliminado'),
        ('PRODUCTO_CREADO', 'Producto creado'),
        ('PRODUCTO_EDITADO', 'Producto editado'),
        ('PRODUCTO_ELIMINADO', 'Producto eliminado'),
        ('PEDIDO_ESTADO', 'Cambio de estado de pedido'),
        ('PAGO', 'Pago'),
        ('MENSAJE_RESPONDIDO', 'Mensaje de cliente respondido'),
        ('REPORTE_DESCARGADO', 'Reporte de ventas descargado'),
        ('NEWSLETTER_ENVIADO', 'Newsletter enviado'),
        ('NEWSLETTER_BAJA', 'Baja del newsletter'),
    ]
    fecha = models.DateTimeField(auto_now_add=True, db_index=True)
    accion = models.CharField(max_length=30, choices=ACCIONES, db_index=True)
    usuario = models.CharField(max_length=254, blank=True, db_index=True)
    rol = models.CharField(max_length=20, blank=True)
    detalle = models.CharField(max_length=500, blank=True)
    ip = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        ordering = ['-fecha']
        verbose_name = 'registro de auditoría'
        verbose_name_plural = 'registros de auditoría'

    def __str__(self):
        return f'{self.fecha:%Y-%m-%d %H:%M} {self.accion} {self.usuario}'


class EnvioNewsletter(models.Model):
    """Cada newsletter que envió el administrador."""
    asunto = models.CharField(max_length=120)
    mensaje = models.TextField(max_length=5000)
    con_ofertas = models.BooleanField(default=False)
    destinatarios = models.PositiveIntegerField()
    enviado_por = models.CharField(max_length=254)
    fecha = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-fecha']

    def __str__(self):
        return f'{self.asunto} ({self.destinatarios} destinatarios)'
