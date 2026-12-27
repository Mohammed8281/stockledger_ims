import pytest

from apps.accounts.models import Invite
from apps.tests.conftest import auth_client


@pytest.mark.django_db
class TestTenantIsolation:
    def test_list_endpoints_never_leak_other_tenant_data(self, tenant_a, tenant_b):
        client = auth_client(tenant_a["admin"])

        products_resp = client.get("/api/v1/products/")
        assert products_resp.status_code == 200
        ids = {item["id"] for item in products_resp.data["results"]}
        assert str(tenant_a["product"].id) in ids
        assert str(tenant_b["product"].id) not in ids

        wh_resp = client.get("/api/v1/warehouses/")
        wh_ids = {item["id"] for item in wh_resp.data["results"]}
        assert str(tenant_a["wh1"].id) in wh_ids
        assert str(tenant_b["wh1"].id) not in wh_ids

        sup_resp = client.get("/api/v1/suppliers/")
        sup_ids = {item["id"] for item in sup_resp.data["results"]}
        assert str(tenant_a["supplier"].id) in sup_ids
        assert str(tenant_b["supplier"].id) not in sup_ids

        users_resp = client.get("/api/v1/users/")
        user_ids = {item["id"] for item in users_resp.data["results"]}
        assert str(tenant_a["admin"].id) in user_ids
        assert str(tenant_b["admin"].id) not in user_ids

    def test_cross_tenant_detail_read_and_write_return_404(self, tenant_a, tenant_b):
        client = auth_client(tenant_a["admin"])

        assert client.get(f"/api/v1/products/{tenant_b['product'].id}/").status_code == 404
        assert (
            client.patch(
                f"/api/v1/products/{tenant_b['product'].id}/",
                {"name": "Hacked"},
                format="json",
            ).status_code
            == 404
        )
        assert client.delete(f"/api/v1/products/{tenant_b['product'].id}/").status_code == 404
        assert client.get(f"/api/v1/warehouses/{tenant_b['wh1'].id}/").status_code == 404
        assert client.get(f"/api/v1/warehouses/{tenant_b['wh1'].id}/stock/").status_code == 404
        assert client.get(f"/api/v1/suppliers/{tenant_b['supplier'].id}/").status_code == 404
        assert client.get(f"/api/v1/users/{tenant_b['admin'].id}/").status_code == 404

    def test_cross_tenant_fk_injection_in_movement_is_rejected(self, tenant_a, tenant_b):
        client = auth_client(tenant_a["admin"])

        # Attempt to record movement using Company B's product inside Company A's warehouse
        resp = client.post(
            "/api/v1/movements/",
            {
                "product": str(tenant_b["product"].id),
                "movement_type": "PURCHASE_IN",
                "to_warehouse": str(tenant_a["wh1"].id),
                "quantity": "5",
            },
            format="json",
        )
        assert resp.status_code == 400
        assert "error" in resp.data

        # Attempt to transfer from Company A warehouse into Company B warehouse
        resp2 = client.post(
            "/api/v1/movements/",
            {
                "product": str(tenant_a["product"].id),
                "movement_type": "TRANSFER",
                "from_warehouse": str(tenant_a["wh1"].id),
                "to_warehouse": str(tenant_b["wh1"].id),
                "quantity": "1",
            },
            format="json",
        )
        assert resp2.status_code == 400

    def test_cross_tenant_invite_revoke_returns_404(self, tenant_a, tenant_b):
        raw_token = Invite.generate_raw_token()
        invite_b = Invite.objects.create(
            company=tenant_b["company"],
            email="new@b.test",
            role="STAFF",
            token_hash=Invite.hash_token(raw_token),
            expires_at=Invite.default_expiry(),
            invited_by=tenant_b["admin"],
        )
        client = auth_client(tenant_a["admin"])
        resp = client.delete(f"/api/v1/users/invites/{invite_b.id}/")
        assert resp.status_code == 404

    def test_duplicate_sku_allowed_across_different_tenants(self, tenant_a, tenant_b):
        client_b = auth_client(tenant_b["admin"])
        resp = client_b.post(
            "/api/v1/products/",
            {
                "sku": tenant_a["product"].sku,
                "name": "Company B Same SKU",
                "unit_of_measure": "pcs",
                "cost_price": "15.00",
                "selling_price": "30.00",
                "reorder_level": "5",
            },
            format="json",
        )
        assert resp.status_code == 201
