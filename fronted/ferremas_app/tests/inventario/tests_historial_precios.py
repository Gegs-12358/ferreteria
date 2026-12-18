from datetime import datetime, timezone
from unittest.mock import Mock, patch

import requests
from django.conf import settings
from django.test import TestCase

from ferremas_app.tests.base import iniciar
from ferremas_app.views import leer_fecha_java

CAMBIOS = [
    {'id': 3, 'productoId': 7, 'precioAnterior': 84990.0, 'precioNuevo': 84990.0, 'precioOfertaAnterior': None,
     'precioOfertaNuevo': 79990.0, 'usuario': 'bodega@ferremas.cl', 'fecha': '2026-12-18T15:00:00.000+00:00'},
    {'id': 2, 'productoId': 7, 'precioAnterior': 89090.0, 'precioNuevo': 84990.0, 'precioOfertaAnterior': None,
     'precioOfertaNuevo': None, 'usuario': '<b>bodega</b>@ferremas.cl', 'fecha': 1797584400000},
    {'id': 1, 'productoId': 7, 'precioAnterior': None, 'precioNuevo': 89090.0, 'precioOfertaAnterior': None,
     'precioOfertaNuevo': None, 'usuario': 'admin@ferremas.cl', 'fecha': 'no-es-fecha'},
]
FICHA = {'id': 7, 'nombre': 'Taladro percutor', 'marca': 'Bosch', 'precio': 84990.0, 'precioOferta': 79990.0}


def respuesta(estado=200, cuerpo=None):
    return Mock(status_code=estado, json=lambda: cuerpo)


@patch('ferremas_app.views.requests.get', return_value=respuesta(cuerpo=FICHA))
@patch('ferremas_app.views.requests.request', return_value=respuesta(cuerpo=CAMBIOS))
class HistorialPreciosTests(TestCase):
    """El personal ve cada cambio de precio de un producto, con quién y cuándo."""

    def test_solo_el_personal(self, historial, _):
        iniciar(self.client, 'CLIENTE')
        self.assertRedirects(self.client.get('/inventario/7/precios/'), '/', fetch_redirect_response=False)
        historial.assert_not_called()
        for rol in ('ADMIN', 'BODEGUERO', 'VENDEDOR', 'CONTADOR'):
            iniciar(self.client, rol)
            self.assertEqual(self.client.get('/inventario/7/precios/').status_code, 200, rol)

    def test_muestra_cada_cambio(self, historial, _):
        iniciar(self.client, 'ADMIN')
        pagina = self.client.get('/inventario/7/precios/')
        metodo, url = historial.call_args.args
        self.assertEqual((metodo, url), ('GET', f'{settings.PRODUCTOS_URL}/productos/7/historial-precios'))
        self.assertTrue(historial.call_args.kwargs.get('headers', {}).get('Authorization', '').startswith('Bearer '))
        for texto in ('Taladro percutor', 'Bosch', '$84.990', '$89.090', 'Precio inicial', '-4.6 %',
                      'sin oferta → $79.990', '18-12-2026 12:00', '&lt;b&gt;bodega&lt;/b&gt;'):
            self.assertContains(pagina, texto)
        self.assertNotContains(pagina, '<b>bodega</b>')

    def test_producto_eliminado_o_sin_cambios(self, historial, ficha):
        iniciar(self.client, 'BODEGUERO')
        ficha.return_value = respuesta(404)
        self.assertContains(self.client.get('/inventario/7/precios/'), 'ya no está en el catálogo')
        historial.return_value = respuesta(cuerpo=[])
        self.assertContains(self.client.get('/inventario/7/precios/'), 'no tiene cambios de precio')

    def test_si_productos_falla(self, historial, _):
        iniciar(self.client, 'ADMIN')
        historial.return_value = respuesta(403, {'error': 'x'})
        self.assertContains(self.client.get('/inventario/7/precios/'), 'No se pudo obtener el historial')
        historial.side_effect = requests.ConnectionError
        self.assertContains(self.client.get('/inventario/7/precios/'), 'No se pudo obtener el historial')

    def test_enlaces_desde_inventario_y_bodega(self, historial, ficha):
        ficha.return_value = respuesta(cuerpo=[{'id': 7, 'nombre': 'Taladro', 'precio': 84990, 'stock': 3}])
        iniciar(self.client, 'VENDEDOR')
        self.assertContains(self.client.get('/bodega/'), 'href="/inventario/7/precios/"')
        iniciar(self.client, 'ADMIN')
        self.assertContains(self.client.get('/crud/'), 'crud.js?v=2')

    def test_fechas_de_java(self, *_):
        utc = timezone.utc
        self.assertEqual(leer_fecha_java('2026-12-18T15:00:00Z'), datetime(2026, 12, 18, 15, tzinfo=utc))
        self.assertEqual(leer_fecha_java(0), datetime(1970, 1, 1, tzinfo=utc))
        self.assertIsNone(leer_fecha_java(None))
        self.assertIsNone(leer_fecha_java(10 ** 20))
