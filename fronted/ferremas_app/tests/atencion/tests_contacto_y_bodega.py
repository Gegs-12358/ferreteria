from unittest.mock import Mock, patch

from django.test import TestCase

from ferremas_app.tests.base import iniciar


class ContactoYBodegaTests(TestCase):
    def entrar(self, rol):
        iniciar(self.client, rol)

    def test_cualquiera_deja_un_mensaje_y_lo_ve_un_vendedor(self):
        from ferremas_app.models import MensajeContacto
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
        from ferremas_app.models import MensajeContacto
        for datos in ({'nombre': '', 'email': 'ana@prueba.cl', 'asunto': 'x', 'mensaje': 'x'},
                      {'nombre': 'Ana', 'email': 'no-es-correo', 'asunto': 'x', 'mensaje': 'x'},
                      {'nombre': 'Ana', 'email': 'ana@prueba.cl', 'asunto': 'x', 'mensaje': 'x' * 2001}):
            self.assertEqual(self.client.post('/contacto/', datos).status_code, 200)
        self.assertFalse(MensajeContacto.objects.exists())

    def test_solo_vendedor_y_admin_ven_y_responden_mensajes(self):
        from ferremas_app.models import MensajeContacto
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
