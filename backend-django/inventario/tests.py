from init_db import setup_users
from rest_framework.test import APITestCase

from .models import EmpresaModel, ProductoModel, UsuarioModel

EMPRESA = {'nit': '900-1', 'nombre': 'Datasoft', 'direccion': 'Calle 1', 'telefono': '555-5555'}


def datos_producto(**cambios):
    return {
        'codigo': 'P-1',
        'nombre': 'Portátil',
        'caracteristicas': '16GB RAM',
        'precios': {'USD': 350.0, 'COP': 1400000.0},
        'cantidad': 5,
        'empresa': EMPRESA['nit'],
        **cambios,
    }


class ApiTestCase(APITestCase):
    """Parte de los dos usuarios de demostración que crea init_db.py."""

    @classmethod
    def setUpTestData(cls):
        setup_users()

    def iniciar_sesion(self, correo, password='password123'):
        respuesta = self.client.post('/api/auth/login/', {'correo': correo, 'password': password}, format='json')
        self.assertEqual(respuesta.status_code, 200, respuesta.content)
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {respuesta.data["token"]}')
        return respuesta.data


class AutenticacionTests(ApiTestCase):
    def test_health(self):
        self.assertEqual(self.client.get('/api/health/').json(), {'status': 'healthy'})

    def test_usuarios_de_demostracion_pueden_entrar(self):
        self.assertEqual(self.iniciar_sesion('admin@datatest.com')['rol'], 'Administrador')
        self.assertEqual(self.iniciar_sesion('externo@datatest.com')['rol'], 'Externo')

    def test_setup_users_no_duplica(self):
        setup_users()
        self.assertEqual(UsuarioModel.objects.count(), 2)

    def test_login_normaliza_el_correo(self):
        self.iniciar_sesion('  ADMIN@datatest.com ')

    def test_login_rechaza_password_incorrecta(self):
        respuesta = self.client.post(
            '/api/auth/login/', {'correo': 'admin@datatest.com', 'password': 'incorrecta'}, format='json'
        )
        self.assertEqual(respuesta.status_code, 400)
        self.assertNotIn('token', respuesta.data)

    def test_perfil_requiere_token(self):
        self.assertEqual(self.client.get('/api/auth/me/').status_code, 401)
        self.iniciar_sesion('externo@datatest.com')
        self.assertEqual(self.client.get('/api/auth/me/').data, {'correo': 'externo@datatest.com', 'rol': 'Externo'})

    def test_registro_cifra_y_no_devuelve_la_password(self):
        respuesta = self.client.post(
            '/api/auth/register/', {'correo': 'nuevo@datatest.com', 'password': 'clave-larga-1'}, format='json'
        )
        self.assertEqual(respuesta.status_code, 201)
        self.assertNotIn('clave-larga-1', respuesta.content.decode())
        usuario = UsuarioModel.objects.get(correo='nuevo@datatest.com')
        self.assertEqual(usuario.rol, 'Externo')
        self.assertNotEqual(usuario.password, 'clave-larga-1')
        self.assertTrue(usuario.check_password('clave-larga-1'))


class PermisosTests(ApiTestCase):
    def setUp(self):
        self.empresa = EmpresaModel.objects.create(**EMPRESA)

    def assert_solo_lectura(self, estado):
        url = f'/api/empresas/{self.empresa.nit}/'
        self.assertEqual(self.client.get('/api/empresas/').status_code, 200)
        self.assertEqual(self.client.get('/api/productos/').status_code, 200)
        nueva = {**EMPRESA, 'nit': '900-2'}
        self.assertEqual(self.client.post('/api/empresas/', nueva, format='json').status_code, estado)
        self.assertEqual(self.client.put(url, EMPRESA, format='json').status_code, estado)
        self.assertEqual(self.client.delete(url).status_code, estado)
        self.assertEqual(self.client.post('/api/productos/', datos_producto(), format='json').status_code, estado)
        self.assertEqual(EmpresaModel.objects.count(), 1)
        self.assertEqual(ProductoModel.objects.count(), 0)

    def test_anonimo_solo_puede_leer(self):
        self.assert_solo_lectura(401)

    def test_externo_solo_puede_leer(self):
        self.iniciar_sesion('externo@datatest.com')
        self.assert_solo_lectura(403)


class InventarioTests(ApiTestCase):
    def setUp(self):
        self.iniciar_sesion('admin@datatest.com')

    def crear_empresa(self):
        respuesta = self.client.post('/api/empresas/', EMPRESA, format='json')
        self.assertEqual(respuesta.status_code, 201, respuesta.content)

    def test_crear_editar_y_eliminar(self):
        self.crear_empresa()
        respuesta = self.client.post('/api/productos/', datos_producto(), format='json')
        self.assertEqual(respuesta.status_code, 201, respuesta.content)
        self.assertEqual(respuesta.data['empresa_detalle']['nombre'], 'Datasoft')
        self.assertEqual(respuesta.data['precios'], {'USD': 350.0, 'COP': 1400000.0})

        url = f'/api/productos/{respuesta.data["id"]}/'
        self.assertEqual(self.client.put(url, datos_producto(cantidad=9), format='json').data['cantidad'], 9)

        # Eliminar la empresa elimina también sus productos
        self.assertEqual(self.client.delete(f'/api/empresas/{EMPRESA["nit"]}/').status_code, 204)
        self.assertEqual(ProductoModel.objects.count(), 0)

    def test_el_dominio_rechaza_nombre_de_empresa_corto(self):
        respuesta = self.client.post('/api/empresas/', {**EMPRESA, 'nombre': 'D'}, format='json')
        self.assertEqual(respuesta.status_code, 400)
        self.assertEqual(respuesta.data['error'], 'Validación de Dominio fallida')

    def test_rechaza_cantidad_negativa(self):
        self.crear_empresa()
        respuesta = self.client.post('/api/productos/', datos_producto(cantidad=-1), format='json')
        self.assertEqual(respuesta.status_code, 400)
        self.assertIn('cantidad', respuesta.data)

    def test_rechaza_codigo_de_producto_repetido(self):
        self.crear_empresa()
        self.client.post('/api/productos/', datos_producto(), format='json')
        respuesta = self.client.post('/api/productos/', datos_producto(), format='json')
        self.assertEqual(respuesta.status_code, 400)
        self.assertIn('codigo', respuesta.data)
