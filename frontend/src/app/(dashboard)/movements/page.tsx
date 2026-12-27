"use client";

import { useCallback, useEffect, useState } from "react";
import { Lock, Plus, Search } from "lucide-react";
import { useAuth } from "@/context/auth-context";
import { api, ApiError } from "@/lib/api";
import { formatCurrency, formatDateTime, formatQty, formatUnitCost } from "@/lib/format";
import type {
  MovementType,
  PaginatedResponse,
  Product,
  StockLevel,
  StockMovement,
  Supplier,
  Warehouse,
} from "@/lib/types";
import {
  Alert,
  Button,
  EmptyState,
  Input,
  LoadingState,
  MovementBadge,
  PageHeader,
  Pagination,
  Select,
} from "@/components/ui";

const ALL_MOVEMENT_TYPES: Array<{ value: MovementType; label: string }> = [
  { value: "PURCHASE_IN", label: "Purchase In" },
  { value: "SALE_OUT", label: "Sale Out" },
  { value: "TRANSFER", label: "Transfer (atomic)" },
  { value: "ADJUSTMENT", label: "Adjustment" },
  { value: "RETURN", label: "Return" },
];

export default function MovementsPage() {
  const { user, isManagerOrAbove } = useAuth();
  const allowedTypes = isManagerOrAbove
    ? ALL_MOVEMENT_TYPES
    : ALL_MOVEMENT_TYPES.filter((t) => t.value === "PURCHASE_IN" || t.value === "SALE_OUT");

  const [movements, setMovements] = useState<StockMovement[]>([]);
  const [totalCount, setTotalCount] = useState(0);
  const [products, setProducts] = useState<Product[]>([]);
  const [warehouses, setWarehouses] = useState<Warehouse[]>([]);
  const [suppliers, setSuppliers] = useState<Supplier[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Filters
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [typeFilter, setTypeFilter] = useState("");
  const [whFilter, setWhFilter] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");

  // Form state
  const [movementType, setMovementType] = useState<MovementType>("PURCHASE_IN");
  const [productId, setProductId] = useState("");
  const [fromWhId, setFromWhId] = useState("");
  const [toWhId, setToWhId] = useState("");
  const [direction, setDirection] = useState<"IN" | "OUT">("IN");
  const [supplierId, setSupplierId] = useState("");
  const [quantity, setQuantity] = useState("");
  const [unitCost, setUnitCost] = useState("");
  const [referenceNumber, setReferenceNumber] = useState("");
  const [note, setNote] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [submitSuccess, setSubmitSuccess] = useState<string | null>(null);
  const [availableHint, setAvailableHint] = useState<string | null>(null);

  const loadRefs = useCallback(async () => {
    try {
      const [pRes, wRes, sRes] = await Promise.all([
        api.get<PaginatedResponse<Product>>("/products/?page_size=100&is_active=true"),
        api.get<PaginatedResponse<Warehouse>>("/warehouses/?page_size=100&is_active=true"),
        api.get<PaginatedResponse<Supplier>>("/suppliers/?page_size=100&is_active=true"),
      ]);
      setProducts(pRes.results);
      setWarehouses(wRes.results);
      setSuppliers(sRes.results);
    } catch {
      // Errors surfaced when loading movements
    }
  }, []);

  const loadMovements = useCallback(async () => {
    setLoading(true);
    setError(null);
    const params = new URLSearchParams({ page: String(page) });
    if (search.trim()) params.set("search", search.trim());
    if (typeFilter) params.set("movement_type", typeFilter);
    if (whFilter) params.set("warehouse", whFilter);
    if (dateFrom) params.set("date_from", dateFrom);
    if (dateTo) params.set("date_to", dateTo);
    try {
      const res = await api.get<PaginatedResponse<StockMovement>>(
        `/movements/?${params.toString()}`
      );
      setMovements(res.results);
      setTotalCount(res.count);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load movement history.");
    } finally {
      setLoading(false);
    }
  }, [page, search, typeFilter, whFilter, dateFrom, dateTo]);

  useEffect(() => {
    loadRefs();
  }, [loadRefs]);

  useEffect(() => {
    const t = setTimeout(loadMovements, 200);
    return () => clearTimeout(t);
  }, [loadMovements]);

  // Show live available stock hint when deducting from a source warehouse
  const needsFrom =
    movementType === "SALE_OUT" ||
    movementType === "TRANSFER" ||
    ((movementType === "ADJUSTMENT" || movementType === "RETURN") && direction === "OUT");
  const needsTo =
    movementType === "PURCHASE_IN" ||
    movementType === "TRANSFER" ||
    ((movementType === "ADJUSTMENT" || movementType === "RETURN") && direction === "IN");

  useEffect(() => {
    let active = true;
    async function checkStock() {
      if (!needsFrom || !productId || !fromWhId) {
        setAvailableHint(null);
        return;
      }
      try {
        const res = await api.get<PaginatedResponse<StockLevel>>(
          `/stock-levels/?product=${productId}&warehouse=${fromWhId}`
        );
        if (!active) return;
        const qty = res.results[0]?.quantity ?? "0";
        setAvailableHint(`Available in source warehouse: ${formatQty(qty)}`);
      } catch {
        if (active) setAvailableHint(null);
      }
    }
    checkStock();
    return () => {
      active = false;
    };
  }, [needsFrom, productId, fromWhId]);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    setSubmitError(null);
    setSubmitSuccess(null);

    const payload: Record<string, unknown> = {
      product: productId,
      movement_type: movementType,
      quantity,
      reference_number: referenceNumber,
      note,
      from_warehouse: needsFrom ? fromWhId || null : null,
      to_warehouse: needsTo ? toWhId || null : null,
      supplier: movementType === "PURCHASE_IN" ? supplierId || null : null,
    };
    if (unitCost.trim() !== "") {
      payload.unit_cost = unitCost;
    }

    try {
      await api.post("/movements/", payload);
      setSubmitSuccess(`Recorded ${movementType} movement successfully.`);
      setQuantity("");
      setUnitCost("");
      setReferenceNumber("");
      setNote("");
      setPage(1);
      await loadMovements();
      await loadRefs();
    } catch (err) {
      setSubmitError(err instanceof ApiError ? err.message : "Failed to record movement.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Stock Movements"
        description="Immutable ledger — stock quantities can never be edited directly."
        actions={
          <span className="inline-flex items-center gap-1.5 rounded-full border border-slate-200 bg-white px-3 py-1 text-xs font-medium text-slate-600">
            <Lock className="h-3.5 w-3.5 text-slate-400" />
            {user?.company.allow_negative_stock
              ? "Negative stock allowed"
              : "Negative stock blocked"}
          </span>
        }
      />

      {/* Type-aware record form */}
      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
        <div className="mb-4 flex flex-col gap-1 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h2 className="text-sm font-semibold text-slate-900">Record movement</h2>
            {!isManagerOrAbove && (
              <p className="text-xs text-slate-500">
                Staff role can record Purchase In and Sale Out movements only.
              </p>
            )}
          </div>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4">
          {submitError && (
            <Alert variant="error" onClose={() => setSubmitError(null)}>
              {submitError}
            </Alert>
          )}
          {submitSuccess && (
            <Alert variant="success" onClose={() => setSubmitSuccess(null)}>
              {submitSuccess}
            </Alert>
          )}

          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            <Select
              label="Movement type"
              value={movementType}
              onChange={(e) => {
                setMovementType(e.target.value as MovementType);
                setSubmitError(null);
              }}
            >
              {allowedTypes.map((t) => (
                <option key={t.value} value={t.value}>
                  {t.label}
                </option>
              ))}
            </Select>

            <Select
              label="Product"
              required
              value={productId}
              onChange={(e) => {
                const id = e.target.value;
                setProductId(id);
                const selected = products.find((p) => p.id === id);
                if (selected && movementType === "PURCHASE_IN") {
                  setUnitCost(selected.cost_price);
                }
              }}
            >
              <option value="">Select product...</option>
              {products.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.sku} — {p.name} ({formatQty(p.total_stock)} {p.unit_of_measure})
                </option>
              ))}
            </Select>

            <Input
              label="Quantity"
              type="number"
              step="0.001"
              min="0.001"
              required
              value={quantity}
              onChange={(e) => setQuantity(e.target.value)}
              placeholder="10"
              hint={availableHint || undefined}
            />

            {(movementType === "ADJUSTMENT" || movementType === "RETURN") && (
              <Select
                label="Direction"
                value={direction}
                onChange={(e) => setDirection(e.target.value as "IN" | "OUT")}
              >
                <option value="IN">Increase stock (to warehouse)</option>
                <option value="OUT">Decrease stock (from warehouse)</option>
              </Select>
            )}

            {needsFrom && (
              <Select
                label="From warehouse"
                required
                value={fromWhId}
                onChange={(e) => setFromWhId(e.target.value)}
              >
                <option value="">Select source...</option>
                {warehouses.map((w) => (
                  <option key={w.id} value={w.id}>
                    {w.code} — {w.name}
                  </option>
                ))}
              </Select>
            )}

            {needsTo && (
              <Select
                label="To warehouse"
                required
                value={toWhId}
                onChange={(e) => setToWhId(e.target.value)}
              >
                <option value="">Select destination...</option>
                {warehouses.map((w) => (
                  <option key={w.id} value={w.id}>
                    {w.code} — {w.name}
                  </option>
                ))}
              </Select>
            )}

            {movementType === "PURCHASE_IN" && (
              <Select
                label="Supplier (optional)"
                value={supplierId}
                onChange={(e) => setSupplierId(e.target.value)}
              >
                <option value="">No supplier</option>
                {suppliers.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.name}
                  </option>
                ))}
              </Select>
            )}

            {(movementType === "PURCHASE_IN" ||
              (movementType === "RETURN" && direction === "IN")) && (
              <Input
                label="Unit cost (optional)"
                type="number"
                step="0.0001"
                min="0"
                value={unitCost}
                onChange={(e) => setUnitCost(e.target.value)}
                placeholder="Updates WAC"
              />
            )}

            <Input
              label="Reference number"
              value={referenceNumber}
              onChange={(e) => setReferenceNumber(e.target.value)}
              placeholder="PO-2026-042"
            />
            <Input
              label="Note"
              value={note}
              onChange={(e) => setNote(e.target.value)}
              placeholder="Optional context..."
              className="sm:col-span-2 lg:col-span-1"
            />
          </div>

          <div className="flex justify-end">
            <Button type="submit" loading={submitting}>
              <Plus className="h-4 w-4" />
              Record movement
            </Button>
          </div>
        </form>
      </div>

      {error && <Alert variant="error">{error}</Alert>}

      {/* History filters */}
      <div className="grid gap-3 rounded-xl border border-slate-200 bg-white p-4 sm:grid-cols-2 lg:grid-cols-5">
        <div className="relative">
          <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
          <input
            type="text"
            placeholder="Ref, note, SKU..."
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setPage(1);
            }}
            className="w-full rounded-lg border border-slate-300 bg-white py-2 pl-9 pr-3 text-sm focus:border-slate-900 focus:outline-none focus:ring-1 focus:ring-slate-900"
          />
        </div>
        <Select
          value={typeFilter}
          onChange={(e) => {
            setTypeFilter(e.target.value);
            setPage(1);
          }}
        >
          <option value="">All types</option>
          {ALL_MOVEMENT_TYPES.map((t) => (
            <option key={t.value} value={t.value}>
              {t.label}
            </option>
          ))}
        </Select>
        <Select
          value={whFilter}
          onChange={(e) => {
            setWhFilter(e.target.value);
            setPage(1);
          }}
        >
          <option value="">All warehouses</option>
          {warehouses.map((w) => (
            <option key={w.id} value={w.id}>
              {w.code} — {w.name}
            </option>
          ))}
        </Select>
        <input
          type="date"
          value={dateFrom}
          onChange={(e) => {
            setDateFrom(e.target.value);
            setPage(1);
          }}
          className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-700"
          title="From date"
        />
        <input
          type="date"
          value={dateTo}
          onChange={(e) => {
            setDateTo(e.target.value);
            setPage(1);
          }}
          className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-700"
          title="To date"
        />
      </div>

      {/* History table */}
      <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-xs">
        {loading ? (
          <LoadingState label="Loading movement ledger..." />
        ) : movements.length === 0 ? (
          <div className="p-6">
            <EmptyState
              title="No movements found"
              description="No ledger entries match the current filters."
            />
          </div>
        ) : (
          <>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[900px] divide-y divide-slate-200 text-sm">
                <thead className="bg-slate-50 text-left text-xs font-medium text-slate-500">
                  <tr>
                    <th className="px-4 py-3">Date</th>
                    <th className="px-4 py-3">Type</th>
                    <th className="px-4 py-3">Product</th>
                    <th className="px-4 py-3">Route</th>
                    <th className="px-4 py-3 text-right">Qty</th>
                    <th className="px-4 py-3 text-right">Unit / Total Cost</th>
                    <th className="px-4 py-3">Reference</th>
                    <th className="px-4 py-3">Recorded By</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {movements.map((mv) => (
                    <tr key={mv.id} className="hover:bg-slate-50/70">
                      <td className="whitespace-nowrap px-4 py-3 text-xs text-slate-500">
                        {formatDateTime(mv.created_at)}
                      </td>
                      <td className="px-4 py-3">
                        <MovementBadge type={mv.movement_type} />
                      </td>
                      <td className="px-4 py-3">
                        <p className="font-medium text-slate-900">{mv.product_name}</p>
                        <p className="text-xs text-slate-500">{mv.product_sku}</p>
                      </td>
                      <td className="px-4 py-3 text-xs text-slate-600">
                        <div>
                          {mv.from_warehouse_code && mv.to_warehouse_code
                            ? `${mv.from_warehouse_code} → ${mv.to_warehouse_code}`
                            : mv.to_warehouse_code
                              ? `→ ${mv.to_warehouse_code}`
                              : mv.from_warehouse_code
                                ? `${mv.from_warehouse_code} →`
                                : "—"}
                        </div>
                        {mv.supplier_name && (
                          <div className="text-[11px] text-slate-400">{mv.supplier_name}</div>
                        )}
                      </td>
                      <td className="whitespace-nowrap px-4 py-3 text-right font-medium text-slate-900">
                        {formatQty(mv.quantity)} {mv.unit_of_measure}
                      </td>
                      <td className="whitespace-nowrap px-4 py-3 text-right text-xs">
                        <p className="text-slate-700">{formatUnitCost(mv.unit_cost)}</p>
                        <p className="text-slate-400">{formatCurrency(mv.total_cost)}</p>
                      </td>
                      <td className="px-4 py-3 text-xs text-slate-600">
                        <p className="font-mono">{mv.reference_number || "—"}</p>
                        {mv.note && (
                          <p className="max-w-[180px] truncate text-[11px] text-slate-400" title={mv.note}>
                            {mv.note}
                          </p>
                        )}
                      </td>
                      <td className="px-4 py-3 text-xs text-slate-600">{mv.created_by_name}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Pagination page={page} totalCount={totalCount} onPageChange={setPage} />
          </>
        )}
      </div>
    </div>
  );
}
