from unittest.mock import patch

from django.core.cache import cache
from django.db import OperationalError
from django.test import override_settings

from .models import UsuarioModel
from .tests import CON_CACHE, ApiTestCase


class ErrorResponseTests(ApiTestCase):
    def as_user(self, email):
        self.client.force_authenticate(UsuarioModel.objects.get(correo=email))

    def break_the_summary(self):
        with patch(
            'inventario.views.EmpresaModel.objects.count', side_effect=OperationalError('host 10.0.0.1 is down')
        ):
            with self.assertLogs('django.request', 'ERROR'):
                return self.client.get('/api/summary/', headers={'X-Request-ID': 'abc-123'})

    def test_an_unexpected_error_says_which_one_and_only_the_main_account_sees_the_cause(self):
        visible = {
            'detail': 'Error inesperado en Django (OperationalError).',
            'code': 'unexpected_error',
            'request_id': 'abc-123',
        }
        self.as_user('externo@datatest.com')
        response = self.break_the_summary()
        self.assertEqual((response.status_code, response.data), (500, visible))
        self.as_user('admin@datatest.com')
        self.assertEqual(self.break_the_summary().data, {**visible, 'cause': 'OperationalError: host 10.0.0.1 is down'})

    def test_if_the_session_cannot_be_read_the_error_is_still_reported(self):
        with patch('inventario.autenticacion.SessionModel.objects.select_related', side_effect=OperationalError('x')):
            with self.assertLogs('django.request', 'ERROR'):
                response = self.client.get('/api/auth/me/', headers={'Authorization': 'Token t'})
        self.assertEqual((response.status_code, response.data['code']), (500, 'unexpected_error'))
        self.assertNotIn('cause', response.data)

    def test_a_missing_record_does_not_name_internal_classes(self):
        self.as_user('admin@datatest.com')
        for method, url in (('get', '/api/productos/999/'), ('post', '/api/copias/999/restaurar/')):
            response = getattr(self.client, method)(url)
            self.assertEqual(response.status_code, 404)
            self.assertEqual(response.data['detail'], 'Ese registro no existe o ya se eliminó.')

    def test_the_errors_of_a_form_keep_their_shape(self):
        self.as_user('admin@datatest.com')
        response = self.client.post('/api/empresas/', {'nit': '1'}, format='json')
        self.assertEqual(set(response.data), {'nombre', 'direccion', 'telefono'})

    @override_settings(CACHES=CON_CACHE)
    def test_too_many_attempts_says_how_long_to_wait(self):
        cache.clear()
        for _ in range(10):
            self.assertEqual(self.login(correo='a@b.co', password='x').data['code'], 'invalid_credentials')
        response = self.login(correo='a@b.co', password='x')
        self.assertEqual((response.status_code, response.data['detail']), (429, 'Demasiados intentos. Espera 1 min.'))
        cache.clear()

    def test_the_daily_limit_says_which_one_was_reached(self):
        self.as_user('externo@datatest.com')
        limits = {'ia': {'equipo': 1, 'ip': 2, 'total': 3}}
        uses = [
            ('a', '1', 200, None),
            ('a', '1', 429, 'este equipo ya se hicieron los 1'),
            ('b', '1', 200, None),
            ('c', '1', 429, 'tu red ya se hicieron los 2'),
            ('c', '2', 200, None),
            ('d', '3', 429, 'todos los usuarios ya se hicieron los 3'),
        ]
        with self.settings(LIMITES_USO=limits, INTERNAL_API_KEY='k'):
            for device, ip, status_code, reason in uses:
                body = {'equipo': device, 'ip': ip}
                response = self.client.post('/api/uso/ia/', body, format='json', headers={'X-Clave-Interna': 'k'})
                self.assertEqual(response.status_code, status_code)
                if reason:
                    self.assertIn(reason, response.data['detail'])
            response = self.client.post('/api/uso/ia/', {}, format='json', headers={'X-Clave-Interna': 'otra'})
        self.assertEqual(response.data['detail'], 'Django no reconoció la clave interna de FastAPI.')
