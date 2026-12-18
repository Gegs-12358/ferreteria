import json
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock, patch

import jwt
from django.conf import settings
from django.test import Client, TestCase


def token(rol='CLIENTE', clave=None):
    ahora = datetime.now(timezone.utc)
    return jwt.encode({'sub': 'ana@prueba.cl', 'nombre': 'Ana', 'rol': rol, 'iat': ahora, 'exp': ahora + timedelta(hours=1)},
                      clave or settings.JWT_SECRET, algorithm='HS256')


class FrontedTests(TestCase):
    def enviar(self, ruta, datos, cliente=None):
        return (cliente or self.client).post(ruta, json.dumps(datos), content_type='application/json')

    def entrar(self, rol='CLIENTE'):
        self.assertEqual(self.enviar('/sincronizar_sesion/', {'token': token(rol)}).status_code, 200)

    def test_nadie_se_declara_admin_desde_el_navegador(self):
        for datos in ({'rol': 'ADMIN', 'email': 'x', 'nombre': 'x'}, {'token': 'x', 'rol': 'ADMIN'}, {}, [],
                      {'token': token('ADMIN', 'otra-clave-distinta-de-mas-de-32-caracteres')}):
            self.assertEqual(self.enviar('/sincronizar_sesion/', datos).status_code, 401)
        self.assertNotIn('usuario_rol', self.client.session)
        self.assertEqual(self.client.get('/usuarios/crud/').status_code, 302)

    def test_el_rol_sale_del_token(self):
        self.enviar('/sincronizar_sesion/', {'token': token('CLIENTE'), 'rol': 'ADMIN'})
        self.assertEqual(self.client.session['usuario_rol'], 'CLIENTE')
        self.entrar('ADMIN')
        self.assertEqual(self.client.get('/usuarios/crud/').status_code, 200)

    def test_csrf_activo(self):
        estricto = Client(enforce_csrf_checks=True)
        for ruta in ('/sincronizar_sesion/', '/cerrar_sesion/', '/stripe_checkout/', '/pedido_transferencia/', '/aprobar_pedido/1/'):
            self.assertEqual(self.enviar(ruta, {}, estricto).status_code, 403, ruta)

    @patch('ferremas_app.views.requests.request')
    def test_abrir_pago_exitoso_no_registra_nada(self, llamada):
        self.entrar()
        self.assertRedirects(self.client.get('/pago_exitoso/'), '/pago_erroneo/')
        llamada.assert_not_called()
        llamada.return_value = Mock(status_code=402, json=lambda: {'error': 'Stripe todavía no confirma el pago'})
        self.assertContains(self.client.get('/pago_exitoso/?session_id=cs_x'), 'todavía no confirma', status_code=402)

    @patch('ferremas_app.views.requests.request')
    def test_la_boleta_no_ejecuta_html_guardado(self, llamada):
        self.entrar()
        llamada.return_value = Mock(status_code=200, json=lambda: {'pedido': {'total': '1', 'productos': [
            {'codigo': '1', 'nombre': '</script><script>alert(1)</script>', 'precio_unitario': 1, 'cantidad': 1}]}})
        self.assertNotContains(self.client.get('/pago_exitoso/?session_id=cs_x'), '<script>alert(1)')

    @patch('ferremas_app.views.requests.request')
    def test_el_checkout_no_reenvia_precios(self, llamada):
        self.assertEqual(self.enviar('/stripe_checkout/', {'carrito': []}).status_code, 401)
        self.entrar()
        llamada.side_effect = [Mock(status_code=201, json=lambda: {'id': 7, 'total': '1'}),
                               Mock(status_code=200, json=lambda: {'url': 'https://stripe/x'})]
        resp = self.enviar('/stripe_checkout/', {'carrito': [{'id': '1', 'cantidad': 2, 'precio_unitario': 1}], 'total': 1})
        self.assertEqual(resp.json(), {'url': 'https://stripe/x'})
        self.assertEqual(llamada.call_args_list[0].kwargs['json']['carrito'], [{'id': '1', 'cantidad': 2}])

    @patch('ferremas_app.views.requests.request')
    def test_paginas_de_pedidos_se_muestran(self, llamada):
        base = {'id': 1, 'fecha': None, 'usuario': 'ana@prueba.cl', 'productos': [], 'total': '1', 'direccion': 'x',
                'tipo_pago': 'x', 'datos_pago': {'a': '<b>x</b>'}}
        estados = ('pagado', 'aprobado', 'preparacion', 'entregado_a_vendedor', 'despachado', 'entregado', 'pendiente_pago')
        llamada.return_value = Mock(status_code=200, json=lambda: [{**base, 'estado': e} for e in estados])
        for rol in ('CLIENTE', 'VENDEDOR', 'BODEGUERO', 'CONTADOR'):
            self.entrar(rol)
            resp = self.client.get('/pedidos/')
            self.assertContains(resp, 'Pedidos')
            self.assertNotContains(resp, '<b>x</b>')
        for ruta in ('/', '/carrito/', '/iniciar_sesion/', '/registrate/', '/martillos/'):
            self.assertEqual(self.client.get(ruta).status_code, 200, ruta)

    @patch('ferremas_app.views.requests.request')
    def test_pedido_entre_sucursales_valida_el_formulario(self, llamada):
        self.entrar('BODEGUERO')
        base = {'sucursal_origen': 'Santiago', 'sucursal_destino': 'Maipú', 'codigo1': 'A1', 'cantidad1': '3'}
        for malo in ({'cantidad1': ''}, {'cantidad1': '0'}, {'cantidad1': 'x'}, {'codigo2': 'B2'}, {'codigo1': '', 'cantidad1': ''}):
            resp = self.client.post('/registrar-pedido/', {**base, **malo})
            self.assertEqual(resp.status_code, 200)
            self.assertNotContains(resp, 'correctamente')
        llamada.assert_not_called()
        llamada.return_value = Mock(status_code=201)
        # El producto 2 vacío ya no hace caer la página
        self.assertContains(self.client.post('/registrar-pedido/', {**base, 'codigo2': '', 'cantidad2': ''}), 'correctamente')
        self.assertEqual(llamada.call_args.kwargs['json']['productos'], [{'codigo': 'A1', 'cantidad': 3}])

    def test_debug_apagado_por_defecto(self):
        import subprocess, sys
        salida = subprocess.run([sys.executable, '-c', 'import os,django;os.environ.pop("DJANGO_DEBUG",None);'
                                 'os.environ["DJANGO_SETTINGS_MODULE"]="ferremas_project.settings";django.setup();'
                                 'from django.conf import settings;print(settings.DEBUG)'],
                                capture_output=True, text=True, env={**__import__('os').environ, 'DJANGO_DEBUG': ''})
        self.assertEqual(salida.stdout.strip(), 'False', salida.stderr)
