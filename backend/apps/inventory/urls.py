from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.inventory.views import (
    CategoryViewSet,
    DashboardReportView,
    LowStockReportView,
    MovementHistoryReportView,
    ProductViewSet,
    StockLevelViewSet,
    StockMovementViewSet,
    StockSummaryReportView,
    SupplierViewSet,
    ValuationReportView,
    WarehouseViewSet,
)

router = DefaultRouter()
router.register("categories", CategoryViewSet, basename="category")
router.register("suppliers", SupplierViewSet, basename="supplier")
router.register("warehouses", WarehouseViewSet, basename="warehouse")
router.register("products", ProductViewSet, basename="product")
router.register("stock-levels", StockLevelViewSet, basename="stock-level")
router.register("movements", StockMovementViewSet, basename="movement")

urlpatterns = [
    path("", include(router.urls)),
    path("reports/dashboard/", DashboardReportView.as_view(), name="report-dashboard"),
    path("reports/stock-summary/", StockSummaryReportView.as_view(), name="report-stock-summary"),
    path("reports/low-stock/", LowStockReportView.as_view(), name="report-low-stock"),
    path(
        "reports/movement-history/",
        MovementHistoryReportView.as_view(),
        name="report-movement-history",
    ),
    path("reports/valuation/", ValuationReportView.as_view(), name="report-valuation"),
]
