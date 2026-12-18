"""Límite de intentos, IP de quien visita y registro de auditoría."""
import ipaddress
from datetime import datetime, timedelta, timezone

import jwt
from django.conf import settings
from django_ratelimit.core import get_usage, is_ratelimited

from .models import RegistroAuditoria


def ip_cliente(request):
    """IP de quien hace la petición, o '' si no se sabe.

    Detrás de un proxy (USAR_PROXY_HTTPS=True), REMOTE_ADDR es la del proxy: se toma la última dirección de
    X-Forwarded-For, que agrega nuestro propio proxy y el visitante no puede inventar. Sin proxy se ignora.
    """
    if settings.IP_DESDE_PROXY:
        partes = [p.strip() for p in request.META.get('HTTP_X_FORWARDED_FOR', '').split(',') if p.strip()]
        if partes:
            try:
                return str(ipaddress.ip_address(partes[-1]))
            except ValueError:
                pass
    return request.META.get('REMOTE_ADDR') or ''


def _por_ip(grupo, request):
    return ip_cliente(request) or '0.0.0.0'


class Limite:
    """Cuenta solo los intentos fallidos: entrar bien varias veces no bloquea a nadie."""

    def __init__(self, nombre, tasa, por_correo=False):
        self.nombre, self.tasa, self.por_correo = nombre, tasa, por_correo

    def _claves(self, request, correo):
        claves = [(f'{self.nombre}-ip', _por_ip)]
        if self.por_correo and correo:
            correo = correo.strip().lower()[:254]
            claves.append((f'{self.nombre}-correo', lambda grupo, req: correo))
        return claves

    def superado(self, request, correo=None):
        """True si ya se alcanzó el límite: con 5/15m, el sexto intento ni siquiera se hace."""
        for grupo, clave in self._claves(request, correo):
            uso = get_usage(request, group=grupo, key=clave, rate=self.tasa, increment=False)
            if uso and uso['count'] >= uso['limit']:
                return True
        return False

    def contar_fallo(self, request, correo=None):
        for g, k in self._claves(request, correo):
            is_ratelimited(request, group=g, key=k, rate=self.tasa, increment=True)


# Igual que Punto Participa: 5 intentos fallidos cada 15 minutos, por IP y por cuenta
LIMITE_LOGIN = Limite('login', '5/15m', por_correo=True)
LIMITE_CAMBIO_CLAVE = Limite('cambio-clave', '5/15m')
LIMITE_REGISTRO = Limite('registro', '10/h')
LIMITE_RECUPERAR = Limite('recuperar', '5/h', por_correo=True)
LIMITE_RESTABLECER = Limite('restablecer', '10/h')
LIMITE_CONTACTO = Limite('contacto', '5/h')


def auditar(request, accion, detalle='', usuario=None):
    """Deja constancia de quién hizo qué. Nunca recibe contraseñas ni tokens."""
    RegistroAuditoria.objects.create(
        accion=accion,
        usuario=(usuario if usuario is not None else request.session.get('usuario_email', ''))[:254],
        rol=request.session.get('usuario_rol', '') or '',
        detalle=str(detalle)[:500],
        ip=ip_cliente(request) or None,
    )


def token_de_servicio():
    """Token de un minuto para hablar con auth como la tienda, sin un usuario detrás (recuperar contraseña)."""
    return jwt.encode({'sub': 'servicio', 'rol': 'SERVICIO',
                       'exp': datetime.now(timezone.utc) + timedelta(minutes=1)},
                      settings.JWT_SECRET, algorithm='HS256')
