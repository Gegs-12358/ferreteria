import logging
import os

import requests
import stripe
from django.conf import settings
from django.http import JsonResponse
from rest_framework.response import Response
from rest_framework.views import APIView

from .autenticacion import token_de_servicio
from .models import TransaccionPago

stripe.api_key = os.environ.get('STRIPE_SECRET_KEY')
log = logging.getLogger(__name__)


def leer_pedido(pedido_id, token):
    """Pide el pedido con el token de quien llama: pedidos_ms solo lo entrega si es suyo."""
    resp = requests.get(f'{settings.PEDIDOS_URL}/api/pedidos_cliente/{pedido_id}/',
                        headers={'Authorization': f'Bearer {token}'}, timeout=5)
    return resp.json() if resp.status_code == 200 else None


def cancelar_pedido(pedido_id):
    """Si el cobro no se pudo iniciar, el pedido no queda colgado como 'pago en proceso'."""
    try:
        requests.patch(f'{settings.PEDIDOS_URL}/api/pedidos_cliente/{pedido_id}/', json={'estado': 'cancelado'},
                       headers={'Authorization': f'Bearer {token_de_servicio()}'}, timeout=5)
    except requests.RequestException:
        log.warning('No se pudo cancelar el pedido %s', pedido_id)


class CrearCheckoutStripe(APIView):
    """Crea el cobro a partir de un pedido guardado. El monto nunca viene del navegador."""

    def post(self, request):
        try:
            pedido_id = int(request.data.get('pedido_id'))
        except (TypeError, ValueError):
            return Response({'error': 'Falta el pedido'}, status=400)
        try:
            pedido = leer_pedido(pedido_id, request.auth)
            if not pedido or pedido['usuario'] != request.user.email:
                return Response({'error': 'Pedido no encontrado'}, status=404)
            if pedido['estado'] != 'pago_en_proceso':
                return Response({'error': 'Este pedido no está esperando un pago con tarjeta'}, status=409)

            total = int(float(pedido['total']))
            subtotal = sum(p['precio_unitario'] * p['cantidad'] for p in pedido['productos'])
            extras = {}
            if subtotal > total:
                cupon = stripe.Coupon.create(amount_off=subtotal - total, currency='clp', duration='once',
                                             name='Descuento por cantidad')
                extras['discounts'] = [{'coupon': cupon.id}]
            sesion = stripe.checkout.Session.create(
                allowed_payment_method_types=['card'],  # Stripe quitó payment_method_types en 2026-09-30
                mode='payment',
                customer_email=request.user.email,
                line_items=[{
                    'price_data': {
                        'currency': 'clp',
                        'product_data': {'name': p['nombre']},
                        'unit_amount': p['precio_unitario'],  # El peso chileno no usa centavos: no se multiplica por 100
                    },
                    'quantity': p['cantidad'],
                } for p in pedido['productos']],
                metadata={'pedido_id': str(pedido_id), 'usuario': request.user.email},
                success_url=f'{settings.FRONTEND_URL}/pago_exitoso/?session_id={{CHECKOUT_SESSION_ID}}',
                cancel_url=f'{settings.FRONTEND_URL}/carrito/',
                **extras)
        except stripe.AuthenticationError:
            log.error('Stripe rechazó la clave: revisa STRIPE_SECRET_KEY')
            cancelar_pedido(pedido_id)
            return Response({'error': 'El pago con tarjeta no está disponible por ahora. Puedes pagar por transferencia.'},
                            status=503)
        except stripe.StripeError:
            log.exception('No se pudo crear el cobro del pedido %s', pedido_id)
            cancelar_pedido(pedido_id)
            return Response({'error': 'No se pudo iniciar el pago. Intenta de nuevo.'}, status=502)
        except requests.RequestException:
            log.exception('No se pudo leer el pedido %s', pedido_id)
            return Response({'error': 'No se pudo iniciar el pago. Intenta de nuevo.'}, status=502)
        TransaccionPago.objects.create(stripe_payment_intent=sesion.id, monto=total, email_cliente=request.user.email)
        return Response({'url': sesion.url})


class ConfirmarPago(APIView):
    """Le pregunta a Stripe si el pago existe. Solo entonces el pedido queda como pagado."""

    def post(self, request):
        session_id = request.data.get('session_id')
        if not isinstance(session_id, str) or not session_id.startswith('cs_'):
            return Response({'error': 'Falta la sesión de pago'}, status=400)
        try:
            sesion = stripe.checkout.Session.retrieve(session_id)
            datos = sesion.metadata or {}
            if datos['usuario'] != request.user.email:
                return Response({'error': 'Pago no encontrado'}, status=404)
            pedido_id = int(datos['pedido_id'])
            if sesion.payment_status != 'paid':
                return Response({'error': 'Stripe todavía no confirma el pago'}, status=402)
            pedido = leer_pedido(pedido_id, request.auth)
            if not pedido or sesion.currency != 'clp' or sesion.amount_total != int(float(pedido['total'])):
                log.error('El pago %s no calza con el pedido %s', session_id, pedido_id)
                return Response({'error': 'El monto pagado no coincide con el pedido'}, status=409)
            if pedido['estado'] == 'pago_en_proceso':
                resp = requests.patch(
                    f'{settings.PEDIDOS_URL}/api/pedidos_cliente/{pedido_id}/',
                    json={'estado': 'pagado', 'datos_pago': {'stripe_session': session_id}},
                    headers={'Authorization': f'Bearer {token_de_servicio()}'}, timeout=15)
                # 409: otra confirmación del mismo pago llegó primero
                if resp.status_code not in (200, 409):
                    resp.raise_for_status()
                pedido = leer_pedido(pedido_id, request.auth) or pedido
        except KeyError:
            return Response({'error': 'Pago no encontrado'}, status=404)
        except stripe.InvalidRequestError:
            return Response({'error': 'Pago no encontrado'}, status=404)
        except (requests.RequestException, stripe.StripeError):
            log.exception('No se pudo confirmar el pago %s', session_id)
            return Response({'error': 'No se pudo confirmar el pago. Recarga la página.'}, status=502)
        TransaccionPago.objects.filter(stripe_payment_intent=session_id).update(estado='pagado')
        return Response({'pedido': pedido})


def test_url(request):
    return JsonResponse({'ok': True})
