from django.db import models

class TransaccionPago(models.Model):
    ESTADOS = [
        ('pendiente', 'Pendiente'),
        ('pagado', 'Pagado'),
        ('fallido', 'Fallido'),
    ]
    PROVEEDORES = [('stripe', 'Stripe'), ('webpay', 'Webpay')]
    proveedor = models.CharField(max_length=10, choices=PROVEEDORES, default='stripe')
    # Sesión de Stripe (cs_...) o token de Webpay
    referencia = models.CharField(max_length=100, blank=True, null=True)
    pedido_id = models.PositiveIntegerField(null=True, blank=True)
    monto = models.DecimalField(max_digits=10, decimal_places=2)
    estado = models.CharField(max_length=20, choices=ESTADOS, default='pendiente')
    creado = models.DateTimeField(auto_now_add=True)
    actualizado = models.DateTimeField(auto_now=True)
    email_cliente = models.EmailField()
