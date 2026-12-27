from decimal import Decimal
from unittest.mock import patch

import pytest
from django.core.exceptions import ValidationError

from apps.core.exceptions import InsufficientStockError
from apps.inventory.models import StockLevel, StockMovement
from apps.inventory.services import record_stock_movement
from apps.tests.conftest import auth_client


@pytest.mark.django_db
class TestStockMovementsAndLogic:
    def test_transfer_is_atomic_and_rolls_back_on_failure(self, tenant_a):
        record_stock_movement(
            company=tenant_a["company"],
            actor=tenant_a["admin"],
            product=tenant_a["product"],
            movement_type=StockMovement.MovementType.PURCHASE_IN,
            quantity=Decimal("10"),
            to_warehouse=tenant_a["wh1"],
            unit_cost=Decimal("10.00"),
        )
        initial_movements = StockMovement.objects.count()

        # Simulate DB failure right when creating the movement record after updating StockLevel rows
        with (
            patch(
                "apps.inventory.services.StockMovement.objects.create",
                side_effect=RuntimeError("Simulated database failure"),
            ),
            pytest.raises(RuntimeError, match="Simulated database failure"),
        ):
            record_stock_movement(
                company=tenant_a["company"],
                actor=tenant_a["admin"],
                product=tenant_a["product"],
                movement_type=StockMovement.MovementType.TRANSFER,
                quantity=Decimal("4"),
                from_warehouse=tenant_a["wh1"],
                to_warehouse=tenant_a["wh2"],
            )

        # Source and destination MUST be untouched, and no movement persisted
        wh1_level = StockLevel.objects.get(
            company=tenant_a["company"], product=tenant_a["product"], warehouse=tenant_a["wh1"]
        )
        assert wh1_level.quantity == Decimal("10.000")
        assert not StockLevel.objects.filter(
            company=tenant_a["company"], product=tenant_a["product"], warehouse=tenant_a["wh2"]
        ).exists()
        assert StockMovement.objects.count() == initial_movements

    def test_successful_transfer_updates_both_warehouses(self, tenant_a):
        record_stock_movement(
            company=tenant_a["company"],
            actor=tenant_a["admin"],
            product=tenant_a["product"],
            movement_type=StockMovement.MovementType.PURCHASE_IN,
            quantity=Decimal("15"),
            to_warehouse=tenant_a["wh1"],
            unit_cost=Decimal("10.00"),
        )
        record_stock_movement(
            company=tenant_a["company"],
            actor=tenant_a["manager"],
            product=tenant_a["product"],
            movement_type=StockMovement.MovementType.TRANSFER,
            quantity=Decimal("6"),
            from_warehouse=tenant_a["wh1"],
            to_warehouse=tenant_a["wh2"],
        )
        wh1 = StockLevel.objects.get(product=tenant_a["product"], warehouse=tenant_a["wh1"])
        wh2 = StockLevel.objects.get(product=tenant_a["product"], warehouse=tenant_a["wh2"])
        assert wh1.quantity == Decimal("9.000")
        assert wh2.quantity == Decimal("6.000")

    def test_negative_stock_rejected_when_disallowed(self, tenant_a):
        record_stock_movement(
            company=tenant_a["company"],
            actor=tenant_a["admin"],
            product=tenant_a["product"],
            movement_type=StockMovement.MovementType.PURCHASE_IN,
            quantity=Decimal("5"),
            to_warehouse=tenant_a["wh1"],
            unit_cost=Decimal("10.00"),
        )
        with pytest.raises(InsufficientStockError):
            record_stock_movement(
                company=tenant_a["company"],
                actor=tenant_a["staff"],
                product=tenant_a["product"],
                movement_type=StockMovement.MovementType.SALE_OUT,
                quantity=Decimal("8"),
                from_warehouse=tenant_a["wh1"],
            )
        # Also verify HTTP API returns 400 with consistent error format
        client = auth_client(tenant_a["staff"])
        resp = client.post(
            "/api/v1/movements/",
            {
                "product": str(tenant_a["product"].id),
                "movement_type": "SALE_OUT",
                "from_warehouse": str(tenant_a["wh1"].id),
                "quantity": "8",
            },
            format="json",
        )
        assert resp.status_code == 400
        assert resp.data["error"]["code"] == "insufficient_stock"

    def test_negative_stock_allowed_when_configured_per_tenant(self, tenant_b):
        # tenant_b has allow_negative_stock=True and 20 units
        movement = record_stock_movement(
            company=tenant_b["company"],
            actor=tenant_b["admin"],
            product=tenant_b["product"],
            movement_type=StockMovement.MovementType.SALE_OUT,
            quantity=Decimal("25"),
            from_warehouse=tenant_b["wh1"],
        )
        assert movement.quantity == Decimal("25.000")
        level = StockLevel.objects.get(product=tenant_b["product"], warehouse=tenant_b["wh1"])
        assert level.quantity == Decimal("-5.000")

    def test_weighted_average_cost_and_valuation_report(self, tenant_a):
        # 10 units @ $10 = $100
        record_stock_movement(
            company=tenant_a["company"],
            actor=tenant_a["admin"],
            product=tenant_a["product"],
            movement_type=StockMovement.MovementType.PURCHASE_IN,
            quantity=Decimal("10"),
            to_warehouse=tenant_a["wh1"],
            unit_cost=Decimal("10.00"),
        )
        # 10 units @ $20 = $200 => WAC = ($100 + $200) / 20 = $15.00
        record_stock_movement(
            company=tenant_a["company"],
            actor=tenant_a["admin"],
            product=tenant_a["product"],
            movement_type=StockMovement.MovementType.PURCHASE_IN,
            quantity=Decimal("10"),
            to_warehouse=tenant_a["wh2"],
            unit_cost=Decimal("20.00"),
        )
        tenant_a["product"].refresh_from_db()
        assert tenant_a["product"].avg_cost == Decimal("15.0000")

        client = auth_client(tenant_a["manager"])
        resp = client.get("/api/v1/reports/valuation/")
        assert resp.status_code == 200
        assert resp.data["totals"]["total_inventory_value"] == "300.00"

    def test_movement_ledger_is_immutable(self, tenant_a):
        movement = record_stock_movement(
            company=tenant_a["company"],
            actor=tenant_a["admin"],
            product=tenant_a["product"],
            movement_type=StockMovement.MovementType.PURCHASE_IN,
            quantity=Decimal("5"),
            to_warehouse=tenant_a["wh1"],
            unit_cost=Decimal("10.00"),
        )
        # Model-level protection
        movement.quantity = Decimal("99")
        with pytest.raises(ValidationError):
            movement.save()
        with pytest.raises(ValidationError):
            movement.delete()

        # API-level protection
        client = auth_client(tenant_a["admin"])
        assert (
            client.patch(
                f"/api/v1/movements/{movement.id}/", {"quantity": "99"}, format="json"
            ).status_code
            == 405
        )
        assert client.delete(f"/api/v1/movements/{movement.id}/").status_code == 405
