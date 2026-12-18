"""Ayudantes compartidos por las pruebas de la tienda."""
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock, patch

import jwt
from django.conf import settings


def token(rol='CLIENTE', clave=None, **datos):
    ahora = datetime.now(timezone.utc)
    return jwt.encode({'sub': 'ana@prueba.cl', 'nombre': 'Ana', 'rol': rol, 'iat': ahora, 'exp': ahora + timedelta(hours=1),
                       **datos}, clave or settings.JWT_SECRET, algorithm='HS256')


def iniciar(cliente, rol='CLIENTE', firmado=None, estado=200, formulario=None):
    """Entra por el formulario de login, con auth simulado. Devuelve la respuesta de la tienda."""
    firmado = firmado or token(rol)
    with patch('ferremas_app.views.requests.post') as auth:
        auth.return_value = Mock(status_code=estado, json=lambda: {'token': firmado})
        return cliente.post('/iniciar_sesion/', {'email': 'ana@prueba.cl', 'password': 'Secreta.2026', **(formulario or {})})
