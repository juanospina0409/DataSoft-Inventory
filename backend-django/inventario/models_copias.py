from django.core.serializers.json import DjangoJSONEncoder
from django.db import models


class CopiaSeguridadModel(models.Model):
    """Fotografía de las empresas, los productos y sus movimientos. No incluye usuarios ni contraseñas."""

    DIARIA = 'diaria'
    PREVIA = 'previa'
    TIPOS = [(DIARIA, 'Diaria'), (PREVIA, 'Antes de restaurar')]

    tipo = models.CharField(max_length=10, choices=TIPOS)
    fecha = models.DateField()
    creada = models.DateTimeField(auto_now_add=True)
    empresas = models.JSONField()
    productos = models.JSONField()
    movimientos = models.JSONField(default=list, encoder=DjangoJSONEncoder)
    total_empresas = models.PositiveIntegerField()
    total_productos = models.PositiveIntegerField()

    class Meta:
        db_table = 'copias_seguridad'
        ordering = ['-creada']
        constraints = [
            models.UniqueConstraint(fields=['fecha'], condition=models.Q(tipo='diaria'), name='una_copia_diaria'),
        ]

    def __str__(self):
        return f'{self.get_tipo_display()} {self.fecha}'
