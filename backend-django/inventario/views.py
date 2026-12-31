from core.errors import RequestError
from django.conf import settings
from django.contrib.auth import authenticate
from django.db import transaction
from django.db.models.functions import Lower
from django.http import JsonResponse
from rest_framework import status, viewsets
from rest_framework.decorators import api_view, authentication_classes, permission_classes, throttle_classes
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from .auditoria import registrar
from .autenticacion import start_session
from .limites import LoginPorDia, LoginPorMinuto, RegistroPorDia
from .models import EmpresaModel, ProductoModel
from .permisos import PermisoInventario
from .serializers import EmpresaSerializer, ProductoSerializer, UsuarioRegistroSerializer
from .stock import StockMixin


# ==========================================
# Endpoint de Health Check
# ==========================================
def health_check(request):
    return JsonResponse({'status': 'healthy'}, status=200)


class AuditoriaMixin:
    """Guarda cada cambio junto con su registro de auditoría: o quedan los dos, o ninguno."""

    nombre_auditoria = ''

    def describir(self, instance):
        raise NotImplementedError

    def check_limit(self):
        user = self.request.user
        records = self.queryset.model._meta.db_table
        limit = settings.MAX_RECORDS_PER_USER[records]
        if not user.is_admin and self.queryset.filter(creado_por=user).count() >= limit:
            raise PermissionDenied(
                f'Llegaste al máximo de {limit} {records} por cuenta. Elimina alguno para continuar.'
            )

    def save(self, serializer, **fields):
        return serializer.save(**fields)

    def perform_create(self, serializer):
        self.check_limit()
        with transaction.atomic():
            instance = self.save(serializer, creado_por=self.request.user)
            registrar(f'CREAR_{self.nombre_auditoria}', self.describir(instance), self.request.user)

    def perform_update(self, serializer):
        with transaction.atomic():
            instance = self.save(serializer)
            registrar(f'EDITAR_{self.nombre_auditoria}', self.describir(instance), self.request.user)

    def perform_destroy(self, instance):
        with transaction.atomic():
            descripcion = self.describir(instance)
            instance.delete()
            # Siempre al final: si unos registraran antes y otros después, podrían bloquearse entre sí
            registrar(f'ELIMINAR_{self.nombre_auditoria}', descripcion, self.request.user)


# ==========================================
# VIEWSET DE EMPRESA (Con Validación de Dominio y Permisos)
# ==========================================
class EmpresaViewSet(AuditoriaMixin, viewsets.ModelViewSet):
    queryset = EmpresaModel.objects.order_by(Lower('nombre'), 'nit')
    serializer_class = EmpresaSerializer
    permission_classes = [PermisoInventario]
    nombre_auditoria = 'EMPRESA'
    # By default DRF does not accept dots in the URL, and a NIT has them: 900.123.456-1
    lookup_value_regex = '[^/]+'

    def describir(self, instance):
        return f"Empresa con NIT {instance.nit} y Nombre '{instance.nombre}'"

    def perform_destroy(self, instance):
        # Eliminar una empresa elimina sus productos: no debe llevarse los de otras personas
        ajenos = instance.productos.exclude(creado_por=self.request.user)
        if not self.request.user.is_admin and ajenos.exists():
            raise PermissionDenied('No puedes eliminar esta empresa porque tiene productos de otras personas.')
        super().perform_destroy(instance)


# ==========================================
# 2. VIEWSET DE PRODUCTO
# ==========================================
class ProductoViewSet(StockMixin, AuditoriaMixin, viewsets.ModelViewSet):
    # Same order as the PDF report. The ID breaks ties, so that the order is always the same
    queryset = ProductoModel.objects.select_related('empresa').order_by(Lower('empresa__nombre'), Lower('codigo'), 'pk')
    serializer_class = ProductoSerializer
    permission_classes = [PermisoInventario]
    nombre_auditoria = 'PRODUCTO'

    def describir(self, instance):
        return f"Producto Código {instance.codigo}, Nombre '{instance.nombre}', Empresa NIT {instance.empresa_id}"


# ==========================================
# 3. ENDPOINT DE REGISTRO DE USUARIOS
# ==========================================
@api_view(['POST'])
@authentication_classes([])
@throttle_classes([RegistroPorDia])
@permission_classes([AllowAny])  # Se permite que cualquiera pueda registrarse inicialmente
def registrar_usuario(request):
    serializer = UsuarioRegistroSerializer(data=request.data)
    if serializer.is_valid():
        serializer.save()
        return Response({'mensaje': 'Usuario registrado exitosamente'}, status=status.HTTP_201_CREATED)
    return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


# ==========================================
# 4. ENDPOINT DE INICIO DE SESIÓN
# ==========================================
@api_view(['POST'])
@authentication_classes([])  # An old token must not prevent logging in
@throttle_classes([LoginPorMinuto, LoginPorDia])
@permission_classes([AllowAny])
def login_usuario(request):
    correo = str(request.data.get('correo') or '').lower().strip()
    password = str(request.data.get('password') or '')

    if not correo or not password:
        raise RequestError('Debe proporcionar correo y contraseña', 'missing_credentials')

    user = authenticate(username=correo, password=password)
    if not user:
        raise RequestError('Credenciales inválidas', 'invalid_credentials')

    token, session = start_session(user)
    return Response(
        {
            'token': token,
            'vence': session.expires,
            'correo': user.correo,
            'rol': user.rol,
            'es_principal': user.is_admin,
        },
        status=status.HTTP_200_OK,
    )


# ==========================================
# 5. ENDPOINT PARA OBTENER EL USUARIO ACTUAL
# ==========================================
@api_view(['GET'])
def obtener_perfil(request):
    user = request.user
    return Response({'correo': user.correo, 'rol': user.rol, 'es_principal': user.is_admin})


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def summary(request):
    """Totals for the dashboard, which used to download every record just to count them."""
    return Response({'empresas': EmpresaModel.objects.count(), 'productos': ProductoModel.objects.count()})


@api_view(['POST'])
def logout(request):
    """Ends the session of this device: from here on, its token is not accepted."""
    request.auth.delete()
    return Response(status=status.HTTP_204_NO_CONTENT)
