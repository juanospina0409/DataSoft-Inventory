import hashlib

import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models


def keep_open_sessions(apps, schema_editor):
    """Moves the current tokens to the new table, so that nobody has to log in again."""
    SessionModel = apps.get_model('inventario', 'SessionModel')
    Token = apps.get_model('authtoken', 'Token')
    SessionModel.objects.bulk_create(
        SessionModel(
            token_hash=hashlib.sha256(token.key.encode()).hexdigest(), user_id=token.user_id, created=token.created
        )
        for token in Token.objects.all()
    )
    # They were stored unencrypted and nothing uses them anymore
    Token.objects.all().delete()


class Migration(migrations.Migration):
    dependencies = [
        ('inventario', '0009_audit_seal'),
        ('authtoken', '0001_initial'),
    ]

    operations = [
        migrations.CreateModel(
            name='SessionModel',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('token_hash', models.CharField(max_length=64, unique=True)),
                ('created', models.DateTimeField(default=django.utils.timezone.now)),
                (
                    'user',
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name='sessions',
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                'db_table': 'sessions',
            },
        ),
        migrations.RunPython(keep_open_sessions, migrations.RunPython.noop),
    ]
