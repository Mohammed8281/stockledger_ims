"use client";

import { useCallback, useEffect, useState } from "react";
import { useAuth } from "@/context/auth-context";
import { api, ApiError } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import type { AuditLog, PaginatedResponse } from "@/lib/types";
import {
  Alert,
  EmptyState,
  LoadingState,
  PageHeader,
  Pagination,
  Select,
} from "@/components/ui";

export default function AuditLogsPage() {
  const { isManagerOrAbove } = useAuth();
  const [logs, setLogs] = useState<AuditLog[]>([]);
  const [totalCount, setTotalCount] = useState(0);
  const [page, setPage] = useState(1);
  const [actionFilter, setActionFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadLogs = useCallback(async () => {
    if (!isManagerOrAbove) {
      setLoading(false);
      return;
    }
    setLoading(true);
    setError(null);
    const params = new URLSearchParams({ page: String(page) });
    if (actionFilter) params.set("action", actionFilter);
    try {
      const res = await api.get<PaginatedResponse<AuditLog>>(
        `/audit-logs/?${params.toString()}`
      );
      setLogs(res.results);
      setTotalCount(res.count);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load audit log.");
    } finally {
      setLoading(false);
    }
  }, [isManagerOrAbove, page, actionFilter]);

  useEffect(() => {
    loadLogs();
  }, [loadLogs]);

  if (!isManagerOrAbove) {
    return (
      <div className="space-y-4">
        <PageHeader title="Audit Log" />
        <Alert variant="error">Only Admins and Managers can view the audit log.</Alert>
      </div>
    );
  }

  return (
    <div className="space-y-5">
      <PageHeader
        title="Audit Log"
        description="Chronological record of stock movements, user/role changes, and settings updates."
        actions={
          <div className="w-56">
            <Select
              value={actionFilter}
              onChange={(e) => {
                setActionFilter(e.target.value);
                setPage(1);
              }}
            >
              <option value="">All actions</option>
              <option value="MOVEMENT_RECORDED">Stock Movement Recorded</option>
              <option value="USER_INVITED">User Invited</option>
              <option value="INVITE_ACCEPTED">Invite Accepted</option>
              <option value="INVITE_REVOKED">Invite Revoked</option>
              <option value="USER_ROLE_CHANGED">User Role Changed</option>
              <option value="USER_STATUS_CHANGED">User Status Changed</option>
              <option value="TENANT_SETTINGS_UPDATED">Tenant Settings Updated</option>
              <option value="PRODUCT_CREATED">Product Created</option>
              <option value="PRODUCT_UPDATED">Product Updated</option>
              <option value="WAREHOUSE_CREATED">Warehouse Created</option>
              <option value="WAREHOUSE_UPDATED">Warehouse Updated</option>
            </Select>
          </div>
        }
      />

      {error && <Alert variant="error">{error}</Alert>}

      <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-xs">
        {loading ? (
          <LoadingState label="Loading audit log..." />
        ) : logs.length === 0 ? (
          <div className="p-6">
            <EmptyState title="No audit events" description="Actions taken in your company will appear here." />
          </div>
        ) : (
          <>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[720px] divide-y divide-slate-200 text-sm">
                <thead className="bg-slate-50 text-left text-xs font-medium text-slate-500">
                  <tr>
                    <th className="px-4 py-3">Timestamp</th>
                    <th className="px-4 py-3">Action</th>
                    <th className="px-4 py-3">Summary</th>
                    <th className="px-4 py-3">Actor</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {logs.map((log) => (
                    <tr key={log.id} className="hover:bg-slate-50/70">
                      <td className="whitespace-nowrap px-4 py-3 text-xs text-slate-500">
                        {formatDateTime(log.created_at)}
                      </td>
                      <td className="px-4 py-3">
                        <span className="inline-block rounded bg-slate-100 px-2 py-0.5 font-mono text-[11px] font-medium text-slate-700">
                          {log.action}
                        </span>
                      </td>
                      <td className="px-4 py-3 text-slate-800">{log.summary}</td>
                      <td className="px-4 py-3 text-xs text-slate-600">
                        {log.actor_name || "System"}
                        {log.actor_email && (
                          <span className="block text-[11px] text-slate-400">
                            {log.actor_email}
                          </span>
                        )}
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
    </div>
  );
}
