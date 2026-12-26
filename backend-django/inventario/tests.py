import os
from importlib import import_module
from unittest.mock import patch

from django.apps import apps
from django.test import override_settings
from init_db import setup_users
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase

from .models import EmpresaModel, ProductoModel, UsoServicioModel, UsuarioModel

CLAVES = {'admin@datatest.com': 'clave-admin-de-prueba', 'externo@datatest.com': 'password123'}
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
        with patch.dict(os.environ, ADMIN_PASSWORD=CLAVES['admin@datatest.com']):
            setup_users()

    def login(self, **datos):
        return self.client.post('/api/auth/login/', datos, format='json')

    def iniciar_sesion(self, correo):
        respuesta = self.login(correo=correo, password=CLAVES[correo.strip().lower()])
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
        respuesta = self.login(correo='admin@datatest.com', password='incorrecta')
        self.assertEqual(respuesta.status_code, 400)
        self.assertNotIn('token', respuesta.data)

    def test_login_incompleto_devuelve_400(self):
        for datos in ({}, {'correo': None}, {'correo': 'admin@datatest.com'}, {'password': 'x'}):
            with self.subTest(datos=datos):
                self.assertEqual(self.login(**datos).status_code, 400)

    def test_registro_publico_no_puede_crear_administradores(self):
        respuesta = self.client.post(
            '/api/auth/register/',
            {'correo': 'intruso@datatest.com', 'password': 'clave-larga-1', 'rol': 'Administrador', 'is_admin': True},
            format='json',
        )
        self.assertEqual(respuesta.status_code, 201)
        intruso = UsuarioModel.objects.get(correo='intruso@datatest.com')
        self.assertEqual(intruso.rol, 'Externo')
        self.assertFalse(intruso.is_admin)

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


class AdministradorInicialTests(ApiTestCase):
    def setUp(self):
        self.admin = UsuarioModel.objects.get(correo='admin@datatest.com')

    def configurar(self, password):
        with patch.dict(os.environ, ADMIN_PASSWORD=password):
            setup_users()
        self.admin.refresh_from_db()

    def revocar(self):
        migracion = import_module('inventario.migrations.0003_revocar_password_publica')
        migracion.revocar_password_publica(apps, None)
        self.admin.refresh_from_db()

    def usar_password_publica(self):
        self.admin.set_password('password123')
        self.admin.save()

    def test_sin_variable_no_se_crea_el_administrador(self):
        self.admin.delete()
        with patch.dict(os.environ, ADMIN_PASSWORD=''):
            setup_users()
        self.assertFalse(UsuarioModel.objects.filter(correo='admin@datatest.com').exists())

    def test_la_migracion_anula_la_password_publica_y_sus_sesiones(self):
        self.usar_password_publica()
        for usuario in UsuarioModel.objects.all():
            Token.objects.create(user=usuario)
        self.revocar()
        self.assertFalse(self.admin.has_usable_password())
        # La cuenta pública de solo lectura no se toca
        self.assertEqual(Token.objects.get().user.correo, 'externo@datatest.com')
        self.iniciar_sesion('externo@datatest.com')

    def test_la_migracion_respeta_una_password_privada(self):
        self.revocar()
        self.iniciar_sesion('admin@datatest.com')

    def test_tras_revocar_solo_vale_la_password_de_la_variable(self):
        self.usar_password_publica()
        self.revocar()
        self.configurar('')
        self.assertFalse(self.admin.has_usable_password())
        self.configurar('clave-nueva')
        self.assertTrue(self.admin.check_password('clave-nueva'))
        self.assertEqual(self.admin.rol, 'Administrador')

    def test_no_pisa_una_password_ya_configurada(self):
        self.configurar('otra-clave')
        self.assertTrue(self.admin.check_password(CLAVES['admin@datatest.com']))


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


LIMITES = {'ia': {'equipo': 2, 'ip': 3, 'total': 5}, 'correo': {'equipo': 1, 'ip': 1, 'total': 1}}


@override_settings(INTERNAL_API_KEY='clave-interna', LIMITES_USO=LIMITES)
class LimitesDeUsoTests(ApiTestCase):
    def setUp(self):
        self.iniciar_sesion('externo@datatest.com')

    def usar(self, equipo='equipo-1', ip='1.1.1.1', servicio='ia', clave='clave-interna'):
        return self.client.post(
            f'/api/uso/{servicio}/', {'equipo': equipo, 'ip': ip}, format='json', headers={'X-Clave-Interna': clave}
        )

    def test_limite_por_equipo_aunque_cambie_de_cuenta_y_de_ip(self):
        self.assertEqual(self.usar().data, {'restantes': 1})
        self.assertEqual(self.usar().data, {'restantes': 0})
        self.iniciar_sesion('admin@datatest.com')
        self.assertEqual(self.usar(ip='2.2.2.2').status_code, 429)

    def test_limite_por_ip_aunque_cambie_de_equipo(self):
        estados = [self.usar(equipo=f'equipo-{n}').status_code for n in range(4)]
        self.assertEqual(estados, [200, 200, 200, 429])

    def test_limite_total(self):
        estados = [self.usar(equipo=f'equipo-{n}', ip=f'1.1.1.{n}').status_code for n in range(6)]
        self.assertEqual(estados, [200] * 5 + [429])

    def test_un_intento_rechazado_no_gasta_la_cuota_de_los_demas(self):
        for _ in range(10):
            self.usar()
        self.assertEqual(UsoServicioModel.objects.get(clave='total').cantidad, 2)

    def test_sin_equipo_se_cuenta_por_ip(self):
        self.assertEqual([self.usar(equipo='').status_code for _ in range(3)], [200, 200, 429])

    def test_cada_servicio_y_cada_dia_se_cuentan_aparte(self):
        self.usar()
        self.usar()
        self.assertEqual(self.usar(servicio='correo').status_code, 200)
        UsoServicioModel.objects.update(fecha='2020-01-01')
        self.assertEqual(self.usar().status_code, 200)
        self.assertFalse(UsoServicioModel.objects.filter(fecha='2020-01-01').exists())

    def test_no_guarda_la_ip_ni_el_equipo(self):
        self.usar()
        claves = ' '.join(UsoServicioModel.objects.values_list('clave', flat=True))
        self.assertNotIn('1.1.1.1', claves)
        self.assertNotIn('equipo-1', claves)

    def test_exige_la_clave_interna_y_una_sesion(self):
        self.assertEqual(self.usar(clave='otra').status_code, 403)
        with override_settings(INTERNAL_API_KEY=''):
            self.assertEqual(self.usar(clave='').status_code, 403)
        self.client.credentials()
        self.assertEqual(self.usar().status_code, 401)
        self.assertFalse(UsoServicioModel.objects.exists())
