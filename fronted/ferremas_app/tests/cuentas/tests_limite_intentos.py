from unittest.mock import Mock, patch

from django.test import TestCase, override_settings

from ferremas_app.tests.base import iniciar, token


class LimiteDeIntentosTests(TestCase):
    """Bloqueo del login tras 5 fallos (por cuenta y por IP) y límites de cambio de clave y contacto."""

    def intentar(self, correo='ana@prueba.cl', estado=401, ip='10.0.0.1', **extra):
        with patch('ferremas_app.views.requests.post') as auth:
            auth.return_value = Mock(status_code=estado, json=lambda: {'token': token('CLIENTE')})
            resp = self.client.post('/iniciar_sesion/', {'email': correo, 'password': 'mala'}, REMOTE_ADDR=ip,
                                    follow=True, **extra)
            return resp, auth

    def test_cinco_fallos_bloquean_el_login_quince_minutos(self):
        from ferremas_app.models import RegistroAuditoria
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
        from ferremas_app.models import RegistroAuditoria
        self.intentar(ip='172.17.0.1', HTTP_X_FORWARDED_FOR='1.2.3.4, 200.1.1.1')
        self.assertEqual(RegistroAuditoria.objects.get().ip, '200.1.1.1')  # La que agregó nuestro proxy

    def test_sin_proxy_no_se_cree_en_x_forwarded_for(self):
        from ferremas_app.models import RegistroAuditoria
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
        from ferremas_app.models import MensajeContacto
        datos = {'nombre': 'Ana', 'email': 'ana@prueba.cl', 'asunto': 'x', 'mensaje': 'hola'}
        for _ in range(7):
            self.client.post('/contacto/', datos)
        self.assertEqual(MensajeContacto.objects.count(), 5)
