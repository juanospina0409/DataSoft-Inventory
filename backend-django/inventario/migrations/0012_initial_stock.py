from django.db import migrations


def record_initial_stock(apps, schema_editor):
    """The products that already existed start their history with the stock they have now."""
    Producto = apps.get_model('inventario', 'ProductoModel')
    Movimiento = apps.get_model('inventario', 'MovimientoModel')
    products = Producto.objects.filter(cantidad__gt=0, movimientos=None).order_by('pk')
    Movimiento.objects.bulk_create(
        [
            Movimiento(
                producto_id=pk, tipo='entrada', cambio=quantity, saldo=quantity, motivo='Registro inicial'
            )
            for pk, quantity in products.values_list('pk', 'cantidad')
        ],
        batch_size=500,
    )


class Migration(migrations.Migration):
    dependencies = [
        ('inventario', '0011_stock_movements'),
    ]

    operations = [
        migrations.RunPython(record_initial_stock, migrations.RunPython.noop),
    ]
