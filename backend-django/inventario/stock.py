"""Stock movements. Every change of `cantidad` goes through here, so that the history always adds up."""

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from domain.movimientos import AJUSTE, ENTRADA, Movimiento
from rest_framework import serializers, status
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .auditoria import registrar
from .models import MovimientoModel
from .permisos import PermisoInventario
from .serializers import check_domain

CAMPOS_MOVIMIENTO = ['id', 'producto_id', 'tipo', 'cambio', 'saldo', 'motivo', 'fecha', 'creado_por_id']
VISIBLE_MOVEMENTS = 100


class MovimientoSerializer(serializers.ModelSerializer):
    # In an adjustment, the units actually counted
    cantidad = serializers.IntegerField(write_only=True)
    # The ID and not the email, as in the audit chain
    usuario = serializers.IntegerField(source='creado_por_id', read_only=True)

    class Meta:
        model = MovimientoModel
        fields = ['id', 'tipo', 'cantidad', 'cambio', 'saldo', 'motivo', 'fecha', 'usuario']
        read_only_fields = ['cambio', 'saldo', 'fecha']


def _record(product, kind, change, reason, user):
    limit = settings.MAX_RECORDS_PER_USER['movimientos']
    if not user.is_admin and MovimientoModel.objects.filter(creado_por=user).count() >= limit:
        raise PermissionDenied(f'Llegaste al máximo de {limit} movimientos por cuenta.')
    return MovimientoModel.objects.create(
        producto=product, tipo=kind, cambio=change, saldo=product.cantidad, motivo=reason, creado_por=user
    )


def move_stock(product, user, **data):
    """Applies a movement. The product must be locked, so that two exits do not use the same units."""
    movement = check_domain(Movimiento, **data, stock=product.cantidad)
    product.cantidad += movement.cambio
    product.save(update_fields=['cantidad'])
    return _record(product, movement.tipo, movement.cambio, movement.motivo, user)


def record_saved_stock(product, previous, user):
    """Leaves a movement when the stock was written while creating or editing the product."""
    change = product.cantidad - (previous or 0)
    if change == 0:
        return
    if previous is None:
        _record(product, ENTRADA, change, 'Registro inicial', user)
    else:
        _record(product, AJUSTE, change, 'Edición del producto', user)


def restore_movements(rows, products, user_ids, reason, actor):
    """Recovers the history of the products that a backup has just restored.

    It deletes nothing: if the stock of the backup is not the one of the last movement, it adds an
    adjustment. That also covers the backups made before there were movements.
    """
    stock = {product['id']: product['cantidad'] for product in products}
    MovimientoModel.objects.bulk_create(
        [
            MovimientoModel(
                **{**row, 'creado_por_id': row['creado_por_id'] if row['creado_por_id'] in user_ids else None}
            )
            for row in rows
            if row['producto_id'] in stock
        ],
        batch_size=500,
        ignore_conflicts=True,  # The ones that were not deleted
    )
    last = MovimientoModel.objects.filter(producto__in=stock).order_by('producto_id', '-pk').distinct('producto_id')
    balances = dict(last.values_list('producto_id', 'saldo'))
    now = timezone.now()
    MovimientoModel.objects.bulk_create(
        [
            MovimientoModel(
                producto_id=pk,
                tipo=AJUSTE,
                cambio=quantity - balances.get(pk, 0),
                saldo=quantity,
                motivo=reason,
                fecha=now,
                creado_por=actor,
            )
            for pk, quantity in stock.items()
            if quantity != balances.get(pk, 0)
        ],
        batch_size=500,
    )


class StockMixin:
    """Adds the movements to the products, and makes creating and editing leave one."""

    def get_queryset(self):
        queryset = super().get_queryset()
        if self.action in ('update', 'partial_update', 'destroy', 'register_movement'):
            # Saving writes every field: without the lock, it could undo a movement made in the meantime
            queryset = queryset.select_for_update(of=('self',))
        return queryset

    def save(self, serializer, **fields):
        previous = serializer.instance.cantidad if serializer.instance else None
        product = super().save(serializer, **fields)
        record_saved_stock(product, previous, self.request.user)
        return product

    @transaction.atomic
    def update(self, request, *args, **kwargs):
        return super().update(request, *args, **kwargs)

    @transaction.atomic
    def destroy(self, request, *args, **kwargs):
        return super().destroy(request, *args, **kwargs)

    @action(detail=True, permission_classes=[IsAuthenticated, PermisoInventario])
    def movimientos(self, request, pk=None):
        """Most recent movements of the product."""
        movements = self.get_object().movimientos.order_by('-pk')[:VISIBLE_MOVEMENTS]
        return Response(MovimientoSerializer(movements, many=True).data)

    @movimientos.mapping.post
    @transaction.atomic
    def register_movement(self, request, pk=None):
        product = self.get_object()
        serializer = MovimientoSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        movement = move_stock(product, request.user, **serializer.validated_data)
        details = f'{self.describir(product)}: {movement.cambio:+}, stock {movement.saldo}'
        registrar(f'{movement.tipo.upper()}_STOCK', details, request.user)
        return Response(MovimientoSerializer(movement).data, status=status.HTTP_201_CREATED)
