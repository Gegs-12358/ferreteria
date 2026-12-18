from datetime import datetime, timedelta, timezone
from unittest.mock import Mock, patch

import jwt
from django.conf import settings
from django.test import TestCase

from ferremas_app.tests.base import iniciar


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
