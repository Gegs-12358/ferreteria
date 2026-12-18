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
