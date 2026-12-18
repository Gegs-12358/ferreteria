"""Reportes para el administrador y el contador: ventas, estados, medios de pago y productos más vendidos."""
from collections import defaultdict
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from django.utils import timezone

from .models import PedidoCliente

# Estados en que el pedido ya está pagado (o el contador confirmó la transferencia): cuentan como venta
ESTADOS_VENDIDOS = ('pagado', 'aprobado', 'preparacion', 'entregado_a_vendedor', 'despachado', 'entregado')
MAS_VENDIDOS = 10


class FechaInvalida(ValueError):
    """La fecha del filtro no tiene el formato AAAA-MM-DD."""


def leer_fecha(texto):
    if not texto:
        return None
    try:
        return date.fromisoformat(texto)
    except ValueError:
        raise FechaInvalida(f'Fecha no válida: {texto[:20]}. Usa el formato AAAA-MM-DD.')


def _redondear(valor):
    return int(Decimal(valor).quantize(Decimal(1)))


def resumen(desde=None, hasta=None):
    """Totales de los pedidos hechos entre desde y hasta (ambos incluidos)."""
    pedidos = PedidoCliente.objects.all()
    zona = timezone.get_current_timezone()
    if desde:
        pedidos = pedidos.filter(fecha__gte=datetime.combine(desde, time.min, tzinfo=zona))
    if hasta:
        pedidos = pedidos.filter(fecha__lt=datetime.combine(hasta + timedelta(days=1), time.min, tzinfo=zona))

    por_estado = defaultdict(int)
    por_mes = defaultdict(lambda: {'pedidos': 0, 'total': Decimal(0)})
    por_pago = defaultdict(lambda: {'pedidos': 0, 'total': Decimal(0)})
    productos = defaultdict(lambda: {'nombre': '', 'unidades': 0, 'total': Decimal(0)})
    ventas, total, sin_descontar = 0, Decimal(0), 0

    for pedido in pedidos.order_by('fecha'):
        por_estado[pedido.estado] += 1
        if pedido.estado not in ESTADOS_VENDIDOS:
            continue
        ventas += 1
        total += pedido.total
        mes = timezone.localtime(pedido.fecha, zona).strftime('%Y-%m')
        por_mes[mes]['pedidos'] += 1
        por_mes[mes]['total'] += pedido.total
        por_pago[pedido.tipo_pago]['pedidos'] += 1
        por_pago[pedido.tipo_pago]['total'] += pedido.total
        if (pedido.datos_pago or {}).get('stock_sin_descontar'):
            sin_descontar += 1
        for item in pedido.productos or []:
            fila = productos[str(item.get('codigo'))]
            fila['nombre'] = item.get('nombre') or fila['nombre']
            fila['unidades'] += int(item.get('cantidad') or 0)
            fila['total'] += Decimal(str(item.get('precio_unitario') or 0)) * int(item.get('cantidad') or 0)

    mas_vendidos = sorted(productos.items(), key=lambda par: (-par[1]['unidades'], -par[1]['total'], par[0]))
    return {
        'desde': desde.isoformat() if desde else None,
        'hasta': hasta.isoformat() if hasta else None,
        'ventas': {
            'pedidos': ventas,
            'total': _redondear(total),
            'ticket_promedio': _redondear(total / ventas) if ventas else 0,
            'stock_sin_descontar': sin_descontar,
        },
        'por_estado': [{'estado': e, 'pedidos': n} for e, n in sorted(por_estado.items(), key=lambda par: -par[1])],
        'por_mes': [{'mes': m, 'pedidos': d['pedidos'], 'total': _redondear(d['total'])} for m, d in sorted(por_mes.items())],
        'por_medio_de_pago': [{'tipo_pago': t, 'pedidos': d['pedidos'], 'total': _redondear(d['total'])}
                              for t, d in sorted(por_pago.items(), key=lambda par: -par[1]['total'])],
        'mas_vendidos': [{'codigo': c, 'nombre': d['nombre'], 'unidades': d['unidades'], 'total': _redondear(d['total'])}
                         for c, d in mas_vendidos[:MAS_VENDIDOS]],
    }
