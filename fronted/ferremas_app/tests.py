import json
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock, patch

import jwt
from django.conf import settings
from django.test import Client, TestCase, override_settings


def token(rol='CLIENTE', clave=None, **datos):
    ahora = datetime.now(timezone.utc)
    return jwt.encode({'sub': 'ana@prueba.cl', 'nombre': 'Ana', 'rol': rol, 'iat': ahora, 'exp': ahora + timedelta(hours=1),
                       **datos}, clave or settings.JWT_SECRET, algorithm='HS256')


def iniciar(cliente, rol='CLIENTE', firmado=None, estado=200, formulario=None):
    """Entra por el formulario de login, con auth simulado. Devuelve la respuesta de la tienda."""
    firmado = firmado or token(rol)
    with patch('ferremas_app.views.requests.post') as auth:
        auth.return_value = Mock(status_code=estado, json=lambda: {'token': firmado})
        return cliente.post('/iniciar_sesion/', {'email': 'ana@prueba.cl', 'password': 'Secreta.2026', **(formulario or {})})


class FrontedTests(TestCase):
    def enviar(self, ruta, datos, cliente=None):
        return (cliente or self.client).post(ruta, json.dumps(datos), content_type='application/json')

    def entrar(self, rol='CLIENTE'):
        self.assertRedirects(iniciar(self.client, rol), '/', fetch_redirect_response=False)

    def test_nadie_se_declara_admin_desde_el_navegador(self):
        # Clave incorrecta, token firmado por otro o respuesta sin token: no hay sesión
        for firmado, estado in ((token('ADMIN'), 401), (token('ADMIN', 'otra-clave-distinta-de-mas-de-32-caracteres'), 200),
                                ('x', 200)):
            iniciar(self.client, firmado=firmado, estado=estado, formulario={'rol': 'ADMIN'})
            self.assertContains(self.client.get('/iniciar_sesion/'), 'Credenciales')
        self.assertNotIn('usuario_rol', self.client.session)
        self.assertEqual(self.client.get('/usuarios/crud/').status_code, 302)
        self.assertEqual(self.client.get('/sincronizar_sesion/').status_code, 404)  # La ruta vieja ya no existe

    def test_el_rol_sale_del_token(self):
        iniciar(self.client, 'CLIENTE', formulario={'rol': 'ADMIN'})  # Lo que mande el navegador no cuenta
        self.assertEqual(self.client.session['usuario_rol'], 'CLIENTE')
        self.entrar('ADMIN')
        self.assertEqual(self.client.get('/usuarios/crud/').status_code, 200)

    def test_el_token_nunca_llega_al_navegador(self):
        firmado = token('ADMIN')
        resp = iniciar(self.client, firmado=firmado)
        self.assertNotIn(firmado, resp.content.decode())
        pagina = self.client.get('/usuarios/crud/').content.decode()
        self.assertNotIn(firmado, pagina)
        self.assertIn('data-rol="ADMIN"', pagina)  # El menú se arma con el rol de la sesión
        self.assertIn('data-usuario="ana@prueba.cl"', pagina)  # Cada usuario tiene su propio carrito
        self.client.post('/cerrar_sesion/')
        self.assertIn('data-usuario=""', self.client.get('/').content.decode())  # Sin sesión: carrito de invitado
        for archivo in ('auth_roles.js', 'crud.js', 'crud_usuarios.js', 'productos.js', 'carrito.js'):
            codigo = (settings.BASE_DIR / 'ferremas_app' / 'static' / 'js' / archivo).read_text(encoding='utf-8')
            self.assertNotIn('localhost:808', codigo, archivo)
            self.assertNotIn('getItem("token")', codigo, archivo)

    def test_csrf_activo(self):
        estricto = Client(enforce_csrf_checks=True)
        for ruta in ('/iniciar_sesion/', '/cerrar_sesion/', '/stripe_checkout/', '/pedido_transferencia/', '/aprobar_pedido/1/',
                     '/api/productos/', '/api/usuarios/', '/webpay_checkout/'):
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
        iniciar(self.client, rol)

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
        iniciar(self.client, firmado=self.token_admin(cambiar))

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
        iniciar(self.client, firmado=falso)
        self.assertRedirects(self.client.get('/'), '/cambiar-clave/', fetch_redirect_response=False)

    def test_sin_sesion_va_al_login(self):
        self.assertRedirects(self.client.get('/cambiar-clave/'), '/iniciar_sesion/', fetch_redirect_response=False)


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


class PuenteTests(TestCase):
    """El navegador llama a /api/...; la tienda reenvía al servicio con el token de la sesión."""

    def respuesta(self, estado=200, cuerpo=b'[]'):
        return Mock(status_code=estado, content=cuerpo, headers={'Content-Type': 'application/json'})

    @patch('ferremas_app.views.requests.request')
    def test_el_catalogo_es_publico_y_no_lleva_token(self, llamada):
        llamada.return_value = self.respuesta(cuerpo=b'[{"id": 1}]')
        resp = self.client.get('/api/productos/')
        self.assertEqual(resp.json(), [{'id': 1}])
        metodo, url = llamada.call_args.args
        self.assertEqual((metodo, url), ('GET', 'http://localhost:8085/productos'))
        self.assertNotIn('Authorization', llamada.call_args.kwargs['headers'])
        self.client.get('/api/productos/buscar/?query=taladro')
        self.assertTrue(llamada.call_args.args[1].endswith('/productos/buscar'))
        self.assertEqual(llamada.call_args.kwargs['params']['query'], 'taladro')
        self.assertEqual(self.client.get('/api/productos/3/').status_code, 200)

    @patch('ferremas_app.views.requests.request')
    def test_editar_el_inventario_exige_admin_o_bodeguero(self, llamada):
        llamada.return_value = self.respuesta(201, b'{"id": 9}')
        self.assertEqual(self.client.post('/api/productos/', {'nombre': 'x'}).status_code, 401)
        for rol in ('CLIENTE', 'VENDEDOR', 'CONTADOR'):
            iniciar(self.client, rol)
            self.assertEqual(self.client.post('/api/productos/', {'nombre': 'x'}).status_code, 403, rol)
            self.assertEqual(self.client.delete('/api/productos/3/').status_code, 403, rol)
        llamada.assert_not_called()
        for rol in ('ADMIN', 'BODEGUERO'):
            iniciar(self.client, rol)
            self.assertEqual(self.client.post('/api/productos/', {'nombre': 'Taladro'}).status_code, 201, rol)
        cabeceras = llamada.call_args.kwargs['headers']
        self.assertTrue(cabeceras['Authorization'].startswith('Bearer '))  # El token sale de la sesión
        # Sin imagen igual viaja como multipart: el campo va como parte del formulario
        self.assertEqual(llamada.call_args.kwargs['files'], [('nombre', (None, 'Taladro'))])
        self.assertNotIn('data', llamada.call_args.kwargs)

    @patch('ferremas_app.views.requests.request')
    def test_la_imagen_viaja_al_servicio(self, llamada):
        from django.core.files.uploadedfile import SimpleUploadedFile
        llamada.return_value = self.respuesta(201, b'{}')
        iniciar(self.client, 'ADMIN')
        foto = SimpleUploadedFile('taladro.jpg', b'\xff\xd8imagen', content_type='image/jpeg')
        self.client.post('/api/productos/', {'nombre': 'Taladro', 'imagen': foto})
        self.assertIn(('imagen', ('taladro.jpg', b'\xff\xd8imagen', 'image/jpeg')), llamada.call_args.kwargs['files'])
        self.assertIn(('nombre', (None, 'Taladro')), llamada.call_args.kwargs['files'])
        # PATCH con formulario: se reenvía el cuerpo tal cual, con su boundary
        cuerpo = b'--limite\r\nContent-Disposition: form-data; name="stock"\r\n\r\n4\r\n--limite--\r\n'
        self.client.patch('/api/productos/3/', cuerpo, content_type='multipart/form-data; boundary=limite')
        self.assertEqual(llamada.call_args.kwargs['data'], cuerpo)
        self.assertEqual(llamada.call_args.kwargs['headers']['Content-Type'], 'multipart/form-data; boundary=limite')

    @patch('ferremas_app.views.requests.request')
    def test_usuarios_solo_para_el_admin(self, llamada):
        llamada.return_value = self.respuesta(cuerpo=b'[]')
        uid = '6f1c2b8e-1111-4c3a-9d2e-123456789abc'
        self.assertEqual(self.client.get('/api/usuarios/').status_code, 401)
        iniciar(self.client, 'VENDEDOR')
        for metodo, ruta in (('get', '/api/usuarios/'), ('post', '/api/usuarios/'), ('get', f'/api/usuarios/{uid}/'),
                             ('put', f'/api/usuarios/{uid}/'), ('delete', f'/api/usuarios/{uid}/')):
            self.assertEqual(getattr(self.client, metodo)(ruta).status_code, 403, (metodo, ruta))
        llamada.assert_not_called()
        iniciar(self.client, 'ADMIN')
        self.client.put(f'/api/usuarios/{uid}/', json.dumps({'nombre': 'Vero'}), content_type='application/json')
        metodo, url = llamada.call_args.args
        self.assertEqual((metodo, url), ('PUT', f'http://localhost:8084/api/auth/usuarios/{uid}'))
        self.assertEqual(json.loads(llamada.call_args.kwargs['data']), {'nombre': 'Vero'})
        self.assertEqual(self.client.get('/api/usuarios/no-es-uuid/').status_code, 404)
        self.assertEqual(self.client.patch(f'/api/usuarios/{uid}/').status_code, 405)

    @patch('ferremas_app.views.requests.request')
    def test_si_el_servicio_cae_o_el_token_vence(self, llamada):
        import requests as r
        llamada.side_effect = r.ConnectionError()
        self.assertEqual(self.client.get('/api/productos/').status_code, 502)
        llamada.side_effect = None
        llamada.return_value = self.respuesta(401, b'{"error": "Token vencido"}')
        iniciar(self.client, 'ADMIN')
        self.assertEqual(self.client.get('/api/usuarios/').status_code, 401)
        self.assertNotIn('jwt', self.client.session)  # Hay que volver a entrar


class SeguridadTests(TestCase):
    """Límite de intentos, auditoría, cabeceras y páginas de error."""

    def intentar(self, correo='ana@prueba.cl', estado=401, ip='10.0.0.1', **extra):
        with patch('ferremas_app.views.requests.post') as auth:
            auth.return_value = Mock(status_code=estado, json=lambda: {'token': token('CLIENTE')})
            resp = self.client.post('/iniciar_sesion/', {'email': correo, 'password': 'mala'}, REMOTE_ADDR=ip,
                                    follow=True, **extra)
            return resp, auth

    def test_cinco_fallos_bloquean_el_login_quince_minutos(self):
        from .models import RegistroAuditoria
        for _ in range(5):
            self.assertContains(self.intentar()[0], 'Credenciales inválidas')
        resp, auth = self.intentar(estado=200)  # Ni con la clave correcta
        self.assertContains(resp, 'Espera 15 minutos')
        auth.assert_not_called()  # Ni siquiera se le pregunta a auth
        self.assertEqual(RegistroAuditoria.objects.filter(accion='LOGIN_FALLIDO').count(), 5)
        self.assertTrue(RegistroAuditoria.objects.filter(accion='LOGIN_BLOQUEADO', usuario='ana@prueba.cl').exists())

    def test_el_bloqueo_es_por_ip_y_por_cuenta(self):
        for i in range(5):
            self.intentar(correo=f'otro{i}@prueba.cl', ip='10.0.0.2')  # Muchas cuentas desde una IP
        self.assertContains(self.intentar(correo='nueva@prueba.cl', ip='10.0.0.2')[0], 'Espera 15 minutos')
        for i in range(5):
            self.intentar(correo='victima@prueba.cl', ip=f'10.0.1.{i}')  # Una cuenta desde muchas IP
        self.assertContains(self.intentar(correo='VICTIMA@prueba.cl ', ip='10.0.2.9')[0], 'Espera 15 minutos')
        self.assertContains(self.intentar(correo='libre@prueba.cl', ip='10.0.3.1')[0], 'Credenciales')  # Otros siguen

    def test_recargar_despues_de_un_error_no_reenvia_la_clave(self):
        resp, _ = self.intentar()
        self.assertEqual(resp.redirect_chain, [('/iniciar_sesion/', 302)])  # Queda en un GET
        self.assertContains(resp, 'value="ana@prueba.cl"')  # El correo se mantiene, la clave no
        self.assertNotContains(resp, 'mala')
        self.assertNotContains(self.client.get('/iniciar_sesion/'), 'Credenciales')  # El aviso se muestra una vez

    def test_entrar_bien_no_cuenta_como_intento(self):
        for _ in range(8):
            resp, _ = self.intentar(estado=200)
            self.assertRedirects(resp, '/', fetch_redirect_response=False)
            self.client.post('/cerrar_sesion/')

    @override_settings(IP_DESDE_PROXY=True)
    def test_detras_de_un_proxy_se_usa_la_ip_real(self):
        from .models import RegistroAuditoria
        self.intentar(ip='172.17.0.1', HTTP_X_FORWARDED_FOR='1.2.3.4, 200.1.1.1')
        self.assertEqual(RegistroAuditoria.objects.get().ip, '200.1.1.1')  # La que agregó nuestro proxy

    def test_sin_proxy_no_se_cree_en_x_forwarded_for(self):
        from .models import RegistroAuditoria
        self.intentar(ip='10.9.9.9', HTTP_X_FORWARDED_FOR='1.2.3.4')
        self.assertEqual(RegistroAuditoria.objects.get().ip, '10.9.9.9')

    @patch('ferremas_app.views.requests.request')
    def test_cambiar_clave_tambien_tiene_limite(self, llamada):
        iniciar(self.client, firmado=token('ADMIN', cambiar_clave=True))
        llamada.return_value = Mock(status_code=400, json=lambda: {'error': 'La contraseña actual no es correcta'})
        for _ in range(5):
            self.client.post('/cambiar-clave/', {'actual': 'x', 'nueva': 'Nueva.Clave.2026', 'confirmar': 'Nueva.Clave.2026'})
        self.assertContains(self.client.post('/cambiar-clave/', {'actual': 'x', 'nueva': 'Nueva.Clave.2026',
                                                                 'confirmar': 'Nueva.Clave.2026'}), 'Demasiados intentos')
        self.assertEqual(llamada.call_count, 5)

    def test_contacto_limita_el_spam(self):
        from .models import MensajeContacto
        datos = {'nombre': 'Ana', 'email': 'ana@prueba.cl', 'asunto': 'x', 'mensaje': 'hola'}
        for _ in range(7):
            self.client.post('/contacto/', datos)
        self.assertEqual(MensajeContacto.objects.count(), 5)

    @patch('ferremas_app.views.requests.request')
    def test_la_auditoria_registra_cambios_sin_contrasenas(self, llamada):
        from .models import RegistroAuditoria
        iniciar(self.client, 'ADMIN')
        uid = '6f1c2b8e-1111-4c3a-9d2e-123456789abc'
        llamada.return_value = Mock(status_code=201, content=b'{}', headers={'Content-Type': 'application/json'})
        self.client.post('/api/usuarios/', json.dumps({'email': 'vero@ferremas.cl', 'password': 'Secreta.Temporal.1',
                                                       'rol': 'VENDEDOR'}), content_type='application/json')
        llamada.return_value = Mock(status_code=200, content=b'{}', headers={'Content-Type': 'application/json'})
        self.client.put(f'/api/usuarios/{uid}/', json.dumps({'email': 'vero@ferremas.cl', 'rol': 'BODEGUERO',
                                                             'password': 'Otra.Secreta.2'}), content_type='application/json')
        self.client.delete('/api/productos/3/')
        llamada.return_value = Mock(status_code=403, content=b'{}', headers={'Content-Type': 'application/json'})
        self.client.delete(f'/api/usuarios/{uid}/')  # Rechazado por auth: no se registra
        acciones = list(RegistroAuditoria.objects.order_by('fecha', 'id').values_list('accion', 'detalle'))
        self.assertEqual([a for a, _ in acciones], ['LOGIN_OK', 'USUARIO_CREADO', 'USUARIO_EDITADO', 'PRODUCTO_ELIMINADO'])
        self.assertIn('vero@ferremas.cl como VENDEDOR', acciones[1][1])
        self.assertIn('contraseña temporal nueva', acciones[2][1])
        todo = json.dumps(acciones)
        self.assertNotIn('Secreta', todo)

    def test_solo_el_admin_ve_la_auditoria(self):
        from .models import RegistroAuditoria
        RegistroAuditoria.objects.create(accion='LOGIN_FALLIDO', usuario='<b>malo</b>@x.cl', detalle='x', ip='1.1.1.1')
        for rol in (None, 'CLIENTE', 'VENDEDOR', 'BODEGUERO', 'CONTADOR'):
            if rol:
                iniciar(self.client, rol)
            self.assertRedirects(self.client.get('/auditoria/'), '/', fetch_redirect_response=False)
        iniciar(self.client, 'ADMIN')
        pagina = self.client.get('/auditoria/')
        self.assertContains(pagina, 'Inicio de sesión fallido')
        self.assertNotContains(pagina, '<b>malo</b>')
        self.assertContains(self.client.get('/auditoria/?accion=LOGIN_FALLIDO&q=1.1.1'), '1.1.1.1')
        self.assertNotContains(self.client.get('/auditoria/?accion=LOGOUT'), '1.1.1.1')
        self.assertEqual(self.client.get('/auditoria/?accion=INVENTADA&pagina=999').status_code, 200)

    def test_cabeceras_y_cookies_seguras(self):
        resp = self.client.get('/')
        self.assertEqual(resp['X-Frame-Options'], 'DENY')
        self.assertEqual(resp['X-Content-Type-Options'], 'nosniff')
        self.assertEqual(resp['Referrer-Policy'], 'same-origin')
        ahora = datetime.now(timezone.utc)
        dia = jwt.encode({'sub': 'ana@prueba.cl', 'rol': 'CLIENTE', 'iat': ahora, 'exp': ahora + timedelta(hours=24)},
                         settings.JWT_SECRET, algorithm='HS256')
        iniciar(self.client, firmado=dia)  # Token de 24 h, como los de auth
        cookie = self.client.cookies['sessionid']
        self.assertTrue(cookie['httponly'])
        self.assertEqual(cookie['samesite'], 'Lax')
        self.assertEqual(int(cookie['max-age']), 8 * 3600)  # La sesión no dura más de 8 horas
        iniciar(self.client)  # Token de 1 hora: la sesión vence con él
        self.assertEqual(int(self.client.cookies['sessionid']['max-age']), 3600)

    def test_paginas_de_error_propias(self):
        resp = self.client.get('/no-existe/')
        self.assertContains(resp, 'No encontramos esa página', status_code=404)
        self.assertContains(resp, 'Volver a la tienda', status_code=404)
        csrf = Client(enforce_csrf_checks=True).post('/contacto/', {'nombre': 'x'})
        self.assertContains(csrf, 'La página expiró', status_code=403)
        from django.template.loader import render_to_string
        for codigo in ('400', '403', '500'):
            self.assertIn(codigo, render_to_string(f'{codigo}.html'))  # Sin request: también sirven ante un error 500

    def test_https_se_enciende_desde_el_entorno(self):
        import os
        import subprocess
        import sys
        codigo = ('import os,django;os.environ["DJANGO_SETTINGS_MODULE"]="ferremas_project.settings";django.setup();'
                  'from django.conf import settings as s;'
                  'print(s.SECURE_SSL_REDIRECT, s.SESSION_COOKIE_SECURE, s.CSRF_COOKIE_SECURE, s.SECURE_HSTS_SECONDS,'
                  ' getattr(s, "SECURE_PROXY_SSL_HEADER", None), s.CSRF_TRUSTED_ORIGINS)')
        entorno = {**os.environ, 'SECURE_SSL_REDIRECT': 'True', 'SESSION_COOKIE_SECURE': 'True', 'CSRF_COOKIE_SECURE': 'True',
                   'SECURE_HSTS_SECONDS': '31536000', 'USAR_PROXY_HTTPS': 'True',
                   'CSRF_TRUSTED_ORIGINS': 'https://ferremas.ejemplo.cl'}
        salida = subprocess.run([sys.executable, '-c', codigo], capture_output=True, text=True, env=entorno)
        self.assertEqual(salida.stdout.strip(),
                         "True True True 31536000 ('HTTP_X_FORWARDED_PROTO', 'https') ['https://ferremas.ejemplo.cl']",
                         salida.stderr)


@patch('ferremas_app.views.requests.post')
class RecuperarClaveTests(TestCase):
    """El enlace llega por correo; la tienda nunca dice si un correo tiene cuenta."""

    TOKEN = 'Tk_abc-123'

    def pedir(self, correo='ana@prueba.cl', ip='10.0.0.1'):
        return self.client.post('/recuperar-clave/', {'email': correo}, REMOTE_ADDR=ip, follow=True)

    def test_envia_el_enlace_por_correo_con_token_de_servicio(self, auth):
        from django.core import mail

        from .models import RegistroAuditoria
        auth.return_value = Mock(status_code=200, json=lambda: {
            'token': self.TOKEN, 'email': 'ana@prueba.cl', 'nombre': 'Ana', 'minutos': 30})
        resp = self.pedir('ANA@prueba.cl ')
        self.assertContains(resp, 'Si el correo corresponde a una cuenta')
        self.assertNotContains(resp, self.TOKEN)  # El token solo va en el correo
        llamada = auth.call_args
        self.assertTrue(llamada.args[0].endswith('/api/auth/recuperar'))
        self.assertEqual(llamada.kwargs['json'], {'email': 'ANA@prueba.cl'})
        servicio = jwt.decode(llamada.kwargs['headers']['Authorization'][7:], settings.JWT_SECRET, algorithms=['HS256'])
        self.assertEqual(servicio['rol'], 'SERVICIO')
        self.assertEqual(len(mail.outbox), 1)
        correo = mail.outbox[0]
        self.assertEqual(correo.to, ['ana@prueba.cl'])
        self.assertIn(f'http://testserver/restablecer/{self.TOKEN}/', correo.body)
        self.assertIn('30 minutos', correo.body)
        registro = RegistroAuditoria.objects.get()
        self.assertEqual((registro.accion, registro.usuario), ('CLAVE_RECUPERACION', 'ana@prueba.cl'))
        self.assertNotIn(self.TOKEN, registro.detalle)

    @override_settings(SITIO_URL='https://ferremas.ejemplo.cl')
    def test_el_enlace_usa_la_direccion_publica_si_esta_configurada(self, auth):
        from django.core import mail
        auth.return_value = Mock(status_code=200, json=lambda: {'token': self.TOKEN, 'email': 'ana@prueba.cl'})
        self.pedir()
        self.assertIn(f'https://ferremas.ejemplo.cl/restablecer/{self.TOKEN}/', mail.outbox[0].body)

    def test_el_personal_recibe_el_enlace_en_su_correo_personal(self, auth):
        from django.core import mail

        from .models import RegistroAuditoria
        auth.return_value = Mock(status_code=200, json=lambda: {
            'token': self.TOKEN, 'email': 'juan.perez@ferremas.cl', 'enviar_a': 'juan@gmail.com'})
        self.pedir('juan.perez')
        self.assertEqual(mail.outbox[0].to, ['juan@gmail.com'])
        self.assertEqual(RegistroAuditoria.objects.get().usuario, 'juan.perez@ferremas.cl')

    def test_un_correo_sin_cuenta_recibe_la_misma_respuesta(self, auth):
        from django.core import mail
        auth.return_value = Mock(status_code=404, json=lambda: {'error': 'No hay una cuenta con ese correo'})
        resp = self.pedir('nadie@prueba.cl')
        self.assertContains(resp, 'Si el correo corresponde a una cuenta')
        self.assertNotContains(resp, 'No hay una cuenta')
        self.assertEqual(len(mail.outbox), 0)

    def test_limita_los_pedidos_de_enlace(self, auth):
        auth.return_value = Mock(status_code=404, json=lambda: {})
        for _ in range(5):
            self.pedir()
        resp = self.pedir()
        self.assertContains(resp, 'Ya pediste varios enlaces')
        self.assertEqual(auth.call_count, 5)
        self.assertEqual(self.pedir('otra@prueba.cl', ip='10.0.0.9').status_code, 200)

    def test_si_falla_el_correo_lo_avisa(self, auth):
        auth.return_value = Mock(status_code=200, json=lambda: {'token': self.TOKEN, 'email': 'ana@prueba.cl'})
        with patch('ferremas_app.views.send_mail', side_effect=OSError('sin conexión')):
            self.assertContains(self.pedir(), 'No se pudo enviar el correo')

    def test_el_login_ofrece_recuperar_la_clave(self, auth):
        self.assertContains(self.client.get('/iniciar_sesion/'), 'href="/recuperar-clave/"')

    def test_restablecer_con_el_enlace(self, auth):
        from .models import RegistroAuditoria
        ruta = f'/restablecer/{self.TOKEN}/'
        self.assertContains(self.client.post(ruta, {'nueva': 'Nueva.Clave.2026', 'confirmar': 'Otra.2026'}),
                            'no coinciden')
        auth.assert_not_called()

        auth.return_value = Mock(status_code=400, json=lambda: {'error': 'El enlace no es válido o ya venció. Pide uno nuevo.'})
        resp = self.client.post(ruta, {'nueva': 'Nueva.Clave.2026', 'confirmar': 'Nueva.Clave.2026'})
        self.assertContains(resp, 'ya venció')
        self.assertContains(resp, 'Pedir otro enlace')

        iniciar(self.client)  # Si había otra sesión abierta en este navegador, se cierra
        auth.return_value = Mock(status_code=200, json=lambda: {'mensaje': 'ok', 'email': 'ana@prueba.cl'})
        resp = self.client.post(ruta, {'nueva': 'Nueva.Clave.2026', 'confirmar': 'Nueva.Clave.2026'}, follow=True)
        self.assertRedirects(resp, '/iniciar_sesion/')
        self.assertContains(resp, 'tu contraseña cambió')
        self.assertEqual(auth.call_args.kwargs['json'], {'token': self.TOKEN, 'nueva': 'Nueva.Clave.2026'})
        self.assertNotIn('jwt', self.client.session)
        self.assertTrue(RegistroAuditoria.objects.filter(accion='CLAVE_RESTABLECIDA', usuario='ana@prueba.cl').exists())

    def test_restablecer_tiene_limite(self, auth):
        auth.return_value = Mock(status_code=400, json=lambda: {'error': 'El enlace no es válido o ya venció.'})
        for i in range(10):
            self.client.post(f'/restablecer/adivinado{i}/', {'nueva': 'Nueva.Clave.2026', 'confirmar': 'Nueva.Clave.2026'})
        self.assertContains(self.client.post('/restablecer/otro/', {'nueva': 'Nueva.Clave.2026',
                                                                    'confirmar': 'Nueva.Clave.2026'}), 'Demasiados intentos')
        self.assertEqual(auth.call_count, 10)
