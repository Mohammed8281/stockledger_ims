from decimal import Decimal

import pytest
from rest_framework.test import APIClient

from apps.accounts.models import Company, User
from apps.inventory.models import Category, Product, StockMovement, Supplier, Warehouse
from apps.inventory.services import record_stock_movement

PASSWORD = "TestPassword123!"


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def tenant_a(db):
    company = Company.objects.create(name="Company A", allow_negative_stock=False)
    admin = User.objects.create_user(
        company=company,
        email="admin@a.test",
        full_name="Admin A",
        password=PASSWORD,
        role=User.Role.ADMIN,
    )
    manager = User.objects.create_user(
        company=company,
        email="manager@a.test",
        full_name="Manager A",
        password=PASSWORD,
        role=User.Role.MANAGER,
    )
    staff = User.objects.create_user(
        company=company,
        email="staff@a.test",
        full_name="Staff A",
        password=PASSWORD,
        role=User.Role.STAFF,
    )
    category = Category.objects.create(company=company, name="Electronics")
    supplier = Supplier.objects.create(company=company, name="Supplier A")
    wh1 = Warehouse.objects.create(company=company, name="A Warehouse 1", code="A-WH1")
    wh2 = Warehouse.objects.create(company=company, name="A Warehouse 2", code="A-WH2")
    product = Product.objects.create(
        company=company,
        sku="SKU-A1",
        name="Product A1",
        category=category,
        cost_price=Decimal("10.00"),
        selling_price=Decimal("25.00"),
        reorder_level=Decimal("10.000"),
    )
    return {
        "company": company,
        "admin": admin,
        "manager": manager,
        "staff": staff,
        "category": category,
        "supplier": supplier,
        "wh1": wh1,
        "wh2": wh2,
        "product": product,
    }


@pytest.fixture
def tenant_b(db):
    company = Company.objects.create(name="Company B", allow_negative_stock=True)
    admin = User.objects.create_user(
        company=company,
        email="admin@b.test",
        full_name="Admin B",
        password=PASSWORD,
        role=User.Role.ADMIN,
    )
    supplier = Supplier.objects.create(company=company, name="Supplier B")
    wh1 = Warehouse.objects.create(company=company, name="B Warehouse 1", code="B-WH1")
    product = Product.objects.create(
        company=company,
        sku="SKU-B1",
        name="Secret Product B1",
        cost_price=Decimal("50.00"),
        selling_price=Decimal("100.00"),
        reorder_level=Decimal("5.000"),
    )
    record_stock_movement(
        company=company,
        actor=admin,
        product=product,
        movement_type=StockMovement.MovementType.PURCHASE_IN,
        quantity=Decimal("20"),
        to_warehouse=wh1,
        unit_cost=Decimal("50.00"),
    )
    return {
        "company": company,
        "admin": admin,
        "supplier": supplier,
        "wh1": wh1,
        "product": product,
    }


def auth_client(user: User) -> APIClient:
    client = APIClient()
    client.force_authenticate(user=user)
    return client
