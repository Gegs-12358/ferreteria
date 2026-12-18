import json
from unittest.mock import Mock, patch

import requests
from django.test import TestCase

from ferremas_app.models import RegistroAuditoria
from ferremas_app.tests.base import iniciar

# Ruta de la tienda → estado que se le pide a pedidos_ms
TRANSICIONES = {
    'aprobar_pedido': 'aprobado',
    'rechazar_pedido': 'rechazado',
    'preparar_pedido': 'preparacion',
    'entregar_a_vendedor': 'entregado_a_vendedor',
    'confirmar_pago': 'aprobado',
    'registrar_entrega': 'entregado',
    'despachar_pedido': 'despachado',
}

PEDIDOS = [{'id': n, 'estado': estado, 'usuario': 'ana@prueba.cl', 'total': 1000, 'productos': [],
            'fecha': '2026-12-18T10:00:00Z', 'direccion': f'Calle {estado}', 'tipo_pago': 'webpay'}
           for n, estado in enumerate(['pagado', 'pendiente', 'aprobado', 'preparacion', 'despachado',
                                       'entregado_a_vendedor', 'rechazado'], start=1)]


def respuesta(estado=200, cuerpo=None):
    return Mock(status_code=estado, json=lambda: cuerpo if cuerpo is not None else {})


@patch('ferremas_app.views.requests.request')
class CambiosDeEstadoTests(TestCase):
    """Cada botón del personal le pide un estado a pedidos_ms, que decide si el rol puede."""

    def test_cada_boton_pide_su_estado_y_queda_auditado(self, llamada):
        iniciar(self.client, 'VENDEDOR')
        llamada.return_value = respuesta()
        for ruta, estado in TRANSICIONES.items():
            with self.subTest(ruta=ruta):
                llamada.reset_mock()
                resp = self.client.post(f'/{ruta}/7/', follow=True)
                self.assertRedirects(resp, '/pedidos/')
                self.assertContains(resp, 'correctamente')
                metodo, url = llamada.call_args_list[0].args  # La primera llamada; después se recarga la lista
                self.assertEqual(metodo, 'PATCH')
                self.assertTrue(url.endswith('/api/pedidos_cliente/7/'))
                self.assertEqual(llamada.call_args_list[0].kwargs['json'], {'estado': estado})
        self.assertEqual(RegistroAuditoria.objects.filter(accion='PEDIDO_ESTADO').count(), len(TRANSICIONES))

    def test_si_pedidos_lo_rechaza_se_muestra_el_motivo(self, llamada):
        iniciar(self.client, 'CLIENTE')
        llamada.return_value = respuesta(403, {'error': 'Tu rol no puede aprobar pedidos'})
        self.assertContains(self.client.post('/aprobar_pedido/7/', follow=True), 'Tu rol no puede aprobar pedidos')
        llamada.side_effect = requests.ConnectionError
        self.assertContains(self.client.post('/aprobar_pedido/7/', follow=True), 'No se pudo conectar')
        self.assertFalse(RegistroAuditoria.objects.filter(accion='PEDIDO_ESTADO').exists())

    def test_solo_por_post(self, llamada):
        iniciar(self.client, 'VENDEDOR')
        self.assertEqual(self.client.get('/aprobar_pedido/7/').status_code, 405)
        llamada.assert_not_called()


@patch('ferremas_app.views.requests.request')
class ListaDePedidosTests(TestCase):
    """Cada rol ve solo los pedidos que le toca atender."""

    def ver(self, rol):
        iniciar(self.client, rol)
        return self.client.get('/pedidos/')

    def test_cada_rol_ve_sus_estados(self, llamada):
        llamada.return_value = respuesta(cuerpo=PEDIDOS)
        casos = {'VENDEDOR': {'pagado', 'pendiente', 'entregado_a_vendedor'},
                 'BODEGUERO': {'aprobado', 'preparacion'},
                 'CONTADOR': {'pagado', 'despachado'}}
        for rol, visibles in casos.items():
            with self.subTest(rol=rol):
                contexto = self.ver(rol).context
                claves = [c for c in ('pedidos_por_aprobar', 'pedidos_bodega', 'pedidos_contador') if c in contexto]
                self.assertEqual(len(claves), 1)
                self.assertEqual({p['estado'] for p in contexto[claves[0]]}, visibles)

    def test_el_cliente_ve_los_suyos(self, llamada):
        llamada.return_value = respuesta(cuerpo=PEDIDOS[:2])
        self.assertEqual(len(self.ver('CLIENTE').context['pedidos_cliente']), 2)

    def test_si_pedidos_falla_la_lista_queda_vacia(self, llamada):
        llamada.side_effect = requests.ConnectionError
        self.assertEqual(self.ver('CLIENTE').context['pedidos_cliente'], [])
        llamada.side_effect = None
        llamada.return_value = respuesta(500)
        self.assertEqual(self.ver('BODEGUERO').context['pedidos_bodega'], [])

    def test_sin_sesion_no_se_consulta_nada(self, llamada):
        self.assertEqual(self.client.get('/pedidos/').status_code, 200)
        llamada.assert_not_called()

    def test_ver_pedidos_entre_sucursales(self, llamada):
        llamada.return_value = respuesta(cuerpo=[{'id': 1, 'estado': 'pendiente'}])
        for rol, codigo in (('CLIENTE', 302), ('VENDEDOR', 200), ('BODEGUERO', 200)):
            with self.subTest(rol=rol):
                iniciar(self.client, rol)
                self.assertEqual(self.client.get('/ver-pedidos/').status_code, codigo)
        llamada.side_effect = requests.ConnectionError
        self.assertEqual(self.client.get('/ver-pedidos/').context['pedidos'], [])


@patch('ferremas_app.views.requests.request')
class CheckoutTests(TestCase):
    """Errores al crear el pedido o al iniciar el pago con tarjeta."""

    def comprar(self, ruta='/pedido_transferencia/', cuerpo=None):
        datos = cuerpo if cuerpo is not None else json.dumps({'carrito': [{'id': 1, 'cantidad': 2}]})
        return self.client.post(ruta, datos, content_type='application/json')

    def test_sin_sesion_pide_iniciarla(self, llamada):
        resp = self.comprar()
        self.assertEqual(resp.status_code, 401)
        self.assertTrue(resp.json()['login'])
        llamada.assert_not_called()

    def test_datos_invalidos(self, llamada):
        iniciar(self.client)
        for cuerpo in ('no es json', json.dumps({'carrito': 'x'}), json.dumps([1])):
            with self.subTest(cuerpo=cuerpo):
                self.assertEqual(self.comprar(cuerpo=cuerpo).status_code, 400)
        llamada.assert_not_called()

    def test_errores_de_pedidos(self, llamada):
        iniciar(self.client)
        llamada.side_effect = requests.ConnectionError
        self.assertEqual(self.comprar().status_code, 502)
        llamada.side_effect = None
        llamada.return_value = respuesta(400, {'error': 'Sin stock para Martillo'})
        resp = self.comprar()
        self.assertEqual((resp.status_code, resp.json()['error']), (400, 'Sin stock para Martillo'))

    def test_token_vencido_cierra_la_sesion(self, llamada):
        iniciar(self.client)
        llamada.return_value = respuesta(401)
        resp = self.comprar()
        self.assertEqual(resp.status_code, 401)
        self.assertNotIn('jwt', self.client.session)

    def test_pago_con_tarjeta(self, llamada):
        iniciar(self.client)
        pedido = respuesta(201, {'id': 9, 'total': '2000'})
        llamada.side_effect = [pedido, respuesta(200, {'url': 'https://checkout.stripe.com/x'})]
        self.assertEqual(self.comprar('/stripe_checkout/').json(), {'url': 'https://checkout.stripe.com/x'})
        self.assertEqual(llamada.call_args.kwargs['json'], {'pedido_id': 9})

        llamada.side_effect = [pedido, respuesta(502, {'error': 'Falta la clave de Stripe'})]
        resp = self.comprar('/stripe_checkout/')
        self.assertEqual((resp.status_code, resp.json()['error']), (502, 'Falta la clave de Stripe'))

        llamada.side_effect = [pedido, requests.ConnectionError()]
        self.assertEqual(self.comprar('/stripe_checkout/').status_code, 502)
