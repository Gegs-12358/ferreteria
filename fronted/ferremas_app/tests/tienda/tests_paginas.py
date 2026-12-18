from django.test import TestCase

from ferremas_app.tests.base import iniciar

CATEGORIAS = ('acabados', 'accesorios_varios', 'arena', 'barnices', 'cascos', 'cemento', 'ceramicos', 'destornilladores',
              'equipos_medicion', 'equipos_seguridad', 'fijaciones_adhesivos', 'guantes', 'herramientas_electricas',
              'herramientas_manuales', 'ladrillos', 'lentes_seguridad', 'lijadoras', 'llaves', 'martillos',
              'materiales_basicos', 'materiales_construccion', 'pinturas', 'sierras', 'taladros', 'tornillos_anchajes')


class PaginasPublicasTests(TestCase):
    """Las páginas del catálogo y de la tienda se abren sin iniciar sesión."""

    def test_cada_categoria_del_catalogo_se_muestra(self):
        for categoria in CATEGORIAS:
            with self.subTest(categoria=categoria):
                self.assertContains(self.client.get(f'/{categoria}/'), 'FERREMAS')

    def test_paginas_generales(self):
        for ruta in ('/', '/carrito/', '/compras/', '/en_construccion/', '/base/', '/pago_erroneo/', '/registrate/'):
            with self.subTest(ruta=ruta):
                self.assertEqual(self.client.get(ruta).status_code, 200)
        self.assertRedirects(self.client.get('/pagos/'), '/pedidos/', fetch_redirect_response=False)

    def test_la_busqueda_no_ejecuta_lo_que_se_escribe(self):
        for ruta in ('/resultados/', '/busqueda/'):
            with self.subTest(ruta=ruta):
                self.assertNotContains(self.client.get(ruta, {'q': '<script>x</script>'}), '<script>x</script>')

    def test_paginas_del_personal_exigen_su_rol(self):
        casos = (('/crud/', ('ADMIN', 'BODEGUERO')), ('/usuarios/crud/', ('ADMIN',)),
                 ('/registrar-pedido/', ('BODEGUERO',)))
        for ruta, permitidos in casos:
            for rol in ('CLIENTE', 'VENDEDOR', 'BODEGUERO', 'CONTADOR', 'ADMIN'):
                with self.subTest(ruta=ruta, rol=rol):
                    iniciar(self.client, rol)
                    esperado = 200 if rol in permitidos else 302
                    self.assertEqual(self.client.get(ruta).status_code, esperado)
