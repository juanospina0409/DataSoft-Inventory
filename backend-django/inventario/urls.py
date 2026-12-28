from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .auditoria import listar_bloques
from .copias import copia_diaria, listar_copias, restaurar_copia
from .uso import registrar_uso
from .views import (
    EmpresaViewSet,
    ProductoViewSet,
    health_check,
    login_usuario,
    obtener_perfil,
    registrar_usuario,
    summary,
)

# El Router de DRF genera automáticamente las rutas estándar de tipo /empresas/, /empresas/id/
router = DefaultRouter()
router.register(r'empresas', EmpresaViewSet, basename='empresa')
router.register(r'productos', ProductoViewSet, basename='producto')

urlpatterns = [
    path('', include(router.urls)),
    path('auth/register/', registrar_usuario, name='registrar_usuario'),
    path('auth/login/', login_usuario, name='login_usuario'),
    path('auth/me/', obtener_perfil, name='obtener_perfil'),
    path('summary/', summary, name='summary'),
    path('auditoria/', listar_bloques, name='listar_bloques'),
    path('copias/', listar_copias, name='listar_copias'),
    path('copias/diaria/', copia_diaria, name='copia_diaria'),
    path('copias/<int:pk>/restaurar/', restaurar_copia, name='restaurar_copia'),
    path('uso/<str:servicio>/', registrar_uso, name='registrar_uso'),
    path('api/health/', health_check, name='health_check'),
]
