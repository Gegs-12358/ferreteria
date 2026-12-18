"""Verifica los tokens que firma el servicio auth. La clave compartida viene de JWT_SECRET."""
from datetime import datetime, timedelta, timezone

import jwt
from django.conf import settings
from rest_framework import authentication, exceptions


class UsuarioToken:
    """Usuario leído del token. No existe en la base de datos de este servicio."""
    is_authenticated = True

    def __init__(self, email, rol):
        self.email = email
        self.rol = rol


class JWTAuthentication(authentication.BaseAuthentication):
    def authenticate(self, request):
        cabecera = request.headers.get('Authorization', '')
        if not cabecera.startswith('Bearer '):
            return None
        token = cabecera[7:]
        try:
            datos = jwt.decode(token, settings.JWT_SECRET, algorithms=['HS256'],
                               options={'require': ['exp', 'sub', 'rol']})
        except jwt.InvalidTokenError:
            raise exceptions.AuthenticationFailed('Token inválido o vencido')
        return UsuarioToken(datos['sub'], datos['rol']), token

    def authenticate_header(self, request):
        return 'Bearer'


def token_de_servicio():
    """Token de un minuto para las llamadas entre servicios, sin un usuario detrás."""
    return jwt.encode({'sub': 'servicio', 'rol': 'SERVICIO',
                       'exp': datetime.now(timezone.utc) + timedelta(minutes=1)},
                      settings.JWT_SECRET, algorithm='HS256')
