from django.db import migrations, models
from django.utils.crypto import salted_hmac


def seal_existing_chain(apps, schema_editor):
    """Starts from the chain as it is now: from here on, any change made outside the app is detected."""
    last = apps.get_model('inventario', 'BloqueAuditoriaModel').objects.order_by('-index').first()
    if last:
        apps.get_model('inventario', 'AuditSealModel').objects.create(
            pk=1,
            index=last.index,
            hash=last.hash,
            # Same signature as sign_seal() in auditoria.py
            signature=salted_hmac('audit-seal', f'{last.index}:{last.hash}', algorithm='sha256').hexdigest(),
        )


class Migration(migrations.Migration):
    dependencies = [
        ('inventario', '0008_correos_en_minusculas'),
    ]

    operations = [
        migrations.CreateModel(
            name='AuditSealModel',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('index', models.PositiveIntegerField()),
                ('hash', models.CharField(max_length=64)),
                ('signature', models.CharField(max_length=64)),
            ],
            options={
                'db_table': 'audit_seal',
            },
        ),
        migrations.RunPython(seal_existing_chain, migrations.RunPython.noop),
    ]
