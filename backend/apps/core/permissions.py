from rest_framework.permissions import SAFE_METHODS, BasePermission


class IsTenantMember(BasePermission):
    """Require an authenticated, active user attached to a company."""

    message = "You must belong to an active company to access this resource."

    def has_permission(self, request, view) -> bool:
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and user.is_active
            and getattr(user, "company_id", None) is not None
        )


class IsSameTenantObject(BasePermission):
    """Defense-in-depth object-level guard verifying object.company_id matches user.company_id."""

    message = "You do not have permission to access resources belonging to another company."

    def has_object_permission(self, request, view, obj) -> bool:
        user_company_id = getattr(request.user, "company_id", None)
        if user_company_id is None:
            return False
        obj_company_id = getattr(obj, "company_id", None)
        if obj_company_id is not None:
            return obj_company_id == user_company_id
        # For Company objects themselves
        return getattr(obj, "id", None) == user_company_id


class IsAdmin(IsTenantMember):
    """Allow only company Admins."""

    message = "Only company admins can perform this action."

    def has_permission(self, request, view) -> bool:
        return super().has_permission(request, view) and request.user.role == "ADMIN"


class IsAdminOrManager(IsTenantMember):
    """Allow company Admins and Managers."""

    message = "Only admins or managers can perform this action."

    def has_permission(self, request, view) -> bool:
        return super().has_permission(request, view) and request.user.role in {"ADMIN", "MANAGER"}


class IsAdminOrManagerOrReadOnly(IsTenantMember):
    """Any tenant member can read; only Admins and Managers can write."""

    message = "Only admins or managers can modify this resource."

    def has_permission(self, request, view) -> bool:
        if not super().has_permission(request, view):
            return False
        if request.method in SAFE_METHODS:
            return True
        return request.user.role in {"ADMIN", "MANAGER"}
