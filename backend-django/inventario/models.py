from django.conf import settings
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager
from django.db import models


# ==========================================
# 1. MODELO DE EMPRESA
# ==========================================
class EmpresaModel(models.Model):
    nit = models.CharField(max_length=50, primary_key=True)
    nombre = models.CharField(max_length=255)
    direccion = models.CharField(max_length=255)
    telefono = models.CharField(max_length=50)

    # Vacío en los datos anteriores a este campo: solo los gestiona la cuenta principal
    creado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='empresas_creadas'
    )

    class Meta:
        db_table = 'empresas'

    def __str__(self):
        return self.nombre


# ==========================================
# 2. MODELO DE PRODUCTO E INVENTARIO
# ==========================================
class ProductoModel(models.Model):
    codigo = models.CharField(max_length=100, unique=True)
    nombre = models.CharField(max_length=255)
    caracteristicas = models.TextField()

    # Precio en varias monedas ej: {"USD": 50, "COP": 200000}
    precios = models.JSONField(default=dict)

    # Cantidad disponible en inventario
    cantidad = models.PositiveIntegerField(default=0)

    # Al eliminar una empresa, se eliminan sus productos en cascada
    empresa = models.ForeignKey(EmpresaModel, on_delete=models.CASCADE, related_name='productos')

    # Vacío en los datos anteriores a este campo: solo los gestiona la cuenta principal
    creado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='productos_creados'
    )

    class Meta:
        db_table = 'productos'

    def __str__(self):
        return f'{self.nombre} ({self.empresa.nombre})'


# ==========================================
# 3. GESTIÓN DE USUARIOS
# ==========================================
class UsuarioManager(BaseUserManager):
    def create_user(self, correo, password=None, rol='Externo'):
        if not correo:
            raise ValueError('El usuario debe tener un correo electrónico')

        user = self.model(
            correo=self.normalize_email(correo).lower(),
            rol=rol,
        )
        user.set_password(password)  # Encripta automáticamente la contraseña
        user.save(using=self._db)
        return user

    def create_superuser(self, correo, password=None):
        user = self.create_user(correo, password=password, rol='Administrador')
        user.is_admin = True
        user.save(using=self._db)
        return user


class UsuarioModel(AbstractBaseUser):
    correo = models.EmailField(max_length=255, unique=True)

    # Se definen los roles permitidos explícitamente
    ROLES_CHOICES = [
        ('Administrador', 'Administrador'),
        ('Externo', 'Externo'),
    ]
    rol = models.CharField(max_length=20, choices=ROLES_CHOICES, default='Externo')

    is_active = models.BooleanField(default=True)
    is_admin = models.BooleanField(default=False)

    objects = UsuarioManager()

    USERNAME_FIELD = 'correo'
    REQUIRED_FIELDS = []

    class Meta:
        db_table = 'usuarios'

    def __str__(self):
        return f'{self.correo} - {self.rol}'

    # Permisos necesarios para el panel de administración de Django (si decides usarlo)
    def has_perm(self, perm, obj=None):
        return True

    def has_module_perms(self, app_label):
        return True

    @property
    def is_staff(self):
        return self.is_admin


# ==========================================
# 4. USO DIARIO DE SERVICIOS EXTERNOS
# ==========================================
class UsoServicioModel(models.Model):
    """Cuenta cuántas veces se usó hoy un servicio desde un equipo, una IP o en total."""

    fecha = models.DateField()
    servicio = models.CharField(max_length=20)
    clave = models.CharField(max_length=80)
    cantidad = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = 'uso_servicios'
        constraints = [
            models.UniqueConstraint(fields=['fecha', 'servicio', 'clave'], name='uso_unico_por_dia'),
        ]

    def __str__(self):
        return f'{self.fecha} {self.servicio}: {self.cantidad}'


# ==========================================
# 5. COPIAS DE SEGURIDAD DEL INVENTARIO
# ==========================================
class CopiaSeguridadModel(models.Model):
    """Fotografía de las empresas y los productos. No incluye usuarios ni contraseñas."""

    DIARIA = 'diaria'
    PREVIA = 'previa'
    TIPOS = [(DIARIA, 'Diaria'), (PREVIA, 'Antes de restaurar')]

    tipo = models.CharField(max_length=10, choices=TIPOS)
    fecha = models.DateField()
    creada = models.DateTimeField(auto_now_add=True)
    empresas = models.JSONField()
    productos = models.JSONField()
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


# ==========================================
# 6. CADENA DE AUDITORÍA
# ==========================================
class BloqueAuditoriaModel(models.Model):
    """Cada bloque incluye el hash del anterior: alterar uno invalida la cadena."""

    index = models.PositiveIntegerField(primary_key=True)
    timestamp = models.FloatField()
    action = models.CharField(max_length=50)
    details = models.TextField()
    previous_hash = models.CharField(max_length=64)
    hash = models.CharField(max_length=64)

    class Meta:
        db_table = 'bloques_auditoria'
        ordering = ['index']

    def __str__(self):
        return f'#{self.index} {self.action}'


class AuditSealModel(models.Model):
    """Single row with the last block, signed. Without it, deleting the most recent blocks or
    rewriting the whole chain with valid hashes would go unnoticed."""

    index = models.PositiveIntegerField()
    hash = models.CharField(max_length=64)
    signature = models.CharField(max_length=64)

    class Meta:
        db_table = 'audit_seal'

    def __str__(self):
        return f'Sello en el bloque #{self.index}'
