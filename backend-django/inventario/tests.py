import json
import logging
import os
from datetime import date, timedelta
from importlib import import_module
from unittest.mock import patch

from core.request_logging import JSONFormatter
from django.apps import apps
from django.conf import settings
from django.contrib.auth.hashers import make_password
from django.core.cache import cache
from django.db import connection
from django.test import override_settings
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from domain.auditoria import SEAL_ALERT, Bloque, cadena_es_valida, calcular_hash
from init_db import setup_users
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase

from .copias import crear_copia, restaurar
from .models import (
    AuditSealModel,
    BloqueAuditoriaModel,
    CopiaSeguridadModel,
    EmpresaModel,
    ProductoModel,
    SessionModel,
    UsoServicioModel,
    UsuarioModel,
)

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


SIN_CACHE = {'default': {'BACKEND': 'django.core.cache.backends.dummy.DummyCache'}}
CON_CACHE = settings.CACHES


@override_settings(CACHES=SIN_CACHE)  # Sin caché no hay límite de intentos por IP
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

    def test_an_old_password_still_works_and_is_upgraded(self):
        user = UsuarioModel.objects.get(correo='externo@datatest.com')
        user.password = make_password(CLAVES[user.correo], hasher='pbkdf2_sha256')
        user.save()
        for _ in range(2):
            self.iniciar_sesion(user.correo)
            user.refresh_from_db()
            self.assertTrue(user.password.startswith('argon2$argon2id$v=19$m=19456,t=2,p=1$'))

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

    def test_registrarse_como_administrador_no_da_control_total(self):
        respuesta = self.client.post(
            '/api/auth/register/',
            {'correo': 'visitante@datatest.com', 'password': 'clave-larga-1', 'rol': 'Administrador', 'is_admin': True},
            format='json',
        )
        self.assertEqual(respuesta.status_code, 201)
        visitante = UsuarioModel.objects.get(correo='visitante@datatest.com')
        self.assertEqual(visitante.rol, 'Administrador')
        self.assertFalse(visitante.is_admin)
        self.assertFalse(self.login(correo=visitante.correo, password='clave-larga-1').data['es_principal'])

    def test_perfil_requiere_token(self):
        self.assertEqual(self.client.get('/api/auth/me/').status_code, 401)
        self.iniciar_sesion('externo@datatest.com')
        profile = {'correo': 'externo@datatest.com', 'rol': 'Externo', 'es_principal': False}
        self.assertEqual(self.client.get('/api/auth/me/').data, profile)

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

    def test_the_password_can_be_changed_on_purpose_and_ends_the_sessions(self):
        self.iniciar_sesion('admin@datatest.com')
        with patch.dict(os.environ, ADMIN_PASSWORD_RESET='true'):
            self.configurar('clave-nueva')
        self.assertTrue(self.admin.check_password('clave-nueva'))
        self.assertEqual(self.client.get('/api/auth/me/').status_code, 401)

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
        self.assertEqual(respuesta.data, {'nombre': ['El nombre debe tener al menos 2 caracteres']})

    def test_company_with_dots_in_nit_can_be_edited_and_deleted(self):
        company = {**EMPRESA, 'nit': '900.123.456-1'}
        url = '/api/empresas/900.123.456-1/'
        self.assertEqual(self.client.post('/api/empresas/', company, format='json').status_code, 201)
        response = self.client.put(url, {**company, 'nombre': 'Nuevo nombre'}, format='json')
        self.assertEqual((response.status_code, response.data['nombre']), (200, 'Nuevo nombre'))
        self.assertEqual(self.client.delete(url).status_code, 204)

    def test_rejects_a_nit_that_would_not_work_in_the_url(self):
        for nit in ('900/1', '..', '-'):
            with self.subTest(nit=nit):
                response = self.client.post('/api/empresas/', {**EMPRESA, 'nit': nit}, format='json')
                self.assertEqual(response.status_code, 400)
                self.assertIn('El NIT debe tener', response.data['nit'][0])

    def test_a_company_can_be_partially_updated(self):
        self.crear_empresa()
        response = self.client.patch('/api/empresas/900-1/', {'telefono': '300'}, format='json')
        self.assertEqual((response.status_code, response.data['telefono']), (200, '300'))
        self.assertEqual(self.client.patch('/api/empresas/900-1/', {'nombre': 'D'}, format='json').status_code, 400)

    def test_lists_are_alphabetical_and_editing_does_not_move_a_record(self):
        for nit, nombre in (('3', 'Zeta'), ('2', 'alfa'), ('4', 'Beta'), ('1', 'Alfa')):
            company = EmpresaModel.objects.create(nit=nit, nombre=nombre, direccion='-', telefono='-')
            for codigo in ('b', 'A', 'C'):
                ProductoModel.objects.create(codigo=f'{codigo}-{nit}', nombre='-', empresa=company)

        def listed(url, field):
            return [record[field] for record in self.client.get(url).data]

        # Upper and lower case count as the same letter
        companies = ['1', '2', '4', '3']
        products = ['A-1', 'A-2', 'b-1', 'b-2', 'C-1', 'C-2', 'A-4', 'b-4', 'C-4', 'A-3', 'b-3', 'C-3']
        self.assertEqual(listed('/api/empresas/', 'nit'), companies)
        self.assertEqual(listed('/api/productos/', 'codigo'), products)

        # PostgreSQL usually moves an updated row to the end when no order is requested
        EmpresaModel.objects.filter(nit='1').update(telefono='300')
        ProductoModel.objects.filter(codigo='A-1').update(cantidad=9)
        self.assertEqual(listed('/api/empresas/', 'nit'), companies)
        self.assertEqual(listed('/api/productos/', 'codigo'), products)

    def test_changing_the_nit_does_not_create_a_second_company(self):
        self.crear_empresa()
        response = self.client.put('/api/empresas/900-1/', {**EMPRESA, 'nit': '900-2'}, format='json')
        self.assertEqual((response.status_code, response.data), (400, {'nit': ['El NIT no se puede cambiar.']}))
        self.assertEqual(EmpresaModel.objects.get().nit, '900-1')

    def test_a_body_that_is_not_an_object_is_a_400(self):
        for url in ('/api/empresas/', '/api/productos/'):
            for body in ([1], 'text', 5):
                with self.subTest(url=url, body=body):
                    self.assertEqual(self.client.post(url, body, format='json').status_code, 400)

    def test_rejects_prices_that_would_break_the_pages(self):
        self.crear_empresa()
        product_url = (
            f'/api/productos/{self.client.post("/api/productos/", datos_producto(), format="json").data["id"]}/'
        )
        invalid = [
            {'USD': None},
            {'USD': 'abc'},
            {'USD': '5'},
            {'USD': True},
            {'USD': -1},
            {'USD': 10**400},
            {'USD': [1]},
            {'BTC': 1},
            {'USD': 1, 'COP': None},
            {},
            [1],
            'text',
            None,
        ]
        for precios in invalid:
            with self.subTest(precios=precios):
                product = datos_producto(codigo='P-2', precios=precios)
                response = self.client.post('/api/productos/', product, format='json')
                self.assertEqual((response.status_code, list(response.data)), (400, ['precios']))
                self.assertEqual(self.client.patch(product_url, {'precios': precios}, format='json').status_code, 400)

        without_prices = datos_producto(codigo='P-2')
        del without_prices['precios']
        response = self.client.post('/api/productos/', without_prices, format='json')
        self.assertEqual((response.status_code, list(response.data)), (400, ['precios']))
        # Infinity is not valid JSON, but Python parses an overflowing number as infinite
        body = json.dumps(datos_producto(codigo='P-2', precios={'USD': 0})).replace('"USD": 0', '"USD": 1e999')
        response = self.client.post('/api/productos/', body, content_type='application/json')
        self.assertEqual(response.status_code, 400)
        self.assertEqual(ProductoModel.objects.get().precios, {'USD': 350.0, 'COP': 1400000.0})

    def test_rejects_a_description_that_is_too_long(self):
        self.crear_empresa()
        for length, expected in ((5000, 201), (5001, 400)):
            product = datos_producto(codigo=f'P-{length}', caracteristicas='x' * length)
            self.assertEqual(self.client.post('/api/productos/', product, format='json').status_code, expected)

    def test_summary_counts_the_records(self):
        self.crear_empresa()
        self.client.post('/api/productos/', datos_producto(), format='json')
        self.assertEqual(self.client.get('/api/summary/').data, {'empresas': 1, 'productos': 1})
        self.client.credentials()
        self.assertEqual(self.client.get('/api/summary/').status_code, 401)

    def test_accepts_a_price_of_zero(self):
        self.crear_empresa()
        response = self.client.post('/api/productos/', datos_producto(precios={'COP': 0}), format='json')
        self.assertEqual((response.status_code, response.data['precios']), (201, {'COP': 0}))

    def test_a_product_can_be_partially_updated(self):
        self.crear_empresa()
        product = self.client.post('/api/productos/', datos_producto(), format='json').data
        response = self.client.patch(f'/api/productos/{product["id"]}/', {'cantidad': 1}, format='json')
        self.assertEqual((response.status_code, response.data), (200, {**product, 'cantidad': 1}))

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
        self.assertEqual(respuesta.data, {'codigo': ['Ya existe un producto con este código.']})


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


class DatosPropiosTests(ApiTestCase):
    """Dos administradores registrados y los datos de la cuenta principal."""

    def setUp(self):
        self.ana = UsuarioModel.objects.create_user('ana@datatest.com', 'x', rol='Administrador')
        self.luis = UsuarioModel.objects.create_user('luis@datatest.com', 'x', rol='Administrador')
        self.principal = UsuarioModel.objects.get(correo='admin@datatest.com')
        # Como los datos que ya existían: sin creador
        self.antigua = EmpresaModel.objects.create(nit='1', nombre='Antigua', direccion='-', telefono='-')
        self.producto_antiguo = ProductoModel.objects.create(codigo='A-1', nombre='Antiguo', empresa=self.antigua)

    def como(self, usuario):
        self.client = self.client_class()
        if usuario:
            self.client.force_authenticate(usuario)

    def crear(self, usuario, nit='900-1', codigo='P-1'):
        self.como(usuario)
        empresa = self.client.post('/api/empresas/', {**EMPRESA, 'nit': nit}, format='json')
        self.assertEqual(empresa.status_code, 201, empresa.content)
        producto = self.client.post('/api/productos/', datos_producto(empresa=nit, codigo=codigo), format='json')
        self.assertEqual(producto.status_code, 201, producto.content)
        return f'/api/empresas/{nit}/', f'/api/productos/{producto.data["id"]}/'

    def intentar_cambiar(self, url_empresa, url_producto):
        nit = url_empresa.split('/')[-2]
        return {
            self.client.put(url_empresa, {**EMPRESA, 'nit': nit}, format='json').status_code,
            self.client.patch(url_producto, {'cantidad': 1}, format='json').status_code,
            self.client.delete(url_producto).status_code,
            self.client.delete(url_empresa).status_code,
        }

    def test_gestiona_lo_que_creo(self):
        self.assertEqual(self.intentar_cambiar(*self.crear(self.ana)), {200, 204})

    def test_no_puede_tocar_lo_de_otros_ni_lo_antiguo(self):
        urls = self.crear(self.ana)
        antiguas = f'/api/empresas/{self.antigua.nit}/', f'/api/productos/{self.producto_antiguo.pk}/'
        self.como(self.luis)
        self.assertEqual(self.intentar_cambiar(*urls), {403})
        self.assertEqual(self.intentar_cambiar(*antiguas), {403})
        self.assertEqual((EmpresaModel.objects.count(), ProductoModel.objects.count()), (2, 2))

    def test_la_cuenta_principal_gestiona_todo(self):
        urls = self.crear(self.ana)
        self.como(self.principal)
        self.assertEqual(self.intentar_cambiar(*urls), {200, 204})

    def test_un_externo_no_gestiona_ni_lo_que_creo_cuando_era_administrador(self):
        urls = self.crear(self.ana)
        self.ana.rol = 'Externo'
        self.ana.save()
        self.assertEqual(self.intentar_cambiar(*urls), {403})

    def test_indica_a_cada_quien_lo_suyo_sin_revelar_el_creador(self):
        self.crear(self.ana)
        esperado = {
            self.ana: (True, True),
            self.luis: (False, False),
            self.principal: (False, True),
            None: (False, False),
        }
        for usuario, marcas in esperado.items():
            self.como(usuario)
            for url in ('/api/empresas/900-1/', f'/api/productos/{ProductoModel.objects.get(codigo="P-1").pk}/'):
                with self.subTest(usuario=usuario, url=url):
                    datos = self.client.get(url).data
                    self.assertEqual((datos['es_propio'], datos['puede_editar']), marcas)
                    self.assertNotIn('ana@datatest.com', str(datos))

    def test_no_puede_atribuirse_ni_ceder_un_registro(self):
        self.como(self.luis)
        datos = {**EMPRESA, 'creado_por': self.principal.pk, 'es_propio': False}
        self.client.post('/api/empresas/', datos, format='json')
        self.client.put('/api/empresas/900-1/', datos, format='json')
        self.assertEqual(EmpresaModel.objects.get(nit='900-1').creado_por, self.luis)

    def test_no_puede_sobrescribir_otra_empresa_cambiando_el_nit(self):
        url, _ = self.crear(self.luis)
        self.client.put(url, {**EMPRESA, 'nit': self.antigua.nit}, format='json')
        self.antigua.refresh_from_db()
        self.assertEqual((self.antigua.nombre, self.antigua.creado_por), ('Antigua', None))

    def test_eliminar_una_empresa_no_arrastra_productos_ajenos(self):
        url, _ = self.crear(self.ana)
        self.como(self.luis)
        ajeno = self.client.post('/api/productos/', datos_producto(codigo='P-LUIS'), format='json')
        self.assertEqual(ajeno.status_code, 201)
        self.como(self.ana)
        respuesta = self.client.delete(url)
        self.assertEqual(respuesta.status_code, 403)
        self.assertIn('otras personas', respuesta.data['detail'])
        self.assertEqual(ProductoModel.objects.count(), 3)

    @override_settings(MAX_RECORDS_PER_USER={**settings.MAX_RECORDS_PER_USER, 'empresas': 1, 'productos': 2})
    def test_each_administrator_has_a_limit_of_records(self):
        def create(user, number):
            self.como(user)
            company = self.client.post('/api/empresas/', {**EMPRESA, 'nit': f'9-{number}'}, format='json')
            product = datos_producto(codigo=f'L-{number}', empresa=self.antigua.nit)
            return company, self.client.post('/api/productos/', product, format='json')

        self.assertEqual([r.status_code for r in create(self.ana, 1)], [201, 201])
        company, product = create(self.ana, 2)
        self.assertEqual((company.status_code, product.status_code), (403, 201))
        self.assertIn('máximo de 1 empresas', company.data['detail'])
        self.assertEqual(create(self.ana, 3)[1].status_code, 403)

        # Deleting makes room again, and the limit of one account does not affect the others
        self.client.delete(f'/api/productos/{product.data["id"]}/')
        self.assertEqual(create(self.ana, 4)[1].status_code, 201)
        self.assertEqual([r.status_code for r in create(self.luis, 5)], [201, 201])
        for number in (6, 7, 8):
            self.assertEqual([r.status_code for r in create(self.principal, number)], [201, 201])

    def test_eliminar_la_cuenta_conserva_sus_datos(self):
        self.crear(self.ana)
        self.ana.delete()
        self.assertIsNone(EmpresaModel.objects.get(nit='900-1').creado_por)


class CopiasDeSeguridadTests(ApiTestCase):
    def setUp(self):
        self.ana = UsuarioModel.objects.create_user('ana@datatest.com', 'x', rol='Administrador')
        self.empresa = EmpresaModel.objects.create(**EMPRESA, creado_por=self.ana)
        self.producto = ProductoModel.objects.create(
            codigo='P-1', nombre='Portátil', precios={'USD': 350.5}, cantidad=5, empresa=self.empresa
        )

    def diaria(self):
        return self.client.post('/api/copias/diaria/')

    def restaurar(self, copia=None):
        copia = copia or CopiaSeguridadModel.objects.get(tipo='diaria')
        self.client.force_authenticate(UsuarioModel.objects.get(correo='admin@datatest.com'))
        respuesta = self.client.post(f'/api/copias/{copia.pk}/restaurar/')
        self.assertEqual(respuesta.status_code, 200, respuesta.content)
        return respuesta.data['omitidos']

    def test_una_sola_copia_por_dia_y_sin_exponer_datos(self):
        primera = self.diaria()
        self.assertEqual((primera.status_code, primera.data), (201, {'estado': 'creada'}))
        self.assertEqual(self.diaria().data, {'estado': 'ya existía'})
        self.assertEqual(CopiaSeguridadModel.objects.count(), 1)

    def test_recupera_un_borrado_total(self):
        self.diaria()
        EmpresaModel.objects.all().delete()
        self.assertEqual(self.restaurar(), [])
        producto = ProductoModel.objects.get()
        self.assertEqual(
            (producto.pk, producto.codigo, producto.precios, producto.cantidad, producto.empresa.nombre),
            (self.producto.pk, 'P-1', {'USD': 350.5}, 5, EMPRESA['nombre']),
        )
        self.assertEqual(producto.empresa.creado_por, self.ana)

    def test_deshace_cambios_y_conserva_lo_creado_despues(self):
        self.diaria()
        ProductoModel.objects.update(cantidad=0, codigo='CAMBIADO')
        ProductoModel.objects.create(codigo='NUEVO', nombre='Nuevo', empresa=self.empresa)
        self.restaurar()
        self.assertEqual(set(ProductoModel.objects.values_list('codigo', 'cantidad')), {('P-1', 5), ('NUEVO', 0)})

    def test_se_puede_deshacer_una_restauracion(self):
        self.diaria()
        EmpresaModel.objects.update(nombre='Cambio posterior')
        self.restaurar()
        self.restaurar(CopiaSeguridadModel.objects.filter(tipo='previa').earliest('creada'))
        self.assertEqual(EmpresaModel.objects.get().nombre, 'Cambio posterior')

    def test_omite_un_codigo_que_ya_usa_otro_producto(self):
        self.diaria()
        self.producto.delete()
        ProductoModel.objects.create(codigo='P-1', nombre='Otro', empresa=self.empresa)
        self.assertEqual(self.restaurar(), ['P-1'])
        self.assertEqual(ProductoModel.objects.get().nombre, 'Otro')

    def test_two_products_that_swapped_codes_recover_theirs(self):
        other = ProductoModel.objects.create(codigo='P-2', nombre='Otro', empresa=self.empresa)
        self.diaria()
        ProductoModel.objects.filter(pk=self.producto.pk).update(codigo='temporal')
        ProductoModel.objects.filter(pk=other.pk).update(codigo='P-1')
        ProductoModel.objects.filter(pk=self.producto.pk).update(codigo='P-2')
        self.assertEqual(self.restaurar(), [])
        self.assertEqual(
            dict(ProductoModel.objects.values_list('pk', 'codigo')), {self.producto.pk: 'P-1', other.pk: 'P-2'}
        )

    def test_a_skipped_product_can_block_another_one(self):
        other = ProductoModel.objects.create(codigo='P-2', nombre='Otro', empresa=self.empresa)
        self.diaria()
        other.delete()
        ProductoModel.objects.filter(pk=self.producto.pk).update(codigo='P-2')
        ProductoModel.objects.create(codigo='P-1', nombre='Nuevo', empresa=self.empresa)
        self.assertEqual(sorted(self.restaurar()), ['P-1', 'P-2'])
        self.assertEqual(
            set(ProductoModel.objects.values_list('codigo', 'nombre')), {('P-1', 'Nuevo'), ('P-2', 'Portátil')}
        )

    def test_the_number_of_queries_does_not_grow_with_the_inventory(self):
        def count_queries():
            CopiaSeguridadModel.objects.all().delete()
            copia = crear_copia('diaria')
            with CaptureQueriesContext(connection) as queries:
                restaurar(copia, self.ana)
            return len(queries)

        few = count_queries()
        ProductoModel.objects.bulk_create(
            ProductoModel(codigo=f'M-{n}', nombre='n', precios={'USD': n}, empresa=self.empresa) for n in range(300)
        )
        self.assertLessEqual(count_queries(), few)

    def test_restaura_aunque_ya_no_exista_quien_lo_creo(self):
        self.diaria()
        EmpresaModel.objects.all().delete()
        self.ana.delete()
        self.restaurar()
        self.assertIsNone(EmpresaModel.objects.get().creado_por)

    def test_conserva_14_diarias_y_no_guarda_copias_vacias(self):
        for dia in range(1, 21):
            with patch('inventario.copias.timezone.localdate', return_value=date(2026, 1, dia)):
                crear_copia('diaria')
        fechas = CopiaSeguridadModel.objects.values_list('fecha', flat=True)
        self.assertEqual((len(fechas), min(fechas)), (14, date(2026, 1, 7)))

        EmpresaModel.objects.all().delete()
        self.assertEqual(self.diaria().data, {'estado': 'inventario vacío'})
        self.assertEqual(CopiaSeguridadModel.objects.count(), 14)

    def test_solo_la_cuenta_principal_ve_y_restaura(self):
        self.diaria()
        url = f'/api/copias/{CopiaSeguridadModel.objects.get().pk}/restaurar/'
        self.assertEqual((self.client.get('/api/copias/').status_code, self.client.post(url).status_code), (401, 401))
        self.client.force_authenticate(self.ana)
        self.assertEqual((self.client.get('/api/copias/').status_code, self.client.post(url).status_code), (403, 403))
        self.client.force_authenticate(UsuarioModel.objects.get(correo='admin@datatest.com'))
        [copia] = self.client.get('/api/copias/').data
        self.assertEqual((copia['tipo'], copia['total_empresas'], copia['total_productos']), ('Diaria', 1, 1))


class SesionTests(ApiTestCase):
    def is_accepted(self, token):
        response = self.client_class().get('/api/auth/me/', headers={'Authorization': f'Token {token}'})
        return response.status_code == 200

    def test_a_session_expires(self):
        token = self.iniciar_sesion('externo@datatest.com')['token']
        for days, accepted in ((6, True), (8, False)):
            SessionModel.objects.update(created=timezone.now() - timedelta(days=days))
            self.assertEqual(self.is_accepted(token), accepted)

        # Logging in again also cleans up the expired one
        self.iniciar_sesion('externo@datatest.com')
        self.assertEqual(SessionModel.objects.count(), 1)

    def test_logging_out_only_ends_the_session_of_that_device(self):
        phone = self.iniciar_sesion('externo@datatest.com')['token']
        laptop = self.iniciar_sesion('externo@datatest.com')['token']
        self.assertEqual(self.client.post('/api/auth/logout/').status_code, 204)
        self.assertEqual((self.is_accepted(phone), self.is_accepted(laptop)), (True, False))
        self.client.credentials()
        self.assertEqual(self.client.post('/api/auth/logout/').status_code, 401)

    def test_does_not_store_the_token(self):
        token = self.iniciar_sesion('externo@datatest.com')['token']
        self.assertNotIn(token, str(SessionModel.objects.values()))

    def test_an_inactive_account_cannot_continue(self):
        token = self.iniciar_sesion('externo@datatest.com')['token']
        UsuarioModel.objects.filter(correo='externo@datatest.com').update(is_active=False)
        self.assertFalse(self.is_accepted(token))

    def test_the_migration_keeps_the_open_sessions(self):
        user = UsuarioModel.objects.get(correo='externo@datatest.com')
        token = Token.objects.create(user=user)
        Token.objects.update(created=timezone.now() - timedelta(days=5))
        import_module('inventario.migrations.0010_sessions').keep_open_sessions(apps, None)
        self.assertTrue(self.is_accepted(token.key))
        self.assertFalse(Token.objects.exists())
        self.assertLess(SessionModel.objects.get().created, timezone.now() - timedelta(days=4))

    @override_settings(CACHES=CON_CACHE)
    def test_limita_los_intentos_de_login_por_ip(self):
        cache.clear()
        self.addCleanup(cache.clear)

        def intentar(ip):
            return self.client.post(
                '/api/auth/login/',
                {'correo': 'admin@datatest.com', 'password': 'x'},
                format='json',
                # Cambiar X-Forwarded-For no sirve para saltarse el límite
                headers={'CF-Connecting-IP': ip, 'X-Forwarded-For': f'9.9.9.{len(estados)}'},
            ).status_code

        estados = []
        for _ in range(11):
            estados.append(intentar('1.1.1.1'))
        self.assertEqual(estados, [400] * 10 + [429])
        self.assertEqual(intentar('2.2.2.2'), 400)

    @override_settings(CACHES=CON_CACHE)
    def test_limita_las_cuentas_nuevas_por_ip(self):
        cache.clear()
        self.addCleanup(cache.clear)
        estados = [
            self.client.post(
                '/api/auth/register/', {'correo': f'u{n}@x.com', 'password': 'clave-larga-1'}, format='json'
            ).status_code
            for n in range(11)
        ]
        self.assertEqual(estados, [201] * 10 + [429])


class RegistroTests(ApiTestCase):
    def registrar(self, correo='Juan.Perez@X.com', password='clave-larga-1'):
        return self.client.post('/api/auth/register/', {'correo': correo, 'password': password}, format='json')

    def test_un_correo_con_mayusculas_puede_entrar(self):
        self.assertEqual(self.registrar().status_code, 201)
        for correo in ('Juan.Perez@X.com', 'juan.perez@x.com'):
            self.assertEqual(self.login(correo=correo, password='clave-larga-1').status_code, 200)

    def test_no_permite_repetir_un_correo_cambiando_mayusculas(self):
        self.registrar()
        respuesta = self.registrar(correo='JUAN.PEREZ@x.com')
        self.assertEqual(respuesta.status_code, 400)
        self.assertEqual(respuesta.data['correo'], ['Ya existe una cuenta con este correo.'])

    def test_rechaza_contrasenas_debiles(self):
        for password in ('corta1', 'password123', '1234567890', 'juan.perez'):
            with self.subTest(password=password):
                respuesta = self.registrar(password=password)
                self.assertEqual(respuesta.status_code, 400)
                self.assertIn('contraseña', str(respuesta.data['password']).lower())

    def test_la_migracion_corrige_los_correos_ya_guardados(self):
        UsuarioModel.objects.create(correo='Ana@x.com')
        UsuarioModel.objects.create(correo='Repetido@x.com')
        UsuarioModel.objects.create(correo='repetido@x.com')
        migracion = import_module('inventario.migrations.0008_correos_en_minusculas')
        migracion.pasar_a_minusculas(apps, None)
        correos = set(UsuarioModel.objects.filter(correo__endswith='@x.com').values_list('correo', flat=True))
        self.assertEqual(correos, {'ana@x.com', 'Repetido@x.com', 'repetido@x.com'})


class AuditoriaTests(ApiTestCase):
    def setUp(self):
        self.iniciar_sesion('admin@datatest.com')

    def cadena(self):
        return [Bloque(**bloque) for bloque in self.client.get('/api/auditoria/').json()]

    def test_registra_cada_cambio_en_una_cadena_valida(self):
        self.client.post('/api/empresas/', EMPRESA, format='json')
        producto = self.client.post('/api/productos/', datos_producto(), format='json').data
        self.client.patch(f'/api/productos/{producto["id"]}/', {'cantidad': 1}, format='json')
        self.client.delete(f'/api/productos/{producto["id"]}/')
        self.client.put('/api/empresas/900-1/', EMPRESA, format='json')
        self.client.delete('/api/empresas/900-1/')

        cadena = self.cadena()
        self.assertEqual(
            [bloque.action for bloque in cadena],
            [
                'GENESIS',
                'CREAR_EMPRESA',
                'CREAR_PRODUCTO',
                'EDITAR_PRODUCTO',
                'ELIMINAR_PRODUCTO',
                'EDITAR_EMPRESA',
                'ELIMINAR_EMPRESA',
            ],
        )
        admin = UsuarioModel.objects.get(correo='admin@datatest.com')
        self.assertEqual(
            cadena[2].details, f"Producto Código P-1, Nombre 'Portátil', Empresa NIT 900-1 (usuario #{admin.pk})"
        )
        self.assertTrue(cadena_es_valida(cadena))

        BloqueAuditoriaModel.objects.filter(index=3).update(details='alterado')
        self.assertFalse(cadena_es_valida(self.cadena()))

    def test_detecta_un_bloque_eliminado(self):
        for nit in ('1', '2', '3'):
            self.client.post('/api/empresas/', {**EMPRESA, 'nit': nit}, format='json')
        BloqueAuditoriaModel.objects.filter(index=2).delete()
        self.assertFalse(cadena_es_valida(self.cadena()))

    def create_companies(self, *nits):
        for nit in nits:
            response = self.client.post('/api/empresas/', {**EMPRESA, 'nit': nit}, format='json')
            self.assertEqual(response.status_code, 201)

    def seal(self):
        return self.client.get('/api/auditoria/').headers['X-Audit-Seal']

    def test_the_seal_is_valid_from_the_start_and_after_each_change(self):
        self.assertEqual(self.seal(), 'valid')
        self.create_companies('1', '2')
        self.assertEqual(self.seal(), 'valid')
        self.assertNotIn(SEAL_ALERT, [block.action for block in self.cadena()])

    def test_deleting_the_last_blocks_is_detected_and_stays_on_record(self):
        self.create_companies('1', '2', '3')
        BloqueAuditoriaModel.objects.filter(index__gte=2).delete()
        self.assertTrue(cadena_es_valida(self.cadena()))  # The hashes alone do not reveal it
        self.assertEqual(self.seal(), 'invalid')

        self.create_companies('4')
        self.assertEqual(self.seal(), 'valid')
        self.assertEqual(
            [block.action for block in self.cadena()], ['GENESIS', 'CREAR_EMPRESA', SEAL_ALERT, 'CREAR_EMPRESA']
        )
        self.assertTrue(cadena_es_valida(self.cadena()))

    def test_a_chain_rewritten_with_valid_hashes_is_detected(self):
        self.create_companies('1')
        block = BloqueAuditoriaModel.objects.get(index=1)
        block.details = 'Otra cosa'
        block.hash = calcular_hash(1, block.timestamp, block.action, block.details, block.previous_hash)
        block.save()
        # Even if the seal is also updated: without the key it cannot be signed
        AuditSealModel.objects.update(hash=block.hash)
        self.assertTrue(cadena_es_valida(self.cadena()))
        self.assertEqual(self.seal(), 'invalid')

    def test_deleting_the_seal_or_the_whole_chain_is_detected(self):
        for model in (AuditSealModel, BloqueAuditoriaModel):
            with self.subTest(model=model.__name__):
                self.create_companies(f'{model.__name__}-1')
                model.objects.all().delete()
                self.assertEqual(self.seal(), 'invalid')
                self.create_companies(f'{model.__name__}-2')
                self.assertEqual(self.cadena()[-2].action, SEAL_ALERT)

    def test_the_migration_seals_the_existing_chain(self):
        self.create_companies('1')
        AuditSealModel.objects.all().delete()
        import_module('inventario.migrations.0009_audit_seal').seal_existing_chain(apps, None)
        self.assertEqual(self.seal(), 'valid')

    def test_no_registra_lo_que_se_rechaza_ni_acepta_registros_externos(self):
        self.client.post('/api/empresas/', {**EMPRESA, 'nombre': 'D'}, format='json')
        self.assertFalse(BloqueAuditoriaModel.objects.exists())
        self.assertEqual(self.client.post('/api/auditoria/', {'action': 'FALSO'}, format='json').status_code, 405)
        self.client.credentials()
        self.assertEqual(self.client.get('/api/auditoria/').status_code, 401)

    def test_si_falla_la_auditoria_no_se_guarda_el_cambio(self):
        self.client.raise_request_exception = False
        with patch('inventario.views.registrar', side_effect=RuntimeError):
            self.assertEqual(self.client.post('/api/empresas/', EMPRESA, format='json').status_code, 500)
        self.assertFalse(EmpresaModel.objects.exists())


class ErrorLoggingTests(ApiTestCase):
    def trigger_error(self, sent_id):
        self.client.raise_request_exception = False
        self.iniciar_sesion('admin@datatest.com')
        lines = []
        console = logging.getLogger('django').handlers[0]
        self.assertIsInstance(console.formatter, JSONFormatter)
        with (
            patch.object(console, 'emit', lambda record: lines.append(console.format(record))),
            patch('inventario.views.registrar', side_effect=RuntimeError('test failure')),
        ):
            response = self.client.post('/api/empresas/', EMPRESA, format='json', headers={'X-Request-ID': sent_id})
        self.assertEqual(response.status_code, 500)
        [line] = lines
        return json.loads(line), response.headers['X-Request-ID']

    def test_a_500_error_is_logged_with_its_cause_and_request_id(self):
        event, returned_id = self.trigger_error('abc-123')
        self.assertEqual((event['level'], event['request_id'], returned_id), ('ERROR', 'abc-123', 'abc-123'))
        self.assertIn('RuntimeError: test failure', event['exception'])

    def test_does_not_accept_an_arbitrary_request_id(self):
        event, returned_id = self.trigger_error('some "odd" visitor text')
        self.assertRegex(returned_id, '^[0-9a-f]{32}$')
        self.assertEqual(event['request_id'], returned_id)


class DjangoAdminTests(ApiTestCase):
    def test_the_admin_panel_is_not_exposed(self):
        # Its login form has no attempt limit
        self.assertEqual(self.client.get('/admin/login/').status_code, 404)


class HostsAndHttpsTests(ApiTestCase):
    def test_only_accepts_its_own_hosts(self):
        for host, expected in (
            ('backend-django-3dq5.onrender.com', 200),
            ('localhost:10000', 200),
            ('backend:8000', 200),
            ('malicious.example', 400),
        ):
            with self.subTest(host=host):
                self.assertEqual(self.client.get('/api/health/', headers={'Host': host}).status_code, expected)

    def test_asks_the_browser_for_https_only_in_production(self):
        header = 'Strict-Transport-Security'
        self.assertNotIn(header, self.client.get('/api/health/').headers)
        self.assertIn(header, self.client.get('/api/health/', headers={'X-Forwarded-Proto': 'https'}).headers)


class CorsTests(ApiTestCase):
    def permitido(self, origen):
        respuesta = self.client.get('/api/health/', headers={'Origin': origen})
        return respuesta.headers.get('Access-Control-Allow-Origin') == origen

    def test_solo_acepta_el_frontend(self):
        self.assertTrue(self.permitido('https://datasoft-inventory.vercel.app'))
        self.assertTrue(self.permitido('https://datasoft-inventory-git-una-rama-dev-rok.vercel.app'))
        for ajeno in ('https://otro.com', 'https://datasoft-inventory-x-dev-rok.vercel.app.otro.com'):
            self.assertFalse(self.permitido(ajeno))
