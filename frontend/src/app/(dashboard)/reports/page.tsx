"use client";

import { Suspense, useCallback, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { useAuth } from "@/context/auth-context";
import { api, ApiError } from "@/lib/api";
import { formatCurrency, formatDateTime, formatQty, formatUnitCost } from "@/lib/format";
import type {
  LowStockReport,
  MovementHistoryReport,
  StockSummaryReport,
  ValuationReport,
} from "@/lib/types";
import {
  Alert,
  EmptyState,
  LoadingState,
  MovementBadge,
  PageHeader,
  Select,
  StatusBadge,
} from "@/components/ui";

type Tab = "low-stock" | "valuation" | "warehouse-summary" | "movement-history";

function ReportsContent() {
  const { isManagerOrAbove } = useAuth();
  const params = useSearchParams();
  const initialTab = (params.get("tab") as Tab) || "valuation";
  const [tab, setTab] = useState<Tab>(initialTab);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [lowStock, setLowStock] = useState<LowStockReport | null>(null);
  const [valuation, setValuation] = useState<ValuationReport | null>(null);
  const [whSummary, setWhSummary] = useState<StockSummaryReport | null>(null);
  const [history, setHistory] = useState<MovementHistoryReport | null>(null);

  const [mvType, setMvType] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");

  const loadTab = useCallback(async () => {
    if (!isManagerOrAbove) {
      setLoading(false);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      if (tab === "low-stock") {
        setLowStock(await api.get<LowStockReport>("/reports/low-stock/"));
      } else if (tab === "valuation") {
        setValuation(await api.get<ValuationReport>("/reports/valuation/"));
      } else if (tab === "warehouse-summary") {
        setWhSummary(await api.get<StockSummaryReport>("/reports/stock-summary/"));
      } else if (tab === "movement-history") {
        const qs = new URLSearchParams();
        if (mvType) qs.set("movement_type", mvType);
        if (dateFrom) qs.set("date_from", dateFrom);
        if (dateTo) qs.set("date_to", dateTo);
        setHistory(
          await api.get<MovementHistoryReport>(
            `/reports/movement-history/${qs.toString() ? `?${qs.toString()}` : ""}`
          )
        );
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load report.");
    } finally {
      setLoading(false);
    }
  }, [isManagerOrAbove, tab, mvType, dateFrom, dateTo]);

  useEffect(() => {
    loadTab();
  }, [loadTab]);

  if (!isManagerOrAbove) {
    return (
      <div className="space-y-4">
        <PageHeader title="Reports" />
        <Alert variant="error">Only Admins and Managers can access inventory reports.</Alert>
      </div>
    );
  }

  const tabs: Array<{ id: Tab; label: string }> = [
    { id: "valuation", label: "Inventory Valuation" },
    { id: "low-stock", label: "Low-Stock Alerts" },
    { id: "warehouse-summary", label: "Stock by Warehouse" },
    { id: "movement-history", label: "Movement History" },
  ];

  return (
    <div className="space-y-5">
      <PageHeader
        title="Reports"
        description="Real-time inventory analytics using moving weighted average cost (WAC)."
      />

      <div className="flex flex-wrap gap-1 rounded-xl border border-slate-200 bg-white p-1">
        {tabs.map((t) => (
          <button
            key={t.id}
            type="button"
            onClick={() => setTab(t.id)}
            className={`rounded-lg px-3.5 py-2 text-xs font-medium transition-colors sm:text-sm ${
              tab === t.id
                ? "bg-slate-900 text-white"
                : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {error && <Alert variant="error">{error}</Alert>}

      {loading ? (
        <LoadingState label="Generating report..." />
      ) : tab === "valuation" && valuation ? (
        <div className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-3">
            <div className="rounded-xl border border-slate-200 bg-white p-4">
              <p className="text-xs text-slate-500">Valuation Method</p>
              <p className="mt-1 text-base font-semibold text-slate-900">
                {valuation.valuation_method}
              </p>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4">
              <p className="text-xs text-slate-500">Total Inventory Value</p>
              <p className="mt-1 text-2xl font-semibold text-emerald-700">
                {formatCurrency(valuation.totals.total_inventory_value)}
              </p>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4">
              <p className="text-xs text-slate-500">Potential Revenue (at Sell Price)</p>
              <p className="mt-1 text-2xl font-semibold text-slate-900">
                {formatCurrency(valuation.totals.total_potential_revenue)}
              </p>
            </div>
          </div>
          <div className="overflow-hidden rounded-xl border border-slate-200 bg-white">
            <div className="overflow-x-auto">
              <table className="w-full min-w-[720px] divide-y divide-slate-200 text-sm">
                <thead className="bg-slate-50 text-left text-xs font-medium text-slate-500">
                  <tr>
                    <th className="px-4 py-3">SKU / Product</th>
                    <th className="px-4 py-3">Category</th>
                    <th className="px-4 py-3 text-right">Stock</th>
                    <th className="px-4 py-3 text-right">Avg Cost (WAC)</th>
                    <th className="px-4 py-3 text-right">Inventory Value</th>
                    <th className="px-4 py-3 text-right">Potential Rev.</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {valuation.items.map((row) => (
                    <tr key={row.product_id}>
                      <td className="px-4 py-3">
                        <p className="font-medium text-slate-900">{row.name}</p>
                        <p className="text-xs text-slate-500">{row.sku}</p>
                      </td>
                      <td className="px-4 py-3 text-xs text-slate-600">
                        {row.category_name || "—"}
                      </td>
                      <td className="px-4 py-3 text-right">
                        {formatQty(row.total_stock)} {row.unit_of_measure}
                      </td>
                      <td className="px-4 py-3 text-right">{formatUnitCost(row.avg_cost)}</td>
                      <td className="px-4 py-3 text-right font-medium text-slate-900">
                        {formatCurrency(row.inventory_value)}
                      </td>
                      <td className="px-4 py-3 text-right text-slate-600">
                        {formatCurrency(row.potential_revenue)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      ) : tab === "low-stock" && lowStock ? (
        <div className="overflow-hidden rounded-xl border border-slate-200 bg-white">
          {lowStock.items.length === 0 ? (
            <div className="p-6">
              <EmptyState
                title="All products above reorder level"
                description="No low-stock SKUs detected across your warehouses."
              />
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[700px] divide-y divide-slate-200 text-sm">
                <thead className="bg-slate-50 text-left text-xs font-medium text-slate-500">
                  <tr>
                    <th className="px-4 py-3">SKU / Product</th>
                    <th className="px-4 py-3 text-right">Total Stock</th>
                    <th className="px-4 py-3 text-right">Reorder Level</th>
                    <th className="px-4 py-3 text-right">Deficit</th>
                    <th className="px-4 py-3 text-right">Avg Cost</th>
                    <th className="px-4 py-3 text-right">Est. Restock Cost</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {lowStock.items.map((item) => (
                    <tr key={item.product_id}>
                      <td className="px-4 py-3">
                        <p className="font-medium text-slate-900">{item.name}</p>
                        <p className="text-xs text-slate-500">
                          {item.sku} {item.category_name ? `· ${item.category_name}` : ""}
                        </p>
                      </td>
                      <td className="px-4 py-3 text-right font-semibold text-amber-700">
                        {formatQty(item.total_stock)} {item.unit_of_measure}
                      </td>
                      <td className="px-4 py-3 text-right text-slate-600">
                        {formatQty(item.reorder_level)}
                      </td>
                      <td className="px-4 py-3 text-right font-medium text-rose-600">
                        {formatQty(item.deficit)}
                      </td>
                      <td className="px-4 py-3 text-right">{formatUnitCost(item.avg_cost)}</td>
                      <td className="px-4 py-3 text-right font-medium text-slate-900">
                        {formatCurrency(item.estimated_restock_cost)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      ) : tab === "warehouse-summary" && whSummary ? (
        <div className="overflow-hidden rounded-xl border border-slate-200 bg-white">
          <div className="overflow-x-auto">
            <table className="w-full min-w-[600px] divide-y divide-slate-200 text-sm">
              <thead className="bg-slate-50 text-left text-xs font-medium text-slate-500">
                <tr>
                  <th className="px-4 py-3">Warehouse</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3 text-right">SKUs in Stock</th>
                  <th className="px-4 py-3 text-right">Total Units</th>
                  <th className="px-4 py-3 text-right">Total Value</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {whSummary.warehouses.map((w) => (
                  <tr key={w.warehouse_id}>
                    <td className="px-4 py-3">
                      <p className="font-medium text-slate-900">{w.warehouse_name}</p>
                      <p className="font-mono text-xs text-slate-500">{w.warehouse_code}</p>
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge active={w.is_active} />
                    </td>
                    <td className="px-4 py-3 text-right">{w.sku_count}</td>
                    <td className="px-4 py-3 text-right">{formatQty(w.total_units)}</td>
                    <td className="px-4 py-3 text-right font-medium text-slate-900">
                      {formatCurrency(w.total_value)}
                    </td>
                  </tr>
                ))}
              </tbody>
              <tfoot className="bg-slate-50 font-semibold text-slate-900">
                <tr>
                  <td className="px-4 py-3" colSpan={3}>
                    Total ({whSummary.totals.warehouse_count} warehouses)
                  </td>
                  <td className="px-4 py-3 text-right">
                    {formatQty(whSummary.totals.total_units)}
                  </td>
                  <td className="px-4 py-3 text-right">
                    {formatCurrency(whSummary.totals.total_value)}
                  </td>
                </tr>
              </tfoot>
            </table>
          </div>
        </div>
      ) : tab === "movement-history" && history ? (
        <div className="space-y-4">
          <div className="grid gap-3 rounded-xl border border-slate-200 bg-white p-4 sm:grid-cols-3">
            <Select value={mvType} onChange={(e) => setMvType(e.target.value)}>
              <option value="">All movement types</option>
              <option value="PURCHASE_IN">Purchase In</option>
              <option value="SALE_OUT">Sale Out</option>
              <option value="TRANSFER">Transfer</option>
              <option value="ADJUSTMENT">Adjustment</option>
              <option value="RETURN">Return</option>
            </Select>
            <input
              type="date"
              value={dateFrom}
              onChange={(e) => setDateFrom(e.target.value)}
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
            />
            <input
              type="date"
              value={dateTo}
              onChange={(e) => setDateTo(e.target.value)}
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
            />
          </div>

          {history.summary_by_type.length > 0 && (
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
              {history.summary_by_type.map((s) => (
                <div
                  key={s.movement_type}
                  className="rounded-xl border border-slate-200 bg-white p-4"
                >
                  <MovementBadge type={s.movement_type} />
                  <p className="mt-2 text-lg font-semibold text-slate-900">
                    {s.count} <span className="text-xs font-normal text-slate-500">entries</span>
                  </p>
                  <p className="text-xs text-slate-500">
                    {formatQty(s.total_quantity)} units · {formatCurrency(s.total_value)}
                  </p>
                </div>
              ))}
            </div>
          )}

          <div className="overflow-hidden rounded-xl border border-slate-200 bg-white">
            <div className="overflow-x-auto">
              <table className="w-full min-w-[740px] divide-y divide-slate-200 text-sm">
                <thead className="bg-slate-50 text-left text-xs font-medium text-slate-500">
                  <tr>
                    <th className="px-4 py-3">Date</th>
                    <th className="px-4 py-3">Type</th>
                    <th className="px-4 py-3">Product</th>
                    <th className="px-4 py-3 text-right">Qty</th>
                    <th className="px-4 py-3 text-right">Total Cost</th>
                    <th className="px-4 py-3">By</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {history.items.map((mv) => (
                    <tr key={mv.id}>
                      <td className="px-4 py-3 text-xs text-slate-500">
                        {formatDateTime(mv.created_at)}
                      </td>
                      <td className="px-4 py-3">
                        <MovementBadge type={mv.movement_type} />
                      </td>
                      <td className="px-4 py-3">
                        <span className="font-medium text-slate-900">{mv.product_name}</span>{" "}
                        <span className="text-xs text-slate-500">({mv.product_sku})</span>
                      </td>
                      <td className="px-4 py-3 text-right">
                        {formatQty(mv.quantity)} {mv.unit_of_measure}
                      </td>
                      <td className="px-4 py-3 text-right font-medium text-slate-900">
                        {formatCurrency(mv.total_cost)}
                      </td>
                      <td className="px-4 py-3 text-xs text-slate-600">{mv.created_by_name}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}

export default function ReportsPage() {
  return (
    <Suspense fallback={<LoadingState label="Loading reports..." />}>
      <ReportsContent />
    </Suspense>
  );
}
