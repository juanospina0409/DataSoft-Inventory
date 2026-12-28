import hashlib
import secrets
from datetime import timedelta

from django.conf import settings
from django.utils import timezone
from rest_framework.authentication import TokenAuthentication
from rest_framework.exceptions import AuthenticationFailed

from .models import SessionModel


def hash_token(token):
    # A fast hash is enough: unlike a password, the token is random and cannot be guessed
    return hashlib.sha256(token.encode()).hexdigest()


def start_session(user):
    """Creates a session and returns its token, which cannot be read again later."""
    user.sessions.filter(created__lte=timezone.now() - timedelta(days=settings.DIAS_SESION)).delete()
    token = secrets.token_hex(20)
    return token, SessionModel.objects.create(token_hash=hash_token(token), user=user)


class SessionTokenAuthentication(TokenAuthentication):
    """Header `Authorization: Token <token>`. Leaves the session in `request.auth`."""

    def authenticate_credentials(self, key):
        session = SessionModel.objects.select_related('user').filter(token_hash=hash_token(key)).first()
        if session is None or not session.user.is_active:
            raise AuthenticationFailed('Tu sesión no es válida. Vuelve a iniciar sesión.')
        if session.expires <= timezone.now():
            raise AuthenticationFailed('Tu sesión venció. Vuelve a iniciar sesión.')
        return session.user, session
