import json
from unittest.mock import Mock, patch

from django.test import TestCase

from ferremas_app.tests.base import iniciar


class AuditoriaTests(TestCase):
    """Registro de auditoría y su página (solo ADMIN)."""

    @patch('ferremas_app.views.requests.request')
    def test_la_auditoria_registra_cambios_sin_contrasenas(self, llamada):
        from ferremas_app.models import RegistroAuditoria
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
        from ferremas_app.models import RegistroAuditoria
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
