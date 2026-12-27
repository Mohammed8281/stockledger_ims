from decimal import Decimal

from rest_framework import serializers

from apps.core.mixins import TenantSerializerMixin
from apps.inventory.models import Category, Product, StockLevel, StockMovement, Supplier, Warehouse
from apps.inventory.services import record_stock_movement


class CategorySerializer(TenantSerializerMixin, serializers.ModelSerializer):
    product_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = Category
        fields = ["id", "name", "description", "product_count", "created_at", "updated_at"]
        read_only_fields = ["id", "product_count", "created_at", "updated_at"]

    def validate_name(self, value: str) -> str:
        name = value.strip()
        company = self.context["request"].user.company
        qs = Category.objects.for_tenant(company).filter(name__iexact=name)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("A category with this name already exists.")
        return name


class SupplierSerializer(TenantSerializerMixin, serializers.ModelSerializer):
    class Meta:
        model = Supplier
        fields = [
            "id",
            "name",
            "contact_name",
            "email",
            "phone",
            "address",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]


class WarehouseSerializer(TenantSerializerMixin, serializers.ModelSerializer):
    total_skus = serializers.IntegerField(read_only=True, default=0)
    total_quantity = serializers.DecimalField(
        max_digits=14, decimal_places=3, read_only=True, default=Decimal("0.000")
    )
    total_value = serializers.DecimalField(
        max_digits=16, decimal_places=2, read_only=True, default=Decimal("0.00")
    )

    class Meta:
        model = Warehouse
        fields = [
            "id",
            "name",
            "code",
            "address",
            "is_active",
            "total_skus",
            "total_quantity",
            "total_value",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "total_skus",
            "total_quantity",
            "total_value",
            "created_at",
            "updated_at",
        ]

    def validate_code(self, value: str) -> str:
        code = value.strip().upper()
        company = self.context["request"].user.company
        qs = Warehouse.objects.for_tenant(company).filter(code__iexact=code)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("A warehouse with this code already exists.")
        return code


class ProductSerializer(TenantSerializerMixin, serializers.ModelSerializer):
    category_name = serializers.CharField(source="category.name", read_only=True, default=None)
    total_stock = serializers.DecimalField(
        max_digits=14, decimal_places=3, read_only=True, default=Decimal("0.000")
    )
    stock_value = serializers.SerializerMethodField()
    is_low_stock = serializers.SerializerMethodField()

    class Meta:
        model = Product
        fields = [
            "id",
            "sku",
            "name",
            "category",
            "category_name",
            "unit_of_measure",
            "cost_price",
            "avg_cost",
            "selling_price",
            "reorder_level",
            "barcode",
            "is_active",
            "total_stock",
            "stock_value",
            "is_low_stock",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "avg_cost",
            "total_stock",
            "stock_value",
            "is_low_stock",
            "created_at",
            "updated_at",
        ]

    def get_stock_value(self, obj) -> str:
        total = getattr(obj, "total_stock", None)
        if total is None:
            total = Decimal("0.000")
        val = (total * obj.avg_cost).quantize(Decimal("0.01"))
        return str(val)

    def get_is_low_stock(self, obj) -> bool:
        total = getattr(obj, "total_stock", None)
        if total is None:
            total = Decimal("0.000")
        return total <= obj.reorder_level

    def validate_sku(self, value: str) -> str:
        sku = value.strip().upper()
        company = self.context["request"].user.company
        qs = Product.objects.for_tenant(company).filter(sku__iexact=sku)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("A product with this SKU already exists.")
        return sku


class StockLevelSerializer(serializers.ModelSerializer):
    product_sku = serializers.CharField(source="product.sku", read_only=True)
    product_name = serializers.CharField(source="product.name", read_only=True)
    unit_of_measure = serializers.CharField(source="product.unit_of_measure", read_only=True)
    avg_cost = serializers.DecimalField(
        source="product.avg_cost", max_digits=14, decimal_places=4, read_only=True
    )
    reorder_level = serializers.DecimalField(
        source="product.reorder_level", max_digits=14, decimal_places=3, read_only=True
    )
    warehouse_name = serializers.CharField(source="warehouse.name", read_only=True)
    warehouse_code = serializers.CharField(source="warehouse.code", read_only=True)
    stock_value = serializers.SerializerMethodField()

    class Meta:
        model = StockLevel
        fields = [
            "id",
            "product",
            "product_sku",
            "product_name",
            "unit_of_measure",
            "avg_cost",
            "reorder_level",
            "warehouse",
            "warehouse_name",
            "warehouse_code",
            "quantity",
            "stock_value",
            "updated_at",
        ]
        read_only_fields = fields

    def get_stock_value(self, obj) -> str:
        return str((obj.quantity * obj.product.avg_cost).quantize(Decimal("0.01")))


class StockMovementSerializer(TenantSerializerMixin, serializers.ModelSerializer):
    product_sku = serializers.CharField(source="product.sku", read_only=True)
    product_name = serializers.CharField(source="product.name", read_only=True)
    unit_of_measure = serializers.CharField(source="product.unit_of_measure", read_only=True)
    from_warehouse_name = serializers.CharField(
        source="from_warehouse.name", read_only=True, default=None
    )
    from_warehouse_code = serializers.CharField(
        source="from_warehouse.code", read_only=True, default=None
    )
    to_warehouse_name = serializers.CharField(
        source="to_warehouse.name", read_only=True, default=None
    )
    to_warehouse_code = serializers.CharField(
        source="to_warehouse.code", read_only=True, default=None
    )
    supplier_name = serializers.CharField(source="supplier.name", read_only=True, default=None)
    created_by_name = serializers.CharField(source="created_by.full_name", read_only=True)
    created_by_email = serializers.CharField(source="created_by.email", read_only=True)
    total_cost = serializers.SerializerMethodField()
    unit_cost = serializers.DecimalField(
        max_digits=14, decimal_places=4, required=False, allow_null=True
    )

    class Meta:
        model = StockMovement
        fields = [
            "id",
            "product",
            "product_sku",
            "product_name",
            "unit_of_measure",
            "from_warehouse",
            "from_warehouse_name",
            "from_warehouse_code",
            "to_warehouse",
            "to_warehouse_name",
            "to_warehouse_code",
            "supplier",
            "supplier_name",
            "movement_type",
            "quantity",
            "unit_cost",
            "total_cost",
            "reference_number",
            "note",
            "created_by",
            "created_by_name",
            "created_by_email",
            "created_at",
        ]
        read_only_fields = [
            "id",
            "product_sku",
            "product_name",
            "unit_of_measure",
            "from_warehouse_name",
            "from_warehouse_code",
            "to_warehouse_name",
            "to_warehouse_code",
            "supplier_name",
            "total_cost",
            "created_by",
            "created_by_name",
            "created_by_email",
            "created_at",
        ]

    def get_total_cost(self, obj) -> str:
        return str((obj.quantity * obj.unit_cost).quantize(Decimal("0.01")))

    def create(self, validated_data):
        request = self.context["request"]
        return record_stock_movement(
            company=request.user.company,
            actor=request.user,
            product=validated_data["product"],
            movement_type=validated_data["movement_type"],
            quantity=validated_data["quantity"],
            from_warehouse=validated_data.get("from_warehouse"),
            to_warehouse=validated_data.get("to_warehouse"),
            supplier=validated_data.get("supplier"),
            unit_cost=validated_data.get("unit_cost"),
            reference_number=validated_data.get("reference_number", ""),
            note=validated_data.get("note", ""),
        )
