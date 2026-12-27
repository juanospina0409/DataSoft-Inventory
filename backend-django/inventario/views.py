from django.contrib.auth import authenticate
from django.db import transaction
from django.http import JsonResponse

# Se importan las entidades Pydantic del paquete de dominio
from domain.entities import Empresa
from pydantic import ValidationError as PydanticValidationError
from rest_framework import status, viewsets
from rest_framework.decorators import api_view, permission_classes, throttle_classes
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from .auditoria import registrar
from .autenticacion import iniciar_sesion, vencimiento
from .limites import LoginPorDia, LoginPorMinuto, RegistroPorDia
from .models import EmpresaModel, ProductoModel
from .permisos import PermisoInventario
from .serializers import EmpresaSerializer, ProductoSerializer, UsuarioRegistroSerializer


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

    def perform_create(self, serializer):
        with transaction.atomic():
            instance = serializer.save(creado_por=self.request.user)
            registrar(f'CREAR_{self.nombre_auditoria}', self.describir(instance))

    def perform_update(self, serializer):
        with transaction.atomic():
            instance = serializer.save()
            registrar(f'EDITAR_{self.nombre_auditoria}', self.describir(instance))

    def perform_destroy(self, instance):
        with transaction.atomic():
            descripcion = self.describir(instance)
            instance.delete()
            # Siempre al final: si unos registraran antes y otros después, podrían bloquearse entre sí
            registrar(f'ELIMINAR_{self.nombre_auditoria}', descripcion)


# ==========================================
# VIEWSET DE EMPRESA (Con Validación de Dominio y Permisos)
# ==========================================
class EmpresaViewSet(AuditoriaMixin, viewsets.ModelViewSet):
    queryset = EmpresaModel.objects.all()
    serializer_class = EmpresaSerializer
    permission_classes = [PermisoInventario]
    nombre_auditoria = 'EMPRESA'
    # By default DRF does not accept dots in the URL, and a NIT has them: 900.123.456-1
    lookup_value_regex = '[^/]+'

    def describir(self, instance):
        return f"Empresa con NIT {instance.nit} y Nombre '{instance.nombre}'"

    def create(self, request, *args, **kwargs):
        try:
            # Pydantic validará tipos, formato de correo, etc. automáticamente
            Empresa(**request.data)
        except PydanticValidationError as e:
            return Response(
                {'error': 'Validación de Dominio fallida', 'detalles': e.errors()},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Si la capa de dominio le dio el visto bueno entonces Django lo guarda
        return super().create(request, *args, **kwargs)

    def update(self, request, *args, **kwargs):
        try:
            Empresa(**request.data)
        except PydanticValidationError as e:
            return Response(
                {'error': 'Validación de Dominio fallida', 'detalles': e.errors()},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return super().update(request, *args, **kwargs)

    def perform_destroy(self, instance):
        # Eliminar una empresa elimina sus productos: no debe llevarse los de otras personas
        ajenos = instance.productos.exclude(creado_por=self.request.user)
        if not self.request.user.is_admin and ajenos.exists():
            raise PermissionDenied('No puedes eliminar esta empresa porque tiene productos de otras personas.')
        super().perform_destroy(instance)


# ==========================================
# 2. VIEWSET DE PRODUCTO
# ==========================================
class ProductoViewSet(AuditoriaMixin, viewsets.ModelViewSet):
    queryset = ProductoModel.objects.select_related('empresa')
    serializer_class = ProductoSerializer
    permission_classes = [PermisoInventario]
    nombre_auditoria = 'PRODUCTO'

    def describir(self, instance):
        return f"Producto Código {instance.codigo}, Nombre '{instance.nombre}', Empresa NIT {instance.empresa_id}"


# ==========================================
# 3. ENDPOINT DE REGISTRO DE USUARIOS
# ==========================================
@api_view(['POST'])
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
@throttle_classes([LoginPorMinuto, LoginPorDia])
@permission_classes([AllowAny])
def login_usuario(request):
    correo = str(request.data.get('correo') or '').lower().strip()
    password = str(request.data.get('password') or '')

    if not correo or not password:
        return Response({'error': 'Debe proporcionar correo y contraseña'}, status=status.HTTP_400_BAD_REQUEST)

    user = authenticate(username=correo, password=password)
    if not user:
        return Response({'error': 'Credenciales inválidas'}, status=status.HTTP_400_BAD_REQUEST)

    token = iniciar_sesion(user)
    return Response(
        {
            'token': token.key,
            'vence': vencimiento(token),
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
    if not request.user.is_authenticated:
        return Response({'error': 'No autenticado'}, status=status.HTTP_401_UNAUTHORIZED)
    return Response({'correo': request.user.correo, 'rol': request.user.rol}, status=status.HTTP_200_OK)
