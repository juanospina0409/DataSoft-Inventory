from django.contrib.auth.hashers import check_password, make_password
from django.db import migrations

# Estuvo publicada en el repositorio como contraseña de los administradores
PASSWORD_PUBLICA = 'password123'


def revocar_password_publica(apps, schema_editor):
    """Anula la contraseña pública en todo administrador que aún la use y cierra sus sesiones.

    init_db.py le asigna después a admin@datatest.com la de la variable ADMIN_PASSWORD.
    """
    Usuario = apps.get_model('inventario', 'UsuarioModel')
    Token = apps.get_model('authtoken', 'Token')
    for admin in Usuario.objects.filter(rol='Administrador'):
        if check_password(PASSWORD_PUBLICA, admin.password):
            admin.password = make_password(None)
            admin.save(update_fields=['password'])
            Token.objects.filter(user_id=admin.pk).delete()  # los tokens no caducan solos


class Migration(migrations.Migration):
    dependencies = [
        ('inventario', '0002_producto_cantidad'),
        ('authtoken', '0001_initial'),
    ]

    operations = [
        migrations.RunPython(revocar_password_publica, migrations.RunPython.noop),
    ]
