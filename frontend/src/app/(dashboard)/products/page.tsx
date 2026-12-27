"use client";

import { useCallback, useEffect, useState } from "react";
import { AlertTriangle, Eye, Pencil, Plus, Search, Tag } from "lucide-react";
import { useAuth } from "@/context/auth-context";
import { api, ApiError } from "@/lib/api";
import { formatCurrency, formatQty, formatUnitCost } from "@/lib/format";
import type { Category, PaginatedResponse, Product, StockLevel } from "@/lib/types";
import {
  Alert,
  Button,
  EmptyState,
  Input,
  LoadingState,
  Modal,
  PageHeader,
  Pagination,
  Select,
  StatusBadge,
} from "@/components/ui";

const EMPTY_FORM = {
  sku: "",
  name: "",
  category: "",
  unit_of_measure: "pcs",
  cost_price: "0.00",
  selling_price: "0.00",
  reorder_level: "0",
  barcode: "",
  is_active: true,
};

export default function ProductsPage() {
  const { isManagerOrAbove } = useAuth();
  const [products, setProducts] = useState<Product[]>([]);
  const [totalCount, setTotalCount] = useState(0);
  const [categories, setCategories] = useState<Category[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [categoryFilter, setCategoryFilter] = useState("");
  const [activeFilter, setActiveFilter] = useState("");
  const [lowStockFilter, setLowStockFilter] = useState("");
  const [ordering, setOrdering] = useState("name");

  // Create/Edit modal
  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<Product | null>(null);
  const [form, setForm] = useState(EMPTY_FORM);
  const [formError, setFormError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  // Stock breakdown modal
  const [stockModalProduct, setStockModalProduct] = useState<Product | null>(null);
  const [stockLevels, setStockLevels] = useState<StockLevel[]>([]);
  const [stockLoading, setStockLoading] = useState(false);

  // Category quick-create modal
  const [catModalOpen, setCatModalOpen] = useState(false);
  const [catName, setCatName] = useState("");
  const [catDesc, setCatDesc] = useState("");
  const [catSaving, setCatSaving] = useState(false);
  const [catError, setCatError] = useState<string | null>(null);

  const loadCategories = useCallback(async () => {
    try {
      const res = await api.get<PaginatedResponse<Category>>("/categories/?page_size=100");
      setCategories(res.results);
    } catch {
      // Non-fatal
    }
  }, []);

  const loadProducts = useCallback(async () => {
    setLoading(true);
    setError(null);
    const params = new URLSearchParams({
      page: String(page),
      ordering,
    });
    if (search.trim()) params.set("search", search.trim());
    if (categoryFilter) params.set("category", categoryFilter);
    if (activeFilter) params.set("is_active", activeFilter);
    if (lowStockFilter) params.set("low_stock", lowStockFilter);
    try {
      const res = await api.get<PaginatedResponse<Product>>(`/products/?${params.toString()}`);
      setProducts(res.results);
      setTotalCount(res.count);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load products.");
    } finally {
      setLoading(false);
    }
  }, [page, search, categoryFilter, activeFilter, lowStockFilter, ordering]);

  useEffect(() => {
    loadCategories();
  }, [loadCategories]);

  useEffect(() => {
    const t = setTimeout(loadProducts, 200);
    return () => clearTimeout(t);
  }, [loadProducts]);

  function openCreate() {
    setEditing(null);
    setForm(EMPTY_FORM);
    setFormError(null);
    setModalOpen(true);
  }

  function openEdit(product: Product) {
    setEditing(product);
    setForm({
      sku: product.sku,
      name: product.name,
      category: product.category || "",
      unit_of_measure: product.unit_of_measure,
      cost_price: product.cost_price,
      selling_price: product.selling_price,
      reorder_level: String(Number(product.reorder_level)),
      barcode: product.barcode,
      is_active: product.is_active,
    });
    setFormError(null);
    setModalOpen(true);
  }

  async function handleSave(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    setFormError(null);
    const payload = {
      ...form,
      category: form.category || null,
    };
    try {
      if (editing) {
        await api.patch(`/products/${editing.id}/`, payload);
      } else {
        await api.post("/products/", payload);
      }
      setModalOpen(false);
      await loadProducts();
    } catch (err) {
      setFormError(err instanceof ApiError ? err.message : "Failed to save product.");
    } finally {
      setSaving(false);
    }
  }

  async function openStockBreakdown(product: Product) {
    setStockModalProduct(product);
    setStockLoading(true);
    try {
      const levels = await api.get<StockLevel[]>(`/products/${product.id}/stock/`);
      setStockLevels(levels);
    } catch {
      setStockLevels([]);
    } finally {
      setStockLoading(false);
    }
  }

  async function handleCreateCategory(e: React.FormEvent) {
    e.preventDefault();
    setCatSaving(true);
    setCatError(null);
    try {
      await api.post("/categories/", { name: catName, description: catDesc });
      setCatName("");
      setCatDesc("");
      setCatModalOpen(false);
      await loadCategories();
    } catch (err) {
      setCatError(err instanceof ApiError ? err.message : "Could not create category.");
    } finally {
      setCatSaving(false);
    }
  }

  return (
    <div className="space-y-5">
      <PageHeader
        title="Products"
        description="Manage SKUs, pricing, reorder thresholds, and view stock totals across warehouses."
        actions={
          isManagerOrAbove && (
            <>
              <Button variant="secondary" onClick={() => setCatModalOpen(true)}>
                <Tag className="h-4 w-4" />
                New category
              </Button>
              <Button onClick={openCreate}>
                <Plus className="h-4 w-4" />
                Add product
              </Button>
            </>
          )
        }
      />

      {error && <Alert variant="error">{error}</Alert>}

      {/* Filters */}
      <div className="grid gap-3 rounded-xl border border-slate-200 bg-white p-4 sm:grid-cols-2 lg:grid-cols-5">
        <div className="relative sm:col-span-2 lg:col-span-1">
          <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
          <input
            type="text"
            placeholder="Search SKU, name, barcode..."
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setPage(1);
            }}
            className="w-full rounded-lg border border-slate-300 bg-white py-2 pl-9 pr-3 text-sm focus:border-slate-900 focus:outline-none focus:ring-1 focus:ring-slate-900"
          />
        </div>
        <Select
          value={categoryFilter}
          onChange={(e) => {
            setCategoryFilter(e.target.value);
            setPage(1);
          }}
        >
          <option value="">All categories</option>
          {categories.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
            </option>
          ))}
        </Select>
        <Select
          value={activeFilter}
          onChange={(e) => {
            setActiveFilter(e.target.value);
            setPage(1);
          }}
        >
          <option value="">All statuses</option>
          <option value="true">Active only</option>
          <option value="false">Inactive only</option>
        </Select>
        <Select
          value={lowStockFilter}
          onChange={(e) => {
            setLowStockFilter(e.target.value);
            setPage(1);
          }}
        >
          <option value="">Any stock level</option>
          <option value="true">Low stock only</option>
          <option value="false">Healthy stock</option>
        </Select>
        <Select
          value={ordering}
          onChange={(e) => {
            setOrdering(e.target.value);
            setPage(1);
          }}
        >
          <option value="name">Sort: Name (A–Z)</option>
          <option value="-name">Sort: Name (Z–A)</option>
          <option value="sku">Sort: SKU</option>
          <option value="total_stock">Sort: Stock (low–high)</option>
          <option value="-total_stock">Sort: Stock (high–low)</option>
          <option value="-avg_cost">Sort: Avg cost (high–low)</option>
        </Select>
      </div>

      {/* Table */}
      <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-xs">
        {loading ? (
          <LoadingState label="Loading products..." />
        ) : products.length === 0 ? (
          <div className="p-6">
            <EmptyState
              title="No products found"
              description="Try adjusting your filters or add a new SKU to start tracking stock."
            />
          </div>
        ) : (
          <>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[820px] divide-y divide-slate-200 text-sm">
                <thead className="bg-slate-50 text-left text-xs font-medium text-slate-500">
                  <tr>
                    <th className="px-4 py-3">SKU / Product</th>
                    <th className="px-4 py-3">Category</th>
                    <th className="px-4 py-3 text-right">Stock</th>
                    <th className="px-4 py-3 text-right">Avg Cost</th>
                    <th className="px-4 py-3 text-right">Sell Price</th>
                    <th className="px-4 py-3 text-right">Value</th>
                    <th className="px-4 py-3">Status</th>
                    <th className="px-4 py-3 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {products.map((p) => (
                    <tr key={p.id} className="hover:bg-slate-50/70">
                      <td className="px-4 py-3">
                        <div className="flex items-center gap-2">
                          <span className="font-medium text-slate-900">{p.name}</span>
                          {p.is_low_stock && p.is_active && (
                            <span
                              title={`At or below reorder level (${formatQty(p.reorder_level)})`}
                              className="inline-flex items-center gap-1 rounded bg-amber-50 px-1.5 py-0.5 text-[11px] font-medium text-amber-700 ring-1 ring-inset ring-amber-600/20"
                            >
                              <AlertTriangle className="h-3 w-3" />
                              Low
                            </span>
                          )}
                        </div>
                        <p className="text-xs text-slate-500">
                          {p.sku}
                          {p.barcode ? ` · ${p.barcode}` : ""}
                        </p>
                      </td>
                      <td className="px-4 py-3 text-xs text-slate-600">
                        {p.category_name || "—"}
                      </td>
                      <td className="px-4 py-3 text-right">
                        <p className="font-medium text-slate-900">
                          {formatQty(p.total_stock)}{" "}
                          <span className="text-xs font-normal text-slate-500">
                            {p.unit_of_measure}
                          </span>
                        </p>
                        <p className="text-[11px] text-slate-400">
                          Reorder ≤ {formatQty(p.reorder_level)}
                        </p>
                      </td>
                      <td className="px-4 py-3 text-right text-slate-700">
                        {formatUnitCost(p.avg_cost)}
                      </td>
                      <td className="px-4 py-3 text-right text-slate-700">
                        {formatCurrency(p.selling_price)}
                      </td>
                      <td className="px-4 py-3 text-right font-medium text-slate-900">
                        {formatCurrency(p.stock_value)}
                      </td>
                      <td className="px-4 py-3">
                        <StatusBadge active={p.is_active} />
                      </td>
                      <td className="px-4 py-3 text-right">
                        <div className="inline-flex items-center gap-1">
                          <Button
                            variant="ghost"
                            size="sm"
                            onClick={() => openStockBreakdown(p)}
                            title="View warehouse stock"
                          >
                            <Eye className="h-4 w-4" />
                          </Button>
                          {isManagerOrAbove && (
                            <Button
                              variant="ghost"
                              size="sm"
                              onClick={() => openEdit(p)}
                              title="Edit product"
                            >
                              <Pencil className="h-4 w-4" />
                            </Button>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Pagination page={page} totalCount={totalCount} onPageChange={setPage} />
          </>
        )}
      </div>

      {/* Create / Edit Product Modal */}
      <Modal
        open={modalOpen}
        title={editing ? `Edit ${editing.sku}` : "Add product"}
        description="Stock quantity is read-only and updated exclusively via Stock Movements."
        onClose={() => setModalOpen(false)}
      >
        <form onSubmit={handleSave} className="space-y-4">
          {formError && <Alert variant="error">{formError}</Alert>}
          <div className="grid gap-4 sm:grid-cols-2">
            <Input
              label="SKU"
              required
              value={form.sku}
              onChange={(e) => setForm({ ...form, sku: e.target.value })}
              placeholder="EL-1005"
            />
            <Input
              label="Barcode (optional)"
              value={form.barcode}
              onChange={(e) => setForm({ ...form, barcode: e.target.value })}
              placeholder="8901001005"
            />
          </div>
          <Input
            label="Product name"
            required
            value={form.name}
            onChange={(e) => setForm({ ...form, name: e.target.value })}
            placeholder="Wireless Mechanical Keyboard"
          />
          <div className="grid gap-4 sm:grid-cols-2">
            <Select
              label="Category"
              value={form.category}
              onChange={(e) => setForm({ ...form, category: e.target.value })}
            >
              <option value="">Uncategorized</option>
              {categories.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </Select>
            <Input
              label="Unit of measure"
              required
              value={form.unit_of_measure}
              onChange={(e) => setForm({ ...form, unit_of_measure: e.target.value })}
              placeholder="pcs, kg, box..."
            />
          </div>
          <div className="grid gap-4 sm:grid-cols-3">
            <Input
              label="Cost price"
              type="number"
              step="0.01"
              min="0"
              required
              value={form.cost_price}
              onChange={(e) => setForm({ ...form, cost_price: e.target.value })}
            />
            <Input
              label="Selling price"
              type="number"
              step="0.01"
              min="0"
              required
              value={form.selling_price}
              onChange={(e) => setForm({ ...form, selling_price: e.target.value })}
            />
            <Input
              label="Reorder level"
              type="number"
              step="0.001"
              min="0"
              required
              value={form.reorder_level}
              onChange={(e) => setForm({ ...form, reorder_level: e.target.value })}
            />
          </div>
          <label className="flex items-center gap-2 text-sm text-slate-700">
            <input
              type="checkbox"
              checked={form.is_active}
              onChange={(e) => setForm({ ...form, is_active: e.target.checked })}
              className="h-4 w-4 rounded border-slate-300 text-slate-900"
            />
            Active product
          </label>
          <div className="flex justify-end gap-2 border-t border-slate-100 pt-4">
            <Button variant="secondary" onClick={() => setModalOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" loading={saving}>
              {editing ? "Save changes" : "Create product"}
            </Button>
          </div>
        </form>
      </Modal>

      {/* Warehouse stock breakdown modal */}
      <Modal
        open={!!stockModalProduct}
        title={stockModalProduct ? `Stock: ${stockModalProduct.sku}` : "Stock breakdown"}
        description={stockModalProduct?.name}
        onClose={() => setStockModalProduct(null)}
      >
        {stockLoading ? (
          <LoadingState label="Loading warehouse stock..." />
        ) : stockLevels.length === 0 ? (
          <EmptyState
            title="No stock recorded yet"
            description="Record a PURCHASE_IN movement to add stock for this product."
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full divide-y divide-slate-200 text-sm">
              <thead className="bg-slate-50 text-left text-xs font-medium text-slate-500">
                <tr>
                  <th className="px-3 py-2">Warehouse</th>
                  <th className="px-3 py-2 text-right">Quantity</th>
                  <th className="px-3 py-2 text-right">Value (WAC)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {stockLevels.map((lvl) => (
                  <tr key={lvl.id}>
                    <td className="px-3 py-2.5">
                      <p className="font-medium text-slate-900">{lvl.warehouse_name}</p>
                      <p className="text-xs text-slate-500">{lvl.warehouse_code}</p>
                    </td>
                    <td className="px-3 py-2.5 text-right font-medium text-slate-900">
                      {formatQty(lvl.quantity)} {lvl.unit_of_measure}
                    </td>
                    <td className="px-3 py-2.5 text-right text-slate-700">
                      {formatCurrency(lvl.stock_value)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Modal>

      {/* Category create modal */}
      <Modal
        open={catModalOpen}
        title="New category"
        description="Flat categories help organize and filter your product catalog."
        onClose={() => setCatModalOpen(false)}
        maxWidth="max-w-md"
      >
        <form onSubmit={handleCreateCategory} className="space-y-4">
          {catError && <Alert variant="error">{catError}</Alert>}
          <Input
            label="Category name"
            required
            value={catName}
            onChange={(e) => setCatName(e.target.value)}
            placeholder="Accessories"
          />
          <Input
            label="Description (optional)"
            value={catDesc}
            onChange={(e) => setCatDesc(e.target.value)}
            placeholder="Cables, cases, and add-ons"
          />
          <div className="flex justify-end gap-2 border-t border-slate-100 pt-4">
            <Button variant="secondary" onClick={() => setCatModalOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" loading={catSaving}>
              Create category
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
