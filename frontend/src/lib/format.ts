import type { MovementType } from "./types";

export function formatCurrency(value: string | number | null | undefined): string {
  const num = Number(value ?? 0);
  if (Number.isNaN(num)) return "$0.00";
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(num);
}

export function formatUnitCost(value: string | number | null | undefined): string {
  const num = Number(value ?? 0);
  if (Number.isNaN(num)) return "$0.00";
  const hasSubCent = Math.abs(num * 100 - Math.round(num * 100)) > 0.0001;
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    minimumFractionDigits: 2,
    maximumFractionDigits: hasSubCent ? 4 : 2,
  }).format(num);
}

export function formatQty(value: string | number | null | undefined): string {
  const num = Number(value ?? 0);
  if (Number.isNaN(num)) return "0";
  return new Intl.NumberFormat("en-US", {
    maximumFractionDigits: 3,
  }).format(num);
}

export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return new Intl.DateTimeFormat("en-US", {
    month: "short",
    day: "numeric",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(d);
}

export function formatDate(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return new Intl.DateTimeFormat("en-US", {
    month: "short",
    day: "numeric",
    year: "numeric",
  }).format(d);
}

export const MOVEMENT_LABELS: Record<MovementType, string> = {
  PURCHASE_IN: "Purchase In",
  SALE_OUT: "Sale Out",
  TRANSFER: "Transfer",
  ADJUSTMENT: "Adjustment",
  RETURN: "Return",
};

export const MOVEMENT_STYLES: Record<MovementType, string> = {
  PURCHASE_IN: "bg-emerald-50 text-emerald-700 ring-emerald-600/20",
  SALE_OUT: "bg-rose-50 text-rose-700 ring-rose-600/20",
  TRANSFER: "bg-sky-50 text-sky-700 ring-sky-600/20",
  ADJUSTMENT: "bg-amber-50 text-amber-800 ring-amber-600/20",
  RETURN: "bg-violet-50 text-violet-700 ring-violet-600/20",
};
