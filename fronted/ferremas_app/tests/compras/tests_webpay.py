import json
from unittest.mock import Mock, patch

from django.test import Client, TestCase

from ferremas_app.tests.base import iniciar


class WebpayTiendaTests(TestCase):
    def entrar(self):
        iniciar(self.client)

    def pedir(self, cliente=None):
        return (cliente or self.client).post('/webpay_checkout/', json.dumps({'carrito': [{'id': 1, 'cantidad': 2, 'precio': 1}]}),
                                             content_type='application/json')

    @patch('ferremas_app.views.requests.request')
    def test_el_checkout_crea_el_pedido_y_entrega_el_token(self, llamada):
        self.assertEqual(self.pedir().status_code, 401)
        self.entrar()
        llamada.side_effect = [Mock(status_code=201, json=lambda: {'id': 7, 'total': '20000'}),
                               Mock(status_code=200, json=lambda: {'url': 'https://webpay3gint.transbank.cl/x', 'token': 'tok_1'})]
        resp = self.pedir()
        self.assertEqual(resp.json(), {'webpay_url': 'https://webpay3gint.transbank.cl/x', 'token': 'tok_1'})
        pedido, inicio = llamada.call_args_list
        self.assertEqual(pedido.kwargs['json']['tipo_pago'], 'webpay')
        self.assertNotIn('precio', json.dumps(pedido.kwargs['json']))  # Solo id y cantidad
        self.assertEqual(inicio.kwargs['json'], {'pedido_id': 7})

    @patch('ferremas_app.views.requests.request')
    def test_si_pagos_falla_se_avisa(self, llamada):
        self.entrar()
        llamada.side_effect = [Mock(status_code=201, json=lambda: {'id': 7, 'total': '1'}),
                               Mock(status_code=502, json=lambda: {'error': 'Webpay no está disponible ahora'})]
        resp = self.pedir()
        self.assertEqual(resp.status_code, 502)
        self.assertIn('Webpay no está disponible', resp.json()['error'])

    def test_el_checkout_exige_csrf(self):
        self.assertEqual(self.pedir(Client(enforce_csrf_checks=True)).status_code, 403)

    @patch('ferremas_app.views.requests.request')
    def test_retorno_con_pago_muestra_la_boleta(self, llamada):
        self.entrar()
        llamada.return_value = Mock(status_code=200, json=lambda: {'pedido': {'total': '20000', 'productos': [
            {'codigo': '1', 'nombre': 'Taladro <b>x</b>', 'precio_unitario': 10000, 'cantidad': 2}]}})
        resp = self.client.get('/webpay/retorno/?token_ws=tok_1')
        self.assertContains(resp, 'Taladro')
        self.assertNotContains(resp, '<b>x</b>')
        self.assertTrue(llamada.call_args.args[1].endswith('/pagos/webpay/confirmar/'))
        self.assertEqual(llamada.call_args.kwargs['json'], {'token': 'tok_1'})

    @patch('ferremas_app.views.requests.request')
    def test_retorno_rechazado_lo_dice(self, llamada):
        self.entrar()
        llamada.return_value = Mock(status_code=402, json=lambda: {'error': 'El pago fue rechazado.'})
        self.assertContains(self.client.get('/webpay/retorno/?token_ws=tok_1'), 'rechazado', status_code=402)

    @patch('ferremas_app.views.requests.request')
    def test_cancelar_o_tiempo_agotado_anula_el_pedido(self, llamada):
        self.entrar()
        llamada.return_value = Mock(status_code=200, json=lambda: {'ok': True})
        for consulta in ('TBK_TOKEN=t&TBK_ORDEN_COMPRA=FERREMAS-7&TBK_ID_SESION=7',     # Canceló
                         'TBK_ORDEN_COMPRA=FERREMAS-7&TBK_ID_SESION=7',                 # Se acabó el tiempo
                         'token_ws=t&TBK_TOKEN=t&TBK_ORDEN_COMPRA=FERREMAS-7'):         # Error en el formulario
            llamada.reset_mock()
            self.assertContains(self.client.get(f'/webpay/retorno/?{consulta}'), 'quedó anulado')
            self.assertTrue(llamada.call_args.args[1].endswith('/pagos/webpay/anular/'))
            self.assertEqual(llamada.call_args.kwargs['json'], {'orden': 'FERREMAS-7'})

    def test_el_post_de_transbank_se_repite_como_get(self):
        transbank = Client(enforce_csrf_checks=True)  # Viene de otro sitio, sin token CSRF
        resp = transbank.post('/webpay/retorno/', {'TBK_TOKEN': 't', 'TBK_ORDEN_COMPRA': 'FERREMAS-7', 'otro': '<x>'})
        self.assertEqual(resp.status_code, 302)
        self.assertTrue(resp['Location'].startswith('/webpay/retorno/?'))
        self.assertIn('TBK_ORDEN_COMPRA=FERREMAS-7', resp['Location'])
        self.assertNotIn('otro', resp['Location'])  # Solo pasan los parámetros de Webpay

    def test_sin_sesion_no_confirma_nada(self):
        with patch('ferremas_app.views.requests.request') as llamada:
            self.assertContains(self.client.get('/webpay/retorno/?token_ws=tok_1'), 'sesión venció', status_code=401)
            llamada.assert_not_called()
