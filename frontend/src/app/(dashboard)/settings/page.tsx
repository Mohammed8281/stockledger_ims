"use client";

import { useEffect, useState } from "react";
import { useAuth } from "@/context/auth-context";
import { api, ApiError } from "@/lib/api";
import type { Company } from "@/lib/types";
import { Alert, Button, Input, LoadingState, PageHeader } from "@/components/ui";

export default function SettingsPage() {
  const { isAdmin, refreshUser } = useAuth();
  const [name, setName] = useState("");
  const [allowNegative, setAllowNegative] = useState(false);
  const [slug, setSlug] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    async function load() {
      try {
        const company = await api.get<Company>("/tenant/settings/");
        if (active) {
          setName(company.name);
          setSlug(company.slug);
          setAllowNegative(company.allow_negative_stock);
        }
      } catch (err) {
        if (active) {
          setError(err instanceof ApiError ? err.message : "Failed to load settings.");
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

  async function handleSave(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    setError(null);
    setSuccess(null);
    try {
      await api.patch("/tenant/settings/", {
        name,
        allow_negative_stock: allowNegative,
      });
      await refreshUser();
      setSuccess("Company settings updated.");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to save settings.");
    } finally {
      setSaving(false);
    }
  }

  if (!isAdmin) {
    return (
      <div className="space-y-4">
        <PageHeader title="Company Settings" />
        <Alert variant="error">Only company Admins can modify tenant settings.</Alert>
      </div>
    );
  }

  if (loading) return <LoadingState label="Loading settings..." />;

  return (
    <div className="max-w-2xl space-y-6">
      <PageHeader
        title="Company Settings"
        description="Configure tenant-wide stock policies and workspace details."
      />

      <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-xs">
        <form onSubmit={handleSave} className="space-y-5">
          {error && <Alert variant="error">{error}</Alert>}
          {success && <Alert variant="success">{success}</Alert>}

          <Input
            label="Company name"
            required
            value={name}
            onChange={(e) => setName(e.target.value)}
          />
          <Input
            label="Tenant slug"
            disabled
            value={slug}
            hint="Auto-generated unique identifier used internally for tenant scoping."
          />

          <label className="flex items-start gap-3 rounded-lg border border-slate-200 bg-slate-50 p-4 text-sm">
            <input
              type="checkbox"
              checked={allowNegative}
              onChange={(e) => setAllowNegative(e.target.checked)}
              className="mt-0.5 h-4 w-4 rounded border-slate-300 text-slate-900"
            />
            <span>
              <span className="font-medium text-slate-900">Allow negative stock balances</span>
              <span className="mt-0.5 block text-xs text-slate-500">
                When disabled (recommended), any SALE_OUT, TRANSFER, or negative ADJUSTMENT that
                would take a warehouse balance below zero is rejected with HTTP 400.
              </span>
            </span>
          </label>

          <div className="flex justify-end border-t border-slate-100 pt-4">
            <Button type="submit" loading={saving}>
              Save settings
            </Button>
          </div>
        </form>
      </div>
    </div>
  );
}
