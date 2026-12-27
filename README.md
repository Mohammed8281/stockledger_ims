# StockLedger — Multi-Tenant Inventory Management System

A full-stack **multi-tenant stock (inventory) management system** built with **Django + Django REST Framework**, **Next.js (App Router + TypeScript + Tailwind CSS)**, and **PostgreSQL**.

Every company signs up independently with its own users, roles, warehouses, products, suppliers, immutable stock movement ledger, and audit log—strictly isolated per tenant.

---

## Quick Start (Docker Compose)

```bash
cp .env.example .env   # optional: customize secrets before starting
docker compose up --build
```

Services started:
- **Frontend**: http://localhost:3000
- **Backend API**: http://localhost:8000/api/v1/
- **OpenAPI / Swagger UI**: http://localhost:8000/api/docs/
- **PostgreSQL**: `localhost:5432`

The backend container automatically waits for PostgreSQL, runs migrations, and runs the idempotent `seed_demo` command on startup.

---

## Demo Credentials

The `seed_demo` management command creates two isolated tenants:

### Acme Distribution (`allow_negative_stock = False`)
| Role | Email | Password |
| :--- | :--- | :--- |
| **Admin** | `admin@acme.test` | `DemoPassword123!` |
| **Manager** | `manager@acme.test` | `DemoPassword123!` |
| **Staff** | `staff@acme.test` | `DemoPassword123!` |

### Beta Logistics (Isolated Second Tenant, `allow_negative_stock = True`)
| Role | Email | Password |
| :--- | :--- | :--- |
| **Admin** | `admin@beta.test` | `DemoPassword123!` |

Log in as `admin@acme.test` and `admin@beta.test` to verify that neither company can see, filter, reference, or mutate the other's products, warehouses, suppliers, movements, users, or audit logs.

---

## Local Development (Without Docker)

### Backend
```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate  |  macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt

# Uses PostgreSQL by default via .env, or set USE_SQLITE=true for quick local runs
USE_SQLITE=true python manage.py migrate
USE_SQLITE=true python manage.py seed_demo
USE_SQLITE=true python manage.py runserver
```

### Frontend
```bash
cd frontend
npm install
NEXT_PUBLIC_API_URL=http://localhost:8000/api/v1 npm run dev
```

---

## Architecture & Key Design Decisions

### 1. Multi-Tenant Isolation (Defense in Depth)
Shared-database, shared-schema multi-tenancy with strict row-level scoping enforced at **five layers**:
1. **Model layer (`TenantModel` & `TenantManager`)**: Every domain entity carries a non-null `company` foreign key and exposes `.for_tenant(company)`. Uniqueness constraints are tenant-scoped (e.g., `(company, sku)`, `(company, code)`, `(company, name)`).
2. **ViewSet layer (`TenantViewSetMixin`)**: Automatically filters `get_queryset()` by `request.user.company` (cross-tenant detail requests return **404 Not Found** rather than leaking existence) and always binds `company=request.user.company` on create—never trusting a `company` field from the client payload.
3. **Permission layer (`IsTenantMember` & `IsSameTenantObject`)**: Object-level guard verifying `obj.company_id == request.user.company_id` even if a future view were misconfigured.
4. **Serializer layer (`TenantSerializerMixin`)**: Dynamically scopes every tenant-owned `PrimaryKeyRelatedField` queryset to `request.user.company` so cross-tenant FK injection (e.g., recording a movement on Company B's product) fails with **400 Bad Request**.
5. **Domain service layer (`record_stock_movement`)**: Re-validates tenant ownership for `actor`, `product`, `from_warehouse`, `to_warehouse`, and `supplier` inside `transaction.atomic()`.

### 2. Denormalised `StockLevel` Table vs. Ledger-Only Aggregation
I chose an **immutable `StockMovement` ledger** paired with a **denormalised `StockLevel(company, product, warehouse, quantity)` table** updated inside the same `transaction.atomic()` block:
- **Why**:
  - **O(1) reads**: Stock views, warehouse summaries, dashboard KPIs, and low-stock checks read indexed `StockLevel` rows instead of scanning/summing the entire historical ledger on every request.
  - **Concurrency safety**: Locking the `Product` and `StockLevel` rows with `SELECT ... FOR UPDATE` in deterministic sorted warehouse ID order prevents overselling and eliminates deadlocks when opposing transfers (`A → B` and `B → A`) execute simultaneously.
  - **Auditability**: `StockMovement` blocks updates and deletes at both the API layer (**405 Method Not Allowed**) and the ORM model layer (`save()` / `delete()` raise `ValidationError`), so the ledger remains the immutable source of truth for auditing or rebuilding `StockLevel` if ever needed.

### 3. Atomic Transfers & Negative Stock Policy
All stock mutations go through a single service function: `apps.inventory.services.record_stock_movement()`:
- Transfers deduct from `from_warehouse` and add to `to_warehouse` inside one `@transaction.atomic` block—if any validation, lock, or database write fails, the entire transfer rolls back.
- Negative stock is controlled per company via `Company.allow_negative_stock` (default `False`). When disabled, movements taking a source warehouse below zero fail with HTTP `400` and error code `insufficient_stock`.

### 4. Weighted Average Cost (WAC) Valuation
- `Product.avg_cost` tracks the moving weighted average cost (`Decimal`, 4 decimal places).
- On every `PURCHASE_IN` (and customer `RETURN` with an explicit `unit_cost`), while holding a `select_for_update()` lock on `Product`:
  $$\text{new\_avg\_cost} = \frac{(\max(\text{total\_before}, 0) \times \text{current\_avg\_cost}) + (\text{qty} \times \text{unit\_cost})}{\max(\text{total\_before}, 0) + \text{qty}}$$
- Every `StockMovement` snapshots `unit_cost` at the time of recording. Valuation reports multiply each product's stock quantity by `avg_cost`.

### 5. Role-Based Access Control (RBAC)
| Capability | Admin | Manager | Staff |
| :--- | :---: | :---: | :---: |
| Read products, warehouses, suppliers, stock levels | Yes | Yes | Yes |
| Record `PURCHASE_IN` / `SALE_OUT` movements | Yes | Yes | Yes |
| Record `TRANSFER` / `ADJUSTMENT` / `RETURN` | Yes | Yes | No (`403`) |
| Create/edit products, categories, warehouses, suppliers | Yes | Yes | No (`403`) |
| View reports & audit log | Yes | Yes | No (`403`) |
| Manage users, invites & tenant settings | Yes | No (`403`) | No (`403`) |

### 6. Auth, Invitations & Consistent Errors
- **JWT Auth (SimpleJWT)**: 15-minute access tokens + 7-day rotating, blacklisted refresh tokens with `company_id`, `role`, and `email` claims.
- **Transparent Frontend Refresh**: `src/lib/api.ts` intercepts `401` responses, executes a single-flight `/auth/refresh/` request, updates tokens, and replays failed requests seamlessly.
- **Invite Flow**: Admins generate cryptographically random tokens (`secrets.token_urlsafe(32)`) stored only as **SHA-256 hashes** in the database. Raw invite links are logged to backend stdout and displayed once in the Admin UI for easy testing.
- **Rate Limiting**: `ScopedRateThrottle` (`auth` scope, configurable via `AUTH_THROTTLE_RATE`) protects signup, login, token refresh, invite validation, and invite acceptance.
- **Consistent Error Envelope**:
  ```json
  {
    "error": {
      "code": "insufficient_stock",
      "message": "Insufficient stock for EL-1001 in WH-CEN. Available: 5.000, requested: 8.000.",
      "details": { ... }
    }
  }
  ```

---

## API Overview (`/api/v1/`)

Full interactive documentation is served at `/api/docs/` (OpenAPI schema at `/api/schema/`).

- **Auth**: `POST auth/signup/`, `POST auth/login/`, `POST auth/refresh/`, `POST auth/logout/`, `GET auth/me/`, `GET auth/invites/validate/?token=...`, `POST auth/invites/accept/`
- **Tenant Settings**: `GET/PATCH tenant/settings/`
- **Users & Invites (Admin)**: `GET/PATCH users/{id}/`, `GET/POST users/invites/`, `DELETE users/invites/{invite_id}/`
- **Catalog & Locations**: `categories/`, `suppliers/`, `warehouses/` (`GET {id}/stock/`), `products/` (`GET {id}/stock/`, filters: `search`, `category`, `is_active`, `low_stock`, `ordering`)
- **Stock**: `GET stock-levels/` (read-only), `GET/POST movements/` (immutable ledger; filters: `movement_type`, `product`, `warehouse`, `date_from`, `date_to`, `search`)
- **Audit Log (Admin/Manager)**: `GET audit-logs/`
- **Reports**: `GET reports/dashboard/`, `GET reports/stock-summary/`, `GET reports/low-stock/`, `GET reports/movement-history/`, `GET reports/valuation/`

---

## Testing & Linting

### Backend
```bash
cd backend
USE_SQLITE=true .venv/bin/pytest
.venv/bin/ruff check .
.venv/bin/black --check .
```
Tests cover:
- Cross-tenant list isolation, `404` on cross-tenant read/update/delete, FK injection rejection, and per-tenant SKU uniqueness
- Transfer atomicity & rollback on failure
- Negative stock rejection (`allow_negative_stock=False`) and permission (`allow_negative_stock=True`)
- Weighted average cost calculation and valuation report accuracy
- Immutable movement ledger (model & API `405`)
- Role permission enforcement (`Admin`, `Manager`, `Staff`)
- Signup, invite generation/validation/acceptance/reuse rejection, audit log entries
- Low-stock detection across multiple warehouses
- Auth endpoint rate limiting (`429`)

### Frontend
```bash
cd frontend
npm run lint
npm run build
```

---

## Trade-offs, What I Skipped & Next Steps

### What I Intentionally Skipped
- **Bonus features** (CSV import/export, SSE/WebSocket real-time alerts, barcode camera scanning, subscription tier limits, Celery nightly valuation snapshots): kept out to prioritize correctness, tenant isolation, atomic stock logic, and test coverage within the screening scope.
- **Real SMTP email delivery**: invite links are logged to stdout and shown once to the Admin in the UI, as allowed by the spec.
- **Nested categories & multi-currency**: flat per-tenant categories and a single display currency keep the data model focused and clear.
- **Browser-side httpOnly cookies**: JWTs are stored in `localStorage` for simplicity with cross-origin localhost dev (`:3000` → `:8000`); see improvements below.

### What I Would Do Differently With More Time
1. **HttpOnly SameSite cookies** for refresh tokens (with CSRF protection) instead of `localStorage`.
2. **PostgreSQL Row-Level Security (RLS)** as a database-level backstop in addition to Django queryset/permission scoping.
3. **Idempotency keys** on `POST /api/v1/movements/` so retried client requests cannot double-apply stock changes.
4. **Reconciliation job / management command** comparing `StockLevel` balances against summed `StockMovement` ledger rows to detect drift.
5. **FIFO / batch-level costing & stock reservations** for allocated-but-unshipped orders.
6. **Frontend integration tests (Playwright)** and CI pipeline running pytest, ruff, black, ESLint, and Docker builds on every PR.
