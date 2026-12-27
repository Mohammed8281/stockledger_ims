"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from "react";
import { useRouter } from "next/navigation";
import {
  api,
  clearTokens,
  getAccessToken,
  getRefreshToken,
  setTokens,
} from "@/lib/api";
import type { User } from "@/lib/types";

interface AuthResponse {
  access: string;
  refresh: string;
  user: User;
}

interface SignupPayload {
  company_name: string;
  full_name: string;
  email: string;
  password: string;
  allow_negative_stock?: boolean;
}

interface AuthContextValue {
  user: User | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<User>;
  signup: (payload: SignupPayload) => Promise<User>;
  acceptInvite: (token: string, fullName: string, password: string) => Promise<User>;
  logout: () => Promise<void>;
  refreshUser: () => Promise<User | null>;
  isAdmin: boolean;
  isManagerOrAbove: boolean;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);

  const refreshUser = useCallback(async () => {
    try {
      const me = await api.get<User>("/auth/me/");
      setUser(me);
      return me;
    } catch {
      clearTokens();
      setUser(null);
      return null;
    }
  }, []);

  useEffect(() => {
    let active = true;
    async function bootstrap() {
      const hasToken = getAccessToken() || getRefreshToken();
      if (!hasToken) {
        if (active) setLoading(false);
        return;
      }
      await refreshUser();
      if (active) setLoading(false);
    }
    bootstrap();

    const handleExpired = () => {
      clearTokens();
      setUser(null);
      router.replace("/login");
    };
    window.addEventListener("stockledger:auth-expired", handleExpired);
    return () => {
      active = false;
      window.removeEventListener("stockledger:auth-expired", handleExpired);
    };
  }, [refreshUser, router]);

  const login = useCallback(async (email: string, password: string) => {
    const res = await api.post<AuthResponse>(
      "/auth/login/",
      { email, password },
      { skipAuth: true }
    );
    setTokens(res.access, res.refresh);
    setUser(res.user);
    return res.user;
  }, []);

  const signup = useCallback(async (payload: SignupPayload) => {
    const res = await api.post<AuthResponse>("/auth/signup/", payload, {
      skipAuth: true,
    });
    setTokens(res.access, res.refresh);
    setUser(res.user);
    return res.user;
  }, []);

  const acceptInvite = useCallback(
    async (token: string, fullName: string, password: string) => {
      const res = await api.post<AuthResponse>(
        "/auth/invites/accept/",
        { token, full_name: fullName, password },
        { skipAuth: true }
      );
      setTokens(res.access, res.refresh);
      setUser(res.user);
      return res.user;
    },
    []
  );

  const logout = useCallback(async () => {
    const refresh = getRefreshToken();
    try {
      if (refresh) {
        await api.post("/auth/logout/", { refresh });
      }
    } catch {
      // Ignore logout network/token errors and clear local session anyway.
    } finally {
      clearTokens();
      setUser(null);
      router.replace("/login");
    }
  }, [router]);

  const value = useMemo<AuthContextValue>(
    () => ({
      user,
      loading,
      login,
      signup,
      acceptInvite,
      logout,
      refreshUser,
      isAdmin: user?.role === "ADMIN",
      isManagerOrAbove: user?.role === "ADMIN" || user?.role === "MANAGER",
    }),
    [user, loading, login, signup, acceptInvite, logout, refreshUser]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside <AuthProvider>");
  return ctx;
}
