import uuid

from django.conf import settings
from django.db import models


class TimeStampedModel(models.Model):
    """Abstract base with UUID primary key and audit timestamps."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class TenantQuerySet(models.QuerySet):
    """QuerySet helper that enforces explicit tenant scoping."""

    def for_tenant(self, company):
        if company is None:
            return self.none()
        return self.filter(company=company)


class TenantManager(models.Manager.from_queryset(TenantQuerySet)):
    """Manager exposing .for_tenant(company) on every tenant-owned model."""


class TenantModel(TimeStampedModel):
    """Abstract base for all company-scoped domain entities."""

    company = models.ForeignKey(
        "accounts.Company",
        on_delete=models.CASCADE,
        related_name="%(app_label)s_%(class)s_set",
        db_index=True,
    )

    objects = TenantManager()

    class Meta:
        abstract = True


class AuditLog(TenantModel):
    """Immutable audit trail for movements, user/role changes, and settings updates."""

    class Action(models.TextChoices):
        MOVEMENT_RECORDED = "MOVEMENT_RECORDED", "Stock Movement Recorded"
        USER_INVITED = "USER_INVITED", "User Invited"
        INVITE_REVOKED = "INVITE_REVOKED", "Invite Revoked"
        INVITE_ACCEPTED = "INVITE_ACCEPTED", "Invite Accepted"
        USER_ROLE_CHANGED = "USER_ROLE_CHANGED", "User Role Changed"
        USER_STATUS_CHANGED = "USER_STATUS_CHANGED", "User Status Changed"
        TENANT_SETTINGS_UPDATED = "TENANT_SETTINGS_UPDATED", "Tenant Settings Updated"
        PRODUCT_CREATED = "PRODUCT_CREATED", "Product Created"
        PRODUCT_UPDATED = "PRODUCT_UPDATED", "Product Updated"
        WAREHOUSE_CREATED = "WAREHOUSE_CREATED", "Warehouse Created"
        WAREHOUSE_UPDATED = "WAREHOUSE_UPDATED", "Warehouse Updated"
        SUPPLIER_CREATED = "SUPPLIER_CREATED", "Supplier Created"
        SUPPLIER_UPDATED = "SUPPLIER_UPDATED", "Supplier Updated"

    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="audit_logs",
    )
    action = models.CharField(max_length=64, choices=Action.choices, db_index=True)
    entity_type = models.CharField(max_length=64, db_index=True)
    entity_id = models.CharField(max_length=64, blank=True, default="")
    summary = models.CharField(max_length=255)
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["company", "-created_at"]),
            models.Index(fields=["company", "action"]),
            models.Index(fields=["company", "entity_type"]),
        ]

    def __str__(self) -> str:
        return f"[{self.company_id}] {self.action}: {self.summary}"
