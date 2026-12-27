from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.db.models import Sum
from rest_framework.exceptions import PermissionDenied

from apps.accounts.models import User
from apps.core.audit import record_audit
from apps.core.exceptions import DomainError, InsufficientStockError
from apps.core.models import AuditLog
from apps.inventory.models import Product, StockLevel, StockMovement, Supplier, Warehouse

QTY_QUANT = Decimal("0.001")
COST_QUANT = Decimal("0.0001")
STAFF_ALLOWED_MOVEMENTS = {
    StockMovement.MovementType.PURCHASE_IN,
    StockMovement.MovementType.SALE_OUT,
}


def _validate_tenant_ownership(company, product, from_warehouse, to_warehouse, supplier):
    if product.company_id != company.id:
        raise DomainError("Product does not belong to your company.")
    if from_warehouse and from_warehouse.company_id != company.id:
        raise DomainError("Source warehouse does not belong to your company.")
    if to_warehouse and to_warehouse.company_id != company.id:
        raise DomainError("Destination warehouse does not belong to your company.")
    if supplier and supplier.company_id != company.id:
        raise DomainError("Supplier does not belong to your company.")


def _validate_movement_shape(
    movement_type: str,
    from_warehouse: Warehouse | None,
    to_warehouse: Warehouse | None,
    supplier: Supplier | None,
    quantity: Decimal,
):
    if quantity <= 0:
        raise DomainError({"quantity": "Quantity must be greater than zero."})

    if movement_type == StockMovement.MovementType.PURCHASE_IN:
        if not to_warehouse:
            raise DomainError(
                {"to_warehouse": "Destination warehouse is required for PURCHASE_IN."}
            )
        if from_warehouse:
            raise DomainError({"from_warehouse": "Source warehouse must be empty for PURCHASE_IN."})

    elif movement_type == StockMovement.MovementType.SALE_OUT:
        if not from_warehouse:
            raise DomainError({"from_warehouse": "Source warehouse is required for SALE_OUT."})
        if to_warehouse:
            raise DomainError({"to_warehouse": "Destination warehouse must be empty for SALE_OUT."})
        if supplier:
            raise DomainError({"supplier": "Supplier can only be linked to PURCHASE_IN movements."})

    elif movement_type == StockMovement.MovementType.TRANSFER:
        if not from_warehouse or not to_warehouse:
            raise DomainError("Both source and destination warehouses are required for TRANSFER.")
        if from_warehouse.id == to_warehouse.id:
            raise DomainError("Source and destination warehouses must be different for TRANSFER.")
        if supplier:
            raise DomainError({"supplier": "Supplier can only be linked to PURCHASE_IN movements."})

    elif movement_type in {
        StockMovement.MovementType.ADJUSTMENT,
        StockMovement.MovementType.RETURN,
    }:
        if bool(from_warehouse) == bool(to_warehouse):
            raise DomainError(
                "Provide exactly one of from_warehouse (decrease) or to_warehouse "
                f"(increase) for {movement_type}."
            )
        if supplier:
            raise DomainError({"supplier": "Supplier can only be linked to PURCHASE_IN movements."})

    else:
        raise DomainError({"movement_type": f"Unsupported movement type: {movement_type}."})


def _get_or_create_locked_stock_level(company, product, warehouse) -> StockLevel:
    level, _ = StockLevel.objects.select_for_update().get_or_create(
        company=company,
        product=product,
        warehouse=warehouse,
        defaults={"quantity": Decimal("0.000")},
    )
    return level


@transaction.atomic
def record_stock_movement(
    *,
    company,
    actor: User,
    product: Product,
    movement_type: str,
    quantity: Decimal,
    from_warehouse: Warehouse | None = None,
    to_warehouse: Warehouse | None = None,
    supplier: Supplier | None = None,
    unit_cost: Decimal | None = None,
    reference_number: str = "",
    note: str = "",
) -> StockMovement:
    """
    Atomically record an immutable stock movement, update denormalised StockLevel rows,
    recalculate weighted average cost on inbound purchases, enforce negative-stock policy,
    and write an AuditLog entry.
    """
    if actor.company_id != company.id:
        raise PermissionDenied("Actor does not belong to this company.")

    if actor.role == User.Role.STAFF and movement_type not in STAFF_ALLOWED_MOVEMENTS:
        raise PermissionDenied(
            "Staff users can only record stock in/out movements (PURCHASE_IN, SALE_OUT)."
        )

    quantity = Decimal(quantity).quantize(QTY_QUANT, rounding=ROUND_HALF_UP)
    _validate_tenant_ownership(company, product, from_warehouse, to_warehouse, supplier)
    _validate_movement_shape(movement_type, from_warehouse, to_warehouse, supplier, quantity)

    # Lock product row first so concurrent inbound movements serialize WAC calculations.
    locked_product = Product.objects.select_for_update().get(pk=product.pk, company=company)

    # Lock StockLevel rows in deterministic warehouse ID order to prevent deadlocks
    # when concurrent opposing transfers (A->B and B->A) happen simultaneously.
    warehouses_to_lock = sorted(
        {wh.id: wh for wh in (from_warehouse, to_warehouse) if wh is not None}.values(),
        key=lambda wh: str(wh.id),
    )
    locked_levels: dict = {
        wh.id: _get_or_create_locked_stock_level(company, locked_product, wh)
        for wh in warehouses_to_lock
    }

    # Resolve unit_cost
    if unit_cost is not None:
        resolved_unit_cost = Decimal(unit_cost).quantize(COST_QUANT, rounding=ROUND_HALF_UP)
        if resolved_unit_cost < 0:
            raise DomainError({"unit_cost": "Unit cost cannot be negative."})
    elif movement_type == StockMovement.MovementType.PURCHASE_IN:
        resolved_unit_cost = locked_product.cost_price.quantize(COST_QUANT, rounding=ROUND_HALF_UP)
    else:
        resolved_unit_cost = locked_product.avg_cost.quantize(COST_QUANT, rounding=ROUND_HALF_UP)

    # Calculate current total stock before mutation (needed for weighted average cost)
    total_before = StockLevel.objects.for_tenant(company).filter(product=locked_product).aggregate(
        total=Sum("quantity")
    )["total"] or Decimal("0.000")

    # Deduct from source warehouse if applicable
    if from_warehouse is not None:
        src_level = locked_levels[from_warehouse.id]
        new_src_qty = src_level.quantity - quantity
        if not company.allow_negative_stock and new_src_qty < 0:
            raise InsufficientStockError(
                f"Insufficient stock for {locked_product.sku} in {from_warehouse.code}. "
                f"Available: {src_level.quantity}, requested: {quantity}."
            )
        src_level.quantity = new_src_qty
        src_level.save(update_fields=["quantity", "updated_at"])

    # Add to destination warehouse if applicable
    if to_warehouse is not None:
        dst_level = locked_levels[to_warehouse.id]
        dst_level.quantity = dst_level.quantity + quantity
        dst_level.save(update_fields=["quantity", "updated_at"])

    # Update moving weighted average cost on PURCHASE_IN (or positive RETURN with explicit cost)
    should_update_wac = movement_type == StockMovement.MovementType.PURCHASE_IN or (
        movement_type == StockMovement.MovementType.RETURN
        and to_warehouse is not None
        and unit_cost is not None
    )
    if should_update_wac and to_warehouse is not None:
        effective_existing_qty = max(total_before, Decimal("0.000"))
        new_total_qty = effective_existing_qty + quantity
        if new_total_qty > 0:
            weighted_value = (effective_existing_qty * locked_product.avg_cost) + (
                quantity * resolved_unit_cost
            )
            locked_product.avg_cost = (weighted_value / new_total_qty).quantize(
                COST_QUANT, rounding=ROUND_HALF_UP
            )
            if movement_type == StockMovement.MovementType.PURCHASE_IN and resolved_unit_cost > 0:
                locked_product.cost_price = resolved_unit_cost.quantize(
                    Decimal("0.01"), rounding=ROUND_HALF_UP
                )
            locked_product.save(update_fields=["avg_cost", "cost_price", "updated_at"])

    movement = StockMovement.objects.create(
        company=company,
        product=locked_product,
        from_warehouse=from_warehouse,
        to_warehouse=to_warehouse,
        supplier=supplier if movement_type == StockMovement.MovementType.PURCHASE_IN else None,
        movement_type=movement_type,
        quantity=quantity,
        unit_cost=resolved_unit_cost,
        reference_number=reference_number.strip(),
        note=note.strip(),
        created_by=actor,
    )

    direction_parts = []
    if from_warehouse:
        direction_parts.append(f"from {from_warehouse.code}")
    if to_warehouse:
        direction_parts.append(f"to {to_warehouse.code}")
    direction_str = " ".join(direction_parts)

    record_audit(
        company=company,
        actor=actor,
        action=AuditLog.Action.MOVEMENT_RECORDED,
        entity_type="StockMovement",
        entity_id=movement.id,
        summary=f"{movement_type}: {quantity} x {locked_product.sku} {direction_str}".strip(),
        metadata={
            "movement_type": movement_type,
            "product_sku": locked_product.sku,
            "quantity": str(quantity),
            "unit_cost": str(resolved_unit_cost),
            "from_warehouse": from_warehouse.code if from_warehouse else None,
            "to_warehouse": to_warehouse.code if to_warehouse else None,
            "reference_number": movement.reference_number,
        },
    )

    return movement
