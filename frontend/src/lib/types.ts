export type UserRole = "ADMIN" | "MANAGER" | "STAFF";

export type MovementType =
  | "PURCHASE_IN"
  | "SALE_OUT"
  | "TRANSFER"
  | "ADJUSTMENT"
  | "RETURN";

export interface Company {
  id: string;
  name: string;
  slug: string;
  allow_negative_stock: boolean;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface User {
  id: string;
  email: string;
  full_name: string;
  role: UserRole;
  is_active: boolean;
  company: Company;
  created_at: string;
  updated_at: string;
}

export interface Invite {
  id: string;
  email: string;
  role: UserRole;
  status: "PENDING" | "ACCEPTED" | "REVOKED" | "EXPIRED";
  expires_at: string;
  accepted_at: string | null;
  revoked_at: string | null;
  invited_by: string | null;
  invited_by_name: string | null;
  created_at: string;
  invite_token?: string;
  invite_url?: string;
}

export interface Category {
  id: string;
  name: string;
  description: string;
  product_count: number;
  created_at: string;
  updated_at: string;
}

export interface Supplier {
  id: string;
  name: string;
  contact_name: string;
  email: string;
  phone: string;
  address: string;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface Warehouse {
  id: string;
  name: string;
  code: string;
  address: string;
  is_active: boolean;
  total_skus: number;
  total_quantity: string;
  total_value: string;
  created_at: string;
  updated_at: string;
}

export interface Product {
  id: string;
  sku: string;
  name: string;
  category: string | null;
  category_name: string | null;
  unit_of_measure: string;
  cost_price: string;
  avg_cost: string;
  selling_price: string;
  reorder_level: string;
  barcode: string;
  is_active: boolean;
  total_stock: string;
  stock_value: string;
  is_low_stock: boolean;
  created_at: string;
  updated_at: string;
}

export interface StockLevel {
  id: string;
  product: string;
  product_sku: string;
  product_name: string;
  unit_of_measure: string;
  avg_cost: string;
  reorder_level: string;
  warehouse: string;
  warehouse_name: string;
  warehouse_code: string;
  quantity: string;
  stock_value: string;
  updated_at: string;
}

export interface StockMovement {
  id: string;
  product: string;
  product_sku: string;
  product_name: string;
  unit_of_measure: string;
  from_warehouse: string | null;
  from_warehouse_name: string | null;
  from_warehouse_code: string | null;
  to_warehouse: string | null;
  to_warehouse_name: string | null;
  to_warehouse_code: string | null;
  supplier: string | null;
  supplier_name: string | null;
  movement_type: MovementType;
  quantity: string;
  unit_cost: string;
  total_cost: string;
  reference_number: string;
  note: string;
  created_by: string;
  created_by_name: string;
  created_by_email: string;
  created_at: string;
}

export interface AuditLog {
  id: string;
  action: string;
  entity_type: string;
  entity_id: string;
  summary: string;
  metadata: Record<string, unknown>;
  actor: string | null;
  actor_email: string | null;
  actor_name: string | null;
  created_at: string;
}

export interface PaginatedResponse<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}

export interface DashboardReport {
  total_skus: number;
  warehouse_count: number;
  low_stock_count: number;
  total_units: string;
  total_stock_value: string;
  recent_movements: StockMovement[];
}

export interface StockSummaryReport {
  warehouses: Array<{
    warehouse_id: string;
    warehouse_code: string;
    warehouse_name: string;
    is_active: boolean;
    sku_count: number;
    total_units: string;
    total_value: string;
  }>;
  totals: {
    warehouse_count: number;
    total_units: string;
    total_value: string;
  };
}

export interface LowStockReport {
  count: number;
  items: Array<{
    product_id: string;
    sku: string;
    name: string;
    category_name: string | null;
    unit_of_measure: string;
    total_stock: string;
    reorder_level: string;
    deficit: string;
    avg_cost: string;
    estimated_restock_cost: string;
  }>;
}

export interface MovementHistoryReport {
  total_count: number;
  summary_by_type: Array<{
    movement_type: MovementType;
    count: number;
    total_quantity: string;
    total_value: string;
  }>;
  items: StockMovement[];
}

export interface ValuationReport {
  valuation_method: string;
  totals: {
    sku_count: number;
    total_units: string;
    total_inventory_value: string;
    total_potential_revenue: string;
  };
  items: Array<{
    product_id: string;
    sku: string;
    name: string;
    category_name: string | null;
    unit_of_measure: string;
    total_stock: string;
    avg_cost: string;
    selling_price: string;
    inventory_value: string;
    potential_revenue: string;
  }>;
}
