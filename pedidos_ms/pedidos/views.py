from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from .autenticacion import rol_permitido
from .models import Pedido, PedidoCliente
from .reportes import FechaInvalida, leer_fecha, resumen
from .serializers import PedidoClienteSerializer, PedidoSerializer
from .servicios import (CONFIRMAN_PAGO, ESTADO_INICIAL, TRANSICIONES, ErrorPedido,
                        calcular_pedido, descontar_stock)

PERSONAL = ('ADMIN', 'VENDEDOR', 'BODEGUERO', 'CONTADOR')


class PedidoListCreateView(APIView):
    """Pedidos entre sucursales."""

    def get_permissions(self):
        if self.request.method == 'POST':
            return [rol_permitido('BODEGUERO')()]
        return [rol_permitido('ADMIN', 'VENDEDOR', 'BODEGUERO')()]

    def get(self, request):
        pedidos = Pedido.objects.all().order_by('-fecha')
        return Response(PedidoSerializer(pedidos, many=True).data)

    def post(self, request):
        serializer = PedidoSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save(estado='pendiente')
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class PedidosClienteView(APIView):
    """El cliente ve y crea solo sus pedidos. El personal ve los de todos."""

    def get(self, request):
        pedidos = PedidoCliente.objects.all().order_by('-fecha')
        if request.user.rol not in PERSONAL:
            pedidos = pedidos.filter(usuario=request.user.email)
        return Response(PedidoClienteSerializer(pedidos, many=True).data)

    def post(self, request):
        # Del navegador solo se aceptan qué productos, cuántos, la dirección y el medio de pago.
        # El usuario sale del token; los precios, del catálogo; el estado lo fija el servidor.
        tipo_pago = request.data.get('tipo_pago')
        if tipo_pago not in ESTADO_INICIAL:
            return Response({'error': 'Medio de pago no válido'}, status=400)
        try:
            productos, total = calcular_pedido(request.data.get('carrito'))
        except ErrorPedido as e:
            return Response({'error': str(e)}, status=400)
        pedido = PedidoCliente.objects.create(
            usuario=request.user.email, productos=productos, total=total,
            direccion=str(request.data.get('direccion') or 'Sin dirección')[:255],
            tipo_pago=tipo_pago, estado=ESTADO_INICIAL[tipo_pago], datos_pago={})
        return Response(PedidoClienteSerializer(pedido).data, status=status.HTTP_201_CREATED)


class PedidoClienteDetalleView(APIView):
    def get(self, request, pedido_id):
        pedido = get_object_or_404(PedidoCliente, id=pedido_id)
        if request.user.rol not in (*PERSONAL, 'SERVICIO') and pedido.usuario != request.user.email:
            return Response({'error': 'Pedido no encontrado'}, status=404)
        return Response(PedidoClienteSerializer(pedido).data)

    def patch(self, request, pedido_id):
        nuevo = request.data.get('estado')
        if not isinstance(nuevo, str):
            return Response({'error': 'Estado no proporcionado'}, status=400)
        with transaction.atomic():
            # Bloquea el pedido: dos confirmaciones a la vez no descuentan el stock dos veces
            pedido = get_object_or_404(PedidoCliente.objects.select_for_update(), id=pedido_id)
            cambio = (pedido.estado, nuevo)
            permitidas = TRANSICIONES.get(request.user.rol)
            if permitidas is None:
                return Response({'error': 'Tu rol no puede cambiar pedidos'}, status=403)
            if cambio not in permitidas:
                return Response({'error': f'No puedes pasar un pedido de "{pedido.estado}" a "{nuevo}"'}, status=409)
            pedido.estado = nuevo
            if request.user.rol == 'SERVICIO' and isinstance(request.data.get('datos_pago'), dict):
                pedido.datos_pago = request.data['datos_pago']
            pedido.save()
        if cambio in CONFIRMAN_PAGO:
            pendientes = descontar_stock(pedido)
            if pendientes:
                # El pago ya está hecho: el pedido sigue, pero queda anotado para revisar el inventario
                pedido.datos_pago = {**(pedido.datos_pago or {}), 'stock_sin_descontar': pendientes}
                pedido.save(update_fields=['datos_pago'])
        return Response({'status': 'ok', 'estado': pedido.estado})


class TodosPedidosView(APIView):
    permission_classes = [rol_permitido(*PERSONAL)]

    def get(self, request):
        return Response({
            'pedidos_clientes': PedidoClienteSerializer(PedidoCliente.objects.order_by('-fecha'), many=True).data,
            'pedidos_sucursales': PedidoSerializer(Pedido.objects.order_by('-fecha'), many=True).data,
        })


class ReportesView(APIView):
    """Ventas del período para el administrador y el contador. ?desde=AAAA-MM-DD&hasta=AAAA-MM-DD (opcionales)."""
    permission_classes = [rol_permitido('ADMIN', 'CONTADOR')]

    def get(self, request):
        try:
            desde, hasta = leer_fecha(request.query_params.get('desde')), leer_fecha(request.query_params.get('hasta'))
        except FechaInvalida as e:
            return Response({'error': str(e)}, status=400)
        if desde and hasta and desde > hasta:
            return Response({'error': 'La fecha "desde" es posterior a "hasta"'}, status=400)
        return Response(resumen(desde, hasta))
