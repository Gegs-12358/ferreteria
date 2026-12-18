from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import Mock, patch

import jwt
import requests
import stripe
from django.conf import settings
from django.test import override_settings
from rest_framework.test import APITestCase

from .models import TransaccionPago


def token(email='ana@prueba.cl', rol='CLIENTE'):
    return jwt.encode({'sub': email, 'rol': rol, 'exp': datetime.now(timezone.utc) + timedelta(minutes=5)},
                      settings.JWT_SECRET, algorithm='HS256')


def pedido(**cambios):
    return {'id': 7, 'usuario': 'ana@prueba.cl', 'estado': 'pago_en_proceso', 'total': '44955.00',
            'productos': [{'codigo': '2', 'nombre': 'Martillo', 'cantidad': 5, 'precio_unitario': 9990}], **cambios}


def sesion(**cambios):
    base = {'payment_status': 'paid', 'currency': 'clp', 'amount_total': 44955,
            'metadata': {'pedido_id': '7', 'usuario': 'ana@prueba.cl'}}
    return SimpleNamespace(**{**base, **cambios})


class PagosTests(APITestCase):
    def setUp(self):
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {token()}')
        for nombre in ('get', 'patch'):
            p = patch(f'pagos_app.views.requests.{nombre}')
            setattr(self, nombre, p.start())
            self.addCleanup(p.stop)
        self.get.return_value = Mock(status_code=200, json=lambda: pedido())
        self.patch.return_value = Mock(status_code=200)

    def confirmar(self, s):
        with patch('pagos_app.views.stripe.checkout.Session.retrieve', **({'side_effect': s} if isinstance(s, Exception) else {'return_value': s})):
            return self.client.post('/pagos/confirmar/', {'session_id': 'cs_test_1'}, format='json').status_code

    def test_exige_token(self):
        self.client.credentials()
        self.assertEqual(self.client.post('/pagos/checkout/').status_code, 401)
        self.assertEqual(self.client.post('/pagos/confirmar/').status_code, 401)

    @patch('pagos_app.views.stripe.Coupon.create', return_value=SimpleNamespace(id='c1'))
    @patch('pagos_app.views.stripe.checkout.Session.create', return_value=SimpleNamespace(id='cs_test_1', url='https://stripe/x'))
    def test_cobra_el_monto_del_pedido_y_no_el_del_navegador(self, crear, cupon):
        resp = self.client.post('/pagos/checkout/', {'pedido_id': 7, 'carrito': [{'price': 1}], 'total': 1}, format='json')
        self.assertEqual(resp.status_code, 200)
        item = crear.call_args.kwargs['line_items'][0]
        self.assertEqual((item['price_data']['unit_amount'], item['quantity']), (9990, 5))  # Sin multiplicar por 100
        self.assertEqual(crear.call_args.kwargs['allowed_payment_method_types'], ['card'])
        self.assertNotIn('payment_method_types', crear.call_args.kwargs)
        self.assertEqual(cupon.call_args.kwargs['amount_off'], 49950 - 44955)
        self.assertEqual(TransaccionPago.objects.get().monto, 44955)

    @patch('pagos_app.views.stripe.checkout.Session.create', side_effect=stripe.AuthenticationError('sin clave'))
    def test_sin_clave_de_stripe_avisa_que_use_transferencia(self, crear):
        resp = self.client.post('/pagos/checkout/', {'pedido_id': 7}, format='json')
        self.assertEqual(resp.status_code, 503)
        self.assertIn('transferencia', resp.json()['error'])
        self.assertEqual(self.patch.call_args.kwargs['json'], {'estado': 'cancelado'})

    @patch('pagos_app.views.stripe.Coupon.create', return_value=SimpleNamespace(id='c1'))
    @patch('pagos_app.views.stripe.checkout.Session.create', side_effect=stripe.InvalidRequestError('mal', None))
    def test_si_stripe_rechaza_el_cobro_el_pedido_se_cancela(self, crear, cupon):
        self.assertEqual(self.client.post('/pagos/checkout/', {'pedido_id': 7}, format='json').status_code, 502)
        self.assertTrue(self.patch.call_args.args[0].endswith('/api/pedidos_cliente/7/'))
        self.assertEqual(self.patch.call_args.kwargs['json'], {'estado': 'cancelado'})

    def test_no_cobra_pedidos_ajenos_ni_ya_pagados(self):
        self.get.return_value = Mock(status_code=404)
        self.assertEqual(self.client.post('/pagos/checkout/', {'pedido_id': 7}).status_code, 404)
        self.get.return_value = Mock(status_code=200, json=lambda: pedido(estado='pagado'))
        self.assertEqual(self.client.post('/pagos/checkout/', {'pedido_id': 7}).status_code, 409)

    def test_pago_real_marca_el_pedido(self):
        self.assertEqual(self.confirmar(sesion()), 200)
        self.assertEqual(self.patch.call_args.kwargs['json']['estado'], 'pagado')
        servicio = self.patch.call_args.kwargs['headers']['Authorization'][7:]
        self.assertEqual(jwt.decode(servicio, settings.JWT_SECRET, algorithms=['HS256'])['rol'], 'SERVICIO')

    def test_sin_pago_real_no_se_marca(self):
        self.assertEqual(self.confirmar(sesion(payment_status='unpaid')), 402)
        self.assertEqual(self.confirmar(sesion(amount_total=1)), 409)
        self.assertEqual(self.confirmar(sesion(metadata={'pedido_id': '7', 'usuario': 'otro@prueba.cl'})), 404)
        self.assertEqual(self.confirmar(sesion(metadata={})), 404)
        self.assertEqual(self.confirmar(stripe.InvalidRequestError('no existe', None)), 404)
        self.patch.assert_not_called()

    def test_confirmar_dos_veces_no_repite(self):
        self.get.return_value = Mock(status_code=200, json=lambda: pedido(estado='pagado'))
        self.assertEqual(self.confirmar(sesion()), 200)
        self.patch.assert_not_called()


def aviso(tipo='checkout.session.completed', **cambios):
    sesion = {'id': 'cs_test_1', 'payment_status': 'paid', 'currency': 'clp', 'amount_total': 44955,
              'metadata': {'pedido_id': '7', 'usuario': 'ana@prueba.cl'}, **cambios}
    return {'type': tipo, 'data': {'object': sesion}}


@override_settings(STRIPE_WEBHOOK_SECRET='whsec_prueba')
class WebhookTests(APITestCase):
    """Stripe avisa directo a pagos: sirve aunque el cliente cierre la pestaña antes de volver."""

    def setUp(self):
        for nombre in ('get', 'patch'):
            p = patch(f'pagos_app.views.requests.{nombre}')
            setattr(self, nombre, p.start())
            self.addCleanup(p.stop)
        self.get.return_value = Mock(status_code=200, json=lambda: pedido())
        self.patch.return_value = Mock(status_code=200)

    def enviar(self, evento):
        efecto = {'side_effect': evento} if isinstance(evento, Exception) else {'return_value': evento}
        with patch('pagos_app.views.stripe.Webhook.construct_event', **efecto):
            return self.client.post('/pagos/webhook/', b'{}', content_type='application/json',
                                    HTTP_STRIPE_SIGNATURE='t=1,v1=x')

    def test_sin_firma_valida_no_hace_nada(self):
        resp = self.enviar(stripe.SignatureVerificationError('mala', 't=1,v1=x'))
        self.assertEqual(resp.status_code, 400)
        self.patch.assert_not_called()

    @override_settings(STRIPE_WEBHOOK_SECRET='')
    def test_sin_secreto_configurado_responde_503(self):
        self.assertEqual(self.enviar(aviso()).status_code, 503)

    def test_pago_completo_marca_el_pedido_aunque_el_cliente_no_vuelva(self):
        TransaccionPago.objects.create(referencia='cs_test_1', monto=44955, email_cliente='ana@prueba.cl')
        self.assertEqual(self.enviar(aviso()).status_code, 200)
        self.assertEqual(self.patch.call_args.kwargs['json']['estado'], 'pagado')
        self.assertEqual(TransaccionPago.objects.get().estado, 'pagado')
        token_usado = self.get.call_args.kwargs['headers']['Authorization'][7:]
        self.assertEqual(jwt.decode(token_usado, settings.JWT_SECRET, algorithms=['HS256'])['rol'], 'SERVICIO')

    def test_monto_distinto_o_pago_pendiente_no_marca(self):
        for evento in (aviso(amount_total=1), aviso(currency='usd'), aviso(payment_status='unpaid')):
            self.assertEqual(self.enviar(evento).status_code, 200)
        self.patch.assert_not_called()

    def test_pedido_ya_pagado_no_se_repite(self):
        self.get.return_value = Mock(status_code=200, json=lambda: pedido(estado='pagado'))
        self.assertEqual(self.enviar(aviso()).status_code, 200)
        self.patch.assert_not_called()

    def test_sesion_vencida_cancela_el_pedido(self):
        self.assertEqual(self.enviar(aviso('checkout.session.expired', payment_status='unpaid')).status_code, 200)
        self.assertEqual(self.patch.call_args.kwargs['json'], {'estado': 'cancelado'})

    def test_si_pedidos_no_responde_stripe_reintenta(self):
        import requests
        self.get.side_effect = requests.ConnectionError()
        self.assertEqual(self.enviar(aviso()).status_code, 500)

    def test_firma_real_de_stripe(self):
        import hashlib, hmac, json, time
        cuerpo = json.dumps({'id': 'evt_1', 'object': 'event', **aviso()}).encode()
        t = int(time.time())
        firma = hmac.new(b'whsec_prueba', f'{t}.'.encode() + cuerpo, hashlib.sha256).hexdigest()
        resp = self.client.post('/pagos/webhook/', cuerpo, content_type='application/json',
                                HTTP_STRIPE_SIGNATURE=f't={t},v1={firma}')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(self.patch.call_args.kwargs['json']['estado'], 'pagado')
        resp = self.client.post('/pagos/webhook/', cuerpo + b' ', content_type='application/json',
                                HTTP_STRIPE_SIGNATURE=f't={t},v1={firma}')
        self.assertEqual(resp.status_code, 400)  # Un byte cambiado y la firma ya no sirve


def pedido_webpay(**cambios):
    return pedido(tipo_pago='webpay', **cambios)


def respuesta_tbk(estado=200, **datos):
    return Mock(status_code=estado, json=lambda: datos)


def aprobado(**cambios):
    return respuesta_tbk(**{'status': 'AUTHORIZED', 'response_code': 0, 'amount': 44955, 'buy_order': 'FERREMAS-7',
                            'authorization_code': '1213', 'card_detail': {'card_number': '6623'}, **cambios})


class WebpayTests(APITestCase):
    """Webpay Plus: el monto sale del pedido y solo se marca pagado lo que Transbank autoriza."""

    def setUp(self):
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {token()}')
        for nombre in ('get', 'patch'):
            p = patch(f'pagos_app.views.requests.{nombre}')
            setattr(self, nombre, p.start())
            self.addCleanup(p.stop)
        p = patch('pagos_app.webpay.requests.request')
        self.tbk = p.start()
        self.addCleanup(p.stop)
        self.get.return_value = Mock(status_code=200, json=lambda: pedido_webpay())
        self.patch.return_value = Mock(status_code=200)

    def iniciar(self, **datos):
        return self.client.post('/pagos/webpay/iniciar/', {'pedido_id': 7, **datos}, format='json')

    def confirmar(self, tok='tok_1'):
        return self.client.post('/pagos/webpay/confirmar/', {'token': tok}, format='json')

    def estado_pedido(self):
        llamadas = [c.kwargs['json']['estado'] for c in self.patch.call_args_list]
        return llamadas[-1] if llamadas else None

    # --- Iniciar ---
    def test_iniciar_cobra_el_total_del_pedido(self):
        self.tbk.return_value = respuesta_tbk(token='tok_1', url='https://webpay3gint.transbank.cl/webpayserver/initTransaction')
        resp = self.iniciar(total=1, amount=1)  # Lo que mande el navegador se ignora
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()['token'], 'tok_1')
        metodo, url = self.tbk.call_args.args
        cuerpo, cabeceras = self.tbk.call_args.kwargs['json'], self.tbk.call_args.kwargs['headers']
        self.assertEqual((metodo, cuerpo['amount'], cuerpo['buy_order']), ('POST', 44955, 'FERREMAS-7'))
        self.assertTrue(url.endswith('/rswebpaytransaction/api/webpay/v1.2/transactions'))
        self.assertTrue(cuerpo['return_url'].endswith('/webpay/retorno/'))
        self.assertEqual(set(cabeceras) >= {'Tbk-Api-Key-Id', 'Tbk-Api-Key-Secret'}, True)
        t = TransaccionPago.objects.get()
        self.assertEqual((t.proveedor, t.referencia, t.pedido_id, t.monto, t.estado), ('webpay', 'tok_1', 7, 44955, 'pendiente'))

    def test_iniciar_exige_token_y_pedido_propio_en_espera(self):
        self.client.credentials()
        self.assertEqual(self.iniciar().status_code, 401)
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {token()}')
        self.assertEqual(self.client.post('/pagos/webpay/iniciar/', {}, format='json').status_code, 400)
        for respuesta, codigo in ((Mock(status_code=404), 404),
                                  (Mock(status_code=200, json=lambda: pedido_webpay(usuario='otro@prueba.cl')), 404),
                                  (Mock(status_code=200, json=lambda: pedido_webpay(estado='pagado')), 409),
                                  (Mock(status_code=200, json=lambda: pedido(tipo_pago='stripe')), 409)):
            self.get.return_value = respuesta
            self.assertEqual(self.iniciar().status_code, codigo)
        self.tbk.assert_not_called()

    def test_si_webpay_no_responde_el_pedido_se_cancela(self):
        import requests as r
        for efecto in (r.ConnectionError(), None):
            self.tbk.side_effect = efecto
            self.tbk.return_value = respuesta_tbk(500)
            self.patch.reset_mock()
            resp = self.iniciar()
            self.assertEqual(resp.status_code, 502)
            self.assertIn('transferencia', resp.json()['error'])
            self.assertEqual(self.estado_pedido(), 'cancelado')
        self.assertFalse(TransaccionPago.objects.exists())

    # --- Confirmar ---
    def crear_transaccion(self, **cambios):
        datos = {'proveedor': 'webpay', 'referencia': 'tok_1', 'pedido_id': 7, 'monto': 44955,
                 'email_cliente': 'ana@prueba.cl', **cambios}
        return TransaccionPago.objects.create(**datos)

    def test_pago_autorizado_marca_el_pedido(self):
        self.crear_transaccion()
        self.tbk.return_value = aprobado()
        resp = self.confirmar()
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(self.tbk.call_args.args[0], 'PUT')
        self.assertTrue(self.tbk.call_args.args[1].endswith('/transactions/tok_1'))
        cambio = self.patch.call_args.kwargs['json']
        self.assertEqual(cambio['estado'], 'pagado')
        self.assertEqual(cambio['datos_pago'], {'webpay_token': 'tok_1', 'autorizacion': '1213', 'tarjeta': '6623'})
        self.assertEqual(TransaccionPago.objects.get().estado, 'pagado')

    def test_lo_que_no_calza_no_se_marca_y_se_anula(self):
        casos = (aprobado(status='FAILED'), aprobado(response_code=-1), aprobado(amount=1),
                 aprobado(buy_order='FERREMAS-8'), respuesta_tbk(422, error_message='Transaction already locked'))
        for respuesta in casos:
            TransaccionPago.objects.all().delete()
            self.crear_transaccion()
            self.patch.reset_mock()
            self.tbk.return_value = respuesta
            with self.subTest(respuesta=respuesta.json()):
                self.assertEqual(self.confirmar().status_code, 402)
                self.assertEqual(self.estado_pedido(), 'cancelado')
                self.assertEqual(TransaccionPago.objects.get().estado, 'fallido')

    def test_recargar_la_pagina_no_confirma_dos_veces(self):
        self.crear_transaccion(estado='pagado')
        self.get.return_value = Mock(status_code=200, json=lambda: pedido_webpay(estado='pagado'))
        self.assertEqual(self.confirmar().status_code, 200)
        self.tbk.assert_not_called()
        self.patch.assert_not_called()

    def test_si_otra_confirmacion_llego_primero_no_se_anula(self):
        self.crear_transaccion()
        self.tbk.return_value = respuesta_tbk(422, error_message='Transaction already committed')
        self.get.return_value = Mock(status_code=200, json=lambda: pedido_webpay(estado='pagado'))
        self.assertEqual(self.confirmar().status_code, 200)
        self.patch.assert_not_called()
        self.assertEqual(TransaccionPago.objects.get().estado, 'pagado')

    def test_no_se_confirma_el_pago_de_otro_cliente(self):
        self.crear_transaccion(email_cliente='otro@prueba.cl')
        self.assertEqual(self.confirmar().status_code, 404)
        self.assertEqual(self.client.post('/pagos/webpay/confirmar/', {}, format='json').status_code, 400)
        self.tbk.assert_not_called()

    def test_si_transbank_falla_no_se_anula_el_pedido(self):
        self.crear_transaccion()
        self.tbk.return_value = respuesta_tbk(503)
        self.assertEqual(self.confirmar().status_code, 502)
        self.patch.assert_not_called()
        self.assertEqual(TransaccionPago.objects.get().estado, 'pendiente')

    # --- Anular ---
    def test_cancelar_en_webpay_anula_el_pedido(self):
        self.crear_transaccion()
        resp = self.client.post('/pagos/webpay/anular/', {'orden': 'FERREMAS-7'}, format='json')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(self.estado_pedido(), 'cancelado')
        self.assertEqual(TransaccionPago.objects.get().estado, 'fallido')
        # Repetirlo, una orden ajena o inventada no hace nada
        self.patch.reset_mock()
        for orden in ('FERREMAS-7', 'FERREMAS-8', 'OTRA-7', 'FERREMAS-x', None):
            self.assertEqual(self.client.post('/pagos/webpay/anular/', {'orden': orden}, format='json').status_code, 404)
        self.patch.assert_not_called()


class ErroresDePagosTests(APITestCase):
    """Datos que faltan, tokens falsos y servicios que no responden: nunca un error 500 ni un cobro a medias."""

    def setUp(self):
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {token()}')
        for nombre in ('get', 'patch'):
            p = patch(f'pagos_app.views.requests.{nombre}')
            setattr(self, nombre, p.start())
            self.addCleanup(p.stop)
        self.get.return_value = Mock(status_code=200, json=lambda: pedido())
        self.patch.return_value = Mock(status_code=200)

    def test_token_falso(self):
        self.client.credentials(HTTP_AUTHORIZATION='Bearer no-es-un-token')
        self.assertEqual(self.client.post('/pagos/checkout/', {'pedido_id': 7}).status_code, 401)

    def test_faltan_datos(self):
        for cuerpo in ({}, {'pedido_id': 'siete'}):
            self.assertEqual(self.client.post('/pagos/checkout/', cuerpo, format='json').status_code, 400)
            self.assertEqual(self.client.post('/pagos/webpay/iniciar/', cuerpo, format='json').status_code, 400)
        for sesion_id in (None, 'otra-cosa', 5):
            self.assertEqual(self.client.post('/pagos/confirmar/', {'session_id': sesion_id}, format='json').status_code,
                             400)
        self.get.assert_not_called()

    def test_si_pedidos_no_responde(self):
        self.get.side_effect = requests.ConnectionError
        self.assertEqual(self.client.post('/pagos/checkout/', {'pedido_id': 7}, format='json').status_code, 502)
        self.assertEqual(self.client.post('/pagos/webpay/iniciar/', {'pedido_id': 7}, format='json').status_code, 502)
        self.assertFalse(TransaccionPago.objects.exists())

    def test_si_stripe_no_responde_al_confirmar(self):
        with patch('pagos_app.views.stripe.checkout.Session.retrieve', side_effect=stripe.APIConnectionError('caído')):
            self.assertEqual(self.client.post('/pagos/confirmar/', {'session_id': 'cs_1'}, format='json').status_code,
                             502)

    def test_si_pedidos_falla_al_marcar_pagado_se_puede_reintentar(self):
        self.patch.return_value = Mock(status_code=500, raise_for_status=Mock(side_effect=requests.HTTPError))
        with patch('pagos_app.views.stripe.checkout.Session.retrieve', return_value=sesion()):
            self.assertEqual(self.client.post('/pagos/confirmar/', {'session_id': 'cs_1'}, format='json').status_code,
                             502)

    @patch('pagos_app.views.stripe.checkout.Session.create', side_effect=stripe.AuthenticationError('sin clave'))
    def test_si_no_se_puede_cancelar_el_pedido_igual_responde(self, _):
        self.patch.side_effect = requests.ConnectionError
        self.assertEqual(self.client.post('/pagos/checkout/', {'pedido_id': 7}, format='json').status_code, 503)

    @patch('pagos_app.webpay.requests.request')
    def test_respuestas_raras_de_webpay(self, tbk):
        self.get.return_value = Mock(status_code=200, json=lambda: pedido_webpay())
        tbk.return_value = Mock(status_code=200, json=Mock(side_effect=ValueError))  # No es JSON
        self.assertEqual(self.client.post('/pagos/webpay/iniciar/', {'pedido_id': 7}, format='json').status_code, 502)
        tbk.return_value = respuesta_tbk(url='https://webpay3gint.transbank.cl/x')  # Sin token
        self.assertEqual(self.client.post('/pagos/webpay/iniciar/', {'pedido_id': 7}, format='json').status_code, 502)
        self.assertFalse(TransaccionPago.objects.exists())


@override_settings(STRIPE_WEBHOOK_SECRET='whsec_prueba')
class WebhookAjenoTests(APITestCase):
    def test_un_cobro_que_no_es_de_ferremas_se_ignora(self):
        evento = {'type': 'checkout.session.completed', 'data': {'object': {'id': 'cs_1', 'metadata': {'otro': 'x'}}}}
        with patch('pagos_app.views.stripe.Webhook.construct_event', return_value=evento), \
                patch('pagos_app.views.requests.get') as get:
            resp = self.client.post('/pagos/webhook/', b'{}', content_type='application/json',
                                    HTTP_STRIPE_SIGNATURE='t=1,v1=x')
        self.assertEqual(resp.status_code, 200)
        get.assert_not_called()
