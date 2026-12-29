from importlib import import_module
from threading import Barrier, Thread
from unittest.mock import patch

from django.apps import apps
from django.conf import settings
from django.db import connection
from django.test import TransactionTestCase, override_settings
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

from .copias import crear_copia, restaurar
from .models import BloqueAuditoriaModel, EmpresaModel, MovimientoModel, ProductoModel, UsuarioModel
from .tests import EMPRESA, SIN_CACHE, ApiTestCase, datos_producto


class StockTestCase(ApiTestCase):
    def setUp(self):
        self.ana = UsuarioModel.objects.create_user('ana@datatest.com', 'x', rol='Administrador')
        self.client.force_authenticate(self.ana)
        EmpresaModel.objects.create(**EMPRESA, creado_por=self.ana)
        response = self.client.post('/api/productos/', datos_producto(cantidad=10), format='json')
        self.assertEqual(response.status_code, 201, response.content)
        self.product = ProductoModel.objects.get()
        self.url = f'/api/productos/{self.product.pk}/'

    def move(self, kind, quantity, reason=''):
        body = {'tipo': kind, 'cantidad': quantity, 'motivo': reason}
        return self.client.post(f'{self.url}movimientos/', body, format='json')

    def history(self, product=None):
        movements = (product or self.product).movimientos.order_by('pk')
        return list(movements.values_list('tipo', 'cambio', 'saldo', 'motivo'))

    def assert_adds_up(self):
        for product in ProductoModel.objects.all():
            changes = [change for _, change, _, _ in self.history(product)]
            balance = self.history(product)[-1][2] if changes else 0
            self.assertEqual((sum(changes), balance), (product.cantidad, product.cantidad), product.codigo)


class MovementTests(StockTestCase):
    def test_the_stock_of_a_new_product_is_its_first_entry(self):
        self.assertEqual(self.history(), [('entrada', 10, 10, 'Registro inicial')])
        self.assertEqual(self.product.movimientos.get().creado_por, self.ana)

        self.client.post('/api/productos/', datos_producto(codigo='P-2', cantidad=0), format='json')
        self.assertEqual(self.history(ProductoModel.objects.get(codigo='P-2')), [])

    def test_entries_exits_and_adjustments_change_the_stock(self):
        self.assertEqual(self.move('entrada', 5, 'Compra').status_code, 201)
        response = self.move('salida', 12, 'Venta')
        self.assertEqual((response.data['cambio'], response.data['saldo']), (-12, 3))
        self.assertEqual(self.move('ajuste', 7, 'Conteo físico').data['cambio'], 4)
        self.assertEqual(self.client.get(self.url).data['cantidad'], 7)
        self.assert_adds_up()

        listed = self.client.get(f'{self.url}movimientos/').data
        self.assertEqual([row['tipo'] for row in listed], ['ajuste', 'salida', 'entrada', 'entrada'])
        self.assertEqual({row['usuario'] for row in listed}, {self.ana.pk})

    def test_the_last_units_can_go_out_but_not_one_more(self):
        self.assertEqual(self.move('salida', 10).data['saldo'], 0)
        response = self.move('salida', 1)
        self.assertEqual(
            (response.status_code, response.data), (400, {'cantidad': ['No hay stock suficiente: quedan 0']})
        )
        self.assert_adds_up()

    def test_rejects_invalid_movements_without_leaving_a_trace(self):
        blocks = BloqueAuditoriaModel.objects.count()
        cases = [
            ('salida', 11, '', 'cantidad'),
            ('salida', 0, '', 'cantidad'),
            ('entrada', -1, '', 'cantidad'),
            ('entrada', 2_147_483_647, '', 'cantidad'),
            ('entrada', 'x', '', 'cantidad'),
            ('ajuste', -1, 'Conteo', 'cantidad'),
            ('ajuste', 10, 'Conteo', 'cantidad'),
            ('ajuste', 3, ' ', 'motivo'),
            ('entrada', 1, 'x' * 201, 'motivo'),
            ('robo', 1, '', 'tipo'),
        ]
        for kind, quantity, reason, field in cases:
            with self.subTest(kind=kind, quantity=quantity, reason=reason[:5]):
                response = self.move(kind, quantity, reason)
                self.assertEqual((response.status_code, list(response.data)), (400, [field]))
        self.assertEqual(len(self.history()), 1)
        self.assertEqual(BloqueAuditoriaModel.objects.count(), blocks)

    def test_editing_the_quantity_leaves_an_adjustment(self):
        # The previous frontend sends the quantity every time it edits
        self.client.put(self.url, datos_producto(cantidad=4), format='json')
        self.assertEqual(self.history()[-1], ('ajuste', -6, 4, 'Edición del producto'))

        body = datos_producto(nombre='Otro nombre')
        del body['cantidad']
        self.assertEqual(self.client.put(self.url, body, format='json').data['cantidad'], 4)
        self.assertEqual(len(self.history()), 2)
        self.assert_adds_up()

    def test_only_whoever_can_edit_the_product_can_move_its_stock(self):
        others = [
            UsuarioModel.objects.create_user('luis@datatest.com', 'x', rol='Administrador'),
            UsuarioModel.objects.get(correo='externo@datatest.com'),
        ]
        for user in others:
            self.client.force_authenticate(user)
            self.assertEqual(self.move('salida', 1).status_code, 403)
            self.assertEqual(self.client.get(f'{self.url}movimientos/').status_code, 200)
        self.client.force_authenticate(UsuarioModel.objects.get(correo='admin@datatest.com'))
        self.assertEqual(self.move('salida', 1).status_code, 201)
        self.client = APIClient()
        self.assertEqual(self.move('salida', 1).status_code, 401)
        self.assertEqual(self.client.get(f'{self.url}movimientos/').status_code, 401)

    def test_movements_cannot_be_edited_or_deleted(self):
        for method in (self.client.put, self.client.patch, self.client.delete):
            self.assertEqual(method(f'{self.url}movimientos/').status_code, 405)

    def test_each_movement_is_audited(self):
        self.move('salida', 3)
        block = BloqueAuditoriaModel.objects.latest('index')
        self.assertEqual(block.action, 'SALIDA_STOCK')
        self.assertIn('Producto Código P-1', block.details)
        self.assertTrue(block.details.endswith(f': -3, stock 7 (usuario #{self.ana.pk})'))

    def test_if_the_audit_fails_neither_the_stock_nor_the_history_change(self):
        self.client.raise_request_exception = False
        with patch('inventario.stock.registrar', side_effect=RuntimeError):
            self.assertEqual(self.move('salida', 3).status_code, 500)
        self.product.refresh_from_db()
        self.assertEqual((self.product.cantidad, len(self.history())), (10, 1))

    def test_each_account_has_a_limit_of_movements(self):
        with self.settings(MAX_RECORDS_PER_USER={**settings.MAX_RECORDS_PER_USER, 'movimientos': 2}):
            self.assertEqual(self.move('salida', 1).status_code, 201)
            response = self.move('salida', 1)
            self.assertEqual((response.status_code, 'máximo de 2' in response.data['detail']), (403, True))
            # Editing the quantity is not a way around it
            self.assertEqual(self.client.patch(self.url, {'cantidad': 1}, format='json').status_code, 403)
            self.assertEqual(self.client.patch(self.url, {'nombre': 'Otro'}, format='json').status_code, 200)
        self.assert_adds_up()

    def test_the_migration_records_the_stock_of_the_products_that_already_existed(self):
        MovimientoModel.objects.all().delete()
        ProductoModel.objects.create(codigo='P-0', nombre='Agotado', empresa_id=EMPRESA['nit'])
        migration = import_module('inventario.migrations.0012_initial_stock')
        migration.record_initial_stock(apps, None)
        migration.record_initial_stock(apps, None)  # Running it again does not repeat them
        self.assertEqual(self.history(), [('entrada', 10, 10, 'Registro inicial')])
        self.assertEqual(MovimientoModel.objects.count(), 1)


class MovementBackupTests(StockTestCase):
    def test_a_deleted_product_recovers_its_history(self):
        self.move('salida', 4, 'Venta')
        before = list(self.product.movimientos.order_by('pk').values())
        backup = crear_copia('diaria')
        self.move('salida', 1)
        self.client.delete(self.url)
        self.assertFalse(MovimientoModel.objects.exists())

        backup.refresh_from_db()  # As it comes from the database, with the dates as text
        restaurar(backup, self.ana)
        after = list(self.product.movimientos.order_by('pk').values())
        for row in before + after:
            row['fecha'] = row['fecha'].replace(microsecond=row['fecha'].microsecond // 1000 * 1000)
        self.assertEqual(after, before)
        self.assert_adds_up()

    def test_later_movements_are_kept_and_the_difference_is_adjusted(self):
        backup = crear_copia('diaria')
        self.move('salida', 4)
        restaurar(backup, self.ana)
        reason = f'Copia restaurada del {backup.fecha:%d/%m/%Y}'
        self.assertEqual(self.history()[1:], [('salida', -4, 6, ''), ('ajuste', 4, 10, reason)])
        self.assert_adds_up()

    def test_a_backup_from_before_there_were_movements_can_be_restored(self):
        backup = crear_copia('diaria')
        backup.movimientos = []
        self.client.delete(self.url)
        restaurar(backup, self.ana)
        self.assertEqual([row[:3] for row in self.history()], [('ajuste', 10, 10)])

    def test_the_history_survives_whoever_created_it(self):
        backup = crear_copia('diaria')
        EmpresaModel.objects.all().delete()
        self.ana.delete()
        restaurar(backup, UsuarioModel.objects.get(correo='admin@datatest.com'))
        self.assertIsNone(MovimientoModel.objects.get().creado_por)
        self.assert_adds_up()

    def test_the_number_of_queries_does_not_grow_with_the_history(self):
        def count_queries():
            backup = crear_copia('previa')
            with CaptureQueriesContext(connection) as queries:
                restaurar(backup, self.ana)
            return len(queries)

        few = count_queries()
        for _ in range(30):
            self.move('entrada', 1)
        self.assertLessEqual(count_queries(), few)

    def test_the_list_of_backups_does_not_load_the_movements(self):
        crear_copia('diaria')
        self.client.force_authenticate(UsuarioModel.objects.get(correo='admin@datatest.com'))
        with CaptureQueriesContext(connection) as queries:
            self.assertEqual(self.client.get('/api/copias/').status_code, 200)
        self.assertFalse([query for query in queries if '"movimientos"' in query['sql']])


@override_settings(CACHES=SIN_CACHE)
class ConcurrencyTests(TransactionTestCase):
    """With real transactions: the other tests share a single one, so the locks do nothing there."""

    def setUp(self):
        self.ana = UsuarioModel.objects.create_user('ana@datatest.com', 'x', rol='Administrador')
        company = EmpresaModel.objects.create(**EMPRESA, creado_por=self.ana)
        self.product = ProductoModel.objects.create(
            codigo='P-1', nombre='Portátil', precios={'USD': 1}, cantidad=10, empresa=company, creado_por=self.ana
        )
        self.url = f'/api/productos/{self.product.pk}/'

    def run_together(self, *requests):
        barrier, statuses = Barrier(len(requests)), []

        def run(method, url, body):
            client = APIClient()
            client.force_authenticate(self.ana)
            barrier.wait()
            try:
                statuses.append(getattr(client, method)(url, body, format='json').status_code)
            finally:
                connection.close()

        threads = [Thread(target=run, args=request) for request in requests]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.product.refresh_from_db()
        return sorted(statuses)

    def test_two_exits_cannot_use_the_same_units(self):
        exit_of_six = ('post', f'{self.url}movimientos/', {'tipo': 'salida', 'cantidad': 6})
        self.assertEqual(self.run_together(exit_of_six, exit_of_six), [201, 400])
        self.assertEqual(self.product.cantidad, 4)

    def test_renaming_a_product_does_not_undo_an_exit(self):
        for n in range(10):
            exit_of_one = ('post', f'{self.url}movimientos/', {'tipo': 'salida', 'cantidad': 1})
            rename = ('patch', self.url, {'nombre': f'Nombre {n}'})
            self.assertEqual(self.run_together(exit_of_one, rename), [200, 201])
        self.assertEqual((self.product.cantidad, self.product.nombre), (0, 'Nombre 9'))
