from django.urls import path

from .views import (PedidoClienteDetalleView, PedidoListCreateView, PedidosClienteView, ReportesView,
                    TodosPedidosView)

urlpatterns = [
    path('pedidos/', PedidoListCreateView.as_view(), name='pedidos_sucursales'),
    path('api/pedidos_cliente/', PedidosClienteView.as_view(), name='pedidos_cliente'),
    path('api/pedidos_cliente/<int:pedido_id>/', PedidoClienteDetalleView.as_view(), name='pedido_cliente_detalle'),
    path('api/pedidos_todos/', TodosPedidosView.as_view(), name='pedidos_todos'),
    path('api/reportes/', ReportesView.as_view(), name='reportes'),
]
