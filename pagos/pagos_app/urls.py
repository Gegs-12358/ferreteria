from django.urls import path

from .views import (AnularWebpay, ConfirmarPago, ConfirmarWebpay, CrearCheckoutStripe, IniciarWebpay,
                    WebhookStripe, test_url)

urlpatterns = [
    path('checkout/', CrearCheckoutStripe.as_view(), name='crear_checkout_stripe'),
    path('confirmar/', ConfirmarPago.as_view(), name='confirmar_pago'),
    path('webhook/', WebhookStripe.as_view(), name='webhook_stripe'),
    path('webpay/iniciar/', IniciarWebpay.as_view(), name='webpay_iniciar'),
    path('webpay/confirmar/', ConfirmarWebpay.as_view(), name='webpay_confirmar'),
    path('webpay/anular/', AnularWebpay.as_view(), name='webpay_anular'),
    path('test/', test_url),
]
