from django.db import migrations


def pasar_a_minusculas(apps, schema_editor):
    """El login busca el correo en minúsculas: quien se registró con mayúsculas no podía entrar."""
    Usuario = apps.get_model('inventario', 'UsuarioModel')
    for usuario in Usuario.objects.all():
        correo = usuario.correo.lower()
        # Si ya existe otra cuenta con ese correo en minúsculas, se deja como está
        if correo != usuario.correo and not Usuario.objects.filter(correo=correo).exists():
            usuario.correo = correo
            usuario.save(update_fields=['correo'])


class Migration(migrations.Migration):
    dependencies = [
        ('inventario', '0007_auditoria'),
    ]

    operations = [
        migrations.RunPython(pasar_a_minusculas, migrations.RunPython.noop),
    ]
