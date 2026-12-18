"""Reglas de negocio de los pedidos: precios, descuento, estados y stock."""
from decimal import ROUND_HALF_UP, Decimal

import requests
from django.conf import settings

from .autenticacion import token_de_servicio


class ErrorPedido(Exception):
    """El pedido no se puede crear. El mensaje se le muestra al cliente."""


# (estado actual, estado nuevo) que puede aplicar cada rol
TRANSICIONES = {
    'VENDEDOR': {
        ('pagado', 'aprobado'), ('pagado', 'rechazado'),
        ('pendiente', 'aprobado'), ('pendiente', 'rechazado'),
        ('por_aprobar', 'aprobado'), ('por_aprobar', 'rechazado'),
        ('entregado_a_vendedor', 'despachado'),
    },
    'BODEGUERO': {('aprobado', 'preparacion'), ('preparacion', 'entregado_a_vendedor')},
    'CONTADOR': {('pendiente_pago', 'aprobado'), ('despachado', 'entregado')},
    # Solo el servicio de pagos: pagado tras confirmar con Stripe, cancelado si el cobro no se pudo iniciar
    'SERVICIO': {('pago_en_proceso', 'pagado'), ('pago_en_proceso', 'cancelado')},
}

# Al recibir el pago se descuenta el stock: Stripe confirmado o transferencia revisada por el contador
CONFIRMAN_PAGO = {('pago_en_proceso', 'pagado'), ('pendiente_pago', 'aprobado')}

ESTADO_INICIAL = {'webpay': 'pago_en_proceso', 'stripe': 'pago_en_proceso', 'transferencia': 'pendiente_pago'}


def _entero(valor):
    """Acepta 3 o "3". Rechaza decimales, textos y booleanos."""
    if isinstance(valor, bool) or not isinstance(valor, (int, str)):
        raise ErrorPedido('Los productos del carrito no son válidos')
    try:
        return int(valor)
    except ValueError:
        raise ErrorPedido('Los productos del carrito no son válidos')


def obtener_producto(producto_id):
    try:
        resp = requests.get(f'{settings.PRODUCTOS_URL}/productos/{producto_id}', timeout=5)
        if resp.status_code == 404:
            return None
        resp.raise_for_status()
        return resp.json() if resp.content else None
    except (requests.RequestException, ValueError):
        raise ErrorPedido('No se pudo consultar el catálogo. Intenta de nuevo.')


def calcular_pedido(carrito):
    """Recibe [{id, cantidad}] y devuelve (productos, total) con los precios del catálogo.

    Cualquier precio que venga desde el navegador se ignora.
    """
    if not isinstance(carrito, list) or not carrito:
        raise ErrorPedido('El carrito está vacío')
    cantidades = {}
    for item in carrito:
        if not isinstance(item, dict):
            raise ErrorPedido('Los productos del carrito no son válidos')
        producto_id, cantidad = _entero(item.get('id')), _entero(item.get('cantidad'))
        if cantidad < 1:
            raise ErrorPedido('La cantidad debe ser mayor que cero')
        cantidades[producto_id] = cantidades.get(producto_id, 0) + cantidad

    productos, subtotal = [], Decimal(0)
    for producto_id, cantidad in cantidades.items():
        dato = obtener_producto(producto_id)
        if not dato:
            raise ErrorPedido(f'El producto {producto_id} ya no existe')
        if (dato.get('stock') or 0) < cantidad:
            raise ErrorPedido(f'No queda stock suficiente de {dato["nombre"]}')
        # Igual que en la tienda: si hay precio de oferta, se cobra ese. El peso no usa decimales.
        precio = Decimal(str(dato.get('precioOferta') or dato['precio'])).quantize(Decimal(1), ROUND_HALF_UP)
        productos.append({'codigo': str(producto_id), 'nombre': dato['nombre'],
                          'cantidad': cantidad, 'precio_unitario': int(precio)})
        subtotal += precio * cantidad

    # 10 % de descuento sobre 4 artículos, la misma regla que muestra el carrito
    if sum(cantidades.values()) > 4:
        subtotal *= Decimal('0.9')
    return productos, subtotal.quantize(Decimal(1), ROUND_HALF_UP)


def descontar_stock(pedido):
    """Devuelve los códigos que no se pudieron descontar, para revisarlos a mano."""
    cabeceras = {'Authorization': f'Bearer {token_de_servicio()}'}
    pendientes = []
    for item in pedido.productos:
        try:
            resp = requests.post(f'{settings.PRODUCTOS_URL}/productos/{item["codigo"]}/descontar-stock',
                                 params={'cantidad': item['cantidad']}, headers=cabeceras, timeout=5)
            if resp.status_code != 200:
                pendientes.append(item['codigo'])
        except requests.RequestException:
            pendientes.append(item['codigo'])
    return pendientes
