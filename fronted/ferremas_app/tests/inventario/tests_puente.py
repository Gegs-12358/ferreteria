import json
from unittest.mock import Mock, patch

from django.conf import settings
from django.test import TestCase

from ferremas_app.tests.base import iniciar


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
        self.assertEqual((metodo, url), ('GET', f'{settings.PRODUCTOS_URL}/productos'))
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
        self.assertEqual((metodo, url), ('PUT', f'{settings.AUTH_URL}/api/auth/usuarios/{uid}'))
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
