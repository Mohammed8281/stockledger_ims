from django.db.models import F, Q
from django_filters import rest_framework as filters

from apps.inventory.models import Product, StockLevel, StockMovement


class ProductFilter(filters.FilterSet):
    low_stock = filters.BooleanFilter(method="filter_low_stock")
    category = filters.UUIDFilter(field_name="category_id")

    class Meta:
        model = Product
        fields = ["category", "is_active", "unit_of_measure"]

    def filter_low_stock(self, queryset, name, value):
        if value is True:
            return queryset.filter(total_stock__lte=F("reorder_level"))
        if value is False:
            return queryset.filter(total_stock__gt=F("reorder_level"))
        return queryset


class StockLevelFilter(filters.FilterSet):
    product = filters.UUIDFilter(field_name="product_id")
    warehouse = filters.UUIDFilter(field_name="warehouse_id")

    class Meta:
        model = StockLevel
        fields = ["product", "warehouse"]


class StockMovementFilter(filters.FilterSet):
    product = filters.UUIDFilter(field_name="product_id")
    warehouse = filters.UUIDFilter(method="filter_warehouse")
    from_warehouse = filters.UUIDFilter(field_name="from_warehouse_id")
    to_warehouse = filters.UUIDFilter(field_name="to_warehouse_id")
    supplier = filters.UUIDFilter(field_name="supplier_id")
    date_from = filters.DateFilter(field_name="created_at__date", lookup_expr="gte")
    date_to = filters.DateFilter(field_name="created_at__date", lookup_expr="lte")

    class Meta:
        model = StockMovement
        fields = ["movement_type", "product", "supplier", "date_from", "date_to"]

    def filter_warehouse(self, queryset, name, value):
        return queryset.filter(Q(from_warehouse_id=value) | Q(to_warehouse_id=value))
