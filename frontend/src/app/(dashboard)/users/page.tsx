"use client";

import { useCallback, useEffect, useState } from "react";
import { Check, Copy, MailPlus, Trash2 } from "lucide-react";
import { useAuth } from "@/context/auth-context";
import { api, ApiError } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import type { Invite, PaginatedResponse, User, UserRole } from "@/lib/types";
import {
  Alert,
  Button,
  Input,
  LoadingState,
  Modal,
  PageHeader,
  RoleBadge,
  Select,
  StatusBadge,
} from "@/components/ui";

export default function UsersPage() {
  const { user: currentUser, isAdmin } = useAuth();
  const [users, setUsers] = useState<User[]>([]);
  const [invites, setInvites] = useState<Invite[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Invite modal
  const [inviteOpen, setInviteOpen] = useState(false);
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteRole, setInviteRole] = useState<UserRole>("STAFF");
  const [inviting, setInviting] = useState(false);
  const [inviteError, setInviteError] = useState<string | null>(null);
  const [createdInviteUrl, setCreatedInviteUrl] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  const loadData = useCallback(async () => {
    if (!isAdmin) {
      setLoading(false);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const [uRes, iRes] = await Promise.all([
        api.get<PaginatedResponse<User>>("/users/?page_size=100"),
        api.get<Invite[]>("/users/invites/"),
      ]);
      setUsers(uRes.results);
      setInvites(iRes);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load users.");
    } finally {
      setLoading(false);
    }
  }, [isAdmin]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  async function handleRoleChange(u: User, role: UserRole) {
    setError(null);
    try {
      await api.patch(`/users/${u.id}/`, { role });
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to update role.");
    }
  }

  async function handleToggleActive(u: User) {
    setError(null);
    try {
      await api.patch(`/users/${u.id}/`, { is_active: !u.is_active });
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to update user status.");
    }
  }

  async function handleInvite(e: React.FormEvent) {
    e.preventDefault();
    setInviting(true);
    setInviteError(null);
    setCreatedInviteUrl(null);
    try {
      const res = await api.post<Invite>("/users/invites/", {
        email: inviteEmail,
        role: inviteRole,
      });
      setCreatedInviteUrl(res.invite_url || null);
      setInviteEmail("");
      await loadData();
    } catch (err) {
      setInviteError(err instanceof ApiError ? err.message : "Failed to create invite.");
    } finally {
      setInviting(false);
    }
  }

  async function handleRevoke(inv: Invite) {
    try {
      await api.delete(`/users/invites/${inv.id}/`);
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to revoke invite.");
    }
  }

  async function copyLink() {
    if (!createdInviteUrl) return;
    await navigator.clipboard.writeText(createdInviteUrl);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  }

  if (!isAdmin) {
    return (
      <div className="space-y-4">
        <PageHeader title="Users" />
        <Alert variant="error">Only company Admins can manage users and invitations.</Alert>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Users & Invitations"
        description="Invite teammates, manage company roles, and deactivate accounts (Admin only)."
        actions={
          <Button
            onClick={() => {
              setCreatedInviteUrl(null);
              setInviteError(null);
              setInviteOpen(true);
            }}
          >
            <MailPlus className="h-4 w-4" />
            Invite user
          </Button>
        }
      />

      {error && <Alert variant="error">{error}</Alert>}

      {loading ? (
        <LoadingState label="Loading team members..." />
      ) : (
        <>
          <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-xs">
            <div className="border-b border-slate-200 px-5 py-3">
              <h2 className="text-sm font-semibold text-slate-900">Team members ({users.length})</h2>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[680px] divide-y divide-slate-200 text-sm">
                <thead className="bg-slate-50 text-left text-xs font-medium text-slate-500">
                  <tr>
                    <th className="px-4 py-3">User</th>
                    <th className="px-4 py-3">Role</th>
                    <th className="px-4 py-3">Status</th>
                    <th className="px-4 py-3">Joined</th>
                    <th className="px-4 py-3 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {users.map((u) => {
                    const isSelf = u.id === currentUser?.id;
                    return (
                      <tr key={u.id}>
                        <td className="px-4 py-3">
                          <p className="font-medium text-slate-900">
                            {u.full_name}{" "}
                            {isSelf && <span className="text-xs text-slate-400">(you)</span>}
                          </p>
                          <p className="text-xs text-slate-500">{u.email}</p>
                        </td>
                        <td className="px-4 py-3">
                          {isSelf ? (
                            <RoleBadge role={u.role} />
                          ) : (
                            <select
                              value={u.role}
                              onChange={(e) => handleRoleChange(u, e.target.value as UserRole)}
                              className="rounded-md border border-slate-300 bg-white px-2 py-1 text-xs font-medium text-slate-700"
                            >
                              <option value="ADMIN">Admin</option>
                              <option value="MANAGER">Manager</option>
                              <option value="STAFF">Staff</option>
                            </select>
                          )}
                        </td>
                        <td className="px-4 py-3">
                          <StatusBadge
                            active={u.is_active}
                            activeLabel="Active"
                            inactiveLabel="Deactivated"
                          />
                        </td>
                        <td className="px-4 py-3 text-xs text-slate-500">
                          {formatDateTime(u.created_at)}
                        </td>
                        <td className="px-4 py-3 text-right">
                          {!isSelf && (
                            <Button
                              variant={u.is_active ? "secondary" : "primary"}
                              size="sm"
                              onClick={() => handleToggleActive(u)}
                            >
                              {u.is_active ? "Deactivate" : "Reactivate"}
                            </Button>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>

          <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-xs">
            <div className="border-b border-slate-200 px-5 py-3">
              <h2 className="text-sm font-semibold text-slate-900">
                Invitations ({invites.length})
              </h2>
            </div>
            {invites.length === 0 ? (
              <p className="px-5 py-8 text-center text-sm text-slate-500">
                No invitations sent yet.
              </p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[640px] divide-y divide-slate-200 text-sm">
                  <thead className="bg-slate-50 text-left text-xs font-medium text-slate-500">
                    <tr>
                      <th className="px-4 py-3">Email</th>
                      <th className="px-4 py-3">Role</th>
                      <th className="px-4 py-3">Status</th>
                      <th className="px-4 py-3">Expires</th>
                      <th className="px-4 py-3 text-right">Action</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {invites.map((inv) => (
                      <tr key={inv.id}>
                        <td className="px-4 py-3 font-medium text-slate-900">{inv.email}</td>
                        <td className="px-4 py-3">
                          <RoleBadge role={inv.role} />
                        </td>
                        <td className="px-4 py-3 text-xs font-medium text-slate-600">
                          {inv.status}
                        </td>
                        <td className="px-4 py-3 text-xs text-slate-500">
                          {formatDateTime(inv.expires_at)}
                        </td>
                        <td className="px-4 py-3 text-right">
                          {inv.status === "PENDING" && (
                            <Button
                              variant="ghost"
                              size="sm"
                              onClick={() => handleRevoke(inv)}
                            >
                              <Trash2 className="h-4 w-4 text-rose-500" />
                              Revoke
                            </Button>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </>
      )}

      <Modal
        open={inviteOpen}
        title="Invite team member"
        description="Generates a single-use invite token link (also logged in backend stdout)."
        onClose={() => setInviteOpen(false)}
        maxWidth="max-w-md"
      >
        <form onSubmit={handleInvite} className="space-y-4">
          {inviteError && <Alert variant="error">{inviteError}</Alert>}
          <Input
            label="Email address"
            type="email"
            required
            value={inviteEmail}
            onChange={(e) => setInviteEmail(e.target.value)}
            placeholder="teammate@company.com"
          />
          <Select
            label="Role"
            value={inviteRole}
            onChange={(e) => setInviteRole(e.target.value as UserRole)}
          >
            <option value="STAFF">Staff (record stock in/out, read products)</option>
            <option value="MANAGER">Manager (manage inventory & view reports)</option>
            <option value="ADMIN">Admin (full access, users & settings)</option>
          </Select>

          {createdInviteUrl && (
            <div className="space-y-2 rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-xs text-emerald-900">
              <p className="font-semibold">Invite link generated (shown once):</p>
              <div className="flex items-center gap-2">
                <code className="flex-1 truncate rounded bg-white px-2 py-1 font-mono text-[11px] text-slate-800">
                  {createdInviteUrl}
                </code>
                <Button variant="secondary" size="sm" onClick={copyLink}>
                  {copied ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}
                </Button>
              </div>
            </div>
          )}

          <div className="flex justify-end gap-2 border-t border-slate-100 pt-4">
            <Button variant="secondary" onClick={() => setInviteOpen(false)}>
              Close
            </Button>
            <Button type="submit" loading={inviting}>
              Generate invite link
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
