from datetime import datetime, timedelta, timezone

import jwt
from django.conf import settings
from django.test import Client, TestCase

from ferremas_app.tests.base import iniciar


class ConfiguracionTests(TestCase):
    """Cabeceras y cookies seguras, HTTPS desde el .env, DEBUG apagado y páginas de error propias."""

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


class DebugTests(TestCase):
    def test_debug_apagado_por_defecto(self):
        import subprocess
        import sys
        salida = subprocess.run([sys.executable, '-c', 'import os,django;os.environ.pop("DJANGO_DEBUG",None);'
                                 'os.environ["DJANGO_SETTINGS_MODULE"]="ferremas_project.settings";django.setup();'
                                 'from django.conf import settings;print(settings.DEBUG)'],
                                capture_output=True, text=True, env={**__import__('os').environ, 'DJANGO_DEBUG': ''})
        self.assertEqual(salida.stdout.strip(), 'False', salida.stderr)
