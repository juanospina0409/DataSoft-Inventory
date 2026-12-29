from django.conf import settings
from django.db import models
from django.utils import timezone
from domain.movimientos import AJUSTE, ENTRADA, MAX_REASON_LENGTH, SALIDA


class MovimientoModel(models.Model):
    """Each change in the stock of a product. They are not edited: a mistake is fixed with an adjustment.

    The stock of a product is always the `saldo` of its last movement (the one with the highest ID).
    """

    TIPOS = [(ENTRADA, 'Entrada'), (SALIDA, 'Salida'), (AJUSTE, 'Ajuste')]

    producto = models.ForeignKey('inventario.ProductoModel', on_delete=models.CASCADE, related_name='movimientos')
    tipo = models.CharField(max_length=10, choices=TIPOS)
    cambio = models.IntegerField()  # Negative when units go out
    saldo = models.PositiveIntegerField()
    motivo = models.CharField(max_length=MAX_REASON_LENGTH, blank=True)
    fecha = models.DateTimeField(default=timezone.now)

    # Empty in the movements that the application creates, such as the initial stock of older products
    creado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='movimientos_creados'
    )

    class Meta:
        db_table = 'movimientos'
        indexes = [models.Index(fields=['producto', 'fecha'], name='movimientos_por_fecha')]

    def __str__(self):
        return f'{self.get_tipo_display()} {self.cambio:+} (producto #{self.producto_id})'
