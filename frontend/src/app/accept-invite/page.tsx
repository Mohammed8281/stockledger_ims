"use client";

import { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Boxes } from "lucide-react";
import { useAuth } from "@/context/auth-context";
import { api, ApiError } from "@/lib/api";
import { Alert, Button, Input, LoadingState, RoleBadge } from "@/components/ui";
import type { UserRole } from "@/lib/types";

interface InviteInfo {
  email: string;
  role: UserRole;
  company_name: string;
  expires_at: string;
}

function AcceptInviteForm() {
  const router = useRouter();
  const params = useSearchParams();
  const token = params.get("token") || "";
  const { acceptInvite } = useAuth();

  const [inviteInfo, setInviteInfo] = useState<InviteInfo | null>(null);
  const [validating, setValidating] = useState(true);
  const [fullName, setFullName] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    let active = true;
    async function validate() {
      if (!token) {
        setError("Missing invitation token.");
        setValidating(false);
        return;
      }
      try {
        const data = await api.get<InviteInfo>(
          `/auth/invites/validate/?token=${encodeURIComponent(token)}`,
          { skipAuth: true }
        );
        if (active) setInviteInfo(data);
      } catch (err) {
        if (active) {
          setError(
            err instanceof ApiError
              ? err.message
              : "This invitation link is invalid or expired."
          );
        }
      } finally {
        if (active) setValidating(false);
      }
    }
    validate();
    return () => {
      active = false;
    };
  }, [token]);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await acceptInvite(token, fullName, password);
      router.replace("/");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not accept invitation.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-50 px-4 py-12">
      <div className="w-full max-w-md space-y-6">
        <div className="text-center">
          <div className="mx-auto mb-3 flex h-11 w-11 items-center justify-center rounded-xl bg-slate-900 text-white shadow-sm">
            <Boxes className="h-6 w-6" />
          </div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
            Accept invitation
          </h1>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
          {validating ? (
            <LoadingState label="Validating invite link..." />
          ) : !inviteInfo ? (
            <div className="space-y-4">
              <Alert variant="error">{error || "Invalid invitation."}</Alert>
              <Link href="/login" className="block text-center text-sm font-medium text-indigo-600">
                Back to sign in
              </Link>
            </div>
          ) : (
            <form onSubmit={handleSubmit} className="space-y-4">
              <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-sm">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-medium text-slate-900">{inviteInfo.company_name}</span>
                  <RoleBadge role={inviteInfo.role} />
                </div>
                <p className="mt-1 text-xs text-slate-500">{inviteInfo.email}</p>
              </div>

              {error && <Alert variant="error">{error}</Alert>}

              <Input
                label="Full name"
                required
                placeholder="Jordan Taylor"
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
              />
              <Input
                label="Choose a password"
                type="password"
                required
                minLength={8}
                autoComplete="new-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />

              <Button type="submit" loading={submitting} className="w-full">
                Join {inviteInfo.company_name}
              </Button>
            </form>
          )}
        </div>
      </div>
    </div>
  );
}

export default function AcceptInvitePage() {
  return (
    <Suspense
      fallback={
        <div className="flex min-h-screen items-center justify-center bg-slate-50">
          <LoadingState label="Loading invitation..." />
        </div>
      }
    >
      <AcceptInviteForm />
    </Suspense>
  );
}
