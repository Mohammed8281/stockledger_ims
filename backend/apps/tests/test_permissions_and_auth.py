from decimal import Decimal

import pytest

from apps.core.models import AuditLog
from apps.inventory.models import StockMovement
from apps.inventory.services import record_stock_movement
from apps.tests.conftest import auth_client


@pytest.mark.django_db
class TestRolePermissionsAndAuthFlow:
    def test_staff_can_read_products_and_record_in_out_only(self, tenant_a):
        client = auth_client(tenant_a["staff"])

        # Can read products & warehouses
        assert client.get("/api/v1/products/").status_code == 200
        assert client.get("/api/v1/warehouses/").status_code == 200

        # Cannot create/edit/delete products or warehouses
        assert (
            client.post(
                "/api/v1/products/",
                {"sku": "NEW-1", "name": "Blocked", "unit_of_measure": "pcs"},
                format="json",
            ).status_code
            == 403
        )
        assert (
            client.patch(
                f"/api/v1/products/{tenant_a['product'].id}/",
                {"name": "Nope"},
                format="json",
            ).status_code
            == 403
        )
        assert (
            client.post(
                "/api/v1/warehouses/",
                {"name": "Nope", "code": "NOPE"},
                format="json",
            ).status_code
            == 403
        )

        # Cannot access users, settings PATCH, reports, or audit logs
        assert client.get("/api/v1/users/").status_code == 403
        assert (
            client.patch(
                "/api/v1/tenant/settings/", {"allow_negative_stock": True}, format="json"
            ).status_code
            == 403
        )
        assert client.get("/api/v1/reports/valuation/").status_code == 403
        assert client.get("/api/v1/reports/low-stock/").status_code == 403
        assert client.get("/api/v1/audit-logs/").status_code == 403

        # Can record PURCHASE_IN and SALE_OUT
        in_resp = client.post(
            "/api/v1/movements/",
            {
                "product": str(tenant_a["product"].id),
                "movement_type": "PURCHASE_IN",
                "to_warehouse": str(tenant_a["wh1"].id),
                "quantity": "10",
            },
            format="json",
        )
        assert in_resp.status_code == 201

        out_resp = client.post(
            "/api/v1/movements/",
            {
                "product": str(tenant_a["product"].id),
                "movement_type": "SALE_OUT",
                "from_warehouse": str(tenant_a["wh1"].id),
                "quantity": "3",
            },
            format="json",
        )
        assert out_resp.status_code == 201

        # Cannot record TRANSFER or ADJUSTMENT
        transfer_resp = client.post(
            "/api/v1/movements/",
            {
                "product": str(tenant_a["product"].id),
                "movement_type": "TRANSFER",
                "from_warehouse": str(tenant_a["wh1"].id),
                "to_warehouse": str(tenant_a["wh2"].id),
                "quantity": "2",
            },
            format="json",
        )
        assert transfer_resp.status_code == 403

        adj_resp = client.post(
            "/api/v1/movements/",
            {
                "product": str(tenant_a["product"].id),
                "movement_type": "ADJUSTMENT",
                "to_warehouse": str(tenant_a["wh1"].id),
                "quantity": "2",
            },
            format="json",
        )
        assert adj_resp.status_code == 403

    def test_manager_can_manage_inventory_and_reports_but_not_users_or_settings(self, tenant_a):
        client = auth_client(tenant_a["manager"])

        assert (
            client.post(
                "/api/v1/products/",
                {
                    "sku": "MGR-01",
                    "name": "Manager Product",
                    "unit_of_measure": "pcs",
                    "cost_price": "5.00",
                    "selling_price": "12.00",
                    "reorder_level": "4",
                },
                format="json",
            ).status_code
            == 201
        )

        assert client.get("/api/v1/reports/valuation/").status_code == 200
        assert client.get("/api/v1/reports/stock-summary/").status_code == 200
        assert client.get("/api/v1/reports/low-stock/").status_code == 200
        assert client.get("/api/v1/reports/movement-history/").status_code == 200

        # Cannot manage users or tenant settings
        assert client.get("/api/v1/users/").status_code == 403
        assert (
            client.patch(
                "/api/v1/tenant/settings/", {"allow_negative_stock": True}, format="json"
            ).status_code
            == 403
        )

    def test_signup_login_and_invite_flow_with_audit_logs(self, api_client):
        signup_resp = api_client.post(
            "/api/v1/auth/signup/",
            {
                "company_name": "Fresh Co",
                "full_name": "Founder User",
                "email": "founder@fresh.test",
                "password": "StrongPassword!123",
            },
            format="json",
        )
        assert signup_resp.status_code == 201
        access = signup_resp.data["access"]

        api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
        invite_resp = api_client.post(
            "/api/v1/users/invites/",
            {"email": "invitee@fresh.test", "role": "MANAGER"},
            format="json",
        )
        assert invite_resp.status_code == 201
        raw_token = invite_resp.data["invite_token"]

        # Unauthenticated validate & accept
        api_client.credentials()
        val_resp = api_client.get(f"/api/v1/auth/invites/validate/?token={raw_token}")
        assert val_resp.status_code == 200
        assert val_resp.data["company_name"] == "Fresh Co"

        accept_resp = api_client.post(
            "/api/v1/auth/invites/accept/",
            {
                "token": raw_token,
                "full_name": "New Manager",
                "password": "StrongPassword!123",
            },
            format="json",
        )
        assert accept_resp.status_code == 201
        assert accept_resp.data["user"]["role"] == "MANAGER"

        # Reusing the same invite token fails
        reuse_resp = api_client.post(
            "/api/v1/auth/invites/accept/",
            {
                "token": raw_token,
                "full_name": "Duplicate",
                "password": "StrongPassword!123",
            },
            format="json",
        )
        assert reuse_resp.status_code == 400

        # Audit logs recorded invite creation and acceptance
        assert AuditLog.objects.filter(action=AuditLog.Action.USER_INVITED).exists()
        assert AuditLog.objects.filter(action=AuditLog.Action.INVITE_ACCEPTED).exists()

    def test_low_stock_detection_across_multiple_warehouses(self, tenant_a):
        # Reorder level is 10; 4 in WH1 + 6 in WH2 = 10 (<= reorder level => LOW)
        record_stock_movement(
            company=tenant_a["company"],
            actor=tenant_a["admin"],
            product=tenant_a["product"],
            movement_type=StockMovement.MovementType.PURCHASE_IN,
            quantity=Decimal("4"),
            to_warehouse=tenant_a["wh1"],
        )
        record_stock_movement(
            company=tenant_a["company"],
            actor=tenant_a["admin"],
            product=tenant_a["product"],
            movement_type=StockMovement.MovementType.PURCHASE_IN,
            quantity=Decimal("6"),
            to_warehouse=tenant_a["wh2"],
        )
        client = auth_client(tenant_a["admin"])
        low_resp = client.get("/api/v1/reports/low-stock/")
        assert low_resp.status_code == 200
        assert low_resp.data["count"] == 1

        # Add 1 more => total 11 (> reorder level => NOT low)
        record_stock_movement(
            company=tenant_a["company"],
            actor=tenant_a["admin"],
            product=tenant_a["product"],
            movement_type=StockMovement.MovementType.PURCHASE_IN,
            quantity=Decimal("1"),
            to_warehouse=tenant_a["wh1"],
        )
        low_resp2 = client.get("/api/v1/reports/low-stock/")
        assert low_resp2.data["count"] == 0
