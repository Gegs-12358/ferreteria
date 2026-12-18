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


class ContactoYBodegaTests(TestCase):
    def entrar(self, rol):
        self.client.post('/sincronizar_sesion/', json.dumps({'token': token(rol)}), content_type='application/json')

    def test_cualquiera_deja_un_mensaje_y_lo_ve_un_vendedor(self):
        from .models import MensajeContacto
        self.assertEqual(self.client.get('/contacto/').status_code, 200)
        resp = self.client.post('/contacto/', {'nombre': 'Ana', 'email': 'ana@prueba.cl', 'asunto': 'Taladro',
                                               'mensaje': '<script>alert(1)</script> ¿tienen stock?'}, follow=True)
        self.assertContains(resp, 'Recibimos tu mensaje')
        self.assertEqual(MensajeContacto.objects.count(), 1)
        self.entrar('VENDEDOR')
        pagina = self.client.get('/mensajes/')
        self.assertContains(pagina, 'tienen stock?')
        self.assertNotContains(pagina, '<script>alert(1)')  # Se muestra como texto, no se ejecuta

    def test_el_formulario_valida_los_datos(self):
        from .models import MensajeContacto
        for datos in ({'nombre': '', 'email': 'ana@prueba.cl', 'asunto': 'x', 'mensaje': 'x'},
                      {'nombre': 'Ana', 'email': 'no-es-correo', 'asunto': 'x', 'mensaje': 'x'},
                      {'nombre': 'Ana', 'email': 'ana@prueba.cl', 'asunto': 'x', 'mensaje': 'x' * 2001}):
            self.assertEqual(self.client.post('/contacto/', datos).status_code, 200)
        self.assertFalse(MensajeContacto.objects.exists())

    def test_solo_vendedor_y_admin_ven_y_responden_mensajes(self):
        from .models import MensajeContacto
        m = MensajeContacto.objects.create(nombre='Ana', email='ana@prueba.cl', asunto='x', mensaje='x')
        for rol in (None, 'CLIENTE', 'BODEGUERO', 'CONTADOR'):
            if rol:
                self.entrar(rol)
            self.assertRedirects(self.client.get('/mensajes/'), '/', fetch_redirect_response=False)
            self.client.post(f'/mensajes/{m.id}/respondido/')
        m.refresh_from_db()
        self.assertFalse(m.respondido)
        self.entrar('VENDEDOR')
        self.assertEqual(self.client.get(f'/mensajes/{m.id}/respondido/').status_code, 405)  # Solo POST
        self.client.post(f'/mensajes/{m.id}/respondido/')
        m.refresh_from_db()
        self.assertTrue(m.respondido)
        self.assertEqual(m.respondido_por, 'ana@prueba.cl')

    @patch('ferremas_app.views.requests.get')
    def test_vendedor_ve_el_stock_en_bodega(self, get):
        get.return_value = Mock(status_code=200, json=lambda: [
            {'id': 1, 'nombre': 'Taladro Bosch', 'marca': 'Bosch', 'modelo': 'GSB', 'precio': 89990, 'stock': 12,
             'imagen': 'AAAA'},
            {'id': 2, 'nombre': 'Martillo <b>x</b>', 'marca': 'Stanley', 'precio': 9990, 'stock': 0}])
        self.entrar('CLIENTE')
        self.assertRedirects(self.client.get('/bodega/'), '/', fetch_redirect_response=False)
        for rol in ('VENDEDOR', 'BODEGUERO', 'ADMIN'):
            self.entrar(rol)
            pagina = self.client.get('/bodega/')
            self.assertContains(pagina, 'Taladro Bosch')
        self.assertNotContains(pagina, '<b>x</b>')
        self.assertNotContains(pagina, 'AAAA')  # La imagen no viaja a la tabla
        self.assertContains(self.client.get('/bodega/?q=bosch'), 'Taladro Bosch')
        self.assertNotContains(self.client.get('/bodega/?q=bosch'), 'Stanley')
        self.assertTrue(get.call_args.args[0].endswith('/productos'))

    @patch('ferremas_app.views.requests.get')
    def test_si_productos_no_responde_se_avisa(self, get):
        import requests as r
        get.side_effect = r.ConnectionError()
        self.entrar('VENDEDOR')
        self.assertContains(self.client.get('/bodega/'), 'No se pudo consultar el catálogo')

    def test_el_menu_muestra_las_opciones_segun_el_rol(self):
        self.entrar('VENDEDOR')
        pagina = self.client.get('/contacto/')
        self.assertContains(pagina, 'Productos en bodega')
        self.assertContains(pagina, 'Mensajes de clientes')
        self.entrar('CLIENTE')
        pagina = self.client.get('/contacto/')
        self.assertNotContains(pagina, 'Productos en bodega')
        self.assertNotContains(pagina, 'Mensajes de clientes')
        self.assertNotContains(pagina, 'FERRAMAS')


class CambioDeClaveTests(TestCase):
    def token_admin(self, cambiar):
        ahora = datetime.now(timezone.utc)
        return jwt.encode({'sub': 'juan.perez@ferremas.cl', 'nombre': 'Juan', 'rol': 'ADMIN', 'cambiar_clave': cambiar,
                           'iat': ahora, 'exp': ahora + timedelta(hours=1)}, settings.JWT_SECRET, algorithm='HS256')

    def entrar(self, cambiar):
        self.client.post('/sincronizar_sesion/', json.dumps({'token': self.token_admin(cambiar)}),
                         content_type='application/json')

    def test_con_la_clave_inicial_solo_puede_cambiarla(self):
        self.entrar(True)
        for ruta in ('/', '/usuarios/crud/', '/bodega/', '/carrito/'):
            self.assertRedirects(self.client.get(ruta), '/cambiar-clave/', fetch_redirect_response=False)
        self.assertContains(self.client.get('/cambiar-clave/'), 'contraseña inicial')
        self.assertEqual(self.client.get('/static/js/moneda.js').status_code in (200, 404), True)  # Los estáticos no se bloquean

    @patch('ferremas_app.views.requests.request')
    def test_al_cambiarla_queda_libre(self, llamada):
        self.entrar(True)
        resp = self.client.post('/cambiar-clave/', {'actual': '123456785', 'nueva': 'Nueva.Clave.2026', 'confirmar': 'otra'})
        self.assertContains(resp, 'no coinciden')
        llamada.assert_not_called()

        llamada.return_value = Mock(status_code=400, json=lambda: {'error': 'La contraseña nueva no puede ser la anterior ni un RUT'})
        resp = self.client.post('/cambiar-clave/', {'actual': '123456785', 'nueva': '12.345.678-5', 'confirmar': '12.345.678-5'})
        self.assertContains(resp, 'ni un RUT')
        self.assertTrue(self.client.session['cambiar_clave'])

        llamada.return_value = Mock(status_code=200, json=lambda: {'token': self.token_admin(False)})
        resp = self.client.post('/cambiar-clave/', {'actual': '123456785', 'nueva': 'Nueva.Clave.2026', 'confirmar': 'Nueva.Clave.2026'})
        self.assertRedirects(resp, '/', fetch_redirect_response=False)
        self.assertFalse(self.client.session['cambiar_clave'])
        self.assertEqual(self.client.get('/usuarios/crud/').status_code, 200)
        self.assertTrue(llamada.call_args.args[1].endswith('/api/auth/cambiar-clave'))

    def test_un_token_falso_no_quita_el_bloqueo(self):
        self.entrar(True)
        falso = jwt.encode({'sub': 'juan.perez@ferremas.cl', 'rol': 'ADMIN', 'cambiar_clave': False,
                            'exp': datetime.now(timezone.utc) + timedelta(hours=1)},
                           'otra-clave-distinta-de-mas-de-32-caracteres', algorithm='HS256')
        self.client.post('/sincronizar_sesion/', json.dumps({'token': falso}), content_type='application/json')
        self.assertRedirects(self.client.get('/'), '/cambiar-clave/', fetch_redirect_response=False)

    def test_sin_sesion_va_al_login(self):
        self.assertRedirects(self.client.get('/cambiar-clave/'), '/iniciar_sesion/', fetch_redirect_response=False)


class WebpayTiendaTests(TestCase):
    def entrar(self):
        self.client.post('/sincronizar_sesion/', json.dumps({'token': token('CLIENTE')}), content_type='application/json')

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
        from django.test import Client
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
        from django.test import Client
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
