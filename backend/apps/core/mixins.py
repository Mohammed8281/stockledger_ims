from rest_framework import serializers

from apps.core.permissions import IsSameTenantObject, IsTenantMember


class TenantViewSetMixin:
    """
    Enforces strict multi-tenant isolation on DRF views/viewsets:
    1. Automatically scopes get_queryset() to request.user.company.
    2. Applies IsTenantMember + IsSameTenantObject object-level guard.
    3. Sets company=request.user.company on perform_create().
    """

    def get_permissions(self):
        base_permissions = [IsTenantMember(), IsSameTenantObject()]
        configured = [perm() for perm in self.permission_classes]
        # Avoid duplicate classes while keeping IsTenantMember & IsSameTenantObject always active
        seen = set()
        result = []
        for perm in base_permissions + configured:
            cls = perm.__class__
            if cls not in seen:
                seen.add(cls)
                result.append(perm)
        return result

    def get_queryset(self):
        queryset = super().get_queryset()
        user = self.request.user
        if not user or not user.is_authenticated or not getattr(user, "company_id", None):
            return queryset.none()
        if hasattr(queryset, "for_tenant"):
            return queryset.for_tenant(user.company)
        return queryset.filter(company=user.company)

    def perform_create(self, serializer):
        serializer.save(company=self.request.user.company)


class TenantSerializerMixin:
    """
    Dynamically scopes every tenant-owned PrimaryKeyRelatedField to request.user.company
    so cross-tenant foreign-key references are rejected with 400 validation errors.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        request = self.context.get("request")
        company = getattr(getattr(request, "user", None), "company", None)
        if company is None:
            return
        for field in self.fields.values():
            if isinstance(field, serializers.PrimaryKeyRelatedField) and field.queryset is not None:
                model = field.queryset.model
                if hasattr(model, "company"):
                    field.queryset = model.objects.filter(company=company)
