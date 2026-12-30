"""Sample inventory for the public demo, with a sales history that has a known demand.

The average sales of each product (`daily_sales` in the catalog) are what a forecast should find,
so its error can be measured. The same code and dates always produce the same history.
"""

import json
import logging
import math
import random
from datetime import datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from django.db import IntegrityError, transaction
from django.utils import timezone
from domain.movimientos import AJUSTE, ENTRADA, SALIDA

from .auditoria import registrar
from .models import BloqueAuditoriaModel, EmpresaModel, MovimientoModel, ProductoModel

ACTION = 'CARGAR_DATOS_DEMO'
CATALOG = Path(__file__).with_name('demo_catalog.json')
ZONE = ZoneInfo('America/Bogota')
HISTORY_DAYS = 180
NEW_PRODUCT_DAYS = 10
RESTOCK_DAYS = 30  # Each purchase covers about this many days of sales
DAYS_WITHOUT_RESTOCK = 25  # Of the products that are about to run out
LAST_DAYS_OF_STOCK = {'running_out': 3, 'sold_out': 0}

logger = logging.getLogger(__name__)


def expected_sales(product, day, first_day):
    """Average units sold on a given day. Sundays, the shops are closed."""
    if product['pattern'] == 'no_sales' or day.weekday() == 6:
        return 0
    average = product['daily_sales']
    if product['pattern'] == 'growing':  # From half to one and a half times its average
        return average * (0.5 + (day - first_day).days / HISTORY_DAYS)
    if product['pattern'] == 'seasonal':  # People buy more when they get paid, twice a month
        return average * (1.8 if day.day in (15, 16, 17, 30, 31, 1, 2) else 0.8)
    return average


def _poisson(average, rng):
    """Only uses `random()`, the one method that gives the same numbers in every Python version."""
    limit, count, product = math.exp(-average), 0, rng.random()
    while product > limit:
        count += 1
        product *= rng.random()
    return count


def build_history(product, last_day):
    """Movements of a product up to `last_day`, as (day, type, change, reason)."""
    rng = random.Random(product['codigo'])
    pattern, average = product['pattern'], product['daily_sales']
    total_days = NEW_PRODUCT_DAYS if pattern == 'new' else HISTORY_DAYS
    first_day = last_day - timedelta(days=total_days - 1)
    days = [first_day + timedelta(days=n) for n in range(total_days)]
    sales = [_poisson(expected_sales(product, day, first_day), rng) for day in days]

    batch = max(5, math.ceil(average * RESTOCK_DAYS))
    stock = batch
    history = [(first_day, ENTRADA, stock, 'Registro inicial')]
    for n, day in enumerate(days):
        days_left = total_days - n
        if pattern in LAST_DAYS_OF_STOCK and days_left <= DAYS_WITHOUT_RESTOCK:
            # The last purchase leaves just enough to end with the stock that the pattern asks for
            wanted = sum(sales[n:]) + math.ceil(average * LAST_DAYS_OF_STOCK[pattern])
            missing = wanted - stock if days_left == DAYS_WITHOUT_RESTOCK else 0
        else:
            missing = batch if stock < sales[n] + average * 7 else 0
        if missing > 0:
            history.append((day, ENTRADA, missing, 'Compra a proveedor'))
            stock += missing
        elif missing < 0:
            history.append((day, AJUSTE, missing, 'Devolución al proveedor'))
            stock += missing
        if sales[n]:
            history.append((day, SALIDA, -sales[n], 'Ventas del día'))
            stock -= sales[n]
    return history


def _movements(product_id, history):
    stock = 0
    for day, kind, change, reason in history:
        stock += change
        hour = time(18) if kind == SALIDA else time(8)
        yield MovimientoModel(
            producto_id=product_id,
            tipo=kind,
            cambio=change,
            saldo=stock,
            motivo=reason,
            fecha=datetime.combine(day, hour, tzinfo=ZONE),
        )


def load_demo(today=None):
    """Loads the sample inventory the first time. Returns whether it did.

    The audit block is what tells that it was already loaded: if someone deletes the sample
    products, they do not come back the next time the server starts.
    """
    if BloqueAuditoriaModel.objects.filter(action=ACTION).exists():
        return False
    catalog = json.loads(CATALOG.read_text(encoding='utf-8'))
    last_day = (today or timezone.localdate(timezone=ZONE)) - timedelta(days=1)
    products, histories = [], []
    for data in catalog['products']:
        history = build_history(data, last_day)
        fields = {key: value for key, value in data.items() if key not in ('daily_sales', 'pattern')}
        products.append(ProductoModel(**fields, cantidad=sum(change for _, _, change, _ in history)))
        histories.append(history)
    try:
        with transaction.atomic():
            EmpresaModel.objects.bulk_create([EmpresaModel(**company) for company in catalog['companies']])
            ProductoModel.objects.bulk_create(products)
            MovimientoModel.objects.bulk_create(
                [row for product, history in zip(products, histories) for row in _movements(product.pk, history)],
                batch_size=500,
            )
            registrar(ACTION, f'{len(products)} productos de ejemplo con {HISTORY_DAYS} días de movimientos')
    except IntegrityError:
        # The service must start anyway
        logger.warning('Sample data not loaded: its codes are in use, or another process loaded it first')
        return False
    return True
