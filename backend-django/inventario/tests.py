import os
from datetime import date
from importlib import import_module
from unittest.mock import patch

from django.apps import apps
from django.test import override_settings
from init_db import setup_users
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase

from .copias import crear_copia
from .models import CopiaSeguridadModel, EmpresaModel, ProductoModel, UsoServicioModel, UsuarioModel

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
