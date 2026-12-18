from unittest.mock import Mock, patch

import requests
from django.test import TestCase

from ferremas_app.models import RegistroAuditoria

DATOS = {'nombre': 'Ana', 'apellido': 'Soto', 'email': 'ana@prueba.cl', 'password': 'Secreta.2026',
         'telefono': '+56911112222', 'fecha_nacimiento': '2000-01-31', 'direccion': 'Calle 1',
         'tipo_cliente': 'particular', 'newsletter': 'on'}


@patch('ferremas_app.views.requests.post')
class RegistroTests(TestCase):
    """Registro de clientes: la tienda reenvía a auth y nunca asigna un rol."""

    def test_registro_exitoso_queda_en_la_auditoria(self, auth):
        auth.return_value = Mock(status_code=200, json=lambda: {'usuario': 'ana@prueba.cl'})
        self.assertContains(self.client.post('/registrate/', {**DATOS, 'rol': 'ADMIN'}), 'Registro exitoso')
        enviado = auth.call_args.kwargs['json']
        self.assertNotIn('rol', enviado)
        self.assertTrue(enviado['newsletter'])
        self.assertEqual(enviado['fechaNacimiento'], '2000-01-31')
        self.assertTrue(RegistroAuditoria.objects.filter(accion='CLIENTE_REGISTRADO', usuario='ana@prueba.cl').exists())

    def test_muestra_el_error_de_auth(self, auth):
        auth.return_value = Mock(status_code=409, json=lambda: {'error': 'Ya existe una cuenta con ese correo'})
        self.assertContains(self.client.post('/registrate/', DATOS), 'Ya existe una cuenta con ese correo')
        auth.return_value = Mock(status_code=500, json=Mock(side_effect=ValueError))
        self.assertContains(self.client.post('/registrate/', DATOS), 'Error en el registro')
        self.assertFalse(RegistroAuditoria.objects.exists())

    def test_si_auth_no_responde_lo_avisa(self, auth):
        auth.side_effect = requests.ConnectionError
        self.assertContains(self.client.post('/registrate/', DATOS), 'No se pudo conectar')

    def test_limita_los_registros_por_conexion(self, auth):
        auth.return_value = Mock(status_code=409, json=lambda: {'error': 'Ya existe'})
        for _ in range(10):
            self.client.post('/registrate/', DATOS)
        resp = self.client.post('/registrate/', DATOS)
        self.assertContains(resp, 'Demasiados registros', status_code=429)
        self.assertEqual(auth.call_count, 10)
