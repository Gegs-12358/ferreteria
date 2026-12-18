from datetime import datetime, timedelta, timezone
from unittest.mock import Mock, patch

import jwt
import requests
from django.conf import settings
from rest_framework.test import APITestCase

from .models import Pedido, PedidoCliente

CATALOGO = {
    '1': {'id': 1, 'nombre': 'Taladro', 'precio': 50000, 'precioOferta': None, 'stock': 10},
    '2': {'id': 2, 'nombre': 'Martillo', 'precio': 9990, 'precioOferta': 7990, 'stock': 3},
}


def catalogo_falso(url, **kwargs):
    # Igual que el servicio productos: 404 si el producto no existe
    dato = CATALOGO.get(url.rsplit('/', 1)[1])
    return Mock(status_code=200 if dato else 404, content=b'x' if dato else b'', json=lambda: dato,
                raise_for_status=lambda: None)


def token(rol, email='ana@prueba.cl', clave=None, minutos=5):
    return jwt.encode({'sub': email, 'rol': rol, 'exp': datetime.now(timezone.utc) + timedelta(minutes=minutos)},
                      clave or settings.JWT_SECRET, algorithm='HS256')


@patch('pedidos.servicios.requests.get', side_effect=catalogo_falso)
class PedidosTests(APITestCase):
    url = '/api/pedidos_cliente/'

    def como(self, rol, **kwargs):
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {token(rol, **kwargs)}')

    def crear(self, carrito, **extra):
        return self.client.post(self.url, {'carrito': carrito, 'tipo_pago': 'transferencia', **extra}, format='json')

    def pedido(self, estado='pendiente_pago', usuario='ana@prueba.cl'):
        return PedidoCliente.objects.create(usuario=usuario, total=50000, direccion='x', tipo_pago='transferencia', estado=estado,
                                            productos=[{'codigo': '1', 'nombre': 'Taladro', 'cantidad': 1, 'precio_unitario': 50000}])

    def cambiar(self, pedido, estado):
        return self.client.patch(f'{self.url}{pedido.id}/', {'estado': estado}, format='json')

    # --- Identidad ---
    def test_sin_token_no_entra_a_nada(self, _):
        p = self.pedido()
        for metodo, ruta in (('get', self.url), ('post', self.url), ('get', f'{self.url}{p.id}/'), ('patch', f'{self.url}{p.id}/'),
                             ('get', '/pedidos/'), ('post', '/pedidos/'), ('get', '/api/pedidos_todos/')):
            self.assertEqual(getattr(self.client, metodo)(ruta).status_code, 401, f'{metodo} {ruta}')

    def test_rechaza_token_falso_vencido_o_sin_firma(self, _):
        self.como('ADMIN', clave='otra-clave-distinta-de-mas-de-32-caracteres')
        self.assertEqual(self.client.get(self.url).status_code, 401)
        self.como('ADMIN', minutos=-1)
        self.assertEqual(self.client.get(self.url).status_code, 401)
        sin_firma = jwt.encode({'sub': 'x', 'rol': 'ADMIN', 'exp': 9999999999}, None, algorithm='none')
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {sin_firma}')
        self.assertEqual(self.client.get(self.url).status_code, 401)

    def test_un_cliente_no_ve_pedidos_ajenos(self, _):
        ajeno, propio = self.pedido(usuario='otro@prueba.cl'), self.pedido()
        self.como('CLIENTE')
        resp = self.client.get(self.url, {'email': 'otro@prueba.cl'})
        self.assertEqual([p['id'] for p in resp.json()], [propio.id])
        self.assertEqual(self.client.get(f'{self.url}{ajeno.id}/').status_code, 404)
        self.assertEqual(self.client.get('/api/pedidos_todos/').status_code, 403)

    # --- Precios ---
    def test_el_precio_del_navegador_se_ignora(self, _):
        self.como('CLIENTE')
        resp = self.crear([{'id': 1, 'cantidad': 1, 'precio_unitario': 1, 'nombre': 'Gratis'}],
                          total=1, usuario='otro@prueba.cl', estado='pagado')
        self.assertEqual(resp.status_code, 201)
        p = PedidoCliente.objects.get()
        self.assertEqual((p.total, p.usuario, p.estado), (50000, 'ana@prueba.cl', 'pendiente_pago'))
        self.assertEqual(p.productos[0]['nombre'], 'Taladro')

    def test_usa_oferta_y_descuenta_sobre_cuatro_articulos(self, _):
        self.como('CLIENTE')
        self.assertEqual(float(self.crear([{'id': '2', 'cantidad': 2}]).json()['total']), 15980)
        # 3 x 50.000 + 2 x 7.990 = 165.980, menos 10 %
        self.assertEqual(float(self.crear([{'id': 1, 'cantidad': 3}, {'id': 2, 'cantidad': 2}]).json()['total']), 149382)

    def test_rechaza_carritos_invalidos(self, _):
        self.como('CLIENTE')
        for carrito in (None, [], 'x', ['x'], [{'id': 1, 'cantidad': -1}], [{'id': 1, 'cantidad': 0}], [{'id': 1, 'cantidad': 1.5}],
                        [{'id': 1}], [{'id': '../usuarios', 'cantidad': 1}], [{'id': 99, 'cantidad': 1}],
                        [{'id': 2, 'cantidad': 4}], [{'id': 2, 'cantidad': 2}, {'id': 2, 'cantidad': 2}]):
            self.assertEqual(self.crear(carrito).status_code, 400, carrito)
        self.assertEqual(self.crear([{'id': 1, 'cantidad': 1}], tipo_pago='gratis').status_code, 400)
        self.assertFalse(PedidoCliente.objects.exists())

    # --- Estados ---
    def test_el_cliente_no_puede_marcar_su_pedido_como_pagado(self, _):
        p = self.pedido('pago_en_proceso')
        self.como('CLIENTE')
        self.assertEqual(self.cambiar(p, 'pagado').status_code, 403)
        p.refresh_from_db()
        self.assertEqual(p.estado, 'pago_en_proceso')

    @patch('pedidos.servicios.requests.post', return_value=Mock(status_code=200))
    def test_flujo_completo_del_readme(self, post, _):
        p = self.pedido()
        for rol, estado in (('CONTADOR', 'aprobado'), ('BODEGUERO', 'preparacion'), ('BODEGUERO', 'entregado_a_vendedor'),
                            ('VENDEDOR', 'despachado'), ('CONTADOR', 'entregado')):
            self.como(rol)
            self.assertEqual(self.cambiar(p, estado).status_code, 200, estado)
        self.assertEqual(post.call_count, 1)  # El stock se descuenta una sola vez

    def test_no_se_saltan_pasos_ni_roles(self, _):
        for rol, desde, hasta in (('VENDEDOR', 'pendiente_pago', 'aprobado'), ('BODEGUERO', 'pagado', 'preparacion'),
                                  ('CONTADOR', 'pago_en_proceso', 'pagado'), ('VENDEDOR', 'pagado', 'entregado'),
                                  ('SERVICIO', 'pendiente_pago', 'aprobado')):
            self.como(rol)
            self.assertEqual(self.cambiar(self.pedido(desde), hasta).status_code, 409, (rol, desde, hasta))

    def test_cada_medio_de_pago_parte_en_su_estado(self, _):
        self.como('CLIENTE')
        for tipo, estado in (('webpay', 'pago_en_proceso'), ('stripe', 'pago_en_proceso'), ('transferencia', 'pendiente_pago')):
            resp = self.crear([{'id': 1, 'cantidad': 1}], tipo_pago=tipo)
            self.assertEqual(resp.status_code, 201, tipo)
            self.assertEqual(PedidoCliente.objects.get(id=resp.json()['id']).estado, estado, tipo)

    @patch('pedidos.servicios.requests.post')
    def test_pagos_cancela_un_cobro_que_no_partio_sin_tocar_el_stock(self, post, _):
        self.como('SERVICIO')
        self.assertEqual(self.cambiar(self.pedido('pago_en_proceso'), 'cancelado').status_code, 200)
        self.assertEqual(self.cambiar(self.pedido('pagado'), 'cancelado').status_code, 409)  # Un pago real no se cancela
        self.como('CLIENTE')
        self.assertEqual(self.cambiar(self.pedido('pago_en_proceso'), 'cancelado').status_code, 403)
        post.assert_not_called()

    @patch('pedidos.servicios.requests.post', return_value=Mock(status_code=409))
    def test_pago_confirmado_sin_stock_queda_anotado(self, post, _):
        p = self.pedido('pago_en_proceso')
        self.como('SERVICIO')
        self.assertEqual(self.cambiar(p, 'pagado').status_code, 200)
        self.assertEqual(self.cambiar(p, 'pagado').status_code, 409)  # Repetir no vuelve a descontar
        p.refresh_from_db()
        self.assertEqual(p.datos_pago['stock_sin_descontar'], ['1'])
        self.assertEqual(post.call_count, 1)


@patch('pedidos.servicios.requests.get', side_effect=catalogo_falso)
class SucursalesYDetalleTests(APITestCase):
    """Pedidos entre sucursales, detalle de un pedido y casos de error del catálogo."""

    def como(self, rol, **kwargs):
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {token(rol, **kwargs)}')

    def test_pedidos_entre_sucursales_solo_los_crea_el_bodeguero(self, _):
        datos = {'sucursal_origen': 'Santiago', 'sucursal_destino': 'Viña', 'productos': [{'codigo': 'FER-1', 'cantidad': 2}],
                 'observaciones': 'Urgente', 'estado': 'entregado'}
        self.como('VENDEDOR')
        self.assertEqual(self.client.post('/pedidos/', datos, format='json').status_code, 403)
        self.como('BODEGUERO')
        resp = self.client.post('/pedidos/', datos, format='json')
        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.json()['estado'], 'pendiente')  # El estado que manda el navegador se ignora
        self.assertEqual(self.client.post('/pedidos/', {'sucursal_origen': 'X'}, format='json').status_code, 400)
        for rol, codigo in (('VENDEDOR', 200), ('ADMIN', 200), ('CLIENTE', 403)):
            self.como(rol)
            self.assertEqual(self.client.get('/pedidos/').status_code, codigo, rol)
        self.como('ADMIN')
        self.assertEqual(len(self.client.get('/pedidos/').json()), 1)
        self.assertIn('Santiago a Viña', str(Pedido.objects.get()))

    def test_detalle_y_lista_completa_para_el_personal(self, _):
        p = PedidoCliente.objects.create(usuario='ana@prueba.cl', total=1000, direccion='x', tipo_pago='webpay',
                                         productos=[], estado='pagado')
        self.assertIn('ana@prueba.cl', str(p))
        for rol, email in (('CLIENTE', 'ana@prueba.cl'), ('VENDEDOR', 'v@prueba.cl'), ('SERVICIO', 'servicio')):
            self.como(rol, email=email)
            self.assertEqual(self.client.get(f'/api/pedidos_cliente/{p.id}/').json()['id'], p.id, rol)
        self.como('CONTADOR')
        todos = self.client.get('/api/pedidos_todos/').json()
        self.assertEqual((len(todos['pedidos_clientes']), todos['pedidos_sucursales']), (1, []))

    def test_cambio_de_estado_sin_estado_o_con_rol_desconocido(self, _):
        p = PedidoCliente.objects.create(usuario='ana@prueba.cl', total=1000, direccion='x', tipo_pago='webpay',
                                         productos=[], estado='pagado')
        self.como('VENDEDOR')
        self.assertEqual(self.client.patch(f'/api/pedidos_cliente/{p.id}/', {}, format='json').status_code, 400)
        self.assertEqual(self.client.patch(f'/api/pedidos_cliente/{p.id}/', {'estado': 5}, format='json').status_code, 400)
        self.como('INVENTADO')
        self.assertEqual(self.client.patch(f'/api/pedidos_cliente/{p.id}/', {'estado': 'aprobado'},
                                           format='json').status_code, 403)

    @patch('pedidos.servicios.requests.post', return_value=Mock(status_code=200))
    def test_pagos_guarda_los_datos_del_cobro(self, post, _):
        p = PedidoCliente.objects.create(usuario='ana@prueba.cl', total=1000, direccion='x', tipo_pago='webpay',
                                         productos=[{'codigo': '1', 'cantidad': 1}], estado='pago_en_proceso')
        self.como('SERVICIO')
        resp = self.client.patch(f'/api/pedidos_cliente/{p.id}/', {'estado': 'pagado',
                                                                   'datos_pago': {'webpay_token': 'tk'}}, format='json')
        self.assertEqual(resp.status_code, 200)
        p.refresh_from_db()
        self.assertEqual(p.datos_pago, {'webpay_token': 'tk'})

    @patch('pedidos.servicios.requests.post', side_effect=requests.ConnectionError)
    def test_si_productos_no_responde_al_descontar_queda_anotado(self, post, _):
        p = PedidoCliente.objects.create(usuario='ana@prueba.cl', total=1000, direccion='x', tipo_pago='webpay',
                                         productos=[{'codigo': '1', 'cantidad': 1}], estado='pago_en_proceso')
        self.como('SERVICIO')
        self.assertEqual(self.client.patch(f'/api/pedidos_cliente/{p.id}/', {'estado': 'pagado'},
                                           format='json').status_code, 200)
        p.refresh_from_db()
        self.assertEqual(p.datos_pago['stock_sin_descontar'], ['1'])

    def test_si_el_catalogo_falla_no_se_crea_el_pedido(self, get):
        self.como('CLIENTE')
        caido = Mock(side_effect=requests.ConnectionError)
        error_500 = Mock(return_value=Mock(status_code=500, raise_for_status=Mock(side_effect=requests.HTTPError)))
        for falla in (caido, error_500):
            get.side_effect = falla
            resp = self.client.post('/api/pedidos_cliente/', {'carrito': [{'id': 1, 'cantidad': 1}],
                                                              'tipo_pago': 'webpay'}, format='json')
            self.assertEqual(resp.status_code, 400)
            self.assertIn('catálogo', resp.json()['error'])
        self.assertFalse(PedidoCliente.objects.exists())
