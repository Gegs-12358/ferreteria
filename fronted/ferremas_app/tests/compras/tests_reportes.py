from unittest.mock import Mock, patch

import requests
from django.conf import settings
from django.test import TestCase

from ferremas_app.models import RegistroAuditoria
from ferremas_app.templatetags.formato import miles
from ferremas_app.tests.base import iniciar

REPORTE = {
    'desde': '2026-12-01', 'hasta': '2026-12-31',
    'ventas': {'pedidos': 3, 'total': 159940, 'ticket_promedio': 53313, 'stock_sin_descontar': 1},
    'por_estado': [{'estado': 'entregado', 'pedidos': 2}, {'estado': 'cancelado', 'pedidos': 1}],
    'por_mes': [{'mes': '2026-11', 'pedidos': 1, 'total': 79970}, {'mes': '2026-12', 'pedidos': 2, 'total': 39985}],
    'por_medio_de_pago': [{'tipo_pago': 'webpay', 'pedidos': 3, 'total': 159940}],
    'mas_vendidos': [{'codigo': '2', 'nombre': '<b>Martillo</b>', 'unidades': 6, 'total': 59940}],
}
CATALOGO = [{'id': 1, 'nombre': 'Taladro', 'stock': 0, 'estado': 'activo'},
            {'id': 2, 'nombre': 'Lija', 'stock': 3, 'estado': 'activo'},
            {'id': 3, 'nombre': 'Cemento', 'stock': 40, 'estado': 'activo'},
            {'id': 4, 'nombre': 'Descontinuado', 'stock': 0, 'estado': 'inactivo'}]


def respuesta(estado=200, cuerpo=None):
    return Mock(status_code=estado, json=lambda: cuerpo)


@patch('ferremas_app.views.requests.get', return_value=respuesta(cuerpo=CATALOGO))
@patch('ferremas_app.views.requests.request', return_value=respuesta(cuerpo=REPORTE))
class ReportesTests(TestCase):
    """Reportes de ventas para el administrador y el contador."""

    def test_solo_admin_y_contador(self, pedidos, _):
        for rol in ('CLIENTE', 'VENDEDOR', 'BODEGUERO'):
            iniciar(self.client, rol)
            self.assertRedirects(self.client.get('/reportes/'), '/', fetch_redirect_response=False)
        pedidos.assert_not_called()
        for rol in ('ADMIN', 'CONTADOR'):
            iniciar(self.client, rol)
            self.assertContains(self.client.get('/reportes/'), 'Reportes de ventas')
            self.assertContains(self.client.get('/'), 'href="/reportes/"')

    def test_muestra_el_resumen(self, pedidos, _):
        iniciar(self.client, 'ADMIN')
        pagina = self.client.get('/reportes/', {'desde': '2026-12-01', 'hasta': '2026-12-31'})
        metodo, url = pedidos.call_args.args
        self.assertEqual((metodo, url), ('GET', f'{settings.PEDIDOS_URL}/api/reportes/'))
        self.assertEqual(pedidos.call_args.kwargs['params'], {'desde': '2026-12-01', 'hasta': '2026-12-31'})
        for texto in ('$159.940', '$53.313', '2026-11', 'Entregado', 'Cancelado', 'webpay', '1 pedido pagado',
                      '&lt;b&gt;Martillo&lt;/b&gt;', 'style="width: 100%"', 'style="width: 50%"'):
            self.assertContains(pagina, texto)
        self.assertNotContains(pagina, '<b>Martillo</b>')

    def test_poco_stock_omite_lo_inactivo(self, pedidos, catalogo):
        iniciar(self.client, 'CONTADOR')
        stock = self.client.get('/reportes/').context['stock_bajo']
        self.assertEqual([p['nombre'] for p in stock], ['Taladro', 'Lija'])
        catalogo.side_effect = requests.ConnectionError
        self.assertContains(self.client.get('/reportes/'), 'No se pudo consultar el catálogo')

    def test_descargar_csv_queda_auditado(self, pedidos, _):
        iniciar(self.client, 'ADMIN')
        resp = self.client.get('/reportes/', {'desde': '2026-12-01', 'formato': 'csv'})
        self.assertEqual(resp['Content-Type'], 'text/csv; charset=utf-8')
        self.assertIn('reporte-ferremas-2026-12-01-a-2026-12-31.csv', resp['Content-Disposition'])
        contenido = resp.content.decode('utf-8-sig')
        self.assertIn('Total CLP;159940', contenido)
        self.assertIn('2;<b>Martillo</b>;6;59940', contenido)
        self.assertIn('Entregado;2', contenido)
        self.assertTrue(RegistroAuditoria.objects.filter(accion='REPORTE_DESCARGADO').exists())

    def test_errores_de_pedidos(self, pedidos, _):
        iniciar(self.client, 'ADMIN')
        pedidos.return_value = respuesta(400, {'error': 'La fecha "desde" es posterior a "hasta"'})
        self.assertContains(self.client.get('/reportes/', {'desde': '2026-12-31', 'hasta': '2026-12-01'}),
                            'es posterior a')
        pedidos.return_value = respuesta(500, None)
        self.assertContains(self.client.get('/reportes/'), 'No se pudo obtener el reporte')
        pedidos.side_effect = requests.ConnectionError
        self.assertContains(self.client.get('/reportes/', {'formato': 'csv'}), 'No se pudo obtener el reporte')
        self.assertFalse(RegistroAuditoria.objects.filter(accion='REPORTE_DESCARGADO').exists())

    def test_formato_de_miles(self, *_):
        self.assertEqual([miles(159940), miles(0), miles('1000'), miles('x'), miles(None)],
                         ['159.940', '0', '1.000', 'x', None])
