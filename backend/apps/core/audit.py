from typing import Any

from apps.core.models import AuditLog


def record_audit(
    *,
    company,
    actor,
    action: str,
    entity_type: str,
    entity_id: Any = "",
    summary: str,
    metadata: dict[str, Any] | None = None,
) -> AuditLog:
    """Persist an immutable AuditLog entry within the current transaction."""
    return AuditLog.objects.create(
        company=company,
        actor=actor if (actor and getattr(actor, "is_authenticated", False)) else None,
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id) if entity_id is not None else "",
        summary=summary[:255],
        metadata=metadata or {},
    )
