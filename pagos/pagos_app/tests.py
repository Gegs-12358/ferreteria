from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import Mock, patch

import jwt
import stripe
from django.conf import settings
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
