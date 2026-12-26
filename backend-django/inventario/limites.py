from rest_framework.throttling import SimpleRateThrottle


class LimitePorIP(SimpleRateThrottle):
    """Frena los intentos masivos. Cuenta por IP y no por cuenta, para que nadie pueda
    bloquearle el acceso a otra persona fallando a propósito con su correo."""

    def get_cache_key(self, request, view):
        # Render recibe el tráfico por Cloudflare; X-Forwarded-For lo puede falsificar el visitante
        ip = request.headers.get('CF-Connecting-IP') or request.META.get('REMOTE_ADDR')
        return self.cache_format % {'scope': self.scope, 'ident': ip}


class LoginPorMinuto(LimitePorIP):
    scope = 'login_minuto'


class LoginPorDia(LimitePorIP):
    scope = 'login_dia'


class RegistroPorDia(LimitePorIP):
    scope = 'registro_dia'
