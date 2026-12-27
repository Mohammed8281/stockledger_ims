from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction

from apps.accounts.models import Company, User
from apps.inventory.models import Category, Product, StockMovement, Supplier, Warehouse
from apps.inventory.services import record_stock_movement

DEMO_PASSWORD = "DemoPassword123!"


class Command(BaseCommand):
    help = (
        "Seed an idempotent demo tenant (Acme Distribution) plus an isolated "
        "second tenant (Beta Logistics)."
    )

    @transaction.atomic
    def handle(self, *args, **options):
        acme, acme_created = Company.objects.get_or_create(
            slug="acme-distribution",
            defaults={"name": "Acme Distribution", "allow_negative_stock": False},
        )
        if not acme_created:
            self.stdout.write(
                self.style.WARNING(
                    "Demo tenant 'Acme Distribution' already exists. Skipping duplicate seed."
                )
            )
            return

        # Users for Acme Distribution
        admin = User.objects.create_user(
            company=acme,
            email="admin@acme.test",
            full_name="Alice Mercer",
            password=DEMO_PASSWORD,
            role=User.Role.ADMIN,
        )
        manager = User.objects.create_user(
            company=acme,
            email="manager@acme.test",
            full_name="Marcus Reid",
            password=DEMO_PASSWORD,
            role=User.Role.MANAGER,
        )
        staff = User.objects.create_user(
            company=acme,
            email="staff@acme.test",
            full_name="Samira Patel",
            password=DEMO_PASSWORD,
            role=User.Role.STAFF,
        )

        # Categories
        cat_electronics = Category.objects.create(
            company=acme, name="Electronics", description="Devices, cables, and peripherals"
        )
        cat_packaging = Category.objects.create(
            company=acme, name="Packaging", description="Boxes, tape, and protective materials"
        )
        cat_office = Category.objects.create(
            company=acme, name="Office Supplies", description="Paper, stationery, and desk gear"
        )
        cat_hardware = Category.objects.create(
            company=acme, name="Hardware", description="Tools, fasteners, and shelving parts"
        )

        # Suppliers
        sup_northstar = Supplier.objects.create(
            company=acme,
            name="Northstar Electronics",
            contact_name="David Lin",
            email="orders@northstar.test",
            phone="+1-555-0142",
            address="420 Tech Parkway, Austin, TX",
        )
        sup_packright = Supplier.objects.create(
            company=acme,
            name="PackRight Supply Co.",
            contact_name="Hannah Brooks",
            email="sales@packright.test",
            phone="+1-555-0188",
            address="88 Freight Blvd, Dallas, TX",
        )
        sup_apex = Supplier.objects.create(
            company=acme,
            name="Apex Industrial",
            contact_name="Carlos Vega",
            email="supply@apexind.test",
            phone="+1-555-0194",
            address="1200 Foundry Rd, Houston, TX",
        )

        # Warehouses
        wh_central = Warehouse.objects.create(
            company=acme,
            name="Central Hub",
            code="WH-CEN",
            address="100 Logistics Way, Austin, TX",
        )
        wh_east = Warehouse.objects.create(
            company=acme,
            name="East Coast Depot",
            code="WH-EST",
            address="55 Harbor Ave, Newark, NJ",
        )
        wh_west = Warehouse.objects.create(
            company=acme,
            name="West Fulfillment",
            code="WH-WST",
            address="910 Pacific Dr, Oakland, CA",
        )

        # Products
        products_spec = [
            (
                "EL-1001",
                "USB-C Docking Station",
                cat_electronics,
                "pcs",
                "65.00",
                "119.00",
                "15",
                "8901001001",
            ),
            (
                "EL-1002",
                "Wireless Barcode Scanner",
                cat_electronics,
                "pcs",
                "48.00",
                "95.00",
                "10",
                "8901001002",
            ),
            (
                "EL-1003",
                "27-Inch IPS Monitor",
                cat_electronics,
                "pcs",
                "185.00",
                "329.00",
                "8",
                "8901001003",
            ),
            (
                "EL-1004",
                "HDMI 2.1 Cable (2m)",
                cat_electronics,
                "pcs",
                "6.50",
                "18.00",
                "40",
                "8901001004",
            ),
            (
                "PK-2001",
                "Corrugated Shipping Box (M)",
                cat_packaging,
                "box",
                "1.40",
                "3.20",
                "100",
                "8902002001",
            ),
            (
                "PK-2002",
                "Heavy-Duty Packing Tape",
                cat_packaging,
                "roll",
                "2.10",
                "5.50",
                "50",
                "8902002002",
            ),
            (
                "PK-2003",
                "Bubble Wrap Roll (50m)",
                cat_packaging,
                "roll",
                "14.50",
                "28.00",
                "20",
                "8902002003",
            ),
            (
                "OF-3001",
                "Thermal Label Roll (4x6)",
                cat_office,
                "roll",
                "9.00",
                "19.50",
                "30",
                "8903003001",
            ),
            (
                "OF-3002",
                "Copy Paper A4 (500 sheets)",
                cat_office,
                "ream",
                "4.20",
                "8.99",
                "60",
                "8903003002",
            ),
            (
                "HW-4001",
                "Steel Pallet Strap Kit",
                cat_hardware,
                "kit",
                "34.00",
                "68.00",
                "10",
                "8904004001",
            ),
        ]
        products = {}
        for sku, name, cat, uom, cost, sell, reorder, barcode in products_spec:
            products[sku] = Product.objects.create(
                company=acme,
                sku=sku,
                name=name,
                category=cat,
                unit_of_measure=uom,
                cost_price=Decimal(cost),
                selling_price=Decimal(sell),
                reorder_level=Decimal(reorder),
                barcode=barcode,
            )

        # Realistic movements (also exercises weighted average cost & low-stock detection)
        inbound_moves = [
            (
                "EL-1001",
                wh_central,
                sup_northstar,
                "40",
                "62.00",
                "PO-2026-001",
                "Initial dock shipment",
                admin,
            ),
            (
                "EL-1001",
                wh_central,
                sup_northstar,
                "20",
                "71.00",
                "PO-2026-009",
                "Restock batch (updated price)",
                manager,
            ),
            (
                "EL-1002",
                wh_central,
                sup_northstar,
                "12",
                "48.00",
                "PO-2026-002",
                "Scanner delivery",
                admin,
            ),
            (
                "EL-1003",
                wh_east,
                sup_northstar,
                "15",
                "185.00",
                "PO-2026-003",
                "Monitor allocation",
                manager,
            ),
            (
                "EL-1004",
                wh_central,
                sup_northstar,
                "120",
                "6.50",
                "PO-2026-004",
                "Bulk cable pack",
                staff,
            ),
            (
                "PK-2001",
                wh_central,
                sup_packright,
                "260",
                "1.35",
                "PO-2026-005",
                "Monthly box stock",
                staff,
            ),
            ("PK-2002", wh_east, sup_packright, "35", "2.10", "PO-2026-006", "Tape restock", staff),
            (
                "PK-2003",
                wh_west,
                sup_packright,
                "45",
                "14.50",
                "PO-2026-007",
                "Protective wrap",
                manager,
            ),
            (
                "OF-3001",
                wh_central,
                sup_packright,
                "22",
                "9.00",
                "PO-2026-008",
                "Label rolls",
                staff,
            ),
            (
                "OF-3002",
                wh_west,
                sup_packright,
                "90",
                "4.20",
                "PO-2026-010",
                "Paper pallets",
                manager,
            ),
            ("HW-4001", wh_central, sup_apex, "6", "34.00", "PO-2026-011", "Strapping kits", admin),
        ]
        for sku, wh, sup, qty, cost, ref, note, actor in inbound_moves:
            record_stock_movement(
                company=acme,
                actor=actor,
                product=products[sku],
                movement_type=StockMovement.MovementType.PURCHASE_IN,
                quantity=Decimal(qty),
                to_warehouse=wh,
                supplier=sup,
                unit_cost=Decimal(cost),
                reference_number=ref,
                note=note,
            )

        # Transfers
        record_stock_movement(
            company=acme,
            actor=manager,
            product=products["EL-1001"],
            movement_type=StockMovement.MovementType.TRANSFER,
            quantity=Decimal("18"),
            from_warehouse=wh_central,
            to_warehouse=wh_east,
            reference_number="TR-2026-001",
            note="Balance East Coast inventory",
        )
        record_stock_movement(
            company=acme,
            actor=manager,
            product=products["PK-2001"],
            movement_type=StockMovement.MovementType.TRANSFER,
            quantity=Decimal("80"),
            from_warehouse=wh_central,
            to_warehouse=wh_west,
            reference_number="TR-2026-002",
            note="Replenish West Fulfillment boxes",
        )

        # Outbound sales (intentionally leaves EL-1002, PK-2002, OF-3001, HW-4001 at/below reorder!)
        outbound_moves = [
            ("EL-1001", wh_central, "12", "SO-2026-101", "Enterprise order", staff),
            ("EL-1002", wh_central, "5", "SO-2026-102", "Retail chain rollout", staff),
            ("EL-1003", wh_east, "4", "SO-2026-103", "Studio upgrade order", manager),
            ("EL-1004", wh_central, "35", "SO-2026-104", "Cable bundle sale", staff),
            ("PK-2001", wh_west, "20", "SO-2026-105", "Customer fulfillment", staff),
        ]
        for sku, wh, qty, ref, note, actor in outbound_moves:
            record_stock_movement(
                company=acme,
                actor=actor,
                product=products[sku],
                movement_type=StockMovement.MovementType.SALE_OUT,
                quantity=Decimal(qty),
                from_warehouse=wh,
                reference_number=ref,
                note=note,
            )

        # Adjustment & Return
        record_stock_movement(
            company=acme,
            actor=manager,
            product=products["PK-2003"],
            movement_type=StockMovement.MovementType.ADJUSTMENT,
            quantity=Decimal("2"),
            from_warehouse=wh_west,
            reference_number="ADJ-2026-001",
            note="Damaged rolls written off during cycle count",
        )
        record_stock_movement(
            company=acme,
            actor=manager,
            product=products["EL-1001"],
            movement_type=StockMovement.MovementType.RETURN,
            quantity=Decimal("2"),
            to_warehouse=wh_east,
            reference_number="RET-2026-001",
            note="Unopened customer return",
        )

        # Isolated second tenant for quick manual tenant-isolation verification
        beta, beta_created = Company.objects.get_or_create(
            slug="beta-logistics",
            defaults={"name": "Beta Logistics", "allow_negative_stock": True},
        )
        if beta_created:
            beta_admin = User.objects.create_user(
                company=beta,
                email="admin@beta.test",
                full_name="Brian Foster",
                password=DEMO_PASSWORD,
                role=User.Role.ADMIN,
            )
            beta_wh = Warehouse.objects.create(
                company=beta,
                name="Beta Main Warehouse",
                code="BETA-01",
                address="77 Industrial Park, Denver, CO",
            )
            beta_prod = Product.objects.create(
                company=beta,
                sku="BT-9001",
                name="Confidential Beta Sensor",
                unit_of_measure="pcs",
                cost_price=Decimal("120.00"),
                selling_price=Decimal("240.00"),
                reorder_level=Decimal("5"),
            )
            record_stock_movement(
                company=beta,
                actor=beta_admin,
                product=beta_prod,
                movement_type=StockMovement.MovementType.PURCHASE_IN,
                quantity=Decimal("25"),
                to_warehouse=beta_wh,
                unit_cost=Decimal("120.00"),
                reference_number="BETA-PO-01",
                note="Beta private opening stock",
            )

        self.stdout.write(self.style.SUCCESS("Seeded demo tenants successfully!"))
        self.stdout.write("  Acme Distribution (allow_negative_stock=False):")
        self.stdout.write(f"    Admin:   admin@acme.test / {DEMO_PASSWORD}")
        self.stdout.write(f"    Manager: manager@acme.test / {DEMO_PASSWORD}")
        self.stdout.write(f"    Staff:   staff@acme.test / {DEMO_PASSWORD}")
        self.stdout.write("  Beta Logistics (isolated tenant, allow_negative_stock=True):")
        self.stdout.write(f"    Admin:   admin@beta.test / {DEMO_PASSWORD}")
