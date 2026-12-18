import json

from django.conf import settings
from django.test import Client, TestCase

from ferremas_app.tests.base import iniciar, token


class SesionTests(TestCase):
    """Inicio de sesión: el rol sale del token firmado y el token nunca llega al navegador."""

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
