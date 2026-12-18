from django.urls import path

from .views import ConfirmarPago, CrearCheckoutStripe, WebhookStripe, test_url

urlpatterns = [
    path('checkout/', CrearCheckoutStripe.as_view(), name='crear_checkout_stripe'),
    path('confirmar/', ConfirmarPago.as_view(), name='confirmar_pago'),
    path('webhook/', WebhookStripe.as_view(), name='webhook_stripe'),
    path('test/', test_url),
]
