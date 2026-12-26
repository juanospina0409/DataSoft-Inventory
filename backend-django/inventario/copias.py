"""Copias de seguridad de empresas y productos, guardadas en una tabla aparte."""

from zoneinfo import ZoneInfo

from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from .auditoria import registrar
from .models import CopiaSeguridadModel, EmpresaModel, ProductoModel, UsuarioModel
from .permisos import EsCuentaPrincipal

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
    # Una sola transacción para que los productos correspondan a las mismas empresas
    with transaction.atomic():
        empresas = list(EmpresaModel.objects.values(*CAMPOS_EMPRESA))
        productos = list(ProductoModel.objects.values(*CAMPOS_PRODUCTO))
        if not empresas:
            return None
        copia = CopiaSeguridadModel.objects.create(
            tipo=tipo,
            fecha=timezone.localdate(timezone=ZONA),
            empresas=empresas,
            productos=productos,
            total_empresas=len(empresas),
            total_productos=len(productos),
        )
        conservar = CopiaSeguridadModel.objects.filter(tipo=tipo).values_list('pk', flat=True)[: CONSERVAR[tipo]]
        CopiaSeguridadModel.objects.filter(tipo=tipo).exclude(pk__in=list(conservar)).delete()
    return copia


def restaurar(copia):
    """Recupera lo eliminado y devuelve lo modificado a como estaba en la copia.

    No borra lo que se creó después. Devuelve los códigos de los productos omitidos porque
    otro producto usa ahora su mismo código.
    """
    with transaction.atomic():
        crear_copia(CopiaSeguridadModel.PREVIA)
        usuarios = set(UsuarioModel.objects.values_list('pk', flat=True))

        def sin_creador_eliminado(datos):
            creador = datos['creado_por_id']
            return {**datos, 'creado_por_id': creador if creador in usuarios else None}

        for datos in map(sin_creador_eliminado, copia.empresas):
            EmpresaModel.objects.update_or_create(nit=datos.pop('nit'), defaults=datos)

        omitidos = []
        for datos in map(sin_creador_eliminado, copia.productos):
            pk = datos.pop('id')
            if ProductoModel.objects.filter(codigo=datos['codigo']).exclude(pk=pk).exists():
                omitidos.append(datos['codigo'])
                continue
            ProductoModel.objects.update_or_create(pk=pk, defaults=datos)

        registrar('RESTAURAR_COPIA', f'Copia de seguridad del {copia.fecha:%d/%m/%Y}')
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
    copias = CopiaSeguridadModel.objects.defer('empresas', 'productos')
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
    omitidos = restaurar(get_object_or_404(CopiaSeguridadModel, pk=pk))
    return Response({'omitidos': omitidos})
