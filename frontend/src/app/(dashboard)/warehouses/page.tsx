"use client";

import { useCallback, useEffect, useState } from "react";
import { Eye, MapPin, Pencil, Plus } from "lucide-react";
import { useAuth } from "@/context/auth-context";
import { api, ApiError } from "@/lib/api";
import { formatCurrency, formatQty, formatUnitCost } from "@/lib/format";
import type { PaginatedResponse, StockLevel, Warehouse } from "@/lib/types";
import {
  Alert,
  Button,
  EmptyState,
  Input,
  LoadingState,
  Modal,
  PageHeader,
  StatusBadge,
} from "@/components/ui";

const EMPTY_FORM = {
  name: "",
  code: "",
  address: "",
  is_active: true,
};

export default function WarehousesPage() {
  const { isManagerOrAbove } = useAuth();
  const [warehouses, setWarehouses] = useState<Warehouse[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<Warehouse | null>(null);
  const [form, setForm] = useState(EMPTY_FORM);
  const [formError, setFormError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const [selectedWh, setSelectedWh] = useState<Warehouse | null>(null);
  const [stockLevels, setStockLevels] = useState<StockLevel[]>([]);
  const [stockLoading, setStockLoading] = useState(false);

  const loadWarehouses = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.get<PaginatedResponse<Warehouse>>("/warehouses/?page_size=100");
      setWarehouses(res.results);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load warehouses.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadWarehouses();
  }, [loadWarehouses]);

  function openCreate() {
    setEditing(null);
    setForm(EMPTY_FORM);
    setFormError(null);
    setModalOpen(true);
  }

  function openEdit(wh: Warehouse) {
    setEditing(wh);
    setForm({
      name: wh.name,
      code: wh.code,
      address: wh.address,
      is_active: wh.is_active,
    });
    setFormError(null);
    setModalOpen(true);
  }

  async function handleSave(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    setFormError(null);
    try {
      if (editing) {
        await api.patch(`/warehouses/${editing.id}/`, form);
      } else {
        await api.post("/warehouses/", form);
      }
      setModalOpen(false);
      await loadWarehouses();
    } catch (err) {
      setFormError(err instanceof ApiError ? err.message : "Failed to save warehouse.");
    } finally {
      setSaving(false);
    }
  }

  async function openStockView(wh: Warehouse) {
    setSelectedWh(wh);
    setStockLoading(true);
    try {
      const data = await api.get<StockLevel[]>(`/warehouses/${wh.id}/stock/`);
      setStockLevels(data);
    } catch {
      setStockLevels([]);
    } finally {
      setStockLoading(false);
    }
  }

  return (
    <div className="space-y-5">
      <PageHeader
        title="Warehouses"
        description="Manage physical stock locations and inspect per-warehouse inventory balances."
        actions={
          isManagerOrAbove && (
            <Button onClick={openCreate}>
              <Plus className="h-4 w-4" />
              Add warehouse
            </Button>
          )
        }
      />

      {error && <Alert variant="error">{error}</Alert>}

      {loading ? (
        <LoadingState label="Loading warehouses..." />
      ) : warehouses.length === 0 ? (
        <EmptyState
          title="No warehouses yet"
          description="Create your first warehouse location before recording stock movements."
          action={
            isManagerOrAbove ? (
              <Button onClick={openCreate}>
                <Plus className="h-4 w-4" />
                Add warehouse
              </Button>
            ) : undefined
          }
        />
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {warehouses.map((wh) => (
            <div
              key={wh.id}
              className="flex flex-col rounded-xl border border-slate-200 bg-white p-5 shadow-xs"
            >
              <div className="flex items-start justify-between gap-2">
                <div>
                  <span className="inline-block rounded bg-slate-100 px-2 py-0.5 font-mono text-xs font-medium text-slate-700">
                    {wh.code}
                  </span>
                  <h2 className="mt-2 text-base font-semibold text-slate-900">{wh.name}</h2>
                </div>
                <StatusBadge active={wh.is_active} />
              </div>

              {wh.address && (
                <p className="mt-2 flex items-start gap-1.5 text-xs text-slate-500">
                  <MapPin className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                  <span>{wh.address}</span>
                </p>
              )}

              <div className="mt-4 grid grid-cols-3 gap-2 rounded-lg border border-slate-100 bg-slate-50 p-3 text-center">
                <div>
                  <p className="text-[11px] text-slate-500">SKUs</p>
                  <p className="text-sm font-semibold text-slate-900">{wh.total_skus}</p>
                </div>
                <div>
                  <p className="text-[11px] text-slate-500">Units</p>
                  <p className="text-sm font-semibold text-slate-900">
                    {formatQty(wh.total_quantity)}
                  </p>
                </div>
                <div>
                  <p className="text-[11px] text-slate-500">Value</p>
                  <p className="text-sm font-semibold text-slate-900">
                    {formatCurrency(wh.total_value)}
                  </p>
                </div>
              </div>

              <div className="mt-4 flex items-center justify-end gap-2 border-t border-slate-100 pt-3">
                <Button variant="secondary" size="sm" onClick={() => openStockView(wh)}>
                  <Eye className="h-3.5 w-3.5" />
                  View stock
                </Button>
                {isManagerOrAbove && (
                  <Button variant="ghost" size="sm" onClick={() => openEdit(wh)}>
                    <Pencil className="h-3.5 w-3.5" />
                    Edit
                  </Button>
                )}
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Create / Edit modal */}
      <Modal
        open={modalOpen}
        title={editing ? `Edit ${editing.code}` : "Add warehouse"}
        onClose={() => setModalOpen(false)}
        maxWidth="max-w-md"
      >
        <form onSubmit={handleSave} className="space-y-4">
          {formError && <Alert variant="error">{formError}</Alert>}
          <div className="grid gap-4 sm:grid-cols-2">
            <Input
              label="Warehouse code"
              required
              value={form.code}
              onChange={(e) => setForm({ ...form, code: e.target.value })}
              placeholder="WH-NORTH"
            />
            <Input
              label="Name"
              required
              value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })}
              placeholder="North Depot"
            />
          </div>
          <Input
            label="Address (optional)"
            value={form.address}
            onChange={(e) => setForm({ ...form, address: e.target.value })}
            placeholder="123 Industrial Rd"
          />
          <label className="flex items-center gap-2 text-sm text-slate-700">
            <input
              type="checkbox"
              checked={form.is_active}
              onChange={(e) => setForm({ ...form, is_active: e.target.checked })}
              className="h-4 w-4 rounded border-slate-300 text-slate-900"
            />
            Active warehouse
          </label>
          <div className="flex justify-end gap-2 border-t border-slate-100 pt-4">
            <Button variant="secondary" onClick={() => setModalOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" loading={saving}>
              {editing ? "Save changes" : "Create warehouse"}
            </Button>
          </div>
        </form>
      </Modal>

      {/* Per-warehouse stock modal */}
      <Modal
        open={!!selectedWh}
        title={selectedWh ? `${selectedWh.name} (${selectedWh.code})` : "Warehouse stock"}
        description="Read-only stock balances derived from the movement ledger."
        onClose={() => setSelectedWh(null)}
        maxWidth="max-w-2xl"
      >
        {stockLoading ? (
          <LoadingState label="Loading stock levels..." />
        ) : stockLevels.length === 0 ? (
          <EmptyState
            title="Empty warehouse"
            description="No stock movements have been recorded into this warehouse yet."
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full divide-y divide-slate-200 text-sm">
              <thead className="bg-slate-50 text-left text-xs font-medium text-slate-500">
                <tr>
                  <th className="px-3 py-2">SKU / Product</th>
                  <th className="px-3 py-2 text-right">Quantity</th>
                  <th className="px-3 py-2 text-right">Avg Cost</th>
                  <th className="px-3 py-2 text-right">Value</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {stockLevels.map((lvl) => (
                  <tr key={lvl.id}>
                    <td className="px-3 py-2.5">
                      <p className="font-medium text-slate-900">{lvl.product_name}</p>
                      <p className="text-xs text-slate-500">{lvl.product_sku}</p>
                    </td>
                    <td
                      className={`px-3 py-2.5 text-right font-medium ${
                        Number(lvl.quantity) < 0 ? "text-rose-600" : "text-slate-900"
                      }`}
                    >
                      {formatQty(lvl.quantity)} {lvl.unit_of_measure}
                    </td>
                    <td className="px-3 py-2.5 text-right text-slate-600">
                      {formatUnitCost(lvl.avg_cost)}
                    </td>
                    <td className="px-3 py-2.5 text-right font-medium text-slate-900">
                      {formatCurrency(lvl.stock_value)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Modal>
    </div>
  );
}
