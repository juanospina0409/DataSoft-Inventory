from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers
from rest_framework.validators import UniqueValidator

from .models import EmpresaModel, ProductoModel, UsuarioModel
from .permisos import puede_gestionar


class PropiedadMixin(serializers.Serializer):
    """Indica qué puede hacer con el registro quien lo consulta, sin revelar quién lo creó."""

    es_propio = serializers.SerializerMethodField()
    puede_editar = serializers.SerializerMethodField()

    def _usuario(self):
        return self.context['request'].user

    def get_es_propio(self, obj) -> bool:
        usuario = self._usuario()
        return usuario.is_authenticated and obj.creado_por_id == usuario.pk

    def get_puede_editar(self, obj) -> bool:
        return puede_gestionar(self._usuario(), obj)


# ==========================================
# SERIALIZADOR DE EMPRESA
# ==========================================
class EmpresaSerializer(PropiedadMixin, serializers.ModelSerializer):
    class Meta:
        model = EmpresaModel
        fields = ['nit', 'nombre', 'direccion', 'telefono', 'es_propio', 'puede_editar']


# ==========================================
# SERIALIZADOR DE PRODUCTO
# ==========================================
class ProductoSerializer(PropiedadMixin, serializers.ModelSerializer):
    empresa_detalle = EmpresaSerializer(source='empresa', read_only=True)

    class Meta:
        model = ProductoModel
        fields = [
            'id',
            'codigo',
            'nombre',
            'caracteristicas',
            'precios',
            'cantidad',
            'empresa',
            'empresa_detalle',
            'es_propio',
            'puede_editar',
        ]
        # 'empresa' recibe el NIT (ID de la empresa) al crear/actualizar
        # 'empresa_detalle' devuelve el objeto completo al hacer un GET


# ==========================================
# SERIALIZADOR DE REGISTRO DE USUARIOS
# ==========================================
class CorreoField(serializers.EmailField):
    """Guarda el correo en minúsculas, igual que lo busca el login."""

    def to_internal_value(self, data):
        return super().to_internal_value(data).lower()


class UsuarioRegistroSerializer(serializers.ModelSerializer):
    correo = CorreoField(
        max_length=255,
        validators=[
            UniqueValidator(
                UsuarioModel.objects.all(), lookup='iexact', message='Ya existe una cuenta con este correo.'
            )
        ],
    )
    password = serializers.CharField(write_only=True, max_length=128)

    class Meta:
        model = UsuarioModel
        # 'is_admin' no se acepta: un administrador registrado solo gestiona lo que él crea
        fields = ['correo', 'password', 'rol']

    def validate(self, attrs):
        try:
            validate_password(attrs['password'], UsuarioModel(correo=attrs['correo']))
        except DjangoValidationError as e:
            raise serializers.ValidationError({'password': e.messages})
        return attrs

    def create(self, validated_data):
        # Se usa el manager personalizado para encriptar la contraseña correctamente
        user = UsuarioModel.objects.create_user(
            correo=validated_data['correo'],
            password=validated_data['password'],
            rol=validated_data.get('rol', 'Externo'),
        )
        return user
