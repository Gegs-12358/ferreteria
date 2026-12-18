from unittest.mock import Mock, patch

import jwt
from django.conf import settings
from django.test import TestCase, override_settings

from ferremas_app.tests.base import iniciar


@patch('ferremas_app.views.requests.post')
class RecuperarClaveTests(TestCase):
    """El enlace llega por correo; la tienda nunca dice si un correo tiene cuenta."""

    TOKEN = 'Tk_abc-123'

    def pedir(self, correo='ana@prueba.cl', ip='10.0.0.1'):
        return self.client.post('/recuperar-clave/', {'email': correo}, REMOTE_ADDR=ip, follow=True)

    def test_envia_el_enlace_por_correo_con_token_de_servicio(self, auth):
        from django.core import mail

        from ferremas_app.models import RegistroAuditoria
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

        from ferremas_app.models import RegistroAuditoria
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
        from ferremas_app.models import RegistroAuditoria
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
