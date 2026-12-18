"""Cliente mínimo de la API REST de Webpay Plus (Transbank), versión 1.2.

Flujo: crear() entrega un token y una URL; el navegador envía el token a esa URL;
Transbank devuelve al cliente a la tienda y confirmar() obtiene el resultado.
"""
import requests
from django.conf import settings

RUTA = '/rswebpaytransaction/api/webpay/v1.2/transactions'
PREFIJO_ORDEN = 'FERREMAS-'


class ErrorWebpay(Exception):
    """Transbank no respondió o rechazó la solicitud."""

    def __init__(self, mensaje, estado=None):
        super().__init__(mensaje)
        self.estado = estado


def _cabeceras():
    return {'Tbk-Api-Key-Id': settings.WEBPAY_CODIGO_COMERCIO,
            'Tbk-Api-Key-Secret': settings.WEBPAY_LLAVE_SECRETA,
            'Content-Type': 'application/json'}


def _llamar(metodo, url, **kwargs):
    try:
        resp = requests.request(metodo, url, headers=_cabeceras(), timeout=15, **kwargs)
    except requests.RequestException as exc:
        raise ErrorWebpay('No se pudo conectar con Webpay') from exc
    if resp.status_code >= 300:
        raise ErrorWebpay(f'Webpay respondió {resp.status_code}', resp.status_code)
    try:
        return resp.json()
    except ValueError as exc:
        raise ErrorWebpay('Webpay devolvió una respuesta inválida') from exc


def orden_de(pedido_id):
    """La orden de compra (máximo 26 caracteres) lleva el id del pedido."""
    return f'{PREFIJO_ORDEN}{pedido_id}'


def pedido_de(orden):
    """'FERREMAS-17' → 17. Devuelve None si la orden no es de esta tienda."""
    if not isinstance(orden, str) or not orden.startswith(PREFIJO_ORDEN):
        return None
    numero = orden[len(PREFIJO_ORDEN):]
    return int(numero) if numero.isdigit() else None


def crear(pedido_id, monto, url_retorno):
    datos = _llamar('POST', f'{settings.WEBPAY_URL}{RUTA}', json={
        'buy_order': orden_de(pedido_id), 'session_id': str(pedido_id),
        'amount': monto, 'return_url': url_retorno})
    if not datos.get('token') or not datos.get('url'):
        raise ErrorWebpay('Webpay no entregó el token de pago')
    return datos['token'], datos['url']


def confirmar(token):
    """Confirma la transacción. Solo se puede hacer una vez por token."""
    return _llamar('PUT', f'{settings.WEBPAY_URL}{RUTA}/{token}')


def aprobada(resultado, pedido_id, monto):
    """Aprobada solo si Transbank dice AUTHORIZED con código 0, y la orden y el monto calzan con el pedido."""
    return (resultado.get('response_code') == 0 and resultado.get('status') == 'AUTHORIZED'
            and resultado.get('buy_order') == orden_de(pedido_id) and resultado.get('amount') == monto)
