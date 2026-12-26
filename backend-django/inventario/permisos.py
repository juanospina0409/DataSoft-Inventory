from rest_framework.permissions import SAFE_METHODS, BasePermission


def puede_gestionar(usuario, obj):
    """La cuenta principal gestiona todo; los demás administradores, solo lo que crearon."""
    if not usuario.is_authenticated or usuario.rol != 'Administrador':
        return False
    return usuario.is_admin or obj.creado_por_id == usuario.pk


class PermisoInventario(BasePermission):
    """Cualquiera puede ver; crear exige ser Administrador, y editar o eliminar, haberlo creado."""

    message = 'Solo puedes editar o eliminar lo que creaste tú.'

    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return True
        return request.user.is_authenticated and request.user.rol == 'Administrador'

    def has_object_permission(self, request, view, obj):
        return request.method in SAFE_METHODS or puede_gestionar(request.user, obj)


class EsCuentaPrincipal(BasePermission):
    message = 'Solo la cuenta principal puede hacer esto.'

    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.is_admin
