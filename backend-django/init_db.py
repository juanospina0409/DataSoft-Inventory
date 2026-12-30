import os

import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'core.settings')
django.setup()

from django.core.management import call_command
from inventario.demo import load_demo
from inventario.models import UsuarioModel


def setup_admin():
    """Crea el administrador, o le asigna contraseña si no tiene una válida.

    To change it later: set the new ADMIN_PASSWORD and ADMIN_PASSWORD_RESET=true, deploy, and
    remove ADMIN_PASSWORD_RESET. It is not compared on every start because hashing is slow.
    """
    admin = UsuarioModel.objects.filter(correo='admin@datatest.com').first()
    reset = os.environ.get('ADMIN_PASSWORD_RESET', '').lower() == 'true'
    if admin and admin.has_usable_password() and not reset:
        return

    password = os.environ.get('ADMIN_PASSWORD')
    if not password:
        print('AVISO: falta ADMIN_PASSWORD; admin@datatest.com no podrá iniciar sesión.')
        return

    if admin:
        admin.set_password(password)
        admin.save(update_fields=['password'])
        admin.sessions.all().delete()  # Whoever knew the old password is logged out
    else:
        UsuarioModel.objects.create_superuser('admin@datatest.com', password)
    print('Contraseña de admin@datatest.com configurada desde ADMIN_PASSWORD.')


def setup_users():
    # Solo se cifra lo que falta: hacerlo en cada arranque retrasa el despertar en Render
    setup_admin()

    # Cuenta pública de demostración, de solo lectura: su contraseña está en el README
    if not UsuarioModel.objects.filter(correo='externo@datatest.com').exists():
        UsuarioModel.objects.create_user('externo@datatest.com', 'password123')
        print('Usuario externo@datatest.com creado correctamente.')


if __name__ == '__main__':
    # Migrar en este mismo proceso evita cargar Django una vez más
    call_command('migrate', interactive=False)
    call_command('createcachetable')
    setup_users()
    if load_demo():
        print('Datos de ejemplo cargados.')
