from unittest.mock import patch

import pytest
from django.core.cache import cache
from rest_framework.throttling import ScopedRateThrottle

from apps.accounts.models import User
from apps.core.models import AuditLog
from apps.tests.conftest import auth_client


@pytest.mark.django_db
class TestThrottlingAndAudit:
    def test_role_change_and_deactivation_are_audited(self, tenant_a):
        client = auth_client(tenant_a["admin"])
        staff = tenant_a["staff"]

        resp = client.patch(
            f"/api/v1/users/{staff.id}/",
            {"role": User.Role.MANAGER, "is_active": False},
            format="json",
        )
        assert resp.status_code == 200
        assert resp.data["role"] == User.Role.MANAGER
        assert resp.data["is_active"] is False

        assert AuditLog.objects.filter(
            company=tenant_a["company"],
            action=AuditLog.Action.USER_ROLE_CHANGED,
            entity_id=str(staff.id),
        ).exists()
        assert AuditLog.objects.filter(
            company=tenant_a["company"],
            action=AuditLog.Action.USER_STATUS_CHANGED,
            entity_id=str(staff.id),
        ).exists()

    def test_admin_cannot_deactivate_or_demote_self(self, tenant_a):
        client = auth_client(tenant_a["admin"])
        admin = tenant_a["admin"]
        assert (
            client.patch(
                f"/api/v1/users/{admin.id}/", {"is_active": False}, format="json"
            ).status_code
            == 400
        )
        assert (
            client.patch(f"/api/v1/users/{admin.id}/", {"role": "STAFF"}, format="json").status_code
            == 400
        )

    def test_auth_login_endpoint_is_rate_limited(self, api_client):
        cache.clear()
        with patch.dict(ScopedRateThrottle.THROTTLE_RATES, {"auth": "3/minute"}):
            statuses = []
            for _ in range(4):
                resp = api_client.post(
                    "/api/v1/auth/login/",
                    {"email": "nonexistent@example.com", "password": "wrongpassword"},
                    format="json",
                )
                statuses.append(resp.status_code)
            assert statuses[-1] == 429
            assert resp.data["error"]["code"] == "throttled"
        cache.clear()
