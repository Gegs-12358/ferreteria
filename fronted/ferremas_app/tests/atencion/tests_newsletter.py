from unittest.mock import Mock, patch

import jwt
import requests
from django.conf import settings
from django.core import mail, signing
from django.test import TestCase, override_settings

from ferremas_app.models import EnvioNewsletter, RegistroAuditoria
from ferremas_app.tests.base import iniciar
from ferremas_app.views import SAL_BAJA

USUARIOS = [
    {'email': 'ana@prueba.cl', 'nombre': 'Ana', 'newsletter': True, 'activo': True},
    {'email': 'juan.perez@ferremas.cl', 'nombre': 'Juan', 'newsletter': True, 'correoPersonal': 'juan@gmail.com'},
    {'email': 'beto@prueba.cl', 'nombre': 'Beto', 'newsletter': False},
    {'email': 'inactivo@prueba.cl', 'nombre': 'X', 'newsletter': True, 'activo': False},
    {'email': 'nulo@prueba.cl', 'newsletter': None},
]
CATALOGO = [
    {'id': 1, 'nombre': 'Taladro', 'precio': 89090, 'precioOferta': 79990, 'oferta': True, 'stock': 3, 'estado': 'activo'},
    {'id': 2, 'nombre': 'Agotado', 'precio': 1000, 'precioOferta': 900, 'oferta': True, 'stock': 0, 'estado': 'activo'},
    {'id': 3, 'nombre': 'Sin oferta', 'precio': 1000, 'oferta': False, 'stock': 9, 'estado': 'activo'},
]
DATOS = {'asunto': 'Ofertas de diciembre', 'mensaje': 'Llegó la temporada de pintura.', 'con_ofertas': 'on'}


def respuesta(estado=200, cuerpo=None):
    return Mock(status_code=estado, json=lambda: cuerpo)


@patch('ferremas_app.views.requests.get', return_value=respuesta(cuerpo=CATALOGO))
@patch('ferremas_app.views.requests.request', return_value=respuesta(cuerpo=USUARIOS))
class NewsletterTests(TestCase):
    """El admin escribe, revisa la vista previa, confirma la cantidad y envía; cada correo va por separado."""

    def setUp(self):
        iniciar(self.client, 'ADMIN')

    def test_solo_el_admin(self, auth, _):
        for rol in ('CLIENTE', 'VENDEDOR', 'CONTADOR'):
            iniciar(self.client, rol)
            self.assertRedirects(self.client.get('/newsletter/'), '/', fetch_redirect_response=False)
        iniciar(self.client, 'ADMIN')
        pagina = self.client.get('/newsletter/')
        self.assertContains(pagina, '<strong>2</strong> suscriptores')
        self.assertContains(pagina, 'Hay 1 producto en oferta')
        self.assertContains(self.client.get('/'), 'href="/newsletter/"')

    def test_vista_previa_antes_de_enviar(self, auth, _):
        pagina = self.client.post('/newsletter/', {**DATOS, 'accion': 'vista_previa'})
        self.assertContains(pagina, 'Hola Nombre del cliente:')
        self.assertContains(pagina, '- Taladro: $89.090 → $79.990')
        self.assertNotContains(pagina, 'Agotado')
        self.assertContains(pagina, 'value="2" required')
        # Enviar sin confirmar la cantidad (o con otra cantidad) no envía nada
        for confirmar in ('', '5'):
            self.assertContains(self.client.post('/newsletter/', {**DATOS, 'accion': 'enviar', 'confirmar': confirmar}),
                                'Confirma la cantidad')
        self.assertEqual(len(mail.outbox), 0)

    @override_settings(SITIO_URL='https://ferremas.ejemplo.cl')
    def test_envia_un_correo_por_suscriptor(self, auth, _):
        resp = self.client.post('/newsletter/', {**DATOS, 'accion': 'enviar', 'confirmar': '2'}, follow=True)
        self.assertContains(resp, 'Newsletter enviado a 2 suscriptores')
        self.assertEqual(sorted(c.to[0] for c in mail.outbox), ['ana@prueba.cl', 'juan@gmail.com'])
        ana = next(c for c in mail.outbox if c.to == ['ana@prueba.cl'])
        self.assertEqual(ana.subject, 'Ofertas de diciembre')
        self.assertIn('Hola Ana:', ana.body)
        self.assertIn('Taladro: $89.090 → $79.990', ana.body)
        self.assertIn('https://ferremas.ejemplo.cl/newsletter/baja/', ana.body)
        self.assertTrue(ana.extra_headers['List-Unsubscribe'].startswith('<https://ferremas.ejemplo.cl/newsletter/baja/'))
        envio = EnvioNewsletter.objects.get()
        self.assertEqual((envio.destinatarios, envio.con_ofertas, envio.enviado_por), (2, True, 'ana@prueba.cl'))
        self.assertIn('2 destinatarios', str(envio))
        self.assertTrue(RegistroAuditoria.objects.filter(accion='NEWSLETTER_ENVIADO').exists())
        self.assertContains(self.client.get('/newsletter/'), 'Ofertas de diciembre')

    def test_sin_ofertas_si_no_se_marca(self, auth, _):
        self.client.post('/newsletter/', {'asunto': 'Hola', 'mensaje': 'Horario de verano', 'accion': 'enviar',
                                          'confirmar': '2'})
        self.assertNotIn('Productos en oferta', mail.outbox[0].body)

    def test_validaciones_y_errores(self, auth, catalogo):
        self.assertContains(self.client.post('/newsletter/', {'asunto': '', 'mensaje': 'x', 'accion': 'vista_previa'}),
                            'Escribe el asunto y el mensaje')
        with patch('ferremas_app.views.get_connection') as conexion:
            conexion.return_value.send_messages.side_effect = OSError('sin servidor')
            self.assertContains(self.client.post('/newsletter/', {**DATOS, 'accion': 'enviar', 'confirmar': '2'}),
                                'No se pudo conectar con el servidor de correo')
        self.assertFalse(EnvioNewsletter.objects.exists())
        auth.return_value = respuesta(cuerpo=[USUARIOS[2]])
        self.assertContains(self.client.post('/newsletter/', {**DATOS, 'accion': 'vista_previa'}), 'Nadie está suscrito')
        for falla in (respuesta(403, {'error': 'x'}), respuesta(cuerpo={'no': 'lista'})):
            auth.return_value = falla
            self.assertContains(self.client.get('/newsletter/'), 'No se pudo obtener la lista de suscriptores')
        auth.side_effect = requests.ConnectionError
        catalogo.side_effect = requests.ConnectionError
        self.assertContains(self.client.get('/newsletter/'), 'No se pudo obtener la lista')
        catalogo.side_effect = None
        catalogo.return_value = respuesta(cuerpo={'no': 'lista'})
        self.assertEqual(self.client.get('/newsletter/').context['ofertas'], [])


@patch('ferremas_app.views.requests.post')
class BajaNewsletterTests(TestCase):
    """El enlace del correo pide confirmar con un botón; solo la tienda puede pedirle la baja a auth."""

    def ruta(self, cuenta='ana@prueba.cl'):
        return f'/newsletter/baja/{signing.dumps(cuenta, salt=SAL_BAJA)}/'

    def test_abrir_el_enlace_no_da_de_baja(self, auth):
        self.assertContains(self.client.get(self.ruta()), 'Sí, darme de baja')
        auth.assert_not_called()

    def test_confirmar_da_de_baja_con_token_de_servicio(self, auth):
        auth.return_value = respuesta()
        self.assertContains(self.client.post(self.ruta()), 'ya no recibirá más correos')
        self.assertEqual(auth.call_args.kwargs['json'], {'email': 'ana@prueba.cl'})
        servicio = jwt.decode(auth.call_args.kwargs['headers']['Authorization'][7:], settings.JWT_SECRET,
                              algorithms=['HS256'])
        self.assertEqual(servicio['rol'], 'SERVICIO')
        self.assertTrue(RegistroAuditoria.objects.filter(accion='NEWSLETTER_BAJA', usuario='ana@prueba.cl').exists())

    def test_enlace_alterado_o_auth_caido(self, auth):
        resp = self.client.get('/newsletter/baja/otra-cosa/')
        self.assertContains(resp, 'no es válido', status_code=400)
        falso = signing.dumps('ana@prueba.cl', salt='otra-sal')
        self.assertEqual(self.client.post(f'/newsletter/baja/{falso}/').status_code, 400)
        auth.side_effect = requests.ConnectionError
        self.assertContains(self.client.post(self.ruta()), 'No se pudo completar la baja')
        auth.side_effect = None
        auth.return_value = respuesta(500)
        self.assertContains(self.client.post(self.ruta()), 'No se pudo completar la baja')
        self.assertFalse(RegistroAuditoria.objects.filter(accion='NEWSLETTER_BAJA').exists())
