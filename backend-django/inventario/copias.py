"""Copias de seguridad de empresas, productos y movimientos, guardadas en una tabla aparte."""

from uuid import uuid4
from zoneinfo import ZoneInfo

from django.db import IntegrityError, transaction
from django.db.models import CharField, Value
from django.db.models.functions import Cast, Concat
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from .auditoria import registrar
from .models import CopiaSeguridadModel, EmpresaModel, MovimientoModel, ProductoModel, UsuarioModel
from .permisos import EsCuentaPrincipal
from .stock import CAMPOS_MOVIMIENTO, restore_movements

ZONA = ZoneInfo('America/Bogota')
CONSERVAR = {CopiaSeguridadModel.DIARIA: 14, CopiaSeguridadModel.PREVIA: 5}
CAMPOS_EMPRESA = ['nit', 'nombre', 'direccion', 'telefono', 'creado_por_id']
CAMPOS_PRODUCTO = [
    'id',
    'codigo',
    'nombre',
    'caracteristicas',
    'precios',
    'cantidad',
    'empresa_id',
    'creado_por_id',
]


def crear_copia(tipo):
    """Guarda el inventario actual y elimina las copias más antiguas de ese tipo.

    Si el inventario está vacío no guarda nada: así, tras un borrado total, las copias
    vacías no van desplazando a las buenas.
    """
    with transaction.atomic():
        empresas = list(EmpresaModel.objects.values(*CAMPOS_EMPRESA))
        # Leaves out products of a company created between the two queries: they could not be restored
        nits = [empresa['nit'] for empresa in empresas]
        productos = list(ProductoModel.objects.filter(empresa_id__in=nits).values(*CAMPOS_PRODUCTO))
        if not empresas:
            return None
        ids = [producto['id'] for producto in productos]
        movimientos = list(MovimientoModel.objects.filter(producto__in=ids).values(*CAMPOS_MOVIMIENTO))
        copia = CopiaSeguridadModel.objects.create(
            tipo=tipo,
            fecha=timezone.localdate(timezone=ZONA),
            empresas=empresas,
            productos=productos,
            movimientos=movimientos,
            total_empresas=len(empresas),
            total_productos=len(productos),
        )
        conservar = CopiaSeguridadModel.objects.filter(tipo=tipo).values_list('pk', flat=True)[: CONSERVAR[tipo]]
        CopiaSeguridadModel.objects.filter(tipo=tipo).exclude(pk__in=list(conservar)).delete()
    return copia


def _separate_taken_codes(products):
    """Splits the products of a copy into those that can be restored and the codes that cannot,
    because a product that is not being restored uses them now."""
    current_codes = dict(ProductoModel.objects.values_list('pk', 'codigo'))
    restorable = {product['id']: product for product in products}
    skipped = []
    while True:
        taken = {code for pk, code in current_codes.items() if pk not in restorable}
        conflicts = [pk for pk, product in restorable.items() if product['codigo'] in taken]
        if not conflicts:
            return list(restorable.values()), skipped
        # A skipped product keeps its current code, which may in turn block another one
        skipped += [restorable.pop(pk)['codigo'] for pk in conflicts]


def _upsert(model, key, rows):
    model.objects.bulk_create(
        [model(**row) for row in rows],
        batch_size=500,
        update_conflicts=True,
        unique_fields=[key],
        update_fields=[field.name for field in model._meta.concrete_fields if not field.primary_key],
    )


def restaurar(copia, actor):
    """Recupera lo eliminado y devuelve lo modificado a como estaba en la copia.

    No borra lo que se creó después. Devuelve los códigos de los productos omitidos porque
    otro producto usa ahora su mismo código.
    """
    with transaction.atomic():
        # No movement can slip in between the previous copy and the restored stock
        list(ProductoModel.objects.select_for_update().order_by('pk').values_list('pk', flat=True))
        crear_copia(CopiaSeguridadModel.PREVIA)
        usuarios = set(UsuarioModel.objects.values_list('pk', flat=True))

        def sin_creador_eliminado(datos):
            creador = datos['creado_por_id']
            return {**datos, 'creado_por_id': creador if creador in usuarios else None}

        # In bulk: one query per record would exceed the server time limit with a few thousand
        _upsert(EmpresaModel, 'nit', map(sin_creador_eliminado, copia.empresas))
        productos, omitidos = _separate_taken_codes(copia.productos)
        # Frees the codes first, in case two products swapped theirs after the copy
        ProductoModel.objects.filter(pk__in=[producto['id'] for producto in productos]).update(
            codigo=Concat(Value(f'{uuid4().hex}-'), Cast('pk', CharField()))
        )
        _upsert(ProductoModel, 'id', map(sin_creador_eliminado, productos))
        restore_movements(copia.movimientos, productos, usuarios, f'Copia restaurada del {copia.fecha:%d/%m/%Y}', actor)

        registrar('RESTAURAR_COPIA', f'Copia de seguridad del {copia.fecha:%d/%m/%Y}', actor)
    return omitidos


@api_view(['POST'])
@authentication_classes([])
@permission_classes([AllowAny])
def copia_diaria(request):
    """Crea la copia de hoy si todavía no existe. La llama GitHub Actions cada madrugada.

    No necesita clave: llamarla más veces no hace nada y nunca devuelve datos.
    """
    hoy = timezone.localdate(timezone=ZONA)
    if CopiaSeguridadModel.objects.filter(tipo=CopiaSeguridadModel.DIARIA, fecha=hoy).exists():
        return Response({'estado': 'ya existía'})
    try:
        copia = crear_copia(CopiaSeguridadModel.DIARIA)
    except IntegrityError:  # Otra petición simultánea la creó primero
        return Response({'estado': 'ya existía'})
    if copia is None:
        return Response({'estado': 'inventario vacío'})
    return Response({'estado': 'creada'}, status=status.HTTP_201_CREATED)


@api_view(['GET'])
@permission_classes([EsCuentaPrincipal])
def listar_copias(request):
    copias = CopiaSeguridadModel.objects.defer('empresas', 'productos', 'movimientos')
    return Response(
        [
            {
                'id': copia.pk,
                'tipo': copia.get_tipo_display(),
                'creada': copia.creada,
                'total_empresas': copia.total_empresas,
                'total_productos': copia.total_productos,
            }
            for copia in copias
        ]
    )


@api_view(['POST'])
@permission_classes([EsCuentaPrincipal])
def restaurar_copia(request, pk):
    omitidos = restaurar(get_object_or_404(CopiaSeguridadModel, pk=pk), request.user)
    return Response({'omitidos': omitidos})
