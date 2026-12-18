import logging
import os

import requests
import stripe
from django.conf import settings
from django.http import JsonResponse
from rest_framework.response import Response
from rest_framework.views import APIView

from rest_framework.permissions import AllowAny

from . import webpay
from .autenticacion import token_de_servicio
from .models import TransaccionPago

stripe.api_key = os.environ.get('STRIPE_SECRET_KEY')
log = logging.getLogger(__name__)


def leer_pedido(pedido_id, token):
    """Pide el pedido con el token de quien llama: pedidos_ms solo lo entrega si es suyo."""
    resp = requests.get(f'{settings.PEDIDOS_URL}/api/pedidos_cliente/{pedido_id}/',
                        headers={'Authorization': f'Bearer {token}'}, timeout=5)
    return resp.json() if resp.status_code == 200 else None


def marcar_pagado(pedido_id, referencia, datos_pago=None):
    """Pasa el pedido a 'pagado'. Si ya lo hizo otra confirmación (409), no se repite."""
    resp = requests.patch(f'{settings.PEDIDOS_URL}/api/pedidos_cliente/{pedido_id}/',
                          json={'estado': 'pagado', 'datos_pago': datos_pago or {'stripe_session': referencia}},
                          headers={'Authorization': f'Bearer {token_de_servicio()}'}, timeout=15)
    if resp.status_code not in (200, 409):
        resp.raise_for_status()
    TransaccionPago.objects.filter(referencia=referencia).update(estado='pagado')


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
        TransaccionPago.objects.create(proveedor='stripe', referencia=sesion.id, pedido_id=pedido_id, monto=total,
                                       email_cliente=request.user.email)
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
                marcar_pagado(pedido_id, session_id)
                pedido = leer_pedido(pedido_id, request.auth) or pedido
        except KeyError:
            return Response({'error': 'Pago no encontrado'}, status=404)
        except stripe.InvalidRequestError:
            return Response({'error': 'Pago no encontrado'}, status=404)
        except (requests.RequestException, stripe.StripeError):
            log.exception('No se pudo confirmar el pago %s', session_id)
            return Response({'error': 'No se pudo confirmar el pago. Recarga la página.'}, status=502)
        return Response({'pedido': pedido})


class IniciarWebpay(APIView):
    """Crea el cobro en Webpay a partir de un pedido guardado. El monto sale del pedido, nunca del navegador."""

    def post(self, request):
        try:
            pedido_id = int(request.data.get('pedido_id'))
        except (TypeError, ValueError):
            return Response({'error': 'Falta el pedido'}, status=400)
        try:
            pedido = leer_pedido(pedido_id, request.auth)
        except requests.RequestException:
            return Response({'error': 'No se pudo leer el pedido. Intenta de nuevo.'}, status=502)
        if not pedido or pedido['usuario'] != request.user.email:
            return Response({'error': 'Pedido no encontrado'}, status=404)
        if pedido['estado'] != 'pago_en_proceso' or pedido.get('tipo_pago') != 'webpay':
            return Response({'error': 'Este pedido no está esperando un pago con Webpay'}, status=409)
        monto = int(float(pedido['total']))
        try:
            token, url = webpay.crear(pedido_id, monto, f'{settings.FRONTEND_URL}/webpay/retorno/')
        except webpay.ErrorWebpay:
            log.exception('No se pudo crear el cobro Webpay del pedido %s', pedido_id)
            cancelar_pedido(pedido_id)
            return Response({'error': 'Webpay no está disponible ahora. Intenta de nuevo o paga por transferencia.'},
                            status=502)
        TransaccionPago.objects.create(proveedor='webpay', referencia=token, pedido_id=pedido_id, monto=monto,
                                       email_cliente=request.user.email)
        return Response({'url': url, 'token': token})


class ConfirmarWebpay(APIView):
    """El cliente vuelve de Webpay con token_ws: se confirma con Transbank y solo entonces se marca pagado."""

    def post(self, request):
        token = request.data.get('token')
        if not isinstance(token, str) or not token:
            return Response({'error': 'Falta el token de pago'}, status=400)
        transaccion = TransaccionPago.objects.filter(proveedor='webpay', referencia=token,
                                                     email_cliente=request.user.email).first()
        if transaccion is None:
            return Response({'error': 'Pago no encontrado'}, status=404)
        pedido_id = transaccion.pedido_id
        try:
            if transaccion.estado == 'pagado':  # Recargar la página no vuelve a confirmar
                return Response({'pedido': leer_pedido(pedido_id, request.auth)})
            try:
                resultado = webpay.confirmar(token)
            except webpay.ErrorWebpay as exc:
                if exc.estado is None or exc.estado >= 500:
                    raise
                resultado = {}  # 4xx: token vencido, ya confirmado o rechazado por Transbank
            pedido = leer_pedido(pedido_id, request.auth)
            if pedido and webpay.aprobada(resultado, pedido_id, int(float(pedido['total']))):
                marcar_pagado(pedido_id, token, {'webpay_token': token,
                                                 'autorizacion': resultado.get('authorization_code'),
                                                 'tarjeta': (resultado.get('card_detail') or {}).get('card_number')})
                return Response({'pedido': leer_pedido(pedido_id, request.auth) or pedido})
            if pedido and pedido.get('estado') == 'pagado':  # Otra confirmación llegó primero
                transaccion.estado = 'pagado'
                transaccion.save(update_fields=['estado'])
                return Response({'pedido': pedido})
        except (requests.RequestException, webpay.ErrorWebpay):
            log.exception('No se pudo confirmar el pago Webpay del pedido %s', pedido_id)
            return Response({'error': 'No se pudo confirmar el pago. Revisa "Mis compras" antes de intentarlo otra vez.'},
                            status=502)
        log.warning('Webpay no aprobó el pedido %s: %s', pedido_id,
                    {k: resultado.get(k) for k in ('status', 'response_code', 'amount', 'buy_order')})
        transaccion.estado = 'fallido'
        transaccion.save(update_fields=['estado'])
        cancelar_pedido(pedido_id)
        return Response({'error': 'El pago fue rechazado. Tu pedido quedó anulado; puedes intentarlo de nuevo.'},
                        status=402)


class AnularWebpay(APIView):
    """El cliente canceló en Webpay o se le acabó el tiempo: el pedido queda anulado."""

    def post(self, request):
        pedido_id = webpay.pedido_de(request.data.get('orden'))
        transaccion = TransaccionPago.objects.filter(proveedor='webpay', pedido_id=pedido_id, estado='pendiente',
                                                     email_cliente=request.user.email).first()
        if pedido_id is None or transaccion is None:
            return Response({'error': 'Pago no encontrado'}, status=404)
        transaccion.estado = 'fallido'
        transaccion.save(update_fields=['estado'])
        cancelar_pedido(pedido_id)
        return Response({'ok': True})


class WebhookStripe(APIView):
    """Stripe avisa aquí cuando un pago se completa o vence, aunque el cliente haya cerrado la pestaña.

    No lleva token: se confía solo en la firma de Stripe (STRIPE_WEBHOOK_SECRET).
    """
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        if not settings.STRIPE_WEBHOOK_SECRET:
            return Response({'error': 'Webhook no configurado'}, status=503)
        try:
            evento = stripe.Webhook.construct_event(request.body, request.headers.get('Stripe-Signature', ''),
                                                    settings.STRIPE_WEBHOOK_SECRET)
        except (ValueError, stripe.SignatureVerificationError):
            return Response({'error': 'Firma inválida'}, status=400)

        if hasattr(evento, 'to_dict'):
            evento = evento.to_dict()  # Desde stripe 15 los objetos ya no son dict
        tipo, sesion = evento['type'], evento['data']['object']
        datos = sesion.get('metadata') or {}
        try:
            pedido_id = int(datos['pedido_id'])
        except (KeyError, TypeError, ValueError):
            return Response({'ok': True})  # No es un cobro de FERREMAS
        try:
            pedido = leer_pedido(pedido_id, token_de_servicio())
            if not pedido or pedido['estado'] != 'pago_en_proceso':
                return Response({'ok': True})  # Ya se procesó o no existe: nada que hacer
            if tipo in ('checkout.session.completed', 'checkout.session.async_payment_succeeded'):
                if sesion.get('payment_status') != 'paid':
                    return Response({'ok': True})  # Pago asíncrono todavía pendiente
                if sesion.get('currency') != 'clp' or sesion.get('amount_total') != int(float(pedido['total'])):
                    log.error('El pago %s no calza con el pedido %s', sesion.get('id'), pedido_id)
                    return Response({'ok': True})
                marcar_pagado(pedido_id, sesion.get('id'))
            elif tipo in ('checkout.session.expired', 'checkout.session.async_payment_failed'):
                cancelar_pedido(pedido_id)
        except requests.RequestException:
            # 500: Stripe vuelve a intentar más tarde
            log.exception('No se pudo procesar el aviso %s del pedido %s', tipo, pedido_id)
            return Response({'error': 'Reintentar'}, status=500)
        return Response({'ok': True})


def test_url(request):
    return JsonResponse({'ok': True})
