"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  ArrowLeftRight,
  ArrowRight,
  DollarSign,
  Package,
  Warehouse,
} from "lucide-react";
import { useAuth } from "@/context/auth-context";
import { api, ApiError } from "@/lib/api";
import { formatCurrency, formatDateTime, formatQty } from "@/lib/format";
import type { DashboardReport } from "@/lib/types";
import {
  Alert,
  Button,
  EmptyState,
  LoadingState,
  MovementBadge,
  PageHeader,
} from "@/components/ui";

export default function DashboardPage() {
  const { user, isManagerOrAbove } = useAuth();
  const [data, setData] = useState<DashboardReport | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    async function load() {
      try {
        const res = await api.get<DashboardReport>("/reports/dashboard/");
        if (active) setData(res);
      } catch (err) {
        if (active) {
          setError(err instanceof ApiError ? err.message : "Failed to load dashboard.");
        }
      } finally {
        if (active) setLoading(false);
      }
    }
    load();
    return () => {
      active = false;
    };
  }, []);

  if (loading) return <LoadingState label="Loading dashboard..." />;

  const kpis = data
    ? [
        {
          label: "Active SKUs",
          value: data.total_skus.toLocaleString(),
          sub: `${formatQty(data.total_units)} total units on hand`,
          icon: Package,
          tone: "bg-indigo-50 text-indigo-600",
        },
        {
          label: "Total Stock Value",
          value: formatCurrency(data.total_stock_value),
          sub: "Weighted average cost",
          icon: DollarSign,
          tone: "bg-emerald-50 text-emerald-600",
        },
        {
          label: "Low-Stock Alerts",
          value: data.low_stock_count.toLocaleString(),
          sub: data.low_stock_count > 0 ? "At or below reorder level" : "All SKUs healthy",
          icon: AlertTriangle,
          tone:
            data.low_stock_count > 0
              ? "bg-amber-50 text-amber-600"
              : "bg-slate-100 text-slate-600",
        },
        {
          label: "Warehouses",
          value: data.warehouse_count.toLocaleString(),
          sub: "Active stock locations",
          icon: Warehouse,
          tone: "bg-sky-50 text-sky-600",
        },
      ]
    : [];

  return (
    <div className="space-y-6">
      <PageHeader
        title={`Welcome back, ${user?.full_name.split(" ")[0] || ""}`}
        description={`Inventory overview for ${user?.company.name}`}
        actions={
          <Link href="/movements">
            <Button>
              <ArrowLeftRight className="h-4 w-4" />
              Record movement
            </Button>
          </Link>
        }
      />

      {error && <Alert variant="error">{error}</Alert>}

      {data && (
        <>
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            {kpis.map((kpi) => {
              const Icon = kpi.icon;
              return (
                <div
                  key={kpi.label}
                  className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs"
                >
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-medium text-slate-500">{kpi.label}</span>
                    <div className={`rounded-lg p-2 ${kpi.tone}`}>
                      <Icon className="h-4 w-4" />
                    </div>
                  </div>
                  <p className="mt-3 text-2xl font-semibold tracking-tight text-slate-900">
                    {kpi.value}
                  </p>
                  <p className="mt-1 text-xs text-slate-500">{kpi.sub}</p>
                </div>
              );
            })}
          </div>

          <div className="rounded-xl border border-slate-200 bg-white shadow-xs">
            <div className="flex items-center justify-between border-b border-slate-200 px-5 py-4">
              <div>
                <h2 className="text-sm font-semibold text-slate-900">Recent Stock Movements</h2>
                <p className="text-xs text-slate-500">Latest immutable ledger entries</p>
              </div>
              <Link
                href="/movements"
                className="inline-flex items-center gap-1 text-xs font-medium text-indigo-600 hover:text-indigo-500"
              >
                View all
                <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            </div>

            {data.recent_movements.length === 0 ? (
              <div className="p-6">
                <EmptyState
                  title="No movements yet"
                  description="Record your first purchase, sale, or transfer to populate the stock ledger."
                />
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[680px] divide-y divide-slate-200 text-sm">
                  <thead className="bg-slate-50 text-left text-xs font-medium text-slate-500">
                    <tr>
                      <th className="px-5 py-3">Type</th>
                      <th className="px-5 py-3">Product</th>
                      <th className="px-5 py-3">Route</th>
                      <th className="px-5 py-3 text-right">Qty</th>
                      <th className="px-5 py-3">By</th>
                      <th className="px-5 py-3">When</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 bg-white">
                    {data.recent_movements.map((mv) => (
                      <tr key={mv.id} className="hover:bg-slate-50/70">
                        <td className="px-5 py-3">
                          <MovementBadge type={mv.movement_type} />
                        </td>
                        <td className="px-5 py-3">
                          <p className="font-medium text-slate-900">{mv.product_name}</p>
                          <p className="text-xs text-slate-500">{mv.product_sku}</p>
                        </td>
                        <td className="px-5 py-3 text-xs text-slate-600">
                          {mv.from_warehouse_code && mv.to_warehouse_code
                            ? `${mv.from_warehouse_code} → ${mv.to_warehouse_code}`
                            : mv.to_warehouse_code
                              ? `→ ${mv.to_warehouse_code}`
                              : mv.from_warehouse_code
                                ? `${mv.from_warehouse_code} →`
                                : "—"}
                        </td>
                        <td className="px-5 py-3 text-right font-medium text-slate-900">
                          {formatQty(mv.quantity)} {mv.unit_of_measure}
                        </td>
                        <td className="px-5 py-3 text-xs text-slate-600">{mv.created_by_name}</td>
                        <td className="px-5 py-3 text-xs text-slate-500">
                          {formatDateTime(mv.created_at)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>

          {isManagerOrAbove && data.low_stock_count > 0 && (
            <div className="flex flex-col items-start justify-between gap-3 rounded-xl border border-amber-200 bg-amber-50 p-4 sm:flex-row sm:items-center">
              <div className="flex items-start gap-3">
                <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-amber-600" />
                <div>
                  <p className="text-sm font-medium text-amber-900">
                    {data.low_stock_count} product{data.low_stock_count === 1 ? "" : "s"} at or
                    below reorder level
                  </p>
                  <p className="text-xs text-amber-800/80">
                    Review deficits and estimated restock costs in the Low-Stock report.
                  </p>
                </div>
              </div>
              <Link href="/reports?tab=low-stock">
                <Button variant="secondary" size="sm">
                  View low-stock report
                </Button>
              </Link>
            </div>
          )}
        </>
      )}
    </div>
  );
}
