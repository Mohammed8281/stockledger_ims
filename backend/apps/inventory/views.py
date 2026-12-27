from decimal import Decimal

from django.db.models import (
    Count,
    DecimalField,
    ExpressionWrapper,
    F,
    Q,
    Sum,
    Value,
)
from django.db.models.functions import Coalesce
from django_filters.rest_framework import DjangoFilterBackend
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import filters, mixins, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.audit import record_audit
from apps.core.mixins import TenantViewSetMixin
from apps.core.models import AuditLog
from apps.core.permissions import (
    IsAdminOrManager,
    IsAdminOrManagerOrReadOnly,
    IsTenantMember,
)
from apps.inventory.filters import ProductFilter, StockLevelFilter, StockMovementFilter
from apps.inventory.models import Category, Product, StockLevel, StockMovement, Supplier, Warehouse
from apps.inventory.serializers import (
    CategorySerializer,
    ProductSerializer,
    StockLevelSerializer,
    StockMovementSerializer,
    SupplierSerializer,
    WarehouseSerializer,
)

QTY_FIELD = DecimalField(max_digits=14, decimal_places=3)
VAL_FIELD = DecimalField(max_digits=18, decimal_places=4)


class CategoryViewSet(TenantViewSetMixin, viewsets.ModelViewSet):
    """Flat product categories scoped per tenant."""

    queryset = Category.objects.annotate(product_count=Count("products"))
    serializer_class = CategorySerializer
    permission_classes = [IsAdminOrManagerOrReadOnly]
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = ["name", "description"]
    ordering_fields = ["name", "created_at"]
    ordering = ["name"]


class SupplierViewSet(TenantViewSetMixin, viewsets.ModelViewSet):
    """Supplier CRUD linked to PURCHASE_IN stock movements."""

    queryset = Supplier.objects.all()
    serializer_class = SupplierSerializer
    permission_classes = [IsAdminOrManagerOrReadOnly]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ["is_active"]
    search_fields = ["name", "contact_name", "email", "phone"]
    ordering_fields = ["name", "created_at"]
    ordering = ["name"]

    def perform_create(self, serializer):
        supplier = serializer.save(company=self.request.user.company)
        record_audit(
            company=self.request.user.company,
            actor=self.request.user,
            action=AuditLog.Action.SUPPLIER_CREATED,
            entity_type="Supplier",
            entity_id=supplier.id,
            summary=f"Created supplier {supplier.name}",
        )

    def perform_update(self, serializer):
        supplier = serializer.save()
        record_audit(
            company=self.request.user.company,
            actor=self.request.user,
            action=AuditLog.Action.SUPPLIER_UPDATED,
            entity_type="Supplier",
            entity_id=supplier.id,
            summary=f"Updated supplier {supplier.name}",
        )


class WarehouseViewSet(TenantViewSetMixin, viewsets.ModelViewSet):
    """Warehouses / stock locations with per-warehouse stock summaries."""

    queryset = Warehouse.objects.all()
    serializer_class = WarehouseSerializer
    permission_classes = [IsAdminOrManagerOrReadOnly]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ["is_active"]
    search_fields = ["name", "code", "address"]
    ordering_fields = ["name", "code", "created_at"]
    ordering = ["name"]

    def get_queryset(self):
        return (
            super()
            .get_queryset()
            .annotate(
                total_skus=Count(
                    "stock_levels",
                    filter=Q(stock_levels__quantity__gt=0),
                ),
                total_quantity=Coalesce(
                    Sum("stock_levels__quantity"),
                    Value(Decimal("0.000")),
                    output_field=QTY_FIELD,
                ),
                total_value=Coalesce(
                    Sum(
                        ExpressionWrapper(
                            F("stock_levels__quantity") * F("stock_levels__product__avg_cost"),
                            output_field=VAL_FIELD,
                        )
                    ),
                    Value(Decimal("0.0000")),
                    output_field=VAL_FIELD,
                ),
            )
        )

    def perform_create(self, serializer):
        warehouse = serializer.save(company=self.request.user.company)
        record_audit(
            company=self.request.user.company,
            actor=self.request.user,
            action=AuditLog.Action.WAREHOUSE_CREATED,
            entity_type="Warehouse",
            entity_id=warehouse.id,
            summary=f"Created warehouse {warehouse.code} - {warehouse.name}",
        )

    def perform_update(self, serializer):
        warehouse = serializer.save()
        record_audit(
            company=self.request.user.company,
            actor=self.request.user,
            action=AuditLog.Action.WAREHOUSE_UPDATED,
            entity_type="Warehouse",
            entity_id=warehouse.id,
            summary=f"Updated warehouse {warehouse.code} - {warehouse.name}",
        )

    @extend_schema(responses=StockLevelSerializer(many=True), tags=["Warehouses"])
    @action(detail=True, methods=["get"], url_path="stock")
    def stock(self, request, pk=None):
        warehouse = self.get_object()
        levels = (
            StockLevel.objects.for_tenant(request.user.company)
            .filter(warehouse=warehouse)
            .select_related("product", "warehouse")
            .order_by("product__name")
        )
        return Response(StockLevelSerializer(levels, many=True).data)


class ProductViewSet(TenantViewSetMixin, viewsets.ModelViewSet):
    """Products (SKUs) with search, filtering, ordering, low-stock flag, and stock breakdown."""

    queryset = Product.objects.select_related("category").all()
    serializer_class = ProductSerializer
    permission_classes = [IsAdminOrManagerOrReadOnly]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_class = ProductFilter
    search_fields = ["sku", "name", "barcode", "category__name"]
    ordering_fields = [
        "name",
        "sku",
        "cost_price",
        "selling_price",
        "avg_cost",
        "total_stock",
        "created_at",
    ]
    ordering = ["name"]

    def get_queryset(self):
        return (
            super()
            .get_queryset()
            .annotate(
                total_stock=Coalesce(
                    Sum("stock_levels__quantity"),
                    Value(Decimal("0.000")),
                    output_field=QTY_FIELD,
                )
            )
        )

    def perform_create(self, serializer):
        product = serializer.save(company=self.request.user.company)
        record_audit(
            company=self.request.user.company,
            actor=self.request.user,
            action=AuditLog.Action.PRODUCT_CREATED,
            entity_type="Product",
            entity_id=product.id,
            summary=f"Created product {product.sku} - {product.name}",
        )

    def perform_update(self, serializer):
        product = serializer.save()
        record_audit(
            company=self.request.user.company,
            actor=self.request.user,
            action=AuditLog.Action.PRODUCT_UPDATED,
            entity_type="Product",
            entity_id=product.id,
            summary=f"Updated product {product.sku} - {product.name}",
        )

    @extend_schema(responses=StockLevelSerializer(many=True), tags=["Products"])
    @action(detail=True, methods=["get"], url_path="stock")
    def stock(self, request, pk=None):
        product = self.get_object()
        levels = (
            StockLevel.objects.for_tenant(request.user.company)
            .filter(product=product)
            .select_related("product", "warehouse")
            .order_by("warehouse__name")
        )
        return Response(StockLevelSerializer(levels, many=True).data)


class StockLevelViewSet(TenantViewSetMixin, viewsets.ReadOnlyModelViewSet):
    """Read-only denormalised stock levels per product per warehouse."""

    queryset = StockLevel.objects.select_related("product", "warehouse").all()
    serializer_class = StockLevelSerializer
    permission_classes = [IsTenantMember]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_class = StockLevelFilter
    search_fields = ["product__sku", "product__name", "warehouse__code", "warehouse__name"]
    ordering_fields = ["quantity", "updated_at", "product__name", "warehouse__name"]
    ordering = ["product__name", "warehouse__name"]


class StockMovementViewSet(
    TenantViewSetMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    viewsets.GenericViewSet,
):
    """
    Immutable stock movement ledger (list, retrieve, create ONLY).
    PUT, PATCH, and DELETE are intentionally disabled.
    Staff can create PURCHASE_IN and SALE_OUT only (enforced in record_stock_movement service).
    """

    queryset = StockMovement.objects.select_related(
        "product", "from_warehouse", "to_warehouse", "supplier", "created_by"
    ).all()
    serializer_class = StockMovementSerializer
    permission_classes = [IsTenantMember]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_class = StockMovementFilter
    search_fields = ["reference_number", "note", "product__sku", "product__name"]
    ordering_fields = ["created_at", "quantity", "unit_cost", "movement_type"]
    ordering = ["-created_at"]


# --- Reports ---


class DashboardReportView(APIView):
    """High-level KPI summary and recent movements for the dashboard."""

    permission_classes = [IsTenantMember]

    @extend_schema(tags=["Reports"])
    def get(self, request):
        company = request.user.company
        products_qs = Product.objects.for_tenant(company).annotate(
            total_stock=Coalesce(
                Sum("stock_levels__quantity"),
                Value(Decimal("0.000")),
                output_field=QTY_FIELD,
            )
        )
        active_products = products_qs.filter(is_active=True)
        total_skus = active_products.count()
        low_stock_count = active_products.filter(total_stock__lte=F("reorder_level")).count()

        total_value = StockLevel.objects.for_tenant(company).aggregate(
            val=Coalesce(
                Sum(
                    ExpressionWrapper(
                        F("quantity") * F("product__avg_cost"),
                        output_field=VAL_FIELD,
                    )
                ),
                Value(Decimal("0.0000")),
                output_field=VAL_FIELD,
            )
        )["val"] or Decimal("0.00")
        total_units = StockLevel.objects.for_tenant(company).aggregate(
            qty=Coalesce(Sum("quantity"), Value(Decimal("0.000")), output_field=QTY_FIELD)
        )["qty"] or Decimal("0.000")
        warehouse_count = Warehouse.objects.for_tenant(company).filter(is_active=True).count()
        recent_movements = (
            StockMovement.objects.for_tenant(company)
            .select_related("product", "from_warehouse", "to_warehouse", "supplier", "created_by")
            .order_by("-created_at")[:8]
        )

        return Response(
            {
                "total_skus": total_skus,
                "warehouse_count": warehouse_count,
                "low_stock_count": low_stock_count,
                "total_units": str(total_units.quantize(Decimal("0.001"))),
                "total_stock_value": str(total_value.quantize(Decimal("0.01"))),
                "recent_movements": StockMovementSerializer(recent_movements, many=True).data,
            }
        )


class StockSummaryReportView(APIView):
    """Stock summary grouped by warehouse (Admin & Manager)."""

    permission_classes = [IsAdminOrManager]

    @extend_schema(tags=["Reports"])
    def get(self, request):
        company = request.user.company
        warehouses = (
            Warehouse.objects.for_tenant(company)
            .annotate(
                sku_count=Count("stock_levels", filter=Q(stock_levels__quantity__gt=0)),
                total_units=Coalesce(
                    Sum("stock_levels__quantity"),
                    Value(Decimal("0.000")),
                    output_field=QTY_FIELD,
                ),
                total_value=Coalesce(
                    Sum(
                        ExpressionWrapper(
                            F("stock_levels__quantity") * F("stock_levels__product__avg_cost"),
                            output_field=VAL_FIELD,
                        )
                    ),
                    Value(Decimal("0.0000")),
                    output_field=VAL_FIELD,
                ),
            )
            .order_by("name")
        )
        items = [
            {
                "warehouse_id": str(wh.id),
                "warehouse_code": wh.code,
                "warehouse_name": wh.name,
                "is_active": wh.is_active,
                "sku_count": wh.sku_count,
                "total_units": str(wh.total_units.quantize(Decimal("0.001"))),
                "total_value": str(wh.total_value.quantize(Decimal("0.01"))),
            }
            for wh in warehouses
        ]
        grand_total_value = sum((Decimal(item["total_value"]) for item in items), Decimal("0.00"))
        grand_total_units = sum((Decimal(item["total_units"]) for item in items), Decimal("0.000"))
        return Response(
            {
                "warehouses": items,
                "totals": {
                    "warehouse_count": len(items),
                    "total_units": str(grand_total_units.quantize(Decimal("0.001"))),
                    "total_value": str(grand_total_value.quantize(Decimal("0.01"))),
                },
            }
        )


class LowStockReportView(APIView):
    """Products whose combined stock across all warehouses is <= reorder_level (Admin & Manager)."""

    permission_classes = [IsAdminOrManager]

    @extend_schema(tags=["Reports"])
    def get(self, request):
        company = request.user.company
        products = (
            Product.objects.for_tenant(company)
            .filter(is_active=True)
            .select_related("category")
            .annotate(
                total_stock=Coalesce(
                    Sum("stock_levels__quantity"),
                    Value(Decimal("0.000")),
                    output_field=QTY_FIELD,
                )
            )
            .filter(total_stock__lte=F("reorder_level"))
            .order_by("total_stock", "name")
        )
        items = [
            {
                "product_id": str(p.id),
                "sku": p.sku,
                "name": p.name,
                "category_name": p.category.name if p.category else None,
                "unit_of_measure": p.unit_of_measure,
                "total_stock": str(p.total_stock.quantize(Decimal("0.001"))),
                "reorder_level": str(p.reorder_level.quantize(Decimal("0.001"))),
                "deficit": str(
                    max(p.reorder_level - p.total_stock, Decimal("0.000")).quantize(
                        Decimal("0.001")
                    )
                ),
                "avg_cost": str(p.avg_cost.quantize(Decimal("0.0001"))),
                "estimated_restock_cost": str(
                    (max(p.reorder_level - p.total_stock, Decimal("0.000")) * p.avg_cost).quantize(
                        Decimal("0.01")
                    )
                ),
            }
            for p in products
        ]
        return Response({"count": len(items), "items": items})


class MovementHistoryReportView(APIView):
    """Movement history report with date range and movement type filters (Admin & Manager)."""

    permission_classes = [IsAdminOrManager]

    @extend_schema(
        parameters=[
            OpenApiParameter("date_from", str),
            OpenApiParameter("date_to", str),
            OpenApiParameter("movement_type", str),
            OpenApiParameter("warehouse", str),
            OpenApiParameter("product", str),
        ],
        tags=["Reports"],
    )
    def get(self, request):
        base_qs = (
            StockMovement.objects.for_tenant(request.user.company)
            .select_related("product", "from_warehouse", "to_warehouse", "supplier", "created_by")
            .order_by("-created_at")
        )
        filterset = StockMovementFilter(request.query_params, queryset=base_qs)
        qs = filterset.qs

        summary_rows = (
            qs.values("movement_type")
            .annotate(
                count=Count("id"),
                total_quantity=Coalesce(
                    Sum("quantity"), Value(Decimal("0.000")), output_field=QTY_FIELD
                ),
                total_value=Coalesce(
                    Sum(ExpressionWrapper(F("quantity") * F("unit_cost"), output_field=VAL_FIELD)),
                    Value(Decimal("0.0000")),
                    output_field=VAL_FIELD,
                ),
            )
            .order_by("movement_type")
        )
        by_type = [
            {
                "movement_type": row["movement_type"],
                "count": row["count"],
                "total_quantity": str(row["total_quantity"].quantize(Decimal("0.001"))),
                "total_value": str(row["total_value"].quantize(Decimal("0.01"))),
            }
            for row in summary_rows
        ]
        movements = qs[:200]
        return Response(
            {
                "total_count": qs.count(),
                "summary_by_type": by_type,
                "items": StockMovementSerializer(movements, many=True).data,
            }
        )


class ValuationReportView(APIView):
    """Inventory valuation report computed with moving weighted average cost (Admin & Manager)."""

    permission_classes = [IsAdminOrManager]

    @extend_schema(tags=["Reports"])
    def get(self, request):
        company = request.user.company
        products = (
            Product.objects.for_tenant(company)
            .select_related("category")
            .annotate(
                total_stock=Coalesce(
                    Sum("stock_levels__quantity"),
                    Value(Decimal("0.000")),
                    output_field=QTY_FIELD,
                )
            )
            .order_by("name")
        )
        items = []
        grand_total_value = Decimal("0.00")
        grand_potential_revenue = Decimal("0.00")
        grand_total_units = Decimal("0.000")

        for p in products:
            qty = p.total_stock
            value = (qty * p.avg_cost).quantize(Decimal("0.01"))
            potential_rev = (qty * p.selling_price).quantize(Decimal("0.01"))
            grand_total_value += value
            grand_potential_revenue += potential_rev
            grand_total_units += qty
            items.append(
                {
                    "product_id": str(p.id),
                    "sku": p.sku,
                    "name": p.name,
                    "category_name": p.category.name if p.category else None,
                    "unit_of_measure": p.unit_of_measure,
                    "total_stock": str(qty.quantize(Decimal("0.001"))),
                    "avg_cost": str(p.avg_cost.quantize(Decimal("0.0001"))),
                    "selling_price": str(p.selling_price.quantize(Decimal("0.01"))),
                    "inventory_value": str(value),
                    "potential_revenue": str(potential_rev),
                }
            )

        return Response(
            {
                "valuation_method": "Weighted Average Cost (WAC)",
                "totals": {
                    "sku_count": len(items),
                    "total_units": str(grand_total_units.quantize(Decimal("0.001"))),
                    "total_inventory_value": str(grand_total_value.quantize(Decimal("0.01"))),
                    "total_potential_revenue": str(
                        grand_potential_revenue.quantize(Decimal("0.01"))
                    ),
                },
                "items": items,
            }
        )
