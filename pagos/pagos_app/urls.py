from django.urls import path

from .views import ConfirmarPago, CrearCheckoutStripe, test_url

urlpatterns = [
    path('checkout/', CrearCheckoutStripe.as_view(), name='crear_checkout_stripe'),
    path('confirmar/', ConfirmarPago.as_view(), name='confirmar_pago'),
    path('test/', test_url),
]
