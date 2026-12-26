from datetime import timedelta

from django.conf import settings
from django.utils import timezone
from rest_framework.authentication import TokenAuthentication
from rest_framework.authtoken.models import Token
from rest_framework.exceptions import AuthenticationFailed


def vencimiento(token):
    return token.created + timedelta(days=settings.DIAS_SESION)


def iniciar_sesion(usuario):
    """Devuelve el token del usuario con su plazo renovado, o uno nuevo si ya había vencido."""
    token, creado = Token.objects.get_or_create(user=usuario)
    if creado:
        return token
    if vencimiento(token) <= timezone.now():
        token.delete()
        return Token.objects.create(user=usuario)
    token.created = timezone.now()
    token.save(update_fields=['created'])
    return token


class TokenConVencimiento(TokenAuthentication):
    def authenticate_credentials(self, key):
        usuario, token = super().authenticate_credentials(key)
        if vencimiento(token) <= timezone.now():
            raise AuthenticationFailed('Tu sesión venció. Vuelve a iniciar sesión.')
        return usuario, token
