import json
from datetime import date, timedelta

from domain.auditoria import Bloque, cadena_es_valida
from domain.entities import Empresa, Producto

from .auditoria import CAMPOS, seal_matches
from .demo import ACTION, CATALOG, HISTORY_DAYS, build_history, expected_sales, load_demo
from .models import BloqueAuditoriaModel, EmpresaModel, MovimientoModel, ProductoModel, UsuarioModel
from .tests import EMPRESA, ApiTestCase

TODAY = date(2026, 12, 29)
LAST_DAY = TODAY - timedelta(days=1)


class DemoDataTests(ApiTestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.loaded = load_demo(TODAY)
        cls.catalog = json.loads(CATALOG.read_text(encoding='utf-8'))

    def with_pattern(self, *patterns):
        return [product for product in self.catalog['products'] if product['pattern'] in patterns]

    def test_loads_the_whole_catalog(self):
        self.assertTrue(self.loaded)
        self.assertEqual((EmpresaModel.objects.count(), ProductoModel.objects.count()), (6, 60))
        first, last = (MovimientoModel.objects.order_by(field).first().fecha for field in ('fecha', '-fecha'))
        self.assertEqual((last.date(), (last.date() - first.date()).days), (LAST_DAY, HISTORY_DAYS - 1))

    def test_the_catalog_follows_the_domain_rules(self):
        for company in self.catalog['companies']:
            Empresa(**company)
        for product in ProductoModel.objects.values():
            Producto(**product, empresa_nit=product['empresa_id'])

    def test_the_stock_adds_up_and_is_never_negative(self):
        for product in ProductoModel.objects.prefetch_related('movimientos'):
            stock = 0
            for movement in sorted(product.movimientos.all(), key=lambda movement: movement.pk):
                stock += movement.cambio
                self.assertEqual(movement.saldo, stock, product.codigo)
                self.assertGreaterEqual(stock, 0, product.codigo)
            self.assertEqual(product.cantidad, stock, product.codigo)

    def test_the_sales_match_the_demand_of_the_catalog(self):
        sold = expected = 0
        for product in self.with_pattern('steady', 'growing', 'seasonal', 'running_out', 'sold_out'):
            first_day = LAST_DAY - timedelta(days=HISTORY_DAYS - 1)
            history = build_history(product, LAST_DAY)
            sold -= sum(change for _, kind, change, _ in history if kind == 'salida')
            expected += sum(
                expected_sales(product, first_day + timedelta(days=n), first_day) for n in range(HISTORY_DAYS)
            )
        self.assertAlmostEqual(sold / expected, 1, delta=0.03)

    def test_includes_the_cases_that_a_forecast_must_tell_apart(self):
        stock = dict(ProductoModel.objects.values_list('codigo', 'cantidad'))
        for product in self.with_pattern('running_out'):
            self.assertIn(stock[product['codigo']], range(1, 10))
        for product in self.with_pattern('sold_out'):
            self.assertEqual(stock[product['codigo']], 0)
        for product in self.with_pattern('no_sales'):
            self.assertEqual([kind for _, kind, _, _ in build_history(product, LAST_DAY)], ['entrada'])
        for product in self.with_pattern('new'):
            self.assertEqual(build_history(product, LAST_DAY)[0][0], LAST_DAY - timedelta(days=9))

    def test_the_same_date_always_gives_the_same_history(self):
        product = self.catalog['products'][0]
        self.assertEqual(build_history(product, LAST_DAY), build_history(product, LAST_DAY))
        # A known result: it fails if a change in the generator, or in Python, alters the history
        self.assertEqual(ProductoModel.objects.get(codigo='DEMO-TEC-01').cantidad, 25)

    def test_leaves_a_single_valid_audit_block(self):
        blocks = BloqueAuditoriaModel.objects.all()
        self.assertEqual([block.action for block in blocks], ['GENESIS', ACTION])
        self.assertTrue(blocks[1].details.endswith('(sistema)'))
        self.assertTrue(cadena_es_valida([Bloque(**row) for row in blocks.values(*CAMPOS)]))
        self.assertTrue(seal_matches(blocks[1]))

    def test_if_it_is_deleted_it_does_not_come_back(self):
        EmpresaModel.objects.all().delete()
        self.assertFalse(load_demo(TODAY))
        self.assertFalse(ProductoModel.objects.exists())

    def test_only_the_main_account_manages_it(self):
        url = f'/api/productos/{ProductoModel.objects.first().pk}/'
        self.client.force_authenticate(UsuarioModel.objects.create_user('ana@datatest.com', 'x', rol='Administrador'))
        self.assertEqual(self.client.delete(url).status_code, 403)
        self.client.force_authenticate(UsuarioModel.objects.get(correo='admin@datatest.com'))
        self.assertEqual(self.client.delete(url).status_code, 204)


class DemoDataConflictTests(ApiTestCase):
    def test_a_code_in_use_does_not_stop_the_service_nor_leave_half_of_it(self):
        company = EmpresaModel.objects.create(**EMPRESA)
        ProductoModel.objects.create(codigo='DEMO-ASE-10', nombre='De un visitante', empresa=company)
        with self.assertLogs('inventario.demo', 'WARNING'):
            self.assertFalse(load_demo(TODAY))
        self.assertEqual((EmpresaModel.objects.count(), ProductoModel.objects.count()), (1, 1))
        self.assertFalse(BloqueAuditoriaModel.objects.exists())
