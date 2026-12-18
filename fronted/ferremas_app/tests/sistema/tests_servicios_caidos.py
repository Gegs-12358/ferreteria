import json
from unittest.mock import Mock, patch

import requests
from django.test import TestCase, override_settings

from ferremas_app.models import MensajeContacto, RegistroAuditoria
from ferremas_app.tests.base import iniciar

CAIDO = requests.ConnectionError('el servicio no responde')


class ServiciosCaidosTests(TestCase):
    """Si un servicio no responde, la tienda lo dice con un mensaje claro en vez de mostrar un error 500."""

    @patch('ferremas_app.views.requests.post', side_effect=CAIDO)
    def test_formularios_de_cuentas(self, _):
        self.assertContains(self.client.post('/iniciar_sesion/', {'email': 'a@b.cl', 'password': 'x'}, follow=True),
                            'No se pudo conectar')
        self.assertContains(self.client.post('/recuperar-clave/', {'email': 'a@b.cl'}, follow=True),
                            'No se pudo conectar')
        self.assertContains(self.client.post('/restablecer/abc/', {'nueva': 'Nueva.Clave.2026',
                                                                   'confirmar': 'Nueva.Clave.2026'}),
                            'No se pudo conectar')

    @patch('ferremas_app.views.requests.request', side_effect=CAIDO)
    def test_cambiar_clave_y_pedidos(self, _):
        iniciar(self.client, 'BODEGUERO')
        self.assertContains(self.client.post('/cambiar-clave/', {'actual': 'x', 'nueva': 'Nueva.Clave.2026',
                                                                 'confirmar': 'Nueva.Clave.2026'}),
                            'No se pudo conectar')
        self.assertContains(self.client.post('/registrar-pedido/', {'codigo1': 'FER-1', 'cantidad1': '2'}),
                            'Error al registrar el pedido')

    @patch('ferremas_app.views.requests.request', side_effect=CAIDO)
    def test_pagos(self, _):
        iniciar(self.client)
        self.assertContains(self.client.get('/pago_exitoso/', {'session_id': 'cs_1'}), 'No pudimos confirmar',
                            status_code=402)
        self.assertContains(self.client.get('/webpay/retorno/', {'token_ws': 'tk'}), 'No pudimos confirmar',
                            status_code=502)

    @patch('ferremas_app.views.requests.get', side_effect=CAIDO)
    def test_bodega(self, _):
        iniciar(self.client, 'BODEGUERO')
        self.assertContains(self.client.get('/bodega/'), 'No se pudo consultar el catálogo')

    @patch('ferremas_app.views.requests.request')
    def test_webpay_inicia_pero_pagos_no_responde(self, llamada):
        iniciar(self.client)
        llamada.side_effect = [Mock(status_code=201, json=lambda: {'id': 3, 'total': '1000'}), CAIDO]
        resp = self.client.post('/webpay_checkout/', json.dumps({'carrito': [{'id': 1, 'cantidad': 1}]}),
                                content_type='application/json')
        self.assertEqual(resp.status_code, 502)


class CasosBordeTests(TestCase):
    """Entradas raras que no deben romper nada."""

    def test_retorno_de_webpay_sin_datos(self):
        iniciar(self.client)
        self.assertRedirects(self.client.get('/webpay/retorno/'), '/pago_erroneo/', fetch_redirect_response=False)

    @patch('ferremas_app.views.requests.post')
    def test_recuperar_sin_correo_o_con_auth_fallando(self, auth):
        self.assertContains(self.client.post('/recuperar-clave/', {'email': '  '}, follow=True), 'Ingresa tu correo')
        auth.assert_not_called()
        auth.return_value = Mock(status_code=500, json=lambda: {})
        self.assertContains(self.client.post('/recuperar-clave/', {'email': 'a@b.cl'}, follow=True),
                            'No se pudo enviar el enlace')

    def test_metodos_no_permitidos_en_el_puente(self):
        iniciar(self.client, 'ADMIN')
        casos = (('delete', '/api/productos/'), ('post', '/api/productos/buscar/'), ('post', '/api/productos/3/'),
                 ('put', '/api/usuarios/'), ('patch', '/api/usuarios/6f1c2b8e-1111-4c3a-9d2e-123456789abc/'))
        for metodo, ruta in casos:
            with self.subTest(metodo=metodo, ruta=ruta):
                self.assertEqual(getattr(self.client, metodo)(ruta).status_code, 405)

    @patch('ferremas_app.views.requests.request')
    def test_editar_usuario_con_cuerpo_que_no_es_json(self, llamada):
        iniciar(self.client, 'ADMIN')
        llamada.return_value = Mock(status_code=200, content=b'{}', headers={'Content-Type': 'application/json'})
        self.client.put('/api/usuarios/6f1c2b8e-1111-4c3a-9d2e-123456789abc/', 'no es json',
                        content_type='application/json')
        self.assertEqual(RegistroAuditoria.objects.get(accion='USUARIO_EDITADO').detalle, ', rol -')

    @override_settings(IP_DESDE_PROXY=True)
    def test_x_forwarded_for_invalido_usa_la_ip_directa(self):
        self.client.post('/contacto/', {'nombre': 'Ana', 'email': 'ana@prueba.cl', 'asunto': 'x', 'mensaje': 'hola'},
                         REMOTE_ADDR='10.1.1.1', HTTP_X_FORWARDED_FOR='no-es-ip')
        self.assertEqual(MensajeContacto.objects.count(), 1)

    def test_los_registros_se_leen_bien_en_el_admin(self):
        mensaje = MensajeContacto.objects.create(nombre='Ana', email='ana@prueba.cl', asunto='Stock', mensaje='?')
        self.assertEqual(str(mensaje), 'Stock (ana@prueba.cl)')
        registro = RegistroAuditoria.objects.create(accion='LOGOUT', usuario='ana@prueba.cl')
        self.assertIn('LOGOUT ana@prueba.cl', str(registro))
