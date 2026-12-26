import os

import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'core.settings')
django.setup()

from django.core.management import call_command

from inventario.models import UsuarioModel


def setup_users():
    # Solo se crean si faltan: cifrar contraseñas en cada arranque retrasa el despertar en Render
    if not UsuarioModel.objects.filter(correo='admin@datatest.com').exists():
        UsuarioModel.objects.create_superuser('admin@datatest.com', 'password123')
        print('Usuario admin@datatest.com creado correctamente.')

    if not UsuarioModel.objects.filter(correo='externo@datatest.com').exists():
        UsuarioModel.objects.create_user('externo@datatest.com', 'password123')
        print('Usuario externo@datatest.com creado correctamente.')


if __name__ == '__main__':
    # Migrar en este mismo proceso evita cargar Django una vez más
    call_command('migrate', interactive=False)
    setup_users()
